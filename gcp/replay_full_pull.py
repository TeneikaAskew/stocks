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
from datetime import date, datetime, time as clock
from typing import Callable, Optional, Sequence

import pandas as pd

from gcp import database, replay_store
from gcp.bar_recompute import ALLOWED_TICKERS, code_version
from gcp.fetchers.fetch_alphavantage_intraday import (
    FETCH_OK, _av_cfg, fetch_month, get_api_keys,
)
from gcp.fetchers.fetch_market_data import minute_bars_request
from gcp.fetchers.intraday_bar_flags import read_window
from lib.eastern_time import (
    eastern_bounds_utc, eastern_index_to_utc, market_today, sessions_between, utc_now,
)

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
    IWM, `last` after today, `first` after `last`, the database not
    configured, no API key, no bucket, a run id already in replay.runs with
    other parameters. A month already recorded `success` for the run is not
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
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    args = _parser().parse_args(argv)
    try:
        with replay_store.run_context(args.run_id):
            if args.command == 'pull':
                return pull(args.run_id, [t for t in args.tickers.split(',') if t.strip()],
                            args.first, args.last, today=_today(), sleep=time.sleep)
    except replay_store.ReplayConfigError as exc:
        log.error('%s refused: %s', args.command, exc)
        return 2
    raise AssertionError(args.command)


if __name__ == '__main__':
    from lib.logging_config import setup_logging
    setup_logging()
    sys.exit(main())
