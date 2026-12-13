"""The 15 minute any-level Strat entry on the forward window, under the hit plans. No verdict.

    python3 docs/superpowers/spikes/2026-12-13-t1-reach/forward_strat.py <forward.sh work dir> [first session]

Reads the maps and bars a ``forward.sh`` run wrote. The entries are the third
round's family L on 15 minute bars (``sim3.strat_rows`` through
``trades.run_side``); the exits are this study's plans.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3]))
sys.path.insert(0, str(HERE.parent / "2026-12-13-next-round"))
sys.path.insert(0, str(HERE))

from lib import playbook_rules as rules  # noqa: E402
from scripts.analysis.level_study import trades  # noqa: E402
import hits  # noqa: E402
import sim3  # noqa: E402

RUNS = {"L-15-all-any": "any pattern", "L-15-tfc-any": "any pattern, 15/60 continuity",
        "L-15-all-2-2": "2-2 reversal", "L-15-tfc-2-2": "2-2 reversal, 15/60 continuity"}


def main() -> int:
    work = Path(sys.argv[1])
    first = sys.argv[2] if len(sys.argv) > 2 else "2026-11-19"
    sim3.register()
    rows = []
    for symbol in ("IWM", "QQQ", "SPY"):
        days = trades.read_maps(work / "maps" / f"maps-{symbol}.jsonl")[symbol]
        tradable = sorted(d for d in days if d >= first and trades.map_status(days[d]) == trades.MAP_OK)
        months = sorted({d[:7] for d in tradable})
        sessions = trades.sessions_by_day(trades.read_symbol_bars(str(work / "bars"), symbol, months=months),
                                          tradable)
        for day in tradable:
            if day not in sessions:
                continue
            touched, flagged = trades.touch_columns(sessions[day], sim3.TOUCH)
            bars = rules.SideBars.from_frame(touched)
            found: list[dict] = []
            sim3.strat_rows(bars, days[day], flagged, found.append, lambda run, why: None)
            for row in found:
                if row["run"] not in RUNS:
                    continue
                sign = rules.direction_sign(row["side"])
                fill_bar = int(np.searchsorted(bars.minute, int(row["entry_min"])))
                ladder = [float(row[c]) for c in ("T1", "T2", "T3")
                          if row[c] is not None and math.isfinite(float(row[c])) and sign * (row[c] - row["fill"]) > 0]
                got = hits.plans(bars, row["side"], fill_bar, float(row["fill"]), float(row["stop"]), ladder)
                rows.append({"run": row["run"], "day": day, "unseen": day > "2026-12-07",
                             "ratchet": row["ratchet_r"], "risk_atr": row["risk_atr"], **got})
    frame = pd.DataFrame(rows)
    sessions_all = frame["day"].nunique()
    print(f"Sessions with a trade: {sessions_all}, {frame['day'].min()} to {frame['day'].max()}. "
          "Sum of R; no costs. No verdict.\n")
    print("| Entry | Sessions | Trades | T1 reach | Ratchet R | H1 R | H2 R | H2b R | H2 in ATR |")
    print("|---|---|---|---|---|---|---|---|---|")
    for run, label in RUNS.items():
        for name, part in (("all", frame[frame["run"] == run]),
                           ("after 2026-12-07", frame[(frame["run"] == run) & frame["unseen"]])):
            print(f"| {label} | {name} | {len(part)} | {part['reach'].mean():.0%} | {part['ratchet'].sum():+.2f} "
                  f"| {part['h1'].sum():+.2f} | {part['h2'].sum():+.2f} | {part['h2b'].sum():+.2f} "
                  f"| {(part['h2'] * part['risk_atr']).sum():+.3f} |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
