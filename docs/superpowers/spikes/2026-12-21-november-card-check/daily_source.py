"""How much the daily-bar source changes the study's cards and trades (the cause found in the November check).

    python3 docs/superpowers/spikes/2026-12-21-november-card-check/daily_source.py --study <study maps dir> \
        --production-daily <dir holding w-daily-<T>/maps-<T>.jsonl> --bars-dir <bars> --start 2025-07-01 --end 2026-12-07
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import november as nov  # noqa: E402
from november import rules, sim3, trades  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser()
    for name in ("study", "production-daily", "bars-dir", "start", "end"):
        p.add_argument(f"--{name}", required=True)
    a = p.parse_args()
    sim3.register()
    rows, sides = [], []
    for symbol in nov.SYMBOLS:
        maps = {"study": trades.read_maps(Path(a.study) / f"maps-{symbol}.jsonl")[symbol],
                "official": trades.read_maps(Path(a.production_daily) / f"w-daily-{symbol}" / f"maps-{symbol}.jsonl")[symbol]}
        days = sorted(d for d in maps["official"] if a.start <= d <= a.end and d in maps["study"]
                      and all(trades.map_status(m[d]) == trades.MAP_OK for m in maps.values()))
        sessions = trades.sessions_by_day(trades.read_symbol_bars(a.bars_dir, symbol, months=sorted({d[:7] for d in days})), days)
        for day in days:
            if day not in sessions:
                continue
            touched, flagged = trades.touch_columns(sessions[day], sim3.TOUCH)
            bars = rules.SideBars.from_frame(touched)
            atr = float(maps["study"][day]["atr"])
            for side in trades.SIDES:
                x, y = nov.card_prices(maps["study"][day], side), nov.card_prices(maps["official"][day], side)
                row = {"symbol": symbol, "day": day, "side": side,
                       "prior_close_gap": abs(float(maps["study"][day]["prior_close"]) - float(maps["official"][day]["prior_close"]))}
                for f in ("trigger", "stop", "T1"):
                    both = x[f] is not None and y[f] is not None
                    row[f"{f}_same"] = int(nov.cents(x[f]) == nov.cents(y[f]))
                    row[f"{f}_gap_atr"] = abs(float(x[f]) - float(y[f])) / atr if both else np.nan
                sides.append(row)
                for card, m in maps.items():
                    got = nov.production(bars, side, m[day], flagged)
                    if got is not None:
                        rows.append({"card": card, "symbol": symbol, "day": day, "side": side, **got})
    s, t = pd.DataFrame(sides), pd.DataFrame(rows)
    out = [f"# The study's cards against cards built on the official daily bars, {a.start} to {a.end}\n\n"
           f"{s['day'].nunique()} sessions, {len(s)} sides. Same command, same bars, same 09:25 cutoff; only the daily bars differ "
           "(derived from the last regular-session minute bar in the study, `market_data_daily` here).\n\n"]
    out.append(nov.md(pd.DataFrame([{
        "field": f, "same to the cent": f"{100 * s[f'{f}_same'].mean():.1f}%",
        "differs by more than 0.05 ATR": int((s[f"{f}_gap_atr"] > 0.05).sum()),
        "by more than 0.15 ATR": int((s[f"{f}_gap_atr"] > 0.15).sum()),
        "by more than 0.50 ATR": int((s[f"{f}_gap_atr"] > 0.50).sum())} for f in ("trigger", "stop", "T1")])))
    out.append(f"\nPrior close: differs by more than a cent on {100 * (s['prior_close_gap'] > 0.0101).mean():.0f}% of ticker-days; median gap "
               f"{s['prior_close_gap'].median():.2f}, 95th percentile {s['prior_close_gap'].quantile(0.95):.2f}.\n")
    out.append("\n## Production's trades on each set of cards\n\n" + nov.md(nov.totals(t, "r", ["hit1", "hit2", "hit3"])))
    both = t.pivot_table(index=nov.KEY, columns="card", values="r")
    out.append(f"\nTrades on both sets: {int(both.notna().all(axis=1).sum())}; only on the study's cards: {int(both['official'].isna().sum())}; "
               f"only on the official-daily cards: {int(both['study'].isna().sum())}; on both with a different R: "
               f"{int(((both['study'] - both['official']).abs() >= 0.005).sum())}.\n")
    for card in ("study", "official"):
        g = t[t["card"] == card]
        out.append(f"\n{card}: T1 reached on {100 * g['hit1'].mean():.1f}% of {len(g)} trades, R per trade {g['r'].mean():+.3f}.\n")
    (HERE / "results" / "daily-source.md").write_text("".join(out))
    print("".join(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
