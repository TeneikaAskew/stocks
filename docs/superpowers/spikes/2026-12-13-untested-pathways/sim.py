"""Spike runner for the untested pathways (prereg.md, experiments 2, 3 and the day features).

One pass over the decision set per symbol. Every trade row is written by the
repository's own ``scripts.analysis.level_study.trades.run_side`` (trigger,
entry, filter, stop, ladder, exits in production's order); this file only
registers the spike's entry scans and the opening range's filter adaptation
with the rule tables, and hands ``run_side`` a map record whose trigger, stop
and targets are the experiment's.

    python3 docs/superpowers/spikes/2026-12-13-untested-pathways/sim.py \
        --maps <maps dir> --bars-dir <bars dir> --out <out dir>

Writes, per symbol: features-<S>.csv and one ledger per run under <out>/<run>/.
The ``parity`` run is production's own choice and must equal the baseline
ledger row for row (checked by evaluate.py).
"""
from __future__ import annotations

import argparse
import copy
import math
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO))

from lib import playbook_rules as rules  # noqa: E402
from scripts.analysis.level_study import trades  # noqa: E402

TOUCH = "touch-extremes-v1"
EXITS = [rules.EXIT_T1_OR_LOSS, rules.EXIT_RATCHET, rules.EXIT_HOLD]
WAIT_BAR = 30          # 10:00 is bar 30 of the session
ORB_MINUTES = (15, 30)
RANGE_MULTIPLES = (1.0, 2.0, 3.0)


def _entry_from(name: str, first_bar: int, opening_gap: bool):
    def rule(bars, side, trigger):
        return rules._confirmed_close(bars, side, trigger, rule=name, opening_gap=opening_gap,
                                      from_close_bar=first_bar)
    return rule


def _filter_after(name: str, first_bar: int):
    """day-type-v1 with the opposite trigger's touches counted from *first_bar*
    on (prereg.md, experiment 3): both extremes of an opening range are touched
    while it forms. The flat-day test is production's, on the whole session."""
    def rule(bars, side, fill_bar, opposite_trigger, atr):
        before = slice(0, fill_bar)
        range_atr = float((bars.touch_high[before].max() - bars.touch_low[before].min()) / atr)
        opposite = "PUT" if side == "CALL" else "CALL"
        later = rules.SideBars(open=bars.open[first_bar:], close=bars.close[first_bar:],
                               touch_high=bars.touch_high[first_bar:], touch_low=bars.touch_low[first_bar:],
                               minute=bars.minute[first_bar:])
        found = rules.first_touch_bar(later, opposite, opposite_trigger)
        opp_first = None if found is None else found + first_bar
        if opp_first is not None and opp_first < fill_bar:
            return rules.Filter(name, False, "opposite_printed_first", opp_first, range_atr)
        minute = int(bars.minute[fill_bar])
        if minute > rules.PARAMS["late_minute"] and range_atr < rules.PARAMS["flat_range_atr"]:
            return rules.Filter(name, False, "late_and_flat", opp_first, range_atr)
        return rules.Filter(name, True, None, opp_first, range_atr)
    return rule


def register() -> None:
    rules.ENTRY_RULES["confirmed-close-from-1000"] = _entry_from("confirmed-close-from-1000", WAIT_BAR, True)
    for n in ORB_MINUTES:
        rules.ENTRY_RULES[f"orb-{n}"] = _entry_from(f"orb-{n}", n, False)
        rules.FILTER_RULES[f"day-type-after-{n}"] = _filter_after(f"day-type-after-{n}", n)


BASE_CHOICES = {"entry": rules.ENTRY_CONFIRMED_CLOSE, "filter": rules.FILTER_DAY_TYPE,
                "stop": rules.STOP_STRUCTURAL, "exits": EXITS}


def _orb_record(record: dict, bars: rules.SideBars, n: int, ladder: str, choices: dict) -> dict | None:
    """The map record with the opening range as both sides' trigger and stop."""
    if len(bars) < n + 6:
        return None
    high = float(bars.touch_high[:n].max())
    low = float(bars.touch_low[:n].min())
    height = high - low
    if not math.isfinite(height) or height <= 0:
        return None
    out = copy.copy(record)
    out["sides"] = {}
    for side, trigger, stop in (("CALL", high, low), ("PUT", low, high)):
        sign = rules.direction_sign(side)
        if ladder == "range":
            prices = [trigger + sign * k * height for k in RANGE_MULTIPLES]
        else:  # the brief's targets for the side that lie beyond the fill, in the brief's order
            entry = rules.ENTRY_RULES[choices["entry"]](bars, side, trigger=trigger)
            brief = trades._targets(record["sides"][side])
            prices = ([p for p in brief if sign * (p - entry.fill) > 0] if entry.status == "entered" else [])
        out["sides"][side] = {"trigger": trigger, "stop": stop, "targets": [{"price": p} for p in prices]}
    return out


def _features(record: dict, bars: rules.SideBars) -> dict:
    n = len(bars)
    row = {"symbol": record["symbol"], "day": record["day"], "n_bars": n,
           "atr": record.get("atr"), "atr_14": record.get("atr_14"), "atr_5": record.get("atr_5"),
           "prior_close": record.get("prior_close"), "reference": record.get("reference"),
           "pre_high": record.get("pre_high"), "pre_low": record.get("pre_low"),
           "open_0930": float(bars.open[0]),
           "day_high": float(bars.touch_high.max()), "day_low": float(bars.touch_low.min()),
           "day_close": float(bars.close[-1])}
    w = min(WAIT_BAR, n)
    row.update(first30_high=float(bars.touch_high[:w].max()), first30_low=float(bars.touch_low[:w].min()),
               first30_close=float(bars.close[w - 1]))
    for side in trades.SIDES:
        trigger = record["sides"][side]["trigger"]
        key = side.lower()
        row[f"{key}_trigger"] = trigger if trigger is not None else np.nan
        touched = (rules.first_touch_bar(bars, side, float(trigger))
                   if trigger is not None and math.isfinite(trigger) else None)
        row[f"{key}_first_touch_bar"] = touched if touched is not None else np.nan
    return row


def run_symbol(args: tuple) -> str:
    symbol, maps_path, bars_dir, out_dir = args
    register()
    maps = trades.read_maps(Path(maps_path) / f"maps-{symbol}.jsonl")
    days = maps[symbol]
    tradable = sorted(day for day in days if trades.map_status(days[day]) == trades.MAP_OK)
    months = sorted({day[:7] for day in tradable})
    sessions = trades.sessions_by_day(trades.read_symbol_bars(bars_dir, symbol, months=months), tradable)
    features: list[dict] = []
    ledgers: dict[str, list[dict]] = {}

    def add(run: str, row: dict) -> None:
        ledgers.setdefault(run, []).append(row)

    wait_choices = dict(BASE_CHOICES, entry="confirmed-close-from-1000")
    for day in tradable:
        if day not in sessions:
            continue
        record = days[day]
        touched, flagged = trades.touch_columns(sessions[day], TOUCH)
        bars = rules.SideBars.from_frame(touched)
        features.append(_features(record, bars))
        for side in trades.SIDES:
            add("parity", trades.run_side(bars, side, record, BASE_CHOICES, TOUCH, flagged))
            add("wait1000", trades.run_side(bars, side, record, wait_choices, TOUCH, flagged))
        for n in ORB_MINUTES:
            choices = dict(BASE_CHOICES, entry=f"orb-{n}", filter=f"day-type-after-{n}")
            for ladder in ("brief", "range"):
                orb = _orb_record(record, bars, n, ladder, choices)
                if orb is None:
                    continue
                for side in trades.SIDES:
                    add(f"orb{n}-{ladder}", trades.run_side(bars, side, orb, choices, TOUCH, flagged))
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(features).to_csv(out / f"features-{symbol}.csv", index=False)
    for run, rows in ledgers.items():
        (out / run).mkdir(exist_ok=True)
        pd.DataFrame(rows).to_csv(out / run / f"trades-{symbol}.csv", index=False)
    return f"{symbol}: {len(features)} sessions"


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--maps", required=True)
    p.add_argument("--bars-dir", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--symbols", default="IWM,QQQ,SPY")
    a = p.parse_args()
    jobs = [(s, a.maps, a.bars_dir, a.out) for s in a.symbols.split(",")]
    with Pool(len(jobs)) as pool:
        for line in pool.imap_unordered(run_symbol, jobs):
            print(line, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
