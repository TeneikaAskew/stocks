"""Schema tests for the options revision ledger (FEAT-OPTION-001, chain
collector recovery, Design 4).

Spec: docs/superpowers/specs/2026-11-05-feat-option-001-chain-collector-recovery.md

`gcp/schema.sql` is read as text and split with `split_statement_groups`, the
way the apply job does, so the assertions run against what it would execute.
"""

from __future__ import annotations

import re
from pathlib import Path

from gcp.apply_schema import split_statement_groups

SCHEMA = Path(__file__).resolve().parents[2] / "gcp" / "schema.sql"

# (column, type, NOT NULL), in the order of Design 4.
LEDGER_COLUMNS = (
    ("ticker", "VARCHAR(10)", True),
    ("snapshot_date", "DATE", True),
    ("run_id", "CHAR(64)", True),
    ("run_header", "JSONB", True),
    ("captured_at", "TIMESTAMPTZ", True),
    ("computed_at", "TIMESTAMPTZ", True),
    ("published_at", "TIMESTAMPTZ", False),
    ("partition_content_sha256", "CHAR(64)", True),
    ("manifest_sha256", "CHAR(64)", True),
)

MANIFEST_COLUMNS = (
    ("run_id", "CHAR(64)", True),
    ("table_name", "TEXT", True),
    ("pk_json", "TEXT", True),
    ("disposition", "TEXT", True),
    ("content_sha256_before", "CHAR(64)", False),
    ("content_sha256_after", "CHAR(64)", False),
    ("source_identity", "JSONB", True),
    ("pipeline", "TEXT", True),
    ("configuration_sha256", "CHAR(64)", True),
    ("model_rule", "TEXT", True),
    ("artifact_sha256", "TEXT", True),
    ("code_identity", "TEXT", True),
)

PUBLICATION_INDEX = (
    "CREATE INDEX IF NOT EXISTS ix_options_partition_revisions_pub "
    "ON options_partition_revisions (ticker, snapshot_date, published_at)"
)


def _norm(stmt: str) -> str:
    """Strip comments and collapse whitespace."""
    lines = [ln.split("--")[0] for ln in stmt.splitlines()]
    return re.sub(r"\s+", " ", " ".join(lines)).strip().rstrip(";").strip()


def _table_body(table: str) -> str:
    """The text between the parentheses of the table's CREATE TABLE block."""
    found = re.findall(
        rf"^CREATE TABLE IF NOT EXISTS {table} \(\n(.*?)^\);",
        SCHEMA.read_text(), re.MULTILINE | re.DOTALL,
    )
    assert len(found) == 1, f"expected one block creating {table}, got {len(found)}"
    return _norm(found[0])


def _assert_table(table: str, expected, key: str) -> None:
    body = _table_body(table)
    parts = [part.strip() for part in re.split(r",(?![^(]*\))", body)]
    assert parts[-1] == key
    columns = {part.split(" ")[0]: part for part in parts[:-1]}
    assert list(columns) == [name for name, _, _ in expected]
    for name, sql_type, not_null in expected:
        definition = columns[name]
        assert definition.startswith(f"{name} {sql_type}"), definition
        assert ("NOT NULL" in definition) is not_null, definition


def test_ledger_tables_are_declared():
    _assert_table("options_partition_revisions", LEDGER_COLUMNS,
                  "PRIMARY KEY (ticker, snapshot_date, run_id)")
    _assert_table("options_recovery_manifest", MANIFEST_COLUMNS,
                  "PRIMARY KEY (run_id, table_name, pk_json)")


def test_ledger_tables_parse_as_single_statements():
    units = [
        [_norm(s) for s in unit]
        for unit in split_statement_groups(SCHEMA.read_text())
    ]
    for table in ("options_partition_revisions", "options_recovery_manifest"):
        head = f"CREATE TABLE IF NOT EXISTS {table} ("
        holding = [u for u in units if any(s.startswith(head) for s in u)]
        assert len(holding) == 1, table
        assert len(holding[0]) == 1, table
    assert [PUBLICATION_INDEX] in units
