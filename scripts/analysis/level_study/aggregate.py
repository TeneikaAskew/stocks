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

Usage::

    python -m scripts.analysis.level_study.aggregate --trades <dir>/trades.csv --out <dir> \\
        [--periods 2017-2021,2022-2025,2026] [--cohort COLUMN ...] [--decide <baseline>/trades.csv]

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
    base_problems = _ledger_problems(baseline_facts, "baseline", rules.ENTRY_CONFIRMED_CLOSE, rules.LADDER_BRIEF)
    any_open = _ledger_problems(variant_facts, "variant", rules.ENTRY_CONFIRMED_CLOSE_ANY_OPEN, rules.LADDER_BRIEF)
    guides = _ledger_problems(variant_facts, "variant", rules.ENTRY_CONFIRMED_CLOSE, rules.LADDER_GUIDES_ON_BLANK)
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
