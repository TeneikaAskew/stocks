"""Bounded recovery of one-sided EOD option chains (FEAT-OPTION-001).

The capture half: one HISTORICAL_OPTIONS call per ticker and source date, the
response bytes archived with their hash and capture time, and the run header
that identifies a run by its inputs.

The write half: ``validate_captures`` turns the captures into chain frames or
refuses them, and ``plan_write_set`` lists one ``TableWrite`` per table of
``WRITE_SET``. Each writer runs the production builder's own computation on the
one connection it is given and leaves the transaction to that connection's
owner, so the write set persists or vanishes as a whole. A rewritten snapshot row
holds what the capture says and nothing else: a column the capture lacks becomes
NULL, so the ``*_computed`` sidecar Greeks of a rewritten partition are dropped
by design.

The run: ``run_recovery`` archives the rows it is about to replace, then
validates, writes and records the whole set in one transaction. Its ledger rows
stay unpublished until ``publish_revision``, called after that commit returned,
stamps them: only then may an as-of reader use the recovered rows.

The marker: with ``mark_unavailable`` the run is for a source date whose capture
holds one side only. It writes one valueless ``gamma_levels_eod`` row, so the
feature builders find the date without context instead of taking an older one,
and nothing else but the ledger. A marker run is never published, so an as-of
reader finds the partition unavailable. The next both-sided recovery deletes the
marker and supersedes its run, which its own manifest then names.

One partition, one run: a partition the ledger holds under another run id is a
``partition_already_recorded`` Refusal, as a second ledger row would hide it from
every as-of reader. Only marker runs may be superseded, and one that covers
several tickers only by a recovery of them all.

The accepted window: between the locked re-read of the scope and the write, a
row another session INSERTs in the scope is not detected. No row exists yet to be
locked, and the run records what it finds after its writes. Run it only while the
collectors and builders of the scope's tables are idle.

The evidence: ``export_manifest`` uploads a run's header and manifest, and
``verify_ledger_row`` checks a recorded partition from the database and the
archived bytes alone, whichever process ran it.

The command: ``main`` is a dry run unless ``--commit`` is given, and commits only
once ``check_adapter_preconditions`` accepts the operator's reading of what is
deployed. After the recovery transaction commits comes the publication step
(manifest export, then ``publish_revision``) and then the verification.

Runbook
-------
The deployment itself is a FEAT-DEPLOY-001 change; this module adds none. The
job it is to create:

- name ``options-chain-recovery``, command
  ``python -m gcp.options_chain_recovery``
- ``--memory 2Gi --cpu 1 --max-retries 0 --task-timeout 3600``: about 300
  statements per run were measured, which at 2 s per round trip is about 600 s
  plus compute, so the timeout keeps 4x headroom. A committed run is finished
  with ``--publish-only``, never by a retry.
- ``--service-account "${SA_EMAIL}"``, as the other jobs of ``gcp/deploy.sh``
- the secrets and environment of ``fetch-av-options-backfill``: DB_PASS,
  AV_API_KEY, ALPHA_VANTAGE_API_KEY, CLOUD_SQL_CONNECTION_NAME, DB_USER,
  DB_NAME, GCS_BUCKET
- no default arguments: every execution passes ``--args``, in the ``^|^`` form
  because the values hold ``=`` and commas

A dry run, which fetches the two chains, rehearses the precondition and rolls
back::

    IN=gs://<bucket>/options-recovery/inputs
    A="^|^--tickers=SPY,IWM|--source-date=2026-10-08"
    A="$A|--dependent-date=2026-10-09"
    A="$A|--adapters=$IN/adapters.json|--deployed=$IN/deployed.json"
    gcloud run jobs execute options-chain-recovery --region us-east1 --wait --args="$A"

It logs its run id and archives each capture and its sidecar under
``options-recovery/<run_id>/source/``. The commit reads those as fixtures, so
it writes the bytes the dry run validated::

    SRC=gs://<bucket>/options-recovery/<dry run id>/source
    A="$A|--fixture=SPY=$SRC/SPY_2026-10-08.json"
    A="$A|--fixture=IWM=$SRC/IWM_2026-10-08.json"
    A="$A|--commit|--image-digest=sha256:<64 hex>|--spec-blob-oid=<40 hex>"
    gcloud run jobs execute options-chain-recovery --region us-east1 --wait --args="$A"

``--adapters``, ``--deployed`` and each ``--fixture`` take a local path or a
``gs://`` object. ``--adapters`` holds one record per lane of ``LANES``::

    [{"lane": "briefing", "reader": "...", "pr": 1, "merge_sha": "<40 hex>",
      "jobs": ["premarket-brief"]},
     {"lane": "strat", "no_reader": true, "evidence": "<grep or document>"}]

``--deployed`` is the operator's reading of GCP. Images are pinned by digest,
``running`` holds null, an image or a list of images per job, and
``digest_commits`` the commit a build was made from, or the list of commits the
operator showed it to contain::

    {"digests": {"<job>": "<image>@sha256:<64 hex>"},
     "running": {"<job>": null},
     "digest_commits": {"sha256:<64 hex>": ["<40 hex>"]}}

Spec: docs/superpowers/specs/2026-11-05-feat-option-001-chain-collector-recovery.md
(Design 5, Design 10 and "Bounded operational recovery and capacity").

Every failure raises: a ``Refusal`` names why the run will not go on, and
anything else propagates (CLAUDE.md 3.7). No exception or log line carries
vendor text or a request URL, either of which can hold the API key.
"""
from __future__ import annotations

import argparse
import functools
import json
import logging
import math
import os
import re
import sys
import traceback
from collections import Counter
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime, timedelta
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Iterable, Iterator, Mapping, NamedTuple, Sequence

import pandas as pd
import requests
import sqlalchemy
from sqlalchemy.engine import Connection

from gcp.bar_recompute import code_version
from gcp.build_options_daily_greeks import upsert_daily_greeks
from gcp.database import _REFLECTED_TABLES, get_engine, upsert_dataframe_on
from gcp.fetchers.fetch_av_historical_options import (
    AV_BASE_URL,
    CollectorRefusal,
    IncompleteChainError,
    _normalize_av_response,
    database_sqlstate,
    refuse_differing_duplicates,
    require_both_sides,
)
from gcp.gcs_utils import _storage_client, upload_text_to_gcs
from gcp.research.p2_build_gamma_levels import (
    _chain_rows_to_options_list,
    _process_one_day,
)
from gcp.research.strat_engine.strat_data_builder import (
    TF_LIST,
    _add_context,
    _compute_terciles,
    _featurize_tf,
    _load_1m_bars,
    _load_gamma_levels,
    _load_vix_per_date,
)
from lib.api_client import request_failure_reason
from lib.eastern_time import as_utc_instant, next_session, utc_now
from lib.features.experimental.options_derived import build_materialized
from lib.features.flow_direction import compute_daily_greeks_frame
from lib.gamma import SIDES_CALLS_ONLY, SIDES_EMPTY, SIDES_PUTS_ONLY, total_vex
from lib.options_greeks import RateLookupError, get_rate_and_yield
from lib.options_revisions import (
    HASH_EXCLUDED_COLUMNS,
    canonical_json,
    content_hash_for_row,
    hold_one_snapshot,
    manifest_sha256,
    partition_content_sha256,
    pk_json,
    run_id_for,
    sha256_hex,
    typed_row,
)

log = logging.getLogger(__name__)

#: The specification and this module, as a run header records them.
SPEC_PATH = ("docs/superpowers/specs/"
             "2026-11-05-feat-option-001-chain-collector-recovery.md")
MODULE_PATH = "gcp/options_chain_recovery.py"

#: Exit codes of ``main``.
EXIT_OK, EXIT_USAGE, EXIT_REFUSED, EXIT_PRECONDITION, EXIT_AFTER_COMMIT = (
    0, 2, 3, 4, 5)

#: The ``code_identity`` of a dry run that was given no image digest. It is
#: rolled back with the rest; ``--commit`` requires the digest.
DRY_RUN_IDENTITY = "dry run: image not stated"

#: The reader lanes the adapter list has one record each for.
LANES = ("options", "briefing", "insights", "signals", "strat")

#: An image as a job pins it. A tag names no build.
_PINNED_IMAGE = re.compile(r"[^@]+@sha256:[0-9a-f]{64}")

#: Names of each list of a ``VerifyReport`` shown; the counts are complete.
_REPORTED_NAMES = 20

#: Every table a recovery writes, in the order it writes them (Design 8).
WRITE_SET = (
    "etf_options_snapshots",
    "gamma_levels_eod",
    "daily_vex",
    "options_daily_features",
    "etf_options_daily_greeks",
    *(f"strat_features_{label}" for label, _ in TF_LIST),
)

_DAILY_KEY = ("ticker", "snapshot_date")

#: The key each table's rows are matched and recorded by. For the snapshots it
#: is the unique constraint the writers upsert on, not the surrogate ``id``.
_KEY_COLS = {
    "etf_options_snapshots": (
        "ticker", "snapshot_ts", "option_type", "expiration", "strike"),
    "gamma_levels_eod": (*_DAILY_KEY, "level_kind", "level_strike"),
    "daily_vex": _DAILY_KEY,
    "options_daily_features": _DAILY_KEY,
    "etf_options_daily_greeks": _DAILY_KEY,
    **{f"strat_features_{label}": ("ticker", "ts") for label, _ in TF_LIST},
}

#: The function each table's rows are computed by, as the manifest records it.
MODEL_RULES = {
    "etf_options_snapshots": "fetch_av_historical_options._normalize_av_response",
    "gamma_levels_eod": "p2_build_gamma_levels._process_one_day",
    "daily_vex": "lib.gamma.total_vex",
    "options_daily_features": "options_derived.build_materialized",
    "etf_options_daily_greeks": "flow_direction.compute_daily_greeks_frame",
    **{f"strat_features_{label}": "strat_data_builder._add_context"
       for label, _ in TF_LIST},
}

#: The ``level_kind`` of an unavailable date marker. The nightly builder never
#: writes it, so a rebuild cannot overwrite a marker.
MARKER_LEVEL_KIND = "unavailable"

#: ``MODEL_RULES`` for a marker, which no builder computes.
MARKER_RULE = "options_chain_recovery.marker_rows"

#: The value columns of ``gamma_levels_eod``, all NULL in a marker.
_LEVEL_CONTEXT = (
    "gex", "net_gamma", "score", "regime", "total_gex", "gamma_balance_price",
    "gamma_flip", "spot_estimate", "spot_method", "n_strikes_in_window")

#: The stored rows a capture replaces. The date's REALTIME rows, and those of
#: another source, are not its own.
_EOD_PARTITION = ("ticker = ANY(:tickers) AND snapshot_date = :d "
                  "AND data_source = 'alphavantage' AND market_session = 'EOD'")

#: Rows per INSERT of the manifest, within the driver's bind limit.
_MANIFEST_CHUNK = 2000

#: A rate or yield outside this is a unit or feed error, not a measurement.
_RATE_BOUNDS = (-0.05, 0.25)

#: Indicator warm-up before the dependent date, as the nightly feature build.
_BAR_LOOKBACK = timedelta(days=45)


class Refusal(Exception):
    """The run will not go on; ``reason`` says why, with no vendor text.

    ``sides`` is the ``lib.gamma.SIDES_*`` value of an ``incomplete_chain``,
    ``sqlstate`` the code of a ``database_error`` when the server gave one.
    """

    def __init__(self, reason: str, *, sides: str | None = None,
                 sqlstate: str | None = None):
        super().__init__(
            reason if sqlstate is None else f"{reason} (SQLSTATE {sqlstate})")
        self.reason = reason
        self.sides = sides
        self.sqlstate = sqlstate


class ScopeChangedError(Refusal):
    """A row of the scope in ``table`` changed after it was validated."""

    def __init__(self, table: str):
        super().__init__("scope_changed")
        self.table = table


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


def _require_success(body: bytes, ticker: str, snapshot_date: date) -> dict:
    """The parsed body; refuse one that is not a successful response."""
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
    return data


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


def _gcs_object(location: str) -> tuple[str, str]:
    bucket, _, blob_path = location.removeprefix("gs://").partition("/")
    return bucket, blob_path


def _object_path(location: str) -> str:
    """How a log line names an input: its object path, without the bucket."""
    return _gcs_object(location)[1] if location.startswith("gs://") else location


def _read_input(location: str) -> bytes:
    """An operator's input: a ``gs://`` object or a local file."""
    if location.startswith("gs://"):
        return _download_bytes(*_gcs_object(location))
    return Path(location).read_bytes()


def load_capture(location: str | Path, ticker: str,
                 snapshot_date: date) -> SourceCapture:
    """A capture read back from *location* and its ``.sha256`` sidecar, each a
    local file or a ``gs://`` object.

    The sidecar holds the body's sha256, then ``captured_at`` as RFC 3339 with
    its offset: a time that does not say its zone is refused, not guessed.
    """
    body_location = str(location)
    name = body_location.rpartition("/")[2]
    sidecar = body_location.removesuffix(PurePosixPath(name).suffix) + ".sha256"
    try:
        body = _read_input(body_location)
        recorded_sha256, captured_text = (
            _read_input(sidecar).decode("utf-8").splitlines())
        captured_at = as_utc_instant(datetime.fromisoformat(captured_text))
    except (FileNotFoundError, ValueError):
        raise Refusal("sidecar_invalid") from None
    if sha256_hex(body) != recorded_sha256:
        raise Refusal("source_hash_mismatch")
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


def _header_inputs(scope: RunScope, captures: Sequence[SourceCapture]) -> dict:
    """The header's record of the scope and the captures."""
    inputs = {
        "scope": {
            "tickers": sorted(scope.tickers),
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
            for capture in sorted(
                captures, key=lambda c: (c.ticker, c.snapshot_date))
        ],
    }
    return json.loads(canonical_json(inputs))


def build_run_header(*, spec_path: str, spec_blob_oid: str, module_path: str,
                     git_commit: str, image_digest: str,
                     configuration_sha256: str, scope: RunScope,
                     captures: Sequence[SourceCapture],
                     fixtures: Mapping[str, str]) -> dict:
    """The inputs of a run, as the plain JSON that is stored and hashed.

    Tickers and captures are sorted, so their order does not make a new run.
    """
    header = {
        "spec": {"path": spec_path, "blob_oid": spec_blob_oid},
        "pipeline": {"module_path": module_path, "git_commit": git_commit},
        "code_identity": image_digest,
        "configuration_sha256": configuration_sha256,
        **_header_inputs(scope, captures),
        "fixtures": dict(fixtures),
    }
    return json.loads(canonical_json(header))


# ── validation ────────────────────────────────────────────────────────


def _has_utf8_form(value: Any) -> bool:
    """False for text the database cannot store, as with a lone surrogate."""
    try:
        if isinstance(value, str):
            value.encode("utf-8")
        return True
    except UnicodeEncodeError:
        return False


def _is_iso_date(value: Any) -> bool:
    try:
        return date.fromisoformat(value).isoformat() == value
    except (TypeError, ValueError):
        return False


def _require_lossless(raw: pd.DataFrame, frame: pd.DataFrame) -> None:
    """Refuse a frame that lost a record or a value the vendor did send, or
    that holds text the database cannot store or a date that is not one.

    Normalisation drops a record it cannot key and turns a number it cannot
    read into NaN. Only a value the vendor left empty may be missing.
    """
    if len(frame) != len(raw):
        raise Refusal("lossy_normalisation")
    sent = raw.rename(columns={"contractID": "contract_symbol",
                               "last": "last_price"})
    for col in sent.columns.intersection(frame.columns):
        given = sent[col].notna() & (sent[col].astype(str).str.strip() != "")
        if (given & frame[col].isna()).any():
            raise Refusal("lossy_normalisation")
        if not frame[col].map(_has_utf8_form).all():
            raise Refusal("lossy_normalisation")
    if not all(raw[col].map(_is_iso_date).all() for col in ("date", "expiration")):
        raise Refusal("lossy_normalisation")


def _one_sided(frame: pd.DataFrame) -> bool:
    """Whether the chain holds only calls or only puts."""
    try:
        require_both_sides(frame)
    except IncompleteChainError as exc:
        return exc.sides in (SIDES_CALLS_ONLY, SIDES_PUTS_ONLY)
    return False


def _chain_frame(capture: SourceCapture, *,
                 allow_one_sided: bool = False) -> pd.DataFrame:
    """One capture as the rows of ``etf_options_snapshots``."""
    if sha256_hex(capture.body) != capture.body_sha256:
        raise Refusal("source_hash_mismatch")
    records = _require_success(
        capture.body, capture.ticker, capture.snapshot_date).get("data")
    if not records:
        raise Refusal("incomplete_chain", sides=SIDES_EMPTY)
    if not (isinstance(records, list)
            and all(isinstance(record, dict) for record in records)):
        raise Refusal("vendor_refusal")
    day = capture.snapshot_date.isoformat()
    for record in records:
        if (record.get("symbol", capture.ticker) != capture.ticker
                or record.get("date") != day):
            raise Refusal("capture_identity_mismatch")
    raw = pd.DataFrame(records)
    if not {"type", "expiration", "strike"}.issubset(raw.columns):
        raise Refusal("incomplete_chain", sides=SIDES_EMPTY)
    frame = _normalize_av_response(raw, capture.ticker, day)
    _require_lossless(raw, frame)
    try:
        frame = refuse_differing_duplicates(
            frame, _KEY_COLS["etf_options_snapshots"])
        if not (allow_one_sided and _one_sided(frame)):
            require_both_sides(frame)
    except CollectorRefusal as exc:
        raise Refusal(exc.reason, sides=getattr(exc, "sides", None)) from exc
    return frame


def validate_captures(captures: Sequence[SourceCapture], *,
                      allow_one_sided: bool = False) -> list[pd.DataFrame]:
    """Each capture's chain, in the order given; any defect is a Refusal.

    With *allow_one_sided* a chain of only calls or only puts is no defect. One
    without any contract still is: it has no strike to key a marker by.
    """
    return [_chain_frame(capture, allow_one_sided=allow_one_sided)
            for capture in captures]


def _require_plausible_rates(rates: tuple[float, float]) -> None:
    low, high = _RATE_BOUNDS
    if not all(math.isfinite(rate) and low <= rate <= high for rate in rates):
        raise Refusal("rate_out_of_range")


def validate_rates(snapshot_date: date) -> tuple[float, float]:
    """The measured ``(risk_free_rate, dividend_yield)`` of the date.

    A date without a measured rate raises ``RateLookupError``.
    """
    rates = get_rate_and_yield(snapshot_date)
    _require_plausible_rates(rates)
    return rates


# ── write set ─────────────────────────────────────────────────────────


class OpenConnectionEngine:
    """An open Connection behind the engine calls the builders make.

    ``connect()`` and ``begin()`` both hand out the same connection and never
    close it, commit or roll back: the transaction stays its owner's.
    """

    def __init__(self, conn: Connection):
        self._conn = conn

    @contextmanager
    def connect(self) -> Iterator[Connection]:
        yield self._conn

    begin = connect

    def dispose(self) -> None:
        """Nothing to dispose of: the connection is the caller's."""


@dataclass(frozen=True)
class TableWrite:
    """One table's part of the recovery.

    ``scope_sql`` with ``scope_params`` selects the full rows of the scope's
    partition. ``writer`` writes them on an open connection and returns how
    many rows it wrote.
    """

    table: str
    pk_cols: tuple[str, ...]
    scope_sql: str
    scope_params: dict
    writer: Callable[[Connection], int]


def _reflected(conn: Connection, table: str) -> sqlalchemy.Table:
    """The table's definition, from the cache the upserts share."""
    if table not in _REFLECTED_TABLES:
        meta = sqlalchemy.MetaData()
        meta.reflect(bind=conn, only=[table])
        _REFLECTED_TABLES[table] = meta.tables[table]
    return _REFLECTED_TABLES[table]


def _sqltypes(conn: Connection, table: str) -> dict[str, str]:
    """The ``typed_row`` types of the table's columns."""
    return {c.name: str(c.type).upper() for c in _reflected(conn, table).columns}


def _require_known_columns(conn: Connection, frame: pd.DataFrame,
                           table: str) -> None:
    """Refuse a frame the upsert would silently drop a column of."""
    unknown = set(frame.columns) - set(_reflected(conn, table).columns.keys())
    if unknown:
        log.error("recovery: %s lacks %d column(s) of the computed rows",
                  table, len(unknown))
        raise Refusal("unknown_column")


def _upsert_known_columns(conn: Connection, frame: pd.DataFrame, table: str, *,
                          update_cols: list[str] | None = None) -> int:
    """Upsert the frame. An existing row takes *update_cols*, by default the
    frame's own columns; one the frame lacks takes its column default."""
    _require_known_columns(conn, frame, table)
    return upsert_dataframe_on(
        conn, frame, table, list(_KEY_COLS[table]), update_cols)


def _partition(table: str, scope: RunScope) -> tuple[str, dict]:
    """The condition that selects the scope's rows of the table, and its
    parameters."""
    params = {"tickers": list(scope.tickers), "d": scope.source_date}
    if table == "etf_options_snapshots":
        return _EOD_PARTITION, params
    if table.startswith("strat_features_"):
        return ("ticker = ANY(:tickers) AND bar_date = :d",
                {**params, "d": scope.dependent_date})
    return "ticker = ANY(:tickers) AND snapshot_date = :d", params


def _scope_select(table: str, scope: RunScope) -> tuple[str, dict]:
    """The query for the scope's rows of the table in key order, and its
    parameters."""
    condition, params = _partition(table, scope)
    return (f"SELECT * FROM {table} WHERE {condition} "
            f"ORDER BY {', '.join(_KEY_COLS[table])}"), params


def _frames_by_ticker(scope: RunScope,
                      frames: Sequence[pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """The frames in scope order; refuse any that are not exactly the scope,
    and a dependent date that is not the session after the source date: only
    that session's features read the source date's context."""
    if scope.dependent_date != next_session(scope.source_date):
        raise Refusal("scope_mismatch")
    chains = {(frame["ticker"].iloc[0], frame["snapshot_date"].iloc[0]): frame
              for frame in frames}
    wanted = [(ticker, scope.source_date) for ticker in scope.tickers]
    if len(frames) != len(wanted) or set(chains) != set(wanted):
        raise Refusal("scope_mismatch")
    return {ticker: chains[ticker, day] for ticker, day in wanted}


def _gamma_levels(ticker: str, day: date, chain: pd.DataFrame) -> pd.DataFrame:
    rows = _process_one_day(ticker, day, chain)
    if not rows:  # the builder's answer to a chain it could not summarise
        raise Refusal("no_gamma_levels")
    return pd.DataFrame(rows)


def _write_snapshots(conn: Connection, scope: RunScope,
                     chains: Mapping[str, pd.DataFrame]) -> int:
    """Make the stored EOD partition equal the capture: a contract the capture
    lacks is deleted, and a column it lacks is NULL."""
    table = "etf_options_snapshots"
    key = _KEY_COLS[table]
    sqltypes = _sqltypes(conn, table)
    captured = {_row_key(row, key, sqltypes)
                for chain in chains.values()
                for row in chain[list(key)].to_dict("records")}
    stored = conn.execute(
        sqlalchemy.text(
            f"SELECT id, {', '.join(key)} FROM {table} WHERE {_EOD_PARTITION}"),
        {"tickers": list(scope.tickers), "d": scope.source_date}).mappings()
    stale = [row["id"] for row in stored
             if _row_key(row, key, sqltypes) not in captured]
    if stale:
        conn.execute(sqlalchemy.text(f"DELETE FROM {table} WHERE id = ANY(:ids)"),
                     {"ids": stale})
    content = [column for column in sqltypes
               if column not in key and column not in HASH_EXCLUDED_COLUMNS]
    return sum(_upsert_known_columns(conn, chain, table, update_cols=content)
               for chain in chains.values())


def marker_rows(ticker: str, snapshot_date: date,
                frames: Sequence[pd.DataFrame]) -> list[dict]:
    """The ``gamma_levels_eod`` row that marks the date unavailable, keyed to
    the lowest strike of the ticker's *frames*. Every value is None, never 0."""
    return [{
        "ticker": ticker,
        "snapshot_date": snapshot_date,
        "level_kind": MARKER_LEVEL_KIND,
        "level_strike": min(float(frame["strike"].min()) for frame in frames),
        "tags": "unavailable_marker",
        **dict.fromkeys(_LEVEL_CONTEXT),
    }]


def _delete_markers(conn: Connection, scope: RunScope) -> None:
    condition, params = _partition("gamma_levels_eod", scope)
    conn.execute(
        sqlalchemy.text(f"DELETE FROM gamma_levels_eod WHERE {condition} "
                        "AND level_kind = :kind"),
        {**params, "kind": MARKER_LEVEL_KIND})


def _write_markers(conn: Connection, scope: RunScope,
                   chains: Mapping[str, pd.DataFrame]) -> int:
    """Mark the scope's partitions, an earlier marker replaced.

    A partition with any other level row is refused: the loaders take a date's
    context from whichever of its rows comes first, so a marker beside a level
    might not block the date.
    """
    _delete_markers(conn, scope)
    condition, params = _partition("gamma_levels_eod", scope)
    if conn.execute(
            sqlalchemy.text("SELECT EXISTS (SELECT 1 FROM gamma_levels_eod "
                            f"WHERE {condition})"), params).scalar_one():
        raise Refusal("marker_beside_levels")
    rows = [row for ticker, chain in chains.items()
            for row in marker_rows(ticker, scope.source_date, [chain])]
    return _upsert_known_columns(conn, pd.DataFrame(rows), "gamma_levels_eod")


def _write_gamma_levels(conn: Connection, scope: RunScope,
                        levels: Mapping[str, pd.DataFrame]) -> int:
    """Replace the builder's level rows: a level that moved is a new key, so
    an upsert alone would leave the old one behind.

    A marker goes first. The feature writers read these rows next, and would
    take the date's context from it if it were still there.
    """
    _delete_markers(conn, scope)
    written = 0
    for ticker, frame in levels.items():
        conn.execute(
            sqlalchemy.text(
                "DELETE FROM gamma_levels_eod "
                "WHERE ticker = :t AND snapshot_date = :d "
                "AND level_kind IN ('king','gate','gamma_balance')"),
            {"t": ticker, "d": scope.source_date})
        written += _upsert_known_columns(conn, frame, "gamma_levels_eod")
    return written


def _require_daily_rows(conn: Connection, scope: RunScope, table: str,
                        written: int) -> int:
    """*written*, if the writer wrote each ticker's one row of the date. A
    builder that found nothing to compute writes none and does not fail."""
    condition, params = _partition(table, scope)
    stored = conn.execute(
        sqlalchemy.text(f"SELECT ticker FROM {table} WHERE {condition}"),
        params).scalars().all()
    if written != len(scope.tickers) or sorted(stored) != sorted(scope.tickers):
        raise Refusal("daily_row_missing")
    return written


def _write_daily_vex(conn: Connection, scope: RunScope,
                     chains: Mapping[str, pd.DataFrame],
                     levels: Mapping[str, pd.DataFrame]) -> int:
    rows = []
    for ticker, chain in chains.items():
        spot = float(levels[ticker]["spot_estimate"].iloc[0])
        options = _chain_rows_to_options_list(
            chain[["option_type", "vega", "open_interest"]])
        rows.append({
            "ticker": ticker,
            "snapshot_date": scope.source_date,
            "total_vex": total_vex(options, spot),
            "spot_estimate": spot,
            "computed_at": utc_now(),
        })
    return _upsert_known_columns(conn, pd.DataFrame(rows), "daily_vex")


@contextmanager
def _source_in_key_order(conn: Connection, scope: RunScope) -> Iterator[None]:
    """Let the builders read the source partition in one order, always.

    They take the first of equally near deltas in the order the scan returns
    the rows: for the Greeks that contract's strike is the spot, so vanna and
    charm can change sign with the order alone. In key order the dry run and
    the commit compute the same rows. Until the block ends their unqualified
    ``etf_options_snapshots`` is a temporary copy stored in key order. After an
    exception the owner's rollback removes it.
    """
    key = ", ".join(_KEY_COLS["etf_options_snapshots"])
    conn.execute(sqlalchemy.text(
        "CREATE TEMPORARY TABLE ordered_source (LIKE etf_options_snapshots) "
        "ON COMMIT DROP"))
    conn.execute(
        sqlalchemy.text(
            "INSERT INTO ordered_source SELECT * FROM etf_options_snapshots "
            f"WHERE {_EOD_PARTITION} ORDER BY {key}"),
        {"tickers": list(scope.tickers), "d": scope.source_date})
    conn.execute(sqlalchemy.text(
        "ALTER TABLE ordered_source RENAME TO etf_options_snapshots"))
    yield
    conn.execute(sqlalchemy.text("DROP TABLE pg_temp.etf_options_snapshots"))


def _write_daily_features(conn: Connection, scope: RunScope) -> int:
    day = scope.source_date.isoformat()
    with _source_in_key_order(conn, scope):
        return sum(
            build_materialized(OpenConnectionEngine(conn), ticker, day, day)
            for ticker in scope.tickers)


def _write_daily_greeks(conn: Connection, scope: RunScope) -> int:
    """The Greeks as the nightly builder computes them, its own rate and yield
    included, so the date stays on one basis with its neighbours."""
    engine = OpenConnectionEngine(conn)
    day = scope.source_date.isoformat()
    written = 0
    with _source_in_key_order(conn, scope):
        for ticker in scope.tickers:
            frame = compute_daily_greeks_frame(engine, ticker, day, day)
            _require_known_columns(
                conn, frame.reset_index(), "etf_options_daily_greeks")
            written += upsert_daily_greeks(engine, ticker, frame)
    return written


class _FeatureInputs(NamedTuple):
    """What every timeframe of one ticker's features is computed from."""

    bars_1m: pd.DataFrame
    vix: pd.DataFrame
    gamma: pd.DataFrame
    vex: pd.DataFrame
    gex_terciles: tuple[float, float]
    vex_terciles: tuple[float, float]


def _load_feature_inputs(conn: Connection, ticker: str,
                         scope: RunScope) -> _FeatureInputs:
    """Read after the gamma and VEX writes, so the new rows are the context."""
    engine = OpenConnectionEngine(conn)
    bars_1m = _load_1m_bars(
        engine, ticker, (scope.dependent_date - _BAR_LOOKBACK).isoformat())
    if bars_1m.empty:
        raise Refusal("no_session_bars")
    vix = _load_vix_per_date(engine)
    # The builder's lookup needs the bar date's own row to reach the close
    # before it, and takes an older close when the source date's is absent.
    if vix["vix_close"].reindex(
            [scope.source_date, scope.dependent_date]).isna().any():
        raise Refusal("no_vix")
    gamma = _load_gamma_levels(engine, ticker)
    vex = pd.read_sql(
        sqlalchemy.text("SELECT snapshot_date, total_vex FROM daily_vex "
                        "WHERE ticker = :t"),
        conn, params={"t": ticker}).set_index("snapshot_date")
    gex_terciles = _compute_terciles(gamma["total_gex"])
    vex_terciles = _compute_terciles(vex["total_vex"])
    if any(map(math.isnan, (*gex_terciles, *vex_terciles))):
        # Too few dates to rank against; _add_context cannot bin without them.
        raise Refusal("insufficient_history")
    return _FeatureInputs(
        bars_1m=bars_1m, vix=vix, gamma=gamma, vex=vex,
        gex_terciles=gex_terciles, vex_terciles=vex_terciles)


def _write_features(conn: Connection, scope: RunScope, tf_label: str,
                    tf_arg: str | None,
                    load_inputs: Callable[[Connection, str, RunScope], _FeatureInputs]
                    ) -> int:
    """Make each ticker's stored session equal the recompute: a bar it does not
    produce is deleted, as its context would stay that of the old chain."""
    table = f"strat_features_{tf_label}"
    written = 0
    for ticker in scope.tickers:
        inputs = load_inputs(conn, ticker, scope)
        rows = _add_context(
            _featurize_tf(inputs.bars_1m, tf_label, tf_arg), ticker, inputs.vix,
            inputs.gamma, inputs.vex, inputs.gex_terciles, inputs.vex_terciles)
        rows = rows[rows["bar_date"] == scope.dependent_date].reset_index()
        if rows.empty:
            raise Refusal("no_session_bars")
        if rows["total_gex"].isna().any():
            raise Refusal("missing_gamma_context")
        rows["ticker"] = ticker
        rows["computed_at"] = utc_now()
        sqltypes = _sqltypes(conn, table)
        computed = [typed_row({"ts": ts}, sqltypes)["ts"] for ts in rows["ts"]]
        conn.execute(
            sqlalchemy.text(f"DELETE FROM {table} WHERE ticker = :t "
                            "AND bar_date = :d AND NOT ts = ANY(:computed)"),
            {"t": ticker, "d": scope.dependent_date, "computed": computed})
        written += _upsert_known_columns(conn, rows, table)
    return written


def plan_write_set(conn: Connection, scope: RunScope,
                   frames: Sequence[pd.DataFrame],
                   rates: tuple[float, float]) -> list[TableWrite]:
    """One ``TableWrite`` per table of ``WRITE_SET``, in that order.

    *frames* are ``validate_captures``' chains, one per ticker of the scope,
    and *rates* the source date's ``validate_rates``: a gate on the run, not an
    input of the Greeks, which keep the nightly basis. Planning writes nothing.
    The writers run in the order given, in one transaction: the later ones read
    what the earlier ones wrote.
    """
    _require_plausible_rates(rates)
    chains = _frames_by_ticker(scope, frames)
    levels = {ticker: _gamma_levels(ticker, scope.source_date, chain)
              for ticker, chain in chains.items()}
    for ticker in scope.tickers:
        _require_known_columns(conn, chains[ticker], "etf_options_snapshots")
        _require_known_columns(conn, levels[ticker], "gamma_levels_eod")

    # One read per ticker, shared by the timeframes.
    load_inputs = functools.cache(_load_feature_inputs)
    writers: dict[str, Callable[[Connection], int]] = {
        "etf_options_snapshots": lambda c: _write_snapshots(c, scope, chains),
        "gamma_levels_eod": lambda c: _write_gamma_levels(c, scope, levels),
        "daily_vex": lambda c: _require_daily_rows(
            c, scope, "daily_vex", _write_daily_vex(c, scope, chains, levels)),
        "options_daily_features": lambda c: _require_daily_rows(
            c, scope, "options_daily_features", _write_daily_features(c, scope)),
        "etf_options_daily_greeks": lambda c: _require_daily_rows(
            c, scope, "etf_options_daily_greeks", _write_daily_greeks(c, scope)),
        **{f"strat_features_{label}": functools.partial(
            _write_features, scope=scope, tf_label=label, tf_arg=arg,
            load_inputs=load_inputs) for label, arg in TF_LIST},
    }
    return _table_writes(scope, writers)


def plan_markers(scope: RunScope,
                 frames: Sequence[pd.DataFrame]) -> list[TableWrite]:
    """The write set of a run that only marks its partitions unavailable.

    Every table stays in the plan, so the manifest records its rows as
    ``no_op``; only the ``gamma_levels_eod`` writer writes. No rate is needed,
    as nothing is computed.
    """
    chains = _frames_by_ticker(scope, frames)
    writers: dict[str, Callable[[Connection], int]] = {
        **dict.fromkeys(WRITE_SET, lambda c: 0),
        "gamma_levels_eod": lambda c: _write_markers(c, scope, chains),
    }
    return _table_writes(scope, writers)


def _table_writes(scope: RunScope,
                  writers: Mapping[str, Callable[[Connection], int]]
                  ) -> list[TableWrite]:
    plan = []
    for table in WRITE_SET:
        scope_sql, params = _scope_select(table, scope)
        plan.append(TableWrite(
            table=table,
            pk_cols=_KEY_COLS[table],
            scope_sql=scope_sql,
            scope_params=params,
            writer=writers[table]))
    return plan


def _row_key(row: Mapping[str, Any], pk_cols: Sequence[str],
             sqltypes: Mapping[str, str]) -> str:
    return pk_json(typed_row({c: row[c] for c in pk_cols}, sqltypes), pk_cols)


def _scope_rows(conn: Connection, tw: TableWrite, *, lock: bool = False) -> list:
    """The partition's current rows in key order; *lock* holds them unchanged
    until the transaction ends."""
    sql = tw.scope_sql + (" FOR UPDATE" if lock else "")
    return list(conn.execute(sqlalchemy.text(sql), tw.scope_params).mappings())


def _row_hashes(conn: Connection, table: str,
                rows: Iterable[Mapping[str, Any]]) -> dict[str, str]:
    key, sqltypes = _KEY_COLS[table], _sqltypes(conn, table)
    return {_row_key(row, key, sqltypes): content_hash_for_row(row, key, sqltypes)
            for row in rows}


def scope_hashes(conn: Connection, tw: TableWrite) -> dict[str, str]:
    """The partition's current rows, as ``pk_json`` to content hash."""
    return _row_hashes(conn, tw.table, _scope_rows(conn, tw))


def scope_keys(conn: Connection, tw: TableWrite) -> set[str]:
    """The keys of the partition's current rows, as ``pk_json``."""
    return set(scope_hashes(conn, tw))


def unrelated_row_counts(conn: Connection, scope: RunScope) -> dict[str, int]:
    """Per table, the rows of the scope's tickers outside the scope."""
    counts = {}
    for table in WRITE_SET:
        condition, params = _partition(table, scope)
        # IS NOT TRUE: a row without a session or a source is outside too.
        counts[table] = conn.execute(
            sqlalchemy.text(f"SELECT count(*) FROM {table} "
                            f"WHERE ticker = ANY(:tickers) "
                            f"AND ({condition}) IS NOT TRUE"),
            params).scalar_one()
    return counts


# ── the recovery transaction ──────────────────────────────────────────


@dataclass(frozen=True)
class RecoveryResult:
    """What a run computed, and whether it was committed.

    ``partition_content_sha256`` maps each ticker to the hash of its own rows,
    the dependent session's included; ``manifest_sha256`` covers the run.
    ``rows_written`` is empty when the run was already recorded and its rows
    are still the stored ones. ``pre_write_backup`` maps each table to the
    sha256 of its archived rows, and is empty when the run was already
    recorded: the first invocation's backup stands. ``awaiting_publication`` is
    True for a recorded run with a ticker whose publication step has not run;
    never for a marker run, which has none.
    """

    run_id: str
    committed: bool
    manifest: list[dict]
    partition_content_sha256: dict[str, str]
    manifest_sha256: str
    rows_written: dict[str, int]
    pre_write_backup: dict[str, str]
    awaiting_publication: bool = False


#: Per table, ``pk_json`` to content hash.
_Hashes = Mapping[str, Mapping[str, str]]


class _Recorded(NamedTuple):
    """One ledger row of a recorded run."""

    partition_content_sha256: str
    manifest_sha256: str
    published_at: datetime | None


def _archive_to_gcs(blob_path: str, text: str) -> None:
    upload_text_to_gcs(os.environ["GCS_BUCKET"], blob_path, text,
                       "application/json")


def _rows_document(conn: Connection, tw: TableWrite, rows: list) -> bytes:
    """The whole rows, bookkeeping columns included, as canonical JSON."""
    sqltypes = _sqltypes(conn, tw.table)
    return canonical_json([typed_row(row, sqltypes) for row in rows])


def _recorded_revisions(conn: Connection, scope: RunScope,
                        run_id: str) -> dict[str, _Recorded]:
    """The ledger's record of this run, by ticker."""
    rows = conn.execute(
        sqlalchemy.text(
            "SELECT ticker, partition_content_sha256, manifest_sha256, "
            " published_at "
            "FROM options_partition_revisions WHERE ticker = ANY(:tickers) "
            "AND snapshot_date = :d AND run_id = :r"),
        {"tickers": list(scope.tickers), "d": scope.source_date, "r": run_id})
    return {ticker: _Recorded(*columns) for ticker, *columns in rows}


def _is_marker(entry: Mapping[str, Any]) -> bool:
    return (entry["table_name"] == "gamma_levels_eod"
            and _is_marker_key(entry["pk_json"]))


def _is_marker_manifest(entries: Iterable[Mapping[str, Any]]) -> bool:
    """Whether these are the entries of a run that only marked its partitions:
    it left a marker, and no other entry records a change.

    The rows a marker run found and kept are entries of it too, as ``no_op``.
    """
    marked = False
    for entry in entries:
        if _is_marker(entry):
            marked |= entry["disposition"] != "deleted"
        elif entry["disposition"] != "no_op":
            return False
    return marked


def _is_marker_run(conn: Connection, run_id: str) -> bool:
    """``_is_marker_manifest`` of a recorded run, read without the entries that
    cannot decide it: a run has thousands."""
    return _is_marker_manifest(conn.execute(
        sqlalchemy.text(
            "SELECT table_name, pk_json, disposition "
            "FROM options_recovery_manifest WHERE run_id = :r "
            "AND (disposition <> 'no_op' OR table_name = 'gamma_levels_eod')"),
        {"r": run_id}).mappings())


def _superseded_runs(conn: Connection, scope: RunScope, run_id: str,
                     mark_unavailable: bool) -> dict[str, list[str]]:
    """The marker runs a both-sided recovery replaces, by ticker.

    Any other run on a partition of the scope is a Refusal: with two ledger
    rows the partition would be hidden from every as-of reader for good.
    """
    others = conn.execute(
        sqlalchemy.text(
            "SELECT ticker, run_id, published_at "
            "FROM options_partition_revisions WHERE ticker = ANY(:tickers) "
            "AND snapshot_date = :d AND run_id <> :r ORDER BY ticker, run_id"),
        {"tickers": list(scope.tickers), "d": scope.source_date,
         "r": run_id}).all()
    runs = sorted({other.run_id for other in others})
    if others and (mark_unavailable
                   or any(other.published_at is not None for other in others)
                   or not all(_is_marker_run(conn, run) for run in runs)):
        raise Refusal("partition_already_recorded")
    if runs and conn.execute(
            sqlalchemy.text(
                "SELECT EXISTS (SELECT 1 FROM options_partition_revisions "
                "WHERE run_id = ANY(:runs) AND NOT ticker = ANY(:tickers))"),
            {"runs": runs, "tickers": list(scope.tickers)}).scalar_one():
        # Its other tickers' ledger rows hash the one manifest it has.
        raise Refusal("marker_run_spans_other_tickers")
    superseded: dict[str, list[str]] = {}
    for other in others:
        superseded.setdefault(other.ticker, []).append(other.run_id)
    return superseded


def _supersede(conn: Connection, manifest: Sequence[dict],
               superseded: Mapping[str, list[str]]) -> None:
    """Delete the superseded runs' ledger and manifest rows, and name them on
    this run's entry for the marker each ticker lost."""
    if not superseded:
        return
    recorded = set()
    for entry in manifest:
        ticker = _ticker_of(entry["pk_json"])
        if (ticker in superseded and _is_marker(entry)
                and entry["disposition"] == "deleted"):
            entry["source_identity"] = {
                **entry["source_identity"],
                "superseded_runs": superseded[ticker]}
            recorded.add(ticker)
    if recorded != set(superseded):
        raise Refusal("superseded_marker_missing")
    runs = sorted({run for own in superseded.values() for run in own})
    for table in ("options_recovery_manifest", "options_partition_revisions"):
        conn.execute(sqlalchemy.text(
            f"DELETE FROM {table} WHERE run_id = ANY(:runs)"), {"runs": runs})
    log.info("recovery: superseded marker run(s) %s", ", ".join(runs))


def _archive_pre_write(conn: Connection, scope: RunScope,
                       plan: Sequence[TableWrite], run_id: str,
                       archive: Callable[[str, str], object]) -> dict[str, str]:
    """Archive every partition's current rows; return each document's sha256.

    Nothing is archived for a run the ledger already holds: its rows are the
    recovered ones, and would replace the backup under the same path.
    """
    documents = {tw.table: _rows_document(conn, tw, _scope_rows(conn, tw))
                 for tw in plan}
    # Read after the rows: a run recorded in between is then seen here.
    recorded = _recorded_revisions(conn, scope, run_id)
    conn.rollback()  # ends the reads' transaction; nothing was written
    if recorded:
        return {}
    for table, document in documents.items():
        archive(f"options-recovery/{run_id}/pre-write/{table}.json",
                document.decode("utf-8"))
    return {table: sha256_hex(document) for table, document in documents.items()}


def _validate_scope(conn: Connection, plan: Sequence[TableWrite],
                    backup: Mapping[str, str]) -> dict[str, dict[str, str]]:
    """The content hashes before the run, of the very rows that were archived."""
    before = {}
    for tw in plan:
        rows = _scope_rows(conn, tw)
        if backup and sha256_hex(_rows_document(conn, tw, rows)) != backup[tw.table]:
            raise ScopeChangedError(tw.table)
        before[tw.table] = _row_hashes(conn, tw.table, rows)
    return before


def _ticker_of(key: str) -> str:
    return dict(json.loads(key))["ticker"]


def _is_marker_key(key: str) -> bool:
    return dict(json.loads(key)).get("level_kind") == MARKER_LEVEL_KIND


def _model_rule(table: str, key: str) -> str:
    if _is_marker_key(key):
        return MARKER_RULE
    return MODEL_RULES[table]


def _build_manifest(run_id: str, header: Mapping[str, Any],
                    before: _Hashes, after: _Hashes) -> list[dict]:
    """One entry per key that was or is stored, by table and key."""
    sources = {source["parameters"]["symbol"]: source
               for source in header["sources"]}
    pipeline = header["pipeline"]
    entries = []
    for table in sorted(after):
        for key in sorted({*before[table], *after[table]}):
            old, new = before[table].get(key), after[table].get(key)
            source = sources[_ticker_of(key)]
            entries.append({
                "run_id": run_id,
                "table_name": table,
                "pk_json": key,
                "disposition": ("deleted" if new is None
                                else "no_op" if new == old else "rewritten"),
                "content_sha256_before": old,
                "content_sha256_after": new,
                "source_identity": source,
                "pipeline": f"{pipeline['module_path']}@{pipeline['git_commit']}",
                "configuration_sha256": header["configuration_sha256"],
                "model_rule": _model_rule(table, key),
                "artifact_sha256": source["body_sha256"],
                "code_identity": header["code_identity"],
            })
    return entries


def _partition_sha256(scope: RunScope, hashes: _Hashes) -> dict[str, str]:
    """Each ticker's hash over its rows of every write-set table."""
    contents: dict[str, list[str]] = {ticker: [] for ticker in scope.tickers}
    for rows in hashes.values():
        for key, content in rows.items():
            contents[_ticker_of(key)].append(content)
    return {ticker: partition_content_sha256(c) for ticker, c in contents.items()}


def _manifest_order(entry: Mapping[str, Any]) -> tuple[str, str]:
    return entry["table_name"], entry["pk_json"]


def _stored_manifest(conn: Connection, run_id: str) -> list[dict]:
    """The run's manifest rows, in manifest order."""
    rows = conn.execute(
        sqlalchemy.text("SELECT * FROM options_recovery_manifest "
                        "WHERE run_id = :r"), {"r": run_id}).mappings()
    return sorted(map(dict, rows), key=_manifest_order)


def _verify_recorded_run(conn: Connection, scope: RunScope, run_id: str,
                         plan: Sequence[TableWrite],
                         recorded: Mapping[str, _Recorded],
                         backup: Mapping[str, str]) -> RecoveryResult:
    """The recorded run, if its rows are still exactly the stored ones.

    Nothing is recomputed: the features read bars and terciles past the
    scope's dates, so a rerun moves with later market data. A row that anyone
    changed since the run is refused, never written over.
    """
    live = {tw.table: scope_hashes(conn, tw) for tw in plan}
    manifest = _stored_manifest(conn, run_id)
    kept: dict[str, dict[str, str]] = {tw.table: {} for tw in plan}
    for entry in manifest:
        if entry["disposition"] != "deleted":
            kept.setdefault(entry["table_name"], {})[entry["pk_json"]] = (
                entry["content_sha256_after"])
    partitions, digest = _partition_sha256(scope, live), manifest_sha256(manifest)
    if live != kept or {ticker: row[:2] for ticker, row in recorded.items()} != {
            ticker: (partition, digest) for ticker, partition in partitions.items()}:
        raise Refusal("content_changed_on_retry")
    return RecoveryResult(
        run_id=run_id, committed=False, manifest=manifest,
        partition_content_sha256=partitions, manifest_sha256=digest,
        rows_written={}, pre_write_backup=dict(backup),
        awaiting_publication=(
            any(row.published_at is None for row in recorded.values())
            and not _is_marker_manifest(manifest)))


def _record_run(conn: Connection, scope: RunScope,
                captures: Sequence[SourceCapture], header: Mapping[str, Any],
                result: RecoveryResult, computed_at: datetime) -> None:
    """Insert the manifest and one unpublished ledger row per ticker."""
    manifest_table = _reflected(conn, "options_recovery_manifest")
    for start in range(0, len(result.manifest), _MANIFEST_CHUNK):
        # One multi-row statement: the driver runs an executemany row by row.
        conn.execute(manifest_table.insert().values(
            result.manifest[start:start + _MANIFEST_CHUNK]))
    conn.execute(_reflected(conn, "options_partition_revisions").insert().values([
        {
            "ticker": capture.ticker,
            "snapshot_date": scope.source_date,
            "run_id": result.run_id,
            "run_header": dict(header),
            "captured_at": capture.captured_at,
            "computed_at": computed_at,
            "published_at": None,
            "partition_content_sha256":
                result.partition_content_sha256[capture.ticker],
            "manifest_sha256": result.manifest_sha256,
        }
        for capture in captures]))


def _recover_in_transaction(conn: Connection, *, scope: RunScope,
                            captures: Sequence[SourceCapture],
                            header: Mapping[str, Any], run_id: str,
                            plan: Sequence[TableWrite],
                            backup: Mapping[str, str],
                            mark_unavailable: bool,
                            after_validate: Callable[[], None] | None,
                            computed_at: datetime) -> RecoveryResult:
    """Validate, write and record on the open transaction, which stays the
    caller's to end. ``committed`` is False in the result."""
    for ticker in sorted(scope.tickers):  # one order, so two runs cannot deadlock
        conn.execute(
            sqlalchemy.text("SELECT pg_advisory_xact_lock(hashtext(:k))"),
            {"k": f"options_recovery:{ticker}:{scope.source_date}"})
    superseded = _superseded_runs(conn, scope, run_id, mark_unavailable)
    recorded = _recorded_revisions(conn, scope, run_id)
    if recorded:
        return _verify_recorded_run(conn, scope, run_id, plan, recorded, backup)

    before = _validate_scope(conn, plan, backup)
    unrelated = unrelated_row_counts(conn, scope)
    if after_validate is not None:
        after_validate()
    for tw in plan:
        # READ COMMITTED: this sees what a competitor committed meanwhile.
        locked = _scope_rows(conn, tw, lock=True)
        if _row_hashes(conn, tw.table, locked) != before[tw.table]:
            raise ScopeChangedError(tw.table)

    rows_written = {tw.table: tw.writer(conn) for tw in plan}

    after = {tw.table: scope_hashes(conn, tw) for tw in plan}
    if unrelated_row_counts(conn, scope) != unrelated:
        raise Refusal("unrelated_rows_changed")
    manifest = _build_manifest(run_id, header, before, after)
    _supersede(conn, manifest, superseded)
    result = RecoveryResult(
        run_id=run_id,
        committed=False,
        manifest=manifest,
        partition_content_sha256=_partition_sha256(scope, after),
        manifest_sha256=manifest_sha256(manifest),
        rows_written=rows_written,
        pre_write_backup=dict(backup))
    _record_run(conn, scope, captures, header, result, computed_at)
    return result


def run_recovery(engine, *, scope: RunScope, captures: Sequence[SourceCapture],
                 header: Mapping[str, Any], commit: bool,
                 mark_unavailable: bool = False,
                 after_validate: Callable[[], None] | None = None,
                 archive: Callable[[str, str], object] = _archive_to_gcs,
                 clock: Callable[[], datetime] = utc_now) -> RecoveryResult:
    """Recover the scope in one transaction, or change nothing.

    The rows about to be replaced go to ``archive(blob_path, text)`` first.
    Without *commit* the same transaction runs and is rolled back. A run the
    ledger already holds writes nothing: while its rows are the stored ones it
    returns ``committed=False`` with no ``rows_written``, else it is a Refusal.
    So is a partition the ledger holds under another run id, dry run included,
    unless that run only marked it: a both-sided recovery supersedes it.
    *after_validate* runs between the validation and the writes.

    With *mark_unavailable* the captures are one-sided chains, and the run
    writes their dates' unavailable markers and the ledger, nothing else. A
    both-sided chain is then a Refusal: a marker must not shadow a usable one.

    A failed statement is a ``database_error`` Refusal, without the driver's
    text.
    """
    inputs = _header_inputs(scope, captures)
    if inputs != {name: header[name] for name in inputs}:
        raise Refusal("header_mismatch")
    run_id = run_id_for(header)
    if mark_unavailable:
        frames = validate_captures(captures, allow_one_sided=True)
        if not all(map(_one_sided, frames)):
            raise Refusal("marker_for_complete_chain")
    else:
        frames = validate_captures(captures)
        rates = validate_rates(scope.source_date)
    database_error = None
    try:
        with engine.connect() as conn:
            plan = (plan_markers(scope, frames) if mark_unavailable
                    else plan_write_set(conn, scope, frames, rates))
            backup = _archive_pre_write(conn, scope, plan, run_id, archive)
            transaction = conn.begin()
            try:
                result = _recover_in_transaction(
                    conn, scope=scope, captures=captures, header=header,
                    run_id=run_id, plan=plan, backup=backup,
                    mark_unavailable=mark_unavailable,
                    after_validate=after_validate,
                    computed_at=as_utc_instant(clock()))
                if commit and result.rows_written:
                    transaction.commit()
                    result = replace(result, committed=True)
            except UnicodeError:
                # The driver stopped inside a message, so neither a rollback
                # nor the pool can use this connection: closing it is what ends
                # the transaction on the server.
                conn.invalidate()
                raise
            finally:
                if transaction.is_active:
                    # cleanup — a dry run or a no-op ends here, and an original
                    # error has already propagated
                    transaction.rollback()
    except sqlalchemy.exc.StatementError as exc:
        # Its text and parameters can hold vendor values.
        database_error = Refusal("database_error", sqlstate=database_sqlstate(exc))
    except UnicodeError:  # holds the text the driver could not encode
        database_error = Refusal("database_error")
    if database_error is not None:
        # Raised here, not in the handler, so not even __context__ keeps it.
        raise database_error
    log.info("recovery: run %s committed=%s rows=%d", run_id, result.committed,
             sum(result.rows_written.values()))
    return result


def publish_revision(engine, *, ticker: str, snapshot_date: date,
                     run_id: str) -> datetime:
    """Publish one ticker's recorded revision; return its ``published_at``.

    Call it once ``run_recovery`` has returned: the stamp is the server's clock
    in a transaction of its own, so it is never before the recovery's commit.
    A published revision keeps its stamp, which a retry returns. Without a
    ledger row the step is a ``no_ledger_row`` Refusal. A marker run is a
    ``marker_run_not_publishable`` Refusal: unpublished is what hides its
    partition from the as-of readers.
    """
    key = "ticker = :t AND snapshot_date = :d AND run_id = :r"
    params = {"t": ticker, "d": snapshot_date, "r": run_id}
    with engine.begin() as conn:
        if _is_marker_run(conn, run_id):
            raise Refusal("marker_run_not_publishable")
        published = conn.execute(
            sqlalchemy.text(
                "UPDATE options_partition_revisions "
                f"SET published_at = clock_timestamp() WHERE {key} "
                "AND published_at IS NULL RETURNING published_at"),
            params).scalar_one_or_none()
        if published is None:
            published = conn.execute(
                sqlalchemy.text("SELECT published_at "
                                f"FROM options_partition_revisions WHERE {key}"),
                params).scalar_one_or_none()
    if published is None:
        raise Refusal("no_ledger_row")
    log.info("recovery: published %s %s run %s", ticker, snapshot_date, run_id)
    return as_utc_instant(published)


# ── manifest export and ledger verification ───────────────────────────


def export_manifest(bucket: str, run_id: str, header: Mapping[str, Any],
                    entries: Sequence[Mapping[str, Any]], *,
                    ledger_manifest_sha256: str,
                    pre_write_backup: Mapping[str, str] | None = None,
                    upload=upload_text_to_gcs) -> tuple[str, str]:
    """Upload the run's header and manifest as one canonical JSON document;
    return its ``gs://`` URL and the sha256 of the whole document.

    That sha256 identifies the uploaded file and is not in the ledger. What is
    compared with the ledger is ``manifest_sha256``, the hash of the entries
    alone, as they stand in the document. A difference, or a header that does
    not hash to the run id, is a Refusal before the upload. *pre_write_backup* is
    ``RecoveryResult.pre_write_backup``, left out of the document when empty.
    A failed upload raises.
    """
    if run_id_for(header) != run_id:
        raise Refusal("header_mismatch")
    content: dict[str, Any] = {
        "run_header": dict(header),
        "entries": [dict(e) for e in sorted(entries, key=_manifest_order)],
    }
    if pre_write_backup:
        content["pre_write_backup"] = dict(pre_write_backup)
    document = canonical_json(content)
    exported = canonical_json(json.loads(document)["entries"])
    if sha256_hex(exported) != ledger_manifest_sha256:
        raise Refusal("manifest_hash_mismatch")
    url = upload(bucket, f"options-recovery/{run_id}/manifest.json",
                 document.decode("utf-8"), "application/json")
    return url, sha256_hex(document)


@dataclass(frozen=True)
class VerifyReport:
    """What ``verify_ledger_row`` found. A flag is True only for what was
    checked and holds.

    - ``run_id_ok``: the ledger row exists, its header hashes to the run id and
      covers the partition.
    - ``manifest_ok``: the manifest and the ledger reproduce their own hashes,
      the run id included, and every entry has its ledger row. It says nothing
      about the rows stored now.
    - ``live_rows_match``: the rows stored now, in every table of the write set,
      are the recorded ones. A later writer makes it False.
    - ``source_rows_ok``: the recorded option snapshots are those of the
      archived bytes; for a one-sided archive, the recorded gamma levels are the
      marker of those bytes.

    The sorted lists name what is wrong by table and key or column, never by
    value. They read from the manifest's side:

    - ``missing``: a stored row or archived contract without a manifest entry;
      also an absent ledger row or archived body.
    - ``extra``: a manifest entry without a ledger row, without its archived
      contract, or without a stored row in a manifest that fails its hash.
    - ``live_missing``: an entry of an intact manifest whose row is no longer
      stored.
    - ``mismatched``: a row whose hash differs from the recorded one, a deleted
      key that is stored, and a ledger column or archived body that is wrong.
    """

    run_id_ok: bool
    manifest_ok: bool
    live_rows_match: bool
    source_rows_ok: bool
    missing: list[str]
    extra: list[str]
    live_missing: list[str]
    mismatched: list[str]


class _Findings:
    """The names found wrong so far; sets, as two checks can find one row."""

    def __init__(self) -> None:
        self.missing: set[str] = set()
        self.extra: set[str] = set()
        self.live_missing: set[str] = set()
        self.mismatched: set[str] = set()

    def compare(self, table: str, recorded: Mapping[str, str | None],
                actual: Mapping[str, str], *, unmatched: set[str]) -> bool:
        """Whether the recorded hashes, None for a deleted key, are the actual
        ones. Every difference is added, a recorded key that is not among the
        actual ones to *unmatched*."""
        differences = (
            (self.missing, {key for key in actual if key not in recorded}),
            (unmatched, {key for key, content in recorded.items()
                         if content is not None and key not in actual}),
            (self.mismatched, {key for key in actual if key in recorded
                               and recorded[key] != actual[key]}),
        )
        for names, keys in differences:
            names.update(f"{table} {key}" for key in keys)
        return not any(keys for _, keys in differences)

    def report(self, *, run_id_ok: bool, manifest_ok: bool,
               live_rows_match: bool, source_rows_ok: bool) -> VerifyReport:
        return VerifyReport(
            run_id_ok=run_id_ok, manifest_ok=manifest_ok,
            live_rows_match=live_rows_match, source_rows_ok=source_rows_ok,
            missing=sorted(self.missing), extra=sorted(self.extra),
            live_missing=sorted(self.live_missing),
            mismatched=sorted(self.mismatched))


def _recorded_ticker(entry: Mapping[str, Any]) -> str | None:
    """The ticker of the entry's key, None for text that is not a key."""
    try:
        return _ticker_of(entry["pk_json"])
    except (KeyError, TypeError, ValueError):
        return None


def _header_covers(header: Mapping[str, Any], run_id: str, ticker: str,
                   snapshot_date: date) -> bool:
    """Whether the stored header is the run's and has the partition in scope."""
    try:
        if run_id_for(header) != run_id:
            return False
    except (TypeError, ValueError):  # not a header, or one carrying outputs
        return False
    scope = header["scope"]
    return (ticker in scope["tickers"]
            and scope["source_date"] == snapshot_date.isoformat())


def _archived_hashes(conn: Connection, source: Mapping[str, Any], ticker: str,
                     snapshot_date: date, body: bytes
                     ) -> tuple[str, dict[str, str]]:
    """The table a run fills from the archived body alone, and its rows hashed
    as stored rows are: the snapshots, or the marker of a one-sided chain."""
    frame = _chain_frame(SourceCapture(
        ticker=ticker, snapshot_date=snapshot_date, endpoint=source["endpoint"],
        parameters=source["parameters"], body=body,
        body_sha256=source["body_sha256"],
        captured_at=datetime.fromisoformat(source["captured_at"])),
        allow_one_sided=True)
    if _one_sided(frame):
        table, rows = "gamma_levels_eod", marker_rows(
            ticker, snapshot_date, [frame])
    else:
        table, rows = "etf_options_snapshots", frame.to_dict("records")
    # A stored row has every column; the ones the run does not fill are NULL.
    unfilled = dict.fromkeys(_sqltypes(conn, table))
    return table, _row_hashes(conn, table, [{**unfilled, **row} for row in rows])


def verify_ledger_row(conn: Connection, *, ticker: str, snapshot_date: date,
                      run_id: str, archived_bodies: Mapping[str, bytes]
                      ) -> VerifyReport:
    """Check one recorded partition from the database and the archived bytes.

    *archived_bodies* maps the ticker to the body ``archive_capture`` stored.
    Nothing is written. Call it in one transaction that ``hold_one_snapshot``
    accepted when writers may be active. Without the run's own header the scope
    and the source are unknown, so neither the stored rows nor the archived
    bytes are looked at, and every flag is False.
    """
    found = _Findings()
    ledger_name = "options_partition_revisions " + canonical_json(
        [ticker, snapshot_date]).decode("utf-8")
    ledger = {row["ticker"]: row for row in conn.execute(
        sqlalchemy.text("SELECT * FROM options_partition_revisions "
                        "WHERE run_id = :r AND snapshot_date = :d"),
        {"r": run_id, "d": snapshot_date}).mappings()}
    manifest = _stored_manifest(conn, run_id)

    dangling = [e for e in manifest if _recorded_ticker(e) not in ledger]
    found.extra.update(f"{e['table_name']} {e['pk_json']}" for e in dangling)
    if ticker not in ledger:
        found.missing.add(ledger_name)
        return found.report(run_id_ok=False, manifest_ok=False,
                            live_rows_match=False, source_rows_ok=False)
    revision = ledger[ticker]

    # Per table the ticker's entries, a deleted key without a hash.
    recorded: dict[str, dict[str, str | None]] = {table: {} for table in WRITE_SET}
    for entry in manifest:
        if _recorded_ticker(entry) == ticker:
            recorded.setdefault(entry["table_name"], {})[entry["pk_json"]] = (
                None if entry["disposition"] == "deleted"
                else entry["content_sha256_after"])
    contents = [content for rows in recorded.values()
                for content in rows.values() if content is not None]

    wrong = []
    if manifest_sha256(manifest) != revision["manifest_sha256"]:
        wrong.append("manifest_sha256")
    if (not any(recorded.values()) or partition_content_sha256(contents)
            != revision["partition_content_sha256"]):
        wrong.append("partition_content_sha256")
        if revision["published_at"] is not None:
            wrong.append("published_at")  # published without its whole manifest
    found.mismatched.update(f"{ledger_name} {column}" for column in wrong)

    header = revision["run_header"]
    if not _header_covers(header, run_id, ticker, snapshot_date):
        found.mismatched.add(f"{ledger_name} run_header")
        return found.report(run_id_ok=False, manifest_ok=False,
                            live_rows_match=False, source_rows_ok=False)

    scope = RunScope((ticker,), snapshot_date,
                     date.fromisoformat(header["scope"]["dependent_date"]))
    # Only a manifest that still has its hash shows the key was the run's.
    unmatched = found.extra if "manifest_sha256" in wrong else found.live_missing
    live_rows_match = True
    for table, rows in recorded.items():
        live: dict[str, str] = {}
        if table in WRITE_SET:  # a run stores nothing anywhere else
            sql, params = _scope_select(table, scope)
            live = _row_hashes(conn, table, conn.execute(
                sqlalchemy.text(sql), params).mappings())
        if not found.compare(table, rows, live, unmatched=unmatched):
            live_rows_match = False

    (source,) = (s for s in header["sources"]
                 if s["parameters"]["symbol"] == ticker)
    body_name, source_rows_ok = f"archived body {ticker}", False
    if ticker not in archived_bodies:
        found.missing.add(body_name)
    elif sha256_hex(archived_bodies[ticker]) != source["body_sha256"]:
        found.mismatched.add(body_name)
    else:
        table, archived = _archived_hashes(
            conn, source, ticker, snapshot_date, archived_bodies[ticker])
        source_rows_ok = found.compare(
            table, recorded[table], archived, unmatched=found.extra)
    return found.report(
        run_id_ok=True, manifest_ok=not (dangling or wrong),
        live_rows_match=live_rows_match, source_rows_ok=source_rows_ok)


# ── adapter precondition ──────────────────────────────────────────────


@dataclass(frozen=True)
class AdapterRecord:
    """One lane's as-of reader adapter and the jobs and services that run it,
    or, with ``no_reader``, the evidence that the lane has no reader code."""

    lane: str
    reader: str = ""
    pr: int = 0
    merge_sha: str = ""
    jobs: tuple[str, ...] = ()
    no_reader: bool = False
    evidence: str = ""


def _lane_failures(adapters: Sequence[AdapterRecord]) -> list[str]:
    records = Counter(adapter.lane for adapter in adapters)
    return [
        *(f"lane {lane} has no record" for lane in LANES if not records[lane]),
        *(f"lane {lane} has {records[lane]} records" for lane in LANES
          if records[lane] > 1),
        *(f"unknown lane {lane}" for lane in records if lane not in LANES),
    ]


def check_adapter_preconditions(
        adapters: Sequence[AdapterRecord],
        deployed_digests: Mapping[str, str],
        running_executions: Mapping[str, str | Sequence[str] | None],
        digest_contains_commit: Callable[[str, str], bool]) -> list[str]:
    """One line per reason the recovery may not commit; empty when it may.

    *adapters* holds one record per lane of ``LANES``. *running_executions*
    maps each job to the image, or images, that running or pending executions
    of it use, or to None when there is none. A job without an entry in either
    mapping was not read, which is a failure, and so is an image that is not
    pinned by digest.
    """
    failures = _lane_failures(adapters)
    for adapter in adapters:
        if adapter.no_reader:
            if not adapter.evidence:
                failures.append(f"lane {adapter.lane}: no evidence that it has "
                                "no reader")
            if adapter.jobs or adapter.merge_sha:
                failures.append(f"lane {adapter.lane}: recorded without a "
                                "reader, yet names a reader's commit or jobs")
            continue
        name = f"adapter {adapter.lane} {adapter.reader} (#{adapter.pr})"
        if not adapter.merge_sha or not adapter.jobs:
            failures.append(f"{name} is absent: no merge commit or no job")
            continue
        for job in adapter.jobs:
            deployed = deployed_digests.get(job)
            if not deployed:
                failures.append(f"{name}: job {job} has no deployed digest")
            elif not _PINNED_IMAGE.fullmatch(str(deployed)):
                failures.append(f"{name}: job {job} deployed image is not "
                                "pinned by digest")
            elif not digest_contains_commit(deployed, adapter.merge_sha):
                failures.append(f"{name}: job {job} deployed digest does not "
                                f"contain {adapter.merge_sha}")
            if job not in running_executions:
                failures.append(
                    f"{name}: job {job} has no running-execution reading")
                continue
            running = running_executions[job]
            if running is None:
                continue
            for image in [running] if isinstance(running, str) else running:
                if not _PINNED_IMAGE.fullmatch(str(image)):
                    failures.append(f"{name}: job {job} has a running image "
                                    "that is not pinned by digest")
                elif not digest_contains_commit(image, adapter.merge_sha):
                    failures.append(f"{name}: job {job} has an execution still "
                                    "running a pre-adapter digest")
    return failures


def _adapter_record(entry: Mapping[str, Any]) -> AdapterRecord:
    no_reader = entry.get("no_reader", False)
    if not isinstance(no_reader, bool):
        raise ValueError("no_reader must be true or false")
    if not no_reader:
        # A lane with a reader states all four.
        for field in ("reader", "pr", "merge_sha", "jobs"):
            entry[field]
    return AdapterRecord(
        lane=str(entry["lane"]), reader=str(entry.get("reader") or ""),
        pr=int(entry.get("pr") or 0),
        merge_sha=str(entry.get("merge_sha") or ""),
        jobs=tuple(entry.get("jobs") or ()), no_reader=no_reader,
        evidence=str(entry.get("evidence") or ""))


def _precondition_failures(adapters_location: str | None,
                           deployed_location: str | None) -> list[str]:
    """``check_adapter_preconditions`` of the operator's two inputs.

    ``digest_commits`` maps an image digest to the git commit it was built
    from, or to the list of commits the operator showed that build to contain.
    """
    if adapters_location is None or deployed_location is None:
        return ["the check needs --adapters and --deployed"]
    reading = f"--adapters {_object_path(adapters_location)}"
    try:
        adapters = [_adapter_record(entry) for entry in
                    json.loads(_read_input(adapters_location))]
        reading = f"--deployed {_object_path(deployed_location)}"
        deployed = json.loads(_read_input(deployed_location))
        commits = {
            image.rpartition("@")[2]: (
                [built] if isinstance(built, str) else list(built))
            for image, built in deployed["digest_commits"].items()}
        digests, running = dict(deployed["digests"]), dict(deployed["running"])
        reading = "a value of --adapters or --deployed"
        return check_adapter_preconditions(
            adapters, digests, running,
            lambda image, sha: sha in commits.get(image.rpartition("@")[2], ()))
    except Exception as exc:  # any unreadable input fails the precondition
        return [f"{reading} cannot be read ({type(exc).__name__})"]


# ── command line ──────────────────────────────────────────────────────


def _tickers_argument(text: str) -> tuple[str, ...]:
    tickers = [ticker.strip().upper() for ticker in text.split(",")]
    if not all(tickers) or len(set(tickers)) != len(tickers):
        raise argparse.ArgumentTypeError("tickers must be distinct names")
    return tuple(sorted(tickers))


def _fixture_argument(text: str) -> tuple[str, str]:
    ticker, separator, path = text.partition("=")
    if not (ticker and separator and path):
        raise argparse.ArgumentTypeError("expected TICKER=PATH")
    return ticker.upper(), path


def _pattern_argument(pattern: str) -> Callable[[str], str]:
    def parse(text: str) -> str:
        match = re.fullmatch(pattern, text)
        if match is None:
            raise argparse.ArgumentTypeError(f"expected {pattern}")
        return match.group(1)
    return parse


def _parse_arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="gcp.options_chain_recovery", allow_abbrev=False,
        description="Bounded recovery of one-sided EOD option chains. A dry "
                    "run unless --commit is given.")
    parser.add_argument("--tickers", type=_tickers_argument,
                        help="Comma separated, e.g. SPY,IWM.")
    parser.add_argument("--source-date", type=date.fromisoformat)
    parser.add_argument("--dependent-date", type=date.fromisoformat)
    parser.add_argument("--fixture", action="append", default=[],
                        type=_fixture_argument, metavar="TICKER=PATH",
                        help="A stored capture, a local path or gs:// object, "
                             "one per ticker; without any the chains are "
                             "fetched from the vendor.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--commit", action="store_true",
                      help="Commit the recovery transaction, then publish.")
    mode.add_argument("--publish-only", action="store_true",
                      help="Run only the publication step of a committed run.")
    mode.add_argument("--verify-only", action="store_true",
                      help="Verify a recorded run; write nothing.")
    parser.add_argument("--run-id",
                        help="The recorded run, for the two -only modes.")
    parser.add_argument("--mark-unavailable", action="store_true",
                        help="Mark a one-sided source date as unavailable.")
    parser.add_argument("--adapters", metavar="FILE",
                        help="The reader adapters: a local path or gs://.")
    parser.add_argument("--deployed", metavar="FILE",
                        help="What is deployed: a local path or gs://.")
    parser.add_argument("--image-digest",
                        type=_pattern_argument(r"(?:.+@)?(sha256:[0-9a-f]{64})"),
                        help="This job's image digest; required with --commit.")
    parser.add_argument("--spec-blob-oid",
                        type=_pattern_argument(r"([0-9a-f]{40})"),
                        help="The specification's blob at the merge commit; "
                             "required with --commit.")
    parser.add_argument("--bucket", default=os.environ.get("GCS_BUCKET"))
    args = parser.parse_args(argv)

    if args.commit and not (args.adapters and args.deployed):
        return args  # ``main`` exits 4 for this, whatever else is missing
    missing = [flag for flag, value in (("--tickers", args.tickers),
                                        ("--source-date", args.source_date))
               if value is None]
    if missing:
        parser.error(f"required: {', '.join(missing)}")
    recorded = args.publish_only or args.verify_only
    if not args.bucket:
        parser.error("--bucket or GCS_BUCKET is required")
    if recorded:
        if not args.run_id:
            parser.error("--publish-only and --verify-only need --run-id")
        if args.fixture or args.mark_unavailable:
            parser.error("a recorded run takes no --fixture or "
                         "--mark-unavailable")
        return args
    if args.run_id:
        parser.error("--run-id belongs to --publish-only and --verify-only")
    if args.dependent_date is None:
        parser.error("--dependent-date is required")
    fixtures = sorted(ticker for ticker, _ in args.fixture)
    if fixtures and fixtures != list(args.tickers):
        parser.error("give one --fixture per ticker, or none")
    if args.commit and not (args.image_digest and args.spec_blob_oid):
        parser.error("--commit needs --image-digest and --spec-blob-oid")
    return args


def _log_failure(exc: BaseException) -> None:
    """The type and place of an unexpected error. Its message and the source
    lines are left out: either can hold a URL or vendor text."""
    places = " < ".join(
        f"{Path(frame.filename).name}:{frame.lineno}"
        for frame in reversed(traceback.extract_tb(exc.__traceback__)))
    log.error("recovery: failed: %s at %s", type(exc).__name__, places)


def _download_bytes(bucket: str, blob_path: str) -> bytes:
    """One stored object; a failed read raises."""
    return _storage_client().bucket(bucket).blob(blob_path).download_as_bytes()


def _source_prefix(run_id: str) -> str:
    return f"options-recovery/{run_id}/source"


def _load_recorded_run(conn: Connection, *, tickers: Sequence[str],
                       snapshot_date: date, run_id: str
                       ) -> tuple[dict, list[dict], str]:
    """The stored ``(header, manifest, manifest_sha256)`` of a committed run."""
    rows = {row.ticker: row for row in conn.execute(
        sqlalchemy.text(
            "SELECT ticker, run_header, manifest_sha256 "
            "FROM options_partition_revisions "
            "WHERE run_id = :r AND snapshot_date = :d"),
        {"r": run_id, "d": snapshot_date})}
    if not rows:
        raise Refusal("no_ledger_row")
    if set(rows) != set(tickers):
        raise Refusal("ticker_mismatch")
    row = rows[min(rows)]
    return row.run_header, _stored_manifest(conn, run_id), row.manifest_sha256


def _verify(engine, *, tickers: Sequence[str], snapshot_date: date,
            run_id: str, bodies: Mapping[str, bytes]) -> bool:
    """Log each ticker's ``VerifyReport``; True when every flag of all holds."""
    passed = True
    for ticker in tickers:
        with engine.connect() as conn:
            if not hold_one_snapshot(conn):
                raise Refusal("no_single_snapshot")
            with conn.begin():
                report = verify_ledger_row(
                    conn, ticker=ticker, snapshot_date=snapshot_date,
                    run_id=run_id, archived_bodies={ticker: bodies[ticker]})
        shown = {
            name: ({"count": len(value), "first": value[:_REPORTED_NAMES]}
                   if isinstance(value, list) else value)
            for name, value in asdict(report).items()}
        log.info("recovery: verification %s %s %s", ticker, snapshot_date,
                 canonical_json(shown).decode("utf-8"))
        passed &= all((report.run_id_ok, report.manifest_ok,
                       report.live_rows_match, report.source_rows_ok))
    return passed


def _publication_step(args: argparse.Namespace, engine, *, run_id: str,
                      header: Mapping[str, Any],
                      entries: Sequence[Mapping[str, Any]],
                      ledger_manifest_sha256: str,
                      pre_write_backup: Callable[[], Mapping[str, str]],
                      bodies: Callable[[], Mapping[str, bytes]]) -> int:
    """Export, publish and verify a committed run; a marker run is not
    published."""
    marker_run = _is_marker_manifest(entries)
    try:
        _, document_sha256 = export_manifest(
            args.bucket, run_id, header, entries,
            ledger_manifest_sha256=ledger_manifest_sha256,
            pre_write_backup=pre_write_backup())
        log.info("recovery: manifest options-recovery/%s/manifest.json sha256 "
                 "%s", run_id, document_sha256)
        if marker_run:
            log.info("recovery: marker run %s: nothing is published, so as-of "
                     "readers find its partitions unavailable", run_id)
        for ticker in () if marker_run else args.tickers:
            published_at = publish_revision(
                engine, ticker=ticker, snapshot_date=args.source_date,
                run_id=run_id)
            log.info("recovery: %s published_at %s", ticker,
                     published_at.isoformat())
    except Exception as exc:  # whatever it is, the rows are already committed
        _log_failure(exc)
        log.error("recovery: the recovery transaction of run %s is committed "
                  "but the publication step failed; run again with "
                  "--publish-only --run-id %s", run_id, run_id)
        return EXIT_AFTER_COMMIT
    try:
        passed = _verify(engine, tickers=args.tickers,
                         snapshot_date=args.source_date, run_id=run_id,
                         bodies=bodies())
    except Exception as exc:
        _log_failure(exc)
        passed = False
    if not passed:
        log.error("recovery: run %s is committed%s but its verification did "
                  "not pass; check with --verify-only --run-id %s", run_id,
                  "" if marker_run else " and published", run_id)
        return EXIT_AFTER_COMMIT
    return EXIT_OK


def _publish_recorded(args: argparse.Namespace) -> int:
    engine = get_engine()
    with engine.connect() as conn:
        header, entries, manifest_digest = _load_recorded_run(
            conn, tickers=args.tickers, snapshot_date=args.source_date,
            run_id=args.run_id)

    def backup() -> dict[str, str]:
        # The hashes the committing run reported, read back from its archive.
        return {table: sha256_hex(_download_bytes(
            args.bucket,
            f"options-recovery/{args.run_id}/pre-write/{table}.json"))
            for table in WRITE_SET}

    return _publication_step(
        args, engine, run_id=args.run_id, header=header, entries=entries,
        ledger_manifest_sha256=manifest_digest, pre_write_backup=backup,
        bodies=functools.partial(_archived_bodies, args))


def _archived_bodies(args: argparse.Namespace) -> dict[str, bytes]:
    return {ticker: _download_bytes(
        args.bucket, f"{_source_prefix(args.run_id)}/"
                     f"{ticker}_{args.source_date.isoformat()}.json")
        for ticker in args.tickers}


def _verify_recorded(args: argparse.Namespace) -> int:
    passed = _verify(get_engine(), tickers=args.tickers,
                     snapshot_date=args.source_date, run_id=args.run_id,
                     bodies=_archived_bodies(args))
    return EXIT_OK if passed else EXIT_REFUSED


def _captures(args: argparse.Namespace) -> list[SourceCapture]:
    if args.fixture:
        paths = dict(args.fixture)
        return [load_capture(paths[ticker], ticker, args.source_date)
                for ticker in args.tickers]
    api_key = (os.environ.get("AV_API_KEY")
               or os.environ.get("ALPHA_VANTAGE_API_KEY"))
    if not api_key:
        raise Refusal("api_key_missing")
    return [capture_historical_options(ticker, args.source_date, api_key)
            for ticker in args.tickers]


def _recover(args: argparse.Namespace) -> int:
    if args.commit or args.adapters or args.deployed:
        failures = _precondition_failures(args.adapters, args.deployed)
        label = "precondition" if args.commit else "precondition rehearsal"
        for failure in failures:
            log.log(logging.ERROR if args.commit else logging.WARNING,
                    "recovery: %s: %s", label, failure)
        if failures and args.commit:
            return EXIT_PRECONDITION
        if not failures:
            log.info("recovery: %s: the precondition holds", label)
    version = code_version()
    git_commit = version["git_commit"]
    if args.commit:
        if not git_commit:
            raise Refusal("no_build_stamp")
        if version["git_dirty"] is not False:
            log.error("recovery: precondition: this image was built from a "
                      "dirty tree, so its commit does not name its code")
            return EXIT_PRECONDITION

    captures = _captures(args)
    scope = RunScope(args.tickers, args.source_date, args.dependent_date)
    fixtures = ({c.ticker: c.body_sha256 for c in captures}
                if args.fixture else {})
    configuration = {
        "tickers": list(args.tickers),
        "source_date": args.source_date,
        "dependent_date": args.dependent_date,
        "mark_unavailable": args.mark_unavailable,
        "fixtures": fixtures,
    }
    if not args.mark_unavailable:
        r, q = validate_rates(args.source_date)
        configuration["rates"] = {
            "r": r, "q": q,
            "source": "lib.options_greeks.get_rate_and_yield"}
    document = canonical_json(configuration)
    log.info("recovery: configuration %s", document.decode("utf-8"))
    header = build_run_header(
        spec_path=SPEC_PATH, spec_blob_oid=args.spec_blob_oid,
        module_path=MODULE_PATH, git_commit=git_commit,
        image_digest=args.image_digest or DRY_RUN_IDENTITY,
        configuration_sha256=sha256_hex(document), scope=scope,
        captures=captures, fixtures=fixtures)
    run_id = run_id_for(header)
    log.info("recovery: run %s", run_id)
    # The log expires; this is what re-derives the header's hash of it.
    upload_text_to_gcs(args.bucket,
                       f"options-recovery/{run_id}/configuration.json",
                       document.decode("utf-8"), "application/json")
    for capture in captures:
        archive_capture(args.bucket, _source_prefix(run_id), capture,
                        upload=upload_text_to_gcs)

    engine = get_engine()
    try:
        result = run_recovery(
            engine, scope=scope, captures=captures, header=header,
            commit=args.commit, mark_unavailable=args.mark_unavailable,
            archive=lambda path, text: upload_text_to_gcs(
                args.bucket, path, text, "application/json"))
    except Exception:
        if args.commit:
            log.error("recovery: run %s failed. A failure of the commit itself "
                      "leaves its outcome unknown: if "
                      "options_partition_revisions holds this run id, use "
                      "--publish-only", run_id)
        raise
    log.info("recovery: result %s", canonical_json({
        "run_id": run_id, "committed": result.committed,
        "rows_written": result.rows_written,
        "partition_content_sha256": result.partition_content_sha256,
        "manifest_sha256": result.manifest_sha256,
        "pre_write_backup": result.pre_write_backup,
    }).decode("utf-8"))
    if not result.rows_written:
        log.info("recovery: no-op retry: run %s is already recorded; nothing "
                 "was written, exported or published", run_id)
        if result.awaiting_publication:
            log.error("recovery: the publication step of run %s did not finish; "
                      "run again with --publish-only --run-id %s", run_id, run_id)
            return EXIT_AFTER_COMMIT
        return EXIT_OK
    if not result.committed:
        log.info("recovery: dry run, rolled back")
        return EXIT_OK
    return _publication_step(
        args, engine, run_id=run_id, header=header, entries=result.manifest,
        ledger_manifest_sha256=result.manifest_sha256,
        pre_write_backup=lambda: result.pre_write_backup,
        bodies=lambda: {c.ticker: c.body for c in captures})


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command; return its exit code (``EXIT_*``)."""
    try:
        args = _parse_arguments(argv)
    except SystemExit as exc:  # argparse has printed why
        return exc.code
    if args.commit and not (args.adapters and args.deployed):
        log.error("recovery: precondition: --commit needs --adapters and "
                  "--deployed")
        return EXIT_PRECONDITION
    try:
        if args.publish_only:
            return _publish_recorded(args)
        if args.verify_only:
            return _verify_recorded(args)
        return _recover(args)
    except ScopeChangedError as exc:
        log.error("recovery: refused: %s in %s", exc, exc.table)
    except Refusal as exc:
        log.error("recovery: refused: %s", exc)
    except RateLookupError:
        log.error("recovery: refused: rate_unavailable")
    except Exception as exc:  # no traceback of ours may print a URL
        _log_failure(exc)
    return EXIT_REFUSED


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    sys.exit(main())
