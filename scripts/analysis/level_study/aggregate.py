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

The variants spec (Design 4) adds:

- ``r_per_day.csv``: per exit rule, period and ticker (and ``ALL``), the sum
  of R over traded rows divided by the measured sessions. A measured session
  is a ticker-day with an ok map and regular-session bars (the ledger's
  ``n_bars`` is filled); one with no trade counts as zero. A ticker-day that
  was not measured is in neither the sum nor the divisor and is counted
  beside the figure: ``sessions_without_bars`` (its rows are ``no_bars``) or
  ``sessions_without_map`` (its rows carry a map status). A ledger without
  ``n_bars`` gets no such table, and the command says so;
- ``--cohort COLUMN`` (repeatable): ``mean_r_by_period_by_<column>.csv`` and
  ``reach_by_trigger_to_t1_by_<column>.csv``, the same two tables with one
  block per value the ledger column takes on a traded row (``(empty)`` for a
  row without one), so the counts of each file sum to the traded rows;
- ``--decide BASELINE_TRADES``: ``decisions.json``, the spec's three frozen
  rules evaluated from ``--trades`` (the variant run) and the clean baseline:
  for each rule every number read, the threshold beside it, and ``met``,
  ``not met`` or ``not evaluable`` with the reason. The splits are fixed
  (2017-2022 chooses, 2023-2025 and 2026 score); R is ratchet-v1's under
  structural-v1 on touch-extremes-v1 bars, and a ledger that is not that is
  not evaluable. Rule 1 reads the baseline alone; Rule 2 needs ``--trades``
  to be the confirmed-close-any-open-v1 run and Rule 3 the
  guides-on-blank-v1 run, so each variant is its own invocation.

The reruns spec (docs/superpowers/specs/2026-12-12-feat-strat-001-level-study-reruns.md,
Design 5) adds:

- ``--compare BASELINE_TRADES``: ``comparison.json``, that spec's frozen rule
  evaluated from ``--trades`` (one of its ten variant runs) and the clean
  baseline under the same stop rule. The file holds, per ledger and period,
  the traded rows, the sum of ratchet R, the measured ticker-days, R per day,
  R per trade and R per day in ATR (each trade's R times its ``risk_atr``);
  the five conditions with every number read and the threshold beside it;
  and one outcome with its reason: ``candidate`` (all five conditions met
  and every minimum sample reached), ``not a candidate`` (a condition is not
  met) or ``not evaluable`` (a minimum is not reached, a number is
  unavailable, or the two ledgers cannot be compared: another touch source,
  stop rule or set of measured sessions, a baseline that is not the
  baseline, a variant that is none of the ten). ``not evaluable`` comes
  first: such a comparison is never reported as failing a condition. A file
  that is not a ledger of the rerun trades command (a missing column, a
  traded row without its R or its risk) is refused by name. ``--decide``
  and ``decisions.json`` are untouched; both options may be passed together.

Usage::

    python -m scripts.analysis.level_study.aggregate --trades <dir>/trades.csv --out <dir> \\
        [--periods 2017-2021,2022-2025,2026] [--cohort COLUMN ...] [--decide <baseline>/trades.csv] \\
        [--compare <baseline>/trades.csv]

Reach is counted on hold-v1's ``max_rung`` (targets touched before the
original stop), the record's definition; a ledger without the hold rule is
refused rather than counted on another rule. An unavailable value is NaN in
a CSV and null in a JSON file. No costs anywhere: R only.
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

from lib import playbook_rules as rules
from lib.bar_prints import TOUCH_RULE_VERSION
from scripts.analysis.level_study.maps import sha256_file
from scripts.analysis.level_study.study_common import mean_se

DEFAULT_PERIODS = "2017-2021,2022-2025,2026"
REACH_RULE = "hold"   # the slug of hold-v1 in the ledger
BUCKETS = (("under 0.30", -math.inf, 0.30), ("0.30 to 0.60", 0.30, 0.60), ("over 0.60", 0.60, math.inf))
BEHIND = "at or behind fill"
EMPTY_COHORT = "(empty)"
ALL_SYMBOLS = "ALL"
MEASURED, WITHOUT_MAP, WITHOUT_BARS = "measured", "without_map", "without_bars"

# The frozen decision rules (the variants spec, Design 4). A changed value is a new spec.
DECISION_PERIODS = (("2017-2022", 2017, 2022), ("2023-2025", 2023, 2025), ("2026", 2026, 2026))
CHOOSE, SCORE, LAST = (label for label, _, _ in DECISION_PERIODS)
ALL_YEARS = "all years"
DECISION_SLUG = "ratchet"                 # ratchet-v1's columns in the ledger
DECISION_STOP = rules.STOP_STRUCTURAL
DECISION_TOUCH = TOUCH_RULE_VERSION
CARD_BUCKETS = tuple(label for label, _, _ in BUCKETS)   # near, middle, far
CARD_MIN_TRADES = 100                     # per bucket in 2017-2022 and in 2023-2025
CARD_POINTS = {SCORE: 0.10, LAST: 0.15}   # a bucket's rate against its 2017-2022 rate
COHORT_MIN_TRADES = 100                   # the opened-through cohort in 2023-2025
POINTS_TOLERANCE = 1e-12                  # 0.60 - 0.50 is 0.09999999999999998 in floats: still 10 points
MET, NOT_MET, NOT_EVALUABLE = "met", "not met", "not evaluable"

# The frozen comparison (the reruns spec, Design 5). A changed value is a new spec.
COMPARE_RULE = "level-study-reruns-compare-v1"
COMPARE_SPEC = "docs/superpowers/specs/2026-12-12-feat-strat-001-level-study-reruns.md"
COMPARE_UNIT = f"{DECISION_SLUG}_r"       # the ratchet exit's R
COMPARE_Z = 2.58                          # condition 4: standard errors the pooled paired difference must clear
COMPARE_FROM = "2023-01-01"               # condition 4: the session dates it pools
COMPARE_MIN_ROWS = {CHOOSE: 100, SCORE: 100, LAST: 30}   # the variant's traded rows (attempt 2 rows for 9 and 10)
COMPARE_TOUCH = TOUCH_RULE_VERSION
COMPARE_LEVELS = "map"
# The ten comparisons: the variant's trigger, ladder, re-entry and stop rule. No other is made.
COMPARISONS = {
    1: (rules.TRIGGER_NEAREST_ANY, rules.LADDER_FULL, rules.REENTRY_NONE, rules.STOP_STRUCTURAL),
    2: (rules.TRIGGER_NEAREST_ANY_FLOORED, rules.LADDER_FULL, rules.REENTRY_NONE, rules.STOP_STRUCTURAL),
    3: (rules.TRIGGER_NEAREST_STRUCTURAL, rules.LADDER_FULL, rules.REENTRY_NONE, rules.STOP_STRUCTURAL),
    4: (rules.TRIGGER_BRIEF, rules.LADDER_FULL, rules.REENTRY_NONE, rules.STOP_STRUCTURAL),
    5: (rules.TRIGGER_BRIEF, rules.LADDER_NEAREST_FIRST, rules.REENTRY_NONE, rules.STOP_STRUCTURAL),
    6: (rules.TRIGGER_BRIEF, rules.LADDER_BRIEF_PLUS_GUIDES, rules.REENTRY_NONE, rules.STOP_STRUCTURAL),
    7: (rules.TRIGGER_BRIEF, rules.LADDER_BRIEF_PLUS_MIDS, rules.REENTRY_NONE, rules.STOP_STRUCTURAL),
    8: (rules.TRIGGER_BRIEF, rules.LADDER_BUILDER_UNSPACED, rules.REENTRY_NONE, rules.STOP_STRUCTURAL),
    9: (rules.TRIGGER_BRIEF, rules.LADDER_BRIEF, rules.REENTRY_AFTER_STOP, rules.STOP_STRUCTURAL),
    10: (rules.TRIGGER_BRIEF, rules.LADDER_BRIEF, rules.REENTRY_AFTER_STOP, rules.STOP_FIVE_MINUTE_FLOORED),
}
COMPARE_SECOND_ATTEMPTS = (9, 10)         # the comparisons whose minimum sample counts attempt 2 rows
COMPARE_RULE_COLUMNS = ("trigger_rule", "ladder_rule", "reentry_rule", "stop_rule")   # the order of COMPARISONS
# Every column the comparison reads. A file without one is not a ledger of the rerun trades command.
COMPARE_COLUMNS = ("symbol", "day", "skip_reason", "n_bars", COMPARE_UNIT, "risk_atr", "touch_source", "entry_rule",
                   "filter_rule", "stop_rule", "trigger_rule", "level_set", "ladder_rule", "reentry_rule", "attempt")
CANDIDATE, NOT_A_CANDIDATE = "candidate", "not a candidate"


def _traded_mask(ledger: pd.DataFrame) -> pd.Series:
    if "traded" in ledger.columns:
        return ledger["traded"].astype(bool)
    return ledger["skip_reason"].isna() | (ledger["skip_reason"].astype(str) == "")


def traded_rows(ledger: pd.DataFrame) -> pd.DataFrame:
    out = ledger[_traded_mask(ledger)].copy()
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


def _distance_buckets(rows: pd.DataFrame, origin: str) -> tuple[np.ndarray, list[tuple[str, np.ndarray]]]:
    """Whether each row reached T1, and the rows of each distance bucket (from
    *origin* to T1 in ATR), in table order: the at-or-behind bucket first,
    only when a row is in it."""
    sign = np.where(rows["side"] == "CALL", 1.0, -1.0)
    distance = sign * (rows["T1"].to_numpy(dtype=float) - rows[origin].to_numpy(dtype=float)) / rows["atr"].to_numpy(dtype=float)
    reached = (rows[f"{REACH_RULE}_max_rung"].to_numpy(dtype=float) >= 1)
    buckets = []
    behind = distance <= 0
    if behind.any():
        buckets.append((BEHIND, behind))
    for label, lo, hi in BUCKETS:
        if label == "under 0.30":
            mask = (distance > 0) & (distance < hi)
        elif label == "0.30 to 0.60":
            mask = (distance >= lo) & (distance <= hi)
        else:
            mask = distance > lo
        buckets.append((label, mask))
    return reached, buckets


def reach_by_distance(rows: pd.DataFrame, origin: str) -> pd.DataFrame:
    """T1 reach rate by the distance from *origin* ('trigger' or 'fill') to
    T1 in ATR. Counts sum to the traded rows; the fill table puts a T1 at or
    behind the fill in its own bucket, the trigger table has no such rows
    (every map target is beyond its trigger) but names the bucket when one
    appears so the sum still holds."""
    reached, buckets = _distance_buckets(rows, origin)
    denominator = int(len(rows))
    records = []
    for label, mask in buckets:
        n = int(mask.sum())
        records.append({"bucket": label, "n": n, "t1_reach": float(reached[mask].mean()) if n else math.nan,
                        "denominator": denominator})
    table = pd.DataFrame(records)
    assert int(table["n"].sum()) == denominator, (int(table["n"].sum()), denominator)
    return table


# ─── Cohorts ──────────────────────────────────────────────────────────────

def cohort_labels(rows: pd.DataFrame, column: str) -> pd.Series:
    """Each row's value of a ledger column as the text a cohort file prints;
    a row without a value is its own block, EMPTY_COHORT."""
    def label(value) -> str:
        if pd.isna(value) or (isinstance(value, str) and value == ""):
            return EMPTY_COHORT
        return str(value)
    return rows[column].map(label)


def _by_cohort(rows: pd.DataFrame, column: str, table, header: list[str]) -> pd.DataFrame:
    """*table* over the traded rows of each value of *column*, one block per
    value, the value in a leading column named after it."""
    labels = cohort_labels(rows, column)
    blocks = []
    for value in sorted(labels.unique()):
        block = table(rows[labels == value])
        block.insert(0, column, value)
        blocks.append(block)
    if not blocks:
        return pd.DataFrame(columns=[column] + header)
    return pd.concat(blocks, ignore_index=True)


def mean_r_by_period_by(rows: pd.DataFrame, slugs: list[str], periods: list[tuple[str, int, int]],
                        column: str) -> pd.DataFrame:
    return _by_cohort(rows, column, lambda block: mean_r_by_period(block, slugs, periods),
                      ["exit_rule", "period", "n", "mean_r", "se"])


def reach_by_distance_by(rows: pd.DataFrame, origin: str, column: str) -> pd.DataFrame:
    """Each block's denominator is its own traded rows; the blocks' sum to the ledger's."""
    return _by_cohort(rows, column, lambda block: reach_by_distance(block, origin),
                      ["bucket", "n", "t1_reach", "denominator"])


# ─── R per day ────────────────────────────────────────────────────────────

def sessions(ledger: pd.DataFrame) -> pd.DataFrame:
    """One row per ticker-day of the ledger: symbol, day, year and kind.
    ``measured``: an ok map and regular-session bars (the rows' ``n_bars`` is
    filled). ``without_bars``: the rows are skipped as no_bars.
    ``without_map``: the rows carry a map status that is not ok. Raises when
    the ledger has no ``n_bars``, when a ticker-day's rows disagree, or when
    a row is traded on a ticker-day that was not measured."""
    if "n_bars" not in ledger.columns:
        raise ValueError("the ledger has no n_bars column: its measured sessions are unknown")
    has_bars = ledger["n_bars"].notna().to_numpy()
    no_bars = (ledger["skip_reason"].astype(str) == "no_bars").to_numpy()
    frame = pd.DataFrame({
        "symbol": ledger["symbol"].astype(str).to_numpy(), "day": ledger["day"].astype(str).to_numpy(),
        "kind": np.where(has_bars, MEASURED, np.where(no_bars, WITHOUT_BARS, WITHOUT_MAP)),
        "traded": _traded_mask(ledger).to_numpy(),
    })
    out = frame.groupby(["symbol", "day"], sort=True).agg(
        kind=("kind", "first"), kinds=("kind", "nunique"), traded=("traded", "any")).reset_index()
    for row in out[out["kinds"] > 1].itertuples():
        raise ValueError(f"{row.symbol} {row.day}: its rows disagree on whether the session had a map and bars")
    for row in out[(out["kind"] != MEASURED) & out["traded"]].itertuples():
        raise ValueError(f"{row.symbol} {row.day}: a traded row on a session that is {row.kind}")
    out["year"] = out["day"].str.slice(0, 4).astype(int)
    return out[["symbol", "day", "year", "kind"]]


def _per_day(rows: pd.DataFrame, days: pd.DataFrame, slug: str, first: int, last: int,
             symbol: Optional[str] = None) -> dict:
    """R per day for one exit rule over the years *first* to *last* (one
    *symbol*, or all): the sum of R over traded rows, the measured sessions it
    is divided by, and the ticker-days left out of both. NaN with no measured
    session."""
    rows = rows[(rows["year"] >= first) & (rows["year"] <= last)]
    days = days[(days["year"] >= first) & (days["year"] <= last)]
    if symbol is not None:
        rows, days = rows[rows["symbol"].astype(str) == symbol], days[days["symbol"] == symbol]
    r = rows[f"{slug}_r"].astype(float)
    if r.isna().any():
        raise ValueError(f"a traded row has no {slug}_r: R per day cannot be summed over it")
    measured = int((days["kind"] == MEASURED).sum())
    total = float(r.sum())
    return {"traded_rows": int(len(r)), "sum_r": total, "measured_sessions": measured,
            "r_per_day": total / measured if measured else math.nan,
            "sessions_without_map": int((days["kind"] == WITHOUT_MAP).sum()),
            "sessions_without_bars": int((days["kind"] == WITHOUT_BARS).sum())}


def r_per_day(ledger: pd.DataFrame, rows: pd.DataFrame, slugs: list[str],
              periods: list[tuple[str, int, int]]) -> pd.DataFrame:
    days = sessions(ledger)
    symbols = [None] + sorted(days["symbol"].unique())
    records = []
    for slug in slugs:
        for label, first, last in periods:
            for symbol in symbols:
                records.append({"exit_rule": slug, "period": label, "symbol": symbol or ALL_SYMBOLS,
                                **_per_day(rows, days, slug, first, last, symbol)})
    return pd.DataFrame(records)


# ─── The frozen decision rules ────────────────────────────────────────────

_COMPARE = {">": lambda value, threshold: value > threshold,
            ">=": lambda value, threshold: value >= threshold,
            "<=": lambda value, threshold: value <= threshold + POINTS_TOLERANCE}


def _known(value) -> bool:
    return value is not None and not (isinstance(value, float) and math.isnan(value))


def _check(name: str, value, comparison: str, threshold, **where) -> dict:
    """One comparison a rule makes: the number read, the threshold beside it,
    and whether it holds (None when either is unavailable)."""
    passed = bool(_COMPARE[comparison](value, threshold)) if _known(value) and _known(threshold) else None
    return {"check": name, **where, "value": value, "comparison": comparison, "threshold": threshold,
            "passed": passed}


def _failing(checks: list[dict]) -> str:
    names = []
    for check in checks:
        if check["passed"] is False:
            where = " ".join(str(check[k]) for k in ("period", "bucket", "above", "below") if k in check)
            names.append(f"{check['check']} ({where}: {check['value']:.4g} {check['comparison']} "
                         f"{check['threshold']:.4g} does not hold)")
    return "; ".join(names)


def _in_period(rows: pd.DataFrame, label: str) -> pd.DataFrame:
    first, last = next((first, last) for name, first, last in DECISION_PERIODS if name == label)
    return rows[(rows["year"] >= first) & (rows["year"] <= last)]


def _r_stats(rows: pd.DataFrame) -> dict:
    r = rows[f"{DECISION_SLUG}_r"].astype(float)
    n = int(r.notna().sum())
    return {"n": n, "mean_r": float(r.mean()) if n else math.nan,
            "se": float(r.std(ddof=1) / math.sqrt(n)) if n >= 2 else math.nan}


def _is_true(column: pd.Series) -> pd.Series:
    """A boolean ledger column as read back from the CSV (True, False or empty)."""
    return column.astype(str).str.lower() == "true"


def ledger_facts(ledger: pd.DataFrame) -> dict:
    """What a ledger says it is: its rows and the rule names it carries."""
    def values(column: str) -> Optional[list]:
        if column not in ledger.columns:
            return None
        return sorted(str(v) for v in ledger[column].dropna().unique())
    return {"rows": int(len(ledger)), "traded_rows": int(_traded_mask(ledger).sum()),
            "entry_rule": values("entry_rule"), "ladder_rule": values("ladder_rule"),
            "stop_rule": values("stop_rule"), "touch_source": values("touch_source")}


def _ledger_problems(facts: dict, name: str, entry: str, ladder: str) -> list[str]:
    required = {"entry_rule": entry, "ladder_rule": ladder, "stop_rule": DECISION_STOP, "touch_source": DECISION_TOUCH}
    return [f"the {name} ledger's {column} is {facts[column]}, not [{want!r}]"
            for column, want in required.items() if facts[column] != [want]]


def _rerun_option_problems(ledger: pd.DataFrame, name: str) -> list[str]:
    """What keeps a ledger of the rerun trades command out of the three frozen
    rules: they are read on single-attempt ledgers under the brief's trigger,
    so a ledger written with --reentry, one holding an attempt other than 1,
    or one under another trigger is named here and no rule is evaluated on
    it. A ledger from before these columns existed carries none of them and
    is read as before."""
    problems = []
    for column, want in (("trigger_rule", rules.TRIGGER_BRIEF), ("reentry_rule", rules.REENTRY_NONE)):
        if column in ledger.columns:
            got = sorted(str(v) for v in ledger[column].dropna().unique())
            if got != [want]:
                problems.append(f"the {name} ledger's {column} is {got}, not [{want!r}]")
    if "attempt" in ledger.columns:
        other = int((pd.to_numeric(ledger["attempt"], errors="coerce") != 1).sum())
        if other:
            problems.append(f"the {name} ledger holds {other} row(s) whose attempt is not 1")
    return problems


def _bucket_rates(rows: pd.DataFrame) -> dict:
    reached, buckets = _distance_buckets(rows, "trigger")
    out = {}
    for label, mask in buckets:
        n = int(mask.sum())
        out[label] = {"n": n, "reached": int(reached[mask].sum()),
                      "t1_reach": float(reached[mask].mean()) if n else math.nan}
    return out


def card_rates_rule(baseline_rows: pd.DataFrame, problems: list[str]) -> dict:
    """Rule 1 (program E-D), on the clean baseline: the three trigger-to-T1
    buckets keep their order (near above middle above far) in all three
    periods; each bucket's 2023-2025 rate is within 10 points of its
    2017-2022 rate with at least 100 trades in each bucket in each of those
    two periods; each bucket's 2026 rate is within 15 points of its 2017-2022
    rate."""
    rates = {label: _bucket_rates(_in_period(baseline_rows, label)) for label, _, _ in DECISION_PERIODS}
    rates[ALL_YEARS] = _bucket_rates(baseline_rows)
    counts, compared = [], []
    for period in (CHOOSE, SCORE, LAST):
        # 2026 has no stated minimum: a bucket needs one trade to have a rate at all.
        minimum = CARD_MIN_TRADES if period in (CHOOSE, SCORE) else 1
        for bucket in CARD_BUCKETS:
            counts.append(_check("trades in bucket", rates[period][bucket]["n"], ">=", minimum,
                                 period=period, bucket=bucket))
    for period in (CHOOSE, SCORE, LAST):
        for above, below in zip(CARD_BUCKETS, CARD_BUCKETS[1:]):
            compared.append(_check("bucket order", rates[period][above]["t1_reach"], ">",
                                   rates[period][below]["t1_reach"], period=period, above=above, below=below))
    for period, points in CARD_POINTS.items():
        for bucket in CARD_BUCKETS:
            rate, chosen = rates[period][bucket]["t1_reach"], rates[CHOOSE][bucket]["t1_reach"]
            apart = abs(rate - chosen) if _known(rate) and _known(chosen) else math.nan
            compared.append(_check("rate within points of 2017-2022", apart, "<=", points, period=period,
                                   bucket=bucket, rate=rate, rate_2017_2022=chosen))
    short = [c for c in counts if not c["passed"]]
    if problems:
        outcome, reason = NOT_EVALUABLE, "; ".join(problems)
    elif short:
        outcome = NOT_EVALUABLE
        reason = "; ".join(f"{c['period']} {c['bucket']}: {c['value']} trades, {c['threshold']} required" for c in short)
    elif any(c["passed"] is False for c in compared):
        outcome, reason = NOT_MET, _failing(compared)
    else:
        outcome = MET
        reason = ("the buckets keep their order in all three periods and each bucket's rate is within "
                  "10 points (2023-2025) and 15 points (2026) of its 2017-2022 rate")
    return {"rule": "Rule 1, card rates (program E-D)", "ledger": "baseline", "outcome": outcome, "reason": reason,
            "if_met": "the card shows the pooled rate of all years with its count, labelled as conditional on entering",
            "if_not_met": "the card shows no rate",
            "rates": rates, "checks": counts + compared}


def _per_day_both(variant_rows, variant_days, baseline_rows, baseline_days) -> dict:
    out = {}
    for label, first, last in DECISION_PERIODS:
        out[label] = {"variant": _per_day(variant_rows, variant_days, DECISION_SLUG, first, last),
                      "baseline": _per_day(baseline_rows, baseline_days, DECISION_SLUG, first, last)}
    return out


def _unmeasured(per_day: dict, periods: tuple) -> list[str]:
    return [f"no measured session in {period} in the {name} ledger"
            for period in periods for name in ("variant", "baseline")
            if per_day[period][name]["measured_sessions"] == 0]


def opened_through_rule(variant_rows: pd.DataFrame, per_day: dict, problems: list[str]) -> dict:
    """Rule 2: the any-open variant is a candidate only if the opened-through
    cohort's mean R is above zero in 2017-2022; a candidate is met only if,
    in both 2023-2025 and 2026, the cohort's mean R is above zero, the
    2023-2025 cohort has at least 100 trades, and R per day with the cohort
    added (the variant run's) is at or above the baseline's."""
    if "opened_through" not in variant_rows.columns:
        problems = problems + ["the variant ledger has no opened_through column"]
        cohort_rows = variant_rows.iloc[0:0]
    else:
        cohort_rows = variant_rows[_is_true(variant_rows["opened_through"])]
    cohort = {label: _r_stats(_in_period(cohort_rows, label)) for label, _, _ in DECISION_PERIODS}
    chosen = _check("cohort mean R above zero", cohort[CHOOSE]["mean_r"], ">", 0, period=CHOOSE)
    scored = [_check("cohort mean R above zero", cohort[period]["mean_r"], ">", 0, period=period)
              for period in (SCORE, LAST)]
    count = _check("cohort trades", cohort[SCORE]["n"], ">=", COHORT_MIN_TRADES, period=SCORE)
    scored += [_check("R per day at or above the baseline's", per_day[period]["variant"]["r_per_day"], ">=",
                      per_day[period]["baseline"]["r_per_day"], period=period) for period in (SCORE, LAST)]
    candidate = None
    if problems:
        outcome, reason = NOT_EVALUABLE, "; ".join(problems)
    elif cohort[CHOOSE]["n"] == 0:
        outcome, reason = NOT_EVALUABLE, f"no opened-through trade in {CHOOSE}: the choosing period has no mean R"
    elif not chosen["passed"]:
        candidate = False
        outcome = NOT_MET
        reason = (f"not a candidate: the opened-through cohort's mean R in {CHOOSE} is {cohort[CHOOSE]['mean_r']:+.4f} "
                  f"over {cohort[CHOOSE]['n']} trades, not above zero; nothing changes and the later periods are "
                  "an observation")
    else:
        candidate = True
        short = []
        if not count["passed"]:
            short.append(f"the {SCORE} cohort has {cohort[SCORE]['n']} trades, {COHORT_MIN_TRADES} required")
        if cohort[LAST]["n"] == 0:
            short.append(f"no opened-through trade in {LAST}")
        short += _unmeasured(per_day, (SCORE, LAST))
        if short:
            outcome, reason = NOT_EVALUABLE, "a candidate, but " + "; ".join(short)
        elif any(c["passed"] is False for c in scored):
            outcome, reason = NOT_MET, "a candidate, but " + _failing(scored)
        else:
            outcome = MET
            reason = ("a candidate whose cohort is above zero in both scoring periods with at least "
                      f"{COHORT_MIN_TRADES} trades in {SCORE} and R per day at or above the baseline's: it goes to "
                      "the owner as a proposal for a flagged resolver change")
    return {"rule": "Rule 2, opened-through sessions", "ledger": "variant (confirmed-close-any-open-v1) and baseline",
            "outcome": outcome, "reason": reason, "candidate": candidate, "cohort": cohort,
            "r_per_day": per_day, "checks": [chosen, count] + scored}


def blank_cards_rule(variant_rows: pd.DataFrame, per_day: dict, problems: list[str]) -> dict:
    """Rule 3 (program E-E): no threshold decides anything. The blank-card
    cohort (the rows that walked guides) alone, the pooled figures per period,
    and the one fact the card's wording depends on: whether pooled R per day
    is below the baseline's. ``met`` when it is at or above the baseline's in
    every period, ``not met`` when it is below in any."""
    if "ladder_source" not in variant_rows.columns:
        problems = problems + ["the variant ledger has no ladder_source column"]
        cohort_rows = variant_rows.iloc[0:0]
    else:
        cohort_rows = variant_rows[variant_rows["ladder_source"].astype(str) == "guides"]
    cohort, pooled = {}, {}
    for label, _, _ in DECISION_PERIODS:
        block = _in_period(cohort_rows, label)
        reached = block[f"{REACH_RULE}_max_rung"].to_numpy(dtype=float) >= 1
        cohort[label] = {**_r_stats(block), "t1_reach": float(reached.mean()) if len(block) else math.nan}
        pooled[label] = _r_stats(_in_period(variant_rows, label))
    checks = []
    for label, _, _ in DECISION_PERIODS:
        check = _check("pooled R per day at or above the baseline's", per_day[label]["variant"]["r_per_day"], ">=",
                       per_day[label]["baseline"]["r_per_day"], period=label)
        check["below_baseline"] = None if check["passed"] is None else not check["passed"]
        checks.append(check)
    unmeasured = _unmeasured(per_day, (CHOOSE, SCORE, LAST))
    below = [c["period"] for c in checks if c["below_baseline"]]
    if problems:
        outcome, reason = NOT_EVALUABLE, "; ".join(problems)
    elif unmeasured:
        outcome, reason = NOT_EVALUABLE, "; ".join(unmeasured)
    elif below:
        outcome, reason = NOT_MET, f"pooled R per day is below the baseline's in {', '.join(below)}"
    else:
        outcome, reason = MET, "pooled R per day is at or above the baseline's in every period"
    return {"rule": "Rule 3, blank cards (program E-E)", "ledger": "variant (guides-on-blank-v1) and baseline",
            "outcome": outcome, "reason": reason,
            "card": ("whatever the numbers: a guide on a blank card is labelled a guide, the structural T1 stays "
                     "blank, and T1 stays the scored target"),
            "cohort": cohort, "pooled": pooled, "r_per_day": per_day, "checks": checks}


def decide(variant: pd.DataFrame, baseline: pd.DataFrame) -> dict:
    """The three frozen rules from two ledgers: *variant* (``--trades``) and
    the clean *baseline* (``--decide``). The tree is what decisions.json
    holds: an unavailable number is None."""
    for ledger in (variant, baseline):
        exit_slugs(ledger)
        if f"{DECISION_SLUG}_r" not in ledger.columns:
            raise ValueError(f"a ledger has no {DECISION_SLUG}_r column: the rules are read on ratchet-v1's R")
    variant_facts, baseline_facts = ledger_facts(variant), ledger_facts(baseline)
    variant_rows, baseline_rows = traded_rows(variant), traded_rows(baseline)
    per_day = _per_day_both(variant_rows, sessions(variant), baseline_rows, sessions(baseline))
    base_problems = (_ledger_problems(baseline_facts, "baseline", rules.ENTRY_CONFIRMED_CLOSE, rules.LADDER_BRIEF)
                     + _rerun_option_problems(baseline, "baseline"))
    variant_problems = _rerun_option_problems(variant, "variant")
    any_open = (_ledger_problems(variant_facts, "variant", rules.ENTRY_CONFIRMED_CLOSE_ANY_OPEN, rules.LADDER_BRIEF)
                + variant_problems)
    guides = (_ledger_problems(variant_facts, "variant", rules.ENTRY_CONFIRMED_CLOSE, rules.LADDER_GUIDES_ON_BLANK)
              + variant_problems)
    return _json_safe({
        "periods": {"choose": CHOOSE, "score": [SCORE, LAST]},
        "r": {"exit_rule": rules.EXIT_RATCHET, "stop_rule": DECISION_STOP, "touch_source": DECISION_TOUCH},
        "ledgers": {"baseline": baseline_facts, "variant": variant_facts},
        "rules": {
            "card_rates": card_rates_rule(baseline_rows, base_problems),
            "opened_through": opened_through_rule(variant_rows, per_day, base_problems + any_open),
            "blank_cards": blank_cards_rule(variant_rows, per_day, base_problems + guides),
        },
    })


# --- The frozen comparison (the reruns spec, Design 5) ---

def _refuse_unless_rerun_ledger(ledger: pd.DataFrame, name: str) -> None:
    """Raise, naming the ledger and the column, for a file the comparison
    cannot be read from: a column it reads is absent, a day is not an ISO
    date, or a traded row has no ratchet R or no risk in ATR. No number is
    taken from such a file."""
    missing = [column for column in COMPARE_COLUMNS if column not in ledger.columns]
    if missing:
        raise ValueError(f"the {name} ledger has no {', '.join(missing)} column: it is not a ledger of the rerun "
                         "trades command, and no number is read from it")
    days = ledger["day"].astype(str)
    undated = days[~days.str.fullmatch(r"\d{4}-\d{2}-\d{2}")]
    if len(undated):
        raise ValueError(f"the {name} ledger's day {undated.iloc[0]!r} is not YYYY-MM-DD: its periods and its dates "
                         f"from {COMPARE_FROM} on cannot be read")
    rows = ledger[_traded_mask(ledger)]
    for column in (COMPARE_UNIT, "risk_atr"):
        unknown = int((~np.isfinite(rows[column].to_numpy(dtype=float))).sum())
        if unknown:
            raise ValueError(f"the {name} ledger has {unknown} traded row(s) with no {column}: the comparison "
                             "cannot be summed over it")


def compare_facts(ledger: pd.DataFrame) -> dict:
    """What a ledger of the rerun trades command says it is: its rows, the
    values of each rule column (EMPTY_COHORT among them when a row has none)
    and its traded second attempts."""
    def values(column: str) -> list:
        found = sorted(str(v) for v in ledger[column].dropna().unique())
        return found + [EMPTY_COHORT] if ledger[column].isna().any() else found
    traded = _traded_mask(ledger)
    return {"rows": int(len(ledger)), "traded_rows": int(traded.sum()),
            "trigger_rule": values("trigger_rule"), "level_set": values("level_set"),
            "entry_rule": values("entry_rule"), "filter_rule": values("filter_rule"),
            "stop_rule": values("stop_rule"), "ladder_rule": values("ladder_rule"),
            "reentry_rule": values("reentry_rule"), "touch_source": values("touch_source"),
            "attempt_2_rows": int((traded & (ledger["attempt"] == 2)).sum())}


def _measured_pairs(days: pd.DataFrame) -> set:
    measured = days[days["kind"] == MEASURED]
    return set(zip(measured["symbol"], measured["day"]))


def _matched_comparison(facts: dict) -> Optional[int]:
    """The number of the comparison whose rule names the variant ledger
    carries, each as its one value; None when it is none of the ten."""
    carried = tuple(facts[column] for column in COMPARE_RULE_COLUMNS)
    for number, names in COMPARISONS.items():
        if carried == tuple([name] for name in names):
            return number
    return None


def _compare_problems(ledgers: dict, facts: dict, measured: dict, number: Optional[int]) -> list[str]:
    """Why two ledgers cannot be compared under the frozen rule: empty when they can."""
    problems = []
    for name in ("variant", "baseline"):
        if facts[name]["touch_source"] != [COMPARE_TOUCH]:
            problems.append(f"the {name} ledger's touch_source is {facts[name]['touch_source']}, not [{COMPARE_TOUCH!r}]")
    stops = {name: facts[name]["stop_rule"] for name in ("variant", "baseline")}
    for name, found in stops.items():
        if len(found) != 1 or found == [EMPTY_COHORT]:
            problems.append(f"the {name} ledger's stop_rule is {found}, not one value")
    if stops["variant"] != stops["baseline"]:
        problems.append(f"the ledgers differ in stop_rule: the variant's is {stops['variant']} and the baseline's "
                        f"{stops['baseline']}")
    if measured["variant"] != measured["baseline"]:
        def some(pairs: set) -> str:
            listed = ", ".join(f"{symbol} {day}" for symbol, day in sorted(pairs)[:5])
            return f"{len(pairs)} ({listed})" if pairs else "none"
        problems.append(
            f"the ledgers differ in measured sessions: the variant has {len(measured['variant'])} measured "
            f"ticker-days and the baseline {len(measured['baseline'])}; in the variant only: "
            f"{some(measured['variant'] - measured['baseline'])}; in the baseline only: "
            f"{some(measured['baseline'] - measured['variant'])}")
    fixed = {"entry_rule": rules.ENTRY_CONFIRMED_CLOSE, "filter_rule": rules.FILTER_DAY_TYPE, "level_set": COMPARE_LEVELS}
    for name in ("variant", "baseline"):
        problems += [f"the {name} ledger's {column} is {facts[name][column]}, not [{want!r}]"
                     for column, want in fixed.items() if facts[name][column] != [want]]
    clean = {"trigger_rule": rules.TRIGGER_BRIEF, "ladder_rule": rules.LADDER_BRIEF, "reentry_rule": rules.REENTRY_NONE}
    problems += [f"the baseline ledger's {column} is {facts['baseline'][column]}, not [{want!r}]"
                 for column, want in clean.items() if facts["baseline"][column] != [want]]
    others = int((ledgers["baseline"]["attempt"] != 1).sum())
    if others:
        problems.append(f"the baseline ledger holds {others} row(s) whose attempt is not 1")
    if number is None:
        carried = ", ".join(f"{column} {facts['variant'][column]}" for column in COMPARE_RULE_COLUMNS)
        problems.append(f"the variant ledger ({carried}) is none of the ten comparisons of the spec")
    else:
        # A comparison without re-entry holds first attempts only; 9 and 10 hold at most a second.
        allowed = (1, 2) if number in COMPARE_SECOND_ATTEMPTS else (1,)
        others = int((~ledgers["variant"]["attempt"].isin(allowed)).sum())
        if others:
            problems.append(f"the variant ledger holds {others} row(s) whose attempt is not "
                            f"{' or '.join(str(a) for a in allowed)}, which comparison {number} does not take")
    return problems


def _compare_period(rows: pd.DataFrame, days: pd.DataFrame, first: int, last: int) -> dict:
    """One ledger's numbers for one period. R per day is ``_per_day``'s, the
    figure r_per_day.csv is written from. NaN, never 0, for a figure whose
    divisor is zero: no measured ticker-day, or no traded row."""
    per_day = _per_day(rows, days, DECISION_SLUG, first, last)
    block = rows[(rows["year"] >= first) & (rows["year"] <= last)]
    traded, measured = per_day["traded_rows"], per_day["measured_sessions"]
    sum_r_atr = float((block[COMPARE_UNIT].astype(float) * block["risk_atr"].astype(float)).sum())
    return {"traded_rows": traded, "sum_r": per_day["sum_r"], "measured_ticker_days": measured,
            "r_per_day": per_day["r_per_day"],
            "r_per_trade": per_day["sum_r"] / traded if traded else math.nan,
            "sum_r_atr": sum_r_atr,
            "r_atr_per_day": sum_r_atr / measured if measured else math.nan,
            "attempt_2_rows": int((block["attempt"] == 2).sum())}


def _r_by_date(rows: pd.DataFrame, dates: list[str]) -> np.ndarray:
    """The sum of ratchet R over the traded rows of each date of *dates*, every
    ticker and every attempt together. A date without a traded row is the sum
    over no rows, 0.0: the R of a measured date on which nothing traded, not a
    stand-in for a missing value."""
    day = rows["day"].astype(str)
    late = rows[(day >= COMPARE_FROM).to_numpy()]
    key = pd.Categorical(late["day"].astype(str), categories=dates)
    if key.isna().any():
        raise ValueError(f"a traded row from {COMPARE_FROM} on is dated outside the measured session dates")
    return late[COMPARE_UNIT].astype(float).groupby(key, observed=False).sum().to_numpy(dtype=float)


def _condition_outcome(checks: list[dict]) -> str:
    if any(check["passed"] is None for check in checks):
        return NOT_EVALUABLE
    return MET if all(check["passed"] for check in checks) else NOT_MET


def _paired_condition(difference: Optional[np.ndarray]) -> dict:
    """Condition 4 from the per-date difference (variant minus baseline), or
    from None when the two ledgers do not share their measured sessions and
    there is no pairing to read."""
    if difference is None:
        dates, mean, se = None, math.nan, math.nan
    else:
        dates, mean, se = mean_se(difference)
        if dates != len(difference):
            raise ValueError("a paired difference is not finite")
    sd = se * math.sqrt(dates) if _known(se) else math.nan
    threshold = COMPARE_Z * se if _known(se) else math.nan
    checks = [_check(f"mean difference at least {COMPARE_Z} standard errors above zero", mean, ">=", threshold),
              _check("mean difference above zero", mean, ">", 0.0)]
    return {"condition": 4, "from": COMPARE_FROM, "dates": dates, "mean": mean, "sd": sd, "se": se, "z": COMPARE_Z,
            "checks": checks, "outcome": _condition_outcome(checks)}


def _not_met(condition: dict) -> str:
    """One condition that is not met, with each comparison that does not hold."""
    failing = []
    for check in condition["checks"]:
        if check["passed"] is False:
            where = f" in {check['period']}" if "period" in check and "period" not in condition else ""
            failing.append(f"{check['check']}{where} ({check['value']:.6g} {check['comparison']} "
                           f"{check['threshold']:.6g} does not hold)")
    period = f" ({condition['period']})" if "period" in condition else ""
    return f"condition {condition['condition']}{period} is not met: {', '.join(failing)}"


def compare(variant: pd.DataFrame, baseline: pd.DataFrame) -> dict:
    """The reruns spec's frozen rule from two ledgers: *variant* (``--trades``)
    and the clean *baseline* (``--compare``). The tree is what comparison.json
    holds: an unavailable number is None. ``variant`` and ``baseline`` carry
    ``trades`` and ``sha256`` as None; the command fills them from the files."""
    ledgers = {"variant": variant, "baseline": baseline}
    for name, ledger in ledgers.items():
        _refuse_unless_rerun_ledger(ledger, name)
    facts = {name: compare_facts(ledger) for name, ledger in ledgers.items()}
    rows = {name: traded_rows(ledger) for name, ledger in ledgers.items()}
    days = {name: sessions(ledger) for name, ledger in ledgers.items()}
    measured = {name: _measured_pairs(days[name]) for name in ledgers}
    number = _matched_comparison(facts["variant"])
    problems = _compare_problems(ledgers, facts, measured, number)
    periods = {label: {name: _compare_period(rows[name], days[name], first, last) for name in ledgers}
               for label, first, last in DECISION_PERIODS}

    # The minimum sample, counted on the variant.
    seconds = (number in COMPARE_SECOND_ATTEMPTS if number is not None
               else facts["variant"]["reentry_rule"] != [rules.REENTRY_NONE])
    counted, column = ("attempt 2 traded rows", "attempt_2_rows") if seconds else ("traded rows", "traded_rows")
    minimum = [_check(f"variant {counted}", periods[label]["variant"][column], ">=", COMPARE_MIN_ROWS[label],
                      period=label) for label, _, _ in DECISION_PERIODS]
    short = [f"{check['period']}: {check['value']} {counted} of the variant, {check['threshold']} required"
             for check in minimum if not check["passed"]]

    # Conditions 1, 2 and 3: one per period.
    conditions, unavailable = [], []
    for position, (label, _, _) in enumerate(DECISION_PERIODS, start=1):
        ours, theirs = periods[label]["variant"], periods[label]["baseline"]
        checks = [_check("R per day above the baseline's", ours["r_per_day"], ">", theirs["r_per_day"], period=label),
                  _check("R per trade at or above the baseline's", ours["r_per_trade"], ">=", theirs["r_per_trade"],
                         period=label)]
        conditions.append({"condition": position, "period": label, "checks": checks,
                           "outcome": _condition_outcome(checks)})
        for name in ledgers:
            if periods[label][name]["measured_ticker_days"] == 0:
                unavailable.append(f"no measured ticker-day in {label} in the {name} ledger")
            elif periods[label][name]["traded_rows"] == 0:
                unavailable.append(f"no traded row in {label} in the {name} ledger: its R per trade is unavailable")

    # Condition 4: the paired difference per session date from COMPARE_FROM on.
    difference = None
    if measured["variant"] == measured["baseline"]:
        dates = sorted({day for _, day in measured["variant"] if day >= COMPARE_FROM})
        difference = _r_by_date(rows["variant"], dates) - _r_by_date(rows["baseline"], dates)
    paired = _paired_condition(difference)
    conditions.append(paired)
    if difference is not None and paired["dates"] < 2:
        unavailable.append(f"{paired['dates']} session date(s) from {COMPARE_FROM} on: the standard error of the "
                           "paired difference is unavailable")

    # Condition 5: R per day as price move in ATR, in each period.
    checks = [_check("R per day in ATR above the baseline's", periods[label]["variant"]["r_atr_per_day"], ">",
                     periods[label]["baseline"]["r_atr_per_day"], period=label) for label, _, _ in DECISION_PERIODS]
    conditions.append({"condition": 5, "checks": checks, "outcome": _condition_outcome(checks)})

    unread = [c["condition"] for c in conditions if c["outcome"] == NOT_EVALUABLE]
    if problems:
        # Two ledgers that cannot be compared: no condition is read as met or not met.
        for condition in conditions:
            condition["outcome"] = NOT_EVALUABLE
    causes = problems + short + unavailable
    if unread and not causes:
        raise AssertionError(f"conditions {unread} are not evaluable and no cause was named")
    if causes:
        outcome, reason = NOT_EVALUABLE, "; ".join(causes)
    elif all(condition["outcome"] == MET for condition in conditions):
        outcome = CANDIDATE
        reason = ("all five conditions are met and every minimum sample is reached: the variant goes to the owner "
                  "as a proposal")
    else:
        outcome = NOT_A_CANDIDATE
        reason = "; ".join(_not_met(condition) for condition in conditions if condition["outcome"] == NOT_MET)
    return _json_safe({
        "rule": COMPARE_RULE, "spec": COMPARE_SPEC, "unit": COMPARE_UNIT, "comparison": number,
        "variant": {"trades": None, "sha256": None, "facts": facts["variant"]},
        "baseline": {"trades": None, "sha256": None, "facts": facts["baseline"]},
        "comparable": {"outcome": NOT_EVALUABLE if problems else MET, "problems": problems},
        "minimum_sample": {"counted": counted, "checks": minimum, "outcome": NOT_EVALUABLE if short else MET},
        "periods": periods, "conditions": conditions, "outcome": outcome, "reason": reason,
    })


def _json_safe(value):
    """A decisions tree as strict JSON holds it: an unavailable number is null."""
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        return None if math.isnan(value) else float(value)
    return value


def main(argv: Optional[list[str]] = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--trades", required=True, type=Path, help="trades.csv written by the trades command")
    p.add_argument("--out", required=True, type=Path, help="output directory")
    p.add_argument("--periods", default=DEFAULT_PERIODS, help="comma-separated YYYY or YYYY-YYYY periods")
    p.add_argument("--cohort", action="append", default=[], metavar="COLUMN",
                   help="a ledger column to split the mean R and trigger-to-T1 tables by (repeatable)")
    p.add_argument("--decide", type=Path, metavar="BASELINE_TRADES",
                   help="the clean baseline's trades.csv: evaluate the frozen decision rules into decisions.json")
    p.add_argument("--compare", type=Path, metavar="BASELINE_TRADES",
                   help="the clean baseline's trades.csv under the same stop rule: evaluate the reruns spec's "
                        "frozen comparison into comparison.json")
    args = p.parse_args(argv)

    ledger = pd.read_csv(args.trades)
    slugs = exit_slugs(ledger)
    periods = parse_periods(args.periods)
    rows = traded_rows(ledger)
    unknown = [column for column in args.cohort if column not in ledger.columns]
    if unknown:
        raise ValueError(f"--cohort names columns the ledger does not hold: {unknown}")
    decisions = None
    if args.decide is not None:
        decisions = decide(ledger, pd.read_csv(args.decide))
        decisions["ledgers"]["baseline"]["trades"] = str(args.decide)
        decisions["ledgers"]["variant"]["trades"] = str(args.trades)
    comparison = None
    if args.compare is not None:
        comparison = compare(ledger, pd.read_csv(args.compare))
        comparison["variant"].update(trades=str(args.trades), sha256=sha256_file(args.trades))
        comparison["baseline"].update(trades=str(args.compare), sha256=sha256_file(args.compare))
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

    if "n_bars" in ledger.columns:
        r_per_day(ledger, rows, slugs, periods).to_csv(args.out / "r_per_day.csv", index=False)
    else:
        print("r_per_day.csv not written: the ledger has no n_bars column, so its measured sessions are unknown")
    for column in args.cohort:
        mean_r_by_period_by(rows, slugs, periods, column).to_csv(
            args.out / f"mean_r_by_period_by_{column}.csv", index=False)
        reach_by_distance_by(rows, "trigger", column).to_csv(
            args.out / f"reach_by_trigger_to_t1_by_{column}.csv", index=False)
    if decisions is not None:
        (args.out / "decisions.json").write_text(json.dumps(decisions, indent=2, allow_nan=False) + "\n")
        for name, rule in decisions["rules"].items():
            print(f"{name}: {rule['outcome']} ({rule['reason']})")
    if comparison is not None:
        (args.out / "comparison.json").write_text(json.dumps(comparison, indent=2, allow_nan=False) + "\n")
        print(f"comparison {comparison['comparison']}: {comparison['outcome']} ({comparison['reason']})")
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
