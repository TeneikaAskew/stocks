"""Follow-through after a level is touched: the ledgers (prereg.md).

One period per call, so the fit period can be built, scored and frozen before
the holdout ledger exists.

    python3 docs/superpowers/spikes/2026-12-21-follow-through/follow.py --maps <maps dir> --bars-dir <bars dir> \
        --ftfc <first round ftfc dir> --start 2017-01-03 --end 2023-12-29 \
        --out docs/superpowers/spikes/2026-12-21-follow-through/ledgers/fit
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import math
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(HERE.parent / "2026-12-13-fairer-yardstick"))

from lib import playbook_rules as rules  # noqa: E402
from lib.strat import StratClassifier  # noqa: E402
from scripts.analysis.level_study import trades  # noqa: E402
import sim2  # noqa: E402  (the verified bar walk and the volume tables)

TOUCH = "touch-extremes-v1"
SYMBOLS = ("IWM", "QQQ", "SPY")
BASE_CHOICES = {"entry": rules.ENTRY_CONFIRMED_CLOSE, "filter": rules.FILTER_DAY_TYPE,
                "stop": rules.STOP_STRUCTURAL, "exits": [rules.EXIT_T1_OR_LOSS, rules.EXIT_RATCHET, rules.EXIT_HOLD]}
QUARTERS = (0.25, 0.50, 0.75, 1.00)
AFTER = (5, 15, 30, 60)
RUN_ATR = 0.25
LAST_ENTRY_MINUTE = 330
WARMUP_DAYS = 150            # calendar days of bars read before --start for the 5 minute EMAs


def _first(mask: np.ndarray) -> int | None:
    hits = np.flatnonzero(mask)
    return int(hits[0]) if len(hits) else None


def tf_bars(bars: rules.SideBars, tf: int) -> dict:
    """Per *tf*-minute bar of the session (keyed by minute // tf): high, low, close and Strat label."""
    ids = bars.minute // tf
    out = {}
    for k in np.unique(ids):
        idx = np.flatnonzero(ids == k)
        out[int(k)] = {"high": float(bars.touch_high[idx].max()), "low": float(bars.touch_low[idx].min()),
                       "close": float(bars.close[idx[-1]]), "label": None}
    for k in out:
        if k - 1 in out:
            out[k]["label"] = StratClassifier.classify_candle(out[k]["high"], out[k]["low"],
                                                              out[k - 1]["high"], out[k - 1]["low"])
    return out


class Session:
    """One session's bars with the lookups the definitions need, for one direction at a time."""

    def __init__(self, bars: rules.SideBars):
        self.bars = bars
        self.n = len(bars)
        self.minute = bars.minute
        self.tf = {5: tf_bars(bars, 5), 15: tf_bars(bars, 15)}

    def fav(self, sign: int) -> np.ndarray:
        return self.bars.touch_high if sign == 1 else self.bars.touch_low

    def adv(self, sign: int) -> np.ndarray:
        return self.bars.touch_low if sign == 1 else self.bars.touch_high

    def bar_at(self, minute: int) -> int | None:
        i = int(np.searchsorted(self.minute, minute, side="left"))
        return i if i < self.n and int(self.minute[i]) == minute else None

    def return_bar(self, sign: int, trigger: float, after: int, closes: bool, inclusive: bool = False) -> int | None:
        """The first bar after *after* (or from it, *inclusive*) that is back at the trigger."""
        start = after if inclusive else after + 1
        if start >= self.n:
            return None
        if closes:
            hit = _first(sign * (self.bars.close[start:] - trigger) < 0)
        else:
            hit = _first(sign * (self.adv(sign)[start:] - trigger) <= 0)
        return None if hit is None else hit + start

    def two_two(self, sign: int, tf: int, after_minute: int, within: int, beyond: float | None = None) -> int | None:
        """The first pair of consecutive *tf* bars, both starting after *after_minute* and inside the
        next *within* minutes, that are both 2s in the direction (and both close beyond *beyond* when
        given). Returns the first bar's key."""
        want = "2U" if sign == 1 else "2D"
        table = self.tf[tf]
        for k in sorted(table):
            if k * tf <= after_minute or k + 1 not in table:
                continue
            if within and (k + 1) * tf > after_minute + within:
                break
            a, b = table[k], table[k + 1]
            if a["label"] == want and b["label"] == want:
                if beyond is None or (sign * (a["close"] - beyond) > 0 and sign * (b["close"] - beyond) > 0):
                    return k
        return None


def follow(session: Session, sign: int, level: float, trigger: float, atr: float, start_bar: int,
           price: float, is_trigger_touch: bool, inclusive: bool) -> dict:
    """What price does after *start_bar* relative to *level* (the still-beyond tests) and *price* (the
    further run), until it returns to the trigger."""
    bars = session.bars
    back = session.return_bar(sign, trigger, start_bar, closes=is_trigger_touch, inclusive=inclusive)
    end = back if back is not None else session.n
    segment = session.fav(sign)[start_bar:max(end, start_bar + 1)]
    further = max(0.0, float((sign * (segment - price)).max())) / atr
    out = {"further_atr": further, "returned": int(back is not None),
           "reversed_5": int(back is not None and int(session.minute[back]) - int(session.minute[start_bar]) <= 5),
           "beyond_close": int(sign * (float(bars.close[-1]) - level) > 0)}
    for n in AFTER:
        i = session.bar_at(int(session.minute[start_bar]) + n)
        out[f"beyond_{n}"] = (int(sign * (float(bars.close[i]) - level) > 0) if i is not None else np.nan)
    held = out["beyond_30"] if not (isinstance(out["beyond_30"], float) and math.isnan(out["beyond_30"])) \
        else out["beyond_close"]
    out["real_run"] = int(bool(held) and further >= RUN_ATR)
    return out


def run_symbol(args: tuple) -> dict:
    symbol, maps_path, bars_dir, ftfc_dir, start, end = args
    days = trades.read_maps(Path(maps_path) / f"maps-{symbol}.jsonl")[symbol]
    warm = (pd.Timestamp(start) - pd.Timedelta(days=WARMUP_DAYS)).strftime("%Y-%m-%d")
    wanted = sorted(d for d in days if warm <= d <= end and trades.map_status(days[d]) == trades.MAP_OK)
    months = sorted({d[:7] for d in wanted})
    sessions = trades.sessions_by_day(trades.read_symbol_bars(bars_dir, symbol, months=months), wanted)
    spy = {}
    if symbol != "SPY":
        spy_sessions = trades.sessions_by_day(trades.read_symbol_bars(bars_dir, "SPY", months=months), wanted)
        for d, frame in spy_sessions.items():
            b = rules.SideBars.from_frame(trades.touch_columns(frame, TOUCH)[0])
            spy[d] = (float(b.open[0]), b.minute, b.close)
    _pre, cumulative = sim2.volume_tables(bars_dir, symbol)
    first5, first15 = cumulative[4], cumulative[14]
    ftfc = pd.read_csv(Path(ftfc_dir) / f"ftfc-{symbol}.csv").set_index("day")

    # Daily EMAs of the close, from the maps' own prior closes (every session, in order).
    prior = pd.Series({d: days[d].get("prior_close") for d in sorted(days)}, dtype=float).dropna()
    ema9_d, ema21_d = prior.ewm(span=9, adjust=False).mean(), prior.ewm(span=21, adjust=False).mean()

    touches, entries, ledger, day_rows = [], [], [], []
    ema9 = ema21 = None
    for day in wanted:
        if day not in sessions:
            continue
        record = days[day]
        touched, flagged = trades.touch_columns(sessions[day], TOUCH)
        bars = rules.SideBars.from_frame(touched)
        session = Session(bars)
        # 5 minute EMAs run across sessions; the value after each completed bar of this session.
        ema_after = {}
        for k in sorted(session.tf[5]):
            close = session.tf[5][k]["close"]
            ema9 = close if ema9 is None else (2 / 10) * close + (1 - 2 / 10) * ema9
            ema21 = close if ema21 is None else (2 / 22) * close + (1 - 2 / 22) * ema21
            ema_after[k] = (close, ema9, ema21)
        if day < start:
            continue
        atr = float(record["atr"])
        open_ = float(bars.open[0])
        day_rows.append({"symbol": symbol, "day": day, "rvol5": sim2.relative(first5, day),
                         "rvol15": sim2.relative(first15, day)})
        for side, sign, name in (("CALL", 1, "up"), ("PUT", -1, "down")):
            card = record["sides"][side]
            trigger = card.get("trigger")
            if trigger is None or not math.isfinite(float(trigger)):
                continue
            trigger = float(trigger)
            stop = card.get("stop")
            risk = sign * (trigger - float(stop)) if stop is not None and math.isfinite(float(stop)) else math.nan
            targets = [float(t["price"]) for t in (card.get("targets") or [])[:3]]
            levels = [("trigger", trigger)] + [(f"T{i + 1}", p) for i, p in enumerate(targets)] \
                + [(f"Q{i + 1}", trigger + sign * q * atr) for i, q in enumerate(QUARTERS)]
            fav = session.fav(sign)
            trigger_touch = None
            for level_name, level in levels:
                if sign * (level - open_) <= 0:
                    continue
                t = _first(sign * (fav - level) >= 0)
                row = {"symbol": symbol, "day": day, "side": name, "level": level_name,
                       "distance_atr": sign * (level - open_) / atr, "touched": int(t is not None)}
                if t is not None:
                    is_trigger = level_name == "trigger"
                    row.update(follow(session, sign, level, trigger, atr, t, level, is_trigger, False))
                    row["touch_minute"] = int(bars.minute[t])
                    row["further_r"] = row["further_atr"] * atr / risk if risk and risk > 0 else np.nan
                    m = int(bars.minute[t])
                    row["two_two_5"] = int(session.two_two(sign, 5, m, 30) is not None)
                    row["two_two_15"] = int(session.two_two(sign, 15, m, 60) is not None)
                    if is_trigger:
                        trigger_touch = t
                touches.append(row)

            # Entries, measured from the entry.
            def entry_row(kind: str, bar: int, price: float, touch_entry: bool) -> dict:
                got = follow(session, sign, trigger, trigger, atr, bar, price, True, not touch_entry)
                t1_hit = np.nan
                ahead = [p for p in targets if sign * (p - price) > 0]
                if ahead:
                    back = session.return_bar(sign, trigger, bar, closes=True, inclusive=not touch_entry)
                    stop_at = back if back is not None else session.n
                    t1_hit = int(bool((sign * (fav[bar:max(stop_at, bar + 1)] - ahead[0]) >= 0).any()))
                return {"symbol": symbol, "day": day, "side": name, "entry": kind,
                        "entry_minute": int(bars.minute[bar]), "price": price, "t1_hit": t1_hit, **got}

            if trigger_touch is not None:
                entries.append(entry_row("touch", trigger_touch, trigger, True))
                m = int(bars.minute[trigger_touch])
                for tf in (5, 15):
                    k = session.two_two(sign, tf, m, 0, beyond=trigger)
                    if k is not None:
                        bar = session.bar_at((k + 2) * tf)
                        if bar is not None and int(bars.minute[bar]) <= LAST_ENTRY_MINUTE:
                            entries.append(entry_row(f"{tf} minute 2-2", bar, float(bars.open[bar]), False))

            # Production's trade.
            row = trades.run_side(bars, side, record, BASE_CHOICES, TOUCH, flagged)
            if not row["traded"]:
                continue
            fill_bar = int(row["confirm_bar"]) + 1
            fill, stop_price = float(row["fill"]), float(row["stop"])
            confirmed = entry_row("confirmed close", fill_bar, fill, False)
            entries.append(confirmed)
            trade_risk = sign * (fill - stop_price)
            brief = [p for p in targets if sign * (p - fill) > 0]
            marks = [trigger + sign * q * atr for q in QUARTERS]
            marks = [p for p in marks if sign * (p - fill) > 0]
            merged = sorted(set(brief + marks), key=lambda p: sign * p)

            def walk(ladder, **kw) -> tuple[float, int]:
                got = sim2.walk(bars, side, fill_bar, fill, stop_price, ladder, **kw)
                return got[0], got[1]

            def worst(last_bar: int) -> float:
                against = session.adv(sign)[fill_bar:last_bar + 1]
                return max(-1.0, float((sign * (against - fill)).min()) / trade_risk)

            exits_at = set()
            against = "2D" if sign == 1 else "2U"
            fill_minute = int(bars.minute[fill_bar])
            for tf in (5, 15):
                for k, bar_k in session.tf[tf].items():
                    if bar_k["label"] in (against, "3") and (k + 1) * tf > fill_minute:
                        i = int(np.searchsorted(bars.minute, (k + 1) * tf, side="left"))
                        if i < len(bars):
                            exits_at.add(i)
            q1 = walk(marks[:1], exit_rung=1)
            q2 = walk(marks[1:2], exit_rung=1) if len(marks) > 1 else q1
            exits = {"ratchet": walk(brief, ratchet=True), "out_t1": walk(brief, exit_rung=1), "out_q1": q1,
                     "half_q1_q2": (0.5 * q1[0] + 0.5 * q2[0], max(q1[1], q2[1])),
                     "trail_level": walk(merged, ratchet=True),
                     "hold_2s": walk([], early=lambda i, reached: i in exits_at)}
            reach = []
            s_bar = _first(sign * (session.adv(sign)[fill_bar:] - stop_price) <= 0)
            ok = True
            for i in range(3):
                if i < len(brief):
                    t = _first(sign * (fav[fill_bar:] - brief[i]) >= 0)
                    ok = ok and t is not None and (s_bar is None or t <= s_bar)
                else:
                    ok = False
                reach.append(int(ok))
            reach_q = []
            for i in range(len(QUARTERS)):          # quarter marks beyond the fill, nearest first
                hit = np.nan
                if i < len(marks):
                    t = _first(sign * (fav[fill_bar:] - marks[i]) >= 0)
                    hit = int(t is not None and (s_bar is None or t <= s_bar))
                reach_q.append(hit)
            k_last = (fill_minute // 5) - 1          # the last completed 5 minute bar before the fill
            close5, e9, e21 = ema_after.get(k_last, (np.nan, np.nan, np.nan))
            rs = np.nan
            if symbol != "SPY" and day in spy and fill_bar >= 1:
                spy_open, spy_minute, spy_close = spy[day]
                j = int(np.searchsorted(spy_minute, int(bars.minute[fill_bar - 1]), side="left"))
                if j < len(spy_minute) and int(spy_minute[j]) == int(bars.minute[fill_bar - 1]):
                    rs = sign * ((float(bars.close[fill_bar - 1]) / open_ - 1) - (float(spy_close[j]) / spy_open - 1))
            pc = record.get("prior_close")
            aligned = np.nan
            if day in ftfc.index and str(ftfc.loc[day, "available"]) == "True":
                direction = str(ftfc.loc[day, "ftfc_direction"])
                aligned = int((direction == "bullish" and sign == 1) or (direction == "bearish" and sign == -1))
            ledger.append({
                "symbol": symbol, "day": day, "side": name, "entry_minute": fill_minute, "fill": fill,
                "stop": stop_price, "trigger": trigger, "atr": atr, "risk_atr": trade_risk / atr,
                **{name: value[0] for name, value in exits.items()},
                **{f"mae_{name}": worst(value[1]) for name, value in exits.items()},
                "reach_t1": reach[0], "reach_t2": reach[1], "reach_t3": reach[2],
                "has_t1": int(len(brief) >= 1), "has_t2": int(len(brief) >= 2), "has_t3": int(len(brief) >= 3),
                **{f"reach_q{i + 1}": reach_q[i] for i in range(len(QUARTERS))},
                "real_run": confirmed["real_run"], "further_atr": confirmed["further_atr"],
                "rvol5": sim2.relative(first5, day),
                "rvol15": sim2.relative(first15, day) if fill_minute >= 15 else np.nan,
                "ema5_with": (int(sign * (close5 - e9) > 0 and sign * (close5 - e21) > 0)
                              if math.isfinite(close5) else np.nan),
                "ema_daily_with": (int(sign * (float(pc) - ema9_d[day]) > 0 and sign * (float(pc) - ema21_d[day]) > 0)
                                   if pc is not None and day in ema9_d.index else np.nan),
                "rs_spy": rs,
                "prior_day_with": int(sign * (fill - float(pc)) > 0) if pc is not None else np.nan,
                "ftfc_aligned": aligned})
    print(f"{symbol}: {len(day_rows)} sessions, {len(touches)} level-days, {len(entries)} entries, "
          f"{len(ledger)} trades", flush=True)
    return {"touches": pd.DataFrame(touches), "entries": pd.DataFrame(entries), "trades": pd.DataFrame(ledger),
            "days": pd.DataFrame(day_rows)}


def main() -> int:
    p = argparse.ArgumentParser()
    for name in ("maps", "bars-dir", "ftfc", "start", "end", "out"):
        p.add_argument(f"--{name}", required=True)
    a = p.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with Pool(len(SYMBOLS)) as pool:
        results = pool.map(run_symbol, [(s, a.maps, a.bars_dir, a.ftfc, a.start, a.end) for s in SYMBOLS])
    sums = []
    for key in ("touches", "entries", "trades", "days"):
        frame = pd.concat([r[key] for r in results], ignore_index=True)
        name = f"{key}.csv.gz"
        with open(out / name, "wb") as handle:
            with gzip.GzipFile(filename="", mode="wb", fileobj=handle, mtime=0) as zipped:
                zipped.write(frame.to_csv(index=False, float_format="%.7g").encode())
        sums.append(f"{hashlib.sha256((out / name).read_bytes()).hexdigest()}  {name}")
        print(f"{name}: {len(frame)} rows, {(out / name).stat().st_size} bytes")
    (out / "SHA256SUMS").write_text("\n".join(sums) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
