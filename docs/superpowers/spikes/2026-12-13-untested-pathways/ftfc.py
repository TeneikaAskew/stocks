"""The brief's timeframe continuity, recomputed for every map day (prereg.md, experiment 1).

Calls the brief's own function, ``lib.strat.compute_strat_status``, the way
``gcp/premarket_brief.py`` calls it in a BRIEF_AS_OF replay: timeframes 1d, 1w
and 1mo, the 08:30 ET clock of the day, the day's own bar excluded, the latest
completed close as the observed price, the premarket continuity timeframes.
Daily bars are the ones the maps command derives from the one-minute export.

    python3 docs/superpowers/spikes/2026-12-13-untested-pathways/ftfc.py \
        --maps <maps dir> --bars-dir <bars dir> --out <out dir>
"""
from __future__ import annotations

import argparse
import sys
from multiprocessing import Pool
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO))

from lib.config import AppConfig  # noqa: E402
from lib.strat import compute_strat_status  # noqa: E402
from scripts.analysis.level_study import maps as maps_cmd  # noqa: E402
from scripts.analysis.level_study import trades  # noqa: E402

TAIL = 300   # sessions of daily history handed to each call; the labels read the last two periods


def run_symbol(args: tuple) -> str:
    symbol, maps_path, bars_dir, out_dir, end = args
    strat = AppConfig().strat
    days = sorted(trades.read_maps(Path(maps_path) / f"maps-{symbol}.jsonl")[symbol])
    inputs = maps_cmd.load_parquet_inputs(bars_dir, symbol, end, maps_cmd.schedule_for("2015-01-01", end))
    daily = inputs.daily[["Open", "High", "Low", "Close", "Volume"]]
    rows = []
    for day in days:
        before = daily[daily.index < pd.Timestamp(day)].tail(TAIL)
        row = {"symbol": symbol, "day": day}
        if len(before) < 2:
            row["available"] = False
            rows.append(row)
            continue
        status = compute_strat_status(
            symbol, df=before, timeframes=["1d", "1w", "1mo"], strat_config=strat,
            as_of=pd.Timestamp(f"{day} 08:30", tz="America/New_York"), inclusive_today=False,
            observed_price=float(before["Close"].iloc[-1]), observed_price_session=before.index[-1].date(),
            price_provenance="latest_completed_close",
            continuity_timeframes=strat.continuity_timeframes_premarket)
        row["available"] = bool(status.get("available"))
        if row["available"]:
            labels = status.get("ftfc_labels") or {}
            row.update(ftfc_score=status.get("ftfc_score"), ftfc_direction=status.get("ftfc_direction"),
                       label_1d=labels.get("1d"), label_1w=labels.get("1w"), label_1mo=labels.get("1mo"),
                       last_daily=status.get("date"))
        frames = (status.get("timeframe_continuity") or {}).get("frames") or {}
        for tf in strat.continuity_timeframes_premarket:
            frame = frames.get(tf) or {}
            row[f"open_{tf}_available"] = bool(frame.get("available"))
            row[f"open_{tf}_relation"] = frame.get("relation")
        rows.append(row)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(out / f"ftfc-{symbol}.csv", index=False)
    return f"{symbol}: {len(rows)} days"


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--maps", required=True)
    p.add_argument("--bars-dir", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--end", default="2026-12-07")
    p.add_argument("--symbols", default="IWM,QQQ,SPY")
    a = p.parse_args()
    jobs = [(s, a.maps, a.bars_dir, a.out, a.end) for s in a.symbols.split(",")]
    with Pool(len(jobs)) as pool:
        for line in pool.imap_unordered(run_symbol, jobs):
            print(line, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
