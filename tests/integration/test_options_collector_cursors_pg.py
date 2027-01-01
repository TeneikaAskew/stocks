"""Real-SQL tests for the EOD options collector's two cursors (FEAT-OPTION-001).

A date counts as ingested only when BOTH chain sides are stored.
"""
from __future__ import annotations

from datetime import date, timedelta

import sqlalchemy

from gcp.fetchers import fetch_av_historical_options as mod


def _row(day: str, option_type: str) -> dict:
    return {
        "ticker": "SPY",
        "snapshot_ts": f"{day} 23:00:00+00",
        "snapshot_date": day,
        "market_session": "EOD",
        "option_type": option_type,
        "expiration": "2026-11-20",
        "strike": 500.0,
        "data_source": "alphavantage",
    }


class _EmptyChain:
    def raise_for_status(self):
        pass

    def json(self):
        return {"message": "success", "endpoint": "Historical Options", "data": []}


def test_skip_existing_requires_both_sides_pg(clean_db, seed, monkeypatch):
    calls = []
    monkeypatch.setattr(mod, "is_cloud_sql_configured", lambda: True)
    monkeypatch.setattr(mod.requests, "get",
                        lambda *a, **k: calls.append(1) or _EmptyChain())

    seed("etf_options_snapshots", [_row("2026-10-08", "calls")])
    mod.process_ticker("SPY", "2026-10-08", api_key="k", skip_existing=True)
    assert calls == [1], "calls-only date was treated as ingested"

    seed("etf_options_snapshots", [_row("2026-10-08", "puts")])
    mod.process_ticker("SPY", "2026-10-08", api_key="k", skip_existing=True)
    assert calls == [1], "both-sided date was fetched again"


def test_watermark_ignores_one_sided_dates_pg(clean_db, seed):
    seed("etf_options_snapshots", [
        _row("2026-10-06", "calls"), _row("2026-10-06", "puts"),
        _row("2026-10-07", "calls"), _row("2026-10-07", "puts"),
        _row("2026-10-08", "calls"),
    ])

    assert mod._resolve_start_from_latest(["SPY"]) == date(2026, 10, 8)


def _watermarks(engine, *tickers: str) -> dict[str, date]:
    names = {f"t{i}": ticker for i, ticker in enumerate(tickers)}
    sql = mod.WATERMARK_SQL.format(placeholders=",".join(f":{n}" for n in names))
    with engine.connect() as conn:
        rows = conn.execute(sqlalchemy.text(sql), names)
        assert list(rows.keys()) == ["ticker", "d"]
        return {row.ticker: row.d for row in rows}


def test_watermark_is_per_ticker_and_absent_without_a_complete_date_pg(
        clean_db, seed, db_engine):
    """The sides may arrive on different dates, and an intraday or another
    source's row completes no EOD date."""
    seed("etf_options_snapshots", [
        _row("2026-10-06", "calls"), _row("2026-10-06", "puts"),
        _row("2026-10-07", "calls"), _row("2026-10-08", "puts"),
        {**_row("2026-10-08", "calls"), "market_session": "REALTIME"},
        {**_row("2026-10-09", "calls"), "market_session": "REALTIME"},
        {**_row("2026-10-09", "puts"), "market_session": "REALTIME"},
        {**_row("2026-10-07", "puts"), "data_source": "yahooquery"},
        {**_row("2026-10-08", "calls"), "ticker": "IWM"},
        {**_row("2026-10-08", "puts"), "ticker": "IWM"},
        {**_row("2026-10-07", "calls"), "ticker": "QQQ"},
        {**_row("2026-10-08", "puts"), "ticker": "QQQ"},
    ])

    assert _watermarks(db_engine, "SPY", "IWM", "QQQ", "SPX") == {
        "SPY": date(2026, 10, 6), "IWM": date(2026, 10, 8)}


def test_watermark_reads_no_date_behind_the_complete_one_pg(
        clean_db, seed, db_engine):
    """The walk ends at the first complete date, however long the history."""
    seed("etf_options_snapshots", [
        _row((date(2026, 10, 8) - timedelta(days=n)).isoformat(), side)
        for n in range(200) for side in ("calls", "puts")])

    with db_engine.connect() as conn:
        (plan,) = conn.execute(sqlalchemy.text(
            "EXPLAIN (ANALYZE, FORMAT JSON) "
            + mod.WATERMARK_SQL.format(placeholders=":t0")),
            {"t0": "SPY"}).scalar_one()

    def nodes(node):
        yield node
        for child in node.get("Plans", ()):
            yield from nodes(child)

    (walk,) = [n for n in nodes(plan["Plan"])
               if n["Node Type"] == "Recursive Union"]
    assert walk["Actual Rows"] == 2  # the start and one date
