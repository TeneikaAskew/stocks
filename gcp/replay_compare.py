"""The full-pull replay's comparison with what was published (FEAT-REPLAY-001).

Spec: docs/superpowers/specs/2026-11-17-feat-replay-001-full-pull-replay-r2.md,
Design 7, Decisions 8 and 9.

    python -m gcp.replay_full_pull compare --run-id R

Seven families, each its own rows and its own count: bars, flags, premarket,
triggers, stops, targets and the insight plan. Bars compare at
premarket_as_read.PRICE_TOLERANCE with its per-field rules and no newest-bar
cutoff, so a short or empty pull reports every stored bar it lacks; every
other price compares by lib.strat_levels.price_cents. A missing side is a row
(not_published or not_replayed), never a zero or a skipped line, and the
summary says accurate only when every row is equal.

"Published" is Decision 8's: the latest scheduled or live history row written
before 09:30 ET, never the canonical row (which can be a replay). The report
is written under replay/v1/<R>/compare/<compare_id>/, rows.csv first and
summary.json last, create-only; the newest folder holding summary.json is the
run's report.
"""
from __future__ import annotations

import csv
import io
import json
import logging
from dataclasses import asdict, dataclass
from datetime import date, time as clock
from typing import Any, Optional, Sequence

import pandas as pd

from gcp import database, replay_store
from gcp.fetchers.premarket_as_read import _counts, _price_differs, _volume_differs
from lib import bar_prints
from lib.eastern_time import (
    as_eastern_time, eastern_bounds_utc, intraday_month_window, market_date, sessions_between,
    utc_now,
)
from lib.strat_levels import price_cents

log = logging.getLogger(__name__)

FAMILIES = ('bars', 'flags', 'premarket', 'triggers', 'stops', 'targets', 'insight_plan')
STATUSES = ('equal', 'differs', 'not_published', 'not_replayed', 'no_bars')
_PRICES = ('open', 'high', 'low', 'close')
_LATE_SLOT = clock(9, 20)
_PUBLISHED_BY = clock(9, 30)


@dataclass(frozen=True)
class CompareRow:
    family: str
    ticker: str
    session: date
    item: str
    status: str
    replay: Any = None
    published: Any = None
    cause: Optional[str] = None


def _row(family, ticker, session, item, status, replay=None, published=None, cause=None):
    assert family in FAMILIES and status in STATUSES, (family, status)
    return CompareRow(family, ticker, session, item, status, replay, published, cause)


def _cents(value) -> Optional[int]:
    if value is None or (isinstance(value, float) and value != value):
        return None
    return price_cents(float(value))


def _same_price(a, b) -> bool:
    return _cents(a) == _cents(b)


def cause(replay_value, published_value, filter_only) -> str:
    """Why a premarket value, or a PMK_H / PMK_L trigger, stop or target,
    differs: `rule_change` when the filter-only value of the same read equals
    the published one, `data_revision` when it differs and the replay value
    equals it, else `both` (prices by price_cents)."""
    if _same_price(filter_only, published_value):
        return 'rule_change'
    if _same_price(replay_value, filter_only):
        return 'data_revision'
    return 'both'


def _iso(ts) -> str:
    return pd.Timestamp(ts).tz_convert('UTC').isoformat()


def _session_rows(frame: pd.DataFrame, session: date) -> pd.DataFrame:
    if frame is None or len(frame) == 0:
        return pd.DataFrame({'ts': pd.DatetimeIndex([], tz='UTC'),
                             **{c: pd.Series(dtype='float64') for c in (*_PRICES, 'volume')}})
    out = frame.loc[:, ['ts', *_PRICES, 'volume']].copy()
    out['ts'] = pd.DatetimeIndex(out['ts'])
    if out['ts'].dt.tz is None:
        raise ValueError('bars without a zone: which instant they name cannot be known')
    keep = [market_date(t.to_pydatetime()) == session for t in out['ts']]
    return out.loc[keep].sort_values('ts').reset_index(drop=True)


# -- bars -----------------------------------------------------------------------

def compare_bars(replay: pd.DataFrame, stored: pd.DataFrame,
                 session: date) -> tuple[list[CompareRow], dict]:
    """Every bar of the session on both sides, by its Eastern date, with no
    newest-bar cutoff (pure). One row per bar that differs or is on one side,
    plus one no_bars row for a session with no bar on either side. The dict is
    the session's premarket_as_read._counts, named for the replay (Choice 21)."""
    a, b = _session_rows(replay, session), _session_rows(stored, session)
    raw = _counts(a, b)
    counts = {('replay_bars' if k == 'as_read_bars' else
               'only_replay' if k == 'only_as_read' else k): v for k, v in raw.items()}
    rows: list[CompareRow] = []
    ticker = ''
    if len(a) == 0 and len(b) == 0:
        rows.append(_row('bars', ticker, session, session.isoformat(), 'no_bars'))
        return rows, counts
    ra, rb = a.set_index('ts'), b.set_index('ts')
    for ts in ra.index.union(rb.index).sort_values():
        here, there = ts in ra.index, ts in rb.index
        if here and there:
            fields = [n for n in (*_PRICES, 'volume')
                      if (_volume_differs if n == 'volume' else _price_differs)(ra.at[ts, n], rb.at[ts, n])]
            if fields:
                rows.append(_row('bars', ticker, session, _iso(ts), 'differs',
                                 {n: _plain(ra.at[ts, n]) for n in fields},
                                 {n: _plain(rb.at[ts, n]) for n in fields}))
        elif here:
            rows.append(_row('bars', ticker, session, _iso(ts), 'not_published',
                             _bar(ra, ts), None))
        else:
            rows.append(_row('bars', ticker, session, _iso(ts), 'not_replayed', None, _bar(rb, ts)))
    return rows, counts


def _plain(value):
    if value is None or (isinstance(value, float) and value != value):
        return None
    item = getattr(value, 'item', None)
    return item() if callable(item) else value


def _bar(frame, ts) -> dict:
    return {n: _plain(frame.at[ts, n]) for n in (*_PRICES, 'volume')}


# -- flags ----------------------------------------------------------------------

def _flag_key(flag) -> tuple:
    return (pd.Timestamp(flag['ts']).tz_convert('UTC'), flag['side'])


def compare_flags(replay_flags: Sequence[dict], live_flags: Sequence[dict],
                  live_coverage: Sequence[dict], session: date) -> list[CompareRow]:
    """The session's bar flags on both sides (pure). A flag on one side only
    differs, except a replay flag on a bar the live pass did not judge:
    outside its coverage row's [first_judged_ts, last_judged_ts], or in a
    month with no coverage row, it is not_published (#2077 gap 2)."""
    def in_session(f):
        return market_date(pd.Timestamp(f['ts']).to_pydatetime()) == session

    mine = {_flag_key(f): f for f in replay_flags if in_session(f)}
    theirs = {_flag_key(f): f for f in live_flags if in_session(f)}
    judged = {}
    for c in live_coverage:
        month = pd.Timestamp(c['month']).date()
        judged[(month.year, month.month)] = (c.get('first_judged_ts'), c.get('last_judged_ts'))

    def live_judged(ts) -> bool:
        for (y, m), (first, last) in judged.items():
            start, end = intraday_month_window(y, m)
            if start <= ts.to_pydatetime() < end:
                return (first is not None and last is not None
                        and pd.Timestamp(first) <= ts <= pd.Timestamp(last))
        return False   # no coverage row for the bar's month: the live pass judged none of it

    rows = []
    for key in sorted(set(mine) | set(theirs)):
        ts, side = key
        item = f'{_iso(ts)} {side}'
        a, b = mine.get(key), theirs.get(key)
        if a is not None and b is not None:
            same = (a.get('print_kind') == b.get('print_kind')
                    and not _price_differs(a.get('observed'), b.get('observed')))
            rows.append(_row('flags', '', session, item, 'equal' if same else 'differs',
                             _flag_view(a), _flag_view(b)))
        elif a is not None:
            status = 'differs' if live_judged(ts) else 'not_published'
            rows.append(_row('flags', '', session, item, status, _flag_view(a), None))
        else:
            rows.append(_row('flags', '', session, item, 'differs', None, _flag_view(b)))
    return rows


def _flag_view(flag) -> dict:
    return {k: _plain(flag.get(k)) for k in ('print_kind', 'observed', 'bound', 'judged_with')
            if k in flag}


# -- premarket ------------------------------------------------------------------

def _slot(fetched_at) -> str:
    instant = pd.Timestamp(fetched_at).to_pydatetime()
    return 'late' if as_eastern_time(instant).time() >= _LATE_SLOT else 'early'


def _filter_only(row: dict, side: str):
    params = row.get('pre_filter_params') or {}
    if isinstance(params, str):
        params = json.loads(params)
    confirmed = params.get('confirmed') if isinstance(params, dict) else None
    return (confirmed or {}).get('raw_high' if side == 'high' else 'raw_low')


def compare_premarket(replay_rows: Sequence[dict], published_bases: Sequence[dict],
                      daily_row: Optional[dict], session: date) -> list[CompareRow]:
    """Each read kind's high and low against the published basis of its own
    slot (Choice 11), nightly_0930 against market_data_daily (pure). A
    session with no read on either side is a difference too: one row
    not_replayed and one not_published."""
    ticker = next((r.get('ticker') for r in replay_rows), '') or ''
    by_slot: dict = {}
    for basis in published_bases:
        if basis.get('fetched_at') is None:
            continue
        slot = _slot(basis['fetched_at'])
        if slot not in by_slot or pd.Timestamp(basis['fetched_at']) > pd.Timestamp(by_slot[slot]['fetched_at']):
            by_slot[slot] = basis
    published = {'refresh_0820': by_slot.get('early'), 'refresh_0920': by_slot.get('late'),
                 'nightly_0930': daily_row if daily_row else None}
    mine = {r['read_kind']: r for r in replay_rows}
    if not mine and not any(published.values()):
        return [_row('premarket', ticker, session, 'premarket', status)
                for status in ('not_replayed', 'not_published')]
    rows = []
    for kind in replay_store.READ_KINDS:
        a, b = mine.get(kind), published.get(kind)
        if a is None and b is None:
            continue
        for column, side in (('pre_high', 'high'), ('pre_low', 'low')):
            item = f'{kind} {column}'
            if a is None:
                rows.append(_row('premarket', ticker, session, item, 'not_replayed', None, b.get(column)))
            elif b is None:
                rows.append(_row('premarket', ticker, session, item, 'not_published', a.get(column), None))
            elif _same_price(a.get(column), b.get(column)):
                rows.append(_row('premarket', ticker, session, item, 'equal', a.get(column), b.get(column)))
            else:
                rows.append(_row('premarket', ticker, session, item, 'differs', a.get(column),
                                 b.get(column), cause(a.get(column), b.get(column), _filter_only(a, side))))
    return rows


# -- triggers, stops, targets -------------------------------------------------------

_LEVEL_ITEMS = {
    'triggers': ('calls_trigger', 'puts_trigger'),
    'stops': ('calls_stop', 'puts_stop'),
}
_PMK = {'PMK_H': 'high', 'PMK_L': 'low'}


def _basis(row) -> dict:
    basis = row.get('level_basis')
    if isinstance(basis, str):
        basis = json.loads(basis)
    return basis or {}


def _brief_slot(row) -> str:
    fetched = (_basis(row).get('premarket') or {}).get('fetched_at')
    return _slot(fetched) if fetched else 'early'


def _target_columns(a: dict, b: dict) -> list[str]:
    names = []
    for side in ('calls', 'puts'):
        for kind in ('t', 'plan_t'):
            for n in (1, 2, 3, 4):
                col = f'{side}_{kind}{n}_price'
                if col in a and col in b and (a[col] is not None or b[col] is not None):
                    names.append(col)
    return names


def _compare_named(family, ticker, session, item, a, name_a, name_b, price_a, price_b) -> CompareRow:
    """A level on both sides (Design 7): a different name is level_pick; a
    PMK_H or PMK_L on both sides takes its cause from the filter-only value
    of the replay's read; any other difference is value."""
    view_a, view_b = {'name': name_a, 'price': price_a}, {'name': name_b, 'price': price_b}
    if name_a != name_b:
        return _row(family, ticker, session, item, 'differs', view_a, view_b, 'level_pick')
    if _same_price(price_a, price_b):
        return _row(family, ticker, session, item, 'equal', price_a, price_b)
    if name_a in _PMK:
        premarket = _basis(a).get('premarket') or {}
        filter_only = _filter_only(premarket, _PMK[name_a])
        return _row(family, ticker, session, item, 'differs', price_a, price_b,
                    cause(price_a, price_b, filter_only))
    return _row(family, ticker, session, item, 'differs', price_a, price_b, 'value')


def _compare_level(family, ticker, session, item, a, b) -> CompareRow:
    return _compare_named(family, ticker, session, item, a, a.get(f'{item}_name'),
                          b.get(f'{item}_name'), a.get(f'{item}_price'), b.get(f'{item}_price'))


def _target_name(row: dict, column: str) -> Optional[str]:
    """The level a target column holds, from the row's level_basis: t1..t4
    are the side's gate_targets, plan_t1..plan_t4 its targets (the spaced
    plan), calls the long side and puts the short (lib.strat_levels
    _legacy_trigger_dict and premarket_brief.structured_playbook_columns).
    None when the basis records no such target."""
    side, rest = column.split('_', 1)
    plan = rest.startswith('plan_t')
    k = int(rest[len('plan_t') if plan else len('t'):].split('_')[0])
    levels = ((_basis(row).get('long' if side == 'calls' else 'short') or {})
              .get('targets' if plan else 'gate_targets') or [])
    return levels[k - 1].get('name') if len(levels) >= k else None


def compare_brief(replay_rows: Sequence[dict], published_rows: Sequence[dict],
                  session: date) -> list[CompareRow]:
    """Decision 8's published row against the run's replay history row of the
    same slot (pure): triggers and stops by name and price, targets by every
    t and plan_t column both rows hold (Decision 9), each named from its row's
    level basis and attributed as a trigger is. A session with no brief
    on either side is a difference in each family: one row not_replayed and
    one not_published."""
    rows = []

    def latest(group):
        out = {}
        for r in group:
            slot = _brief_slot(r)
            if slot not in out or str(r.get('written_at', '')) > str(out[slot].get('written_at', '')):
                out[slot] = r
        return out
    mine, theirs = latest(replay_rows), latest(published_rows)
    if not mine and not theirs:
        return [_row(family, '', session, 'brief', status)
                for family in ('triggers', 'stops', 'targets')
                for status in ('not_replayed', 'not_published')]
    for slot in sorted(set(mine) | set(theirs)):
        a, b = mine.get(slot), theirs.get(slot)
        ticker = (a or b).get('ticker', '')
        if a is None or b is None:
            status = 'not_replayed' if a is None else 'not_published'
            for family in ('triggers', 'stops', 'targets'):
                rows.append(_row(family, ticker, session, slot, status,
                                 None if a is None else slot, None if b is None else slot))
            continue
        for family, items in _LEVEL_ITEMS.items():
            for item in items:
                rows.append(_compare_level(family, ticker, session, item, a, b))
        for column in _target_columns(a, b):
            pa, pb = a.get(column), b.get(column)
            name_a, name_b = _target_name(a, column), _target_name(b, column)
            if name_a is None or name_b is None:
                # The names are not recorded on both sides: only the value can differ.
                cause_ = None if _same_price(pa, pb) else 'value'
                rows.append(_row('targets', ticker, session, column,
                                 'equal' if cause_ is None else 'differs', pa, pb, cause_))
            else:
                rows.append(_compare_named('targets', ticker, session, column, a,
                                           name_a, name_b, pa, pb))
    return rows


# -- the insight plan -----------------------------------------------------------------

def _zone(zone):
    if not zone:
        return None
    return (_cents(zone.get('low')), _cents(zone.get('high')))


def _plan_key(plan: dict) -> dict:
    out = {}
    for key, value in plan.items():
        if key == 'rationale':
            continue
        if key == 'entry_zone':
            out[key] = _zone(value)
        elif key in ('stop',):
            out[key] = _cents(value)
        elif key == 'targets':
            out[key] = [_cents(v) for v in (value or [])]
        else:
            out[key] = value
    return out


def compare_insight(replay_reports: Sequence[dict], published_reports: Sequence[dict],
                    session: date) -> list[CompareRow]:
    """The replay report against the published one (pure): direction,
    entry_zone, stop, targets and persona_plans by persona without rationale
    (LLM text is not compared). Each side's report is its latest written
    history row (Decision 8: the latest written before 09:30 ET, which the
    caller has already kept to; the run's latest written row), never the
    latest payload as_of. A session with no report on either side is a
    difference too: one row not_replayed and one not_published."""
    def report_of(r):
        return r.get('report', r) if isinstance(r.get('report', r), dict) else json.loads(r['report'])

    def latest_written(rows):
        if len(rows) < 2:
            return rows[0] if rows else None
        return max(rows, key=lambda r: pd.Timestamp(r['written_at']))

    mine, theirs = latest_written(list(replay_reports)), latest_written(list(published_reports))
    a = report_of(mine) if mine is not None else None
    b = report_of(theirs) if theirs is not None else None
    if a is None and b is None:
        return [_row('insight_plan', '', session, 'report', status)
                for status in ('not_replayed', 'not_published')]
    ticker = (a or b).get('ticker', '')
    if a is None or b is None:
        status = 'not_replayed' if a is None else 'not_published'
        return [_row('insight_plan', ticker, session, 'report', status,
                     None if a is None else a.get('as_of'), None if b is None else b.get('as_of'))]
    rows = []
    checks = (
        ('direction', a.get('direction') == b.get('direction')),
        ('entry_zone', _zone(a.get('entry_zone')) == _zone(b.get('entry_zone'))),
        ('stop', _cents(a.get('stop')) == _cents(b.get('stop'))),
        ('targets', [_cents(v) for v in a.get('targets') or []] == [_cents(v) for v in b.get('targets') or []]),
    )
    for item, same in checks:
        rows.append(_row('insight_plan', ticker, session, item, 'equal' if same else 'differs',
                         a.get(item), b.get(item), None if same else 'value'))
    plans_a = {p['persona']: p for p in a.get('persona_plans') or []}
    plans_b = {p['persona']: p for p in b.get('persona_plans') or []}
    for persona in sorted(set(plans_a) | set(plans_b)):
        pa, pb = plans_a.get(persona), plans_b.get(persona)
        item = f'persona_plans {persona}'
        if pa is None or pb is None:
            rows.append(_row('insight_plan', ticker, session, item,
                             'not_replayed' if pa is None else 'not_published', pa, pb))
        else:
            same = _plan_key(pa) == _plan_key(pb)
            rows.append(_row('insight_plan', ticker, session, item, 'equal' if same else 'differs',
                             _plan_key(pa), _plan_key(pb), None if same else 'value'))
    return rows


# -- the summary ------------------------------------------------------------------------

def summarize(rows: Sequence[CompareRow], bar_counts: Sequence[dict]) -> dict:
    """Per family the count of rows not equal, the bars family also the sum
    of each _counts key over `bar_counts`; accurate only when every row is
    equal."""
    families = {f: {'not_equal': 0, **{s: 0 for s in STATUSES}} for f in FAMILIES}
    for r in rows:
        families[r.family][r.status] += 1
        if r.status != 'equal':
            families[r.family]['not_equal'] += 1
    totals: dict = {}
    for counts in bar_counts:
        for k, v in counts.items():
            if isinstance(v, int):
                totals[k] = totals.get(k, 0) + v
    families['bars'].update(totals)
    return {'families': families, 'rows': len(rows),
            'accurate': all(r.status == 'equal' for r in rows)}


# -- compare(run_id) ---------------------------------------------------------------------

RUN_SQL = ("SELECT tickers, first_session, last_session, status FROM replay.runs "
           "WHERE replay_run_id = :r")
REPLAY_BARS_SQL = (
    "SELECT ts, open, high, low, close, volume FROM replay.intraday_bars "
    "WHERE replay_run_id = :r AND ticker = :t AND interval = '1min' AND ts >= :start AND ts < :end")
LIVE_BARS_SQL = (
    "SELECT ts, open, high, low, close, volume FROM market_data_intraday "
    "WHERE ticker = :t AND interval = '1min' AND ts >= :start AND ts < :end")
REPLAY_FLAGS_SQL = (
    "SELECT ts, side, print_kind, observed, bound, judged_with FROM replay.intraday_bar_flags "
    "WHERE replay_run_id = :r AND ticker = :t AND interval = '1min' AND rule_version = :v "
    "AND ts >= :start AND ts < :end")
LIVE_FLAGS_SQL = (
    "SELECT ts, side, print_kind, observed, bound FROM intraday_bar_flags "
    "WHERE ticker = :t AND interval = '1min' AND rule_version = :v AND ts >= :start AND ts < :end")
LIVE_COVERAGE_SQL = (
    "SELECT month, first_judged_ts, last_judged_ts FROM intraday_bar_flag_coverage "
    "WHERE ticker = :t AND interval = '1min' AND rule_version = :v "
    "AND month >= :first AND month <= :last")
REPLAY_PREMARKET_SQL = (
    "SELECT ticker, date, read_kind, status, pre_high, pre_low, pre_filter_params "
    "FROM replay.premarket WHERE replay_run_id = :r")
PUBLISHED_SQL = (
    "SELECT ticker, analysis_date, run_kind, written_at, level_basis, "
    "calls_trigger_name, calls_trigger_price, puts_trigger_name, puts_trigger_price, "
    "calls_stop_name, calls_stop_price, puts_stop_name, puts_stop_price, "
    "calls_t1_price, calls_t2_price, calls_t3_price, puts_t1_price, puts_t2_price, puts_t3_price, "
    "calls_plan_t1_price, calls_plan_t2_price, calls_plan_t3_price, "
    "puts_plan_t1_price, puts_plan_t2_price, puts_plan_t3_price "
    "FROM premarket_analysis_history WHERE ticker = ANY(:tickers) "
    "AND analysis_date >= :first AND analysis_date <= :last AND run_kind IN ('scheduled', 'live')")
REPLAY_BRIEF_SQL = PUBLISHED_SQL.replace(
    "FROM premarket_analysis_history WHERE ticker = ANY(:tickers) "
    "AND analysis_date >= :first AND analysis_date <= :last AND run_kind IN ('scheduled', 'live')",
    "FROM replay.premarket_analysis_history WHERE replay_run_id = :r")
DAILY_SQL = ("SELECT ticker, date, pre_high, pre_low FROM market_data_daily "
             "WHERE ticker = ANY(:tickers) AND date >= :first AND date <= :last")
REPLAY_INSIGHT_SQL = ("SELECT ticker, as_of, written_at, report FROM replay.insight_reports_history "
                      "WHERE replay_run_id = :r")
PUBLISHED_INSIGHT_SQL = (
    "SELECT ticker, as_of, written_at, report FROM insight_reports_history "
    "WHERE ticker = ANY(:tickers) AND as_of >= :start AND as_of < :end AND run_kind = 'scheduled'")
RUN_COMPARED_SQL = ("UPDATE replay.runs SET status = 'compared', updated_at = NOW() "
                    "WHERE replay_run_id = :r")


def _compare_id() -> str:
    return utc_now().strftime('%Y%m%dT%H%M%SZ')


def _records(frame: pd.DataFrame) -> list[dict]:
    return [] if frame is None or frame.empty else frame.to_dict('records')


def _before_publication(row: dict, session: date, column: str) -> bool:
    cutoff = eastern_bounds_utc(session, _PUBLISHED_BY, _PUBLISHED_BY)[0]
    return pd.Timestamp(row[column]).to_pydatetime() < cutoff


def _rows_csv(rows: Sequence[CompareRow]) -> bytes:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(CompareRow.__dataclass_fields__))
    writer.writeheader()
    for r in rows:
        d = asdict(r)
        d['session'] = r.session.isoformat()
        for k in ('replay', 'published'):
            d[k] = json.dumps(d[k], default=str)
        writer.writerow(d)
    return buf.getvalue().encode()


def compare(run_id: str) -> int:
    """Compare the run with what was published and write the report.

    Two strict reads a family and ticker-month for the bars and the flags
    (the replay side and the published side), one coverage read a ticker,
    and one read a side for the premarket, brief and insight families over
    the run. Prints the summary, writes rows.csv and then summary.json under
    replay/v1/<R>/compare/<compare_id>/, and sets replay.runs status compared
    only after both are written. Exit 0, or 1 when the report could not be
    written (the status is left as it was)."""
    from gcp.replay_full_pull import target_months  # noqa: PLC0415

    with replay_store.run_context(run_id):
        compare_id = _compare_id()
        run = database.query_to_dataframe_strict(RUN_SQL, {'r': run_id})
        if run.empty:
            log.error('compare refused: no run %s in replay.runs', run_id)
            return 1
        run = run.iloc[0].to_dict()
        tickers = [str(t) for t in run['tickers']]
        first = pd.Timestamp(run['first_session']).date()
        last = pd.Timestamp(run['last_session']).date()
        sessions = sessions_between(first, last)
        if not sessions:
            log.error('compare refused: run %s (%s to %s) holds no exchange session',
                      run_id, first, last)
            return 1
        months = target_months(first, last)
        bucket = replay_store.replay_bucket()
        rows: list[CompareRow] = []
        bar_counts: list[dict] = []

        span = {'tickers': tickers, 'first': first, 'last': last}
        replay_premarket = _records(database.query_to_dataframe_strict(REPLAY_PREMARKET_SQL, {'r': run_id}))
        published = _records(database.query_to_dataframe_strict(PUBLISHED_SQL, span))
        replay_brief = _records(database.query_to_dataframe_strict(REPLAY_BRIEF_SQL, {'r': run_id}))
        daily = _records(database.query_to_dataframe_strict(DAILY_SQL, span))
        replay_insight = _records(database.query_to_dataframe_strict(REPLAY_INSIGHT_SQL, {'r': run_id}))
        window_start = eastern_bounds_utc(first, clock(0), clock(0))[0]
        window_end = eastern_bounds_utc(last, clock(23, 59, 59), clock(23, 59, 59))[0]
        published_insight = _records(database.query_to_dataframe_strict(
            PUBLISHED_INSIGHT_SQL, {'tickers': tickers, 'start': window_start, 'end': window_end}))

        for ticker in tickers:
            coverage = _records(database.query_to_dataframe_strict(LIVE_COVERAGE_SQL, {
                't': ticker, 'v': bar_prints.RULE_VERSION,
                'first': date(*months[0], 1), 'last': date(*months[-1], 1)}))
            for month in months:
                start, end = intraday_month_window(*month)
                window = {'t': ticker, 'start': start, 'end': end}
                replay_bars = database.query_to_dataframe_strict(REPLAY_BARS_SQL, {**window, 'r': run_id})
                live_bars = database.query_to_dataframe_strict(LIVE_BARS_SQL, window)
                replay_flags = _records(database.query_to_dataframe_strict(
                    REPLAY_FLAGS_SQL, {**window, 'r': run_id, 'v': bar_prints.RULE_VERSION}))
                live_flags = _records(database.query_to_dataframe_strict(
                    LIVE_FLAGS_SQL, {**window, 'v': bar_prints.RULE_VERSION}))
                for session in (s for s in sessions if (s.year, s.month) == month):
                    bar_rows, counts = compare_bars(replay_bars, live_bars, session)
                    rows.extend(_with_ticker(bar_rows, ticker))
                    bar_counts.append(counts)
                    rows.extend(_with_ticker(compare_flags(replay_flags, live_flags, coverage, session),
                                             ticker))
            for session in sessions:
                mine = [r for r in replay_premarket if r['ticker'] == ticker
                        and pd.Timestamp(r['date']).date() == session]
                theirs = [r for r in published if r['ticker'] == ticker
                          and pd.Timestamp(r['analysis_date']).date() == session
                          and _before_publication(r, session, 'written_at')]
                bases = [(_basis(r).get('premarket') or {}) for r in theirs]
                day = next((r for r in daily if r['ticker'] == ticker
                            and pd.Timestamp(r['date']).date() == session), None)
                rows.extend(_with_ticker(compare_premarket(mine, bases, day, session), ticker))
                brief = [r for r in replay_brief if r['ticker'] == ticker
                         and pd.Timestamp(r['analysis_date']).date() == session]
                rows.extend(_with_ticker(compare_brief(brief, theirs, session), ticker))
                ins_mine = [r for r in replay_insight if r['ticker'] == ticker
                            and market_date(pd.Timestamp(r['as_of']).to_pydatetime()) == session]
                ins_theirs = [r for r in published_insight if r['ticker'] == ticker
                              and market_date(pd.Timestamp(r['as_of']).to_pydatetime()) == session
                              and _before_publication(r, session, 'written_at')]
                rows.extend(_with_ticker(compare_insight(ins_mine, ins_theirs, session), ticker))

        summary = summarize(rows, bar_counts)
        summary.update({'replay_run_id': run_id, 'compare_id': compare_id,
                        'sessions': [s.isoformat() for s in sessions], 'tickers': tickers})
        print(json.dumps(summary, indent=2, default=str))
        folder = f'{replay_store.OBJECT_PREFIX}/{run_id}/compare/{compare_id}'
        try:
            bucket.write(f'{folder}/rows.csv', _rows_csv(rows))
            bucket.write(f'{folder}/summary.json',
                         json.dumps(summary, indent=2, sort_keys=True, default=str).encode())
        except (replay_store.ReplayWriteRefused, replay_store.ReplayConfigError):
            raise
        except Exception as exc:  # noqa: BLE001 the report is not written; the run exits 1
            log.error('compare run=%s: the report under %s was not written: %s: %s',
                      run_id, folder, type(exc).__name__, exc)
            return 1
        database.execute_sql(RUN_COMPARED_SQL, {'r': run_id})
        log.info('compare run=%s accurate=%s rows=%d report=%s', run_id, summary['accurate'],
                 len(rows), folder)
        return 0


def _with_ticker(rows: Sequence[CompareRow], ticker: str) -> list[CompareRow]:
    return [r if r.ticker else CompareRow(r.family, ticker, r.session, r.item, r.status,
                                           r.replay, r.published, r.cause) for r in rows]
