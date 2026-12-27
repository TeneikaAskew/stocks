"""lib.signal_exits: the one exit policy of the signal monitor, the EOD
resolver and the replay (FEAT-SIGNAL-001 replayable signal exits, done_when
item 1).

Spec: docs/superpowers/specs/2026-12-02-feat-signal-001-replayable-signal-exits.md
(Design 1). The monitor's rules as they stand on main are the reference:
target, then time stop, then RSI extreme in 'target_stop' mode; the horizon
alone in 'fixed_horizon' mode. A missing RSI never exits and is never read
as 0; a real RSI of 0.0 exits a PUT.
"""
from __future__ import annotations

import ast
import math
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest

from lib.config import ExitConfig
from lib.signal_exits import EOD_CLOSE_REACH, eod_close, exit_reason, exit_return_pct

REPO = Path(__file__).resolve().parents[2]


def _cfg(**changes) -> ExitConfig:
    cfg = ExitConfig()
    for name, value in changes.items():
        setattr(cfg, name, value)
    return cfg


def _reason(direction, price, *, rsi=50.0, elapsed=5.0, target, time_stop=30, cfg=None):
    return exit_reason(direction, price, rsi, elapsed, target, time_stop, cfg or _cfg())


# ── target_stop mode ──────────────────────────────────────────────────


def test_the_shipped_modes_are_target_stop():
    cfg = ExitConfig()
    assert (cfg.call_exit_mode, cfg.put_exit_mode) == ('target_stop', 'target_stop')
    assert (cfg.call_rsi_exit, cfg.put_rsi_exit) == (80.0, 20.0)


@pytest.mark.parametrize("price, expected", [
    (101.0, 'target_hit'),      # above the target
    (100.5, 'target_hit'),      # exactly at it
    (100.49, None),             # a cent short
])
def test_a_call_exits_at_or_above_its_target(price, expected):
    assert _reason('CALL', price, target=100.5) == expected


@pytest.mark.parametrize("price, expected", [
    (99.0, 'target_hit'),
    (99.5, 'target_hit'),
    (99.51, None),
])
def test_a_put_exits_at_or_below_its_target(price, expected):
    assert _reason('PUT', price, target=99.5) == expected


@pytest.mark.parametrize("direction, price, target", [('CALL', 100.0, 101.0), ('PUT', 100.0, 99.0)])
@pytest.mark.parametrize("elapsed, expected", [(29.99, None), (30.0, 'time_stop'), (45.0, 'time_stop')])
def test_the_time_stop_is_at_or_past_its_minutes(direction, price, target, elapsed, expected):
    assert _reason(direction, price, elapsed=elapsed, target=target, time_stop=30) == expected


@pytest.mark.parametrize("rsi, expected", [(79.99, None), (80.0, 'rsi_extreme'), (95.0, 'rsi_extreme')])
def test_a_call_exits_on_an_rsi_at_or_above_the_call_threshold(rsi, expected):
    assert _reason('CALL', 100.0, rsi=rsi, target=101.0) == expected


@pytest.mark.parametrize("rsi, expected", [(20.01, None), (20.0, 'rsi_extreme'), (5.0, 'rsi_extreme')])
def test_a_put_exits_on_an_rsi_at_or_below_the_put_threshold(rsi, expected):
    assert _reason('PUT', 100.0, rsi=rsi, target=99.0) == expected


def test_a_real_rsi_of_zero_exits_a_put():
    """Fourteen losing bars: the most extreme reading a PUT can have."""
    assert _reason('PUT', 100.0, rsi=0.0, target=99.0) == 'rsi_extreme'


@pytest.mark.parametrize("direction, target", [('CALL', 101.0), ('PUT', 99.0)])
@pytest.mark.parametrize("missing", [None, float('nan'), math.nan, pd.NA, pd.NaT])
def test_a_missing_rsi_never_exits_and_is_never_read_as_zero(direction, target, missing):
    assert _reason(direction, 100.0, rsi=missing, target=target) is None


def test_a_low_rsi_does_not_exit_a_call_and_a_high_one_does_not_exit_a_put():
    assert _reason('CALL', 100.0, rsi=5.0, target=101.0) is None
    assert _reason('PUT', 100.0, rsi=95.0, target=99.0) is None


def test_precedence_is_target_then_time_stop_then_rsi():
    # All three true on one bar.
    assert _reason('CALL', 102.0, rsi=90.0, elapsed=40.0, target=101.0) == 'target_hit'
    assert _reason('PUT', 98.0, rsi=5.0, elapsed=40.0, target=99.0) == 'target_hit'
    # Time stop and RSI true, target not.
    assert _reason('CALL', 100.0, rsi=90.0, elapsed=40.0, target=101.0) == 'time_stop'
    assert _reason('PUT', 100.0, rsi=5.0, elapsed=40.0, target=99.0) == 'time_stop'
    # RSI alone.
    assert _reason('CALL', 100.0, rsi=90.0, elapsed=1.0, target=101.0) == 'rsi_extreme'
    assert _reason('PUT', 100.0, rsi=5.0, elapsed=1.0, target=99.0) == 'rsi_extreme'


def test_the_thresholds_come_from_the_exit_configuration():
    cfg = _cfg(call_rsi_exit=70.0, put_rsi_exit=30.0)
    assert _reason('CALL', 100.0, rsi=75.0, target=101.0, cfg=cfg) == 'rsi_extreme'
    assert _reason('PUT', 100.0, rsi=25.0, target=99.0, cfg=cfg) == 'rsi_extreme'
    assert _reason('CALL', 100.0, rsi=75.0, target=101.0) is None
    assert _reason('PUT', 100.0, rsi=25.0, target=99.0) is None


# ── fixed_horizon mode ────────────────────────────────────────────────


@pytest.mark.parametrize("direction, mode_field, horizon_field", [
    ('CALL', 'call_exit_mode', 'call_fixed_horizon_minutes'),
    ('PUT', 'put_exit_mode', 'put_fixed_horizon_minutes'),
])
def test_fixed_horizon_exits_at_the_horizon_whatever_the_price_and_rsi(
        direction, mode_field, horizon_field):
    cfg = _cfg(**{mode_field: 'fixed_horizon', horizon_field: 30})
    through_target = 200.0 if direction == 'CALL' else 1.0
    extreme_rsi = 99.0 if direction == 'CALL' else 1.0
    for price in (100.0, through_target):
        for rsi in (50.0, extreme_rsi, None, float('nan')):
            before = exit_reason(direction, price, rsi, 29.99, 100.0, 10, cfg)
            at = exit_reason(direction, price, rsi, 30.0, 100.0, 10, cfg)
            after = exit_reason(direction, price, rsi, 55.0, 100.0, 10, cfg)
            assert (before, at, after) == (None, 'fixed_horizon', 'fixed_horizon'), (price, rsi)


def test_the_modes_are_per_direction():
    cfg = _cfg(put_exit_mode='fixed_horizon', put_fixed_horizon_minutes=30)
    # The CALL keeps its target; the PUT holds through its own.
    assert exit_reason('CALL', 101.0, 50.0, 5.0, 101.0, 30, cfg) == 'target_hit'
    assert exit_reason('PUT', 90.0, 50.0, 5.0, 99.0, 30, cfg) is None
    assert exit_reason('PUT', 90.0, 50.0, 30.0, 99.0, 30, cfg) == 'fixed_horizon'


# ── exit_return_pct ───────────────────────────────────────────────────


@pytest.mark.parametrize("direction, entry, exit_, expected", [
    ('CALL', 100.0, 100.30, 0.30),
    ('CALL', 100.0, 99.85, -0.15),
    ('PUT', 100.0, 99.62, 0.38),
    ('PUT', 100.0, 100.20, -0.20),
])
def test_exit_return_pct_is_the_signed_percent(direction, entry, exit_, expected):
    assert exit_return_pct(direction, entry, exit_) == pytest.approx(expected)


@pytest.mark.parametrize("direction", ['CALL', 'PUT'])
@pytest.mark.parametrize("entry, exit_", [(677.63, 679.70), (512.4, 510.05), (243.17, 243.17)])
def test_exit_return_pct_is_the_monitors_number(direction, entry, exit_):
    from gcp.signal_monitor import SignalMonitor
    assert exit_return_pct(direction, entry, exit_) == SignalMonitor._exit_return_pct(
        direction, entry, exit_)


# ── eod_close ─────────────────────────────────────────────────────────

CLOSE = pd.Timestamp('2026-12-01 21:00')        # 16:00 ET as naive UTC


def test_eod_close_exits_at_the_session_close_priced_at_the_last_bar():
    assert eod_close(pd.Timestamp('2026-12-01 20:59'), 681.25, CLOSE) == (CLOSE, 681.25)


def test_eod_close_reaches_five_minutes_back_and_no_further():
    assert EOD_CLOSE_REACH == timedelta(minutes=5)
    assert eod_close(CLOSE - timedelta(minutes=5), 100.0, CLOSE) == (CLOSE, 100.0)
    assert eod_close(CLOSE - timedelta(minutes=5, seconds=1), 100.0, CLOSE) is None
    assert eod_close(CLOSE - timedelta(minutes=6), 100.0, CLOSE) is None


def test_eod_close_is_none_when_there_is_no_bar_before_the_close():
    assert eod_close(None, None, CLOSE) is None
    assert eod_close(pd.NaT, 100.0, CLOSE) is None
    # A bar at or after the close is not a bar before it.
    assert eod_close(CLOSE, 100.0, CLOSE) is None
    assert eod_close(CLOSE + timedelta(minutes=1), 100.0, CLOSE) is None


def test_eod_close_takes_plain_datetimes_too():
    close = datetime(2026, 12, 1, 21, 0)
    assert eod_close(datetime(2026, 12, 1, 20, 58), 99.5, close) == (close, 99.5)


# ── what the module may read ──────────────────────────────────────────


def test_the_module_reads_no_clock_no_database_and_no_bar_high_or_low():
    tree = ast.parse((REPO / 'lib' / 'signal_exits.py').read_text())
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {alias.name.split('.')[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add((node.module or '').split('.')[0])
    assert imported <= {'__future__', 'datetime', 'math', 'typing'}, imported
    names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    names |= {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    assert not names & {'now', 'utcnow', 'today', 'market_today'}, names
    constants = {n.value for n in ast.walk(tree)
                 if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    assert not constants & {'High', 'Low', 'high', 'low'}, constants
