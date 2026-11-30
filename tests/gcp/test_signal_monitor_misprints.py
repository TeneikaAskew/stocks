"""The live monitor judges level touches on completed bars (FEAT-SIGNAL-001,
misprint-aware consumers r3, done_when item 6).

Spec: docs/superpowers/specs/2026-11-30-feat-signal-001-misprint-aware-consumers-r3.md
(Design 2). SignalMonitor keeps a per-ticker session buffer inside
update_window, hands lib.bar_prints.touch_extremes only the complete bars,
folds only judged bars into the leg trackers and the session extremes, and
finalize_session is the one end-of-session step live and replay share.

Bars here carry tz-aware UTC stamps and the monitor's clock is its replay
clock, so every test is deterministic whatever day it runs on.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta
from unittest.mock import patch

import pandas as pd
import pytest

from gcp.signal_monitor import SignalMonitor
from lib.eastern_time import session_close
from tests.lib.misprint_fixtures import (
    FULL_DAY, HALF_DAY, load_misprint_session, regular_session, set_bar,
    terminal_crossing_session, to_monitor_frame,
)

ET = "America/New_York"


def et(day: str, hhmm: str, seconds: int = 0) -> pd.Timestamp:
    """An Eastern wall time on ``day`` as a UTC instant."""
    return (pd.Timestamp(f"{day} {hhmm}", tz=ET) + pd.Timedelta(seconds=seconds)).tz_convert("UTC")


def brief(**levels) -> dict:
    base = {
        'bias': 'CALL', 'alignment': None, 'setup_count': 4,
        'ftfc_direction': 'bullish', 'ftfc_score': 0.8, 'reason': 'aligned',
        'calls_trigger_price': 100.40, 'calls_t1_price': 100.80, 'calls_stop_price': 99.50,
        'puts_trigger_price': 99.60, 'puts_t1_price': 99.20, 'puts_stop_price': 100.50,
    }
    base.update(levels)
    return base


def monitor(brief_row: dict) -> SignalMonitor:
    m = SignalMonitor()
    m.webhook_url = ""
    m.signal_cfg.level_gate_mode = 'shadow'
    m.signal_cfg.put_reanchor_mode = 'off'
    patcher = patch.object(m, '_resolve_brief_bias', return_value=brief_row)
    patcher.start()
    m._brief_patcher = patcher
    return m


def deliver(m: SignalMonitor, ticker: str, bars: pd.DataFrame, clock: pd.Timestamp) -> None:
    m.replay_clock_ts = clock
    m.update_window(ticker, to_monitor_frame(bars))


def leg_snapshot(m: SignalMonitor, ticker: str) -> dict:
    trackers = m.leg_trackers.get(ticker) or {}
    out = {}
    for leg in ('call', 'put'):
        t = trackers.get(leg)
        out[leg] = None if t is None else {
            'state': t.state, 'triggered': t.triggered, 't1_hit': t.t1_hit,
            'stop_hit': t.stop_hit, 'opened_through': t.opened_through,
            'touched_ts': t.touched_ts, 'judged_ts': t.judged_ts, 'touches': list(t.touches),
        }
    ext = dict(m.session_extremes.get(ticker) or {})
    return {'legs': out, 'extremes': ext}


# ── the buffer and completeness ─────────────────────────────────────────


def test_buffer_appends_or_overwrites_by_ts():
    m = monitor(brief())
    bars = regular_session(FULL_DAY).iloc[:5]            # 09:30 .. 09:34
    deliver(m, 'SPY', bars, et(FULL_DAY, "09:34", 30))
    buf = m.session_bars['SPY']
    assert buf['date'] == date(2026, 11, 4)
    assert list(buf['bars'].ts) == list(bars.ts.dt.tz_convert(ET))
    # The newest bar re-delivered with a revised high: overwritten, not appended.
    revised = set_bar(bars, FULL_DAY, "09:34", high=100.30).iloc[[4]]
    deliver(m, 'SPY', revised, et(FULL_DAY, "09:34", 50))
    assert len(m.session_bars['SPY']['bars']) == 5
    assert m.session_bars['SPY']['bars'].high.iloc[-1] == 100.30
    # Premarket and after-hours bars never enter the buffer.
    outside = pd.DataFrame({
        'ts': [et(FULL_DAY, "09:00"), et(FULL_DAY, "16:00")],
        'open': 100.0, 'high': 130.0, 'low': 70.0, 'close': 100.0,
    })
    deliver(m, 'SPY', outside, et(FULL_DAY, "16:00", 30))
    assert len(m.session_bars['SPY']['bars']) == 5


def test_a_bar_is_judged_only_on_complete_followers_and_the_forming_minute_judges_nothing():
    # Trigger 100.40 is crossed only by the 09:32 bar's high.
    m = monitor(brief())
    bars = set_bar(regular_session(FULL_DAY), FULL_DAY, "09:32", high=100.45)
    # 09:30 .. 09:34 delivered at 09:34:30: 09:34 is the forming minute, so the
    # complete bars are 09:30 .. 09:33 and 09:32 (needing 09:33 and 09:34)
    # is not judged yet.
    deliver(m, 'SPY', bars.iloc[:5], et(FULL_DAY, "09:34", 30))
    assert m.leg_trackers['SPY']['call'].state == 'fresh'
    # The forming 09:34 bar re-delivered with a wild high decides nothing.
    wild = set_bar(bars, FULL_DAY, "09:34", high=140.0).iloc[[4]]
    deliver(m, 'SPY', wild, et(FULL_DAY, "09:34", 45))
    assert m.leg_trackers['SPY']['call'].state == 'fresh'
    assert m.session_extremes['SPY']['high'] == 100.05
    # 09:35 arrives (the final 09:34 is 100.05 again): 09:34 is complete,
    # 09:32 is judged on its two complete followers.
    deliver(m, 'SPY', bars.iloc[:6], et(FULL_DAY, "09:35", 30))
    t = m.leg_trackers['SPY']['call']
    assert t.state == 'triggered'
    assert t.touched_ts == et(FULL_DAY, "09:32").tz_convert(ET)
    assert t.judged_ts == et(FULL_DAY, "09:35")          # the minute 09:34 completed
    assert m.session_extremes['SPY']['high'] == 100.45
    assert m.session_extremes['SPY']['high_touched_ts'] == et(FULL_DAY, "09:32").tz_convert(ET)
    assert m.session_extremes['SPY']['high_judged_ts'] == et(FULL_DAY, "09:35")
    # A clock at the end of the newest bar's minute completes it: the same
    # five bars at 09:35:00 judge 09:32 too.
    m2 = monitor(brief())
    deliver(m2, 'SPY', bars.iloc[:5], et(FULL_DAY, "09:35", 0))
    assert m2.leg_trackers['SPY']['call'].state == 'triggered'


@pytest.mark.parametrize("day, last", [(FULL_DAY, "15:59"), (HALF_DAY, "12:59")])
def test_the_close_minute_bar_completes_only_at_the_sessions_close(day, last):
    bars = terminal_crossing_session(day, last, high=100.45)
    close = pd.Timestamp(session_close(day))
    m = monitor(brief())
    # The whole session delivered with the close bar on arrival: 15:59 (or
    # 12:59) is the newest bar and the clock is inside its minute.
    deliver(m, 'SPY', bars, et(day, last, 5))
    assert m.leg_trackers['SPY']['call'].state == 'fresh'
    deliver(m, 'SPY', bars, et(day, last, 59))
    assert m.leg_trackers['SPY']['call'].state == 'fresh'
    # finalize_session at the exchange's close folds what the buffer
    # completes at that clock: the close bar, and with it the two before.
    m.finalize_session('SPY', close)
    t = m.leg_trackers['SPY']['call']
    assert t.state == 'triggered'
    assert t.touched_ts == et(day, last).tz_convert(ET)
    assert t.judged_ts == close
    assert m.session_extremes['SPY']['high'] == 100.45
    # A finalize before the close completes nothing more.
    m2 = monitor(brief())
    deliver(m2, 'SPY', bars, et(day, last, 5))
    m2.finalize_session('SPY', close - pd.Timedelta(seconds=1))
    assert m2.leg_trackers['SPY']['call'].state == 'fresh'
    m2.finalize_session('SPY', close)
    assert m2.leg_trackers['SPY']['call'].state == 'triggered'


def test_the_bar_before_the_close_is_judged_when_the_close_bar_completes():
    bars = terminal_crossing_session(FULL_DAY, "15:58", high=100.45)
    m = monitor(brief())
    deliver(m, 'SPY', bars, et(FULL_DAY, "15:59", 30))
    assert m.leg_trackers['SPY']['call'].state == 'fresh'
    m.finalize_session('SPY', pd.Timestamp(session_close(FULL_DAY)))
    t = m.leg_trackers['SPY']['call']
    assert t.state == 'triggered'
    assert t.touched_ts == et(FULL_DAY, "15:58").tz_convert(ET)
    assert t.judged_ts == et(FULL_DAY, "16:00")


def test_a_buffer_under_three_bars_folds_nothing_and_logs_one_line(caplog):
    m = monitor(brief())
    bars = set_bar(regular_session(FULL_DAY), FULL_DAY, "09:30", high=100.45)
    with caplog.at_level(logging.INFO, logger='gcp.signal_monitor'):
        deliver(m, 'SPY', bars.iloc[:1], et(FULL_DAY, "09:31", 0))
        deliver(m, 'SPY', bars.iloc[:2], et(FULL_DAY, "09:32", 0))
    assert m.leg_trackers['SPY']['call'].state == 'fresh'
    assert m.session_extremes.get('SPY') in ({}, None)
    lines = [r.getMessage() for r in caplog.records if 'under three' in r.getMessage()]
    assert len(lines) == 1 and 'SPY' in lines[0]
    with caplog.at_level(logging.INFO, logger='gcp.signal_monitor'):
        deliver(m, 'SPY', bars.iloc[:3], et(FULL_DAY, "09:33", 0))
    assert m.leg_trackers['SPY']['call'].state == 'triggered'
    assert len([r for r in caplog.records if 'under three' in r.getMessage()]) == 1


def test_a_poll_that_judges_only_a_flagged_one_price_print_moves_no_extreme_on_its_flagged_side():
    # Amended item 1: a flagged one-price bar has NaN on its flagged side. Fed
    # one bar per call with the clock at each bar's start, the poll that
    # delivers 10:03 judges 10:01 alone; its high touches nothing, its
    # unflagged low is the print, and neither moves an extreme or a leg.
    m = monitor(brief())
    bars = set_bar(regular_session(FULL_DAY), FULL_DAY, "10:01",
                   open=100.60, high=100.60, low=100.60, close=100.60)
    for i in range(36):                                   # 09:30 .. 10:05
        deliver(m, 'SPY', bars.iloc[[i]], bars.ts.iloc[i])
    ext = m.session_extremes['SPY']
    assert ext['high'] == 100.05 and ext['low'] == 100.0
    assert m.leg_trackers['SPY']['call'].state == 'fresh'     # 100.60 would cross 100.40
    assert m.leg_trackers['SPY']['put'].state == 'fresh'


def test_reset_session_state_clears_the_buffer():
    m = monitor(brief())
    deliver(m, 'SPY', regular_session(FULL_DAY).iloc[:5], et(FULL_DAY, "09:35"))
    assert m.session_bars['SPY']
    m.reset_session_state('SPY')
    assert m.session_bars['SPY'] == {}


# ── SPY 2026-11-04 ──────────────────────────────────────────────────────

# The 10:00 bar (open 767.26, close 768.03) carries a stored high of 775.64;
# Webull's bar for the same minute reads 768.24 on the same volume. The
# call leg below triggers for real at 09:44 (the morning's first high at or
# above 767.50; its 09:47 high 768.11 is the session high until 10:01's
# 768.27) and its target 773.36 (the day's call T2 in the spec's Problem)
# is crossed by the print alone.
SPY_BRIEF = brief(calls_trigger_price=767.50, calls_t1_price=773.36, calls_stop_price=760.00,
                  puts_trigger_price=762.50, puts_t1_price=760.00, puts_stop_price=770.00)
CLEAN_HIGH = 768.24


def spy_session(clean: bool = False) -> pd.DataFrame:
    bars = load_misprint_session('SPY', '2026-11-04')
    assert bars.loc[bars.ts == et(FULL_DAY, "10:00"), 'high'].item() == 775.64
    if clean:
        bars = set_bar(bars, FULL_DAY, "10:00", high=CLEAN_HIGH)
    return bars


def whole_session_fold(bars: pd.DataFrame, judged_log: list | None = None) -> SignalMonitor:
    m = monitor(SPY_BRIEF)
    _record_judgements(m, judged_log)
    close = pd.Timestamp(session_close(FULL_DAY))
    deliver(m, 'SPY', bars, close)
    m.finalize_session('SPY', close)
    return m


def sliding_polls(bars: pd.DataFrame, judged_log: list | None = None,
                  states: dict | None = None) -> SignalMonitor:
    """Overlapping 100-bar polls, each inside the newest bar's minute (the
    live shape), then the end-of-session step."""
    m = monitor(SPY_BRIEF)
    _record_judgements(m, judged_log)
    for i in range(len(bars)):
        deliver(m, 'SPY', bars.iloc[max(0, i - 99):i + 1], bars.ts.iloc[i] + pd.Timedelta(seconds=30))
        if states is not None:
            states[i] = leg_snapshot(m, 'SPY')
    m.finalize_session('SPY', pd.Timestamp(session_close(FULL_DAY)))
    return m


def one_bar_per_call(bars: pd.DataFrame, judged_log: list | None = None,
                     states: dict | None = None) -> SignalMonitor:
    """One bar per update_window call with the clock at the end of the bar's
    minute (the replay shape), then the end-of-session step."""
    m = monitor(SPY_BRIEF)
    _record_judgements(m, judged_log)
    for i in range(len(bars)):
        deliver(m, 'SPY', bars.iloc[[i]], bars.ts.iloc[i] + pd.Timedelta(minutes=1))
        if states is not None:
            states[i] = leg_snapshot(m, 'SPY')
    m.finalize_session('SPY', pd.Timestamp(session_close(FULL_DAY)))
    return m


def forming_then_final(bars: pd.DataFrame, judged_log: list | None = None,
                       states: dict | None = None) -> SignalMonitor:
    """Each minute first arrives forming (a one-price bar at its open, the
    minute's first print) and is re-delivered with its final high, low and
    close before the minute completes: the watermark case."""
    m = monitor(SPY_BRIEF)
    _record_judgements(m, judged_log)
    for i in range(len(bars)):
        window = bars.iloc[max(0, i - 99):i + 1].copy()
        forming = window.copy()
        forming.loc[forming.index[-1], ['high', 'low', 'close']] = forming.open.iloc[-1]
        deliver(m, 'SPY', forming, bars.ts.iloc[i] + pd.Timedelta(seconds=10))
        deliver(m, 'SPY', window, bars.ts.iloc[i] + pd.Timedelta(seconds=50))
        if states is not None:
            states[i] = leg_snapshot(m, 'SPY')
    m.finalize_session('SPY', pd.Timestamp(session_close(FULL_DAY)))
    return m


def _record_judgements(m: SignalMonitor, log: list | None) -> None:
    """Wrap the monitor's judging step so every judged row is captured once
    with its flags, in the order it was judged."""
    if log is None:
        return
    inner = m._judge_session_bars

    def wrapped(ticker, clock):
        out = inner(ticker, clock)
        for row in out.itertuples(index=False):
            log.append((row.Time, bool(row.high_flagged), bool(row.low_flagged),
                        float(row.touch_high), float(row.touch_low), row.judged_ts))
        return out
    m._judge_session_bars = wrapped


def test_spy_2026_11_04_print_never_advances_the_high_or_marks_the_target():
    stored = spy_session()
    clean = spy_session(clean=True)
    states: dict = {}
    m = sliding_polls(stored, states=states)
    # The 10:00 print: through 10:10 the session high never passes 768.27 (the
    # 10:01 bar's real high) and the call target is never marked reached.
    for i, snap in states.items():
        if snap['extremes'] and snap['extremes'].get('high') is not None:
            assert snap['extremes']['high'] != 775.64
            if stored.ts.iloc[i] <= et(FULL_DAY, "10:10"):
                assert snap['extremes']['high'] <= 768.27, (i, snap['extremes'])
    call = m.leg_trackers['SPY']['call']
    assert call.state == 'triggered' and not call.t1_hit
    assert call.touched_ts == et(FULL_DAY, "09:44").tz_convert(ET)
    assert call.judged_ts == et(FULL_DAY, "09:47")
    assert m.session_extremes['SPY']['high'] == 769.23        # the day's real high (13:07)
    assert m.session_extremes['SPY']['low'] == 762.64
    # The same run over the fixture with that high set to 768.24: identical
    # leg states and extremes.
    m_clean = sliding_polls(clean)
    assert leg_snapshot(m_clean, 'SPY') == leg_snapshot(m, 'SPY')
    # And the stored walk would have marked the target: the print is the only
    # thing the two fixtures differ in.
    assert (stored.high >= 773.36).sum() == 1 and (clean.high >= 773.36).sum() == 0


def test_the_same_session_delivered_four_ways_agrees_and_no_flag_changes_once_judged():
    bars = spy_session()
    logs = {name: [] for name in ('whole', 'sliding', 'one_bar', 'forming')}
    states = {name: {} for name in ('sliding', 'one_bar', 'forming')}
    runs = {
        'whole': whole_session_fold(bars, logs['whole']),
        'sliding': sliding_polls(bars, logs['sliding'], states['sliding']),
        'one_bar': one_bar_per_call(bars, logs['one_bar'], states['one_bar']),
        'forming': forming_then_final(bars, logs['forming'], states['forming']),
    }
    final = {name: leg_snapshot(m, 'SPY') for name, m in runs.items()}
    assert final['sliding'] == final['whole'] == final['one_bar'] == final['forming']
    assert final['whole']['legs']['call']['state'] == 'triggered'
    assert final['whole']['legs']['put']['state'] == 'fresh'      # 762.50 is never reached
    # Every bar is judged exactly once per delivery, with the same flags,
    # touch values and confirmation minute in every delivery.
    for name, log in logs.items():
        assert len(log) == 390, name
        assert len({row[0] for row in log}) == 390, name
    assert logs['whole'] == logs['sliding'] == logs['one_bar'] == logs['forming']
    flagged = [(t.tz_convert(ET).strftime('%H:%M'), hi, lo) for t, hi, lo, *_ in logs['whole'] if hi or lo]
    assert flagged == [('10:00', True, False)]
    # After every delivery that holds the same complete bars the states and
    # extremes are identical: a sliding poll inside minute i+1 holds the
    # complete bars through i, as the one-bar delivery does at the end of
    # minute i and the forming delivery inside minute i+1.
    for i in range(len(bars) - 1):
        assert states['sliding'][i + 1] == states['one_bar'][i], i
        assert states['forming'][i + 1] == states['one_bar'][i], i


def test_touched_ts_and_judged_ts_are_on_the_leg_state_and_the_extremes():
    m = one_bar_per_call(spy_session())
    call = m.leg_trackers['SPY']['call']
    assert call.touches == [{'event': 'triggered',
                             'touched_ts': et(FULL_DAY, "09:44").tz_convert(ET),
                             'judged_ts': et(FULL_DAY, "09:47")}]
    ext = m.session_extremes['SPY']
    assert ext['high_touched_ts'].tz_convert("UTC") == ext['high_touched_ts'].tz_convert("UTC")
    assert ext['high_judged_ts'] == ext['high_touched_ts'].tz_convert("UTC") + pd.Timedelta(minutes=3)
    assert ext['low_judged_ts'] >= ext['low_touched_ts'].tz_convert("UTC") + pd.Timedelta(minutes=1)


def test_no_bar_is_judged_over_a_raw_snapshot():
    """The trackers and extremes read only the judging step's output: a
    forming bar re-delivered with ever wider prints while the clock stays
    inside its minute is never complete and advances nothing."""
    m = monitor(brief())
    for i, (hi, lo) in enumerate([(100.5, 99.5), (120.0, 80.0), (140.0, 60.0)]):
        bars = set_bar(regular_session(FULL_DAY), FULL_DAY, "09:30", high=hi, low=lo)
        deliver(m, 'SPY', bars.iloc[:1], et(FULL_DAY, "09:30", 10 * (i + 1)))
    assert m.leg_trackers['SPY']['call'].state == 'fresh'
    assert m.leg_trackers['SPY']['put'].state == 'fresh'
    assert m.session_extremes.get('SPY') in ({}, None)
