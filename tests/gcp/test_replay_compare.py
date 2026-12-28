"""FEAT-REPLAY-001 D9: the comparison report covers every family.

Spec: docs/superpowers/specs/2026-11-17-feat-replay-001-full-pull-replay-r2.md
(Design 7). Each case is a fixture equal on both sides but one item; the
summary then says accurate False and only that family counts one.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timezone

import pandas as pd
import pytest

from lib.eastern_time import ET
from tests.gcp import replay_fixtures as fx

SESSION = date(2026, 11, 16)
FAMILIES = ('bars', 'flags', 'premarket', 'triggers', 'stops', 'targets', 'insight_plan')


def _et(h, m, s=0, us=0, day=SESSION):
    return datetime(day.year, day.month, day.day, h, m, s, us, tzinfo=ET).astimezone(timezone.utc)


def _only(summary, family, n=1):
    assert summary['accurate'] is False
    for f in FAMILIES:
        assert summary['families'][f]['not_equal'] == (n if f == family else 0), (f, summary)


# -- bars --------------------------------------------------------------------

def _bars(ticker='SPY'):
    return fx.fresh_bars(ticker, SESSION)


def test_one_volume_apart_is_one_bars_difference():
    from gcp.replay_compare import compare_bars, summarize

    stored = _bars()
    replay = stored.copy()
    at = replay['ts'] == pd.Timestamp(_et(4, 2))
    assert int(stored.loc[at, 'volume'].iloc[0]) == 7151
    replay.loc[at, 'volume'] = 968
    rows, counts = compare_bars(replay, stored, SESSION)
    assert [(r.status, r.item) for r in rows] == [('differs', '2026-11-16T09:02:00+00:00')]
    assert counts['differ_volume'] == 1 and counts['matched'] == 960
    _only(summarize(rows, [counts]), 'bars')


def test_a_short_or_empty_replay_reports_every_stored_bar_it_lacks():
    from gcp.fetchers import premarket_as_read
    from gcp.replay_compare import compare_bars, summarize

    stored = _bars()
    cut = stored[stored['ts'] <= pd.Timestamp(_et(19, 50))]
    assert len(cut) == 950
    rows, counts = compare_bars(cut, stored, SESSION)
    assert counts['only_stored'] == 10
    assert [r.status for r in rows] == ['not_replayed'] * 10
    summary = summarize(rows, [counts])
    assert summary['families']['bars']['only_stored'] == 10
    _only(summary, 'bars', 10)

    empty = stored.iloc[0:0]
    rows, counts = compare_bars(empty, stored, SESSION)
    assert counts['only_stored'] == 960 and len(rows) == 960

    # the as-read comparison keeps only stored bars up to the newest read,
    # and none for an empty read: it reports nothing missing in both cases
    # (run 2026-11-17 on the experiment's bars, pinned here)
    eastern = fx.eastern_bars('SPY', SESSION)
    cut_eastern = eastern[eastern['ts'] <= pd.Timestamp('2026-11-16 19:50')]
    assert premarket_as_read.compare_bars(cut_eastern, stored, SESSION)['only_stored'] == 0
    assert premarket_as_read.compare_bars(eastern.iloc[0:0], stored, SESSION)['only_stored'] == 0


def test_all_equal_bars_report_matched():
    from gcp.replay_compare import compare_bars, summarize

    stored = _bars()
    rows, counts = compare_bars(stored.copy(), stored, SESSION)
    assert rows == []
    assert counts['matched'] == 960
    assert all(v == 0 for k, v in counts.items() if k not in ('matched', 'replay_bars', 'stored_bars'))
    summary = summarize(rows, [counts])
    assert summary['families']['bars']['matched'] == 960 and summary['accurate'] is True
    rows, counts = compare_bars(stored.head(1), stored.head(1), SESSION)
    assert counts['matched'] == 1


def test_a_session_with_no_bar_on_either_side_is_a_row():
    from gcp.replay_compare import compare_bars, summarize

    empty = _bars().iloc[0:0]
    rows, counts = compare_bars(empty, empty, SESSION)
    assert [r.status for r in rows] == ['no_bars']
    assert summarize(rows, [counts])['accurate'] is False


# -- flags -------------------------------------------------------------------

def _flag(ts, side='high', observed=102.0):
    return {'ts': pd.Timestamp(ts), 'side': side, 'print_kind': 'wick', 'observed': observed,
            'reference': 100.0, 'bound': 100.5, 'judged_with': 'cut'}


def _coverage(first, last, month=date(2026, 11, 1)):
    return [{'month': month, 'first_judged_ts': pd.Timestamp(first), 'last_judged_ts': pd.Timestamp(last)}]


def test_a_flag_on_the_replay_side_only_differs():
    from gcp.replay_compare import compare_flags, summarize

    common = _flag(_et(10, 3))
    extra = _flag(_et(11, 0))
    rows = compare_flags([common, extra], [common], _coverage(_et(4, 2), _et(19, 57)), SESSION)
    assert sorted((r.status, r.item) for r in rows) == [
        ('differs', '2026-11-16T16:00:00+00:00 high'), ('equal', '2026-11-16T15:03:00+00:00 high')]
    _only(summarize(rows, []), 'flags')


def test_a_flag_after_the_live_coverage_is_not_published():
    from gcp.replay_compare import compare_flags

    late = _flag(_et(19, 59))
    rows = compare_flags([late], [], _coverage(_et(4, 2), _et(19, 57)), SESSION)
    assert [r.status for r in rows] == ['not_published']
    rows = compare_flags([late], [], [], SESSION)          # no coverage row for the month
    assert [r.status for r in rows] == ['not_published']


def test_flag_the_live_pass_could_not_judge_is_not_published():
    """#2077 gap 2: Task 6's seven bars, the live pass having judged only
    through the third bar; the replay's full-pass flag on the fourth is not
    a difference the live pass could have published."""
    from gcp.replay_compare import compare_flags
    from gcp.replay_full_pull import judge_replay_month
    from tests.gcp.test_replay_full_pull import _seven_bars

    bars = _seven_bars()
    flags, _cov = judge_replay_month(bars, (2026, 11), bars['ts'].iloc[5].to_pydatetime(),
                                     [SESSION])
    replay = flags.to_dict('records')
    assert [f['judged_with'] for f in replay] == ['full']
    rows = compare_flags(replay, [], _coverage(bars['ts'].iloc[2], bars['ts'].iloc[2]), SESSION)
    assert [r.status for r in rows] == ['not_published']


# -- premarket ---------------------------------------------------------------

def _premarket_row(kind, high, low, raw_high, raw_low, ticker='IWM'):
    return {'ticker': ticker, 'date': SESSION, 'read_kind': kind, 'status': 'ok',
            'pre_high': high, 'pre_low': low,
            'pre_filter_params': {'confirmed': {'raw_high': raw_high, 'raw_low': raw_low}}}


def test_a_premarket_low_revised_by_the_vendor():
    from gcp.replay_compare import compare_premarket, summarize

    replay = [_premarket_row('refresh_0820', 276.97, 275.74, 276.97, 275.74),
              _premarket_row('nightly_0930', 278.92, 275.74, 278.92, 275.74)]
    published = [{'fetched_at': '2026-11-16T13:20:48.817736+00:00', 'pre_high': 276.97, 'pre_low': 275.86}]
    daily = {'pre_high': 278.92, 'pre_low': 275.74}
    rows = compare_premarket(replay, published, daily, SESSION)
    bad = [r for r in rows if r.status != 'equal']
    assert [(r.item, r.published, r.replay, r.cause) for r in bad] == [
        ('refresh_0820 pre_low', 275.86, 275.74, 'data_revision')]
    _only(summarize(rows, []), 'premarket')


# -- triggers, stops, targets ------------------------------------------------

def _brief_row(**over):
    row = {'ticker': 'SPY', 'analysis_date': SESSION,
           'calls_trigger_name': 'PMK_H', 'calls_trigger_price': 754.3772,
           'puts_trigger_name': 'PMK_L', 'puts_trigger_price': 747.95,
           'calls_stop_name': 'PMK_L', 'calls_stop_price': 747.95,
           'puts_stop_name': 'PMK_H', 'puts_stop_price': 754.3772,
           'calls_t1_price': 756.0, 'calls_t2_price': 758.0, 'calls_t3_price': 760.0,
           'puts_t1_price': 745.0, 'puts_t2_price': 743.0, 'puts_t3_price': 741.0,
           'calls_plan_t1_price': 757.0, 'puts_plan_t1_price': 744.0,
           'level_basis': {'premarket': {'fetched_at': '2026-11-16T13:20:58+00:00',
                                         'pre_filter_params': {'confirmed': {
                                             'raw_high': 754.3772, 'raw_low': 747.95}}}}}
    row.update(over)
    return row


def test_a_trigger_moved_by_the_rule_change():
    from gcp.replay_compare import compare_brief, summarize

    replay = _brief_row(calls_trigger_price=752.90, puts_stop_price=754.3772)
    rows = compare_brief([replay], [_brief_row()], SESSION)
    bad = [r for r in rows if r.status != 'equal']
    assert [(r.family, r.item, r.published, r.replay, r.cause) for r in bad] == [
        ('triggers', 'calls_trigger', 754.3772, 752.90, 'rule_change')]
    _only(summarize(rows, []), 'triggers')


def test_a_stop_moved_by_the_data_revision():
    from gcp.replay_compare import compare_brief, summarize

    basis = {'premarket': {'fetched_at': '2026-11-16T13:20:48+00:00',
                           'pre_filter_params': {'confirmed': {'raw_high': 276.97, 'raw_low': 275.74}}}}
    published = _brief_row(ticker='IWM', calls_stop_name='PMK_L', calls_stop_price=275.86,
                           puts_trigger_price=275.86, level_basis=basis)
    replay = _brief_row(ticker='IWM', calls_stop_name='PMK_L', calls_stop_price=275.74,
                        puts_trigger_price=275.86, level_basis=basis)
    rows = compare_brief([replay], [published], SESSION)
    bad = [r for r in rows if r.status != 'equal']
    assert [(r.family, r.item, r.cause) for r in bad] == [('stops', 'calls_stop', 'data_revision')]
    _only(summarize(rows, []), 'stops')


def test_a_different_level_is_a_level_pick():
    from gcp.replay_compare import compare_brief

    rows = compare_brief([_brief_row(calls_trigger_name='PDH', calls_trigger_price=755.42)],
                         [_brief_row()], SESSION)
    bad = [r for r in rows if r.status != 'equal']
    assert [(r.item, r.cause) for r in bad] == [('calls_trigger', 'level_pick')]


def test_a_plan_target_one_cent_apart():
    from gcp.replay_compare import compare_brief, summarize

    rows = compare_brief([_brief_row(calls_plan_t1_price=757.01)], [_brief_row()], SESSION)
    bad = [r for r in rows if r.status != 'equal']
    assert [(r.family, r.item, r.cause) for r in bad] == [('targets', 'calls_plan_t1_price', 'value')]
    _only(summarize(rows, []), 'targets')


def _targets_basis(raw_high, raw_low, gate=(), plan=()):
    """A level basis whose long side names its gating targets (t1..t3) and
    plan targets (plan_t1..), as lib.strat_levels.SideLevels records them."""
    def levels(names):
        return [{'name': name, 'price': price} for name, price in names]
    return {'premarket': {'fetched_at': '2026-11-16T13:20:58+00:00',
                          'pre_filter_params': {'confirmed': {'raw_high': raw_high,
                                                              'raw_low': raw_low}}},
            'long': {'gate_targets': levels(gate), 'targets': levels(plan)},
            'short': {'gate_targets': [], 'targets': []}}


def test_a_premarket_target_takes_its_cause_from_the_filter_only_value():
    """Design 7: a target that is PMK_H or PMK_L on both sides takes its
    cause from the filter-only value of the same read, like a trigger or a
    stop; the names are the level basis's (gate_targets for t1..t3,
    targets for plan_t1..)."""
    from gcp.replay_compare import compare_brief, summarize

    published = _brief_row(calls_t1_price=754.3772, calls_plan_t1_price=754.3772,
                           level_basis=_targets_basis(754.3772, 747.95,
                                                      gate=[('PMK_H', 754.3772)],
                                                      plan=[('PMK_H', 754.3772)]))
    replay = _brief_row(calls_t1_price=752.90, calls_plan_t1_price=752.90,
                        level_basis=_targets_basis(754.3772, 747.95,
                                                   gate=[('PMK_H', 752.90)],
                                                   plan=[('PMK_H', 752.90)]))
    rows = compare_brief([replay], [published], SESSION)
    bad = [r for r in rows if r.status != 'equal']
    assert [(r.family, r.item, r.cause) for r in bad] == [
        ('targets', 'calls_t1_price', 'rule_change'),
        ('targets', 'calls_plan_t1_price', 'rule_change')]
    _only(summarize(rows, []), 'targets', n=2)


@pytest.mark.parametrize('replay_name, price, raw, expected', [
    ('PDH', 755.42, 754.3772, 'level_pick'),      # another level
    ('PMK_H', 752.90, 752.90, 'data_revision'),   # the filter-only value is the replay's
    ('PMK_H', 751.00, 753.50, 'both'),            # it is neither side's
])
def test_each_target_cause(replay_name, price, raw, expected):
    from gcp.replay_compare import compare_brief

    published = _brief_row(calls_t2_price=754.3772,
                           level_basis=_targets_basis(raw, 747.95,
                                                      gate=[('PDH', 756.0), ('PMK_H', 754.3772)]))
    replay = _brief_row(calls_t2_price=price,
                        level_basis=_targets_basis(raw, 747.95,
                                                   gate=[('PDH', 756.0), (replay_name, price)]))
    bad = [r for r in compare_brief([replay], [published], SESSION) if r.status != 'equal']
    assert [(r.item, r.cause) for r in bad] == [('calls_t2_price', expected)]


def test_a_target_whose_names_are_not_recorded_is_a_value_difference():
    """Without the names on both sides (a basis that records no targets)
    a target's difference can only be its value."""
    from gcp.replay_compare import compare_brief

    published = _brief_row(level_basis=_targets_basis(754.3772, 747.95))
    replay = _brief_row(calls_t1_price=756.01, level_basis=_targets_basis(754.3772, 747.95))
    bad = [r for r in compare_brief([replay], [published], SESSION) if r.status != 'equal']
    assert [(r.item, r.cause) for r in bad] == [('calls_t1_price', 'value')]


# -- the insight plan ----------------------------------------------------------

def _report(**over):
    plan = {'persona': 'neutral', 'entry_zone': {'low': 750.0, 'high': 751.0}, 'stop': 747.0,
            'targets': [755.0, 758.0], 'position_size_pct': 1.0, 'rationale': 'model text',
            'regime': 'normal'}
    report = {'ticker': 'SPY', 'as_of': '2026-11-16T13:45:00+00:00', 'direction': 'long',
              'entry_zone': {'low': 750.0, 'high': 751.0}, 'stop': 747.0,
              'targets': [755.0, 758.0], 'persona_plans': [plan]}
    report.update(over)
    return report


@pytest.mark.parametrize('field, value, item', [
    ('stop', 747.01, 'stop'),
    ('direction', 'short', 'direction'),
    ('entry_zone', {'low': 750.0, 'high': 751.02}, 'entry_zone'),
    ('targets', [755.0, 758.5], 'targets'),
])
def test_one_insight_field_apart(field, value, item):
    from gcp.replay_compare import compare_insight, summarize

    rows = compare_insight([_report(**{field: value})], [_report()], SESSION)
    bad = [r for r in rows if r.status != 'equal']
    assert [(r.family, r.item) for r in bad] == [('insight_plan', item)]
    _only(summarize(rows, []), 'insight_plan')


def test_persona_plans_compare_without_the_rationale():
    from gcp.replay_compare import compare_insight

    other = _report()
    other['persona_plans'] = [{**other['persona_plans'][0], 'rationale': 'different text'}]
    assert all(r.status == 'equal' for r in compare_insight([other], [_report()], SESSION))
    moved = _report()
    moved['persona_plans'] = [{**moved['persona_plans'][0], 'stop': 746.0}]
    bad = [r for r in compare_insight([moved], [_report()], SESSION) if r.status != 'equal']
    assert [r.item for r in bad] == ['persona_plans neutral']


# -- the whole report ----------------------------------------------------------

def test_all_equal_is_accurate():
    from gcp.replay_compare import (
        compare_bars, compare_brief, compare_flags, compare_insight, compare_premarket, summarize,
    )

    stored = _bars()
    bar_rows, counts = compare_bars(stored.copy(), stored, SESSION)
    rows = [*bar_rows,
            *compare_flags([_flag(_et(10, 3))], [_flag(_et(10, 3))], _coverage(_et(4, 2), _et(19, 57)), SESSION),
            *compare_premarket([_premarket_row('refresh_0820', 276.97, 275.86, 276.97, 275.86)],
                               [{'fetched_at': '2026-11-16T13:20:48+00:00', 'pre_high': 276.97,
                                 'pre_low': 275.86}], {}, SESSION),
            *compare_brief([_brief_row()], [_brief_row()], SESSION),
            *compare_insight([_report()], [_report()], SESSION)]
    summary = summarize(rows, [counts])
    assert summary['accurate'] is True
    assert all(summary['families'][f]['not_equal'] == 0 for f in FAMILIES)


def test_a_missing_side_is_a_row():
    from gcp.replay_compare import compare_brief, compare_insight, compare_premarket

    assert [r.status for r in compare_brief([_brief_row()], [], SESSION)] == ['not_published'] * 3
    assert [r.status for r in compare_brief([], [_brief_row()], SESSION)] == ['not_replayed'] * 3
    assert [r.status for r in compare_insight([_report()], [], SESSION)] == ['not_published']
    assert [r.status for r in compare_insight([], [_report()], SESSION)] == ['not_replayed']
    rows = compare_premarket([], [{'fetched_at': '2026-11-16T13:20:48+00:00', 'pre_high': 1.0,
                                   'pre_low': 1.0}], {}, SESSION)
    assert {r.status for r in rows} == {'not_replayed'}
    rows = compare_premarket([_premarket_row('refresh_0820', 1.0, 1.0, 1.0, 1.0)], [], {}, SESSION)
    assert {r.status for r in rows} == {'not_published'}
    assert all(r.replay is not None or r.published is not None for r in rows)


def test_the_insight_compared_is_the_latest_written_on_each_side():
    """Decision 8: the published report is the latest history row written
    before 09:30 ET, not the one with the latest payload as_of. One stamped
    08:45 and written 08:48 wins over one stamped 08:46 and written 08:47;
    the run's side is its latest written history row too."""
    from gcp.replay_compare import compare_insight

    def row(as_of, written, **over):
        return {'ticker': 'SPY', 'as_of': as_of, 'written_at': written,
                'report': _report(as_of=as_of, **over)}
    early_written_late = row('2026-11-16T13:45:00+00:00', '2026-11-16T13:48:00+00:00')
    late_written_early = row('2026-11-16T13:46:00+00:00', '2026-11-16T13:47:00+00:00', stop=740.0)
    theirs = [late_written_early, early_written_late]
    rows = compare_insight([row('2026-11-16T13:45:00+00:00', '2026-11-17T12:00:00+00:00')], theirs,
                           SESSION)
    assert all(r.status == 'equal' for r in rows), [r for r in rows if r.status != 'equal']
    mine = [row('2026-11-16T13:46:00+00:00', '2026-11-17T12:00:00+00:00', stop=740.0),
            row('2026-11-16T13:45:00+00:00', '2026-11-17T12:05:00+00:00')]
    rows = compare_insight(mine, [early_written_late], SESSION)
    assert all(r.status == 'equal' for r in rows), [r for r in rows if r.status != 'equal']


def test_a_session_with_no_insight_on_either_side_is_a_difference():
    from gcp.replay_compare import compare_insight, summarize

    rows = compare_insight([], [], SESSION)
    assert [(r.family, r.session, r.item, r.status) for r in rows] == [
        ('insight_plan', SESSION, 'report', 'not_replayed'),
        ('insight_plan', SESSION, 'report', 'not_published')]
    summary = summarize(rows, [])
    assert summary['accurate'] is False
    assert summary['families']['insight_plan']['not_equal'] == 2


def test_a_session_with_no_brief_on_either_side_is_a_difference():
    from gcp.replay_compare import compare_brief, summarize

    rows = compare_brief([], [], SESSION)
    assert [(r.family, r.session, r.item, r.status) for r in rows] == [
        (family, SESSION, 'brief', status)
        for family in ('triggers', 'stops', 'targets')
        for status in ('not_replayed', 'not_published')]
    summary = summarize(rows, [])
    assert summary['accurate'] is False
    for family in ('triggers', 'stops', 'targets'):
        assert summary['families'][family]['not_equal'] == 2


def test_a_session_with_no_premarket_on_either_side_is_a_difference():
    from gcp.replay_compare import compare_premarket, summarize

    rows = compare_premarket([], [], None, SESSION)
    assert [(r.family, r.session, r.item, r.status) for r in rows] == [
        ('premarket', SESSION, 'premarket', 'not_replayed'),
        ('premarket', SESSION, 'premarket', 'not_published')]
    summary = summarize(rows, [])
    assert summary['accurate'] is False and summary['families']['premarket']['not_equal'] == 2
    # One read kind absent on both sides beside others present is no row.
    rows = compare_premarket([_premarket_row('refresh_0820', 1.0, 1.0, 1.0, 1.0)],
                             [{'fetched_at': '2026-11-16T13:20:48+00:00', 'pre_high': 1.0,
                               'pre_low': 1.0}], None, SESSION)
    assert {r.item.split()[0] for r in rows} == {'refresh_0820'}
    assert {r.status for r in rows} == {'equal'}


def test_cause():
    from gcp.replay_compare import cause

    assert cause(752.90, 754.3772, 754.3772) == 'rule_change'
    assert cause(275.74, 275.86, 275.74) == 'data_revision'
    assert cause(275.70, 275.86, 275.74) == 'both'


# -- compare(run_id): the I/O and the report objects ---------------------------

def _insight_rows(sessions):
    """One report per ticker and session, as_of 08:45 ET, written 08:50 ET
    (before the 09:30 ET publication cutoff)."""
    rows = []
    for session in sessions:
        as_of = datetime(session.year, session.month, session.day, 8, 45, tzinfo=ET)
        for ticker in ('SPY', 'QQQ', 'IWM'):
            rows.append({'ticker': ticker, 'as_of': as_of.isoformat(),
                         'written_at': as_of.replace(minute=50).isoformat(),
                         'report': _report(ticker=ticker, as_of=as_of.isoformat())})
    return pd.DataFrame(rows)


def _brief_world(sessions, replay=False):
    """One brief row per ticker and session, its premarket fetched 08:20:30
    ET and the row written 08:25 ET (the published side's, before 09:30 ET),
    or the run's replay history row of the same slot."""
    rows = []
    for session in sessions:
        fetched = datetime(session.year, session.month, session.day, 8, 20, 30, tzinfo=ET)
        for ticker in ('SPY', 'QQQ', 'IWM'):
            basis = {'premarket': {'fetched_at': fetched.isoformat(), 'pre_high': 101.0,
                                   'pre_low': 99.0, 'pre_filter_params': {'confirmed': {
                                       'raw_high': 101.0, 'raw_low': 99.0}}}}
            row = _brief_row(ticker=ticker, analysis_date=session, level_basis=basis,
                             written_at=fetched.replace(minute=25).isoformat(), run_kind='scheduled')
            if replay:
                row['replay_run_id'] = 'wk-test'
            rows.append(row)
    return pd.DataFrame(rows)


def _premarket_world(sessions):
    """The run's refresh_0820 and nightly_0930 reads per ticker and session,
    equal to the published basis and to market_data_daily."""
    return pd.DataFrame([_premarket_row(kind, 101.0, 99.0, 101.0, 99.0, ticker=ticker) | {'date': session}
                         for session in sessions for ticker in ('SPY', 'QQQ', 'IWM')
                         for kind in ('refresh_0820', 'nightly_0930')])


def _daily_world(sessions):
    return pd.DataFrame([{'ticker': ticker, 'date': session, 'pre_high': 101.0, 'pre_low': 99.0}
                         for session in sessions for ticker in ('SPY', 'QQQ', 'IWM')])


def _compare_db(monkeypatch, sessions, insight=True, brief=True, premarket=True):
    """`insight`, `brief`, `premarket`: both sides hold equal rows of that
    family for every ticker and session; False, neither side holds one."""
    import gcp.database as database
    import gcp.replay_compare as rc

    run = {'tickers': ['SPY', 'QQQ', 'IWM'], 'first_session': sessions[0],
           'last_session': sessions[-1], 'status': 'fixed', 'params': {}, 'bar_source': {}}
    reads = []

    def query(sql, params=None):
        reads.append((sql, dict(params or {})))
        if 'FROM replay.runs' in sql:
            return pd.DataFrame([run])
        if insight and 'FROM replay.insight_reports_history' in sql:
            return _insight_rows(sessions)
        if insight and 'FROM insight_reports_history' in sql:
            return _insight_rows(sessions)
        if brief and sql == rc.PUBLISHED_SQL:
            return _brief_world(sessions)   # the published brief, its premarket basis too
        if brief and sql == rc.REPLAY_BRIEF_SQL:
            return _brief_world(sessions, replay=True)
        if premarket and sql == rc.REPLAY_PREMARKET_SQL:
            return _premarket_world(sessions)
        if premarket and sql == rc.DAILY_SQL:
            return _daily_world(sessions)
        if 'FROM replay.intraday_bars' in sql or 'FROM market_data_intraday' in sql:
            frames = [fx.fresh_bars(params['t'], s) for s in fx.SESSIONS if s in sessions]
            return pd.concat(frames) if frames else pd.DataFrame(
                columns=['ts', 'open', 'high', 'low', 'close', 'volume'])
        return pd.DataFrame()
    monkeypatch.setattr(database, 'query_to_dataframe_strict', query)
    writes = []
    monkeypatch.setattr(database, 'execute_sql', lambda sql, params=None: writes.append((sql, params)) or 1)
    storage = fx.install_bucket(monkeypatch, fx.FakeStorage())
    monkeypatch.delenv('REPLAY_RUN_ID', raising=False)
    return reads, writes, storage


def test_compare_io_shape(monkeypatch):
    from gcp.replay_compare import compare

    reads, _w, _s = _compare_db(monkeypatch, [date(2026, 11, 13), date(2026, 11, 16)])
    assert compare('wk-test') == 0
    two = len(reads)
    reads6, _w, _s = _compare_db(monkeypatch, [date(2026, 11, d) for d in (9, 10, 11, 12, 13, 16)])
    assert compare('wk-test') == 0
    assert len(reads6) == two
    bar_reads = [s for s, _ in reads6 if 'intraday_bars' in s or 'market_data_intraday' in s]
    flag_reads = [s for s, _ in reads6 if 'intraday_bar_flags ' in s or 'FROM intraday_bar_flags' in s]
    assert len(bar_reads) == 2 * 3 and len(flag_reads) == 2 * 3


def test_compare_can_run_again_and_recover(monkeypatch):
    from gcp.replay_compare import compare
    import gcp.replay_compare as rc

    reads, writes, storage = _compare_db(monkeypatch, [date(2026, 11, 16)])
    stamps = iter(['20261117T120000Z', '20261117T120100Z', '20261117T120200Z'])
    monkeypatch.setattr(rc, '_compare_id', lambda: next(stamps))
    assert compare('wk-test') == 0
    first = dict(storage.objects)
    assert sorted(first) == ['replay/v1/wk-test/compare/20261117T120000Z/rows.csv',
                             'replay/v1/wk-test/compare/20261117T120000Z/summary.json']
    summary = json.loads(first['replay/v1/wk-test/compare/20261117T120000Z/summary.json'])
    assert summary['families']['bars']['matched'] == sum(
        len(fx.fresh_bars(t, date(2026, 11, 16))) for t in fx.TICKERS)
    assert summary['accurate'] is True
    assert [s for s, _ in writes] and "status = 'compared'" in writes[-1][0]

    assert compare('wk-test') == 0
    assert {k: v for k, v in storage.objects.items() if k in first} == first
    assert len(storage.objects) == 4

    statuses_before = len(writes)
    original_write = rc.replay_store.ReplayBucket.write

    def write(self, name, data):
        if name.endswith('summary.json'):
            raise RuntimeError('bucket write failed (test)')
        return original_write(self, name, data)
    monkeypatch.setattr(rc.replay_store.ReplayBucket, 'write', write)
    assert compare('wk-test') == 1
    assert len(writes) == statuses_before
    monkeypatch.setattr(rc.replay_store.ReplayBucket, 'write', original_write)
    stamps2 = iter(['20261117T120300Z'])
    monkeypatch.setattr(rc, '_compare_id', lambda: next(stamps2))
    assert compare('wk-test') == 0
    assert 'replay/v1/wk-test/compare/20261117T120300Z/summary.json' in storage.objects


def test_compare_reports_a_session_with_no_insight_on_either_side(monkeypatch):
    from gcp.replay_compare import compare

    _r, _w, storage = _compare_db(monkeypatch, [date(2026, 11, 13), date(2026, 11, 16)],
                                  insight=False)
    assert compare('wk-test') == 0
    name = next(k for k in storage.objects if k.endswith('summary.json'))
    summary = json.loads(storage.objects[name])
    assert summary['accurate'] is False
    family = summary['families']['insight_plan']
    assert family['not_equal'] == 2 * 3 * 2
    assert family['not_replayed'] == family['not_published'] == 2 * 3
    csv_rows = storage.objects[name.replace('summary.json', 'rows.csv')].decode().splitlines()
    insight = [r for r in csv_rows if r.startswith('insight_plan,')]
    assert len(insight) == 12 and {r.split(',')[1] for r in insight} == {'SPY', 'QQQ', 'IWM'}


@pytest.mark.parametrize('missing', ['brief', 'premarket'])
def test_compare_reports_a_session_with_no_brief_or_premarket_on_either_side(monkeypatch, missing):
    """Neither the run nor the published history holds the family for any
    ticker and session: two rows per ticker, session and family. With no
    brief on either side the published premarket basis (it is the brief
    row's) is gone too, so the run's refresh_0820 reads are not_published;
    with no premarket market_data_daily is gone as well."""
    from gcp.replay_compare import compare

    sessions = [date(2026, 11, 13), date(2026, 11, 16)]
    if missing == 'brief':
        _r, _w, storage = _compare_db(monkeypatch, sessions, brief=False)
        families = ('triggers', 'stops', 'targets')
    else:
        _r, _w, storage = _compare_db(monkeypatch, sessions, brief=False, premarket=False)
        families = ('premarket', 'triggers', 'stops', 'targets')
    assert compare('wk-test') == 0
    name = next(k for k in storage.objects if k.endswith('summary.json'))
    summary = json.loads(storage.objects[name])
    assert summary['accurate'] is False
    for family in families:
        counts = summary['families'][family]
        assert counts['not_equal'] == 2 * 3 * 2, (family, counts)
        assert counts['not_replayed'] == counts['not_published'] == 2 * 3
    if missing == 'brief':
        counts = summary['families']['premarket']
        assert counts['not_equal'] == counts['not_published'] == 2 * 3 * 2, counts
    assert summary['families']['insight_plan']['not_equal'] == 0
    csv_rows = storage.objects[name.replace('summary.json', 'rows.csv')].decode().splitlines()
    for family in families:
        rows = [r for r in csv_rows if r.startswith(f'{family},')]
        assert len(rows) == 12 and {r.split(',')[1] for r in rows} == {'SPY', 'QQQ', 'IWM'}
