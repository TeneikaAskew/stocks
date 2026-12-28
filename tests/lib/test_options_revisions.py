"""Canonical JSON, content hashes and run identity (FEAT-OPTION-001)."""
import hashlib
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import numpy as np
import pandas as pd
import pytest
import sqlalchemy

from lib.options_revisions import (
    HASH_EXCLUDED_COLUMNS,
    RUN_HEADER_EXCLUDED,
    Visibility,
    canonical_json,
    content_hash_for_row,
    manifest_sha256,
    partition_content_sha256,
    pk_json,
    read_partition_as_of,
    revision_visible,
    row_content_sha256,
    run_id_for,
    sha256_hex,
    typed_row,
)


def test_canonical_json_sorts_keys_bytewise():
    assert canonical_json({"b": 1, "a": 2, "Z": 3}) == b'{"Z":3,"a":2,"b":1}'


def test_canonical_json_is_utf8_without_whitespace():
    assert canonical_json({"é": ["ü", True, False]}) == '{"é":["ü",true,false]}'.encode("utf-8")


@pytest.mark.parametrize("value, expected", [
    (float("nan"), b"null"),
    (None, b"null"),
    (pd.NaT, b"null"),
    (pd.NA, b"null"),
    (np.float64("nan"), b"null"),
    (np.float32("nan"), b"null"),
    (np.datetime64("NaT"), b"null"),
    (Decimal("NaN"), b"null"),
    (0.1 + 0.2, b"0.30000000000000004"),
    (date(2026, 10, 8), b'"2026-10-08"'),
    (pd.Timestamp("2026-10-09T01:01:00Z"), b'"2026-10-09T01:01:00.000000Z"'),
    (datetime(2026, 10, 9, 1, 1), b'"2026-10-09T01:01:00.000000Z"'),
    (datetime(2026, 10, 8, 21, 1, tzinfo=timezone(timedelta(hours=-4))),
     b'"2026-10-09T01:01:00.000000Z"'),
    (np.datetime64("2026-10-09T01:01:00.000000123"), b'"2026-10-09T01:01:00.000000Z"'),
    (b"\x00\xff", b'"00ff"'),
    (Decimal("1.25"), b"1.25"),
    (np.int64(7), b"7"),
    (np.float64(0.5), b"0.5"),
    (np.float32(0.5), b"0.5"),
    (np.bool_(True), b"true"),
])
def test_canonical_json_scalars(value, expected):
    assert canonical_json(value) == expected


@pytest.mark.parametrize("value", [
    object(), (1, 2), {1, 2}, np.array([1]), np.timedelta64(1, "ns"), {1: "a"},
])
def test_canonical_json_rejects_unknown_type(value):
    with pytest.raises(TypeError):
        canonical_json(value)


@pytest.mark.parametrize("value", [
    float("inf"), Decimal("-Infinity"), Decimal("0.1000000000000000000001"),
])
def test_canonical_json_rejects_numbers_it_cannot_hold(value):
    with pytest.raises(ValueError):
        canonical_json(value)


def test_sha256_hex():
    assert sha256_hex(b"abc") == hashlib.sha256(b"abc").hexdigest()


def test_row_content_hash_ignores_key_columns_and_column_order():
    key_cols = ["ticker", "strike"]
    one = {"ticker": "SPY", "strike": 500.0, "iv": 0.2, "delta": None}
    two = {"delta": float("nan"), "iv": 0.2, "strike": 600.0, "ticker": "QQQ"}
    expected = sha256_hex(b'{"delta":null,"iv":0.2}')
    assert row_content_sha256(one, key_cols) == expected
    assert row_content_sha256(two, key_cols) == expected
    assert row_content_sha256({**one, "iv": 0.21}, key_cols) != expected


def test_row_content_hash_refuses_a_missing_key_column():
    with pytest.raises(KeyError, match="strkie"):
        row_content_sha256({"strike": 500.0, "iv": 0.2}, ["strkie"])


def test_partition_hash_is_order_independent():
    expected = sha256_hex(b"aa\nbb\ncc")
    assert partition_content_sha256(["cc", "aa", "bb"]) == expected
    assert partition_content_sha256(iter(["bb", "cc", "aa"])) == expected


def test_manifest_hash_sorts_by_table_then_pk():
    entries = [
        {"table_name": "b", "pk_json": "1", "h": "x"},
        {"table_name": "a", "pk_json": "2", "h": "y"},
        {"table_name": "a", "pk_json": "1", "h": "z"},
    ]
    expected = sha256_hex(canonical_json([entries[2], entries[1], entries[0]]))
    assert manifest_sha256(entries) == expected
    assert manifest_sha256(entries[::-1]) == expected


def test_pk_json_keeps_the_given_column_order():
    row = {"ticker": "SPY", "snapshot_date": date(2026, 10, 8), "iv": 0.2}
    assert pk_json(row, ["ticker", "snapshot_date"]) == (
        '[["ticker","SPY"],["snapshot_date","2026-10-08"]]')
    with pytest.raises(KeyError):
        pk_json(row, ["strike"])


@pytest.mark.parametrize("key", sorted(RUN_HEADER_EXCLUDED))
def test_run_id_refuses_excluded_fields(key):
    with pytest.raises(ValueError, match=key):
        run_id_for({"spec_path": "s.md", key: "v"})


def test_run_header_excluded_fields():
    assert RUN_HEADER_EXCLUDED == {
        "computed_at", "published_at", "manifest", "manifest_sha256",
        "partition_content_sha256", "run_id", "row_hashes",
    }


def test_run_id_is_stable_across_key_order():
    one = {"a": 1, "scope": {"tickers": ["SPY"], "tables": ["t"]}}
    two = {"scope": {"tables": ["t"], "tickers": ["SPY"]}, "a": 1}
    assert run_id_for(one) == run_id_for(two) == sha256_hex(canonical_json(one))
    assert run_id_for(one) != run_id_for({**one, "a": 2})


def test_typed_row_hashes_a_value_alike_whatever_type_carried_it():
    sqltypes = {
        "strike": "DOUBLE PRECISION", "level_strike": "NUMERIC(12, 4)",
        "volume": "BIGINT", "expiration": "DATE", "snapshot_ts": "TIMESTAMP",
        "is_inside": "BOOLEAN", "ticker": "VARCHAR(10)", "iv": "REAL",
    }
    read = {
        "strike": 665.0, "level_strike": Decimal("665.0000"), "volume": 250,
        "expiration": date(2026, 10, 9),
        "snapshot_ts": datetime(2026, 10, 8, 23, 0, tzinfo=timezone.utc),
        "is_inside": True, "ticker": "SPY", "iv": None,
    }
    produced = {
        "strike": 665, "level_strike": 665.0, "volume": np.float64(250.0),
        "expiration": "2026-10-09",
        "snapshot_ts": pd.Timestamp("2026-10-08T19:00:00-04:00"),
        "is_inside": np.bool_(True), "ticker": np.str_("SPY"),
        "iv": float("nan"),
    }

    assert typed_row(read, sqltypes) == typed_row(produced, sqltypes) == {
        "strike": 665.0, "level_strike": 665.0, "volume": 250,
        "expiration": date(2026, 10, 9),
        "snapshot_ts": datetime(2026, 10, 8, 23, 0, tzinfo=timezone.utc),
        "is_inside": True, "ticker": "SPY", "iv": None,
    }
    assert row_content_sha256(typed_row(read, sqltypes), ["ticker"]) == (
        row_content_sha256(typed_row(produced, sqltypes), ["ticker"]))
    # Without the types an int and a float of one value hash apart.
    assert row_content_sha256({"strike": 665}, []) != (
        row_content_sha256({"strike": 665.0}, []))


@pytest.mark.parametrize("missing", [
    None, float("nan"), np.float64("nan"), pd.NaT, pd.NA, Decimal("NaN")])
@pytest.mark.parametrize("sqltype", [
    "DOUBLE PRECISION", "INTEGER", "TIMESTAMP", "DATE", "BOOLEAN", "TEXT"])
def test_typed_row_missing_values_are_none(sqltype, missing):
    assert typed_row({"c": missing}, {"c": sqltype}) == {"c": None}


def test_typed_row_reads_a_naive_timestamp_as_utc():
    typed = typed_row({"ts": datetime(2026, 10, 9, 13, 30)},
                      {"ts": "TIMESTAMP WITH TIME ZONE"})

    assert typed["ts"].utcoffset() == timedelta(0)
    assert typed["ts"] == datetime(2026, 10, 9, 13, 30, tzinfo=timezone.utc)


@pytest.mark.parametrize("value, sqltype", [
    (1.5, "INTEGER"),
    ("yes", "BOOLEAN"),
    (datetime(2026, 10, 9, 13, 30), "DATE"),
    ("n/a", "DOUBLE PRECISION"),
])
def test_typed_row_refuses_a_value_its_column_cannot_hold(value, sqltype):
    with pytest.raises(ValueError):
        typed_row({"c": value}, {"c": sqltype})


def test_typed_row_refuses_a_column_without_a_type():
    with pytest.raises(KeyError):
        typed_row({"surprise": 1}, {"strike": "DOUBLE PRECISION"})


def test_content_hash_ignores_keys_and_bookkeeping_but_no_other_column():
    sqltypes = {
        "id": "BIGINT", "ticker": "VARCHAR(10)", "total_vex": "DOUBLE PRECISION",
        **dict.fromkeys(("inserted_at", "computed_at", "updated_at"),
                        "TIMESTAMP WITH TIME ZONE"),
    }
    written = datetime(2026, 12, 20, 15, 0, tzinfo=timezone.utc)
    row = {"id": 1, "ticker": "SPY", "total_vex": 5,
           "inserted_at": written, "computed_at": written, "updated_at": written}
    later = written + timedelta(days=1)

    def content_hash(changed):
        return content_hash_for_row({**row, **changed}, ["ticker"], sqltypes)

    assert HASH_EXCLUDED_COLUMNS == {
        "id", "inserted_at", "computed_at", "updated_at"}
    assert content_hash({}) == row_content_sha256({"total_vex": 5.0}, [])
    assert content_hash({"computed_at": later}) == content_hash({})
    assert content_hash({"id": 2, "inserted_at": later, "updated_at": None}) == (
        content_hash({}))
    assert content_hash({"total_vex": 6}) != content_hash({})


def test_revision_visible_rejects_naive_as_of():
    class Untouched:
        def execute(self, *args):
            raise AssertionError("the clock must be checked before the ledger")

    with pytest.raises(ValueError, match="timezone-aware"):
        revision_visible(Untouched(), "SPY", date(2026, 10, 8),
                         datetime(2026, 12, 28, 12, 0))


def test_visibility_carries_its_reason():
    assert Visibility.ok() == Visibility(True, None)
    hidden = Visibility.unavailable("unpublished")
    assert (hidden.visible, hidden.reason) == (False, "unpublished")


class _NoConnection:
    def connect(self):
        raise AssertionError("the arguments must be checked before the database")


def _read(engine, **changed):
    return read_partition_as_of(engine, **{
        "ticker": "SPY", "snapshot_date": date(2026, 10, 8),
        "as_of": datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc),
        "table": "daily_vex", "pk_cols": ("ticker", "snapshot_date"),
        "select_sql": "SELECT 1 AS one", "params": {}, **changed})


def test_read_partition_rejects_naive_as_of():
    with pytest.raises(ValueError, match="timezone-aware"):
        _read(_NoConnection(), as_of=datetime(2026, 12, 28, 12, 0))


@pytest.mark.parametrize(
    "ticker", ["", "spy", "SPY\n", "SPY' OR 1", "ABCDEFGHIJK", "\ud800"])
def test_read_partition_rejects_a_malformed_ticker(ticker):
    with pytest.raises(ValueError, match="^not a ticker$"):
        _read(_NoConnection(), ticker=ticker)


def test_read_partition_rejects_a_table_no_recovery_writes():
    with pytest.raises(ValueError, match="no recovered partition"):
        _read(_NoConnection(), table="daily_vex; DROP TABLE daily_vex")


def test_read_partition_without_repeatable_read_returns_no_data():
    read = _read(sqlalchemy.create_engine("sqlite://"))

    assert read.visibility == Visibility.unavailable("unrecorded_mutation")
    assert (read.frame, read.run_id) == (None, None)
