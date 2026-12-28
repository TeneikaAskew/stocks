"""Canonical JSON, content hashes and run identity (FEAT-OPTION-001)."""
import hashlib
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import numpy as np
import pandas as pd
import pytest

from lib.options_revisions import (
    RUN_HEADER_EXCLUDED,
    canonical_json,
    manifest_sha256,
    partition_content_sha256,
    pk_json,
    row_content_sha256,
    run_id_for,
    sha256_hex,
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
