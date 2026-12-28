#!/usr/bin/env python3
"""
Pre-market brief -- Cloud Run Job triggered by Cloud Scheduler at 8:30 AM ET, and at 9:20 AM ET in the late slot.

Loads latest daily data from Cloud SQL, computes Strat/FTFC classifications, queries upcoming economic events, and sends a rich multi-embed Discord brief. Also persists per-ticker analysis to the premarket_analysis table.
The late slot (BRIEF_RUN_SLOT=late) is the one scheduled path that replaces a live canonical row, and only when all four hold: the date is an NYSE session;
every brief ticker's premarket snapshot was fetched at or after 09:20:00 America/New_York with its prints filtered; the write check is before 09:29:30; the rows are unchanged since the run read them.
"""

import argparse
import os
import sys
import json
import logging
import requests
import pandas as pd
from pathlib import Path
from datetime import datetime, date, time, timedelta
from typing import Callable, NamedTuple, Optional

sys.path.insert(0, str(Path(__file__).parent.parent))
from lib.eastern_time import (ET_NAME, as_eastern_time, as_utc_instant, eastern_bounds_utc, is_session,
                              localize_assuming_utc, market_date, market_today, previous_session)
from lib.earnings_reactions import earnings_not_retired_sql
from gcp.brief_explanations import format_tf_bias

from lib.data_loader import DataLoader
from lib.indicators import add_brief_indicators, relative_volume
from lib.strat import (CONTINUITY_DISPLAY_ORDER, StratClassifier, compute_strat_status,
                       timeframe_continuity_record)
from lib.strat_levels import (
    LevelParamsUnavailable, build_session_levels,
    format_levels_for_brief, load_level_params, premarket_snapshot_from_daily,
    premarket_snapshot_from_row, session_row_from_daily,
)
from lib.signals import check_call_conditions, check_put_conditions
from lib.strategies.calibration import resolve_rsi_bands
from lib.config import load_config
from gcp.replay_store import (
    ReplayConfigError, ReplayRowMissing, ReplayWriteRefused, current_run, read_premarket,
)

# Configure logging for the Cloud Run Job. Without this, `logger.info()`
# calls in this module (e.g. the persist_level_map success/failure log)
# are dropped because Python's default level is WARNING. Cloud Run
# captures stderr, which is where the basicConfig handler writes.
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s - %(message)s",
)
logger = logging.getLogger(__name__)

# Discord embed limits
MAX_EMBED_CHARS = 6000
MAX_FIELD_VALUE = 1024

# Live calibration options-metrics, populated once at the top of
# _build_earnings_embed and consumed by per-row action-tag logic
# (recommended_structure). Module-level so the row-rendering closure
# inside _build_earnings_embed can see it without threading it through
# every helper. Resets per brief invocation.
_BRIEF_CAL_OPTS: dict = {}


# ── Helpers ──────────────────────────────────────────────────────────────────

def _safe_float(val, default=None):
    """Extract a float from a pandas value, returning default if NaN/None."""
    if val is None:
        return default
    try:
        f = float(val)
        return default if pd.isna(f) else f
    except (TypeError, ValueError):
        return default


def _gamma_snapshot_instant(snapshot_ts) -> datetime:
    """A gamma snapshot timestamp as an aware instant.

    Accepts a datetime or an ISO string; a value with no zone is read
    as UTC. Raises ValueError when a string cannot be parsed.
    """
    if isinstance(snapshot_ts, datetime):
        value = snapshot_ts
    else:
        value = datetime.fromisoformat(str(snapshot_ts).replace("Z", "+00:00"))
    if value.tzinfo is None:
        value = localize_assuming_utc(value)
    return value


def _sessions_behind(snapshot_day: date, session_date: date) -> int:
    """Count `previous_session` steps from session_date back to snapshot_day.

    0 when the snapshot is dated the session date or later; 1 for a
    Friday snapshot read on Monday. A holiday is not a session, so it
    is not counted.
    """
    steps = 0
    day = session_date
    while day > snapshot_day:
        day = previous_session(day)
        steps += 1
    return steps


def format_gamma_footer(snapshot_ts, market_session: Optional[str], session_date: date) -> str:
    """The plain text naming one gamma snapshot (FEAT-PLAYBOOK-001 B1).

    market_session 'REALTIME' is a live chain; 'EOD' or None is a close.
      same Eastern date as the session, REALTIME   'Live gamma · HH:MM ET'
      an earlier REALTIME snapshot                 'Gamma as of Fri 11/13 15:55 ET'
      an EOD chain, whatever its date              'Gamma as of Fri 11/13 close'
    with ' (N sessions old)' when the snapshot is more than one
    exchange session behind. The word Live is printed only for a
    REALTIME snapshot of the session itself. Raises ValueError when
    the timestamp cannot be parsed.
    """
    eastern = as_eastern_time(_gamma_snapshot_instant(snapshot_ts))
    snapshot_day = market_date(eastern)
    realtime = market_session == "REALTIME"
    if realtime and snapshot_day == session_date:
        return f"Live gamma · {eastern.strftime('%H:%M')} ET"
    day = eastern.strftime("%a %m/%d")
    when = f"{eastern.strftime('%H:%M')} ET" if realtime else "close"
    text = f"Gamma as of {day} {when}"
    sessions = _sessions_behind(snapshot_day, session_date)
    if sessions > 1:
        text += f" ({sessions} sessions old)"
    return text


def _load_gamma_freshness(ticker: str, as_of: date) -> dict:
    """Lightweight freshness probe for the brief's gamma footer.

    Returns the newest etf_options_snapshots row's metadata so
    `_build_gamma_footer` can name the snapshot it describes without
    paying the cost of running the full `summarize_gamma_levels` GEX
    math three times per brief.

    Two single-row probes, REALTIME and EOD, both strictly before
    as_of; the row with the greater snapshot_ts is returned with:
      market_session  'REALTIME' or 'EOD' (the probe that found it)
      days_behind     `previous_session` steps from as_of back to the
                      snapshot's Eastern date (Friday read on Monday: 1)
      data_source     'realtime' for a REALTIME row, otherwise
                      `classify_gamma_freshness(days_behind)`:
                      'eod_fallback', 'stale_fallback' or 'unavailable'
    No row at all, or a failed read, is 'unavailable' with no
    market_session key.

    The classification helper `classify_gamma_freshness` is shared
    with the full summarizer so the two paths can never diverge on
    threshold semantics. See Track 1 of
    docs/plans/REALTIME_OPTIONS_MULTITRACK_PLAN.md.

    Hard-capped at `_GAMMA_PROBE_TIMEOUT_MS` Postgres statement timeout
    per query so a slow planner choice (e.g. after Track 0 added 3M+
    realtime rows in a single day without freshly-collected ANALYZE
    stats) can NEVER hang the brief. If either probe trips the
    timeout, the function falls through to `data_source='unavailable'`
    and the footer simply omits itself — the brief renders normally
    without the gamma section. This is a typed-UNAVAILABLE envelope
    per CLAUDE.md Rule 3.7 §EXTERNAL, not a silent fallback.

    The 5-second cap is intentionally generous (an indexed single-row
    lookup should complete in <100 ms) so genuine slowness shows up
    as a Cloud Logging warning rather than silent footer omission.
    """
    # Defensive timeout (ms) so a slow query can NEVER hang the brief.
    # SPY has ~14 k contracts per EOD snapshot vs ~3 k for IWM, so a
    # 15-day window scan touches ~150 k rows for SPY — close to the
    # cliff at 5 s under Cloud SQL's current IOPS budget when the
    # partial REALTIME index isn't available yet. 10 s gives 2x
    # headroom for SPY's heavier scan; the existing brief task-timeout
    # is 600 s so the absolute worst-case (3 tickers × 10 s) still
    # leaves ample budget for the rest of the brief.
    _GAMMA_PROBE_TIMEOUT_MS = 10000

    # Hard floor on the snapshot_date range each probe will scan. The
    # only existing index that covers this query is
    # idx_etf_options_ticker_date (ticker, snapshot_date DESC); it
    # doesn't include market_session, so the planner has to fetch each
    # ticker row in date-DESC order and check market_session in
    # memory. Without a date floor that scan walks MILLIONS of rows
    # looking for a REALTIME match in the historical EOD-only era
    # (everything before 2026-05-22), and the 5 s statement_timeout
    # trips every time. By bounding the scan to a 10-trading-day
    # window (covers the hard-stale cutoff plus a safety margin) the
    # query stays well under 1 s in production even on this 20M+ row
    # table. The window is symmetric for realtime and EOD; if no
    # qualifying row exists in 10 trading days, no fresher one
    # exists anywhere, so the data-source tier is identical.
    _GAMMA_PROBE_DATE_FLOOR_DAYS = 10

    logger.info("[brief:%s] _load_gamma_freshness start (as_of=%s)", ticker, as_of)
    try:
        import sqlalchemy
        from gcp.database import get_engine
        from lib.agents.summarizers import classify_gamma_freshness

        # Hard-floor the scan range to one window's worth of trading
        # days (calendar-day math is fine here: we want a generous
        # floor not a precise count).
        as_of_dt = as_of
        if isinstance(as_of_dt, datetime):
            as_of_dt = as_of_dt.date()
        floor_dt = as_of_dt - timedelta(days=int(_GAMMA_PROBE_DATE_FLOOR_DAYS * 1.5))

        params = {
            "ticker": ticker.upper(),
            "as_of": str(as_of_dt),
            "floor": str(floor_dt),
        }
        engine = get_engine()

        # One connection serves both probes inside a single transaction;
        # SET LOCAL statement_timeout scopes the cap to that transaction
        # only so we don't pollute the connection pool's session state.
        # Both probes always run (two statements a ticker): the newest
        # REALTIME row can be older than the newest EOD chain, as on
        # 2026-11-16 (REALTIME 15:55 ET Friday, EOD 18:00 ET Friday), so
        # neither kind may win before the other has been read.
        with engine.connect() as conn:
            conn.execute(sqlalchemy.text(
                f"SET LOCAL statement_timeout = {_GAMMA_PROBE_TIMEOUT_MS}"
            ))

            # ORDER BY (snapshot_date DESC, snapshot_ts DESC) plus the
            # snapshot_date bound lets the planner walk the
            # idx_etf_options_ticker_date (ticker, snapshot_date DESC)
            # index backwards starting from `as_of` and stop at `floor`,
            # checking market_session per row. Worst-case work is
            # ~ (rows-per-trading-day x 10), not the full table.
            realtime_df = pd.read_sql(
                sqlalchemy.text(
                    "SELECT snapshot_ts, snapshot_date FROM etf_options_snapshots "
                    "WHERE ticker = :ticker "
                    "  AND data_source = 'alphavantage' "
                    "  AND market_session = 'REALTIME' "
                    "  AND snapshot_date >= :floor "
                    "  AND snapshot_date < :as_of "
                    "ORDER BY snapshot_date DESC, snapshot_ts DESC LIMIT 1"
                ),
                conn,
                params=params,
            )
            eod_df = pd.read_sql(
                sqlalchemy.text(
                    "SELECT snapshot_ts, snapshot_date FROM etf_options_snapshots "
                    "WHERE ticker = :ticker "
                    "  AND data_source = 'alphavantage' "
                    "  AND (market_session = 'EOD' OR market_session IS NULL) "
                    "  AND snapshot_date >= :floor "
                    "  AND snapshot_date < :as_of "
                    "ORDER BY snapshot_date DESC, snapshot_ts DESC LIMIT 1"
                ),
                conn,
                params=params,
            )

        # The row with the greater snapshot_ts wins, whichever probe found it.
        winner = None
        for market_session, df in (("REALTIME", realtime_df), ("EOD", eod_df)):
            if df.empty:
                continue
            ts = df["snapshot_ts"].iloc[0]
            instant = _gamma_snapshot_instant(ts)
            if winner is None or instant > winner[0]:
                winner = (instant, market_session, ts, df["snapshot_date"].iloc[0])

        if winner is None:
            logger.info("[brief:%s] gamma=unavailable (no rows)", ticker)
            return {"data_source": "unavailable", "snapshot_ts": None,
                    "snapshot_date": None, "days_behind": None}

        instant, market_session, ts, sd_raw = winner
        sd = sd_raw.date() if hasattr(sd_raw, "date") else pd.to_datetime(sd_raw).date()
        # Exchange sessions, for either kind: Friday read on Monday is 1,
        # and a holiday between is not a missed session.
        days = _sessions_behind(market_date(instant), as_of_dt)
        tier = "realtime" if market_session == "REALTIME" else classify_gamma_freshness(days)
        if tier == "unavailable":
            logger.info("[brief:%s] gamma=unavailable (%d sessions behind)",
                        ticker, days)
            return {"data_source": "unavailable", "snapshot_ts": None,
                    "snapshot_date": sd, "days_behind": days}

        ts_iso = ts.isoformat() if hasattr(ts, "isoformat") else str(ts)
        logger.info("[brief:%s] gamma=%s session=%s ts=%s days_behind=%d",
                    ticker, tier, market_session, ts_iso, days)
        return {
            "data_source": tier,
            "snapshot_ts": ts_iso,
            "snapshot_date": sd,
            "days_behind": days,
            "market_session": market_session,
        }
    except Exception as exc:
        logger.warning("[brief:%s] gamma freshness probe failed: %s: %s",
                       ticker, type(exc).__name__, exc)
        return {"data_source": "unavailable", "snapshot_ts": None,
                "snapshot_date": None, "days_behind": None}


def _delete_null_close_rows(ticker: str, before) -> int:
    """Delete market_data_daily rows for `ticker` dated before `before` that
    have NULL close. The session's own row (dated `before`, written by
    fetch-premarket-refresh with pre_* only until the nightly close lands)
    is never touched: the brief reads its premarket snapshot from it.

    Some upstream fetchers (mystery 06:44 EDT script on 2026-04-30
    inserted 43 NULL placeholder rows — see
    docs/incidents/2026-04-30-null-rows.md) have created placeholder
    rows that crash the brief's level-map builder. The brief filters
    them out at read time AND opportunistically deletes them here so
    future runs don't re-encounter the same garbage.

    Fire-and-forget — any DB error is logged at WARNING and swallowed.
    Returns the number of rows deleted (0 on error).
    """
    try:
        from gcp.database import is_cloud_sql_configured, execute_sql
    except ImportError:
        return 0
    if not is_cloud_sql_configured():
        return 0
    try:
        deleted = execute_sql(
            "DELETE FROM market_data_daily "
            "WHERE ticker = :t AND close IS NULL AND date < :d",
            {'t': ticker.upper(), 'd': str(before)},
        )
        # execute_sql returns the driver rowcount as of commit 1b6b2067 —
        # use the real count instead of a hardcoded "did the cleanup
        # attempt" sentinel.
        logger.info(
            "[brief:%s] cleaned up %d NULL-close row(s) in market_data_daily",
            ticker, deleted,
        )
        return deleted
    except Exception as exc:
        logger.warning(
            "[brief:%s] NULL-row cleanup failed (non-fatal): %s",
            ticker, exc,
        )
        return 0


def _vol_regime(vol_20d):
    """Classify annualized 20-day volatility into a regime label."""
    if vol_20d is None:
        return 'N/A'
    v = vol_20d * 100 if vol_20d < 1 else vol_20d  # handle both decimal and pct
    if v < 12:
        return 'Low'
    if v < 20:
        return 'Normal'
    if v < 30:
        return 'High'
    return 'Extreme'


def _macd_cross(macd, macd_signal):
    """Return 'Bullish' or 'Bearish' based on MACD vs signal line."""
    if macd is None or macd_signal is None:
        return 'N/A'
    return 'Bullish' if macd > macd_signal else 'Bearish'


# ── Earnings Calendar ───────────────────────────────────────────────────────

def load_earnings_for_brief(today: date, weekly: bool = False, top_n: int = 25) -> dict:
    """Query earnings_calendar for the premarket brief.

    On weekdays (weekly=False): returns today's earnings only.
    On Sundays (weekly=True):   returns the upcoming Mon-Fri earnings.

    Surviving date-source tiers retain their numbers: two or more agreeing
    sources are tier 2, UW or Yahoo alone tier 4, and AV alone tier 6.
    Display metadata prefers AV, then UW, then Yahoo. Retired sources are
    excluded in SQL before any grouping or calculations.

    The result is capped at ``top_n`` rows AFTER tier-then-market-cap sort —
    so the cut keeps the most-confirmed, most-liquid names. Pass ``top_n=0``
    for legacy unbounded behaviour. Default 25 matches
    ``fetch_market_data --max-earnings-tickers`` so the morning Discord
    embed surfaces the same names the daily fetcher prioritises.
    """
    try:
        from gcp.database import is_cloud_sql_configured, query_to_dataframe
    except ImportError:
        return {'mode': 'daily', 'earnings': []}

    if not is_cloud_sql_configured():
        return {'mode': 'daily', 'earnings': []}

    if weekly:
        # Sunday → next Mon through Fri
        days_until_monday = (7 - today.weekday()) % 7 or 7
        start = today + timedelta(days=days_until_monday)
        end = start + timedelta(days=4)  # Mon..Fri
        mode = 'weekly'
    else:
        start = end = today
        mode = 'daily'

    # Pull all rows, then dedupe + tier in Python
    # Pull liquidity/quality signals too so we can break tier ties.
    # Most are UW-only; AV rows leave them NULL → sort gates handle that.
    #
    # LEFT JOIN market_data_daily on (ticker, earnings_date) so the embed
    # can surface today's pre-market gap next to BMO reporters and any
    # available pre-session range for AMC names whose post-day reaction
    # is in scope. NULL when the ticker isn't in the daily fetcher
    # universe — handled downstream.
    sql = f"""
        SELECT ec.ticker, ec.earnings_date, ec.company_name, ec.earnings_time,
               ec.eps_estimate, ec.eps_actual, ec.eps_surprise_pct,
               ec.expected_move, ec.sector, ec.market_cap,
               ec.stock_volume, ec.options_volume, ec.open_interest,
               ec.rv_1d_last_12q,
               ec.data_source,
               md.gap_pct, md.pre_high, md.pre_low, md.pre_vwap,
               -- Most recent trading day's close BEFORE earnings_date.
               -- Used to convert ec.expected_move (in DOLLARS) to a
               -- percent so long-only mode's SKIP filter can fire on
               -- expensive-premium events (implied_move_pct > 15%).
               (SELECT close FROM market_data_daily
                 WHERE ticker = ec.ticker
                   AND date < ec.earnings_date
                 ORDER BY date DESC LIMIT 1)         AS prev_close
        FROM earnings_calendar ec
        LEFT JOIN market_data_daily md
          ON md.ticker = ec.ticker AND md.date = ec.earnings_date
        WHERE ec.earnings_date BETWEEN :start AND :end
          AND {earnings_not_retired_sql('ec')}
        ORDER BY ec.ticker, ec.earnings_date
    """
    df = query_to_dataframe(sql, {'start': start, 'end': end})

    if df.empty:
        return {'mode': mode, 'start': start, 'end': end, 'earnings': []}

    # Group by (ticker, earnings_date) — collect all sources per group
    from collections import defaultdict
    groups: dict = defaultdict(lambda: {'sources': set(), 'rows': []})
    for _, row in df.iterrows():
        key = (row['ticker'], row['earnings_date'])
        groups[key]['sources'].add(row['data_source'])
        groups[key]['rows'].append(row)

    row_prio = {'alphavantage': 1, 'unusual_whales': 2, 'yahoo': 3}

    def _tier(sources: set) -> int:
        """Keep the surviving independent date-source confirmation tiers."""
        has_av = 'alphavantage' in sources
        has_uw = 'unusual_whales' in sources
        has_yh = 'yahoo' in sources
        if int(has_av) + int(has_uw) + int(has_yh) >= 2:
            return 2
        if has_uw or has_yh:
            return 4
        return 6

    def _max_non_null(rows, key):
        """Largest non-null value of `key` across a row group, or None."""
        vals = [r.get(key) for r in rows if r.get(key) is not None and not pd.isna(r.get(key))]
        return max(vals) if vals else None

    def _best_time(rows_list):
        """Pick the most-specific earnings_time across the group.

        Group-by-(ticker, date) collects rows from all data sources, but
        AV often persists earnings_time='unknown' even when UW knows the
        time. Using the lowest-priority row's time directly mis-buckets
        names like META/GOOGL into "Time Unknown" when UW had postmarket
        all along.

        Selection: any specific value beats 'unknown'; within specific
        values UW > AV (UW's time-of-day is the most reliable per
        the Yahoo cross-check observations). Yahoo's calendar API never
        surfaces BMO/AMC so its time is always 'unknown' here.
        """
        src_prio = {'unusual_whales': 0, 'alphavantage': 1}
        specific = [r for r in rows_list
                    if r.get('earnings_time')
                    and r['earnings_time'] != 'unknown']
        if specific:
            specific.sort(key=lambda r: src_prio.get(r.get('data_source'), 99))
            return specific[0]['earnings_time']
        return 'unknown'

    earnings = []
    for (ticker, earnings_date), group in groups.items():
        best = min(group['rows'], key=lambda r: row_prio.get(r['data_source'], 99))
        # Coalesce per-row signals across the (ticker, date) group. UW omits
        # market_cap on some rows; AV omits everything except the date. We
        # don't want a NULL from one source to outrank a real value from
        # another.
        rows_list = group['rows']
        mcap = _max_non_null(rows_list, 'market_cap')
        stock_vol = _max_non_null(rows_list, 'stock_volume')
        options_vol = _max_non_null(rows_list, 'options_volume')
        oi = _max_non_null(rows_list, 'open_interest')
        rv_12q = _max_non_null(rows_list, 'rv_1d_last_12q')
        # Preserve supported-source coalescing when the display row lacks a value.
        expected_move = _max_non_null(rows_list, 'expected_move')
        eps_estimate = _max_non_null(rows_list, 'eps_estimate')
        # is_s_p_500 dropped: UW's flag is missing for ~half of real
        # SP500 names (WELL/WM/MDLZ/NXPI/OKE etc.) so it's noise rather
        # than signal. Tradeability ranking (options_volume × market_cap)
        # picks up SP500-grade liquidity directly.

        # Pre-market reaction signals from market_data_daily (LEFT JOIN).
        # For BMO reporters today: gap_pct = today's premarket open vs
        # yesterday's close — directly reflects the announcement reaction.
        # For AMC reporters today: NULL until tomorrow's gap. NULL also
        # when the ticker isn't in the daily fetcher universe yet.
        gap = _max_non_null(rows_list, 'gap_pct')
        pre_h = _max_non_null(rows_list, 'pre_high')
        pre_l = _max_non_null(rows_list, 'pre_low')

        # Beat/miss enrichment — Yahoo TAS rows carry these. None for
        # not-yet-reported names.
        eps_actual = _max_non_null(rows_list, 'eps_actual')
        # eps_surprise_pct can be negative (miss) so don't use _max_non_null;
        # take any non-null value (typically only Yahoo TAS supplies it).
        surprises = [r.get('eps_surprise_pct') for r in rows_list
                     if r.get('eps_surprise_pct') is not None
                     and not pd.isna(r.get('eps_surprise_pct'))]
        eps_surprise_pct = surprises[0] if surprises else None

        def _first_non_null(key):
            for rr in rows_list:
                v = rr.get(key)
                if v is not None and not (isinstance(v, float) and pd.isna(v)):
                    return v
            return None

        earnings.append({
            'ticker': ticker,
            'date': earnings_date,
            'company_name': best.get('company_name') or '',
            'time': _best_time(rows_list),
            'eps_estimate': eps_estimate,
            'eps_actual': eps_actual,
            'eps_surprise_pct': eps_surprise_pct,
            'expected_move': expected_move,
            'sector': best.get('sector') or '',
            'market_cap': mcap,
            'stock_volume': stock_vol,
            'options_volume': options_vol,
            'open_interest': oi,
            'rv_1d_last_12q': rv_12q,
            'strategy': '',
            'strike': None,
            'premium': None,
            'score': None,
            'source': best.get('data_source'),
            'sources': sorted(group['sources'], key=lambda source: (source is not None, source or '')),
            'tier': _tier(group['sources']),
            'gap_pct': gap,
            'pre_high': pre_h,
            'pre_low': pre_l,
            # Most recent close BEFORE earnings_date — used to convert
            # the dollar-denominated expected_move to a percent for
            # recommended_structure()'s long-only SKIP guard.
            'prev_close': _first_non_null('prev_close'),
        })

    # Filter out names without options flow — earnings are only tradeable
    # via options for our use case, and a ticker with options_volume=0
    # (or NULL) means UW reported no options activity. AV-only
    # rows often have NULL options_volume because the field is UW-derived;
    # those long-tail names rarely have meaningful options markets anyway.
    # NULL → 0 → filtered.
    #
    # Weekly mode (Sunday) skips this filter (#396): UW (unusual_whales)
    # only enriches options_volume for the immediate forward window — for
    # next-week earnings dates that come from yahoo/AV, options_volume
    # is NULL until UW catches up Mon morning. On Sunday the brief's job
    # is informational ("here's what's coming") not tradeability ranking,
    # so dropping every row because UW hasn't refreshed produces an
    # empty list (the user sees "no earnings this week" despite ~5000
    # rows in the table for the next 5 weekdays).
    # Filter pipeline (refined 2026-05-11):
    #   1. AV ∩ UW source confirmation — both AlphaVantage AND Unusual
    #      Whales must list the (ticker, date). UW's curated daily list
    #      is the gate (~25-37 names/day); AV cross-confirms the date.
    #   2. options_volume > 0 — must have some daily flow
    #   3. open_interest > 1000 — drops tiny chains (real positions exist)
    #   4. mcap: no floor — let OI gate the micro-caps
    #
    # The Sunday weekly view relaxes (1) and (2) since UW/AV options
    # data is stale for next-week dates that haven't seen Friday's
    # close yet — see PR #398.
    # Filter is split into two layers:
    #   (a) liquidity floor — options_volume > 0 AND open_interest > 1000
    #       (always applied in daily mode; weak/illiquid chains have
    #        nothing to trade regardless of source confirmation)
    #   (b) source-confirmation gate — AV ∩ UW
    #       (bypassable via BRIEF_INCLUDE_UNCONFIRMED=1 for debug,
    #        tier-system tests, or legacy callers that want the
    #        pre-gate view)
    if mode == 'daily':
        earnings = [
            e for e in earnings
            if (e.get('options_volume') or 0) > 0
            and (e.get('open_interest') or 0) > 1000
        ]
        if os.environ.get('BRIEF_INCLUDE_UNCONFIRMED', '') != '1':
            earnings = [
                e for e in earnings
                if 'alphavantage' in (e.get('sources') or [])
                and 'unusual_whales' in (e.get('sources') or [])
            ]

    # Enrich BEFORE sorting so playability_score (move-magnitude ×
    # direction-consistency × log(options_volume)) drives the top-N
    # selection — not just after the cut. The intent is to surface
    # tickers that genuinely have high volatility AND consistent
    # post-earnings moves, which is exactly what the score captures
    # from the last 12 quarters of last_1d_reactions.
    #
    # Each row gains:
    #   - playability_score (None when no historical data available)
    #   - playability_archetype ('bullish_trend' | 'bearish_trend' |
    #     'reversal_play' | 'mixed' | 'quiet')
    #   - playability_n_q + the underlying inputs for the embed to render
    # See lib/earnings_reactions.py for the formula.
    try:
        from lib.earnings_reactions import enrich_with_playability
        enrich_with_playability(earnings)
    except Exception as e:
        # Don't fail the brief if the populator hasn't run yet — just log.
        logger.warning("playability enrichment skipped: %s", e)

    # Two-track split (added 2026-05-14):
    #   Track A "earnings"   → nQ ≥ 12 AND not Q1-SKIP. Full archetype +
    #                          confidence label rendered. Sorted by score.
    #   Track B "watchlist"  → nQ < 12 AND high flow (OI ≥ 50k AND vol ≥ 5k).
    #                          IPO-edge names like CRCL ($30B mcap, 768k OI)
    #                          surface here instead of being silently dropped.
    #                          No archetype/score — just flow stats + nQ.
    # The two lists are mutually exclusive — a ticker is in exactly one.
    # Daily mode only; weekly preview keeps the broader pre-split view.
    watchlist: list[dict] = []
    low_conviction: list[dict] = []
    if mode == 'daily' and os.environ.get('BRIEF_INCLUDE_UNCONFIRMED', '') != '1':
        # Source-of-truth chain for the Track A/B min-quarters gate:
        #   1. BRIEF_MIN_REACTION_QUARTERS env var (operator override)
        #   2. earnings_calibration.min_nq (latest sweep winner)
        #   3. DEFAULT_MIN_NQ from lib/earnings_reactions (Tier B)
        # Closes the wire-up gap where the brief's Track A/B split used
        # to bypass the sweep-driven min_nq even though
        # enrich_with_playability already gates the score against it.
        env_min_nq = os.environ.get('BRIEF_MIN_REACTION_QUARTERS')
        if env_min_nq is not None:
            min_nq = int(env_min_nq)
        else:
            try:
                from lib.earnings_reactions import get_earnings_calibration
                min_nq = int(get_earnings_calibration()['min_nq'])
            except Exception as e:
                logger.warning("calibration min_nq resolution failed (%s) — "
                               "defaulting to 12", type(e).__name__)
                min_nq = 12
        wl_min_oi  = int(os.environ.get('BRIEF_WATCHLIST_MIN_OI',  '50000'))
        wl_min_vol = int(os.environ.get('BRIEF_WATCHLIST_MIN_VOL', '5000'))

        before_n = len(earnings)
        next_earnings = []
        for e in earnings:
            nq = e.get('playability_n_q') or 0
            if nq >= min_nq:
                next_earnings.append(e)
            elif ((e.get('open_interest') or 0) >= wl_min_oi
                  and (e.get('options_volume') or 0) >= wl_min_vol):
                watchlist.append(e)
        earnings = next_earnings
        logger.info(
            "Two-track split: %d → Track A=%d (nQ≥%d), Track B=%d (OI≥%d & vol≥%d)",
            before_n, len(earnings), min_nq, len(watchlist), wl_min_oi, wl_min_vol,
        )

        # Route Q1 (SKIP) names to a separate `low_conviction` list
        # instead of dropping them entirely. Q1-scoring names are quiet
        # on earnings (e.g. HD averages 2.2% post-earnings moves) and
        # genuinely don't warrant a full playability row, but silently
        # dropping them hides whole-slate visibility — on a thin Monday
        # the brief collapsed to 2 rows with no trace of the other 5
        # gate-survivors, and on a normal day mega-caps like HD/XP/TOL
        # vanish without a trace. The embed renders these as a compact
        # `⤷ Also reporting (lower conviction): TICK, TICK, …` line per
        # bucket so the full slate is always visible without giving
        # below-baseline conviction names a full row each.
        try:
            from lib.earnings_reactions import score_quintile
            survivors = []
            for e in earnings:
                if score_quintile(e.get('playability_score')) == 'Q1':
                    low_conviction.append(e)
                else:
                    survivors.append(e)
            earnings = survivors
            if low_conviction:
                logger.info(
                    "Q1 routed to compact line: %d names — %s",
                    len(low_conviction),
                    ','.join(e['ticker'] for e in low_conviction),
                )
        except Exception as exc:
            logger.warning("Q1 routing skipped: %s", exc)

    # Sort Track A: playability_score DESC primary; OI/vol/mcap fallback.
    earnings.sort(key=lambda r: (
        r['date'],
        -(r.get('playability_score') or 0),  # DESC: vol × consistency × log(vol)
        -(r.get('open_interest')     or 0),  # DESC: OI fallback
        -(r.get('options_volume')    or 0),  # DESC: vol fallback
        -(r.get('market_cap')        or 0),  # DESC: mcap fallback
        r['tier'],                            # ASC: tier breaks ties
        r['ticker'],                          # ASC: alphabetical
    ))

    # Sort Track B: open_interest DESC (per user-locked policy 2026-05-14).
    # Watchlist names have no score so OI is the natural priority signal.
    watchlist.sort(key=lambda r: (
        r['date'],
        -(r.get('open_interest')     or 0),
        -(r.get('options_volume')    or 0),
        -(r.get('market_cap')        or 0),
        r['ticker'],
    ))

    # Cap at top_n AFTER the playability-driven sort so the cut keeps
    # the most-tradeable rows. ``top_n=0`` disables the cap (legacy).
    if top_n and top_n > 0:
        earnings = earnings[:top_n]

    return {'mode': mode, 'start': start, 'end': end,
            'earnings': earnings, 'watchlist': watchlist,
            'low_conviction': low_conviction}

# ── Yesterday-AMC reaction view (PR 3) ──────────────────────────────────────

def load_yesterday_amc_reactions(today: date, top_n: int = 5) -> list[dict]:
    """Yesterday's AMC reporters + today's pre-market gap reaction.

    The morning brief shows TODAY's earnings. But yesterday's AMC names
    (SBUX 4/28 PM, AMZN 4/29 PM, etc.) had their announcement drop AFTER
    yesterday's close — the actual market reaction lives in TODAY's
    pre-market gap. Surfacing those rows in the morning brief turns
    "what just happened?" into one glance.

    Walks back to the most recent prior weekday (skips Sat/Sun), filters
    AMC reporters with options_volume>0, JOINs today's market_data_daily
    for gap_pct, returns the top N by absolute gap. Skips rows where
    today's gap is NULL (the pre-market refresh hasn't run yet, or the
    ticker isn't in the daily fetcher universe).

    Returns a list of dicts ready for the embed builder. Each dict carries
    the same shape as load_earnings_for_brief rows so _row_line works.
    """
    try:
        from gcp.database import is_cloud_sql_configured, query_to_dataframe
    except ImportError:
        return []
    if not is_cloud_sql_configured():
        return []

    # Walk back to most recent weekday
    prior = today - timedelta(days=1)
    while prior.weekday() >= 5:  # Sat=5, Sun=6
        prior -= timedelta(days=1)

    sql = f"""
        SELECT ec.ticker, ec.earnings_date,
               MAX(ec.eps_estimate)      AS eps_estimate,
               MAX(ec.eps_actual)        AS eps_actual,
               MAX(ec.eps_surprise_pct)  AS eps_surprise_pct,
               MAX(ec.market_cap)        AS market_cap,
               MAX(ec.options_volume)    AS options_volume,
               MAX(ec.expected_move)     AS expected_move,
               md.gap_pct, md.pre_high, md.pre_low
          FROM earnings_calendar ec
          LEFT JOIN market_data_daily md
                 ON md.ticker = ec.ticker AND md.date = :today
         WHERE ec.earnings_date = :prior
           AND {earnings_not_retired_sql('ec')}
           AND ec.earnings_time = 'postmarket'
           AND COALESCE(ec.options_volume, 0) > 0
         GROUP BY ec.ticker, ec.earnings_date, md.gap_pct, md.pre_high, md.pre_low
    """
    df = query_to_dataframe(sql, {'today': today, 'prior': prior})
    if df.empty:
        return []

    rows = []
    for _, r in df.iterrows():
        gap = r.get('gap_pct')
        if gap is None or pd.isna(gap):
            # No reaction data yet — skip rather than render a useless row
            continue
        rows.append({
            'ticker': r['ticker'],
            'date': r['earnings_date'],
            'time': 'postmarket',
            'tier': 1,            # display-only (not used for sort here)
            'eps_estimate': r.get('eps_estimate'),
            'eps_actual': r.get('eps_actual'),
            'eps_surprise_pct': r.get('eps_surprise_pct'),
            'market_cap': r.get('market_cap'),
            'options_volume': r.get('options_volume'),
            'expected_move': r.get('expected_move'),
            'strategy': '',
            'strike': None, 'premium': None, 'score': None,
            'sources': [],
            'gap_pct': float(gap),
            'pre_high': r.get('pre_high'),
            'pre_low': r.get('pre_low'),
        })

    # Top by absolute gap (biggest movers first, regardless of direction)
    rows.sort(key=lambda x: -abs(x['gap_pct']))
    rows = rows[:top_n] if top_n else rows

    # Phase 1.6: attach event-conditional historical lean.
    # For each row, look up past quarters where this ticker had a
    # similar-shaped gap; classify as 'bullish gap play' / 'expect
    # reversal' / etc. so the renderer can surface a same-day lean.
    try:
        from lib.earnings_reactions import conditional_lean_summary
        for r in rows:
            r['conditional_lean'] = conditional_lean_summary(
                ticker=r['ticker'],
                reaction_basis='AMC',  # this loader is AMC-only
                actual_gap_pct=r['gap_pct'],
            )
    except Exception as e:
        logger.warning("conditional lean lookup skipped: %s", e)

    return rows


# ── Economic Events ─────────────────────────────────────────────────────────

def load_economic_events(today: date, days_ahead: int = 5) -> dict:
    """Query economic_events from Cloud SQL for today and upcoming days."""
    try:
        from gcp.database import is_cloud_sql_configured, query_to_dataframe
    except ImportError:
        return {'today': [], 'week': []}

    if not is_cloud_sql_configured():
        return {'today': [], 'week': []}

    end_date = today + timedelta(days=days_ahead)
    # Filter at SQL level:
    #   1. Mon-Fri only (DOW 1-5) — weekend rows are FRED metadata artifacts
    #   2. High + medium impact only (ForexFactory's red + orange folders)
    sql = """
        SELECT event_date, event_time, event_name, importance, actual, forecast, previous
        FROM economic_events
        WHERE event_date BETWEEN :start AND :end
          AND importance IN ('high', 'medium')
          AND EXTRACT(DOW FROM event_date) NOT IN (0, 6)
        ORDER BY event_date, importance DESC, event_time NULLS LAST
    """
    df = query_to_dataframe(sql, {'start': today, 'end': end_date})

    # Quality filter: for each date, if any row has a release time (from
    # ForexFactory), drop all TBD rows for that date (FRED duplicates without
    # times are lower quality). Only fall through to TBD rows when FF has
    # no coverage for that day.
    dates_with_times = set(
        df[df['event_time'].notna()]['event_date'].unique()
    )
    df = df[
        df['event_time'].notna()
        | ~df['event_date'].isin(dates_with_times)
    ].reset_index(drop=True)

    today_events, week_events = [], []
    for _, row in df.iterrows():
        ev = {
            'date': row['event_date'],
            'time': str(row['event_time'])[:5] if row.get('event_time') else '',
            'name': row['event_name'],
            'importance': row['importance'],
            'forecast': row.get('forecast') or '',
            'previous': row.get('previous') or '',
        }
        if row['event_date'] == today:
            today_events.append(ev)
        else:
            week_events.append(ev)

    return {'today': today_events, 'week': week_events}


# ── Catalyst-aware ORB window selection ─────────────────────────────────────

def select_orb_window(today_events: list) -> dict:
    """Pick the ORB window based on the day's economic calendar.

    Per docs/STRAT_METHODOLOGY.md §8:
      - 8:30 ET high-impact event   -> 15m
      - 10:00 ET high-impact event  -> 30m
      - No high-impact event before 10:30 ET -> 5m

    Returns ``{'window': '5m'|'15m'|'30m', 'reason': str}``.
    """
    high_impact = [
        e for e in (today_events or [])
        if (e.get('importance') or '').lower() == 'high'
    ]
    for ev in high_impact:
        t = (ev.get('time') or '')[:5]
        name = ev.get('name') or ''
        if t == '08:30':
            return {'window': '15m', 'reason': f'15-min ORB recommended (08:30 {name})'}
        if t == '10:00':
            return {'window': '30m', 'reason': f'30-min ORB recommended (10:00 {name})'}

    return {'window': '5m', 'reason': '5-min ORB (default scalp window, no high-impact catalyst)'}


# ── Brief Generation ────────────────────────────────────────────────────────

def _as_of_override() -> Optional[str]:
    """The active BRIEF_AS_OF value, or None when there isn't one.

    Blank and whitespace-only are deliberately "no override" — the brief
    then runs against today, live. Every consumer of BRIEF_AS_OF must ask
    this rather than test the raw env var for truthiness, because "  " is
    truthy while resolving to today: it would stamp a genuinely live
    canonical row as replay, enable allow_update on it, and suppress the
    Discord post, hiding the day's real brief from every live-only reader
    (Codex on #1098 round 4).
    """
    raw = os.environ.get("BRIEF_AS_OF")
    return raw.strip() if raw and raw.strip() else None


def _resolve_analysis_date() -> date:
    """Resolve the brief's analysis date.

    Honours `BRIEF_AS_OF=YYYY-MM-DD` for historical replay (Discord
    /replay command, ad-hoc backfills); otherwise the exchange's date
    (`market_today`), never the container's UTC date. Cutoffs after the
    exchange's date are rejected so a typo cannot give a blank brief.
    """
    raw = _as_of_override()
    if raw is None:
        return market_today()
    parsed = date.fromisoformat(raw)
    if parsed > market_today():
        raise ValueError(f"BRIEF_AS_OF {raw!r} is in the future")
    return parsed


def _strat_observation_clock(analysis_date: date) -> Optional[pd.Timestamp]:
    """The Strat observation clock for this run: None (now) live, and the
    brief's own 08:30 ET premarket clock on ``analysis_date`` for a BRIEF_AS_OF
    replay, so a replay's weekly and monthly periods, FTFC and recorded
    observation time describe that morning rather than the day it is rerun
    (Codex on #1714)."""
    if _as_of_override() is None:
        return None
    return pd.Timestamp(analysis_date.isoformat() + ' 08:30', tz=ET_NAME)


def _resolve_brief_tickers(default_tickers: list[str]) -> list[str]:
    """Resolve the ticker list the brief runs against.

    Resolution order (first non-empty wins):
      1. ``BRIEF_TICKERS`` env var — one-off / replay invocations that
         focus on a specific subset. Accepts comma-, semicolon-, or
         space-separated values; semicolon needed because gcloud's
         ``--update-env-vars`` uses comma as its OWN delimiter.
      2. Cloud SQL ``watchlists`` filtered by ``in_brief = TRUE`` —
         the production source of truth for "what shows in the brief".
         Lets users add peer tickers (NVDA, AMD, …) to the watchlist
         for /similar lookups WITHOUT bloating the morning Discord
         message — only ETFs/index tickers carry ``in_brief = TRUE``.
      3. ``default_tickers`` (cfg.market.tickers) — local-dev fallback.
    """
    raw = os.environ.get("BRIEF_TICKERS")
    if raw and raw.strip():
        # Normalize all separators to whitespace, then split.
        normalized = raw.replace(',', ' ').replace(';', ' ')
        parts = [t.strip().upper() for t in normalized.split() if t.strip()]
        if parts:
            return parts

    # Cloud SQL — the in_brief column gates per-surface inclusion.
    try:
        from gcp.fetchers._watchlist import load_watchlist
        wl = load_watchlist(surface='brief')
        if wl:
            logger.info(
                "brief tickers resolved from Cloud SQL watchlists "
                "(in_brief=TRUE): %s", wl,
            )
            return wl
    except Exception as exc:
        logger.warning("brief watchlist load failed (%s); using config default", exc)

    return default_tickers


def _level_params_query(sql: str, params: dict):
    """The strict reader load_level_params runs on: a failed query or a
    missing table raises (CLAUDE.md 3.7), never an empty frame."""
    from gcp import database  # noqa: PLC0415
    return database.query_to_dataframe_strict(sql, params)


def _replay_read_kind() -> str:
    """The replay.premarket read a brief under a replay run takes its session
    premarket from (FEAT-REPLAY-001 Design 5): the late refresh's 09:20 read
    with BRIEF_RUN_SLOT=late, the 08:20 refresh's otherwise."""
    return 'refresh_0920' if _resolve_run_slot() == 'late' else 'refresh_0820'


REPLAY_RUN_TICKERS_SQL = "SELECT tickers FROM replay.runs WHERE replay_run_id = :r"


def _replay_brief_tickers(run_id: str) -> list[str]:
    """The tickers a brief under a replay run builds (#2266, as the insight's
    Choice 15): BRIEF_TICKERS when set, else the run's tickers from
    replay.runs. A ticker outside the run, or a run that is not there,
    raises ReplayConfigError, before any other read."""
    from gcp import database  # noqa: PLC0415
    frame = database.query_to_dataframe_strict(REPLAY_RUN_TICKERS_SQL, {'r': run_id})
    if frame.empty:
        raise ReplayConfigError(f"replay run {run_id!r} is not in replay.runs")
    run_tickers = [str(t).strip().upper() for t in frame.iloc[0]['tickers']]
    raw = os.environ.get("BRIEF_TICKERS")
    if raw and raw.strip():
        parts = [t.strip().upper() for t in raw.replace(',', ' ').replace(';', ' ').split()
                 if t.strip()]
        outside = [t for t in parts if t not in run_tickers]
        if outside:
            raise ReplayConfigError(
                f"BRIEF_TICKERS names {', '.join(outside)}, outside replay run {run_id!r} "
                f"({', '.join(run_tickers)})")
        if parts:
            return parts
    return run_tickers


def _strict_read(sql: str, params: dict):
    """gcp.database's strict reader: a failed query raises (CLAUDE.md 3.7),
    never an empty frame. The dry run's bars and cutoff reads go through it."""
    from gcp import database  # noqa: PLC0415
    return database.query_to_dataframe_strict(sql, params)


# The nightly's own premarket bars statement
# (gcp/fetchers/fetch_market_data.py, compute_and_upsert_daily_indicators).
PREMARKET_BARS_SQL = (
    "SELECT ts, open, high, low, close, volume FROM market_data_intraday "
    "WHERE ticker = :ticker AND interval = '1min' AND ts >= :start AND ts < :end "
    "ORDER BY ts"
)


def _bar_price(value) -> str:
    """A stored or recomputed price for the dry run's line; a missing one is
    the word, never a number."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 'unavailable'
    return f"{number:.4f}" if number == number else 'unavailable'


def _finite_number(value, *, zero_ok: bool) -> Optional[float]:
    """`value` as a finite float above zero, or at zero too with `zero_ok`;
    None for anything else (missing, a bool, text, NaN, an infinity)."""
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number == float('inf'):
        return None
    return number if number > 0 or (zero_ok and number == 0) else None


def _positive_number(value) -> Optional[float]:
    """`value` as a positive finite float, or None."""
    return _finite_number(value, zero_ok=False)


def _non_negative_number(value) -> Optional[float]:
    """`value` as a finite float at or above zero, or None: what
    lib.indicators.premarket_print_filter accepts as a threshold. A
    calibrated threshold of zero is a value there (its rule runs at zero
    distance), where an ATR of zero is not."""
    return _finite_number(value, zero_ok=True)


def _recorded_premarket_filter(stored_params) -> Optional[dict]:
    """The print filter the session's original premarket run recorded, read
    from its market_data_daily.pre_filter_params (the block
    lib.strat_levels.premarket_filter_inputs builds: `atr` at the root, each
    threshold under its policy key as {'value', 'status', ...}).

    Returns {'atr', 'stale_print_atr', 'spike_atr', 'params'} for
    premarket_snapshot's `recorded_filter`, or None when the block is absent
    or unreadable, the ATR is missing or not positive, either threshold's
    value is missing, negative or not finite (zero is a value), or a
    threshold's status is not ok. Nothing is filled in from today's
    calibration."""
    from lib.strat_levels import (  # noqa: PLC0415
        PARAM_OK, PM_SPIKE_KEY, PM_STALE_PRINT_KEY, parse_level_basis,
    )
    record = parse_level_basis(stored_params)
    if not record:
        return None
    atr = _positive_number(record.get('atr'))
    thresholds = {}
    for key in (PM_STALE_PRINT_KEY, PM_SPIKE_KEY):
        entry = record.get(key)
        if not isinstance(entry, dict) or entry.get('status') != PARAM_OK:
            return None
        thresholds[key] = _non_negative_number(entry.get('value'))
    if atr is None or any(v is None for v in thresholds.values()):
        return None
    kept = ('atr_basis', 'atr', 'policy_effective_from', PM_STALE_PRINT_KEY, PM_SPIKE_KEY)
    return {'atr': atr, 'stale_print_atr': thresholds[PM_STALE_PRINT_KEY],
            'spike_atr': thresholds[PM_SPIKE_KEY],
            'params': {k: record[k] for k in kept if k in record}}


def _premarket_from_bars(ticker: str, session_date: date, prior: dict, level_params,
                         query_fn, *, stored=None) -> tuple[Optional[dict], str]:
    """The dry run's premarket snapshot for one ticker, recomputed from the
    session's stored one-minute bars as the original brief would have seen
    them (FEAT-PLAYBOOK-001 B10). Returns (snapshot, line): the eleven
    PREMARKET_COLUMNS values, or None when nothing was recomputed, and the
    line to print.

    The bars stop at the cutoff the original brief recorded,
    level_basis.premarket.fetched_at of the session's LIVE premarket_analysis
    row, and at 09:30 Eastern if that is earlier. market_data_daily's
    pre_fetched_at is never the cutoff: the nightly and the later refresh
    rewrite it. The filter runs with the ATR and thresholds the session's
    stored row recorded (`stored`, that row: pre_filter_params), not the ones
    loaded today; `level_params` and `prior`'s ATR are only shown beside
    them. `prior` gives the prior close and open.

    No recorded cutoff, no recorded parameters, no bars, or a live basis of
    a rule version this image does not know or cannot read: None, with the
    line saying which, and the caller keeps the stored snapshot. Both reads
    go through `query_fn`, which must raise on a failed query; that
    propagates. It writes nothing.
    """
    from gcp.fetchers.fetch_market_data import premarket_snapshot  # noqa: PLC0415
    from lib.strat_levels import (  # noqa: PLC0415
        REFUSED_RULE_VERSION_STATUSES, premarket_filter_inputs, read_live_level_basis,
        rule_version_status,
    )

    get = stored.get if stored is not None else (lambda _key, default=None: default)
    head = f"[brief:{ticker}]"
    was = (f"stored high={_bar_price(get('pre_high'))} "
           f"stored low={_bar_price(get('pre_low'))}")

    basis = read_live_level_basis(query_fn, ticker, session_date)
    if isinstance(basis, dict):
        # A basis of a rule version this image does not know, or cannot
        # read, is not read for its cutoff either: the stored values are
        # kept (unknown rule version spec, Design 3).
        recorded_rule = basis.get('rule_version')
        status = rule_version_status(recorded_rule)
        if status in REFUSED_RULE_VERSION_STATUSES:
            return None, (f"{head} rule version unavailable: {recorded_rule!r} is {status} "
                          f"{was} (kept)")
    fetched_at = ((basis or {}).get('premarket') or {}).get('fetched_at')
    cutoff = None
    if fetched_at is not None:
        try:
            cutoff = as_utc_instant(_gamma_snapshot_instant(fetched_at))
        except (TypeError, ValueError):
            cutoff = None
    if cutoff is None:
        return None, f"{head} premarket cutoff unavailable: {was} (kept)"

    recorded = _recorded_premarket_filter(get('pre_filter_params'))
    if recorded is None:
        return None, (f"{head} premarket filter parameters unavailable: "
                      f"cutoff={cutoff.isoformat()} {was} (kept)")

    start, market_open = eastern_bounds_utc(session_date, time(4, 0), time(9, 30))
    end = min(cutoff, market_open)
    bars = query_fn(PREMARKET_BARS_SQL, {'ticker': ticker.upper(), 'start': start, 'end': end})
    snapshot = None
    if bars is not None and not bars.empty:
        snapshot = premarket_snapshot(ticker, session_date, bars, prior, level_params, cutoff,
                                      recorded_filter=recorded)
    if snapshot is None:
        return None, (f"{head} premarket bars unavailable: "
                      f"cutoff={cutoff.isoformat()} {was} (kept)")

    today_atr = None
    if level_params is not None:
        today_atr = premarket_filter_inputs(
            level_params, {'atr_14': prior.get('atr_14'), 'atr_5': prior.get('atr_5')})['params']['atr']
    return snapshot, (
        f"{head} premarket from bars: cutoff={cutoff.isoformat()} {was} "
        f"recomputed high={_bar_price(snapshot['pre_high'])} "
        f"recomputed low={_bar_price(snapshot['pre_low'])} "
        f"bars={len(bars)} recorded atr={_bar_price(recorded['atr'])} "
        f"today atr={_bar_price(today_atr)}")


def generate_premarket_brief(cfg=None, data_dir: str = None, *,
                             no_persist: bool = False,
                             premarket_from_bars: bool = False,
                             tickers: Optional[list] = None) -> dict:
    """Generate pre-market brief for all tickers.

    Returns a dict with per-ticker analysis and economic events.

    Honours BRIEF_AS_OF (historical replay) and BRIEF_TICKERS (override
    the config ticker list) — used by the Discord /replay command and
    ad-hoc backfills.

    `no_persist` (the dry run, --no-persist) skips the two writes this
    function makes on its own, the null-close cleanup of market_data_daily
    and the strat_levels upsert, and prints one line for each skip. It makes
    every decision a run that writes makes: the stale-source refusal that
    guards the upsert (lib.strat_levels.check_source_freshness, the function
    persist_level_map calls) runs in the dry run too, and marks a ticker
    STALE_DAILY_DATA, or PLAYBOOK_FAILED when the check itself fails, as the
    run that writes does. What a dry run cannot reproduce is a failure of the
    write itself (a connection or an upsert that raises), which marks the
    ticker PLAYBOOK_FAILED only in a run that writes.

    `premarket_from_bars` (BRIEF_PREMARKET_FROM_BARS=true, a dry run only)
    recomputes each ticker's premarket snapshot from the stored one-minute
    bars up to the original brief's cutoff (_premarket_from_bars) and uses
    it in place of the stored pre_* values, in memory. A failed read there
    raises out of this function.

    Under a replay run (REPLAY_RUN_ID, FEAT-REPLAY-001 Design 5) the session
    premarket is the run's replay.premarket row (gcp.replay_store
    .read_premarket; a missing row raises ReplayRowMissing), the null-close
    cleanup does not run, the levels go to replay.strat_levels, and a
    ReplayWriteRefused or ReplayRowMissing is never caught here. `tickers`
    (main's, from the run) replaces the BRIEF_TICKERS resolution.
    """
    if premarket_from_bars and not no_persist:
        raise ValueError("premarket_from_bars is a dry run's option: it needs no_persist")
    if cfg is None:
        cfg = load_config()

    data_dir = data_dir or cfg.market.data_dir
    tickers = list(tickers) if tickers is not None else _resolve_brief_tickers(cfg.market.tickers)
    replay_run = current_run()
    signal_threshold = cfg.signal.premarket_signal_threshold
    building_threshold = cfg.signal.premarket_building_threshold

    analysis_date = _resolve_analysis_date()

    # The per-ticker level parameters in force on the session, read once for
    # every ticker of the run (FEAT-STRAT-001). A missing table or a failed
    # query raises LevelParamsUnavailable here, before any ticker is built,
    # so the brief exits non-zero without writing a row.
    level_params = load_level_params(_level_params_query, tickers, analysis_date)

    loader = DataLoader(data_dir=data_dir)
    strat = StratClassifier(strat_config=cfg.strat)
    brief = {
        'date': analysis_date.strftime('%a %b %d, %Y'),
        'analysis_date': analysis_date,
        'tickers': {},
        # The weights the TF bias was scored with, for the overview prompt.
        'ftfc_weights': strat.ftfc_weights,
    }

    for ticker in tickers:
        df = loader.load_daily(ticker, on_stale='warn')
        if df.empty or len(df) < 2:
            brief['tickers'][ticker] = {'status': 'NO DATA'}
            continue

        # Honour BRIEF_AS_OF — historical replays must NOT see bars after
        # analysis_date or the strat classifier / level builder will read
        # future data via df.iloc[-1] / df.iloc[-2]. The brief on a real
        # morning runs at 8:30 AM ET when today's daily row doesn't exist
        # yet, so the natural "yesterday" cutoff is `< analysis_date`
        # (strict less-than). On replay, we apply the same filter so
        # df.iloc[-1] is the last trading day BEFORE the replay date —
        # matching the data the brief would have seen at run time.
        cutoff = pd.Timestamp(analysis_date)
        if isinstance(df.index, pd.DatetimeIndex):
            idx = df.index.tz_localize(None) if df.index.tz is not None else df.index
            df = df.loc[idx < cutoff]
            if df.empty or len(df) < 2:
                brief['tickers'][ticker] = {'status': 'NO DATA'}
                continue

        close_col = 'Close' if 'Close' in df.columns else 'Last'

        # Defensive: drop rows with null close. Some upstream fetchers
        # have inserted placeholder rows with NULL OHLCV (data_source
        # NULL, observed 2026-04-30 — 43 tickers got a 4/29 NULL row
        # at 06:44 EDT). Without this filter df.iloc[-1] picks the
        # null row and curr_close=None propagates to build_level_map,
        # which crashes in compute_current_levels at
        # `max(float(today['_high']), current_price)`.
        before_n = len(df)
        df = df[df[close_col].notna()]
        dropped = before_n - len(df)
        if dropped:
            logger.warning(
                "[brief:%s] dropped %d row(s) with null close "
                "(stale placeholder); falling back to last valid row",
                ticker, dropped,
            )
            # Opportunistic cleanup so future runs don't re-encounter
            # these rows. Fire-and-forget — failure here is non-fatal.
            if no_persist:
                print(f"[brief:{ticker}] null-close cleanup skipped (no-persist)",
                      file=sys.stderr, flush=True)
            elif replay_run is not None:
                print(f"[brief:{ticker}] null-close cleanup skipped (replay run {replay_run})",
                      file=sys.stderr, flush=True)
            else:
                _delete_null_close_rows(ticker, analysis_date)
        if df.empty or len(df) < 2:
            brief['tickers'][ticker] = {'status': 'NO DATA (all rows null)'}
            continue

        df = add_brief_indicators(df, close_col=close_col)

        latest = df.iloc[-1]       # yesterday (most recent trading day)
        prior = df.iloc[-2]        # day before yesterday

        # ── Data freshness gate (Track B audit G.P0.4 / G.P0.5) ─────
        # Resolve the timestamp of the last good bar and decide if
        # the brief is operating on stale data. On a stuck-fetcher
        # day (the audit's repro), `latest.name` is yesterday's
        # closed-week-ago date and we MUST surface that — silently
        # republishing 4-27 data as 5-7 is exactly what the audit
        # caught. When stale, mark status='STALE_DAILY_DATA' and
        # short-circuit the per-ticker compute so we don't pretend
        # the analysis is current. The history row still records
        # the metadata + a notes string for the audit trail; only
        # the canonical premarket_analysis row is suppressed (mirrors
        # the existing PLAYBOOK_FAILED contract).
        last_bar_ts = latest.name
        last_bar_date_obj = (
            last_bar_ts.date() if hasattr(last_bar_ts, 'date') else None
        )
        # Anchor `data_as_of` to 16:00 ET (America/New_York market close) on
        # the bar's date, regardless of whether `latest.name` came in as
        # a tz-naive UTC midnight, a tz-aware UTC timestamp, or a plain
        # date object. The W6 v1 writer used `latest.name` directly,
        # which renders pandas DatetimeIndex's UTC midnight as
        # "20:00 EDT the prior day" in ET — confusing for validation
        # ("why am I seeing 8 PM market-close data?"). Anchoring to
        # the bar's market close makes the persisted timestamp
        # unambiguous in both UTC (e.g. 20:00 UTC for an EDT bar) and
        # ET (16:00 EDT) — readers see the bar's date AND the
        # market-close hour, exactly the semantic meaning of "this
        # daily bar's data".
        if last_bar_date_obj is not None:
            data_as_of_anchored = (
                pd.Timestamp(last_bar_date_obj)
                .tz_localize(ET_NAME)
                .replace(hour=16, minute=0, second=0)
            )
        else:
            # Defensive fallback for synthetic data without a parseable
            # index — keep the original timestamp shape so persistence
            # doesn't error.
            data_as_of_anchored = last_bar_ts
        is_stale, gap_days, freshness_status = _resolve_data_freshness(
            last_bar_date_obj, analysis_date,
        )
        if is_stale:
            logger.warning(
                "[brief:%s] STALE_DAILY_DATA — last bar %s, analysis_date %s, "
                "gap=%d calendar day(s); skipping per-ticker analysis to avoid "
                "republishing stale signals. See Track B audit G.P0.4.",
                ticker, last_bar_date_obj, analysis_date, gap_days,
            )
            brief['tickers'][ticker] = {
                'status': 'STALE_DAILY_DATA',
                'data_as_of': data_as_of_anchored,
                'data_freshness_status': freshness_status,
                'freshness_gap_days': gap_days,
            }
            continue

        rsi = latest.get(cfg.indicator.rsi_col, 50)

        # ── Previous day context ────────────────────────────────────────
        prev_close = _safe_float(prior.get(close_col))
        curr_close = _safe_float(latest.get(close_col))
        change_pct = None
        if prev_close and curr_close and prev_close > 0:
            change_pct = (curr_close - prev_close) / prev_close * 100

        # Relative volume: the last session's volume over the mean of the 20
        # sessions before it (lib.indicators.relative_volume, the one
        # definition). No value with fewer than 20 prior sessions.
        latest_vol = _safe_float(latest.get('Volume'))
        rvol = _safe_float(relative_volume(df['Volume'], 20).iloc[-1])

        # ── Key levels ──────────────────────────────────────────────────
        sma200 = _safe_float(latest.get('SMA200'))
        ema9 = _safe_float(latest.get('EMA9'))
        ema20 = _safe_float(latest.get('EMA20'))
        bb_upper = _safe_float(latest.get('BB_Upper'))
        bb_lower = _safe_float(latest.get('BB_Lower'))
        atr14 = _safe_float(latest.get('ATR14'))
        atr5 = _safe_float(latest.get('ATR5'))
        macd = _safe_float(latest.get('MACD'))
        macd_sig = _safe_float(latest.get('MACD_Signal'))
        stoch_k = _safe_float(latest.get('StochRSI_K'))
        stoch_d = _safe_float(latest.get('StochRSI_D'))
        vol_20d = _safe_float(latest.get('volatility_20d'))

        above_sma200 = (curr_close > sma200) if (curr_close and sma200) else None

        # ── Strat / FTFC ────────────────────────────────────────────────
        # Single source of truth: lib.strat.compute_strat_status is the
        # same helper the LLM analyst calls (lib/agents/summarizers.py),
        # so the brief and the AI report agree on candle / combo / FTFC.
        # PR #101 renamed timeframe keys to match RESAMPLE_RULES (1d/1w/1mo).
        # The weighted candle vote (ftfc_score, displayed as "TF bias") is
        # what the signal gate reads. FTFC proper, price versus each current
        # period's open, uses the brief's own price (curr_close, the latest
        # completed daily close) over the premarket frames: display and
        # storage only, never a gate input.
        strat_clock = _strat_observation_clock(analysis_date)
        strat_status = compute_strat_status(
            ticker, df=df, timeframes=['1d', '1w', '1mo'], strat_config=cfg.strat,
            as_of=strat_clock, inclusive_today=strat_clock is None,
            observed_price=curr_close, observed_price_session=last_bar_date_obj,
            price_provenance='latest_completed_close',
            continuity_timeframes=cfg.strat.continuity_timeframes_premarket,
        )
        tf_continuity, tf_continuity_frames = timeframe_continuity_record(
            strat_status.get('timeframe_continuity'))
        if strat_status.get('available'):
            daily_strat = strat_status['last_candle']
            daily_combo = strat_status.get('in_force_combo')
            daily_setup = strat_status.get('strat_setup', False)
            ftfc_score = strat_status.get('ftfc_score', 0.0)
            ftfc_dir = strat_status.get('ftfc_direction', 'mixed')
            ftfc_labels = strat_status.get('ftfc_labels', {}) or {}
        else:
            # FEAT-STRAT-001: unavailable stays unavailable ('X', no score,
            # no direction), never an inside bar with a neutral score.
            # The signal gate below reads a None direction as mixed.
            daily_strat = 'X'
            daily_combo = None
            daily_setup = False
            ftfc_score = None
            ftfc_dir = None
            ftfc_labels = {}

        # ── Signal conditions ───────────────────────────────────────────
        # RSI bands are the ticker's own: the ticker_calibration row in force
        # on analysis_date, through the resolver the signal monitor uses
        # (Tier A), else its Tier-B constants (FEAT-SIGNAL-001, 2026-11-11
        # spec). Replays read the row in force on the replayed session.
        rsi_bands = resolve_rsi_bands(ticker, as_of=analysis_date)
        rsi_band_tier = (rsi_bands['call_tier'] if rsi_bands['call_tier'] == rsi_bands['put_tier']
                         else f"{rsi_bands['call_tier']}/{rsi_bands['put_tier']}")
        logger.info(
            "[brief:%s] RSI bands call=%s put=%s tier=%s calibration_date=%s",
            ticker, rsi_bands['call'], rsi_bands['put'], rsi_band_tier,
            rsi_bands['calibration_date'],
        )
        call_score, _ = check_call_conditions(latest, rsi_range=rsi_bands['call'])
        put_score, _ = check_put_conditions(latest, rsi_range=rsi_bands['put'])
        signal_status = _resolve_signal_status(
            call_score=call_score,
            put_score=put_score,
            ftfc_direction=ftfc_dir,
            signal_threshold=signal_threshold,
            building_threshold=building_threshold,
        )

        consec_up = int(latest.get('Consecutive_Up', 0))
        consec_down = int(latest.get('Consecutive_Down', 0))

        brief['tickers'][ticker] = {
            # Price & change
            'price': curr_close,
            'change_pct': change_pct,
            'prev_day_high': _safe_float(latest.get('High')),
            'prev_day_low': _safe_float(latest.get('Low')),
            'prev_day_open': _safe_float(latest.get('Open')),
            'prev_day_close': curr_close,
            'prev_day_volume': latest_vol,
            'rvol': rvol,
            # Indicators
            'rsi': _safe_float(rsi),
            'rsi_direction': 'down' if (rsi and rsi < 50) else 'up',
            'stoch_k': stoch_k,
            'stoch_d': stoch_d,
            'macd': macd,
            'macd_signal_val': macd_sig,
            'macd_cross': _macd_cross(macd, macd_sig),
            # Key levels
            'sma200': sma200,
            'ema9': ema9,
            'ema20': ema20,
            'bb_upper': bb_upper,
            'bb_lower': bb_lower,
            'atr14': atr14,
            'atr5': atr5,
            'above_sma200': above_sma200,
            'vol_regime': _vol_regime(vol_20d),
            'volatility_20d': vol_20d,
            # Signal / strat
            'consecutive_up': consec_up,
            'consecutive_down': consec_down,
            'signal_status': signal_status,
            'rsi_call_band': rsi_bands['call'],
            'rsi_put_band': rsi_bands['put'],
            'rsi_band_tier': rsi_band_tier,
            'rsi_band_calibration_date': rsi_bands['calibration_date'],
            'strat_candle': daily_strat,
            'strat_combo': daily_combo,
            'strat_setup': bool(daily_setup),
            'strat_available': bool(strat_status.get('available')),
            'strat_reason': None if strat_status.get('available') else strat_status.get('reason'),
            'strat_observation_ts': strat_status.get('observation_ts'),
            'ftfc_score': float(ftfc_score) if ftfc_score is not None else None,
            'ftfc_direction': ftfc_dir,
            'ftfc_labels': {k: v for k, v in ftfc_labels.items()},
            # FTFC proper (price-open-v1): display and storage only.
            'tf_continuity': tf_continuity,
            'tf_continuity_frames': tf_continuity_frames,
            # Track B audit G.P0.5 — record which OHLCV bar the
            # analysis used so freshness audits don't need joins.
            # `data_as_of_anchored` is normalized to 16:00 ET on the
            # bar's date (W11) so any reader sees an unambiguous
            # market-close-time anchor instead of pandas's default
            # UTC-midnight rendering ("20:00 EDT prior day").
            'data_as_of': data_as_of_anchored,
            'data_freshness_status': freshness_status,
            'freshness_gap_days': gap_days,
        }

        # Track 1 (REALTIME_OPTIONS_MULTITRACK_PLAN.md): record the
        # gamma-data freshness tier for the per-brief footer in
        # _build_overview_embed. Cheap metadata-only probe (2 single-
        # row queries); the full GEX math stays in the insight
        # pipeline. data_source ∈ {'realtime','eod_fallback',
        # 'stale_fallback','unavailable'}.
        gamma_meta = _load_gamma_freshness(ticker, analysis_date)
        brief['tickers'][ticker]['gamma_data_source'] = gamma_meta['data_source']
        brief['tickers'][ticker]['gamma_market_session'] = gamma_meta.get('market_session')
        brief['tickers'][ticker]['gamma_snapshot_ts'] = gamma_meta['snapshot_ts']
        brief['tickers'][ticker]['gamma_snapshot_date'] = gamma_meta['snapshot_date']
        brief['tickers'][ticker]['gamma_days_behind'] = gamma_meta['days_behind']

    # ── Brief-level data freshness summary (Track B G.P0.5) ─────────
    # Aggregate across the per-ticker data_as_of stamps so the
    # overview embed can render a single "Based on data from X to Y"
    # line. When tickers diverge (rare but possible if one fetcher
    # was up-to-date and another wasn't) we show the spread; when
    # they converge it collapses to a single date.
    as_of_values = [
        d.get('data_as_of')
        for d in brief.get('tickers', {}).values()
        if d.get('data_as_of') is not None
    ]
    any_stale = any(
        d.get('data_freshness_status') == 'STALE_DAILY_DATA'
        for d in brief.get('tickers', {}).values()
    )
    if as_of_values:
        brief['data_freshness_summary'] = _format_data_freshness_summary(
            earliest_as_of=min(as_of_values),
            latest_as_of=max(as_of_values),
            analysis_date=analysis_date,
            any_stale=any_stale,
        )
    else:
        brief['data_freshness_summary'] = None

    # Earnings: weekday → today's; Sunday → upcoming week's. Cap aligned
    # with the daily fetch job so the brief surfaces the same names that
    # actually have intraday bars in Cloud SQL. Uses the resolved
    # analysis_date (honours BRIEF_AS_OF) so historical replays show
    # the earnings calendar as it was on that date.
    today = analysis_date
    is_sunday = today.weekday() == 6
    brief_top_n = int(os.environ.get('BRIEF_MAX_EARNINGS', '25'))
    brief['earnings'] = load_earnings_for_brief(today, weekly=is_sunday, top_n=brief_top_n)

    # Yesterday's AMC reporters with today's pre-market gap (PR 3).
    # Skipped on Sundays — the weekly view is forward-looking, no
    # yesterday-AMC angle. Disable via BRIEF_AMC_REACTIONS=0.
    if not is_sunday and os.environ.get('BRIEF_AMC_REACTIONS', '1') != '0':
        try:
            top_amc = int(os.environ.get('BRIEF_AMC_REACTIONS_TOP', '5'))
            brief['earnings']['yesterday_amc_reactions'] = load_yesterday_amc_reactions(
                today, top_n=top_amc)
        except Exception as e:
            logger.warning("yesterday-AMC-reactions load failed: %s", e)

    # Economic events: Sunday brief needs a full week lookahead, weekday needs ~5 days
    brief['events'] = load_economic_events(today, days_ahead=7 if is_sunday else 5)

    # Catalyst-aware ORB window — applies to every ticker in this brief.
    orb_choice = select_orb_window(brief['events'].get('today', []))
    brief['recommended_orb_window'] = orb_choice['window']
    brief['recommended_orb_reason'] = orb_choice['reason']

    # Per-ticker level map + playbook string. Skip silently for NO DATA tickers.
    #
    # Diagnostic: writes to stderr (unbuffered) so every step is captured
    # in Cloud Logging regardless of stdout buffering. After the loop is
    # known-good these can be reduced to a single per-ticker info log.
    print(f"[brief] entering playbook loop with {len(brief.get('tickers', {}))} tickers: "
          f"{list(brief.get('tickers', {}).keys())}",
          file=sys.stderr, flush=True)
    # A failed strict read of the dry run's premarket recompute: re-raised
    # by the playbook block's handler instead of becoming PLAYBOOK_FAILED.
    strict_read_failure = None
    for ticker, d in brief.get('tickers', {}).items():
        print(f"[brief:{ticker}] status={d.get('status')} price={d.get('price')}",
              file=sys.stderr, flush=True)
        if d.get('status') == 'NO DATA':
            print(f"[brief:{ticker}] skip (NO DATA)", file=sys.stderr, flush=True)
            continue
        # Track B audit (Codex P1 review on PR #336): the playbook
        # block dereferences d['price'] / d.get('atr14') etc., which
        # are not populated on STALE_DAILY_DATA rows. Pre-fix the
        # try/except below caught the resulting KeyError as a
        # PLAYBOOK_FAILED, which clobbered the intended stale notes
        # and canonical-skip behavior. Skip stale rows here so the
        # status set upstream survives all the way through to
        # persist_to_cloud_sql.
        if d.get('status') == 'STALE_DAILY_DATA':
            print(f"[brief:{ticker}] skip (STALE_DAILY_DATA)",
                  file=sys.stderr, flush=True)
            continue
        try:
            df = loader.load_daily(ticker, on_stale='warn')
            print(f"[brief:{ticker}] load_daily → {len(df)} rows", file=sys.stderr, flush=True)
            if df.empty:
                continue
            # The session's OWN premarket snapshot (the row dated
            # analysis_date, written by fetch-premarket-refresh at 08:20 ET),
            # read before the frame is cut to prior sessions. The prior
            # day's pre_* is never this session's (FEAT-STRAT-001).
            if replay_run is not None:
                # A replay run: the run's own premarket read (FEAT-REPLAY-001).
                session_premarket = read_premarket(
                    _strict_read, replay_run, ticker, analysis_date, _replay_read_kind())
            else:
                session_premarket = premarket_snapshot_from_daily(df, analysis_date)
            stored_row = session_row_from_daily(df, analysis_date) if premarket_from_bars else None
            # Same as_of cutoff applied above for the strat block — keep
            # the level map honest on historical replays so PDH/PDL/PWH
            # / etc. don't silently leak future bars (e.g. ARM 4/20
            # replay reading 2026-04-24's high as PDH).
            cutoff = pd.Timestamp(analysis_date)
            if isinstance(df.index, pd.DatetimeIndex):
                idx = df.index.tz_localize(None) if df.index.tz is not None else df.index
                df = df.loc[idx < cutoff]
                if df.empty or len(df) < 2:
                    print(f"[brief:{ticker}] insufficient bars before {analysis_date}",
                          file=sys.stderr, flush=True)
                    continue
            # The last completed session's ATR(14) and ATR(5), as the brief
            # computed them above; the policy's atr_basis picks the one every
            # distance is measured in. Missing ATR gives no trigger on either
            # side (reason atr_unavailable).
            atrs = {'atr_14': d.get('atr14'), 'atr_5': d.get('atr5')}
            if premarket_from_bars:
                # The dry run's recompute from the stored bars, in memory. The
                # prior close is the brief's own (d['price'], the last
                # completed session's close); the prior open rides on the
                # computation's report and sets no column. The two reads are
                # strict: a failed one ends the run (re-raised below), it is
                # never a PLAYBOOK_FAILED row of the printout.
                with_close = df[df['Close'].notna()] if 'Close' in df.columns else df.iloc[0:0]
                prior_open = (with_close['Open'].iloc[-1]
                              if len(with_close) and 'Open' in with_close.columns else None)
                prior_inputs = {
                    'close': d.get('price'),
                    'open': float(prior_open) if prior_open is not None and pd.notna(prior_open) else None,
                    **atrs,
                }
                try:
                    recomputed, line = _premarket_from_bars(
                        ticker, analysis_date, prior_inputs, level_params[ticker.upper()],
                        _strict_read, stored=stored_row)
                except Exception as exc:
                    strict_read_failure = exc
                    raise
                print(line, flush=True)
                if recomputed is not None:
                    replaced = stored_row.copy()
                    for column, value in recomputed.items():
                        replaced[column] = value
                    session_premarket = premarket_snapshot_from_row(replaced, analysis_date)
            session_levels = build_session_levels(
                ticker, analysis_date, df, atrs, session_premarket,
                level_params[ticker.upper()],
                daily_strat_class=str(d.get('strat_candle') or ''),
            )
            atr_for_filter = session_levels.atr
            level_map = session_levels.to_level_map()
            d['level_basis'] = session_levels.to_basis()
            d['premarket_status'] = session_levels.premarket_status
            print(f"[brief:{ticker}] build_session_levels → {len(level_map.levels)} levels"
                  f" (calls={level_map.calls_trigger and level_map.calls_trigger['trigger_name']}"
                  f" reason={level_map.reason_long}, puts="
                  f"{level_map.puts_trigger and level_map.puts_trigger['trigger_name']}"
                  f" reason={level_map.reason_short}, premarket={session_levels.premarket_status})",
                  file=sys.stderr, flush=True)

            # Per-side regime comes from the same SessionLevels; there is no
            # second level walk.
            ftfc_dir = (d.get('ftfc_direction') or '').lower()
            regime_long = level_map.regime_long
            regime_short = level_map.regime_short
            regime = regime_short if 'bear' in ftfc_dir else regime_long
            d['regime'] = regime
            d['regime_long'] = regime_long
            d['regime_short'] = regime_short
            d['reason_long'] = level_map.reason_long
            d['reason_short'] = level_map.reason_short

            d['playbook'] = format_levels_for_brief(
                level_map=level_map, bias=d.get('ftfc_direction', 'mixed'),
                combo=d.get('strat_combo'), daily_strat_class=d.get('strat_candle'),
                regime=regime,
                regime_long=d.get('regime_long'),
                regime_short=d.get('regime_short'),
                regime_compute_error=d.get('regime_compute_error'),
                atr=atr_for_filter,
            )
            d['recommended_orb_window'] = orb_choice['window']
            d['recommended_orb_reason'] = orb_choice['reason']

            # Persist STRUCTURED trigger/stop/target prices alongside the
            # narrative `playbook` string. The text is what the trader sees
            # in Discord; the structured columns let downstream analytics
            # (premarket_playbook_resolver — see issue tracking outcome
            # tracking, follow-up to 2026-05-11 user request) compute
            # whether the recommended setup actually played out during RTH.
            #
            # Pre-this-PR these values lived only in level_map and got lost
            # after format_levels_for_brief consumed them. Persisting them
            # is necessary to walk subsequent intraday bars and report
            # "trigger hit at HH:MM, T1 hit at HH:MM, stop never touched,
            # EOD pnl +0.97%". Without them, brief-playbook-outcome analytics
            # would have to parse the LLM prose — fragile and brittle.
            d.update(structured_playbook_columns(level_map))

            # Persist level map to Cloud SQL so the realtime signal_monitor
            # (which doesn't itself recompute) can query it for level-break
            # detection during market hours.
            #
            # 2026-05-10 freshness guard: pass `source_data_as_of` (the
            # latest market_data_daily date used to compute this level
            # map) so persist_level_map can refuse to write when the
            # underlying data is stale. Pre-fix the 5/6 brief silently
            # wrote 4/27-stale levels into rows stamped as_of=5/6;
            # every downstream reader trusted them. The data layer's
            # #322/#323/#325 guards catch the upstream freeze, but this
            # is defense-in-depth at the level-write boundary.
            #
            # The dry run (no_persist) makes the same stale-source check with
            # the same arguments, inside this try, so a refusal or a failed
            # check marks the ticker through the handlers below exactly as a
            # run that writes is marked. It opens no connection.
            try:
                from lib.strat_levels import (
                    persist_level_map, StaleSourceDataError, check_source_freshness,
                )
                if not no_persist:
                    from gcp.database import get_engine
                    engine = get_engine()
                # df was just used to build level_map immediately above
                # (lines ~1015-1034); its index max is the latest
                # market_data_daily.date that fed the level computation.
                _src_age = None
                try:
                    if isinstance(df.index, pd.DatetimeIndex) and len(df.index):
                        _src_age = df.index.max()
                except Exception:
                    _src_age = None
                # AS-OF-aware freshness check: when this is a historical
                # replay (BRIEF_AS_OF set), the freshness comparison
                # should be "was the data fresh AS OF that date" — not
                # "is the data fresh as of right now (days/weeks
                # later)." Without this override, every historical
                # replay refuses to write because the source is now N
                # weeks behind today. analysis_date is set upstream
                # from BRIEF_AS_OF or now()-in-ET; use it as the
                # reference clock so replays are faithful to "what
                # would the brief have said on that day."
                _today_ref = None
                try:
                    _today_ref = pd.Timestamp(analysis_date)
                    if _today_ref.tz is None:
                        _today_ref = _today_ref.tz_localize('UTC')
                except Exception:
                    _today_ref = None
                if no_persist:
                    # The decision without the write: no upsert, no commit.
                    check_source_freshness(
                        level_map, source_data_as_of=_src_age, today=_today_ref,
                    )
                    print(f"[brief:{ticker}] strat_levels persist skipped (no-persist)",
                          file=sys.stderr, flush=True)
                else:
                    with engine.connect() as conn:
                        n = persist_level_map(
                            level_map, conn.connection,
                            source_data_as_of=_src_age,
                            today=_today_ref,
                            replay_run_id=replay_run,
                        )
                        conn.connection.commit()
                    print(f"[brief:{ticker}] persisted {n} strat_levels rows "
                          f"(source_data_as_of={_src_age}, today_ref={_today_ref})",
                          file=sys.stderr, flush=True)
            except StaleSourceDataError as exc:
                # Stale-source refusal is loud + surfaceable, not a generic
                # failure. Don't traceback (the message is the message).
                # Mark the ticker for the audit trail so the row lands in
                # premarket_analysis_history with the failure cause.
                print(f"[brief:{ticker}] strat_levels persist REFUSED (stale source): {exc}",
                      file=sys.stderr, flush=True)
                d['status'] = 'STALE_DAILY_DATA'
                d['playbook_error'] = f"strat_levels persist refused: {exc}"
            except Exception as exc:
                if isinstance(exc, (ReplayWriteRefused, ReplayRowMissing)):
                    # A replay run's refusal is the run's failure, never a
                    # PLAYBOOK_FAILED row (FEAT-REPLAY-001, CLAUDE.md 3.7).
                    raise
                import traceback
                print(f"[brief:{ticker}] strat_levels persist FAILED: {type(exc).__name__}: {exc}",
                      file=sys.stderr, flush=True)
                traceback.print_exc(file=sys.stderr)
                sys.stderr.flush()
                # Marked, not merely logged. This branch printed a traceback
                # and fell through, so the run went on to write the canonical
                # premarket row while `strat_levels` still held the PREVIOUS
                # day's values -- a published brief whose levels silently did
                # not move, which is the shape of failure this whole audit is
                # about (Codex, PR #994).
                #
                # It became reachable in this PR: `_business_days_between`
                # used to return 0 when the NYSE calendar lookup failed, which
                # disabled the staleness guard, and now raises instead. That
                # RuntimeError landed here, so the fix would have converted a
                # silent wrong answer into a silent identical one.
                #
                # `PLAYBOOK_FAILED` rather than a new status: it is what the
                # enclosing handler already sets for a failure in this block,
                # and `persist_to_cloud_sql` reads it to route the row to
                # premarket_analysis_history (audit trail) instead of the
                # canonical table. The stale-source branch above keeps its own
                # `STALE_DAILY_DATA`, which is a narrower diagnosis.
                d['status'] = 'PLAYBOOK_FAILED'
                d['playbook_error'] = (
                    f"strat_levels persist failed: {type(exc).__name__}: {exc}")
        except Exception as e:
            if e is strict_read_failure or isinstance(e, (ReplayWriteRefused, ReplayRowMissing)):
                raise
            import traceback
            print(f"[brief:{ticker}] playbook block FAILED: {type(e).__name__}: {e}",
                  file=sys.stderr, flush=True)
            traceback.print_exc(file=sys.stderr)
            sys.stderr.flush()
            # Mark the ticker as PLAYBOOK_FAILED so persist_to_cloud_sql
            # writes the row to premarket_analysis_history (audit trail)
            # but skips the canonical premarket_analysis row. Without
            # this flag the partial row would land in the canonical
            # table with NULL playbook on a fresh-day failure.
            d['status'] = 'PLAYBOOK_FAILED'
            d['playbook_error'] = f"{type(e).__name__}: {e}"

    # 🧠 LLM explanations — populate `llm_overview`, `llm_orb_explanation`,
    # and per-ticker `llm_analysis` / `llm_playbook` slots in parallel.
    # Best-effort: any failure leaves the slot blank and the embed
    # builders silently skip the field. Set BRIEF_LLM_DISABLE=1 to
    # bypass entirely (emergency mornings / cost debugging).
    try:
        import asyncio
        from gcp.brief_explanations import generate_explanations
        asyncio.run(generate_explanations(brief))
        print(f"[brief] LLM explanations populated", file=sys.stderr, flush=True)
    except Exception as exc:
        print(f"[brief] LLM explanations FAILED: {type(exc).__name__}: {exc}",
              file=sys.stderr, flush=True)

    return brief


# ── Discord Formatting (3 embeds) ───────────────────────────────────────────

def structured_playbook_columns(level_map) -> dict:
    """The premarket_analysis structured playbook columns for one ticker's
    LevelMap: trigger, stop, the gating targets in t1..t3 (what the signal
    monitor and the existing outcome read) and, from the exits in thirds
    spec, the spaced plan targets the brief prints in plan_t1..plan_t3."""
    d = {}
    for side, trig in (('calls', level_map.calls_trigger or {}),
                       ('puts', level_map.puts_trigger or {})):
        d[f'{side}_trigger_price'] = trig.get('trigger_level')
        d[f'{side}_trigger_name'] = trig.get('trigger_name')
        d[f'{side}_stop_price'] = trig.get('stop')
        d[f'{side}_stop_name'] = trig.get('stop_name')
        for prefix, targets in (('t', trig.get('targets') or []),
                                ('plan_t', trig.get('plan_targets') or [])):
            for k in (1, 2, 3):
                d[f'{side}_{prefix}{k}_price'] = (targets[k - 1]['price']
                                                  if len(targets) >= k else None)
    return d


def _fmt_price(val):
    return f'${val:,.2f}' if val is not None else 'N/A'


def _fmt_pct(val):
    return f'{val:+.2f}%' if val is not None else ''


def _truncate(s: str, limit: int) -> str:
    """Trim to a Discord-safe length, appending an ellipsis when cut."""
    if not s:
        return ''
    s = str(s)
    if len(s) <= limit:
        return s
    return s[: max(0, limit - 1)].rstrip() + '…'


def _fmt_combo(combo: str) -> str:
    """Render a Strat combo identifier in human-readable form.

    Storage form is snake_case (e.g. ``322_bull_continuation``,
    ``failed_2u_bear_reversal``, ``clean_2u_bull``) — that's the
    canonical key the codebase uses across DB rows, signals, the
    LLM bundle, and journal entries. The render layer (this brief
    embed) converts to title-case for trader readability:

      ``322_bull_continuation``     → ``322 Bull Continuation``
      ``failed_2u_bear_reversal``   → ``Failed 2U Bear Reversal``
      ``clean_2u_bull``             → ``Clean 2U Bull``

    Numeric prefixes (``322``, ``212``) and the ``2U``/``2D`` candle
    tokens stay as-is because they're recognised lingo. Everything
    else gets ``capitalize()``-d.
    """
    if not combo or combo == 'none':
        return ''
    out = []
    for part in combo.split('_'):
        if part.upper() in ('2U', '2D'):
            out.append(part.upper())
        elif part.isdigit():
            out.append(part)
        else:
            out.append(part.capitalize())
    return ' '.join(out)


_CONTINUITY_SHORT = {'1y': 'Y', '1q': 'Q', '1mo': 'M', '1w': 'W', '1d': 'D'}
_CONTINUITY_WORDS = {'green': 'green', 'red': 'red', 'at_open': 'at open'}


def _fmt_tf_continuity(state: Optional[str], frames: Optional[dict]) -> str:
    """The Strat box's FTFC line: price versus each current period open.

    ``FTFC: bearish (Q red, M red, W red)`` when every frame is known. When
    any frame is unavailable the state stays ``unavailable`` (no claim of
    agreement) but the frames that can be judged still show:
    ``FTFC: unavailable (Q red, M opens today, W opens today)`` on the first
    session of a month and week, ``W: missing_period_open`` for any other
    reason. ``FTFC: unavailable (not recorded)`` for a row written before
    the columns existed. Frames render year, quarter, month, week, day.
    """
    # A migrated row with no backfill holds SQL NULL, which pandas may return as NaN.
    if not isinstance(state, str) or not state:
        return 'FTFC: unavailable (not recorded)'
    frames = frames if isinstance(frames, dict) else {}
    order = [tf for tf in CONTINUITY_DISPLAY_ORDER if tf in frames]
    order += [tf for tf in frames if tf not in order]
    short = {tf: _CONTINUITY_SHORT.get(tf, _fmt_timeframe(tf)) for tf in order}
    parts = [_fmt_continuity_frame(short[tf], frames[tf] or {}) for tf in order]
    return f'FTFC: {state}' + (f' ({", ".join(parts)})' if parts else '')


def _fmt_continuity_frame(label: str, frame: dict) -> str:
    """One frame of the FTFC line: its color, when it opens, or why not."""
    relation = frame.get('relation')
    if relation in _CONTINUITY_WORDS:
        return f'{label} {_CONTINUITY_WORDS[relation]}'
    reasons = frame.get('reasons') or ['unavailable']
    if reasons[0] == 'period_opens_after_clock' and frame.get('period_start'):
        opens = pd.Timestamp(frame['period_start']).tz_convert('America/New_York').date()
        observed = frame.get('observation_ts')
        today = observed and pd.Timestamp(observed).tz_convert('America/New_York').date() == opens
        return f'{label} opens ' + ('today' if today else opens.isoformat())
    return f'{label}: {reasons[0]}'


def _fmt_timeframe(tf: str) -> str:
    """Render a timeframe key in canonical uppercase short form.

    The codebase uses the lib/data_loader.RESAMPLE_RULES keys
    (``1d``, ``1w``, ``1mo``, ``4h``…) for storage and FTFC math.
    Discord readers prefer ``1D`` / ``1W`` / ``1M`` / ``4H`` — looks
    cleaner alongside ticker symbols which are also uppercase.

    ``1mo`` collapses to ``1M`` (not ``1MO``) — 'M' is unambiguous in
    a trading context.
    """
    if not tf:
        return tf
    if tf.lower() == '1mo':
        return '1M'
    return tf.upper()


# Track 2 phase 2a footer constant + helper. Surfaced when any 0DTE
# P&L row rendered in the brief carries data_source='empirical_fallback'
# (i.e. the empirical Greeks-approximation path in
# scripts/analysis/options_pnl_translation.py was used because no
# realtime AV snapshot existed for that contract on that date).
#
# See docs/plans/REALTIME_OPTIONS_MULTITRACK_PLAN.md Track 2 — the
# fallback is intentional and typed per CLAUDE.md §3.7, never silent.
# This helper is the standard place to render the human-visible
# warning. Callers that wire 0DTE P&L into the brief (lib.options_intraday
# repricer outputs, options_pnl_translation result rows, etc.) should
# pass the list of rendered rows through `empirical_fallback_footer`
# to get the right footnote (empty string when every row was realtime).
_EMPIRICAL_FALLBACK_FOOTNOTE = (
    '⚠️ 0DTE theta estimated (empirical curve) — realtime '
    'Greeks unavailable for backtest window.'
)


def empirical_fallback_footer(rows) -> str:
    """Return the 0DTE-fallback footnote if any rendered row used the
    empirical Greeks-approximation fallback, else an empty string.

    Accepts either a list of dicts (or pandas Series) or a single dict.
    A row "used the fallback" iff its ``data_source`` field equals
    ``'empirical_fallback'`` (the stable string constant defined in
    ``lib.options_intraday``).

    Added 2026-05-22 as part of Track 2 phase 2a. The brief does not
    currently render 0DTE P&L from this path, but the helper lives here
    so the wire-up in a follow-up PR (or Track 5's analyst-prompt work)
    is one import away from rendering the warning consistently.
    """
    if rows is None:
        return ''
    if isinstance(rows, dict):
        rows = [rows]
    try:
        from lib.options_intraday import DATA_SOURCE_EMPIRICAL_FALLBACK
    except ImportError:
        DATA_SOURCE_EMPIRICAL_FALLBACK = 'empirical_fallback'
    any_fallback = False
    for r in rows:
        if r is None:
            continue
        ds = r.get('data_source') if hasattr(r, 'get') else None
        if ds == DATA_SOURCE_EMPIRICAL_FALLBACK:
            any_fallback = True
            break
    return _EMPIRICAL_FALLBACK_FOOTNOTE if any_fallback else ''


def _resolve_signal_status(
    call_score: int,
    put_score: int,
    ftfc_direction: str,
    signal_threshold: int,
    building_threshold: int,
) -> str:
    """Resolve the brief's `signal_status` string under the FTFC gate.

    The brief publishes one signal_status per (ticker, date). Pre-gate
    behaviour scored CALL and PUT independently and surfaced whichever
    crossed the threshold first — which on a bullish-FTFC row could
    produce "PUT setup (4/5)", contradicting the bullish bias. That
    contradiction is what set `signal_alerts.brief_alignment=CONFLICTED`
    on 4 of 6 (ticker, direction) buckets in the 2026-05-08 audit
    window (track-B / G.P1.5).

    The fix gates the published side by `ftfc_direction`:

      * `bullish` → CALL only (use call_score)
      * `bearish` → PUT only (use put_score)
      * anything else (mixed / None / unknown) → pick the higher score;
        ties go to CALL (a tie under mixed-FTFC carries no directional
        edge, but the brief has to pick one — CALL keeps the bias
        explicit rather than rendering "PUT" against a non-bearish
        bias).

    The trade-off is that we lose "fade the bias" plays — a 4/5 PUT
    score under a bullish FTFC will surface as 'No signal' (or as the
    weaker CALL score's status) instead of "PUT setup". Track G's
    cross-track recommendation (4.2) explicitly cautioned against
    treating fade-the-bias as a usable plan from the audit data, and
    the user-confirmed decision was to gate at source rather than
    keep the contradiction with a sidecar field. See
    `docs/audit/2026-05-08/track-B-implementation-plan.md` W1.
    """
    direction = (ftfc_direction or 'mixed').lower()
    if 'bull' in direction:
        score, side = call_score, 'CALL'
    elif 'bear' in direction:
        score, side = put_score, 'PUT'
    else:
        if call_score >= put_score:
            score, side = call_score, 'CALL'
        else:
            score, side = put_score, 'PUT'

    if score >= signal_threshold:
        return f'{side} setup ({score}/5)'
    if score >= building_threshold:
        return f'{side} building ({score}/5)'
    return 'No signal'


def _resolve_data_freshness(
    last_bar_date: Optional[date], analysis_date: date,
) -> tuple[bool, int, str]:
    """Decide whether the brief is operating on stale daily data.

    Track B audit (G.P0.4) found that on 2026-05-04 → 05-07 the brief
    happily republished the 2026-04-27 daily bar four mornings in a
    row because the daily fetcher had been frozen since 4-28. The
    null-close filter at premarket_brief.py:724 swallows the warning
    by silently falling back to `df.iloc[-1]` of the last good bar.
    The audit's headline recommendation is "fail loud" — detect the
    staleness and make it visible instead of letting the brief look
    healthy on a stuck-thermostat input.

    Returns a 3-tuple (is_stale, gap_days, status). Definitions:

      * ``gap_days``     — calendar-day gap between ``last_bar_date``
                           and ``analysis_date``. None-input maps to
                           sentinel ``-1`` (status='unknown').
      * ``is_stale``    : True when the gap is over one calendar
                           day AND the last bar is older than the last
                           NYSE session before ``analysis_date``
                           (``lib.eastern_time.previous_session``). So a
                           Monday reading Friday, a Sunday weekly brief
                           reading Friday and every session after an
                           NYSE holiday (the Tuesday after Memorial Day
                           reading Friday, the Friday after Thanksgiving
                           reading Wednesday) are fresh, while a frame
                           missing a session is stale. Until the
                           2026-11-11 FEAT-DATA-001 spec this counted
                           calendar days and skipped every post-holiday
                           session.
      * ``status``       — string written to
                           ``premarket_analysis.data_freshness_status``:
                             'fresh' | 'STALE_DAILY_DATA' | 'unknown'.

    Reads only the process-wide NYSE session cache (and only for a gap
    of two days or more); a calendar failure raises. The caller (``generate_premarket_brief``) handles
    resolving ``last_bar_date`` from ``df.iloc[-1].name`` and
    propagating the verdict into the per-ticker dict.
    """
    # The rule itself lives in lib.strat_levels.daily_data_freshness so the
    # movement-statement endpoint applies the SAME verdict to the ladder it
    # matches against this brief's playbook row (#1030). Kept here as the
    # brief's entry point; the docstring above is the contract.
    from lib.strat_levels import daily_data_freshness
    return daily_data_freshness(last_bar_date, analysis_date)


def _format_data_freshness_summary(
    earliest_as_of: Optional[datetime],
    latest_as_of: Optional[datetime],
    analysis_date: date,
    any_stale: bool,
) -> Optional[str]:
    """Render the brief-level "Based on data from X to Y" line.

    Track B audit (G.P0.5): the 8:30 AM Discord brief is the first
    thing a phone-only trader sees in the morning, and it has no
    indication of which underlying data window produced the bias /
    levels / RSI. This helper produces a one-liner the overview
    embed appends, so freshness becomes visible at-a-glance instead
    of requiring a SQL query to discover.

    Examples:

      "Based on data from 2026-05-07 → 2026-05-07 (1 trading day)"
        → healthy day, single-bar window. The X==Y form is the
        common case (yesterday's close).

      "Based on data from 2026-04-27 → 2026-04-27 (1 trading day, "
      "stale by 6 sessions) ⚠"
        → stuck-fetcher day. Adds a gap-in-sessions descriptor and
        a warning emoji so the staleness is unmistakable.

    Returns None if both inputs are None (no tickers had usable
    data; the embed builder skips the line entirely). Single-bar
    windows are rendered as ``X → X (1 trading day)``.
    """
    if earliest_as_of is None or latest_as_of is None:
        return None
    earliest_d = earliest_as_of.date() if hasattr(earliest_as_of, 'date') else earliest_as_of
    latest_d = latest_as_of.date() if hasattr(latest_as_of, 'date') else latest_as_of
    span_days = (latest_d - earliest_d).days + 1
    span_label = '1 trading day' if span_days == 1 else f'{span_days} trading days'
    line = f'Based on data from {earliest_d} → {latest_d} ({span_label}'
    if any_stale:
        gap = (analysis_date - latest_d).days
        line += f', stale by {gap} session{"s" if gap != 1 else ""}'
    line += ')'
    if any_stale:
        line += ' ⚠'
    return line


def _stoch_regime_tag(stoch_k, stoch_d) -> str:
    """Translate the larger of K and D into the standard 0-100 regime tag.

    StochRSI is RSI applied to RSI itself — measures where current
    RSI sits within its recent range. The two lines (K and D) almost
    always agree on which band they're in, so we tag based on the
    larger value (the more extreme reading) which is the one a
    trader would react to. Bands follow the common 20/80 thresholds:

      * ``oversold``    — both lines ≤ 20 (RSI is at the LOW end of
                          its lookback range; mean-reversion up
                          favoured short-term)
      * ``overbought``  — either line ≥ 80 (RSI at the HIGH end;
                          mean-reversion down favoured)
      * ``neutral``     — anywhere between (no momentum-exhaustion
                          signal either way)

    The IWM 100/99 reading from the 2026-04-28 brief is the
    canonical "fully pegged at the top" overbought call this tag
    surfaces — combined with regular RSI 73, it argues for a
    pullback to EMA9 / BB mid-band rather than further breakout.
    """
    if stoch_k is None or stoch_d is None:
        return ''
    try:
        hi = max(float(stoch_k), float(stoch_d))
        lo = min(float(stoch_k), float(stoch_d))
    except (TypeError, ValueError):
        return ''
    if hi >= 80:
        return 'overbought'
    if lo <= 20:
        return 'oversold'
    return 'neutral'


def _build_gamma_footer(brief: dict) -> Optional[str]:
    """Single-line gamma freshness footer for the overview embed.

    Describes the oldest snapshot among the tickers that have one, so
    one ticker on an older chain is what the reader is told about. The
    text is `format_gamma_footer`'s; a Live line carries the green
    mark and a line that carries an age carries the warning mark.

    Returns None when no ticker has a gamma snapshot: the embed omits
    the line, and the existing data-freshness line covers the broader
    pipeline-health story. A snapshot timestamp that cannot be parsed
    is logged and is not a snapshot.

    Per Track 1 of docs/plans/REALTIME_OPTIONS_MULTITRACK_PLAN.md.
    """
    snapshots = []
    for ticker, d in brief.get('tickers', {}).items():
        ts = d.get('gamma_snapshot_ts')
        if not ts:
            continue
        try:
            instant = _gamma_snapshot_instant(ts)
        except ValueError:
            logger.warning("[brief:%s] gamma snapshot_ts %r cannot be parsed; "
                           "no gamma footer from it", ticker, ts)
            continue
        snapshots.append((instant, d.get('gamma_market_session')))
    if not snapshots:
        return None

    instant, market_session = min(snapshots, key=lambda s: s[0])
    text = format_gamma_footer(instant, market_session, brief['analysis_date'])
    if text.startswith("Live gamma"):
        return f"\U0001F7E2 {text}"
    if text.endswith("sessions old)"):
        return f"⚠️ {text}"
    return text


def _build_overview_embed(brief: dict) -> dict:
    """Embed 1: Market overview — previous day recap + regime context."""
    lines = []
    for ticker, d in brief.get('tickers', {}).items():
        if d.get('status') == 'NO DATA':
            lines.append(f'**{ticker}** — No data')
            continue
        # STALE_DAILY_DATA rows have no price/rsi/change_pct
        # populated (the per-ticker analysis was skipped upstream).
        # Render a degraded line that still names the ticker but
        # flags staleness explicitly, mirroring the NO DATA pattern.
        # The brief-level `data_freshness_summary` line below carries
        # the full session-gap descriptor for context. Codex P1
        # review on PR #336 caught the missing skip path that
        # would have caused KeyError on d['price'] downstream.
        if d.get('status') == 'STALE_DAILY_DATA':
            gap = d.get('freshness_gap_days', '?')
            suffix = 's' if gap != 1 else ''
            lines.append(
                f'**{ticker}** — STALE (data {gap} session{suffix} old) ⚠'
            )
            continue

        chg = _fmt_pct(d.get('change_pct'))
        rsi_arrow = '\u2193' if d.get('rsi_direction') == 'down' else '\u2191'
        sma_pos = ''
        if d.get('above_sma200') is not None:
            sma_pos = 'Above' if d['above_sma200'] else 'Below'
            sma_pos = f' | {sma_pos} SMA200'

        rvol_str = f' | RVOL {d["rvol"]:.1f}x' if d.get('rvol') else ''
        vol_str = f' | Vol: {d["vol_regime"]}' if d.get('vol_regime') != 'N/A' else ''

        lines.append(
            f'**{ticker}** {_fmt_price(d["price"])} ({chg})'
            f' | RSI {d["rsi"]:.0f}{rsi_arrow}'
            f'{sma_pos}{rvol_str}{vol_str}'
        )

    # TF bias summary line (the weighted candle vote, keys ftfc_*)
    ftfc_parts = []
    for ticker, d in brief.get('tickers', {}).items():
        if d.get('status') == 'NO DATA':
            continue
        # STALE_DAILY_DATA tickers have no ftfc_direction populated;
        # skip them rather than crashing on the missing key.
        if d.get('ftfc_direction') is None:
            continue
        ftfc_parts.append(f'{ticker}: {d["ftfc_direction"]} ({format_tf_bias(d["ftfc_score"])})')
    if ftfc_parts:
        lines.append('')
        lines.append('**TF bias:** ' + ' | '.join(ftfc_parts))

    # \ud83d\udcca Data freshness summary (Track B audit G.P0.5). Single
    # description-suffix line so phone-only readers see the
    # underlying-data window at-a-glance. On a stale day this carries
    # the warning emoji + "stale by N sessions" text \u2014 making the
    # bug the audit caught visible the moment the brief lands in
    # Discord, instead of requiring a database query to discover.
    freshness_summary = brief.get('data_freshness_summary')
    if freshness_summary:
        lines.append('')
        lines.append('\U0001F4CA ' + freshness_summary)

    # 🟢 / ⚠️ Gamma freshness footer (Track 1 of
    # docs/plans/REALTIME_OPTIONS_MULTITRACK_PLAN.md). Tells the
    # reader at a glance whether the dealer-positioning levels the
    # brief and insight pipeline reference are live, EOD, or stale.
    gamma_footer = _build_gamma_footer(brief)
    if gamma_footer:
        lines.append(gamma_footer)

    # \ud83e\udde0 LLM "Today's setup" explanation (PR \u03b2 fills brief['llm_overview'];
    # PR \u03b1 reserves the slot). Renders as a description-suffix paragraph
    # so it sits naturally below the FTFC line without adding a field.
    overview_text = brief.get('llm_overview')
    if overview_text:
        lines.append('')
        lines.append('\U0001F9E0 **Today\'s setup:** ' + str(overview_text))

    # Determine overall color. Exclude both NO DATA and STALE_DAILY_DATA
    # statuses from the denominator — neither has a populated ftfc_direction
    # so they'd skew the bull/bear ratio toward "neutral".
    _excluded_statuses = {'NO DATA', 'STALE_DAILY_DATA'}
    bullish_count = sum(
        1 for d in brief.get('tickers', {}).values()
        if d.get('ftfc_direction') == 'bullish'
    )
    total = sum(
        1 for d in brief.get('tickers', {}).values()
        if d.get('status') not in _excluded_statuses
    )
    if bullish_count > total / 2:
        color = 0x2ecc71  # green
    elif bullish_count < total / 2:
        color = 0xe74c3c  # red
    else:
        color = 0x3498db  # blue

    return {
        'title': f'PRE-MARKET BRIEF \u2014 {brief["date"]}',
        'description': '\n'.join(lines),
        'color': color,
    }


def _build_ticker_fields(brief: dict) -> list:
    """Build per-ticker analysis fields (3 inline columns + 1 full-width
    LLM explanation per ticker).

    Field-pair splits land paired values on their own lines for mobile
    readability \u2014 ``Prev H/L`` becomes ``Prev H`` + ``Prev L``,
    ``EMA 9/20`` becomes ``EMA9`` + ``EMA20``, the inline
    ``RSI | StochRSI`` mash-up becomes two separate lines.

    The 4th field per ticker (``inline: False``) is reserved for the
    LLM-generated analysis. PR \u03b2 fills it from
    ``brief['tickers'][ticker]['llm_analysis']``; if that's empty
    (LLM disabled, timed out, or errored) the field is skipped so the
    embed doesn't render an empty box.
    """
    fields = []
    for ticker, d in brief.get('tickers', {}).items():
        if d.get('status') == 'NO DATA':
            fields.append({'name': f'{ticker}', 'value': 'No data', 'inline': False})
            continue
        # Track B audit (Codex P1 review on PR #336): STALE_DAILY_DATA
        # rows have no level/indicator data populated upstream — the
        # per-ticker analysis was skipped. Mirror the NO DATA pattern
        # with a single degraded field rather than risking KeyError on
        # d['prev_day_high'] / d['rsi'] / etc. downstream.
        if d.get('status') == 'STALE_DAILY_DATA':
            gap = d.get('freshness_gap_days', '?')
            suffix = 's' if gap != 1 else ''
            fields.append({
                'name': f'{ticker}',
                'value': f'STALE — data {gap} session{suffix} old',
                'inline': False,
            })
            continue

        # Field 1: Key Levels (split paired values onto their own lines)
        level_lines = []
        if d.get('prev_day_high'):
            level_lines.append(f'Prev H: {_fmt_price(d["prev_day_high"])}')
        if d.get('prev_day_low'):
            level_lines.append(f'Prev L: {_fmt_price(d["prev_day_low"])}')
        if d.get('sma200'):
            level_lines.append(f'SMA200: {_fmt_price(d["sma200"])}')
        if d.get('bb_upper') and d.get('bb_lower'):
            level_lines.append(f'BB: {_fmt_price(d["bb_upper"])} / {_fmt_price(d["bb_lower"])}')
        if d.get('ema9'):
            level_lines.append(f'EMA9: {_fmt_price(d["ema9"])}')
        if d.get('ema20'):
            level_lines.append(f'EMA20: {_fmt_price(d["ema20"])}')
        if d.get('atr14'):
            level_lines.append(f'ATR14: {_fmt_price(d["atr14"])}')

        fields.append({
            'name': f'{ticker} Levels',
            'value': '\n'.join(level_lines) or 'N/A',
            'inline': True,
        })

        # Field 2: Momentum (RSI and StochRSI on separate lines)
        rsi_arrow = '\u2193' if d.get('rsi_direction') == 'down' else '\u2191'
        mom_lines = [f'RSI: {d["rsi"]:.0f} {rsi_arrow}']
        if d.get('stoch_k') is not None:
            tag = _stoch_regime_tag(d['stoch_k'], d['stoch_d'])
            tag_suffix = f' ({tag})' if tag else ''
            mom_lines.append(
                f'StochRSI: {d["stoch_k"]:.0f}/{d["stoch_d"]:.0f}{tag_suffix}'
            )
        mom_lines.append(f'MACD: {d.get("macd_cross", "N/A")}')

        consec = ''
        if d['consecutive_down'] >= 2:
            consec = f'{d["consecutive_down"]} consecutive down'
        elif d['consecutive_up'] >= 2:
            consec = f'{d["consecutive_up"]} consecutive up'
        if consec:
            mom_lines.append(consec)
        mom_lines.append(d['signal_status'])

        fields.append({
            'name': f'{ticker} Momentum',
            'value': '\n'.join(mom_lines),
            'inline': True,
        })

        # Field 3: Strat / FTFC
        # Combo names are stored snake_case in the DB / LLM bundle
        # (`322_bull_continuation`) but rendered title-case here for
        # readability (`322 Bull Continuation`). Timeframe keys use
        # the `lib/data_loader.RESAMPLE_RULES` lowercase form for
        # storage (`1d`, `1w`, `1mo`) but render uppercase here
        # (`1D`, `1W`, `1M`) so they read like ticker symbols.
        # Daily / Combo land on their own lines (rather than the
        # previous `Daily: 2U | Combo: ...` mash-up) — the long
        # title-cased combo names overflowed visually when piped onto
        # the Daily line on mobile.
        if d.get('strat_available') is False or d.get('strat_candle') == 'X':
            reason = d.get('strat_reason')
            strat_lines = ['Daily: unavailable' + (f' ({reason})' if reason else '')]
        else:
            strat_lines = [f'Daily: {d["strat_candle"]}']
        if d['strat_combo'] != 'none':
            strat_lines.append(f'Combo: {_fmt_combo(d["strat_combo"])}')
        # "TF bias" is the weighted candle vote stored as ftfc_score (what
        # the gates read); "FTFC" is price versus each current period open.
        if d.get('ftfc_score') is None:
            strat_lines.append('TF bias: unavailable')
        else:
            strat_lines.append(
                f'TF bias: {format_tf_bias(d["ftfc_score"])} ({d["ftfc_direction"]})'
            )
        tf_parts = ' '.join(
            f'{_fmt_timeframe(k)}:{v}'
            for k, v in d.get('ftfc_labels', {}).items()
        )
        if tf_parts:
            strat_lines.append(tf_parts)
        strat_lines.append(_fmt_tf_continuity(
            d.get('tf_continuity'), d.get('tf_continuity_frames')))
        if d['strat_setup']:
            strat_lines.append('**SETUP FORMING**')

        fields.append({
            'name': f'{ticker} Strat',
            'value': '\n'.join(strat_lines),
            'inline': True,
        })

        # Field 4: \ud83e\udde0 Analysis (full-width, fills the gap that previously
        # appeared from column-height misalignment). Skipped when no
        # LLM text is available so the embed doesn't render an empty box.
        analysis = d.get('llm_analysis')
        if analysis:
            fields.append({
                'name': f'\U0001F9E0 {ticker} Analysis',
                'value': _truncate(str(analysis), MAX_FIELD_VALUE),
                'inline': False,
            })

    return fields


def _playability_lines(bucket: list[dict], top_n: int = 5) -> list[str]:
    """Build the indented 'Playability — top N' sub-section for a bucket.

    Returns a list of lines (no leading newline; caller joins with \\n).
    Returns [] when no row in the bucket has a playability_score — the
    section is hidden in that case rather than showing 'no data'.
    """
    playable = [r for r in bucket if r.get('playability_score') is not None]
    if not playable:
        return []
    playable = sorted(playable, key=lambda r: -r['playability_score'])[:top_n]

    try:
        from lib.earnings_reactions import action_hint_for_archetype
    except ImportError:
        def action_hint_for_archetype(_a):
            """Fallback no-op when ``lib.earnings_reactions`` isn't importable.

            The brief should still render — the action hint is decorative
            text on a playability row, not a load-bearing field. Returns
            empty string so the f-string formatting stays well-formed.
            """
            return ''

    # Pull the lookback target from lib so the embed header label
    # matches whatever BRIEF_REACTION_LOOKBACK_QUARTERS is set to.
    try:
        from lib.earnings_reactions import DEFAULT_LOOKBACK_QUARTERS
        lookback = DEFAULT_LOOKBACK_QUARTERS
    except ImportError:
        lookback = 12
    lines = [f'  🎯 _Playability — top {len(playable)} ({lookback}Q profile)_']
    for i, r in enumerate(playable, 1):
        score = r.get('playability_score') or 0
        arch = r.get('playability_archetype') or 'quiet'
        mag = r.get('playability_move_mag_pct') or 0
        cons = (r.get('playability_dir_consistency') or 0) * 100
        rev = (r.get('playability_reversal_rate') or 0) * 100
        nq = r.get('playability_n_q', 0)
        hint = action_hint_for_archetype(arch)
        # Show n=X only when the ticker has fewer than the lookback
        # target quarters (insufficient daily bars for some reports).
        # When n matches the target, the section header already conveys it.
        n_suffix = '' if nq >= lookback else f' _(n={nq})_'
        lines.append(
            f'  {i}. **{r["ticker"]}** '
            f'`{score:.0f}` {arch} | '
            f'gap {mag:.1f}% · cons dir {cons:.0f}% · rev {rev:.0f}% '
            f'· {hint}{n_suffix}'
        )
    return lines


def _build_earnings_embed(earnings_data: dict) -> dict:
    """Embed 4: Earnings calendar — today (weekday) or week ahead (Sunday).

    Daily mode partitions rows into Before Open / After Close / Intraday
    sections so traders can scan the timing-relevant bucket at a glance.
    Each section caps independently so a busy AMC day doesn't crowd out
    BMO names.

    Pre-market gap_pct (from the LEFT-joined market_data_daily) renders
    next to rows as \U0001f4c8 +X.X% / \U0001f4c9 -X.X% — the announcement
    reaction in pre-session for names that already reported.

    Truncates to stay under Discord's 4096-char description limit.
    """
    # Load options-side calibration once per brief run — used by every
    # row's action-tag decision via recommended_structure(). Resilient:
    # empty dict on any failure → archetype map drives the action.
    #
    # AUDIT-2026-05-23 (fallback-guard, Track 2 phase 2a review): the
    # original silent-swallow lost trade-action correctness on lib import
    # failure / Cloud SQL outage with no operator signal. Per
    # docs/audits/FALLBACK_AUDIT_2026-05-13.md §C-NN and CLAUDE.md §3.7
    # rule 1, INTERNAL failures must be observable. logger.exception
    # captures the stack trace and severity-ERROR so on-call sees the
    # degradation; empty dict still propagates so the brief itself runs.
    global _BRIEF_CAL_OPTS
    try:
        from lib.earnings_reactions import get_calibration_options_metrics
        _BRIEF_CAL_OPTS = get_calibration_options_metrics() or {}
    except Exception:
        logger.exception(
            "calibration_options_metrics load failed — action tags revert "
            "to archetype-only map; Q5 IC override disabled this brief"
        )
        _BRIEF_CAL_OPTS = {}

    mode = earnings_data.get('mode', 'daily')
    rows = earnings_data.get('earnings', [])
    has_daily_sections = mode != 'weekly' and any(
        earnings_data.get(key) for key in
        ('watchlist', 'low_conviction', 'yesterday_amc_reactions'))
    if not rows and not has_daily_sections:
        return {
            'title': 'Earnings (Today)' if mode == 'daily' else 'Earnings (Week Ahead)',
            'description': 'No earnings scheduled',
            'color': 0x7f8c8d,
        }

    time_icon = {
        'premarket': '\u2600\ufe0f',
        'postmarket': '\U0001f319',
        'intraday': '\U0001f552',
    }

    def _valid_num(v):
        if v is None:
            return None
        try:
            f = float(v)
            return None if (f != f) else f  # NaN check (NaN != NaN)
        except (ValueError, TypeError):
            return None

    def _gap_str(gap):
        """Render gap_pct as up/down arrow + signed pct, or '' when no signal.

        \xb10.05% threshold so pure rounding noise doesn't clutter the line;
        real announcement reactions are typically \xb12-10% on earnings names.
        """
        g = _valid_num(gap)
        if g is None or abs(g) < 0.05:
            return ''
        if g > 0:
            return f'\U0001f4c8 +{g:.1f}%'
        return f'\U0001f4c9 {g:.1f}%'

    def _beat_miss_str(estimate, actual, surprise_pct):
        """Render expectation delta — verdict + percent FIRST, then the
        EPS detail. The leading verdict marker keeps the row scannable:
        the eye sees '✅ +6.8% EPS 3.10→3.31' and gets the read in
        the first two tokens, with the supporting numbers trailing.

        Returns '' when the company hasn't reported yet (actual is None).
        Threshold |surprise| < 1% labels as 'inline' (hit) since EPS
        rounds to 2 decimals and a 0.5% miss is typically a non-event.
        """
        e = _valid_num(estimate)
        a = _valid_num(actual)
        if a is None:
            return ''
        s = _valid_num(surprise_pct)
        # If Yahoo didn't supply surprise, derive it (avoid div-by-zero)
        if s is None and e is not None and abs(e) > 1e-6:
            s = (a - e) / abs(e) * 100.0
        # Verdict marker — ✅ beat, ❌ miss, \U0001f3af inline
        if s is None:
            verdict = ''
        elif s >= 1.0:
            verdict = '✅'   # beat
        elif s <= -1.0:
            verdict = '❌'   # miss
        else:
            verdict = '\U0001f3af'  # bullseye/inline
        if e is not None:
            eps_part = f'EPS {e:.2f}→{a:.2f}'
        else:
            eps_part = f'EPS act {a:.2f}'
        if s is not None and verdict:
            return f'{verdict} {s:+.1f}% {eps_part}'
        # No surprise pct (e.g. estimate missing & Yahoo didn't supply) —
        # render just the EPS detail, no leading verdict.
        return eps_part

    def _row_line(r, show_tier_badge: bool = True):
        ticker = r['ticker']
        # Tier badge: green dot for confirmed (tier 1-3), no badge for long tail.
        # Suppressed in the Reactions-to-Last-Night-AMC section because the
        # tier signal isn't useful there — those names already reported, so
        # the source-confirmation tier doesn't change how the gap is read.
        tier = r.get('tier', 6)
        if not show_tier_badge:
            badge = ''
        elif tier == 2:
            badge = '\U0001f535 '   # two independent date sources confirm
        else:
            badge = ''
        # Expected move, earnings beat/miss and observed gap.
        extras = []
        em = _valid_num(r.get('expected_move'))
        if em is not None:
            extras.append(f'EM ${em:.2f}')
        if not extras:
            eps = _valid_num(r.get('eps_estimate'))
            if eps is not None:
                extras.append(f'EPS {eps:.2f}')
        if not extras and r.get('sector'):
            extras.append(str(r['sector'])[:20])
        # Beat/miss verdict — when actual EPS is known, this REPLACES the
        # generic 'EPS estimate' fallback because the actual+verdict is
        # strictly more informative.
        bm = _beat_miss_str(r.get('eps_estimate'),
                            r.get('eps_actual'),
                            r.get('eps_surprise_pct'))
        if bm:
            # Remove a plain 'EPS X.XX' fallback if we already added one;
            # the beat/miss form supersedes it.
            extras = [x for x in extras if not (
                isinstance(x, str) and x.startswith('EPS ') and '→' not in x
            )]
            extras.append(bm)
        # Pre-market gap reaction (where market_data_daily has data).
        gap_str = _gap_str(r.get('gap_pct'))
        if gap_str:
            extras.append(gap_str)
        # Playability archetype → action (revised 2026-05-14 post-backtest,
        # 2026-05-22 with calibration-aware Q5 override).
        # Every row gets a tradeable action; confidence label below
        # tells you how to size it.
        #
        # Q5 (top quintile) + live calibration shows over-pricing
        # (realized/implied < 0.85 + short-strangle PnL > +5%) → IC.
        # Backtest 2026-05-21: 2,533 Q5 events showed straddle -9.5%
        # vs strangle +20.3% — the options market over-prices these
        # picks, so SELLING premium has historical edge.
        #
        # Other archetypes / quintiles fall through to:
        #   bullish_trend  → CALL   (directional)
        #   bearish_trend  → PUT    (directional)
        #   mixed          → STRDL  (vol-only — no direction)
        #   reversal_play  → STRDL  (anti-predictive direction per
        #                            backtest — vol still happens,
        #                            don't bet a side)
        #   quiet          → (filtered upstream)
        archetype = r.get('playability_archetype')
        try:
            from lib.earnings_reactions import (
                recommended_structure, score_quintile,
            )
            q = score_quintile(r.get('playability_score'))
            # Convert ec.expected_move (dollars) → implied_move_pct
            # using the most-recent prior close. This unlocks
            # long-only mode's SKIP guard for >15% implied events.
            # When either field is missing, implied_pct stays None
            # and recommended_structure() degrades gracefully (no
            # SKIP filter, returns the long archetype mapping).
            em_dollars = _valid_num(r.get('expected_move'))
            prev_close = _valid_num(r.get('prev_close'))
            implied_pct = None
            if (em_dollars is not None and prev_close is not None
                    and prev_close > 0):
                implied_pct = em_dollars / prev_close * 100.0
            action = recommended_structure(
                archetype, q, _BRIEF_CAL_OPTS,
                implied_move_pct=implied_pct,
            )
        except Exception:
            # Calibration unavailable / lib import failed — fall back to
            # the archetype map. Brief still runs.
            _fallback = {
                'bullish_trend': 'CALL', 'bearish_trend': 'PUT',
                'reversal_play': 'STRDL', 'mixed': 'STRDL',
            }
            action = _fallback.get(archetype)
        if action:
            extras.append(action)
        # Confidence label — tells the reader how much to size this trade.
        # Replaces academic Q1-Q5 with plain English:
        #   🔥 HIGH   (Q5, 58.9% hit) — size up
        #   ✅ SOLID  (Q4, 51.7%)     — standard sizing
        #   🟡 OK     (Q3, 46.5%)     — small position only
        #   ❓ WEAK   (Q2, 42.9%)     — paper / watch
        # Q1 (SKIP, 34.8% — below baseline) is filtered upstream so
        # never rendered.
        try:
            from lib.earnings_reactions import confidence_label
            conf = confidence_label(r.get('playability_score'))
            if conf:
                extras.append(conf)
        except Exception:
            pass
        extra_str = f' — {" | ".join(extras)}' if extras else ''
        return f'{badge}**{ticker}**{extra_str}'

    def _confirmed_count(day_rows):
        return sum(1 for r in day_rows if r.get('tier', 6) <= 3)

    if mode == 'weekly':
        from collections import OrderedDict
        by_date = OrderedDict()
        for r in rows:
            by_date.setdefault(r['date'], []).append(r)

        # In daily mode the loader filters to confirmed-only by default,
        # so 'X confirmed / Y total' collapses to just the count. Drop
        # the redundant denominator in headers + footers.
        sections = []
        total_chars = 0
        PER_DAY = 10          # show top 10 per day
        for d, day_rows in by_date.items():
            day_str = d.strftime('%a %m/%d') if hasattr(d, 'strftime') else str(d)
            header = f'\n**{day_str}** — {len(day_rows)}'
            lines = [header]
            for r in day_rows[:PER_DAY]:
                lines.append(_row_line(r))
            if len(day_rows) > PER_DAY:
                lines.append(f'_+{len(day_rows) - PER_DAY} more_')
            section = '\n'.join(lines)
            if total_chars + len(section) > 3800:
                sections.append('\n_... truncated_')
                break
            sections.append(section)
            total_chars += len(section)

        total = sum(len(v) for v in by_date.values())
        # Title shows the week range so the reader knows which week
        first = next(iter(by_date)) if by_date else None
        last = next(reversed(by_date)) if by_date else None
        if first and hasattr(first, 'strftime'):
            wk = f' — {first.strftime("%a %m/%d")} to {last.strftime("%a %m/%d")}'
        else:
            wk = ''
        title = f'Earnings Week Ahead{wk} — {total}'
        description = '\n'.join(sections).strip()
    else:
        # Daily mode: partition by time-of-day so traders scan the
        # relevant bucket directly. Each section caps independently —
        # a busy AMC day no longer crowds out BMO names. Loader has
        # already filtered to confirmed-only (BRIEF_INCLUDE_UNCONFIRMED
        # disabled), so headers show just the count.
        # Low-conviction (Q1) names routed by the loader to a compact
        # `⤷ Also reporting` line per bucket — visible but not given a
        # full playability row each.
        low_conv = earnings_data.get('low_conviction') or []

        title_date = ''
        d = earnings_data.get('start') or (rows[0].get('date') if rows else None)
        if d and hasattr(d, 'strftime'):
            title_date = f' — {d.strftime("%a %m/%d")}'
        title = f'Earnings Today{title_date} — {len(rows) + len(low_conv)}'

        def _bucket(r):
            t = r.get('time')
            if t == 'premarket':  return 'bmo'
            if t == 'postmarket': return 'amc'
            return None  # intraday/unknown — dropped (mostly foreign tickers / TNS)

        buckets = {'bmo': [], 'amc': []}
        low_conv_buckets = {'bmo': [], 'amc': []}
        for r in rows:
            b = _bucket(r)
            if b is not None:
                buckets[b].append(r)
        for r in low_conv:
            b = _bucket(r)
            if b is not None:
                low_conv_buckets[b].append(r)

        # Section order is intentional — most-actionable first:
        #   1. ☀️ BMO — opens in minutes, immediate setup
        #   2. 📊 Yesterday-AMC reactions — overnight gappers tradeable today
        #   3. 🌙 AMC — reports later tonight, set up but not yet actionable
        # Per-section caps: BMO/AMC each 10. Intraday/unknown rows
        # are dropped (foreign listings / TNS placeholders).
        SECTION_CAP = {'bmo': 10, 'amc': 10}

        def _build_bucket_section(header, bucket, cap, low_conv_bucket=None):
            low_conv_bucket = low_conv_bucket or []
            if not bucket and not low_conv_bucket:
                return None
            total = len(bucket) + len(low_conv_bucket)
            sec_lines = [f'\n**{header}** ({total})']
            if bucket:
                kept = bucket[:cap]
                sec_lines.extend(_row_line(r) for r in kept)
                if len(bucket) > cap:
                    sec_lines.append(f'_+{len(bucket) - cap} more_')
                sec_lines.extend(_playability_lines(bucket, top_n=5))
            if low_conv_bucket:
                tickers = ', '.join(r['ticker'] for r in low_conv_bucket)
                sec_lines.append(
                    f'  ⤷ _Also reporting (lower conviction): {tickers}_'
                )
            return '\n'.join(sec_lines)

        sections = []

        # 1. BMO
        bmo = _build_bucket_section('☀️ Reporting Before Open',
                                     buckets['bmo'], SECTION_CAP['bmo'],
                                     low_conv_buckets['bmo'])
        if bmo:
            sections.append(bmo)

        # 2. Yesterday-AMC reactions — last night's AMC reporters with
        # today's pre-market gap. The actual market reaction to the news
        # that dropped 4-5 PM yesterday lives in today's pre-market gap.
        # Phase 1.6: each row also carries a conditional lean from the
        # past 12Q earnings_reactions, rendered as a sub-line.
        amc_reactions = earnings_data.get('yesterday_amc_reactions') or []
        if amc_reactions:
            r_lines = [
                f'\n**\U0001f4ca Reactions to Last Night’s AMC** '
                f'(top {len(amc_reactions)} by |gap|)'
            ]
            for r in amc_reactions:
                r_lines.append(_row_line(r, show_tier_badge=False))
                lean = r.get('conditional_lean') or {}
                sentence = lean.get('sentence') or ''
                lean_phrase = lean.get('lean')
                if sentence and lean_phrase and lean_phrase != 'skip':
                    r_lines.append(
                        f'  → {sentence} · lean: **{lean_phrase}**'
                    )
                elif sentence:
                    # Sample too small / no clear pattern — surface
                    # the count but no directional verb.
                    r_lines.append(f'  → {sentence}')
            sections.append('\n'.join(r_lines))

        # 3. Tonight's AMC — reports after today's close
        amc = _build_bucket_section('\U0001f319 Reporting After Close',
                                     buckets['amc'], SECTION_CAP['amc'],
                                     low_conv_buckets['amc'])
        if amc:
            sections.append(amc)

        # 4. High-Flow Watchlist (Track B) — IPO-edge names with huge
        # institutional flow but < 12Q earnings history. No archetype/
        # score (sample too small) — just flow stats + nQ. Sorted by
        # OI DESC per user policy 2026-05-14.
        watchlist = earnings_data.get('watchlist') or []
        if watchlist:
            def _compact(n):
                """Format 768421 → '768k', 1_530_000 → '1.5M'."""
                v = _valid_num(n)
                if v is None or v <= 0:
                    return None
                if v >= 1_000_000_000:
                    return f'{v/1_000_000_000:.1f}B'
                if v >= 1_000_000:
                    return f'{v/1_000_000:.1f}M'
                if v >= 1_000:
                    return f'{v/1_000:.0f}k'
                return f'{v:.0f}'

            w_lines = [
                f'\n**\U0001f4ca High-Flow Watchlist** ({len(watchlist)})',
                '_Huge flow but < 12Q history — no score/archetype. DYOR._'
            ]
            for r in watchlist:
                parts = []
                em = _valid_num(r.get('expected_move'))
                if em is not None:
                    parts.append(f'EM ${em:.2f}')
                oi = _compact(r.get('open_interest'))
                if oi:
                    parts.append(f'OI {oi}')
                vol = _compact(r.get('options_volume'))
                if vol:
                    parts.append(f'Vol {vol}')
                mcap = _compact(r.get('market_cap'))
                if mcap:
                    parts.append(f'{mcap} mcap')
                nq = r.get('playability_n_q') or 0
                if nq:
                    parts.append(f'nQ={nq}')
                extra = f' — {" | ".join(parts)}' if parts else ''
                w_lines.append(f"**{r['ticker']}**{extra}")
            sections.append('\n'.join(w_lines))

        description = '\n'.join(sections).strip()

    if len(description) > 4090:
        # Never turn a financial value into a different one by cutting a row.
        notice = '\n_... truncated_'
        head = description[:4090 - len(notice) + 1]
        kept = head.rsplit('\n', 1)[0] if '\n' in head else ''
        description = kept.rstrip() + notice

    return {
        'title': title,
        'description': description,
        'color': 0xf39c12,
    }

def _build_calendar_embed(events: dict, mode: str = 'daily') -> dict:
    """Embed 3: Economic calendar.

    In daily mode: today's events in description, rest-of-week in a field.
    In weekly mode (Sunday brief): week-ahead events grouped by day in
    the description (no "today" section since today is Sunday).
    """
    today_evts = events.get('today', [])
    week_evts = events.get('week', [])

    def _ev_line(ev, with_day=False):
        # Red = high impact, orange = medium (matches ForexFactory's folder colors)
        icon = '\U0001f534' if ev['importance'] == 'high' else '\U0001f7e0'
        time_str = ev['time'] or 'TBD'
        if with_day:
            d = ev['date']
            day_str = d.strftime('%a %m/%d') if hasattr(d, 'strftime') else str(d)
            prefix = f'{day_str} {time_str}'.strip()
        else:
            prefix = time_str
        line = f'{icon} **{prefix}** {ev["name"]}'
        # Surface forecast + previous (ForexFactory provides these).
        # Labels use Exp/Prev for clarity (vs FF's terse F/P).
        parts = []
        if ev.get('forecast'):
            parts.append(f'Exp={ev["forecast"]}')
        if ev.get('previous'):
            parts.append(f'Prev={ev["previous"]}')
        if parts:
            line += f' ({", ".join(parts)})'
        return line

    if mode == 'weekly':
        # Group week events by day
        if not week_evts and not today_evts:
            description = 'No major events this week'
        else:
            from collections import OrderedDict
            by_date = OrderedDict()
            for ev in week_evts:
                by_date.setdefault(ev['date'], []).append(ev)

            sections = []
            total_chars = 0
            for d, day_evts in by_date.items():
                day_str = d.strftime('%a %m/%d') if hasattr(d, 'strftime') else str(d)
                header = f'\n**{day_str}** ({len(day_evts)})'
                lines = [header]
                for ev in day_evts[:6]:
                    lines.append(_ev_line(ev, with_day=False))
                if len(day_evts) > 6:
                    lines.append(f'_+{len(day_evts) - 6} more_')
                section = '\n'.join(lines)
                if total_chars + len(section) > 3800:
                    sections.append('\n_... truncated_')
                    break
                sections.append(section)
                total_chars += len(section)
            description = '\n'.join(sections).strip()

        total = len(week_evts)
        return {
            'title': f'Economic Calendar — Week Ahead ({total})',
            'description': description,
            'color': 0x95a5a6,
        }

    # Daily mode
    if today_evts:
        today_text = '\n'.join(_ev_line(ev) for ev in today_evts[:8])
    else:
        today_text = 'No major events today'

    embed = {
        'title': 'Economic Calendar',
        'description': today_text,
        'color': 0x95a5a6,
    }

    # Week ahead compact field (up to 6 entries)
    if week_evts:
        week_lines = [_ev_line(ev, with_day=True) for ev in week_evts[:6]]
        embed['fields'] = [{
            'name': 'This Week',
            'value': '\n'.join(week_lines),
            'inline': False,
        }]

    return embed


_CODE_FENCE_OPEN = '```\n'
_CODE_FENCE_CLOSE = '\n```'
_CONTINUED = ' (continued)'


def _playbook_code_fields(ticker: str, text: str) -> list[dict]:
    """One ticker's playbook as code-block fields, each within Discord's
    MAX_FIELD_VALUE with the fences counted (Codex P2 on #1832: a 1,024
    character cut plus the eight fence characters made a field Discord
    rejects, and with it the whole message). The text is split at line
    breaks, a line longer than a field is split inside it, and nothing is
    cut. The first field is "{ticker} Playbook", later ones add
    " (continued)", in order."""
    budget = MAX_FIELD_VALUE - len(_CODE_FENCE_OPEN) - len(_CODE_FENCE_CLOSE)
    pieces: list[str] = []
    for line in str(text).split('\n'):
        while len(line) > budget:
            pieces.append(line[:budget])
            line = line[budget:]
        pieces.append(line)
    chunks: list[str] = []
    current: Optional[str] = None
    for piece in pieces:
        if current is None:
            current = piece
        elif len(current) + 1 + len(piece) <= budget:
            current += '\n' + piece
        else:
            chunks.append(current)
            current = piece
    if current is not None:
        chunks.append(current)
    return [{
        'name': f'{ticker} Playbook' + (_CONTINUED if i else ''),
        'value': f'{_CODE_FENCE_OPEN}{chunk}{_CODE_FENCE_CLOSE}',
        'inline': False,
    } for i, chunk in enumerate(chunks)]


def _build_playbook_embed(brief: dict) -> dict:
    """Embed: per-ticker Strat playbook with trigger, stop, T1/T2 + R:R.

    Each ticker gets one field with the multiline format produced by
    lib.strat_levels.format_levels_for_brief, optionally followed by a
    full-width LLM "Why this trigger" field. The catalyst-aware ORB
    recommendation goes in the description, with an optional LLM
    explanation ("which window was picked, what the alternatives are")
    appended underneath.
    """
    fields = []
    orb_window = brief.get('recommended_orb_window') or '5m'
    orb_reason = brief.get('recommended_orb_reason') or ''

    # 🧠 LLM playbook header — explains why this ORB window vs the 5/15/30
    # alternatives. PR β fills brief['llm_orb_explanation']; PR α
    # reserves the slot.
    description_parts = [orb_reason] if orb_reason else []
    orb_text = brief.get('llm_orb_explanation')
    if orb_text:
        description_parts.append('')
        description_parts.append('\U0001F9E0 ' + str(orb_text))
    description = '\n'.join(description_parts) if description_parts else ''

    for ticker, d in brief.get('tickers', {}).items():
        if not d.get('playbook'):
            continue
        fields.extend(_playbook_code_fields(ticker, d['playbook']))

        # 🧠 Per-ticker playbook explanation — explains why this trigger /
        # what the trader should watch. Sits directly under the playbook
        # code-block so it reads as commentary on the levels above.
        playbook_text = d.get('llm_playbook')
        if playbook_text:
            fields.append({
                'name': f'\U0001F9E0 {ticker} — Why this trigger',
                'value': _truncate(str(playbook_text), MAX_FIELD_VALUE),
                'inline': False,
            })

    return {
        'title': f'Strat Playbook — {orb_window} ORB',
        'description': description,
        'fields': fields,
        'color': 0x9b59b6,
    }


# Discord's cap on fields in one embed.
MAX_EMBED_FIELDS = 25
_WHY_PREFIX = '\U0001F9E0 '


def _split_playbook_embed(embed: dict) -> list[dict]:
    """The playbook embed as one or more embeds, each within the
    per-message budget (MAX_EMBED_CHARS, measured as the routed check
    measures it) and MAX_EMBED_FIELDS, so no ticker's plan is dropped for
    size (Codex P2 on #1832: six tickers with the exits spec's plan and a
    "Why this trigger" each outgrew one message). A ticker's playbook field
    and its "Why this trigger" field stay together, in order. The first
    embed keeps the title and description; each later one is titled as a
    continuation."""
    fields = embed.get('fields') or []
    groups: list[list[dict]] = []
    for f in fields:
        name = str(f.get('name', ''))
        if groups and (name.startswith(_WHY_PREFIX) or name.endswith(_CONTINUED)):
            groups[-1].append(f)
        else:
            groups.append([f])
    title = embed.get('title') or ''

    def _fits(e: dict) -> bool:
        return (len(json.dumps(e)) <= MAX_EMBED_CHARS
                and len(e['fields']) <= MAX_EMBED_FIELDS)

    def _next(fields_: list) -> dict:
        return {**embed, 'title': f'{title}{_CONTINUED}', 'description': '',
                'fields': list(fields_)}

    # A ticker whose fields cannot share one embed even alone is packed
    # field by field, still in order, rather than dropped for size.
    units: list[list[dict]] = []
    for group in groups:
        if _fits(_next(group)):
            units.append(group)
        else:
            units.extend([f] for f in group)
    chunks: list[dict] = []
    current = {**embed, 'fields': []}
    for unit in units:
        trial = {**current, 'fields': current['fields'] + unit}
        if _fits(trial) or not current['fields']:
            current = trial
            continue
        chunks.append(current)
        current = _next(unit)
    if current['fields']:
        chunks.append(current)
    return chunks


def format_discord_messages_routed(brief: dict) -> list[tuple[str, dict]]:
    """Format brief as a list of (channel_kind, payload) tuples.

    Returns one message or more, each tagged with the webhook channel it
    should post to:

      ('main', overview + ticker_analysis)   — analytics
      ('main', playbook), one or more        — the Strat playbook, split
                                               by _split_playbook_embed
      ('earnings', earnings)                 — company earnings
      ('main', economic calendar)            — macro events

    The caller maps `channel_kind` to a webhook URL. If the earnings
    webhook isn't configured, the caller falls back to the main
    webhook so behaviour stays compatible.

    Per-message truncation still applies — if a single message would
    exceed 6000 chars on its own, lower-priority embeds drop within
    that message until it fits. The OTHER messages are unaffected.
    """
    overview = _build_overview_embed(brief)
    ticker_fields = _build_ticker_fields(brief)
    mode = brief.get('earnings', {}).get('mode', 'daily')
    calendar = _build_calendar_embed(brief.get('events', {}), mode=mode)
    earnings = _build_earnings_embed(brief.get('earnings', {}))
    playbook = _build_playbook_embed(brief)

    ticker_embed = {
        'title': 'Ticker Analysis',
        'fields': ticker_fields,
        'color': overview.get('color', 0x3498db),
    }

    # ── Main channel — analytics (overview + ticker analysis) ──────
    analytics_msg = [overview, ticker_embed]

    # ── Main channel — Strat Playbook (separate message so it doesn't
    # share the analytics char budget — historically the playbook was
    # dropped on most runs because overview+ticker already filled the
    # 6000-char per-message cap. Same split-for-budget pattern the
    # macro calendar already uses below.) ────────────────────────────
    # The playbook itself is split into as many messages as its fields
    # need, each with its own budget, so no ticker's plan is dropped.
    playbook_msgs = [[chunk] for chunk in _split_playbook_embed(playbook)]

    # ── Earnings channel — company earnings ─────────────────────────
    earnings_msg = []
    if earnings.get('fields') or earnings.get('description'):
        earnings_msg.append(earnings)

    # ── Main channel — macro calendar (separate message so it doesn't
    # eat the analytics char budget) ────────────────────────────────
    calendar_msg = []
    if calendar.get('fields') or calendar.get('description'):
        calendar_msg.append(calendar)

    output: list[tuple[str, dict]] = []
    for kind, embeds in [('main', analytics_msg),
                         *(('main', m) for m in playbook_msgs),
                         ('earnings', earnings_msg),
                         ('main', calendar_msg)]:
        # Per-message truncation
        while embeds and sum(len(json.dumps(e)) for e in embeds) > MAX_EMBED_CHARS:
            logger.warning(
                "Discord payload over %d chars, dropping %s",
                MAX_EMBED_CHARS, embeds[-1].get('title'),
            )
            embeds.pop()
        if embeds:
            output.append((kind, {'embeds': embeds}))
    return output


def format_discord_messages(brief: dict) -> list[dict]:
    """Backward-compatible API. Returns just the payloads (drops the
    channel-kind tag). Tests + legacy callers keep working unchanged;
    new callers should prefer format_discord_messages_routed to honour
    the earnings channel split.
    """
    return [msg for _kind, msg in format_discord_messages_routed(brief)]


def format_discord_message(brief: dict) -> dict:
    """Legacy single-payload API kept for back-compat with tests + any
    direct callers. Returns one Discord payload containing the analytics
    half — Overview + Ticker Analysis + Strat Playbook (when present).

    PR #522 split the playbook into its own routed message so it gets
    its own 6000-char budget. This function merges it back in for the
    single-payload contract so the playbook isn't silently lost for any
    legacy caller. Earnings + Calendar move to other messages and are
    not included here (matches pre-#522 behavior — the legacy contract
    was analytics-only).
    """
    routed = format_discord_messages_routed(brief)
    embeds: list[dict] = []
    for kind, msg in routed:
        if kind != 'main':
            break   # hit the earnings channel — stop
        first = (msg.get('embeds') or [{}])[0]
        if 'Calendar' in (first.get('title') or ''):
            break   # hit the macro calendar (still 'main') — stop
        embeds.extend(msg.get('embeds') or [])
    return {'embeds': embeds}


# ── The late slot (BRIEF_RUN_SLOT=late) ─────────────────────────────────────
#
# FEAT-PLAYBOOK-001 (docs/superpowers/specs/2026-11-14-feat-playbook-001-brief-late-slot.md).
# A second run of this job at 09:20 America/New_York waits for the premarket
# refresh, rebuilds the day's levels from that snapshot and replaces the
# session's canonical rows before the write cutoff. Every clock read goes
# through lib.eastern_time (CLAUDE.md 3.9).

RUN_SLOTS = ('early', 'late')
LATE_SLOT_START = time(9, 20)             # a usable snapshot is stamped at or after this
LATE_SLOT_WAIT_DEADLINE = time(9, 27)     # the wait for the refresh ends here
LATE_SLOT_WRITE_CUTOFF = time(9, 29, 30)  # no canonical statement is sent at or after this
LATE_SLOT_POLL_SECONDS = 5
LATE_SLOT_READ_TIMEOUT_S = 5              # statement timeout of one stamp read


class LateSlotClock(NamedTuple):
    """The slot's three instants on the session date, in UTC."""
    start: datetime
    wait_deadline: datetime
    write_cutoff: datetime


def _resolve_run_slot() -> str:
    """The run slot named by BRIEF_RUN_SLOT: unset, blank or 'early' is
    'early', 'late' is 'late'. The value is stripped and compared exactly;
    anything else raises ValueError naming it, so a typo never runs as the
    early slot."""
    raw = (os.environ.get('BRIEF_RUN_SLOT') or '').strip()
    if raw in ('', 'early'):
        return 'early'
    if raw == 'late':
        return 'late'
    raise ValueError(f"BRIEF_RUN_SLOT must be one of {RUN_SLOTS}; got {raw!r}")


def _late_slot_clock(session_date: date) -> LateSlotClock:
    """09:20:00, 09:27:00 and 09:29:30 America/New_York on `session_date`
    as UTC instants (14:20Z in winter, 13:20Z in summer)."""
    start, wait_deadline = eastern_bounds_utc(session_date, LATE_SLOT_START,
                                              LATE_SLOT_WAIT_DEADLINE)
    _, write_cutoff = eastern_bounds_utc(session_date, LATE_SLOT_START,
                                         LATE_SLOT_WRITE_CUTOFF)
    return LateSlotClock(start, wait_deadline, write_cutoff)


def _eastern_now() -> datetime:
    """The exchange's clock, looked up on lib.eastern_time at call time so
    one replacement of eastern_now freezes a whole run."""
    from lib import eastern_time  # noqa: PLC0415
    return eastern_time.eastern_now()


class LateSlotWait(NamedTuple):
    """What the wait on the refresh found."""
    ready: bool
    stamps: dict      # ticker -> aware UTC datetime, or None (no row, no stamp, no read succeeded)
    reasons: dict     # ticker -> reason, only for a ticker that did not pass
    polls: int        # stamp reads attempted
    waited_s: float   # by the injected clock, first check to return


def _sleep(seconds: float) -> None:
    """time.sleep under a module name, so a test replaces the wait's sleep."""
    import time as _time  # noqa: PLC0415
    _time.sleep(seconds)


def _late_slot_binds(session_date: date, tickers: list[str]) -> tuple[str, dict]:
    """The `:t0, :t1, ...` placeholder list and the bind values of a keyed
    read for the brief tickers: no ticker text reaches the SQL."""
    params: dict = {'session_date': session_date}
    names = []
    for i, ticker in enumerate(tickers):
        params[f't{i}'] = ticker
        names.append(f':t{i}')
    return ', '.join(names), params


def _null_to_none(value):
    """NULL as pandas hands it back (None, NaN, NaT) is None; anything
    else is itself. A missing value is never read as a number."""
    if value is None or isinstance(value, (dict, list, str)):
        return value
    try:
        return None if pd.isna(value) else value
    except (TypeError, ValueError):
        return value


def _read_late_slot_stamps(session_date: date, tickers: list[str]) -> dict[str, dict]:
    """The refresh's stamp and filter status on the session's own
    market_data_daily row, per brief ticker: {ticker: {'pre_fetched_at',
    'pre_filter_status'}}. A ticker with no row is absent. One keyed
    statement with a statement timeout; a failed read raises
    (query_to_dataframe_strict), it is never read as "no row"."""
    from gcp import database  # noqa: PLC0415
    placeholders, params = _late_slot_binds(session_date, tickers)
    df = database.query_to_dataframe_strict(
        "SELECT ticker, pre_fetched_at, pre_filter_status "
        "FROM market_data_daily "
        f"WHERE date = :session_date AND ticker IN ({placeholders})",
        params, timeout_s=LATE_SLOT_READ_TIMEOUT_S)
    out: dict[str, dict] = {}
    for record in df.to_dict('records'):
        stamp = _null_to_none(record.get('pre_fetched_at'))
        if isinstance(stamp, pd.Timestamp):
            stamp = stamp.to_pydatetime()
        if stamp is not None and stamp.tzinfo is not None:
            stamp = as_utc_instant(stamp)
        out[str(record['ticker'])] = {
            'pre_fetched_at': stamp,
            'pre_filter_status': _null_to_none(record.get('pre_filter_status')),
        }
    return out


def _late_slot_stamp_reason(row: Optional[dict], clock: LateSlotClock) -> Optional[str]:
    """Why a ticker's refresh row is not a usable 09:20 snapshot, or None
    when it is. First that applies: no row; no stamp; a stamp with no zone
    (never localized by guess); a stamp before the slot's start; a filter
    status other than ok (the level builder refuses that snapshot)."""
    if row is None:
        return 'no row'
    stamp = row.get('pre_fetched_at')
    if stamp is None:
        return 'no stamp'
    if stamp.tzinfo is None or stamp.utcoffset() is None:
        return 'stamp has no zone'
    if stamp < clock.start:
        return f"stamp {as_eastern_time(stamp):%H:%M:%S}"
    status = row.get('pre_filter_status')
    if status != 'ok':
        return f"status {'none' if status is None else status}"
    return None


def _wait_for_late_snapshot(session_date: date, tickers: list[str], clock: LateSlotClock, *,
                            now: Optional[Callable[[], datetime]] = None,
                            sleep: Optional[Callable[[float], None]] = None,
                            read: Optional[Callable] = None) -> LateSlotWait:
    """Poll the refresh's stamps every LATE_SLOT_POLL_SECONDS until every
    brief ticker has a usable 09:20 snapshot, or the wait deadline.

    The clock is checked before every read: at or after the deadline the
    wait returns not ready without reading. A read that raises is logged at
    WARNING and counted, and the next poll still runs. Not ready carries one
    reason per ticker that did not pass, from the last read that succeeded;
    `read failed: <type>` when none did; `no read before the deadline` when
    none was attempted. The run never rebuilds from the early snapshot
    (CLAUDE.md 3.7): not ready is a refusal the caller reports."""
    now = now or _eastern_now
    sleep = sleep or _sleep
    read = read or _read_late_slot_stamps
    started = now()
    polls = 0
    last_rows: Optional[dict] = None
    last_error: Optional[BaseException] = None

    def _result(ready: bool, reasons: dict) -> LateSlotWait:
        rows = last_rows or {}
        stamps = {t: (rows.get(t) or {}).get('pre_fetched_at') for t in tickers}
        return LateSlotWait(ready, stamps, reasons, polls,
                            (now() - started).total_seconds())

    while as_utc_instant(now()) < clock.wait_deadline:
        polls += 1
        try:
            rows = read(session_date, tickers)
        except Exception as exc:  # noqa: BLE001 -- reported as a refusal, never as a pass
            logger.warning("late slot stamp read failed: %s: %s", type(exc).__name__, exc)
            last_error = exc
        else:
            last_rows = rows
            reasons = {}
            for ticker in tickers:
                reason = _late_slot_stamp_reason(rows.get(ticker), clock)
                if reason is not None:
                    reasons[ticker] = reason
            if not reasons:
                return _result(True, {})
        sleep(LATE_SLOT_POLL_SECONDS)

    if last_rows is not None:
        reasons = {}
        for ticker in tickers:
            reason = _late_slot_stamp_reason(last_rows.get(ticker), clock)
            if reason is not None:
                reasons[ticker] = reason
    elif last_error is not None:
        reasons = {t: f"read failed: {type(last_error).__name__}" for t in tickers}
    else:
        reasons = {t: 'no read before the deadline' for t in tickers}
    return _result(False, reasons)


def _aware_or_none(value) -> Optional[datetime]:
    """An instant from a level_basis (an ISO string, or a datetime) as an
    aware UTC datetime; None when it is missing, unreadable or carries no
    zone. A zone is never assumed."""
    value = _null_to_none(value)
    if value is None:
        return None
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            return None
    if isinstance(value, pd.Timestamp):
        value = value.to_pydatetime()
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        return None
    return as_utc_instant(value)


_ROWS_IN_FORCE_LEVELS = (
    'calls_trigger_name', 'calls_trigger_price', 'calls_stop_price', 'calls_t1_price',
    'puts_trigger_name', 'puts_trigger_price', 'puts_stop_price', 'puts_t1_price',
)


def _read_rows_in_force(session_date: date, tickers: list[str]) -> dict[str, dict]:
    """The session's canonical premarket_analysis rows for the brief
    tickers, whatever their run_kind (a replay row must be seen), as
    {ticker: {...}}; a ticker with no row is absent.

    Per row: run_kind; analysis_ts (aware UTC); built_at (the level_basis's
    own string, or None); built (aware: built_at when it parses with a zone,
    else analysis_ts); fetched_at (aware, the basis's premarket fetch time,
    or None); pre_high and pre_low of that snapshot; and the trigger name
    and price, stop and first target of each side. NULL and NaN are None.
    One keyed statement through the strict reader: a failed read raises and
    is never read as "no earlier row" (CLAUDE.md 3.7)."""
    from gcp import database  # noqa: PLC0415
    from lib.strat_levels import parse_level_basis  # noqa: PLC0415
    placeholders, params = _late_slot_binds(session_date, tickers)
    df = database.query_to_dataframe_strict(
        "SELECT ticker, run_kind, analysis_ts, level_basis, "
        "calls_trigger_name, calls_trigger_price, calls_stop_price, calls_t1_price, "
        "puts_trigger_name, puts_trigger_price, puts_stop_price, puts_t1_price "
        "FROM premarket_analysis "
        f"WHERE analysis_date = :session_date AND ticker IN ({placeholders})",
        params)
    out: dict[str, dict] = {}
    for record in df.to_dict('records'):
        written = record.get('analysis_ts')
        if isinstance(written, pd.Timestamp):
            written = written.to_pydatetime()
        analysis_ts = as_utc_instant(written)      # raises on a value with no zone
        basis = parse_level_basis(_null_to_none(record.get('level_basis'))) or {}
        premarket = basis.get('premarket') if isinstance(basis.get('premarket'), dict) else {}
        built_at = _null_to_none(basis.get('built_at')) or None
        row = {
            'run_kind': _null_to_none(record.get('run_kind')),
            'analysis_ts': analysis_ts,
            'built_at': built_at,
            'built': _aware_or_none(built_at) or analysis_ts,
            'fetched_at': _aware_or_none(premarket.get('fetched_at')),
            'pre_high': _null_to_none(premarket.get('pre_high')),
            'pre_low': _null_to_none(premarket.get('pre_low')),
        }
        for column in _ROWS_IN_FORCE_LEVELS:
            row[column] = _null_to_none(record.get(column))
        out[str(record['ticker'])] = row
    return out


def _rows_current(rows: dict, stamps: dict, tickers: list[str]) -> bool:
    """True only when every brief ticker's row is live and was built on a
    premarket snapshot fetched at or after the stamp this run waited on.
    A missing row, a missing stamp or a row with no recorded fetch time is
    not current; neither is an empty ticker list."""
    if not tickers:
        return False
    for ticker in tickers:
        row, stamp = rows.get(ticker), stamps.get(ticker)
        if row is None or stamp is None or row.get('run_kind') != 'live':
            return False
        fetched = row.get('fetched_at')
        if fetched is None or fetched < stamp:
            return False
    return True


_LATE_UNUSABLE_STATUSES = ('NO DATA', 'STALE_DAILY_DATA', 'PLAYBOOK_FAILED')


def _late_build_refusal(brief: dict, tickers: list[str], clock: LateSlotClock) -> Optional[str]:
    """Why a late build may not replace the canonical rows, or None when it
    may. Every brief ticker must be built, with a status that is not NO DATA,
    STALE_DAILY_DATA or PLAYBOOK_FAILED, a level_basis whose premarket_status
    is ok, and a premarket snapshot fetched at or after the slot's start;
    and the build's tickers must be the set the wait checked. The first
    ticker that fails is named, in the order of `tickers`."""
    built = brief.get('tickers') or {}
    for ticker in tickers:
        if ticker not in built:
            return f"{ticker}: not built"
        data = built[ticker] or {}
        if data.get('status') in _LATE_UNUSABLE_STATUSES:
            return f"{ticker}: status {data['status']}"
        basis = data.get('level_basis')
        if not isinstance(basis, dict):
            return f"{ticker}: no level_basis"
        if basis.get('premarket_status') != 'ok':
            return f"{ticker}: premarket_status {basis.get('premarket_status')}"
        premarket = basis.get('premarket') if isinstance(basis.get('premarket'), dict) else {}
        fetched = _aware_or_none(premarket.get('fetched_at'))
        if fetched is None:
            return f"{ticker}: snapshot has no fetch time"
        if fetched < clock.start:
            return (f"{ticker}: snapshot fetched {as_eastern_time(fetched):%H:%M:%S} ET, "
                    f"before {as_eastern_time(clock.start):%H:%M:%S} ET")
    if set(built) != set(tickers):
        return f"built {sorted(built)}, waited on {sorted(tickers)}"
    return None


class LateSlotWrite:
    """What persist_to_cloud_sql needs to do the late slot's one guarded
    overwrite, and where it reports what happened.

    In: the slot's clock, the brief tickers, the rows in force as this run
    read them after its wait, the build check's refusal (or None) and,
    for tests, the clock to read at the write check.
    Out, None until persist_to_cloud_sql sets them: `outcome` ('applied',
    'build_not_usable', 'row_changed' or 'past_cutoff'), `reason`,
    `written_at` (the UTC instant of the write check, stored as
    analysis_ts), `history_recorded` and `rows_now` (the re-read)."""

    def __init__(self, clock: LateSlotClock, tickers: list[str], rows_read: dict,
                 refusal: Optional[str] = None,
                 now: Optional[Callable[[], datetime]] = None):
        self.clock = clock
        self.tickers = list(tickers)
        self.rows_read = rows_read
        self.refusal = refusal
        self.now = now
        self.outcome: Optional[str] = None
        self.reason: Optional[str] = None
        self.written_at: Optional[datetime] = None
        self.history_recorded: Optional[bool] = None
        self.rows_now: Optional[dict] = None


def _row_identity(row: Optional[dict]) -> Optional[tuple]:
    """What must not move between the late run's read and its write."""
    if row is None:
        return None
    return (row.get('run_kind'), row.get('analysis_ts'), row.get('built_at'))


# The late slot's notes. Pure: they format what the run read and built.
# Discord limits a description to 4096 characters and a message to
# MAX_EMBED_CHARS.
MAX_EMBED_DESCRIPTION = 4096
_NOTE_INDENT = '     '
_NOTE_SIDES = ('calls', 'puts')


def _note_price(value) -> str:
    """A price for a note: N/A when it is missing (None or NaN), never 0."""
    return _fmt_price(_null_to_none(value))


def _note_time(instant: Optional[datetime], fmt: str = '%H:%M') -> str:
    """A stored instant on the exchange's clock, or N/A when it is missing."""
    return f"{as_eastern_time(instant):{fmt}}" if instant is not None else 'N/A'


def _price_changed(old, new) -> bool:
    """A different price in cents (lib.strat_levels.price_cents), or a
    price on exactly one side. Missing on both sides is not a change."""
    from lib.strat_levels import price_cents  # noqa: PLC0415
    old, new = _null_to_none(old), _null_to_none(new)
    if old is None and new is None:
        return False
    if old is None or new is None:
        return True
    return price_cents(old) != price_cents(new)


def _note_was_now(old, new) -> str:
    if _price_changed(old, new):
        return f"{_note_price(old)} to {_note_price(new)}"
    return f"{_note_price(new)} unchanged"


def _note_name(value) -> str:
    value = _null_to_none(value)
    return str(value) if value else 'none'


def _late_values(data: dict) -> dict:
    """A late brief ticker entry in the shape of a row in force."""
    basis = data.get('level_basis') if isinstance(data.get('level_basis'), dict) else {}
    premarket = basis.get('premarket') if isinstance(basis.get('premarket'), dict) else {}
    out = {'fetched_at': _aware_or_none(premarket.get('fetched_at')),
           'pre_high': premarket.get('pre_high'), 'pre_low': premarket.get('pre_low')}
    for column in _ROWS_IN_FORCE_LEVELS:
        out[column] = data.get(column)
    return out


def _levels_updated_block(ticker: str, was: Optional[dict], now: dict) -> str:
    """One ticker's block of the levels-updated note."""
    if was is None:
        lines = [f"{ticker}  no earlier row for the session; premarket high "
                 f"{_note_price(now['pre_high'])}, low {_note_price(now['pre_low'])} "
                 f"(fetched {_note_time(now['fetched_at'])})"]
        for side in _NOTE_SIDES:
            lines.append(
                f"{_NOTE_INDENT}{side}: trigger {_note_name(now[f'{side}_trigger_name'])} "
                f"{_note_price(now[f'{side}_trigger_price'])}; "
                f"stop {_note_price(now[f'{side}_stop_price'])}; "
                f"first target {_note_price(now[f'{side}_t1_price'])}")
        return '\n'.join(lines)

    lines = [f"{ticker}  premarket high {_note_was_now(was.get('pre_high'), now['pre_high'])}, "
             f"low {_note_was_now(was.get('pre_low'), now['pre_low'])} "
             f"(fetched {_note_time(was.get('fetched_at'))}, {_note_time(now['fetched_at'])}; "
             f"earlier row built {_note_time(was.get('built'), '%H:%M:%S')} ET)"]
    any_change = False
    for side in _NOTE_SIDES:
        changes = []
        old_name = _note_name(was.get(f'{side}_trigger_name'))
        new_name = _note_name(now[f'{side}_trigger_name'])
        old_price, new_price = was.get(f'{side}_trigger_price'), now[f'{side}_trigger_price']
        if old_name != new_name or _price_changed(old_price, new_price):
            changes.append(f"trigger {old_name} {_note_price(old_price)} to "
                           f"{new_name} {_note_price(new_price)}")
        for column, word in ((f'{side}_stop_price', 'stop'), (f'{side}_t1_price', 'first target')):
            if _price_changed(was.get(column), now[column]):
                changes.append(f"{word} {_note_price(was.get(column))} to {_note_price(now[column])}")
        if changes:
            any_change = True
            lines.append(f"{_NOTE_INDENT}{side}: " + '; '.join(changes))
    if not any_change:
        lines.append(f"{_NOTE_INDENT}trigger, stop and first target unchanged")
    return '\n'.join(lines)


def _note_payload(title: str, head: list[str], blocks: list[str], tail: list[str],
                  color: int) -> dict:
    """One embed whose description is `head`, then as many whole `blocks`
    as fit Discord's limits, then `tail`. Blocks are dropped from the end
    and counted, never cut."""
    shown = list(blocks)
    while True:
        dropped = len(blocks) - len(shown)
        lines = head + shown
        if dropped:
            lines = lines + [f"{dropped} more ticker(s) not shown."]
        payload = {'embeds': [{'title': title, 'description': '\n'.join(lines + tail),
                               'color': color}]}
        if not shown or (len(payload['embeds'][0]['description']) <= MAX_EMBED_DESCRIPTION
                         and len(json.dumps(payload)) <= MAX_EMBED_CHARS):
            return payload
        shown.pop()


def format_levels_updated_note(session_date: date, earlier: dict, brief: dict,
                               result: LateSlotWrite) -> dict:
    """The late slot's one message when it rewrote the rows: per ticker the
    premarket high and low of the earlier row and of the late build with
    when each snapshot was fetched, and per side only what changed among
    the trigger (name and price), the stop and the first target. A change
    is a different name or a different price in cents. A ticker with no
    earlier row says so and is shown in full. The times are the rows' own.
    `earlier` is what _read_rows_in_force returned before the build."""
    blocks = [_levels_updated_block(ticker, earlier.get(ticker), _late_values(data or {}))
              for ticker, data in (brief.get('tickers') or {}).items()]
    tail = []
    if result.history_recorded is False:
        tail.append("History row not recorded: the late build is in the job log.")
    title = (f"Levels updated: {session_date:%a %b %d}, "
             f"{_note_time(result.written_at)} ET")
    return _note_payload(title, [], blocks, tail, 0x2ecc71)


def format_late_not_applied_note(session_date: date, outcome: str, reason: str,
                                 rows: dict, tickers: list[str]) -> dict:
    """The late slot's one line when it did not rewrite the rows: the
    outcome and its reason, then per brief ticker when the row in force was
    built and on which snapshot, or that no row exists for the session."""
    blocks = []
    for ticker in tickers:
        row = rows.get(ticker)
        if row is None:
            blocks.append(f"{ticker}: no row for the session")
        elif row.get('fetched_at') is None:
            blocks.append(f"{ticker}: row in force built "
                          f"{_note_time(row.get('built'), '%H:%M:%S')} ET, "
                          f"no premarket snapshot recorded")
        else:
            blocks.append(f"{ticker}: row in force built "
                          f"{_note_time(row.get('built'), '%H:%M:%S')} ET on the snapshot "
                          f"fetched {_note_time(row['fetched_at'], '%H:%M:%S')} ET")
    head = [_truncate(f"{outcome}: {reason}", MAX_EMBED_DESCRIPTION // 2)]
    return _note_payload(f"Late levels not applied: {session_date:%a %b %d}",
                         head, blocks, [], 0xe67e22)


def format_late_run_failed_note(exc: BaseException) -> dict:
    """The one line a late run that raised tries to post before it exits."""
    return {'embeds': [{
        'title': 'Late brief run failed',
        'description': (f"Late brief run failed ({type(exc).__name__}). "
                        f"Check the brief row before the open."),
        'color': 0xe74c3c}]}


# ── Cloud SQL Persistence ───────────────────────────────────────────────────

def _resolve_run_kind_and_update(allow_update_arg: bool) -> tuple[bool, str]:
    """Resolve allow_update + run_kind from CLI flag and env vars.

    Precedence (highest first):
      1. CLI --update flag → allow_update=True, run_kind='manual_update'
      2. BRIEF_UPDATE=true env → allow_update=True, run_kind='manual_update'
      3. BRIEF_AS_OF set (historical replay) → allow_update=True,
         run_kind='replay_refresh'
      4. otherwise → allow_update=False, run_kind='scheduled' if
         BRIEF_TRIGGERED_BY starts with 'cloud-scheduler', else
         'manual_replay'
    """
    if allow_update_arg or os.environ.get('BRIEF_UPDATE') == 'true':
        return True, 'manual_update'
    if _as_of_override():
        return True, 'replay_refresh'
    triggered_by = os.environ.get('BRIEF_TRIGGERED_BY', '')
    if triggered_by.startswith('cloud-scheduler'):
        return False, 'scheduled'
    return False, 'manual_replay'


class PersistRows(NamedTuple):
    """What a brief would write (build_persist_rows). `rows` is every history
    row before run_kind, triggered_by and notes are added; `canonical` is the
    rows the canonical table would take, each with its run_kind."""
    rows: list
    canonical: list
    playbook_failed: frozenset
    stale_data: frozenset


def build_persist_rows(brief: dict) -> PersistRows:
    """The row-building half of persist_to_cloud_sql. It makes no query, so
    a dry run (--no-persist) can print exactly what would have been written.
    The canonical rows carry run_kind 'replay' under BRIEF_AS_OF and 'live'
    otherwise, and leave out PLAYBOOK_FAILED and STALE_DAILY_DATA tickers."""
    # Honour the brief's resolved analysis_date (BRIEF_AS_OF) so
    # historical replays write to the correct date row, not today's.
    # Falls back to the exchange's date when the brief carries none
    # (the container's UTC date is already tomorrow in the evening).
    analysis_date = brief.get('analysis_date') or market_today()
    rows = []
    # Tickers whose per-ticker playbook block raised. They still go to
    # premarket_analysis_history (audit trail records the failure), but
    # they MUST NOT land in the canonical premarket_analysis row — a
    # partial row with NULL playbook would silently corrupt the morning
    # snapshot on a fresh-day failure.
    playbook_failed = set()
    # Same contract for STALE_DAILY_DATA tickers (Track B audit
    # G.P0.4): the stale-warn path skipped the per-ticker analysis,
    # so the row has no signal_status / strat_candle / playbook. We
    # still want a history row for the audit trail (with a populated
    # `notes` column explaining why), but the canonical row would
    # contain NULL signals across the board — exactly the audit's
    # "republish stale data as fresh" failure mode. Skip canonical;
    # keep history.
    stale_data = set()
    for ticker, data in brief.get('tickers', {}).items():
        if data.get('status') == 'NO DATA':
            continue
        if data.get('status') == 'PLAYBOOK_FAILED':
            playbook_failed.add(ticker)
        if data.get('status') == 'STALE_DAILY_DATA':
            stale_data.add(ticker)
        rows.append({
            'analysis_date': analysis_date,
            'ticker': ticker,
            'price': data.get('price'),
            'rsi': data.get('rsi'),
            'rsi_direction': data.get('rsi_direction'),
            'consecutive_up': data.get('consecutive_up'),
            'consecutive_down': data.get('consecutive_down'),
            'signal_status': data.get('signal_status'),
            'strat_candle': str(data.get('strat_candle', '')),
            'strat_combo': str(data.get('strat_combo', '')),
            'recommended_orb_window': str(data.get('recommended_orb_window', '')),
            'recommended_orb_reason': str(data.get('recommended_orb_reason', '')),
            # The full Strat playbook string rendered by
            # lib.strat_levels.format_levels_for_brief — entry triggers,
            # stops, T1/T2, R:R per ticker. PR #129 added the column;
            # this row-builder was the second half of the fix
            # (without it, the column would still get NULL on upsert).
            'playbook': data.get('playbook'),
            'strat_setup': data.get('strat_setup', False),
            'ftfc_score': data.get('ftfc_score'),
            'ftfc_direction': data.get('ftfc_direction'),
            'ftfc_labels': json.dumps(data.get('ftfc_labels', {})),
            # FTFC proper (price-open-v1), display and storage only. Both
            # tables carry the columns once gcp/schema.sql is applied; until
            # then upsert_dataframe and bulk_insert_dataframe drop them.
            # The dict goes in as is: the reflected JSONB type serializes it
            # to a JSON object (json.dumps first would store a JSON string).
            'tf_continuity': data.get('tf_continuity'),
            'tf_continuity_frames': data.get('tf_continuity_frames'),
            'prev_day_high': data.get('prev_day_high'),
            'prev_day_low': data.get('prev_day_low'),
            # New enriched fields (silently dropped if columns don't exist yet)
            'change_pct': data.get('change_pct'),
            'rvol': data.get('rvol'),
            'sma200': data.get('sma200'),
            'bb_upper': data.get('bb_upper'),
            'bb_lower': data.get('bb_lower'),
            'ema9': data.get('ema9'),
            'ema20': data.get('ema20'),
            'atr14': data.get('atr14'),
            'volatility_20d': data.get('volatility_20d'),
            'macd_cross': data.get('macd_cross'),
            'vol_regime': data.get('vol_regime'),
            'above_sma200': data.get('above_sma200'),
            'stoch_rsi_k': data.get('stoch_k'),
            'stoch_rsi_d': data.get('stoch_d'),
            # Track B audit G.P0.4 + G.P0.5 — freshness telemetry
            'data_as_of': data.get('data_as_of'),
            'data_freshness_status': data.get('data_freshness_status'),

            # Structured playbook fields (foundation for premarket_playbook_resolver
            # outcome tracking — added 2026-05-11). The narrative `playbook`
            # text is what the trader reads; these columns are what the EOD
            # resolver walks intraday bars against to compute trigger-hit /
            # target-hit / stop-hit / EOD-pnl per recommended setup.
            'calls_trigger_price': data.get('calls_trigger_price'),
            'calls_trigger_name':  data.get('calls_trigger_name'),
            'calls_stop_price':    data.get('calls_stop_price'),
            'calls_stop_name':     data.get('calls_stop_name'),
            'calls_t1_price':      data.get('calls_t1_price'),
            'calls_t2_price':      data.get('calls_t2_price'),
            'calls_t3_price':      data.get('calls_t3_price'),
            'puts_trigger_price':  data.get('puts_trigger_price'),
            'puts_trigger_name':   data.get('puts_trigger_name'),
            'puts_stop_price':     data.get('puts_stop_price'),
            'puts_stop_name':      data.get('puts_stop_name'),
            'puts_t1_price':       data.get('puts_t1_price'),
            'puts_t2_price':       data.get('puts_t2_price'),
            'puts_t3_price':       data.get('puts_t3_price'),
            # Exits in thirds: the spaced plan targets (t1..t3 above stay the
            # gating targets).
            'calls_plan_t1_price': data.get('calls_plan_t1_price'),
            'calls_plan_t2_price': data.get('calls_plan_t2_price'),
            'calls_plan_t3_price': data.get('calls_plan_t3_price'),
            'puts_plan_t1_price':  data.get('puts_plan_t1_price'),
            'puts_plan_t2_price':  data.get('puts_plan_t2_price'),
            'puts_plan_t3_price':  data.get('puts_plan_t3_price'),
            # Track B audit G.P2.11 — persist LLM-generated brief
            # commentary for audit trail. The four strings are
            # non-deterministic Gemini-Flash outputs (gcp/brief_explanations.py)
            # rendered live to Discord; pre-W7 they were discarded
            # post-render so no audit could grade what users actually
            # saw on a given morning. Persisting them locks the
            # original morning's text — replays will produce different
            # text but the original is preserved for back-audit.
            #
            # `llm_overview` and `llm_orb_explanation` are top-level on
            # `brief` (one-per-morning); `llm_analysis` and
            # `llm_playbook` are per-ticker on `data`.
            'llm_overview': brief.get('llm_overview'),
            'llm_orb_explanation': brief.get('llm_orb_explanation'),
            'llm_analysis': data.get('llm_analysis'),
            'llm_playbook': data.get('llm_playbook'),
            # FEAT-STRAT-001: the SessionLevels snapshot (levels, ATR(14),
            # the last daily bar date, the session premarket snapshot and
            # the picks). Dropped by upsert_dataframe and
            # bulk_insert_dataframe until gcp/schema.sql adds the column.
            'level_basis': data.get('level_basis'),
        })

    # Provenance on the canonical row (audit 2026-09-14). The history
    # table's `run_kind` is a four-value operational taxonomy
    # ('scheduled' / 'manual_update' / 'replay_refresh' / 'manual_replay');
    # the canonical table takes the three-value data taxonomy shared with
    # trades and signal_alerts, because that is what readers filter on.
    # A BRIEF_AS_OF run reconstructs a past morning, so its row is
    # 'replay': real analysis, but not the brief that was actually
    # published that day, and /api/dashboard must not serve it as one.
    canonical_run_kind = 'replay' if _as_of_override() else 'live'
    skip_canonical = playbook_failed | stale_data
    canonical = [{**r, 'run_kind': canonical_run_kind}
                 for r in rows if r['ticker'] not in skip_canonical]
    return PersistRows(rows=rows, canonical=canonical,
                       playbook_failed=frozenset(playbook_failed),
                       stale_data=frozenset(stale_data))


def history_row_note(brief: dict, built: PersistRows, row: dict) -> Optional[str]:
    """The `notes` text of one premarket_analysis_history row: why a
    STALE_DAILY_DATA or PLAYBOOK_FAILED ticker has no canonical row, None for
    any other ticker. ONE function for persist_to_cloud_sql and the dry run."""
    ticker = row['ticker']
    if ticker in built.stale_data:
        data = brief['tickers'][ticker]
        gap = data.get('freshness_gap_days')
        return (
            f"STALE_DAILY_DATA: data_as_of={data.get('data_as_of')}; "
            f"gap={gap} session(s); analysis skipped to avoid "
            f"republishing stale signals (Track B audit G.P0.4)."
        )
    if ticker in built.playbook_failed:
        return f"PLAYBOOK_FAILED: {brief['tickers'][ticker].get('playbook_error')}"
    return None


def build_history_rows(brief: dict, built: PersistRows, run_kind: str,
                       triggered_by: Optional[str],
                       late_note: Optional[str] = None) -> list:
    """The premarket_analysis_history rows of one run: every built row with
    its run_kind, triggered_by and notes. `late_note` is the late slot's
    LATE_SLOT_APPLIED or LATE_SLOT_NOT_APPLIED text, put in front of the
    ticker's own stale or failed note when it has one. It makes no query.
    ONE function for persist_to_cloud_sql and the dry run."""
    def _notes(row):
        own = history_row_note(brief, built, row)
        if late_note is None:
            return own
        return f"{late_note}; {own}" if own else late_note

    return [
        {**row, 'run_kind': run_kind, 'triggered_by': triggered_by,
         'notes': _notes(row)}
        for row in built.rows
    ]


def plan_canonical_writes(canonical_rows: list, allow_update: bool) -> tuple[list, list]:
    """Which canonical rows a run writes: (rows to write, tickers skipped).

    With `allow_update` every row is written and nothing is read. Without
    it, one `row_exists` SELECT a row decides: a row already in
    premarket_analysis for (analysis_date, ticker) is skipped, which protects
    the canonical morning row. A live run asks only for a live row, so a
    replay's row does not block the day's first live brief; a replay asks
    for any row. ONE function for persist_to_cloud_sql, which then writes the
    first list, and the dry run, which prints the decision and writes
    nothing."""
    if allow_update:
        return list(canonical_rows), []
    from gcp.database import row_exists
    canonical_run_kind = 'replay' if _as_of_override() else 'live'
    exists_key = {'run_kind': 'live'} if canonical_run_kind == 'live' else {}
    rows_to_write = []
    skipped = []
    for row in canonical_rows:
        if row_exists('premarket_analysis',
                      {'analysis_date': row['analysis_date'],
                       'ticker': row['ticker'], **exists_key}):
            skipped.append(row['ticker'])
        else:
            rows_to_write.append(row)
    return rows_to_write, skipped


def persist_to_cloud_sql(brief: dict, allow_update: bool = False,
                         run_kind: str = 'scheduled',
                         triggered_by: Optional[str] = None,
                         late_slot: Optional[LateSlotWrite] = None) -> int:
    """Write premarket analysis rows to Cloud SQL.

    Always INSERTs a row into `premarket_analysis_history` (audit
    trail; append-only). Then, per-ticker:
      - If a row already exists in `premarket_analysis` for
        (analysis_date, ticker) and `allow_update` is False:
        SKIP the current-table write; log a warning. Protects the
        canonical morning row.
      - Otherwise: UPSERT (INSERT, or UPDATE on conflict). Used for
        the first run of the day and for explicit --update overrides.

    With `late_slot` (a LateSlotWrite; BRIEF_RUN_SLOT=late) the function
    is the one scheduled path that replaces a live canonical row, and only
    when all four hold: the date is an NYSE session; every brief ticker's
    premarket snapshot was fetched at or after 09:20:00 America/New_York
    with its prints filtered; the write check is before 09:29:30; the rows
    are unchanged since the run read them. The caller establishes the
    first two (the session gate, the wait and the build check, handed in
    as `late_slot.refusal`); this function re-reads the rows and checks
    the clock. Then ONE upsert writes every brief ticker's row with
    run_kind live and analysis_ts set to the instant of the check (no
    other write moves analysis_ts), followed by the history rows with
    notes LATE_SLOT_APPLIED. All tickers or none: a refusal writes history
    rows only, with LATE_SLOT_NOT_APPLIED: <outcome> <reason>, and returns
    0. What happened is on `late_slot.outcome`. `late_slot` with
    `allow_update` or BRIEF_AS_OF raises ValueError.

    See docs/plans/MORNING_RUN_PROTECTION_PLAN.md for the rationale.
    """
    if late_slot is not None and (allow_update or _as_of_override() is not None):
        # The operator's overwrite and a replay have their own rules; the
        # late slot's guarded overwrite is neither (decision G).
        raise ValueError("late_slot cannot be combined with allow_update or BRIEF_AS_OF")
    try:
        from gcp.database import (
            is_cloud_sql_configured, upsert_dataframe, bulk_insert_dataframe,
            row_exists,
        )
    except ImportError:
        logger.warning("gcp.database not available -- skipping DB persist")
        return 0

    # Under a replay run (FEAT-REPLAY-001) the rows go to schema replay,
    # keyed by the run, and a database that is not configured is an error.
    replay_run = current_run()
    if not is_cloud_sql_configured():
        if replay_run is not None:
            raise ReplayConfigError("a replay run's brief needs the database configured")
        logger.info("Cloud SQL not configured -- skipping DB persist")
        return 0
    history_table = ('replay.premarket_analysis_history' if replay_run is not None
                     else 'premarket_analysis_history')
    canonical_table = 'replay.premarket_analysis' if replay_run is not None else 'premarket_analysis'
    canonical_key = (['replay_run_id', 'analysis_date', 'ticker'] if replay_run is not None
                     else ['analysis_date', 'ticker'])

    def _keyed(frame: pd.DataFrame) -> pd.DataFrame:
        if replay_run is not None:
            frame.insert(0, 'replay_run_id', replay_run)
        return frame

    # Honour the brief's resolved analysis_date (BRIEF_AS_OF) so
    # historical replays write to the correct date row, not today's.
    # Falls back to the exchange's date when the brief carries none
    # (the container's UTC date is already tomorrow in the evening).
    analysis_date = brief.get('analysis_date') or market_today()
    # The rows, built with no query (build_persist_rows). PLAYBOOK_FAILED and
    # STALE_DAILY_DATA tickers still go to premarket_analysis_history (the
    # audit trail records the failure, with notes) and never to the
    # canonical premarket_analysis row.
    built = build_persist_rows(brief)
    rows = built.rows
    playbook_failed, stale_data = built.playbook_failed, built.stale_data

    # When a ticker is stale, populate the `notes` column with a
    # human-readable explanation so a SELECT on history rows can
    # immediately distinguish "the brief ran healthy" from "the
    # brief detected staleness and skipped". Pre-W6 rows have NULL
    # notes; future stale rows will carry the gap-in-sessions
    # descriptor.
    # The text is history_row_note's, through build_history_rows.
    def _insert_history(late_note: Optional[str] = None) -> int:
        """The history rows of this run (append-only). `late_note` is the
        late slot's LATE_SLOT_APPLIED or LATE_SLOT_NOT_APPLIED text, put in
        front of the ticker's own stale or failed note when it has one."""
        history_rows = build_history_rows(brief, built, run_kind, triggered_by, late_note)
        history_df = _keyed(pd.DataFrame(history_rows))
        n_hist = bulk_insert_dataframe(history_df, history_table)
        logger.info("Inserted %d rows into premarket_analysis_history (run_kind=%s)",
                    n_hist, run_kind)
        return n_hist

    if late_slot is not None:
        # The late slot (BRIEF_RUN_SLOT=late): the one scheduled path that
        # replaces a live canonical row. All tickers or none, one statement,
        # canonical first and history second, so a late history row's notes
        # say what happened to the canonical row.
        def _not_applied(outcome: str, reason: str) -> int:
            late_slot.outcome, late_slot.reason = outcome, reason
            logger.warning("late slot not applied: %s %s", outcome, reason)
            if rows:
                _insert_history(f"LATE_SLOT_NOT_APPLIED: {outcome} {reason}")
                late_slot.history_recorded = True
            return 0

        if late_slot.refusal:
            return _not_applied('build_not_usable', late_slot.refusal)

        # Re-read the rows in force: a row another writer changed since this
        # run read them is not this run's to replace. A failed read raises.
        rows_now = _read_rows_in_force(analysis_date, late_slot.tickers)
        late_slot.rows_now = rows_now
        changed = [t for t in late_slot.tickers
                   if _row_identity(late_slot.rows_read.get(t)) != _row_identity(rows_now.get(t))]
        if changed:
            return _not_applied(
                'row_changed', f"changed since this run read them: {', '.join(changed)}")

        # The cutoff, on the exchange's clock, just before the one statement.
        checked = (late_slot.now or _eastern_now)()
        if as_utc_instant(checked) >= late_slot.clock.write_cutoff:
            return _not_applied(
                'past_cutoff',
                f"write check at {as_eastern_time(checked):%H:%M:%S} ET, at or after the "
                f"write cutoff {as_eastern_time(late_slot.clock.write_cutoff):%H:%M:%S} ET")

        written_at = as_utc_instant(checked)
        late_rows = [{**r, 'run_kind': 'live', 'analysis_ts': written_at}
                     for r in rows if r['ticker'] not in (playbook_failed | stale_data)]
        if sorted(r['ticker'] for r in late_rows) != sorted(late_slot.tickers):
            return _not_applied(
                'build_not_usable',
                f"rows built for {sorted(r['ticker'] for r in late_rows)}, "
                f"brief tickers {sorted(late_slot.tickers)}")

        # One statement for every brief ticker: all change or none does. A
        # canonical write that raises propagates and no history row is written.
        n = upsert_dataframe(pd.DataFrame(late_rows), 'premarket_analysis',
                             ['analysis_date', 'ticker'])
        late_slot.outcome, late_slot.reason, late_slot.written_at = 'applied', None, written_at
        logger.info("late slot: UPSERTED %d rows to premarket_analysis at %s ET",
                    n, f"{as_eastern_time(checked):%H:%M:%S}")
        try:
            _insert_history('LATE_SLOT_APPLIED')
            late_slot.history_recorded = True
        except Exception:  # noqa: BLE001 -- reported: history_recorded False, the run exits 1
            logger.exception("late slot: the canonical rows were rewritten but the "
                             "history insert failed")
            late_slot.history_recorded = False
        return n

    if not rows:
        return 0

    # Step 1 — always insert into history (append-only).
    _insert_history()

    # Step 2 — write to current table. Per-ticker conditional UPSERT
    # protects the canonical morning row when allow_update=False.
    # Drop PLAYBOOK_FAILED and STALE_DAILY_DATA tickers before either
    # write path; both kinds of rows have NULL signal data and would
    # corrupt the canonical row by overwriting it with stale or
    # empty values.
    # The canonical rows and their run_kind ('replay' under BRIEF_AS_OF,
    # 'live' otherwise) are build_persist_rows' own.
    canonical_rows = built.canonical
    if playbook_failed:
        logger.warning(
            "Skipped premarket_analysis write for %d PLAYBOOK_FAILED "
            "ticker(s); history rows are still recorded. Failed: %s",
            len(playbook_failed), ', '.join(sorted(playbook_failed)))
    if stale_data:
        logger.warning(
            "Skipped premarket_analysis write for %d STALE_DAILY_DATA "
            "ticker(s); history rows are still recorded with notes. "
            "Stale: %s",
            len(stale_data), ', '.join(sorted(stale_data)))
    if not canonical_rows:
        return 0
    # Which rows this run writes is plan_canonical_writes' decision, shared
    # with the dry run: every row under allow_update (no read), else the
    # rows that do not exist yet (see the default path below).
    rows_to_write, skipped = plan_canonical_writes(canonical_rows, allow_update)
    if allow_update:
        df = _keyed(pd.DataFrame(rows_to_write))
        n = upsert_dataframe(df, canonical_table, canonical_key)
        logger.info("UPSERTED %d rows to %s (allow_update=True)", n, canonical_table)
        return n

    # Default path — INSERT only the rows that don't already exist.
    #
    # "Exists" means a LIVE row when this run is live. A /replay for today
    # with refresh:true writes a `replay` row on the allow_update path; if
    # any row blocked the scheduled brief that follows, the ticker would
    # end the day with a replay row that /api/dashboard, brief_bias,
    # movement_statement and the Discord push all filter out — no usable
    # brief at all. Same deadlock the insight writer had with ON CONFLICT
    # DO NOTHING, in the sibling writer (Codex on #1098 round 4). An
    # existing live row is still protected: only --update / BRIEF_UPDATE
    # overwrite one, and that is the explicit operator path.
    if rows_to_write:
        df = _keyed(pd.DataFrame(rows_to_write))
        n = upsert_dataframe(df, canonical_table, canonical_key)
        logger.info("Inserted %d new rows to premarket_analysis", n)
    else:
        n = 0
    if skipped:
        logger.warning(
            "Skipped premarket_analysis write for %d ticker(s) "
            "(row already exists; pass --update or set BRIEF_UPDATE=true to "
            "overwrite). Skipped: %s",
            len(skipped), ', '.join(skipped))
    return n


def send_to_discord(message: dict, webhook_url: str, timeout: int = 10):
    """Send formatted message to Discord webhook."""
    response = requests.post(webhook_url, json=message, timeout=timeout)
    response.raise_for_status()
    print(f"Discord message sent successfully (status {response.status_code})")


def fetch_premarket_analysis_row(ticker: str, analysis_date) -> Optional[dict]:
    """Pull one premarket_analysis row as a dict (None if missing).

    Returns the row in the same dict shape that the in-memory brief
    uses (with keys like prev_day_high, atr14, ftfc_direction, etc.)
    so it can be fed back into the embed builders for /replay
    cache-hits.
    """
    try:
        from gcp.database import is_cloud_sql_configured, query_to_dataframe
    except ImportError:
        return None
    if not is_cloud_sql_configured():
        return None

    df = query_to_dataframe(
        "SELECT * FROM premarket_analysis "
        "WHERE analysis_date = :d AND ticker = :t LIMIT 1",
        {'d': str(analysis_date), 't': ticker.upper()},
    )
    if df.empty:
        return None
    row = df.iloc[0].to_dict()
    # ftfc_labels stored as JSONB → comes back as dict already; coerce to dict
    # to be safe (some drivers return str).
    if isinstance(row.get('ftfc_labels'), str):
        try:
            row['ftfc_labels'] = json.loads(row['ftfc_labels'])
        except (json.JSONDecodeError, TypeError):
            row['ftfc_labels'] = {}
    if isinstance(row.get('tf_continuity_frames'), str):
        try:
            row['tf_continuity_frames'] = json.loads(row['tf_continuity_frames'])
        except (json.JSONDecodeError, TypeError):
            # Unreadable frames: the Strat box shows FTFC unavailable.
            logger.warning("tf_continuity_frames for %s on %s is not JSON", ticker, analysis_date)
            row['tf_continuity'] = 'unavailable'
            row['tf_continuity_frames'] = None
    return row


def render_existing_brief_to_discord(
    ticker: str, analysis_date, webhook_url: Optional[str] = None,
) -> bool:
    """Pull the existing premarket_analysis row and post a Discord
    embed for it. Used by /replay's cache-hit path to re-deliver the
    canonical morning brief without re-running compute.

    Returns True on success. Returns False (and logs) if the row is
    missing or the webhook call fails.
    """
    webhook_url = webhook_url or os.environ.get('DISCORD_WEBHOOK_URL')
    if not webhook_url:
        logger.warning("render_existing_brief: no DISCORD_WEBHOOK_URL set")
        return False

    row = fetch_premarket_analysis_row(ticker, analysis_date)
    if row is None:
        logger.warning("render_existing_brief: no row for %s on %s",
                       ticker, analysis_date)
        return False

    # Reconstruct a minimal brief dict so the existing embed builders
    # can render it. We render ONLY the ticker-fields embed (the
    # focused /replay output) — events/earnings are separate concerns
    # and would require re-fetching for the historical date.
    brief = {
        'analysis_date': analysis_date,
        'tickers': {row['ticker']: row},
        'events': {},
        'earnings': {'mode': 'daily', 'earnings': []},
    }
    fields = _build_ticker_fields(brief)
    embed = {
        'title': f'Replay: {ticker.upper()} on {analysis_date}',
        'description': f"Cached premarket analysis from "
                       f"{row.get('analysis_ts', 'unknown time')}.",
        'fields': fields,
        'color': 0x95a5a6,  # gray — distinguishes from a live brief
    }

    # Drop fields if over the per-embed char budget
    while fields and len(json.dumps(embed)) > MAX_EMBED_CHARS:
        fields.pop()
        embed['fields'] = fields

    try:
        send_to_discord({'embeds': [embed]}, webhook_url)
        return True
    except Exception as exc:
        logger.warning("render_existing_brief: webhook post failed: %s", exc)
        return False


def _log_late_slot(outcome: str, session_date: date, *, tickers=(),
                   wait: Optional[LateSlotWait] = None, applied: bool = False) -> None:
    """The one record a late run leaves (REQ-OBS-001): its outcome, the
    session, the tickers, the polls, the seconds waited and each ticker's
    stamp on the exchange's clock."""
    if wait is None:
        polls, waited_s, stamps = 0, 0, '-'
    else:
        polls, waited_s = wait.polls, int(wait.waited_s)
        stamps = ','.join(
            f"{t}={'none' if wait.stamps.get(t) is None else _note_time(wait.stamps[t], '%H:%M:%S')}"
            for t in tickers) or '-'
    logger.info("late_slot outcome=%s session=%s tickers=%s polls=%d waited_s=%d stamps=%s applied=%s",
                outcome, session_date, ','.join(tickers) or '-', polls, waited_s, stamps, applied)


def _post_late_note(payload: dict, webhook_url: str, timeout: int) -> bool:
    """Post the late slot's one message to the main webhook. With posting
    turned off (an empty webhook) the payload is printed instead. A post
    that raises is logged and reported as False: the caller exits nonzero,
    because a late run that could not tell the owner must not look like a
    morning with no late run (decision E)."""
    if not webhook_url:
        print("\nDISCORD_WEBHOOK_URL not set -- printing the late slot note only")
        print(json.dumps(payload, indent=2))
        return True
    try:
        send_to_discord(payload, webhook_url, timeout=timeout)
        return True
    except Exception:  # noqa: BLE001 -- reported: False makes the run exit 1
        logger.exception("late slot: the Discord post failed")
        return False


def _run_late_slot(*, cfg, data_dir: str, run_kind: str, triggered_by: str,
                   webhook_url: str) -> int:
    """The late slot (BRIEF_RUN_SLOT=late): wait for the 09:20 premarket
    refresh, rebuild the day's levels from that snapshot, replace the
    session's canonical rows in one guarded statement before the write
    cutoff, and post one short note. Returns the process exit code: 0 when
    the rows were rewritten and the owner was told (or posting is turned
    off) and the history row recorded, on a day that is not a session, and
    when the rows are already built on this snapshot; 1 otherwise. The
    earnings webhook is never used.

    Nothing is swallowed. Unreadable level parameters exit 1 as they do in
    the early run; any other exception is re-raised. Either way the run
    first tries, once, to post "Late brief run failed (<type>)", and a
    failure of that post never masks the error."""
    timeout = cfg.monitor.discord_timeout
    try:
        return _late_slot_flow(cfg=cfg, data_dir=data_dir, run_kind=run_kind,
                               triggered_by=triggered_by, webhook_url=webhook_url,
                               timeout=timeout)
    except LevelParamsUnavailable as exc:
        # INTERNAL failure (CLAUDE.md 3.7): no row is written for any ticker.
        logger.error("late premarket brief aborted: %s (%s)", exc.reason, exc)
        _post_late_note(format_late_run_failed_note(exc), webhook_url, timeout)
        return 1
    except Exception as exc:
        _post_late_note(format_late_run_failed_note(exc), webhook_url, timeout)
        raise


def _late_slot_flow(*, cfg, data_dir: str, run_kind: str, triggered_by: str,
                    webhook_url: str, timeout: int) -> int:
    """The body of the late slot; _run_late_slot owns what a failure does."""
    # 1. Session. A holiday or a weekend: one record, nothing read or written.
    session_date = market_today()
    if not is_session(session_date):
        _log_late_slot('not_session', session_date)
        return 0

    # 2. The brief's own tickers, and the slot's three instants.
    tickers = _resolve_brief_tickers(cfg.market.tickers)
    if not tickers:
        # "Every ticker passes" is true of nothing: never applied over zero rows.
        raise RuntimeError('late slot has no brief tickers')
    clock = _late_slot_clock(session_date)

    def _not_applied(outcome: str, reason: str, rows: Optional[dict] = None,
                     wait: Optional[LateSlotWait] = None) -> int:
        """A late run that did not rewrite the rows: the one "not applied"
        line (with when each row in force was built, and on which
        snapshot), the record, exit 1. The rows are read here when the run
        has not read them yet; a failed read raises."""
        if rows is None:
            rows = _read_rows_in_force(session_date, tickers)
        _post_late_note(
            format_late_not_applied_note(session_date, outcome, reason, rows, tickers),
            webhook_url, timeout)
        _log_late_slot(outcome, session_date, tickers=tickers, wait=wait)
        return 1

    # The slot's window, at the first check: a run started before the slot
    # opens, or at or after the write cutoff, neither waits nor builds.
    started = _eastern_now()
    if as_utc_instant(started) < clock.start:
        return _not_applied(
            'before_slot',
            f"started {as_eastern_time(started):%H:%M:%S} ET, before the slot opens at "
            f"{as_eastern_time(clock.start):%H:%M:%S} ET")
    if as_utc_instant(started) >= clock.write_cutoff:
        return _not_applied(
            'past_cutoff',
            f"started {as_eastern_time(started):%H:%M:%S} ET, at or after the write cutoff "
            f"{as_eastern_time(clock.write_cutoff):%H:%M:%S} ET")

    # 3. Wait for the refresh. Not ready: no build (no model call, no
    # strat_levels write), so the early levels stand. The run never
    # rebuilds from the early snapshot and calls the result late.
    wait = _wait_for_late_snapshot(session_date, tickers, clock)
    if not wait.ready:
        named = ', '.join(f"{t} ({wait.reasons[t]})" for t in tickers if t in wait.reasons)
        return _not_applied(
            'snapshot_not_ready',
            f"no usable snapshot by {as_eastern_time(clock.wait_deadline):%H:%M:%S} ET "
            f"for {named}", wait=wait)

    # 4. The rows in force (a failed read raises). Rows already built on
    # this snapshot: a duplicate trigger or a rerun after a success.
    rows = _read_rows_in_force(session_date, tickers)
    if _rows_current(rows, wait.stamps, tickers):
        _log_late_slot('already_current', session_date, tickers=tickers, wait=wait)
        return 0

    # 5. Build, exactly as the early run builds.
    brief = generate_premarket_brief(cfg=cfg, data_dir=data_dir)
    print(json.dumps(brief, indent=2, default=str))

    # 6 and 7. Check the build, then the one guarded write.
    late = LateSlotWrite(clock, tickers, rows,
                         refusal=_late_build_refusal(brief, tickers, clock))
    n = persist_to_cloud_sql(brief, allow_update=False, run_kind=run_kind,
                             triggered_by=triggered_by, late_slot=late)
    if late.outcome is None:
        # persist_to_cloud_sql returned before the late branch (no database
        # module, Cloud SQL not configured): neither a refusal nor a success.
        raise RuntimeError('late slot write returned no outcome')
    print(f"Late slot: {late.outcome}; {n} rows written to premarket_analysis")

    # 8 and 9. The note and the record.
    if late.outcome == 'applied':
        posted = _post_late_note(
            format_levels_updated_note(session_date, rows, brief, late), webhook_url, timeout)
        _log_late_slot('applied', session_date, tickers=tickers, wait=wait, applied=True)
        return 0 if posted and late.history_recorded else 1
    return _not_applied(late.outcome, late.reason, rows=late.rows_now or rows, wait=wait)


def _env_true(name: str) -> bool:
    """An on/off environment variable as an operator types it: on only for
    `true`, in any letter case and with spaces around it."""
    return os.environ.get(name, '').strip().lower() == 'true'


def _resolve_no_persist(args) -> bool:
    """The dry run: --no-persist, or BRIEF_NO_PERSIST=true."""
    return bool(getattr(args, 'no_persist', False)) or _env_true('BRIEF_NO_PERSIST')


def _print_dry_run(brief: dict, *, allow_update: bool = False,
                   run_kind: str = 'scheduled',
                   triggered_by: Optional[str] = None) -> None:
    """What a dry run would have written and posted, on stdout. Nothing is
    written and nothing is posted.

    Between the `--- rows (no-persist) ---` markers: every canonical row
    build_persist_rows gives, each with its run_kind, as JSON. A row there is
    a row BUILT. Whether a run that writes would write it is on the lines
    after the end marker, one for each canonical row, as a prefix line (the
    rows carry no added field, so they stay exactly what would be upserted):

        no-persist: canonical SPY: WRITE
        no-persist: canonical QQQ: SKIP (row already exists)

    The decision is plan_canonical_writes', the function
    persist_to_cloud_sql writes by: with `allow_update` (BRIEF_AS_OF implies
    it) every row is WRITE and no row is read; without it, one row_exists
    SELECT a row decides. When Cloud SQL is not configured a run that writes
    skips the whole persist, and one line says so in place of the decisions.

    Between the `--- history rows (no-persist) ---` markers: the history
    rows build_history_rows gives, as JSON, each with the run_kind,
    triggered_by and notes a run that writes would insert (the notes say why
    a STALE_DAILY_DATA or PLAYBOOK_FAILED ticker has no canonical row).

    Then every Discord payload."""
    from gcp.database import is_cloud_sql_configured
    built = build_persist_rows(brief)
    print("\n--- rows (no-persist) ---")
    print(json.dumps(built.canonical, indent=2, default=str))
    print("--- end rows (no-persist) ---")
    if not is_cloud_sql_configured():
        print("no-persist: Cloud SQL is not configured: a run that writes "
              "would skip the DB persist and write no row")
    else:
        to_write, skipped = plan_canonical_writes(built.canonical, allow_update)
        for row in built.canonical:
            decision = ('SKIP (row already exists)' if row['ticker'] in skipped
                        else 'WRITE')
            print(f"no-persist: canonical {row['ticker']}: {decision}")
        print(f"no-persist: a run that writes would write {len(to_write)} canonical "
              f"row(s) and skip {len(skipped)} (allow_update={allow_update})")
    print("\n--- history rows (no-persist) ---")
    print(json.dumps(build_history_rows(brief, built, run_kind, triggered_by),
                     indent=2, default=str))
    print("--- end history rows (no-persist) ---")
    history_only = sorted(built.playbook_failed | built.stale_data)
    print(f"no-persist: {len(built.canonical)} canonical row(s) and {len(built.rows)} "
          f"history row(s) built, none written"
          + (f"; history only: {', '.join(history_only)}" if history_only else ""))
    routed = format_discord_messages_routed(brief)
    print("\nno-persist: nothing posted -- printing payloads only")
    for i, (kind, message) in enumerate(routed, start=1):
        print(f"\n--- payload {i}/{len(routed)} (channel={kind}) ---")
        print(json.dumps(message, indent=2))


def main(argv: Optional[list[str]] = None):
    # Cloud Run Jobs pass overrides via env vars, not CLI flags. Translate
    # the env-var equivalent of --post-existing into argv when the caller
    # didn't pass argv explicitly. This lets /replay dispatch the
    # cache-hit job by setting BRIEF_POST_EXISTING_{TICKER,DATE}.
    if argv is None:
        env_t = os.environ.get('BRIEF_POST_EXISTING_TICKER')
        env_d = os.environ.get('BRIEF_POST_EXISTING_DATE')
        if env_t and env_d:
            argv = ['--post-existing', env_t, env_d]

    parser = argparse.ArgumentParser(
        description='Run the pre-market brief and persist + post to Discord.')
    parser.add_argument(
        '--update', action='store_true',
        help="Allow overwriting today's canonical premarket_analysis "
             "row. Without this, re-runs only append to "
             "premarket_analysis_history; the current row is "
             "protected. Equivalent to BRIEF_UPDATE=true env var. "
             "Implied when BRIEF_AS_OF is set (replay).",
    )
    parser.add_argument(
        '--post-existing', nargs=2, metavar=('TICKER', 'DATE'),
        help="Skip compute. Pull the existing premarket_analysis row "
             "for (TICKER, DATE) and post it to Discord. Used by "
             "/replay's cache-hit path. DATE format: YYYY-MM-DD. "
             "Equivalent env vars: BRIEF_POST_EXISTING_TICKER, "
             "BRIEF_POST_EXISTING_DATE.",
    )
    parser.add_argument(
        '--no-discord', action='store_true',
        help="Skip the Discord webhook POST at the end of the run. "
             "Brief still persists to premarket_analysis + "
             "premarket_analysis_history. Used by backfills and "
             "historical replays to avoid spamming the Discord channel "
             "with re-posted content. Equivalent env var: "
             "BRIEF_POST_TO_DISCORD=false. Default: post to Discord (live "
             "behavior unchanged). Implied when BRIEF_AS_OF is set "
             "(replay) — historical replays would post stale content "
             "to a real-time Discord channel.",
    )
    parser.add_argument(
        '--no-persist', action='store_true',
        help="Dry run: build the whole brief and write nothing. No "
             "premarket_analysis or premarket_analysis_history row, no "
             "strat_levels upsert, no null-close cleanup, no Discord post "
             "(BRIEF_POST_TO_DISCORD=true does not override it). Prints the "
             "brief, the rows that would have been written and the "
             "payloads. Refused with --update, BRIEF_UPDATE=true, "
             "--post-existing and BRIEF_RUN_SLOT=late. Equivalent env var: "
             "BRIEF_NO_PERSIST=true.",
    )
    args = parser.parse_args(argv)

    # A replay run (FEAT-REPLAY-001 Design 5): its refusals, before any
    # read. A replay needs the session it replays; it never posts a stored
    # row and never recomputes the premarket from the live bars.
    try:
        replay_run = current_run()
    except ReplayConfigError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(2)
    if replay_run is not None:
        refused = None
        if _as_of_override() is None:
            refused = "no BRIEF_AS_OF (a replay run needs the session it replays)"
        elif args.post_existing:
            refused = "--post-existing"
        elif _env_true('BRIEF_PREMARKET_FROM_BARS'):
            refused = "BRIEF_PREMARKET_FROM_BARS=true"
        if refused:
            print(f"ERROR: REPLAY_RUN_ID={replay_run} cannot be combined with {refused}",
                  file=sys.stderr)
            sys.exit(2)

    # The dry run's refusals, before the configuration is loaded and before
    # any query: a run that asked both to write nothing and to overwrite, to
    # post a stored row, or to take the late slot's guarded overwrite would
    # have neither's rules.
    no_persist = _resolve_no_persist(args)
    if no_persist:
        refused = None
        if args.update or os.environ.get('BRIEF_UPDATE') == 'true':
            refused = "--update or BRIEF_UPDATE=true"
        elif args.post_existing:
            refused = "--post-existing"
        else:
            try:
                if _resolve_run_slot() == 'late':
                    refused = "BRIEF_RUN_SLOT=late"
            except ValueError as exc:
                print(f"ERROR: {exc}", file=sys.stderr)
                sys.exit(2)
        if refused:
            print(f"ERROR: --no-persist (BRIEF_NO_PERSIST=true) cannot be combined "
                  f"with {refused}", file=sys.stderr)
            sys.exit(2)

    # BRIEF_PREMARKET_FROM_BARS replaces the stored premarket values in
    # memory, so it is a dry run's option only: refused before any query.
    premarket_from_bars = _env_true('BRIEF_PREMARKET_FROM_BARS')
    if premarket_from_bars and not no_persist:
        print("ERROR: BRIEF_PREMARKET_FROM_BARS=true needs --no-persist "
              "(or BRIEF_NO_PERSIST=true)", file=sys.stderr)
        sys.exit(2)

    if args.post_existing:
        ticker, date_str = args.post_existing
        try:
            analysis_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        except ValueError:
            print(f"ERROR: --post-existing DATE must be YYYY-MM-DD; "
                  f"got {date_str!r}", file=sys.stderr)
            sys.exit(2)
        ok = render_existing_brief_to_discord(ticker, analysis_date)
        sys.exit(0 if ok else 1)

    # The run slot, before any read (FEAT-PLAYBOOK-001, the late slot).
    try:
        run_slot = _resolve_run_slot()
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(2)
    if run_slot == 'late':
        # The operator's overwrite and the late slot's overwrite have
        # different rules; a run that claimed both would have neither's.
        if args.update or os.environ.get('BRIEF_UPDATE') == 'true':
            print("ERROR: BRIEF_RUN_SLOT=late cannot be combined with --update "
                  "or BRIEF_UPDATE=true", file=sys.stderr)
            sys.exit(2)
        if replay_run is not None:
            logger.info("BRIEF_RUN_SLOT=late under replay run %s: the session premarket is "
                        "the run's refresh_0920 read; the late slot's flow does not run",
                        replay_run)
        elif _as_of_override() is not None:
            logger.info("BRIEF_RUN_SLOT=late has no effect on a BRIEF_AS_OF replay")

    # The run's tickers (#2266), read before anything else the brief reads.
    replay_tickers = None
    if replay_run is not None:
        try:
            replay_tickers = _replay_brief_tickers(replay_run)
        except ReplayConfigError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            sys.exit(2)

    allow_update, run_kind = _resolve_run_kind_and_update(args.update)
    triggered_by = (
        f'replay:{replay_run}' if replay_run is not None
        else os.environ.get('BRIEF_TRIGGERED_BY')
        or ('cli' if sys.stdin.isatty() else 'cloud-run-job')
    )

    # Resolve whether this run posts to Discord.
    #
    # BRIEF_POST_TO_DISCORD is a 3-state override env var:
    #   - `true`  → FORCE posting on; wins over everything, including
    #               the BRIEF_AS_OF replay auto-suppress. This is the
    #               "show me a historical date's brief in Discord even
    #               though it's a replay" case (used by /replay).
    #   - `false` → FORCE posting off.
    #   - unset   → no override; fall through to the rules below.
    #
    # When unset, posting is suppressed if ANY of these hold:
    #   - `--no-discord` CLI flag
    #   - `BRIEF_AS_OF` is set (historical replay — default safety, so
    #     a backtest doesn't post stale content to a live channel)
    # Otherwise (a normal live run) the brief posts.
    #
    # The persistence path (persist_to_cloud_sql) is unaffected by any
    # of this — premarket_analysis + premarket_analysis_history rows
    # are always written regardless of the Discord policy.
    post_to_discord_env = os.environ.get('BRIEF_POST_TO_DISCORD', '').lower()
    if no_persist or replay_run is not None:
        # A dry run and a replay run post nothing, force-on included.
        no_discord = True
    elif post_to_discord_env == 'true':
        no_discord = False  # explicit force-on; wins over AS_OF auto-suppress
    else:
        no_discord = (
            args.no_discord
            or post_to_discord_env == 'false'
            or _as_of_override() is not None
        )
    webhook_url = '' if no_discord else os.environ.get('DISCORD_WEBHOOK_URL')
    # Earnings-specific channel. The Earnings embed routes here so
    # company earnings don't drown out analytics in the main feed.
    # Falls back to the main webhook when not configured, so existing
    # deployments behave identically.
    earnings_webhook_url = (
        '' if no_discord
        else (os.environ.get('DISCORD_WEBHOOK_EARNINGS_URL') or webhook_url)
    )

    cfg = load_config()
    data_dir = os.environ.get('DATA_DIR', cfg.market.data_dir)

    if run_slot == 'late' and _as_of_override() is None:
        # The late slot owns its exit code, 0 included. --no-discord and
        # BRIEF_POST_TO_DISCORD=false reach it as an empty webhook_url.
        sys.exit(_run_late_slot(cfg=cfg, data_dir=data_dir, run_kind=run_kind,
                                triggered_by=triggered_by, webhook_url=webhook_url))

    if no_persist:
        print(f"Generating pre-market brief... (no-persist: nothing is written "
              f"or posted, allow_update={allow_update}, run_kind={run_kind}, "
              f"triggered_by={triggered_by})")
    else:
        print(f"Generating pre-market brief... (allow_update={allow_update}, "
              f"run_kind={run_kind}, triggered_by={triggered_by})")
    try:
        if no_persist:
            brief = generate_premarket_brief(cfg=cfg, data_dir=data_dir, no_persist=True,
                                             premarket_from_bars=premarket_from_bars,
                                             tickers=replay_tickers)
        else:
            brief = generate_premarket_brief(cfg=cfg, data_dir=data_dir, tickers=replay_tickers)
    except LevelParamsUnavailable as exc:
        # INTERNAL failure (CLAUDE.md 3.7): no premarket_analysis row is
        # written for any ticker; the job goes red.
        logger.error("premarket brief aborted: %s (%s)", exc.reason, exc)
        sys.exit(1)
    except (ReplayRowMissing, ReplayWriteRefused) as exc:
        # A replay run's missing row or refused write: no row is written for
        # any ticker and the run exits 1 (FEAT-REPLAY-001).
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(1)
    print(json.dumps(brief, indent=2, default=str))

    if no_persist:
        # The dry run: persist_to_cloud_sql is not called and nothing is
        # posted. The rows and the payloads are printed instead.
        _print_dry_run(brief, allow_update=allow_update, run_kind=run_kind,
                       triggered_by=triggered_by)
        return

    # Persist to Cloud SQL — always writes history; current-table
    # write is conditional on allow_update + per-ticker existence.
    try:
        n = persist_to_cloud_sql(
            brief, allow_update=allow_update,
            run_kind=run_kind, triggered_by=triggered_by,
        )
    except (ReplayWriteRefused, ReplayConfigError) as exc:
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(1)
    print(f"Persisted {n} rows to premarket_analysis "
          f"(history rows always written)")

    routed = format_discord_messages_routed(brief)
    if webhook_url:
        for i, (kind, message) in enumerate(routed, start=1):
            target = earnings_webhook_url if kind == 'earnings' else webhook_url
            try:
                send_to_discord(message, target,
                                timeout=cfg.monitor.discord_timeout)
                logger.info("sent message %d/%d to %s channel (%d embeds)",
                            i, len(routed), kind,
                            len(message.get('embeds', [])))
            except Exception:
                logger.exception("Discord post failed for message %d/%d (%s)",
                                 i, len(routed), kind)
    else:
        print("\nDISCORD_WEBHOOK_URL not set -- printing payloads only")
        for i, (kind, message) in enumerate(routed, start=1):
            print(f"\n--- payload {i}/{len(routed)} (channel={kind}) ---")
            print(json.dumps(message, indent=2))


if __name__ == '__main__':
    main()
