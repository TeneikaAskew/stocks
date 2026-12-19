"""Ticker choice walked forward on history (prereg.md). Reads only the committed third-round ledger.

    python3 docs/superpowers/spikes/2026-12-19-ticker-walk-forward/walk_forward.py \
        --ledger docs/superpowers/spikes/2026-12-13-next-round/data/step1-trades.csv.gz \
        --out docs/superpowers/spikes/2026-12-19-ticker-walk-forward/results
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

Z_BAR = 1.96
ALPHA = 0.05
TICKERS = ("IWM", "QQQ", "SPY")
FOUND_ON_FROM = "2020-12-21"      # the first date of P3: "drop IWM" was read on P3 to P5
TEST_YEARS = list(range(2018, 2027))


def welch(a: pd.Series, b: pd.Series) -> dict:
    if len(a) < 2 or len(b) < 2:
        return {"estimate": math.nan, "se": math.nan, "z": math.nan, "kept": int(len(a)), "dropped": int(len(b)),
                "kept_mean": float(a.mean()) if len(a) else math.nan,
                "dropped_mean": float(b.mean()) if len(b) else math.nan}
    diff = float(a.mean() - b.mean())
    se = math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    return {"estimate": diff, "se": se, "z": diff / se, "kept": int(len(a)), "dropped": int(len(b)),
            "kept_mean": float(a.mean()), "dropped_mean": float(b.mean())}


def upper_tail(z: float) -> float:
    return 0.5 * math.erfc(z / math.sqrt(2.0)) if math.isfinite(z) else 1.0


def decide(history: pd.DataFrame, rule: str) -> set:
    """The tickers NOT traded in the coming year, from *history* alone."""
    means = history.groupby("symbol")["r"].mean().reindex(TICKERS)
    if means.isna().any():
        return set()
    if rule == "D1":
        return {str(means.idxmin())}
    if rule == "D2":
        return {t for t in TICKERS if means[t] <= 0}
    if rule == "D3":
        out = set()
        for t in TICKERS:
            stat = welch(history.loc[history["symbol"] != t, "r"], history.loc[history["symbol"] == t, "r"])
            if math.isfinite(stat["z"]) and stat["z"] >= Z_BAR:
                out.add(t)
        return out
    raise ValueError(rule)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--ledger", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    t = pd.read_csv(a.ledger)
    t["r"] = t["ratchet_structural"]
    t["atr_r"] = t["r"] * t["risk_structural"]
    t["year"] = t["day"].str[:4].astype(int)
    result: dict = {"trades": int(len(t)), "first": t["day"].min(), "last": t["day"].max()}

    # Question 1.
    early = t[t["day"] < FOUND_ON_FROM]
    late = t[t["day"] >= FOUND_ON_FROM]
    q1 = welch(early.loc[early["symbol"] != "IWM", "r"], early.loc[early["symbol"] == "IWM", "r"])
    q1["reading"] = ("holds" if q1["z"] >= Z_BAR else "fails" if q1["estimate"] <= 0 else "not shown either way")
    q1["by_ticker"] = {s: {"trades": int((early["symbol"] == s).sum()),
                           "r_per_trade": float(early.loc[early["symbol"] == s, "r"].mean())} for s in TICKERS}
    result["q1_2017_to_2020"] = q1
    result["found_on_2021_to_2026"] = welch(late.loc[late["symbol"] != "IWM", "r"], late.loc[late["symbol"] == "IWM", "r"])
    result["by_year"] = {str(y): {s: {"trades": int(len(part)), "r_per_trade": float(part["r"].mean()) if len(part) else math.nan}
                                  for s in TICKERS for part in [t[(t["year"] == y) & (t["symbol"] == s)]]}
                         for y in sorted(t["year"].unique())}

    # Question 2.
    test = t[t["year"].isin(TEST_YEARS)]
    dates = sorted(test["day"].unique())

    def per_date(frame: pd.DataFrame, column: str) -> np.ndarray:
        return frame.groupby("day")[column].sum().reindex(dates, fill_value=0.0).to_numpy()

    def evaluate(dropped_by_year: dict) -> dict:
        drop = pd.Series([row.symbol in dropped_by_year[row.year] for row in test.itertuples()], index=test.index)
        kept, dropped = test[~drop], test[drop]
        stat = welch(kept["r"], dropped["r"])
        better = worse = 0
        years = {}
        for y in TEST_YEARS:
            k, d = kept[kept["year"] == y], dropped[dropped["year"] == y]
            years[str(y)] = {"dropped": sorted(dropped_by_year[y]), "kept_trades": int(len(k)),
                             "dropped_trades": int(len(d)),
                             "kept_mean": float(k["r"].mean()) if len(k) else math.nan,
                             "dropped_mean": float(d["r"].mean()) if len(d) else math.nan}
            if len(k) and len(d):
                better += k["r"].mean() > d["r"].mean()
                worse += k["r"].mean() <= d["r"].mean()
        day = -per_date(dropped, "r")
        day_atr = -per_date(dropped, "atr_r")
        n = len(dates)
        stat.update(years_better=int(better), years_worse=int(worse), years=years,
                    per_day=float(day.mean()), per_day_se=float(day.std(ddof=1) / math.sqrt(n)),
                    atr_per_day=float(day_atr.mean()), atr_per_day_se=float(day_atr.std(ddof=1) / math.sqrt(n)),
                    p=upper_tail(stat["z"]),
                    helps=bool(math.isfinite(stat["z"]) and stat["z"] >= Z_BAR and better >= 5))
        return stat

    rules = {}
    for rule, label in (("D1", "Drop the worst"), ("D2", "Keep the positive"), ("D3", "Drop on evidence")):
        for window, window_label in (("expanding", "every earlier year"), ("trailing", "the two years before")):
            choice = {}
            for y in TEST_YEARS:
                history = t[t["year"] < y] if window == "expanding" else t[(t["year"] < y) & (t["year"] >= y - 2)]
                choice[y] = decide(history, rule)
            rules[f"{rule} {label}, {window_label}"] = evaluate(choice)
    order = sorted(rules, key=lambda k: rules[k]["p"])
    alive = True
    for i, name in enumerate(order):
        alive = alive and rules[name]["p"] <= ALPHA / (len(order) - i)
        rules[name]["holm"] = bool(alive and rules[name]["helps"])
    result["rules"] = rules
    result["fixed"] = {f"Always drop {s}": evaluate({y: {s} for y in TEST_YEARS}) for s in TICKERS}
    all_three = per_date(test, "r")
    result["all_three"] = {"trades": int(len(test)), "dates": len(dates), "r_per_trade": float(test["r"].mean()),
                           "r_per_day": float(all_three.mean()),
                           "atr_per_day": float(per_date(test, "atr_r").mean())}
    (out / "results.json").write_text(json.dumps(result, indent=1))

    def f(v, d=3):
        return "n/a" if v is None or not math.isfinite(v) else f"{v:+.{d}f}"

    md = ["# Ticker choice walked forward on history: results", "",
          f"{result['trades']} production trades, {result['first']} to {result['last']}. R per trade under "
          "production's exit. No costs.", "",
          "## Question 1: drop IWM on the years it was not found on (2017-01-04 to 2020-12-18)", "",
          "| Ticker | Trades | R per trade |", "|---|---|---|"]
    md += [f"| {s} | {q1['by_ticker'][s]['trades']} | {f(q1['by_ticker'][s]['r_per_trade'])} |" for s in TICKERS]
    md += ["", f"SPY and QQQ {f(q1['kept_mean'])} ({q1['kept']} trades) less IWM {f(q1['dropped_mean'])} "
           f"({q1['dropped']} trades) = {f(q1['estimate'])}, standard error {q1['se']:.3f}, z {f(q1['z'], 2)}. "
           f"Reading: **{q1['reading']}**.", "",
           "R per trade by ticker and year (trades), no verdict:", "",
           "| Year | " + " | ".join(TICKERS) + " | Lowest |", "|---|---|---|---|---|"]
    for y, row in result["by_year"].items():
        low = min(TICKERS, key=lambda s: row[s]["r_per_trade"] if math.isfinite(row[s]["r_per_trade"]) else 9)
        md.append(f"| {y} | " + " | ".join(f"{f(row[s]['r_per_trade'])} ({row[s]['trades']})" for s in TICKERS)
                  + f" | {low} |")
    base = result["all_three"]
    md += ["", "## Question 2: rules that pick tickers from the past, 2018 to 2026", "",
           f"Trading all three: {base['trades']} trades, {f(base['r_per_trade'])} R per trade, "
           f"{f(base['r_per_day'])} R per day, {f(base['atr_per_day'])} ATR per day.", "",
           "| Rule | Dropped each year 2018 to 2026 | Kept / dropped trades | Kept R per trade | Dropped R per trade "
           "| Difference (z) | Years kept did better | Change in R per day (SE) | Change in ATR per day | Helps "
           "| Holm |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for group, mark in ((rules, True), (result["fixed"], False)):
        for name, s in group.items():
            dropped = " ".join("+".join(s["years"][str(y)]["dropped"]) or "none" for y in TEST_YEARS)
            md.append(f"| {name} | {dropped} | {s['kept']} / {s['dropped']} | {f(s['kept_mean'])} "
                      f"| {f(s['dropped_mean'])} | {f(s['estimate'])} ({f(s['z'], 2)}) "
                      f"| {s['years_better']} of {s['years_better'] + s['years_worse']} "
                      f"| {f(s['per_day'])} ({s['per_day_se']:.3f}) | {f(s['atr_per_day'])} "
                      f"| {('yes' if s['helps'] else 'no') if mark else 'no verdict'} "
                      f"| {('yes' if s.get('holm') else 'no') if mark else ''} |")
    (out / "results.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
