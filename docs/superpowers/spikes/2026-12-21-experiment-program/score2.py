"""Experiment program, round two (prereg.md, "Round two"). Run after score.py.

    python3 docs/superpowers/spikes/2026-12-21-experiment-program/score2.py
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

import score as s1
from score import (FEATURES, LATE, YEARS, bands, brier_gain, load, logit, mean_se, num, pct, per_date_mean,
                   per_date_sum, prepare, table, z_of)

HERE = Path(__file__).resolve().parent
OUT: list[str] = []
KEY = ["symbol", "day", "side"]


def with_dummies(f: pd.DataFrame) -> pd.DataFrame:
    f = f.copy()
    f["side_up"] = (f["side"] == "up").astype(float)
    f["is_iwm"], f["is_qqq"] = (f["symbol"] == "IWM").astype(float), (f["symbol"] == "QQQ").astype(float)
    return f


def entry_model(f: pd.DataFrame, y: str) -> pd.DataFrame:
    parts = []
    for year in YEARS:
        tr, te = f[f["year"] < year], f[f["year"] == year].copy()
        xa, xb = prepare(tr, te, FEATURES)
        te["p_log"] = logit().fit(xa, tr[y].astype(int)).predict_proba(xb)[:, 1]
        parts.append(te)
    return pd.concat(parts)


def check_model(checks: pd.DataFrame, minutes: int) -> pd.DataFrame:
    cols = ["cur_r", "mae_r", "mfe_r", "risk_atr", "t1_dist_atr", "has_t1"]
    g, parts = checks[checks["minutes"] == minutes], []
    for year in YEARS:
        tr, te = g[g["year"] < year], g[g["year"] == year].copy()
        xa, xb = prepare(tr, te, cols)
        te["p"] = logit().fit(xa, tr["stop_first"]).predict_proba(xb)[:, 1]
        parts.append(te)
    return pd.concat(parts)


def r1(trades: pd.DataFrame) -> None:
    f = with_dummies(trades[trades["has_t1"] == 1])
    f["b_atr"] = np.select([f["t1_dist_atr"] < 0.30, f["t1_dist_atr"] <= 0.60], ["under 0.30", "0.30 to 0.60"], "over 0.60")
    f["b_r"] = pd.cut(f["t1_r"], [-np.inf, 0.75, 1.5, 2.5, np.inf]).astype(str)
    f["b_stop"] = pd.cut(f["risk_atr"], [-np.inf, 0.30, 0.50, np.inf]).astype(str)
    parts = []
    for year in YEARS:
        tr, te = f[f["year"] < year], f[f["year"] == year].copy()
        one = tr["reach_t1"].mean()
        te["p_one"] = one
        te["p_atr"] = te["b_atr"].map(tr.groupby("b_atr")["reach_t1"].mean()).fillna(one)
        te["p_r"] = te["b_r"].map(tr.groupby("b_r")["reach_t1"].mean()).fillna(one)
        cell = tr.groupby(["b_atr", "b_stop"])["reach_t1"].agg(["mean", "count"])
        cell = cell[cell["count"] >= 30]["mean"]
        te["p_two"] = [cell.get((a, b), np.nan) for a, b in zip(te["b_atr"], te["b_stop"])]
        te["p_two"] = te["p_two"].fillna(te["p_atr"])
        xa, xb = prepare(tr, te, FEATURES)
        te["p_log"] = logit().fit(xa, tr["reach_t1"]).predict_proba(xb)[:, 1]
        parts.append(te)
    t = pd.concat(parts)
    late = t[t["year"].isin(LATE)]
    body = []
    for key, label in (("p_one", "One rate for every T1"), ("p_atr", "Three buckets of T1 distance in ATR (the draft card spec)"),
                       ("p_r", "Four buckets of T1 distance in stop distances"),
                       ("p_two", "Two-way table: T1 distance in ATR by stop distance in ATR"), ("p_log", "Logistic model, 20 inputs")):
        row = [label, f"{((t[key] - t['reach_t1']) ** 2).mean():.4f}", f"{((late[key] - late['reach_t1']) ** 2).mean():.4f}",
               f"{roc_auc_score(t['reach_t1'], t[key]):.3f}" if t[key].nunique() > 1 else "0.500"]
        if key in ("p_one", "p_atr"):
            row += ["", ""]
        else:
            m, se, lt = brier_gain(t, "p_atr", key, "reach_t1")
            row += [f"{num(m, 4)} (z {num(z_of(m, se), 1)})", num(lt, 4)]
            if key == "p_two":
                s1.test(13, "R1 two-way table against the card spec's three buckets (Brier gain)", m, se, lt, "Brier")
            if key == "p_log":
                s1.test(14, "R1 logistic model against the card spec's three buckets (Brier gain)", m, se, lt, "Brier")
        body.append(row)
    OUT.append("\n## R1. How simple can the printed T1 rate be?\n\n" + f"{len(t)} trades with a T1 in the test years.\n\n"
               + table(["Predictor of T1 reached before the stop", "Brier 2019 to 2026", "Brier 2024 to 2026", "AUC",
                        "Gain over the three ATR buckets", "Gain 2024 to 2026"], body))
    cells = t.groupby(["b_atr", "b_stop"]).agg(trades=("reach_t1", "size"), predicted=("p_two", "mean"), actual=("reach_t1", "mean"))
    cl = late.groupby(["b_atr", "b_stop"]).agg(n=("reach_t1", "size"), actual=("reach_t1", "mean"))
    body = [[a, b, int(r["trades"]), pct(r["predicted"]), pct(r["actual"]),
             f"{int(cl.loc[(a, b), 'n'])}: {pct(cl.loc[(a, b), 'actual'])}" if (a, b) in cl.index else "n/a"]
            for (a, b), r in cells.iterrows()]
    OUT.append("\nThe two-way table on the test years (printed from earlier years, then what happened):\n\n"
               + table(["T1 distance (ATR)", "Stop distance (ATR)", "Trades", "Printed", "Actual 2019 to 2026",
                        "2024 to 2026 (trades: actual)"], body))
    for frame, label in ((t, "2019 to 2026"), (late, "2024 to 2026")):
        OUT.append(f"\nT1 reached by fifths of the logistic prediction, {label}:\n\n"
                   + table(["Predicted band", "Trades", "Mean predicted", "Actual", "Actual less predicted (points)"],
                           bands(frame, "p_log", "reach_t1")))


def r2(trades: pd.DataFrame, levels: pd.DataFrame, dates: list, late_dates: list) -> None:
    f = levels.copy()
    f["ratio"] = np.log(f["dist_atr"].clip(lower=1e-4) / f["risk_atr"])
    f["is_card"] = (f["kind"] == "card").astype(float)
    cols, parts = ["ratio", "dist_atr", "risk_atr", "entry_minute", "is_card"], []
    for year in YEARS:
        tr, te = f[f["year"] < year], f[f["year"] == year].copy()
        te["p"] = logit().fit(tr[cols].to_numpy(), tr["reached"]).predict_proba(te[cols].to_numpy())[:, 1]
        parts.append(te)
    t = pd.concat(parts)
    t["value"] = t["p"] * t["dist_atr"]
    base = trades[trades["year"].isin(YEARS)][KEY + ["year", "r", "atr_move", "risk_atr"]]

    def choose(rule: str) -> pd.DataFrame:
        if rule == "A":
            ok = t[t["p"] >= 0.5]
            far = ok.loc[ok.groupby(KEY)["dist_atr"].idxmax()]
            rest = t.merge(far[KEY], on=KEY, how="left", indicator=True)
            rest = rest[rest["_merge"] == "left_only"].drop(columns="_merge")
            near = rest.loc[rest.groupby(KEY)["dist_atr"].idxmin()]
            return pd.concat([far, near])
        if rule == "B":
            return t.loc[t.groupby(KEY)["value"].idxmax()]
        return t[t["level"] == rule]

    body = []
    for rule, label, number in (("A", "Rule A: the furthest level predicted at 50% or more", 15),
                                ("B", "Rule B: the level with the most probability times distance", 16),
                                ("M025", "For reference: always the 0.25 ATR mark", None), ("T1", "For reference: always card T1", None)):
        pick = choose(rule)[KEY + ["level", "dist_atr", "reached", "r_out", "p"]]
        m = base.merge(pick, on=KEY, how="left")
        has = m["r_out"].notna()
        m["r_rule"] = np.where(has, m["r_out"], m["r"])
        m["atr_rule"] = m["r_rule"] * m["risk_atr"]
        d_atr = per_date_sum(m["atr_rule"] - m["atr_move"], m["day"], dates)
        d_r = per_date_sum(m["r_rule"] - m["r"], m["day"], dates)
        ma, sa = mean_se(d_atr)
        mr, sr = mean_se(d_r)
        ml = m[m["year"].isin(LATE)]
        lt = float(per_date_sum(ml["atr_rule"] - ml["atr_move"], ml["day"], late_dates).mean())
        if number:
            s1.test(number, f"R2 {label.split(':')[0].lower()} against the ratchet (ATR per day)", ma, sa, lt, "ATR per day")
        top = m.loc[has, "level"].value_counts(normalize=True).head(3)
        body.append([label, int(has.sum()), pct(m.loc[has, "reached"].mean()), pct(m.loc[has, "p"].mean()),
                     f"{m.loc[has, 'dist_atr'].median():.2f}", ", ".join(f"{k} {100 * v:.0f}%" for k, v in top.items()),
                     num(m["atr_rule"].sum() / len(dates), 4), f"{num(ma, 4)} (z {num(z_of(ma, sa), 1)})",
                     f"{num(mr)} (z {num(z_of(mr, sr), 1)})", num(lt, 4)])
    OUT.append("\n## R2. A target chosen by the model, the whole trade leaving there\n\n"
               f"Ratchet on the same test years: {num(base['atr_move'].sum() / len(dates), 4)} ATR per day, "
               f"{num(base['r'].sum() / len(dates))} R per day.\n\n"
               + table(["Target", "Trades", "Target reached", "Predicted", "Median distance (ATR)", "Most chosen",
                        "ATR per day", "ATR per day less the ratchet", "R per day less the ratchet", "ATR per day less the ratchet, 2024 to 2026"], body))


def r3(trades: pd.DataFrame, checks: pd.DataFrame, dates: list, late_dates: list) -> pd.DataFrame:
    base = trades[trades["year"].isin(YEARS)][KEY + ["year", "r"]]
    body, kept15 = [], None
    for minutes in (15, 30):
        t = check_model(checks, minutes)
        if minutes == 15:
            kept15 = t
        for bar in (0.50, 0.60, 0.70):
            flag = t[t["p"] >= bar]
            m = base.merge(flag[KEY + ["r_exit_here", "stop_first"]], on=KEY, how="left")
            hit = m["r_exit_here"].notna()
            d = per_date_sum(np.where(hit, m["r_exit_here"] - m["r"], 0.0), m["day"], dates)
            mean, se = mean_se(d)
            ml = m[m["year"].isin(LATE)]
            lt = float(per_date_sum(np.where(ml["r_exit_here"].notna(), ml["r_exit_here"] - ml["r"], 0.0), ml["day"], late_dates).mean())
            if minutes == 15 and bar == 0.60:
                s1.test(17, "R3 leave at 15 minutes when the model's stop risk is 0.60 or more (R per day)", mean, se, lt, "R per day")
            body.append([minutes, f"{bar:.2f}", int(hit.sum()), pct(flag["stop_first"].mean()), num(flag["r"].mean()),
                         num(flag["r_exit_here"].mean()), f"{num(mean)} (z {num(z_of(mean, se), 1)})", num(lt)])
    OUT.append("\n## R3. Leaving on the model's advice\n\n" + table(
        ["Checkpoint (min)", "Leave when stop risk is at least", "Trades flagged", "Of those, stopped before T1",
         "Their R if they stay", "Their R if they leave", "R per day against the ratchet", "2024 to 2026"], body))
    return kept15


def r4(trades: pd.DataFrame, kept15: pd.DataFrame) -> None:
    f = with_dummies(trades)
    stop, t1 = entry_model(f, "stopped"), entry_model(f[f["has_t1"] == 1], "reach_t1")
    body = []
    for label, frame, y, p in (("Entry: stopped at the first stop", stop, "stopped", "p_log"),
                               ("Entry: T1 reached before the stop", t1, "reach_t1", "p_log"),
                               ("15 minutes in: stopped before T1", kept15, "stop_first", "p")):
        row = [label] + [f"{roc_auc_score(g[y], g[p]):.2f}" for _, g in frame.groupby("year")]
        row += [f"{roc_auc_score(g[y], g[p]):.2f}" for _, g in frame.groupby("symbol")]
        body.append(row)
    OUT.append("\n## R4. Is the skill stable? AUC by test year and by ticker (0.50 is no skill)\n\n"
               + table(["Model"] + [str(y) for y in YEARS] + ["IWM", "QQQ", "SPY"], body))


def r5() -> None:
    base = HERE.parent / "2026-12-21-follow-through" / "ledgers"
    f = pd.concat([pd.read_csv(base / part / "touches.csv.gz", usecols=["symbol", "day", "side", "level", "distance_atr", "touched"])
                   for part in ("fit", "holdout")], ignore_index=True)
    f["year"] = f["day"].str[:4].astype(int)
    f["x"] = np.log(f["distance_atr"].clip(lower=1e-4))
    f["side_up"] = (f["side"] == "up").astype(float)
    kinds = sorted(f["level"].unique())
    for k in kinds[1:]:
        f[f"is_{k}"] = (f["level"] == k).astype(float)
    plus = ["x", "side_up"] + [f"is_{k}" for k in kinds[1:]]
    parts = []
    for year in YEARS:
        tr, te = f[f["year"] < year], f[f["year"] == year].copy()
        te["p_print"] = te["level"].map(tr.groupby("level")["touched"].mean())
        te["p_dist"] = logit().fit(tr[["x"]].to_numpy(), tr["touched"]).predict_proba(te[["x"]].to_numpy())[:, 1]
        te["p_plus"] = logit().fit(tr[plus].to_numpy(), tr["touched"]).predict_proba(te[plus].to_numpy())[:, 1]
        parts.append(te)
    t = pd.concat(parts)
    late = t[t["year"].isin(LATE)]
    body = []
    for key, label in (("p_print", "Printed rate (the level's rate in earlier years)"), ("p_dist", "Distance from the open"),
                       ("p_plus", "Distance, level kind and side")):
        row = [label, f"{((t[key] - t['touched']) ** 2).mean():.4f}", f"{((late[key] - late['touched']) ** 2).mean():.4f}",
               f"{roc_auc_score(t['touched'], t[key]):.3f}"]
        if key == "p_print":
            row += ["", ""]
        else:
            m, se, lt = brier_gain(t, "p_print", key, "touched")
            row += [f"{num(m, 4)} (z {num(z_of(m, se), 1)})", num(lt, 4)]
            if key == "p_dist":
                s1.test(18, "R5 from the open: distance model against the printed rate (Brier gain)", m, se, lt, "Brier")
        body.append(row)
    OUT.append("\n## R5. From the open, before any entry: will the level be touched by the close?\n\n"
               f"{len(t)} level-days in the test years (trigger, T1 to T3 and the four marks, both sides, ahead of the open).\n\n"
               + table(["Predictor", "Brier 2019 to 2026", "Brier 2024 to 2026", "AUC", "Gain over the printed rate", "Gain 2024 to 2026"], body))
    OUT.append("\nCalibration of the distance model on 2024 to 2026:\n\n" + table(
        ["Predicted band", "Level-days", "Mean predicted", "Actual", "Actual less predicted (points)"], bands(late, "p_dist", "touched", 8)))
    edges = [0, 0.1, 0.25, 0.5, 0.75, 1.0, 1.5, 99]
    late = late.assign(band=pd.cut(late["distance_atr"], edges))
    body = [[str(b), len(g), pct(g["touched"].mean()), pct(g["p_dist"].mean()), pct(g["p_print"].mean())]
            for b, g in late.groupby("band", observed=True)]
    OUT.append("\nBy distance from the open, 2024 to 2026:\n\n" + table(
        ["Distance from the open (ATR)", "Level-days", "Touched", "Distance model", "Printed rate"], body))


def main() -> int:
    trades, levels, checks, days = load("trades"), load("levels"), load("checks"), load("days")
    dates = sorted(days[days["year"].isin(YEARS)]["day"].unique())
    late_dates = sorted(days[days["year"].isin(LATE)]["day"].unique())
    r1(trades)
    r2(trades, levels, dates, late_dates)
    kept15 = r3(trades, checks, dates, late_dates)
    r4(trades, kept15)
    r5()
    tests = json.loads((HERE / "results" / "tests.json").read_text())
    tests = [t for t in tests if t["n"] <= 12] + s1.TESTS
    order = sorted(range(len(tests)), key=lambda i: tests[i]["p"])
    alive = True
    for rank, i in enumerate(order):
        alive = alive and tests[i]["p"] <= 0.05 / (len(tests) - rank)
        tests[i]["holm"] = alive
    tests.sort(key=lambda r: r["n"])

    def show(r, key):
        v = r[key]
        return f"{100 * v:+.1f} pts" if r["unit"] == "share" else num(v, 4)
    head = ("# Experiment program, round two: results\n\nRules: `prereg.md`, \"Round two\". Holm is over all eighteen headline "
            "tests of both rounds.\n\n## All eighteen headline tests\n\n"
            + table(["#", "Test", "Effect, 2019 to 2026", "z", "2024 to 2026", "Holds", "Passes Holm (18 tests)"],
                    [[r["n"], r["name"], show(r, "effect"), num(r["z"], 2), show(r, "late"), "**yes**" if r["holds"] else "no",
                      "yes" if r["holm"] else "no"] for r in tests]))
    (HERE / "results" / "results-round-two.md").write_text(head + "".join(OUT))
    (HERE / "results" / "tests-all.json").write_text(json.dumps(tests, indent=1, default=float) + "\n")
    print(head + "".join(OUT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
