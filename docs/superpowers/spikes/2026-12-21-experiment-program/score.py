"""Experiment program (prereg.md): the walk-forward scoring, from the committed ledgers alone.

    python3 docs/superpowers/spikes/2026-12-21-experiment-program/score.py
"""
from __future__ import annotations

import json
import math
import os
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")
HERE = Path(__file__).resolve().parent
BASE = Path(os.environ.get("LAB_OUT", HERE))          # where ledgers/ and results/ are (the default is this folder)
FOLLOW = Path(os.environ.get("FOLLOW_LEDGERS", HERE.parent / "2026-12-21-follow-through" / "ledgers"))
YEARS = list(range(2019, 2027))
LATE = (2024, 2025, 2026)
Z_BAR, ALPHA = 1.96, 0.05
FEATURES = ["entry_minute", "risk_atr", "ext_atr", "t1_dist_atr", "t1_r", "gap_dir_atr", "pre_range_atr",
            "range_so_far_atr", "touch_to_fill", "mom15_atr", "rvol5", "ema5_with", "ema_daily_with",
            "prior_day_with", "ftfc_aligned", "rs_spy", "vix_prev", "side_up", "is_iwm", "is_qqq"]
OUTCOMES = {"stopped": "Stopped at the first stop", "reach_t1": "T1 reached before the stop",
            "reach_m1": "First mark beyond the fill reached", "positive": "R above zero"}
TESTS: list[dict] = []
OUT: list[str] = []


def load(name: str) -> pd.DataFrame:
    f = pd.read_csv(BASE / "ledgers" / f"{name}.csv.gz", float_precision="round_trip")
    f["year"] = f["day"].str[:4].astype(int)
    return f


def mean_se(v) -> tuple[float, float]:
    v = np.asarray(v, dtype=float)
    v = v[np.isfinite(v)]
    return (float(v.mean()), float(v.std(ddof=1) / math.sqrt(len(v)))) if len(v) > 1 else (math.nan, math.nan)


def z_of(m: float, se: float) -> float:
    return m / se if se and math.isfinite(se) and se > 0 else math.nan


def per_date_sum(values, days, dates) -> np.ndarray:
    return pd.Series(np.asarray(values, dtype=float)).groupby(np.asarray(days)).sum().reindex(dates, fill_value=0.0).to_numpy()


def per_date_mean(values, days) -> np.ndarray:
    return pd.Series(np.asarray(values, dtype=float)).groupby(np.asarray(days)).mean().to_numpy()


def welch(a, b) -> tuple[float, float]:
    ma, sa = mean_se(a)
    mb, sb = mean_se(b)
    return ma - mb, math.sqrt(sa * sa + sb * sb)


def upper(z: float) -> float:
    return 0.5 * math.erfc(z / math.sqrt(2)) if math.isfinite(z) else 1.0


def test(number: int, name: str, effect: float, se: float, late: float, unit: str) -> dict:
    z = z_of(effect, se)
    row = {"n": number, "name": name, "effect": effect, "se": se, "z": z, "late": late, "unit": unit,
           "holds": bool(math.isfinite(z) and z >= Z_BAR and late > 0), "p": upper(z)}
    TESTS.append(row)
    return row


def table(header: list[str], body: list[list]) -> str:
    return "\n".join(["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
                     + ["| " + " | ".join(str(c) for c in r) + " |" for r in body]) + "\n"


def pct(x) -> str:
    return "n/a" if not math.isfinite(x) else f"{100 * x:.1f}%"


def num(x, d=3) -> str:
    return "n/a" if x is None or not math.isfinite(x) else f"{x:+.{d}f}"


def logit():
    return make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=500))


def prepare(train: pd.DataFrame, test_: pd.DataFrame, columns: list[str]) -> tuple[np.ndarray, np.ndarray]:
    """Missing values: the training median, with a flag column for each feature that has any."""
    med = train[columns].median()
    parts_a, parts_b = [train[columns].fillna(med)], [test_[columns].fillna(med)]
    for c in columns:
        if train[c].isna().any():
            parts_a.append(train[c].isna().astype(float).rename(f"{c}_missing"))
            parts_b.append(test_[c].isna().astype(float).rename(f"{c}_missing"))
    return pd.concat(parts_a, axis=1).to_numpy(float), pd.concat(parts_b, axis=1).to_numpy(float)


def brier_gain(frame: pd.DataFrame, base: str, model: str, y: str) -> tuple[float, float, float]:
    """Per-date mean of (base squared error less model squared error): all test years, and 2024 on."""
    gain = (frame[base] - frame[y]) ** 2 - (frame[model] - frame[y]) ** 2
    m, se = mean_se(per_date_mean(gain, frame["day"]))
    late = frame["year"].isin(LATE)
    return m, se, float(np.mean(per_date_mean(gain[late], frame.loc[late, "day"])))


def bands(frame: pd.DataFrame, p: str, y: str, k: int = 5) -> list[list]:
    q = pd.qcut(frame[p], k, duplicates="drop")
    return [[f"{g[p].min():.2f} to {g[p].max():.2f}", len(g), pct(g[p].mean()), pct(g[y].mean()),
             f"{100 * (g[y].mean() - g[p].mean()):+.1f}"] for _, g in frame.groupby(q, observed=True)]


# ─── E1 ─────────────────────────────────────────────────────────────────────

def e1(levels: pd.DataFrame) -> None:
    f = levels.copy()
    f["ratio"] = np.log(f["dist_atr"].clip(lower=1e-4) / f["risk_atr"])
    f["is_card"] = (f["kind"] == "card").astype(float)
    f["p_rw"] = f["risk_atr"] / (f["risk_atr"] + f["dist_atr"].clip(lower=1e-4))
    parts = []
    for year in YEARS:
        tr, te = f[f["year"] < year], f[f["year"] == year].copy()
        rates = tr.groupby("level")["reached"].mean()
        te["p_print"] = te["level"].map(rates).fillna(tr["reached"].mean())
        te["p_dist"] = logit().fit(tr[["ratio"]].to_numpy(), tr["reached"]).predict_proba(te[["ratio"]].to_numpy())[:, 1]
        cols = ["ratio", "dist_atr", "risk_atr", "entry_minute", "is_card"]
        te["p_plus"] = logit().fit(tr[cols].to_numpy(), tr["reached"]).predict_proba(te[cols].to_numpy())[:, 1]
        parts.append(te)
    t = pd.concat(parts)
    OUT.append("\n## E1. Distance: predicting whether a level is reached before the stop\n\n"
               f"{len(t)} level rows in the test years 2019 to 2026 (card T1 to T3 and the four quarter marks ahead of "
               "the fill). Brier score: lower is better; 0.25 is a coin flip.\n\n")
    body = []
    for key, label in (("p_print", "Printed rate (the level kind's rate in earlier years)"), ("p_rw", "Random walk, no fitting"),
                       ("p_dist", "Distance model"), ("p_plus", "Distance plus")):
        b = float(((t[key] - t["reached"]) ** 2).mean())
        late = t[t["year"].isin(LATE)]
        if key == "p_print":
            body.append([label, f"{b:.4f}", f"{((late[key] - late['reached']) ** 2).mean():.4f}",
                         f"{roc_auc_score(t['reached'], t[key]):.3f}", "", ""])
        else:
            m, se, lt = brier_gain(t, "p_print", key, "reached")
            body.append([label, f"{b:.4f}", f"{((late[key] - late['reached']) ** 2).mean():.4f}",
                         f"{roc_auc_score(t['reached'], t[key]):.3f}", f"{num(m, 4)} (z {num(z_of(m, se), 1)})", num(lt, 4)])
            if key == "p_dist":
                test(1, "E1 distance model against the printed rate (Brier gain)", m, se, lt, "Brier")
    OUT.append(table(["Predictor", "Brier 2019 to 2026", "Brier 2024 to 2026", "AUC", "Gain over the printed rate",
                      "Gain 2024 to 2026"], body))
    late = t[t["year"].isin(LATE)]
    for key, label in (("p_print", "printed rate"), ("p_dist", "distance model")):
        OUT.append(f"\nCalibration of the {label} on 2024 to 2026 (five bands of the prediction):\n\n"
                   + table(["Predicted band", "Rows", "Mean predicted", "Actual", "Actual less predicted (points)"],
                           bands(late, key, "reached")))
    body = []
    for kind in ("card", "mark"):
        g = t[t["kind"] == kind]
        m, se = mean_se(per_date_mean(g["reached"] - g["p_dist"], g["day"]))
        body.append([kind, len(g), pct(g["reached"].mean()), pct(g["p_dist"].mean()), f"{100 * m:+.1f} (z {num(z_of(m, se), 1)})"])
    OUT.append("\nAt the same distance, are card targets reached more often than plain ATR marks? Actual less the "
               "distance model's prediction:\n\n"
               + table(["Level kind", "Rows", "Reached", "Predicted from distance alone", "Actual less predicted (points)"], body))
    body = [[lv, len(g), f"{g['dist_atr'].median():.2f}", f"{(g['dist_atr'] / g['risk_atr']).median():.2f}",
             pct(g["reached"].mean()), pct(g["p_print"].mean()), pct(g["p_dist"].mean()), pct(g["p_rw"].mean())]
            for lv, g in t.groupby("level")]
    OUT.append("\nBy level, test years:\n\n" + table(
        ["Level", "Rows", "Median distance (ATR)", "Median distance in stop distances", "Reached", "Printed rate",
         "Distance model", "Random walk"], body))


# ─── E2 ─────────────────────────────────────────────────────────────────────

def e2(trades: pd.DataFrame, dates_by_year: dict) -> None:
    f = trades.copy()
    f["side_up"] = (f["side"] == "up").astype(float)
    f["is_iwm"], f["is_qqq"] = (f["symbol"] == "IWM").astype(float), (f["symbol"] == "QQQ").astype(float)
    OUT.append("\n## E2. Stop-out advice at the entry: indicators known at the fill\n\n"
               f"{len(FEATURES)} inputs (list in the prereg). Each year's model is fitted on the years before it.\n\n")
    body, keep = [], None
    for number, (y, label) in enumerate(OUTCOMES.items(), start=2):
        g = f[f[y].notna()]
        parts = []
        for year in YEARS:
            tr, te = g[g["year"] < year], g[g["year"] == year].copy()
            xa, xb = prepare(tr, te, FEATURES)
            model = logit().fit(xa, tr[y].astype(int))
            te["p_log"] = model.predict_proba(xb)[:, 1]
            te["p_gbt"] = HistGradientBoostingClassifier(max_depth=3, max_iter=150, learning_rate=0.05, random_state=7) \
                .fit(tr[FEATURES].to_numpy(float), tr[y].astype(int)).predict_proba(te[FEATURES].to_numpy(float))[:, 1]
            te["p_base"] = tr[y].mean()
            if y == "stopped":
                cut = np.quantile(model.predict_proba(xa)[:, 1], [1 / 3, 2 / 3])
                te["risk_third"] = np.where(te["p_log"] >= cut[1], "high", np.where(te["p_log"] < cut[0], "low", "middle"))
            parts.append(te)
        t = pd.concat(parts)
        if y == "stopped":
            keep = t
        for key, name in (("p_log", "logistic"), ("p_gbt", "boosted trees")):
            m, se, lt = brier_gain(t, "p_base", key, y)
            body.append([label, name, pct(t[y].mean()), f"{roc_auc_score(t[y], t[key]):.3f}",
                         f"{((t['p_base'] - t[y]) ** 2).mean():.4f}", f"{((t[key] - t[y]) ** 2).mean():.4f}",
                         f"{num(m, 4)} (z {num(z_of(m, se), 1)})", num(lt, 4)])
            if key == "p_log":
                test(number, f"E2 logistic model, {label.lower()} (Brier gain)", m, se, lt, "Brier")
    OUT.append(table(["Outcome", "Model", "Base rate", "AUC", "Brier, base rate", "Brier, model", "Gain", "Gain 2024 to 2026"], body))
    t = keep
    body = []
    for third in ("low", "middle", "high"):
        g = t[t["risk_third"] == third]
        body.append([third, len(g), pct(g["p_log"].mean()), pct(g["stopped"].mean()), pct(g["reach_t1"].mean()),
                     num(g["r"].mean()), num(g["atr_move"].mean())])
    OUT.append("\n**As advice.** Test-year trades by the model's stop risk (thirds set on the training years):\n\n"
               + table(["Stop-risk third", "Trades", "Predicted stop rate", "Actual stop rate", "T1 reached", "R per trade",
                        "ATR per trade"], body))
    hi, lo = t[t["risk_third"] == "high"], t[t["risk_third"] == "low"]
    d, se = welch(hi["stopped"], lo["stopped"])
    late = t[t["year"].isin(LATE)]
    lt = late[late["risk_third"] == "high"]["stopped"].mean() - late[late["risk_third"] == "low"]["stopped"].mean()
    test(6, "E2 advice: stop rate, high-risk third less low-risk third", d, se, lt, "share")
    dates = [d_ for y_ in YEARS for d_ in dates_by_year[y_]]
    change = per_date_sum(-hi["r"], hi["day"], dates)
    m, se = mean_se(change)
    late_dates = [d_ for y_ in LATE for d_ in dates_by_year[y_]]
    hl = hi[hi["year"].isin(LATE)]
    lt = float(per_date_sum(-hl["r"], hl["day"], late_dates).mean())
    test(7, "E2 advice: R per day after dropping the high-risk third", m, se, lt, "R per day")
    OUT.append(f"\nHigh third less low third, stop rate: {100 * d:+.1f} points (z {num(z_of(d, welch(hi['stopped'], lo['stopped'])[1]), 1)}). "
               f"Dropping the high third changes R per day by {num(m)} (z {num(z_of(m, se), 1)}); "
               f"2024 to 2026: {num(lt)}.\n")
    g = f[f["year"] >= 2019]
    xa, _ = prepare(f, f, FEATURES)
    model = logit().fit(xa, f["stopped"].astype(int))
    names = FEATURES + [f"{c}_missing" for c in FEATURES if f[c].isna().any()]
    coef = sorted(zip(names, model[-1].coef_[0]), key=lambda kv: -abs(kv[1]))[:8]
    OUT.append("\nLargest standardised weights of the stop model fitted on all years (a description; + means more "
               "stop-outs): " + ", ".join(f"{k} {v:+.2f}" for k, v in coef) + ".\n")


# ─── E3 ─────────────────────────────────────────────────────────────────────

def walk_pick(frame: pd.DataFrame, columns: dict, base: str, dates_by_year: dict) -> tuple:
    """Each test year uses the column with the highest per-date total in the earlier years."""
    diffs, picks, late = [], [], []
    for year in YEARS:
        tr, te = frame[frame["year"] < year], frame[frame["year"] == year]
        pick = max(columns, key=lambda c: tr[c].sum())
        d = per_date_sum(te[pick] - te[base], te["day"], dates_by_year[year])
        diffs.append(d)
        picks.append((year, columns[pick], float(d.mean())))
        if year in LATE:
            late.append(d)
    every = np.concatenate(diffs)
    m, se = mean_se(every)
    return m, se, float(np.concatenate(late).mean()), picks, sum(1 for d in diffs if d.mean() > 0)


def e3(trades: pd.DataFrame, dates_by_year: dict, all_dates: list) -> None:
    cols = {"atr_move": "Structural (production)"}
    cols.update({f"atr_k{int(k * 100):03d}": f"{k:.2f} ATR from the fill" for k in (0.20, 0.30, 0.40, 0.50, 0.65, 0.80, 1.00)})
    cols.update({"atr_floor25": "Structural, never nearer than 0.25 ATR", "atr_cap50": "Structural, never further than 0.50 ATR",
                 "atr_clamp25_50": "Structural, kept between 0.25 and 0.50 ATR"})
    OUT.append("\n## E3. Stops: other stop distances, same entries and targets, ratchet exit\n\n"
               "ATR per day is movement in ATR summed per session date, all ten years.\n\n")
    body = []
    for c, label in cols.items():
        tag = c.replace("atr_", "")
        t1 = trades["reach_t1"] if c == "atr_move" else trades[f"t1_{tag}"]
        st = trades["stopped"] if c == "atr_move" else trades[f"stop_{tag}"]
        d = per_date_sum(trades[c] - trades["atr_move"], trades["day"], all_dates)
        m, se = mean_se(d)
        body.append([label, num(trades[c].sum() / len(all_dates), 4), pct(t1.mean()), pct(st.mean()),
                     "" if c == "atr_move" else f"{num(m, 4)} (z {num(z_of(m, se), 1)})"])
    OUT.append(table(["Stop", "ATR per day", "T1 before the stop", "Stopped at the first stop", "ATR per day less structural"], body))
    m, se, lt, picks, ahead = walk_pick(trades, cols, "atr_move", dates_by_year)
    test(8, "E3 walk-forward stop against the structural stop (ATR per day)", m, se, lt, "ATR per day")
    OUT.append("\nWalk-forward (each year uses the stop with the most ATR per day in the earlier years): "
               + "; ".join(f"{y} {p} ({num(d, 4)})" for y, p, d in picks)
               + f". Together: {num(m, 4)} ATR per day against structural (z {num(z_of(m, se), 1)}), ahead in {ahead} of 8 years; "
                 f"2024 to 2026 {num(lt, 4)}.\n")
    w = trades[trades["t1_any"] == 1]["mae_to_t1_atr"]
    OUT.append(f"\nTrades whose T1 was touched at some point in the session ({len(w)} of {len(trades)}): how far price went "
               f"against the fill before that, in ATR: median {w.median():.2f}, 75% within {w.quantile(0.75):.2f}, 90% within "
               f"{w.quantile(0.90):.2f}, 95% within {w.quantile(0.95):.2f}. The structural stop sits a median "
               f"{trades['risk_atr'].median():.2f} ATR from the fill (25% under {trades['risk_atr'].quantile(0.25):.2f}, "
               f"75% under {trades['risk_atr'].quantile(0.75):.2f}).\n")
    q = pd.qcut(trades["risk_atr"], 5)
    body = [[f"{g['risk_atr'].min():.2f} to {g['risk_atr'].max():.2f}", len(g), pct(g["stopped"].mean()), pct(g["reach_t1"].mean()),
             pct(g["reach_m1"].mean()), num(g["r"].mean()), num(g["atr_move"].mean())] for _, g in trades.groupby(q, observed=True)]
    OUT.append("\nProduction's trades by how far the structural stop is from the fill (fifths, all years):\n\n"
               + table(["Stop distance (ATR)", "Trades", "Stopped", "T1 reached", "First mark reached", "R per trade", "ATR per trade"], body))


# ─── E4 ─────────────────────────────────────────────────────────────────────

def e4(trades: pd.DataFrame, checks: pd.DataFrame, dates_by_year: dict, all_dates: list) -> None:
    OUT.append("\n## E4. Advice during the trade\n\nTrades still open at the checkpoint with T1 not yet reached. Outcome: "
               "the first stop is hit before T1.\n\n")
    cols = ["cur_r", "mae_r", "mfe_r", "risk_atr", "t1_dist_atr", "has_t1"]
    body, kept = [], None
    for m_ in (5, 10, 15, 30, 60):
        g = checks[checks["minutes"] == m_]
        parts = []
        for year in YEARS:
            tr, te = g[g["year"] < year], g[g["year"] == year].copy()
            xa, xb = prepare(tr, te, cols)
            te["p"] = logit().fit(xa, tr["stop_first"]).predict_proba(xb)[:, 1]
            te["p_base"] = tr["stop_first"].mean()
            parts.append(te)
        t = pd.concat(parts)
        gain, se, lt = brier_gain(t, "p_base", "p", "stop_first")
        body.append([m_, len(t), pct(t["stop_first"].mean()), f"{roc_auc_score(t['stop_first'], t['p']):.3f}",
                     f"{((t['p_base'] - t['stop_first']) ** 2).mean():.4f}", f"{((t['p'] - t['stop_first']) ** 2).mean():.4f}",
                     f"{num(gain, 4)} (z {num(z_of(gain, se), 1)})", num(lt, 4)])
        if m_ == 15:
            kept = t
            test(9, "E4 in-trade model at 15 minutes (Brier gain)", gain, se, lt, "Brier")
    OUT.append(table(["Minutes after the fill", "Open trades", "Stopped before T1", "AUC", "Brier, base rate", "Brier, model",
                      "Gain", "Gain 2024 to 2026"], body))
    late = kept[kept["year"].isin(LATE)]
    OUT.append("\nCalibration at 15 minutes, 2024 to 2026:\n\n" + table(
        ["Predicted band", "Trades", "Mean predicted", "Actual", "Actual less predicted (points)"], bands(late, "p", "stop_first")))
    edges = [-9, -0.5, -0.25, 0, 0.25, 0.5, 9]
    kept["band"] = pd.cut(kept["cur_r"], edges)
    body = [[str(b), len(g), pct(g["stop_first"].mean()), num(g["r"].mean())] for b, g in kept.groupby("band", observed=True)]
    OUT.append("\nThe plain reading at 15 minutes, test years: where the trade stands (in stop distances) and what followed:\n\n"
               + table(["Move so far (R)", "Trades", "Stopped before T1", "Final R per trade under the ratchet"], body))
    rules = {"r": "Ratchet, no early exit"}
    for c in [c for c in trades.columns if c.startswith("r_e")]:
        m_, th = c[3:].split("_")
        rules[c] = (f"Leave at {m_} min if no target yet" if th == "none"
                    else f"Leave at {m_} min if at or below {-int(th) / 100:+.2f} R and no target yet")
    body = []
    for c, label in rules.items():
        d = per_date_sum(trades[c] - trades["r"], trades["day"], all_dates)
        m, se = mean_se(d)
        body.append([label, num(trades[c].sum() / len(all_dates)), pct((trades[c] > 0).mean()),
                     "" if c == "r" else f"{num(m)} (z {num(z_of(m, se), 1)})"])
    OUT.append("\n**As a rule**, all ten years:\n\n" + table(["Rule", "R per day", "Trades above zero", "R per day less the ratchet"], body))
    m, se, lt, picks, ahead = walk_pick(trades, rules, "r", dates_by_year)
    test(10, "E4 walk-forward early-exit rule against the ratchet (R per day)", m, se, lt, "R per day")
    OUT.append("\nWalk-forward: " + "; ".join(f"{y} {p} ({num(d)})" for y, p, d in picks)
               + f". Together: {num(m)} R per day against the ratchet (z {num(z_of(m, se), 1)}), ahead in {ahead} of 8 years; "
                 f"2024 to 2026 {num(lt)}.\n")


# ─── E5 ─────────────────────────────────────────────────────────────────────

def e5(trades: pd.DataFrame, dates_by_year: dict, all_dates: list) -> None:
    rules = {}
    for x in (0.05, 0.10, 0.15, 0.25):
        rules[f"Fill more than {x:.2f} ATR beyond the trigger"] = trades["ext_atr"] > x
    for minute, label in ((30, "10:00"), (60, "10:30"), (90, "11:00")):
        rules[f"Entry after {label}"] = trades["entry_minute"] > minute
    for x in (0.15, 0.25):
        rules[f"Stop nearer than {x:.2f} ATR"] = trades["risk_atr"] < x
    for x in (0.60, 0.80):
        rules[f"Stop further than {x:.2f} ATR"] = trades["risk_atr"] > x
    rules["T1 nearer than 0.5 stop distances"] = trades["t1_r"] < 0.5
    for x in (2, 3):
        rules[f"T1 further than {x} stop distances"] = trades["t1_r"] > x
    OUT.append("\n## E5. Entry distance and time: single skip rules\n\nAll ten years. \"Dropped\" are the trades the rule skips.\n\n")
    body = []
    for label, mask in rules.items():
        kept, dropped = trades[~mask], trades[mask]
        d, se = welch(kept["r"], dropped["r"])
        ch = per_date_sum(-dropped["r"], dropped["day"], all_dates)
        m, s2 = mean_se(ch)
        body.append([label, len(dropped), pct(kept["reach_t1"].mean()), pct(dropped["reach_t1"].mean()),
                     pct(kept["stopped"].mean()), pct(dropped["stopped"].mean()), num(kept["r"].mean()), num(dropped["r"].mean()),
                     f"{num(d)} (z {num(z_of(d, se), 1)})", f"{num(m)} (z {num(z_of(m, s2), 1)})"])
    OUT.append(table(["Skip when", "Dropped", "T1 kept", "T1 dropped", "Stopped kept", "Stopped dropped", "R per trade kept",
                      "R per trade dropped", "Kept less dropped", "R per day change"], body))
    diffs, picks, late, kept_all, drop_all = [], [], [], [], []
    for year in YEARS:
        tr_idx, te_idx = trades["year"] < year, trades["year"] == year
        best, best_total = None, trades.loc[tr_idx, "r"].sum()
        for label, mask in rules.items():
            total = trades.loc[tr_idx & ~mask, "r"].sum()
            if total > best_total:
                best, best_total = label, total
        te = trades[te_idx]
        mask = rules[best][te_idx] if best else pd.Series(False, index=te.index)
        d = per_date_sum(-te.loc[mask, "r"], te.loc[mask, "day"], dates_by_year[year])
        diffs.append(d)
        picks.append((year, best or "no rule", float(d.mean())))
        kept_all.append(te[~mask])
        drop_all.append(te[mask])
        if year in LATE:
            late.append(d)
    m, se = mean_se(np.concatenate(diffs))
    lt = float(np.concatenate(late).mean())
    test(11, "E5 walk-forward skip rule against all trades (R per day)", m, se, lt, "R per day")
    kept, dropped = pd.concat(kept_all), pd.concat(drop_all)
    if len(dropped) > 1:
        d, s2 = welch(kept["reach_t1"], dropped["reach_t1"])
        k2, d2 = kept[kept["year"].isin(LATE)], dropped[dropped["year"].isin(LATE)]
        ltd = float(k2["reach_t1"].mean() - d2["reach_t1"].mean()) if len(d2) else math.nan
    else:
        d, s2, ltd = math.nan, math.nan, math.nan
    test(12, "E5 walk-forward skip rule: T1 rate, kept less dropped", d, s2, ltd if math.isfinite(ltd) else -1.0, "share")
    OUT.append("\nWalk-forward: " + "; ".join(f"{y} {p} ({num(dd)})" for y, p, dd in picks)
               + f". Together: {num(m)} R per day against taking every trade (z {num(z_of(m, se), 1)}); 2024 to 2026 {num(lt)}. "
                 f"T1 reached: kept {pct(kept['reach_t1'].mean())} ({len(kept)} trades), dropped "
                 f"{pct(dropped['reach_t1'].mean()) if len(dropped) else 'n/a'} ({len(dropped)}).\n")


def main() -> int:
    trades, levels, checks, days = load("trades"), load("levels"), load("checks"), load("days")
    all_dates = sorted(days["day"].unique())
    dates_by_year = {y: sorted(days[days["year"] == y]["day"].unique()) for y in range(2017, 2027)}
    e1(levels)
    e2(trades, dates_by_year)
    e3(trades, dates_by_year, all_dates)
    e4(trades, checks, dates_by_year, all_dates)
    e5(trades, dates_by_year, all_dates)
    order = sorted(range(len(TESTS)), key=lambda i: TESTS[i]["p"])
    alive = True
    for rank, i in enumerate(order):
        alive = alive and TESTS[i]["p"] <= ALPHA / (len(TESTS) - rank)
        TESTS[i]["holm"] = alive
    TESTS.sort(key=lambda r: r["n"])
    def show(r, key):
        v = r[key]
        return f"{100 * v:+.1f} pts" if r["unit"] == "share" else num(v, 4)
    head = ("# Experiment program: results\n\nRules: `prereg.md`. 3,609 production trades, 2017 to 2026; every model and "
            "every choice for a test year uses only the years before it. Test years 2019 to 2026.\n\n## The twelve headline tests\n\n"
            "Positive is better than the baseline. Holds: z at least 1.96 and the same sign on 2024 to 2026.\n\n"
            + table(["#", "Test", "Effect, 2019 to 2026", "z", "2024 to 2026", "Holds", "Passes Holm"],
                    [[r["n"], r["name"], show(r, "effect"), num(r["z"], 2), show(r, "late"), "**yes**" if r["holds"] else "no",
                      "yes" if r["holm"] else "no"] for r in TESTS]))
    (BASE / "results").mkdir(exist_ok=True)
    (BASE / "results" / "results.md").write_text(head + "".join(OUT))
    (BASE / "results" / "tests.json").write_text(json.dumps(TESTS, indent=1, default=float) + "\n")
    print(head + "".join(OUT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
