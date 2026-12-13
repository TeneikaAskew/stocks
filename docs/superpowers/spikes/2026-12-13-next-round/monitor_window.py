"""The stored live alerts with the with-stop check on two windows (prereg.md, audit defect (c)).

No fire decision is simulated: the alerts, their prices and their exits are
the rows production stored. Each alert gets the study's five-minute stop at
the moment it fired, exactly as in the first round's monitor_r.py, and the
check for whether clean bars touch that stop before the stored exit is run on

- the old window: the one-minute bar holding the alert through the bar
  holding the stored exit (the first round's window, by ``rules.exit_hold``);
- the new window: only bars that lie wholly inside the trade, from the first
  bar that opens at or after the alert's timestamp through the last bar that
  closes at or before the stored exit's timestamp.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO))

from lib import playbook_rules as rules  # noqa: E402
from scripts.analysis.level_study import trades  # noqa: E402

ET = "America/New_York"
TOUCH = "touch-extremes-v1"


def _minutes(stamps: pd.Series) -> tuple[pd.Series, pd.Series]:
    """The day and the minutes after 09:30 ET, with the seconds as a fraction."""
    local = pd.to_datetime(stamps, utc=True, format="mixed").dt.tz_convert(ET)
    minute = (local.dt.hour * 60 + local.dt.minute + (local.dt.second + local.dt.microsecond / 1e6) / 60.0
              - rules.SESSION_OPEN_MINUTE)
    return local.dt.strftime("%Y-%m-%d"), minute


def score(alerts: pd.DataFrame, maps_path: Path, bars_dir: Path) -> pd.DataFrame:
    alerts = alerts.copy()
    alerts["day"], alerts["minute_f"] = _minutes(alerts["alert_ts"])
    alerts["exit_day"], alerts["exit_minute_f"] = _minutes(alerts["exit_ts"])
    out = []
    for symbol, group in alerts.groupby("ticker"):
        maps = trades.read_maps(maps_path / f"maps-{symbol}.jsonl")[symbol]
        days = sorted(d for d in group["day"].unique() if d in maps and trades.map_status(maps[d]) == trades.MAP_OK)
        months = sorted({d[:7] for d in days})
        have = {f.stem[len(symbol) + 1:] for f in trades.bars_files(bars_dir, symbol)}
        sessions = (trades.sessions_by_day(trades.read_symbol_bars(bars_dir, symbol,
                                                                   months=[m for m in months if m in have]), days)
                    if days else {})
        cache: dict[str, rules.SideBars] = {}
        for row in group.itertuples(index=False):
            minute = int(math.floor(row.minute_f))
            rec = {"ticker": symbol, "alert_ts": row.alert_ts, "exit_ts": row.exit_ts, "day": row.day,
                   "direction": row.direction, "exit_reason": row.exit_reason, "scored": False, "why_not": ""}
            out.append(rec)
            if row.day not in maps:
                rec["why_not"] = "no map for the day (after the export or not a study session)"
                continue
            if trades.map_status(maps[row.day]) != trades.MAP_OK:
                rec["why_not"] = f"map status {trades.map_status(maps[row.day])}"
                continue
            if row.day not in sessions:
                rec["why_not"] = "no session bars in the export"
                continue
            if minute < 1:
                rec["why_not"] = "fired before 09:31 ET: no completed regular-session bar"
                continue
            if row.day not in cache:
                touched, _ = trades.touch_columns(sessions[row.day], TOUCH)
                cache[row.day] = rules.SideBars.from_frame(touched)
            bars = cache[row.day]
            atr = float(maps[row.day]["atr"])
            side = row.direction
            sign = rules.direction_sign(side)
            k = int(np.searchsorted(bars.minute, minute, side="left"))   # bars completed before the alert
            if k < 1 or k >= len(bars):
                rec["why_not"] = "no bar before or after the alert in the session"
                continue
            price = float(row.price_at_signal)
            group_bars = slice(max(0, k - rules.PARAMS["group_bars"]), k)
            adverse = (bars.touch_low if sign == 1 else bars.touch_high)[group_bars]
            extreme = float(adverse.min() if sign == 1 else adverse.max())
            stop = rules.stop_five_minute_floored(side, fill=price, group_extreme=extreme, atr=atr)
            if stop.status != "ok":
                rec["why_not"] = stop.status
                continue
            risk = sign * (price - stop.stop)
            move = sign * (float(row.exit_price) - price)
            r_stored = move / risk
            same_day = row.exit_day == row.day

            # Old window: the first round's, unchanged.
            exit_minute = int(math.floor(row.exit_minute_f))
            last = (int(np.searchsorted(bars.minute, exit_minute, side="right")) - 1) if same_day else len(bars) - 1
            last = min(max(last, k), len(bars) - 1)
            window = rules.SideBars(open=bars.open[:last + 1], close=bars.close[:last + 1],
                                    touch_high=bars.touch_high[:last + 1], touch_low=bars.touch_low[:last + 1],
                                    minute=bars.minute[:last + 1])
            held = rules.exit_hold(window, side, fill_bar=k, fill=price, stop=stop.stop, targets=[])
            stopped_old = held.exit_reason == "stop"

            # New window: bars wholly after the alert and wholly before the stored exit.
            first = int(np.searchsorted(bars.minute, int(math.ceil(row.minute_f)), side="left"))
            end = ((int(np.searchsorted(bars.minute, exit_minute, side="left")) - 1) if same_day
                   else len(bars) - 1)
            stopped_new, r_new = False, r_stored
            if first <= end:
                losing = (bars.touch_low if sign == 1 else bars.touch_high)[first:end + 1]
                hit = np.nonzero(sign * (losing - stop.stop) <= 0)[0]
                if len(hit):
                    i = first + int(hit[0])
                    out_price = (min(stop.stop, float(bars.open[i])) if sign == 1
                                 else max(stop.stop, float(bars.open[i])))
                    stopped_new, r_new = True, sign * (out_price - price) / risk
            rec.update(scored=True, atr=atr, risk_atr=risk / atr, r_stored=r_stored, move_atr=move / atr,
                       stopped_old=stopped_old, r_with_stop_old=held.r if stopped_old else r_stored,
                       stopped_new=stopped_new, r_with_stop_new=r_new,
                       bars_old_window=last - k + 1, bars_new_window=max(0, end - first + 1))
    return pd.DataFrame(out)
