"""Tests for the level study aggregate command's cohorts, R per day and frozen
decision rules (FEAT-STRAT-001): scripts/analysis/level_study/aggregate.py.

Spec: the level study variants spec (Design 4). The record's tables that the
command already wrote are tested in tests/scripts/test_level_study_trades.py
(section 7b). Every ledger here is written by hand, in the trades command's
columns: one row per side per ticker-day.
"""
from __future__ import annotations

import json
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
