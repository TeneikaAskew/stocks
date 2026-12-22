"""Indicator study (prereg.md): the readings. For one build of the cards, per production trade:
the indicators at the fill on 1, 5, 15 and 30 minute bars, at four checkpoints, minute by minute
around the fill, and before the stop or the target.

    D=docs/superpowers/spikes/2026-12-22-indicator-study
    python3 $D/build.py --program docs/superpowers/spikes/2026-12-21-experiment-program --bars-dir <bars> --out $D/ledgers/study
    python3 $D/build.py --program docs/superpowers/spikes/2026-12-21-experiment-program/official-daily --bars-dir <bars> --out $D/ledgers/official

Trades, fills, stops and T1 distances are read from the program's trade ledger for that build; the
bars give the indicators. Every indicator is computed by lib.indicators.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
sys.path.insert(0, str(REPO))

from lib import indicators as ind  # noqa: E402
from scripts.analysis.level_study import trades  # noqa: E402

OPEN, CLOSE, WARMUP = 570, 960, 99
TFS = (5, 15, 30)
CHECKS = (5, 10, 15, 30)
PATH = range(-15, 31)
BEFORE = (10, 5, 1)
KEY = ["symbol", "day", "side"]


def minute_array(frame: pd.DataFrame, column: str, fill: bool) -> np.ndarray:
    """*column* by minute after 09:30 (390 slots); a missing minute takes the bar before it when *fill*."""
    out = pd.Series(frame[column].to_numpy(dtype=float), index=frame["mm"].to_numpy()).reindex(range(390))
    return (out.ffill() if fill else out).to_numpy()


class Frames:
    """One ticker's higher-timeframe indicators over the whole history, regular session only."""

    def __init__(self, rth: pd.DataFrame):
        self.by_tf = {}
        for tf in TFS:
            k = rth["mm"] // tf
            bars = (rth.assign(k=k).groupby(["day", "k"], sort=True)
                    .agg(open=("open", "first"), high=("high", "max"), low=("low", "min"), close=("close", "last")).reset_index())
            close = bars["close"]
            _line, _signal, hist = ind.calculate_macd(close)
            table = {"rsi": ind.calculate_rsi(close, 14).to_numpy(), "ema9": ind.calculate_ema(close, 9).to_numpy(),
                     "ema20": ind.calculate_ema(close, 20).to_numpy(), "macd": hist.to_numpy()}
            start = bars.groupby("day").apply(lambda g: (int(g.index[0]), g["k"].to_numpy()), include_groups=False).to_dict()
            self.by_tf[tf] = (table, start)

    def read(self, tf: int, day: str, mm: int) -> dict | None:
        """The last *tf* bar completed once the one-minute bar *mm* has closed (yesterday's last if none today)."""
        table, start = self.by_tf[tf]
        if day not in start:
            return None
        first, ks = start[day]
        last = (mm + 1) // tf - 1
        pos = first + int(np.searchsorted(ks, last, side="right")) - 1
        if pos < 0:
            return None
        return {name: float(values[pos]) for name, values in table.items()}


def run_symbol(args: tuple) -> dict:
    symbol, program, bars_dir = args
    ledger = pd.read_csv(Path(program) / "ledgers" / "trades.csv.gz", float_precision="round_trip")
    ledger = ledger[ledger["symbol"] == symbol]
    raw = pd.concat([pd.read_parquet(f) for f in trades.bars_files(bars_dir, symbol)], ignore_index=True)
    et = pd.to_datetime(raw["ts"]).dt.tz_convert("America/New_York")
    raw["day"] = et.dt.strftime("%Y-%m-%d")
    raw["minute"] = (et.dt.hour * 60 + et.dt.minute).to_numpy()
    raw["time"] = et.dt.tz_localize(None)
    raw = raw.sort_values("ts").drop_duplicates("ts")
    rth = raw[(raw["minute"] >= OPEN) & (raw["minute"] < CLOSE)].copy()
    rth["mm"] = rth["minute"] - OPEN
    frames = Frames(rth)
    volume = rth.pivot_table(index="day", columns="mm", values="volume", aggfunc="sum").reindex(columns=range(390)).sort_index()
    usual = volume.shift(1).rolling(20, min_periods=10).median()
    live = raw[(raw["minute"] >= OPEN - WARMUP) & (raw["minute"] < CLOSE)]
    by_day = {day: frame for day, frame in live.groupby("day") if day in set(ledger["day"])}
    days = sorted(set(ledger["day"]))
    sessions = trades.sessions_by_day(trades.read_symbol_bars(bars_dir, symbol, months=sorted({d[:7] for d in days})), days)

    fills, checks, paths, before = [], [], [], []
    for day, group in ledger.groupby("day"):
        if day not in by_day or day not in sessions or day not in usual.index:
            continue
        frame = by_day[day]
        feed = pd.DataFrame({"Time": frame["time"].to_numpy(), "Open": frame["open"].to_numpy(), "High": frame["high"].to_numpy(),
                             "Low": frame["low"].to_numpy(), "Close": frame["close"].to_numpy(),
                             "Volume": frame["volume"].to_numpy(dtype=float)})
        out = ind.add_signal_indicators(feed)
        out["mm"] = frame["minute"].to_numpy() - OPEN
        session = out[out["mm"] >= 0].copy()
        session["vwap_rth"] = ind.calculate_vwap(session["High"], session["Low"], session["Close"], session["Volume"],
                                                 pd.Series(day, index=session.index)).to_numpy()
        col = {c: minute_array(session, c, True) for c in ("Close", "Open", "RSI14", "RSI9", "EMA9", "EMA20", "EMA50", "VWAP", "vwap_rth",
                                                             "StochRSI_K", "MACD_Histogram", "ATR_Expansion")}
        for c in ("RVOL", "RVol_Recent_20", "Volume"):
            col[c] = minute_array(session, c, False)
        norm = usual.loc[day].to_numpy(dtype=float)
        vol = np.nan_to_num(col["Volume"], nan=0.0)
        with np.errstate(divide="ignore", invalid="ignore"):
            vol_tod = np.where(norm > 0, col["Volume"] / norm, np.nan)
            five = pd.Series(vol).rolling(5, min_periods=5).sum().to_numpy() / pd.Series(norm).rolling(5, min_periods=5).sum().to_numpy()
            cumulative = np.cumsum(vol) / np.cumsum(np.nan_to_num(norm, nan=0.0))
        touched, _flagged = trades.touch_columns(sessions[day], "touch-extremes-v1")
        t_min = touched["minute"].to_numpy() if "minute" in touched.columns else None
        from lib import playbook_rules as rules
        bars = rules.SideBars.from_frame(touched)

        def read(mm: int, sign: int, atr: float) -> dict | None:
            if mm < 0 or mm >= 390 or not np.isfinite(col["Close"][mm]):
                return None
            price = col["Close"][mm]
            signed = (lambda v: v if sign == 1 else 100.0 - v)
            dist = (lambda level: sign * (price - level) / atr)
            row = {"rsi_1": signed(col["RSI14"][mm]), "rsi9_1": signed(col["RSI9"][mm]), "stoch_1": signed(col["StochRSI_K"][mm]),
                   "macd_1": sign * col["MACD_Histogram"][mm] / atr, "ema9_1": dist(col["EMA9"][mm]), "ema20_1": dist(col["EMA20"][mm]),
                   "ema50_1": dist(col["EMA50"][mm]),
                   "stack_1": float(sign * (col["EMA9"][mm] - col["EMA20"][mm]) > 0 and sign * (col["EMA20"][mm] - col["EMA50"][mm]) > 0),
                   "vwap": dist(col["vwap_rth"][mm]), "vwap_live": dist(col["VWAP"][mm]),
                   "rvol_bar": col["RVOL"][mm], "rvol_recent": col["RVol_Recent_20"][mm], "atr_expansion": col["ATR_Expansion"][mm],
                   "vol_tod": vol_tod[mm], "vol5_tod": five[mm], "volcum_tod": cumulative[mm]}
            aligned = int(row["ema20_1"] > 0 and row["rsi_1"] > 50)
            for tf in TFS:
                got = frames.read(tf, day, mm)
                if got is None:
                    for name in ("rsi", "ema9", "ema20", "stack", "macd"):
                        row[f"{name}_{tf}"] = np.nan
                    continue
                row[f"rsi_{tf}"] = signed(got["rsi"])
                row[f"ema9_{tf}"], row[f"ema20_{tf}"] = dist(got["ema9"]), dist(got["ema20"])
                row[f"stack_{tf}"] = float(sign * (got["ema9"] - got["ema20"]) > 0) if np.isfinite(got["ema20"]) else np.nan
                row[f"macd_{tf}"] = sign * got["macd"] / atr
                aligned += int(row[f"ema20_{tf}"] > 0 and row[f"rsi_{tf}"] > 50)
            row["aligned_n"] = aligned
            return row

        for t in group.itertuples(index=False):
            sign = 1 if t.side == "up" else -1
            atr, fill, stop = float(t.atr), float(t.fill), float(t.stop)
            risk = sign * (fill - stop)
            em = int(t.entry_minute)
            fb = int(np.searchsorted(bars.minute, em, side="left"))
            if fb >= len(bars) or int(bars.minute[fb]) != em:
                raise RuntimeError(f"{symbol} {day} {t.side}: no bar at the fill minute {em}")
            key = {"symbol": symbol, "day": day, "side": t.side}
            at = read(em - 1, sign, atr)
            if at is None:
                continue
            fav = (bars.touch_high if sign == 1 else bars.touch_low)[fb:]
            adv = (bars.touch_low if sign == 1 else bars.touch_high)[fb:]
            hit = np.flatnonzero(sign * (adv - stop) <= 0)
            s_bar = int(hit[0]) if len(hit) else None
            t1_bar = None
            if t.has_t1 == 1:
                t1 = fill + sign * float(t.t1_dist_atr) * atr
                hit = np.flatnonzero(sign * (fav - t1) >= -1e-9)
                t1_bar = int(hit[0]) if len(hit) else None
            forward = {}
            for k in (15, 30, 60):
                i = fb + k - 1
                forward[f"fwd_{k}"] = sign * (float(bars.close[i]) - fill) / atr if i < len(bars) else np.nan
            forward["mfe_60"] = float((sign * (fav[:60] - fill)).max()) / atr
            forward["mae_60"] = float((sign * (adv[:60] - fill)).min()) / atr
            fills.append({**key, **at, **forward})
            for c in CHECKS:
                mm = em + c - 1
                got = read(mm, sign, atr)
                if got is None:
                    continue
                lo = max(mm - 4, 0)
                heavy = bool(np.any((vol_tod[lo:mm + 1] >= 2.0) & (sign * (col["Close"][lo:mm + 1] - col["Open"][lo:mm + 1]) < 0)))
                checks.append({**key, "minutes": c, "back_vwap": int(got["vwap"] < 0), "back_ema9": int(got["ema9_1"] < 0),
                               "rsi_under_50": int(got["rsi_1"] < 50), "macd_against": int(got["macd_1"] < 0),
                               "rsi5_under_50": int(got["rsi_5"] < 50) if np.isfinite(got["rsi_5"]) else np.nan,
                               "heavy_against": int(heavy), "rsi_1": got["rsi_1"], "vwap": got["vwap"], "ema9_1": got["ema9_1"],
                               "macd_1": got["macd_1"], "rsi_5": got["rsi_5"], "vol5_tod": got["vol5_tod"],
                               "d_rsi_1": got["rsi_1"] - at["rsi_1"], "d_vwap": got["vwap"] - at["vwap"]})
            first_stop = s_bar is not None and (t1_bar is None or s_bar <= t1_bar)
            group_name = "stopped" if first_stop else ("reached T1" if t1_bar is not None else "neither")
            for k in PATH:
                mm = em - 1 + k
                got = read(mm, sign, atr)
                if got is None:
                    continue
                paths.append({**key, "k": k, "outcome": group_name, "rsi_1": got["rsi_1"], "rsi_5": got["rsi_5"], "vwap": got["vwap"],
                              "ema9_1": got["ema9_1"], "ema20_1": got["ema20_1"], "macd_1": got["macd_1"], "vol_tod": got["vol_tod"],
                              "price_r": sign * (col["Close"][mm] - fill) / risk})
            event = ("stop", s_bar) if first_stop else (("target", t1_bar) if t1_bar is not None else None)
            if event is not None:
                for j in BEFORE:
                    mm = em + event[1] - j
                    if mm < em - 1:
                        continue
                    got = read(mm, sign, atr)
                    if got is not None:
                        before.append({**key, "event": event[0], "minutes_before": j, "minutes_after_fill": event[1],
                                       **{name: got[name] for name in ("rsi_1", "rsi_5", "vwap", "ema9_1", "ema20_1", "macd_1", "stoch_1",
                                                                       "vol_tod", "vol5_tod")},
                                       "price_r": sign * (col["Close"][mm] - fill) / risk})
    print(f"{symbol}: {len(fills)} trades, {len(checks)} checkpoint rows, {len(paths)} path rows, {len(before)} before-event rows", flush=True)
    return {"fill": pd.DataFrame(fills), "checks": pd.DataFrame(checks), "paths": pd.DataFrame(paths), "before": pd.DataFrame(before)}


def main() -> int:
    p = argparse.ArgumentParser()
    for name in ("program", "bars-dir", "out"):
        p.add_argument(f"--{name}", required=True)
    a = p.parse_args()
    with Pool(3) as pool:
        got = pool.map(run_symbol, [(s, a.program, a.bars_dir) for s in ("IWM", "QQQ", "SPY")])
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    sums = []
    for name in ("fill", "checks", "paths", "before"):
        frame = pd.concat([g[name] for g in got], ignore_index=True)
        with open(out / f"{name}.csv.gz", "wb") as handle:
            with gzip.GzipFile(filename="", mode="wb", fileobj=handle, mtime=0) as zipped:
                zipped.write(frame.to_csv(index=False, float_format="%.6g").encode())
        sums.append(f"{hashlib.sha256((out / f'{name}.csv.gz').read_bytes()).hexdigest()}  {name}.csv.gz")
        print(f"{name}: {len(frame)} rows")
    (out / "SHA256SUMS").write_text("\n".join(sums) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
