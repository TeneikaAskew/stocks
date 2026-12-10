"""Tests for the REPLAY_PERSIST mode added in feat/replay-persist-mode.

The mode addresses two limitations of the existing hermetic replay:

  1. Cloud Run logs truncate the per-fire JSON output at ~85 records,
     blocking analysis that needs full per-fire detail.
  2. The hermetic replay processes 24-hour bars (~1,200/day) while live
     signal-monitor only runs RTH (~390 bars/day). Fire counts aren't
     comparable.

REPLAY_PERSIST=true / --persist:
  - Filters bars to RTH only (9:30-16:00 ET)
  - Persists captured fires to signal_alerts with run_kind='replay'
    and replay_id=<UUID> per execution, each row with the entry terms
    production computes and the replay's exit (FEAT-SIGNAL-001 replayable
    signal exits; the separate simulate_exit walk is gone)

Tests below verify each piece independently. Integration with Cloud SQL
is mocked so the suite stays hermetic.
"""
from __future__ import annotations

import sys
from datetime import datetime, time, timezone
from unittest.mock import MagicMock

import pandas as pd
import pytest


# ── filter_to_rth — the RTH-only filter ──────────────────────────


def test_filter_to_rth_keeps_only_market_hours():
    """9:30 AM ET = 13:30 UTC (during EDT). Bars at 9:00 ET and 16:30 ET
    should be filtered out."""
    from scripts.replay_signal_monitor import filter_to_rth
    times = pd.to_datetime([
        '2026-05-06T13:00:00',  # 9:00 ET — premarket
        '2026-05-06T13:30:00',  # 9:30 ET — RTH open
        '2026-05-06T14:00:00',  # 10:00 ET — RTH
        '2026-05-06T19:59:00',  # 15:59 ET — last RTH min
        '2026-05-06T20:00:00',  # 16:00 ET — after-hours start
        '2026-05-06T20:30:00',  # 16:30 ET — after-hours
    ], utc=True)
    bars = pd.DataFrame({
        'Time': times,
        'Open': [1] * 6, 'High': [1] * 6, 'Low': [1] * 6, 'Close': [1] * 6,
        'Volume': [1] * 6,
    })
    rth = filter_to_rth(bars)
    # Should keep 9:30, 10:00, 15:59 — drop 9:00, 16:00, 16:30
    assert len(rth) == 3
    et = rth['Time'].dt.tz_convert('America/New_York').dt.time.tolist()
    assert all(t >= time(9, 30) for t in et)
    assert all(t < time(16, 0) for t in et)


def test_filter_to_rth_handles_naive_timestamps():
    """If 'Time' lacks tz info, treat as UTC."""
    from scripts.replay_signal_monitor import filter_to_rth
    bars = pd.DataFrame({
        'Time': pd.to_datetime(['2026-05-06T14:00:00']),  # naive UTC, 10:00 ET
        'Open': [1], 'High': [1], 'Low': [1], 'Close': [1], 'Volume': [1],
    })
    rth = filter_to_rth(bars)
    assert len(rth) == 1


def test_filter_to_rth_handles_empty_df():
    from scripts.replay_signal_monitor import filter_to_rth
    out = filter_to_rth(pd.DataFrame())
    assert out.empty


def test_filter_to_rth_handles_dst_transition():
    """November 1 2026 falls back from EDT (UTC-4) to EST (UTC-5).
    9:30 ET on Nov 5 (EST) = 14:30 UTC (not 13:30 like during EDT)."""
    from scripts.replay_signal_monitor import filter_to_rth
    times = pd.to_datetime([
        '2026-11-05T14:30:00',  # 9:30 EST — keep
        '2026-11-05T13:30:00',  # 8:30 EST — drop (premarket)
    ], utc=True)
    bars = pd.DataFrame({
        'Time': times,
        'Open': [1] * 2, 'High': [1] * 2, 'Low': [1] * 2, 'Close': [1] * 2,
        'Volume': [1] * 2,
    })
    rth = filter_to_rth(bars)
    assert len(rth) == 1
    et_hour = rth['Time'].dt.tz_convert('America/New_York').dt.time.iloc[0]
    assert et_hour == time(9, 30)


# ── persist_fire_to_signal_alerts — write-path integration ───────


def test_persist_fire_calls_insert_with_run_kind_replay():
    """Verify the INSERT is called with run_kind='replay' and replay_id."""
    from scripts.replay_signal_monitor import persist_fire_to_signal_alerts, FireRecord
    fire = FireRecord(
        timestamp=pd.Timestamp('2026-05-06T14:00:00', tz='UTC'),
        ticker='SPY', direction='CALL',
        base_score=3, total_score=4.0,
        timeframe_tag='30m', expected_hold_min=60,
        strategy_agreement=None, conditions_met=['rsi_oversold'],
        embed_title='test',
    )
    engine = MagicMock()
    conn = MagicMock()
    engine.begin.return_value.__enter__.return_value = conn
    replay_id = '12345678-1234-5678-9012-123456789012'
    persist_fire_to_signal_alerts(fire, MagicMock(), engine, replay_id)
    # The conn.execute call should have been made
    assert conn.execute.called
    # Inspect the params dict (second positional arg)
    call_args = conn.execute.call_args
    params = call_args[0][1]
    assert params['ticker'] == 'SPY'
    assert params['direction'] == 'CALL'
    assert params['replay_id'] == replay_id
    # The SQL string contains run_kind='replay' baked in (not a param)


def test_persist_fire_strength_label_is_the_fires_own_production_label():
    """The stored strength_label is the label production gave the fire, for
    scores on each side of the production thresholds (RiskConfig
    score_thresholds 4, 5 and 6), never a 'replay-' label of the replay's
    own."""
    from lib.config import get_signal_strength_label, load_config
    from scripts.replay_signal_monitor import persist_fire_to_signal_alerts, FireRecord
    risk = load_config().risk
    stored = {}
    for score in (1.5, 4.0, 4.25, 5.0, 5.5, 6.0, 6.5):
        label = get_signal_strength_label(score, risk)
        fire = FireRecord(
            timestamp=pd.Timestamp('2026-05-06T14:00:00', tz='UTC'),
            ticker='SPY', direction='CALL',
            base_score=int(score), total_score=score,
            timeframe_tag='30m', expected_hold_min=60,
            strategy_agreement=None, conditions_met=[],
            embed_title='test',
            strength=label,
        )
        engine = MagicMock()
        conn = MagicMock()
        engine.begin.return_value.__enter__.return_value = conn
        persist_fire_to_signal_alerts(fire, MagicMock(), engine, 'test-id')
        params = conn.execute.call_args[0][1]
        assert params['strength'] == label, \
            f"score {score} is production's {label!r}, stored {params['strength']!r}"
        stored[score] = params['strength']
    assert stored == {1.5: 'weak', 4.0: 'weak', 4.25: 'medium', 5.0: 'medium',
                      5.5: 'strong', 6.0: 'strong', 6.5: 'perfect'}


def test_persist_writes_null_for_what_a_fire_does_not_carry():
    """A fire built without entry terms or an exit (a caller of
    persist_fire_to_signal_alerts that is not the replay) is written with NULL
    in each of those columns and open: no 0, no default label, no size of 1.0
    standing in for a value nobody computed."""
    from scripts.replay_signal_monitor import persist_fire_to_signal_alerts, FireRecord
    fire = FireRecord(
        timestamp=pd.Timestamp('2026-05-06T14:00:00', tz='UTC'),
        ticker='SPY', direction='CALL',
        base_score=3, total_score=4.0,
        timeframe_tag='30m', expected_hold_min=60,
        strategy_agreement=None, conditions_met=['rsi_oversold'],
        embed_title='test',
    )
    engine = MagicMock()
    conn = MagicMock()
    engine.begin.return_value.__enter__.return_value = conn
    persist_fire_to_signal_alerts(fire, MagicMock(), engine, 'test-id')
    params = conn.execute.call_args[0][1]
    for name in ('price_at_signal', 'target_price', 'time_stop', 'size', 'strength',
                 'exit_ts', 'exit_reason', 'exit_price', 'exit_return_pct'):
        assert params[name] is None, f"{name} was written as {params[name]!r}"
    assert params['is_open'] is True


# ── --persist writes the replay's real entry terms and its exit ──


def _replay_main(monkeypatch, argv):
    """`main` over one synthetic last hour of 2026-11-04 (quiet, bars to
    15:50 ET), hermetic, with two scripted entries: a PUT of 15:10, which
    reaches its 35 minute time stop on the 15:45 bar, and a CALL of 15:45,
    still open when the bars stop ten minutes before the close. Returns the
    engine `main` was handed, the fires it persisted and the bars."""
    import requests

    import gcp.database as database
    import gcp.signal_monitor as signal_monitor_module
    import scripts.replay_signal_monitor as rsm
    from gcp.signal_monitor import SignalMonitor
    from lib.strategies.catalyst_proximity import EMPTY_CONTEXT
    from tests.lib.misprint_fixtures import to_monitor_frame
    from tests.scripts.test_replay_exits import NO_BRIEF, quiet

    frame = to_monitor_frame(quiet('2026-11-04', "14:30", "15:51"))
    entries = {"15:10": "PUT", "15:45": "CALL"}

    def _scripted(self, latest, last_price, ticker):
        direction = entries.get(self._now(signal_monitor_module._ET).strftime('%H:%M'))
        if direction is None:
            return None, None
        return {'direction': direction, 'base_score': 4,
                'conditions_met': ['scripted_entry']}, None

    def _no_post(*args, **kwargs):
        raise AssertionError("requests.post called in a hermetic replay")

    engine = MagicMock()
    engine.begin.return_value.__enter__.return_value.execute.return_value = MagicMock(rowcount=1)
    monkeypatch.delenv('REPLAY_PERSIST', raising=False)
    monkeypatch.setenv('INSIGHT_GATE_MODE', 'disabled')
    monkeypatch.setattr(requests, 'post', _no_post)
    monkeypatch.setattr(database, 'get_engine', lambda: engine)
    monkeypatch.setattr(rsm, 'load_intraday_for_replay',
                        lambda engine, ticker, start, end: frame.copy())
    monkeypatch.setattr(signal_monitor_module, 'get_catalyst_context',
                        lambda ticker, as_of: EMPTY_CONTEXT.copy())
    monkeypatch.setattr(SignalMonitor, '_resolve_brief_bias', lambda self, ticker: dict(NO_BRIEF))
    monkeypatch.setattr(SignalMonitor, '_volume_baseline', lambda self, ticker: {})
    monkeypatch.setattr(SignalMonitor, 'refresh_level_map', lambda self, ticker: None)
    monkeypatch.setattr(SignalMonitor, '_evaluate_strategies_for_bar', _scripted)
    persisted = []
    persist = rsm.persist_fire_to_signal_alerts
    monkeypatch.setattr(rsm, 'persist_fire_to_signal_alerts',
                        lambda fire, *rest: (persisted.append(fire), persist(fire, *rest))[1])

    assert rsm.main(['--date', '2026-11-04', '--tickers', 'SPY', *argv]) == 0
    return engine, persisted, frame


def test_persist_writes_the_entry_terms_production_computes_and_the_replays_exit(monkeypatch, capsys):
    from lib.config import get_position_size, get_signal_strength_label, load_config
    engine, persisted, frame = _replay_main(monkeypatch, ['--persist'])
    capsys.readouterr()

    conn = engine.begin.return_value.__enter__.return_value
    assert conn.execute.call_count == len(persisted) == 2
    sql_text = str(conn.execute.call_args_list[0][0][0])
    for column in ('price_at_signal', 'target_price', 'time_stop_minutes', 'position_size',
                   'strength_label', 'exit_ts', 'exit_reason', 'exit_price',
                   'exit_return_pct', 'is_open'):
        assert column in sql_text, f"{column} missing from the INSERT column list"
    assert "'replay'" in sql_text

    close_at = dict(zip(frame['Time'], frame['Close']))
    risk, exit_cfg = load_config().risk, load_config().exit
    rows = [call[0][1] for call in conn.execute.call_args_list]
    for fire, row in zip(persisted, rows):
        price = close_at[fire.timestamp]
        assert row['alert_ts'] == fire.timestamp.to_pydatetime()
        # The entry terms production computes: the fire bar's close, the
        # target and time stop of SignalMonitor._exit_terms (the configured
        # terms of the direction; no override row is readable here), the
        # production size and label of the fire's score.
        assert row['price_at_signal'] == price
        if fire.direction == 'CALL':
            assert row['target_price'] == price * (1 + exit_cfg.call_target)
            assert row['time_stop'] == exit_cfg.call_time_stop == 30
        else:
            assert row['target_price'] == price * (1 - exit_cfg.put_target)
            assert row['time_stop'] == exit_cfg.put_time_stop == 35
        assert row['size'] == get_position_size(fire.total_score, risk)
        assert row['strength'] == get_signal_strength_label(fire.total_score, risk)
        # None of the placeholders the replay wrote before: the 0.5 percent
        # target, the 'replay-' label, the size of 1.0.
        assert abs(row['target_price'] / price - 1) != pytest.approx(0.005)
        assert not str(row['strength']).startswith('replay-')
        assert row['size'] != 1.0

    resolved, unresolved = rows
    # Nor expected_hold_min standing in for the time stop: the PUT's stop is
    # its 35 minutes, where the placeholder was the timeframe's hold.
    assert persisted[0].expected_hold_min is not None
    assert resolved['time_stop'] != persisted[0].expected_hold_min
    stop_bar = pd.Timestamp('2026-11-04 15:45', tz='America/New_York').tz_convert('UTC')
    assert resolved['exit_ts'] == stop_bar.to_pydatetime()
    assert resolved['exit_reason'] == 'time_stop'
    assert resolved['exit_price'] == close_at[stop_bar]
    assert resolved['exit_return_pct'] == pytest.approx(
        (resolved['price_at_signal'] - close_at[stop_bar]) / resolved['price_at_signal'] * 100.0)
    assert resolved['exit_return_pct'] != 0.0
    assert resolved['is_open'] is False
    assert (persisted[0].exit_reason, persisted[0].exit_unresolved) == ('time_stop', None)

    assert [unresolved[k] for k in ('exit_ts', 'exit_reason', 'exit_price', 'exit_return_pct')] == [None] * 4
    assert unresolved['is_open'] is True
    assert (persisted[1].exit_reason, persisted[1].exit_unresolved) == (None, 'bars_stop_early')


def test_without_persist_no_statement_reaches_the_engine(monkeypatch, capsys):
    engine, persisted, _ = _replay_main(monkeypatch, [])
    out = capsys.readouterr().out
    assert persisted == []
    assert engine.mock_calls == [], "a replay without --persist touched the engine"
    # The same two fires were replayed; only the write is gone.
    assert "SPY     81        2" in out
    assert "time_stop=1" in out and "none (bars_stop_early)=1" in out


# ── --persist CLI flag + REPLAY_PERSIST env var ─────────────────


def test_persist_cli_flag_recognised(monkeypatch):
    """--persist sets args.persist=True."""
    from scripts.replay_signal_monitor import parse_args
    args = parse_args(['--ticker', 'SPY', '--date', '2026-05-06', '--persist'])
    assert args.persist is True


def test_persist_default_false(monkeypatch):
    """Without --persist, the default is hermetic mode."""
    from scripts.replay_signal_monitor import parse_args
    args = parse_args(['--ticker', 'SPY', '--date', '2026-05-06'])
    assert args.persist is False


# ── premarket warm-up parity (#1022) ─────────────────────────────────


def _two_day_bars():
    """Two ET sessions, each with premarket bars then RTH bars."""
    import pandas as pd

    rows = []
    for day in ("2026-09-02", "2026-09-03"):
        # 40 premarket minutes ending 09:29, then 40 RTH minutes from 09:30.
        pre = pd.date_range(f"{day} 08:50", periods=40, freq="1min", tz="America/New_York")
        rth = pd.date_range(f"{day} 09:30", periods=40, freq="1min", tz="America/New_York")
        for ts in list(pre) + list(rth):
            rows.append({"Time": ts.tz_convert("UTC"), "Open": 100.0, "High": 100.5,
                         "Low": 99.5, "Close": 100.2, "Volume": 1000})
    return pd.DataFrame(rows)


def test_a_persisted_session_is_evaluated_with_its_own_premarket_warm_up():
    """A persisted replay dropped premarket bars before they reached the
    window, so each session began at 09:30 with nothing in it and
    evaluate_ticker suppressed every bar until min_bars_for_signals (30)
    RTH bars existed — roughly 09:30 to 09:59 missing from every day
    (Codex on #1022).

    Live does not start empty: run_loop's first in-hours fetch asks for
    `extended_hours=true, outputsize=compact`, so at 09:30 the window
    already holds ~100 of that day's premarket bars and the open is
    evaluable. Filtering to RTH is right for what FIRES and wrong for what
    the window HOLDS; the two are now separate."""
    from unittest.mock import MagicMock

    from scripts.replay_signal_monitor import replay_ticker

    monitor = MagicMock()
    monitor.replay_clock_ts = None
    windows = {}
    seen_eval_times = []

    def _update(ticker, bar):
        import pandas as pd
        windows[ticker] = pd.concat([windows.get(ticker, pd.DataFrame()), bar])

    def _now(tz=None):
        return monitor.replay_clock_ts.tz_convert("America/New_York")

    def _evaluate(ticker):
        seen_eval_times.append((monitor.replay_clock_ts, len(windows[ticker])))

    def _reset(ticker):
        import pandas as pd
        windows[ticker] = pd.DataFrame()

    monitor.update_window.side_effect = _update
    monitor.evaluate_ticker.side_effect = _evaluate
    monitor.reset_session_state.side_effect = _reset
    monitor._now.side_effect = _now

    bars = _two_day_bars()
    replay_ticker(monitor, "IWM", bars, [], evaluate_rth_only=True)

    et = [t.tz_convert("America/New_York") for t, _ in seen_eval_times]
    assert et, "nothing was evaluated"
    assert all(t.time() >= __import__("datetime").time(9, 30) for t in et), \
        "premarket bars must not be evaluated; only the window sees them"

    # Day 2's FIRST evaluated bar must already have its own premarket
    # history behind it, the way live does.
    day2 = [(t, n) for t, n in seen_eval_times
            if t.tz_convert("America/New_York").date().isoformat() == "2026-09-03"]
    assert day2, "day 2 was never evaluated"
    first_ts, first_len = day2[0]
    assert first_ts.tz_convert("America/New_York").time() == __import__("datetime").time(9, 30)
    assert first_len >= 30, (
        "day 2's open was evaluated with %d bars in the window; live has that "
        "day's premarket behind it, so the open is not blind" % first_len)


def _session_bars(day, pre_n, rth_n, post_n=0):
    import pandas as pd
    rows = []
    if pre_n:
        pre = pd.date_range(end=f"{day} 09:29", periods=pre_n, freq="1min",
                            tz="America/New_York")
        rows += list(pre)
    if rth_n:
        rows += list(pd.date_range(f"{day} 09:30", periods=rth_n, freq="1min",
                                   tz="America/New_York"))
    if post_n:
        rows += list(pd.date_range(f"{day} 16:00", periods=post_n, freq="1min",
                                   tz="America/New_York"))
    return pd.DataFrame([{"Time": t.tz_convert("UTC"), "Open": 100.0, "High": 100.5,
                          "Low": 99.5, "Close": 100.2, "Volume": 1000} for t in rows])


def test_the_warm_up_is_capped_at_the_live_fetch_size():
    """Feeding every bar since Eastern midnight warms the open with up to
    `rolling_window_bars` (200) bars, but live's first in-hours fetch is
    `outputsize=compact` — at most 100 points — so cumulative VWAP and the
    seeded EMA/MACD values differ enough to change fires (Codex on #1022).

    Parity means the same warm-up SIZE, not merely a non-empty one. Bars
    after 16:00 are dropped for the same reason: run_loop stops fetching at
    the close, so they never enter the live window either."""
    import pandas as pd

    from scripts.replay_signal_monitor import trim_to_live_window_scope

    bars = pd.concat([
        _session_bars("2026-09-02", pre_n=300, rth_n=20, post_n=15),
        _session_bars("2026-09-03", pre_n=300, rth_n=20, post_n=15),
    ], ignore_index=True)

    out = trim_to_live_window_scope(bars, warmup_bars=100)
    et = out["Time"].dt.tz_convert("America/New_York")
    for day in ("2026-09-02", "2026-09-03"):
        same = et[et.dt.date.astype(str) == day]
        pre = same[same.dt.time < __import__("datetime").time(9, 30)]
        rth = same[(same.dt.time >= __import__("datetime").time(9, 30))
                   & (same.dt.time < __import__("datetime").time(16, 0))]
        post = same[same.dt.time >= __import__("datetime").time(16, 0)]
        assert len(pre) == 100, f"{day}: {len(pre)} warm-up bars, live has at most 100"
        assert len(rth) == 20, f"{day}: RTH bars must not be trimmed"
        assert len(post) == 0, f"{day}: post-close bars never enter the live window"
    assert out["Time"].is_monotonic_increasing


def test_the_limit_counts_bars_that_are_actually_evaluated():
    """`--limit N` selected from the Eastern-midnight query before the
    RTH-only gate, so on a ticker with N or more premarket bars every
    selected bar was warm-up and the replay evaluated NOTHING (Codex on
    #1022). Before the warm-up change, persist mode filtered to RTH first,
    so the limit counted evaluated bars. It counts them again."""
    from scripts.replay_signal_monitor import limit_to_evaluated_bars, filter_to_rth

    bars = _session_bars("2026-09-02", pre_n=120, rth_n=50)
    out = limit_to_evaluated_bars(bars, 10)
    assert len(filter_to_rth(out)) == 10, (
        "the limit must count RTH bars; got %d" % len(filter_to_rth(out)))
    assert len(out) > 10, "the warm-up before those bars must be kept"


def test_the_limit_is_a_no_op_when_there_are_fewer_rth_bars():
    from scripts.replay_signal_monitor import limit_to_evaluated_bars

    bars = _session_bars("2026-09-02", pre_n=10, rth_n=5)
    assert len(limit_to_evaluated_bars(bars, 50)) == len(bars)
    assert len(limit_to_evaluated_bars(bars, None)) == len(bars)


def test_the_trim_and_the_limit_compose_across_sessions():
    """The two run in sequence in persist mode, so their interaction is a
    third thing to get right: the limit's cutoff can land inside a session
    whose warm-up the trim has already reduced.

    What must hold: the trim never removes a bar the limit then needs, and
    the limit never leaves an evaluated bar without its warm-up."""
    import pandas as pd

    from scripts.replay_signal_monitor import (
        filter_to_rth, limit_to_evaluated_bars, trim_to_live_window_scope,
    )

    bars = pd.concat([
        _session_bars("2026-09-02", pre_n=250, rth_n=30),
        _session_bars("2026-09-03", pre_n=250, rth_n=30),
    ], ignore_index=True)

    # 45 evaluated bars: all 30 of day 1 and the first 15 of day 2.
    out = limit_to_evaluated_bars(trim_to_live_window_scope(bars, warmup_bars=100), 45)
    et = out["Time"].dt.tz_convert("America/New_York")
    rth = filter_to_rth(out)
    assert len(rth) == 45, len(rth)

    day2 = et[et.dt.date.astype(str) == "2026-09-03"]
    day2_pre = day2[day2.dt.time < __import__("datetime").time(9, 30)]
    assert len(day2_pre) == 100, (
        "day 2's evaluated bars must keep their full warm-up; got %d" % len(day2_pre))
    day1 = et[et.dt.date.astype(str) == "2026-09-02"]
    assert len(day1[day1.dt.time < __import__("datetime").time(9, 30)]) == 100


def test_the_live_window_scope_is_not_gated_on_where_output_goes():
    """The parity work was reachable only with `--persist`, and no
    documented invocation passes it: CLAUDE.md 3.6's canonical command is
    `--date ... --tickers ...`, the signal-monitor job wrapper never adds
    the flag when it forwards REPLAY_DATE, and the resolve-issue workflow
    explicitly runs `env -u REPLAY_PERSIST` to stay hermetic.

    So the same date produced two different fire counts depending on a flag
    whose documented job is where rows are written. The simulation must not
    depend on its destination: the scope is unconditional and `--persist`
    only decides whether signal_alerts is written."""
    import inspect

    from scripts import replay_signal_monitor as mod

    src = inspect.getsource(mod.main)
    assert "evaluate_rth_only=persist_mode" not in src, (
        "evaluation scope must not be gated on the persistence flag")
    assert "trim_to_live_window_scope(bars)" in src
    # The trim must not sit inside a persist-only branch.
    trim_line = next(l for l in src.splitlines() if "trim_to_live_window_scope(bars)" in l)
    indent = len(trim_line) - len(trim_line.lstrip())
    for line in src.splitlines():
        if "if persist_mode:" in line:
            assert len(line) - len(line.lstrip()) >= indent, (
                "the trim is inside a persist-only branch")


def test_the_warm_up_matches_the_live_fetch_exactly():
    """`outputsize=compact` returns the last 100 points INCLUDING the bar
    being fetched, so at the 09:30 poll live holds at most 99 premarket
    bars, not 100. Measured on a shared price path, the extra bar moved
    Price_vs_VWAP by 5.9e-4 percentage points at the open."""
    from scripts.replay_signal_monitor import _LIVE_WARMUP_BARS

    assert _LIVE_WARMUP_BARS == 99, (
        "live's 100 points include the 09:30 bar itself")


def test_the_warm_up_never_reaches_the_mis_framed_overnight_band():
    """`market_data_intraday` holds two time conventions (CLAUDE.md 3.9),
    and the ET-as-UTC rows land at labelled 00:00-03:59 ET where no US
    equity bar can exist. Measured on SPY 2026-09-02 the 100-bar warm-up
    stops at 07:50 ET and does not reach them, but that margin depends on
    the ticker-date having enough genuine premarket bars. The floor makes
    it unconditional."""
    import pandas as pd

    from scripts.replay_signal_monitor import trim_to_live_window_scope

    ghosts = pd.date_range("2026-09-02 00:00", periods=200, freq="1min",
                           tz="America/New_York")
    real_pre = pd.date_range("2026-09-02 08:00", periods=30, freq="1min",
                             tz="America/New_York")
    rth = pd.date_range("2026-09-02 09:30", periods=10, freq="1min",
                        tz="America/New_York")
    bars = pd.DataFrame([{"Time": t.tz_convert("UTC"), "Open": 1.0, "High": 1.0,
                          "Low": 1.0, "Close": 1.0, "Volume": 1}
                         for t in list(ghosts) + list(real_pre) + list(rth)])

    out = trim_to_live_window_scope(bars, warmup_bars=99)
    et = out["Time"].dt.tz_convert("America/New_York")
    assert (et.dt.time >= __import__("datetime").time(4, 0)).all(), (
        "no bar before 04:00 ET may be used as warm-up; those are the "
        "mis-framed rows from the second write convention")
    assert len(out) == 40, len(out)


def test_a_bar_with_no_time_is_not_evaluated():
    """A missing `Time` silently disables VWAP in lib/indicators, which is
    the 5/6 V2 harness failure. `_is_rth` returned True for such a bar, so
    it would have been scored with VWAP quietly off. Skip instead."""
    import pandas as pd

    from scripts.replay_signal_monitor import _is_rth

    assert _is_rth(pd.DataFrame([{"Close": 1.0}])) is False


def test_the_true_utc_session_is_kept_and_the_duplicate_block_dropped():
    """The frame is raw stamps from `market_data_intraday`, not ET.

    Codex read the ET conversion here as unsafe because that table holds two
    write conventions (CLAUDE.md 3.9): if a raw 09:30 stamp meant 09:30 ET,
    converting it would push the opening bell to 05:30 and drop it, and the
    replay would score the afternoon instead. Production says otherwise —
    the volume proves which stamp is the bell. SPY 2026-09-02:

        raw 09:30  close 759.93   volume        606   <- premarket
        raw 13:30  close 762.005  volume    383,770   <- the opening bell
        raw 20:00  close 765.05   volume     99,559   <- the closing auction

    and across 2015-2026, of 9,731 ticker-days on SPY/IWM/QQQ the
    peak-volume minute lands in the true-UTC open or close window on
    essentially all of them and on the ET-as-UTC OPEN window on **zero**.
    The RTH block is true UTC, so converting it is right.

    The one genuinely ET-framed population is the raw 04:00-07:59 block,
    which under true UTC would be 00:00-03:59 ET where no US equity bar
    exists. It is a byte-identical duplicate of the true-UTC premarket four
    hours later — measured on the same day, raw 04:00 and raw 08:00 carry
    the same close (760.999) and the same volume (25,669), as do 04:30/08:30,
    05:00/09:00, 06:00/10:00, 07:00/11:00 and 07:59/11:59. `_PREMARKET_FLOOR`
    is what excludes it, and this test pins both halves at once."""
    import pandas as pd

    from scripts.replay_signal_monitor import trim_to_live_window_scope

    def raw(t, close, vol):
        return {"Time": pd.Timestamp(f"2026-09-02 {t}", tz="UTC"), "Open": close,
                "High": close, "Low": close, "Close": close, "Volume": vol}

    # Prices move minute to minute, as they do in the table. A frame where
    # every bar carries identical OHLCV is not a market, and it would make
    # each bar a byte-identical twin of the one an offset later, which is the
    # signature `_et_as_utc_restamps` reads.
    rows = []
    # The ET-as-UTC duplicate block, raw 04:00-07:59.
    rows += [raw(f"{h:02d}:{m:02d}", 100.0 + (h * 60 + m) * 0.01, 25669)
             for h in range(4, 8) for m in range(60)]
    # The true-UTC extended session, raw 08:00-23:59 = 04:00-19:59 ET.
    rows += [raw(f"{h:02d}:{m:02d}", 200.0 + (h * 60 + m) * 0.01, 1000)
             for h in range(8, 24) for m in range(60)]
    bars = pd.DataFrame(rows)

    out = trim_to_live_window_scope(bars, warmup_bars=99)
    kept = out["Time"].dt.strftime("%H:%M").tolist()

    # The opening bell is raw 13:30 and it survives.
    assert "13:30" in kept, "the true-UTC opening bell must be evaluated"
    # The closing bar under `< 16:00 ET` is raw 19:59.
    assert "19:59" in kept and "20:00" not in kept, kept[-3:]
    # Not one bar of the duplicate block survives.
    assert not [k for k in kept if k < "08:00"], (
        "the ET-as-UTC duplicate block must be dropped whole: %s"
        % [k for k in kept if k < "08:00"])
    # 390 RTH bars (raw 13:30-19:59) plus the 99-bar warm-up in front.
    assert len(out) == 390 + 99, len(out)
    assert kept[0] == "11:51", (
        "the warm-up must be the 99 bars immediately before the bell: %s" % kept[0])


def _floor():
    from scripts.replay_signal_monitor import _PREMARKET_FLOOR
    return _PREMARKET_FLOOR


def _et_as_utc_copy(row_time):
    """Where an ET-as-UTC write of ``row_time`` lands as a raw stamp.

    The writer stores Eastern wall-clock naively as UTC, so the copy's raw
    stamp is the true instant minus one Eastern UTC offset: 4h under EDT,
    5h under EST.
    """
    et = row_time.tz_convert("America/New_York")
    return row_time + et.utcoffset()


def test_an_rth_bar_restamped_as_premarket_is_not_used_as_warm_up():
    """The 04:00 ET floor drops the CONTIGUOUS mis-framed band and no more.

    A second, smaller ET-as-UTC population sits ABOVE the floor, inside the
    warm-up the trim keeps. Measured on production over 2026-08-01..09-05,
    in the ET 07:45-09:29 zone the 99-bar warm-up actually reaches:

        ticker  bars in zone  identical +4h twin  sessions
        IWM           2625            80          21 of 25
        QQQ           2625             0           0 of 25
        SPY           2625             0           0 of 25

    They are RTH bars wearing a premarket stamp, not thin premarket ticks.
    Same window, IWM, duplicated vs genuine bars in that zone:

        is_dup      n   median volume   median 1-min move
        False    2545             812               $0.040
        True       80          19,400               $1.045

    $1.045 in one minute on a ~$290 instrument is 0.36%, twenty-six times
    the genuine median. `_add_vwap` cumsums within the raw date and the kept
    band is one raw date, so those bars enter the same VWAP group as the
    session they precede and displace `Price_vs_VWAP` at the open, which
    `above_vwap`/`below_vwap` read as a strict sign test.

    An earlier version of this file asserted the ET-framed population was
    only the raw 04:00-07:59 band. That was wrong, and the floor alone is
    not sufficient (internal replay-integrity review of #1022).
    """
    import pandas as pd

    from scripts.replay_signal_monitor import trim_to_live_window_scope

    def bar(t, close, vol):
        return {"Time": t, "Open": close, "High": close, "Low": close,
                "Close": close, "Volume": vol}

    rows = []
    # A genuine premarket ramp, ET 06:00-09:29: thin, smooth.
    pre = pd.date_range("2026-09-02 06:00", "2026-09-02 09:29", freq="1min",
                        tz="America/New_York")
    for i, t in enumerate(pre):
        rows.append(bar(t.tz_convert("UTC"), 290.0 + i * 0.001, 800))
    # RTH, ET 09:30-15:59.
    rth = pd.date_range("2026-09-02 09:30", "2026-09-02 15:59", freq="1min",
                        tz="America/New_York")
    for i, t in enumerate(rth):
        rows.append(bar(t.tz_convert("UTC"), 295.0 + i * 0.01, 19400))
    # Three of those RTH bars written a second time under the ET-as-UTC
    # convention, which lands them inside the last-99 warm-up zone.
    # Offsets chosen so the copy lands inside the LAST 99 premarket bars
    # (ET 07:51-09:29), which is the zone the warm-up actually keeps; a copy
    # further back would be dropped by the cap and prove nothing. Source ET
    # 11:55 / 12:15 / 12:35 -> copy ET 07:55 / 08:15 / 08:35.
    copies = []
    for offset in (145, 165, 185):
        src = rth[offset].tz_convert("UTC")
        copy_at = _et_as_utc_copy(src)
        copies.append(copy_at)
        rows.append(bar(copy_at, 295.0 + offset * 0.01, 19400))

    bars = pd.DataFrame(rows).sort_values("Time").reset_index(drop=True)
    out = trim_to_live_window_scope(bars, warmup_bars=99)

    et_out = out["Time"].dt.tz_convert("America/New_York")
    for c in copies:
        assert c.tz_convert("America/New_York").time() >= _floor(), (
            "the copy must land above the floor, or this test proves nothing")
    # A copy shares its stamp with the genuine premarket bar of that minute,
    # so identify it by its values: only an RTH-volume row in the premarket
    # band is a re-stamp.
    premarket_out = out[et_out.dt.time < time(9, 30)]
    assert (premarket_out["Volume"] == 800).all(), (
        "an RTH bar re-stamped into the premarket band must not warm the "
        "window: %s" % premarket_out[premarket_out["Volume"] != 800].to_dict("records"))
    # The genuine warm-up and the whole session survive intact.
    assert len(premarket_out) == 99, len(premarket_out)
    assert len(out) == 99 + len(rth), len(out)


def test_a_frame_with_no_time_column_raises_rather_than_replaying_nothing():
    """A `Time`-less frame used to pass straight through both filters, so the
    run logged "loaded N bars" and reported zero fires with no error.

    That is the shape of the 5/6 incident this file exists to prevent: a
    harness that silently disabled VWAP and reported "0 above_vwap fires"
    while production was firing 46. `_is_rth` already fails closed per bar;
    the two frame-level filters returned the frame untouched, which is a
    distinguishable-only-by-inspection zero (CLAUDE.md 3.7). An EMPTY frame
    is different and stays a no-op: no bars for the window is an answer, not
    a defect (internal replay-integrity review of #1022)."""
    import pandas as pd
    import pytest as _pytest

    from scripts.replay_signal_monitor import (
        filter_to_rth, limit_to_evaluated_bars, trim_to_live_window_scope,
    )

    timeless = pd.DataFrame([{"Open": 1.0, "High": 1.0, "Low": 1.0,
                              "Close": 1.0, "Volume": 10}])
    for fn in (filter_to_rth, trim_to_live_window_scope):
        with _pytest.raises(ValueError, match="Time"):
            fn(timeless)
    with _pytest.raises(ValueError, match="Time"):
        limit_to_evaluated_bars(timeless, 5)

    # An empty frame is still a no-op, in both the with- and without-columns
    # shapes a caller can produce.
    assert filter_to_rth(pd.DataFrame()).empty
    assert trim_to_live_window_scope(pd.DataFrame()).empty
    assert limit_to_evaluated_bars(pd.DataFrame(), 5).empty


def test_a_non_positive_limit_is_rejected_rather_than_ignored():
    """`if not limit` treated 0 as "no limit" and replayed the whole window,
    which is the opposite of what `--limit 0` asks for."""
    import pandas as pd
    import pytest as _pytest

    from scripts.replay_signal_monitor import limit_to_evaluated_bars

    bars = _session_bars("2026-09-02", pre_n=5, rth_n=20)
    assert len(limit_to_evaluated_bars(bars, None)) == len(bars)
    for bad in (0, -1):
        with _pytest.raises(ValueError, match="limit"):
            limit_to_evaluated_bars(bars, bad)


def test_a_zero_volume_premarket_bar_is_never_treated_as_a_restamp():
    """The exemption `_et_as_utc_restamps` documents must exist in the code.

    A flat quote with nothing trading is the one realistic way two DIFFERENT
    minutes match on all five OHLCV fields, so the docstring says a bar with
    no volume is never flagged. It said so while the comprehension did not
    check volume at all: the edit that added the guard was lost to a failed
    assertion in the same patch and only the prose landed (Codex on #1022,
    round 25). On a thin ticker that removes a genuine warm-up bar, which is
    exactly the divergence from live the trim exists to prevent.

    Such a bar carries no VWAP weight either, so exempting it costs nothing.
    """
    import pandas as pd

    from scripts.replay_signal_monitor import trim_to_live_window_scope

    def bar(t, close, vol):
        return {"Time": t, "Open": close, "High": close, "Low": close,
                "Close": close, "Volume": vol}

    rows = []
    # A thin premarket: every bar flat at one price, nothing trading.
    pre = pd.date_range("2026-09-02 06:00", "2026-09-02 09:29", freq="1min",
                        tz="America/New_York")
    for t in pre:
        rows.append(bar(t.tz_convert("UTC"), 50.0, 0))
    # RTH at the same flat price, also untraded for the first stretch, so the
    # +4h twin of a warm-up bar exists and is byte-identical.
    rth = pd.date_range("2026-09-02 09:30", "2026-09-02 15:59", freq="1min",
                        tz="America/New_York")
    for t in rth:
        rows.append(bar(t.tz_convert("UTC"), 50.0, 0))

    bars = pd.DataFrame(rows).sort_values("Time").reset_index(drop=True)
    out = trim_to_live_window_scope(bars, warmup_bars=99)

    et = out["Time"].dt.tz_convert("America/New_York")
    premarket_kept = int((et.dt.time < time(9, 30)).sum())
    assert premarket_kept == 99, (
        "a zero-volume premarket bar is a flat quote, not an ET-as-UTC copy; "
        "the warm-up must still be 99 bars deep, got %d" % premarket_kept)
    assert len(out) == 99 + len(rth), len(out)


def test_the_restamp_offset_follows_the_zone_into_standard_time():
    """The docstring says the offset is taken per row from the Eastern zone,
    so it is 4 hours in September and 5 in January without a second rule.
    That is a claim about behaviour, and the volume exemption in the same
    docstring turned out to be described but not implemented, so it is pinned
    rather than trusted (Codex on #1022, round 25)."""
    import pandas as pd

    from scripts.replay_signal_monitor import trim_to_live_window_scope

    def bar(t, close, vol):
        return {"Time": t, "Open": close, "High": close, "Low": close,
                "Close": close, "Volume": vol}

    # January: EST, so the ET-as-UTC copy lands FIVE hours early.
    day = "2026-01-14"
    rows = []
    pre = pd.date_range(f"{day} 06:00", f"{day} 09:29", freq="1min",
                        tz="America/New_York")
    for i, t in enumerate(pre):
        rows.append(bar(t.tz_convert("UTC"), 290.0 + i * 0.001, 800))
    rth = pd.date_range(f"{day} 09:30", f"{day} 15:59", freq="1min",
                        tz="America/New_York")
    for i, t in enumerate(rth):
        rows.append(bar(t.tz_convert("UTC"), 295.0 + i * 0.01, 19400))

    copies = []
    for offset in (145, 165, 185):
        src = rth[offset].tz_convert("UTC")
        off = src.tz_convert("America/New_York").utcoffset()
        assert off == -pd.Timedelta(hours=5), ("this date must be EST: %s" % off)
        copies.append(src - off)          # five hours earlier, under EST
        rows.append(bar(src - off, 295.0 + offset * 0.01, 19400))

    bars = pd.DataFrame(rows).sort_values("Time").reset_index(drop=True)
    out = trim_to_live_window_scope(bars, warmup_bars=99)
    et_out = out["Time"].dt.tz_convert("America/New_York")
    premarket_out = out[et_out.dt.time < time(9, 30)]

    assert (premarket_out["Volume"] == 800).all(), (
        "a five-hour EST restamp must be dropped too: %s"
        % premarket_out[premarket_out["Volume"] != 800].to_dict("records"))
    assert len(premarket_out) == 99, len(premarket_out)
    assert len(out) == 99 + len(rth), len(out)
