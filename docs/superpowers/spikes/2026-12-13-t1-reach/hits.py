"""T1 reach study (prereg.md): every stored trade list, re-scored for the hit.

No entry is re-decided for a stored list: each row's fill, stop and targets
are read from the list a rule already wrote, and only the exits H1, H2, H2b
and H12 are computed from the same clean bars. Two groups are built here
because no list of them exists: the fixed-ATR stops on production's own
entries, and the record's E12, which runs through ``trades.run_side`` with
the side's trigger moved to the next level.

    python3 docs/superpowers/spikes/2026-12-13-t1-reach/hits.py --maps <maps dir> --bars-dir <bars dir> \
        --baseline <baseline trades.csv> --reruns <reruns dir> --exp <2026-12-08 experiments dir> \
        --round-one <first round out> --round-two <second round sim2 out> --next-round-data <data dir> \
        --clusters-touch <dir> --clusters-next-open <dir> \
        --out docs/superpowers/spikes/2026-12-13-t1-reach/ledgers
"""
from __future__ import annotations

import argparse
import copy
import gzip
import hashlib
import json
import math
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(HERE.parent / "2026-12-13-fairer-yardstick"))

from lib import playbook_rules as rules  # noqa: E402
from scripts.analysis.level_study import trades  # noqa: E402
import sim2  # noqa: E402  (the verified bar walk)

TOUCH = "touch-extremes-v1"
EXITS = [rules.EXIT_T1_OR_LOSS, rules.EXIT_RATCHET, rules.EXIT_HOLD]
BASE_CHOICES = {"entry": rules.ENTRY_CONFIRMED_CLOSE, "filter": rules.FILTER_DAY_TYPE,
                "stop": rules.STOP_STRUCTURAL, "exits": EXITS}
STOP_K = (0.15, 0.25, 0.50, 0.75, 1.00)
TOLERANCE = 1e-9
SAMPLE_EVERY = 25
KEEP = ["symbol", "day", "side", "attempt", "atr", "entry_min", "fill", "stop", "T1", "T2", "T3", "ratchet_r",
        "t1_or_loss_r", "ratchet_max_rung"]
OUT = ["variant", "symbol", "day", "side", "attempt", "atr", "entry_min", "fill", "stop", "risk_atr", "rungs",
       "t1", "t2", "own_r", "reach", "banked", "h1", "h2", "h2b", "h12", "list_reach", "reach_6dp"]

RERUNS = {
    "base-five": ("Stops", "Stop: five-minute floored"),
    "c01": ("Triggers", "Trigger: nearest level of any kind, full ladder"),
    "c02": ("Triggers", "Trigger: nearest level at least a floor away, full ladder"),
    "c03": ("Triggers", "Trigger: nearest structural level, full ladder"),
    "c04": ("Ladders", "Ladder: every level beyond the trigger (full)"),
    "c05": ("Ladders", "Ladder: nearest level first"),
    "c06": ("Ladders", "Ladder: brief targets plus ATR guides"),
    "c07": ("Ladders", "Ladder: brief targets plus range midpoints"),
    "c08": ("Ladders", "Ladder: builder's targets without spacing"),
    "c09": ("Re-entry", "Re-entry after a stop, structural stop"),
    "c10": ("Re-entry", "Re-entry after a stop, five-minute stop"),
    "o01": ("Triggers", "Trigger: nearest any level, full ladder, five-minute stop"),
    "o02": ("Triggers", "Trigger: nearest any at least a floor away, full ladder, five-minute stop"),
    "o03": ("Triggers", "Trigger: nearest structural level, full ladder, five-minute stop"),
}
EXP = {"v-anyopen": ("Entry scope", "Opened-through sessions entered"),
       "v-guides": ("Entry scope", "ATR guides as targets on blank cards")}
ROUND_ONE = {"sim/orb15-brief": ("Opening range", "Opening range 15 minutes, brief targets"),
             "sim/orb15-range": ("Opening range", "Opening range 15 minutes, range-multiple targets"),
             "sim/orb30-brief": ("Opening range", "Opening range 30 minutes, brief targets"),
             "sim/orb30-range": ("Opening range", "Opening range 30 minutes, range-multiple targets"),
             "sim/wait1000": ("Wait", "No entry before 10:00"),
             **{f"intervals/group-{n}": ("Confirmation bar", f"Confirmation on a {n} minute close")
                for n in (1, 2, 3, 10, 15)}}


def read_ledger(path: Path) -> pd.DataFrame:
    files = [path / "trades.csv"] if (path / "trades.csv").exists() else sorted(path.glob("trades-*.csv"))
    frame = pd.concat([pd.read_csv(f, float_precision="round_trip") for f in files], ignore_index=True)
    frame = frame[frame["traded"].astype(bool)].copy()
    if "attempt" not in frame:
        frame["attempt"] = 1
    for column in KEEP:
        if column not in frame:
            frame[column] = np.nan
    return frame[KEEP]


# ─── The plans ─────────────────────────────────────────────────────────────

def _first(mask: np.ndarray) -> int | None:
    hits = np.flatnonzero(mask)
    return int(hits[0]) if len(hits) else None


def plans(bars: rules.SideBars, side: str, fill_bar: int, fill: float, stop: float, ladder: list[float]) -> dict:
    """Reach, banked and the four plans for one stored trade (prereg.md, Definitions)."""
    sign = rules.direction_sign(side)
    risk = sign * (fill - stop)
    if risk <= 0:
        raise ValueError("the fill is at or beyond the stop")
    favourable = (bars.touch_high if sign == 1 else bars.touch_low)[fill_bar:]
    adverse = (bars.touch_low if sign == 1 else bars.touch_high)[fill_bar:]
    opens = bars.open[fill_bar:]
    last = float(bars.close[-1])

    def r_of(price: float) -> float:
        return sign * (price - fill) / risk

    def stopped_at(i: int, level: float) -> float:
        if i == 0:
            return level
        return min(level, float(opens[i])) if sign == 1 else max(level, float(opens[i]))

    s = _first(sign * (adverse - stop) <= 0)

    def take(target: float | None) -> tuple[float, bool]:
        """Out at *target*, else the first stop, else the close. Also whether the target was banked."""
        t = _first(sign * (favourable - target) >= 0) if target is not None else None
        if t is not None and (s is None or t < s):
            return r_of(target), True
        if s is not None:
            return r_of(stopped_at(s, stop)), False
        return r_of(last), False

    t1 = ladder[0] if ladder else None
    t2 = ladder[1] if len(ladder) > 1 else None
    h1, banked = take(t1)
    touch1 = _first(sign * (favourable - t1) >= 0) if t1 is not None else None
    reach = touch1 is not None and (s is None or touch1 <= s)
    if t2 is None:
        h2, h2b = h1, h1
    else:
        h2, _ = take(t2)
        if not banked:
            h2b = h1
        else:
            touch2 = _first(sign * (favourable - t2) >= 0)
            even = _first(sign * (adverse[touch1 + 1:] - fill) <= 0)
            even = None if even is None else even + touch1 + 1
            if touch2 is not None and (touch2 == touch1 or even is None or touch2 < even):
                h2b = r_of(t2)
            elif even is not None:
                h2b = r_of(stopped_at(even, fill))
            else:
                h2b = r_of(last)
    return {"reach": bool(reach), "banked": bool(banked), "h1": h1, "h2": h2, "h2b": h2b,
            "h12": 0.5 * h1 + 0.5 * h2b, "rungs": len(ladder),
            "t1": t1 if t1 is not None else math.nan, "t2": t2 if t2 is not None else math.nan}


def check_against_walk(bars, side, fill_bar, fill, stop, ladder, got: dict, where: str) -> None:
    want = {"h1": sim2.walk(bars, side, fill_bar, fill, stop, ladder, exit_rung=1)[0]}
    if len(ladder) > 1:
        want["h2"] = sim2.walk(bars, side, fill_bar, fill, stop, ladder, exit_rung=2)[0]
        want["h2b"] = sim2.walk(bars, side, fill_bar, fill, stop, ladder, ratchet=True, exit_rung=2)[0]
    for name, value in want.items():
        if abs(value - got[name]) > TOLERANCE:
            raise RuntimeError(f"{where}: plan {name} {got[name]} is not the bar walk's {value}")


# ─── E12, rebuilt ──────────────────────────────────────────────────────────

def e12_rows(bars: rules.SideBars, record: dict, flagged: int) -> list[dict]:
    level_set = trades._level_set(record, trades.LEVELS_MAP)
    if level_set.status != "ok":
        return []
    out = []
    for side in trades.SIDES:
        own = record["sides"][side]
        trigger = own.get("trigger")
        if trigger is None or not math.isfinite(float(trigger)):
            continue
        sign = rules.direction_sign(side)
        beyond = [price for price, _names in level_set.levels if sign * (price - float(trigger)) > rules.LEVEL_TOLERANCE]
        if not beyond:
            continue
        synthetic = copy.copy(record)
        synthetic["sides"] = dict(record["sides"])
        synthetic["sides"][side] = {**own, "trigger": min(beyond) if sign == 1 else max(beyond)}
        row = trades.run_side(bars, side, synthetic, BASE_CHOICES, TOUCH, flagged)
        if row["traded"]:
            out.append({k: row.get(k) for k in KEEP if k != "attempt"} | {"attempt": 1})
    return out


# ─── The run ───────────────────────────────────────────────────────────────

def run_symbol(args: tuple) -> pd.DataFrame:
    symbol, maps_path, bars_dir, lists = args
    maps = trades.read_maps(Path(maps_path) / f"maps-{symbol}.jsonl")
    days = maps[symbol]
    tradable = sorted(day for day in days if trades.map_status(days[day]) == trades.MAP_OK)
    months = sorted({day[:7] for day in tradable})
    sessions = trades.sessions_by_day(trades.read_symbol_bars(bars_dir, symbol, months=months), tradable)
    cache: dict[str, tuple] = {}
    for day in tradable:
        if day in sessions:
            touched, flagged = trades.touch_columns(sessions[day], TOUCH)
            cache[day] = (rules.SideBars.from_frame(touched), flagged)

    lists = dict(lists)
    lists["e12"] = pd.DataFrame([row for day, (bars, flagged) in cache.items()
                                 for row in e12_rows(bars, days[day], flagged)], columns=KEEP)
    base = lists["production"]
    for k in STOP_K:
        moved = base.copy()
        sign = np.where(moved["side"] == "CALL", 1, -1)
        moved["stop"] = moved["fill"] - sign * k * moved["atr"]
        moved["ratchet_r"] = np.nan
        moved["t1_or_loss_r"] = np.nan
        moved["ratchet_max_rung"] = np.nan
        lists[f"stop-{k:.2f}"] = moved

    out = []
    counter = 0
    for variant, frame in lists.items():
        for row in frame.itertuples(index=False):
            bars, _flagged = cache[row.day]
            fill_bar = int(np.searchsorted(bars.minute, int(row.entry_min), side="left"))
            if fill_bar >= len(bars) or int(bars.minute[fill_bar]) != int(row.entry_min):
                raise RuntimeError(f"{variant} {symbol} {row.day} {row.side}: no bar at minute {row.entry_min}")
            sign = rules.direction_sign(row.side)
            listed = [float(t) for t in (row.T1, row.T2, row.T3) if t is not None and math.isfinite(float(t))]
            ladder = [t for t in listed if sign * (t - row.fill) > 0]
            got = plans(bars, row.side, fill_bar, float(row.fill), float(row.stop), ladder)
            where = f"{variant} {symbol} {row.day} {row.side}"
            known = row.t1_or_loss_r
            if (len(ladder) == len(listed) and ladder and known is not None and math.isfinite(float(known))
                    and abs(got["h1"] - float(known)) > TOLERANCE):
                raise RuntimeError(f"{where}: H1 {got['h1']} is not the list's T1-or-loss {known}")
            counter += 1
            if counter % SAMPLE_EVERY == 0:
                check_against_walk(bars, row.side, fill_bar, float(row.fill), float(row.stop), ladder, got, where)
            # A target computed in floating point (a range multiple) can sit a hair beyond the price a bar
            # touches exactly. The plans use the list's own numbers; this column counts what a level
            # rounded to six decimals would have reached.
            rounded = [round(t, 6) for t in ladder]
            reach_6dp = (plans(bars, row.side, fill_bar, float(row.fill), float(row.stop), rounded)["reach"]
                         if rounded != ladder else got["reach"])
            rung = row.ratchet_max_rung
            list_reach = (float(rung) >= 1) if rung is not None and math.isfinite(float(rung)) else math.nan
            own = row.ratchet_r
            if own is None or not math.isfinite(float(own)):     # the fixed-ATR stops: production's ratchet
                own = sim2.walk(bars, row.side, fill_bar, float(row.fill), float(row.stop), ladder, ratchet=True)[0]
            out.append({"variant": variant, "symbol": symbol, "day": row.day, "side": row.side,
                        "attempt": int(row.attempt), "atr": float(row.atr), "entry_min": int(row.entry_min),
                        "fill": float(row.fill), "stop": float(row.stop),
                        "risk_atr": sign * (float(row.fill) - float(row.stop)) / float(row.atr),
                        "own_r": float(own), "list_reach": list_reach if isinstance(list_reach, float) else int(list_reach),
                        "reach_6dp": bool(reach_6dp), **got})
    print(f"{symbol}: {len(out)} trades over {len(lists)} lists, {counter // SAMPLE_EVERY} checked against the walk",
          flush=True)
    return pd.DataFrame(out, columns=OUT)


def write_gz(frame: pd.DataFrame, path: Path) -> None:
    frame = frame.copy()
    for column in frame.columns:                      # booleans as 0/1, for size
        if frame[column].dtype == bool:
            frame[column] = frame[column].astype(int)
    text = frame.to_csv(index=False, float_format="%.7g").encode()
    with open(path, "wb") as handle:
        with gzip.GzipFile(filename="", mode="wb", fileobj=handle, mtime=0) as zipped:
            zipped.write(text)


def main() -> int:
    p = argparse.ArgumentParser()
    for name in ("maps", "bars-dir", "baseline", "reruns", "exp", "round-one", "round-two", "next-round-data",
                 "clusters-touch", "clusters-next-open", "out"):
        p.add_argument(f"--{name}", required=True)
    p.add_argument("--symbols", default="IWM,QQQ,SPY")
    a = p.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    catalog = [{"variant": "production", "group": "Production", "source": "baseline ledger",
                "label": "Production: confirmed close, day-type filter, structural stop, brief ladder"},
               {"variant": "e12", "group": "Close past the next level", "source": "record E12, rebuilt here",
                "label": "E12: confirm the close beyond the next level past the trigger"}]
    lists: dict[str, pd.DataFrame] = {}
    base = pd.read_csv(a.baseline, float_precision="round_trip")
    base = base[base["traded"].astype(bool)].copy()
    base["attempt"] = 1
    lists["production"] = base[KEEP]
    for k in STOP_K:
        catalog.append({"variant": f"stop-{k:.2f}", "group": "Stops", "source": "second and third rounds",
                        "label": f"Stop: {k:.2f} ATR from the fill"})
    for root, table, source in ((a.reruns, RERUNS, "reruns of 2026-12-12"), (a.exp, EXP, "2026-12-08 experiments"),
                                (a.round_one, ROUND_ONE, "first round")):
        for name, (group, label) in table.items():
            variant = name.split("/")[-1]
            lists[variant] = read_ledger(Path(root) / name)
            catalog.append({"variant": variant, "group": group, "source": source, "label": label})
    for family, where in (("dt", "at the trigger, brief plan"), ("dl", "at any brief level, setup-bar stop")):
        for tf in (5, 15, 60):
            for tfc in (False, True):
                variant = f"{family}-{tf}{'-tfc' if tfc else ''}"
                lists[variant] = read_ledger(Path(a.round_two) / variant)
                catalog.append({"variant": variant, "group": "Strat, next-open fill", "source": "second round",
                                "label": f"Strat on {tf} minute bars {where}, next-open fill"
                                         f"{', 5/15/60 continuity' if tfc else ''}"})
    step2 = pd.read_csv(Path(a.next_round_data) / "step2-trades.csv.gz", float_precision="round_trip")
    step2["attempt"] = 1
    step2["t1_or_loss_r"] = np.nan
    names = {"2-1-2": "2-1-2", "3-1-2": "3-1-2", "2-2": "2-2 reversal", "any": "any pattern"}
    for run, part in step2.groupby("run"):
        family, tf, tfc, pattern = run.split("-", 3)
        lists[f"break-{run}"] = part[KEEP]
        catalog.append({"variant": f"break-{run}", "group": "Strat, on the break", "source": "third round",
                        "label": f"Strat family {family}, {tf} minute, {names[pattern]}, on the break"
                                 f"{', 15/60 continuity' if tfc == 'tfc' else ''}"})

    jobs = [(s, a.maps, a.bars_dir, {v: f[f["symbol"] == s] for v, f in lists.items()})
            for s in a.symbols.split(",")]
    with Pool(len(jobs)) as pool:
        frames = pool.map(run_symbol, jobs)
    scored = pd.concat(frames, ignore_index=True)

    # What the subsets of production's trades read: the features of the third round and the card's own distances.
    features = pd.read_csv(Path(a.next_round_data) / "step1-trades.csv.gz")[
        ["symbol", "day", "side", "gap_atr", "rvol5", "label_available", "label_1d"]]
    card = pd.read_csv(a.baseline, low_memory=False)
    card = card[card["traded"].astype(bool)][["symbol", "day", "side", "trigger", "T1", "atr"]]
    card["trigger_to_t1_atr"] = (card["T1"] - card["trigger"]).abs() / card["atr"]
    features = features.merge(card[["symbol", "day", "side", "trigger_to_t1_atr"]], on=["symbol", "day", "side"],
                              how="left", validate="1:1")

    first = json.loads((Path(a.round_one) / "eval" / "results.json").read_text())
    filters = [v for v in first["variants"] if str(v["variant"])[0] in "145"]
    clusters = []
    for fill, path in (("touch", a.clusters_touch), ("next-open", a.clusters_next_open)):
        entries = pd.read_csv(Path(path) / "entries.csv")
        entries = entries[entries["before_11"].astype(bool)]
        clusters.append(entries[["symbol", "day", "fill", "kind", "direction", "atr", "entry", "stop", "target",
                                 "outcome", "r"]])
    clusters = pd.concat(clusters, ignore_index=True)

    files = {"trades.csv.gz": scored, "features.csv.gz": features, "clusters.csv.gz": clusters,
             "catalog.csv.gz": pd.DataFrame(catalog), "baseline-days.csv.gz": pd.DataFrame(
                 {"day": sorted(pd.read_csv(a.baseline, usecols=["day"])["day"].unique())})}
    sums = []
    for name, frame in files.items():
        write_gz(frame, out / name)
        sums.append(f"{hashlib.sha256((out / name).read_bytes()).hexdigest()}  {name}")
        print(f"{name}: {len(frame)} rows, {(out / name).stat().st_size} bytes")
    (out / "first-round-filters.json").write_text(json.dumps(filters, indent=1))
    sums.append(f"{hashlib.sha256((out / 'first-round-filters.json').read_bytes()).hexdigest()}  "
                "first-round-filters.json")
    (out / "SHA256SUMS").write_text("\n".join(sums) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
