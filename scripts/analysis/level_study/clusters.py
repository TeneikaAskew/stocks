"""The level study's clusters command (FEAT-STRAT-001): touches of a level
cluster, entered in the direction of arrival, and the frozen rule for the
prior-month 50% cluster.

Usage::

    python -m scripts.analysis.level_study.clusters --maps <dir|file> --bars-dir <dir> \\
        --touch {raw,touch-extremes-v1} --fill {touch,next-open} --out <dir>

Inputs
------
``--maps``: the maps ledger the trades command reads (``trades.read_maps``).
A day whose status is not ``ok`` has no map and is a row of ``sessions.csv``
with that status. ``--bars-dir``: the ``<SYMBOL>-YYYY-MM.parquet`` one-minute
bars; a session is 09:30 ET to the exchange's close. ``--touch``: what a bar
touched (``study_common.touch_values``).

The level set of a session
--------------------------
Every entry of the map's ``levels`` and ``extra`` except the parent-bar pair,
its ATR guides (``guides.up`` and ``guides.down``; a guide the ledger does not
name is ``ATR guide``), and four midpoints, (high + low) / 2: ``PD 50%`` of
PDH and PDL, ``PW 50%`` of PWH and PWL, ``PM 50%`` of PMH and PML, and
``premarket 50%`` of ``pre_high`` and ``pre_low``. A midpoint whose high or
low the map does not hold is not a level that day and is named in
``sessions.csv`` (``midpoints_missing``). Prices are the ledger's, unrounded.

Levels closer than MERGE_ATR ATR merge into one cluster: sorted by price, a
level joins the current cluster while it is under MERGE_ATR ATR above the
cluster's lowest member, and the cluster is priced at that lowest member.

The walk
--------
Bar by bar on touch values. A bar touches every cluster whose price is inside
its touch range; the touches of one bar are ordered by distance from the
cluster touched last (from the bar's open while nothing has been touched),
and a touch of the cluster touched last is not a new touch. An entry is a
touch of a cluster of two or more levels that arrives from a different
cluster and has a cluster ahead of it: the direction is the direction of
arrival, the stop is the cluster it came from, the target the nearest cluster
ahead. ``--fill touch`` enters at the cluster's price; ``--fill next-open``
at the next bar's open, and drops the entry when there is no next bar or that
open is at or beyond the stop or the target. The bars after the touch bar are
then walked: the stop first on a bar that touches both, R -1 at the stop,
(target - entry) / (entry - stop) at the target, and the last close when
neither is touched. No entry opens on a bar at or before the exit bar of the
entry before it. No costs, no slippage: R only.

Outputs
-------
``entries.csv`` (the requested fill), ``sessions.csv`` (one row per map),
``summary.json`` (the requested fill: per kind, all day and before 11:00 ET,
per period and per ticker), ``decision.json`` (the frozen rule, read from
both fills' summaries, so the same file whichever fill was asked for) and
``manifest.json``. An unavailable statistic is null, never 0.
"""
from __future__ import annotations

import argparse
import math
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence

import numpy as np
import pandas as pd

from lib.eastern_time import ET
from scripts.analysis.level_study import trades
from scripts.analysis.level_study.maps import git_state
from scripts.analysis.level_study.study_common import (
    ALL_SYMBOLS, ALL_YEARS, TOUCH_SOURCES, mean_se, period_mask, touch_values, write_json, write_manifest,
)

MODULE = "scripts.analysis.level_study.clusters"

# The record's values, fixed by the spec: no search over any of them.
MERGE_ATR = 0.10
MIN_LEVELS = 2
MORNING_BEFORE = "11:00"

FILL_TOUCH = "touch"
FILL_NEXT_OPEN = "next-open"
FILLS = (FILL_TOUCH, FILL_NEXT_OPEN)

PARENT_BAR = ("parent_bar_high", "parent_bar_low")
PM_MIDPOINT = "PM 50%"
PREMARKET_MIDPOINT = "premarket 50%"
MIDPOINTS = (("PD 50%", "PDH", "PDL"), ("PW 50%", "PWH", "PWL"), (PM_MIDPOINT, "PMH", "PML"))
GUIDE = "ATR guide"

KIND_PM50 = "PM50 cluster"
KIND_OTHER = "other cluster"
KINDS = (KIND_PM50, KIND_OTHER)
WINDOW_ALL = "all day"
WINDOW_MORNING = f"before {MORNING_BEFORE}"
WINDOWS = (WINDOW_ALL, WINDOW_MORNING)

IN_SAMPLE = ("2017-2022", 2017, 2022)
OUT_OF_SAMPLE = ("2023-2026", 2023, 2026)
PERIODS = (IN_SAMPLE, OUT_OF_SAMPLE, ("2026", 2026, 2026))

# Design 3's thresholds, frozen before any run.
Z_MIN = 2.0
MIN_ENTRIES = 100
CONTROL_Z_BELOW = 2.0

MET, NOT_MET, NOT_EVALUABLE = "met", "not met", "not evaluable"

NO_BARS = "no_bars"
GUIDES_UNAVAILABLE = "guides_unavailable"   # an ok map whose guides, or one side's, it marks not ok

ENTRY_COLUMNS = [
    "symbol", "day", "year", "fill", "touch_source", "atr", "kind", "levels", "n_levels", "touch_time",
    "touch_bar", "before_11", "direction", "cluster_price", "entry_bar", "entry", "stop", "stop_levels",
    "target", "target_levels", "back_atr", "ahead_atr", "outcome", "exit_bar", "exit_price", "r",
    "no_memory_p",
]
SESSION_COLUMNS = [
    "symbol", "day", "status", "atr", "levels", "clusters", "clusters_of_two_or_more", "pm50_cluster",
    "midpoints_missing", "n_bars", "touch_source", "touch_flagged", "touch_unjudged", "touches", "entries",
    "dropped_at_next_open",
]


# ─── The level set and its clusters ───────────────────────────────────────

@dataclass(frozen=True)
class Cluster:
    """Levels merged into one: priced at the lowest member."""
    price: float
    members: tuple[tuple[str, float], ...]

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(sorted({name for name, _ in self.members}))

    @property
    def size(self) -> int:
        return len(self.members)

    @property
    def label(self) -> str:
        return "/".join(self.names)


def _price(value, where: str) -> float:
    if value is None or not math.isfinite(float(value)):
        raise ValueError(f"{where}: a level without a finite price is not a level")
    return float(value)


def guides_status(record: dict) -> Optional[str]:
    """GUIDES_UNAVAILABLE when the map marks its guides, or one side's, as
    anything but ok; None when they can be read. The maps command writes
    empty lists beside such a status (SessionLevels._atr_levels_line), so an
    empty list alone does not say "no guide here" (CLAUDE.md 3.7). The
    record's census carries no status fields: its guides are read as given."""
    guides = record.get("guides")
    if guides is None:
        raise ValueError(f"{record.get('symbol')} {record.get('day')}: the map holds no guides; "
                         "the level set cannot be built without them")
    for key in ("status", "up_status", "down_status"):
        if guides.get(key) not in (None, trades.MAP_OK):
            return GUIDES_UNAVAILABLE
    return None


def level_set(record: dict) -> tuple[list[tuple[str, float]], list[str]]:
    """The session's levels as (name, price), each once, and the midpoints
    the map cannot give (their high or low is not on the record). Refuses a
    record whose guides the map marks unavailable: the run leaves such a
    session unwalked, under that reason."""
    where = f"{record.get('symbol')} {record.get('day')}"
    if guides_status(record) is not None:
        raise ValueError(f"{where}: the map marks its guides unavailable; the level set cannot be built without them")
    levels: list[tuple[str, float]] = []
    by_name: dict[str, float] = {}
    for item in [*record["levels"], *record.get("extra", [])]:
        name = item["name"]
        if name in PARENT_BAR:
            continue
        price = _price(item["price"], f"{where} {name}")
        levels.append((name, price))
        by_name.setdefault(name, price)
    guides = record["guides"]
    for direction in ("up", "down"):
        for guide in guides.get(direction) or []:
            if isinstance(guide, dict):
                levels.append((guide.get("name") or GUIDE, _price(guide.get("price"), f"{where} guide")))
            else:
                levels.append((GUIDE, _price(guide, f"{where} guide")))
    missing: list[str] = []
    for name, high, low in MIDPOINTS:
        if high in by_name and low in by_name:
            levels.append((name, (by_name[high] + by_name[low]) / 2))
        else:
            missing.append(name)
    pre_high, pre_low = record.get("pre_high"), record.get("pre_low")
    if pre_high is not None and pre_low is not None:
        levels.append((PREMARKET_MIDPOINT, (_price(pre_high, f"{where} pre_high")
                                            + _price(pre_low, f"{where} pre_low")) / 2))
    else:
        missing.append(PREMARKET_MIDPOINT)
    return list(dict.fromkeys(levels)), missing


def build_clusters(levels: Sequence[tuple[str, float]], atr: float) -> list[Cluster]:
    """*levels* merged into clusters, lowest first: a level under MERGE_ATR
    ATR above the current cluster's lowest member joins it."""
    if atr is None or not math.isfinite(atr) or atr <= 0:
        raise ValueError("atr must be a positive finite value")
    width = MERGE_ATR * atr
    groups: list[list[tuple[str, float]]] = []
    for name, price in sorted(set(levels), key=lambda level: (level[1], level[0])):
        if groups and price - groups[-1][0][1] < width:
            groups[-1].append((name, price))
        else:
            groups.append([(name, price)])
    return [Cluster(price=group[0][1], members=tuple(group)) for group in groups]


def cluster_kind(cluster: Cluster) -> Optional[str]:
    """'PM50 cluster' for a cluster of two or more levels that holds the
    prior-month midpoint, 'other cluster' for any other of two or more, None
    for a single level (touched, and a stop or a target, but never an entry)."""
    if cluster.size < MIN_LEVELS:
        return None
    return KIND_PM50 if PM_MIDPOINT in cluster.names else KIND_OTHER


# ─── The walk ─────────────────────────────────────────────────────────────

def touch_sequence(opens: np.ndarray, touch_high: np.ndarray, touch_low: np.ndarray,
                   prices: np.ndarray) -> list[tuple[int, int]]:
    """(bar, cluster) for every new touch, in order. A NaN touch value (a bar
    the touch rule did not judge) satisfies no comparison: it touches nothing."""
    sequence: list[tuple[int, int]] = []
    last: Optional[int] = None
    for bar in range(len(opens)):
        hit = np.flatnonzero((touch_high[bar] >= prices) & (touch_low[bar] <= prices))
        if not len(hit):
            continue
        origin = opens[bar] if last is None else prices[last]
        for cluster in sorted(hit.tolist(), key=lambda k: (abs(prices[k] - origin), k)):
            if cluster != last:
                sequence.append((bar, cluster))
                last = cluster
    return sequence


def session_entries(bars: pd.DataFrame, clusters: Sequence[Cluster], atr: float,
                    fill: str) -> tuple[list[dict], int, int]:
    """One session's entries under *fill*, the count of new touches and the
    count of entries the next-open fill dropped. *bars*: the regular-session
    bars with ``ts``, ``open``, ``close``, ``touch_high`` and ``touch_low``."""
    if fill not in FILLS:
        raise ValueError(f"fill must be one of {FILLS}, got {fill!r}")
    opens = bars["open"].to_numpy(dtype=float)
    closes = bars["close"].to_numpy(dtype=float)
    touch_high = bars["touch_high"].to_numpy(dtype=float)
    touch_low = bars["touch_low"].to_numpy(dtype=float)
    clock = pd.to_datetime(bars["ts"]).dt.tz_convert(ET).dt.strftime("%H:%M").tolist()
    prices = np.array([c.price for c in clusters], dtype=float)
    n = len(opens)
    sequence = touch_sequence(opens, touch_high, touch_low, prices)
    entries: list[dict] = []
    dropped = 0
    busy_until = -1
    for (_, came_from), (bar, at) in zip(sequence, sequence[1:]):
        if bar <= busy_until:
            continue
        kind = cluster_kind(clusters[at])
        if kind is None:
            continue
        sign = 1 if prices[at] > prices[came_from] else -1
        ahead = [k for k in range(len(prices)) if sign * (prices[k] - prices[at]) > 0]
        if not ahead:
            continue
        toward = min(ahead, key=lambda k: sign * (prices[k] - prices[at]))
        stop, target = float(prices[came_from]), float(prices[toward])
        entry, entry_bar = float(prices[at]), bar
        if fill == FILL_NEXT_OPEN:
            entry_bar = bar + 1
            if entry_bar >= n:
                dropped += 1
                continue
            entry = float(opens[entry_bar])
            if sign * (entry - stop) <= 0 or sign * (target - entry) <= 0:
                dropped += 1
                continue
        back, forward = abs(entry - stop), abs(target - entry)
        outcome, exit_bar, exit_price = "close", n - 1, float(closes[n - 1])
        for later in range(bar + 1, n):
            adverse = touch_low[later] if sign == 1 else touch_high[later]
            favourable = touch_high[later] if sign == 1 else touch_low[later]
            if sign * (adverse - stop) <= 0:
                outcome, exit_bar, exit_price = "stop", later, stop
                break
            if sign * (favourable - target) >= 0:
                outcome, exit_bar, exit_price = "target", later, target
                break
        busy_until = exit_bar
        entries.append({
            "kind": kind, "levels": clusters[at].label, "n_levels": clusters[at].size,
            "touch_time": clock[bar], "touch_bar": bar, "before_11": clock[bar] < MORNING_BEFORE,
            "direction": "up" if sign == 1 else "down", "cluster_price": float(prices[at]),
            "entry_bar": entry_bar, "entry": entry, "stop": stop, "stop_levels": clusters[came_from].label,
            "target": target, "target_levels": clusters[toward].label,
            "back_atr": back / atr, "ahead_atr": forward / atr,
            "outcome": outcome, "exit_bar": exit_bar, "exit_price": exit_price,
            "r": -1.0 if outcome == "stop" else sign * (exit_price - entry) / back,
            "no_memory_p": back / (back + forward),
        })
    return entries, len(sequence), dropped


# ─── The summary ──────────────────────────────────────────────────────────

_SUMMARY_COLUMNS = ("symbol", "year", "kind", "before_11", "outcome", "r", "no_memory_p")


def _statistics(rows: pd.DataFrame) -> dict:
    n, mean, se = mean_se(rows["r"])
    z = mean / se if n >= 2 and se > 0 else math.nan
    target = rows["outcome"] == "target"
    resolved = rows["outcome"].isin(("target", "stop"))
    n_resolved = int(resolved.sum())
    p = rows["no_memory_p"].astype(float)
    return {
        "entries": n, "mean_r": mean, "se": se, "z": z,
        "resolved": n_resolved,
        "points_over_no_memory_resolved": (100.0 * (float(target[resolved].mean()) - float(p[resolved].mean()))
                                           if n_resolved else math.nan),
        "points_over_no_memory_all": 100.0 * (float(target.mean()) - float(p.mean())) if n else math.nan,
    }


def summarise(entries: pd.DataFrame, years: Sequence[int], symbols: Sequence[str]) -> dict:
    """Per kind, window, ticker (and all tickers) and period (2017-2022,
    2023-2026, 2026, each of *years*, all years): entries, mean R with its
    standard error and z, and points over no-memory (the share reaching the
    target minus the mean no-memory probability, in percentage points) over
    resolved entries and over all entries. *years* and *symbols* are the
    sessions walked, so a year with sessions and no entry is a row with a
    count of 0 and no statistic."""
    if len(entries) == 0:
        entries = pd.DataFrame(columns=list(_SUMMARY_COLUMNS))
    entries = entries.assign(year=entries["year"].astype(int), before_11=entries["before_11"].astype(bool),
                             r=entries["r"].astype(float))
    periods = list(PERIODS)
    periods += [(str(y), y, y) for y in sorted(set(int(y) for y in years)) if str(y) not in {p[0] for p in periods}]
    periods.append((ALL_YEARS, None, None))
    rows = []
    for kind in KINDS:
        of_kind = entries[entries["kind"] == kind]
        for window in WINDOWS:
            in_window = of_kind if window == WINDOW_ALL else of_kind[of_kind["before_11"]]
            for symbol in (ALL_SYMBOLS, *sorted(symbols)):
                of_symbol = in_window if symbol == ALL_SYMBOLS else in_window[in_window["symbol"] == symbol]
                for label, first, last in periods:
                    subset = of_symbol[period_mask(of_symbol["year"], first, last)]
                    rows.append({"kind": kind, "window": window, "symbol": symbol, "period": label,
                                 **_statistics(subset)})
    for row in rows:
        for key, value in row.items():
            if isinstance(value, float) and not math.isfinite(value):
                row[key] = None
    return {"periods": [p[0] for p in periods], "symbols": [ALL_SYMBOLS, *sorted(symbols)], "rows": rows}


# ─── The frozen rule (Design 3) ───────────────────────────────────────────

def _read(summary: dict, kind: str, period: str) -> dict:
    """The morning, all-ticker row of *kind* for *period*: the four numbers the rule reads."""
    found = [r for r in summary["rows"] if r["kind"] == kind and r["window"] == WINDOW_MORNING
             and r["symbol"] == ALL_SYMBOLS and r["period"] == period]
    if len(found) != 1:
        raise ValueError(f"the summary holds {len(found)} rows for {kind}, {WINDOW_MORNING}, {period}")
    return {key: found[0][key] for key in ("entries", "mean_r", "se", "z")}


def _condition(number: int, text: str, needed: Sequence, enough: bool, holds) -> dict:
    """One condition: not evaluable when a number it reads is missing or its
    sample is under the minimum; else met or not met."""
    if any(value is None for value in needed) or not enough:
        result = NOT_EVALUABLE
    else:
        result = MET if holds() else NOT_MET
    return {"condition": number, "text": text, "result": result}


def decide(summaries: dict) -> dict:
    """Design 3's rule from the two fills' summaries (``summarise`` output
    keyed by fill). Every number read and each threshold is on the result.
    ``not evaluable`` when any number a condition reads does not exist or the
    2023-2026 prior-month sample under the touch fill is under MIN_ENTRIES;
    otherwise ``met`` when all three conditions hold and ``not met`` when one
    does not. Never ``met`` on a missing number."""
    missing = [fill for fill in FILLS if fill not in summaries]
    if missing:
        raise ValueError(f"the rule reads both fills; no summary for {missing}")
    numbers = {fill: {
        "pm50_2017_2022": _read(summaries[fill], KIND_PM50, IN_SAMPLE[0]),
        "pm50_2023_2026": _read(summaries[fill], KIND_PM50, OUT_OF_SAMPLE[0]),
        "control_2023_2026": _read(summaries[fill], KIND_OTHER, OUT_OF_SAMPLE[0]),
    } for fill in FILLS}
    early = [numbers[fill]["pm50_2017_2022"]["mean_r"] for fill in FILLS]
    late = [numbers[fill]["pm50_2023_2026"]["mean_r"] for fill in FILLS]
    late_touch = numbers[FILL_TOUCH]["pm50_2023_2026"]
    control = [numbers[fill]["control_2023_2026"]["mean_r"] for fill in FILLS]
    control_z = [numbers[fill]["control_2023_2026"]["z"] for fill in FILLS]
    conditions = [
        _condition(1, "mean R is above zero in 2017 to 2022 under both fills",
                   early, True, lambda: all(m > 0 for m in early)),
        _condition(2, f"mean R is above zero in 2023 to 2026 under both fills, with z at or above {Z_MIN} "
                      f"under the touch fill and at least {MIN_ENTRIES} entries",
                   [*late, late_touch["z"]], late_touch["entries"] >= MIN_ENTRIES,
                   lambda: all(m > 0 for m in late) and late_touch["z"] >= Z_MIN),
        _condition(3, "the control (morning touches of other clusters) has a lower mean R than the "
                      f"prior-month clusters in 2023 to 2026 under both fills, and its own z there is below "
                      f"{CONTROL_Z_BELOW}",
                   [*control, *control_z, *late], True,
                   lambda: all(c < m for c, m in zip(control, late)) and all(z < CONTROL_Z_BELOW for z in control_z)),
    ]
    results = [c["result"] for c in conditions]
    if NOT_EVALUABLE in results:
        result = NOT_EVALUABLE
    else:
        result = MET if all(r == MET for r in results) else NOT_MET
    follows = {
        MET: "a log-only tracker is proposed in its own spec; nothing trades on it",
        NOT_MET: "no tracker is proposed; the record's finding 4 gets a dated addendum with these numbers",
        NOT_EVALUABLE: "the rule cannot be read on these inputs: a number it needs does not exist or the "
                       "2023 to 2026 sample is under the minimum; no tracker is proposed on this run",
    }[result]
    reported = {fill: [r for r in summaries[fill]["rows"]
                       if r["kind"] == KIND_PM50 and r["window"] == WINDOW_MORNING and r["symbol"] == ALL_SYMBOLS
                       and r["period"] not in (IN_SAMPLE[0], OUT_OF_SAMPLE[0], ALL_YEARS)]
                for fill in FILLS}
    return {
        "rule": "Design 3: morning touches (before 11:00 ET) of clusters that contain the prior-month midpoint",
        "thresholds": {"z_min": Z_MIN, "min_entries": MIN_ENTRIES, "control_z_below": CONTROL_Z_BELOW},
        "min_entries_read_from": f"{KIND_PM50}, {WINDOW_MORNING}, {OUT_OF_SAMPLE[0]}, the touch fill",
        "numbers": numbers,
        "conditions": conditions,
        "result": result,
        "what_follows": follows,
        "reported_without_threshold": reported,
    }


# ─── The run ──────────────────────────────────────────────────────────────

def _blank_session(symbol: str, day: str, status: str, record: dict, touch: str) -> dict:
    atr = record.get("atr")
    return {"symbol": symbol, "day": day, "status": status, "atr": float(atr) if atr is not None else np.nan,
            "levels": np.nan, "clusters": np.nan, "clusters_of_two_or_more": np.nan, "pm50_cluster": np.nan,
            "midpoints_missing": "", "n_bars": np.nan, "touch_source": touch, "touch_flagged": np.nan,
            "touch_unjudged": np.nan, "touches": np.nan, "entries": np.nan, "dropped_at_next_open": np.nan}


def run(maps_path: Path, bars_dir: Path, touch: str, fill: str, out_dir: Path, log=None) -> dict:
    """The whole run. Walks every session once per fill (the frozen rule
    reads both), writes the requested fill's entries and summary, the
    decision and the manifest, and returns the decision."""
    if log is None:
        def log(message: str) -> None:
            print(message, file=sys.stderr, flush=True)
    started = time.perf_counter()
    git = git_state()
    maps = trades.read_maps(maps_path)
    input_files = sorted(Path(maps_path).glob("*.jsonl")) if Path(maps_path).is_dir() else [Path(maps_path)]
    entries: dict[str, list[dict]] = {name: [] for name in FILLS}
    sessions: list[dict] = []
    years: set[int] = set()
    for symbol in sorted(maps):
        days = maps[symbol]
        ok_days = [day for day in sorted(days) if trades.map_status(days[day]) == trades.MAP_OK]
        by_day: dict[str, pd.DataFrame] = {}
        if ok_days:
            months = {day[:7] for day in ok_days}
            files = [f for f in trades.bars_files(bars_dir, symbol) if f.stem[len(symbol) + 1:] in months]
            input_files += files
            if files:
                bars = trades.read_symbol_bars(bars_dir, symbol, months=[f.stem[len(symbol) + 1:] for f in files])
                by_day = trades.sessions_by_day(bars, ok_days)
        log(f"{symbol}: {len(days)} map days, {len(ok_days)} with a map, {len(by_day)} with bars")
        for day in sorted(days):
            record = days[day]
            status = trades.map_status(record)
            if status != trades.MAP_OK:
                sessions.append(_blank_session(symbol, day, status, record, touch))
                continue
            if day not in by_day:
                sessions.append(_blank_session(symbol, day, NO_BARS, record, touch))
                continue
            unavailable = guides_status(record)
            if unavailable is not None:
                sessions.append(_blank_session(symbol, day, unavailable, record, touch))
                continue
            atr = float(record["atr"])
            levels, missing = level_set(record)
            clusters = build_clusters(levels, atr)
            touched, flagged, unjudged = touch_values(by_day[day], touch)
            years.add(int(day[:4]))
            counts = {}
            for name in FILLS:
                found, touches, dropped = session_entries(touched, clusters, atr, name)
                counts[name] = (len(found), touches, dropped)
                for entry in found:
                    entries[name].append({"symbol": symbol, "day": day, "year": int(day[:4]), "fill": name,
                                          "touch_source": touch, "atr": atr, **entry})
            found, touches, dropped = counts[fill]
            sessions.append({
                "symbol": symbol, "day": day, "status": status, "atr": atr, "levels": len(levels),
                "clusters": len(clusters),
                "clusters_of_two_or_more": sum(1 for c in clusters if c.size >= MIN_LEVELS),
                "pm50_cluster": any(cluster_kind(c) == KIND_PM50 for c in clusters),
                "midpoints_missing": "/".join(missing), "n_bars": len(touched), "touch_source": touch,
                "touch_flagged": flagged, "touch_unjudged": unjudged, "touches": touches, "entries": found,
                "dropped_at_next_open": dropped,
            })
    frames = {name: pd.DataFrame(entries[name], columns=ENTRY_COLUMNS) for name in FILLS}
    summaries = {name: summarise(frames[name], sorted(years), sorted(maps)) for name in FILLS}
    decision = decide(summaries)

    out_dir.mkdir(parents=True, exist_ok=True)
    frames[fill].to_csv(out_dir / "entries.csv", index=False)
    pd.DataFrame(sessions, columns=SESSION_COLUMNS).to_csv(out_dir / "sessions.csv", index=False)
    write_json(out_dir / "summary.json", {"fill": fill, "touch": touch, **summaries[fill]})
    write_json(out_dir / "decision.json", decision)
    walked = [s for s in sessions if s["status"] == trades.MAP_OK]
    write_manifest(
        out_dir, command=MODULE,
        arguments={"maps": str(maps_path), "bars_dir": str(bars_dir), "touch": touch, "fill": fill},
        git=git, inputs=input_files, outputs=["entries.csv", "sessions.csv", "summary.json", "decision.json"],
        extra={"params": {"merge_atr": MERGE_ATR, "min_levels": MIN_LEVELS, "morning_before": MORNING_BEFORE,
                          "z_min": Z_MIN, "min_entries": MIN_ENTRIES, "control_z_below": CONTROL_Z_BELOW},
               "counts": {"maps": len(sessions), "sessions_walked": len(walked),
                          "sessions_guides_unavailable": sum(1 for s in sessions
                                                             if s["status"] == GUIDES_UNAVAILABLE),
                          "entries": {name: int(len(frames[name])) for name in FILLS}}})
    morning = decision["numbers"][fill]
    log(f"{len(walked)} sessions walked of {len(sessions)} maps; {len(frames[fill])} entries under the "
        f"{fill} fill ({len(frames[FILL_TOUCH])} touch, {len(frames[FILL_NEXT_OPEN])} next-open)")
    for key, numbers in morning.items():
        log(f"  {key} ({fill}): entries {numbers['entries']}, mean R {_shown(numbers['mean_r'])}, "
            f"z {_shown(numbers['z'])}")
    log(f"decision: {decision['result']} ({decision['what_follows']})")
    log(f"wrote {out_dir} in {time.perf_counter() - started:.1f} s")
    return decision


def _shown(value) -> str:
    return "NaN" if value is None else f"{value:+.3f}"


# ─── CLI ──────────────────────────────────────────────────────────────────

def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog=f"python -m {MODULE}", description=__doc__.split("\n\n")[0])
    p.add_argument("--maps", required=True, type=Path, help="maps ledger: a .jsonl file or a directory of them")
    p.add_argument("--bars-dir", required=True, type=Path, help="directory of <SYMBOL>-YYYY-MM.parquet bars")
    p.add_argument("--touch", required=True, choices=TOUCH_SOURCES)
    p.add_argument("--fill", required=True, choices=FILLS)
    p.add_argument("--out", required=True, type=Path, help="output directory")
    return p


def main(argv: Optional[list[str]] = None) -> int:
    args = _parser().parse_args(argv)
    run(args.maps, args.bars_dir, args.touch, args.fill, args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
