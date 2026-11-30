"""Reconcile a maps ledger with the level study record's census, ticker-day
by ticker-day (FEAT-STRAT-001, the maps spec's done_when item 8).

    python -m scripts.analysis.level_study.reconcile_census \\
        --ledger <dir>/maps-IWM.jsonl --census <scratch>/census-IWM.jsonl \\
        [--tolerance 0.005] [--limit 40]

Both files hold one JSON line per ticker-day with `day` and
`sides[CALL|PUT]{trigger, stop, targets[{price}]}` (the census's targets are
the spaced targets; the ledger's `targets` are too). A ticker-day differs when
its trigger, stop or first spaced target on either side is present in one file
and absent in the other, or present in both and apart by more than the
tolerance. Days present in one file only are counted and listed separately.
Prints the counts and the list (the first `--limit` differing days, all with
--limit 0) and exits 0: a report, not a gate. Compares values only; computes
none.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Dict, List, Optional

SIDES = ('CALL', 'PUT')
FIELDS = ('trigger', 'stop', 'first_target')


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
    return {
        'ledger_days': len(ledger), 'census_days': len(census), 'days_in_both': len(both),
        'ledger_only': sorted(set(ledger) - set(census)), 'census_only': sorted(set(census) - set(ledger)),
        'ledger_published_sides': published_sides(ledger),
        'census_published_sides': published_sides(census),
        'differing_days': len(differing), 'differing': differing,
    }


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog='python -m scripts.analysis.level_study.reconcile_census')
    p.add_argument('--ledger', required=True)
    p.add_argument('--census', required=True)
    p.add_argument('--tolerance', type=float, default=0.005)
    p.add_argument('--limit', type=int, default=40, help='differing days to list; 0 lists all')
    p.add_argument('--json', default=None, help='also write the full result here')
    args = p.parse_args(argv)
    result = reconcile(read_jsonl(args.ledger), read_jsonl(args.census), args.tolerance)
    print(f"ledger {args.ledger}: {result['ledger_days']} days, {result['ledger_published_sides']} sides with a trigger")
    print(f"census {args.census}: {result['census_days']} days, {result['census_published_sides']} sides with a trigger")
    print(f"days in both: {result['days_in_both']}; ledger only: {len(result['ledger_only'])}; "
          f"census only: {len(result['census_only'])}")
    print(f"ticker-days whose trigger, stop or first spaced target differs by more than "
          f"{args.tolerance}: {result['differing_days']}")
    shown = result['differing'] if args.limit == 0 else result['differing'][:args.limit]
    for d in shown:
        fields = '; '.join(f"{f['side']} {f['field']}: ledger {f['ledger']} census {f['census']}" for f in d['fields'])
        print(f"  {d['day']} [{d['ledger_status']}/{d['ledger_premarket_status']}] {fields}")
    if result['ledger_only']:
        print(f"ledger only (first 20): {result['ledger_only'][:20]}")
    if result['census_only']:
        print(f"census only (first 20): {result['census_only'][:20]}")
    if args.json:
        Path(args.json).write_text(json.dumps(result, indent=1) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
