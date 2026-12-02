"""The brief's premarket map for any session, from production code, as a ledger
(FEAT-STRAT-001, docs/superpowers/specs/2026-11-30-feat-strat-001-level-study-maps.md).

    python -m scripts.analysis.level_study.maps --tickers SPY,QQQ,IWM \\
        --start 2017-01-03 --end 2026-11-18 --cutoff 09:25 --out <dir> \\
        [--bars-dir <dir>] [--daily-dir <dir>] [--policy <json>] \\
        [--cutoff recorded --stored <csv>] [--history-start YYYY-MM-DD]

Per NYSE session (lib.eastern_time.session_schedule) and ticker:

1. Calibration: the weekly walk-forward fit, effective at the first session
   of the session's week, on observations strictly before that date, through
   lib.level_calibration (trigger_window, pm_spike, pm_stale_print and
   level_cluster over HistoryCalibrator's frames), policy_seeds for the
   policy_seed keys and lib.strat_levels.policy_wide_param for the
   policy-wide keys. One fit per week, cached.
2. Premarket snapshot: gcp.fetchers.fetch_market_data.premarket_snapshot
   over the session's bars from 04:00 ET to strictly before the declared
   cutoff (09:25 ET by default; with --cutoff recorded, the stored brief
   row's level_basis.premarket.fetched_at, and that row's recorded filter).
3. Map: lib.strat_levels.build_session_levels twice, with the calibrated
   target spacing and with spacing 0.
4. One JSON line per ticker-day, in the builder's own units, no rounding.

Inputs are one-minute bars and daily bars: from market_data_intraday (one
query per ticker and calendar month, placed by lib.eastern_time.place_stored_rows
with inserted_at, as the calibrator's reader) and market_data_daily (one query
per ticker) by default, or from parquet months under --bars-dir (the pinned
export, signed by its manifest) with the daily bars derived from the
regular-session bars by lib.data_loader.DataLoader.aggregate_to_timeframe and
lib.indicators.calculate_atr, or read from --daily-dir. With --bars-dir the
run reads no database. The run writes manifest.json: the git commit (read
when the run starts, with whether tracked files differed from it), command,
cutoff, range, the policy rows and the sha256 of every input file or the
text and row count of every query; a second run over the same inputs is
byte-identical. No clock is written there: timings go to stderr.

This module selects dates, assembles inputs, declares the cutoff and writes
the ledger. No function here computes a level, a trigger, a stop, a target,
an ATR, a premarket extreme or a calibration value (held by AST in
tests/scripts/test_level_study_maps.py::test_production_functions_only).
A session whose inputs are missing is written with the reason on its line,
never with a default (CLAUDE.md 3.7). Every NYSE session of the range gets a
line: `bars.status` is the session's own bars (ok, the reason the run dropped
them, such as the export's not_measured verdict, or no_bars), `bars.premarket`
the premarket selection, `prior_session` the session before it with its bars
status and whether the daily history holds its bar (a stale_daily line is the
builder's daily_data_freshness verdict on that missing bar), and `status` the
builder's status or the reason no map was built: session_bars_unavailable
whenever bars.status is not ok, since no map is built from bars the run does
not keep, so such a line carries no side to trade.
"""
from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import subprocess
import sys
import time as time_module
from dataclasses import dataclass, field
from datetime import date as date_type, datetime, time
from pathlib import Path
from typing import Callable, Dict, List, Optional

import numpy as np
import pandas as pd

from gcp.fetchers.fetch_market_data import premarket_snapshot
from lib.data_loader import DataLoader
from lib.eastern_time import (
    ET_NAME, as_utc_instant, eastern_bounds_utc, intraday_month_window,
    localize_assuming_eastern, place_stored_rows, session_schedule, utc_to_eastern_naive,
)
from lib.indicators import calculate_atr
from lib.level_calibration import SIDES, HistoryCalibrator, policy_seeds, trigger_window
from lib.strat_levels import (
    POLICY_ATR_BASIS, POLICY_SEEDED_KEYS, POLICY_WIDE_KEYS, REFUSED_RULE_VERSION_STATUSES,
    TARGET_SPACING_KEY, LevelParam, LevelParams, build_session_levels, parse_level_basis,
    policy_atr_basis, policy_in_force, policy_wide_param, premarket_snapshot_from_row,
    rule_version_status,
)

QueryFn = Callable[[str, Optional[dict]], pd.DataFrame]

DEFAULT_CUTOFF = '09:25'
RECORDED = 'recorded'
PREMARKET_START = time(4, 0)
RTH_OPEN = time(9, 30)
# The keys the weekly fit measures from history; the rest of the map's
# parameters are policy seeds and policy-wide rows (lib.strat_levels).
FIT_KEYS = ('trigger_window_long_atr', 'trigger_window_short_atr', 'pm_spike_atr',
            'pm_stale_print_atr', 'level_cluster_atr')
LEDGER_SOURCE = 'offline_recalibration'
# bars.status of a session with no bar at all in the inputs (a session
# whose bars were read and dropped carries its own reason instead), and the
# status of every session whose bars.status is not ok: its premarket is not
# read and no map is built from bars the run does not keep.
NO_BARS = 'no_bars'
SESSION_BARS_UNAVAILABLE = 'session_bars_unavailable'

POLICY_SQL = (
    "SELECT param_key, method_id, statistic_q, lookback_sessions, min_sample, extra, "
    "effective_from FROM level_param_policy WHERE effective_from <= :as_of ORDER BY param_key, effective_from"
)
INTRADAY_MONTH_SQL = (
    "SELECT ts, open, high, low, close, volume, inserted_at FROM market_data_intraday "
    "WHERE ticker = :ticker AND interval = '1min' AND ts >= :start AND ts < :end ORDER BY ts"
)
DAILY_SQL = (
    "SELECT date, open, high, low, close, volume, atr_14, atr_5 FROM market_data_daily "
    "WHERE ticker = :ticker AND date >= :start AND date <= :end ORDER BY date"
)
STORED_SQL = (
    "SELECT ticker, analysis_date, calls_trigger_price, calls_stop_price, calls_t1_price, "
    "calls_plan_t1_price, puts_trigger_price, puts_stop_price, puts_t1_price, puts_plan_t1_price, "
    "level_basis::text AS level_basis FROM premarket_analysis "
    "WHERE ticker = :ticker AND run_kind = 'live' AND analysis_date >= :start "
    "AND analysis_date <= :end AND level_basis IS NOT NULL ORDER BY analysis_date"
)
STORED_PRICE_COLUMNS = ('calls_trigger_price', 'calls_stop_price', 'calls_t1_price',
                        'calls_plan_t1_price', 'puts_trigger_price', 'puts_stop_price',
                        'puts_t1_price', 'puts_plan_t1_price')


# ── arguments ────────────────────────────────────────────────────────────


def parse_args(argv: Optional[List[str]]) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog='python -m scripts.analysis.level_study.maps',
                                description=__doc__.split('\n\n')[0])
    p.add_argument('--tickers', required=True, help='comma-separated, e.g. SPY,QQQ,IWM')
    p.add_argument('--start', required=True, help='first session, YYYY-MM-DD')
    p.add_argument('--end', required=True, help='last session, YYYY-MM-DD')
    p.add_argument('--cutoff', default=DEFAULT_CUTOFF,
                   help="HH:MM Eastern (default 09:25), or 'recorded' for the stored brief "
                        "row's level_basis.premarket.fetched_at")
    p.add_argument('--out', required=True, help='output directory (maps-<TICKER>.jsonl, manifest.json)')
    p.add_argument('--bars-dir', default=None,
                   help='pinned one-minute parquet months <T>-YYYY-MM.parquet with <T>-manifest.json; '
                        'without it the bars come from market_data_intraday')
    p.add_argument('--daily-dir', default=None,
                   help='<T>-daily.csv (market_data_daily columns); without it the daily bars are '
                        'derived from the regular-session bars (--bars-dir) or read from market_data_daily')
    p.add_argument('--policy', default=None,
                   help='committed level_param_policy rows (JSON); without it the rows come from the table')
    p.add_argument('--stored', default=None,
                   help="--cutoff recorded: CSV of live premarket_analysis rows with level_basis; "
                        "without it the rows come from the table")
    p.add_argument('--history-start', default=None,
                   help='first date of bars read for the calibration lookback and the daily history '
                        '(default: 1,150 days before --start, the 750-session lookback plus the ATR '
                        'warm-up; with --bars-dir and no --daily-dir the daily bars are derived from '
                        'every pinned month through --end); the record used every month from 2015-01')
    args = p.parse_args(argv)
    args.tickers = [t.strip().upper() for t in args.tickers.split(',') if t.strip()]
    if not args.tickers:
        p.error('--tickers names no ticker')
    args.start = pd.Timestamp(args.start).normalize()
    args.end = pd.Timestamp(args.end).normalize()
    if args.end < args.start:
        p.error('--end is before --start')
    if args.cutoff != RECORDED and cutoff_time(args.cutoff) is None:
        p.error(f"--cutoff must be HH:MM or 'recorded', not {args.cutoff!r}")
    if args.bars_dir and not args.policy:
        p.error('--bars-dir runs read no database: give --policy (the committed level_param_policy rows)')
    if args.bars_dir and args.cutoff == RECORDED and not args.stored:
        p.error('--bars-dir runs read no database: --cutoff recorded needs --stored')
    if args.history_start is None:
        args.history_start = (args.start - pd.Timedelta(days=1150)).normalize()
    else:
        args.history_start = pd.Timestamp(args.history_start).normalize()
    return args


def cutoff_time(text: str) -> Optional[time]:
    try:
        parsed = datetime.strptime(text.strip(), '%H:%M')
    except ValueError:
        return None
    return parsed.time()


# ── policy ───────────────────────────────────────────────────────────────


def load_policy_file(path) -> List[dict]:
    """The committed level_param_policy rows ({'source', 'rows': [...]}, or a bare list)."""
    data = json.loads(Path(path).read_text())
    rows = data['rows'] if isinstance(data, dict) else data
    if not rows:
        raise ValueError(f"{path} holds no level_param_policy rows")
    return rows


def read_policy_table(query_fn: QueryFn, as_of, log: 'RunLog') -> List[dict]:
    params = {'as_of': pd.Timestamp(as_of).date()}
    df = query_fn(POLICY_SQL, params)
    log.query(POLICY_SQL, params, df)
    if df is None or df.empty:
        raise RuntimeError(f"level_param_policy has no row in force on {params['as_of']}")
    return df.to_dict('records')


def policy_for(rows: List[dict], effective) -> Dict[str, dict]:
    """The policy in force on `effective`: per key, the row with the greatest
    effective_from on or before it (lib.strat_levels.policy_in_force)."""
    day = pd.Timestamp(effective).normalize()
    policy = policy_in_force([r for r in rows if pd.Timestamp(r['effective_from']).normalize() <= day])
    if not policy:
        raise RuntimeError(f"level_param_policy has no row in force on {day.date()}")
    policy_atr_basis(policy)
    return policy


def policy_rows_record(policy: Dict[str, dict]) -> List[dict]:
    return [{'param_key': k, 'effective_from': v['effective_from'], 'method_id': v['method_id']}
            for k, v in sorted(policy.items())]


# ── calendar ─────────────────────────────────────────────────────────────


def schedule_for(start, end) -> pd.DataFrame:
    """The NYSE schedule over [start, end] with the session's open and close
    as naive Eastern wall time beside the UTC instants."""
    sched = session_schedule(pd.Timestamp(start).date(), pd.Timestamp(end).date()).copy()
    sched.index = pd.DatetimeIndex(sched.index).normalize()
    sched['open_et'] = utc_to_eastern_naive(pd.DatetimeIndex(sched['market_open'])).to_numpy()
    sched['close_et'] = utc_to_eastern_naive(pd.DatetimeIndex(sched['market_close'])).to_numpy()
    return sched


def week_effective(sched: pd.DataFrame, day: pd.Timestamp) -> pd.Timestamp:
    """The first session of `day`'s Monday-to-Sunday week: the date the
    weekly walk-forward fit is effective from."""
    week = pd.Timestamp(day).to_period('W-SUN')
    sessions = sched.loc[week.start_time:week.end_time].index
    if not len(sessions):
        raise ValueError(f"{pd.Timestamp(day).date()} is in a week with no NYSE session")
    return sessions[0]


# ── inputs ───────────────────────────────────────────────────────────────


@dataclass
class RunLog:
    """What the run read: every file's sha256, every query's text and row count."""
    files: List[dict] = field(default_factory=list)
    queries: List[dict] = field(default_factory=list)

    def file(self, path: Path, rows: Optional[int] = None, **extra) -> None:
        rec = {'path': str(path), 'sha256': sha256_file(path)}
        if rows is not None:
            rec['rows'] = int(rows)
        rec.update(extra)
        self.files.append(rec)

    def query(self, sql: str, params: dict, df: Optional[pd.DataFrame]) -> None:
        self.queries.append({'sql': sql, 'params': {k: _text(v) for k, v in params.items()},
                             'rows': int(len(df)) if df is not None else None})


def sha256_file(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@dataclass
class Inputs:
    """One ticker's bars: `daily` (Open, High, Low, Close, Volume, atr_14,
    atr_5 on a naive day index), `minutes` (ts aware UTC, timestamp naive
    Eastern, open, high, low, close, volume, for every kept session),
    `day_status` (why a session's bars were not kept), and where each came from."""
    ticker: str
    daily: pd.DataFrame
    minutes: pd.DataFrame
    day_status: Dict[date_type, str]
    bars_source: str
    daily_source: str
    atr_source: str


def _keep_sessions(frame: pd.DataFrame, sched: pd.DataFrame, end: pd.Timestamp,
                   excluded: Dict[pd.Timestamp, str]) -> tuple:
    """Bars of the sessions the run keeps. A session is dropped, with its
    reason recorded, when the manifest marks it unmeasured (`excluded`), when
    a bar's prices are not sane (non-finite, non-positive, a low above or a
    high below the bar's other prices) or when a bar is off the one-minute
    grid; a day that is not an NYSE session is dropped as such."""
    session = frame['timestamp'].dt.normalize()
    sane = (np.isfinite(frame[['open', 'high', 'low', 'close']].to_numpy()).all(axis=1)
            & (frame['low'] > 0) & (frame['low'] <= frame['open']) & (frame['low'] <= frame['high'])
            & (frame['low'] <= frame['close']) & (frame['high'] >= frame['open'])
            & (frame['high'] >= frame['close']))
    grid = (frame['timestamp'].dt.second == 0) & (frame['timestamp'].dt.microsecond == 0)
    sane_by_day = pd.Series(np.asarray(sane), index=frame.index).groupby(session).all()
    grid_by_day = grid.groupby(session).all()
    status: Dict[date_type, str] = {}
    keep_days = []
    for day in sane_by_day.index:
        if day > end:
            continue
        if day not in sched.index:
            status[day.date()] = 'not_a_session'
        elif day in excluded:
            status[day.date()] = excluded[day]
        elif not sane_by_day.at[day]:
            status[day.date()] = 'insane_prices'
        elif not grid_by_day.at[day]:
            status[day.date()] = 'irregular_grid'
        else:
            keep_days.append(day)
    kept = frame[session.isin(keep_days)]
    return kept, status


def _rth(minutes: pd.DataFrame, sched: pd.DataFrame) -> pd.DataFrame:
    """Regular-session bars by each session's actual open and close."""
    session = minutes['timestamp'].dt.normalize()
    lo = session.map(sched['open_et'])
    hi = session.map(sched['close_et'])
    return minutes[(minutes['timestamp'] >= lo) & (minutes['timestamp'] < hi)]


def daily_from_bars(minutes: pd.DataFrame, sched: pd.DataFrame) -> pd.DataFrame:
    """Daily OHLCV from the regular-session bars (lib.data_loader's own
    aggregation) with ATR(14) and ATR(5) from lib.indicators.calculate_atr,
    as the level study record built its daily frame."""
    rth = _rth(minutes, sched)
    frame = pd.DataFrame({
        'Open': rth['open'].to_numpy(dtype=float), 'High': rth['high'].to_numpy(dtype=float),
        'Low': rth['low'].to_numpy(dtype=float), 'Close': rth['close'].to_numpy(dtype=float),
        'Volume': rth['volume'].to_numpy(dtype=float),
    }, index=pd.DatetimeIndex(rth['timestamp']))
    daily = DataLoader('data').aggregate_to_timeframe(frame, '1d')
    daily.index = pd.DatetimeIndex(daily.index).normalize()
    daily.index.name = 'day'
    for period in (14, 5):
        daily[f'atr_{period}'] = calculate_atr(daily['High'], daily['Low'], daily['Close'], period)
    return daily


def _manifest_exclusions(manifest: dict, month: str) -> tuple:
    """(whole-month reason or None, {date: reason}) from the export
    manifest's basis block: a month not measured as traded, or adjusted or
    inferred, is excluded whole; a date the month lists as not measured is
    excluded alone (the level study record's rule)."""
    basis = manifest['months'][month].get('basis') or {}
    if basis.get('state') not in ('partial', 'as_traded'):
        return f"month_{basis.get('state') or 'unknown'}", {}
    if basis.get('adjusted'):
        return 'month_adjusted', {}
    if basis.get('inferred'):
        return 'month_inferred', {}
    return None, {pd.Timestamp(d): f"not_measured:{why}" for d, why in (basis.get('not_measured') or {}).items()}


def load_parquet_inputs(bars_dir, ticker: str, end, schedule: pd.DataFrame,
                        log: Optional[RunLog] = None, daily_dir=None, history_start=None) -> Inputs:
    """The ticker's manifest months from `history_start`'s month (every
    month when None) to `end`'s, each file checked against the manifest's
    sha256, through the session filters above. Without `daily_dir` the
    daily bars are derived from every manifest month through `end`, as
    market_data_daily holds the whole history: lib.indicators.calculate_atr
    is Wilder's smoothing, so an ATR derived from bars starting at
    `history_start` would depend on --start. The minute bars returned start
    at `history_start`'s month."""
    bars_dir = Path(bars_dir)
    end = pd.Timestamp(end).normalize()
    first_month = pd.Timestamp(history_start).strftime('%Y-%m') if history_start is not None else ''
    last_month = end.strftime('%Y-%m')
    log = log if log is not None else RunLog()
    manifest_path = bars_dir / f'{ticker}-manifest.json'
    manifest = json.loads(manifest_path.read_text())
    log.file(manifest_path)
    parts, excluded = [], {}
    kept_months = [m for m in sorted(manifest['months']) if first_month <= m <= last_month]
    if not kept_months:
        raise ValueError(f"{manifest_path.name} lists no month between {first_month or 'the start'} and {last_month}")
    months = kept_months if daily_dir is not None else [m for m in sorted(manifest['months']) if m <= last_month]
    for month in months:
        path = bars_dir / f'{ticker}-{month}.parquet'
        if not path.exists():
            raise FileNotFoundError(f"{manifest_path.name} lists {month} but {path} is missing")
        digest = sha256_file(path)
        if digest != manifest['months'][month]['sha256']:
            raise ValueError(f"{path} does not match the manifest's sha256 ({digest} != "
                             f"{manifest['months'][month]['sha256']})")
        frame = pd.read_parquet(path, columns=['ts', 'open', 'high', 'low', 'close', 'volume'])
        log.files.append({'path': str(path), 'sha256': digest, 'rows': int(len(frame))})
        whole, dates = _manifest_exclusions(manifest, month)
        ts = pd.DatetimeIndex(frame['ts'])
        if ts.tz is None:
            raise ValueError(f"{path} holds naive timestamps; the pinned export is aware UTC")
        frame = frame.assign(ts=ts.tz_convert('UTC'), timestamp=utc_to_eastern_naive(ts))
        if whole is not None:
            for day in frame['timestamp'].dt.normalize().unique():
                excluded[pd.Timestamp(day)] = whole
        excluded.update(dates)
        parts.append(frame)
    frame = pd.concat(parts, ignore_index=True).sort_values('ts').reset_index(drop=True)
    if frame['ts'].duplicated().any():
        raise ValueError(f"{ticker}: the parquet months hold duplicate bars")
    if daily_dir is None:
        # The run's schedule starts at --history-start; the daily bars need
        # the sessions of every month read.
        schedule = schedule_for(f'{months[0]}-01', end)
    kept, status = _keep_sessions(frame, schedule, end, excluded)
    kept = kept.reset_index(drop=True)[['ts', 'timestamp', 'open', 'high', 'low', 'close', 'volume']]
    in_window = kept['timestamp'].dt.strftime('%Y-%m') >= first_month
    minutes = kept[in_window].reset_index(drop=True)
    if daily_dir is not None:
        daily, daily_source, atr_source = load_daily_file(daily_dir, ticker, end, log)
    else:
        daily = daily_from_bars(kept, schedule)
        daily_source = (f"derived: lib.data_loader.DataLoader.aggregate_to_timeframe over the "
                        f"regular-session bars of every {bars_dir} month through --end")
        atr_source = 'lib.indicators.calculate_atr over the derived daily bars'
    return Inputs(ticker, daily, minutes, status, bars_source=f"parquet:{bars_dir}",
                  daily_source=daily_source, atr_source=atr_source)


def _daily_frame(df: pd.DataFrame) -> pd.DataFrame:
    """A market_data_daily shaped frame (date, open, high, low, close,
    volume, atr_14, atr_5) on the builder's column names."""
    out = pd.DataFrame({
        'Open': pd.to_numeric(df['open'], errors='coerce').to_numpy(),
        'High': pd.to_numeric(df['high'], errors='coerce').to_numpy(),
        'Low': pd.to_numeric(df['low'], errors='coerce').to_numpy(),
        'Close': pd.to_numeric(df['close'], errors='coerce').to_numpy(),
        'Volume': pd.to_numeric(df['volume'], errors='coerce').to_numpy(),
        'atr_14': pd.to_numeric(df['atr_14'], errors='coerce').to_numpy(),
        'atr_5': pd.to_numeric(df['atr_5'], errors='coerce').to_numpy(),
    }, index=pd.DatetimeIndex(pd.to_datetime(df['date'])).normalize())
    out.index.name = 'day'
    out = out[~out.index.duplicated(keep='last')].sort_index()
    return out


def load_daily_file(daily_dir, ticker: str, end, log: RunLog) -> tuple:
    path = Path(daily_dir) / f'{ticker}-daily.csv'
    df = pd.read_csv(path)
    log.file(path, rows=len(df))
    daily = _daily_frame(df)
    daily = daily[daily.index <= pd.Timestamp(end).normalize()]
    return daily, f"file:{path}", f"{path} atr_14 / atr_5 (market_data_daily columns)"


def load_table_inputs(query_fn: QueryFn, ticker: str, history_start, end, schedule: pd.DataFrame,
                      log: RunLog, daily_dir=None) -> Inputs:
    """One market_data_intraday query per calendar month and one
    market_data_daily query for the range, each intraday read placed by
    lib.eastern_time.place_stored_rows with the row's inserted_at."""
    history_start = pd.Timestamp(history_start).normalize()
    end = pd.Timestamp(end).normalize()
    parts = []
    for month_start in pd.date_range(history_start.replace(day=1), end.replace(day=1), freq='MS'):
        lo, hi = intraday_month_window(month_start.year, month_start.month)
        params = {'ticker': ticker, 'start': lo, 'end': hi}
        df = query_fn(INTRADAY_MONTH_SQL, params)
        log.query(INTRADAY_MONTH_SQL, params, df)
        if df is None:
            raise RuntimeError(f"{ticker} {month_start:%Y-%m}: the intraday read returned nothing")
        if df.empty:
            continue
        # As gcp.calibrate_level_params.read_minutes: a row proven a true UTC
        # instant (by its date or inserted_at) is read where it is stored, any
        # other is placed by the resolver over the whole month; no inserted_at
        # raises KeyError. The ts kept is the placed UTC instant.
        instants, keep, _proven = place_stored_rows(df['ts'], df['volume'], df['inserted_at'])
        kept = df.loc[np.asarray(keep)].copy()
        kept['ts'] = pd.DatetimeIndex(instants)[np.asarray(keep)]
        kept['timestamp'] = utc_to_eastern_naive(pd.DatetimeIndex(kept['ts']))
        kept = kept[kept['timestamp'].dt.to_period('M') == month_start.to_period('M')]
        parts.append(kept[['ts', 'timestamp', 'open', 'high', 'low', 'close', 'volume']])
    if not parts:
        raise RuntimeError(f"{ticker}: market_data_intraday holds no bar from {history_start.date()} to {end.date()}")
    frame = pd.concat(parts, ignore_index=True).sort_values('ts').reset_index(drop=True)
    for col in ('open', 'high', 'low', 'close', 'volume'):
        frame[col] = pd.to_numeric(frame[col], errors='coerce')
    minutes, status = _keep_sessions(frame, schedule, end, {})
    minutes = minutes.reset_index(drop=True)
    if daily_dir is not None:
        daily, daily_source, atr_source = load_daily_file(daily_dir, ticker, end, log)
    else:
        params = {'ticker': ticker, 'start': history_start.date(), 'end': end.date()}
        df = query_fn(DAILY_SQL, params)
        log.query(DAILY_SQL, params, df)
        if df is None or df.empty:
            raise RuntimeError(f"{ticker}: market_data_daily holds no row from {history_start.date()} to {end.date()}")
        daily = _daily_frame(df)
        daily_source = 'market_data_daily'
        atr_source = 'market_data_daily.atr_14 / atr_5'
    return Inputs(ticker, daily, minutes, status, bars_source='market_data_intraday',
                  daily_source=daily_source, atr_source=atr_source)


# ── stored brief rows (--cutoff recorded) ────────────────────────────────


def load_stored_file(path, tickers: List[str], log: RunLog) -> Dict[tuple, dict]:
    df = pd.read_csv(path, dtype={'level_basis': str})
    log.file(Path(path), rows=len(df))
    return _stored_index(df[df['ticker'].isin(tickers)])


def load_stored_table(query_fn: QueryFn, tickers: List[str], start, end, log: RunLog) -> Dict[tuple, dict]:
    frames = []
    for ticker in tickers:
        params = {'ticker': ticker, 'start': pd.Timestamp(start).date(), 'end': pd.Timestamp(end).date()}
        df = query_fn(STORED_SQL, params)
        log.query(STORED_SQL, params, df)
        if df is not None and not df.empty:
            frames.append(df)
    return _stored_index(pd.concat(frames, ignore_index=True)) if frames else {}


def _stored_index(df: pd.DataFrame) -> Dict[tuple, dict]:
    """(ticker, 'YYYY-MM-DD') -> the live row's level_basis (parsed, or None
    when the row carries none) and its published prices."""
    out: Dict[tuple, dict] = {}
    for _, r in df.iterrows():
        text = r.get('level_basis')
        basis = parse_level_basis(text) if isinstance(text, str) and text.strip() else None
        key = (str(r['ticker']).upper(), pd.Timestamp(r['analysis_date']).date().isoformat())
        out[key] = {
            'basis': basis,
            'prices': {c: _num(r.get(c)) for c in STORED_PRICE_COLUMNS if c in df.columns},
        }
    return out


# ── calibration ──────────────────────────────────────────────────────────


def fit_week(bank: HistoryCalibrator, sched: pd.DataFrame, effective, policy: Dict[str, dict],
             ticker: str) -> tuple:
    """The weekly walk-forward parameters effective `effective`: the five
    history-fit keys measured by lib.level_calibration on observations
    strictly before that date, over the calibrator's frames bounded to the
    NYSE sessions (a session with no bar is a missing sample, not an older
    replacement), the policy_seed keys at their seeds and the policy-wide
    keys from their rows. Returns (LevelParams, ledger record)."""
    effective = pd.Timestamp(effective).normalize()
    basis = policy_atr_basis(policy)
    d = bank._cut(bank.daily_frame(basis), effective).copy()
    if len(d):
        sessions = sched.loc[d.index.min():effective].index
        d = d.reindex(sessions[sessions < effective])
        d['prior_close'] = d['close'].shift(1)
        d['prior_atr'] = d['atr'].shift(1)
    fits = [trigger_window(d, policy, side) for side in SIDES]
    spike = bank._pm_spike(d, policy)
    fits.append(spike)
    fits.append(bank._pm_stale_print(d, policy, spike))
    fits.append(bank._level_cluster(d, policy))
    date = effective.date().isoformat()
    for fit in fits:
        if fit.input_to is not None and fit.input_to >= date:
            raise RuntimeError(f"{ticker} {fit.key}: fit effective {date} read an observation on {fit.input_to}")
    values: Dict[str, LevelParam] = {
        key: policy_wide_param(key, policy[key], ticker, basis) for key in POLICY_WIDE_KEYS}
    seeds = policy_seeds(policy)
    for fit in [*fits, *(seeds[key] for key in POLICY_SEEDED_KEYS)]:
        row = policy[fit.key]
        values[fit.key] = LevelParam(
            key=fit.key, ticker=ticker, status=fit.status, value=fit.value, effective_from=date,
            method_id=fit.method_id, sample_n=fit.sample_n, min_sample=row['min_sample'],
            statistic_q=row['statistic_q'], lookback_sessions=row['lookback_sessions'],
            input_from=fit.input_from, input_to=fit.input_to, atr_basis=basis,
            policy_effective_from=row['effective_from'], source=LEDGER_SOURCE)
    params = LevelParams(ticker, effective.date(), basis, policy[POLICY_ATR_BASIS]['effective_from'], values)
    record = {
        'effective_date': date, 'atr_basis': basis,
        'policy_rows': policy_rows_record(policy),
        'params': {k: {'key': k, **v.to_basis()} for k, v in sorted(values.items())},
    }
    return params, record


def with_spacing(params: LevelParams, value: float) -> LevelParams:
    """The same parameters with the target spacing declared at `value`."""
    spacing = params.params[TARGET_SPACING_KEY]
    return dataclasses.replace(params, params={**params.params,
                                               TARGET_SPACING_KEY: dataclasses.replace(spacing, value=value)})


# ── cutoff and premarket ─────────────────────────────────────────────────


def declared_cutoff(mode: str, day: pd.Timestamp, stored: Optional[dict]) -> tuple:
    """(cutoff as an aware UTC instant or None, ledger record). The default
    is the declared Eastern clock time; `recorded` is the stored live brief
    row's level_basis.premarket.fetched_at, bounded by the 09:30 ET open as
    the brief's own dry run bounds it, or None with the reason."""
    day_date = pd.Timestamp(day).date()
    if mode != RECORDED:
        wall = datetime.combine(day_date, cutoff_time(mode))
        instant_et = localize_assuming_eastern(wall)
        instant = as_utc_instant(instant_et)
        return instant, {'mode': mode, 'instant_et': instant_et.isoformat(),
                         'instant_utc': instant.isoformat(), 'source': f'declared {mode} ET'}
    rec = {'mode': RECORDED, 'instant_et': None, 'instant_utc': None, 'source': None}
    basis = (stored or {}).get('basis')
    if not basis:
        rec['source'] = 'no live premarket_analysis row with a level_basis'
        return None, rec
    fetched = (basis.get('premarket') or {}).get('fetched_at')
    if fetched is None:
        rec['source'] = 'live premarket_analysis row records no premarket.fetched_at'
        return None, rec
    fetched_ts = pd.Timestamp(fetched)
    if fetched_ts.tzinfo is None:
        fetched_ts = fetched_ts.tz_localize('UTC')
    fetched_utc = as_utc_instant(fetched_ts.to_pydatetime())
    _start, rth_open = eastern_bounds_utc(day_date, PREMARKET_START, RTH_OPEN)
    instant = fetched_utc if fetched_utc <= rth_open else rth_open
    rec.update({'instant_et': instant.astimezone(localize_assuming_eastern(datetime.combine(day_date, time(12, 0))).tzinfo).isoformat(),
                'instant_utc': instant.isoformat(),
                'source': f'premarket_analysis.level_basis.premarket.fetched_at (run_kind=live, {day_date.isoformat()})'})
    return instant, rec


def recorded_filter_for(stored: Optional[dict]) -> Optional[dict]:
    """The print filter the stored row's own premarket run recorded, read
    exactly as the brief's dry run reads it, or None when it recorded none."""
    from gcp.premarket_brief import _recorded_premarket_filter  # noqa: PLC0415 — the brief owns the rule

    basis = (stored or {}).get('basis') or {}
    return _recorded_premarket_filter((basis.get('premarket') or {}).get('pre_filter_params'))


def premarket_for(ticker: str, day: pd.Timestamp, bars: Optional[pd.DataFrame], cutoff_utc,
                  prior: dict, params: LevelParams, recorded_filter: Optional[dict]) -> tuple:
    """The session's premarket snapshot from its bars strictly before the
    cutoff, through the fetcher's own premarket_snapshot. Returns (snapshot
    for the builder or None, ledger record)."""
    if bars is None or bars.empty:
        return None, {'status': 'no_premarket_bars', 'premarket_bars': 0, 'premarket_last': None}
    cut = bars[bars['ts'] < pd.Timestamp(cutoff_utc)]
    rec = {'status': 'ok' if len(cut) else 'no_premarket_bars_before_cutoff',
           'premarket_bars': int(len(cut)),
           'premarket_last': cut['timestamp'].iloc[-1].isoformat() if len(cut) else None}
    if not len(cut):
        return None, rec
    row = premarket_snapshot(ticker, day.date(), cut.reset_index(drop=True), prior, params,
                             cutoff_utc, recorded_filter=recorded_filter)
    if row is None:
        rec['status'] = 'no_premarket_bar_in_window'
        return None, rec
    return premarket_snapshot_from_row(row, day.date()), rec


# ── ledger ───────────────────────────────────────────────────────────────


def level_family(name: str, level_type: Optional[str]) -> str:
    if name in ('PMK_H', 'PMK_L'):
        return 'premarket'
    if level_type in ('gap_high', 'gap_low') or name.startswith('GAP_'):
        return 'gap'
    if name in ('parent_bar_high', 'parent_bar_low'):
        return 'parent_bar'
    if name[:1] == 'P' and name[-1:] == 'O':
        return 'prior_open'
    if name[:1] == 'P' and name[-1:] in ('H', 'L', 'C'):
        return 'prior_struct'
    return 'other'


def _rung_list(rows) -> list:
    return [{'name': r.get('name'), 'price': _num(r.get('price')), 'level_type': r.get('level_type'),
             'timeframe': r.get('timeframe'), 'period': r.get('period')}
            for r in (rows or []) if r.get('price') is not None]


def side_record(spaced: dict, unspaced: dict) -> dict:
    """One side of the ledger line from the builder's own side dicts
    (SideLevels.to_dict) at the calibrated spacing and at spacing 0."""
    trigger, stop, window = spaced.get('trigger'), spaced.get('stop'), spaced.get('window') or {}
    return {
        'trigger': _num(trigger['price']) if trigger else None,
        'trigger_name': trigger.get('name') if trigger else None,
        'stop': _num(stop['price']) if stop else None,
        'stop_name': stop.get('name') if stop else None,
        'reason': spaced.get('reason'),
        'regime': spaced.get('regime'),
        'target_status': spaced.get('target_status'),
        'window': {'value': _num(window.get('value')), 'status': window.get('status'),
                   'sample_n': window.get('sample_n')},
        'candidates': [{'name': c['name'], 'price': _num(c['price']), 'broken': bool(c['broken']),
                        'in_window': bool(c['in_window']), 'level_type': c.get('level_type'),
                        'timeframe': c.get('timeframe')} for c in (spaced.get('candidates') or [])],
        'targets': _rung_list(spaced.get('targets')),
        'gate_targets': _rung_list(spaced.get('gate_targets')),
        'skipped': _rung_list(spaced.get('skipped')),
        'targets_unspaced': _rung_list(unspaced.get('targets')),
    }


def _num(v) -> Optional[float]:
    """A finite float, or None for a missing value (never a default)."""
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f == f and f not in (float('inf'), float('-inf')) else None


def _text(v):
    if isinstance(v, (datetime, date_type, pd.Timestamp)):
        return v.isoformat()
    return v


def _clean(obj):
    """JSON-ready: numpy scalars to Python, NaN to None, dates to ISO text."""
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    if isinstance(obj, (np.bool_, bool)):
        return bool(obj)
    if isinstance(obj, (np.integer, int)):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        f = float(obj)
        return None if f != f else f
    if isinstance(obj, (pd.Timestamp, datetime, date_type)):
        return obj.isoformat()
    return obj


def _blank_line(ticker: str, day: pd.Timestamp, cutoff_rec: dict, status: str, bars_rec: dict,
                prior_session: Optional[dict], calibration: Optional[dict], inputs: Inputs,
                stored: Optional[dict]) -> dict:
    rec = {
        'symbol': ticker, 'day': day.date().isoformat(), 'cutoff': cutoff_rec, 'bars': bars_rec,
        'prior_session': prior_session,
        'status': status, 'rule_version': None, 'calibration': calibration,
        'atr': None, 'atr_basis': None, 'atr_14': None, 'atr_5': None, 'atr_source': inputs.atr_source,
        'daily_source': inputs.daily_source, 'reference': None, 'reference_source': None,
        'prior_close': None, 'last_bar_date': None, 'pre_high': None, 'pre_low': None,
        'pre_vwap': None, 'premarket_status': None, 'pre_filter': None,
        'cleared_above': None, 'cleared_below': None, 'levels': [], 'atr_rungs': [],
        'guides': None, 'sides': None,
    }
    if stored is not None:
        rec['stored'] = stored_record(stored)
    return rec


def stored_record(stored: dict) -> dict:
    basis = stored.get('basis') or {}
    return {'rule_version': basis.get('rule_version'),
            'fetched_at': (basis.get('premarket') or {}).get('fetched_at'),
            'prices': dict(stored.get('prices') or {})}


def ledger_line(ticker: str, day: pd.Timestamp, cutoff_rec: dict, bars_rec: dict,
                prior_session: Optional[dict], calibration: dict, inputs: Inputs, base, unspaced,
                snapshot: Optional[dict], filter_source: str, stored: Optional[dict]) -> dict:
    bb, nb = base.to_basis(), unspaced.to_basis()
    guides = base.to_level_map().atr_levels
    pre = bb.get('premarket') or {}
    pre_filter = None
    if snapshot is not None:
        pre_params = snapshot.get('pre_filter_params') or {}
        pre_filter = {
            'status': snapshot.get('pre_filter_status'),
            'excluded_stale_prints': snapshot.get('excluded_stale_prints'),
            'excluded_spikes': snapshot.get('excluded_spikes'),
            'atr': _num(pre_params.get('atr')),
            'stale_print_atr': _num((pre_params.get('pm_stale_print_atr') or {}).get('value')),
            'spike_atr': _num((pre_params.get('pm_spike_atr') or {}).get('value')),
            'source': filter_source,
            # The snapshot's own record, verbatim (gcp.fetchers.fetch_market_data
            # premarket_snapshot): the thresholds and what each extreme rule
            # dropped, as a stored level_basis records them.
            'pre_filter_params': pre_params,
        }
    rec = {
        'symbol': ticker, 'day': day.date().isoformat(), 'cutoff': cutoff_rec, 'bars': bars_rec,
        'prior_session': prior_session,
        'status': bb['status'], 'rule_version': bb['rule_version'], 'calibration': calibration,
        'atr': _num(bb['atr']), 'atr_basis': bb['atr_basis'], 'atr_14': _num(bb['atr_14']),
        'atr_5': _num(bb['atr_5']), 'atr_source': inputs.atr_source, 'daily_source': inputs.daily_source,
        'reference': _num(bb['reference']), 'reference_source': bb['reference_source'],
        'prior_close': _num(bb['prior_close']), 'last_bar_date': bb['last_bar_date'],
        'pre_high': _num(pre.get('pre_high')), 'pre_low': _num(pre.get('pre_low')),
        'pre_vwap': _num(pre.get('pre_vwap')), 'premarket_status': bb['premarket_status'],
        'pre_filter': pre_filter,
        'cleared_above': _num(bb['cleared_above']), 'cleared_below': _num(bb['cleared_below']),
        'levels': [{'name': lv['name'], 'price': _num(lv['price']), 'level_type': lv['level_type'],
                    'timeframe': lv['timeframe'], 'period_label': lv['period_label'],
                    'family': level_family(lv['name'], lv['level_type'])} for lv in bb['levels']],
        'atr_rungs': list(bb.get('atr_rungs') or []),
        'atr_rung_status': bb.get('atr_rung_status'),
        'guides': guides,
        'sides': {'CALL': side_record(bb['long'], nb['long']), 'PUT': side_record(bb['short'], nb['short'])},
    }
    if stored is not None:
        rec['stored'] = stored_record(stored)
    return rec


# ── the run ──────────────────────────────────────────────────────────────


def _premarket_sessions(minutes: pd.DataFrame) -> Dict[pd.Timestamp, pd.DataFrame]:
    tod = minutes['timestamp'].dt.time
    pm = minutes[(tod >= PREMARKET_START) & (tod < RTH_OPEN)]
    return dict(tuple(pm.groupby(pm['timestamp'].dt.normalize())))


def bars_status(inputs: Inputs, kept: set, day: pd.Timestamp) -> str:
    """The session's own bars: 'ok' when the run keeps them, the reason
    they were dropped (the export's not_measured verdict, insane prices, an
    irregular grid), or no_bars when the inputs hold none."""
    dropped = inputs.day_status.get(pd.Timestamp(day).date())
    if dropped is not None:
        return dropped
    return 'ok' if pd.Timestamp(day) in kept else NO_BARS


def prior_session_record(sched: pd.DataFrame, day: pd.Timestamp, inputs: Inputs,
                         kept: set) -> Optional[dict]:
    """The NYSE session before `day`, its bars status and whether the daily
    history holds its bar: the session a stale_daily line is missing."""
    at = sched.index.get_loc(day)
    if at == 0:
        return None
    prior = sched.index[at - 1]
    return {'day': prior.date().isoformat(), 'bars_status': bars_status(inputs, kept, prior),
            'in_daily': bool(prior in inputs.daily.index)}


def run_ticker(ticker: str, inputs: Inputs, policy_rows: List[dict], sched: pd.DataFrame,
               args: argparse.Namespace, stored_rows: Dict[tuple, dict], out_path: Path) -> dict:
    days = sched.loc[args.start:args.end].index
    bank = HistoryCalibrator(ticker, inputs.daily, inputs.minutes, before=args.end + pd.Timedelta(days=1))
    pm_sessions = _premarket_sessions(inputs.minutes)
    kept = set(pd.DatetimeIndex(inputs.minutes['timestamp']).normalize().unique())
    weeks: Dict[pd.Timestamp, tuple] = {}
    counts = {'lines': 0, 'published_sides': 0, 'with_premarket': 0, 'status': {}, 'bars_status': {}}
    recorded = args.cutoff == RECORDED
    with out_path.open('w', encoding='utf-8') as out:
        for day in days:
            stored = stored_rows.get((ticker, day.date().isoformat())) if recorded else None
            effective = week_effective(sched, day)
            if effective not in weeks:
                weeks[effective] = fit_week(bank, sched, effective, policy_for(policy_rows, effective), ticker)
            params, calibration = weeks[effective]
            cutoff_utc, cutoff_rec = declared_cutoff(args.cutoff, day, stored)
            # bars.status is the session's own bars and is never replaced by
            # the premarket selection, which has its own key.
            bars_rec = {'source': inputs.bars_source, 'status': bars_status(inputs, kept, day),
                        'premarket': None, 'premarket_bars': None, 'premarket_last': None}
            prior_session = prior_session_record(sched, day, inputs, kept)
            hist = inputs.daily[inputs.daily.index < day]
            blank = None
            if cutoff_utc is None:
                blank = 'recorded_cutoff_unavailable'
            elif recorded and rule_version_status((stored['basis'] or {}).get('rule_version')) in REFUSED_RULE_VERSION_STATUSES:
                blank = 'rule_version_refused'
            elif not len(hist):
                blank = 'no_daily_history'
            recorded_filter = recorded_filter_for(stored) if recorded and blank is None else None
            if recorded and blank is None and recorded_filter is None:
                blank = 'recorded_filter_unavailable'
            if blank is None and bars_rec['status'] != 'ok':
                # The run does not keep this session's bars (bars.status says
                # why, the export's not_measured verdict among them): the
                # premarket is not read and no map is built, so the line
                # carries no trigger a consumer could trade.
                blank = SESSION_BARS_UNAVAILABLE
            if blank is not None:
                line = _blank_line(ticker, day, cutoff_rec, blank, bars_rec, prior_session,
                                   calibration, inputs, stored)
            else:
                prior_row = hist.iloc[-1]
                atrs = {'atr_14': _num(prior_row.get('atr_14')), 'atr_5': _num(prior_row.get('atr_5'))}
                prior = {'close': _num(prior_row['Close']), 'open': _num(prior_row['Open']), **atrs}
                snapshot, pm_rec = premarket_for(ticker, day, pm_sessions.get(day), cutoff_utc, prior,
                                                 params, recorded_filter)
                bars_rec.update({'premarket': pm_rec['status'], 'premarket_bars': pm_rec['premarket_bars'],
                                 'premarket_last': pm_rec['premarket_last']})
                base = build_session_levels(ticker, day.date(), hist, atrs, snapshot, params)
                unspaced = build_session_levels(ticker, day.date(), hist, atrs, snapshot,
                                                with_spacing(params, 0.0))
                line = ledger_line(ticker, day, cutoff_rec, bars_rec, prior_session, calibration, inputs,
                                   base, unspaced, snapshot, 'recorded' if recorded else 'calibrated', stored)
            out.write(json.dumps(_clean(line), allow_nan=False) + '\n')
            counts['lines'] += 1
            counts['status'][line['status']] = counts['status'].get(line['status'], 0) + 1
            counts['bars_status'][bars_rec['status']] = counts['bars_status'].get(bars_rec['status'], 0) + 1
            if line['sides'] is not None:
                published = [s for s in line['sides'].values() if s['trigger'] is not None]
                counts['published_sides'] += len(published)
                if line['premarket_status'] == 'ok':
                    counts['with_premarket'] += 1
    counts['weeks_fit'] = len(weeks)
    return counts


def git_state() -> dict:
    """The checkout's HEAD commit and whether tracked files differ from it,
    each None when git cannot say. Read once, when the run starts: a commit
    made while a run is going is not the code that ran."""
    here = Path(__file__).resolve().parent

    def git(*argv) -> Optional[str]:
        try:
            return subprocess.run(['git', *argv], capture_output=True, text=True, check=True,
                                  cwd=here).stdout
        except (OSError, subprocess.CalledProcessError):
            return None

    commit = git('rev-parse', 'HEAD')
    status = git('status', '--porcelain', '--untracked-files=no')
    return {'commit': commit.strip() if commit is not None else None,
            'tracked_changes': bool(status.strip()) if status is not None else None}


def run(args: argparse.Namespace, query_fn: Optional[QueryFn] = None) -> dict:
    """The whole run; returns the per-ticker counts. `query_fn(sql, params)`
    is the strict reader for the table paths (gcp.database
    query_to_dataframe_strict unless given); a --bars-dir run never calls it."""
    git = git_state()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    log = RunLog()
    sched = schedule_for(min(args.history_start, args.start - pd.Timedelta(days=14)), args.end)
    if query_fn is None and not args.bars_dir:
        from gcp.database import query_to_dataframe_strict  # noqa: PLC0415 — only the table path reads
        query_fn = query_to_dataframe_strict
    if args.policy:
        policy_rows = load_policy_file(args.policy)
        log.file(Path(args.policy), rows=len(policy_rows))
        policy_source = str(args.policy)
    else:
        policy_rows = read_policy_table(query_fn, args.end, log)
        policy_source = 'level_param_policy'
    stored_rows: Dict[tuple, dict] = {}
    if args.cutoff == RECORDED:
        if args.stored:
            stored_rows = load_stored_file(args.stored, args.tickers, log)
        else:
            stored_rows = load_stored_table(query_fn, args.tickers, args.start, args.end, log)
    results, outputs = {}, {}
    t0 = time_module.perf_counter()
    for ticker in args.tickers:
        t_ticker = time_module.perf_counter()
        if args.bars_dir:
            inputs = load_parquet_inputs(args.bars_dir, ticker, args.end, sched, log, daily_dir=args.daily_dir,
                                         history_start=args.history_start)
        else:
            inputs = load_table_inputs(query_fn, ticker, args.history_start, args.end, sched, log,
                                       daily_dir=args.daily_dir)
        out_path = out_dir / f'maps-{ticker}.jsonl'
        counts = run_ticker(ticker, inputs, policy_rows, sched, args, stored_rows, out_path)
        counts['excluded_sessions'] = {k.isoformat(): v for k, v in sorted(inputs.day_status.items())
                                       if args.start.date() <= k <= args.end.date()}
        counts['daily_rows'] = int(len(inputs.daily))
        counts['minute_rows'] = int(len(inputs.minutes))
        results[ticker] = counts
        outputs[out_path.name] = {'lines': counts['lines'], 'sha256': sha256_file(out_path)}
        print(f"{ticker}: {counts['lines']} lines, {counts['published_sides']} sides with a trigger, "
              f"{counts['with_premarket']} days with a premarket snapshot, {counts['weeks_fit']} weekly fits, "
              f"{time_module.perf_counter() - t_ticker:.1f} s", file=sys.stderr, flush=True)
    manifest = {
        'command': ' '.join(sys.argv) if sys.argv and sys.argv[0] else 'scripts.analysis.level_study.maps',
        'arguments': {'tickers': args.tickers, 'start': args.start.date().isoformat(),
                      'end': args.end.date().isoformat(), 'cutoff': args.cutoff,
                      'history_start': args.history_start.date().isoformat(),
                      'bars_dir': args.bars_dir, 'daily_dir': args.daily_dir, 'policy': args.policy,
                      'stored': args.stored},
        'git_commit': git['commit'],
        'git_tracked_changes': git['tracked_changes'],
        'cutoff': args.cutoff, 'start': args.start.date().isoformat(), 'end': args.end.date().isoformat(),
        'tickers': args.tickers,
        'policy': {'source': policy_source, 'rows': [_clean(r) for r in policy_rows]},
        'inputs': {'files': log.files, 'queries': log.queries},
        'outputs': outputs,
        'results': {t: {k: v for k, v in c.items()} for t, c in results.items()},
    }
    (out_dir / 'manifest.json').write_text(json.dumps(_clean(manifest), indent=1, allow_nan=False) + '\n')
    print(f"wrote {out_dir} in {time_module.perf_counter() - t0:.1f} s", file=sys.stderr, flush=True)
    return results


def main(argv: Optional[List[str]] = None, query_fn: Optional[QueryFn] = None) -> int:
    args = parse_args(argv)
    run(args, query_fn=query_fn)
    return 0


if __name__ == '__main__':
    sys.exit(main())
