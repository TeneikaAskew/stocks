"""Evaluator for the next intraday round: prereg.md's rules P, K and N, Holm and the power test,
from the committed ``data/`` folder alone (no bar export needed).

    python3 docs/superpowers/spikes/2026-12-13-next-round/evaluate3.py \
        --data docs/superpowers/spikes/2026-12-13-next-round/data \
        --out docs/superpowers/spikes/2026-12-13-next-round/results

Writes results.json and results.md. Every choice among forms, classes or
sides is made on the fitting blocks by the code below.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pandas as pd

ALL = ("P1", "P2", "P3", "P4", "P5")
FIT = ("P1", "P2")
TEST = ("P3", "P4", "P5")
Z_BAR = 1.96
Z_BAR_N = 2.58
ALPHA = 0.05
MIN_BLOCK = 100
DRAWS = 500
SEED = 20261213
POWER_FLAG = 0.70
INJECT_P = 0.03
INJECT_K = 0.05
EXIT_NAMES = ("ratchet", "hold", "partial_runner", "partial_be", "trail050", "trail100", "closeback", "noon")
STOP_NAMES = ("structural", "five", "quarter")
EXIT_LABEL = {"ratchet": "Ratchet (baseline)", "hold": "Hold to the close",
              "partial_runner": "Half at T1, half under the ratchet",
              "partial_be": "Half at T1, half held with the stop at the fill", "trail050": "ATR trail 0.5",
              "trail100": "ATR trail 1.0", "closeback": "Out on a five-minute close back through the trigger",
              "noon": "Out at 12:00"}
STOP_LABEL = {"structural": "structural (baseline)", "five": "five-minute floored", "quarter": "0.25 ATR"}
STEP1 = [("1.1", "hold", "structural"), ("1.2", "partial_runner", "structural"),
         ("1.3", "partial_be", "structural"), ("1.4", "trail050", "structural"),
         ("1.5", "trail100", "structural"), ("1.6", "closeback", "structural"), ("1.7", "noon", "structural"),
         ("1.8", "ratchet", "five"), ("1.9", "ratchet", "quarter")]


def blocks_of(days) -> dict[str, str]:
    days = sorted(days)
    size = len(days) // len(ALL)
    kept = days[len(days) - size * len(ALL):]
    return {day: f"P{i // size + 1}" for i, day in enumerate(kept)}


def upper_tail(z: float) -> float:
    return 0.5 * math.erfc(z / math.sqrt(2.0)) if math.isfinite(z) else 1.0


class Dates:
    """Per-date series over the block dates, and their test-block statistics."""

    def __init__(self, block: dict[str, str]):
        self.days = sorted(block)
        self.block = pd.Series(block).reindex(self.days)
        self.mask = {b: (self.block == b).to_numpy() for b in ALL}

    def sums(self, days: pd.Series, values) -> np.ndarray:
        return (pd.Series(np.asarray(values, dtype=float), index=days.to_numpy())
                .groupby(level=0).sum().reindex(self.days, fill_value=0.0).to_numpy())

    def counts(self, days: pd.Series) -> np.ndarray:
        return self.sums(days, np.ones(len(days)))

    def within(self, blocks) -> np.ndarray:
        return self.block.isin(blocks).to_numpy()

    def stat(self, x: np.ndarray, blocks=TEST) -> dict:
        part = x[self.within(blocks)]
        n = len(part)
        mean = float(part.mean())
        se = float(part.std(ddof=1) / math.sqrt(n))
        z = mean / se if se > 0 else float("nan")
        per_block = {b: float(x[self.mask[b]].mean()) for b in blocks}
        return {"estimate": mean, "se": se, "z": z, "p": upper_tail(z), "blocks": per_block,
                "blocks_positive": int(sum(v > 0 for v in per_block.values())), "dates": n}

    def per_block(self, x: np.ndarray, blocks=TEST) -> dict:
        return {b: float(x[self.mask[b]].mean()) for b in blocks}


def holm(rows: list[dict]) -> int:
    judged = [r for r in rows if r["evaluable"]]
    order = sorted(judged, key=lambda r: r["p"])
    m = len(order)
    alive = True
    for i, r in enumerate(order):
        alive = alive and r["p"] <= ALPHA / (m - i)
        r["holm"] = bool(alive)
        r["holm_bar"] = ALPHA / (m - i)
    return m


# ─── Power ─────────────────────────────────────────────────────────────────

def _bisect(detect, lo: float, hi: float) -> float:
    """The smallest effect *detect* finds at least POWER_FLAG of the time (same draws every call)."""
    if detect(hi) < POWER_FLAG:
        return float("nan")
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        if detect(mid) >= POWER_FLAG:
            hi = mid
        else:
            lo = mid
    return hi


def power_p(dates: Dates, days: pd.Series, diffs: pd.Series, z_holm: float) -> dict:
    """Rule P on a variant's own paired differences, centred, with an effect added."""
    in_test = days.map(dates.block).isin(TEST).to_numpy()
    days, diffs = days[in_test], diffs[in_test]
    centred = diffs - diffs.mean()
    d = dates.sums(days, centred)
    c = dates.counts(days)
    rng = np.random.default_rng(SEED)
    picks = []
    for b in TEST:
        where = np.nonzero(dates.mask[b])[0]
        picks.append(where[rng.integers(0, len(where), size=(DRAWS, len(where)))])

    def detect(per_trade: float, per_day: float, bar: float) -> float:
        parts = [d[p] + per_trade * c[p] + per_day for p in picks]
        x = np.concatenate(parts, axis=1)
        mean = x.mean(axis=1)
        se = x.std(axis=1, ddof=1) / math.sqrt(x.shape[1])
        positive = sum((part.mean(axis=1) > 0).astype(int) for part in parts)
        return float(((mean / se >= bar) & (positive >= 2)).mean())

    return {"per_trade": {"effect": INJECT_P, "rule": detect(INJECT_P, 0.0, Z_BAR),
                          "rule_and_holm": detect(INJECT_P, 0.0, z_holm),
                          "effect_at_70": _bisect(lambda e: detect(e, 0.0, Z_BAR), 0.0, 2.0)},
            "per_day": {"effect": INJECT_P, "rule": detect(0.0, INJECT_P, Z_BAR),
                        "rule_and_holm": detect(0.0, INJECT_P, z_holm),
                        "effect_at_70": _bisect(lambda e: detect(0.0, e, Z_BAR), 0.0, 2.0)},
            "trades_per_date": float(c[dates.within(TEST)].mean())}


def power_k(r_by_block: dict[str, np.ndarray], kept_by_block: dict[str, int], z_holm: float) -> dict:
    """Rule K with shuffled keep labels and an effect added to the kept trades."""
    rng = np.random.default_rng(SEED)
    orders = {b: np.argsort(rng.random((DRAWS, len(r))), axis=1) for b, r in r_by_block.items()}
    enough = all(kept_by_block[b] >= MIN_BLOCK for b in TEST)

    def detect(effect: float, bar: float) -> float:
        if not enough:
            return 0.0
        kept_sum = kept_sq = drop_sum = drop_sq = 0.0
        n_k = n_d = 0
        positive = 0
        for b in TEST:
            r = r_by_block[b][orders[b]]
            k = kept_by_block[b]
            kept, dropped = r[:, :k] + effect, r[:, k:]
            positive = positive + (kept.mean(axis=1) > dropped.mean(axis=1)).astype(int)
            kept_sum = kept_sum + kept.sum(axis=1)
            kept_sq = kept_sq + (kept ** 2).sum(axis=1)
            drop_sum = drop_sum + dropped.sum(axis=1)
            drop_sq = drop_sq + (dropped ** 2).sum(axis=1)
            n_k += k
            n_d += r.shape[1] - k
        mean_k, mean_d = kept_sum / n_k, drop_sum / n_d
        var_k = (kept_sq - n_k * mean_k ** 2) / (n_k - 1)
        var_d = (drop_sq - n_d * mean_d ** 2) / (n_d - 1)
        z = (mean_k - mean_d) / np.sqrt(var_k / n_k + var_d / n_d)
        return float(((z >= bar) & (positive >= 2)).mean())

    return {"effect": INJECT_K, "rule": detect(INJECT_K, Z_BAR), "rule_and_holm": detect(INJECT_K, z_holm),
            "effect_at_70": _bisect(lambda e: detect(e, Z_BAR), 0.0, 2.0),
            "kept": {b: int(kept_by_block[b]) for b in TEST},
            "dropped": {b: int(len(r_by_block[b]) - kept_by_block[b]) for b in TEST}}


# ─── The evaluation ────────────────────────────────────────────────────────

def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--data", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    data, out = Path(a.data), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    for line in (data / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split()
        if hashlib.sha256((data / name).read_bytes()).hexdigest() != digest:
            raise RuntimeError(f"{name} does not match SHA256SUMS")

    ledger = pd.read_csv(data / "baseline-ledger.csv.gz")
    ledger["traded"] = ledger["traded"].astype(bool)
    block = blocks_of(ledger["day"].unique())
    dates = Dates(block)
    result: dict = {"blocks": {}, "baseline": {}, "power": {}, "choices": {}, "descriptive": {}}

    s1 = pd.read_csv(data / "step1-trades.csv.gz")
    s1 = s1[s1["day"].isin(block)].copy()
    s1["block"] = s1["day"].map(block)
    s1["r"] = s1["ratchet_structural"]
    s1["atr_r"] = s1["r"] * s1["risk_structural"]
    in_test = s1["block"].isin(TEST)
    base_num = dates.sums(s1["day"], s1["r"])
    base_cnt = dates.counts(s1["day"])
    base_atr = dates.sums(s1["day"], s1["atr_r"])
    prod_num = dates.sums(s1["day"], s1["ledger_ratchet_r"])
    prod_atr = dates.sums(s1["day"], s1["ledger_ratchet_r"] * s1["ledger_risk_atr"])

    def trade_counts(frame: pd.DataFrame) -> dict:
        return {b: int((frame["block"] == b).sum()) for b in ALL}

    def per_trade_blocks(num: np.ndarray, cnt: np.ndarray, blocks=TEST) -> dict:
        return {b: (float(num[dates.mask[b]].sum() / cnt[dates.mask[b]].sum())
                    if cnt[dates.mask[b]].sum() else float("nan")) for b in blocks}

    for name in ALL:
        days = [d for d in dates.days if block[d] == name]
        rows = s1[s1["block"] == name]
        result["blocks"][name] = {
            "first": days[0], "last": days[-1], "dates": len(days), "trades": int(len(rows)),
            "fixed": {"r_per_trade": float(rows["r"].mean()), "r_per_day": float(rows["r"].sum() / len(days)),
                      "atr_per_day": float(rows["atr_r"].sum() / len(days))},
            "production_ladder": {"r_per_trade": float(rows["ledger_ratchet_r"].mean()),
                                  "r_per_day": float(rows["ledger_ratchet_r"].sum() / len(days))}}
    changed = (s1["r"] - s1["ledger_ratchet_r"]).abs() > 1e-12
    fewer = s1["targets_beyond_fill"] < s1["brief_targets"]
    result["baseline"] = {
        "trades_all_blocks": int(len(s1)), "trades_test": int(in_test.sum()),
        "fixed": {"r_per_trade": float(s1.loc[in_test, "r"].mean()), "r_per_day": dates.stat(base_num),
                  "atr_per_day": dates.stat(base_atr)},
        "production_ladder": {"r_per_trade": float(s1.loc[in_test, "ledger_ratchet_r"].mean()),
                              "r_per_day": dates.stat(prod_num), "atr_per_day": dates.stat(prod_atr)},
        "defect_a": {
            "trades_with_a_target_at_or_behind_the_fill": int(fewer.sum()),
            "of_them_in_test": int((fewer & in_test).sum()),
            "trades_with_no_target_beyond_the_fill": int((s1["targets_beyond_fill"] == 0).sum()),
            "trades_whose_r_changes": int(changed.sum()), "of_them_in_test": int((changed & in_test).sum()),
            "mean_change_in_r_on_changed_trades": float((s1["r"] - s1["ledger_ratchet_r"])[changed].mean())
            if changed.any() else 0.0,
            "fixed_less_production_per_date": dates.stat(base_num - prod_num)},
        "ledger_rows": int(len(ledger)), "ledger_traded": int(ledger["traded"].sum())}

    rows_out: list[dict] = []     # every verdict row, in table order

    def verdict_row(step: str, ident: str, label: str, rule: str, *, trades: dict, r_per_trade: float,
                    r_per_day: float, atr_per_day: float, z: float, statistic: str, passed: bool,
                    evaluable: bool = True, note: str = "", extra: dict | None = None) -> dict:
        row = {"step": step, "id": ident, "label": label, "rule": rule, "trades": trades,
               "r_per_trade": r_per_trade, "r_per_day": r_per_day, "atr_per_day": atr_per_day, "z": z,
               "p": upper_tail(z), "statistic": statistic, "passed": bool(passed) and evaluable,
               "evaluable": evaluable, "note": note, "holm": False}
        if extra:
            row.update(extra)
        rows_out.append(row)
        return row

    def f(v, digits=3) -> str:
        return "n/a" if v is None or not math.isfinite(v) else f"{v:+.{digits}f}"

    # ── Step 1 ──
    def variant(exit_name: str, stop_name: str) -> dict:
        col, risk = f"{exit_name}_{stop_name}", f"risk_{stop_name}"
        rows = s1[s1[col].notna()]
        test = rows[rows["block"].isin(TEST)]
        diff = rows[col] - rows["r"]
        diff_atr = rows[col] * rows[risk] - rows["atr_r"]
        num = dates.sums(rows["day"], rows[col])
        atr = dates.sums(rows["day"], rows[col] * rows[risk])
        return {"trades": trade_counts(rows), "pairs_test": int(len(test)),
                "r_per_trade": float(test[col].mean()), "r_per_day": float(num[dates.within(TEST)].mean()),
                "atr_per_day": float(atr[dates.within(TEST)].mean()),
                "diff_day": dates.stat(dates.sums(rows["day"], diff)),
                "diff_atr_day": dates.stat(dates.sums(rows["day"], diff_atr)),
                "diff_per_trade": float(diff[rows["block"].isin(TEST)].mean()),
                "changed_test": int((diff[rows["block"].isin(TEST)].abs() > 1e-12).sum()),
                "mean_risk_atr": float(test[risk].mean()), "days": rows["day"], "diffs": diff}

    def rule_p(stat: dict) -> bool:
        return bool(math.isfinite(stat["z"]) and stat["z"] >= Z_BAR and stat["blocks_positive"] >= 2)

    step1 = {}
    for ident, exit_name, stop_name in STEP1:
        v = variant(exit_name, stop_name)
        step1[ident] = v
        changed_stop = stop_name != "structural"
        passed = rule_p(v["diff_day"]) and (not changed_stop or rule_p(v["diff_atr_day"]))
        label = (EXIT_LABEL[exit_name] if not changed_stop else f"Stop: {STOP_LABEL[stop_name]}, ratchet")
        stat = (f"per day {f(v['diff_day']['estimate'])} (z {f(v['diff_day']['z'], 2)}, "
                f"{v['diff_day']['blocks_positive']}/3 blocks); per trade {f(v['diff_per_trade'])}; "
                f"in ATR per day {f(v['diff_atr_day']['estimate'])} (z {f(v['diff_atr_day']['z'], 2)}, "
                f"{v['diff_atr_day']['blocks_positive']}/3)")
        verdict_row("1", ident, label, "P", trades=v["trades"], r_per_trade=v["r_per_trade"],
                    r_per_day=v["r_per_day"], atr_per_day=v["atr_per_day"], z=v["diff_day"]["z"], statistic=stat,
                    passed=passed,
                    extra={"diff_day": v["diff_day"], "diff_atr_day": v["diff_atr_day"],
                           "diff_per_trade": v["diff_per_trade"], "changed_test": v["changed_test"],
                           "changed_stop": changed_stop, "mean_risk_atr": v["mean_risk_atr"]})
    grid = {}
    for exit_name in EXIT_NAMES:
        for stop_name in STOP_NAMES:
            v = variant(exit_name, stop_name)
            grid[f"{exit_name}|{stop_name}"] = {k: v[k] for k in ("pairs_test", "r_per_trade", "r_per_day",
                                                                 "atr_per_day", "mean_risk_atr")}
    result["descriptive"]["step1_grid"] = grid

    # ── Step 2 ──
    s2 = pd.read_csv(data / "step2-trades.csv.gz")
    s2 = s2[s2["day"].isin(block)].copy()
    s2["block"] = s2["day"].map(block)
    base_block_day = dates.per_block(base_num)
    base_block_trade = per_trade_blocks(base_num, base_cnt)
    base_block_atr = dates.per_block(base_atr)
    pattern_label = {"2-1-2": "2-1-2", "3-1-2": "3-1-2", "2-2": "2-2 reversal", "any": "any of the three"}
    for family in ("L", "T"):
        for tf in (5, 15, 60):
            for tfc in ("all", "tfc"):
                for pattern in ("2-1-2", "3-1-2", "2-2", "any"):
                    run = f"{family}-{tf}-{tfc}-{pattern}"
                    rows = s2[s2["run"] == run]
                    test = rows[rows["block"].isin(TEST)]
                    num = dates.sums(rows["day"], rows["ratchet_r"])
                    cnt = dates.counts(rows["day"])
                    atr = dates.sums(rows["day"], rows["ratchet_r"] * rows["risk_atr"])
                    counts = trade_counts(rows)
                    evaluable = all(counts[b] >= MIN_BLOCK for b in TEST)
                    diff = dates.stat(num - base_num)
                    day_blocks, trade_blocks = dates.per_block(num), per_trade_blocks(num, cnt)
                    atr_blocks = dates.per_block(atr)
                    checks = {
                        "r_per_day_above_in_every_block": all(day_blocks[b] > base_block_day[b] for b in TEST),
                        "r_per_trade_at_or_above_in_every_block": all(
                            math.isfinite(trade_blocks[b]) and trade_blocks[b] >= base_block_trade[b]
                            for b in TEST),
                        "difference_at_2_58_se": bool(math.isfinite(diff["z"]) and diff["z"] >= Z_BAR_N),
                        "atr_per_day_above_in_every_block": all(atr_blocks[b] > base_block_atr[b] for b in TEST)}
                    failed = [k for k, ok in checks.items() if not ok]
                    stat = (f"per day less baseline {f(diff['estimate'])} (z {f(diff['z'], 2)}); "
                            f"lines met {4 - len(failed)}/4")
                    verdict_row("2", f"{family} {tf}m{' 15/60' if tfc == 'tfc' else ''} {pattern}",
                                f"Family {family}, {tf} minute, {pattern_label[pattern]}"
                                f"{', with 15/60 continuity' if tfc == 'tfc' else ''}", "N",
                                trades=counts, r_per_trade=float(test["ratchet_r"].mean()) if len(test) else math.nan,
                                r_per_day=float(num[dates.within(TEST)].mean()),
                                atr_per_day=float(atr[dates.within(TEST)].mean()), z=diff["z"], statistic=stat,
                                passed=not failed, evaluable=evaluable,
                                extra={"checks": checks, "diff_day": diff, "by_block_r_per_day": day_blocks,
                                       "by_block_r_per_trade": trade_blocks, "by_block_atr_per_day": atr_blocks,
                                       "mean_risk_atr": float(test["risk_atr"].mean()) if len(test) else math.nan,
                                       "t1_reach": float((test["ratchet_max_rung"] >= 1).mean())
                                       if len(test) else math.nan,
                                       "no_target_ahead": int((test["ladder_rungs"] == 0).sum())})
    skips = pd.read_csv(data / "step2-skips.csv.gz")
    result["descriptive"]["step2_skips"] = (skips.groupby("skip_reason")["sides"].sum().sort_values(ascending=False)
                                            .to_dict())

    forward = pd.read_csv(data / "cluster-forward.csv.gz")
    window = pd.read_csv(data / "cluster-forward-window.csv.gz").iloc[0].to_dict()
    forward_rows = []
    for _, e in forward.iterrows():
        risk_atr = abs(e["entry"] - e["stop"]) / e["atr"]
        forward_rows.append({"fill": e["fill"], "symbol": e["symbol"], "day": e["day"], "time": e["touch_time"],
                             "direction": e["direction"], "levels": e["levels"], "entry": float(e["entry"]),
                             "stop": float(e["stop"]), "outcome": e["outcome"], "r": float(e["r"]),
                             "r_in_atr": float(e["r"] * risk_atr)})
    result["cluster_forward"] = {
        "window": window, "entries": forward_rows,
        "totals": {fill: {"entries": int((forward["fill"] == fill).sum()),
                          "sum_r": float(forward.loc[forward["fill"] == fill, "r"].sum()),
                          "sum_r_in_atr": float(sum(r["r_in_atr"] for r in forward_rows if r["fill"] == fill))}
                   for fill in ("touch", "next-open")}}

    # ── Step 3 ──
    b = s1.reset_index(drop=True)
    sign = np.where(b["side"] == "CALL", 1, -1)
    everyone = pd.Series(True, index=b.index)
    label_ok = (b["label_available"].astype(str) == "True") & b["label_1d"].astype(str).isin(["1", "2U", "2D", "3"])
    agrees = ((b["side"] == "CALL") & (b["label_1d"] == "2U")) | ((b["side"] == "PUT") & (b["label_1d"] == "2D"))
    classes = b["label_1d"].astype(str)
    classes = classes.where(~classes.isin(["2U", "2D"]), classes + np.where(agrees, " with", " against"))

    def welch(keep: pd.Series, have: pd.Series, blocks=TEST, value: str = "r") -> dict:
        keep = keep.fillna(False).astype(bool) & have
        inside = b["block"].isin(blocks) & have
        k, d = b.loc[inside & keep, value], b.loc[inside & ~keep, value]
        if len(k) < 2 or len(d) < 2:
            diff = se = z = float("nan")
        else:
            diff = float(k.mean() - d.mean())
            se = float(math.sqrt(k.var(ddof=1) / len(k) + d.var(ddof=1) / len(d)))
            z = diff / se if se > 0 else float("nan")
        per_block, kept_n, dropped_n = {}, {}, {}
        for blk in blocks:
            m = inside & (b["block"] == blk)
            kb, db = b.loc[m & keep, value], b.loc[m & ~keep, value]
            kept_n[blk], dropped_n[blk] = int(len(kb)), int(len(db))
            per_block[blk] = float(kb.mean() - db.mean()) if len(kb) and len(db) else float("nan")
        return {"estimate": diff, "se": se, "z": z, "p": upper_tail(z), "blocks": per_block,
                "blocks_positive": int(sum(v > 0 for v in per_block.values() if math.isfinite(v))),
                "kept": kept_n, "dropped": dropped_n, "kept_mean": float(k.mean()) if len(k) else float("nan"),
                "dropped_mean": float(d.mean()) if len(d) else float("nan"),
                "missing": int((b["block"].isin(blocks) & ~have).sum())}

    def terciles(values: pd.Series) -> tuple[float, float]:
        lo, hi = np.nanquantile(values.to_numpy(dtype=float), [1 / 3, 2 / 3])
        return float(lo), float(hi)

    def tercile_forms(column: str, have: pd.Series, fit, names: tuple[str, str]) -> tuple[dict, tuple]:
        lo, hi = terciles(b.loc[b["block"].isin(fit) & have, column])
        low, high = names
        return ({f"{low} only": b[column] < lo, "middle only": (b[column] >= lo) & (b[column] < hi),
                 f"{high} only": b[column] >= hi, f"skip {low}": b[column] >= lo, f"skip {high}": b[column] < hi},
                (lo, hi))

    def best_form(forms: dict, have: pd.Series, fit) -> tuple[str, dict]:
        scores = {name: welch(keep, have, fit)["z"] for name, keep in forms.items()}
        usable = {k: v for k, v in scores.items() if math.isfinite(v)}
        return max(usable, key=usable.get), scores

    def fac_iwm(fit):
        return b["symbol"] != "IWM", everyone, "SPY and QQQ", {}

    def fac_gap(fit):
        have = b["gap_atr"].notna()
        return np.sign(b["gap_atr"]) == sign, have, "with the gap", {}

    def fac_side(fit):
        means = b[b["block"].isin(fit)].groupby("side")["r"].mean()
        chosen = str(means.idxmax())
        return b["side"] == chosen, everyone, f"{chosen} only", {"fit_r_per_trade": means.to_dict()}

    def fac_agree(fit):
        return agrees, label_ok, "prior day agrees", {}

    def fac_class(fit):
        rows = b["block"].isin(fit) & label_ok
        base_mean = float(b.loc[rows, "r"].mean())
        by_class = b[rows].groupby(classes[rows])["r"].agg(["mean", "size"])
        kept = sorted(by_class.index[by_class["mean"] > base_mean])
        return classes.isin(kept), label_ok, "classes " + ", ".join(kept), {
            "fit_baseline": base_mean, "fit_by_class": by_class.reset_index().to_dict("records")}

    def fac_width(fit):
        forms, cuts = tercile_forms("risk_structural", everyone, fit, ("narrow", "wide"))
        form, scores = best_form(forms, everyone, fit)
        return forms[form], everyone, f"stop width, {form}", {"cuts": cuts, "fit_z": scores, "forms": forms}

    def fac_rvol(fit):
        have = b["rvol5"].notna()
        forms, cuts = tercile_forms("rvol5", have, fit, ("low", "high"))
        form, scores = best_form(forms, have, fit)
        return forms[form], have, f"first five minutes' volume, {form}", {"cuts": cuts, "fit_z": scores,
                                                                        "forms": forms}

    factors = {"3.1": ("Drop IWM", fac_iwm), "3.2": ("With the gap", fac_gap), "3.3": ("Side", fac_side),
               "3.4a": ("Prior day's bar agrees", fac_agree), "3.4b": ("Prior day's bar type", fac_class),
               "3.5": ("Stop width terciles", fac_width), "3.6": ("First five minutes' relative volume", fac_rvol)}
    needs_atr = {"3.5"}

    def filter_row(step: str, ident: str, label: str, keep: pd.Series, have: pd.Series, atr_check: bool,
                   note: str = "") -> dict:
        stat = welch(keep, have)
        atr_stat = welch(keep, have, value="atr_r")
        kept_rows = b[keep.fillna(False).astype(bool) & have]
        dropped_rows = b[~keep.fillna(False).astype(bool) & have & in_test.reset_index(drop=True)]
        day = dates.stat(-dates.sums(dropped_rows["day"], dropped_rows["r"]))
        test_kept = kept_rows[kept_rows["block"].isin(TEST)]
        evaluable = all(stat["kept"][blk] >= MIN_BLOCK for blk in TEST)
        ok = bool(math.isfinite(stat["z"]) and stat["z"] >= Z_BAR and stat["blocks_positive"] >= 2)
        atr_ok = bool(math.isfinite(atr_stat["z"]) and atr_stat["z"] >= Z_BAR and atr_stat["blocks_positive"] >= 2)
        text = (f"kept {f(stat['kept_mean'])} less dropped {f(stat['dropped_mean'])} = {f(stat['estimate'])} "
                f"per trade (Welch z {f(stat['z'], 2)}, {stat['blocks_positive']}/3 blocks); dropping adds "
                f"{f(day['estimate'])} per day (z {f(day['z'], 2)})")
        if atr_check:
            text += f"; in ATR per trade {f(atr_stat['estimate'])} (z {f(atr_stat['z'], 2)})"
        return verdict_row(step, ident, label, "K", trades={blk: stat["kept"][blk] for blk in TEST},
                           r_per_trade=stat["kept_mean"],
                           r_per_day=float(dates.sums(test_kept["day"], test_kept["r"])[dates.within(TEST)].mean()),
                           atr_per_day=float(dates.sums(test_kept["day"],
                                                        test_kept["atr_r"])[dates.within(TEST)].mean()),
                           z=stat["z"], statistic=text, passed=ok and (atr_ok or not atr_check),
                           evaluable=evaluable, note=note,
                           extra={"welch": stat, "welch_atr": atr_stat, "day": day, "atr_check": atr_check})

    built = {}
    for ident, (label, factor) in factors.items():
        keep, have, form, info = factor(FIT)
        built[ident] = (keep, have, form)
        forms = info.pop("forms", None)
        result["choices"][ident] = {"kept": form, **info}
        filter_row("3", ident, f"{label}: {form}" if form.lower() not in label.lower() else label, keep, have,
                   ident in needs_atr)
        if forms:
            result["descriptive"][f"{ident}_forms"] = {name: welch(k, have) for name, k in forms.items()}
    result["descriptive"]["3.4b_classes"] = {
        str(name): {"trades": int(len(part)), "r_per_trade": float(part["r"].mean())}
        for name, part in b[label_ok & b["block"].isin(TEST)].groupby(classes[label_ok & b["block"].isin(TEST)])}
    result["descriptive"]["3.3_sides"] = {
        str(name): {"trades": int(len(part)), "r_per_trade": float(part["r"].mean())}
        for name, part in b[b["block"].isin(TEST)].groupby("side")}

    # ── Step 4 ──
    def walk_forward(ident: str) -> tuple[pd.Series, pd.Series, dict]:
        keep = pd.Series(False, index=b.index)
        have = pd.Series(False, index=b.index)
        forms = {}
        for i, blk in enumerate(TEST):
            k, h, form, _info = factors[ident][1](ALL[:2 + i])
            m = b["block"] == blk
            keep[m], have[m] = k[m].fillna(False).astype(bool), h[m]
            forms[blk] = form
        return keep, have, forms

    forward_built = {ident: walk_forward(ident) for ident in factors}
    result["choices"]["walk_forward_forms"] = {ident: forward_built[ident][2] for ident in factors}
    survivors = [r["id"] for r in rows_out if r["step"] == "3" and r["passed"]]
    result["choices"]["step4_survivors"] = survivors

    def pair_row(ident: str, one: str, two: str, note: str) -> dict:
        (k1, h1, _), (k2, h2, _) = forward_built[one], forward_built[two]
        return filter_row("4", ident, f"{factors[one][0]} and {factors[two][0]}", k1 & k2, h1 & h2,
                          bool({one, two} & needs_atr), note)

    for i, (one, two) in enumerate(itertools.combinations(survivors, 2), start=1):
        pair_row(f"4.{i}", one, two, "pair picked with the test blocks in view: a pass is a candidate")
    pool = ["3.1", "3.2", "3.3", "3.4b", "3.5", "3.6"]
    fit_scores = {}
    for one, two in itertools.combinations(pool, 2):
        (k1, h1, _), (k2, h2, _) = built[one], built[two]
        fit_scores[(one, two)] = welch(k1 & k2, h1 & h2, FIT)["z"]
    best = max((k for k in fit_scores if math.isfinite(fit_scores[k])), key=lambda k: fit_scores[k])
    result["choices"]["step4_fitted_pair"] = {"chosen": list(best),
                                              "fit_z": {" + ".join(k): v for k, v in fit_scores.items()}}
    pair_row("4.F", best[0], best[1], "added beyond the audit's list: the pair with the highest Welch z on P1 "
             "and P2")
    all_pairs = {}
    for one, two in itertools.combinations(pool, 2):
        (k1, h1, _), (k2, h2, _) = forward_built[one], forward_built[two]
        stat = welch(k1 & k2, h1 & h2)
        all_pairs[f"{one} + {two}"] = {"kept": stat["kept"], "kept_mean": stat["kept_mean"],
                                       "dropped_mean": stat["dropped_mean"], "estimate": stat["estimate"],
                                       "z": stat["z"], "blocks_positive": stat["blocks_positive"]}
    result["descriptive"]["step4_all_pairs"] = all_pairs

    # ── Holm, then the power test ──
    family = holm(rows_out)
    z_holm = NormalDist().inv_cdf(1 - ALPHA / family)
    result["holm"] = {"family": family, "alpha": ALPHA, "strictest_p": ALPHA / family, "strictest_z": z_holm}

    traded = ledger[ledger["traded"] & ledger["day"].isin(block)]
    power = {"before_the_runs": {"P": {}, "K": {}}, "after_the_runs": {"P": {}, "K": {}}}
    for name, column in (("hold less ratchet (ledger)", "hold_r"), ("T1-or-loss less ratchet (ledger)",
                                                                   "t1_or_loss_r")):
        power["before_the_runs"]["P"][name] = power_p(dates, traded["day"], traded[column] - traded["ratchet_r"],
                                                     z_holm)
    ledger_test = {blk: traded.loc[traded["day"].map(block) == blk, "ratchet_r"].to_numpy() for blk in TEST}
    for name, share in (("one third kept", 1 / 3), ("one half kept", 1 / 2), ("two thirds kept", 2 / 3)):
        power["before_the_runs"]["K"][name] = power_k(
            ledger_test, {blk: int(round(share * len(ledger_test[blk]))) for blk in TEST}, z_holm)
    for ident, v in step1.items():
        power["after_the_runs"]["P"][ident] = power_p(dates, v["days"], v["diffs"], z_holm)
    for row in rows_out:
        if row["rule"] != "K" or row["step"] != "3":
            continue
        keep, have, _form = built[row["id"]]
        keep = keep.fillna(False).astype(bool) & have
        r_blocks = {blk: b.loc[have & (b["block"] == blk), "r"].to_numpy() for blk in TEST}
        power["after_the_runs"]["K"][row["id"]] = power_k(
            r_blocks, {blk: int((keep & (b["block"] == blk)).sum()) for blk in TEST}, z_holm)
    result["power"] = power

    # ── Audit defect (c): the monitor's with-stop window ──
    alerts = pd.read_csv(data / "alerts-scored.csv.gz")
    s = alerts[alerts["scored"].astype(bool)].copy()
    days = sorted(s["day"].unique())

    def per_date(column: str) -> dict:
        x = s.groupby("day")[column].sum().reindex(days, fill_value=0.0).to_numpy()
        return {"mean": float(x.mean()), "se": float(x.std(ddof=1) / math.sqrt(len(x))), "dates": len(x)}

    result["monitor"] = {
        "alerts": int(len(alerts)), "scored": int(len(s)), "first": days[0], "last": days[-1],
        "r_stored_per_alert": float(s["r_stored"].mean()), "move_atr_per_alert": float(s["move_atr"].mean()),
        "median_risk_atr": float(s["risk_atr"].median()),
        "old_window": {"stopped_first": int(s["stopped_old"].sum()),
                       "share": float(s["stopped_old"].mean()),
                       "r_with_stop_per_alert": float(s["r_with_stop_old"].mean()),
                       "atr_with_stop_per_alert": float((s["r_with_stop_old"] * s["risk_atr"]).mean()),
                       "per_date": per_date("r_with_stop_old")},
        "new_window": {"stopped_first": int(s["stopped_new"].sum()),
                       "share": float(s["stopped_new"].mean()),
                       "r_with_stop_per_alert": float(s["r_with_stop_new"].mean()),
                       "atr_with_stop_per_alert": float((s["r_with_stop_new"] * s["risk_atr"]).mean()),
                       "per_date": per_date("r_with_stop_new"),
                       "alerts_with_no_whole_bar": int((s["bars_new_window"] == 0).sum())},
        "stored_per_date": per_date("r_stored"),
        "stopped_only_in_old_window": int((s["stopped_old"] & ~s["stopped_new"]).sum()),
        "stopped_only_in_new_window": int((~s["stopped_old"] & s["stopped_new"]).sum())}

    # ── Write ──
    def clean(value):
        if isinstance(value, dict):
            return {str(k): clean(v) for k, v in value.items()
                    if not isinstance(v, (pd.Series, pd.DataFrame))}
        if isinstance(value, (list, tuple)):
            return [clean(v) for v in value]
        if isinstance(value, (np.floating, float)):
            return None if not math.isfinite(float(value)) else float(value)
        if isinstance(value, np.integer):
            return int(value)
        if isinstance(value, np.bool_):
            return bool(value)
        return value

    result["rows"] = rows_out
    (out / "results.json").write_text(json.dumps(clean(result), indent=1))

    def table(step: str) -> list[str]:
        lines = ["| Variant | Trades P3 / P4 / P5 | R per trade | R per day | R per day in ATR | Test statistic "
                 "| Rule passed | Holm passed |", "|---|---|---|---|---|---|---|---|"]
        for r in rows_out:
            if r["step"] != step:
                continue
            passed = "not evaluable" if not r["evaluable"] else ("yes" if r["passed"] else "no")
            holm_text = "n/a" if not r["evaluable"] else ("yes" if r["holm"] and r["passed"] else "no")
            trades = " / ".join(str(r["trades"][blk]) for blk in TEST)
            lines.append(f"| {r['id']} {r['label']} | {trades} | {f(r['r_per_trade'])} | {f(r['r_per_day'])} "
                         f"| {f(r['atr_per_day'])} | {r['statistic']} | {passed} | {holm_text} |")
        return lines

    def pct(v) -> str:
        return "n/a" if v is None or not math.isfinite(v) else f"{100 * v:.0f}%"

    base = result["baseline"]
    md = ["# Next intraday round: results", "",
          f"Test blocks P3 to P5: {base['fixed']['r_per_day']['dates']} dates, {base['trades_test']} baseline "
          f"trades. Holm family: {family} evaluable rows, strictest step p <= {ALPHA / family:.5f} "
          f"(z {z_holm:.2f}).", "",
          "## Baseline", "",
          "| Baseline | R per trade | R per day | R per day in ATR |", "|---|---|---|---|",
          f"| Fixed ladder (targets strictly beyond the fill) | {f(base['fixed']['r_per_trade'])} "
          f"| {f(base['fixed']['r_per_day']['estimate'])} | {f(base['fixed']['atr_per_day']['estimate'])} |",
          f"| Production ladder | {f(base['production_ladder']['r_per_trade'])} "
          f"| {f(base['production_ladder']['r_per_day']['estimate'])} "
          f"| {f(base['production_ladder']['atr_per_day']['estimate'])} |", "",
          f"Defect (a): {base['defect_a']['trades_with_a_target_at_or_behind_the_fill']} of "
          f"{base['trades_all_blocks']} trades had a target at or behind the fill; the R of "
          f"{base['defect_a']['trades_whose_r_changes']} changes "
          f"({base['defect_a']['of_them_in_test']} in the test blocks).", "",
          "| Block | Dates | Trades | Fixed R per trade | Fixed R per day | Fixed R per day in ATR "
          "| Production-ladder R per day |", "|---|---|---|---|---|---|---|"]
    for name in ALL:
        blk = result["blocks"][name]
        md.append(f"| {name} {blk['first']} to {blk['last']} | {blk['dates']} | {blk['trades']} "
                  f"| {f(blk['fixed']['r_per_trade'])} | {f(blk['fixed']['r_per_day'])} "
                  f"| {f(blk['fixed']['atr_per_day'])} | {f(blk['production_ladder']['r_per_day'])} |")

    md += ["", "## Step 0: power (500 draws)", "",
           "| Rule | Template | Effect added | Detected by the rule | Rule plus strictest Holm step "
           "| Effect detected 70% of the time | Flag |", "|---|---|---|---|---|---|---|"]
    for when, label in (("before_the_runs", "before the runs"), ("after_the_runs", "after the runs")):
        for name, res in power[when]["P"].items():
            for unit, text in (("per_trade", "R on every trade"), ("per_day", "R on every date")):
                r = res[unit]
                md.append(f"| P | {name} ({label}) | +{r['effect']:.2f} {text} | {pct(r['rule'])} "
                          f"| {pct(r['rule_and_holm'])} | {f(r['effect_at_70'])} {text} "
                          f"| {'under 70%' if r['rule'] < POWER_FLAG else ''} |")
        for name, r in power[when]["K"].items():
            kept = " / ".join(str(r["kept"][blk]) for blk in TEST)
            md.append(f"| K | {name} ({label}; kept {kept}) | +{r['effect']:.2f} R on every kept trade "
                      f"| {pct(r['rule'])} | {pct(r['rule_and_holm'])} | {f(r['effect_at_70'])} R per trade "
                      f"| {'under 70%' if r['rule'] < POWER_FLAG else ''} |")

    md += ["", "## Step 1: exits and stops (Rule P)", ""] + table("1")
    md += ["", "No verdict: every exit under every stop, test blocks (R per trade / R per day / R per day in ATR).",
           "", "| Exit | " + " | ".join(STOP_LABEL[sname] for sname in STOP_NAMES) + " |", "|---|---|---|---|"]
    for exit_name in EXIT_NAMES:
        cells = []
        for stop_name in STOP_NAMES:
            g = grid[f"{exit_name}|{stop_name}"]
            cells.append(f"{f(g['r_per_trade'])} / {f(g['r_per_day'])} / {f(g['atr_per_day'])}")
        md.append(f"| {EXIT_LABEL[exit_name]} | " + " | ".join(cells) + " |")

    md += ["", "## Step 2: entries (Rule N)", ""] + table("2")
    cf = result["cluster_forward"]
    md += ["", f"Prior-month 50% cluster, forward: sessions {cf['window']['first_session']} to "
           f"{cf['window']['last_session']} ({int(cf['window']['sessions'])} sessions). No verdict.", "",
           "| Fill | Symbol | Day | Time | Direction | Levels | Entry | Stop | Outcome | R | R in ATR |",
           "|---|---|---|---|---|---|---|---|---|---|---|"]
    for e in cf["entries"]:
        md.append(f"| {e['fill']} | {e['symbol']} | {e['day']} | {e['time']} | {e['direction']} | {e['levels']} "
                  f"| {e['entry']:.2f} | {e['stop']:.2f} | {e['outcome']} | {f(e['r'], 2)} | {f(e['r_in_atr'])} |")
    for fill, t in cf["totals"].items():
        md.append(f"| {fill} total | | | | | | | | {t['entries']} entries | {f(t['sum_r'], 2)} "
                  f"| {f(t['sum_r_in_atr'])} |")

    md += ["", "## Step 3: filters (Rule K)", ""] + table("3")
    md += ["", "## Step 4: two-factor combinations (Rule K)", "",
           f"Step 3 survivors: {', '.join(survivors) if survivors else 'none'}.", ""] + table("4")
    md += ["", "No verdict: all fifteen pairs, walk-forward thresholds, test blocks.", "",
           "| Pair | Kept P3 / P4 / P5 | Kept R per trade | Dropped R per trade | Difference | Welch z | Blocks |",
           "|---|---|---|---|---|---|---|"]
    for name, pr in all_pairs.items():
        kept = " / ".join(str(pr["kept"][blk]) for blk in TEST)
        md.append(f"| {name} | {kept} | {f(pr['kept_mean'])} | {f(pr['dropped_mean'])} | {f(pr['estimate'])} "
                  f"| {f(pr['z'], 2)} | {pr['blocks_positive']}/3 |")

    mon = result["monitor"]
    md += ["", "## Audit defect (c): the monitor's with-stop window", "",
           f"{mon['scored']} of {mon['alerts']} stored alerts scored, {mon['first']} to {mon['last']}. Stored "
           f"move per alert {f(mon['r_stored_per_alert'])} R ({f(mon['move_atr_per_alert'])} ATR).", "",
           "| Window | Alerts stopped first | Share | R with the stop, per alert | In ATR, per alert "
           "| Per date (SE) |", "|---|---|---|---|---|---|"]
    for key, label in (("old_window", "Old: bar holding the alert through bar holding the exit"),
                       ("new_window", "New: bars wholly after the alert and before the exit")):
        w = mon[key]
        md.append(f"| {label} | {w['stopped_first']} | {pct(w['share'])} | {f(w['r_with_stop_per_alert'])} "
                  f"| {f(w['atr_with_stop_per_alert'])} | {f(w['per_date']['mean'])} ({w['per_date']['se']:.3f}) |")
    (out / "results.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))
    print(json.dumps(clean(result["choices"]), indent=1))
    print(json.dumps(clean(result["baseline"]["defect_a"]), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
