"""The level study's entry, filter, stop and exit rules as versioned variants
(FEAT-STRAT-001), and the ladders the exits walk.

Spec: docs/superpowers/specs/2026-11-30-feat-strat-001-level-study-rules.md
(Design 1); the any-open entry and the ladders are the variants spec's
(Design 2 and 3). Each rule is a pure function over one side's regular-session bars
and the side's map values, named by a string version it records on its
result. Nothing here reads a database, a clock or a file; nothing in
production imports this module (the study command under
scripts/analysis/level_study/ is its only reader; promotion of a rule to the
resolver or the monitor is its own spec).

Bars are the session's 1-minute bars from 09:30 ET to the exchange's close,
ts ascending, with ``open``, ``close`` and the two touch columns
``touch_high`` and ``touch_low``. The rules never read a bar's ``high`` or
``low``: the caller decides what counts as a touch (the stored extremes, or
the misprint-aware extremes) and fills the touch columns. A bar's minute of
the session is minutes after 09:30 ET.

CLAUDE.md 3.7: a side that does not trade is a status with a reason, never a
default; a value a rule cannot produce is NaN or None, never 0.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable, Optional, Sequence

import numpy as np
import pandas as pd

from lib.eastern_time import ET

ENTRY_CONFIRMED_CLOSE = "confirmed-close-v1"
ENTRY_CONFIRMED_CLOSE_ANY_OPEN = "confirmed-close-any-open-v1"
FILTER_DAY_TYPE = "day-type-v1"
STOP_STRUCTURAL = "structural-v1"
STOP_FIVE_MINUTE_FLOORED = "five-minute-floored-v1"
EXIT_T1_OR_LOSS = "t1-or-loss-v1"
EXIT_RATCHET = "ratchet-v1"
EXIT_HOLD = "hold-v1"
LADDER_BRIEF = "brief-v1"
LADDER_GUIDES_ON_BLANK = "guides-on-blank-v1"

# Every parameter a rule reads. A changed value is a new rule version.
PARAMS = {
    "group_bars": 5,            # bars per confirming group (bars 1-5, 6-10, ...)
    "entry_cutoff_minute": 120,  # a fill after this minute (11:30 ET) is late_cross
    "late_minute": 60,           # day-type: a fill after this minute (10:30 ET) ...
    "flat_range_atr": 0.5,       # ... with the range so far under this many ATR is late_and_flat
    "min_risk_atr": 0.10,        # five-minute stop: at least this far from the fill
    "ladder_max_rungs": 3,       # guides-on-blank: at most this many guides on a blank side
}

SESSION_OPEN_MINUTE = 9 * 60 + 30

_REQUIRED_COLUMNS = ("ts", "open", "close", "touch_high", "touch_low")


def direction_sign(side: str) -> int:
    """+1 for a CALL (price must rise), -1 for a PUT."""
    if side == "CALL":
        return 1
    if side == "PUT":
        return -1
    raise ValueError(f"side must be CALL or PUT, got {side!r}")


@dataclass(frozen=True)
class SideBars:
    """One session's bars as arrays: open, close, the two touch extremes and
    each bar's minute after 09:30 ET. Built once per session and shared by
    both sides."""
    open: np.ndarray
    close: np.ndarray
    touch_high: np.ndarray
    touch_low: np.ndarray
    minute: np.ndarray

    @classmethod
    def from_frame(cls, bars: pd.DataFrame) -> "SideBars":
        missing = [c for c in _REQUIRED_COLUMNS if c not in bars.columns]
        if missing:
            raise ValueError(f"bars lack columns {missing}")
        if len(bars) == 0:
            raise ValueError("a session with no bars has no rules to run")
        ts = pd.to_datetime(bars["ts"])
        if ts.dt.tz is None:
            raise ValueError("ts must be tz-aware")
        if not ts.is_monotonic_increasing or ts.duplicated().any():
            raise ValueError("ts must be strictly increasing")
        arrays = {}
        for name in _REQUIRED_COLUMNS[1:]:
            values = bars[name].to_numpy(dtype=float)
            if np.isnan(values).any():
                at = ts.iloc[int(np.argmax(np.isnan(values)))]
                raise ValueError(f"{name} is NaN in the bar at {at}")
            arrays[name] = values
        local = ts.dt.tz_convert(ET)
        minute = (local.dt.hour * 60 + local.dt.minute - SESSION_OPEN_MINUTE).to_numpy(dtype=int)
        if (minute < 0).any():
            raise ValueError("a bar before 09:30 ET is not a regular-session bar")
        return cls(minute=minute, **arrays)

    def __len__(self) -> int:
        return len(self.close)


def _touch(bars: SideBars, side: str) -> np.ndarray:
    """The extreme a side's price has to reach: touch_high for a CALL, touch_low for a PUT."""
    return bars.touch_high if direction_sign(side) == 1 else bars.touch_low


def _adverse(bars: SideBars, side: str) -> np.ndarray:
    """The extreme on a side's losing side: touch_low for a CALL, touch_high for a PUT."""
    return bars.touch_low if direction_sign(side) == 1 else bars.touch_high


def first_touch_bar(bars: SideBars, side: str, price: float) -> Optional[int]:
    """Index of the first bar whose touch reaches *price* in the side's
    direction (touch_high at or above it for a CALL, touch_low at or below it
    for a PUT), the first bar included; None when no bar does."""
    sign = direction_sign(side)
    reached = sign * (_touch(bars, side) - price) >= 0
    if not reached.any():
        return None
    return int(reached.argmax())


# ─── Entry ────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Entry:
    rule: str
    status: str                 # entered | opened_through (confirmed-close-v1 only) | no_cross | late_cross
    fill_bar: Optional[int]     # index of the fill bar when entered
    fill: float                 # the fill bar's open; NaN when not entered
    entry_min: Optional[int]    # the fill bar's minute after 09:30 ET
    confirm_bar: Optional[int]  # the confirming group's closing bar
    group_extreme: float        # the confirming group's extreme on the losing side; NaN when not entered


def opens_through(bars: SideBars, side: str, trigger: float) -> bool:
    """Whether the session's first bar opens at or beyond the trigger in the
    side's direction: the resolver's opening-gap exclusion, which
    confirmed-close-v1 applies and confirmed-close-any-open-v1 does not."""
    if trigger is None or not math.isfinite(trigger):
        raise ValueError("trigger must be a finite price")
    return bool(direction_sign(side) * (bars.open[0] - trigger) >= 0)


def _confirmed_close(bars: SideBars, side: str, trigger: float, *, rule: str, opening_gap: bool) -> Entry:
    """The group scan the confirmed-close entries share; *opening_gap* is the
    first-bar check, the one thing the two rules differ in."""
    if trigger is None or not math.isfinite(trigger):
        raise ValueError("trigger must be a finite price")
    sign = direction_sign(side)
    nothing = dict(rule=rule, fill_bar=None, fill=math.nan, entry_min=None, confirm_bar=None,
                   group_extreme=math.nan)
    if opening_gap and opens_through(bars, side, trigger):
        return Entry(status="opened_through", **nothing)
    size = PARAMS["group_bars"]
    n = len(bars)
    for close_bar in range(size - 1, n, size):
        fill_bar = close_bar + 1
        if sign * (bars.close[close_bar] - trigger) <= 0:
            continue
        if fill_bar >= n:
            break
        minute = int(bars.minute[fill_bar])
        if minute > PARAMS["entry_cutoff_minute"]:
            return Entry(status="late_cross", **nothing)
        group = slice(close_bar + 1 - size, close_bar + 1)
        adverse = _adverse(bars, side)[group]
        extreme = float(adverse.min() if sign == 1 else adverse.max())
        return Entry(rule=rule, status="entered", fill_bar=fill_bar, fill=float(bars.open[fill_bar]),
                     entry_min=minute, confirm_bar=close_bar, group_extreme=extreme)
    return Entry(status="no_cross", **nothing)


def entry_confirmed_close(bars: SideBars, side: str, trigger: float) -> Entry:
    """Rule confirmed-close-v1.

    ``opened_through`` when the first bar opens at or beyond the trigger (the
    resolver's opening-gap exclusion). Otherwise the five-minute groups are
    bars 1-5, 6-10, ... from the open; the first complete group whose closing
    bar's close is strictly beyond the trigger confirms and the fill is the
    next bar's open. ``no_cross`` when no group confirms before the session's
    last group (a confirming group with no bar after it cannot fill);
    ``late_cross`` when the fill bar is after PARAMS['entry_cutoff_minute'].
    The confirming group's extreme on the losing side is kept for the
    five-minute stop.
    """
    return _confirmed_close(bars, side, trigger, rule=ENTRY_CONFIRMED_CLOSE, opening_gap=True)


def entry_confirmed_close_any_open(bars: SideBars, side: str, trigger: float) -> Entry:
    """Rule confirmed-close-any-open-v1: confirmed-close-v1 with the
    opening-gap check off. The same group scan, fill, cutoff and stop input;
    a session whose first bar opens at or beyond the trigger is scanned like
    any other, so it is never ``opened_through``. On a session that opens
    inside the trigger the two rules return the same entry.
    """
    return _confirmed_close(bars, side, trigger, rule=ENTRY_CONFIRMED_CLOSE_ANY_OPEN, opening_gap=False)


# ─── Filter ───────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Filter:
    rule: str
    passed: bool
    reason: Optional[str]       # opposite_printed_first | late_and_flat | opposite_trigger_unavailable
    opposite_first_touch_bar: Optional[int]
    range_so_far_atr: float     # (max touch_high - min touch_low) through the bar before the fill, in ATR


def filter_day_type(bars: SideBars, side: str, fill_bar: int, opposite_trigger: Optional[float],
                    atr: float) -> Filter:
    """Rule day-type-v1 for an entered side.

    Skip with ``opposite_printed_first`` when the opposite side's trigger was
    touched at any bar before the fill bar (the first bar included, so a
    session that opens through the opposite trigger counts); skip with
    ``late_and_flat`` when the fill is after PARAMS['late_minute'] and the
    session's range through the bar before the fill is under
    PARAMS['flat_range_atr'] ATR. A side whose opposite trigger the map does
    not give cannot be judged and is skipped with
    ``opposite_trigger_unavailable`` (CLAUDE.md 3.7: not a pass).
    """
    if atr is None or not math.isfinite(atr) or atr <= 0:
        raise ValueError("atr must be a positive finite value")
    if fill_bar is None or fill_bar < 1 or fill_bar >= len(bars):
        raise ValueError(f"fill_bar {fill_bar} is not a bar after the first of the session")
    rule = FILTER_DAY_TYPE
    before = slice(0, fill_bar)
    range_atr = float((bars.touch_high[before].max() - bars.touch_low[before].min()) / atr)
    if opposite_trigger is None or not math.isfinite(opposite_trigger):
        return Filter(rule, False, "opposite_trigger_unavailable", None, range_atr)
    opposite = "PUT" if side == "CALL" else "CALL"
    opp_first = first_touch_bar(bars, opposite, opposite_trigger)
    if opp_first is not None and opp_first < fill_bar:
        return Filter(rule, False, "opposite_printed_first", opp_first, range_atr)
    minute = int(bars.minute[fill_bar])
    if minute > PARAMS["late_minute"] and range_atr < PARAMS["flat_range_atr"]:
        return Filter(rule, False, "late_and_flat", opp_first, range_atr)
    return Filter(rule, True, None, opp_first, range_atr)


# ─── Stops ────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Stop:
    rule: str
    stop: float
    risk_atr: float             # signed (fill - stop) / ATR; NaN when the fill is at or beyond the stop
    status: str                 # ok | fill_beyond_stop


def _stop_result(rule: str, side: str, fill: float, stop: float, atr: float) -> Stop:
    if atr is None or not math.isfinite(atr) or atr <= 0:
        raise ValueError("atr must be a positive finite value")
    if stop is None or not math.isfinite(stop) or not math.isfinite(fill):
        raise ValueError("stop and fill must be finite prices")
    risk = direction_sign(side) * (fill - stop)
    if risk <= 0:
        return Stop(rule, float(stop), math.nan, "fill_beyond_stop")
    return Stop(rule, float(stop), risk / atr, "ok")


def stop_structural(side: str, fill: float, brief_stop: float, atr: float) -> Stop:
    """Rule structural-v1: the brief's stop unchanged. A fill at or beyond it
    is no trade (``fill_beyond_stop``)."""
    return _stop_result(STOP_STRUCTURAL, side, fill, brief_stop, atr)


def stop_five_minute_floored(side: str, fill: float, group_extreme: float, atr: float) -> Stop:
    """Rule five-minute-floored-v1: the confirming group's extreme on the
    losing side, moved to PARAMS['min_risk_atr'] ATR from the fill when it is
    nearer than that (or beyond the fill)."""
    if group_extreme is None or not math.isfinite(group_extreme):
        raise ValueError("group_extreme must be a finite price")
    sign = direction_sign(side)
    floor = fill - sign * PARAMS["min_risk_atr"] * atr
    stop = min(group_extreme, floor) if sign == 1 else max(group_extreme, floor)
    return _stop_result(STOP_FIVE_MINUTE_FLOORED, side, fill, stop, atr)


# ─── Ladders ──────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Ladder:
    rule: str
    status: str                 # ok | no_targets | guides_unavailable
    source: Optional[str]       # brief | guides; None when the side has no ladder
    targets: tuple              # the prices the exits walk, in ladder order


def _finite_prices(prices: Sequence[float], what: str) -> tuple:
    out = tuple(float(p) for p in prices)
    if any(not math.isfinite(p) for p in out):
        raise ValueError(f"every {what} must be a finite price")
    return out


def ladder_brief(side: str, *, trigger: float, targets: Sequence[float],
                 guides: Optional[Sequence[float]]) -> Ladder:
    """Rule brief-v1: the side's map targets, in the map's order. A side the
    map gives no target is ``no_targets``. The guides are never read."""
    direction_sign(side)
    if trigger is None or not math.isfinite(trigger):
        raise ValueError("trigger must be a finite price")
    ladder = _finite_prices(targets, "target")
    if not ladder:
        return Ladder(LADDER_BRIEF, "no_targets", None, ())
    return Ladder(LADDER_BRIEF, "ok", "brief", ladder)


def ladder_guides_on_blank(side: str, *, trigger: float, targets: Sequence[float],
                           guides: Optional[Sequence[float]]) -> Ladder:
    """Rule guides-on-blank-v1: a side with map targets keeps them (source
    ``brief``). A side with none takes the map's ATR guides strictly beyond
    its trigger in the trade's direction, nearest first, at most
    PARAMS['ladder_max_rungs'] (source ``guides``); ``no_targets`` when no
    guide lies beyond the trigger. *guides* is None when the map does not
    give the side's guides: such a blank side cannot be judged and is
    ``guides_unavailable`` (CLAUDE.md 3.7: not "no guide beyond the trigger").
    """
    sign = direction_sign(side)
    if trigger is None or not math.isfinite(trigger):
        raise ValueError("trigger must be a finite price")
    rule = LADDER_GUIDES_ON_BLANK
    ladder = _finite_prices(targets, "target")
    if ladder:
        return Ladder(rule, "ok", "brief", ladder)
    if guides is None:
        return Ladder(rule, "guides_unavailable", None, ())
    beyond = sorted({g for g in _finite_prices(guides, "guide") if sign * (g - trigger) > 0},
                    key=lambda g: sign * (g - trigger))
    if not beyond:
        return Ladder(rule, "no_targets", None, ())
    return Ladder(rule, "ok", "guides", tuple(beyond[:PARAMS["ladder_max_rungs"]]))


# ─── Exits ────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Exit:
    rule: str
    exit_bar: int
    exit_price: float
    exit_reason: str            # stop | target | ratchet_stop | close
    max_rung: int               # targets touched, in order, through the exit bar
    mfe: float                  # the most favourable touch from the fill bar through the exit bar
    r: float                    # (exit_price - fill) / (fill - stop), signed by side


def _walk(bars: SideBars, side: str, fill_bar: int, fill: float, stop: float,
          targets: Sequence[float], *, ratchet: bool, exit_on_t1: bool, rule: str) -> Exit:
    """The one bar walk the three exit rules share, from the fill bar on the
    touch columns. On every bar, in order: the current stop (exit at its price
    on the fill bar, else at the lesser of the stop and the bar's open, a gap
    through it), then the targets touched in order (a bar can touch several),
    then T1 as an exit when *exit_on_t1*, then the stop moved when *ratchet*:
    to the fill once T1 is touched, to T(k-1) once Tk is touched, never back.
    A bar that touches both the stop and a target counts the stop first (the
    resolver's tie rule). Otherwise the last bar's close.
    """
    sign = direction_sign(side)
    n = len(bars)
    if fill_bar is None or not 0 <= fill_bar < n:
        raise ValueError(f"fill_bar {fill_bar} is outside the session")
    if not (math.isfinite(fill) and math.isfinite(stop)):
        raise ValueError("fill and stop must be finite prices")
    risk = sign * (fill - stop)
    if risk <= 0:
        raise ValueError("the fill is at or beyond the stop: no trade to walk")
    ladder = [float(t) for t in targets]
    if any(not math.isfinite(t) for t in ladder):
        raise ValueError("every target must be a finite price")
    favourable = _touch(bars, side)
    adverse = _adverse(bars, side)
    better = max if sign == 1 else min

    def r_of(price: float) -> float:
        return sign * (price - fill) / risk

    current = stop
    moved = False
    reached = 0
    extreme = fill
    for i in range(fill_bar, n):
        if sign * (adverse[i] - current) <= 0:
            price = current if i == fill_bar else (min(current, bars.open[i]) if sign == 1
                                                   else max(current, bars.open[i]))
            while reached < len(ladder) and sign * (favourable[i] - ladder[reached]) >= 0:
                reached += 1
            extreme = better(extreme, float(favourable[i]))
            reason = "ratchet_stop" if moved else "stop"
            return Exit(rule, i, float(price), reason, reached, extreme, r_of(float(price)))
        while reached < len(ladder) and sign * (favourable[i] - ladder[reached]) >= 0:
            reached += 1
        extreme = better(extreme, float(favourable[i]))
        if exit_on_t1 and reached >= 1:
            return Exit(rule, i, ladder[0], "target", reached, extreme, r_of(ladder[0]))
        if ratchet and reached >= 1:
            level = fill if reached == 1 else ladder[reached - 2]
            new = better(current, level)
            if new != current:
                current, moved = new, True
    last = float(bars.close[n - 1])
    return Exit(rule, n - 1, last, "close", reached, extreme, r_of(last))


def exit_t1_or_loss(bars: SideBars, side: str, *, fill_bar: int, fill: float, stop: float,
                    targets: Sequence[float]) -> Exit:
    """Rule t1-or-loss-v1: out at the first bar whose touch crosses the stop
    or T1, the stop first on a bar that crosses both, else the last close."""
    return _walk(bars, side, fill_bar, fill, stop, targets, ratchet=False, exit_on_t1=True,
                 rule=EXIT_T1_OR_LOSS)


def exit_ratchet(bars: SideBars, side: str, *, fill_bar: int, fill: float, stop: float,
                 targets: Sequence[float]) -> Exit:
    """Rule ratchet-v1: the stop moves to the fill when T1 is touched and to
    T(k-1) when Tk is touched; out on a touch of the current stop, else the
    last close."""
    return _walk(bars, side, fill_bar, fill, stop, targets, ratchet=True, exit_on_t1=False,
                 rule=EXIT_RATCHET)


def exit_hold(bars: SideBars, side: str, *, fill_bar: int, fill: float, stop: float,
              targets: Sequence[float]) -> Exit:
    """Rule hold-v1: out on the original stop, else the last close. The
    targets are counted (max_rung) but never exit."""
    return _walk(bars, side, fill_bar, fill, stop, targets, ratchet=False, exit_on_t1=False,
                 rule=EXIT_HOLD)


ExitRule = Callable[..., Exit]

EXIT_RULES: dict[str, ExitRule] = {
    EXIT_T1_OR_LOSS: exit_t1_or_loss,
    EXIT_RATCHET: exit_ratchet,
    EXIT_HOLD: exit_hold,
}
ENTRY_RULES = {ENTRY_CONFIRMED_CLOSE: entry_confirmed_close,
               ENTRY_CONFIRMED_CLOSE_ANY_OPEN: entry_confirmed_close_any_open}
FILTER_RULES = {FILTER_DAY_TYPE: filter_day_type}
STOP_RULES = {STOP_STRUCTURAL: stop_structural, STOP_FIVE_MINUTE_FLOORED: stop_five_minute_floored}
LADDER_RULES = {LADDER_BRIEF: ladder_brief, LADDER_GUIDES_ON_BLANK: ladder_guides_on_blank}
