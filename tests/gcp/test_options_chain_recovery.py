"""Capture, run, command line and evidence of the bounded options recovery (FEAT-OPTION-001)."""
from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import traceback
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest
import requests
import sqlalchemy

from gcp import database
from gcp import options_chain_recovery as recovery
from lib.options_greeks import RateLookupError
from lib.options_revisions import manifest_sha256, run_id_for

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "options_recovery"
FIXTURE_NAMES = (
    "iwm_2026-10-08_both",
    "spy_2026-10-08_both",
    "spy_2026-10-08_calls_only",
    "spy_2026-10-08_dup_differing",
)
DAY = date(2026, 10, 8)
CLOCK = datetime(2026, 12, 20, 15, 0, tzinfo=timezone.utc)
KEY = "k3y-s3ntinel"
SUCCESS_BODY = (b'{"endpoint": "Historical Options", "message": "success", '
                b'"data": [{"type": "call"}]}')


class FakeResponse:
    def __init__(self, content: bytes, error: Exception | None = None):
        self.content = content
        self._error = error

    def raise_for_status(self):
        if self._error is not None:
            raise self._error


def _get_returning(response, calls=None):
    def http_get(url, *, params, timeout):
        if calls is not None:
            calls.append((url, params, timeout))
        return response
    return http_get


def _capture(body=SUCCESS_BODY, *, ticker="SPY", captured_at=CLOCK):
    return recovery.capture_historical_options(
        ticker, DAY, KEY,
        http_get=_get_returning(FakeResponse(body)), clock=lambda: captured_at)


def _header(captures, tickers=("SPY",)):
    return recovery.build_run_header(
        spec_path="docs/superpowers/specs/spec.md",
        spec_blob_oid="a" * 40,
        module_path="gcp/options_chain_recovery.py",
        git_commit="b" * 40,
        image_digest="sha256:" + "c" * 64,
        configuration_sha256="d" * 64,
        scope=recovery.RunScope(tickers, DAY, date(2026, 10, 9)),
        captures=captures,
        fixtures={"spy_2026-10-08_both": "e" * 64},
    )


def test_capture_excludes_api_key_and_hashes_body():
    calls = []
    capture = recovery.capture_historical_options(
        "SPY", DAY, KEY,
        http_get=_get_returning(FakeResponse(SUCCESS_BODY), calls),
        clock=lambda: CLOCK)

    assert len(calls) == 1
    url, sent, timeout = calls[0]
    assert url == "https://www.alphavantage.co/query"
    assert timeout == 60
    assert sent["apikey"] == KEY
    assert capture.parameters == {
        "function": "HISTORICAL_OPTIONS", "symbol": "SPY",
        "date": "2026-10-08", "datatype": "json",
    }
    assert capture.endpoint == url
    assert (capture.ticker, capture.snapshot_date) == ("SPY", DAY)
    assert capture.body == SUCCESS_BODY
    assert capture.body_sha256 == hashlib.sha256(SUCCESS_BODY).hexdigest()
    assert capture.captured_at == CLOCK
    assert KEY not in repr(capture)


@pytest.mark.parametrize("body", [
    b'{"Information": "PoisonInformation apikey=k3y-s3ntinel"}',
    b'{"endpoint": "Other", "message": "success", "Information": "PoisonInformation"}',
    b'["PoisonInformation"]',
    b"<html>PoisonInformation</html>",
])
def test_capture_vendor_refusal_is_typed_and_unlogged(caplog, body):
    with caplog.at_level(logging.DEBUG):
        with pytest.raises(recovery.Refusal) as refused:
            _capture(body)

    assert refused.value.reason == "vendor_refusal"
    assert [(r.msg, r.args) for r in caplog.records] == [
        ("recovery: vendor refusal for %s %s", ("SPY", DAY))]
    shown = "".join(traceback.format_exception(refused.value))
    assert "PoisonInformation" not in shown + caplog.text


def test_capture_request_error_carries_no_url():
    response = requests.Response()
    response.status_code = 503
    error = requests.HTTPError(
        "503 Server Error for url: https://x/query?apikey=k3y-s3ntinel",
        response=response)

    with pytest.raises(recovery.Refusal) as refused:
        recovery.capture_historical_options(
            "SPY", DAY, KEY,
            http_get=_get_returning(FakeResponse(b"", error)))

    assert refused.value.reason == "request_failed: HTTP 503"
    assert KEY not in "".join(traceback.format_exception(refused.value))


def test_capture_transport_error_carries_no_url():
    def http_get(url, *, params, timeout):
        raise requests.ConnectionError("Max retries: /query?apikey=k3y-s3ntinel")

    with pytest.raises(recovery.Refusal) as refused:
        recovery.capture_historical_options("SPY", DAY, KEY,
                                            http_get=http_get)

    assert refused.value.reason == "request_failed: ConnectionError"
    assert KEY not in "".join(traceback.format_exception(refused.value))


def _copy_fixture(tmp_path, name="spy_2026-10-08_both"):
    path = tmp_path / f"{name}.json"
    path.write_bytes((FIXTURES / path.name).read_bytes())
    path.with_suffix(".sha256").write_bytes(
        (FIXTURES / f"{name}.sha256").read_bytes())
    return path


def test_load_capture_reads_body_hash_and_capture_time():
    path = FIXTURES / "spy_2026-10-08_both.json"

    capture = recovery.load_capture(path, "SPY", DAY)

    assert capture.body == path.read_bytes()
    assert capture.body_sha256 == hashlib.sha256(capture.body).hexdigest()
    assert capture.captured_at == CLOCK
    assert capture.parameters == _capture().parameters
    assert capture.endpoint == _capture().endpoint


def test_load_capture_refuses_hash_mismatch(tmp_path):
    path = _copy_fixture(tmp_path)
    path.write_bytes(path.read_bytes() + b" ")

    with pytest.raises(recovery.Refusal) as refused:
        recovery.load_capture(path, "SPY", DAY)

    assert refused.value.reason == "source_hash_mismatch"


@pytest.mark.parametrize("record", [
    "{sha}\n", "{sha}\nyesterday\n",
    "{sha}\n2026-12-20T15:00:00\n",  # naive: which zone is not said
])
def test_load_capture_refuses_unreadable_sidecar(tmp_path, record):
    path = _copy_fixture(tmp_path)
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    path.with_suffix(".sha256").write_text(record.format(sha=sha))

    with pytest.raises(recovery.Refusal) as refused:
        recovery.load_capture(path, "SPY", DAY)

    assert refused.value.reason == "sidecar_invalid"


@pytest.mark.parametrize("suffix", [".json", ".sha256"])
def test_load_capture_refuses_a_missing_file(tmp_path, suffix):
    path = _copy_fixture(tmp_path)
    path.with_suffix(suffix).unlink()

    with pytest.raises(recovery.Refusal) as refused:
        recovery.load_capture(path, "SPY", DAY)

    assert refused.value.reason == "sidecar_invalid"


def test_load_capture_refuses_vendor_refusal_body(tmp_path):
    path = tmp_path / "spy.json"
    path.write_bytes(b'{"Information": "PoisonInformation"}')
    path.with_suffix(".sha256").write_text(
        f"{hashlib.sha256(path.read_bytes()).hexdigest()}\n"
        "2026-12-20T15:00:00.000000Z\n")

    with pytest.raises(recovery.Refusal) as refused:
        recovery.load_capture(path, "SPY", DAY)

    assert refused.value.reason == "vendor_refusal"


def test_archive_capture_round_trips_through_load_capture(tmp_path):
    uploads = []

    def upload(bucket, blob_path, text, content_type):
        uploads.append((bucket, blob_path, content_type))
        (tmp_path / Path(blob_path).name).write_bytes(text.encode("utf-8"))
        return f"gs://{bucket}/{blob_path}"

    capture = _capture()
    url = recovery.archive_capture("bkt", "recovery/run1", capture, upload=upload)

    assert url == "gs://bkt/recovery/run1/SPY_2026-10-08.json"
    assert uploads == [
        ("bkt", "recovery/run1/SPY_2026-10-08.json", "application/json"),
        ("bkt", "recovery/run1/SPY_2026-10-08.sha256", "text/plain"),
    ]
    assert (tmp_path / "SPY_2026-10-08.sha256").read_text() == (
        f"{capture.body_sha256}\n2026-12-20T15:00:00.000000Z\n")
    assert recovery.load_capture(
        tmp_path / "SPY_2026-10-08.json", "SPY", DAY) == capture


def test_run_header_keys_and_run_id_stability():
    header = _header([_capture()])

    assert set(header) == {
        "spec", "pipeline", "code_identity", "configuration_sha256",
        "scope", "sources", "fixtures"}
    assert header["spec"] == {
        "path": "docs/superpowers/specs/spec.md", "blob_oid": "a" * 40}
    assert header["pipeline"] == {
        "module_path": "gcp/options_chain_recovery.py", "git_commit": "b" * 40}
    assert header["code_identity"] == "sha256:" + "c" * 64
    assert header["scope"] == {
        "tickers": ["SPY"], "source_date": "2026-10-08",
        "dependent_date": "2026-10-09", "tables": list(recovery.WRITE_SET)}
    assert header["sources"] == [{
        "endpoint": _capture().endpoint,
        "parameters": _capture().parameters,
        "body_sha256": hashlib.sha256(SUCCESS_BODY).hexdigest(),
        "captured_at": "2026-12-20T15:00:00.000000Z",
    }]
    # Stored as JSONB and read back, the header must be the same run.
    assert run_id_for(json.loads(json.dumps(header))) == run_id_for(header)

    later = _header([_capture(captured_at=CLOCK.replace(minute=1))])
    assert run_id_for(later) != run_id_for(header)
    with pytest.raises(ValueError):
        run_id_for({**header, "computed_at": CLOCK})


def test_run_id_ignores_the_order_of_tickers_and_captures():
    spy, iwm = _capture(), _capture(ticker="IWM")

    header = _header([spy, iwm], tickers=("SPY", "IWM"))

    assert header["scope"]["tickers"] == ["IWM", "SPY"]
    assert [s["parameters"]["symbol"] for s in header["sources"]] == ["IWM", "SPY"]
    assert run_id_for(header) == run_id_for(
        _header([iwm, spy], tickers=("IWM", "SPY")))


def test_write_set_order_matches_spec():
    assert recovery.WRITE_SET == (
        "etf_options_snapshots", "gamma_levels_eod", "daily_vex",
        "options_daily_features", "etf_options_daily_greeks",
        "strat_features_1m", "strat_features_5m", "strat_features_15m",
        "strat_features_30m", "strat_features_60m", "strat_features_4h")


def test_fixture_sidecars_match():
    assert sorted(p.stem for p in FIXTURES.glob("*.json")) == list(FIXTURE_NAMES)
    for name in FIXTURE_NAMES:
        sha, captured_at = (FIXTURES / f"{name}.sha256").read_text().splitlines()
        assert sha == hashlib.sha256(
            (FIXTURES / f"{name}.json").read_bytes()).hexdigest(), name
        assert captured_at == "2026-12-20T15:00:00.000000Z"


def test_fixtures_hold_the_shapes_their_names_say():
    def rows(name):
        data = json.loads((FIXTURES / f"{name}.json").read_bytes())["data"]
        assert 6 <= len(data) <= 10, name
        return data

    def keys(data):
        return [(r["type"], r["expiration"], r["strike"]) for r in data]

    for name in ("spy_2026-10-08_both", "iwm_2026-10-08_both"):
        data = rows(name)
        assert {r["type"] for r in data} == {"call", "put"}
        assert len(set(keys(data))) == len(data)
    assert {r["type"] for r in rows("spy_2026-10-08_calls_only")} == {"call"}
    dup = rows("spy_2026-10-08_dup_differing")
    assert "put" in {r["type"] for r in dup}
    clashing = [r for r in dup if keys(dup).count(keys([r])[0]) == 2]
    assert len(clashing) == 2
    assert clashing[0]["last"] != clashing[1]["last"]
    assert clashing[0]["open_interest"] != clashing[1]["open_interest"]


# ── validation ────────────────────────────────────────────────────────


def _fixture_capture(name, ticker="SPY"):
    return recovery.load_capture(FIXTURES / f"{name}.json", ticker, DAY)


def _records_capture(records, **extra):
    """A capture of a success body holding *records*."""
    return _capture(json.dumps({
        "endpoint": "Historical Options", "message": "success",
        "data": records, **extra}).encode())


def _fixture_records():
    return json.loads(
        (FIXTURES / "spy_2026-10-08_both.json").read_bytes())["data"]


def test_validate_captures_returns_one_normalised_frame_per_capture():
    spy, iwm = recovery.validate_captures([
        _fixture_capture("spy_2026-10-08_both"),
        _fixture_capture("iwm_2026-10-08_both", "IWM")])

    assert set(spy["ticker"]) == {"SPY"} and set(iwm["ticker"]) == {"IWM"}
    for frame in (spy, iwm):
        assert len(frame) == 8
        assert set(frame["option_type"]) == {"calls", "puts"}
        assert set(frame["snapshot_date"]) == {DAY}


@pytest.mark.parametrize("capture, reason, sides", [
    (lambda: _fixture_capture("spy_2026-10-08_calls_only"),
     "incomplete_chain", "calls_only"),
    (lambda: _fixture_capture("spy_2026-10-08_dup_differing"),
     "duplicate_contracts", None),
    (lambda: replace(_fixture_capture("spy_2026-10-08_both"),
                     body_sha256="0" * 64),
     "source_hash_mismatch", None),
], ids=["calls_only", "dup_differing", "tampered_hash"])
def test_validate_captures_refuses_each_negative_fixture(capture, reason, sides):
    with pytest.raises(recovery.Refusal) as refused:
        recovery.validate_captures([capture()])

    assert (refused.value.reason, refused.value.sides) == (reason, sides)


@pytest.mark.parametrize("body", [
    b'{"endpoint": "Historical Options", "message": "success", "data": []}',
    b'{"endpoint": "Historical Options", "message": "success"}',
    b'{"endpoint": "Historical Options", "message": "success", '
    b'"data": [{"symbol": "SPY", "date": "2026-10-08"}]}',
], ids=["empty_data", "no_data", "no_contract_fields"])
def test_validate_captures_refuses_a_chain_without_contracts(body):
    with pytest.raises(recovery.Refusal) as refused:
        recovery.validate_captures([_capture(body)])

    assert (refused.value.reason, refused.value.sides) == (
        "incomplete_chain", "empty")


def test_validate_captures_accepts_one_side_only_when_allowed():
    (calls,) = recovery.validate_captures(
        [_fixture_capture("spy_2026-10-08_calls_only")], allow_one_sided=True)
    (both,) = recovery.validate_captures(
        [_fixture_capture("spy_2026-10-08_both")], allow_one_sided=True)

    assert set(calls["option_type"]) == {"calls"}
    assert set(both["option_type"]) == {"calls", "puts"}


@pytest.mark.parametrize("capture, reason", [
    # No contract at all: there is no source strike to key a marker by.
    (lambda: _records_capture([]), "incomplete_chain"),
    (lambda: _fixture_capture("spy_2026-10-08_dup_differing"),
     "duplicate_contracts"),
], ids=["empty", "dup_differing"])
def test_allowing_one_side_keeps_the_other_refusals(capture, reason):
    with pytest.raises(recovery.Refusal) as refused:
        recovery.validate_captures([capture()], allow_one_sided=True)

    assert refused.value.reason == reason


@pytest.mark.parametrize("change", [
    {"symbol": "IWM"}, {"date": "2026-10-07"}, {"date": None}])
def test_validate_captures_refuses_records_of_another_chain(change):
    records = _fixture_records()
    records[3].update(change)

    with pytest.raises(recovery.Refusal) as refused:
        recovery.validate_captures([_records_capture(records)])

    assert refused.value.reason == "capture_identity_mismatch"


@pytest.mark.parametrize("change", [
    {"strike": "bad"}, {"type": "weird"}, {"expiration": None},
    {"open_interest": "junk"}, {"last": "junk"},
], ids=["strike", "type", "expiration", "open_interest", "renamed_column"])
def test_validate_captures_refuses_values_normalisation_would_lose(change):
    records = _fixture_records()
    records[3].update(change)

    with pytest.raises(recovery.Refusal) as refused:
        recovery.validate_captures([_records_capture(records)])

    assert refused.value.reason == "lossy_normalisation"


@pytest.mark.parametrize("expiration", [
    "S3ntinel", "2026-13-01", "10/09/2026", "20261009", "2026-10-09T00:00:00",
    " ", 20261009])
def test_validate_captures_refuses_an_expiration_that_is_no_iso_date(expiration):
    records = _fixture_records()
    records[3]["expiration"] = expiration

    with pytest.raises(recovery.Refusal) as refused:
        recovery.validate_captures([_records_capture(records)])

    error = refused.value
    assert error.reason == "lossy_normalisation"
    assert error.__cause__ is None and error.__context__ is None


@pytest.mark.parametrize("data", [
    ["S3ntinel"], [None], [*_fixture_records(), 7], {"a": 1}, "S3ntinel", 7],
    ids=["text", "null", "one_number", "object", "string", "number"])
def test_validate_captures_refuses_data_that_is_no_list_of_records(data):
    with pytest.raises(recovery.Refusal) as refused:
        recovery.validate_captures([_records_capture(data)])

    assert refused.value.reason == "vendor_refusal"


@pytest.mark.parametrize("field", ["contractID", "expiration"])
def test_validate_captures_refuses_text_that_has_no_utf8_form(field):
    records = _fixture_records()
    records[3][field] += "\ud800"

    with pytest.raises(recovery.Refusal) as refused:
        recovery.validate_captures([_records_capture(records)])

    error = refused.value
    assert error.reason == "lossy_normalisation"
    # An encoding error holds the whole text it could not encode.
    assert error.__cause__ is None and error.__context__ is None


def test_validate_captures_refuses_a_column_of_junk():
    records = [{**r, "open_interest": "junk"} for r in _fixture_records()]

    with pytest.raises(recovery.Refusal) as refused:
        recovery.validate_captures([_records_capture(records)])

    assert refused.value.reason == "lossy_normalisation"


@pytest.mark.parametrize("missing", ["", " ", None])
def test_validate_captures_keeps_a_value_the_vendor_left_empty_missing(missing):
    records = _fixture_records()
    records[3]["implied_volatility"] = missing

    (frame,) = recovery.validate_captures([_records_capture(records)])

    assert frame["implied_volatility"].isna().sum() == 1


def test_validate_captures_still_collapses_identical_records():
    records = _fixture_records()

    (frame,) = recovery.validate_captures([_records_capture(records + records[:1])])

    assert len(frame) == len(records)


def test_validate_captures_accepts_records_without_a_symbol():
    records = [{k: v for k, v in r.items() if k != "symbol"}
               for r in _fixture_records()]

    (frame,) = recovery.validate_captures([_records_capture(records)])

    assert len(frame) == 8


@pytest.mark.parametrize("rates", [
    (float("nan"), 0.0), (0.04, float("inf")), (0.9, 0.0), (0.04, -0.06)])
def test_validate_rates_refuses_non_finite_and_out_of_range(monkeypatch, rates):
    monkeypatch.setattr(recovery, "get_rate_and_yield", lambda day: rates)

    with pytest.raises(recovery.Refusal) as refused:
        recovery.validate_rates(DAY)

    assert refused.value.reason == "rate_out_of_range"


def test_validate_rates_returns_the_measured_pair(monkeypatch):
    monkeypatch.setattr(recovery, "get_rate_and_yield",
                        lambda day: {DAY: (0.0371, 0.012)}[day])

    assert recovery.validate_rates(DAY) == (0.0371, 0.012)


# ── write set ─────────────────────────────────────────────────────────


class FakeConnection:
    """Records each call that would end or close a transaction."""

    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        return lambda *args, **kwargs: self.calls.append(name)


@pytest.mark.parametrize("method", ["connect", "begin"])
def test_open_connection_engine_never_commits(method):
    conn = FakeConnection()
    engine = recovery.OpenConnectionEngine(conn)

    with getattr(engine, method)() as inner:
        assert inner is conn
    with pytest.raises(RuntimeError, match="builder failed"):
        with getattr(engine, method)():
            raise RuntimeError("builder failed")
    engine.dispose()

    assert conn.calls == []


def _table(name, *columns):
    return sqlalchemy.Table(
        name, sqlalchemy.MetaData(),
        *(sqlalchemy.Column(c, sqlalchemy.Text) for c in columns))


SCOPE = recovery.RunScope(("SPY", "IWM"), DAY, date(2026, 10, 9))


def _both_frames():
    return recovery.validate_captures([
        _fixture_capture("spy_2026-10-08_both"),
        _fixture_capture("iwm_2026-10-08_both", "IWM")])


@pytest.fixture
def stub_levels(monkeypatch):
    """One gamma level per chain and tables that hold every frame column."""
    monkeypatch.setattr(
        recovery, "_process_one_day",
        lambda ticker, day, rows: [{"ticker": ticker, "spot_estimate": 670.0}])
    monkeypatch.setitem(
        database._REFLECTED_TABLES, "etf_options_snapshots",
        _table("etf_options_snapshots", *_both_frames()[0].columns))
    monkeypatch.setitem(
        database._REFLECTED_TABLES, "gamma_levels_eod",
        _table("gamma_levels_eod", "ticker", "spot_estimate"))


def test_plan_write_set_order_and_tables(stub_levels):
    conn = FakeConnection()

    # The frames' order need not be the scope's.
    plan = recovery.plan_write_set(conn, SCOPE, _both_frames()[::-1], (0.04, 0.01))

    assert [tw.table for tw in plan] == list(recovery.WRITE_SET)
    assert conn.calls == []  # planning writes nothing
    for tw in plan:
        features = tw.table.startswith("strat_features_")
        assert ("bar_date = :d" if features else "snapshot_date = :d") in tw.scope_sql
        assert tw.scope_sql.endswith(f"ORDER BY {', '.join(tw.pk_cols)}")
        assert tw.scope_params == {
            "tickers": ["SPY", "IWM"],
            "d": SCOPE.dependent_date if features else SCOPE.source_date}


def test_plan_write_set_refuses_frames_that_are_not_the_scope(stub_levels):
    spy, iwm = _both_frames()
    other_day = iwm.assign(snapshot_date=date(2026, 10, 7))

    for frames in ([spy], [spy, spy], [spy, iwm, iwm], [spy, other_day]):
        with pytest.raises(recovery.Refusal) as refused:
            recovery.plan_write_set(FakeConnection(), SCOPE, frames, (0.04, 0.01))
        assert refused.value.reason == "scope_mismatch"


@pytest.mark.parametrize("source, dependent, accepted", [
    (DAY, date(2026, 10, 9), True),
    (DAY, date(2026, 10, 7), False),
    (DAY, DAY, False),
    (DAY, date(2026, 10, 10), False),  # a Saturday
    (DAY, date(2026, 10, 12), False),  # a session, but not the next one
    (date(2026, 11, 25), date(2026, 11, 27), True),  # over Thanksgiving
    (date(2026, 11, 25), date(2026, 11, 26), False),
])
def test_plan_write_set_bounds_the_dependent_date(
        stub_levels, source, dependent, accepted):
    """The features of the next session, and of no other, read the source
    date's context."""
    scope = replace(SCOPE, source_date=source, dependent_date=dependent)
    frames = [f.assign(snapshot_date=source) for f in _both_frames()]

    def plan():
        return recovery.plan_write_set(
            FakeConnection(), scope, frames, (0.04, 0.01))

    if accepted:
        assert len(plan()) == len(recovery.WRITE_SET)
    else:
        with pytest.raises(recovery.Refusal) as refused:
            plan()
        assert refused.value.reason == "scope_mismatch"


def test_plan_write_set_refuses_rates_that_fail_the_gate(stub_levels):
    with pytest.raises(recovery.Refusal) as refused:
        recovery.plan_write_set(
            FakeConnection(), SCOPE, _both_frames(), (float("nan"), 0.01))

    assert refused.value.reason == "rate_out_of_range"


def test_plan_write_set_refuses_a_chain_without_levels(stub_levels, monkeypatch):
    # The builder logs a failed summary and returns [].
    monkeypatch.setattr(recovery, "_process_one_day", lambda *args: [])

    with pytest.raises(recovery.Refusal) as refused:
        recovery.plan_write_set(
            FakeConnection(), SCOPE, _both_frames(), (0.04, 0.01))

    assert refused.value.reason == "no_gamma_levels"


def test_plan_write_set_refuses_an_unknown_column(stub_levels):
    spy, iwm = _both_frames()

    with pytest.raises(recovery.Refusal) as refused:
        recovery.plan_write_set(
            FakeConnection(), SCOPE, [spy, iwm.assign(surprise=1)], (0.04, 0.01))

    assert refused.value.reason == "unknown_column"


def test_checked_upsert_refuses_an_unknown_column_before_writing(monkeypatch):
    monkeypatch.setitem(database._REFLECTED_TABLES, "daily_vex",
                        _table("daily_vex", "ticker", "snapshot_date"))
    conn = FakeConnection()

    with pytest.raises(recovery.Refusal) as refused:
        recovery._upsert_known_columns(
            conn, pd.DataFrame({"ticker": ["SPY"], "vexx": [1.0]}), "daily_vex")

    assert refused.value.reason == "unknown_column"
    assert conn.calls == []


def test_marker_rows_carry_null_context_and_a_source_strike():
    frames = recovery.validate_captures(
        [_fixture_capture("spy_2026-10-08_calls_only")], allow_one_sided=True)

    (row,) = recovery.marker_rows("SPY", DAY, frames)

    # Every column the nightly builder writes is there, and none holds a 0.
    context = ("gex", "net_gamma", "score", "regime", "total_gex",
               "gamma_balance_price", "gamma_flip", "spot_estimate",
               "spot_method", "n_strikes_in_window")
    assert row == {
        "ticker": "SPY", "snapshot_date": DAY, "level_kind": "unavailable",
        "level_strike": 660.0, "tags": "unavailable_marker",
        **dict.fromkeys(context)}
    assert row["level_strike"] in set(frames[0]["strike"])


# ── the recovery run ──────────────────────────────────────────────────


class UntouchedEngine:
    """An engine that must not be asked for a connection."""

    def connect(self):
        raise AssertionError("the refusal must come before any connection")


@pytest.mark.parametrize("captures, reason", [
    (lambda: [_fixture_capture("spy_2026-10-08_calls_only")], "incomplete_chain"),
    (lambda: [_fixture_capture("spy_2026-10-08_dup_differing")],
     "duplicate_contracts"),
    (lambda: [replace(_fixture_capture("spy_2026-10-08_both"), body=b"{}")],
     "source_hash_mismatch"),
])
def test_run_recovery_refuses_bad_captures_before_connecting(captures, reason):
    captures = captures()

    with pytest.raises(recovery.Refusal) as refused:
        recovery.run_recovery(
            UntouchedEngine(), scope=replace(SCOPE, tickers=("SPY",)),
            captures=captures, header=_header(captures), commit=True)

    assert refused.value.reason == reason


def test_run_recovery_refuses_a_marker_for_a_complete_chain():
    """One complete chain is enough, whatever the scope's other tickers hold."""
    captures = [_fixture_capture("spy_2026-10-08_calls_only"),
                _fixture_capture("iwm_2026-10-08_both", "IWM")]

    with pytest.raises(recovery.Refusal) as refused:
        recovery.run_recovery(
            UntouchedEngine(), scope=SCOPE, captures=captures,
            header=_header(captures, SCOPE.tickers), commit=True,
            mark_unavailable=True)

    assert refused.value.reason == "marker_for_complete_chain"


def test_run_recovery_refuses_a_header_of_other_inputs():
    capture = _fixture_capture("spy_2026-10-08_both")
    header = _header([capture])

    for scope, captures in (
            (SCOPE, [capture]),
            (replace(SCOPE, tickers=("SPY",)),
             [replace(capture, captured_at=CLOCK + timedelta(minutes=1))])):
        with pytest.raises(recovery.Refusal) as refused:
            recovery.run_recovery(UntouchedEngine(), scope=scope,
                                  captures=captures, header=header, commit=True)
        assert refused.value.reason == "header_mismatch"


def test_scope_changed_error_is_a_refusal_naming_its_table():
    error = recovery.ScopeChangedError("daily_vex")

    assert isinstance(error, recovery.Refusal)
    assert (error.reason, error.table) == ("scope_changed", "daily_vex")


def test_every_table_of_the_write_set_names_its_model_rule():
    assert set(recovery.MODEL_RULES) == set(recovery.WRITE_SET)


def test_pre_write_archive_defaults_to_the_configured_bucket(monkeypatch):
    uploads = []
    monkeypatch.setattr(recovery, "upload_text_to_gcs",
                        lambda *args: uploads.append(args))
    monkeypatch.setenv("GCS_BUCKET", "bkt")
    recovery._archive_to_gcs("options-recovery/r/pre-write/daily_vex.json", "[]")
    assert uploads == [("bkt", "options-recovery/r/pre-write/daily_vex.json",
                        "[]", "application/json")]

    monkeypatch.delenv("GCS_BUCKET")
    with pytest.raises(KeyError):  # no guessed bucket for the only backup
        recovery._archive_to_gcs("p", "[]")


# ── manifest export ───────────────────────────────────────────────────


def _manifest_entries(run_id):
    """Entries out of the order the manifest hash is taken in."""
    return [{"run_id": run_id, "table_name": table, "pk_json": key,
             "disposition": "rewritten", "content_sha256_after": "f" * 64}
            for table, key in (("daily_vex", '[["ticker","SPY"]]'),
                               ("daily_vex", '[["ticker","IWM"]]'),
                               ("a_table", '[["ticker","SPY"]]'))]


def _export(upload, **changes):
    header = _header([_capture()])
    run_id = run_id_for(header)
    entries = _manifest_entries(run_id)
    arguments = {"run_id": run_id, "header": header, "entries": entries,
                 "ledger_manifest_sha256": manifest_sha256(entries), **changes}
    return recovery.export_manifest("bkt", upload=upload, **arguments)


def test_export_manifest_hash_equals_manifest_sha256():
    uploads = []

    def upload(bucket, blob_path, text, content_type):
        uploads.append((blob_path, content_type, text))
        return f"gs://{bucket}/{blob_path}"

    header = _header([_capture()])
    run_id = run_id_for(header)
    entries = _manifest_entries(run_id)
    url, digest = _export(upload)

    ((blob_path, content_type, text),) = uploads
    assert blob_path == f"options-recovery/{run_id}/manifest.json"
    assert (url, content_type) == (f"gs://bkt/{blob_path}", "application/json")
    assert digest == hashlib.sha256(text.encode("utf-8")).hexdigest()
    document = json.loads(text)
    assert document == {"run_header": header,
                        "entries": [entries[2], entries[1], entries[0]]}
    # The entries as uploaded hash to the ledger's value, as they stand.
    uploaded = json.dumps(document["entries"], sort_keys=True,
                          ensure_ascii=False, separators=(",", ":"))
    assert uploaded in text
    assert hashlib.sha256(uploaded.encode("utf-8")).hexdigest() == (
        manifest_sha256(entries))
    assert run_id_for(document["run_header"]) == run_id


def test_export_manifest_carries_the_pre_write_backup_hashes():
    texts = []
    backup = {"daily_vex": "a" * 64}

    _export(lambda bucket, path, text, kind: texts.append(text),
            pre_write_backup=backup)

    assert json.loads(texts[0])["pre_write_backup"] == backup


@pytest.mark.parametrize("changes, reason", [
    ({"ledger_manifest_sha256": "0" * 64}, "manifest_hash_mismatch"),
    ({"run_id": "0" * 64}, "header_mismatch"),
])
def test_export_manifest_refuses_what_the_ledger_does_not_hold(changes, reason):
    uploads = []

    with pytest.raises(recovery.Refusal) as refused:
        _export(lambda *args: uploads.append(args), **changes)

    assert (refused.value.reason, uploads) == (reason, [])


def test_export_manifest_upload_failure_raises():
    def upload(*args):
        raise OSError("bucket unavailable")

    with pytest.raises(OSError, match="bucket unavailable"):
        _export(upload)


# ── precondition and command line ─────────────────────────────────────

MERGE, OTHER = "1" * 40, "2" * 40
NEW_IMAGE = "us-docker.pkg.dev/p/r/i@sha256:" + "a" * 64
OLD_IMAGE = "us-docker.pkg.dev/p/r/i@sha256:" + "b" * 64
RUN_ID = "9" * 64


def _adapter(lane="briefing", **changes):
    values = {"lane": lane, "reader": lane, "pr": 7, "merge_sha": MERGE,
              "jobs": ("premarket-brief",)}
    return recovery.AdapterRecord(**{**values, **changes})


def _no_reader(lane, **changes):
    values = {"lane": lane, "no_reader": True, "evidence": "grep: no reader"}
    return recovery.AdapterRecord(**{**values, **changes})


def _lanes(*records):
    """*records*, and every other lane recorded as having no reader."""
    named = {record.lane for record in records}
    return [*records, *(_no_reader(lane) for lane in recovery.LANES
                        if lane not in named)]


def _contains(digest, sha):
    return (digest, sha) == (NEW_IMAGE, MERGE)


def test_adapter_lanes_are_the_five_reader_lanes():
    assert set(recovery.LANES) == {
        "options", "briefing", "insights", "signals", "strat"}


@pytest.mark.parametrize("adapters, deployed, running, named", [
    (_lanes()[1:], {}, {}, "lane options has no record"),
    ([*_lanes(), _no_reader("strat")], {}, {}, "lane strat has 2 records"),
    ([*_lanes(), _no_reader("charts")], {}, {}, "unknown lane charts"),
    (_lanes(_no_reader("signals", evidence="")), {}, {}, "no evidence"),
    (_lanes(_no_reader("signals", jobs=("x",))), {}, {}, "names a reader"),
    (_lanes(_adapter(merge_sha="")), {}, {}, "briefing"),
    (_lanes(_adapter(jobs=())), {}, {}, "briefing"),
    (_lanes(_adapter()), {}, {"premarket-brief": None}, "no deployed digest"),
    (_lanes(_adapter()), {"premarket-brief": OLD_IMAGE},
     {"premarket-brief": None}, "does not contain"),
    (_lanes(_adapter()), {"premarket-brief": "repo/i:latest"},
     {"premarket-brief": None}, "not pinned by digest"),
    (_lanes(_adapter()), {"premarket-brief": "repo/i@sha256:abc"},
     {"premarket-brief": None}, "not pinned by digest"),
    (_lanes(_adapter()), {"premarket-brief": NEW_IMAGE}, {},
     "no running-execution reading"),
    (_lanes(_adapter()), {"premarket-brief": NEW_IMAGE},
     {"premarket-brief": OLD_IMAGE}, "still running"),
    (_lanes(_adapter()), {"premarket-brief": NEW_IMAGE},
     {"premarket-brief": [NEW_IMAGE, OLD_IMAGE]}, "still running"),
    (_lanes(_adapter()), {"premarket-brief": NEW_IMAGE},
     {"premarket-brief": [NEW_IMAGE, "repo/i:latest"]}, "not pinned"),
])
def test_check_adapter_preconditions_reports_each_failure_kind(
        adapters, deployed, running, named):
    failures = recovery.check_adapter_preconditions(
        adapters, deployed, running, lambda image, sha: _contains(image, sha))

    assert len(failures) == 1
    assert named in failures[0]


def test_a_tag_is_refused_even_when_it_is_said_to_contain_the_commit():
    failures = recovery.check_adapter_preconditions(
        _lanes(_adapter()), {"premarket-brief": "repo/i:latest"},
        {"premarket-brief": None}, lambda image, sha: True)

    assert len(failures) == 1


@pytest.mark.parametrize("running", [None, NEW_IMAGE, [], [NEW_IMAGE] * 2])
def test_check_adapter_preconditions_empty_when_all_deployed(running):
    assert recovery.check_adapter_preconditions(
        _lanes(_adapter()), {"premarket-brief": NEW_IMAGE},
        {"premarket-brief": running}, _contains) == []


class _CliConnection:
    @contextlib.contextmanager
    def begin(self):
        yield


class _CliEngine:
    @contextlib.contextmanager
    def connect(self):
        yield _CliConnection()


def _result(*, committed, rows=None, manifest=(), **changes):
    return recovery.RecoveryResult(
        run_id=RUN_ID, committed=committed, manifest=list(manifest), **changes,
        partition_content_sha256={}, manifest_sha256="3" * 64,
        rows_written={"daily_vex": 2} if rows is None else rows,
        pre_write_backup={"daily_vex": "4" * 64})


def _report(ok=True):
    return recovery.VerifyReport(ok, ok, ok, ok, [], [], [], [])


@pytest.fixture
def cli(monkeypatch):
    """``main`` with every effect replaced; ``calls`` records their order."""
    calls = []
    state = SimpleNamespace(calls=calls, result=None, report=_report())

    def names():
        return [name for name, _ in calls]

    def record(name, value):
        def fake(*args, **kwargs):
            calls.append((name, {"args": args, **kwargs}))
            return value(*args, **kwargs)
        monkeypatch.setattr(recovery, name, fake)

    # Built before ``capture_historical_options``, which builds it, is replaced.
    made = {ticker: _capture(ticker=ticker) for ticker in ("IWM", "SPY")}
    record("capture_historical_options", lambda ticker, day, key: made[ticker])
    record("load_capture", lambda path, ticker, day: made[ticker])
    record("archive_capture", lambda *a, **k: "gs://b/x")
    record("get_engine", lambda: _CliEngine())
    record("validate_rates", lambda day: (0.04, 0.012))
    record("code_version",
           lambda: {"git_commit": "b" * 40, "git_dirty": False})
    record("upload_text_to_gcs", lambda bucket, path, *a: f"gs://{bucket}/{path}")
    record("run_recovery", lambda engine, **k: state.result
           or _result(committed=k["commit"]))
    record("export_manifest", lambda *a, **k: ("gs://b/m", "5" * 64))
    record("publish_revision", lambda engine, **k: CLOCK)
    record("hold_one_snapshot", lambda conn: True)
    record("verify_ledger_row", lambda conn, **k: state.report)
    record("_load_recorded_run", lambda conn, **k: ({"h": 1}, [], "3" * 64))
    record("_download_bytes", lambda bucket, path: path.encode())
    monkeypatch.setenv("AV_API_KEY", KEY)
    monkeypatch.setenv("GCS_BUCKET", "bucket")
    state.names = names
    return state


RUN_ARGS = ["--tickers", "SPY,IWM", "--source-date", "2026-10-08",
            "--dependent-date", "2026-10-09"]
COMMIT_ARGS = [*RUN_ARGS, "--commit", "--image-digest", "sha256:" + "c" * 64,
               "--spec-blob-oid", "a" * 40]
RECORDED_ARGS = ["--tickers", "SPY,IWM", "--source-date", "2026-10-08",
                 "--run-id", RUN_ID]
EFFECTS = {"capture_historical_options", "load_capture", "get_engine",
           "run_recovery", "export_manifest", "publish_revision"}


def _adapters_document():
    return [
        {"lane": "briefing", "reader": "brief", "pr": 7, "merge_sha": MERGE,
         "jobs": ["premarket-brief"]},
        *({"lane": lane, "no_reader": True, "evidence": "grep: no reader"}
          for lane in recovery.LANES if lane != "briefing")]


def _precondition_args(tmp_path, *, built_from=MERGE, running=None):
    adapters = tmp_path / "adapters.json"
    adapters.write_text(json.dumps(_adapters_document()))
    deployed = tmp_path / "deployed.json"
    deployed.write_text(json.dumps({
        "digests": {"premarket-brief": NEW_IMAGE},
        "running": {"premarket-brief": running},
        "digest_commits": {NEW_IMAGE.split("@")[1]: built_from}}))
    return ["--adapters", str(adapters), "--deployed", str(deployed)]


def test_main_dry_run_by_default(cli):
    assert recovery.main(RUN_ARGS) == 0

    (run,) = (kw for name, kw in cli.calls if name == "run_recovery")
    assert run["commit"] is False
    assert run["mark_unavailable"] is False
    assert [c.ticker for c in run["captures"]] == ["IWM", "SPY"]
    assert run["header"]["spec"]["path"] == recovery.SPEC_PATH
    assert not {"export_manifest", "publish_revision"} & set(cli.names())


@pytest.mark.parametrize("extra, identity", [
    ([], "dry run: image not stated"),
    (["--image-digest", "img@sha256:" + "c" * 64], "sha256:" + "c" * 64),
])
def test_main_dry_run_header_always_has_a_code_identity(cli, extra, identity):
    """``options_recovery_manifest.code_identity`` is NOT NULL, and a dry run
    inserts the manifest before it rolls back."""
    assert recovery.main([*RUN_ARGS, *extra]) == 0

    (run,) = (kw for name, kw in cli.calls if name == "run_recovery")
    assert run["header"]["code_identity"] == identity


def test_main_records_the_configuration_it_hashes(cli, caplog):
    with caplog.at_level(logging.INFO):
        assert recovery.main(RUN_ARGS) == 0

    (line,) = (r.getMessage() for r in caplog.records
               if r.getMessage().startswith("recovery: configuration "))
    document = line.removeprefix("recovery: configuration ")
    assert json.loads(document) == {
        "tickers": ["IWM", "SPY"], "source_date": "2026-10-08",
        "dependent_date": "2026-10-09", "mark_unavailable": False,
        "rates": {"r": 0.04, "q": 0.012,
                  "source": "lib.options_greeks.get_rate_and_yield"},
        "fixtures": {}}
    (run,) = (kw for name, kw in cli.calls if name == "run_recovery")
    assert run["header"]["configuration_sha256"] == hashlib.sha256(
        document.encode()).hexdigest()


def test_main_mark_unavailable_reads_no_rate(cli):
    assert recovery.main([*RUN_ARGS, "--mark-unavailable"]) == 0

    (run,) = (kw for name, kw in cli.calls if name == "run_recovery")
    assert run["mark_unavailable"] is True
    assert "validate_rates" not in cli.names()


def test_main_loads_fixtures_instead_of_capturing(cli):
    assert recovery.main([*RUN_ARGS, "--fixture", "SPY=/f/spy.json",
                          "--fixture", "IWM=/f/iwm.json"]) == 0

    assert cli.names().count("load_capture") == 2
    assert "capture_historical_options" not in cli.names()
    (run,) = (kw for name, kw in cli.calls if name == "run_recovery")
    assert sorted(run["header"]["fixtures"]) == ["IWM", "SPY"]


def test_main_commit_refuses_without_precondition_files(cli):
    assert recovery.main(COMMIT_ARGS) == 4

    assert not EFFECTS & set(cli.names())


@pytest.mark.parametrize("changes", [
    {"built_from": OTHER}, {"running": OLD_IMAGE}])
def test_main_commit_refuses_failed_precondition(cli, tmp_path, caplog, changes):
    args = [*COMMIT_ARGS, *_precondition_args(tmp_path, **changes)]

    assert recovery.main(args) == 4

    assert not EFFECTS & set(cli.names())
    assert "premarket-brief" in caplog.text


@pytest.mark.parametrize("content", [
    None, "not json", "{}", "[1]", '[{"lane": "strat", "no_reader": "yes"}]'])
def test_main_commit_refuses_unreadable_precondition_files(
        cli, tmp_path, content):
    args = [*COMMIT_ARGS, *_precondition_args(tmp_path)]
    adapters = tmp_path / "adapters.json"
    adapters.unlink() if content is None else adapters.write_text(content)

    assert recovery.main(args) == 4
    assert not EFFECTS & set(cli.names())


@pytest.mark.parametrize("built_from", [MERGE, [OTHER, MERGE]])
def test_main_commit_exports_publishes_then_verifies(cli, tmp_path, built_from):
    args = [*COMMIT_ARGS,
            *_precondition_args(tmp_path, built_from=built_from)]

    assert recovery.main(args) == 0

    order = [n for n in cli.names() if n in (
        "run_recovery", "export_manifest", "publish_revision",
        "hold_one_snapshot", "verify_ledger_row")]
    assert order == ["run_recovery", "export_manifest", "publish_revision",
                     "publish_revision", "hold_one_snapshot",
                     "verify_ledger_row", "hold_one_snapshot",
                     "verify_ledger_row"]
    (export,) = (kw for name, kw in cli.calls if name == "export_manifest")
    assert export["ledger_manifest_sha256"] == "3" * 64
    assert export["pre_write_backup"] == {"daily_vex": "4" * 64}


def test_main_noop_retry_exports_and_publishes_nothing(cli, tmp_path, caplog):
    cli.result = _result(committed=False, rows={})

    with caplog.at_level(logging.INFO):
        assert recovery.main(
            [*COMMIT_ARGS, *_precondition_args(tmp_path)]) == 0

    assert "no-op retry" in caplog.text
    assert not {"export_manifest", "publish_revision"} & set(cli.names())


@pytest.mark.parametrize("committing", [True, False])
def test_main_unpublished_retry_exits_5_and_names_publish_only(
        cli, tmp_path, caplog, committing):
    """The rows are recorded but hidden from every as-of reader."""
    cli.result = _result(committed=False, rows={}, awaiting_publication=True)
    args = ([*COMMIT_ARGS, *_precondition_args(tmp_path)] if committing
            else RUN_ARGS)

    assert recovery.main(args) == 5

    assert f"--publish-only --run-id {run_id_of(cli)}" in caplog.text
    assert not {"export_manifest", "publish_revision"} & set(cli.names())


_MARKER_MANIFEST = [
    {"table_name": "gamma_levels_eod", "disposition": "rewritten",
     "pk_json": '[["ticker","SPY"],["snapshot_date","2026-10-08"],'
                '["level_kind","unavailable"],["level_strike",660.0]]'},
    {"table_name": "daily_vex", "disposition": "no_op",
     "pk_json": '[["ticker","SPY"],["snapshot_date","2026-10-08"]]'}]


@pytest.mark.parametrize("mode", ["commit", "--publish-only"])
def test_main_marker_run_is_exported_and_verified_but_never_published(
        cli, tmp_path, monkeypatch, caplog, mode):
    cli.result = _result(committed=True, manifest=_MARKER_MANIFEST)
    monkeypatch.setattr(recovery, "_load_recorded_run",
                        lambda conn, **k: ({"h": 1}, _MARKER_MANIFEST, "3" * 64))
    args = ([*COMMIT_ARGS, *_precondition_args(tmp_path), "--mark-unavailable"]
            if mode == "commit" else [*RECORDED_ARGS, mode])

    with caplog.at_level(logging.INFO):
        assert recovery.main(args) == 0

    assert cli.names().count("export_manifest") == 1
    assert cli.names().count("verify_ledger_row") == 2
    assert "publish_revision" not in cli.names()
    assert "marker run" in caplog.text


def test_main_commit_refuses_an_unstamped_build(cli, tmp_path, monkeypatch):
    monkeypatch.setattr(recovery, "code_version",
                        lambda: {"git_commit": None, "git_dirty": None})

    assert recovery.main([*COMMIT_ARGS, *_precondition_args(tmp_path)]) == 3
    assert not EFFECTS & set(cli.names())


@pytest.mark.parametrize("error", [
    recovery.Refusal("vendor_refusal"),
    recovery.ScopeChangedError("daily_vex"),
    RateLookupError("no rate"),
    OSError("https://x/query?apikey=" + KEY),
])
def test_main_refusal_exits_3_before_write(cli, tmp_path, monkeypatch, caplog,
                                           error):
    def refuse(engine, **kwargs):
        raise error

    monkeypatch.setattr(recovery, "run_recovery", refuse)

    assert recovery.main([*COMMIT_ARGS, *_precondition_args(tmp_path)]) == 3

    assert not {"export_manifest", "publish_revision"} & set(cli.names())
    assert KEY not in caplog.text and "https://" not in caplog.text


def test_main_publish_only_runs_phase_two_only(cli):
    assert recovery.main([*RECORDED_ARGS, "--publish-only"]) == 0

    assert not {"capture_historical_options", "load_capture",
                "run_recovery"} & set(cli.names())
    assert cli.names().count("publish_revision") == 2
    assert cli.names().count("verify_ledger_row") == 2
    (export,) = (kw for name, kw in cli.calls if name == "export_manifest")
    assert export["pre_write_backup"] == {
        table: hashlib.sha256(
            f"options-recovery/{RUN_ID}/pre-write/{table}.json".encode()
        ).hexdigest() for table in recovery.WRITE_SET}


@pytest.mark.parametrize("failing", ["export_manifest", "publish_revision"])
def test_main_phase_two_failure_exits_5_and_names_publish_only(
        cli, tmp_path, monkeypatch, caplog, failing):
    def fail(*args, **kwargs):
        raise OSError("https://storage/x?apikey=" + KEY)

    monkeypatch.setattr(recovery, failing, fail)

    assert recovery.main([*COMMIT_ARGS, *_precondition_args(tmp_path)]) == 5

    assert f"--publish-only --run-id {run_id_of(cli)}" in caplog.text
    assert KEY not in caplog.text and "https://" not in caplog.text


def run_id_of(cli):
    (run,) = (kw for name, kw in cli.calls if name == "run_recovery")
    return run_id_for(run["header"])


@pytest.mark.parametrize("mode, code", [("commit", 5), ("--verify-only", 3)])
def test_main_failed_verification_is_not_success(cli, tmp_path, mode, code):
    cli.report = _report(ok=False)
    args = ([*COMMIT_ARGS, *_precondition_args(tmp_path)] if mode == "commit"
            else [*RECORDED_ARGS, mode])

    assert recovery.main(args) == code


def test_main_verify_only_writes_nothing(cli):
    assert recovery.main([*RECORDED_ARGS, "--verify-only"]) == 0

    assert not {"run_recovery", "export_manifest",
                "publish_revision"} & set(cli.names())


@pytest.mark.parametrize("argv", [
    [],
    RUN_ARGS[:-2],
    [*RUN_ARGS, "--commit", "--adapters", "a", "--deployed", "d"],
    [*RUN_ARGS, "--fixture", "SPY=/f/spy.json"],
    [*RUN_ARGS, "--fixture", "QQQ"],
    ["--tickers", "SPY", "--source-date", "2026-10-08", "--publish-only"],
    [*RECORDED_ARGS, "--publish-only", "--commit"],
    [*RECORDED_ARGS, "--publish-only", "--verify-only"],
])
def test_main_usage_errors_exit_2(cli, argv):
    assert recovery.main(argv) == 2
    assert not EFFECTS & set(cli.names())


def test_main_logs_no_key(cli, tmp_path, monkeypatch, caplog, capsys):
    with caplog.at_level(logging.DEBUG):
        assert recovery.main(
            [*COMMIT_ARGS, *_precondition_args(tmp_path)]) == 0
        monkeypatch.delenv("GCS_BUCKET")
        assert recovery.main(RUN_ARGS) == 2
    (first, *_) = (kw for name, kw in cli.calls
                   if name == "capture_historical_options")
    assert first["args"][2] == KEY

    shown = caplog.text + "".join(capsys.readouterr())
    assert KEY not in shown and "https://" not in shown


REAL_LOAD_CAPTURE = recovery.load_capture


def _bucket(monkeypatch, objects):
    """A fake ``_download_bytes`` over ``{(bucket, path): bytes}``."""
    read = []

    def download(bucket, path):
        read.append((bucket, path))
        return objects[bucket, path]

    monkeypatch.setattr(recovery, "_download_bytes", download)
    return read


def _fixture_objects(tickers=("SPY", "IWM")):
    objects = {}
    for ticker in tickers:
        stem = f"{ticker.lower()}_2026-10-08_both"
        for suffix in (".json", ".sha256"):
            objects["b", f"run/source/{stem}{suffix}"] = (
                FIXTURES / f"{stem}{suffix}").read_bytes()
    return objects


def test_load_capture_reads_a_gs_location_and_its_sidecar(monkeypatch):
    read = _bucket(monkeypatch, _fixture_objects(("SPY",)))

    capture = recovery.load_capture(
        "gs://b/run/source/spy_2026-10-08_both.json", "SPY", DAY)

    local = recovery.load_capture(
        FIXTURES / "spy_2026-10-08_both.json", "SPY", DAY)
    assert capture == local
    assert read == [("b", "run/source/spy_2026-10-08_both.json"),
                    ("b", "run/source/spy_2026-10-08_both.sha256")]


def test_main_reads_fixtures_from_gs(cli, monkeypatch):
    monkeypatch.setattr(recovery, "load_capture", REAL_LOAD_CAPTURE)
    _bucket(monkeypatch, _fixture_objects())
    args = list(RUN_ARGS)
    for ticker in ("SPY", "IWM"):
        args += ["--fixture", f"{ticker}=gs://b/run/source/"
                              f"{ticker.lower()}_2026-10-08_both.json"]

    assert recovery.main(args) == 0

    (run,) = (kw for name, kw in cli.calls if name == "run_recovery")
    assert [c.ticker for c in run["captures"]] == ["IWM", "SPY"]
    assert "capture_historical_options" not in cli.names()


def _gs_precondition_args(monkeypatch, *, running=None):
    deployed = {
        "digests": {"premarket-brief": NEW_IMAGE},
        "running": {"premarket-brief": running},
        "digest_commits": {NEW_IMAGE: MERGE}}
    _bucket(monkeypatch, {
        ("b", "pre/adapters.json"): json.dumps(_adapters_document()).encode(),
        ("b", "pre/deployed.json"): json.dumps(deployed).encode()})
    return ["--adapters", "gs://b/pre/adapters.json",
            "--deployed", "gs://b/pre/deployed.json"]


@pytest.mark.parametrize("running, code", [(None, 0), (OLD_IMAGE, 4)])
def test_main_reads_precondition_files_from_gs(cli, monkeypatch, running, code):
    args = [*COMMIT_ARGS,
            *_gs_precondition_args(monkeypatch, running=running)]

    assert recovery.main(args) == code


def test_main_commit_refuses_an_unreadable_gs_precondition_file(
        cli, monkeypatch, caplog):
    _bucket(monkeypatch, {})

    assert recovery.main([*COMMIT_ARGS, "--adapters", "gs://b/a",
                          "--deployed", "gs://b/d"]) == 4

    assert not EFFECTS & set(cli.names())
    assert "cannot be read (KeyError)" in caplog.text


def test_main_commit_refuses_a_dirty_build(cli, tmp_path, monkeypatch):
    monkeypatch.setattr(recovery, "code_version",
                        lambda: {"git_commit": "b" * 40, "git_dirty": True})

    assert recovery.main([*COMMIT_ARGS, *_precondition_args(tmp_path)]) == 4
    assert not EFFECTS & set(cli.names())


@pytest.mark.parametrize("argv", [
    ["--commit"],
    [*RUN_ARGS, "--commit"],
    [*RUN_ARGS, "--commit", "--adapters", "a.json"],
])
def test_main_missing_precondition_files_take_precedence(cli, argv):
    assert recovery.main(argv) == 4
    assert not EFFECTS & set(cli.names())


@pytest.mark.parametrize("built_from, shown", [
    (MERGE, "precondition holds"), (OTHER, "does not contain")])
def test_main_dry_run_rehearses_the_precondition(
        cli, tmp_path, caplog, built_from, shown):
    args = [*RUN_ARGS,
            *_precondition_args(tmp_path, built_from=built_from)]

    with caplog.at_level(logging.INFO):
        assert recovery.main(args) == 0

    assert shown in caplog.text
    assert "run_recovery" in cli.names()


def test_main_uploads_the_configuration_beside_the_captures(cli):
    assert recovery.main(RUN_ARGS) == 0

    (run,) = (kw for name, kw in cli.calls if name == "run_recovery")
    (upload,) = (kw["args"] for name, kw in cli.calls
                 if name == "upload_text_to_gcs")
    bucket, path, text, content_type = upload
    assert (bucket, content_type) == ("bucket", "application/json")
    assert path == (f"options-recovery/{run_id_for(run['header'])}"
                    "/configuration.json")
    assert hashlib.sha256(text.encode()).hexdigest() == (
        run["header"]["configuration_sha256"])
    assert cli.names().index("upload_text_to_gcs") < cli.names().index(
        "run_recovery")


def test_main_logs_the_manifest_object_path(cli, tmp_path, caplog):
    with caplog.at_level(logging.INFO):
        assert recovery.main(
            [*COMMIT_ARGS, *_precondition_args(tmp_path)]) == 0

    assert f"options-recovery/{run_id_of(cli)}/manifest.json" in caplog.text
    assert "gs://" not in caplog.text
