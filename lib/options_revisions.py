"""Canonical JSON, hashes, run identity and visibility of the options revision ledger.

The canonical form is RFC 8785 style: UTF-8, keys sorted bytewise, no
insignificant whitespace, NULL and NaN as ``null``, floats as their shortest
round-trip ``repr``, a time as RFC 3339 UTC with microseconds (a naive one is
UTC), a date as ``YYYY-MM-DD`` and bytes as lowercase hex. A value with no such
form raises rather than being coerced.

``revision_visible`` tells an as-of reader whether a partition's stored rows
were published by its clock. ``read_partition_as_of`` also checks, in the one
snapshot it reads the data from, that they are still the recorded ones. Current
reads consult no ledger.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Iterable, Mapping, Sequence

import numpy as np
import pandas as pd
import sqlalchemy

from lib.eastern_time import as_utc_instant, localize_assuming_utc

log = logging.getLogger(__name__)

#: What ``run_id`` leaves out of the run header: the run's own outputs, so that
#: a retry with the same inputs is the same run.
RUN_HEADER_EXCLUDED = frozenset({
    "computed_at", "published_at", "manifest", "manifest_sha256",
    "partition_content_sha256", "run_id", "row_hashes",
})

#: What a content hash leaves out besides the key: the surrogate key and the
#: write clocks, which change when a row is rewritten with the same content.
HASH_EXCLUDED_COLUMNS = frozenset({
    "id", "inserted_at", "computed_at", "updated_at",
})

_NUMPY_SCALARS = (np.bool_, np.integer, np.floating, np.str_, np.bytes_)


def _canonical(value: Any) -> Any:
    """*value* as the plain types ``json.dumps`` writes canonically."""
    if value is None or value is pd.NaT or value is pd.NA:
        return None
    if isinstance(value, np.datetime64):
        if np.isnat(value):
            return None
        value = pd.Timestamp(value)
    elif (isinstance(value, _NUMPY_SCALARS)
          and not isinstance(value, np.timedelta64)):  # numpy calls it an integer
        value = value.item()
    if isinstance(value, float):
        return None if value != value else float(value)
    if isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, datetime):  # before date: a datetime is one
        if value.tzinfo is None:
            value = localize_assuming_utc(value)
        utc = as_utc_instant(value)
        return utc.isoformat(timespec="microseconds").removesuffix("+00:00") + "Z"
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, bytes):
        return value.hex()
    if isinstance(value, Decimal):
        if value.is_nan():
            return None
        number = float(value)
        if Decimal(repr(number)) != value:
            raise ValueError(f"{value!r} has no exact JSON number form")
        return number
    if isinstance(value, dict):
        for key in value:
            if not isinstance(key, str):
                raise TypeError(f"a JSON key must be a str, not {key!r}")
        return {key: _canonical(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_canonical(item) for item in value]
    raise TypeError(f"no canonical form for {type(value).__name__}: {value!r}")


def canonical_json(value: Any) -> bytes:
    """The canonical bytes of *value*. An infinite number raises ValueError."""
    # Sorting by code point, as json does, is bytewise order in UTF-8.
    return json.dumps(
        _canonical(value), sort_keys=True, ensure_ascii=False,
        separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def row_content_sha256(row: Mapping[str, Any], key_cols: Sequence[str]) -> str:
    """The hash of a row's non-key columns, in sorted column order."""
    missing = [col for col in key_cols if col not in row]
    if missing:
        raise KeyError(f"row has no key column {missing}")
    content = {col: value for col, value in row.items() if col not in key_cols}
    return sha256_hex(canonical_json(content))


def partition_content_sha256(row_hashes: Iterable[str]) -> str:
    return sha256_hex("\n".join(sorted(row_hashes)).encode("utf-8"))


def manifest_sha256(entries: Sequence[Mapping[str, Any]]) -> str:
    ordered = sorted(entries, key=lambda e: (e["table_name"], e["pk_json"]))
    return sha256_hex(canonical_json([dict(entry) for entry in ordered]))


def run_id_for(header: Mapping[str, Any]) -> str:
    """The identity of a run: the hash of its inputs, never of its outputs."""
    excluded = sorted(RUN_HEADER_EXCLUDED.intersection(header))
    if excluded:
        raise ValueError(f"the run header must not carry {', '.join(excluded)}")
    return sha256_hex(canonical_json(dict(header)))


def pk_json(row: Mapping[str, Any], pk_cols: Sequence[str]) -> str:
    """The key of a row as ``[name, value]`` pairs, in the order given."""
    return canonical_json([[col, row[col]] for col in pk_cols]).decode("utf-8")


_FLOAT_TYPES = frozenset({"DOUBLE PRECISION", "NUMERIC", "REAL", "FLOAT"})
_INTEGER_TYPES = frozenset({"INTEGER", "BIGINT", "SMALLINT"})


def _typed(value: Any, sqltype: str) -> Any:
    if value is None or (pd.api.types.is_scalar(value) and pd.isna(value)):
        return None
    base = sqltype.split("(")[0].strip()
    if base in _FLOAT_TYPES:
        return float(value)
    if base in _INTEGER_TYPES:
        if int(value) != value:
            raise ValueError(f"not a whole number for {sqltype}")
        return int(value)
    if base == "BOOLEAN":
        if value not in (True, False):
            raise ValueError(f"not a truth value for {sqltype}")
        return bool(value)
    if base.startswith("TIMESTAMP"):
        instant = pd.Timestamp(value).to_pydatetime()
        return (localize_assuming_utc(instant) if instant.tzinfo is None
                else as_utc_instant(instant))
    if base == "DATE":
        day = pd.Timestamp(value)
        if day.tzinfo is not None or day != day.normalize():
            raise ValueError(f"not a calendar date for {sqltype}")
        return day.date()
    return str(value)


def typed_row(row: Mapping[str, Any], sqltypes: Mapping[str, str]) -> dict:
    """*row* with each value as the one Python type its SQL column stands for.

    *sqltypes* maps each column to its type's upper-case SQL name. Every row
    that is hashed goes through here first: the same value arrives as an int, a
    float, a Decimal or a string depending on who read it, and those hash apart.
    A missing value is None, and a naive timestamp is UTC.
    """
    return {col: _typed(value, sqltypes[col]) for col, value in row.items()}


def content_hash_for_row(row: Mapping[str, Any], pk_cols: Sequence[str],
                         sqltypes: Mapping[str, str]) -> str:
    """The content hash of a database row: typed, bookkeeping columns left out."""
    content = {col: value for col, value in typed_row(row, sqltypes).items()
               if col not in HASH_EXCLUDED_COLUMNS}
    return row_content_sha256(content, pk_cols)


# ── as-of visibility ──────────────────────────────────────────────────


@dataclass(frozen=True)
class Visibility:
    """Whether an as-of reader may use a partition, and why not when it may not.

    Read ``visible``: the object itself is always truthy.
    """

    visible: bool
    reason: str | None

    @classmethod
    def ok(cls) -> Visibility:
        return cls(True, None)

    @classmethod
    def unavailable(cls, reason: str) -> Visibility:
        return cls(False, reason)


def revision_visible(conn, ticker: str, snapshot_date: date,
                     as_of: datetime) -> Visibility:
    """Whether the partition's stored rows were published at *as_of*.

    The ledger records repairs only, so a partition without a row is visible.
    A repaired one is visible from its ``published_at`` on. A ledger that
    cannot be read makes the partition unavailable; on a real connection the
    failed statement has then also aborted the caller's transaction. A naive
    *as_of* raises ValueError.
    """
    as_of = as_utc_instant(as_of)
    try:
        rows = conn.execute(
            sqlalchemy.text(
                "SELECT run_id, published_at FROM options_partition_revisions "
                "WHERE ticker = :t AND snapshot_date = :d"),
            {"t": ticker, "d": snapshot_date}).all()
    except Exception:  # any failure to read hides the partition, never shows it
        log.error("options_revisions: ledger unreadable for %s %s",
                  ticker, snapshot_date)
        return Visibility.unavailable("ledger_unreadable")
    if not rows:
        return Visibility.ok()
    published = [published_at for _, published_at in rows]
    if None in published:
        return Visibility.unavailable("unpublished")
    if len(published) > 1:
        return Visibility.unavailable("conflicting_ledger")
    if as_of < as_utc_instant(published[0]):
        return Visibility.unavailable("before_publication")
    return Visibility.ok()


# ── as-of reads ───────────────────────────────────────────────────────

_TICKER = re.compile(r"[A-Z0-9.^-]{1,10}")

_BY_SOURCE_DATE = "ticker = :t AND snapshot_date = :d"

#: The rows of one repaired partition in each table a recovery writes, as
#: ``gcp.options_chain_recovery`` scopes them. The features are those of the
#: session that follows the source date.
_PARTITION_CONDITIONS = {
    "etf_options_snapshots": (
        f"{_BY_SOURCE_DATE} AND data_source = 'alphavantage' "
        "AND market_session = 'EOD'"),
    **dict.fromkeys(("gamma_levels_eod", "daily_vex", "options_daily_features",
                     "etf_options_daily_greeks"), _BY_SOURCE_DATE),
    **{f"strat_features_{label}": "ticker = :t AND bar_date = :dependent"
       for label in ("1m", "5m", "15m", "30m", "60m", "4h")},
}


def _partition_condition(table: str) -> str:
    if table not in _PARTITION_CONDITIONS:
        raise ValueError(f"{table!r} holds no recovered partition")
    return _PARTITION_CONDITIONS[table]


@dataclass(frozen=True)
class PartitionRead:
    """The answer of an as-of read.

    ``frame`` is None unless the partition is visible. ``run_id`` names the
    published revision the rows were validated against, None without one.
    """

    visibility: Visibility
    frame: pd.DataFrame | None
    run_id: str | None


def require_ticker(ticker: str) -> str:
    """*ticker*, or ValueError when it does not have the form of one."""
    if not _TICKER.fullmatch(ticker):
        raise ValueError("not a ticker")
    return ticker


def hold_one_snapshot(conn) -> bool:
    """Make the connection's next transaction read one snapshot throughout;
    False when its database cannot."""
    try:
        conn.execution_options(isolation_level="REPEATABLE READ")
    except (sqlalchemy.exc.ArgumentError, NotImplementedError):
        return False
    return True


def validate_partition(conn, run_id: str, table: str, pk_cols: Sequence[str],
                       live_rows: Iterable[Mapping[str, Any]], *,
                       ticker: str) -> bool:
    """Whether *live_rows* are exactly the ticker's rows the run recorded.

    They are the partition's complete rows of the table. A changed, new,
    missing or resurrected row is a difference, and so is a run without
    manifest entries for the ticker in this table.
    """
    # The manifest is the run's; each key starts with its ticker.
    own_keys = pk_json({"ticker": ticker}, ["ticker"]).removesuffix("]") + ","
    entries = conn.execute(
        sqlalchemy.text(
            "SELECT pk_json, disposition, content_sha256_after "
            "FROM options_recovery_manifest WHERE run_id = :r "
            "AND table_name = :table AND starts_with(pk_json, :own_keys)"),
        {"r": run_id, "table": table, "own_keys": own_keys}).all()
    if not entries:
        return False
    recorded = {key: content for key, disposition, content in entries
                if disposition != "deleted"}
    sqltypes = {column["name"]: str(column["type"]).upper()
                for column in sqlalchemy.inspect(conn).get_columns(table)}
    live = {pk_json(typed_row({col: row[col] for col in pk_cols}, sqltypes), pk_cols):
            content_hash_for_row(row, pk_cols, sqltypes) for row in live_rows}
    return live == recorded


def partition_visibility(conn, *, ticker: str, snapshot_date: date,
                         as_of: datetime, table: str, pk_cols: Sequence[str]
                         ) -> tuple[Visibility, str | None]:
    """Whether an as-of reader may use the table's rows of the partition, and
    the run they were validated against.

    Call it, and select the data, in one transaction of a connection that
    ``hold_one_snapshot`` accepted. After ``ledger_unreadable`` that
    transaction is aborted: issue nothing more in it.
    """
    condition = _partition_condition(table)
    visibility = revision_visible(conn, ticker, snapshot_date, as_of)
    if not visibility.visible:
        return visibility, None
    revision = conn.execute(
        sqlalchemy.text(
            "SELECT run_id, CAST(run_header -> 'scope' ->> 'dependent_date' "
            " AS date) AS dependent_date FROM options_partition_revisions "
            "WHERE ticker = :t AND snapshot_date = :d"),
        {"t": ticker, "d": snapshot_date}).one_or_none()
    if revision is None:  # never repaired
        return visibility, None
    scope = {"t": ticker, "d": snapshot_date, "dependent": revision.dependent_date}
    statement = sqlalchemy.text(f"SELECT * FROM {table} WHERE {condition}")
    live_rows = conn.execute(
        statement, {name: scope[name] for name in statement.compile().params}
    ).mappings()
    if not validate_partition(conn, revision.run_id, table, pk_cols, live_rows,
                              ticker=ticker):
        log.warning("options_revisions: %s of %s %s is not as run %s recorded it",
                    table, ticker, snapshot_date, revision.run_id)
        return Visibility.unavailable("unrecorded_mutation"), None
    return visibility, revision.run_id


def read_partition_as_of(engine, *, ticker: str, snapshot_date: date,
                         as_of: datetime, table: str, pk_cols: Sequence[str],
                         select_sql: str, params: Mapping[str, Any]
                         ) -> PartitionRead:
    """What *select_sql* returns, if the partition may be used at *as_of*.

    The visibility check, the validation and the select share one snapshot, so
    the data is what was validated only if *select_sql* selects within the
    partition, which is not checked. Its filter must imply, by table:

    - ``etf_options_snapshots``: ``ticker``, ``snapshot_date``,
      ``data_source = 'alphavantage'`` and ``market_session = 'EOD'``
    - ``strat_features_*``: ``ticker`` and ``bar_date`` = the dependent date
    - the other tables: ``ticker`` and ``snapshot_date``

    *snapshot_date* is the source date, for
    the feature tables too. *pk_cols* is the key the recovery records the table
    by, in its order. A malformed ticker, a naive *as_of* and a table no
    recovery writes raise ValueError before the database is reached.
    """
    require_ticker(ticker)
    as_of = as_utc_instant(as_of)
    _partition_condition(table)
    with engine.connect() as conn:
        if not hold_one_snapshot(conn):
            return PartitionRead(
                Visibility.unavailable("unrecorded_mutation"), None, None)
        visibility, run_id = partition_visibility(
            conn, ticker=ticker, snapshot_date=snapshot_date, as_of=as_of,
            table=table, pk_cols=pk_cols)
        if not visibility.visible:
            return PartitionRead(visibility, None, None)
        frame = pd.read_sql(sqlalchemy.text(select_sql), conn, params=dict(params))
    return PartitionRead(visibility, frame, run_id)
