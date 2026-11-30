"""Tests for the level study commands (FEAT-STRAT-001):
scripts/analysis/level_study/trades.py and aggregate.py.

Spec: docs/superpowers/specs/2026-11-30-feat-strat-001-level-study-rules.md
(Design 2 and 3). The command tests run over the committed IWM 2026-11-17
fixture. The reconciliation with the record runs over the pinned 2017-2026
maps and bars, which are not committed (about 130 MB): it reads their
location from LEVEL_STUDY_MAPS and LEVEL_STUDY_BARS and skips, saying so,
when they are unset.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from lib import playbook_rules as rules
from lib.bar_prints import isolated_prints
from scripts.analysis.level_study import aggregate, trades

REPO = Path(__file__).resolve().parents[2]
FIXTURES = REPO / "tests" / "fixtures" / "level_study"
EXPECTED = FIXTURES / "trades-2017-2026.csv"

EXITS = "t1-or-loss-v1,ratchet-v1,hold-v1"
LEDGER_COLUMNS = [
    "symbol", "day", "side", "entry_status", "skip_reason", "entry_min", "fill", "stop", "stop_rule",
    "T1", "T2", "T3", "touch_source", "touch_flagged",
]


def _run_trades(out: Path, maps=FIXTURES / "maps", bars=FIXTURES / "bars", touch="raw", stop="structural-v1"):
    argv = ["--maps", str(maps), "--bars-dir", str(bars), "--entry", "confirmed-close-v1",
            "--filter", "day-type-v1", "--stop", stop, "--exits", EXITS, "--touch", touch, "--out", str(out)]
    assert trades.main(argv) == 0
    return pd.read_csv(out / "trades.csv"), json.loads((out / "manifest.json").read_text())


# ─── 7. The trades command ────────────────────────────────────────────────

def test_writes_one_row_per_side_per_session(tmp_path):
    ledger, manifest = _run_trades(tmp_path)
    assert len(ledger) == 2
    assert set(LEDGER_COLUMNS) <= set(ledger.columns)
    for slug in ("t1_or_loss", "ratchet", "hold"):
        for col in ("exit_bar", "exit_price", "exit_reason", "r"):
            assert f"{slug}_{col}" in ledger.columns, f"{slug}_{col}"
    put = ledger[ledger.side == "PUT"].iloc[0]
    call = ledger[ledger.side == "CALL"].iloc[0]
    assert put.symbol == "IWM" and put.day == "2026-11-17"
    # The PUT fills at the 10:40 open and is kept on the ledger with its reason.
    assert put.entry_status == "entered" and put.skip_reason == "opposite_printed_first"
    assert put.entry_min == 70 and put.fill == pytest.approx(270.64)
    assert np.isnan(put.T1) and np.isnan(put.ratchet_r)  # no trade: no R, never 0
    assert put.stop_rule == "structural-v1" and put.touch_source == "raw" and put.touch_flagged == 0
    # The CALL: 272.94 is touched at 09:46 but no five-minute group ever closes above it
    # (the highest group close of the session is 272.68), so the side never enters.
    assert call.entry_status == "no_cross" and call.skip_reason == "no_cross"
    assert np.isnan(call.entry_min) and np.isnan(call.fill) and np.isnan(call.stop)
    assert call.T1 == pytest.approx(274.665) and call.T2 == pytest.approx(276.54) and call.T3 == pytest.approx(277.95)
    assert call.brief_stop == pytest.approx(270.74) and call.trigger == pytest.approx(272.94)
    assert manifest["rules"] == {
        "entry": "confirmed-close-v1", "filter": "day-type-v1", "stop": "structural-v1",
        "exits": ["t1-or-loss-v1", "ratchet-v1", "hold-v1"],
    }
    assert manifest["touch"] == "raw"
    assert "git_commit" in manifest and manifest["rows"] == 2
    hashes = manifest["inputs"]
    assert any(k.endswith("IWM.jsonl") for k in hashes) and any(k.endswith("IWM-2026-11.parquet") for k in hashes)
    assert all(len(v) == 64 for v in hashes.values())


def test_call_side_matches_the_rules_on_the_fixture(tmp_path):
    """The command's CALL row equals what the rules say on the same bars."""
    ledger, _ = _run_trades(tmp_path)
    call = ledger[ledger.side == "CALL"].iloc[0]
    bars = pd.read_parquet(FIXTURES / "bars" / "IWM-2026-11.parquet")
    bars["touch_high"], bars["touch_low"] = bars["high"], bars["low"]
    side = rules.SideBars.from_frame(bars)
    record = json.loads((FIXTURES / "maps" / "IWM.jsonl").read_text().splitlines()[0])
    e = rules.entry_confirmed_close(side, "CALL", record["sides"]["CALL"]["trigger"])
    assert call.entry_status == e.status
    if e.status != "entered":
        assert call.skip_reason == e.status and np.isnan(call.fill)
        return
    assert call.entry_min == e.entry_min and call.fill == pytest.approx(e.fill)
    f = rules.filter_day_type(side, "CALL", e.fill_bar, record["sides"]["PUT"]["trigger"], record["atr"])
    assert (call.skip_reason if isinstance(call.skip_reason, str) else None) == f.reason
    if f.passed:
        for rule, slug in (("t1-or-loss-v1", "t1_or_loss"), ("ratchet-v1", "ratchet"), ("hold-v1", "hold")):
            x = rules.EXIT_RULES[rule](side, "CALL", fill_bar=e.fill_bar, fill=e.fill, stop=call.stop,
                                       targets=[call.T1, call.T2, call.T3])
            assert call[f"{slug}_r"] == pytest.approx(x.r) and call[f"{slug}_exit_reason"] == x.exit_reason


def test_skipped_sides_stay_on_the_ledger(tmp_path):
    """A map with no trigger, no stop or no target is a row with a reason, never dropped."""
    maps = tmp_path / "maps"
    maps.mkdir()
    record = json.loads((FIXTURES / "maps" / "IWM.jsonl").read_text().splitlines()[0])
    record["sides"]["CALL"]["trigger"] = None
    record["sides"]["PUT"]["stop"] = None
    (maps / "IWM.jsonl").write_text(json.dumps(record) + "\n")
    ledger, _ = _run_trades(tmp_path / "out", maps=maps)
    assert len(ledger) == 2
    call = ledger[ledger.side == "CALL"].iloc[0]
    put = ledger[ledger.side == "PUT"].iloc[0]
    assert call.skip_reason == "no_trigger" and call.entry_status == "not_run"
    # The PUT enters at 10:40; with no CALL trigger the day-type filter cannot judge it.
    assert put.entry_status == "entered" and put.skip_reason == "opposite_trigger_unavailable"
    # No stop: the five-minute stop does not need the brief's stop, the structural one does.
    record["sides"]["CALL"]["trigger"] = 272.94
    record["sides"]["PUT"]["trigger"] = 280.0  # never touched before the CALL fill
    (maps / "IWM.jsonl").write_text(json.dumps(record) + "\n")
    ledger, _ = _run_trades(tmp_path / "out2", maps=maps)
    put = ledger[ledger.side == "PUT"].iloc[0]
    assert put.entry_status == "opened_through" and put.skip_reason == "opened_through"
    ledger5, _ = _run_trades(tmp_path / "out3", maps=maps, stop="five-minute-floored-v1")
    assert ledger5[ledger5.side == "CALL"].iloc[0].stop_rule == "five-minute-floored-v1"


def test_a_day_whose_map_status_is_not_ok_stays_on_the_ledger_with_that_status(tmp_path):
    """The maps command's ledger writes ``status`` on every line (the census ledgers carry none:
    each of their records is a map). A side on a day whose status is not 'ok' is not a trade, even
    when its map has a trigger, and its row carries the status as its reason; a blank line (no
    atr, no sides) is read and kept the same way."""
    census = json.loads((FIXTURES / "maps" / "IWM.jsonl").read_text().splitlines()[0])
    blank_side = {"trigger": None, "stop": None, "targets": [], "reason": "stale_daily"}
    lines = [
        dict(census, status="ok"),
        dict(census, day="2026-11-18", status="rule_version_refused"),
        dict(census, day="2026-11-19", status="stale_daily", sides={"CALL": blank_side, "PUT": blank_side}),
        {"symbol": "IWM", "day": "2026-11-20", "status": "no_daily_history", "atr": None, "sides": None},
    ]
    maps = tmp_path / "maps"
    maps.mkdir()
    (maps / "maps-IWM.jsonl").write_text("".join(json.dumps(line) + "\n" for line in lines))
    ledger, manifest = _run_trades(tmp_path / "out", maps=maps)
    assert len(ledger) == 8 and manifest["rows"] == 8
    by_day = {day: frame.set_index("side") for day, frame in ledger.groupby("day")}
    reference, _ = _run_trades(tmp_path / "census")
    # The ok day's rows equal the census-schema run's value for value (n_bars reads back as float in
    # a ledger whose other days hold NaN there, hence no dtype check).
    pd.testing.assert_frame_equal(by_day["2026-11-17"].reset_index()[reference.columns], reference, check_dtype=False)
    for day, status in (("2026-11-18", "rule_version_refused"), ("2026-11-19", "stale_daily"),
                        ("2026-11-20", "no_daily_history")):
        for side in ("CALL", "PUT"):
            row = by_day[day].loc[side]
            assert row.skip_reason == status and row.entry_status == "not_run" and not row.traded, (day, side)
            assert np.isnan(row.fill) and np.isnan(row.stop) and np.isnan(row.ratchet_r), (day, side)
    assert by_day["2026-11-18"].loc["CALL"].trigger == pytest.approx(272.94)  # the map is kept, not traded
    assert np.isnan(by_day["2026-11-20"].loc["PUT"].atr) and np.isnan(by_day["2026-11-20"].loc["PUT"].trigger)
    for bad in (None, ""):
        (maps / "maps-IWM.jsonl").write_text(json.dumps(dict(census, status=bad)) + "\n")
        with pytest.raises(ValueError):
            trades.read_maps(maps)


def test_unknown_rule_is_refused(tmp_path):
    argv = ["--maps", str(FIXTURES / "maps"), "--bars-dir", str(FIXTURES / "bars"), "--entry", "confirmed-close-v2",
            "--filter", "day-type-v1", "--stop", "structural-v1", "--exits", EXITS, "--touch", "raw",
            "--out", str(tmp_path)]
    with pytest.raises(SystemExit):
        trades.main(argv)


def test_session_bars_end_at_the_exchange_close():
    """Bars from 09:30 ET to lib.eastern_time.session_close: a half day ends at 13:00 ET."""
    ts = pd.date_range("2024-11-29 09:00", "2024-11-29 16:00", freq="1min", tz="America/New_York")
    frame = pd.DataFrame({"ts": ts.tz_convert("UTC"), "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0})
    session = trades.session_bars(frame, "2024-11-29")
    local = pd.to_datetime(session["ts"]).dt.tz_convert("America/New_York")
    assert local.iloc[0].strftime("%H:%M") == "09:30" and local.iloc[-1].strftime("%H:%M") == "12:59"
    assert len(session) == 210
    with pytest.raises(ValueError):
        trades.session_bars(frame, "2024-11-28")  # Thanksgiving: not a session


# ─── 7b. aggregate ────────────────────────────────────────────────────────

def _synthetic_ledger() -> pd.DataFrame:
    rows = []
    specs = [
        # symbol, day, side, atr, trigger, fill, T1, hold_max_rung, t1, ratchet, hold, skip
        ("IWM", "2017-03-01", "CALL", 2.0, 100.0, 100.2, 100.9, 1, 1.0, 0.5, 0.2, ""),
        ("IWM", "2018-03-01", "PUT", 2.0, 100.0, 99.8, 99.0, 2, 1.0, 1.5, 2.0, ""),
        ("QQQ", "2022-03-01", "CALL", 2.0, 100.0, 100.2, 101.8, 0, -1.0, -1.0, -1.0, ""),
        ("QQQ", "2026-03-01", "CALL", 2.0, 100.0, 100.2, 100.1, 3, -0.2, 2.0, 3.0, ""),  # T1 behind the fill
        ("SPY", "2026-03-02", "PUT", 2.0, 100.0, 99.8, 98.0, 0, 0.1, 0.1, 0.1, ""),
        ("SPY", "2026-03-03", "PUT", 2.0, 100.0, 99.8, 98.0, 0, np.nan, np.nan, np.nan, "late_and_flat"),
    ]
    for symbol, day, side, atr, trigger, fill, t1, rung, r1, rr, rh, skip in specs:
        rows.append({
            "symbol": symbol, "day": day, "side": side, "atr": atr, "trigger": trigger,
            "entry_status": "entered", "skip_reason": skip, "fill": fill, "stop": np.nan, "T1": t1,
            "t1_or_loss_r": r1, "ratchet_r": rr, "hold_r": rh,
            "hold_max_rung": rung if skip == "" else np.nan,
            "ratchet_max_rung": rung if skip == "" else np.nan,
            "t1_or_loss_max_rung": min(rung, 1) if skip == "" else np.nan,
        })
    return pd.DataFrame(rows)


def test_aggregate_writes_the_records_tables(tmp_path):
    ledger = _synthetic_ledger()
    ledger.to_csv(tmp_path / "trades.csv", index=False)
    assert aggregate.main(["--trades", str(tmp_path / "trades.csv"), "--out", str(tmp_path)]) == 0

    reach = pd.read_csv(tmp_path / "reach_rates.csv")
    overall = reach[reach.scope == "overall"].iloc[0]
    assert overall.n == 5
    assert overall.t1_reach == pytest.approx(3 / 5) and overall.t2_reach == pytest.approx(2 / 5)
    assert overall.t3_reach == pytest.approx(1 / 5)
    assert np.isnan(overall.year)
    by = reach[reach.scope == "ticker_year"].copy()
    by["year"] = by["year"].astype(int)
    by = by.set_index(["symbol", "year"])
    assert by.loc[("IWM", 2017), "n"] == 1 and by.loc[("IWM", 2017), "t1_reach"] == pytest.approx(1.0)
    assert by.n.sum() == 5

    mean_r = pd.read_csv(tmp_path / "mean_r_by_period.csv").set_index(["exit_rule", "period"])
    assert mean_r.loc[("ratchet", "2017-2021"), "n"] == 2
    assert mean_r.loc[("ratchet", "2017-2021"), "mean_r"] == pytest.approx(1.0)
    assert mean_r.loc[("ratchet", "2017-2021"), "se"] == pytest.approx(np.std([0.5, 1.5], ddof=1) / np.sqrt(2))
    assert mean_r.loc[("hold", "2022-2025"), "n"] == 1 and np.isnan(mean_r.loc[("hold", "2022-2025"), "se"])
    assert mean_r.loc[("t1_or_loss", "2026"), "mean_r"] == pytest.approx((-0.2 + 0.1) / 2)
    assert set(mean_r.index.get_level_values("exit_rule")) == {"t1_or_loss", "ratchet", "hold"}

    for name, column in (("reach_by_trigger_to_t1.csv", "trigger"), ("reach_by_fill_to_t1.csv", "fill")):
        table = pd.read_csv(tmp_path / name)
        assert table.n.sum() == 5, name
        assert (table.denominator == 5).all()
        assert set(table.bucket) >= {"under 0.30", "0.30 to 0.60", "over 0.60"}
    fill_table = pd.read_csv(tmp_path / "reach_by_fill_to_t1.csv").set_index("bucket")
    assert fill_table.loc["at or behind fill", "n"] == 1  # QQQ 2026: T1 100.1 behind the fill 100.2
    assert fill_table.loc["under 0.30", "n"] == 0
    assert fill_table.loc["0.30 to 0.60", "n"] == 2  # IWM 2017 (0.35), IWM 2018 (0.4)
    assert fill_table.loc["over 0.60", "n"] == 2  # QQQ 2022 (0.8), SPY 2026 (0.9)
    trigger_table = pd.read_csv(tmp_path / "reach_by_trigger_to_t1.csv").set_index("bucket")
    assert "at or behind fill" not in trigger_table.index
    assert trigger_table.loc["under 0.30", "n"] == 1  # QQQ 2026 (0.05)
    assert trigger_table.loc["0.30 to 0.60", "n"] == 2  # IWM 2017 (0.45), IWM 2018 (0.5)
    assert trigger_table.loc["over 0.60", "n"] == 2  # QQQ 2022 (0.9), SPY 2026 (1.0)

    summary = json.loads((tmp_path / "summary.json").read_text())
    assert summary["entered_rows"] == 5 and summary["t1_reach_rate"] == pytest.approx(0.6)
    assert summary["mean_r_by_period"]["ratchet"]["2026"]["mean_r"] == pytest.approx(1.05)


def test_aggregate_refuses_a_ledger_without_the_hold_rule(tmp_path):
    ledger = _synthetic_ledger().drop(columns=["hold_r", "hold_max_rung"])
    ledger.to_csv(tmp_path / "trades.csv", index=False)
    with pytest.raises(ValueError):
        aggregate.main(["--trades", str(tmp_path / "trades.csv"), "--out", str(tmp_path)])


# ─── 8. Reconciliation with the record ────────────────────────────────────

SPIKE_ATR = 0.3  # the scratch clip: a wick beyond this many ATR past both neighbours and the body


def scratch_clip_flags(bars: pd.DataFrame, atr: float) -> int:
    """The record's scratch clip (cleanbars.py), reproduced here only to explain
    differences: the count of bar-sides whose high (low) extends more than
    SPIKE_ATR ATR beyond the bar's own body and both neighbouring bars'
    extremes. The first and last bars of a session have one neighbour here
    (the scratch's tape was continuous across sessions)."""
    o, h, lo, c = (bars[k].to_numpy(dtype=float) for k in ("open", "high", "low", "close"))
    body_hi, body_lo = np.maximum(o, c), np.minimum(o, c)
    ph, nh = np.r_[np.nan, h[:-1]], np.r_[h[1:], np.nan]
    pl, nl = np.r_[np.nan, lo[:-1]], np.r_[lo[1:], np.nan]
    cap_hi = np.fmax(body_hi, np.fmax(ph, nh))
    cap_lo = np.fmin(body_lo, np.fmin(pl, nl))
    up = (h - cap_hi) / atr
    dn = (cap_lo - lo) / atr
    return int(((up > SPIKE_ATR) & np.isfinite(up)).sum() + ((dn > SPIKE_ATR) & np.isfinite(dn)).sum())


def test_scratch_clip_reproduction():
    bars = pd.DataFrame({"open": [100.0, 100.0, 100.0], "high": [100.1, 101.0, 100.1],
                         "low": [99.9, 99.9, 99.9], "close": [100.0, 100.0, 100.0]})
    assert scratch_clip_flags(bars, atr=2.0) == 1   # 0.9 / 2.0 = 0.45 ATR past both neighbours and the body
    assert scratch_clip_flags(bars, atr=4.0) == 0   # 0.225 ATR: under the clip


@pytest.mark.skipif(not (os.environ.get("LEVEL_STUDY_MAPS") and os.environ.get("LEVEL_STUDY_BARS")),
                    reason="the pinned 2017-2026 maps and bars are not committed: set LEVEL_STUDY_MAPS and "
                           "LEVEL_STUDY_BARS to run the reconciliation with the record")
def test_reconciles_with_record(tmp_path):
    maps = Path(os.environ["LEVEL_STUDY_MAPS"])
    bars_dir = Path(os.environ["LEVEL_STUDY_BARS"])
    out = Path(os.environ.get("LEVEL_STUDY_OUT", tmp_path))
    ledger, _ = _run_trades(out, maps=maps, bars=bars_dir, touch="raw")
    expected = pd.read_csv(EXPECTED, comment="#")
    assert len(expected) == 4128

    differences = trades.reconcile(ledger, expected)
    flagged_sessions = {}
    for symbol, day in sorted({(d["symbol"], d["day"]) for d in differences}):
        session = trades.read_session_bars(bars_dir, symbol, day)
        atr = trades.read_maps(maps)[symbol][day]["atr"]
        flags, _ = isolated_prints(session)
        flagged_sessions[(symbol, day)] = (len(flags), scratch_clip_flags(session, atr))
    lines = []
    for d in differences:
        iso, clip = flagged_sessions[(d["symbol"], d["day"])]
        lines.append(f"{d['symbol']} {d['day']} {d['side']} {d['kind']} {d['column']}: "
                     f"expected {d['expected']} got {d['actual']} (isolated_prints {iso}, scratch clip {clip})")
    print(f"\n{len(differences)} differing rows against the record:\n" + "\n".join(lines))
    unexplained = [line for d, line in zip(differences, lines)
                   if flagged_sessions[(d["symbol"], d["day"])] == (0, 0)]
    assert unexplained == [], "\n".join(unexplained)
    assert len(differences) <= 40, len(differences)
