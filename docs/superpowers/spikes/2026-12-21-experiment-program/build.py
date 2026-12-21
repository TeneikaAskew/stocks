"""Experiment program (prereg.md): the ledgers. One row per production trade, per trade and level,
and per trade and checkpoint.

    python3 docs/superpowers/spikes/2026-12-21-experiment-program/build.py --maps <maps dir> --bars-dir <bars dir> \
        --follow docs/superpowers/spikes/2026-12-21-follow-through/ledgers --vix <vix_daily.csv>
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import math
import os
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "2026-12-21-follow-through"))

import follow  # noqa: E402
from follow import rules, sim2, trades  # noqa: E402

START, END = "2017-01-03", "2026-12-07"
K_STOPS = (0.20, 0.30, 0.40, 0.50, 0.65, 0.80, 1.00)
CLAMPS = {"floor25": (0.25, None), "cap50": (None, 0.50), "clamp25_50": (0.25, 0.50)}
CHECKS = (5, 10, 15, 30, 60)
EARLY = [(m, th) for m in (5, 10, 15, 30) for th in (0.0, -0.25, -0.5)] + [(60, None), (120, None)]
QUARTERS = (0.25, 0.50, 0.75, 1.00)
_first = follow._first


def early_name(m: int, th) -> str:
    return f"e{m}_none" if th is None else f"e{m}_{int(round(-th * 100)):02d}"


def run_symbol(args: tuple) -> dict:
    symbol, maps_path, bars_dir = args
    days = trades.read_maps(Path(maps_path) / f"maps-{symbol}.jsonl")[symbol]
    wanted = sorted(d for d in days if START <= d <= END and trades.map_status(days[d]) == trades.MAP_OK)
    sessions = trades.sessions_by_day(
        trades.read_symbol_bars(bars_dir, symbol, months=sorted({d[:7] for d in wanted})), wanted)
    ledger, levels, checks, day_rows = [], [], [], []
    for day in wanted:
        if day not in sessions:
            continue
        record = days[day]
        touched, flagged = trades.touch_columns(sessions[day], follow.TOUCH)
        bars = rules.SideBars.from_frame(touched)
        n = len(bars)
        atr, open_ = float(record["atr"]), float(bars.open[0])
        day_rows.append({"symbol": symbol, "day": day})
        for side, sign, name in (("CALL", 1, "up"), ("PUT", -1, "down")):
            row = trades.run_side(bars, side, record, follow.BASE_CHOICES, follow.TOUCH, flagged)
            if not row["traded"]:
                continue
            card = record["sides"][side]
            trigger = float(card["trigger"])
            fb, fill, stop = int(row["confirm_bar"]) + 1, float(row["fill"]), float(row["stop"])
            risk = sign * (fill - stop)
            risk_atr = risk / atr
            brief = [p for p in (float(t["price"]) for t in (card.get("targets") or [])[:3]) if sign * (p - fill) > 0]
            marks = [p for p in (trigger + sign * q * atr for q in QUARTERS) if sign * (p - fill) > 0]
            fav_all = bars.touch_high if sign == 1 else bars.touch_low
            adv_all = bars.touch_low if sign == 1 else bars.touch_high
            fav, adv = fav_all[fb:], adv_all[fb:]
            t1_bar = _first(sign * (fav - brief[0]) >= 0) if brief else None

            def outcome(stop_price: float, early=None) -> tuple:
                r, _bar, reason, _reached = sim2.walk(bars, side, fb, fill, stop_price, brief, ratchet=True, early=early)
                s_bar = _first(sign * (adv - stop_price) <= 0)
                reach1 = int(t1_bar is not None and (s_bar is None or t1_bar <= s_bar))
                return r, reason, reach1, s_bar

            r, reason, reach1, s_bar = outcome(stop)
            m1 = _first(sign * (fav - marks[0]) >= 0) if marks else None
            touch = _first(sign * (fav_all - trigger) >= 0)
            pc, ph, pl = record.get("prior_close"), record.get("pre_high"), record.get("pre_low")
            out = {
                "symbol": symbol, "day": day, "side": name, "fill": fill, "stop": stop, "atr": atr,
                "r": r, "atr_move": r * risk_atr, "stopped": int(reason == "stop"), "reach_t1": reach1,
                "has_t1": int(bool(brief)),
                "reach_m1": (int(m1 is not None and (s_bar is None or m1 <= s_bar)) if marks else np.nan),
                "positive": int(r > 0),
                # features known at the fill
                "entry_minute": int(bars.minute[fb]), "risk_atr": risk_atr, "ext_atr": sign * (fill - trigger) / atr,
                "t1_dist_atr": (sign * (brief[0] - fill) / atr if brief else np.nan),
                "t1_r": (sign * (brief[0] - fill) / risk if brief else np.nan),
                "gap_dir_atr": (sign * (open_ - float(pc)) / atr if pc is not None else np.nan),
                "pre_range_atr": ((float(ph) - float(pl)) / atr if ph is not None and pl is not None else np.nan),
                "range_so_far_atr": (float(bars.touch_high[:fb].max() - bars.touch_low[:fb].min()) / atr if fb else np.nan),
                "touch_to_fill": (int(bars.minute[fb]) - int(bars.minute[touch]) if touch is not None else np.nan),
                "mom15_atr": (sign * (float(bars.close[fb - 1]) - float(bars.close[max(fb - 16, 0)])) / atr if fb else np.nan),
            }
            # E3: other stops
            for k in K_STOPS:
                rk, why, reach, _s = outcome(fill - sign * k * atr)
                out[f"atr_k{int(k * 100):03d}"], out[f"t1_k{int(k * 100):03d}"] = rk * k, reach
                out[f"stop_k{int(k * 100):03d}"] = int(why == "stop")
            for label, (lo, hi) in CLAMPS.items():
                d = risk_atr if lo is None else max(risk_atr, lo)
                d = d if hi is None else min(d, hi)
                rk, why, reach, _s = outcome(fill - sign * d * atr)
                out[f"atr_{label}"], out[f"t1_{label}"], out[f"stop_{label}"] = rk * d, reach, int(why == "stop")
            # adverse move before T1, whatever the stop
            out["t1_any"] = int(t1_bar is not None)
            out["mae_to_t1_atr"] = (max(0.0, -float((sign * (adv[:t1_bar + 1] - fill)).min())) / atr
                                    if t1_bar is not None else np.nan)
            # E4: leave-early rules
            for m, th in EARLY:
                cb = fb + m

                def early(i, reached, cb=cb, th=th):
                    if i != cb or reached > 0:
                        return False
                    return True if th is None else sign * (float(bars.close[i - 1]) - fill) / risk <= th
                out[f"r_{early_name(m, th)}"] = outcome(stop, early)[0]
            ledger.append(out)
            # E4: checkpoints
            for m in CHECKS:
                if fb + m >= n or (s_bar is not None and s_bar < m) or (t1_bar is not None and t1_bar < m):
                    continue
                checks.append({
                    "symbol": symbol, "day": day, "side": name, "minutes": m,
                    "cur_r": sign * (float(bars.close[fb + m - 1]) - fill) / risk,
                    "mae_r": float((sign * (adv[:m] - fill)).min()) / risk,
                    "mfe_r": float((sign * (fav[:m] - fill)).max()) / risk,
                    "risk_atr": risk_atr, "t1_dist_atr": out["t1_dist_atr"], "has_t1": out["has_t1"],
                    "stop_first": int(s_bar is not None and (t1_bar is None or s_bar <= t1_bar)),
                    "r": r, "r_exit_here": sign * (float(bars.open[fb + m]) - fill) / risk})
            # E1: levels
            for kind, label, price in ([("card", f"T{i + 1}", p) for i, p in enumerate(brief)]
                                       + [("mark", f"M{int(round(sign * (p - trigger) / atr * 100)):03d}", p) for p in marks]):
                t = _first(sign * (fav - price) >= 0)
                levels.append({"symbol": symbol, "day": day, "side": name, "kind": kind, "level": label,
                               "dist_atr": sign * (price - fill) / atr, "risk_atr": risk_atr,
                               "entry_minute": int(bars.minute[fb]),
                               "reached": int(t is not None and (s_bar is None or t <= s_bar)),
                               "r_out": sim2.walk(bars, side, fb, fill, stop, [price], exit_rung=1)[0]})
    print(f"{symbol}: {len(day_rows)} sessions, {len(ledger)} trades, {len(levels)} level rows, {len(checks)} checkpoints",
          flush=True)
    return {"trades": pd.DataFrame(ledger), "levels": pd.DataFrame(levels), "checks": pd.DataFrame(checks),
            "days": pd.DataFrame(day_rows)}


def main() -> int:
    p = argparse.ArgumentParser()
    for name in ("maps", "bars-dir", "follow", "vix"):
        p.add_argument(f"--{name}", required=True)
    a = p.parse_args()
    with Pool(3) as pool:
        got = pool.map(run_symbol, [(s, a.maps, a.bars_dir) for s in ("IWM", "QQQ", "SPY")])
    frames = {k: pd.concat([g[k] for g in got], ignore_index=True) for k in ("trades", "levels", "checks", "days")}
    extra = pd.concat([pd.read_csv(Path(a.follow) / part / "trades.csv.gz") for part in ("fit", "holdout")])
    extra = extra[["symbol", "day", "side", "rvol5", "ema5_with", "ema_daily_with", "rs_spy", "prior_day_with",
                   "ftfc_aligned"]]
    t = frames["trades"].merge(extra, on=["symbol", "day", "side"], how="left", validate="1:1")
    vix = pd.read_csv(a.vix, usecols=["date", "close"]).sort_values("date")
    vix["vix_prev"] = vix["close"].shift(1)
    t = t.merge(vix[["date", "vix_prev"]].rename(columns={"date": "day"}), on="day", how="left")
    frames["trades"] = t
    out = Path(os.environ.get("LAB_OUT", HERE)) / "ledgers"
    out.mkdir(exist_ok=True)
    sums = []
    for name, frame in frames.items():
        with open(out / f"{name}.csv.gz", "wb") as handle:
            with gzip.GzipFile(filename="", mode="wb", fileobj=handle, mtime=0) as zipped:
                zipped.write(frame.to_csv(index=False, float_format="%.7g").encode())
        sums.append(f"{hashlib.sha256((out / f'{name}.csv.gz').read_bytes()).hexdigest()}  {name}.csv.gz")
        print(f"{name}: {len(frame)} rows")
    (out / "SHA256SUMS").write_text("\n".join(sums) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
