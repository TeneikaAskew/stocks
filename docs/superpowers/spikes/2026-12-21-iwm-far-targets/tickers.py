"""IWM's far targets and up side, and the same rules on QQQ and SPY (prereg.md).

    D=docs/superpowers/spikes/2026-12-21-iwm-far-targets
    python3 $D/tickers.py build --maps <maps dir> --bars-dir <bars dir> --out $D/ledgers/study
    python3 $D/tickers.py build --maps <official-daily maps dir> --bars-dir <bars dir> --out $D/ledgers/official
    python3 $D/tickers.py score
"""
from __future__ import annotations

import argparse
import gzip
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
PROGRAM = HERE.parent / "2026-12-21-experiment-program"
sys.path.insert(0, str(HERE.parent / "2026-12-21-follow-through"))
sys.path.insert(0, str(PROGRAM))

SYMBOLS = ("IWM", "QQQ", "SPY")
KEY = ["symbol", "day", "side"]
YEARS = list(range(2019, 2027))
LATE = (2024, 2025, 2026)
FAR = 0.60
BUILDS = {"study": (PROGRAM, PROGRAM.parent / "2026-12-21-follow-through" / "ledgers"),
          "official": (PROGRAM / "official-daily", PROGRAM / "official-daily" / "follow")}
RULES = {
    "F1": "No trade when T1 is far", "F2": "T1 far: add the 0.50 ATR mark to the ladder", "F3": "T1 far: leave at the 0.50 ATR mark",
    "U1": "Up side: no trade", "U2": "Up side: leave at T1", "U3": "Up side: leave at the first quarter mark", "U4": "Up side: stop at 0.20 ATR",
    "D1": "Down side: no trade", "D2": "Down side: leave at T1", "D3": "Down side: leave at the first quarter mark", "D4": "Down side: stop at 0.20 ATR",
    "C1": "F2 and U2 together",
    "X1": "Only when at least one other index agrees", "X2": "Only when both other indexes agree", "X3": "No trade when an index is against it",
    "G1": "Only with the gap", "G2": "Only against the gap", "V1": "Only when VIX is under 15", "V2": "Only when VIX is 20 or more",
    "O1": "Only when the first five minutes went the trade's way", "O2": "Only when they did not"}


def build(a) -> int:
    import follow
    from follow import rules, sim2, trades
    maps, bars, flags = {}, {}, {}
    for symbol in SYMBOLS:
        days = trades.read_maps(Path(a.maps) / f"maps-{symbol}.jsonl")[symbol]
        ok = sorted(d for d in days if "2017-01-03" <= d <= "2026-12-07" and trades.map_status(days[d]) == trades.MAP_OK)
        sessions = trades.sessions_by_day(trades.read_symbol_bars(a.bars_dir, symbol, months=sorted({d[:7] for d in ok})), ok)
        maps[symbol] = {d: days[d] for d in ok if d in sessions}
        bars[symbol], flags[symbol] = {}, {}
        for d in maps[symbol]:
            touched, flagged = trades.touch_columns(sessions[d], follow.TOUCH)
            bars[symbol][d], flags[symbol][d] = rules.SideBars.from_frame(touched), flagged
        print(f"{symbol}: {len(maps[symbol])} sessions loaded", flush=True)
    rows = []
    for symbol in SYMBOLS:
        for day, record in maps[symbol].items():
            b = bars[symbol][day]
            atr = float(record["atr"])
            frames = {lv["name"]: lv.get("timeframe") for lv in record.get("levels", [])}
            for side, sign, name, opposite in (("CALL", 1, "up", "PUT"), ("PUT", -1, "down", "CALL")):
                row = trades.run_side(b, side, record, follow.BASE_CHOICES, follow.TOUCH, flags[symbol][day])
                if not row["traded"]:
                    continue
                card = record["sides"][side]
                trigger = float(card["trigger"])
                fb, fill, stop = int(row["confirm_bar"]) + 1, float(row["fill"]), float(row["stop"])
                listed = [(float(t["price"]), t.get("name")) for t in (card.get("targets") or [])[:3]]
                ahead = [(p, n) for p, n in listed if sign * (p - fill) > 0]
                brief = [p for p, _ in ahead]
                mark = trigger + sign * 0.50 * atr
                r_f2 = np.nan
                if brief and sign * (mark - fill) > 0 and sign * (brief[0] - mark) > 0:
                    r_f2 = sim2.walk(b, side, fb, fill, stop, [mark] + brief, ratchet=True)[0]
                minute = int(b.minute[fb])
                agree = against = 0
                for other in SYMBOLS:
                    if other == symbol or day not in maps[other]:
                        continue
                    ob, osides = bars[other][day], maps[other][day]["sides"]
                    i = int(np.searchsorted(ob.minute, minute, side="left")) - 1
                    if i < 0:
                        continue
                    last = float(ob.close[i])
                    same, opp = osides[side].get("trigger"), osides[opposite].get("trigger")
                    agree += int(same is not None and math.isfinite(float(same)) and sign * (last - float(same)) > 0)
                    against += int(opp is not None and math.isfinite(float(opp)) and sign * (last - float(opp)) < 0)
                rows.append({"symbol": symbol, "day": day, "side": name, "r_f2": r_f2,
                             "t1_name": ahead[0][1] if ahead else None,
                             "t1_timeframe": frames.get(ahead[0][1]) if ahead else None,
                             "agree_n": agree, "against_n": against})
    frame = pd.DataFrame(rows)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "extra.csv.gz", "wb") as handle:
        with gzip.GzipFile(filename="", mode="wb", fileobj=handle, mtime=0) as zipped:
            zipped.write(frame.to_csv(index=False, float_format="%.7g").encode())
    print(f"extra: {len(frame)} rows")
    return 0


# ─── scoring ────────────────────────────────────────────────────────────────

def mean_se(v) -> tuple[float, float]:
    v = np.asarray(v, dtype=float)
    return (float(v.mean()), float(v.std(ddof=1) / math.sqrt(len(v)))) if len(v) > 1 else (math.nan, math.nan)


def z_of(m, se) -> float:
    return m / se if se and math.isfinite(se) and se > 0 else math.nan


def upper(z) -> float:
    return 0.5 * math.erfc(z / math.sqrt(2)) if math.isfinite(z) else 1.0


def per_date(values, days, dates) -> np.ndarray:
    return pd.Series(np.asarray(values, dtype=float)).groupby(np.asarray(days)).sum().reindex(dates, fill_value=0.0).to_numpy()


def table(header, body) -> str:
    return "\n".join(["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
                     + ["| " + " | ".join(str(c) for c in r) + " |" for r in body]) + "\n"


def num(x, d=3) -> str:
    return "n/a" if x is None or not math.isfinite(x) else f"{x:+.{d}f}"


def pct(x) -> str:
    return "n/a" if x is None or not math.isfinite(x) else f"{100 * x:.1f}%"


def load(build_name: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    base, follow_dir = BUILDS[build_name]
    read = lambda p, **k: pd.read_csv(p, float_precision="round_trip", **k)  # noqa: E731
    t = read(base / "ledgers" / "trades.csv.gz")
    days = read(base / "ledgers" / "days.csv.gz")
    lv = read(base / "ledgers" / "levels.csv.gz")
    m050 = lv[lv["level"] == "M050"][KEY + ["r_out"]].rename(columns={"r_out": "r_m050"})
    fol = pd.concat([read(follow_dir / part / "trades.csv.gz", usecols=KEY + ["out_t1", "out_q1"]) for part in ("fit", "holdout")])
    day = read(base / "ledgers" / "daylevel.csv.gz", usecols=["symbol", "day", "first5_move_atr"])
    extra = read(HERE / "ledgers" / build_name / "extra.csv.gz")
    t = (t.merge(m050, on=KEY, how="left").merge(fol, on=KEY, how="left", validate="1:1")
          .merge(day, on=["symbol", "day"], how="left").merge(extra, on=KEY, how="left", validate="1:1"))
    for frame in (t, days):
        frame["year"] = frame["day"].str[:4].astype(int)
    sign = np.where(t["side"] == "up", 1.0, -1.0)
    up, down = t["side"] == "up", t["side"] == "down"
    far = (t["has_t1"] == 1) & (t["t1_dist_atr"] > FAR)
    t["far"] = far
    r = t["r"]
    k020 = t["atr_k020"] / t["risk_atr"]
    f2 = np.where(far & t["r_f2"].notna(), t["r_f2"], r)
    drive = sign * t["first5_move_atr"]
    rule = {
        "F1": np.where(far, 0.0, r), "F2": f2, "F3": np.where(far & t["r_m050"].notna(), t["r_m050"], r),
        "U1": np.where(up, 0.0, r), "U2": np.where(up, t["out_t1"], r), "U3": np.where(up, t["out_q1"], r), "U4": np.where(up, k020, r),
        "D1": np.where(down, 0.0, r), "D2": np.where(down, t["out_t1"], r), "D3": np.where(down, t["out_q1"], r), "D4": np.where(down, k020, r),
        "C1": np.where(up, t["out_t1"], f2),
        "X1": np.where(t["agree_n"] >= 1, r, 0.0), "X2": np.where(t["agree_n"] >= 2, r, 0.0), "X3": np.where(t["against_n"] >= 1, 0.0, r),
        "G1": np.where(t["gap_dir_atr"] > 0, r, 0.0), "G2": np.where(t["gap_dir_atr"] <= 0, r, 0.0),
        "V1": np.where(t["vix_prev"] < 15, r, 0.0), "V2": np.where(t["vix_prev"] >= 20, r, 0.0),
        "O1": np.where(drive > 0, r, 0.0), "O2": np.where(drive <= 0, r, 0.0)}
    for name, values in rule.items():
        t[f"rule_{name}"] = values
    return t, days


def ticker_tests(t: pd.DataFrame, days: pd.DataFrame, symbol: str) -> dict:
    g, d = t[t["symbol"] == symbol], days[days["symbol"] == symbol]
    by_year = {y: sorted(d[d["year"] == y]["day"].unique()) for y in range(2017, 2027)}
    out = {}

    def stat(column_for_year) -> dict:
        diffs, late = [], []
        for year in YEARS:
            te = g[g["year"] == year]
            column = column_for_year(year)
            dd = per_date(te[column] - te["r"], te["day"], by_year[year]) if column != "r" else np.zeros(len(by_year[year]))
            diffs.append(dd)
            if year in LATE:
                late.append(dd)
        m, se = mean_se(np.concatenate(diffs))
        return {"effect": m, "se": se, "z": z_of(m, se), "late": float(np.concatenate(late).mean()),
                "ahead": sum(1 for x in diffs if x.mean() > 0)}

    for name in RULES:
        out[name] = stat(lambda year, name=name: f"rule_{name}")
        changed = g[(g[f"rule_{name}"] - g["r"]).abs() > 1e-12]
        out[name]["changed"] = len(changed)
        out[name]["atr"] = float(((g[f"rule_{name}"] - g["r"]) * g["risk_atr"])[g["year"].isin(YEARS)].sum()
                                 / sum(len(by_year[y]) for y in YEARS))
    picks = {}

    def choose(year: int) -> str:
        tr = g[g["year"] < year]
        best = max(["r"] + [f"rule_{n}" for n in RULES], key=lambda c: tr[c].sum())
        picks[year] = "production" if best == "r" else best[5:]
        return best
    out["walk"] = stat(choose)
    out["walk"]["picks"] = picks
    return out


def score(_a) -> int:
    data = {b: load(b) for b in BUILDS}
    got = {b: {s: ticker_tests(*data[b], s) for s in SYMBOLS} for b in BUILDS}
    out = ["# IWM's far targets and up side, and the same rules on QQQ and SPY: results\n\nRules: `prereg.md`. Test years 2019 to "
           "2026. R per day against production on that ticker; positive is better. A rule holds only when, on both builds of "
           "the cards, z is at least 1.96 and 2024 to 2026 has the same sign.\n"]
    verdicts = []
    for symbol in SYMBOLS:
        tests = []
        for b in BUILDS:
            rows = [(n, got[b][symbol][n]) for n in list(RULES) + ["walk"]]
            order = sorted(range(len(rows)), key=lambda i: upper(rows[i][1]["z"]))
            alive = True
            for rank, i in enumerate(order):
                alive = alive and upper(rows[i][1]["z"]) <= 0.05 / (len(rows) - rank)
                rows[i][1]["holm"] = alive
        body = []
        for name in list(RULES) + ["walk"]:
            x, y = got["study"][symbol][name], got["official"][symbol][name]
            holds = all(math.isfinite(v["z"]) and v["z"] >= 1.96 and v["late"] > 0 for v in (x, y))
            verdicts.append((symbol, name, holds, x["holm"] and y["holm"]))
            label = "Walk-forward choice among all of them" if name == "walk" else f"{name}: {RULES[name]}"
            body.append([label, x.get("changed", ""), f"{num(x['effect'])} (z {num(x['z'], 1)})", num(x["late"]), f"{x['ahead']} of 8",
                         num(x.get("atr", math.nan), 4) if name != "walk" else "",
                         f"{num(y['effect'])} (z {num(y['z'], 1)})", num(y["late"]), f"{y['ahead']} of 8",
                         "**yes**" if holds else "no", "yes" if (x["holm"] and y["holm"]) else "no"])
        t = data["study"][0]
        g = t[(t["symbol"] == symbol) & t["year"].isin(YEARS)]
        d = data["study"][1]
        n_dates = d[(d["symbol"] == symbol) & d["year"].isin(YEARS)]["day"].nunique()
        out.append(f"\n## {symbol}\n\nProduction on the test years: {len(g)} trades, {num(g['r'].sum() / n_dates)} R per day.\n\n" + table(
            ["Rule", "Trades changed (all years)", "Study cards: R per day against production", "2024 to 2026", "Years ahead",
             "ATR per day", "Official-daily cards", "2024 to 2026", "Years ahead", "Holds on both", "Passes Holm on both"], body))
        out.append("\nWalk-forward picks by year (study cards): "
                   + ", ".join(f"{y} {p}" for y, p in got["study"][symbol]["walk"]["picks"].items()) + ".\n")
    held = [(s, n) for s, n, h, _ in verdicts if h]
    out.insert(1, f"\n**Rules that hold on both builds:** {', '.join(f'{s} {n}' for s, n in held) if held else 'none'}. "
                  f"**Pass Holm on both:** {', '.join(f'{s} {n}' for s, n, _, hm in verdicts if hm) or 'none'}.\n")

    t = data["study"][0]
    # The leads by year, and what was visible early
    far = t[t["far"]]
    body = []
    for year in range(2017, 2027):
        a, b = far[(far["year"] == year) & (far["symbol"] == "IWM")], far[(far["year"] == year) & (far["symbol"] != "IWM")]
        iw = t[(t["year"] == year) & (t["symbol"] == "IWM")]
        pa, pb = far[(far["year"] < year) & (far["symbol"] == "IWM")], far[(far["year"] < year) & (far["symbol"] != "IWM")]
        pi = t[(t["year"] < year) & (t["symbol"] == "IWM")]
        body.append([year, f"{len(a)}: {pct(a['reach_t1'].mean())}", f"{len(b)}: {pct(b['reach_t1'].mean())}",
                     (f"{pct(pa['reach_t1'].mean())} / {pct(pb['reach_t1'].mean())}" if len(pa) else "n/a"),
                     num(iw[iw["side"] == "up"]["r"].mean()), num(iw[iw["side"] == "down"]["r"].mean()),
                     (f"{num(pi[pi['side'] == 'up']['r'].mean())} / {num(pi[pi['side'] == 'down']['r'].mean())}" if len(pi) else "n/a")])
    out.append("\n## The two IWM leads, year by year (study cards)\n\n" + table(
        ["Year", "IWM far T1s: reached", "QQQ and SPY far T1s: reached", "Seen in earlier years (IWM / others)",
         "IWM up side, R per trade", "IWM down side", "Seen in earlier years (up / down)"], body))
    years_far = sum(1 for y in range(2017, 2027)
                    if far[(far["year"] == y) & (far["symbol"] == "IWM")]["reach_t1"].mean()
                    < far[(far["year"] == y) & (far["symbol"] != "IWM")]["reach_t1"].mean())
    years_up = sum(1 for y in range(2017, 2027)
                   if t[(t["year"] == y) & (t["symbol"] == "IWM") & (t["side"] == "up")]["r"].mean()
                   < t[(t["year"] == y) & (t["symbol"] == "IWM") & (t["side"] == "down")]["r"].mean())
    out.append(f"\nIWM's far T1s were reached less often than the others' in {years_far} of 10 years. IWM's up side earned less "
               f"than its down side in {years_up} of 10 years.\n")
    body = []
    for symbol in SYMBOLS:
        for side in ("up", "down"):
            g = t[(t["symbol"] == symbol) & (t["side"] == side)]
            by = g.groupby("year")["r"].mean()
            body.append([symbol, side, len(g), num(g["r"].mean()), pct(g["stopped"].mean()), pct(g["reach_t1"].mean()),
                         f"{int((by > 0).sum())} of {len(by)}"])
    out.append("\nEvery ticker and side, all years (study cards):\n\n" + table(
        ["Ticker", "Side", "Trades", "R per trade", "Stopped", "T1 reached", "Years above zero"], body))
    body = []
    for symbol in SYMBOLS:
        g = far[far["symbol"] == symbol]
        mix = g["t1_timeframe"].fillna("other").value_counts(normalize=True)
        reach = g.groupby(g["t1_timeframe"].fillna("other"))["reach_t1"].mean()
        body.append([symbol, len(g)] + [f"{100 * mix.get(k, 0):.0f}% ({pct(reach.get(k, math.nan))})"
                                         for k in ("day", "week", "month", "quarter", "year", "other")])
    out.append("\nWhat the far T1s are: share of far T1s by the level's timeframe, and how often that kind was reached:\n\n" + table(
        ["Ticker", "Far T1s", "Day", "Week", "Month", "Quarter", "Year", "Other"], body))

    # B2: agreement
    body = []
    for symbol in SYMBOLS + ("all",):
        for n in (0, 1, 2):
            g = t[((t["symbol"] == symbol) | (symbol == "all")) & (t["agree_n"] == n)]
            body.append([symbol, n, len(g), pct(g["reach_t1"].mean()), pct(g["reach_m1"].mean()), pct(g["stopped"].mean()),
                         num(g["r"].mean()), num(g["atr_move"].mean())])
    out.append("\n## B2. Do the indexes agree at the fill? (study cards, all years)\n\n" + table(
        ["Ticker", "Other indexes beyond their own trigger", "Trades", "T1 reached", "First mark reached", "Stopped", "R per trade",
         "ATR per trade"], body))
    import score as s1
    f = t.copy()
    f["side_up"] = (f["side"] == "up").astype(float)
    f["is_iwm"], f["is_qqq"] = (f["symbol"] == "IWM").astype(float), (f["symbol"] == "QQQ").astype(float)
    f["agree_any"], f["agree_both"] = (f["agree_n"] >= 1).astype(float), (f["agree_n"] >= 2).astype(float)
    f["against_any"] = (f["against_n"] >= 1).astype(float)
    body = []
    for y, label in (("stopped", "Stopped at the first stop"), ("reach_t1", "T1 reached before the stop"), ("positive", "R above zero")):
        parts = []
        for year in YEARS:
            tr, te = f[f["year"] < year], f[f["year"] == year].copy()
            xa, xb = s1.prepare(tr, te, s1.FEATURES)
            te["p20"] = s1.logit().fit(xa, tr[y]).predict_proba(xb)[:, 1]
            cols = s1.FEATURES + ["agree_any", "agree_both", "against_any"]
            xa, xb = s1.prepare(tr, te, cols)
            te["p23"] = s1.logit().fit(xa, tr[y]).predict_proba(xb)[:, 1]
            parts.append(te)
        tt = pd.concat(parts)
        m, se, lt = s1.brier_gain(tt, "p20", "p23", y)
        body.append([label, f"{((tt['p20'] - tt[y]) ** 2).mean():.4f}", f"{((tt['p23'] - tt[y]) ** 2).mean():.4f}",
                     f"{num(m, 4)} (z {num(z_of(m, se), 1)})", num(lt, 4)])
    out.append("\nAs model inputs, added to the 20 readings of the experiment program (all tickers, walking forward):\n\n" + table(
        ["Outcome", "Brier, 20 inputs", "Brier, with index agreement", "Gain", "Gain 2024 to 2026"], body))
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "results.md").write_text("".join(out))
    print("".join(out))
    return 0


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build")
    for name in ("maps", "bars-dir", "out"):
        b.add_argument(f"--{name}", required=True)
    sub.add_parser("score")
    a = p.parse_args()
    raise SystemExit({"build": build, "score": score}[a.command](a))
