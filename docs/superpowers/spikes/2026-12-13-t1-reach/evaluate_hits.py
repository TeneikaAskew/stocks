"""Evaluator for the T1 reach study: prereg.md's Rule H and Rule T, from ``ledgers/`` alone.

    python3 docs/superpowers/spikes/2026-12-13-t1-reach/evaluate_hits.py \
        --ledgers docs/superpowers/spikes/2026-12-13-t1-reach/ledgers \
        --out docs/superpowers/spikes/2026-12-13-t1-reach/results
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "2026-12-13-next-round"))
from evaluate3 import ALL, FIT, TEST, Dates, blocks_of, upper_tail  # noqa: E402

Z_BAR = 1.96
ALPHA = 0.05
MIN_BLOCK = 100
PLANS = ("h1", "h2", "h2b", "h12")
PLAN_LABEL = {"h1": "H1 out at T1", "h2": "H2 out at T2", "h2b": "H2b out at T2, stop to the fill at T1",
              "h12": "H12 half at T1, half by H2b"}


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--ledgers", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    src, out = Path(a.ledgers), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for line in (src / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split()
        if hashlib.sha256((src / name).read_bytes()).hexdigest() != digest:
            raise RuntimeError(f"{name} does not match SHA256SUMS")

    block = blocks_of(pd.read_csv(src / "baseline-days.csv.gz")["day"])
    dates = Dates(block)
    n_test = int(dates.within(TEST).sum())
    trades = pd.read_csv(src / "trades.csv.gz")
    trades = trades[trades["day"].isin(block)].copy()
    trades["block"] = trades["day"].map(block)
    for column in ("reach", "banked", "reach_6dp"):
        trades[column] = trades[column].astype(str).isin(["True", "1", "1.0"])
    sign = np.where(trades["side"] == "CALL", 1, -1)
    trades["reward_r"] = sign * (trades["t1"] - trades["fill"]) / (sign * (trades["fill"] - trades["stop"]))
    trades["t1_atr"] = sign * (trades["t1"] - trades["fill"]) / trades["atr"]
    catalog = pd.read_csv(src / "catalog.csv.gz").set_index("variant")

    def ratio(days: pd.Series, values, blocks=TEST) -> dict:
        """Mean per trade of *values* over *blocks*, with its standard error by date."""
        x, c = dates.sums(days, values), dates.counts(days)
        m = dates.within(blocks)
        total = c[m].sum()
        if total == 0:
            return {"estimate": math.nan, "se": math.nan, "z": math.nan, "influence": np.zeros(int(m.sum()))}
        r = x[m].sum() / total
        e = (x[m] - r * c[m]) / total
        n = len(e)
        se = math.sqrt(n / (n - 1) * float((e ** 2).sum()))
        return {"estimate": float(r), "se": se, "z": float(r / se) if se > 0 else math.nan, "influence": e}

    def measure(frame: pd.DataFrame, production: dict | None) -> dict:
        res: dict = {"blocks": {}}
        for b in ALL:
            part = frame[frame["block"] == b]
            n_dates = int(dates.mask[b].sum())
            entry = {"trades": int(len(part)), "reach": float(part["reach"].mean()) if len(part) else math.nan,
                     "banked": float(part["banked"].mean()) if len(part) else math.nan,
                     "own_r_per_trade": float(part["own_r"].mean()) if len(part) else math.nan,
                     "own_r_per_day": float(part["own_r"].sum() / n_dates)}
            entry["own_atr_per_day"] = float((part["own_r"] * part["risk_atr"]).sum() / n_dates)
            for plan in PLANS:
                entry[f"{plan}_per_trade"] = float(part[plan].mean()) if len(part) else math.nan
                entry[f"{plan}_per_day"] = float(part[plan].sum() / n_dates)
                entry[f"{plan}_atr_per_day"] = float((part[plan] * part["risk_atr"]).sum() / n_dates)
            res["blocks"][b] = entry
        test = frame[frame["block"].isin(TEST)]
        has_t1 = test[test["rungs"] > 0]
        reach = ratio(frame["day"], frame["reach"].astype(float))
        res.update(
            trades_test=int(len(test)), trades_per_day=float(len(test) / n_test),
            evaluable=all(res["blocks"][b]["trades"] >= MIN_BLOCK for b in TEST),
            reach=reach["estimate"], reach_se=reach["se"], banked=float(test["banked"].mean()) if len(test) else math.nan,
            reward_r_median=float(has_t1["reward_r"].median()) if len(has_t1) else math.nan,
            t1_atr_median=float(has_t1["t1_atr"].median()) if len(has_t1) else math.nan,
            risk_atr_mean=float(test["risk_atr"].mean()) if len(test) else math.nan,
            no_target=float((test["rungs"] == 0).mean()) if len(test) else math.nan,
            own_r_per_trade=float(test["own_r"].mean()) if len(test) else math.nan,
            own_r_per_day=float(test["own_r"].sum() / n_test),
            own_atr_per_day=float((test["own_r"] * test["risk_atr"]).sum() / n_test),
            list_reach_differs=int((test["list_reach"].notna()
                                    & (test["list_reach"].astype(float) != test["reach"].astype(float))).sum()),
            reach_6dp=float(test["reach_6dp"].mean()) if len(test) else math.nan, plans={})
        res["_reach_influence"] = reach["influence"]
        for plan in PLANS:
            stat = ratio(frame["day"], frame[plan])
            per_block = [res["blocks"][b][f"{plan}_per_trade"] for b in TEST]
            res["plans"][plan] = {
                "r_per_trade": stat["estimate"], "se": stat["se"], "z": stat["z"], "p": upper_tail(stat["z"]),
                "r_per_day": float(test[plan].sum() / n_test),
                "atr_per_day": float((test[plan] * test["risk_atr"]).sum() / n_test),
                "by_block": {b: res["blocks"][b][f"{plan}_per_trade"] for b in TEST},
                "by_block_all": {b: res["blocks"][b][f"{plan}_per_trade"] for b in ALL},
                "positive_all_five": bool(all(math.isfinite(res["blocks"][b][f"{plan}_per_trade"])
                                              and res["blocks"][b][f"{plan}_per_trade"] > 0 for b in ALL)),
                "positive_every_block": bool(all(math.isfinite(v) and v > 0 for v in per_block)),
                "win_rate": float((test[plan] > 0).mean()) if len(test) else math.nan}
        if production is not None:
            diff = res["reach"] - production["reach"]
            e = res["_reach_influence"] - production["_reach_influence"]
            se = math.sqrt(len(e) / (len(e) - 1) * float((e ** 2).sum()))
            above = all(res["blocks"][b]["trades"] > 0 and res["blocks"][b]["reach"] > production["blocks"][b]["reach"]
                        for b in TEST)
            res["reach_diff"] = {"estimate": float(diff), "se": se, "z": float(diff / se) if se > 0 else math.nan}
            res["reach_above_every_block"] = bool(above)
            res["rule_h"] = bool(res["evaluable"] and above and res["reach_diff"]["z"] >= Z_BAR)
            for plan in PLANS:
                res["plans"][plan]["above_production_ratchet_per_day_every_block"] = bool(all(
                    res["blocks"][b][f"{plan}_per_day"] > production["blocks"][b]["own_r_per_day"] for b in TEST))
        return res

    lists = {variant: frame for variant, frame in trades.groupby("variant")}
    production = measure(lists["production"], None)
    production.update(reach_diff={"estimate": 0.0, "se": 0.0, "z": math.nan}, reach_above_every_block=False,
                      rule_h=False)
    for plan in PLANS:
        production["plans"][plan]["above_production_ratchet_per_day_every_block"] = False
    rows = [{"variant": "production", "group": "Production", "source": "baseline ledger",
             "label": catalog.loc["production", "label"], **production}]
    for variant, frame in lists.items():
        if variant == "production":
            continue
        rows.append({"variant": variant, "group": catalog.loc[variant, "group"],
                     "source": catalog.loc[variant, "source"], "label": catalog.loc[variant, "label"],
                     **measure(frame, production)})

    # Subsets of production's trades.
    base = lists["production"].merge(pd.read_csv(src / "features.csv.gz"), on=["symbol", "day", "side"],
                                     how="left", validate="1:1")
    base_sign = np.where(base["side"] == "CALL", 1, -1)
    fit = base["block"].isin(FIT)
    label_ok = base["label_available"].astype(str).isin(["True", "1", "1.0"]) & base["label_1d"].astype(str).isin(
        ["1", "2U", "2D", "3"])
    agrees = ((base["side"] == "CALL") & (base["label_1d"] == "2U")) | (
        (base["side"] == "PUT") & (base["label_1d"] == "2D"))
    classes = base["label_1d"].astype(str)
    classes = classes.where(~classes.isin(["2U", "2D"]), classes + np.where(agrees, " with", " against"))
    subsets = {"SPY and QQQ": base["symbol"] != "IWM", "IWM": base["symbol"] == "IWM",
               "With the gap": base["gap_atr"].notna() & (np.sign(base["gap_atr"]) == base_sign),
               "Against the gap": base["gap_atr"].notna() & (np.sign(base["gap_atr"]) == -base_sign),
               "CALL": base["side"] == "CALL", "PUT": base["side"] == "PUT"}
    for name in ("1", "3", "2U with", "2U against", "2D with", "2D against"):
        subsets[f"Prior day's bar {name}"] = label_ok & (classes == name)
    for column, label, names in (("risk_atr", "Stop width", ("narrow", "middle", "wide")),
                                 ("rvol5", "First five minutes' volume", ("low", "middle", "high"))):
        lo, hi = np.nanquantile(base.loc[fit, column].to_numpy(dtype=float), [1 / 3, 2 / 3])
        subsets[f"{label}: {names[0]} third (under {lo:.2f})"] = base[column] < lo
        subsets[f"{label}: {names[1]} third"] = (base[column] >= lo) & (base[column] < hi)
        subsets[f"{label}: {names[2]} third (from {hi:.2f})"] = base[column] >= hi
    for column, label in (("trigger_to_t1_atr", "T1 from the trigger"), ("t1_atr", "T1 from the fill")):
        subsets[f"{label}: under 0.30 ATR"] = base[column] < 0.30
        subsets[f"{label}: 0.30 to 0.60 ATR"] = (base[column] >= 0.30) & (base[column] < 0.60)
        subsets[f"{label}: over 0.60 ATR"] = base[column] >= 0.60
    for name, keep in subsets.items():
        rows.append({"variant": f"subset: {name}", "group": "Subset of production's trades",
                     "source": "production's own trades", "label": f"Production's trades, {name}",
                     **measure(base[keep.fillna(False).astype(bool)], production)})

    # Holm over every evaluable variant-and-plan row.
    judged = [(row, plan) for row in rows if row["evaluable"] for plan in PLANS]
    order = sorted(judged, key=lambda rp: rp[0]["plans"][rp[1]]["p"])
    alive = True
    for i, (row, plan) in enumerate(order):
        stat = row["plans"][plan]
        alive = alive and stat["p"] <= ALPHA / (len(order) - i)
        stat["holm"] = bool(alive)
    for row in rows:
        for plan in PLANS:
            stat = row["plans"][plan]
            stat.setdefault("holm", False)
            stat["rule_t"] = bool(row["evaluable"] and stat["positive_every_block"]
                                  and math.isfinite(stat["z"]) and stat["z"] >= Z_BAR)

    # The first round's filters (stored statistics, no trade list) and the cluster.
    stored = []
    for v in json.loads((src / "first-round-filters.json").read_text()):
        n = {b: v["blocks"][b]["trades"] for b in ALL}
        total = sum(n[b] for b in TEST)

        def pooled(key: str) -> float:
            return (sum(v["blocks"][b][key] * n[b] for b in TEST if n[b]) / total) if total else math.nan

        stored.append({"variant": f"first round {v['variant']}", "label": v["label"],
                       "trades": n, "trades_per_day": total / n_test, "reach": pooled("t1_reach"),
                       "reach_by_block": {b: v["blocks"][b]["t1_reach"] for b in ALL},
                       "own_r_per_trade": pooled("r_per_trade"),
                       "own_r_per_day": sum(v["blocks"][b]["r_per_day"] for b in TEST) / len(TEST),
                       "h1_per_trade": pooled("t1_or_loss_r_per_trade"),
                       "h1_by_block": {b: v["blocks"][b]["t1_or_loss_r_per_trade"] for b in TEST},
                       "reach_above_every_block": all(
                           n[b] > 0 and v["blocks"][b]["t1_reach"] > production["blocks"][b]["reach"] for b in TEST)})
    clusters = pd.read_csv(src / "clusters.csv.gz")
    clusters = clusters[clusters["day"].isin(block)].copy()
    clusters["block"] = clusters["day"].map(block)
    cluster_rows = []
    for (fill, kind), part in clusters.groupby(["fill", "kind"]):
        stat = ratio(part["day"], part["r"])
        test = part[part["block"].isin(TEST)]
        cluster_rows.append({
            "variant": f"{kind}, {fill} fill", "trades": {b: int((part["block"] == b).sum()) for b in ALL},
            "trades_per_day": len(test) / n_test, "reach": float((test["outcome"] == "target").mean()),
            "reach_by_block": {b: float((part.loc[part["block"] == b, "outcome"] == "target").mean()) for b in ALL},
            "r_per_trade": stat["estimate"], "z": stat["z"], "r_per_day": float(test["r"].sum() / n_test),
            "by_block": {b: float(part.loc[part["block"] == b, "r"].mean()) for b in TEST}})

    def clean(value):
        if isinstance(value, dict):
            return {str(k): clean(v) for k, v in value.items() if not str(k).startswith("_")}
        if isinstance(value, (list, tuple)):
            return [clean(v) for v in value]
        if isinstance(value, (np.floating, float)):
            return None if not math.isfinite(float(value)) else float(value)
        if isinstance(value, np.integer):
            return int(value)
        if isinstance(value, np.bool_):
            return bool(value)
        return value

    result = {"test_dates": n_test, "holm_rows": len(order), "rows": rows, "first_round_filters": stored,
              "clusters": cluster_rows}
    (out / "results.json").write_text(json.dumps(clean(result), indent=1))

    def pct(v) -> str:
        return "n/a" if v is None or not math.isfinite(v) else f"{100 * v:.0f}%"

    def f(v, digits=3) -> str:
        return "n/a" if v is None or not math.isfinite(v) else f"{v:+.{digits}f}"

    ranked = sorted(rows, key=lambda r: -(r["reach"] if math.isfinite(r["reach"]) else -1))
    prod = rows[0]
    md = ["# T1 reach: results", "",
          f"Test blocks P3 to P5, {n_test} dates. Production: {pct(prod['reach'])} reach "
          f"({' / '.join(pct(prod['blocks'][b]['reach']) for b in ALL)} in P1 to P5), "
          f"{prod['trades_per_day']:.2f} trades a day, {f(prod['own_r_per_trade'])} R per trade and "
          f"{f(prod['own_r_per_day'])} R per day under the ratchet.", "",
          "## 1. Every variant with a trade list, ranked by T1 reach on the test blocks", "",
          "Reach and banked are of all trades. Reward at T1 is the median distance to T1 in stop distances. "
          "R per trade and R per day are under the variant's own exit (the ratchet). Rule H: at least 100 "
          "trades a block, reach above production's in every test block, pooled difference at least 1.96 SE.", "",
          "| # | Variant | Source | Trades a day | Reach | Reach P1 / P2 / P3 / P4 / P5 | Banked | Reward at T1 "
          "| Risk in ATR | R per trade | R per day | Reach less production (z) | Rule H |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for i, r in enumerate(ranked, start=1):
        rule = "baseline" if r["variant"] == "production" else (
            "not evaluable" if not r["evaluable"] else ("yes" if r["rule_h"] else "no"))
        diff = "" if r["variant"] == "production" else (f"{100 * r['reach_diff']['estimate']:+.0f} pts "
                                                        f"({f(r['reach_diff']['z'], 1)})")
        md.append(f"| {i} | {r['label']} | {r['source']} | {r['trades_per_day']:.2f} | {pct(r['reach'])} "
                  f"| {' / '.join(pct(r['blocks'][b]['reach']) for b in ALL)} | {pct(r['banked'])} "
                  f"| {r['reward_r_median']:.2f} R | {r['risk_atr_mean']:.2f} | {f(r['own_r_per_trade'])} "
                  f"| {f(r['own_r_per_day'])} | {diff} | {rule} |")

    md += ["", "### The first round's filters (stored statistics, no trade list)", "",
           "| Variant | Trades P3 / P4 / P5 | Reach | Reach P1 / P2 / P3 / P4 / P5 | R per trade | R per day "
           "| H1 R per trade (P3 / P4 / P5) | Above production in every test block |", "|---|---|---|---|---|---|---|---|"]
    for s in sorted(stored, key=lambda s: -(s["reach"] if math.isfinite(s["reach"]) else -1)):
        md.append(f"| {s['variant']} {s['label']} | {' / '.join(str(s['trades'][b]) for b in TEST)} "
                  f"| {pct(s['reach'])} | {' / '.join(pct(s['reach_by_block'][b]) for b in ALL)} "
                  f"| {f(s['own_r_per_trade'])} | {f(s['own_r_per_day'])} | {f(s['h1_per_trade'])} "
                  f"({' / '.join(f(s['h1_by_block'][b]) for b in TEST)}) "
                  f"| {'yes' if s['reach_above_every_block'] else 'no'} |")
    md += ["", "### Level clusters, morning entries (their own target and stop; the plan is out at the target)", "",
           "| Variant | Trades P3 / P4 / P5 | Target reached | By block P1 to P5 | R per trade (z) | By block "
           "| R per day |", "|---|---|---|---|---|---|---|"]
    for c in cluster_rows:
        md.append(f"| {c['variant']} | {' / '.join(str(c['trades'][b]) for b in TEST)} | {pct(c['reach'])} "
                  f"| {' / '.join(pct(c['reach_by_block'][b]) for b in ALL)} | {f(c['r_per_trade'])} "
                  f"({f(c['z'], 2)}) | {' / '.join(f(c['by_block'][b]) for b in TEST)} | {f(c['r_per_day'])} |")

    higher = [r for r in ranked if r["variant"] != "production" and r["evaluable"] and r["reach_above_every_block"]]
    md += ["", "## 2. The variants that reach more often than production in every test block, managed for the hit",
           "", f"{len(higher)} variants. Each plan cell: R per trade in P3 / P4 / P5, then pooled (z), then R per "
           "day and, in brackets, the same in ATR per day. A cell ends in **T** when Rule T holds (positive in every test block and pooled at least 1.96 SE "
           f"above zero), **T+H** when it also passes Holm over {len(order)} rows, and **>P** when its R per day "
           "is above production's ratchet in every test block.", "",
           "| Variant | Reach | Trades a day | Ratchet R per trade / per day [ATR per day] | " + " | ".join(
               PLAN_LABEL[plan] for plan in PLANS) + " |", "|---|---|---|---|---|---|---|---|"]

    def cell(stat: dict) -> str:
        marks = []
        if stat["rule_t"]:
            marks.append("**T+H**" if stat["holm"] else "**T**")
        if stat.get("above_production_ratchet_per_day_every_block"):
            marks.append("**>P**")
        return (f"{' / '.join(f(stat['by_block'][b]) for b in TEST)}; {f(stat['r_per_trade'])} "
                f"({f(stat['z'], 1)}); {f(stat['r_per_day'])} [{f(stat['atr_per_day'])}] {' '.join(marks)}").strip()

    for r in [prod] + higher:
        md.append(f"| {r['label']} | {pct(r['reach'])} | {r['trades_per_day']:.2f} | {f(r['own_r_per_trade'])} / "
                  f"{f(r['own_r_per_day'])} [{f(r['own_atr_per_day'])}] | " + " | ".join(cell(r["plans"][plan]) for plan in PLANS) + " |")

    md += ["", "## 3. Every variant under the plans (all rows, for reference)", "",
           "| Variant | Reach | H1 R per trade (z) / per day | H2 | H2b | H12 | Any plan passes Rule T |",
           "|---|---|---|---|---|---|---|"]
    for r in ranked:
        cells = [f"{f(r['plans'][plan]['r_per_trade'])} ({f(r['plans'][plan]['z'], 1)}) / "
                 f"{f(r['plans'][plan]['r_per_day'])}" for plan in PLANS]
        passed = [plan.upper() for plan in PLANS if r["plans"][plan]["rule_t"]]
        md.append(f"| {r['label']} | {pct(r['reach'])} | " + " | ".join(cells)
                  + f" | {', '.join(passed) if passed else ('not evaluable' if not r['evaluable'] else 'no')} |")
    (out / "results.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
