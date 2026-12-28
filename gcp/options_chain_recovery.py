"""Bounded recovery of one-sided EOD option chains (FEAT-OPTION-001).

The capture half: one HISTORICAL_OPTIONS call per ticker and source date, the
response bytes archived with their hash and capture time, and the run header
that identifies a run by its inputs.

Spec: docs/superpowers/specs/2026-11-05-feat-option-001-chain-collector-recovery.md
(Design 5 and "Bounded operational recovery and capacity").

Every failure raises: a ``Refusal`` names why the run will not go on, and
anything else propagates (CLAUDE.md 3.7). No exception or log line carries
vendor text or a request URL, either of which can hold the API key.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Mapping, Sequence

import requests

from gcp.fetchers.fetch_av_historical_options import AV_BASE_URL
from gcp.gcs_utils import upload_text_to_gcs
from gcp.research.strat_engine.strat_data_builder import TF_LIST
from lib.api_client import request_failure_reason
from lib.eastern_time import as_utc_instant, localize_assuming_utc, utc_now
from lib.options_revisions import canonical_json, sha256_hex

log = logging.getLogger(__name__)

#: Every table a recovery writes, in the order it writes them (Design 8).
WRITE_SET = (
    "etf_options_snapshots",
    "gamma_levels_eod",
    "daily_vex",
    "options_daily_features",
    "etf_options_daily_greeks",
    *(f"strat_features_{label}" for label, _ in TF_LIST),
)


class Refusal(Exception):
    """The run will not go on; ``reason`` says why, with no vendor text."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class SourceCapture:
    """One vendor response as received. ``parameters`` holds no API key."""

    ticker: str
    snapshot_date: date
    endpoint: str
    parameters: dict
    body: bytes
    body_sha256: str
    captured_at: datetime


@dataclass(frozen=True)
class RunScope:
    tickers: tuple[str, ...]
    source_date: date
    dependent_date: date
    tables: tuple[str, ...] = WRITE_SET


# ── capture ───────────────────────────────────────────────────────────


def _request_parameters(ticker: str, snapshot_date: date) -> dict:
    """The query of one capture, without the key."""
    return {
        "function": "HISTORICAL_OPTIONS",
        "symbol": ticker,
        "date": snapshot_date.isoformat(),
        "datatype": "json",
    }


def _require_success(body: bytes, ticker: str, snapshot_date: date) -> None:
    """Refuse a body that is not a successful HISTORICAL_OPTIONS response."""
    try:
        data = json.loads(body)
    except ValueError:
        data = None
    if not (isinstance(data, dict)
            and data.get("message") == "success"
            and data.get("endpoint") == "Historical Options"):
        # No vendor text: it can echo the request, API key included.
        log.warning("recovery: vendor refusal for %s %s", ticker, snapshot_date)
        raise Refusal("vendor_refusal")


def _capture(ticker: str, snapshot_date: date, body: bytes,
             captured_at: datetime) -> SourceCapture:
    _require_success(body, ticker, snapshot_date)
    return SourceCapture(
        ticker=ticker,
        snapshot_date=snapshot_date,
        endpoint=AV_BASE_URL,
        parameters=_request_parameters(ticker, snapshot_date),
        body=body,
        body_sha256=sha256_hex(body),
        captured_at=captured_at,
    )


def capture_historical_options(ticker: str, snapshot_date: date, api_key: str, *,
                               http_get=requests.get,
                               clock=utc_now) -> SourceCapture:
    """Fetch one chain, once: there is no retry."""
    try:
        response = http_get(
            AV_BASE_URL,
            params={**_request_parameters(ticker, snapshot_date),
                    "apikey": api_key},
            timeout=60)
        response.raise_for_status()
        body = response.content
    except requests.RequestException as exc:
        # from None: the original's text holds the request URL.
        raise Refusal(request_failure_reason(exc)) from None
    return _capture(ticker, snapshot_date, body, clock())


def load_capture(path: Path, ticker: str, snapshot_date: date) -> SourceCapture:
    """A capture read back from *path* and its ``.sha256`` sidecar.

    The sidecar holds the body's sha256, then ``captured_at`` as RFC 3339.
    """
    body = path.read_bytes()
    try:
        recorded_sha256, captured_text = (
            path.with_suffix(".sha256").read_text().splitlines())
        captured_at = datetime.fromisoformat(captured_text)
    except ValueError:
        raise Refusal("sidecar_invalid") from None
    if sha256_hex(body) != recorded_sha256:
        raise Refusal("source_hash_mismatch")
    captured_at = (localize_assuming_utc(captured_at)
                   if captured_at.tzinfo is None
                   else as_utc_instant(captured_at))
    return _capture(ticker, snapshot_date, body, captured_at)


# ── archive ───────────────────────────────────────────────────────────


def archive_capture(bucket: str, run_prefix: str, capture: SourceCapture, *,
                    upload=upload_text_to_gcs) -> str:
    """Upload the body and its hash record; return the body's ``gs://`` URL.

    The pair is what ``load_capture`` reads. A failed upload raises.
    """
    stem = f"{run_prefix}/{capture.ticker}_{capture.snapshot_date.isoformat()}"
    url = upload(bucket, f"{stem}.json", capture.body.decode("utf-8"),
                 "application/json")
    captured_at = json.loads(canonical_json(capture.captured_at))
    upload(bucket, f"{stem}.sha256",
           f"{capture.body_sha256}\n{captured_at}\n", "text/plain")
    return url


# ── run header ────────────────────────────────────────────────────────


def build_run_header(*, spec_path: str, spec_blob_oid: str, module_path: str,
                     git_commit: str, image_digest: str,
                     configuration_sha256: str, scope: RunScope,
                     captures: Sequence[SourceCapture],
                     fixtures: Mapping[str, str]) -> dict:
    """The inputs of a run, as the plain JSON that is stored and hashed."""
    header = {
        "spec": {"path": spec_path, "blob_oid": spec_blob_oid},
        "pipeline": {"module_path": module_path, "git_commit": git_commit},
        "code_identity": image_digest,
        "configuration_sha256": configuration_sha256,
        "scope": {
            "tickers": list(scope.tickers),
            "source_date": scope.source_date,
            "dependent_date": scope.dependent_date,
            "tables": list(scope.tables),
        },
        "sources": [
            {
                "endpoint": capture.endpoint,
                "parameters": capture.parameters,
                "body_sha256": capture.body_sha256,
                "captured_at": capture.captured_at,
            }
            for capture in captures
        ],
        "fixtures": dict(fixtures),
    }
    return json.loads(canonical_json(header))
