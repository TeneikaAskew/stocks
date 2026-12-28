"""Real-SQL tests for the EOD options collector's two cursors (FEAT-OPTION-001).

A date counts as ingested only when BOTH chain sides are stored.
"""
from __future__ import annotations

from datetime import date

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
