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
