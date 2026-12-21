"""Experiment program, round four (prereg.md): walk-forward recalibration. Run after round3.py score.

    (cd docs/superpowers/spikes/2026-12-21-experiment-program && python3 round4.py)
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression

import round3
import score as s1
import score2
from score import LATE, YEARS, bands, brier_gain, load, logit, mean_se, num, table, z_of

HERE = Path(__file__).resolve().parent
CAL_YEARS = [y for y in YEARS if y >= 2021]


def recalibrate(t: pd.DataFrame, p: str, y: str) -> pd.DataFrame:
    parts = []
    for year in CAL_YEARS:
        past, now = t[t["year"] < year], t[t["year"] == year].copy()
        iso = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip").fit(past[p], past[y])
        now["p_cal"] = iso.predict(now[p])
        parts.append(now)
    return pd.concat(parts)


def main() -> int:
    out, rows = [], []
    levels = load("levels")
    levels["ratio"] = np.log(levels["dist_atr"].clip(lower=1e-4) / levels["risk_atr"])
    levels["is_card"] = (levels["kind"] == "card").astype(float)
    cols, parts = ["ratio", "dist_atr", "risk_atr", "entry_minute", "is_card"], []
    for year in YEARS:
        tr, te = levels[levels["year"] < year], levels[levels["year"] == year].copy()
        te["p"] = logit().fit(tr[cols].to_numpy(), tr["reached"]).predict_proba(te[cols].to_numpy())[:, 1]
        te["p_base"] = tr["reached"].mean()
        parts.append(te)
    e1 = pd.concat(parts)
    checks = load("checks")
    e4 = score2.check_model(checks, 15)
    base = {y: checks[(checks["minutes"] == 15) & (checks["year"] < y)]["stop_first"].mean() for y in YEARS}
    e4["p_base"] = e4["year"].map(base)
    d1 = round3.walk(round3.day_frame(), "big_range", round3.AT_OPEN)
    for number, (label, frame, y) in enumerate((("At the fill: a level reached before the stop (E1, distance plus)", e1, "reached"),
                                                ("15 minutes in: stopped before T1 (E4)", e4, "stop_first"),
                                                ("At the open: session range of 1 ATR or more (D1)", d1, "big_range")), start=25):
        c = recalibrate(frame, "p", y)
        m, se, lt = brier_gain(c, "p_base", "p_cal", y)
        m2, se2, lt2 = brier_gain(c, "p", "p_cal", y)
        s1.test(number, f"Round four, recalibrated: {label} (Brier gain over the base rate)", m, se, lt, "Brier")
        late = c[c["year"].isin(LATE)]
        raw, cal = bands(late, "p", y), bands(late, "p_cal", y)
        worst_raw = max(abs(float(r[4])) for r in raw)
        worst_cal = max(abs(float(r[4])) for r in cal)
        ready = bool(z_of(m, se) >= 1.96 and lt > 0 and worst_cal <= 5.0)
        rows.append([label, f"{num(m, 4)} (z {num(z_of(m, se), 1)})", f"{num(m2, 4)} (z {num(z_of(m2, se2), 1)})",
                     f"{worst_raw:.1f}", f"{worst_cal:.1f}", "**yes**" if ready else "no"])
        out.append(f"\n### {label}: bands on 2024 to 2026 after recalibration\n\n" + table(
            ["Predicted band", "Rows", "Mean predicted", "Actual", "Actual less predicted (points)"], cal))
    tests = [t for t in json.loads((s1.BASE / "results" / "tests-final.json").read_text()) if t["n"] <= 24] + s1.TESTS
    order = sorted(range(len(tests)), key=lambda i: tests[i]["p"])
    alive = True
    for rank, i in enumerate(order):
        alive = alive and tests[i]["p"] <= 0.05 / (len(tests) - rank)
        tests[i]["holm"] = alive
    tests.sort(key=lambda r: r["n"])
    head = ("# Experiment program, round four: walk-forward recalibration\n\nRules: `prereg.md`, \"Round four\". Test years 2021 to "
            "2026; each year's recalibration is fitted on the model's out-of-sample predictions for the earlier test years.\n\n"
            + table(["Predictor", "Recalibrated gain over the base rate", "Recalibrated against raw", "Worst band before (points)",
                     "Worst band after (points)", "Ready to print"], rows)
            + f"\nHeadline tests 25 to 27 hold: {[t['n'] for t in tests if t['n'] >= 25 and t['holds']]}; pass Holm over all "
              f"{len(tests)}: {[t['n'] for t in tests if t['n'] >= 25 and t['holm']]}. Tests holding overall: "
              f"{sum(t['holds'] for t in tests)} of {len(tests)}; passing Holm: {sum(t['holm'] for t in tests)}.\n")
    (s1.BASE / "results" / "results-round-four.md").write_text(head + "".join(out))
    (s1.BASE / "results" / "tests-final.json").write_text(json.dumps(tests, indent=1, default=float) + "\n")
    print(head + "".join(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
