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
