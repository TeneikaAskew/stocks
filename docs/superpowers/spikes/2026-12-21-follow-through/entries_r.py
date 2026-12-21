"""The 2-2 entries with a stop (prereg.md, second addendum).

    D=docs/superpowers/spikes/2026-12-21-follow-through
    python3 $D/entries_r.py build --maps <maps dir> --bars-dir <bars dir>   # -> ledgers/entries_r.csv.gz
    python3 $D/entries_r.py tables                                          # -> results/entries-r.md
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import math
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import follow  # noqa: E402  (the session lookups and the 2-2 definition)
from follow import rules, sim2, trades  # noqa: E402
from score import mean_se, num, pct, per_date, scope_of, table, upper_tail, z_of, SCOPES  # noqa: E402

START, FIT_END, END = "2017-01-03", "2023-12-29", "2026-12-07"
KINDS = ("confirmed close", "5 minute 2-2", "15 minute 2-2")
Z_BAR, ALPHA = 1.96, 0.05


def run_symbol(args: tuple) -> tuple[pd.DataFrame, pd.DataFrame]:
    symbol, maps_path, bars_dir = args
    days = trades.read_maps(Path(maps_path) / f"maps-{symbol}.jsonl")[symbol]
    wanted = sorted(d for d in days if START <= d <= END and trades.map_status(days[d]) == trades.MAP_OK)
    sessions = trades.sessions_by_day(
        trades.read_symbol_bars(bars_dir, symbol, months=sorted({d[:7] for d in wanted})), wanted)
    rows, day_rows = [], []
    for day in wanted:
        if day not in sessions:
            continue
        record = days[day]
        touched, flagged = trades.touch_columns(sessions[day], follow.TOUCH)
        bars = rules.SideBars.from_frame(touched)
        session = follow.Session(bars)
        atr, open_ = float(record["atr"]), float(bars.open[0])
        day_rows.append({"symbol": symbol, "day": day})
        for side, sign, name in (("CALL", 1, "up"), ("PUT", -1, "down")):
            card = record["sides"][side]
            trigger, stop = card.get("trigger"), card.get("stop")
            if trigger is None or stop is None or not math.isfinite(float(trigger)) or not math.isfinite(float(stop)):
                continue
            trigger, stop = float(trigger), float(stop)
            targets = [float(t["price"]) for t in (card.get("targets") or [])[:3]]
            fav, adv = session.fav(sign), session.adv(sign)

            def trade(kind: str, bar: int, price: float) -> None:
                risk = sign * (price - stop)
                if risk <= 0:
                    return
                brief = [p for p in targets if sign * (p - price) > 0]
                r, _exit_bar, reason, _reached = sim2.walk(bars, side, bar, price, stop, brief, ratchet=True)
                s_bar = follow._first(sign * (adv[bar:] - stop) <= 0)
                reach, ok = [], True
                for i in range(3):
                    if i < len(brief):
                        t = follow._first(sign * (fav[bar:] - brief[i]) >= 0)
                        ok = ok and t is not None and (s_bar is None or t <= s_bar)
                    else:
                        ok = False
                    reach.append(int(ok))
                rows.append({"symbol": symbol, "day": day, "side": name, "entry": kind,
                             "minute": int(bars.minute[bar]), "price": price, "stop": stop, "risk_atr": risk / atr,
                             "r": r, "atr_move": r * risk / atr, "stopped": int(reason == "stop"),
                             "reach_t1": reach[0], "reach_t2": reach[1], "reach_t3": reach[2],
                             "has_t1": int(len(brief) >= 1)})

            row = trades.run_side(bars, side, record, follow.BASE_CHOICES, follow.TOUCH, flagged)
            if row["traded"]:
                trade("confirmed close", int(row["confirm_bar"]) + 1, float(row["fill"]))
            if sign * (trigger - open_) <= 0:
                continue
            t = follow._first(sign * (fav - trigger) >= 0)
            if t is None:
                continue
            for tf in (5, 15):
                k = session.two_two(sign, tf, int(bars.minute[t]), 0, beyond=trigger)
                if k is not None:
                    bar = session.bar_at((k + 2) * tf)
                    if bar is not None and int(bars.minute[bar]) <= follow.LAST_ENTRY_MINUTE:
                        trade(f"{tf} minute 2-2", bar, float(bars.open[bar]))
    print(f"{symbol}: {len(day_rows)} sessions, {len(rows)} trades", flush=True)
    return pd.DataFrame(rows), pd.DataFrame(day_rows)


def build(a) -> int:
    with Pool(3) as pool:
        got = pool.map(run_symbol, [(s, a.maps, a.bars_dir) for s in ("IWM", "QQQ", "SPY")])
    out = HERE / "ledgers"
    lines = []
    for name, frame in (("entries_r", pd.concat([g[0] for g in got], ignore_index=True)),
                        ("entries_r_days", pd.concat([g[1] for g in got], ignore_index=True))):
        with open(out / f"{name}.csv.gz", "wb") as handle:
            with gzip.GzipFile(filename="", mode="wb", fileobj=handle, mtime=0) as zipped:
                zipped.write(frame.to_csv(index=False, float_format="%.7g").encode())
        lines.append(f"{hashlib.sha256((out / f'{name}.csv.gz').read_bytes()).hexdigest()}  {name}.csv.gz")
        print(f"{name}: {len(frame)} rows")
    (out / "SHA256SUMS-entries-r").write_text("\n".join(lines) + "\n")
    return 0


def period(frame: pd.DataFrame, lo: str, hi: str) -> pd.DataFrame:
    return frame[(frame["day"] >= lo) & (frame["day"] <= hi)]


def stats(t: pd.DataFrame, d: pd.DataFrame) -> list[dict]:
    rows = []
    for scope in SCOPES:
        ts, ds = scope_of(t, scope), scope_of(d, scope)
        dates = ds["day"].nunique()
        base = ts[ts["entry"] == KINDS[0]]
        for kind in KINDS:
            g = ts[ts["entry"] == kind]
            row = {"scope": scope, "entry": kind, "trades": len(g), "minute": float(g["minute"].median()),
                   "risk_atr": float(g["risk_atr"].mean()), "r_trade": float(g["r"].mean()),
                   "r_day": float(g["r"].sum() / dates), "atr_day": float(g["atr_move"].sum() / dates),
                   "stopped": float(g["stopped"].mean()), "t1": float(g["reach_t1"].mean()),
                   "t2": float(g["reach_t2"].mean()), "t3": float(g["reach_t3"].mean())}
            for column, key in (("r", "r"), ("atr_move", "atr")):
                diff, se, _ = mean_se(per_date(g, ds, column) - per_date(base, ds, column))
                row[f"{key}_diff"], row[f"{key}_se"] = diff, se
            rows.append(row)
    return rows


def tables(_a) -> int:
    t = pd.read_csv(HERE / "ledgers" / "entries_r.csv.gz", float_precision="round_trip")
    d = pd.read_csv(HERE / "ledgers" / "entries_r_days.csv.gz")
    fit = stats(period(t, START, FIT_END), period(d, START, FIT_END))
    hold = stats(period(t, "2024-01-02", END), period(d, "2024-01-02", END))
    out = ["# The 2-2 entries with production's stop and ratchet\n\nRules: `prereg.md`, second addendum. "
           "Fit 2017 to 2023, holdout 2024 to 2026. No costs.\n"]
    for title, rows in (("Fit years", fit), ("Holdout", hold)):
        body = [["all" if r["scope"] == "all" else r["scope"], r["entry"], str(r["trades"]), num(r["minute"], 0, False),
                 num(r["risk_atr"], 2, False), pct(r["stopped"]), pct(r["t1"]), pct(r["t2"]), pct(r["t3"]),
                 num(r["r_trade"]), num(r["r_day"]), num(r["atr_day"]),
                 ("" if r["entry"] == KINDS[0] else f"{num(r['r_diff'])} (z {num(z_of(r['r_diff'], r['r_se']), 1)})"),
                 ("" if r["entry"] == KINDS[0] else
                  f"{num(r['atr_diff'])} (z {num(z_of(r['atr_diff'], r['atr_se']), 1)})")] for r in rows]
        out.append(f"\n## {title}\n\n" + table(
            ["Ticker", "Entry", "Trades", "Median minute", "Mean stop distance (ATR)", "Stopped at the first stop",
             "T1 before the stop", "T2", "T3", "R per trade", "R per day", "ATR per day",
             "R per day less production", "ATR per day less production"], body))
    tests = []
    for f, h in zip(fit, hold):
        if f["scope"] == "all" and f["entry"] != KINDS[0]:
            for key, unit in (("r", "R per day"), ("atr", "ATR per day")):
                direction = 1 if f[f"{key}_diff"] >= 0 else -1
                z = z_of(direction * h[f"{key}_diff"], h[f"{key}_se"])
                tests.append({"what": f"{f['entry']}, {unit}", "fit": f[f"{key}_diff"], "hold": h[f"{key}_diff"],
                              "z": z, "p": upper_tail(z),
                              "holds": bool(z >= Z_BAR and f[f"{key}_diff"] * h[f"{key}_diff"] > 0)})
    order = sorted(range(len(tests)), key=lambda i: tests[i]["p"])
    alive = True
    for rank, i in enumerate(order):
        alive = alive and tests[i]["p"] <= ALPHA / (len(tests) - rank)
        tests[i]["holm"] = alive
    out.append("\n## The test: each 2-2 entry against production, all three tickers, per date\n\n" + table(
        ["Entry and measure", "Fit", "Holdout", "z in the fit direction", "Holds", "Passes Holm"],
        [[x["what"], num(x["fit"]), num(x["hold"]), num(x["z"], 2), "**yes**" if x["holds"] else "no",
          "yes" if x["holm"] else "no"] for x in tests]))

    t["year"], d["year"] = t["day"].str[:4].astype(int), d["day"].str[:4].astype(int)
    body, summary = [], []
    for scope in SCOPES:
        ts, ds = scope_of(t, scope), scope_of(d, scope)
        diffs_r, diffs_a = [], []
        for year in range(2019, 2027):
            past_t, past_d = ts[ts["year"] < year], ds[ds["year"] < year]
            now_t, now_d = ts[ts["year"] == year], ds[ds["year"] == year]
            pick = max(KINDS, key=lambda k: past_t[past_t["entry"] == k]["r"].sum() / past_d["day"].nunique())
            mine, base = now_t[now_t["entry"] == pick], now_t[now_t["entry"] == KINDS[0]]
            dr = per_date(mine, now_d, "r") - per_date(base, now_d, "r")
            da = per_date(mine, now_d, "atr_move") - per_date(base, now_d, "atr_move")
            diffs_r.append(dr)
            diffs_a.append(da)
            n = now_d["day"].nunique()
            body.append(["all" if scope == "all" else scope, str(year), pick, num(mine["r"].sum() / n),
                         num(base["r"].sum() / n), num(float(dr.mean())), num(mine["atr_move"].sum() / n),
                         num(base["atr_move"].sum() / n), pct(mine["reach_t1"].mean()), pct(base["reach_t1"].mean())])
        mr, sr, n = mean_se(np.concatenate(diffs_r))
        ma, sa, _ = mean_se(np.concatenate(diffs_a))
        summary.append(["all" if scope == "all" else scope, str(n), f"{num(mr)} (z {num(z_of(mr, sr), 2)})",
                        f"{num(ma)} (z {num(z_of(ma, sa), 2)})",
                        f"{sum(1 for x in diffs_r if x.mean() > 0)} of {len(diffs_r)}",
                        f"{sum(1 for x in diffs_a if x.mean() > 0)} of {len(diffs_a)}"])
    out.append("\n## Walking forward by year: the entry with the highest R per day in all earlier years\n\n" + table(
        ["Ticker", "Year", "Entry picked", "Its R per day", "Production R per day", "Difference", "Its ATR per day",
         "Production ATR per day", "Its T1 before the stop", "Production's"], body))
    out.append("\nOver 2019 to 2026 together:\n\n" + table(
        ["Ticker", "Dates", "R per day less production", "ATR per day less production", "Years ahead in R",
         "Years ahead in ATR"], summary))
    by_year = []
    for kind in KINDS:
        g = t[t["entry"] == kind]
        by_year.append([kind] + [f"{100 * g[g['year'] == y]['reach_t1'].mean():.0f} / "
                                 f"{g[g['year'] == y]['r'].sum() / d[d['year'] == y]['day'].nunique():+.2f}"
                                 for y in range(2017, 2027)])
    out.append("\n## Every year, all three tickers: T1 reached before the stop (%) / R per day\n\n" + table(
        ["Entry"] + [str(y) for y in range(2017, 2027)], by_year))
    (HERE / "results" / "entries-r.md").write_text("".join(out))
    print("".join(out))
    return 0


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build")
    b.add_argument("--maps", required=True)
    b.add_argument("--bars-dir", required=True)
    sub.add_parser("tables")
    a = p.parse_args()
    raise SystemExit({"build": build, "tables": tables}[a.command](a))
