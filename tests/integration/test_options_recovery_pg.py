"""Real-SQL tests for the options chain recovery path (FEAT-OPTION-001).

Run against an ephemeral Postgres loaded with `gcp/schema.sql`; see
`tests/integration/conftest.py`.
"""
from __future__ import annotations

import json
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest
import sqlalchemy

from gcp import options_chain_recovery as recovery
from gcp.database import upsert_dataframe_on
from gcp.research.p2_build_gamma_levels import CREATE_TABLE_SQL, _process_one_day
from gcp.research.strat_engine.strat_data_builder import FOUR_H_DDL
from lib.eastern_time import eastern_index_to_utc
from lib.features.flow_direction import compute_daily_greeks_frame
from lib.options_greeks import get_rate_and_yield
from lib.options_revisions import (
    manifest_sha256,
    partition_content_sha256,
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
        nightly = compute_daily_greeks_frame(
            recovery.OpenConnectionEngine(conn), "SPY",
            SOURCE_DATE.isoformat(), SOURCE_DATE.isoformat()).iloc[0]
        # Not to the last bit: its sums follow the order the rows are stored in.
        assert (greeks.vanna, greeks.charm) == pytest.approx(
            (nightly["vanna"], nightly["charm"]), rel=1e-12)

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
    seed("gamma_levels_eod", [
        {"ticker": "SPY", "snapshot_date": SOURCE_DATE,
         "level_kind": "unavailable", "level_strike": 665.0}])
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
        # A marker is not one of the builder's levels: also kept.
        assert conn.execute(sqlalchemy.text(
            "SELECT count(*) FROM gamma_levels_eod "
            "WHERE level_kind = 'unavailable'")).scalar_one() == 1
        for table in ("daily_vex", "strat_features_4h"):
            assert conn.execute(sqlalchemy.text(
                f"SELECT min(computed_at) > '2020-01-02' FROM {table}")).scalar_one(), table
        assert conn.execute(sqlalchemy.text(
            "SELECT count(*) FROM strat_features_4h")).scalar_one() == 2
        assert conn.execute(sqlalchemy.text(
            "SELECT count(*) FROM daily_vex WHERE total_vex = -1.0")).scalar_one() == 0
        transaction.rollback()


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
    assert row["partition_content_sha256"] == result.partition_content_sha256
    assert row["manifest_sha256"] == result.manifest_sha256

    # The stored rows alone reproduce both hashes and name every live row.
    assert manifest_sha256(manifest) == result.manifest_sha256
    assert partition_content_sha256(
        e["content_sha256_after"] for e in manifest) == result.partition_content_sha256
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
            "SELECT ticker, run_id, manifest_sha256 "
            "FROM options_partition_revisions ORDER BY 1")).all()
    assert [tuple(r) for r in rows] == [
        (ticker, result.run_id, result.manifest_sha256) for ticker in ("IWM", "SPY")]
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


def test_stale_eod_contracts_are_deleted_and_other_rows_kept(recovery_db, seed):
    _insert_contract(recovery_db, 1.0)
    _insert_contract(recovery_db, 2.0, session="REALTIME", ts="2026-10-08T15:00:00Z")
    seed("gamma_levels_eod", [
        {"ticker": "SPY", "snapshot_date": SOURCE_DATE,
         "level_kind": "unavailable", "level_strike": 665.0}])

    result = _run(recovery_db)

    with recovery_db.connect() as other:
        kept = other.execute(sqlalchemy.text(
            "SELECT market_session, count(*), min(strike) "
            "FROM etf_options_snapshots GROUP BY 1 ORDER BY 1")).all()
    assert [tuple(r) for r in kept] == [("EOD", 8, 665.0), ("REALTIME", 1, 2.0)]
    snapshots = _entries(result, "etf_options_snapshots")
    (deleted,) = [e for e in snapshots.values() if e["disposition"] == "deleted"]
    assert '["strike",1.0]' in deleted["pk_json"]
    assert deleted["content_sha256_before"] and deleted["content_sha256_after"] is None
    for entries, key in ((snapshots, '["strike",2.0]'),
                         (_entries(result, "gamma_levels_eod"), '"unavailable"')):
        (entry,) = [e for pk, e in entries.items() if key in pk]
        assert entry["disposition"] == "no_op"
        assert entry["content_sha256_before"] == entry["content_sha256_after"]
    # The deletion is part of the recorded run, so a retry is still a no-op.
    assert _run(recovery_db).rows_written == {}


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


def _uneven(records: list[dict]) -> None:
    """Values whose sums round by their order, and whose deltas tie."""
    for i, record in enumerate(records):
        record.update(expiration="2026-10-16", implied_volatility=f"0.1{i}7",
                      open_interest=str(1000 + 333 * i))
        record["delta"] = "0.40000" if record["type"] == "call" else "-0.30000"


def test_computed_rows_do_not_depend_on_the_order_the_source_is_stored_in(
        recovery_db):
    captures = [_altered_capture(_uneven)]
    first = _run(recovery_db, captures=captures)
    computed = [_entries(first, table) for table in DAILY_TABLES]

    for order in ("strike DESC, option_type", "option_type, strike",
                  "implied_volatility DESC"):
        with recovery_db.begin() as other:
            # An update moves the row, so this stores them in the order given.
            for row_id in other.execute(sqlalchemy.text(
                    f"SELECT id FROM etf_options_snapshots ORDER BY {order}"
                    )).scalars().all():
                other.execute(sqlalchemy.text(
                    "UPDATE etf_options_snapshots SET inserted_at = now() "
                    "WHERE id = :id"), {"id": row_id})

        retry = _run(recovery_db, captures=captures)

        assert retry.rows_written == {}
        assert [_entries(retry, table) for table in DAILY_TABLES] == computed

    with recovery_db.connect() as other:  # the builders' stand-in is gone
        assert other.execute(sqlalchemy.text(
            "SELECT count(*) FROM pg_class "
            "WHERE relname = 'etf_options_snapshots'")).scalar_one() == 1


def test_retry_with_changed_content_refuses_with_zero_mutations(
        recovery_db, monkeypatch):
    """The header names the capture's hash, so other bytes are another run: the
    same run changes content only when what it computes does."""
    _run(recovery_db)
    stored = _stored(recovery_db)
    (altered,) = recovery.validate_captures(
        [_altered_capture(lambda records: records[0].update(volume="999"))])
    monkeypatch.setattr(recovery, "validate_captures", lambda captures: [altered])

    with pytest.raises(recovery.Refusal) as refused:
        _run(recovery_db)

    assert refused.value.reason == "content_changed_on_retry"
    assert _stored(recovery_db) == stored


@pytest.mark.parametrize("mutation", [
    "UPDATE etf_options_snapshots SET last_price = 99 WHERE strike = 665",
    "DELETE FROM strat_features_4h",
    "DELETE FROM options_recovery_manifest WHERE table_name = 'daily_vex'",
    "UPDATE options_partition_revisions SET manifest_sha256 = repeat('0', 64)",
], ids=["later_writer", "row_removed", "manifest_gap", "ledger_tampered"])
def test_retry_never_rewrites_what_changed_since_the_run(recovery_db, mutation):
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
