"""What should IWM's strategy be? (prereg.md). Reads only committed ledgers.

    python3 docs/superpowers/spikes/2026-12-19-iwm-strategy/iwm.py \
        --ledgers docs/superpowers/spikes/2026-12-13-t1-reach/ledgers \
        --baseline docs/superpowers/spikes/2026-12-13-next-round/data/baseline-ledger.csv.gz \
        --out docs/superpowers/spikes/2026-12-19-iwm-strategy/results
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

BLOCKS = ("P1", "P2", "P3", "P4", "P5")
EXITS = {"own_r": "ratchet", "h1": "out at T1", "h2": "out at T2", "h2b": "out at T2, stop to the fill at T1",
         "h12": "half at T1, half at T2"}
Z_BAR = 1.96
ALPHA = 0.05
MIN_BLOCK = 50
MIN_HISTORY = 100
TEST_YEARS = list(range(2019, 2027))
NAMED = "break-L-5-all-2-2"


def blocks_of(days) -> dict:
    days = sorted(days)
    size = len(days) // len(BLOCKS)
    kept = days[len(days) - size * len(BLOCKS):]
    return {day: f"P{i // size + 1}" for i, day in enumerate(kept)}


def upper_tail(z: float) -> float:
    return 0.5 * math.erfc(z / math.sqrt(2.0)) if math.isfinite(z) else 1.0


def mean_se(x: np.ndarray) -> dict:
    n = len(x)
    se = float(x.std(ddof=1) / math.sqrt(n)) if n > 1 else math.nan
    mean = float(x.mean()) if n else math.nan
    return {"mean": mean, "se": se, "z": mean / se if se and se > 0 else math.nan, "n": n}


def f(v, d=3) -> str:
    return "n/a" if v is None or not math.isfinite(v) else f"{v:+.{d}f}"


def pct(v) -> str:
    return "n/a" if v is None or not math.isfinite(v) else f"{100 * v:.0f}%"


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--ledgers", required=True)
    p.add_argument("--baseline", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    src, out = Path(a.ledgers), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    block = blocks_of(pd.read_csv(src / "baseline-days.csv.gz")["day"])
    days = sorted(block)
    index = {d: i for i, d in enumerate(days)}
    day_year = np.array([int(d[:4]) for d in days])
    day_block = np.array([block[d] for d in days])
    labels = pd.read_csv(src / "catalog.csv.gz").set_index("variant")["label"].to_dict()
    trades = pd.read_csv(src / "trades.csv.gz", usecols=["variant", "symbol", "day", "side", "risk_atr", *EXITS])
    trades = trades[trades["day"].isin(block)].copy()
    trades["i"] = trades["day"].map(index)
    result: dict = {}
    md = ["# What should IWM's strategy be? Results", "",
          f"IWM, {days[0]} to {days[-1]} ({len(days)} dates). R in stop distances; ATR per day is R times each "
          "trade's risk in ATR. No costs.", ""]

    # ── Part 1 ──
    base = pd.read_csv(a.baseline, low_memory=False)
    base = base[base["traded"].astype(bool) & base["day"].isin(block)].copy()
    base["group"] = np.where(base["symbol"] == "IWM", "IWM", "SPY and QQQ")
    ending = np.where(base["ratchet_exit_reason"] == "stop", "stopped at the first stop",
                      np.where(base["ratchet_exit_reason"] == "ratchet_stop", "stopped at the moved stop",
                               np.where(base["ratchet_r"] > 0, "at the close, ahead", "at the close, behind")))
    base["ending"] = ending
    part1 = {}
    md += ["## Part 1: how production's trades end, IWM against SPY and QQQ (no verdict)", "",
           "| Ending | IWM share | IWM average R | SPY and QQQ share | SPY and QQQ average R |",
           "|---|---|---|---|---|"]
    order = ["stopped at the first stop", "stopped at the moved stop", "at the close, ahead", "at the close, behind"]
    for name in order:
        row = {}
        for g, part in base.groupby("group"):
            sel = part[part["ending"] == name]
            row[g] = {"share": len(sel) / len(part), "r": float(sel["ratchet_r"].mean()),
                      "contribution": float(sel["ratchet_r"].sum() / len(part))}
        part1[name] = row
        md.append(f"| {name} | {pct(row['IWM']['share'])} | {f(row['IWM']['r'], 2)} | "
                  f"{pct(row['SPY and QQQ']['share'])} | {f(row['SPY and QQQ']['r'], 2)} |")
    extra = {}
    for g, part in base.groupby("group"):
        extra[g] = {"trades": int(len(part)), "r_per_trade": float(part["ratchet_r"].mean()),
                    "risk_atr": float(part["risk_atr"].mean()),
                    "mfe_median": float(part["ratchet_mfe_r"].median()),
                    "mfe_at_least_1": float((part["hold_mfe_r"] >= 1).mean()),
                    "mfe_at_least_2": float((part["hold_mfe_r"] >= 2).mean()),
                    "hold_r": float(part["hold_r"].mean()),
                    "win_size": float(part.loc[part["ratchet_r"] > 0, "ratchet_r"].mean()),
                    "win_share": float((part["ratchet_r"] > 0).mean()),
                    "loss_size": float(part.loc[part["ratchet_r"] <= 0, "ratchet_r"].mean()),
                    "by_side": {s: {"trades": int(len(q)), "r": float(q["ratchet_r"].mean())}
                                for s, q in part.groupby("side")},
                    "by_entry": {name: {"trades": int(len(q)), "r": float(q["ratchet_r"].mean())}
                                 for name, q in part.groupby(pd.cut(part["entry_min"], [-1, 29, 59, 400],
                                                                    labels=["before 10:00", "10:00 to 10:30",
                                                                            "after 10:30"]), observed=True)}}
    result["part1"] = {"endings": part1, "groups": extra}
    md += ["", "| | Trades | R per trade | Winners: share, average | Losers: average | Best excursion reached 1 R "
           "| reached 2 R | Stop in ATR | CALL R (trades) | PUT R (trades) |", "|---|---|---|---|---|---|---|---|---|---|"]
    for g in ("IWM", "SPY and QQQ"):
        e = extra[g]
        md.append(f"| {g} | {e['trades']} | {f(e['r_per_trade'])} | {pct(e['win_share'])}, {f(e['win_size'], 2)} "
                  f"| {f(e['loss_size'], 2)} | {pct(e['mfe_at_least_1'])} | {pct(e['mfe_at_least_2'])} "
                  f"| {e['risk_atr']:.2f} | {f(e['by_side']['CALL']['r'])} ({e['by_side']['CALL']['trades']}) "
                  f"| {f(e['by_side']['PUT']['r'])} ({e['by_side']['PUT']['trades']}) |")
    md += ["", "| Entry time | IWM R per trade (trades) | SPY and QQQ R per trade (trades) |", "|---|---|---|"]
    for name in ("before 10:00", "10:00 to 10:30", "after 10:30"):
        md.append(f"| {name} | " + " | ".join(
            f"{f(extra[g]['by_entry'][name]['r'])} ({extra[g]['by_entry'][name]['trades']})"
            for g in ("IWM", "SPY and QQQ")) + " |")

    # ── Part 2 ──
    iwm = trades[trades["symbol"] == "IWM"]
    others = trades[trades["symbol"] != "IWM"]
    n_days = len(days)

    def series(frame: pd.DataFrame, column: str, scale: bool) -> np.ndarray:
        values = frame[column].to_numpy() * (frame["risk_atr"].to_numpy() if scale else 1.0)
        return np.bincount(frame["i"].to_numpy(), weights=values, minlength=n_days)

    cells = {}
    for variant, part in iwm.groupby("variant"):
        other = others[others["variant"] == variant]
        counts = np.bincount(part["i"].to_numpy(), minlength=n_days)
        per_block = {b: int(counts[day_block == b].sum()) for b in BLOCKS}
        for column in EXITS:
            cells[(variant, column)] = {
                "r": series(part, column, False), "atr": series(part, column, True), "count": counts,
                "trades": int(len(part)), "per_block": per_block,
                "others_r_per_trade": float(other[column].mean()) if len(other) else math.nan}
    prod = cells[("production", "own_r")]

    def ratio(num: np.ndarray, cnt: np.ndarray) -> dict:
        total = cnt.sum()
        if total == 0:
            return {"estimate": math.nan, "se": math.nan, "z": math.nan}
        r = num.sum() / total
        e = (num - r * cnt) / total
        se = math.sqrt(len(e) / (len(e) - 1) * float((e ** 2).sum()))
        return {"estimate": float(r), "se": se, "z": float(r / se) if se > 0 else math.nan}

    rows = []
    for (variant, column), c in cells.items():
        evaluable = all(c["per_block"][b] >= MIN_BLOCK for b in BLOCKS)
        stat = ratio(c["r"], c["count"])
        by_block = {b: (float(c["r"][day_block == b].sum() / c["count"][day_block == b].sum())
                        if c["count"][day_block == b].sum() else math.nan) for b in BLOCKS}
        diff, diff_atr = mean_se(c["r"] - prod["r"]), mean_se(c["atr"] - prod["atr"])
        holds = bool(evaluable and all(v > 0 for v in by_block.values()) and stat["z"] >= Z_BAR)
        rows.append({"variant": variant, "exit": column, "label": f"{labels.get(variant, variant)}; {EXITS[column]}",
                     "trades": c["trades"], "evaluable": evaluable, "r_per_trade": stat["estimate"], "z": stat["z"],
                     "p": upper_tail(stat["z"]), "r_per_day": float(c["r"].mean()),
                     "atr_per_day": float(c["atr"].mean()), "by_block": by_block, "holds": holds,
                     "vs_production": diff, "vs_production_atr": diff_atr,
                     "beats_production": bool(diff["z"] >= Z_BAR and diff_atr["z"] >= Z_BAR),
                     "others_r_per_trade": c["others_r_per_trade"],
                     "iwm_own": bool(holds and stat["estimate"] > c["others_r_per_trade"])})
    judged = sorted((r for r in rows if r["evaluable"]), key=lambda r: r["p"])
    alive = True
    for i, r in enumerate(judged):
        alive = alive and r["p"] <= ALPHA / (len(judged) - i)
        r["holm"] = bool(alive)
    for r in rows:
        r.setdefault("holm", False)
    result["part2"] = {"cells": len(rows), "evaluable": len(judged), "hold": sum(r["holds"] for r in rows),
                       "holm": sum(r["holm"] and r["holds"] for r in rows),
                       "beat_production": sum(r["beats_production"] for r in judged),
                       "iwm_own": sum(r["iwm_own"] for r in rows), "rows": rows}
    production_row = next(r for r in rows if r["variant"] == "production" and r["exit"] == "own_r")

    def cell_line(r: dict) -> str:
        return (f"| {r['label']} | {r['trades']} | {f(r['r_per_trade'])} ({f(r['z'], 1)}) "
                f"| {' / '.join(f(r['by_block'][b], 2) for b in BLOCKS)} | {f(r['r_per_day'])} | {f(r['atr_per_day'])} "
                f"| {f(r['vs_production']['mean'])} ({f(r['vs_production']['z'], 1)}) "
                f"| {f(r['vs_production_atr']['mean'])} ({f(r['vs_production_atr']['z'], 1)}) "
                f"| {f(r['others_r_per_trade'])} | {'yes' if r['holds'] else 'no'} "
                f"| {'yes' if r['holm'] and r['holds'] else 'no'} |")

    head = ["| Cell (entry and stop; exit) | IWM trades | IWM R per trade (z) | By block P1 to P5 | R per day "
            "| ATR per day | Less production on IWM, R per day (z) | In ATR (z) | Same cell on SPY and QQQ, R per trade "
            "| Holds | Holm |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    md += ["", "## Part 2: every cell on IWM alone", "",
           f"{len(rows)} cells, {len(judged)} with at least {MIN_BLOCK} IWM trades in every block. "
           f"Hold on IWM (positive in all five blocks and z at least 1.96): {result['part2']['hold']}. "
           f"Of those, pass Holm: {result['part2']['holm']}. Beat production on IWM in R and in ATR: "
           f"{result['part2']['beat_production']}. IWM's own (hold, and better on IWM than on SPY and QQQ): "
           f"{result['part2']['iwm_own']}.", "", "Production, then the cells that hold, by z:", ""] + head
    md.append(cell_line(production_row))
    for r in sorted((r for r in rows if r["holds"]), key=lambda r: -r["z"]):
        md.append(cell_line(r))
    md += ["", "The fifteen highest R per day on IWM among evaluable cells, whether or not they hold:", ""] + head
    for r in sorted(judged, key=lambda r: -r["r_per_day"])[:15]:
        md.append(cell_line(r))

    # ── Part 3 ──
    keys = list(cells)
    R = np.array([cells[k]["r"] for k in keys])
    A = np.array([cells[k]["atr"] for k in keys])
    C = np.array([cells[k]["count"] for k in keys])
    test_mask = np.isin(day_year, TEST_YEARS)
    walks = {}
    md += ["", "## Part 3: a strategy for IWM chosen walking forward, 2019 to 2026", ""]
    prod_r, prod_a = prod["r"][test_mask], prod["atr"][test_mask]
    md += [f"Production on IWM over those years: {f(float(prod_r.mean()))} R per day, {f(float(prod_a.mean()))} ATR "
           "per day.", "",
           "| Walk | Trades | R per trade | R per day (z against zero) | ATR per day | Less production on IWM, "
           "R per day (z) | In ATR per day (z) | Years ahead of production | Finds a strategy | Holm |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for name, metric, window in (("W1", "r", None), ("W2", "atr", None), ("W3", "r", 3), ("W4", "atr", 3)):
        walk_r = np.zeros(n_days)
        walk_a = np.zeros(n_days)
        walk_c = np.zeros(n_days)
        chosen = {}
        for y in TEST_YEARS:
            hist = (day_year < y) if window is None else ((day_year < y) & (day_year >= y - window))
            eligible = C[:, hist].sum(axis=1) >= MIN_HISTORY
            score = (R if metric == "r" else A)[:, hist].sum(axis=1)
            score = np.where(eligible, score, -np.inf)
            best = int(np.argmax(score))
            year = day_year == y
            walk_r[year], walk_a[year], walk_c[year] = R[best, year], A[best, year], C[best, year]
            variant, column = keys[best]
            chosen[str(y)] = {"cell": f"{labels.get(variant, variant)}; {EXITS[column]}",
                              "history_score_per_day": float(score[best] / hist.sum()),
                              "year_r_per_day": float(R[best, year].mean()),
                              "production_year_r_per_day": float(prod["r"][year].mean())}
        wr, wa = walk_r[test_mask], walk_a[test_mask]
        own, diff, diff_atr = mean_se(wr), mean_se(wr - prod_r), mean_se(wa - prod_a)
        ahead = sum(chosen[str(y)]["year_r_per_day"] > chosen[str(y)]["production_year_r_per_day"]
                    for y in TEST_YEARS)
        finds = bool(own["z"] >= Z_BAR and diff["z"] >= Z_BAR and diff_atr["mean"] > 0 and ahead >= 5)
        trades_n = int(walk_c[test_mask].sum())
        walks[name] = {"metric": metric, "window": window, "chosen": chosen, "trades": trades_n,
                       "r_per_trade": float(wr.sum() / trades_n) if trades_n else math.nan, "own": own,
                       "atr_per_day": float(wa.mean()), "vs_production": diff, "vs_production_atr": diff_atr,
                       "years_ahead": int(ahead), "finds": finds, "p": upper_tail(diff["z"])}
    order = sorted(walks, key=lambda k: walks[k]["p"])
    alive = True
    for i, k in enumerate(order):
        alive = alive and walks[k]["p"] <= ALPHA / (len(order) - i)
        walks[k]["holm"] = bool(alive and walks[k]["finds"])
    names = {"W1": "W1 highest R per day, all earlier years", "W2": "W2 highest ATR per day, all earlier years",
             "W3": "W3 highest R per day, three years back", "W4": "W4 highest ATR per day, three years back"}
    for k, w in walks.items():
        md.append(f"| {names[k]} | {w['trades']} | {f(w['r_per_trade'])} | {f(w['own']['mean'])} ({f(w['own']['z'], 2)}) "
                  f"| {f(w['atr_per_day'])} | {f(w['vs_production']['mean'])} ({f(w['vs_production']['z'], 2)}) "
                  f"| {f(w['vs_production_atr']['mean'])} ({f(w['vs_production_atr']['z'], 2)}) "
                  f"| {w['years_ahead']} of {len(TEST_YEARS)} | {'yes' if w['finds'] else 'no'} "
                  f"| {'yes' if w['holm'] else 'no'} |")
    for k, w in walks.items():
        md += ["", f"{names[k]}: what it chose.", "", "| Year | Cell chosen from the past | Its R per day that year "
               "| Production on IWM that year |", "|---|---|---|---|"]
        for y in TEST_YEARS:
            c = w["chosen"][str(y)]
            md.append(f"| {y} | {c['cell']} | {f(c['year_r_per_day'])} | {f(c['production_year_r_per_day'])} |")
    hindsight = max(judged, key=lambda r: cells[(r["variant"], r["exit"])]["r"][test_mask].sum())
    hr = cells[(hindsight["variant"], hindsight["exit"])]["r"][test_mask]
    result["part3"] = {"walks": walks, "production": {"r_per_day": float(prod_r.mean()), "atr_per_day": float(prod_a.mean())},
                       "hindsight": {"cell": hindsight["label"], "r_per_day": float(hr.mean())}}
    md += ["", f"For contrast, no verdict: the best cell in hindsight over 2019 to 2026 is \"{hindsight['label']}\" at "
           f"{f(float(hr.mean()))} R per day."]

    # ── Part 4 ──
    md += ["", "## Part 4: the Strat 5 minute 2-2 reversal at any brief level, on IWM", ""] + head
    part4 = [r for r in rows if r["variant"] == NAMED]
    for r in part4:
        md.append(cell_line(r))
    result["part4"] = part4

    def clean(v):
        if isinstance(v, dict):
            return {str(k): clean(x) for k, x in v.items()}
        if isinstance(v, (list, tuple)):
            return [clean(x) for x in v]
        if isinstance(v, (np.floating, float)):
            return None if not math.isfinite(float(v)) else float(v)
        if isinstance(v, np.integer):
            return int(v)
        if isinstance(v, np.bool_):
            return bool(v)
        return v
    (out / "results.json").write_text(json.dumps(clean(result), indent=1))
    (out / "results.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
