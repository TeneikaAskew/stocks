"""The consumer rule touch-extremes-v1 (FEAT-SIGNAL-001, misprint-aware consumers r3).

Spec: docs/superpowers/specs/2026-11-30-feat-signal-001-misprint-aware-consumers-r3.md
(Design 1; done_when items 1 to 4). Every expected value is a literal written
here, never a value the code under test computed.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from lib.bar_prints import (
    PARAMS, RULE_VERSION, TOUCH_PARAMS, TOUCH_RULE_VERSION, isolated_prints,
    judging_minute, print_geometry, touch_extremes,
)
from lib.eastern_time import session_close, session_schedule, utc_to_eastern_naive
from tests.lib.misprint_fixtures import (
    FULL_DAY, HALF_DAY, flat, minutes, regular_session, set_bar,
    terminal_crossing_session,
)
from tests.lib.test_bar_prints import (
    CLEAN_SESSIONS, KNOWN_SESSIONS, load_session,
)

TOUCH_COLUMNS = ["ts", "touch_high", "touch_low", "high_flagged", "low_flagged", "judged"]


def body(n: int, start: str = "10:00", bar_range: float = 0.05) -> pd.DataFrame:
    """n flat bars in the body of the full day, from ``start`` ET."""
    return flat(minutes(FULL_DAY, start, "16:00")[:n], 100.0, bar_range)


# ── item 1: the function ────────────────────────────────────────────────


def test_version_and_params():
    assert TOUCH_RULE_VERSION == "touch-extremes-v1"
    assert TOUCH_PARAMS == {
        "neighbours": 2, "scale_bars": 61, "scale_multiple": 6.0, "floor_bp": 50.0,
    }
    # The stored rule is untouched (item 13).
    assert RULE_VERSION == "isolated-print-v1"
    assert PARAMS == TOUCH_PARAMS and PARAMS is not TOUCH_PARAMS


def test_columns_input_order_and_no_write():
    bars = body(10)
    bars.loc[4, "high"] = 100.60
    before = bars.copy(deep=True)
    out = touch_extremes(bars)
    assert list(out.columns) == TOUCH_COLUMNS
    assert list(out.ts) == list(bars.ts)
    assert out.judged.dtype == bool and out.high_flagged.dtype == bool
    pd.testing.assert_frame_equal(bars, before)  # the input is not written
    # Shuffled index: output still in input order.
    shuffled = bars.set_index(pd.Index(range(100, 110)))
    assert list(touch_extremes(shuffled).ts) == list(bars.ts)


def test_body_bar_is_judged_when_two_followers_have_arrived():
    bars = body(10)
    out = touch_extremes(bars)
    assert list(out.judged) == [True] * 8 + [False, False]
    unjudged = out.iloc[8:]
    assert unjudged[["touch_high", "touch_low"]].isna().all().all()
    assert not unjudged[["high_flagged", "low_flagged"]].any().any()
    judged = out.iloc[:8]
    assert list(judged.touch_high) == [100.05] * 8
    assert list(judged.touch_low) == [100.0] * 8


def test_terminal_bars_are_judged_positionally():
    # 15:50 .. 15:58: 15:57 needs two followers and has one, 15:58 needs one
    # and has none.
    nine = flat(minutes(FULL_DAY, "15:50", "15:59"))
    out = touch_extremes(nine)
    assert list(out.judged) == [True] * 7 + [False, False]
    # 15:59 arrives: 15:57 has its two followers, 15:58 its one, and the
    # close-minute bar is judged on arrival.
    ten = flat(minutes(FULL_DAY, "15:50", "16:00"))
    assert list(touch_extremes(ten).judged) == [True] * 10
    # Half day: the close is 13:00 ET.
    assert pd.Timestamp(session_close(HALF_DAY)).tz_convert("America/New_York").hour == 13
    half = flat(minutes(HALF_DAY, "12:50", "13:00"))
    assert list(touch_extremes(half).judged) == [True] * 10
    assert list(touch_extremes(half.iloc[:-1]).judged) == [True] * 7 + [False, False]
    # The first bars of the session are judged as soon as their followers
    # arrive: the rule counts followers only.
    assert list(touch_extremes(flat(minutes(FULL_DAY, "09:30", "09:33"))).judged) == [True, False, False]


def test_reference_is_print_geometrys_and_a_flagged_side_collapses_to_the_body():
    bars = body(11)
    bars.loc[5, "high"] = 100.60          # 60 bp wick on a 100.00 body
    bars.loc[5, "low"] = 99.40
    out = touch_extremes(bars)
    geometry = print_geometry(bars)
    row = out.iloc[5]
    assert bool(row.high_flagged) and bool(row.low_flagged)
    # bound = reference + max(6 x 0.05, 0.0050 x 100.0) = 100.50 / 99.50
    assert geometry.loc[5, "reference_high"] == 100.0
    assert row.touch_high == 100.0           # max(open, close) of the bar itself
    assert row.touch_low == 100.0            # min(open, close)
    # Neighbours of the flagged bar are unflagged and keep their stored values.
    for i in (3, 4, 6, 7):
        assert not out.loc[i, "high_flagged"] and out.loc[i, "touch_high"] == 100.05


def test_a_neighbours_price_is_never_a_touch_value():
    # The bar after the flagged one closes higher: print_geometry's reference
    # for the flagged high is that neighbour's close (100.30), but the touch
    # value is the flagged bar's own body (100.00), not 100.30.
    bars = body(11)
    bars.loc[5, "high"] = 100.90
    bars.loc[6, ["close", "high"]] = 100.30
    out = touch_extremes(bars)
    assert print_geometry(bars).loc[5, "reference_high"] == 100.30
    assert bool(out.loc[5, "high_flagged"])
    assert out.loc[5, "touch_high"] == 100.0
    # Open and close differ: the body's top is the higher of the two.
    bars = body(11)
    bars.loc[5, ["open", "close", "high", "low"]] = [100.02, 99.98, 100.90, 99.98]
    out = touch_extremes(bars)
    assert out.loc[5, "touch_high"] == 100.02
    assert not out.loc[5, "low_flagged"] and out.loc[5, "touch_low"] == 99.98


# A flagged high walks the largest of the bar's own open, close and low that
# lies below the high; a flagged low the smallest of its own open, close and
# high above the low (amended item 1). Bar 5 of eleven flat 100.00 bars, one
# shape per row: the side flagged, the stored rule's print_kind for it, the
# bar's (open, high, low, close), and the touch value that side walks.
PRINT_SHAPES = [
    ("high", "wick", (100.02, 100.60, 99.99, 100.01), 100.02),            # the top of the body
    ("high", "open", (100.60, 100.60, 99.99, 100.01), 100.01),            # the close
    ("high", "close", (100.01, 100.60, 99.99, 100.60), 100.01),           # the open
    ("high", "open_and_close", (100.60, 100.60, 99.99, 100.60), 99.99),   # the low
    ("low", "wick", (99.99, 100.01, 99.40, 99.98), 99.98),               # the bottom of the body
    ("low", "open", (99.40, 100.01, 99.40, 99.99), 99.99),               # the close
    ("low", "close", (99.99, 100.01, 99.40, 99.40), 99.99),              # the open
    ("low", "open_and_close", (99.40, 100.01, 99.40, 99.40), 100.01),    # the high
]


@pytest.mark.parametrize("side, kind, ohlc, touch", PRINT_SHAPES,
                         ids=[f"{s}-{k}" for s, k, *_ in PRINT_SHAPES])
def test_a_flagged_side_walks_the_bars_own_next_price_never_its_stored_print(side, kind, ohlc, touch):
    bars = body(11)
    bars.loc[5, ["open", "high", "low", "close"]] = ohlc
    out = touch_extremes(bars)
    other = "low" if side == "high" else "high"
    row = out.loc[5]
    assert bool(row.judged) and bool(row[f"{side}_flagged"]) and not bool(row[f"{other}_flagged"])
    assert row[f"touch_{side}"] == touch
    assert row[f"touch_{side}"] != bars.loc[5, side]          # never the stored print
    assert row[f"touch_{other}"] == bars.loc[5, other]        # the unflagged side keeps its value
    # The shape is the one the stored rule names for that side.
    flags, _ = isolated_prints(bars)
    assert flags.loc[flags.ts == bars.loc[5, "ts"], ["side", "print_kind"]].values.tolist() == [[side, kind]]


@pytest.mark.parametrize("price, side", [(100.60, "high"), (99.40, "low")])
def test_a_flagged_one_price_bar_has_no_touch_on_its_flagged_side(price, side):
    bars = body(11)
    bars.loc[5, ["open", "high", "low", "close"]] = price
    out = touch_extremes(bars)
    other = "low" if side == "high" else "high"
    row = out.loc[5]
    assert bool(row.judged) and bool(row[f"{side}_flagged"])
    assert np.isnan(row[f"touch_{side}"])                     # nothing of its own below / above it
    assert not bool(row[f"{other}_flagged"]) and row[f"touch_{other}"] == price


def test_judging_minute_is_the_end_of_the_last_bar_that_judges_each_bar():
    def at(hhmm):
        return pd.Timestamp(f"{FULL_DAY} {hhmm}", tz="America/New_York").tz_convert("UTC")

    session = regular_session(FULL_DAY)                        # 09:30 .. 15:59
    judged_at = judging_minute(session)
    assert len(judged_at) == len(session)
    by_minute = dict(zip(session.ts, judged_at))
    assert by_minute[at("10:00")] == at("10:03")               # judged when 10:02 completes
    for hhmm in ("15:57", "15:58", "15:59"):
        assert by_minute[at(hhmm)] == at("16:00")              # the close-minute bar judges all three
    # A prefix ending at 10:00: its last two bars are not judged yet.
    prefix = session.iloc[:31]
    judged_at = judging_minute(prefix)
    assert judged_at.iloc[28] == at("10:01")                   # 09:58, judged by 10:00
    assert judged_at.iloc[29:].isna().all()
    assert list(judged_at.isna()) == list(~touch_extremes(prefix)["judged"])


def test_threshold_is_the_floor_or_the_multiple():
    # Flat 0.05 bars: 6 x scale = 0.30 is under the 50 bp floor (0.50), so the
    # bound is 100.50 and a 0.50 wick sits exactly on it.
    at_bound = body(11)
    at_bound.loc[5, "high"] = 100.50
    assert not touch_extremes(at_bound).loc[5, "high_flagged"]
    past = body(11)
    past.loc[5, "high"] = 100.51
    assert bool(touch_extremes(past).loc[5, "high_flagged"])
    # Wider bars (0.15): 6 x 0.15 = 0.90 is above the floor, and a 60 bp wick
    # is inside it.
    wide = body(11, bar_range=0.15)
    wide.loc[5, "high"] = 100.75
    assert not touch_extremes(wide).loc[5, "high_flagged"]


def test_scale_is_causal_the_median_over_the_61_bars_ending_at_the_judging_bar():
    # Quiet bars 0..49 (range 0.05), loud bars 50..119 (range 0.60), one 60 bp
    # low wick at bar 59. Judged by bar 61, its scale window is bars 1..61:
    # 49 quiet, 12 loud, median 0.05, bound 99.50, and the 99.40 wick is
    # flagged. The stored rule's centred window (29..89) is 40 loud bars out
    # of 61, so it does not flag the same wick: the two rules differ exactly
    # where the volatility changes, and the difference is the causal window.
    bars = body(120)
    bars.loc[50:, "high"] = 100.60
    bars.loc[59, "low"] = 99.40
    out = touch_extremes(bars)
    assert bool(out.loc[59, "low_flagged"])
    assert out.loc[59, "touch_low"] == 100.0
    stored, _ = isolated_prints(bars)
    assert len(stored) == 0
    # A decision never changes once made: the window ends at the judging bar,
    # so the loud bars after it cannot revise the flag.
    for n in (62, 80, 120):
        assert bool(touch_extremes(bars.iloc[:n]).loc[59, "low_flagged"])


def test_fewer_bars_at_the_start_of_the_input_still_judge():
    # Bar 0 (09:30) has no bar before it: reference from its own body and the
    # two followers; scale from the three bars.
    bars = flat(minutes(FULL_DAY, "09:30", "09:33"))
    bars.loc[0, "high"] = 100.60
    out = touch_extremes(bars)
    assert bool(out.loc[0, "judged"]) and bool(out.loc[0, "high_flagged"])
    assert out.loc[0, "touch_high"] == 100.0


def test_input_contract():
    empty = touch_extremes(body(0))
    assert list(empty.columns) == TOUCH_COLUMNS and len(empty) == 0

    naive = body(5)
    naive["ts"] = naive["ts"].dt.tz_localize(None)
    with pytest.raises(ValueError, match="tz-aware"):
        touch_extremes(naive)

    two_days = pd.concat([body(5), flat(minutes("2026-11-05", "10:00", "10:05"))]).reset_index(drop=True)
    with pytest.raises(ValueError, match="one session"):
        touch_extremes(two_days)

    after_close = flat(minutes(FULL_DAY, "15:58", "16:01"))
    with pytest.raises(ValueError, match="16:00"):
        touch_extremes(after_close)

    half_after_close = flat(minutes(HALF_DAY, "12:58", "13:01"))
    with pytest.raises(ValueError, match="13:00"):
        touch_extremes(half_after_close)

    # A bar before the 09:30 open is refused as one after the close is: a
    # premarket bar in the input would count as a neighbour and move the scale.
    before_open = flat(minutes(FULL_DAY, "09:28", "09:33"))
    with pytest.raises(ValueError, match="before the session's open 09:30"):
        touch_extremes(before_open)
    with pytest.raises(ValueError, match="before the session's open 09:30"):
        judging_minute(before_open)

    not_a_session = flat(minutes("2026-11-28", "10:00", "10:05"))   # a Saturday
    with pytest.raises(ValueError, match="not an NYSE session"):
        touch_extremes(not_a_session)

    nan = body(5)
    nan.loc[2, "low"] = np.nan
    with pytest.raises(ValueError, match="NaN"):
        touch_extremes(nan)

    out_of_order = body(5).iloc[::-1].reset_index(drop=True)
    with pytest.raises(ValueError, match="increasing"):
        touch_extremes(out_of_order)


# ── item 2: agreement with the stored flags ─────────────────────────────


def _regular(bars: pd.DataFrame, day: str) -> pd.DataFrame:
    session = session_schedule(day, day).iloc[0]
    keep = (bars.ts >= session.market_open) & (bars.ts < session.market_close)
    return bars.loc[keep, ["ts", "open", "high", "low", "close"]].reset_index(drop=True)


def _hhmm(ts) -> str:
    return utc_to_eastern_naive(pd.DatetimeIndex([ts]))[0].strftime("%H:%M")


def _causal_sides(regular: pd.DataFrame) -> set[tuple[str, str]]:
    out = touch_extremes(regular)
    sides = {(_hhmm(ts), "high") for ts in out.ts[out.high_flagged]}
    sides |= {(_hhmm(ts), "low") for ts in out.ts[out.low_flagged]}
    return sides


def test_agreement_with_stored_flags():
    sessions = [*KNOWN_SESSIONS, *CLEAN_SESSIONS]
    agree = only_stored = only_causal = 0
    lines = []
    for ticker, day in sessions:
        full = load_session(ticker, day)
        regular = _regular(full, day)
        assert 300 <= len(regular) <= 390, (ticker, day, len(regular))   # stored sessions may hold gaps
        flags, _ = isolated_prints(full)
        session = session_schedule(day, day).iloc[0]
        in_session = flags[(flags.ts >= session.market_open) & (flags.ts < session.market_close)]
        stored = {(_hhmm(ts), side) for ts, side in zip(in_session.ts, in_session.side)}
        causal = _causal_sides(regular)
        agree += len(stored & causal)
        only_stored += len(stored - causal)
        only_causal += len(causal - stored)
        for minute, side in sorted(stored - causal):
            lines.append(f"{ticker} {day} {minute} {side}: isolated-print-v1 only")
        for minute, side in sorted(causal - stored):
            lines.append(f"{ticker} {day} {minute} {side}: touch-extremes-v1 only")
        assert stored <= causal or (stored - causal), (ticker, day)
    print(f"regular-session bar-sides over {len(sessions)} sessions: "
          f"both rules {agree}, isolated-print-v1 only {only_stored}, "
          f"touch-extremes-v1 only {only_causal}")
    for line in lines:
        print(line)
    # The counts, pinned: a change to either rule shows here first.
    assert (agree, only_stored, only_causal) == (64, 0, 0), (agree, only_stored, only_causal)

    # The changing-volatility fixture: 60 bars of 0.05 range, then 60 of
    # 0.60, a 60 bp low wick at bar 30 (quiet half) and one at bar 90 (loud
    # half). Listed side by side.
    bars = body(120)
    bars.loc[60:, "high"] = 100.60
    bars.loc[30, "low"] = 99.40
    bars.loc[90, "low"] = 99.40
    whole = touch_extremes(bars)
    stored, _ = isolated_prints(bars)
    stored_set = {(int(bars.index[bars.ts == ts][0]), side) for ts, side in zip(stored.ts, stored.side)}
    causal_set = {(int(i), "low") for i in whole.index[whole.low_flagged]}
    print("changing-volatility fixture, bar: isolated-print-v1 / touch-extremes-v1")
    for i in (30, 90):
        print(f"  bar {i} low 99.40: "
              f"{'flagged' if (i, 'low') in stored_set else 'not flagged'} / "
              f"{'flagged' if (i, 'low') in causal_set else 'not flagged'}")
    assert (30, "low") in causal_set
    assert (90, "low") not in causal_set
    assert whole.loc[30, "touch_low"] == 100.0
    assert whole.loc[90, "touch_low"] == 99.40

    # Parity of incremental and whole-session evaluation: every prefix's
    # judged rows equal the whole's rows, bar for bar.
    for n in range(1, len(bars) + 1):
        prefix = touch_extremes(bars.iloc[:n])
        judged = prefix.judged.to_numpy()
        pd.testing.assert_frame_equal(
            prefix[judged].reset_index(drop=True),
            whole.iloc[:n][judged].reset_index(drop=True),
            check_dtype=True,
        )


# ── item 3: no earlier fill ─────────────────────────────────────────────


def no_earlier_fill_fixture(a_high: float = 120.0) -> pd.DataFrame:
    """Quiet bars from 09:30, then at the end of the session bar A (open 100,
    close 100, high ``a_high``, low 100), bar B (open 100, high 100, low 98,
    close 99) and bar C (open 105, high 106, low 104, close 105) at 15:57,
    15:58 and 15:59."""
    bars = regular_session(FULL_DAY)
    bars = set_bar(bars, FULL_DAY, "15:57", open=100.0, close=100.0, high=a_high, low=100.0)
    bars = set_bar(bars, FULL_DAY, "15:58", open=100.0, high=100.0, low=98.0, close=99.0)
    bars = set_bar(bars, FULL_DAY, "15:59", open=105.0, high=106.0, low=104.0, close=105.0)
    return bars


def test_no_earlier_fill():
    from gcp.premarket_playbook_resolver import _traded_exit

    bars = no_earlier_fill_fixture()
    out = touch_extremes(bars)
    a, b, c = out.index[-3], out.index[-2], out.index[-1]
    assert bool(out.loc[a, "judged"]) and bool(out.loc[a, "high_flagged"])
    assert out.loc[a, "touch_high"] == 100.0
    assert out.loc[c, "touch_high"] >= 105.0            # C's own body reaches the trigger

    def walk(frame: pd.DataFrame):
        return _traded_exit(True, 104.0, 99.0, [], frame)

    touched = bars.assign(time=bars.ts, touch_high=out.touch_high, touch_low=out.touch_low)
    status, fill, exit_price, reason = walk(touched)
    assert status == "filled"
    assert fill == 105.0                                 # C opened beyond the trigger
    assert (exit_price, reason) == (105.0, "close")      # and nothing stopped it

    # The same walk over the fixture with A's high set to 100.
    clean = no_earlier_fill_fixture(a_high=100.0)
    clean_out = touch_extremes(clean)
    assert walk(clean.assign(time=clean.ts, touch_high=clean_out.touch_high,
                             touch_low=clean_out.touch_low)) == (status, fill, exit_price, reason)

    # Beside it, the stored-high walk: fills on A at the trigger and stops on B.
    stored = walk(bars.assign(time=bars.ts, touch_high=bars.high, touch_low=bars.low))
    assert stored == ("filled", 104.0, 99.0, "stop")


# ── item 4: terminal bars ───────────────────────────────────────────────


@pytest.mark.parametrize("day, hhmm", [
    (FULL_DAY, "15:58"), (FULL_DAY, "15:59"), (HALF_DAY, "12:58"), (HALF_DAY, "12:59"),
])
def test_terminal_bars(day, hhmm):
    bars = terminal_crossing_session(day, hhmm, high=100.45)   # 45 bp: inside the 50 bp floor
    close = pd.Timestamp(session_close(day))
    assert (bars.ts < close).all()                              # no extended-hours bar
    assert (bars.high > 100.40).sum() == 1
    out = touch_extremes(bars)
    assert out.judged.all()
    at = out.index[bars.ts == pd.Timestamp(f"{day} {hhmm}", tz="America/New_York").tz_convert("UTC")][0]
    assert not out.loc[at, "high_flagged"]
    assert out.loc[at, "touch_high"] == 100.45 and out.loc[at, "touch_low"] == 100.0
    assert (out.touch_high == bars.high).all() and (out.touch_low == bars.low).all()
    # Before the last bar arrives, the last two are unjudged and nothing
    # before them changes.
    before = touch_extremes(bars.iloc[:-1])
    assert list(before.judged.iloc[-2:]) == [False, False]
    pd.testing.assert_frame_equal(before.iloc[:-2].reset_index(drop=True),
                                  out.iloc[:len(before) - 2].reset_index(drop=True))
