"""The playbook outcome rows record the misprint rule they honoured
(FEAT-SIGNAL-001 misprint-aware consumers r3, done_when item 11).

Spec: docs/superpowers/specs/2026-11-30-feat-signal-001-misprint-aware-consumers-r3.md
(Design 5). ``gcp/schema.sql`` is read as text and split with
``split_statements``, the way the apply job does, so the assertions run
against what it would execute.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

import pytest

from gcp.apply_schema import split_statements

REPO = Path(__file__).resolve().parents[2]
SCHEMA = REPO / "gcp" / "schema.sql"
TABLES = ("premarket_analysis", "premarket_analysis_history")
COLUMNS = (("misprint_rule", "VARCHAR(32)"), ("misprints_ignored", "INTEGER"))

# Each CREATE TABLE statement, from its head to its terminating semicolon,
# hashed once on origin/main (`git show origin/main:gcp/schema.sql`, 65066dbd).
# A literal keeps the test hermetic: CI checks out one commit.
UNCHANGED_CREATE_SHA256 = {
    "market_data_intraday": "1008121edf22fdc28ee36d173d39a0ecc98f411e34061ae0e758d03827e164cc",
    "intraday_bar_flags": "84d9255bec7a74f6d31f38e150ef1ec2029260bbd8792df53cea9ebdd8551ea8",
    "intraday_bar_flag_coverage": "281f9f4015346ddbbd6de90a2143d0ffa2475ea21b803b0d213b5a12abc883d6",
    "signal_alerts": "5699c40119e4d90f7d46b0775361af72e71628a939cd5524a712e876f17e5039",
}


def _statements() -> list[str]:
    return split_statements(SCHEMA.read_bytes().decode())


def _norm(stmt: str) -> str:
    """Strip comments and collapse whitespace."""
    lines = [ln.split("--")[0] for ln in stmt.splitlines()]
    return re.sub(r"\s+", " ", " ".join(lines)).strip().rstrip(";").strip()


def _adds(table: str, column: str) -> list[tuple[int, str]]:
    """(statement index, normalised ADD clause) for every ``ALTER TABLE
    <table> ... ADD COLUMN ... <column>`` in the schema."""
    out = []
    for i, stmt in enumerate(_statements()):
        norm = _norm(stmt)
        if not re.match(rf"ALTER TABLE {table}\b", norm):
            continue
        for clause in norm[len(f"ALTER TABLE {table}"):].split(","):
            if re.search(rf"\bADD COLUMN\b.*\b{column}\b", clause):
                out.append((i, clause.strip()))
    return out


@pytest.mark.parametrize("table", TABLES)
@pytest.mark.parametrize("column, sql_type", COLUMNS)
def test_the_column_is_added_idempotently_nullable_and_without_default(table, column, sql_type):
    [(_, clause)] = _adds(table, column)
    assert clause == f"ADD COLUMN IF NOT EXISTS {column} {sql_type}", clause
    assert "NOT NULL" not in clause and "DEFAULT" not in clause


@pytest.mark.parametrize("column, _type", COLUMNS)
def test_the_history_alter_follows_the_history_create(column, _type):
    statements = _statements()
    [create] = [i for i, s in enumerate(statements)
                if _norm(s).startswith("CREATE TABLE IF NOT EXISTS premarket_analysis_history (")]
    [(alter, _)] = _adds("premarket_analysis_history", column)
    # Postgres rejects ALTER on a table that does not exist yet: on a fresh
    # database the CREATE must already have run.
    assert alter > create


@pytest.mark.parametrize("table, digest", sorted(UNCHANGED_CREATE_SHA256.items()))
def test_the_bar_and_alert_tables_are_byte_for_byte_as_on_main(table, digest):
    head = f"CREATE TABLE IF NOT EXISTS {table} ("
    [stmt] = [s for s in _statements() if head in s]
    span = stmt[stmt.index(head):]
    assert hashlib.sha256(span.encode()).hexdigest() == digest, table
