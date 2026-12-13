"""The level study's ten-minute command (FEAT-STRAT-001): the same trade read
at the fill bar and ten bars later.

Usage::

    python -m scripts.analysis.level_study.ten_minute --trades <dir>/trades.csv --bars-dir <dir> \\
        --touch {raw,touch-extremes-v1} --out <dir>

Inputs
------
``--trades``: the ledger the trades command wrote. Its traded rows are read;
it must hold the t1-or-loss-v1 and hold-v1 columns (``t1_or_loss_r``,
``hold_max_rung``) and its ``touch_source`` must be ``--touch``: a ledger
built on one touch source is not read on another. ``--bars-dir``: the
``<SYMBOL>-YYYY-MM.parquet`` one-minute bars the ledger was built from, with
``volume``. A traded row whose fill bar is not in the bars, or opens at
another price than the ledger's fill, stops the run. The readings describe a
side's first attempt: a ledger with an ``attempt`` column holding anything
but 1 (a second attempt's row, written under the trades command's
``--reentry``) is refused by name. A ledger without the column (main's) is
one attempt a side.

Readings
--------
For every traded row with at least BARS regular-session bars after its fill
bar, at bar j (the fill bar, then the fill bar plus BARS), from bars that had
closed before j opened, signed so that positive favours the trade:

- ``dist_left``: (T1 - last close) / ATR;
- ``move_since_entry``: (last close - fill) / ATR, 0 at the fill bar;
- ``last5``: the close's change over the last five bars / ATR;
- ``ema9_20``: ``lib.indicators.calculate_ema`` 9 minus 20 over the day's
  premarket closes followed by the session's closes, / ATR;
- ``rsi14``: ``lib.indicators.calculate_rsi`` 14 over the same closes, 100
  minus it for a PUT;
- ``relvol5``: the last five bars' volume over the sum of
  ``lib.indicators.minute_of_day_volume_baseline`` at those five minutes,
  the baseline built from the BASELINE_SESSIONS sessions before the day that
  the bars hold (the count is on the row as ``baseline_sessions``);
- ``vwap_dist``: (last close - ``lib.indicators.calculate_vwap`` of the
  session so far) / ATR.

A reading whose inputs are short is NaN, never 0 or 50 (CLAUDE.md 3.7): no
close six bars back, fewer than 20 closes for the EMA spread, fewer than 15
for the RSI or closes that never changed (``calculate_rsi`` returns its 50
fill there), fewer than BASELINE_SESSIONS prior sessions or a minute the
baseline does not hold. Indicators read the stored closes, highs, lows and
volumes; only the touch decisions read the touch values.

``resolved_by_10``: T1 or the stop touched, on touch values, in the BARS bars
from the fill bar (the stop first on a bar that touches both). Such a row is
written and counted, and is in no statistic.

Summary
-------
Over the rows still open at ten minutes only: the correlation of each
reading with the eventual T1 hit (hold-v1's ``max_rung`` at 1 or more, the
aggregate command's definition) at both bars for 2017-2022 and 2023-2026; a
walk-forward standardised logistic regression (C 1.0, trained on 2017-2022,
scored on 2023-2026) for five feature sets, with AUC and Brier score and the
AUC gain from the indicators at ten minutes with a seeded bootstrap interval;
and the warning rule, fixed before any run: warned when at the ten-minute bar
``ema9_20`` is below zero and ``rsi14`` below 50, its exit the open of that
bar, against holding to T1, the stop or the close (t1-or-loss-v1's R).

No exit rule ships from this command whatever it prints. No costs, no
slippage: R only. Outputs: ``readings.csv``, ``summary.json``,
``ten_minute.txt`` and ``manifest.json``; an unavailable figure is null in
the JSON and NaN in the text, never a zero.
"""
from __future__ import annotations

import argparse
import math
import sys
import time
from datetime import date, time as clock_time
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from lib import playbook_rules as rules
from lib.eastern_time import ET, eastern_bounds_utc, previous_session, session_close
from lib.indicators import calculate_ema, calculate_rsi, calculate_vwap, minute_of_day_volume_baseline
from scripts.analysis.level_study import aggregate, trades
from scripts.analysis.level_study.maps import git_state
from scripts.analysis.level_study.study_common import (
    ALL_SYMBOLS, ALL_YEARS, TOUCH_SOURCES, mean_se, period_mask, rate, touch_values, write_json, write_manifest,
)

MODULE = "scripts.analysis.level_study.ten_minute"

# The record's values and this spec's, fixed before any run.
BARS = 10
EMA_FAST, EMA_SLOW, RSI_PERIOD = 9, 20, 14
RELVOL_BARS = 5
LAST_BARS = 5
BASELINE_SESSIONS = 20
BASELINE_SEARCH_SESSIONS = 45       # how far back the prior sessions are looked for
HISTORY_MONTHS = 2                  # bars read before a trade's month, for the baseline
WARN_EMA_BELOW = 0.0
WARN_RSI_BELOW = 50.0
MODEL_C = 1.0
BOOTSTRAP_DRAWS = 2000
BOOTSTRAP_SEED = 20261130
MIN_WARNED = 30

READINGS = ("dist_left", "move_since_entry", "last5", "ema9_20", "rsi14", "relvol5", "vwap_dist")
INDICATORS = ("ema9_20", "rsi14", "relvol5", "vwap_dist")
AT_ENTRY, AT_TEN = "entry", "ten"
MOMENTS = (AT_ENTRY, AT_TEN)

TRAIN = ("2017-2022", 2017, 2022)
TEST = ("2023-2026", 2023, 2026)
CORRELATION_PERIODS = (TRAIN, TEST)
REACH_PERIODS = (TRAIN, TEST, (ALL_YEARS, None, None))
WARNING_PERIODS = (TRAIN, ("2023-2025", 2023, 2025), ("2026", 2026, 2026), (ALL_YEARS, None, None))
DECISION_PERIODS = ("2017-2022", "2023-2025", "2026")
MIN_WARNED_IN = ("2023-2025", "2026")

GEOMETRY_SET = "geometry at ten minutes"
FULL_SET = "geometry and indicators at ten minutes"
FEATURE_SETS = {
    "geometry at entry": ["dist_left_entry", "risk_atr", "entry_min"],
    "geometry and indicators at entry": ["dist_left_entry", "risk_atr", "entry_min",
                                         *[f"{name}_{AT_ENTRY}" for name in INDICATORS]],
    GEOMETRY_SET: ["dist_left_ten", "move_since_entry_ten", "last5_ten", "risk_atr", "entry_min"],
    FULL_SET: ["dist_left_ten", "move_since_entry_ten", "last5_ten", "risk_atr", "entry_min",
               *[f"{name}_{AT_TEN}" for name in INDICATORS]],
    "indicators alone at ten minutes": [f"{name}_{AT_TEN}" for name in INDICATORS],
}

MET, NOT_MET, NOT_EVALUABLE = "met", "not met", "not evaluable"

LEDGER_COLUMNS = ("symbol", "day", "side", "atr", "entry_min", "fill", "stop", "T1", "risk_atr", "touch_source",
                  "t1_or_loss_r", "hold_max_rung")
BAR_COLUMNS = ("ts", "open", "high", "low", "close", "volume")
SESSION_OPEN = clock_time(9, 30)
PRICE_TOLERANCE = 1e-6

READING_COLUMNS = [f"{name}_{moment}" for moment in MOMENTS for name in READINGS]
ROW_COLUMNS = [
    "symbol", "day", "year", "side", "atr", "entry_min", "fill_bar", "fill", "stop", "T1", "risk_atr",
    "touch_source", "touch_flagged", "baseline_sessions", "resolved_by_10", "resolved_reason", "t1_by_10",
    "stop_by_10", "t1_hit", "t1_or_loss_r", "warning_exit_r", *READING_COLUMNS, "warned",
]


# ─── Bars ─────────────────────────────────────────────────────────────────

def read_volume_bars(bars_dir: Path, symbol: str, months: set[str]) -> tuple[pd.DataFrame, list[Path]]:
    """The stored bars of *symbol* for the YYYY-MM *months* the directory
    holds, with volume, ts ascending in UTC, and the files read."""
    files = [f for f in trades.bars_files(bars_dir, symbol) if f.stem[len(symbol) + 1:] in months]
    if not files:
        raise FileNotFoundError(f"no {symbol} bars for months {sorted(months)} under {bars_dir}")
    frames = []
    for file in files:
        frame = pd.read_parquet(file)
        missing = [c for c in BAR_COLUMNS if c not in frame.columns]
        if missing:
            raise ValueError(f"{file}: bars lack columns {missing}")
        frame = frame[list(BAR_COLUMNS)].copy()
        ts = pd.to_datetime(frame["ts"])
        if ts.dt.tz is None:
            raise ValueError(f"{file}: ts must be tz-aware (UTC)")
        frame["ts"] = ts.dt.tz_convert("UTC")
        for name in BAR_COLUMNS[1:]:
            if frame[name].isna().any():
                raise ValueError(f"{file}: {name} is NaN in the bar at {frame.loc[frame[name].isna(), 'ts'].iloc[0]}")
        frames.append(frame)
    bars = pd.concat(frames, ignore_index=True).sort_values("ts", kind="stable").reset_index(drop=True)
    return bars, files


class SymbolBars:
    """One symbol's bars, sliced by Eastern session without a pass per day."""

    def __init__(self, bars: pd.DataFrame):
        self._bars = bars
        self._index = pd.DatetimeIndex(bars["ts"])
        self._sessions: dict[date, pd.DataFrame] = {}
        self.first_day = self._index[0].tz_convert(ET).date() if len(bars) else None

    def _between(self, start, end) -> pd.DataFrame:
        lo = self._index.searchsorted(pd.Timestamp(start), side="left")
        hi = self._index.searchsorted(pd.Timestamp(end), side="left")
        return self._bars.iloc[lo:hi].reset_index(drop=True)

    def session(self, day: date) -> pd.DataFrame:
        """The regular-session bars of *day*: 09:30 ET to the exchange's close."""
        if day not in self._sessions:
            start, _ = eastern_bounds_utc(day, SESSION_OPEN, SESSION_OPEN)
            self._sessions[day] = self._between(start, session_close(day))
        return self._sessions[day]

    def premarket_closes(self, day: date) -> np.ndarray:
        """The closes of *day*'s bars before 09:30 ET."""
        start, end = eastern_bounds_utc(day, clock_time(0, 0), SESSION_OPEN)
        return self._between(start, end)["close"].to_numpy(dtype=float)

    def prior_sessions(self, day: date) -> list[pd.DataFrame]:
        """The last BASELINE_SESSIONS sessions before *day* that hold a bar,
        nearest first; fewer when the bars do not hold that many."""
        found: list[pd.DataFrame] = []
        current = day
        for _ in range(BASELINE_SEARCH_SESSIONS):
            current = previous_session(current)
            if self.first_day is None or current < self.first_day:
                break
            session = self.session(current)
            if len(session):
                found.append(session)
                if len(found) == BASELINE_SESSIONS:
                    break
        return found


def volume_baseline(prior: list[pd.DataFrame]) -> Optional[dict]:
    """``minute_of_day_volume_baseline`` over the prior sessions' regular
    bars (Eastern minute of day to median volume); None, and so no relative
    volume, with fewer than BASELINE_SESSIONS of them."""
    if len(prior) < BASELINE_SESSIONS:
        return None
    bars = pd.concat(prior, ignore_index=True)
    return minute_of_day_volume_baseline(bars["ts"].dt.tz_convert(ET), bars["volume"])


# ─── One trade ────────────────────────────────────────────────────────────

class Session:
    """A trade day's regular-session arrays, its premarket closes and its baseline."""

    def __init__(self, bars: pd.DataFrame, premarket: np.ndarray, baseline: Optional[dict],
                 baseline_sessions: int, touch: str):
        touched, self.flagged, self.unjudged = touch_values(bars, touch)
        local = bars["ts"].dt.tz_convert(ET)
        self.minute_of_day = (local.dt.hour * 60 + local.dt.minute).to_numpy(dtype=int)
        self.minute = self.minute_of_day - rules.SESSION_OPEN_MINUTE
        self.open = bars["open"].to_numpy(dtype=float)
        self.high = bars["high"].to_numpy(dtype=float)
        self.low = bars["low"].to_numpy(dtype=float)
        self.close = bars["close"].to_numpy(dtype=float)
        self.volume = bars["volume"].to_numpy(dtype=float)
        self.touch_high = touched["touch_high"].to_numpy(dtype=float)
        self.touch_low = touched["touch_low"].to_numpy(dtype=float)
        self.day_key = pd.Series(local.dt.strftime("%Y-%m-%d"))
        self.premarket = premarket
        self.baseline = baseline
        self.baseline_sessions = baseline_sessions

    def __len__(self) -> int:
        return len(self.close)


def readings_at(session: Session, j: int, *, sign: int, fill_bar: int, fill: float, t1: float,
                atr: float) -> dict:
    """The seven readings at bar *j*, from bars closed before it."""
    out = dict.fromkeys(READINGS, math.nan)
    if j < 1:
        return out          # no regular-session bar has closed
    close = session.close
    last = close[j - 1]
    out["dist_left"] = sign * (t1 - last) / atr
    out["move_since_entry"] = sign * (last - fill) / atr if j > fill_bar else 0.0
    if j > LAST_BARS:
        out["last5"] = sign * (last - close[j - 1 - LAST_BARS]) / atr
    closes = pd.Series(np.concatenate([session.premarket, close[:j]]))
    # calculate_ema is NaN until its period of closes exists, so a short input is NaN here too.
    out["ema9_20"] = sign * (calculate_ema(closes, EMA_FAST).iloc[-1] - calculate_ema(closes, EMA_SLOW).iloc[-1]) / atr
    # calculate_rsi answers on any length, and fills the 0/0 of closes that never changed with 50:
    # 14 changes need 15 closes, and at least one of them has to be a change.
    if len(closes) > RSI_PERIOD and np.ptp(closes.to_numpy()) > 0:
        rsi = float(calculate_rsi(closes, RSI_PERIOD).iloc[-1])
        out["rsi14"] = rsi if sign == 1 else 100.0 - rsi
    if j >= RELVOL_BARS and session.baseline is not None:
        window = slice(j - RELVOL_BARS, j)
        reference = [session.baseline.get(int(m)) for m in session.minute_of_day[window]]
        if all(r is not None and math.isfinite(r) for r in reference) and sum(reference) > 0:
            out["relvol5"] = float(session.volume[window].sum()) / sum(reference)
    so_far = slice(0, j)
    vwap = calculate_vwap(pd.Series(session.high[so_far]), pd.Series(session.low[so_far]),
                          pd.Series(close[so_far]), pd.Series(session.volume[so_far]),
                          session.day_key.iloc[so_far].reset_index(drop=True))
    out["vwap_dist"] = sign * (last - float(vwap.iloc[-1])) / atr
    return out


def read_trade(row, session: Session) -> Optional[dict]:
    """One readings row for a traded ledger row; None when fewer than BARS
    regular-session bars follow its fill bar."""
    where = f"{row.symbol} {row.day} {row.side}"
    sign = rules.direction_sign(row.side)
    fill, stop, t1, atr = float(row.fill), float(row.stop), float(row.T1), float(row.atr)
    if not all(math.isfinite(v) for v in (fill, stop, t1, atr, float(row.entry_min))) or atr <= 0:
        raise ValueError(f"{where}: a traded row needs a finite fill, stop, T1, entry_min and a positive atr")
    at = np.flatnonzero(session.minute == int(row.entry_min))
    if len(at) != 1:
        raise ValueError(f"{where}: no bar at the ledger's fill minute {int(row.entry_min)} in the bars")
    fill_bar = int(at[0])
    if abs(session.open[fill_bar] - fill) > PRICE_TOLERANCE:
        raise ValueError(f"{where}: the ledger's fill {fill} is not the open of its fill bar "
                         f"({session.open[fill_bar]}): these are not the bars the ledger was built from")
    risk = sign * (fill - stop)
    if risk <= 0:
        raise ValueError(f"{where}: the fill is at or beyond the stop")
    ten = fill_bar + BARS
    if ten >= len(session):
        return None
    window = slice(fill_bar, ten)
    favourable = session.touch_high[window] if sign == 1 else session.touch_low[window]
    adverse = session.touch_low[window] if sign == 1 else session.touch_high[window]
    t1_bars = np.flatnonzero(sign * (favourable - t1) >= 0)
    stop_bars = np.flatnonzero(sign * (adverse - stop) <= 0)
    reason = ""
    if len(stop_bars) and (not len(t1_bars) or stop_bars[0] <= t1_bars[0]):
        reason = "stop"
    elif len(t1_bars):
        reason = "T1"
    out = {
        "symbol": row.symbol, "day": row.day, "year": int(str(row.day)[:4]), "side": row.side, "atr": atr,
        "entry_min": int(row.entry_min), "fill_bar": fill_bar, "fill": fill, "stop": stop, "T1": t1,
        "risk_atr": float(row.risk_atr), "touch_source": row.touch_source, "touch_flagged": session.flagged,
        "baseline_sessions": session.baseline_sessions,
        "resolved_by_10": bool(reason), "resolved_reason": reason,
        "t1_by_10": bool(len(t1_bars)), "stop_by_10": bool(len(stop_bars)),
        "t1_hit": bool(float(row.hold_max_rung) >= 1), "t1_or_loss_r": float(row.t1_or_loss_r),
        "warning_exit_r": sign * (session.open[ten] - fill) / risk,
    }
    for moment, j in ((AT_ENTRY, fill_bar), (AT_TEN, ten)):
        values = readings_at(session, j, sign=sign, fill_bar=fill_bar, fill=fill, t1=t1, atr=atr)
        out.update({f"{name}_{moment}": values[name] for name in READINGS})
    ema, rsi = out[f"ema9_20_{AT_TEN}"], out[f"rsi14_{AT_TEN}"]
    out["warned"] = bool(ema < WARN_EMA_BELOW and rsi < WARN_RSI_BELOW) if math.isfinite(ema) and math.isfinite(rsi) else None
    return out


# ─── The summary ──────────────────────────────────────────────────────────

def _none(value):
    """A float for the summary: None when it is not finite."""
    if value is None:
        return None
    value = float(value)
    return value if math.isfinite(value) else None


def _correlation(values: np.ndarray, hits: np.ndarray) -> tuple[int, Optional[float]]:
    keep = np.isfinite(values)
    x, y = values[keep], hits[keep].astype(float)
    if len(x) < 3 or np.ptp(x) == 0 or np.ptp(y) == 0:
        return int(len(x)), None        # a constant, or under three rows, has no correlation
    return int(len(x)), float(np.corrcoef(x, y)[0, 1])


def _walk_forward(still_open: pd.DataFrame) -> dict:
    union = sorted({column for columns in FEATURE_SETS.values() for column in columns})
    complete = still_open[np.isfinite(still_open[union].to_numpy(dtype=float)).all(axis=1)]
    train = complete[period_mask(complete["year"], TRAIN[1], TRAIN[2])]
    test = complete[period_mask(complete["year"], TEST[1], TEST[2])]
    y_train = train["t1_hit"].to_numpy(dtype=int)
    y_test = test["t1_hit"].to_numpy(dtype=int)
    out = {
        "model": f"standardised logistic regression, C {MODEL_C}", "train_period": TRAIN[0], "test_period": TEST[0],
        "rows_still_open": int(len(still_open)), "rows_incomplete": int(len(still_open) - len(complete)),
        "train_rows": int(len(train)), "train_t1_hits": int(y_train.sum()),
        "test_rows": int(len(test)), "test_t1_hits": int(y_test.sum()),
    }
    gain = {"auc_gain": None, "interval_95": None, "draws": BOOTSTRAP_DRAWS, "draws_used": 0, "seed": BOOTSTRAP_SEED,
            "of": FULL_SET, "over": GEOMETRY_SET}
    reason = None
    if len(train) == 0:
        reason = f"no still-open row with every feature in {TRAIN[0]}"
    elif len(set(y_train)) < 2:
        reason = f"the {TRAIN[0]} rows hold one outcome only: nothing to fit"
    elif len(test) == 0:
        reason = f"no still-open row with every feature in {TEST[0]}"
    if reason is not None:
        out["status"] = f"{NOT_EVALUABLE}: {reason}"
        out["feature_sets"] = [{"name": name, "features": columns, "auc": None, "brier": None}
                               for name, columns in FEATURE_SETS.items()]
        out["indicator_gain_at_ten"] = gain
        return out
    both = len(set(y_test)) == 2
    out["status"] = "ok" if both else f"AUC {NOT_EVALUABLE}: the {TEST[0]} rows hold one outcome only"
    scores, sets = {}, []
    for name, columns in FEATURE_SETS.items():
        model = make_pipeline(StandardScaler(), LogisticRegression(C=MODEL_C, max_iter=1000))
        model.fit(train[columns].to_numpy(dtype=float), y_train)
        scores[name] = model.predict_proba(test[columns].to_numpy(dtype=float))[:, 1]
        sets.append({"name": name, "features": columns,
                     "auc": float(roc_auc_score(y_test, scores[name])) if both else None,
                     "brier": float(brier_score_loss(y_test, scores[name]))})
    out["feature_sets"] = sets
    if both:
        full, geometry = scores[FULL_SET], scores[GEOMETRY_SET]
        gain["auc_gain"] = float(roc_auc_score(y_test, full) - roc_auc_score(y_test, geometry))
        rng = np.random.default_rng(BOOTSTRAP_SEED)
        draws = []
        for _ in range(BOOTSTRAP_DRAWS):
            pick = rng.integers(0, len(y_test), len(y_test))
            if y_test[pick].min() == y_test[pick].max():
                continue        # a draw of one outcome has no AUC: counted out, not scored
            draws.append(roc_auc_score(y_test[pick], full[pick]) - roc_auc_score(y_test[pick], geometry[pick]))
        gain["draws_used"] = len(draws)
        if draws:
            gain["interval_95"] = [float(np.percentile(draws, 2.5)), float(np.percentile(draws, 97.5))]
    out["indicator_gain_at_ten"] = gain
    return out


def _warning_row(symbol: str, period: str, rows: pd.DataFrame) -> dict:
    ema = rows[f"ema9_20_{AT_TEN}"].to_numpy(dtype=float)
    rsi = rows[f"rsi14_{AT_TEN}"].to_numpy(dtype=float)
    available = np.isfinite(ema) & np.isfinite(rsi)
    read = rows[available]
    warned = (ema[available] < WARN_EMA_BELOW) & (rsi[available] < WARN_RSI_BELOW)
    hold = read["t1_or_loss_r"].to_numpy(dtype=float)
    exit_r = read["warning_exit_r"].to_numpy(dtype=float)
    hit = read["t1_hit"].to_numpy(dtype=bool)
    with_rule = np.where(warned, exit_r, hold)
    _, difference, difference_se = mean_se(with_rule - hold)
    return {
        "symbol": symbol, "period": period, "still_open": int(len(rows)),
        "readings_unavailable": int((~available).sum()), "n": int(len(read)),
        "warned": int(warned.sum()), "unwarned": int((~warned).sum()),
        "hold_r": _none(mean_se(hold)[1]), "warning_exit_r": _none(mean_se(with_rule)[1]),
        "difference": _none(difference), "difference_se": _none(difference_se),
        "t1_reach_warned": _none(rate(hit[warned])), "t1_reach_unwarned": _none(rate(hit[~warned])),
        "warned_hold_r": _none(mean_se(hold[warned])[1]), "warned_exit_r": _none(mean_se(exit_r[warned])[1]),
    }


def _decision(table: list[dict]) -> dict:
    """Design 1's frozen rule for the status line, from the all-ticker rows."""
    by_period = {row["period"]: row for row in table if row["symbol"] == ALL_SYMBOLS}
    numbers = {period: {key: by_period[period][key]
                        for key in ("warned", "unwarned", "t1_reach_warned", "t1_reach_unwarned")}
               for period in DECISION_PERIODS}
    conditions = []
    for period in DECISION_PERIODS:
        read = numbers[period]
        minimum = MIN_WARNED if period in MIN_WARNED_IN else None
        text = f"warned T1 reach is below unwarned in {period}"
        if minimum is not None:
            text += f", with at least {minimum} warned trades"
        if read["t1_reach_warned"] is None or read["t1_reach_unwarned"] is None \
                or (minimum is not None and read["warned"] < minimum):
            result = NOT_EVALUABLE
        else:
            result = MET if read["t1_reach_warned"] < read["t1_reach_unwarned"] else NOT_MET
        conditions.append({"period": period, "text": text, "result": result})
    results = [c["result"] for c in conditions]
    if NOT_EVALUABLE in results:
        result = NOT_EVALUABLE
    else:
        result = MET if all(r == MET for r in results) else NOT_MET
    follows = ("the Phase 3 status line may quote the warned and unwarned T1 reach rates" if result == MET
               else "the Phase 3 status line reports progress toward T1 and the next rung, and no rate")
    return {
        "rule": "the status line may quote the warned and unwarned reach rates only if warned is below "
                "unwarned in 2017-2022, 2023-2025 and 2026, with at least 30 warned trades in each of the "
                "two later periods",
        "thresholds": {"min_warned": MIN_WARNED, "min_warned_in": list(MIN_WARNED_IN)},
        "numbers": numbers, "conditions": conditions, "result": result, "what_follows": follows,
        "no_exit_rule_ships": True,
    }


def summarise(readings: pd.DataFrame, traded_rows: int) -> dict:
    """The summary of a readings table (``readings.csv``, or the rows before
    they are written). The resolved rows are counted; every other figure is
    over the rows with ``resolved_by_10`` false."""
    frame = readings.copy()
    frame["year"] = frame["year"].astype(int)
    frame["resolved_by_10"] = frame["resolved_by_10"].astype(bool)
    frame["t1_hit"] = frame["t1_hit"].astype(bool)
    resolved = frame[frame["resolved_by_10"]]
    still_open = frame[~frame["resolved_by_10"]]
    for column in ("t1_or_loss_r", "warning_exit_r"):
        if not np.isfinite(still_open[column].to_numpy(dtype=float)).all():
            raise ValueError(f"a still-open row has no {column}")
    counts = {
        "traded_rows": int(traded_rows), "read": int(len(frame)), "without_ten_bars": int(traded_rows - len(frame)),
        "resolved_by_10": int(len(resolved)),
        "resolved_t1": int((resolved["resolved_reason"] == "T1").sum()),
        "resolved_stop": int((resolved["resolved_reason"] == "stop").sum()),
        "still_open": int(len(still_open)),
    }
    reach = []
    for label, first, last in REACH_PERIODS:
        rows = still_open[period_mask(still_open["year"], first, last)]
        reach.append({"period": label, "n": int(len(rows)), "t1_reach": _none(rate(rows["t1_hit"]))})
    correlations = []
    for label, first, last in CORRELATION_PERIODS:
        rows = still_open[period_mask(still_open["year"], first, last)]
        hits = rows["t1_hit"].to_numpy(dtype=bool)
        for name in READINGS:
            for moment in MOMENTS:
                n, r = _correlation(rows[f"{name}_{moment}"].to_numpy(dtype=float), hits)
                correlations.append({"period": label, "reading": name, "at": moment, "n": n, "r": r})
    table = []
    for symbol in (ALL_SYMBOLS, *sorted(frame["symbol"].unique())):
        of_symbol = still_open if symbol == ALL_SYMBOLS else still_open[still_open["symbol"] == symbol]
        for label, first, last in WARNING_PERIODS:
            table.append(_warning_row(symbol, label, of_symbol[period_mask(of_symbol["year"], first, last)]))
    return {
        "counts": counts,
        "over": "every figure below is over the rows still open at ten minutes (resolved_by_10 false)",
        "t1_reach_still_open": reach,
        "correlations": correlations,
        "walk_forward": _walk_forward(still_open),
        "warning": {
            "rule": {"ema9_20_ten_below": WARN_EMA_BELOW, "rsi14_ten_below": WARN_RSI_BELOW,
                     "exit": "the open of the ten-minute bar", "hold": "t1-or-loss-v1: T1, the stop or the close"},
            "table": table,
        },
        "decision": _decision(table),
    }


def _shown(value, spec: str = "+.3f") -> str:
    return "NaN" if value is None else format(value, spec)


def render_text(summary: dict) -> str:
    """``ten_minute.txt``: the summary as text. An unavailable figure prints as NaN."""
    counts = summary["counts"]
    lines = [
        "The level study, ten minutes after the fill" + (f" (touch source: {summary['touch']})" if "touch" in summary else ""),
        f"traded rows: {counts['traded_rows']}; read: {counts['read']}; "
        f"fewer than {BARS} bars after the fill bar: {counts['without_ten_bars']}",
        f"resolved by ten minutes: {counts['resolved_by_10']} (T1 {counts['resolved_t1']}, stop {counts['resolved_stop']})",
        f"still open: {counts['still_open']}",
        "Every figure below is over the still-open rows only.",
        "",
        "T1 reach of the still-open rows",
    ]
    for row in summary["t1_reach_still_open"]:
        lines.append(f"  {row['period']:<10} n {row['n']:>5}  reach {_shown(row['t1_reach'], '.3f')}")
    lines += ["", "Correlation of each reading with the eventual T1 hit: at entry, at ten minutes (n)"]
    for period in [p[0] for p in CORRELATION_PERIODS]:
        lines.append(f"  {period}")
        for name in READINGS:
            entry, ten = [next(c for c in summary["correlations"]
                               if (c["period"], c["reading"], c["at"]) == (period, name, moment)) for moment in MOMENTS]
            lines.append(f"    {name:<17} {_shown(entry['r']):>7} ({entry['n']})  {_shown(ten['r']):>7} ({ten['n']})")
    walk = summary["walk_forward"]
    lines += ["", f"Walk-forward, {walk['model']}: trained on {walk['train_period']} "
                  f"({walk['train_rows']} rows, {walk['train_t1_hits']} reached T1), scored on {walk['test_period']} "
                  f"({walk['test_rows']} rows, {walk['test_t1_hits']} reached T1); "
                  f"{walk['rows_incomplete']} still-open rows lack a feature",
              f"  status: {walk['status']}"]
    for feature_set in walk["feature_sets"]:
        lines.append(f"  {feature_set['name']:<40} AUC {_shown(feature_set['auc'], '.3f')}  "
                     f"Brier {_shown(feature_set['brier'], '.4f')}")
    gain = walk["indicator_gain_at_ten"]
    interval = gain["interval_95"]
    lines.append(f"  AUC gain from the indicators at ten minutes: {_shown(gain['auc_gain'])} "
                 f"(95% bootstrap interval {_shown(interval[0] if interval else None)} to "
                 f"{_shown(interval[1] if interval else None)}; {gain['draws_used']} of {gain['draws']} draws, "
                 f"seed {gain['seed']})")
    rule = summary["warning"]["rule"]
    lines += ["", f"Warning rule: at the ten-minute bar, ema9_20 below {rule['ema9_20_ten_below']} and rsi14 below "
                  f"{rule['rsi14_ten_below']}; exit at {rule['exit']}; hold is {rule['hold']}",
              "symbol period      open unavail      n warned   hold R  with exit     diff       se  "
              "reach warned  reach unwarned"]
    for row in summary["warning"]["table"]:
        lines.append(
            f"{row['symbol']:<6} {row['period']:<10} {row['still_open']:>5} {row['readings_unavailable']:>7} "
            f"{row['n']:>6} {row['warned']:>6} {_shown(row['hold_r']):>8} {_shown(row['warning_exit_r']):>10} "
            f"{_shown(row['difference']):>8} {_shown(row['difference_se'], '.3f'):>8} "
            f"{_shown(row['t1_reach_warned'], '.3f'):>13} {_shown(row['t1_reach_unwarned'], '.3f'):>15}")
    decision = summary["decision"]
    lines += ["", f"Decision (no exit rule ships whatever this says): {decision['result']}",
              f"  {decision['rule']}"]
    for condition in decision["conditions"]:
        read = decision["numbers"][condition["period"]]
        lines.append(f"  {condition['period']:<10} warned {read['warned']:>5} reach {_shown(read['t1_reach_warned'], '.3f')}  "
                     f"unwarned {read['unwarned']:>5} reach {_shown(read['t1_reach_unwarned'], '.3f')}  "
                     f"{condition['result']}")
    lines.append(f"  {decision['what_follows']}")
    return "\n".join(lines) + "\n"


# ─── The run ──────────────────────────────────────────────────────────────

def _months_with_history(days) -> set[str]:
    months = set()
    for day in days:
        period = pd.Period(str(day)[:7], freq="M")
        months.update(str(period - back) for back in range(HISTORY_MONTHS + 1))
    return months


def check_first_attempts(ledger: pd.DataFrame, trades_path: Path) -> None:
    """Refuse, by name, a ledger with a row that is not a first attempt. The
    readings are of a side's first ten minutes in its trade; a second
    attempt's row (the trades command's ``--reentry``) is another trade of
    the same side, which this command was not built to read. A ledger with no
    ``attempt`` column is one attempt a side."""
    if "attempt" not in ledger.columns:
        return
    other = ledger[~(ledger["attempt"] == 1)]
    if other.empty:
        return
    found = sorted(set(other["attempt"].astype(str)))
    gates = (sorted(set(other["reentry_rule"].astype(str))) if "reentry_rule" in ledger.columns
             else "no reentry_rule column")
    raise ValueError(f"{trades_path}: the ledger holds {len(other)} row(s) whose attempt is not 1 (attempt "
                     f"{found}, reentry_rule {gates}); the ten-minute readings describe a side's first attempt "
                     "and do not read a ledger written under --reentry with a second attempt in it")


def run(trades_path: Path, bars_dir: Path, touch: str, out_dir: Path, log=None) -> dict:
    if log is None:
        def log(message: str) -> None:
            print(message, file=sys.stderr, flush=True)
    started = time.perf_counter()
    git = git_state()
    ledger = pd.read_csv(trades_path, dtype={"day": str})
    missing = [c for c in LEDGER_COLUMNS if c not in ledger.columns]
    if missing:
        raise ValueError(f"{trades_path}: the ledger lacks {missing}; the ten-minute readings need the "
                         "t1-or-loss-v1 and hold-v1 columns of the trades command")
    check_first_attempts(ledger, trades_path)
    traded = aggregate.traded_rows(ledger)
    sources = sorted(set(traded["touch_source"].astype(str)))
    if sources and sources != [touch]:
        raise ValueError(f"{trades_path}: the ledger was built on touch source {sources}, not --touch {touch!r}")
    input_files = [Path(trades_path)]
    rows: list[dict] = []
    for symbol, group in traded.groupby("symbol", sort=True):
        bars, files = read_volume_bars(bars_dir, symbol, _months_with_history(group["day"]))
        input_files += files
        store = SymbolBars(bars)
        sessions: dict[str, Session] = {}
        for row in group.sort_values(["day", "side"], kind="stable").itertuples(index=False):
            if row.day not in sessions:
                day = date.fromisoformat(row.day)
                session_bars = store.session(day)
                if not len(session_bars):
                    raise ValueError(f"{symbol} {row.day}: a traded row with no regular-session bar under {bars_dir}")
                prior = store.prior_sessions(day)
                sessions[row.day] = Session(session_bars, store.premarket_closes(day), volume_baseline(prior),
                                            len(prior), touch)
            read = read_trade(row, sessions[row.day])
            if read is not None:
                rows.append(read)
        log(f"{symbol}: {len(group)} traded rows, {len(sessions)} sessions")
    readings = pd.DataFrame(rows, columns=ROW_COLUMNS)
    summary = {"touch": touch, **summarise(readings, traded_rows=len(traded))}

    out_dir.mkdir(parents=True, exist_ok=True)
    readings.to_csv(out_dir / "readings.csv", index=False)
    write_json(out_dir / "summary.json", summary)
    text = render_text(summary)
    (out_dir / "ten_minute.txt").write_text(text)
    write_manifest(
        out_dir, command=MODULE,
        arguments={"trades": str(trades_path), "bars_dir": str(bars_dir), "touch": touch},
        git=git, inputs=input_files, outputs=["readings.csv", "summary.json", "ten_minute.txt"],
        extra={"params": {
            "bars": BARS, "ema": [EMA_FAST, EMA_SLOW], "rsi": RSI_PERIOD, "relvol_bars": RELVOL_BARS,
            "baseline_sessions": BASELINE_SESSIONS, "warn_ema_below": WARN_EMA_BELOW,
            "warn_rsi_below": WARN_RSI_BELOW, "model_c": MODEL_C, "bootstrap_draws": BOOTSTRAP_DRAWS,
            "bootstrap_seed": BOOTSTRAP_SEED, "min_warned": MIN_WARNED,
            "train": TRAIN[0], "test": TEST[0], "feature_sets": FEATURE_SETS},
            "counts": summary["counts"]})
    sys.stdout.write(text)
    log(f"wrote {out_dir} in {time.perf_counter() - started:.1f} s")
    return summary


# ─── CLI ──────────────────────────────────────────────────────────────────

def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog=f"python -m {MODULE}", description=__doc__.split("\n\n")[0])
    p.add_argument("--trades", required=True, type=Path, help="trades.csv written by the trades command")
    p.add_argument("--bars-dir", required=True, type=Path, help="directory of <SYMBOL>-YYYY-MM.parquet bars")
    p.add_argument("--touch", required=True, choices=TOUCH_SOURCES)
    p.add_argument("--out", required=True, type=Path, help="output directory")
    return p


def main(argv: Optional[list[str]] = None) -> int:
    args = _parser().parse_args(argv)
    run(args.trades, args.bars_dir, args.touch, args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
