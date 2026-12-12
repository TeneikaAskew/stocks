"""The level study's trades command (FEAT-STRAT-001).

Spec: docs/superpowers/specs/2026-11-30-feat-strat-001-level-study-rules.md
(Design 2); the clean-bar touch source, the any-open entry, the ladders and
the ``opened_through`` column are the variants spec's (Design 1, 2, 3 and 5);
the trigger rules, the level set, the longer ladders and the second attempt
are the reruns spec's
(docs/superpowers/specs/2026-12-12-feat-strat-001-level-study-reruns.md,
Design 1 to 4).
Runs the versioned rules of ``lib.playbook_rules`` per side per
session over a maps ledger and stored 1-minute bars, and writes one CSV row
per side per session (and, under ``--reentry``, one more for a side's second
attempt) plus a manifest. This command only assembles inputs
and writes the ledger: every rule lives in ``lib.playbook_rules``
(REQ-REPLAY-001: no bar loop here).

Usage::

    python -m scripts.analysis.level_study.trades --maps <dir|file> --bars-dir <dir> \\
        --entry confirmed-close-v1 --filter day-type-v1 --stop structural-v1 \\
        --exits t1-or-loss-v1,ratchet-v1,hold-v1 --touch raw --out <dir> \\
        [--ladder brief-v1] [--trigger brief-trigger-v1] [--levels map] \\
        [--reentry none]

Inputs
------
``--maps``: the maps ledger, one JSON line per ticker-day with ``symbol``,
``day`` (YYYY-MM-DD), ``atr`` and ``sides`` holding ``CALL`` and ``PUT``, each
with ``trigger``, ``stop`` (price or null) and ``targets`` (a list of
``{"price": ...}`` in ladder order). A file, or a directory of ``*.jsonl``
files. The census ledgers of the study record carry exactly this schema and
the maps command's ledger keeps these keys. The maps command's ledger also
writes ``status`` on every line: a day whose status is not ``ok`` has no map
to trade (its line may hold no ``atr`` and no ``sides``), and both its sides
are rows with that status as their reason. A census record carries no status:
each one is a map. The rows of a day with no map to trade come from the maps
alone: a month's bars are read only when a day in it can be traded, and a
tradable day whose month has no bar file raises.

``--bars-dir``: ``<SYMBOL>-YYYY-MM.parquet`` files of stored 1-minute bars
with ``ts`` (tz-aware UTC), ``open``, ``high``, ``low``, ``close``. A
session's bars are those from 09:30 ET to the exchange's close for that day
(``lib.eastern_time.session_close``: 13:00 ET on a half day).

``--touch``: ``raw`` fills the rules' ``touch_high``/``touch_low`` from the
stored high and low. ``touch-extremes-v1`` fills them from
``lib.bar_prints.touch_extremes`` over the session's regular-session bars
(what production's resolver walks): a flagged side walks the bar's own
nearest price inside its minute, never the print. A stored session is whole,
so the helper judges every bar; a session with a bar it leaves unjudged, or
with a flagged bar that has no touch value, is refused by name. Fills read
the stored open and close under both. The choice and the session's flagged
bar-side count (0 under raw) are on every row of a session with bars.

``--ladder``: ``brief-v1`` (the default) walks the side's map targets and
skips a side with none as no_targets. ``guides-on-blank-v1`` gives a side
with no map target the map's ATR guides strictly beyond its trigger in the
trade's direction, nearest first, at most three; T1 to T3 on such a row are
those guides and ``ladder_source`` says ``guides``. The map's ``guides``
hold ``up`` and ``down`` lists of prices (the census ledgers) or of rung
records with a ``price`` (the maps command's ledger, with its statuses).
The reruns spec's ladders have no cap on rungs. ``full-v1``: every level of
the session's level set beyond the trigger, nearest first; a side with no map
target is traded too (``ladder_source`` ``levels-on-blank``, against
``levels``). ``nearest-first-v1``: the nearest level of the set beyond the
trigger, then the map's targets beyond it. ``brief-plus-guides-v1``: the
map's targets and its guides beyond the trigger. ``brief-plus-mids-v1``: the
map's targets and the midpoints of the prior day, week and month ranges
(``PDH`` and ``PDL``, ``PWH`` and ``PWL``, ``PMH`` and ``PML``, read by name
from the map's ``levels``, never from ``extra``) and of the premarket range
(``pre_high`` and ``pre_low``); a midpoint whose range end the map does not
carry is left out and counted in the manifest (``midpoints_left_out``, once a
session with bars), never estimated. Those three skip a side with no map
target as no_targets. ``builder-unspaced-v1``: the side's
``targets_unspaced`` in the map's order (``unspaced``, or
``unspaced-on-blank`` on a side with no map target); a map with an ok record
whose side has no such key is refused by name. T1 to T3 hold the first three
rungs of the ladder the exits walked and ``ladder_rungs`` counts all of them;
there is no T4 column.

Ledger (CLAUDE.md 3.7)
----------------------
A side that is not traded stays on the ledger with ``entry_status`` and
``skip_reason`` (the map's status when it is not ``ok``, no_trigger,
opened_through, no_cross, late_cross, opposite_printed_first, late_and_flat,
opposite_trigger_unavailable, no_stop, fill_beyond_stop, no_targets,
guides_unavailable, no_bars). ``opened_through`` says whether the session's
first bar opens at or beyond the side's trigger, under either entry rule
(empty when the side has no trigger or the session no bars), and
``ladder_source`` which ladder a side that reached it walked (``brief``,
``guides``, or empty). A value a side does not have is NaN, never 0. No
costs, no slippage, no sizing: R only.

``--trigger``: the rule that gives each side its trigger and its stop.
``brief-trigger-v1`` (the default) is the map's own. A nearest-level rule
(``nearest-any-v1``, ``nearest-any-floored-v1``, ``nearest-structural-v1``)
reads them from the session's level set around the map's ``reference``: the
entry and ``opened_through`` read the rule's trigger, the day-type filter the
opposite side's trigger under the same rule, and ``structural-v1`` the rule's
stop. A side the rule gives no trigger, no stop or no level set is skipped
before the entry with that status as its reason (no_trigger, no_stop,
guides_unavailable). A nearest-level rule runs with ``--ladder full-v1`` only:
any other ladder is refused by name, because the map's targets were built
from the brief's trigger.

``--levels``: which levels the level set holds. ``map`` (the default): the
map's ``levels`` (the parent-bar pair included) and its guides in both
directions, each guide under its rung's name or ``ATR guide``.
``map-and-extra``: the map's ``extra`` entries too; a map with an ok record
that has no ``extra`` is refused by name. The set is built once a session
with bars, and only when a rule reads it (a nearest-level trigger, or the
``full-v1`` or ``nearest-first-v1`` ladder): a default run builds none. A
session whose map gives no guides, or marks them or either direction as not
ok, has no level set.

The reruns spec's columns follow ``ladder_source``: ``trigger_rule`` and
``level_set`` (the two options), ``trigger_names`` (the names at the
trigger's cent, joined by ``|``; empty under ``brief-trigger-v1`` and on a
side with no trigger), ``ladder_rungs`` (the rungs of the ladder the exits
walked; empty on a row that did not reach an ok ladder), ``attempt`` (1, or 2
on a second attempt's row) and ``reentry_rule`` (the ``--reentry`` option, on
every row). ``trigger`` and ``brief_stop`` hold what the
trigger rule returned. Under a nearest-level rule a row the rule did not run
on (a day with no map to trade or no bars) holds no trigger, and a row that
never reaches the ladder no target: the map's own were built from another
trigger.

``--reentry``: whether a side may trade a second time. ``none`` (the
default): one attempt a side, the ledger of a run without the option.
``after-stop-v1``: a side whose first attempt traded and whose ratchet-v1
exit is ``stop`` (it ended at its original stop). ``after-losing-ratchet-v1``:
a side whose first attempt traded and whose ratchet-v1 R is below zero, which
also takes one that touched T1 and then lost at the moved stop. Both gates
read the first attempt's ratchet-v1 exit, so a gate without ``ratchet-v1`` in
``--exits`` is refused by name. The second attempt is
``lib.playbook_rules.second_entry``: the first complete five-minute group
whose closing bar is at or after that exit bar and whose close is strictly
beyond the same trigger, filled at the next bar's open, with the entry cutoff
at that fill. It then runs as a first attempt does, from its own fill: the
day-type filter at the second fill bar, the same stop rule (under
five-minute-floored-v1 from the second group's extreme), the same ladder and
the same exits. A second attempt that trades is one more row, straight after
the side's first: the first row's side columns, its own entry, filter, stop,
target and exit columns, and ``attempt`` 2. A second attempt that any stage
refuses (no later confirming close, the cutoff, the day-type filter, a fill at
or beyond the stop, a ladder that is not ok) writes no row and is counted by
its reason in the manifest, so every attempt 2 row is a trade. There is never
a third attempt. Every other row holds ``attempt`` 1 and, but for
``reentry_rule``, is the row a run without the option writes. The manifest
holds ``reentry`` (the option) and ``second_attempts``: ``gated`` (the first
attempts the gate named), ``written`` (the attempt 2 rows) and ``refused``
(a count by reason), with gated = written + the refused counts; null under
``none``.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Optional

import numpy as np
import pandas as pd

from lib import playbook_rules as rules
from lib.bar_prints import TOUCH_RULE_VERSION, touch_extremes
from lib.eastern_time import ET, session_close

REPO = Path(__file__).resolve().parents[3]

TOUCH_RAW = "raw"
TOUCH_SOURCES = (TOUCH_RAW, TOUCH_RULE_VERSION)
SIDES = ("CALL", "PUT")
MAX_TARGETS = 3
_BAR_COLUMNS = ("ts", "open", "high", "low", "close")
_SESSION_OPEN_MINUTE = 9 * 60 + 30

NOT_RUN = "not_run"

LEVELS_MAP = "map"
LEVELS_MAP_AND_EXTRA = "map-and-extra"
LEVEL_CHOICES = (LEVELS_MAP, LEVELS_MAP_AND_EXTRA)
# The name of a guide whose rung carries none. Equal to the clusters command's GUIDE, which this
# module cannot import (clusters imports trades); a test holds the two together.
GUIDE_NAME = "ATR guide"
# The ranges whose midpoints brief-plus-mids-v1 adds: (label, the name of the high, of the low) in
# the map's levels, and the premarket range's label. Equal to the clusters command's.
MIDPOINT_RANGES = (("PD 50%", "PDH", "PDL"), ("PW 50%", "PWH", "PWL"), ("PM 50%", "PMH", "PML"))
PREMARKET_MIDPOINT = "premarket 50%"
TARGET_COLUMNS = ("T1", "T2", "T3")
# The ladders that read the session's level set.
_LEVEL_SET_LADDERS = (rules.LADDER_FULL, rules.LADDER_NEAREST_FIRST)
# The reruns spec's columns, in ledger order, after ``ladder_source``.
RERUN_COLUMNS = ("trigger_rule", "level_set", "trigger_names", "ladder_rungs", "attempt", "reentry_rule")


# ─── Maps ─────────────────────────────────────────────────────────────────

MAP_OK = "ok"


def map_status(record: dict) -> str:
    """The day's map status: the maps command's ``status``; a census record
    carries none, and each census record is a map (``ok``)."""
    if "status" not in record:
        return MAP_OK
    return record["status"]


def _check_record(record: dict, where: str) -> None:
    for key in ("symbol", "day"):
        if key not in record:
            raise ValueError(f"{where}: map record lacks {key!r}")
    status = map_status(record)
    if not isinstance(status, str) or not status:
        raise ValueError(f"{where}: status {status!r} is not a map status")
    if status != MAP_OK:
        return  # no map to trade: the run keeps both sides with the status as their reason
    for key in ("atr", "sides"):
        if key not in record:
            raise ValueError(f"{where}: map record lacks {key!r}")
    for side in SIDES:
        if side not in record["sides"]:
            raise ValueError(f"{where}: map record lacks sides[{side!r}]")
        for key in ("trigger", "stop", "targets"):
            if key not in record["sides"][side]:
                raise ValueError(f"{where}: sides[{side!r}] lacks {key!r}")
        for target in record["sides"][side]["targets"]:
            if "price" not in target:
                raise ValueError(f"{where}: a target of sides[{side!r}] lacks 'price'")
    atr = record["atr"]
    if atr is None or not math.isfinite(atr) or atr <= 0:
        raise ValueError(f"{where}: atr {atr!r} is not a positive finite value")


def read_maps(path: Path | str) -> dict[str, dict[str, dict]]:
    """The maps ledger as {symbol: {day: record}}, from a file or a directory
    of ``*.jsonl`` files. Raises on a record that lacks a key the rules need
    or repeats a (symbol, day)."""
    path = Path(path)
    files = sorted(path.glob("*.jsonl")) if path.is_dir() else [path]
    if not files:
        raise FileNotFoundError(f"no *.jsonl maps ledger under {path}")
    out: dict[str, dict[str, dict]] = {}
    for file in files:
        with open(file) as handle:
            for number, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                record = json.loads(line)
                where = f"{file}:{number}"
                _check_record(record, where)
                days = out.setdefault(record["symbol"], {})
                if record["day"] in days:
                    raise ValueError(f"{where}: {record['symbol']} {record['day']} appears twice")
                days[record["day"]] = record
    return out


# ─── Bars ─────────────────────────────────────────────────────────────────

def _checked_bars(frame: pd.DataFrame, where: str) -> pd.DataFrame:
    missing = [c for c in _BAR_COLUMNS if c not in frame.columns]
    if missing:
        raise ValueError(f"{where}: bars lack columns {missing}")
    ts = pd.to_datetime(frame["ts"])
    if ts.dt.tz is None:
        raise ValueError(f"{where}: ts must be tz-aware (UTC)")
    frame = frame[list(_BAR_COLUMNS)].copy()
    frame["ts"] = ts.dt.tz_convert("UTC")
    return frame


def bars_files(bars_dir: Path | str, symbol: str) -> list[Path]:
    files = sorted(Path(bars_dir).glob(f"{symbol}-*.parquet"))
    if not files:
        raise FileNotFoundError(f"no {symbol}-*.parquet under {bars_dir}")
    return files


def read_symbol_bars(bars_dir: Path | str, symbol: str, months: Optional[Iterable[str]] = None) -> pd.DataFrame:
    """Every stored bar of *symbol* under *bars_dir* (or of the YYYY-MM
    *months* given), ts ascending, UTC."""
    files = bars_files(bars_dir, symbol)
    if months is not None:
        wanted = set(months)
        files = [f for f in files if f.stem[len(symbol) + 1:] in wanted]
        if not files:
            raise FileNotFoundError(f"no {symbol} bars for months {sorted(wanted)} under {bars_dir}")
    frames = [_checked_bars(pd.read_parquet(f, columns=list(_BAR_COLUMNS)), str(f)) for f in files]
    bars = pd.concat(frames, ignore_index=True).sort_values("ts", kind="stable").reset_index(drop=True)
    return bars


def session_bars(frame: pd.DataFrame, day: str) -> pd.DataFrame:
    """The regular-session bars of *day* (YYYY-MM-DD, Eastern) in *frame*:
    from 09:30 ET to the exchange's close, the close excluded. Raises when
    *day* is not a session (``session_close`` has no close to give)."""
    close = pd.Timestamp(session_close(day))
    local = pd.to_datetime(frame["ts"]).dt.tz_convert(ET)
    minute = local.dt.hour * 60 + local.dt.minute
    on_day = local.dt.strftime("%Y-%m-%d") == day
    keep = on_day & (minute >= _SESSION_OPEN_MINUTE) & (frame["ts"] < close)
    return frame.loc[keep].reset_index(drop=True)


def read_session_bars(bars_dir: Path | str, symbol: str, day: str) -> pd.DataFrame:
    """One session's regular-session stored bars from the month's file."""
    return session_bars(read_symbol_bars(bars_dir, symbol, months=[day[:7]]), day)


def sessions_by_day(bars: pd.DataFrame, days: Iterable[str]) -> dict[str, pd.DataFrame]:
    """Regular-session bars for each of *days*, from one symbol's bars.
    A day with no stored bar is absent from the result."""
    local = pd.to_datetime(bars["ts"]).dt.tz_convert(ET)
    day_key = local.dt.strftime("%Y-%m-%d")
    wanted = set(days)
    grouped = {day: group for day, group in bars[day_key.isin(wanted)].groupby(day_key[day_key.isin(wanted)])}
    out = {}
    for day in sorted(wanted):
        if day not in grouped:
            continue
        session = session_bars(grouped[day], day)
        if len(session):
            out[day] = session
    return out


# ─── Touch source ─────────────────────────────────────────────────────────

def touch_columns(bars: pd.DataFrame, source: str) -> tuple[pd.DataFrame, int]:
    """One session's bars with ``touch_high`` and ``touch_low`` filled from
    *source*, and the count of flagged bar-sides. ``raw``: the stored high and
    low, nothing flagged. ``touch-extremes-v1``: ``lib.bar_prints.touch_extremes``
    over the bars, which must be one session's regular-session bars; raises
    ValueError when the helper leaves a bar unjudged (the session is not
    whole) or gives a flagged side no touch value (a one-price bar)."""
    if source not in TOUCH_SOURCES:
        raise ValueError(f"touch source must be one of {TOUCH_SOURCES}, got {source!r}")
    out = bars.copy()
    if source == TOUCH_RAW:
        out["touch_high"] = bars["high"]
        out["touch_low"] = bars["low"]
        return out, 0
    judged = touch_extremes(bars)
    unjudged = ~judged["judged"].to_numpy(dtype=bool)
    if unjudged.any():
        raise ValueError(f"{int(unjudged.sum())} bar(s) unjudged under {source} ({_minutes_et(bars, unjudged)} ET): "
                         "the stored session is not whole")
    touch_high = judged["touch_high"].to_numpy(dtype=float)
    touch_low = judged["touch_low"].to_numpy(dtype=float)
    untouched = np.isnan(touch_high) | np.isnan(touch_low)
    if untouched.any():
        raise ValueError(f"{int(untouched.sum())} flagged bar(s) with no price inside the minute "
                         f"({_minutes_et(bars, untouched)} ET) have no touch value under {source}")
    out["touch_high"] = touch_high
    out["touch_low"] = touch_low
    return out, int(judged["high_flagged"].sum() + judged["low_flagged"].sum())


def _minutes_et(bars: pd.DataFrame, mask: np.ndarray) -> str:
    return ", ".join(pd.DatetimeIndex(bars.loc[mask, "ts"]).tz_convert(ET).strftime("%H:%M"))


# ─── One side ─────────────────────────────────────────────────────────────

def exit_slug(rule: str) -> str:
    """Column prefix of an exit rule: ``t1-or-loss-v1`` -> ``t1_or_loss``."""
    base = rule.rsplit("-v", 1)[0] if "-v" in rule else rule
    return base.replace("-", "_")


def _targets(record_side: dict) -> list[float]:
    return [float(t["price"]) for t in record_side["targets"][:MAX_TARGETS]]


def _guide_price(guide, where: str) -> float:
    price = guide.get("price") if isinstance(guide, dict) else guide
    if isinstance(price, bool) or not isinstance(price, (int, float)) or not math.isfinite(price):
        raise ValueError(f"{where}: guide {guide!r} is not a price or a rung with a finite price")
    return float(price)


def _guides(record: dict, side: str) -> Optional[list[float]]:
    """The map's ATR guides as prices, ``up`` and ``down`` together (the
    ladder rule keeps those beyond the trigger). None when the map does not
    give the side's guides: no ``guides`` on the record, a guides ``status``
    that is not ok, or the status of the side's own direction (``up_status``
    for a CALL, ``down_status`` for a PUT) not ok. A census record's guides
    carry no status, as its map carries none: they are given. Each guide is a
    price or a rung record with a ``price``; anything else raises."""
    where = f"{record['symbol']} {record['day']}"
    guides = record.get("guides")
    if guides is None:
        return None
    if not isinstance(guides, dict) or "up" not in guides or "down" not in guides:
        raise ValueError(f"{where}: the map's guides are not a record with 'up' and 'down'")
    own = "up_status" if side == "CALL" else "down_status"
    for key in ("status", own):
        if key in guides and guides[key] != MAP_OK:
            return None
    return [_guide_price(guide, where) for guide in list(guides["up"]) + list(guides["down"])]


def _ranges(record: dict) -> list[tuple[str, Optional[float], Optional[float]]]:
    """The ranges brief-plus-mids-v1 takes midpoints of, as ``(label, top,
    bottom)``: the prior day, week and month ranges read by name from the
    record's ``levels`` (the first entry of a name; never from ``extra``) and
    the premarket range from ``pre_high`` and ``pre_low``. An end the record
    does not carry is None: the rule leaves that midpoint out and the run
    counts it. A record with no ``levels`` key is refused by name: an absent
    key is a malformed map, not a session without ranges."""
    if "levels" not in record:
        raise ValueError(f"{record.get('symbol')} {record.get('day')}: map record lacks 'levels', "
                         f"which {rules.LADDER_BRIEF_PLUS_MIDS} reads its ranges from")
    by_name: dict[str, Optional[float]] = {}
    for item in record["levels"]:
        if isinstance(item, dict) and "name" in item:
            by_name.setdefault(item["name"], item.get("price"))
    ranges = [(label, by_name.get(top), by_name.get(bottom)) for label, top, bottom in MIDPOINT_RANGES]
    ranges.append((PREMARKET_MIDPOINT, record.get("pre_high"), record.get("pre_low")))
    return ranges


def _unspaced(record_side: dict) -> Optional[list[float]]:
    """The side's ``targets_unspaced`` as prices, in the map's order; None
    when the side has no such key (the rule refuses that by name)."""
    if "targets_unspaced" not in record_side:
        return None
    return [float(target["price"]) for target in record_side["targets_unspaced"]]


def _reads_level_set(trigger_rule: str, ladder: str) -> bool:
    """Whether a rule of the run reads the session's level set: a
    nearest-level trigger, or one of the two ladders built from it."""
    return trigger_rule != rules.TRIGGER_BRIEF or ladder in _LEVEL_SET_LADDERS


def _check_options(trigger_rule: str, level_choice: str, ladder: Optional[str] = None) -> None:
    """Refuse, by name, a trigger rule or a level choice the command does not
    have and, when *ladder* is given, a nearest-level trigger with any ladder
    but full-v1: every other ladder is built from the map's targets, which the
    builder made from the brief's trigger."""
    if trigger_rule not in rules.TRIGGER_RULES:
        raise ValueError(f"unknown trigger rule {trigger_rule!r}; the rules are {sorted(rules.TRIGGER_RULES)}")
    if level_choice not in LEVEL_CHOICES:
        raise ValueError(f"unknown level set {level_choice!r}; the choices are {list(LEVEL_CHOICES)}")
    if ladder is not None and trigger_rule != rules.TRIGGER_BRIEF and ladder != rules.LADDER_FULL:
        raise ValueError(f"trigger rule {trigger_rule} is refused with ladder {ladder}: a nearest-level trigger "
                         f"runs with {rules.LADDER_FULL} only, because the map's targets were built from the "
                         "brief's trigger")


def _check_reentry(reentry: str, choices: dict) -> None:
    """Refuse, by name, a re-entry gate the rules do not have, and a gate
    other than none in a run whose exits lack ratchet-v1: both gates read the
    first attempt's ratchet exit."""
    if reentry not in rules.REENTRY_RULES:
        raise ValueError(f"unknown re-entry gate {reentry!r}; the gates are {list(rules.REENTRY_RULES)}")
    if reentry != rules.REENTRY_NONE and rules.EXIT_RATCHET not in choices["exits"]:
        raise ValueError(f"--reentry {reentry} is refused with --exits {','.join(choices['exits'])}: the gate reads "
                         f"the first attempt's {rules.EXIT_RATCHET} exit, which this run does not compute")


def _no_extra(where: str) -> str:
    return (f"{where}: --levels {LEVELS_MAP_AND_EXTRA} reads the map's 'extra' levels, which this map record "
            "does not carry")


def _level_set(record: dict, level_choice: str) -> rules.LevelSet:
    """One session's level set: every entry of the record's ``levels`` (the
    parent-bar pair included), every entry of ``extra`` under
    ``map-and-extra``, and the guides of both directions, each named by its
    rung's ``name`` when it has one and ``ATR guide`` otherwise.
    ``LEVELS_UNAVAILABLE`` when the record has no ``guides``, or when their
    ``status``, ``up_status`` or ``down_status`` is present and not ok: one
    direction not ok leaves no set for either side (CLAUDE.md 3.7: never a
    set built without the guides). A census record carries no status and its
    guides are given. Raises on a record without ``levels``, on
    ``map-and-extra`` without ``extra``, and on an entry that is not a named
    finite price."""
    where = f"{record['symbol']} {record['day']}"
    if level_choice not in LEVEL_CHOICES:
        raise ValueError(f"unknown level set {level_choice!r}; the choices are {list(LEVEL_CHOICES)}")
    if level_choice == LEVELS_MAP_AND_EXTRA and "extra" not in record:
        raise ValueError(_no_extra(where))
    guides = record.get("guides")
    if guides is None:
        return rules.LEVELS_UNAVAILABLE
    if not isinstance(guides, dict) or "up" not in guides or "down" not in guides:
        raise ValueError(f"{where}: the map's guides are not a record with 'up' and 'down'")
    for key in ("status", "up_status", "down_status"):
        if key in guides and guides[key] != MAP_OK:
            return rules.LEVELS_UNAVAILABLE
    if "levels" not in record:
        raise ValueError(f"{where}: map record lacks 'levels', which the level set is built from")
    named = list(record["levels"])
    if level_choice == LEVELS_MAP_AND_EXTRA:
        named += list(record["extra"])
    pairs = []
    for item in named:
        if not isinstance(item, dict) or "name" not in item or "price" not in item:
            raise ValueError(f"{where}: level {item!r} is not a record with 'name' and 'price'")
        pairs.append((item["name"], item["price"]))
    for guide in list(guides["up"]) + list(guides["down"]):
        name = (guide.get("name") or GUIDE_NAME) if isinstance(guide, dict) else GUIDE_NAME
        pairs.append((name, _guide_price(guide, where)))
    try:
        return rules.level_set(pairs)
    except ValueError as exc:
        raise ValueError(f"{where}: {exc}") from exc


def side_triggers(record: dict, trigger_rule: str, level_choice: str,
                  ladder: str = rules.LADDER_BRIEF) -> tuple[dict[str, rules.Trigger], Optional[rules.LevelSet]]:
    """Both sides' ``Trigger`` under *trigger_rule* for one ok map record, and
    the session's level set, or None when nothing reads it (the brief's
    trigger with a *ladder* that is not built from the level set). The rule
    is given the map's ``reference`` and ``atr``, the level set and the
    side's own map trigger and stop. A rule that cannot judge the record (a
    nearest-level rule on a map without a reference) raises, by day."""
    _check_options(trigger_rule, level_choice)
    levels = _level_set(record, level_choice) if _reads_level_set(trigger_rule, ladder) else None
    rule = rules.TRIGGER_RULES[trigger_rule]
    triggers = {}
    for side in SIDES:
        record_side = record["sides"][side]
        try:
            triggers[side] = rule(side, reference=record.get("reference"), atr=record.get("atr"), levels=levels,
                                  map_trigger=record_side["trigger"], map_stop=record_side["stop"])
        except ValueError as exc:
            raise ValueError(f"{record['symbol']} {record['day']} {side}: {trigger_rule}: {exc}") from exc
    return triggers, levels


def _empty_row(symbol: str, day: str, side: str, record: dict, choices: dict, touch_source: str,
               touch_flagged: Optional[int], n_bars: Optional[int], ladder: str = rules.LADDER_BRIEF,
               trigger_rule: str = rules.TRIGGER_BRIEF, level_choice: str = LEVELS_MAP,
               reentry: str = rules.REENTRY_NONE) -> dict:
    # A day whose map status is not ok may carry no atr and no sides: those values are NaN.
    record_side = (record.get("sides") or {}).get(side) or {"trigger": None, "stop": None, "targets": []}
    if trigger_rule != rules.TRIGGER_BRIEF:
        # The map's trigger, stop and targets are the brief's. Under another trigger rule the row
        # holds what that rule returns (run_side fills it) and the ladder it walks, or nothing.
        record_side = {"trigger": None, "stop": None, "targets": []}
    targets = _targets(record_side)
    row = {
        "symbol": symbol, "day": day, "side": side, "atr": _price_or_nan(record.get("atr")),
        "trigger": _price_or_nan(record_side["trigger"]), "brief_stop": _price_or_nan(record_side["stop"]),
        "n_bars": n_bars if n_bars is not None else np.nan,
        "entry_rule": choices["entry"], "entry_status": NOT_RUN, "skip_reason": "", "traded": False,
        "entry_min": np.nan, "fill": np.nan, "confirm_bar": np.nan,
        "filter_rule": choices["filter"], "opposite_first_touch_bar": np.nan, "range_so_far_atr": np.nan,
        "stop_rule": choices["stop"], "stop": np.nan, "risk_atr": np.nan,
        "T1": targets[0] if len(targets) > 0 else np.nan,
        "T2": targets[1] if len(targets) > 1 else np.nan,
        "T3": targets[2] if len(targets) > 2 else np.nan,
        "exit_rules": ",".join(choices["exits"]),
        "touch_source": touch_source, "touch_flagged": touch_flagged if touch_flagged is not None else np.nan,
    }
    for rule in choices["exits"]:
        slug = exit_slug(rule)
        row.update({f"{slug}_exit_bar": np.nan, f"{slug}_exit_price": np.nan, f"{slug}_exit_reason": "",
                    f"{slug}_r": np.nan, f"{slug}_max_rung": np.nan, f"{slug}_mfe_r": np.nan})
    # The variants spec's columns, after main's so that main's keep their order.
    row.update({"opened_through": np.nan, "ladder_rule": ladder, "ladder_source": ""})
    # The reruns spec's columns (RERUN_COLUMNS), after those.
    row.update({"trigger_rule": trigger_rule, "level_set": level_choice, "trigger_names": "",
                "ladder_rungs": np.nan, "attempt": 1, "reentry_rule": reentry})
    return row


def _price_or_nan(value) -> float:
    return float(value) if value is not None else np.nan


def run_side(bars: rules.SideBars, side: str, record: dict, choices: dict, touch_source: str,
             touch_flagged: int, ladder: str = rules.LADDER_BRIEF, *, trigger: str = rules.TRIGGER_BRIEF,
             levels: str = LEVELS_MAP) -> dict:
    """One ledger row, the side's first attempt: the *trigger* rule, the rules
    named in *choices* and the *ladder* rule run in order (trigger, entry,
    filter, stop, ladder, exits) over one side; the first reason not to trade
    is the row's ``skip_reason`` and the rules after it do not run. *levels*
    says which levels the level set holds, when a rule reads it."""
    rows, _refusal = run_side_attempts(bars, side, record, choices, touch_source, touch_flagged, ladder,
                                       trigger=trigger, levels=levels)
    return rows[0]


def run_side_attempts(bars: rules.SideBars, side: str, record: dict, choices: dict, touch_source: str,
                      touch_flagged: int, ladder: str = rules.LADDER_BRIEF, *, trigger: str = rules.TRIGGER_BRIEF,
                      levels: str = LEVELS_MAP,
                      reentry: str = rules.REENTRY_NONE) -> tuple[list[dict], Optional[str]]:
    """A side's ledger rows under the *reentry* gate, and the reason a second
    attempt the gate named wrote no row.

    The first row is ``run_side``'s. A second row (``attempt`` 2) follows it
    when the first attempt traded, the gate names its ratchet exit and the
    second attempt trades: ``rules.second_entry`` from that exit bar, then the
    filter at the second fill, the same stop rule, ladder and exits. The
    reason is None when the gate named no first attempt or the second row was
    written; otherwise it is the status or skip reason of the stage that
    refused the second attempt (no_cross, late_cross, a filter reason,
    fill_beyond_stop, a ladder status). Never a third row."""
    _check_options(trigger, levels, ladder)
    _check_reentry(reentry, choices)
    triggers, level_set = side_triggers(record, trigger, levels, ladder)
    return _run_attempts(bars, side, record, choices, touch_source, touch_flagged, ladder, trigger, levels, triggers,
                         level_set, reentry)


def _side_row(bars: rules.SideBars, side: str, record: dict, choices: dict, touch_source: str, touch_flagged: int,
              ladder: str, trigger_rule: str, level_choice: str, own: rules.Trigger, reentry: str) -> dict:
    """A side's row with what the trigger rule returned (*own*) and nothing
    after it: the columns both attempts of a side share."""
    row = _empty_row(record["symbol"], record["day"], side, record, choices, touch_source, touch_flagged, len(bars),
                     ladder, trigger_rule, level_choice, reentry)
    # What the trigger rule returned: under brief-trigger-v1 the map's own values, unchanged.
    row.update(trigger=_price_or_nan(own.trigger), brief_stop=_price_or_nan(own.stop),
               trigger_names="|".join(own.names))
    if own.trigger is not None and math.isfinite(own.trigger):
        row["opened_through"] = rules.opens_through(bars, side, float(own.trigger))
    return row


def _run_attempts(bars: rules.SideBars, side: str, record: dict, choices: dict, touch_source: str,
                  touch_flagged: int, ladder: str, trigger_rule: str, level_choice: str,
                  triggers: dict[str, rules.Trigger], level_set: Optional[rules.LevelSet],
                  reentry: str) -> tuple[list[dict], Optional[str]]:
    """``run_side_attempts`` with the session's triggers and level set already
    built (``side_triggers``), so that a run builds them once a session."""
    own = triggers[side]

    def side_row() -> dict:
        return _side_row(bars, side, record, choices, touch_source, touch_flagged, ladder, trigger_rule,
                         level_choice, own, reentry)

    def after_entry(row: dict, entry: rules.Entry) -> Optional[dict[str, rules.Exit]]:
        return _after_entry(row, entry, bars, side, record, choices, ladder, triggers, level_set)

    row = side_row()
    if own.status != "ok":
        row["skip_reason"] = own.status   # no_trigger | no_stop | guides_unavailable
        return [row], None
    trigger = float(own.trigger)

    entry = rules.ENTRY_RULES[choices["entry"]](bars, side, trigger=trigger)
    row["entry_status"] = entry.status
    if entry.status != "entered":
        row["skip_reason"] = entry.status
        return [row], None
    exits = after_entry(row, entry)
    if exits is None or reentry == rules.REENTRY_NONE:
        return [row], None

    # The second attempt. It reads the first attempt's ratchet exit and bars from that exit bar on.
    again = rules.second_entry(bars, side, trigger=trigger, gate=reentry, first_exit=exits[rules.EXIT_RATCHET],
                               entry_rule=choices["entry"])
    if again is None:               # the gate does not name this first attempt
        return [row], None
    if again.status != "entered":   # no_cross | late_cross: no row, and the reason is the caller's to count
        return [row], again.status
    second = side_row()
    second.update(attempt=2, entry_status=again.status)
    if after_entry(second, again) is None:
        return [row], second["skip_reason"]
    return [row, second], None


def _after_entry(row: dict, entry: rules.Entry, bars: rules.SideBars, side: str, record: dict, choices: dict,
                 ladder: str, triggers: dict[str, rules.Trigger],
                 level_set: Optional[rules.LevelSet]) -> Optional[dict[str, rules.Exit]]:
    """The stages after an entered *entry*, written onto *row*: the filter at
    the entry's fill bar, the stop, the ladder and the exits. Returns the
    exits by rule name once the attempt has traded, or None with the row's
    ``skip_reason`` set to the first reason not to trade. A first and a
    second attempt run the same code from their own entry."""
    record_side = record["sides"][side]
    opposite = "PUT" if side == "CALL" else "CALL"
    own = triggers[side]
    trigger = own.trigger
    row.update(entry_min=entry.entry_min, fill=entry.fill, confirm_bar=entry.confirm_bar)

    opposite_trigger = triggers[opposite].trigger
    verdict = rules.FILTER_RULES[choices["filter"]](
        bars, side, fill_bar=entry.fill_bar,
        opposite_trigger=float(opposite_trigger) if opposite_trigger is not None else None,
        atr=float(record["atr"]))
    row.update(range_so_far_atr=verdict.range_so_far_atr,
               opposite_first_touch_bar=(verdict.opposite_first_touch_bar
                                         if verdict.opposite_first_touch_bar is not None else np.nan))
    if not verdict.passed:
        row["skip_reason"] = verdict.reason
        return None

    if choices["stop"] == rules.STOP_STRUCTURAL:
        brief_stop = own.stop
        if brief_stop is None or not math.isfinite(brief_stop):
            row["skip_reason"] = "no_stop"
            return None
        stop = rules.stop_structural(side, fill=entry.fill, brief_stop=float(brief_stop), atr=float(record["atr"]))
    elif choices["stop"] == rules.STOP_FIVE_MINUTE_FLOORED:
        stop = rules.stop_five_minute_floored(side, fill=entry.fill, group_extreme=entry.group_extreme,
                                              atr=float(record["atr"]))
    else:
        raise ValueError(f"unknown stop rule {choices['stop']!r}")
    row.update(stop=stop.stop, risk_atr=stop.risk_atr)
    if stop.status != "ok":
        row["skip_reason"] = stop.status
        return None

    # brief-v1 never reads the guides, so a default run does not parse them.
    guides = _guides(record, side) if ladder != rules.LADDER_BRIEF else None
    ranges = _ranges(record) if ladder == rules.LADDER_BRIEF_PLUS_MIDS else None
    unspaced = _unspaced(record_side) if ladder == rules.LADDER_BUILDER_UNSPACED else None
    try:
        rungs = rules.LADDER_RULES[ladder](side, trigger=float(trigger), targets=_targets(record_side),
                                           guides=guides, levels=level_set, ranges=ranges, unspaced=unspaced)
    except ValueError as exc:  # an input the ladder cannot read: name the side
        raise ValueError(f"{record['symbol']} {record['day']} {side}: {exc}") from exc
    if rungs.status != "ok":
        row["skip_reason"] = rungs.status
        return None
    # The exits walk every rung; the row shows the first three and counts them all.
    targets = list(rungs.targets)
    row.update(ladder_source=rungs.source, ladder_rungs=len(targets),
               **{column: (targets[i] if i < len(targets) else np.nan) for i, column in enumerate(TARGET_COLUMNS)})

    risk = rules.direction_sign(side) * (entry.fill - stop.stop)
    exits: dict[str, rules.Exit] = {}
    for rule in choices["exits"]:
        result = rules.EXIT_RULES[rule](bars, side, fill_bar=entry.fill_bar, fill=entry.fill, stop=stop.stop,
                                        targets=targets)
        slug = exit_slug(rule)
        row.update({
            f"{slug}_exit_bar": result.exit_bar, f"{slug}_exit_price": result.exit_price,
            f"{slug}_exit_reason": result.exit_reason, f"{slug}_r": result.r,
            f"{slug}_max_rung": result.max_rung,
            f"{slug}_mfe_r": rules.direction_sign(side) * (result.mfe - entry.fill) / risk,
        })
        exits[rule] = result
    row["traded"] = True
    return exits


# ─── The run ──────────────────────────────────────────────────────────────

def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _git_commit() -> dict:
    try:
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError) as exc:  # a checkout without git: say so, do not invent
        return {"git_commit": None, "git_error": str(exc)}
    return {"git_commit": head.stdout.strip()}


def _check_maps(maps: dict[str, dict[str, dict]], level_choice: str, ladder: str) -> None:
    """The refusals a run makes of its maps before it writes any row:
    ``map-and-extra`` on a map with an ok record that has no ``extra``, and
    builder-unspaced-v1 on a map with an ok record whose side has no
    ``targets_unspaced``."""
    ok = [(symbol, day, maps[symbol][day]) for symbol in sorted(maps) for day in sorted(maps[symbol])
          if map_status(maps[symbol][day]) == MAP_OK]
    if level_choice == LEVELS_MAP_AND_EXTRA:
        lacking = [(symbol, day) for symbol, day, record in ok if "extra" not in record]
        if lacking:
            symbol, day = lacking[0]
            raise ValueError(_no_extra(f"{symbol} {day}") + f" ({len(lacking)} ok record(s) of this map lack it)")
    if ladder == rules.LADDER_BUILDER_UNSPACED:
        short = [(symbol, day, side) for symbol, day, record in ok for side in SIDES
                 if "targets_unspaced" not in record["sides"][side]]
        if short:
            symbol, day, side = short[0]
            raise ValueError(f"{symbol} {day} {side}: --ladder {rules.LADDER_BUILDER_UNSPACED} needs the map's "
                             f"targets_unspaced, which this map record does not carry ({len(short)} ok side(s) "
                             "of this map lack it)")


def run(maps_path: Path, bars_dir: Path, choices: dict, touch_source: str, out_dir: Path,
        argv: Optional[list[str]] = None, log=print, ladder: str = rules.LADDER_BRIEF, *,
        trigger: str = rules.TRIGGER_BRIEF, levels: str = LEVELS_MAP,
        reentry: str = rules.REENTRY_NONE) -> pd.DataFrame:
    started = time.monotonic()
    _check_options(trigger, levels, ladder)
    _check_reentry(reentry, choices)
    maps = read_maps(maps_path)
    _check_maps(maps, levels, ladder)
    # Sessions with bars whose level set a rule asked for and the map could not give.
    reads_level_set = _reads_level_set(trigger, ladder)
    guides_unavailable = 0
    # Under brief-plus-mids-v1: per midpoint, the sessions with bars whose range lacks an end.
    midpoints_left_out = ({label: 0 for label in (*(label for label, _top, _bottom in MIDPOINT_RANGES),
                                                  PREMARKET_MIDPOINT)}
                          if ladder == rules.LADDER_BRIEF_PLUS_MIDS else None)
    # Under a re-entry gate: the first attempts it named, the second rows written, and the
    # second attempts a stage refused, by reason. Each named first attempt is in one of the two.
    second_attempts = ({"gated": 0, "written": 0, "refused": {}} if reentry != rules.REENTRY_NONE else None)
    inputs: dict[str, str] = {}
    maps_files = sorted(Path(maps_path).glob("*.jsonl")) if Path(maps_path).is_dir() else [Path(maps_path)]
    for file in maps_files:
        inputs[str(file)] = _sha256(file)
    rows: list[dict] = []
    for symbol in sorted(maps):
        days = maps[symbol]
        # A day with no map to trade is a row from the maps alone (#2190): bars are read for the
        # months that hold a tradable day, and each of those months must have its file.
        tradable = sorted(day for day in days if map_status(days[day]) == MAP_OK)
        sessions: dict[str, pd.DataFrame] = {}
        if tradable:
            months = sorted({day[:7] for day in tradable})
            by_month = {f.stem[len(symbol) + 1:]: f for f in bars_files(bars_dir, symbol)}
            missing = [month for month in months if month not in by_month]
            if missing:
                raise FileNotFoundError(f"no {symbol} bars for months {missing} under {bars_dir}, "
                                        "which hold map days that can be traded")
            for month in months:
                inputs[str(by_month[month])] = _sha256(by_month[month])
            sessions = sessions_by_day(read_symbol_bars(bars_dir, symbol, months=months), tradable)
        log(f"{symbol}: {len(days)} map days, {len(sessions)} sessions with bars")
        for day in sorted(days):
            record = days[day]
            status = map_status(record)
            if status != MAP_OK:
                for side in SIDES:
                    row = _empty_row(symbol, day, side, record, choices, touch_source, None, None, ladder,
                                     trigger, levels, reentry)
                    row["skip_reason"] = status
                    rows.append(row)
                continue
            if day not in sessions:
                for side in SIDES:
                    row = _empty_row(symbol, day, side, record, choices, touch_source, None, None, ladder,
                                     trigger, levels, reentry)
                    row["skip_reason"] = "no_bars"
                    rows.append(row)
                continue
            try:
                touched, flagged = touch_columns(sessions[day], touch_source)
            except ValueError as exc:  # the touch source refuses the session: name it
                raise ValueError(f"{symbol} {day}: {exc}") from exc
            side_bars = rules.SideBars.from_frame(touched)
            triggers, level_set = side_triggers(record, trigger, levels, ladder)
            if level_set is not None and level_set.status != "ok":
                guides_unavailable += 1
            if midpoints_left_out is not None:
                for label, top, bottom in _ranges(record):
                    if top is None or bottom is None:
                        midpoints_left_out[label] += 1
            for side in SIDES:
                side_rows, refusal = _run_attempts(side_bars, side, record, choices, touch_source, flagged, ladder,
                                                   trigger, levels, triggers, level_set, reentry)
                rows.extend(side_rows)
                if second_attempts is None:
                    continue
                if len(side_rows) == 2:
                    second_attempts["gated"] += 1
                    second_attempts["written"] += 1
                elif refusal is not None:
                    second_attempts["gated"] += 1
                    second_attempts["refused"][refusal] = second_attempts["refused"].get(refusal, 0) + 1
    ledger = pd.DataFrame(rows)
    out_dir.mkdir(parents=True, exist_ok=True)
    ledger.to_csv(out_dir / "trades.csv", index=False)
    elapsed = time.monotonic() - started
    manifest = {
        "command": argv, "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        **_git_commit(),
        "rules": choices, "ladder": ladder, "trigger": trigger, "levels": levels,
        "guides_unavailable_sessions": guides_unavailable if reads_level_set else None,
        "midpoints_left_out": midpoints_left_out,
        "reentry": reentry, "second_attempts": second_attempts,
        "params": rules.PARAMS, "touch": touch_source,
        "inputs": inputs, "rows": int(len(ledger)), "traded_rows": int(ledger["traded"].sum()) if len(ledger) else 0,
        "wall_clock_s": round(elapsed, 3),
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    if second_attempts is not None:
        log(f"second attempts under {reentry}: {second_attempts['gated']} gated, {second_attempts['written']} "
            f"written, refused {json.dumps(second_attempts['refused'], sort_keys=True)}")
    log(f"wrote {len(ledger)} rows ({manifest['traded_rows']} traded) to {out_dir / 'trades.csv'} "
        f"in {elapsed:.1f}s")
    return ledger


# ─── Reconciliation ───────────────────────────────────────────────────────

R_COLUMNS = {"exit_t1_or_loss_r": "t1_or_loss_r", "ratchet_r": "ratchet_r", "hold_r": "hold_r"}
# The record's max_rung is exp3.py's rung counter at the bar its last open exit mode closed; every
# mode's stop is the original stop or tighter, so that is hold-v1's exit and hold_max_rung's count.
RUNG_COLUMNS = {"max_rung": "hold_max_rung"}
R_TOLERANCE = 0.001
PRICE_TOLERANCE = 1e-6


def reconcile(ledger: pd.DataFrame, expected: pd.DataFrame) -> list[dict]:
    """Every difference between the command's traded rows and the record's
    ledger, matched on (symbol, day, side): a record row the command did not
    trade (``missing``, with the command's status and reason), a traded row
    the record does not hold (``extra``), and per column ``entry_min``,
    ``fill``, ``stop``, ``T1`` (equal to PRICE_TOLERANCE), each R (within
    R_TOLERANCE) and the rung reached (``max_rung`` against hold-v1's, equal)
    a ``value`` difference, one entry per differing column."""
    key = ["symbol", "day", "side"]
    missing = [c for c in RUNG_COLUMNS.values() if c not in ledger.columns]
    if missing:
        raise ValueError(f"the ledger has no {missing}: reconciling with the record needs hold-v1's rung count")
    mine = ledger.set_index(key)
    traded = ledger[ledger["traded"].astype(bool)].set_index(key)
    theirs = expected.set_index(key)
    out: list[dict] = []
    for idx, exp in theirs.iterrows():
        symbol, day, side = idx
        if idx not in traded.index:
            if idx in mine.index:
                row = mine.loc[idx]
                actual = f"{row['entry_status']}/{row['skip_reason'] if isinstance(row['skip_reason'], str) else ''}"
            else:
                actual = "no row"
            out.append(dict(symbol=symbol, day=day, side=side, kind="missing", column="traded",
                            expected="traded", actual=actual))
            continue
        row = traded.loc[idx]
        for column, tolerance in (("entry_min", 0), ("fill", PRICE_TOLERANCE), ("stop", PRICE_TOLERANCE),
                                  ("T1", PRICE_TOLERANCE)):
            if not _close(exp[column], row[column], tolerance):
                out.append(dict(symbol=symbol, day=day, side=side, kind="value", column=column,
                                expected=exp[column], actual=row[column]))
        for theirs_col, mine_col in R_COLUMNS.items():
            if not _close(exp[theirs_col], row[mine_col], R_TOLERANCE):
                out.append(dict(symbol=symbol, day=day, side=side, kind="value", column=theirs_col,
                                expected=exp[theirs_col], actual=row[mine_col]))
        for theirs_col, mine_col in RUNG_COLUMNS.items():
            if not _close(exp[theirs_col], row[mine_col], 0):
                out.append(dict(symbol=symbol, day=day, side=side, kind="value", column=theirs_col,
                                expected=exp[theirs_col], actual=row[mine_col]))
    for idx in traded.index.difference(theirs.index):
        symbol, day, side = idx
        out.append(dict(symbol=symbol, day=day, side=side, kind="extra", column="traded",
                        expected="not traded", actual="traded"))
    return out


def _close(a, b, tolerance: float) -> bool:
    a, b = float(a), float(b)
    if math.isnan(a) or math.isnan(b):
        return math.isnan(a) and math.isnan(b)
    return abs(a - b) <= tolerance


# ─── CLI ──────────────────────────────────────────────────────────────────

def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--maps", required=True, type=Path, help="maps ledger: a .jsonl file or a directory of them")
    p.add_argument("--bars-dir", required=True, type=Path, help="directory of <SYMBOL>-YYYY-MM.parquet bars")
    p.add_argument("--entry", required=True, choices=sorted(rules.ENTRY_RULES))
    p.add_argument("--filter", required=True, choices=sorted(rules.FILTER_RULES))
    p.add_argument("--stop", required=True, choices=sorted(rules.STOP_RULES))
    p.add_argument("--exits", required=True, help="comma-separated exit rules, in ledger column order")
    p.add_argument("--touch", required=True, choices=TOUCH_SOURCES)
    p.add_argument("--ladder", default=rules.LADDER_BRIEF, choices=sorted(rules.LADDER_RULES),
                   help="the ladder the exits walk (default: the map's targets)")
    p.add_argument("--trigger", default=rules.TRIGGER_BRIEF, choices=sorted(rules.TRIGGER_RULES),
                   help="the rule that gives each side its trigger and stop (default: the map's own)")
    p.add_argument("--levels", default=LEVELS_MAP, choices=LEVEL_CHOICES,
                   help="the levels a rule may read: the map's levels and guides, or its extra entries too")
    p.add_argument("--reentry", default=rules.REENTRY_NONE, choices=rules.REENTRY_RULES,
                   help="whether a side may trade a second time, and after which first attempt (default: none)")
    p.add_argument("--out", required=True, type=Path, help="output directory for trades.csv and manifest.json")
    return p


def main(argv: Optional[list[str]] = None) -> int:
    args = _parser().parse_args(argv)
    exits = [e.strip() for e in args.exits.split(",") if e.strip()]
    unknown = [e for e in exits if e not in rules.EXIT_RULES]
    if unknown or not exits:
        _parser().error(f"--exits must name rules among {sorted(rules.EXIT_RULES)}; unknown: {unknown}")
    if len(set(exits)) != len(exits):
        _parser().error("--exits names a rule twice")
    choices = {"entry": args.entry, "filter": args.filter, "stop": args.stop, "exits": exits}
    run(args.maps, args.bars_dir, choices, args.touch, args.out, argv=list(argv) if argv is not None else sys.argv[1:],
        ladder=args.ladder, trigger=args.trigger, levels=args.levels, reentry=args.reentry)
    return 0


if __name__ == "__main__":
    sys.exit(main())
