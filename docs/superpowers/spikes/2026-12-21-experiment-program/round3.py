"""Experiment program, round three (prereg.md): how far the day runs. Run after score.py and score2.py.

    python3 docs/superpowers/spikes/2026-12-21-experiment-program/round3.py build --maps <maps dir> --bars-dir <bars dir> --vix <vix_daily.csv>
    python3 docs/superpowers/spikes/2026-12-21-experiment-program/round3.py score
"""
from __future__ import annotations

import argparse
import gzip
import json
import math
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

import score as s1
from score import FEATURES, LATE, YEARS, bands, brier_gain, load, logit, mean_se, num, pct, prepare, table, welch, z_of

HERE = Path(__file__).resolve().parent
OUT: list[str] = []
AT_OPEN = ["gap_atr", "abs_gap_atr", "pre_range_atr", "open_pos", "prior_range_atr", "vix_prev", "dow_mon", "dow_fri",
           "is_iwm", "is_qqq"]
AT_0935 = AT_OPEN + ["first5_range_atr", "first5_move_abs_atr", "rvol5"]


def run_symbol(args: tuple) -> pd.DataFrame:
    import follow
    from follow import rules, sim2, trades
    symbol, maps_path, bars_dir = args
    days = trades.read_maps(Path(maps_path) / f"maps-{symbol}.jsonl")[symbol]
    wanted = sorted(d for d in days if "2017-01-03" <= d <= "2026-12-07" and trades.map_status(days[d]) == trades.MAP_OK)
    sessions = trades.sessions_by_day(
        trades.read_symbol_bars(bars_dir, symbol, months=sorted({d[:7] for d in wanted})), wanted)
    _pre, cumulative = sim2.volume_tables(bars_dir, symbol)
    first5 = cumulative[4]
    rows, previous = [], None
    for day in wanted:
        if day not in sessions:
            previous = None
            continue
        record = days[day]
        touched, _flagged = trades.touch_columns(sessions[day], follow.TOUCH)
        bars = rules.SideBars.from_frame(touched)
        atr, open_ = float(record["atr"]), float(bars.open[0])
        high, low = float(bars.touch_high.max()), float(bars.touch_low.min())
        pc, ph, pl = record.get("prior_close"), record.get("pre_high"), record.get("pre_low")
        has_pre = ph is not None and pl is not None and float(ph) > float(pl)
        rows.append({
            "symbol": symbol, "day": day,
            "gap_atr": ((open_ - float(pc)) / atr if pc is not None else np.nan),
            "pre_range_atr": ((float(ph) - float(pl)) / atr if has_pre else np.nan),
            "open_pos": ((open_ - float(pl)) / (float(ph) - float(pl)) if has_pre else np.nan),
            "prior_range_atr": (previous / atr if previous is not None else np.nan),
            "first5_range_atr": float(bars.touch_high[:5].max() - bars.touch_low[:5].min()) / atr,
            "first5_move_atr": (float(bars.close[4]) - open_) / atr,
            "rvol5": sim2.relative(first5, day),
            "up_atr": (high - open_) / atr, "down_atr": (open_ - low) / atr, "range_atr": (high - low) / atr})
        previous = high - low
    return pd.DataFrame(rows)


def build(a) -> int:
    sys.path.insert(0, str(HERE.parent / "2026-12-21-follow-through"))
    with Pool(3) as pool:
        frame = pd.concat(pool.map(run_symbol, [(s, a.maps, a.bars_dir) for s in ("IWM", "QQQ", "SPY")]), ignore_index=True)
    vix = pd.read_csv(a.vix, usecols=["date", "close"]).sort_values("date")
    vix["vix_prev"] = vix["close"].shift(1)
    frame = frame.merge(vix[["date", "vix_prev"]].rename(columns={"date": "day"}), on="day", how="left")
    with open(HERE / "ledgers" / "daylevel.csv.gz", "wb") as handle:
        with gzip.GzipFile(filename="", mode="wb", fileobj=handle, mtime=0) as zipped:
            zipped.write(frame.to_csv(index=False, float_format="%.7g").encode())
    print(f"daylevel: {len(frame)} rows")
    return 0


def day_frame() -> pd.DataFrame:
    f = load("daylevel")
    f["abs_gap_atr"] = f["gap_atr"].abs()
    f["first5_move_abs_atr"] = f["first5_move_atr"].abs()
    dow = pd.to_datetime(f["day"]).dt.dayofweek
    f["dow_mon"], f["dow_fri"] = (dow == 0).astype(float), (dow == 4).astype(float)
    f["is_iwm"], f["is_qqq"] = (f["symbol"] == "IWM").astype(float), (f["symbol"] == "QQQ").astype(float)
    f["big_range"] = (f["range_atr"] >= 1.0).astype(int)
    f["up_half"], f["down_half"] = (f["up_atr"] >= 0.5).astype(int), (f["down_atr"] >= 0.5).astype(int)
    return f


def walk(f: pd.DataFrame, y: str, columns: list[str]) -> pd.DataFrame:
    parts = []
    for year in YEARS:
        tr, te = f[f["year"] < year], f[f["year"] == year].copy()
        xa, xb = prepare(tr, te, columns)
        te["p"] = logit().fit(xa, tr[y].astype(int)).predict_proba(xb)[:, 1]
        te["p_base"] = tr[y].mean()
        parts.append(te)
    return pd.concat(parts)


def d1(f: pd.DataFrame) -> None:
    OUT.append("\n## D1. How far the day runs, known in advance\n\n"
               f"{len(f)} ticker-days. Median range {f['range_atr'].median():.2f} ATR; median travel above the open "
               f"{f['up_atr'].median():.2f}, below {f['down_atr'].median():.2f}.\n\n")
    body, shown = [], None
    for y, label, columns, when, number in (
            ("big_range", "Range of 1 ATR or more", AT_OPEN, "09:30", 19), ("big_range", "Range of 1 ATR or more", AT_0935, "09:35", 20),
            ("up_half", "0.5 ATR or more above the open", AT_OPEN, "09:30", 21), ("down_half", "0.5 ATR or more below the open", AT_OPEN, "09:30", None),
            ("up_half", "0.5 ATR or more above the open", AT_0935, "09:35", None), ("down_half", "0.5 ATR or more below the open", AT_0935, "09:35", None)):
        t = walk(f, y, columns)
        m, se, lt = brier_gain(t, "p_base", "p", y)
        body.append([label, when, pct(t[y].mean()), f"{roc_auc_score(t[y], t['p']):.3f}", f"{((t['p_base'] - t[y]) ** 2).mean():.4f}",
                     f"{((t['p'] - t[y]) ** 2).mean():.4f}", f"{num(m, 4)} (z {num(z_of(m, se), 1)})", num(lt, 4)])
        if number:
            s1.test(number, f"D1 {label.lower()}, inputs at {when} (Brier gain)", m, se, lt, "Brier")
        if number == 19:
            shown = t
    OUT.append(table(["Outcome", "Inputs known at", "Base rate", "AUC", "Brier, base rate", "Brier, model", "Gain", "Gain 2024 to 2026"], body))
    late = shown[shown["year"].isin(LATE)]
    OUT.append("\nRange of 1 ATR or more, inputs at the open, by fifths of the prediction, 2024 to 2026:\n\n"
               + table(["Predicted band", "Ticker-days", "Mean predicted", "Actual", "Actual less predicted (points)"], bands(late, "p", "big_range")))
    xa, _ = prepare(f, f, AT_OPEN)
    model = logit().fit(xa, f["big_range"])
    names = AT_OPEN + [f"{c}_missing" for c in AT_OPEN if f[c].isna().any()]
    OUT.append("\nLargest standardised weights, range of 1 ATR or more, all years (a description): "
               + ", ".join(f"{k} {v:+.2f}" for k, v in sorted(zip(names, model[-1].coef_[0]), key=lambda kv: -abs(kv[1]))[:6]) + ".\n")
    q = pd.qcut(f["pre_range_atr"], 5)
    body = [[f"{g['pre_range_atr'].min():.2f} to {g['pre_range_atr'].max():.2f}", len(g), f"{g['range_atr'].median():.2f}",
             pct(g["big_range"].mean()), f"{g['up_atr'].median():.2f}", f"{g['down_atr'].median():.2f}"] for _, g in f.groupby(q, observed=True)]
    OUT.append("\nThe plain reading, all years: the day's run by the size of the premarket range:\n\n" + table(
        ["Premarket range (ATR)", "Ticker-days", "Median session range (ATR)", "Range of 1 ATR or more", "Median travel above the open",
         "below"], body))
    q = pd.qcut(f["vix_prev"], 5)
    body = [[f"{g['vix_prev'].min():.1f} to {g['vix_prev'].max():.1f}", len(g), f"{g['range_atr'].median():.2f}", pct(g["big_range"].mean())]
            for _, g in f.groupby(q, observed=True)]
    OUT.append("\nBy the prior day's VIX close:\n\n" + table(["VIX", "Ticker-days", "Median session range (ATR)", "Range of 1 ATR or more"], body))


def d2(days: pd.DataFrame) -> None:
    base = HERE.parent / "2026-12-21-follow-through" / "ledgers"
    f = pd.concat([pd.read_csv(base / part / "touches.csv.gz", usecols=["symbol", "day", "side", "level", "distance_atr", "touched"])
                   for part in ("fit", "holdout")], ignore_index=True)
    f = f.merge(days[["symbol", "day", "gap_atr", "pre_range_atr", "open_pos", "prior_range_atr", "vix_prev"]], on=["symbol", "day"], how="left")
    f["year"] = f["day"].str[:4].astype(int)
    sign = np.where(f["side"] == "up", 1.0, -1.0)
    f["x"] = np.log(f["distance_atr"].clip(lower=1e-4))
    f["gap_toward"] = f["gap_atr"] * sign
    f["open_toward"] = np.where(sign == 1, f["open_pos"], 1 - f["open_pos"])
    f["side_up"] = (sign == 1).astype(float)
    cols = ["x", "gap_toward", "open_toward", "pre_range_atr", "prior_range_atr", "vix_prev", "side_up"]
    parts = []
    for year in YEARS:
        tr, te = f[f["year"] < year], f[f["year"] == year].copy()
        te["p_dist"] = logit().fit(tr[["x"]].to_numpy(), tr["touched"]).predict_proba(te[["x"]].to_numpy())[:, 1]
        xa, xb = prepare(tr, te, cols)
        te["p_ctx"] = logit().fit(xa, tr["touched"]).predict_proba(xb)[:, 1]
        parts.append(te)
    t = pd.concat(parts)
    m, se, lt = brier_gain(t, "p_dist", "p_ctx", "touched")
    s1.test(22, "D2 from the open: distance with the day's context against distance alone (Brier gain)", m, se, lt, "Brier")
    late = t[t["year"].isin(LATE)]
    OUT.append("\n## D2. From the open, with the day's context\n\n" + table(
        ["Predictor of a level touched by the close", "Brier 2019 to 2026", "Brier 2024 to 2026", "AUC", "Gain over distance alone"],
        [["Distance from the open alone", f"{((t['p_dist'] - t['touched']) ** 2).mean():.4f}", f"{((late['p_dist'] - late['touched']) ** 2).mean():.4f}",
          f"{roc_auc_score(t['touched'], t['p_dist']):.3f}", ""],
         ["Distance, gap toward the level, open's place in the premarket range, premarket range, prior range, VIX",
          f"{((t['p_ctx'] - t['touched']) ** 2).mean():.4f}", f"{((late['p_ctx'] - late['touched']) ** 2).mean():.4f}",
          f"{roc_auc_score(t['touched'], t['p_ctx']):.3f}", f"{num(m, 4)} (z {num(z_of(m, se), 1)}); 2024 to 2026 {num(lt, 4)}"]]))
    OUT.append("\nCalibration of the context model on 2024 to 2026:\n\n" + table(
        ["Predicted band", "Level-days", "Mean predicted", "Actual", "Actual less predicted (points)"], bands(late, "p_ctx", "touched", 8)))


def d3(trades: pd.DataFrame, levels: pd.DataFrame) -> None:
    f = trades.copy()
    f["side_up"] = (f["side"] == "up").astype(float)
    f["is_iwm"], f["is_qqq"] = (f["symbol"] == "IWM").astype(float), (f["symbol"] == "QQQ").astype(float)
    f["runner"] = (f["r"] >= 2).astype(int)
    for label in ("M075", "M100"):
        got = levels[levels["level"] == label][["symbol", "day", "side", "reached"]].rename(columns={"reached": f"reach_{label}"})
        f = f.merge(got, on=["symbol", "day", "side"], how="left")
    body, kept = [], None
    for y, label in (("runner", "Ends at 2 R or better"), ("reach_M075", "0.75 ATR mark reached before the stop"),
                     ("reach_M100", "1.00 ATR mark reached before the stop")):
        t = walk(f[f[y].notna()], y, FEATURES)
        m, se, lt = brier_gain(t, "p_base", "p", y)
        body.append([label, pct(t[y].mean()), f"{roc_auc_score(t[y], t['p']):.3f}", f"{num(m, 4)} (z {num(z_of(m, se), 1)})", num(lt, 4)])
        if y == "runner":
            kept = t
            s1.test(23, "D3 runner model: ends at 2 R or better (Brier gain)", m, se, lt, "Brier")
    OUT.append("\n## D3. Runners: can the trades that run be known at the entry?\n\n"
               + table(["Outcome", "Base rate", "AUC", "Brier gain over the base rate", "Gain 2024 to 2026"], body))
    kept = kept.copy()
    kept["third"] = kept.groupby("year")["p"].transform(lambda s: pd.qcut(s, 3, labels=["least likely", "middle", "most likely"]))
    body = [[str(k), len(g), pct(g["p"].mean()), pct(g["runner"].mean()), pct(g["stopped"].mean()), num(g["r"].mean()), num(g["atr_move"].mean())]
            for k, g in kept.groupby("third", observed=True)]
    OUT.append("\nTest-year trades by the model's rating (thirds within each year):\n\n" + table(
        ["Rated", "Trades", "Predicted runners", "Actual runners", "Stopped", "R per trade", "ATR per trade"], body))
    hi, lo = kept[kept["third"] == "most likely"], kept[kept["third"] == "least likely"]
    d, se = welch(hi["atr_move"], lo["atr_move"])
    late = kept[kept["year"].isin(LATE)]
    lt = late[late["third"] == "most likely"]["atr_move"].mean() - late[late["third"] == "least likely"]["atr_move"].mean()
    s1.test(24, "D3 advice: ATR per trade, most-likely third less least-likely third", d, se, lt, "ATR per trade")
    OUT.append(f"\nMost likely less least likely, ATR per trade: {num(d)} (z {num(z_of(d, se), 1)}); 2024 to 2026 {num(lt)}.\n")


def score(_a) -> int:
    days = day_frame()
    d1(days)
    d2(days)
    d3(load("trades"), load("levels"))
    tests = [t for t in json.loads((HERE / "results" / "tests-all.json").read_text()) if t["n"] <= 18] + s1.TESTS
    order = sorted(range(len(tests)), key=lambda i: tests[i]["p"])
    alive = True
    for rank, i in enumerate(order):
        alive = alive and tests[i]["p"] <= 0.05 / (len(tests) - rank)
        tests[i]["holm"] = alive
    tests.sort(key=lambda r: r["n"])

    def show(r, key):
        v = r[key]
        return f"{100 * v:+.1f} pts" if r["unit"] == "share" else num(v, 4)
    head = ("# Experiment program, round three: results\n\nRules: `prereg.md`, \"Round three\". Holm is over all twenty-four "
            "headline tests of the three rounds.\n\n## All twenty-four headline tests\n\n"
            + table(["#", "Test", "Effect, 2019 to 2026", "z", "2024 to 2026", "Holds", "Passes Holm (24 tests)"],
                    [[r["n"], r["name"], show(r, "effect"), num(r["z"], 2), show(r, "late"), "**yes**" if r["holds"] else "no",
                      "yes" if r["holm"] else "no"] for r in tests]))
    (HERE / "results" / "results-round-three.md").write_text(head + "".join(OUT))
    (HERE / "results" / "tests-final.json").write_text(json.dumps(tests, indent=1, default=float) + "\n")
    print(head + "".join(OUT))
    return 0


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build")
    for name in ("maps", "bars-dir", "vix"):
        b.add_argument(f"--{name}", required=True)
    sub.add_parser("score")
    a = p.parse_args()
    raise SystemExit({"build": build, "score": score}[a.command](a))
