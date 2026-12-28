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
import re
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


# -- a recording database behind the write fence --------------------------------
#
# Statements reach a fake DBAPI connection through a real SQLAlchemy engine of
# the pg8000 dialect, so every gcp.database helper and every raw cursor runs
# its production path; the connection the engine makes is the replay store's
# fence around the fake, exactly as gcp.database builds it under a run.

# The dialect's own session statements, each a whole statement (lower case,
# spaces collapsed): a read that only contains one of these texts is the
# test's to answer.
_SESSION_ANSWERS = {
    'select pg_catalog.version()': (['version'], [('PostgreSQL 16.0 on x86_64-pc-linux-gnu',)]),
    'select current_schema()': (['current_schema'], [('public',)]),
    'show standard_conforming_strings': (['standard_conforming_strings'], [('on',)]),
    'show transaction isolation level': (['transaction_isolation'], [('read committed',)]),
    "select current_setting('transaction_isolation')": (['current_setting'], [('read committed',)]),
}


def _session_answer(sql: str):
    return _SESSION_ANSWERS.get(' '.join(sql.lower().split()).rstrip(';').rstrip())


class FakeCursor:
    def __init__(self, db):
        self.db = db
        self.description = None
        self.rowcount = 0
        self._rows: list = []

    def execute(self, sql, params=None, **kwargs):
        self.db.driver_log.append(sql)
        columns, rows = self.db.answer(sql, params)
        self.description = ([(c, 25, None, None, None, None, None) for c in columns]
                            if columns is not None else None)
        self._rows = list(rows)
        self.rowcount = self.db.rowcount(sql, params) if columns is None else len(self._rows)
        return self

    def executemany(self, sql, rows):
        self.db.driver_log.append(sql)
        self.db.executemany_log.append((sql, list(rows)))
        self.description, self._rows = None, []
        self.rowcount = len(rows)

    def fetchone(self):
        return self._rows.pop(0) if self._rows else None

    def fetchall(self):
        rows, self._rows = self._rows, []
        return rows

    def fetchmany(self, size=None):
        if size is None:
            return self.fetchall()
        rows, self._rows = self._rows[:size], self._rows[size:]
        return rows

    def close(self):
        pass


class FakeDriverConnection:
    def __init__(self, db):
        self.db = db
        self.py_types = {str: 'text'}
        self.autocommit = False

    def cursor(self):
        return FakeCursor(self)

    def commit(self):
        self.db.commits += 1

    def rollback(self):
        self.db.rollbacks += 1

    def close(self):
        pass

    # FakeCursor reaches the database through its connection
    @property
    def driver_log(self):
        return self.db.driver_log

    @property
    def executemany_log(self):
        return self.db.executemany_log

    def answer(self, sql, params):
        return self.db.answer(sql, params)

    def rowcount(self, sql, params):
        return self.db.rowcount(sql, params)


class RecordingDb:
    """`routes` is a list of (substring, fn(sql, params) -> (columns, rows));
    the first route whose substring is in a SELECT answers it. A SELECT no
    route answers raises, so a read nobody expected fails the test.

    `driver_log` holds every statement text that reached the driver,
    `statements` every statement as SQLAlchemy executed it, with its
    parameters by name: (text with :names, params dict)."""

    def __init__(self, routes=(), tables=None):
        self.routes = list(routes)
        self.tables = dict(tables or {})
        self.driver_log: list[str] = []
        self.executemany_log: list = []
        self.statements: list[tuple[str, dict]] = []
        self.commits = 0
        self.rollbacks = 0
        self.connections: list = []
        self.deleted = 0

    def answer(self, sql, params):
        low = ' '.join(sql.lower().split())
        session = _session_answer(sql)
        if session is not None:
            return session
        if low.startswith(('select', 'with', '(select')):
            for needle, fn in self.routes:
                if needle.lower() in low:
                    return fn(sql, params)
            raise AssertionError(f'unexpected read: {sql[:300]}')
        if 'returning' in low:
            return ['id'], [(1,)]
        return None, []

    def rowcount(self, sql, params):
        return self.deleted if sql.lstrip().upper().startswith('DELETE') else 0

    def writes(self) -> list[str]:
        from gcp.replay_store import write_targets

        return [s for s in self.driver_log if write_targets(s)]

    def install(self, monkeypatch):
        import sqlalchemy

        import gcp.database as database
        from gcp import replay_store

        db = self

        def creator():
            raw = FakeDriverConnection(db)
            run = replay_store.current_run()
            conn = raw if run is None else replay_store.fence(raw, run)
            db.connections.append(conn)
            return conn

        engine = sqlalchemy.create_engine('postgresql+pg8000://', creator=creator)
        monkeypatch.setattr(engine.dialect, 'initialize', lambda conn: None)
        database._refuse_unfenced_checkouts(engine)

        @sqlalchemy.event.listens_for(engine, 'before_execute')
        def _record(conn, clause, multiparams, params, execution_options):
            if isinstance(clause, str):
                db.statements.append((clause, dict(params or {})))
                return
            compiled = clause.compile(dialect=engine.dialect)
            bound = dict(compiled.params)
            if multiparams:
                rows = list(multiparams)
                if len(rows) == 1 and isinstance(rows[0], (list, tuple)):
                    rows = list(rows[0])
                if rows and all(isinstance(m, dict) for m in rows):
                    bound = ({'_rows': [dict(m) for m in rows]} if len(rows) > 1
                             else {**bound, **rows[0]})
            if params:
                bound.update(params)
            db.statements.append((str(compiled), bound))

        monkeypatch.setattr(database, '_engine', engine)
        monkeypatch.setattr(database, '_REFLECTED_TABLES', {})
        tables = self.tables

        def reflect(meta, bind=None, schema=None, only=None, **kw):
            for name in only or ():
                key = f'{schema}.{name}' if schema else name
                if key not in tables:
                    raise AssertionError(f'reflection of an unexpected table {key}')
                sqlalchemy.Table(name, meta, *[sqlalchemy.Column(c, t) for c, t in tables[key]],
                                 schema=schema)

        monkeypatch.setattr(sqlalchemy.MetaData, 'reflect', reflect)
        return engine

    def inserted_rows(self, table: str) -> list[dict]:
        """Rows of every multi-row INSERT into `table`, read from the
        compiled parameters (`<column>_m<i>`)."""
        import re as _re

        out = []
        for text, params in self.statements:
            if not _re.match(rf'\s*INSERT INTO {_re.escape(table)}\b', text):
                continue
            rows: dict[int, dict] = {}
            for key, value in params.items():
                m = _re.match(r'(.+)_m(\d+)$', key)
                if m:
                    rows.setdefault(int(m.group(2)), {})[m.group(1)] = value
            if rows:
                out.extend(rows[i] for i in sorted(rows))
            elif '_rows' in params:
                out.extend(dict(r) for r in params['_rows'])
            else:
                out.append(dict(params))
        return out


def bar_table_columns():
    import sqlalchemy as sa

    return [('replay_run_id', sa.Text), ('ticker', sa.String(10)), ('interval', sa.String(5)),
            ('ts', sa.DateTime(timezone=True)), ('open', sa.Float), ('high', sa.Float),
            ('low', sa.Float), ('close', sa.Float), ('volume', sa.BigInteger),
            ('data_source', sa.String(50)), ('inserted_at', sa.DateTime(timezone=True))]


# -- the database below gcp.database and model_routing.connect() ---------------
#
# For a whole job run (the brief, the insight): gcp.database builds its own
# engine in direct mode (DB_HOST), with the driver's connect patched to a
# recording fake, so the write fence, the checkout guard, the reflection cache
# and every helper run their production path; lib.agents.model_routing
# .connect() reaches psycopg2.connect, patched the same way. Nothing above
# the driver is replaced.

_SCHEMA = Path(__file__).resolve().parents[2] / 'gcp' / 'schema.sql'
_TYPE_WORDS = ('TEXT', 'VARCHAR', 'CHAR', 'CHARACTER', 'INTEGER', 'INT', 'SMALLINT', 'BIGINT',
               'SERIAL', 'BIGSERIAL', 'NUMERIC', 'DECIMAL', 'REAL', 'DOUBLE', 'FLOAT',
               'BOOLEAN', 'BOOL', 'DATE', 'TIMESTAMPTZ', 'TIMESTAMP', 'TIME', 'JSONB', 'JSON',
               'UUID', 'BYTEA', 'INTERVAL', 'VECTOR')


def _sa_type(declared: str):
    import sqlalchemy as sa
    from sqlalchemy.dialects import postgresql

    word = declared.split('(')[0].split()[0].upper()
    if declared.replace(' ', '').endswith('[]'):
        return postgresql.ARRAY(_sa_type(declared.rstrip()[:-2].rstrip()))
    if word in ('INTEGER', 'INT', 'SMALLINT', 'SERIAL'):
        return sa.Integer()
    if word in ('BIGINT', 'BIGSERIAL'):
        return sa.BigInteger()
    if word in ('NUMERIC', 'DECIMAL'):
        return sa.Numeric()
    if word in ('REAL', 'DOUBLE', 'FLOAT'):
        return sa.Float()
    if word in ('BOOLEAN', 'BOOL'):
        return sa.Boolean()
    if word == 'DATE':
        return sa.Date()
    if word == 'TIMESTAMPTZ' or 'WITH TIME ZONE' in declared.upper():
        return sa.DateTime(timezone=True)
    if word == 'TIMESTAMP':
        return sa.DateTime()
    if word == 'TIME':
        return sa.Time()
    if word == 'JSONB':
        return postgresql.JSONB()
    if word == 'JSON':
        return sa.JSON()
    return sa.Text()


# A column's declared type: one word or a known two-word name, its
# arguments (commas included, as in NUMERIC(12,4)), WITH(OUT) TIME ZONE, and
# any array brackets.
_DECLARED_TYPE = re.compile(
    r'(?:DOUBLE\s+PRECISION|CHARACTER\s+VARYING|[A-Za-z_][A-Za-z0-9_]*)'
    r'(?:\s*\([^)]*\))?(?:\s+WITH(?:OUT)?\s+TIME\s+ZONE)?(?:\s*\[\s*\])*', re.I)
_COLUMN = re.compile(r'^\s+"?([a-z_][a-z0-9_]*)"?\s+(\S.*)$')
_ADDED = re.compile(r'ADD COLUMN (?:IF NOT EXISTS )?"?([a-z_][a-z0-9_]*)"?\s+', re.I)


def _declared_type(text: str):
    m = _DECLARED_TYPE.match(text)
    if m is None or re.match(r'[A-Za-z_]+', m.group(0)).group(0).upper() not in _TYPE_WORDS:
        return None
    return ' '.join(m.group(0).split())


@lru_cache(maxsize=None)
def _schema_tables() -> dict:
    tables: dict = {}
    creating = altering = None
    for line in _SCHEMA.read_text().splitlines():
        code = line.split('--', 1)[0]
        create = re.match(r'\s*CREATE TABLE (?:IF NOT EXISTS )?([a-z_][a-z0-9_.]*)\s*\(', code, re.I)
        if create:
            creating = create.group(1).lower()
            tables.setdefault(creating, {})
            continue
        if creating is not None:
            if line.startswith(')'):
                creating = None
                continue
            m = _COLUMN.match(code)
            kind = _declared_type(m.group(2)) if m else None
            if kind is not None:
                tables[creating].setdefault(m.group(1), kind)
            continue
        alter = re.match(r'\s*ALTER TABLE (?:IF EXISTS )?(?:ONLY )?([a-z_][a-z0-9_.]*)\b(.*)', code, re.I)
        if alter:
            altering, code = alter.group(1).lower(), alter.group(2)
        if altering is not None:
            for m in _ADDED.finditer(code):
                kind = _declared_type(code[m.end():])
                if kind is not None:
                    tables.setdefault(altering, {}).setdefault(m.group(1), kind)
            if ';' in code:
                altering = None
    return tables


def schema_columns(table: str) -> list:
    """(name, SQLAlchemy type) of each column gcp/schema.sql gives `table`
    (its CREATE TABLE and every ALTER TABLE ... ADD COLUMN), in order."""
    declared = _schema_tables().get(table)
    if not declared:
        raise AssertionError(f'gcp/schema.sql creates no table {table}')
    return [(name, _sa_type(kind)) for name, kind in declared.items()]


# pandas.read_sql's has_table lookup, as SQLAlchemy's PostgreSQL dialect
# writes it, matched as a whole statement (spaces collapsed).
_CATALOG_LOOKUP = re.compile(
    r'SELECT pg_catalog\.pg_class\.relname FROM pg_catalog\.pg_class JOIN pg_catalog\.pg_namespace '
    r'ON pg_catalog\.pg_namespace\.oid = pg_catalog\.pg_class\.relnamespace '
    r'WHERE pg_catalog\.pg_class\.relname IN \(__\[POSTCOMPILE_table_names\]\) '
    r'AND pg_catalog\.pg_class\.relkind = ANY \(ARRAY\[[^\]]*\]\) '
    r'AND pg_catalog\.pg_table_is_visible\(pg_catalog\.pg_class\.oid\) '
    r'AND pg_catalog\.pg_namespace\.nspname != %s::VARCHAR')


class _DriverCursor(FakeCursor):
    def executemany(self, sql, rows):
        rows = list(rows)
        self.db.record_many(sql, rows)
        super().executemany(sql, rows)


class _DriverConnection(FakeDriverConnection):
    def __init__(self, db, channel):
        super().__init__(db)
        self.channel = channel

    def cursor(self):
        return _DriverCursor(self)

    def answer(self, sql, params):
        return self.db.answer(sql, params, channel=self.channel)

    def record_many(self, sql, rows):
        self.db.record_many(sql, rows, channel=self.channel)


class DriverDb:
    """`answer(sql, params, channel=...)` answers each statement as its
    caller wrote it: through SQLAlchemy the text with :names and a dict of
    the bound values, on a raw cursor the driver's text and parameters. It
    returns a DataFrame, a (columns, rows) pair, or None (no result set). It
    is called for an executemany too, with the rows, and its answer is not
    used. Three kinds of statement, each matched as a whole statement, are
    answered here and only recorded: the dialect's session statements on a
    new connection, the pool's pre-ping, and pandas' table lookup before
    each read (no table of that name).

    The record:
      statements       (channel, sql as written, params) of every statement
                       that reached a driver; channel 'engine' for
                       gcp.database's engine, 'connect' for model_routing
                       .connect()
      driver_log       every statement text as the driver got it
      executemany_log  (driver text, rows) of every executemany
      refused          every ReplayWriteRefused raised while installed (the
                       fence, a helper's table check, a replay path's own),
                       a swallowed one included
      connections      every driver connection made (the fenced wrapper
                       when a run was set)
    """

    def __init__(self, answer, rowcount=None):
        import threading

        self.answer_fn = answer
        self.rowcount_fn = rowcount
        self.statements: list = []
        self.driver_log: list = []
        self.executemany_log: list = []
        self.refused: list = []
        self.connections: list = []
        self.commits = 0
        self.rollbacks = 0
        self.catalog_lookups = 0
        self.pings = 0
        self.session_statements = 0
        self._pending = threading.local()

    # what the fake driver asks
    def _written(self, sql, params):
        pending = getattr(self._pending, 'statement', None)
        self._pending.statement = None
        if pending is not None and pending[0] == sql:
            return pending[1], pending[2]
        return sql, params

    def answer(self, sql, params, channel='engine'):
        written, named = self._written(sql, params)
        self.statements.append((channel, written, named))
        session = _session_answer(written)
        if session is not None:
            self.session_statements += 1   # the dialect's, on a new connection
            return session
        if written.strip() in (';', 'SELECT 1', 'select 1'):
            self.pings += 1   # the pool's pre-ping on a checkout
            return None, []
        if _CATALOG_LOOKUP.fullmatch(' '.join(written.split())):
            # pandas.read_sql asks whether its text names a table before
            # every read (pandas.io.sql.read_sql, has_table): none does.
            self.catalog_lookups += 1
            return ['relname'], []
        out = self.answer_fn(written, named, channel=channel)
        reads = written.lstrip().lstrip('(').lstrip().upper().startswith(('SELECT', 'WITH'))
        if out is None:
            return ([], []) if reads else (None, [])
        if isinstance(out, pd.DataFrame):
            if len(out.columns) == 0 and not reads:
                return None, []
            return list(out.columns), [tuple(r) for r in out.itertuples(index=False, name=None)]
        return out

    def record_many(self, sql, rows, channel='engine'):
        written, named = self._written(sql, rows)
        self.statements.append((channel, written, named))
        self.answer_fn(written, named, channel=channel)

    def rowcount(self, sql, params):
        if self.rowcount_fn is not None:
            return self.rowcount_fn(sql, params)
        verb = sql.lstrip().split(None, 1)[0].upper() if sql.strip() else ''
        return 1 if verb in ('INSERT', 'UPDATE', 'DELETE', 'MERGE') else 0

    # the record
    @property
    def texts(self) -> list:
        return [text for _channel, text, _params in self.statements]

    def writes(self) -> list:
        from gcp.replay_store import write_targets

        return [s for s in self.driver_log if write_targets(s)]

    def _connection(self, channel):
        conn = _DriverConnection(self, channel)
        self.connections.append(conn)
        return conn

    def _before_cursor(self, conn, cursor, statement, parameters, context, executemany):
        from sqlalchemy.sql.elements import TextClause

        compiled = getattr(context, 'compiled', None)
        if compiled is None:
            self._pending.statement = (statement, statement, parameters)
            return
        clause = compiled.statement
        written = clause.text if isinstance(clause, TextClause) else str(compiled)
        bound = list(getattr(context, 'compiled_parameters', None) or [{}])
        named = dict(bound[0]) if len(bound) == 1 else {'_rows': [dict(b) for b in bound]}
        self._pending.statement = (statement, written, named)

    def install(self, monkeypatch):
        import pg8000
        import pg8000.dbapi
        import sqlalchemy

        import gcp.database as database
        import lib.agents.model_routing as routing
        from gcp import replay_store

        for var in ('CLOUD_SQL_URL', 'CLOUD_SQL_CONNECTION_NAME'):
            monkeypatch.delenv(var, raising=False)
        for var, value in (('DB_HOST', 'replay-test.invalid'), ('DB_PORT', '5432'),
                           ('DB_USER', 'replay_test'), ('DB_PASS', 'unused'),
                           ('DB_NAME', 'trading')):
            monkeypatch.setenv(var, value)
        monkeypatch.setattr(database, '_engine', None)
        monkeypatch.setattr(database, '_REFLECTED_TABLES', {})
        db = self
        monkeypatch.setattr(pg8000.dbapi, 'connect', lambda *a, **k: db._connection('engine'))
        monkeypatch.setattr(pg8000, 'connect', lambda *a, **k: db._connection('engine'))
        monkeypatch.setattr(routing.psycopg2, 'connect', lambda *a, **k: db._connection('connect'))
        real_build = database._build_engine

        def build():
            engine = real_build()
            sqlalchemy.event.listen(engine, 'before_cursor_execute', db._before_cursor)
            return engine
        monkeypatch.setattr(database, '_build_engine', build)

        # Every refusal is counted where it is made (the driver fence, a
        # helper's table check, a replay path's own refusal), so one a
        # handler swallowed still fails the test.
        real_init = replay_store.ReplayWriteRefused.__init__

        def counted(exc, *a, **k):
            real_init(exc, *a, **k)
            db.refused.append(exc)
        monkeypatch.setattr(replay_store.ReplayWriteRefused, '__init__', counted)

        def reflect(meta, bind=None, schema=None, only=None, **kw):
            for name in only or ():
                key = f'{schema}.{name}' if schema else name
                sqlalchemy.Table(name, meta, *[sqlalchemy.Column(c, t) for c, t in schema_columns(key)],
                                 schema=schema)
        monkeypatch.setattr(sqlalchemy.MetaData, 'reflect', reflect)
        return self


# -- a create-only bucket ------------------------------------------------------

class _Blob:
    def __init__(self, storage, name):
        self.storage, self.name = storage, name

    def upload_from_string(self, data, if_generation_match=None, retry=None, **kwargs):
        from google.api_core.exceptions import PreconditionFailed

        self.storage.uploads.append((self.name, if_generation_match, retry))
        if self.storage.fail_writes:
            raise RuntimeError('bucket write failed (test)')
        if if_generation_match == 0 and self.name in self.storage.objects:
            raise PreconditionFailed(f'{self.name} exists')
        self.storage.objects[self.name] = bytes(data)

    def download_as_bytes(self):
        from google.api_core.exceptions import NotFound

        if self.name not in self.storage.objects:
            raise NotFound(self.name)
        return self.storage.objects[self.name]

    def delete(self, **kwargs):
        from google.api_core.exceptions import NotFound

        self.storage.deletes.append(self.name)
        if self.name not in self.storage.objects:
            raise NotFound(self.name)
        del self.storage.objects[self.name]


class FakeStorage:
    """A google.cloud.storage client double: one bucket, create-only writes
    honoured, listings by prefix."""

    def __init__(self):
        self.objects: dict[str, bytes] = {}
        self.uploads: list = []
        self.listings: list[str] = []
        self.deletes: list[str] = []
        self.fail_writes = False

    def bucket(self, name):
        storage = self

        class _Bucket:
            def blob(self, blob_name):
                return _Blob(storage, blob_name)
        return _Bucket()

    def list_blobs(self, bucket, prefix=None):
        self.listings.append(prefix)
        return [type('B', (), {'name': n})() for n in sorted(self.objects) if n.startswith(prefix)]


def install_bucket(monkeypatch, storage: FakeStorage):
    from gcp import replay_store

    monkeypatch.setattr(replay_store, 'replay_bucket',
                        lambda: replay_store.ReplayBucket('gs://replay-test', client=storage))
    return storage


# -- the vendor ----------------------------------------------------------------

class VendorResponse:
    def __init__(self, body: bytes, status: int = 200, url: str = ''):
        self.content = body
        self.status_code = status
        self.url = url

    def raise_for_status(self):
        import requests

        if self.status_code >= 400:
            raise requests.HTTPError(f'{self.status_code} Server Error for url: {self.url}')

    def json(self):
        import json as _json

        return _json.loads(self.content)


class Vendor:
    """requests.get double for TIME_SERIES_INTRADAY: `answers` maps
    (symbol, month) to a body (bytes), a VendorResponse, or an exception
    instance to raise. Every call's params are kept."""

    def __init__(self, answers):
        self.answers = dict(answers)
        self.calls: list[dict] = []

    def __call__(self, url, params=None, timeout=None, **kwargs):
        self.calls.append(dict(params or {}))
        key = (params['symbol'], params['month'])
        if key not in self.answers:
            raise AssertionError(f'unexpected vendor call {key}')
        answer = self.answers[key]
        if isinstance(answer, BaseException):
            raise answer
        if isinstance(answer, VendorResponse):
            return answer
        return VendorResponse(answer)


def one_bar_body(ticker: str, eastern_stamp: str, price: float = 100.0) -> bytes:
    frame = pd.DataFrame([{'ts': pd.Timestamp(eastern_stamp), 'open': price, 'high': price,
                           'low': price, 'close': price, 'volume': 1}])
    return vendor_body(ticker, frame)
