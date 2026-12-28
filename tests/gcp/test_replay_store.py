"""FEAT-REPLAY-001: the replay store (schema replay) and its write fence.

Spec: docs/superpowers/specs/2026-11-17-feat-replay-001-full-pull-replay-r2.md
(Design 1 and 2, done_when D1 and D2).
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = ROOT / 'gcp' / 'schema.sql'

REPLAY_TABLES = frozenset({
    'replay.runs', 'replay.pulls', 'replay.intraday_bars', 'replay.intraday_bar_flags',
    'replay.intraday_bar_flag_coverage', 'replay.premarket', 'replay.premarket_analysis',
    'replay.premarket_analysis_history', 'replay.strat_levels', 'replay.insight_runs',
    'replay.insight_reports', 'replay.insight_reports_history',
})
# #2077 gap 3: the natural keys that must be run-scoped.
RUN_SCOPED_UNIQUE = frozenset({
    'replay.premarket_analysis', 'replay.premarket_analysis_history', 'replay.strat_levels',
    'replay.insight_reports', 'replay.insight_reports_history',
})


# -- the schema parser (D1) ----------------------------------------------------

_COMMENT = re.compile(r'--[^\n]*')
_STATEMENT_ON_REPLAY = re.compile(
    r'\b(CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS|CREATE\s+TABLE|ALTER\s+TABLE(?:\s+IF\s+EXISTS)?)'
    r'\s+(replay\.\w+)', re.I)
_ALLOWED_CALLS = frozenset({'now', 'gen_random_uuid'})


def _replay_statements(sql: str) -> list[tuple[str, str, str]]:
    """(verb, table, body) of every CREATE TABLE or ALTER TABLE naming a
    replay table, comments removed."""
    text = _COMMENT.sub('', sql)
    out = []
    for stmt in text.split(';'):
        m = _STATEMENT_ON_REPLAY.search(stmt)
        if m:
            out.append((m.group(1).split()[0].upper(), m.group(2).lower(), stmt[m.end():]))
    return out


def _key_columns(body: str, kind: str) -> list[list[str]]:
    keys = []
    for m in re.finditer(kind + r'\s*\(([^)]*)\)', body, re.I):
        keys.append([c.strip().strip('"').lower() for c in m.group(1).split(',')])
    return keys


def replay_schema_problems(sql: str) -> list[str]:
    """Every way gcp/schema.sql's schema replay breaks D1: a Design 1 table
    missing, a primary or unique key not starting with replay_run_id, a
    default that calls nextval, names a qualified object or calls any
    function but now() and gen_random_uuid(), or a reference outside schema
    replay."""
    problems = []
    statements = _replay_statements(sql)
    created = {t for verb, t, _ in statements if verb == 'CREATE'}
    for missing in sorted(REPLAY_TABLES - created):
        problems.append(f'{missing}: not declared')
    for extra in sorted(created - REPLAY_TABLES):
        problems.append(f'{extra}: not a Design 1 table')
    if not re.search(r'CREATE\s+SCHEMA\s+IF\s+NOT\s+EXISTS\s+replay\s*;', sql, re.I):
        problems.append('schema replay: no CREATE SCHEMA IF NOT EXISTS replay')
    for verb, table, body in statements:
        if verb == 'CREATE':
            pks = _key_columns(body, r'PRIMARY\s+KEY')
            if len(pks) != 1:
                problems.append(f'{table}: {len(pks)} primary keys')
            for pk in pks:
                if pk[0] != 'replay_run_id':
                    problems.append(f'{table}: primary key starts with {pk[0]}')
            first_column = re.match(r'\s*\(\s*(\w+)', body)
            if not first_column or first_column.group(1).lower() != 'replay_run_id':
                problems.append(f'{table}: first column is not replay_run_id')
        uniques = _key_columns(body, r'\bUNIQUE')
        for uk in uniques:
            if uk[0] != 'replay_run_id':
                problems.append(f'{table}: unique key starts with {uk[0]}')
        if verb == 'CREATE' and table in RUN_SCOPED_UNIQUE and table != 'replay.strat_levels':
            if not uniques:
                problems.append(f'{table}: holds no run-scoped unique key')
        for m in re.finditer(r'\bDEFAULT\s+([^,\n]+)', body, re.I):
            expr = m.group(1).strip()
            if re.search(r'nextval', expr, re.I):
                problems.append(f'{table}: default calls nextval: {expr}')
            if re.search(r'\b\w+\.\w+', expr.split("'")[0]):
                problems.append(f'{table}: default names a qualified object: {expr}')
            for call in re.findall(r'(\w+)\s*\(', expr):
                if call.lower() not in _ALLOWED_CALLS:
                    problems.append(f'{table}: default calls {call}: {expr}')
        if re.search(r'\bLIKE\b', body):
            problems.append(f'{table}: LIKE copies the live defaults')
        for m in re.finditer(r'\bREFERENCES\s+([\w."]+)', body, re.I):
            if not m.group(1).lower().startswith('replay.'):
                problems.append(f'{table}: references {m.group(1)} outside schema replay')
    return problems


def test_schema_declares_every_replay_table_keyed_by_run():
    sql = SCHEMA.read_text()
    assert replay_schema_problems(sql) == []
    created = {t for verb, t, _ in _replay_statements(sql) if verb == 'CREATE'}
    assert created == REPLAY_TABLES
    bodies = {t: b for verb, t, b in _replay_statements(sql) if verb == 'CREATE'}
    expect_unique = {
        'replay.premarket_analysis': ['replay_run_id', 'analysis_date', 'ticker'],
        'replay.premarket_analysis_history': ['replay_run_id', 'analysis_date', 'ticker', 'written_at'],
        'replay.insight_reports': ['replay_run_id', 'ticker', 'as_of'],
        'replay.insight_reports_history': ['replay_run_id', 'ticker', 'as_of', 'written_at'],
    }
    for table, cols in expect_unique.items():
        assert cols in _key_columns(bodies[table], r'\bUNIQUE'), table
    assert _key_columns(bodies['replay.strat_levels'], r'PRIMARY\s+KEY') == [
        ['replay_run_id', 'ticker', 'as_of', 'level_name']]


@pytest.mark.parametrize('mutate, expected', [
    (lambda s: re.sub(r'CREATE TABLE IF NOT EXISTS replay\.pulls \(.*?\n\);\n', '', s, flags=re.S),
     'replay.pulls: not declared'),
    (lambda s: s.replace('PRIMARY KEY (replay_run_id, ticker, interval, ts)',
                         'PRIMARY KEY (ticker, ts, replay_run_id)', 1),
     'replay.intraday_bars: primary key starts with ticker'),
    (lambda s: s.replace('UNIQUE (replay_run_id, ticker, as_of)', 'UNIQUE (ticker, as_of)', 1),
     'replay.insight_reports: unique key starts with ticker'),
    (lambda s: s.replace(
        '    id                           BIGINT GENERATED BY DEFAULT AS IDENTITY,',
        "    id                           BIGINT NOT NULL DEFAULT nextval('premarket_analysis_id_seq'::regclass),", 1),
     'replay.premarket_analysis: default calls nextval'),
    (lambda s: s.replace('REFERENCES replay.insight_runs (replay_run_id, id)',
                         'REFERENCES insight_runs(id)', 1),
     'replay.insight_reports_history: references insight_runs outside schema replay'),
])
def test_the_schema_parser_fails_each_broken_snippet(mutate, expected):
    sql = SCHEMA.read_text()
    broken = mutate(sql)
    assert broken != sql, 'the snippet did not change the schema'
    problems = replay_schema_problems(broken)
    assert any(p.startswith(expected) for p in problems), problems


# -- the run context, the classifier and the fence (Task 3, D2) -----------------

@pytest.mark.parametrize('value, expected', [
    (None, None), ('  ', None), ('', None), ('wk-2026-11-09', 'wk-2026-11-09'),
])
def test_current_run(monkeypatch, value, expected):
    from gcp import replay_store

    if value is None:
        monkeypatch.delenv('REPLAY_RUN_ID', raising=False)
    else:
        monkeypatch.setenv('REPLAY_RUN_ID', value)
    assert replay_store.current_run() == expected


@pytest.mark.parametrize('value', ['Bad', 'a', 'x' * 58, 'run;drop', '9run', 'wk_2026'])
def test_current_run_refuses_a_malformed_id(monkeypatch, value):
    from gcp import replay_store

    monkeypatch.setenv('REPLAY_RUN_ID', value)
    with pytest.raises(replay_store.ReplayConfigError):
        replay_store.current_run()


def test_run_context_holds_the_run_and_refuses_a_conflict(monkeypatch):
    from gcp import replay_store

    monkeypatch.delenv('REPLAY_RUN_ID', raising=False)
    assert replay_store.current_run() is None
    with replay_store.run_context('wk-test') as run:
        assert run == 'wk-test'
        assert replay_store.current_run() == 'wk-test'
    assert replay_store.current_run() is None
    with pytest.raises(replay_store.ReplayConfigError):
        with replay_store.run_context('Bad'):
            pass
    monkeypatch.setenv('REPLAY_RUN_ID', 'other-run')
    with pytest.raises(replay_store.ReplayConfigError):
        with replay_store.run_context('wk-test'):
            pass
    monkeypatch.setenv('REPLAY_RUN_ID', 'wk-test')
    with replay_store.run_context('wk-test'):
        assert replay_store.current_run() == 'wk-test'


@pytest.mark.parametrize('sql, expected', [
    ('SELECT 1', ()),
    ('INSERT INTO replay.premarket_analysis (a) VALUES (1)', ('replay.premarket_analysis',)),
    ('INSERT INTO "public"."market_data_intraday" (ts) VALUES (now())',
     ('public.market_data_intraday',)),
    ('WITH d AS (DELETE FROM intraday_bar_flags WHERE ticker = :t RETURNING 1) '
     'SELECT count(*) FROM d', ('intraday_bar_flags',)),
    ("UPDATE insight_runs SET status='running' WHERE id = :id", ('insight_runs',)),
    ('TRUNCATE TABLE a, replay.b', ('a', 'replay.b')),
    ('COPY market_data_daily (c) FROM STDIN', ('market_data_daily',)),
    ('COPY market_data_daily TO STDOUT', ()),
    ('SELECT * INTO strat_levels_copy FROM strat_levels', ('strat_levels_copy',)),
    ('MERGE INTO premarket_analysis p USING x ON p.id = x.id WHEN MATCHED THEN DELETE',
     ('premarket_analysis',)),
    ('ALTER TABLE premarket_analysis ADD COLUMN x INT', ('premarket_analysis',)),
    ("SELECT nextval('premarket_analysis_id_seq')", ('premarket_analysis_id_seq',)),
    ("INSERT INTO replay.runs (note) VALUES ('DELETE FROM x')", ('replay.runs',)),
    ('INSERT INTO replay.x (a) VALUES (1) ON CONFLICT (a) DO UPDATE SET a = EXCLUDED.a',
     ('replay.x',)),
    ('SELECT * FROM premarket_analysis FOR UPDATE', ()),
    ('-- DELETE FROM x\nSELECT 1 /* DROP TABLE y */', ()),
    ('DO $$ BEGIN DELETE FROM x; END $$', None),
    ('CALL f()', None),
    ('GRANT SELECT ON x TO y', None),
    ('VACUUM premarket_analysis', None),
    ('CREATE INDEX IF NOT EXISTS i ON premarket_analysis (ticker)', ('premarket_analysis',)),
    ('DROP TABLE IF EXISTS replay.runs, strat_levels', ('replay.runs', 'strat_levels')),
    ('EXPLAIN ANALYZE INSERT INTO strat_levels VALUES (1)', ('strat_levels',)),
])
def test_write_targets(sql, expected):
    from gcp.replay_store import write_targets

    assert write_targets(sql) == expected


@pytest.mark.parametrize('sql, expected', [
    # a quoted name keeps its case, an unquoted one folds to lower case
    ('CREATE TEMP TABLE "MARKET_DATA_INTRADAY" (id int)', ('MARKET_DATA_INTRADAY',)),
    ('CREATE TEMP TABLE MARKET_DATA_INTRADAY (id int)', ('market_data_intraday',)),
    ('INSERT INTO "REPLAY".premarket (a) VALUES (1)', ('REPLAY.premarket',)),
    ('INSERT INTO "replay"."Premarket" (a) VALUES (1)', ('replay.Premarket',)),
    ('INSERT INTO "replay".premarket (a) VALUES (1)', ('replay.premarket',)),
    ('INSERT INTO REPLAY.PREMARKET (a) VALUES (1)', ('replay.premarket',)),
    ('DELETE FROM "Public"."Strat_Levels"', ('Public.Strat_Levels',)),
    ('INSERT INTO "a""b" (x) VALUES (1)', ('a"b',)),
    ("SELECT setval('\"REPLAY\".x_seq', 1)", ('REPLAY.x_seq',)),
    ("SELECT nextval('REPLAY.X_SEQ')", ('replay.x_seq',)),
    # a quoted keyword is a name, not the keyword
    ('SELECT "into" FROM premarket_analysis', ()),
    # a dot inside a quoted name, and Unicode-escaped names, cannot be read
    ('INSERT INTO "replay.premarket" (a) VALUES (1)', None),
    ('CREATE TABLE "replay.x" (a int)', None),
    ("SELECT setval('\"replay.x_seq\"', 1)", None),
    ('INSERT INTO U&"d\\0061ta" (a) VALUES (1)', None),
])
def test_write_targets_keep_quoted_case(sql, expected):
    from gcp.replay_store import write_targets

    assert write_targets(sql) == expected


def test_a_quoted_temp_name_allows_only_itself():
    """Postgres resolves `market_data_intraday` to the public table while a
    temporary "MARKET_DATA_INTRADAY" exists: the fence must too."""
    from gcp.replay_store import ReplayWriteRefused, check_statement, fence

    created = check_statement('CREATE TEMP TABLE "MARKET_DATA_INTRADAY" (id int)')
    assert created == frozenset({'MARKET_DATA_INTRADAY'})
    with pytest.raises(ReplayWriteRefused) as caught:
        check_statement('DELETE FROM market_data_intraday', temp_tables=created)
    assert caught.value.targets == ('market_data_intraday',)
    check_statement('DELETE FROM "MARKET_DATA_INTRADAY"', temp_tables=created)
    created = check_statement('CREATE TEMP TABLE tmp_x (id int)')
    with pytest.raises(ReplayWriteRefused):
        check_statement('DELETE FROM "TMP_X"', temp_tables=created)
    check_statement('DELETE FROM "tmp_x"', temp_tables=created)
    check_statement('DELETE FROM TMP_X', temp_tables=created)
    with pytest.raises(ReplayWriteRefused):
        check_statement('INSERT INTO "REPLAY".premarket (a) VALUES (1)')
    check_statement('INSERT INTO "replay"."premarket" (a) VALUES (1)')

    raw = _RecordingConnection()
    conn = fence(raw, 'wk-test')
    conn.cursor().execute('CREATE TEMP TABLE "STRAT_LEVELS" (a int)')
    with pytest.raises(ReplayWriteRefused):
        conn.cursor().execute(LIVE_TEMP_ROW)
    conn.cursor().execute('INSERT INTO "STRAT_LEVELS" (a) VALUES (1)')


def test_copy_from_names_one_quoted_table():
    """psycopg2 (>= 2.9, requirements pin 2.9.9) quotes copy_from's table:
    'replay.strat_levels' is the one identifier "replay.strat_levels", never
    the replay table, and 'TMP_X' is "TMP_X"."""
    from gcp.replay_store import ReplayWriteRefused, fence

    class _Cursor(_RecordingCursor):
        def copy_from(self, file, table, **kw):
            self.log.append(('copy_from', table))

    class _Conn(_RecordingConnection):
        def cursor(self):
            return _Cursor(self.log)

    raw = _Conn()
    conn = fence(raw, 'wk-test')
    for table in ('replay.strat_levels', 'TMP_X', 'strat_levels'):
        with pytest.raises(ReplayWriteRefused):
            conn.cursor().copy_from(None, table)
    conn.cursor().execute('CREATE TEMP TABLE tmp_x (a int)')
    conn.cursor().copy_from(None, 'tmp_x')
    conn.cursor().execute('CREATE TEMP TABLE "TMP_Y" (a int)')
    conn.cursor().copy_from(None, 'TMP_Y')
    assert [e for e in raw.log if e[0] == 'copy_from'] == [('copy_from', 'tmp_x'), ('copy_from', 'TMP_Y')]


def test_each_statement_of_a_text_sees_only_the_temp_tables_that_exist_then():
    """The statements of one text run in order: a temporary table exists from
    the statement that creates it until the one that drops it."""
    from gcp.replay_store import ReplayWriteRefused, check_statement, fence

    for sql, temps in (
            ('DELETE FROM market_data_intraday; CREATE TEMP TABLE market_data_intraday (id int)', ()),
            ('CREATE TEMP TABLE x (id int); DROP TABLE x; INSERT INTO x VALUES (1)', ()),
            ('DROP TABLE x; INSERT INTO x VALUES (1)', ('x',)),
            ('INSERT INTO y VALUES (1); CREATE TEMP TABLE y AS SELECT 1 AS a', ()),
    ):
        with pytest.raises(ReplayWriteRefused) as caught:
            check_statement(sql, temp_tables=frozenset(temps))
        assert caught.value.targets and set(caught.value.targets) <= {'market_data_intraday', 'x', 'y'}
    assert check_statement('CREATE TEMP TABLE x (id int); INSERT INTO x VALUES (1)') == {'x'}
    assert check_statement('DROP TABLE x; CREATE TEMP TABLE x (a int); INSERT INTO x VALUES (1)',
                           temp_tables=frozenset({'x'})) == {'x'}
    assert check_statement('DROP TABLE x', temp_tables=frozenset({'x'})) == frozenset()

    raw = _RecordingConnection()
    conn = fence(raw, 'wk-test')
    conn.cursor().execute('CREATE TEMP TABLE a (i int); CREATE TEMP TABLE b (i int); DROP TABLE a')
    with pytest.raises(ReplayWriteRefused):
        conn.cursor().execute('INSERT INTO a VALUES (1)')
    conn.cursor().execute('INSERT INTO b VALUES (1)')
    # a text that opens or ends a transaction and touches a temporary name stays refused
    with pytest.raises(ReplayWriteRefused):
        conn.cursor().execute('INSERT INTO b VALUES (2); COMMIT')


def test_check_statement():
    from gcp.replay_store import ReplayWriteRefused, check_statement

    created = check_statement(
        'CREATE TEMPORARY TABLE tmp_upsert_intraday_bars_ab12 (LIKE replay.intraday_bars) '
        'ON COMMIT DROP')
    assert created == frozenset({'tmp_upsert_intraday_bars_ab12'})
    check_statement('COPY tmp_upsert_intraday_bars_ab12 (ts) FROM STDIN', temp_tables=created)
    check_statement('INSERT INTO replay.intraday_bars (ts) VALUES (now())')
    check_statement('INSERT INTO pg_temp.scratch (a) VALUES (1)')
    with pytest.raises(ReplayWriteRefused) as caught:
        check_statement('INSERT INTO market_data_intraday (ts) VALUES (now())', temp_tables=created)
    assert caught.value.targets == ('market_data_intraday',)
    assert caught.value.where == 'driver'
    with pytest.raises(ReplayWriteRefused):
        check_statement('DO $$ BEGIN NULL; END $$')
    with pytest.raises(ReplayWriteRefused):
        check_statement('INSERT INTO replay_x.t VALUES (1)')


class _RecordingCursor:
    def __init__(self, log):
        self.log = log
        self.rowcount = 0

    def execute(self, sql, *args, **kwargs):
        self.log.append(('execute', sql))
        return self

    def executemany(self, sql, rows):
        self.log.append(('executemany', sql))

    def fetchall(self):
        return []


class _RecordingConnection:
    def __init__(self):
        self.log = []
        self.py_types = {}
        self.autocommit = False

    def cursor(self):
        return _RecordingCursor(self.log)

    def commit(self):
        self.log.append(('commit', None))

    def rollback(self):
        self.log.append(('rollback', None))

    # pg8000.dbapi.Connection runs a statement without a cursor too
    def execute_simple(self, sql):
        self.log.append(('execute_simple', sql))

    def execute_unnamed(self, sql, vals=(), oids=(), stream=None):
        self.log.append(('execute_unnamed', sql))

    def execute_named(self, sql, *a, **k):
        self.log.append(('execute_named', sql))

    def prepare_statement(self, sql, *a, **k):
        self.log.append(('prepare_statement', sql))

    def send_QUERY(self, sql):
        self.log.append(('send_QUERY', sql))

    def send_PARSE(self, sql, *a, **k):
        self.log.append(('send_PARSE', sql))

    def run(self, sql, *a, **k):   # pg8000.native.Connection
        self.log.append(('run', sql))

    def tpc_commit(self, *a):
        self.log.append(('tpc_commit', None))

    def tpc_rollback(self, *a):
        self.log.append(('tpc_rollback', None))

    def __enter__(self):
        return self

    def __exit__(self, *exc):   # a driver whose with-block ends the transaction or session
        self.log.append(('exit', None))

    def reset(self):   # psycopg2: rolls back and discards the session's temporary tables
        self.log.append(('reset', None))


LIVE_TEMP_ROW = "INSERT INTO strat_levels (ticker, as_of, level_name, price) VALUES ('SPY', now(), 'X', 1)"


@pytest.mark.parametrize('end', ['commit', 'rollback', 'sql_commit', 'sql_rollback', 'autocommit'])
def test_an_on_commit_drop_temp_name_is_not_held_past_its_transaction(end):
    """A temporary table of a live name created ON COMMIT DROP is gone at
    the end of its transaction, so the live name must not stay allowed
    (the next INSERT INTO strat_levels would reach public.strat_levels)."""
    from gcp.replay_store import ReplayWriteRefused, fence

    raw = _RecordingConnection()
    conn = fence(raw, 'wk-test')
    if end == 'autocommit':
        conn.autocommit = True
    cur = conn.cursor()
    cur.execute('CREATE TEMPORARY TABLE strat_levels (LIKE public.strat_levels) ON COMMIT DROP')
    if end != 'autocommit':
        cur.execute(LIVE_TEMP_ROW)   # the temporary table, inside its transaction
    if end in ('commit', 'rollback'):
        getattr(conn, end)()
    elif end == 'sql_commit':
        cur.execute('COMMIT')
    elif end == 'sql_rollback':
        cur.execute('ROLLBACK')
    sent = len(raw.log)
    with pytest.raises(ReplayWriteRefused) as caught:
        cur.execute(LIVE_TEMP_ROW)
    assert caught.value.targets == ('strat_levels',)
    assert len(raw.log) == sent


@pytest.mark.parametrize('end', ['with_block', 'reset'])
def test_a_driver_side_end_forgets_the_temp_names(end):
    """A with-block's exit (psycopg2 commits there, pg8000 closes) and
    psycopg2's reset() end what the fence tracked: the live name is refused
    again."""
    from gcp.replay_store import ReplayWriteRefused, fence

    raw = _RecordingConnection()
    conn = fence(raw, 'wk-test')
    if end == 'with_block':
        with conn:
            conn.cursor().execute('CREATE TEMP TABLE strat_levels (a int)')
            conn.cursor().execute(LIVE_TEMP_ROW)
    else:
        conn.cursor().execute('CREATE TEMP TABLE strat_levels (a int)')
        conn.commit()
        conn.reset()
    assert ('exit', None) in raw.log or ('reset', None) in raw.log
    with pytest.raises(ReplayWriteRefused):
        conn.cursor().execute(LIVE_TEMP_ROW)


def test_a_temp_table_lives_with_its_session_and_dies_with_a_rollback():
    from gcp.replay_store import ReplayWriteRefused, fence

    raw = _RecordingConnection()
    conn = fence(raw, 'wk-test')
    cur = conn.cursor()
    cur.execute('CREATE TEMP TABLE tmp_kept (a int)')
    conn.commit()
    cur.execute('INSERT INTO tmp_kept VALUES (1)')   # committed: the session keeps it
    conn.rollback()
    cur.execute('INSERT INTO tmp_kept VALUES (2)')   # created in an earlier transaction
    cur.execute('CREATE TEMP TABLE tmp_undone (a int)')
    conn.rollback()                                   # its creation is rolled back
    with pytest.raises(ReplayWriteRefused):
        cur.execute('INSERT INTO tmp_undone VALUES (1)')
    cur.execute('CREATE TEMP TABLE tmp_kept_too (a int) ON COMMIT PRESERVE ROWS')
    conn.commit()
    cur.execute('INSERT INTO tmp_kept_too VALUES (1)')


@pytest.mark.parametrize('method', ['execute_simple', 'execute_unnamed', 'execute_named',
                                    'prepare_statement', 'send_QUERY', 'send_PARSE', 'run',
                                    'tpc_commit', 'tpc_rollback'])
def test_a_fenced_connection_refuses_the_drivers_cursorless_statements(method):
    """pg8000's Connection runs SQL without a cursor (execute_simple,
    execute_unnamed and the rest); on a fenced connection they are refused,
    whatever the statement, before the driver sees it."""
    from gcp.replay_store import ReplayWriteRefused, fence

    raw = _RecordingConnection()
    conn = fence(raw, 'wk-test')
    with pytest.raises(ReplayWriteRefused) as caught:
        getattr(conn, method)('DELETE FROM strat_levels')
    assert caught.value.targets == () and method in caught.value.statement
    assert raw.log == []
    assert hasattr(conn, method)
    raw.execute_simple('SELECT 1')   # the driver's own object is untouched
    assert raw.log == [('execute_simple', 'SELECT 1')]
    # A method the driver does not have is still missing behind the fence.
    assert not hasattr(fence(_DriverConnection([]), 'wk-test'), method)


def test_one_text_that_ends_a_transaction_and_writes_a_temp_name_is_refused():
    from gcp.replay_store import ReplayWriteRefused, check_statement, fence

    conn = fence(_RecordingConnection(), 'wk-test')
    cur = conn.cursor()
    cur.execute('CREATE TEMP TABLE tmp_x (a int) ON COMMIT DROP')
    for sql in ('CREATE TEMP TABLE strat_levels (a int) ON COMMIT DROP; COMMIT; '
                + LIVE_TEMP_ROW,
                'INSERT INTO tmp_x VALUES (1); COMMIT; INSERT INTO tmp_x VALUES (2)',
                'BEGIN; CREATE TEMP TABLE tmp_y (a int)'):
        with pytest.raises(ReplayWriteRefused) as caught:
            cur.execute(sql)
        assert caught.value.targets == ()
    # Transaction control beside writes into schema replay is not refused.
    check_statement('INSERT INTO replay.strat_levels (ticker) VALUES (1); COMMIT')


def test_fenced_cursor_refuses_before_the_driver():
    from gcp.replay_store import ReplayWriteRefused, fence

    raw = _RecordingConnection()
    conn = fence(raw, 'wk-test')
    cur = conn.cursor()
    with pytest.raises(ReplayWriteRefused):
        cur.execute('INSERT INTO premarket_analysis (a) VALUES (1)')
    with pytest.raises(ReplayWriteRefused):
        cur.executemany('UPDATE strat_levels SET price = 1', [()])
    assert raw.log == []
    cur.execute('INSERT INTO replay.premarket_analysis (a) VALUES (%s)', (1,))
    assert raw.log == [('execute', 'INSERT INTO replay.premarket_analysis (a) VALUES (%s)')]
    cur.execute('CREATE TEMP TABLE tmp_x (a int) ON COMMIT DROP')
    conn.cursor().execute('INSERT INTO tmp_x VALUES (1)')
    assert len(raw.log) == 3
    conn.py_types['k'] = 'v'
    assert raw.py_types == {'k': 'v'}
    conn.autocommit = True
    assert raw.autocommit is True and conn.autocommit is True
    conn.commit()
    assert raw.log[-1] == ('commit', None)
    assert conn.replay_run_id == 'wk-test'
    with pytest.raises(ReplayWriteRefused):
        cur.copy_from(None, 'market_data_daily')
    with pytest.raises(ReplayWriteRefused):
        cur.copy_expert('COPY strat_levels FROM STDIN', None)


class _FakeBlob:
    def __init__(self, store, name):
        self.store, self.name = store, name

    def upload_from_string(self, data, **kwargs):
        self.store.calls.append((self.name, kwargs))
        self.store.objects[self.name] = data

    def download_as_bytes(self):
        from google.api_core.exceptions import NotFound

        if self.name not in self.store.objects:
            raise NotFound(self.name)
        return self.store.objects[self.name]


class _FakeStorage:
    def __init__(self):
        self.objects, self.calls = {}, []

    def bucket(self, name):
        store = self

        class _Bucket:
            def blob(self, blob_name):
                return _FakeBlob(store, blob_name)
        return _Bucket()

    def list_blobs(self, bucket, prefix=None):
        return [type('B', (), {'name': n})() for n in sorted(self.objects) if n.startswith(prefix)]


def test_replay_bucket_prefixes():
    from gcp.replay_store import ReplayBucket

    store = _FakeStorage()
    bucket = ReplayBucket('gs://test-bucket', client=store)
    with pytest.raises(ValueError):
        bucket.write('intraday-bars/v1/1min/SPY/x', b'x')
    with pytest.raises(ValueError):
        bucket.read('market/x')
    with pytest.raises(ValueError):
        bucket.write('replay/v1/../x', b'x')
    bucket.write('replay/v1/r1/pulls/SPY/2026-11.json.gz', b'x')
    assert store.calls == [('replay/v1/r1/pulls/SPY/2026-11.json.gz',
                            {'if_generation_match': 0, 'retry': None})]
    assert bucket.read('replay/v1/r1/pulls/SPY/2026-11.json.gz') == b'x'
    assert bucket.read('premarket-as-read/v1/2026-11-16/SPY/none.json') is None
    assert bucket.names('replay/v1/r1/') == ['replay/v1/r1/pulls/SPY/2026-11.json.gz']


def test_replay_bucket_needs_the_bucket_named(monkeypatch):
    from gcp import replay_store

    monkeypatch.delenv('GCS_BUCKET', raising=False)
    with pytest.raises(replay_store.ReplayConfigError):
        replay_store.replay_bucket()


def test_the_table_map():
    from gcp import replay_store

    assert replay_store.replay_table('market_data_intraday') == 'replay.intraday_bars'
    assert replay_store.replay_table('premarket_analysis') == 'replay.premarket_analysis'
    with pytest.raises(KeyError):
        replay_store.replay_table('market_data_daily')
    assert set(replay_store.REPLAY_TABLES) == REPLAY_TABLES


# -- the fence on every write path (Task 4, D2) --------------------------------

class _DriverCursor:
    """A DBAPI cursor that records every statement reaching the driver."""

    def __init__(self, conn):
        self.conn = conn
        self.description = None
        self.rowcount = 0
        self._rows = []

    def execute(self, sql, params=None, **kwargs):
        self.conn.log.append(sql)
        if 'RETURNING' in sql.upper():
            self.description = [('id', 23, None, None, None, None, None)]
            self._rows = [(7,)]
        else:
            self.description, self._rows = None, []
        self.rowcount = 0
        return self

    def executemany(self, sql, rows):
        self.conn.log.append(sql)
        self.description, self._rows = None, []

    def copy_expert(self, sql, file):
        self.conn.log.append(sql)

    def copy_from(self, file, table, **kwargs):
        self.conn.log.append(f'copy_from {table}')

    def fetchone(self):
        return self._rows.pop(0) if self._rows else None

    def fetchall(self):
        rows, self._rows = self._rows, []
        return rows

    def fetchmany(self, size=None):
        return self.fetchall()

    def close(self):
        pass


class _DriverConnection:
    def __init__(self, log):
        self.log = log
        self.py_types = {str: 'text'}
        self.autocommit = False

    def cursor(self):
        return _DriverCursor(self)

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass


LIVE = 'premarket_analysis'
REPLAY = 'replay.premarket_analysis'
TEMP = 'tmp_replay_probe'

STATEMENTS = {
    'insert': 'INSERT INTO {t} (ticker) VALUES (\'SPY\')',
    'update': "UPDATE {t} SET ticker = 'QQQ' WHERE ticker = 'SPY'",
    'delete': "DELETE FROM {t} WHERE ticker = 'SPY'",
    'merge': 'MERGE INTO {t} p USING (SELECT 1 AS a) s ON TRUE WHEN MATCHED THEN DELETE',
    'truncate': 'TRUNCATE TABLE {t}',
    'copy_from': 'COPY {t} (ticker) FROM STDIN',
    'select_into': 'SELECT * INTO {t} FROM market_data_daily',
    'ddl': 'ALTER TABLE {t} ADD COLUMN probe INT',
}


@pytest.fixture
def fenced_db(monkeypatch):
    """REPLAY_RUN_ID set, gcp.database._engine a pg8000-dialect engine whose
    creator hands out the fenced recording connection, reflection answered
    from a column list, and model_routing.connect()'s psycopg2 path faked."""
    import sqlalchemy

    import gcp.database as database
    from gcp import replay_store
    import lib.agents.model_routing as routing

    monkeypatch.setenv('REPLAY_RUN_ID', 'wk-test')
    for var in ('CLOUD_SQL_URL', 'CLOUD_SQL_CONNECTION_NAME'):
        monkeypatch.delenv(var, raising=False)
    log: list[str] = []

    def creator():
        return replay_store.fence(_DriverConnection(log), replay_store.current_run())

    engine = sqlalchemy.create_engine('postgresql+pg8000://', creator=creator)
    monkeypatch.setattr(engine.dialect, 'initialize', lambda conn: None)
    monkeypatch.setattr(database, '_engine', engine)
    monkeypatch.setattr(database, '_REFLECTED_TABLES', {})

    def reflect(self, bind=None, schema=None, only=None, **kw):
        for name in only or ():
            sqlalchemy.Table(
                name, self,
                sqlalchemy.Column('replay_run_id', sqlalchemy.Text),
                sqlalchemy.Column('ticker', sqlalchemy.String(10)),
                sqlalchemy.Column('ts', sqlalchemy.DateTime(timezone=True)),
                sqlalchemy.Column('price', sqlalchemy.Float),
                schema=schema)
    monkeypatch.setattr(sqlalchemy.MetaData, 'reflect', reflect)
    monkeypatch.setattr(routing.psycopg2, 'connect', lambda *a, **k: _DriverConnection(log))
    yield log
    engine.dispose()


def _frame():
    import pandas as pd

    return pd.DataFrame({'replay_run_id': ['wk-test'], 'ticker': ['SPY'],
                         'ts': [pd.Timestamp('2026-11-16 14:00', tz='UTC')], 'price': [1.0]})


def _helper_call(path: str, table: str):
    from datetime import datetime, timezone

    import gcp.database as database

    df = _frame()
    if path == 'upsert_dataframe':
        return database.upsert_dataframe(df, table, ['replay_run_id', 'ticker', 'ts'])
    if path == 'bulk_insert_dataframe':
        return database.bulk_insert_dataframe(df, table)
    if path == 'bulk_copy_upsert':
        return database.bulk_copy_upsert(df, table, ['replay_run_id', 'ticker', 'ts'])
    if path == 'bulk_copy_update':
        return database.bulk_copy_update(df, table, ['replay_run_id', 'ticker', 'ts'], ['price'])
    if path == 'replace_rows_in_window':
        return database.replace_rows_in_window(
            df, table, {'replay_run_id': 'wk-test', 'ticker': 'SPY'}, 'ts',
            datetime(2026, 11, 16, tzinfo=timezone.utc), datetime(2026, 11, 17, tzinfo=timezone.utc))
    raise AssertionError(path)


HELPERS = ('upsert_dataframe', 'bulk_insert_dataframe', 'bulk_copy_upsert',
           'bulk_copy_update', 'replace_rows_in_window')


@pytest.mark.parametrize('path', HELPERS)
def test_a_run_writes_nothing_outside_the_replay_schema_helpers(fenced_db, path):
    from gcp.replay_store import ReplayWriteRefused

    with pytest.raises(ReplayWriteRefused) as caught:
        _helper_call(path, LIVE)
    assert caught.value.where == path
    assert fenced_db == []
    _helper_call(path, REPLAY)
    from gcp.replay_store import write_targets

    writes = [s for s in fenced_db if REPLAY in s]
    assert writes, fenced_db
    targets = {t for s in fenced_db for t in write_targets(s)}
    assert targets and all(t == REPLAY or t.startswith('tmp_') for t in targets), targets


def _run_sql(path: str, sql: str, *, temp: bool = False):
    import sqlalchemy

    import gcp.database as database
    import lib.agents.model_routing as routing

    create = f'CREATE TEMP TABLE {TEMP} (ticker TEXT)'
    if path == 'execute_sql':
        return database.execute_sql(sql)
    if path == 'engine_begin':      # the calibration writer's shape
        with database.get_engine().begin() as conn:
            if temp:
                conn.execute(sqlalchemy.text(create))
            conn.execute(sqlalchemy.text(sql))
        return None
    if path == 'raw_cursor':        # persist_level_map's shape
        raw = database.get_engine().connect().connection
        cur = raw.cursor()
        if temp:
            cur.execute(create)
        cur.execute(sql)
        return None
    if path == 'model_routing':     # the insight writer's shape
        conn = routing.connect()
        cur = conn.cursor()
        if temp:
            cur.execute(create)
        cur.execute(sql)
        return None
    raise AssertionError(path)


SQL_PATHS = ('execute_sql', 'engine_begin', 'raw_cursor', 'model_routing')


@pytest.mark.parametrize('kind', sorted(STATEMENTS))
@pytest.mark.parametrize('path', SQL_PATHS)
def test_a_run_writes_nothing_outside_the_replay_schema(fenced_db, path, kind):
    from gcp.replay_store import ReplayWriteRefused

    statement = STATEMENTS[kind]
    with pytest.raises(ReplayWriteRefused):
        _run_sql(path, statement.format(t=LIVE))
    assert fenced_db == []
    _run_sql(path, statement.format(t=REPLAY))
    assert fenced_db.count(statement.format(t=REPLAY)) == 1
    fenced_db.clear()
    temp_name = TEMP if path != 'execute_sql' else f'pg_temp.{TEMP}'
    _run_sql(path, statement.format(t=temp_name), temp=path != 'execute_sql')
    assert fenced_db.count(statement.format(t=temp_name)) == 1


def test_the_calibration_and_level_writers_are_fenced(fenced_db):
    import sqlalchemy

    import gcp.database as database
    from gcp.calibrate_level_params import UPSERT_SQL
    from gcp.replay_store import ReplayWriteRefused

    params = {name: None for name in re.findall(r'(?<!:):(\w+)', UPSERT_SQL)}
    with pytest.raises(ReplayWriteRefused):
        with database.get_engine().begin() as conn:
            conn.execute(sqlalchemy.text(UPSERT_SQL), [params])
    level_sql = ('INSERT INTO strat_levels (ticker, as_of, level_name, price) '
                 'VALUES (%s, %s, %s, %s) ON CONFLICT (ticker, as_of, level_name) '
                 'DO UPDATE SET price = EXCLUDED.price')
    with pytest.raises(ReplayWriteRefused):
        database.get_engine().connect().connection.cursor().executemany(level_sql, [()])
    assert fenced_db == []


def test_execute_returning_scalar_is_fenced(fenced_db):
    import gcp.database as database
    from gcp.replay_store import ReplayWriteRefused

    with pytest.raises(ReplayWriteRefused):
        database.execute_returning_scalar(
            "INSERT INTO premarket_analysis (ticker) VALUES ('SPY') RETURNING id")
    assert fenced_db == []
    got = database.execute_returning_scalar(
        "INSERT INTO replay.premarket_analysis (ticker) VALUES ('SPY') RETURNING id")
    assert got == 7
    assert len(fenced_db) == 1


def test_bulk_copy_upsert_does_not_fall_back_on_a_refusal(fenced_db, monkeypatch):
    import gcp.database as database
    from gcp.replay_store import ReplayWriteRefused

    called = []
    monkeypatch.setattr(database, 'upsert_dataframe', lambda *a, **k: called.append(a))
    with pytest.raises(ReplayWriteRefused):
        database.bulk_copy_upsert(_frame(), 'premarket_analysis', ['ticker'])
    assert called == [] and fenced_db == []

    # a refusal at the driver inside the COPY path is not swallowed either
    from gcp import replay_store

    real = replay_store.check_table
    monkeypatch.setattr(replay_store, 'check_table', lambda helper, table: None)
    monkeypatch.setattr(database, 'check_table', lambda helper, table: None, raising=False)
    with pytest.raises(ReplayWriteRefused):
        database.bulk_copy_upsert(_frame(), 'premarket_analysis', ['ticker'])
    assert called == []
    monkeypatch.setattr(replay_store, 'check_table', real)


def test_bulk_copy_update_ends_on_a_refusal_as_bulk_copy_upsert_does(fenced_db, monkeypatch, caplog):
    """A refusal inside bulk_copy_update's COPY path is re-raised after the
    rollback, as bulk_copy_upsert's is, and is not logged as a COPY failure."""
    import gcp.database as database
    from gcp import replay_store
    from gcp.replay_store import ReplayWriteRefused

    monkeypatch.setattr(replay_store, 'check_table', lambda helper, table: None)
    monkeypatch.setattr(database, 'check_table', lambda helper, table: None, raising=False)
    caplog.set_level('WARNING', logger='gcp.database')
    with pytest.raises(ReplayWriteRefused) as caught:
        database.bulk_copy_update(_frame(), 'premarket_analysis', ['replay_run_id', 'ticker'],
                                  ['price'])
    assert caught.value.targets == ('premarket_analysis',)
    assert not any('UPDATE premarket_analysis' in s for s in fenced_db)
    assert 'COPY path failed' not in caplog.text and 'raw_connection failed' not in caplog.text


def test_no_run_hands_out_the_drivers_objects(monkeypatch):
    import gcp.database as database
    import lib.agents.model_routing as routing
    from gcp import replay_store

    monkeypatch.delenv('REPLAY_RUN_ID', raising=False)
    for var in ('CLOUD_SQL_URL', 'CLOUD_SQL_CONNECTION_NAME'):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv('DB_HOST', 'localhost')
    monkeypatch.setenv('DB_USER', 'u')
    monkeypatch.setenv('DB_PASS', 'p')
    monkeypatch.setenv('DB_NAME', 'd')
    monkeypatch.setattr(database, '_engine', None)
    engine = database.get_engine()
    try:
        assert getattr(engine, '_replay_run_id', None) is None
        assert engine.url.host == 'localhost'
    finally:
        engine.dispose()
        monkeypatch.setattr(database, '_engine', None)

    driver = _DriverConnection([])
    monkeypatch.setattr(routing.psycopg2, 'connect', lambda *a, **k: driver)
    got = routing.connect()
    assert got is driver and type(got) is _DriverConnection
    assert not replay_store.is_fenced(got)


def test_a_run_builds_a_fenced_direct_engine(monkeypatch):
    import gcp.database as database
    from gcp import replay_store

    monkeypatch.setenv('REPLAY_RUN_ID', 'wk-test')
    monkeypatch.delenv('CLOUD_SQL_CONNECTION_NAME', raising=False)
    monkeypatch.setenv('DB_HOST', 'localhost')
    monkeypatch.setenv('DB_USER', 'u')
    monkeypatch.setenv('DB_PASS', 'p')
    monkeypatch.setenv('DB_NAME', 'd')
    monkeypatch.setattr(database, '_engine', None)
    made = []
    import pg8000.dbapi

    monkeypatch.setattr(pg8000.dbapi, 'connect',
                        lambda **kw: made.append(kw) or _DriverConnection([]))
    engine = database.get_engine()
    try:
        assert engine._replay_run_id == 'wk-test'
        raw = engine.pool._creator()
        assert replay_store.is_fenced(raw) and raw.replay_run_id == 'wk-test'
        assert made and made[0]['host'] == 'localhost' and made[0]['database'] == 'd'
    finally:
        engine.dispose()
        monkeypatch.setattr(database, '_engine', None)


def test_an_engine_built_before_the_run_refuses_its_connections(monkeypatch):
    """A connection made outside the run is never handed out inside it."""
    import sqlalchemy

    import gcp.database as database
    from gcp import replay_store

    monkeypatch.delenv('REPLAY_RUN_ID', raising=False)
    engine = sqlalchemy.create_engine(
        'postgresql+pg8000://', creator=lambda: _DriverConnection([]))
    monkeypatch.setattr(engine.dialect, 'initialize', lambda conn: None)
    database._refuse_unfenced_checkouts(engine)
    with engine.connect():
        pass
    with replay_store.run_context('wk-test'):
        with pytest.raises(replay_store.ReplayConfigError):
            with engine.connect():
                pass
    engine.dispose()


# -- the recorders below gcp.database (tests/gcp/replay_fixtures) --------------
# A read is answered by the test and recorded, whatever it names; only the
# dialect's own session statements, the pool's ping and pandas' table lookup,
# each matched as a whole statement, are answered by the recorder.

_SESSION_READS = (
    "SELECT current_schema() AS s, close FROM market_data_daily WHERE ticker = :t",
    "SELECT pg_catalog.version() AS v, close FROM market_data_daily WHERE ticker = :t",
    "SELECT current_setting('transaction_isolation') AS i, close FROM market_data_daily "
    "WHERE ticker = :t",
    "SELECT pg_catalog.pg_class.relname, close FROM pg_catalog.pg_class, market_data_daily "
    "WHERE ticker = :t",
)


@pytest.mark.parametrize('sql', _SESSION_READS)
def test_the_driver_recorder_answers_and_records_every_read(monkeypatch, sql):
    import pandas as pd

    import gcp.database as database
    from tests.gcp import replay_fixtures as fx

    monkeypatch.delenv('REPLAY_RUN_ID', raising=False)
    seen = []

    def answer(text, params, channel):
        seen.append(text)
        return pd.DataFrame({'answer': ['the test'], 'close': [1.0]})
    db = fx.DriverDb(answer=answer).install(monkeypatch)
    frame = database.query_to_dataframe_strict(sql, {'t': 'SPY'})
    assert list(frame['answer']) == ['the test']
    assert seen == [sql]
    assert sql in db.texts
    # the dialect's own session statements are recorded too
    for session in ('select pg_catalog.version()', 'select current_schema()',
                    'show transaction isolation level', 'show standard_conforming_strings'):
        assert session in db.texts, session


@pytest.mark.parametrize('sql', _SESSION_READS[:3])
def test_the_route_recorder_answers_a_read_from_its_route(monkeypatch, sql):
    import gcp.database as database
    from tests.gcp import replay_fixtures as fx

    monkeypatch.delenv('REPLAY_RUN_ID', raising=False)
    db = fx.RecordingDb(routes=[('FROM market_data_daily', lambda s, p: (['answer', 'close'],
                                                                       [('the test', 1.0)]))])
    db.install(monkeypatch)
    frame = database.query_to_dataframe_strict(sql, {'t': 'SPY'})
    assert list(frame['answer']) == ['the test']
    assert any('FROM market_data_daily' in s for s in db.driver_log)


@pytest.mark.parametrize('table, column, kind', [
    ('strat_levels', 'price', 'Numeric'),               # NUMERIC(12,4)
    ('replay.strat_levels', 'price', 'Numeric'),
    ('insight_reports', 'cost_usd', 'Numeric'),
    ('insight_reports_history', 'cost_usd', 'Numeric'),
    ('replay.insight_reports_history', 'cost_usd', 'Numeric'),
    ('replay.runs', 'tickers', 'ARRAY'),                # TEXT[]
    ('news_sentiment', 'topics', 'ARRAY'),              # ALTER ... ADD COLUMN ... TEXT[]
    ('intraday_bar_flags', 'side', 'Text'),             # a CHECK with commas on the line
])
def test_the_driver_recorder_reads_every_declared_type(table, column, kind):
    """tests/integration/test_replay_store_pg.py compares every table with
    the database; these are the declarations the first parser dropped."""
    from tests.gcp.replay_fixtures import schema_columns

    found = dict(schema_columns(table))
    assert column in found and type(found[column]).__name__ == kind, (table, found.get(column))
