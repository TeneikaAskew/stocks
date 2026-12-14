"""The level study's entry, filter, stop and exit rules as versioned variants
(FEAT-STRAT-001), and the ladders the exits walk.

Spec: docs/superpowers/specs/2026-11-30-feat-strat-001-level-study-rules.md
(Design 1); the any-open entry and the ladders are the variants spec's
(Design 2 and 3); the level set, the trigger rules and the longer ladders
and the second attempt's entry are the reruns spec's
(docs/superpowers/specs/2026-12-12-feat-strat-001-level-study-reruns.md,
Design 1 to 4). Each rule is a pure function over one side's regular-session bars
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
from typing import Callable, Iterable, Optional, Sequence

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
TRIGGER_BRIEF = "brief-trigger-v1"
TRIGGER_NEAREST_ANY = "nearest-any-v1"
TRIGGER_NEAREST_ANY_FLOORED = "nearest-any-floored-v1"
TRIGGER_NEAREST_STRUCTURAL = "nearest-structural-v1"
LADDER_BRIEF = "brief-v1"
LADDER_GUIDES_ON_BLANK = "guides-on-blank-v1"
LADDER_FULL = "full-v1"
LADDER_NEAREST_FIRST = "nearest-first-v1"
LADDER_BRIEF_PLUS_GUIDES = "brief-plus-guides-v1"
LADDER_BRIEF_PLUS_MIDS = "brief-plus-mids-v1"
LADDER_BUILDER_UNSPACED = "builder-unspaced-v1"
# The gates of a second attempt: which first attempts are followed by one.
REENTRY_NONE = "none"
REENTRY_AFTER_STOP = "after-stop-v1"
REENTRY_AFTER_LOSING_RATCHET = "after-losing-ratchet-v1"
REENTRY_RULES = (REENTRY_NONE, REENTRY_AFTER_STOP, REENTRY_AFTER_LOSING_RATCHET)

# Every parameter a rule reads. A changed value is a new rule version.
PARAMS = {
    "group_bars": 5,            # bars per confirming group (bars 1-5, 6-10, ...)
    "entry_cutoff_minute": 120,  # a fill after this minute (11:30 ET) is late_cross
    "late_minute": 60,           # day-type: a fill after this minute (10:30 ET) ...
    "flat_range_atr": 0.5,       # ... with the range so far under this many ATR is late_and_flat
    "min_risk_atr": 0.10,        # five-minute stop: at least this far from the fill
    "ladder_max_rungs": 3,       # guides-on-blank: at most this many guides on a blank side
    "trigger_min_atr": 0.10,     # nearest-any-floored: a level must be more than this far from the reference
}

# A price tolerance, not a parameter. A level is strictly beyond a price p by
# a distance d when sign * (level - p) > d + LEVEL_TOLERANCE. Prices are
# floats: 250.33 - 250.00 is 0.3300000000000125, so without the tolerance a
# level exactly on a line in decimal would fall on its far side in binary.
LEVEL_TOLERANCE = 1e-9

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


def _confirmed_close(bars: SideBars, side: str, trigger: float, *, rule: str, opening_gap: bool,
                     from_close_bar: int = 0) -> Entry:
    """The group scan the confirmed-close entries share; *opening_gap* is the
    first-bar check, the one thing the two rules differ in. A group whose
    closing bar's index is below *from_close_bar* is passed over: a second
    attempt's scan starts at the first attempt's exit bar. With the default
    every group is read."""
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
        if close_bar < from_close_bar:
            continue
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


def second_entry(bars: SideBars, side: str, *, trigger: float, gate: str, first_exit: "Exit",
                 entry_rule: str) -> Optional[Entry]:
    """The entry of a side's second attempt, or None when *gate* does not
    name the first attempt.

    *first_exit* is the first attempt's ratchet-v1 exit, which both gates
    read. ``none`` names no first attempt. ``after-stop-v1`` names one whose
    exit reason is ``stop``: it ended at its original stop.
    ``after-losing-ratchet-v1`` names one whose R is below zero, which also
    takes a first attempt that touched T1 and then lost at the moved stop.

    For a first attempt the gate names, the entry is the confirmed-close
    scan from the exit bar on: the first complete five-minute group whose
    closing bar is at or after the first attempt's exit bar and whose close
    is strictly beyond the trigger, filled at the next bar's open. No close
    before the exit bar is read. The status is ``entered``, ``no_cross``
    (no such group with a bar after it) or ``late_cross`` (the second fill
    is after PARAMS['entry_cutoff_minute']). There is no opening-gap check
    on a second pass: the first attempt already entered. The entry records
    *entry_rule*, the rule of the first attempt, as its own.
    """
    if gate not in REENTRY_RULES:
        raise ValueError(f"unknown re-entry gate {gate!r}; the gates are {list(REENTRY_RULES)}")
    if first_exit.rule != EXIT_RATCHET:
        raise ValueError(f"a re-entry gate reads the first attempt's {EXIT_RATCHET} exit, got {first_exit.rule!r}")
    if entry_rule not in (ENTRY_CONFIRMED_CLOSE, ENTRY_CONFIRMED_CLOSE_ANY_OPEN):
        raise ValueError(f"a second attempt is a confirmed-close scan; entry rule {entry_rule!r} is not one")
    if not 0 <= first_exit.exit_bar < len(bars):
        raise ValueError(f"the first attempt's exit bar {first_exit.exit_bar} is outside the session")
    if not math.isfinite(first_exit.r):
        raise ValueError("the first attempt's exit has no finite R to judge")
    if gate == REENTRY_NONE:
        return None
    if gate == REENTRY_AFTER_STOP:
        named = first_exit.exit_reason == "stop"
    else:
        named = first_exit.r < 0
    if not named:
        return None
    return _confirmed_close(bars, side, trigger, rule=entry_rule, opening_gap=False,
                            from_close_bar=first_exit.exit_bar)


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


# --- The level set and the trigger rules -----------------------------------

@dataclass(frozen=True)
class LevelSet:
    """The named prices a session's rules may read, merged at the cent.

    ``levels`` is a tuple of ``(price, names)``, lowest price first: each
    price is at the cent and ``names`` is the sorted tuple of the distinct
    names at that cent. A session whose guides the map does not give in both
    directions has no level set: ``LEVELS_UNAVAILABLE``, status
    ``guides_unavailable`` and no level (CLAUDE.md 3.7: never a set built
    without the guides).
    """
    status: str                 # ok | guides_unavailable
    levels: tuple               # ((price, (name, ...)), ...), lowest price first

    def __post_init__(self) -> None:
        if self.status not in ("ok", "guides_unavailable"):
            raise ValueError(f"a level set is ok or guides_unavailable, got {self.status!r}")
        if self.status != "ok" and self.levels:
            raise ValueError("an unavailable level set holds no level")


LEVELS_UNAVAILABLE = LevelSet("guides_unavailable", ())


def level_set(pairs: Iterable[tuple]) -> LevelSet:
    """An ok ``LevelSet`` from ``(name, price)`` pairs: each price rounded to
    the cent, the pairs at one cent merged into one level that keeps every
    name. A price that is not finite or a name that is empty is refused."""
    by_cent: dict = {}
    for name, price in pairs:
        if not isinstance(name, str) or not name:
            raise ValueError(f"a level needs a name, got {name!r}")
        if price is None or isinstance(price, bool):
            raise ValueError(f"level {name!r} has no finite price: {price!r}")
        value = float(price)
        if not math.isfinite(value):
            raise ValueError(f"level {name!r} has no finite price: {price!r}")
        by_cent.setdefault(round(value, 2), set()).add(name)
    return LevelSet("ok", tuple((cent, tuple(sorted(names))) for cent, names in sorted(by_cent.items())))


@dataclass(frozen=True)
class Trigger:
    rule: str
    status: str                 # ok | no_trigger | no_stop | guides_unavailable
    trigger: Optional[float]    # a nearest-level rule: None when it has no trigger for the side.
                                # brief-trigger-v1: the map's own value, passed through unchanged
                                # under every status (no_trigger included), so that a default
                                # run's row holds what the map holds
    stop: Optional[float]       # a nearest-level rule: None when it has no stop for the side.
                                # brief-trigger-v1: the map's own value, unchanged
    names: tuple                # the names at the trigger's cent; empty under brief-trigger-v1


def _strictly_beyond(sign: int, level: float, price: float, distance: float = 0.0) -> bool:
    """Whether *level* is more than *distance* beyond *price* in the direction
    of *sign*, by the price tolerance."""
    return sign * (level - price) > distance + LEVEL_TOLERANCE


def _nearest_beyond(levels: Sequence[tuple], sign: int, price: float, distance: float = 0.0) -> Optional[tuple]:
    """The ``(price, names)`` level nearest *price* among those strictly more
    than *distance* beyond it in the direction of *sign*; None when there is
    none."""
    beyond = [level for level in levels if _strictly_beyond(sign, level[0], price, distance)]
    if not beyond:
        return None
    return min(beyond, key=lambda level: sign * (level[0] - price))


def _is_structural(name: str) -> bool:
    """A prior day, week, month, quarter or year high, low or close: a name
    that begins P and ends H, L or C, the premarket pair (PMK_H, PMK_L)
    excluded."""
    return name.startswith("P") and not name.startswith("PMK") and name.endswith(("H", "L", "C"))


def _trigger_nearest(rule: str, side: str, *, reference: Optional[float], atr: Optional[float],
                     levels: Optional[LevelSet], min_atr: float, structural_only: bool) -> Trigger:
    """The scan the nearest-level triggers share. The trigger is the level
    nearest the reference among those strictly more than *min_atr* ATR beyond
    it in the side's direction; the stop is the same on the other side of the
    reference, so a CALL's stop is the PUT's trigger under the same rule.
    With *structural_only* both are taken from the levels that carry at least
    one structural name."""
    sign = direction_sign(side)
    if levels is None:
        raise ValueError(f"{rule} needs a level set")
    if levels.status != "ok":
        return Trigger(rule, "guides_unavailable", None, None, ())
    if reference is None or not math.isfinite(reference):
        raise ValueError("reference must be a finite price")
    if atr is None or not math.isfinite(atr) or atr <= 0:
        raise ValueError("atr must be a positive finite value")
    candidates = [level for level in levels.levels
                  if not structural_only or any(_is_structural(name) for name in level[1])]
    distance = min_atr * atr
    ahead = _nearest_beyond(candidates, sign, reference, distance)
    behind = _nearest_beyond(candidates, -sign, reference, distance)
    stop = None if behind is None else behind[0]
    if ahead is None:
        return Trigger(rule, "no_trigger", None, stop, ())
    if behind is None:
        return Trigger(rule, "no_stop", ahead[0], None, ahead[1])
    return Trigger(rule, "ok", ahead[0], stop, ahead[1])


def trigger_brief(side: str, *, reference: Optional[float], atr: Optional[float], levels: Optional[LevelSet],
                  map_trigger: Optional[float], map_stop: Optional[float]) -> Trigger:
    """Rule brief-trigger-v1: the map's trigger and stop, unchanged and not
    rounded. ``no_trigger`` when the map gives the side no trigger. A map
    with a trigger and no stop is ``ok`` with the stop None: the stop rule is
    where such a side is skipped. The level set, the reference and the ATR
    are never read."""
    direction_sign(side)
    if map_trigger is None or not math.isfinite(map_trigger):
        return Trigger(TRIGGER_BRIEF, "no_trigger", map_trigger, map_stop, ())
    return Trigger(TRIGGER_BRIEF, "ok", map_trigger, map_stop, ())


def trigger_nearest_any(side: str, *, reference: Optional[float], atr: Optional[float],
                        levels: Optional[LevelSet], map_trigger: Optional[float],
                        map_stop: Optional[float]) -> Trigger:
    """Rule nearest-any-v1: the trigger is the level nearest the reference
    strictly beyond it in the trade's direction, the stop the level nearest
    the reference strictly on the other side. ``no_trigger`` with no level
    beyond the reference (the stop, when there is one, is still returned),
    ``no_stop`` with a trigger and no level on the other side,
    ``guides_unavailable`` when the level set is given as unavailable. The
    map's own trigger and stop are never read."""
    return _trigger_nearest(TRIGGER_NEAREST_ANY, side, reference=reference, atr=atr, levels=levels,
                            min_atr=0.0, structural_only=False)


def trigger_nearest_any_floored(side: str, *, reference: Optional[float], atr: Optional[float],
                                levels: Optional[LevelSet], map_trigger: Optional[float],
                                map_stop: Optional[float]) -> Trigger:
    """Rule nearest-any-floored-v1: nearest-any-v1 among the levels strictly
    more than PARAMS['trigger_min_atr'] ATR from the reference, on both
    sides of it."""
    return _trigger_nearest(TRIGGER_NEAREST_ANY_FLOORED, side, reference=reference, atr=atr, levels=levels,
                            min_atr=PARAMS["trigger_min_atr"], structural_only=False)


def trigger_nearest_structural(side: str, *, reference: Optional[float], atr: Optional[float],
                               levels: Optional[LevelSet], map_trigger: Optional[float],
                               map_stop: Optional[float]) -> Trigger:
    """Rule nearest-structural-v1: nearest-any-v1 over the levels that carry
    a prior-period high, low or close name. A cent such a name shares with
    another name counts, and the trigger's names are every name at its
    cent."""
    return _trigger_nearest(TRIGGER_NEAREST_STRUCTURAL, side, reference=reference, atr=atr, levels=levels,
                            min_atr=0.0, structural_only=True)


# ─── Ladders ──────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Ladder:
    rule: str
    status: str                 # ok | no_targets | guides_unavailable
    source: Optional[str]       # brief | guides | levels | levels-on-blank | nearest-first |
                                # brief+guides | brief+mids | unspaced | unspaced-on-blank;
                                # None when the side has no ladder
    targets: tuple              # the prices the exits walk, in ladder order


def _finite_prices(prices: Sequence[float], what: str) -> tuple:
    out = tuple(float(p) for p in prices)
    if any(not math.isfinite(p) for p in out):
        raise ValueError(f"every {what} must be a finite price")
    return out


def ladder_brief(side: str, *, trigger: float, targets: Sequence[float],
                 guides: Optional[Sequence[float]], levels: Optional[LevelSet] = None,
                 ranges: Optional[Sequence[tuple]] = None,
                 unspaced: Optional[Sequence[float]] = None) -> Ladder:
    """Rule brief-v1: the side's map targets, in the map's order. A side the
    map gives no target is ``no_targets``. The guides are never read, nor
    are *levels*, *ranges* and *unspaced*, the inputs of the other ladders."""
    direction_sign(side)
    if trigger is None or not math.isfinite(trigger):
        raise ValueError("trigger must be a finite price")
    ladder = _finite_prices(targets, "target")
    if not ladder:
        return Ladder(LADDER_BRIEF, "no_targets", None, ())
    return Ladder(LADDER_BRIEF, "ok", "brief", ladder)


def ladder_guides_on_blank(side: str, *, trigger: float, targets: Sequence[float],
                           guides: Optional[Sequence[float]], levels: Optional[LevelSet] = None,
                           ranges: Optional[Sequence[tuple]] = None,
                           unspaced: Optional[Sequence[float]] = None) -> Ladder:
    """Rule guides-on-blank-v1: a side with map targets keeps them (source
    ``brief``). A side with none takes the map's ATR guides strictly beyond
    its trigger in the trade's direction, nearest first, at most
    PARAMS['ladder_max_rungs'] (source ``guides``); ``no_targets`` when no
    guide lies beyond the trigger. *guides* is None when the map does not
    give the side's guides: such a blank side cannot be judged and is
    ``guides_unavailable`` (CLAUDE.md 3.7: not "no guide beyond the trigger").
    *levels*, *ranges* and *unspaced* are the other ladders' inputs and are
    never read.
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


def ladder_full(side: str, *, trigger: float, targets: Sequence[float],
                guides: Optional[Sequence[float]], levels: Optional[LevelSet] = None,
                ranges: Optional[Sequence[tuple]] = None,
                unspaced: Optional[Sequence[float]] = None) -> Ladder:
    """Rule full-v1: every level of the set strictly beyond the trigger in
    the trade's direction, nearest first, with no cap on rungs. A side the
    map gives no target is traded too when a level lies beyond its trigger:
    the source says which (``levels`` with map targets, ``levels-on-blank``
    without). ``no_targets`` when no level lies beyond the trigger;
    ``guides_unavailable`` when the level set is given as unavailable
    (CLAUDE.md 3.7: the map's own targets never stand in for it). A call
    without a level set is refused. The map's targets are read only for the
    source, and the guides only as members of the level set."""
    sign = direction_sign(side)
    if trigger is None or not math.isfinite(trigger):
        raise ValueError("trigger must be a finite price")
    rule = LADDER_FULL
    given = _finite_prices(targets, "target")
    if levels is None:
        raise ValueError(f"{rule} needs a level set")
    if levels.status != "ok":
        return Ladder(rule, "guides_unavailable", None, ())
    beyond = sorted((price for price, _names in levels.levels if _strictly_beyond(sign, price, trigger)),
                    key=lambda price: sign * (price - trigger))
    if not beyond:
        return Ladder(rule, "no_targets", None, ())
    return Ladder(rule, "ok", "levels" if given else "levels-on-blank", tuple(beyond))


def ladder_nearest_first(side: str, *, trigger: float, targets: Sequence[float],
                         guides: Optional[Sequence[float]], levels: Optional[LevelSet] = None,
                         ranges: Optional[Sequence[tuple]] = None,
                         unspaced: Optional[Sequence[float]] = None) -> Ladder:
    """Rule nearest-first-v1: the nearest level of the set strictly beyond
    the trigger, then the map's targets strictly beyond that rung, in the
    map's order and at the map's prices. When no level lies beyond the
    trigger the ladder is the map's targets unchanged. A side the map gives
    no target is ``no_targets``. A side with targets needs the level set:
    ``guides_unavailable`` when it is given as unavailable, and a call
    without one is refused."""
    sign = direction_sign(side)
    if trigger is None or not math.isfinite(trigger):
        raise ValueError("trigger must be a finite price")
    rule = LADDER_NEAREST_FIRST
    given = _finite_prices(targets, "target")
    if not given:
        return Ladder(rule, "no_targets", None, ())
    if levels is None:
        raise ValueError(f"{rule} needs a level set")
    if levels.status != "ok":
        return Ladder(rule, "guides_unavailable", None, ())
    nearest = _nearest_beyond(levels.levels, sign, trigger)
    if nearest is None:
        return Ladder(rule, "ok", "nearest-first", given)
    first = nearest[0]
    return Ladder(rule, "ok", "nearest-first",
                  (first,) + tuple(t for t in given if _strictly_beyond(sign, t, first)))


def _merged_at_the_cent(sign: int, trigger: float, targets: tuple, added: Sequence[float]) -> tuple:
    """The map's targets at the map's prices, with each *added* price at its
    cent when that cent is strictly beyond the trigger and no map target or
    earlier added price holds it; ordered by distance beyond the trigger,
    nearest first, with no cap."""
    held = {round(target, 2) for target in targets}
    extra = []
    for price in added:
        cent = round(price, 2)
        if cent in held or not _strictly_beyond(sign, cent, trigger):
            continue
        held.add(cent)
        extra.append(cent)
    return tuple(sorted(targets + tuple(extra), key=lambda price: sign * (price - trigger)))


def ladder_brief_plus_guides(side: str, *, trigger: float, targets: Sequence[float],
                             guides: Optional[Sequence[float]], levels: Optional[LevelSet] = None,
                             ranges: Optional[Sequence[tuple]] = None,
                             unspaced: Optional[Sequence[float]] = None) -> Ladder:
    """Rule brief-plus-guides-v1: the map's targets and the map's ATR guides
    beyond the trigger, merged at the cent, nearest first, with no cap. A
    guide at a map target's cent is not a second rung and the map's price is
    kept. A side the map gives no target is ``no_targets``. *guides* is None
    when the map does not give the side's guides: ``guides_unavailable``
    (CLAUDE.md 3.7: the map's own ladder does not stand in for the merged
    one). The level set is never read."""
    sign = direction_sign(side)
    if trigger is None or not math.isfinite(trigger):
        raise ValueError("trigger must be a finite price")
    rule = LADDER_BRIEF_PLUS_GUIDES
    given = _finite_prices(targets, "target")
    if not given:
        return Ladder(rule, "no_targets", None, ())
    if guides is None:
        return Ladder(rule, "guides_unavailable", None, ())
    return Ladder(rule, "ok", "brief+guides",
                  _merged_at_the_cent(sign, trigger, given, _finite_prices(guides, "guide")))


def ladder_brief_plus_mids(side: str, *, trigger: float, targets: Sequence[float],
                           guides: Optional[Sequence[float]], levels: Optional[LevelSet] = None,
                           ranges: Optional[Sequence[tuple]] = None,
                           unspaced: Optional[Sequence[float]] = None) -> Ladder:
    """Rule brief-plus-mids-v1: the map's targets and the midpoints of the
    ranges given (the prior day, week and month and the premarket range)
    beyond the trigger, at the cent, nearest first, with no cap. *ranges* is
    a sequence of ``(label, top, bottom)``; a range with either end None has
    no midpoint and is left out, never estimated (the caller counts it). A
    side the map gives no target is ``no_targets``. A call without *ranges*
    is refused. Neither the guides nor the level set is read."""
    sign = direction_sign(side)
    if trigger is None or not math.isfinite(trigger):
        raise ValueError("trigger must be a finite price")
    rule = LADDER_BRIEF_PLUS_MIDS
    given = _finite_prices(targets, "target")
    if not given:
        return Ladder(rule, "no_targets", None, ())
    if ranges is None:
        raise ValueError(f"{rule} needs the range ends")
    mids = []
    for label, top, bottom in ranges:
        if top is None or bottom is None:
            continue
        ends = _finite_prices((top, bottom), f"end of the {label} range")
        mids.append((ends[0] + ends[1]) / 2)
    return Ladder(rule, "ok", "brief+mids", _merged_at_the_cent(sign, trigger, given, mids))


def ladder_builder_unspaced(side: str, *, trigger: float, targets: Sequence[float],
                            guides: Optional[Sequence[float]], levels: Optional[LevelSet] = None,
                            ranges: Optional[Sequence[tuple]] = None,
                            unspaced: Optional[Sequence[float]] = None) -> Ladder:
    """Rule builder-unspaced-v1: the map's ``targets_unspaced`` (the
    builder's own ladder at spacing 0), in the map's order and at the map's
    prices, with no cap. A side the map gives no target is traded too when
    the unspaced ladder holds a rung: the source says which (``unspaced``
    with map targets, ``unspaced-on-blank`` without). ``no_targets`` when it
    is empty. A map that does not carry the key is refused by name. Neither
    the guides nor the level set is read."""
    direction_sign(side)
    if trigger is None or not math.isfinite(trigger):
        raise ValueError("trigger must be a finite price")
    rule = LADDER_BUILDER_UNSPACED
    given = _finite_prices(targets, "target")
    if unspaced is None:
        raise ValueError("builder-unspaced-v1 needs the map's targets_unspaced, which this map does not carry")
    ladder = _finite_prices(unspaced, "unspaced target")
    if not ladder:
        return Ladder(rule, "no_targets", None, ())
    return Ladder(rule, "ok", "unspaced" if given else "unspaced-on-blank", ladder)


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
LADDER_RULES = {LADDER_BRIEF: ladder_brief, LADDER_GUIDES_ON_BLANK: ladder_guides_on_blank,
                LADDER_FULL: ladder_full, LADDER_NEAREST_FIRST: ladder_nearest_first,
                LADDER_BRIEF_PLUS_GUIDES: ladder_brief_plus_guides,
                LADDER_BRIEF_PLUS_MIDS: ladder_brief_plus_mids,
                LADDER_BUILDER_UNSPACED: ladder_builder_unspaced}

TriggerRule = Callable[..., Trigger]

TRIGGER_RULES: dict[str, TriggerRule] = {
    TRIGGER_BRIEF: trigger_brief,
    TRIGGER_NEAREST_ANY: trigger_nearest_any,
    TRIGGER_NEAREST_ANY_FLOORED: trigger_nearest_any_floored,
    TRIGGER_NEAREST_STRUCTURAL: trigger_nearest_structural,
}
