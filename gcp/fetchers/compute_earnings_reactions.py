#!/usr/bin/env python3
"""
Cloud Run Job: Populate earnings_reactions from earnings_history ⨝ market_data_daily.

For each (ticker, fiscal_date_ending) in earnings_history, compute the
timing-aware post-earnings reaction profile:

  - reaction_basis: 'BMO' (pre-market) or 'AMC' (post-market) from
    earnings_history.report_time. Falls back to earnings_calendar's
    earnings_time for the exact event; unknown timing refuses persistence.
  - reaction_gap_pct: D-open vs D-1-close (BMO) OR D+1-open vs D-close (AMC)
  - reaction_anchor_price: D close (BMO) or D+1 open (AMC)
  - sustain_{3,5,10}d_pct: anchored at reaction_anchor_price
  - direction_consistent_5d: sign(reaction_gap) == sign(sustain_5d)
  - is_reversal_5d: sign flip + |sustain_5d| >= 0.5 * |reaction_gap|
  - pre_earnings_drift_10d_pct: D-1 close vs D-10 close

Upserts to earnings_reactions on (ticker, fiscal_date_ending).

Usage:
    python -m gcp.fetchers.compute_earnings_reactions
    python -m gcp.fetchers.compute_earnings_reactions --tickers AVGO,LLY
    python -m gcp.fetchers.compute_earnings_reactions --dry-run
"""

import argparse
import logging
import math
import os
import sys
import time
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from typing import Optional

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from lib.config import AlphaVantageConfig
from lib.earnings_reactions import EARNINGS_NOT_RETIRED_SQL, Splits, SplitsUnavailable
from lib.eastern_time import market_today
from gcp.database import upsert_dataframe, query_to_dataframe, is_cloud_sql_configured
from gcp.fetchers.fetch_market_data import AV_BASE_URL, av_listed_symbol
from lib.logging_config import setup_logging
from lib.api_client import request_failure_reason

setup_logging()
log = logging.getLogger(__name__)

REACTIONS_TABLE = 'earnings_reactions'


# ────────────────────────────────────────────────────────────
# Pure-compute layer (testable without DB)
# ────────────────────────────────────────────────────────────

def normalize_timing(
    report_time: Optional[str],
    earnings_time: Optional[str],
    yahoo_report_time: Optional[str] = None,
) -> Optional[str]:
    """Resolve reaction_basis from up to three event-matched timing sources.

    Precedence (verified by user 2026-05-01):
      1. yahoo_report_time (earnings_history.yahoo_report_time) — preferred,
         derived from Yahoo's wire-feed earnings event timestamps. Yahoo
         is more reliable than AV (AV had NVDA 2026-02-25 as pre-market
         but Yahoo correctly identifies it as post-market).
      2. report_time (earnings_history.report_time from AV) — fallback.
      3. earnings_time (earnings_calendar.earnings_time, majority vote
         across data_sources) — last fallback for upcoming reports.
      4. None — when nothing is known; callers must refuse this event.
    """
    for v in (yahoo_report_time, report_time, earnings_time):
        if v is None:
            continue
        s = str(v).lower().strip()
        if s in ('pre-market', 'premarket', 'before market', 'bmo'):
            return 'BMO'
        if s in ('post-market', 'postmarket', 'after market', 'amc'):
            return 'AMC'
    return None  # Unknown timing is not an after-market observation.


def _timing_event_key(ticker, reported_date):
    """Normalize SQL DATE / ISO date identities without inventing a clock."""
    try:
        return str(ticker).upper(), date.fromisoformat(str(reported_date))
    except (TypeError, ValueError):
        return None


def compute_reaction(
    eps_row: dict,
    daily: pd.DataFrame,
    reaction_basis: str,
) -> Optional[dict]:
    """Pure compute. Returns one earnings_reactions row or None.

    Returns None when:
      - daily window is empty
      - D, D-1, or D+1 cannot be located (insufficient surrounding bars)

    Multi-horizon sustains (3d, 5d, 10d) are nullable — if the daily
    window doesn't reach that far (e.g. for very recent reports), the
    column is left NULL but the row is still returned.

    Required keys in eps_row: ticker, fiscal_date_ending, reported_date,
    reported_eps, estimated_eps, surprise_pct
    """
    if reaction_basis not in ('BMO', 'AMC'):
        return None
    reported = eps_row['reported_date']
    if daily.empty:
        return None

    # Locate D = first trading bar at-or-after reported_date.
    on_or_after = daily[daily['date'] >= reported]
    if on_or_after.empty:
        return None
    d_idx = on_or_after.index[0]

    # Need D-1 (for pre_gap and BMO drift anchor) and D+1 (for AMC reaction)
    if d_idx == 0 or d_idx + 1 >= len(daily):
        return None

    def safe(idx):
        """Bounds-checked ``daily.iloc[idx]`` — returns None on out-of-range.

        Lets the surrounding window math (D-10..D+10) silently skip bars
        that don't exist (fresh IPOs, current-quarter reports without a
        forward window) without raising IndexError. Callers branch on
        the None sentinel and emit explicit NULLs to the DB column.
        """
        return daily.iloc[idx] if 0 <= idx < len(daily) else None

    d_minus_10 = safe(d_idx - 10)
    d_minus_5  = safe(d_idx - 5)
    d_minus_3  = safe(d_idx - 3)
    d_minus_2  = safe(d_idx - 2)
    d_minus_1  = safe(d_idx - 1)
    d = safe(d_idx)
    d_plus_1 = safe(d_idx + 1)
    if any(x is None for x in (d_minus_1, d, d_plus_1)):
        return None

    # Pre-earnings drift (only when D-10 is in window)
    pre_drift_10d = None
    d_minus_10_close = None
    if d_minus_10 is not None:
        d_minus_10_close = float(d_minus_10['close'])
        pre_drift_10d = (
            (float(d_minus_1['close']) - d_minus_10_close)
            / d_minus_10_close * 100
        )

    # Finer-grained pre-earnings drift (added 2026-05-14). Each horizon
    # is computed independently — a freshly-IPO'd ticker may have D-3 but
    # not D-5, etc. Nulls are explicit; downstream consumers handle them.
    d_minus_5_close = float(d_minus_5['close']) if d_minus_5 is not None else None
    d_minus_3_close = float(d_minus_3['close']) if d_minus_3 is not None else None
    d_minus_2_close = float(d_minus_2['close']) if d_minus_2 is not None else None
    drift_5d_pct = (
        (float(d_minus_1['close']) - d_minus_5_close) / d_minus_5_close * 100
        if d_minus_5_close else None
    )
    drift_3d_pct = (
        (float(d_minus_1['close']) - d_minus_3_close) / d_minus_3_close * 100
        if d_minus_3_close else None
    )
    # Behavioral flag: consistent run-up/down across both horizons + non-trivial magnitude.
    pre_drift_consistent_5d = None
    if drift_5d_pct is not None and drift_3d_pct is not None:
        pre_drift_consistent_5d = bool(
            ((drift_5d_pct > 0 and drift_3d_pct > 0)
             or (drift_5d_pct < 0 and drift_3d_pct < 0))
            and abs(drift_5d_pct) >= 1.0
        )
    # pre_drift_reverses_into_gap is post-event (sign of drift_5d vs
    # reaction_gap). Computed below after reaction_gap is known.

    # Intraday range over each pre-earnings window. Symmetric with post-
    # earnings max_high_3d_pct / min_low_3d_pct etc. Anchor is the D-N close
    # (start of window). Captures "ran and gave back" patterns that pure
    # close-to-close drift misses — e.g. HIMS 2026-05-11 closed up only
    # 3.67% over the prior week but its intraday high in that window was
    # ~10% above D-5 close.
    def pre_window_high_low(window_days: int, anchor_close):
        """Return (max_high_pct, min_low_pct) over the pre-earnings window.

        Walks bars D-N..D-1 inclusive (the same window the matching
        ``drift_Nd_pct`` close-to-close metric uses) and returns the
        intraday high and low expressed as % vs ``anchor_close`` (the
        D-N close that anchors the drift calculation).

        Returns (None, None) when the anchor is missing or invalid, or
        when no bars in the window exist — the caller emits NULL.
        Surfaces "ran and gave back" patterns that pure close-to-close
        drift misses (see the in-line HIMS 2026-05-11 example).
        """
        if anchor_close is None or anchor_close <= 0:
            return (None, None)
        bars = []
        for off in range(window_days, 0, -1):   # D-N .. D-1 inclusive
            bar = safe(d_idx - off)
            if bar is not None:
                bars.append(bar)
        if not bars:
            return (None, None)
        max_high = max(float(b['high']) for b in bars)
        min_low  = min(float(b['low'])  for b in bars)
        return (
            (max_high - anchor_close) / anchor_close * 100,
            (min_low  - anchor_close) / anchor_close * 100,
        )

    max_high_pre_3d_pct,  min_low_pre_3d_pct  = pre_window_high_low(3,  d_minus_3_close)
    max_high_pre_5d_pct,  min_low_pre_5d_pct  = pre_window_high_low(5,  d_minus_5_close)
    max_high_pre_10d_pct, min_low_pre_10d_pct = pre_window_high_low(10, d_minus_10_close)

    # Raw gap math (always computed; raw inputs to reaction_gap)
    pre_report_gap = (
        (float(d['open']) - float(d_minus_1['close']))
        / float(d_minus_1['close']) * 100
    )
    post_gap = (
        (float(d_plus_1['open']) - float(d['close']))
        / float(d['close']) * 100
    )

    # Timing-aware reaction. Sustain horizons (D+3, D+5, D+10) are
    # always measured from D regardless of timing — only the anchor
    # price differs (D close for BMO, D+1 open for AMC).
    if reaction_basis == 'BMO':
        reaction_gap = pre_report_gap
        anchor_price = float(d['close'])
        max_run = (
            (float(d['high']) - float(d['open'])) / float(d['open']) * 100
        )
        max_drawdown = (
            (float(d['low']) - float(d['open'])) / float(d['open']) * 100
        )
    else:  # AMC
        reaction_gap = post_gap
        anchor_price = float(d_plus_1['open'])
        max_run = (
            (float(d_plus_1['high']) - float(d_plus_1['open']))
            / float(d_plus_1['open']) * 100
        )
        max_drawdown = (
            (float(d_plus_1['low']) - float(d_plus_1['open']))
            / float(d_plus_1['open']) * 100
        )

    # Anomaly threshold: sustain values larger than this are almost
    # always stock-split artifacts in the unadjusted price series
    # (e.g. WMT 3-for-1 split between D+1 and D+5 in 2024 produced
    # sustain_5d=-66% on a +5% reaction). Real earnings sustains rarely
    # exceed 30%; 50% is a conservative cutoff that nulls split rows
    # without dropping legitimate large moves.
    SUSTAIN_ANOMALY_PCT = 50.0

    def sustain_at(n_days):
        """Return (close_at_D+N, sustain_pct) for the reaction window.

        ``sustain_pct`` = (close_at_D+N − anchor_price) / anchor_price × 100,
        where ``anchor_price`` = D close (BMO) or D+1 open (AMC) — set
        by the surrounding scope.

        Returns (None, None) when D+N is past the loaded daily range.
        Returns (close, None) when the magnitude exceeds
        ``SUSTAIN_ANOMALY_PCT`` (almost certainly a stock-split artifact
        in unadjusted prices — see the WMT 2024 example above); keeping
        the close value preserves audit info while nulling the percent
        so downstream aggregates skip this quarter for this horizon.
        """
        # n trading days after D (so D+5 = d_idx + 5 in the bars index)
        idx = d_idx + n_days
        bar = safe(idx)
        if bar is None:
            return None, None
        close = float(bar['close'])
        pct = (close - anchor_price) / anchor_price * 100
        if abs(pct) > SUSTAIN_ANOMALY_PCT:
            return close, None
        return close, pct

    d_plus_3_close, sustain_3d = sustain_at(3)
    d_plus_5_close, sustain_5d = sustain_at(5)
    d_plus_10_close, sustain_10d = sustain_at(10)

    # Best-exit / worst-drawdown over the swing window (added 2026-05-04).
    # The "sustain" columns above use the close on day N — a swing trader
    # holding the position can exit at any point in the window. These give
    # the actual high/low touched, expressed as % vs reaction_anchor_price
    # (the reaction-day close for BMO, D+1 open for AMC). This converts
    # "did the position make money on day N close?" into "did the position
    # have a profitable exit point during days 1..N?" Cheap — pure agg
    # over the same daily window already loaded for sustain math.
    #
    # Window: [reaction_idx, d_idx + n_days] inclusive — matches the
    # existing sustain_N_pct convention where sustain_5d uses bar at
    # d_idx + 5. For AMC the reaction starts at D+1, so the window
    # spans D+1..D+N (N bars). For BMO the reaction is on D itself,
    # so the window spans D..D+N (N+1 bars). The reaction-day bar
    # itself is included so an intraday gap-and-fade isn't missed.
    reaction_idx = d_idx if reaction_basis == 'BMO' else d_idx + 1

    def best_worst_in_window(n_days):
        """Return (max_high_pct, min_low_pct) over the swing window.

        Anchor = reaction_anchor_price (D close for BMO, D+1 open for
        AMC). Anomaly cap matches the sustain logic so split artifacts
        don't poison the columns.
        """
        end_idx = d_idx + n_days
        # Slice valid bars within the loaded window
        if end_idx >= len(daily) or reaction_idx >= len(daily):
            return None, None
        slice_ = daily.iloc[reaction_idx:end_idx + 1]
        if slice_.empty:
            return None, None
        try:
            hi = float(slice_['high'].max())
            lo = float(slice_['low'].min())
        except (TypeError, ValueError):
            return None, None
        max_pct = (hi - anchor_price) / anchor_price * 100
        min_pct = (lo - anchor_price) / anchor_price * 100
        # Same split-artifact cap used by sustain — null if either side
        # exceeds the anomaly threshold so downstream aggregates skip
        # this quarter for this horizon.
        if abs(max_pct) > SUSTAIN_ANOMALY_PCT:
            max_pct = None
        if abs(min_pct) > SUSTAIN_ANOMALY_PCT:
            min_pct = None
        return max_pct, min_pct

    max_high_3d, min_low_3d = best_worst_in_window(3)
    max_high_5d, min_low_5d = best_worst_in_window(5)
    max_high_10d, min_low_10d = best_worst_in_window(10)

    direction_consistent = None
    is_reversal = None
    if sustain_5d is not None and reaction_gap != 0:
        direction_consistent = (reaction_gap > 0) == (sustain_5d > 0)
        sign_flipped = (reaction_gap > 0) != (sustain_5d > 0)
        is_reversal = sign_flipped and abs(sustain_5d) >= abs(reaction_gap) * 0.5

    # ATR context — TIMING-AWARE. The "reaction day" is the bar where
    # the earnings reaction actually trades:
    #   BMO: D itself (report drops before open → D is the reaction day)
    #   AMC: D+1 (report drops after close → D+1 is the reaction day)
    #
    # Pre-report ATR  = ATR through the last full bar BEFORE the reaction.
    #                   This is the volatility regime traders see going INTO
    #                   the print. It's the natural denominator for "this
    #                   reaction was Nx ATR."
    #     BMO: atr_14 on D-1
    #     AMC: atr_14 on D       (D is normal trading; report drops after close)
    #
    # Post-report ATR = ATR through the reaction day. Includes the spike,
    #                   so it's the volatility regime AFTER the print. The
    #                   delta vs pre is a "regime shift" signal.
    #     BMO: atr_14 on D
    #     AMC: atr_14 on D+1
    #
    # Reaction-day range is high-low on the reaction-day bar (D for BMO,
    # D+1 for AMC). Dividing by pre-report ATR gives the "this print was
    # Nx normal volatility" number that matches third-party analytics.
    def _atr(bar) -> Optional[float]:
        """ATR-14 at the requested bar.

        Prefers the pre-computed ``atr_14`` column when present, otherwise
        falls back to an inline Wilder ATR over the 14 trading bars
        ending at ``bar``. The inline path makes this populator self-
        sufficient — historical ``market_data_daily`` rows had ``atr_14``
        populated for only ~1.7% of the corpus (the fetcher only computes
        it on live daily pulls), so relying on the column meant
        ``pre_report_atr`` was NULL for ~99% of earnings_reactions rows.
        Computing inline from OHLC the populator already has is O(14)
        per call and removes the upstream-coverage dependency entirely.
        """
        if bar is None:
            return None
        # Fast path: pre-computed column is present.
        v = bar.get('atr_14')
        try:
            f = float(v) if v is not None and pd.notna(v) else None
        except (TypeError, ValueError):
            f = None
        if f is not None and f > 0:
            return f
        # Inline Wilder ATR-14. ``daily`` is the per-event window in
        # scope of the enclosing compute_reaction(); the bar's ``date``
        # locates its position. We need 14 prior bars to form TR_t.
        try:
            bar_date = bar['date']
        except (KeyError, TypeError):
            return None
        idx_arr = daily.index[daily['date'] == bar_date]
        if len(idx_arr) == 0:
            return None
        end_idx = int(idx_arr[0])
        start_idx = end_idx - 14
        if start_idx < 0:
            # Genuinely under-historied — market_data_daily doesn't have
            # 14 prior bars for this ticker at this date. Log so the
            # operator can decide whether to backfill the upstream
            # daily-bars fetcher for the ticker.
            log.warning(
                "inline ATR-14 skipped for %s @ %s: only %d prior bars "
                "in window (need 14). Consider backfilling "
                "market_data_daily for this ticker.",
                eps_row.get('ticker', '?'), bar_date, end_idx,
            )
            return None
        window = daily.iloc[start_idx:end_idx + 1].copy()
        if len(window) < 15:
            log.warning(
                "inline ATR-14 skipped for %s @ %s: window has %d bars "
                "after slice (need 15).",
                eps_row.get('ticker', '?'), bar_date, len(window),
            )
            return None
        h = window['high'].astype(float).to_numpy()
        l = window['low'].astype(float).to_numpy()
        c = window['close'].astype(float).to_numpy()
        # True range needs prev-close — first row has no prev so its TR
        # is just (high - low); subsequent rows take the 3-way max.
        prev_c = c[:-1]
        cur_h = h[1:]
        cur_l = l[1:]
        tr = pd.Series(
            [
                max(cur_h[i] - cur_l[i],
                    abs(cur_h[i] - prev_c[i]),
                    abs(cur_l[i] - prev_c[i]))
                for i in range(len(cur_h))
            ],
            dtype='float64',
        )
        # Wilder smoothing == EMA with alpha=1/14
        atr = tr.ewm(alpha=1 / 14, adjust=False).mean().iloc[-1]
        return float(atr) if pd.notna(atr) and atr > 0 else None

    if reaction_basis == 'BMO':
        pre_report_bar = d_minus_1
        post_report_bar = d
        reaction_bar = d
    else:  # AMC
        pre_report_bar = d
        post_report_bar = d_plus_1
        reaction_bar = d_plus_1

    pre_report_atr = _atr(pre_report_bar)
    post_report_atr = _atr(post_report_bar)
    pre_report_close = (
        float(pre_report_bar['close'])
        if pre_report_bar is not None else None
    )
    pre_report_atr_pct = (
        pre_report_atr / pre_report_close * 100
        if pre_report_atr is not None and pre_report_close
        else None
    )
    reaction_day_range = (
        float(reaction_bar['high']) - float(reaction_bar['low'])
        if reaction_bar is not None else None
    )
    reaction_day_range_in_atr_units = (
        reaction_day_range / pre_report_atr
        if reaction_day_range is not None
        and pre_report_atr is not None and pre_report_atr > 0
        else None
    )

    # Post-event flag: did the pre-earnings drift reverse on the gap?
    # Useful as a contrarian signal in the backtest.
    pre_drift_reverses_into_gap = None
    if drift_5d_pct is not None and reaction_gap is not None:
        pre_drift_reverses_into_gap = bool(
            (drift_5d_pct > 0 and reaction_gap < 0)
            or (drift_5d_pct < 0 and reaction_gap > 0)
        )

    return {
        'ticker': eps_row['ticker'],
        'fiscal_date_ending': eps_row['fiscal_date_ending'],
        'reported_date': reported,
        'reaction_basis': reaction_basis,
        'reported_eps': eps_row.get('reported_eps'),
        'estimated_eps': eps_row.get('estimated_eps'),
        'surprise_pct': eps_row.get('surprise_pct'),
        'd_minus_10_close': d_minus_10_close,
        'd_minus_5_close':  d_minus_5_close,
        'd_minus_3_close':  d_minus_3_close,
        'd_minus_2_close':  d_minus_2_close,
        'd_minus_1_close': float(d_minus_1['close']),
        'pre_earnings_drift_10d_pct': pre_drift_10d,
        'drift_5d_pct': drift_5d_pct,
        'drift_3d_pct': drift_3d_pct,
        'pre_drift_consistent_5d': pre_drift_consistent_5d,
        'pre_drift_reverses_into_gap': pre_drift_reverses_into_gap,
        # Intraday pre-window range (symmetric with post-earnings max_high_*d_pct / min_low_*d_pct)
        'max_high_pre_3d_pct':  max_high_pre_3d_pct,
        'min_low_pre_3d_pct':   min_low_pre_3d_pct,
        'max_high_pre_5d_pct':  max_high_pre_5d_pct,
        'min_low_pre_5d_pct':   min_low_pre_5d_pct,
        'max_high_pre_10d_pct': max_high_pre_10d_pct,
        'min_low_pre_10d_pct':  min_low_pre_10d_pct,
        'd_open': float(d['open']),
        'd_high': float(d['high']),
        'd_low': float(d['low']),
        'd_close': float(d['close']),
        'pre_report_gap_pct': pre_report_gap,
        'd_plus_1_open': float(d_plus_1['open']),
        'd_plus_1_high': float(d_plus_1['high']),
        'd_plus_1_low': float(d_plus_1['low']),
        'd_plus_1_close': float(d_plus_1['close']),
        'post_gap_pct': post_gap,
        'reaction_gap_pct': reaction_gap,
        'reaction_anchor_price': anchor_price,
        'reaction_max_run_pct': max_run,
        'reaction_max_drawdown_pct': max_drawdown,
        'd_plus_3_close': d_plus_3_close,
        'sustain_3d_pct': sustain_3d,
        'd_plus_5_close': d_plus_5_close,
        'sustain_5d_pct': sustain_5d,
        'd_plus_10_close': d_plus_10_close,
        'sustain_10d_pct': sustain_10d,
        'direction_consistent_5d': direction_consistent,
        'is_reversal_5d': is_reversal,
        # Timing-aware ATR context (replaces the buggy atr_14_d_minus_1 /
        # atr_14_d / day_range_in_atr_units columns from the first cut).
        'pre_report_atr': pre_report_atr,
        'pre_report_atr_pct': pre_report_atr_pct,
        'post_report_atr': post_report_atr,
        'reaction_day_range': reaction_day_range,
        'reaction_day_range_in_atr_units': reaction_day_range_in_atr_units,
        # Best-exit / worst-drawdown over the swing window
        'max_high_3d_pct':  max_high_3d,
        'min_low_3d_pct':   min_low_3d,
        'max_high_5d_pct':  max_high_5d,
        'min_low_5d_pct':   min_low_5d,
        'max_high_10d_pct': max_high_10d,
        'min_low_10d_pct':  min_low_10d,
    }


# ────────────────────────────────────────────────────────────
# DB integration
# ────────────────────────────────────────────────────────────

def fetch_earnings_history_for_tickers(tickers: list[str]) -> pd.DataFrame:
    """Pull all valid (non-placeholder) earnings_history rows for the
    given tickers, with both AV report_time and Yahoo yahoo_report_time."""
    if not tickers:
        return pd.DataFrame()
    placeholders = ','.join(f"'{t}'" for t in tickers)
    sql = f"""
        SELECT ticker, fiscal_date_ending, reported_date,
               reported_eps, estimated_eps, surprise_pct,
               report_time, yahoo_report_time
        FROM earnings_history
        WHERE ticker IN ({placeholders})
          AND reported_date IS NOT NULL
          AND (reported_eps > 0 OR reported_eps < 0)
        ORDER BY ticker, reported_date DESC
    """
    return query_to_dataframe(sql)


def fetch_calendar_timing_map(tickers: list[str]) -> dict[tuple[str, date], Optional[str]]:
    """Calendar-row majority for each exact (ticker, earnings_date).

    Keep the existing source precedence and vote counts, but never borrow a
    different report's timing. A tie is unknown, not an arbitrary session.
    """
    if not tickers:
        return {}
    params = {f'tk{i}': ticker for i, ticker in enumerate(tickers)}
    placeholders = ','.join(f':{name}' for name in params)
    sql = f"""
        SELECT ticker, earnings_date, earnings_time, COUNT(*) AS c
        FROM earnings_calendar
        WHERE ticker IN ({placeholders})
          AND {EARNINGS_NOT_RETIRED_SQL}
          AND earnings_time IN ('premarket', 'postmarket')
        GROUP BY ticker, earnings_date, earnings_time
    """
    df = query_to_dataframe(sql, params)
    if df.empty:
        return {}
    out: dict[tuple[str, date], Optional[str]] = {}
    for (ticker, earnings_date), group in df.groupby(['ticker', 'earnings_date']):
        key = _timing_event_key(ticker, earnings_date)
        if key is None:
            continue
        ranked = group.sort_values('c', ascending=False)
        tied = len(ranked) > 1 and ranked.iloc[0]['c'] == ranked.iloc[1]['c']
        out[key] = None if tied else str(ranked.iloc[0]['earnings_time'])
    return out


def _request_failure(exc: Exception) -> str:
    """A failed request's reason with no part of the request in it: the HTTP
    status when there was a reply, else the exception's class name."""
    return request_failure_reason(exc)


# The vendor-failure stop (FEAT-DEPLOY-001 spec C r2 Design 2, #2060, #2083).
# One budget records every vendor request the run makes, by request kind: the
# name of the function that sends it (fetch_splits today; r2's
# fetch_daily_series records in the same budget under its own kind). It is
# spent when one kind fails 3 times in a row or the run has 10 request
# failures across kinds, so a brownout costs at most 10 timed-out requests.
VENDOR_CONSECUTIVE_FAILURE_LIMIT = 3
VENDOR_TOTAL_FAILURE_LIMIT = 10


def is_request_failure(exc: BaseException) -> bool:
    """True when the exception names an HTTP or transport failure, the reason
    _request_failure builds. A parsed vendor refusal (Information, Note,
    Error Message) or an unparseable reply is that ticker's own answer."""
    return str(getattr(exc, 'reason', '')).startswith('request_failed')


class VendorRequestBudget:
    """Paces, counts and classifies the run's vendor requests.

    `call(kind, fetch, *args)` sleeps `delay_between_calls` before every
    request but the run's first, sends it, and records the outcome under
    `kind`: a return resets that kind's consecutive count and no other; an
    exception for which is_request_failure holds adds one to that kind's
    consecutive count and to the run's total. Every exception is re-raised
    unchanged, and a refusal changes no count. It logs nothing, so no request
    URL or exception text reaches a log line through it (#2085).
    """

    def __init__(self, delay_between_calls: float, *,
                 consecutive_limit: int = VENDOR_CONSECUTIVE_FAILURE_LIMIT,
                 total_limit: int = VENDOR_TOTAL_FAILURE_LIMIT):
        self.delay_between_calls = delay_between_calls
        self.consecutive_limit = consecutive_limit
        self.total_limit = total_limit
        self.requests = 0
        self.total = 0
        self.consecutive: dict[str, int] = defaultdict(int)

    @property
    def longest_run(self) -> int:
        """The largest consecutive failure count of any request kind."""
        return max(self.consecutive.values(), default=0)

    @property
    def spent(self) -> bool:
        return self.longest_run >= self.consecutive_limit or self.total >= self.total_limit

    def call(self, kind: str, fetch, *args):
        if self.spent:
            # INTERNAL misuse: a caller checks `spent` before it asks.
            raise RuntimeError('vendor request budget spent')
        if self.requests > 0:
            time.sleep(self.delay_between_calls)
        self.requests += 1
        try:
            value = fetch(*args)
        except Exception as exc:
            if is_request_failure(exc):
                self.consecutive[kind] += 1
                self.total += 1
            raise
        self.consecutive[kind] = 0
        return value


def fetch_splits(ticker: str, api_key: str) -> Splits:
    """The ticker's split history from AlphaVantage SPLITS, for one run.

    One request, the listed share class as its symbol; the caller paces
    successive calls. The reply is {"symbol": ..., "data": [{"effective_date":
    "2024-06-10", "split_factor": "10.0000"}, ...]}, and an empty data list
    means no split on record. Held in memory only: the run stores the
    reaction and nothing else (FEAT-DATA-001, no adjusted prices, Design 6).

    Raises SplitsUnavailable for a vendor refusal (Information, Note, Error
    Message), an HTTP or transport error, a reply without a data list, or a
    row whose date or factor does not parse: an EXTERNAL failure the caller
    names per event, never "no split". An empty api_key is this job's own
    misconfiguration and raises ValueError before any request.
    """
    if not api_key:
        raise ValueError('fetch_splits: ALPHA_VANTAGE_API_KEY is required')
    params = {'function': 'SPLITS', 'symbol': av_listed_symbol(ticker), 'apikey': api_key}
    try:
        resp = requests.get(AV_BASE_URL, params=params, timeout=30)
        resp.raise_for_status()
    except requests.RequestException as exc:
        # The text of an HTTP or transport error carries the request URL,
        # apikey included, and the reason is logged: name the failure by its
        # HTTP status or exception class only, and chain nothing, so no
        # printed traceback carries the key (Codex on #2047).
        raise SplitsUnavailable(_request_failure(exc)) from None
    try:
        data = resp.json()
    except ValueError as exc:
        # Parsed on its own: requests' JSONDecodeError is also a
        # RequestException, and a reply whose body is not JSON is the
        # vendor's answer for this ticker, not a request failure the stop
        # counts (spec C r2 Design 2).
        raise SplitsUnavailable(f'reply_not_json: {exc}'[:160]) from exc
    if not isinstance(data, dict):
        raise SplitsUnavailable('reply_not_an_object')
    for key in ('Error Message', 'Information', 'Note'):
        if key in data:
            raise SplitsUnavailable(f'{key}: {data[key]}'[:160])
    rows = data.get('data')
    if not isinstance(rows, list):
        raise SplitsUnavailable('reply_without_data_list')
    events = []
    for row in rows:
        try:
            effective = date.fromisoformat(str(row['effective_date']))
            factor = float(row['split_factor'])
        except (KeyError, TypeError, ValueError) as exc:
            raise SplitsUnavailable(f'unparseable_split_row: {row!r}'[:160]) from exc
        if not math.isfinite(factor) or factor <= 0:
            raise SplitsUnavailable(f'unparseable_split_row: {row!r}'[:160])
        events.append((effective, factor))
    return Splits.of(ticker, events)


def fetch_daily_window(ticker: str, reported_date: date) -> pd.DataFrame:
    """Return ~30 trading days centered on reported_date for this ticker.

    Wide enough to handle weekends/holidays around D and to reach D+10
    for the 10-day sustain calculation. Includes atr_14 so the
    populator can write ATR-context columns without a second pull
    (the column is populated by the daily fetcher's full-range
    indicator pass; rows without it stay NULL in the output).

    NOTE: For the bulk populate path (`populate_for_tickers`), prefer
    `fetch_daily_windows_for_ticker_dates` which issues ONE query per
    ticker instead of one per (ticker, reported_date). This per-call
    function is kept for ad-hoc callers (CLI smoke tests) and is the
    legacy code path that caused the 30-min Cloud Run task-timeout —
    see issue #452 and the post-fix benchmarks in the PR description.
    """
    sql = """
        SELECT date, open, high, low, close, volume, atr_14, data_source
          FROM market_data_daily
         WHERE ticker = :t AND date BETWEEN :start AND :end
         ORDER BY date
    """
    # Window: −90 calendar / +25 calendar. The −90 floor (was −40) gives
    # ~60 trading bars before D — comfortably above the 14 needed by the
    # inline ATR-14 fallback even after stretches of weekends/holidays,
    # so we essentially never NULL out pre_report_atr because of a thin
    # slice. The lookback is local Cloud SQL (no API cost) so widening
    # is free.
    params = {
        't': ticker,
        'start': reported_date - timedelta(days=90),
        'end': reported_date + timedelta(days=25),
    }
    df = query_to_dataframe(sql, params)
    if not df.empty:
        df['date'] = pd.to_datetime(df['date']).dt.date
        df = df.sort_values('date').reset_index(drop=True)
    return df


def fetch_daily_windows_for_ticker_dates(
    ticker: str, reported_dates: list[date],
) -> dict[date, pd.DataFrame]:
    """Bulk-fetch ~30-day windows for one ticker across many earnings dates.

    Issues a single SQL query covering [min(dates) - 20d, max(dates) + 25d]
    and then slices the result in-memory per ``reported_date``. Returns a
    ``{reported_date → 30-day-window DataFrame}`` map matching what
    `fetch_daily_window(ticker, d)` would have returned for each date.

    Why: the prior populate_for_tickers loop called fetch_daily_window
    once per (ticker, reported_date) pair. With ~73,667 earnings_history
    rows across ~1,174 tickers, that produced ~73,667 SQL round-trips
    at ~1s each over the pg8000+Cloud SQL Connector path — wall-clock
    of ~20 hours, well beyond the 30-min Cloud Run task-timeout the
    job has configured. CLAUDE.md Rule 0.4 ("Batch SQL queries by
    partition/grouping key — never per-row when N could exceed 100")
    explicitly calls this anti-pattern out.

    Post-fix: 1 query per ticker × ~1,174 tickers ≈ 1,174 queries ≈ 20
    minutes — comfortably inside the timeout. Issue #452.

    Memory bound: per-ticker window pulls cover that ticker's full
    earnings date span (typically 5-30 years × 252 trading days × 7
    columns ≈ 5,000-50,000 rows × ~80 bytes ≈ <4 MB per ticker). Only
    one ticker's window is materialised at a time when callers iterate
    ticker-by-ticker, so peak working set stays small.
    """
    if not reported_dates:
        return {}
    # −90 calendar floor (was −40) so the inline ATR-14 fallback in
    # compute_reaction()._atr() always has ~60 trading bars even after
    # weekend/holiday clusters. Local Cloud SQL pull, no API cost.
    min_date = min(reported_dates) - timedelta(days=90)
    max_date = max(reported_dates) + timedelta(days=25)
    sql = """
        SELECT date, open, high, low, close, volume, atr_14, data_source
          FROM market_data_daily
         WHERE ticker = :t AND date BETWEEN :start AND :end
         ORDER BY date
    """
    df = query_to_dataframe(sql, {'t': ticker, 'start': min_date, 'end': max_date})
    out: dict[date, pd.DataFrame] = {}
    if df.empty:
        # No daily bars at all for this ticker in the union window —
        # every reported_date gets an empty frame so the caller's
        # downstream compute_reaction() returns None for each.
        for d in reported_dates:
            out[d] = df
        return out
    df['date'] = pd.to_datetime(df['date']).dt.date
    df = df.sort_values('date').reset_index(drop=True)
    for d in reported_dates:
        # Match the −90 floor used by the SQL pull above so the inline
        # ATR-14 fallback in _atr() always has ~60 prior bars.
        start = d - timedelta(days=90)
        end = d + timedelta(days=25)
        mask = (df['date'] >= start) & (df['date'] <= end)
        # .copy() so downstream mutations (compute_reaction sets new
        # columns on the slice) don't trigger SettingWithCopyWarning
        # or clobber the parent frame.
        out[d] = df.loc[mask].reset_index(drop=True).copy()
    return out


def populate_for_tickers(tickers: list[str], dry_run: bool = False, *, observation_ts=None,
                         receipt_sink=None, api_key=None, counts: dict | None = None) -> int:
    """Build earnings_reactions rows for the given tickers, upsert.

    The splits of each ticker whose event reaches the split check are read
    once from AlphaVantage SPLITS (`api_key`, default ALPHA_VANTAGE_API_KEY),
    at the first such event, and held for the ticker's later events
    (FEAT-DATA-001, no adjusted prices; FEAT-DEPLOY-001 spec C r2 Design 1).
    A ticker none of whose events reaches the check makes no request. An
    event whose loaded window holds a split, or whose ticker's split
    evidence could not be read, is skipped by name and its stored row left
    as it is; the price gate checks every other window.

    Every vendor request goes through one VendorRequestBudget, which paces
    it and counts its failures (spec C r2 Design 2). Once the budget is
    spent the run sends no further request and reads no further window:
    every event of every ticker not yet reached is refused by name with
    split_status_unavailable, one ERROR line `vendor_requests_stopped ...`
    names those tickers, and the rows already computed are still upserted.

    `counts`, when given, is filled with `split_tickers` (SPLITS requests
    made), `splits_unavailable` (tickers whose split evidence is
    unavailable, the stopped ones included) and `vendor_requests_stopped`
    (the budget was spent), which the job's entry point turns into its exit
    code.

    Returns the number of rows produced.
    """
    if api_key is None:
        api_key = os.environ.get('ALPHA_VANTAGE_API_KEY', '')
    if counts is None:
        counts = {}
    counts.update(split_tickers=0, splits_unavailable=0, vendor_requests_stopped=False)
    eps_df = fetch_earnings_history_for_tickers(tickers)
    if eps_df.empty:
        log.warning("No earnings_history rows for %s", tickers)
        return 0

    from lib.earnings_reactions import (
        local_earnings_clock, earnings_session_schedule, compute_daily_path_v1,
        database_daily_price_evidence, qualify_native_classifier_inputs,
    )
    clock = local_earnings_clock(observation_ts or pd.Timestamp.now(tz='UTC'))
    dates = [_timing_event_key(row['ticker'], row['reported_date'])
             for row in eps_df.to_dict('records')]
    dates = [key[1] for key in dates if key is not None]
    if not dates:
        log.warning('No valid reported event dates; prior reactions retained')
        return 0
    # One canonical calendar construction for the batch, not one per row.
    schedule = earnings_session_schedule(min(dates) - timedelta(days=100),
                                        max(dates) + timedelta(days=40))
    session_closes = {stamp.date(): pd.Timestamp(row['market_close'])
                      for stamp, row in schedule.iterrows()}
    calendar_timing = fetch_calendar_timing_map(tickers)
    log.info("earnings_history rows: %d / calendar timing event keys: %d",
             len(eps_df), len(calendar_timing))

    # Group earnings by ticker so we issue ONE market_data_daily query
    # per ticker (covering the union of its reported_dates) instead of
    # one per (ticker, reported_date) pair. This is the fix for issue
    # #452 — the prior per-row pattern queued ~73,667 round-trips and
    # consistently hit the 30-min Cloud Run task-timeout.
    # CLAUDE.md Rule 0.4: "Batch SQL queries by partition/grouping key
    # — never per-row when N could exceed 100."
    rows: list[dict] = []
    skipped: int = 0
    unknown_timing: int = 0
    ticker_groups = list(eps_df.groupby('ticker', sort=False))
    n_tickers = len(ticker_groups)
    log.info("processing %d tickers × ~%d earnings rows each",
             n_tickers, len(eps_df) // max(n_tickers, 1))

    # The budget owns the pacing: it sleeps before every request but the
    # run's first, whatever the request kind.
    budget = VendorRequestBudget(AlphaVantageConfig().delay_between_calls)
    stopped: list[str] = []
    for ti, (ticker, ticker_eps) in enumerate(ticker_groups, start=1):
        if budget.spent:
            # The stop: no further vendor request and no window query. Every
            # event of this and every later ticker is refused by name, never
            # read as "no split" (CLAUDE.md 3.7).
            for stop_ticker, stop_eps in ticker_groups[ti - 1:]:
                stopped.append(stop_ticker)
                counts['splits_unavailable'] += 1
                skipped += len(stop_eps)
                _emit_event_receipts([_event_receipt(eps.to_dict(), 'price_inputs',
                    'split_status_unavailable', 'write_skipped')
                    for _, eps in stop_eps.iterrows()], receipt_sink)
            break
        # Collect every reported_date this ticker has, then bulk-fetch
        # the daily bars in one query covering the full date span. The
        # windows are read before the split list, so the split list is
        # requested only for an event that can be checked (spec C r2
        # Design 1).
        dates_for_ticker = ticker_eps['reported_date'].tolist()
        windows = fetch_daily_windows_for_ticker_dates(ticker, dates_for_ticker)

        # The ticker's split evidence: one SPLITS request at the first event
        # that reaches the split check, paced like every other AlphaVantage
        # consumer, and held for the ticker's later events. An outage is
        # named per event below, never read as "no split" (CLAUDE.md 3.7).
        splits: Splits | None = None
        splits_failure: SplitsUnavailable | None = None
        ticker_kept = 0
        ticker_skipped = 0
        for _, eps in ticker_eps.iterrows():
            report_time = eps.get('report_time')
            yahoo_report_time = eps.get('yahoo_report_time')
            event_key = _timing_event_key(ticker, eps['reported_date'])
            cal_timing = calendar_timing.get(event_key)
            basis = normalize_timing(report_time, cal_timing, yahoo_report_time)
            if event_key is None or basis is None:
                # No write preserves the complete previously stored event row.
                ticker_skipped += 1
                unknown_timing += 1
                _emit_event_receipts([_event_receipt(eps.to_dict(), 'reaction_basis',
                    'invalid_event_identity' if event_key is None else 'unknown_event_timing', 'write_skipped')], receipt_sink)
                continue
            if event_key[1] not in session_closes:
                # Never silently shift an unidentified non-session release.
                ticker_skipped += 1
                _emit_event_receipts([_event_receipt(eps.to_dict(),'event_identity',
                    'report_date_is_not_exchange_session','write_skipped')],receipt_sink)
                continue

            daily = windows.get(eps['reported_date'], pd.DataFrame())
            if not daily.empty:
                # Exclude future dates before calendar/quality checks as well as
                # before feature construction; an appended future bad bar is not evidence.
                daily = daily[daily['date'] <= clock.tz_convert('America/New_York').date()].copy()
                # Completed bars only; never assign a final close at interval start.
                if any(day not in session_closes for day in daily['date']):
                    ticker_skipped += 1
                    _emit_event_receipts([_event_receipt(eps.to_dict(),'price_inputs',
                        'non_exchange_daily_session','write_skipped')],receipt_sink)
                    continue
                daily = daily[daily['date'].map(lambda day: session_closes[day] <= clock)].copy()
                daily = daily.reset_index(drop=True)
            if not daily.empty and splits is None and splits_failure is None:
                counts['split_tickers'] += 1
                try:
                    splits = budget.call('fetch_splits', fetch_splits, ticker, api_key)
                except SplitsUnavailable as exc:
                    counts['splits_unavailable'] += 1
                    splits_failure = exc
                    log.warning("ticker=%s splits=unavailable processed=%d/%d (%s)",
                                ticker, ti, n_tickers, exc.reason)
            if not daily.empty and splits_failure is not None:
                # This and every later checkable event of the ticker is
                # refused by name; nothing is written and a stored row stays
                # as it is. Events refused earlier keep their own reason.
                ticker_skipped += 1
                _emit_event_receipts([_event_receipt(eps.to_dict(), 'price_inputs',
                    'split_status_unavailable', 'write_skipped')], receipt_sink)
                continue
            if not daily.empty and any(daily['date'].min() < effective <= daily['date'].max()
                                       for effective, _ in splits.events):
                # A split inside the loaded window: the bars before it are on
                # another share basis. The whole window counts, not only the
                # required sessions, because the ATR fallback and the
                # pre-report fields read as far back as it goes. Never
                # adjusted, never written; a stored row stays as it is.
                ticker_skipped += 1
                _emit_event_receipts([_event_receipt(eps.to_dict(), 'price_inputs',
                    'split_in_window', 'write_skipped')], receipt_sink)
                continue
            result = compute_reaction(eps.to_dict(), daily, basis)
            if result is None:
                ticker_skipped += 1
                _emit_event_receipts([_event_receipt(eps.to_dict(),'native_inputs',
                    'insufficient_surrounding_daily_bars','write_skipped')],receipt_sink)
                continue
            event = dict(eps.to_dict(), reaction_basis=basis,
                         timing_source=('yahoo_report_time' if normalize_timing(None, None, yahoo_report_time)
                             else 'report_time' if normalize_timing(report_time, None)
                             else 'same_event_calendar'))
            declared = daily.attrs.get('earnings_price_evidence')
            price = ({'available': True, 'receipt': declared} if declared else
                     database_daily_price_evidence(event, daily, schedule=schedule,
                                                   observed_at=pd.Timestamp.now(tz='UTC'),
                                                   splits=splits))
            path = compute_daily_path_v1(event, daily, observation_ts=clock,
                        price_evidence=price['receipt'], schedule=schedule)
            if not price['available']:
                path['payload']['reason'] = price['reason']
            native_price = ({'available':True,'receipt':declared} if declared else
                database_daily_price_evidence(event,daily,schedule=schedule,
                    observed_at=pd.Timestamp.now(tz='UTC'),splits=splits,native=True))
            native = qualify_native_classifier_inputs(event,daily,observation_ts=clock,
                    price_evidence=native_price['receipt'],schedule=schedule)
            if not native_price['available'] and native['reason'] not in ('missing_native_prefix_session','duplicate_native_prefix_session','native_features_not_mature'):
                native['reason']=native_price['reason']
            path['payload']['per_metric']['native_classifier_inputs']=native
            if not native['available']:
                # Never certify shifted positional prehistory as qualified.
                for field in ('pre_earnings_drift_10d_pct','d_minus_10_close',
                    'd_minus_5_close','d_minus_3_close','d_minus_2_close',
                    'drift_3d_pct','drift_5d_pct','pre_drift_consistent_5d',
                    'pre_drift_reverses_into_gap','max_high_pre_3d_pct','min_low_pre_3d_pct',
                    'max_high_pre_5d_pct','min_low_pre_5d_pct','max_high_pre_10d_pct','min_low_pre_10d_pct'):
                    if field in result: result[field]=None
            import json
            if len(json.dumps(path['payload'],allow_nan=False).encode())>4096:
                path['payload']={'version':'earnings-daily-path-v1','event_id':native['event_id'],
                    'status':'unavailable','reason':'daily_path_payload_exceeds_4KiB',
                    'per_metric':{'native_classifier_inputs':{'available':False,'reason':'daily_path_payload_exceeds_4KiB'}}}
                result['pre_earnings_drift_10d_pct']=None
            result['daily_path_v1'] = path['payload']
            rows.append(result)
            ticker_kept += 1

        skipped += ticker_skipped
        # Per-ticker progress log, every ticker. CLAUDE.md Rule 0.4:
        # "Observable progress: log per-group counts so a 30-minute job is
        # debuggable, not a black box."
        log.info("ticker=%s splits=%s processed=%d/%d kept=%d skipped=%d (cum rows=%d)",
                 ticker, (len(splits.events) if splits is not None
                          else 'unavailable' if splits_failure is not None
                          else 'not_requested'),
                 ti, n_tickers, ticker_kept, ticker_skipped, len(rows))

    if budget.spent:
        # Counts and ticker symbols only: no request URL, no exception text
        # (#2085).
        counts['vendor_requests_stopped'] = True
        log.error("vendor_requests_stopped consecutive=%d total=%d remaining=%d tickers=%s",
                  budget.longest_run, budget.total, len(stopped), ','.join(stopped))
    # The failed requests against the requests made, and the tickers the stop
    # refused apart from them, so the line never reads more unavailable
    # tickers than requests (reviewer's L1 on spec C). counts keeps the spec's
    # splits_unavailable, the stopped tickers included.
    (log.warning if counts['splits_unavailable'] else log.info)(
        "splits_unavailable=%d of %d tickers requested, %d tickers not requested after the stop",
        counts['splits_unavailable'] - len(stopped), counts['split_tickers'], len(stopped))
    log.info("Computed %d reaction rows (skipped=%d, unknown event timing=%d)",
             len(rows), skipped, unknown_timing)

    if not rows:
        return 0
    out_df = pd.DataFrame(rows)

    # Scrub NaN/NaT to None so they land as PostgreSQL NULL
    import numpy as np
    out_df = out_df.replace({np.nan: None}).where(out_df.notna(), None)

    if dry_run:
        with pd.option_context('display.max_columns', 12, 'display.width', 200):
            print(out_df[['ticker', 'reported_date', 'reaction_basis',
                          'reaction_gap_pct', 'sustain_5d_pct',
                          'direction_consistent_5d', 'is_reversal_5d']]
                  .head(20).to_string(index=False))
        print(f"\n[dry-run] {len(out_df)} rows — not written")
        return len(out_df)

    if not is_cloud_sql_configured():
        log.warning("Cloud SQL not configured — skipping persist")
        return 0

    n = (_upsert_reaction_frame(out_df, REACTIONS_TABLE, receipt_sink=receipt_sink)
         if receipt_sink is not None else _upsert_reaction_frame(out_df, REACTIONS_TABLE))
    log.info("✓ upserted %d rows to earnings_reactions", n)
    return n


# ────────────────────────────────────────────────────────────
# CLI
# ────────────────────────────────────────────────────────────

def _resolve_tickers(args) -> list[str]:
    """Resolve ticker set: --tickers override, else every ticker we have
    earnings_history for (which also includes the watchlist + tomorrow's
    brief-set since fetch_earnings_history pulls them).

    Earlier this defaulted to a narrow JIT scope (brief-set + watchlist
    only). That left ~289 of 320 historical tickers without
    earnings_reactions rows even though we had their EPS data. Result:
    the brief showed "no historical analog" for major reporters like
    AMZN/MSFT/META despite us having their data.

    The prices come from the database, but each ticker whose event reaches
    the split check also costs one AlphaVantage SPLITS call per run
    (fetch_splits, paced), so the run time grows with the number of
    tickers. Coverage matches earnings_history automatically.
    """
    if args.tickers:
        return [t.strip().upper() for t in args.tickers.split(',') if t.strip()]

    sql = """
        SELECT DISTINCT ticker
          FROM earnings_history
         WHERE reported_date IS NOT NULL
           AND (reported_eps > 0 OR reported_eps < 0)
         ORDER BY ticker
    """
    df = query_to_dataframe(sql)
    if df.empty:
        return []
    return [str(t).upper() for t in df['ticker'].tolist()]


def _tickers_reporting_in_window(window_days: int) -> set:
    """Tickers in earnings_calendar with earnings_date in [today, today+window]."""
    try:
        # Anchor the window in America/New_York, NOT the DB session timezone.
        # Cloud SQL Postgres is set to UTC (verified `SHOW timezone` returns
        # 'UTC') and these jobs are scheduled at 7:30 PM ET. During EST
        # (UTC-5, Nov–Mar) that's 00:30 UTC the NEXT day, so a bare
        # CURRENT_DATE returns tomorrow's reporters and reactions for the
        # tickers that just reported tonight get skipped. During EDT (UTC-4)
        # 19:30 ET = 23:30 UTC, same calendar day, so the bug is dormant —
        # but anchoring in ET removes the seasonal failure mode.
        df = query_to_dataframe(
            f"""
            SELECT DISTINCT ticker
            FROM earnings_calendar
            WHERE {EARNINGS_NOT_RETIRED_SQL} AND earnings_date BETWEEN (NOW() AT TIME ZONE 'America/New_York')::date
                AND (NOW() AT TIME ZONE 'America/New_York')::date + (:days || ' days')::interval
            """,
            {"days": int(window_days)},
        )
    except Exception as e:
        log.warning("report-window lookup failed (%s)", e)
        return set()
    if df is None or df.empty:
        return set()
    return {str(t).upper() for t in df['ticker'].tolist()}


def _resolve_scope(cli_scope=None) -> str:
    """'weekly' on Sundays or when overridden; else 'daily'."""
    if cli_scope in ('daily', 'weekly'):
        return cli_scope
    import os as _os
    env = _os.environ.get('PIPELINE_SCOPE', '').strip().lower()
    if env in ('daily', 'weekly'):
        return env
    return 'weekly' if market_today().weekday() == 6 else 'daily'


def _filter_already_have_reactions(
    tickers, force_set=None,
):
    """Skip tickers with existing reactions UNLESS in force_set.

    force_set: tickers reporting in the current run's window — always
    re-compute these (their just-released quarter needs a new reaction
    row).
    """
    if not tickers:
        return tickers, 0
    force_set = force_set or set()
    try:
        df = query_to_dataframe(
            "SELECT DISTINCT ticker FROM earnings_reactions WHERE ticker = ANY(:t)",
            {"t": tickers},
        )
    except Exception as e:
        log.warning("earnings_reactions skip-check failed (%s) — computing all", e)
        return tickers, 0
    if df is None or df.empty:
        return tickers, 0
    already = {str(t).upper() for t in df['ticker'].tolist()}
    remaining = [t for t in tickers if t not in already or t in force_set]
    n_skipped = len(tickers) - len(remaining)
    return remaining, n_skipped


def main() -> int:
    """The job's entry point; returns its exit code.

    1 in three cases: ALPHA_VANTAGE_API_KEY is missing (before anything is
    read); the vendor request budget was spent, so the run stopped its
    requests and named the rest unavailable (a stopped run is a failed run,
    FEAT-DEPLOY-001 spec C r2 Design 2); or every SPLITS request the run
    made failed, so no reaction could be checked. Else 0: a partial outage
    that did not spend the budget exits 0 with each refused event named.
    """
    parser = argparse.ArgumentParser(
        description="Populate earnings_reactions from earnings_history × market_data_daily"
    )
    parser.add_argument('--tickers', default=None,
                        help="Comma-separated tickers (overrides watchlist+calendar resolution).")
    parser.add_argument('--dry-run', action='store_true',
                        help="Print computed rows without writing.")
    parser.add_argument('--force', action='store_true',
                        help="Recompute even for tickers already in "
                             "earnings_reactions. Default skips them "
                             "(idempotent re-runs); use --force when a "
                             "new quarter lands in earnings_history.")
    parser.add_argument('--scope', choices=['daily', 'weekly'], default=None,
                        help="Pipeline scope (overrides PIPELINE_SCOPE / "
                             "day-of-week auto-detect). 'daily' force-"
                             "recomputes tickers reporting today; "
                             "'weekly' force-recomputes tickers reporting "
                             "in the next 7 days.")
    args = parser.parse_args()

    api_key = os.environ.get('ALPHA_VANTAGE_API_KEY', '')
    if not api_key:
        log.error("ALPHA_VANTAGE_API_KEY is required: the run reads each reporter's "
                  "splits from AlphaVantage SPLITS")
        return 1

    tickers = _resolve_tickers(args)
    if not tickers:
        log.warning("No tickers to process — exiting")
        return 0

    if not args.force:
        scope = _resolve_scope(args.scope)
        window_days = 7 if scope == 'weekly' else 0
        force_set = _tickers_reporting_in_window(window_days)
        tickers, n_skipped = _filter_already_have_reactions(tickers, force_set)
        log.info(
            "scope=%s report-window=[today, today+%dd] "
            "force-recompute=%d tickers; skipped %d already-processed "
            "outside window",
            scope, window_days, len(force_set & set(tickers)), n_skipped,
        )
        if not tickers:
            log.info("All resolved tickers already processed — exiting")
            return 0

    log.info("compute_earnings_reactions: %d tickers (after window-aware skip)",
             len(tickers))
    counts: dict = {}
    n = populate_for_tickers(tickers, dry_run=args.dry_run, api_key=api_key, counts=counts)
    print(f"compute_earnings_reactions: {n} rows {'computed' if args.dry_run else 'upserted'}")
    if counts['vendor_requests_stopped']:
        return 1
    if counts['split_tickers'] and counts['splits_unavailable'] == counts['split_tickers']:
        log.error("SPLITS unavailable for all %d tickers: no reaction could be split-checked",
                  counts['split_tickers'])
        return 1
    return 0




def _event_receipt(row, metric_group, reason, disposition, prior=None):
    """Payload-free event/group accounting; retained clocks are never restamped."""
    payload=(prior or {}).get('daily_path_v1') or {}
    if not isinstance(payload,dict):payload={}
    return {'event_id':f"{row.get('ticker')}:{row.get('fiscal_date_ending')}:{row.get('reported_date')}",
        'metric_group':metric_group,'reason':reason,'disposition':disposition,
        'retained_computed_at':payload.get('computed_at'),
        'retained_observation_ts':payload.get('observation_ts'),
        'retained_input_identity':payload.get('input_identity')}


def _emit_event_receipts(events, receipt_sink=None):
    """Bounded pages in the existing job output; no source journal or raw prices."""
    import json
    pending=[]
    def send(items):
        page={'version':'earnings-refresh-receipt-v1','events':items}
        encoded=json.dumps(page,default=str,separators=(',',':'))
        if len(encoded.encode())>65536:raise ValueError('earnings_receipt_event_exceeds_64KiB')
        if receipt_sink is not None:receipt_sink(page)
        else:log.info('earnings-refresh-receipt %s',encoded)
    for event in events:
        proposed=pending+[event]
        if pending and (len(proposed)>50 or len(json.dumps({'version':'earnings-refresh-receipt-v1','events':proposed},default=str,separators=(',',':')).encode())>65536):
            send(pending);pending=[]
        pending.append(event)
    if pending:send(pending)


def _retention_receipts(row, prior, columns):
    if prior is None:
        return [_event_receipt(row,'persistence','retained_state_unavailable','refusal_unresolved')]
    for field in ('reported_date','reaction_basis'):
        if prior.get(field) is not None and prior.get(field)!=row.get(field):
            return [_event_receipt(row,'event_identity','revision_required:'+field,'retained',prior)]
    old=prior.get('daily_path_v1') or {};new=row.get('daily_path_v1') or {}
    if not isinstance(old,dict):old={}
    if not isinstance(new,dict):new={}
    for field in ('event_id','basis_id','version'):
        if old.get(field) is not None and new.get(field) is not None and old.get(field)!=new.get(field):
            return [_event_receipt(row,'daily_path_v1','revision_required:'+field,'retained',prior)]
    events=[]
    if old and new:
        from lib.earnings_reactions import local_earnings_clock
        regresses = False
        try:
            if old.get('observation_ts') is not None:
                regresses = local_earnings_clock(new.get('observation_ts')) < local_earnings_clock(old['observation_ts'])
            if old.get('observed_steps') is not None:
                regresses |= new.get('observed_steps') is None or new['observed_steps'] < old['observed_steps']
            for metric in ('first_opposite_close','closing_gap_fill'):
                if old.get('per_metric',{}).get(metric,{}).get('available') is True:
                    regresses |= new.get('per_metric',{}).get(metric,{}).get('available') is not True
                    regresses |= any(new.get(metric+suffix) != old.get(metric+suffix) for suffix in ('_step','_date'))
        except (ValueError,TypeError):
            regresses = True
        if regresses:
            events.append(_event_receipt(row,'daily_path_v1','regressing_daily_prefix','retained',prior))
    unqualified_refresh = (new.get('status')=='unavailable'
                           and old.get('status') in (None,'unavailable'))
    if old and (not new or new.get('status') not in ('complete','maturing','not_applicable')
                and not unqualified_refresh
                or old.get('status') in ('complete','not_applicable') and new.get('status')=='maturing'):
        events.append(_event_receipt(row,'daily_path_v1','unavailable_replacement:daily_path_v1','retained',prior))
    old_native=old.get('per_metric',{}).get('native_classifier_inputs',{})
    new_native=new.get('per_metric',{}).get('native_classifier_inputs',{})
    if old_native.get('available') is True and new_native.get('available') is not True:
        events.append(_event_receipt(row,'native_classifier_inputs','unavailable_replacement:native_classifier_inputs','retained',prior))
    missing=[name for name in columns if name not in ('ticker','fiscal_date_ending','daily_path_v1')
             and prior.get(name) is not None and row.get(name) is None]
    if missing:
        event=_event_receipt(row,'legacy_fields','unavailable_replacement:legacy_fields','retained',prior)
        event['metrics']=sorted(missing)
        events.append(event)
    return events or [_event_receipt(row,'persistence','incompatible_replacement','retained',prior)]


def _upsert_reaction_frame(frame, table_name=REACTIONS_TABLE, *, receipt_sink=None):
    """Atomic per-chunk PostgreSQL upsert retaining prior qualified values.

    Refuse identity changes and any replacement that would null an existing
    value. An incomplete/unavailable sidecar never erases a previous qualified
    sidecar; it may replace an unavailable one, so legacy fields still advance.
    No per-event source SELECT is used; RETURNING and at most one batched
    rejected-key read explain refusals while conflict guards retain row locks.
    """
    import sqlalchemy as sa
    from sqlalchemy.dialects.postgresql import insert, JSONB
    from gcp.database import get_engine
    engine = get_engine()
    with engine.connect() as conn:
        table = sa.Table(table_name, sa.MetaData(), autoload_with=conn)
    if 'daily_path_v1' not in table.c:
        raise RuntimeError('earnings_reactions.daily_path_v1 migration is required')
    table.c.daily_path_v1.type = JSONB(none_as_null=True)
    columns = [name for name in frame.columns if name in table.c]
    # Existing extra legacy calculations are not silently relabelled/stored.
    missing = sorted(set(frame.columns) - set(columns))
    if missing:
        raise RuntimeError('reaction schema missing computed fields: ' + ','.join(missing))
    records = frame[columns].to_dict('records')
    count = 0
    batch_size = min(250, max(1, 60000 // max(1, len(columns))))
    for offset in range(0, len(records), batch_size):
        batch = records[offset:offset + batch_size]
        statement = insert(table).values(batch)
        excluded = statement.excluded
        conditions = [table.c.reported_date == excluded.reported_date,
                      sa.or_(table.c.reaction_basis.is_(None),
                             table.c.reaction_basis == excluded.reaction_basis)]
        for name in columns:
            if name not in ('ticker', 'fiscal_date_ending', 'daily_path_v1'):
                conditions.append(sa.or_(table.c[name].is_(None), excluded[name].is_not(None)))
        prior = table.c.daily_path_v1
        incoming = excluded.daily_path_v1
        old_status = prior['status'].astext
        new_status = incoming['status'].astext
        # An unqualified (unavailable or status-less) prior holds no evidence to
        # protect, so a still-unavailable refresh may replace it; that lets newly
        # matured legacy fields land. A qualified prior is never replaced by one.
        admissible_status = sa.or_(
            new_status.in_(['complete', 'maturing', 'not_applicable']),
            sa.and_(new_status == 'unavailable',
                    sa.or_(old_status.is_(None), old_status == 'unavailable')))
        acceptable_payload = sa.and_(
            incoming.is_not(None), admissible_status,
            sa.or_(old_status.is_(None), old_status.notin_(['complete', 'not_applicable']),
                   new_status.in_(['complete', 'not_applicable'])),
            sa.or_(prior['event_id'].astext.is_(None),
                   prior['event_id'].astext == incoming['event_id'].astext),
            sa.or_(prior['basis_id'].astext.is_(None),
                   prior['basis_id'].astext == incoming['basis_id'].astext),
            sa.or_(prior['version'].astext.is_(None),
                   prior['version'].astext == incoming['version'].astext))
        # Compare actual instants, never lexicographic timezone spellings.
        prefix_guards = [
            sa.or_(prior['observation_ts'].astext.is_(None),
                sa.and_(incoming['observation_ts'].astext.is_not(None),
                    sa.cast(incoming['observation_ts'].astext,sa.DateTime(timezone=True)) >=
                    sa.cast(prior['observation_ts'].astext,sa.DateTime(timezone=True)))),
            sa.or_(prior['observed_steps'].astext.is_(None),
                sa.and_(incoming['observed_steps'].astext.is_not(None),
                    sa.cast(incoming['observed_steps'].astext,sa.Integer) >=
                    sa.cast(prior['observed_steps'].astext,sa.Integer)))]
        for metric in ('first_opposite_close','closing_gap_fill'):
            was_available = prior['per_metric'][metric]['available'].astext
            prefix_guards.append(sa.or_(was_available.is_(None),was_available != 'true',
                sa.and_(incoming['per_metric'][metric]['available'].astext == 'true',
                    prior[metric+'_step'].astext.is_not_distinct_from(incoming[metric+'_step'].astext),
                    prior[metric+'_date'].astext.is_not_distinct_from(incoming[metric+'_date'].astext))))
        conditions.append(sa.or_(prior.is_(None), sa.func.jsonb_typeof(prior) == 'null',
                                 sa.and_(acceptable_payload,*prefix_guards)))
        old_native = prior['per_metric']['native_classifier_inputs']['available'].astext
        new_native = incoming['per_metric']['native_classifier_inputs']['available'].astext
        conditions.append(sa.or_(old_native.is_(None), old_native != 'true', new_native == 'true'))
        statement = statement.on_conflict_do_update(
            index_elements=['ticker', 'fiscal_date_ending'],
            set_={name: excluded[name] for name in columns
                  if name not in ('ticker', 'fiscal_date_ending')},
            where=sa.and_(*conditions)).returning(table.c.ticker, table.c.fiscal_date_ending)
        with engine.begin() as conn:
            accepted = {(row.ticker, row.fiscal_date_ending)
                        for row in conn.execute(statement).all()}
            count += len(accepted)
            refused = [row for row in batch if (row['ticker'], row['fiscal_date_ending']) not in accepted]
            # Conflict-WHERE rows remain locked by ON CONFLICT; one batched
            # read in this same transaction identifies actual retained state.
            previous = {}
            if refused:
                keys=[(row['ticker'],row['fiscal_date_ending']) for row in refused]
                previous={(row['ticker'],row['fiscal_date_ending']):dict(row)
                    for row in conn.execute(sa.select(table).where(
                        sa.tuple_(table.c.ticker,table.c.fiscal_date_ending).in_(keys))).mappings()}
            receipt_events=[]
            for row in batch:
                key=(row['ticker'],row['fiscal_date_ending'])
                if key in accepted:
                    receipt_events.append(_event_receipt(row,'persistence',None,'upserted'))
                    p=row.get('daily_path_v1') or {}
                    if p.get('status')=='unavailable':
                        receipt_events.append(_event_receipt(row,'daily_path_v1',p.get('reason') or 'unavailable','unavailable'))
                    native=p.get('per_metric',{}).get('native_classifier_inputs',{})
                    if native and native.get('available') is not True:
                        receipt_events.append(_event_receipt(row,'native_classifier_inputs',native.get('reason') or 'unavailable','unavailable'))
                else:
                    receipt_events.extend(_retention_receipts(row,previous.get(key),columns))
        # Emit only after transaction commit, not a receipt for rolled-back work.
        _emit_event_receipts(receipt_events,receipt_sink)
    if count < len(records):
        log.warning('Retained %d prior reaction rows: incompatible identity or unavailable replacement',
                    len(records) - count)
    return count


def compute_local_reaction(*, event, daily, price_receipts, observation_ts, mode):
    """Admit explicit local completed bars, then invoke canonical reaction math.

    This returns a bounded reaction-only projection, not a history admission or
    classifier input. Source clocks for derived history still need their own
    field receipts. No SQL, source fetching, persistence or default timing.
    """
    import math
    from lib.earnings_reactions import (
        local_earnings_clock, local_source_admission, local_event_timing,
    )
    try:
        clock = local_earnings_clock(observation_ts)
        basis, schedule, index = local_event_timing(event, clock, mode)
        if local_earnings_clock(event['release_ts']) > clock:
            raise ValueError('event_not_released_at_cutoff')
        if not isinstance(daily, pd.DataFrame) or daily.empty or len(daily) > 120:
            raise ValueError('missing_or_oversize_local_daily')
        if not isinstance(price_receipts, dict):
            raise ValueError('missing_price_receipts')
        if daily['date'].duplicated().any():
            raise ValueError('duplicate_daily_session')
        frame = daily.copy().sort_values('date').reset_index(drop=True)
        labels = {stamp.date(): row for stamp, row in schedule.iterrows()}
        basis_ids = set()
        for _, row in frame.iterrows():
            label = row['date']
            if label not in labels:
                raise ValueError('non_exchange_daily_session')
            close = pd.Timestamp(labels[label]['market_close'])
            if close > clock:
                raise ValueError('daily_bar_not_complete_at_cutoff')
            receipt = price_receipts.get(label.isoformat())
            checked = local_source_admission(receipt, event['event_id'], clock, mode)
            observed = local_earnings_clock(checked['observed_at'])
            if observed < close:
                raise ValueError('daily_observed_before_completion')
            if not receipt.get('price_basis_id'):
                raise ValueError('missing_price_basis')
            basis_ids.add(receipt['price_basis_id'])
            prices = [row.get(name) for name in ('open', 'high', 'low', 'close')]
            if any(isinstance(v, bool) or not isinstance(v, (float, int)) or
                   not math.isfinite(v) or v <= 0 for v in prices):
                raise ValueError('invalid_local_ohlc')
            opening, high, low, closing = prices
            if high < max(opening, closing, low) or low > min(opening, closing):
                raise ValueError('incoherent_local_ohlc')
        if len(basis_ids) != 1:
            raise ValueError('incoherent_price_basis')
        # Reject gaps: canonical D+N is positional and must mean NYSE sessions.
        expected = [label for label in labels if frame.iloc[0]['date'] <= label <= frame.iloc[-1]['date']]
        if list(frame['date']) != expected:
            raise ValueError('missing_daily_session')
        eps = dict(event)
        eps['reported_date'] = date.fromisoformat(str(event['reported_date']))
        row = compute_reaction(eps, frame, basis)
        if row is None:
            raise ValueError('insufficient_surrounding_daily_bars')
        # Allowlist excludes all later-horizon/raw financial payload fields.
        safe = {name: row[name] for name in (
            'ticker', 'reported_date', 'fiscal_date_ending', 'reaction_basis',
            'reaction_gap_pct', 'reaction_anchor_price')}
        return {'available': True, 'row': safe, 'mode': mode,
                'historical_publication_verified': False}
    except (ValueError, KeyError, TypeError, IndexError) as exc:
        return {'available': False, 'reason': str(exc)}


if __name__ == '__main__':
    sys.exit(main())
