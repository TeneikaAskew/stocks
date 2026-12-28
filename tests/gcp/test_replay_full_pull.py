"""FEAT-REPLAY-001: the full-pull replay into schema replay.

Spec: docs/superpowers/specs/2026-11-17-feat-replay-001-full-pull-replay-r2.md
Plan: docs/superpowers/plans/2026-11-17-feat-replay-001-full-pull-replay.md
"""
from __future__ import annotations

import hashlib
from datetime import date, datetime

import pandas as pd
import pytest

from lib.eastern_time import ET, as_eastern_time
from tests.gcp import replay_fixtures as fx


class TestFixtures:
    """The inputs every replay test reads (Task 1). These pin values, so
    there is no red: a changed fixture fails here first."""

    def test_sources_json_matches_the_files(self):
        src = fx.sources()
        assert src['commit'].startswith('8f237f9d2')
        assert src['branch'] == 'spike/fullpull-replay-experiment-2026-11-17'
        assert src['source_files'] == {
            'fresh/SPY_2026-11.csv': '83907446e6d2c003cb0073ce1f60dfe616aa61daea456ebb67e5453eee20e4a8',
            'fresh/QQQ_2026-11.csv': 'fcaa294dbed4b893e1b70149a6bf265c1d63dc085b3ea0a68edbf6544545c37a',
            'fresh/IWM_2026-11.csv': 'fa3150aa7d2e70eee48ab9b833b1db49fcaa2c9754650fc3e33cab987be2eaf1',
            'fresh/pull_2026-11.json': 'f3124e36ace3e91bcbf6c60a6898817043b2b9aa89fa9663de8eec6ec6aa8a1b',
            'stored/ref_result_001.csv': '2834159248e8b499c8b09ac2d3696fff500bb7fa0cf099e46d88310e0481b52b',
            'stored/ref_result_002.csv': '1fa4b8b18cf5076a9bf3cf057d1adb95f3a5db5e5fcb4e449791c91d014002b0',
        }
        assert src['executions']['bars'] == 'db-query-gdxsf'
        assert src['executions']['daily_rows'] == 'db-query-fhjzq'
        assert set(src['executions']['pull_requested_at']) == set(fx.TICKERS)
        committed = src['committed_files']
        on_disk = sorted(p.name for p in fx.FIXTURES.iterdir() if p.name != 'sources.json')
        assert sorted(committed) == on_disk
        for name, digest in committed.items():
            assert hashlib.sha256((fx.FIXTURES / name).read_bytes()).hexdigest() == digest, name

    def test_the_spec_values(self):
        bars = fx.fresh_bars('SPY', date(2026, 11, 16))
        eastern = bars.assign(et=[as_eastern_time(t.to_pydatetime()) for t in bars['ts']])
        first = eastern[eastern['et'] < datetime(2026, 11, 16, 4, 4, tzinfo=ET)]
        got = [(r.open, r.high, r.low, r.close, r.volume) for r in first.itertuples()]
        assert got == [
            (752.55, 753.01, 749.70, 752.20, 14169),
            (752.30, 752.90, 749.70, 752.13, 21038),
            (752.10, 752.29, 749.74, 749.78, 7151),
            (749.73, 752.78, 749.73, 752.07, 20902),
        ]
        assert str(first['ts'].iloc[0]) == '2026-11-16 09:00:00+00:00'

    def test_session_bar_counts(self):
        counts = {(t, s): len(fx.fresh_bars(t, s)) for t in fx.TICKERS for s in fx.SESSIONS}
        assert counts == {
            ('SPY', date(2026, 11, 13)): 961, ('SPY', date(2026, 11, 16)): 960,
            ('QQQ', date(2026, 11, 13)): 960, ('QQQ', date(2026, 11, 16)): 960,
            ('IWM', date(2026, 11, 13)): 867, ('IWM', date(2026, 11, 16)): 879,
        }
        spy = fx.eastern_bars('SPY', date(2026, 11, 16))
        assert int((spy['ts'] > pd.Timestamp('2026-11-16 19:50')).sum()) == 10

    def test_published_cutoffs(self):
        def et(ticker, session):
            return as_eastern_time(fx.published_cutoff(ticker, session)).strftime('%H:%M:%S')

        assert et('SPY', date(2026, 11, 16)) == '08:20:58'
        assert et('QQQ', date(2026, 11, 16)) == '08:20:55'
        assert et('IWM', date(2026, 11, 16)) == '08:20:48'
        assert et('SPY', date(2026, 11, 13)) == '08:20:57'

    def test_vendor_body_round_trips_through_the_vendor_shape(self):
        import json

        bars = fx.eastern_bars('SPY', date(2026, 11, 16)).head(4)
        body = json.loads(fx.vendor_body('SPY', bars))
        assert sorted(body['Time Series (1min)']) == [
            '2026-11-16 04:00:00', '2026-11-16 04:01:00',
            '2026-11-16 04:02:00', '2026-11-16 04:03:00']
        assert body['Time Series (1min)']['2026-11-16 04:02:00']['5. volume'] == '7151'

    def test_recorded_filter_reads_the_session_row(self):
        rf = fx.recorded_filter('SPY', date(2026, 11, 16))
        assert set(rf) == {'atr', 'stale_print_atr', 'spike_atr', 'params'}
        assert rf['atr'] > 0
