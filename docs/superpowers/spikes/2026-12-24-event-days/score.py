"""Event days (prereg.md): the scoring, from the committed ledgers and events.csv alone.

    python3 docs/superpowers/spikes/2026-12-24-event-days/score.py

A re-scoring by date. No entry or exit is simulated and no bar is walked. pandas and numpy only.
"""
from __future__ import annotations

import datetime as dt
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
PROGRAM = HERE.parent / "2026-12-21-experiment-program"
BUILDS = {"study": PROGRAM / "ledgers", "official": PROGRAM / "official-daily" / "ledgers"}
BUILD_LABEL = {"study": "Study cards", "official": "Official-daily cards"}
START, END = "2017-01-01", "2026-12-07"
FIT_LAST = 2023
YEARS = list(range(2017, 2027))
Z_BAR, ALPHA = 1.96, 0.05
KEY = ["symbol", "day", "side"]
SYMBOLS = ("SPY", "QQQ", "IWM")
STATEMENT_MINUTE = 270                      # 14:00 ET in minutes after 09:30
SCOPES = {"FOMC": "FOMC day", "CPI": "CPI day", "NFP": "NFP day", "ANY": "Any event"}
# outcome -> (label, unit, which rows it is read from)
OUTCOMES = {"reach_t1": ("T1 reached", "share", "trades"), "stopped": ("Stopped out", "share", "trades"),
            "r": ("R per trade", "r", "trades"), "m025": ("Quarter mark reached", "share", "trades"),
            "big": ("Big-range day", "share", "sessions")}
SHORT = {"reach_t1": "T1 reached", "stopped": "stopped out", "r": "R per trade", "m025": "quarter mark reached",
         "big": "big-range day"}
TESTS = [(s, o) for s in SCOPES for o in OUTCOMES]          # numbered 1 to 20 in this order
PERIODS = {"fit": lambda y: y <= FIT_LAST, "holdout": lambda y: y > FIT_LAST, "all": lambda y: True}


# --- small helpers (the program's own, copied so this file needs no other import) ---

def mean_se(v) -> tuple[float, float]:
    v = np.asarray(v, dtype=float)
    v = v[np.isfinite(v)]
    if len(v) == 0:
        return math.nan, math.nan
    return float(v.mean()), (float(v.std(ddof=1) / math.sqrt(len(v))) if len(v) > 1 else math.nan)


def z_of(m: float, se: float) -> float:
    return m / se if se and math.isfinite(se) and se > 0 and math.isfinite(m) else math.nan


def two_sided(z: float) -> float:
    return math.erfc(abs(z) / math.sqrt(2)) if math.isfinite(z) else 1.0


def table(header: list[str], body: list[list]) -> str:
    return "\n".join(["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
                     + ["| " + " | ".join(str(c) for c in r) + " |" for r in body]) + "\n"


def show(x: float, unit: str, signed: bool = False) -> str:
    """A level or a difference in the outcome's own unit: percent or points for a share, R for R."""
    if x is None or not math.isfinite(x):
        return "n/a"
    if unit == "share":
        return f"{100 * x:+.1f} pts" if signed else f"{100 * x:.1f}%"
    return f"{x:+.3f}"


def zs(z: float) -> str:
    return "n/a" if not math.isfinite(z) else f"{z:+.2f}"


def read(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, float_precision="round_trip")


# --- the calendar -----------------------------------------------------------

def calendar() -> tuple[pd.DataFrame, dict, str]:
    ev = pd.read_csv(HERE / "events.csv", dtype=str)
    assert list(ev.columns) == ["date", "kind", "scheduled", "source_url"], list(ev.columns)
    assert set(ev["kind"]) == {"FOMC", "CPI", "NFP"} and set(ev["scheduled"]) <= {"yes", "no"}
    assert not ev.duplicated(["date", "kind"]).any(), "a date is listed twice for one kind"
    assert ev["date"].between(START, END).all(), "a date is outside the range"
    assert ((ev["kind"] != "FOMC") <= (ev["scheduled"] == "yes")).all(), "only FOMC rows may be unscheduled"
    ev["weekday"] = [dt.date.fromisoformat(d).strftime("%A") for d in ev["date"]]
    ev["year"] = ev["date"].str[:4].astype(int)
    sched = ev[ev["scheduled"] == "yes"]
    per_year = {}
    for year in YEARS:
        g = ev[ev["year"] == year]
        per_year[year] = {"FOMC": int(((g["kind"] == "FOMC") & (g["scheduled"] == "yes")).sum()),
                          "FOMC unscheduled": int((g["scheduled"] == "no").sum()),
                          "CPI": int((g["kind"] == "CPI").sum()), "NFP": int((g["kind"] == "NFP").sum())}
    weekdays = {k: {w: int(n) for w, n in g["weekday"].value_counts().items()} for k, g in sched.groupby("kind")}
    weekend = ev[ev["weekday"].isin(["Saturday", "Sunday"])]
    double = sched.groupby("date")["kind"].apply(lambda k: " and ".join(sorted(k)))
    double = double[sched.groupby("date").size() > 1]
    facts = {"rows": len(ev), "per_year": per_year, "weekdays": weekdays,
             "totals": {"FOMC": int((sched["kind"] == "FOMC").sum()), "FOMC unscheduled": int((ev["scheduled"] == "no").sum()),
                        "CPI": int((sched["kind"] == "CPI").sum()), "NFP": int((sched["kind"] == "NFP").sum())},
             "weekend_rows": [f"{r.date} {r.kind} scheduled={r.scheduled}" for r in weekend.itertuples()],
             "unscheduled": sorted(ev[ev["scheduled"] == "no"]["date"]),
             "two_kinds": {d: k for d, k in double.items()},
             "sources": sorted(ev["source_url"].unique())}
    order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
    text = ("## The calendar\n\n`events.csv`: " + f"{len(ev)} rows, {ev['date'].min()} to {ev['date'].max()}. "
            "Sources and how it was built: `prereg.md`.\n\n"
            + table(["Year", "FOMC decision days (scheduled)", "FOMC rows not scheduled", "CPI days", "NFP days"],
                    [[y, c["FOMC"], c["FOMC unscheduled"], c["CPI"], c["NFP"]] for y, c in per_year.items()]
                    + [["All", facts["totals"]["FOMC"], facts["totals"]["FOMC unscheduled"], facts["totals"]["CPI"],
                        facts["totals"]["NFP"]]])
            + "\nChecks, rerun on every scoring: every date is inside " + f"{START} to {END}; no date is listed twice for a "
            "kind; weekend rows: " + (", ".join(facts["weekend_rows"]) or "none") + ".\n\nScheduled days by weekday:\n\n"
            + table(["Kind"] + order, [[k] + [weekdays[k].get(w, 0) for w in order] for k in ("FOMC", "CPI", "NFP")])
            + "\nRows not scheduled (in neither group of any test): " + ", ".join(facts["unscheduled"]) + ".\n"
            + "Dates with two scheduled kinds: " + ", ".join(f"{d} ({k})" for d, k in facts["two_kinds"].items()) + ".\n")
    return ev, facts, text


# --- the ledgers ------------------------------------------------------------

def load(build: str) -> dict:
    base = BUILDS[build]
    t = read(base / "trades.csv.gz")
    lv = read(base / "levels.csv.gz")
    mark = lv[lv["level"] == "M025"][KEY + ["reached"]].rename(columns={"reached": "m025"})
    t = t.merge(mark, on=KEY, how="left", validate="1:1")
    t["hold_less_e120"] = t["r"] - t["r_e120_none"]
    days = read(base / "days.csv.gz")
    sessions = read(base / "daylevel.csv.gz")
    sessions["big"] = (sessions["range_atr"] >= 1.0).astype(float)
    assert set(t["day"]) <= set(days["day"]) and set(sessions["day"]) == set(days["day"])
    return {"trades": t, "sessions": sessions, "dates": sorted(days["day"].unique())}


def groups(dates: list[str], ev: pd.DataFrame) -> dict:
    """Event dates per comparison, the common other dates, and each comparison's plain complement."""
    session = set(dates)
    sched = ev[ev["scheduled"] == "yes"]
    out = {s: set(sched[sched["kind"] == s]["date"]) & session for s in ("FOMC", "CPI", "NFP")}
    out["ANY"] = out["FOMC"] | out["CPI"] | out["NFP"]
    unscheduled = set(ev[ev["scheduled"] == "no"]["date"])
    for s in SCOPES:                       # a date with an unscheduled row is in neither group
        out[s] = out[s] - unscheduled
    out["OTHER"] = session - set(ev["date"])
    for s in SCOPES:
        out[f"REST_{s}"] = session - out[s]
    out["NO_SESSION"] = sorted(f"{r.date} {r.kind}" for r in sched.itertuples() if r.date not in session)
    return out


def in_period(days, period: str) -> np.ndarray:
    return np.array([PERIODS[period](int(d[:4])) for d in days], dtype=bool)


def by_date(rows: pd.DataFrame, column: str) -> pd.Series:
    """One value per session date: the mean of the outcome over that date's rows."""
    g = rows.dropna(subset=[column])
    return g.groupby("day")[column].mean()


def compare(values: pd.Series, event: set, other: set, period: str) -> dict:
    v = values[in_period(values.index, period)]
    a, b = v[v.index.isin(event)], v[v.index.isin(other)]
    ma, sa = mean_se(a)
    mb, sb = mean_se(b)
    diff = ma - mb
    se = math.sqrt(sa * sa + sb * sb) if math.isfinite(sa) and math.isfinite(sb) else math.nan
    return {"diff": diff, "se": se, "z": z_of(diff, se), "event_dates": int(len(a)), "other_dates": int(len(b)),
            "event_date_mean": ma, "other_date_mean": mb}


def plain(rows: pd.DataFrame, column: str, dates: set, period: str) -> tuple[float, int]:
    """The per-row rate (per trade, or per ticker session) and the number of rows."""
    g = rows[rows["day"].isin(dates) & in_period(rows["day"], period)].dropna(subset=[column])
    return (float(g[column].mean()) if len(g) else math.nan), int(len(g))


def clustered(rows: pd.DataFrame, column: str, event: set, other: set, period: str) -> float:
    """z of the per-row difference with a standard error clustered by date (a check, not the frozen statistic)."""
    def part(dates: set) -> tuple[float, float]:
        g = rows[rows["day"].isin(dates) & in_period(rows["day"], period)].dropna(subset=[column])
        by = g.groupby("day")[column].agg(["sum", "count"])
        if len(by) < 2:
            return math.nan, math.nan
        n = float(by["count"].sum())
        rate = float(by["sum"].sum()) / n
        resid = by["sum"] - rate * by["count"]
        return rate, len(by) / (len(by) - 1) * float((resid ** 2).sum()) / n ** 2
    (ra, va), (rb, vb) = part(event), part(other)
    return z_of(ra - rb, math.sqrt(va + vb)) if math.isfinite(va) and math.isfinite(vb) else math.nan


def year_signs(values: pd.Series, event: set, other: set) -> tuple[str, int, int]:
    marks, positive, judged = [], 0, 0
    for year in YEARS:
        v = values[[int(d[:4]) == year for d in values.index]]
        a, b = v[v.index.isin(event)], v[v.index.isin(other)]
        if len(a) == 0 or len(b) == 0:
            marks.append(".")
            continue
        d = float(a.mean() - b.mean())
        judged += 1
        positive += int(d > 0)
        marks.append("+" if d > 0 else ("-" if d < 0 else "0"))
    return "".join(marks), positive, judged


def rows_of(data: dict, outcome: str, symbol: str | None = None) -> pd.DataFrame:
    rows = data[OUTCOMES[outcome][2]]
    return rows if symbol is None else rows[rows["symbol"] == symbol]


def score_build(data: dict, g: dict, symbol: str | None = None) -> dict:
    out = {}
    for scope, outcome in TESTS:
        rows = rows_of(data, outcome, symbol)
        values = by_date(rows, outcome)
        res = {p: compare(values, g[scope], g["OTHER"], p) for p in PERIODS}
        for p in PERIODS:
            res[p]["event_rate"], res[p]["event_rows"] = plain(rows, outcome, g[scope], p)
            res[p]["other_rate"], res[p]["other_rows"] = plain(rows, outcome, g["OTHER"], p)
        res["years"], res["years_positive"], res["years_judged"] = year_signs(values, g[scope], g["OTHER"])
        res["z_fit_rest"] = compare(values, g[scope], g[f"REST_{scope}"], "fit")["z"]
        res["z_fit_clustered"] = clustered(rows, outcome, g[scope], g["OTHER"], "fit")
        out[(scope, outcome)] = res
    order = sorted(TESTS, key=lambda k: two_sided(out[k]["fit"]["z"]))
    alive = True
    for rank, k in enumerate(order):
        alive = alive and two_sided(out[k]["fit"]["z"]) <= ALPHA / (len(order) - rank)
        out[k]["holm"] = bool(alive)
        out[k]["p_fit"] = two_sided(out[k]["fit"]["z"])
    return out


def verdict(results: dict, key: tuple) -> tuple[bool, bool]:
    fits = [results[b][key]["fit"] for b in BUILDS]
    holds_ = [results[b][key]["holdout"]["diff"] for b in BUILDS]
    ok = all(math.isfinite(f["z"]) and abs(f["z"]) >= Z_BAR for f in fits)
    ok = ok and all(math.isfinite(h) and h != 0 for h in holds_)
    if ok:
        sign = math.copysign(1.0, fits[0]["diff"])
        ok = all(math.copysign(1.0, f["diff"]) == sign for f in fits) and all(math.copysign(1.0, h) == sign for h in holds_)
    return bool(ok), all(results[b][key]["holm"] for b in BUILDS)


# --- descriptions -----------------------------------------------------------

def per_session_date(data: dict, g: dict, scope: str, what: str, period: str) -> dict:
    """Trades per session date, or R per session date; dates with no trade count as zero."""
    t = data["trades"]
    dates = [d for d in data["dates"] if PERIODS[period](int(d[:4]))]
    s = t.groupby("day").size() if what == "trades" else t.groupby("day")["r"].sum()
    v = s.reindex(dates, fill_value=0.0).astype(float)
    a, b = v[v.index.isin(g[scope])], v[v.index.isin(g["OTHER"])]
    ma, sa = mean_se(a)
    mb, sb = mean_se(b)
    se = math.sqrt(sa * sa + sb * sb) if math.isfinite(sa) and math.isfinite(sb) else math.nan
    return {"event": ma, "other": mb, "diff": ma - mb, "z": z_of(ma - mb, se)}


def main() -> int:
    ev, facts, calendar_text = calendar()
    data = {b: load(b) for b in BUILDS}
    grp = {b: groups(data[b]["dates"], ev) for b in BUILDS}
    results = {b: score_build(data[b], grp[b]) for b in BUILDS}
    verdicts = {k: verdict(results, k) for k in TESTS}
    number = {k: i + 1 for i, k in enumerate(TESTS)}
    name = lambda k: f"{SCOPES[k[0]]}: {SHORT[k[1]]}"                        # noqa: E731
    unit = lambda k: OUTCOMES[k[1]][1]                                       # noqa: E731
    held = [k for k in TESTS if verdicts[k][0]]
    holm = [k for k in TESTS if verdicts[k][1]]

    out = ["# Event days: results\n\nRules: `prereg.md`, committed with `events.csv` before this was run. Production's trades on "
           "SPY, QQQ and IWM, 2017 to 2026-12-07, both builds of the cards. No costs. Event days are scheduled FOMC decision "
           "days, CPI days and NFP days; other days are session dates with no row in the calendar. A difference is event days "
           "less other days, per session date. Fit 2017 to 2023, holdout 2024 to 2026.\n\n"
           f"**Results that hold on both builds:** {', '.join(f'{number[k]} ({name(k)})' for k in held) if held else 'none'}. "
           f"**Pass Holm on both builds:** {', '.join(f'{number[k]} ({name(k)})' for k in holm) if holm else 'none'}.\n\n"
           "## The 20 headline tests\n\nHolds: on both builds the fit difference is at least 1.96 standard errors from zero, has "
           "the same sign on the two builds, and the holdout has that sign too. Holm at 5% over the 20 tests on the fit z, per "
           "build. Rates are in points, R in R.\n\n"]
    body = []
    for k in TESTS:
        a, b = results["study"][k], results["official"][k]
        body.append([number[k], SCOPES[k[0]], OUTCOMES[k[1]][0],
                     f"{show(a['fit']['diff'], unit(k), True)} (z {zs(a['fit']['z'])})",
                     f"{show(a['holdout']['diff'], unit(k), True)} (z {zs(a['holdout']['z'])})",
                     f"{show(b['fit']['diff'], unit(k), True)} (z {zs(b['fit']['z'])})",
                     f"{show(b['holdout']['diff'], unit(k), True)} (z {zs(b['holdout']['z'])})",
                     "**yes**" if verdicts[k][0] else "no", "yes" if verdicts[k][1] else "no"])
    out.append(table(["#", "Comparison", "Outcome", "Study cards: fit difference", "Study cards: holdout difference",
                      "Official-daily cards: fit difference", "Official-daily cards: holdout difference", "Holds on both",
                      "Passes Holm on both"], body))

    # how many event days and event-day trades there are
    body = []
    for b in BUILDS:
        t = data[b]["trades"]
        for scope in list(SCOPES) + ["OTHER"]:
            cells = [BUILD_LABEL[b], "Other days" if scope == "OTHER" else SCOPES[scope]]
            for p in ("fit", "holdout"):
                dates = [d for d in grp[b][scope] if PERIODS[p](int(d[:4]))]
                tr = t[t["day"].isin(dates)]
                cells += [len(dates), tr["day"].nunique(), len(tr)]
            body.append(cells)
    out.append("\n## How many event days and event-day trades\n\n" + table(
        ["Build", "Group", "Fit: session dates", "Fit: dates with a trade", "Fit: trades", "Holdout: session dates",
         "Holdout: dates with a trade", "Holdout: trades"], body))
    for b in BUILDS:
        out.append(f"\nScheduled event dates with no session, {BUILD_LABEL[b].lower()}: {', '.join(grp[b]['NO_SESSION']) or 'none'}.\n")
    out.append("\n" + calendar_text)

    # the full table per build
    for b in BUILDS:
        body = []
        for k in TESTS:
            r = results[b][k]
            f, h = r["fit"], r["holdout"]
            body.append([number[k], SCOPES[k[0]], OUTCOMES[k[1]][0],
                         f"{f['event_rows']} ({f['event_dates']})", show(f["event_rate"], unit(k)), show(f["other_rate"], unit(k)),
                         f"{show(f['diff'], unit(k), True)} (z {zs(f['z'])})", show(f["se"], unit(k), True).replace("+", ""),
                         f"{h['event_rows']} ({h['event_dates']})", show(h["event_rate"], unit(k)), show(h["other_rate"], unit(k)),
                         f"{show(h['diff'], unit(k), True)} (z {zs(h['z'])})",
                         f"{r['years']} ({r['years_positive']} of {r['years_judged']})"])
        out.append(f"\n## Every outcome on event days against other days: {BUILD_LABEL[b].lower()}\n\n"
                   "Rows are trades (for the quarter mark, trades with the mark ahead of the fill) and, for the big-range day, "
                   "ticker sessions; dates in brackets are session dates with at least one row. The two rate columns are plain "
                   "per-row rates. The difference and its standard error are per session date, so they can differ a little from "
                   "the gap between the two rates. Years: the sign of the difference in each year 2017 to 2026 (a dot is a year "
                   "with no event-day row), then the number of positive years.\n\n" + table(
            ["#", "Comparison", "Outcome", "Fit: event-day rows (dates)", "Fit: event days", "Fit: other days",
             "Fit: difference per date", "Fit: standard error", "Holdout: event-day rows (dates)", "Holdout: event days",
             "Holdout: other days", "Holdout: difference per date", "Years 2017 to 2026"], body))

    # descriptions
    body = [[number[k], name(k)] + [f"{show(results[b][k]['all']['diff'], unit(k), True)} (z {zs(results[b][k]['all']['z'])})"
                                    for b in BUILDS] for k in TESTS]
    out.append("\n## Descriptions (no verdict)\n\n### All ten years together\n\n" + table(
        ["#", "Test", "Study cards: difference", "Official-daily cards: difference"], body))
    body = [[number[k], name(k)] + [c for b in BUILDS for c in (zs(results[b][k]["fit"]["z"]), zs(results[b][k]["z_fit_rest"]),
                                                                 zs(results[b][k]["z_fit_clustered"]))] for k in TESTS]
    out.append("\n### Two checks on the method, fit period\n\nThe frozen z; the same against every other session date (other "
               "kinds' event days and unscheduled dates included); and the per-row difference with a standard error clustered "
               "by date.\n\n" + table(
        ["#", "Test", "Study: frozen z", "Study: against every other date", "Study: per row, clustered", "Official-daily: frozen z",
         "Official-daily: against every other date", "Official-daily: per row, clustered"], body))

    extra = {}
    body = []
    for b in BUILDS:
        for scope in SCOPES:
            cells = [BUILD_LABEL[b], SCOPES[scope]]
            for what, level in (("trades", "{:.2f}"), ("r", "{:+.3f}")):
                a = per_session_date(data[b], grp[b], scope, what, "all")
                f = per_session_date(data[b], grp[b], scope, what, "fit")
                h = per_session_date(data[b], grp[b], scope, what, "holdout")
                extra[f"{b}|{scope}|{what}_per_date"] = {"all": a, "fit": f, "holdout": h}
                digits = 2 if what == "trades" else 3
                cells += [level.format(a["event"]), level.format(a["other"]), f"{f['diff']:+.{digits}f} (z {zs(f['z'])})",
                          f"{h['diff']:+.{digits}f} (z {zs(h['z'])})"]
            body.append(cells)
    out.append("\n### Trades and R per session date\n\nDates with no trade count as zero. Levels are all ten years.\n\n" + table(
        ["Build", "Comparison", "Trades per date: event days", "Trades per date: other days", "Fit difference", "Holdout difference",
         "R per date: event days", "R per date: other days", "Fit difference", "Holdout difference"], body))

    body = []
    for b in BUILDS:
        t, s = data[b]["trades"], data[b]["sessions"]
        for scope in SCOPES:
            cells = [BUILD_LABEL[b], SCOPES[scope]]
            v = by_date(t, "reach_m1")
            f, h = compare(v, grp[b][scope], grp[b]["OTHER"], "fit"), compare(v, grp[b][scope], grp[b]["OTHER"], "holdout")
            cells += [show(plain(t, "reach_m1", grp[b][scope], "all")[0], "share"), show(plain(t, "reach_m1", grp[b]["OTHER"], "all")[0], "share"),
                      f"{show(f['diff'], 'share', True)} (z {zs(f['z'])})", f"{show(h['diff'], 'share', True)} (z {zs(h['z'])})"]
            v = by_date(s, "range_atr")
            f, h = compare(v, grp[b][scope], grp[b]["OTHER"], "fit"), compare(v, grp[b][scope], grp[b]["OTHER"], "holdout")
            ev_rows, ot_rows = s[s["day"].isin(grp[b][scope])], s[s["day"].isin(grp[b]["OTHER"])]
            cells += [f"{ev_rows['range_atr'].mean():.2f} / {ev_rows['range_atr'].median():.2f}",
                      f"{ot_rows['range_atr'].mean():.2f} / {ot_rows['range_atr'].median():.2f}",
                      f"{f['diff']:+.3f} (z {zs(f['z'])})", f"{h['diff']:+.3f} (z {zs(h['z'])})"]
            extra[f"{b}|{scope}|range_atr"] = {"fit": f, "holdout": h}
            body.append(cells)
    out.append("\n### The first mark ahead of the fill, and the session's range in ATR\n\nLevels are all ten years; the range is "
               "mean / median per ticker session.\n\n" + table(
        ["Build", "Comparison", "First mark reached: event days", "Other days", "Fit difference", "Holdout difference",
         "Range in ATR: event days", "Other days", "Fit difference of the mean", "Holdout difference"], body))

    ticker = {b: {s: score_build(data[b], grp[b], s) for s in SYMBOLS} for b in BUILDS}
    for b in BUILDS:
        body = []
        for k in TESTS:
            cells = [number[k], name(k)]
            for s in SYMBOLS:
                r = ticker[b][s][k]
                cells.append(f"{show(r['fit']['diff'], unit(k), True)} (z {zs(r['fit']['z'])}); {show(r['holdout']['diff'], unit(k), True)}")
            body.append(cells)
        out.append(f"\n### Each ticker on its own, {BUILD_LABEL[b].lower()}\n\nFit difference (z); then the holdout difference. "
                   "A single ticker's result is a lead, not a finding.\n\n" + table(["#", "Test"] + list(SYMBOLS), body))
    leads = []
    for s in SYMBOLS:
        for k in TESTS:
            fits = [ticker[b][s][k]["fit"] for b in BUILDS]
            hs = [ticker[b][s][k]["holdout"]["diff"] for b in BUILDS]
            if all(math.isfinite(f["z"]) and abs(f["z"]) >= Z_BAR for f in fits) and all(math.isfinite(h) and h != 0 for h in hs):
                sign = math.copysign(1.0, fits[0]["diff"])
                if all(math.copysign(1.0, f["diff"]) == sign for f in fits) and all(math.copysign(1.0, h) == sign for h in hs):
                    leads.append(f"{s} {number[k]} ({name(k)})")
    out.append("\nSingle-ticker results that meet the same rule on both builds (60 comparisons, no correction, leads only): "
               + (", ".join(leads) or "none") + ".\n")

    body = []
    for b in BUILDS:
        t = data[b]["trades"]
        fomc = t[t["day"].isin(grp[b]["FOMC"])]
        before, after = int((fomc["entry_minute"] < STATEMENT_MINUTE).sum()), int((fomc["entry_minute"] >= STATEMENT_MINUTE).sum())
        v = by_date(t, "hold_less_e120")
        cells = [BUILD_LABEL[b], before, after, int(fomc["entry_minute"].max())]
        for p in ("fit", "holdout", "all"):
            c = compare(v, grp[b]["FOMC"], grp[b]["OTHER"], p)
            extra[f"{b}|FOMC|hold_less_e120|{p}"] = c
            cells += [f"{c['event_date_mean']:+.3f}", f"{c['other_date_mean']:+.3f}", f"{c['diff']:+.3f} (z {zs(c['z'])})"]
        changed = fomc[fomc["hold_less_e120"].abs() > 1e-12]
        cells.append(f"{len(changed)} of {len(fomc)}")
        body.append(cells)
    out.append("\n### FOMC days: fills before and after 14:00 ET, and holding into the statement\n\nProduction takes no entry "
               "after 11:30 ET, so no trade fills after the statement. In its place: R under the ratchet less R when a trade "
               "with no target yet is closed 120 minutes after its fill (at the latest 13:30 ET). Positive means holding on "
               "was better. Per session date.\n\n" + table(
        ["Build", "FOMC-day fills before 14:00", "At or after 14:00", "Latest FOMC-day fill, minutes after 09:30",
         "Fit: FOMC days", "Fit: other days", "Fit: difference", "Holdout: FOMC days", "Holdout: other days", "Holdout: difference",
         "All years: FOMC days", "All years: other days", "All years: difference", "FOMC-day trades the early close changes"], body))

    text = "".join(out)
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "results.md").write_text(text)

    def clean(x):
        if isinstance(x, dict):
            return {str(k): clean(v) for k, v in x.items()}
        if isinstance(x, (list, tuple)):
            return [clean(v) for v in x]
        if isinstance(x, (float, np.floating)):
            return None if not math.isfinite(x) else round(float(x), 6)
        if isinstance(x, (np.integer,)):
            return int(x)
        return x
    summary = {"calendar": facts,
               "groups": {b: {s: len(grp[b][s]) for s in list(SCOPES) + ["OTHER"]} | {"no_session": grp[b]["NO_SESSION"]} for b in BUILDS},
               "tests": [{"n": number[k], "comparison": k[0], "outcome": k[1], "name": name(k), "unit": unit(k),
                          "holds_on_both": verdicts[k][0], "holm_on_both": verdicts[k][1],
                          **{b: results[b][k] for b in BUILDS}} for k in TESTS],
               "by_ticker": {b: {s: {str(number[k]): {"fit": ticker[b][s][k]["fit"], "holdout": ticker[b][s][k]["holdout"]}
                                     for k in TESTS} for s in SYMBOLS} for b in BUILDS},
               "descriptions": extra}
    (HERE / "results" / "summary.json").write_text(json.dumps(clean(summary), indent=1) + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
