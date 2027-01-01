"""FEAT-REPLAY-001 on a real Postgres built from gcp/schema.sql (D1, D6, D7).

Run as CI does (`integration-tests`, .github/workflows/backtest-pipeline.yml):
DB_HOST, DB_PORT, DB_USER, DB_PASS and DB_NAME name a throwaway database
with gcp/schema.sql applied. The replay role is created here with a
test-only password when absent, and given gcp/queries/replay_role_grants.sql.
"""
from __future__ import annotations

import os
import uuid
from pathlib import Path

import pytest
import sqlalchemy

ROOT = Path(__file__).resolve().parents[2]
GRANTS = ROOT / 'gcp' / 'queries' / 'replay_role_grants.sql'
ROLE = 'replay_writer'
ROLE_TEST_PASSWORD = 'replay-integration-test-only'
LIVE_SEQUENCES = ('premarket_analysis_id_seq', 'premarket_analysis_history_id_seq',
                  'insight_reports_history_id_seq')

# The mirrors: replay table, live table, the columns the mirror adds.
MIRRORS = (
    ('intraday_bars', 'market_data_intraday', {'replay_run_id'}),
    ('intraday_bar_flags', 'intraday_bar_flags', {'replay_run_id', 'judged_with'}),
    ('intraday_bar_flag_coverage', 'intraday_bar_flag_coverage',
     {'replay_run_id', 'cut_at', 'cut_source', 'full_pass'}),
    ('premarket_analysis', 'premarket_analysis', {'replay_run_id'}),
    ('premarket_analysis_history', 'premarket_analysis_history', {'replay_run_id'}),
    ('strat_levels', 'strat_levels', {'replay_run_id'}),
    ('insight_runs', 'insight_runs', {'replay_run_id'}),
    ('insight_reports', 'insight_reports', {'replay_run_id'}),
    ('insight_reports_history', 'insight_reports_history', {'replay_run_id'}),
)


def _apply_grants(conn) -> None:
    exists = conn.execute(sqlalchemy.text(
        'SELECT 1 FROM pg_roles WHERE rolname = :r'), {'r': ROLE}).first()
    if not exists:
        conn.execute(sqlalchemy.text(
            f"CREATE ROLE {ROLE} LOGIN PASSWORD '{ROLE_TEST_PASSWORD}'"))
    code = '\n'.join(line.split('--', 1)[0] for line in GRANTS.read_text().splitlines())
    for stmt in code.split(';'):
        if stmt.strip():
            conn.execute(sqlalchemy.text(stmt.strip()))


@pytest.fixture(scope='module')
def role_engine(db_engine):
    with db_engine.begin() as conn:
        _apply_grants(conn)
    url = sqlalchemy.URL.create(
        'postgresql+pg8000', username=ROLE, password=ROLE_TEST_PASSWORD,
        host=os.environ['DB_HOST'], port=int(os.environ.get('DB_PORT', '5432')),
        database=os.environ['DB_NAME'])
    engine = sqlalchemy.create_engine(url)
    yield engine
    engine.dispose()


def _last_values(conn) -> dict:
    return {s: conn.execute(sqlalchemy.text(f'SELECT last_value, is_called FROM {s}')).one()
            for s in LIVE_SEQUENCES}


def _delete_run(conn, run_id: str) -> None:
    for table in ('insight_reports_history', 'insight_runs', 'insight_reports',
                  'premarket_analysis_history', 'premarket_analysis', 'strat_levels'):
        conn.execute(sqlalchemy.text(
            f'DELETE FROM replay.{table} WHERE replay_run_id = :r'), {'r': run_id})


def test_replay_inserts_use_replay_ids_under_the_replay_role(db_engine, role_engine):
    run_id = f'it-{uuid.uuid4().hex[:12]}'
    with db_engine.connect() as conn:
        before = _last_values(conn)
    try:
        with role_engine.begin() as conn:
            pa = conn.execute(sqlalchemy.text(
                "INSERT INTO replay.premarket_analysis (replay_run_id, analysis_date, ticker, run_kind) "
                "VALUES (:r, DATE '2026-11-16', 'SPY', 'replay') RETURNING id"), {'r': run_id}).scalar()
            pah = conn.execute(sqlalchemy.text(
                "INSERT INTO replay.premarket_analysis_history "
                "(replay_run_id, analysis_date, ticker, run_kind, triggered_by) "
                "VALUES (:r, DATE '2026-11-16', 'SPY', 'replay_refresh', :t) RETURNING id"),
                {'r': run_id, 't': f'replay:{run_id}'}).scalar()
            run = conn.execute(sqlalchemy.text(
                "INSERT INTO replay.insight_runs (replay_run_id, ticker, status, trigger) "
                "VALUES (:r, 'SPY', 'running', 'scheduled') RETURNING id"), {'r': run_id}).scalar()
            irh = conn.execute(sqlalchemy.text(
                "INSERT INTO replay.insight_reports_history "
                "(replay_run_id, insight_run_id, ticker, as_of, report, run_kind, triggered_by) "
                "VALUES (:r, :run, 'SPY', TIMESTAMPTZ '2026-11-16 13:45:00+00', '{}'::jsonb, "
                "'replay_refresh', :t) RETURNING id"),
                {'r': run_id, 'run': run, 't': f'replay:{run_id}'}).scalar()
        assert all(isinstance(v, int) for v in (pa, pah, irh))
        with db_engine.connect() as conn:
            assert _last_values(conn) == before
        with pytest.raises(sqlalchemy.exc.ProgrammingError, match='permission denied'):
            with role_engine.begin() as conn:
                conn.execute(sqlalchemy.text(
                    "INSERT INTO public.premarket_analysis (analysis_date, ticker) "
                    "VALUES (DATE '2026-11-16', 'SPY')"))
        with role_engine.connect() as conn:
            assert conn.execute(sqlalchemy.text(
                'SELECT count(*) FROM public.market_data_daily')).scalar() >= 0
    finally:
        with db_engine.begin() as conn:
            _delete_run(conn, run_id)


def _columns(conn, schema: str, table: str) -> set:
    rows = conn.execute(sqlalchemy.text(
        'SELECT column_name, data_type, is_nullable FROM information_schema.columns '
        'WHERE table_schema = :s AND table_name = :t'), {'s': schema, 't': table}).all()
    return {tuple(r) for r in rows}


def test_every_mirror_holds_the_live_columns(db_engine):
    with db_engine.connect() as conn:
        for replay, live, added in MIRRORS:
            mirror = _columns(conn, 'replay', replay)
            base = _columns(conn, 'public', live)
            assert base, live
            extra = {c for c in mirror if c[0] in added}
            assert {c[0] for c in extra} == added, replay
            assert mirror - extra == base, replay


# -- #2077 gap 3: one run's writes never touch another run's rows ----------------

def _replay_rows(conn, table: str, run_id: str) -> list:
    rows = conn.execute(sqlalchemy.text(
        f'SELECT * FROM replay.{table} WHERE replay_run_id = :r ORDER BY 1, 2, 3'),
        {'r': run_id}).mappings().all()
    return [{k: (str(v) if v is not None else None) for k, v in dict(r).items()} for r in rows]


def _brief_for(session, trigger):
    return {
        'analysis_date': session, 'llm_overview': None, 'llm_orb_explanation': None,
        'tickers': {'SPY': {
            'price': 754.37, 'rsi': 50.0, 'signal_status': 'NEUTRAL', 'strat_candle': '2U',
            'strat_combo': '', 'playbook': f'CALLS above {trigger:.2f}',
            'calls_trigger_name': 'PMK_H', 'calls_trigger_price': trigger,
            'calls_stop_name': 'PMK_L', 'calls_stop_price': 747.96,
            'puts_trigger_name': 'PMK_L', 'puts_trigger_price': 747.96,
            'puts_stop_name': 'PMK_H', 'puts_stop_price': trigger,
            'level_basis': {'premarket_status': 'ok',
                            'premarket': {'date': str(session), 'fetched_at': '2026-11-16T13:20:58+00:00',
                                          'pre_high': trigger, 'pre_low': 747.96}},
        }}}


def _level_map(session, price):
    from lib.strat_levels import LevelMap, StratLevel

    return LevelMap(ticker='SPY', as_of=f'{session}T13:30:00+00:00', current_price=price,
                    levels=[StratLevel(name='PDH', price=price, timeframe='day', level_type='high')])


def test_a_second_run_leaves_the_first_runs_brief_rows(db_engine, monkeypatch):
    from datetime import date, datetime, timezone

    from gcp import premarket_brief as pb
    from gcp import replay_store
    from lib.strat_levels import persist_level_map

    session = date(2026, 11, 16)
    monkeypatch.setenv('BRIEF_AS_OF', session.isoformat())
    today = datetime(2026, 11, 16, 13, 30, tzinfo=timezone.utc)
    runs = (f'r-one-{uuid.uuid4().hex[:6]}', f'r-two-{uuid.uuid4().hex[:6]}')
    tables = ('premarket_analysis', 'premarket_analysis_history', 'strat_levels')

    import gcp.database as database

    def write(run_id, price):
        # A run's connections are fenced for it: the engine is built inside
        # the run, as the replay job builds it.
        monkeypatch.setattr(database, '_engine', None)
        with replay_store.run_context(run_id):
            engine = database.get_engine()
            try:
                pb.persist_to_cloud_sql(_brief_for(session, price), allow_update=True,
                                        run_kind='replay_refresh', triggered_by=f'replay:{run_id}')
                raw = engine.raw_connection()
                try:
                    persist_level_map(_level_map(session, price), raw, source_data_as_of=today,
                                      today=today, replay_run_id=run_id)
                    raw.commit()
                finally:
                    raw.close()
            finally:
                engine.dispose()
                monkeypatch.setattr(database, '_engine', None)

    try:
        write(runs[0], 752.90)
        with db_engine.connect() as conn:
            first = {t: _replay_rows(conn, t, runs[0]) for t in tables}
        assert all(first[t] for t in tables), first
        write(runs[1], 754.38)
        write(runs[1], 755.00)
        with db_engine.connect() as conn:
            assert {t: _replay_rows(conn, t, runs[0]) for t in tables} == first
            second = conn.execute(sqlalchemy.text(
                'SELECT count(*), max(calls_trigger_price) FROM replay.premarket_analysis '
                'WHERE replay_run_id = :r'), {'r': runs[1]}).one()
            assert tuple(second) == (1, 755.0)
            history = conn.execute(sqlalchemy.text(
                'SELECT count(*) FROM replay.premarket_analysis_history WHERE replay_run_id = :r'),
                {'r': runs[1]}).scalar()
            assert history == 2
            live = conn.execute(sqlalchemy.text(
                "SELECT count(*) FROM premarket_analysis WHERE analysis_date = :d"),
                {'d': session}).scalar()
            assert live == 0
    finally:
        with db_engine.begin() as conn:
            for run_id in runs:
                _delete_run(conn, run_id)


class _Report:
    """What the insight writers read off an InsightReport."""

    def __init__(self, ticker, as_of, direction):
        self.ticker, self.as_of, self.direction = ticker, as_of, direction
        self.model_versions = {'trader': 'vertex:gemini'}
        self.run_cost_usd, self.per_role_cost, self.run_latency_ms = 0.0125, {'trader': 0.01}, 1000

    def model_dump_json(self):
        import json
        return json.dumps({'ticker': self.ticker, 'direction': self.direction})


def test_a_second_run_leaves_the_first_runs_insight_rows(db_engine, monkeypatch):
    from datetime import datetime, timezone

    from gcp import insight_pipeline_job as job
    from gcp import replay_store

    monkeypatch.setenv('INSIGHT_AS_OF', '2026-11-16T08:45:00-05:00')
    monkeypatch.delenv('CLOUD_SQL_URL', raising=False)
    monkeypatch.delenv('CLOUD_SQL_CONNECTION_NAME', raising=False)
    as_of = datetime(2026, 11, 16, 13, 45, tzinfo=timezone.utc)
    runs = (f'r-one-{uuid.uuid4().hex[:6]}', f'r-two-{uuid.uuid4().hex[:6]}')
    tables = ('insight_runs', 'insight_reports', 'insight_reports_history')

    def write(run_id, direction):
        with replay_store.run_context(run_id):
            insight_run = job._insert_run('SPY', trigger='scheduled')
            assert job._transition(insight_run, 'running')
            report = _Report('SPY', as_of, direction)
            job._insert_report_history(report, insight_run, 'replay_refresh', f'replay:{run_id}')
            report_id = job._upsert_report(report, allow_update=True)
            job._transition(insight_run, 'done', report_id=report_id)

    try:
        write(runs[0], 'long')
        with db_engine.connect() as conn:
            first = {t: _replay_rows(conn, t, runs[0]) for t in tables}
        assert all(first[t] for t in tables), first
        write(runs[1], 'short')
        write(runs[1], 'flat')
        with db_engine.connect() as conn:
            assert {t: _replay_rows(conn, t, runs[0]) for t in tables} == first
            canonical = conn.execute(sqlalchemy.text(
                "SELECT count(*), max(report->>'direction'), max(run_kind) FROM replay.insight_reports "
                "WHERE replay_run_id = :r"), {'r': runs[1]}).one()
            assert tuple(canonical) == (1, 'flat', 'replay')
            assert conn.execute(sqlalchemy.text(
                'SELECT count(*) FROM replay.insight_runs WHERE replay_run_id = :r'),
                {'r': runs[1]}).scalar() == 2
            assert conn.execute(sqlalchemy.text(
                "SELECT count(*) FROM insight_reports WHERE as_of = :a"), {'a': as_of}).scalar() == 0
    finally:
        with db_engine.begin() as conn:
            for run_id in runs:
                _delete_run(conn, run_id)


def test_drop_deletes_only_the_run(db_engine, monkeypatch):
    import gcp.database as database
    from gcp import replay_full_pull, replay_store
    from tests.gcp import replay_fixtures as fx

    runs = (f'r-drop-{uuid.uuid4().hex[:6]}', f'r-keep-{uuid.uuid4().hex[:6]}')
    storage = fx.install_bucket(monkeypatch, fx.FakeStorage())
    with db_engine.begin() as conn:
        before = _last_values(conn)
        for run_id in runs:
            conn.execute(sqlalchemy.text(
                "INSERT INTO replay.runs (replay_run_id, tickers, first_session, last_session, "
                "params, code_version, status) VALUES (:r, ARRAY['SPY'], DATE '2026-11-16', "
                "DATE '2026-11-16', '{}'::jsonb, '{}'::jsonb, 'fixed')"), {'r': run_id})
            conn.execute(sqlalchemy.text(
                "INSERT INTO replay.pulls (replay_run_id, ticker, month, requested_at, reason, request) "
                "VALUES (:r, 'SPY', DATE '2026-11-01', now(), 'success', '{}'::jsonb)"), {'r': run_id})
            conn.execute(sqlalchemy.text(
                "INSERT INTO replay.intraday_bars (replay_run_id, ticker, ts, open, high, low, close, volume) "
                "VALUES (:r, 'SPY', TIMESTAMPTZ '2026-11-16 09:00+00', 1, 1, 1, 1, 1)"), {'r': run_id})
            conn.execute(sqlalchemy.text(
                "INSERT INTO replay.premarket (replay_run_id, ticker, date, read_kind, cutoff, bar_source, "
                "status, prior_inputs) VALUES (:r, 'SPY', DATE '2026-11-16', 'refresh_0820', now(), "
                "'vendor_revised', 'no_premarket_bars', '{}'::jsonb)"), {'r': run_id})
            conn.execute(sqlalchemy.text(
                "INSERT INTO replay.premarket_analysis (replay_run_id, analysis_date, ticker, run_kind) "
                "VALUES (:r, DATE '2026-11-16', 'SPY', 'replay')"), {'r': run_id})
            report = conn.execute(sqlalchemy.text(
                "INSERT INTO replay.insight_reports (replay_run_id, ticker, as_of, report, model_versions, "
                "run_kind) VALUES (:r, 'SPY', now(), '{}'::jsonb, '{}'::jsonb, 'replay') RETURNING id"),
                {'r': run_id}).scalar()
            run = conn.execute(sqlalchemy.text(
                "INSERT INTO replay.insight_runs (replay_run_id, ticker, status, trigger, report_id) "
                "VALUES (:r, 'SPY', 'done', 'scheduled', :rep) RETURNING id"),
                {'r': run_id, 'rep': report}).scalar()
            conn.execute(sqlalchemy.text(
                "INSERT INTO replay.insight_reports_history (replay_run_id, insight_run_id, ticker, as_of, "
                "report, run_kind) VALUES (:r, :run, 'SPY', now(), '{}'::jsonb, 'replay_refresh')"),
                {'r': run_id, 'run': run})
            storage.objects[f'replay/v1/{run_id}/pulls/SPY/2026-11/x.json.gz'] = b'x'
    tables = [t.split('.', 1)[1] for t in replay_store.REPLAY_TABLES]
    try:
        with db_engine.connect() as conn:
            kept = {t: _replay_rows(conn, t, runs[1]) for t in tables}
        monkeypatch.setattr(database, '_engine', None)
        assert replay_full_pull.drop(runs[0], commit=False) == 0
        with db_engine.connect() as conn:
            assert sum(len(_replay_rows(conn, t, runs[0])) for t in tables) == 8
        assert replay_full_pull.drop(runs[0], commit=True) == 0
        engine = database._engine
        assert engine is not None and engine._replay_run_id == runs[0]
        engine.dispose()
        monkeypatch.setattr(database, '_engine', None)
        with db_engine.connect() as conn:
            assert all(_replay_rows(conn, t, runs[0]) == [] for t in tables)
            assert {t: _replay_rows(conn, t, runs[1]) for t in tables} == kept
            assert _last_values(conn) == before
        assert list(storage.objects) == [f'replay/v1/{runs[1]}/pulls/SPY/2026-11/x.json.gz']
    finally:
        with db_engine.begin() as conn:
            for run_id in runs:
                for statement in replay_full_pull.DROP_STATEMENTS:
                    conn.execute(sqlalchemy.text(statement), {'r': run_id})


def test_the_fence_on_a_real_driver_connection(db_engine):
    """The fence on a pg8000 connection to the database: a temporary table
    of a live name created ON COMMIT DROP is gone after the commit and the
    live name is refused again, and the driver's cursorless execute is
    refused; the live table is untouched."""
    import pg8000.dbapi

    from gcp.replay_store import ReplayWriteRefused, fence

    row = ("INSERT INTO strat_levels (ticker, as_of, level_name, price) "
           "VALUES ('SPY', now(), 'FENCE_TEST', 1)")
    live = sqlalchemy.text("SELECT count(*) FROM public.strat_levels WHERE level_name = 'FENCE_TEST'")
    with db_engine.connect() as c:
        before = c.execute(live).scalar()
    raw = pg8000.dbapi.connect(
        user=os.environ['DB_USER'], password=os.environ['DB_PASS'], host=os.environ['DB_HOST'],
        port=int(os.environ.get('DB_PORT', '5432')), database=os.environ['DB_NAME'])
    conn = fence(raw, 'it-fence')
    try:
        cur = conn.cursor()
        cur.execute('CREATE TEMPORARY TABLE strat_levels (LIKE public.strat_levels '
                    'INCLUDING DEFAULTS) ON COMMIT DROP')
        cur.execute(row)   # the temporary table, inside its transaction
        cur.execute("SELECT count(*) FROM strat_levels WHERE level_name = 'FENCE_TEST'")
        assert cur.fetchone()[0] == 1
        conn.commit()
        with pytest.raises(ReplayWriteRefused) as caught:
            cur.execute(row)
        assert caught.value.targets == ('strat_levels',)
        conn.rollback()
        with pytest.raises(ReplayWriteRefused):
            conn.execute_simple("DELETE FROM strat_levels WHERE level_name = 'FENCE_TEST'")
        with pytest.raises(ReplayWriteRefused):
            conn.execute_unnamed(row)
    finally:
        conn.rollback()
        conn.close()
    with db_engine.connect() as c:
        assert c.execute(live).scalar() == before


def _psycopg2_fenced():
    import psycopg2

    from gcp.replay_store import fence

    raw = psycopg2.connect(
        user=os.environ['DB_USER'], password=os.environ['DB_PASS'], host=os.environ['DB_HOST'],
        port=int(os.environ.get('DB_PORT', '5432')), dbname=os.environ['DB_NAME'])
    return fence(raw, 'it-fence')


@pytest.mark.parametrize('end', ['with_block', 'reset'])
def test_a_psycopg2_transaction_or_session_end_forgets_its_temp_names(db_engine, end):
    """psycopg2 ends a transaction in `with conn:` (its own __exit__ commits)
    and a session's temporary tables in conn.reset(); after either, the
    fence refuses the live name again and the live table is untouched."""
    from gcp.replay_store import ReplayWriteRefused

    row = ("INSERT INTO strat_levels (ticker, as_of, level_name, price) "
           "VALUES ('SPY', now(), 'FENCE_TEST', 1)")
    live = sqlalchemy.text("SELECT count(*) FROM public.strat_levels WHERE level_name = 'FENCE_TEST'")
    with db_engine.connect() as c:
        before = c.execute(live).scalar()
    conn = _psycopg2_fenced()
    try:
        if end == 'with_block':
            with conn:
                cur = conn.cursor()
                cur.execute('CREATE TEMPORARY TABLE strat_levels (LIKE public.strat_levels '
                            'INCLUDING DEFAULTS) ON COMMIT DROP')
                cur.execute(row)   # the temporary table, inside its transaction
        else:
            cur = conn.cursor()
            cur.execute('CREATE TEMPORARY TABLE strat_levels (LIKE public.strat_levels '
                        'INCLUDING DEFAULTS)')
            conn.commit()
            cur.execute(row)       # the committed temporary table, still there
            conn.commit()
            conn.reset()           # discards the session's temporary tables
        with pytest.raises(ReplayWriteRefused) as caught:
            conn.cursor().execute(row)
        assert caught.value.targets == ('strat_levels',)
    finally:
        conn.rollback()
        conn.close()
    with db_engine.connect() as c:
        assert c.execute(live).scalar() == before


def _kind_of(sa_type) -> str:
    """A coarse name for a SQLAlchemy type, to set beside the database's."""
    name = type(sa_type).__name__
    if name == 'DateTime':
        return 'timestamptz' if sa_type.timezone else 'timestamp'
    return {'Integer': 'integer', 'BigInteger': 'bigint', 'Float': 'float', 'Numeric': 'numeric',
            'Boolean': 'boolean', 'Date': 'date', 'Time': 'time', 'JSONB': 'jsonb', 'JSON': 'json',
            'ARRAY': 'array'}.get(name, 'text')


_DATA_TYPES = {
    'integer': 'integer', 'smallint': 'integer', 'bigint': 'bigint', 'double precision': 'float',
    'real': 'float', 'numeric': 'numeric', 'boolean': 'boolean', 'date': 'date',
    'timestamp with time zone': 'timestamptz', 'timestamp without time zone': 'timestamp',
    'time without time zone': 'time', 'jsonb': 'jsonb', 'json': 'json', 'ARRAY': 'array',
}


def test_the_driver_recorder_reflects_the_real_columns(db_engine):
    """tests/gcp/replay_fixtures.schema_columns, from which the driver
    recorder reflects every table, gives each table gcp/schema.sql creates
    the database's columns, in order, each with the database's type."""
    from tests.gcp.replay_fixtures import _schema_tables, schema_columns

    with db_engine.connect() as conn:
        rows = conn.execute(sqlalchemy.text(
            "SELECT table_schema, table_name, column_name, data_type FROM information_schema.columns "
            "WHERE table_schema IN ('public', 'replay') "
            "ORDER BY table_schema, table_name, ordinal_position")).all()
    real: dict = {}
    for schema, table, column, data_type in rows:
        real.setdefault(table if schema == 'public' else f'{schema}.{table}', []).append(
            (column, _DATA_TYPES.get(data_type, 'text')))
    tables = sorted(_schema_tables())
    assert len(tables) == 81 and {'strat_levels', 'replay.runs', 'replay.insight_reports'} <= set(tables)
    differ = {}
    for table in tables:
        parsed = [(column, _kind_of(kind)) for column, kind in schema_columns(table)]
        if parsed != real.get(table):
            differ[table] = (sorted(set(parsed) ^ set(real.get(table, []))))
    assert differ == {}, differ
