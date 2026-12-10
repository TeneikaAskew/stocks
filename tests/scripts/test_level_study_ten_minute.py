"""Tests for the level study's ten-minute command (FEAT-STRAT-001):
scripts/analysis/level_study/ten_minute.py.

The sessions are written by hand in this file. Twenty flat sessions before
the trade days give the minute-of-day volume baseline a value that can be
read off the page: session k (1 to 20) trades 100 * (m + 1) + k shares in
its minute m, so the median over the twenty is 100 * (m + 1) + 10.5. The
trade days share one hand-written path of closes; every bar opens at the
close before it, with a high 0.05 above and a low 0.05 below its body.

The expected readings are worked out here with their own arithmetic (an EMA
recursion, Wilder's averages, a volume-weighted mean), not by calling the
functions the command calls.
"""
from __future__ import annotations

import ast
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from lib.eastern_time import ET
from scripts.analysis.level_study import ten_minute

REPO = Path(__file__).resolve().parents[2]
SYMBOL = "TST"
ATR = 2.0

# The twenty sessions before 2026-03-10 (16 February is a holiday), k = 1 .. 20.
PRIOR = ["2026-02-09", "2026-02-10", "2026-02-11", "2026-02-12", "2026-02-13", "2026-02-17", "2026-02-18",
         "2026-02-19", "2026-02-20", "2026-02-23", "2026-02-24", "2026-02-25", "2026-02-26", "2026-02-27",
         "2026-03-02", "2026-03-03", "2026-03-04", "2026-03-05", "2026-03-06", "2026-03-09"]
D1, D2, D3, D4 = "2026-03-10", "2026-03-11", "2026-03-12", "2026-03-13"
FLAT_DAY = "2026-02-20"     # k = 9: eight sessions before it, too few for a baseline

PREMARKET = [100.0, 100.1, 100.2, 100.1, 100.3, 100.4, 100.3, 100.5, 100.6, 100.5]     # 09:20 .. 09:29
CLOSES = [100.6, 100.8, 100.7, 100.9, 101.2, 101.3, 101.5, 101.4, 101.6, 101.8,       # 09:30 .. 09:39
          101.7, 101.9, 102.0, 101.9, 102.1, 102.2, 102.3, 102.2, 102.4, 102.5]       # 09:40 .. 09:49
VOLUMES = [900, 400, 300, 350, 500, 450, 300, 250, 280, 320, 260, 240, 300, 220, 280, 310, 200, 210, 190, 230]
FIRST_OPEN = 100.5
FILL_BAR = 5            # every fixture trade fills at the 09:35 open, 101.2
FILL = 101.2


def _frame(day: str, first_minute: str, rows) -> pd.DataFrame:
    start = pd.Timestamp(f"{day} {first_minute}", tz=ET)
    ts = [(start + pd.Timedelta(minutes=i)).tz_convert("UTC") for i in range(len(rows))]
    frame = pd.DataFrame(rows, columns=["open", "high", "low", "close", "volume"])
    frame.insert(0, "ts", pd.DatetimeIndex(ts).as_unit("us"))
    return frame


def _path_rows(closes, volumes, first_open, high_at=None):
    rows, previous = [], first_open
    for i, (close, volume) in enumerate(zip(closes, volumes)):
        high = max(previous, close) + 0.05
        if high_at and i in high_at:
            high = high_at[i]
        rows.append((previous, high, min(previous, close) - 0.05, close, volume))
        previous = close
    return rows


def _trade_day(day: str, *, premarket: bool = True, high_at=None) -> pd.DataFrame:
    frames = []
    if premarket:
        frames.append(_frame(day, "09:20", _path_rows(PREMARKET, [50] * 10, 100.0)))
    frames.append(_frame(day, "09:30", _path_rows(CLOSES, VOLUMES, FIRST_OPEN, high_at)))
    return pd.concat(frames, ignore_index=True)


def _flat_day(day: str, k: int) -> pd.DataFrame:
    return _frame(day, "09:30", [(100.0, 100.0, 100.0, 100.0, 100 * (m + 1) + k) for m in range(20)])


LEDGER_COLUMNS = ["symbol", "day", "side", "atr", "traded", "skip_reason", "entry_min", "fill", "stop", "T1",
                  "risk_atr", "touch_source", "t1_or_loss_r", "hold_max_rung"]


def _ledger(touch: str = "raw", rows=None) -> pd.DataFrame:
    """A trades ledger with the columns the command reads, written by hand."""
    rows = rows if rows is not None else [
        # day, side, traded, reason, entry_min, fill, stop, T1, risk_atr, t1_or_loss_r, hold_max_rung
        (D1, "CALL", True, "", 5, FILL, 100.2, 103.2, 0.5, 1.3, 0),       # A: open at ten minutes
        (D1, "PUT", True, "", 5, FILL, 101.6, 99.0, 0.2, -1.0, 0),        # C: stopped at 09:38
        (D2, "CALL", True, "", 5, FILL, 100.2, 101.6, 0.5, 0.4, 1),       # B: T1 at 09:38
        (D2, "PUT", True, "", 5, FILL, 104.0, 99.0, 1.4, -0.4643, 0),     # E: open
        (D3, "CALL", True, "", 5, FILL, 100.2, 103.2, 0.5, 1.3, 0),       # F: open, no premarket bars
        (D3, "PUT", True, "", 12, 101.9, 104.0, 99.0, 1.05, -0.2857, 0),  # G: seven bars after its fill
        (FLAT_DAY, "CALL", True, "", 5, 100.0, 99.0, 101.0, 0.5, 0.0, 0),  # H: open, eight prior sessions
        (PRIOR[0], "PUT", False, "no_cross", np.nan, np.nan, np.nan, np.nan, np.nan, np.nan, np.nan),
    ]
    frame = pd.DataFrame(
        [(SYMBOL, day, side, ATR, traded, reason, entry_min, fill, stop, t1, risk, touch, r, rung)
         for day, side, traded, reason, entry_min, fill, stop, t1, risk, r, rung in rows],
        columns=LEDGER_COLUMNS)
    return frame


@pytest.fixture(scope="module")
def bars_dir(tmp_path_factory):
    root = tmp_path_factory.mktemp("ten_minute_bars")
    days = [_flat_day(day, k) for k, day in enumerate(PRIOR, start=1)]
    days += [_trade_day(D1), _trade_day(D2), _trade_day(D3, premarket=False),
             _trade_day(D4, high_at={7: 104.0})]         # D4: one print at 104.0 inside the ten bars
    bars = pd.concat(days, ignore_index=True)
    month = bars["ts"].dt.tz_convert(ET).dt.strftime("%Y-%m")
    for name, group in bars.groupby(month):
        group.to_parquet(root / f"{SYMBOL}-{name}.parquet", index=False)
    return root


def _run(bars_dir, out: Path, ledger: pd.DataFrame, touch: str = "raw") -> Path:
    out.mkdir(parents=True, exist_ok=True)
    ledger_path = out.parent / f"{out.name}-trades.csv"
    ledger.to_csv(ledger_path, index=False)
    argv = ["--trades", str(ledger_path), "--bars-dir", str(bars_dir), "--touch", touch, "--out", str(out)]
    assert ten_minute.main(argv) == 0
    return out


@pytest.fixture(scope="module")
def fixture_run(bars_dir, tmp_path_factory):
    return _run(bars_dir, tmp_path_factory.mktemp("ten_minute_run") / "out", _ledger())


def _readings(out: Path) -> pd.DataFrame:
    frame = pd.read_csv(out / "readings.csv", dtype={"day": str})
    return frame.set_index(["day", "side"])


# ─── The readings, by hand ────────────────────────────────────────────────

def _ema(values, span: int) -> float:
    k = 2.0 / (span + 1)
    ema = values[0]
    for value in values[1:]:
        ema = ema + k * (value - ema)
    return ema


def _rsi(values, period: int = 14) -> float:
    """Wilder's averages of the gains and losses, started at zero."""
    gain = loss = 0.0
    for previous, value in zip(values, values[1:]):
        change = value - previous
        gain = (gain * (period - 1) + max(change, 0.0)) / period
        loss = (loss * (period - 1) + max(-change, 0.0)) / period
    return 100.0 - 100.0 / (1.0 + gain / loss)


def _vwap(bars: int) -> float:
    """Volume-weighted typical price, (high + low + close) / 3, of the first *bars* session bars."""
    rows = _path_rows(CLOSES, VOLUMES, FIRST_OPEN)[:bars]
    return sum((h + l + c) / 3 * v for _, h, l, c, v in rows) / sum(v for *_, v in rows)


def _baseline(minutes) -> float:
    return sum(100 * (m + 1) + 10.5 for m in minutes)


def test_readings_of_the_open_call_equal_the_hand_values(fixture_run):
    a = _readings(fixture_run).loc[(D1, "CALL")]
    assert a["fill_bar"] == 5 and not a["resolved_by_10"] and a["touch_source"] == "raw"
    # At the fill bar (09:35), from the closes through 09:34 (last close 101.2).
    assert a["dist_left_entry"] == pytest.approx((103.2 - 101.2) / ATR)            # 1.0 ATR to T1
    assert a["move_since_entry_entry"] == 0.0
    assert np.isnan(a["last5_entry"])               # five closed bars: no close six bars back
    assert np.isnan(a["ema9_20_entry"])             # ten premarket closes and five session closes: under 20
    assert a["rsi14_entry"] == pytest.approx(_rsi(PREMARKET + CLOSES[:5]))         # fifteen closes
    assert a["relvol5_entry"] == pytest.approx((900 + 400 + 300 + 350 + 500) / _baseline(range(0, 5)))
    assert a["relvol5_entry"] == pytest.approx(2450 / 1552.5)
    assert a["vwap_dist_entry"] == pytest.approx((101.2 - _vwap(5)) / ATR)
    # Ten bars later (09:45), from the closes through 09:44 (last close 102.1).
    assert a["dist_left_ten"] == pytest.approx((103.2 - 102.1) / ATR)              # 0.55
    assert a["move_since_entry_ten"] == pytest.approx((102.1 - 101.2) / ATR)       # 0.45
    assert a["last5_ten"] == pytest.approx((102.1 - 101.8) / ATR)                  # 09:44 against 09:39
    closes = PREMARKET + CLOSES[:15]
    assert a["ema9_20_ten"] == pytest.approx((_ema(closes, 9) - _ema(closes, 20)) / ATR)
    assert a["ema9_20_ten"] > 0
    assert a["rsi14_ten"] == pytest.approx(_rsi(closes))
    assert a["relvol5_ten"] == pytest.approx((260 + 240 + 300 + 220 + 280) / _baseline(range(10, 15)))
    assert a["relvol5_ten"] == pytest.approx(1300 / 6552.5)
    assert a["vwap_dist_ten"] == pytest.approx((102.1 - _vwap(15)) / ATR)
    assert a["baseline_sessions"] == 20
    # The warning exit is the 09:45 open, 102.1: (102.1 - 101.2) / (101.2 - 100.2).
    assert a["warning_exit_r"] == pytest.approx(0.9)
    assert a["t1_or_loss_r"] == pytest.approx(1.3) and not a["t1_hit"]


def test_put_readings_are_signed_by_side(fixture_run):
    readings = _readings(fixture_run)
    e = readings.loc[(D2, "PUT")]
    closes = PREMARKET + CLOSES[:15]
    assert e["dist_left_entry"] == pytest.approx((101.2 - 99.0) / ATR)             # 1.1
    assert e["dist_left_ten"] == pytest.approx((102.1 - 99.0) / ATR)               # 1.55: further away
    assert e["move_since_entry_ten"] == pytest.approx(-(102.1 - 101.2) / ATR)
    assert e["last5_ten"] == pytest.approx(-(102.1 - 101.8) / ATR)
    assert e["ema9_20_ten"] == pytest.approx(-(_ema(closes, 9) - _ema(closes, 20)) / ATR)
    assert e["rsi14_ten"] == pytest.approx(100.0 - _rsi(closes))
    assert e["vwap_dist_ten"] == pytest.approx(-(102.1 - _vwap(15)) / ATR)
    # (fill - open at 09:45) / (stop - fill) = (101.2 - 102.1) / 2.8
    assert e["warning_exit_r"] == pytest.approx(-0.9 / 2.8)
    # The baseline is the twenty sessions before 2026-03-11: 10 February to 10 March. The first
    # trade day has replaced 9 February (k = 1). In minutes 0 and 1 its 900 and 400 shares are
    # the largest of the twenty, so the median is 100 * (m + 1) + 11.5; in minutes 2 to 4 its
    # 300, 350 and 500 are the smallest, and the median is 100 * (m + 1) + 10.5 as before.
    assert e["relvol5_entry"] == pytest.approx(2450 / (111.5 + 211.5 + 310.5 + 410.5 + 510.5))
    assert e["relvol5_ten"] == pytest.approx(1300 / 6552.5)
    assert bool(e["warned"]) is True               # EMA spread below zero and RSI below 50, for a PUT
    assert bool(readings.loc[(D1, "CALL"), "warned"]) is False


def test_resolved_by_ten_is_read_on_the_ten_bars_from_the_fill_bar(fixture_run):
    readings = _readings(fixture_run)
    # C: a PUT with its stop at 101.6; the 09:38 bar's high is 101.65.
    c = readings.loc[(D1, "PUT")]
    assert c["resolved_by_10"] and c["resolved_reason"] == "stop" and c["stop_by_10"] and not c["t1_by_10"]
    # B: a CALL with T1 at 101.6, touched by the same 09:38 high.
    b = readings.loc[(D2, "CALL")]
    assert b["resolved_by_10"] and b["resolved_reason"] == "T1" and b["t1_by_10"] and not b["stop_by_10"]
    assert bool(b["t1_hit"]) is True
    for key in ((D1, "CALL"), (D2, "PUT"), (D3, "CALL"), (FLAT_DAY, "CALL")):
        assert not readings.loc[key, "resolved_by_10"], key
        assert pd.isna(readings.loc[key, "resolved_reason"])
    # A resolved row still carries its readings: they are written, and counted nowhere.
    assert c["dist_left_ten"] == pytest.approx((102.1 - 99.0) / ATR)


def test_a_reading_whose_inputs_are_short_is_nan(fixture_run):
    readings = _readings(fixture_run)
    # F: no premarket bar that day. Five closes at the fill bar, fifteen at ten minutes.
    f = readings.loc[(D3, "CALL")]
    assert np.isnan(f["rsi14_entry"]) and np.isnan(f["ema9_20_entry"]) and np.isnan(f["ema9_20_ten"])
    assert f["rsi14_ten"] == pytest.approx(_rsi(CLOSES[:15]))
    assert pd.isna(f["warned"])                    # no EMA spread: the warning cannot be read
    # H: eight sessions before it. No baseline, so no relative volume, at either bar.
    h = readings.loc[(FLAT_DAY, "CALL")]
    assert h["baseline_sessions"] == 8
    assert np.isnan(h["relvol5_entry"]) and np.isnan(h["relvol5_ten"])
    assert h["dist_left_entry"] == pytest.approx(0.5) and h["move_since_entry_ten"] == 0.0
    # G: seven bars after its fill bar. No row.
    assert (D3, "PUT") not in readings.index
    assert len(readings) == 6


def test_rsi_of_closes_that_never_changed_is_nan(fixture_run):
    """H's session trades at 100.0 on every bar and has no premarket bar, so the ten-minute bar
    reads fifteen closes with no change between them. The averages of the gains and of the losses
    are both zero and their ratio does not exist; calculate_rsi fills that with 50. The reading is
    unavailable, not neutral."""
    h = _readings(fixture_run).loc[(FLAT_DAY, "CALL")]
    assert np.isnan(h["rsi14_entry"])              # five closes: short
    assert np.isnan(h["rsi14_ten"])                # fifteen closes, none of them a change
    assert h["vwap_dist_ten"] == 0.0               # a measured zero stays a zero: the close is the VWAP


def test_a_row_needs_ten_session_bars_after_its_fill_bar(bars_dir, tmp_path):
    """The session has twenty bars, 09:30 to 09:49. A fill on the 09:39 bar has ten bars after it
    and is read, its ten-minute bar being the last one; a fill on the 09:40 bar has nine and has no
    row. It is counted, not read on fewer bars."""
    rows = [
        (D1, "CALL", True, "", 9, 101.6, 100.2, 110.0, 0.7, 0.1, 0),      # the 09:39 bar opens at 101.6
        (D2, "CALL", True, "", 10, 101.8, 100.2, 110.0, 0.8, 0.1, 0),     # the 09:40 bar opens at 101.8
    ]
    out = _run(bars_dir, tmp_path / "out", _ledger("raw", rows))
    readings = _readings(out)
    assert list(readings.index) == [(D1, "CALL")]
    row = readings.loc[(D1, "CALL")]
    assert row["fill_bar"] == 9 and not row["resolved_by_10"]
    # Read at the 09:49 bar from the closes through 09:48 (102.4); the warning exit is its open.
    assert row["dist_left_ten"] == pytest.approx((110.0 - 102.4) / ATR)
    assert row["warning_exit_r"] == pytest.approx((102.4 - 101.6) / (101.6 - 100.2))
    counts = json.loads((out / "summary.json").read_text())["counts"]
    assert (counts["traded_rows"], counts["read"], counts["without_ten_bars"]) == (2, 1, 1)


def test_the_ten_bars_run_from_the_fill_bar_to_the_ninth_after_it(bars_dir, tmp_path):
    """Both trades fill on the 09:35 bar. The highs first reach 102.15 on the 09:44 bar (the fill
    bar plus nine) and 102.25 on the 09:45 bar (plus ten). A T1 the 09:44 bar touches resolved the
    trade inside the ten bars; a T1 first touched at 09:45 did not, and that trade is still open."""
    rows = [
        (D1, "CALL", True, "", 5, FILL, 100.2, 102.12, 0.5, 0.92, 1),
        (D2, "CALL", True, "", 5, FILL, 100.2, 102.2, 0.5, 1.0, 1),
    ]
    readings = _readings(_run(bars_dir, tmp_path / "out", _ledger("raw", rows)))
    inside, outside = readings.loc[(D1, "CALL")], readings.loc[(D2, "CALL")]
    assert inside["resolved_by_10"] and inside["resolved_reason"] == "T1" and inside["t1_by_10"]
    assert not outside["resolved_by_10"] and not outside["t1_by_10"] and not outside["stop_by_10"]
    assert bool(outside["t1_hit"]) is True          # it reached T1 later: an open row that hit


def test_indicators_come_from_lib_indicators():
    """RSI, EMA, VWAP and the minute-of-day volume baseline are lib.indicators' functions, and
    by AST the command computes none of the four itself: it calls each one and holds no rolling,
    exponential, cumulative or median computation of its own."""
    source = (REPO / "scripts" / "analysis" / "level_study" / "ten_minute.py").read_text()
    tree = ast.parse(source)
    needed = {"calculate_rsi", "calculate_ema", "calculate_vwap", "minute_of_day_volume_baseline"}
    imported = {alias.name for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
                and node.module == "lib.indicators" for alias in node.names}
    assert needed <= imported, needed - imported
    called, attributes = set(), set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                called.add(node.func.id)
            elif isinstance(node.func, ast.Attribute):
                attributes.add(node.func.attr)
    assert needed <= called, needed - called
    forbidden = {"ewm", "rolling", "expanding", "median", "nanmedian", "cumsum", "cumprod", "diff",
                 "pct_change", "wilder_moving_average"}
    assert not (attributes | called) & forbidden, (attributes | called) & forbidden
    defined = {node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)}
    assert not defined & needed


def test_touch_extremes_source_does_not_resolve_on_a_flagged_print(bars_dir, tmp_path):
    """D4's 09:37 high is 104.0, one print 2.5 above its minute. On the stored highs it touches
    the 103.2 T1 inside the ten bars; under touch-extremes-v1 the bar's touch_high is its 101.5
    open and the trade is still open at ten minutes."""
    row = [(D4, "CALL", True, "", 5, FILL, 100.2, 103.2, 0.5, 1.3, 1)]
    raw = _readings(_run(bars_dir, tmp_path / "raw", _ledger("raw", row)))
    assert raw.loc[(D4, "CALL"), "resolved_reason"] == "T1" and raw.loc[(D4, "CALL"), "touch_flagged"] == 0
    clean = _readings(_run(bars_dir, tmp_path / "clean", _ledger("touch-extremes-v1", row), "touch-extremes-v1"))
    assert not clean.loc[(D4, "CALL"), "resolved_by_10"] and clean.loc[(D4, "CALL"), "touch_flagged"] == 1
    assert clean.loc[(D4, "CALL"), "touch_source"] == "touch-extremes-v1"


def test_a_ledger_that_does_not_match_the_run_is_refused(bars_dir, tmp_path):
    with pytest.raises(ValueError, match="touch"):       # built on raw bars, read on clean ones
        _run(bars_dir, tmp_path / "a", _ledger("raw"), "touch-extremes-v1")
    wrong_fill = [(D1, "CALL", True, "", 5, 101.25, 100.2, 103.2, 0.5, 1.3, 0)]
    with pytest.raises(ValueError, match="fill"):        # the 09:35 bar opens at 101.2
        _run(bars_dir, tmp_path / "b", _ledger("raw", wrong_fill))
    no_hold = _ledger().drop(columns=["hold_max_rung"])
    with pytest.raises(ValueError, match="hold_max_rung"):
        _run(bars_dir, tmp_path / "c", no_hold)


# ─── The summary ──────────────────────────────────────────────────────────

def _only(rows, **where) -> dict:
    found = [r for r in rows if all(r[k] == v for k, v in where.items())]
    assert len(found) == 1, (where, len(found))
    return found[0]


def test_fixture_summary_counts_the_resolved_and_reads_only_the_open(fixture_run):
    summary = json.loads((fixture_run / "summary.json").read_text())
    assert summary["counts"] == {"traded_rows": 7, "read": 6, "without_ten_bars": 1, "resolved_by_10": 2,
                                 "resolved_t1": 1, "resolved_stop": 1, "still_open": 4}
    # Every figure is over the four open rows (A, E, F, H), all of them in 2026.
    for row in summary["correlations"]:
        if row["period"] == "2023-2026" and row["reading"] == "dist_left":
            assert row["n"] == 4, row
        if row["period"] == "2017-2022":
            assert row["n"] == 0 and row["r"] is None, row
    table = summary["warning"]["table"]
    y2026 = _only(table, symbol="ALL", period="2026")
    # A and E have both warning readings (E is warned); F and H have no EMA spread.
    assert (y2026["still_open"], y2026["readings_unavailable"], y2026["n"]) == (4, 2, 2)
    assert (y2026["warned"], y2026["unwarned"]) == (1, 1)
    # hold: A +1.3, E -0.4643. With the warning exit E leaves at (101.2 - 102.1) / 2.8.
    assert y2026["hold_r"] == pytest.approx((1.3 - 0.4643) / 2)
    assert y2026["warning_exit_r"] == pytest.approx((1.3 - 0.9 / 2.8) / 2)
    assert y2026["t1_reach_warned"] == 0.0 and y2026["t1_reach_unwarned"] == 0.0     # one trade each, neither reached
    early = _only(table, symbol="ALL", period="2017-2022")
    assert early["n"] == 0 and early["warned"] == 0
    for key in ("hold_r", "warning_exit_r", "difference", "difference_se", "t1_reach_warned", "t1_reach_unwarned"):
        assert early[key] is None, key
    walk = summary["walk_forward"]
    assert walk["status"].startswith("not evaluable") and walk["train_rows"] == 0
    assert all(s["auc"] is None and s["brier"] is None for s in walk["feature_sets"])
    assert walk["indicator_gain_at_ten"]["auc_gain"] is None
    assert summary["decision"]["result"] == "not evaluable"
    reach = _only(summary["t1_reach_still_open"], period="all years")
    assert reach["n"] == 4 and reach["t1_reach"] == 0.0
    text = (fixture_run / "ten_minute.txt").read_text()
    assert "resolved by ten minutes: 2 (T1 1, stop 1)" in text and "still open: 4" in text


def test_resolved_rows_are_in_no_figure(fixture_run):
    """Whatever a resolved row holds, no correlation, model, warning figure or reach rate moves."""
    readings = pd.read_csv(fixture_run / "readings.csv", dtype={"day": str})
    base = ten_minute.summarise(readings, traded_rows=7)
    wild = readings.copy()
    resolved = wild["resolved_by_10"].astype(bool)
    assert int(resolved.sum()) == 2
    for column in [c for c in wild.columns if c.endswith(("_entry", "_ten"))]:
        wild.loc[resolved, column] = 99.0
    wild.loc[resolved, ["t1_or_loss_r", "warning_exit_r"]] = 50.0
    wild.loc[resolved, "t1_hit"] = True
    again = ten_minute.summarise(wild, traded_rows=7)
    for key in ("correlations", "walk_forward", "warning", "t1_reach_still_open", "decision"):
        assert again[key] == base[key], key
    only_open = ten_minute.summarise(readings[~resolved], traded_rows=7)
    for key in ("correlations", "walk_forward", "warning", "t1_reach_still_open", "decision"):
        assert only_open[key] == base[key], key


def test_two_runs_write_identical_files(bars_dir, fixture_run, tmp_path):
    again = _run(bars_dir, tmp_path / "out", _ledger())
    for name in ("readings.csv", "summary.json", "ten_minute.txt"):
        assert (again / name).read_bytes() == (fixture_run / name).read_bytes(), name
    manifest = json.loads((again / "manifest.json").read_text())
    first = json.loads((fixture_run / "manifest.json").read_text())
    # The two runs read two copies of the ledger: everything but its path is the same.
    assert manifest["outputs"] == first["outputs"] and manifest["git_commit"] == first["git_commit"]
    assert [f["sha256"] for f in manifest["inputs"]["files"]] == [f["sha256"] for f in first["inputs"]["files"]]
    assert manifest["command"] == "scripts.analysis.level_study.ten_minute"
    assert manifest["arguments"]["touch"] == "raw" and "git_tracked_changes" in manifest
    paths = [f["path"] for f in manifest["inputs"]["files"]]
    assert paths[0].endswith("trades.csv")
    assert any(p.endswith(f"{SYMBOL}-2026-02.parquet") for p in paths)
    assert any(p.endswith(f"{SYMBOL}-2026-03.parquet") for p in paths)
    text = json.dumps(manifest)
    assert "generated_at" not in text and "wall_clock" not in text      # no clock in the manifest
    assert manifest["params"]["bars"] == 10 and manifest["params"]["bootstrap_seed"] == ten_minute.BOOTSTRAP_SEED


READING_COLUMNS = [f"{name}_{at}" for at in ("entry", "ten")
                   for name in ("dist_left", "move_since_entry", "last5", "ema9_20", "rsi14", "relvol5", "vwap_dist")]


def _written_readings(rows: int = 360) -> pd.DataFrame:
    """A readings table over 2017 to 2026 with every value given by a formula on the row
    number: the nearer T1 is at ten minutes the more often it is reached, the indicators carry
    a little, and one row in seven was resolved inside the ten bars."""
    out = []
    for i in range(rows):
        dist_entry = 0.20 + 0.05 * (i % 9)
        move_ten = 0.04 * ((i * 7) % 11) - 0.20
        dist_ten = dist_entry - move_ten
        ema_ten = 0.03 * ((i * 5) % 13) - 0.18
        rsi_ten = 30.0 + 4.0 * ((i * 3) % 11)
        score = dist_ten - 0.5 * ema_ten + 0.02 * ((i * 11) % 17)
        out.append({
            "symbol": ("SPY", "QQQ", "IWM")[i % 3], "day": f"{2017 + i % 10}-03-{1 + i % 28:02d}",
            "year": 2017 + i % 10, "side": ("CALL", "PUT")[i % 2],
            "resolved_by_10": i % 7 == 3, "resolved_reason": ("T1" if i % 14 == 3 else "stop") if i % 7 == 3 else "",
            "t1_hit": score < 0.45, "t1_or_loss_r": 1.2 if score < 0.45 else -1.0 + 0.1 * (i % 5),
            "warning_exit_r": 0.05 * ((i * 3) % 9) - 0.2,
            "risk_atr": 0.30 + 0.05 * (i % 6), "entry_min": 5 + 5 * (i % 20),
            "dist_left_entry": dist_entry, "move_since_entry_entry": 0.0, "last5_entry": 0.01 * (i % 5),
            "ema9_20_entry": 0.02 * ((i * 2) % 7) - 0.06, "rsi14_entry": 40.0 + 2.0 * (i % 10),
            "relvol5_entry": 0.8 + 0.1 * (i % 6), "vwap_dist_entry": 0.05 * (i % 4) - 0.05,
            "dist_left_ten": dist_ten, "move_since_entry_ten": move_ten, "last5_ten": 0.02 * ((i * 3) % 7) - 0.06,
            "ema9_20_ten": ema_ten, "rsi14_ten": rsi_ten,
            "relvol5_ten": 0.6 + 0.1 * ((i * 5) % 8), "vwap_dist_ten": 0.04 * ((i * 9) % 7) - 0.10,
        })
    frame = pd.DataFrame(out)
    frame.loc[frame.index % 40 == 5, "relvol5_ten"] = np.nan       # a reading that was unavailable
    return frame


def test_correlations_and_walk_forward_over_the_open_rows():
    readings = _written_readings()
    summary = ten_minute.summarise(readings, traded_rows=len(readings))
    still_open = readings[~readings["resolved_by_10"]]
    # Rows 3, 10, 17, ... 353 were resolved inside the ten bars: 51 of the 360, 26 of them at T1.
    assert summary["counts"]["still_open"] == len(still_open) == 309
    assert summary["counts"]["resolved_by_10"] == 51 and summary["counts"]["resolved_t1"] == 26
    assert summary["counts"]["resolved_stop"] == 25
    # Correlation of each reading with the eventual T1 hit, per period, at both bars.
    for label, first, last in (("2017-2022", 2017, 2022), ("2023-2026", 2023, 2026)):
        period = still_open[(still_open["year"] >= first) & (still_open["year"] <= last)]
        for column, reading, at in (("dist_left_ten", "dist_left", "ten"), ("ema9_20_entry", "ema9_20", "entry"),
                                    ("relvol5_ten", "relvol5", "ten")):
            kept = period[period[column].notna()]
            want = np.corrcoef(kept[column].astype(float), kept["t1_hit"].astype(float))[0, 1]
            got = _only(summary["correlations"], period=label, reading=reading, at=at)
            assert got["n"] == len(kept) and got["r"] == pytest.approx(want), (label, column)
    flat = _only(summary["correlations"], period="2017-2022", reading="move_since_entry", at="entry")
    assert flat["r"] is None                     # 0 at every fill: a constant has no correlation
    assert len(summary["correlations"]) == 2 * 7 * 2

    # The walk-forward, on the rows that hold every feature of every set.
    walk = summary["walk_forward"]
    assert walk["status"] == "ok" and walk["train_period"] == "2017-2022" and walk["test_period"] == "2023-2026"
    sets = {s["name"]: s for s in walk["feature_sets"]}
    indicators = ["ema9_20", "rsi14", "relvol5", "vwap_dist"]
    features = {
        "geometry at entry": ["dist_left_entry", "risk_atr", "entry_min"],
        "geometry and indicators at entry": ["dist_left_entry", "risk_atr", "entry_min",
                                             *[f"{name}_entry" for name in indicators]],
        "geometry at ten minutes": ["dist_left_ten", "move_since_entry_ten", "last5_ten", "risk_atr", "entry_min"],
        "geometry and indicators at ten minutes": ["dist_left_ten", "move_since_entry_ten", "last5_ten", "risk_atr",
                                                   "entry_min", *[f"{name}_ten" for name in indicators]],
        "indicators alone at ten minutes": [f"{name}_ten" for name in indicators],
    }
    assert {name: s["features"] for name, s in sets.items()} == features
    union = sorted({column for columns in features.values() for column in columns})
    complete = still_open.dropna(subset=union)
    assert walk["rows_incomplete"] == len(still_open) - len(complete) > 0
    train, test = complete[complete["year"] <= 2022], complete[complete["year"] >= 2023]
    assert walk["train_rows"] == len(train) and walk["test_rows"] == len(test)
    scores = {}
    for name, columns in features.items():
        model = make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=1000))
        model.fit(train[columns].to_numpy(dtype=float), train["t1_hit"].astype(int))
        scores[name] = model.predict_proba(test[columns].to_numpy(dtype=float))[:, 1]
        truth = test["t1_hit"].astype(int).to_numpy()
        assert sets[name]["auc"] == pytest.approx(roc_auc_score(truth, scores[name])), name
        assert sets[name]["brier"] == pytest.approx(brier_score_loss(truth, scores[name])), name
    assert sets["geometry at ten minutes"]["auc"] > sets["geometry at entry"]["auc"]

    # The AUC gain from the indicators at ten minutes, and its bootstrap interval: 2,000 draws
    # of the test rows with replacement from numpy's default_rng(BOOTSTRAP_SEED).
    gain = walk["indicator_gain_at_ten"]
    with_ind, without = scores["geometry and indicators at ten minutes"], scores["geometry at ten minutes"]
    assert gain["auc_gain"] == pytest.approx(roc_auc_score(truth, with_ind) - roc_auc_score(truth, without))
    rng = np.random.default_rng(ten_minute.BOOTSTRAP_SEED)
    draws = []
    for _ in range(2000):
        pick = rng.integers(0, len(truth), len(truth))
        if truth[pick].min() == truth[pick].max():
            continue
        draws.append(roc_auc_score(truth[pick], with_ind[pick]) - roc_auc_score(truth[pick], without[pick]))
    assert gain["draws"] == 2000 and gain["draws_used"] == len(draws) and gain["seed"] == ten_minute.BOOTSTRAP_SEED
    assert gain["interval_95"] == pytest.approx([np.percentile(draws, 2.5), np.percentile(draws, 97.5)])
    assert gain["interval_95"][0] <= gain["auc_gain"] <= gain["interval_95"][1]
    assert ten_minute.summarise(readings, traded_rows=len(readings)) == summary     # seeded: the same again


def _open_row(year: int, ema: float, rsi: float, hold: float, exit_r: float, hit: bool, symbol: str = "SPY",
              resolved: bool = False) -> dict:
    row = {"symbol": symbol, "day": f"{year}-05-04", "year": year, "side": "CALL", "resolved_by_10": resolved,
           "resolved_reason": "stop" if resolved else "", "t1_hit": hit, "t1_or_loss_r": hold,
           "warning_exit_r": exit_r, "risk_atr": 0.5, "entry_min": 30}
    row.update({column: 0.1 for column in READING_COLUMNS})
    row.update({"ema9_20_ten": ema, "rsi14_ten": rsi})
    return row


def test_warning_table_by_hand():
    """Warned: at the ten-minute bar the EMA spread is below zero and the RSI below 50."""
    rows = [
        _open_row(2024, -0.1, 40.0, -1.0, -0.2, False),            # warned
        _open_row(2024, -0.2, 45.0, -1.0, -0.5, False),            # warned
        _open_row(2024, -0.1, 30.0, 1.0, 0.1, True),               # warned, and it reached T1
        _open_row(2024, 0.1, 40.0, 1.0, 0.3, True),                # EMA spread not below zero
        _open_row(2024, -0.1, 55.0, -1.0, -0.1, False),            # RSI not below 50
        _open_row(2024, 0.2, 60.0, 1.0, 0.4, True, symbol="QQQ"),
        _open_row(2024, 0.3, 70.0, 0.5, 0.2, False, symbol="QQQ"),
        _open_row(2024, np.nan, 40.0, 1.0, 0.2, True),             # no EMA spread: not in the table's rates
        _open_row(2024, -0.5, 10.0, -1.0, -0.9, False, resolved=True),   # resolved by ten: nowhere
    ]
    summary = ten_minute.summarise(pd.DataFrame(rows), traded_rows=9)
    assert summary["warning"]["rule"] == {"ema9_20_ten_below": 0.0, "rsi14_ten_below": 50.0,
                                          "exit": "the open of the ten-minute bar",
                                          "hold": "t1-or-loss-v1: T1, the stop or the close"}
    row = _only(summary["warning"]["table"], symbol="ALL", period="2023-2025")
    assert (row["still_open"], row["readings_unavailable"], row["n"], row["warned"], row["unwarned"]) == (8, 1, 7, 3, 4)
    assert row["hold_r"] == pytest.approx((-1 - 1 + 1 + 1 - 1 + 1 + 0.5) / 7)
    # The three warned trades leave at -0.2, -0.5 and +0.1; the four others are held.
    assert row["warning_exit_r"] == pytest.approx((-0.2 - 0.5 + 0.1 + 1 - 1 + 1 + 0.5) / 7)
    differences = [0.8, 0.5, -0.9, 0.0, 0.0, 0.0, 0.0]
    mean = sum(differences) / 7
    assert row["difference"] == pytest.approx(mean) and mean == pytest.approx(0.4 / 7)
    se = math.sqrt(sum((d - mean) ** 2 for d in differences) / 6) / math.sqrt(7)
    assert row["difference_se"] == pytest.approx(se)
    assert row["t1_reach_warned"] == pytest.approx(1 / 3) and row["t1_reach_unwarned"] == pytest.approx(2 / 4)
    assert row["warned_hold_r"] == pytest.approx(-1 / 3) and row["warned_exit_r"] == pytest.approx(-0.2)
    assert _only(summary["warning"]["table"], symbol="ALL", period="all years")["warned"] == 3
    qqq = _only(summary["warning"]["table"], symbol="QQQ", period="all years")
    assert (qqq["n"], qqq["warned"], qqq["unwarned"]) == (2, 0, 2)
    # A ticker and a period with no warned trade: its count, and no rate. Never a zero rate.
    assert qqq["t1_reach_warned"] is None and qqq["warned_hold_r"] is None
    assert qqq["t1_reach_unwarned"] == pytest.approx(0.5)
    for period in ("2017-2022", "2026"):
        empty = _only(summary["warning"]["table"], symbol="ALL", period=period)
        assert empty["warned"] == 0 and empty["n"] == 0
        assert empty["t1_reach_warned"] is None and empty["t1_reach_unwarned"] is None and empty["hold_r"] is None
    assert {r["period"] for r in summary["warning"]["table"]} == {"2017-2022", "2023-2025", "2026", "all years"}
    assert {r["symbol"] for r in summary["warning"]["table"]} == {"ALL", "QQQ", "SPY"}
    text = ten_minute.render_text(summary)
    lines = [line for line in text.splitlines() if line.startswith("ALL") and "2017-2022" in line]
    assert len(lines) == 1 and "NaN" in lines[0] and "0.0" not in lines[0], lines
    # QQQ has two open rows and no warned trade: the text gives the count, 0, and NaN for the
    # warned reach beside the unwarned 0.500. symbol, period (two words), open, unavailable, n, warned.
    lines = [line.split() for line in text.splitlines() if line.startswith("QQQ") and "all years" in line]
    assert len(lines) == 1 and lines[0][3:7] == ["2", "0", "2", "0"], lines
    assert lines[0][-2:] == ["NaN", "0.500"], lines
    json.dumps(summary, allow_nan=False)           # strict JSON: an unavailable figure is null


def _block(year: int, warned: tuple[int, int], unwarned: tuple[int, int]) -> list[dict]:
    """(reached, not reached) counts of warned and of unwarned open trades in *year*."""
    rows = [_open_row(year, -0.1, 40.0, 1.0, 0.1, True) for _ in range(warned[0])]
    rows += [_open_row(year, -0.1, 40.0, -1.0, -0.1, False) for _ in range(warned[1])]
    rows += [_open_row(year, 0.1, 60.0, 1.0, 0.1, True) for _ in range(unwarned[0])]
    rows += [_open_row(year, 0.1, 60.0, -1.0, -0.1, False) for _ in range(unwarned[1])]
    return rows


def _decision(*blocks) -> dict:
    rows = [row for block in blocks for row in block]
    return ten_minute.summarise(pd.DataFrame(rows), traded_rows=len(rows))["decision"]


def test_the_status_line_rule_is_frozen():
    """Design 1's decision: the status line may quote the two reach rates only if warned is
    below unwarned in 2017-2022, 2023-2025 and 2026, with at least 30 warned trades in each of
    the two later periods. No exit rule ships whatever it says."""
    met = _decision(_block(2019, (2, 8), (5, 5)), _block(2024, (6, 24), (15, 15)), _block(2026, (6, 24), (15, 15)))
    assert met["result"] == "met"
    assert met["thresholds"] == {"min_warned": 30, "min_warned_in": ["2023-2025", "2026"]}
    assert met["numbers"]["2023-2025"] == {"warned": 30, "unwarned": 30, "t1_reach_warned": pytest.approx(0.2),
                                           "t1_reach_unwarned": pytest.approx(0.5)}
    assert met["no_exit_rule_ships"] is True
    # Warned reaches T1 as often as unwarned in 2026: not met.
    same = _decision(_block(2019, (2, 8), (5, 5)), _block(2024, (6, 24), (15, 15)), _block(2026, (15, 15), (15, 15)))
    assert same["result"] == "not met"
    # 29 warned trades in 2026: not evaluable, never met, though warned is below unwarned.
    thin = _decision(_block(2019, (2, 8), (5, 5)), _block(2024, (6, 24), (15, 15)), _block(2026, (5, 24), (15, 15)))
    assert thin["numbers"]["2026"]["warned"] == 29 and thin["result"] == "not evaluable"
    # No trade at all in 2017-2022: a missing rate is not evaluable.
    absent = _decision(_block(2024, (6, 24), (15, 15)), _block(2026, (6, 24), (15, 15)))
    assert absent["numbers"]["2017-2022"]["t1_reach_warned"] is None and absent["result"] == "not evaluable"
