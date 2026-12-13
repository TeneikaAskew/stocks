"""The baseline with another confirming group size (prereg.md, experiment 6).

Runs the repository's trades command (``trades.run``) with production's
choices and ``lib.playbook_rules.PARAMS['group_bars']`` set to each size.
Nothing else is changed: the fill is the next bar's open, the cutoff 11:30.

    python3 docs/superpowers/spikes/2026-12-13-untested-pathways/intervals.py \
        --maps <maps dir> --bars-dir <bars dir> --out <out dir>
"""
from __future__ import annotations

import argparse
import sys
from multiprocessing import Pool
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO))

from lib import playbook_rules as rules  # noqa: E402
from scripts.analysis.level_study import trades  # noqa: E402

SIZES = (1, 2, 3, 5, 10, 15)   # 5 is production's and must reproduce the baseline ledger


def run_size(args: tuple) -> str:
    size, maps_path, bars_dir, out_dir = args
    rules.PARAMS["group_bars"] = size
    choices = {"entry": rules.ENTRY_CONFIRMED_CLOSE, "filter": rules.FILTER_DAY_TYPE,
               "stop": rules.STOP_STRUCTURAL,
               "exits": [rules.EXIT_T1_OR_LOSS, rules.EXIT_RATCHET, rules.EXIT_HOLD]}
    ledger = trades.run(Path(maps_path), Path(bars_dir), choices, "touch-extremes-v1",
                        Path(out_dir) / f"group-{size}", argv=sys.argv, log=lambda *_: None)
    return f"group {size}: {int(ledger['traded'].sum())} traded of {len(ledger)} rows"


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--maps", required=True)
    p.add_argument("--bars-dir", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    jobs = [(s, a.maps, a.bars_dir, a.out) for s in SIZES]
    with Pool(3) as pool:
        for line in pool.imap_unordered(run_size, jobs):
            print(line, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
