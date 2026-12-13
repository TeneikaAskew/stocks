"""Experiments 1 to 6 and 7b under the rules frozen in prereg.md.

Reads the baseline ledger, the spike runs (sim.py, intervals.py), the
recomputed continuity (ftfc.py) and the VIX and calendar exports; writes
results.json and results.md. No rule, threshold or variant is chosen here
that prereg.md does not name.

    python3 docs/superpowers/spikes/2026-12-13-untested-pathways/evaluate.py \
        --baseline <trades.csv> --runs <out dir> --db <exports dir> --out <dir>
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

BLOCKS = 5
TEST = ("P3", "P4", "P5")
FIT = ("P1", "P2")
SE_BAR = 2.58
MIN_TRADES = 100
KEY = ["symbol", "day", "side"]


def load_ledger(path: Path) -> pd.DataFrame:
    files = sorted(path.glob("trades-*.csv")) if path.is_dir() and not (path / "trades.csv").exists() \
        else [path / "trades.csv" if path.is_dir() else path]
    frame = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    frame["traded"] = frame["traded"].astype(bool)
    return frame


def blocks_of(days: list[str]) -> dict[str, str]:
    """Each session date's block: the dates less the earliest remainder, cut in
    order into BLOCKS equal runs."""
    days = sorted(days)
    size = len(days) // BLOCKS
    kept = days[len(days) - size * BLOCKS:]
    return {day: f"P{i // size + 1}" for i, day in enumerate(kept)}


class Evaluator:
    def __init__(self, baseline: pd.DataFrame):
        self.block = blocks_of(sorted(baseline["day"].unique()))
        self.size = len(self.block) // BLOCKS
        self.days = sorted(self.block)
        self.test_days = [d for d in self.days if self.block[d] in TEST]
        self.base = self._traded(baseline)
        self.base_stats = self._stats(self.base)
        self.base_by_date = self._by_date(self.base)

    def _traded(self, ledger: pd.DataFrame) -> pd.DataFrame:
        rows = ledger[ledger["traded"] & ledger["day"].isin(self.block)].copy()
        rows["block"] = rows["day"].map(self.block)
        return rows

    def _by_date(self, rows: pd.DataFrame) -> pd.Series:
        return rows.groupby("day")["ratchet_r"].sum().reindex(self.days, fill_value=0.0)

    def _stats(self, rows: pd.DataFrame) -> dict:
        out = {}
        for name in [f"P{i + 1}" for i in range(BLOCKS)]:
            part = rows[rows["block"] == name]
            n = len(part)
            total = float(part["ratchet_r"].sum())
            out[name] = {
                "trades": n, "sum_r": total, "r_per_day": total / self.size,
                "r_per_trade": total / n if n else math.nan,
                "t1_reach": float((part["ratchet_max_rung"] >= 1).mean()) if n else math.nan,
                "t1_or_loss_r_per_trade": float(part["t1_or_loss_r"].mean()) if n else math.nan,
                "hold_r_per_trade": float(part["hold_r"].mean()) if n else math.nan,
            }
        return out

    def judge(self, name: str, label: str, ledger_or_rows: pd.DataFrame, is_rows: bool = False) -> dict:
        rows = ledger_or_rows if is_rows else self._traded(ledger_or_rows)
        if is_rows and "block" not in rows.columns:
            rows = rows.assign(block=rows["day"].map(self.block))
        stats = self._stats(rows)
        diff = (self._by_date(rows) - self.base_by_date).reindex(self.test_days)
        mean = float(diff.mean())
        se = float(diff.std(ddof=1) / math.sqrt(len(diff)))
        c1 = all(stats[b]["r_per_day"] > self.base_stats[b]["r_per_day"] for b in TEST)
        c2 = all(stats[b]["trades"] > 0 and stats[b]["r_per_trade"] >= self.base_stats[b]["r_per_trade"]
                 for b in TEST)
        c3 = mean >= SE_BAR * se and se > 0
        c4 = all(stats[b]["trades"] >= MIN_TRADES for b in TEST)
        if c1 and c2 and c3 and c4:
            outcome = "KEPT"
        elif c1 and c2 and c3 and not c4:
            outcome = "NOT EVALUABLE"
        else:
            outcome = "REJECTED"
        return {"variant": name, "label": label, "blocks": stats,
                "per_date_diff_mean": mean, "per_date_diff_se": se, "needed": SE_BAR * se,
                "conditions": {"1_r_per_day": c1, "2_r_per_trade": c2, "3_per_date": c3, "4_min_trades": c4},
                "outcome": outcome}


def terciles(values: pd.Series) -> tuple[float, float]:
    clean = values.dropna()
    return float(clean.quantile(1 / 3)), float(clean.quantile(2 / 3))


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--baseline", required=True)
    p.add_argument("--runs", required=True)
    p.add_argument("--db", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    runs, db, out = Path(a.runs), Path(a.db), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    baseline = pd.read_csv(a.baseline)
    baseline["traded"] = baseline["traded"].astype(bool)
    ev = Evaluator(baseline)
    result: dict = {"blocks": {}, "checks": {}, "thresholds": {}, "variants": [], "descriptive": {}}
    for name in [f"P{i + 1}" for i in range(BLOCKS)]:
        days = [d for d in ev.days if ev.block[d] == name]
        result["blocks"][name] = {"first": days[0], "last": days[-1], "sessions": len(days)}
    result["baseline"] = ev.base_stats

    # ── Checks: the spike's loop and the interval runner reproduce the baseline ──
    def same(ledger: pd.DataFrame, what: str) -> dict:
        merged = baseline.merge(ledger[KEY + ["traded", "ratchet_r", "entry_status"]], on=KEY, how="inner",
                                suffixes=("", "_other"))
        traded_equal = bool((merged["traded"] == merged["traded_other"]).all())
        both = merged[merged["traded"] & merged["traded_other"]]
        r_equal = bool(np.allclose(both["ratchet_r"], both["ratchet_r_other"], rtol=0, atol=1e-12))
        status_equal = bool((merged["entry_status"] == merged["entry_status_other"]).all())
        return {"what": what, "rows_compared": int(len(merged)), "baseline_rows": int(len(baseline)),
                "traded_other": int(ledger["traded"].sum()), "traded_baseline": int(baseline["traded"].sum()),
                "traded_equal": traded_equal, "ratchet_r_equal": r_equal, "entry_status_equal": status_equal}
    result["checks"]["sim_parity"] = same(load_ledger(runs / "sim" / "parity"), "sim.py loop, production's choices")
    result["checks"]["interval_5"] = same(load_ledger(runs / "intervals" / "group-5"), "intervals.py, group of 5")

    # ── Day features ──
    feats = pd.concat([pd.read_csv(f) for f in sorted((runs / "sim").glob("features-*.csv"))], ignore_index=True)
    ftfc = pd.concat([pd.read_csv(f) for f in sorted((runs / "ftfc").glob("ftfc-*.csv"))], ignore_index=True)
    feats = feats.merge(ftfc, on=["symbol", "day"], how="left")
    vix = pd.read_csv(db / "vix_daily.csv", usecols=["date", "close"]).sort_values("date")
    vix_dates = vix["date"].to_numpy()
    vix_close = vix["close"].to_numpy(dtype=float)
    idx = np.searchsorted(vix_dates, feats["day"].to_numpy(), side="left") - 1   # last VIX date before the day
    feats["vix_prior"] = np.where(idx >= 0, vix_close[np.clip(idx, 0, None)], np.nan)
    feats["vix_prior_date"] = np.where(idx >= 0, vix_dates[np.clip(idx, 0, None)], None)
    feats["gap_atr"] = (feats["open_0930"] - feats["prior_close"]) / feats["atr"]
    feats["abs_gap"] = feats["gap_atr"].abs()
    feats["atr_pct"] = feats["atr_14"] / feats["prior_close"] * 100
    feats["atr_ratio"] = feats["atr_5"] / feats["atr_14"]
    feats["first30_dir"] = np.sign(feats["first30_close"] - feats["open_0930"])
    feats["block"] = feats["day"].map(ev.block)
    fit = feats[feats["block"].isin(FIT)]

    gap_lo, gap_hi = terciles(fit["abs_gap"])
    atr_cuts = {s: terciles(g["atr_pct"]) for s, g in fit.groupby("symbol")}
    vix_lo, vix_hi = terciles(fit.drop_duplicates("day")["vix_prior"])
    result["thresholds"] = {"abs_gap_atr": [gap_lo, gap_hi], "atr_pct_by_symbol": atr_cuts,
                            "vix_prior_close": [vix_lo, vix_hi],
                            "fit_symbol_sessions": int(len(fit)), "fit_dates": int(fit["day"].nunique())}
    feats["atr_lo"] = feats["symbol"].map(lambda s: atr_cuts[s][0])
    feats["atr_hi"] = feats["symbol"].map(lambda s: atr_cuts[s][1])

    base = ev.base.merge(feats.drop(columns=["block", "atr"]), on=["symbol", "day"], how="left", validate="m:1")
    assert len(base) == len(ev.base)
    sign = np.where(base["side"] == "CALL", 1, -1)
    call, put = base["side"] == "CALL", base["side"] == "PUT"
    result["checks"]["feature_coverage"] = {
        "baseline_trades": int(len(base)),
        "ftfc_available": int(base["available"].fillna(False).astype(bool).sum()),
        "vix_prior_present": int(base["vix_prior"].notna().sum()),
        "gap_present": int(base["gap_atr"].notna().sum())}

    def add(name: str, label: str, mask) -> None:
        result["variants"].append(ev.judge(name, label, base[np.asarray(mask, dtype=bool)], is_rows=True))

    def add_run(name: str, label: str, ledger: pd.DataFrame, mask_fn=None) -> None:
        rows = ev._traded(ledger)
        if mask_fn is not None:
            rows = rows.merge(feats[["symbol", "day", "first30_dir"]], on=["symbol", "day"], how="left")
            rows = rows[mask_fn(rows)]
        result["variants"].append(ev.judge(name, label, rows, is_rows=True))

    # ── Experiment 1: timeframe continuity ──
    direction = base["ftfc_direction"].where(base["available"].fillna(False).astype(bool), "mixed").fillna("mixed")
    add("1a", "FTFC aligned (CALL when bullish, PUT when bearish)",
        (call & (direction == "bullish")) | (put & (direction == "bearish")))
    add("1b", "FTFC not against (skip CALL when bearish, PUT when bullish)",
        ~((call & (direction == "bearish")) | (put & (direction == "bullish"))))
    all_up = (base[["label_1d", "label_1w", "label_1mo"]] == "2U").all(axis=1)
    all_down = (base[["label_1d", "label_1w", "label_1mo"]] == "2D").all(axis=1)
    add("1c", "All three labels agree (2U for a CALL, 2D for a PUT)", (call & all_up) | (put & all_down))
    tfs = [c[len("open_"):-len("_relation")] for c in base.columns if c.startswith("open_") and c.endswith("_relation")]
    avail = np.column_stack([base[f"open_{tf}_available"].fillna(False).astype(bool) for tf in tfs])
    above = np.column_stack([base[f"open_{tf}_relation"] == "above" for tf in tfs])
    below = np.column_stack([base[f"open_{tf}_relation"] == "below" for tf in tfs])
    any_avail = avail.any(axis=1)
    all_above = any_avail & (above | ~avail).all(axis=1)
    all_below = any_avail & (below | ~avail).all(axis=1)
    add("1d", "Price against every period open (above for a CALL, below for a PUT)",
        (call & all_above) | (put & all_below))

    stored = pd.read_csv(db / "premarket_ftfc.csv").rename(columns={"ticker": "symbol", "analysis_date": "day"})

    def labels(text):
        value = text
        for _ in range(2):
            if isinstance(value, str):
                value = json.loads(value)
        return value if isinstance(value, dict) else {}
    stored_labels = stored["ftfc_labels"].map(labels)
    for tf in ("1d", "1w", "1mo"):
        stored[f"stored_{tf}"] = stored_labels.map(lambda d, tf=tf: d.get(tf))
    both = stored.merge(ftfc, on=["symbol", "day"], how="inner")
    result["checks"]["ftfc_against_stored_brief"] = {
        "rows": int(len(both)), "first": both["day"].min(), "last": both["day"].max(),
        "direction_agrees": float((both["ftfc_direction_x"] == both["ftfc_direction_y"]).mean()),
        **{f"label_{tf}_agrees": float((both[f"stored_{tf}"] == both[f"label_{tf}"]).mean())
           for tf in ("1d", "1w", "1mo")}}
    result["descriptive"]["ftfc_direction_share"] = (
        feats[feats["block"].notna()]["ftfc_direction"].value_counts(normalize=True, dropna=False).to_dict())

    # ── Experiment 2: the first half hour ──
    aligned = base["first30_dir"] == sign
    early = base["entry_min"] <= 30
    add("2a", "Enter by 10:00 only", early)
    add("2b", "After 10:00 only with the first half hour's direction", early | aligned)
    wait = load_ledger(runs / "sim" / "wait1000")
    add_run("2c", "Wait for 10:00 (rerun)", wait)
    add_run("2d", "Wait for 10:00, with the first half hour's direction (rerun)", wait,
            lambda r: r["first30_dir"] == np.where(r["side"] == "CALL", 1, -1))

    # ── Experiment 3: opening range breakout ──
    for n in (15, 30):
        add_run(f"3{'a' if n == 15 else 'c'}", f"ORB {n} min, brief targets beyond the fill",
                load_ledger(runs / "sim" / f"orb{n}-brief"))
        add_run(f"3{'b' if n == 15 else 'd'}", f"ORB {n} min, range-height targets",
                load_ledger(runs / "sim" / f"orb{n}-range"))

    # ── Experiment 4: opening gap ──
    gap_sign = np.sign(base["gap_atr"])
    add("4a", "Skip flat opens (gap at or above q33)", base["abs_gap"] >= gap_lo)
    add("4b", "Large gaps only (at or above q67)", base["abs_gap"] >= gap_hi)
    add("4c", "Flat opens only (below q33)", base["abs_gap"] < gap_lo)
    add("4d", "With the gap (at or above q33)", (base["abs_gap"] >= gap_lo) & (gap_sign == sign))
    add("4e", "Against the gap (at or above q33)", (base["abs_gap"] >= gap_lo) & (gap_sign == -sign))

    # ── Experiment 5: volatility regime ──
    atr_low = base["atr_pct"] < base["atr_lo"]
    atr_high = base["atr_pct"] >= base["atr_hi"]
    vix_low = base["vix_prior"] < vix_lo
    vix_high = base["vix_prior"] >= vix_hi
    for letters, what, low, high in (("abcde", "ATR percent", atr_low, atr_high),
                                     ("fghij", "prior VIX close", vix_low, vix_high)):
        add(f"5{letters[0]}", f"{what}: low tercile only", low)
        add(f"5{letters[1]}", f"{what}: middle tercile only", ~low & ~high)
        add(f"5{letters[2]}", f"{what}: high tercile only", high)
        add(f"5{letters[3]}", f"{what}: skip the low tercile", ~low)
        add(f"5{letters[4]}", f"{what}: skip the high tercile", ~high)
    add("5k", "ATR(5) at or above ATR(14) (expanding)", base["atr_ratio"] >= 1)
    add("5l", "ATR(5) below ATR(14) (contracting)", base["atr_ratio"] < 1)

    # ── Experiment 6: confirmation interval ──
    for letter, size in zip("abcde", (1, 2, 3, 10, 15)):
        add_run(f"6{letter}", f"Confirming group of {size} one-minute bars",
                load_ledger(runs / "intervals" / f"group-{size}"))

    # ── Descriptive: the first half hour ──
    f = feats[feats["block"].notna()].copy()
    f["first30_range_atr"] = (f["first30_high"] - f["first30_low"]) / f["atr"]
    f["first30_share"] = (f["first30_high"] - f["first30_low"]) / (f["day_high"] - f["day_low"])
    f["rest_dir"] = np.sign(f["day_close"] - f["first30_close"])
    moved = f[(f["first30_dir"] != 0) & (f["rest_dir"] != 0)]
    f["first30_holds_extreme"] = ((f["first30_high"] >= f["day_high"]) | (f["first30_low"] <= f["day_low"]))
    window = {}
    for name, part in f.groupby("block"):
        m = moved[moved["block"] == name]
        touched = pd.concat([part["call_first_touch_bar"], part["put_first_touch_bar"]])
        has = pd.concat([part["call_trigger"], part["put_trigger"]]).notna().to_numpy()
        window[name] = {
            "symbol_sessions": int(len(part)),
            "median_range_atr": float(part["first30_range_atr"].median()),
            "median_share_of_day_range": float(part["first30_share"].median()),
            "day_high_or_low_set_in_window": float(part["first30_holds_extreme"].mean()),
            "rest_of_day_same_direction": float((m["first30_dir"] == m["rest_dir"]).mean()),
            "trigger_first_touched_in_window": float((touched.to_numpy()[has] < 30).mean()),
            "trigger_touched_at_all": float(np.isfinite(touched.to_numpy()[has]).mean())}
    result["descriptive"]["first_half_hour"] = window
    buckets = pd.cut(base["entry_min"], [0, 5, 30, 60, 120], labels=["09:35", "09:40 to 10:00", "10:05 to 10:30",
                                                                    "10:35 to 11:30"])
    by_fill = {}
    for (bucket, name), part in base.groupby([buckets, "block"], observed=True):
        by_fill.setdefault(str(bucket), {})[name] = {
            "trades": int(len(part)), "t1_reach": float((part["ratchet_max_rung"] >= 1).mean()),
            "r_per_trade": float(part["ratchet_r"].mean())}
    result["descriptive"]["baseline_by_fill_time"] = by_fill

    # ── Experiment 7b: the stored calendar (descriptive) ──
    events = pd.read_csv(db / "economic_events.csv")
    events["year"] = events["event_date"].str[:4].astype(int)
    result["descriptive"]["calendar_rows_by_year"] = {int(k): int(v) for k, v in events.groupby("year").size().items()}
    result["descriptive"]["calendar_fomc_dates_by_year"] = {
        int(k): int(v) for k, v in events[events["event_name"] == "FOMC"].groupby("year")["event_date"].nunique().items()}

    def split(dates: set, years: tuple) -> dict:
        year = base["day"].str[:4].astype(int)
        scope = base[(year >= years[0]) & (year <= years[1])]
        out_ = {}
        for label, part in (("event_days", scope[scope["day"].isin(dates)]),
                            ("other_days", scope[~scope["day"].isin(dates)])):
            out_[label] = {"trades": int(len(part)),
                           "t1_reach": float((part["ratchet_max_rung"] >= 1).mean()) if len(part) else math.nan,
                           "r_per_trade": float(part["ratchet_r"].mean()) if len(part) else math.nan,
                           "se": float(part["ratchet_r"].std(ddof=1) / math.sqrt(len(part))) if len(part) > 1
                           else math.nan}
        return out_
    fomc = set(events[(events["event_name"] == "FOMC") & (events["year"] <= 2022)]["event_date"])
    data = set(events[events["event_name"].isin(["CPI", "NFP", "PCE"]) & events["year"].isin([2024, 2025])]
               ["event_date"])
    result["descriptive"]["calendar_7b"] = {"FOMC rows, 2017 to 2022": split(fomc, (2017, 2022)),
                                            "CPI, NFP and PCE rows, 2024 and 2025": split(data, (2024, 2025))}

    (out / "results.json").write_text(json.dumps(result, indent=1, default=str) + "\n")

    # ── Markdown ──
    lines = ["## Blocks", "", "| Block | First | Last | Sessions |", "|---|---|---|---|"]
    for name, b in result["blocks"].items():
        lines.append(f"| {name} | {b['first']} | {b['last']} | {b['sessions']} |")
    lines += ["", "## Variants (ratchet R; R per day by block; T1 reach by block)", "",
              "| Variant | Rule | Trades P3/P4/P5 | R per day P1..P5 | R per trade P3/P4/P5 | T1 reach P3/P4/P5 | "
              "Per-date diff (needed) | Conditions met | Outcome |", "|---|---|---|---|---|---|---|---|---|"]

    def row(tag: str, label: str, stats: dict, extra: str) -> str:
        every = [f"P{i + 1}" for i in range(BLOCKS)]
        return (f"| {tag} | {label} | " + " / ".join(str(stats[b]["trades"]) for b in TEST) + " | "
                + " / ".join(f"{stats[b]['r_per_day']:+.4f}" for b in every) + " | "
                + " / ".join(f"{stats[b]['r_per_trade']:+.3f}" for b in TEST) + " | "
                + " / ".join(f"{stats[b]['t1_reach']:.0%}" for b in TEST) + " | " + extra + " |")
    lines.append(row("base", "Production's rules", ev.base_stats, " |  | "))
    for v in result["variants"]:
        met = ", ".join(k[0] for k, ok in v["conditions"].items() if ok) or "none"
        lines.append(row(v["variant"], v["label"], v["blocks"],
                         f"{v['per_date_diff_mean']:+.4f} ({v['needed']:+.4f}) | {met} | {v['outcome']}"))
    (out / "results.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    print(json.dumps({k: result[k] for k in ("checks", "thresholds")}, indent=1, default=str))
    print(json.dumps(result["descriptive"], indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
