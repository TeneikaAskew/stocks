"""Real-SQL tests for the options chain recovery path (FEAT-OPTION-001).

Run against an ephemeral Postgres loaded with `gcp/schema.sql`; see
`tests/integration/conftest.py`.
"""
from __future__ import annotations

from datetime import date, timedelta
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
from lib.options_revisions import row_content_sha256, typed_row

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
