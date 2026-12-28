#!/usr/bin/env python3
"""
Cloud SQL (PostgreSQL) connection utilities.

Environment variables required (set via Cloud Run job env or .env file):
    CLOUD_SQL_CONNECTION_NAME  e.g. my-project:us-east1:trading-db
    DB_USER                    e.g. trading_user
    DB_PASS                    (password)
    DB_NAME                    e.g. trading
    GCS_BUCKET                 e.g. gs://my-project-trading-data

Usage:
    from gcp.database import get_engine, upsert_dataframe, query_to_dataframe
"""

import atexit
import os
import logging
import re
import threading
from typing import List, Optional, Sequence

import pandas as pd

from gcp.replay_store import (
    ReplayConfigError, ReplayWriteRefused, check_statement, check_table, current_run,
    fence, is_fenced,
)

logger = logging.getLogger(__name__)

# ── lazy imports so the module loads even without the cloud packages installed ──
_engine = None
# The Cloud SQL Connector owns an aiohttp ClientSession it uses to fetch the
# ephemeral client cert from the SQL Admin API. Nothing closed it, so every
# job exited with `ERROR asyncio - Unclosed client session` — ERROR severity
# on a purely cosmetic leak, which is exactly the kind of line that trains
# operators to ignore ERROR. Held module-level so the atexit hook below can
# close it; the _getconn closure needs it alive for the engine's lifetime.
_connector = None
# Guards the get_engine() singleton. Before the API handlers moved off the
# event loop they were serialised by it, so the unlocked check-then-create
# below could never interleave. Under threadpool dispatch two cold-start
# requests can both see `_engine is None` and each build a Cloud SQL Connector
# plus its own 5+2 pool, quietly multiplying the connection ceiling exactly
# when the instance is least able to absorb it.
_engine_lock = threading.Lock()


def _connection_name() -> Optional[str]:
    return os.environ.get('CLOUD_SQL_CONNECTION_NAME')


def is_cloud_sql_configured() -> bool:
    """Return True when a database backend is configured.

    Recognises BOTH connection modes get_engine() can connect with:
      * Cloud SQL Connector — CLOUD_SQL_CONNECTION_NAME + DB_USER/PASS/NAME
        (production)
      * direct DB_HOST — DB_HOST + DB_USER/PASS/NAME (local dev / the CI
        integration-test Postgres). See _direct_db_url().

    Callers use this as a fail-fast guard before get_engine() (e.g.
    signal_monitor's loop/replay guards and persistence paths). It must
    return True for every mode get_engine() can actually use, or a
    DB_HOST run would be aborted before the direct engine is reached.
    """
    if not all(os.environ.get(v) for v in ('DB_USER', 'DB_PASS', 'DB_NAME')):
        return False
    return bool(
        os.environ.get('CLOUD_SQL_CONNECTION_NAME') or os.environ.get('DB_HOST')
    )


def _direct_db_url() -> Optional[str]:
    """Build a direct `postgresql+pg8000://` URL when `DB_HOST` is set.

    This path exists for local development and the CI integration-test
    job, which run against a plain Postgres container — NOT Cloud SQL.
    Production never sets `DB_HOST` (it sets `CLOUD_SQL_CONNECTION_NAME`),
    so the Cloud SQL Connector path in `get_engine()` is untouched in
    prod. If both are somehow set, the explicit host wins.

    Requires `DB_USER` / `DB_PASS` / `DB_NAME` alongside `DB_HOST`;
    `DB_PORT` defaults to 5432.
    """
    host = os.environ.get('DB_HOST')
    if not host:
        return None
    from urllib.parse import quote_plus
    user = quote_plus(os.environ.get('DB_USER', ''))
    password = quote_plus(os.environ.get('DB_PASS', ''))
    db = os.environ.get('DB_NAME', '')
    port = os.environ.get('DB_PORT', '5432')
    return f"postgresql+pg8000://{user}:{password}@{host}:{port}/{db}"


def get_engine():
    """Return a SQLAlchemy engine.

    Two connection modes, selected by environment:
      * `DB_HOST` set → a direct connection to a plain Postgres (local
        dev / CI integration-test container). See `_direct_db_url()`.
      * otherwise → Cloud SQL via the Python Connector (production).

    Uses a module-level singleton so connections are reused across calls.
    """
    global _engine
    if _engine is not None:
        return _engine

    with _engine_lock:
        # Re-check under the lock: a contender may have built it while we
        # waited, and returning early here is what keeps the pool a singleton.
        if _engine is not None:
            return _engine
        return _build_engine()


def _build_engine():
    """Construct the engine. Callers MUST hold `_engine_lock`."""
    global _engine

    # FEAT-REPLAY-001: with a replay run set when the engine is built, every
    # connection it makes is wrapped by the write fence (gcp/replay_store.py)
    # and keeps that run id. With none, the drivers' own objects are handed out.
    run = current_run()
    direct_url = _direct_db_url()
    if direct_url:
        import sqlalchemy
        # Same pool config as the Cloud SQL engine below: pool_pre_ping
        # guards dropped connections on long local-dev sessions (same
        # failure mode as the 2026-05-14 Cloud SQL TLS postmortem), and
        # tests/gcp/test_database_pool_pre_ping.py pins all of these args.
        if run is None:
            _engine = sqlalchemy.create_engine(
                direct_url,
                pool_size=5,
                max_overflow=2,
                pool_timeout=30,
                pool_recycle=1800,
                pool_pre_ping=True,
            )
        else:
            def _fenced_direct():
                import pg8000.dbapi
                return fence(pg8000.dbapi.connect(
                    user=os.environ.get('DB_USER', ''),
                    password=os.environ.get('DB_PASS', ''),
                    host=os.environ['DB_HOST'],
                    port=int(os.environ.get('DB_PORT', '5432')),
                    database=os.environ.get('DB_NAME', ''),
                ), run)

            _engine = sqlalchemy.create_engine(
                "postgresql+pg8000://",
                creator=_fenced_direct,
                pool_size=5,
                max_overflow=2,
                pool_timeout=30,
                pool_recycle=1800,
                pool_pre_ping=True,
            )
        _engine._replay_run_id = run
        _refuse_unfenced_checkouts(_engine)
        logger.info(
            "Direct DB engine created: %s:%s/%s",
            os.environ.get('DB_HOST'),
            os.environ.get('DB_PORT', '5432'),
            os.environ.get('DB_NAME'),
        )
        return _engine

    if not is_cloud_sql_configured():
        raise RuntimeError(
            "Cloud SQL not configured. Set CLOUD_SQL_CONNECTION_NAME, "
            "DB_USER, DB_PASS, DB_NAME environment variables "
            "(or DB_HOST for a direct/local Postgres connection)."
        )

    try:
        from google.cloud.sql.connector import Connector
        import sqlalchemy

        # refresh_strategy="lazy": refresh the ephemeral client cert on
        # demand at connect time rather than via a background scheduler.
        # The background refresher is unreliable on Cloud Run with
        # request-based CPU (throttled between requests), so the cert can
        # go stale and the next request hits a delayed/failed connection.
        global _connector
        connector = Connector(refresh_strategy="lazy")
        _connector = connector

        def _getconn():
            conn = connector.connect(
                _connection_name(),
                "pg8000",
                user=os.environ['DB_USER'],
                password=os.environ['DB_PASS'],
                db=os.environ['DB_NAME'],
            )
            return conn if run is None else fence(conn, run)

        _engine = sqlalchemy.create_engine(
            "postgresql+pg8000://",
            creator=_getconn,
            pool_size=5,
            max_overflow=2,
            pool_timeout=30,
            pool_recycle=1800,
            # pool_pre_ping issues a cheap SELECT 1 before handing out a
            # pooled connection — catches stale/dropped connections
            # (Cloud SQL TLS sessions can silently die mid-job during
            # long backfills; observed 2026-05-14 at [675/1038] in
            # fetch-market-data after ~2h 45m of continuous use).
            # Stale connection → ping fails → SQLAlchemy invalidates
            # and creates a fresh one. Net cost: one extra round-trip
            # per checkout (~5 ms on Cloud SQL).
            pool_pre_ping=True,
        )
        _engine._replay_run_id = run
        _refuse_unfenced_checkouts(_engine)
        logger.info("Cloud SQL engine created: %s", _connection_name())
        return _engine

    except ImportError as e:
        raise ImportError(
            "Install cloud-sql-python-connector: "
            "pip install 'cloud-sql-python-connector[pg8000]' sqlalchemy"
        ) from e


def _refuse_unfenced_checkouts(engine) -> None:
    """Refuse to hand out, while a replay run is set, a pooled connection
    that was made without the fence (an engine built before the run began).
    With no run set the check is one lookup and changes nothing."""
    import sqlalchemy

    def _checkout(dbapi_connection, connection_record, connection_proxy):
        run = current_run()
        if run is not None and not is_fenced(dbapi_connection):
            raise ReplayConfigError(
                f"replay run {run!r} is set but the database engine was built "
                "without it, so its connections are not fenced")

    sqlalchemy.event.listen(engine, "checkout", _checkout)


@atexit.register
def _close_cloud_sql_connector() -> None:
    """Close the Cloud SQL Connector's aiohttp session at process exit.

    Cleanup only — any real error has already propagated from the work the
    job was doing, and a failure to tidy up must not change the exit code
    of a job that otherwise succeeded (CLAUDE.md Rule 3.7 permits swallowing
    exactly here, and nowhere else in this module).
    """
    global _connector
    if _connector is None:
        return
    try:
        _connector.close()
    except Exception as exc:  # cleanup — original error already propagated
        logger.debug("Cloud SQL Connector close failed at exit: %s", exc)
    finally:
        _connector = None


def query_to_dataframe(sql: str, params: Optional[dict] = None) -> pd.DataFrame:
    """Run a SELECT query and return results as a DataFrame.

    Uses sqlalchemy.text() so named parameters (:name style) are handled
    correctly regardless of the underlying DBAPI (pg8000, psycopg2, etc.).
    Returns an empty DataFrame on error (so callers can fall back gracefully).

    WARNING — this SWALLOWS errors (CLAUDE.md Rule 3.7 "silent fallback").
    A connection failure / missing relation returns an empty DataFrame that
    callers cannot distinguish from a legitimate zero-row result. Do NOT use
    it where "query failed" must surface as an error (e.g. an API endpoint
    that should return 5xx on a real DB failure). Use
    ``query_to_dataframe_strict`` for those paths. (This function is left
    swallowing for the existing callers that depend on the behaviour; see the
    fallback-audit backlog.)
    """
    try:
        import sqlalchemy
        engine = get_engine()
        with engine.connect() as conn:
            return pd.read_sql(sqlalchemy.text(sql), conn, params=params)
    except Exception as e:
        logger.warning("Cloud SQL query failed: %s", e)
        return pd.DataFrame()


def query_to_dataframe_strict(sql: str, params: Optional[dict] = None,
                              timeout_s: Optional[float] = None) -> pd.DataFrame:
    """Run a SELECT and return a DataFrame — RAISES on any failure.

    The non-swallowing sibling of ``query_to_dataframe``. A connection error,
    missing relation, SQL error, etc. propagates to the caller instead of
    being masked as an empty DataFrame. This is the correct path for callers
    that must tell "query failed" apart from "query succeeded, zero rows" —
    e.g. the earnings API router, which turns a propagated exception into a
    real 5xx (CLAUDE.md Rule 3.7: INTERNAL failures fail loud, never fabricate
    an empty result).

    An empty DataFrame returned by this function therefore unambiguously means
    "the query ran and matched no rows", never "the DB was unreachable".

    ``timeout_s`` bounds server-side wall-time for this one statement. A
    query that exceeds it raises (SQLSTATE 57014) rather than running until
    the *caller's* Cloud Run task-timeout kills the whole job — the failure
    mode behind issue #765, where one unindexed watchdog query consumed a
    3600s budget and took every other check down with it, reporting nothing.
    Applied via ``SET LOCAL`` inside an explicit transaction so the bound is
    transaction-scoped and cannot leak back to the pool on this connection.
    """
    import sqlalchemy
    engine = get_engine()
    with engine.connect() as conn:
        if timeout_s is None:
            return pd.read_sql(sqlalchemy.text(sql), conn, params=params)
        # Postgres SET does not accept bind parameters; int() coercion is
        # what keeps this interpolation safe.
        with conn.begin():
            conn.execute(sqlalchemy.text(
                f"SET LOCAL statement_timeout = {int(timeout_s * 1000)}"))
            return pd.read_sql(sqlalchemy.text(sql), conn, params=params)


# pg8000 packs the bind-parameter count as an unsigned 16-bit short, so
# any single statement with more than 65535 params crashes deep in
# `struct.pack('H', ...)`. The fixed `chunksize=2000` default is only
# safe when the target table has ≤ 32 columns; wider tables (e.g.
# `earnings_reactions` at 35+ cols, growing as PR #239/#240 add ATR and
# swing-window cols) silently overflow and the job exits 1.
#
# `_max_safe_chunksize` shrinks the requested chunksize so
# `chunksize × n_cols + safety_margin ≤ PG_PARAM_LIMIT`. The 5000-param
# margin reserves headroom for the ON CONFLICT … SET clause params (one
# per `update_col`, scaled per-row in pg_insert's compiled form).
PG_PARAM_LIMIT = 65535
_PG_PARAM_SAFETY_MARGIN = 5000


def _max_safe_chunksize(n_cols: int, requested_chunksize: int) -> int:
    # No artificial floor — Codex review on PR #256 caught that an earlier
    # `max(100, ...)` floor would silently overflow on pathologically wide
    # tables (n_cols=1000 → 100×1000 + 5000 = 105 000 > 65535, the exact
    # failure this helper exists to prevent). PostgreSQL caps tables at
    # 1600 columns, so (65535-5000) // n_cols is always >= 37 for any
    # legal table — the `max(1, …)` guard only activates on impossible
    # input and prevents `range(0, len, 0)` from crashing.
    if n_cols <= 0:
        return requested_chunksize
    max_safe = max(1, (PG_PARAM_LIMIT - _PG_PARAM_SAFETY_MARGIN) // n_cols)
    return min(requested_chunksize, max_safe)


def _coerce_int_columns(df: pd.DataFrame, tbl) -> pd.DataFrame:
    """Coerce DataFrame columns that map to INTEGER-family SQL columns
    back to int, returning a new DataFrame (the input is not mutated).

    Why this exists — the recurring ``22P02`` bug class:
        pandas widens an INTEGER column to ``float64`` the moment ANY
        row in it carries a NaN. pg8000 then binds the value as the
        string ``"15.0"`` / ``"-1.0"``, and Postgres rejects it with
        ``22P02 invalid input syntax for type integer``.

        This had been patched per-caller (``gcp/historical_signals.py``
        ``bulk_insert._INT_COLS``; ``scripts/run_backtest.py``
        ``persist_trades._INT_COLS``) — but every NEW writer that built
        an INT column with a possible NaN reintroduced it. Doing the
        coercion HERE, in the shared write path, keyed off the target
        table's reflected column types, kills the bug class for every
        caller, present and future.

    Coercion rule: NaN / None → None (SQL NULL); any other value → int.
    Non-INTEGER columns are left untouched. ``SmallInteger`` and
    ``BigInteger`` both subclass ``sqlalchemy.Integer`` so all three
    INT widths are covered by the single isinstance check.
    """
    import sqlalchemy

    int_cols = [
        c.name for c in tbl.columns
        if isinstance(c.type, sqlalchemy.Integer)
        and c.name in df.columns
    ]
    if not int_cols:
        return df

    df = df.copy()
    for col in int_cols:
        # Build an explicit object-dtype Series. A plain assignment of a
        # [int, None, int, ...] list lets pandas re-infer the column as
        # float64 (None → NaN) — re-widening it and defeating the whole
        # coercion. dtype=object pins it so the column holds real Python
        # ints and None, which pg8000 binds as INTEGER / NULL.
        df[col] = pd.Series(
            [None if pd.isna(v) else int(v) for v in df[col]],
            index=df.index,
            dtype=object,
        )
    return df


def _na_to_none_records(records: list[dict]) -> list[dict]:
    """Coerce pandas NA scalars (NaN / NaT) in row dicts to None so they bind as
    SQL NULL — NOT a float8 'NaN' literal. A NaN written into a float8 column is a
    valid, non-NULL value that silently breaks `WHERE col IS NULL` checks
    downstream (CLAUDE.md §3.7 — the same class of bug as the 2026-06-07 audit
    found in flip_price / distance_to_king_pct / distance_to_gate_pct, 56.7% of
    flip_price rows stored as NaN instead of NULL).

    Complements `_coerce_int_columns` (which already maps NaN→None for INT-family
    columns) by covering FLOAT / other columns, for ALL `upsert_dataframe`
    callers. The COPY fast path (`bulk_copy_upsert`) already renders NaN as the
    CSV NULL token; this closes the pg8000 bind fallback path.
    """
    def _fix(v):
        try:
            return None if pd.isna(v) else v
        except (TypeError, ValueError):
            return v  # non-scalar (list/array) — leave as-is
    return [{k: _fix(v) for k, v in r.items()} for r in records]


# Per-process cache of reflected Table objects for upsert_dataframe.
# Keyed by table name as given (a schema-qualified name keeps its schema);
# populated lazily on first upsert against a table. See the comment at the
# use site for why this is safe.
_REFLECTED_TABLES: dict = {}


def _split_table(table: str) -> tuple[Optional[str], str]:
    """(schema, name) of a table argument: `replay.premarket_analysis` is
    ('replay', 'premarket_analysis'), a bare name has no schema. Each part
    must be a plain lower-case identifier."""
    parts = table.split('.')
    if len(parts) > 2 or not all(_IDENT.match(p) for p in parts):
        raise ValueError(f"bad table name {table!r}")
    return (parts[0], parts[1]) if len(parts) == 2 else (None, parts[0])


def _reflect_table(bind, table: str):
    """The reflected Table of `table`, schema-qualified names included.
    `bind` is an engine, or a caller-owned connection."""
    import sqlalchemy

    schema, name = _split_table(table)
    meta = sqlalchemy.MetaData()
    meta.reflect(bind=bind, schema=schema, only=[name])
    return meta.tables[table]


# Tables whose timestamp columns must arrive as tz-aware instants. A naive
# value is bound as `timestamp` and Postgres (TimeZone=UTC) reads it as UTC,
# so a writer that hands over naive Eastern wall time silently stores it four
# or five hours off. That is how market_data_intraday came to hold two
# conventions (CLAUDE.md 3.9). Refusing naive values here is the backstop for
# any writer, present or future; the writers themselves convert with
# lib.eastern_time.eastern_index_to_utc.
_UTC_TS_COLUMNS: dict[str, tuple[str, ...]] = {
    "market_data_intraday": ("ts",),
    "replay.intraday_bars": ("ts",),
}


def _require_utc_ts(df: pd.DataFrame, table: str) -> None:
    """Raise ValueError if a guarded timestamp column holds a naive value."""
    for col in _UTC_TS_COLUMNS.get(table, ()):
        if col not in df.columns or df.empty:
            continue
        s = df[col]
        if isinstance(s.dtype, pd.DatetimeTZDtype):
            continue
        if pd.api.types.is_datetime64_dtype(s):
            naive = True
        else:
            naive = any(getattr(v, "tzinfo", None) is None
                        for v in s.dropna())
        if naive:
            raise ValueError(
                f"{table}.{col} received naive timestamps; convert them to UTC "
                "instants first (lib.eastern_time.eastern_index_to_utc for vendor "
                "Eastern wall time). A naive value would be stored as if it were UTC."
            )


def _upsert_statement(tbl, batch: list[dict], conflict_cols: List[str],
                      update_cols: List[str]):
    """One chunk's INSERT ... ON CONFLICT statement (DO NOTHING when there is
    nothing to update)."""
    from sqlalchemy.dialects.postgresql import insert as pg_insert

    stmt = pg_insert(tbl).values(batch)
    if update_cols:
        return stmt.on_conflict_do_update(
            index_elements=conflict_cols,
            set_={col: stmt.excluded[col] for col in update_cols},
        )
    return stmt.on_conflict_do_nothing(index_elements=conflict_cols)


def _prepare_upsert(
    df: pd.DataFrame,
    table: str,
    conflict_cols: List[str],
    update_cols: Optional[List[str]],
    chunksize: int,
    bind,
):
    """Fit a non-empty DataFrame to its table before writing.

    `bind` (engine or connection) is used only to reflect a table that is not
    cached yet. Returns (tbl, records, update_cols, effective_chunksize).
    """
    # Reflection is a handful of information_schema round-trips (~0.5s
    # over pg8000 + Cloud SQL Connector). Batch jobs call upsert_dataframe
    # once per ticker × thousands of tickers (issue #751), so cache the
    # reflected Table per process. Schema never changes mid-job — the
    # apply-schema-migrations Cloud Run Job runs in its own process.
    # Thread-safe: worst case two threads reflect concurrently and one
    # harmlessly overwrites the other with an equivalent Table.
    tbl = _REFLECTED_TABLES.get(table)
    if tbl is None:
        tbl = _reflect_table(bind, table)
        _REFLECTED_TABLES[table] = tbl

    # Only keep DataFrame columns that actually exist in the table schema.
    # Extra columns in the DataFrame (e.g. from source files) would cause a
    # KeyError when building the ON CONFLICT SET clause.
    #
    # WARN on every dropped column so missing schema migrations don't hide
    # silently. Past pain: the premarket-brief computed `playbook` per
    # ticker but the column was missing from premarket_analysis, so the
    # rich playbook text was dropped invisibly on every run for weeks.
    # See PR #126 for the schema fix that added the column.
    table_col_names = {col.name for col in tbl.columns}
    dropped = [c for c in df.columns if c not in table_col_names]
    if dropped:
        logger.warning(
            "upsert_dataframe(%s): dropping %d DataFrame column(s) "
            "not present in table schema: %s. If these are meant to "
            "persist, add them to gcp/schema.sql.",
            table, len(dropped), dropped,
        )
    df = df[[c for c in df.columns if c in table_col_names]]

    # Coerce INTEGER-family columns back to int (pandas float-widening on
    # NaN → pg8000 binds "15.0" → Postgres 22P02). Keyed off the reflected
    # table schema so it's automatic for every caller. See _coerce_int_columns.
    df = _coerce_int_columns(df, tbl)

    if update_cols is None:
        update_cols = [c for c in df.columns if c not in conflict_cols]

    records = df.to_dict(orient='records')
    effective_chunksize = _max_safe_chunksize(len(df.columns), chunksize)
    if effective_chunksize < chunksize:
        logger.info(
            "upsert_dataframe(%s): table has %d columns; capping chunksize "
            "from %d to %d to stay under pg8000's 65535 bind-param limit.",
            table, len(df.columns), chunksize, effective_chunksize,
        )
    return tbl, records, update_cols, effective_chunksize


def upsert_dataframe(
    df: pd.DataFrame,
    table: str,
    conflict_cols: List[str],
    update_cols: Optional[List[str]] = None,
    chunksize: int = 2000,
) -> int:
    """Upsert a DataFrame into a Cloud SQL table using ON CONFLICT DO UPDATE.

    Parameters
    ----------
    df            : DataFrame to write
    table         : Target table name
    conflict_cols : Column(s) forming the UNIQUE constraint
    update_cols   : Columns to overwrite on conflict (defaults to all non-conflict cols)
    chunksize     : Rows per batch

    Returns the total number of rows upserted.
    """
    check_table('upsert_dataframe', table)
    _require_utc_ts(df, table)
    if df.empty:
        return 0

    engine = get_engine()
    tbl, records, update_cols, effective_chunksize = _prepare_upsert(
        df, table, conflict_cols, update_cols, chunksize, engine
    )

    total = 0
    # Re-checkout the connection per chunk so pool_pre_ping fires each
    # time. Pre-fix this function held one `engine.begin()` checkout
    # across every chunk, which meant the TLS session that died mid-job
    # was never re-validated — the next `conn.execute()` hit the dead
    # pg8000 socket and surfaced SSL BAD_LENGTH. Codex P1 on PR #483
    # called this out. Each chunk is now its own committed transaction;
    # for idempotent upserts (ON CONFLICT DO UPDATE / DO NOTHING) this
    # is actually preferable — partial progress is durable on crash.
    # Cost: ~5 ms per checkout × N chunks.
    for i in range(0, len(records), effective_chunksize):
        # NaN/NaT → None PER CHUNK so they bind as SQL NULL, not a float8 'NaN'
        # (§3.7). Done per-chunk (not on the whole frame up front) so a large
        # table — e.g. strat_features_1m at ~1M rows — doesn't double its memory
        # and OOM (the bug that killed the 2026-06-08 SPY rebuild).
        batch = _na_to_none_records(records[i: i + effective_chunksize])
        stmt = _upsert_statement(tbl, batch, conflict_cols, update_cols)

        with engine.begin() as conn:
            conn.execute(stmt)
        total += len(batch)

    logger.info("Upserted %d rows into %s", total, table)
    return total


def upsert_dataframe_on(
    conn,
    df: pd.DataFrame,
    table: str,
    conflict_cols: List[str],
    update_cols: Optional[List[str]] = None,
    chunksize: int = 2000,
) -> int:
    """`upsert_dataframe` on a caller-owned SQLAlchemy Connection.

    Every chunk runs on `conn`; this function never begins, commits or rolls
    back, so the rows persist or vanish with the caller's transaction.

    Returns the number of rows sent.
    """
    check_table('upsert_dataframe_on', table)
    _require_utc_ts(df, table)
    if df.empty:
        return 0

    tbl, records, update_cols, effective_chunksize = _prepare_upsert(
        df, table, conflict_cols, update_cols, chunksize, conn
    )

    total = 0
    for i in range(0, len(records), effective_chunksize):
        batch = _na_to_none_records(records[i: i + effective_chunksize])
        conn.execute(_upsert_statement(tbl, batch, conflict_cols, update_cols))
        total += len(batch)

    logger.info("Wrote %d rows into %s (caller's transaction)", total, table)
    return total


_IDENT = re.compile(r"^[a-z_][a-z0-9_]*$")


class WindowChanged(RuntimeError):
    """The replace window gained rows between the lock and the DELETE."""


def replace_rows_in_window(
    df: pd.DataFrame,
    table: str,
    key: dict,
    ts_col: str,
    start,
    end,
    chunksize: int = 2000,
    max_delete_ratio: Optional[float] = None,
    verify=None,
    clear_tables: Sequence[str] = (),
    clear_key: Sequence[str] = ("ticker",),
    cleared: Optional[dict] = None,
    spare_ts: Sequence = (),
    clear_span_tables: Sequence[str] = (),
    advisory_locks: Sequence[int] = (),
) -> tuple[int, int]:
    """Atomically replace every row of *table* matching *key* with
    ``start <= ts_col < end`` by the rows of *df*. Returns (deleted, inserted).

    DELETE and INSERT run in ONE transaction, so a failure part-way leaves the
    old rows in place rather than a hole. Built for re-framing
    market_data_intraday (CLAUDE.md 3.9): an upsert cannot remove a row stored
    at the wrong key, only a delete over the window can.

    Every row of *df* must match *key* and fall inside the window; anything
    else is refused before the transaction opens, because inserting outside
    the deleted window could overwrite a neighbouring month's rows.
    *start* / *end* must be tz-aware.

    ``max_delete_ratio``: if the DELETE removes more than this multiple of
    the rows being inserted, raise inside the transaction so nothing is
    committed. A backstop against a wrong window or list wiping rows the
    insert does not restore.

    ``verify``: called as ``verify(conn)`` inside the transaction AFTER the
    window's rows are row-locked (``SELECT ... FOR UPDATE``, 30 s lock
    timeout) and BEFORE the DELETE. It re-checks whatever the caller decided
    from an earlier read and raises if that no longer holds, which rolls
    everything back. Without it a writer committing between the caller's read
    and this DELETE loses its rows (Codex P1 on #1185).

    Only this key's window is locked: updates to those rows wait until
    commit, then apply on top (newest write wins), and nothing else in the
    table is blocked. A table lock serialised every parallel migration task
    against each other and stalled every production writer while a month was
    swapped (Codex P1 on #1185). A key INSERTED into the window after the lock
    is not a locked row, so the DELETE must remove exactly the rows locked;
    any other count raises ``WindowChanged`` and rolls back.

    ``clear_tables``: tables derived from *table*, keyed by the ``clear_key``
    columns of *key* (default ticker) and ``ts_col``. Their rows in the window are deleted in the SAME
    transaction, because a replace that moves keys leaves derived rows at
    keys no source row has any more (Codex P1 on #1185). A table that does
    not exist is skipped. Counts are written to ``cleared`` when given; the
    caller rebuilds the derived tables afterwards.

    ``spare_ts``: keys (tz-aware, inside the window) the swap leaves exactly as
    they are: the row lock and the DELETE both exclude them, so they keep their
    values and their ``inserted_at``, and a frame holding one is refused before
    the transaction opens. Rows that sit inside the window and are not the
    caller's to replace (the previous month's late vendor bars, FEAT-DATA-001).
    The returned ``deleted``, the locked-rows check and ``max_delete_ratio``
    all count the rows the DELETE removed, so spared rows are in none of them.
    The ``clear_tables`` deletes still cover the whole window.

    ``clear_span_tables``: tables derived from *table* whose rows record, in
    ``read_start`` and ``read_end``, the span of source rows they were
    computed from (the bar flags and their coverage, FEAT-DATA-001). A ``ts``
    clear is not enough for them: a row keyed outside the window can rest on
    rows inside it. In the SAME transaction, after the ``clear_tables``
    deletes, their rows of the ``clear_key`` columns whose
    ``[read_start, read_end)`` overlaps the window are deleted and counted in
    ``cleared`` with the others. A bad name is refused before the transaction
    opens and a table that does not exist is skipped, as for ``clear_tables``.

    ``advisory_locks``: 64-bit keys of transaction-scoped advisory locks the
    swap takes before it locks or changes any row, so that it and a writer of
    a ``clear_span_tables`` table that takes the same key never interleave
    (the bar flag pass, issue #1982). Given any, the transaction first sets
    the 30 s lock timeout, then runs ONE statement that reads the isolation
    back and takes every key in ascending order, and only then its row lock,
    ``verify``, DELETE, inserts and clears. The lock is a statement of its
    own: a statement's snapshot is taken when it starts, so the clears that
    follow see what a lock holder committed while this waited. That needs
    READ COMMITTED, so any other isolation raises before a row is locked. A
    key that is not an ``int`` in the signed 64-bit range raises ValueError
    before the transaction opens. A lock not granted within the timeout
    raises inside the transaction and nothing commits.
    """
    check_table('replace_rows_in_window', table)
    import sqlalchemy
    from sqlalchemy.dialects.postgresql import insert as pg_insert

    _require_utc_ts(df, table)
    for bound in (start, end):
        if getattr(bound, "tzinfo", None) is None:
            raise ValueError("replace_rows_in_window: start/end must be tz-aware")
    if not key:
        raise ValueError("replace_rows_in_window: key must not be empty")
    if (clear_tables or clear_span_tables) and not set(clear_key) <= set(key):
        raise ValueError("replace_rows_in_window: clear_key must be a subset of key")
    for dt in (*clear_tables, *clear_span_tables):   # interpolated into SQL below
        if not _IDENT.match(dt):
            raise ValueError(f"replace_rows_in_window: bad derived table name {dt!r}")
    if not df.empty:
        ts = pd.DatetimeIndex(df[ts_col])
        outside = int(((ts < pd.Timestamp(start)) | (ts >= pd.Timestamp(end))).sum())
        if outside:
            raise ValueError(
                f"replace_rows_in_window({table}): {outside} row(s) fall outside "
                f"[{start}, {end}); refusing to insert beyond the deleted window")
        for k, v in key.items():
            if k in df.columns and not (df[k] == v).all():
                raise ValueError(f"replace_rows_in_window({table}): rows with {k} != {v!r}")
    for k in advisory_locks:
        # bool is an int to Python and is not a key.
        if type(k) is not int or not -2**63 <= k < 2**63:
            raise ValueError(
                f"replace_rows_in_window: advisory_locks takes ints in the signed "
                f"64-bit range, not {k!r}")
    lock_keys = sorted(set(advisory_locks))
    spare = [pd.Timestamp(k) for k in spare_ts]
    if any(k.tzinfo is None for k in spare):
        raise ValueError("replace_rows_in_window: spare_ts must be tz-aware")
    stray = [k for k in spare if k < pd.Timestamp(start) or k >= pd.Timestamp(end)]
    if stray:
        raise ValueError(
            f"replace_rows_in_window({table}): {len(stray)} spared key(s) fall outside "
            f"[{start}, {end})")
    if spare and not df.empty:
        held_back = int(pd.DatetimeIndex(df[ts_col]).isin(pd.DatetimeIndex(spare)).sum())
        if held_back:
            raise ValueError(
                f"replace_rows_in_window({table}): {held_back} row(s) sit at spared keys; "
                "a spared row is never rewritten")

    engine = get_engine()
    tbl = _REFLECTED_TABLES.get(table)
    if tbl is None:
        tbl = _reflect_table(engine, table)
        _REFLECTED_TABLES[table] = tbl

    # Identifiers are interpolated, so they must be real columns of the table.
    table_cols = {c.name for c in tbl.columns}
    bad = [c for c in [*key, ts_col] if c not in table_cols]
    if bad:
        raise ValueError(f"replace_rows_in_window({table}): not columns of the table: {bad}")
    where = " AND ".join(f"{k} = :k_{k}" for k in key)
    params = {f"k_{k}": v for k, v in key.items()}
    params.update({"w_start": start, "w_end": end})
    # Spared keys are excluded from the lock and the DELETE only; the derived
    # clears below keep ``params`` and so the whole window.
    own = f"{where} AND {ts_col} >= :w_start AND {ts_col} < :w_end"
    own_params = dict(params)
    if spare:
        own += f" AND {ts_col} NOT IN :w_spare"
        own_params["w_spare"] = [k.to_pydatetime() for k in spare]
    delete_sql = sqlalchemy.text(f"DELETE FROM {tbl.fullname} WHERE {own}")
    lock_sql = sqlalchemy.text(
        f"SELECT count(*) FROM (SELECT 1 FROM {tbl.fullname} WHERE {own} FOR UPDATE) locked")
    if spare:
        expanding = sqlalchemy.bindparam("w_spare", expanding=True)
        delete_sql = delete_sql.bindparams(expanding)
        lock_sql = lock_sql.bindparams(expanding)

    dropped = [c for c in df.columns if c not in table_cols]
    if dropped:
        logger.warning("replace_rows_in_window(%s): dropping column(s) not in the "
                       "table schema: %s", table, dropped)
    out = df[[c for c in df.columns if c in table_cols]]
    out = _coerce_int_columns(out, tbl)
    records = out.to_dict(orient="records")
    size = _max_safe_chunksize(len(out.columns), chunksize)

    with engine.begin() as conn:
        locked = None
        if verify is not None or lock_keys:
            conn.execute(sqlalchemy.text("SET LOCAL lock_timeout = '30s'"))
        if lock_keys:
            # Before any row lock: a holder of one of these keys is then never
            # waited on while this transaction holds a row it needs.
            taken = conn.execute(sqlalchemy.text(
                "SELECT current_setting('transaction_isolation'), " + ", ".join(
                    f"pg_advisory_xact_lock(:k{i})" for i in range(len(lock_keys)))),
                {f"k{i}": k for i, k in enumerate(lock_keys)}).one()
            if taken[0] != "read committed":
                raise RuntimeError(
                    f"replace_rows_in_window({table} {key}): the transaction isolation is "
                    f"{taken[0]!r}, not 'read committed'; nothing was locked or changed")
        if verify is not None:
            locked = int(conn.execute(lock_sql, own_params).scalar_one())
            verify(conn)
        deleted = conn.execute(delete_sql, own_params).rowcount
        if locked is not None and deleted != locked:
            raise WindowChanged(
                f"replace_rows_in_window({table} {key}): DELETE removed {deleted} rows, "
                f"{locked} were locked and verified; a writer added rows; rolled back")
        if max_delete_ratio is not None and deleted > max_delete_ratio * max(len(records), 1):
            raise ValueError(
                f"replace_rows_in_window({table} {key}): DELETE removed {deleted} rows "
                f"for {len(records)} re-inserted (> {max_delete_ratio}x); rolled back")
        for i in range(0, len(records), size):
            conn.execute(pg_insert(tbl).values(_na_to_none_records(records[i:i + size])))
        for dt in clear_tables:
            exists = conn.execute(sqlalchemy.text("SELECT to_regclass(:t)"), {"t": dt}).scalar()
            if exists is None:
                continue
            d_where = " AND ".join(f"{k} = :k_{k}" for k in clear_key)
            n = conn.execute(sqlalchemy.text(
                f"DELETE FROM {dt} WHERE {d_where} "
                f"AND {ts_col} >= :w_start AND {ts_col} < :w_end"), params).rowcount
            if cleared is not None:
                cleared[dt] = int(n)
        for dt in clear_span_tables:
            exists = conn.execute(sqlalchemy.text("SELECT to_regclass(:t)"), {"t": dt}).scalar()
            if exists is None:
                continue
            d_where = " AND ".join(f"{k} = :k_{k}" for k in clear_key)
            # Every row whose read span overlaps the swapped window, wherever
            # its own key lies.
            n = conn.execute(sqlalchemy.text(
                f"DELETE FROM {dt} WHERE {d_where} "
                "AND read_start < :w_end AND read_end > :w_start"), params).rowcount
            if cleared is not None:
                cleared[dt] = int(n)
    logger.info("replace_rows_in_window(%s %s [%s, %s)): deleted %d, inserted %d%s",
                table, key, start, end, deleted, len(records),
                f", cleared {cleared}" if cleared else "")
    return int(deleted), len(records)


def bulk_copy_upsert(
    df: pd.DataFrame,
    table: str,
    conflict_cols: List[str],
    update_cols: Optional[List[str]] = None,
) -> int:
    """Fast bulk upsert via pg8000 COPY FROM STDIN → temp table → INSERT ... ON CONFLICT.

    10-30× faster than `upsert_dataframe()` (which uses pg8000 per-row binds)
    for large DataFrames. Same Cloud SQL Connector engine; COPY runs on the
    raw pg8000 connection (`cur.execute("COPY ...", stream=...)`). Falls back
    to `upsert_dataframe()` only if the COPY path itself errors — the fallback
    is NaN-safe too (`_na_to_none_records`), so either path binds SQL NULL,
    never float8 'NaN' (§3.7).

    2026-08-25: removed a vestigial `import psycopg2` gate that forced the
    slow fallback whenever psycopg2 was missing, even though this function
    never uses psycopg2 — the COPY has always run through pg8000
    (GAMMA_BALANCE_AUDIT_2026-08-25 collateral). The docstring's old
    "psycopg2 COPY" framing dated from a prior implementation.

    Implementation:
      1. Raw pg8000 connection from the shared engine
      2. CREATE TEMPORARY TABLE matching target schema
      3. COPY FROM STDIN (CSV, NULL '\\N') into temp — single stream, no
         per-row binds, no parameter-count limit
      4. INSERT INTO target SELECT * FROM temp ON CONFLICT DO UPDATE
      5. Drop temp (implicit on connection close)

    Why this matters: pg8000's bind-param limit caps row throughput at
    ~890 rows per round-trip. With a ~1M row 1-min bar table that's
    1,124 round-trips × 1-2s each = 20-40 min per upsert. COPY does the
    same volume in ~30s.

    Under a replay run (FEAT-REPLAY-001) a ReplayWriteRefused is raised, never
    answered by the fallback.
    """
    check_table('bulk_copy_upsert', table)
    _require_utc_ts(df, table)
    if df.empty:
        return 0

    # Reflect target columns first so we drop extra DataFrame cols (same
    # safety check as upsert_dataframe) before COPY.
    engine = get_engine()
    tbl = _reflect_table(engine, table)
    table_col_names = {col.name for col in tbl.columns}
    dropped = [c for c in df.columns if c not in table_col_names]
    if dropped:
        logger.warning("bulk_copy_upsert(%s): dropping %d cols not in schema: %s",
                        table, len(dropped), dropped[:5])
    df = df[[c for c in df.columns if c in table_col_names]].copy()

    cols = list(df.columns)
    if update_cols is None:
        update_cols = [c for c in cols if c not in conflict_cols]

    # Use pg8000's native COPY support via the existing Cloud SQL engine.
    # google-cloud-sql-python-connector only supports pg8000/asyncpg drivers
    # (not psycopg2), so we route COPY through pg8000.copy_from on the raw
    # connection. Much simpler than swapping drivers.
    try:
        engine = get_engine()
        raw_conn = engine.raw_connection()
    except (ReplayWriteRefused, ReplayConfigError):
        raise
    except Exception as e:
        logger.warning("bulk_copy_upsert(%s): raw_connection failed (%s); fallback", table, e)
        return upsert_dataframe(df, table, conflict_cols, update_cols)

    try:
        import uuid, io
        temp_name = f"tmp_upsert_{_split_table(table)[1]}_{uuid.uuid4().hex[:8]}"

        # pg8000 has NO psycopg2-style cur.copy_from(); its native COPY is
        # cur.execute("COPY ... FROM STDIN WITH (FORMAT CSV ...)", stream=sio).
        # Use real CSV (quoted) so embedded commas/newlines are safe; NULLs as
        # an explicit sentinel via the CSV NULL option.
        sio = io.StringIO()
        df.to_csv(sio, index=False, header=False, na_rep='\\N')
        sio.seek(0)

        # pg8000's cursor does NOT have copy_from (that is psycopg2's API — the
        # prior code silently failed every call and fell back to the slow
        # upsert_dataframe, defeating this fast path and reintroducing the
        # float8-NaN write bug). pg8000 does COPY via execute(..., stream=...).
        cur = raw_conn.cursor()
        try:
            cur.execute(
                f"CREATE TEMPORARY TABLE {temp_name} (LIKE {table} INCLUDING DEFAULTS) "
                f"ON COMMIT DROP"
            )

            col_list_copy = ", ".join(f'"{c}"' for c in cols)
            cur.execute(
                f"COPY {temp_name} ({col_list_copy}) FROM STDIN "
                f"WITH (FORMAT CSV, NULL '\\N')",
                stream=sio,
            )
            copied = cur.rowcount if cur.rowcount and cur.rowcount > 0 else len(df)
            col_list = ", ".join(f'"{c}"' for c in cols)

            conflict_clause = ", ".join(f'"{c}"' for c in conflict_cols)
            update_clause = ", ".join(f'"{c}" = EXCLUDED."{c}"' for c in update_cols)
            cur.execute(
                f"INSERT INTO {table} ({col_list}) "
                f"SELECT {col_list} FROM {temp_name} "
                f"ON CONFLICT ({conflict_clause}) DO UPDATE SET {update_clause}"
            )
            upserted = cur.rowcount if cur.rowcount and cur.rowcount > 0 else copied
        finally:
            try: cur.close()
            except Exception: pass

        raw_conn.commit()
        logger.info("bulk_copy_upsert(%s): COPY'd %d rows, upserted %d",
                     table, copied, upserted)
        return upserted
    except (ReplayWriteRefused, ReplayConfigError):
        try: raw_conn.rollback()
        except Exception: pass  # cleanup: the original error already propagated
        raise
    except Exception as e:
        try: raw_conn.rollback()
        except Exception: pass
        logger.warning("bulk_copy_upsert(%s) COPY path failed (%s); fallback to upsert_dataframe",
                        table, e)
        return upsert_dataframe(df, table, conflict_cols, update_cols)
    finally:
        try: raw_conn.close()
        except Exception: pass


def bulk_copy_update(
    df: pd.DataFrame,
    table: str,
    key_cols: List[str],
    update_cols: List[str],
) -> int:
    """Bulk UPDATE-only of `update_cols` on existing rows, keyed by `key_cols`.

    Unlike bulk_copy_upsert this NEVER inserts: it COPYs (keys + update_cols)
    into a temp table, then `UPDATE target SET col=t.col FROM temp WHERE keys
    match`. Use when you are backfilling a column SUBSET on rows that already
    exist and the target has NOT-NULL columns you are deliberately not touching
    (an INSERT...ON CONFLICT would still validate NOT-NULL on the insert attempt
    and fail). Rows present in `df` but absent in `target` are silently ignored
    (no insert). Idempotent. A failure of the COPY path rolls back and raises;
    there is no fallback.
    """
    check_table('bulk_copy_update', table)
    df = df[[c for c in df.columns if c in (set(key_cols) | set(update_cols))]].copy()
    cols = list(df.columns)
    try:
        engine = get_engine()
        raw_conn = engine.raw_connection()
    except (ReplayWriteRefused, ReplayConfigError):
        raise
    except Exception as e:
        logger.warning("bulk_copy_update(%s): raw_connection failed (%s)", table, e)
        raise

    try:
        import uuid, io
        temp_name = f"tmp_update_{_split_table(table)[1]}_{uuid.uuid4().hex[:8]}"
        sio = io.StringIO()
        df.to_csv(sio, index=False, header=False, na_rep='\\N')
        sio.seek(0)
        col_defs = ", ".join(f'"{c}" DOUBLE PRECISION' if c not in key_cols
                             else (f'"{c}" TIMESTAMPTZ' if 'ts' in c else f'"{c}" TEXT')
                             for c in cols)
        cur = raw_conn.cursor()
        try:
            cur.execute(f"CREATE TEMPORARY TABLE {temp_name} ({col_defs}) ON COMMIT DROP")
            col_list = ", ".join(f'"{c}"' for c in cols)
            cur.execute(
                f"COPY {temp_name} ({col_list}) FROM STDIN WITH (FORMAT CSV, NULL '\\N')",
                stream=sio,
            )
            set_clause = ", ".join(f'"{c}" = t."{c}"' for c in update_cols)
            where = " AND ".join(f'{table}."{k}" = t."{k}"' for k in key_cols)
            cur.execute(
                f"UPDATE {table} SET {set_clause} FROM {temp_name} t WHERE {where}"
            )
            updated = cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
        finally:
            try: cur.close()
            except Exception: pass
        raw_conn.commit()
        logger.info("bulk_copy_update(%s): updated %d rows (%d cols)",
                     table, updated, len(update_cols))
        return updated
    except (ReplayWriteRefused, ReplayConfigError):
        try: raw_conn.rollback()
        except Exception: pass  # cleanup: the original error already propagated
        raise
    except Exception as e:
        try: raw_conn.rollback()
        except Exception: pass
        logger.warning("bulk_copy_update(%s) COPY path failed (%s)", table, e)
        raise
    finally:
        try: raw_conn.close()
        except Exception: pass


def bulk_insert_dataframe(
    df: pd.DataFrame,
    table: str,
    chunksize: int = 2000,
) -> int:
    """Bulk insert a DataFrame using SQLAlchemy Core (no conflict handling).

    Uses SQLAlchemy Table.insert() rather than pandas to_sql() to avoid two
    known failure modes with the pg8000 driver:

    1. pg8000 parameter count limit (65535 max, 2-byte unsigned short).
       pandas 'multi' method sends all columns × chunksize params in one call.
       At 9 columns × 10 000 rows = 90 000 params → struct.pack('H', ...) crash.
       We cap each batch at chunksize rows (default 2 000 → 18 000 params, safe
       for tables with up to 32 columns).

    2. Partitioned tables (LIST / RANGE).
       pandas inspect().has_table() may return False for partitioned tables,
       causing to_sql(if_exists='append') to attempt CREATE TABLE and fail with
       'relation already exists'.  SQLAlchemy MetaData.reflect() handles this
       correctly.

    Use for initial data loads where duplicates won't exist.
    """
    check_table('bulk_insert_dataframe', table)
    _require_utc_ts(df, table)
    if df.empty:
        return 0

    engine = get_engine()
    tbl = _reflect_table(engine, table)

    # Only keep DataFrame columns that exist in the table schema.
    table_col_names = {col.name for col in tbl.columns}
    df = df[[c for c in df.columns if c in table_col_names]]

    # Coerce INTEGER-family columns back to int — see _coerce_int_columns.
    df = _coerce_int_columns(df, tbl)

    records = df.to_dict(orient='records')
    total = 0
    effective_chunksize = _max_safe_chunksize(len(df.columns), chunksize)
    if effective_chunksize < chunksize:
        logger.info(
            "bulk_insert_dataframe(%s): table has %d columns; capping "
            "chunksize from %d to %d to stay under pg8000's 65535 bind-param "
            "limit.",
            table, len(df.columns), chunksize, effective_chunksize,
        )

    # Commit after every batch rather than wrapping all rows in one giant
    # transaction. A single transaction for millions of rows creates
    # excessive WAL pressure on Cloud SQL and may never commit within
    # query-timeout limits.
    #
    # Re-checkout the connection per chunk so pool_pre_ping fires each
    # time. Pre-fix this function held one `engine.connect()` checkout
    # across every chunk, which meant the TLS session that died mid-job
    # was never re-validated — the next `conn.execute()` hit the dead
    # pg8000 socket and surfaced SSL BAD_LENGTH (Codex P1 on PR #483).
    # `engine.begin()` checkouts + auto-commits per chunk.
    for i in range(0, len(records), effective_chunksize):
        batch = records[i: i + effective_chunksize]
        # Use .values(batch) to emit ONE multi-row INSERT per chunk, not
        # executemany (conn.execute(stmt, list)) which sends one INSERT
        # per row and is extremely slow for millions of rows.
        with engine.begin() as conn:
            conn.execute(tbl.insert().values(batch))
        total += len(batch)

    logger.info("Bulk-inserted %d rows into %s", total, table)
    return total


def table_exists(table: str) -> bool:
    """Return True if the table exists in the connected database.

    Raises on a database failure: returning False on any error read an
    unreachable database as "the table is missing" (audit P2-#6,
    CLAUDE.md 3.7).
    """
    import sqlalchemy
    return sqlalchemy.inspect(get_engine()).has_table(table)


def row_exists(table: str, where: dict) -> bool:
    """Return True if at least one row matches the where-dict.

    Used by the brief/pipeline jobs to decide whether to UPSERT or
    skip a current-table write when the canonical morning row is
    being protected (Phase 2 of MORNING_RUN_PROTECTION_PLAN).

    Returns False on Cloud SQL unreachable (callers fall back to
    INSERT, which will then raise on unique-constraint violation —
    surfacing the connection issue instead of silently skipping).
    """
    if not where:
        raise ValueError("row_exists requires a non-empty where-dict")
    if not is_cloud_sql_configured():
        return False
    where_clause = ' AND '.join(f"{k} = :{k}" for k in where)
    sql = f"SELECT 1 FROM {table} WHERE {where_clause} LIMIT 1"
    try:
        df = query_to_dataframe(sql, where)
        return not df.empty
    except Exception as e:
        logger.warning("row_exists(%s, %s) failed: %s", table, where, e)
        return False


def execute_sql(sql: str, params: Optional[dict] = None) -> int:
    """Execute a non-SELECT statement (INSERT, UPDATE, DELETE, DDL).

    Returns the driver-reported ``rowcount`` for the statement (e.g. how
    many rows an UPDATE/DELETE actually matched), so callers that need to
    detect a zero-row race — a conditional UPDATE whose WHERE clause no
    longer matches because another writer got there first — can act on it
    instead of assuming success. DDL and some multi-statement forms report
    -1 (driver doesn't know); callers doing DDL should ignore the return
    value.

    Under a replay run (FEAT-REPLAY-001) a statement writing outside schema
    replay is refused here, naming this helper, before any connection.
    """
    if current_run() is not None:
        check_statement(sql, where='execute_sql')
    engine = get_engine()
    import sqlalchemy
    with engine.begin() as conn:
        result = conn.execute(sqlalchemy.text(sql), params or {})
        return result.rowcount


def execute_returning_scalar(sql: str, params: Optional[dict] = None,
                             allow_no_row: bool = False):
    """Execute a statement with a RETURNING clause and give back one value.

    The reason this exists: an INSERT followed by a separate
    ``SELECT ... ORDER BY created_at DESC LIMIT 1`` to learn the new row's id
    is not atomic. Another writer can insert between the two statements and
    the SELECT then returns THAT row's id, so the caller hands its user an
    identifier belonging to someone else's record — and a later close or
    delete acts on the wrong row. `RETURNING` closes the window by making the
    insert and the read one statement.

    RAISES on any failure, and raises if the statement returns no row: a
    RETURNING clause that yields nothing means the write did not happen, and
    fabricating an id for it (Rule 3.7) is how the bug this replaces was
    introduced.

    ``allow_no_row=True`` returns ``None`` instead of raising, for the one
    legitimate case: an ``ON CONFLICT DO NOTHING`` whose conflict is an
    expected outcome rather than a failure. It is opt-in so the default
    stays loud.

    Returns the first column of the first returned row.
    """
    if current_run() is not None:
        check_statement(sql, where='execute_returning_scalar')
    engine = get_engine()
    import sqlalchemy
    with engine.begin() as conn:
        result = conn.execute(sqlalchemy.text(sql), params or {})
        row = result.first()
        if row is None:
            if allow_no_row:
                return None
            raise RuntimeError(
                "statement returned no row from its RETURNING clause; the "
                "write did not take effect")
        return row[0]


# Single source of truth for `lib.indicators.add_all_indicators()` output
# column names → `market_data_daily` SQL column names. Imported by both
# `gcp/fetchers/fetch_market_data.py` (live writer) and `gcp/migrate_to_gcp.py`
# (one-shot migrator) so the two paths can't drift on rename.
DAILY_INDICATOR_TO_SQL_COLUMN: dict[str, str] = {
    'RSI14':          'rsi_14',
    'RSI9':           'rsi_9',
    'RSI30':          'rsi_30',
    'ATR14':          'atr_14',
    'ATR5':           'atr_5',
    'ATR20':          'atr_20',
    'EMA9':           'ema_9',
    'EMA20':          'ema_20',
    'EMA50':          'ema_50',
    'SMA5':           'ma_5',
    'SMA10':          'ma_10',
    'SMA20':          'ma_20',
    'SMA50':          'ma_50',
    'SMA200':         'sma_200',
    'MACD':           'macd',
    'MACD_Signal':    'macd_signal',
    'MACD_Histogram': 'macd_histogram',
    'BB_Upper':       'bb_upper',
    'BB_Lower':       'bb_lower',
    'BB_Width':       'bb_width',
    'BB_Pct':         'bb_pct',
    'StochRSI_K':     'stoch_rsi_k',
    'StochRSI_D':     'stoch_rsi_d',
    'OBV':            'obv',
    'RVOL':           'rvol',
    'Consecutive_Up':   'consecutive_up',
    'Consecutive_Down': 'consecutive_down',
    'Price_vs_EMA9':    'price_vs_ema9',
    'Price_vs_EMA20':   'price_vs_ema20',
    # Sourced from `add_all_indicators` (snake_case keys match SQL cols).
    'volatility_20d':   'volatility_20d',
    'volatility_5d':    'volatility_5d',
    'high_low_spread':     'high_low_spread',
    'high_low_spread_pct': 'high_low_spread_pct',
    # Promoted 2026-05-31 (daily-meaningful subset; Mins_Since_Open and
    # Price_vs_VWAP_ATR omitted — no intraday clock / degenerate daily VWAP).
    'Realized_Vol_Short': 'realized_vol_short',
    'Price_vs_EMA9_ATR':  'price_vs_ema9_atr',
    'Price_vs_EMA20_ATR': 'price_vs_ema20_atr',
    'EMA_Spread_ATR':     'ema_spread_atr',
    'EMA9_Slope':         'ema9_slope',
    'BB_Squeeze':         'bb_squeeze',
    'RSI_Divergence':     'rsi_divergence',
}


def record_job_run(
    job_name: str,
    started_at,
    status: str,
    *,
    variant: Optional[str] = None,
    items_total: Optional[int] = None,
    items_processed: Optional[int] = None,
    items_failed: Optional[int] = None,
    rows_written: Optional[int] = None,
    note: Optional[str] = None,
) -> bool:
    """Record one job execution into job_runs (see gcp/schema.sql).

    Call at the very end of a Cloud Run Job's main() — after the job's
    real outcome is already determined — so the freshness-watchdog's
    duration-regression check can warn on capacity drift BEFORE a
    timeout cliff (the #751 failure mode: 19 silent near-misses).

    Returns True when the row landed. Failures are logged at WARNING
    and swallowed — permitted under CLAUDE.md Rule 3.7's cleanup-path
    exception: this is post-outcome telemetry, the job's own exit code
    has already been decided, and failing a healthy 2-hour run because
    the telemetry INSERT hit a blip would invert the priority. The
    warning line keeps the failure observable in Cloud Logging.
    """
    import datetime as _dt

    finished_at = _dt.datetime.now(_dt.timezone.utc)
    if started_at.tzinfo is None:
        started_at = started_at.replace(tzinfo=_dt.timezone.utc)
    try:
        execute_sql(
            """
            INSERT INTO job_runs
                (job_name, variant, execution_name, started_at, finished_at,
                 duration_s, status, items_total, items_processed,
                 items_failed, rows_written, note)
            VALUES
                (:job_name, :variant, :execution_name, :started_at, :finished_at,
                 :duration_s, :status, :items_total, :items_processed,
                 :items_failed, :rows_written, :note)
            """,
            {
                'job_name': job_name,
                'variant': variant,
                'execution_name': os.environ.get('CLOUD_RUN_EXECUTION'),
                'started_at': started_at,
                'finished_at': finished_at,
                'duration_s': (finished_at - started_at).total_seconds(),
                'status': status,
                'items_total': items_total,
                'items_processed': items_processed,
                'items_failed': items_failed,
                'rows_written': rows_written,
                'note': note,
            },
        )
        return True
    except Exception as e:  # cleanup/telemetry — job outcome already decided
        logger.warning("record_job_run(%s) failed (job outcome unaffected): %s",
                       job_name, e)
        return False
