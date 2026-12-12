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

import contextlib
import copy
import dataclasses
import hashlib
import itertools
import json
import os
from collections import Counter
from pathlib import Path
from typing import Optional
from unittest import mock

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


def _run_trades(out: Path, maps=FIXTURES / "maps", bars=FIXTURES / "bars", touch="raw", stop="structural-v1",
                entry="confirmed-close-v1", ladder=None, trigger=None, levels=None, reentry=None, exits=EXITS):
    argv = ["--maps", str(maps), "--bars-dir", str(bars), "--entry", entry,
            "--filter", "day-type-v1", "--stop", stop, "--exits", exits, "--touch", touch, "--out", str(out)]
    if ladder is not None:
        argv += ["--ladder", ladder]
    if trigger is not None:
        argv += ["--trigger", trigger]
    if levels is not None:
        argv += ["--levels", levels]
    if reentry is not None:
        argv += ["--reentry", reentry]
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


# ─── 7a. The variants: clean bars, the any-open entry, the ladders, #2190 ──
#
# Spec: the level study variants spec (Design 1, 2, 3 and 5). The sessions below are written by
# hand: one bar a minute from 09:30 ET to the close, each (open, high, low, close).

# The ledger's columns on main (92aebe35), in order. The variants spec adds three after them.
MAIN_COLUMNS = (
    "symbol,day,side,atr,trigger,brief_stop,n_bars,entry_rule,entry_status,skip_reason,traded,entry_min,fill,"
    "confirm_bar,filter_rule,opposite_first_touch_bar,range_so_far_atr,stop_rule,stop,risk_atr,T1,T2,T3,exit_rules,"
    "touch_source,touch_flagged,t1_or_loss_exit_bar,t1_or_loss_exit_price,t1_or_loss_exit_reason,t1_or_loss_r,"
    "t1_or_loss_max_rung,t1_or_loss_mfe_r,ratchet_exit_bar,ratchet_exit_price,ratchet_exit_reason,ratchet_r,"
    "ratchet_max_rung,ratchet_mfe_r,hold_exit_bar,hold_exit_price,hold_exit_reason,hold_r,hold_max_rung,hold_mfe_r"
).split(",")
NEW_COLUMNS = ["opened_through", "ladder_rule", "ladder_source"]
# The reruns spec's columns, after those (its plan's open point 2).
RERUN_COLUMNS = ["trigger_rule", "level_set", "trigger_names", "ladder_rungs", "attempt", "reentry_rule"]
CLEAN = "touch-extremes-v1"
SESSION_MINUTES = 390


def _bar(price: float) -> tuple[float, float, float, float]:
    """A quiet bar: open and close at *price*, two cents of wick each way."""
    return (price, round(price + 0.02, 2), round(price - 0.02, 2), price)


def _steps(*legs: tuple[int, float]) -> list[tuple[float, float, float, float]]:
    """A session of quiet bars: (count, price) legs in order."""
    rows = [_bar(price) for count, price in legs for _ in range(count)]
    assert len(rows) == SESSION_MINUTES, len(rows)
    return rows


def _map(symbol: str, day: str, call: dict, put: dict, atr: float = 2.0, **extra) -> dict:
    def side(spec: dict) -> dict:
        return {"trigger": spec["trigger"], "stop": spec["stop"],
                "targets": [{"price": price} for price in spec.get("targets", [])]}
    return {"symbol": symbol, "day": day, "atr": atr, "sides": {"CALL": side(call), "PUT": side(put)}, **extra}


def _write_inputs(root: Path, sessions: dict, records: list[dict]) -> tuple[Path, Path]:
    """Write hand-made sessions ({(symbol, day): rows}) as <SYMBOL>-YYYY-MM.parquet bars and
    *records* as a maps ledger. Returns (maps dir, bars dir)."""
    maps, bars = root / "maps", root / "bars"
    maps.mkdir(parents=True)
    bars.mkdir(parents=True)
    by_file: dict[tuple, list[pd.DataFrame]] = {}
    for (symbol, day), rows in sessions.items():
        ts = pd.Timestamp(f"{day} 09:30", tz="America/New_York") + pd.to_timedelta(range(len(rows)), unit="min")
        frame = pd.DataFrame(rows, columns=["open", "high", "low", "close"]).assign(ts=ts.tz_convert("UTC"))
        by_file.setdefault((symbol, day[:7]), []).append(frame)
    for (symbol, month), frames in by_file.items():
        pd.concat(frames, ignore_index=True).sort_values("ts").to_parquet(bars / f"{symbol}-{month}.parquet", index=False)
    by_symbol: dict[str, list[dict]] = {}
    for record in records:
        by_symbol.setdefault(record["symbol"], []).append(record)
    for symbol, lines in by_symbol.items():
        (maps / f"{symbol}.jsonl").write_text("".join(json.dumps(line) + "\n" for line in lines))
    return maps, bars


CALL_SIDE = {"trigger": 100.5, "stop": 99.5, "targets": [102.0, 103.0]}
PUT_SIDE = {"trigger": 99.0, "stop": 100.0, "targets": [98.0]}


def _wick_to_t1_session() -> list:
    """Bars 6-10 close above the CALL trigger 100.5, so the CALL fills at bar 11's open (100.7).
    The 10:20 bar's high is one print at 102.3, above T1 102.0, with the bars around it at 100.7."""
    rows = _steps((5, 100.0), (385, 100.7))
    rows[50] = (100.7, 102.3, 100.68, 100.7)
    return rows


def _wick_to_opposite_trigger_session() -> list:
    """The same CALL entry. The 09:32 bar's low is one print at 98.5, below the PUT trigger 99.0,
    with the bars around it at 100.0: before the CALL's fill."""
    rows = _steps((5, 100.0), (385, 100.7))
    rows[2] = (100.0, 100.02, 98.5, 100.0)
    return rows


@pytest.fixture()
def wick_inputs(tmp_path):
    sessions = {("ABC", "2026-11-17"): _wick_to_t1_session(),
                ("ABC", "2026-11-18"): _wick_to_opposite_trigger_session()}
    records = [_map("ABC", "2026-11-17", CALL_SIDE, PUT_SIDE), _map("ABC", "2026-11-18", CALL_SIDE, PUT_SIDE)]
    return _write_inputs(tmp_path / "in", sessions, records)


def _rows(ledger: pd.DataFrame) -> dict:
    return {(row.day, row.side): row for row in ledger.itertuples()}


def test_touch_extremes_source_fills_touches_from_the_helper(wick_inputs):
    """--touch touch-extremes-v1: each session's touch_high and touch_low are
    lib.bar_prints.touch_extremes' over that session's regular-session bars, and the flagged
    count is its flagged bar-sides."""
    from lib.bar_prints import TOUCH_RULE_VERSION, touch_extremes

    assert trades.TOUCH_SOURCES == ("raw", "touch-extremes-v1") and TOUCH_RULE_VERSION == CLEAN
    _, bars_dir = wick_inputs
    session = trades.read_session_bars(bars_dir, "ABC", "2026-11-17")
    assert len(session) == SESSION_MINUTES
    touched, flagged = trades.touch_columns(session, CLEAN)
    judged = touch_extremes(session)
    assert judged["judged"].all()
    assert touched["touch_high"].tolist() == judged["touch_high"].tolist()
    assert touched["touch_low"].tolist() == judged["touch_low"].tolist()
    assert flagged == 1 and int(judged["high_flagged"].sum()) == 1 and int(judged["low_flagged"].sum()) == 0
    assert touched["touch_high"].iloc[50] == pytest.approx(100.7) and touched["high"].iloc[50] == pytest.approx(102.3)
    # The stored columns are kept: fills read the stored open and close.
    for column in ("ts", "open", "high", "low", "close"):
        assert touched[column].equals(session[column]), column
    raw, raw_flagged = trades.touch_columns(session, "raw")
    assert raw["touch_high"].equals(session["high"]) and raw["touch_low"].equals(session["low"]) and raw_flagged == 0
    with pytest.raises(ValueError):
        trades.touch_columns(session, "touch-extremes")


def test_a_flagged_wick_to_t1_is_reached_on_raw_bars_and_not_on_clean_bars(wick_inputs, tmp_path):
    maps, bars = wick_inputs
    raw, raw_manifest = _run_trades(tmp_path / "raw", maps=maps, bars=bars, touch="raw")
    clean, clean_manifest = _run_trades(tmp_path / "clean", maps=maps, bars=bars, touch=CLEAN)
    assert raw_manifest["touch"] == "raw" and clean_manifest["touch"] == CLEAN
    assert len(raw) == len(clean) == 4
    assert set(raw.touch_source) == {"raw"} and set(raw.touch_flagged) == {0}
    assert set(clean.touch_source) == {CLEAN}
    assert set(clean.touch_flagged) == {1}   # one flagged bar-side in each session, on every row
    r, c = _rows(raw)[("2026-11-17", "CALL")], _rows(clean)[("2026-11-17", "CALL")]
    assert r.traded and c.traded
    # Raw: the print at 102.3 is a touch of T1 102.0.
    assert r.hold_max_rung == 1 and r.t1_or_loss_exit_reason == "target" and r.t1_or_loss_exit_bar == 50
    assert r.t1_or_loss_r == pytest.approx((102.0 - 100.7) / (100.7 - 99.5))
    assert r.ratchet_exit_reason == "ratchet_stop" and r.ratchet_exit_bar == 51 and r.ratchet_r == pytest.approx(0.0)
    # Clean: the flagged high walks the bar's body, 100.7. T1 is never touched.
    assert c.hold_max_rung == 0 and c.ratchet_max_rung == 0 and c.t1_or_loss_max_rung == 0
    assert c.t1_or_loss_exit_reason == "close" and c.t1_or_loss_exit_bar == 389
    assert c.t1_or_loss_r == pytest.approx(0.0) and c.ratchet_exit_reason == "close" and c.hold_exit_reason == "close"
    assert c.hold_mfe_r == pytest.approx(0.02 / 1.2) and r.hold_mfe_r == pytest.approx(1.6 / 1.2)


def test_a_flagged_wick_to_the_opposite_trigger_skips_the_side_on_raw_bars_only(wick_inputs, tmp_path):
    maps, bars = wick_inputs
    raw, _ = _run_trades(tmp_path / "raw", maps=maps, bars=bars, touch="raw")
    clean, _ = _run_trades(tmp_path / "clean", maps=maps, bars=bars, touch=CLEAN)
    r, c = _rows(raw)[("2026-11-18", "CALL")], _rows(clean)[("2026-11-18", "CALL")]
    # Raw: the print at 98.5 is a touch of the PUT trigger 99.0 at 09:32, before the 09:40 fill.
    assert r.entry_status == "entered" and r.skip_reason == "opposite_printed_first" and not r.traded
    assert r.opposite_first_touch_bar == 2 and np.isnan(r.ratchet_r)
    # Clean: the flagged low walks the bar's body, so the opposite trigger never printed.
    assert c.entry_status == "entered" and c.traded and np.isnan(c.opposite_first_touch_bar)
    assert (c.skip_reason if isinstance(c.skip_reason, str) else "") == ""
    assert c.ratchet_exit_reason == "close" and c.ratchet_r == pytest.approx(0.0) and c.hold_max_rung == 0
    assert c.range_so_far_atr == pytest.approx((100.72 - 99.98) / 2.0)
    assert r.range_so_far_atr == pytest.approx((100.72 - 98.5) / 2.0)


def test_the_entry_is_the_same_under_the_two_touch_sources(wick_inputs, tmp_path):
    """confirmed-close-v1 reads closes and opens only: on both sessions the status, the confirming
    bar, the fill bar and the fill are the same on raw and on clean bars."""
    maps, bars = wick_inputs
    raw, _ = _run_trades(tmp_path / "raw", maps=maps, bars=bars, touch="raw")
    clean, _ = _run_trades(tmp_path / "clean", maps=maps, bars=bars, touch=CLEAN)
    for key, r in _rows(raw).items():
        c = _rows(clean)[key]
        assert r.entry_status == c.entry_status, key
        if key[1] == "CALL":
            assert r.entry_status == "entered" and (r.confirm_bar, r.entry_min, r.fill) == (9, 10, 100.7), key
            assert (c.confirm_bar, c.entry_min, c.fill) == (9, 10, 100.7), key
        else:
            assert r.entry_status == "no_cross" and np.isnan(r.fill) and np.isnan(c.fill), key


def test_clean_bars_refuse_a_session_with_an_unjudged_bar(tmp_path):
    """A stored session is whole, so the helper judges every bar. One that stops a minute short
    of its close leaves its last bar unjudged: the clean run refuses it by name; the raw run,
    which judges nothing, still runs it."""
    short = _wick_to_t1_session()[:-1]   # no 15:59 bar: the 15:58 bar has no follower before the close
    maps, bars = _write_inputs(tmp_path / "in", {("ABC", "2026-11-17"): short},
                               [_map("ABC", "2026-11-17", CALL_SIDE, PUT_SIDE)])
    with pytest.raises(ValueError, match=r"ABC 2026-11-17.*unjudged.*15:58"):
        _run_trades(tmp_path / "clean", maps=maps, bars=bars, touch=CLEAN)
    assert not (tmp_path / "clean" / "trades.csv").exists()
    raw, _ = _run_trades(tmp_path / "raw", maps=maps, bars=bars, touch="raw")
    assert len(raw) == 2 and set(raw.n_bars) == {389}


def test_clean_bars_refuse_a_flagged_bar_with_no_price_inside_its_minute(tmp_path):
    """A flagged one-price bar has no touch value under touch-extremes-v1 (NaN: it touches
    nothing). The rules take no NaN touch, so the session is refused by name, never walked on the
    stored print or on a made-up value (CLAUDE.md 3.7)."""
    rows = _steps((5, 100.0), (385, 100.7))
    rows[50] = (102.3, 102.3, 102.3, 102.3)
    maps, bars = _write_inputs(tmp_path / "in", {("ABC", "2026-11-17"): rows},
                               [_map("ABC", "2026-11-17", CALL_SIDE, PUT_SIDE)])
    with pytest.raises(ValueError, match=r"ABC 2026-11-17.*10:20.*no touch value"):
        _run_trades(tmp_path / "clean", maps=maps, bars=bars, touch=CLEAN)


def test_opened_through_column(tmp_path):
    """opened_through: true when the session's first bar opens at or beyond the side's trigger,
    false otherwise, empty when the side has no trigger or no bars. It does not depend on the
    entry rule, so the cohort can be read out of either run."""
    opens_above = _steps((390, 100.7))   # opens above the CALL trigger 100.5 and stays there
    sessions = {("ABC", "2026-11-17"): opens_above, ("ABC", "2026-11-18"): _steps((5, 100.0), (385, 100.7))}
    records = [
        _map("ABC", "2026-11-17", CALL_SIDE, PUT_SIDE),
        _map("ABC", "2026-11-18", CALL_SIDE, dict(PUT_SIDE, trigger=None)),
        _map("ABC", "2026-11-19", CALL_SIDE, PUT_SIDE),                        # no stored bar that day
        _map("ABC", "2026-11-20", CALL_SIDE, PUT_SIDE, status="stale_daily"),  # no map to trade
    ]
    maps, bars = _write_inputs(tmp_path / "in", sessions, records)
    for entry in ("confirmed-close-v1", "confirmed-close-any-open-v1"):
        ledger, manifest = _run_trades(tmp_path / entry, maps=maps, bars=bars, entry=entry)
        assert list(ledger.columns) == MAIN_COLUMNS + NEW_COLUMNS + RERUN_COLUMNS
        assert manifest["rules"]["entry"] == entry and set(ledger.entry_rule) == {entry}
        rows = _rows(ledger)
        assert rows[("2026-11-17", "CALL")].opened_through is True
        assert rows[("2026-11-17", "PUT")].opened_through is False
        assert rows[("2026-11-18", "CALL")].opened_through is False
        for key, reason in ((("2026-11-18", "PUT"), "no_trigger"), (("2026-11-19", "CALL"), "no_bars"),
                            (("2026-11-19", "PUT"), "no_bars"), (("2026-11-20", "CALL"), "stale_daily"),
                            (("2026-11-20", "PUT"), "stale_daily")):
            assert rows[key].skip_reason == reason and pd.isna(rows[key].opened_through), key
    v1 = _rows(pd.read_csv(tmp_path / "confirmed-close-v1" / "trades.csv"))
    any_open = _rows(pd.read_csv(tmp_path / "confirmed-close-any-open-v1" / "trades.csv"))
    # The session that opens through its CALL trigger: production's rule never enters it, the
    # variant fills at the 09:35 open after bars 1-5 close above the trigger.
    assert v1[("2026-11-17", "CALL")].skip_reason == "opened_through" and not v1[("2026-11-17", "CALL")].traded
    entered = any_open[("2026-11-17", "CALL")]
    assert entered.entry_status == "entered" and entered.traded and entered.opened_through is True
    assert (entered.confirm_bar, entered.entry_min, entered.fill) == (4, 5, 100.7)
    # Every side that does not open through its trigger is the same row under the two rules.
    for key in v1:
        if key != ("2026-11-17", "CALL"):
            a, b = v1[key]._asdict(), any_open[key]._asdict()
            for column in set(a) - {"Index", "entry_rule"}:
                assert (pd.isna(a[column]) and pd.isna(b[column])) or a[column] == b[column], (key, column)


BLANK_PUT = {"trigger": 99.5, "stop": 100.5, "targets": []}
CENSUS_GUIDES = {"up": [101.0, 102.0], "down": [99.8, 99.0, 98.0, 97.0, 96.0]}


def _rungs(prices: list) -> list[dict]:
    return [{"name": f"rung{i}", "price": price, "cents": round(price * 100)} for i, price in enumerate(prices)]


def _ladder_inputs(root: Path, guides) -> tuple[Path, Path]:
    """Two sessions. 2026-11-17: the CALL (map targets 102.0 and 103.0) fills at 09:40 and holds
    to the close. 2026-11-18: the PUT (no map target) fills at 09:40 at 99.2 and the tape steps
    down to 98.9 at 10:30, through the first guide below its trigger (99.0)."""
    sessions = {("ABC", "2026-11-17"): _steps((5, 100.0), (385, 100.7)),
                ("ABC", "2026-11-18"): _steps((5, 100.0), (55, 99.2), (330, 98.9))}
    records = [_map("ABC", "2026-11-17", CALL_SIDE, PUT_SIDE, guides=guides),
               _map("ABC", "2026-11-18", dict(CALL_SIDE, trigger=101.5), BLANK_PUT, guides=guides)]
    return _write_inputs(root, sessions, records)


def test_ladder_brief_is_the_default_and_skips_a_blank_side(tmp_path):
    maps, bars = _ladder_inputs(tmp_path / "in", CENSUS_GUIDES)
    default, default_manifest = _run_trades(tmp_path / "default", maps=maps, bars=bars)
    brief, brief_manifest = _run_trades(tmp_path / "brief", maps=maps, bars=bars, ladder="brief-v1")
    pd.testing.assert_frame_equal(default, brief)
    assert default_manifest["ladder"] == brief_manifest["ladder"] == "brief-v1"
    assert list(default.columns) == MAIN_COLUMNS + NEW_COLUMNS + RERUN_COLUMNS and set(default.ladder_rule) == {"brief-v1"}
    rows = _rows(default)
    call, put = rows[("2026-11-17", "CALL")], rows[("2026-11-18", "PUT")]
    assert call.traded and call.ladder_source == "brief" and call.T1 == 102.0
    assert put.entry_status == "entered" and put.skip_reason == "no_targets" and not put.traded
    assert pd.isna(put.ladder_source) and np.isnan(put.T1) and np.isnan(put.ratchet_r)
    # A side that did not reach the ladder (it never entered) carries the rule and no source.
    idle = rows[("2026-11-17", "PUT")]
    assert idle.skip_reason == "no_cross" and idle.ladder_rule == "brief-v1" and pd.isna(idle.ladder_source)


@pytest.mark.parametrize("guides", [
    CENSUS_GUIDES,   # the census ledgers: prices
    {"status": "ok", "up_status": "ok", "down_status": "ok",   # the maps command's ledger: rung records
     "up": _rungs(CENSUS_GUIDES["up"]), "down": _rungs(CENSUS_GUIDES["down"])},
])
def test_ladder_guides_on_blank_takes_the_guides_beyond_the_trigger(tmp_path, guides):
    maps, bars = _ladder_inputs(tmp_path / "in", guides)
    brief, _ = _run_trades(tmp_path / "brief", maps=maps, bars=bars, ladder="brief-v1")
    ledger, manifest = _run_trades(tmp_path / "guides", maps=maps, bars=bars, ladder="guides-on-blank-v1")
    assert manifest["ladder"] == "guides-on-blank-v1" and set(ledger.ladder_rule) == {"guides-on-blank-v1"}
    assert manifest["rules"] == {"entry": "confirmed-close-v1", "filter": "day-type-v1", "stop": "structural-v1",
                                 "exits": EXITS.split(",")}
    rows = _rows(ledger)
    # A side with map targets keeps them.
    call = rows[("2026-11-17", "CALL")]
    assert call.traded and call.ladder_source == "brief" and (call.T1, call.T2) == (102.0, 103.0) and np.isnan(call.T3)
    # The blank side: the guides strictly beyond 99.5 going down, nearest first, at most three
    # (99.8 is behind the trigger, 96.0 is the fourth).
    put = rows[("2026-11-18", "PUT")]
    assert put.traded and put.ladder_source == "guides" and (put.T1, put.T2, put.T3) == (99.0, 98.0, 97.0)
    assert put.fill == 99.2 and put.stop == 100.5 and put.hold_max_rung == 1
    assert put.t1_or_loss_exit_reason == "target" and put.t1_or_loss_exit_bar == 60
    assert put.t1_or_loss_r == pytest.approx((99.2 - 99.0) / (100.5 - 99.2))
    assert put.hold_r == pytest.approx((99.2 - 98.9) / (100.5 - 99.2))
    assert pd.isna(rows[("2026-11-17", "PUT")].ladder_source) and pd.isna(rows[("2026-11-18", "CALL")].ladder_source)
    # Every row but the blank side's is the brief run's row, the ladder's name aside.
    same = [c for c in ledger.columns if c != "ladder_rule"]
    keep = ~((ledger.day == "2026-11-18") & (ledger.side == "PUT"))
    pd.testing.assert_frame_equal(ledger.loc[keep, same], brief.loc[keep, same])


def test_ladder_guides_on_blank_skips_a_side_with_no_guide_beyond_its_trigger(tmp_path):
    """no_targets only when no guide lies beyond the trigger; a map that does not give the side's
    guides is guides_unavailable, a reason of its own (CLAUDE.md 3.7)."""
    cases = {
        "behind": ({"up": [101.0], "down": [99.8, 99.5]}, "no_targets"),   # 99.5 is at the trigger
        "none": ({"up": [], "down": []}, "no_targets"),
        "absent": (None, "guides_unavailable"),
        "side": ({"status": "ok", "up_status": "ok", "down_status": "params_unavailable",
                  "up": _rungs([101.0]), "down": []}, "guides_unavailable"),
        "whole": ({"status": "params_unavailable", "up": [], "down": []}, "guides_unavailable"),
    }
    for name, (guides, reason) in cases.items():
        maps, bars = _ladder_inputs(tmp_path / name / "in", guides)
        ledger, _ = _run_trades(tmp_path / name / "out", maps=maps, bars=bars, ladder="guides-on-blank-v1")
        put = _rows(ledger)[("2026-11-18", "PUT")]
        assert put.entry_status == "entered" and put.skip_reason == reason and not put.traded, name
        assert pd.isna(put.ladder_source) and np.isnan(put.T1) and np.isnan(put.hold_r), name
        # The side with map targets does not read the guides: it trades whatever they hold.
        assert _rows(ledger)[("2026-11-17", "CALL")].traded, name
    maps, bars = _ladder_inputs(tmp_path / "bad" / "in", {"up": [101.0], "down": ["99.0"]})
    with pytest.raises(ValueError, match="guide"):
        _run_trades(tmp_path / "bad" / "out", maps=maps, bars=bars, ladder="guides-on-blank-v1")
    with pytest.raises(SystemExit):
        _run_trades(tmp_path / "unknown", maps=maps, bars=bars, ladder="guides-on-blank-v2")


def test_a_default_run_keeps_mains_columns_and_adds_the_three_after_them(tmp_path):
    ledger, manifest = _run_trades(tmp_path)
    assert list(ledger.columns) == MAIN_COLUMNS + NEW_COLUMNS + RERUN_COLUMNS
    assert manifest["ladder"] == "brief-v1"
    assert list(ledger.opened_through) == [False, False] and set(ledger.ladder_rule) == {"brief-v1"}
    assert ledger.ladder_source.isna().all()   # neither side of the fixture reaches the ladder


def test_a_symbol_with_no_tradable_day_reads_no_bars(tmp_path):
    """#2190: a maps ledger whose only record for a symbol is session_bars_unavailable, run
    against an empty bars directory, writes that day's two rows with the map's status as their
    reason. The rows of non-tradable days come from the maps; bars are read for tradable days."""
    maps, bars = _write_inputs(tmp_path / "in", {}, [
        {"symbol": "XYZ", "day": "2026-11-17", "status": "session_bars_unavailable", "atr": None, "sides": None}])
    assert list(bars.iterdir()) == []
    ledger, manifest = _run_trades(tmp_path / "out", maps=maps, bars=bars)
    assert len(ledger) == 2 and manifest["rows"] == 2 and manifest["traded_rows"] == 0
    assert list(ledger.side) == ["CALL", "PUT"] and set(ledger.symbol) == {"XYZ"} and set(ledger.day) == {"2026-11-17"}
    assert set(ledger.skip_reason) == {"session_bars_unavailable"} and set(ledger.entry_status) == {"not_run"}
    assert ledger.n_bars.isna().all() and ledger.opened_through.isna().all() and not ledger.traded.any()
    assert [key for key in manifest["inputs"] if key.endswith(".parquet")] == []


def test_a_tradable_day_with_no_bar_file_still_raises(tmp_path):
    """#2190: only a day with no map to trade is exempt. A tradable day whose month has no bar
    file raises, alone or beside months that have one."""
    tradable = _map("ABC", "2026-11-17", CALL_SIDE, PUT_SIDE)
    maps, bars = _write_inputs(tmp_path / "empty", {}, [tradable])
    with pytest.raises(FileNotFoundError):
        _run_trades(tmp_path / "out1", maps=maps, bars=bars)
    # The census schema carries no status: each record is a map, so it is tradable too.
    assert "status" not in tradable
    maps, bars = _write_inputs(tmp_path / "status", {}, [dict(tradable, status="ok")])
    with pytest.raises(FileNotFoundError):
        _run_trades(tmp_path / "out2", maps=maps, bars=bars)
    # November has a file, December has none, and a December day can be traded.
    maps, bars = _write_inputs(tmp_path / "mixed", {("ABC", "2026-11-17"): _steps((390, 100.0))},
                               [tradable, _map("ABC", "2026-12-01", CALL_SIDE, PUT_SIDE)])
    with pytest.raises(FileNotFoundError, match="2026-12"):
        _run_trades(tmp_path / "out3", maps=maps, bars=bars)
    # The same December day with no map to trade reads no December file.
    maps, bars = _write_inputs(tmp_path / "exempt", {("ABC", "2026-11-17"): _steps((390, 100.0))},
                               [tradable, _map("ABC", "2026-12-01", CALL_SIDE, PUT_SIDE, status="session_bars_unavailable")])
    ledger, manifest = _run_trades(tmp_path / "out4", maps=maps, bars=bars)
    assert len(ledger) == 4 and list(ledger[ledger.day == "2026-12-01"].skip_reason) == ["session_bars_unavailable"] * 2
    assert sorted(Path(key).name for key in manifest["inputs"]) == ["ABC-2026-11.parquet", "ABC.jsonl"]


# --- 7c. The reruns: the trigger rules and the level set ------------------
#
# Spec: docs/superpowers/specs/2026-12-12-feat-strat-001-level-study-reruns.md (Design 1 and 2).
# The level set of the maps below, lowest first: 97.0 (a guide), 99.4 (PDL), 100.0 (PDC, at the
# reference), 100.5 (PDH and PWC, one cent), 102.0 (PMH), 103.0 (a guide). From the reference
# 100.0 the nearest level up is 100.5 and the nearest down is 99.4; the brief's own triggers
# (101.5 and 98.0) are further out.

RERUN_LEVELS = (("PDH", 100.5), ("PWC", 100.5), ("PDL", 99.4), ("PDC", 100.0), ("PMH", 102.0))
RERUN_GUIDES = {"up": [103.0], "down": [97.0]}
FAR_CALL = {"trigger": 101.5, "stop": 99.5, "targets": [102.0, 103.0]}
FAR_PUT = {"trigger": 98.0, "stop": 100.0, "targets": [97.0]}
RERUN_DAY = "2026-11-17"
NEAREST = "nearest-any-v1"


def _named(pairs) -> list[dict]:
    return [{"name": name, "price": price} for name, price in pairs]


def _rerun_map(day: str = RERUN_DAY, call: dict = FAR_CALL, put: dict = FAR_PUT, levels=RERUN_LEVELS,
               guides=RERUN_GUIDES, reference: float = 100.0, **extra) -> dict:
    record = _map("ABC", day, call, put, reference=reference, levels=_named(levels), **extra)
    if guides is not None:
        record["guides"] = guides
    return record


def _rerun_inputs(root: Path, rows: list, record: Optional[dict] = None) -> tuple[Path, Path]:
    return _write_inputs(root, {("ABC", RERUN_DAY): rows}, [record if record is not None else _rerun_map()])


def test_default_run_reads_no_level_set_and_writes_the_new_columns_with_their_defaults(tmp_path, monkeypatch):
    """A default run is main's run: it builds no level set (this map has no levels, no extra, no
    reference and unavailable guides), and the six new columns hold their defaults."""
    record = _map("ABC", RERUN_DAY, CALL_SIDE, PUT_SIDE, guides={"status": "params_unavailable", "up": [], "down": []})
    assert not {"levels", "extra", "reference"} & set(record)
    maps, bars = _rerun_inputs(tmp_path / "in", _steps((5, 100.0), (385, 100.7)), record)

    def refuse(*args, **kwargs):
        raise AssertionError("a default run builds no level set")
    monkeypatch.setattr(trades, "_level_set", refuse)
    default, _ = _run_trades(tmp_path / "default", maps=maps, bars=bars)
    named, _ = _run_trades(tmp_path / "named", maps=maps, bars=bars, trigger="brief-trigger-v1", levels="map")
    pd.testing.assert_frame_equal(default, named)
    # The unchanged positional call: main's signature, with no new keyword.
    trades.run(maps, bars, CHOICES, "raw", tmp_path / "positional", None, lambda text: None)
    pd.testing.assert_frame_equal(default, pd.read_csv(tmp_path / "positional" / "trades.csv"))
    assert list(default.columns) == MAIN_COLUMNS + NEW_COLUMNS + RERUN_COLUMNS
    assert set(default.trigger_rule) == {"brief-trigger-v1"} and set(default.level_set) == {"map"}
    assert default.trigger_names.isna().all() and set(default.attempt) == {1} and set(default.reentry_rule) == {"none"}
    call = _rows(default)[(RERUN_DAY, "CALL")]
    assert call.traded and (call.trigger, call.brief_stop, call.fill, call.stop) == (100.5, 99.5, 100.7, 99.5)
    # run_side through its positional signature writes the same row.
    side_bars, flagged = _side_bars(trades.read_session_bars(bars, "ABC", RERUN_DAY))
    row = trades.run_side(side_bars, "CALL", record, CHOICES, "raw", flagged)
    assert row["traded"] and (row["trigger"], row["brief_stop"], row["fill"], row["stop"]) == (100.5, 99.5, 100.7, 99.5)
    assert (row["trigger_rule"], row["level_set"], row["trigger_names"], row["attempt"], row["reentry_rule"]) == (
        "brief-trigger-v1", "map", "", 1, "none")
    assert list(row) == MAIN_COLUMNS + NEW_COLUMNS + RERUN_COLUMNS


def test_nearest_trigger_moves_the_entry_the_opened_through_flag_and_the_stop(tmp_path):
    """Bars 6-10 close at 100.7: above the nearest level up (100.5) and under the brief's trigger
    (101.5). The brief's CALL never enters; the nearest-level CALL fills at the 09:40 open with the
    rule's stop, the nearest level down, as its structural stop."""
    maps, bars = _rerun_inputs(tmp_path / "in", _steps((5, 100.0), (385, 100.7)))
    default, _ = _run_trades(tmp_path / "default", maps=maps, bars=bars)
    brief_call = _rows(default)[(RERUN_DAY, "CALL")]
    assert brief_call.skip_reason == "no_cross" and (brief_call.trigger, brief_call.brief_stop) == (101.5, 99.5)
    assert brief_call.opened_through is False and (brief_call.T1, brief_call.T2) == (102.0, 103.0)

    ledger, _ = _run_trades(tmp_path / "nearest", maps=maps, bars=bars, trigger=NEAREST, ladder="full-v1")
    assert set(ledger.trigger_rule) == {NEAREST} and set(ledger.level_set) == {"map"}
    call, put = _rows(ledger)[(RERUN_DAY, "CALL")], _rows(ledger)[(RERUN_DAY, "PUT")]
    assert call.entry_status == "entered" and call.traded and call.opened_through is False
    assert (call.trigger, call.brief_stop) == (100.5, 99.4)       # the rule's prices, not the map's
    assert call.trigger_names == "PDH|PWC"                        # both names of the shared cent
    assert (call.confirm_bar, call.entry_min, call.fill) == (9, 10, 100.7)
    assert call.stop == call.brief_stop == 99.4 and call.risk_atr == pytest.approx((100.7 - 99.4) / 2.0)
    assert call.ladder_source == "levels" and (call.T1, call.T2) == (102.0, 103.0) and np.isnan(call.T3)
    assert call.ratchet_exit_reason == "close" and call.ratchet_r == pytest.approx(0.0) and call.hold_max_rung == 0
    assert np.isnan(call.opposite_first_touch_bar)                # 99.4 never printed
    # The PUT under the same rule: its trigger is the CALL's stop and its stop the CALL's trigger.
    assert (put.trigger, put.brief_stop, put.trigger_names) == (99.4, 100.5, "PDL")
    assert put.skip_reason == "no_cross" and put.opened_through is False
    assert np.isnan(put.T1)   # a nearest-level side that never reaches the ladder has no target


def test_opened_through_is_measured_against_the_rules_trigger(tmp_path):
    """The session opens at 100.7: beyond the nearest level (100.5), inside the brief's trigger
    (101.5)."""
    maps, bars = _rerun_inputs(tmp_path / "in", _steps((390, 100.7)))
    default, _ = _run_trades(tmp_path / "default", maps=maps, bars=bars)
    brief_call = _rows(default)[(RERUN_DAY, "CALL")]
    assert brief_call.opened_through is False and brief_call.skip_reason == "no_cross"
    ledger, _ = _run_trades(tmp_path / "nearest", maps=maps, bars=bars, trigger=NEAREST, ladder="full-v1")
    call = _rows(ledger)[(RERUN_DAY, "CALL")]
    assert call.opened_through is True and call.entry_status == "opened_through"
    assert call.skip_reason == "opened_through" and not call.traded and call.trigger == 100.5


def test_the_filter_reads_the_opposite_sides_trigger_under_the_same_rule(tmp_path):
    """The 09:32 bar prints 99.3: through the PUT's nearest level (99.4), far from the brief's PUT
    trigger (98.0). On a map whose CALL trigger is 100.5 under both rules, the brief's CALL trades
    and the nearest-level CALL is skipped: the opposite trigger it is judged against printed
    first."""
    rows = _steps((5, 100.0), (385, 100.7))
    rows[2] = (100.0, 100.02, 99.3, 100.0)
    maps, bars = _rerun_inputs(tmp_path / "in", rows, _rerun_map(call=dict(FAR_CALL, trigger=100.5)))
    default, _ = _run_trades(tmp_path / "default", maps=maps, bars=bars)
    brief_call = _rows(default)[(RERUN_DAY, "CALL")]
    assert brief_call.traded and np.isnan(brief_call.opposite_first_touch_bar)
    ledger, _ = _run_trades(tmp_path / "nearest", maps=maps, bars=bars, trigger=NEAREST, ladder="full-v1")
    call = _rows(ledger)[(RERUN_DAY, "CALL")]
    assert call.entry_status == "entered" and call.skip_reason == "opposite_printed_first" and not call.traded
    assert call.opposite_first_touch_bar == 2 and (call.trigger, call.fill) == (100.5, 100.7)


def test_a_fill_at_or_beyond_the_rules_stop_is_fill_beyond_stop(tmp_path):
    """The group closes above 100.5 and the next bar opens at 99.4, the rule's stop: no trade."""
    rows = _steps((5, 100.0), (385, 100.7))
    rows[10] = (99.4, 99.42, 99.38, 99.4)
    maps, bars = _rerun_inputs(tmp_path / "in", rows)
    ledger, _ = _run_trades(tmp_path / "nearest", maps=maps, bars=bars, trigger=NEAREST, ladder="full-v1")
    call = _rows(ledger)[(RERUN_DAY, "CALL")]
    assert call.entry_status == "entered" and call.fill == 99.4 and call.brief_stop == 99.4
    assert call.skip_reason == "fill_beyond_stop" and not call.traded
    assert call.stop == 99.4 and np.isnan(call.risk_atr) and np.isnan(call.ratchet_r)
    # The brief's own stop (99.5) is not what the fill was judged against: under the brief's trigger
    # this side never enters at all.
    default, _ = _run_trades(tmp_path / "default", maps=maps, bars=bars)
    assert _rows(default)[(RERUN_DAY, "CALL")].skip_reason == "no_cross"


def test_trigger_status_is_the_skip_reason(tmp_path):
    """A side the trigger rule gives no trigger, no stop or no level set is skipped before the
    entry, with the rule's status as its reason; it stays a row of a measured day (n_bars)."""
    one_sided = _rerun_map(levels=(("PDL", 99.4), ("PDH", 99.8)), guides={"up": [], "down": [97.0]})
    no_guides = _rerun_map(day="2026-11-18", guides=None)
    sessions = {("ABC", RERUN_DAY): _steps((390, 100.0)), ("ABC", "2026-11-18"): _steps((390, 100.0))}
    maps, bars = _write_inputs(tmp_path / "in", sessions, [one_sided, no_guides])
    ledger, _ = _run_trades(tmp_path / "out", maps=maps, bars=bars, trigger=NEAREST, ladder="full-v1")
    rows = _rows(ledger)
    assert set(ledger.entry_status) == {"not_run"} and set(ledger.n_bars) == {390} and not ledger.traded.any()
    assert ledger.fill.isna().all() and ledger.stop.isna().all() and ledger.T1.isna().all()
    # No level above the reference: the CALL has no trigger (its stop, 99.8, is still on the row).
    call = rows[(RERUN_DAY, "CALL")]
    assert call.skip_reason == "no_trigger" and np.isnan(call.trigger) and call.brief_stop == 99.8
    assert pd.isna(call.opened_through) and pd.isna(call.trigger_names)
    # ... so the PUT, whose trigger is 99.8, has no stop.
    put = rows[(RERUN_DAY, "PUT")]
    assert put.skip_reason == "no_stop" and put.trigger == 99.8 and np.isnan(put.brief_stop)
    assert put.trigger_names == "PDH" and put.opened_through is False
    # No guides on the record: no level set, and never the map's own trigger (101.5 and 98.0).
    for side in ("CALL", "PUT"):
        row = rows[("2026-11-18", side)]
        assert row.skip_reason == "guides_unavailable" and np.isnan(row.trigger) and np.isnan(row.brief_stop), side
        assert pd.isna(row.opened_through) and pd.isna(row.trigger_names), side


@pytest.mark.parametrize("guides, available", [
    (RERUN_GUIDES, True),                                                     # a census record: no status
    ({"status": "ok", "up_status": "ok", "down_status": "ok", "up": _rungs([103.0]), "down": _rungs([97.0])}, True),
    ({"status": "ok", "up_status": "insufficient_history", "down_status": "ok", "up": [], "down": _rungs([97.0])},
     False),
    ({"status": "ok", "up_status": "ok", "down_status": "insufficient_history", "up": _rungs([103.0]), "down": []},
     False),
    ({"status": "params_unavailable", "up": [], "down": []}, False),
    (None, False),                                                            # no guides on the record
])
def test_level_set_is_unavailable_when_either_direction_of_guides_is_not_ok(tmp_path, guides, available):
    """Review focus 3: guides not ok in one direction only make the whole level set unavailable,
    for both sides (CLAUDE.md 3.7: never a set built from the direction that is given)."""
    record = _rerun_map(guides=guides)
    levels = trades._level_set(record, "map")
    if available:
        assert levels.status == "ok" and [price for price, _ in levels.levels] == [97.0, 99.4, 100.0, 100.5, 102.0, 103.0]
        names = dict(levels.levels)
        assert names[100.5] == ("PDH", "PWC")
        # A guide is named by its rung's name when it has one, and "ATR guide" otherwise.
        assert names[97.0] == (("rung0",) if isinstance(guides["down"][0], dict) else ("ATR guide",))
    else:
        assert levels == rules.LEVELS_UNAVAILABLE
    triggers, built = trades.side_triggers(record, NEAREST, "map")
    assert built == levels
    assert {side: trigger.status for side, trigger in triggers.items()} == (
        {"CALL": "ok", "PUT": "ok"} if available else {"CALL": "guides_unavailable", "PUT": "guides_unavailable"})
    maps, bars = _rerun_inputs(tmp_path / "in", _steps((5, 100.0), (385, 100.7)), record)
    ledger, manifest = _run_trades(tmp_path / "out", maps=maps, bars=bars, trigger=NEAREST, ladder="full-v1")
    assert manifest["guides_unavailable_sessions"] == (0 if available else 1)
    if available:
        assert _rows(ledger)[(RERUN_DAY, "CALL")].traded
    else:
        assert set(ledger.skip_reason) == {"guides_unavailable"} and ledger.trigger.isna().all()


def test_side_triggers_builds_a_level_set_only_when_a_rule_reads_it():
    record = _rerun_map()
    triggers, built = trades.side_triggers(record, "brief-trigger-v1", "map")
    assert built is None
    assert (triggers["CALL"].trigger, triggers["CALL"].stop, triggers["CALL"].names) == (101.5, 99.5, ())
    for ladder in ("full-v1", "nearest-first-v1"):
        assert trades.side_triggers(record, "brief-trigger-v1", "map", ladder)[1] == trades._level_set(record, "map")
    for ladder in ("brief-v1", "guides-on-blank-v1", "brief-plus-guides-v1", "brief-plus-mids-v1",
                   "builder-unspaced-v1"):
        assert trades.side_triggers(record, "brief-trigger-v1", "map", ladder)[1] is None, ladder
    with pytest.raises(ValueError, match="nearest-any-v2"):
        trades.side_triggers(record, "nearest-any-v2", "map")
    with pytest.raises(ValueError, match="map-and-more"):
        trades.side_triggers(record, NEAREST, "map-and-more")
    # An ok map without a reference cannot be judged by a nearest-level rule: refused by day.
    with pytest.raises(ValueError, match=f"ABC {RERUN_DAY}.*reference"):
        trades.side_triggers(_rerun_map(reference=None), NEAREST, "map")


def test_levels_map_and_extra_reads_the_extra_entries_and_map_does_not(tmp_path):
    """An extra level at 100.3 is nearer the reference than any of the map's levels. Bars 6-10
    close at 100.4: above it, under 100.5."""
    record = _rerun_map(extra=_named([("CWH", 100.3), ("PDO", 99.4)]))
    maps, bars = _rerun_inputs(tmp_path / "in", _steps((5, 100.0), (385, 100.4)), record)
    plain, plain_manifest = _run_trades(tmp_path / "map", maps=maps, bars=bars, trigger=NEAREST, ladder="full-v1",
                                        levels="map")
    extra, extra_manifest = _run_trades(tmp_path / "extra", maps=maps, bars=bars, trigger=NEAREST, ladder="full-v1",
                                        levels="map-and-extra")
    assert set(plain.level_set) == {"map"} and set(extra.level_set) == {"map-and-extra"}
    assert plain_manifest["levels"] == "map" and extra_manifest["levels"] == "map-and-extra"
    a, b = _rows(plain)[(RERUN_DAY, "CALL")], _rows(extra)[(RERUN_DAY, "CALL")]
    assert (a.trigger, a.trigger_names, a.skip_reason) == (100.5, "PDH|PWC", "no_cross")
    assert (b.trigger, b.trigger_names) == (100.3, "CWH") and b.traded and b.fill == 100.4
    assert b.T1 == 100.5   # the map's own level is the first rung beyond the extra trigger
    # An extra entry at a map level's cent is one level with both names.
    assert _rows(extra)[(RERUN_DAY, "PUT")].trigger_names == "PDL|PDO"
    assert _rows(plain)[(RERUN_DAY, "PUT")].trigger_names == "PDL"


@pytest.mark.parametrize("options", [
    {},                                              # refused even when no rule would read the set
    {"trigger": NEAREST, "ladder": "full-v1"},
])
def test_map_and_extra_refuses_a_map_without_extra_by_name(tmp_path, options):
    maps, bars = _rerun_inputs(tmp_path / "in", _steps((5, 100.0), (385, 100.7)))
    with pytest.raises(ValueError, match=f"ABC {RERUN_DAY}.*extra"):
        _run_trades(tmp_path / "out", maps=maps, bars=bars, levels="map-and-extra", **options)
    assert not (tmp_path / "out" / "trades.csv").exists()
    with pytest.raises(ValueError, match=f"ABC {RERUN_DAY}.*extra"):
        trades._level_set(_rerun_map(), "map-and-extra")
    with pytest.raises(SystemExit):
        _run_trades(tmp_path / "unknown", maps=maps, bars=bars, levels="map-and-more")


@pytest.mark.parametrize("ladder", sorted(set(rules.LADDER_RULES) - {"full-v1"}))
def test_a_nearest_trigger_refuses_any_ladder_but_full_by_name(tmp_path, ladder):
    assert len(rules.LADDER_RULES) == 7
    maps, bars = _rerun_inputs(tmp_path / "in", _steps((5, 100.0), (385, 100.7)))
    for trigger in ("nearest-any-v1", "nearest-any-floored-v1", "nearest-structural-v1"):
        with pytest.raises(ValueError, match=f"{trigger}.*{ladder}"):
            _run_trades(tmp_path / trigger, maps=maps, bars=bars, trigger=trigger, ladder=ladder)
        assert not (tmp_path / trigger / "trades.csv").exists()
    side_bars, flagged = _side_bars(trades.read_session_bars(bars, "ABC", RERUN_DAY))
    with pytest.raises(ValueError, match=f"{NEAREST}.*{ladder}"):
        trades.run_side(side_bars, "CALL", _rerun_map(), CHOICES, "raw", flagged, ladder, trigger=NEAREST)
    with pytest.raises(SystemExit):
        _run_trades(tmp_path / "unknown", maps=maps, bars=bars, trigger="nearest-any-v2", ladder="full-v1")


def test_manifest_names_the_trigger_the_level_set_and_the_unavailable_sessions(tmp_path):
    sessions = {("ABC", RERUN_DAY): _steps((5, 100.0), (385, 100.7)),
                ("ABC", "2026-11-18"): _steps((5, 100.0), (385, 100.7))}
    records = [_rerun_map(), _rerun_map(day="2026-11-18", guides={"status": "params_unavailable", "up": [], "down": []}),
               _rerun_map(day="2026-11-19", guides=None),                          # no stored bar that day
               _rerun_map(day="2026-11-20", guides=None, status="stale_daily")]    # no map to trade
    maps, bars = _write_inputs(tmp_path / "in", sessions, records)
    rule_names = {"entry": "confirmed-close-v1", "filter": "day-type-v1", "stop": "structural-v1",
                  "exits": EXITS.split(",")}
    _, default = _run_trades(tmp_path / "default", maps=maps, bars=bars)
    assert (default["trigger"], default["levels"], default["ladder"]) == ("brief-trigger-v1", "map", "brief-v1")
    assert default["guides_unavailable_sessions"] is None    # the run built no level set
    assert default["rules"] == rule_names
    ledger, nearest = _run_trades(tmp_path / "nearest", maps=maps, bars=bars, trigger=NEAREST, ladder="full-v1")
    assert (nearest["trigger"], nearest["levels"], nearest["ladder"]) == (NEAREST, "map", "full-v1")
    assert nearest["guides_unavailable_sessions"] == 1      # sessions with bars only
    assert nearest["rules"] == rule_names and nearest["params"]["trigger_min_atr"] == 0.10
    rows = _rows(ledger)
    # A day the trigger rule did not run on holds no trigger under a nearest-level rule.
    for day, reason in (("2026-11-19", "no_bars"), ("2026-11-20", "stale_daily")):
        row = rows[(day, "CALL")]
        assert row.skip_reason == reason and np.isnan(row.trigger) and np.isnan(row.brief_stop) and np.isnan(row.T1)
        assert row.trigger_rule == NEAREST and row.attempt == 1
    # The full ladder under the brief's trigger reads the level set too.
    _, full = _run_trades(tmp_path / "full", maps=maps, bars=bars, ladder="full-v1")
    assert (full["trigger"], full["guides_unavailable_sessions"]) == ("brief-trigger-v1", 1)


def test_guide_name_matches_the_clusters_commands():
    """trades names an unnamed guide as the clusters command does; trades cannot import clusters,
    which imports trades."""
    from scripts.analysis.level_study import clusters

    assert trades.GUIDE_NAME == clusters.GUIDE == "ATR guide"
    assert trades.LEVEL_CHOICES == ("map", "map-and-extra")


# --- 7d. The reruns: the longer ladders -----------------------------------
#
# Spec: the reruns spec, Design 3. Two sessions, as _ladder_inputs writes them. 2026-11-17: the
# CALL (trigger 100.5, map targets 102.0 and 103.0) fills at 09:40 at 100.7 and holds to the close.
# 2026-11-18: the PUT (trigger 99.5, no map target) fills at 09:40 at 99.2 and the tape steps down
# to 98.9 at 10:30. Both maps hold PDH 101.5, PDL 99.0, PWH 107.0 and PWL 98.0 and the guides
# 102.5 and 103.0 above and 97.0 below; neither holds PMH or PML.

LADDER_LEVELS = (("PDH", 101.5), ("PDL", 99.0), ("PWH", 107.0), ("PWL", 98.0))
LADDER_GUIDES = {"up": [102.5, 103.0], "down": [97.0]}
BLANK_DAY = "2026-11-18"


def _longer_ladder_records(guides=LADDER_GUIDES, levels=LADDER_LEVELS, call: dict = CALL_SIDE, **extra) -> list[dict]:
    return [_rerun_map(RERUN_DAY, call=call, put=PUT_SIDE, levels=levels, guides=guides, **extra),
            _rerun_map(BLANK_DAY, call=dict(CALL_SIDE, trigger=101.5), put=BLANK_PUT, levels=levels, guides=guides)]


def _longer_ladder_inputs(root: Path, records: Optional[list] = None) -> tuple[Path, Path]:
    sessions = {("ABC", RERUN_DAY): _steps((5, 100.0), (385, 100.7)),
                ("ABC", BLANK_DAY): _steps((5, 100.0), (55, 99.2), (330, 98.9))}
    return _write_inputs(root, sessions, records if records is not None else _longer_ladder_records())


def _with_unspaced(record: dict, call: list, put: list) -> dict:
    record = copy.deepcopy(record)
    for side, prices in (("CALL", call), ("PUT", put)):
        record["sides"][side]["targets_unspaced"] = [{"price": price} for price in prices]
    return record


def test_a_seven_rung_ladder_writes_three_target_columns_and_counts_seven(tmp_path):
    """Seven levels lie beyond the CALL trigger 100.5. The tape reaches the fifth (101.6), falls to
    101.3 and then to 100.9: the exits walk all seven, the row shows the first three and counts
    seven."""
    levels = (("PDH", 100.8), ("PWH", 101.0), ("PMH", 101.2), ("PQH", 101.4), ("PYH", 101.6), ("PDL", 99.4))
    seven = [100.8, 101.0, 101.2, 101.4, 101.6, 101.8, 102.0]
    rows = _steps((5, 100.0), (15, 100.7), (10, 101.65), (10, 101.3), (350, 100.9))
    record = _rerun_map(call=CALL_SIDE, put=FAR_PUT, levels=levels, guides={"up": [101.8, 102.0], "down": [97.0]})
    maps, bars = _rerun_inputs(tmp_path / "in", rows, record)
    default, _ = _run_trades(tmp_path / "default", maps=maps, bars=bars)
    ledger, manifest = _run_trades(tmp_path / "full", maps=maps, bars=bars, ladder="full-v1")
    assert list(ledger.columns) == list(default.columns) == MAIN_COLUMNS + NEW_COLUMNS + RERUN_COLUMNS
    assert "T4" not in ledger.columns and manifest["ladder"] == "full-v1"
    call = _rows(ledger)[(RERUN_DAY, "CALL")]
    assert call.traded and call.ladder_source == "levels" and call.ladder_rungs == 7
    assert (call.T1, call.T2, call.T3) == (100.8, 101.0, 101.2)
    assert call.ratchet_max_rung == 5 and call.hold_max_rung == 5
    # Past the fifth rung the ratchet's stop is the fourth (101.4): the fall to 101.3 ends the trade
    # at that bar's open.
    assert (call.ratchet_exit_reason, call.ratchet_exit_bar, call.ratchet_exit_price) == ("ratchet_stop", 30, 101.3)
    # The ledger's exits are the rules' over the seven rungs, not over the three the row shows.
    side_bars, _ = _side_bars(trades.read_session_bars(bars, "ABC", RERUN_DAY))
    walk = dict(fill_bar=10, fill=100.7, stop=99.5)
    for rule, slug in (("t1-or-loss-v1", "t1_or_loss"), ("ratchet-v1", "ratchet"), ("hold-v1", "hold")):
        walked = rules.EXIT_RULES[rule](side_bars, "CALL", targets=seven, **walk)
        assert call._asdict()[f"{slug}_max_rung"] == walked.max_rung == 5, rule
        assert call._asdict()[f"{slug}_r"] == pytest.approx(walked.r), rule
        assert call._asdict()[f"{slug}_exit_price"] == pytest.approx(walked.exit_price), rule
        assert rules.EXIT_RULES[rule](side_bars, "CALL", targets=seven[:3], **walk).max_rung == 3, rule
    # Over the three rungs the row shows, the stop would be the second (101.0) and the trade would
    # last until the fall to 100.9.
    shown = rules.EXIT_RULES["ratchet-v1"](side_bars, "CALL", targets=seven[:3], **walk)
    assert (shown.exit_bar, shown.exit_price) == (40, 100.9)
    # The default run's row for the same side walks the map's two targets.
    brief = _rows(default)[(RERUN_DAY, "CALL")]
    assert brief.ladder_rungs == 2 and (brief.T1, brief.T2) == (102.0, 103.0) and brief.ratchet_max_rung == 0


def test_full_under_the_briefs_trigger_trades_a_blank_side_and_names_it(tmp_path):
    maps, bars = _longer_ladder_inputs(tmp_path / "in")
    brief, _ = _run_trades(tmp_path / "brief", maps=maps, bars=bars)
    ledger, manifest = _run_trades(tmp_path / "full", maps=maps, bars=bars, ladder="full-v1")
    assert set(ledger.trigger_rule) == {"brief-trigger-v1"} and set(ledger.ladder_rule) == {"full-v1"}
    assert manifest["guides_unavailable_sessions"] == 0 and manifest["midpoints_left_out"] is None
    rows = _rows(ledger)
    # The side with map targets: every level beyond 100.5, nearest first.
    call = rows[(RERUN_DAY, "CALL")]
    assert call.traded and call.ladder_source == "levels" and call.ladder_rungs == 4
    assert (call.trigger, call.brief_stop) == (100.5, 99.5)   # the map's own, under the brief's trigger
    assert (call.T1, call.T2, call.T3) == (101.5, 102.5, 103.0)
    # The side the map gives no target: brief-v1 skips it, full-v1 trades it and says so.
    assert _rows(brief)[(BLANK_DAY, "PUT")].skip_reason == "no_targets"
    put = rows[(BLANK_DAY, "PUT")]
    assert put.traded and put.ladder_source == "levels-on-blank" and put.ladder_rungs == 3
    assert (put.T1, put.T2, put.T3) == (99.0, 98.0, 97.0)
    assert put.fill == 99.2 and put.stop == 100.5 and put.hold_max_rung == 1
    assert put.t1_or_loss_r == pytest.approx((99.2 - 99.0) / (100.5 - 99.2))
    # Sides that never reach the ladder count no rung and keep the map's targets on the row.
    idle = rows[(RERUN_DAY, "PUT")]
    assert idle.skip_reason == "no_cross" and np.isnan(idle.ladder_rungs) and idle.T1 == 98.0
    # A session whose guides are unavailable has no level set: the side enters and is not traded.
    maps, bars = _longer_ladder_inputs(tmp_path / "none", _longer_ladder_records(guides=None))
    without, manifest = _run_trades(tmp_path / "without", maps=maps, bars=bars, ladder="full-v1")
    assert manifest["guides_unavailable_sessions"] == 2
    for key in ((RERUN_DAY, "CALL"), (BLANK_DAY, "PUT")):
        row = _rows(without)[key]
        assert row.entry_status == "entered" and row.skip_reason == "guides_unavailable" and not row.traded, key
        assert np.isnan(row.ladder_rungs) and pd.isna(row.ladder_source), key


@pytest.mark.parametrize("ladder, source, rungs", [
    ("nearest-first-v1", "nearest-first", [101.5, 102.0, 103.0]),      # PDH 101.5, then the map's targets
    ("brief-plus-guides-v1", "brief+guides", [102.0, 102.5, 103.0]),   # the guide at 103.0 is the map's T2
    ("brief-plus-mids-v1", "brief+mids", [102.0, 102.5, 103.0]),       # PW 50% is 102.5; PD 50% is behind
])
def test_nearest_first_and_the_plus_ladders_skip_a_blank_side_as_no_targets(tmp_path, ladder, source, rungs):
    maps, bars = _longer_ladder_inputs(tmp_path / "in")
    ledger, manifest = _run_trades(tmp_path / "out", maps=maps, bars=bars, ladder=ladder)
    assert manifest["ladder"] == ladder and set(ledger.ladder_rule) == {ladder}
    rows = _rows(ledger)
    put = rows[(BLANK_DAY, "PUT")]
    assert put.entry_status == "entered" and put.skip_reason == "no_targets" and not put.traded
    assert np.isnan(put.ladder_rungs) and pd.isna(put.ladder_source) and np.isnan(put.T1) and np.isnan(put.hold_r)
    call = rows[(RERUN_DAY, "CALL")]
    assert call.traded and call.ladder_source == source and call.ladder_rungs == len(rungs)
    assert [call.T1, call.T2, call.T3] == rungs


def test_a_ladder_shorter_than_the_maps_targets_leaves_no_map_target_on_the_row(tmp_path):
    """The nearest level beyond the trigger (103.5) lies beyond both map targets, so the
    nearest-first ladder is that one rung: T2 is empty, not the map's second target."""
    records = _longer_ladder_records(levels=(("PDH", 103.5), ("PDL", 99.0)), guides={"up": [], "down": [97.0]})
    maps, bars = _longer_ladder_inputs(tmp_path / "in", records)
    ledger, _ = _run_trades(tmp_path / "out", maps=maps, bars=bars, ladder="nearest-first-v1")
    call = _rows(ledger)[(RERUN_DAY, "CALL")]
    assert call.traded and call.ladder_rungs == 1 and call.T1 == 103.5 and np.isnan(call.T2) and np.isnan(call.T3)
    brief, _ = _run_trades(tmp_path / "brief", maps=maps, bars=bars)
    assert (_rows(brief)[(RERUN_DAY, "CALL")].T1, _rows(brief)[(RERUN_DAY, "CALL")].T2) == (102.0, 103.0)


@pytest.mark.parametrize("guides", [
    None,
    {"status": "ok", "up_status": "params_unavailable", "down_status": "ok", "up": [], "down": _rungs([97.0])},
    {"status": "params_unavailable", "up": [], "down": []},
])
def test_brief_plus_guides_is_guides_unavailable_when_the_map_marks_them_so(tmp_path, guides):
    maps, bars = _longer_ladder_inputs(tmp_path / "in", _longer_ladder_records(guides=guides))
    ledger, manifest = _run_trades(tmp_path / "out", maps=maps, bars=bars, ladder="brief-plus-guides-v1")
    call = _rows(ledger)[(RERUN_DAY, "CALL")]
    assert call.entry_status == "entered" and call.skip_reason == "guides_unavailable" and not call.traded
    assert np.isnan(call.ladder_rungs) and pd.isna(call.ladder_source) and np.isnan(call.ratchet_r)
    assert call.T1 == 102.0   # the map's targets stay on a row that never reached an ok ladder
    # The blank side is no_targets whatever the guides hold; the ladder reads no level set.
    assert _rows(ledger)[(BLANK_DAY, "PUT")].skip_reason == "no_targets"
    assert manifest["guides_unavailable_sessions"] is None


def test_brief_plus_mids_runs_without_guides_and_counts_the_midpoints_it_left_out(tmp_path):
    """The midpoint ladder reads the range ends and nothing else: a session with unavailable
    guides and no premarket range still trades, and each midpoint the map cannot give is counted
    once a session with bars, never estimated."""
    records = _longer_ladder_records(guides=None, extra=_named([("PMH", 109.0), ("PML", 96.6)]))
    records[1].update(pre_high=100.4, pre_low=100.0)
    records.append(_rerun_map("2026-11-19", levels=(), guides=None))   # no stored bar that day: not counted
    maps, bars = _longer_ladder_inputs(tmp_path / "in", records)
    ledger, manifest = _run_trades(tmp_path / "out", maps=maps, bars=bars, ladder="brief-plus-mids-v1")
    call = _rows(ledger)[(RERUN_DAY, "CALL")]
    assert call.traded and call.ladder_source == "brief+mids" and call.ladder_rungs == 3
    assert [call.T1, call.T2, call.T3] == [102.0, 102.5, 103.0]
    # PM 50% is left out on both sessions: PMH and PML are in extra only, and a range end is never
    # read from there (102.8 would be a rung if it were). The premarket range is on one session.
    assert manifest["midpoints_left_out"] == {"PD 50%": 0, "PW 50%": 0, "PM 50%": 2, "premarket 50%": 1}
    assert manifest["guides_unavailable_sessions"] is None
    extra_maps, _ = _write_inputs(tmp_path / "in2", {}, [dict(record, extra=record.get("extra", []))
                                                         for record in records])
    with_extra, _ = _run_trades(tmp_path / "extra", maps=extra_maps, bars=bars, ladder="brief-plus-mids-v1",
                                levels="map-and-extra")
    assert _rows(with_extra)[(RERUN_DAY, "CALL")].ladder_rungs == 3
    # A premarket range the record carries is a rung when its midpoint lies beyond the trigger.
    records[0].update(pre_high=104.0, pre_low=102.6)
    maps, bars = _longer_ladder_inputs(tmp_path / "pre", records)
    ledger, manifest = _run_trades(tmp_path / "pre-out", maps=maps, bars=bars, ladder="brief-plus-mids-v1")
    call = _rows(ledger)[(RERUN_DAY, "CALL")]
    assert call.ladder_rungs == 4 and [call.T1, call.T2, call.T3] == [102.0, 102.5, 103.0]   # 103.3 is the fourth
    assert manifest["midpoints_left_out"]["premarket 50%"] == 0
    # Any other ladder counts none.
    _, other = _run_trades(tmp_path / "other", maps=maps, bars=bars, ladder="brief-plus-guides-v1")
    assert other["midpoints_left_out"] is None
    # A record with no levels key at all is refused by name: an absent key is not an empty list.
    keyless = dict(records[0])
    del keyless["levels"]
    with pytest.raises(ValueError, match="ABC.*lacks 'levels'.*brief-plus-mids-v1"):
        trades._ranges(keyless)


def test_builder_unspaced_reads_targets_unspaced_and_names_a_blank_side(tmp_path):
    first, blank = _longer_ladder_records()
    records = [_with_unspaced(first, call=[101.0, 102.0, 103.0], put=[98.0]),
               _with_unspaced(blank, call=[], put=[99.0])]
    maps, bars = _longer_ladder_inputs(tmp_path / "in", records)
    ledger, manifest = _run_trades(tmp_path / "out", maps=maps, bars=bars, ladder="builder-unspaced-v1")
    assert manifest["ladder"] == "builder-unspaced-v1" and manifest["guides_unavailable_sessions"] is None
    rows = _rows(ledger)
    call = rows[(RERUN_DAY, "CALL")]
    assert call.traded and call.ladder_source == "unspaced" and call.ladder_rungs == 3
    assert [call.T1, call.T2, call.T3] == [101.0, 102.0, 103.0]
    put = rows[(BLANK_DAY, "PUT")]
    assert put.traded and put.ladder_source == "unspaced-on-blank" and put.ladder_rungs == 1
    assert put.T1 == 99.0 and np.isnan(put.T2) and np.isnan(put.T3) and put.hold_max_rung == 1
    # A blank side whose unspaced ladder is empty too is no_targets.
    records[1] = _with_unspaced(blank, call=[], put=[])
    maps, bars = _longer_ladder_inputs(tmp_path / "empty", records)
    ledger, _ = _run_trades(tmp_path / "empty-out", maps=maps, bars=bars, ladder="builder-unspaced-v1")
    put = _rows(ledger)[(BLANK_DAY, "PUT")]
    assert put.entry_status == "entered" and put.skip_reason == "no_targets" and np.isnan(put.ladder_rungs)
    # The ladder reads neither the guides nor the level set: it runs on a map that marks them unavailable.
    for record in records:
        record["guides"] = {"status": "params_unavailable", "up": [], "down": []}
    maps, bars = _longer_ladder_inputs(tmp_path / "noguides", records)
    ledger, _ = _run_trades(tmp_path / "noguides-out", maps=maps, bars=bars, ladder="builder-unspaced-v1")
    assert _rows(ledger)[(RERUN_DAY, "CALL")].traded


def test_builder_unspaced_refuses_a_map_without_targets_unspaced_by_name(tmp_path):
    """Refused before any row is written, naming the rule, the key and the first side without it.
    A day with no map to trade is not asked for the key."""
    first, blank = _longer_ladder_records()
    maps, bars = _longer_ladder_inputs(tmp_path / "in")   # the census schema: no targets_unspaced at all
    with pytest.raises(ValueError, match=f"ABC {RERUN_DAY} CALL.*builder-unspaced-v1.*targets_unspaced"):
        _run_trades(tmp_path / "out", maps=maps, bars=bars, ladder="builder-unspaced-v1")
    assert not (tmp_path / "out" / "trades.csv").exists()
    one_short = _with_unspaced(blank, call=[], put=[99.0])
    del one_short["sides"]["PUT"]["targets_unspaced"]
    idle = {"symbol": "ABC", "day": "2026-11-19", "status": "stale_daily", "atr": None, "sides": None}
    maps, bars = _longer_ladder_inputs(tmp_path / "in2", [_with_unspaced(first, call=[101.0], put=[]), one_short, idle])
    with pytest.raises(ValueError, match=f"ABC {BLANK_DAY} PUT.*builder-unspaced-v1.*targets_unspaced"):
        _run_trades(tmp_path / "out2", maps=maps, bars=bars, ladder="builder-unspaced-v1")
    assert not (tmp_path / "out2" / "trades.csv").exists()
    # run_side on such a record is refused by the rule itself, by name and by day.
    side_bars, flagged = _side_bars(trades.read_session_bars(bars, "ABC", BLANK_DAY))
    with pytest.raises(ValueError, match=f"ABC {BLANK_DAY} PUT.*builder-unspaced-v1.*targets_unspaced"):
        trades.run_side(side_bars, "PUT", one_short, CHOICES, "raw", flagged, "builder-unspaced-v1")


def test_midpoint_ranges_match_the_clusters_commands():
    from scripts.analysis.level_study import clusters

    assert trades.MIDPOINT_RANGES == clusters.MIDPOINTS == (
        ("PD 50%", "PDH", "PDL"), ("PW 50%", "PWH", "PWL"), ("PM 50%", "PMH", "PML"))
    assert trades.PREMARKET_MIDPOINT == clusters.PREMARKET_MIDPOINT == "premarket 50%"


def test_default_ladder_rungs_counts_the_maps_targets(tmp_path):
    """ladder_rungs under brief-v1 is the count of map targets the side walked (at most three, the
    targets a rule is given), and under guides-on-blank-v1 the count of guides a blank side took.
    A row that did not reach an ok ladder counts none (NaN, never 0)."""
    four = dict(CALL_SIDE, targets=[102.0, 103.0, 104.0, 105.0])
    maps, bars = _longer_ladder_inputs(tmp_path / "in")
    ledger, _ = _run_trades(tmp_path / "default", maps=maps, bars=bars)
    rows = _rows(ledger)
    assert rows[(RERUN_DAY, "CALL")].traded and rows[(RERUN_DAY, "CALL")].ladder_rungs == 2
    for key, reason in (((RERUN_DAY, "PUT"), "no_cross"), ((BLANK_DAY, "PUT"), "no_targets"),
                        ((BLANK_DAY, "CALL"), "no_cross")):
        assert rows[key].skip_reason == reason and np.isnan(rows[key].ladder_rungs), key
    traded = ledger[ledger.traded.astype(bool)]
    assert (traded.ladder_rungs == traded[["T1", "T2", "T3"]].notna().sum(axis=1)).all()
    maps, bars = _longer_ladder_inputs(tmp_path / "four", _longer_ladder_records(call=four))
    ledger, _ = _run_trades(tmp_path / "four-out", maps=maps, bars=bars)
    call = _rows(ledger)[(RERUN_DAY, "CALL")]
    assert call.ladder_rungs == 3 and (call.T1, call.T2, call.T3) == (102.0, 103.0, 104.0)
    guides, _ = _run_trades(tmp_path / "guides", maps=maps, bars=bars, ladder="guides-on-blank-v1")
    put = _rows(guides)[(BLANK_DAY, "PUT")]
    assert put.traded and put.ladder_source == "guides" and put.ladder_rungs == 1 and put.T1 == 97.0


# --- 7e. The reruns: the second attempt -----------------------------------
#
# Spec: the reruns spec, Design 4. One ticker and one session a fixture: the CALL of CALL_SIDE
# (trigger 100.5, stop 99.5, targets 102.0 and 103.0) against the PUT of PUT_SIDE (trigger 99.0),
# ATR 2.0. In every session the 09:35-09:39 group closes at 100.7, so the first attempt fills at
# 09:40 (minute 10) at 100.7, 1.2 from the structural stop.

AFTER_STOP, AFTER_LOSING = "after-stop-v1", "after-losing-ratchet-v1"
GATES = (AFTER_STOP, AFTER_LOSING)
STOP_PRINT = (100.7, 100.72, 99.45, 100.6)    # a bar that opens above the stop 99.5 and trades through it
T1_PRINT = (100.7, 102.05, 100.68, 100.7)     # a bar that touches T1 102.0 and comes back


def _stopped_then_back() -> list:
    """The 09:50 bar (minute 20) trades through the stop: the first attempt is out at 99.5,
    -1.0 R under all three exits. Its group (09:50-09:54) closes at 100.6, beyond the trigger, so
    a second attempt fills at 09:55 at 100.8, the open of the bar after the group. The tape then
    touches 102.0 at 10:30 and holds 102.1 to the close."""
    rows = _steps((5, 100.0), (15, 100.7), (1, 100.7), (4, 100.6), (35, 100.8), (330, 102.1))
    rows[20] = STOP_PRINT
    return rows


def _touched_t1_then_lost() -> list:
    """The 09:50 bar touches T1, which moves the ratchet's stop to the fill 100.7; the 09:51 bar
    opens at 100.6, under it: the ratchet is out at 100.6 (ratchet_stop, -0.1/1.2 R). The original
    stop is never touched. The 09:50-09:54 group closes at 100.6, so a second attempt would fill
    at 09:55 at 100.8; the tape holds 101.45 from 10:30."""
    rows = _steps((5, 100.0), (15, 100.7), (1, 100.7), (4, 100.6), (35, 100.8), (330, 101.45))
    rows[20] = T1_PRINT
    return rows


def _stopped_then_back_at(minute: int) -> list:
    """Stopped at 09:50 like _stopped_then_back, then 100.0 until *minute* (a multiple of five),
    from which the tape holds 100.7: the group closing at minute + 4 is the first to close beyond
    the trigger after the exit, and a second attempt would fill at minute + 5."""
    rows = _steps((5, 100.0), (15, 100.7), (1, 100.7), (minute - 21, 100.0), (SESSION_MINUTES - minute, 100.7))
    rows[20] = STOP_PRINT
    return rows


def _reentry_inputs(root: Path, rows: list, extra_records: tuple = ()) -> tuple[Path, Path]:
    records = [_map("ABC", RERUN_DAY, CALL_SIDE, PUT_SIDE), *extra_records]
    return _write_inputs(root, {("ABC", RERUN_DAY): rows}, records)


def _attempts(ledger: pd.DataFrame) -> dict:
    return {(row.side, row.attempt): row for row in ledger.itertuples()}


def _first_rows(ledger: pd.DataFrame) -> pd.DataFrame:
    """The attempt 1 rows without the one column a re-entry run writes differently."""
    return ledger[ledger.attempt == 1].drop(columns=["reentry_rule"]).reset_index(drop=True)


def test_reentry_none_writes_the_ledger_of_a_run_without_the_option(tmp_path):
    sessions = {("ABC", RERUN_DAY): _stopped_then_back(), ("ABC", "2026-11-18"): _touched_t1_then_lost()}
    records = [_map("ABC", RERUN_DAY, CALL_SIDE, PUT_SIDE), _map("ABC", "2026-11-18", CALL_SIDE, PUT_SIDE)]
    maps, bars = _write_inputs(tmp_path / "in", sessions, records)
    for stop in ("structural-v1", "five-minute-floored-v1"):
        plain, plain_manifest = _run_trades(tmp_path / f"plain-{stop}", maps=maps, bars=bars, stop=stop)
        none, none_manifest = _run_trades(tmp_path / f"none-{stop}", maps=maps, bars=bars, stop=stop, reentry="none")
        pd.testing.assert_frame_equal(plain, none)     # every column, the dtypes with them
        assert (tmp_path / f"plain-{stop}" / "trades.csv").read_bytes() == \
            (tmp_path / f"none-{stop}" / "trades.csv").read_bytes()
        assert list(none.columns) == MAIN_COLUMNS + NEW_COLUMNS + RERUN_COLUMNS
        assert len(none) == 4 and set(none.attempt) == {1} and set(none.reentry_rule) == {"none"}
        for manifest in (plain_manifest, none_manifest):
            assert manifest["reentry"] == "none" and manifest["second_attempts"] is None
            assert manifest["rows"] == 4 and manifest["traded_rows"] == 2


def test_a_first_attempt_stopped_at_its_original_stop_gets_a_second_row_under_both_gates(tmp_path):
    maps, bars = _reentry_inputs(tmp_path / "in", _stopped_then_back())
    none, _ = _run_trades(tmp_path / "none", maps=maps, bars=bars)
    side_bars, flagged = _side_bars(trades.read_session_bars(bars, "ABC", RERUN_DAY))
    record = _map("ABC", RERUN_DAY, CALL_SIDE, PUT_SIDE)
    for gate in GATES:
        ledger, manifest = _run_trades(tmp_path / gate, maps=maps, bars=bars, reentry=gate)
        # One more row, straight after the first attempt's.
        assert list(zip(ledger.side, ledger.attempt)) == [("CALL", 1), ("CALL", 2), ("PUT", 1)], gate
        assert set(ledger.reentry_rule) == {gate}
        assert list(ledger.columns) == MAIN_COLUMNS + NEW_COLUMNS + RERUN_COLUMNS
        # The first attempt's row, and the idle PUT's, are the rows of a run without the option.
        pd.testing.assert_frame_equal(_first_rows(ledger), _first_rows(none))
        first, second = _attempts(ledger)[("CALL", 1)], _attempts(ledger)[("CALL", 2)]
        assert first.traded and (first.entry_min, first.fill, first.stop) == (10, 100.7, 99.5)
        assert (first.ratchet_exit_bar, first.ratchet_exit_reason) == (20, "stop")
        assert first.t1_or_loss_r == first.ratchet_r == first.hold_r == pytest.approx(-1.0)
        # The second attempt: the 09:50-09:54 group confirms, the fill is the 09:55 open.
        assert second.traded and second.entry_status == "entered" and pd.isna(second.skip_reason)
        assert (second.confirm_bar, second.entry_min, second.fill) == (24, 25, 100.8)
        # Its side columns are the first row's.
        for column in ("symbol", "day", "side", "atr", "trigger", "brief_stop", "n_bars", "entry_rule", "filter_rule",
                       "stop_rule", "exit_rules", "touch_source", "touch_flagged", "opened_through", "ladder_rule",
                       "trigger_rule", "level_set"):
            assert getattr(second, column) == getattr(first, column), column
        # Its own filter reading, stop, ladder and exits, computed as a first attempt's are.
        assert second.range_so_far_atr == pytest.approx((100.72 - 99.45) / 2.0)
        assert second.stop == 99.5 and second.risk_atr == pytest.approx(1.3 / 2.0)
        assert (second.T1, second.T2, second.ladder_rungs, second.ladder_source) == (102.0, 103.0, 2, "brief")
        assert (second.t1_or_loss_exit_bar, second.t1_or_loss_exit_reason) == (60, "target")
        assert second.t1_or_loss_r == pytest.approx(1.2 / 1.3)
        assert (second.ratchet_exit_bar, second.ratchet_exit_reason, second.ratchet_max_rung) == (389, "close", 1)
        assert second.ratchet_r == pytest.approx(1.0) and second.hold_r == pytest.approx(1.0)
        assert second.ratchet_mfe_r == pytest.approx((102.12 - 100.8) / 1.3)
        assert manifest["reentry"] == gate
        assert manifest["second_attempts"] == {"gated": 1, "written": 1, "refused": {}}
        assert manifest["rows"] == 3 and manifest["traded_rows"] == 2
        # The function the run calls: one or two rows and no refusal.
        rows, refusal = trades.run_side_attempts(side_bars, "CALL", record, CHOICES, "raw", flagged, reentry=gate)
        assert [row["attempt"] for row in rows] == [1, 2] and refusal is None
        assert rows[1]["fill"] == 100.8 and rows[1]["reentry_rule"] == gate
        rows, refusal = trades.run_side_attempts(side_bars, "PUT", record, CHOICES, "raw", flagged, reentry=gate)
        assert [row["attempt"] for row in rows] == [1] and refusal is None and rows[0]["skip_reason"] == "no_cross"
    # run_side still returns the first attempt's row.
    alone = trades.run_side(side_bars, "CALL", record, CHOICES, "raw", flagged)
    assert alone["attempt"] == 1 and alone["fill"] == 100.7 and alone["reentry_rule"] == "none"
    rows, refusal = trades.run_side_attempts(side_bars, "CALL", record, CHOICES, "raw", flagged)
    assert rows == [alone] and refusal is None


def test_a_first_attempt_that_touched_t1_and_lost_at_the_moved_stop_gets_one_only_under_after_losing_ratchet(tmp_path):
    maps, bars = _reentry_inputs(tmp_path / "in", _touched_t1_then_lost())
    none, _ = _run_trades(tmp_path / "none", maps=maps, bars=bars)
    stop_gate, stop_manifest = _run_trades(tmp_path / "stop", maps=maps, bars=bars, reentry=AFTER_STOP)
    first = _attempts(stop_gate)[("CALL", 1)]
    assert (first.ratchet_exit_bar, first.ratchet_exit_reason, first.ratchet_max_rung) == (21, "ratchet_stop", 1)
    assert first.ratchet_r == pytest.approx(-0.1 / 1.2) and first.ratchet_r < 0
    # after-stop-v1: the first attempt did not end at its original stop. No second row, nothing gated.
    assert list(zip(stop_gate.side, stop_gate.attempt)) == [("CALL", 1), ("PUT", 1)]
    assert stop_manifest["second_attempts"] == {"gated": 0, "written": 0, "refused": {}}
    pd.testing.assert_frame_equal(_first_rows(stop_gate), _first_rows(none))
    # after-losing-ratchet-v1: its ratchet R is below zero.
    losing, losing_manifest = _run_trades(tmp_path / "losing", maps=maps, bars=bars, reentry=AFTER_LOSING)
    assert list(zip(losing.side, losing.attempt)) == [("CALL", 1), ("CALL", 2), ("PUT", 1)]
    assert losing_manifest["second_attempts"] == {"gated": 1, "written": 1, "refused": {}}
    pd.testing.assert_frame_equal(_first_rows(losing), _first_rows(none))
    second = _attempts(losing)[("CALL", 2)]
    assert second.traded and (second.confirm_bar, second.entry_min, second.fill, second.stop) == (24, 25, 100.8, 99.5)
    assert (second.ratchet_exit_reason, second.ratchet_max_rung) == ("close", 0)
    assert second.ratchet_r == pytest.approx((101.45 - 100.8) / 1.3)


def test_a_second_close_after_the_cutoff_writes_no_row(tmp_path):
    """The first close beyond the trigger after the exit is the 11:30-11:34 group's: the second
    fill would be at 11:35, minute 125, after the cutoff (120). One group earlier it is at 11:30,
    on the cutoff, and is a row."""
    maps, bars = _reentry_inputs(tmp_path / "late", _stopped_then_back_at(120))
    none, _ = _run_trades(tmp_path / "none", maps=maps, bars=bars)
    side_bars, flagged = _side_bars(trades.read_session_bars(bars, "ABC", RERUN_DAY))
    for gate in GATES:
        ledger, manifest = _run_trades(tmp_path / gate, maps=maps, bars=bars, reentry=gate)
        assert list(zip(ledger.side, ledger.attempt)) == [("CALL", 1), ("PUT", 1)], gate
        pd.testing.assert_frame_equal(_first_rows(ledger), _first_rows(none))
        assert manifest["second_attempts"] == {"gated": 1, "written": 0, "refused": {"late_cross": 1}}
        assert manifest["rows"] == 2 and manifest["traded_rows"] == 1
        rows, refusal = trades.run_side_attempts(side_bars, "CALL", _map("ABC", RERUN_DAY, CALL_SIDE, PUT_SIDE),
                                                 CHOICES, "raw", flagged, reentry=gate)
        assert [row["attempt"] for row in rows] == [1] and refusal == "late_cross"
    maps, bars = _reentry_inputs(tmp_path / "on-time", _stopped_then_back_at(115))
    ledger, manifest = _run_trades(tmp_path / "on-time-out", maps=maps, bars=bars, reentry=AFTER_STOP)
    second = _attempts(ledger)[("CALL", 2)]
    assert second.traded and (second.confirm_bar, second.entry_min, second.fill) == (119, 120, 100.7)
    assert manifest["second_attempts"] == {"gated": 1, "written": 1, "refused": {}}


def test_a_second_close_that_never_comes_is_counted_as_no_cross(tmp_path):
    """Stopped at 09:50 and no later group closes beyond the trigger: no row, and the manifest
    says why (the plan's open point 15: every refusal is counted under its own reason)."""
    rows = _steps((5, 100.0), (15, 100.7), (370, 100.0))
    rows[20] = STOP_PRINT
    maps, bars = _reentry_inputs(tmp_path / "in", rows)
    ledger, manifest = _run_trades(tmp_path / "out", maps=maps, bars=bars, reentry=AFTER_STOP)
    assert list(zip(ledger.side, ledger.attempt)) == [("CALL", 1), ("PUT", 1)]
    assert manifest["second_attempts"] == {"gated": 1, "written": 0, "refused": {"no_cross": 1}}


def test_a_second_fill_at_or_beyond_the_stop_is_counted_and_writes_no_row(tmp_path):
    """The 09:50-09:54 group confirms at 100.6 and the 09:55 bar opens at 99.4, under the stop
    99.5: the stop rule refuses the second attempt as it would a first (fill_beyond_stop)."""
    rows = _steps((5, 100.0), (15, 100.7), (1, 100.7), (4, 100.6), (1, 99.4), (364, 100.0))
    rows[20] = STOP_PRINT
    maps, bars = _reentry_inputs(tmp_path / "in", rows)
    none, _ = _run_trades(tmp_path / "none", maps=maps, bars=bars)
    for gate in GATES:
        ledger, manifest = _run_trades(tmp_path / gate, maps=maps, bars=bars, reentry=gate)
        assert list(zip(ledger.side, ledger.attempt)) == [("CALL", 1), ("PUT", 1)], gate
        pd.testing.assert_frame_equal(_first_rows(ledger), _first_rows(none))
        assert manifest["second_attempts"] == {"gated": 1, "written": 0, "refused": {"fill_beyond_stop": 1}}


def test_a_second_fill_after_the_opposite_trigger_printed_writes_no_row(tmp_path):
    """Stopped at 09:50; the 10:00 bar prints 98.95, under the PUT trigger 99.0; the 10:10-10:14
    group closes at 100.7, so the second fill would be at 10:15, after that print."""
    rows = _steps((5, 100.0), (15, 100.7), (1, 100.7), (19, 100.0), (350, 100.7))
    rows[20] = STOP_PRINT
    rows[30] = (100.0, 100.02, 98.95, 100.0)
    maps, bars = _reentry_inputs(tmp_path / "in", rows)
    none, _ = _run_trades(tmp_path / "none", maps=maps, bars=bars)
    for gate in GATES:
        ledger, manifest = _run_trades(tmp_path / gate, maps=maps, bars=bars, reentry=gate)
        assert list(zip(ledger.side, ledger.attempt)) == [("CALL", 1), ("PUT", 1)], gate
        pd.testing.assert_frame_equal(_first_rows(ledger), _first_rows(none))
        # The first attempt filled at 09:40, before the print, and traded.
        assert _attempts(ledger)[("CALL", 1)].traded
        assert manifest["second_attempts"] == {"gated": 1, "written": 0, "refused": {"opposite_printed_first": 1}}


def test_never_a_third_row(tmp_path):
    """The second attempt (09:55 at 100.7) is stopped at 10:10 at its original stop too, and the
    10:10-10:14 group closes beyond the trigger again. There is no third attempt."""
    rows = _steps((5, 100.0), (15, 100.7), (1, 100.7), (4, 100.6), (15, 100.7), (1, 100.7), (4, 100.6), (345, 100.7))
    rows[20] = rows[40] = STOP_PRINT
    maps, bars = _reentry_inputs(tmp_path / "in", rows)
    side_bars, flagged = _side_bars(trades.read_session_bars(bars, "ABC", RERUN_DAY))
    # What a third pass would enter: the rule's own scan from the second attempt's exit bar.
    stopped_again = rules.Exit("ratchet-v1", 40, 99.5, "stop", 0, 100.72, -1.0)
    third = rules.second_entry(side_bars, "CALL", trigger=100.5, gate=AFTER_STOP, first_exit=stopped_again,
                               entry_rule="confirmed-close-v1")
    assert (third.status, third.fill_bar) == ("entered", 45)
    for gate in GATES:
        ledger, manifest = _run_trades(tmp_path / gate, maps=maps, bars=bars, reentry=gate)
        assert list(zip(ledger.side, ledger.attempt)) == [("CALL", 1), ("CALL", 2), ("PUT", 1)], gate
        second = _attempts(ledger)[("CALL", 2)]
        assert (second.entry_min, second.fill, second.ratchet_exit_bar, second.ratchet_exit_reason) == \
            (25, 100.7, 40, "stop")
        assert second.ratchet_r == pytest.approx(-1.0)
        assert manifest["second_attempts"] == {"gated": 1, "written": 1, "refused": {}}
        rows_, refusal = trades.run_side_attempts(side_bars, "CALL", _map("ABC", RERUN_DAY, CALL_SIDE, PUT_SIDE),
                                                  CHOICES, "raw", flagged, reentry=gate)
        assert [row["attempt"] for row in rows_] == [1, 2] and refusal is None


def test_attempt_is_one_on_every_other_row(tmp_path):
    """A day with no map to trade, a day with no bars, an idle side and the first attempt all
    hold attempt 1; the option is on every row."""
    extra = (_map("ABC", "2026-11-19", CALL_SIDE, PUT_SIDE),                          # no stored bar that day
             _map("ABC", "2026-11-20", CALL_SIDE, PUT_SIDE, status="stale_daily"))    # no map to trade
    maps, bars = _reentry_inputs(tmp_path / "in", _stopped_then_back(), extra)
    for gate in GATES:
        ledger, _ = _run_trades(tmp_path / gate, maps=maps, bars=bars, reentry=gate)
        assert list(zip(ledger.day, ledger.side, ledger.attempt)) == [
            (RERUN_DAY, "CALL", 1), (RERUN_DAY, "CALL", 2), (RERUN_DAY, "PUT", 1),
            ("2026-11-19", "CALL", 1), ("2026-11-19", "PUT", 1), ("2026-11-20", "CALL", 1), ("2026-11-20", "PUT", 1)]
        assert ledger.skip_reason.fillna("").tolist() == ["", "", "no_cross", "no_bars", "no_bars", "stale_daily",
                                                           "stale_daily"]
        assert set(ledger.reentry_rule) == {gate}
        # Every attempt 2 row is a trade.
        assert ledger[ledger.attempt == 2].traded.all()
    none, _ = _run_trades(tmp_path / "none", maps=maps, bars=bars, reentry="none")
    assert len(none) == 6 and set(none.attempt) == {1} and set(none.reentry_rule) == {"none"}


def test_reentry_refuses_exits_without_the_ratchet_by_name(tmp_path):
    maps, bars = _reentry_inputs(tmp_path / "in", _stopped_then_back())
    side_bars, flagged = _side_bars(trades.read_session_bars(bars, "ABC", RERUN_DAY))
    record = _map("ABC", RERUN_DAY, CALL_SIDE, PUT_SIDE)
    without = "t1-or-loss-v1,hold-v1"
    for gate in GATES:
        with pytest.raises(ValueError, match=f"{gate}.*ratchet-v1"):
            _run_trades(tmp_path / gate, maps=maps, bars=bars, reentry=gate, exits=without)
        assert not (tmp_path / gate).exists()      # refused before any row
        with pytest.raises(ValueError, match="ratchet-v1"):
            trades.run_side_attempts(side_bars, "CALL", record, dict(CHOICES, exits=without.split(",")), "raw",
                                     flagged, reentry=gate)
    # Without re-entry, main's run with those exits is still a run.
    ledger, manifest = _run_trades(tmp_path / "none", maps=maps, bars=bars, reentry="none", exits=without)
    assert len(ledger) == 2 and "ratchet_r" not in ledger.columns and manifest["second_attempts"] is None
    # A gate the rules do not have: refused by name by the run, and by the parser.
    with pytest.raises(ValueError, match="after-stop-v2"):
        trades.run(maps, bars, CHOICES, "raw", tmp_path / "unknown", reentry="after-stop-v2")
    assert not (tmp_path / "unknown").exists()
    with pytest.raises(ValueError, match="after-stop-v2"):
        trades.run_side_attempts(side_bars, "CALL", record, CHOICES, "raw", flagged, reentry="after-stop-v2")
    with pytest.raises(SystemExit):
        _run_trades(tmp_path / "parser", maps=maps, bars=bars, reentry="after-stop-v2")
    assert trades._parser().parse_args(["--maps", "m", "--bars-dir", "b", "--entry", "confirmed-close-v1",
                                        "--filter", "day-type-v1", "--stop", "structural-v1", "--exits", EXITS,
                                        "--touch", "raw", "--out", "o"]).reentry == "none"


def test_a_second_attempt_under_the_five_minute_stop_takes_its_own_groups_extreme(tmp_path):
    """Under five-minute-floored-v1 the first attempt's stop is its confirming group's low, 100.3
    (the 09:36 bar), and the 09:50 bar trades through it. The 09:50-09:54 group closes at 100.4,
    inside the trigger; the 09:55-09:59 group closes at 100.8 and its low is 100.1 (the 09:56
    bar). The second attempt fills at 10:00 at 100.8 with its stop at 100.1: its own group's
    extreme, not the first attempt's and not the map's."""
    rows = _steps((5, 100.0), (15, 100.7), (1, 100.7), (4, 100.4), (35, 100.8), (330, 101.5))
    rows[6] = (100.7, 100.72, 100.3, 100.7)
    rows[20] = (100.7, 100.72, 100.25, 100.4)
    rows[26] = (100.8, 100.82, 100.1, 100.8)
    maps, bars = _reentry_inputs(tmp_path / "in", rows)
    none, _ = _run_trades(tmp_path / "none", maps=maps, bars=bars, stop="five-minute-floored-v1")
    for gate in GATES:
        ledger, manifest = _run_trades(tmp_path / gate, maps=maps, bars=bars, stop="five-minute-floored-v1",
                                       reentry=gate)
        assert list(zip(ledger.side, ledger.attempt)) == [("CALL", 1), ("CALL", 2), ("PUT", 1)], gate
        pd.testing.assert_frame_equal(_first_rows(ledger), _first_rows(none))
        first, second = _attempts(ledger)[("CALL", 1)], _attempts(ledger)[("CALL", 2)]
        assert first.stop == pytest.approx(100.3) and first.risk_atr == pytest.approx(0.2)
        assert (first.ratchet_exit_bar, first.ratchet_exit_reason) == (20, "stop")
        assert first.ratchet_r == pytest.approx(-1.0)
        assert (second.confirm_bar, second.entry_min, second.fill) == (29, 30, 100.8)
        assert second.stop == pytest.approx(100.1) and second.risk_atr == pytest.approx(0.35)
        assert second.brief_stop == 99.5 and second.stop_rule == "five-minute-floored-v1"
        assert (second.ratchet_exit_reason, second.ratchet_max_rung) == ("close", 0)
        assert second.ratchet_r == pytest.approx(1.0)
        assert manifest["second_attempts"] == {"gated": 1, "written": 1, "refused": {}}


def test_ten_minute_refuses_a_ledger_with_a_second_attempt_by_name(tmp_path):
    """ten_minute describes a side's first ten minutes: a ledger with an attempt 2 row is
    refused, naming the ledger, the column and the gate that wrote the row."""
    from scripts.analysis.level_study import ten_minute
    maps, bars = _reentry_inputs(tmp_path / "in", _stopped_then_back())
    ledger, _ = _run_trades(tmp_path / "out", maps=maps, bars=bars, reentry=AFTER_STOP)
    assert (ledger.attempt == 2).sum() == 1
    path = tmp_path / "out" / "trades.csv"
    with pytest.raises(ValueError, match="attempt") as refused:
        ten_minute.run(path, bars, "raw", tmp_path / "ten")
    assert str(path) in str(refused.value) and AFTER_STOP in str(refused.value)
    assert not (tmp_path / "ten").exists()
    with pytest.raises(ValueError, match="attempt"):
        ten_minute.main(["--trades", str(path), "--bars-dir", str(bars), "--touch", "raw", "--out",
                         str(tmp_path / "ten")])
    # The refusal reads the attempt column, not the option: a re-entry run that wrote no second
    # row holds the rows of a run without the option, and is not refused for its attempts.
    maps, bars = _reentry_inputs(tmp_path / "late", _stopped_then_back_at(120))
    ledger, _ = _run_trades(tmp_path / "late-out", maps=maps, bars=bars, reentry=AFTER_STOP)
    assert set(ledger.attempt) == {1}
    ten_minute.check_first_attempts(ledger, tmp_path / "late-out" / "trades.csv")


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


def _tape_bars(causes, tape: ScratchTape, day: str) -> tuple[rules.SideBars, int]:
    """One day's bars for a rerun under *causes*, and their flagged bar-side count: the command's
    session, or the stored bars through 15:59 ET under half_day_after_close; the clipped high and
    low under flagged_bar; each bar's index for its minute under bar_index_entry_minute."""
    clipped = "flagged_bar" in causes
    through_1559 = "half_day_after_close" in causes
    frame = tape.day(day, clipped) if through_1559 else tape.session(day, clipped)
    bars, flagged = _side_bars(frame)
    if clipped:
        flagged = len(tape.clipped_sides(day, through_1559=through_1559))
    if "bar_index_entry_minute" in causes:
        bars = _counting_bars(bars)
    return bars, flagged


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
    bars, flagged = _tape_bars(causes, tape, record["day"])
    if "opened_through" in causes:
        bars = _without_opening_gap(bars, side, record["sides"][side]["trigger"])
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


# --- 9. The record's variant outputs (the reruns spec, Design 6) ---------
#
# Three fixtures cut from the record's archived output files (the scratch runs trigger_defs.py and
# exp3.py wrote them; no archived script is run here or anywhere): E3's prices, E13's ladders and
# E8's second attempts. tests/fixtures/level_study/provenance.json, key record_outputs, names the
# archive, the nine source files and each cut. The hashes below are the reruns plan's table
# (Task 9), so an edit of a fixture, of the provenance or of this table shows.

RECORD_E3 = FIXTURES / "record-e3-prices.csv"
RECORD_E13 = FIXTURES / "record-e13-ladders.csv"
RECORD_E8 = FIXTURES / "record-e8-second-attempts.csv"
RECORD_ARCHIVE_SHA256 = "130c345d779af4a37fa24c0b8f0a45f8564c07f6d4a61b4102633b6a6bd33cf7"
RECORD_SOURCE_SHA256 = {
    "trigdefs-clean-min0.10-IWM.csv": "0ed41a07b84cc11fb971bd425a2dcbb7980f46f080eb894588e36cadb47b897f",
    "trigdefs-clean-min0.10-QQQ.csv": "9b0e1b42055d587b25dc8f65d2d917aa3f0e4b21dac7b66ad643a46bfb16996c",
    "trigdefs-clean-min0.10-SPY.csv": "884fc4cd2ca81054b047c226c8a1a3d03d62db094d52f3a3d364927c45d818e4",
    "exp3-struct-ladders2-IWM.csv": "bc4a82a8746063c952123a226aace2d56778e443e7cfae889be99206d803a05b",
    "exp3-struct-ladders2-QQQ.csv": "497b5e37cb10a248163027fcfbefff536bd9797b7bfcb0f32a4c04cd0b1f84f5",
    "exp3-struct-ladders2-SPY.csv": "2819092de703bacc28732dde61a8a09f0a21b21fa17dd5dd8608c883e195e7f2",
    "exp3-struct-reentry-IWM.csv": "3f820cc36f145566e2fbb43c8ddaf6ceae67a5a65be990f9d96334e0c05909cc",
    "exp3-struct-reentry-QQQ.csv": "155bd6a2a7452efe283bb58bd59d3ef6dd32986352f726c59e0884c72701d116",
    "exp3-struct-reentry-SPY.csv": "9f6b807cb183604a5650690dc2ee59f3157ff2ed4d67d620da554cff1f6fb5b3",
}
RECORD_E3_ROWS = {"nearest-any-v1": 14014, "nearest-any-floored-v1": 13992, "nearest-structural-v1": 13286,
                  "brief-trigger-v1": 13432}
RECORD_E13_ROWS = {"nearest-first-v1": 4128, "brief-plus-guides-v1": 4128, "brief-plus-mids-v1": 4128}
RECORD_E13_MEAN_R = {"nearest-first-v1": 0.041, "brief-plus-guides-v1": 0.062, "brief-plus-mids-v1": 0.027}
SIDE_KEY = ["symbol", "day", "side"]


def _record_fixture(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, comment="#", dtype={"day": str})


def _side_keys(frame: pd.DataFrame) -> set:
    return set(zip(frame["symbol"], frame["day"], frame["side"]))


def test_record_output_fixtures_match_their_provenance():
    """Each fixture is the file its provenance entry describes (sha256, rows, columns), cut from
    the nine source files the reruns plan names; E13 holds each of the record's 4,128 trades once a
    rule, and each of E8's 108 second attempts is on one of those sides."""
    provenance = json.loads((FIXTURES / "provenance.json").read_text())["record_outputs"]
    assert provenance["archive_sha256"] == RECORD_ARCHIVE_SHA256
    assert provenance["source_sha256"] == RECORD_SOURCE_SHA256
    assert set(provenance["fixtures"]) == {RECORD_E3.name, RECORD_E13.name, RECORD_E8.name}
    frames = {}
    for path in (RECORD_E3, RECORD_E13, RECORD_E8):
        entry = provenance["fixtures"][path.name]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == entry["sha256"], path.name
        frames[path.name] = _record_fixture(path)
        assert list(frames[path.name].columns) == entry["columns"], path.name
        assert len(frames[path.name]) == entry["rows"], path.name
        assert set(entry["source_files"]) <= set(RECORD_SOURCE_SHA256), path.name
        assert not frames[path.name].isna().any().any(), path.name
    e3, e13, e8 = (frames[path.name] for path in (RECORD_E3, RECORD_E13, RECORD_E8))

    assert e3["rule"].value_counts().to_dict() == RECORD_E3_ROWS
    assert provenance["fixtures"][RECORD_E3.name]["rows_by_rule"] == RECORD_E3_ROWS
    assert len(e3) == 54724 and not e3.duplicated(SIDE_KEY + ["rule"]).any()
    assert set(e3["side"]) == set(trades.SIDES) and set(e3["symbol"]) == {"IWM", "QQQ", "SPY"}

    trades_4128 = _side_keys(pd.read_csv(EXPECTED, comment="#", dtype={"day": str}))
    assert len(trades_4128) == 4128
    assert e13["rule"].value_counts().to_dict() == RECORD_E13_ROWS
    assert provenance["fixtures"][RECORD_E13.name]["rows_by_rule"] == RECORD_E13_ROWS
    assert len(e13) == 12384 and not e13.duplicated(SIDE_KEY + ["rule"]).any()
    for rule, mean_r in RECORD_E13_MEAN_R.items():
        of_rule = e13[e13["rule"] == rule]
        assert _side_keys(of_rule) == trades_4128, rule
        assert round(float(of_rule["ratchet_r"].mean()), 3) == mean_r, rule   # the record's E13 rows

    assert len(e8) == 108 and not e8.duplicated(SIDE_KEY).any()
    assert _side_keys(e8) <= trades_4128
    assert int((e8["first_ratchet_r"] <= -0.999).sum()) == 78
    assert provenance["fixtures"][RECORD_E8.name]["rows_after_a_first_attempt_at_or_below_minus_0.999"] == 78
    assert (e8["first_ratchet_r"] < 0).all()          # the record's gate: a losing first ratchet exit


# --- 10. The new rules against the record's outputs (the reruns spec, Design 6) ---
#
# done_when item 6 of the reruns spec, in three parts, each against a fixture of section 9:
#
#   E3 prices           over the census maps under --levels map-and-extra, on every side the record
#                       lists: each nearest-level rule's trigger and stop (to the price tolerance)
#                       and the full ladder's rung count on that trigger; under brief-trigger-v1
#                       the map's own trigger and stop and the full ladder's rung count on it.
#                       This part reads the maps only. It has no named cause: a side that differs
#                       fails.
#   E13 ladders         each of the record's 4,128 trades under nearest-first-v1 (level set
#                       map-and-extra, as the record's nearest level was read), brief-plus-guides-v1
#                       and brief-plus-mids-v1: the record's entry minute, risk in ATR, ratchet R
#                       (within R_TOLERANCE) and rungs reached.
#   E8 second attempts  the record's 4,128 sides under --reentry after-losing-ratchet-v1 and
#                       brief-v1: each of the record's 108 second attempts with its entry minute,
#                       risk, ratchet R and rungs reached, after a first attempt with the record's
#                       entry minute, ratchet R, rungs reached and ratchet exit bar; and no attempt
#                       2 row on a side the record gives none.
#
# E13 and E8 run the module's own rules (trades.run_side_attempts: trigger, entry, filter, stop,
# ladder, exits, second attempt, in the command's order) over the record's bars, raw, with the
# structural stop and confirmed-close-any-open-v1: the scratch had no opening-gap check, which
# section 8 reproduces with its opened_through cause and this section with the entry rule itself.
# The record's max_rung is its shared rung counter at the bar its last open exit mode closed, which
# is hold-v1's count (trades.RUNG_COLUMNS), not the ratchet's.
#
# A row that differs from the record is explained as in section 8: by the smallest set of named
# causes whose deviations, applied together in one rerun, reproduce the record's row. Each cause
# is a difference between the record's scratch and the repository's rules, with a condition read
# from the inputs (the map, the stored bars, the record's own row) and never from the size of the
# difference; only causes whose condition holds are tried. A row no set reproduces fails, and so
# does a row two sets of the smallest size reproduce. There is no cause for the rest.
#
#   half_day_after_close    as section 8: session_close is 13:00 ET; rerun through 15:59 ET
#   structural_floor        as section 8: an attempt's risk in the record is 0.10 ATR; rerun with
#                           the structural stop moved to at least 0.10 ATR from the fill. exp3.py
#                           floors every attempt from its own fill, so here the deviation is the
#                           stop rule floored (the module's own floor, five-minute-floored-v1's,
#                           taken from the brief's stop), which a second attempt meets again
#   flagged_bar             as section 8: a flagged bar-side through 15:59 ET; rerun on the clipped
#                           bars
#   bar_index_entry_minute  as section 8: the session is missing a bar; rerun counting bars
#   ladder_from_put_trigger a CALL side under brief-plus-guides-v1 or brief-plus-mids-v1 whose
#                           ladder built from the PUT side's trigger is not the ladder built from
#                           its own; rerun with the ladder rule given the PUT side's trigger
#
# ladder_from_put_trigger is a defect of the record's script, not a choice of its simulator, and
# the record's E13 means for these two ladders carry it. exp3.py builds a side's guides beyond the
# trigger (guides_beyond), its midpoints beyond the trigger (sess50) and the order of both merged
# ladders (sp_guides, sp_sess50) in its output loop, from the variable tg. tg is assigned in the
# entry loop above it, which runs the CALL and then the PUT, so in the output loop it is the PUT
# side's trigger for every row of the day. On a CALL row a guide or midpoint between the two
# triggers therefore becomes a rung below the CALL's own trigger, which the first bar at or above
# it counts as reached. The record's spaced and nearest-first ladders are built in the entry loop
# with the side's own trigger and are not touched, so nearest-first-v1 and E8 (brief-v1) never
# meet this cause, and no PUT row does. The repository's rules take the side's own trigger: the
# record's row is reproduced only by giving the rule the PUT trigger, and the rule is not changed.

VARIANT_CHOICES = dict(CHOICES, entry="confirmed-close-any-open-v1")
LADDER_FROM_PUT_TRIGGER = "ladder_from_put_trigger"
VARIANT_CAUSES = ("half_day_after_close", "structural_floor", "flagged_bar", "bar_index_entry_minute",
                  LADDER_FROM_PUT_TRIGGER)
PUT_TRIGGER_LADDERS = (rules.LADDER_BRIEF_PLUS_GUIDES, rules.LADDER_BRIEF_PLUS_MIDS)
E3_LEVELS = "map-and-extra"
E13_LEVELS = {"nearest-first-v1": "map-and-extra", "brief-plus-guides-v1": "map", "brief-plus-mids-v1": "map"}
E8_GATE = "after-losing-ratchet-v1"
EQUAL = "equal"
E8_SECOND = "E8 second attempts"
E8_NO_SECOND = "E8 sides the record gives no second attempt"


def _floored_structural_stop(side: str, fill: float, brief_stop: float, atr: float) -> rules.Stop:
    """The structural_floor deviation as a stop rule: the brief's stop moved to at least
    SCRATCH_MIN_RISK_ATR from the fill, by the module's own floor (five-minute-floored-v1's, taken
    from the brief's stop where that rule takes the group's extreme). exp3.py applies its MINRISK to
    every attempt from that attempt's fill, and so does this."""
    assert rules.PARAMS["min_risk_atr"] == SCRATCH_MIN_RISK_ATR
    floored = rules.stop_five_minute_floored(side, fill=fill, group_extreme=brief_stop, atr=atr)
    return dataclasses.replace(floored, rule=rules.STOP_STRUCTURAL)


def _call_ladder(record: dict, ladder: str, trigger: float, rule=None) -> rules.Ladder:
    """The CALL side's ladder under *ladder* on *trigger*, from the inputs the command gives the
    rule (the map's targets, guides and range ends; these two rules read no level set)."""
    rule = rule or rules.LADDER_RULES[ladder]
    return rule("CALL", trigger=float(trigger), targets=trades._targets(record["sides"]["CALL"]),
                guides=trades._guides(record, "CALL"), levels=None,
                ranges=trades._ranges(record) if ladder == rules.LADDER_BRIEF_PLUS_MIDS else None, unspaced=None)


def ladder_from_put_trigger_differs(record: dict, side: str, ladder: str) -> bool:
    """ladder_from_put_trigger's condition, read from the map alone: a CALL side under one of the
    two ladders the record's output loop built from tg, whose ladder from the PUT side's trigger is
    not its ladder from its own."""
    if side != "CALL" or ladder not in PUT_TRIGGER_LADDERS:
        return False
    triggers = {name: record["sides"][name]["trigger"] for name in trades.SIDES}
    if None in triggers.values():   # exp3.py skips a day without both triggers: it has no row here
        raise ValueError(f"{record['symbol']} {record['day']}: a record row on a day without both triggers")
    return _call_ladder(record, ladder, triggers["PUT"]) != _call_ladder(record, ladder, triggers["CALL"])


@contextlib.contextmanager
def _ladder_rule_from_put_trigger(record: dict, ladder: str):
    """The ladder_from_put_trigger deviation: the module's own *ladder* rule, called with the PUT
    side's trigger in place of the trigger the command passes it."""
    real, put = rules.LADDER_RULES[ladder], float(record["sides"]["PUT"]["trigger"])

    def from_put_trigger(side, *, trigger, **inputs):
        return real(side, trigger=put, **inputs)

    with mock.patch.dict(rules.LADDER_RULES, {ladder: from_put_trigger}):
        yield


def rerun_variant(causes, tape: ScratchTape, record: dict, side: str, *, ladder: str, levels: str = "map",
                  reentry: str = "none") -> list[dict]:
    """The command's rows for one side (trades.run_side_attempts: the module's rules in the
    command's order, one row or two) under VARIANT_CHOICES and the *ladder*, *levels* and *reentry*
    given, with each deviation in *causes* applied together."""
    causes = frozenset([causes] if isinstance(causes, str) else causes)
    unknown = causes - set(VARIANT_CAUSES)
    if unknown:
        raise ValueError(f"unknown causes {sorted(unknown)}")
    bars, flagged = _tape_bars(causes, tape, record["day"])
    with contextlib.ExitStack() as deviations:
        if "structural_floor" in causes:
            deviations.enter_context(mock.patch.object(rules, "stop_structural", _floored_structural_stop))
        if LADDER_FROM_PUT_TRIGGER in causes:
            if side != "CALL" or ladder not in PUT_TRIGGER_LADDERS:
                raise ValueError(f"{LADDER_FROM_PUT_TRIGGER} is a deviation of a CALL side under {PUT_TRIGGER_LADDERS}")
            deviations.enter_context(_ladder_rule_from_put_trigger(record, ladder))
        rows, _refusal = trades.run_side_attempts(bars, side, record, VARIANT_CHOICES, "raw", flagged, ladder,
                                                  levels=levels, reentry=reentry)
    return rows


def variant_conditions(tape: ScratchTape, record: dict, side: str, ladder: str, record_risks_atr) -> list[str]:
    """The causes whose condition holds for one side, in VARIANT_CAUSES order: section 8's for the
    day's bars (the opening-gap one left out: the entry rule here has no gap check),
    structural_floor when one of the record's attempts on the side (*record_risks_atr*, each
    attempt's risk in ATR as the record wrote it) is at the scratch's floor, and
    ladder_from_put_trigger's from the map."""
    holds = set(applicable_causes(tape, record, side, None))
    if any(abs(float(risk) - SCRATCH_MIN_RISK_ATR) <= FLOOR_TOLERANCE for risk in record_risks_atr):
        holds.add("structural_floor")
    if ladder_from_put_trigger_differs(record, side, ladder):
        holds.add(LADDER_FROM_PUT_TRIGGER)
    return [cause for cause in VARIANT_CAUSES if cause in holds]


def explain_variant(rerun, reproduces, conditions) -> dict:
    """One side against the record: the command's rows (``rerun(())``), whether they are the
    record's (``reproduces``), and when they are not, the causes whose condition holds
    (``conditions()``) and the smallest sets of them whose rerun reproduces the record, tried by
    size as section 8 tries them. ``cause_set`` is () for an equal row, the one smallest set for an
    explained row, and None for a row with none or with more than one."""
    command = rerun(())
    if reproduces(command):
        return {"command": command, "applicable": [], "reruns": {}, "candidates": [], "cause_set": ()}
    applicable = conditions()
    reruns: dict[tuple, list] = {}
    candidates: list[tuple] = []
    for size in range(1, len(applicable) + 1):
        for combo in itertools.combinations(applicable, size):
            reruns[combo] = rerun(combo)
            if reproduces(reruns[combo]):
                candidates.append(combo)
        if candidates:
            break
    return {"command": command, "applicable": applicable, "reruns": reruns, "candidates": candidates,
            "cause_set": candidates[0] if len(candidates) == 1 else None}


def variant_label(entry: dict) -> str:
    if entry["cause_set"] is None:
        return "AMBIGUOUS" if entry["candidates"] else "UNEXPLAINED"
    return "+".join(entry["cause_set"]) or EQUAL


def _attempt_is(row: dict, entry_min, risk_atr, ratchet_r, max_rung) -> bool:
    """Whether a ledger row is a traded attempt with the record's entry minute, risk in ATR (to
    FLOOR_TOLERANCE, the record's ten significant digits), ratchet R (to R_TOLERANCE) and rungs
    reached (hold-v1's count against the record's max_rung)."""
    return bool(row["traded"]) and all(trades._close(theirs, mine, tolerance) for theirs, mine, tolerance in (
        (entry_min, row["entry_min"], 0), (risk_atr, row["risk_atr"], FLOOR_TOLERANCE),
        (ratchet_r, row["ratchet_r"], trades.R_TOLERANCE), (max_rung, row[trades.RUNG_COLUMNS["max_rung"]], 0)))


def _tapes(maps: dict, bars_dir: Path) -> dict[str, ScratchTape]:
    return {symbol: ScratchTape(bars_dir, symbol, {day: record["atr"] for day, record in days.items()})
            for symbol, days in maps.items()}


def _of_sessions(frame: pd.DataFrame, maps: dict) -> pd.DataFrame:
    """The rows of a record fixture on the sessions of *maps*."""
    keep = [symbol in maps and day in maps[symbol] for symbol, day in zip(frame["symbol"], frame["day"])]
    return frame[keep].reset_index(drop=True)


# E3 prices.

def e3_full_ladder_rungs(record: dict, side: str, trigger: float, levels: rules.LevelSet) -> int:
    """The rung count of full-v1 on *trigger* over the session's level set; 0 when no level lies
    beyond the trigger (the record's script wrote that as a ladder of no rungs)."""
    ladder = rules.LADDER_RULES[rules.LADDER_FULL](side, trigger=float(trigger),
                                                   targets=trades._targets(record["sides"][side]), guides=None,
                                                   levels=levels)
    if ladder.status not in ("ok", "no_targets"):
        raise ValueError(f"{record['symbol']} {record['day']} {side}: full-v1 is {ladder.status}")
    return len(ladder.targets)


def reconcile_e3(e3: pd.DataFrame, maps: dict) -> tuple[list[dict], Counter]:
    """One entry per side and rule the record lists (its part, key, label and, when it differs,
    what the record holds and what the rules give), and the count, by rule and reason, of the
    sides of *maps* the record does not list: a rule that gives the side no trigger or no stop
    (the record's script wrote a side only with both), or ``listed_by_neither`` for nothing; a
    side the rule gives both that the record lacks is counted as ``NOT_IN_THE_RECORD``."""
    listed = set()
    entries = []
    sessions: dict[tuple, tuple] = {}
    for theirs in e3.itertuples(index=False):
        record = maps[theirs.symbol][theirs.day]
        at = (theirs.symbol, theirs.day, theirs.rule)
        if at not in sessions:
            sessions[at] = trades.side_triggers(record, theirs.rule, E3_LEVELS, rules.LADDER_FULL)
        triggers, levels = sessions[at]
        own = triggers[theirs.side]
        listed.add((theirs.symbol, theirs.day, theirs.side, theirs.rule))
        mine = {"status": own.status, "trigger": own.trigger, "stop": own.stop, "n_rungs": None}
        same = own.status == "ok" and own.trigger is not None and own.stop is not None
        if same:
            mine["n_rungs"] = e3_full_ladder_rungs(record, theirs.side, own.trigger, levels)
            same = (trades._close(theirs.trigger, own.trigger, trades.PRICE_TOLERANCE)
                    and trades._close(theirs.stop, own.stop, trades.PRICE_TOLERANCE)
                    and mine["n_rungs"] == theirs.n_rungs)
        entries.append({"part": f"E3 {theirs.rule}", "key": (theirs.symbol, theirs.day, theirs.side),
                        "cause_set": () if same else None, "candidates": [], "applicable": [],
                        "record": f"trigger {theirs.trigger:g} stop {theirs.stop:g} rungs {theirs.n_rungs}",
                        "command": [" ".join(f"{name} {value}" for name, value in mine.items())]})
    unlisted: Counter = Counter()
    for symbol in sorted(maps):
        for day, record in sorted(maps[symbol].items()):
            for rule in sorted(rules.TRIGGER_RULES):
                missing = [side for side in trades.SIDES if (symbol, day, side, rule) not in listed]
                if not missing:
                    continue
                triggers, _levels = trades.side_triggers(record, rule, E3_LEVELS, rules.LADDER_FULL)
                for side in missing:
                    own = triggers[side]
                    if own.status != "ok":
                        why = own.status                      # no_trigger | no_stop | guides_unavailable
                    elif own.stop is None:
                        why = "no_stop"                       # brief-trigger-v1: a map trigger with no map stop
                    else:
                        why = "NOT_IN_THE_RECORD"
                    unlisted[(rule, why)] += 1
    return entries, unlisted


# E13 ladders.

def reconcile_e13(e13: pd.DataFrame, maps: dict, tapes: dict) -> list[dict]:
    entries = []
    for theirs in e13.itertuples(index=False):
        tape, record = tapes[theirs.symbol], maps[theirs.symbol][theirs.day]

        def rerun(causes, theirs=theirs, tape=tape, record=record):
            return rerun_variant(causes, tape, record, theirs.side, ladder=theirs.rule, levels=E13_LEVELS[theirs.rule])

        def reproduces(rows, theirs=theirs):
            return len(rows) == 1 and _attempt_is(rows[0], theirs.entry_min, theirs.risk_atr, theirs.ratchet_r,
                                                  theirs.max_rung)

        def conditions(theirs=theirs, tape=tape, record=record):
            return variant_conditions(tape, record, theirs.side, theirs.rule, [theirs.risk_atr])

        entry = explain_variant(rerun, reproduces, conditions)
        entry.update(part=f"E13 {theirs.rule}", key=(theirs.symbol, theirs.day, theirs.side),
                     record_r=float(theirs.ratchet_r),
                     record=_describe_attempt(theirs.entry_min, theirs.risk_atr, theirs.ratchet_r, theirs.max_rung))
        entries.append(entry)
    return entries


# E8 second attempts.

def reconcile_e8(e8: pd.DataFrame, expected: pd.DataFrame, maps: dict, tapes: dict) -> list[dict]:
    """One entry per side of *expected* (the record's trades): a side with a second attempt in the
    record against the command's two rows, and a side without one against the command writing no
    attempt 2 row."""
    seconds = {(row.symbol, row.day, row.side): row for row in e8.itertuples(index=False)}
    entries = []
    for first in expected.itertuples(index=False):
        key = (first.symbol, first.day, first.side)
        theirs = seconds.get(key)
        tape, record = tapes[first.symbol], maps[first.symbol][first.day]
        # Each attempt's risk in ATR as the record wrote it: the first's from the columns of
        # section 8 (fill and stop a risk apart), the second's from its own row.
        risks = [rules.direction_sign(first.side) * (first.fill - first.stop) / first.atr]
        if theirs is not None:
            risks.append(theirs.risk_atr)

        def rerun(causes, first=first, tape=tape, record=record):
            return rerun_variant(causes, tape, record, first.side, ladder=rules.LADDER_BRIEF, reentry=E8_GATE)

        def reproduces(rows, theirs=theirs):
            if theirs is None:
                return len(rows) == 1
            if len(rows) != 2:
                return False
            began, again = rows
            return (bool(began["traded"]) and trades._close(theirs.first_entry_min, began["entry_min"], 0)
                    and trades._close(theirs.first_ratchet_r, began["ratchet_r"], trades.R_TOLERANCE)
                    and trades._close(theirs.first_max_rung, began[trades.RUNG_COLUMNS["max_rung"]], 0)
                    and trades._close(theirs.first_exit_bar, began["ratchet_exit_bar"], 0)
                    and again["attempt"] == 2
                    and _attempt_is(again, theirs.entry_min, theirs.risk_atr, theirs.ratchet_r, theirs.max_rung))

        def conditions(first=first, tape=tape, record=record, risks=risks):
            return variant_conditions(tape, record, first.side, rules.LADDER_BRIEF, risks)

        entry = explain_variant(rerun, reproduces, conditions)
        if theirs is None:
            entry.update(part=E8_NO_SECOND, key=key, record="no second attempt")
        else:
            entry.update(part=E8_SECOND, key=key, record=(
                _describe_attempt(theirs.entry_min, theirs.risk_atr, theirs.ratchet_r, theirs.max_rung)
                + f", after a first attempt: entry_min {theirs.first_entry_min:g} ratchet "
                  f"{theirs.first_ratchet_r:+.3f} rung {theirs.first_max_rung:g} exit bar {theirs.first_exit_bar:g}"))
        entries.append(entry)
    return entries


# The report.

def _describe_attempt(entry_min, risk_atr, ratchet_r, max_rung) -> str:
    return f"entry_min {entry_min:g} risk {risk_atr:.6f} ATR ratchet {ratchet_r:+.3f} rung {max_rung:g}"


def _describe_rows(rows: list) -> str:
    """The command's rows for a side, as the record's columns."""
    said = []
    for row in rows:
        if isinstance(row, str):
            said.append(row)
        elif not row["traded"]:
            said.append(f"attempt {row['attempt']} not traded ({row['entry_status']}/{row['skip_reason']})")
        else:
            said.append(f"attempt {row['attempt']} "
                        + _describe_attempt(row["entry_min"], row["risk_atr"], row["ratchet_r"],
                                            row[trades.RUNG_COLUMNS["max_rung"]])
                        + f" exit bar {row['ratchet_exit_bar']:g} ladder {row['ladder_rungs']:g} rungs")
    return "; ".join(said)


def variant_counts(entries: list[dict]) -> dict[str, dict[str, int]]:
    """The count of sides per part and label: ``equal``, each cause set, UNEXPLAINED, AMBIGUOUS."""
    counts: dict[str, Counter] = {}
    for entry in entries:
        counts.setdefault(entry["part"], Counter())[variant_label(entry)] += 1
    return {part: dict(sorted(by_label.items())) for part, by_label in counts.items()}


def variant_lines(entries: list[dict], explained: bool = True) -> list[str]:
    """One block per side that differs from the record (with *explained* false, only the sides no
    single smallest cause set explains)."""
    lines = []
    for entry in entries:
        label = variant_label(entry)
        if label == EQUAL or (not explained and entry["cause_set"] is not None):
            continue
        symbol, day, side = entry["key"]
        line = (f"{label} | {entry['part']} | {symbol} {day} {side}"
                f" | conditions {','.join(entry['applicable']) or 'none'}"
                f"\n    record  {entry['record']}"
                f"\n    command {_describe_rows(entry['command'])}")
        for combo, rows in entry.get("reruns", {}).items():
            if len(combo) == 1 or combo in entry["candidates"]:
                line += f"\n    rerun {'+'.join(combo):45s} {_describe_rows(rows)}"
        if len(entry["candidates"]) > 1:
            line += "\n    reproduced equally by: " + " or ".join("+".join(c) for c in entry["candidates"])
        lines.append(line)
    return lines


def variant_report(entries: list[dict], e3_unlisted: Counter) -> str:
    head = []
    for part, by_label in variant_counts(entries).items():
        total = sum(by_label.values())
        differ = total - by_label.get(EQUAL, 0)
        head.append(f"{part}: {total} compared, {by_label.get(EQUAL, 0)} equal, {differ} differ"
                    + ("; per cause set: " + ", ".join(f"{label} {n}" for label, n in by_label.items()
                                                       if label != EQUAL) if differ else ""))
    head.append("E3 sides of the maps the record does not list, by rule and the rule's reason: "
                + ", ".join(f"{rule} {why} {n}" for (rule, why), n in sorted(e3_unlisted.items())))
    # For the reader, not asserted: what each ladder's mean is in the record and under the module's
    # rule as this section runs it (raw bars, no deviation), over the same sides.
    for rule in RECORD_E13_ROWS:
        rows = [entry for entry in entries if entry["part"] == f"E13 {rule}"]
        traded = [entry["command"][0]["ratchet_r"] for entry in rows
                  if len(entry["command"]) == 1 and entry["command"][0]["traded"]]
        if rows and traded:
            head.append(f"E13 {rule} mean ratchet R: the record's {len(rows)} rows "
                        f"{np.mean([entry['record_r'] for entry in rows]):+.4f}; the command's {len(traded)} traded "
                        f"rows of them, with no deviation, {np.mean(traded):+.4f}")
    return "\n".join(head + variant_lines(entries)) + "\n"


def reconcile_variants(maps_path: Path, bars_dir: Path, whole: bool) -> tuple[list[dict], Counter]:
    """The three parts over the sessions of *maps_path*: every entry (E3, E13, E8, in that order)
    and E3's count of unlisted sides. With *whole*, the fixtures must hold no row outside the
    maps; otherwise their rows on the maps' sessions are read."""
    maps = trades.read_maps(maps_path)
    e3, e13, e8 = (_record_fixture(path) for path in (RECORD_E3, RECORD_E13, RECORD_E8))
    expected = pd.read_csv(EXPECTED, comment="#", dtype={"day": str})
    cut = [_of_sessions(frame, maps) for frame in (e3, e13, e8, expected)]
    if whole:
        assert [len(frame) for frame in cut] == [len(e3), len(e13), len(e8), len(expected)] == [54724, 12384, 108, 4128]
    e3, e13, e8, expected = cut
    check_record_stops(expected, maps)
    tapes = _tapes(maps, bars_dir)
    e3_entries, e3_unlisted = reconcile_e3(e3, maps)
    return e3_entries + reconcile_e13(e13, maps, tapes) + reconcile_e8(e8, expected, maps, tapes), e3_unlisted


def _assert_variants_explained(entries: list[dict], e3_unlisted: Counter) -> None:
    unexplained = variant_lines(entries, explained=False)
    assert unexplained == [], (f"{len(unexplained)} sides no single smallest cause set explains:\n"
                               + "\n".join(unexplained))
    stray = {key: n for key, n in e3_unlisted.items() if key[1] == "NOT_IN_THE_RECORD"}
    assert stray == {}, f"sides a trigger rule gives a trigger and a stop that the record does not list: {stray}"


# The written sessions: each deviation of this section on bars written by hand (section 7a's).

VARIANT_DAY = "2026-11-17"
# A CALL trigger at 100.5 and a PUT trigger at 99.0 with a guide (100.0) and the premarket
# midpoint (99.9) between them, and a guide (101.5) beyond the CALL trigger.
BETWEEN_THE_TRIGGERS = {"guides": {"up": [100.0, 101.5], "down": [98.5]}, "pre_high": 100.4, "pre_low": 99.4,
                        "levels": []}


def _written_tape(root: Path, rows: list, record: dict) -> ScratchTape:
    _maps, bars = _write_inputs(root, {(record["symbol"], record["day"]): rows}, [record])
    return ScratchTape(bars, record["symbol"], {record["day"]: record["atr"]})


def test_ladder_from_put_trigger_is_the_records_ladder_on_a_call(tmp_path):
    """exp3.py's output loop filters and orders the guides and the midpoints against tg, the PUT
    side's trigger: on a CALL the guide and the midpoint between the two triggers are rungs under
    the CALL's own trigger. The condition is read from the map; the deviation is the module's rule
    on the PUT trigger."""
    record = _map("ABC", VARIANT_DAY, CALL_SIDE, PUT_SIDE, **BETWEEN_THE_TRIGGERS)
    guides, mids = PUT_TRIGGER_LADDERS
    # The module's rules on the side's own trigger, and exp3.py's lists on tg = 99.0:
    #   sorted(set(spaced + [p for p in guides if p - tg > 1e-9]), key=lambda p: p - tg)
    #   sorted(set(spaced + [p for p in sess50 if p - tg > 1e-9]), key=lambda p: p - tg)
    assert _call_ladder(record, guides, 100.5).targets == (101.5, 102.0, 103.0)
    assert _call_ladder(record, mids, 100.5).targets == (102.0, 103.0)
    for ladder, from_put in ((guides, (100.0, 101.5, 102.0, 103.0)), (mids, (99.9, 102.0, 103.0))):
        with _ladder_rule_from_put_trigger(record, ladder):
            assert _call_ladder(record, ladder, 100.5, rule=rules.LADDER_RULES[ladder]).targets == from_put
        assert _call_ladder(record, ladder, 100.5, rule=rules.LADDER_RULES[ladder]).targets != from_put  # put back
        assert ladder_from_put_trigger_differs(record, "CALL", ladder)
        assert not ladder_from_put_trigger_differs(record, "PUT", ladder)
    for ladder in (rules.LADDER_BRIEF, rules.LADDER_NEAREST_FIRST, rules.LADDER_FULL):
        assert not ladder_from_put_trigger_differs(record, "CALL", ladder)
    # Nothing between the triggers: the two ladders are one and the condition does not hold.
    beyond = _map("ABC", VARIANT_DAY, CALL_SIDE, PUT_SIDE, guides={"up": [101.5], "down": [98.5]},
                  pre_high=101.5, pre_low=100.5, levels=[])
    assert _call_ladder(beyond, mids, 100.5).targets == (101.0, 102.0, 103.0)
    assert not any(ladder_from_put_trigger_differs(beyond, "CALL", ladder) for ladder in PUT_TRIGGER_LADDERS)
    with pytest.raises(ValueError, match="without both triggers"):
        ladder_from_put_trigger_differs(_map("ABC", VARIANT_DAY, CALL_SIDE, dict(PUT_SIDE, trigger=None)), "CALL", mids)

    # Over a session: the CALL fills at 100.7 (minute 10) and one print at 10:20 reaches T1 102.0.
    # The command counts that rung; from the PUT trigger the fill bar is already past the rung at
    # 99.9, so the hold counts two and the ratchet, at the fill from its first bar, is out at 09:41.
    tape = _written_tape(tmp_path, _wick_to_t1_session(), record)
    (command,) = rerun_variant((), tape, record, "CALL", ladder=mids)
    (deviated,) = rerun_variant(LADDER_FROM_PUT_TRIGGER, tape, record, "CALL", ladder=mids)
    assert (command["ladder_rungs"], command["hold_max_rung"], command["ratchet_exit_bar"]) == (2, 1, 51)
    assert (deviated["ladder_rungs"], deviated["hold_max_rung"], deviated["ratchet_exit_bar"]) == (3, 2, 11)
    assert (command["entry_min"], command["fill"]) == (deviated["entry_min"], deviated["fill"]) == (10, 100.7)
    assert LADDER_FROM_PUT_TRIGGER in variant_conditions(tape, record, "CALL", mids, [command["risk_atr"]])
    assert LADDER_FROM_PUT_TRIGGER not in variant_conditions(tape, record, "CALL", rules.LADDER_BRIEF, [0.6])
    for side, ladder in (("PUT", mids), ("CALL", rules.LADDER_BRIEF)):   # not a deviation of these
        with pytest.raises(ValueError, match=LADDER_FROM_PUT_TRIGGER):
            rerun_variant(LADDER_FROM_PUT_TRIGGER, tape, record, side, ladder=ladder)
    with pytest.raises(ValueError, match="unknown causes"):
        rerun_variant("opened_through", tape, record, "CALL", ladder=mids)


def test_the_structural_floor_is_taken_from_each_attempts_own_fill(tmp_path):
    """exp3.py floors every attempt's stop from that attempt's fill (MINRISK 0.10 ATR). At ATR 2.0
    with the brief's stop at 100.55: the first attempt (fill 100.7, 0.075 ATR) is floored to 100.5,
    and the second (fill 100.8, 0.125 ATR) keeps the brief's stop."""
    first = _floored_structural_stop("CALL", 100.7, 100.55, 2.0)
    second = _floored_structural_stop("CALL", 100.8, 100.55, 2.0)
    assert (first.rule, first.status, first.stop) == (rules.STOP_STRUCTURAL, "ok", pytest.approx(100.5))
    assert first.risk_atr == pytest.approx(0.10) and second.stop == 100.55 and second.risk_atr == pytest.approx(0.125)

    record = _map("ABC", VARIANT_DAY, dict(CALL_SIDE, stop=100.55), PUT_SIDE)
    tape = _written_tape(tmp_path, _stopped_then_back(), record)
    run = {"ladder": rules.LADDER_BRIEF, "reentry": E8_GATE}
    command = rerun_variant((), tape, record, "CALL", **run)
    floored = rerun_variant("structural_floor", tape, record, "CALL", **run)
    assert [row["attempt"] for row in command] == [row["attempt"] for row in floored] == [1, 2]
    assert [row["risk_atr"] for row in command] == pytest.approx([0.075, 0.125])
    assert [row["risk_atr"] for row in floored] == pytest.approx([0.10, 0.125])
    assert [row["stop"] for row in floored] == pytest.approx([100.5, 100.55])
    assert rules.stop_structural("CALL", fill=100.7, brief_stop=100.55, atr=2.0).stop == 100.55   # put back
    # The condition is the record's own risk at the floor, on either attempt.
    assert "structural_floor" in variant_conditions(tape, record, "CALL", rules.LADDER_BRIEF, [0.10, 0.125])
    assert "structural_floor" in variant_conditions(tape, record, "CALL", rules.LADDER_BRIEF, [0.3, 0.10])
    assert "structural_floor" not in variant_conditions(tape, record, "CALL", rules.LADDER_BRIEF, [0.075, 0.125])


def test_a_flagged_bar_explains_a_variant_row(tmp_path):
    """flagged_bar on the parts of this section, which the six committed sessions do not show:
    a ladder row whose rungs were reached by a print the scratch clip removed, and a side whose
    first attempt was stopped by one, so that the record has no second attempt."""
    # E13: one print at 10:20 reaches the guide 101.5 and T1 102.0; clipped, it reaches neither.
    wick = _map("ABC", VARIANT_DAY, CALL_SIDE, PUT_SIDE, guides={"up": [101.5], "down": [98.5]})
    tape = _written_tape(tmp_path / "wick", _wick_to_t1_session(), wick)
    e13 = pd.DataFrame([{"symbol": "ABC", "day": VARIANT_DAY, "side": "CALL", "rule": rules.LADDER_BRIEF_PLUS_GUIDES,
                         "entry_min": 10, "risk_atr": 0.6, "ratchet_r": 0.0, "max_rung": 0}])
    (entry,) = reconcile_e13(e13, {"ABC": {VARIANT_DAY: wick}}, {"ABC": tape})
    assert variant_label(entry) == "flagged_bar" and entry["applicable"] == ["flagged_bar"]
    assert [row["hold_max_rung"] for row in entry["command"]] == [2]
    assert [row["hold_max_rung"] for row in entry["reruns"][("flagged_bar",)]] == [0]
    # The same row with the rungs the command counts is the record's without a cause.
    (entry,) = reconcile_e13(e13.assign(max_rung=2), {"ABC": {VARIANT_DAY: wick}}, {"ABC": tape})
    assert variant_label(entry) == EQUAL
    # A row no deviation reproduces is unexplained, and the assertion fails on it.
    (entry,) = reconcile_e13(e13.assign(max_rung=1), {"ABC": {VARIANT_DAY: wick}}, {"ABC": tape})
    assert variant_label(entry) == "UNEXPLAINED" and entry["cause_set"] is None
    with pytest.raises(AssertionError, match="1 sides no single smallest cause set explains"):
        _assert_variants_explained([entry], Counter())

    # E8: the print at 09:50 stops the first attempt and the tape comes back; clipped, it does not.
    back = _map("ABC", VARIANT_DAY, CALL_SIDE, PUT_SIDE)
    tape = _written_tape(tmp_path / "back", _stopped_then_back(), back)
    first = pd.DataFrame([{"symbol": "ABC", "day": VARIANT_DAY, "side": "CALL", "fill": 100.7, "stop": 99.5,
                           "atr": 2.0}])
    none = _record_fixture(RECORD_E8).iloc[:0]
    (entry,) = reconcile_e8(none, first, {"ABC": {VARIANT_DAY: back}}, {"ABC": tape})
    assert (entry["part"], variant_label(entry)) == (E8_NO_SECOND, "flagged_bar")
    assert [row["attempt"] for row in entry["command"]] == [1, 2]
    assert [row["attempt"] for row in entry["reruns"][("flagged_bar",)]] == [1]
    # The record's second attempt, as the command writes it: the first out at the stop at 09:50
    # (-1 R, no rung), the second from 09:55 at 100.8, 1.3 from the stop, to T1 and the close
    # ((102.1 - 100.8) / 1.3 = +1.0 R, one rung).
    second = pd.DataFrame([{"symbol": "ABC", "day": VARIANT_DAY, "side": "CALL", "entry_min": 25, "risk_atr": 0.65,
                            "ratchet_r": 1.0, "max_rung": 1, "first_entry_min": 10,
                            "first_ratchet_r": -1.0, "first_max_rung": 0, "first_exit_bar": 20}])
    (entry,) = reconcile_e8(second, first, {"ABC": {VARIANT_DAY: back}}, {"ABC": tape})
    assert (entry["part"], variant_label(entry)) == (E8_SECOND, EQUAL)
    for column, other in (("entry_min", 30), ("risk_atr", 0.66), ("max_rung", 2), ("first_exit_bar", 21),
                          ("first_max_rung", 1), ("first_ratchet_r", -0.5), ("first_entry_min", 15)):
        (entry,) = reconcile_e8(second.assign(**{column: other}), first, {"ABC": {VARIANT_DAY: back}}, {"ABC": tape})
        assert variant_label(entry) == "UNEXPLAINED", column


def test_explain_variant_takes_the_one_smallest_cause_set():
    """A row is explained by the single smallest set of applicable causes whose rerun is the
    record's: a larger set is not tried once a smaller one reproduces, two of one size are
    ambiguous, none is unexplained, and a cause whose condition does not hold is never tried."""
    def explain(reproducing: set, applicable=("a", "b", "c")):
        tried = []

        def rerun(causes):
            tried.append(tuple(causes))
            return tuple(causes)

        entry = explain_variant(rerun, lambda rows: rows in reproducing, lambda: list(applicable))
        return variant_label(entry), tried

    assert explain({()}) == (EQUAL, [()])
    assert explain({("b",), ("a", "b")}) == ("b", [(), ("a",), ("b",), ("c",)])
    assert explain({("a", "c")})[0] == "a+c"
    assert explain({("a",), ("c",)})[0] == "AMBIGUOUS"
    assert explain({("a", "b"), ("b", "c")})[0] == "AMBIGUOUS"
    label, tried = explain(set())
    assert label == "UNEXPLAINED" and len(tried) == 8      # the command's row and every set of the three
    assert explain({("c",)}, applicable=("a", "b")) == ("UNEXPLAINED", [(), ("a",), ("b",), ("a", "b")])


def test_an_e3_side_that_differs_or_is_missing_from_the_record_fails():
    """E3 has no named cause: a listed side with another trigger, stop or rung count is
    unexplained, and a side a rule gives a trigger and a stop that the record lacks is counted as
    not in the record. Either fails the assertion."""
    maps = trades.read_maps(RECONCILE / "maps")
    e3 = _of_sessions(_record_fixture(RECORD_E3), maps)
    entries, unlisted = reconcile_e3(e3, maps)
    _assert_variants_explained(entries, unlisted)
    for column, moved in (("trigger", e3["trigger"].iloc[0] + 0.01), ("stop", e3["stop"].iloc[0] - 0.01),
                          ("n_rungs", e3["n_rungs"].iloc[0] + 1)):
        changed = e3.copy()
        changed.loc[0, column] = moved
        entries, unlisted = reconcile_e3(changed, maps)
        assert [variant_label(entry) for entry in entries].count("UNEXPLAINED") == 1, column
        with pytest.raises(AssertionError, match="1 sides no single smallest cause set explains"):
            _assert_variants_explained(entries, unlisted)
    dropped = e3.iloc[0]
    entries, unlisted = reconcile_e3(e3.iloc[1:].reset_index(drop=True), maps)
    assert unlisted[(dropped["rule"], "NOT_IN_THE_RECORD")] == 1
    with pytest.raises(AssertionError, match="the record does not list"):
        _assert_variants_explained(entries, unlisted)


# The six committed sessions and the smallest cause set of each of their rows that differs from
# the record. E3's 46 listed sides and E8's five sides (one with a second attempt in the record,
# QQQ 2019-02-04 CALL) are the record's. Of E13's five sides, the three ladders differ where
# section 8's causes hold, and brief-plus-mids-v1 on every CALL, where a midpoint lies between the
# triggers. flagged_bar has no case on these sessions: its cases are the written sessions above.
FIXTURE_VARIANT_CAUSE_SETS = {
    ("E13 nearest-first-v1", "QQQ", "2019-02-04", "CALL"): ("structural_floor",),
    ("E13 nearest-first-v1", "SPY", "2020-03-09", "PUT"): ("bar_index_entry_minute",),
    ("E13 nearest-first-v1", "SPY", "2024-12-24", "CALL"): ("half_day_after_close",),
    ("E13 brief-plus-guides-v1", "QQQ", "2019-02-04", "CALL"): ("structural_floor",),
    ("E13 brief-plus-guides-v1", "SPY", "2020-03-09", "PUT"): ("bar_index_entry_minute",),
    ("E13 brief-plus-guides-v1", "SPY", "2024-12-24", "CALL"): ("half_day_after_close",),
    ("E13 brief-plus-mids-v1", "IWM", "2017-06-01", "CALL"): (LADDER_FROM_PUT_TRIGGER,),
    ("E13 brief-plus-mids-v1", "IWM", "2019-06-04", "CALL"): (LADDER_FROM_PUT_TRIGGER,),
    ("E13 brief-plus-mids-v1", "QQQ", "2019-02-04", "CALL"): ("structural_floor", LADDER_FROM_PUT_TRIGGER),
    ("E13 brief-plus-mids-v1", "SPY", "2020-03-09", "PUT"): ("bar_index_entry_minute",),
    ("E13 brief-plus-mids-v1", "SPY", "2024-12-24", "CALL"): ("half_day_after_close", LADDER_FROM_PUT_TRIGGER),
}
FIXTURE_VARIANT_ROWS = {"E3 nearest-any-v1": 12, "E3 nearest-any-floored-v1": 12, "E3 nearest-structural-v1": 10,
                        "E3 brief-trigger-v1": 12, "E13 nearest-first-v1": 5, "E13 brief-plus-guides-v1": 5,
                        "E13 brief-plus-mids-v1": 5, E8_SECOND: 1, E8_NO_SECOND: 4}
# The two sides of the six sessions the record's E3 does not list: nearest-structural-v1 gives one
# no trigger and the other, in turn, no stop (its stop is the opposite side's trigger).
FIXTURE_E3_UNLISTED = {("nearest-structural-v1", "no_trigger"): 1, ("nearest-structural-v1", "no_stop"): 1}


def test_variants_reconcile_on_the_committed_sessions():
    """The three parts over the committed fixture, always: every side of each part that the six
    sessions hold is the record's or is explained by exactly its smallest cause set."""
    entries, e3_unlisted = reconcile_variants(RECONCILE / "maps", RECONCILE / "bars", whole=False)
    print("\n" + variant_report(entries, e3_unlisted))
    _assert_variants_explained(entries, e3_unlisted)
    assert {part: sum(by_label.values()) for part, by_label in variant_counts(entries).items()} == FIXTURE_VARIANT_ROWS
    assert set(FIXTURE_VARIANT_ROWS) == {*(f"E3 {rule}" for rule in RECORD_E3_ROWS),
                                         *(f"E13 {rule}" for rule in RECORD_E13_ROWS), E8_SECOND, E8_NO_SECOND}
    assert {(entry["part"], *entry["key"]): entry["cause_set"] for entry in entries
            if entry["cause_set"] != ()} == FIXTURE_VARIANT_CAUSE_SETS
    assert {cause for causes in FIXTURE_VARIANT_CAUSE_SETS.values() for cause in causes} \
        == set(VARIANT_CAUSES) - {"flagged_bar"}
    assert dict(e3_unlisted) == FIXTURE_E3_UNLISTED


# The count of sides per part and cause set over the pinned 2017-2026 maps and bars (the files
# section 8's comment names by hash), written from the run of 2026-12-12. A count that moves fails
# the gated test as an unexplained row does.
VARIANT_CAUSE_COUNTS = {
    "E3 nearest-any-v1": {EQUAL: 14014},
    "E3 nearest-any-floored-v1": {EQUAL: 13992},
    "E3 nearest-structural-v1": {EQUAL: 13286},
    "E3 brief-trigger-v1": {EQUAL: 13432},
    "E13 nearest-first-v1": {
        EQUAL: 4098, "flagged_bar": 18, "half_day_after_close": 4, "half_day_after_close+flagged_bar": 1,
        "structural_floor": 6, "bar_index_entry_minute": 1},
    "E13 brief-plus-guides-v1": {
        EQUAL: 4006, "ladder_from_put_trigger": 68, "flagged_bar": 34, "half_day_after_close": 11,
        "half_day_after_close+flagged_bar": 2, "structural_floor": 6, "bar_index_entry_minute": 1},
    "E13 brief-plus-mids-v1": {
        EQUAL: 2134, "ladder_from_put_trigger": 1956, "flagged_bar": 15, "flagged_bar+ladder_from_put_trigger": 8,
        "half_day_after_close": 3, "half_day_after_close+ladder_from_put_trigger": 3,
        "half_day_after_close+flagged_bar": 1, "half_day_after_close+flagged_bar+ladder_from_put_trigger": 1,
        "structural_floor": 3, "structural_floor+ladder_from_put_trigger": 3, "bar_index_entry_minute": 1},
    E8_SECOND: {EQUAL: 105, "flagged_bar": 3},
    E8_NO_SECOND: {EQUAL: 4019, "flagged_bar": 1},
}
# The sides of the 7,008 sessions the record's E3 does not list, by rule and the rule's reason. A
# nearest-level rule that gives one side no trigger gives the other no stop (its stop is the
# opposite trigger); under brief-trigger-v1 seven sides have a map trigger and no map stop.
E3_UNLISTED = {
    ("nearest-any-v1", "no_trigger"): 1, ("nearest-any-v1", "no_stop"): 1,
    ("nearest-any-floored-v1", "no_trigger"): 12, ("nearest-any-floored-v1", "no_stop"): 12,
    ("nearest-structural-v1", "no_trigger"): 365, ("nearest-structural-v1", "no_stop"): 365,
    ("brief-trigger-v1", "no_trigger"): 577, ("brief-trigger-v1", "no_stop"): 7,
}
PINNED_SESSIONS = 7008


@pytest.mark.skipif(not (os.environ.get("LEVEL_STUDY_MAPS") and os.environ.get("LEVEL_STUDY_BARS")),
                    reason="the pinned 2017-2026 maps and bars are not committed: set LEVEL_STUDY_MAPS and "
                           "LEVEL_STUDY_BARS to run the reconciliation of the new rules with the record")
def test_variants_reconcile_with_record(tmp_path):
    out = Path(os.environ.get("LEVEL_STUDY_OUT", tmp_path))
    maps, bars_dir = Path(os.environ["LEVEL_STUDY_MAPS"]), Path(os.environ["LEVEL_STUDY_BARS"])
    entries, e3_unlisted = reconcile_variants(maps, bars_dir, whole=True)
    text = variant_report(entries, e3_unlisted)
    out.mkdir(parents=True, exist_ok=True)
    (out / "variants-reconciliation.txt").write_text(text)
    print("\n" + "\n".join(line for line in text.splitlines() if line.startswith(("E3 ", "E13 ", "E8 ")))
          + "\n" + "\n".join(variant_lines(entries, explained=False)))
    _assert_variants_explained(entries, e3_unlisted)
    assert variant_counts(entries) == VARIANT_CAUSE_COUNTS
    assert {part: sum(by_label.values()) for part, by_label in VARIANT_CAUSE_COUNTS.items()} == {
        **{f"E3 {rule}": rows for rule, rows in RECORD_E3_ROWS.items()},
        **{f"E13 {rule}": rows for rule, rows in RECORD_E13_ROWS.items()}, E8_SECOND: 108, E8_NO_SECOND: 4128 - 108}
    assert dict(e3_unlisted) == E3_UNLISTED
    for rule, listed in RECORD_E3_ROWS.items():   # every side of every session is listed or has the rule's reason
        assert listed + sum(n for (name, _why), n in E3_UNLISTED.items() if name == rule) == 2 * PINNED_SESSIONS
