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

import copy
import dataclasses
import itertools
import json
import os
from collections import Counter
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd
import pytest

from lib import playbook_rules as rules
from lib.bar_prints import isolated_prints
from lib.eastern_time import ET, session_close
from scripts.analysis.level_study import aggregate, trades

REPO = Path(__file__).resolve().parents[2]
FIXTURES = REPO / "tests" / "fixtures" / "level_study"
EXPECTED = FIXTURES / "trades-2017-2026.csv"

EXITS = "t1-or-loss-v1,ratchet-v1,hold-v1"
LEDGER_COLUMNS = [
    "symbol", "day", "side", "atr", "trigger", "entry_status", "skip_reason", "entry_min", "fill", "stop", "stop_rule",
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
    bars = trades.read_session_bars(FIXTURES / "bars", "IWM", "2026-11-17")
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


def _strict_json(text: str):
    """json.loads that refuses NaN and Infinity, as a standard JSON parser does."""
    def refuse(name):
        raise ValueError(f"summary.json holds the non-JSON constant {name}")
    return json.loads(text, parse_constant=refuse)


def test_summary_json_is_strict_json_with_null_for_an_empty_bucket(tmp_path):
    """A distance bucket with no trades has no reach rate. summary.json says null there, never the
    bare NaN json.dumps writes by default, which standard parsers reject (Codex P2 on #2180)."""
    _synthetic_ledger().to_csv(tmp_path / "trades.csv", index=False)
    assert aggregate.main(["--trades", str(tmp_path / "trades.csv"), "--out", str(tmp_path)]) == 0
    summary = _strict_json((tmp_path / "summary.json").read_text())
    fill = {row["bucket"]: row for row in summary["reach_by_fill_to_t1"]}
    assert fill["under 0.30"]["n"] == 0 and fill["under 0.30"]["t1_reach"] is None
    assert fill["0.30 to 0.60"]["n"] == 2 and isinstance(fill["0.30 to 0.60"]["t1_reach"], float)
    trigger = {row["bucket"]: row for row in summary["reach_by_trigger_to_t1"]}
    assert all(row["t1_reach"] is None or isinstance(row["t1_reach"], float) for row in trigger.values())

    # A ledger with no traded row at all: every rate is unavailable, and the file still parses.
    none_traded = _synthetic_ledger()
    none_traded["traded"] = False
    out = tmp_path / "none"
    out.mkdir()
    none_traded.to_csv(out / "trades.csv", index=False)
    assert aggregate.main(["--trades", str(out / "trades.csv"), "--out", str(out)]) == 0
    empty = _strict_json((out / "summary.json").read_text())
    assert empty["entered_rows"] == 0 and empty["t1_reach_rate"] is None
    assert all(row["t1_reach"] is None for row in empty["reach_by_fill_to_t1"])


def test_aggregate_reads_the_written_ledger_and_nothing_else(tmp_path):
    """aggregate's two distance tables come from each row's own trigger, fill, T1 and atr: run over a
    ledger the trades command wrote, copied alone into an empty directory with no maps input."""
    ledger, _ = _run_trades(tmp_path / "run", maps=FIXTURES / "reconcile" / "maps", bars=FIXTURES / "reconcile" / "bars")
    alone = tmp_path / "alone"
    alone.mkdir()
    (alone / "trades.csv").write_bytes((tmp_path / "run" / "trades.csv").read_bytes())
    assert sorted(p.name for p in alone.iterdir()) == ["trades.csv"]
    assert aggregate.main(["--trades", str(alone / "trades.csv"), "--out", str(alone / "tables")]) == 0
    traded = ledger[ledger.traded.astype(bool)]
    assert len(traded) >= 3
    sign = np.where(traded.side == "CALL", 1.0, -1.0)
    for name, origin in (("reach_by_trigger_to_t1.csv", "trigger"), ("reach_by_fill_to_t1.csv", "fill")):
        table = pd.read_csv(alone / "tables" / name).set_index("bucket")
        assert int(table.n.sum()) == len(traded) and (table.denominator == len(traded)).all(), name
        distance = sign * (traded.T1 - traded[origin]) / traded.atr
        expected = {"under 0.30": int(((distance > 0) & (distance < 0.30)).sum()),
                    "0.30 to 0.60": int(((distance >= 0.30) & (distance <= 0.60)).sum()),
                    "over 0.60": int((distance > 0.60).sum())}
        assert {b: int(table.loc[b, "n"]) for b in expected} == expected, name


def test_reach_counts_target_touches_not_exits(tmp_path):
    """#2172: two traded rows with the same exit under every rule (same bar, price, reason and R)
    that touched different targets first. Reach is read from the ledger's <rule>_max_rung columns
    (hold-v1's), so the T2 and T3 reach rates tell them apart even though every R is equal."""
    base = {"day": "2026-03-02", "side": "CALL", "atr": 2.0, "trigger": 100.0, "entry_status": "entered",
            "skip_reason": "", "traded": True, "entry_min": 10, "fill": 100.2, "stop": 99.2,
            "T1": 101.0, "T2": 102.0, "T3": 103.0}
    exits = {}
    for slug in ("t1_or_loss", "ratchet", "hold"):
        exits.update({f"{slug}_exit_bar": 389, f"{slug}_exit_price": 100.7, f"{slug}_exit_reason": "close",
                      f"{slug}_r": 0.5})
    rows = [dict(base, symbol="IWM", **exits, hold_max_rung=1, ratchet_max_rung=1, t1_or_loss_max_rung=1),
            dict(base, symbol="SPY", **exits, hold_max_rung=3, ratchet_max_rung=3, t1_or_loss_max_rung=1)]
    pd.DataFrame(rows).to_csv(tmp_path / "trades.csv", index=False)
    assert aggregate.main(["--trades", str(tmp_path / "trades.csv"), "--out", str(tmp_path / "tables")]) == 0
    overall = pd.read_csv(tmp_path / "tables" / "reach_rates.csv").set_index("scope").loc["overall"]
    assert overall.n == 2
    assert overall.t1_reach == pytest.approx(1.0)
    assert overall.t2_reach == pytest.approx(0.5) and overall.t3_reach == pytest.approx(0.5)
    by = pd.read_csv(tmp_path / "tables" / "reach_rates.csv")
    by = by[by.scope == "ticker_year"].set_index("symbol")
    assert by.loc["IWM", "t3_reach"] == pytest.approx(0.0) and by.loc["SPY", "t3_reach"] == pytest.approx(1.0)
    mean_r = pd.read_csv(tmp_path / "tables" / "mean_r_by_period.csv")
    assert set(mean_r[mean_r.n > 0].mean_r.round(9)) == {0.5}  # the exits alone cannot tell them apart


def test_aggregate_refuses_a_ledger_without_the_hold_rule(tmp_path):
    ledger = _synthetic_ledger().drop(columns=["hold_r", "hold_max_rung"])
    ledger.to_csv(tmp_path / "trades.csv", index=False)
    with pytest.raises(ValueError):
        aggregate.main(["--trades", str(tmp_path / "trades.csv"), "--out", str(tmp_path)])


# ─── 8. Reconciliation with the record ────────────────────────────────────
#
# Spec item 8, as amended on the spec PR: every row of the command's ledger that differs from the
# record's 4,128 rows is explained by the smallest set of named causes whose deviations, applied
# together in one re-run of the module's own rules (``trades.run_side``: entry, filter, stop and
# exits in the command's order), reproduce the record's entry minute, fill, stop and three R (and
# T1). A row that no set reproduces fails, and so does a row that two sets of the smallest size
# reproduce. The deviations live in this test only: lib.playbook_rules keeps the rules the spec
# names, and the command runs them unchanged.
#
#   opened_through          the session's first bar opens at or beyond the trigger; rerun with the
#                           opening-gap check off (the scratch had none)
#   half_day_after_close    session_close is 13:00 ET that day; rerun over the stored bars through
#                           15:59 ET (the scratch's between_time('09:30', '15:59'))
#   structural_floor        the record's stop is 0.10 ATR from its fill; rerun with the brief's stop
#                           moved to at least 0.10 ATR from the fill (exp3.py's MINRISK, applied
#                           under STOP=structural too)
#   flagged_bar             the bars the record read (through 15:59 ET) hold a bar-side flagged by
#                           lib.bar_prints.isolated_prints or by the scratch clip; rerun on the
#                           clipped bars (cleanbars.py)
#   bar_index_entry_minute  the session is missing a bar; rerun counting bars from the open where
#                           the command counts minutes after 09:30 (exp3.py's entry_min is its bar
#                           index, and its 120- and 60-minute marks are bar counts too)
#
# The record's fill and stop columns: its stop is the map's brief stop on every row and its fill is
# that stop plus the trade's risk, because exp3.py wrote no entry price and miss_anatomy.csv rebuilt
# it as ``entry = stop + sg * risk_atr * atr`` (an identity on all 4,128 rows of that file). Where
# the scratch kept the brief's stop that is the traded fill; where its floor moved the stop the
# record's fill is the brief's stop plus 0.10 ATR, which is not a traded price. So a rerun is
# compared in those columns: brief stop, and brief stop plus the rerun's risk. For every cause but
# structural_floor the rerun's stop is the brief's and this is its own fill and stop exactly.

CHOICES = {"entry": "confirmed-close-v1", "filter": "day-type-v1", "stop": "structural-v1",
           "exits": EXITS.split(",")}
CAUSES = ("opened_through", "half_day_after_close", "structural_floor", "flagged_bar", "bar_index_entry_minute")
SPIKE_ATR = 0.3               # the scratch clip: a wick beyond this many ATR past both neighbours and the body
SCRATCH_MIN_RISK_ATR = 0.10   # exp3.py's MINRISK
SCRATCH_FIRST_MINUTE = 9 * 60 + 30
SCRATCH_LAST_MINUTE = 15 * 60 + 59
FLOOR_TOLERANCE = 1e-6        # in ATR: the record's prices carry ten significant digits
RECONCILE = FIXTURES / "reconcile"
# tests/fixtures/level_study/reconcile/ holds the census lines of the six sessions of
# test_reconcile_causes and their stored bars from 09:30 to 15:59 ET, with the
# bar before and after each on that tape (the clip's neighbours), copied from the study's files:
#   census-IWM.jsonl     48815482729b83d432a6e0a7e443325a816815813835b82cc43cf19a57de5e18
#   census-QQQ.jsonl     44c12269c80fa7525840e161ee458c5b8660f6c7de3f3740a27814b1bbade317
#   census-SPY.jsonl     9c026845d4dcecad546f7b9a172642192d2086de5c599365351af25cf302d4e3
#   IWM-2017-05.parquet  193fe5120297f832622624d30bf3ab25d849123bd96e23db2992099358d0e69b
#   IWM-2017-06.parquet  59ec86b9613a579f1df58d2bca77056599d909c77229b3602bd17ff5ca9ac214
#   IWM-2019-06.parquet  8a9d1e7cdc9b5da693a4a620f2c51248268b575a2a8344c98cb2a8f2308d47db
#   QQQ-2019-02.parquet  3879f04b63e7bd07f2f583b268227d6425614d6104a9db85fbb6cd839bda0a20
#   SPY-2019-06.parquet  a92e4b6a4127016984537b9036b47f4ccf273bb433d800fd1055f67356c0f6cb
#   SPY-2020-03.parquet  345a3a67ff812513e88ca4fcbe0baa8f3acefd8444ffd258c9a40304d165770b
#   SPY-2024-12.parquet  c3f14325861dc7e08258ad45132e381a4abfd319c2487cae78573db5f206972a


def scratch_clip(bars: pd.DataFrame, atr) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """The record's scratch clip (cleanbars.py), reproduced: a bar's high (low) more than SPIKE_ATR
    ATR beyond the bar's own body and both neighbouring bars' extremes is clipped to the largest
    (smallest) of those. *bars* is a continuous tape, so a session's first and last bars are judged
    against the bars before and after it, as the scratch's tape did; *atr* is each bar's day's ATR
    (a scalar or one value per bar), and a bar whose ATR is unknown (NaN) is never clipped.
    Returns (high, low, flagged_high, flagged_low)."""
    o, h, lo, c = (bars[k].to_numpy(dtype=float) for k in ("open", "high", "low", "close"))
    atr = np.broadcast_to(np.asarray(atr, dtype=float), h.shape)
    body_hi, body_lo = np.maximum(o, c), np.minimum(o, c)
    ph, nh = np.r_[np.nan, h[:-1]], np.r_[h[1:], np.nan]
    pl, nl = np.r_[np.nan, lo[:-1]], np.r_[lo[1:], np.nan]
    cap_hi = np.fmax(body_hi, np.fmax(ph, nh))
    cap_lo = np.fmin(body_lo, np.fmin(pl, nl))
    up = (h - cap_hi) / atr
    dn = (cap_lo - lo) / atr
    flag_hi = (up > SPIKE_ATR) & np.isfinite(up)
    flag_lo = (dn > SPIKE_ATR) & np.isfinite(dn)
    return np.where(flag_hi, cap_hi, h), np.where(flag_lo, cap_lo, lo), flag_hi, flag_lo


def scratch_clip_flags(bars: pd.DataFrame, atr: float) -> int:
    """The count of bar-sides the scratch clip flags in *bars* at one ATR."""
    _, _, flag_hi, flag_lo = scratch_clip(bars, atr)
    return int(flag_hi.sum() + flag_lo.sum())


class ScratchTape:
    """One symbol's stored bars as the record's scratch read them, loaded once: every bar from
    09:30 to 15:59 ET of every day (so a half day's bars after its 13:00 close are on it), each
    with its high and low also as the scratch clip left them, clipped over the continuous tape at
    the ATR of the bar's day from the maps; indexed by session date."""

    def __init__(self, bars_dir: Path, symbol: str, atr_by_day: dict[str, float]):
        bars = trades.read_symbol_bars(bars_dir, symbol)
        local = bars["ts"].dt.tz_convert(ET)
        minute = (local.dt.hour * 60 + local.dt.minute).to_numpy()
        keep = (minute >= SCRATCH_FIRST_MINUTE) & (minute <= SCRATCH_LAST_MINUTE)
        tape = bars.loc[keep].reset_index(drop=True)
        day = local[keep].dt.tz_localize(None).to_numpy().astype("datetime64[D]")
        days, first, inverse = np.unique(day, return_index=True, return_inverse=True)
        labels = [str(d) for d in days]
        bounds = list(first) + [len(tape)]
        self.slices = {label: slice(bounds[i], bounds[i + 1]) for i, label in enumerate(labels)}
        atr = np.array([atr_by_day.get(label, np.nan) for label in labels], dtype=float)[inverse]
        high, low, flag_hi, flag_lo = scratch_clip(tape, atr)
        self.tape = tape.assign(clipped_high=high, clipped_low=low, flagged_high=flag_hi, flagged_low=flag_lo)

    def day(self, day: str, clipped: bool = False) -> pd.DataFrame:
        """The day's bars from 09:30 to 15:59 ET; with *clipped*, the clipped high and low."""
        part = self.tape.iloc[self.slices[day]]
        frame = part[["ts", "open", "high", "low", "close"]]
        if clipped:
            frame = frame.assign(high=part["clipped_high"].to_numpy(), low=part["clipped_low"].to_numpy())
        return frame.reset_index(drop=True)

    def session(self, day: str, clipped: bool = False) -> pd.DataFrame:
        """The command's session: 09:30 ET to lib.eastern_time.session_close (trades.session_bars)."""
        return trades.session_bars(self.day(day, clipped), day)

    def clipped_sides(self, day: str, through_1559: bool = False) -> list[tuple[pd.Timestamp, str, float, float]]:
        """(ts, side, stored, clipped) of each bar-side the scratch clip flags within the command's
        session of *day* (through 15:59 ET with *through_1559*)."""
        part = self.tape.iloc[self.slices[day]]
        if not through_1559:
            part = part[part["ts"] < pd.Timestamp(session_close(day))]
        out = []
        for row in part.itertuples():
            if row.flagged_high:
                out.append((row.ts, "high", row.high, row.clipped_high))
            if row.flagged_low:
                out.append((row.ts, "low", row.low, row.clipped_low))
        return out


def _side_bars(session: pd.DataFrame) -> tuple[rules.SideBars, int]:
    touched, flagged = trades.touch_columns(session, "raw")
    return rules.SideBars.from_frame(touched), flagged


def _without_opening_gap(bars: rules.SideBars, side: str, trigger: float) -> rules.SideBars:
    """The opened_through deviation: the first bar's open moved to the nearest price inside the
    trigger. confirmed-close-v1's opening-gap check is the only reader of the first bar's open (its
    fill is the open of a bar after a complete group, the filter and the stops read no open, and
    the exits read opens after the fill bar only), so the module's own group scan, fill, filter,
    stop and exits then run unchanged: the rule with the gap check off."""
    sign = rules.direction_sign(side)
    opens = bars.open.copy()
    opens[0] = np.nextafter(trigger, -sign * np.inf)
    return dataclasses.replace(bars, open=opens)


def _counting_bars(bars: rules.SideBars) -> rules.SideBars:
    """The bar_index_entry_minute deviation: each bar's minute after 09:30 replaced by its index
    from the open, as exp3.py counted (its entry_min is the fill bar's index e): the module's entry
    minute, its 120-minute entry cutoff and the day-type filter's 60-minute mark then count bars,
    and nothing else reads the minute."""
    return dataclasses.replace(bars, minute=np.arange(len(bars)))


def rerun_side(causes, tape: ScratchTape, record: dict, side: str) -> dict:
    """The command's ledger row for one side (trades.run_side: the module's rules in the command's
    order) with each deviation in *causes* applied together: half_day_after_close reads the day's
    stored bars through 15:59 ET instead of the session, flagged_bar the clipped bars,
    opened_through switches the opening-gap check off, bar_index_entry_minute counts bars where
    the module counts minutes, and structural_floor moves the brief's stop to at least 0.10 ATR
    from the fill (by the module's own floor, five-minute-floored-v1's, taken from the brief's
    stop)."""
    causes = frozenset([causes] if isinstance(causes, str) else causes)
    unknown = causes - set(CAUSES)
    if unknown:
        raise ValueError(f"unknown causes {sorted(unknown)}")
    day = record["day"]
    clipped = "flagged_bar" in causes
    through_1559 = "half_day_after_close" in causes
    frame = tape.day(day, clipped) if through_1559 else tape.session(day, clipped)
    bars, flagged = _side_bars(frame)
    if clipped:
        flagged = len(tape.clipped_sides(day, through_1559=through_1559))
    if "opened_through" in causes:
        bars = _without_opening_gap(bars, side, record["sides"][side]["trigger"])
    if "bar_index_entry_minute" in causes:
        bars = _counting_bars(bars)
    row = trades.run_side(bars, side, record, CHOICES, "raw", flagged)
    brief_stop = record["sides"][side]["stop"]
    if "structural_floor" not in causes or row["entry_status"] != "entered" or brief_stop is None:
        return row
    floored = rules.stop_five_minute_floored(side, fill=row["fill"], group_extreme=float(brief_stop),
                                             atr=float(record["atr"])).stop
    moved = copy.deepcopy(record)
    moved["sides"][side]["stop"] = floored
    return trades.run_side(bars, side, moved, CHOICES, "raw", flagged)


def applicable_causes(tape: ScratchTape, record: dict, side: str, expected: Optional[pd.Series]) -> list[str]:
    """The causes whose condition holds for one side of one session, in CAUSES order: only these
    are tried, alone and together."""
    day = record["day"]
    session = tape.session(day)
    sign = rules.direction_sign(side)
    out = []
    trigger = record["sides"][side]["trigger"]
    if trigger is not None and sign * (float(session["open"].iloc[0]) - float(trigger)) >= 0:
        out.append("opened_through")
    close = pd.Timestamp(session_close(day)).tz_convert(ET)
    if (close.hour, close.minute) == (13, 0):
        out.append("half_day_after_close")
    if expected is not None:
        risk_atr = sign * (float(expected["fill"]) - float(expected["stop"])) / float(expected["atr"])
        if abs(risk_atr - SCRATCH_MIN_RISK_ATR) <= FLOOR_TOLERANCE:
            out.append("structural_floor")
    if len(isolated_prints(tape.day(day))[0]) or tape.clipped_sides(day, through_1559=True):
        out.append("flagged_bar")
    minute = rules.SideBars.from_frame(trades.touch_columns(session, "raw")[0]).minute
    if (minute != np.arange(len(minute))).any():
        out.append("bar_index_entry_minute")
    return out


def in_record_columns(row: dict, brief_stop: float) -> tuple[float, float]:
    """A traded row's (fill, stop) as the record's columns hold them: the brief's stop, and the
    brief's stop plus the row's risk (see the section note)."""
    return float(brief_stop) + (float(row["fill"]) - float(row["stop"])), float(brief_stop)


def reproduces(row: dict, expected: Optional[pd.Series], brief_stop: Optional[float]) -> bool:
    """Whether a ledger row is the record's: not traded where the record has no row; else traded
    with the record's entry minute, its fill and stop in the record's columns and T1 (to the price
    tolerance), its three R (to R_TOLERANCE) and its rung reached (hold-v1's max_rung against the
    record's max_rung, equal): the comparisons trades.reconcile makes."""
    if expected is None:
        return not row["traded"]
    if not row["traded"]:
        return False
    fill, stop = in_record_columns(row, brief_stop)
    pairs = [(expected["entry_min"], row["entry_min"], 0), (expected["fill"], fill, trades.PRICE_TOLERANCE),
             (expected["stop"], stop, trades.PRICE_TOLERANCE), (expected["T1"], row["T1"], trades.PRICE_TOLERANCE)]
    pairs += [(expected[theirs], row[mine], trades.R_TOLERANCE) for theirs, mine in trades.R_COLUMNS.items()]
    pairs += [(expected[theirs], row[mine], 0) for theirs, mine in trades.RUNG_COLUMNS.items()]
    return all(trades._close(theirs, mine, tolerance) for theirs, mine, tolerance in pairs)


def check_record_stops(expected: pd.DataFrame, maps: dict) -> None:
    """The premise of the record-column comparison: every record row's stop, trigger and T1 are
    its map's brief stop, trigger and first target."""
    wrong = []
    for row in expected.itertuples():
        side = maps[row.symbol][row.day]["sides"][row.side]
        brief = (side["stop"], side["trigger"], side["targets"][0]["price"] if side["targets"] else None)
        if any(b is None or abs(float(b) - float(v)) > trades.PRICE_TOLERANCE
               for b, v in zip(brief, (row.stop, row.trigger, row.T1))):
            wrong.append(f"{row.symbol} {row.day} {row.side}: record {row.stop}/{row.trigger}/{row.T1}, map {brief}")
    assert wrong == [], "\n".join(wrong)


def _describe(row: Optional[dict], brief_stop: Optional[float] = None) -> str:
    if row is None:
        return "no row"
    if not row["traded"]:
        return f"not traded ({row['entry_status']}/{row['skip_reason']})"
    text = (f"entry_min {row['entry_min']:g} fill {row['fill']:.4f} stop {row['stop']:.4f} T1 {row['T1']:.4f} "
            f"R t1 {row['t1_or_loss_r']:+.3f} ratchet {row['ratchet_r']:+.3f} hold {row['hold_r']:+.3f}"
            f" rung {row['hold_max_rung']:g}")
    if brief_stop is not None and not trades._close(row["stop"], brief_stop, trades.PRICE_TOLERANCE):
        fill, stop = in_record_columns(row, brief_stop)
        text += f" (in the record's columns fill {fill:.4f} stop {stop:.4f})"
    return text


def _describe_record(expected: Optional[pd.Series]) -> str:
    if expected is None:
        return "no trade"
    return (f"entry_min {expected['entry_min']:g} fill {expected['fill']:.4f} stop {expected['stop']:.4f} "
            f"T1 {expected['T1']:.4f} R t1 {expected['exit_t1_or_loss_r']:+.3f} ratchet {expected['ratchet_r']:+.3f} "
            f"hold {expected['hold_r']:+.3f} rung {expected['max_rung']:g}")


def explain_differences(ledger: pd.DataFrame, expected: pd.DataFrame, maps_path: Path,
                        bars_dir: Path) -> list[dict]:
    """One entry per (symbol, day, side) that trades.reconcile finds different from the record:
    its kind (missing, value or extra), the causes whose condition holds, and the smallest sets of
    them whose deviations, applied together in one rerun, reproduce the record (``candidates``,
    tried by size: every single cause, then every pair, and so on). The row is explained by
    ``cause_set`` when exactly one set of that size reproduces it."""
    differences = trades.reconcile(ledger, expected)
    by_row: dict[tuple, list[dict]] = {}
    for d in differences:
        by_row.setdefault((d["symbol"], d["day"], d["side"]), []).append(d)
    maps = trades.read_maps(maps_path)
    check_record_stops(expected, maps)
    record_rows = expected.set_index(["symbol", "day", "side"])
    commands = ledger.set_index(["symbol", "day", "side"])
    tapes: dict[str, ScratchTape] = {}
    out = []
    for key in sorted(by_row):
        symbol, day, side = key
        if symbol not in tapes:
            tapes[symbol] = ScratchTape(bars_dir, symbol, {d: r["atr"] for d, r in maps[symbol].items()})
        tape, record = tapes[symbol], maps[symbol][day]
        brief_stop = record["sides"][side]["stop"]
        exp = record_rows.loc[key] if key in record_rows.index else None
        has_bars = day in tape.slices  # a day with no stored bar: no cause can be checked
        applicable = applicable_causes(tape, record, side, exp) if has_bars else []
        reruns: dict[tuple, dict] = {}
        candidates: list[tuple] = []
        for size in range(1, len(applicable) + 1):
            for combo in itertools.combinations(applicable, size):
                reruns[combo] = rerun_side(combo, tape, record, side)
                if reproduces(reruns[combo], exp, brief_stop):
                    candidates.append(combo)
            if candidates:
                break
        out.append({
            "key": key, "kind": by_row[key][0]["kind"], "columns": [d["column"] for d in by_row[key]],
            "applicable": applicable, "reruns": reruns, "expected": exp, "brief_stop": brief_stop,
            "command": commands.loc[key].to_dict() if key in commands.index else None,
            "candidates": candidates, "cause_set": candidates[0] if len(candidates) == 1 else None,
            "clipped": tape.clipped_sides(day, through_1559=True) if has_bars else [],
            "isolated": ([(r.ts, r.side, r.observed) for r in isolated_prints(tape.day(day))[0].itertuples()]
                         if has_bars else []),
        })
    return out


def cause_label(entry: dict) -> str:
    """A row's cause set as printed (causes in CAUSES order, joined by +), or why it has none."""
    if entry["cause_set"] is not None:
        return "+".join(entry["cause_set"])
    return "AMBIGUOUS" if entry["candidates"] else "UNEXPLAINED"


def report_lines(explained: list[dict]) -> tuple[list[str], Counter]:
    lines, counts = [], Counter()
    for entry in explained:
        symbol, day, side = entry["key"]
        label = cause_label(entry)
        counts[label] += 1
        line = (f"{label} | {symbol} {day} {side} {entry['kind']} ({','.join(entry['columns'])})"
                f" | conditions {','.join(entry['applicable']) or 'none'}"
                f"\n    record  {_describe_record(entry['expected'])}"
                f"\n    command {_describe(entry['command'])}")
        for combo, row in entry["reruns"].items():
            if len(combo) == 1 or combo in entry["candidates"]:
                line += f"\n    rerun {'+'.join(combo):45s} {_describe(row, entry['brief_stop'])}"
        if len(entry["candidates"]) > 1:
            line += "\n    reproduced equally by: " + " or ".join("+".join(c) for c in entry["candidates"])
        flagged = [f"{pd.Timestamp(ts).tz_convert(ET):%H:%M} {s} {stored:g}->{clipped:g} (clip)"
                   for ts, s, stored, clipped in entry["clipped"]]
        flagged += [f"{pd.Timestamp(ts).tz_convert(ET):%H:%M} {s} {observed:g} (isolated_prints)"
                    for ts, s, observed in entry["isolated"]]
        if flagged:
            line += "\n    flagged bar-sides through 15:59: " + "; ".join(flagged)
        lines.append(line)
    return lines, counts


def _report(explained: list[dict]) -> tuple[str, Counter]:
    lines, counts = report_lines(explained)
    unexplained = counts["UNEXPLAINED"] + counts["AMBIGUOUS"]
    head = (f"{len(explained)} rows differ from the record; {unexplained} unexplained; per cause set: "
            + ", ".join(f"{label} {n}" for label, n in counts.most_common()))
    return head + "\n" + "\n".join(lines) + "\n", counts


def _assert_explained(explained: list[dict]) -> Counter:
    text, counts = _report(explained)
    print("\n" + text)
    unexplained = [line for entry, line in zip(explained, report_lines(explained)[0]) if entry["cause_set"] is None]
    assert unexplained == [], f"{len(unexplained)} rows no single smallest cause set explains:\n" + "\n".join(unexplained)
    return counts


def test_reconcile_compares_the_rung_reached_as_well_as_r():
    """#2172: a row with every price and R equal to the record's but a different rung reached is a
    difference. The record's max_rung is exp3.py's shared rung counter at the bar its last open
    exit mode closed; every mode's stop is the original stop or tighter, so that is hold-v1's
    exit, and the ledger's hold_max_rung is the column compared."""
    record = pd.DataFrame([{"symbol": "IWM", "day": "2026-03-02", "side": "CALL", "entry_min": 10, "fill": 100.2,
                            "stop": 99.2, "T1": 101.0, "exit_t1_or_loss_r": 0.8, "ratchet_r": 0.5, "hold_r": 0.5,
                            "max_rung": 3}])
    row = {"symbol": "IWM", "day": "2026-03-02", "side": "CALL", "traded": True, "entry_status": "entered",
           "skip_reason": "", "entry_min": 10, "fill": 100.2, "stop": 99.2, "T1": 101.0,
           "t1_or_loss_r": 0.8, "ratchet_r": 0.5, "hold_r": 0.5, "hold_max_rung": 3}
    assert trades.reconcile(pd.DataFrame([row]), record) == []
    differences = trades.reconcile(pd.DataFrame([dict(row, hold_max_rung=1)]), record)
    assert [(d["column"], d["expected"], d["actual"]) for d in differences] == [("max_rung", 3, 1)]
    assert not reproduces(dict(row, hold_max_rung=1), record.iloc[0], 99.2)
    assert reproduces(row, record.iloc[0], 99.2)


def test_scratch_clip_reproduction():
    bars = pd.DataFrame({"open": [100.0, 100.0, 100.0], "high": [100.1, 101.0, 100.1],
                         "low": [99.9, 99.9, 99.9], "close": [100.0, 100.0, 100.0]})
    assert scratch_clip_flags(bars, atr=2.0) == 1   # 0.9 / 2.0 = 0.45 ATR past both neighbours and the body
    assert scratch_clip_flags(bars, atr=4.0) == 0   # 0.225 ATR: under the clip
    high, low, flag_hi, flag_lo = scratch_clip(bars, 2.0)
    assert list(high) == [100.1, 100.1, 100.1] and list(low) == [99.9, 99.9, 99.9]  # clipped to the neighbours
    assert list(flag_hi) == [False, True, False] and not flag_lo.any()
    # An unknown ATR never clips; a session's first bar is judged against the bar before it on the tape.
    assert scratch_clip_flags(bars, atr=np.nan) == 0
    tape = pd.DataFrame({"open": [100.0, 100.0, 100.0], "high": [101.0, 101.0, 100.1],
                         "low": [99.9, 99.9, 99.9], "close": [100.0, 100.0, 100.0]})
    _, _, flag_hi, _ = scratch_clip(tape, np.array([np.nan, 2.0, 2.0]))
    assert not flag_hi[1]  # the prior day's last bar reached 101.0 too: not isolated
    _, _, flag_hi, _ = scratch_clip(tape.iloc[1:].reset_index(drop=True), 2.0)
    assert flag_hi[0]      # the same bar with no bar before it is flagged


def test_without_opening_gap_switches_off_only_the_gap_check():
    rows = [(101.0, 101.0, 101.0, 101.0)] * 5 + [(101.2, 101.3, 101.1, 101.2)] * 5
    ts = pd.date_range("2026-11-17 14:30", periods=len(rows), freq="1min", tz="UTC")
    frame = pd.DataFrame(rows, columns=["open", "high", "low", "close"]).assign(ts=ts)
    bars, _ = _side_bars(frame)
    assert rules.entry_confirmed_close(bars, "CALL", 100.5).status == "opened_through"
    e = rules.entry_confirmed_close(_without_opening_gap(bars, "CALL", 100.5), "CALL", 100.5)
    assert e.status == "entered" and e.fill_bar == 5 and e.fill == pytest.approx(101.2)
    assert bars.open[0] == 101.0  # the session's own bars are not changed


def test_record_columns_compare_the_floored_stop_as_the_record_wrote_it():
    """A floored rerun (fill 100.00, stop 99.80, risk 0.10 ATR at ATR 2.0) in the record's columns
    is the brief's stop 99.90 and 99.90 + 0.20; a rerun on the brief's stop is its own fill and stop."""
    floored = {"fill": 100.0, "stop": 99.8}
    assert in_record_columns(floored, 99.9) == (pytest.approx(100.1), 99.9)
    unmoved = {"fill": 100.0, "stop": 99.9}
    assert in_record_columns(unmoved, 99.9) == (pytest.approx(100.0), 99.9)


def test_counting_bars_counts_from_the_open_where_the_module_counts_minutes():
    """On a session missing bars (no bar from 09:35 to 09:48, as on SPY 2020-03-09) the module's
    entry minute is the fill bar's minute after 09:30 and the record's is its index."""
    rows = [(100.0, 100.0, 100.0, 100.0)] * 5 + [(101.0, 101.0, 101.0, 101.0)] * 10
    minutes = list(range(5)) + list(range(19, 29))
    ts = pd.Timestamp("2026-11-17 14:30", tz="UTC") + pd.to_timedelta(minutes, unit="min")
    frame = pd.DataFrame(rows, columns=["open", "high", "low", "close"]).assign(ts=ts)
    bars, _ = _side_bars(frame)
    e = rules.entry_confirmed_close(bars, "CALL", 100.5)
    assert e.status == "entered" and e.fill_bar == 10 and e.entry_min == 24
    counted = _counting_bars(bars)
    c = rules.entry_confirmed_close(counted, "CALL", 100.5)
    assert c.fill_bar == 10 and c.entry_min == 10 and c.fill == e.fill
    assert list(bars.minute[:6]) == [0, 1, 2, 3, 4, 19]  # the session's own bars are not changed


# The fixture's sessions and the smallest cause set that explains the one row on each that differs
# from the record: one session of each of the five causes (the floored QQQ 2019-02-04 CALL, and the
# halt session SPY 2020-03-09, which also opened through its PUT trigger) and one that needs two.
FIXTURE_CAUSE_SETS = {
    ("IWM", "2017-06-01", "CALL"): ("opened_through",),
    ("SPY", "2024-12-24", "CALL"): ("half_day_after_close",),
    ("QQQ", "2019-02-04", "CALL"): ("structural_floor",),
    ("SPY", "2019-06-20", "PUT"): ("flagged_bar",),
    ("SPY", "2020-03-09", "PUT"): ("opened_through", "bar_index_entry_minute"),
    ("IWM", "2019-06-04", "CALL"): ("opened_through", "flagged_bar"),
}


def test_reconcile_causes(tmp_path):
    """Item 8 over the committed fixture, always: each row that differs from the record explained
    by exactly its smallest cause set, every one of the five causes among them."""
    maps = RECONCILE / "maps"
    ledger, _ = _run_trades(tmp_path, maps=maps, bars=RECONCILE / "bars", touch="raw")
    sessions = {(symbol, day) for symbol, days in trades.read_maps(maps).items() for day in days}
    assert sessions == {(symbol, day) for symbol, day, _ in FIXTURE_CAUSE_SETS}
    record = pd.read_csv(EXPECTED, comment="#")
    expected = record[[(s, d) in sessions for s, d in zip(record.symbol, record.day)]].reset_index(drop=True)
    explained = explain_differences(ledger, expected, maps, RECONCILE / "bars")
    _assert_explained(explained)
    assert {entry["key"]: entry["cause_set"] for entry in explained} == FIXTURE_CAUSE_SETS
    assert {cause for causes in FIXTURE_CAUSE_SETS.values() for cause in causes} == set(CAUSES)
    assert {entry["key"]: entry["kind"] for entry in explained} == {
        ("IWM", "2017-06-01", "CALL"): "missing", ("SPY", "2024-12-24", "CALL"): "value",
        ("QQQ", "2019-02-04", "CALL"): "value", ("SPY", "2019-06-20", "PUT"): "extra",
        ("SPY", "2020-03-09", "PUT"): "missing", ("IWM", "2019-06-04", "CALL"): "missing"}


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
    explained = explain_differences(ledger, expected, maps, bars_dir)
    (out / "reconciliation.txt").write_text(_report(explained)[0])
    _assert_explained(explained)
