"""Experiment program, round five (prereg.md): each ticker and side on its own, and a plan that changes with the day.

    (cd docs/superpowers/spikes/2026-12-21-experiment-program && python3 round5.py)
"""
from __future__ import annotations

import math
import os
from pathlib import Path

import numpy as np
import pandas as pd

import round3
import score as s1
from score import (FEATURES, LATE, YEARS, load, logit, mean_se, num, pct, per_date_mean, per_date_sum, prepare, table,
                   upper, walk_pick, z_of)

HERE = Path(__file__).resolve().parent
OUT: list[str] = []
KEY = ["symbol", "day", "side"]
FOLLOW = Path(os.environ.get("FOLLOW_LEDGERS", HERE.parent / "2026-12-21-follow-through" / "ledgers"))


def skip_rules(t: pd.DataFrame) -> dict:
    rules = {}
    for x in (0.05, 0.10, 0.15, 0.25):
        rules[f"fill over {x:.2f} ATR past trigger"] = t["ext_atr"] > x
    for minute, label in ((30, "10:00"), (60, "10:30"), (90, "11:00")):
        rules[f"entry after {label}"] = t["entry_minute"] > minute
    for x in (0.15, 0.25):
        rules[f"stop nearer than {x:.2f} ATR"] = t["risk_atr"] < x
    for x in (0.60, 0.80):
        rules[f"stop further than {x:.2f} ATR"] = t["risk_atr"] > x
    rules["T1 nearer than 0.5 stops"] = t["t1_r"] < 0.5
    for x in (2, 3):
        rules[f"T1 further than {x} stops"] = t["t1_r"] > x
    return rules


def walk_skip(t: pd.DataFrame, dates_by_year: dict) -> tuple:
    rules = skip_rules(t)
    diffs, late, picks = [], [], []
    for year in YEARS:
        tr, te = t["year"] < year, t["year"] == year
        best, total = None, t.loc[tr, "r"].sum()
        for label, mask in rules.items():
            if t.loc[tr & ~mask, "r"].sum() > total:
                best, total = label, t.loc[tr & ~mask, "r"].sum()
        test = t[te]
        mask = rules[best][te] if best else pd.Series(False, index=test.index)
        d = per_date_sum(-test.loc[mask, "r"], test.loc[mask, "day"], dates_by_year[year])
        diffs.append(d)
        picks.append(best or "none")
        if year in LATE:
            late.append(d)
    m, se = mean_se(np.concatenate(diffs))
    return m, se, float(np.concatenate(late).mean()), picks, sum(1 for d in diffs if d.mean() > 0)


def t1(trades: pd.DataFrame, days: pd.DataFrame) -> list[dict]:
    stops = {"atr_move": "structural"}
    stops.update({c: c.replace("atr_k", "0.").replace("atr_", "") for c in trades.columns if c.startswith("atr_") and c != "atr_move"})
    early = {"r": "ratchet"}
    early.update({c: c[3:] for c in trades.columns if c.startswith("r_e")})
    tests, body = [], []
    for symbol in ("IWM", "QQQ", "SPY"):
        d = days[days["symbol"] == symbol]
        dates_by_year = {y: sorted(d[d["year"] == y]["day"].unique()) for y in range(2017, 2027)}
        for side in ("both", "up", "down"):
            t = trades[(trades["symbol"] == symbol) & ((trades["side"] == side) | (side == "both"))]
            for family, got, unit in (("stop", walk_pick(t, stops, "atr_move", dates_by_year), "ATR per day"),
                                      ("leave early", walk_pick(t, early, "r", dates_by_year), "R per day"),
                                      ("skip", walk_skip(t, dates_by_year), "R per day")):
                m, se, lt, picks, ahead = got
                z = z_of(m, se)
                last = picks[-1][1] if isinstance(picks[-1], tuple) else picks[-1]
                tests.append({"scope": f"{symbol} {side}", "family": family, "z": z, "p": upper(z),
                              "holds": bool(math.isfinite(z) and z >= 1.96 and lt > 0)})
                body.append([symbol, side, len(t), family, unit, f"{num(m, 4)} (z {num(z, 1)})", num(lt, 4), f"{ahead} of 8", str(last)])
    order = sorted(range(len(tests)), key=lambda i: tests[i]["p"])
    alive = True
    for rank, i in enumerate(order):
        alive = alive and tests[i]["p"] <= 0.05 / (len(tests) - rank)
        tests[i]["holm"] = alive
    for row, tst in zip(body, tests):
        row += ["**yes**" if tst["holds"] else "no", "yes" if tst["holm"] else "no"]
    OUT.append("\n## T1. Each ticker and each side on its own\n\nEach year's choice is made from that scope's own earlier years. "
               "Positive is better than production in that scope.\n\n" + table(
        ["Ticker", "Side", "Trades", "What is chosen", "Unit", "Walk-forward against production", "2024 to 2026", "Years ahead",
         "Choice for 2026", "Holds", "Passes Holm (27)"], body))
    OUT.append(f"\nOf 27 comparisons, {sum(t['holds'] for t in tests)} hold and {sum(t['holm'] for t in tests)} pass Holm.\n")
    return tests


def t2(trades: pd.DataFrame) -> None:
    f = trades.copy()
    f["side_up"] = (f["side"] == "up").astype(float)
    f["is_iwm"], f["is_qqq"] = (f["symbol"] == "IWM").astype(float), (f["symbol"] == "QQQ").astype(float)
    own_cols = [c for c in FEATURES if c not in ("is_iwm", "is_qqq")]
    body = []
    for y, label in (("stopped", "Stopped at the first stop"), ("reach_t1", "T1 reached before the stop")):
        for symbol in ("IWM", "QQQ", "SPY"):
            parts = []
            for year in YEARS:
                tr, te = f[f["year"] < year], f[(f["year"] == year) & (f["symbol"] == symbol)].copy()
                xa, xb = prepare(tr, te, FEATURES)
                te["p_pool"] = logit().fit(xa, tr[y]).predict_proba(xb)[:, 1]
                tro = tr[tr["symbol"] == symbol]
                usable = [c for c in own_cols if tro[c].notna().any()]      # SPY has no strength-against-SPY reading
                xa, xb = prepare(tro, te, usable)
                te["p_own"] = logit().fit(xa, tro[y]).predict_proba(xb)[:, 1]
                parts.append(te)
            t = pd.concat(parts)
            gain = (t["p_pool"] - t[y]) ** 2 - (t["p_own"] - t[y]) ** 2
            m, se = mean_se(per_date_mean(gain, t["day"]))
            body.append([label, symbol, len(t), f"{((t['p_pool'] - t[y]) ** 2).mean():.4f}", f"{((t['p_own'] - t[y]) ** 2).mean():.4f}",
                         f"{num(m, 4)} (z {num(z_of(m, se), 1)})"])
    OUT.append("\n## T2. Does a ticker need its own model?\n\nPositive means the ticker's own model is better than the pooled one.\n\n"
               + table(["Outcome", "Ticker", "Test trades", "Brier, pooled model", "Brier, own model", "Own less pooled (gain)"], body))


def t3(trades: pd.DataFrame, levels: pd.DataFrame) -> None:
    body = []
    for symbol in ("IWM", "QQQ", "SPY", "all"):
        for side in ("both", "up", "down"):
            t = trades[((trades["symbol"] == symbol) | (symbol == "all")) & ((trades["side"] == side) | (side == "both"))]
            w = t[t["has_t1"] == 1]
            far = w[w["t1_dist_atr"] > 0.60]
            body.append([symbol, side, len(t), f"{t['risk_atr'].median():.2f}", f"{w['t1_dist_atr'].median():.2f}",
                         f"{w['t1_r'].median():.2f}", pct(len(far) / len(w)), pct(t["reach_t1"].mean()), pct(far["reach_t1"].mean()),
                         pct(w[w["t1_dist_atr"] <= 0.60]["reach_t1"].mean()), pct(t["reach_m1"].mean()), pct(t["stopped"].mean()),
                         num(t["r"].mean()), num(t["atr_move"].mean())])
    OUT.append("\n## T3. Where each ticker's levels sit\n\n" + table(
        ["Ticker", "Side", "Trades", "Median stop distance (ATR)", "Median T1 distance (ATR)", "Median T1 distance (stop distances)",
         "T1 more than 0.60 ATR away", "T1 reached", "when over 0.60 ATR", "when 0.60 or nearer", "First mark reached", "Stopped",
         "R per trade", "ATR per trade"], body))


def t4(trades: pd.DataFrame, levels: pd.DataFrame, days: pd.DataFrame) -> None:
    f = round3.day_frame()
    parts = []
    for year in YEARS:
        tr, te = f[f["year"] < year], f[f["year"] == year].copy()
        xa, xb = prepare(tr, te, round3.AT_OPEN)
        model = logit().fit(xa, tr["big_range"])
        cut = np.quantile(model.predict_proba(xa)[:, 1], [1 / 3, 2 / 3])
        p = model.predict_proba(xb)[:, 1]
        te["day_kind"] = np.where(p >= cut[1], "big", np.where(p < cut[0], "small", "middle"))
        parts.append(te[["symbol", "day", "day_kind", "range_atr"]])
    kind = pd.concat(parts)
    extra = pd.concat([pd.read_csv(FOLLOW / part / "trades.csv.gz", usecols=KEY + ["out_t1", "out_q1", "reach_t2"])
                       for part in ("fit", "holdout")])
    t = trades[trades["year"].isin(YEARS)].merge(kind, on=["symbol", "day"], how="left").merge(extra, on=KEY, how="left")
    for label in ("M075", "M100"):
        got = levels[levels["level"] == label][KEY + ["reached"]].rename(columns={"reached": label})
        t = t.merge(got, on=KEY, how="left")
    body = []
    for k in ("small", "middle", "big"):
        g = t[t["day_kind"] == k]
        body.append([k, len(g), f"{g['range_atr'].median():.2f}", pct(g["reach_m1"].mean()), pct(g["reach_t1"].mean()),
                     pct(g["reach_t2"].mean()), pct(g["M075"].mean()), pct(g["M100"].mean()), pct(g["stopped"].mean()),
                     num(g["r"].mean()), num(g["out_t1"].mean()), num(g["out_q1"].mean()), num(g["atr_move"].mean())])
    OUT.append("\n## T4. A plan that changes with the day\n\nTest-year trades by the kind of day the model expected at the open "
               "(thirds set on earlier years):\n\n" + table(
        ["Expected day", "Trades", "Median session range that day (ATR)", "First mark reached", "T1 reached", "T2 reached",
         "0.75 ATR mark", "1.00 ATR mark", "Stopped", "R per trade, ratchet", "out at T1", "out at the first mark", "ATR per trade, ratchet"], body))
    dates = sorted(days[days["year"].isin(YEARS)]["day"].unique())
    late_dates = sorted(days[days["year"].isin(LATE)]["day"].unique())
    small, big = t["day_kind"] == "small", t["day_kind"] == "big"
    body, tests = [], []
    for label, rule in (("(a) small-range days: leave at the first quarter mark; otherwise the ratchet", np.where(small, t["out_q1"], t["r"])),
                        ("(b) small-range days: leave at T1; otherwise the ratchet", np.where(small, t["out_t1"], t["r"])),
                        ("(c) trade only the big-range third", np.where(big, t["r"], 0.0))):
        d = per_date_sum(rule - t["r"], t["day"], dates)
        m, se = mean_se(d)
        late = t["year"].isin(LATE)
        lt = float(per_date_sum((rule - t["r"])[late], t.loc[late, "day"], late_dates).mean())
        z = z_of(m, se)
        body.append([label, num(float(np.sum(rule)) / len(dates)), f"{num(m)} (z {num(z, 1)})", num(lt),
                     "**yes**" if (z >= 1.96 and lt > 0) else "no"])
    OUT.append(f"\nRatchet on every trade: {num(t['r'].sum() / len(dates))} R per day.\n\n" + table(
        ["Rule", "R per day", "Against the ratchet", "2024 to 2026", "Holds"], body))


def main() -> int:
    trades, levels, days = load("trades"), load("levels"), load("days")
    t1(trades, days)
    t2(trades)
    t3(trades, levels)
    t4(trades, levels, days)
    base = Path(os.environ.get("LAB_OUT", HERE))
    (base / "results").mkdir(exist_ok=True)
    (base / "results" / "results-round-five.md").write_text(
        "# Experiment program, round five: each ticker and side on its own\n\nRules: `prereg.md`, \"Round five\".\n" + "".join(OUT))
    print("".join(OUT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
