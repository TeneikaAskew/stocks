"""Follow-through after a level is touched: the scoring (prereg.md), from the committed ledgers alone.

    D=docs/superpowers/spikes/2026-12-21-follow-through
    python3 $D/score.py fit       # ledgers/fit -> frozen.json, results/fit.md
    python3 $D/score.py holdout   # frozen.json + ledgers/holdout -> results/holdout.md
    python3 $D/score.py walk      # both ledgers -> results/walk-forward.md

``fit`` is the only step that chooses anything. ``holdout`` reads frozen.json and refuses to run
without it.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
SCOPES = ("IWM", "QQQ", "SPY", "all")
LEVELS = ("trigger", "Q1", "Q2", "Q3", "Q4", "T1", "T2", "T3")
LEVEL_LABEL = {"trigger": "Trigger", "Q1": "0.25 ATR past trigger", "Q2": "0.50 ATR past trigger",
               "Q3": "0.75 ATR past trigger", "Q4": "1.00 ATR past trigger", "T1": "Card T1", "T2": "Card T2",
               "T3": "Card T3"}
EXITS = ("ratchet", "out_t1", "out_q1", "half_q1_q2", "trail_level", "hold_2s")
EXIT_LABEL = {"ratchet": "Ratchet (baseline)", "out_t1": "Out at T1", "out_q1": "Out at Q1",
              "half_q1_q2": "Half Q1, rest Q2", "trail_level": "Trail to the last broken level",
              "hold_2s": "Hold while 2s"}
FILTERS = ("vol5", "vol15", "ema5", "ema_daily", "rs_spy", "prior_day", "ftfc")
FILTER_LABEL = {"vol5": "Volume, first 5 minutes", "vol15": "Volume, first 15 minutes", "ema5": "5 minute EMAs",
                "ema_daily": "Daily EMAs", "rs_spy": "Stronger than SPY", "prior_day": "With the prior day",
                "ftfc": "FTFC"}
ENTRIES = ("touch", "confirmed close", "5 minute 2-2", "15 minute 2-2")
Z_BAR = 1.96
ALPHA = 0.05
WALK_YEARS = range(2019, 2027)


def load(period: str) -> dict:
    folder = HERE / "ledgers" / period
    return {k: pd.read_csv(folder / f"{k}.csv.gz", float_precision="round_trip")
            for k in ("touches", "entries", "trades", "days")}


def both_periods() -> dict:
    a, b = load("fit"), load("holdout")
    return {k: pd.concat([a[k], b[k]], ignore_index=True) for k in a}


def scope_of(frame: pd.DataFrame, scope: str) -> pd.DataFrame:
    return frame if scope == "all" else frame[frame["symbol"] == scope]


def upper_tail(z: float) -> float:
    return 0.5 * math.erfc(z / math.sqrt(2.0)) if math.isfinite(z) else 1.0


def mean_se(values) -> tuple[float, float, int]:
    v = np.asarray(values, dtype=float)
    v = v[np.isfinite(v)]
    if len(v) < 2:
        return (float(v.mean()) if len(v) else math.nan), math.nan, len(v)
    return float(v.mean()), float(v.std(ddof=1) / math.sqrt(len(v))), len(v)


def welch(a, b) -> tuple[float, float]:
    ma, sa, na = mean_se(a)
    mb, sb, nb = mean_se(b)
    if na < 2 or nb < 2:
        return math.nan, math.nan
    return ma - mb, math.sqrt(sa * sa + sb * sb)


def z_of(diff: float, se: float) -> float:
    return diff / se if se and math.isfinite(se) and se > 0 else math.nan


def per_date(trades: pd.DataFrame, days: pd.DataFrame, column) -> np.ndarray:
    """The column summed per session date, zero on dates with no trade, over every date of *days*."""
    dates = pd.Index(sorted(days["day"].unique()))
    values = trades[column] if isinstance(column, str) else column
    return values.groupby(trades["day"]).sum().reindex(dates, fill_value=0.0).to_numpy(dtype=float)


def add_flags(trades: pd.DataFrame, medians: dict) -> pd.DataFrame:
    t = trades.copy()
    for name, column in (("vol5", "rvol5"), ("vol15", "rvol15")):
        cut = t["symbol"].map(lambda s: medians[s][column])
        t[f"f_{name}"] = np.where(t[column].notna(), (t[column] >= cut).astype(float), np.nan)
    t["f_ema5"] = t["ema5_with"]
    t["f_ema_daily"] = t["ema_daily_with"]
    t["f_rs_spy"] = np.where(t["rs_spy"].notna(), (t["rs_spy"] > 0).astype(float), np.nan)
    t["f_prior_day"] = t["prior_day_with"]
    t["f_ftfc"] = t["ftfc_aligned"]
    return t


# ─── Part 1 ─────────────────────────────────────────────────────────────────

def level_rows(touches: pd.DataFrame) -> list[dict]:
    rows = []
    for scope in SCOPES:
        for side in ("up", "down"):
            for level in LEVELS:
                g = scope_of(touches, scope)
                g = g[(g["side"] == side) & (g["level"] == level)]
                hit = g[g["touched"] == 1]
                if not len(g):
                    continue
                row = {"scope": scope, "side": side, "level": level, "ahead": len(g), "touches": len(hit),
                       "touched": hit.shape[0] / len(g)}
                for column in ("beyond_5", "beyond_15", "beyond_30", "beyond_60", "beyond_close", "reversed_5",
                               "two_two_5", "two_two_15", "real_run"):
                    row[column] = float(hit[column].mean()) if len(hit) else math.nan
                row["further_atr"] = float(hit["further_atr"].median()) if len(hit) else math.nan
                row["further_r"] = float(hit["further_r"].median()) if len(hit) else math.nan
                rows.append(row)
    return rows


def entry_rows(entries: pd.DataFrame) -> list[dict]:
    rows = []
    for scope in SCOPES:
        e = scope_of(entries, scope)
        touch = e[e["entry"] == "touch"][["symbol", "day", "side", "real_run"]].rename(columns={"real_run": "base"})
        for side in ("up", "down", "both"):
            for kind in ENTRIES:
                g = e[e["entry"] == kind]
                if side != "both":
                    g = g[g["side"] == side]
                if not len(g):
                    continue
                row = {"scope": scope, "side": side, "entry": kind, "n": len(g),
                       "real_run": float(g["real_run"].mean()), "further_atr": float(g["further_atr"].median()),
                       "t1": float(g["t1_hit"].mean()), "minute": float(g["entry_minute"].median())}
                if kind != "touch":
                    pair = g.merge(touch, on=["symbol", "day", "side"], how="inner")
                    diff, se, n = mean_se(pair["real_run"] - pair["base"])
                    row.update({"diff": diff, "se": se, "z": z_of(diff, se), "pairs": n,
                                "touch_same_days": float(pair["base"].mean())})
                rows.append(row)
    return rows


# ─── Part 2 ─────────────────────────────────────────────────────────────────

def exit_rows(trades: pd.DataFrame, days: pd.DataFrame) -> list[dict]:
    rows = []
    for scope in SCOPES:
        t, d = scope_of(trades, scope), scope_of(days, scope)
        dates = d["day"].nunique()
        base = per_date(t, d, "ratchet")
        for name in EXITS:
            mine = per_date(t, d, name)
            diff, se, _ = mean_se(mine - base)
            rows.append({"scope": scope, "exit": name, "trades": len(t), "dates": dates,
                         "r_trade": float(t[name].mean()), "r_day": float(t[name].sum() / dates),
                         "win": float((t[name] > 0).mean()), "mae": float(t[f"mae_{name}"].mean()),
                         "diff_day": diff, "se": se, "z": z_of(diff, se) if name != "ratchet" else math.nan})
    return rows


def reach_rows(trades: pd.DataFrame) -> list[dict]:
    rows = []
    for scope in SCOPES:
        t = scope_of(trades, scope)
        row = {"scope": scope, "trades": len(t)}
        for column in ("reach_q1", "reach_q2", "reach_q3", "reach_q4"):
            row[column] = float(t[column].mean())
        for i in (1, 2, 3):
            row[f"reach_t{i}"] = float(t[f"reach_t{i}"].mean())
            row[f"has_t{i}"] = float(t[f"has_t{i}"].mean())
        row["real_run"] = float(t["real_run"].mean())
        rows.append(row)
    return rows


# ─── Part 3 ─────────────────────────────────────────────────────────────────

def filter_rows(trades: pd.DataFrame, days: pd.DataFrame, directions: dict | None) -> list[dict]:
    """*directions*: None on the fit period (the direction is read from the data and returned);
    the frozen ones on the holdout."""
    rows = []
    for scope in SCOPES:
        t, d = scope_of(trades, scope), scope_of(days, scope)
        for name in FILTERS:
            flag = t[f"f_{name}"]
            kept, dropped = t[flag == 1], t[flag == 0]
            if len(kept) < 2 or len(dropped) < 2:
                continue
            raw, raw_se = welch(kept["real_run"], dropped["real_run"])
            direction = (1 if raw >= 0 else -1) if directions is None else directions[scope][name]
            good, bad = (kept, dropped) if direction == 1 else (dropped, kept)
            rr, rr_se = welch(good["real_run"], bad["real_run"])
            r, r_se = welch(good["ratchet"], bad["ratchet"])
            change = per_date(bad, d, -bad["ratchet"])
            c, c_se, _ = mean_se(change)
            rows.append({"scope": scope, "filter": name, "direction": direction, "kept": len(kept),
                         "dropped": len(dropped), "rr_kept": float(kept["real_run"].mean()),
                         "rr_dropped": float(dropped["real_run"].mean()), "rr_diff": rr, "rr_se": rr_se,
                         "rr_z": z_of(rr, rr_se), "r_kept": float(kept["ratchet"].mean()),
                         "r_dropped": float(dropped["ratchet"].mean()), "r_diff": r, "r_se": r_se,
                         "r_z": z_of(r, r_se), "day_change": c, "day_se": c_se, "day_z": z_of(c, c_se)})
    return rows


# ─── Printing ───────────────────────────────────────────────────────────────

def pct(x) -> str:
    return "n/a" if x is None or not math.isfinite(x) else f"{100 * x:.0f}%"


def num(x, digits=3, signed=True) -> str:
    if x is None or not math.isfinite(x):
        return "n/a"
    return f"{x:+.{digits}f}" if signed else f"{x:.{digits}f}"


def table(header: list[str], body: list[list[str]]) -> str:
    return "\n".join(["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
                     + ["| " + " | ".join(r) + " |" for r in body]) + "\n"


def print_levels(rows: list[dict]) -> str:
    out = []
    for scope in SCOPES:
        out.append(f"\n### {'All three tickers' if scope == 'all' else scope}\n")
        body = [[r["side"], LEVEL_LABEL[r["level"]], str(r["ahead"]), pct(r["touched"]), str(r["touches"]),
                 pct(r["beyond_5"]), pct(r["beyond_15"]), pct(r["beyond_30"]), pct(r["beyond_60"]),
                 pct(r["beyond_close"]), pct(r["reversed_5"]), num(r["further_atr"], 2, False),
                 num(r["further_r"], 2, False), pct(r["two_two_5"]), pct(r["two_two_15"]), pct(r["real_run"])]
                for r in rows if r["scope"] == scope]
        out.append(table(["Side", "Level", "Days ahead of the open", "Touched", "Touches", "Beyond +5", "+15", "+30",
                          "+60", "At the close", "Back at trigger within 5 min", "Median further run (ATR)", "(R)",
                          "5 min 2-2 follows", "15 min 2-2 follows", "Real run"], body))
    return "".join(out)


def print_entries(rows: list[dict]) -> str:
    body = [["all" if r["scope"] == "all" else r["scope"], r["side"], r["entry"], str(r["n"]),
             num(r["minute"], 0, False), pct(r["real_run"]), num(r["further_atr"], 2, False), pct(r["t1"]),
             (pct(r.get("touch_same_days")) if "diff" in r else ""),
             (f"{100 * r['diff']:+.1f} pts (z {r['z']:.1f})" if "diff" in r and math.isfinite(r["z"]) else "")]
            for r in rows]
    return table(["Ticker", "Side", "Entry", "Entries", "Median minute", "Real run", "Median further run (ATR)",
                  "Reaches the next card target", "Touch entry, same side-days", "Real run less the touch"], body)


def print_exits(rows: list[dict], reach: list[dict]) -> str:
    body = [["all" if r["scope"] == "all" else r["scope"], EXIT_LABEL[r["exit"]], str(r["trades"]),
             num(r["r_trade"]), num(r["r_day"]), pct(r["win"]), num(r["mae"], 2),
             ("" if r["exit"] == "ratchet" else f"{num(r['diff_day'])} (z {num(r['z'], 1)})")] for r in rows]
    out = table(["Ticker", "Exit", "Trades", "R per trade", "R per day", "Trades above zero", "Mean worst move (R)",
                 "R per day less the ratchet"], body)
    body = [["all" if r["scope"] == "all" else r["scope"], str(r["trades"]), pct(r["reach_q1"]), pct(r["reach_q2"]),
             pct(r["reach_q3"]), pct(r["reach_q4"]), pct(r["reach_t1"]), pct(r["reach_t2"]), pct(r["reach_t3"]),
             pct(r["real_run"])] for r in reach]
    out += "\nReached before the first stop, of all trades (quarter marks are the ones beyond the fill):\n\n"
    out += table(["Ticker", "Trades", "1st quarter mark", "2nd", "3rd", "4th", "Card T1", "T2", "T3",
                  "Real run from the entry"], body)
    return out


def print_filters(rows: list[dict]) -> str:
    body = [["all" if r["scope"] == "all" else r["scope"], FILTER_LABEL[r["filter"]], str(r["kept"]),
             str(r["dropped"]), pct(r["rr_kept"]), pct(r["rr_dropped"]),
             "kept" if r["direction"] == 1 else "dropped",
             f"{100 * r['rr_diff']:+.1f} pts (z {num(r['rr_z'], 1)})", num(r["r_kept"]), num(r["r_dropped"]),
             f"{num(r['r_diff'])} (z {num(r['r_z'], 1)})", f"{num(r['day_change'])} (z {num(r['day_z'], 1)})"]
            for r in rows]
    return table(["Ticker", "Filter", "True", "False", "Real run when true", "when false", "Better side",
                  "Better less worse, real run", "R per trade when true", "when false",
                  "Better less worse, R per trade", "R per day change from dropping the worse side"], body)


def everything(data: dict, medians: dict, directions: dict | None) -> dict:
    trades = add_flags(data["trades"], medians)
    return {"levels": level_rows(data["touches"]), "entries": entry_rows(data["entries"]),
            "exits": exit_rows(trades, data["days"]), "reach": reach_rows(trades),
            "filters": filter_rows(trades, data["days"], directions)}


def describe(got: dict) -> str:
    return ("\n## Part 1: follow-through after the first touch\n" + print_levels(got["levels"])
            + "\n## Part 1: entries, measured from the entry\n\n" + print_entries(got["entries"])
            + "\n## Part 2: exits on production's trades, in R\n\n" + print_exits(got["exits"], got["reach"])
            + "\n## Part 3: filters on production's trades\n\n" + print_filters(got["filters"]))


def span(days: pd.DataFrame) -> str:
    return f"{days['day'].min()} to {days['day'].max()}, {days['day'].nunique()} session dates"


# ─── Commands ───────────────────────────────────────────────────────────────

def fit() -> int:
    data = load("fit")
    medians = {s: {c: float(g[c].median()) for c in ("rvol5", "rvol15")} for s, g in data["days"].groupby("symbol")}
    got = everything(data, medians, None)
    frozen = {
        "fit": span(data["days"]), "volume_medians": medians,
        "exit_choice": {s: max((r for r in got["exits"] if r["scope"] == s), key=lambda r: r["r_day"])["exit"]
                        for s in SCOPES},
        "exit_fit": {s: {r["exit"]: r["diff_day"] for r in got["exits"] if r["scope"] == s and r["exit"] != "ratchet"}
                     for s in SCOPES},
        "filter_direction": {s: {r["filter"]: r["direction"] for r in got["filters"] if r["scope"] == s}
                             for s in SCOPES},
        "filter_fit": {s: {r["filter"]: {"real_run": r["rr_diff"], "r_trade": r["r_diff"]}
                           for r in got["filters"] if r["scope"] == s} for s in SCOPES},
        "entry_fit": {s: {r["entry"]: r["diff"] for r in got["entries"]
                          if r["scope"] == s and r["side"] == "both" and "diff" in r} for s in SCOPES},
    }
    (HERE / "frozen.json").write_text(json.dumps(frozen, indent=1, sort_keys=True) + "\n")
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    text = (f"# Follow-through: the fit period ({frozen['fit']})\n\nEvery choice in `frozen.json` was made from "
            "the numbers on this page. Nothing here is a holdout result.\n\n**Chosen exit (highest R per day):** "
            + ", ".join(f"{s}: {EXIT_LABEL[e]}" for s, e in frozen["exit_choice"].items()) + "\n" + describe(got))
    (out / "fit.md").write_text(text)
    (out / "fit.json").write_text(json.dumps(got, indent=1, default=float) + "\n")
    print(text[:600])
    return 0


def holm(tests: list[dict]) -> None:
    order = sorted(range(len(tests)), key=lambda i: tests[i]["p"])
    alive = True
    for rank, i in enumerate(order):
        bar = ALPHA / (len(tests) - rank)
        alive = alive and tests[i]["p"] <= bar
        tests[i]["holm_bar"], tests[i]["holm"] = bar, alive


def holdout() -> int:
    path = HERE / "frozen.json"
    if not path.exists():
        raise SystemExit("frozen.json is missing: run the fit step first")
    frozen = json.loads(path.read_text())
    data = load("holdout")
    got = everything(data, frozen["volume_medians"], frozen["filter_direction"])
    tests = []

    def add(kind: str, scope: str, what: str, fit_value: float, value: float, se: float, unit: str,
            direction: int | None = None) -> None:
        """*direction*: the frozen one (filters: the better side is already the first term, so +1);
        None for exits and entries, whose direction is the sign the fit period showed."""
        if direction is None:
            direction = 1 if fit_value >= 0 else -1
        z = z_of(direction * value, se)
        same = bool(value * fit_value > 0)
        tests.append({"kind": kind, "scope": scope, "what": what, "fit": fit_value, "holdout": value, "se": se,
                      "unit": unit, "z": z, "p": upper_tail(z), "same_sign": same,
                      "holds": bool(math.isfinite(z) and z >= Z_BAR and same)})

    for r in got["exits"]:
        if r["exit"] != "ratchet":
            add("exit vs ratchet", r["scope"], EXIT_LABEL[r["exit"]], frozen["exit_fit"][r["scope"]][r["exit"]],
                r["diff_day"], r["se"], "R per day")
    for r in got["filters"]:
        fit_values = frozen["filter_fit"][r["scope"]][r["filter"]]
        side = "true" if r["direction"] == 1 else "false"
        add("filter, real run", r["scope"], f"{FILTER_LABEL[r['filter']]} ({side} is the better side)",
            fit_values["real_run"], r["rr_diff"], r["rr_se"], "share", 1)
        add("filter, R per trade", r["scope"], f"{FILTER_LABEL[r['filter']]} ({side} is the better side)",
            fit_values["r_trade"], r["r_diff"], r["r_se"], "R per trade", 1)
    for r in got["entries"]:
        if r["side"] == "both" and "diff" in r:
            add("entry vs touch", r["scope"], r["entry"], frozen["entry_fit"][r["scope"]][r["entry"]], r["diff"],
                r["se"], "share")
    holm(tests)
    held = [t for t in tests if t["holds"]]
    body = [[t["kind"], "all" if t["scope"] == "all" else t["scope"], t["what"],
             (f"{100 * t['fit']:+.1f} pts" if t["unit"] == "share" else num(t["fit"])),
             (f"{100 * t['holdout']:+.1f} pts" if t["unit"] == "share" else num(t["holdout"])),
             num(t["z"], 2), "yes" if t["same_sign"] else "no", "**holds**" if t["holds"] else "no",
             f"{t['p']:.4f} vs {t['holm_bar']:.5f}", "yes" if t["holm"] else "no"] for t in tests]
    chosen = [f"{s}: {EXIT_LABEL[e]}" + ("" if e == "ratchet" else
              " (" + next(f"{num(t['holdout'])} R per day, z {num(t['z'], 2)}" for t in tests
                          if t["kind"] == "exit vs ratchet" and t["scope"] == s and t["what"] == EXIT_LABEL[e]) + ")")
              for s, e in frozen["exit_choice"].items()]
    text = (f"# Follow-through: the holdout ({span(data['days'])})\n\nRules, volume medians, filter directions and "
            f"the chosen exits were frozen on the fit period ({frozen['fit']}) and are read from `frozen.json`.\n\n"
            f"**Tests:** {len(tests)}. **Hold on the holdout** (at least {Z_BAR} standard errors in the fit "
            f"period's direction): {len(held)}. **Pass Holm at 5% over all {len(tests)}:** "
            f"{sum(t['holm'] for t in tests)}.\n\n**The exit chosen on the fit period, against the ratchet on the "
            "holdout:** " + "; ".join(chosen) + "\n\n## Every test\n\nz is in the frozen direction (for a filter, the side the fit "
            "period's real-run rate favoured; for an exit or an entry, the sign the fit period showed), so a "
            "negative z means the holdout went the other way. A test holds only when z is at least 1.96 and the "
            "holdout has the fit period's sign.\n\n"
            + table(["Test", "Ticker", "What", "Fit", "Holdout", "z", "Same sign", "Holds", "p vs Holm bar",
                     "Passes Holm"], body) + describe(got))
    out = HERE / "results"
    (out / "holdout.md").write_text(text)
    (out / "holdout.json").write_text(json.dumps({"tests": tests, **got}, indent=1, default=float) + "\n")
    print(text[:900])
    return 0


def walk() -> int:
    data = both_periods()
    trades, days, touches = data["trades"], data["days"], data["touches"]
    for frame in (trades, days, touches):
        frame["year"] = frame["day"].str[:4].astype(int)
    out = ["# Follow-through: walking forward by year\n\nEach year uses only the years before it.\n",
           "\n## Exits: the exit with the highest R per day in all earlier years, used that year\n\n"]
    body, pooled = [], {}
    for scope in SCOPES:
        t, d = scope_of(trades, scope), scope_of(days, scope)
        diffs = []
        for year in WALK_YEARS:
            past_t, past_d = t[t["year"] < year], d[d["year"] < year]
            now_t, now_d = t[t["year"] == year], d[d["year"] == year]
            if not len(now_d) or not len(past_t):
                continue
            pick = max(EXITS, key=lambda e: past_t[e].sum() / past_d["day"].nunique())
            diff = per_date(now_t, now_d, pick) - per_date(now_t, now_d, "ratchet")
            diffs.append(diff)
            n = now_d["day"].nunique()
            body.append(["all" if scope == "all" else scope, str(year), EXIT_LABEL[pick], str(len(now_t)),
                         num(now_t[pick].sum() / n), num(now_t["ratchet"].sum() / n), num(float(diff.mean()))])
        every = np.concatenate(diffs)
        m, se, n = mean_se(every)
        pooled[scope] = (m, se, n, sum(1 for x in diffs if x.mean() > 0), len(diffs))
    out.append(table(["Ticker", "Year", "Exit picked from earlier years", "Trades", "Its R per day",
                      "Ratchet R per day", "Difference"], body))
    out.append("\nOver 2019 to 2026 together:\n\n" + table(
        ["Ticker", "Dates", "R per day less the ratchet", "z", "Years ahead of the ratchet"],
        [["all" if s == "all" else s, str(v[2]), num(v[0]), num(z_of(v[0], v[1]), 2), f"{v[3]} of {v[4]}"]
         for s, v in pooled.items()]))

    out.append("\n## Levels by year: the rate a card would have printed, and what happened\n\n"
               "\"Printed\" is the rate over all earlier years (from 2017). All three tickers, both sides.\n")
    for column, title in (("touched", "Touched from the open, of days the level was ahead of the open"),
                          ("real_run", "Real run, of touches")):
        base = touches if column == "touched" else touches[touches["touched"] == 1]
        body = []
        for level in LEVELS:
            g = base[base["level"] == level]
            row, gaps = [LEVEL_LABEL[level]], []
            for year in WALK_YEARS:
                past, now = g[g["year"] < year][column], g[g["year"] == year][column]
                if len(past) and len(now):
                    row.append(f"{100 * past.mean():.0f} / {100 * now.mean():.0f}")
                    gaps.append(abs(now.mean() - past.mean()))
                else:
                    row.append("n/a")
            row.append(f"{100 * np.mean(gaps):.1f} pts")
            row.append(f"{100 * np.max(gaps):.1f} pts")
            body.append(row)
        out.append(f"\n### {title} (printed / actual, %)\n\n" + table(
            ["Level"] + [str(y) for y in WALK_YEARS] + ["Mean gap", "Largest gap"], body))
    out.append("\n### The same per ticker: mean gap between printed and actual, 2019 to 2026 (points)\n\n")
    body = []
    for level in LEVELS:
        row = [LEVEL_LABEL[level]]
        for column in ("touched", "real_run"):
            for symbol in ("IWM", "QQQ", "SPY"):
                g = touches[(touches["level"] == level) & (touches["symbol"] == symbol)]
                g = g if column == "touched" else g[g["touched"] == 1]
                gaps = [abs(g[g["year"] == y][column].mean() - g[g["year"] < y][column].mean())
                        for y in WALK_YEARS if len(g[g["year"] == y]) and len(g[g["year"] < y])]
                row.append(f"{100 * np.mean(gaps):.1f}" if gaps else "n/a")
        body.append(row)
    out.append(table(["Level", "Touched: IWM", "QQQ", "SPY", "Real run: IWM", "QQQ", "SPY"], body))

    out.append("\n## Production's trades by year: reached before the first stop (printed / actual, %)\n\n")
    body = []
    for column, label in (("reach_q1", "1st quarter mark beyond the fill"), ("reach_q2", "2nd quarter mark"),
                          ("reach_t1", "Card T1"), ("reach_t2", "Card T2"), ("real_run", "Real run from the entry")):
        row, gaps = [label], []
        for year in WALK_YEARS:
            past, now = trades[trades["year"] < year][column], trades[trades["year"] == year][column]
            row.append(f"{100 * past.mean():.0f} / {100 * now.mean():.0f}")
            gaps.append(abs(now.mean() - past.mean()))
        row.append(f"{100 * np.mean(gaps):.1f} pts")
        body.append(row)
    out.append(table(["Reached"] + [str(y) for y in WALK_YEARS] + ["Mean gap"], body))
    out.append("\n## Entries by year (added after the holdout was read; a description, no test)\n\n"
               "Real-run rate from the entry, then the share reaching the next card target before a close back "
               "through the trigger. All three tickers, both sides.\n\n")
    entries = data["entries"]
    entries["year"] = entries["day"].str[:4].astype(int)
    body = []
    for column, label in (("real_run", "Real run"), ("t1_hit", "Next card target")):
        for kind in ENTRIES:
            g = entries[entries["entry"] == kind]
            row = [label, kind] + [f"{100 * g[g['year'] == y][column].mean():.0f}" for y in range(2017, 2027)]
            body.append(row)
    out.append(table(["Measure (%)", "Entry"] + [str(y) for y in range(2017, 2027)], body))
    (HERE / "results" / "walk-forward.md").write_text("".join(out))
    print("".join(out)[:1500])
    return 0


if __name__ == "__main__":
    raise SystemExit({"fit": fit, "holdout": holdout, "walk": walk}[sys.argv[1]]())
