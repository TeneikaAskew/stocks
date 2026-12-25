"""Event days, the addendum of prereg.md: do event flags add to round three's big-range model?

    python3 docs/superpowers/spikes/2026-12-24-event-days/event_flag.py

The baseline is round three's own model, called through round3.py. If its printed numbers cannot be
reproduced character for character the script stops and writes nothing.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pandas as pd
from sklearn.metrics import roc_auc_score

HERE = Path(__file__).resolve().parent
PROGRAM = HERE.parent / "2026-12-21-experiment-program"
sys.path.insert(0, str(PROGRAM))            # ahead of this folder, so "score" is the program's score.py

import round3  # noqa: E402
import score as s1  # noqa: E402
from score import LATE, YEARS, bands, brier_gain, logit, mean_se, num, pct, per_date_mean, prepare, table, z_of  # noqa: E402

assert Path(s1.__file__).resolve().parent == PROGRAM, "the program's score.py was not the one imported"

BUILDS = {"study": PROGRAM, "official": PROGRAM / "official-daily"}
BUILD_LABEL = {"study": "Study cards", "official": "Official-daily cards"}
EARLY = tuple(y for y in YEARS if y not in LATE)          # 2019 to 2023
PERIODS = {"2019 to 2023": EARLY, "2024 to 2026": tuple(LATE), "2019 to 2026": tuple(YEARS)}
FLAGS = {"ev_fomc": "FOMC", "ev_cpi": "CPI", "ev_nfp": "NFP"}
GROUPS = {"FOMC": "FOMC days", "CPI": "CPI days", "NFP": "NFP days", "OTHER": "Other days"}
Y = "big_range"
Z_BAR, BAR = 1.96, 0.05


def round3_line(t: pd.DataFrame, when: str) -> str:
    """The line round three prints for the big-range model, built exactly as round3.d1 builds it."""
    m, se, lt = brier_gain(t, "p_base", "p", Y)
    row = ["Range of 1 ATR or more", when, pct(t[Y].mean()), f"{roc_auc_score(t[Y], t['p']):.3f}",
           f"{((t['p_base'] - t[Y]) ** 2).mean():.4f}", f"{((t['p'] - t[Y]) ** 2).mean():.4f}",
           f"{num(m, 4)} (z {num(z_of(m, se), 1)})", num(lt, 4)]
    return "| " + " | ".join(row) + " |"


def band_lines(t: pd.DataFrame, p: str) -> str:
    late = t[t["year"].isin(LATE)]
    return table(["Predicted band", "Ticker-days", "Mean predicted", "Actual", "Actual less predicted (points)"], bands(late, p, Y))


def gain(t: pd.DataFrame, base: str, model: str, years: tuple, dates: set | None = None) -> dict:
    """Per-date mean of (base squared error less model squared error), with the standard error over dates."""
    g = t[t["year"].isin(years)]
    if dates is not None:
        g = g[g["day"].isin(dates)]
    if g.empty:
        return {"gain": math.nan, "se": math.nan, "z": math.nan, "dates": 0, "rows": 0}
    d = (g[base] - g[Y]) ** 2 - (g[model] - g[Y]) ** 2
    m, se = mean_se(per_date_mean(d, g["day"]))
    return {"gain": m, "se": se, "z": z_of(m, se), "dates": int(g["day"].nunique()), "rows": int(len(g))}


def calibration(t: pd.DataFrame, p: str, years: tuple, dates: set) -> dict:
    g = t[t["year"].isin(years) & t["day"].isin(dates)]
    gap = float(g[Y].mean() - g[p].mean())
    _m, se = mean_se(per_date_mean(g[Y] - g[p], g["day"]))
    return {"rows": int(len(g)), "dates": int(g["day"].nunique()), "predicted": float(g[p].mean()), "actual": float(g[Y].mean()),
            "gap": gap, "se": se, "within": bool(abs(gap) <= BAR)}


def run_build(build: str, ev: pd.DataFrame) -> dict:
    s1.BASE = BUILDS[build]                                 # round3.day_frame reads the ledgers under score.BASE
    f = round3.day_frame()
    sched = ev[ev["scheduled"] == "yes"]
    kind_dates = {k: set(sched[sched["kind"] == k]["date"]) for k in ("FOMC", "CPI", "NFP")}
    for column, kind in FLAGS.items():
        f[column] = f["day"].isin(kind_dates[kind]).astype(float)
    unscheduled = set(ev[ev["scheduled"] == "no"]["date"])
    groups = {k: kind_dates[k] - unscheduled for k in ("FOMC", "CPI", "NFP")}
    groups["OTHER"] = set(f["day"]) - set(ev["date"])

    # the baseline, and the gate: round three's printed numbers, character for character
    t = round3.walk(f, Y, round3.AT_OPEN)
    printed = (BUILDS[build] / "results" / "results-round-three.md").read_text()
    problems = []
    line = round3_line(t, "09:30")
    if line not in printed:
        problems.append(f"{build}: test 19 line differs. Recomputed: {line}")
    if band_lines(t, "p") not in printed:
        problems.append(f"{build}: the five bands on 2024 to 2026 differ. Recomputed:\n{band_lines(t, 'p')}")
    if problems:
        raise SystemExit("STOP: round three's baseline was not reproduced.\n" + "\n".join(problems))

    def add(columns: list[str], name: str) -> None:
        w = round3.walk(f, Y, columns)
        assert (w[["symbol", "day"]].to_numpy() == t[["symbol", "day"]].to_numpy()).all()
        t[name] = w["p"].to_numpy()

    flags = list(FLAGS)
    add(round3.AT_OPEN + flags, "p_flag")
    add(round3.AT_OPEN + ["ev_fomc"], "p_fomc")
    t35 = round3.walk(f, Y, round3.AT_0935)
    line35 = round3_line(t35, "09:35")
    assert (t35[["symbol", "day"]].to_numpy() == t[["symbol", "day"]].to_numpy()).all()
    t["p_0935"] = t35["p"].to_numpy()
    add(round3.AT_0935 + flags, "p_0935_flag")

    out = {"baseline_line": line, "rows": int(len(t)), "test_dates": int(t["day"].nunique()),
           "line_0935": line35, "line_0935_reproduced": bool(line35 in printed),
           "flag_rows_test_years": {FLAGS[c]: int(t[c].sum()) for c in flags},
           "flag_dates_by_period": {name: {k: int(t[t["year"].isin(years) & t["day"].isin(groups[k])]["day"].nunique()) for k in GROUPS}
                                    for name, years in PERIODS.items()}}
    out["gain"] = {name: gain(t, "p", "p_flag", years) for name, years in PERIODS.items()}
    out["gain_fomc_only"] = {name: gain(t, "p", "p_fomc", years) for name, years in PERIODS.items()}
    out["gain_0935"] = {name: gain(t, "p_0935", "p_0935_flag", years) for name, years in PERIODS.items()}
    out["gain_by_group"] = {name: {k: gain(t, "p", "p_flag", years, groups[k]) for k in GROUPS} for name, years in PERIODS.items()}
    out["calibration"] = {name: {k: {"without": calibration(t, "p", years, groups[k]), "with": calibration(t, "p_flag", years, groups[k])}
                                 for k in GROUPS} for name, years in PERIODS.items()}
    out["brier"] = {name: {"baseline": float(((t[t["year"].isin(years)]["p"] - t[t["year"].isin(years)][Y]) ** 2).mean()),
                           "with flags": float(((t[t["year"].isin(years)]["p_flag"] - t[t["year"].isin(years)][Y]) ** 2).mean())}
                    for name, years in PERIODS.items()}
    out["auc"] = {"baseline": float(roc_auc_score(t[Y], t["p"])), "with flags": float(roc_auc_score(t[Y], t["p_flag"]))}
    out["bands"] = {"baseline": band_lines(t, "p"), "with flags": band_lines(t, "p_flag")}
    cols = round3.AT_OPEN + flags
    xa, _ = prepare(f, f, cols)
    model = logit().fit(xa, f[Y])
    names = cols + [f"{c}_missing" for c in cols if f[c].isna().any()]
    out["weights"] = {k: float(v) for k, v in zip(names, model[-1].coef_[0])}
    return out


def main() -> int:
    ev = pd.read_csv(HERE / "events.csv", dtype=str)
    res = {b: run_build(b, ev) for b in BUILDS}
    first, second = "2019 to 2023", "2024 to 2026"
    adds = all(math.isfinite(res[b]["gain"][first]["z"]) and res[b]["gain"][first]["z"] >= Z_BAR and res[b]["gain"][second]["gain"] > 0
               for b in BUILDS)

    def g(x: dict) -> str:
        return f"{num(x['gain'], 5)} (se {x['se']:.5f}, z {num(x['z'], 2)})"

    out = ["# Event flags on the big-range model: results\n\nRules: the addendum of `prereg.md`, committed before any model was fit. "
           "Baseline: round three's big-range model with its ten inputs at the open (headline test 19 of the experiment program), "
           "called through `round3.py`. With flags: the same plus a scheduled FOMC decision day, a CPI day and an NFP day. "
           "Walk-forward by year, test years 2019 to 2026. Gain is the baseline's Brier score less the flagged model's, per session "
           "date; positive means the flags help.\n\n"
           f"**Do the flags add (test 21)?** {'**Yes**' if adds else '**No**'}. The rule: on both builds the gain is at least 1.96 "
           "standard errors above zero on 2019 to 2023 and above zero on 2024 to 2026.\n\n## The baseline was reproduced\n\n"
           "Round three's printed line for test 19 and its five calibration bands on 2024 to 2026 were recomputed and matched the "
           "committed results files character for character on both builds (the script stops otherwise).\n\n"]
    out.append(table(["Build", "Recomputed line (outcome, inputs at, base rate, AUC, Brier of the base rate, Brier of the model, gain, gain 2024 to 2026)"],
                     [[BUILD_LABEL[b], res[b]["baseline_line"].strip("| ").replace(" | ", "; ")] for b in BUILDS]))
    out.append("\n## Test 21: Brier gain from the three flags\n\n" + table(
        ["Build", "Period", "Session dates", "Brier, baseline", "Brier, with flags", "Gain per date (standard error, z)"],
        [[BUILD_LABEL[b], name, res[b]["gain"][name]["dates"], f"{res[b]['brier'][name]['baseline']:.4f}",
          f"{res[b]['brier'][name]['with flags']:.4f}", g(res[b]["gain"][name])] for b in BUILDS for name in PERIODS]))
    out.append("\nAUC over 2019 to 2026: " + "; ".join(
        f"{BUILD_LABEL[b].lower()} {res[b]['auc']['baseline']:.3f} without the flags, {res[b]['auc']['with flags']:.3f} with" for b in BUILDS) + ".\n")

    def cal_table(name: str) -> str:
        body = []
        for b in BUILDS:
            for k, label in GROUPS.items():
                c = res[b]["calibration"][name][k]
                cells = [BUILD_LABEL[b], label, f"{c['without']['rows']} ({c['without']['dates']})", pct(c["without"]["actual"])]
                for key in ("without", "with"):
                    x = c[key]
                    cells += [pct(x["predicted"]), f"{100 * x['gap']:+.1f} (se {100 * x['se']:.1f})", "yes" if x["within"] else "no"]
                body.append(cells)
        return table(["Build", "Days", "Ticker sessions (dates)", "Actual big-range rate", "Predicted, without flags",
                      "Actual less predicted, points", "Within 5 points", "Predicted, with flags", "Actual less predicted, points",
                      "Within 5 points"], body)

    out.append("\n## The calibration check, 2024 to 2026\n\nPer group of ticker sessions: what each model predicted on average and what "
               "happened. The bar is the program's: within 5 points. The standard error of the gap is over dates.\n\n" + cal_table(second))
    out.append("\n## Descriptions (no verdict)\n\n### The same calibration table on 2019 to 2023 and on all eight test years\n\n"
               "Added after the freeze, to show whether a gap on 2024 to 2026 is a habit or a small sample. A description.\n\n"
               "2019 to 2023:\n\n" + cal_table(first) + "\n2019 to 2026:\n\n" + cal_table("2019 to 2026"))
    for b in BUILDS:
        out.append(f"\n### The program's five bands on 2024 to 2026, {BUILD_LABEL[b].lower()}\n\nWithout the flags:\n\n"
                   + res[b]["bands"]["baseline"] + "\nWith the flags:\n\n" + res[b]["bands"]["with flags"])
    body = []
    for b in BUILDS:
        for name in PERIODS:
            body.append([BUILD_LABEL[b], name] + [f"{g(res[b]['gain_by_group'][name][k])}, {res[b]['gain_by_group'][name][k]['dates']} dates"
                                                  for k in GROUPS])
    out.append("\n### Where the gain comes from\n\nThe gain on each kind of day alone.\n\n" + table(
        ["Build", "Period"] + list(GROUPS.values()), body))
    body = []
    for b in BUILDS:
        for name in PERIODS:
            body.append([BUILD_LABEL[b], name, g(res[b]["gain"][name]), g(res[b]["gain_fomc_only"][name]), g(res[b]["gain_0935"][name])])
    out.append("\n### Two variants\n\nThe FOMC flag alone added to the baseline; and the three flags added to round three's inputs at "
               "09:35 (headline test 20's model, against that model without them).\n\n" + table(
        ["Build", "Period", "Three flags (test 21)", "FOMC flag alone", "Three flags on the 09:35 inputs"], body))
    out.append("\nRound three's printed line for the 09:35 model was " + "; ".join(
        f"{'reproduced' if res[b]['line_0935_reproduced'] else 'NOT reproduced'} on the {BUILD_LABEL[b].lower()}" for b in BUILDS) + ".\n")
    body = []
    for b in BUILDS:
        w = res[b]["weights"]
        top = sorted(w.items(), key=lambda kv: -abs(kv[1]))
        body.append([BUILD_LABEL[b]] + [f"{w[c]:+.2f}" for c in FLAGS] + [", ".join(f"{k} {v:+.2f}" for k, v in top[:5])])
    out.append("\n### Standardised weights, one fit on all years\n\nA description, as round three prints it. A weight is per standard "
               "deviation of the input, and a flag that is on for 3% of days has a small standard deviation.\n\n" + table(
        ["Build", "FOMC flag", "CPI flag", "NFP flag", "Largest five weights"], body))

    text = "".join(out)
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "event-flag.md").write_text(text)

    def clean(x):
        if isinstance(x, dict):
            return {str(k): clean(v) for k, v in x.items()}
        if isinstance(x, (list, tuple)):
            return [clean(v) for v in x]
        if isinstance(x, float):
            return None if not math.isfinite(x) else round(x, 7)
        return x
    (HERE / "results" / "event-flag.json").write_text(json.dumps(clean({"adds": adds, "rule": "gain >= 1.96 se on 2019 to 2023 and "
                                                                        "> 0 on 2024 to 2026, on both builds", "builds": res}),
                                                                 indent=1) + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
