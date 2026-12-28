"""Real-SQL tests for the options chain recovery path (FEAT-OPTION-001).

Run against an ephemeral Postgres loaded with `gcp/schema.sql`; see
`tests/integration/conftest.py`.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
import pytest
import sqlalchemy

from gcp.database import upsert_dataframe_on

_VEX_DDL = Path(__file__).resolve().parents[2] / "gcp" / "queries" / "p7_vex_cache.sql"
_VEX_COUNT = sqlalchemy.text("SELECT count(*) FROM daily_vex")


@pytest.fixture
def daily_vex(db_engine):
    """`daily_vex` is not in `gcp/schema.sql`; create it from its own DDL and
    leave it empty."""
    ddl = "\n".join(
        line for line in _VEX_DDL.read_text().splitlines()
        if not line.lstrip().startswith("--")
    )
    truncate = sqlalchemy.text("TRUNCATE TABLE daily_vex")
    with db_engine.begin() as conn:
        for statement in filter(str.strip, ddl.split(";")):
            conn.execute(sqlalchemy.text(statement))
        conn.execute(truncate)
    yield db_engine
    with db_engine.begin() as conn:
        conn.execute(truncate)


def test_upsert_on_rolls_back_with_its_transaction(daily_vex):
    df = pd.DataFrame({
        "ticker": ["SPY", "QQQ"],
        "snapshot_date": [date(2026, 12, 24)] * 2,
        "total_vex": [1.0, 2.0],
    })

    with daily_vex.connect() as conn:
        transaction = conn.begin()
        assert upsert_dataframe_on(conn, df, "daily_vex", ["ticker", "snapshot_date"]) == 2
        assert conn.execute(_VEX_COUNT).scalar_one() == 2
        transaction.rollback()

    with daily_vex.connect() as other:
        assert other.execute(_VEX_COUNT).scalar_one() == 0
