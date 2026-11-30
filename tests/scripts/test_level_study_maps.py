"""The level study's maps command (FEAT-STRAT-001,
docs/superpowers/specs/2026-11-30-feat-strat-001-level-study-maps.md).

Hermetic: the bars are the committed IWM one-minute parquet months under
tests/fixtures/level_study/bars, the policy rows the committed copy of the
level_param_policy seed, the stored brief rows the committed copy of the
live premarket_analysis rows for 2026-10-01 to 2026-11-18. No database.

The stored-row reconciliation covers the three tickers from the committed
months; set LEVEL_STUDY_BARS_DIR to a directory holding every ticker's pinned
months (and LEVEL_STUDY_DAILY_DIR for the daily copies) to run it over the
pinned export instead.
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import shutil
from pathlib import Path

import pandas as pd
import pytest

from lib.strat_levels import LEVEL_RULE_VERSION
from scripts.analysis.level_study import maps

ROOT = Path(__file__).resolve().parents[2]
FIX = ROOT / 'tests' / 'fixtures' / 'level_study'
BARS = FIX / 'bars'
DAILY = FIX / 'daily'
POLICY = FIX / 'level_param_policy.json'
STORED = FIX / 'stored_rows_2026-10-01_2026-11-18.csv'
PACKAGE = ROOT / 'scripts' / 'analysis' / 'level_study'

TOL = 0.005


def _run(out: Path, *, tickers='IWM', start='2026-09-21', end='2026-11-18', cutoff='09:25',
         bars_dir=BARS, daily_dir=None, stored=None, extra=()):
    argv = ['--tickers', tickers, '--start', start, '--end', end, '--cutoff', cutoff,
            '--bars-dir', str(bars_dir), '--policy', str(POLICY), '--out', str(out), *extra]
    if daily_dir is not None:
        argv += ['--daily-dir', str(daily_dir)]
    if stored is not None:
        argv += ['--stored', str(stored)]
    rc = maps.main(argv)
    assert rc == 0, f"maps.main returned {rc}"
    return out


def _lines(out: Path, ticker: str) -> dict:
    path = out / f'maps-{ticker}.jsonl'
    assert path.exists(), f"no ledger at {path}"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    assert all(r['symbol'] == ticker for r in rows)
    return {r['day']: r for r in rows}


@pytest.fixture(scope='module')
def two_month_run(tmp_path_factory):
    """One run over IWM 2026-09-21 to 2026-11-18 at the 09:25 cutoff: the
    three verified days, the walk-forward check and the reproducibility
    check all read it."""
    out = tmp_path_factory.mktemp('maps-two-months')
    return _run(out)


# ── done_when[0]: the three verified days ────────────────────────────────

def _first_target(side: dict):
    return side['targets'][0]['price'] if side['targets'] else None


def _first_guide(ledger_row: dict, direction: str):
    rungs = ledger_row['guides'][direction]
    return rungs[0]['price'] if rungs else None


def test_verified_day_2026_11_17(two_month_run):
    row = _lines(two_month_run, 'IWM')['2026-11-17']
    put, call = row['sides']['PUT'], row['sides']['CALL']
    assert call['trigger'] == pytest.approx(272.94, abs=TOL)
    assert call['stop'] == pytest.approx(270.74, abs=TOL)
    assert _first_target(call) == pytest.approx(274.665, abs=TOL)
    assert put['trigger'] == pytest.approx(270.74, abs=TOL)
    assert put['stop'] == pytest.approx(271.97, abs=TOL)
    assert _first_target(put) is None, "the record's PUT side has no spaced T1 on this day"
    assert _first_guide(row, 'down') == pytest.approx(268.28, abs=TOL)
    assert row['cutoff']['mode'] == '09:25'


def test_verified_day_2026_11_04(two_month_run):
    row = _lines(two_month_run, 'IWM')['2026-11-04']
    put, call = row['sides']['PUT'], row['sides']['CALL']
    assert call['trigger'] == pytest.approx(285.05, abs=TOL)
    assert call['stop'] == pytest.approx(283.19, abs=TOL)
    assert _first_target(call) is None, "the record's CALL side has no spaced T1 on this day"
    assert put['trigger'] == pytest.approx(278.46, abs=TOL)
    assert put['stop'] == pytest.approx(285.05, abs=TOL)
    assert _first_target(put) == pytest.approx(277.41, abs=TOL)


def test_verified_day_2026_10_28(two_month_run):
    row = _lines(two_month_run, 'IWM')['2026-10-28']
    put, call = row['sides']['PUT'], row['sides']['CALL']
    assert call['trigger'] == pytest.approx(280.57, abs=TOL)
    assert call['stop'] == pytest.approx(279.38, abs=TOL)
    assert _first_target(call) is None, "the record's CALL side has no spaced T1 on this day"
    assert put['trigger'] == pytest.approx(279.38, abs=TOL)
    assert put['stop'] == pytest.approx(280.17, abs=TOL)
    assert _first_target(put) == pytest.approx(277.95, abs=TOL)


# ── the sessions the record's census lacks ───────────────────────────────

def _session_bars(ticker: str, month: str, day: str) -> pd.DataFrame:
    """The fixture's bars of one session, with their Eastern minute of day."""
    bars = pd.read_parquet(BARS / f'{ticker}-{month}.parquet')
    et = bars['ts'].dt.tz_convert('America/New_York')
    bars = bars.assign(day=et.dt.strftime('%Y-%m-%d'), minute=et.dt.hour * 60 + et.dt.minute)
    return bars[bars['day'] == day]


def test_unmeasured_session_and_the_session_after(tmp_path):
    """The two kinds of session the ledger holds and the record's census
    lacks, on SPY. The export lists 2017-01-20 as not measured (odd: its
    regular-session one-minute low 226.05 is 1.00035 of the daily row's
    225.97 while the highs agree), although its bars are whole. The record's
    composition, which this command keeps, drops a session the export does
    not vouch for: no premarket bars and no daily bar from it. So on
    2017-01-20 no map is built: the line's status is session_bars_unavailable
    with the export's reason in bars.status and no side a consumer could
    trade. On 2017-01-23 the daily history's last bar is 2017-01-19, two
    sessions back: lib.strat_levels.build_session_levels marks the day
    stale_daily by daily_data_freshness and publishes no level. The census
    wrote neither day; the ledger writes both with the reason on the line
    (CLAUDE.md 3.7)."""
    manifest = json.loads((BARS / 'SPY-manifest.json').read_text())
    assert manifest['months']['2017-01']['basis']['not_measured'] == {'2017-01-20': 'odd'}
    for day in ('2017-01-19', '2017-01-20', '2017-01-23'):
        bars = _session_bars('SPY', '2017-01', day)
        assert ((bars['minute'] >= 570) & (bars['minute'] < 960)).sum() == 390, day
    assert ((_session_bars('SPY', '2017-01', '2017-01-20')['minute'] >= 240)
            & (_session_bars('SPY', '2017-01', '2017-01-20')['minute'] < 565)).sum() == 177

    out = _run(tmp_path / 'spy', tickers='SPY', start='2017-01-19', end='2017-01-23')
    rows = _lines(out, 'SPY')
    assert sorted(rows) == ['2017-01-19', '2017-01-20', '2017-01-23']

    before = rows['2017-01-19']
    assert before['status'] == 'ok'
    assert before['bars']['status'] == 'ok' and before['bars']['premarket'] == 'ok'
    assert before['bars']['premarket_bars'] == 136

    unmeasured = rows['2017-01-20']
    assert unmeasured['status'] == 'session_bars_unavailable'
    assert unmeasured['bars']['status'] == 'not_measured:odd'
    assert unmeasured['bars']['premarket'] is None, "the premarket of bars the run drops is not read"
    assert unmeasured['bars']['premarket_bars'] is None and unmeasured['bars']['premarket_last'] is None
    assert unmeasured['prior_session'] == {'day': '2017-01-19', 'bars_status': 'ok', 'in_daily': True}
    assert unmeasured['sides'] is None and unmeasured['levels'] == [] and unmeasured['guides'] is None
    for key in ('premarket_status', 'pre_high', 'pre_low', 'pre_filter', 'reference', 'prior_close', 'atr'):
        assert unmeasured[key] is None, key

    after = rows['2017-01-23']
    assert after['status'] == 'stale_daily'
    assert after['last_bar_date'] == '2017-01-19'
    assert after['prior_session'] == {'day': '2017-01-20', 'bars_status': 'not_measured:odd',
                                      'in_daily': False}
    assert after['bars']['status'] == 'ok' and after['bars']['premarket'] == 'ok'
    assert after['bars']['premarket_bars'] == 152
    assert after['premarket_status'] == 'premarket_unavailable'
    assert after['reference'] is None and after['prior_close'] is None
    assert after['levels'] == [] and after['atr_rungs'] == [] and after['guides'] is None
    for side in ('CALL', 'PUT'):
        s = after['sides'][side]
        assert s['trigger'] is None and s['stop'] is None and s['targets'] == [], side
        assert s['reason'] == 'stale_daily', side

    run = json.loads((out / 'manifest.json').read_text())['results']['SPY']
    assert run['excluded_sessions'] == {'2017-01-20': 'not_measured:odd'}
    assert run['bars_status'] == {'not_measured:odd': 1, 'ok': 2}
    assert run['status'] == {'ok': 1, 'session_bars_unavailable': 1, 'stale_daily': 1}


def test_verified_days_equal_the_census(tmp_path, two_month_run):
    """done_when[0]: the one-day command for IWM 2026-11-17 writes one line,
    the same as the two-month run's, and on each of the three verified days
    every side's trigger, stop and spaced targets and the ATR guides equal
    the record's census line for that day (census_IWM_verified_days.jsonl,
    copied verbatim, source sha256 in provenance.json)."""
    one = _lines(_run(tmp_path / 'one', start='2026-11-17', end='2026-11-17'), 'IWM')
    assert list(one) == ['2026-11-17']
    two = _lines(two_month_run, 'IWM')
    assert one['2026-11-17']['sides'] == two['2026-11-17']['sides']
    assert one['2026-11-17']['guides'] == two['2026-11-17']['guides']
    census = {json.loads(line)['day']: json.loads(line)
              for line in (FIX / 'census_IWM_verified_days.jsonl').read_text().splitlines()}
    assert sorted(census) == ['2026-10-28', '2026-11-04', '2026-11-17']
    for day, theirs in census.items():
        mine = two[day]
        for side in ('CALL', 'PUT'):
            m, c = mine['sides'][side], theirs['sides'][side]
            assert m['trigger'] == pytest.approx(c['trigger'], abs=TOL) if c['trigger'] is not None \
                else m['trigger'] is None, (day, side)
            assert m['stop'] == pytest.approx(c['stop'], abs=TOL) if c['stop'] is not None \
                else m['stop'] is None, (day, side)
            assert [t['price'] for t in m['targets']] == pytest.approx([t['price'] for t in c['targets']],
                                                                       abs=TOL), (day, side)
        for direction in ('up', 'down'):
            assert [g['price'] for g in mine['guides'][direction]] == pytest.approx(
                theirs['guides'][direction], abs=TOL), (day, direction)


# ── done_when[1]: production functions only, by AST ──────────────────────

# Words that name a price-like quantity. Arithmetic whose operand text holds
# one of them is a computation this package must not make; the production
# functions it imports make them.
_PRICE_WORDS = {
    'price', 'high', 'low', 'close', 'open', 'vwap', 'atr', 'trigger', 'stop', 'target',
    'targets', 'rung', 'rungs', 'guide', 'guides', 'level', 'levels', 'spike', 'stale',
    'cluster', 'window', 'quantile', 'excursion', 'spread', 'wick', 'reference', 'extreme',
    'gap', 'cleared',
}
_STAT_CALLS = {
    'quantile', 'percentile', 'nanquantile', 'nanpercentile', 'median', 'nanmedian', 'mean',
    'nanmean', 'std', 'nanstd', 'var', 'ewm', 'rolling', 'cummax', 'cummin', 'idxmax', 'idxmin',
    'argmax', 'argmin', 'wilder_moving_average', 'calculate_true_range', 'resample', 'agg',
    'max', 'min', 'nanmax', 'nanmin', 'amax', 'amin', 'clip', 'round', 'floor', 'ceil',
}
_PRODUCTION_CALLS = {
    'build_session_levels', 'premarket_snapshot', 'trigger_window', 'policy_seeds',
    'policy_wide_param', 'calculate_atr', 'session_schedule', 'place_stored_rows',
    'HistoryCalibrator', 'aggregate_to_timeframe',
}


def _words(text: str) -> set:
    return set(re.split(r'[^a-z0-9]+', text.lower())) - {''}


def _call_name(node: ast.Call) -> str:
    f = node.func
    if isinstance(f, ast.Name):
        return f.id
    if isinstance(f, ast.Attribute):
        return f.attr
    return ''


def test_production_functions_only():
    # The maps command and its census reconciliation; the sibling rules
    # command's modules in this package answer to their own spec.
    modules = [PACKAGE / 'maps.py', PACKAGE / 'reconcile_census.py']
    assert all(m.exists() for m in modules), modules
    offences, calls_seen = [], set()
    for path in modules:
        tree = ast.parse(path.read_text(), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.BinOp) and not isinstance(node.op, (ast.BitOr, ast.BitAnd,
                                                                         ast.BitXor)):
                text = ast.unparse(node)
                if _words(text) & _PRICE_WORDS:
                    offences.append(f"{path.name}:{node.lineno} arithmetic on a price-like value: {text}")
            elif isinstance(node, ast.AugAssign):
                text = ast.unparse(node)
                if _words(text) & _PRICE_WORDS:
                    offences.append(f"{path.name}:{node.lineno} arithmetic on a price-like value: {text}")
            elif isinstance(node, ast.Call):
                name = _call_name(node)
                calls_seen.add(name)
                if name in _STAT_CALLS:
                    text = ast.unparse(node)
                    if name in {'max', 'min', 'round', 'clip', 'floor', 'ceil', 'agg', 'resample'} \
                            and not (_words(text) & _PRICE_WORDS):
                        continue
                    offences.append(f"{path.name}:{node.lineno} statistic or extreme computed here: {text}")
    assert not offences, "\n".join(offences)
    missing = _PRODUCTION_CALLS - calls_seen
    assert not missing, f"the package never calls {sorted(missing)}"


# ── done_when[2]: weekly walk-forward calibration ────────────────────────

def _schedule():
    return maps.schedule_for('2026-09-01', '2026-11-30')


def test_walk_forward_calibration(two_month_run):
    rows = _lines(two_month_run, 'IWM')
    assert len(rows) >= 40
    sched = _schedule()
    policy_rows = maps.load_policy_file(POLICY)
    by_key = {(r['param_key'], r['effective_from']): r for r in policy_rows}
    for day, row in rows.items():
        cal = row['calibration']
        week = maps.week_effective(sched, pd.Timestamp(day))
        assert cal['effective_date'] == week.date().isoformat(), day
        assert cal['effective_date'] <= day
        for key, p in cal['params'].items():
            if p['input_to'] is not None:
                assert p['input_to'] < cal['effective_date'], (day, key, p)
            if key in maps.POLICY_WIDE_KEYS:
                # A policy-wide row is the same for every ticker and week: its
                # effective_from is the policy row's (lib.strat_levels.policy_wide_param).
                assert p['effective_from'] == p['policy_effective_from'], (day, key)
            else:
                assert p['effective_from'] == cal['effective_date'], (day, key)
        named = {(r['param_key'], r['effective_from']) for r in cal['policy_rows']}
        assert named, day
        assert named <= set(by_key), named - set(by_key)
        for r in cal['policy_rows']:
            assert r['method_id'] == by_key[(r['param_key'], r['effective_from'])]['method_id']
    _assert_fit_ignores_sentinel()


def test_fit_excludes_the_effective_date(tmp_path):
    _assert_fit_ignores_sentinel()


def _assert_fit_ignores_sentinel():
    """A sentinel bar dated the effective date (and after) changes no fitted
    value: the fit reads observations strictly before it."""
    inputs = maps.load_parquet_inputs(BARS, 'IWM', end='2026-11-18', schedule=_schedule_wide())
    daily = inputs.daily
    sched = _schedule_wide()
    policy = maps.policy_for(maps.load_policy_file(POLICY), pd.Timestamp('2026-11-16'))
    effective = pd.Timestamp('2026-11-16')
    clean = maps.HistoryCalibrator('IWM', daily, inputs.minutes, before='2026-11-19')
    poisoned_daily = daily.copy()
    poisoned_daily.loc[poisoned_daily.index >= effective, ['High', 'Low', 'Close']] = 10_000.0
    poisoned_minutes = inputs.minutes.copy()
    late = poisoned_minutes['timestamp'] >= effective
    poisoned_minutes.loc[late, ['open', 'high', 'low', 'close']] = 10_000.0
    poisoned = maps.HistoryCalibrator('IWM', poisoned_daily, poisoned_minutes, before='2026-11-19')
    a, rec_a = maps.fit_week(clean, sched, effective, policy, 'IWM')
    b, rec_b = maps.fit_week(poisoned, sched, effective, policy, 'IWM')
    assert rec_a['params'] == rec_b['params']
    for key, p in rec_a['params'].items():
        if p['input_to'] is not None:
            assert p['input_to'] < '2026-11-16', key
    assert a.value('trigger_window_long_atr') == b.value('trigger_window_long_atr')


def _schedule_wide():
    return maps.schedule_for('2023-01-01', '2026-11-30')


# ── done_when[3]: the cutoff is declared ─────────────────────────────────

def _copy_bars_with_bar(dst: Path, day: str, hhmm: str, price: float) -> None:
    """Copy the IWM bars fixture with one flat bar (open = high = low =
    close, a body the spike rule cannot drop) at `hhmm` Eastern on `day`,
    replacing the bar stored at that minute if there is one, and re-sign
    the manifest."""
    dst.mkdir()
    manifest = json.loads((BARS / 'IWM-manifest.json').read_text())
    month = day[:7]
    for name in os.listdir(BARS):
        shutil.copy(BARS / name, dst / name)
    path = dst / f'IWM-{month}.parquet'
    df = pd.read_parquet(path)
    ts = pd.Timestamp(f'{day} {hhmm}', tz='America/New_York').tz_convert('UTC').as_unit(df['ts'].dt.unit)
    df = df[df['ts'] != ts]
    extra = pd.DataFrame({'ts': [ts], 'open': [price], 'high': [price], 'low': [price],
                          'close': [price], 'volume': [1000]})
    df = pd.concat([df, extra], ignore_index=True).sort_values('ts')
    df.to_parquet(path, index=False)
    manifest['months'][month]['sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
    manifest['months'][month]['rows'] = int(len(df))
    (dst / 'IWM-manifest.json').write_text(json.dumps(manifest, indent=1))


def test_cutoff_is_declared(two_month_run, tmp_path):
    base = _lines(two_month_run, 'IWM')['2026-11-17']
    assert base['cutoff'] == {
        'mode': '09:25', 'instant_et': '2026-11-17T09:25:00-05:00',
        'instant_utc': '2026-11-17T14:25:00+00:00', 'source': 'declared 09:25 ET',
    }
    assert base['bars']['premarket_last'] < '2026-11-17T09:25:00'
    for day, row in _lines(two_month_run, 'IWM').items():
        assert row['cutoff']['source'] == 'declared 09:25 ET', day
        assert row['bars']['premarket_bars'] > 0, day
        assert row['bars']['premarket_last'] < f'{day}T09:25:00', (day, row['bars']['premarket_last'])
    higher = round(base['pre_high'] + 0.5, 2)

    at_cutoff = tmp_path / 'at'
    _copy_bars_with_bar(at_cutoff, '2026-11-17', '09:25', higher)
    row = _lines(_run(tmp_path / 'out-at', start='2026-11-17', end='2026-11-17',
                      bars_dir=at_cutoff), 'IWM')['2026-11-17']
    assert row['pre_high'] == base['pre_high'], "a bar at the cutoff moved pre_high"
    assert row['sides']['CALL']['trigger'] == base['sides']['CALL']['trigger']

    before_cutoff = tmp_path / 'before'
    _copy_bars_with_bar(before_cutoff, '2026-11-17', '09:24', higher)
    row = _lines(_run(tmp_path / 'out-before', start='2026-11-17', end='2026-11-17',
                      bars_dir=before_cutoff), 'IWM')['2026-11-17']
    assert row['pre_high'] == pytest.approx(higher), "the control bar before the cutoff must count"


def test_recorded_cutoff_names_the_stored_row(tmp_path):
    out = _run(tmp_path / 'rec', start='2026-11-17', end='2026-11-17', cutoff='recorded',
               stored=STORED, daily_dir=DAILY)
    row = _lines(out, 'IWM')['2026-11-17']
    assert row['cutoff']['mode'] == 'recorded'
    assert row['cutoff']['instant_utc'] == '2026-11-17T14:20:43.495874+00:00'
    assert row['cutoff']['source'] == (
        'premarket_analysis.level_basis.premarket.fetched_at (run_kind=live, 2026-11-17)')
    assert row['bars']['premarket_last'] < '2026-11-17T09:20:43.495874'
    assert row['pre_filter']['source'] == 'recorded'
    assert row['stored']['rule_version'] == 'feat-strat-001.v5'
    assert row['stored']['fetched_at'] == '2026-11-17T14:20:43.495874+00:00'


def test_recorded_cutoff_absent_is_named(tmp_path):
    """A stored row without a level_basis (every row before 2026-11-11) has
    no recorded cutoff: the day is written with that reason, not a default."""
    out = _run(tmp_path / 'rec', start='2026-10-28', end='2026-10-28', cutoff='recorded',
               stored=STORED, daily_dir=DAILY)
    row = _lines(out, 'IWM')['2026-10-28']
    assert row['status'] == 'recorded_cutoff_unavailable'
    assert row['sides'] is None
    assert row['cutoff']['instant_utc'] is None


# ── done_when[4]: stored rows reconcile ──────────────────────────────────

_STORED_COLUMNS = {
    ('CALL', 'trigger'): 'calls_trigger_price', ('CALL', 'stop'): 'calls_stop_price',
    ('CALL', 'first_target'): 'calls_plan_t1_price',
    ('PUT', 'trigger'): 'puts_trigger_price', ('PUT', 'stop'): 'puts_stop_price',
    ('PUT', 'first_target'): 'puts_plan_t1_price',
}


def _side_value(side: dict, what: str):
    if what == 'first_target':
        return _first_target(side)
    return side[what]


def _close(a, b) -> bool:
    return (a is None and b is None) or (a is not None and b is not None and abs(a - b) <= TOL)


def _stored_premarket(basis: dict) -> dict:
    """The premarket inputs a stored level_basis records: its print
    filter's counts (thin bars excluded, prior-close print bars, stale
    prints and spikes excluded) and the filtered high, low and VWAP."""
    pm = basis.get('premarket') or {}
    params = pm.get('pre_filter_params') or {}
    prints = (params.get('confirmed') or {}).get('prior_close_prints') or {}
    return {'bars_before_cutoff': None, 'thin_excluded': (params.get('thin') or {}).get('bars_excluded'),
            'prior_close_print_bars': prints.get('bars'), 'stale_excluded': pm.get('excluded_stale_prints'),
            'spikes_excluded': pm.get('excluded_spikes'), 'high': pm.get('pre_high'),
            'low': pm.get('pre_low'), 'vwap': pm.get('pre_vwap')}


def _rebuilt_premarket(line: dict) -> dict:
    """The same inputs on the rebuilt side: the export's bars before the
    same cutoff, the production snapshot's own filter record, and the
    filtered high, low and VWAP the builder read."""
    pf = line['pre_filter'] or {}
    params = pf.get('pre_filter_params') or {}
    prints = (params.get('confirmed') or {}).get('prior_close_prints') or {}
    return {'bars_before_cutoff': line['bars']['premarket_bars'],
            'thin_excluded': (params.get('thin') or {}).get('bars_excluded'),
            'prior_close_print_bars': prints.get('bars'), 'stale_excluded': pf.get('excluded_stale_prints'),
            'spikes_excluded': pf.get('excluded_spikes'), 'high': line['pre_high'], 'low': line['pre_low'],
            'vwap': line['pre_vwap']}


def test_stored_rows_reconcile(tmp_path, capsys):
    """done_when[4]: every stored live row of 2026-10-01 to 2026-11-18 with
    a readable level_basis (2026-11-11 onward, 21 rows over the three
    tickers) goes through --cutoff recorded. A row recorded under another
    rule_version than the one the command builds is listed as not
    comparable with both versions. A comparable row's triggers, stops and
    first spaced targets equal the stored ones within 0.005, or the
    difference is listed with both values and both sides' premarket inputs;
    a difference whose premarket inputs agree (the filtered high, low and
    VWAP the builder reads, within 0.005) is unexplained and fails the test.
    Rows with no level_basis must be written recorded_cutoff_unavailable.

    Hermetic over the committed fixtures (IWM's months, QQQ's and SPY's
    2026-11, the market_data_daily copies); LEVEL_STUDY_BARS_DIR and
    LEVEL_STUDY_DAILY_DIR point it at the pinned export instead."""
    bars_dir = Path(os.environ.get('LEVEL_STUDY_BARS_DIR') or BARS)
    daily_dir = Path(os.environ.get('LEVEL_STUDY_DAILY_DIR') or DAILY)
    tickers = ('IWM', 'QQQ', 'SPY')
    out = _run(tmp_path / 'rec', tickers=','.join(tickers), start='2026-10-01', end='2026-11-18',
               cutoff='recorded', stored=STORED, daily_dir=daily_dir, bars_dir=bars_dir)
    ledgers = {t: _lines(out, t) for t in tickers}
    stored = pd.read_csv(STORED, dtype={'level_basis': str})
    bases = {i: maps.parse_level_basis(r['level_basis']) if isinstance(r['level_basis'], str) else None
             for i, r in stored.iterrows()}
    readable = [(r, bases[i]) for i, r in stored.iterrows() if bases[i]]
    assert len(readable) == 21, len(readable)
    assert min(r['analysis_date'] for r, _ in readable) == '2026-11-11'
    builds = LEVEL_RULE_VERSION
    report, compared, differing = [], [], []
    for r, basis in readable:
        key = f"{r['ticker']} {r['analysis_date']}"
        line = ledgers[r['ticker']].get(r['analysis_date'])
        if basis.get('rule_version') != builds:
            where = 'no ledger line, not an NYSE session' if line is None else f"ledger status {line['status']}"
            report.append(f"{key}: not comparable: stored rule_version {basis.get('rule_version')}, "
                          f"the command builds {builds} ({where})")
            continue
        assert line is not None, f"{key}: a comparable stored row has no ledger line"
        assert line['status'] == 'ok' and line['sides'] is not None, (key, line['status'])
        assert line['rule_version'] == builds, key
        assert line['cutoff']['source'].startswith('premarket_analysis.level_basis.premarket.fetched_at'), key
        assert line['pre_filter']['source'] == 'recorded', key
        # The production snapshot's own filter record, so both sides'
        # premarket inputs can be listed beside each other.
        assert {'thin', 'confirmed'} <= set(line['pre_filter'].get('pre_filter_params') or {}), key
        compared.append(key)
        fields = []
        for (side, what), col in _STORED_COLUMNS.items():
            mine = _side_value(line['sides'][side], what)
            theirs = None if pd.isna(r[col]) else float(r[col])
            if not _close(mine, theirs):
                fields.append(f"{side} {what} rebuilt {mine} stored {theirs}")
        if not fields:
            report.append(f"{key}: both sides' trigger, stop and first spaced target equal within {TOL}")
            continue
        ours, theirs = _rebuilt_premarket(line), _stored_premarket(basis)
        agree = all(_close(ours[k], theirs[k]) for k in ('high', 'low', 'vwap'))
        differing.append((key, agree))
        report.append(f"{key}: {'; '.join(fields)}\n    stored basis premarket: {theirs}\n"
                      f"    export before {line['cutoff']['instant_utc']}: {ours}\n    "
                      + ('premarket inputs agree: UNEXPLAINED' if agree else 'premarket inputs differ'))
    no_basis = [r for i, r in stored.iterrows() if bases[i] is None]
    for r in no_basis:
        line = ledgers[r['ticker']].get(r['analysis_date'])
        assert line is not None, f"{r['ticker']} {r['analysis_date']}: no ledger line"
        assert line['status'] == 'recorded_cutoff_unavailable' and line['sides'] is None, (
            r['ticker'], r['analysis_date'], line['status'])
    print(f"stored live rows {len(stored)}: {len(readable)} with a readable level_basis, "
          f"{len(compared)} comparable under {builds}, {len(differing)} of them differing; "
          f"{len(no_basis)} with no level_basis, each written recorded_cutoff_unavailable")
    for entry in report:
        print(entry)
    assert compared, "no stored row is comparable"
    unexplained = [key for key, agree in differing if agree]
    assert not unexplained, f"differences whose premarket inputs agree: {unexplained}\n" + "\n".join(report)


# ── done_when[5]: the ledger, the manifest, byte-identical reruns ────────

def test_ledger_shape(two_month_run):
    rows = _lines(two_month_run, 'IWM')
    row = rows['2026-11-17']
    for key in ('symbol', 'day', 'cutoff', 'calibration', 'atr', 'atr_basis', 'reference',
                'prior_close', 'pre_high', 'pre_low', 'pre_filter', 'sides', 'guides', 'levels',
                'atr_rungs', 'status', 'rule_version', 'bars'):
        assert key in row, key
    assert row['pre_filter']['status'] == 'ok'
    assert set(row['pre_filter']) >= {'status', 'excluded_stale_prints', 'excluded_spikes',
                                       'spike_atr', 'stale_print_atr', 'source'}
    for side in ('CALL', 'PUT'):
        s = row['sides'][side]
        for key in ('trigger', 'stop', 'targets', 'targets_unspaced', 'gate_targets',
                    'candidates', 'window', 'reason'):
            assert key in s, (side, key)
        for c in s['candidates']:
            assert set(c) >= {'name', 'price', 'broken', 'in_window'}
    families = {lv['family'] for lv in row['levels']}
    assert 'prior_struct' in families and 'premarket' in families
    assert {lv['name'] for lv in row['levels']} >= {'PDH', 'PDL', 'PDC', 'PWH', 'PWL', 'PMH', 'PML',
                                                    'PQH', 'PQL', 'PYH', 'PYL', 'PMK_H', 'PMK_L'}
    manifest = json.loads((two_month_run / 'manifest.json').read_text())
    for key in ('git_commit', 'command', 'cutoff', 'start', 'end', 'tickers', 'policy', 'inputs',
                'outputs'):
        assert key in manifest, key
    files = manifest['inputs']['files']
    assert files and all(len(f['sha256']) == 64 for f in files)
    assert any(f['path'].endswith('IWM-2026-11.parquet') for f in files)
    assert manifest['policy']['rows']


def test_reproducible(two_month_run, tmp_path):
    again = _run(tmp_path / 'again')
    for name in ('maps-IWM.jsonl', 'manifest.json'):
        assert (again / name).read_bytes() == (two_month_run / name).read_bytes(), name


def test_manifest_names_the_commit_the_run_started_on(tmp_path, monkeypatch):
    """The manifest's commit is read once, before any ticker is built, with
    whether tracked files differed from it: a commit made while a run is
    going is not the code that ran, and the manifest must not name it."""
    states = iter([{'commit': 'a' * 40, 'tracked_changes': True},
                   {'commit': 'b' * 40, 'tracked_changes': False}])
    calls = []

    def git_state():
        calls.append(1)
        return next(states)

    monkeypatch.setattr(maps, 'git_state', git_state)
    out = _run(tmp_path / 'g', start='2026-11-17', end='2026-11-17')
    manifest = json.loads((out / 'manifest.json').read_text())
    assert len(calls) == 1
    assert manifest['git_commit'] == 'a' * 40
    assert manifest['git_tracked_changes'] is True


# ── done_when[6]: reads are batched ──────────────────────────────────────

def _synthetic_minutes(month: str) -> pd.DataFrame:
    sched = maps.schedule_for(f'{month}-01', (pd.Timestamp(f'{month}-01') + pd.offsets.MonthEnd()).date())
    rows = []
    for day in sched.index[:3]:
        for hh, mm in ((4, 0), (7, 30), (9, 0), (9, 24), (10, 0), (12, 0), (15, 59)):
            ts = pd.Timestamp(day).replace(hour=hh, minute=mm).tz_localize('America/New_York').tz_convert('UTC')
            rows.append({'ts': ts, 'open': 100.0, 'high': 100.5, 'low': 99.5, 'close': 100.2, 'volume': 1000,
                         'inserted_at': ts})
    return pd.DataFrame(rows)


def _synthetic_daily(start: str, end: str) -> pd.DataFrame:
    sched = maps.schedule_for(start, end)
    return pd.DataFrame({'date': [d.date() for d in sched.index], 'open': 100.0, 'high': 101.0,
                         'low': 99.0, 'close': 100.5, 'volume': 1_000_000, 'atr_14': 2.0, 'atr_5': 2.1})


def test_read_shape(tmp_path):
    calls = {'intraday': [], 'daily': [], 'policy': [], 'other': []}

    def query_fn(sql, params=None):
        if 'market_data_intraday' in sql:
            calls['intraday'].append(params)
            return _synthetic_minutes(params['start'].strftime('%Y-%m'))
        if 'market_data_daily' in sql:
            calls['daily'].append(params)
            return _synthetic_daily('2026-09-01', '2026-11-18')
        if 'level_param_policy' in sql:
            calls['policy'].append(params)
            return pd.DataFrame(maps.load_policy_file(POLICY))
        calls['other'].append(sql)
        raise AssertionError(sql)

    argv = ['--tickers', 'SPY,QQQ,IWM', '--start', '2026-10-01', '--end', '2026-11-18',
            '--history-start', '2026-10-01', '--cutoff', '09:25', '--out', str(tmp_path / 'db')]
    assert maps.main(argv, query_fn=query_fn) == 0
    assert len(calls['intraday']) == 6, calls['intraday']
    assert len(calls['daily']) == 3
    assert not calls['other']
    months = sorted({(p['ticker'], p['start'].strftime('%Y-%m')) for p in calls['intraday']})
    assert months == [(t, m) for t in ('IWM', 'QQQ', 'SPY') for m in ('2026-10', '2026-11')]
    manifest = json.loads((tmp_path / 'db' / 'manifest.json').read_text())
    assert len(manifest['inputs']['queries']) == 6 + 3 + len(calls['policy'])
    assert all('sql' in q and 'rows' in q for q in manifest['inputs']['queries'])
    for t in ('SPY', 'QQQ', 'IWM'):
        rows = _lines(tmp_path / 'db', t)
        assert len(rows) == len(maps.schedule_for('2026-10-01', '2026-11-18'))


def _close_values(a, b, path=''):
    """Every number equal within 1e-9, everything else equal, as a list of
    the paths that differ."""
    if isinstance(a, dict) and isinstance(b, dict):
        out = [] if a.keys() == b.keys() else [f"{path}: keys {sorted(a)} != {sorted(b)}"]
        for k in a.keys() & b.keys():
            out += _close_values(a[k], b[k], f"{path}.{k}")
        return out
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [f"{path}: {len(a)} items != {len(b)}"]
        return [d for i, (x, y) in enumerate(zip(a, b)) for d in _close_values(x, y, f"{path}[{i}]")]
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return [] if abs(a - b) <= 1e-9 else [f"{path}: {a!r} != {b!r}"]
    return [] if a == b else [f"{path}: {a!r} != {b!r}"]


def test_subrange_equals_longer_run(two_month_run, tmp_path):
    """done_when[6]: a run from a later --start gives, for every session
    both runs cover, the same triggers, stops, targets, ATR and calibrated
    parameters as the longer run within 1e-9, each with its own default
    --history-start (1,150 days before --start). Over the IWM fixture the
    longer run (2026-09-21) keeps minute bars from 2023-07 and this one
    (2026-11-02) from 2023-09, so the windows differ by two months the
    fixture holds; neither is cut short by the fixture's first month. Both
    derive their daily bars from every fixture month through --end, so the
    Wilder ATR, and the trigger windows fit on it, do not depend on --start
    (bounded by --history-start, the 2026-11-02 run's long window was
    2.21089 against 2.20447)."""
    longer = _lines(two_month_run, 'IWM')
    out = _run(tmp_path / 'later', start='2026-11-02')
    later = _lines(out, 'IWM')
    windows, months = {}, {}
    for run in (two_month_run, out):
        manifest = json.loads((run / 'manifest.json').read_text())
        windows[run] = manifest['arguments']['history_start']
        months[run] = sorted(Path(f['path']).name for f in manifest['inputs']['files'] if f['path'].endswith('.parquet'))
    assert (windows[two_month_run], windows[out]) == ('2023-07-29', '2023-09-09')
    assert months[out] == months[two_month_run] == sorted(p.name for p in BARS.glob('IWM-*.parquet'))
    kept = maps.load_parquet_inputs(BARS, 'IWM', end='2026-11-18', schedule=_schedule_wide(), history_start='2023-09-09')
    assert kept.minutes['timestamp'].min() >= pd.Timestamp('2023-09-01')
    assert kept.daily.index.min() < pd.Timestamp('2023-08-01')
    both = sorted(set(later) & set(longer))
    assert both == sorted(later) and len(both) == 13, both
    diffs = []
    for day in both:
        a, b = later[day], longer[day]
        for key in ('status', 'atr', 'atr_14', 'atr_5', 'atr_basis', 'reference', 'prior_close', 'pre_high', 'pre_low',
                    'guides', 'sides', 'levels'):
            diffs += _close_values(a[key], b[key], f"{day} {key}")
        diffs += _close_values(a['calibration'], b['calibration'], f"{day} calibration")
    assert not diffs, "\n".join(diffs[:40])


def _table_reader(rows: pd.DataFrame):
    """A fake strict reader: the stored intraday rows for any month query
    (checking it selects inserted_at), daily rows for the daily query."""
    seen = []

    def query_fn(sql, params=None):
        seen.append(sql)
        if 'market_data_intraday' in sql:
            assert 'inserted_at' in sql, sql
            lo, hi = pd.Timestamp(params['start']), pd.Timestamp(params['end'])
            return rows[(rows['ts'] >= lo) & (rows['ts'] < hi)].reset_index(drop=True).copy()
        if 'market_data_daily' in sql:
            return _synthetic_daily('2025-04-01', '2025-05-05')
        raise AssertionError(sql)

    return query_fn, seen


def test_database_reader_places_proven_rows():
    """Issue #2173: the database path places each stored row as the
    production calibrator does (gcp.calibrate_level_params.read_minutes,
    lib.eastern_time.place_stored_rows with inserted_at): a row proven a
    true UTC instant is read where it is stored, any other by the resolver.
    The fixture is tests/gcp/test_recompute_readers_by_proof.py's SPY
    2025-05-05, a thin Monday stored as true UTC from 04:00 to 13:29 ET that
    the resolver alone reads as a whole regular session four hours late."""
    from datetime import date

    from gcp import calibrate_level_params as calibrator
    from tests.gcp.test_recompute_readers_by_proof import PROVEN, UNPROVEN, thin_monday

    sched = maps.schedule_for('2025-04-01', '2025-05-30')
    for inserted in (PROVEN, UNPROVEN):
        rows = thin_monday(inserted)
        query_fn, seen = _table_reader(rows)
        inputs = maps.load_table_inputs(query_fn, 'SPY', '2025-05-01', '2025-05-05', sched, maps.RunLog())
        ours = inputs.minutes[inputs.minutes['timestamp'].dt.normalize() == pd.Timestamp('2025-05-05')]
        theirs = calibrator.read_minutes(lambda sql, params=None: rows.copy(), 'SPY',
                                         date(2025, 5, 5), date(2025, 5, 6))
        assert list(ours['timestamp']) == list(theirs['timestamp']), inserted
        for col in ('open', 'high', 'low', 'close'):
            assert list(ours[col]) == list(theirs[col]), (inserted, col)
        assert len([q for q in seen if 'market_data_intraday' in q]) == 1
    # Proven: the premarket bars sit on their own minutes, 04:00 to 13:29 ET.
    rows = thin_monday(PROVEN)
    query_fn, _ = _table_reader(rows)
    minutes = maps.load_table_inputs(query_fn, 'SPY', '2025-05-01', '2025-05-05', sched, maps.RunLog()).minutes
    assert minutes['timestamp'].min() == pd.Timestamp('2025-05-05 04:00')
    assert minutes['timestamp'].max() == pd.Timestamp('2025-05-05 13:29')
    assert (minutes['timestamp'] < pd.Timestamp('2025-05-05 09:30')).sum() == 330
    # Rows without inserted_at raise, as the calibrator's reader does.
    query_fn, _ = _table_reader(thin_monday(PROVEN).drop(columns='inserted_at'))
    with pytest.raises(KeyError, match='inserted_at'):
        maps.load_table_inputs(query_fn, 'SPY', '2025-05-01', '2025-05-05', sched, maps.RunLog())


def test_bars_dir_reads_no_database(tmp_path):
    def query_fn(sql, params=None):
        raise AssertionError(f"the run queried the database: {sql}")

    argv = ['--tickers', 'IWM', '--start', '2026-11-17', '--end', '2026-11-17', '--cutoff', '09:25',
            '--bars-dir', str(BARS), '--policy', str(POLICY), '--out', str(tmp_path / 'f')]
    assert maps.main(argv, query_fn=query_fn) == 0


# ── done_when[7]: the census reconciliation report ──────────────────────

def _write_jsonl(path: Path, rows: list) -> Path:
    path.write_text(''.join(json.dumps(r) + '\n' for r in rows))
    return path


def test_census_reconciliation_counts(tmp_path, capsys):
    """reconcile_census prints done_when[7]'s counts with what each counts:
    the run's wall-clock from its stderr (the manifest holds no clock), the
    ledger days the census lacks grouped by the reason their lines give and
    totalled by status, and the sides with a trigger in the ledger (every
    line, and the days in both), in the census and in the record's ladder
    dump, whose lines are sides with a trigger or without."""
    from scripts.analysis.level_study import reconcile_census as rc

    def side(trigger, stop=None, t1=None):
        return {'trigger': trigger, 'stop': stop, 'targets': [{'price': t1}] if t1 is not None else []}

    def line(day, status, bars_status, premarket, prior_bars_status, sides):
        return {'symbol': 'XYZ', 'day': day, 'status': status,
                'bars': {'status': bars_status, 'premarket': premarket},
                'prior_session': {'day': None, 'bars_status': prior_bars_status}, 'sides': sides}

    ledger = _write_jsonl(tmp_path / 'maps-XYZ.jsonl', [
        line('2020-01-02', 'ok', 'ok', 'ok', 'ok', {'CALL': side(101.0, 99.0, 102.0), 'PUT': side(None)}),
        line('2020-01-03', 'session_bars_unavailable', 'not_measured:odd', None, 'ok', None),
        line('2020-01-06', 'stale_daily', 'ok', 'ok', 'not_measured:odd', {'CALL': side(None), 'PUT': side(None)}),
        line('2020-01-07', 'ok', 'ok', 'no_premarket_bars', 'ok', {'CALL': side(101.5, 99.5), 'PUT': side(None)}),
        line('2020-01-08', 'session_bars_unavailable', 'not_measured:odd', None, 'not_measured:odd', None),
    ])
    (tmp_path / 'manifest.json').write_text(json.dumps({'git_commit': 'c' * 40, 'git_tracked_changes': False}))
    census = _write_jsonl(tmp_path / 'census-XYZ.jsonl', [
        {'day': '2020-01-02', 'sides': {'CALL': side(101.0, 99.0, 102.0), 'PUT': side(None)}}])
    ladder = _write_jsonl(tmp_path / 'ladder-XYZ.jsonl', [
        {'day': '2020-01-02', 'side': 'CALL', 'trigger': 101.0},
        {'day': '2020-01-02', 'side': 'PUT', 'trigger': None}])
    run_log = tmp_path / 'run.log'
    run_log.write_text("ABC: 9 lines, 9 sides with a trigger, 9 days with a premarket snapshot, 1 weekly fits, 7.0 s\n"
                       "XYZ: 4 lines, 2 sides with a trigger, 2 days with a premarket snapshot, 1 weekly fits, 1.5 s\n"
                       "wrote /somewhere in 8.6 s\n")
    out_json = tmp_path / 'result.json'
    assert rc.main(['--ledger', str(ledger), '--census', str(census), '--ladder', str(ladder),
                    '--run-log', str(run_log), '--json', str(out_json)]) == 0
    printed = capsys.readouterr().out
    result = json.loads(out_json.read_text())
    assert result['differing_days'] == 0
    assert result['ledger_only'] == ['2020-01-03', '2020-01-06', '2020-01-07', '2020-01-08']
    assert result['ledger_published_sides'] == 2
    assert result['ledger_published_sides_in_both'] == 1
    assert result['census_published_sides'] == 1
    assert result['ladder'] == {'lines': 2, 'days': 1, 'published_sides': 1}
    assert result['wall_clock'] == {'ticker': 'XYZ', 'ticker_seconds': 1.5, 'run_seconds': 8.6}
    assert result['ledger_commit'] == {'git_commit': 'c' * 40, 'git_tracked_changes': False}
    assert result['ledger_only_by_status'] == {
        'ok': {'days': 1, 'published_sides': 1},
        'session_bars_unavailable': {'days': 2, 'published_sides': 0},
        'stale_daily': {'days': 1, 'published_sides': 0}}
    groups = {(g['status'], g['bars_status'], g['premarket'], g['prior_bars_status']): g['days']
              for g in result['ledger_only_groups']}
    assert groups == {('session_bars_unavailable', 'not_measured:odd', None, 'ok'): ['2020-01-03'],
                      ('stale_daily', 'ok', 'ok', 'not_measured:odd'): ['2020-01-06'],
                      ('ok', 'ok', 'no_premarket_bars', 'ok'): ['2020-01-07'],
                      ('session_bars_unavailable', 'not_measured:odd', None, 'not_measured:odd'): ['2020-01-08']}
    assert 'XYZ took 1.5 s of a 8.6 s run' in printed
    assert 'one per side' in printed and 'with a trigger or without' in printed
    assert 'every NYSE session' in printed and 'the days the record' in printed
    assert "no map is built" in printed and 'premarket no_premarket_bars' in printed
    # The record's loop checks the prior session before the premarket bars,
    # so an unmeasured session after another is skipped at that first check.
    reasons = {tuple(g['days']): rc.group_reason(g) for g in result['ledger_only_groups']}
    assert reasons[('2020-01-03',)].endswith('because they had no premarket bars')
    assert reasons[('2020-01-08',)].endswith('at its first check: the prior session was not in its daily frame')


# ── fixtures stay what they claim to be ──────────────────────────────────

def test_policy_fixture_matches_schema_seed():
    rule = re.compile(r"\('([a-z0-9_]+)',\s*'([a-z0-9_]+)',\s*(NULL|[0-9.]+),\s*(NULL|\d+),"
                      r"\s*(NULL|\d+),\s*'(\{[^']*\})',\s*'(\d{4}-\d{2}-\d{2})'")
    sql = (ROOT / 'gcp' / 'schema.sql').read_text()
    block = sql[sql.index('INSERT INTO level_param_policy'):]
    block = block[:block.index('ON CONFLICT')]
    seeded = {}
    for key, method, q, lb, mn, extra, eff in rule.findall(block):
        seeded[(key, eff)] = dict(param_key=key, method_id=method,
                                  statistic_q=None if q == 'NULL' else float(q),
                                  lookback_sessions=None if lb == 'NULL' else int(lb),
                                  min_sample=None if mn == 'NULL' else int(mn),
                                  extra=json.loads(extra), effective_from=eff)
    rows = {(r['param_key'], r['effective_from']): r for r in maps.load_policy_file(POLICY)}
    assert rows == seeded


def test_fixtures_name_their_source():
    prov = json.loads((FIX / 'provenance.json').read_text())
    for name in ('bars', 'daily', 'stored_rows', 'level_param_policy'):
        assert name in prov, name
    for name in ('stored_rows', 'daily'):
        assert prov[name]['query'].lstrip().upper().startswith('SELECT')
        assert prov[name]['execution']
    assert (FIX / prov['stored_rows']['file']).exists()


def test_fixtures_are_tracked():
    """Every fixture file is in git: .gitignore's *.csv once hid the daily
    copies and the stored rows, so the tests passed in the checkout that
    held them and failed in a clean one."""
    import subprocess

    try:
        listed = subprocess.run(['git', '-C', str(ROOT), 'ls-files', '--', str(FIX.relative_to(ROOT))],
                                capture_output=True, text=True, check=True).stdout.split()
    except (OSError, subprocess.CalledProcessError) as exc:
        pytest.skip(f"not a git checkout: {exc}")
    on_disk = {str(p.relative_to(ROOT)) for p in FIX.rglob('*') if p.is_file() and '__pycache__' not in p.parts}
    assert on_disk - set(listed) == set(), f"fixture files git does not track: {sorted(on_disk - set(listed))}"


def test_bars_fixture_is_signed():
    manifests = sorted(BARS.glob('*-manifest.json'))
    assert {p.name for p in manifests} >= {'IWM-manifest.json', 'SPY-manifest.json'}
    months = set()
    for path in manifests:
        manifest = json.loads(path.read_text())
        ticker = path.name.split('-')[0]
        assert manifest['ticker'] == ticker
        assert manifest['fixture_note']
        for month, meta in manifest['months'].items():
            bars = BARS / f'{ticker}-{month}.parquet'
            assert bars.exists(), (ticker, month)
            assert hashlib.sha256(bars.read_bytes()).hexdigest() == meta['sha256'], (ticker, month)
            assert len(meta['source_sha256']) == 64 and meta['rows'] <= meta['source_rows'], (ticker, month)
            months.add(bars.name)
    assert months == {p.name for p in BARS.glob('*.parquet')}, "a parquet month no manifest signs"
