"""FEAT-REPLAY-001 D7: the insight under a replay run reads the run's own brief
and premarket rows, reads nothing outside its allowlist, writes only schema
replay and never fans out.

Spec: docs/superpowers/specs/2026-11-17-feat-replay-001-full-pull-replay-r2.md
(Design 6, #2077 gaps 1 and 3). The job runs through gcp.insight_pipeline_job
.main and the real orchestrator with the LLM mocked
(tests/agents/test_agent_orchestrator.py's _MockLLM), over the real
gcp.database and the real lib.agents.model_routing.connect(): both reach a
recording driver (tests/gcp/replay_fixtures.DriverDb), so every statement is
recorded where it reaches the driver and the write fence is production's.
Reads answers what the summarizers and the rate lookup read through
gcp.database, as they wrote it; the writer connection's statements (the run
rows, the reports, the routes and the watchlist) are answered and kept in
`log`. Every run also fails on any ReplayWriteRefused raised, a swallowed one
included.
"""
from __future__ import annotations

import json
import math
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest

from gcp import insight_pipeline_job as job
from tests.gcp import replay_fixtures as fx

RUN = 'wk-test'
SESSION = date(2026, 11, 16)
AS_OF = '2026-11-16T08:45:00-05:00'
INSTANT = datetime.fromisoformat(AS_OF)
CHAIN_DATE = date(2026, 11, 13)
ROOT = Path(__file__).resolve().parents[2]

ALLOWED_READS = frozenset({
    'market_data_daily', 'etf_options_snapshots', 'daily_rates', 'economic_events',
    'earnings_calendar', 'news_sentiment', 'sec_filings', 'journal_entries',
    'ticker_level_params', 'level_param_policy', 'model_routing', 'watchlists',
    'watchlist_history', 'watchlist_history_origin',
})


def _relations(text: str) -> set:
    text = re.sub(r'\b(?:EXTRACT|SUBSTRING|TRIM)\s*\([^)]*\)', ' ', text, flags=re.I)
    ctes = set(re.findall(r'(?:\bWITH|,)\s+([a-z_]\w*)\s+AS\s*\(', text, re.I))
    found = set()
    for name in re.findall(r'\b(?:FROM|JOIN)\s+([a-z_][\w.]*)(?!\s*\()', text, re.I):
        name = name.lower()
        if name not in ctes and name not in ('lateral', 'unnest', 'generate_series'):
            found.add(name)
    return found


def _stored_basis(ticker: str, fetched_at: str | None = None) -> dict:
    raw = json.loads((ROOT / 'tests' / 'fixtures' / 'premarket_2026_11_16' / 'brief_rows.json').read_text())
    for row in raw['rows']:
        rec = dict(zip(raw['columns'], row))
        if rec['ticker'] == ticker:
            basis = dict(rec['level_basis'])
            if fetched_at is not None:
                basis['premarket'] = {**basis['premarket'], 'fetched_at': fetched_at}
            return basis
    raise KeyError(ticker)


def _daily_rows(ascending: bool, n: int):
    rows = []
    d = SESSION - timedelta(days=1)
    i = 0
    while len(rows) < n:
        if d.weekday() < 5:
            close = 750.0 * (1 + 0.005 * math.sin(i * 0.13 + 0.5))
            open_ = 750.0 * (1 + 0.005 * math.sin(i * 0.13))
            rows.append({'date': d, 'open': open_, 'high': max(open_, close) * 1.002,
                         'low': min(open_, close) * 0.998, 'close': close, 'volume': 50_000_000,
                         'sma_200': 740.0, 'ema_20': 748.0, 'ema_50': 745.0, 'rsi_14': 55.0,
                         'macd': 0.5, 'macd_signal': 0.4, 'macd_histogram': 0.1,
                         'bb_upper': 760.0, 'bb_lower': 740.0, 'bb_pct': 0.6, 'atr_14': 11.0,
                         'rvol': 1.0, 'volatility_20d': 0.15, 'price_vs_ema20': 0.002})
            i += 1
        d -= timedelta(days=1)
    return list(reversed(rows)) if ascending else rows


def _chain_rows(gamma: bool):
    rows = []
    for strike in (740, 745, 750, 755, 760):
        for kind in ('calls', 'puts'):
            for exp in ('2026-11-20', '2026-12-18'):
                if gamma:
                    rows.append({'option_type': kind, 'strike': float(strike), 'expiration': exp,
                                 'open_interest': 10_000 if kind == 'calls' else 8_000,
                                 'gamma': 0.02, 'vega': 0.15,
                                 'delta': 0.5 if kind == 'calls' else -0.45,
                                 'bid': 1.10, 'ask': 1.20, 'mark': 1.15, 'last_price': 1.15,
                                 'implied_volatility': 0.18, 'snapshot_date': CHAIN_DATE})
                else:
                    rows.append({'option_type': kind, 'strike': float(strike), 'volume': 1_000,
                                 'open_interest': 5_000, 'implied_volatility': 0.18,
                                 'delta': 0.5 if kind == 'calls' else -0.45,
                                 'snapshot_date': CHAIN_DATE})
    return rows


class Reads:
    """Answers and records every read of the summarizers and the rate lookup."""

    def __init__(self, run_tickers=('SPY', 'QQQ', 'IWM'), basis_fetched_at=None, missing_basis=()):
        from tests.lib.level_params_fixtures import legacy_db

        self.seen: list = []
        self.run_tickers = list(run_tickers)
        self.basis_fetched_at = basis_fetched_at
        self.missing_basis = set(missing_basis)
        import sqlite3

        # The job runs in a worker thread (_main); the SQLite stand-in for the
        # level parameter tables is shared with it.
        self.params_db = legacy_db(['SPY', 'QQQ', 'IWM'],
                                   conn=sqlite3.connect(':memory:', check_same_thread=False))
        self.premarket = self._premarket_rows()

    @staticmethod
    def _premarket_rows():
        from gcp.replay_full_pull import premarket_read, prior_inputs

        rows = {}
        for ticker in ('SPY', 'QQQ', 'IWM'):
            bars = fx.fresh_bars(ticker, SESSION)
            rows[ticker] = premarket_read(
                ticker, SESSION, bars, prior_inputs(fx.daily_rows(ticker), SESSION), None,
                fx.published_cutoff(ticker, SESSION),
                recorded_filter=fx.recorded_filter(ticker, SESSION))
        return rows

    def __call__(self, sql, params=None, **_kw):
        params = dict(params or {})
        self.seen.append((sql, params))
        if 'FROM replay.runs' in sql:
            return pd.DataFrame([{'tickers': self.run_tickers}])
        if 'FROM replay.premarket ' in sql:
            from gcp.fetchers.fetch_market_data import PREMARKET_COLUMNS
            row = self.premarket[params['t']]
            cols = ['status', *PREMARKET_COLUMNS]
            return pd.DataFrame([[row[c] for c in cols]], columns=cols)
        if 'FROM replay.premarket_analysis' in sql:
            if params['t'] in self.missing_basis:
                return pd.DataFrame(columns=['level_basis'])
            return pd.DataFrame([{'level_basis': _stored_basis(params['t'], self.basis_fetched_at)}])
        if 'level_param_policy' in sql or 'ticker_level_params' in sql:
            return self.params_db.query(sql, params)
        if 'FROM daily_rates' in sql:
            return pd.DataFrame([{'date': CHAIN_DATE, 'dgs3mo': 4.0, 'sp500_div_yld': 1.3}])
        if 'market_data_daily' in sql:
            if 'ORDER BY date ASC' in sql:
                return pd.DataFrame(_daily_rows(True, 420))
            return pd.DataFrame(_daily_rows(False, 2))
        if 'etf_options_snapshots' in sql:
            return pd.DataFrame(_chain_rows(gamma='gamma' in sql))
        return pd.DataFrame()


def _writer_answer(log, sql, params):
    """A statement on a model_routing.connect() connection, as the job wrote
    it (%s and a tuple): kept in `log` and answered."""
    from tests.agents.test_agent_orchestrator import ALL_ROLES

    log.append((sql, tuple(params or ())))
    if 'RETURNING id' in sql:
        return ['id'], [(params[1],)]
    if sql.lstrip().upper().startswith(('SELECT', 'WITH', '(')):
        if 'FROM model_routing' in sql:
            stamp = datetime(2026, 1, 1, tzinfo=timezone.utc)
            return (['role', 'provider', 'model', 'updated_at', 'updated_by'],
                    [(role, 'vertex', 'gemini-2.0-flash', stamp, 'test') for role in ALL_ROLES])
        if 'watchlist_history_origin' in sql or 'horizon' in sql:
            return ['ts'], [(datetime(2026, 1, 1, tzinfo=timezone.utc),)]
        if 'watchlist' in sql:
            return ['ticker'], [('SPY',), ('QQQ',), ('IWM',)]
        return [], []
    return None


_DRIVERS: list = []


@pytest.fixture(autouse=True)
def _no_refusal():
    """Fail any test in which a ReplayWriteRefused was raised, a swallowed
    one included, unless the test took the refusals it expected."""
    _DRIVERS.clear()
    yield
    refused = [exc for driver in _DRIVERS for exc in driver.refused]
    _DRIVERS.clear()
    assert refused == [], [str(exc) for exc in refused]


@pytest.fixture
def replay_env(monkeypatch):
    """REPLAY_RUN_ID, INSIGHT_AS_OF and the mocks; returns a callable that
    installs the reads and the writer connection."""
    import lib.agents.embeddings as embeddings
    import lib.strat as lib_strat
    import requests
    from lib.agents import orchestrator
    from lib.options_greeks import get_rate_and_yield
    from tests.agents.test_agent_orchestrator import _MockLLM, _mock_factory_ctor

    for name in ('INSIGHT_RUN_ID', 'INSIGHT_TICKER', 'INSIGHT_FANOUT', 'INSIGHT_UPDATE',
                 'INSIGHT_TRIGGERED_BY', 'INSIGHT_UNIVERSE', 'CLOUD_SQL_CONNECTION_NAME',
                 'CLOUD_SQL_URL'):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv('REPLAY_RUN_ID', RUN)
    monkeypatch.setenv('INSIGHT_AS_OF', AS_OF)
    monkeypatch.setenv('INSIGHT_TICKERS', 'SPY')
    get_rate_and_yield.cache_clear()

    def install(reads: Reads):
        log: list = []

        def answer(sql, params, channel):
            if channel == 'connect':
                return _writer_answer(log, sql, params)
            return reads(sql, params)
        driver = fx.DriverDb(answer=answer).install(monkeypatch)
        _DRIVERS.append(driver)
        install.driver = driver
        mock = _MockLLM()
        real = orchestrator.run_insight_pipeline

        async def pipeline(ticker, as_of=None, **kw):
            kw['llm_factory'] = _mock_factory_ctor(mock)
            return await real(ticker, as_of=as_of, **kw)
        monkeypatch.setattr(job, 'run_insight_pipeline', pipeline)

        async def embed(text):
            return [0.0] * 768
        monkeypatch.setattr(embeddings, 'embed_text', embed)

        def strat_status(ticker, *a, **k):
            return {'available': True, 'ticker': ticker, 'date': '2026-11-13', 'last_candle': '2U',
                    'in_force_combo': None, 'strat_setup': False, 'ftfc_score': 0.6,
                    'ftfc_direction': 'bullish', 'trigger_high': 760.0, 'trigger_low': 740.0}
        monkeypatch.setattr(lib_strat, 'compute_strat_status', strat_status)

        def no_post(*a, **k):
            raise AssertionError('a Discord push under a replay run')
        monkeypatch.setattr(requests, 'post', no_post)
        enqueued = []
        monkeypatch.setattr(job, 'enqueue_insight_task',
                            lambda *a, **k: enqueued.append((a, k)))
        return log, enqueued
    return install


def _main(argv=()):
    """job.main in a fresh thread (asyncio.run there is unaffected by a loop
    another test left on the main thread; tests/gcp/test_insight_pipeline_job.py)."""
    import threading

    box = {}

    def runner():
        try:
            box['code'] = job.main(list(argv))
        except BaseException as exc:   # re-raised on the caller's thread
            box['error'] = exc
    t = threading.Thread(target=runner)
    t.start()
    t.join()
    if 'error' in box:
        raise box['error']
    return box['code']


def _writes(log):
    return [(sql, params) for sql, params in log
            if not sql.lstrip().upper().startswith(('SELECT', 'WITH', '('))]


def _table_of(sql):
    m = re.search(r'\b(?:INSERT INTO|UPDATE)\s+([\w.]+)', sql)
    return m.group(1) if m else None


def test_replay_run_reads_the_runs_brief_and_writes_the_store_only(replay_env, caplog):
    from lib.strat_levels import LIVE_LEVEL_BASIS_SQL, SESSION_PREMARKET_SQL

    reads = Reads()
    log, enqueued = replay_env(reads)
    assert _main() == 0

    texts = [sql for sql, _ in reads.seen]
    # (a) the basis and the premarket are the run's own rows
    basis_reads = [(sql, p) for sql, p in reads.seen if 'FROM replay.premarket_analysis' in sql]
    premarket_reads = [(sql, p) for sql, p in reads.seen if 'FROM replay.premarket ' in sql]
    assert basis_reads and all(p['r'] == RUN and p['t'] == 'SPY' for _, p in basis_reads)
    assert premarket_reads and all(p['k'] == 'refresh_0820' for _, p in premarket_reads)
    live_basis = ' '.join(LIVE_LEVEL_BASIS_SQL.split())
    for sql in texts:
        assert live_basis not in ' '.join(sql.split())
        assert 'FROM premarket_analysis' not in sql
    session_premarket_tail = 'FROM market_data_daily WHERE ticker = :ticker AND date = :d LIMIT 1'
    assert session_premarket_tail in SESSION_PREMARKET_SQL
    assert not any(session_premarket_tail in s for s in texts)

    # (b) every other relation read is allowlisted, and the rate read was issued
    log_reads = [(sql, p) for sql, p in log if sql.lstrip().upper().startswith(('SELECT', 'WITH', '('))]
    for sql, params in [*reads.seen, *log_reads]:
        for relation in _relations(sql):
            if relation.startswith('replay.'):
                continue
            assert relation in ALLOWED_READS, (relation, sql[:160])
    assert any('FROM daily_rates' in s for s in texts)
    for sql, params in reads.seen:
        if 'FROM news_sentiment' in sql and 'relevance_score >= 0.7' in sql:
            assert 'published_ts < CAST(:as_of AS timestamptz)' in sql
        if 'FROM sec_filings' in sql:
            assert 'filing_date < CAST(:session AS date)' in sql
        if 'FROM journal_entries' in sql:
            assert 'exit_ts < CAST(:as_of AS timestamptz)' in sql
        if 'etf_options_snapshots' in sql:
            assert 'snapshot_date < :as_of' in sql

    # (c) every write names a replay insight table, with the run id first
    writes = _writes(log)
    assert writes
    assert {_table_of(sql) for sql, _ in writes} == {
        'replay.insight_runs', 'replay.insight_reports', 'replay.insight_reports_history'}
    assert all(params[0] == RUN for sql, params in writes if sql.lstrip().upper().startswith('INSERT'))
    history = [p for sql, p in writes if 'replay.insight_reports_history' in sql]
    assert history and history[0][-1] == f'replay:{RUN}' and history[0][-2] == 'replay_refresh'
    report = [p for sql, p in writes if 'INSERT INTO replay.insight_reports\n' in sql
              or 'INSERT INTO replay.insight_reports ' in sql or
              re.search(r'INSERT INTO replay\.insight_reports\s*\n?\s*\(replay_run_id, id,', sql)]
    assert report and report[0][-1] == 'replay'
    # (d) nothing enqueued, no Discord push
    assert enqueued == []
    assert 'insight_discord_push' not in Path(job.__file__).read_text()

    # (e) at the driver: both connection paths were used, the engine was
    # built under the run, every write names schema replay, and no read
    # failed (query_to_dataframe logs and returns an empty frame)
    import gcp.database as database
    from gcp.replay_store import write_targets

    driver = _DRIVERS[-1]
    assert {channel for channel, _, _ in driver.statements} == {'engine', 'connect'}
    assert database._engine is not None and database._engine._replay_run_id == RUN
    driver_writes = driver.writes()
    assert driver_writes and len(driver_writes) == len(writes)
    for text in driver_writes:
        assert all(t.startswith('replay.') for t in write_targets(text)), text[:200]
    assert 'Cloud SQL query failed' not in caplog.text


def test_a_date_only_as_of_exits_1_before_any_read(replay_env, monkeypatch):
    reads = Reads()
    log, enqueued = replay_env(reads)
    monkeypatch.setenv('INSIGHT_AS_OF', '2026-11-16')
    assert _main() == 1
    assert reads.seen == [] and log == []


def test_replay_batch_runs_in_process_and_writes_the_store(replay_env, monkeypatch):
    reads = Reads()
    log, enqueued = replay_env(reads)
    monkeypatch.delenv('INSIGHT_TICKERS')
    monkeypatch.delenv('INSIGHT_FANOUT', raising=False)
    assert job._fanout_enabled() is False
    assert _main() == 0
    assert enqueued == []
    writes = _writes(log)
    upserts = [p for sql, p in writes if re.search(r'INSERT INTO replay\.insight_reports\s*\(', sql)
               and 'history' not in sql]
    runs = [p for sql, p in writes if 'INSERT INTO replay.insight_runs' in sql]
    assert sorted(p[2] for p in upserts) == ['IWM', 'QQQ', 'SPY']
    assert sorted(p[2] for p in runs) == ['IWM', 'QQQ', 'SPY']
    assert not any(re.search(r'(?<!replay\.)\binsight_runs\b', sql) for sql, _ in writes)


def test_enqueue_refuses_under_a_run(monkeypatch):
    from gcp import insight_tasks
    from gcp.replay_store import ReplayConfigError

    monkeypatch.setenv('REPLAY_RUN_ID', RUN)
    with pytest.raises(ReplayConfigError):
        insight_tasks.enqueue_insight_task('run-1', 'SPY')


@pytest.mark.parametrize('setup', ['on_demand_child', 'ticker_outside', 'no_as_of'])
def test_replay_refusals(replay_env, monkeypatch, setup):
    reads = Reads()
    log, enqueued = replay_env(reads)
    if setup == 'on_demand_child':
        monkeypatch.setenv('INSIGHT_RUN_ID', 'child-run')
        monkeypatch.setenv('INSIGHT_TICKER', 'SPY')
    elif setup == 'ticker_outside':
        monkeypatch.setenv('INSIGHT_TICKERS', 'AAPL')
    elif setup == 'no_as_of':
        monkeypatch.delenv('INSIGHT_AS_OF')
    assert _main() == 2
    assert reads.seen == [] and log == []


def test_a_ticker_outside_the_run_exits_2(replay_env, monkeypatch):
    reads = Reads(run_tickers=('SPY',))
    log, enqueued = replay_env(reads)
    monkeypatch.setenv('INSIGHT_TICKERS', 'QQQ')
    assert _main() == 2
    assert [s for s, _ in reads.seen if 'FROM replay.runs' not in s] == [] and log == []


def test_a_failed_ticker_fails_the_replay_batch(replay_env, monkeypatch):
    reads = Reads(missing_basis=('QQQ',))
    log, enqueued = replay_env(reads)
    monkeypatch.setenv('INSIGHT_TICKERS', 'SPY,QQQ')
    assert _main() == 1
    failed = [p for sql, p in _writes(log) if "status='failed'" in sql]
    assert len(failed) == 1 and 'holds no level basis' in failed[0][0]
    done = [p for sql, p in _writes(log) if "status='done'" in sql]
    assert len(done) == 1


def test_calibration_refusal_is_not_swallowed(monkeypatch):
    import lib.agents.summarizers as summarizers
    import lib.level_calibration as calibration
    from gcp.replay_store import ReplayWriteRefused

    def refuse(*a, **k):
        raise ReplayWriteRefused('INSERT INTO ticker_level_params', ('ticker_level_params',), 'driver')
    monkeypatch.setattr(calibration, 'calibrate_ticker', refuse)
    with pytest.raises(ReplayWriteRefused):
        summarizers._calibrate_on_demand('SPY', SESSION, object())


def test_a_refused_write_ends_the_batch(replay_env, monkeypatch):
    from gcp.replay_store import ReplayWriteRefused

    reads = Reads()
    log, enqueued = replay_env(reads)

    def refuse(*a, **k):
        raise ReplayWriteRefused('INSERT INTO insight_reports_history', ('insight_reports_history',),
                                 'driver')
    monkeypatch.setattr(job, '_insert_report_history', refuse)
    with pytest.raises(ReplayWriteRefused):
        _main()
    # The stub's own refusal is the one expected.
    driver = _DRIVERS[-1]
    assert {exc.targets for exc in driver.refused} == {('insight_reports_history',)}
    driver.refused.clear()


@pytest.mark.parametrize('run', [RUN, None])
def test_the_history_writer_closes_its_connection_on_any_failure(monkeypatch, run):
    """_insert_report_history closes the connection when building the row
    fails, as on main, under a run and without one."""
    from types import SimpleNamespace

    closed = []

    class _Conn:
        def cursor(self):
            raise AssertionError('no statement once the row cannot be built')

        def close(self):
            closed.append(True)

    def unserialisable():
        raise ValueError('report does not serialise (test)')

    report = SimpleNamespace(ticker='SPY', as_of=INSTANT, model_dump_json=unserialisable,
                             model_versions={}, run_cost_usd=0.0, per_role_cost={},
                             run_latency_ms=1)
    if run is None:
        monkeypatch.delenv('REPLAY_RUN_ID', raising=False)
    else:
        monkeypatch.setenv('REPLAY_RUN_ID', run)
    monkeypatch.setattr(job, 'connect', lambda: _Conn())
    with pytest.raises((ValueError, AssertionError)):
        job._insert_report_history(report, 'run-1', 'scheduled', None)
    assert closed == [True]


def test_the_scheduled_replay_keeps_no_unused_instant():
    import ast
    import inspect

    tree = ast.parse(inspect.getsource(job._run_scheduled))
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    assert 'replay_as_of' not in names


def test_a_basis_built_after_the_instant_is_refused(replay_env):
    reads = Reads(basis_fetched_at='2026-11-16T14:20:49+00:00')    # 09:20:49 ET
    log, enqueued = replay_env(reads)
    assert _main() == 1
    assert not [p for sql, p in _writes(log) if 'replay.insight_reports' in sql]
