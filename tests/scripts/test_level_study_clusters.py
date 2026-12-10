"""Tests for the level study's clusters command (FEAT-STRAT-001):
scripts/analysis/level_study/clusters.py.

Every session here is written by hand in this file: a map record with a
handful of levels and a few one-minute bars, with the expected entries worked
out by hand beside them. Nothing is read from the committed fixtures.

The map (ATR 10, so levels closer than 1.00 merge), lowest first:

     71.0  PML
     85.0  PDL-0.5ATR (guide)
     90.0  PDL                      (parent_bar_low 90.0 is left out)
     95.0  PWL
    100.0  PD 50% + PDC 100.4 + PM 50% 100.5      <- the PM50 cluster
    102.0  PMK_L
    103.0  premarket 50%            (1.00 from 102.0: not closer than 0.10 ATR)
    104.0  PMK_H + CWH 104.3        <- an other cluster
    108.0  PW 50%
    110.0  PDH                      (parent_bar_high 110.0 is left out)
    115.0  PDH+0.5ATR (guide)
    121.0  PWH
    130.0  PMH
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from lib.eastern_time import ET
from scripts.analysis.level_study import clusters

SYMBOL = "TST"
ATR = 10.0

LEVELS = [
    ("PDH", 110.0), ("PDL", 90.0), ("PDC", 100.4), ("PWH", 121.0), ("PWL", 95.0),
    ("PMH", 130.0), ("PML", 71.0), ("parent_bar_high", 110.0), ("parent_bar_low", 90.0),
    ("PMK_H", 104.0), ("PMK_L", 102.0),
]
PM50 = "PD 50%/PDC/PM 50%"
OTHER = "CWH/PMK_H"
GAPS = "GAP_H_2024-02-20/GAP_L_2024-02-20"


def _record(day: str, *, status: str = "ok", more_levels=()) -> dict:
    """One line of the maps command's ledger, with only the keys the clusters command reads."""
    return {
        "symbol": SYMBOL, "day": day, "status": status, "atr": ATR,
        "pre_high": 104.0, "pre_low": 102.0,
        "levels": [{"name": n, "price": p} for n, p in [*LEVELS, *more_levels]],
        "extra": [{"name": "CWH", "price": 104.3}],
        "guides": {"status": "ok",
                   "up": [{"name": "PDH+0.5ATR", "price": 115.0}],
                   "down": [{"name": "PDL-0.5ATR", "price": 85.0}]},
        "sides": {"CALL": {"trigger": None, "stop": None, "targets": []},
                  "PUT": {"trigger": None, "stop": None, "targets": []}},
    }


# One-minute bars from 09:30 ET: (open, high, low, close).
DAY1 = "2024-03-05"
BARS1 = [
    (102.5, 102.6, 101.9, 102.2),   # 09:30 first touch: 102.0
    (102.2, 102.3, 101.1, 101.2),   # 09:31 102.0 again: no new touch
    (101.2, 101.3, 99.9, 100.2),    # 09:32 100.0 from 102.0: PM50 cluster, down
    (100.2, 100.4, 98.0, 98.5),     # 09:33
    (98.5, 98.6, 94.8, 95.2),       # 09:34 95.0: the first entry's target
    (95.2, 96.0, 95.1, 95.9),       # 09:35
    (95.9, 100.1, 95.8, 100.05),    # 09:36 100.0 from 95.0: PM50 cluster, up
    (100.05, 102.1, 100.0, 101.9),  # 09:37 102.0: the second entry's target
    (101.9, 104.1, 101.8, 104.05),  # 09:38 103.0 then 104.0: other cluster, up from 103.0
    (104.05, 104.2, 102.9, 103.2),  # 09:39 103.0: the third entry's stop
    (103.2, 104.05, 103.1, 104.0),  # 09:40 104.0 from 103.0 again
    (104.5, 105.0, 104.4, 104.9),   # 09:41
    (104.9, 105.5, 104.6, 105.0),   # 09:42 last bar: the fourth entry is marked at 105.0
]
DAY2 = "2024-03-06"
BARS2 = [
    (102.5, 102.6, 101.9, 102.1),   # 09:30 first touch: 102.0
    (102.1, 102.2, 99.8, 99.9),     # 09:31 100.0 from 102.0: PM50 cluster, down, target 95.0
    (94.5, 94.9, 94.0, 94.2),       # 09:32 opens beyond the target: next-open drops the entry
    (94.2, 95.1, 94.1, 95.05),      # 09:33 95.0
    (95.05, 100.2, 95.0, 100.1),    # 09:34 100.0 from 95.0 on the last bar: no next bar to fill at
]
DAY3 = "2024-03-07"   # the map also holds a gap pair at 106.0 and 106.2
BARS3 = [
    (100.3, 100.4, 99.9, 100.2),    # 09:30 first touch: 100.0 (no entry: nothing came before)
    (105.5, 106.1, 105.4, 106.0),   # 09:31 gap up, 106.0 from 100.0: other cluster, up, stop 100.0
    (106.0, 106.1, 103.9, 104.0),   # 09:32 104.0 (a two-level cluster) while the entry is open
    (104.0, 104.1, 102.95, 103.0),  # 09:33 103.0
    (103.0, 104.05, 102.98, 104.0),  # 09:34 104.0 again, still open
    (104.0, 108.2, 103.99, 108.1),  # 09:35 106.0 then 108.0: the target; 106.0 is touched on the exit bar
]
DAY4 = "2024-03-08"   # one print far above its minute
BARS4 = [
    (101.0, 101.2, 100.9, 101.1),
    (101.1, 101.3, 101.0, 101.2),
    (101.2, 101.4, 101.1, 101.3),
    (101.3, 101.5, 101.2, 101.4),
    (101.4, 104.5, 101.3, 101.5),   # 09:34 a 104.5 high between 101.x bars
    (101.5, 101.6, 101.3, 101.4),
    (101.4, 101.6, 101.3, 101.5),
    (101.5, 101.7, 101.4, 101.6),
    (101.6, 101.8, 101.5, 101.7),
    (101.7, 101.9, 101.6, 101.8),
]
DAY5 = "2024-03-11"   # a map whose status is not ok
DAY6 = "2024-03-12"   # an ok map with no stored bar


def _bars_frame(day: str, rows) -> pd.DataFrame:
    start = pd.Timestamp(f"{day} 09:30", tz=ET)
    ts = [(start + pd.Timedelta(minutes=i)).tz_convert("UTC") for i in range(len(rows))]
    frame = pd.DataFrame(rows, columns=["open", "high", "low", "close"])
    frame.insert(0, "ts", pd.DatetimeIndex(ts).as_unit("us"))
    return frame


@pytest.fixture(scope="module")
def inputs(tmp_path_factory):
    root = tmp_path_factory.mktemp("clusters_inputs")
    maps_dir, bars_dir = root / "maps", root / "bars"
    maps_dir.mkdir()
    bars_dir.mkdir()
    gap_pair = (("GAP_H_2024-02-20", 106.0), ("GAP_L_2024-02-20", 106.2))
    records = [
        _record(DAY1), _record(DAY2), _record(DAY3, more_levels=gap_pair), _record(DAY4),
        {"symbol": SYMBOL, "day": DAY5, "status": "stale_daily", "atr": None, "levels": [],
         "guides": None, "sides": None},
        _record(DAY6),
    ]
    (maps_dir / f"maps-{SYMBOL}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records))
    bars = pd.concat([_bars_frame(DAY1, BARS1), _bars_frame(DAY2, BARS2), _bars_frame(DAY3, BARS3),
                      _bars_frame(DAY4, BARS4)], ignore_index=True)
    bars.to_parquet(bars_dir / f"{SYMBOL}-2024-03.parquet", index=False)
    return maps_dir, bars_dir


def _run(inputs, out: Path, *, fill: str, touch: str = "raw") -> Path:
    maps_dir, bars_dir = inputs
    argv = ["--maps", str(maps_dir), "--bars-dir", str(bars_dir), "--touch", touch, "--fill", fill,
            "--out", str(out)]
    assert clusters.main(argv) == 0
    return out


def _entries(out: Path) -> pd.DataFrame:
    return pd.read_csv(out / "entries.csv", dtype={"day": str, "touch_time": str})


COLUMNS = ["day", "kind", "levels", "touch_time", "direction", "entry", "stop", "target", "outcome", "r",
           "no_memory_p"]

# Worked by hand from the bars above. R is -1 at the stop, (target - entry) / (entry - stop) at the
# target and (close - entry) / (entry - stop) at the close, signed by direction; the no-memory
# probability is back / (back + ahead).
EXPECTED_TOUCH = [
    (DAY1, "PM50 cluster", PM50, "09:32", "down", 100.0, 102.0, 95.0, "target", 2.5, 2 / 7),
    (DAY1, "PM50 cluster", PM50, "09:36", "up", 100.0, 95.0, 102.0, "target", 0.4, 5 / 7),
    (DAY1, "other cluster", OTHER, "09:38", "up", 104.0, 103.0, 108.0, "stop", -1.0, 0.2),
    (DAY1, "other cluster", OTHER, "09:40", "up", 104.0, 103.0, 108.0, "close", 1.0, 0.2),
    (DAY2, "PM50 cluster", PM50, "09:31", "down", 100.0, 102.0, 95.0, "target", 2.5, 2 / 7),
    (DAY2, "PM50 cluster", PM50, "09:34", "up", 100.0, 95.0, 102.0, "close", 0.02, 5 / 7),
    (DAY3, "other cluster", GAPS, "09:31", "up", 106.0, 100.0, 108.0, "target", 2 / 6, 0.75),
    (DAY4, "other cluster", OTHER, "09:34", "up", 104.0, 103.0, 108.0, "stop", -1.0, 0.2),
]
EXPECTED_NEXT_OPEN = [
    # 09:33 opens at 100.20: back 1.80, ahead 5.20
    (DAY1, "PM50 cluster", PM50, "09:32", "down", 100.2, 102.0, 95.0, "target", 5.2 / 1.8, 1.8 / 7),
    # 09:37 opens at 100.05: back 5.05, ahead 1.95
    (DAY1, "PM50 cluster", PM50, "09:36", "up", 100.05, 95.0, 102.0, "target", 1.95 / 5.05, 5.05 / 7),
    # 09:39 opens at 104.05: back 1.05, ahead 3.95, and that bar trades 103.0
    (DAY1, "other cluster", OTHER, "09:38", "up", 104.05, 103.0, 108.0, "stop", -1.0, 1.05 / 5),
    # 09:41 opens at 104.50: back 1.50, ahead 3.50, last close 105.0
    (DAY1, "other cluster", OTHER, "09:40", "up", 104.5, 103.0, 108.0, "close", 0.5 / 1.5, 1.5 / 5),
    # DAY2: 09:32 opens at 94.50, beyond the 95.0 target, and the 09:34 touch has no next bar
    (DAY3, "other cluster", GAPS, "09:31", "up", 106.0, 100.0, 108.0, "target", 2 / 6, 0.75),
    # 09:35 opens at 101.50, below the 103.0 the entry came from: dropped
]


def _assert_rows(entries: pd.DataFrame, expected: list) -> None:
    assert len(entries) == len(expected), entries[COLUMNS].to_string()
    for (_, got), want in zip(entries.iterrows(), expected):
        for column, value in zip(COLUMNS, want):
            if isinstance(value, float):
                assert got[column] == pytest.approx(value, abs=1e-9), (want, column, got[column])
            else:
                assert got[column] == value, (want, column, got[column])


# ─── done_when 3: the entries ─────────────────────────────────────────────

def test_level_set_and_clusters_of_the_written_map():
    levels, missing = clusters.level_set(_record(DAY1))
    assert missing == []
    assert ("parent_bar_high", 110.0) not in levels and ("parent_bar_low", 90.0) not in levels
    # the four midpoints, (high + low) / 2
    for name, price in (("PD 50%", 100.0), ("PW 50%", 108.0), ("PM 50%", 100.5), ("premarket 50%", 103.0)):
        assert (name, price) in levels
    assert ("PDH+0.5ATR", 115.0) in levels and ("PDL-0.5ATR", 85.0) in levels and ("CWH", 104.3) in levels
    got = [(c.price, c.names) for c in clusters.build_clusters(levels, ATR)]
    assert got == [
        (71.0, ("PML",)), (85.0, ("PDL-0.5ATR",)), (90.0, ("PDL",)), (95.0, ("PWL",)),
        (100.0, ("PD 50%", "PDC", "PM 50%")), (102.0, ("PMK_L",)), (103.0, ("premarket 50%",)),
        (104.0, ("CWH", "PMK_H")), (108.0, ("PW 50%",)), (110.0, ("PDH",)), (115.0, ("PDH+0.5ATR",)),
        (121.0, ("PWH",)), (130.0, ("PMH",)),
    ]


def test_a_cluster_is_measured_from_its_lowest_member():
    """100.0, 100.6 and 101.2 at ATR 10: 100.6 joins 100.0, and 101.2 is 1.2 from the cluster's
    price (0.6 from its nearest member), so it starts the next cluster."""
    got = clusters.build_clusters([("a", 100.0), ("b", 100.6), ("c", 101.2), ("d", 101.9)], 10.0)
    assert [(c.price, c.names) for c in got] == [(100.0, ("a", "b")), (101.2, ("c", "d"))]


def test_census_guides_are_bare_prices_and_a_missing_midpoint_is_named():
    record = _record(DAY1)
    record["guides"] = {"up": [115.0], "down": [85.0]}       # the census ledger's shape
    record["pre_high"] = None                                # no premarket range that day
    record["levels"] = [lv for lv in record["levels"] if lv["name"] != "PML"]
    levels, missing = clusters.level_set(record)
    assert ("ATR guide", 115.0) in levels and ("ATR guide", 85.0) in levels
    assert missing == ["PM 50%", "premarket 50%"]
    assert not [name for name, _ in levels if name in ("PM 50%", "premarket 50%")]


def test_entries_equal_the_hand_written_rows_under_the_touch_fill(inputs, tmp_path):
    entries = _entries(_run(inputs, tmp_path, fill="touch"))
    _assert_rows(entries, EXPECTED_TOUCH)
    assert (entries["fill"] == "touch").all() and (entries["symbol"] == SYMBOL).all()
    first = entries.iloc[0]
    assert first["touch_bar"] == 2 and first["entry_bar"] == 2 and first["exit_bar"] == 4
    assert first["exit_price"] == pytest.approx(95.0)
    assert first["back_atr"] == pytest.approx(0.2) and first["ahead_atr"] == pytest.approx(0.5)
    assert bool(first["before_11"]) is True and first["n_levels"] == 3
    last_of_day1 = entries.iloc[3]
    assert last_of_day1["exit_bar"] == 12 and last_of_day1["exit_price"] == pytest.approx(105.0)


def test_entries_equal_the_hand_written_rows_under_the_next_open_fill(inputs, tmp_path):
    entries = _entries(_run(inputs, tmp_path, fill="next-open"))
    _assert_rows(entries, EXPECTED_NEXT_OPEN)
    assert (entries["fill"] == "next-open").all()
    first = entries.iloc[0]
    assert first["touch_bar"] == 2 and first["entry_bar"] == 3 and first["exit_bar"] == 4


# Guides the map marks unavailable: the maps command writes empty lists beside the status
# (lib.strat_levels.SessionLevels._atr_levels_line), so an empty list alone says nothing.
UNAVAILABLE_GUIDES = [
    {"status": "ok", "atr": ATR, "atr_basis": "atr_14", "up": [], "down": [],
     "up_status": "insufficient_history", "down_status": "insufficient_history"},
    {"status": "ok", "up": [{"name": "PDH+0.5ATR", "price": 115.0}], "down": [],
     "up_status": "ok", "down_status": "params_unavailable"},
    {"status": "params_unavailable", "up": [], "down": []},
]


@pytest.mark.parametrize("guides", UNAVAILABLE_GUIDES)
def test_level_set_refuses_guides_the_map_marks_unavailable(guides):
    record = _record(DAY1)
    record["guides"] = guides
    assert clusters.guides_status(record) == clusters.GUIDES_UNAVAILABLE
    with pytest.raises(ValueError, match="guides"):
        clusters.level_set(record)


def test_guides_marked_ok_or_carrying_no_status_are_available():
    assert clusters.guides_status(_record(DAY1)) is None
    census = _record(DAY1)
    census["guides"] = {"up": [115.0], "down": [85.0]}       # the census ledger: no status fields
    assert clusters.guides_status(census) is None
    none_in_window = _record(DAY1)                           # available, and no guide inside the window
    none_in_window["guides"] = {"status": "ok", "up": [], "down": [], "up_status": "ok", "down_status": "ok"}
    assert clusters.guides_status(none_in_window) is None
    levels, _ = clusters.level_set(none_in_window)
    assert not [name for name, _ in levels if "ATR" in name]


@pytest.mark.parametrize("guides", UNAVAILABLE_GUIDES)
def test_a_session_whose_guides_are_unavailable_is_not_walked(tmp_path, guides):
    other = "2024-03-12"
    maps_dir, bars_dir = tmp_path / "maps", tmp_path / "bars"
    maps_dir.mkdir()
    bars_dir.mkdir()
    blank = _record(other)
    blank["guides"] = guides
    (maps_dir / f"maps-{SYMBOL}.jsonl").write_text(json.dumps(_record(DAY1)) + "\n" + json.dumps(blank) + "\n")
    bars = pd.concat([_bars_frame(DAY1, BARS1), _bars_frame(other, BARS1)], ignore_index=True)
    bars.to_parquet(bars_dir / f"{SYMBOL}-2024-03.parquet", index=False)
    alone = _both_fills(tmp_path / "alone", {DAY1: BARS1})
    for fill in clusters.FILLS:
        out = _run((maps_dir, bars_dir), tmp_path / fill, fill=fill)
        sessions = pd.read_csv(out / "sessions.csv", dtype={"day": str}).set_index("day")
        assert sessions.loc[DAY1, "status"] == "ok"
        assert sessions.loc[other, "status"] == "guides_unavailable"
        assert np.isnan(sessions.loc[other, "entries"]) and np.isnan(sessions.loc[other, "levels"])
        entries = _entries(out)
        assert set(entries["day"]) == {DAY1}
        assert len(entries) == len(alone[fill][0]) > 0
        manifest = json.loads((out / "manifest.json").read_text())
        assert manifest["counts"]["sessions_walked"] == 1
        assert manifest["counts"]["sessions_guides_unavailable"] == 1


def _own_inputs(root: Path, sessions: dict, more_levels=()) -> tuple[Path, Path]:
    """A maps ledger and a bars directory holding hand-written sessions (day to bars) of the map
    above, with *more_levels* added to every day's map."""
    maps_dir, bars_dir = root / "maps", root / "bars"
    maps_dir.mkdir(parents=True)
    bars_dir.mkdir(parents=True)
    (maps_dir / f"maps-{SYMBOL}.jsonl").write_text(
        "".join(json.dumps(_record(day, more_levels=more_levels)) + "\n" for day in sessions))
    bars = pd.concat([_bars_frame(day, rows) for day, rows in sessions.items()], ignore_index=True)
    month = bars["ts"].dt.tz_convert(ET).dt.strftime("%Y-%m")
    for name, group in bars.groupby(month):
        group.to_parquet(bars_dir / f"{SYMBOL}-{name}.parquet", index=False)
    return maps_dir, bars_dir


def _both_fills(root: Path, sessions: dict, more_levels=()) -> dict:
    """Per fill: entries.csv, sessions.csv by day and the run's directory."""
    own = _own_inputs(root / "inputs", sessions, more_levels)
    out = {}
    for fill in clusters.FILLS:
        run = _run(own, root / fill, fill=fill)
        out[fill] = (_entries(run), pd.read_csv(run / "sessions.csv", dtype={"day": str}).set_index("day"), run)
    return out


def test_a_next_open_fill_exactly_at_the_stop_is_dropped(tmp_path):
    """Issue #2216. The 100.0 prior-month cluster is touched at 09:31 coming down from 102.0, so
    the stop is 102.0, and the 09:32 bar opens at exactly 102.0. A fill there has no risk: it is
    not "beyond" the stop, and it is dropped and counted all the same."""
    day = "2024-04-02"
    rows = [
        (102.5, 102.6, 101.9, 102.2),   # 09:30 first touch: 102.0
        (102.2, 102.3, 99.9, 100.1),    # 09:31 100.0 from 102.0: PM50 cluster, down, stop 102.0, target 95.0
        (102.0, 102.05, 101.5, 101.6),  # 09:32 opens at the stop's price, 102.0, and trades through it
        (101.6, 101.7, 101.4, 101.5),   # 09:33
    ]
    got = _both_fills(tmp_path, {day: rows})
    entries, session = got["next-open"][0], got["next-open"][1].loc[day]
    assert len(entries) == 0, entries.to_string()
    assert session["entries"] == 0 and session["dropped_at_next_open"] == 1
    # The same touch is an entry at the cluster's price, stopped on the 09:32 bar.
    entries, session = got["touch"][0], got["touch"][1].loc[day]
    _assert_rows(entries, [(day, "PM50 cluster", PM50, "09:31", "down", 100.0, 102.0, 95.0, "stop", -1.0, 2 / 7)])
    assert session["entries"] == 1 and session["dropped_at_next_open"] == 0
    assert np.isfinite(entries["r"]).all() and (entries["back_atr"] > 0).all()


def test_a_next_open_fill_exactly_at_the_target_is_dropped(tmp_path):
    """Issue #2216, the other boundary. The 100.0 cluster is touched at 09:31 coming up from 95.0,
    so the target is 102.0, and the 09:32 bar opens at exactly 102.0: nothing is left ahead of the
    fill. Dropped and counted."""
    day = "2024-04-03"
    rows = [
        (95.2, 95.3, 94.9, 95.1),       # 09:30 first touch: 95.0
        (95.1, 100.1, 95.05, 100.05),   # 09:31 100.0 from 95.0: PM50 cluster, up, stop 95.0, target 102.0
        (102.0, 102.3, 101.9, 102.2),   # 09:32 opens at the target's price, 102.0
        (102.2, 102.3, 102.1, 102.2),   # 09:33
    ]
    got = _both_fills(tmp_path, {day: rows})
    entries, session = got["next-open"][0], got["next-open"][1].loc[day]
    assert len(entries) == 0, entries.to_string()
    assert session["entries"] == 0 and session["dropped_at_next_open"] == 1
    # The same touch is an entry at the cluster's price; the 09:32 bar reaches the target.
    entries, session = got["touch"][0], got["touch"][1].loc[day]
    _assert_rows(entries, [(day, "PM50 cluster", PM50, "09:31", "up", 100.0, 95.0, 102.0, "target", 0.4, 5 / 7)])
    assert session["entries"] == 1 and session["dropped_at_next_open"] == 0
    assert np.isfinite(entries["r"]).all() and (entries["ahead_atr"] > 0).all()


def test_a_cluster_with_nothing_ahead_is_not_an_entry(tmp_path):
    """An entry needs a cluster ahead of it to aim at. With two more levels at 135.0 and 135.4 the
    map's highest cluster holds two levels; price arrives at it from 130.0 with nothing above, and
    comes back to 130.0, a single level. Three touches, no entry and nothing dropped, either fill."""
    day = "2024-04-04"
    rows = [
        (129.5, 130.1, 129.4, 130.0),   # 09:30 first touch: 130.0
        (130.2, 135.1, 130.1, 135.0),   # 09:31 135.0 from 130.0: two levels, up, and no cluster above it
        (135.0, 135.2, 129.9, 130.0),   # 09:32 130.0 from 135.0: one level
        (130.0, 130.1, 129.8, 129.9),   # 09:33
    ]
    got = _both_fills(tmp_path, {day: rows}, more_levels=(("X_A", 135.0), ("X_B", 135.4)))
    for fill in clusters.FILLS:
        entries, sessions, _ = got[fill]
        assert len(entries) == 0, (fill, entries.to_string())
        session = sessions.loc[day]
        assert session["clusters_of_two_or_more"] == 3 and session["touches"] == 3
        assert session["entries"] == 0 and session["dropped_at_next_open"] == 0


def test_before_eleven_is_before_1100_eastern(tmp_path):
    """The rule reads touches before 11:00 ET. The same touch of the prior-month cluster on the
    10:59 bar is a morning entry and on the 11:00 bar is not."""
    def session(touch_bar: int) -> list:
        quiet = (101.0, 101.05, 100.95, 101.0)                 # between 100.0 and 102.0: touches nothing
        return [(102.5, 102.6, 101.9, 102.2),                  # 09:30 first touch: 102.0
                *[quiet] * (touch_bar - 1),
                (101.0, 101.05, 99.9, 100.1),                  # 100.0 from 102.0: PM50 cluster, down
                (100.1, 100.2, 100.05, 100.1)]                 # the last bar: marked at 100.1
    early, late = "2024-04-08", "2024-04-09"
    got = _both_fills(tmp_path, {early: session(89), late: session(90)})
    entries, _, run = got["touch"]
    # R at the close: (100.0 - 100.1) / (102.0 - 100.0)
    _assert_rows(entries, [
        (early, "PM50 cluster", PM50, "10:59", "down", 100.0, 102.0, 95.0, "close", -0.05, 2 / 7),
        (late, "PM50 cluster", PM50, "11:00", "down", 100.0, 102.0, 95.0, "close", -0.05, 2 / 7),
    ])
    assert [bool(v) for v in entries["before_11"]] == [True, False]
    summary = json.loads((run / "summary.json").read_text())
    assert _row(summary, "PM50 cluster", "before 11:00", "2024")["entries"] == 1
    assert _row(summary, "PM50 cluster", "all day", "2024")["entries"] == 2
    decision = json.loads((run / "decision.json").read_text())
    assert decision["numbers"]["touch"]["pm50_2023_2026"]["entries"] == 1      # the 11:00 touch is not read


def test_no_entry_opens_while_an_earlier_one_is_open(inputs, tmp_path):
    """DAY3: the 104.0 cluster (two levels) is touched at 09:32 and 09:34 while the 09:31 entry is
    open, and the 106.0 cluster on the bar that entry exits. None of the three is an entry."""
    entries = _entries(_run(inputs, tmp_path, fill="touch"))
    day3 = entries[entries["day"] == DAY3]
    assert len(day3) == 1 and day3.iloc[0]["touch_time"] == "09:31" and day3.iloc[0]["exit_bar"] == 5


def test_every_map_is_a_row_of_sessions_csv_with_its_reason(inputs, tmp_path):
    out = _run(inputs, tmp_path / "t", fill="touch")
    sessions = pd.read_csv(out / "sessions.csv", dtype={"day": str}).set_index("day")
    assert list(sessions.index) == [DAY1, DAY2, DAY3, DAY4, DAY5, DAY6]
    assert sessions.loc[DAY1, "status"] == "ok" and sessions.loc[DAY1, "entries"] == 4
    assert sessions.loc[DAY1, "levels"] == 16 and sessions.loc[DAY1, "clusters"] == 13
    assert sessions.loc[DAY1, "clusters_of_two_or_more"] == 2 and bool(sessions.loc[DAY1, "pm50_cluster"])
    assert sessions.loc[DAY5, "status"] == "stale_daily" and np.isnan(sessions.loc[DAY5, "entries"])
    assert sessions.loc[DAY6, "status"] == "no_bars" and np.isnan(sessions.loc[DAY6, "entries"])
    assert sessions.loc[DAY2, "entries"] == 2 and sessions.loc[DAY2, "dropped_at_next_open"] == 0
    nxt = pd.read_csv(_run(inputs, tmp_path / "n", fill="next-open") / "sessions.csv",
                      dtype={"day": str}).set_index("day")
    assert nxt.loc[DAY2, "entries"] == 0 and nxt.loc[DAY2, "dropped_at_next_open"] == 2


def test_touch_extremes_source_does_not_walk_a_flagged_print(inputs, tmp_path):
    """DAY4's 104.5 high is one print far above its minute. On the stored highs it touches 102.0,
    103.0 and 104.0 (an entry at the 104.0 cluster, stopped on the next bar); under
    touch-extremes-v1 the bar's touch_high is its 101.5 close and nothing is touched."""
    raw = _entries(_run(inputs, tmp_path / "raw", fill="touch"))
    assert len(raw[raw["day"] == DAY4]) == 1
    out = _run(inputs, tmp_path / "clean", fill="touch", touch="touch-extremes-v1")
    clean = _entries(out)
    assert len(clean[clean["day"] == DAY4]) == 0
    assert (clean["touch_source"] == "touch-extremes-v1").all()
    sessions = pd.read_csv(out / "sessions.csv", dtype={"day": str}).set_index("day")
    assert sessions.loc[DAY4, "touch_flagged"] == 1 and sessions.loc[DAY4, "touches"] == 0
    # A hand-written session stops minutes after the open, so its last two bars have no
    # followers to judge them: they are counted, and touch nothing.
    assert sessions.loc[DAY4, "touch_unjudged"] == 2


def test_manifest_and_byte_identical_rerun(inputs, tmp_path):
    first = _run(inputs, tmp_path / "a", fill="touch")
    second = _run(inputs, tmp_path / "b", fill="touch")
    names = ("entries.csv", "sessions.csv", "summary.json", "decision.json", "manifest.json")
    for name in names:
        assert (first / name).read_bytes() == (second / name).read_bytes(), name
    manifest = json.loads((first / "manifest.json").read_text())
    assert manifest["command"] == "scripts.analysis.level_study.clusters"
    assert manifest["arguments"]["fill"] == "touch" and manifest["arguments"]["touch"] == "raw"
    assert "git_commit" in manifest and "git_tracked_changes" in manifest
    paths = [f["path"] for f in manifest["inputs"]["files"]]
    assert any(p.endswith(f"maps-{SYMBOL}.jsonl") for p in paths)
    assert any(p.endswith(f"{SYMBOL}-2024-03.parquet") for p in paths)
    assert all(len(f["sha256"]) == 64 for f in manifest["inputs"]["files"])
    assert set(manifest["outputs"]) == set(names) - {"manifest.json"}
    text = json.dumps(manifest)
    assert "generated_at" not in text and "wall_clock" not in text      # no clock in the manifest
    assert manifest["params"]["merge_atr"] == 0.10 and manifest["params"]["morning_before"] == "11:00"


def test_unknown_fill_or_touch_is_refused(inputs, tmp_path):
    maps_dir, bars_dir = inputs
    base = ["--maps", str(maps_dir), "--bars-dir", str(bars_dir), "--out", str(tmp_path)]
    with pytest.raises(SystemExit):
        clusters.main([*base, "--touch", "raw", "--fill", "close"])
    with pytest.raises(SystemExit):
        clusters.main([*base, "--touch", "clipped", "--fill", "touch"])


# ─── done_when 4: the summary and the frozen decision ─────────────────────

def _ledger(rows) -> pd.DataFrame:
    """An entries ledger from (kind, year, touch_time, outcome, r, no_memory_p, count) blocks."""
    out = []
    for kind, year, touch_time, outcome, r, p, count in rows:
        for _ in range(count):
            out.append({"symbol": SYMBOL, "day": f"{year}-06-15", "year": year, "kind": kind,
                        "touch_time": touch_time, "before_11": touch_time < "11:00", "outcome": outcome,
                        "r": r, "no_memory_p": p})
    return pd.DataFrame(out)


def _row(summary: dict, kind: str, window: str, period: str, symbol: str = "ALL") -> dict:
    found = [r for r in summary["rows"] if (r["kind"], r["window"], r["period"], r["symbol"])
             == (kind, window, period, symbol)]
    assert len(found) == 1, (kind, window, period, symbol, len(found))
    return found[0]


def _pm50(year: int, wins: int, losses: int, time: str = "10:00") -> list:
    """Morning PM50-cluster entries: *wins* at +1.5 R (target) and *losses* at -0.5 R (close)."""
    return [("PM50 cluster", year, time, "target", 1.5, 0.4, wins),
            ("PM50 cluster", year, time, "close", -0.5, 0.4, losses)]


def _control(year: int, wins: int, losses: int) -> list:
    return [("other cluster", year, "10:00", "target", 1.0, 0.5, wins),
            ("other cluster", year, "10:00", "stop", -1.0, 0.5, losses)]


def test_summary_rows_by_hand():
    ledger = _ledger([
        *_pm50(2024, 60, 60),                                        # 120 morning entries
        ("PM50 cluster", 2024, "13:30", "stop", -1.0, 0.4, 5),       # five afternoon entries
        *_control(2024, 3, 1),
    ])
    summary = clusters.summarise(ledger, years=[2023, 2024], symbols=[SYMBOL])
    morning = _row(summary, "PM50 cluster", "before 11:00", "2023-2026")
    # 60 at +1.5 and 60 at -0.5: mean 0.5; every deviation is 1.0, so the sample variance is
    # 120 / 119 and the standard error sqrt(120 / 119) / sqrt(120) = 1 / sqrt(119).
    assert morning["entries"] == 120 and morning["mean_r"] == pytest.approx(0.5)
    assert morning["se"] == pytest.approx(1 / math.sqrt(119)) and morning["z"] == pytest.approx(0.5 * math.sqrt(119))
    # 60 targets: of the 60 resolved entries all reached the target (100%), of all 120 half did.
    assert morning["resolved"] == 60
    assert morning["points_over_no_memory_resolved"] == pytest.approx(100.0 - 40.0)
    assert morning["points_over_no_memory_all"] == pytest.approx(50.0 - 40.0)
    all_day = _row(summary, "PM50 cluster", "all day", "2023-2026")
    assert all_day["entries"] == 125 and all_day["mean_r"] == pytest.approx((60 * 1.5 - 60 * 0.5 - 5) / 125)
    # resolved all day: 60 targets and 5 stops
    assert all_day["resolved"] == 65
    assert all_day["points_over_no_memory_resolved"] == pytest.approx(100 * 60 / 65 - 40.0)
    assert _row(summary, "PM50 cluster", "before 11:00", "2024")["entries"] == 120
    assert _row(summary, "PM50 cluster", "before 11:00", "2024", SYMBOL)["entries"] == 120
    control = _row(summary, "other cluster", "before 11:00", "2023-2026")
    assert control["entries"] == 4 and control["mean_r"] == pytest.approx(0.5)
    # A period, a year and a single year with no entry: a count of 0 and no statistic, never 0.0.
    for period in ("2017-2022", "2023", "2026"):
        empty = _row(summary, "PM50 cluster", "before 11:00", period)
        assert empty["entries"] == 0
        for key in ("mean_r", "se", "z", "points_over_no_memory_resolved", "points_over_no_memory_all"):
            assert empty[key] is None, (period, key)
    one = clusters.summarise(_ledger([("PM50 cluster", 2024, "10:00", "target", 1.5, 0.4, 1)]),
                             years=[2024], symbols=[SYMBOL])
    single = _row(one, "PM50 cluster", "before 11:00", "2024")
    assert single["entries"] == 1 and single["mean_r"] == pytest.approx(1.5)
    assert single["se"] is None and single["z"] is None      # one entry has no standard error


def _decide(touch_rows, next_open_rows, years=(2019, 2024, 2026)) -> dict:
    summaries = {fill: clusters.summarise(_ledger(rows), years=list(years), symbols=[SYMBOL])
                 for fill, rows in (("touch", touch_rows), ("next-open", next_open_rows))}
    decision = clusters.decide(summaries)
    json.dumps(decision, allow_nan=False)        # strict JSON: nothing in it is NaN
    return decision


def test_frozen_decision(inputs, tmp_path):
    """Design 3, driven to each outcome on written ledgers.

    The in-sample block is 30 morning PM50 entries at +1.5 R and 30 at -0.5 R in 2019 (mean
    +0.5). The out-of-sample block, 2024, is 60 and 60 (mean +0.5, z = 0.5 * sqrt(119) = 5.45).
    The control is 55 at +1 and 65 at -1 (mean -0.083, z under 2)."""
    met = [*_pm50(2019, 30, 30), *_pm50(2024, 60, 60), *_control(2024, 55, 65)]
    decision = _decide(met, met)
    assert decision["result"] == "met"
    assert [c["result"] for c in decision["conditions"]] == ["met", "met", "met"]
    assert decision["thresholds"] == {"z_min": 2.0, "min_entries": 100, "control_z_below": 2.0}
    # every number the rule read is on the record, per fill
    read = decision["numbers"]["touch"]
    assert read["pm50_2017_2022"]["entries"] == 60 and read["pm50_2017_2022"]["mean_r"] == pytest.approx(0.5)
    assert read["pm50_2023_2026"]["entries"] == 120
    assert read["pm50_2023_2026"]["z"] == pytest.approx(0.5 * math.sqrt(119))
    assert read["control_2023_2026"]["entries"] == 120
    assert read["control_2023_2026"]["mean_r"] == pytest.approx(-10 / 120)
    assert set(decision["numbers"]) == {"touch", "next-open"}

    # 1 fails: in-sample mean R is not above zero under the next-open fill.
    flat = [*_pm50(2019, 15, 45), *_pm50(2024, 60, 60), *_control(2024, 55, 65)]
    decision = _decide(met, flat)
    assert decision["result"] == "not met"
    assert [c["result"] for c in decision["conditions"]] == ["not met", "met", "met"]

    # 2 fails on z under the touch fill: 33 at +1.5 and 87 at -0.5 is a mean of +0.05 on 120
    # entries, above zero, with a standard error of 0.0819: z = 0.61.
    weak = [*_pm50(2019, 30, 30), *_pm50(2024, 33, 87), *_control(2024, 50, 70)]
    decision = _decide(weak, met)
    assert decision["result"] == "not met"
    assert decision["conditions"][1]["result"] == "not met"
    assert decision["numbers"]["touch"]["pm50_2023_2026"]["z"] < 2.0

    # 3 fails: the control does as well as the prior-month clusters (same mean, its own z above 2).
    strong_control = [*_pm50(2019, 30, 30), *_pm50(2024, 60, 60),
                      ("other cluster", 2024, "10:00", "target", 1.5, 0.5, 60),
                      ("other cluster", 2024, "10:00", "close", -0.5, 0.5, 60)]
    decision = _decide(strong_control, strong_control)
    assert decision["result"] == "not met"
    assert [c["result"] for c in decision["conditions"]] == ["met", "met", "not met"]

    # Fewer than 100 entries out of sample: not evaluable, never met, whatever the mean and z.
    thin = [*_pm50(2019, 30, 30), *_pm50(2024, 45, 45), *_control(2024, 55, 65)]
    decision = _decide(thin, thin)
    assert decision["numbers"]["touch"]["pm50_2023_2026"]["entries"] == 90
    assert decision["numbers"]["touch"]["pm50_2023_2026"]["z"] > 2.0
    assert decision["result"] == "not evaluable"
    assert decision["conditions"][1]["result"] == "not evaluable"

    # Afternoon entries do not count toward the morning rule.
    afternoon = [*_pm50(2019, 30, 30), *_pm50(2024, 45, 45), *_pm50(2024, 30, 30, time="14:00"),
                 *_control(2024, 55, 65)]
    assert _decide(afternoon, afternoon)["result"] == "not evaluable"

    # No in-sample entry at all: a missing number is not evaluable, never a zero mean.
    no_history = [*_pm50(2024, 60, 60), *_control(2024, 55, 65)]
    decision = _decide(no_history, no_history)
    assert decision["result"] == "not evaluable"
    assert decision["conditions"][0]["result"] == "not evaluable"
    assert decision["numbers"]["touch"]["pm50_2017_2022"] == {"entries": 0, "mean_r": None, "se": None, "z": None}

    # No control entry: the comparison cannot be made.
    no_control = [*_pm50(2019, 30, 30), *_pm50(2024, 60, 60)]
    decision = _decide(no_control, no_control)
    assert decision["result"] == "not evaluable" and decision["conditions"][2]["result"] == "not evaluable"

    # The command writes both files; the hand-written sessions are all in March 2024, so the
    # 2017-2022 numbers do not exist and the rule is not evaluable. decision.json reads both
    # fills' summaries, so it is the same file whichever fill the run was asked for.
    touch_out = _run(inputs, tmp_path / "t", fill="touch")
    next_out = _run(inputs, tmp_path / "n", fill="next-open")
    written = json.loads((touch_out / "decision.json").read_text())
    assert written["result"] == "not evaluable"
    assert written["numbers"]["touch"]["pm50_2023_2026"]["entries"] == 4       # DAY1 two, DAY2 two
    assert written["numbers"]["next-open"]["pm50_2023_2026"]["entries"] == 2   # DAY1 two, DAY2 none
    assert (touch_out / "decision.json").read_bytes() == (next_out / "decision.json").read_bytes()
    summary = json.loads((touch_out / "summary.json").read_text())
    assert summary["fill"] == "touch"
    pm50 = _row(summary, "PM50 cluster", "before 11:00", "2024", SYMBOL)
    # DAY1 +2.5 and +0.4, DAY2 +2.5 and +0.02
    assert pm50["entries"] == 4 and pm50["mean_r"] == pytest.approx((2.5 + 0.4 + 2.5 + 0.02) / 4)
    assert {r["period"] for r in summary["rows"]} == {"2017-2022", "2023-2026", "2026", "2024", "all years"}
    assert {r["symbol"] for r in summary["rows"]} == {"ALL", SYMBOL}
    assert {r["kind"] for r in summary["rows"]} == {"PM50 cluster", "other cluster"}
    assert {r["window"] for r in summary["rows"]} == {"all day", "before 11:00"}
    assert json.loads((next_out / "summary.json").read_text())["fill"] == "next-open"
