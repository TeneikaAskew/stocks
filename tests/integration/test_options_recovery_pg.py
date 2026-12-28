"""Real-SQL tests for the options chain recovery path (FEAT-OPTION-001).

Run against an ephemeral Postgres loaded with `gcp/schema.sql`; see
`tests/integration/conftest.py`.
"""
from __future__ import annotations

import json
import logging
import traceback
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest
import sqlalchemy

from gcp import options_chain_recovery as recovery
from gcp.database import upsert_dataframe_on
from gcp.research import p7_build_multi_tf_features as p7
from gcp.research.p2_build_gamma_levels import CREATE_TABLE_SQL, _process_one_day
from gcp.research.strat_engine import strat_data_builder as strat
from gcp.research.strat_engine.strat_data_builder import FOUR_H_DDL
from lib.eastern_time import eastern_index_to_utc, utc_now
from lib.features.flow_direction import compute_daily_greeks_frame
from lib.options_greeks import get_rate_and_yield
from lib.options_revisions import (
    Visibility,
    manifest_sha256,
    partition_content_sha256,
    revision_visible,
    row_content_sha256,
    run_id_for,
    sha256_hex,
    typed_row,
)

_REPO = Path(__file__).resolve().parents[2]
_FIXTURES = _REPO / "tests" / "fixtures" / "options_recovery"
_VEX_DDL = _REPO / "gcp" / "queries" / "p7_vex_cache.sql"
_FEATURES_DDL = _REPO / "gcp" / "queries" / "p7_schema.sql"
_VEX_COUNT = sqlalchemy.text("SELECT count(*) FROM daily_vex")


def _run_ddl(conn, ddl: str) -> None:
    code = "\n".join(line for line in ddl.splitlines()
                     if not line.lstrip().startswith("--"))
    for statement in filter(str.strip, code.split(";")):
        conn.execute(sqlalchemy.text(statement))


@pytest.fixture
def daily_vex(db_engine):
    """`daily_vex` is not in `gcp/schema.sql`; create it from its own DDL and
    leave it empty."""
    truncate = sqlalchemy.text("TRUNCATE TABLE daily_vex")
    with db_engine.begin() as conn:
        _run_ddl(conn, _VEX_DDL.read_text())
        conn.execute(truncate)
    yield db_engine
    with db_engine.begin() as conn:
        conn.execute(truncate)


def test_upsert_on_rolls_back_with_its_transaction(daily_vex):
    df = pd.DataFrame({
        "ticker": ["SPY", "QQQ"],
        "snapshot_date": [date(2026, 12, 24)] * 2,
        "total_vex": [1.0, 2.0],
    })

    with daily_vex.connect() as conn:
        transaction = conn.begin()
        assert upsert_dataframe_on(conn, df, "daily_vex", ["ticker", "snapshot_date"]) == 2
        assert conn.execute(_VEX_COUNT).scalar_one() == 2
        transaction.rollback()

    with daily_vex.connect() as other:
        assert other.execute(_VEX_COUNT).scalar_one() == 0


# ── the write set ─────────────────────────────────────────────────────

SOURCE_DATE = date(2026, 10, 8)
DEPENDENT_DATE = date(2026, 10, 9)
SCOPE = recovery.RunScope(("SPY",), SOURCE_DATE, DEPENDENT_DATE)
#: One regular session of 390 one-minute bars, per timeframe; the hourly and
#: four-hourly bars start on the clock (09:00 and 08:00), not at the open.
SESSION_BARS = {"1m": 390, "5m": 78, "15m": 26, "30m": 13, "60m": 7, "4h": 2}
#: Earlier dates of gamma and VEX rows: the terciles need 30.
HISTORY_DATES = [SOURCE_DATE - timedelta(days=n) for n in range(1, 31)]
DAILY_TABLES = ("daily_vex", "options_daily_features", "etf_options_daily_greeks")


def _session_bars(ticker: str, base: float) -> list[dict]:
    """The session's minutes as true UTC instants, as the writers store them."""
    minutes = eastern_index_to_utc(
        pd.date_range(f"{DEPENDENT_DATE} 09:30", periods=390, freq="min"))
    rows = []
    for i, ts in enumerate(minutes):
        close = base + ((i * 7) % 23 - 11) * 0.05 + i * 0.002
        rows.append({
            "ticker": ticker, "interval": "1min", "ts": ts.to_pydatetime(),
            "open": close - 0.03, "high": close + 0.10, "low": close - 0.12,
            "close": close, "volume": 10_000 + (i * 37) % 900,
            "data_source": "alphavantage"})
    return rows


@pytest.fixture
def recovery_db(db_engine, seed):
    """Every write-set table, empty in the scope, with the gamma and VEX
    history, session bars, ^VIX and rate rows that the builders read."""
    tables = (*recovery.WRITE_SET, "options_partition_revisions",
              "options_recovery_manifest", "market_data_intraday",
              "market_data_daily", "daily_rates")
    truncate = sqlalchemy.text(f"TRUNCATE TABLE {', '.join(tables)}")
    with db_engine.begin() as conn:
        for ddl in (CREATE_TABLE_SQL, _VEX_DDL.read_text(),
                    _FEATURES_DDL.read_text(), FOUR_H_DDL):
            _run_ddl(conn, ddl)
        conn.execute(truncate)
    seed("market_data_intraday",
         _session_bars("SPY", 670.0) + _session_bars("IWM", 245.0))
    seed("market_data_daily", [
        {"ticker": "^VIX", "date": SOURCE_DATE, "close": 16.5},
        {"ticker": "^VIX", "date": DEPENDENT_DATE, "close": 17.5}])
    seed("daily_rates", [
        {"date": SOURCE_DATE, "dgs3mo": 0.0371, "sp500_div_yld": 0.012}])
    history = [(ticker, day, n) for ticker in ("SPY", "IWM")
               for n, day in enumerate(HISTORY_DATES)]
    seed("gamma_levels_eod", [
        {"ticker": ticker, "snapshot_date": day, "level_kind": "king",
         "level_strike": 660.0, "total_gex": n * 1e8, "spot_estimate": 660.0,
         "regime": "positive_gamma"} for ticker, day, n in history])
    seed("daily_vex", [
        {"ticker": ticker, "snapshot_date": day, "total_vex": -n * 1e7}
        for ticker, day, n in history])
    get_rate_and_yield.cache_clear()
    yield db_engine
    get_rate_and_yield.cache_clear()
    with db_engine.begin() as conn:
        conn.execute(truncate)


def _frames(*tickers: str) -> list[pd.DataFrame]:
    return recovery.validate_captures([
        recovery.load_capture(
            _FIXTURES / f"{ticker.lower()}_2026-10-08_both.json",
            ticker, SOURCE_DATE)
        for ticker in tickers])


def _plan(conn, scope=SCOPE) -> list[recovery.TableWrite]:
    return recovery.plan_write_set(
        conn, scope, _frames(*scope.tickers),
        recovery.validate_rates(scope.source_date))


def _counts(conn) -> dict[str, int]:
    """Rows per table on the scope's dates, whatever their ticker."""
    return {
        table: conn.execute(sqlalchemy.text(
            f"SELECT count(*) FROM {table} WHERE "
            + ("bar_date" if table.startswith("strat_") else "snapshot_date")
            + " >= :d"), {"d": SOURCE_DATE}).scalar_one()
        for table in recovery.WRITE_SET}


def test_plan_write_set_computes_every_table_in_one_open_transaction(recovery_db):
    nothing = dict.fromkeys(recovery.WRITE_SET, 0)

    with recovery_db.connect() as conn, recovery_db.connect() as other:
        transaction = conn.begin()
        plan = _plan(conn)
        assert _counts(conn) == nothing
        written = {tw.table: tw.writer(conn) for tw in plan}

        stored = _counts(conn)
        assert stored == written
        assert stored["etf_options_snapshots"] == 8
        assert stored["gamma_levels_eod"] > 0
        assert {t: stored[t] for t in DAILY_TABLES} == dict.fromkeys(DAILY_TABLES, 1)
        assert {label: stored[f"strat_features_{label}"]
                for label in SESSION_BARS} == SESSION_BARS

        # The features read the gamma and VEX rows of this transaction.
        for label in SESSION_BARS:
            context = conn.execute(sqlalchemy.text(
                "SELECT count(f.total_gex), count(f.vix_close), "
                "       count(*) FILTER (WHERE f.total_vex = v.total_vex), "
                "       count(*) FILTER (WHERE f.computed_at IS NULL) "
                f"FROM strat_features_{label} f JOIN daily_vex v "
                "  ON v.ticker = f.ticker AND v.snapshot_date = :d"
            ), {"d": SOURCE_DATE}).one()
            assert tuple(context) == (SESSION_BARS[label],) * 3 + (0,)
        unrelated = recovery.unrelated_row_counts(conn, SCOPE)
        assert unrelated == {**nothing, "gamma_levels_eod": len(HISTORY_DATES),
                             "daily_vex": len(HISTORY_DATES)}
        greeks = conn.execute(sqlalchemy.text(
            "SELECT vanna, charm, n_contracts FROM etf_options_daily_greeks")).one()
        assert greeks.n_contracts > 0
        # As the nightly builder computes them, whatever the date's own rate.
        # It takes the first of equal deltas as the spot, so it has to read
        # the rows in the order the recovery did.
        with recovery._source_in_key_order(conn, SCOPE):
            nightly = compute_daily_greeks_frame(
                recovery.OpenConnectionEngine(conn), "SPY",
                SOURCE_DATE.isoformat(), SOURCE_DATE.isoformat()).iloc[0]
        assert (greeks.vanna, greeks.charm) == (nightly["vanna"], nightly["charm"])

        for tw in plan:
            assert len(recovery.scope_keys(conn, tw)) == written[tw.table]
        assert conn.in_transaction() and transaction.is_active
        assert _counts(other) == nothing
        transaction.rollback()

    with recovery_db.connect() as other:
        assert _counts(other) == nothing


def test_plan_write_set_covers_every_ticker_of_the_scope(recovery_db):
    scope = recovery.RunScope(("SPY", "IWM"), SOURCE_DATE, DEPENDENT_DATE)

    with recovery_db.connect() as conn:
        transaction = conn.begin()
        written = {tw.table: tw.writer(conn) for tw in _plan(conn, scope)}
        assert _counts(conn) == written
        for table in recovery.WRITE_SET:
            tickers = conn.execute(sqlalchemy.text(
                f"SELECT DISTINCT ticker FROM {table} ORDER BY 1")).scalars().all()
            assert tickers == ["IWM", "SPY"], table
        assert written["strat_features_5m"] == 2 * SESSION_BARS["5m"]
        transaction.rollback()


def test_rewrite_replaces_partial_rows_and_stamps_their_computation(recovery_db, seed):
    long_ago = "2020-01-01T00:00:00+00:00"
    seed("daily_vex", [{"ticker": "SPY", "snapshot_date": SOURCE_DATE,
                        "total_vex": -1.0, "computed_at": long_ago}])
    seed("gamma_levels_eod", [
        {"ticker": "SPY", "snapshot_date": day, "level_kind": "king",
         "level_strike": 1.0} for day in (date(2026, 10, 7), SOURCE_DATE)])
    seed("strat_features_4h", [
        {"ticker": "SPY", "ts": "2026-10-09T12:00:00+00:00",
         "bar_date": DEPENDENT_DATE, "computed_at": long_ago}])

    with recovery_db.connect() as conn:
        transaction = conn.begin()
        for tw in _plan(conn):
            tw.writer(conn)

        stale = conn.execute(sqlalchemy.text(
            "SELECT snapshot_date FROM gamma_levels_eod WHERE level_strike = 1.0"
        )).scalars().all()
        assert stale == [date(2026, 10, 7)]  # outside the scope: kept
        for table in ("daily_vex", "strat_features_4h"):
            assert conn.execute(sqlalchemy.text(
                f"SELECT min(computed_at) > '2020-01-02' FROM {table}")).scalar_one(), table
        assert conn.execute(sqlalchemy.text(
            "SELECT count(*) FROM strat_features_4h")).scalar_one() == 2
        assert conn.execute(sqlalchemy.text(
            "SELECT count(*) FROM daily_vex WHERE total_vex = -1.0")).scalar_one() == 0
        transaction.rollback()


def _seed_marker(seed) -> None:
    seed("gamma_levels_eod", [
        {"ticker": "SPY", "snapshot_date": SOURCE_DATE,
         "level_kind": "unavailable", "level_strike": 665.0}])


def test_gamma_level_writer_deletes_the_marker(recovery_db, seed):
    """Before the feature writers read the levels, not at the end of the run."""
    _seed_marker(seed)

    with recovery_db.connect() as conn:
        transaction = conn.begin()
        for tw in _plan(conn)[:2]:
            tw.writer(conn)
        kinds = conn.execute(sqlalchemy.text(
            "SELECT level_kind FROM gamma_levels_eod WHERE snapshot_date = :d"),
            {"d": SOURCE_DATE}).scalars().all()
        transaction.rollback()

    assert kinds and recovery.MARKER_LEVEL_KIND not in kinds


def test_stored_source_rows_hash_as_the_capture_does(recovery_db):
    (frame,) = _frames("SPY")

    with recovery_db.connect() as conn:
        transaction = conn.begin()
        source = _plan(conn)[0]
        source.writer(conn)
        live = pd.read_sql(sqlalchemy.text(source.scope_sql), conn,
                           params=source.scope_params)
        sqltypes = recovery._sqltypes(conn, source.table)
        transaction.rollback()

    def hashes(rows):
        return {recovery.pk_json(row, source.pk_cols):
                row_content_sha256(row, source.pk_cols)
                for row in (typed_row(r, sqltypes) for r in rows)}

    assert hashes(live[list(frame.columns)].to_dict("records")) == (
        hashes(frame.to_dict("records")))


def test_gamma_levels_equal_the_nightly_builder_on_the_stored_rows(recovery_db):
    with recovery_db.connect() as conn:
        transaction = conn.begin()
        plan = _plan(conn)
        for tw in plan[:2]:
            tw.writer(conn)
        chain = pd.read_sql(sqlalchemy.text(plan[0].scope_sql), conn,
                            params=plan[0].scope_params)
        stored = pd.read_sql(sqlalchemy.text(plan[1].scope_sql), conn,
                             params=plan[1].scope_params)
        transaction.rollback()

    nightly = pd.DataFrame(_process_one_day("SPY", SOURCE_DATE, chain))
    nightly = nightly.sort_values(["level_kind", "level_strike"], ignore_index=True)
    pd.testing.assert_frame_equal(
        stored[list(nightly.columns)], nightly, check_dtype=False)


@pytest.mark.parametrize("remove, reason", [
    ("TRUNCATE TABLE market_data_intraday", "no_session_bars"),
    ("TRUNCATE TABLE daily_vex", "insufficient_history"),
    ("TRUNCATE TABLE market_data_daily", "no_vix"),
    (f"DELETE FROM market_data_daily WHERE date = '{SOURCE_DATE}'", "no_vix"),
    (f"DELETE FROM market_data_daily WHERE date = '{DEPENDENT_DATE}'", "no_vix"),
    (f"UPDATE market_data_daily SET close = NULL WHERE date = '{SOURCE_DATE}'",
     "no_vix"),
])
def test_features_refuse_without_their_inputs(recovery_db, remove, reason):
    with recovery_db.begin() as conn:
        conn.execute(sqlalchemy.text(remove))

    with recovery_db.connect() as conn:
        transaction = conn.begin()
        plan = _plan(conn)
        for tw in plan[:5]:
            tw.writer(conn)
        with pytest.raises(recovery.Refusal) as refused:
            plan[5].writer(conn)
        transaction.rollback()

    assert refused.value.reason == reason


def test_unrelated_row_counts_cover_the_scope_tickers_outside_its_dates(
        recovery_db, seed):
    seed("daily_vex", [
        {"ticker": ticker, "snapshot_date": day}
        for ticker, day in (("SPY", SOURCE_DATE), ("SPY", DEPENDENT_DATE),
                            ("IWM", DEPENDENT_DATE))])
    seed("strat_features_4h", [
        {"ticker": "SPY", "ts": f"{day}T12:00:00+00:00", "bar_date": day}
        for day in (SOURCE_DATE, DEPENDENT_DATE)])

    with recovery_db.connect() as conn:
        counts = recovery.unrelated_row_counts(conn, SCOPE)

    assert counts == {**dict.fromkeys(recovery.WRITE_SET, 0),
                      "gamma_levels_eod": len(HISTORY_DATES),
                      "daily_vex": len(HISTORY_DATES) + 1,
                      "strat_features_4h": 1}


# ── the recovery transaction ──────────────────────────────────────────

COMPUTED_AT = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)
LEDGER_TABLES = ("options_partition_revisions", "options_recovery_manifest")
FEATURE_TABLES = tuple(t for t in recovery.WRITE_SET if t.startswith("strat_"))


def _captures(*tickers: str, kind: str = "both") -> list[recovery.SourceCapture]:
    return [recovery.load_capture(
        _FIXTURES / f"{ticker.lower()}_2026-10-08_{kind}.json", ticker, SOURCE_DATE)
        for ticker in tickers]


def _altered_capture(change) -> recovery.SourceCapture:
    """The SPY capture with *change* applied to its list of records."""
    (capture,) = _captures("SPY")
    payload = json.loads(capture.body)
    change(payload["data"])
    body = json.dumps(payload).encode()
    return replace(capture, body=body, body_sha256=sha256_hex(body))


def _header(captures, scope=SCOPE) -> dict:
    return recovery.build_run_header(
        spec_path="docs/superpowers/specs/spec.md", spec_blob_oid="a" * 40,
        module_path="gcp/options_chain_recovery.py", git_commit="b" * 40,
        image_digest="sha256:" + "c" * 64, configuration_sha256="d" * 64,
        scope=scope, captures=captures, fixtures={})


def _run(engine, *, captures=None, scope=SCOPE, commit=True, **kwargs):
    captures = captures or _captures(*scope.tickers)
    kwargs.setdefault("archive", lambda blob_path, text: None)
    return recovery.run_recovery(
        engine, scope=scope, captures=captures, commit=commit,
        **{"header": _header(captures, scope), "clock": lambda: COMPUTED_AT,
           **kwargs})


def _stored(engine) -> dict[str, list[str]]:
    """Every row of the write set and the ledger, as text, on a new connection."""
    with engine.connect() as other:
        return {
            table: other.execute(sqlalchemy.text(
                f"SELECT t::text FROM {table} t ORDER BY 1")).scalars().all()
            for table in (*recovery.WRITE_SET, *LEDGER_TABLES)}


def _entries(result, table: str) -> dict[str, dict]:
    return {e["pk_json"]: e for e in result.manifest if e["table_name"] == table}


def _execute(engine, sql: str, **params) -> None:
    with engine.begin() as other:
        other.execute(sqlalchemy.text(sql), params)


_INSERT_CONTRACT = (
    "INSERT INTO etf_options_snapshots (ticker, snapshot_ts, snapshot_date, "
    " market_session, option_type, expiration, strike, open_interest, data_source) "
    "VALUES ('SPY', :ts, '2026-10-08', :session, 'calls', '2026-10-09', "
    " :strike, 5, 'alphavantage')")


def _insert_contract(engine, strike: float, *, session="EOD",
                     ts="2026-10-08T23:00:00Z") -> None:
    _execute(engine, _INSERT_CONTRACT, strike=strike, session=session, ts=ts)


def test_dry_run_writes_nothing(recovery_db):
    untouched = _stored(recovery_db)

    result = _run(recovery_db, commit=False)

    assert result.committed is False
    assert result.rows_written["etf_options_snapshots"] == 8
    assert result.rows_written["strat_features_5m"] == SESSION_BARS["5m"]
    assert len(result.manifest) == sum(result.rows_written.values())
    assert _stored(recovery_db) == untouched


def test_committed_run_writes_every_table_and_ledger(recovery_db):
    statements = []

    def record(conn, cursor, statement, parameters, context, executemany):
        statements.append(executemany)

    sqlalchemy.event.listen(recovery_db, "before_cursor_execute", record)
    try:
        result = _run(recovery_db)
    finally:
        sqlalchemy.event.remove(recovery_db, "before_cursor_execute", record)

    # Batched, not one round trip per row: over 1,000 rows and manifest rows,
    # with up to 110 statements of table reflection in a fresh process.
    assert not any(statements)
    assert len(statements) < 400
    assert result.committed is True
    with recovery_db.connect() as other:
        assert _counts(other) == result.rows_written
        (row,) = other.execute(sqlalchemy.text(
            "SELECT * FROM options_partition_revisions")).mappings()
        manifest = [dict(r) for r in other.execute(sqlalchemy.text(
            "SELECT * FROM options_recovery_manifest")).mappings()]
        live = {tw.table: recovery.scope_hashes(other, tw) for tw in _plan(other)}
    assert {t: result.rows_written[t] for t in DAILY_TABLES} == (
        dict.fromkeys(DAILY_TABLES, 1))
    assert {label: result.rows_written[f"strat_features_{label}"]
            for label in SESSION_BARS} == SESSION_BARS

    header = _header(_captures("SPY"))
    assert row["run_id"] == result.run_id == run_id_for(header)
    assert run_id_for(row["run_header"]) == result.run_id
    assert (row["ticker"], row["snapshot_date"]) == ("SPY", SOURCE_DATE)
    assert row["published_at"] is None
    assert row["computed_at"] == COMPUTED_AT
    assert row["captured_at"] == _captures("SPY")[0].captured_at
    assert result.partition_content_sha256 == {
        "SPY": row["partition_content_sha256"]}
    assert row["manifest_sha256"] == result.manifest_sha256

    # The stored rows alone reproduce both hashes and name every live row.
    assert manifest_sha256(manifest) == result.manifest_sha256
    assert partition_content_sha256(e["content_sha256_after"] for e in manifest) == (
        row["partition_content_sha256"])
    assert {(e["table_name"], e["pk_json"]): e["content_sha256_after"]
            for e in manifest} == {
        (table, pk): content for table, rows in live.items()
        for pk, content in rows.items()}
    source = header["sources"][0]
    for entry in manifest:
        assert entry["disposition"] == "rewritten"
        assert entry["content_sha256_before"] is None
        assert entry["source_identity"] == source
        assert entry["pipeline"] == "gcp/options_chain_recovery.py@" + "b" * 40
        assert entry["configuration_sha256"] == "d" * 64
        assert entry["model_rule"] == recovery.MODEL_RULES[entry["table_name"]]
        assert entry["artifact_sha256"] == source["body_sha256"]
        assert entry["code_identity"] == "sha256:" + "c" * 64


def test_two_ticker_run_writes_one_ledger_row_per_ticker(recovery_db):
    scope = recovery.RunScope(("SPY", "IWM"), SOURCE_DATE, DEPENDENT_DATE)

    result = _run(recovery_db, scope=scope)

    with recovery_db.connect() as other:
        rows = other.execute(sqlalchemy.text(
            "SELECT ticker, run_id, manifest_sha256, partition_content_sha256 "
            "FROM options_partition_revisions ORDER BY 1")).all()
    # The manifest is the run's; the partition hash covers its own ticker only,
    # the dependent session's features included.
    own = {ticker: partition_content_sha256(
        e["content_sha256_after"] for e in result.manifest
        if json.loads(e["pk_json"])[0] == ["ticker", ticker])
        for ticker in ("IWM", "SPY")}
    assert own["IWM"] != own["SPY"]
    assert result.partition_content_sha256 == own
    assert [tuple(r) for r in rows] == [
        (ticker, result.run_id, result.manifest_sha256, own[ticker])
        for ticker in ("IWM", "SPY")]
    bodies = {c.ticker: c.body_sha256 for c in _captures("SPY", "IWM")}
    for entry in result.manifest:
        ticker = json.loads(entry["pk_json"])[0][1]
        assert entry["source_identity"]["parameters"]["symbol"] == ticker
        assert entry["artifact_sha256"] == bodies[ticker]
    second = _run(recovery_db, scope=scope)
    assert (second.committed, second.rows_written) == (False, {})


def _fail_after(table: str, monkeypatch) -> None:
    """Make *table*'s writer raise once its rows are written."""
    plan_write_set = recovery.plan_write_set

    def planned(*args):
        def failing(writer, conn):
            assert writer(conn) > 0
            raise RuntimeError("injected")
        return [
            replace(tw, writer=lambda conn, w=tw.writer: failing(w, conn))
            if tw.table == table else tw for tw in plan_write_set(*args)]

    monkeypatch.setattr(recovery, "plan_write_set", planned)


def test_injected_failure_in_final_strat_write_leaves_everything_byte_identical(
        recovery_db, seed, monkeypatch):
    seed("daily_vex", [{"ticker": "SPY", "snapshot_date": SOURCE_DATE,
                        "total_vex": -1.0}])
    _insert_contract(recovery_db, 1.0)
    untouched = _stored(recovery_db)
    _fail_after("strat_features_4h", monkeypatch)

    with pytest.raises(RuntimeError, match="injected"):
        _run(recovery_db)

    assert _stored(recovery_db) == untouched


def test_competitor_row_committed_after_validation_aborts_typed(recovery_db):
    untouched = _stored(recovery_db)

    with pytest.raises(recovery.ScopeChangedError) as refused:
        _run(recovery_db,
             after_validate=lambda: _insert_contract(recovery_db, 700.0))

    assert (refused.value.reason, refused.value.table) == (
        "scope_changed", "etf_options_snapshots")
    after = _stored(recovery_db)
    (competitor,) = after.pop("etf_options_snapshots")
    assert ",700," in competitor
    assert untouched.pop("etf_options_snapshots") == []
    assert after == untouched


def test_competitor_update_committed_after_validation_aborts_typed(recovery_db, seed):
    seed("daily_vex", [{"ticker": "SPY", "snapshot_date": SOURCE_DATE,
                        "total_vex": -1.0}])

    with pytest.raises(recovery.ScopeChangedError) as refused:
        _run(recovery_db, after_validate=lambda: _execute(
            recovery_db, "UPDATE daily_vex SET total_vex = -2 "
                         "WHERE snapshot_date = :d", d=SOURCE_DATE))

    assert refused.value.table == "daily_vex"
    with recovery_db.connect() as other:
        assert other.execute(sqlalchemy.text(
            "SELECT total_vex FROM daily_vex WHERE snapshot_date = :d"),
            {"d": SOURCE_DATE}).scalars().all() == [-2.0]
        assert _counts(other)["etf_options_snapshots"] == 0


def test_validated_rows_are_locked_until_the_transaction_ends(
        recovery_db, seed, monkeypatch):
    seed("strat_features_4h", [
        {"ticker": "SPY", "ts": "2026-10-09T12:00:00+00:00",
         "bar_date": DEPENDENT_DATE}])
    plan_write_set = recovery.plan_write_set
    blocked = []

    def planned(*args):
        first, *rest = plan_write_set(*args)

        def writer(conn):
            with pytest.raises(sqlalchemy.exc.DBAPIError, match="lock timeout"):
                with recovery_db.begin() as other:
                    other.execute(sqlalchemy.text("SET LOCAL lock_timeout = '200ms'"))
                    other.execute(sqlalchemy.text(
                        "UPDATE strat_features_4h SET total_gex = 1"))
            blocked.append(True)
            return first.writer(conn)
        return [replace(first, writer=writer), *rest]

    monkeypatch.setattr(recovery, "plan_write_set", planned)

    assert _run(recovery_db).committed is True
    assert blocked == [True]


def test_row_added_outside_the_scope_during_the_writes_refuses(
        recovery_db, monkeypatch):
    plan_write_set = recovery.plan_write_set

    def planned(*args):
        first, *rest = plan_write_set(*args)

        def writer(conn):
            _execute(recovery_db, "INSERT INTO daily_vex (ticker, snapshot_date) "
                                  "VALUES ('SPY', '2026-10-12')")
            return first.writer(conn)
        return [replace(first, writer=writer), *rest]

    monkeypatch.setattr(recovery, "plan_write_set", planned)

    with pytest.raises(recovery.Refusal) as refused:
        _run(recovery_db)

    assert refused.value.reason == "unrelated_rows_changed"
    after = _stored(recovery_db)
    assert after["etf_options_snapshots"] == after["options_partition_revisions"] == []


def test_stale_eod_contracts_are_deleted(recovery_db):
    _insert_contract(recovery_db, 1.0)

    result = _run(recovery_db)

    with recovery_db.connect() as other:
        assert _counts(other)["etf_options_snapshots"] == 8
    (deleted,) = [e for e in result.manifest if e["disposition"] == "deleted"]
    assert deleted["table_name"] == "etf_options_snapshots"
    assert '["strike",1.0]' in deleted["pk_json"]
    assert deleted["content_sha256_before"] and deleted["content_sha256_after"] is None
    # The deletion is part of the recorded run, so a retry is still a no-op.
    assert _run(recovery_db).rows_written == {}


def test_rewrite_nulls_the_columns_the_capture_lacks(recovery_db):
    """A value left from the row's earlier life is not in the archived bytes."""
    (frame,) = _frames("SPY")
    held = {"underlying_price": 660.5, "in_the_money": True, "change": 0.5,
            "percent_change": 1.5, "delta_computed": 0.25}
    assert not set(held) & set(frame.columns)
    contract = frame.iloc[0]
    key = {"option_type": contract["option_type"],
           "expiration": contract["expiration"],
           "strike": float(contract["strike"])}
    where = " AND ".join(f"{c} = :{c}" for c in key)
    _execute(
        recovery_db,
        "INSERT INTO etf_options_snapshots (ticker, snapshot_ts, snapshot_date, "
        f" market_session, data_source, {', '.join([*key, *held])}) VALUES ("
        "'SPY', '2026-10-08T23:00:00Z', '2026-10-08', 'EOD', 'alphavantage', "
        f"{', '.join(f':{c}' for c in [*key, *held])})",
        **key, **held)

    result = _run(recovery_db)

    with recovery_db.connect() as conn:
        (row,) = conn.execute(sqlalchemy.text(
            f"SELECT {', '.join(held)}, bid FROM etf_options_snapshots "
            f"WHERE ticker = 'SPY' AND {where}"), key).mappings()
    assert row["bid"] == contract["bid"]
    assert {c: row[c] for c in held} == dict.fromkeys(held)
    assert _verify(recovery_db, result.run_id) == _report()


def test_realtime_and_other_source_rows_of_the_date_are_not_in_the_scope(
        recovery_db):
    _insert_contract(recovery_db, 2.0, session="REALTIME", ts="2026-10-08T15:00:00Z")
    _insert_contract(recovery_db, 3.0, ts="2026-10-08T15:00:00Z")
    _execute(recovery_db, "UPDATE etf_options_snapshots "
                          "SET data_source = 'yahooquery' WHERE strike = 3")
    others = _stored(recovery_db)["etf_options_snapshots"]
    with recovery_db.connect() as conn:
        assert recovery.unrelated_row_counts(
            conn, SCOPE)["etf_options_snapshots"] == 2

    result = _run(recovery_db)

    assert result.committed is True
    stored = _stored(recovery_db)["etf_options_snapshots"]
    assert len(stored) == 10 and set(others) < set(stored)
    assert len(_entries(result, "etf_options_snapshots")) == 8


def test_a_row_of_another_source_on_a_captured_key_refuses(recovery_db):
    """The upsert would take that row over, so it counts as an unrelated row."""
    _insert_contract(recovery_db, 665.0)
    _execute(recovery_db,
             "UPDATE etf_options_snapshots SET data_source = 'yahooquery'")
    untouched = _stored(recovery_db)

    with pytest.raises(recovery.Refusal) as refused:
        _run(recovery_db)

    assert refused.value.reason == "unrelated_rows_changed"
    assert _stored(recovery_db) == untouched


def test_stale_feature_row_of_the_dependent_session_is_deleted(
        recovery_db, seed):
    """A bar the recompute does not produce would keep its old context."""
    table = "strat_features_5m"
    stray = {"ticker": "SPY", "ts": "2026-10-09T03:07:00+00:00", "tf": "5m"}
    kept = [{**stray, "ticker": "IWM", "bar_date": DEPENDENT_DATE},
            {**stray, "ts": "2026-10-08T03:07:00+00:00", "bar_date": SOURCE_DATE}]
    seed(table, [{**stray, "bar_date": DEPENDENT_DATE}, *kept])

    result = _run(recovery_db)

    with recovery_db.connect() as conn:
        rows, with_gamma = conn.execute(sqlalchemy.text(
            f"SELECT count(*), count(total_gex) FROM {table} "
            "WHERE ticker = 'SPY' AND bar_date = :d"), {"d": DEPENDENT_DATE}).one()
        assert conn.execute(sqlalchemy.text(
            f"SELECT count(*) FROM {table}")).scalar_one() == rows + len(kept)
    assert rows == with_gamma == SESSION_BARS["5m"]
    (deleted,) = [e for e in result.manifest if e["disposition"] == "deleted"]
    assert deleted["table_name"] == table
    assert deleted["pk_json"] == (
        '[["ticker","SPY"],["ts","2026-10-09T03:07:00.000000Z"]]')
    assert _verify(recovery_db, result.run_id) == _report()


@pytest.mark.parametrize("stored", [False, True], ids=["absent", "old_row"])
@pytest.mark.parametrize("table, writer, nothing", [
    ("daily_vex", "_write_daily_vex", lambda *args: 0),
    ("options_daily_features", "build_materialized", lambda *args: 0),
    ("etf_options_daily_greeks", "upsert_daily_greeks", lambda *args: 0),
])
def test_missing_daily_row_refuses_with_zero_writes(
        recovery_db, seed, monkeypatch, table, writer, nothing, stored):
    """A builder that found nothing to write must not pass for a rebuilt date,
    not even when an older row is stored."""
    if stored:
        seed(table, [{"ticker": "SPY", "snapshot_date": SOURCE_DATE}])
    untouched = _stored(recovery_db)
    monkeypatch.setattr(recovery, writer, nothing)

    with pytest.raises(recovery.Refusal) as refused:
        _run(recovery_db)

    assert refused.value.reason == "daily_row_missing"
    assert _stored(recovery_db) == untouched


def test_unparsable_expiration_refuses_before_any_write(recovery_db):
    untouched = _stored(recovery_db)

    with pytest.raises(recovery.Refusal) as refused:
        _run(recovery_db, captures=[_altered_capture(
            lambda records: records[0].update(expiration="S3ntinel"))])

    assert refused.value.reason == "lossy_normalisation"
    assert _stored(recovery_db) == untouched


def test_missing_gamma_context_refuses_with_zero_writes(recovery_db, seed):
    """The feature builder takes the date's context from its first level row,
    here one of a kind the recovery does not own, which carries none."""
    seed("gamma_levels_eod", [
        {"ticker": "SPY", "snapshot_date": SOURCE_DATE,
         "level_kind": "foreign", "level_strike": 665.0}])
    untouched = _stored(recovery_db)

    with pytest.raises(recovery.Refusal) as refused:
        _run(recovery_db)

    assert refused.value.reason == "missing_gamma_context"
    assert _stored(recovery_db) == untouched


def test_manifest_records_a_changed_row_and_a_level_that_moved(recovery_db, seed):
    seed("daily_vex", [{"ticker": "SPY", "snapshot_date": SOURCE_DATE,
                        "total_vex": -1.0}])
    seed("gamma_levels_eod", [
        {"ticker": "SPY", "snapshot_date": SOURCE_DATE, "level_kind": "king",
         "level_strike": 1.0}])
    with recovery_db.connect() as conn:
        plan = {tw.table: tw for tw in _plan(conn)}
        before = {table: recovery.scope_hashes(conn, plan[table])
                  for table in ("daily_vex", "gamma_levels_eod")}

    result = _run(recovery_db)

    (vex,) = _entries(result, "daily_vex").values()
    assert vex["disposition"] == "rewritten"
    assert vex["content_sha256_before"] == before["daily_vex"][vex["pk_json"]]
    assert vex["content_sha256_after"] not in (None, vex["content_sha256_before"])
    ((moved, old_hash),) = before["gamma_levels_eod"].items()
    level = _entries(result, "gamma_levels_eod")[moved]
    assert (level["disposition"], level["content_sha256_before"],
            level["content_sha256_after"]) == ("deleted", old_hash, None)


def test_database_error_carries_no_vendor_text(recovery_db, caplog):
    sentinel = "V3ndorS3ntinel" * 5  # longer than contract_symbol holds
    captures = [_altered_capture(
        lambda records: records[0].update(contractID=sentinel))]
    untouched = _stored(recovery_db)

    with caplog.at_level(logging.DEBUG):
        with pytest.raises(recovery.Refusal) as refused:
            _run(recovery_db, captures=captures)

    error = refused.value
    assert (error.reason, error.sqlstate) == ("database_error", "22001")
    assert str(error) == "database_error (SQLSTATE 22001)"
    assert error.__cause__ is None and error.__context__ is None
    shown = "".join(traceback.format_exception(error)) + caplog.text + "".join(
        repr(record.__dict__) for record in caplog.records)
    assert "V3ndorS3ntinel" not in shown
    assert _stored(recovery_db) == untouched


def test_retry_with_equal_content_is_a_no_op_with_zero_writes(recovery_db):
    first = _run(recovery_db)
    stored = _stored(recovery_db)

    second = _run(recovery_db, clock=lambda: COMPUTED_AT + timedelta(days=1))

    assert (second.committed, second.rows_written) == (False, {})
    assert _stored(recovery_db) == stored
    assert (second.run_id, second.manifest, second.manifest_sha256,
            second.partition_content_sha256) == (
        first.run_id, first.manifest, first.manifest_sha256,
        first.partition_content_sha256)


def test_retry_says_whether_its_publication_is_outstanding(recovery_db):
    scope = recovery.RunScope(("SPY", "IWM"), SOURCE_DATE, DEPENDENT_DATE)
    run_id = _run(recovery_db, scope=scope).run_id

    for ticker in scope.tickers:
        assert _run(recovery_db, scope=scope).awaiting_publication is True
        recovery.publish_revision(recovery_db, ticker=ticker,
                                  snapshot_date=SOURCE_DATE, run_id=run_id)
    assert _run(recovery_db, scope=scope).awaiting_publication is False


def _later(*tickers: str, kind: str = "both") -> list[recovery.SourceCapture]:
    """The same bytes captured a minute later: another run."""
    return [replace(c, captured_at=c.captured_at + timedelta(minutes=1))
            for c in _captures(*tickers, kind=kind)]


@pytest.mark.parametrize("commit", [True, False], ids=["commit", "dry_run"])
@pytest.mark.parametrize("published", [True, False],
                         ids=["published", "unpublished"])
def test_another_run_on_a_recorded_partition_refuses(
        recovery_db, commit, published):
    """Two ledger rows would hide the repaired partition from every as-of
    reader for good."""
    run_id = _committed_run_id(recovery_db)
    visibility = Visibility.unavailable("unpublished")
    if published:
        recovery.publish_revision(recovery_db, ticker="SPY",
                                  snapshot_date=SOURCE_DATE, run_id=run_id)
        visibility = Visibility.ok()
    stored = _stored(recovery_db)

    with pytest.raises(recovery.Refusal) as refused:
        _run(recovery_db, captures=_later("SPY"), commit=commit)

    assert refused.value.reason == "partition_already_recorded"
    assert _stored(recovery_db) == stored
    assert _visible(recovery_db) == visibility


def _visible(engine, as_of=None, ticker="SPY") -> Visibility:
    with engine.connect() as conn:
        return revision_visible(conn, ticker, SOURCE_DATE, as_of or utc_now())


def _uneven(records: list[dict]) -> None:
    """Values whose sums round by their order, and whose deltas tie."""
    for i, record in enumerate(records):
        record.update(expiration="2026-10-16", implied_volatility=f"0.1{i}7",
                      open_interest=str(1000 + 333 * i))
        record["delta"] = "0.40000" if record["type"] == "call" else "-0.30000"


def test_computed_rows_do_not_depend_on_the_order_the_source_is_stored_in(
        recovery_db):
    (frame,) = recovery.validate_captures([_altered_capture(_uneven)])
    computed = []

    for order in (["strike", "option_type"], ["option_type", "strike"],
                  ["implied_volatility"]):
        with recovery_db.connect() as conn:
            transaction = conn.begin()
            upsert_dataframe_on(
                conn, frame.sort_values(order, ascending=False),
                "etf_options_snapshots",
                list(recovery._KEY_COLS["etf_options_snapshots"]))
            features, greeks = _plan(conn)[3:5]
            for tw in (features, greeks):
                assert tw.writer(conn) == 1
            computed.append([recovery.scope_hashes(conn, tw)
                             for tw in (features, greeks)])
            # The builders' stand-in is gone.
            assert conn.execute(sqlalchemy.text(
                "SELECT count(*) FROM pg_class "
                "WHERE relname = 'etf_options_snapshots'")).scalar_one() == 1
            transaction.rollback()

    assert computed[0] == computed[1] == computed[2]


def test_retry_is_a_no_op_after_later_market_data_arrives(recovery_db, seed):
    """The features read bars and terciles past the scope's dates, so what a
    rerun would compute moves with the market; the recorded rows do not."""
    first = _run(recovery_db)
    minutes = eastern_index_to_utc(
        pd.date_range("2026-10-12 09:30", periods=60, freq="min"))
    seed("market_data_intraday", [
        {"ticker": "SPY", "interval": "1min", "ts": ts.to_pydatetime(),
         "open": 700.0, "high": 701.0, "low": 699.0, "close": 700.5,
         "volume": 10_000, "data_source": "alphavantage"} for ts in minutes])
    later = [DEPENDENT_DATE + timedelta(days=n) for n in range(1, 16)]
    seed("gamma_levels_eod", [
        {"ticker": "SPY", "snapshot_date": day, "level_kind": "king",
         "level_strike": 660.0, "total_gex": 9e12, "spot_estimate": 660.0,
         "regime": "positive_gamma"} for day in later])
    seed("daily_vex", [
        {"ticker": "SPY", "snapshot_date": day, "total_vex": 9e12}
        for day in later])
    _insert_contract(recovery_db, 2.0, session="REALTIME", ts="2026-10-08T15:00:00Z")
    stored = _stored(recovery_db)

    second = _run(recovery_db)

    assert (second.committed, second.rows_written) == (False, {})
    assert second.manifest == first.manifest
    assert _stored(recovery_db) == stored


@pytest.mark.parametrize("mutation", [
    "UPDATE etf_options_snapshots SET last_price = 99 WHERE strike = 665",
    "DELETE FROM strat_features_4h",
    "DELETE FROM options_recovery_manifest WHERE table_name = 'daily_vex'",
    "UPDATE options_partition_revisions SET manifest_sha256 = repeat('0', 64)",
    "UPDATE options_partition_revisions "
    "SET partition_content_sha256 = repeat('0', 64)",
], ids=["later_writer", "row_removed", "manifest_gap", "manifest_hash",
        "partition_hash"])
def test_retry_with_changed_content_refuses_with_zero_mutations(recovery_db, mutation):
    """Writing over a later writer's rows is a new run, not a retry."""
    _run(recovery_db)
    _execute(recovery_db, mutation)
    stored = _stored(recovery_db)

    with pytest.raises(recovery.Refusal) as refused:
        _run(recovery_db)

    assert refused.value.reason == "content_changed_on_retry"
    assert _stored(recovery_db) == stored


def test_repeated_backfill_converges_with_published_at_unchanged(recovery_db):
    _run(recovery_db)
    _run(recovery_db)
    _execute(recovery_db, "UPDATE options_partition_revisions "
                          "SET published_at = clock_timestamp()")
    stored = _stored(recovery_db)

    third = _run(recovery_db)

    assert (third.committed, third.rows_written) == (False, {})
    assert _stored(recovery_db) == stored


def _calls_only():
    return {"captures": _captures("SPY", kind="calls_only")}


def _duplicates():
    return {"captures": _captures("SPY", kind="dup_differing")}


def _tampered():
    return {"captures": [replace(_captures("SPY")[0], body_sha256="0" * 64)]}


def _other_chain():
    return {"captures": [
        _altered_capture(lambda records: records[0].update(symbol="IWM"))]}


def _lossy():
    return {"captures": [
        _altered_capture(lambda records: records[0].update(volume="junk"))]}


def _late_dependent_date():
    return {"scope": replace(SCOPE, dependent_date=date(2026, 10, 20))}


@pytest.mark.parametrize("inputs, remove, reason", [
    (_calls_only, None, "incomplete_chain"),
    (_duplicates, None, "duplicate_contracts"),
    (_tampered, None, "source_hash_mismatch"),
    (_other_chain, None, "capture_identity_mismatch"),
    (_lossy, None, "lossy_normalisation"),
    (_late_dependent_date, None, "scope_mismatch"),
    (dict, "UPDATE daily_rates SET dgs3mo = 0.9", "rate_out_of_range"),
    (dict, "TRUNCATE TABLE market_data_intraday", "no_session_bars"),
    (dict, "TRUNCATE TABLE market_data_daily", "no_vix"),
    (dict, "TRUNCATE TABLE daily_vex", "insufficient_history"),
])
def test_negative_fixtures_exit_before_any_write(recovery_db, inputs, remove, reason):
    if remove:
        _execute(recovery_db, remove)
    untouched = _stored(recovery_db)

    with pytest.raises(recovery.Refusal) as refused:
        _run(recovery_db, **inputs())

    assert refused.value.reason == reason
    assert _stored(recovery_db) == untouched


def test_unknown_column_exits_before_any_write(recovery_db, monkeypatch):
    untouched = _stored(recovery_db)
    (frame,) = _frames("SPY")
    monkeypatch.setattr(recovery, "validate_captures",
                        lambda captures: [frame.assign(surprise=1)])

    with pytest.raises(recovery.Refusal) as refused:
        _run(recovery_db)

    assert refused.value.reason == "unknown_column"
    assert _stored(recovery_db) == untouched


def test_dependent_session_rows_have_gamma_context(recovery_db):
    _run(recovery_db)

    with recovery_db.connect() as other:
        for table in FEATURE_TABLES:
            rows, with_gamma = other.execute(sqlalchemy.text(
                f"SELECT count(*), count(total_gex) FROM {table} "
                "WHERE ticker = 'SPY' AND bar_date = :d"),
                {"d": DEPENDENT_DATE}).one()
            assert rows == with_gamma == (
                SESSION_BARS[table.removeprefix("strat_features_")]), table


def test_pre_write_rows_are_archived_before_the_transaction(recovery_db, seed):
    seed("daily_vex", [{"ticker": "SPY", "snapshot_date": SOURCE_DATE,
                        "total_vex": -1.0}])
    untouched = _stored(recovery_db)
    archived = {}

    def archive(blob_path, text):
        assert _stored(recovery_db) == untouched
        archived[blob_path] = text

    result = _run(recovery_db, archive=archive)

    prefix = f"options-recovery/{result.run_id}/pre-write"
    assert result.pre_write_backup == {
        table: sha256_hex(archived[f"{prefix}/{table}.json"].encode())
        for table in recovery.WRITE_SET}
    assert len(archived) == len(recovery.WRITE_SET)
    (row,) = json.loads(archived[f"{prefix}/daily_vex.json"])
    assert (row["ticker"], row["snapshot_date"], row["total_vex"]) == (
        "SPY", "2026-10-08", -1.0)
    assert row["computed_at"].endswith("Z")  # whole rows, bookkeeping included
    assert archived[f"{prefix}/etf_options_snapshots.json"] == "[]"

    # A retry must not put the recovered rows in the place of the backup.
    retry = _run(recovery_db, archive=lambda *args: pytest.fail("archived again"))
    assert retry.pre_write_backup == {}


def test_failed_backup_stops_the_run(recovery_db):
    untouched = _stored(recovery_db)

    def archive(blob_path, text):
        raise OSError("bucket unavailable")

    with pytest.raises(OSError, match="bucket unavailable"):
        _run(recovery_db, archive=archive)

    assert _stored(recovery_db) == untouched


def test_row_changed_after_its_backup_aborts_typed(recovery_db):
    def archive(blob_path, text):
        if blob_path.endswith("/etf_options_snapshots.json"):
            _insert_contract(recovery_db, 700.0)

    with pytest.raises(recovery.ScopeChangedError) as refused:
        _run(recovery_db, archive=archive)

    assert refused.value.table == "etf_options_snapshots"
    after = _stored(recovery_db)
    assert len(after["etf_options_snapshots"]) == 1
    assert after["options_partition_revisions"] == []


# ── ledger verification ───────────────────────────────────────────────

_LEDGER_ROW = 'options_partition_revisions ["SPY","2026-10-08"]'


def _verify(engine, run_id, *, ticker="SPY", bodies=None) -> recovery.VerifyReport:
    """The report of a process that ran nothing: the database and the archived
    bytes are all it gets."""
    recovery._REFLECTED_TABLES.clear()
    if bodies is None:
        bodies = {ticker: (_FIXTURES / f"{ticker.lower()}_2026-10-08_both.json"
                           ).read_bytes()}
    with engine.connect() as conn:
        return recovery.verify_ledger_row(
            conn, ticker=ticker, snapshot_date=SOURCE_DATE, run_id=run_id,
            archived_bodies=bodies)


def _committed_run_id(engine, **kwargs) -> str:
    result = _run(engine, **kwargs)
    assert result.committed
    return result.run_id


def _some_key(engine, table: str) -> str:
    with engine.connect() as conn:
        return conn.execute(sqlalchemy.text(
            "SELECT min(pk_json) FROM options_recovery_manifest "
            "WHERE table_name = :t"), {"t": table}).scalar_one()


def _report(*, run_id_ok=True, manifest_ok=True, live_rows_match=True,
            source_rows_ok=True, missing=(), extra=(), live_missing=(),
            mismatched=()) -> recovery.VerifyReport:
    return recovery.VerifyReport(
        run_id_ok=run_id_ok, manifest_ok=manifest_ok,
        live_rows_match=live_rows_match, source_rows_ok=source_rows_ok,
        missing=list(missing), extra=list(extra),
        live_missing=list(live_missing), mismatched=list(mismatched))


def _flags(report) -> tuple[bool, bool, bool, bool]:
    return (report.run_id_ok, report.manifest_ok, report.live_rows_match,
            report.source_rows_ok)


def test_verify_reproduces_run_id_manifest_and_source_hashes(recovery_db):
    _insert_contract(recovery_db, 1.0)  # so the manifest holds a deletion
    run_id = _committed_run_id(recovery_db)

    assert _verify(recovery_db, run_id) == _report()
    recovery.publish_revision(recovery_db, ticker="SPY",
                              snapshot_date=SOURCE_DATE, run_id=run_id)
    assert _verify(recovery_db, run_id) == _report()


def test_verify_each_ticker_of_a_run(recovery_db):
    scope = recovery.RunScope(("SPY", "IWM"), SOURCE_DATE, DEPENDENT_DATE)
    run_id = _committed_run_id(recovery_db, scope=scope)

    assert _verify(recovery_db, run_id) == _report()
    assert _verify(recovery_db, run_id, ticker="IWM") == _report()

    # Without its ledger row, one ticker's entries dangle in the other's report.
    _execute(recovery_db, "DELETE FROM options_partition_revisions "
                          "WHERE ticker = 'IWM'")
    report = _verify(recovery_db, run_id)
    assert _flags(report) == (True, False, True, True)
    assert report.extra and all('["ticker","IWM"]' in name for name in report.extra)


@pytest.mark.parametrize("table, source_rows_ok", [
    ("etf_options_snapshots", False), ("daily_vex", True)])
def test_verify_flags_tampered_manifest_hash(recovery_db, table, source_rows_ok):
    run_id = _committed_run_id(recovery_db)
    key = _some_key(recovery_db, table)
    _execute(recovery_db,
             "UPDATE options_recovery_manifest SET content_sha256_after = :h "
             "WHERE table_name = :t AND pk_json = :k", h="0" * 64, t=table, k=key)

    assert _verify(recovery_db, run_id) == _report(
        manifest_ok=False, live_rows_match=False, source_rows_ok=source_rows_ok,
        mismatched=sorted([f"{table} {key}", f"{_LEDGER_ROW} manifest_sha256",
                           f"{_LEDGER_ROW} partition_content_sha256"]))


def test_verify_flags_a_tampered_value_that_is_no_content_hash(recovery_db):
    run_id = _committed_run_id(recovery_db)
    _execute(recovery_db, "UPDATE options_recovery_manifest "
                          "SET model_rule = 'other' WHERE table_name = 'daily_vex'")

    assert _verify(recovery_db, run_id) == _report(
        manifest_ok=False, mismatched=[f"{_LEDGER_ROW} manifest_sha256"])


@pytest.mark.parametrize("header", [
    "jsonb_set(run_header, '{code_identity}', '\"other\"')",
    "run_header || '{\"published_at\": null}'",
    "'{}'",
])
def test_verify_flags_tampered_run_header(recovery_db, header):
    run_id = _committed_run_id(recovery_db)
    _execute(recovery_db,
             f"UPDATE options_partition_revisions SET run_header = {header}")

    # Nothing is read by a header that is not the run's.
    assert _verify(recovery_db, run_id) == _report(
        run_id_ok=False, manifest_ok=False, live_rows_match=False,
        source_rows_ok=False,
        mismatched=[f"{_LEDGER_ROW} run_header"])


def test_verify_flags_a_ledger_row_moved_to_another_partition(recovery_db):
    run_id = _committed_run_id(recovery_db)
    _execute(recovery_db, "UPDATE options_partition_revisions SET ticker = 'IWM'")

    report = _verify(recovery_db, run_id, ticker="IWM")

    assert _flags(report) == (False, False, False, False)


def test_verify_flags_dangling_manifest_row(recovery_db):
    run_id = _committed_run_id(recovery_db)
    _execute(recovery_db, "DELETE FROM options_partition_revisions")

    report = _verify(recovery_db, run_id)

    with recovery_db.connect() as conn:
        entries = conn.execute(sqlalchemy.text(
            "SELECT table_name || ' ' || pk_json FROM options_recovery_manifest"
        )).scalars().all()
    assert entries
    assert report == _report(
        run_id_ok=False, manifest_ok=False, live_rows_match=False,
        source_rows_ok=False,
        missing=[_LEDGER_ROW], extra=sorted(entries))


@pytest.mark.parametrize("table, source_rows_ok", [
    ("etf_options_snapshots", False), ("strat_features_4h", True)])
def test_verify_flags_missing_manifest_row(recovery_db, table, source_rows_ok):
    run_id = _committed_run_id(recovery_db)
    key = _some_key(recovery_db, table)
    _execute(recovery_db, "DELETE FROM options_recovery_manifest "
                          "WHERE table_name = :t AND pk_json = :k", t=table, k=key)

    report = _verify(recovery_db, run_id)

    assert report == _report(
        manifest_ok=False, live_rows_match=False, source_rows_ok=source_rows_ok,
        missing=[f"{table} {key}"],
        mismatched=[f"{_LEDGER_ROW} manifest_sha256",
                    f"{_LEDGER_ROW} partition_content_sha256"])


@pytest.mark.parametrize("key, live_rows_match", [
    ('[["ticker","SPY"],["snapshot_date","2026-10-07"]]', False),
    ("not a key", True),  # of no ticker, so not compared with the rows
])
def test_verify_flags_extra_manifest_row(recovery_db, key, live_rows_match):
    run_id = _committed_run_id(recovery_db)
    _execute(recovery_db,
             "INSERT INTO options_recovery_manifest SELECT run_id, table_name, "
             " :k, disposition, content_sha256_before, content_sha256_after, "
             " source_identity, pipeline, configuration_sha256, model_rule, "
             " artifact_sha256, code_identity FROM options_recovery_manifest "
             "WHERE table_name = 'daily_vex'", k=key)

    report = _verify(recovery_db, run_id)

    assert _flags(report) == (True, False, live_rows_match, True)
    assert (report.missing, report.extra, report.live_missing) == (
        [], [f"daily_vex {key}"], [])
    assert f"{_LEDGER_ROW} manifest_sha256" in report.mismatched


def test_verify_flags_resurrected_deleted_key(recovery_db):
    _insert_contract(recovery_db, 1.0)
    result = _run(recovery_db)
    (deleted,) = [e for e in result.manifest if e["disposition"] == "deleted"]
    _insert_contract(recovery_db, 1.0)

    assert _verify(recovery_db, result.run_id) == _report(
        live_rows_match=False,
        mismatched=[f"etf_options_snapshots {deleted['pk_json']}"])


@pytest.mark.parametrize("deleted_from", [
    "strat_features_4h", "etf_options_snapshots"])
def test_verify_tells_live_row_drift_from_a_broken_manifest(
        recovery_db, deleted_from):
    run_id = _committed_run_id(recovery_db)
    changed = _some_key(recovery_db, "daily_vex")
    gone = _some_key(recovery_db, deleted_from)
    _execute(recovery_db, "UPDATE daily_vex SET total_vex = total_vex + 1 "
                          "WHERE snapshot_date = :d", d=SOURCE_DATE)
    columns = dict(json.loads(gone))
    _execute(recovery_db, f"DELETE FROM {deleted_from} WHERE " + " AND ".join(
        f"{column} = :{column}" for column in columns), **columns)

    assert _verify(recovery_db, run_id) == _report(
        live_rows_match=False, live_missing=[f"{deleted_from} {gone}"],
        mismatched=[f"daily_vex {changed}"])


def test_verify_names_a_new_live_row_as_missing(recovery_db):
    run_id = _committed_run_id(recovery_db)
    _insert_contract(recovery_db, 1.0)

    report = _verify(recovery_db, run_id)

    assert _flags(report) == (True, True, False, True)
    (name,) = report.missing
    assert '["strike",1.0]' in name


def test_verify_flags_published_without_manifest(recovery_db):
    run_id = _committed_run_id(recovery_db)
    _execute(recovery_db, "DELETE FROM options_recovery_manifest")
    unpublished = _verify(recovery_db, run_id)
    recovery.publish_revision(recovery_db, ticker="SPY",
                              snapshot_date=SOURCE_DATE, run_id=run_id)

    report = _verify(recovery_db, run_id)

    assert _flags(report) == (True, False, False, False)
    assert report.mismatched == [f"{_LEDGER_ROW} manifest_sha256",
                                 f"{_LEDGER_ROW} partition_content_sha256",
                                 f"{_LEDGER_ROW} published_at"]
    assert unpublished.mismatched == report.mismatched[:2]
    assert len(report.missing) == sum(_table_counts(recovery_db).values())


def _table_counts(engine) -> dict[str, int]:
    with engine.connect() as conn:
        return _counts(conn)


def test_verify_flags_published_partition_hash_the_manifest_does_not_give(
        recovery_db):
    run_id = _committed_run_id(recovery_db)
    recovery.publish_revision(recovery_db, ticker="SPY",
                              snapshot_date=SOURCE_DATE, run_id=run_id)
    _execute(recovery_db, "UPDATE options_partition_revisions "
                          "SET partition_content_sha256 = :h", h="0" * 64)

    assert _verify(recovery_db, run_id) == _report(
        manifest_ok=False,
        mismatched=[f"{_LEDGER_ROW} partition_content_sha256",
                    f"{_LEDGER_ROW} published_at"])


@pytest.mark.parametrize("bodies, names", [
    ({}, {"missing": ["archived body SPY"]}),
    ({"SPY": b"V3ndorS3ntinel"}, {"mismatched": ["archived body SPY"]}),
])
def test_verify_flags_an_archive_that_is_not_the_recorded_one(
        recovery_db, bodies, names):
    run_id = _committed_run_id(recovery_db)

    assert _verify(recovery_db, run_id, bodies=bodies) == _report(
        source_rows_ok=False, **names)


def test_manifest_completeness_over_dispositions(recovery_db):
    # A partition a builder wrote: the rows of a run without its records.
    _run(recovery_db)
    for table in LEDGER_TABLES:
        _execute(recovery_db, f"DELETE FROM {table}")
    _insert_contract(recovery_db, 1.0)
    _execute(recovery_db, "UPDATE daily_vex SET total_vex = -1 "
                          "WHERE snapshot_date = :d", d=SOURCE_DATE)

    def live_keys():
        with recovery_db.connect() as conn:
            return {(tw.table, key) for tw in _plan(conn)
                    for key in recovery.scope_keys(conn, tw)}

    before = live_keys()
    run_id = _committed_run_id(recovery_db)
    after = live_keys()

    with recovery_db.connect() as conn:
        entries = conn.execute(sqlalchemy.text(
            "SELECT table_name, pk_json, disposition "
            "FROM options_recovery_manifest WHERE run_id = :r"), {"r": run_id}).all()
    keys = {kind: [(table, key) for table, key, disposition in entries
                   if disposition == kind]
            for kind in ("rewritten", "no_op", "deleted")}
    assert all(keys.values())
    assert sum(map(len, keys.values())) == len(entries) == len(before | after)
    assert set(keys["deleted"]) == before - after
    assert {*keys["rewritten"], *keys["no_op"]} == after
    assert _verify(recovery_db, run_id) == _report()


# ── unavailable markers ───────────────────────────────────────────────


def _mark(engine, **kwargs):
    kwargs.setdefault("captures", _captures("SPY", kind="calls_only"))
    return _run(engine, mark_unavailable=True, **kwargs)


def _source_date_levels(engine) -> list[dict]:
    with engine.connect() as conn:
        return [dict(row) for row in conn.execute(sqlalchemy.text(
            "SELECT * FROM gamma_levels_eod WHERE snapshot_date = :d"),
            {"d": SOURCE_DATE}).mappings()]


def test_mark_unavailable_writes_only_a_marker_and_ledger(recovery_db):
    _insert_contract(recovery_db, 1.0)  # the stored one-sided chain stays
    before = _stored(recovery_db)

    result = _mark(recovery_db)

    assert result.committed
    assert result.rows_written == {
        **dict.fromkeys(recovery.WRITE_SET, 0), "gamma_levels_eod": 1}
    (marker,) = _source_date_levels(recovery_db)
    assert marker.pop("computed_at") is not None
    assert {k: v for k, v in marker.items() if v is not None} == {
        "ticker": "SPY", "snapshot_date": SOURCE_DATE,
        "level_kind": "unavailable", "level_strike": 660,
        "tags": "unavailable_marker"}
    assert "total_gex" in marker and "regime" in marker

    after = _stored(recovery_db)
    changed = {table for table in after if after[table] != before[table]}
    assert changed == {"gamma_levels_eod", *LEDGER_TABLES}
    assert len(after["options_partition_revisions"]) == 1
    assert {(e["table_name"], e["disposition"], e["model_rule"])
            for e in result.manifest} == {
        ("etf_options_snapshots", "no_op",
         recovery.MODEL_RULES["etf_options_snapshots"]),
        ("gamma_levels_eod", "rewritten", recovery.MARKER_RULE)}


def test_mark_unavailable_dry_run_writes_nothing(recovery_db):
    untouched = _stored(recovery_db)

    assert not _mark(recovery_db, commit=False).committed

    assert _stored(recovery_db) == untouched


def test_mark_unavailable_needs_no_rate(recovery_db):
    """No value of a marker is computed from one."""
    _execute(recovery_db, "TRUNCATE TABLE daily_rates")

    assert _mark(recovery_db).committed


def test_mark_unavailable_retry_is_a_no_op(recovery_db):
    _mark(recovery_db)
    stored = _stored(recovery_db)

    retry = _mark(recovery_db)

    assert (retry.committed, retry.rows_written) == (False, {})
    assert _stored(recovery_db) == stored


def test_a_later_marker_replaces_the_earlier_one(recovery_db, seed):
    _seed_marker(seed)  # at another strike

    result = _mark(recovery_db)

    (marker,) = _source_date_levels(recovery_db)
    assert marker["level_strike"] == 660
    assert sorted(e["disposition"] for e in result.manifest) == [
        "deleted", "rewritten"]


def test_mark_unavailable_refuses_a_partition_with_levels(recovery_db, seed):
    """The loaders take a date's context from any one of its rows, so a marker
    beside a level would not reliably block the date."""
    seed("gamma_levels_eod", [
        {"ticker": "SPY", "snapshot_date": SOURCE_DATE, "level_kind": "king",
         "level_strike": 670.0, "total_gex": 1.0}])
    untouched = _stored(recovery_db)

    with pytest.raises(recovery.Refusal) as refused:
        _mark(recovery_db)

    assert refused.value.reason == "marker_beside_levels"
    assert _stored(recovery_db) == untouched


@pytest.mark.parametrize("builder", [strat, p7], ids=["strat", "p7"])
def test_marker_blocks_older_snapshot_for_both_builders(recovery_db, builder):
    older = date(2026, 10, 6)

    def context():
        """The dependent session's rows as the builder's own loaders and
        context step give them."""
        bars = pd.DataFrame({"bar_date": [DEPENDENT_DATE] * 2,
                             "close": [670.0, 671.0]})
        return builder._add_context(
            bars, "SPY", builder._load_vix_per_date(recovery_db),
            builder._load_gamma_levels(recovery_db, "SPY"), pd.DataFrame(),
            (1e8, 2e8), (-2e8, -1e8))

    # The older snapshot is complete, and the newest one before the mark.
    _execute(recovery_db, "DELETE FROM gamma_levels_eod WHERE snapshot_date > :d",
             d=older)
    _execute(recovery_db, "UPDATE gamma_levels_eod SET total_gex = 5e8, "
             "gamma_balance_price = 661, gamma_flip = 662 "
             "WHERE snapshot_date = :d", d=older)
    unmarked = context()
    assert (unmarked["total_gex"] == 5e8).all()
    assert (unmarked["gamma_regime"] == "positive_gamma").all()

    _mark(recovery_db)

    marked = context()
    assert len(marked) == 2
    for column in ("total_gex", "gamma_balance_price", "gamma_flip",
                   "distance_to_king_pct", "distance_to_gate_pct"):
        assert marked[column].isna().all(), column
    assert (marked["gamma_regime"] == "unknown").all()


def _seed_partial_partition(engine) -> None:
    """What the nightly builders leave of a one-sided date: a contract and a
    daily row, which a marker run records without touching them."""
    _insert_contract(engine, 1.0)
    _execute(engine, "INSERT INTO daily_vex (ticker, snapshot_date, total_vex) "
                     "VALUES ('SPY', :d, -1)", d=SOURCE_DATE)


def test_marker_run_is_never_published(recovery_db):
    _seed_partial_partition(recovery_db)
    run_id = _mark(recovery_db).run_id
    stored = _stored(recovery_db)

    with pytest.raises(recovery.Refusal) as refused:
        recovery.publish_revision(recovery_db, ticker="SPY",
                                  snapshot_date=SOURCE_DATE, run_id=run_id)

    assert refused.value.reason == "marker_run_not_publishable"
    assert _stored(recovery_db) == stored
    assert _visible(recovery_db) == Visibility.unavailable("unpublished")
    # So a retry of it has no publication outstanding.
    assert _mark(recovery_db).awaiting_publication is False


def test_another_marker_run_on_a_marked_partition_refuses(recovery_db):
    _mark(recovery_db)
    stored = _stored(recovery_db)

    with pytest.raises(recovery.Refusal) as refused:
        _mark(recovery_db, captures=_later("SPY", kind="calls_only"))

    assert refused.value.reason == "partition_already_recorded"
    assert _stored(recovery_db) == stored


def test_marker_run_on_a_recovered_partition_refuses(recovery_db):
    _run(recovery_db)
    stored = _stored(recovery_db)

    with pytest.raises(recovery.Refusal) as refused:
        _mark(recovery_db)

    assert refused.value.reason == "partition_already_recorded"
    assert _stored(recovery_db) == stored


def test_marker_run_of_more_tickers_is_superseded_only_as_a_whole(recovery_db):
    """Its manifest is one: taking one ticker's rows out of it would leave the
    other ticker's ledger row without the manifest it hashes."""
    both = recovery.RunScope(("SPY", "IWM"), SOURCE_DATE, DEPENDENT_DATE)
    calls = [replace(c, body=body, body_sha256=sha256_hex(body))
             for c in _captures("SPY", "IWM") for body in [_calls_of(c)]]
    marker = _mark(recovery_db, scope=both, captures=calls)
    stored = _stored(recovery_db)

    with pytest.raises(recovery.Refusal) as refused:
        _run(recovery_db)
    assert refused.value.reason == "marker_run_spans_other_tickers"
    assert _stored(recovery_db) == stored

    result = _run(recovery_db, scope=both)
    assert result.committed
    assert _superseded(result) == {
        "SPY": [marker.run_id], "IWM": [marker.run_id]}
    assert {row[0] for row in _ledger_runs(recovery_db)} == {result.run_id}


def _calls_of(capture) -> bytes:
    payload = json.loads(capture.body)
    payload["data"] = [r for r in payload["data"] if r["type"] == "call"]
    return json.dumps(payload).encode()


def _ledger_runs(engine) -> list:
    with engine.connect() as conn:
        return conn.execute(sqlalchemy.text(
            "SELECT run_id FROM options_partition_revisions UNION ALL "
            "SELECT DISTINCT run_id FROM options_recovery_manifest")).all()


def _superseded(result) -> dict[str, list[str]]:
    """The superseded runs each ticker's deleted marker names."""
    return {
        dict(json.loads(e["pk_json"]))["ticker"]:
            e["source_identity"]["superseded_runs"]
        for e in result.manifest if "superseded_runs" in e["source_identity"]}


def test_recovery_supersedes_the_marker_run(recovery_db):
    _seed_partial_partition(recovery_db)
    marker = _mark(recovery_db)
    marked = _stored(recovery_db)
    assert not _run(recovery_db, commit=False).committed
    assert _stored(recovery_db) == marked

    result = _run(recovery_db)

    assert result.committed
    assert _superseded(result) == {"SPY": [marker.run_id]}
    assert [row[0] for row in _ledger_runs(recovery_db)] == [result.run_id] * 2
    assert _verify(recovery_db, result.run_id) == _report()
    assert _visible(recovery_db) == Visibility.unavailable("unpublished")
    published = recovery.publish_revision(
        recovery_db, ticker="SPY", snapshot_date=SOURCE_DATE,
        run_id=result.run_id)
    assert _visible(recovery_db, published) == Visibility.ok()
    # The superseded run is gone, so repeating it does not bring it back.
    with pytest.raises(recovery.Refusal) as refused:
        _mark(recovery_db)
    assert refused.value.reason == "partition_already_recorded"
    assert _run(recovery_db).rows_written == {}


def test_recovery_refuses_a_marker_run_whose_marker_is_gone(recovery_db):
    """There is then no manifest entry to record the superseded run on."""
    _mark(recovery_db)
    _execute(recovery_db, "DELETE FROM gamma_levels_eod "
                          "WHERE level_kind = 'unavailable'")
    stored = _stored(recovery_db)

    with pytest.raises(recovery.Refusal) as refused:
        _run(recovery_db)

    assert refused.value.reason == "superseded_marker_missing"
    assert _stored(recovery_db) == stored


def test_successful_recovery_removes_the_marker(recovery_db):
    marker_run = _mark(recovery_db).run_id

    result = _run(recovery_db)

    assert result.committed
    kinds = [row["level_kind"] for row in _source_date_levels(recovery_db)]
    assert kinds and recovery.MARKER_LEVEL_KIND not in kinds
    (marker,) = [e for key, e in _entries(result, "gamma_levels_eod").items()
                 if f'"{recovery.MARKER_LEVEL_KIND}"' in key]
    assert (marker["disposition"], marker["content_sha256_after"]) == ("deleted", None)
    assert marker["content_sha256_before"] is not None
    assert marker["source_identity"] == {
        **_header(_captures("SPY"))["sources"][0], "superseded_runs": [marker_run]}
    assert _verify(recovery_db, result.run_id) == _report()


def test_verify_checks_a_marker_run_against_its_archived_bytes(recovery_db):
    _insert_contract(recovery_db, 1.0)  # recorded, but not from this capture
    run_id = _mark(recovery_db).run_id
    bodies = {"SPY": _captures("SPY", kind="calls_only")[0].body}

    assert _verify(recovery_db, run_id, bodies=bodies) == _report()

    _execute(recovery_db, "UPDATE options_recovery_manifest "
             "SET content_sha256_after = repeat('0', 64) "
             "WHERE table_name = 'gamma_levels_eod'")
    assert _flags(_verify(recovery_db, run_id, bodies=bodies)) == (
        True, False, False, False)
