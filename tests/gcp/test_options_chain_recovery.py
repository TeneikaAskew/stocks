"""Capture, archive and run header of the bounded options recovery (FEAT-OPTION-001)."""
from __future__ import annotations

import hashlib
import json
import logging
import traceback
from datetime import date, datetime, timezone
from pathlib import Path

import pytest
import requests

from gcp import options_chain_recovery as recovery
from lib.options_revisions import run_id_for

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


def _header(captures):
    return recovery.build_run_header(
        spec_path="docs/superpowers/specs/spec.md",
        spec_blob_oid="a" * 40,
        module_path="gcp/options_chain_recovery.py",
        git_commit="b" * 40,
        image_digest="sha256:" + "c" * 64,
        configuration_sha256="d" * 64,
        scope=recovery.RunScope(("SPY",), DAY, date(2026, 10, 9)),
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


@pytest.mark.parametrize("record", ["{sha}\n", "{sha}\nyesterday\n"])
def test_load_capture_refuses_unreadable_sidecar(tmp_path, record):
    path = _copy_fixture(tmp_path)
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    path.with_suffix(".sha256").write_text(record.format(sha=sha))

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
