"""The level study's maps command (FEAT-STRAT-001,
docs/superpowers/specs/2026-11-30-feat-strat-001-level-study-maps.md).

Hermetic: the bars are the committed IWM one-minute parquet months under
tests/fixtures/level_study/bars, the policy rows the committed copy of the
level_param_policy seed, the stored brief rows the committed copy of the
live premarket_analysis rows for 2026-10-01 to 2026-11-18. No database.

Set LEVEL_STUDY_BARS_DIR to a directory holding every ticker's pinned months
(and LEVEL_STUDY_DAILY_DIR for the daily copies) to widen the stored-row
reconciliation to all three tickers; without it that test covers IWM only
and says so.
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
    assert put['trigger'] == pytest.approx(270.74, abs=TOL)
    assert put['stop'] == pytest.approx(271.97, abs=TOL)
    assert _first_target(put) is None, "the record's PUT side has no spaced T1 on this day"
    assert _first_guide(row, 'down') == pytest.approx(268.28, abs=TOL)
    assert call['trigger'] == pytest.approx(272.94, abs=TOL)
    assert call['stop'] == pytest.approx(270.74, abs=TOL)
    assert row['cutoff']['mode'] == '09:25'


@pytest.mark.xfail(strict=True, reason=(
    "The spec's PUT stop 277.41 is not what the production builder gives from the pinned bars: "
    "the PUT stop is 285.05 (the filtered premarket high, as the record's census-IWM.jsonl also "
    "holds) and 277.41 is the PUT side's first spaced target (PQL). The CALL and PUT triggers "
    "match. Strict: when the spec's value is corrected this test must be edited to match."))
def test_verified_day_2026_11_04(two_month_run):
    row = _lines(two_month_run, 'IWM')['2026-11-04']
    put, call = row['sides']['PUT'], row['sides']['CALL']
    assert call['trigger'] == pytest.approx(285.05, abs=TOL)
    assert put['trigger'] == pytest.approx(278.46, abs=TOL)
    assert put['stop'] == pytest.approx(277.41, abs=TOL)


@pytest.mark.xfail(strict=True, reason=(
    "None of the spec's three values for this day comes out of the production builder on the pinned "
    "bars, and none is in the record's census-IWM.jsonl for this day either: the day's PUT trigger is "
    "279.38 (the premarket low), its stop 280.17 (the prior close) and its first spaced target 277.95 "
    "(PMC); 280.57 is the day's premarket high and CALL trigger; 280.76 is the PUT stop of 2026-10-07 "
    "and 2026-10-08; 282.21 appears on no IWM October or November 2026 line. Strict: when the spec's "
    "values are corrected this test must be edited to match."))
def test_verified_day_2026_10_28(two_month_run):
    row = _lines(two_month_run, 'IWM')['2026-10-28']
    put = row['sides']['PUT']
    assert put['trigger'] == pytest.approx(280.57, abs=TOL)
    assert put['stop'] == pytest.approx(280.76, abs=TOL)
    assert _first_target(put) == pytest.approx(282.21, abs=TOL)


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
    'policy_wide_param', 'calculate_atr', 'session_schedule', 'stored_intraday_to_eastern',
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
    modules = sorted(PACKAGE.glob('*.py'))
    assert modules, PACKAGE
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


def test_fit_excludes_the_effective_date(tmp_path):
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


@pytest.mark.xfail(strict=True, reason=(
    "The spec's 99% bound assumes live rows with a level_basis from 2026-01-20; production holds one "
    "only from 2026-11-11, and under the current rule version (v5) only 2026-11-17 and 2026-11-18, "
    "two ticker-days per ticker. IWM 2026-11-17 differs on the CALL trigger (rebuilt 272.36, stored "
    "272.3679): the live 09:20 fetch and the later month export hold different bar sets (108 thin "
    "bars and one prior-close print against 75 and none), so the 07:27 high is confirmed on the live "
    "bars and unconfirmed on the export's. Every row is listed below with its reason. Strict: the "
    "test flips when the stored rows reconcile."))
def test_stored_rows_reconcile(tmp_path, capsys):
    bars_dir = Path(os.environ.get('LEVEL_STUDY_BARS_DIR') or BARS)
    daily_dir = Path(os.environ.get('LEVEL_STUDY_DAILY_DIR') or DAILY)
    tickers = 'IWM,QQQ,SPY' if os.environ.get('LEVEL_STUDY_BARS_DIR') else 'IWM'
    out = _run(tmp_path / 'rec', tickers=tickers, start='2026-10-01', end='2026-11-18',
               cutoff='recorded', stored=STORED, daily_dir=daily_dir, bars_dir=bars_dir)
    stored = pd.read_csv(STORED)
    stored = stored[stored.ticker.isin(tickers.split(','))]
    rebuilt, listed = 0, []
    ledgers = {t: _lines(out, t) for t in tickers.split(',')}
    for _, r in stored.iterrows():
        row = ledgers[r['ticker']].get(r['analysis_date'])
        if row is None:
            listed.append(f"{r['ticker']} {r['analysis_date']}: not an NYSE session, no ledger line")
            continue
        if row['status'] != 'ok' or row['sides'] is None:
            listed.append(f"{r['ticker']} {r['analysis_date']}: not rebuilt: {row['status']}")
            continue
        if row['stored']['rule_version'] != row['rule_version']:
            listed.append(f"{r['ticker']} {r['analysis_date']}: stored rule_version "
                          f"{row['stored']['rule_version']} is not {row['rule_version']}")
            continue
        rebuilt += 1
        for (side, what), col in _STORED_COLUMNS.items():
            mine = _side_value(row['sides'][side], what)
            theirs = None if pd.isna(r[col]) else float(r[col])
            same = (mine is None and theirs is None) or (
                mine is not None and theirs is not None and abs(mine - theirs) <= TOL)
            if not same:
                listed.append(f"{r['ticker']} {r['analysis_date']} {side} {what}: "
                              f"rebuilt {mine} stored {theirs} (cutoff {row['cutoff']['instant_utc']}, "
                              f"filter {row['pre_filter']['source']})")
    print(f"scope: {tickers}; stored rows {len(stored)}; rebuilt under the current rule {rebuilt}")
    for line in listed:
        print(line)
    differing = [x for x in listed if ': rebuilt ' in x]
    days_differing = {x.split(' ')[0] + ' ' + x.split(' ')[1] for x in differing}
    assert rebuilt > 0, "no stored row could be rebuilt"
    share = 1 - len(days_differing) / rebuilt
    assert share >= 0.99, f"{len(days_differing)} of {rebuilt} rebuilt ticker-days differ:\n" + "\n".join(differing)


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


# ── done_when[6]: reads are batched ──────────────────────────────────────

def _synthetic_minutes(month: str) -> pd.DataFrame:
    sched = maps.schedule_for(f'{month}-01', (pd.Timestamp(f'{month}-01') + pd.offsets.MonthEnd()).date())
    rows = []
    for day in sched.index[:3]:
        for hh, mm in ((4, 0), (7, 30), (9, 0), (9, 24), (10, 0), (12, 0), (15, 59)):
            ts = pd.Timestamp(day).replace(hour=hh, minute=mm).tz_localize('America/New_York').tz_convert('UTC')
            rows.append({'ts': ts, 'open': 100.0, 'high': 100.5, 'low': 99.5, 'close': 100.2, 'volume': 1000})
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


def test_bars_dir_reads_no_database(tmp_path):
    def query_fn(sql, params=None):
        raise AssertionError(f"the run queried the database: {sql}")

    argv = ['--tickers', 'IWM', '--start', '2026-11-17', '--end', '2026-11-17', '--cutoff', '09:25',
            '--bars-dir', str(BARS), '--policy', str(POLICY), '--out', str(tmp_path / 'f')]
    assert maps.main(argv, query_fn=query_fn) == 0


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


def test_bars_fixture_is_signed():
    manifest = json.loads((BARS / 'IWM-manifest.json').read_text())
    assert manifest['ticker'] == 'IWM'
    for month, meta in manifest['months'].items():
        path = BARS / f'IWM-{month}.parquet'
        assert path.exists(), month
        assert hashlib.sha256(path.read_bytes()).hexdigest() == meta['sha256'], month
