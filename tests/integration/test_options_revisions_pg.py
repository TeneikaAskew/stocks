"""Real-SQL tests for the publication step and the visibility of the options
revision ledger (FEAT-OPTION-001).

Run against an ephemeral Postgres loaded with `gcp/schema.sql`; see
`tests/integration/conftest.py`.
"""
from __future__ import annotations

import logging
import traceback
from dataclasses import replace
from datetime import datetime, timedelta

import pytest
import sqlalchemy

from gcp import options_chain_recovery as recovery
from lib.eastern_time import as_eastern_time, utc_now
from lib.options_revisions import Visibility, revision_visible
from tests.integration.test_options_recovery_pg import (  # noqa: F401 (fixture)
    COMPUTED_AT,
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
    (dict, "INSERT INTO gamma_levels_eod "
           "(ticker, snapshot_date, level_kind, level_strike) "
           "VALUES ('SPY', '2026-10-08', 'unavailable', 665)",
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
