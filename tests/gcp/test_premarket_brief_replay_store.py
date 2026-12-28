"""FEAT-REPLAY-001 D6: the premarket brief under a replay run reads the run's
premarket rows and writes only schema replay.

Spec: docs/superpowers/specs/2026-11-17-feat-replay-001-full-pull-replay-r2.md
(Design 5). The brief runs through gcp.premarket_brief.main, the production
entry, over the real gcp.database: its engine is the one get_engine builds
under the run, on a recording driver (tests/gcp/replay_fixtures.DriverDb), so
every statement is recorded where it reaches the driver and the write fence
is production's. tests/gcp/brief_dry_run_helpers.py's RecordingDb answers
each statement as the brief wrote it and keeps the frames the writers were
handed, from the 2026-11-16 loader frames and level parameters of
tests/fixtures/premarket_2026_11_16/ and the run's replay.premarket rows
computed by gcp.replay_full_pull.premarket_read on the experiment's bars
(tests/fixtures/replay_2026_11/). Every run also fails on any refusal the
fence raised, a swallowed one included.
"""
from __future__ import annotations

import re
from datetime import date, time

import pandas as pd
import pytest

import gcp.database as _database
from tests.gcp import brief_dry_run_helpers as dry
from tests.gcp import replay_fixtures as fx
from tests.gcp import run_brief_2026_11_16 as brief_16

# gcp.database as production has it, before any test replaces a name.
REAL = {name: getattr(_database, name) for name in (
    'query_to_dataframe', 'query_to_dataframe_strict', 'execute_sql', 'upsert_dataframe',
    'bulk_insert_dataframe', 'get_engine', 'is_cloud_sql_configured')}

RUN = 'wk-test'
SESSION = date(2026, 11, 16)
TICKERS = ('SPY', 'QQQ', 'IWM')

# The relations a replay brief may read besides its own run's rows (D6 (c)).
REFERENCE_READS = frozenset({
    'market_data_daily', 'ticker_level_params', 'level_param_policy', 'ticker_calibration',
    'watchlists', 'etf_options_snapshots', 'economic_events', 'earnings_calendar',
    'earnings_reactions', 'earnings_calibration',
})
# The earnings and AMC sections join the session-day rows of earnings
# reporters (gcp/premarket_brief.py, the two LEFT JOINs on md.date).
SESSION_DAY_JOINS = ('md.date = ec.earnings_date', 'md.date = :today')
LIVE_TABLES = re.compile(r'(?<![\w.])(?:public\.)?(premarket_analysis|market_data_intraday)\b')


def _premarket_rows(kind_cutoffs: dict) -> dict:
    """(ticker, read_kind) -> the run's replay.premarket row."""
    from gcp.replay_full_pull import premarket_read, prior_inputs

    rows = {}
    for ticker in TICKERS:
        bars = fx.fresh_bars(ticker, SESSION)
        prior = prior_inputs(fx.daily_rows(ticker), SESSION)
        for kind, cutoff in kind_cutoffs.items():
            cut = cutoff(ticker) if callable(cutoff) else cutoff
            rows[(ticker, kind)] = premarket_read(
                ticker, SESSION, bars, prior, None, cut,
                recorded_filter=fx.recorded_filter(ticker, SESSION))
    return rows


def _replay_premarket_route(rows: dict, missing=()):
    from gcp.fetchers.fetch_market_data import PREMARKET_COLUMNS

    cols = ['status', *PREMARKET_COLUMNS]

    def answer(sql, params):
        assert params['r'] == RUN and str(params['d']) == SESSION.isoformat(), params
        key = (params['t'], params['k'])
        if key not in rows or params['t'] in missing:
            return pd.DataFrame(columns=cols)
        row = rows[key]
        return pd.DataFrame([[row[c] for c in cols]], columns=cols)
    return answer


def _runs_route(tickers=TICKERS):
    def answer(sql, params):
        assert params['r'] == RUN
        return pd.DataFrame([{'tickers': list(tickers)}])
    return answer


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


def _at_the_driver(monkeypatch, db):
    """Undo dry.install's stand-ins for gcp.database: the real readers,
    writers and engine run over a DriverDb whose answers and record are
    `db`'s. The writers are wrapped only to keep db.frames and db.calls."""
    driver = fx.DriverDb(answer=lambda sql, params, channel: db.run(channel, sql, params))
    driver.install(monkeypatch)
    for name in ('query_to_dataframe', 'query_to_dataframe_strict', 'get_engine',
                 'is_cloud_sql_configured'):
        monkeypatch.setattr(_database, name, REAL[name])

    def framed(name):
        real = REAL[name]

        def wrapper(df, table, *a, **k):
            db.calls[name] += 1
            db.frames[name].append((table, df.copy()))
            return real(df, table, *a, **k)
        return wrapper

    def execute_sql(sql, params=None):
        db.calls['execute_sql'] += 1
        return REAL['execute_sql'](sql, params)

    for name in ('upsert_dataframe', 'bulk_insert_dataframe'):
        monkeypatch.setattr(_database, name, framed(name))
    monkeypatch.setattr(_database, 'execute_sql', execute_sql)
    db.driver = driver
    _DRIVERS.append(driver)
    return driver


def _install(monkeypatch, *, rows=None, missing=(), run_tickers=TICKERS, tickers_env=None):
    from lib.eastern_time import eastern_bounds_utc

    if rows is None:
        late = eastern_bounds_utc(SESSION, time(9, 20, 49), time(9, 20, 49))[0]
        rows = _premarket_rows({'refresh_0820': lambda t: fx.published_cutoff(t, SESSION),
                                'refresh_0920': late})
    frames = brief_16.daily_frames(monkeypatch)
    frames = {t: frames[t] for t in run_tickers}
    db = brief_16._Db(frames, routes=[
        ('FROM replay.premarket ', _replay_premarket_route(rows, missing)),
        ('FROM replay.runs', _runs_route(run_tickers)),
    ], params_db=brief_16._LevelParams())
    pb = dry.install(monkeypatch, db, as_of=SESSION.isoformat())
    _at_the_driver(monkeypatch, db)
    if tickers_env is None:
        monkeypatch.delenv('BRIEF_TICKERS', raising=False)
    else:
        monkeypatch.setenv('BRIEF_TICKERS', tickers_env)
    monkeypatch.setenv('REPLAY_RUN_ID', RUN)
    monkeypatch.setenv('BRIEF_POST_TO_DISCORD', 'true')
    monkeypatch.setenv('DISCORD_WEBHOOK_URL', 'https://discord.invalid/webhook')
    import lib.strat_levels as sl

    handed = []
    real = pb.build_session_levels

    def spy(ticker, session_date, df, atrs, premarket, *a, **k):
        handed.append((ticker, premarket))
        return real(ticker, session_date, df, atrs, premarket, *a, **k)
    monkeypatch.setattr(pb, 'build_session_levels', spy)
    assert sl  # imported for the counted persist_level_map wrapper
    return pb, db, rows, handed


def _relations(text: str) -> set:
    # FROM inside EXTRACT(...), SUBSTRING(...) and TRIM(...) names a column.
    text = re.sub(r'\b(?:EXTRACT|SUBSTRING|TRIM)\s*\([^)]*\)', ' ', text, flags=re.I)
    ctes = set(re.findall(r'(?:\bWITH|,)\s+([a-z_]\w*)\s+AS\s*\(', text, re.I))
    found = set()
    for name in re.findall(r'\b(?:FROM|JOIN)\s+([a-z_][\w.]*)(?!\s*\()', text, re.I):
        name = name.lower()
        if name in ctes or name in ('lateral', 'unnest', 'generate_series', 'jsonb_array_elements'):
            continue
        found.add(name)
    return found


def _bound_dates(params) -> list:
    values = params.values() if isinstance(params, dict) else (params or [])
    out = []
    for v in values:
        if isinstance(v, pd.Timestamp):
            out.append(v.date())
        elif hasattr(v, 'year') and hasattr(v, 'month') and hasattr(v, 'day'):
            out.append(v if isinstance(v, date) and not hasattr(v, 'hour') else v.date())
    return out


def test_replay_run_reads_and_writes_the_store_only(monkeypatch):
    pb, db, rows, handed = _install(monkeypatch)
    code = dry.run_main(pb, [])
    assert code == 0, code

    # (a) the premarket handed to the level builder is the run's refresh_0820 row
    from gcp.replay_store import read_premarket

    def query(sql, params):
        return _replay_premarket_route(rows)(sql, params)
    assert {t for t, _ in handed} == set(TICKERS)
    for ticker, premarket in handed:
        assert premarket == read_premarket(query, RUN, ticker, SESSION, 'refresh_0820')
        assert premarket['pre_high'] == {'SPY': 752.90, 'QQQ': 675.49, 'IWM': 276.97}[ticker]

    # (b) no read or write of the live premarket or bar tables
    for text in db.texts:
        assert not LIVE_TABLES.search(text), text

    # (c) every other relation read is a named reference read
    for channel, text, params in db.statements:
        if not text.strip().upper().startswith(('SELECT', 'WITH')):
            continue
        for relation in _relations(text):
            if relation.startswith('replay.'):
                continue
            assert relation in REFERENCE_READS, (relation, text[:200])
            if relation == 'market_data_daily' and not any(j in text for j in SESSION_DAY_JOINS):
                assert all(d < SESSION for d in _bound_dates(params)), (text[:200], params)

    # (d) every write names a replay table, the run id and the replay run kind
    tables = [t for t, _ in db.frames['upsert_dataframe']] + [
        t for t, _ in db.frames['bulk_insert_dataframe']]
    assert sorted(set(tables)) == ['replay.premarket_analysis', 'replay.premarket_analysis_history']
    for table, frame in db.frames['upsert_dataframe'] + db.frames['bulk_insert_dataframe']:
        assert set(frame['replay_run_id']) == {RUN}, table
        assert set(frame['triggered_by']) == {f'replay:{RUN}'} if 'triggered_by' in frame else True
    canonical = db.frames['upsert_dataframe'][0][1]
    assert set(canonical['run_kind']) == {'replay'}
    # The level map's rows go out on a raw cursor (lib.strat_levels.persist_level_map).
    level_writes = [(t, r) for t, r in db.matching('INSERT INTO ') if 'strat_levels' in t]
    assert level_writes and all(t.startswith('INSERT INTO replay.strat_levels') for t, _ in level_writes)
    assert all(rows_[0][0] == RUN for _, rows_ in level_writes)
    # Every write that reached the driver names schema replay alone.
    from gcp.replay_store import write_targets

    driver_writes = db.driver.writes()
    assert driver_writes
    for text in driver_writes:
        assert all(t.startswith('replay.') for t in write_targets(text)), text[:200]
    assert {next(iter(write_targets(t))) for t in driver_writes} == {
        'replay.premarket_analysis', 'replay.premarket_analysis_history', 'replay.strat_levels'}

    # (e) no null-close cleanup and no Discord post, whatever BRIEF_POST_TO_DISCORD says
    assert db.calls['_delete_null_close_rows'] == 0
    assert db.calls['send_to_discord'] == 0 and db.sent == []


def test_late_slot_reads_refresh_0920(monkeypatch):
    pb, db, rows, handed = _install(monkeypatch)
    monkeypatch.setenv('BRIEF_RUN_SLOT', 'late')
    called = []
    monkeypatch.setattr(pb, '_run_late_slot', lambda **k: called.append(k) or 0)
    monkeypatch.setattr(pb, '_late_slot_clock', lambda *a: called.append(a))
    assert dry.run_main(pb, []) == 0
    assert called == []
    kinds = {p['k'] for _, t, p in db.statements if 'FROM replay.premarket ' in t}
    assert kinds == {'refresh_0920'}
    for ticker, premarket in handed:
        assert premarket['pre_high'] == rows[(ticker, 'refresh_0920')]['pre_high']


def test_a_missing_row_exits_1(monkeypatch, capsys):
    pb, db, rows, handed = _install(monkeypatch, missing=('QQQ',))
    assert dry.run_main(pb, []) == 1
    assert 'ReplayRowMissing' in capsys.readouterr().err
    assert db.frames['upsert_dataframe'] == [] and db.frames['bulk_insert_dataframe'] == []


@pytest.mark.parametrize('setup', ['no_as_of', 'post_existing', 'premarket_from_bars'])
def test_replay_refusals(monkeypatch, setup):
    pb, db, rows, handed = _install(monkeypatch)
    argv = []
    if setup == 'no_as_of':
        monkeypatch.delenv('BRIEF_AS_OF')
    elif setup == 'post_existing':
        argv = ['--post-existing', 'SPY', '2026-11-16']
    elif setup == 'premarket_from_bars':
        monkeypatch.setenv('BRIEF_PREMARKET_FROM_BARS', 'true')
    assert dry.run_main(pb, argv) == 2
    assert db.statements == []


def test_a_refused_level_write_is_not_swallowed(monkeypatch, capsys):
    import lib.strat_levels as sl
    from gcp.replay_store import ReplayWriteRefused

    pb, db, rows, handed = _install(monkeypatch)

    def refuse(*a, **k):
        raise ReplayWriteRefused('INSERT INTO strat_levels', ('strat_levels',), 'driver')
    monkeypatch.setattr(sl, 'persist_level_map', refuse)
    assert dry.run_main(pb, []) == 1
    assert 'ReplayWriteRefused' in capsys.readouterr().err
    assert db.frames['bulk_insert_dataframe'] == []
    # The stub's own refusal is the one expected.
    assert {exc.targets for exc in db.driver.refused} == {('strat_levels',)}
    db.driver.refused.clear()


def test_a_level_write_the_fence_refuses_ends_the_run(monkeypatch, capsys):
    """The level map persisted without the run id is refused at the driver
    (INSERT INTO strat_levels on the brief's raw cursor): the brief exits 1
    and nothing reaches the driver for strat_levels."""
    import lib.strat_levels as sl
    from gcp.replay_store import write_targets

    pb, db, rows, handed = _install(monkeypatch)
    real = sl.persist_level_map.__wrapped__

    def live(level_map, conn, **kw):
        kw['replay_run_id'] = None
        return real(level_map, conn, **kw)
    monkeypatch.setattr(sl, 'persist_level_map', live)
    assert dry.run_main(pb, []) == 1
    assert 'ReplayWriteRefused' in capsys.readouterr().err
    refused, db.driver.refused[:] = list(db.driver.refused), []
    assert refused and {t for exc in refused for t in exc.targets} == {'strat_levels'}
    assert all(exc.where == 'driver' for exc in refused)
    assert not any('strat_levels' in t for s in db.driver.writes() for t in write_targets(s))


def test_the_brief_takes_its_tickers_from_the_run(monkeypatch):
    """#2266: a run pulled for SPY alone briefs SPY alone with BRIEF_TICKERS
    unset, and BRIEF_TICKERS naming a ticker outside the run exits 2 before
    any read but the run's own row."""
    pb, db, rows, handed = _install(monkeypatch, run_tickers=('SPY',))
    assert dry.run_main(pb, []) == 0
    assert {t for t, _ in handed} == {'SPY'}
    read_kinds = {p['t'] for _, t, p in db.statements if 'FROM replay.premarket ' in t}
    assert read_kinds == {'SPY'}
    for table, frame in db.frames['upsert_dataframe'] + db.frames['bulk_insert_dataframe']:
        assert set(frame['ticker']) == {'SPY'}, table

    pb, db, rows, handed = _install(monkeypatch, run_tickers=('SPY',), tickers_env='QQQ')
    assert dry.run_main(pb, []) == 2
    assert [t for _, t, _ in db.statements if 'FROM replay.runs' not in t] == []
    assert handed == []


def test_no_run_changes_nothing(monkeypatch):
    """Without REPLAY_RUN_ID the brief reads no replay table and writes the
    live tables as on main."""
    frames = brief_16.daily_frames(monkeypatch)
    db = brief_16._Db(frames, params_db=brief_16._LevelParams())
    pb = dry.install(monkeypatch, db, as_of=SESSION.isoformat())
    driver = _at_the_driver(monkeypatch, db)
    monkeypatch.delenv('REPLAY_RUN_ID', raising=False)
    assert dry.run_main(pb, []) == 0
    assert not any('replay.' in t for t in db.texts)
    tables = {t for t, _ in db.frames['upsert_dataframe'] + db.frames['bulk_insert_dataframe']}
    assert tables == {'premarket_analysis', 'premarket_analysis_history'}
    from gcp.replay_store import is_fenced, write_targets

    assert driver.connections and not any(is_fenced(c) for c in driver.connections)
    assert {t for s in driver.writes() for t in write_targets(s)} >= {
        'premarket_analysis', 'premarket_analysis_history', 'strat_levels'}
