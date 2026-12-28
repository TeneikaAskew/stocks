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
