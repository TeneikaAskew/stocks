"""`upsert_dataframe_on` writes on the caller's connection and never ends the
transaction; `upsert_dataframe` still commits each chunk. No database: the
reflected table is injected into the reflection cache."""
from __future__ import annotations

from contextlib import contextmanager

import pandas as pd
import pytest
import sqlalchemy

import gcp.database as db


class _CallerOwnedConnection:
    """Records `execute`; any attempt to end or open a transaction fails."""

    def __init__(self):
        self.statements = []

    def execute(self, stmt):
        self.statements.append(stmt)

    def begin(self):
        raise AssertionError("begin() called on a caller-owned connection")

    def commit(self):
        raise AssertionError("commit() called on a caller-owned connection")

    def rollback(self):
        raise AssertionError("rollback() called on a caller-owned connection")


@pytest.fixture
def daily_vex(monkeypatch):
    tbl = sqlalchemy.Table(
        "daily_vex",
        sqlalchemy.MetaData(),
        sqlalchemy.Column("ticker", sqlalchemy.String, primary_key=True),
        sqlalchemy.Column("snapshot_date", sqlalchemy.Date, primary_key=True),
        sqlalchemy.Column("total_vex", sqlalchemy.Float),
    )
    monkeypatch.setitem(db._REFLECTED_TABLES, "daily_vex", tbl)
    return tbl


def _rows():
    return pd.DataFrame({
        "ticker": ["SPY", "QQQ", "IWM"],
        "snapshot_date": [pd.Timestamp("2026-12-24").date()] * 3,
        "total_vex": [1.0, 2.0, 3.0],
    })


def test_upsert_dataframe_on_never_commits(daily_vex):
    conn = _CallerOwnedConnection()

    written = db.upsert_dataframe_on(
        conn, _rows(), "daily_vex", ["ticker", "snapshot_date"], chunksize=2
    )

    assert written == 3
    assert len(conn.statements) == 2
    sql = str(conn.statements[0].compile(dialect=sqlalchemy.dialects.postgresql.dialect()))
    assert "ON CONFLICT (ticker, snapshot_date) DO UPDATE SET total_vex" in sql


def test_upsert_dataframe_on_refuses_naive_intraday_ts():
    conn = _CallerOwnedConnection()
    df = pd.DataFrame({"ts": [pd.Timestamp("2026-12-24 09:30")]})

    with pytest.raises(ValueError, match="naive timestamps"):
        db.upsert_dataframe_on(conn, df, "market_data_intraday", ["ts"])

    assert conn.statements == []


@pytest.mark.parametrize("helper", ["upsert_dataframe", "upsert_dataframe_on"])
def test_a_replay_run_writes_only_the_replay_schema(monkeypatch, helper):
    """The fence of tests/gcp/test_replay_store.py, for both upserts: with
    REPLAY_RUN_ID set, a live table is refused before anything is reflected or
    sent, and a replay table is written."""
    from gcp.replay_store import ReplayWriteRefused

    conn = _CallerOwnedConnection()
    reflected = []

    class _Engine:
        @contextmanager
        def begin(self):
            yield conn

    engine = _Engine()

    def reflect(bind, table):
        reflected.append((bind, table))
        schema, name = db._split_table(table)
        return sqlalchemy.Table(
            name, sqlalchemy.MetaData(),
            sqlalchemy.Column("ticker", sqlalchemy.String),
            sqlalchemy.Column("snapshot_date", sqlalchemy.Date),
            sqlalchemy.Column("total_vex", sqlalchemy.Float),
            schema=schema,
        )

    monkeypatch.setenv("REPLAY_RUN_ID", "wk-test")
    monkeypatch.setattr(db, "_REFLECTED_TABLES", {})
    monkeypatch.setattr(db, "_reflect_table", reflect)
    monkeypatch.setattr(db, "get_engine", lambda: engine)
    leading = (conn,) if helper == "upsert_dataframe_on" else ()

    def write(table):
        return getattr(db, helper)(*leading, _rows(), table, ["ticker", "snapshot_date"])

    with pytest.raises(ReplayWriteRefused) as caught:
        write("daily_vex")
    assert caught.value.where == helper
    assert caught.value.targets == ("daily_vex",)
    assert conn.statements == [] and reflected == []

    assert write("replay.daily_vex") == 3
    assert [str(s.table) for s in conn.statements] == ["replay.daily_vex"]
    bind = conn if helper == "upsert_dataframe_on" else engine
    assert reflected == [(bind, "replay.daily_vex")]


def test_upsert_dataframe_still_commits_per_chunk(daily_vex, monkeypatch):
    transactions = []

    class _Engine:
        @contextmanager
        def begin(self):
            statements = []
            yield type("Conn", (), {"execute": staticmethod(statements.append)})()
            transactions.append(statements)

    monkeypatch.setattr(db, "get_engine", lambda: _Engine())

    written = db.upsert_dataframe(
        _rows(), "daily_vex", ["ticker", "snapshot_date"], chunksize=2
    )

    assert written == 3
    assert [len(t) for t in transactions] == [1, 1]
