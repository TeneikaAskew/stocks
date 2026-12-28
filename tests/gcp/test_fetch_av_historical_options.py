"""Unit tests for `gcp/fetchers/fetch_av_historical_options.py`.

Production fetcher that writes to two source-of-truth stores
(Cloud SQL `etf_options_snapshots` + GCS parquet). Tests focus on:
    - `fetch_av_options` rate-limit / error response handling
    - `_normalize_av_response` schema coercion + column rename
    - `process_ticker` dedup before upsert (AV occasionally returns
      duplicate contracts — same conflict_cols would crash UPSERT)
    - `_trading_days` skipping weekends + market holidays in backfill mode

No live AV API, no live Cloud SQL/GCS — every external call is patched.
"""

from __future__ import annotations

import logging
import re
import sys
from datetime import date

import pandas as pd
import pytest
import requests

from tests.fixtures.market_clock import freeze_market_clock

# Thursday 2026-11-12 21:00 EST: the container's UTC date is already 2026-11-13.
THURSDAY_21_EST = "2026-11-13T02:00:00Z"


# ──────────────────────────────────────────────────────────────────────
# fetch_av_options — error / rate-limit handling
# ──────────────────────────────────────────────────────────────────────


class _FakeResponse:
    def __init__(self, json_data, ok=True):
        self._json = json_data
        self.ok = ok

    def raise_for_status(self):
        if not self.ok:
            raise RuntimeError("http error")

    def json(self):
        return self._json


def test_fetch_av_options_returns_empty_on_rate_limit_message(monkeypatch):
    """AV returns `{"Information": "...rate limit..."}` when over quota.
    Caller must NOT crash and NOT pass a malformed df downstream."""
    from gcp.fetchers import fetch_av_historical_options as mod

    fake = _FakeResponse({
        "Information": "Our standard API rate limit is 5 requests per minute"
    })
    monkeypatch.setattr(mod.requests, "get", lambda *a, **k: fake)

    df = mod.fetch_av_options("SPY", "2026-04-25", "fake-key")
    assert df.empty
    assert isinstance(df, pd.DataFrame)


def test_fetch_av_options_returns_empty_on_no_data(monkeypatch):
    """`message=success` but `data=[]` → empty df, no crash."""
    from gcp.fetchers import fetch_av_historical_options as mod

    fake = _FakeResponse({
        "message": "success",
        "endpoint": "Historical Options",
        "data": [],
    })
    monkeypatch.setattr(mod.requests, "get", lambda *a, **k: fake)

    df = mod.fetch_av_options("SPY", "2026-04-25", "fake-key")
    assert df.empty


def test_fetch_av_options_returns_empty_on_http_exception(monkeypatch):
    """Network exception → empty df, logged. The job-level loop tolerates
    per-ticker failures so one bad name doesn't take down the run."""
    from gcp.fetchers import fetch_av_historical_options as mod

    def boom(*a, **k):
        raise ConnectionError("network down")

    monkeypatch.setattr(mod.requests, "get", boom)
    df = mod.fetch_av_options("SPY", "2026-04-25", "fake-key")
    assert df.empty


def test_fetch_av_options_returns_normalized_df_on_success(monkeypatch):
    from gcp.fetchers import fetch_av_historical_options as mod

    fake_payload = {
        "message": "success",
        "endpoint": "Historical Options",
        "data": [
            {
                "contractID": "SPY260425C00500000",
                "type": "call",
                "expiration": "2026-04-30",
                "strike": "500.00",
                "last": "1.25",
                "mark": "1.30",
                "bid": "1.25",
                "ask": "1.35",
                "volume": "120",
                "open_interest": "1500",
                "implied_volatility": "0.18",
                "delta": "0.50",
                "gamma": "0.02",
                "theta": "-0.05",
                "vega": "0.10",
                "rho": "0.01",
            },
        ],
    }
    monkeypatch.setattr(
        mod.requests, "get", lambda *a, **k: _FakeResponse(fake_payload)
    )

    df = mod.fetch_av_options("spy", "2026-04-25", "fake-key")
    assert len(df) == 1
    row = df.iloc[0]
    assert row["ticker"] == "SPY"  # uppercased
    assert row["data_source"] == "alphavantage"
    assert row["market_session"] == "EOD"
    assert row["option_type"] == "calls"  # call → calls
    assert row["strike"] == 500.0  # numeric coercion
    assert row["last_price"] == 1.25  # column renamed
    assert row["snapshot_date"] == date(2026, 4, 25)


# ──────────────────────────────────────────────────────────────────────
# _normalize_av_response — schema coercion
# ──────────────────────────────────────────────────────────────────────


def test_normalize_drops_rows_missing_required_keys():
    """A row with no expiration/strike/option_type can't satisfy the
    Cloud SQL UPSERT conflict key — drop it."""
    from gcp.fetchers.fetch_av_historical_options import _normalize_av_response

    raw = pd.DataFrame([
        # Good row
        {"type": "call", "expiration": "2026-04-30", "strike": "500.0"},
        # Missing strike — drops
        {"type": "put", "expiration": "2026-04-30"},
        # Missing expiration — drops
        {"type": "call", "strike": "510.0"},
    ])
    out = _normalize_av_response(raw, "SPY", "2026-04-25")
    assert len(out) == 1
    assert out.iloc[0]["option_type"] == "calls"


def test_normalize_coerces_numeric_strings():
    """Greeks/strikes arrive as strings from the JSON API; they must be
    numeric for SQL/parquet writers."""
    from gcp.fetchers.fetch_av_historical_options import _normalize_av_response

    raw = pd.DataFrame([{
        "type": "call", "expiration": "2026-04-30", "strike": "500.0",
        "last": "1.25", "mark": "1.30", "bid": "1.25", "ask": "1.35",
        "volume": "100", "open_interest": "1000",
        "delta": "0.50", "gamma": "0.02",
    }])
    out = _normalize_av_response(raw, "SPY", "2026-04-25")
    for col in ("strike", "last_price", "mark", "bid", "ask",
                "volume", "open_interest", "delta", "gamma"):
        # numpy/pandas numeric dtypes (int64, float64, etc.)
        assert pd.api.types.is_numeric_dtype(out[col])
    # Coerce-failure → NaN, not crash
    raw2 = pd.DataFrame([{
        "type": "put", "expiration": "2026-04-30", "strike": "500",
        "delta": "n/a",
    }])
    out2 = _normalize_av_response(raw2, "SPY", "2026-04-25")
    assert pd.isna(out2.iloc[0]["delta"])


def test_normalize_uppercases_ticker_and_lowercases_option_type():
    """Defensive — symbol normalisation must not depend on caller."""
    from gcp.fetchers.fetch_av_historical_options import _normalize_av_response

    raw = pd.DataFrame([
        {"type": "CALL", "expiration": "2026-04-30", "strike": "500.0"},
        {"type": "Put",  "expiration": "2026-04-30", "strike": "495.0"},
    ])
    out = _normalize_av_response(raw, "spy", "2026-04-25")
    assert (out["ticker"] == "SPY").all()
    assert sorted(out["option_type"].unique().tolist()) == ["calls", "puts"]


# ──────────────────────────────────────────────────────────────────────
# process_ticker — dedup + upsert + GCS upload
# ──────────────────────────────────────────────────────────────────────


_PUT_ROW = {"contractID": "P1", "type": "put",
            "expiration": "2026-04-30", "strike": "495", "last": "2.0"}
_CALL_ROW = {"contractID": "X1", "type": "call",
             "expiration": "2026-04-30", "strike": "500", "last": "1.0"}


def _run_process_ticker(monkeypatch, rows):
    """Drive process_ticker over an AV payload of `rows`; return (mod, upserts)."""
    from gcp.fetchers import fetch_av_historical_options as mod

    payload = {"message": "success", "endpoint": "Historical Options",
               "data": rows}
    monkeypatch.setattr(mod.requests, "get", lambda *a, **k: _FakeResponse(payload))
    upserts = []
    monkeypatch.setattr(mod, "is_cloud_sql_configured", lambda: True)
    monkeypatch.setattr(
        mod, "upsert_dataframe",
        lambda df, table, conflict_cols: upserts.append(
            (len(df), table, list(conflict_cols))
        ),
    )
    return mod, upserts


def test_process_ticker_dedups_before_upsert(monkeypatch):
    """AV occasionally returns duplicate contracts within the same
    response (audit notes: 2017-09-15, 2020-06-22). The conflict-cols
    `(ticker, snapshot_ts, option_type, expiration, strike)` would
    cause Postgres ON CONFLICT to error on duplicate within batch.
    Rows identical in every column (NaN included) collapse to one."""
    dup = {**_CALL_ROW, "delta": "n/a"}
    mod, upserts = _run_process_ticker(monkeypatch, [dup, dict(dup), _PUT_ROW])

    mod.process_ticker("SPY", "2026-04-25", api_key="k")

    assert len(upserts) == 1
    n_rows, table, conflict_cols = upserts[0]
    assert n_rows == 2, "identical duplicate contract was collapsed pre-upsert"
    assert table == "etf_options_snapshots"
    assert conflict_cols == [
        "ticker", "snapshot_ts", "option_type", "expiration", "strike",
    ]


def test_process_ticker_refuses_differing_duplicates_before_persistence(monkeypatch):
    """Two different rows for one contract key: neither is known to be right."""
    rows = [_CALL_ROW, {**_CALL_ROW, "contractID": "X1-dup", "last": "1.5"}, _PUT_ROW]
    mod, upserts = _run_process_ticker(monkeypatch, rows)

    with pytest.raises(mod.DuplicateContractError) as excinfo:
        mod.process_ticker("SPY", "2026-04-25", api_key="k")

    assert excinfo.value.reason == "duplicate_contracts"
    assert excinfo.value.n_keys == 1
    assert upserts == []


def test_process_ticker_calls_only_fails_typed_before_persistence(monkeypatch):
    mod, upserts = _run_process_ticker(monkeypatch, [_CALL_ROW])

    with pytest.raises(mod.IncompleteChainError) as excinfo:
        mod.process_ticker("SPY", "2026-04-25", api_key="k")

    assert excinfo.value.reason == "incomplete_chain"
    assert excinfo.value.sides == "calls_only"
    assert upserts == []


def test_process_ticker_puts_only_fails_typed_before_persistence(monkeypatch):
    mod, upserts = _run_process_ticker(monkeypatch, [_PUT_ROW])

    with pytest.raises(mod.IncompleteChainError) as excinfo:
        mod.process_ticker("SPY", "2026-04-25", api_key="k")

    assert excinfo.value.sides == "puts_only"
    assert upserts == []


def test_normalisation_removing_last_put_fails_typed(monkeypatch):
    """The side check runs on the normalised frame, not the vendor payload."""
    mod, upserts = _run_process_ticker(
        monkeypatch, [_CALL_ROW, {**_PUT_ROW, "strike": "n/a"}])

    with pytest.raises(mod.IncompleteChainError) as excinfo:
        mod.process_ticker("SPY", "2026-04-25", api_key="k")

    assert excinfo.value.sides == "calls_only"
    assert upserts == []


# ──────────────────────────────────────────────────────────────────────
# main / logging — refusals fail the run, logs carry nothing from the vendor
# ──────────────────────────────────────────────────────────────────────

SENTINEL = "SENTINELKEY0123456789"


def _argv_for_main(monkeypatch):
    monkeypatch.setattr(sys, "argv",
                        ["x", "--tickers", "SPY", "--date", "2026-10-08"])
    monkeypatch.setenv("AV_API_KEY", "fake-key")


def _assert_no_traceback(record):
    """A traceback or stack would carry the exception text past the message."""
    assert record.exc_info is None
    assert record.exc_text is None
    assert record.stack_info is None


def test_main_exits_nonzero_on_incomplete_chain(monkeypatch):
    from gcp.fetchers import fetch_av_historical_options as mod

    refusal = mod.IncompleteChainError("calls_only")

    def refuse(*a, **k):
        raise refusal

    _argv_for_main(monkeypatch)
    monkeypatch.setattr(mod, "process_ticker", refuse)

    with pytest.raises(SystemExit) as excinfo:
        mod.main()
    assert excinfo.value.code == 1


def test_main_failure_log_carries_no_key_or_url(monkeypatch, caplog):
    from gcp.fetchers import fetch_av_historical_options as mod

    url = f"https://www.alphavantage.co/query?function=X&apikey={SENTINEL}"

    def fail(*a, **k):
        response = requests.Response()
        response.status_code = 503
        response.url = url
        response.request = requests.Request("GET", url).prepare()
        raise requests.HTTPError(f"503 Server Error for url: {url}",
                                 response=response)

    _argv_for_main(monkeypatch)
    monkeypatch.setattr(mod, "process_ticker", fail)
    caplog.set_level(logging.DEBUG)

    with pytest.raises(SystemExit):
        mod.main()

    assert any("request_failed: HTTP 503" in r.getMessage()
               for r in caplog.records)
    for record in caplog.records:
        _assert_no_traceback(record)
        for text in (record.getMessage(), repr(record.args)):
            assert SENTINEL not in text
            assert "apikey=" not in text


def _database_error():
    """What SQLAlchemy raises when the server refuses a vendor value: the
    server's text, the statement's parameters and the detail all hold it."""
    import sqlalchemy

    text = f'invalid input syntax for type date: "{SENTINEL}"'
    return sqlalchemy.exc.DataError(
        "INSERT INTO etf_options_snapshots VALUES (:e)", {"e": SENTINEL},
        Exception({"S": "ERROR", "C": "22007", "M": text}))


def test_main_database_error_log_carries_no_vendor_text(monkeypatch, caplog):
    """The vendor's expiration reaches the upsert as it came, and the server
    quotes the value it refuses."""
    from gcp.fetchers import fetch_av_historical_options as mod

    row = {"strike": "670.0", "expiration": SENTINEL, "last": "1.0"}

    def fail(*a, **k):
        raise _database_error()

    _argv_for_main(monkeypatch)
    monkeypatch.setattr(mod.requests, "get", lambda *a, **k: _FakeResponse({
        "endpoint": "Historical Options", "message": "success",
        "data": [{**row, "type": "call"}, {**row, "type": "put"}]}))
    monkeypatch.setattr(mod, "is_cloud_sql_configured", lambda: True)
    monkeypatch.setattr(mod, "upsert_dataframe", fail)
    caplog.set_level(logging.DEBUG)

    with pytest.raises(SystemExit) as excinfo:
        mod.main()

    assert excinfo.value.code == 1
    assert any(r.getMessage() == "  ✗ SPY 2026-10-08 failed: DataError "
               "(SQLSTATE 22007)" for r in caplog.records)
    for record in caplog.records:
        _assert_no_traceback(record)
        assert SENTINEL not in record.getMessage() + repr(record.args)


def test_fetch_failure_log_carries_no_text_of_other_errors(monkeypatch, caplog):
    from gcp.fetchers import fetch_av_historical_options as mod

    def fail(*a, **k):
        raise ValueError(f"cannot parse {SENTINEL}")

    monkeypatch.setattr(mod.requests, "get", lambda *a, **k: _FakeResponse({
        "endpoint": "Historical Options", "message": "success",
        "data": [{"type": "call"}]}))
    monkeypatch.setattr(mod, "_normalize_av_response", fail)
    caplog.set_level(logging.DEBUG, logger=mod.log.name)

    assert mod.fetch_av_options("SPY", "2026-10-08", "fake-key").empty

    (record,) = [r for r in caplog.records if r.name == mod.log.name]
    _assert_no_traceback(record)
    assert record.getMessage() == (
        "  AV options fetch failed for SPY 2026-10-08: ValueError")


@pytest.mark.parametrize("make, reason", [
    (lambda mod: mod.IncompleteChainError("calls_only"), "incomplete_chain"),
    (lambda mod: mod.DuplicateContractError(2), "duplicate_contracts"),
    (lambda mod: requests.ConnectionError(SENTINEL),
     "request_failed: ConnectionError"),
    (lambda mod: _database_error(), "DataError (SQLSTATE 22007)"),
    (lambda mod: RuntimeError(SENTINEL), "RuntimeError"),
], ids=["one_sided", "duplicates", "request", "database", "other"])
def test_failure_reason_names_the_failure_without_its_text(make, reason):
    from gcp.fetchers import fetch_av_historical_options as mod

    assert mod.failure_reason(make(mod)) == reason


class _PoisonInformation:
    def __str__(self):
        raise AssertionError("provider Information must not be stringified")


def test_unexpected_response_logs_fixed_text_only(monkeypatch, caplog):
    from gcp.fetchers import fetch_av_historical_options as mod

    monkeypatch.setattr(
        mod.requests, "get",
        lambda *a, **k: _FakeResponse({"Information": _PoisonInformation()}),
    )
    caplog.set_level(logging.DEBUG, logger=mod.log.name)

    assert mod.fetch_av_options("SPY", "2026-10-08", "fake-key").empty

    records = [r for r in caplog.records if r.name == mod.log.name]
    assert len(records) == 1
    assert records[0].levelno == logging.WARNING
    assert records[0].msg == "  AV options: unexpected response for %s %s"
    assert records[0].args == ("SPY", "2026-10-08")
    _assert_no_traceback(records[0])


def test_process_ticker_skip_existing_short_circuits(monkeypatch):
    """`--skip-existing` queries Cloud SQL first; if both sides are stored,
    no AV call is made (saves rate-limit budget on retries)."""
    from gcp.fetchers import fetch_av_historical_options as mod

    monkeypatch.setattr(mod, "is_cloud_sql_configured", lambda: True)
    monkeypatch.setattr(
        "gcp.database.query_to_dataframe_strict",
        lambda *a, **k: pd.DataFrame([{"sides": 2}]),  # both sides stored
    )
    # If AV is hit, this raises — proves the short-circuit works.
    monkeypatch.setattr(
        mod.requests, "get",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("should not be called"))
    )
    # Should return without touching AV
    mod.process_ticker(
        "SPY", "2026-04-25", api_key="k", skip_existing=True
    )


def test_skip_existing_query_filters_eod_session(monkeypatch):
    """Regression (2026-06-11): the skip-existing existence check MUST filter
    market_session='EOD'. The av-options-realtime fetcher writes
    data_source='alphavantage' rows every 5 min; without the EOD filter the
    check matches a REALTIME row, declares EOD 'already ingested', and
    silently freezes EOD ingestion (SPY/IWM/QQQ were frozen at 2026-05-22
    for 3 weeks; SPX, not in the realtime set, kept working)."""
    from gcp.fetchers import fetch_av_historical_options as mod

    captured = {}

    def _capture(sql, params=None, *a, **k):
        captured["sql"] = sql
        return pd.DataFrame([{"sides": 2}])  # both sides stored → short-circuit

    monkeypatch.setattr(mod, "is_cloud_sql_configured", lambda: True)
    monkeypatch.setattr("gcp.database.query_to_dataframe_strict", _capture)
    monkeypatch.setattr(
        mod.requests, "get",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("should not be called")),
    )
    mod.process_ticker("SPY", "2026-04-25", api_key="k", skip_existing=True)
    assert "market_session = 'EOD'" in captured["sql"]


def test_skip_existing_does_not_skip_a_one_sided_date(monkeypatch):
    """A date holding only calls (or only puts) is not ingested: refetch it."""
    from gcp.fetchers import fetch_av_historical_options as mod

    monkeypatch.setattr(mod, "is_cloud_sql_configured", lambda: True)
    monkeypatch.setattr(
        "gcp.database.query_to_dataframe_strict",
        lambda *a, **k: pd.DataFrame([{"sides": 1}]),
    )
    calls = []
    monkeypatch.setattr(
        mod.requests, "get",
        lambda *a, **k: calls.append(1) or _FakeResponse({
            "message": "success", "endpoint": "Historical Options", "data": []
        }),
    )
    mod.process_ticker("SPY", "2026-04-25", api_key="k", skip_existing=True)
    assert calls == [1]


def test_skip_existing_query_failure_raises(monkeypatch):
    """A failed existence check must not read as "absent" (Rule 3.7)."""
    from gcp.fetchers import fetch_av_historical_options as mod

    def _fail(*a, **k):
        raise RuntimeError("db down")

    monkeypatch.setattr(mod, "is_cloud_sql_configured", lambda: True)
    monkeypatch.setattr("gcp.database.query_to_dataframe_strict", _fail)
    monkeypatch.setattr(
        mod.requests, "get",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("should not be called")),
    )
    with pytest.raises(RuntimeError, match="db down"):
        mod.process_ticker("SPY", "2026-04-25", api_key="k", skip_existing=True)


def test_process_ticker_skips_when_av_returns_empty(monkeypatch):
    """No data from AV → no upsert, no crash."""
    from gcp.fetchers import fetch_av_historical_options as mod

    monkeypatch.setattr(
        mod.requests, "get",
        lambda *a, **k: _FakeResponse({
            "message": "success", "endpoint": "Historical Options", "data": []
        }),
    )
    monkeypatch.setattr(mod, "is_cloud_sql_configured", lambda: True)

    upserts = []
    monkeypatch.setattr(
        mod, "upsert_dataframe", lambda df, t, c: upserts.append(df),
    )

    mod.process_ticker("SPY", "2026-04-25", api_key="k")
    assert upserts == []


# ──────────────────────────────────────────────────────────────────────
# _trading_days — backfill mode
# ──────────────────────────────────────────────────────────────────────


def test_trading_days_skips_weekends():
    """Mon-Sun spans should drop Sat+Sun (holiday-free week → same as weekdays)."""
    from gcp.fetchers.fetch_av_historical_options import _trading_days

    # Mon 2026-04-20 → Sun 2026-04-26 (7 days, no market holidays)
    out = _trading_days(date(2026, 4, 20), date(2026, 4, 26))
    assert out == [
        "2026-04-20",  # Mon
        "2026-04-21",  # Tue
        "2026-04-22",  # Wed
        "2026-04-23",  # Thu
        "2026-04-24",  # Fri
        # 25-26 = Sat-Sun, dropped
    ]


def test_trading_days_all_weekend_returns_empty():
    """Sat → Sun → 0 trading days."""
    from gcp.fetchers.fetch_av_historical_options import _trading_days

    out = _trading_days(date(2026, 4, 25), date(2026, 4, 26))
    assert out == []


def test_trading_days_single_day():
    """start == end on a weekday → 1 day."""
    from gcp.fetchers.fetch_av_historical_options import _trading_days

    out = _trading_days(date(2026, 4, 22), date(2026, 4, 22))  # Wed
    assert out == ["2026-04-22"]


def test_trading_days_skips_market_holiday():
    """Memorial Day (Mon 2026-05-25) is a weekday but NOT a trading day."""
    pytest.importorskip("pandas_market_calendars")
    from gcp.fetchers.fetch_av_historical_options import _trading_days

    out = _trading_days(date(2026, 5, 22), date(2026, 5, 27))
    assert "2026-05-25" not in out                       # Memorial Day skipped
    assert out == ["2026-05-22", "2026-05-26", "2026-05-27"]


def test_trading_days_raises_without_calendar(monkeypatch):
    """No Mon-Fri fallback: with the library unimportable the weekday list used
    to include Memorial Day, so a backfill spent an AV call on a closed day."""
    import sys

    from gcp.fetchers.fetch_av_historical_options import _trading_days
    from lib import eastern_time

    eastern_time._reset_session_cache()
    monkeypatch.setitem(sys.modules, "pandas_market_calendars", None)
    try:
        with pytest.raises(ImportError):
            _trading_days(date(2026, 5, 22), date(2026, 5, 26))
    finally:
        monkeypatch.undo()
        eastern_time._reset_session_cache()


# ──────────────────────────────────────────────────────────────────────
# _resolve_start_from_latest — self-resuming start date
# ──────────────────────────────────────────────────────────────────────


def test_resolve_start_from_latest_uniform_coverage(monkeypatch):
    """All tickers at 2026-04-13 → start = 2026-04-14."""
    from gcp.fetchers import fetch_av_historical_options as mod

    monkeypatch.setattr(
        "gcp.database.query_to_dataframe_strict",
        lambda *a, **k: pd.DataFrame([
            {"ticker": "SPY", "d": pd.Timestamp("2026-04-13")},
            {"ticker": "IWM", "d": pd.Timestamp("2026-04-13")},
        ]),
    )
    out = mod._resolve_start_from_latest(["SPY", "IWM"])
    assert out == date(2026, 4, 14)


def test_resolve_start_from_latest_uses_min_of_per_ticker_max(monkeypatch):
    """SPY/IWM/SPX through Apr 30, QQQ behind at Apr 16 → start = Apr 17.

    The whole point of MIN-of-per-ticker-MAX (Codex P1 #390): a single
    tail-behind ticker pulls the start back so its missing days get
    re-fetched, while the others' already-present days are skipped via
    per-(ticker, date) skip-existing in process_ticker.
    """
    from gcp.fetchers import fetch_av_historical_options as mod

    monkeypatch.setattr(
        "gcp.database.query_to_dataframe_strict",
        lambda *a, **k: pd.DataFrame([
            {"ticker": "SPY", "d": pd.Timestamp("2026-04-30")},
            {"ticker": "IWM", "d": pd.Timestamp("2026-04-30")},
            {"ticker": "SPX", "d": pd.Timestamp("2026-04-30")},
            {"ticker": "QQQ", "d": pd.Timestamp("2026-04-16")},
        ]),
    )
    out = mod._resolve_start_from_latest(["SPY", "IWM", "SPX", "QQQ"])
    assert out == date(2026, 4, 17)


def test_resolve_start_from_latest_query_filters_eod_session(monkeypatch):
    """Regression (2026-06-11): the watermark MUST filter market_session='EOD'
    so the daily REALTIME rows don't drag the per-ticker MAX to 'today' and
    make --from-latest skip the missing EOD tail. With the filter, a ticker
    whose latest EOD is 2026-05-22 resumes from 2026-05-23 even though it has
    REALTIME rows dated today."""
    from gcp.fetchers import fetch_av_historical_options as mod

    captured = {}

    def _capture(sql, params=None, *a, **k):
        captured["sql"] = sql
        # Simulate the DB AFTER the EOD filter is applied: latest EOD = 05-22.
        return pd.DataFrame([{"ticker": "SPY", "d": pd.Timestamp("2026-05-22")}])

    monkeypatch.setattr("gcp.database.query_to_dataframe_strict", _capture)
    out = mod._resolve_start_from_latest(["SPY"])
    assert "market_session = 'EOD'" in captured["sql"]
    assert out == date(2026, 5, 23)  # watermark + 1, proving it resumed from EOD


def test_resolve_start_from_latest_newly_added_ticker_excluded(monkeypatch):
    """A ticker with no rows yet is absent from the watermarks.
    The remaining tickers' MIN(MAX) is used and the new ticker gets
    swept into the date range via per-(ticker, date) skip-existing."""
    from gcp.fetchers import fetch_av_historical_options as mod

    monkeypatch.setattr(
        "gcp.database.query_to_dataframe_strict",
        lambda *a, **k: pd.DataFrame([
            {"ticker": "SPY", "d": pd.Timestamp("2026-04-30")},
            {"ticker": "IWM", "d": pd.Timestamp("2026-04-30")},
            # AVGO requested but absent from result → newly-added
        ]),
    )
    out = mod._resolve_start_from_latest(["SPY", "IWM", "AVGO"])
    assert out == date(2026, 5, 1)


def test_resolve_start_from_latest_no_rows_at_all_falls_back_to_today(monkeypatch):
    """All requested tickers have NULL MAX (none in the table yet) →
    start = today (caller can override with explicit --start-date)."""
    from gcp.fetchers import fetch_av_historical_options as mod

    monkeypatch.setattr(
        "gcp.database.query_to_dataframe_strict",
        lambda *a, **k: pd.DataFrame(columns=["ticker", "d"]),
    )
    freeze_market_clock(monkeypatch, THURSDAY_21_EST, mod)
    out = mod._resolve_start_from_latest(["NEW_TICKER"])
    assert out == date(2026, 11, 12)


def test_resolve_start_from_latest_filters_null_d(monkeypatch):
    """A row with d=NaT should be ignored, not treated as the MIN."""
    from gcp.fetchers import fetch_av_historical_options as mod

    monkeypatch.setattr(
        "gcp.database.query_to_dataframe_strict",
        lambda *a, **k: pd.DataFrame([
            {"ticker": "SPY", "d": pd.Timestamp("2026-04-30")},
            {"ticker": "BAD", "d": pd.NaT},
        ]),
    )
    out = mod._resolve_start_from_latest(["SPY", "BAD"])
    assert out == date(2026, 5, 1)  # SPY's MAX+1, BAD ignored


def test_watermark_sql_requires_both_sides(monkeypatch):
    """A one-sided date must not advance the resume watermark."""
    from gcp.fetchers import fetch_av_historical_options as mod

    captured = {}

    def _capture(sql, params=None, *a, **k):
        captured["sql"] = sql
        return pd.DataFrame([{"ticker": "SPY", "d": pd.Timestamp("2026-04-13")}])

    monkeypatch.setattr("gcp.database.query_to_dataframe_strict", _capture)
    mod._resolve_start_from_latest(["SPY"])
    recursion, _, outside = captured["sql"].rpartition(") SELECT ")
    assert recursion.startswith("WITH RECURSIVE walk ")
    for side in ("calls", "puts"):
        assert re.search(r"EXISTS \(SELECT 1 FROM etf_options_snapshots c [^()]*"
                         rf"AND c\.market_session = 'EOD' "
                         rf"AND c\.option_type = '{side}'\)", recursion)
    # The walk ends inside the recursion: a filter or LIMIT outside bounds
    # the rows returned, not the rows read.
    assert recursion.endswith("WHERE NOT w.complete")
    assert outside == "ticker, d FROM walk WHERE complete"


def test_resolve_start_from_latest_no_tickers(monkeypatch):
    """Empty ticker list → today fallback (no SQL query attempted)."""
    from gcp.fetchers import fetch_av_historical_options as mod

    freeze_market_clock(monkeypatch, THURSDAY_21_EST, mod)
    out = mod._resolve_start_from_latest([])
    assert out == date(2026, 11, 12)


def test_resolve_start_from_latest_sql_shape(monkeypatch):
    """The SQL call binds one parameter per ticker and reads the
    alphavantage rows from the newest date down."""
    from gcp.fetchers import fetch_av_historical_options as mod

    captured = {}

    def fake_query(sql, params):
        captured["sql"] = sql
        captured["params"] = params
        return pd.DataFrame([
            {"ticker": "SPY", "d": pd.Timestamp("2026-04-13")},
        ])

    monkeypatch.setattr("gcp.database.query_to_dataframe_strict", fake_query)
    mod._resolve_start_from_latest(["SPY", "IWM", "QQQ"])

    assert "ARRAY[:t0,:t1,:t2]" in captured["sql"]
    assert "ORDER BY s.snapshot_date DESC LIMIT 1" in captured["sql"]
    assert "data_source = 'alphavantage'" in captured["sql"]
    assert captured["params"] == {"t0": "SPY", "t1": "IWM", "t2": "QQQ"}
