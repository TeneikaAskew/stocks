"""Reconcile a maps ledger with the level study record's census, ticker-day
by ticker-day, and count what the maps spec's done_when item 8 reports
(FEAT-STRAT-001).

    python -m scripts.analysis.level_study.reconcile_census \\
        --ledger <dir>/maps-IWM.jsonl --census <scratch>/census-IWM.jsonl \\
        [--ladder <scratch>/ladder-IWM.jsonl] [--run-log <the maps run's stderr>] \\
        [--tolerance 0.005] [--limit 40] [--json <file>]

Both files hold one JSON line per ticker-day with `day` and
`sides[CALL|PUT]{trigger, stop, targets[{price}]}` (the census's targets are
the spaced targets; the ledger's `targets` are too). A ticker-day differs when
its trigger, stop or first spaced target on either side is present in one file
and absent in the other, or present in both and apart by more than the
tolerance. Days present in one file only are counted and listed separately;
the ledger's are grouped by the reason their own lines give (status,
bars.status, prior_session.bars_status).

The counts, each printed with what it counts:
- the run's wall-clock, from the maps run's stderr (--run-log): the manifest
  holds no clock, so a rerun is byte-identical; the commit the manifest
  beside the ledger names;
- sides with a trigger in the ledger, over every line (one per NYSE session
  of the run) and over the days the census also holds; in the census; and in
  the record's ladder dump (--ladder), whose lines are sides, one per side of
  each day it holds, with a trigger or without.
A sentence follows each count that differs from the census's.

Prints the list (the first `--limit` differing days, all with --limit 0) and
exits 0: a report, not a gate. Compares and counts values; computes none.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional

SIDES = ('CALL', 'PUT')
FIELDS = ('trigger', 'stop', 'first_target')
_TICKER_LINE = re.compile(r'^(?P<ticker>[A-Z.]+): \d+ lines, .*, (?P<seconds>\d+(?:\.\d+)?) s$')
_RUN_LINE = re.compile(r'^wrote .+ in (?P<seconds>\d+(?:\.\d+)?) s$')


def read_jsonl(path) -> Dict[str, dict]:
    rows: Dict[str, dict] = {}
    with Path(path).open(encoding='utf-8') as handle:
        for line in handle:
            if line.strip():
                rec = json.loads(line)
                rows[rec['day']] = rec
    return rows


def side_value(rec: dict, side: str, what: str) -> Optional[float]:
    sides = rec.get('sides')
    if not sides or side not in sides:
        return None
    s = sides[side]
    if what == 'first_target':
        targets = s.get('targets') or []
        return float(targets[0]['price']) if targets else None
    v = s.get(what)
    return float(v) if v is not None else None


def same(a: Optional[float], b: Optional[float], tolerance: float) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return math.isclose(a, b, abs_tol=tolerance, rel_tol=0.0)


def published_sides(rows: Dict[str, dict]) -> int:
    return len([1 for rec in rows.values() for side in SIDES if side_value(rec, side, 'trigger') is not None])


def ladder_counts(path) -> dict:
    """The record's ladder dump: its lines (one per side of each day it
    holds), its days, and the lines whose side has a trigger."""
    lines, days, armed = [], set(), []
    with Path(path).open(encoding='utf-8') as handle:
        for text in handle:
            if text.strip():
                rec = json.loads(text)
                lines.append(rec['side'])
                days.add(rec['day'])
                if rec.get('trigger') is not None:
                    armed.append(rec['side'])
    return {'lines': len(lines), 'days': len(days), 'published_sides': len(armed)}


def ledger_only_groups(ledger: Dict[str, dict], days: List[str]) -> List[dict]:
    """The ledger days the census lacks, grouped by the reason their lines
    give: (status, bars.status, prior_session.bars_status)."""
    groups: Dict[tuple, List[str]] = {}
    for day in days:
        rec = ledger[day]
        key = (rec.get('status'), (rec.get('bars') or {}).get('status'),
               (rec.get('prior_session') or {}).get('bars_status'))
        groups.setdefault(key, []).append(day)
    return [{'status': k[0], 'bars_status': k[1], 'prior_bars_status': k[2], 'days': v,
             'published_sides': published_sides({d: ledger[d] for d in v})}
            for k, v in sorted(groups.items(), key=lambda kv: (-len(kv[1]), str(kv[0])))]


def group_kind(group: dict) -> str:
    """stale_daily (the builder's verdict on a missing prior daily bar),
    bars_not_kept (the session's own bars were dropped, the map built with
    no premarket snapshot), or other."""
    if group['status'] == 'stale_daily':
        return 'stale_daily'
    if group['status'] == 'ok' and group['bars_status'] not in (None, 'ok'):
        return 'bars_not_kept'
    return 'other'


def group_reason(group: dict) -> str:
    """What a ledger-only group's lines say, in a sentence."""
    kind = group_kind(group)
    if kind == 'stale_daily':
        own = ('' if group['bars_status'] in (None, 'ok')
               else f"; the session's own bars were not kept either ({group['bars_status']})")
        return (f"stale_daily: the prior session's daily bar is missing (its bars: "
                f"{group['prior_bars_status']}), so the builder publishes no level{own}; the census skipped "
                f"these days because the prior session was not in its daily frame")
    if kind == 'bars_not_kept':
        return (f"the session's own bars were not kept ({group['bars_status']}), so there is no 09:25 "
                f"premarket snapshot and the line holds the builder's no-snapshot map (reference: the "
                f"prior close); the census skipped these days because they had no premarket bars")
    return f"status {group['status']}, bars {group['bars_status']}, prior session's bars {group['prior_bars_status']}"


def run_wall_clock(path, ticker: Optional[str]) -> dict:
    """The maps run's own timings from its stderr: the ticker's line and the
    whole run's."""
    out = {'ticker': ticker, 'ticker_seconds': None, 'run_seconds': None}
    for text in Path(path).read_text(encoding='utf-8').splitlines():
        m = _TICKER_LINE.match(text.strip())
        if m and m.group('ticker') == ticker:
            out['ticker_seconds'] = float(m.group('seconds'))
        m = _RUN_LINE.match(text.strip())
        if m:
            out['run_seconds'] = float(m.group('seconds'))
    return out


def ledger_commit(ledger_path) -> Optional[dict]:
    manifest = Path(ledger_path).parent / 'manifest.json'
    if not manifest.exists():
        return None
    data = json.loads(manifest.read_text(encoding='utf-8'))
    return {'git_commit': data.get('git_commit'), 'git_tracked_changes': data.get('git_tracked_changes')}


def reconcile(ledger: Dict[str, dict], census: Dict[str, dict], tolerance: float) -> dict:
    both = sorted(set(ledger) & set(census))
    differing: List[dict] = []
    for day in both:
        fields = []
        for side in SIDES:
            for what in FIELDS:
                mine, theirs = side_value(ledger[day], side, what), side_value(census[day], side, what)
                if not same(mine, theirs, tolerance):
                    fields.append({'side': side, 'field': what, 'ledger': mine, 'census': theirs})
        if fields:
            differing.append({'day': day, 'fields': fields, 'ledger_status': ledger[day].get('status'),
                              'ledger_premarket_status': ledger[day].get('premarket_status')})
    ledger_only = sorted(set(ledger) - set(census))
    groups = ledger_only_groups(ledger, ledger_only)
    by_kind: Dict[str, List[str]] = {}
    for group in groups:
        by_kind.setdefault(group_kind(group), []).extend(group['days'])
    return {
        'ledger_days': len(ledger), 'census_days': len(census), 'days_in_both': len(both),
        'ledger_first_day': min(ledger) if ledger else None, 'ledger_last_day': max(ledger) if ledger else None,
        'ledger_only': ledger_only, 'census_only': sorted(set(census) - set(ledger)),
        'ledger_only_groups': groups,
        'ledger_only_kinds': {k: {'days': len(v), 'published_sides': published_sides({d: ledger[d] for d in v})}
                              for k, v in sorted(by_kind.items())},
        'ledger_published_sides': published_sides(ledger),
        'ledger_published_sides_in_both': published_sides({d: ledger[d] for d in both}),
        'census_published_sides': published_sides(census),
        'differing_days': len(differing), 'differing': differing,
    }


def count_sentences(result: dict) -> List[str]:
    """One sentence per count that differs from the census's, saying what
    each counts."""
    out = []
    census = result['census_published_sides']
    if result['ledger_published_sides'] != census:
        out.append(
            f"ledger {result['ledger_published_sides']} against census {census}: the ledger counts the sides "
            f"with a trigger on every NYSE session from {result['ledger_first_day']} to "
            f"{result['ledger_last_day']} ({result['ledger_days']} lines, one per session); the census counts "
            f"them on the days the record's loop wrote ({result['census_days']}). On the "
            f"{result['days_in_both']} days in both "
            f"the ledger has {result['ledger_published_sides_in_both']}; the others are on the ledger-only "
            f"days grouped above.")
    if result['ledger_published_sides_in_both'] != census:
        out.append(
            f"on the days in both the ledger has {result['ledger_published_sides_in_both']} and the census "
            f"{census}: a trigger present in one and absent in the other, listed among the differing days.")
    ladder = result.get('ladder')
    if ladder is not None and ladder['lines'] != census:
        tail = 'equal to the census' if ladder['published_sides'] == census else f"the census has {census}"
        out.append(
            f"ladder dump {ladder['lines']} against census {census}: the dump's {ladder['lines']} are its lines, "
            f"one per side (CALL and PUT) of each of its {ladder['days']} days, with a trigger or without; "
            f"{ladder['published_sides']} of them have a trigger, {tail}.")
    return out


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog='python -m scripts.analysis.level_study.reconcile_census')
    p.add_argument('--ledger', required=True)
    p.add_argument('--census', required=True)
    p.add_argument('--ladder', default=None, help="the record's ladder dump for the same ticker (ladder-<T>.jsonl)")
    p.add_argument('--run-log', default=None, help="the maps run's stderr, for its wall-clock")
    p.add_argument('--tolerance', type=float, default=0.005)
    p.add_argument('--limit', type=int, default=40, help='differing days to list; 0 lists all')
    p.add_argument('--json', default=None, help='also write the full result here')
    args = p.parse_args(argv)
    ledger = read_jsonl(args.ledger)
    result = reconcile(ledger, read_jsonl(args.census), args.tolerance)
    ticker = next((rec.get('symbol') for rec in ledger.values()), None)
    result['ledger_commit'] = ledger_commit(args.ledger)
    result['wall_clock'] = run_wall_clock(args.run_log, ticker) if args.run_log else None
    result['ladder'] = ladder_counts(args.ladder) if args.ladder else None

    commit = result['ledger_commit']
    if commit is not None:
        print(f"ledger written at commit {commit['git_commit']} (tracked changes: {commit['git_tracked_changes']})")
    clock = result['wall_clock']
    if clock is None:
        print("wall-clock: not given; the manifest holds no clock (reruns are byte-identical): pass --run-log")
    else:
        total = (f"a {clock['run_seconds']} s run" if clock['run_seconds'] is not None
                 else "a run whose total is not in the log (still running, or stopped)")
        print(f"wall-clock: {ticker} took {clock['ticker_seconds']} s of {total} (the maps run's own stderr)")
    print(f"ledger {args.ledger}: {result['ledger_days']} days, {result['ledger_published_sides']} sides with "
          f"a trigger; {result['ledger_published_sides_in_both']} on the days the census also holds")
    print(f"census {args.census}: {result['census_days']} days, {result['census_published_sides']} sides with a trigger")
    if result['ladder'] is not None:
        print(f"ladder {args.ladder}: {result['ladder']['lines']} lines over {result['ladder']['days']} days, "
              f"{result['ladder']['published_sides']} with a trigger")
    print(f"days in both: {result['days_in_both']}; ledger only: {len(result['ledger_only'])}; "
          f"census only: {len(result['census_only'])}")
    for kind, total in result['ledger_only_kinds'].items():
        print(f"  ledger only, {kind}: {total['days']} days, {total['published_sides']} sides with a trigger")
    for group in result['ledger_only_groups']:
        print(f"  ledger only, {len(group['days'])} days ({group['published_sides']} sides with a trigger, "
              f"first {', '.join(group['days'][:3])}): {group_reason(group)}")
    for sentence in count_sentences(result):
        print(f"  {sentence}")
    print(f"ticker-days whose trigger, stop or first spaced target differs by more than "
          f"{args.tolerance}: {result['differing_days']}")
    shown = result['differing'] if args.limit == 0 else result['differing'][:args.limit]
    for d in shown:
        fields = '; '.join(f"{f['side']} {f['field']}: ledger {f['ledger']} census {f['census']}" for f in d['fields'])
        print(f"  {d['day']} [{d['ledger_status']}/{d['ledger_premarket_status']}] {fields}")
    if result['census_only']:
        print(f"census only (first 20): {result['census_only'][:20]}")
    if args.json:
        Path(args.json).write_text(json.dumps(result, indent=1) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
