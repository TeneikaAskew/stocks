"""Unit tests for lib.playbook_rules (FEAT-STRAT-001 level study rules).

Spec: docs/superpowers/specs/2026-11-30-feat-strat-001-level-study-rules.md.
Pure rules over one side's regular-session bars; no I/O beyond the committed
fixtures under tests/fixtures/level_study/. The two record trades (SPY
2026-10-05 CALL and IWM 2026-10-16 PUT) carry their bars and map values in
this file; their expected R values are the record's (the rows of
tests/fixtures/level_study/trades-2017-2026.csv for those keys).
"""
from __future__ import annotations

import ast
import dataclasses
import json
import math
import os
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from lib import playbook_rules as rules

REPO = Path(__file__).resolve().parents[2]
FIXTURES = REPO / "tests" / "fixtures" / "level_study"

# 09:30 ET on a November (EST) session: 14:30 UTC.
T0 = datetime(2026, 11, 17, 14, 30, tzinfo=timezone.utc)


def _frame(ohlc: list[tuple[float, float, float, float]], start: datetime = T0) -> pd.DataFrame:
    """One bar per minute from *start*; touch columns are the stored high and low."""
    o, h, lo, c = (np.array(col, dtype=float) for col in zip(*ohlc))
    ts = [start + timedelta(minutes=i) for i in range(len(ohlc))]
    return pd.DataFrame({
        "ts": pd.to_datetime(ts, utc=True), "open": o, "high": h, "low": lo, "close": c,
        "touch_high": h, "touch_low": lo,
    })


def _flat(n: int, price: float, start: datetime = T0) -> list[tuple[float, float, float, float]]:
    return [(price, price, price, price)] * n


def _side(frame: pd.DataFrame) -> rules.SideBars:
    return rules.SideBars.from_frame(frame)


@pytest.fixture(scope="module")
def iwm_1117() -> tuple[pd.DataFrame, dict]:
    """IWM 2026-11-17: the session's stored bars from the fixture's month file, selected as the
    command selects them (touch = stored high/low), and its map."""
    from scripts.analysis.level_study import trades

    bars = trades.read_session_bars(FIXTURES / "bars", "IWM", "2026-11-17")
    assert len(bars) == 390
    bars["touch_high"] = bars["high"]
    bars["touch_low"] = bars["low"]
    record = json.loads((FIXTURES / "maps" / "IWM.jsonl").read_text().splitlines()[0])
    assert record["day"] == "2026-11-17"
    return bars, record


# ─── 1. Entry: confirmed-close-v1 ──────────────────────────────────────────

class TestEntryConfirmedClose:
    def test_rule_version(self):
        assert rules.ENTRY_CONFIRMED_CLOSE == "confirmed-close-v1"

    def test_opened_through_when_first_bar_opens_at_or_beyond_trigger(self):
        bars = _side(_frame(_flat(12, 101.0)))
        e = rules.entry_confirmed_close(bars, "CALL", trigger=101.0)
        assert e.status == "opened_through"
        assert e.fill_bar is None and math.isnan(e.fill)
        assert e.rule == "confirmed-close-v1"
        # A PUT mirrors it: the first bar opens at or below the trigger.
        e = rules.entry_confirmed_close(bars, "PUT", trigger=101.0)
        assert e.status == "opened_through"

    def test_first_group_whose_closing_bar_closes_beyond_fills_at_next_open(self):
        # Bars 1-5 close at 100 (not beyond 100.5); bar 7 touches 101 but the
        # group 6-10 closes at 100.4 (not beyond); group 11-15 closes at 100.6.
        rows = _flat(5, 100.0) + [(100.0, 100.3, 100.0, 100.2), (100.2, 101.0, 100.2, 100.4),
                                  (100.4, 100.4, 100.1, 100.3), (100.3, 100.4, 100.2, 100.3),
                                  (100.3, 100.5, 100.3, 100.4)]
        rows += _flat(4, 100.4) + [(100.4, 100.7, 100.4, 100.6)] + [(100.9, 101.2, 100.8, 101.0)] + _flat(4, 101.0)
        e = rules.entry_confirmed_close(_side(_frame(rows)), "CALL", trigger=100.5)
        assert e.status == "entered"
        assert e.fill_bar == 15
        assert e.fill == pytest.approx(100.9)
        assert e.entry_min == 15
        # The confirming group's extreme on the losing side: the lowest touch_low of bars 11-15.
        assert e.group_extreme == pytest.approx(100.4)

    def test_close_exactly_at_trigger_does_not_confirm(self):
        rows = [(100.4, 100.5, 100.4, 100.5)] * 5 + [(100.6, 100.6, 100.6, 100.6)] * 5 + _flat(2, 100.7)
        e = rules.entry_confirmed_close(_side(_frame(rows)), "CALL", trigger=100.5)
        # bars 1-5 close at the trigger: not beyond; bars 6-10 close above: fill at bar 11's open.
        assert e.status == "entered" and e.fill_bar == 10 and e.fill == pytest.approx(100.7)

    def test_no_cross_when_no_group_closes_beyond_before_the_last_group(self):
        rows = _flat(10, 100.0)
        e = rules.entry_confirmed_close(_side(_frame(rows)), "CALL", trigger=100.5)
        assert e.status == "no_cross"
        # The last complete group confirms but has no next bar to fill at: no_cross.
        rows = _flat(5, 100.0) + _flat(5, 101.0)
        e = rules.entry_confirmed_close(_side(_frame(rows)), "CALL", trigger=100.5)
        assert e.status == "no_cross"
        # An incomplete trailing group is never a confirmation.
        rows = _flat(5, 100.0) + _flat(3, 101.0)
        e = rules.entry_confirmed_close(_side(_frame(rows)), "CALL", trigger=100.5)
        assert e.status == "no_cross"

    def test_late_cross_when_fill_would_be_after_minute_120(self):
        # Minute 120 is 11:30 ET; a fill at bar 120 is allowed, at bar 125 is late.
        rows = _flat(115, 100.0) + _flat(15, 101.0)  # bars 116-120 confirm, fill at bar 121 (index 120)
        e = rules.entry_confirmed_close(_side(_frame(rows)), "CALL", trigger=100.5)
        assert e.status == "entered" and e.fill_bar == 120 and e.entry_min == 120
        rows = _flat(125, 100.0) + _flat(10, 101.0)
        e = rules.entry_confirmed_close(_side(_frame(rows)), "CALL", trigger=100.5)
        assert e.status == "late_cross" and e.fill_bar is None

    def test_put_side_mirrors(self):
        rows = _flat(5, 100.0) + [(100.0, 100.0, 99.0, 99.4)] * 5 + [(99.3, 99.3, 99.0, 99.1)] * 5
        e = rules.entry_confirmed_close(_side(_frame(rows)), "PUT", trigger=99.5)
        assert e.status == "entered" and e.fill_bar == 10 and e.fill == pytest.approx(99.3)
        assert e.group_extreme == pytest.approx(100.0)  # highest touch_high of bars 6-10

    def test_iwm_2026_11_17_put_fills_at_1040_open(self, iwm_1117):
        bars, record = iwm_1117
        side = _side(bars)
        put = record["sides"]["PUT"]
        assert put["trigger"] == pytest.approx(270.74)
        e = rules.entry_confirmed_close(side, "PUT", trigger=put["trigger"])
        assert e.status == "entered"
        assert e.fill_bar == 70  # 10:40 ET
        assert e.entry_min == 70
        assert e.fill == pytest.approx(270.64)
        # The 10:35 to 10:39 group's closing bar closes below 270.74.
        assert float(bars["close"].iloc[69]) < 270.74
        assert float(bars["close"].iloc[64]) >= 270.74  # the group before did not confirm

    def test_iwm_2026_11_17_call_first_touch_at_0946(self, iwm_1117):
        bars, record = iwm_1117
        call = record["sides"]["CALL"]
        first = rules.first_touch_bar(_side(bars), "CALL", call["trigger"])
        assert first == 16  # 09:46 ET
        assert pd.Timestamp(bars["ts"].iloc[first]).tz_convert("America/New_York").strftime("%H:%M") == "09:46"


# ─── 1b. Entry: confirmed-close-any-open-v1 ────────────────────────────────

def _entry_fields(e: rules.Entry) -> dict:
    """An entry's fields without the rule's own name, which each rule records as its version."""
    fields = dataclasses.asdict(e)
    fields.pop("rule")
    return {k: (None if isinstance(v, float) and math.isnan(v) else v) for k, v in fields.items()}


class TestEntryConfirmedCloseAnyOpen:
    """Spec: the level study variants spec (Design 2): confirmed-close-v1 with the opening-gap
    check off."""

    def test_rule_version_and_registration(self):
        assert rules.ENTRY_CONFIRMED_CLOSE_ANY_OPEN == "confirmed-close-any-open-v1"
        assert rules.ENTRY_RULES["confirmed-close-any-open-v1"] is rules.entry_confirmed_close_any_open
        assert rules.ENTRY_RULES["confirmed-close-v1"] is rules.entry_confirmed_close
        assert set(rules.ENTRY_RULES) == {"confirmed-close-v1", "confirmed-close-any-open-v1"}

    def test_equals_v1_field_for_field_when_the_first_bar_opens_inside_the_trigger(self):
        entered = _flat(5, 100.0) + [(100.0, 100.0, 99.0, 99.4)] * 5 + [(99.3, 99.3, 99.0, 99.1)] * 5
        late = _flat(125, 100.0) + _flat(10, 101.0)
        last_group = _flat(5, 100.0) + _flat(5, 101.0)
        cases = [(entered, "PUT", 99.5, "entered"), (_flat(10, 100.0), "CALL", 100.5, "no_cross"),
                 (last_group, "CALL", 100.5, "no_cross"), (late, "CALL", 100.5, "late_cross"),
                 (_flat(5, 100.0) + _flat(6, 101.0), "CALL", 100.5, "entered")]
        for rows, side, trigger, status in cases:
            bars = _side(_frame(rows))
            v1 = rules.entry_confirmed_close(bars, side, trigger=trigger)
            any_open = rules.entry_confirmed_close_any_open(bars, side, trigger=trigger)
            assert v1.status == status
            assert _entry_fields(any_open) == _entry_fields(v1), (side, trigger)
            assert any_open.rule == "confirmed-close-any-open-v1" and v1.rule == "confirmed-close-v1"

    def test_a_session_that_opens_at_or_beyond_the_trigger_enters_on_the_first_confirming_group(self):
        # The first bar opens at the trigger (101.0 for a CALL at 101.0): v1 never enters.
        # Bars 1-5 close at the trigger (not strictly beyond); bars 6-10 close above it.
        rows = [(101.0, 101.1, 100.9, 101.0)] * 5 + [(101.2, 101.3, 101.1, 101.2)] * 5 + [(101.4, 101.5, 101.3, 101.4)] * 3
        bars = _side(_frame(rows))
        assert rules.entry_confirmed_close(bars, "CALL", trigger=101.0).status == "opened_through"
        e = rules.entry_confirmed_close_any_open(bars, "CALL", trigger=101.0)
        assert e.status == "entered" and e.confirm_bar == 9 and e.fill_bar == 10 and e.entry_min == 10
        assert e.fill == pytest.approx(101.4) and e.group_extreme == pytest.approx(101.1)
        # Beyond the trigger from the open: the first complete group confirms.
        e = rules.entry_confirmed_close_any_open(bars, "CALL", trigger=100.5)
        assert e.status == "entered" and e.confirm_bar == 4 and e.fill_bar == 5 and e.fill == pytest.approx(101.2)
        # A PUT mirrors it.
        rows = [(99.0, 99.1, 98.9, 99.0)] * 5 + [(98.8, 98.9, 98.7, 98.8)] * 5 + _flat(2, 98.6)
        e = rules.entry_confirmed_close_any_open(_side(_frame(rows)), "PUT", trigger=99.0)
        assert e.status == "entered" and e.fill_bar == 10 and e.fill == pytest.approx(98.6)
        assert e.group_extreme == pytest.approx(98.9)

    def test_no_cross_and_late_cross_as_v1_defines_them(self):
        # Opens beyond the trigger and comes back inside it for good: no group closes beyond.
        rows = [(101.0, 101.0, 100.0, 100.2)] + _flat(14, 100.2)
        assert rules.entry_confirmed_close_any_open(_side(_frame(rows)), "CALL", trigger=100.5).status == "no_cross"
        # The only confirming group is the session's last complete one: nothing to fill at.
        rows = [(101.0, 101.0, 100.0, 100.2)] + _flat(4, 100.2) + _flat(5, 101.0)
        assert rules.entry_confirmed_close_any_open(_side(_frame(rows)), "CALL", trigger=100.5).status == "no_cross"
        # The first confirming group fills after minute 120: late_cross.
        rows = [(101.0, 101.0, 100.0, 100.2)] + _flat(124, 100.2) + _flat(10, 101.0)
        e = rules.entry_confirmed_close_any_open(_side(_frame(rows)), "CALL", trigger=100.5)
        assert e.status == "late_cross" and e.fill_bar is None and math.isnan(e.fill)

    def test_opens_through_is_the_check_v1_makes(self):
        bars = _side(_frame(_flat(12, 101.0)))
        assert rules.opens_through(bars, "CALL", 101.0) is True and rules.opens_through(bars, "PUT", 101.0) is True
        assert rules.opens_through(bars, "CALL", 101.01) is False and rules.opens_through(bars, "PUT", 100.99) is False
        with pytest.raises(ValueError):
            rules.opens_through(bars, "CALL", math.nan)

    def test_equals_the_reconciliation_deviation_on_the_fixture_sessions(self):
        """On the committed reconcile sessions that open at or beyond a trigger, the rule and the
        reconciliation test's own deviation (the first bar's open moved inside the trigger, then
        confirmed-close-v1) give the same entry."""
        checked = _compare_with_the_deviation(FIXTURES / "reconcile" / "maps", FIXTURES / "reconcile" / "bars",
                                              record_rows_only=False)
        assert {("IWM", "2017-06-01", "CALL"), ("SPY", "2020-03-09", "PUT"), ("IWM", "2019-06-04", "CALL")} <= checked

    @pytest.mark.skipif(not (os.environ.get("LEVEL_STUDY_MAPS") and os.environ.get("LEVEL_STUDY_BARS")),
                        reason="the pinned 2017-2026 maps and bars are not committed: set LEVEL_STUDY_MAPS and "
                               "LEVEL_STUDY_BARS to compare the rule with the deviation over the record")
    def test_equals_the_reconciliation_deviation_on_the_records_opened_through_rows(self):
        """Over the 536 rows of the committed ledger whose session opened at or beyond the trigger
        (every row whose cause set contains opened_through), the deviation and the rule agree."""
        checked = _compare_with_the_deviation(Path(os.environ["LEVEL_STUDY_MAPS"]), Path(os.environ["LEVEL_STUDY_BARS"]),
                                              record_rows_only=True)
        assert len(checked) == 536


def _compare_with_the_deviation(maps_path: Path, bars_dir: Path, record_rows_only: bool) -> set:
    """Every (symbol, day, side) under *maps_path* whose session's first bar opens at or beyond
    the side's trigger (with *record_rows_only*, those among the record's rows), each checked:
    confirmed-close-any-open-v1 equals confirmed-close-v1 over the reconciliation's
    _without_opening_gap bars, field for field."""
    from scripts.analysis.level_study import trades
    from tests.scripts.test_level_study_trades import _without_opening_gap

    record = pd.read_csv(FIXTURES / "trades-2017-2026.csv", comment="#")
    record_keys = set(zip(record.symbol, record.day, record.side))
    checked = set()
    for symbol, days in trades.read_maps(maps_path).items():
        wanted = sorted(day for day in days if not record_rows_only
                        or any((symbol, day, side) in record_keys for side in ("CALL", "PUT")))
        if not wanted:
            continue
        months = sorted({day[:7] for day in wanted})
        sessions = trades.sessions_by_day(trades.read_symbol_bars(bars_dir, symbol, months=months), wanted)
        for day in wanted:
            if day not in sessions:
                continue
            bars = rules.SideBars.from_frame(trades.touch_columns(sessions[day], "raw")[0])
            for side in ("CALL", "PUT"):
                trigger = days[day]["sides"][side]["trigger"]
                if trigger is None or (record_rows_only and (symbol, day, side) not in record_keys):
                    continue
                if not rules.opens_through(bars, side, float(trigger)):
                    continue
                deviation = rules.entry_confirmed_close(_without_opening_gap(bars, side, float(trigger)), side,
                                                        trigger=float(trigger))
                rule = rules.entry_confirmed_close_any_open(bars, side, trigger=float(trigger))
                assert _entry_fields(rule) == _entry_fields(deviation), (symbol, day, side)
                assert rules.entry_confirmed_close(bars, side, trigger=float(trigger)).status == "opened_through"
                checked.add((symbol, day, side))
    return checked


# --- 1b-2. The second attempt's entry ---------------------------------------
# Spec: docs/superpowers/specs/2026-12-12-feat-strat-001-level-study-reruns.md (Design 4).

def _first_exit(reason: str = "stop", r: float = -1.0, exit_bar: int = 11, rule: str = "ratchet-v1") -> rules.Exit:
    """A first attempt's exit, written by hand so that a test can place it on any bar."""
    return rules.Exit(rule=rule, exit_bar=exit_bar, exit_price=99.5, exit_reason=reason, max_rung=0, mfe=101.0, r=r)


def _second(rows, side: str = "CALL", *, trigger: float = 100.5, gate: str = "after-stop-v1",
            first_exit: rules.Exit, entry_rule: str = "confirmed-close-v1"):
    return rules.second_entry(_side(_frame(rows)), side, trigger=trigger, gate=gate, first_exit=first_exit,
                              entry_rule=entry_rule)


# A CALL at 100.5 that fills at bar 10 (101.0), then closes beyond the trigger again on bar 14.
# Bars 11 to 13 are what each test writes: how the first attempt ends.
def _reentry_session(bar_10, bar_11) -> list:
    return (_flat(5, 100.0) + _flat(5, 101.0) + [bar_10, bar_11]
            + [(100.0, 100.2, 99.9, 100.1), (100.1, 100.9, 100.0, 100.8), (100.8, 101.1, 100.7, 101.0)]
            + [(101.2, 101.3, 101.1, 101.2)] + _flat(4, 101.2))


# The first attempt is stopped at its original stop (99.5) on bar 11.
STOPPED = _reentry_session((101.0, 101.1, 100.9, 101.0), (101.0, 101.0, 99.4, 99.6))
# The first attempt touches T1 (101.5) on bar 10, so its stop moves to the fill (101.0); bar 11
# opens under the fill at 100.85 and the trade ends there, a little below zero.
TOUCHED_THEN_LOST = _reentry_session((101.0, 101.6, 100.9, 101.5), (100.85, 100.9, 100.7, 100.8))


def _first_attempt(rows, targets=(101.5, 103.0)) -> tuple[rules.Entry, rules.Exit]:
    bars = _side(_frame(rows))
    entry = rules.entry_confirmed_close(bars, "CALL", trigger=100.5)
    assert entry.status == "entered" and entry.fill_bar == 10 and entry.fill == pytest.approx(101.0)
    return entry, rules.exit_ratchet(bars, "CALL", fill_bar=entry.fill_bar, fill=entry.fill, stop=99.5,
                                     targets=list(targets))


class TestSecondEntry:
    def test_rule_names(self):
        assert rules.REENTRY_NONE == "none"
        assert rules.REENTRY_AFTER_STOP == "after-stop-v1"
        assert rules.REENTRY_AFTER_LOSING_RATCHET == "after-losing-ratchet-v1"
        assert rules.REENTRY_RULES == ("none", "after-stop-v1", "after-losing-ratchet-v1")

    def test_after_stop_names_a_first_attempt_stopped_at_its_original_stop_only(self):
        _entry, first = _first_attempt(STOPPED)
        assert first.exit_reason == "stop" and first.exit_bar == 11 and first.r == pytest.approx(-1.0)
        second = _second(STOPPED, gate="after-stop-v1", first_exit=first)
        # Bars 11 to 15 of the session close on bar 14 at 101.0, beyond the trigger: the fill is
        # bar 15's open. The group's extreme on the losing side is its own (bar 11's 99.4).
        assert second.status == "entered" and second.rule == "confirmed-close-v1"
        assert second.confirm_bar == 14 and second.fill_bar == 15 and second.entry_min == 15
        assert second.fill == pytest.approx(101.2) and second.group_extreme == pytest.approx(99.4)
        # A first attempt that touched T1 and then lost at the moved stop is not named.
        _entry, moved = _first_attempt(TOUCHED_THEN_LOST)
        assert moved.exit_reason == "ratchet_stop" and moved.max_rung == 1 and moved.exit_bar == 11
        assert moved.r == pytest.approx(-0.1)
        assert _second(TOUCHED_THEN_LOST, gate="after-stop-v1", first_exit=moved) is None
        # Nor is one held to the close, whatever it lost, nor a ratchet stop at or above zero.
        assert _second(STOPPED, gate="after-stop-v1", first_exit=_first_exit("close", -0.4, exit_bar=19)) is None
        assert _second(STOPPED, gate="after-stop-v1", first_exit=_first_exit("ratchet_stop", 0.0)) is None
        assert _second(STOPPED, gate="after-stop-v1", first_exit=_first_exit("ratchet_stop", 1.0)) is None

    def test_after_losing_ratchet_names_any_first_attempt_below_zero(self):
        _entry, moved = _first_attempt(TOUCHED_THEN_LOST)
        assert moved.exit_reason == "ratchet_stop" and moved.r == pytest.approx(-0.1)
        second = _second(TOUCHED_THEN_LOST, gate="after-losing-ratchet-v1", first_exit=moved)
        assert second.status == "entered" and second.confirm_bar == 14 and second.fill_bar == 15
        assert second.fill == pytest.approx(101.2)
        # The original stop is below zero too.
        _entry, stopped = _first_attempt(STOPPED)
        second = _second(STOPPED, gate="after-losing-ratchet-v1", first_exit=stopped)
        assert second.status == "entered" and second.fill_bar == 15
        # Exactly zero is not below zero, and a winner is not named.
        for r in (0.0, 0.5):
            assert _second(STOPPED, gate="after-losing-ratchet-v1", first_exit=_first_exit("ratchet_stop", r)) is None
        # A first attempt held to the close below zero is named; it ended on the session's last
        # bar, so no group is left to confirm.
        last = _second(STOPPED, gate="after-losing-ratchet-v1", first_exit=_first_exit("close", -0.4, exit_bar=19))
        assert last is not None and last.status == "no_cross" and last.fill_bar is None

    def test_none_never_enters(self):
        _entry, stopped = _first_attempt(STOPPED)
        _entry, moved = _first_attempt(TOUCHED_THEN_LOST)
        assert _second(STOPPED, gate="none", first_exit=stopped) is None
        assert _second(TOUCHED_THEN_LOST, gate="none", first_exit=moved) is None
        assert _second(STOPPED, gate="none", first_exit=_first_exit("close", -0.4, exit_bar=19)) is None

    # Groups close on bars 4, 9, 14, 19, 24. The closes on 14 and 24 are beyond 100.5; 19's is not.
    GROUPS = (_flat(10, 100.0) + _flat(5, 101.0) + [(100.9, 100.9, 100.0, 100.0)] + _flat(4, 100.0)
              + _flat(5, 101.0) + _flat(2, 101.3))

    def test_the_group_holding_the_exit_bar_counts_when_its_closing_bar_is_the_exit_bar_or_later(self):
        # An exit inside the group (bars 10 to 13) or on its closing bar (14): the close of bar 14
        # is read at or after the exit, so the group confirms and bar 15's open fills.
        for exit_bar in (10, 12, 13, 14):
            second = _second(self.GROUPS, first_exit=_first_exit(exit_bar=exit_bar))
            assert second.status == "entered", exit_bar
            assert (second.confirm_bar, second.fill_bar, second.entry_min) == (14, 15, 15), exit_bar
            assert second.fill == pytest.approx(100.9), exit_bar
        # A PUT mirrors it.
        rows = _flat(10, 100.0) + _flat(5, 99.0) + [(99.1, 99.2, 99.0, 99.1)] + _flat(4, 99.1)
        second = _second(rows, "PUT", trigger=99.5, first_exit=_first_exit(exit_bar=12))
        assert second.status == "entered" and (second.confirm_bar, second.fill_bar) == (14, 15)
        assert second.fill == pytest.approx(99.1) and second.group_extreme == pytest.approx(99.0)

    def test_a_group_that_closed_before_the_exit_bar_is_passed_over(self):
        # Exit on bar 15: bar 14's close came before it and cannot confirm. The next group closes
        # inside the trigger (bar 19); the one after confirms (bar 24) and bar 25's open fills.
        second = _second(self.GROUPS, first_exit=_first_exit(exit_bar=15))
        assert second.status == "entered" and (second.confirm_bar, second.fill_bar) == (24, 25)
        assert second.fill == pytest.approx(101.3)
        # With no later close beyond the trigger there is no second entry: the earlier close is
        # never used.
        rows = self.GROUPS[:20] + _flat(7, 100.0)
        for exit_bar in (15, 19, 20):
            second = _second(rows, first_exit=_first_exit(exit_bar=exit_bar))
            assert second.status == "no_cross" and second.fill_bar is None, exit_bar
        # The first pass of the same bars does read bar 14's close: only the second pass skips it.
        assert rules.entry_confirmed_close(_side(_frame(rows)), "CALL", trigger=100.5).confirm_bar == 14

    def test_an_exit_on_the_sessions_last_bar_has_no_second_entry(self):
        # The first attempt is stopped on bar 19, the session's last, which is also a group's
        # closing bar and closes beyond the trigger: there is no next bar to fill at.
        rows = _flat(5, 100.0) + _flat(5, 101.0) + _flat(9, 101.0) + [(101.0, 101.0, 99.0, 101.0)]
        _entry, first = _first_attempt(rows)
        assert first.exit_reason == "stop" and first.exit_bar == 19 == len(rows) - 1
        for gate in ("after-stop-v1", "after-losing-ratchet-v1"):
            second = _second(rows, gate=gate, first_exit=first)
            assert second.status == "no_cross" and second.fill_bar is None and math.isnan(second.fill)
        # An exit on the last bar of a session that ends inside a group.
        second = _second(rows + _flat(2, 101.0), first_exit=_first_exit(exit_bar=21))
        assert second.status == "no_cross"

    def test_a_second_fill_after_the_cutoff_is_late_cross(self):
        # Exit on bar 117. Bars 116 to 120 close beyond the trigger on bar 119: the fill is bar
        # 120, minute 120 (11:30 ET), the last minute allowed.
        rows = _flat(115, 100.0) + _flat(15, 101.0)
        second = _second(rows, first_exit=_first_exit(exit_bar=117))
        assert second.status == "entered" and second.fill_bar == 120 and second.entry_min == 120
        # The same exit when the first close beyond the trigger is bar 124: the fill would be
        # minute 125, after the cutoff.
        rows = _flat(120, 100.0) + _flat(10, 101.0)
        second = _second(rows, first_exit=_first_exit(exit_bar=117))
        assert second.status == "late_cross" and second.fill_bar is None and math.isnan(second.fill)
        assert second.entry_min is None and second.confirm_bar is None

    def test_the_second_pass_makes_no_opening_gap_check(self):
        # The session opens beyond the trigger. A second pass is a later close beyond the trigger
        # under either entry rule: it is never opened_through, and it records the rule it was given.
        rows = [(101.0, 101.0, 100.9, 101.0)] + STOPPED[1:]
        assert rules.opens_through(_side(_frame(rows)), "CALL", 100.5) is True
        for entry_rule in ("confirmed-close-v1", "confirmed-close-any-open-v1"):
            second = _second(rows, first_exit=_first_exit(exit_bar=11), entry_rule=entry_rule)
            assert second.status == "entered" and second.rule == entry_rule
            assert (second.confirm_bar, second.fill_bar) == (14, 15)

    def test_refuses_an_unknown_gate_and_an_exit_that_is_not_the_ratchets(self):
        with pytest.raises(ValueError, match="after-stop-v2"):
            _second(STOPPED, gate="after-stop-v2", first_exit=_first_exit())
        # Both gates read the ratchet's exit: another rule's exit is refused under every gate.
        for gate in rules.REENTRY_RULES:
            with pytest.raises(ValueError, match="ratchet-v1"):
                _second(STOPPED, gate=gate, first_exit=_first_exit(rule="hold-v1"))
        with pytest.raises(ValueError, match="entry rule"):
            _second(STOPPED, first_exit=_first_exit(), entry_rule="touch-v1")
        # An exit that names no bar of the session, or carries no R, cannot be judged.
        for exit_bar in (-1, len(STOPPED)):
            with pytest.raises(ValueError, match="exit bar"):
                _second(STOPPED, first_exit=_first_exit(exit_bar=exit_bar))
        with pytest.raises(ValueError, match="R"):
            _second(STOPPED, gate="after-losing-ratchet-v1", first_exit=_first_exit("ratchet_stop", math.nan))
        with pytest.raises(ValueError):
            _second(STOPPED, trigger=math.nan, first_exit=_first_exit())


# ─── 1c. Ladders: brief-v1 and guides-on-blank-v1 ──────────────────────────

def _ladder(rule: str, side: str, *, trigger: float, targets, guides=None, **keywords) -> rules.Ladder:
    return rules.LADDER_RULES[rule](side, trigger=trigger, targets=targets, guides=guides, **keywords)


# Seven levels, every one above 100.0 and below 107.0.
SEVEN_LEVELS = (("PDO", 100.3), ("PDH", 101.0), ("PWH", 101.7), ("PMH", 102.4), ("ATR guide", 103.0),
                ("PQH", 104.5), ("PYH", 106.0))


class TestLadders:
    def test_rule_versions_and_registration(self):
        assert rules.LADDER_BRIEF == "brief-v1" and rules.LADDER_GUIDES_ON_BLANK == "guides-on-blank-v1"
        assert set(rules.LADDER_RULES) == {"brief-v1", "guides-on-blank-v1", "full-v1", "nearest-first-v1",
                                           "brief-plus-guides-v1", "brief-plus-mids-v1", "builder-unspaced-v1"}

    def test_brief_takes_the_maps_targets_and_never_the_guides(self):
        lad = rules.ladder_brief("CALL", trigger=100.0, targets=[101.0, 102.0], guides=[100.5, 103.0])
        assert lad.rule == "brief-v1" and lad.status == "ok" and lad.source == "brief"
        assert lad.targets == (101.0, 102.0)
        blank = rules.ladder_brief("CALL", trigger=100.0, targets=[], guides=[100.5, 103.0])
        assert blank.status == "no_targets" and blank.source is None and blank.targets == ()
        assert rules.ladder_brief("PUT", trigger=100.0, targets=[], guides=None).status == "no_targets"

    def test_guides_on_blank_keeps_a_sides_map_targets(self):
        lad = rules.ladder_guides_on_blank("CALL", trigger=100.0, targets=[101.0, 102.0], guides=[100.5, 103.0])
        assert lad.rule == "guides-on-blank-v1" and lad.status == "ok" and lad.source == "brief"
        assert lad.targets == (101.0, 102.0)
        # A side with map targets does not need the guides: unavailable guides do not skip it.
        lad = rules.ladder_guides_on_blank("CALL", trigger=100.0, targets=[101.0], guides=None)
        assert lad.status == "ok" and lad.source == "brief" and lad.targets == (101.0,)

    def test_guides_on_blank_takes_the_guides_strictly_beyond_the_trigger_nearest_first_at_most_three(self):
        guides = [104.0, 99.0, 100.0, 101.5, 103.0, 100.2, 102.0]
        lad = rules.ladder_guides_on_blank("CALL", trigger=100.0, targets=[], guides=guides)
        assert lad.status == "ok" and lad.source == "guides"
        assert lad.targets == (100.2, 101.5, 102.0)   # 100.0 is at the trigger: not beyond it
        lad = rules.ladder_guides_on_blank("PUT", trigger=100.0, targets=[], guides=[97.0, 100.0, 99.5, 101.0, 98.0, 96.0])
        assert lad.source == "guides" and lad.targets == (99.5, 98.0, 97.0)
        assert rules.PARAMS["ladder_max_rungs"] == 3
        lad = rules.ladder_guides_on_blank("PUT", trigger=100.0, targets=[], guides=[99.0])
        assert lad.targets == (99.0,)

    def test_guides_on_blank_skips_only_when_no_guide_lies_beyond_the_trigger(self):
        lad = rules.ladder_guides_on_blank("CALL", trigger=100.0, targets=[], guides=[99.0, 100.0])
        assert lad.status == "no_targets" and lad.source is None and lad.targets == ()
        lad = rules.ladder_guides_on_blank("CALL", trigger=100.0, targets=[], guides=[])
        assert lad.status == "no_targets"
        # Guides the map does not give are not "no guide beyond the trigger" (CLAUDE.md 3.7).
        lad = rules.ladder_guides_on_blank("CALL", trigger=100.0, targets=[], guides=None)
        assert lad.status == "guides_unavailable" and lad.source is None and lad.targets == ()

    def test_a_ladder_refuses_a_price_that_is_not_finite(self):
        with pytest.raises(ValueError):
            rules.ladder_guides_on_blank("CALL", trigger=100.0, targets=[], guides=[101.0, math.nan])
        with pytest.raises(ValueError):
            rules.ladder_brief("CALL", trigger=math.nan, targets=[101.0], guides=None)

    # The ladders of the reruns spec (docs/superpowers/specs/2026-12-12-feat-strat-001-level-study-reruns.md,
    # Design 3).

    def test_existing_rules_accept_and_ignore_the_new_keywords(self):
        given = dict(levels=rules.level_set(SEVEN_LEVELS), ranges=[("PD 50%", 101.0, 100.0)], unspaced=[100.2, 100.4])
        nothing = dict(levels=rules.LEVELS_UNAVAILABLE, ranges=None, unspaced=None)
        cases = [("CALL", [101.0, 102.0], [100.5, 103.0]), ("CALL", [], [100.5, 103.0]), ("CALL", [], [99.0]),
                 ("PUT", [], None), ("PUT", [99.0], [99.5]), ("PUT", [], [97.0, 99.5, 98.0, 96.0])]
        for rule in ("brief-v1", "guides-on-blank-v1"):
            for side, targets, guides in cases:
                plain = _ladder(rule, side, trigger=100.0, targets=targets, guides=guides)
                assert _ladder(rule, side, trigger=100.0, targets=targets, guides=guides, **given) == plain
                assert _ladder(rule, side, trigger=100.0, targets=targets, guides=guides, **nothing) == plain
                assert plain.rule == rule

    def test_full_takes_every_level_strictly_beyond_the_trigger_nearest_first_with_no_cap(self):
        assert rules.LADDER_FULL == "full-v1" and rules.LADDER_RULES["full-v1"] is rules.ladder_full
        levels = rules.level_set(SEVEN_LEVELS)
        lad = _ladder("full-v1", "CALL", trigger=100.0, targets=[101.0], levels=levels)
        assert lad.rule == "full-v1" and lad.status == "ok" and lad.source == "levels"
        assert lad.targets == (100.3, 101.0, 101.7, 102.4, 103.0, 104.5, 106.0)
        # The PUT reading of the same list, from a trigger above it.
        lad = _ladder("full-v1", "PUT", trigger=107.0, targets=[106.0], levels=levels)
        assert lad.status == "ok" and lad.targets == (106.0, 104.5, 103.0, 102.4, 101.7, 101.0, 100.3)
        # From a trigger inside the list each side takes the levels on its own side of it.
        assert _ladder("full-v1", "CALL", trigger=102.0, targets=[102.4], levels=levels).targets == (
            102.4, 103.0, 104.5, 106.0)
        assert _ladder("full-v1", "PUT", trigger=102.0, targets=[101.7], levels=levels).targets == (101.7, 101.0, 100.3)
        # The ladder is the level set's: a map target that is not a level of the set is not a rung,
        # and the guides keyword is not read.
        lad = _ladder("full-v1", "CALL", trigger=100.0, targets=[100.9, 105.0], guides=[100.6], levels=levels)
        assert lad.targets == (100.3, 101.0, 101.7, 102.4, 103.0, 104.5, 106.0)

    def test_full_leaves_out_a_level_at_the_triggers_cent(self):
        levels = rules.level_set([("PDH", 138.09), ("PWH", 139.5), ("PDL", 137.0)])
        # A map trigger that is not at a cent: the level a quarter of a cent beyond it is a rung.
        assert _ladder("full-v1", "CALL", trigger=138.0875, targets=[], levels=levels).targets == (138.09, 139.5)
        assert _ladder("full-v1", "CALL", trigger=138.09, targets=[], levels=levels).targets == (139.5,)
        assert _ladder("full-v1", "PUT", trigger=138.09, targets=[], levels=levels).targets == (137.0,)
        # A trigger that prints as the level's price and differs in its last binary digits is at it.
        assert _ladder("full-v1", "CALL", trigger=138.09 - 1e-10, targets=[], levels=levels).targets == (139.5,)
        assert _ladder("full-v1", "PUT", trigger=138.09 + 1e-10, targets=[], levels=levels).targets == (137.0,)

    def test_full_trades_a_blank_side_and_names_it(self):
        levels = rules.level_set(SEVEN_LEVELS)
        blank = _ladder("full-v1", "CALL", trigger=102.0, targets=[], levels=levels)
        assert blank.status == "ok" and blank.source == "levels-on-blank"
        assert blank.targets == (102.4, 103.0, 104.5, 106.0)
        given = _ladder("full-v1", "CALL", trigger=102.0, targets=[103.0], levels=levels)
        assert given.status == "ok" and given.source == "levels" and given.targets == blank.targets

    def test_full_is_no_targets_with_no_level_beyond_and_guides_unavailable_without_a_level_set(self):
        levels = rules.level_set(SEVEN_LEVELS)
        for targets in ([], [108.0]):
            lad = _ladder("full-v1", "CALL", trigger=106.0, targets=targets, levels=levels)
            assert lad.status == "no_targets" and lad.source is None and lad.targets == ()
        assert _ladder("full-v1", "PUT", trigger=100.3, targets=[], levels=levels).status == "no_targets"
        assert _ladder("full-v1", "CALL", trigger=100.0, targets=[], levels=rules.level_set([])).status == "no_targets"
        # A level set given as unavailable is never read as "no level beyond the trigger",
        # and the map's own targets do not stand in for it (CLAUDE.md 3.7).
        for targets in ([], [101.0, 102.0]):
            lad = _ladder("full-v1", "CALL", trigger=100.0, targets=targets, levels=rules.LEVELS_UNAVAILABLE)
            assert lad.status == "guides_unavailable" and lad.source is None and lad.targets == ()

    def test_full_refuses_a_call_without_a_level_set(self):
        with pytest.raises(ValueError, match="full-v1"):
            _ladder("full-v1", "CALL", trigger=100.0, targets=[101.0])
        with pytest.raises(ValueError, match="full-v1"):
            _ladder("full-v1", "CALL", trigger=100.0, targets=[], levels=None)
        with pytest.raises(ValueError):
            _ladder("full-v1", "CALL", trigger=math.nan, targets=[], levels=rules.level_set(SEVEN_LEVELS))

    def test_nearest_first_puts_the_nearest_level_ahead_of_the_maps_targets_beyond_it(self):
        assert rules.LADDER_NEAREST_FIRST == "nearest-first-v1"
        assert rules.LADDER_RULES["nearest-first-v1"] is rules.ladder_nearest_first
        levels = rules.level_set([("PDL", 99.0), ("PDO", 100.3), ("PDH", 101.0), ("PWH", 102.0)])
        # 100.2 is inside the nearest level and 100.3 is at it: both are dropped. The targets that
        # remain keep the map's prices (101.0875 is not at a cent) and the level set's other levels
        # (101.0, 102.0) are not rungs.
        lad = _ladder("nearest-first-v1", "CALL", trigger=100.0, targets=[100.2, 100.3, 101.0875, 102.5], levels=levels)
        assert lad.rule == "nearest-first-v1" and lad.status == "ok" and lad.source == "nearest-first"
        assert lad.targets == (100.3, 101.0875, 102.5)
        # A PUT mirrors it.
        levels = rules.level_set([("PDH", 101.0), ("PDO", 99.7), ("PDL", 99.0)])
        lad = _ladder("nearest-first-v1", "PUT", trigger=100.0, targets=[99.8, 98.9125, 97.0], levels=levels)
        assert lad.source == "nearest-first" and lad.targets == (99.7, 98.9125, 97.0)
        # The nearest level is the first strictly beyond the trigger: one at the trigger's cent is passed over.
        levels = rules.level_set([("PDO", 100.0), ("PDH", 100.6)])
        lad = _ladder("nearest-first-v1", "CALL", trigger=100.0, targets=[100.4, 101.0], levels=levels)
        assert lad.targets == (100.6, 101.0)
        # The targets that remain are in the map's order.
        lad = _ladder("nearest-first-v1", "CALL", trigger=100.0, targets=[102.5, 101.0875], levels=levels)
        assert lad.targets == (100.6, 102.5, 101.0875)

    def test_nearest_first_is_the_maps_ladder_when_no_level_lies_beyond_the_trigger(self):
        for levels in (rules.level_set([("PDL", 99.0), ("PDC", 100.0)]), rules.level_set([])):
            lad = _ladder("nearest-first-v1", "CALL", trigger=100.0, targets=[101.0875, 102.0], levels=levels)
            assert lad.status == "ok" and lad.source == "nearest-first" and lad.targets == (101.0875, 102.0)

    def test_nearest_first_is_no_targets_on_a_blank_side(self):
        levels = rules.level_set(SEVEN_LEVELS)
        for given in (levels, rules.LEVELS_UNAVAILABLE, None):
            lad = _ladder("nearest-first-v1", "CALL", trigger=100.0, targets=[], levels=given)
            assert lad.status == "no_targets" and lad.source is None and lad.targets == ()
        # A side with map targets needs the level set: unavailable is its own status, and a call
        # without one is refused.
        lad = _ladder("nearest-first-v1", "CALL", trigger=100.0, targets=[101.0], levels=rules.LEVELS_UNAVAILABLE)
        assert lad.status == "guides_unavailable" and lad.source is None and lad.targets == ()
        with pytest.raises(ValueError, match="nearest-first-v1"):
            _ladder("nearest-first-v1", "CALL", trigger=100.0, targets=[101.0])

    def test_brief_plus_guides_merges_the_guides_beyond_the_trigger_nearest_first(self):
        assert rules.LADDER_BRIEF_PLUS_GUIDES == "brief-plus-guides-v1"
        assert rules.LADDER_RULES["brief-plus-guides-v1"] is rules.ladder_brief_plus_guides
        # 99.0 is behind the trigger and 100.0 is at it; 100.5 is given twice; 102.004 is added at its cent.
        guides = [99.0, 100.0, 100.5, 102.004, 104.0, 100.5]
        lad = _ladder("brief-plus-guides-v1", "CALL", trigger=100.0, targets=[101.0875, 103.0], guides=guides)
        assert lad.rule == "brief-plus-guides-v1" and lad.status == "ok" and lad.source == "brief+guides"
        # Five rungs: no cap. The map's targets keep the map's prices.
        assert lad.targets == (100.5, 101.0875, 102.0, 103.0, 104.0)
        lad = _ladder("brief-plus-guides-v1", "PUT", trigger=100.0, targets=[99.0], guides=[99.5, 98.0, 100.5])
        assert lad.source == "brief+guides" and lad.targets == (99.5, 99.0, 98.0)
        # It reads the guides it is given, never the level set.
        lad = _ladder("brief-plus-guides-v1", "CALL", trigger=100.0, targets=[101.0875, 103.0], guides=guides,
                      levels=rules.LEVELS_UNAVAILABLE)
        assert lad.targets == (100.5, 101.0875, 102.0, 103.0, 104.0)
        # Guides that are given and hold none beyond the trigger leave the map's ladder.
        lad = _ladder("brief-plus-guides-v1", "CALL", trigger=100.0, targets=[101.0875, 103.0], guides=[99.0])
        assert lad.status == "ok" and lad.source == "brief+guides" and lad.targets == (101.0875, 103.0)
        with pytest.raises(ValueError):
            _ladder("brief-plus-guides-v1", "CALL", trigger=100.0, targets=[101.0], guides=[102.0, math.nan])

    def test_a_guide_at_a_map_targets_cent_is_not_a_second_rung_and_the_maps_price_is_kept(self):
        lad = _ladder("brief-plus-guides-v1", "CALL", trigger=138.0, targets=[139.0875, 140.5], guides=[139.09, 141.0])
        assert lad.targets == (139.0875, 140.5, 141.0)
        # Two guides at one cent are one rung.
        lad = _ladder("brief-plus-guides-v1", "CALL", trigger=138.0, targets=[139.0875], guides=[141.004, 140.996])
        assert lad.targets == (139.0875, 141.0)
        # A guide a cent from a map target is its own rung.
        lad = _ladder("brief-plus-guides-v1", "CALL", trigger=138.0, targets=[139.0875], guides=[139.08, 139.1])
        assert lad.targets == (139.08, 139.0875, 139.1)

    def test_a_guide_whose_cent_is_the_triggers_is_not_a_rung(self):
        # The guide's cent is what is tested against the trigger, not the guide as given: 100.004
        # is above a trigger of 100.0 and its cent, 100.0, is not, so it gives no rung. Testing
        # the guide itself would put a rung at the trigger's own price.
        lad = _ladder("brief-plus-guides-v1", "CALL", trigger=100.0, targets=[101.0], guides=[100.004])
        assert lad.status == "ok" and lad.source == "brief+guides" and lad.targets == (101.0,)
        lad = _ladder("brief-plus-guides-v1", "PUT", trigger=100.0, targets=[99.0], guides=[99.996])
        assert lad.targets == (99.0,)
        # A guide whose cent is a cent beyond the trigger is a rung at that cent.
        lad = _ladder("brief-plus-guides-v1", "CALL", trigger=100.0, targets=[101.0], guides=[100.006])
        assert lad.targets == (100.01, 101.0)

    def test_brief_plus_guides_is_no_targets_on_a_blank_side_and_guides_unavailable_without_guides(self):
        for guides in ([100.5, 102.0], None):
            lad = _ladder("brief-plus-guides-v1", "CALL", trigger=100.0, targets=[], guides=guides)
            assert lad.status == "no_targets" and lad.source is None and lad.targets == ()
        # Guides the map does not give are not "no guide beyond the trigger" (CLAUDE.md 3.7):
        # the map's own ladder does not stand in for the merged one.
        lad = _ladder("brief-plus-guides-v1", "CALL", trigger=100.0, targets=[101.0, 102.0], guides=None)
        assert lad.status == "guides_unavailable" and lad.source is None and lad.targets == ()

    def test_brief_plus_mids_adds_each_range_midpoint_beyond_the_trigger_at_the_cent(self):
        assert rules.LADDER_BRIEF_PLUS_MIDS == "brief-plus-mids-v1"
        assert rules.LADDER_RULES["brief-plus-mids-v1"] is rules.ladder_brief_plus_mids
        # Midpoints 100.25, 101.5025 (101.5 at the cent), 105.0 and 99.7, the last behind the trigger.
        ranges = [("PD 50%", 101.0, 99.5), ("PW 50%", 103.005, 100.0), ("PM 50%", 106.0, 104.0),
                  ("premarket 50%", 100.4, 99.0)]
        lad = _ladder("brief-plus-mids-v1", "CALL", trigger=100.0, targets=[101.0875, 104.0], ranges=ranges)
        assert lad.rule == "brief-plus-mids-v1" and lad.status == "ok" and lad.source == "brief+mids"
        assert lad.targets == (100.25, 101.0875, 101.5, 104.0, 105.0)
        # It reads neither the guides nor the level set.
        again = _ladder("brief-plus-mids-v1", "CALL", trigger=100.0, targets=[101.0875, 104.0], ranges=ranges,
                        guides=[100.6, 102.0], levels=rules.LEVELS_UNAVAILABLE)
        assert again == lad
        # A PUT mirrors it: 99.75 is beyond its trigger and 102.0 is behind it.
        lad = _ladder("brief-plus-mids-v1", "PUT", trigger=100.0, targets=[99.0],
                      ranges=[("PD 50%", 100.5, 99.0), ("PW 50%", 103.0, 101.0)])
        assert lad.targets == (99.75, 99.0)
        # A midpoint at a map target's cent is not a second rung, and a midpoint at the trigger is none.
        lad = _ladder("brief-plus-mids-v1", "CALL", trigger=100.0, targets=[101.0875],
                      ranges=[("PD 50%", 102.0, 100.175), ("PW 50%", 101.0, 99.0)])
        assert lad.targets == (101.0875,)
        # Ranges that are given and hold no midpoint beyond the trigger leave the map's ladder.
        lad = _ladder("brief-plus-mids-v1", "CALL", trigger=100.0, targets=[101.0875, 104.0], ranges=[])
        assert lad.status == "ok" and lad.source == "brief+mids" and lad.targets == (101.0875, 104.0)

    def test_brief_plus_mids_leaves_out_a_range_with_a_missing_end(self):
        complete = [("PD 50%", 101.0, 99.5), ("PM 50%", 106.0, 104.0)]
        missing = [("PD 50%", 101.0, 99.5), ("PW 50%", 103.0, None), ("PM 50%", 106.0, 104.0),
                   ("premarket 50%", None, 100.2), ("PQ 50%", None, None)]
        without = _ladder("brief-plus-mids-v1", "CALL", trigger=100.0, targets=[101.0875, 104.0], ranges=complete)
        lad = _ladder("brief-plus-mids-v1", "CALL", trigger=100.0, targets=[101.0875, 104.0], ranges=missing)
        # Never an estimate from the one end the map does carry (103.0, 100.2): the ladder is the
        # one built without those ranges.
        assert lad == without and lad.targets == (100.25, 101.0875, 104.0, 105.0)
        # An end that is given and is not a price is refused, not left out.
        with pytest.raises(ValueError):
            _ladder("brief-plus-mids-v1", "CALL", trigger=100.0, targets=[101.0], ranges=[("PD 50%", math.nan, 99.5)])

    def test_brief_plus_mids_is_no_targets_on_a_blank_side_and_refuses_a_call_without_ranges(self):
        ranges = [("PD 50%", 101.0, 99.5), ("PM 50%", 106.0, 104.0)]
        lad = _ladder("brief-plus-mids-v1", "CALL", trigger=100.0, targets=[], ranges=ranges)
        assert lad.status == "no_targets" and lad.source is None and lad.targets == ()
        with pytest.raises(ValueError, match="brief-plus-mids-v1"):
            _ladder("brief-plus-mids-v1", "CALL", trigger=100.0, targets=[101.0])
        with pytest.raises(ValueError, match="brief-plus-mids-v1"):
            _ladder("brief-plus-mids-v1", "CALL", trigger=100.0, targets=[101.0], ranges=None)

    def test_builder_unspaced_takes_targets_unspaced_in_the_maps_order(self):
        assert rules.LADDER_BUILDER_UNSPACED == "builder-unspaced-v1"
        assert rules.LADDER_RULES["builder-unspaced-v1"] is rules.ladder_builder_unspaced
        unspaced = [100.4, 101.0, 101.3875, 103.0]
        lad = _ladder("builder-unspaced-v1", "CALL", trigger=100.0, targets=[101.0, 103.0], unspaced=unspaced)
        assert lad.rule == "builder-unspaced-v1" and lad.status == "ok" and lad.source == "unspaced"
        # Four rungs at the map's prices: no cap, no rounding.
        assert lad.targets == (100.4, 101.0, 101.3875, 103.0)
        # The map's order is kept as given, and neither the guides nor the level set is read.
        lad = _ladder("builder-unspaced-v1", "PUT", trigger=100.0, targets=[99.0], unspaced=[99.0, 99.6, 98.2],
                      guides=[99.8], levels=rules.LEVELS_UNAVAILABLE)
        assert lad.source == "unspaced" and lad.targets == (99.0, 99.6, 98.2)
        with pytest.raises(ValueError):
            _ladder("builder-unspaced-v1", "CALL", trigger=100.0, targets=[101.0], unspaced=[100.4, math.inf])

    def test_builder_unspaced_trades_a_blank_side_with_a_rung_and_is_no_targets_when_empty(self):
        lad = _ladder("builder-unspaced-v1", "CALL", trigger=100.0, targets=[], unspaced=[100.4])
        assert lad.status == "ok" and lad.source == "unspaced-on-blank" and lad.targets == (100.4,)
        for targets in ([], [101.0]):
            lad = _ladder("builder-unspaced-v1", "CALL", trigger=100.0, targets=targets, unspaced=[])
            assert lad.status == "no_targets" and lad.source is None and lad.targets == ()

    def test_builder_unspaced_refuses_a_map_without_the_key_by_name(self):
        for targets in ([], [101.0, 102.0]):
            with pytest.raises(ValueError, match="builder-unspaced-v1.*targets_unspaced"):
                _ladder("builder-unspaced-v1", "CALL", trigger=100.0, targets=targets)
            with pytest.raises(ValueError, match="builder-unspaced-v1.*targets_unspaced"):
                _ladder("builder-unspaced-v1", "CALL", trigger=100.0, targets=targets, unspaced=None)


# --- 1d. The level set and the trigger rules -------------------------------
# Spec: docs/superpowers/specs/2026-12-12-feat-strat-001-level-study-reruns.md (Design 1 and 2).

NEAREST_RULES = ("nearest-any-v1", "nearest-any-floored-v1", "nearest-structural-v1")

# One written list around a reference of 100.0; the nearest level each way is 100.4 and 99.6.
WRITTEN_LEVELS = (("PDL", 98.0), ("PWL", 99.2), ("PDO", 99.6), ("PDC", 100.4), ("PDH", 101.0), ("PWH", 102.5))


def _trigger(rule: str, side: str, levels, *, reference=100.0, atr=2.0, map_trigger=None,
             map_stop=None) -> rules.Trigger:
    return rules.TRIGGER_RULES[rule](side, reference=reference, atr=atr, levels=levels,
                                     map_trigger=map_trigger, map_stop=map_stop)


class TestLevelSet:
    def test_rounds_each_price_to_the_cent_and_orders_lowest_first(self):
        ls = rules.level_set([("PDH", 101.2349), ("PDL", 99.0061), ("PDC", 100.5)])
        assert ls.status == "ok"
        assert ls.levels == ((99.01, ("PDL",)), (100.5, ("PDC",)), (101.23, ("PDH",)))
        assert all(price == round(price, 2) for price, _names in ls.levels)
        with pytest.raises(dataclasses.FrozenInstanceError):
            ls.status = "guides_unavailable"
        assert rules.level_set([]) == rules.LevelSet("ok", ())
        assert rules.LEVELS_UNAVAILABLE == rules.LevelSet("guides_unavailable", ())
        assert rules.LEVEL_TOLERANCE == 1e-9

    def test_a_price_at_half_a_cent_takes_the_cent_round_gives_its_binary_value(self):
        # The cent is Python's round(value, 2) on the float, as the record's script took it.
        # 725.665 is stored as 725.66499999..., so it is 725.66, where rounding the decimal text
        # half up would give 725.67; 725.675 is stored as 725.67499999... and is 725.67, not 725.68.
        ls = rules.level_set([("PDH", 725.665), ("PWH", 725.675)])
        assert ls.levels == ((725.66, ("PDH",)), (725.67, ("PWH",)))
        assert round(725.665, 2) == 725.66 and round(725.675, 2) == 725.67
        # So a level a written half cent above another level's cent shares that cent with it.
        ls = rules.level_set([("PDH", 725.665), ("PWO", 725.66)])
        assert ls.levels == ((725.66, ("PDH", "PWO")),)

    def test_two_names_at_one_cent_are_one_level_with_both_names(self):
        ls = rules.level_set([("PWO", 99.996), ("PDH", 100.004)])
        assert ls.levels == ((100.0, ("PDH", "PWO")),)
        # A name given twice at one cent is one name; the names are sorted whatever the order given.
        ls = rules.level_set([("PWO", 100.0), ("PDH", 100.004), ("PWO", 99.996), ("CWO", 100.0)])
        assert ls.levels == ((100.0, ("CWO", "PDH", "PWO")),)
        # A cent apart is two levels.
        ls = rules.level_set([("PDH", 100.004), ("PWO", 100.006)])
        assert ls.levels == ((100.0, ("PDH",)), (100.01, ("PWO",)))

    def test_refuses_a_non_finite_price_or_an_empty_name(self):
        for price in (math.nan, math.inf, -math.inf, None):
            with pytest.raises(ValueError):
                rules.level_set([("PDH", 100.0), ("PDL", price)])
        for name in ("", None):
            with pytest.raises(ValueError):
                rules.level_set([("PDH", 100.0), (name, 99.0)])
        # A status that is neither of the two is not a level set, and an unavailable set holds no level.
        with pytest.raises(ValueError):
            rules.LevelSet("unknown", ())
        with pytest.raises(ValueError):
            rules.LevelSet("guides_unavailable", ((100.0, ("PDH",)),))


class TestTriggerRules:
    def test_rule_versions_and_registration(self):
        assert rules.TRIGGER_BRIEF == "brief-trigger-v1"
        assert rules.TRIGGER_NEAREST_ANY == "nearest-any-v1"
        assert rules.TRIGGER_NEAREST_ANY_FLOORED == "nearest-any-floored-v1"
        assert rules.TRIGGER_NEAREST_STRUCTURAL == "nearest-structural-v1"
        assert set(rules.TRIGGER_RULES) == {"brief-trigger-v1", "nearest-any-v1", "nearest-any-floored-v1",
                                            "nearest-structural-v1"}
        assert rules.PARAMS["trigger_min_atr"] == 0.10
        levels = rules.level_set(WRITTEN_LEVELS)
        for name in rules.TRIGGER_RULES:
            assert _trigger(name, "CALL", levels, map_trigger=100.5, map_stop=99.5).rule == name

    def test_brief_trigger_returns_the_maps_trigger_and_stop_unchanged(self):
        levels = rules.level_set(WRITTEN_LEVELS)
        t = _trigger("brief-trigger-v1", "CALL", levels, map_trigger=138.0875, map_stop=137.4321)
        # Not rounded to the cent, and not the nearest level of the set.
        assert t.status == "ok" and t.trigger == 138.0875 and t.stop == 137.4321 and t.names == ()
        # It reads neither the level set, the reference nor the ATR.
        t = _trigger("brief-trigger-v1", "PUT", rules.LEVELS_UNAVAILABLE, reference=None, atr=None,
                     map_trigger=138.0875, map_stop=139.5)
        assert t.status == "ok" and t.trigger == 138.0875 and t.stop == 139.5 and t.names == ()
        t = _trigger("brief-trigger-v1", "CALL", None, map_trigger=138.0875, map_stop=137.0)
        assert t.status == "ok" and t.trigger == 138.0875
        # A map with no trigger for the side.
        t = _trigger("brief-trigger-v1", "CALL", levels, map_trigger=None, map_stop=137.0)
        assert t.status == "no_trigger" and t.trigger is None and t.stop == 137.0 and t.names == ()
        assert _trigger("brief-trigger-v1", "CALL", levels, map_trigger=math.nan, map_stop=137.0).status == "no_trigger"
        # A map with a trigger and no stop is still ok: the stop rule is where such a side is skipped.
        t = _trigger("brief-trigger-v1", "CALL", levels, map_trigger=138.0875, map_stop=None)
        assert t.status == "ok" and t.trigger == 138.0875 and t.stop is None

    def test_nearest_any_takes_the_nearest_level_strictly_beyond_the_reference_each_way(self):
        levels = rules.level_set(WRITTEN_LEVELS)
        call = _trigger("nearest-any-v1", "CALL", levels)
        assert call.status == "ok" and call.trigger == 100.4 and call.stop == 99.6 and call.names == ("PDC",)
        put = _trigger("nearest-any-v1", "PUT", levels)
        assert put.status == "ok" and put.trigger == 99.6 and put.stop == 100.4 and put.names == ("PDO",)
        # The map's own trigger and stop are not read.
        again = _trigger("nearest-any-v1", "CALL", levels, map_trigger=101.0, map_stop=98.0)
        assert (again.trigger, again.stop) == (100.4, 99.6)
        # The reference is where the distances are measured from.
        moved = _trigger("nearest-any-v1", "CALL", levels, reference=100.7)
        assert (moved.trigger, moved.stop, moved.names) == (101.0, 100.4, ("PDH",))

    def test_a_level_exactly_at_the_reference_is_neither_trigger_nor_stop(self):
        levels = rules.level_set([("PDL", 99.5), ("PDC", 100.0), ("PDH", 100.5)])
        for rule in ("nearest-any-v1", "nearest-structural-v1"):
            call = _trigger(rule, "CALL", levels)
            assert (call.status, call.trigger, call.stop) == ("ok", 100.5, 99.5), rule
            put = _trigger(rule, "PUT", levels)
            assert (put.status, put.trigger, put.stop) == ("ok", 99.5, 100.5), rule
        # A reference that prints as the level's price and differs in its last binary digits is at it.
        call = _trigger("nearest-any-v1", "CALL", levels, reference=100.0 + 1e-10)
        assert (call.trigger, call.stop) == (100.5, 99.5)
        call = _trigger("nearest-any-v1", "CALL", levels, reference=100.0 - 1e-10)
        assert (call.trigger, call.stop) == (100.5, 99.5)
        # A reference a real distance from the level is not: 100.0 is then the CALL's stop.
        call = _trigger("nearest-any-v1", "CALL", levels, reference=100.004)
        assert (call.trigger, call.stop) == (100.5, 100.0)

    def test_names_at_the_trigger_are_every_name_at_its_cent(self):
        levels = rules.level_set([("PDC", 100.401), ("CWO", 100.399), ("PDH", 101.0), ("PDO", 99.6), ("PMK_L", 99.6)])
        call = _trigger("nearest-any-v1", "CALL", levels)
        assert call.trigger == 100.4 and call.names == ("CWO", "PDC")
        put = _trigger("nearest-any-v1", "PUT", levels)
        assert put.trigger == 99.6 and put.names == ("PDO", "PMK_L")
        # The names are the trigger's, never the stop's.
        assert call.stop == 99.6 and "PDO" not in call.names

    def test_floored_leaves_out_a_level_exactly_trigger_min_atr_from_the_reference(self):
        # 0.10 ATR of 3.30 is 0.33 in decimal. In binary 250.33 - 250.00 is 0.3300000000000125,
        # which a bare ">" puts beyond the line: the rule's price tolerance is what keeps it out.
        assert 250.33 - 250.00 > 0.10 * 3.30 and 250.00 - 249.67 > 0.10 * 3.30
        levels = rules.level_set([("PDL", 249.66), ("PWL", 249.67), ("PDH", 250.33), ("PWH", 250.34)])
        call = _trigger("nearest-any-floored-v1", "CALL", levels, reference=250.00, atr=3.30)
        assert (call.status, call.trigger, call.stop, call.names) == ("ok", 250.34, 249.66, ("PWH",))
        put = _trigger("nearest-any-floored-v1", "PUT", levels, reference=250.00, atr=3.30)
        assert (put.status, put.trigger, put.stop, put.names) == ("ok", 249.66, 250.34, ("PDL",))
        # The same list without the minimum distance.
        call = _trigger("nearest-any-v1", "CALL", levels, reference=250.00, atr=3.30)
        assert (call.trigger, call.stop) == (250.33, 249.67)
        put = _trigger("nearest-any-v1", "PUT", levels, reference=250.00, atr=3.30)
        assert (put.trigger, put.stop) == (249.67, 250.33)
        # The minimum distance scales with the ATR: at an ATR of 3.20 the line is 0.32 and 250.33 is beyond it.
        call = _trigger("nearest-any-floored-v1", "CALL", levels, reference=250.00, atr=3.20)
        assert (call.trigger, call.stop) == (250.33, 249.67)

    def test_structural_reads_only_prior_period_high_low_and_close_names(self):
        others = ("PMK_H", "PMK_L", "PDO", "CWH", "parent_bar_high", "GAP_H_2026-01-05", "ATR guide")
        for name in ("PDH", "PWL", "PMC", "PQH", "PYC"):
            levels = rules.level_set([(name, 101.0), ("PDO", 100.5), ("PDL", 99.0)])
            t = _trigger("nearest-structural-v1", "CALL", levels)
            assert (t.status, t.trigger, t.names) == ("ok", 101.0, (name,)), name
        for name in others:
            levels = rules.level_set([(name, 100.5), (name, 99.5)])
            t = _trigger("nearest-structural-v1", "CALL", levels)
            assert (t.status, t.trigger, t.stop) == ("no_trigger", None, None), name
            assert _trigger("nearest-any-v1", "CALL", levels).trigger == 100.5
        # Each way, the nearer levels that carry no structural name are passed over.
        pairs = [(name, round(100.1 + 0.1 * i, 2)) for i, name in enumerate(others)] + [("PDH", 100.9)]
        pairs += [("PMK_L", 99.9), ("ATR guide", 99.8), ("PDO", 99.7), ("PWL", 99.3)]
        levels = rules.level_set(pairs)
        call = _trigger("nearest-structural-v1", "CALL", levels)
        assert (call.status, call.trigger, call.stop, call.names) == ("ok", 100.9, 99.3, ("PDH",))
        put = _trigger("nearest-structural-v1", "PUT", levels)
        assert (put.status, put.trigger, put.stop, put.names) == ("ok", 99.3, 100.9, ("PWL",))
        assert _trigger("nearest-any-v1", "CALL", levels).trigger == 100.1
        # A cent shared by a structural name and another name is structural, and every name is kept.
        levels = rules.level_set([("PDO", 100.5), ("PDC", 100.5), ("PDH", 101.0), ("PDL", 99.0)])
        t = _trigger("nearest-structural-v1", "CALL", levels)
        assert (t.trigger, t.names) == (100.5, ("PDC", "PDO"))

    def test_no_trigger_no_stop_and_guides_unavailable(self):
        below = rules.level_set([("PDL", 98.0), ("PDC", 99.0)])
        t = _trigger("nearest-any-v1", "CALL", below)
        # No level beyond the reference: no trigger. The stop there is, is still returned.
        assert (t.status, t.trigger, t.stop, t.names) == ("no_trigger", None, 99.0, ())
        t = _trigger("nearest-any-v1", "PUT", below)
        assert (t.status, t.trigger, t.stop, t.names) == ("no_stop", 99.0, None, ("PDC",))
        above = rules.level_set([("PDH", 101.0)])
        t = _trigger("nearest-any-v1", "CALL", above)
        assert (t.status, t.trigger, t.stop, t.names) == ("no_stop", 101.0, None, ("PDH",))
        for rule in NEAREST_RULES:
            t = _trigger(rule, "CALL", rules.level_set([]))
            assert (t.status, t.trigger, t.stop, t.names) == ("no_trigger", None, None, ()), rule
        # Under the minimum distance a level inside it is no level: 0.10 ATR of 2.0 is 0.20.
        near = rules.level_set([("PDH", 100.15), ("PDL", 99.0)])
        t = _trigger("nearest-any-floored-v1", "CALL", near)
        assert (t.status, t.trigger, t.stop) == ("no_trigger", None, 99.0)
        assert _trigger("nearest-any-v1", "CALL", near).status == "ok"
        # A level set given as unavailable is never a trigger, whatever the map's own trigger is.
        for rule in NEAREST_RULES:
            for side in ("CALL", "PUT"):
                t = _trigger(rule, side, rules.LEVELS_UNAVAILABLE, map_trigger=101.0, map_stop=99.0)
                assert (t.rule, t.status, t.trigger, t.stop, t.names) == (rule, "guides_unavailable", None, None, ())

    @pytest.mark.parametrize("rule", NEAREST_RULES)
    def test_the_call_stop_is_the_put_trigger_under_the_same_rule(self, rule):
        pairs = [("PDL", 98.0), ("PWL", 99.2), ("PDO", 99.6), ("ATR guide", 99.95), ("PMK_H", 100.05),
                 ("PDC", 100.4), ("PDH", 101.0), ("PWH", 102.5)]
        levels = rules.level_set(pairs)
        call, put = _trigger(rule, "CALL", levels), _trigger(rule, "PUT", levels)
        assert call.status == "ok" and put.status == "ok"
        assert call.stop == put.trigger and put.stop == call.trigger
        expected = {"nearest-any-v1": (100.05, 99.95), "nearest-any-floored-v1": (100.4, 99.6),
                    "nearest-structural-v1": (100.4, 99.2)}[rule]
        assert (call.trigger, call.stop) == expected

    def test_refuses_a_missing_reference_or_atr(self):
        levels = rules.level_set(WRITTEN_LEVELS)
        for rule in NEAREST_RULES:
            for reference in (None, math.nan, math.inf):
                with pytest.raises(ValueError):
                    _trigger(rule, "CALL", levels, reference=reference)
            for atr in (None, math.nan, math.inf, 0.0, -1.0):
                with pytest.raises(ValueError):
                    _trigger(rule, "CALL", levels, atr=atr)
            # A nearest rule called without a level set is a caller's error, not an unavailable set.
            with pytest.raises(ValueError):
                _trigger(rule, "CALL", None)
            with pytest.raises(ValueError):
                _trigger(rule, "LONG", levels)
            # An unavailable set is answered before the reference or the ATR is read.
            assert _trigger(rule, "CALL", rules.LEVELS_UNAVAILABLE, reference=None, atr=None).status == "guides_unavailable"


# ─── 2. Filter: day-type-v1 ────────────────────────────────────────────────

class TestFilterDayType:
    def test_rule_version(self):
        assert rules.FILTER_DAY_TYPE == "day-type-v1"

    def test_opposite_printed_first(self):
        # CALL trigger 100.5, PUT trigger 99.5; bar 2 touches 99.5 then the CALL fills at bar 10.
        rows = [(100.0, 100.0, 100.0, 100.0), (100.0, 100.0, 100.0, 100.0), (100.0, 100.0, 99.5, 99.8)]
        rows += _flat(2, 100.0) + _flat(5, 101.0) + _flat(5, 101.2)
        side = _side(_frame(rows))
        f = rules.filter_day_type(side, "CALL", fill_bar=10, opposite_trigger=99.5, atr=2.0)
        assert not f.passed and f.reason == "opposite_printed_first"
        assert f.opposite_first_touch_bar == 2
        assert f.rule == "day-type-v1"

    def test_opposite_touch_on_the_fill_bar_does_not_skip(self):
        rows = _flat(5, 100.0) + _flat(5, 101.0) + [(101.0, 101.0, 99.5, 100.0)] + _flat(4, 100.0)
        f = rules.filter_day_type(_side(_frame(rows)), "CALL", fill_bar=10, opposite_trigger=99.5, atr=1.0)
        assert f.passed and f.reason is None
        assert f.opposite_first_touch_bar == 10

    def test_late_and_flat(self):
        # Fill at bar 65 (after minute 60) with the range so far 0.4 ATR: skipped.
        rows = _flat(65, 100.0) + _flat(10, 101.0)
        rows[3] = (100.0, 100.4, 100.0, 100.2)  # range so far = 0.4 ATR
        f = rules.filter_day_type(_side(_frame(rows)), "CALL", fill_bar=65, opposite_trigger=90.0, atr=1.0)
        assert not f.passed and f.reason == "late_and_flat"
        assert f.range_so_far_atr == pytest.approx(0.4)
        # The same range before minute 60 passes.
        f = rules.filter_day_type(_side(_frame(rows)), "CALL", fill_bar=60, opposite_trigger=90.0, atr=1.0)
        assert f.passed
        # A range of exactly 0.5 ATR after minute 60 passes (under 0.5 is skipped).
        rows[3] = (100.0, 100.5, 100.0, 100.2)
        f = rules.filter_day_type(_side(_frame(rows)), "CALL", fill_bar=65, opposite_trigger=90.0, atr=1.0)
        assert f.passed

    def test_opposite_trigger_unavailable_is_a_skip_not_a_pass(self):
        rows = _flat(10, 100.0)
        f = rules.filter_day_type(_side(_frame(rows)), "CALL", fill_bar=5, opposite_trigger=None, atr=1.0)
        assert not f.passed and f.reason == "opposite_trigger_unavailable"

    def test_iwm_2026_11_17_put_skipped_opposite_printed_first(self, iwm_1117):
        bars, record = iwm_1117
        side = _side(bars)
        put, call = record["sides"]["PUT"], record["sides"]["CALL"]
        e = rules.entry_confirmed_close(side, "PUT", trigger=put["trigger"])
        f = rules.filter_day_type(side, "PUT", fill_bar=e.fill_bar, opposite_trigger=call["trigger"], atr=record["atr"])
        assert not f.passed
        assert f.reason == "opposite_printed_first"
        assert f.opposite_first_touch_bar == 16


# ─── 3. Stops ─────────────────────────────────────────────────────────────

class TestStops:
    def test_rule_versions(self):
        assert rules.STOP_STRUCTURAL == "structural-v1"
        assert rules.STOP_FIVE_MINUTE_FLOORED == "five-minute-floored-v1"

    def test_structural_is_the_briefs_stop_unchanged(self):
        s = rules.stop_structural("CALL", fill=100.9, brief_stop=100.85, atr=2.0)
        assert s.stop == pytest.approx(100.85)  # nearer than 0.10 ATR, still unchanged
        assert s.status == "ok"
        assert s.risk_atr == pytest.approx(0.05 / 2.0)
        assert s.rule == "structural-v1"
        s = rules.stop_structural("PUT", fill=99.3, brief_stop=100.0, atr=2.0)
        assert s.stop == pytest.approx(100.0) and s.risk_atr == pytest.approx(0.35)

    def test_structural_fill_at_or_beyond_stop_is_no_trade(self):
        s = rules.stop_structural("CALL", fill=100.0, brief_stop=100.0, atr=2.0)
        assert s.status == "fill_beyond_stop" and math.isnan(s.risk_atr)
        s = rules.stop_structural("PUT", fill=100.5, brief_stop=100.0, atr=2.0)
        assert s.status == "fill_beyond_stop"

    def test_five_minute_floored_uses_group_extreme_or_floor(self):
        # Extreme 0.25 ATR away: kept.
        s = rules.stop_five_minute_floored("CALL", fill=101.0, group_extreme=100.5, atr=2.0)
        assert s.stop == pytest.approx(100.5) and s.risk_atr == pytest.approx(0.25)
        assert s.rule == "five-minute-floored-v1" and s.status == "ok"
        # Extreme 0.05 ATR away: moved to 0.10 ATR from the fill.
        s = rules.stop_five_minute_floored("CALL", fill=101.0, group_extreme=100.9, atr=2.0)
        assert s.stop == pytest.approx(100.8) and s.risk_atr == pytest.approx(0.10)
        # PUT mirrors: extreme above the fill.
        s = rules.stop_five_minute_floored("PUT", fill=99.0, group_extreme=99.05, atr=2.0)
        assert s.stop == pytest.approx(99.2) and s.risk_atr == pytest.approx(0.10)
        # An extreme beyond the fill on the winning side is floored too (a fill below
        # the group's low cannot leave the stop above the fill).
        s = rules.stop_five_minute_floored("CALL", fill=100.0, group_extreme=100.3, atr=2.0)
        assert s.stop == pytest.approx(99.8) and s.status == "ok"


# ─── 4. Exits ─────────────────────────────────────────────────────────────

def _run(rule, rows, side, fill_bar, fill, stop, targets):
    fn = rules.EXIT_RULES[rule]
    return fn(_side(_frame(rows)), side, fill_bar=fill_bar, fill=fill, stop=stop, targets=targets)


class TestExits:
    def test_rule_versions(self):
        assert set(rules.EXIT_RULES) == {"t1-or-loss-v1", "ratchet-v1", "hold-v1"}
        assert rules.EXIT_T1_OR_LOSS == "t1-or-loss-v1"
        assert rules.EXIT_RATCHET == "ratchet-v1"
        assert rules.EXIT_HOLD == "hold-v1"

    def test_t1_or_loss_exits_at_t1(self):
        rows = _flat(5, 100.0) + [(100.0, 100.0, 99.8, 100.0), (100.1, 101.6, 100.0, 101.2)] + _flat(3, 101.0)
        x = _run("t1-or-loss-v1", rows, "CALL", fill_bar=5, fill=100.0, stop=99.0, targets=[101.5, 102.0, 103.0])
        assert x.exit_bar == 6 and x.exit_price == pytest.approx(101.5) and x.exit_reason == "target"
        assert x.r == pytest.approx(1.5) and x.max_rung == 1 and x.mfe == pytest.approx(101.6)
        assert x.rule == "t1-or-loss-v1"

    def test_stop_first_on_a_bar_that_crosses_both(self):
        rows = _flat(5, 100.0) + [(100.0, 101.6, 98.9, 100.0)] + _flat(3, 100.0)
        for rule in ("t1-or-loss-v1", "ratchet-v1", "hold-v1"):
            x = _run(rule, rows, "CALL", fill_bar=5, fill=100.0, stop=99.0, targets=[101.5])
            assert x.exit_reason == "stop" and x.exit_price == pytest.approx(99.0) and x.r == pytest.approx(-1.0)
            assert x.exit_bar == 5
            # The touch of T1 on the exit bar still counts in max_rung (the record's definition).
            assert x.max_rung == 1

    def test_stop_on_a_later_bar_that_opens_beyond_fills_at_the_open(self):
        rows = _flat(5, 100.0) + [(100.0, 100.2, 99.5, 99.6), (98.5, 98.6, 98.0, 98.2)] + _flat(2, 98.2)
        x = _run("hold-v1", rows, "CALL", fill_bar=5, fill=100.0, stop=99.0, targets=[101.0])
        assert x.exit_bar == 6 and x.exit_price == pytest.approx(98.5) and x.exit_reason == "stop"
        assert x.r == pytest.approx(-1.5)

    def test_close_when_nothing_is_touched(self):
        rows = _flat(5, 100.0) + [(100.0, 100.4, 99.6, 100.3)] * 4
        for rule in ("t1-or-loss-v1", "ratchet-v1", "hold-v1"):
            x = _run(rule, rows, "CALL", fill_bar=5, fill=100.0, stop=99.0, targets=[101.0])
            assert x.exit_bar == 8 and x.exit_price == pytest.approx(100.3) and x.exit_reason == "close"
            assert x.r == pytest.approx(0.3) and x.max_rung == 0

    def test_ratchet_moves_the_stop_to_the_fill_then_to_the_prior_target(self):
        # fill 100, stop 99, T1 101, T2 102, T3 103.
        rows = _flat(5, 100.0) + [
            (100.0, 101.1, 99.9, 101.0),   # 5: T1 touched -> stop to 100 (the fill)
            (101.0, 101.4, 100.5, 101.2),  # 6: holds
            (101.2, 102.2, 101.1, 102.0),  # 7: T2 touched -> stop to T1 = 101
            (102.0, 102.3, 101.0, 101.5),  # 8: touches 101 -> ratchet exits at 101
            (101.5, 103.5, 101.4, 103.2),  # 9: T3 (hold sees it)
        ]
        x = _run("ratchet-v1", rows, "CALL", fill_bar=5, fill=100.0, stop=99.0, targets=[101.0, 102.0, 103.0])
        assert x.exit_bar == 8 and x.exit_price == pytest.approx(101.0) and x.exit_reason == "ratchet_stop"
        assert x.r == pytest.approx(1.0) and x.max_rung == 2
        h = _run("hold-v1", rows, "CALL", fill_bar=5, fill=100.0, stop=99.0, targets=[101.0, 102.0, 103.0])
        assert h.exit_reason == "close" and h.r == pytest.approx(3.2) and h.max_rung == 3
        t = _run("t1-or-loss-v1", rows, "CALL", fill_bar=5, fill=100.0, stop=99.0, targets=[101.0, 102.0, 103.0])
        assert t.exit_bar == 5 and t.r == pytest.approx(1.0) and t.exit_reason == "target"

    def test_ratchet_stop_at_the_fill_exits_on_a_touch_of_the_fill(self):
        rows = _flat(5, 100.0) + [(100.0, 101.1, 99.9, 101.0), (101.0, 101.2, 100.0, 100.5)] + _flat(2, 100.5)
        x = _run("ratchet-v1", rows, "CALL", fill_bar=5, fill=100.0, stop=99.0, targets=[101.0, 102.0])
        assert x.exit_bar == 6 and x.exit_price == pytest.approx(100.0) and x.r == pytest.approx(0.0)
        assert x.exit_reason == "ratchet_stop"

    def test_ratchet_two_rungs_on_one_bar(self):
        rows = _flat(5, 100.0) + [(100.0, 102.5, 99.9, 102.0), (102.0, 102.1, 100.9, 101.5)] + _flat(2, 101.5)
        x = _run("ratchet-v1", rows, "CALL", fill_bar=5, fill=100.0, stop=99.0, targets=[101.0, 102.0, 103.0])
        # T1 and T2 on bar 5: stop to T1 = 101; bar 6 touches it.
        assert x.exit_bar == 6 and x.exit_price == pytest.approx(101.0) and x.max_rung == 2

    def test_put_side_mirrors(self):
        rows = _flat(5, 100.0) + [(100.0, 100.1, 98.9, 99.0), (99.0, 99.6, 98.8, 99.5), (99.5, 100.1, 99.4, 99.9)] + _flat(2, 99.9)
        x = _run("ratchet-v1", rows, "PUT", fill_bar=5, fill=100.0, stop=101.0, targets=[99.0, 98.0])
        # T1 touched on bar 5 -> stop to 100; bar 7 touches 100 -> exit at 100, R 0.
        assert x.exit_bar == 7 and x.exit_price == pytest.approx(100.0) and x.r == pytest.approx(0.0)
        t = _run("t1-or-loss-v1", rows, "PUT", fill_bar=5, fill=100.0, stop=101.0, targets=[99.0, 98.0])
        assert t.r == pytest.approx(1.0) and t.exit_reason == "target"
        h = _run("hold-v1", rows, "PUT", fill_bar=5, fill=100.0, stop=101.0, targets=[99.0, 98.0])
        assert h.exit_reason == "close" and h.r == pytest.approx(0.1) and h.mfe == pytest.approx(98.8)

    def test_ratchet_on_a_six_rung_ladder_moves_the_stop_to_the_fill_then_to_the_rung_before(self):
        # fill 100, stop 99, rungs 101 to 106. Session k: the fill bar (5), then k bars that each
        # touch one more rung (bar 5 + j touches rung j and no further), then a bar that falls
        # through every stop below it.
        ladder = [101.0, 102.0, 103.0, 104.0, 105.0, 106.0]
        for k in range(1, 7):
            rows = _flat(5, 100.0) + [(100.0, 100.2, 99.9, 100.0)]
            rows += [(99.0 + j, 100.1 + j, 98.95 + j, 100.0 + j) for j in range(1, k + 1)]
            rows += [(100.0 + k, 100.0 + k, 95.0, 95.5)] + _flat(3, 95.5)
            x = _run("ratchet-v1", rows, "CALL", fill_bar=5, fill=100.0, stop=99.0, targets=ladder)
            # The stop is at the fill once rung 1 is touched and at rung k-1 once rung k is.
            expected = 100.0 if k == 1 else ladder[k - 2]
            assert x.exit_reason == "ratchet_stop" and x.max_rung == k, k
            assert x.exit_price == pytest.approx(expected) and x.r == pytest.approx(expected - 100.0), k
            assert x.exit_bar == 6 + k, k
            # The original stop holds the same session to the falling bar and takes the full loss.
            h = _run("hold-v1", rows, "CALL", fill_bar=5, fill=100.0, stop=99.0, targets=ladder)
            assert h.exit_reason == "stop" and h.exit_price == pytest.approx(99.0) and h.max_rung == k, k

    def test_exit_fields(self):
        rows = _flat(5, 100.0) + _flat(3, 100.2)
        x = _run("hold-v1", rows, "CALL", fill_bar=5, fill=100.0, stop=99.0, targets=[101.0])
        for name in ("rule", "exit_bar", "exit_price", "exit_reason", "max_rung", "mfe", "r"):
            assert hasattr(x, name)


# ─── 4b. The record's two hand-recomputed trades ──────────────────────────

# Regular-session 1-minute bars (open high low close), 09:30 to 15:59 ET, as stored
# in market_data_intraday, copied from the study's pinned parquet.
SPY_2026_10_05 = """
769.69 770.09 769.63 770.09
770.07 770.785 770.05 770.785
770.8 770.93 770.67 770.72
770.74 770.85 770.51 770.85
770.84 770.88 770.63 770.8
770.8 770.97 770.69 770.95
770.92 770.98 770.61 770.655
770.67 770.83 770.4 770.49
770.5 770.72 770.447 770.59
770.58 770.71 770.53 770.59
770.58 770.62 770.38 770.6
770.6 770.86 770.53 770.85
770.848 770.89 770.59 770.75
770.76 770.83 770.48 770.56
770.56 770.64 770.28 770.64
770.64 770.96 770.54 770.66
770.63 770.64 770.263 770.42
770.425 770.67 770.33 770.6
770.6 770.8 770.54 770.62
770.61 770.8 770.5 770.61
770.62 770.67 770.47 770.63
770.64 770.87 770.62 770.71
770.72 770.77 770.58 770.6
770.62 770.695 770.335 770.41
770.42 770.65 770.335 770.4
770.38 770.73 770.36 770.68
770.675 770.79 770.51 770.635
770.635 770.71 770.54 770.61
770.62 770.75 770.34 770.37
770.37 770.75 770.3 770.68
770.56 770.7 769.98 770.15
770.12 770.78 770.04 770.668
770.68 771.05 770.55 770.85
770.85 771.01 770.69 771.01
771.01 771.22 770.92 770.92
770.92 771.305 770.92 771.3
771.33 771.43 771.22 771.32
771.31 771.46 771.21 771.36
771.36 771.72 771.18 771.63
771.59 771.82 771.36 771.796
771.81 771.88 771.54 771.57
771.56 771.906 771.555 771.856
771.86 772.08 771.8 771.94
771.95 772.12 771.88 772.12
772.125 772.125 771.865 771.935
771.94 772.325 771.82 772.3
772.3 772.6 772.27 772.515
772.52 772.67 772.395 772.47
772.475 772.5 772.3 772.37
772.38 772.495 772.3 772.42
772.42 772.77 772.42 772.76
772.8 772.84 772.57 772.6
772.64 772.87 772.62 772.73
772.72 772.82 772.54 772.6
772.6 772.73 772.59 772.71
772.715 772.82 772.57 772.81
772.81 772.96 772.7 772.75
772.75 772.76 772.56 772.565
772.565 772.66 772.46 772.47
772.495 772.71 772.49 772.67
772.68 772.73 772.23 772.28
772.31 772.31 772.06 772.17
772.16 772.16 771.88 771.95
771.965 772.07 771.72 771.77
771.77 771.87 771.67 771.794
771.8 771.99 771.79 771.94
771.93 772.01 771.8 771.87
771.85 772.33 771.85 772.185
772.18 772.3 772.14 772.29
772.29 772.41 772.12 772.39
772.385 772.405 772.18 772.405
772.405 772.5 772.32 772.35
772.35 772.36 772.13 772.22
772.22 772.3 772.12 772.18
772.19 772.37 772.19 772.26
772.27 772.37 772.183 772.35
772.345 772.48 772.29 772.37
772.37 772.38 772.195 772.35
772.38 772.49 772.22 772.23
772.24 772.47 772.22 772.395
772.4 772.48 772.37 772.42
772.425 772.46 772.1 772.27
772.26 772.35 772.19 772.27
772.29 772.45 772.28 772.44
772.44 772.45 772.34 772.4
772.405 772.41 772.16 772.29
772.29 772.44 772.29 772.4
772.39 772.82 772.39 772.765
772.78 772.89 772.75 772.795
772.79 772.8 772.7 772.77
772.78 772.91 772.71 772.8
772.795 772.845 772.705 772.755
772.755 772.8 772.6 772.64
772.64 772.76 772.505 772.595
772.59 772.76 772.59 772.755
772.76 772.79 772.59 772.62
772.62 772.63 772.505 772.52
772.52 772.605 772.37 772.59
772.58 772.645 772.445 772.53
772.525 772.525 772.365 772.41
772.41 772.55 772.3 772.55
772.57 772.58 772.4 772.44
772.44 772.56 772.355 772.37
772.38 772.45 772.3 772.44
772.43 772.61 772.35 772.565
772.561 772.66 772.325 772.395
772.399 772.49 772.285 772.485
772.49 772.595 772.42 772.545
772.54 772.58 772.42 772.47
772.49 772.62 772.46 772.61
772.61 772.74 772.565 772.64
772.64 772.645 772.475 772.515
772.51 772.62 772.39 772.55
772.57 772.745 772.54 772.62
772.635 772.9 772.63 772.8
772.81 772.87 772.715 772.76
772.75 772.78 772.63 772.63
772.61 772.66 772.52 772.66
772.66 772.7 772.61 772.675
772.67 772.96 772.66 772.85
772.85 773.015 772.83 772.93
772.93 773.08 772.9 772.93
772.925 773.12 772.91 773.09
773.1 773.13 772.938 773.11
773.11 773.12 772.926 773.05
773.055 773.105 772.89 772.97
772.96 773.05 772.93 773.01
773.01 773.12 772.95 773
773.015 773.087 772.985 773.04
773.04 773.075 773 773.06
773.055 773.08 772.93 772.985
772.99 773.29 772.97 773.29
773.285 773.38 773.19 773.31
773.31 773.43 773.29 773.39
773.4 773.45 773.28 773.29
773.29 773.29 773.055 773.075
773.07 773.14 772.995 773.085
773.08 773.155 773.02 773.15
773.14 773.245 773.13 773.21
773.19 773.35 773.18 773.33
773.34 773.345 773.241 773.32
773.33 773.48 773.27 773.45
773.45 773.46 773.3 773.33
773.34 773.375 773.285 773.3
773.31 773.42 773.27 773.285
773.285 773.3 773.16 773.21
773.215 773.285 773.183 773.275
773.275 773.34 773.23 773.3
773.305 773.34 773.165 773.32
773.32 773.38 773.295 773.3
773.305 773.33 773.04 773.105
773.1 773.22 773 773.21
773.21 773.3 773.14 773.14
773.13 773.14 772.93 772.96
772.96 773.04 772.945 772.99
772.99 773.06 772.965 773.05
773.06 773.085 772.97 773.025
773.03 773.06 772.92 772.95
772.95 773.03 772.92 773.03
773.05 773.16 772.99 773.14
773.14 773.21 773.05 773.07
773.1 773.18 773.09 773.13
773.13 773.24 773.11 773.24
773.23 773.25 773.19 773.24
773.24 773.25 773.155 773.19
773.18 773.18 772.94 772.98
772.97 773.12 772.92 773.07
773.08 773.125 772.94 772.98
772.993 773.04 772.92 772.963
772.96 773.02 772.9 772.94
772.935 773.01 772.92 772.94
772.945 773 772.85 773
773 773.195 772.98 773.175
773.175 773.5 773.15 773.474
773.48 773.65 773.48 773.5
773.51 773.52 773.411 773.47
773.45 773.63 773.43 773.59
773.58 773.63 773.5 773.556
773.55 773.62 773.54 773.58
773.59 773.69 773.58 773.611
773.62 773.7 773.58 773.675
773.675 773.69 773.55 773.555
773.54 773.61 773.52 773.535
773.53 773.65 773.51 773.65
773.66 773.73 773.635 773.675
773.693 773.86 773.693 773.81
773.81 773.94 773.8 773.89
773.89 773.96 773.83 773.91
773.9 774.04 773.89 774.01
774.02 774.02 773.92 773.98
773.96 774.08 773.95 774.05
774.05 774.28 774.05 774.18
774.18 774.28 774.16 774.28
774.275 774.465 774.27 774.33
774.34 774.495 774.34 774.45
774.46 774.5 774.35 774.385
774.385 774.4 774.28 774.31
774.3 774.3 774.2 774.21
774.21 774.28 774.17 774.28
774.29 774.4 774.26 774.28
774.33 774.42 774.305 774.41
774.42 774.52 774.38 774.42
774.4 774.52 774.39 774.47
774.46 774.53 774.4 774.51
774.5 774.54 774.365 774.365
774.36 774.37 774.2 774.22
774.22 774.39 774.21 774.235
774.25 774.25 774.13 774.155
774.16 774.24 774.135 774.225
774.23 774.26 774.07 774.08
774.08 774.154 773.962 774.083
774.07 774.15 774.01 774.085
774.09 774.09 773.95 773.95
773.95 773.96 773.9 773.94
773.93 774.04 773.8 773.805
773.81 773.91 773.77 773.89
773.9 774.01 773.895 773.98
773.98 774.08 773.98 774.05
774.06 774.075 773.98 774.02
774.04 774.05 773.97 773.99
774 774.12 773.99 774.1
774.095 774.13 774.03 774.12
774.119 774.2 774.09 774.15
774.14 774.16 774.12 774.15
774.16 774.17 774.1 774.162
774.175 774.36 774.16 774.325
774.325 774.346 774.25 774.319
774.32 774.32 774.15 774.155
774.155 774.21 774.1 774.18
774.19 774.29 774.18 774.265
774.275 774.37 774.265 774.34
774.345 774.36 774.229 774.235
774.24 774.37 774.24 774.27
774.28 774.34 774.27 774.33
774.33 774.4 774.32 774.39
774.39 774.47 774.252 774.265
774.265 774.3 774.22 774.23
774.225 774.29 774.2 774.24
774.24 774.37 774.235 774.33
774.33 774.38 774.29 774.355
774.355 774.375 774.19 774.23
774.225 774.33 774.225 774.32
774.33 774.33 774.225 774.235
774.23 774.24 774.16 774.22
774.22 774.31 774.21 774.255
774.25 774.27 774.185 774.26
774.26 774.351 774.26 774.285
774.29 774.36 774.29 774.31
774.3 774.32 774.23 774.24
774.235 774.24 774.15 774.19
774.19 774.22 774.15 774.155
774.16 774.28 774.13 774.28
774.28 774.33 774.27 774.3
774.31 774.49 774.28 774.49
774.5 774.89 774.5 774.875
774.87 774.98 774.8 774.8
774.79 774.79 774.727 774.745
774.74 774.74 774.64 774.655
774.66 774.72 774.585 774.7
774.7 774.74 774.695 774.71
774.72 774.79 774.7 774.71
774.7 774.79 774.7 774.735
774.735 774.74 774.63 774.64
774.65 774.755 774.64 774.745
774.74 774.75 774.58 774.58
774.59 774.6 774.54 774.54
774.545 774.615 774.54 774.605
774.609 774.72 774.59 774.68
774.68 774.76 774.67 774.76
774.76 774.815 774.7 774.77
774.77 774.83 774.71 774.79
774.78 774.94 774.778 774.9
774.9 774.91 774.77 774.85
774.84 774.86 774.78 774.84
774.84 774.84 774.77 774.83
774.83 774.83 774.36 774.59
774.59 774.59 774.49 774.54
774.54 774.56 774.48 774.495
774.49 774.59 774.47 774.535
774.54 774.695 774.53 774.695
774.69 774.71 774.64 774.68
774.685 774.715 774.66 774.7
774.69 774.71 774.64 774.695
774.695 774.72 774.63 774.69
774.69 774.77 774.675 774.76
774.76 774.82 774.75 774.81
774.81 774.92 774.79 774.865
774.865 774.91 774.85 774.91
774.9 774.93 774.85 774.865
774.865 774.87 774.785 774.79
774.79 774.81 774.764 774.795
774.8 774.98 774.79 774.96
774.96 774.98 774.87 774.88
774.875 774.9 774.84 774.9
774.91 774.96 774.88 774.95
774.96 774.96 774.87 774.88
774.88 775.05 774.88 775.05
775.06 775.21 775.02 775.13
775.135 775.35 775.13 775.25
775.233 775.29 775.125 775.15
775.15 775.25 775.065 775.22
775.21 775.23 775.06 775.09
775.08 775.15 775 775.14
775.125 775.15 775.06 775.14
775.11 775.13 775.05 775.125
775.125 775.25 775.11 775.25
775.25 775.28 775.19 775.19
775.2 775.21 775.105 775.105
775.11 775.11 775.055 775.09
775.095 775.155 775.07 775.135
775.13 775.189 775.1 775.185
775.19 775.26 775.16 775.18
775.18 775.25 775.17 775.2
775.2 775.2 775.037 775.05
775.05 775.12 775.02 775.1
775.11 775.14 775.04 775.105
775.1 775.185 775.09 775.1
775.09 775.11 775.01 775.045
775.045 775.05 774.98 775.015
775.03 775.08 775.025 775.075
775.075 775.13 775.02 775.09
775.09 775.24 775.08 775.235
775.24 775.27 775.21 775.245
775.24 775.31 775.23 775.236
775.235 775.235 775.18 775.19
775.18 775.26 775.18 775.22
775.215 775.345 775.21 775.345
775.35 775.51 775.32 775.51
775.5 775.6 775.49 775.57
775.58 775.68 775.54 775.57
775.57 775.67 775.53 775.635
775.635 775.85 775.63 775.785
775.78 776.07 775.78 776.01
776 776.03 775.91 775.97
775.98 776 775.865 775.87
775.88 775.945 775.85 775.925
775.93 776.01 775.87 775.89
775.885 775.89 775.78 775.82
775.825 775.825 775.66 775.715
775.72 775.805 775.69 775.76
775.765 775.765 775.66 775.73
775.735 775.857 775.7 775.845
775.84 775.88 775.81 775.87
775.87 776.02 775.86 776.015
776.015 776.3 776.01 776.18
776.17 776.22 776.062 776.2
776.22 776.24 776.14 776.24
776.24 776.37 776.24 776.26
776.27 776.525 776.26 776.5
776.52 776.605 776.42 776.42
776.41 776.48 776.37 776.415
776.43 776.5 776.305 776.32
776.31 776.34 776.235 776.26
776.26 776.29 776.165 776.21
776.21 776.24 776.11 776.24
776.25 776.38 776.25 776.31
776.3 776.36 776.28 776.345
776.35 776.36 776.2 776.2
776.205 776.235 776.15 776.16
776.15 776.16 775.985 776.1
776.11 776.11 775.98 776.065
776.065 776.095 775.98 776.065
776.06 776.065 775.82 775.835
775.84 775.97 775.78 775.85
775.85 775.905 775.75 775.77
775.76 775.85 775.75 775.83
775.8 775.88 775.74 775.87
775.85 776.02 775.85 775.99
775.98 776.1 775.975 775.995
776.01 776.02 775.8 775.84
775.84 775.92 775.755 775.77
775.77 775.78 775.6 775.61
775.61 775.65 775.5 775.61
775.615 775.69 775.58 775.665
775.66 775.69 775.55 775.58
775.57 775.575 775.19 775.29
775.29 775.295 775.08 775.08
775.08 775.11 774.94 775.045
775.035 775.17 775.03 775.07
775.06 775.07 774.94 774.95
774.94 775.01 774.51 774.64
774.645 774.69 774.55 774.58
774.585 774.74 774.4 774.42
774.42 774.45 774.2 774.38
774.39 774.39 774.09 774.29
774.3 774.32 773.99 774.202
774.22 774.45 774.19 774.27
774.27 774.46 774.12 774.355
774.36 774.67 774.2 774.47
774.48 775.01 774.11 774.9
"""

IWM_2026_10_16 = """
275.52 275.725 275.25 275.27
275.27 275.35 275.1 275.11
275.12 275.435 275.03 275.39
275.39 275.59 275.27 275.4
275.382 275.43 275.12 275.135
275.13 275.61 275.13 275.35
275.35 275.49 275.19 275.415
275.42 275.58 275.34 275.56
275.57 275.77 275.51 275.54
275.51 275.6 275.44 275.58
275.55 275.63 275.47 275.57
275.565 275.57 275.32 275.36
275.35 275.55 275.22 275.54
275.55 275.78 275.52 275.77
275.775 275.91 275.696 275.73
275.74 275.84 275.51 275.55
275.575 275.59 275.22 275.25
275.255 275.32 275.172 275.21
275.21 275.41 275.21 275.38
275.37 275.37 275.17 275.24
275.23 275.31 275.13 275.16
275.15 275.155 274.97 274.99
274.995 275.141 274.985 275.115
275.125 275.18 275.01 275.09
275.09 275.295 275.08 275.27
275.28 275.455 275.28 275.29
275.31 275.34 275.02 275.09
275.1 275.15 275.015 275.03
275.05 275.11 275.01 275.07
275.07 275.09 274.87 274.88
274.89 275.06 274.855 275.06
275.07 275.47 275.03 275.47
275.47 275.47 275.08 275.13
275.122 275.23 275.02 275.025
275.025 275.04 274.88 274.99
274.99 275.03 274.95 274.95
274.945 275.03 274.917 274.917
274.9 274.95 274.82 274.894
274.9 274.96 274.68 274.7
274.69 274.7 274.54 274.62
274.61 274.635 274.446 274.446
274.45 274.535 274.43 274.49
274.495 274.66 274.495 274.66
274.65 274.65 274.41 274.53
274.52 274.755 274.52 274.64
274.65 274.78 274.65 274.76
274.75 274.755 274.61 274.63
274.61 274.65 274.578 274.63
274.64 274.76 274.575 274.67
274.67 274.72 274.52 274.55
274.54 274.725 274.53 274.72
274.72 274.72 274.58 274.68
274.68 274.93 274.68 274.925
274.92 275.065 274.87 275.04
275.03 275.03 274.88 274.9
274.91 274.93 274.78 274.78
274.79 274.8 274.63 274.65
274.63 274.82 274.63 274.675
274.685 274.71 274.61 274.675
274.675 274.7 274.49 274.505
274.505 274.65 274.47 274.57
274.575 274.64 274.47 274.54
274.55 274.75 274.53 274.73
274.73 274.81 274.68 274.695
274.7 274.79 274.69 274.79
274.77 274.78 274.7 274.73
274.735 274.79 274.65 274.65
274.68 274.8 274.66 274.73
274.73 274.84 274.71 274.73
274.73 274.75 274.56 274.56
274.555 274.63 274.52 274.53
274.52 274.54 274.45 274.5
274.51 274.52 274.37 274.44
274.43 274.45 274.375 274.42
274.42 274.44 274.315 274.37
274.37 274.5 274.355 274.49
274.472 274.53 274.46 274.52
274.52 274.55 274.49 274.52
274.52 274.53 274.42 274.51
274.515 274.62 274.49 274.61
274.615 274.68 274.615 274.68
274.68 274.69 274.495 274.5
274.515 274.55 274.44 274.44
274.435 274.435 274.225 274.24
274.25 274.275 274.23 274.269
274.27 274.375 274.265 274.315
274.32 274.36 274.26 274.3
274.29 274.365 274.26 274.36
274.36 274.37 274.26 274.3
274.31 274.33 274.27 274.31
274.32 274.34 274.26 274.29
274.3 274.3 274.23 274.24
274.24 274.26 274.095 274.12
274.135 274.19 274.11 274.125
274.13 274.175 274.095 274.12
274.14 274.24 273.98 273.985
274 274.05 273.86 273.88
273.87 273.92 273.84 273.88
273.89 273.92 273.72 273.73
273.74 273.775 273.7 273.74
273.75 273.76 273.58 273.64
273.65 273.825 273.65 273.8
273.805 273.83 273.74 273.81
273.82 273.85 273.76 273.78
273.78 273.8 273.74 273.74
273.74 273.8 273.71 273.73
273.71 273.75 273.63 273.67
273.68 273.69 273.6 273.66
273.661 273.74 273.6 273.62
273.59 273.6 273.52 273.59
273.6 273.7 273.53 273.53
273.52 273.56 273.37 273.39
273.388 273.39 273.18 273.24
273.24 273.28 273.2 273.255
273.245 273.33 273.16 273.275
273.28 273.34 273.22 273.3
273.3 273.385 273.27 273.384
273.39 273.415 273.23 273.23
273.215 273.25 273.1 273.165
273.15 273.22 273.11 273.18
273.2 273.41 273.18 273.38
273.38 273.405 273.225 273.29
273.29 273.5 273.29 273.46
273.46 273.49 273.41 273.42
273.42 273.48 273.409 273.425
273.44 273.44 273.27 273.28
273.28 273.32 273.22 273.3
273.31 273.32 273.149 273.21
273.22 273.28 273.17 273.175
273.17 273.23 273.13 273.16
273.15 273.16 273.03 273.05
273.05 273.09 273.04 273.08
273.08 273.085 272.94 272.98
272.99 272.995 272.87 272.88
272.875 272.885 272.79 272.791
272.81 272.95 272.808 272.93
272.94 273.01 272.911 272.97
272.975 273.09 272.9 273.05
273.06 273.13 273.01 273.02
273.01 273.01 272.775 272.81
272.77 272.83 272.71 272.715
272.71 272.71 272.54 272.59
272.595 272.75 272.595 272.65
272.64 272.66 272.59 272.59
272.59 272.63 272.38 272.39
272.375 272.4 272.305 272.33
272.32 272.43 272.296 272.3
272.3 272.33 272.2 272.22
272.2 272.24 272.17 272.21
272.21 272.23 272.14 272.14
272.15 272.2 272.07 272.1
272.09 272.11 271.98 272.095
272.1 272.115 271.85 271.9
271.895 272 271.81 271.98
271.99 272.15 271.97 272.1
272.1 272.16 272.02 272.11
272.12 272.17 272.09 272.12
272.12 272.16 272.02 272.05
272.04 272.12 271.91 271.93
271.94 272.01 271.94 271.96
271.97 272.02 271.94 271.98
271.995 272.11 271.97 272.04
272.04 272.055 271.96 271.98
271.93 272.12 271.895 271.96
271.97 272.2 271.97 272.19
272.2 272.29 271.97 271.98
271.96 272.015 271.89 272.01
272 272.04 271.93 272.04
272.06 272.06 271.87 271.92
271.91 272.01 271.83 271.94
271.95 272.04 271.92 271.93
271.94 272.12 271.91 272
272 272.17 271.99 272.11
272.11 272.16 272.02 272.05
272.07 272.07 271.97 271.98
271.97 272.01 271.87 271.87
271.87 272.03 271.87 271.965
271.97 271.99 271.92 271.99
271.98 271.99 271.9 271.94
271.94 271.95 271.855 271.855
271.86 271.86 271.715 271.73
271.72 271.72 271.655 271.72
271.72 271.85 271.72 271.84
271.84 271.87 271.65 271.65
271.65 271.65 271.575 271.61
271.605 271.61 271.49 271.52
271.51 271.6 271.49 271.575
271.575 271.65 271.537 271.61
271.615 271.65 271.59 271.6
271.6 271.65 271.555 271.58
271.555 271.685 271.55 271.63
271.62 271.62 271.47 271.59
271.57 271.62 271.47 271.47
271.479 271.54 271.43 271.435
271.435 271.53 271.43 271.52
271.53 271.565 271.395 271.52
271.523 271.58 271.355 271.38
271.375 271.4 271.32 271.37
271.37 271.37 271.14 271.15
271.15 271.17 271.05 271.165
271.16 271.17 271.095 271.123
271.12 271.15 271.02 271.145
271.15 271.26 271.15 271.19
271.17 271.325 271.165 271.24
271.23 275.471 271.23 271.295
271.29 271.29 271.165 271.17
271.18 271.32 271.17 271.27
271.27 271.28 271.14 271.14
271.14 271.25 271.14 271.22
271.22 271.38 271.21 271.38
271.4 271.42 271.21 271.23
271.23 271.29 271.1 271.11
271.1 271.1 270.96 270.96
270.965 271.035 270.92 270.93
270.925 270.94 270.77 270.79
270.8 270.83 270.69 270.73
270.74 270.815 270.675 270.72
270.73 270.82 270.705 270.76
270.76 270.76 270.585 270.72
270.72 270.76 270.67 270.72
270.71 270.75 270.68 270.72
270.72 270.8 270.675 270.72
270.72 270.725 270.57 270.63
270.63 270.665 270.51 270.525
270.53 270.65 270.52 270.65
270.66 270.68 270.49 270.51
270.5 270.5 270.34 270.48
270.49 270.59 270.44 270.45
270.45 270.455 270.37 270.44
270.43 270.44 270.302 270.33
270.34 270.455 270.28 270.34
270.325 270.54 270.32 270.5
270.47 270.48 270.325 270.33
270.335 270.36 270.25 270.35
270.35 270.64 270.3 270.615
270.61 270.78 270.59 270.6
270.6 270.66 270.54 270.58
270.58 270.76 270.53 270.735
270.75 270.84 270.735 270.8
270.8 270.81 270.67 270.74
270.75 270.89 270.75 270.865
270.855 270.87 270.625 270.665
270.66 270.925 270.655 270.91
270.92 270.95 270.83 270.87
270.87 270.98 270.865 270.95
270.96 271.035 270.94 270.958
270.96 270.99 270.87 270.95
270.95 270.955 270.86 270.895
270.88 270.89 270.75 270.875
270.89 270.9 270.71 270.71
270.72 270.8 270.71 270.8
270.795 271.48 270.75 271.45
271.47 271.5 271.25 271.29
271.278 271.289 271.05 271.21
271.24 271.32 271.17 271.19
271.19 271.29 271.13 271.185
271.18 271.2 271.03 271.03
271.02 271.04 270.9 270.94
270.93 270.96 270.84 270.87
270.87 270.9 270.78 270.785
270.79 270.83 270.62 270.7
270.7 270.79 270.6 270.63
270.61 270.69 270.55 270.64
270.655 270.7 270.49 270.51
270.495 270.515 270.43 270.49
270.49 270.51 270.45 270.48
270.46 270.53 270.44 270.49
270.5 270.54 270.36 270.37
270.36 270.41 270.315 270.405
270.4 270.415 270.3 270.315
270.31 270.31 270.14 270.18
270.18 270.187 270.015 270.07
270.06 270.215 270.025 270.15
270.14 270.14 269.942 269.995
269.995 270.11 269.91 270.11
270.09 270.115 269.98 270.11
270.12 270.2 270.01 270.055
270.055 270.3 270.055 270.27
270.27 270.43 270.21 270.33
270.34 270.36 270.26 270.32
270.328 270.37 270.175 270.175
270.15 270.225 270.11 270.2
270.21 270.3 270.21 270.28
270.26 270.37 270.24 270.33
270.34 270.41 270.31 270.345
270.35 270.47 270.31 270.38
270.39 270.41 270.3 270.31
270.3 270.345 270.25 270.26
270.25 270.26 270.15 270.15
270.14 270.15 270.07 270.15
270.14 270.145 270.02 270.14
270.15 270.21 270.08 270.15
270.145 270.3 270.11 270.28
270.295 270.36 270.28 270.31
270.3 270.435 270.26 270.39
270.4 270.47 270.225 270.275
270.27 270.36 270.25 270.28
270.275 270.28 270.14 270.235
270.23 270.28 270.16 270.28
270.295 270.383 270.24 270.32
270.33 270.355 270.19 270.195
270.195 270.37 270.15 270.31
270.33 270.51 270.3 270.43
270.43 270.55 270.42 270.45
270.44 270.58 270.44 270.47
270.47 270.51 270.39 270.39
270.365 270.365 270.19 270.212
270.21 270.455 270.205 270.37
270.37 270.51 270.37 270.48
270.47 270.58 270.47 270.565
270.56 270.65 270.5 270.515
270.51 270.515 270.435 270.46
270.46 270.5 270.43 270.49
270.475 270.505 270.305 270.41
270.405 270.52 270.38 270.495
270.49 270.515 270.4 270.485
270.5 270.56 270.46 270.47
270.47 270.5 270.34 270.42
270.42 270.46 270.31 270.38
270.37 270.45 270.33 270.45
270.45 270.48 270.24 270.265
270.26 270.33 270.22 270.31
270.315 270.4 270.26 270.28
270.26 270.275 270.16 270.21
270.205 270.23 270.155 270.18
270.175 270.2 270.05 270.05
270.035 270.21 270.035 270.2
270.18 270.26 270.16 270.23
270.23 270.3 270.2 270.235
270.24 270.345 270.24 270.33
270.32 270.34 270.195 270.275
270.26 270.27 270.08 270.175
270.165 270.28 270.165 270.27
270.26 270.27 270.045 270.06
270.06 270.11 270.03 270.075
270.07 270.22 270.065 270.22
270.22 270.325 270.01 270.02
270.015 270.07 269.935 269.98
269.97 270 269.875 270
269.99 270.12 269.98 270.09
270.085 270.27 270.085 270.25
270.22 270.45 270.19 270.45
270.45 270.53 270.44 270.5
270.52 270.61 270.48 270.52
270.54 270.64 270.445 270.64
270.65 270.77 270.58 270.68
270.69 270.761 270.66 270.72
270.71 270.73 270.47 270.49
270.48 270.48 270.32 270.39
270.395 270.59 270.39 270.54
270.54 270.83 270.5 270.78
270.77 270.79 270.67 270.76
270.75 270.75 270.57 270.67
270.67 270.83 270.62 270.83
270.82 270.9 270.79 270.84
270.83 270.91 270.77 270.83
270.84 270.84 270.65 270.68
270.665 270.69 270.63 270.635
270.64 270.66 270.595 270.615
270.61 270.73 270.545 270.72
270.72 270.87 270.64 270.64
270.64 270.64 270.48 270.53
270.535 270.59 270.48 270.535
270.53 270.58 270.36 270.39
270.38 270.48 270.34 270.48
270.5 270.56 270.38 270.38
270.38 270.385 270.26 270.31
270.31 270.31 270.235 270.235
270.235 270.325 270.2 270.26
270.26 270.28 270.2 270.25
270.26 270.28 270.19 270.255
270.25 270.27 270.145 270.185
270.19 270.22 270.04 270.07
270.07 270.07 269.94 269.99
270 270.01 269.895 269.98
269.99 270.07 269.935 269.995
270 270.09 269.97 269.99
269.99 270.15 269.99 270.135
270.13 270.19 270.09 270.18
270.18 270.19 270.07 270.15
270.15 270.34 270.12 270.205
270.2 270.28 270.19 270.24
270.23 270.45 270.23 270.435
270.43 270.43 270.34 270.405
270.405 270.488 270.27 270.3
270.31 270.38 270.26 270.365
270.365 270.535 270.36 270.45
270.45 270.46 270.37 270.375
270.38 270.42 270.35 270.42
270.415 270.565 270.35 270.46
"""


def _record_bars(text: str, open_utc: datetime) -> pd.DataFrame:
    rows = [tuple(float(v) for v in line.split()) for line in text.strip().splitlines()]
    assert len(rows) == 390
    return _frame(rows, start=open_utc)


def _expected_row(symbol: str, day: str, side: str) -> pd.Series:
    ledger = pd.read_csv(FIXTURES / "trades-2017-2026.csv", comment="#")
    hit = ledger[(ledger.symbol == symbol) & (ledger.day == day) & (ledger.side == side)]
    assert len(hit) == 1
    return hit.iloc[0]


class TestRecordTrades:
    """Map values from the census ledger for the two sessions; expected R from the record."""

    def _check(self, bars, side, trigger, brief_stop, targets, atr, expected):
        s = _side(bars)
        e = rules.entry_confirmed_close(s, side, trigger=trigger)
        assert e.status == "entered"
        assert e.entry_min == int(expected.entry_min)
        assert e.fill == pytest.approx(float(expected.fill), abs=1e-9)
        st = rules.stop_structural(side, fill=e.fill, brief_stop=brief_stop, atr=atr)
        assert st.stop == pytest.approx(float(expected.stop), abs=1e-9)
        out = {}
        for rule, col in (("t1-or-loss-v1", "exit_t1_or_loss_r"), ("ratchet-v1", "ratchet_r"), ("hold-v1", "hold_r")):
            x = rules.EXIT_RULES[rule](s, side, fill_bar=e.fill_bar, fill=e.fill, stop=st.stop, targets=targets)
            assert x.r == pytest.approx(float(expected[col]), abs=0.001), rule
            out[rule] = x
        assert out["hold-v1"].max_rung == int(expected.max_rung)
        return out

    def test_spy_2026_10_05_call(self):
        # Census map, SPY 2026-10-05: CALL trigger 769.9312, stop 767.9592, targets
        # PDH 772.65, PMH 775.14, PQH 779.37; ATR 6.762576584063092. 09:30 ET = 13:30 UTC (EDT).
        bars = _record_bars(SPY_2026_10_05, datetime(2026, 10, 5, 13, 30, tzinfo=timezone.utc))
        expected = _expected_row("SPY", "2026-10-05", "CALL")
        assert expected.T1 == pytest.approx(772.65)
        out = self._check(bars, "CALL", 769.9312, 767.9592, [772.65, 775.14, 779.37], 6.762576584063092, expected)
        assert out["t1-or-loss-v1"].exit_reason == "target"
        assert out["ratchet-v1"].exit_reason == "close" and out["hold-v1"].exit_reason == "close"
        assert out["ratchet-v1"].r == pytest.approx(1.443255, abs=0.001)

    def test_iwm_2026_10_16_put(self):
        # Census map, IWM 2026-10-16: PUT trigger 275.08, stop 276.4, targets PDL 270.85;
        # ATR 3.6891469811762954. 09:30 ET = 13:30 UTC (EDT).
        bars = _record_bars(IWM_2026_10_16, datetime(2026, 10, 16, 13, 30, tzinfo=timezone.utc))
        expected = _expected_row("IWM", "2026-10-16", "PUT")
        assert expected.T1 == pytest.approx(270.85)
        out = self._check(bars, "PUT", 275.08, 276.4, [270.85], 3.6891469811762954, expected)
        assert out["t1-or-loss-v1"].exit_reason == "target"
        assert out["ratchet-v1"].r == pytest.approx(2.933775, abs=0.001)
        assert out["hold-v1"].r == pytest.approx(2.933775, abs=0.001)


# ─── 5. Touch source ──────────────────────────────────────────────────────

def test_touch_source(tmp_path):
    """The rules read touch_high and touch_low only; the command fills them from the stored high
    and low under --touch raw and records the source and the flagged bar-side count (0 under
    raw) on every row. The clean-bar source is the variants spec's: touch-extremes-v1, read from
    lib.bar_prints.touch_extremes and from nowhere else (its tests are in
    tests/scripts/test_level_study_trades.py)."""
    source = (REPO / "lib" / "playbook_rules.py").read_text()
    tree = ast.parse(source)
    offenders = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for sub in ast.walk(node):
                if isinstance(sub, ast.Attribute) and sub.attr in ("high", "low"):
                    offenders.append((node.name, sub.lineno, f".{sub.attr}"))
                if isinstance(sub, ast.Constant) and sub.value in ("high", "low"):
                    offenders.append((node.name, sub.lineno, repr(sub.value)))
                if isinstance(sub, ast.Name) and sub.id in ("high", "low"):
                    offenders.append((node.name, sub.lineno, sub.id))
    assert offenders == [], offenders
    assert "touch_high" in source and "touch_low" in source

    from scripts.analysis.level_study import trades

    bars = pd.read_parquet(FIXTURES / "bars" / "IWM-2026-11.parquet")
    raw, raw_flagged = trades.touch_columns(bars, "raw")
    assert raw["touch_high"].equals(bars["high"]) and raw["touch_low"].equals(bars["low"])
    assert raw_flagged == 0
    assert trades.TOUCH_SOURCES == ("raw", "touch-extremes-v1")
    for other in ("touch-extremes", "clipped"):
        with pytest.raises(ValueError):
            trades.touch_columns(bars, other)

    # The command's one clean-bar helper is lib.bar_prints.touch_extremes: it imports nothing else
    # from that module but the rule's version, and judges no bar itself.
    command = ast.parse((REPO / "scripts" / "analysis" / "level_study" / "trades.py").read_text())
    imported = sorted(a.name for n in ast.walk(command) if isinstance(n, ast.ImportFrom)
                      and "bar_prints" in (n.module or "") for a in n.names)
    assert imported == ["TOUCH_RULE_VERSION", "touch_extremes"], imported
    reaches = [n.lineno for n in ast.walk(command)
               if (isinstance(n, ast.Import) and any("bar_prints" in a.name for a in n.names))
               or (isinstance(n, (ast.Attribute, ast.Name))
                   and getattr(n, "attr", getattr(n, "id", None)) in ("isolated_prints", "print_geometry"))]
    assert reaches == [], reaches

    common = ["--maps", str(FIXTURES / "maps"), "--bars-dir", str(FIXTURES / "bars"),
              "--entry", "confirmed-close-v1", "--filter", "day-type-v1", "--stop", "structural-v1",
              "--exits", "t1-or-loss-v1,ratchet-v1,hold-v1"]
    with pytest.raises(SystemExit):
        trades.main(common + ["--touch", "touch-extremes", "--out", str(tmp_path / "ext")])
    assert not (tmp_path / "ext").exists()
    assert trades.main(common + ["--touch", "raw", "--out", str(tmp_path / "raw")]) == 0
    ledger = pd.read_csv(tmp_path / "raw" / "trades.csv")
    assert len(ledger) == 2
    assert list(ledger["touch_source"].unique()) == ["raw"]
    assert list(ledger["touch_flagged"].unique()) == [0]


# ─── 6. Import-only ───────────────────────────────────────────────────────

# The squash commit of #2180 (the level study rules) on main.
RULES_PR_COMMIT = "92aebe352cdc3ad613154bc5a1f8d2b9dc80cc87"


def test_rules_module_is_import_only():
    """No production module reads the rules; the resolver's tests are main's."""
    production = sorted((REPO / "gcp").glob("*.py")) + [
        REPO / "scripts" / "replay_signal_monitor.py", REPO / "lib" / "strat_levels.py"]
    readers = [p.relative_to(REPO).as_posix() for p in production if "playbook_rules" in p.read_text()]
    assert readers == [], readers
    assert "gcp" not in (REPO / "lib" / "playbook_rules.py").read_text().split("import")[0]
    for name in ("premarket_playbook_resolver", "signal_monitor", "signal_monitor_eod_resolver"):
        assert "playbook_rules" not in (REPO / "gcp" / f"{name}.py").read_text()
    # The PR's own diff (spec done_when items 6 and 10): the commit #2180 landed
    # as on main, so a later change to these files under its own spec is not
    # read as this PR's.
    diff = subprocess.run(
        ["git", "diff", "--quiet", f"{RULES_PR_COMMIT}^", RULES_PR_COMMIT, "--",
         "tests/gcp/test_premarket_playbook_resolver.py",
         "gcp/premarket_playbook_resolver.py", "gcp/signal_monitor.py", "gcp/signal_monitor_eod_resolver.py",
         "scripts/replay_signal_monitor.py", "lib/strat_levels.py"],
        cwd=REPO, capture_output=True, text=True)
    if diff.returncode not in (0, 1):
        pytest.skip(f"the rules PR's commit is not readable in this clone: {diff.stderr.strip()}")
    assert diff.returncode == 0, "a file the spec keeps unchanged is in the diff"
