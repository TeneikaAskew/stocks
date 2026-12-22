"""Indicator study (prereg.md): the scoring, from the committed ledgers alone.

    python3 docs/superpowers/spikes/2026-12-22-indicator-study/score.py
"""
from __future__ import annotations

import json
import math
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")
HERE = Path(__file__).resolve().parent
PROGRAM = HERE.parent / "2026-12-21-experiment-program"
sys.path.insert(0, str(PROGRAM))
import score as s1  # noqa: E402
from score import LATE, YEARS, brier_gain, logit, mean_se, num, pct, per_date_sum, prepare, table, z_of  # noqa: E402

BUILDS = {"study": PROGRAM, "official": PROGRAM / "official-daily"}
KEY = ["symbol", "day", "side"]
FIT_LAST = 2023
GROUPS = [
    ("1 minute", ["rsi_1", "rsi9_1", "stoch_1", "macd_1", "ema9_1", "ema20_1", "ema50_1", "stack_1", "atr_expansion"]),
    ("VWAP", ["vwap", "vwap_live"]),
    ("Volume", ["vol_tod", "vol5_tod", "volcum_tod", "rvol_bar", "rvol_recent"]),
    ("5 minute", ["rsi_5", "ema9_5", "ema20_5", "stack_5", "macd_5"]),
    ("15 minute", ["rsi_15", "ema9_15", "ema20_15", "stack_15", "macd_15"]),
    ("30 minute", ["rsi_30", "ema9_30", "ema20_30", "stack_30", "macd_30"]),
    ("All timeframes", ["aligned_n"])]
READINGS = [r for _, names in GROUPS for r in names]
LABEL = {
    "rsi_1": "RSI 14", "rsi9_1": "RSI 9", "stoch_1": "Stochastic RSI", "macd_1": "MACD histogram", "ema9_1": "Price beyond the 9 EMA",
    "ema20_1": "Price beyond the 20 EMA", "ema50_1": "Price beyond the 50 EMA", "stack_1": "9, 20 and 50 EMA stacked with the trade",
    "atr_expansion": "ATR expansion (5 over 20 bars)", "vwap": "Price beyond VWAP (from 09:30)",
    "vwap_live": "Price beyond VWAP (as the monitor computes it)", "vol_tod": "Last bar's volume against usual for that minute",
    "vol5_tod": "Last five bars' volume against usual", "volcum_tod": "Session volume so far against usual",
    "rvol_bar": "Relative volume, monitor's (mean of 20 bars)", "rvol_recent": "Relative volume, monitor's (median of 20 bars)",
    "aligned_n": "Timeframes aligned with the trade (0 to 4)"}
for _tf in (5, 15, 30):
    LABEL.update({f"rsi_{_tf}": "RSI 14", f"ema9_{_tf}": "Price beyond the 9 EMA", f"ema20_{_tf}": "Price beyond the 20 EMA",
                  f"stack_{_tf}": "9 EMA beyond the 20 EMA", f"macd_{_tf}": "MACD histogram"})
OUTCOMES = {"stopped": "stopped", "reach_t1": "T1 reached", "fwd_30": "next 30 min", "r": "R"}
DISTANCE = ["risk_atr", "t1_dist_atr", "has_t1", "entry_minute"]
FLAGS = {"back_vwap": "Price back through VWAP", "back_ema9": "Price back through the 1 minute 9 EMA",
         "rsi_under_50": "1 minute RSI under 50", "macd_against": "1 minute MACD against the trade",
         "rsi5_under_50": "5 minute RSI under 50", "heavy_against": "A heavy bar against the trade in the last five"}
CHECK_EXTRA = list(FLAGS) + ["rsi_1", "vwap", "ema9_1", "macd_1", "rsi_5", "vol5_tod", "d_rsi_1", "d_vwap"]
CHECK_BASE = ["cur_r", "mae_r", "mfe_r", "risk_atr", "t1_dist_atr", "has_t1"]


def name_of(reading: str) -> str:
    group = next(g for g, names in GROUPS if reading in names)
    return LABEL[reading] if group in ("VWAP", "Volume", "All timeframes") else f"{group}: {LABEL[reading]}"


def read(path: Path) -> pd.DataFrame:
    f = pd.read_csv(path, float_precision="round_trip")
    if "day" in f.columns:
        f["year"] = f["day"].str[:4].astype(int)
    return f


def load(build: str) -> dict:
    base = BUILDS[build]
    t = read(base / "ledgers" / "trades.csv.gz")
    fill = read(HERE / "ledgers" / build / "fill.csv.gz").drop(columns="year")
    f = t.merge(fill, on=KEY, how="inner", validate="1:1")
    f["side_up"] = (f["side"] == "up").astype(float)
    f["is_iwm"], f["is_qqq"] = (f["symbol"] == "IWM").astype(float), (f["symbol"] == "QQQ").astype(float)
    pc = read(base / "ledgers" / "checks.csv.gz")
    ic = read(HERE / "ledgers" / build / "checks.csv.gz").drop(columns="year")
    checks = pc.merge(ic, on=KEY + ["minutes"], how="inner")
    return {"f": f, "checks": checks, "days": read(base / "ledgers" / "days.csv.gz"),
            "paths": read(HERE / "ledgers" / build / "paths.csv.gz"), "before": read(HERE / "ledgers" / build / "before.csv.gz")}


def rank_ic(x: pd.Series, y: pd.Series) -> tuple[float, float, int]:
    ok = x.notna() & y.notna()
    n = int(ok.sum())
    if n < 30 or x[ok].nunique() < 2 or y[ok].nunique() < 2:
        return math.nan, math.nan, n
    ic = float(x[ok].rank().corr(y[ok].rank()))
    return ic, ic * math.sqrt(n - 1), n


def two_sided(z: float) -> float:
    return math.erfc(abs(z) / math.sqrt(2)) if math.isfinite(z) else 1.0


def diff_z(a: pd.Series, b: pd.Series) -> tuple[float, float]:
    a, b = a.dropna(), b.dropna()
    if len(a) < 2 or len(b) < 2:
        return math.nan, math.nan
    d = a.mean() - b.mean()
    se = math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    return float(d), z_of(d, se)


# ─── Part 1 ─────────────────────────────────────────────────────────────────

def part1(f: pd.DataFrame) -> dict:
    fit, hold = f[f["year"] <= FIT_LAST], f[f["year"] > FIT_LAST]
    out = {}
    for r in READINGS:
        for y in OUTCOMES:
            ic_f, z_f, _ = rank_ic(fit[r], fit[y])
            ic_h, z_h, _ = rank_ic(hold[r], hold[y])
            ic_a, _, _ = rank_ic(f[r], f[y])
            yearly = [rank_ic(g[r], g[y])[0] for _, g in f.groupby("year")]
            same = sum(1 for v in yearly if math.isfinite(v) and math.isfinite(ic_a) and v * ic_a > 0)
            out[(r, y)] = {"ic_fit": ic_f, "z_fit": z_f, "ic_hold": ic_h, "z_hold": z_h, "ic_all": ic_a, "years_same": same,
                           "by_ticker": {s: rank_ic(g[r], g[y])[0] for s, g in f.groupby("symbol")},
                           "holds": bool(math.isfinite(z_f) and math.isfinite(z_h) and abs(z_f) >= 1.96 and abs(z_h) >= 1.96
                                         and z_f * z_h > 0)}
    tests = sorted(out, key=lambda k: two_sided(out[k]["z_hold"]))
    alive = True
    for rank, k in enumerate(tests):
        alive = alive and two_sided(out[k]["z_hold"]) <= 0.05 / (len(tests) - rank)
        out[k]["holm"] = alive
    return out


def fifths(f: pd.DataFrame, reading: str) -> list[list]:
    fit = f[f["year"] <= FIT_LAST]
    if f[reading].nunique() <= 6:
        groups = [(f"{v:g}", f[f[reading] == v]) for v in sorted(f[reading].dropna().unique())]
    else:
        cuts = np.unique(np.quantile(fit[reading].dropna(), [0.2, 0.4, 0.6, 0.8]))
        edges = [-np.inf] + list(cuts) + [np.inf]
        groups = [((f"under {edges[i + 1]:.2f}" if i == 0 else (f"{edges[i]:.2f} or more" if i == len(edges) - 2
                                                                else f"{edges[i]:.2f} to {edges[i + 1]:.2f}")),
                   f[(f[reading] >= edges[i]) & (f[reading] < edges[i + 1])]) for i in range(len(edges) - 1)]
    rows = []
    for label, g in groups:
        late = g[g["year"] > FIT_LAST]
        rows.append([label, len(g), pct(g["stopped"].mean()), pct(g["reach_t1"].mean()), pct(g["reach_m1"].mean()),
                     num(g["fwd_30"].mean()), num(g["r"].mean()), f"{pct(late['stopped'].mean())} / {pct(late['reach_t1'].mean())}"])
    return rows


# ─── Part 2 ─────────────────────────────────────────────────────────────────

def walk_prob(f: pd.DataFrame, y: str, columns: list[str]) -> pd.Series:
    parts = []
    for year in YEARS:
        tr, te = f[f["year"] < year], f[f["year"] == year]
        xa, xb = prepare(tr, te, columns)
        parts.append(pd.Series(logit().fit(xa, tr[y].astype(int)).predict_proba(xb)[:, 1], index=te.index))
    return pd.concat(parts)


def gain_of(f: pd.DataFrame, base: pd.Series, model: pd.Series, y: str) -> tuple[float, float, float]:
    t = f.loc[base.index].assign(p_base=base, p_model=model)
    m, se, late = brier_gain(t, "p_base", "p_model", y)
    return m, z_of(m, se), late


def part2(f: pd.DataFrame) -> dict:
    out = {"single": {}, "all": {}}
    for y in ("stopped", "reach_t1", "positive"):
        base = walk_prob(f, y, DISTANCE)
        for r in READINGS:
            out["single"][(r, y)] = gain_of(f, base, walk_prob(f, y, DISTANCE + [r]), y)
        twenty = walk_prob(f, y, s1.FEATURES)
        full = walk_prob(f, y, s1.FEATURES + READINGS)
        only = walk_prob(f, y, READINGS)
        t = f.loc[twenty.index]
        out["all"][y] = {"gain": gain_of(f, twenty, full, y), "auc_20": float(roc_auc_score(t[y], twenty)),
                         "auc_all": float(roc_auc_score(t[y], full)), "auc_indicators_only": float(roc_auc_score(t[y], only)),
                         "auc_distance": float(roc_auc_score(t[y], base))}
    sse_m = sse_b = 0.0
    parts = []
    for year in YEARS:
        tr, te = f[(f["year"] < year) & f["fwd_30"].notna()], f[(f["year"] == year) & f["fwd_30"].notna()]
        xa, xb = prepare(tr, te, s1.FEATURES + READINGS)
        pred = make_pipeline(StandardScaler(), Ridge(alpha=10.0)).fit(xa, tr["fwd_30"]).predict(xb)
        sse_m += float(((te["fwd_30"] - pred) ** 2).sum())
        sse_b += float(((te["fwd_30"] - tr["fwd_30"].mean()) ** 2).sum())
        parts.append(pd.DataFrame({"day": te["day"], "gain": (te["fwd_30"] - tr["fwd_30"].mean()) ** 2 - (te["fwd_30"] - pred) ** 2,
                                   "up": (te["fwd_30"] > 0).astype(int), "pred": pred}))
    t = pd.concat(parts)
    m, se = mean_se(t.groupby("day")["gain"].mean().to_numpy())
    out["fwd"] = {"r2": 1 - sse_m / sse_b, "z": z_of(m, se), "auc_direction": float(roc_auc_score(t["up"], t["pred"]))}
    return out


# ─── Part 4 ─────────────────────────────────────────────────────────────────

def part4(checks: pd.DataFrame) -> dict:
    out = {"flags": {}, "model": {}, "bands": {}}
    for minutes in (5, 10, 15, 30):
        g = checks[checks["minutes"] == minutes]
        for flag in FLAGS:
            on, off = g[g[flag] == 1], g[g[flag] == 0]
            row = {"n": len(g), "share": len(on) / max(len(g), 1), "on": on["stop_first"].mean(), "off": off["stop_first"].mean()}
            for label, lo, hi in (("fit", 2017, FIT_LAST), ("hold", FIT_LAST + 1, 2026)):
                a, b = on[on["year"].between(lo, hi)], off[off["year"].between(lo, hi)]
                row[f"z_{label}"] = diff_z(a["stop_first"], b["stop_first"])[1]
            out["flags"][(minutes, flag)] = row
        parts = []
        for year in YEARS:
            tr, te = g[g["year"] < year], g[g["year"] == year].copy()
            xa, xb = prepare(tr, te, CHECK_BASE)
            te["p_base"] = logit().fit(xa, tr["stop_first"]).predict_proba(xb)[:, 1]
            xa, xb = prepare(tr, te, CHECK_BASE + CHECK_EXTRA)
            te["p_plus"] = logit().fit(xa, tr["stop_first"]).predict_proba(xb)[:, 1]
            xa, xb = prepare(tr, te, CHECK_EXTRA)
            te["p_ind"] = logit().fit(xa, tr["stop_first"]).predict_proba(xb)[:, 1]
            parts.append(te)
        t = pd.concat(parts)
        m, se, late = brier_gain(t, "p_base", "p_plus", "stop_first")
        out["model"][minutes] = {"gain": m, "z": z_of(m, se), "late": late, "auc_base": float(roc_auc_score(t["stop_first"], t["p_base"])),
                                 "auc_plus": float(roc_auc_score(t["stop_first"], t["p_plus"])),
                                 "auc_indicators_only": float(roc_auc_score(t["stop_first"], t["p_ind"]))}
    g = checks[checks["minutes"] == 15]
    for flag in FLAGS:
        rows = []
        for label, lo, hi in (("down 0.25 R or more", -9, -0.25), ("within 0.25 R of the fill", -0.25, 0.25), ("up 0.25 R or more", 0.25, 9)):
            b = g[(g["cur_r"] > lo) & (g["cur_r"] <= hi)]
            on, off = b[b[flag] == 1], b[b[flag] == 0]
            rows.append((label, len(on), on["stop_first"].mean(), len(off), off["stop_first"].mean(), diff_z(on["stop_first"], off["stop_first"])[1]))
        out["bands"][flag] = rows
    return out


# ─── Parts 6 and 7 ──────────────────────────────────────────────────────────

def states(f: pd.DataFrame) -> dict:
    return {
        "1 minute RSI at 80 or more": f["rsi_1"] >= 80, "1 minute RSI at 50 or less": f["rsi_1"] <= 50,
        "5 minute RSI at 70 or more": f["rsi_5"] >= 70, "Price on the wrong side of VWAP": f["vwap"] < 0,
        "Price more than 0.5 ATR beyond VWAP": f["vwap"] > 0.5, "1 minute 9 EMA on the wrong side of the 20": f["ema9_1"] > f["ema20_1"],
        "All four timeframes aligned": f["aligned_n"] == 4, "No timeframe aligned": f["aligned_n"] == 0,
        "Last bar's volume three times usual or more": f["vol_tod"] >= 3, "Last bar's volume half of usual or less": f["vol_tod"] <= 0.5,
        "Stochastic RSI at 95 or more": f["stoch_1"] >= 95, "1 minute MACD against the trade": f["macd_1"] < 0}


def part6(f: pd.DataFrame) -> dict:
    out = {}
    for label, mask in states(f).items():
        row = {"n": int(mask.sum()), "share": float(mask.mean())}
        for y in ("stopped", "reach_t1", "fwd_30", "r"):
            row[y] = (float(f.loc[mask, y].mean()), float(f.loc[~mask, y].mean()))
        for y in ("stopped", "reach_t1"):
            zf = diff_z(f.loc[mask & (f["year"] <= FIT_LAST), y], f.loc[~mask & (f["year"] <= FIT_LAST), y])[1]
            zh = diff_z(f.loc[mask & (f["year"] > FIT_LAST), y], f.loc[~mask & (f["year"] > FIT_LAST), y])[1]
            row[f"z_{y}"] = (zf, zh)
        row["holds"] = any(all(math.isfinite(v) and abs(v) >= 1.96 for v in row[f"z_{y}"]) and row[f"z_{y}"][0] * row[f"z_{y}"][1] > 0
                           for y in ("stopped", "reach_t1"))
        out[label] = row
    return out


def rules(f: pd.DataFrame) -> dict:
    return {
        "Price on the trade's side of VWAP": f["vwap"] > 0, "1 minute EMAs stacked with the trade": f["stack_1"] == 1,
        "1 minute RSI between 50 and 70": (f["rsi_1"] >= 50) & (f["rsi_1"] < 70), "1 minute RSI 70 or more": f["rsi_1"] >= 70,
        "5 minute RSI above 50": f["rsi_5"] > 50, "At least three timeframes aligned": f["aligned_n"] >= 3,
        "Last five bars' volume at least 1.5 times usual": f["vol5_tod"] >= 1.5,
        "MACD with the trade on 1 and 5 minutes": (f["macd_1"] > 0) & (f["macd_5"] > 0)}


def part7(f: pd.DataFrame, days: pd.DataFrame) -> dict:
    out = {}
    for scope in ("all", "IWM", "QQQ", "SPY"):
        g = f if scope == "all" else f[f["symbol"] == scope]
        d = days if scope == "all" else days[days["symbol"] == scope]
        dates = sorted(d[d["year"].isin(YEARS)]["day"].unique())
        late_dates = sorted(d[d["year"].isin(LATE)]["day"].unique())
        test = g[g["year"].isin(YEARS)]
        for label, keep in rules(g).items():
            dropped = test[~keep.loc[test.index]]
            m, se = mean_se(per_date_sum(-dropped["r"], dropped["day"], dates))
            dl = dropped[dropped["year"].isin(LATE)]
            out[(scope, label)] = {"kept": float(keep.mean()), "effect": m, "z": z_of(m, se),
                                   "late": float(per_date_sum(-dl["r"], dl["day"], late_dates).mean()),
                                   "t1_kept": float(g.loc[keep, "reach_t1"].mean()), "t1_dropped": float(g.loc[~keep, "reach_t1"].mean()),
                                   "stop_kept": float(g.loc[keep, "stopped"].mean()), "stop_dropped": float(g.loc[~keep, "stopped"].mean())}
    return out


# ─── Report ─────────────────────────────────────────────────────────────────

def figure(paths: pd.DataFrame) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    colors = {"stopped": "#f47230", "reached T1": "#257de0", "neither": "#00b894"}
    panels = [("price_r", "Price against the fill (stop distances)"), ("rsi_1", "1 minute RSI, toward the trade"),
              ("rsi_5", "5 minute RSI, toward the trade"), ("vwap", "Price beyond VWAP (ATR)"),
              ("ema9_1", "Price beyond the 1 minute 9 EMA (ATR)"), ("vol_tod", "Bar volume against usual for that minute")]
    med = paths.groupby(["outcome", "k"])[[p for p, _ in panels]].median().reset_index()
    plt.rcParams.update({"font.size": 10, "axes.edgecolor": "#cccccc", "axes.labelcolor": "#666666", "xtick.color": "#666666",
                         "ytick.color": "#666666", "text.color": "#191919"})
    fig, axes = plt.subplots(2, 3, figsize=(13.5, 7.2), facecolor="#ffffff")
    for ax, (column, title) in zip(axes.ravel(), panels):
        ends = []
        for name, color in colors.items():
            g = med[med["outcome"] == name]
            ax.plot(g["k"], g[column], color=color, linewidth=2, label=name)
            ends.append([float(g[column].iloc[-1]), name, float(g["k"].iloc[-1])])
        low, high = ax.get_ylim()
        gap = 0.055 * (high - low)                      # keep the end labels from sitting on each other
        ends.sort()
        for i in range(1, len(ends)):
            ends[i][0] = max(ends[i][0], ends[i - 1][0] + gap)
        for y_label, name, x_end in ends:
            ax.annotate(name, (x_end, y_label), xytext=(4, 0), textcoords="offset points", color="#191919", fontsize=8.5, va="center")
        ax.axvline(0, color="#999999", linewidth=1, linestyle=(0, (3, 3)))
        ax.set_title(title, loc="left", fontsize=10.5, color="#191919")
        ax.grid(axis="y", color="#eeeeee", linewidth=1)
        ax.set_axisbelow(True)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        ax.set_xlim(-15, 38)
        ax.set_xticks([-15, -10, -5, 0, 5, 10, 15, 20, 25, 30])
    for ax in axes[1]:
        ax.set_xlabel("Minutes from the fill (dashed line)")
    handles = [plt.Line2D([0], [0], color=c, linewidth=2) for c in colors.values()]
    fig.legend(handles, [f"Trades that {n}" if n != "neither" else "Trades that did neither" for n in colors], loc="upper center",
               ncol=3, frameon=False, bbox_to_anchor=(0.5, 0.955))
    fig.suptitle("Median indicator readings around the fill, by how the trade ended (2017 to 2026, SPY, QQQ, IWM)", x=0.01, ha="left",
                 fontsize=12.5, y=0.995)
    fig.text(0.01, 0.005, "After the fill a reading partly restates where price has gone. The readings before the dashed line are the "
                          "ones known in advance.", fontsize=8.5, color="#666666")
    fig.tight_layout(rect=(0, 0.02, 1, 0.93))
    fig.savefig(HERE / "results" / "paths.png", dpi=200, facecolor="#ffffff")


def main() -> int:
    data = {b: load(b) for b in BUILDS}
    p1 = {b: part1(data[b]["f"]) for b in BUILDS}
    p2 = {b: part2(data[b]["f"]) for b in BUILDS}
    p4 = {b: part4(data[b]["checks"]) for b in BUILDS}
    p6 = {b: part6(data[b]["f"]) for b in BUILDS}
    p7 = {b: part7(data[b]["f"], data[b]["days"]) for b in BUILDS}
    f, a, o = data["study"]["f"], p1["study"], p1["official"]
    out = [f"# Indicator study: results\n\nRules: `prereg.md`. {len(f)} production trades on the study's cards "
           f"({len(data['official']['f'])} on the official-daily cards), 2017 to 2026. Readings are signed toward the trade. A reading "
           "holds for an outcome when its rank correlation is at least 1.96 standard errors from zero on 2017 to 2023 and again, "
           "same sign, on 2024 to 2026, on both builds.\n"]

    held = [(r, y) for r in READINGS for y in OUTCOMES if a[(r, y)]["holds"] and o[(r, y)]["holds"]]
    holm = [k for k in held if a[k]["holm"] and o[k]["holm"]]
    adds = {k for k in held if k[1] in ("stopped", "reach_t1")
            and all(p2[b]["single"][k][1] >= 1.96 and p2[b]["single"][k][2] > 0 for b in BUILDS)}
    out.append(f"\n## Summary of the tests\n\n{len(READINGS)} readings by {len(OUTCOMES)} outcomes = {len(READINGS) * len(OUTCOMES)} tests. "
               f"**Hold on both builds: {len(held)}. Pass Holm on both: {len(holm)}.** Of the ones that hold for stop-outs or T1, "
               f"**{len(adds)} also add to a distance-only model** (walk-forward Brier gain at least 1.96 standard errors, same sign "
               "on 2024 to 2026, both builds).\n")
    body = []
    for r, y in held:
        s = p2["study"]["single"].get((r, y))
        body.append([name_of(r), OUTCOMES[y], f"{a[(r, y)]['ic_fit']:+.3f}", f"{a[(r, y)]['ic_hold']:+.3f}", f"{a[(r, y)]['years_same']} of 10",
                     " / ".join(f"{a[(r, y)]['by_ticker'][t]:+.2f}" for t in ("IWM", "QQQ", "SPY")),
                     "yes" if (r, y) in holm else "no",
                     (f"{num(s[0], 4)} (z {num(s[1], 1)})" if s else "not a yes or no outcome"), "**yes**" if (r, y) in adds else ("no" if s else "")])
    out.append("\nEvery reading and outcome that holds (rank correlation: positive means a higher reading goes with more of the outcome):\n\n"
               + table(["Reading", "Outcome", "Rank correlation 2017 to 2023", "2024 to 2026", "Years with that sign", "IWM / QQQ / SPY",
                        "Passes Holm", "Adds to distance alone (Brier gain)", "Contributes"], body))

    out.append("\n## Part 1. Every reading at the fill\n\nRank correlation with each outcome, 2017 to 2023 then 2024 to 2026. "
               "Bold holds on both builds.\n")
    for group, names in GROUPS:
        body = []
        for r in names:
            row = [LABEL[r]]
            for y in OUTCOMES:
                cell = f"{a[(r, y)]['ic_fit']:+.3f} / {a[(r, y)]['ic_hold']:+.3f}"
                row.append(f"**{cell}**" if (r, y) in held else cell)
            body.append(row)
        out.append(f"\n### {group}\n\n" + table(["Reading", "Stopped", "T1 reached", "Next 30 minutes", "R"], body))
    for r in ("rsi_1", "rsi_5", "rsi_15", "rsi_30", "vwap", "ema20_1", "ema20_5", "ema20_15", "ema20_30", "vol_tod", "vol5_tod",
              "volcum_tod", "macd_5", "aligned_n"):
        out.append(f"\n**{name_of(r)}**, by fifths (cut on 2017 to 2023):\n\n" + table(
            ["Reading", "Trades", "Stopped", "T1 reached", "First mark reached", "Next 30 min (ATR)", "R per trade",
             "2024 to 2026: stopped / T1"], fifths(f, r)))

    s = p2["study"]
    out.append("\n## Part 2. Beyond distance\n\nAll readings added to the program's 20-reading model, walking forward:\n\n")
    body = []
    for y, label in (("stopped", "Stopped at the first stop"), ("reach_t1", "T1 reached before the stop"), ("positive", "R above zero")):
        x, z = s["all"][y], p2["official"]["all"][y]
        body.append([label, f"{x['auc_distance']:.3f}", f"{x['auc_indicators_only']:.3f}", f"{x['auc_20']:.3f}", f"{x['auc_all']:.3f}",
                     f"{num(x['gain'][0], 4)} (z {num(x['gain'][1], 1)})", num(x["gain"][2], 4), f"{num(z['gain'][0], 4)} (z {num(z['gain'][1], 1)})"])
    out.append(table(["Outcome", "AUC, distance only", "AUC, indicators only", "AUC, 20 readings", "AUC, 20 plus all indicators",
                      "Brier gain from adding the indicators", "2024 to 2026", "Official-daily cards"], body))
    out.append(f"\nThe next 30 minutes' move, predicted from every reading: out-of-sample share of variance explained {100 * s['fwd']['r2']:+.2f}% "
               f"(z {num(s['fwd']['z'], 1)}); AUC for its direction {s['fwd']['auc_direction']:.3f}. Official-daily cards: "
               f"{100 * p2['official']['fwd']['r2']:+.2f}%, {p2['official']['fwd']['auc_direction']:.3f}.\n")
    ranked = sorted(READINGS, key=lambda r: -max(s["single"][(r, "stopped")][1], s["single"][(r, "reach_t1")][1]))
    body = [[name_of(r)] + [f"{num(s['single'][(r, y)][0], 4)} (z {num(s['single'][(r, y)][1], 1)})" for y in ("stopped", "reach_t1", "positive")]
            + [f"{num(p2['official']['single'][(r, 'stopped')][1], 1)} / {num(p2['official']['single'][(r, 'reach_t1')][1], 1)}"]
            for r in ranked]
    out.append("\nEach reading added alone to a distance-only model (stop distance, T1 distance, entry time), ranked:\n\n" + table(
        ["Reading", "Stopped: Brier gain", "T1 reached", "R above zero", "Official-daily z (stopped / T1)"], body))

    out.append("\n## Part 3. Timeframes side by side\n\nRank correlation of the same reading on each chart, all years (2024 to 2026 in "
               "brackets):\n\n")
    body = []
    for metric, label in (("rsi", "RSI 14"), ("ema20", "Price beyond the 20 EMA"), ("macd", "MACD histogram")):
        for tf in (1, 5, 15, 30):
            r = f"{metric}_{tf}"
            body.append([label, f"{tf} minute"] + [f"{a[(r, y)]['ic_all']:+.3f} ({a[(r, y)]['ic_hold']:+.3f})" for y in OUTCOMES])
    out.append(table(["Reading", "Chart", "Stopped", "T1 reached", "Next 30 minutes", "R"], body))

    c = p4["study"]
    out.append("\n## Part 4. During the trade\n\nTrades still open with no T1 at the checkpoint. \"Stopped\" is the first stop before T1.\n\n")
    body = []
    for minutes in (5, 10, 15, 30):
        for flag, label in FLAGS.items():
            x = c["flags"][(minutes, flag)]
            body.append([minutes, label, pct(x["share"]), pct(x["on"]), pct(x["off"]), num(x["z_fit"], 1), num(x["z_hold"], 1)])
    out.append(table(["Minutes after the fill", "Warning sign", "Present on", "Stopped when present", "when absent", "z 2017 to 2023",
                      "z 2024 to 2026"], body))
    out.append("\nThe same at 15 minutes, among trades standing at about the same place. If the sign only restates where price is, the "
               "gap disappears:\n\n")
    body = []
    for flag, label in FLAGS.items():
        for band, n_on, on, n_off, off, z in c["bands"][flag]:
            body.append([label, band, n_on, pct(on), n_off, pct(off), num(z, 1)])
    out.append(table(["Warning sign", "Where the trade stands", "Trades with it", "Stopped", "Trades without", "Stopped", "z"], body))
    body = [[m, f"{c['model'][m]['auc_indicators_only']:.3f}", f"{c['model'][m]['auc_base']:.3f}", f"{c['model'][m]['auc_plus']:.3f}",
             f"{num(c['model'][m]['gain'], 4)} (z {num(c['model'][m]['z'], 1)})", num(c["model"][m]["late"], 4),
             f"{num(p4['official']['model'][m]['gain'], 4)} (z {num(p4['official']['model'][m]['z'], 1)})"] for m in (5, 10, 15, 30)]
    out.append("\nAll the warning signs and readings added to the program's in-trade model (where the trade stands, its worst and best so "
               "far, the distances), walking forward:\n\n" + table(
        ["Minutes after the fill", "AUC, indicators only", "AUC, where the trade stands", "AUC, both", "Brier gain from the indicators",
         "2024 to 2026", "Official-daily cards"], body))

    before, paths = data["study"]["before"], data["study"]["paths"]
    cols = ["price_r", "rsi_1", "rsi_5", "vwap", "ema9_1", "macd_1", "vol_tod"]
    med = before.groupby(["event", "minutes_before"])[cols].median()
    body = [[("Before the stop" if e == "stop" else "Before T1"), j, int(((before["event"] == e) & (before["minutes_before"] == j)).sum())]
            + [f"{med.loc[(e, j), c_]:.2f}" for c_ in cols] for e in ("stop", "target") for j in (10, 5, 1)]
    out.append("\n## Part 5. Before the stop and before the target (descriptions)\n\nMedian readings:\n\n" + table(
        ["", "Minutes before", "Trades", "Price against the fill (R)", "1 min RSI", "5 min RSI", "Beyond VWAP (ATR)", "Beyond the 9 EMA (ATR)",
         "MACD (ATR)", "Bar volume against usual"], body))
    pm = paths.groupby(["outcome", "k"])[["price_r", "rsi_1", "rsi_5", "vwap", "ema9_1", "vol_tod"]].median()
    body = [[name, k] + [f"{pm.loc[(name, k), c_]:.2f}" for c_ in ("price_r", "rsi_1", "rsi_5", "vwap", "ema9_1", "vol_tod")]
            for name in ("stopped", "reached T1", "neither") for k in (-15, -10, -5, 0, 5, 10, 15, 30)]
    out.append("\nMedian path by how the trade ended (minute 0 is the last bar before the fill). Chart: `paths.png`.\n\n" + table(
        ["Trade", "Minute", "Price against the fill (R)", "1 min RSI", "5 min RSI", "Beyond VWAP (ATR)", "Beyond the 9 EMA (ATR)",
         "Bar volume against usual"], body))
    figure(paths)

    out.append("\n## Part 6. Abnormal states at the fill\n\nEach state against all other trades. z on 2017 to 2023 / 2024 to 2026.\n\n")
    body = []
    for label, x in p6["study"].items():
        y = p6["official"][label]
        body.append([label, x["n"], pct(x["share"]), f"{pct(x['stopped'][0])} vs {pct(x['stopped'][1])}",
                     f"{num(x['z_stopped'][0], 1)} / {num(x['z_stopped'][1], 1)}", f"{pct(x['reach_t1'][0])} vs {pct(x['reach_t1'][1])}",
                     f"{num(x['z_reach_t1'][0], 1)} / {num(x['z_reach_t1'][1], 1)}", f"{num(x['fwd_30'][0])} vs {num(x['fwd_30'][1])}",
                     f"{num(x['r'][0])} vs {num(x['r'][1])}", "**yes**" if (x["holds"] and y["holds"]) else "no"])
    out.append(table(["State", "Trades", "Share", "Stopped: state vs rest", "z", "T1 reached: state vs rest", "z", "Next 30 min (ATR)",
                      "R per trade", "Holds on both builds"], body))

    out.append("\n## Part 7. As rules\n\nTrade only when the statement is true. R per day against production on 2019 to 2026.\n\n")
    body = []
    for scope in ("all", "IWM", "QQQ", "SPY"):
        for label in rules(f):
            x, y = p7["study"][(scope, label)], p7["official"][(scope, label)]
            holds = all(v["z"] >= 1.96 and v["late"] > 0 for v in (x, y))
            body.append([scope, label, pct(x["kept"]), f"{pct(x['t1_kept'])} / {pct(x['t1_dropped'])}",
                         f"{pct(x['stop_kept'])} / {pct(x['stop_dropped'])}", f"{num(x['effect'])} (z {num(x['z'], 1)})", num(x["late"]),
                         f"{num(y['effect'])} (z {num(y['z'], 1)})", "**yes**" if holds else "no"])
    out.append(table(["Ticker", "Trade only when", "Trades kept", "T1: kept / dropped", "Stopped: kept / dropped",
                      "R per day against production", "2024 to 2026", "Official-daily cards", "Holds"], body))
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "results.md").write_text("".join(out))
    summary = {"held": [list(k) for k in held], "holm": [list(k) for k in holm], "adds": [list(k) for k in sorted(adds)]}
    (HERE / "results" / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    print("".join(out)[:6000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
