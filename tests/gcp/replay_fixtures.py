"""Loaders for tests/fixtures/replay_2026_11 (FEAT-REPLAY-001, spec Design 8).

The fixtures are the 2026-11-17 experiment's files, kept on origin at
spike/fullpull-replay-experiment-2026-11-17 (commit 8f237f9d2): each
ticker's whole sessions of 2026-11-13 and 2026-11-16 from the fresh pull
(vendor naive Eastern stamps, as the vendor sends them), the daily rows of
2026-11-12, 11-13 and 11-16, and the published brief rows' premarket basis.
sources.json names every source file, its sha256 and the read executions.
"""
from __future__ import annotations

import gzip
import json
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path

import pandas as pd

from lib.eastern_time import eastern_index_to_utc

FIXTURES = Path(__file__).resolve().parents[1] / 'fixtures' / 'replay_2026_11'
TICKERS = ('SPY', 'QQQ', 'IWM')
SESSIONS = (date(2026, 11, 13), date(2026, 11, 16))
BAR_COLUMNS = ('open', 'high', 'low', 'close', 'volume')


@lru_cache(maxsize=None)
def _raw_session(ticker: str, session: date) -> tuple:
    path = FIXTURES / f'{ticker}_{session.isoformat()}.json.gz'
    return tuple(json.loads(gzip.decompress(path.read_bytes())))


def eastern_bars(ticker: str, session: date) -> pd.DataFrame:
    """The session's bars as the vendor sent them: `ts` naive Eastern wall
    time, ascending, with open, high, low, close and volume."""
    frame = pd.DataFrame(list(_raw_session(ticker, session)))
    frame['ts'] = pd.to_datetime(frame['ts'])
    return frame[['ts', *BAR_COLUMNS]].sort_values('ts').reset_index(drop=True)


def fresh_bars(ticker: str, session: date) -> pd.DataFrame:
    """The session's bars with `ts` aware UTC instants through
    lib.eastern_time.eastern_index_to_utc, ascending."""
    frame = eastern_bars(ticker, session)
    frame['ts'] = eastern_index_to_utc(frame['ts'])
    return frame


def vendor_body(ticker: str, bars_eastern: pd.DataFrame) -> bytes:
    """A TIME_SERIES_INTRADAY JSON body holding `bars_eastern` (naive Eastern
    `ts`), keyed `Time Series (1min)` with stamps written as the vendor writes
    them (`YYYY-MM-DD HH:MM:SS`) and values as strings."""
    series = {}
    for row in bars_eastern.sort_values('ts', ascending=False).itertuples():
        series[pd.Timestamp(row.ts).strftime('%Y-%m-%d %H:%M:%S')] = {
            '1. open': f'{row.open:.4f}',
            '2. high': f'{row.high:.4f}',
            '3. low': f'{row.low:.4f}',
            '4. close': f'{row.close:.4f}',
            '5. volume': str(int(row.volume)),
        }
    body = {
        'Meta Data': {
            '1. Information': 'Intraday (1min) open, high, low, close prices and volume',
            '2. Symbol': ticker,
            '4. Interval': '1min',
            '6. Time Zone': 'US/Eastern',
        },
        'Time Series (1min)': series,
    }
    return json.dumps(body).encode()


@lru_cache(maxsize=None)
def _daily() -> tuple:
    return tuple(json.loads((FIXTURES / 'daily_rows.json').read_text()))


def daily_rows(ticker: str) -> pd.DataFrame:
    """The ticker's market_data_daily rows of 2026-11-12, 11-13 and 11-16
    (each the prior session of the next, and each session's own row with
    its pre_filter_params), `date` a datetime.date, ascending."""
    frame = pd.DataFrame([dict(r) for r in _daily() if r['ticker'] == ticker])
    frame['date'] = pd.to_datetime(frame['date']).dt.date
    return frame.sort_values('date').reset_index(drop=True)


def recorded_filter(ticker: str, session: date) -> dict:
    """gcp.premarket_brief._recorded_premarket_filter of the session row."""
    from gcp.premarket_brief import _recorded_premarket_filter

    rows = daily_rows(ticker)
    row = rows[rows['date'] == session].iloc[0]
    result = _recorded_premarket_filter(row['pre_filter_params'])
    if result is None:
        raise AssertionError(f'no recorded filter for {ticker} {session}')
    return result


@lru_cache(maxsize=None)
def _published() -> tuple:
    return tuple(json.loads((FIXTURES / 'published.json').read_text()))


def published_row(ticker: str, session: date) -> dict:
    """The published brief row (Decision 8: the latest scheduled or live
    history row written before 09:30 ET) with its basis premarket."""
    for row in _published():
        if row['ticker'] == ticker and row['analysis_date'] == session.isoformat():
            return dict(row)
    raise KeyError((ticker, session))


def published_cutoff(ticker: str, session: date) -> datetime:
    """The published basis's premarket.fetched_at, an aware instant."""
    return datetime.fromisoformat(published_row(ticker, session)['premarket']['fetched_at'])


def sources() -> dict:
    return json.loads((FIXTURES / 'sources.json').read_text())
