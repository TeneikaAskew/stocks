"""T1, T2 and T3 reach by ticker and block (prereg.md). A count: no entry is re-decided, no verdict.

    python3 docs/superpowers/spikes/2026-12-14-rung-reach/rungs.py build --maps <maps dir> --bars-dir <bars dir> \
        --baseline <baseline trades.csv> --next-round-data <third round data dir> \
        --t1-reach-ledgers <T1 reach study ledgers dir> --clusters-touch <clusters dir> \
        --out docs/superpowers/spikes/2026-12-14-rung-reach/ledgers
    python3 docs/superpowers/spikes/2026-12-14-rung-reach/rungs.py tables \
        --ledgers docs/superpowers/spikes/2026-12-14-rung-reach/ledgers \
        --out docs/superpowers/spikes/2026-12-14-rung-reach/results
"""
from __future__ import annotations

import argparse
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

from lib import playbook_rules as rules  # noqa: E402
from scripts.analysis.level_study import clusters, trades  # noqa: E402

TOUCH = "touch-extremes-v1"
BLOCKS = ("P1", "P2", "P3", "P4", "P5")
SYMBOLS = ("IWM", "QQQ", "SPY")
ENTRIES = {"production": "Production",
           "L-15-all-any": "Strat 15 min, any brief level, any pattern, on the break",
           "L-15-tfc-any": "Strat 15 min, any brief level, any pattern, 15/60 continuity, on the break",
           "L-15-all-2-2": "Strat 15 min, any brief level, 2-2 reversal, on the break",
           "L-5-all-2-2": "Strat 5 min, any brief level, 2-2 reversal, on the break",
           "pm50": "Prior-month 50% cluster, morning entries"}
KEY = ["symbol", "day", "side"]


def blocks_of(days) -> dict[str, str]:
    days = sorted(days)
    size = len(days) // len(BLOCKS)
    kept = days[len(days) - size * len(BLOCKS):]
    return {day: f"P{i // size + 1}" for i, day in enumerate(kept)}


def _first(mask: np.ndarray) -> int | None:
    hits = np.flatnonzero(mask)
    return int(hits[0]) if len(hits) else None


def rung_reach(bars: rules.SideBars, sign: int, start: int, stop: float, rungs: list[float]) -> dict:
    """Reach and banked of up to three rungs against a stop that never moves, bars from *start*.
    A rung counts only if the rung before it does (production's ladder walks them in order)."""
    favourable = (bars.touch_high if sign == 1 else bars.touch_low)[start:]
    adverse = (bars.touch_low if sign == 1 else bars.touch_high)[start:]
    s = _first(sign * (adverse - stop) <= 0)
    out = {}
    reach = banked = True
    for k in range(3):
        if k < len(rungs):
            t = _first(sign * (favourable - rungs[k]) >= 0)
            reach = reach and t is not None and (s is None or t <= s)
            banked = banked and t is not None and (s is None or t < s)
            out[f"t{k + 1}"] = rungs[k]
        else:
            reach = banked = False
            out[f"t{k + 1}"] = math.nan
        out[f"reach{k + 1}"] = int(reach)
        out[f"banked{k + 1}"] = int(banked)
    return out


def run_symbol(args: tuple) -> pd.DataFrame:
    symbol, maps_path, bars_dir, lists, cluster_entries = args
    days = trades.read_maps(Path(maps_path) / f"maps-{symbol}.jsonl")[symbol]
    tradable = sorted(day for day in days if trades.map_status(days[day]) == trades.MAP_OK)
    months = sorted({day[:7] for day in tradable})
    sessions = trades.sessions_by_day(trades.read_symbol_bars(bars_dir, symbol, months=months), tradable)
    cache: dict[str, rules.SideBars] = {}

    def bars_of(day: str) -> rules.SideBars:
        if day not in cache:
            touched, _flagged = trades.touch_columns(sessions[day], TOUCH)
            cache[day] = rules.SideBars.from_frame(touched)
        return cache[day]

    out = []
    for entry, frame in lists.items():
        for row in frame.itertuples(index=False):
            bars = bars_of(row.day)
            sign = rules.direction_sign(row.side)
            start = int(np.searchsorted(bars.minute, int(row.entry_min), side="left"))
            if int(bars.minute[start]) != int(row.entry_min):
                raise RuntimeError(f"{entry} {symbol} {row.day} {row.side}: no bar at minute {row.entry_min}")
            listed = [float(t) for t in (row.T1, row.T2, row.T3) if t is not None and math.isfinite(float(t))]
            rungs = [t for t in listed if sign * (t - row.fill) > 0]
            got = rung_reach(bars, sign, start, float(row.stop), rungs)
            known = getattr(row, "hold_max_rung", math.nan)
            if (len(rungs) == len(listed) and known is not None and math.isfinite(float(known))
                    and got["reach1"] + got["reach2"] + got["reach3"] != int(known)):
                raise RuntimeError(f"{entry} {symbol} {row.day} {row.side}: {got} is not the ledger's "
                                   f"hold_max_rung {known}")
            out.append({"entry": entry, "symbol": symbol, "day": row.day, "side": row.side,
                        "start_minute": int(row.entry_min), "fill": float(row.fill), "stop": float(row.stop),
                        "atr": float(row.atr), **got})
    for row in cluster_entries.itertuples(index=False):
        bars = bars_of(row.day)
        record = days[row.day]
        sign = 1 if row.direction == "up" else -1
        levels, _missing = clusters.level_set(record)
        prices = sorted(c.price for c in clusters.build_clusters(levels, float(record["atr"])))
        if min(abs(p - row.target) for p in prices) > 1e-6:
            raise RuntimeError(f"pm50 {symbol} {row.day}: target {row.target} is not one of the session's clusters")
        beyond = sorted((p for p in prices if sign * (p - row.target) > 1e-6), key=lambda p: sign * p)[:2]
        start = int(row.touch_bar) + 1
        got = rung_reach(bars, sign, start, float(row.stop), [float(row.target)] + beyond)
        if bool(got["banked1"]) != (row.outcome == "target"):
            raise RuntimeError(f"pm50 {symbol} {row.day}: banked T1 {got['banked1']} is not the command's "
                               f"outcome {row.outcome}")
        out.append({"entry": "pm50", "symbol": symbol, "day": row.day, "side": "CALL" if sign == 1 else "PUT",
                    "start_minute": int(bars.minute[start]) if start < len(bars) else -1,
                    "fill": float(row.entry), "stop": float(row.stop), "atr": float(record["atr"]), **got})
    print(f"{symbol}: {len(out)} trades", flush=True)
    return pd.DataFrame(out)


def build(a) -> int:
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    base = pd.read_csv(a.baseline, float_precision="round_trip")
    block = blocks_of(base["day"].unique())
    base = base[base["traded"].astype(bool)]
    step2 = pd.read_csv(Path(a.next_round_data) / "step2-trades.csv.gz", float_precision="round_trip")
    lists = {"production": base[KEY + ["atr", "entry_min", "fill", "stop", "T1", "T2", "T3", "hold_max_rung"]]}
    for run in ("L-15-all-any", "L-15-tfc-any", "L-15-all-2-2", "L-5-all-2-2"):
        lists[run] = step2.loc[step2["run"] == run, KEY + ["atr", "entry_min", "fill", "stop", "T1", "T2", "T3"]]
    entries = pd.read_csv(Path(a.clusters_touch) / "entries.csv", float_precision="round_trip")
    entries = entries[(entries["kind"] == "PM50 cluster") & entries["before_11"].astype(bool)]
    jobs = [(s, a.maps, a.bars_dir, {e: f[f["symbol"] == s] for e, f in lists.items()},
             entries[entries["symbol"] == s]) for s in SYMBOLS]
    with Pool(len(jobs)) as pool:
        frame = pd.concat(pool.map(run_symbol, jobs), ignore_index=True)
    frame["block"] = frame["day"].map(block).fillna("")

    # T1 reach of every production and Strat trade against the T1 reach study's ledger.
    earlier = pd.read_csv(Path(a.t1_reach_ledgers) / "trades.csv.gz",
                          usecols=["variant", "symbol", "day", "side", "attempt", "reach"])
    names = {"production": "production", **{f"break-{run}": run for run in lists if run != "production"}}
    earlier = earlier[earlier["variant"].isin(names)].assign(entry=lambda f: f["variant"].map(names))
    merged = frame[frame["entry"] != "pm50"].merge(earlier, on=["entry"] + KEY, how="left", validate="1:1")
    if merged["reach"].isna().any() or (merged["reach"].astype(int) != merged["reach1"]).any():
        raise RuntimeError("T1 reach differs from the T1 reach study's ledger")
    print(f"T1 reach equals the T1 reach study's on {len(merged)} trades; production's rung count equals "
          "the ledger's hold_max_rung; the cluster's banked T1 equals the command's outcome")

    text = frame.to_csv(index=False, float_format="%.8g").encode()
    with open(out / "rungs.csv.gz", "wb") as handle:
        with gzip.GzipFile(filename="", mode="wb", fileobj=handle, mtime=0) as zipped:
            zipped.write(text)
    digest = hashlib.sha256((out / "rungs.csv.gz").read_bytes()).hexdigest()
    (out / "SHA256SUMS").write_text(f"{digest}  rungs.csv.gz\n")
    print(f"rungs.csv.gz: {len(frame)} rows, {(out / 'rungs.csv.gz').stat().st_size} bytes")
    return 0


def measure(part: pd.DataFrame) -> dict:
    n = len(part)
    res = {"trades": int(n)}
    sign = np.where(part["side"] == "CALL", 1, -1)
    risk = sign * (part["fill"] - part["stop"])
    for k in (1, 2, 3):
        has = part[f"t{k}"].notna()
        distance = (sign * (part[f"t{k}"] - part["fill"]) / risk)[has]
        res[f"has{k}"] = float(has.mean()) if n else math.nan
        res[f"reach{k}"] = float(part[f"reach{k}"].mean()) if n else math.nan
        res[f"banked{k}"] = float(part[f"banked{k}"].mean()) if n else math.nan
        res[f"reach{k}_n"] = int(part[f"reach{k}"].sum())
        res[f"reach{k}_given"] = float(part.loc[has, f"reach{k}"].mean()) if has.any() else math.nan
        res[f"distance{k}_r"] = float(distance.median()) if has.any() else math.nan
        in_atr = (sign * (part[f"t{k}"] - part["fill"]) / part["atr"])[has]
        res[f"distance{k}_atr"] = float(in_atr.median()) if has.any() else math.nan
    res["risk_atr"] = float((risk / part["atr"]).median()) if n else math.nan
    return res


def tables(a) -> int:
    src, out = Path(a.ledgers), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    digest, name = (src / "SHA256SUMS").read_text().split()
    if hashlib.sha256((src / name).read_bytes()).hexdigest() != digest:
        raise RuntimeError(f"{name} does not match SHA256SUMS")
    frame = pd.read_csv(src / name)
    frame = frame[frame["block"].isin(BLOCKS)]
    result: dict = {}

    def pct(v) -> str:
        return "n/a" if v is None or not math.isfinite(v) else f"{100 * v:.0f}%"

    md = ["# T1, T2 and T3 reach: results", "",
          "Reach: the rung is touched on or before the first bar that touches the stop; the stop never moves. "
          "Every rate is of all trades in the cell; a trade whose card has no T2 or T3 counts as not reaching it. "
          "In brackets: the rate among the trades that have that rung. No costs. No verdict.", ""]
    for entry, label in ENTRIES.items():
        rows = frame[frame["entry"] == entry]
        result[entry] = {}
        whole = measure(rows)
        md += [f"## {label}", "",
               f"{whole['trades']} trades. Median distance from the fill, in stop distances: T1 "
               f"{whole['distance1_r']:.2f}, T2 {whole['distance2_r']:.2f}, T3 {whole['distance3_r']:.2f}; in ATR: "
               f"{whole['distance1_atr']:.2f}, {whole['distance2_atr']:.2f}, {whole['distance3_atr']:.2f} "
               f"(median stop {whole['risk_atr']:.2f} ATR). "
               f"Banked (strictly before the stop's bar): T1 {pct(whole['banked1'])}, T2 {pct(whole['banked2'])}, "
               f"T3 {pct(whole['banked3'])}.", "",
               "| Ticker | Block | Trades | Has T2 | Has T3 | T1 reach | T2 reach | T3 reach |",
               "|---|---|---|---|---|---|---|---|"]
        for symbol in ("All",) + SYMBOLS:
            of_symbol = rows if symbol == "All" else rows[rows["symbol"] == symbol]
            for blk in ("All",) + BLOCKS:
                part = of_symbol if blk == "All" else of_symbol[of_symbol["block"] == blk]
                m = measure(part)
                result[entry][f"{symbol}|{blk}"] = m
                md.append(f"| {symbol} | {blk} | {m['trades']} | {pct(m['has2'])} | {pct(m['has3'])} "
                          f"| {pct(m['reach1'])} | {pct(m['reach2'])} ({pct(m['reach2_given'])}) "
                          f"| {pct(m['reach3'])} ({pct(m['reach3_given'])}) |")
        md.append("")
    (out / "results.json").write_text(json.dumps(result, indent=1))
    (out / "results.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))
    return 0


def main() -> int:
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build")
    for name in ("maps", "bars-dir", "baseline", "next-round-data", "t1-reach-ledgers", "clusters-touch", "out"):
        b.add_argument(f"--{name}", required=True)
    t = sub.add_parser("tables")
    t.add_argument("--ledgers", required=True)
    t.add_argument("--out", required=True)
    a = p.parse_args()
    return build(a) if a.command == "build" else tables(a)


if __name__ == "__main__":
    raise SystemExit(main())
