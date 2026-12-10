"""Tests for gcp/signal_monitor_eod_resolver.py — EOD reconciliation Cloud Run Job.

Track D audit § 2 / G.P0.10: ~1,209 historical alerts have exit_ts NULL
because the in-process exit-watcher in signal_monitor.py only resolves
positions while the SignalMonitor process is alive. EODResolver replays
exit logic against historical bars and resolves them to target_hit /
time_stop / rsi_extreme / eod_close.

These tests lock in the post-fix behaviour:
  1. Each exit reason fires correctly when the bar pattern triggers it
  2. Eod_close fallback fires when nothing else triggered before session
  3. RSI is computed once per (ticker, day) and cached (capacity calc)
  4. Skips gracefully when an intraday partition is missing
  5. _exit_return_pct matches lib/backtest.py / signal_monitor parity
"""
from __future__ import annotations

from datetime import datetime, timedelta
from unittest.mock import patch, MagicMock

import pandas as pd
import pytest


@pytest.fixture
def make_resolver():
    """Build an EODResolver with a stubbed DataLoader."""
    def _make(intraday_df=None):
        from gcp.signal_monitor_eod_resolver import EODResolver
        resolver = EODResolver()
        if intraday_df is not None:
            resolver.loader = MagicMock()
            resolver.loader.load_intraday.return_value = intraday_df
        return resolver
    return _make


def _intraday(rows):
    """Build a fake DataLoader.load_intraday frame: rows = [(ts, close), ...].

    The cases below are written in the resolver's own frame, naive UTC (the
    frame of alert_ts and exit_ts). The loader hands out naive Eastern wall
    clock, so each stamp is converted to that contract here."""
    from lib.eastern_time import utc_to_eastern_naive
    utc = pd.DatetimeIndex([pd.Timestamp(ts) for ts, _ in rows]).tz_localize('UTC')
    df = pd.DataFrame([
        {'Time': t, 'Open': c, 'High': c, 'Low': c, 'Close': c, 'Volume': 1_000_000}
        for t, (_, c) in zip(utc_to_eastern_naive(utc), rows)
    ])
    return df


# ── 1) _exit_return_pct parity with signal_monitor ────────────────────

def test_exit_return_pct_call_profit():
    from gcp.signal_monitor_eod_resolver import _exit_return_pct
    # +1% on a CALL: (101 - 100) / 100 * 100 = 1.0
    assert _exit_return_pct('CALL', 100.0, 101.0) == pytest.approx(1.0)


def test_exit_return_pct_put_profit():
    from gcp.signal_monitor_eod_resolver import _exit_return_pct
    # PUT profits when price drops: (100 - 99) / 100 * 100 = 1.0
    assert _exit_return_pct('PUT', 100.0, 99.0) == pytest.approx(1.0)


def test_exit_return_pct_call_loss():
    from gcp.signal_monitor_eod_resolver import _exit_return_pct
    assert _exit_return_pct('CALL', 100.0, 99.0) == pytest.approx(-1.0)


# ── 2) target_hit fires on the first bar that crosses the threshold ───

def test_resolve_one_target_hit_call(make_resolver):
    """A CALL position resolves to target_hit on the first bar at or above target.

    Constructed so target hits BEFORE RSI matures past 80 — a steady rise
    to RSI=100 in a few bars would correctly fire rsi_extreme first
    (matches SignalMonitor live behaviour). To isolate target_hit the
    series stays below target while RSI is still NaN, then jumps to target
    on a single bar."""
    bars = _intraday([
        ('2026-05-07 13:30', 100.0),  # alert bar — RSI NaN (no history)
        ('2026-05-07 13:31', 101.0),  # AT target — RSI still NaN-ish
    ])
    resolver = make_resolver(bars)

    alert = pd.Series({
        'ticker': 'SPY',
        'alert_ts': datetime(2026, 5, 7, 13, 30, 0),
        'alert_date': '2026-05-07',
        'direction': 'CALL',
        'price_at_signal': 100.0,
        'target_price': 101.0,
        'time_stop_minutes': 30,
    })
    res = resolver.resolve_one(alert)
    assert res is not None
    assert res['exit_reason'] == 'target_hit'
    assert res['exit_price'] == pytest.approx(101.0)
    assert res['exit_ts'] == datetime(2026, 5, 7, 13, 31, 0)
    assert res['exit_return_pct'] == pytest.approx(1.0)


def test_resolve_one_target_hit_put(make_resolver):
    """PUT resolves to target_hit when price falls AT or BELOW target.

    Same RSI-isolation reasoning as the CALL case — RSI of a single
    losing bar stays below 80 (and below put_rsi_exit threshold of 20
    via the `0 < rsi <= put_rsi_exit` guard) so target_hit wins."""
    bars = _intraday([
        ('2026-05-07 13:30', 100.0),
        ('2026-05-07 13:31', 99.0),  # AT target — fires here
    ])
    resolver = make_resolver(bars)
    alert = pd.Series({
        'ticker': 'SPY',
        'alert_ts': datetime(2026, 5, 7, 13, 30, 0),
        'alert_date': '2026-05-07',
        'direction': 'PUT',
        'price_at_signal': 100.0,
        'target_price': 99.0,
        'time_stop_minutes': 30,
    })
    res = resolver.resolve_one(alert)
    assert res['exit_reason'] == 'target_hit'
    assert res['exit_price'] == pytest.approx(99.0)


# ── 3) time_stop fires when no target hit and elapsed >= time_stop ────

def test_resolve_one_time_stop(make_resolver):
    """When neither target nor RSI fires, time_stop fires after the
    configured minutes have elapsed."""
    # Build 35 bars at 1-minute increments — price stays flat, never
    # hits target. RSI stays around 50 with flat prices so rsi_extreme
    # also never fires.
    base = datetime(2026, 5, 7, 13, 30, 0)
    rows = [(base + timedelta(minutes=i), 100.0) for i in range(35)]
    bars = _intraday(rows)
    resolver = make_resolver(bars)

    alert = pd.Series({
        'ticker': 'SPY',
        'alert_ts': base,
        'alert_date': '2026-05-07',
        'direction': 'CALL',
        'price_at_signal': 100.0,
        'target_price': 110.0,   # never reached
        'time_stop_minutes': 30,
    })
    res = resolver.resolve_one(alert)
    assert res is not None
    assert res['exit_reason'] == 'time_stop'
    # 30 minutes elapsed at 14:00; first bar with elapsed >= 30 wins
    assert res['exit_ts'] == datetime(2026, 5, 7, 14, 0, 0)


# ── 4) eod_close fallback when nothing fired before last bar ──────────

def test_resolve_one_eod_close_fallback(make_resolver):
    """If neither target/time_stop/RSI fires within the day's bars,
    fall back to eod_close at session close (16:00 ET)."""
    # 5 bars at perfectly flat price — RSI stays at 50 (or NaN with
    # only 5 bars vs period=14), target never reached, time_stop
    # never elapses. Forces the eod_close branch.
    bars = _intraday([
        ('2026-05-07 19:55', 100.0),
        ('2026-05-07 19:56', 100.0),
        ('2026-05-07 19:57', 100.0),
        ('2026-05-07 19:58', 100.0),
        ('2026-05-07 19:59', 100.0),
    ])
    resolver = make_resolver(bars)

    alert = pd.Series({
        'ticker': 'SPY',
        'alert_ts': datetime(2026, 5, 7, 19, 55, 0),
        'alert_date': '2026-05-07',
        'direction': 'CALL',
        'price_at_signal': 100.0,
        'target_price': 110.0,    # never reached
        'time_stop_minutes': 60,  # never elapses (only 4 min of bars)
    })
    res = resolver.resolve_one(alert)
    assert res is not None
    assert res['exit_reason'] == 'eod_close'
    # exit_ts = 16:00 ET = 20:00 UTC naive
    assert res['exit_ts'].hour == 20
    # Exit price comes from the day's last bar (100.0)
    assert res['exit_price'] == pytest.approx(100.0)


def test_resolve_one_eod_close_when_alert_after_last_bar(make_resolver):
    """Alert fires at 15:59 but AV's last logged bar is 15:58 — the
    forward window is empty. Must still resolve to eod_close, not None."""
    bars = _intraday([
        ('2026-05-07 19:55', 100.0),
        ('2026-05-07 19:56', 100.05),
        ('2026-05-07 19:57', 100.1),
        ('2026-05-07 19:58', 100.1),  # last logged bar
    ])
    resolver = make_resolver(bars)
    alert = pd.Series({
        'ticker': 'SPY',
        'alert_ts': datetime(2026, 5, 7, 19, 59, 0),  # AFTER last bar
        'alert_date': '2026-05-07',
        'direction': 'CALL',
        'price_at_signal': 100.1,
        'target_price': 110.0,
        'time_stop_minutes': 30,
    })
    res = resolver.resolve_one(alert)
    assert res is not None
    assert res['exit_reason'] == 'eod_close'


# ── 5) Missing intraday partition → skipped, not crashed ─────────────

def test_resolve_one_skips_when_intraday_empty(make_resolver):
    """A (ticker, day) with no intraday data returns None — caller logs
    + continues. Backfill robustness: one missing day shouldn't kill
    the batch."""
    resolver = make_resolver(pd.DataFrame())
    alert = pd.Series({
        'ticker': 'SPY',
        'alert_ts': datetime(2026, 5, 7, 13, 30, 0),
        'alert_date': '2026-05-07',
        'direction': 'CALL',
        'price_at_signal': 100.0,
        'target_price': 101.0,
        'time_stop_minutes': 30,
    })
    assert resolver.resolve_one(alert) is None


# ── 6) Per-day cache: load_intraday called once per (ticker, day) ─────

def test_intraday_cache_hits_once_per_ticker_day(make_resolver):
    """Two alerts on the same (ticker, alert_date) should trigger a
    single load_intraday call — capacity calc per CLAUDE.md §0."""
    bars = _intraday([
        ('2026-05-07 13:30', 100.0),
        ('2026-05-07 13:31', 101.0),  # target
    ])
    resolver = make_resolver(bars)
    alert_template = {
        'ticker': 'SPY',
        'alert_date': '2026-05-07',
        'direction': 'CALL',
        'price_at_signal': 100.0,
        'target_price': 101.0,
        'time_stop_minutes': 30,
    }
    a1 = pd.Series({**alert_template, 'alert_ts': datetime(2026, 5, 7, 13, 30, 0)})
    a2 = pd.Series({**alert_template, 'alert_ts': datetime(2026, 5, 7, 13, 30, 30)})

    resolver.resolve_one(a1)
    resolver.resolve_one(a2)
    assert resolver.loader.load_intraday.call_count == 1, (
        "Two alerts on same (SPY, 2026-05-07) MUST share one load_intraday call"
    )


# ── 6b) Codex P1: predicate must include today's session ─────────────

def test_find_open_alerts_predicate_uses_le_not_lt():
    """Codex P1 review on PR #319 (#3211892819): the original
    `alert_date < CURRENT_DATE` predicate skipped today's session
    because at the 16:30 ET / 20:30 UTC schedule, Postgres
    CURRENT_DATE IS the same calendar day as the alerts being
    reconciled. Lock in `alert_date <= CURRENT_DATE` so the daily
    EOD run actually closes its scheduled session."""
    from gcp.signal_monitor_eod_resolver import EODResolver
    from unittest.mock import patch
    resolver = EODResolver()
    with patch('gcp.database.is_cloud_sql_configured', return_value=True), \
         patch('gcp.database.query_to_dataframe', return_value=pd.DataFrame()) as mock_q:
        resolver.find_open_alerts()
    sql_arg = mock_q.call_args[0][0]
    # The fix: must be <= not <
    assert 'alert_date <= CURRENT_DATE' in sql_arg, (
        "predicate must use `alert_date <= CURRENT_DATE` so today's "
        "alerts are included in the daily EOD sweep; got SQL:\n" + sql_arg
    )
    assert 'alert_date < CURRENT_DATE' not in sql_arg, (
        "regression: `<` predicate excludes today's session entirely; "
        "Friday alerts would wait until Monday's run"
    )


# ── 6c) Codex P1: load_intraday gets a full-day range ────────────────

def test_load_day_passes_full_day_range_not_midnight_start():
    """Codex P1 review on PR #319 (#3211892821): passing `start_date`
    and `end_date` as the same bare date string produces a Postgres
    predicate `ts >= :start AND ts <= :end` where Postgres parses both
    as midnight start-of-day. With end_date='2026-05-07', `ts <=
    '2026-05-07'` excludes every market-hours bar (which all have
    ts > midnight). Lock in a full-day range — start at 00:00 of
    alert_date, end at 00:00 of next day — so market hours bars are
    captured."""
    from gcp.signal_monitor_eod_resolver import EODResolver
    from unittest.mock import MagicMock
    resolver = EODResolver()
    resolver.loader = MagicMock()
    resolver.loader.load_intraday.return_value = pd.DataFrame()
    # Trigger _load_day for (SPY, 2026-05-07)
    resolver._load_day('SPY', '2026-05-07')
    args, kwargs = resolver.loader.load_intraday.call_args
    start = kwargs.get('start_date') or (args[1] if len(args) > 1 else None)
    end = kwargs.get('end_date') or (args[2] if len(args) > 2 else None)
    assert start and end, f"load_intraday must receive both start and end; got args={args} kwargs={kwargs}"
    # start_date should resolve to midnight 5/7
    start_ts = pd.Timestamp(start)
    end_ts = pd.Timestamp(end)
    assert start_ts == pd.Timestamp('2026-05-07 00:00:00'), (
        f"start_date should be 5/7 midnight, got {start_ts}"
    )
    # end_date must be STRICTLY AFTER 5/7 midnight to capture market bars
    assert end_ts > pd.Timestamp('2026-05-07 00:00:00'), (
        f"end_date must be after 5/7 00:00:00 to capture market bars; "
        f"got {end_ts} which would match zero bars (Codex P1 regression)"
    )
    # end should cover at least through end-of-day (16:00 ET = 20:00 UTC).
    # The fix uses next-day midnight (5/8 00:00:00) which trivially covers it.
    assert end_ts >= pd.Timestamp('2026-05-07 20:00:00'), (
        f"end_date should cover through session close; got {end_ts}"
    )


# ── 7) RSI extreme fires on a CALL when RSI >= call_rsi_exit ──────────

def test_resolve_one_rsi_extreme_call(make_resolver):
    """A CALL position should resolve to rsi_extreme when RSI crosses
    the call_rsi_exit threshold (default 80) BEFORE target_hit."""
    # Construct a steady-rise series — RSI matures to 100 within a
    # couple bars. Target is set unreachably high so target_hit doesn't
    # pre-empt rsi_extreme.
    base = datetime(2026, 5, 7, 13, 30, 0)
    closes = [100.0]
    for _ in range(30):
        closes.append(closes[-1] + 0.5)   # steady gains → RSI → 100
    rows = [(base + timedelta(minutes=i), c) for i, c in enumerate(closes)]
    bars = _intraday(rows)
    resolver = make_resolver(bars)
    alert = pd.Series({
        'ticker': 'SPY',
        'alert_ts': base,
        'alert_date': '2026-05-07',
        'direction': 'CALL',
        'price_at_signal': 100.0,
        'target_price': 200.0,    # never reached — out of the way
        'time_stop_minutes': 999, # never elapses — out of the way
    })
    res = resolver.resolve_one(alert)
    assert res is not None
    assert res['exit_reason'] == 'rsi_extreme', (
        f"steady-rise CALL must trip RSI>=80 before any other reason; got {res['exit_reason']}"
    )


# ── 5b) persist mirrors resolutions onto the trades table ─────────────
#
# Forensics (.superpowers/sdd/p-exit-writing-forensics.md): the resolver
# wrote exits ONLY to signal_alerts, leaving the matching trades rows
# permanently open. These tests pin the forward-fix mirror write.

def _mock_persist_engine(rowcounts):
    conn = MagicMock()
    conn.execute.side_effect = [MagicMock(rowcount=rc) for rc in rowcounts]
    engine = MagicMock()
    engine.begin.return_value.__enter__.return_value = conn
    engine.begin.return_value.__exit__.return_value = False
    return engine, conn


def _resolution():
    return {
        'ticker': 'SPY',
        'alert_ts': datetime(2026, 5, 7, 13, 30, 0),
        'exit_ts': datetime(2026, 5, 7, 13, 31, 0),
        'exit_reason': 'target_hit',
        'exit_price': 101.0,
        'exit_return_pct': 1.0,
    }


def test_persist_mirrors_exit_to_trades_with_equal_values(make_resolver):
    """persist() must UPDATE signal_alerts AND trades in one transaction,
    matching trades on (ticker, entry_time == alert_ts) with the same
    exit values, and still return the signal_alerts rowcount."""
    resolver = make_resolver()
    engine, conn = _mock_persist_engine([1, 1])
    with patch('gcp.database.get_engine', return_value=engine):
        n = resolver.persist(_resolution())

    assert n == 1, "persist() must keep returning the signal_alerts rowcount"
    assert conn.execute.call_count == 2
    alert_stmt, alert_params = conn.execute.call_args_list[0].args
    trade_stmt, trade_params = conn.execute.call_args_list[1].args
    assert 'UPDATE signal_alerts' in str(alert_stmt)
    assert 'UPDATE trades' in str(trade_stmt)

    res = _resolution()
    assert trade_params['ticker'] == res['ticker']
    assert trade_params['entry_time'] == res['alert_ts'], \
        "trades row is matched on entry_time == signal_alerts.alert_ts"
    for params in (alert_params, trade_params):
        assert params['exit_ts'] == res['exit_ts']
        assert params['reason'] == res['exit_reason']
        assert params['price'] == pytest.approx(res['exit_price'])
        assert params['ret'] == pytest.approx(res['exit_return_pct'])


def test_persist_trades_update_is_idempotent_guarded(make_resolver):
    """The trades mirror must carry `exit_time IS NULL` — re-running a
    resolution converges; a real exit is never silently overwritten."""
    resolver = make_resolver()
    engine, conn = _mock_persist_engine([1, 1])
    with patch('gcp.database.get_engine', return_value=engine):
        resolver.persist(_resolution())
    trade_stmt = str(conn.execute.call_args_list[1].args[0])
    assert 'exit_time IS NULL' in trade_stmt


def test_persist_warns_when_no_trades_row_matches(make_resolver, caplog):
    """Rowcount 0 on the trades mirror → WARNING (Rule 3.7), and the
    signal_alerts resolution still counts (returns alerts rowcount)."""
    import logging
    resolver = make_resolver()
    engine, conn = _mock_persist_engine([1, 0])
    with patch('gcp.database.get_engine', return_value=engine), \
         caplog.at_level(logging.WARNING,
                         logger='gcp.signal_monitor_eod_resolver'):
        n = resolver.persist(_resolution())
    assert n == 1, "alerts resolution must survive a missing trades row"
    warnings = [r for r in caplog.records
                if r.levelno >= logging.WARNING and 'trades' in r.getMessage()]
    assert warnings, \
        "missing/already-closed trades row MUST warn, not silently no-op"


# ── 6) build_digest_embed — EOD Discord summary ───────────────────────

def _resolved(ticker, direction, reason, ret):
    return {'ticker': ticker, 'direction': direction,
            'exit_reason': reason, 'exit_return_pct': ret}


def test_build_digest_embed_basic_summary():
    from gcp.signal_monitor_eod_resolver import EODResolver
    exits = [
        _resolved('SPY', 'CALL', 'target_hit', 2.5),
        _resolved('IWM', 'PUT', 'time_stop', -1.0),
        _resolved('QQQ', 'CALL', 'eod_close', 0.5),
    ]
    embed = EODResolver.build_digest_embed(exits, since=None)
    assert embed['title'] == 'EOD Signal Resolution'
    desc = embed['description']
    assert 'Resolved **3** post-close exits' in desc
    # by-reason summary, sorted
    assert '1 eod_close' in desc and '1 target_hit' in desc and '1 time_stop' in desc
    # net = 2.5 - 1.0 + 0.5 = 2.0, avg = 0.667, wins = 2/3
    assert 'Win rate 2/3' in desc
    assert 'net +2.00%' in desc
    # net positive → green
    assert embed['color'] == 0x2ecc71


def test_build_digest_embed_net_negative_is_red():
    from gcp.signal_monitor_eod_resolver import EODResolver
    exits = [_resolved('SPY', 'CALL', 'time_stop', -3.0),
             _resolved('IWM', 'PUT', 'eod_close', 1.0)]
    embed = EODResolver.build_digest_embed(exits, since=None)
    assert embed['color'] == 0xe74c3c
    assert 'net -2.00%' in embed['description']


def test_build_digest_embed_caps_list_at_25():
    from gcp.signal_monitor_eod_resolver import EODResolver
    # 30 exits — list capped at 25, overflow line shown
    exits = [_resolved(f'T{i}', 'CALL', 'target_hit', float(i)) for i in range(1, 31)]
    embed = EODResolver.build_digest_embed(exits, since=None)
    desc = embed['description']
    assert 'Resolved **30** post-close exits' in desc
    assert '_…and 5 more_' in desc
    # ranked by |return| desc — biggest mover (T30, +30%) must appear
    assert '**T30**' in desc


def test_build_digest_embed_since_in_description():
    from gcp.signal_monitor_eod_resolver import EODResolver
    embed = EODResolver.build_digest_embed(
        [_resolved('SPY', 'CALL', 'target_hit', 1.0)], since='2026-04-01')
    assert '(since 2026-04-01)' in embed['description']


def test_post_digest_noop_without_webhook(make_resolver):
    """_post_digest must not raise / not POST when webhook is unset."""
    resolver = make_resolver()
    resolver.webhook_url = None
    with patch('gcp.signal_monitor_eod_resolver.requests.post') as post:
        resolver._post_digest([_resolved('SPY', 'CALL', 'target_hit', 1.0)], None)
    post.assert_not_called()


def test_post_digest_noop_with_no_exits(make_resolver):
    """Empty resolution batch → no Discord post even with a webhook set."""
    resolver = make_resolver()
    resolver.webhook_url = 'https://discord.com/api/webhooks/x/y'
    with patch('gcp.signal_monitor_eod_resolver.requests.post') as post:
        resolver._post_digest([], None)
    post.assert_not_called()


# ── 8) same-day skip vs stale skip — issue #740 ────────────────────────
#
# `av-intraday-nightly` (21:00 ET) writes a calendar day's own intraday
# partition hours AFTER this resolver's 16:30 ET schedule. A same-day
# alert still open at 16:30 ET therefore ALWAYS hits an empty
# `_load_day` — expected, self-heals tomorrow — and must NOT be treated
# the same as a genuinely stale (prior-day) gap that should hard-fail.
# But per the Codex review on PR #745, that exemption must NOT apply
# blindly: (P1) it must not mask a genuine Cloud SQL read failure, and
# (P2) it must not apply past tonight's ingestion cutoff.

class _FrozenNow:
    """Stand-in for the `datetime` name inside the resolver module.
    Only `.now()` is exercised on this path — both alerts below skip via
    an empty intraday partition before any other datetime method
    (`combine`, `fromisoformat`) is touched."""
    _NOW = datetime(2026, 7, 14, 16, 30, 0)

    @classmethod
    def now(cls, tz=None):
        return cls._NOW.replace(tzinfo=tz) if tz else cls._NOW


def _open_alert(ticker, alert_date):
    return {
        'ticker': ticker,
        'alert_ts': pd.Timestamp(f'{alert_date} 15:55:00'),
        'alert_date': alert_date,
        'direction': 'CALL',
        'price_at_signal': 100.0,
        'target_price': 110.0,
        'time_stop_minutes': 30,
    }


def _read_path_healthy_side_effect(ticker, start_date=None, end_date=None):
    """Simulate a healthy Cloud SQL read path: the specific (short,
    <=1 day) same-day partition query is empty (not ingested yet), but
    the wider trailing control-check window finds real data."""
    span = pd.Timestamp(end_date) - pd.Timestamp(start_date)
    if span <= pd.Timedelta(days=1):
        return pd.DataFrame()
    return _intraday([('2026-07-13 15:55:00', 100.0)])


def _read_path_unhealthy_side_effect(ticker, start_date=None, end_date=None):
    """Simulate a broken Cloud SQL read path: EVERY query comes back
    empty, including the trailing control-check window that should
    already be fully ingested — indistinguishable from "not ingested
    yet" without the control check added in PR #745."""
    return pd.DataFrame()


def test_run_same_day_skip_is_not_stale(make_resolver):
    """A skip for TODAY's own alert_date, with a healthy read path
    confirmed via the control query, must not count toward
    skipped_stale — it self-heals on tomorrow's run, so the job must
    not hard-fail."""
    resolver = make_resolver(pd.DataFrame())
    resolver.loader.load_intraday.side_effect = _read_path_healthy_side_effect
    resolver.find_open_alerts = MagicMock(
        return_value=pd.DataFrame([_open_alert('QQQ', '2026-07-14')])
    )
    with patch('gcp.signal_monitor_eod_resolver.datetime', _FrozenNow):
        summary = resolver.run()

    assert summary['skipped'] == 1
    assert summary['skipped_stale'] == 0, (
        "same-day skip is expected (today's partition isn't fetched "
        "until 21:00 ET) and the read path is confirmed healthy — must "
        "not be classified as stale"
    )


def test_run_prior_day_skip_is_stale(make_resolver):
    """A skip for a PRIOR alert_date (data had a full night to land and
    still didn't) is a genuine gap and must count toward skipped_stale
    so the job hard-fails and pages."""
    resolver = make_resolver(pd.DataFrame())
    resolver.find_open_alerts = MagicMock(
        return_value=pd.DataFrame([_open_alert('QQQ', '2026-07-10')])
    )
    with patch('gcp.signal_monitor_eod_resolver.datetime', _FrozenNow):
        summary = resolver.run()

    assert summary['skipped'] == 1
    assert summary['skipped_stale'] == 1, (
        "a prior-day skip already had a full night for data to land — "
        "this is a genuine gap and must hard-fail"
    )


def test_run_same_day_skip_is_stale_when_read_path_unhealthy(make_resolver):
    """Codex P1: a same-day skip must NOT be exempted if the control
    query — probing a trailing window that should already be fully
    ingested — is ALSO empty. `_query_cloud_sql` swallows real Cloud SQL
    errors (auth/connection/schema) into an empty DataFrame, so without
    this check a live outage on today's date would silently page nobody."""
    resolver = make_resolver(pd.DataFrame())
    resolver.loader.load_intraday.side_effect = _read_path_unhealthy_side_effect
    resolver.find_open_alerts = MagicMock(
        return_value=pd.DataFrame([_open_alert('QQQ', '2026-07-14')])
    )
    with patch('gcp.signal_monitor_eod_resolver.datetime', _FrozenNow):
        summary = resolver.run()

    assert summary['skipped'] == 1
    assert summary['skipped_stale'] == 1, (
        "the control query came back empty too — the read path itself "
        "looks broken, not just 'not ingested yet' — must hard-fail"
    )


def test_run_same_day_skip_is_stale_past_ingestion_cutoff(make_resolver):
    """Codex P2: the same-day exemption must not apply for the entire ET
    calendar day. Once tonight's av-intraday-nightly (21:00 ET) should
    already have run, a same-day skip is a real gap too, even if a
    healthy-read-path control query would otherwise pass."""
    resolver = make_resolver(pd.DataFrame())
    resolver.loader.load_intraday.side_effect = _read_path_healthy_side_effect
    resolver.find_open_alerts = MagicMock(
        return_value=pd.DataFrame([_open_alert('QQQ', '2026-07-14')])
    )

    class _FrozenNowLate(_FrozenNow):
        _NOW = datetime(2026, 7, 14, 22, 0, 0)  # after the 21:00 ET cutoff

    with patch('gcp.signal_monitor_eod_resolver.datetime', _FrozenNowLate):
        summary = resolver.run()

    assert summary['skipped'] == 1
    assert summary['skipped_stale'] == 1, (
        "tonight's nightly fetch should already have run by 22:00 ET — "
        "a same-day skip at this hour is a real gap, not the expected "
        "pre-ingestion race"
    )


def test_run_mixed_skips_only_counts_stale_as_stale(make_resolver):
    """One same-day skip (healthy read path) + one stale skip →
    skipped=2, skipped_stale=1."""
    resolver = make_resolver(pd.DataFrame())
    resolver.loader.load_intraday.side_effect = _read_path_healthy_side_effect
    resolver.find_open_alerts = MagicMock(
        return_value=pd.DataFrame([
            _open_alert('QQQ', '2026-07-14'),
            _open_alert('IWM', '2026-07-09'),
        ])
    )
    with patch('gcp.signal_monitor_eod_resolver.datetime', _FrozenNow):
        summary = resolver.run()

    assert summary['skipped'] == 2
    assert summary['skipped_stale'] == 1


# ── only live alerts are resolved, only live rows are written ───────────

def test_find_open_alerts_reads_live_alerts_only():
    """Internal review of #1022 (trade-reader round): production carries
    23 replay-tagged alerts (run_kind='replay', persisted by
    scripts/replay_signal_monitor.py --persist). They have exit_ts NULL,
    so the sweep resolved them, wrote their exits onto signal_alerts AND
    onto the live trades row with the same (ticker, entry_time), and put
    them in the Discord digest as real exits."""
    from gcp.signal_monitor_eod_resolver import EODResolver
    from unittest.mock import patch
    resolver = EODResolver()
    with patch('gcp.database.is_cloud_sql_configured', return_value=True), \
         patch('gcp.database.query_to_dataframe', return_value=pd.DataFrame()) as mock_q:
        resolver.find_open_alerts()
    assert "run_kind = 'live'" in mock_q.call_args[0][0]


def test_persist_updates_live_rows_only(make_resolver):
    resolver = make_resolver()
    engine, conn = _mock_persist_engine([1, 1])
    with patch('gcp.database.get_engine', return_value=engine):
        resolver.persist(_resolution())
    alert_stmt = " ".join(str(conn.execute.call_args_list[0].args[0]).split())
    trade_stmt = " ".join(str(conn.execute.call_args_list[1].args[0]).split())
    assert "AND run_kind = 'live'" in alert_stmt, alert_stmt
    assert "AND run_kind = 'live'" in trade_stmt, trade_stmt


# ── Codex P1 on #1185: the loader's clock is Eastern ─────────────────────────


def test_eastern_loader_bars_line_up_with_a_utc_alert(make_resolver):
    """DataLoader.load_intraday returns naive Eastern. The 09:31 ET bar is
    13:31Z (EDT), one minute after a 13:30Z alert, and it hits the target."""
    bars = pd.DataFrame([
        {'Time': pd.Timestamp('2026-05-07 09:30'), 'Open': 100.0, 'High': 100.0,
         'Low': 100.0, 'Close': 100.0, 'Volume': 1},
        {'Time': pd.Timestamp('2026-05-07 09:31'), 'Open': 101.0, 'High': 101.0,
         'Low': 101.0, 'Close': 101.0, 'Volume': 1},
    ])
    resolver = make_resolver(intraday_df=bars)
    alert = pd.Series({
        'ticker': 'SPY', 'alert_ts': pd.Timestamp('2026-05-07 13:30'),
        'alert_date': '2026-05-07', 'direction': 'CALL', 'price_at_signal': 100.0,
        'target_price': 101.0, 'time_stop_minutes': 30,
    })
    r = resolver.resolve_one(alert)
    assert r['exit_reason'] == 'target_hit'
    assert pd.Timestamp(r['exit_ts']) == pd.Timestamp('2026-05-07 13:31')


# ── The walk ends at the session close (FEAT-DATA-001) ────────────────────────
#
# Each case hands resolve_one a whole day through _load_day and stubs no loader
# method. Times in the names are Eastern; alert_ts and exit_ts are naive UTC.


def _session_frame(resolver, day, first_et, last_et, closes=None):
    """One bar a minute from *first_et* to *last_et* Eastern on *day*, shaped as
    _load_day shapes a day: a naive UTC index and the RSI over all of it.

    The close is 100.00 on even minutes and 100.02 on odd ones, so the RSI
    settles near 50 after the first bars; *closes* overrides by "HH:MM"
    Eastern."""
    from datetime import date as _date, time as _time
    from lib.eastern_time import eastern_bounds_utc
    from lib.indicators import calculate_rsi

    start, end = eastern_bounds_utc(
        _date.fromisoformat(day), _time.fromisoformat(first_et), _time.fromisoformat(last_et))
    index = pd.date_range(start, end, freq='1min')
    eastern = index.tz_convert('America/New_York')
    overrides = closes or {}
    close = [
        overrides.get(f'{t.hour:02d}:{t.minute:02d}', 100.02 if t.minute % 2 else 100.0)
        for t in eastern
    ]
    frame = pd.DataFrame(
        {'Open': close, 'High': close, 'Low': close, 'Close': close, 'Volume': 1000},
        index=index.tz_convert(None))
    frame.index.name = 'Time'
    frame[resolver.indicator_cfg.rsi_col] = calculate_rsi(
        frame['Close'], resolver.indicator_cfg.rsi_period)
    return frame


def _resolve_on(frame_args, alert_fields):
    from gcp.signal_monitor_eod_resolver import EODResolver
    resolver = EODResolver()
    resolver.loader = None  # no case here may reach the loader
    frame = _session_frame(resolver, *frame_args[:3], closes=frame_args[3] if len(frame_args) > 3 else None)
    alert = pd.Series({
        'ticker': 'SPY', 'alert_date': frame_args[0], 'price_at_signal': 100.0,
        'target_price': 110.0, **alert_fields,
    })
    with patch.object(EODResolver, '_load_day', return_value=frame):
        return resolver.resolve_one(alert)


def test_a_late_call_resolves_to_eod_close():
    """Fired at 15:50 with a 30-minute stop: the stop would elapse at 16:20,
    after the close, so the exit is the close."""
    res = _resolve_on(
        ('2026-10-06', '09:30', '19:59'),
        {'alert_ts': datetime(2026, 10, 6, 19, 50, 0), 'direction': 'CALL',
         'time_stop_minutes': 30})
    assert res['exit_reason'] == 'eod_close'
    assert res['exit_ts'] == datetime(2026, 10, 6, 20, 0)
    assert res['exit_price'] == 100.02


def test_a_target_only_after_hours_is_not_an_exit():
    """Only the 19:59 after-hours print reaches the target."""
    res = _resolve_on(
        ('2026-10-06', '09:30', '19:59', {'19:59': 111.0}),
        {'alert_ts': datetime(2026, 10, 6, 19, 50, 0), 'direction': 'CALL',
         'time_stop_minutes': 600})
    assert res['exit_reason'] == 'eod_close'
    assert res['exit_ts'] == datetime(2026, 10, 6, 20, 0)
    assert res['exit_price'] == 100.02


def test_premarket_bars_alone_do_not_resolve():
    """Bars from 04:00 to 07:37 only: a PUT fired at 09:50 has no session bar."""
    res = _resolve_on(
        ('2026-10-06', '04:00', '07:37'),
        {'alert_ts': datetime(2026, 10, 6, 13, 50, 9), 'direction': 'PUT',
         'target_price': 90.0, 'time_stop_minutes': 30})
    assert res is None


def test_bars_that_stop_early_do_not_resolve():
    """Bars stop at 15:40 and nothing triggered: the close is not known."""
    res = _resolve_on(
        ('2026-10-06', '09:30', '15:40'),
        {'alert_ts': datetime(2026, 10, 6, 19, 30, 7), 'direction': 'CALL',
         'time_stop_minutes': 600})
    assert res is None


def test_a_half_day_ends_at_one():
    """2026-11-27 closes at 13:00 Eastern; the 13:10 print is after it."""
    res = _resolve_on(
        ('2026-11-27', '09:30', '16:30', {'13:10': 111.0}),
        {'alert_ts': datetime(2026, 11, 27, 17, 50, 7), 'direction': 'CALL',
         'time_stop_minutes': 600})
    assert res['exit_reason'] == 'eod_close'
    assert res['exit_ts'] == datetime(2026, 11, 27, 18, 0)
    assert res['exit_price'] == 100.02


def test_the_five_minute_rule_at_its_boundary():
    late_call = {'alert_ts': datetime(2026, 10, 6, 19, 30, 7), 'direction': 'CALL',
                 'time_stop_minutes': 600}

    reaches = _resolve_on(('2026-10-06', '09:30', '15:55'), late_call)
    assert reaches['exit_reason'] == 'eod_close'
    assert reaches['exit_ts'] == datetime(2026, 10, 6, 20, 0)
    assert reaches['exit_price'] == 100.02  # the 15:55 close

    assert _resolve_on(('2026-10-06', '09:30', '15:54'), late_call) is None

    # A trigger on a stored bar is an exit on an incomplete day too.
    hit = _resolve_on(('2026-10-06', '09:30', '15:40', {'15:35': 110.5}), late_call)
    assert hit['exit_reason'] == 'target_hit'
    assert hit['exit_ts'] == datetime(2026, 10, 6, 19, 35)
    assert hit['exit_price'] == 110.5


def test_an_alert_at_or_after_the_close_is_not_resolved():
    """The live monitor keeps 16:00 as its close, so on a half day it can fire
    after 13:00. No bar before the close can price that alert's exit: an
    eod_close at 13:00 would take the 12:59 close, from before the entry."""
    half_day = _resolve_on(
        ('2026-11-27', '09:30', '16:30'),
        {'alert_ts': datetime(2026, 11, 27, 18, 30, 7), 'direction': 'CALL',
         'time_stop_minutes': 30})
    assert half_day is None

    at_the_close = _resolve_on(
        ('2026-10-06', '09:30', '19:59'),
        {'alert_ts': datetime(2026, 10, 6, 20, 0, 0), 'direction': 'CALL',
         'time_stop_minutes': 30})
    assert at_the_close is None

    # Fired in the last minute of a full session: still the close, with the
    # 15:59 bar's close.
    last_minute = _resolve_on(
        ('2026-10-06', '09:30', '19:59'),
        {'alert_ts': datetime(2026, 10, 6, 19, 59, 7), 'direction': 'CALL',
         'time_stop_minutes': 30})
    assert last_minute['exit_reason'] == 'eod_close'
    assert last_minute['exit_ts'] == datetime(2026, 10, 6, 20, 0)
    assert last_minute['exit_price'] == 100.02


def test_the_scheduled_run_writes_nothing_for_an_alert_after_the_close(caplog):
    """The alert of the case above, open on the next business day: the run
    writes no exit for it, counts it stale (the job exits 1) and logs why."""
    import logging
    from datetime import date as _date

    from gcp.signal_monitor_eod_resolver import EODResolver

    resolver = EODResolver()
    resolver.loader = None  # the run may not reach the loader
    frame = _session_frame(resolver, '2026-11-27', '09:30', '16:30')
    late = {'ticker': 'SPY', 'alert_ts': pd.Timestamp('2026-11-27 18:30:07'),
            'alert_date': _date(2026, 11, 27), 'direction': 'CALL',
            'price_at_signal': 100.0, 'target_price': 110.0, 'time_stop_minutes': 30}
    resolver.find_open_alerts = MagicMock(return_value=pd.DataFrame([late]))
    resolver.persist = MagicMock(return_value=1)
    resolver._post_digest = MagicMock()

    class _NextBusinessDay(_FrozenNow):
        _NOW = datetime(2026, 11, 30, 16, 30, 0)

    with patch.object(EODResolver, '_load_day', return_value=frame), \
         patch('gcp.signal_monitor_eod_resolver.datetime', _NextBusinessDay), \
         caplog.at_level(logging.WARNING):
        summary = resolver.run()

    resolver.persist.assert_not_called()
    assert summary['resolved'] == 0
    assert summary['skipped'] == 1
    assert summary['skipped_stale'] == 1
    resolver._post_digest.assert_called_once_with([], None)
    warned = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert any('SPY' in m and '2026-11-27 18:30:07' in m and 'session close' in m
               for m in warned), warned


# ── One exit policy with the live monitor (FEAT-SIGNAL-001 replayable signal
#    exits, done_when item 3) ─────────────────────────────────────────────────
# Spec: docs/superpowers/specs/2026-12-02-feat-signal-001-replayable-signal-exits.md
# (Design 3). _detect_exit returns lib.signal_exits.exit_reason's answer, the
# walk starts after the alert's own minute, and eod_close is
# lib.signal_exits.eod_close. Two behaviours change, each pinned below: a
# stored RSI of exactly 0.0 exits a PUT, and an alert stamped on a whole
# minute is not exited on its own fire bar.


def _bare_resolver():
    from gcp.signal_monitor_eod_resolver import EODResolver
    resolver = EODResolver()
    resolver.loader = None      # no case below may reach the loader
    return resolver


def _rsi_bar(resolver, close, rsi):
    return pd.Series({'Close': close, resolver.indicator_cfg.rsi_col: rsi})


def test_detect_exit_returns_the_shared_policys_answer():
    resolver = _bare_resolver()
    for answer in ('target_hit', 'time_stop', 'rsi_extreme', 'fixed_horizon', None):
        with patch('lib.signal_exits.exit_reason', return_value=answer) as policy:
            got = resolver._detect_exit(_rsi_bar(resolver, 100.4, 61.5), 12.0, 'CALL', 101.0, 30)
        assert got == answer
        policy.assert_called_once_with('CALL', 100.4, 61.5, 12.0, 101.0, 30, resolver.exit_cfg)


def test_a_stored_rsi_of_exactly_zero_exits_a_put_as_in_the_live_monitor():
    """Changed with the shared policy. The resolver read a missing RSI as 0
    and so had to refuse every PUT exit at 0 (`0 < rsi`); a real 0.0, fourteen
    losing bars, is the most extreme reading a PUT can have and the live
    monitor exits on it (test_check_exits_put_rsi_extreme_with_a_real_zero_rsi_fires)."""
    resolver = _bare_resolver()
    assert resolver._detect_exit(_rsi_bar(resolver, 100.0, 0.0), 5.0, 'PUT', 90.0, 30) == 'rsi_extreme'

    from gcp.signal_monitor import SignalMonitor
    monitor = SignalMonitor()
    monitor.webhook_url = ""
    monitor._open_position('QQQ', datetime.now() - timedelta(minutes=5), 'PUT',
                           100.0, 90.0, 30, 4.0, 'medium', 0.5)
    with patch.object(monitor, '_fire_exit_alert') as fire, patch.object(monitor, '_persist_exit'):
        monitor._check_exits('QQQ', _rsi_bar(resolver, 100.0, 0.0), 100.0)
    assert fire.call_args[0][2] == 'rsi_extreme'


@pytest.mark.parametrize("direction, target", [('CALL', 110.0), ('PUT', 90.0)])
def test_a_missing_rsi_exits_nothing(direction, target):
    """None reaches the policy, never 0: a bar with no RSI cannot be an RSI exit."""
    resolver = _bare_resolver()
    rsi_col = resolver.indicator_cfg.rsi_col
    for bar in (pd.Series({'Close': 100.0, rsi_col: float('nan')}),
                pd.Series({'Close': 100.0, rsi_col: None}),
                pd.Series({'Close': 100.0})):
        assert resolver._detect_exit(bar, 5.0, direction, target, 30) is None
        with patch('lib.signal_exits.exit_reason', return_value=None) as policy:
            resolver._detect_exit(bar, 5.0, direction, target, 30)
        assert policy.call_args[0][2] is None


def _resolve_frame(frame, alert_fields):
    from gcp.signal_monitor_eod_resolver import EODResolver
    resolver = _bare_resolver()
    alert = pd.Series({'ticker': 'SPY', 'alert_date': '2026-10-06', 'direction': 'CALL',
                       'price_at_signal': 100.0, 'target_price': 110.0,
                       'time_stop_minutes': 30, **alert_fields})
    walked = []
    real = EODResolver._detect_exit

    def _recording(self, bar, elapsed_min, *args):
        walked.append((bar.name, elapsed_min))
        return real(self, bar, elapsed_min, *args)

    with patch.object(EODResolver, '_detect_exit', _recording):
        return resolver.resolve_one(alert, bars=frame), walked


def test_the_walk_leaves_out_the_fire_bar_of_an_alert_stamped_on_the_minute():
    """Changed with the shared policy. A replay row carries its fire bar's own
    minute as alert_ts. The monitor never checks an exit on the bar that
    fired, so neither does the resolver: the 10:00 bar is at the target and is
    not the exit; the 10:03 bar is."""
    resolver = _bare_resolver()
    frame = _session_frame(resolver, '2026-10-06', '09:30', '15:59',
                           closes={'10:00': 110.5, '10:03': 110.2})
    res, walked = _resolve_frame(frame, {'alert_ts': datetime(2026, 10, 6, 14, 0, 0)})
    assert walked[0] == (pd.Timestamp('2026-10-06 14:01'), 1.0)
    assert res['exit_reason'] == 'target_hit'
    assert res['exit_ts'] == datetime(2026, 10, 6, 14, 3)
    assert res['exit_price'] == 110.2


@pytest.mark.parametrize("seconds, microseconds", [(0, 1), (7, 0), (59, 999999)])
def test_the_walk_of_an_alert_inside_a_minute_covers_the_bars_it_covers_on_main(seconds, microseconds):
    """A live alert_ts carries seconds. On main the walk took the bars at or
    after alert_ts; the bars after the alert's own minute are the same set,
    and the minutes elapsed are still measured from alert_ts itself."""
    resolver = _bare_resolver()
    frame = _session_frame(resolver, '2026-10-06', '09:30', '15:59')
    alert_ts = datetime(2026, 10, 6, 14, 0, seconds, microseconds)
    res, walked = _resolve_frame(frame, {'alert_ts': alert_ts, 'time_stop_minutes': 3})
    session = frame[frame.index < pd.Timestamp('2026-10-06 20:00')]
    on_main = list(session[session.index >= pd.Timestamp(alert_ts)].index[:len(walked)])
    assert [ts for ts, _ in walked] == on_main
    assert walked[0][0] == pd.Timestamp('2026-10-06 14:01')
    assert walked[0][1] == pytest.approx((60 - seconds - microseconds / 1e6) / 60.0)
    assert res['exit_reason'] == 'time_stop'
    # 3 minutes from 14:00:ss is first reached by the 14:04 bar when ss > 0.
    assert res['exit_ts'] == datetime(2026, 10, 6, 14, 4)


def test_an_alert_in_the_last_minute_on_the_minute_still_closes_at_the_close():
    """Nothing is left to walk after a 15:59:00 alert; the fallback prices the
    close at the 15:59 bar, as it does for an alert after the last bar."""
    resolver = _bare_resolver()
    frame = _session_frame(resolver, '2026-10-06', '09:30', '15:59')
    res, walked = _resolve_frame(frame, {'alert_ts': datetime(2026, 10, 6, 19, 59, 0)})
    assert walked == []
    assert res['exit_reason'] == 'eod_close'
    assert res['exit_ts'] == datetime(2026, 10, 6, 20, 0)
    assert res['exit_price'] == 100.02


def test_the_eod_close_rule_is_the_shared_one_and_gives_the_values_it_gave():
    from lib import signal_exits
    from gcp import signal_monitor_eod_resolver as module
    resolver = _bare_resolver()
    frame = _session_frame(resolver, '2026-10-06', '09:30', '15:57')
    alert = {'alert_ts': datetime(2026, 10, 6, 19, 30, 7), 'time_stop_minutes': 600}
    close = datetime(2026, 10, 6, 20, 0)

    assert module.EOD_CLOSE_REACH is signal_exits.EOD_CLOSE_REACH
    with patch('lib.signal_exits.eod_close', wraps=signal_exits.eod_close) as rule:
        res, _walked = _resolve_frame(frame, alert)
    rule.assert_called_once_with(pd.Timestamp('2026-10-06 19:57'), 100.02, close)
    assert res == {'ticker': 'SPY', 'alert_ts': alert['alert_ts'], 'exit_ts': close,
                   'exit_reason': 'eod_close', 'exit_price': 100.02,
                   'exit_return_pct': pytest.approx(0.02)}
    assert type(res['exit_ts']) is datetime

    # When the rule says the close is not known, nothing is resolved.
    with patch('lib.signal_exits.eod_close', return_value=None):
        res, _walked = _resolve_frame(frame, alert)
    assert res is None


def test_the_resolvers_return_percent_is_the_shared_one():
    from lib import signal_exits
    from gcp.signal_monitor_eod_resolver import _exit_return_pct
    for direction in ('CALL', 'PUT'):
        assert _exit_return_pct(direction, 512.4, 510.05) == signal_exits.exit_return_pct(
            direction, 512.4, 510.05)
