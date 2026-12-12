"""Tests for the level study aggregate command's cohorts, R per day, frozen
decision rules and frozen comparison (FEAT-STRAT-001):
scripts/analysis/level_study/aggregate.py.

Spec: the level study variants spec (Design 4) and, for ``--compare``, the
reruns spec (Design 5). The record's tables that the command already wrote are
tested in tests/scripts/test_level_study_trades.py (section 7b). Every ledger
here is written by hand, in the trades command's columns: one row per side per
ticker-day, and one more for a second attempt.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from scripts.analysis.level_study import aggregate

V1, ANY_OPEN = "confirmed-close-v1", "confirmed-close-any-open-v1"
BRIEF, GUIDES = "brief-v1", "guides-on-blank-v1"
RAW, CLEAN = "raw", "touch-extremes-v1"
NEAR, MIDDLE, FAR = "under 0.30", "0.30 to 0.60", "over 0.60"
DISTANCE = {NEAR: 0.2, MIDDLE: 0.45, FAR: 0.8}   # trigger to T1, in ATR
CHOOSE, SCORE, LAST = "2017-2022", "2023-2025", "2026"
YEAR = {CHOOSE: 2019, SCORE: 2024, LAST: 2026}
MET, NOT_MET, NOT_EVALUABLE = "met", "not met", "not evaluable"


def _side(symbol: str, day: str, side: str = "CALL", *, r: float = np.nan, rung: float = np.nan,
          distance: float = 0.2, reason: str = "", n_bars: float = 390, opened=False, source: str = "",
          entry: str = V1, ladder: str = BRIEF, touch: str = CLEAN, stop: str = "structural-v1") -> dict:
    """One ledger row. Traded when *r* is given: every exit rule's R is *r* and hold-v1's
    max_rung is *rung*; T1 lies *distance* ATR beyond the trigger."""
    traded = not np.isnan(r)
    sign = 1.0 if side == "CALL" else -1.0
    return {
        "symbol": symbol, "day": day, "side": side, "atr": 2.0, "trigger": 100.0, "n_bars": n_bars,
        "entry_rule": entry, "entry_status": "entered" if traded else "not_run", "skip_reason": reason,
        "traded": traded, "fill": 100.0 + sign * 0.1 if traded else np.nan, "stop_rule": stop,
        "stop": 100.0 - sign * 0.9 if traded else np.nan,
        "T1": 100.0 + sign * distance * 2.0 if traded else np.nan, "touch_source": touch,
        "t1_or_loss_r": r, "ratchet_r": r, "hold_r": r,
        "t1_or_loss_max_rung": min(rung, 1) if traded else np.nan, "ratchet_max_rung": rung, "hold_max_rung": rung,
        "opened_through": opened if not np.isnan(n_bars) else np.nan, "ladder_rule": ladder,
        "ladder_source": (source or "brief") if traded else "",
    }


def _trade(symbol: str, day: str, r: float, rung: int = 0, **extra) -> list[dict]:
    """A measured ticker-day with one traded side (the CALL) and one idle side."""
    shared = {k: extra[k] for k in ("entry", "ladder", "touch", "stop") if k in extra}
    return [_side(symbol, day, "CALL", r=r, rung=rung, **extra), _side(symbol, day, "PUT", reason="no_cross", **shared)]


def _idle(symbol: str, day: str, **shared) -> list[dict]:
    """A measured ticker-day (an ok map and bars) on which neither side traded."""
    return [_side(symbol, day, side, reason="no_cross", **shared) for side in ("CALL", "PUT")]


def _unmeasured(symbol: str, day: str, reason: str, **shared) -> list[dict]:
    """A ticker-day with no bars read: no_bars, or a map status that is not ok."""
    return [_side(symbol, day, side, reason=reason, n_bars=np.nan, **shared) for side in ("CALL", "PUT")]


def _days(year: int, count: int, start: int = 0) -> list[str]:
    return [d.strftime("%Y-%m-%d") for d in pd.date_range(f"{year}-01-01", periods=start + count)[start:]]


def _write(path: Path, rows: list[dict]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


def _strict_json(path: Path):
    def refuse(name):
        raise ValueError(f"{path.name} holds the non-JSON constant {name}")
    return json.loads(path.read_text(), parse_constant=refuse)


# ─── Cohorts ──────────────────────────────────────────────────────────────

def _cohort_ledger() -> list[dict]:
    rows = []
    rows += _trade("IWM", "2019-03-01", 1.0, rung=1, distance=0.2, opened=True)
    rows += _trade("IWM", "2019-03-04", -1.0, rung=0, distance=0.45, opened=True)
    rows += _trade("IWM", "2024-03-01", 0.5, rung=1, distance=0.2, opened=False, source="guides")
    rows += _trade("QQQ", "2024-03-01", 0.25, rung=0, distance=0.8, opened=False)
    rows += _trade("QQQ", "2026-03-02", 2.0, rung=2, distance=0.8, opened=False, source="guides")
    rows += _idle("SPY", "2026-03-02")
    rows += _unmeasured("SPY", "2026-03-03", "no_bars")
    return rows


def test_cohort_writes_one_block_per_value_with_counts_that_sum_to_the_traded_rows(tmp_path):
    trades_csv = _write(tmp_path / "trades.csv", _cohort_ledger())
    out = tmp_path / "tables"
    assert aggregate.main(["--trades", str(trades_csv), "--out", str(out), "--periods", "2017-2022,2023-2025,2026",
                           "--cohort", "opened_through", "--cohort", "ladder_source"]) == 0
    traded = 5
    for column, values in (("opened_through", {"True", "False"}), ("ladder_source", {"brief", "guides"})):
        mean_r = pd.read_csv(out / f"mean_r_by_period_by_{column}.csv", dtype={column: str})
        assert list(mean_r.columns) == [column, "exit_rule", "period", "n", "mean_r", "se"]
        assert set(mean_r[column]) == values
        for slug in ("t1_or_loss", "ratchet", "hold"):
            assert mean_r[mean_r.exit_rule == slug].n.sum() == traded, (column, slug)
        reach = pd.read_csv(out / f"reach_by_trigger_to_t1_by_{column}.csv", dtype={column: str})
        assert list(reach.columns) == [column, "bucket", "n", "t1_reach", "denominator"]
        assert set(reach[column]) == values and reach.n.sum() == traded, column
        for value, block in reach.groupby(column):
            assert block.n.sum() == block.denominator.iloc[0] and block.denominator.nunique() == 1, (column, value)
            assert set(block.bucket) >= {NEAR, MIDDLE, FAR}
        assert reach.groupby(column).denominator.first().sum() == traded

    mean_r = pd.read_csv(out / "mean_r_by_period_by_opened_through.csv", dtype={"opened_through": str})
    mean_r = mean_r.set_index(["opened_through", "exit_rule", "period"])
    opened = mean_r.loc[("True", "ratchet", CHOOSE)]
    assert opened.n == 2 and opened.mean_r == pytest.approx(0.0) and opened.se == pytest.approx(1.0)
    assert mean_r.loc[("True", "ratchet", SCORE), "n"] == 0 and np.isnan(mean_r.loc[("True", "ratchet", SCORE), "mean_r"])
    rest = mean_r.loc[("False", "hold", SCORE)]
    assert rest.n == 2 and rest.mean_r == pytest.approx(0.375)
    assert mean_r.loc[("False", "hold", LAST), "n"] == 1 and np.isnan(mean_r.loc[("False", "hold", LAST), "se"])

    reach = pd.read_csv(out / "reach_by_trigger_to_t1_by_ladder_source.csv").set_index(["ladder_source", "bucket"])
    assert reach.loc[("guides", NEAR), "n"] == 1 and reach.loc[("guides", NEAR), "t1_reach"] == pytest.approx(1.0)
    assert reach.loc[("guides", FAR), "n"] == 1 and reach.loc[("guides", MIDDLE), "n"] == 0
    assert np.isnan(reach.loc[("guides", MIDDLE), "t1_reach"])   # an unavailable rate is NaN, never 0
    assert reach.loc[("brief", NEAR), "n"] == 1 and reach.loc[("brief", MIDDLE), "n"] == 1
    assert reach.loc[("brief", FAR), "t1_reach"] == pytest.approx(0.0) and reach.loc[("brief", FAR), "denominator"] == 3
    _strict_json(out / "summary.json")


def test_cohort_counts_a_traded_row_whose_value_is_empty(tmp_path):
    """A traded row with no value in the cohort column is a block of its own, so the counts
    still sum to the traded rows."""
    rows = _cohort_ledger()
    rows[0]["note"], rows[2]["note"] = "a", "a"
    trades_csv = _write(tmp_path / "trades.csv", rows)
    assert aggregate.main(["--trades", str(trades_csv), "--out", str(tmp_path / "t"), "--cohort", "note"]) == 0
    reach = pd.read_csv(tmp_path / "t" / "reach_by_trigger_to_t1_by_note.csv", keep_default_na=False)
    assert set(reach.note) == {"a", "(empty)"} and reach.n.astype(int).sum() == 5
    assert reach[reach.note == "(empty)"].n.astype(int).sum() == 3


def test_cohort_refuses_a_column_the_ledger_does_not_hold(tmp_path):
    trades_csv = _write(tmp_path / "trades.csv", _cohort_ledger())
    with pytest.raises(ValueError, match="no_such_column"):
        aggregate.main(["--trades", str(trades_csv), "--out", str(tmp_path / "t"), "--cohort", "no_such_column"])
    assert not (tmp_path / "t").exists()


def test_cohort_leaves_the_records_tables_as_they_were(tmp_path):
    """--cohort adds files; the tables the command wrote before it are the same bytes with or
    without it (summary.json names its ledger, so both runs read the same path)."""
    trades_csv = _write(tmp_path / "trades.csv", _cohort_ledger())
    assert aggregate.main(["--trades", str(trades_csv), "--out", str(tmp_path / "plain")]) == 0
    assert aggregate.main(["--trades", str(trades_csv), "--out", str(tmp_path / "cohort"),
                           "--cohort", "opened_through"]) == 0
    before = ["reach_rates.csv", "mean_r_by_period.csv", "reach_by_trigger_to_t1.csv", "reach_by_fill_to_t1.csv",
              "summary.json"]
    for name in before + ["r_per_day.csv"]:
        assert (tmp_path / "plain" / name).read_bytes() == (tmp_path / "cohort" / name).read_bytes(), name
    assert sorted(p.name for p in (tmp_path / "plain").iterdir()) == sorted(before + ["r_per_day.csv"])
    assert sorted(p.name for p in (tmp_path / "cohort").iterdir()) == sorted(
        before + ["r_per_day.csv", "mean_r_by_period_by_opened_through.csv",
                  "reach_by_trigger_to_t1_by_opened_through.csv"])


# ─── R per day ────────────────────────────────────────────────────────────

def test_r_per_day_counts_a_measured_day_with_no_trade_as_zero_and_leaves_out_an_unmeasured_one(tmp_path):
    """One traded day (+1.5 R), one measured day without a trade and one no_bars day: the sum
    over two days. The no_bars day is in neither the numerator nor the denominator; it is
    counted beside the figure, as is a day with no map."""
    rows = (_trade("IWM", "2026-03-02", 1.5, rung=1) + _idle("IWM", "2026-03-03")
            + _unmeasured("IWM", "2026-03-04", "no_bars"))
    rows += _unmeasured("QQQ", "2026-03-02", "stale_daily") + _trade("QQQ", "2026-03-03", -1.0)
    rows += _trade("QQQ", "2024-05-01", 0.5) + _unmeasured("SPY", "2024-05-01", "session_bars_unavailable")
    trades_csv = _write(tmp_path / "trades.csv", rows)
    assert aggregate.main(["--trades", str(trades_csv), "--out", str(tmp_path / "t"),
                           "--periods", "2017-2022,2023-2025,2026"]) == 0
    table = pd.read_csv(tmp_path / "t" / "r_per_day.csv")
    assert list(table.columns) == ["exit_rule", "period", "symbol", "traded_rows", "sum_r", "measured_sessions",
                                   "r_per_day", "sessions_without_map", "sessions_without_bars"]
    assert set(table.exit_rule) == {"t1_or_loss", "ratchet", "hold"} and set(table.symbol) == {"ALL", "IWM", "QQQ", "SPY"}
    by = table.set_index(["exit_rule", "period", "symbol"])
    for slug in ("t1_or_loss", "ratchet", "hold"):
        iwm = by.loc[(slug, LAST, "IWM")]
        assert iwm.traded_rows == 1 and iwm.sum_r == pytest.approx(1.5) and iwm.measured_sessions == 2
        assert iwm.r_per_day == pytest.approx(1.5 / 2)
        assert iwm.sessions_without_bars == 1 and iwm.sessions_without_map == 0
    qqq = by.loc[("ratchet", LAST, "QQQ")]
    assert qqq.measured_sessions == 1 and qqq.r_per_day == pytest.approx(-1.0)
    assert qqq.sessions_without_map == 1 and qqq.sessions_without_bars == 0
    pooled = by.loc[("ratchet", LAST, "ALL")]
    assert pooled.traded_rows == 2 and pooled.sum_r == pytest.approx(0.5) and pooled.measured_sessions == 3
    assert pooled.r_per_day == pytest.approx(0.5 / 3)
    assert pooled.sessions_without_map == 1 and pooled.sessions_without_bars == 1
    # No measured session: the figure is unavailable (NaN), never 0; the days left out are still counted.
    spy = by.loc[("ratchet", SCORE, "SPY")]
    assert spy.measured_sessions == 0 and np.isnan(spy.r_per_day) and spy.sessions_without_map == 1
    empty = by.loc[("ratchet", CHOOSE, "ALL")]
    assert empty.measured_sessions == 0 and empty.traded_rows == 0 and np.isnan(empty.r_per_day)
    assert by.loc[("hold", SCORE, "ALL"), "r_per_day"] == pytest.approx(0.5)
    _strict_json(tmp_path / "t" / "summary.json")


def test_a_second_attempt_is_a_trade_of_its_day(tmp_path):
    """A re-entry ledger holds two traded rows for one side of one ticker-day (attempt 1 and
    attempt 2). Both are trades of that day: the day's R is their sum, over one measured
    ticker-day, and the traded-row count is 2 (the reruns spec, Design 4)."""
    first, idle = _trade("IWM", "2026-03-02", -1.0)
    second = dict(first, t1_or_loss_r=0.4, ratchet_r=1.5, hold_r=2.0, ratchet_max_rung=1, hold_max_rung=1)
    rows = [dict(first, attempt=1), dict(second, attempt=2), dict(idle, attempt=1)]
    rows += [dict(row, attempt=1) for row in _idle("IWM", "2026-03-03")]
    rows = [dict(row, reentry_rule="after-stop-v1") for row in rows]
    trades_csv = _write(tmp_path / "trades.csv", rows)
    assert aggregate.main(["--trades", str(trades_csv), "--out", str(tmp_path / "t"),
                           "--periods", "2017-2022,2023-2025,2026"]) == 0
    by = pd.read_csv(tmp_path / "t" / "r_per_day.csv").set_index(["exit_rule", "period", "symbol"])
    for slug, total in (("t1_or_loss", -0.6), ("ratchet", 0.5), ("hold", 1.0)):
        for symbol in ("IWM", "ALL"):
            row = by.loc[(slug, LAST, symbol)]
            assert row.traded_rows == 2 and row.sum_r == pytest.approx(total), (slug, symbol)
            # Two ticker-days were measured: the day with both attempts counts once.
            assert row.measured_sessions == 2 and row.r_per_day == pytest.approx(total / 2), (slug, symbol)
    assert len(aggregate.traded_rows(pd.read_csv(trades_csv))) == 2
    assert len(aggregate.sessions(pd.read_csv(trades_csv))) == 2
    mean_r = pd.read_csv(tmp_path / "t" / "mean_r_by_period.csv")
    assert set(mean_r[mean_r.period == LAST].n) == {2}


def test_r_per_day_refuses_a_ticker_day_it_cannot_place(tmp_path):
    """A traded row on a day the ledger says had no bars is a ledger that contradicts itself."""
    rows = _trade("IWM", "2026-03-02", 1.5)
    rows[1]["n_bars"], rows[1]["skip_reason"] = np.nan, "no_bars"
    trades_csv = _write(tmp_path / "trades.csv", rows)
    with pytest.raises(ValueError, match="IWM 2026-03-02"):
        aggregate.main(["--trades", str(trades_csv), "--out", str(tmp_path / "t")])


def test_a_ledger_without_n_bars_gets_no_r_per_day_table(tmp_path, capsys):
    """Whether a ticker-day was measured is read from n_bars. A ledger without it (the record's
    own) gets the record's tables and no r_per_day.csv, and the command says so."""
    frame = pd.DataFrame(_cohort_ledger()).drop(columns=["n_bars"])
    frame.to_csv(tmp_path / "trades.csv", index=False)
    assert aggregate.main(["--trades", str(tmp_path / "trades.csv"), "--out", str(tmp_path / "t")]) == 0
    assert not (tmp_path / "t" / "r_per_day.csv").exists() and (tmp_path / "t" / "reach_rates.csv").exists()
    assert "r_per_day.csv not written" in capsys.readouterr().out


# ─── The frozen decision rules ────────────────────────────────────────────

def _bucket_trades(symbol: str, period: str, bucket: str, n: int, reached: int, r: float = 0.1,
                   start: int = 0, **extra) -> list[dict]:
    """*n* traded ticker-days in *period* whose T1 lies in *bucket*, *reached* of them reaching it."""
    rows = []
    for i, day in enumerate(_days(YEAR[period], n, start)):
        rows += _trade(symbol, day, r, rung=1 if i < reached else 0, distance=DISTANCE[bucket], **extra)
    return rows


def _card_ledger(rates: dict, **extra) -> list[dict]:
    """A baseline whose buckets hold rates[period][bucket] = (n, reached)."""
    rows = []
    for period, buckets in rates.items():
        for symbol, bucket in (("IWM", NEAR), ("QQQ", MIDDLE), ("SPY", FAR)):
            n, reached = buckets[bucket]
            rows += _bucket_trades(symbol, period, bucket, n, reached, **extra)
    return rows


GOOD_RATES = {CHOOSE: {NEAR: (100, 60), MIDDLE: (100, 45), FAR: (100, 30)},
              SCORE: {NEAR: (100, 50), MIDDLE: (100, 40), FAR: (100, 20)},    # each exactly 10 points or less away
              LAST: {NEAR: (20, 15), MIDDLE: (20, 6), FAR: (20, 5)}}          # 75%, 30%, 25%: within 15 points


def _with(rates: dict, period: str, bucket: str, value: tuple) -> dict:
    out = {p: dict(b) for p, b in rates.items()}
    out[period][bucket] = value
    return out


def _decide(variant: list[dict], baseline: list[dict]) -> dict:
    return aggregate.decide(pd.DataFrame(variant), pd.DataFrame(baseline))


def _check(rule: dict, name: str, **where) -> dict:
    hits = [c for c in rule["checks"] if c["check"] == name and all(c.get(k) == v for k, v in where.items())]
    assert len(hits) == 1, (name, where, [c["check"] for c in rule["checks"]])
    return hits[0]


def _rule_1(rates: dict, **extra) -> dict:
    baseline = _card_ledger(rates, **extra)
    return _decide(baseline, baseline)["rules"]["card_rates"]


def _opened(period: str, n: int, r: float, start: int = 200, **extra) -> list[dict]:
    """*n* opened-through trades in *period*, as the any-open run adds them."""
    rows = []
    for day in _days(YEAR[period], n, start):
        rows += _trade("IWM", day, r, opened=True, distance=0.2, **extra)
    return rows


def _base(r: dict, entry: str = V1, ladder: str = BRIEF, **extra) -> list[dict]:
    """Ten trades and ten idle measured days in each period, each trade scoring r[period]."""
    rows = []
    for period in (CHOOSE, SCORE, LAST):
        for day in _days(YEAR[period], 10):
            rows += _trade("SPY", day, r[period], entry=entry, ladder=ladder, **extra)
        for day in _days(YEAR[period], 10, 10):
            rows += _idle("SPY", day, entry=entry, ladder=ladder, **extra)
    return rows


FLAT = {CHOOSE: 0.1, SCORE: 0.1, LAST: 0.1}


def _rule_2(cohort: dict, variant_r: dict = FLAT, baseline_r: dict = FLAT) -> dict:
    """cohort[period] = (n, R of each): the opened-through trades the any-open run adds."""
    variant = _base(variant_r, entry=ANY_OPEN)
    for period, (n, r) in cohort.items():
        variant += _opened(period, n, r, entry=ANY_OPEN)
    return _decide(variant, _base(baseline_r))["rules"]["opened_through"]


def _blank(period: str, n: int, r: float, start: int = 200) -> list[dict]:
    """*n* blank-card trades in *period*, as the guides ladder adds them."""
    rows = []
    for day in _days(YEAR[period], n, start):
        rows += _trade("QQQ", day, r, rung=1, source="guides", ladder=GUIDES)
    return rows


def _rule_3(blank: dict, baseline_r: dict = FLAT) -> dict:
    variant = _base(FLAT, ladder=GUIDES)
    for period, (n, r) in blank.items():
        variant += _blank(period, n, r)
    return _decide(variant, _base(baseline_r))["rules"]["blank_cards"]


def test_frozen_decisions(tmp_path):
    """Design 4's three rules, each driven to each outcome on written ledgers. A period with
    fewer trades than a rule requires is 'not evaluable', never 'met'."""
    # ── Rule 1, card rates: the clean baseline alone ──────────────────────
    rule = _rule_1(GOOD_RATES)
    assert rule["outcome"] == MET, rule["reason"]
    assert rule["rates"][CHOOSE][NEAR] == {"n": 100, "reached": 60, "t1_reach": pytest.approx(0.60)}
    assert rule["rates"]["all years"][NEAR] == {"n": 220, "reached": 125, "t1_reach": pytest.approx(125 / 220)}
    count = _check(rule, "trades in bucket", period=SCORE, bucket=FAR)
    assert (count["value"], count["comparison"], count["threshold"], count["passed"]) == (100, ">=", 100, True)
    drift = _check(rule, "rate within points of 2017-2022", period=SCORE, bucket=NEAR)
    assert drift["value"] == pytest.approx(0.10) and drift["threshold"] == 0.10 and drift["passed"] is True
    assert drift["rate"] == pytest.approx(0.50) and drift["rate_2017_2022"] == pytest.approx(0.60)
    assert _check(rule, "rate within points of 2017-2022", period=LAST, bucket=NEAR)["threshold"] == 0.15
    order = _check(rule, "bucket order", period=LAST, above=NEAR, below=MIDDLE)
    assert order["value"] == pytest.approx(0.75) and order["threshold"] == pytest.approx(0.30) and order["comparison"] == ">"
    assert len([c for c in rule["checks"] if c["check"] == "bucket order"]) == 6
    assert all(c["passed"] is True for c in rule["checks"])

    # Not met: 2023-2025's near bucket 11 points from 2017-2022's; the order broken in 2026;
    # 2026's far bucket 16 points away; two buckets level in one period (above means strictly).
    for rates, failing in (
        (_with(GOOD_RATES, SCORE, NEAR, (100, 49)), ("rate within points of 2017-2022", {"period": SCORE, "bucket": NEAR})),
        (_with(GOOD_RATES, LAST, MIDDLE, (20, 16)), ("bucket order", {"period": LAST, "above": NEAR, "below": MIDDLE})),
        (_with(GOOD_RATES, LAST, FAR, (50, 23)), ("rate within points of 2017-2022", {"period": LAST, "bucket": FAR})),
        (_with(GOOD_RATES, SCORE, MIDDLE, (100, 50)), ("bucket order", {"period": SCORE, "above": NEAR, "below": MIDDLE})),
    ):
        rule = _rule_1(rates)
        assert rule["outcome"] == NOT_MET, (rates, rule["reason"])
        assert _check(rule, failing[0], **failing[1])["passed"] is False
        assert failing[0] in rule["reason"]

    # Not evaluable: 99 trades in one bucket of 2023-2025 with every rate passing, and a 2026
    # bucket with no trade (no rate to compare). Never 'met'.
    rule = _rule_1(_with(GOOD_RATES, SCORE, FAR, (99, 20)))
    assert rule["outcome"] == NOT_EVALUABLE and "99" in rule["reason"] and SCORE in rule["reason"]
    assert _check(rule, "trades in bucket", period=SCORE, bucket=FAR)["passed"] is False
    rule = _rule_1(_with(GOOD_RATES, CHOOSE, NEAR, (99, 60)))
    assert rule["outcome"] == NOT_EVALUABLE
    rule = _rule_1(_with(GOOD_RATES, LAST, MIDDLE, (0, 0)))
    assert rule["outcome"] == NOT_EVALUABLE and LAST in rule["reason"]
    assert rule["rates"][LAST][MIDDLE] == {"n": 0, "reached": 0, "t1_reach": None}
    # Too few trades and a broken order together: still not evaluable, not 'not met'.
    rule = _rule_1(_with(_with(GOOD_RATES, SCORE, FAR, (99, 20)), LAST, MIDDLE, (20, 16)))
    assert rule["outcome"] == NOT_EVALUABLE
    # The rule is read on clean bars under the structural stop: a raw baseline is not evaluable.
    rule = _rule_1(GOOD_RATES, touch=RAW)
    assert rule["outcome"] == NOT_EVALUABLE and CLEAN in rule["reason"]
    assert _rule_1(GOOD_RATES, stop="five-minute-floored-v1")["outcome"] == NOT_EVALUABLE

    # ── Rule 2, opened-through sessions: the any-open run against the baseline ──
    good = {CHOOSE: (40, 0.2), SCORE: (100, 0.3), LAST: (5, 0.5)}
    rule = _rule_2(good)
    assert rule["outcome"] == MET, rule["reason"]
    assert rule["candidate"] is True
    assert rule["cohort"][SCORE]["n"] == 100 and rule["cohort"][SCORE]["mean_r"] == pytest.approx(0.3)
    choose = _check(rule, "cohort mean R above zero", period=CHOOSE)
    assert choose["value"] == pytest.approx(0.2) and choose["threshold"] == 0 and choose["comparison"] == ">"
    count = _check(rule, "cohort trades", period=SCORE)
    assert (count["value"], count["threshold"], count["passed"]) == (100, 100, True)
    per_day = _check(rule, "R per day at or above the baseline's", period=SCORE)
    # Baseline: 10 trades at 0.1 over 20 measured days. The run with the cohort: 100 more days.
    assert per_day["threshold"] == pytest.approx(1.0 / 20) and per_day["value"] == pytest.approx((1.0 + 30.0) / 120)
    assert per_day["comparison"] == ">=" and per_day["passed"] is True
    assert rule["r_per_day"][SCORE]["baseline"]["measured_sessions"] == 20
    assert rule["r_per_day"][SCORE]["variant"]["measured_sessions"] == 120

    # Not a candidate: the cohort loses in 2017-2022. What it did later is an observation only.
    rule = _rule_2({CHOOSE: (40, -0.1), SCORE: (100, 0.9), LAST: (5, 0.9)})
    assert rule["outcome"] == NOT_MET and rule["candidate"] is False and "not a candidate" in rule["reason"]
    assert rule["cohort"][SCORE]["mean_r"] == pytest.approx(0.9)
    assert _rule_2({CHOOSE: (40, 0.0), SCORE: (100, 0.9), LAST: (5, 0.9)})["outcome"] == NOT_MET   # zero is not above zero
    # A candidate that loses in 2026, and one whose R per day falls below the baseline's.
    rule = _rule_2({CHOOSE: (40, 0.2), SCORE: (100, 0.3), LAST: (5, -0.5)})
    assert rule["outcome"] == NOT_MET and rule["candidate"] is True
    assert _check(rule, "cohort mean R above zero", period=LAST)["passed"] is False
    rule = _rule_2(good, variant_r={CHOOSE: 0.1, SCORE: 0.1, LAST: -3.0})
    assert rule["outcome"] == NOT_MET
    assert _check(rule, "R per day at or above the baseline's", period=LAST)["passed"] is False
    assert _check(rule, "cohort mean R above zero", period=LAST)["passed"] is True

    # Not evaluable: a candidate with 99 trades in 2023-2025, a cohort with no trade in the
    # choosing period or in 2026, and a --trades ledger that is not the any-open run.
    rule = _rule_2({CHOOSE: (40, 0.2), SCORE: (99, 0.3), LAST: (5, 0.5)})
    assert rule["outcome"] == NOT_EVALUABLE and "99" in rule["reason"]
    assert _check(rule, "cohort trades", period=SCORE)["passed"] is False
    assert _rule_2({SCORE: (100, 0.3), LAST: (5, 0.5)})["outcome"] == NOT_EVALUABLE
    assert _rule_2({CHOOSE: (40, 0.2), SCORE: (100, 0.3)})["outcome"] == NOT_EVALUABLE
    rule = _decide(_base(FLAT), _base(FLAT))["rules"]["opened_through"]
    assert rule["outcome"] == NOT_EVALUABLE and ANY_OPEN in rule["reason"]

    # ── Rule 3, blank cards: the guides run against the baseline ─────────
    rule = _rule_3({CHOOSE: (10, 0.2), SCORE: (10, 0.1), LAST: (10, 0.3)})
    assert rule["outcome"] == MET, rule["reason"]
    assert rule["cohort"][CHOOSE] == {"n": 10, "mean_r": pytest.approx(0.2), "se": pytest.approx(0.0),
                                      "t1_reach": pytest.approx(1.0)}
    assert rule["pooled"][CHOOSE]["n"] == 20 and rule["pooled"][CHOOSE]["mean_r"] == pytest.approx(0.15)
    per_day = _check(rule, "pooled R per day at or above the baseline's", period=LAST)
    assert per_day["value"] == pytest.approx((1.0 + 3.0) / 30) and per_day["threshold"] == pytest.approx(1.0 / 20)
    assert per_day["below_baseline"] is False and per_day["passed"] is True
    assert "labelled a guide" in rule["card"]
    # Pooled R per day below the baseline's in one period: recorded, and nothing else follows.
    rule = _rule_3({CHOOSE: (10, 0.2), SCORE: (10, -0.5), LAST: (10, 0.3)})
    assert rule["outcome"] == NOT_MET and SCORE in rule["reason"]
    assert _check(rule, "pooled R per day at or above the baseline's", period=SCORE)["below_baseline"] is True
    assert _check(rule, "pooled R per day at or above the baseline's", period=LAST)["below_baseline"] is False
    # Not evaluable: a period with no measured session, and a --trades ledger without the guides.
    variant = [row for row in _base(FLAT, ladder=GUIDES) + _blank(CHOOSE, 5, 0.2) if not row["day"].startswith("2026")]
    rule = _decide(variant, _base(FLAT))["rules"]["blank_cards"]
    assert rule["outcome"] == NOT_EVALUABLE and LAST in rule["reason"]
    rule = _decide(_base(FLAT), _base(FLAT))["rules"]["blank_cards"]
    assert rule["outcome"] == NOT_EVALUABLE and GUIDES in rule["reason"]

    # ── The command: --decide BASELINE_TRADES writes decisions.json ───────
    baseline = _card_ledger(GOOD_RATES)
    variant = [dict(row, entry_rule=ANY_OPEN) for row in baseline] + _opened(CHOOSE, 40, -0.2, start=300, entry=ANY_OPEN)
    base_csv = _write(tmp_path / "clean" / "trades.csv", baseline)
    variant_csv = _write(tmp_path / "any-open" / "trades.csv", variant)
    out = tmp_path / "tables"
    assert aggregate.main(["--trades", str(variant_csv), "--out", str(out), "--decide", str(base_csv)]) == 0
    decisions = _strict_json(out / "decisions.json")
    assert decisions["ledgers"]["baseline"]["trades"] == str(base_csv)
    assert decisions["ledgers"]["variant"]["trades"] == str(variant_csv)
    assert decisions["ledgers"]["variant"]["entry_rule"] == [ANY_OPEN] and decisions["ledgers"]["baseline"]["traded_rows"] == 660
    assert decisions["periods"] == {"choose": CHOOSE, "score": [SCORE, LAST]}
    assert decisions["r"] == {"exit_rule": "ratchet-v1", "stop_rule": "structural-v1", "touch_source": CLEAN}
    rules = decisions["rules"]
    assert set(rules) == {"card_rates", "opened_through", "blank_cards"}
    assert rules["card_rates"]["outcome"] == MET
    assert rules["opened_through"]["outcome"] == NOT_MET and rules["opened_through"]["candidate"] is False
    assert rules["blank_cards"]["outcome"] == NOT_EVALUABLE
    for rule in rules.values():
        assert rule["outcome"] in (MET, NOT_MET, NOT_EVALUABLE) and isinstance(rule["reason"], str) and rule["reason"]
        for check in rule["checks"]:
            assert {"check", "value", "comparison", "threshold", "passed"} <= set(check), check
    # Without --decide the command writes no decisions.json.
    assert aggregate.main(["--trades", str(variant_csv), "--out", str(tmp_path / "plain")]) == 0
    assert not (tmp_path / "plain" / "decisions.json").exists()
    # A baseline that is not a ledger the command can read is refused, not guessed at.
    with pytest.raises(FileNotFoundError):
        aggregate.main(["--trades", str(variant_csv), "--out", str(tmp_path / "bad"), "--decide", str(tmp_path / "nope.csv")])


# --- The frozen comparison (the reruns spec, Design 5) ---

CANDIDATE, NOT_A_CANDIDATE = "candidate", "not a candidate"
STRUCTURAL, FIVE_MINUTE = "structural-v1", "five-minute-floored-v1"
BRIEF_TRIGGER, NEAREST_ANY = "brief-trigger-v1", "nearest-any-v1"
FULL, NEAREST_FIRST = "full-v1", "nearest-first-v1"
DAY_TYPE, NO_REENTRY, AFTER_STOP = "day-type-v1", "none", "after-stop-v1"
# The ten comparisons of Design 5: the variant's trigger, ladder, re-entry and stop rule.
TEN = {
    1: (NEAREST_ANY, FULL, NO_REENTRY, STRUCTURAL),
    2: ("nearest-any-floored-v1", FULL, NO_REENTRY, STRUCTURAL),
    3: ("nearest-structural-v1", FULL, NO_REENTRY, STRUCTURAL),
    4: (BRIEF_TRIGGER, FULL, NO_REENTRY, STRUCTURAL),
    5: (BRIEF_TRIGGER, NEAREST_FIRST, NO_REENTRY, STRUCTURAL),
    6: (BRIEF_TRIGGER, "brief-plus-guides-v1", NO_REENTRY, STRUCTURAL),
    7: (BRIEF_TRIGGER, "brief-plus-mids-v1", NO_REENTRY, STRUCTURAL),
    8: (BRIEF_TRIGGER, "builder-unspaced-v1", NO_REENTRY, STRUCTURAL),
    9: (BRIEF_TRIGGER, BRIEF, AFTER_STOP, STRUCTURAL),
    10: (BRIEF_TRIGGER, BRIEF, AFTER_STOP, FIVE_MINUTE),
}
MINIMUM = {CHOOSE: 100, SCORE: 100, LAST: 30}
COMPARISON_KEYS = ["rule", "spec", "unit", "comparison", "variant", "baseline", "comparable", "minimum_sample",
                   "periods", "conditions", "outcome", "reason"]
PERIOD_KEYS = ["traded_rows", "sum_r", "measured_ticker_days", "r_per_day", "r_per_trade", "sum_r_atr",
               "r_atr_per_day", "attempt_2_rows"]
COMPARE_DAYS = {CHOOSE: 120, SCORE: 120, LAST: 40}   # measured SPY days of each period in every ledger
PERIOD_OF_YEAR = {str(year): period for period, year in YEAR.items()}


def _compare_rows(rows: list[dict], *, risk: float = np.nan, trigger_rule: str = BRIEF_TRIGGER,
                  level_set: str = "map", filter_rule: str = DAY_TYPE, reentry_rule: str = NO_REENTRY,
                  attempt: int = 1) -> list[dict]:
    """Rows in the rerun trades command's columns: the rule names and the attempt on every
    row, and the risk in ATR on a traded one."""
    return [dict(row, risk_atr=risk if row["traded"] else np.nan, filter_rule=filter_rule,
                 trigger_rule=trigger_rule, level_set=level_set, attempt=attempt, reentry_rule=reentry_rule)
            for row in rows]


def _compare_ledger(trades: dict, *, days: dict = COMPARE_DAYS, symbol: str = "SPY", ladder: str = BRIEF,
                    stop: str = STRUCTURAL, touch: str = CLEAN, entry: str = V1, **columns) -> list[dict]:
    """A ledger with days[period] measured ticker-days of *symbol* in each period. The first
    len(trades[period]) of them hold one trade each, given as (ratchet R, risk in ATR); the
    rest are measured days without a trade."""
    shared = {"ladder": ladder, "stop": stop, "touch": touch, "entry": entry}
    rows = []
    for period in (CHOOSE, SCORE, LAST):
        dates, taken = _days(YEAR[period], days[period]), trades.get(period, [])
        assert len(taken) <= len(dates), (period, len(taken), len(dates))
        for day, (r, risk) in zip(dates, taken):
            rows += _compare_rows(_trade(symbol, day, r, **shared), risk=risk, **columns)
        for day in dates[len(taken):]:
            rows += _compare_rows(_idle(symbol, day, **shared), **columns)
    return rows


def _flat(n: int, r: float, risk: float) -> list[tuple]:
    return [(r, risk)] * n


def _swap(trades: dict, period: str, taken: list) -> dict:
    return {**trades, period: taken}


def _reentry_ledger(firsts: dict, seconds: dict, **config) -> list[dict]:
    """A re-entry run: firsts[period] first attempts, each stopped at -1 R on 0.5 ATR of risk,
    and on the first seconds[period] of those days one more row for the same side: attempt 2,
    +1.5 R on the same risk."""
    rows, left = [], dict(seconds)
    for row in _compare_ledger({p: _flat(n, -1.0, 0.5) for p, n in firsts.items()}, reentry_rule=AFTER_STOP, **config):
        rows.append(row)
        period = PERIOD_OF_YEAR[row["day"][:4]]
        if row["traded"] and left[period] > 0:
            rows.append(dict(row, attempt=2, t1_or_loss_r=1.5, ratchet_r=1.5, hold_r=1.5))
            left[period] -= 1
    return rows


# The clean baseline: +0.25 R a trade on 0.5 ATR of risk. Per period: 100 trades over 120
# measured days (sum 25 R, 12.5 ATR), and in 2026 30 trades over 40 days (7.5 R, 3.75 ATR).
BASE_TRADES = {CHOOSE: _flat(100, 0.25, 0.5), SCORE: _flat(100, 0.25, 0.5), LAST: _flat(30, 0.25, 0.5)}
# A variant ahead on every measure: +0.5 R a trade on 1.0 ATR of risk, 110, 110 and 35 trades.
GOOD_TRADES = {CHOOSE: _flat(110, 0.5, 1.0), SCORE: _flat(110, 0.5, 1.0), LAST: _flat(35, 0.5, 1.0)}

_HOLDS = {">": lambda value, threshold: value > threshold, ">=": lambda value, threshold: value >= threshold}


def _holds(check: dict):
    if check["value"] is None or check["threshold"] is None:
        return None
    return _HOLDS[check["comparison"]](check["value"], check["threshold"])


def _verdict_from_the_file(doc: dict) -> str:
    """The verdict a reader recomputes from comparison.json alone: the problems listed, each
    minimum's count beside its threshold, and each condition's numbers beside theirs."""
    doc = json.loads(json.dumps(doc, allow_nan=False))
    read = [[_holds(check) for check in condition["checks"]] for condition in doc["conditions"]]
    if (doc["comparable"]["problems"] or not all(_holds(check) for check in doc["minimum_sample"]["checks"])
            or any(held is None for checks in read for held in checks)):
        return NOT_EVALUABLE
    return CANDIDATE if all(all(checks) for checks in read) else NOT_A_CANDIDATE


def _compare(variant: list[dict], baseline: list[dict]) -> dict:
    doc = aggregate.compare(pd.DataFrame(variant), pd.DataFrame(baseline))
    assert list(doc) == COMPARISON_KEYS
    assert doc["outcome"] == _verdict_from_the_file(doc), doc["reason"]
    for condition in doc["conditions"]:
        for check in condition["checks"]:
            assert check["passed"] == _holds(check), check
    assert isinstance(doc["reason"], str) and doc["reason"]
    return doc


def _outcomes(doc: dict) -> list[str]:
    return [condition["outcome"] for condition in doc["conditions"]]


def _conditions_named(doc: dict) -> list[int]:
    """The conditions the overall reason names."""
    return sorted({int(number) for number in re.findall(r"condition (\d)", doc["reason"])})


def _only(number: int) -> list[str]:
    return [NOT_MET if k == number else MET for k in range(1, 6)]


def test_frozen_comparison(tmp_path):
    """Design 5's frozen rule, driven to each outcome on written ledgers. Every expected
    number is worked out here by hand from the rows the ledger helper writes. A comparison
    below a minimum, or between ledgers that cannot be compared, is 'not evaluable': never
    'candidate', and never reported as failing a condition."""
    assert aggregate.COMPARE_Z == 2.58 and aggregate.COMPARE_FROM == "2023-01-01"
    assert aggregate.COMPARE_MIN_ROWS == MINIMUM and aggregate.COMPARISONS == TEN
    assert (aggregate.CANDIDATE, aggregate.NOT_A_CANDIDATE, aggregate.NOT_EVALUABLE) == (
        "candidate", "not a candidate", "not evaluable")

    baseline = _compare_ledger(BASE_TRADES)
    good = _compare_ledger(GOOD_TRADES, ladder=NEAREST_FIRST)

    # -- All five conditions met: a candidate, with every number and threshold in the tree --
    doc = _compare(good, baseline)
    assert doc["outcome"] == CANDIDATE, doc["reason"]
    assert (doc["rule"], doc["unit"], doc["comparison"]) == ("level-study-reruns-compare-v1", "ratchet_r", 5)
    assert doc["spec"] == "docs/superpowers/specs/2026-12-12-feat-strat-001-level-study-reruns.md"
    assert list(doc["variant"]) == ["trades", "sha256", "facts"] == list(doc["baseline"])
    # 280 ticker-days of two sides each; 110 + 110 + 35 and 100 + 100 + 30 traded rows.
    assert doc["variant"]["facts"] == {
        "rows": 560, "traded_rows": 255, "trigger_rule": [BRIEF_TRIGGER], "level_set": ["map"], "entry_rule": [V1],
        "filter_rule": [DAY_TYPE], "stop_rule": [STRUCTURAL], "ladder_rule": [NEAREST_FIRST],
        "reentry_rule": [NO_REENTRY], "touch_source": [CLEAN], "attempt_2_rows": 0}
    assert doc["baseline"]["facts"] == dict(doc["variant"]["facts"], traded_rows=230, ladder_rule=[BRIEF])
    assert doc["comparable"] == {"outcome": MET, "problems": []}
    assert doc["minimum_sample"] == {"counted": "traded rows", "outcome": MET, "checks": [
        {"check": "variant traded rows", "period": period, "value": value, "comparison": ">=",
         "threshold": MINIMUM[period], "passed": True}
        for period, value in ((CHOOSE, 110), (SCORE, 110), (LAST, 35))]}
    assert list(doc["minimum_sample"]) == ["counted", "checks", "outcome"]
    assert list(doc["periods"]) == [CHOOSE, SCORE, LAST]
    for period in (CHOOSE, SCORE):
        assert list(doc["periods"][period]) == ["variant", "baseline"]
        assert list(doc["periods"][period]["variant"]) == PERIOD_KEYS == list(doc["periods"][period]["baseline"])
        # 110 trades at +0.5 R and 1.0 ATR of risk over 120 measured days.
        assert doc["periods"][period]["variant"] == {
            "traded_rows": 110, "sum_r": 55.0, "measured_ticker_days": 120, "r_per_day": pytest.approx(55.0 / 120),
            "r_per_trade": 0.5, "sum_r_atr": 55.0, "r_atr_per_day": pytest.approx(55.0 / 120), "attempt_2_rows": 0}
        # 100 trades at +0.25 R and 0.5 ATR of risk over the same days: 25 R and 12.5 ATR.
        assert doc["periods"][period]["baseline"] == {
            "traded_rows": 100, "sum_r": 25.0, "measured_ticker_days": 120, "r_per_day": pytest.approx(25.0 / 120),
            "r_per_trade": 0.25, "sum_r_atr": 12.5, "r_atr_per_day": pytest.approx(12.5 / 120), "attempt_2_rows": 0}
    # 2026: 35 trades (17.5 R, 17.5 ATR) and 30 trades (7.5 R, 3.75 ATR) over 40 measured days.
    assert doc["periods"][LAST]["variant"] == {
        "traded_rows": 35, "sum_r": 17.5, "measured_ticker_days": 40, "r_per_day": 0.4375, "r_per_trade": 0.5,
        "sum_r_atr": 17.5, "r_atr_per_day": 0.4375, "attempt_2_rows": 0}
    assert doc["periods"][LAST]["baseline"] == {
        "traded_rows": 30, "sum_r": 7.5, "measured_ticker_days": 40, "r_per_day": 0.1875, "r_per_trade": 0.25,
        "sum_r_atr": 3.75, "r_atr_per_day": 0.09375, "attempt_2_rows": 0}
    assert _outcomes(doc) == [MET] * 5 and [c["condition"] for c in doc["conditions"]] == [1, 2, 3, 4, 5]
    first, second, third, pooled, in_atr = doc["conditions"]
    assert first == {"condition": 1, "period": CHOOSE, "outcome": MET, "checks": [
        {"check": "R per day above the baseline's", "period": CHOOSE, "value": pytest.approx(55.0 / 120),
         "comparison": ">", "threshold": pytest.approx(25.0 / 120), "passed": True},
        {"check": "R per trade at or above the baseline's", "period": CHOOSE, "value": 0.5, "comparison": ">=",
         "threshold": 0.25, "passed": True}]}
    assert list(first) == ["condition", "period", "checks", "outcome"] == list(second) == list(third)
    assert (second["period"], third["period"]) == (SCORE, LAST)
    assert [(c["value"], c["threshold"]) for c in third["checks"]] == [(0.4375, 0.1875), (0.5, 0.25)]
    # Condition 4, over the 160 dates of 2024 and 2026. Variant minus baseline is +0.25 on the
    # 130 dates both trade (0.5 - 0.25), +0.5 on the 15 only the variant trades and 0 on the
    # 15 neither does: the mean is 40 / 160 = 0.25; the squared deviations sum to
    # 15 * 0.25**2 + 15 * 0.25**2 = 1.875; sd = sqrt(1.875 / 159) = 0.1085931;
    # se = sd / sqrt(160) = 0.008585035; 2.58 * se = 0.02214939.
    assert list(pooled) == ["condition", "from", "dates", "mean", "sd", "se", "z", "checks", "outcome"]
    assert (pooled["from"], pooled["dates"], pooled["mean"], pooled["z"]) == ("2023-01-01", 160, 0.25, 2.58)
    assert pooled["sd"] == pytest.approx(0.1085931, rel=1e-6) and pooled["se"] == pytest.approx(0.008585035, rel=1e-6)
    assert pooled["checks"] == [
        {"check": "mean difference at least 2.58 standard errors above zero", "value": 0.25, "comparison": ">=",
         "threshold": pytest.approx(0.02214939, rel=1e-6), "passed": True},
        {"check": "mean difference above zero", "value": 0.25, "comparison": ">", "threshold": 0.0, "passed": True}]
    assert list(in_atr) == ["condition", "checks", "outcome"]
    assert in_atr["checks"] == [
        {"check": "R per day in ATR above the baseline's", "period": period, "value": pytest.approx(value),
         "comparison": ">", "threshold": pytest.approx(threshold), "passed": True}
        for period, value, threshold in ((CHOOSE, 55.0 / 120, 12.5 / 120), (SCORE, 55.0 / 120, 12.5 / 120),
                                         (LAST, 0.4375, 0.09375))]

    # -- Each of the ten rows is recognised by its rule names, and nothing else is --
    for number, (trigger, ladder, reentry, stop) in TEN.items():
        doc = _compare(_compare_ledger(GOOD_TRADES, trigger_rule=trigger, ladder=ladder, reentry_rule=reentry, stop=stop),
                       _compare_ledger(BASE_TRADES, stop=stop))
        assert doc["comparison"] == number and doc["comparable"] == {"outcome": MET, "problems": []}, number
        # 9 and 10 count second attempts, and this ledger holds none.
        assert doc["outcome"] == (CANDIDATE if number <= 8 else NOT_EVALUABLE), number
        assert doc["minimum_sample"]["counted"] == ("traded rows" if number <= 8 else "attempt 2 traded rows")

    # -- Conditions 1, 2 and 3, each failing alone, and each at each outcome --
    traded = {CHOOSE: (110, 100), SCORE: (110, 100), LAST: (35, 30)}   # the variant's trades, the baseline's
    for number, period in enumerate((CHOOSE, SCORE, LAST), start=1):
        ahead, behind = traded[period]

        def run(taken, period=period):
            return _compare(_compare_ledger(_swap(GOOD_TRADES, period, taken), ladder=NEAREST_FIRST), baseline)

        # R per day equal to the baseline's (the baseline's own trades): above means strictly.
        level = run(_flat(behind, 0.25, 1.0))
        assert level["outcome"] == NOT_A_CANDIDATE and _outcomes(level) == _only(number), (period, level["reason"])
        assert _conditions_named(level) == [number]
        per_day, per_trade = level["conditions"][number - 1]["checks"]
        assert per_day["value"] == per_day["threshold"] == pytest.approx(behind * 0.25 / COMPARE_DAYS[period])
        assert per_day["passed"] is False and per_trade["passed"] is True
        # R per day above (15/64 R on more trades: 25.78125 against 25, 8.203125 against 7.5)
        # with R per trade below (0.234375 against 0.25).
        thin = run(_flat(ahead, 0.234375, 1.0))
        assert thin["outcome"] == NOT_A_CANDIDATE and _outcomes(thin) == _only(number), (period, thin["reason"])
        assert _conditions_named(thin) == [number]
        per_day, per_trade = thin["conditions"][number - 1]["checks"]
        assert per_day["passed"] is True and per_day["value"] == pytest.approx(ahead * 0.234375 / COMPARE_DAYS[period])
        assert (per_trade["value"], per_trade["threshold"], per_trade["passed"]) == (0.234375, 0.25, False)
        # R per trade exactly the baseline's with R per day above: at or above holds.
        equal = run(_flat(ahead, 0.25, 1.0))
        assert equal["outcome"] == CANDIDATE and _outcomes(equal) == [MET] * 5, (period, equal["reason"])
        per_day, per_trade = equal["conditions"][number - 1]["checks"]
        assert (per_trade["value"], per_trade["threshold"], per_trade["passed"]) == (0.25, 0.25, True)
        # No measured day in the period, in either ledger: the figures are unavailable, never 0.
        days = {**COMPARE_DAYS, period: 0}
        empty = _compare(_compare_ledger(_swap(GOOD_TRADES, period, []), days=days, ladder=NEAREST_FIRST),
                         _compare_ledger(_swap(BASE_TRADES, period, []), days=days))
        assert empty["outcome"] == NOT_EVALUABLE and empty["comparable"]["outcome"] == MET
        assert empty["conditions"][number - 1]["outcome"] == NOT_EVALUABLE
        assert empty["conditions"][4]["outcome"] == NOT_EVALUABLE
        assert [(c["value"], c["threshold"], c["passed"]) for c in empty["conditions"][number - 1]["checks"]] == [
            (None, None, None), (None, None, None)]
        for name in ("variant", "baseline"):
            assert empty["periods"][period][name] == {
                "traded_rows": 0, "sum_r": 0.0, "measured_ticker_days": 0, "r_per_day": None, "r_per_trade": None,
                "sum_r_atr": 0.0, "r_atr_per_day": None, "attempt_2_rows": 0}
            assert f"no measured ticker-day in {period} in the {name} ledger" in empty["reason"]
        assert _conditions_named(empty) == []

    # A baseline with no trade in 2026 has no R per trade there: condition 3 cannot be read,
    # though every minimum is reached and the ledgers are comparable.
    quiet = _compare(good, _compare_ledger(_swap(BASE_TRADES, LAST, [])))
    assert quiet["outcome"] == NOT_EVALUABLE and _outcomes(quiet) == [MET, MET, NOT_EVALUABLE, MET, MET]
    assert quiet["minimum_sample"]["outcome"] == MET and quiet["comparable"]["outcome"] == MET
    assert quiet["periods"][LAST]["baseline"]["r_per_trade"] is None
    assert quiet["periods"][LAST]["baseline"]["r_per_day"] == 0.0   # 40 measured days, no trade: a real zero
    assert "no traded row in 2026 in the baseline ledger" in quiet["reason"]

    # -- Ahead in 2023-2025 and behind in 2026: not a candidate, whatever the size of the one --
    # 2026: 35 trades at +0.125 R are 4.375 R against 7.5 R; 4.375 ATR against 3.75 ATR.
    behind = _compare(_compare_ledger(_swap(GOOD_TRADES, LAST, _flat(35, 0.125, 1.0)), ladder=NEAREST_FIRST), baseline)
    assert behind["outcome"] == NOT_A_CANDIDATE and _outcomes(behind) == _only(3), behind["reason"]
    assert _conditions_named(behind) == [3] and "2026" in behind["reason"]
    per_day, per_trade = behind["conditions"][2]["checks"]
    assert (per_day["value"], per_day["threshold"], per_day["passed"]) == (0.109375, 0.1875, False)   # 4.375/40, 7.5/40
    assert (per_trade["value"], per_trade["threshold"], per_trade["passed"]) == (0.125, 0.25, False)
    # Pooled: +30 R over 2024 (100 * 0.25 + 10 * 0.5) and -3.125 R over 2026 (30 * -0.125 + 5 * 0.125).
    assert behind["conditions"][3]["mean"] == 26.875 / 160 == 0.16796875

    # -- Ahead in every period, with a pooled paired difference under 2.58 standard errors --
    # The variant alternates +4.75 R and -4.0 R: 100 trades in 2024 (37.5 R) and 30 in 2026
    # (11.25 R), +0.375 R a trade. Against the baseline's +0.25 on the same dates the paired
    # difference is +4.5 on 65 dates, -4.25 on 65 and 0 on the 30 neither trades:
    # mean = 65 * 0.25 / 160 = 0.1015625; sum of squares 65 * 20.25 + 65 * 18.0625 = 2490.3125,
    # less 160 * 0.1015625**2 = 1.650390625, is 2488.662109375; sd = sqrt(2488.662109375 / 159)
    # = 3.956256; se = sd / sqrt(160) = 0.3127695; 2.58 * se = 0.8069453.
    swing = [(4.75, 1.0), (-4.0, 1.0)]
    noisy = _compare(_compare_ledger({CHOOSE: GOOD_TRADES[CHOOSE], SCORE: swing * 50, LAST: swing * 15},
                                     ladder=NEAREST_FIRST), baseline)
    assert noisy["outcome"] == NOT_A_CANDIDATE and _outcomes(noisy) == _only(4), noisy["reason"]
    assert _conditions_named(noisy) == [4]
    assert noisy["periods"][SCORE]["variant"] == {
        "traded_rows": 100, "sum_r": 37.5, "measured_ticker_days": 120, "r_per_day": 0.3125, "r_per_trade": 0.375,
        "sum_r_atr": 37.5, "r_atr_per_day": 0.3125, "attempt_2_rows": 0}
    assert noisy["periods"][LAST]["variant"]["sum_r"] == 11.25
    pooled = noisy["conditions"][3]
    assert (pooled["dates"], pooled["mean"]) == (160, 0.1015625)
    assert pooled["sd"] == pytest.approx(3.956256, rel=1e-6) and pooled["se"] == pytest.approx(0.3127695, rel=1e-6)
    at_least, above_zero = pooled["checks"]
    assert at_least["value"] == 0.1015625 and at_least["threshold"] == pytest.approx(0.8069453, rel=1e-6)
    assert at_least["passed"] is False and above_zero["passed"] is True

    # -- Condition 4 at its edges, on ledgers of one or two dates (each below every minimum) --
    def few_dates(rs: list[float]) -> dict:
        days = {CHOOSE: 0, SCORE: len(rs), LAST: 0}
        return _compare(_compare_ledger({SCORE: [(r, 1.0) for r in rs]}, days=days, ladder=NEAREST_FIRST),
                        _compare_ledger({}, days=days))
    # x = [3.58, 1.58]: mean 2.58; deviations +1 and -1, so sd = sqrt(2) and se = sd / sqrt(2) = 1.
    # The mean is exactly 2.58 standard errors: at least holds.
    edge = few_dates([3.58, 1.58])
    pooled = edge["conditions"][3]
    assert (pooled["dates"], pooled["mean"], pooled["se"], pooled["outcome"]) == (2, 2.58, 1.0, MET)
    assert pooled["sd"] == pytest.approx(1.4142136, rel=1e-6)
    assert pooled["checks"][0]["value"] == pooled["checks"][0]["threshold"] == 2.58
    assert edge["outcome"] == NOT_EVALUABLE and edge["minimum_sample"]["outcome"] == NOT_EVALUABLE
    # x = [3.59, 1.57]: the same mean, deviations of 1.01, se 1.01, and 2.58 * 1.01 = 2.6058.
    under = few_dates([3.59, 1.57])["conditions"][3]
    assert under["outcome"] == NOT_MET and under["mean"] == pytest.approx(2.58)
    assert under["se"] == pytest.approx(1.01) and under["checks"][0]["threshold"] == pytest.approx(2.6058)
    # One date has a mean and no standard error: not evaluable.
    single = few_dates([3.58])
    pooled = single["conditions"][3]
    assert (pooled["dates"], pooled["mean"], pooled["sd"], pooled["se"], pooled["outcome"]) == (
        1, 3.58, None, None, NOT_EVALUABLE)
    assert pooled["checks"][0]["threshold"] is None and pooled["checks"][0]["passed"] is None
    assert "standard error" in single["reason"]

    # A variant whose rows are the baseline's: every paired difference is zero, the mean and
    # the standard error are zero, and zero is not above zero. Not a candidate on any condition.
    same = _compare(_compare_ledger(BASE_TRADES, ladder=NEAREST_FIRST), baseline)
    assert same["outcome"] == NOT_A_CANDIDATE and _outcomes(same) == [NOT_MET] * 5
    assert _conditions_named(same) == [1, 2, 3, 4, 5]
    pooled = same["conditions"][3]
    assert (pooled["dates"], pooled["mean"], pooled["sd"], pooled["se"]) == (160, 0.0, 0.0, 0.0)
    assert [c["passed"] for c in pooled["checks"]] == [True, False]

    # -- A date traded in one ledger only is paired with a zero; tickers are summed by date --
    day = _days(2024, 4)

    def took(symbol, date, r, ladder=BRIEF):
        return _compare_rows(_trade(symbol, date, r, ladder=ladder), risk=1.0)

    def sat(symbol, date, ladder=BRIEF):
        return _compare_rows(_idle(symbol, date, ladder=ladder))

    variant = (took("SPY", day[0], 1.0, NEAREST_FIRST) + took("QQQ", day[0], 0.5, NEAREST_FIRST)
               + sat("SPY", day[1], NEAREST_FIRST) + took("SPY", day[2], 0.75, NEAREST_FIRST)
               + sat("SPY", day[3], NEAREST_FIRST) + took("SPY", "2022-12-30", 8.0, NEAREST_FIRST))
    other = (took("SPY", day[0], 0.25) + sat("QQQ", day[0]) + took("SPY", day[1], 0.5) + sat("SPY", day[2])
             + sat("SPY", day[3]) + sat("SPY", "2022-12-30"))
    paired = _compare(variant, other)
    # The 2022 date is before 2023-01-01. x = [1.0 + 0.5 - 0.25, 0 - 0.5, 0.75 - 0, 0 - 0]
    # = [1.25, -0.5, 0.75, 0]: mean 1.5 / 4 = 0.375; squared deviations 0.875**2 + 0.875**2 +
    # 0.375**2 + 0.375**2 = 1.8125; sd = sqrt(1.8125 / 3) = 0.7772816; se = sd / 2 = 0.3886408;
    # 2.58 * se = 1.002693.
    pooled = paired["conditions"][3]
    assert (pooled["dates"], pooled["mean"], pooled["outcome"]) == (4, 0.375, NOT_MET)
    assert pooled["sd"] == pytest.approx(0.7772816, rel=1e-6) and pooled["se"] == pytest.approx(0.3886408, rel=1e-6)
    assert pooled["checks"][0]["threshold"] == pytest.approx(1.002693, rel=1e-6)
    assert paired["periods"][CHOOSE]["variant"]["sum_r"] == 8.0 and paired["comparable"]["outcome"] == MET

    # -- Condition 5 alone: ahead in R and behind in ATR in one period --
    # 2023-2025: 110 trades at +0.5 R on 0.125 ATR of risk are 6.875 ATR against the baseline's 12.5.
    tight = _compare(_compare_ledger(_swap(GOOD_TRADES, SCORE, _flat(110, 0.5, 0.125)), ladder=NEAREST_FIRST), baseline)
    assert tight["outcome"] == NOT_A_CANDIDATE and _outcomes(tight) == _only(5), tight["reason"]
    assert _conditions_named(tight) == [5] and SCORE in tight["reason"]
    assert tight["periods"][SCORE]["variant"]["sum_r_atr"] == 6.875
    assert tight["periods"][SCORE]["variant"]["sum_r"] == 55.0
    assert [(c["period"], c["passed"]) for c in tight["conditions"][4]["checks"]] == [
        (CHOOSE, True), (SCORE, False), (LAST, True)]
    in_atr = tight["conditions"][4]["checks"][1]
    assert in_atr["value"] == pytest.approx(6.875 / 120) and in_atr["threshold"] == pytest.approx(12.5 / 120)

    # -- A period below its minimum sample with every condition met: not evaluable, never a candidate --
    for period, short in ((CHOOSE, 99), (SCORE, 99), (LAST, 29)):
        doc = _compare(_compare_ledger(_swap(GOOD_TRADES, period, _flat(short, 0.5, 1.0)), ladder=NEAREST_FIRST), baseline)
        assert doc["outcome"] == NOT_EVALUABLE and _outcomes(doc) == [MET] * 5, (period, doc["reason"])
        assert doc["comparable"]["outcome"] == MET and doc["minimum_sample"]["outcome"] == NOT_EVALUABLE
        assert [(c["period"], c["value"], c["threshold"], c["passed"]) for c in doc["minimum_sample"]["checks"]
                if not c["passed"]] == [(period, short, MINIMUM[period], False)]
        assert f"{period}: {short} traded rows" in doc["reason"] and _conditions_named(doc) == []
    # Below a minimum and failing a condition: still not evaluable, and no condition is reported as failed.
    both = _compare(_compare_ledger({CHOOSE: _flat(99, 0.5, 1.0), SCORE: GOOD_TRADES[SCORE], LAST: _flat(35, 0.125, 1.0)},
                                    ladder=NEAREST_FIRST), baseline)
    assert both["outcome"] == NOT_EVALUABLE and _outcomes(both) == _only(3)
    assert _conditions_named(both) == [] and "99 traded rows" in both["reason"]

    # -- Comparisons 9 and 10 count attempt 2 rows --
    firsts = {CHOOSE: 110, SCORE: 110, LAST: 35}
    for number, stop in ((9, STRUCTURAL), (10, FIVE_MINUTE)):
        stopped = _compare_ledger({period: _flat(n, -1.0, 0.5) for period, n in firsts.items()}, stop=stop)
        again = _compare(_reentry_ledger(firsts, {CHOOSE: 100, SCORE: 100, LAST: 30}, stop=stop), stopped)
        assert again["outcome"] == CANDIDATE and again["comparison"] == number, again["reason"]
        assert again["minimum_sample"]["counted"] == "attempt 2 traded rows"
        assert [(c["check"], c["value"], c["threshold"]) for c in again["minimum_sample"]["checks"]] == [
            ("variant attempt 2 traded rows", 100, 100), ("variant attempt 2 traded rows", 100, 100),
            ("variant attempt 2 traded rows", 30, 30)]
        assert again["variant"]["facts"]["attempt_2_rows"] == 230 and again["variant"]["facts"]["traded_rows"] == 485
        # 110 first attempts at -1 R and 100 second attempts at +1.5 R, all on 0.5 ATR of risk:
        # 40 R over 210 rows, and (-110 + 150) * 0.5 = 20 ATR.
        assert again["periods"][SCORE]["variant"] == {
            "traded_rows": 210, "sum_r": 40.0, "measured_ticker_days": 120, "r_per_day": pytest.approx(40.0 / 120),
            "r_per_trade": pytest.approx(40.0 / 210), "sum_r_atr": 20.0, "r_atr_per_day": pytest.approx(20.0 / 120),
            "attempt_2_rows": 100}
        assert again["periods"][SCORE]["baseline"]["sum_r"] == -110.0
        # A date's two attempts are summed: the first attempts cancel against the baseline's and
        # the paired difference is +1.5 on 130 of the 160 dates: 195 / 160.
        assert again["conditions"][3]["mean"] == 1.21875
        # 150 traded rows in 2023-2025 of which 40 are second attempts: below the minimum of 100.
        few = _compare(_reentry_ledger(firsts, {CHOOSE: 100, SCORE: 40, LAST: 30}, stop=stop), stopped)
        assert few["outcome"] == NOT_EVALUABLE and _outcomes(few) == [MET] * 5, few["reason"]
        assert few["periods"][SCORE]["variant"]["traded_rows"] == 150
        assert few["periods"][SCORE]["variant"]["attempt_2_rows"] == 40
        assert [(c["period"], c["value"], c["threshold"]) for c in few["minimum_sample"]["checks"] if not c["passed"]] == [
            (SCORE, 40, 100)]
        assert f"{SCORE}: 40 attempt 2 traded rows" in few["reason"]

    # -- Ledgers that cannot be compared: not evaluable, with the reason naming the difference --
    def not_comparable(variant, against, word, number=5):
        doc = _compare(variant, against)
        assert doc["outcome"] == NOT_EVALUABLE and doc["comparable"]["outcome"] == NOT_EVALUABLE, word
        assert doc["comparable"]["problems"] and all(p in doc["reason"] for p in doc["comparable"]["problems"])
        assert word in doc["reason"] and _outcomes(doc) == [NOT_EVALUABLE] * 5, (word, doc["reason"])
        assert doc["comparison"] == number and _conditions_named(doc) == [], word
        return doc

    raw = not_comparable(_compare_ledger(GOOD_TRADES, ladder=NEAREST_FIRST, touch=RAW), baseline, "touch_source")
    # Each ledger's own numbers are still in the tree, and so is what each check read.
    assert raw["periods"][CHOOSE]["variant"]["sum_r"] == 55.0 and raw["conditions"][3]["mean"] == 0.25
    assert raw["conditions"][0]["checks"][0]["passed"] is True
    not_comparable(_compare_ledger(GOOD_TRADES, ladder=NEAREST_FIRST, touch=RAW), _compare_ledger(BASE_TRADES, touch=RAW),
                   "touch_source")
    not_comparable(good, _compare_ledger(BASE_TRADES, stop=FIVE_MINUTE), "stop_rule")
    not_comparable(_compare_ledger(GOOD_TRADES, ladder=NEAREST_FIRST, entry=ANY_OPEN), baseline, "entry_rule")
    not_comparable(_compare_ledger(GOOD_TRADES, ladder=NEAREST_FIRST, filter_rule="no-filter"), baseline, "filter_rule")
    not_comparable(_compare_ledger(GOOD_TRADES, ladder=NEAREST_FIRST, level_set="map-and-extra"), baseline, "level_set")
    # Measured sessions: the same count (280) and one ticker-day that differs.
    moved = [dict(row, day="2026-03-15") if row["day"] == "2026-02-09" else row for row in good]
    apart = not_comparable(moved, baseline, "measured sessions")
    assert "280" in apart["reason"] and "SPY 2026-03-15" in apart["reason"] and "SPY 2026-02-09" in apart["reason"]
    pooled = apart["conditions"][3]
    assert (pooled["dates"], pooled["mean"], pooled["sd"], pooled["se"]) == (None, None, None, None)
    assert [(c["value"], c["passed"]) for c in pooled["checks"]] == [(None, None), (None, None)]
    assert apart["periods"][LAST]["variant"]["measured_ticker_days"] == 40
    # A baseline that is not the baseline.
    not_comparable(good, _compare_ledger(BASE_TRADES, ladder=GUIDES), "ladder_rule")
    not_comparable(good, _compare_ledger(BASE_TRADES, reentry_rule=AFTER_STOP), "reentry_rule")
    not_comparable(good, _compare_ledger(BASE_TRADES, trigger_rule=NEAREST_ANY), "trigger_rule")
    not_comparable(good, [dict(baseline[0], attempt=2)] + baseline[1:], "attempt")
    # A variant that is none of the ten.
    not_comparable(_compare_ledger(GOOD_TRADES, reentry_rule="after-losing-ratchet-v1"), baseline,
                   "none of the ten", number=None)
    not_comparable(_compare_ledger(GOOD_TRADES, trigger_rule=NEAREST_ANY, ladder=FULL, stop=FIVE_MINUTE),
                   _compare_ledger(BASE_TRADES, stop=FIVE_MINUTE), "none of the ten", number=None)
    not_comparable(_compare_ledger(GOOD_TRADES, ladder=NEAREST_FIRST)[:280] + _compare_ledger(GOOD_TRADES, ladder=FULL)[280:],
                   baseline, "none of the ten", number=None)
    # The baseline's own configuration, ahead on every number, and the baseline against itself.
    not_comparable(_compare_ledger(GOOD_TRADES), baseline, "none of the ten", number=None)
    itself = not_comparable(baseline, baseline, "none of the ten", number=None)
    assert itself["outcome"] != CANDIDATE and itself["conditions"][3]["mean"] == 0.0
    # A second attempt in a ledger that says it takes none.
    not_comparable([dict(good[0], attempt=2)] + good[1:], baseline, "attempt")

    # -- A file that is not a ledger of the rerun trades command is refused by name --
    for column in ("ratchet_r", "risk_atr", "n_bars", "trigger_rule", "level_set", "ladder_rule", "reentry_rule",
                   "attempt"):
        with pytest.raises(ValueError, match=f"variant ledger.*{column}"):
            aggregate.compare(pd.DataFrame(good).drop(columns=[column]), pd.DataFrame(baseline))
        with pytest.raises(ValueError, match=f"baseline ledger.*{column}"):
            aggregate.compare(pd.DataFrame(good), pd.DataFrame(baseline).drop(columns=[column]))
    for column in ("ratchet_r", "risk_atr"):
        assert baseline[0]["traded"]
        with pytest.raises(ValueError, match=f"baseline ledger.*traded row.*{column}"):
            aggregate.compare(pd.DataFrame(good), pd.DataFrame([{**baseline[0], column: np.nan}] + baseline[1:]))
        with pytest.raises(ValueError, match=f"variant ledger.*traded row.*{column}"):
            aggregate.compare(pd.DataFrame([{**good[0], column: np.nan}] + good[1:]), pd.DataFrame(baseline))

    # A day that is not an ISO date cannot be placed in a period or after 2023-01-01.
    with pytest.raises(ValueError, match="variant ledger.*day.*3/1/2024"):
        aggregate.compare(pd.DataFrame([dict(good[0], day="3/1/2024")] + good[1:]), pd.DataFrame(baseline))

    # -- The command: --compare BASELINE_TRADES writes comparison.json --
    base_csv = _write(tmp_path / "base" / "trades.csv", baseline)
    good_csv = _write(tmp_path / "c05" / "trades.csv", good)
    arguments = ["--trades", str(good_csv), "--periods", "2017-2022,2023-2025,2026"]
    out = tmp_path / "tables"
    assert aggregate.main(arguments + ["--out", str(out), "--compare", str(base_csv)]) == 0
    written = _strict_json(out / "comparison.json")
    assert list(written) == COMPARISON_KEYS and written["outcome"] == CANDIDATE and written["comparison"] == 5
    assert written["outcome"] == _verdict_from_the_file(written)
    assert written["variant"]["trades"] == str(good_csv) and written["baseline"]["trades"] == str(base_csv)
    assert written["variant"]["sha256"] == hashlib.sha256(good_csv.read_bytes()).hexdigest()
    assert written["baseline"]["sha256"] == hashlib.sha256(base_csv.read_bytes()).hexdigest()
    assert written["baseline"]["facts"]["ladder_rule"] == [BRIEF] and written["variant"]["facts"]["reentry_rule"] == [NO_REENTRY]
    assert written["periods"][LAST]["baseline"] == {
        "traded_rows": 30, "sum_r": 7.5, "measured_ticker_days": 40, "r_per_day": 0.1875, "r_per_trade": 0.25,
        "sum_r_atr": 3.75, "r_atr_per_day": 0.09375, "attempt_2_rows": 0}
    assert (written["conditions"][3]["dates"], written["conditions"][3]["mean"]) == (160, 0.25)
    assert written["conditions"][3]["checks"][0]["threshold"] == pytest.approx(0.02214939, rel=1e-6)
    # The same bytes on a second run.
    assert aggregate.main(arguments + ["--out", str(tmp_path / "again"), "--compare", str(base_csv)]) == 0
    assert (tmp_path / "again" / "comparison.json").read_bytes() == (out / "comparison.json").read_bytes()
    # R per day in comparison.json is the figure r_per_day.csv holds.
    table = pd.read_csv(out / "r_per_day.csv").set_index(["exit_rule", "period", "symbol"])
    for period in (CHOOSE, SCORE, LAST):
        assert table.loc[("ratchet", period, "ALL"), "r_per_day"] == written["periods"][period]["variant"]["r_per_day"]
    # --compare beside --decide writes both files; decisions.json and every table are the bytes
    # a run without --compare writes.
    both, only = tmp_path / "both", tmp_path / "only"
    assert aggregate.main(arguments + ["--out", str(both), "--compare", str(base_csv), "--decide", str(base_csv)]) == 0
    assert aggregate.main(arguments + ["--out", str(only), "--decide", str(base_csv)]) == 0
    assert not (only / "comparison.json").exists()
    assert sorted(p.name for p in both.iterdir()) == sorted([p.name for p in only.iterdir()] + ["comparison.json"])
    for path in only.iterdir():
        assert (both / path.name).read_bytes() == path.read_bytes(), path.name
    assert (both / "comparison.json").read_bytes() == (out / "comparison.json").read_bytes()
    # Two ledgers that differ in stop rule are written as 'not evaluable' with the reason; the
    # command does not fail.
    five_csv = _write(tmp_path / "five" / "trades.csv", _compare_ledger(BASE_TRADES, stop=FIVE_MINUTE))
    assert aggregate.main(arguments + ["--out", str(tmp_path / "apart"), "--compare", str(five_csv)]) == 0
    apart = _strict_json(tmp_path / "apart" / "comparison.json")
    assert apart["outcome"] == NOT_EVALUABLE and "stop_rule" in apart["reason"]
    # A baseline that cannot be read, or is not a ledger of this command, is refused before anything is written.
    with pytest.raises(FileNotFoundError):
        aggregate.main(arguments + ["--out", str(tmp_path / "bad"), "--compare", str(tmp_path / "nope.csv")])
    old_csv = tmp_path / "old" / "trades.csv"
    old_csv.parent.mkdir()
    pd.DataFrame(baseline).drop(columns=["risk_atr"]).to_csv(old_csv, index=False)
    with pytest.raises(ValueError, match="baseline ledger.*risk_atr"):
        aggregate.main(arguments + ["--out", str(tmp_path / "bad"), "--compare", str(old_csv)])
    assert not (tmp_path / "bad").exists()


# --- --decide on a ledger of the rerun options ---

def _rerun_columns(rows: list[dict], *, attempt: int = 1, reentry: str = NO_REENTRY,
                   trigger: str = BRIEF_TRIGGER) -> list[dict]:
    """The rows as the rerun trades command writes them: the three columns --decide reads to
    tell a single-attempt ledger under the brief's trigger from any other."""
    return [dict(row, attempt=attempt, reentry_rule=reentry, trigger_rule=trigger) for row in rows]


def test_decide_does_not_evaluate_a_ledger_of_second_attempts_or_another_trigger():
    """The three frozen rules of the variants spec are read on single-attempt ledgers under the
    brief's trigger. A ledger written with --reentry, or one holding an attempt 2 row, or one
    under another trigger is 'not evaluable' by name: its second attempts never join a cohort or
    a pooled R per day. A default ledger of the rerun command, and a ledger from before the
    columns existed, are evaluated as before."""
    cohort = {CHOOSE: (40, -0.1), SCORE: (100, 0.9), LAST: (5, 0.9)}
    firsts = _base(FLAT, entry=ANY_OPEN)
    for period, (n, r) in cohort.items():
        firsts += _opened(period, n, r, entry=ANY_OPEN)
    baseline = _base(FLAT)
    # First attempts alone: not a candidate (the choosing period's cohort mean is below zero),
    # with or without the rerun columns at their defaults.
    old = _decide(firsts, baseline)
    assert old["rules"]["opened_through"]["outcome"] == NOT_MET
    default = _decide(_rerun_columns(firsts), _rerun_columns(baseline))
    assert default["rules"] == old["rules"]
    assert _decide(_rerun_columns(firsts), baseline)["rules"] == old["rules"]   # an older baseline file
    # Sixty profitable second attempts in the choosing period would lift the cohort's mean above
    # zero (40 at -0.1 and 60 at +1.0). They are not read: the rule is not evaluable.
    seconds = [dict(row, attempt=2 if row["traded"] else 1)   # the traded side is the second attempt
               for row in _rerun_columns(_opened(CHOOSE, 60, 1.0, start=300, entry=ANY_OPEN), reentry=AFTER_STOP)]
    with_seconds = _rerun_columns(firsts, reentry=AFTER_STOP) + seconds
    doc = _decide(with_seconds, _rerun_columns(baseline))
    for name in ("opened_through", "blank_cards"):
        rule = doc["rules"][name]
        assert rule["outcome"] == NOT_EVALUABLE, (name, rule["reason"])
        assert "reentry_rule" in rule["reason"] and AFTER_STOP in rule["reason"]
        assert "60 row(s) whose attempt is not 1" in rule["reason"]
    assert doc["rules"]["card_rates"]["outcome"] == old["rules"]["card_rates"]["outcome"]   # the baseline is clean
    # A --reentry run that wrote no second attempt is still not the frozen experiment's ledger.
    named_only = _decide(_rerun_columns(firsts, reentry=AFTER_STOP), _rerun_columns(baseline))
    assert named_only["rules"]["opened_through"]["outcome"] == NOT_EVALUABLE
    assert "attempt is not 1" not in named_only["rules"]["opened_through"]["reason"]
    # A baseline with second attempts: no rule is evaluated, the card rates included.
    doc = _decide(_rerun_columns(firsts), _rerun_columns(baseline, reentry=AFTER_STOP))
    for name in ("card_rates", "opened_through", "blank_cards"):
        rule = doc["rules"][name]
        assert rule["outcome"] == NOT_EVALUABLE and "the baseline ledger's reentry_rule" in rule["reason"], name
    # Another trigger rule is named the same way.
    doc = _decide(_rerun_columns(firsts, trigger=NEAREST_ANY), _rerun_columns(baseline))
    rule = doc["rules"]["opened_through"]
    assert rule["outcome"] == NOT_EVALUABLE and "trigger_rule" in rule["reason"] and NEAREST_ANY in rule["reason"]
