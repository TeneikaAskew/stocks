"""Real-SQL tests for the publication step, the visibility and the as-of readers
of the options revision ledger (FEAT-OPTION-001).

Run against an ephemeral Postgres loaded with `gcp/schema.sql`; see
`tests/integration/conftest.py`.
"""
from __future__ import annotations

import logging
import traceback
from dataclasses import replace
from datetime import date, datetime, timedelta

import pandas as pd
import pytest
import sqlalchemy

from gcp import options_chain_recovery as recovery
from lib import options_revisions
from lib.eastern_time import as_eastern_time, utc_now
from lib.options_exec_backtest import iv_lookup
from lib.options_exec_backtest.iv_lookup import IVLookup
from lib.options_revisions import (
    Visibility,
    read_partition_as_of,
    revision_visible,
)
from tests.integration.test_options_recovery_pg import (  # noqa: F401 (fixture)
    COMPUTED_AT,
    DEPENDENT_DATE,
    LEDGER_TABLES,
    SOURCE_DATE,
    _altered_capture,
    _calls_only,
    _captures,
    _duplicates,
    _execute,
    _frames,
    _header,
    _insert_contract,
    _late_dependent_date,
    _lossy,
    _other_chain,
    _run,
    _stored,
    _tampered,
    recovery_db,
)

UNPUBLISHED = Visibility.unavailable("unpublished")


def _wall_time(engine) -> datetime:
    with engine.connect() as other:
        return other.execute(sqlalchemy.text("SELECT clock_timestamp()")).scalar_one()


def _visible(engine, as_of: datetime, ticker: str = "SPY") -> Visibility:
    """What a reader on a new connection is told."""
    with engine.connect() as other:
        return revision_visible(other, ticker, SOURCE_DATE, as_of)


def _publish(engine, run_id: str, ticker: str = "SPY") -> datetime:
    return recovery.publish_revision(
        engine, ticker=ticker, snapshot_date=SOURCE_DATE, run_id=run_id)


def _insert_revision(engine, run_id: str, published_at: datetime | None) -> None:
    _execute(
        engine,
        "INSERT INTO options_partition_revisions (ticker, snapshot_date, run_id, "
        " run_header, captured_at, computed_at, published_at, "
        " partition_content_sha256, manifest_sha256) "
        "VALUES ('SPY', :d, :r, '{}', :c, :c, :p, :h, :h)",
        d=SOURCE_DATE, r=run_id, c=COMPUTED_AT, p=published_at, h="0" * 64)


def test_open_recovery_transaction_publishes_nothing(recovery_db):
    untouched = _stored(recovery_db)
    cutoffs = []

    def before_commit(conn):
        # Everything is written on the recovery's connection, nothing committed.
        assert conn.execute(sqlalchemy.text(
            "SELECT count(*) FROM options_partition_revisions")).scalar_one() == 1
        assert _stored(recovery_db) == untouched
        cutoffs.append(_wall_time(recovery_db))

    sqlalchemy.event.listen(recovery_db, "commit", before_commit)
    try:
        result = _run(recovery_db)
    finally:
        sqlalchemy.event.remove(recovery_db, "commit", before_commit)

    assert result.committed is True
    (cutoff,) = cutoffs
    for as_of in (cutoff, _wall_time(recovery_db), utc_now() + timedelta(days=365)):
        assert _visible(recovery_db, as_of) == UNPUBLISHED

    published = _publish(recovery_db, result.run_id)

    assert cutoff < published
    assert _visible(recovery_db, cutoff) == Visibility.unavailable(
        "before_publication")
    assert _visible(recovery_db, _wall_time(recovery_db)) == Visibility.ok()


def test_published_at_is_at_or_after_commit_return(recovery_db):
    result = _run(recovery_db)
    committed = _wall_time(recovery_db)

    published = _publish(recovery_db, result.run_id)

    assert committed < published < _wall_time(recovery_db)
    assert published.utcoffset() == timedelta(0)
    assert _visible(recovery_db, published) == Visibility.ok()
    assert _visible(recovery_db, as_eastern_time(published)) == Visibility.ok()
    assert _visible(recovery_db, published - timedelta(microseconds=1)) == (
        Visibility.unavailable("before_publication"))


def test_phase_two_is_idempotent(recovery_db):
    run_id = _run(recovery_db).run_id
    published = _publish(recovery_db, run_id)
    stored = _stored(recovery_db)

    assert _publish(recovery_db, run_id) == published
    assert _stored(recovery_db) == stored


def test_publication_touches_only_the_named_revision(recovery_db):
    _insert_revision(recovery_db, "a" * 64, None)
    _insert_revision(recovery_db, "b" * 64, None)

    published = _publish(recovery_db, "a" * 64)

    with recovery_db.connect() as other:
        rows = other.execute(sqlalchemy.text(
            "SELECT run_id, published_at FROM options_partition_revisions "
            "ORDER BY 1")).all()
    assert [tuple(row) for row in rows] == [("a" * 64, published), ("b" * 64, None)]
    # One published revision does not make an unpublished rewrite visible.
    assert _visible(recovery_db, _wall_time(recovery_db)) == UNPUBLISHED


def test_publication_without_a_ledger_row_refuses(recovery_db):
    run_id = _run(recovery_db).run_id
    stored = _stored(recovery_db)

    for wrong in ({"ticker": "IWM"}, {"run_id": "0" * 64}):
        with pytest.raises(recovery.Refusal) as refused:
            _publish(recovery_db, **{"run_id": run_id, **wrong})
        assert refused.value.reason == "no_ledger_row"

    assert _stored(recovery_db) == stored


def test_unrepaired_partition_is_visible(recovery_db):
    _run(recovery_db)

    assert _visible(recovery_db, utc_now(), ticker="IWM") == Visibility.ok()


def test_conflicting_ledger_is_unavailable(recovery_db):
    for run_id in ("a" * 64, "b" * 64):
        _insert_revision(recovery_db, run_id, COMPUTED_AT)

    assert _visible(recovery_db, COMPUTED_AT) == Visibility.unavailable(
        "conflicting_ledger")


class _BrokenConnection:
    def execute(self, *args, **kwargs):
        raise sqlalchemy.exc.OperationalError("SELECT s3ntinel", {}, Exception("s3ntinel"))


def test_unreadable_ledger_is_unavailable(recovery_db, caplog):
    unreadable = Visibility.unavailable("ledger_unreadable")

    assert revision_visible(
        _BrokenConnection(), "SPY", SOURCE_DATE, COMPUTED_AT) == unreadable
    with recovery_db.connect() as conn:
        conn.execute(sqlalchemy.text("SET LOCAL search_path TO pg_temp"))
        assert revision_visible(conn, "SPY", SOURCE_DATE, COMPUTED_AT) == unreadable

    records = [r for r in caplog.records if r.name == "lib.options_revisions"]
    assert [r.getMessage() for r in records] == [
        "options_revisions: ledger unreadable for SPY 2026-10-08"] * 2
    assert all(r.levelno == logging.ERROR and r.exc_info is None for r in records)


# ── refusals ──────────────────────────────────────────────────────────


def _other_header():
    return {"header": _header(_captures("IWM"))}


def _bad_text():
    return {"captures": [_altered_capture(
        lambda records: records[0].update(contractID="\ud800"))]}


def _long_symbol():
    return {"captures": [_altered_capture(
        lambda records: records[0].update(contractID="x" * 60))]}


@pytest.mark.parametrize("inputs, arrange, reason", [
    (_other_header, None, "header_mismatch"),
    (_calls_only, None, "incomplete_chain"),
    (_duplicates, None, "duplicate_contracts"),
    (_tampered, None, "source_hash_mismatch"),
    (_other_chain, None, "capture_identity_mismatch"),
    (_lossy, None, "lossy_normalisation"),
    (_bad_text, None, "lossy_normalisation"),
    (_late_dependent_date, None, "scope_mismatch"),
    (dict, "UPDATE daily_rates SET dgs3mo = 0.9", "rate_out_of_range"),
    (dict, "TRUNCATE TABLE market_data_intraday", "no_session_bars"),
    (dict, "TRUNCATE TABLE market_data_daily", "no_vix"),
    (dict, "DELETE FROM gamma_levels_eod WHERE snapshot_date < '2026-10-08'",
     "insufficient_history"),
    # A kind the recovery does not own: it deletes markers and its own levels first.
    (dict, "INSERT INTO gamma_levels_eod "
           "(ticker, snapshot_date, level_kind, level_strike) "
           "VALUES ('SPY', '2026-10-08', 'foreign', 665)",
     "missing_gamma_context"),
    (_long_symbol, None, "database_error"),
])
def test_refusal_paths_make_zero_mutations(recovery_db, inputs, arrange, reason):
    _seed_other_rows(recovery_db)
    if arrange:
        _execute(recovery_db, arrange)
    before = _stored(recovery_db)

    with pytest.raises(recovery.Refusal) as refused:
        _run(recovery_db, **inputs())

    assert refused.value.reason == reason
    _assert_untouched(recovery_db, before)


def test_unknown_column_and_missing_levels_make_zero_mutations(
        recovery_db, monkeypatch):
    _seed_other_rows(recovery_db)
    before = _stored(recovery_db)
    (frame,) = _frames("SPY")

    for name, stand_in, reason in (
            ("validate_captures", lambda captures: [frame.assign(surprise=1)],
             "unknown_column"),
            ("_process_one_day", lambda *args: [], "no_gamma_levels")):
        with monkeypatch.context() as patch:
            patch.setattr(recovery, name, stand_in)
            with pytest.raises(recovery.Refusal) as refused:
                _run(recovery_db)
        assert refused.value.reason == reason
        _assert_untouched(recovery_db, before)


def test_scope_refusals_keep_the_competitor_row(recovery_db, monkeypatch):
    _seed_other_rows(recovery_db)
    with_competitor = {}

    def compete(commit_row):
        before = _stored(recovery_db)
        commit_row()
        with_competitor.update(_stored(recovery_db))
        assert with_competitor != before

    with pytest.raises(recovery.ScopeChangedError):
        _run(recovery_db, after_validate=lambda: compete(
            lambda: _insert_contract(recovery_db, 700.0)))
    _assert_untouched(recovery_db, with_competitor)

    plan_write_set = recovery.plan_write_set

    def planned(*args):
        first, *rest = plan_write_set(*args)

        def writer(conn):
            compete(lambda: _execute(
                recovery_db, "INSERT INTO daily_vex (ticker, snapshot_date) "
                             "VALUES ('SPY', '2026-10-12')"))
            return first.writer(conn)
        return [replace(first, writer=writer), *rest]

    monkeypatch.setattr(recovery, "plan_write_set", planned)
    with pytest.raises(recovery.Refusal) as refused:
        _run(recovery_db)
    assert refused.value.reason == "unrelated_rows_changed"
    _assert_untouched(recovery_db, with_competitor)


def _seed_other_rows(engine) -> None:
    """Rows a run would replace, and one of a ticker outside its scope."""
    _insert_contract(engine, 1.0)
    _execute(engine, "INSERT INTO daily_vex (ticker, snapshot_date, total_vex) "
                     "VALUES ('SPY', :d, -1), ('IWM', :d, -2)", d=SOURCE_DATE)


def _assert_untouched(engine, expected) -> None:
    stored = _stored(engine)
    assert stored == expected
    assert all(stored[table] == [] for table in LEDGER_TABLES)


def test_driver_encoding_error_is_a_database_error_without_its_text(
        recovery_db, monkeypatch):
    """The capture check refuses such text first; the boundary still holds for
    text that reaches the driver another way."""
    before = _stored(recovery_db)
    (frame,) = _frames("SPY")
    symbols = ["s3ntinel\ud800", *frame["contract_symbol"].iloc[1:]]
    monkeypatch.setattr(recovery, "validate_captures",
                        lambda captures: [frame.assign(contract_symbol=symbols)])

    with pytest.raises(recovery.Refusal) as refused:
        _run(recovery_db)

    error = refused.value
    assert (str(error), error.sqlstate) == ("database_error", None)
    assert error.__cause__ is None and error.__context__ is None
    assert "s3ntinel" not in "".join(traceback.format_exception(error))
    _assert_untouched(recovery_db, before)
    # The driver stopped mid-message: that connection is not handed out again.
    monkeypatch.undo()
    assert _run(recovery_db).committed is True


# ── as-of readers ─────────────────────────────────────────────────────

SNAPSHOTS = "etf_options_snapshots"
MUTATED = Visibility.unavailable("unrecorded_mutation")
_CHANGE_ONE = f"UPDATE {SNAPSHOTS} SET last_price = 99 WHERE strike = 665"


@pytest.fixture
def published_db(recovery_db):
    """A committed and published SPY recovery that deleted one stale contract."""
    _insert_contract(recovery_db, 1.0)
    _publish(recovery_db, _run(recovery_db).run_id)
    return recovery_db


def _read(engine, table: str = SNAPSHOTS, *, ticker: str = "SPY", as_of=None):
    """An as-of read of every row of the partition."""
    condition, params = recovery._partition(
        table, recovery.RunScope((ticker,), SOURCE_DATE, DEPENDENT_DATE))
    return read_partition_as_of(
        engine, ticker=ticker, snapshot_date=SOURCE_DATE,
        as_of=as_of or _wall_time(engine), table=table,
        pk_cols=recovery._KEY_COLS[table],
        select_sql=f"SELECT * FROM {table} WHERE {condition}", params=params)


def _assert_hidden(read, visibility=MUTATED) -> None:
    assert (read.visibility, read.frame) == (visibility, None)


def _last_prices(engine) -> list:
    with engine.connect() as other:
        return other.execute(sqlalchemy.text(
            f"SELECT last_price FROM {SNAPSHOTS} WHERE strike = 665")).scalars().all()


def test_reader_scopes_and_keys_are_the_recovery_s(recovery_db):
    scope = recovery.RunScope(("SPY",), SOURCE_DATE, DEPENDENT_DATE)
    for table in recovery.WRITE_SET:
        condition, params = recovery._partition(table, scope)
        assert options_revisions._partition_condition(table) == (
            condition.replace("ANY(:tickers)", ":t")
            .replace(":d", ":dependent" if params["d"] == DEPENDENT_DATE else ":d"))
    assert iv_lookup._SNAPSHOT_KEY == recovery._KEY_COLS[SNAPSHOTS]


def test_every_table_of_a_two_ticker_run_validates(recovery_db):
    scope = recovery.RunScope(("SPY", "IWM"), SOURCE_DATE, DEPENDENT_DATE)
    result = _run(recovery_db, scope=scope)
    for ticker in scope.tickers:
        _publish(recovery_db, result.run_id, ticker)

    read = {}
    for table in recovery.WRITE_SET:
        for ticker in scope.tickers:
            answer = _read(recovery_db, table, ticker=ticker)
            assert (answer.visibility, answer.run_id) == (
                Visibility.ok(), result.run_id), (table, ticker)
            assert set(answer.frame["ticker"]) == {ticker}
            read[table] = read.get(table, 0) + len(answer.frame)
    assert read == result.rows_written


def test_unrepaired_partition_is_read_without_a_manifest(recovery_db):
    _insert_contract(recovery_db, 700.0)

    read = _read(recovery_db)

    assert (read.visibility, read.run_id) == (Visibility.ok(), None)
    assert read.frame["strike"].tolist() == [700.0]


def test_unpublished_and_earlier_clocks_read_nothing(recovery_db):
    before = _wall_time(recovery_db)
    run_id = _run(recovery_db).run_id
    _assert_hidden(_read(recovery_db), UNPUBLISHED)

    _publish(recovery_db, run_id)

    _assert_hidden(_read(recovery_db, as_of=before),
                   Visibility.unavailable("before_publication"))


def test_changed_value_under_unchanged_key_is_unrecorded_mutation(published_db):
    assert len(_read(published_db).frame) == 8

    _execute(published_db, _CHANGE_ONE)

    _assert_hidden(_read(published_db))
    # Validation is per consumed table: the others are still the recorded ones.
    assert _read(published_db, "daily_vex").visibility == Visibility.ok()


def test_new_key_is_unrecorded_mutation(published_db):
    _insert_contract(published_db, 700.0)

    _assert_hidden(_read(published_db))


def test_missing_key_is_unrecorded_mutation(published_db):
    _execute(published_db, f"DELETE FROM {SNAPSHOTS} WHERE strike = 665")

    _assert_hidden(_read(published_db))


def test_resurrected_deleted_key_is_unrecorded_mutation(published_db):
    _insert_contract(published_db, 1.0)

    _assert_hidden(_read(published_db))


def test_key_payload_reassignment_is_unrecorded_mutation(published_db):
    """Two rows swap their whole contents: the same keys and the same hashes."""
    with published_db.connect() as other:
        columns = [c["name"] for c in sqlalchemy.inspect(other).get_columns(SNAPSHOTS)]
        first, second = other.execute(sqlalchemy.text(
            f"SELECT id FROM {SNAPSHOTS} ORDER BY strike, option_type LIMIT 2"
        )).scalars().all()
    content = [c for c in columns
               if c not in (*recovery._KEY_COLS[SNAPSHOTS], "id", "inserted_at")]
    before = _stored(published_db)[SNAPSHOTS]

    _execute(
        published_db,
        f"UPDATE {SNAPSHOTS} a SET " + ", ".join(f"{c} = b.{c}" for c in content)
        + f" FROM {SNAPSHOTS} b WHERE (a.id, b.id) IN ((:x, :y), (:y, :x))",
        x=first, y=second)

    assert _stored(published_db)[SNAPSHOTS] != before
    _assert_hidden(_read(published_db))


def test_bookkeeping_change_is_not_a_mutation(published_db):
    _execute(published_db, f"UPDATE {SNAPSHOTS} SET inserted_at = now()")

    assert _read(published_db).visibility == Visibility.ok()


@pytest.mark.parametrize("gap", ["", " WHERE table_name = 'etf_options_snapshots'"])
def test_published_revision_without_its_manifest_is_unrecorded_mutation(
        published_db, gap):
    _execute(published_db, "DELETE FROM options_recovery_manifest" + gap)

    _assert_hidden(_read(published_db))
    # Nor does an empty partition match a revision that recorded nothing.
    _execute(published_db, f"DELETE FROM {SNAPSHOTS}")
    _assert_hidden(_read(published_db))


def _change_after(engine, statement_part: str, sql: str):
    """Commit *sql* on a second connection once the reader has run its first
    statement that contains *statement_part*."""
    committed = []

    def compete(conn, cursor, statement, parameters, context, executemany):
        if statement_part in statement and not committed:
            committed.append(statement)
            _execute(engine, sql)

    sqlalchemy.event.listen(engine, "after_cursor_execute", compete)
    return committed, lambda: sqlalchemy.event.remove(
        engine, "after_cursor_execute", compete)


@pytest.mark.parametrize("statement_part", [
    "FROM options_partition_revisions", "FROM options_recovery_manifest"],
    ids=["before_validation", "after_validation"])
def test_competitor_commit_after_snapshot_start_is_invisible(
        published_db, statement_part):
    validated = _read(published_db).frame
    as_of = _wall_time(published_db)
    committed, stop = _change_after(published_db, statement_part, _CHANGE_ONE)

    try:
        read = _read(published_db, as_of=as_of)
    finally:
        stop()

    assert len(committed) == 1
    assert set(_last_prices(published_db)) == {99.0}  # B's change is in
    assert read.visibility == Visibility.ok()
    pd.testing.assert_frame_equal(read.frame, validated)
    _assert_hidden(_read(published_db))  # and the next snapshot sees it


def test_current_read_shows_later_values(published_db):
    assert 99.0 not in _last_prices(published_db)

    _execute(published_db, _CHANGE_ONE)

    assert set(_last_prices(published_db)) == {99.0}


def test_ledger_and_manifest_rows_are_byte_identical_after_reads(published_db):
    stored = _stored(published_db)

    assert _read(published_db).visibility == Visibility.ok()
    _read(published_db, as_of=COMPUTED_AT - timedelta(days=365))
    _preload(published_db, as_of=_wall_time(published_db))
    assert _stored(published_db) == stored

    _execute(published_db, _CHANGE_ONE)
    _assert_hidden(_read(published_db))
    after = _stored(published_db)
    assert {t: after[t] for t in LEDGER_TABLES} == {
        t: stored[t] for t in LEDGER_TABLES}


def _record_statements(engine):
    statements = []

    def record(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    sqlalchemy.event.listen(engine, "before_cursor_execute", record)
    return statements, lambda: sqlalchemy.event.remove(
        engine, "before_cursor_execute", record)


@pytest.fixture
def unreadable_ledger(published_db):
    rename = "ALTER TABLE {} RENAME TO {}"
    _execute(published_db, rename.format(LEDGER_TABLES[0], "hidden_ledger"))
    yield published_db
    _execute(published_db, rename.format("hidden_ledger", LEDGER_TABLES[0]))


def test_reader_stops_at_an_unreadable_ledger(unreadable_ledger):
    as_of = _wall_time(unreadable_ledger)
    statements, stop = _record_statements(unreadable_ledger)

    try:
        read = _read(unreadable_ledger, as_of=as_of)
    finally:
        stop()

    _assert_hidden(read, Visibility.unavailable("ledger_unreadable"))
    assert "options_partition_revisions" in statements[-1]


# ── the IV lookup ─────────────────────────────────────────────────────

EARLIER_DATE = date(2026, 10, 7)
TRIGGER = pd.Timestamp("2026-10-09 14:00", tz="UTC")


def _preload(engine, **kwargs) -> IVLookup:
    return IVLookup.preload(engine, "SPY", "2026-10-09", "2026-10-09", **kwargs)


def _insert_earlier_chain(engine) -> None:
    """The previous date's EOD contract for the same expiration."""
    _execute(
        engine,
        f"INSERT INTO {SNAPSHOTS} (ticker, snapshot_ts, snapshot_date, "
        " market_session, option_type, expiration, strike, implied_volatility, "
        " underlying_price, data_source) "
        "VALUES ('SPY', '2026-10-07T20:00:00Z', :d, 'EOD', 'calls', "
        " '2026-10-09', 665, 0.2, 665, 'alphavantage')", d=EARLIER_DATE)


def _loaded_dates(lookup: IVLookup) -> set:
    return set(lookup.df["snapshot_date"]) if len(lookup.df) else set()


def test_iv_lookup_preload_drops_unavailable_dates_when_as_of_given(recovery_db):
    _insert_earlier_chain(recovery_db)
    before = _wall_time(recovery_db)
    run_id = _run(recovery_db).run_id

    unpublished = _preload(recovery_db, as_of=before)
    _publish(recovery_db, run_id)
    early = _preload(recovery_db, as_of=before)
    published = _preload(recovery_db, as_of=_wall_time(recovery_db))
    _execute(recovery_db, _CHANGE_ONE)
    mutated = _preload(recovery_db, as_of=_wall_time(recovery_db))

    for lookup, reason in ((unpublished, "unpublished"),
                           (early, "before_publication"),
                           (mutated, "unrecorded_mutation")):
        assert lookup.unavailable_dates == {SOURCE_DATE: reason}
        assert _loaded_dates(lookup) == {EARLIER_DATE}
        # The older chain must not stand in for the hidden one.
        assert lookup.find(TRIGGER, 665.0, "long") is None
        assert lookup.find(TRIGGER - pd.Timedelta(days=1), 665.0, "long",
                           expiration_dte=1) is not None
    assert published.unavailable_dates == {}
    assert _loaded_dates(published) == {EARLIER_DATE, SOURCE_DATE}
    assert published.find(TRIGGER, 665.0, "long").snapshot_ts.date() == SOURCE_DATE


def _insert_unscoped_contract(engine, day: date, source: str | None,
                              expiration: str = "2026-10-09") -> None:
    """An EOD contract that is not part of a recorded partition."""
    _execute(
        engine,
        f"INSERT INTO {SNAPSHOTS} (ticker, snapshot_ts, snapshot_date, "
        " market_session, option_type, expiration, strike, implied_volatility, "
        " underlying_price, data_source) "
        "VALUES ('SPY', '2026-10-08T20:00:00Z', :d, 'EOD', 'calls', "
        " :x, 666, 0.99, 665, :s)", d=day, x=expiration, s=source)


@pytest.mark.parametrize("source", [None, "yahooquery"])
def test_iv_lookup_hides_a_repaired_date_with_a_row_outside_its_scope(
        published_db, source):
    _insert_earlier_chain(published_db)
    _insert_unscoped_contract(published_db, SOURCE_DATE, source)

    lookup = _preload(published_db, as_of=_wall_time(published_db))

    assert lookup.unavailable_dates == {SOURCE_DATE: "unrecorded_mutation"}
    assert _loaded_dates(lookup) == {EARLIER_DATE}
    assert lookup.find(TRIGGER, 666.0, "long") is None
    # The current read still serves the row, and a read of the exact partition
    # never selects it.
    assert _preload(published_db).find(TRIGGER, 666.0, "long").iv == 0.99
    read = _read(published_db)
    assert (read.visibility, len(read.frame)) == (Visibility.ok(), 8)


def test_iv_lookup_ignores_unscoped_rows_it_does_not_serve_as_repaired(published_db):
    """On a date never repaired, or outside the loaded expirations."""
    _insert_unscoped_contract(published_db, EARLIER_DATE, None)
    _insert_unscoped_contract(published_db, SOURCE_DATE, None, "2026-12-18")

    lookup = _preload(published_db, as_of=_wall_time(published_db))

    assert lookup.unavailable_dates == {}
    assert _loaded_dates(lookup) == {EARLIER_DATE, SOURCE_DATE}


def test_iv_lookup_records_a_repaired_date_whose_rows_are_gone(published_db):
    _execute(published_db, f"DELETE FROM {SNAPSHOTS}")

    lookup = _preload(published_db, as_of=_wall_time(published_db))

    assert lookup.unavailable_dates == {SOURCE_DATE: "unrecorded_mutation"}
    assert lookup.df.empty


def test_iv_lookup_reads_in_one_snapshot(published_db):
    as_of = _wall_time(published_db)
    committed, stop = _change_after(published_db, f"FROM {SNAPSHOTS}", _CHANGE_ONE)

    try:
        lookup = _preload(published_db, as_of=as_of)
    finally:
        stop()

    assert len(committed) == 1
    assert lookup.unavailable_dates == {}
    assert 99.0 not in set(lookup.df["last_price"])


def test_iv_lookup_hides_every_date_of_an_unreadable_ledger(unreadable_ledger):
    _insert_earlier_chain(unreadable_ledger)

    lookup = _preload(unreadable_ledger, as_of=_wall_time(unreadable_ledger))

    assert lookup.unavailable_dates == dict.fromkeys(
        (EARLIER_DATE, SOURCE_DATE), "ledger_unreadable")
    assert lookup.df.empty


def test_iv_lookup_checks_its_as_of_arguments(recovery_db):
    with pytest.raises(ValueError, match="timezone-aware"):
        _preload(recovery_db, as_of=datetime(2026, 12, 28, 12, 0))
    with pytest.raises(ValueError, match="^not a ticker$"):
        IVLookup.preload(recovery_db, "spy", "2026-10-09", "2026-10-09",
                         as_of=COMPUTED_AT)


def test_iv_lookup_preload_without_as_of_is_unchanged(recovery_db):
    _run(recovery_db)  # unpublished: a current read consults no ledger
    _execute(recovery_db, _CHANGE_ONE)
    statements, stop = _record_statements(recovery_db)

    try:
        lookup = _preload(recovery_db)
    finally:
        stop()

    # Besides the catalog lookup that pandas makes, the one select.
    (statement,) = [s for s in statements if "pg_catalog" not in s]
    assert f"FROM {SNAPSHOTS}" in statement
    assert _loaded_dates(lookup) == {SOURCE_DATE}
    assert 99.0 in set(lookup.df["last_price"])
    assert lookup.unavailable_dates == {}
