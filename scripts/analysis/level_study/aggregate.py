"""The level study's aggregate command (FEAT-STRAT-001).

Spec: docs/superpowers/specs/2026-11-30-feat-strat-001-level-study-rules.md
(Design 2). Reads the ledger ``trades.py`` wrote and writes the record's
tables over its traded rows (``traded`` true, or, for a ledger without that
column, rows whose ``skip_reason`` is empty):

- ``reach_rates.csv``: the share of traded rows whose hold-v1 ``max_rung``
  reached T1, T2 and T3, overall and by ticker-year;
- ``mean_r_by_period.csv``: mean R per exit rule for each period with the
  standard error (sample standard deviation over the square root of n; NaN
  under two rows);
- ``reach_by_trigger_to_t1.csv`` and ``reach_by_fill_to_t1.csv``: the T1
  reach rate by distance bucket in ATR (under 0.30, 0.30 to 0.60, over 0.60;
  the fill table adds "at or behind fill" for a T1 the fill has passed), each
  with its denominator named and counts that sum to the traded rows;
- ``summary.json``: the headline numbers.

Usage::

    python -m scripts.analysis.level_study.aggregate --trades <dir>/trades.csv --out <dir> \\
        [--periods 2017-2021,2022-2025,2026]

Reach is counted on hold-v1's ``max_rung`` (targets touched before the
original stop), the record's definition; a ledger without the hold rule is
refused rather than counted on another rule. An unavailable value is NaN.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

DEFAULT_PERIODS = "2017-2021,2022-2025,2026"
REACH_RULE = "hold"   # the slug of hold-v1 in the ledger
BUCKETS = (("under 0.30", -math.inf, 0.30), ("0.30 to 0.60", 0.30, 0.60), ("over 0.60", 0.60, math.inf))
BEHIND = "at or behind fill"


def traded_rows(ledger: pd.DataFrame) -> pd.DataFrame:
    if "traded" in ledger.columns:
        keep = ledger["traded"].astype(bool)
    else:
        keep = ledger["skip_reason"].isna() | (ledger["skip_reason"].astype(str) == "")
    out = ledger[keep].copy()
    out["year"] = out["day"].astype(str).str.slice(0, 4).astype(int)
    return out


def exit_slugs(ledger: pd.DataFrame) -> list[str]:
    slugs = [c[:-2] for c in ledger.columns if c.endswith("_r") and f"{c[:-2]}_max_rung" in ledger.columns]
    if REACH_RULE not in slugs:
        raise ValueError(f"the ledger has no {REACH_RULE}-v1 columns ({REACH_RULE}_r, {REACH_RULE}_max_rung): "
                         "reach is counted on the hold rule only")
    return slugs


def parse_periods(text: str) -> list[tuple[str, int, int]]:
    out = []
    for part in text.split(","):
        part = part.strip()
        m = re.fullmatch(r"(\d{4})(?:-(\d{4}))?", part)
        if not m:
            raise ValueError(f"period {part!r} is not YYYY or YYYY-YYYY")
        first, last = int(m.group(1)), int(m.group(2) or m.group(1))
        out.append((part, first, last))
    return out


def reach_rates(rows: pd.DataFrame) -> pd.DataFrame:
    def summarise(group: pd.DataFrame) -> dict:
        g = group[f"{REACH_RULE}_max_rung"]
        n = int(len(g))
        return {"n": n,
                "t1_reach": float((g >= 1).mean()) if n else math.nan,
                "t2_reach": float((g >= 2).mean()) if n else math.nan,
                "t3_reach": float((g >= 3).mean()) if n else math.nan}

    records = [{"scope": "overall", "symbol": "ALL", "year": math.nan, **summarise(rows)}]
    for (symbol, year), group in rows.groupby(["symbol", "year"], sort=True):
        records.append({"scope": "ticker_year", "symbol": symbol, "year": int(year), **summarise(group)})
    return pd.DataFrame(records)


def mean_r_by_period(rows: pd.DataFrame, slugs: list[str], periods: list[tuple[str, int, int]]) -> pd.DataFrame:
    records = []
    for slug in slugs:
        for label, first, last in periods:
            r = rows.loc[(rows["year"] >= first) & (rows["year"] <= last), f"{slug}_r"].astype(float)
            n = int(r.notna().sum())
            mean = float(r.mean()) if n else math.nan
            se = float(r.std(ddof=1) / math.sqrt(n)) if n >= 2 else math.nan
            records.append({"exit_rule": slug, "period": label, "n": n, "mean_r": mean, "se": se})
    return pd.DataFrame(records)


def reach_by_distance(rows: pd.DataFrame, origin: str) -> pd.DataFrame:
    """T1 reach rate by the distance from *origin* ('trigger' or 'fill') to
    T1 in ATR. Counts sum to the traded rows; the fill table puts a T1 at or
    behind the fill in its own bucket, the trigger table has no such rows
    (every map target is beyond its trigger) but names the bucket when one
    appears so the sum still holds."""
    sign = np.where(rows["side"] == "CALL", 1.0, -1.0)
    distance = sign * (rows["T1"].to_numpy(dtype=float) - rows[origin].to_numpy(dtype=float)) / rows["atr"].to_numpy(dtype=float)
    reached = (rows[f"{REACH_RULE}_max_rung"].to_numpy(dtype=float) >= 1)
    denominator = int(len(rows))
    records = []
    behind = distance <= 0
    if behind.any():
        records.append({"bucket": BEHIND, "n": int(behind.sum()),
                        "t1_reach": float(reached[behind].mean()), "denominator": denominator})
    for label, lo, hi in BUCKETS:
        if label == "under 0.30":
            mask = (distance > 0) & (distance < hi)
        elif label == "0.30 to 0.60":
            mask = (distance >= lo) & (distance <= hi)
        else:
            mask = distance > lo
        n = int(mask.sum())
        records.append({"bucket": label, "n": n, "t1_reach": float(reached[mask].mean()) if n else math.nan,
                        "denominator": denominator})
    table = pd.DataFrame(records)
    assert int(table["n"].sum()) == denominator, (int(table["n"].sum()), denominator)
    return table


def main(argv: Optional[list[str]] = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--trades", required=True, type=Path, help="trades.csv written by the trades command")
    p.add_argument("--out", required=True, type=Path, help="output directory")
    p.add_argument("--periods", default=DEFAULT_PERIODS, help="comma-separated YYYY or YYYY-YYYY periods")
    args = p.parse_args(argv)

    ledger = pd.read_csv(args.trades)
    slugs = exit_slugs(ledger)
    periods = parse_periods(args.periods)
    rows = traded_rows(ledger)
    args.out.mkdir(parents=True, exist_ok=True)

    reach = reach_rates(rows)
    reach.to_csv(args.out / "reach_rates.csv", index=False)
    mean_r = mean_r_by_period(rows, slugs, periods)
    mean_r.to_csv(args.out / "mean_r_by_period.csv", index=False)
    by_trigger = reach_by_distance(rows, "trigger")
    by_trigger.to_csv(args.out / "reach_by_trigger_to_t1.csv", index=False)
    by_fill = reach_by_distance(rows, "fill")
    by_fill.to_csv(args.out / "reach_by_fill_to_t1.csv", index=False)

    overall = reach[reach["scope"] == "overall"].iloc[0]
    summary = {
        "trades": str(args.trades), "ledger_rows": int(len(ledger)), "entered_rows": int(len(rows)),
        "t1_reach_rate": None if math.isnan(overall["t1_reach"]) else float(overall["t1_reach"]),
        "t2_reach_rate": None if math.isnan(overall["t2_reach"]) else float(overall["t2_reach"]),
        "t3_reach_rate": None if math.isnan(overall["t3_reach"]) else float(overall["t3_reach"]),
        "mean_r_by_period": {
            slug: {label: {"n": int(row.n), "mean_r": _json_float(row.mean_r), "se": _json_float(row.se)}
                   for label, row in mean_r[mean_r["exit_rule"] == slug].set_index("period").iterrows()}
            for slug in slugs},
        "reach_by_trigger_to_t1": _bucket_records(by_trigger),
        "reach_by_fill_to_t1": _bucket_records(by_fill),
    }
    # allow_nan=False: an unavailable rate is null in the file. A NaN that
    # reaches here is a bug in this module, so it raises (CLAUDE.md 3.7).
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    print(f"{len(rows)} traded rows of {len(ledger)}; T1 reach "
          f"{overall['t1_reach']:.3%}" if len(rows) else f"0 traded rows of {len(ledger)}")
    print(mean_r.to_string(index=False))
    return 0


def _json_float(value) -> Optional[float]:
    value = float(value)
    return None if math.isnan(value) else value


def _bucket_records(table: pd.DataFrame) -> list[dict]:
    """A distance table as JSON records: a bucket with no trades has no reach
    rate, which is null in the file, not the bare NaN the CSV column holds."""
    return [{"bucket": str(row.bucket), "n": int(row.n), "t1_reach": _json_float(row.t1_reach),
             "denominator": int(row.denominator)} for row in table.itertuples(index=False)]


if __name__ == "__main__":
    sys.exit(main())
