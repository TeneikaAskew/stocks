"""The full-pull replay into schema replay (FEAT-REPLAY-001).

Spec: docs/superpowers/specs/2026-11-17-feat-replay-001-full-pull-replay-r2.md
Plan: docs/superpowers/plans/2026-11-17-feat-replay-001-full-pull-replay.md

    python -m gcp.replay_full_pull pull --run-id R --tickers SPY,QQQ,IWM --from D1 --to D2

`pull` fetches SPY, QQQ and IWM one-minute bars through the nightly's own
fetch_month (gcp.fetchers.fetch_alphavantage_intraday), the request
unchanged, into replay.intraday_bars, one row in replay.pulls a month asked
for and the vendor's answer kept as a bucket object under replay/v1/. It
writes nothing outside schema replay: every subcommand holds its run with
gcp.replay_store.run_context, so each connection it opens is fenced.

Exit codes: 0 every month done, 1 a refusal or a month not done (the reason
is logged and recorded), 2 a run that conflicts with REPLAY_RUN_ID.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import logging
import sys
import time
from contextlib import contextmanager
from datetime import date, datetime, time as clock, timedelta
from typing import Callable, NamedTuple, Optional, Sequence

import numpy as np
import pandas as pd

from gcp import database, replay_store
from gcp.bar_recompute import ALLOWED_TICKERS, bars_basis, code_version
from gcp.fetchers.fetch_alphavantage_intraday import (
    FETCH_OK, _av_cfg, fetch_month, get_api_keys,
)
from gcp.fetchers.fetch_market_data import PREMARKET_COLUMNS, minute_bars_request, premarket_snapshot
from gcp.fetchers.intraday_bar_flags import judge_month, read_window, session_digests
from gcp.fetchers.premarket_as_read import read_record
from lib import bar_prints
from lib.eastern_time import (
    as_eastern_time, eastern_bounds_utc, eastern_index_to_utc, intraday_month_window,
    localize_assuming_utc, market_date, market_today, require_aware, sessions_between, utc_now,
)
from lib.strat_levels import load_level_params

log = logging.getLogger(__name__)

BARS_TABLE = 'replay.intraday_bars'
CHUNK_ROWS = 5000
BAR_COLUMNS = ('replay_run_id', 'ticker', 'interval', 'ts', 'open', 'high', 'low',
               'close', 'volume', 'data_source')

RUN_PARAMS_SQL = "SELECT params FROM replay.runs WHERE replay_run_id = :r"
RUN_START_SQL = (
    "INSERT INTO replay.runs (replay_run_id, requested_by, tickers, first_session, "
    "last_session, params, code_version, status, vendor_calls) "
    "VALUES (:r, :by, :tickers, :first, :last, CAST(:params AS JSONB), "
    "CAST(:code_version AS JSONB), 'pulling', 0) "
    "ON CONFLICT (replay_run_id) DO UPDATE SET status = 'pulling', "
    "code_version = EXCLUDED.code_version, updated_at = NOW()"
)
RUN_END_SQL = (
    "UPDATE replay.runs SET status = :status, vendor_calls = vendor_calls + :calls, "
    "updated_at = NOW() WHERE replay_run_id = :r"
)
DONE_MONTHS_SQL = (
    "SELECT ticker, month FROM replay.pulls "
    "WHERE replay_run_id = :r AND reason = 'success'"
)
PULL_ROW_SQL = (
    "INSERT INTO replay.pulls (replay_run_id, ticker, month, requested_at, answered_at, "
    "reason, rows, newest_ts, request, body_sha256, object_name) "
    "VALUES (:r, :ticker, :month, :requested_at, :answered_at, :reason, :rows, :newest_ts, "
    "CAST(:request AS JSONB), :body_sha256, :object_name) "
    "ON CONFLICT (replay_run_id, ticker, month) DO UPDATE SET "
    "requested_at = EXCLUDED.requested_at, answered_at = EXCLUDED.answered_at, "
    "reason = EXCLUDED.reason, rows = EXCLUDED.rows, newest_ts = EXCLUDED.newest_ts, "
    "request = EXCLUDED.request, body_sha256 = EXCLUDED.body_sha256, "
    "object_name = EXCLUDED.object_name"
)


RUN_SQL = (
    "SELECT tickers, first_session, last_session, status, params, bar_source "
    "FROM replay.runs WHERE replay_run_id = :r"
)
LIVE_COVERAGE_SQL = (
    "SELECT month, checked_at FROM intraday_bar_flag_coverage "
    "WHERE ticker = :t AND interval = '1min' AND rule_version = :v "
    "AND month >= :first AND month <= :last"
)
REPLAY_BARS_SQL = (
    "SELECT ts, open, high, low, close, volume, inserted_at FROM replay.intraday_bars "
    "WHERE replay_run_id = :r AND ticker = :t AND interval = '1min' "
    "AND ts >= :start AND ts < :end ORDER BY ts"
)
DELETE_FLAGS_SQL = (
    "DELETE FROM replay.intraday_bar_flags WHERE replay_run_id = :r AND ticker = :t "
    "AND interval = '1min' AND rule_version = :v AND ts >= :m_start AND ts < :m_end"
)
DELETE_COVERAGE_SQL = (
    "DELETE FROM replay.intraday_bar_flag_coverage WHERE replay_run_id = :r AND ticker = :t "
    "AND interval = '1min' AND rule_version = :v AND ts = :m_start"
)
FLAG_COLUMNS = ('replay_run_id', 'ticker', 'interval', 'ts', 'side', 'rule_version', 'print_kind',
                'session_part', 'observed', 'reference', 'bound', 'scale', 'excess_bp',
                'read_start', 'read_end', 'detected_at', 'checked_at', 'run_id', 'judged_with')
INSERT_FLAGS_SQL = (
    "INSERT INTO replay.intraday_bar_flags (" + ", ".join(FLAG_COLUMNS) + ") VALUES ("
    + ", ".join(":" + c for c in FLAG_COLUMNS) + ")"
)
COVERAGE_COLUMNS = (
    'replay_run_id', 'ticker', 'interval', 'ts', 'rule_version', 'month', 'read_start',
    'read_end', 'params', 'bars_in_month', 'bars_judged', 'first_judged_ts', 'last_judged_ts',
    'flags_regular_high', 'flags_regular_low', 'flags_extended_high', 'flags_extended_low',
    'bars_basis', 'session_sha256', 'code_version', 'run_id', 'checked_at', 'cut_at',
    'cut_source', 'full_pass')
_JSON_COVERAGE = ('params', 'bars_basis', 'session_sha256', 'code_version')
INSERT_COVERAGE_SQL = (
    "INSERT INTO replay.intraday_bar_flag_coverage (" + ", ".join(COVERAGE_COLUMNS) + ") VALUES ("
    + ", ".join(f"CAST(:{c} AS JSONB)" if c in _JSON_COVERAGE else ":" + c
                for c in COVERAGE_COLUMNS) + ")"
)


class ReplayObjectMismatch(RuntimeError):
    """An object already at a pull's name holds other bytes (Choice 19)."""


# -- months ---------------------------------------------------------------------

def _next_month(year: int, month: int) -> tuple[int, int]:
    return (year + 1, 1) if month == 12 else (year, month + 1)


def target_months(first: date, last: date) -> list[tuple[int, int]]:
    """The months holding a session in [first, last], ascending."""
    return sorted({(d.year, d.month) for d in sessions_between(first, last)})


def eastern_month_window(year: int, month: int) -> tuple[datetime, datetime]:
    """UTC [start, end) of the Eastern calendar month (Choice 9): Eastern
    midnight of its first day to Eastern midnight of the next month's."""
    ny, nm = _next_month(year, month)
    start = eastern_bounds_utc(date(year, month, 1), clock(0), clock(0))[0]
    end = eastern_bounds_utc(date(ny, nm, 1), clock(0), clock(0))[0]
    return start, end


def pull_months(first: date, last: date, today: date) -> list[tuple[int, int]]:
    """Every month that holds part of read_window(m) for a target month m,
    up to the current Eastern month, ascending (spec Design 3)."""
    out: set[tuple[int, int]] = set()
    current = (today.year, today.month)
    for target in target_months(first, last):
        rw_start, rw_end = read_window(target)
        y, m = (target[0] - 1, 12) if target[1] == 1 else (target[0], target[1] - 1)
        for _ in range(3):
            start, end = eastern_month_window(y, m)
            if start < rw_end and end > rw_start and (y, m) <= current:
                out.add((y, m))
            y, m = _next_month(y, m)
    return sorted(out)


# -- the key stays out of every log line ------------------------------------------

@contextmanager
def redacting(secret: str):
    """Replace `secret` in every log record's message, arguments, exception
    and stack text made while the block runs, for every handler (pytest's
    included); the previous record factory is restored on exit."""
    previous = logging.getLogRecordFactory()
    mask = '[REDACTED]'

    def scrub(value):
        if isinstance(value, str):
            return value.replace(secret, mask) if secret in value else value
        if isinstance(value, (int, float, bool)) or value is None:
            return value
        text = str(value)
        return text.replace(secret, mask) if secret in text else value

    def factory(*args, **kwargs):
        record = previous(*args, **kwargs)
        if not secret:
            return record
        record.msg = scrub(record.msg)
        if isinstance(record.args, dict):
            record.args = {k: scrub(v) for k, v in record.args.items()}
        elif record.args:
            record.args = tuple(scrub(a) for a in record.args)
        if record.exc_info:
            import traceback
            record.exc_text = scrub(''.join(traceback.format_exception(*record.exc_info)).rstrip('\n'))
            record.exc_info = None
        if record.stack_info:
            record.stack_info = scrub(record.stack_info)
        return record

    logging.setLogRecordFactory(factory)
    try:
        yield
    finally:
        logging.setLogRecordFactory(previous)


# -- small helpers ----------------------------------------------------------------

def _gzip(body: bytes) -> bytes:
    buf = io.BytesIO()
    with gzip.GzipFile(filename='', mode='wb', fileobj=buf, mtime=0) as g:
        g.write(body)
    return buf.getvalue()


def _json(value) -> dict:
    if isinstance(value, dict):
        return value
    if isinstance(value, (str, bytes)):
        return json.loads(value)
    raise TypeError(f'not a JSON object: {value!r}')


def _requested_by() -> str:
    import getpass
    import os
    return os.environ.get('CLOUD_RUN_EXECUTION') or getpass.getuser()


def _today() -> date:
    return market_today()


def _store_frame(run_id: str, df: pd.DataFrame) -> pd.DataFrame:
    """The vendor frame as replay.intraday_bars rows: ts true UTC instants."""
    out = df.copy()
    out['ts'] = eastern_index_to_utc(pd.DatetimeIndex(out['ts']))
    out['replay_run_id'] = run_id
    return out[list(BAR_COLUMNS)]


# -- pull ---------------------------------------------------------------------------

def pull(run_id: str, tickers: Sequence[str], first: date, last: date, *,
         today: Optional[date] = None,
         sleep: Callable[[float], None] = time.sleep) -> int:
    """Pull every month of pull_months(first, last, today) for each ticker
    into the run's replay.intraday_bars; the exit code.

    Refused before any vendor call (exit 1): a ticker outside SPY, QQQ and
    IWM, `last` after today, `first` after `last`, a window that holds no
    exchange session (before any read, so no run row is written), the
    database not configured, no API key, no bucket, a run id already in
    replay.runs with other parameters. A month already recorded `success` for the run is not
    asked for again. A month the vendor did not answer with bars is recorded
    with its FETCH_* reason at once and nothing else is written for it. A
    month that did is written in this order (Choice 19): the body as a
    create-only object named by its sha256, then the month's bars in one
    transaction, then its `success` row, so a month is `success` only once
    its outputs are durable.
    """
    today = today or market_today()
    with replay_store.run_context(run_id):
        tickers = [str(t).strip().upper() for t in tickers]
        outside = [t for t in tickers if t not in ALLOWED_TICKERS]
        if not tickers or outside:
            log.error('pull refused: tickers %s are outside %s', outside or tickers, ALLOWED_TICKERS)
            return 1
        if first > last:
            log.error('pull refused: --from %s is after --to %s', first, last)
            return 1
        if not sessions_between(first, last):
            log.error('pull refused: %s to %s holds no exchange session', first, last)
            return 1
        if last > today:
            log.error('pull refused: --to %s is after the current Eastern date %s', last, today)
            return 1
        if not database.is_cloud_sql_configured():
            log.error('pull refused: the database is not configured')
            return 1
        keys = get_api_keys()
        if not keys:
            log.error('pull refused: no AlphaVantage API key in the environment')
            return 1
        key = keys[0]
        try:
            bucket = replay_store.replay_bucket()
        except replay_store.ReplayConfigError as exc:
            log.error('pull refused: %s', exc)
            return 1

        params = {'tickers': sorted(set(tickers)), 'first': first.isoformat(),
                  'last': last.isoformat()}
        held = database.query_to_dataframe_strict(RUN_PARAMS_SQL, {'r': run_id})
        if not held.empty and _json(held['params'].iloc[0]) != params:
            log.error('pull refused: run %s exists with other parameters %s (asked %s)',
                      run_id, _json(held['params'].iloc[0]), params)
            return 1
        months = pull_months(first, last, today)

        def record(ticker, year, month, requested_at, answered_at, reason, rows,
                   newest_ts, request, body_sha256, object_name):
            database.execute_sql(PULL_ROW_SQL, {
                'r': run_id, 'ticker': ticker, 'month': date(year, month, 1),
                'requested_at': requested_at, 'answered_at': answered_at,
                'reason': reason, 'rows': rows, 'newest_ts': newest_ts,
                'request': json.dumps(request, sort_keys=True),
                'body_sha256': body_sha256, 'object_name': object_name,
            })

        def month(ticker: str, year: int, month_no: int) -> bool:
            label = f'{year}-{month_no:02d}'
            seen: dict = {}

            def keep(sent: dict, body: bytes) -> None:
                seen['request'], seen['body'] = sent, body

            requested_at = utc_now()
            df, reason = fetch_month(ticker, year, month_no, key, on_response=keep)
            answered_at = utc_now()
            request = seen.get('request') or minute_bars_request(ticker, label)
            body = seen.get('body')
            digest = hashlib.sha256(body).hexdigest() if body is not None else None
            if reason != FETCH_OK:
                record(ticker, year, month_no, requested_at, answered_at, reason, None, None,
                       request, digest, None)
                log.warning('pull run=%s ticker=%s month=%s reason=%s', run_id, ticker, label, reason)
                return False
            packed = _gzip(body)
            name = f'{replay_store.OBJECT_PREFIX}/{run_id}/pulls/{ticker}/{label}/{digest}.json.gz'
            from google.api_core.exceptions import PreconditionFailed  # noqa: PLC0415
            try:
                bucket.write(name, packed)
            except PreconditionFailed:
                if bucket.read(name) != packed:
                    raise ReplayObjectMismatch(f'{name} already holds other bytes')
                log.info('pull run=%s ticker=%s month=%s object already written', run_id, ticker, label)
            bars = _store_frame(run_id, df)
            start, end = eastern_month_window(year, month_no)
            database.replace_rows_in_window(
                bars, BARS_TABLE, {'replay_run_id': run_id, 'ticker': ticker, 'interval': '1min'},
                'ts', start, end, chunksize=CHUNK_ROWS)
            newest = bars['ts'].max().to_pydatetime() if len(bars) else None
            record(ticker, year, month_no, requested_at, answered_at, FETCH_OK, len(bars), newest,
                   request, digest, name)
            log.info('pull run=%s ticker=%s month=%s rows=%d', run_id, ticker, label, len(bars))
            return True

        calls, missing = 0, []
        with redacting(key):
            database.execute_sql(RUN_START_SQL, {
                'r': run_id, 'by': _requested_by(), 'tickers': params['tickers'],
                'first': first, 'last': last, 'params': json.dumps(params, sort_keys=True),
                'code_version': json.dumps(code_version(), sort_keys=True)})
            done_rows = database.query_to_dataframe_strict(DONE_MONTHS_SQL, {'r': run_id})
            done = {(str(r.ticker), pd.Timestamp(r.month).date()) for r in done_rows.itertuples()}
            todo = [(t, y, m) for t in tickers for (y, m) in months if (t, date(y, m, 1)) not in done]
            log.info('pull run=%s months=%d to_pull=%d', run_id, len(tickers) * len(months), len(todo))
            failure = None
            for i, (ticker, year, month_no) in enumerate(todo):
                if calls:
                    sleep(_av_cfg.delay_between_calls)
                calls += 1
                try:
                    if not month(ticker, year, month_no):
                        missing.append((ticker, year, month_no))
                except (replay_store.ReplayWriteRefused, replay_store.ReplayConfigError):
                    database.execute_sql(RUN_END_SQL, {'r': run_id, 'status': 'failed', 'calls': calls})
                    raise
                except Exception as exc:  # noqa: BLE001 the month is not done; the run exits 1
                    log.error('pull run=%s ticker=%s month=%d-%02d failed: %s: %s',
                              run_id, ticker, year, month_no, type(exc).__name__, exc, exc_info=True)
                    failure = exc
                    missing.extend(todo[i:])
                    break
                log.info('pull run=%s progress=%d/%d', run_id, i + 1, len(todo))
            status = 'failed' if missing else 'pulled'
            database.execute_sql(RUN_END_SQL, {'r': run_id, 'status': status, 'calls': calls})
        if missing:
            log.error('pull run=%s not done: %d month(s) %s%s', run_id, len(missing),
                      [f'{t} {y}-{m:02d}' for t, y, m in missing],
                      f' after {type(failure).__name__}' if failure is not None else '')
            return 1
        return 0


# -- fix: the flags ------------------------------------------------------------------

def judge_replay_month(bars: pd.DataFrame, month: tuple[int, int], cut: Optional[datetime],
                       requested: Sequence[date]) -> tuple[pd.DataFrame, dict]:
    """The replay's flags of `month` and the cut pass's coverage, from the
    bars of its read window (pure).

    The cut pass is judge_month over the bars stamped before `cut` (the
    whole read when `cut` is None), as the live pass read the table when it
    ran. Where that pass could not judge a bar of a requested session in the
    month window (a bar at or after the cut, or one of the last two before
    it: lib.bar_prints judges no bar without two neighbours on each side),
    and bars beyond the cut exist, the month is judged again over the whole
    read, and that pass's flags on exactly those bars are kept, chosen by
    the cut pass's judged mask and not by timestamp (#2077 gap 2). Flags
    carry judged_with 'cut' or 'full'. The coverage dict is the cut pass's
    counts plus cut_at, cut_source and full_pass.
    """
    bars = bars.sort_values('ts', kind='stable').reset_index(drop=True)
    cut_read = bars if cut is None else bars[bars['ts'] < cut].reset_index(drop=True)
    flags, counts = judge_month(cut_read, month)
    flags = flags.assign(judged_with='cut')
    _, judged = bar_prints.isolated_prints(cut_read)

    m_start, m_end = intraday_month_window(*month)
    wanted = set(requested)
    in_month = (bars['ts'] >= m_start) & (bars['ts'] < m_end)
    sessions = pd.Series([market_date(t.to_pydatetime()) for t in bars['ts']], index=bars.index)
    in_request = in_month & sessions.isin(wanted)
    reach = bar_prints.PARAMS['neighbours']
    cut_index = len(cut_read)
    unjudged = np.zeros(len(bars), dtype=bool)
    unjudged[cut_index:] = True
    tail = np.arange(len(bars)) >= cut_index - reach
    unjudged[:cut_index] = ~judged & tail[:cut_index]
    candidates = bars['ts'][in_request.to_numpy() & unjudged]
    full_pass = bool(len(candidates)) and len(bars) > cut_index
    if full_pass:
        full, _ = judge_month(bars, month)
        kept = full[full['ts'].isin(set(candidates))].assign(judged_with='full')
        flags = (pd.concat([flags, kept], ignore_index=True)
                 .sort_values(['ts', 'side'], kind='stable').reset_index(drop=True))
    coverage = {**counts, 'cut_at': cut, 'cut_source': 'none' if cut is None else 'live_coverage',
                'full_pass': full_pass}
    return flags, coverage


def _instant(value):
    if value is None or (not isinstance(value, datetime) and pd.isna(value)):
        return None
    return pd.Timestamp(value).to_pydatetime()


def _load_run(run_id: str) -> Optional[dict]:
    frame = database.query_to_dataframe_strict(RUN_SQL, {'r': run_id})
    if frame.empty:
        return None
    row = frame.iloc[0].to_dict()
    row['tickers'] = [str(t) for t in row['tickers']]
    row['first_session'] = pd.Timestamp(row['first_session']).date()
    row['last_session'] = pd.Timestamp(row['last_session']).date()
    return row


def _read_replay_bars(run_id: str, ticker: str, start: datetime, end: datetime) -> pd.DataFrame:
    frame = database.query_to_dataframe_strict(
        REPLAY_BARS_SQL, {'r': run_id, 't': ticker, 'start': start, 'end': end})
    cols = ['ts', 'open', 'high', 'low', 'close', 'volume', 'inserted_at']
    if frame.empty:
        empty = pd.DataFrame({c: pd.Series(dtype='float64') for c in cols})
        return empty.assign(ts=pd.DatetimeIndex([], tz='UTC'),
                            inserted_at=pd.DatetimeIndex([], tz='UTC'))
    for name in ('ts', 'inserted_at'):
        instants = pd.DatetimeIndex(frame[name])
        if instants.tz is None:
            raise ValueError(f'replay.intraday_bars.{name} came back without a zone for {ticker}')
        frame[name] = instants
    for name in ('open', 'high', 'low', 'close'):
        frame[name] = frame[name].astype(float)
    return frame[cols]


# -- fix: the premarket reads ---------------------------------------------------------

class MorningRead(NamedTuple):
    """One premarket read of a session: its kind, its cutoff instant, where
    its bars come from and, for an as-read read, the object."""
    read_kind: str
    cutoff: datetime
    bar_source: str
    object_name: Optional[str]


_LATE_SLOT = clock(9, 20)
# The refresh schedule `20 8 * * 1-5` (gcp/deploy.sh): the early read's
# cutoff when the run recorded none and no object exists.
_EARLY_DEFAULT = clock(8, 20)
_EARLY_HORIZON = clock(8, 30)
_LATE_HORIZON = clock(9, 30)
_NIGHTLY = clock(9, 30)


def _at(session: date, wall: clock) -> datetime:
    return eastern_bounds_utc(session, wall, wall)[0]


def _object_instant(name: str) -> datetime:
    stamp = name.rsplit('/', 1)[-1].split('.', 1)[0]
    return localize_assuming_utc(datetime.strptime(stamp, '%Y%m%dT%H%M%S%fZ'))


def _instant_of(value) -> Optional[datetime]:
    if value is None:
        return None
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    return require_aware(pd.Timestamp(value).to_pydatetime(), name='fetched_at')


def morning_reads(session: date, published: list[dict], objects: list[str]) -> list[MorningRead]:
    """The reads of a session (pure; Choice 11). A published row or an
    object is the early refresh's when the Eastern time of its instant
    (the basis premarket.fetched_at, or the object's name) is before 09:20,
    the late refresh's otherwise. A slot's read uses the published basis's
    fetched_at as its cutoff, from the object at that instant when there is
    one (as_read), else from the pull (vendor_revised); with no published
    instant, the latest object of the slot before 08:30 (early) or 09:30
    (late); with neither, the early read is 08:20:00 ET from the pull and
    there is no late read. nightly_0930 is 09:30:00 ET from the pull."""
    def slot(instant: datetime) -> str:
        return 'late' if as_eastern_time(instant).time() >= _LATE_SLOT else 'early'

    stamps = [_instant_of(p.get('fetched_at')) for p in published]
    stamps = [t for t in stamps if t is not None]
    held = sorted((_object_instant(n), n) for n in objects)
    reads = []
    for name, kind, horizon in (('early', 'refresh_0820', _EARLY_HORIZON),
                                ('late', 'refresh_0920', _LATE_HORIZON)):
        mine = [t for t in stamps if slot(t) == name]
        slot_objects = [(t, n) for t, n in held if slot(t) == name]
        if mine:
            cutoff = max(mine)
            match = [n for t, n in slot_objects if t == cutoff]
            reads.append(MorningRead(kind, cutoff, 'as_read' if match else 'vendor_revised',
                                     match[0] if match else None))
            continue
        before = [(t, n) for t, n in slot_objects if t < _at(session, horizon)]
        if before:
            cutoff, chosen = before[-1]
            reads.append(MorningRead(kind, cutoff, 'as_read', chosen))
        elif name == 'early':
            reads.append(MorningRead(kind, _at(session, _EARLY_DEFAULT), 'vendor_revised', None))
    reads.append(MorningRead('nightly_0930', _at(session, _NIGHTLY), 'vendor_revised', None))
    return reads


def prior_inputs(daily: pd.DataFrame, session: date) -> dict:
    """The stored close, open, atr_14 and atr_5 of the last market_data_daily
    row before `session` with a close (pure; Choice 10, the refresh's rule)."""
    def number(value):
        return float(value) if value is not None and pd.notna(value) else None

    rows = daily[(daily['date'] < session) & daily['close'].notna()]
    if rows.empty:
        return {'close': None, 'open': None, 'atr_14': None, 'atr_5': None}
    row = rows.sort_values('date').iloc[-1]
    return {key: number(row.get(key)) for key in ('close', 'open', 'atr_14', 'atr_5')}


def premarket_read(ticker: str, session: date, bars: pd.DataFrame, prior: dict, level_params,
                   cutoff: datetime, *, recorded_filter: Optional[dict] = None) -> dict:
    """One replay.premarket row: premarket_snapshot over the session's bars
    stamped from 04:00 ET and before `cutoff`, read at the cutoff. Status ok,
    or no_premarket_bars with every value NULL when the snapshot is None."""
    start = _at(session, clock(4))
    read = bars[(bars['ts'] >= start) & (bars['ts'] < cutoff)].reset_index(drop=True)
    snap = premarket_snapshot(
        ticker, session, read[['ts', 'open', 'high', 'low', 'close', 'volume']],
        prior, level_params, cutoff, recorded_filter=recorded_filter)
    basis_rows = read if 'inserted_at' in read else read.assign(inserted_at=pd.NaT)
    row = {'ticker': ticker, 'date': session, 'cutoff': cutoff,
           'status': 'ok' if snap is not None else 'no_premarket_bars',
           'prior_inputs': dict(prior), 'bars_basis': bars_basis(basis_rows)}
    for column in PREMARKET_COLUMNS:
        row[column] = None if snap is None else snap[column]
    return row


def _record_bars(data: bytes) -> pd.DataFrame:
    _header, bars = read_record(data)
    bars['ts'] = eastern_index_to_utc(pd.DatetimeIndex(bars['ts']))
    return bars


def premarket_rows(ticker: str, session: date, pull_bars: pd.DataFrame,
                   reads: Sequence[MorningRead], read_object: Callable[[str], bytes],
                   prior: dict, level_params, *,
                   recorded_filter: Optional[dict] = None) -> list[dict]:
    """The session's replay.premarket rows, each read from its own source:
    an as_read read from its object's bars, every other read (nightly_0930
    always) from the pull."""
    rows = []
    for read in reads:
        if read.bar_source == 'as_read':
            data = read_object(read.object_name)
            if data is None:
                raise replay_store.ReplayRowMissing(f'the as-read object {read.object_name} is gone')
            bars = _record_bars(data)
        else:
            bars = pull_bars
        row = premarket_read(ticker, session, bars, prior, level_params, read.cutoff,
                             recorded_filter=recorded_filter)
        row.update({'read_kind': read.read_kind, 'bar_source': read.bar_source,
                    'as_read_object': read.object_name})
        rows.append(row)
    return rows


PUBLISHED_SQL = (
    "SELECT ticker, analysis_date, run_kind, written_at, level_basis "
    "FROM premarket_analysis_history WHERE ticker = ANY(:tickers) "
    "AND analysis_date >= :first AND analysis_date <= :last "
    "AND run_kind IN ('scheduled', 'live')"
)
DAILY_SQL = (
    "SELECT date, open, close, atr_14, atr_5 FROM market_data_daily "
    "WHERE ticker = :t AND date < :last AND date >= :since ORDER BY date"
)
PREMARKET_ROW_COLUMNS = (
    'replay_run_id', 'ticker', 'date', 'read_kind', 'cutoff', 'bar_source', 'as_read_object',
    'status', *PREMARKET_COLUMNS, 'prior_inputs', 'bars_basis')
_JSON_PREMARKET = ('pre_filter_params', 'prior_inputs', 'bars_basis')
DELETE_PREMARKET_SQL = (
    "DELETE FROM replay.premarket WHERE replay_run_id = :r AND ticker = :t "
    "AND date >= :first AND date <= :last"
)
INSERT_PREMARKET_SQL = (
    "INSERT INTO replay.premarket (" + ", ".join(PREMARKET_ROW_COLUMNS) + ") VALUES ("
    + ", ".join(f"CAST(:{c} AS JSONB)" if c in _JSON_PREMARKET else ":" + c
                for c in PREMARKET_ROW_COLUMNS) + ")"
)
RUN_FIXED_SQL = (
    "UPDATE replay.runs SET status = 'fixed', bar_source = CAST(:bar_source AS JSONB), "
    "updated_at = NOW() WHERE replay_run_id = :r"
)
_DAILY_LOOKBACK_DAYS = 400


def _published_by(frame: pd.DataFrame) -> dict:
    """(ticker, session) -> the scheduled or live rows written before 09:30
    ET, each as {'fetched_at', 'run_kind', 'written_at'} (Decision 8)."""
    out: dict = {}
    for row in frame.itertuples(index=False):
        session = pd.Timestamp(row.analysis_date).date()
        written = require_aware(pd.Timestamp(row.written_at).to_pydatetime(), name='written_at')
        if written >= _at(session, clock(9, 30)):
            continue
        basis = row.level_basis
        if isinstance(basis, str):
            basis = json.loads(basis)
        premarket = (basis or {}).get('premarket') if isinstance(basis, dict) else None
        fetched = premarket.get('fetched_at') if isinstance(premarket, dict) else None
        out.setdefault((str(row.ticker), session), []).append(
            {'fetched_at': fetched, 'run_kind': row.run_kind, 'written_at': written})
    return out


def _db_value(column: str, value):
    if column in _JSON_PREMARKET:
        return None if value is None else json.dumps(value, sort_keys=True, default=str)
    item = getattr(value, 'item', None)
    if callable(item) and type(value).__module__ == 'numpy':
        return item()
    return value


def fix(run_id: str) -> int:
    """Apply the live data fixes to the run's bars (spec Design 4).

    Per ticker: one strict read of the live coverage rows of RULE_VERSION and
    one bounded strict daily read; per ticker and target month one strict
    read of the run's bars over the month's read window and one transaction
    replacing the run's flag and coverage rows of that ticker-month; per
    ticker-session one listing of its premarket-as-read objects; per ticker
    one transaction replacing its replay.premarket rows. Once a run: one
    strict read of the published history rows and load_level_params once a
    distinct session. Then replay.runs records the bar source of each
    session and status fixed."""
    import sqlalchemy  # noqa: PLC0415

    with replay_store.run_context(run_id):
        run = _load_run(run_id)
        if run is None:
            log.error('fix refused: no run %s in replay.runs', run_id)
            return 1
        if run['status'] not in ('pulled', 'fixed', 'compared'):
            log.error('fix refused: run %s is %s, not pulled', run_id, run['status'])
            return 1
        first, last = run['first_session'], run['last_session']
        requested = sessions_between(first, last)
        if not requested:
            log.error('fix refused: run %s (%s to %s) holds no exchange session',
                      run_id, first, last)
            return 1
        months = target_months(first, last)
        bucket = replay_store.replay_bucket()
        now = utc_now()
        code = code_version()
        engine = database.get_engine()
        published = _published_by(database.query_to_dataframe_strict(
            PUBLISHED_SQL, {'tickers': run['tickers'], 'first': first, 'last': last}))
        params = {s: load_level_params(database.query_to_dataframe_strict, run['tickers'], s)
                  for s in requested}
        bar_source: dict = {}
        for ticker in run['tickers']:
            live = database.query_to_dataframe_strict(LIVE_COVERAGE_SQL, {
                't': ticker, 'v': bar_prints.RULE_VERSION,
                'first': date(*months[0], 1), 'last': date(*months[-1], 1)})
            checked = {(pd.Timestamp(r.month).year, pd.Timestamp(r.month).month): _instant(r.checked_at)
                       for r in live.itertuples(index=False)}
            daily = database.query_to_dataframe_strict(DAILY_SQL, {
                't': ticker, 'last': last, 'since': first - timedelta(days=_DAILY_LOOKBACK_DAYS)})
            daily['date'] = [pd.Timestamp(d).date() for d in daily['date']]
            premarket: list[dict] = []
            for month in months:
                start, end = read_window(month)
                m_start, m_end = intraday_month_window(*month)
                bars = _read_replay_bars(run_id, ticker, start, end)
                cut = checked.get(month)
                flags, coverage = judge_replay_month(bars, month, cut, requested)
                _write_flags(engine, sqlalchemy, run_id, ticker, month, start, end, m_start, m_end,
                             bars, cut, flags, coverage, now, code)
                for session in (s for s in requested if (s.year, s.month) == month):
                    names = bucket.names(f'{replay_store.AS_READ_PREFIX}/{session.isoformat()}/{ticker}/')
                    reads = morning_reads(session, published.get((ticker, session), []), names)
                    rows = premarket_rows(ticker, session, bars, reads, bucket.read,
                                          prior_inputs(daily, session),
                                          params[session].get(ticker))
                    premarket.extend(rows)
                    bar_source.setdefault(session.isoformat(), {})[ticker] = reads[0].bar_source
            values = [{c: _db_value(c, {**row, 'replay_run_id': run_id}.get(c))
                       for c in PREMARKET_ROW_COLUMNS} for row in premarket]
            with engine.begin() as conn:
                conn.execute(sqlalchemy.text(DELETE_PREMARKET_SQL),
                             {'r': run_id, 't': ticker, 'first': first, 'last': last})
                if values:
                    conn.execute(sqlalchemy.text(INSERT_PREMARKET_SQL), values)
            log.info('fix premarket run=%s ticker=%s rows=%d no_premarket_bars=%d', run_id, ticker,
                     len(values), sum(v['status'] == 'no_premarket_bars' for v in values))
        database.execute_sql(RUN_FIXED_SQL, {
            'r': run_id, 'bar_source': json.dumps(bar_source, sort_keys=True)})
        return 0


def _write_flags(engine, sqlalchemy, run_id, ticker, month, start, end, m_start, m_end,
                 bars, cut, flags, coverage, now, code) -> None:
    """One transaction replacing the run's flag and coverage rows of one
    ticker-month."""
    key = {'r': run_id, 't': ticker, 'v': bar_prints.RULE_VERSION,
           'm_start': m_start, 'm_end': m_end}
    rows = [{
        'replay_run_id': run_id, 'ticker': ticker, 'interval': '1min',
        'ts': f.ts.to_pydatetime(), 'side': f.side,
        'rule_version': bar_prints.RULE_VERSION, 'print_kind': f.print_kind,
        'session_part': f.session_part, 'observed': float(f.observed),
        'reference': float(f.reference), 'bound': float(f.bound),
        'scale': float(f.scale), 'excess_bp': float(f.excess_bp),
        'read_start': start, 'read_end': end, 'detected_at': now, 'checked_at': now,
        'run_id': run_id, 'judged_with': f.judged_with,
    } for f in flags.itertuples(index=False)]
    read = bars if cut is None else bars[bars['ts'] < cut]
    cover = {
        'replay_run_id': run_id, 'ticker': ticker, 'interval': '1min',
        'ts': m_start, 'rule_version': bar_prints.RULE_VERSION,
        'month': date(month[0], month[1], 1), 'read_start': start, 'read_end': end,
        'params': json.dumps(dict(bar_prints.PARAMS), sort_keys=True),
        'bars_in_month': coverage['bars_in_month'],
        'bars_judged': coverage['bars_judged'],
        'first_judged_ts': _instant(coverage['first_judged_ts']),
        'last_judged_ts': _instant(coverage['last_judged_ts']),
        **{k: coverage[k] for k in coverage if k.startswith('flags_')},
        'bars_basis': json.dumps(bars_basis(read), sort_keys=True, default=str),
        'session_sha256': json.dumps(session_digests(read), sort_keys=True),
        'code_version': json.dumps(code, sort_keys=True),
        'run_id': run_id, 'checked_at': now, 'cut_at': coverage['cut_at'],
        'cut_source': coverage['cut_source'], 'full_pass': coverage['full_pass'],
    }
    with engine.begin() as conn:
        conn.execute(sqlalchemy.text(DELETE_FLAGS_SQL), key)
        conn.execute(sqlalchemy.text(DELETE_COVERAGE_SQL), key)
        if rows:
            conn.execute(sqlalchemy.text(INSERT_FLAGS_SQL), rows)
        conn.execute(sqlalchemy.text(INSERT_COVERAGE_SQL), cover)
    log.info('fix flags run=%s ticker=%s month=%04d-%02d flags=%d full_pass=%s cut=%s',
             run_id, ticker, month[0], month[1], len(rows), coverage['full_pass'],
             coverage['cut_source'])


# -- drop -----------------------------------------------------------------------------

# Children first: a history row references its run, a run its report.
DROP_STATEMENTS = (
    "DELETE FROM replay.insight_reports_history WHERE replay_run_id = :r",
    "DELETE FROM replay.insight_runs WHERE replay_run_id = :r",
    "DELETE FROM replay.insight_reports WHERE replay_run_id = :r",
    "DELETE FROM replay.premarket_analysis_history WHERE replay_run_id = :r",
    "DELETE FROM replay.premarket_analysis WHERE replay_run_id = :r",
    "DELETE FROM replay.strat_levels WHERE replay_run_id = :r",
    "DELETE FROM replay.premarket WHERE replay_run_id = :r",
    "DELETE FROM replay.intraday_bar_flags WHERE replay_run_id = :r",
    "DELETE FROM replay.intraday_bar_flag_coverage WHERE replay_run_id = :r",
    "DELETE FROM replay.intraday_bars WHERE replay_run_id = :r",
    "DELETE FROM replay.pulls WHERE replay_run_id = :r",
    "DELETE FROM replay.runs WHERE replay_run_id = :r",
)
COUNT_SQL = "SELECT " + ", ".join(
    f"(SELECT count(*) FROM {t} WHERE replay_run_id = :r) AS {t.split('.', 1)[1]}"
    for t in replay_store.REPLAY_TABLES)


def drop(run_id: str, *, commit: bool) -> int:
    """Count the run's rows in each replay table and its objects under
    replay/v1/<R>/ and print them; with `commit`, delete the rows in one
    transaction (children first, replay.runs last) and then the objects.
    Without it nothing is written. The owner's step only (spec Non-goals)."""
    import sqlalchemy  # noqa: PLC0415

    with replay_store.run_context(run_id):
        counts = database.query_to_dataframe_strict(COUNT_SQL, {'r': run_id}).iloc[0].to_dict()
        counts = {k: int(v) for k, v in counts.items()}
        bucket = replay_store.replay_bucket()
        names = bucket.names(f'{replay_store.OBJECT_PREFIX}/{run_id}/')
        print(json.dumps({'run': run_id, 'rows': counts, 'objects': len(names), 'commit': commit},
                         sort_keys=True))
        if not commit:
            log.info('drop run=%s: counted only (pass --commit to delete)', run_id)
            return 0
        with database.get_engine().begin() as conn:
            for statement in DROP_STATEMENTS:
                conn.execute(sqlalchemy.text(statement), {'r': run_id})
        for name in names:
            bucket.delete(name)
        log.info('drop run=%s: deleted %d rows and %d objects', run_id, sum(counts.values()),
                 len(names))
        return 0


# -- command line -------------------------------------------------------------------

def _date(text: str) -> date:
    return date.fromisoformat(text)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog='python -m gcp.replay_full_pull',
                                     description='FEAT-REPLAY-001: the full-pull replay')
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('pull', help='pull 1-minute bars into the replay store')
    p.add_argument('--run-id', required=True)
    p.add_argument('--tickers', required=True, help='comma separated: SPY,QQQ,IWM')
    p.add_argument('--from', dest='first', required=True, type=_date)
    p.add_argument('--to', dest='last', required=True, type=_date)
    f = sub.add_parser('fix', help='apply the live data fixes to the run (flags, premarket)')
    f.add_argument('--run-id', required=True)
    c = sub.add_parser('compare', help='compare the run with what was published')
    c.add_argument('--run-id', required=True)
    d = sub.add_parser('drop', help="count a run's rows and objects; --commit deletes them")
    d.add_argument('--run-id', required=True)
    d.add_argument('--commit', action='store_true')
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    args = _parser().parse_args(argv)
    try:
        with replay_store.run_context(args.run_id):
            if args.command == 'pull':
                return pull(args.run_id, [t for t in args.tickers.split(',') if t.strip()],
                            args.first, args.last, today=_today(), sleep=time.sleep)
            if args.command == 'fix':
                return fix(args.run_id)
            if args.command == 'compare':
                from gcp.replay_compare import compare  # noqa: PLC0415
                return compare(args.run_id)
            if args.command == 'drop':
                return drop(args.run_id, commit=args.commit)
    except replay_store.ReplayConfigError as exc:
        log.error('%s refused: %s', args.command, exc)
        return 2
    raise AssertionError(args.command)


if __name__ == '__main__':
    from lib.logging_config import setup_logging
    setup_logging()
    sys.exit(main())
