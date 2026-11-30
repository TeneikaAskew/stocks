"""Replay completes the session the way a live poll at the close does
(FEAT-SIGNAL-001 misprint-aware consumers r3, done_when item 9).

Spec: docs/superpowers/specs/2026-11-30-feat-signal-001-misprint-aware-consumers-r3.md
(Design 4). scripts/replay_signal_monitor.py hands the monitor one stored bar
per update_window call with replay_clock_ts at the END of the bar's minute,
and calls SignalMonitor.finalize_session(ticker, session_close(day)) at each
session rollover and after the last bar, so the close-minute bar and the two
before it are judged in replay exactly as live judges them.

Every run here goes through ``replay_ticker`` itself. evaluate_ticker is
replaced by a recorder: the fire path is not under test, and what each
evaluation would see of the leg states is what the recorder keeps.
"""

from __future__ import annotations

import pandas as pd
import pytest

from lib.eastern_time import session_close
from scripts.replay_signal_monitor import replay_ticker
from tests.gcp.test_signal_monitor_misprints import (
    SPY_BRIEF, brief, deliver, et, leg_snapshot, monitor, sliding_polls, spy_session,
    whole_session_fold,
)
from tests.lib.misprint_fixtures import (
    FULL_DAY, HALF_DAY, regular_session, set_bar, terminal_crossing_session, to_monitor_frame,
)

ET = "America/New_York"


def replayed(brief_row: dict, bars: pd.DataFrame, ticker: str = 'SPY'):
    """``replay_ticker`` over ``bars`` (lower-case frame) on a real monitor;
    returns the monitor and, per evaluated bar, the clock and leg snapshot."""
    m = monitor(brief_row)
    evaluations = []
    m.evaluate_ticker = lambda t: evaluations.append((m.replay_clock_ts, leg_snapshot(m, t)))
    replay_ticker(m, ticker, to_monitor_frame(bars), [])
    return m, evaluations


def whole_fold(brief_row: dict, bars: pd.DataFrame, day: str):
    """The whole session in one update_window call at the close, then the
    end-of-session step."""
    m = monitor(brief_row)
    close = pd.Timestamp(session_close(day))
    deliver(m, 'SPY', bars, close)
    m.finalize_session('SPY', close)
    return m


def live_snapshots(brief_row: dict, bars: pd.DataFrame, day: str):
    """Overlapping 100-bar live snapshots, each polled inside its newest
    minute, then the end-of-session step at the close."""
    m = monitor(brief_row)
    for i in range(len(bars)):
        deliver(m, 'SPY', bars.iloc[max(0, i - 99):i + 1], bars.ts.iloc[i] + pd.Timedelta(seconds=30))
    m.finalize_session('SPY', pd.Timestamp(session_close(day)))
    return m


def judged_record(m) -> dict:
    """What each delivery must agree on: per leg its state and the touch
    record (event, touched_ts, judged_ts), and the session extremes."""
    snap = leg_snapshot(m, 'SPY')
    return {'legs': {leg: None if s is None else {k: s[k] for k in ('state', 'touched_ts',
                                                                    'judged_ts', 'touches')}
                     for leg, s in snap['legs'].items()},
            'extremes': snap['extremes']}


# ── the two harness changes ─────────────────────────────────────────────


def test_the_replay_clock_is_the_end_of_each_bars_minute():
    bars = regular_session(FULL_DAY).iloc[:5]
    m = monitor(brief())
    clocks = []
    inner = m.update_window

    def spy(ticker, new_data):
        clocks.append((pd.Timestamp(new_data['Time'].iloc[0]), m.replay_clock_ts))
        inner(ticker, new_data)
    m.update_window = spy
    m.evaluate_ticker = lambda t: None
    replay_ticker(m, 'SPY', to_monitor_frame(bars), [])
    assert [clock - bar for bar, clock in clocks] == [pd.Timedelta(minutes=1)] * 5
    assert m.replay_clock_ts is None                 # cleared at the end, as on main


def test_finalize_session_runs_at_each_rollover_and_after_the_last_bar():
    day1, day2 = FULL_DAY, '2026-11-05'
    bars = pd.concat([regular_session(day1).iloc[-3:], regular_session(day2).iloc[:3]],
                     ignore_index=True)
    m = monitor(brief())
    m.evaluate_ticker = lambda t: None
    calls = []
    inner_finalize, inner_reset = m.finalize_session, m.reset_session_state
    m.finalize_session = lambda t, clock: (calls.append(('finalize', t, clock)), inner_finalize(t, clock))[1]
    m.reset_session_state = lambda t: (calls.append(('reset', t)), inner_reset(t))[1]
    replay_ticker(m, 'SPY', to_monitor_frame(bars), [])
    assert calls == [
        ('finalize', 'SPY', pd.Timestamp(session_close(day1))),   # day 1 completes ...
        ('reset', 'SPY'),                                          # ... before its state goes
        ('finalize', 'SPY', pd.Timestamp(session_close(day2))),   # and after the last bar
    ]


# ── SPY 2026-11-04 through the harness ─────────────────────────────────


def test_the_spy_2026_11_04_replay_equals_the_whole_session_and_sliding_poll_deliveries():
    bars = spy_session()
    m, _ = replayed(SPY_BRIEF, bars)
    replay = leg_snapshot(m, 'SPY')
    assert replay == leg_snapshot(whole_session_fold(bars), 'SPY')
    assert replay == leg_snapshot(sliding_polls(bars), 'SPY')
    call = m.leg_trackers['SPY']['call']
    assert call.state == 'triggered' and not call.t1_hit         # the 10:00 print never reaches 773.36
    assert call.touched_ts == et(FULL_DAY, "09:44").tz_convert(ET)
    assert call.judged_ts == et(FULL_DAY, "09:47")
    assert m.session_extremes['SPY']['high'] == 769.23


# ── the clean terminal-minute sessions of item 4 ───────────────────────


@pytest.mark.parametrize("day, hhmm", [(FULL_DAY, "15:58"), (FULL_DAY, "15:59"),
                                       (HALF_DAY, "12:58"), (HALF_DAY, "12:59")])
def test_a_terminal_minute_crossing_is_judged_in_replay_as_live(day, hhmm):
    bars = terminal_crossing_session(day, hhmm, high=100.45)
    m, _ = replayed(brief(), bars)
    record = judged_record(m)
    assert record == judged_record(whole_fold(brief(), bars, day))
    assert record == judged_record(live_snapshots(brief(), bars, day))
    call = record['legs']['call']
    assert call['state'] == 'triggered'
    assert call['touched_ts'] == et(day, hhmm).tz_convert(ET)
    assert call['judged_ts'] == pd.Timestamp(session_close(day))   # both judged at the close
    assert m.session_extremes['SPY']['high'] == 100.45


# ── a forming 15:59 bar decides nothing ────────────────────────────────


def test_a_forming_last_bar_revised_before_the_close_decides_nothing():
    """The 15:59 bar is first delivered forming with a high that crosses the
    call trigger, then revised to its final prices without it (the
    watermark case). Only the final bar may be judged: the leg stays
    'fresh' in replay as in the whole-session fold and in live snapshots."""
    final = regular_session(FULL_DAY)
    forming = set_bar(final, FULL_DAY, "15:59", high=100.45).iloc[[-1]]
    replay_bars = pd.concat([final.iloc[:-1], forming, final.iloc[[-1]]], ignore_index=True)
    m, _ = replayed(brief(), replay_bars)

    live = monitor(brief())
    for i in range(len(final) - 1):
        deliver(live, 'SPY', final.iloc[max(0, i - 99):i + 1], final.ts.iloc[i] + pd.Timedelta(seconds=30))
    window = pd.concat([final.iloc[-100:-1], forming], ignore_index=True)
    deliver(live, 'SPY', window, et(FULL_DAY, "15:59", 5))                   # forming, crossing
    deliver(live, 'SPY', final.iloc[-100:], et(FULL_DAY, "15:59", 50))       # revised before 16:00
    live.finalize_session('SPY', pd.Timestamp(session_close(FULL_DAY)))

    assert judged_record(live) == judged_record(whole_fold(brief(), final, FULL_DAY))
    assert judged_record(live)['legs']['call']['state'] == 'fresh'
    assert judged_record(m) == judged_record(live), (
        "the replayed forming 15:59 row was judged on its own delivery")
