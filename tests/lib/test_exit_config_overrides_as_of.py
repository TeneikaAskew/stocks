"""Exit-config overrides as of a date (FEAT-SIGNAL-001 replayable signal exits,
done_when item 5).

Spec: docs/superpowers/specs/2026-12-02-feat-signal-001-replayable-signal-exits.md
(Design 5). ``set_as_of(day)`` makes every getter answer from the row with the
latest calibration_date at or before ``day``, aged against ``day``;
``set_as_of(None)`` restores today's behaviour. The module reads each ticker's
rows once a process. Only the replay sets it.

No database: Cloud SQL is "configured", ``gcp.database.get_engine`` returns a
recording engine, and ``pandas.read_sql`` is that engine's read.
"""
from __future__ import annotations

import ast
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest

from gcp import database
from lib.config import ExitConfig, SignalConfig
from lib.strategies import exit_config_overrides as eco

REPO = Path(__file__).resolve().parents[2]
DEFAULTS = ExitConfig()

# The seeded rows of 2026-05-08, the only ones SPY, QQQ and IWM have (spec,
# Problem 4): live SPY CALL alerts carry 0.184% and 25 minutes through
# 2026-11-02, PUTs 0.202% and 25.
MAY_8 = date(2026, 5, 8)


def _row(calibration_date, **changes) -> dict:
    row = {
        "calibration_date": calibration_date,
        "call_target": 0.00184, "put_target": 0.00202,
        "call_stop": 0.00075, "put_stop": 0.00075,
        "call_time_stop": 25, "put_time_stop": 25,
        "consecutive_periods": 3,
        "disabled_conditions": None, "disabled_directions": None,
        "blue_sky_atr_offset": 0.15, "notes": "seed",
    }
    row.update(changes)
    return row


class RecordingEngine:
    """Answers the module's one statement from ``rows`` and counts the reads."""

    def __init__(self, rows: dict[str, list[dict]]):
        self.rows = rows
        self.queries: list[tuple[str, dict]] = []
        self.fail_with: Exception | None = None

    def read(self, sql, engine, params=None):
        assert engine is self, "the module must read through gcp.database.get_engine()"
        self.queries.append((str(sql), dict(params or {})))
        if self.fail_with is not None:
            raise self.fail_with
        rows = sorted(self.rows.get(params["ticker"], []),
                      key=lambda r: r["calibration_date"], reverse=True)
        if "LIMIT 1" in str(sql).upper():
            rows = rows[:1]
        return pd.DataFrame(rows)

    def count(self, ticker: str) -> int:
        return sum(1 for _sql, params in self.queries if params.get("ticker") == ticker)


@pytest.fixture
def engine(monkeypatch):
    recording = RecordingEngine({"SPY": [_row(MAY_8)]})
    monkeypatch.setattr(database, "is_cloud_sql_configured", lambda: True)
    monkeypatch.setattr(database, "get_engine", lambda: recording)
    monkeypatch.setattr(pd, "read_sql", recording.read)
    eco.set_as_of(None)
    eco._latest_overrides.cache_clear()
    yield recording
    eco.set_as_of(None)
    eco._latest_overrides.cache_clear()


def _today_is(monkeypatch, day: date) -> None:
    monkeypatch.setattr(eco, "market_today", lambda: day)


# ── the spec's two dates ──────────────────────────────────────────────


def test_the_may_row_is_in_force_on_october_15_and_past_its_age_on_november_10(engine):
    assert eco._STALE_DAYS == 180

    eco.set_as_of(date(2026, 10, 15))               # 160 days after the row
    assert eco.get_call_target("SPY") == 0.00184
    assert eco.get_call_time_stop("SPY") == 25
    assert eco.get_put_target("SPY") == 0.00202
    assert eco.get_put_time_stop("SPY") == 25

    eco.set_as_of(date(2026, 11, 10))               # 186 days after it
    assert eco.get_call_target("SPY") == DEFAULTS.call_target == 0.0030
    assert eco.get_call_time_stop("SPY") == DEFAULTS.call_time_stop == 30
    assert eco.get_put_target("SPY") == DEFAULTS.put_target == 0.0038
    assert eco.get_put_time_stop("SPY") == DEFAULTS.put_time_stop == 35


def test_the_row_ages_against_the_as_of_date_not_today(engine, monkeypatch):
    _today_is(monkeypatch, date(2026, 12, 10))      # the row is 216 days old today
    assert eco.get_call_target("SPY") == DEFAULTS.call_target

    eco.set_as_of(MAY_8 + timedelta(days=180))      # the last day in force
    assert eco.get_call_target("SPY") == 0.00184
    eco.set_as_of(MAY_8 + timedelta(days=181))
    assert eco.get_call_target("SPY") == DEFAULTS.call_target

    # And the other way: a row in force today is not read into a session
    # before it existed. (Today's answer is resolved once a process, as on
    # main, so the new "today" needs the cache cleared.)
    _today_is(monkeypatch, date(2026, 6, 1))
    eco._latest_overrides.cache_clear()
    eco.set_as_of(None)
    assert eco.get_call_target("SPY") == 0.00184
    eco.set_as_of(MAY_8 - timedelta(days=1))
    assert eco.get_call_target("SPY") == DEFAULTS.call_target


def test_the_row_in_force_is_the_latest_at_or_before_the_date(engine, monkeypatch):
    engine.rows["QQQ"] = [
        _row(date(2026, 5, 8), call_target=0.0011, call_time_stop=21),
        _row(date(2026, 8, 3), call_target=0.0022, call_time_stop=22),
        _row(date(2026, 11, 16), call_target=0.0033, call_time_stop=23),
    ]
    expected = {
        date(2026, 5, 7): (DEFAULTS.call_target, DEFAULTS.call_time_stop),      # before any row
        date(2026, 5, 8): (0.0011, 21),                                         # on a row's date
        date(2026, 8, 2): (0.0011, 21),
        date(2026, 8, 3): (0.0022, 22),
        date(2026, 11, 15): (0.0022, 22),
        date(2026, 11, 16): (0.0033, 23),
        date(2027, 5, 15): (0.0033, 23),                                        # 180 days on
        date(2027, 5, 16): (DEFAULTS.call_target, DEFAULTS.call_time_stop),     # 181
    }
    for day, terms in expected.items():
        eco.set_as_of(day)
        assert (eco.get_call_target("QQQ"), eco.get_call_time_stop("QQQ")) == terms, day


def test_every_getter_answers_from_the_row_in_force(engine):
    engine.rows["IWM"] = [
        _row(date(2026, 5, 8), call_target=0.001, put_target=0.002, call_stop=0.0003,
             put_stop=0.0004, call_time_stop=11, put_time_stop=12, consecutive_periods=4,
             disabled_directions=["PUT"], blue_sky_atr_offset=0.15),
        _row(date(2026, 9, 1), call_target=0.005, put_target=0.006, call_stop=0.0007,
             put_stop=0.0008, call_time_stop=41, put_time_stop=42, consecutive_periods=6,
             disabled_directions=["CALL"], blue_sky_atr_offset=0.25),
    ]

    def read() -> tuple:
        return (eco.get_call_target("IWM"), eco.get_put_target("IWM"),
                eco.get_call_stop("IWM"), eco.get_put_stop("IWM"),
                eco.get_call_time_stop("IWM"), eco.get_put_time_stop("IWM"),
                eco.get_consecutive_periods("IWM"), eco.get_disabled_directions("IWM"),
                eco.get_blue_sky_atr_offset("IWM"),
                eco.get_resolution_tier("IWM", "call_target"),
                (eco._latest_overrides("IWM") or {}).get("calibration_date"))

    eco.set_as_of(date(2026, 8, 31))
    assert read() == (0.001, 0.002, 0.0003, 0.0004, 11, 12, 4, {"PUT"}, 0.15, "A",
                      date(2026, 5, 8))
    eco.set_as_of(date(2026, 9, 1))
    assert read() == (0.005, 0.006, 0.0007, 0.0008, 41, 42, 6, {"CALL"}, 0.25, "A",
                      date(2026, 9, 1))
    eco.set_as_of(date(2026, 5, 1))                 # before any row
    assert read() == (DEFAULTS.call_target, DEFAULTS.put_target, DEFAULTS.call_stop,
                      DEFAULTS.put_stop, DEFAULTS.call_time_stop, DEFAULTS.put_time_stop,
                      SignalConfig().consecutive_periods, set(), None, "B", None)
    assert eco._latest_overrides("IWM") is None


def test_a_null_knob_in_the_row_in_force_is_the_default_whatever_other_rows_hold(engine, monkeypatch):
    """One read now holds every row of the ticker, so a column that is NULL in
    the row in force and set in another row comes back as NaN (a number
    column) or None (a JSON one) beside the other row's value. Neither is read
    as that other row's value, and neither as 0: the knob falls to its
    default, and a NULL disabled_directions disables nothing."""
    engine.rows["QQQ"] = [
        _row(date(2026, 5, 8), call_target=0.0011, call_time_stop=21, consecutive_periods=5,
             blue_sky_atr_offset=0.20, disabled_directions=["PUT"]),
        _row(date(2026, 8, 3), call_target=None, call_time_stop=None, consecutive_periods=None,
             blue_sky_atr_offset=None, disabled_directions=None, put_target=0.0044),
    ]

    def read() -> tuple:
        return (eco.get_call_target("QQQ"), eco.get_call_time_stop("QQQ"),
                eco.get_consecutive_periods("QQQ"), eco.get_blue_sky_atr_offset("QQQ"),
                eco.get_disabled_directions("QQQ"), eco.get_put_target("QQQ"),
                eco.get_resolution_tier("QQQ", "call_target"),
                eco.get_resolution_tier("QQQ", "put_target"))

    newer = (DEFAULTS.call_target, DEFAULTS.call_time_stop, SignalConfig().consecutive_periods,
             None, set(), 0.0044, "B", "A")
    eco.set_as_of(date(2026, 8, 3))
    assert read() == newer
    eco.set_as_of(date(2026, 8, 2))                 # the older row, whole
    assert read() == (0.0011, 21, 5, 0.20, {"PUT"}, 0.00202, "A", "A")
    # Unset, the newest row is the one in force, as on main.
    _today_is(monkeypatch, date(2026, 8, 10))
    eco.set_as_of(None)
    assert read() == newer


# ── set_as_of(None) is today's behaviour ──────────────────────────────


def test_unset_every_answer_is_todays(engine, monkeypatch):
    """Unset, the newest row is aged against market_today(), as on main."""
    engine.rows["SPY"] = [_row(MAY_8), _row(date(2026, 11, 16), call_target=0.0033)]
    _today_is(monkeypatch, date(2026, 12, 10))
    assert eco.get_call_target("SPY") == 0.0033

    eco.set_as_of(date(2026, 10, 15))
    assert eco.get_call_target("SPY") == 0.00184
    eco.set_as_of(None)
    assert eco.get_call_target("SPY") == 0.0033


def test_unset_the_newest_row_is_taken_whatever_its_date(engine, monkeypatch):
    """Main takes ORDER BY calibration_date DESC LIMIT 1 with no date bound;
    unset, so does this (a row a sweep stamped later than the reader's
    market_today() is still the newest row)."""
    engine.rows["SPY"] = [_row(MAY_8), _row(date(2026, 12, 11), call_target=0.0044)]
    _today_is(monkeypatch, date(2026, 12, 10))
    assert eco.get_call_target("SPY") == 0.0044


def test_set_as_of_takes_a_date_or_none_and_nothing_else(engine):
    for wrong in ("2026-10-15", datetime(2026, 10, 15, 9, 30), pd.Timestamp("2026-10-15"), 20261015):
        with pytest.raises(TypeError):
            eco.set_as_of(wrong)
    eco.set_as_of(date(2026, 10, 15))
    assert eco.as_of() == date(2026, 10, 15)
    eco.set_as_of(None)
    assert eco.as_of() is None


# ── one query a ticker a process ──────────────────────────────────────


def test_each_tickers_rows_are_read_once_a_process(engine):
    engine.rows["QQQ"] = [_row(MAY_8, call_target=0.0019)]
    for day in (date(2026, 5, 8), date(2026, 7, 1), date(2026, 10, 15), date(2026, 11, 10), None):
        eco.set_as_of(day)
        for ticker in ("SPY", "QQQ"):
            eco.get_call_target(ticker)
            eco.get_put_time_stop(ticker)
            eco.get_consecutive_periods(ticker)
            eco.get_disabled_directions(ticker)
    assert (engine.count("SPY"), engine.count("QQQ")) == (1, 1)
    assert len(engine.queries) == 2
    for sql, params in engine.queries:
        assert "FROM exit_config_overrides" in sql and "WHERE ticker = :ticker" in sql
        assert "LIMIT" not in sql.upper(), "one read must hold every dated row of the ticker"
        assert set(params) == {"ticker"}


def test_a_ticker_with_no_row_is_read_once_too(engine):
    for day in (date(2026, 7, 1), date(2026, 10, 15)):
        eco.set_as_of(day)
        assert eco.get_call_target("XYZ") == DEFAULTS.call_target
        assert eco.get_disabled_directions("XYZ") == set()
    assert engine.count("XYZ") == 1


def test_cache_clear_makes_the_next_read_query_again(engine):
    eco.get_call_target("SPY")
    eco._latest_overrides.cache_clear()
    engine.rows["SPY"] = [_row(date.today(), call_target=0.0077)]
    assert eco.get_call_target("SPY") == 0.0077
    assert engine.count("SPY") == 2


# ── a failed read ─────────────────────────────────────────────────────


@pytest.mark.parametrize("day", [None, date(2026, 10, 15)])
def test_a_failed_read_raises_overrides_unavailable(engine, day):
    engine.fail_with = RuntimeError("connection lost")
    eco.set_as_of(day)
    with pytest.raises(eco.OverridesUnavailable):
        eco._latest_overrides("SPY")
    # The kill switch fails closed; the exit-target getters degrade to Tier-B.
    with pytest.raises(eco.OverridesUnavailable):
        eco.get_disabled_directions("SPY")
    assert eco.get_call_target("SPY") == DEFAULTS.call_target
    # A failure is not cached: the next bar asks again, and a read that then
    # succeeds is the answer.
    asked = engine.count("SPY")
    engine.fail_with = None
    eco.set_as_of(date(2026, 10, 15))
    assert eco.get_call_target("SPY") == 0.00184
    assert engine.count("SPY") == asked + 1


def test_without_cloud_sql_there_is_no_row_and_no_query(engine, monkeypatch):
    monkeypatch.setattr(database, "is_cloud_sql_configured", lambda: False)
    eco.set_as_of(date(2026, 10, 15))
    assert eco._latest_overrides("SPY") is None
    assert eco.get_call_target("SPY") == DEFAULTS.call_target
    assert engine.queries == []


# ── only the replay sets it ───────────────────────────────────────────


def test_nothing_on_the_live_path_calls_set_as_of():
    """The live monitor, the brief, the insight and the API never set the
    date: it is module state, and only scripts/replay_signal_monitor.py,
    which clears it in a finally, may touch it."""
    callers = []
    for top in ("lib", "gcp", "platform", "scripts"):
        for path in sorted((REPO / top).rglob("*.py")):
            rel = path.relative_to(REPO).as_posix()
            if rel == "lib/strategies/exit_config_overrides.py":
                continue
            source = path.read_text()
            if "set_as_of" not in source:
                continue
            tree = ast.parse(source)
            if any(isinstance(n, (ast.Attribute, ast.Name))
                   and (getattr(n, "attr", None) == "set_as_of" or getattr(n, "id", None) == "set_as_of")
                   for n in ast.walk(tree)):
                callers.append(rel)
    assert set(callers) <= {"scripts/replay_signal_monitor.py"}, callers
