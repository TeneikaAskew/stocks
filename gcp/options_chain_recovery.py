"""Bounded recovery of one-sided EOD option chains (FEAT-OPTION-001).

The capture half: one HISTORICAL_OPTIONS call per ticker and source date, the
response bytes archived with their hash and capture time, and the run header
that identifies a run by its inputs.

The write half: ``validate_captures`` turns the captures into chain frames or
refuses them, and ``plan_write_set`` lists one ``TableWrite`` per table of
``WRITE_SET``. Each writer runs the production builder's own computation on the
one connection it is given and leaves the transaction to that connection's
owner, so the write set persists or vanishes as a whole.

The run: ``run_recovery`` archives the rows it is about to replace, then
validates, writes and records the whole set in one transaction.

Spec: docs/superpowers/specs/2026-11-05-feat-option-001-chain-collector-recovery.md
(Design 5 and "Bounded operational recovery and capacity").

Every failure raises: a ``Refusal`` names why the run will not go on, and
anything else propagates (CLAUDE.md 3.7). No exception or log line carries
vendor text or a request URL, either of which can hold the API key.
"""
from __future__ import annotations

import functools
import json
import logging
import math
import os
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Iterator, Mapping, NamedTuple, Sequence

import pandas as pd
import requests
import sqlalchemy
from sqlalchemy.engine import Connection

from gcp.build_options_daily_greeks import upsert_daily_greeks
from gcp.database import _REFLECTED_TABLES, upsert_dataframe_on
from gcp.fetchers.fetch_av_historical_options import (
    AV_BASE_URL,
    CollectorRefusal,
    _normalize_av_response,
    refuse_differing_duplicates,
    require_both_sides,
)
from gcp.gcs_utils import upload_text_to_gcs
from gcp.research.p2_build_gamma_levels import (
    _chain_rows_to_options_list,
    _process_one_day,
)
from gcp.research.strat_engine.strat_data_builder import (
    PRIOR_SNAPSHOT_MAX_AGE,
    TF_LIST,
    _add_context,
    _compute_terciles,
    _featurize_tf,
    _load_1m_bars,
    _load_gamma_levels,
    _load_vix_per_date,
)
from lib.api_client import request_failure_reason
from lib.eastern_time import as_utc_instant, utc_now
from lib.features.experimental.options_derived import build_materialized
from lib.features.flow_direction import compute_daily_greeks_frame
from lib.gamma import SIDES_EMPTY, total_vex
from lib.options_greeks import get_rate_and_yield
from lib.options_revisions import (
    canonical_json,
    content_hash_for_row,
    manifest_sha256,
    partition_content_sha256,
    pk_json,
    run_id_for,
    sha256_hex,
    typed_row,
)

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

#: The stored rows a capture replaces: the date's REALTIME rows are not its own.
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

    ``sides`` is the ``lib.gamma.SIDES_*`` value of an ``incomplete_chain``.
    """

    def __init__(self, reason: str, *, sides: str | None = None):
        super().__init__(reason)
        self.reason = reason
        self.sides = sides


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


def load_capture(path: Path, ticker: str, snapshot_date: date) -> SourceCapture:
    """A capture read back from *path* and its ``.sha256`` sidecar.

    The sidecar holds the body's sha256, then ``captured_at`` as RFC 3339 with
    its offset: a time that does not say its zone is refused, not guessed.
    """
    try:
        body = path.read_bytes()
        recorded_sha256, captured_text = (
            path.with_suffix(".sha256").read_text().splitlines())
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


def _require_lossless(raw: pd.DataFrame, frame: pd.DataFrame) -> None:
    """Refuse a frame that lost a record or a value the vendor did send.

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


def _chain_frame(capture: SourceCapture) -> pd.DataFrame:
    """One capture as the rows of ``etf_options_snapshots``."""
    if sha256_hex(capture.body) != capture.body_sha256:
        raise Refusal("source_hash_mismatch")
    records = _require_success(
        capture.body, capture.ticker, capture.snapshot_date).get("data")
    if not records:
        raise Refusal("incomplete_chain", sides=SIDES_EMPTY)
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
        require_both_sides(frame)
    except CollectorRefusal as exc:
        raise Refusal(exc.reason, sides=getattr(exc, "sides", None)) from exc
    return frame


def validate_captures(captures: Sequence[SourceCapture]) -> list[pd.DataFrame]:
    """Each capture's chain, in the order given; any defect is a Refusal."""
    return [_chain_frame(capture) for capture in captures]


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


def _upsert_known_columns(conn: Connection, frame: pd.DataFrame,
                          table: str) -> int:
    _require_known_columns(conn, frame, table)
    return upsert_dataframe_on(conn, frame, table, list(_KEY_COLS[table]))


def _partition(table: str, scope: RunScope) -> tuple[str, date]:
    """The table's date column and the scope's date in it."""
    if table.startswith("strat_features_"):
        return "bar_date", scope.dependent_date
    return "snapshot_date", scope.source_date


def _frames_by_ticker(scope: RunScope,
                      frames: Sequence[pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """The frames in scope order; refuse any that are not exactly the scope,
    and a dependent date whose features would not read the source date."""
    gap = scope.dependent_date - scope.source_date
    if not timedelta(0) < gap <= PRIOR_SNAPSHOT_MAX_AGE:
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
    lacks is deleted."""
    table = "etf_options_snapshots"
    key = _KEY_COLS[table]
    sqltypes = _sqltypes(conn, table)
    captured = {_row_key(row, key, sqltypes)
                for chain in chains.values()
                for row in chain[list(key)].to_dict("records")}
    stored = conn.execute(
        sqlalchemy.text(
            f"SELECT id, {', '.join(key)} FROM {table} "
            f"WHERE {_EOD_PARTITION}"),
        {"tickers": list(scope.tickers), "d": scope.source_date}).mappings()
    stale = [row["id"] for row in stored
             if _row_key(row, key, sqltypes) not in captured]
    if stale:
        conn.execute(sqlalchemy.text(f"DELETE FROM {table} WHERE id = ANY(:ids)"),
                     {"ids": stale})
    return sum(_upsert_known_columns(conn, chain, table)
               for chain in chains.values())


def _write_gamma_levels(conn: Connection, scope: RunScope,
                        levels: Mapping[str, pd.DataFrame]) -> int:
    """Replace the builder's level rows: a level that moved is a new key, so
    an upsert alone would leave the old one behind."""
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

    They add floats up, and pick between equal deltas, in the order the scan
    returns the rows, which a rewrite of the same content changes: a retry
    would compute other values. Until the block ends their unqualified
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
    written = 0
    for ticker in scope.tickers:
        inputs = load_inputs(conn, ticker, scope)
        rows = _add_context(
            _featurize_tf(inputs.bars_1m, tf_label, tf_arg), ticker, inputs.vix,
            inputs.gamma, inputs.vex, inputs.gex_terciles, inputs.vex_terciles)
        rows = rows[rows["bar_date"] == scope.dependent_date].reset_index()
        if rows.empty:
            raise Refusal("no_session_bars")
        rows["ticker"] = ticker
        rows["computed_at"] = utc_now()
        written += _upsert_known_columns(conn, rows, f"strat_features_{tf_label}")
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
        "daily_vex": lambda c: _write_daily_vex(c, scope, chains, levels),
        "options_daily_features": lambda c: _write_daily_features(c, scope),
        "etf_options_daily_greeks": lambda c: _write_daily_greeks(c, scope),
        **{f"strat_features_{label}": functools.partial(
            _write_features, scope=scope, tf_label=label, tf_arg=arg,
            load_inputs=load_inputs) for label, arg in TF_LIST},
    }
    plan = []
    for table in WRITE_SET:
        date_col, day = _partition(table, scope)
        key = _KEY_COLS[table]
        plan.append(TableWrite(
            table=table,
            pk_cols=key,
            scope_sql=(f"SELECT * FROM {table} WHERE ticker = ANY(:tickers) "
                       f"AND {date_col} = :d ORDER BY {', '.join(key)}"),
            scope_params={"tickers": list(scope.tickers), "d": day},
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


def _row_hashes(conn: Connection, tw: TableWrite, rows: list) -> dict[str, str]:
    sqltypes = _sqltypes(conn, tw.table)
    return {_row_key(row, tw.pk_cols, sqltypes):
            content_hash_for_row(row, tw.pk_cols, sqltypes) for row in rows}


def scope_hashes(conn: Connection, tw: TableWrite) -> dict[str, str]:
    """The partition's current rows, as ``pk_json`` to content hash."""
    return _row_hashes(conn, tw, _scope_rows(conn, tw))


def scope_keys(conn: Connection, tw: TableWrite) -> set[str]:
    """The keys of the partition's current rows, as ``pk_json``."""
    return set(scope_hashes(conn, tw))


def unrelated_row_counts(conn: Connection, scope: RunScope) -> dict[str, int]:
    """Per table, the rows of the scope's tickers outside the scope's date."""
    counts = {}
    for table in WRITE_SET:
        date_col, day = _partition(table, scope)
        counts[table] = conn.execute(
            sqlalchemy.text(f"SELECT count(*) FROM {table} "
                            f"WHERE ticker = ANY(:tickers) AND {date_col} <> :d"),
            {"tickers": list(scope.tickers), "d": day}).scalar_one()
    return counts


# ── the recovery transaction ──────────────────────────────────────────


@dataclass(frozen=True)
class RecoveryResult:
    """What a run computed, and whether it was committed.

    ``rows_written`` is empty when the run was already recorded with this very
    content. ``pre_write_backup`` maps each table to the sha256 of its archived
    rows, and is empty when the run was already recorded: the first
    invocation's backup stands.
    """

    run_id: str
    committed: bool
    manifest: list[dict]
    partition_content_sha256: str
    manifest_sha256: str
    rows_written: dict[str, int]
    pre_write_backup: dict[str, str]


#: Per table, ``pk_json`` to content hash.
_Hashes = Mapping[str, Mapping[str, str]]


def _archive_to_gcs(blob_path: str, text: str) -> None:
    upload_text_to_gcs(os.environ["GCS_BUCKET"], blob_path, text,
                       "application/json")


def _rows_document(conn: Connection, tw: TableWrite, rows: list) -> bytes:
    """The whole rows, bookkeeping columns included, as canonical JSON."""
    sqltypes = _sqltypes(conn, tw.table)
    return canonical_json([typed_row(row, sqltypes) for row in rows])


def _recorded_revisions(conn: Connection, scope: RunScope,
                        run_id: str) -> dict[str, tuple[str, str]]:
    """The ledger's ``(partition, manifest)`` hashes of this run, by ticker."""
    rows = conn.execute(
        sqlalchemy.text(
            "SELECT ticker, partition_content_sha256, manifest_sha256 "
            "FROM options_partition_revisions WHERE ticker = ANY(:tickers) "
            "AND snapshot_date = :d AND run_id = :r"),
        {"tickers": list(scope.tickers), "d": scope.source_date, "r": run_id})
    return {ticker: (partition, manifest) for ticker, partition, manifest in rows}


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
        before[tw.table] = _row_hashes(conn, tw, rows)
    return before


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
            source = sources[dict(json.loads(key))["ticker"]]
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
                "model_rule": MODEL_RULES[table],
                "artifact_sha256": source["body_sha256"],
                "code_identity": header["code_identity"],
            })
    return entries


def _stored_manifest(conn: Connection, run_id: str) -> list[dict]:
    return [dict(row) for row in conn.execute(
        sqlalchemy.text("SELECT * FROM options_recovery_manifest "
                        "WHERE run_id = :r"), {"r": run_id}).mappings()]


def _retry_manifest(conn: Connection, run_id: str, header: Mapping[str, Any],
                    recorded: Mapping[str, tuple[str, str]], scope: RunScope,
                    before: _Hashes, after: _Hashes) -> list[dict]:
    """The recorded manifest, if this run has just recomputed it exactly.

    ``after`` must be both what is recorded and what was already stored: a row
    that anyone changed since the run is refused, never written over. The
    dispositions are relative to the rows the first invocation found, so the
    comparison takes its hashes of those rows.
    """
    stored = _stored_manifest(conn, run_id)
    first_before: dict[str, dict[str, str]] = {table: {} for table in after}
    for entry in stored:
        if entry["content_sha256_before"] is not None:
            first_before[entry["table_name"]][entry["pk_json"]] = (
                entry["content_sha256_before"])
    manifest = _build_manifest(run_id, header, first_before, after)
    digests = (_partition_sha256(after), manifest_sha256(manifest))
    if (before != after
            or manifest_sha256(stored) != digests[1]
            or recorded != dict.fromkeys(scope.tickers, digests)):
        raise Refusal("content_changed_on_retry")
    return manifest


def _partition_sha256(hashes: _Hashes) -> str:
    """Over every row of the run's partitions, all tables and tickers."""
    return partition_content_sha256(
        content for rows in hashes.values() for content in rows.values())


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
            "partition_content_sha256": result.partition_content_sha256,
            "manifest_sha256": result.manifest_sha256,
        }
        for capture in captures]))


def _recover_in_transaction(conn: Connection, *, scope: RunScope,
                            captures: Sequence[SourceCapture],
                            header: Mapping[str, Any], run_id: str,
                            plan: Sequence[TableWrite],
                            backup: Mapping[str, str],
                            after_validate: Callable[[], None] | None,
                            computed_at: datetime) -> RecoveryResult:
    """Validate, write and record on the open transaction, which stays the
    caller's to end. ``committed`` is False in the result."""
    for ticker in sorted(scope.tickers):  # one order, so two runs cannot deadlock
        conn.execute(
            sqlalchemy.text("SELECT pg_advisory_xact_lock(hashtext(:k))"),
            {"k": f"options_recovery:{ticker}:{scope.source_date}"})
    before = _validate_scope(conn, plan, backup)
    unrelated = unrelated_row_counts(conn, scope)
    if after_validate is not None:
        after_validate()
    for tw in plan:
        # READ COMMITTED: this sees what a competitor committed meanwhile.
        if _row_hashes(conn, tw, _scope_rows(conn, tw, lock=True)) != before[tw.table]:
            raise ScopeChangedError(tw.table)

    rows_written = {tw.table: tw.writer(conn) for tw in plan}

    after = {tw.table: scope_hashes(conn, tw) for tw in plan}
    if unrelated_row_counts(conn, scope) != unrelated:
        raise Refusal("unrelated_rows_changed")
    recorded = _recorded_revisions(conn, scope, run_id)
    if recorded:
        manifest = _retry_manifest(
            conn, run_id, header, recorded, scope, before, after)
        rows_written = {}
    else:
        manifest = _build_manifest(run_id, header, before, after)
    result = RecoveryResult(
        run_id=run_id,
        committed=False,
        manifest=manifest,
        partition_content_sha256=_partition_sha256(after),
        manifest_sha256=manifest_sha256(manifest),
        rows_written=rows_written,
        pre_write_backup=dict(backup))
    if not recorded:
        _record_run(conn, scope, captures, header, result, computed_at)
    return result


def run_recovery(engine, *, scope: RunScope, captures: Sequence[SourceCapture],
                 header: Mapping[str, Any], commit: bool,
                 after_validate: Callable[[], None] | None = None,
                 archive: Callable[[str, str], object] = _archive_to_gcs,
                 clock: Callable[[], datetime] = utc_now) -> RecoveryResult:
    """Recover the scope in one transaction, or change nothing.

    The rows about to be replaced go to ``archive(blob_path, text)`` first.
    Without *commit* the same transaction runs and is rolled back. A run the
    ledger already holds writes nothing: equal content returns
    ``committed=False`` with no ``rows_written``, any other is a Refusal.
    *after_validate* runs between the validation and the writes.
    """
    inputs = _header_inputs(scope, captures)
    if inputs != {name: header[name] for name in inputs}:
        raise Refusal("header_mismatch")
    run_id = run_id_for(header)
    frames = validate_captures(captures)
    rates = validate_rates(scope.source_date)
    with engine.connect() as conn:
        plan = plan_write_set(conn, scope, frames, rates)
        backup = _archive_pre_write(conn, scope, plan, run_id, archive)
        transaction = conn.begin()
        try:
            result = _recover_in_transaction(
                conn, scope=scope, captures=captures, header=header,
                run_id=run_id, plan=plan, backup=backup,
                after_validate=after_validate,
                computed_at=as_utc_instant(clock()))
            if commit and result.rows_written:
                transaction.commit()
                result = replace(result, committed=True)
        finally:
            if transaction.is_active:
                # cleanup — a dry run or a no-op ends here, and an original
                # error has already propagated
                transaction.rollback()
    log.info("recovery: run %s committed=%s rows=%d", run_id, result.committed,
             sum(result.rows_written.values()))
    return result
