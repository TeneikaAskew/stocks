"""Evaluator for the fairer-yardstick round: applies prereg.md's rules P, F and E,
the ATR check and Holm to the runs sim2.py and the clusters command wrote.

    python3 docs/superpowers/spikes/2026-12-13-fairer-yardstick/evaluate2.py \
        --baseline <baseline trades.csv> --runs <sim2 out dir> --round-one <round one out dir> \
        --clusters-touch <dir> --clusters-next-open <dir> --out <dir>

Writes results.json and results.md. No rule, threshold or variant is chosen
here by hand: every choice among parameter values is made on the fitting
blocks by the code below.
"""
from __future__ import annotations

import argparse
import itertools
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

BLOCKS = 5
FIT = ("P1", "P2")
TEST = ("P3", "P4", "P5")
Z_BAR = 1.96
ALPHA = 0.025
MIN_TRADES = 100
POWER_SE = 2.8
KEY = ["symbol", "day", "side"]
FROZEN_ON = "2026-12-02"
TRAIL_K = ("0.25", "0.50", "0.75", "1.00")
STOP_K = ("0.15", "0.25", "0.35", "0.50", "0.75", "1.00")
TIME_N = (15, 30, 60, 90, 120)


def blocks_of(days) -> dict[str, str]:
    days = sorted(days)
    size = len(days) // BLOCKS
    kept = days[len(days) - size * BLOCKS:]
    return {day: f"P{i // size + 1}" for i, day in enumerate(kept)}


def upper_tail(z: float) -> float:
    return 0.5 * math.erfc(z / math.sqrt(2.0)) if math.isfinite(z) else 1.0


def load_ledger(path: Path) -> pd.DataFrame:
    frame = pd.concat([pd.read_csv(f) for f in sorted(path.glob("trades-*.csv"))], ignore_index=True)
    frame["traded"] = frame["traded"].astype(bool)
    return frame


class Yardstick:
    """Date-level statistics over the test blocks (or the fitting blocks)."""

    def __init__(self, block: dict[str, str]):
        self.block = block
        self.days = sorted(block)
        self.block_of = pd.Series(block).reindex(self.days)

    def by_date(self, days: pd.Series, values) -> pd.Series:
        return (pd.Series(np.asarray(values, dtype=float), index=days.to_numpy())
                .groupby(level=0).sum().reindex(self.days, fill_value=0.0))

    def count(self, days: pd.Series) -> pd.Series:
        return self.by_date(days, np.ones(len(days)))

    def _days(self, blocks) -> np.ndarray:
        return self.block_of.isin(blocks).to_numpy()

    def date_test(self, d: pd.Series, blocks=TEST) -> dict:
        """Mean of a per-date series, its standard error, and the block means."""
        mask = self._days(blocks)
        x = d.to_numpy()[mask]
        n = len(x)
        mean = float(x.mean())
        se = float(x.std(ddof=1) / math.sqrt(n))
        z = mean / se if se > 0 else float("nan")
        per_block = {b: float(d.to_numpy()[self._days([b])].mean()) for b in blocks}
        return {"estimate": mean, "se": se, "z": z, "p": upper_tail(z), "blocks": per_block,
                "blocks_positive": int(sum(v > 0 for v in per_block.values())), "dates": n}

    def ratio_diff(self, num_a, n_a, num_b=None, n_b=None, blocks=TEST) -> dict:
        """R per trade of A (less that of B when given), date-clustered."""
        mask = self._days(blocks)

        def part(num, cnt):
            x, c = num.to_numpy()[mask], cnt.to_numpy()[mask]
            total = c.sum()
            if total == 0:
                return float("nan"), np.zeros(len(x)), 0
            ratio = x.sum() / total
            return float(ratio), (x - ratio * c) / total, int(total)

        r_a, e_a, t_a = part(num_a, n_a)
        if num_b is None:
            estimate, e, r_b, t_b = r_a, e_a, None, None
        else:
            r_b, e_b, t_b = part(num_b, n_b)
            estimate, e = r_a - r_b, e_a - e_b
        n = len(e)
        se = float(math.sqrt(n / (n - 1) * float((e ** 2).sum())))
        z = estimate / se if se > 0 and math.isfinite(estimate) else float("nan")
        per_block = {}
        for b in blocks:
            m = self._days([b])
            ca = n_a.to_numpy()[m].sum()
            va = num_a.to_numpy()[m].sum() / ca if ca else float("nan")
            if num_b is None:
                per_block[b] = float(va)
            else:
                cb = n_b.to_numpy()[m].sum()
                vb = num_b.to_numpy()[m].sum() / cb if cb else float("nan")
                per_block[b] = float(va - vb)
        return {"estimate": float(estimate), "se": se, "z": z, "p": upper_tail(z), "blocks": per_block,
                "blocks_positive": int(sum(v > 0 for v in per_block.values() if math.isfinite(v))),
                "a": r_a, "b": r_b, "trades_a": t_a, "trades_b": t_b}


def passes(stat: dict) -> bool:
    return bool(math.isfinite(stat["z"]) and stat["z"] >= Z_BAR and stat["blocks_positive"] >= 2)


def terciles(values: pd.Series) -> tuple[float, float]:
    lo, hi = np.nanquantile(values.to_numpy(dtype=float), [1 / 3, 2 / 3])
    return float(lo), float(hi)


def holm(tests: list[dict], key: str) -> None:
    """Marks each judged test's ``holm_<key>`` by step-down at ALPHA."""
    judged = [t for t in tests if t["judged"]]
    order = sorted(judged, key=lambda t: t[key]["p"])
    m = len(order)
    alive = True
    for i, t in enumerate(order):
        alive = alive and t[key]["p"] <= ALPHA / (m - i)
        t[f"holm_{key}"] = bool(alive)
        t[f"holm_bar_{key}"] = ALPHA / (m - i)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--baseline", required=True)
    p.add_argument("--runs", required=True)
    p.add_argument("--round-one", required=True)
    p.add_argument("--clusters-touch", required=True)
    p.add_argument("--clusters-next-open", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    runs, one, out = Path(a.runs), Path(a.round_one), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    baseline = pd.read_csv(a.baseline)
    baseline["traded"] = baseline["traded"].astype(bool)
    block = blocks_of(baseline["day"].unique())
    ys = Yardstick(block)
    base = baseline[baseline["traded"] & baseline["day"].isin(block)].copy()
    base["block"] = base["day"].map(block)
    base["atr_r"] = base["ratchet_r"] * base["risk_atr"]
    base_num = ys.by_date(base["day"], base["ratchet_r"])
    base_atr = ys.by_date(base["day"], base["atr_r"])
    base_n = ys.count(base["day"])
    result: dict = {"blocks": {}, "checks": {}, "choices": {}, "tests": [], "descriptive": {}}
    for name in [f"P{i + 1}" for i in range(BLOCKS)]:
        days = [d for d in ys.days if block[d] == name]
        rows = base[base["block"] == name]
        result["blocks"][name] = {"first": days[0], "last": days[-1], "dates": len(days), "trades": int(len(rows)),
                                  "r_per_day": float(rows["ratchet_r"].sum() / len(days)),
                                  "r_per_trade": float(rows["ratchet_r"].mean())}
    test_base = base[base["block"].isin(TEST)]
    result["baseline_test"] = {"trades": int(len(test_base)),
                               "r_per_day": ys.date_test(base_num),
                               "r_per_trade": ys.ratio_diff(base_num, base_n)}

    # ── Checks ──
    parity = load_ledger(runs / "parity")
    merged = baseline.merge(parity[KEY + ["traded", "ratchet_r", "hold_r", "t1_or_loss_r"]], on=KEY,
                            how="inner", suffixes=("", "_other"))
    both = merged[merged["traded"] & merged["traded_other"]]
    result["checks"]["parity"] = {
        "rows_compared": int(len(merged)), "traded_baseline": int(baseline["traded"].sum()),
        "traded_parity": int(parity["traded"].sum()),
        "traded_equal": bool((merged["traded"] == merged["traded_other"]).all()),
        "ratchet_r_equal": bool(np.allclose(both["ratchet_r"], both["ratchet_r_other"], rtol=0, atol=1e-12))}
    paired = pd.concat([pd.read_csv(f) for f in sorted(runs.glob("paired-*.csv"))], ignore_index=True)
    check = paired.merge(base[KEY + ["ratchet_r", "hold_r", "t1_or_loss_r", "risk_atr"]], on=KEY, how="outer",
                         suffixes=("", "_ledger"), indicator=True)
    result["checks"]["paired_rows"] = {
        "paired_rows": int(len(paired)), "baseline_trades_all_dates": int(baseline["traded"].sum()),
        "matched_in_blocks": int((check["_merge"] == "both").sum()),
        "ratchet_max_abs_diff": float((check["ratchet_r"] - check["ratchet_r_ledger"]).abs().max()),
        "hold_max_abs_diff": float((check["hold_r"] - check["hold_r_ledger"]).abs().max()),
        "t1_max_abs_diff": float((check["t1_r"] - check["t1_or_loss_r"]).abs().max())}
    paired = paired[paired["day"].isin(block)].copy()
    paired["block"] = paired["day"].map(block)

    tests: list[dict] = []

    def record(group: str, ident: str, label: str, rule: str, day: dict, trade: dict, trades: int, *,
               atr_day: dict | None = None, atr_trade: dict | None = None, deciding: str = "day",
               never_kept: bool = False, note: str = "", extra: dict | None = None) -> dict:
        t = {"group": group, "id": ident, "label": label, "rule": rule, "day": day, "trade": trade,
             "test_trades": trades, "atr_day": atr_day, "atr_trade": atr_trade, "deciding": deciding,
             "never_kept": never_kept, "note": note, "judged": trades >= MIN_TRADES}
        if extra:
            t.update(extra)
        tests.append(t)
        return t

    # ── Groups A and B: paired on the baseline's own trades ──
    def paired_test(column: str, risk=None, blocks=TEST) -> dict:
        rows = paired[paired[column].notna()]
        diff = rows[column] - rows["ratchet_r"]
        num, cnt = ys.by_date(rows["day"], diff), ys.count(rows["day"])
        res = {"day": ys.date_test(num, blocks), "trade": ys.ratio_diff(num, cnt, blocks=blocks),
               "pairs": int(rows["block"].isin(blocks).sum()),
               "variant_r_per_trade": float(rows.loc[rows["block"].isin(blocks), column].mean()),
               "baseline_r_per_trade": float(rows.loc[rows["block"].isin(blocks), "ratchet_r"].mean()),
               "changed_trades": int((diff[rows["block"].isin(blocks)].abs() > 1e-12).sum())}
        if risk is not None:
            variant_risk = rows[risk] if isinstance(risk, str) else risk
            atr_diff = rows[column] * variant_risk - rows["ratchet_r"] * rows["risk_atr"]
            atr_num = ys.by_date(rows["day"], atr_diff)
            res["atr_day"] = ys.date_test(atr_num, blocks)
            res["atr_trade"] = ys.ratio_diff(atr_num, cnt, blocks=blocks)
        return res

    def add_paired(group: str, ident: str, label: str, column: str, risk=None, note: str = "") -> None:
        r = paired_test(column, risk)
        record(group, ident, label, "P", r["day"], r["trade"], r["pairs"], atr_day=r.get("atr_day"),
               atr_trade=r.get("atr_trade"), note=note,
               extra={"variant_r_per_trade": r["variant_r_per_trade"],
                      "baseline_r_per_trade": r["baseline_r_per_trade"], "changed_trades": r["changed_trades"]})

    def choose(columns: dict, risk_of=None, atr: bool = False) -> tuple[str, dict]:
        """The parameter value with the highest mean per-date paired difference on the fitting blocks."""
        scores = {}
        for value, column in columns.items():
            r = paired_test(column, risk_of(value) if risk_of else None, blocks=FIT)
            scores[value] = r["atr_day"]["estimate"] if atr else r["day"]["estimate"]
        return max(scores, key=scores.get), scores

    add_paired("A", "A1", "Hold to the close (hold-v1)", "hold_r")
    add_paired("A", "A2", "Out at T1 or the stop (t1-or-loss-v1)", "t1_r")
    add_paired("A", "A3", "Half off at T1, half under the ratchet", "a3")
    add_paired("A", "A4", "Half off at T1, half held with the stop at the fill", "a4")
    add_paired("A", "A5", "Thirds at T1 and T2, last third under the ratchet", "a5")
    k, scores = choose({k: f"a6_{k}" for k in TRAIL_K})
    result["choices"]["A6_trail_k"] = {"chosen": k, "fit_mean_diff_per_date": scores}
    add_paired("A", "A6", f"ATR trail, {k} ATR (chosen on P1 and P2)", f"a6_{k}")
    result["descriptive"]["A6_all"] = {k: paired_test(f"a6_{k}") for k in TRAIL_K}
    add_paired("A", "A7", "Ratchet plus out on the opposite side's confirmed close", "a7")
    add_paired("A", "A8", "E11: out on a five-minute close back through the trigger before T1", "a8")
    add_paired("A", "A9", "E11: out at 12:00 if T1 is untouched", "a9")
    add_paired("A", "A10", "E11: nearest level ahead as the first rung", "a10")
    add_paired("A", "A11", "E11: a third off at the nearest level ahead", "a11")
    result["descriptive"]["near_level"] = {
        "trades": int(len(paired)), "with_a_level_before_t1": int(paired["near_level"].notna().sum()),
        "level_set_unavailable": int((paired["level_set"] != "ok").sum())}

    k, scores = choose({k: f"b1_{k}" for k in STOP_K}, risk_of=lambda k: float(k), atr=True)
    result["choices"]["B1_stop_k"] = {"chosen": k, "fit_mean_atr_diff_per_date": scores}
    add_paired("B", "B1", f"Stop {k} ATR from the fill (chosen on P1 and P2)", f"b1_{k}", risk=float(k))
    result["descriptive"]["B1_all"] = {k: paired_test(f"b1_{k}", float(k)) for k in STOP_K}
    add_paired("B", "B2", "five-minute-floored-v1 stop", "b2", risk="b2_risk_atr")
    for ident, prefix, label in (("B3", "b3", "Time stop: out after N minutes if T1 is untouched"),
                                 ("B4", "b4", "Time stop: out after N minutes if behind the fill")):
        n, scores = choose({n: f"{prefix}_{n}" for n in TIME_N})
        result["choices"][f"{ident}_minutes"] = {"chosen": n, "fit_mean_diff_per_date": scores}
        add_paired("B", ident, f"{label}, N = {n} (chosen on P1 and P2)", f"{prefix}_{n}")
        result["descriptive"][f"{ident}_all"] = {n: paired_test(f"{prefix}_{n}") for n in TIME_N}

    # ── Group C: the prior-month 50% cluster ──
    for ident, path, label in (("C1", a.clusters_touch, "Prior-month 50% cluster before 11:00, touch fill"),
                               ("C2", a.clusters_next_open, "Prior-month 50% cluster before 11:00, next-open fill")):
        entries = pd.read_csv(Path(path) / "entries.csv")
        morning = entries[entries["before_11"].astype(bool) & entries["day"].isin(block)].copy()
        morning["block"] = morning["day"].map(block)
        pm = morning[morning["kind"] == "PM50 cluster"]
        other = morning[morning["kind"] != "PM50 cluster"]
        num, cnt = ys.by_date(pm["day"], pm["r"]), ys.count(pm["day"])
        # The cluster's stop is not the baseline's, so the ATR check applies: R times the risk in ATR.
        pm_atr = ys.by_date(pm["day"], pm["r"] * (pm["entry"] - pm["stop"]).abs() / pm["atr"])
        record("C", ident, label, "E (added entry)", ys.date_test(num), ys.ratio_diff(num, cnt),
               int(pm["block"].isin(TEST).sum()),
               atr_day=ys.date_test(pm_atr), atr_trade=ys.ratio_diff(pm_atr, cnt),
               note="found on all ten years on 2026-11-29; P3 to P5 is not untouched by that search",
               extra={"by_block_trades": pm.groupby("block").size().to_dict(),
                      "by_block_r_per_trade": pm.groupby("block")["r"].mean().to_dict()})
        o_num, o_cnt = ys.by_date(other["day"], other["r"]), ys.count(other["day"])
        after = entries[entries["before_11"].astype(bool) & (entries["kind"] == "PM50 cluster")
                        & (entries["day"] > FROZEN_ON)]
        result["descriptive"][f"{ident}_control_other_clusters"] = {
            "trades": int(other["block"].isin(TEST).sum()), "r_per_day": ys.date_test(o_num),
            "r_per_trade": ys.ratio_diff(o_num, o_cnt)}
        result["descriptive"][f"{ident}_after_freeze"] = {
            "since": FROZEN_ON, "entries": int(len(after)),
            "r": [float(v) for v in after["r"]], "days": list(after["day"])}

    # ── Group D: Strat entries ──
    for family, name, has_atr in (("dt", "at the trigger, brief plan", False),
                                  ("dl", "at any brief level, setup-bar stop", True)):
        for tf in (5, 15, 60):
            for tfc in (False, True):
                run = f"{family}-{tf}{'-tfc' if tfc else ''}"
                ledger = load_ledger(runs / run)
                rows = ledger[ledger["traded"] & ledger["day"].isin(block)].copy()
                rows["block"] = rows["day"].map(block)
                num, cnt = ys.by_date(rows["day"], rows["ratchet_r"]), ys.count(rows["day"])
                day = ys.date_test(num - base_num)
                trade = ys.ratio_diff(num, cnt, base_num, base_n)
                atr_day = atr_trade = None
                if has_atr:
                    atr_num = ys.by_date(rows["day"], rows["ratchet_r"] * rows["risk_atr"])
                    atr_day = ys.date_test(atr_num - base_atr)
                    atr_trade = ys.ratio_diff(atr_num, cnt, base_atr, base_n)
                test_rows = rows[rows["block"].isin(TEST)]
                patterns = {}
                for pattern, part in test_rows.groupby("pattern"):
                    p_num, p_cnt = ys.by_date(part["day"], part["ratchet_r"]), ys.count(part["day"])
                    stat = ys.ratio_diff(p_num, p_cnt)
                    patterns[pattern] = {"trades": int(len(part)), "r_per_trade": stat["estimate"],
                                         "se": stat["se"], "t1_reach": float((part["ratchet_max_rung"] >= 1).mean())}
                record("D", f"D-{'T' if family == 'dt' else 'L'} {tf}m{' TFC' if tfc else ''}",
                       f"Strat 2-1-2, 3-1-2, 2-2 on {tf} minute bars {name}"
                       f"{', with intraday continuity' if tfc else ''}",
                       "E", day, trade, int(len(test_rows)), atr_day=atr_day, atr_trade=atr_trade,
                       extra={"own_r_per_day": ys.date_test(num), "own_r_per_trade": ys.ratio_diff(num, cnt),
                              "patterns": patterns, "t1_reach": float((test_rows["ratchet_max_rung"] >= 1).mean()),
                              "mean_risk_atr": float(test_rows["risk_atr"].mean())})

    # ── Group E: filters, kept against dropped ──
    feats = pd.concat([pd.read_csv(f) for f in sorted((one / "sim").glob("features-*.csv"))], ignore_index=True)
    ftfc = pd.concat([pd.read_csv(f) for f in sorted((one / "ftfc").glob("ftfc-*.csv"))], ignore_index=True)
    volume = pd.concat([pd.read_csv(f) for f in sorted(runs.glob("volume-*.csv"))], ignore_index=True)
    feats = feats.merge(ftfc[["symbol", "day", "available", "label_1d"]], on=["symbol", "day"], how="left")
    feats = feats.merge(volume, on=["symbol", "day"], how="left")
    feats["gap_atr"] = (feats["open_0930"] - feats["prior_close"]) / feats["atr"]
    feats["block"] = feats["day"].map(block)
    gap_lo, _ = terciles(feats.loc[feats["block"].isin(FIT), "gap_atr"].abs())
    b = base.merge(feats.drop(columns=["block", "atr"]), on=["symbol", "day"], how="left", validate="m:1")
    b = b.merge(paired[KEY + ["entry_rvol"]], on=KEY, how="left", validate="1:1")
    assert len(b) == len(base)
    sign = np.where(b["side"] == "CALL", 1, -1)
    fit_rows = b["block"].isin(FIT)

    def kept_dropped(keep: pd.Series, have: pd.Series, blocks=TEST, value: str = "ratchet_r") -> dict:
        keep = keep.fillna(False).astype(bool) & have
        drop = have & ~keep
        k_num, k_cnt = ys.by_date(b.loc[keep, "day"], b.loc[keep, value]), ys.count(b.loc[keep, "day"])
        d_num, d_cnt = ys.by_date(b.loc[drop, "day"], b.loc[drop, value]), ys.count(b.loc[drop, "day"])
        in_blocks = b["block"].isin(blocks)
        return {"trade": ys.ratio_diff(k_num, k_cnt, d_num, d_cnt, blocks), "day": ys.date_test(-d_num, blocks),
                "kept_trades": int((keep & in_blocks).sum()), "dropped_trades": int((drop & in_blocks).sum()),
                "missing": int((~have & in_blocks).sum()),
                "kept_r_per_day": float(k_num.to_numpy()[ys._days(blocks)].mean())}

    factors: dict[str, tuple] = {}

    def add_filter(ident: str, label: str, keep: pd.Series, have: pd.Series | None = None, *,
                   atr_check: bool = False, group: str = "E", never_kept: bool = False, note: str = "") -> dict:
        have = pd.Series(True, index=b.index) if have is None else have
        r = kept_dropped(keep, have)
        atr_trade = kept_dropped(keep, have, value="atr_r")["trade"] if atr_check else None
        return record(group, ident, label, "F", r["day"], r["trade"], min(r["kept_trades"], r["dropped_trades"]),
                      atr_trade=atr_trade, deciding="trade", never_kept=never_kept, note=note,
                      extra={"kept_trades": r["kept_trades"], "dropped_trades": r["dropped_trades"],
                             "missing": r["missing"], "kept_r_per_day": r["kept_r_per_day"]})

    def fitted_form(forms: dict, have: pd.Series) -> tuple[str, dict]:
        scores = {name: kept_dropped(keep, have, blocks=FIT)["trade"]["z"] for name, keep in forms.items()}
        usable = {k: v for k, v in scores.items() if math.isfinite(v)}
        return max(usable, key=usable.get), scores

    keep = b["symbol"] != "IWM"
    add_filter("E1", "Drop IWM (keep SPY and QQQ)", keep)
    factors["E1 not IWM"] = (keep, pd.Series(True, index=b.index))

    have_gap = b["gap_atr"].notna()
    with_gap = np.sign(b["gap_atr"]) == sign
    add_filter("E2a", "With the gap (any size)", with_gap, have_gap)
    factors["E2a with the gap"] = (with_gap, have_gap)
    add_filter("E2b", f"With the gap, gap at least {gap_lo:.3f} ATR (fitted lower tercile)",
               with_gap & (b["gap_atr"].abs() >= gap_lo), have_gap)

    have_label = b["available"].fillna(False).astype(bool) & b["label_1d"].isin(["1", "2U", "2D", "3"])
    agrees = ((b["side"] == "CALL") & (b["label_1d"] == "2U")) | ((b["side"] == "PUT") & (b["label_1d"] == "2D"))
    add_filter("E3a", "Prior day's bar agrees (CALL after 2U, PUT after 2D)", agrees, have_label)
    factors["E3a prior day agrees"] = (agrees, have_label)
    cls = b["label_1d"].astype(str)
    directional = cls.isin(["2U", "2D"])
    cls = cls.where(~directional, cls + np.where(agrees, " with", " against"))
    fit_base_mean = float(b.loc[fit_rows & have_label, "ratchet_r"].mean())
    fit_by_class = b[fit_rows & have_label].groupby(cls[fit_rows & have_label])["ratchet_r"].agg(["mean", "size"])
    kept_classes = sorted(fit_by_class.index[fit_by_class["mean"] > fit_base_mean])
    result["choices"]["E3b_classes"] = {"fit_baseline_r_per_trade": fit_base_mean, "kept": kept_classes,
                                        "fit_by_class": fit_by_class.reset_index().to_dict("records")}
    add_filter("E3b", f"Prior day's bar, fitted classes kept: {', '.join(kept_classes)}",
               cls.isin(kept_classes), have_label)

    lo, hi = terciles(b.loc[fit_rows, "risk_atr"])
    width_forms = {"skip narrow": b["risk_atr"] >= lo, "skip wide": b["risk_atr"] < hi,
                   "narrow only": b["risk_atr"] < lo, "wide only": b["risk_atr"] >= hi,
                   "middle only": (b["risk_atr"] >= lo) & (b["risk_atr"] < hi)}
    everyone = pd.Series(True, index=b.index)
    form, scores = fitted_form(width_forms, everyone)
    result["choices"]["E4_stop_width"] = {"cuts_risk_atr": [lo, hi], "chosen": form, "fit_z": scores}
    add_filter("E4", f"Stop width: {form} (cuts {lo:.3f} and {hi:.3f} ATR, fitted)", width_forms[form],
               atr_check=True)
    factors[f"E4 stop width, {form}"] = (width_forms[form], everyone)
    result["descriptive"]["E4_all_forms"] = {name: {k: v for k, v in kept_dropped(keep, everyone).items()}
                                             for name, keep in width_forms.items()}

    volume_scores = {}
    for ident, column, label in (("E5a", "pre_rvol", "Premarket relative volume"),
                                 ("E5b", "entry_rvol", "Relative volume into the entry")):
        have = b[column].notna()
        lo, hi = terciles(b.loc[fit_rows & have, column])
        forms = {"skip low": b[column] >= lo, "skip high": b[column] < hi,
                 "low only": b[column] < lo, "high only": b[column] >= hi}
        form, scores = fitted_form(forms, have)
        result["choices"][f"{ident}_volume"] = {"cuts": [lo, hi], "chosen": form, "fit_z": scores}
        add_filter(ident, f"{label}: {form} (cuts {lo:.2f} and {hi:.2f}, fitted)", forms[form], have)
        volume_scores[ident] = (scores[form], f"{ident} {label.lower()}, {form}", forms[form], have)
        result["descriptive"][f"{ident}_all_forms"] = {name: kept_dropped(keep, have) for name, keep in forms.items()}
    best_volume = max(volume_scores.values(), key=lambda v: v[0])
    factors[best_volume[1]] = (best_volume[2], best_volume[3])

    # ── Group F: two-factor combinations ──
    pair_scores = {}
    for (name_a, (keep_a, have_a)), (name_b, (keep_b, have_b)) in itertools.combinations(factors.items(), 2):
        have = have_a & have_b
        keep = keep_a.fillna(False).astype(bool) & keep_b.fillna(False).astype(bool)
        pair_scores[(name_a, name_b)] = (kept_dropped(keep, have, blocks=FIT)["trade"]["z"], keep, have)
    best = max((k for k in pair_scores if math.isfinite(pair_scores[k][0])), key=lambda k: pair_scores[k][0])
    result["choices"]["F1_pair"] = {"chosen": list(best),
                                    "fit_z": {" + ".join(k): v[0] for k, v in pair_scores.items()}}
    add_filter("F1", f"Fitted pair: {best[0]} and {best[1]}", pair_scores[best][1], pair_scores[best][2], group="F")
    single = {t["id"]: t for t in tests if t["group"] == "E"}
    survivors = [name for name in factors if passes(single[name.split()[0]]["trade"])
                 and single[name.split()[0]]["judged"]]
    result["choices"]["F2_survivors"] = survivors
    for i, (name_a, name_b) in enumerate(itertools.combinations(survivors, 2), start=1):
        key = (name_a, name_b) if (name_a, name_b) in pair_scores else (name_b, name_a)
        add_filter(f"F2.{i}", f"Survivor pair: {name_a} and {name_b}", pair_scores[key][1], pair_scores[key][2],
                   group="F", never_kept=True, note="pair chosen with the test blocks in view")

    # ── Holm and the verdicts ──
    holm(tests, "day")
    holm(tests, "trade")
    for t in tests:
        deciding = t[t["deciding"]]
        raw = passes(deciding)
        atr_stats = [s for s in (t["atr_day"], t["atr_trade"]) if s is not None]
        atr_stat = (t["atr_day"] if t["deciding"] == "day" else t["atr_trade"]) if atr_stats else None
        atr_ok = True if atr_stat is None else passes(atr_stat)
        t["raw_pass"] = raw
        t["atr_pass"] = None if atr_stat is None else atr_ok
        t["other_metric_raw_pass"] = passes(t["trade" if t["deciding"] == "day" else "day"])
        t["detectable_edge"] = POWER_SE * deciding["se"]
        if not t["judged"]:
            t["verdict"] = "TOO FEW"
        elif raw and atr_ok and t.get(f"holm_{t['deciding']}") and not t["never_kept"]:
            t["verdict"] = "KEPT"
        elif raw and atr_ok:
            t["verdict"] = "CANDIDATE"
        else:
            t["verdict"] = "REJECTED"
    result["tests"] = tests
    result["holm"] = {"judged_tests": int(sum(t["judged"] for t in tests)), "alpha": ALPHA}

    def clean(value):
        if isinstance(value, dict):
            return {str(k): clean(v) for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [clean(v) for v in value]
        if isinstance(value, (np.floating, float)):
            return None if not math.isfinite(float(value)) else float(value)
        if isinstance(value, (np.integer,)):
            return int(value)
        if isinstance(value, (np.bool_,)):
            return bool(value)
        return value
    (out / "results.json").write_text(json.dumps(clean(result), indent=1))

    # ── The table ──
    def f(v, digits=3):
        return "n/a" if v is None or not math.isfinite(v) else f"{v:+.{digits}f}"

    def blocks_text(stat):
        return " / ".join(f(stat["blocks"][bk]) for bk in TEST)

    lines = ["# Fairer yardstick: results", "",
             f"Judged tests: {result['holm']['judged_tests']}. Test blocks P3 to P5, "
             f"{result['baseline_test']['r_per_day']['dates']} dates, {result['baseline_test']['trades']} baseline "
             f"trades, baseline {f(result['baseline_test']['r_per_day']['estimate'])} R per day and "
             f"{f(result['baseline_test']['r_per_trade']['estimate'])} R per trade.", "",
             "Per day: the difference from the baseline per date (for a filter: what dropping its dropped trades "
             "adds per date). Per trade: the difference in R per trade (for a filter: kept less dropped). "
             "z in brackets; blocks are P3 / P4 / P5.", "",
             "| Id | Experiment | Rule | Trades | R per day, difference (z) | by block | R per trade, difference (z) "
             "| by block | ATR check | Catchable edge | Verdict |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for t in tests:
        atr = "n/a" if t["atr_pass"] is None else ("pass" if t["atr_pass"] else "fail")
        unit = "R per day" if t["deciding"] == "day" else "R per trade"
        lines.append(
            f"| {t['id']} | {t['label']} | {t['rule']} | {t['test_trades']} "
            f"| {f(t['day']['estimate'])} ({f(t['day']['z'], 2)}) | {blocks_text(t['day'])} "
            f"| {f(t['trade']['estimate'])} ({f(t['trade']['z'], 2)}) | {blocks_text(t['trade'])} "
            f"| {atr} | {t['detectable_edge']:.3f} {unit} | {t['verdict']} |")
    (out / "results.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    print(json.dumps(clean(result["checks"]), indent=1))
    print(json.dumps(clean(result["choices"]), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
