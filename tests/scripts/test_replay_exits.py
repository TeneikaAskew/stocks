"""A replay of the signal monitor produces exits (FEAT-SIGNAL-001, issue #873).

Spec: docs/superpowers/specs/2026-12-02-feat-signal-001-replayable-signal-exits.md
(Design 4, done_when items 6, 7 and 9).

`scripts.replay_signal_monitor` registers the position of every fire it
captures (`SignalMonitor._open_position`, with the terms `_exit_terms` gives
at the fire bar), so the monitor's own `_check_exits` walks it on every later
bar with the clock at that bar's start. The replay replaces only the two
outward calls an exit makes (Discord and the database) with an adapter that
writes the exit onto the fire, closes what is still open at the end of a
session through `lib.signal_exits.eod_close`, and reads the exit-config
overrides as of each session's Eastern date.

Hermetic. `requests.post`, `requests.get` and `gcp.database.get_engine` are
recorders for the whole module, and every test fails if one of them was
called. The reads the monitor makes on the way to a fire are stubbed at the
monitor (see `hermetic_monitor`).

Two kinds of session:

- the stored sessions under ``tests/fixtures/signal_exits/`` (SPY, QQQ and IWM,
  2026-12-01, 04:00 to 20:00 ET, see its ``sources.json``), replayed through
  the whole fire path, strategies included;
- synthetic sessions written here, every price a literal of this file, with
  the entries scripted (the strategies' answer is replaced, nothing after it)
  so each exit kind happens on a known bar.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest
import requests

import gcp.database as database
import gcp.signal_monitor as signal_monitor_module
import scripts.replay_signal_monitor as rsm
from gcp.signal_monitor import SignalMonitor
from gcp.signal_monitor_eod_resolver import EODResolver
from lib import signal_exits
from lib.config import get_position_size, get_signal_strength_label
from lib.eastern_time import session_close
from lib.indicators import calculate_rsi
from lib.strategies import exit_config_overrides as eco
from lib.strategies.catalyst_proximity import EMPTY_CONTEXT
from tests.lib.misprint_fixtures import FULL_DAY, HALF_DAY, minutes, to_monitor_frame

ET = "America/New_York"
# tests/scripts/ is two levels below the repo root.
FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "signal_exits"
STORED_DAY = "2026-12-01"
STORED_TICKERS = ("SPY", "QQQ", "IWM")

# What `SignalMonitor._resolve_brief_bias` itself answers when the brief
# cannot be read.
NO_BRIEF = {'bias': 'UNAVAILABLE', 'alignment': None, 'setup_count': 0,
            'ftfc_direction': None, 'ftfc_score': None, 'reason': 'lookup_failed'}


# ── hermetic: nothing leaves the process ────────────────────────────────


def _recorder(name: str, calls: list):
    def _called(*args, **kwargs):
        calls.append(name)
        raise AssertionError(f"{name} called in a hermetic replay")
    return _called


@pytest.fixture(scope="module", autouse=True)
def outward_calls():
    """`requests.post`, `requests.get` and the engine, replaced for the whole
    module by recorders that raise. The monitor catches what a read raises, so
    the record is what the tests check."""
    calls: list = []
    patches = pytest.MonkeyPatch()
    patches.setattr(requests, "post", _recorder("requests.post", calls))
    patches.setattr(requests, "get", _recorder("requests.get", calls))
    patches.setattr(database, "get_engine", _recorder("gcp.database.get_engine", calls))
    # Catalyst proximity is a database read behind the monitor's own
    # try/except; the answer it degrades to is given directly.
    patches.setattr(signal_monitor_module, "get_catalyst_context",
                    lambda ticker, as_of: EMPTY_CONTEXT.copy())
    yield calls
    patches.undo()


@pytest.fixture(autouse=True)
def nothing_left_the_process(outward_calls):
    yield
    assert outward_calls == [], f"outward calls in a hermetic replay: {outward_calls}"
    assert eco.as_of() is None, "a replay left the overrides as-of date set"


def production_monitor_class():
    """The SignalMonitor class as the module holds it now, which is the one
    `scripts.replay_signal_monitor.main` imports. Another test file reloads
    gcp.signal_monitor (tests/gcp/test_signal_monitor_momentum_instrumentation
    .py), after which the name imported at the top of this file is the class
    of before the reload: the same source, another object."""
    return signal_monitor_module.SignalMonitor


def hermetic_monitor(tickers=STORED_TICKERS) -> SignalMonitor:
    """A real monitor whose reads on the way to a fire are answered here: no
    brief, no level map, no volume baseline, the insight gate off. Each is the
    answer the monitor itself degrades to when that read finds nothing."""
    with patch("gcp.fetchers._watchlist.load_watchlist", return_value=list(tickers)):
        m = production_monitor_class()()
    m.webhook_url = ""
    m.insight_gate_mode = 'disabled'
    m._resolve_brief_bias = lambda ticker: dict(NO_BRIEF)
    m._volume_baseline = lambda ticker: {}
    m.refresh_level_map = lambda ticker: None
    m._persist_put_reanchor = lambda ticker, r: None
    return m


def scripted_entries(m: SignalMonitor, entries: dict, base_score: int = 4) -> None:
    """Replace the strategies' answer: a signal of the named direction on the
    bar at each ``HH:MM`` ET key, nothing on any other bar. Everything after
    the strategies in `evaluate_ticker` (score, size, strength, the fire) and
    everything before (the exit check, the caps) is the monitor's own code.
    A value may be ``(direction, base_score)``."""
    def _scripted(latest, last_price, ticker):
        entry = entries.get(m._now(signal_monitor_module._ET).strftime('%H:%M'))
        if entry is None:
            return None, None
        direction, score = entry if isinstance(entry, tuple) else (entry, base_score)
        return {'direction': direction, 'base_score': score,
                'conditions_met': ['scripted_entry']}, None
    m._evaluate_strategies_for_bar = _scripted


# ── sessions ────────────────────────────────────────────────────────────


def stored_bars(ticker: str) -> pd.DataFrame:
    bars = pd.read_csv(FIXTURES / f"{ticker}_{STORED_DAY}.csv")
    bars["ts"] = pd.to_datetime(bars["ts"], utc=True)
    return bars


def _ohlc(ts: pd.DatetimeIndex, close) -> pd.DataFrame:
    close = np.asarray(close, dtype=float)
    open_ = np.concatenate([[close[0]], close[:-1]])
    return pd.DataFrame({
        "ts": ts, "open": open_,
        "high": np.maximum(open_, close) + 0.01,
        "low": np.minimum(open_, close) - 0.01,
        "close": close, "volume": 10_000,
    })


def quiet(day: str, start: str, end: str, price: float = 100.0) -> pd.DataFrame:
    """One bar a minute from ``start`` to ``end`` (exclusive) ET, closing at
    ``price`` and ``price + 0.01`` in turn: an RSI near 50 and no target in
    reach."""
    ts = minutes(day, start, end)
    return _ohlc(ts, price + 0.01 * (np.arange(len(ts)) % 2))


def step(bars: pd.DataFrame, day: str, hhmm: str, size: float, count: int = 1) -> pd.DataFrame:
    """``bars`` with every close from ``hhmm`` ET on moved: ``count`` bars
    each ``size`` beyond the one before, the rest held at the new level."""
    at = pd.Timestamp(f"{day} {hhmm}", tz=ET).tz_convert("UTC")
    first = int(np.flatnonzero((bars["ts"] == at).to_numpy())[0])
    moved = bars["close"].to_numpy(dtype=float).copy()
    for i in range(first, len(moved)):
        moved[i] += size * min(i - first + 1, count)
    return _ohlc(pd.DatetimeIndex(bars["ts"]), moved)


def et_minute(ts) -> str:
    ts = pd.Timestamp(ts)
    ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts
    return ts.tz_convert(ET).strftime("%H:%M")


def naive_utc(ts) -> pd.Timestamp:
    ts = pd.Timestamp(ts)
    return ts if ts.tzinfo is None else ts.tz_convert("UTC").tz_localize(None)


# ── the replay under test ───────────────────────────────────────────────


@dataclass
class Replayed:
    ticker: str
    frame: pd.DataFrame          # the monitor-shaped bars the replay was fed
    monitor: SignalMonitor
    fires: list
    decisions: list              # (clock, exit_reason's arguments, its answer)
    counts: tuple

    def close_at(self, ts) -> float:
        row = self.frame[self.frame["Time"] == pd.Timestamp(ts)]
        assert len(row) == 1, f"no bar at {ts} in the replayed frame"
        return float(row["Close"].iloc[0])

    def fire_at(self, hhmm: str):
        found = [f for f in self.fires if et_minute(f.timestamp) == hhmm]
        assert len(found) == 1, f"{len(found)} fires at {hhmm} ET: {[et_minute(f.timestamp) for f in self.fires]}"
        return found[0]


def replay(ticker: str, frame: pd.DataFrame, entries: dict | None = None, *,
           register: bool = True, base_score: int = 4, monitor: SignalMonitor | None = None) -> Replayed:
    """`replay_ticker` over a monitor-shaped ``frame`` on a real monitor, wired
    as `main` wires it. ``register=False`` makes `_open_position` a no-op,
    which is the replay as it stands on main: fires and no position."""
    m = monitor or hermetic_monitor()
    if entries is not None:
        scripted_entries(m, entries, base_score)
    captured: list = []
    m.fire_alert = rsm.make_capturing_fire_alert(captured, m).__get__(m, type(m))
    if not register:
        m._open_position = lambda *args, **kwargs: None

    # replay_ticker logs and continues past an evaluation that raises; a test
    # must not pass over one.
    raised: list = []
    evaluate = m.evaluate_ticker

    def _checked(t):
        try:
            evaluate(t)
        except Exception as exc:              # noqa: BLE001 - recorded, then re-raised
            raised.append(exc)
            raise
    m.evaluate_ticker = _checked

    decisions: list = []
    policy = signal_exits.exit_reason

    def _recording(*args):
        answer = policy(*args)
        decisions.append((pd.Timestamp(m.replay_clock_ts), args, answer))
        return answer

    with patch.object(signal_exits, "exit_reason", _recording):
        counts = rsm.replay_ticker(m, ticker, frame, captured, evaluate_rth_only=True)
    assert raised == [], f"evaluate_ticker raised during the replay: {raised!r}"
    return Replayed(ticker, frame, m, captured, decisions, counts)


def replay_stored(ticker: str, *, register: bool = True) -> Replayed:
    frame = rsm.trim_to_live_window_scope(to_monitor_frame(stored_bars(ticker)))
    return replay(ticker, frame, register=register)


@pytest.fixture(scope="module")
def stored(outward_calls) -> dict:
    """The three stored sessions, each replayed once through the whole fire
    path."""
    return {t: replay_stored(t) for t in STORED_TICKERS}


def synthetic(day: str, bars: pd.DataFrame, entries: dict, **kwargs) -> Replayed:
    return replay("SPY", to_monitor_frame(bars), entries, **kwargs)


# Synthetic sessions. A CALL's default terms are a 0.30 percent target and a
# 30 minute time stop, a PUT's 0.38 percent and 35 minutes (lib/config.py
# ExitConfig; no override row is readable here), on a price near 100.


def time_stop_session() -> Replayed:
    """Nothing moves: a CALL of 09:40 and a PUT of 09:45 each reach their time
    stop."""
    return synthetic(FULL_DAY, quiet(FULL_DAY, "09:00", "10:30"),
                     {"09:40": "CALL", "09:45": "PUT"})


def target_session() -> Replayed:
    """A CALL of 09:40 with a 0.40 jump at 09:43, and a PUT of 09:50 with a
    0.90 drop at 09:55: each closes through its target on that bar."""
    bars = quiet(FULL_DAY, "09:00", "10:15")
    bars = step(bars, FULL_DAY, "09:43", 0.40)
    bars = step(bars, FULL_DAY, "09:55", -0.90)
    return synthetic(FULL_DAY, bars, {"09:40": "CALL", "09:50": "PUT"})


def rsi_session(direction: str) -> Replayed:
    """A position of 09:40 and, from 09:45, eight bars each 0.03 further its
    way: 0.24 in all, short of either target and inside either time stop, with
    the RSI through its exit threshold on the way."""
    size = 0.03 if direction == "CALL" else -0.03
    bars = step(quiet(FULL_DAY, "09:00", "10:15"), FULL_DAY, "09:45", size, count=8)
    return synthetic(FULL_DAY, bars, {"09:40": direction})


def close_session(last_bar: str = "16:00") -> Replayed:
    """The last hour, quiet, up to (not including) ``last_bar``: a CALL of
    15:29 reaches its 30 minute stop on the 15:59 bar; a CALL of 15:45 and a
    PUT of 15:50 are still open when the bars end."""
    return synthetic(FULL_DAY, quiet(FULL_DAY, "14:30", last_bar),
                     {"15:29": "CALL", "15:45": "CALL", "15:50": "PUT"})


def half_day_session() -> Replayed:
    """A half day (the close is 13:00 ET) the monitor keeps evaluating until
    its own 16:00 (issue #2166), quiet: fires on both sides of the close."""
    return synthetic(HALF_DAY, quiet(HALF_DAY, "11:30", "14:00"),
                     {"12:15": "CALL", "12:45": "CALL", "13:10": "PUT", "13:40": "CALL"})


@pytest.fixture(scope="module")
def sessions(stored, outward_calls) -> dict:
    """Every full session of this file, by name."""
    out = {f"stored {t}": (STORED_DAY, run) for t, run in stored.items()}
    out.update({
        "time stop": (FULL_DAY, time_stop_session()),
        "target": (FULL_DAY, target_session()),
        "rsi call": (FULL_DAY, rsi_session("CALL")),
        "rsi put": (FULL_DAY, rsi_session("PUT")),
        "close": (FULL_DAY, close_session()),
        "bars stop early": (FULL_DAY, close_session(last_bar="15:51")),
    })
    return out


# ── the stored sessions are the read sources.json names ────────────────


def test_the_stored_sessions_are_the_read_their_sources_file_names():
    sources = json.loads((FIXTURES / "sources.json").read_text())
    assert {entry["ticker"] for entry in sources["files"].values()} == set(STORED_TICKERS)
    for name, entry in sources["files"].items():
        assert name == f"{entry['ticker']}_{STORED_DAY}.csv" and entry["session"] == STORED_DAY
        assert hashlib.sha256((FIXTURES / name).read_bytes()).hexdigest() == entry["sha256"]
        bars = stored_bars(entry["ticker"])
        et = bars["ts"].dt.tz_convert(ET)
        assert len(bars) == entry["rows"]
        assert set(et.dt.date) == {date.fromisoformat(STORED_DAY)}
        assert et.min() == pd.Timestamp(f"{STORED_DAY} 04:00", tz=ET)
        assert et.max() <= pd.Timestamp(f"{STORED_DAY} 20:00", tz=ET)
        assert bars["ts"].is_monotonic_increasing and bars["ts"].is_unique
        regular = et[(et.dt.time >= pd.Timestamp("09:30").time())
                     & (et.dt.time < pd.Timestamp("16:00").time())]
        assert len(regular) == entry["regular_session_rows"] == 390


def test_the_stored_sessions_fire(stored):
    """Not a pin of which bars fire (that is the entry logic's business), only
    that these sessions exercise the fire path at all."""
    fired = {t: len(run.fires) for t, run in stored.items()}
    assert all(n >= 1 for n in fired.values()), fired
    assert all(run.counts[0] == 390 for run in stored.values())      # every regular-session bar evaluated


# ── entry terms ─────────────────────────────────────────────────────────


def test_every_fire_carries_the_monitors_own_entry_terms(sessions):
    checked = 0
    for name, (day, run) in sessions.items():
        m = run.monitor
        for f in run.fires:
            close = run.close_at(f.timestamp)
            assert f.price_at_signal == close, name
            target, time_stop = m._exit_terms(f.ticker, f.direction, close)
            assert (f.target_price, f.time_stop_minutes) == (float(target), int(time_stop)), name
            assert f.position_size == get_position_size(f.total_score, m.risk), name
            assert f.strength == get_signal_strength_label(f.total_score, m.risk), name
            checked += 1
    assert checked >= 3 + 12        # every stored session fires; the synthetic ones script 12


def test_the_registered_position_is_the_record_production_holds():
    """`_open_position` is the monitor's one builder of the record; the replay
    calls it with the bar's time, in the frame of the monitor's clock."""
    run = time_stop_session()
    opened = []
    for f in run.fires:
        assert f.position is not None
        opened.append(f.position)
        assert f.position == {
            'ticker': 'SPY',
            'alert_ts': naive_utc(f.timestamp).to_pydatetime(),
            'direction': f.direction,
            'entry_price': f.price_at_signal,
            'target_price': f.target_price,
            'time_stop_minutes': f.time_stop_minutes,
            'score': f.total_score,
            'strength': f.strength,
            'size': f.position_size,
        }
    assert len(opened) == 2
    assert production_monitor_class()._open_position is type(run.monitor)._open_position
    assert '_open_position' not in vars(run.monitor)


@pytest.mark.parametrize("base_score", [2, 4, 5, 6, 7])
def test_size_and_strength_are_productions_on_each_side_of_the_thresholds(base_score):
    run = synthetic(FULL_DAY, quiet(FULL_DAY, "09:00", "09:45"), {"09:40": "CALL"},
                    base_score=base_score)
    (f,) = run.fires
    assert f.strength == get_signal_strength_label(f.total_score, run.monitor.risk)
    assert f.position_size == get_position_size(f.total_score, run.monitor.risk)
    assert f.strength in ('weak', 'medium', 'strong', 'perfect')


# ── exits decided by the monitor ────────────────────────────────────────


def _monitor_exits(run: Replayed):
    return [f for f in run.fires if f.exit_reason not in (None, 'eod_close')]


def test_exits_are_decided_by_the_unmodified_exit_check_on_a_later_bar_at_its_start(sessions):
    decided = 0
    for name, (day, run) in sessions.items():
        m = run.monitor
        assert type(m)._check_exits is production_monitor_class()._check_exits, name
        assert '_check_exits' not in vars(m), name
        bar_times = set(run.frame["Time"])
        for f in _monitor_exits(run):
            assert f.exit_ts in bar_times, name                  # a bar's start
            assert f.exit_ts > f.timestamp, name                 # never the fire bar
            assert f.exit_price == run.close_at(f.exit_ts), name
            assert f.exit_return_pct == signal_exits.exit_return_pct(
                f.direction, f.price_at_signal, f.exit_price), name
            assert f.exit_unresolved is None, name
            elapsed = (f.exit_ts - f.timestamp).total_seconds() / 60.0
            # The policy's own call, made by _check_exits with the clock at
            # the exit bar's start, gave the reason on the fire.
            made = [(args, answer) for clock, args, answer in run.decisions
                    if clock == f.exit_ts and args[0] == f.direction
                    and args[4] == f.target_price and args[3] == elapsed]
            assert [answer for _, answer in made] == [f.exit_reason], (name, made)
            args = made[0][0]
            assert args[1] == f.exit_price and args[5] == f.time_stop_minutes
            assert args[6] is m.exit
            # No earlier bar after the fire answered with an exit.
            earlier = [answer for clock, a, answer in run.decisions
                       if f.timestamp < clock < f.exit_ts and a[0] == f.direction
                       and a[4] == f.target_price
                       and a[3] == (clock - f.timestamp).total_seconds() / 60.0]
            assert set(earlier) <= {None}, name
            decided += 1
    assert decided >= 7


def test_no_exit_is_checked_on_the_bar_that_fired(sessions):
    for name, (day, run) in sessions.items():
        for f in run.fires:
            on_fire_bar = [args for clock, args, _ in run.decisions
                           if clock == f.timestamp and args[4] == f.target_price and args[3] == 0.0]
            assert on_fire_bar == [], name


def test_a_time_stop_exits_on_the_bar_that_reaches_it():
    run = time_stop_session()
    call, put = run.fire_at("09:40"), run.fire_at("09:45")
    assert (call.exit_reason, et_minute(call.exit_ts)) == ('time_stop', "10:10")
    assert (put.exit_reason, et_minute(put.exit_ts)) == ('time_stop', "10:20")
    assert (call.time_stop_minutes, put.time_stop_minutes) == (30, 35)
    assert call.exit_price == run.close_at(call.exit_ts)
    assert call.exit_return_pct == pytest.approx(
        (call.exit_price - call.price_at_signal) / call.price_at_signal * 100.0)
    assert put.exit_return_pct == pytest.approx(
        (put.price_at_signal - put.exit_price) / put.price_at_signal * 100.0)


def test_a_target_exits_on_the_bar_that_closes_through_it():
    run = target_session()
    call, put = run.fire_at("09:40"), run.fire_at("09:50")
    assert (call.exit_reason, et_minute(call.exit_ts)) == ('target_hit', "09:43")
    assert (put.exit_reason, et_minute(put.exit_ts)) == ('target_hit', "09:55")
    assert call.exit_price >= call.target_price and call.exit_return_pct > 0.30
    assert put.exit_price <= put.target_price and put.exit_return_pct > 0.38


@pytest.mark.parametrize("direction", ["CALL", "PUT"])
def test_an_rsi_extreme_exits_on_the_first_bar_past_the_threshold(direction):
    run = rsi_session(direction)
    (f,) = run.fires
    rsi = calculate_rsi(run.frame["Close"], run.monitor.indicator_cfg.rsi_period)
    rsi.index = run.frame["Time"]
    after = rsi[rsi.index > f.timestamp]
    past = after >= run.monitor.exit.call_rsi_exit if direction == "CALL" \
        else after <= run.monitor.exit.put_rsi_exit
    assert f.exit_reason == 'rsi_extreme'
    assert f.exit_ts == after.index[past.to_numpy()][0]
    # Neither the target nor the time stop was in reach on that bar.
    assert (f.exit_ts - f.timestamp).total_seconds() / 60.0 < f.time_stop_minutes
    if direction == "CALL":
        assert f.exit_price < f.target_price
    else:
        assert f.exit_price > f.target_price


def test_the_running_pnl_and_the_position_list_are_the_monitors_own():
    run = time_stop_session()
    m = run.monitor
    expected = sum(f.exit_return_pct / 100.0 * f.position_size for f in run.fires)
    assert m.daily_pnl['SPY'] == pytest.approx(expected)
    assert expected != 0.0
    assert not m.active_positions.get('SPY')


def test_an_exit_no_captured_fire_holds_stops_the_replay():
    """A position the capturing stub did not open has no fire to carry its
    exit. The adapter raises, and `replay_ticker`, which logs and continues
    past any other evaluation that raises, does not continue past this one:
    the replay stops instead of reporting fires with an exit missing."""
    m = hermetic_monitor()
    captured: list = []
    m.fire_alert = rsm.make_capturing_fire_alert(captured, m).__get__(m, type(m))
    frame = to_monitor_frame(quiet(FULL_DAY, "09:00", "10:30"))
    opened = naive_utc(pd.Timestamp(f"{FULL_DAY} 09:40", tz=ET))
    foreign = m._open_position("SPY", opened.to_pydatetime(), "CALL", 100.0, 100.30, 30,
                               4.0, "weak", 0.25)

    with pytest.raises(rsm.ExitWithoutFire, match="SPY position opened at 2026-11-04 14:40:00"):
        m._persist_exit(foreign, 100.01, 'time_stop', opened + pd.Timedelta(minutes=30))

    scripted_entries(m, {})
    with pytest.raises(rsm.ExitWithoutFire, match="'time_stop' for a SPY position"):
        rsm.replay_ticker(m, "SPY", frame, captured, evaluate_rth_only=True)
    assert captured == []
    # The replay's own state is cleared on the way out, as after any raise.
    assert eco.as_of() is None and m.replay_clock_ts is None


def test_exits_are_stamped_in_the_frame_of_the_bars():
    """Bars stamped naive UTC (the frame `replay_ticker` documents for stored
    bars) give fires and exits stamped naive UTC, at the instants the same
    bars stamped tz-aware UTC give: the monitor's exit, and the session close
    of `eod_close`."""
    bars = quiet(FULL_DAY, "14:30", "16:00")
    entries = {"15:10": "PUT", "15:45": "CALL"}
    aware = synthetic(FULL_DAY, bars, entries)
    naive_frame = to_monitor_frame(bars)
    naive_frame["Time"] = naive_frame["Time"].dt.tz_localize(None)
    naive = replay("SPY", naive_frame, entries)

    assert [(et_minute(f.timestamp), f.exit_reason) for f in aware.fires] == [
        ("15:10", 'time_stop'), ("15:45", 'eod_close')]
    for a, n in zip(aware.fires, naive.fires, strict=True):
        assert a.timestamp.tzinfo is not None and a.exit_ts.tzinfo is not None
        assert n.timestamp.tzinfo is None and n.exit_ts.tzinfo is None
        assert n.timestamp == naive_utc(a.timestamp)
        assert n.exit_ts == naive_utc(a.exit_ts)
        assert (n.exit_reason, n.exit_price, n.exit_return_pct) == (
            a.exit_reason, a.exit_price, a.exit_return_pct)
        assert (n.price_at_signal, n.target_price, n.time_stop_minutes) == (
            a.price_at_signal, a.target_price, a.time_stop_minutes)
    assert naive.fires[1].exit_ts == naive_utc(pd.Timestamp(session_close(FULL_DAY)))


# ── the end of a session ────────────────────────────────────────────────


def test_a_position_open_after_the_last_evaluated_bar_closes_at_the_session_close():
    run = close_session()
    stopped, call, put = run.fire_at("15:29"), run.fire_at("15:45"), run.fire_at("15:50")
    # 30 minutes after 15:29 is the last evaluated bar: the monitor's own exit.
    assert (stopped.exit_reason, et_minute(stopped.exit_ts)) == ('time_stop', "15:59")
    last_close = run.close_at(pd.Timestamp(f"{FULL_DAY} 15:59", tz=ET).tz_convert("UTC"))
    close = pd.Timestamp(session_close(FULL_DAY))
    for f in (call, put):
        assert f.exit_reason == 'eod_close'
        assert f.exit_ts == close and et_minute(f.exit_ts) == "16:00"
        assert f.exit_price == last_close
        assert f.exit_return_pct == signal_exits.exit_return_pct(
            f.direction, f.price_at_signal, last_close)
        assert f.exit_unresolved is None
    # The rule is the shared one.
    assert signal_exits.eod_close(
        pd.Timestamp(f"{FULL_DAY} 15:59", tz=ET).tz_convert("UTC"), last_close, close
    ) == (close, last_close)
    # The end-of-session close is not the monitor's exit: its running P&L
    # holds the one exit it decided, and no position is left behind.
    assert run.monitor.daily_pnl['SPY'] == pytest.approx(
        stopped.exit_return_pct / 100.0 * stopped.position_size)
    assert not run.monitor.active_positions.get('SPY')


def test_a_position_is_left_unresolved_when_the_bars_stop_early():
    """The last bar is 15:50, ten minutes before the close: `eod_close`
    returns None, and the fire says why it has no exit."""
    run = close_session(last_bar="15:51")
    stopped, call, put = run.fire_at("15:29"), run.fire_at("15:45"), run.fire_at("15:50")
    for f in (stopped, call, put):
        assert (f.exit_ts, f.exit_reason, f.exit_price, f.exit_return_pct) == (None,) * 4
        assert f.exit_unresolved == 'bars_stop_early'
    assert not run.monitor.active_positions.get('SPY')


def test_bars_that_reach_the_last_five_minutes_still_price_the_close():
    run = close_session(last_bar="15:56")            # last bar 15:55
    call = run.fire_at("15:45")
    assert call.exit_reason == 'eod_close' and et_minute(call.exit_ts) == "16:00"
    assert call.exit_price == run.close_at(pd.Timestamp(f"{FULL_DAY} 15:55", tz=ET).tz_convert("UTC"))


def test_a_session_ends_between_finalize_session_and_the_reset_at_a_rollover():
    """Two sessions through one monitor: the first session's open position is
    closed at its own close, after `finalize_session` and before
    `reset_session_state` clears the positions."""
    day1, day2 = FULL_DAY, "2026-11-05"
    bars = pd.concat([quiet(day1, "15:00", "16:00"), quiet(day2, "15:00", "16:00", price=101.0)],
                     ignore_index=True)
    m = hermetic_monitor()
    order = []
    finalize, reset = m.finalize_session, m.reset_session_state

    def _finalize(ticker, clock):
        order.append(('finalize', len(m.active_positions.get(ticker) or [])))
        return finalize(ticker, clock)

    def _reset(ticker):
        order.append(('reset', len(m.active_positions.get(ticker) or [])))
        return reset(ticker)
    m.finalize_session, m.reset_session_state = _finalize, _reset

    run = synthetic(day1, bars, {"15:45": "CALL"}, monitor=m)
    first, second = run.fires
    assert first.timestamp.tz_convert(ET).date() == date(2026, 11, 4)
    assert second.timestamp.tz_convert(ET).date() == date(2026, 11, 5)
    for f, day in ((first, day1), (second, day2)):
        assert f.exit_reason == 'eod_close'
        assert f.exit_ts == pd.Timestamp(session_close(day))
        assert f.exit_price == run.close_at(pd.Timestamp(f"{day} 15:59", tz=ET).tz_convert("UTC"))
    # Day 1: open at finalize, closed and gone before the reset. Day 2: open
    # at the last finalize.
    assert order == [('finalize', 1), ('reset', 0), ('finalize', 1)]
    assert not m.active_positions.get('SPY')


# ── the fires are main's ────────────────────────────────────────────────


def _fire_key(f):
    return (f.ticker, f.timestamp, f.direction, f.base_score, f.total_score)


def test_the_fires_are_those_of_a_replay_that_registers_no_position(stored):
    """`_open_position` as a no-op is the replay on main: fires, an empty
    position list, an exit check that returns at its first line."""
    for ticker, run in stored.items():
        without = replay_stored(ticker, register=False)
        assert [_fire_key(f) for f in run.fires] == [_fire_key(f) for f in without.fires], ticker
        assert without.decisions == []
        assert all(f.exit_reason is None and f.position is None for f in without.fires)
    for build in (time_stop_session, target_session, close_session, half_day_session):
        run = build()
        entries = {et_minute(f.timestamp): (f.direction, f.base_score) for f in run.fires}
        day = str(run.fires[0].timestamp.tz_convert(ET).date())
        without = replay("SPY", run.frame, entries, register=False)
        assert [_fire_key(f) for f in run.fires] == [_fire_key(f) for f in without.fires], day


# ── overrides as of the session ─────────────────────────────────────────


OVERRIDE_ROWS = ({
    'calibration_date': date(2026, 5, 8), 'call_target': 0.00184, 'put_target': 0.00202,
    'call_stop': None, 'put_stop': None, 'call_time_stop': 25, 'put_time_stop': 25,
    'consecutive_periods': None, 'disabled_conditions': None, 'disabled_directions': None,
    'blue_sky_atr_offset': None, 'notes': 'test row',
},)


@pytest.fixture
def override_rows(monkeypatch):
    """The only override rows are dated 2026-05-08, as in production: in force
    on 2026-10-15 and past the 180 day limit on 2026-11-10."""
    eco._overrides_as_of.cache_clear()
    monkeypatch.setattr(eco, "_ticker_rows", lambda ticker: OVERRIDE_ROWS)
    yield
    eco._overrides_as_of.cache_clear()


def test_the_overrides_are_read_as_of_each_sessions_eastern_date(override_rows):
    october, november = "2026-10-15", "2026-11-10"
    bars = pd.concat([quiet(october, "15:00", "16:00"), quiet(november, "15:00", "16:00")],
                     ignore_index=True)
    m = hermetic_monitor()
    seen = []
    evaluate = m.evaluate_ticker
    m.evaluate_ticker = lambda t: (seen.append((m._now(signal_monitor_module._ET).date(), eco.as_of())),
                                   evaluate(t))[1]
    run = synthetic(october, bars, {"15:40": "CALL", "15:45": "PUT"}, monitor=m)

    assert {clock_day for clock_day, _ in seen} == {date(2026, 10, 15), date(2026, 11, 10)}
    assert all(clock_day == as_of for clock_day, as_of in seen)
    assert eco.as_of() is None                           # cleared when the replay ends

    oct_call, oct_put, nov_call, nov_put = run.fires
    assert oct_call.target_price == oct_call.price_at_signal * (1 + 0.00184)
    assert oct_put.target_price == oct_put.price_at_signal * (1 - 0.00202)
    assert (oct_call.time_stop_minutes, oct_put.time_stop_minutes) == (25, 25)
    assert nov_call.target_price == nov_call.price_at_signal * (1 + 0.0030)
    assert nov_put.target_price == nov_put.price_at_signal * (1 - 0.0038)
    assert (nov_call.time_stop_minutes, nov_put.time_stop_minutes) == (30, 35)


def test_the_as_of_date_is_cleared_when_the_replay_raises(override_rows):
    m = hermetic_monitor()
    seen = []
    update = m.update_window

    def _fails_on_the_third_bar(ticker, bar):
        seen.append(eco.as_of())
        if len(seen) == 3:
            raise RuntimeError("the window refused a bar")
        update(ticker, bar)
    m.update_window = _fails_on_the_third_bar

    with pytest.raises(RuntimeError, match="the window refused a bar"):
        rsm.replay_ticker(m, "SPY", to_monitor_frame(quiet("2026-10-15", "15:00", "15:10")), [])
    assert seen == [date(2026, 10, 15)] * 3
    assert eco.as_of() is None
    assert m.replay_clock_ts is None


def test_an_empty_replay_sets_no_as_of_date():
    assert rsm.replay_ticker(hermetic_monitor(), "SPY", pd.DataFrame(), []) == (0, 0)
    assert eco.as_of() is None


# ── the fire record ─────────────────────────────────────────────────────


def test_the_fire_record_serialises_its_entry_terms_and_exit():
    run = close_session(last_bar="15:56")
    stopped, call = run.fire_at("15:29"), run.fire_at("15:45")
    d = json.loads(json.dumps(call.to_dict()))
    assert d["price_at_signal"] == call.price_at_signal
    assert d["target_price"] == call.target_price
    assert d["time_stop_minutes"] == 30
    assert d["position_size"] == call.position_size and d["strength"] == call.strength
    assert d["exit_reason"] == 'eod_close' and d["exit_unresolved"] is None
    assert pd.Timestamp(d["exit_ts"]) == call.exit_ts
    assert d["exit_price"] == call.exit_price and d["exit_return_pct"] == call.exit_return_pct
    assert "position" not in d
    assert stopped.exit_reason == 'eod_close'
    early = close_session(last_bar="15:51").fire_at("15:45")
    unresolved = json.loads(json.dumps(early.to_dict()))
    assert unresolved["exit_unresolved"] == 'bars_stop_early'
    assert [unresolved[k] for k in ("exit_ts", "exit_reason", "exit_price", "exit_return_pct")] == [None] * 4


# ── the replay's exit is the EOD resolver's ─────────────────────────────


class DayLoader:
    """`DataLoader.load_intraday` for one stored day: the bars as naive
    Eastern wall clock, which `EODResolver._load_day` then shapes itself."""

    def __init__(self, bars: pd.DataFrame):
        self.bars = bars
        self.calls: list = []

    def load_intraday(self, ticker, start_date=None, end_date=None, **kwargs):
        self.calls.append((ticker, start_date, end_date))
        eastern = pd.DatetimeIndex(self.bars["ts"]).tz_convert(ET).tz_localize(None)
        out = pd.DataFrame({
            'Open': self.bars["open"].to_numpy(dtype=float),
            'High': self.bars["high"].to_numpy(dtype=float),
            'Low': self.bars["low"].to_numpy(dtype=float),
            'Close': self.bars["close"].to_numpy(dtype=float),
            'Volume': self.bars["volume"].to_numpy(),
        }, index=eastern.rename('Time'))
        out['Time'] = out.index
        return out


def _lower(frame: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({"ts": frame["Time"], "open": frame["Open"], "high": frame["High"],
                         "low": frame["Low"], "close": frame["Close"], "volume": frame["Volume"]})


def exit_differences(run: Replayed, day: str, day_bars: pd.DataFrame) -> dict:
    """Per fire whose replayed exit is not `EODResolver.resolve_one`'s for the
    same row on the same day's bars: the cause. Empty when they all agree."""
    resolver = EODResolver()
    resolver.loader = DayLoader(day_bars)
    close = naive_utc(session_close(day))
    half_day = close < naive_utc(pd.Timestamp(f"{day} 16:00", tz=ET))
    rsi_col = resolver.indicator_cfg.rsi_col
    out = {}
    for f in run.fires:
        row = pd.Series({
            'ticker': f.ticker, 'alert_ts': naive_utc(f.timestamp).to_pydatetime(),
            'alert_date': date.fromisoformat(day), 'direction': f.direction,
            'price_at_signal': f.price_at_signal, 'target_price': f.target_price,
            'time_stop_minutes': f.time_stop_minutes,
        })
        resolved = resolver.resolve_one(row)
        want = None if resolved is None else (
            resolved['exit_reason'], pd.Timestamp(resolved['exit_ts']),
            resolved['exit_price'], resolved['exit_return_pct'])
        got = None if f.exit_reason is None else (
            f.exit_reason, naive_utc(f.exit_ts), f.exit_price, f.exit_return_pct)
        if got == want:
            continue
        fired = naive_utc(f.timestamp)
        if half_day and (fired >= close or (got is not None and got[1] > close)):
            cause = 'after_half_day_close'
        else:
            cause = f"other: replay {got} resolver {want}"
            if 'rsi_extreme' in ((got or ('',))[0], (want or ('',))[0]):
                at = (got if got and got[0] == 'rsi_extreme' else want)[1]
                seen = [args[2] for clock, args, _ in run.decisions
                        if naive_utc(clock) == at and args[4] == f.target_price]
                frame = resolver._load_day(f.ticker, date.fromisoformat(day))
                cause += f"; RSI at {at}: monitor {seen}, resolver {frame[rsi_col].get(at)}"
        out[(et_minute(f.timestamp), f.direction)] = cause
    assert len(resolver.loader.calls) <= 1          # one load of the day, as in a run
    return out


def test_replay_exits_equal_the_eod_resolver(sessions, stored):
    # Full sessions: zero differences. The stored sessions hand the resolver
    # the whole stored day (04:00 to 20:00 ET) and the replay the live
    # window's scope of it, as each reads production.
    compared = 0
    for name, (day, run) in sessions.items():
        day_bars = stored_bars(run.ticker) if name.startswith("stored") else _lower(run.frame)
        assert exit_differences(run, day, day_bars) == {}, name
        compared += len(run.fires)
    assert compared >= 3 + 12
    reasons = {f.exit_reason for _, run in sessions.values() for f in run.fires}
    assert {'target_hit', 'time_stop', 'rsi_extreme', 'eod_close', None} <= reasons

    # A half day. The live monitor keeps evaluating after the 13:00 ET close
    # (issue #2166) and the resolver's session ends there, so they differ on
    # exactly the fires and exits after it, and on nothing else.
    half = half_day_session()
    before, across, after, late = (half.fire_at(t) for t in ("12:15", "12:45", "13:10", "13:40"))
    assert (before.exit_reason, et_minute(before.exit_ts)) == ('time_stop', "12:45")
    assert (across.exit_reason, et_minute(across.exit_ts)) == ('time_stop', "13:15")
    assert (after.exit_reason, et_minute(after.exit_ts)) == ('time_stop', "13:45")
    assert (late.exit_reason, late.exit_unresolved) == (None, 'fired_after_session_close')
    assert exit_differences(half, HALF_DAY, _lower(half.frame)) == {
        ("12:45", "CALL"): 'after_half_day_close',     # exit after the close; the resolver closes it at 13:00
        ("13:10", "PUT"): 'after_half_day_close',      # fired after the close; the resolver resolves nothing
    }


def test_a_half_day_position_open_when_the_bars_end_closes_at_the_half_day_close():
    """Fired before 13:00 and still open at the last evaluated bar: closed at
    the session's own close, priced at the last bar before it, as the nightly
    resolver closes it."""
    run = synthetic(HALF_DAY, quiet(HALF_DAY, "11:30", "13:11"), {"12:50": "CALL"})
    (f,) = run.fires
    assert f.exit_reason == 'eod_close'
    assert f.exit_ts == pd.Timestamp(session_close(HALF_DAY)) and et_minute(f.exit_ts) == "13:00"
    assert f.exit_price == run.close_at(pd.Timestamp(f"{HALF_DAY} 12:59", tz=ET).tz_convert("UTC"))
    assert exit_differences(run, HALF_DAY, _lower(run.frame)) == {}


# ── order across tickers ────────────────────────────────────────────────


def _main_reads(monkeypatch):
    """`main` with its bar read recorded (empty frames) and an engine object
    that is handed over, never used."""
    loads: list = []
    monkeypatch.setattr(database, "get_engine", lambda: object())
    monkeypatch.setattr(rsm, "load_intraday_for_replay",
                        lambda engine, ticker, start, end: (loads.append(ticker), pd.DataFrame())[1])
    return loads


def test_replay_refuses_a_watchlist_the_portfolio_ceiling_can_bind(monkeypatch, capsys):
    """The replay runs one ticker's bars, then the next. The one bound that
    looks across tickers is `emergency_max_portfolio_gross`; while tickers
    times the daily cap times the largest size cannot exceed it, ticker order
    gives the fires time order gives. When it can, the replay does not start."""
    loads = _main_reads(monkeypatch)

    # The shipped configuration: 3 tickers x 5 fires x 1.00 against 15.0 runs.
    assert rsm.main(["--date", STORED_DAY, "--tickers", "SPY,QQQ,IWM"]) == 0
    assert loads == ["SPY", "QQQ", "IWM"]

    # A fourth ticker: 4 x 5 x 1.00 = 20.00 can exceed 15.0.
    loads.clear()
    with pytest.raises(SystemExit) as refused:
        rsm.main(["--date", STORED_DAY, "--tickers", "SPY,QQQ,IWM,DIA"])
    assert refused.value.code not in (0, None)
    message = str(refused.value.code)
    assert "4 tickers" in message and "5" in message and "1.00" in message and "15.0" in message
    assert "20.00" in message
    assert loads == [], "a bar was loaded before the replay refused"

    # The same three tickers under a larger size: 3 x 5 x 1.25 = 18.75.
    monkeypatch.setattr(production_monitor_class(), "max_position_size", lambda self: 1.25)
    with pytest.raises(SystemExit) as refused:
        rsm.main(["--date", STORED_DAY, "--tickers", "SPY,QQQ,IWM"])
    assert "3 tickers" in str(refused.value.code) and "1.25" in str(refused.value.code)
    assert loads == []
    capsys.readouterr()
