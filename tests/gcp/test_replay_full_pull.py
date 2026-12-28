"""FEAT-REPLAY-001: the full-pull replay into schema replay.

Spec: docs/superpowers/specs/2026-11-17-feat-replay-001-full-pull-replay-r2.md
Plan: docs/superpowers/plans/2026-11-17-feat-replay-001-full-pull-replay.md
"""
from __future__ import annotations

import hashlib
from datetime import date, datetime, timezone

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


# -- the pull (Task 5: D3, D4) --------------------------------------------------

KEY = 'TESTKEY-not-real-7Q3Z'
RUN = 'wk-test'


def _spy_four_bars():
    return fx.eastern_bars('SPY', date(2026, 11, 16)).head(4)


def _runs_route(existing=None):
    def answer(sql, params):
        if 'params' in sql.lower() and existing is not None:
            return ['params'], [(existing,)]
        return ['params'], []
    return answer


def _pulls_route(db):
    """Answer the read of the run's success months from the pulls rows the
    test database holds (the upserts recorded so far)."""
    def answer(sql, params):
        rows = []
        for text, bound in db.statements:
            if text.lstrip().startswith('INSERT INTO replay.pulls') and bound.get('reason') == 'success':
                rows.append((bound['ticker'], bound['month']))
        return ['ticker', 'month'], sorted(set(rows))
    return answer


@pytest.fixture
def pull_env(monkeypatch):
    """A configured environment with the vendor, the database and the
    bucket faked: returns (db, storage, install_vendor)."""
    import requests

    monkeypatch.setenv('ALPHA_VANTAGE_API_KEY', KEY)
    for i in range(2, 6):
        monkeypatch.delenv(f'ALPHA_VANTAGE_API_KEY_{i}', raising=False)
    monkeypatch.setenv('GCS_BUCKET', 'gs://replay-test')
    monkeypatch.setenv('DB_USER', 'u')
    monkeypatch.setenv('DB_PASS', 'p')
    monkeypatch.setenv('DB_NAME', 'd')
    monkeypatch.setenv('DB_HOST', 'localhost')
    monkeypatch.delenv('REPLAY_RUN_ID', raising=False)
    db = fx.RecordingDb(tables={'replay.intraday_bars': fx.bar_table_columns()})
    db.routes = [('FROM replay.runs', _runs_route()), ('FROM replay.pulls', _pulls_route(db))]
    db.install(monkeypatch)
    storage = fx.install_bucket(monkeypatch, fx.FakeStorage())

    def install_vendor(answers):
        vendor = fx.Vendor(answers)
        monkeypatch.setattr(requests, 'get', vendor)
        return vendor
    return db, storage, install_vendor


def _bound(db, prefix):
    return [b for t, b in db.statements if t.lstrip().startswith(prefix)]


def test_pull_uses_fetch_month_and_writes_replay_bars_only(pull_env, caplog):
    import json

    from gcp.fetchers.fetch_market_data import minute_bars_request
    from gcp.replay_full_pull import pull

    db, storage, install_vendor = pull_env
    body = fx.vendor_body('SPY', _spy_four_bars())
    vendor = install_vendor({('SPY', '2026-11'): body,
                             ('SPY', '2026-10'): fx.one_bar_body('SPY', '2026-10-30 19:59:00')})
    code = pull(RUN, ['SPY'], date(2026, 11, 16), date(2026, 11, 16),
                today=date(2026, 11, 17), sleep=lambda s: None)
    assert code == 0
    sent = [c for c in vendor.calls if c['month'] == '2026-11']
    assert sent == [{**minute_bars_request('SPY', '2026-11'), 'apikey': KEY}]

    bars = [r for r in db.inserted_rows('replay.intraday_bars')
            if r['ts'] >= pd.Timestamp('2026-11-01', tz='UTC')]
    assert len(bars) == 4
    assert [str(pd.Timestamp(r['ts'])) for r in bars] == [
        '2026-11-16 09:00:00+00:00', '2026-11-16 09:01:00+00:00',
        '2026-11-16 09:02:00+00:00', '2026-11-16 09:03:00+00:00']
    assert {r['replay_run_id'] for r in bars} == {RUN}

    rows = [b for b in _bound(db, 'INSERT INTO replay.pulls') if b['month'] == date(2026, 11, 1)]
    assert len(rows) == 1
    row = rows[0]
    assert row['reason'] == 'success' and row['rows'] == 4
    assert json.loads(row['request']) == minute_bars_request('SPY', '2026-11')
    assert row['body_sha256'] == hashlib.sha256(body).hexdigest()
    assert row['object_name'] == f'replay/v1/{RUN}/pulls/SPY/2026-11/{row["body_sha256"]}.json.gz'
    import gzip

    assert gzip.decompress(storage.objects[row['object_name']]) == body

    from gcp.replay_store import write_targets
    classified = [write_targets(s) for s in db.driver_log]
    assert None not in classified
    targets = {t for found in classified for t in found}
    assert targets == {'replay.runs', 'replay.pulls', 'replay.intraday_bars'}, targets


def test_pull_months_cover_each_read_window():
    from gcp.replay_full_pull import pull_months, target_months

    assert target_months(date(2026, 11, 9), date(2026, 11, 16)) == [(2026, 11)]
    assert pull_months(date(2026, 11, 9), date(2026, 11, 16), date(2026, 11, 17)) == [
        (2026, 10), (2026, 11)]
    assert pull_months(date(2026, 10, 26), date(2026, 10, 30), date(2026, 11, 17)) == [
        (2026, 9), (2026, 10), (2026, 11)]
    from gcp.fetchers.intraday_bar_flags import read_window
    assert str(read_window((2026, 11))[0]) == '2026-10-25 02:00:00+00:00'


def test_eastern_month_window():
    from gcp.replay_full_pull import eastern_month_window

    start, end = eastern_month_window(2026, 11)
    assert str(start) == '2026-11-01 04:00:00+00:00'
    assert str(end) == '2026-12-01 05:00:00+00:00'


def _no_key_anywhere(db, storage, caplog):
    assert KEY not in caplog.text
    for record in caplog.records:
        assert KEY not in record.getMessage()
        assert KEY not in repr(record.args)
    for text, bound in db.statements:
        assert KEY not in text and KEY not in repr(bound)
    assert all(KEY not in s for s in db.driver_log)
    for data in storage.objects.values():
        import gzip
        assert KEY.encode() not in gzip.decompress(data)


@pytest.mark.parametrize('case', ['ticker', 'future', 'other_params', 'no_database',
                                  'sunday', 'weekend'])
def test_pull_refuses_before_any_vendor_call(pull_env, monkeypatch, case):
    from gcp.replay_full_pull import pull

    db, storage, install_vendor = pull_env
    vendor = install_vendor({})
    tickers, first, last, today = ['SPY'], date(2026, 11, 16), date(2026, 11, 16), date(2026, 11, 17)
    if case == 'sunday':        # a window with no exchange session
        first = last = date(2026, 11, 15)
    elif case == 'weekend':
        first, last = date(2026, 11, 14), date(2026, 11, 15)
    if case == 'ticker':
        tickers = ['AAPL']
    elif case == 'future':
        last = date(2026, 11, 18)
    elif case == 'other_params':
        db.routes[0] = ('FROM replay.runs', _runs_route(
            {'tickers': ['QQQ'], 'first': '2026-11-16', 'last': '2026-11-16'}))
    elif case == 'no_database':
        for var in ('DB_HOST', 'CLOUD_SQL_CONNECTION_NAME'):
            monkeypatch.delenv(var, raising=False)
    assert pull(RUN, tickers, first, last, today=today, sleep=lambda s: None) == 1
    assert vendor.calls == []
    assert db.writes() == []
    if case in ('sunday', 'weekend'):   # refused before the run row is read
        assert db.statements == []


@pytest.mark.parametrize('step', ['fix', 'compare'])
def test_a_run_with_no_session_is_refused(monkeypatch, caplog, step):
    """A run whose window holds no exchange session (one recorded before
    pull refused such a window) is refused by fix and compare in so many
    words, before any other read and any write."""
    from gcp import replay_compare, replay_full_pull

    sunday = date(2026, 11, 15)
    db = _fix_db(monkeypatch, run=_run_row(first=sunday, last=sunday))
    _fix_routes(db, monkeypatch)
    storage = fx.install_bucket(monkeypatch, fx.FakeStorage())
    caplog.set_level('ERROR')
    run = replay_full_pull.fix if step == 'fix' else replay_compare.compare
    assert run(RUN) == 1
    assert 'holds no exchange session' in caplog.text
    reads = [t for t, _ in db.statements
             if not fx._CATALOG_LOOKUP.fullmatch(' '.join(t.split()))]   # pandas' table lookup
    assert reads and all('FROM replay.runs' in t for t in reads), reads
    assert db.writes() == [] and storage.objects == {}


def test_pull_refuses_without_a_key_or_a_bucket(pull_env, monkeypatch):
    from gcp.replay_full_pull import pull

    db, storage, install_vendor = pull_env
    vendor = install_vendor({})
    monkeypatch.delenv('ALPHA_VANTAGE_API_KEY')
    assert pull(RUN, ['SPY'], date(2026, 11, 16), date(2026, 11, 16),
                today=date(2026, 11, 17), sleep=lambda s: None) == 1
    monkeypatch.setenv('ALPHA_VANTAGE_API_KEY', KEY)
    monkeypatch.delenv('GCS_BUCKET')
    from gcp import replay_store

    def no_bucket():
        raise replay_store.ReplayConfigError('GCS_BUCKET is not set')
    monkeypatch.setattr(replay_store, 'replay_bucket', no_bucket)
    assert pull(RUN, ['SPY'], date(2026, 11, 16), date(2026, 11, 16),
                today=date(2026, 11, 17), sleep=lambda s: None) == 1
    assert vendor.calls == [] and db.writes() == []


def _failing_answers():
    url = ('https://www.alphavantage.co/query?function=TIME_SERIES_INTRADAY&symbol=SPY'
           f'&month=2026-10&apikey={KEY}')
    return {('SPY', '2026-11'): b'{"Note": "Thank you for using Alpha Vantage! Our standard API rate limit"}',
            ('SPY', '2026-10'): fx.VendorResponse(b'oops', status=503, url=url)}


def test_pull_refuses_and_records(pull_env, caplog):
    from gcp.replay_full_pull import pull

    db, storage, install_vendor = pull_env
    caplog.set_level('DEBUG')
    install_vendor(_failing_answers())
    code = pull(RUN, ['SPY'], date(2026, 11, 16), date(2026, 11, 16),
                today=date(2026, 11, 17), sleep=lambda s: None)
    assert code == 1
    reasons = {b['month']: b['reason'] for b in _bound(db, 'INSERT INTO replay.pulls')}
    assert reasons == {date(2026, 10, 1): 'request_error', date(2026, 11, 1): 'rate_limit'}
    assert db.inserted_rows('replay.intraday_bars') == []
    assert storage.objects == {}
    status = [b for b in _bound(db, 'UPDATE replay.runs')]
    assert status and status[-1]['status'] == 'failed'
    # the fetch_month log line of #2085 is redacted, not changed
    assert any('Request error for SPY 2026' in r.getMessage() for r in caplog.records)
    _no_key_anywhere(db, storage, caplog)


def test_a_rerun_pulls_only_the_failed_months(pull_env, caplog):
    from gcp.replay_full_pull import pull

    db, storage, install_vendor = pull_env
    answers = {('SPY', '2026-11'): b'{"Note": "rate limit"}',
               ('SPY', '2026-10'): fx.one_bar_body('SPY', '2026-10-30 19:59:00')}
    install_vendor(answers)
    assert pull(RUN, ['SPY'], date(2026, 11, 16), date(2026, 11, 16),
                today=date(2026, 11, 17), sleep=lambda s: None) == 1
    db.routes[0] = ('FROM replay.runs', _runs_route(
        {'tickers': ['SPY'], 'first': '2026-11-16', 'last': '2026-11-16'}))
    vendor = install_vendor({('SPY', '2026-11'): fx.vendor_body('SPY', _spy_four_bars())})
    before = len(storage.objects)
    assert pull(RUN, ['SPY'], date(2026, 11, 16), date(2026, 11, 16),
                today=date(2026, 11, 17), sleep=lambda s: None) == 0
    assert [c['month'] for c in vendor.calls] == ['2026-11']
    assert len(storage.objects) == before + 1
    assert _bound(db, 'UPDATE replay.runs')[-1]['status'] == 'pulled'


def test_success_is_recorded_only_after_bars_and_object(pull_env, monkeypatch, caplog):
    import gcp.database as database
    from gcp.replay_full_pull import pull

    db, storage, install_vendor = pull_env
    body = fx.vendor_body('SPY', _spy_four_bars())
    answers = {('SPY', '2026-11'): body,
               ('SPY', '2026-10'): fx.one_bar_body('SPY', '2026-10-30 19:59:00')}
    install_vendor(answers)
    args = (RUN, ['SPY'], date(2026, 11, 16), date(2026, 11, 16))
    kw = dict(today=date(2026, 11, 17), sleep=lambda s: None)

    def successes():
        return {b['month'] for b in _bound(db, 'INSERT INTO replay.pulls') if b['reason'] == 'success'}

    # (a) the object write raises: no success row for the month
    storage.fail_writes = True
    assert pull(*args, **kw) == 1
    assert successes() == set()
    storage.fail_writes = False
    db.routes[0] = ('FROM replay.runs', _runs_route(
        {'tickers': ['SPY'], 'first': '2026-11-16', 'last': '2026-11-16'}))

    # (b) the bar transaction raises after the object was written
    real = database.replace_rows_in_window
    calls = {'n': 0}

    def failing(df, table, *a, **k):
        calls['n'] += 1
        if calls['n'] == 1:
            raise RuntimeError('bar transaction failed (test)')
        return real(df, table, *a, **k)
    monkeypatch.setattr(database, 'replace_rows_in_window', failing)
    assert pull(*args, **kw) == 1
    assert successes() == set()
    written = set(storage.objects)
    assert written

    # the same call again re-pulls, accepts its own object, records success
    assert pull(*args, **kw) == 0
    assert successes() == {date(2026, 10, 1), date(2026, 11, 1)}
    assert written <= set(storage.objects)

    # an object at the name with other bytes stops the run
    name = next(n for n in storage.objects if '/2026-11/' in n)
    storage.objects[name] = b'other bytes'
    before = successes()
    db.statements.clear()
    db.routes[1] = ('FROM replay.pulls', lambda sql, params: (['ticker', 'month'], []))
    assert pull(*args, **kw) == 1
    assert 'ReplayObjectMismatch' in caplog.text
    assert not any(b['reason'] == 'success' and b['month'] == date(2026, 11, 1)
                   for b in _bound(db, 'INSERT INTO replay.pulls'))
    assert before


def test_pull_io_shape(pull_env):
    from gcp.replay_full_pull import pull

    db, storage, install_vendor = pull_env
    answers = {}
    for t in fx.TICKERS:
        answers[(t, '2026-11')] = fx.vendor_body(t, fx.eastern_bars(t, date(2026, 11, 16)))
        answers[(t, '2026-10')] = fx.one_bar_body(t, '2026-10-30 19:59:00')
    vendor = install_vendor(answers)
    slept = []
    assert pull(RUN, list(fx.TICKERS), date(2026, 11, 9), date(2026, 11, 16),
                today=date(2026, 11, 17), sleep=slept.append) == 0
    assert len(vendor.calls) == 6
    deletes = [s for s in db.driver_log if s.startswith('DELETE FROM replay.intraday_bars')]
    inserts = [s for s in db.driver_log if s.startswith('INSERT INTO replay.intraday_bars')]
    assert len(deletes) == 6
    assert len(inserts) == 6   # each month here is under 5000 rows: one INSERT each
    assert len(_bound(db, 'INSERT INTO replay.pulls')) == 6
    assert len(storage.objects) == 6
    runs_writes = [s for s in db.driver_log if 'replay.runs' in s and not s.lstrip().upper().startswith('SELECT')]
    assert len(runs_writes) == 2
    from gcp.fetchers.fetch_alphavantage_intraday import _av_cfg
    assert slept == [_av_cfg.delay_between_calls] * 5


def test_a_month_over_5000_rows_inserts_in_chunks(pull_env):
    from gcp.replay_full_pull import pull

    db, storage, install_vendor = pull_env
    minutes = pd.date_range('2026-11-02 04:00', periods=12000, freq='min')
    minutes = minutes[minutes < pd.Timestamp('2026-11-30 20:00')]
    frame = pd.DataFrame({'ts': minutes, 'open': 1.0, 'high': 1.0, 'low': 1.0,
                          'close': 1.0, 'volume': 1})
    install_vendor({('SPY', '2026-11'): fx.vendor_body('SPY', frame),
                    ('SPY', '2026-10'): fx.one_bar_body('SPY', '2026-10-30 19:59:00')})
    assert pull(RUN, ['SPY'], date(2026, 11, 16), date(2026, 11, 16),
                today=date(2026, 11, 17), sleep=lambda s: None) == 0
    inserts = [s for s in db.driver_log if s.startswith('INSERT INTO replay.intraday_bars')]
    import math
    assert len(inserts) == 1 + math.ceil(len(frame) / 5000)


def test_fetch_month_without_an_observer_is_unchanged(monkeypatch):
    import inspect

    import requests

    from gcp.fetchers import fetch_alphavantage_intraday as av

    body = fx.vendor_body('SPY', _spy_four_bars())
    vendor = fx.Vendor({('SPY', '2026-11'): body})
    monkeypatch.setattr(requests, 'get', vendor)
    plain, reason = av.fetch_month('SPY', 2026, 11, 'k')
    seen = []
    observed, reason2 = av.fetch_month('SPY', 2026, 11, 'k',
                                       on_response=lambda p, b: seen.append((p, b)))
    assert reason == reason2 == av.FETCH_OK
    assert vendor.calls[0] == vendor.calls[1]
    pd.testing.assert_frame_equal(plain, observed)
    assert len(seen) == 1 and seen[0][1] == body and 'apikey' not in seen[0][0]
    assert seen[0][0] == {k: v for k, v in vendor.calls[0].items() if k != 'apikey'}
    src = inspect.getsource(av.process_symbol) + inspect.getsource(av.replace_month)
    assert 'on_response' not in src


@pytest.mark.parametrize('argv_tail', [
    ['pull', '--tickers', 'SPY', '--from', '2026-11-16', '--to', '2026-11-16'],
    ['fix'],
    ['compare'],
    ['drop'],
])
def test_the_cli_fences_its_connections(monkeypatch, pull_env, argv_tail):
    import pg8000.dbapi

    import gcp.database as database
    from gcp import replay_full_pull, replay_store

    db, storage, install_vendor = pull_env
    install_vendor({('SPY', '2026-11'): fx.vendor_body('SPY', _spy_four_bars()),
                    ('SPY', '2026-10'): fx.one_bar_body('SPY', '2026-10-30 19:59:00')})
    if argv_tail[0] == 'fix':
        run = _run_row(tickers=('SPY',), first=date(2026, 11, 16), last=date(2026, 11, 16))
        db.routes = [('FROM replay.runs', lambda sql, p: (list(run), [tuple(run.values())])),
                     ('FROM intraday_bar_flag_coverage', lambda sql, p: (['month', 'checked_at'], [])),
                     ('FROM replay.intraday_bars', lambda sql, p: (
                         ['ts', 'open', 'high', 'low', 'close', 'volume', 'inserted_at'], []))]
        _fix_routes(db, monkeypatch)
        fx.install_bucket(monkeypatch, storage)
    if argv_tail[0] == 'drop':
        from gcp.replay_store import REPLAY_TABLES
        cols = [t.split('.', 1)[1] for t in REPLAY_TABLES]
        db.routes = [('count(*) FROM replay.runs', lambda sql, p: (cols, [tuple(0 for _ in cols)]))]
    if argv_tail[0] == 'compare':
        run = _run_row(tickers=('SPY',), first=date(2026, 11, 16), last=date(2026, 11, 16),
                       status='fixed')
        db.routes = [('FROM replay.runs', lambda sql, p: (list(run), [tuple(run.values())])),
                     ('', lambda sql, p: (['ts'], []))]
    made = []

    def driver(**kw):
        conn = fx.FakeDriverConnection(db)
        made.append(conn)
        return conn
    monkeypatch.setattr(pg8000.dbapi, 'connect', driver)
    monkeypatch.setattr(database, '_engine', None)
    monkeypatch.setattr(replay_full_pull, '_today', lambda: date(2026, 11, 17))
    monkeypatch.setattr(replay_full_pull.time, 'sleep', lambda s: None)
    sub, rest = argv_tail[0], argv_tail[1:]
    assert replay_full_pull.main([sub, '--run-id', RUN, *rest]) == 0
    engine = database._engine
    try:
        assert made, 'the run opened no connection'
        assert engine._replay_run_id == RUN
        fenced = engine.raw_connection()
        assert replay_store.is_fenced(fenced.dbapi_connection)
        with pytest.raises(replay_store.ReplayWriteRefused):
            fenced.cursor().execute('DELETE FROM market_data_intraday')
        fenced.close()
    finally:
        engine.dispose()
        monkeypatch.setattr(database, '_engine', None)

    made.clear()
    monkeypatch.setenv('REPLAY_RUN_ID', 'other-run')
    assert replay_full_pull.main([sub, '--run-id', RUN, *rest]) == 2
    assert made == []


# -- the flags, over the live read windows (Task 6: D5, #2077 gap 2) -------------

def _flat_bars(first_day: date, last_day: date, spike_at=None, price=100.0):
    """Every minute 04:00 to 20:00 ET of each session in [first_day,
    last_day], flat, with one isolated high at `spike_at` (Eastern naive)."""
    from lib.eastern_time import sessions_between

    stamps = []
    for d in sessions_between(first_day, last_day):
        stamps.append(pd.date_range(f'{d} 04:00', f'{d} 20:00', freq='min'))
    eastern = pd.DatetimeIndex(np.concatenate([s.values for s in stamps]))
    bars = pd.DataFrame({'ts': eastern, 'open': price, 'high': price, 'low': price,
                         'close': price, 'volume': 1})
    if spike_at is not None:
        bars.loc[bars['ts'] == pd.Timestamp(spike_at), 'high'] = price * 1.02
    from lib.eastern_time import eastern_index_to_utc
    bars['ts'] = eastern_index_to_utc(pd.DatetimeIndex(bars['ts']))
    return bars


import numpy as np  # noqa: E402


def test_flags_are_judged_over_the_live_read_window():
    from gcp.fetchers.intraday_bar_flags import judge_month, read_window
    from gcp.replay_full_pull import judge_replay_month
    from lib.eastern_time import intraday_month_window

    bars = _flat_bars(date(2026, 9, 24), date(2026, 11, 8), spike_at='2026-10-30 20:00')
    start, end = read_window((2026, 10))
    read = bars[(bars['ts'] >= start) & (bars['ts'] < end)].reset_index(drop=True)
    cut = datetime(2026, 11, 8, 2, tzinfo=timezone.utc)
    flags, coverage = judge_replay_month(read, (2026, 10), cut, [date(2026, 10, 30)])
    expected, counts = judge_month(read[read['ts'] < cut].reset_index(drop=True), (2026, 10))
    assert list(flags['ts']) == list(expected['ts'])
    spike = pd.Timestamp('2026-10-31 00:00', tz='UTC')     # 20:00 ET under EDT
    assert list(flags['ts']) == [spike] and list(flags['side']) == ['high']
    assert set(flags['judged_with']) == {'cut'}
    assert coverage['full_pass'] is False and coverage['cut_source'] == 'live_coverage'
    assert coverage['cut_at'] == cut and coverage['bars_judged'] == counts['bars_judged']
    m_start, m_end = intraday_month_window(2026, 10)
    alone, _ = judge_month(bars[(bars['ts'] >= m_start) & (bars['ts'] < m_end)].reset_index(drop=True),
                           (2026, 10))
    assert spike not in set(alone['ts'])


def _seven_bars():
    stamps = pd.date_range('2026-11-16 10:00', periods=7, freq='min')
    bars = pd.DataFrame({'ts': stamps, 'open': 100.0, 'high': 100.0, 'low': 100.0,
                         'close': 100.0, 'volume': 1})
    bars.loc[3, 'high'] = 102.0
    from lib.eastern_time import eastern_index_to_utc
    bars['ts'] = eastern_index_to_utc(pd.DatetimeIndex(bars['ts']))
    return bars


def test_flags_keep_the_full_pass_where_the_cut_could_not_judge():
    from gcp.replay_full_pull import judge_replay_month

    bars = _seven_bars()
    cut = bars['ts'].iloc[5].to_pydatetime()            # before the sixth bar
    flags, coverage = judge_replay_month(bars, (2026, 11), cut, [date(2026, 11, 16)])
    assert list(flags['ts']) == [bars['ts'].iloc[3]]
    assert list(flags['judged_with']) == ['full']
    assert coverage['full_pass'] is True
    assert coverage['bars_judged'] == 1               # the cut pass judged the third bar only
    assert coverage['first_judged_ts'] == bars['ts'].iloc[2]

    after = (bars['ts'].iloc[6] + pd.Timedelta(minutes=1)).to_pydatetime()
    flags, coverage = judge_replay_month(bars, (2026, 11), after, [date(2026, 11, 16)])
    assert coverage['full_pass'] is False
    assert list(flags['judged_with']) == ['cut'] and len(flags) == 1

    flags, coverage = judge_replay_month(bars, (2026, 11), None, [date(2026, 11, 16)])
    assert coverage['full_pass'] is False and coverage['cut_source'] == 'none'
    assert coverage['cut_at'] is None


def _run_row(tickers=('SPY', 'QQQ', 'IWM'), first=date(2026, 11, 9), last=date(2026, 11, 16),
             status='pulled'):
    return {'tickers': list(tickers), 'first_session': first, 'last_session': last,
            'status': status, 'params': {}, 'bar_source': None}


def _fix_db(monkeypatch, run=None, coverage=None, bars=None):
    run = run or _run_row()
    db = fx.RecordingDb()

    def runs(sql, params):
        cols = list(run)
        return cols, [tuple(run[c] for c in cols)]

    def live_coverage(sql, params):
        rows = (coverage or {}).get(params[0] if isinstance(params, (list, tuple)) else None, [])
        return ['month', 'checked_at'], rows

    def replay_bars(sql, params):
        frame = (bars or {}).get('frame')
        if frame is None:
            return ['ts', 'open', 'high', 'low', 'close', 'volume', 'inserted_at'], []
        cols = ['ts', 'open', 'high', 'low', 'close', 'volume', 'inserted_at']
        if 'inserted_at' not in frame:
            frame = frame.assign(inserted_at=pd.Timestamp('2026-11-17 12:20', tz='UTC'))
        return cols, [tuple(r) for r in frame[cols].itertuples(index=False)]

    db.routes = [('FROM replay.runs', runs),
                 ('FROM intraday_bar_flag_coverage', live_coverage),
                 ('FROM replay.intraday_bars', replay_bars)]
    db.install(monkeypatch)
    for var, value in (('DB_USER', 'u'), ('DB_PASS', 'p'), ('DB_NAME', 'd'), ('DB_HOST', 'h')):
        monkeypatch.setenv(var, value)
    monkeypatch.delenv('REPLAY_RUN_ID', raising=False)
    return db


def _fix_routes(db, monkeypatch, published_rows=()):
    from gcp import replay_full_pull

    def published(sql, params):
        return ['ticker', 'analysis_date', 'run_kind', 'written_at', 'level_basis'], list(published_rows)

    def daily(sql, params):
        cols = ['date', 'open', 'close', 'atr_14', 'atr_5']
        ticker = next(p for p in params if p in fx.TICKERS)
        frame = fx.daily_rows(ticker)
        return cols, [tuple(r) for r in frame[cols].itertuples(index=False)]

    def level_params(sql, params):
        return ['ticker'], []

    db.routes = [('FROM premarket_analysis_history', published),
                 ('FROM market_data_daily', daily),
                 ('FROM ticker_level_params', level_params), *db.routes]

    def load_level_params(query, tickers, session):
        query('SELECT ticker FROM ticker_level_params', {})
        return {}
    monkeypatch.setattr(replay_full_pull, 'load_level_params', load_level_params)
    return fx.install_bucket(monkeypatch, fx.FakeStorage())


def test_fix_flags_io_shape(monkeypatch):
    from gcp import replay_full_pull

    frame = _seven_bars()
    db = _fix_db(monkeypatch, run=_run_row(first=date(2026, 11, 16), last=date(2026, 11, 16)),
                 bars={'frame': frame})
    _fix_routes(db, monkeypatch)
    assert replay_full_pull.fix(RUN) == 0
    reads = [t for t, _ in db.statements]
    assert sum('FROM intraday_bar_flag_coverage' in t for t in reads) == 3
    assert sum('FROM replay.intraday_bars' in t for t in reads) == 3
    flag_transactions = [s for s in db.driver_log if s.startswith('DELETE FROM replay.intraday_bar_flags ')]
    assert len(flag_transactions) == 3
    flag_writes = db.inserted_rows('replay.intraday_bar_flags')
    assert flag_writes and {r['replay_run_id'] for r in flag_writes} == {RUN}
    assert {r['judged_with'] for r in flag_writes} == {'cut'}     # no live coverage: no cut
    coverage = db.inserted_rows('replay.intraday_bar_flag_coverage')
    assert len(coverage) == 3 and {c['cut_source'] for c in coverage} == {'none'}
    from gcp.replay_store import write_targets
    targets = {t for s in db.driver_log for t in (write_targets(s) or ())}
    assert targets == {'replay.intraday_bar_flags', 'replay.intraday_bar_flag_coverage',
                       'replay.premarket', 'replay.runs'}


# -- the premarket reads, each from its own source (Task 7: D5) ------------------

def _et(session, hh, mm, ss=0, us=0):
    from lib.eastern_time import ET
    return datetime(session.year, session.month, session.day, hh, mm, ss, us, tzinfo=ET).astimezone(timezone.utc)


def _prior(ticker, session):
    from gcp.replay_full_pull import prior_inputs
    return prior_inputs(fx.daily_rows(ticker), session)


@pytest.mark.parametrize('ticker, high, low', [
    ('SPY', 752.90, 747.96), ('QQQ', 675.49, 668.33), ('IWM', 276.97, 275.74)])
def test_premarket_reads_are_premarket_snapshot_at_each_cutoff(ticker, high, low):
    from gcp.fetchers.fetch_market_data import PREMARKET_COLUMNS, premarket_snapshot
    from gcp.replay_full_pull import premarket_read

    session = date(2026, 11, 16)
    bars = fx.fresh_bars(ticker, session)
    prior = _prior(ticker, session)
    rf = fx.recorded_filter(ticker, session)
    cutoff = fx.published_cutoff(ticker, session)
    row = premarket_read(ticker, session, bars, prior, None, cutoff, recorded_filter=rf)
    snap = premarket_snapshot(ticker, session, bars[bars['ts'] < cutoff].reset_index(drop=True),
                              prior, None, cutoff, recorded_filter=rf)
    assert row['status'] == 'ok'
    assert {c: row[c] for c in PREMARKET_COLUMNS} == snap
    assert (row['pre_high'], row['pre_low']) == (high, low)
    assert row['cutoff'] == cutoff

    # a bar stamped at the cutoff instant is not read
    at = _et(session, 8, 20)
    spiked = bars.copy()
    spiked.loc[spiked['ts'] == pd.Timestamp(at), 'high'] = 9999.0
    before = premarket_read(ticker, session, bars, prior, None, at, recorded_filter=rf)
    after = premarket_read(ticker, session, spiked, prior, None, at, recorded_filter=rf)
    assert before['pre_high'] == after['pre_high']


def _as_read_record(ticker, session, fetched_at, bars_eastern):
    from gcp.fetchers import premarket_as_read
    from gcp.fetchers.fetch_market_data import minute_bars_request

    frame = bars_eastern.set_index('ts').rename(columns={
        'open': 'Open', 'high': 'High', 'low': 'Low', 'close': 'Close', 'volume': 'Volume'})
    return premarket_as_read.build_record(
        ticker=ticker, session_date=session, fetched_at=fetched_at, bars=frame,
        vendor_params=minute_bars_request(ticker, f'{session:%Y-%m}'), snapshot=None,
        execution=None, task_attempt=None)


def test_each_read_kind_reads_its_own_source():
    from gcp.fetchers import premarket_as_read
    from gcp.replay_full_pull import morning_reads, premarket_rows

    session = date(2026, 11, 13)
    fetched_at = fx.published_cutoff('SPY', session)
    eastern = fx.eastern_bars('SPY', session)
    from lib.eastern_time import utc_to_eastern_naive
    cut_eastern = pd.Timestamp(utc_to_eastern_naive(pd.DatetimeIndex([fetched_at]))[0])
    record = _as_read_record('SPY', session, fetched_at, eastern[eastern['ts'] < cut_eastern])
    name = premarket_as_read.object_name('SPY', session, fetched_at)
    published = [{'fetched_at': fetched_at, 'run_kind': 'scheduled'}]
    reads = morning_reads(session, published, [name])
    assert [(r.read_kind, r.bar_source, r.object_name) for r in reads] == [
        ('refresh_0820', 'as_read', name), ('nightly_0930', 'vendor_revised', None)]

    pull = fx.fresh_bars('SPY', session)
    prior = _prior('SPY', session)
    rf = fx.recorded_filter('SPY', session)
    rows = premarket_rows('SPY', session, pull, reads, {name: record}.__getitem__, prior, None,
                          recorded_filter=rf)
    by_kind = {r['read_kind']: r for r in rows}
    early, nightly = by_kind['refresh_0820'], by_kind['nightly_0930']
    assert early['pre_high'] == 759.75
    assert early['pre_filter_params']['confirmed']['raw_high'] == 759.86
    assert early['as_read_object'] == name and early['bar_source'] == 'as_read'
    assert nightly['pre_high'] == 762.67
    assert nightly['pre_filter_params']['confirmed']['raw_high'] == 762.6931
    assert nightly['as_read_object'] is None

    # a nightly read is never computed from a record
    other = eastern.copy()
    other.loc[other['ts'] == pd.Timestamp('2026-11-13 09:00'), 'high'] = 9999.0
    record2 = _as_read_record('SPY', session, fetched_at, other[other['ts'] < cut_eastern])
    rows2 = premarket_rows('SPY', session, pull, reads, {name: record2}.__getitem__, prior, None,
                           recorded_filter=rf)
    nightly2 = {r['read_kind']: r for r in rows2}['nightly_0930']
    assert {k: nightly2[k] for k in ('pre_high', 'pre_low', 'pre_vwap')} == {
        k: nightly[k] for k in ('pre_high', 'pre_low', 'pre_vwap')}


def test_morning_reads():
    from gcp.fetchers import premarket_as_read
    from gcp.replay_full_pull import morning_reads

    session = date(2026, 11, 16)
    early = _et(session, 8, 20, 58)
    reads = morning_reads(session, [{'fetched_at': early}], [])
    assert [(r.read_kind, r.cutoff, r.bar_source, r.object_name) for r in reads] == [
        ('refresh_0820', early, 'vendor_revised', None),
        ('nightly_0930', _et(session, 9, 30), 'vendor_revised', None)]

    name = premarket_as_read.object_name('SPY', session, early)
    reads = morning_reads(session, [{'fetched_at': early}], [name])
    assert (reads[0].bar_source, reads[0].object_name) == ('as_read', name)

    late = _et(session, 9, 20, 49)
    reads = morning_reads(session, [{'fetched_at': early}, {'fetched_at': late}], [])
    assert [r.read_kind for r in reads] == ['refresh_0820', 'refresh_0920', 'nightly_0930']
    assert reads[1].cutoff == late and reads[1].bar_source == 'vendor_revised'

    reads = morning_reads(session, [], [])
    assert reads[0].cutoff == _et(session, 8, 20) and reads[0].bar_source == 'vendor_revised'
    assert [r.read_kind for r in reads] == ['refresh_0820', 'nightly_0930']

    # with no published fetched_at: the latest object of the slot before 08:30 / 09:30
    first = premarket_as_read.object_name('SPY', session, _et(session, 8, 20, 1))
    second = premarket_as_read.object_name('SPY', session, _et(session, 8, 25, 0))
    too_late = premarket_as_read.object_name('SPY', session, _et(session, 8, 40, 0))
    nine = premarket_as_read.object_name('SPY', session, _et(session, 9, 20, 3))
    reads = morning_reads(session, [{'fetched_at': None}], [first, second, too_late, nine])
    assert [(r.read_kind, r.object_name) for r in reads] == [
        ('refresh_0820', second), ('refresh_0920', nine), ('nightly_0930', None)]
    assert reads[0].cutoff == _et(session, 8, 25)


def test_prior_inputs_read_only_rows_before_the_session():
    from gcp.replay_full_pull import prior_inputs

    session = date(2026, 11, 16)
    daily = fx.daily_rows('SPY')
    base = prior_inputs(daily, session)
    changed = daily.copy()
    own = changed['date'] == session
    for col in ('close', 'open'):
        changed.loc[own, col] = changed.loc[own, col] * 2
    changed.loc[own, 'atr_14'] = 99.0
    assert prior_inputs(changed, session) == base

    def query(sql, params):
        assert 'date < :d' in sql and 'close IS NOT NULL' in sql
        rows = daily[(daily['date'] < params['d']) & daily['close'].notna()]
        return rows.sort_values('date', ascending=False).head(1)

    import gcp.fetchers.fetch_premarket_refresh as refresh
    import gcp.database as database
    original = database.query_to_dataframe
    database.query_to_dataframe = query
    try:
        assert refresh._prior_session_from_db('SPY', session) == base
    finally:
        database.query_to_dataframe = original
    assert base == {'close': 754.37, 'open': daily.loc[daily['date'] == date(2026, 11, 13), 'open'].iloc[0],
                    'atr_14': daily.loc[daily['date'] == date(2026, 11, 13), 'atr_14'].iloc[0],
                    'atr_5': daily.loc[daily['date'] == date(2026, 11, 13), 'atr_5'].iloc[0]}


def test_no_premarket_bars_is_a_row_not_a_gap():
    from gcp.fetchers.fetch_market_data import PREMARKET_COLUMNS
    from gcp.replay_full_pull import premarket_read
    from gcp.replay_store import ReplayRowMissing, read_premarket

    session = date(2026, 11, 16)
    bars = fx.fresh_bars('SPY', session)
    rth = bars[bars['ts'] >= pd.Timestamp(_et(session, 9, 30))]
    row = premarket_read('SPY', session, rth, _prior('SPY', session), None, _et(session, 8, 20))
    assert row['status'] == 'no_premarket_bars'
    assert all(row[c] is None for c in PREMARKET_COLUMNS)

    stored = {('wk-test', 'SPY', session, 'refresh_0820'): row}

    def query(sql, params):
        key = (params['r'], params['t'], params['d'], params['k'])
        found = stored.get(key)
        cols = ['status', *PREMARKET_COLUMNS]
        if found is None:
            return pd.DataFrame(columns=cols)
        return pd.DataFrame([[found[c] for c in cols]], columns=cols)

    assert read_premarket(query, 'wk-test', 'SPY', session, 'refresh_0820') is None
    with pytest.raises(ReplayRowMissing):
        read_premarket(query, 'wk-test', 'QQQ', session, 'refresh_0820')
    ok = premarket_read('SPY', session, bars, _prior('SPY', session), None,
                        fx.published_cutoff('SPY', session),
                        recorded_filter=fx.recorded_filter('SPY', session))
    stored[('wk-test', 'SPY', session, 'refresh_0820')] = ok
    snap = read_premarket(query, 'wk-test', 'SPY', session, 'refresh_0820')
    assert snap['pre_high'] == 752.90 and snap['date'] == session.isoformat()
    assert snap['pre_filter_status'] == 'ok'


def test_fix_premarket_io_shape(monkeypatch):
    from gcp import replay_full_pull

    sessions = [date(2026, 11, d) for d in (9, 10, 11, 12, 13, 16)]
    db = _fix_db(monkeypatch, run=_run_row(first=sessions[0], last=sessions[-1]))
    storage = _fix_routes(db, monkeypatch)
    assert replay_full_pull.fix(RUN) == 0
    texts = [t for t, _ in db.statements]
    assert sum('FROM premarket_analysis_history' in t for t in texts) == 1
    assert sum('FROM market_data_daily' in t for t in texts) == 3
    assert sum('FROM ticker_level_params' in t for t in texts) == 6
    assert len(storage.listings) == 18
    upserts = [s for s in db.driver_log if s.startswith('INSERT INTO replay.premarket ')]
    assert len(upserts) == 3
    written = db.inserted_rows('replay.premarket')
    assert len(written) == 3 * 6 * 2          # refresh_0820 and nightly_0930 per ticker-session
    assert {r['status'] for r in written} == {'no_premarket_bars'}
    fixed = [b for t, b in db.statements if t.startswith("UPDATE replay.runs SET status = 'fixed'")]
    assert len(fixed) == 1


# -- drop, and a whole run's shape (Task 12: D11) --------------------------------

def _drop_db(monkeypatch, counts):
    import gcp.database as database

    reads, writes = [], []

    def query(sql, params=None):
        reads.append((sql, dict(params or {})))
        return pd.DataFrame([counts])
    monkeypatch.setattr(database, 'query_to_dataframe_strict', query)
    monkeypatch.setattr(database, 'execute_sql', lambda sql, params=None: writes.append(sql) or 0)

    class Engine:
        def begin(self):
            raise AssertionError('a transaction was opened')
    monkeypatch.setattr(database, 'get_engine', lambda: Engine())
    monkeypatch.delenv('REPLAY_RUN_ID', raising=False)
    return reads, writes


def test_drop_without_commit_writes_nothing(monkeypatch, capsys):
    from gcp import replay_full_pull
    from gcp.replay_store import REPLAY_TABLES

    counts = {t.split('.', 1)[1]: 2 for t in REPLAY_TABLES}
    reads, writes = _drop_db(monkeypatch, counts)
    storage = fx.install_bucket(monkeypatch, fx.FakeStorage())
    storage.objects = {f'replay/v1/{RUN}/pulls/SPY/2026-11/abc.json.gz': b'x',
                       'replay/v1/other-run/pulls/SPY/2026-11/abc.json.gz': b'y'}
    assert replay_full_pull.drop(RUN, commit=False) == 0
    assert writes == [] and storage.deletes == []
    assert len(storage.objects) == 2
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out['rows'] == counts and out['objects'] == 1 and out['commit'] is False
    assert len(reads) == 1
    assert main_exit(['drop', '--run-id', RUN]) == 0


def main_exit(argv):
    from gcp import replay_full_pull
    return replay_full_pull.main(argv)


import json  # noqa: E402


def test_the_drop_order_deletes_children_first():
    from gcp.replay_full_pull import DROP_STATEMENTS
    from gcp.replay_store import REPLAY_TABLES, write_targets

    order = [write_targets(sql)[0] for sql in DROP_STATEMENTS]
    assert sorted(order) == sorted(REPLAY_TABLES)
    assert order[:3] == ['replay.insight_reports_history', 'replay.insight_runs',
                         'replay.insight_reports']
    assert order[-1] == 'replay.runs'
    assert all('WHERE replay_run_id = :r' in sql for sql in DROP_STATEMENTS)


class _Store:
    """The replay store a whole hermetic run writes, read back by its own
    later steps: every write reaches the RecordingDb's fenced driver, and the
    run's reads are answered from what it wrote."""

    def __init__(self, db, published, extra=None):
        self.db, self.published = db, published
        self.extra = extra or {}
        self.reads: list = []

    def _bound(self, prefix):
        return [b for t, b in self.db.statements if t.lstrip().startswith(prefix)]

    def run(self):
        start = self._bound('INSERT INTO replay.runs')[0]
        status = 'pulling'
        for text, bound in self.db.statements:
            if text.startswith('UPDATE replay.runs SET status = %s'):
                status = bound['status']
            elif text.startswith("UPDATE replay.runs SET status = 'fixed'"):
                status = 'fixed'
            elif text.startswith("UPDATE replay.runs SET status = 'compared'"):
                status = 'compared'
        return {'tickers': start['tickers'], 'first_session': start['first'],
                'last_session': start['last'], 'status': status,
                'params': json.loads(start['params']), 'bar_source': None}

    def __call__(self, sql, params=None, **kw):
        params = dict(params or {})
        self.reads.append((sql, params))
        frame = lambda rows, cols=None: pd.DataFrame(rows, columns=cols)  # noqa: E731
        if 'FROM replay.runs' in sql:
            if not self._bound('INSERT INTO replay.runs'):
                return frame([], ['params'])
            return frame([self.run()])
        if 'FROM replay.pulls' in sql:
            return frame([(b['ticker'], b['month']) for b in self._bound('INSERT INTO replay.pulls')
                          if b['reason'] == 'success'], ['ticker', 'month'])
        if 'FROM replay.intraday_bars' in sql:
            rows = [r for r in self.db.inserted_rows('replay.intraday_bars')
                    if r['ticker'] == params['t'] and params['start'] <= r['ts'] < params['end']]
            out = frame(rows, ['ts', 'open', 'high', 'low', 'close', 'volume'])
            out['inserted_at'] = pd.Timestamp('2026-11-17 12:30', tz='UTC')
            out['ts'] = pd.to_datetime(out['ts'], utc=True)  # tz-ok: aware instants as written
            return out
        if 'FROM replay.intraday_bar_flags' in sql:
            return frame([r for r in self.db.inserted_rows('replay.intraday_bar_flags')
                          if r['ticker'] == params['t']])
        if 'FROM replay.premarket ' in sql or sql.rstrip().endswith('FROM replay.premarket WHERE replay_run_id = :r'):
            return frame(self.db.inserted_rows('replay.premarket'))
        if 'FROM replay.premarket_analysis_history' in sql:
            return frame(self.extra.get('replay_brief', []))
        if 'FROM replay.insight_reports' in sql:
            return frame(self.extra.get('replay_insight', []))
        if 'FROM premarket_analysis_history' in sql:
            return frame(self.published)
        if 'FROM insight_reports_history' in sql:
            return frame(self.extra.get('published_insight', []))
        if 'FROM market_data_intraday' in sql:
            if params['start'] <= pd.Timestamp('2026-11-16 12:00', tz='UTC') < params['end']:
                return fx.fresh_bars(params['t'], date(2026, 11, 16))
            return frame([], ['ts', 'open', 'high', 'low', 'close', 'volume'])
        if 'FROM market_data_daily' in sql:
            rows = fx.daily_rows(params.get('t') or 'SPY')
            if 'pre_high' in sql:
                return pd.concat([fx.daily_rows(t) for t in params['tickers']])
            return rows[['date', 'open', 'close', 'atr_14', 'atr_5']]
        if 'FROM intraday_bar_flag_coverage' in sql or 'FROM intraday_bar_flags' in sql:
            return frame([], ['month', 'checked_at', 'first_judged_ts', 'last_judged_ts'])
        raise AssertionError(f'unexpected read: {sql[:200]}')


def test_a_week_runs_end_to_end(pull_env, monkeypatch):
    """pull, fix and compare for 2026-11-16 on the fixtures with the vendor
    stubbed: every step exits 0, replay.runs moves pulling, pulled, fixed,
    compared, and no statement of the whole run writes outside schema replay
    or reads a relation but the ones the fix and the comparison list."""
    import gcp.database as database
    from gcp import replay_compare, replay_full_pull
    from gcp.replay_store import write_targets

    db, storage, install_vendor = pull_env
    install_vendor({**{(t, '2026-11'): fx.vendor_body(t, fx.eastern_bars(t, date(2026, 11, 16)))
                       for t in fx.TICKERS},
                    **{(t, '2026-10'): fx.one_bar_body(t, '2026-10-30 19:59:00') for t in fx.TICKERS}})
    published = []
    for t in fx.TICKERS:
        row = fx.published_row(t, date(2026, 11, 16))
        published.append({**row, 'level_basis': {'premarket': row['premarket']}})
    brief_rows = [{**r, 'run_kind': 'replay_refresh'} for r in published]
    store = _Store(db, published, extra={'replay_brief': brief_rows})
    monkeypatch.setattr(database, 'query_to_dataframe_strict', store)
    monkeypatch.setattr(replay_full_pull, 'load_level_params', lambda q, tickers, s: {})

    assert replay_full_pull.pull(RUN, list(fx.TICKERS), date(2026, 11, 16), date(2026, 11, 16),
                                 today=date(2026, 11, 17), sleep=lambda s: None) == 0
    assert store.run()['status'] == 'pulled'
    assert replay_full_pull.fix(RUN) == 0
    assert store.run()['status'] == 'fixed'
    assert replay_compare.compare(RUN) == 0
    assert store.run()['status'] == 'compared'

    statuses = []
    for text, bound in db.statements:
        if text.startswith('INSERT INTO replay.runs'):
            statuses.append('pulling')
        elif text.startswith('UPDATE replay.runs SET status = %s'):
            statuses.append(bound['status'])
        elif "SET status = 'fixed'" in text:
            statuses.append('fixed')
        elif "SET status = 'compared'" in text:
            statuses.append('compared')
    assert statuses == ['pulling', 'pulled', 'fixed', 'compared']

    classified = [write_targets(s) for s in db.driver_log]
    assert None not in classified
    assert {t for found in classified for t in found} <= {
        'replay.runs', 'replay.pulls', 'replay.intraday_bars', 'replay.intraday_bar_flags',
        'replay.intraday_bar_flag_coverage', 'replay.premarket'}
    allowed = {'market_data_daily', 'premarket_analysis_history', 'intraday_bar_flag_coverage',
               'market_data_intraday', 'intraday_bar_flags', 'insight_reports_history'}
    from tests.gcp.test_premarket_brief_replay_store import _relations
    for sql, _ in store.reads:
        for relation in _relations(sql):
            assert relation.startswith('replay.') or relation in allowed, (relation, sql[:120])
    report = [n for n in storage.objects if n.endswith('summary.json')]
    assert len(report) == 1
    summary = json.loads(storage.objects[report[0]])
    assert summary['families']['bars']['matched'] == sum(
        len(fx.fresh_bars(t, date(2026, 11, 16))) for t in fx.TICKERS)
    assert summary['families']['bars']['not_equal'] == 0
