"""Spike runner for the fairer-yardstick round (prereg.md, groups A, B, D and the volume features).

One pass over the decision set per symbol.

- ``parity``: production's own choice through ``trades.run_side``; must equal
  the baseline ledger row for row (checked by evaluate2.py).
- ``paired-<S>.csv``: one row per baseline trade with every exit and stop of
  groups A and B computed on that same entry. The bar walk here is
  production's ``_walk`` with more switches; with production's switches it
  must return production's three exits exactly, or the run stops.
- ``dt-*`` and ``dl-*``: the Strat entries of group D. Every row is written
  by ``trades.run_side``; this file only registers the entry scan and hands
  ``run_side`` the record the family describes.
- ``volume-<S>.csv``: premarket relative volume per session.

    python3 docs/superpowers/spikes/2026-12-13-fairer-yardstick/sim2.py \
        --maps <maps dir> --bars-dir <bars dir> --out <out dir>
"""
from __future__ import annotations

import argparse
import copy
import math
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO))

from lib import playbook_rules as rules  # noqa: E402
from lib.strat import StratClassifier  # noqa: E402
from scripts.analysis.level_study import trades  # noqa: E402

TOUCH = "touch-extremes-v1"
EXITS = [rules.EXIT_T1_OR_LOSS, rules.EXIT_RATCHET, rules.EXIT_HOLD]
BASE_CHOICES = {"entry": rules.ENTRY_CONFIRMED_CLOSE, "filter": rules.FILTER_DAY_TYPE,
                "stop": rules.STOP_STRUCTURAL, "exits": EXITS}

TRAIL_K = (0.25, 0.50, 0.75, 1.00)
STOP_K = (0.15, 0.25, 0.35, 0.50, 0.75, 1.00)
TIME_N = (15, 30, 60, 90, 120)
NOON_MINUTE = 150
TIMEFRAMES = (5, 15, 60)
LEVEL_PAD_ATR = 0.10
LAST_FILL_MINUTE = 330          # 15:00 ET
RVOL_SESSIONS = 20
RVOL_MIN_SESSIONS = 10
PARITY_TOLERANCE = 1e-9

CTX: dict = {}                  # the session's Strat entries, read by the registered entry rule


# ─── The bar walk: production's _walk with more switches ───────────────────

def walk(bars: rules.SideBars, side: str, fill_bar: int, fill: float, stop: float, targets, *,
         ratchet: bool = False, exit_rung: int = 0, be_once: bool = False,
         trail: float | None = None, early=None) -> tuple[float, int, str, int]:
    """Returns (R, exit bar, reason, rungs reached). On every bar, in
    production's order: an *early* exit at the bar's open (bars after the fill
    bar only), the current stop, the targets touched, the exit at rung
    *exit_rung*, then the stop move. *ratchet*: production's move (the fill
    at T1, T(k-1) at Tk); *be_once*: the fill at T1 and no further; *trail*:
    the most favourable touch since the fill less that distance in price."""
    sign = rules.direction_sign(side)
    n = len(bars)
    risk = sign * (fill - stop)
    if risk <= 0:
        raise ValueError("the fill is at or beyond the stop")
    ladder = [float(t) for t in targets]
    favourable = bars.touch_high if sign == 1 else bars.touch_low
    adverse = bars.touch_low if sign == 1 else bars.touch_high
    better = max if sign == 1 else min

    def r_of(price: float) -> float:
        return sign * (price - fill) / risk

    current = stop
    moved = False
    reached = 0
    extreme = fill
    for i in range(fill_bar, n):
        if early is not None and i > fill_bar and early(i, reached):
            price = float(bars.open[i])
            return r_of(price), i, "early", reached
        if sign * (adverse[i] - current) <= 0:
            price = current if i == fill_bar else (min(current, bars.open[i]) if sign == 1
                                                   else max(current, bars.open[i]))
            while reached < len(ladder) and sign * (favourable[i] - ladder[reached]) >= 0:
                reached += 1
            return r_of(float(price)), i, ("moved_stop" if moved else "stop"), reached
        while reached < len(ladder) and sign * (favourable[i] - ladder[reached]) >= 0:
            reached += 1
        extreme = better(extreme, float(favourable[i]))
        if exit_rung and reached >= exit_rung:
            return r_of(ladder[exit_rung - 1]), i, "target", reached
        new = current
        if (ratchet or be_once) and reached >= 1:
            level = fill if (reached == 1 or be_once) else ladder[reached - 2]
            new = better(new, level)
        if trail is not None:
            new = better(new, extreme - sign * trail)
        if new != current:
            current, moved = new, True
    last = float(bars.close[n - 1])
    return r_of(last), n - 1, "close", reached


def _group_close_exits(bars: rules.SideBars, fill_bar: int, behind) -> set[int]:
    """Bars at whose open a five-minute close rule exits: the bar after each
    of production's groups (bars 1-5, 6-10, ...) whose closing bar is at or
    after the fill bar and whose close meets *behind*."""
    size = rules.PARAMS["group_bars"]
    out = set()
    for close_bar in range(size - 1, len(bars) - 1, size):
        if close_bar >= fill_bar and behind(float(bars.close[close_bar])):
            out.add(close_bar + 1)
    return out


def paired_row(bars: rules.SideBars, side: str, record: dict, row: dict) -> dict:
    """Groups A and B on one baseline trade."""
    sign = rules.direction_sign(side)
    atr = float(record["atr"])
    fill_bar = int(row["confirm_bar"]) + 1
    fill = float(row["fill"])
    stop = float(row["stop"])
    targets = trades._targets(record["sides"][side])
    trigger = float(record["sides"][side]["trigger"])
    opposite = record["sides"]["PUT" if side == "CALL" else "CALL"]["trigger"]
    risk_atr = sign * (fill - stop) / atr
    out = {"symbol": row["symbol"], "day": row["day"], "side": side, "entry_min": row["entry_min"],
           "confirm_bar": int(row["confirm_bar"]), "atr": atr, "risk_atr": risk_atr,
           "ratchet_r": row["ratchet_r"], "hold_r": row["hold_r"], "t1_r": row["t1_or_loss_r"],
           "ratchet_max_rung": row["ratchet_max_rung"]}

    def run(stop_price: float = stop, ladder=targets, **kw) -> float:
        return walk(bars, side, fill_bar, fill, stop_price, ladder, **kw)[0]

    # The gate: production's three exits from this walk.
    check = {"ratchet_r": run(ratchet=True), "hold_r": run(), "t1_r": run(exit_rung=1)}
    for name, value in check.items():
        if abs(value - float(out[name])) > PARITY_TOLERANCE:
            raise RuntimeError(f"{row['symbol']} {row['day']} {side}: spike walk {name} {value} "
                               f"is not production's {out[name]}")
    ratchet_r, t1_r = check["ratchet_r"], check["t1_r"]

    out["a3"] = 0.5 * t1_r + 0.5 * ratchet_r
    out["a4"] = 0.5 * t1_r + 0.5 * run(be_once=True)
    out["a5"] = (t1_r + run(ratchet=True, exit_rung=2 if len(targets) >= 2 else 0) + ratchet_r) / 3.0
    for k in TRAIL_K:
        out[f"a6_{k:.2f}"] = run(trail=k * atr)
    if opposite is not None and math.isfinite(float(opposite)):
        opp = float(opposite)
        bars_a7 = _group_close_exits(bars, fill_bar, lambda c: -sign * (c - opp) > 0)
        out["a7"] = run(ratchet=True, early=lambda i, reached: i in bars_a7)
    else:
        out["a7"] = np.nan
    bars_a8 = _group_close_exits(bars, fill_bar, lambda c: sign * (c - trigger) <= 0)
    out["a8"] = run(ratchet=True, early=lambda i, reached: reached == 0 and i in bars_a8)
    later = np.nonzero(bars.minute >= NOON_MINUTE)[0]
    noon = int(later[0]) if len(later) else -1
    out["a9"] = run(ratchet=True, early=lambda i, reached: reached == 0 and i == noon)

    # A10 and A11: the nearest level of the level set strictly beyond the fill and before T1.
    level_set = trades._level_set(record, trades.LEVELS_MAP)
    out["level_set"] = level_set.status
    out["near_level"] = np.nan
    if level_set.status == "ok":
        t1 = targets[0]
        between = [price for price, _names in level_set.levels
                   if sign * (price - fill) > rules.LEVEL_TOLERANCE and sign * (t1 - price) > rules.LEVEL_TOLERANCE]
        if between:
            near = min(between) if sign == 1 else max(between)
            out["near_level"] = near
            out["a10"] = run(ladder=[near] + targets, ratchet=True)
            out["a11"] = run(ladder=[near], exit_rung=1) / 3.0 + ratchet_r * 2.0 / 3.0
        else:
            out["a10"] = ratchet_r
            out["a11"] = ratchet_r
    else:
        out["a10"] = np.nan
        out["a11"] = np.nan

    # Group B. A stop that differs from the baseline's carries its own risk in ATR.
    for k in STOP_K:
        out[f"b1_{k:.2f}"] = run(stop_price=fill - sign * k * atr, ratchet=True)
    group = slice(fill_bar - rules.PARAMS["group_bars"], fill_bar)
    adverse = (bars.touch_low if sign == 1 else bars.touch_high)[group]
    five = rules.stop_five_minute_floored(side, fill=fill, group_extreme=float(adverse.min() if sign == 1
                                                                            else adverse.max()), atr=atr)
    out["b2"] = run(stop_price=five.stop, ratchet=True)
    out["b2_risk_atr"] = five.risk_atr
    for n in TIME_N:
        mark = fill_bar + n
        out[f"b3_{n}"] = run(ratchet=True, early=lambda i, reached, mark=mark: reached == 0 and i == mark)
        behind = mark < len(bars) and sign * (float(bars.close[mark - 1]) - fill) <= 0
        out[f"b4_{n}"] = run(ratchet=True, early=lambda i, reached, mark=mark, behind=behind: behind and i == mark)
    return out


# ─── Group D: Strat patterns on intraday bars ──────────────────────────────

def strat_signals(bars: rules.SideBars, tf: int) -> list[dict]:
    """Every break of a setup bar on *tf*-minute bars, in time order."""
    ids = bars.minute // tf
    keys = np.unique(ids)
    index_of = {int(k): np.nonzero(ids == k)[0] for k in keys}
    high = {k: float(bars.touch_high[idx].max()) for k, idx in index_of.items()}
    low = {k: float(bars.touch_low[idx].min()) for k, idx in index_of.items()}
    label = {}
    ordered = [int(k) for k in keys]
    for prev, cur in zip(ordered, ordered[1:]):
        if cur == prev + 1:
            label[cur] = StratClassifier.classify_candle(high[cur], low[cur], high[prev], low[prev])
    opens = {t: {} for t in TIMEFRAMES}
    for t in TIMEFRAMES:
        t_ids = bars.minute // t
        for i in range(len(bars) - 1, -1, -1):
            opens[t][int(t_ids[i])] = float(bars.open[i])     # ends on each bar's first minute
    out = []
    for b in ordered:
        c = b + 1
        if b not in label or c not in index_of:
            continue
        kind = None
        if label[b] == "1":
            before = label.get(b - 1)
            if before in ("2U", "2D"):
                kind = "2-1-2"
            elif before == "3":
                kind = "3-1-2"
        idx = index_of[c]
        up = idx[bars.touch_high[idx] > high[b]]
        down = idx[bars.touch_low[idx] < low[b]]
        j_up = int(up[0]) if len(up) else None
        j_down = int(down[0]) if len(down) else None
        if j_up is None and j_down is None:
            continue
        if j_up is not None and j_down is not None and j_up == j_down:
            continue
        bullish = j_down is None or (j_up is not None and j_up < j_down)
        j = j_up if bullish else j_down
        if kind is None:
            if (label[b] == "2D" and bullish) or (label[b] == "2U" and not bullish):
                kind = "2-2"
            else:
                continue
        if j + 1 >= len(bars) or int(bars.minute[j + 1]) > LAST_FILL_MINUTE:
            continue
        sign = 1 if bullish else -1
        minute = int(bars.minute[j])
        close = float(bars.close[j])
        tfc = all(sign * (close - opens[t][minute // t]) > 0 for t in TIMEFRAMES)
        out.append({"side": "CALL" if bullish else "PUT", "j": j, "pattern": kind, "b_high": high[b],
                    "b_low": low[b], "tfc": tfc})
    out.sort(key=lambda s: s["j"])
    return out


def _strat_entry(name: str):
    def rule(bars, side, trigger):
        signal = CTX.get(side)
        nothing = dict(rule=name, fill_bar=None, fill=math.nan, entry_min=None, confirm_bar=None,
                       group_extreme=math.nan)
        if signal is None:
            return rules.Entry(status="no_cross", **nothing)
        j = signal["j"]
        far = signal["b_low"] if side == "CALL" else signal["b_high"]
        return rules.Entry(rule=name, status="entered", fill_bar=j + 1, fill=float(bars.open[j + 1]),
                           entry_min=int(bars.minute[j + 1]), confirm_bar=j, group_extreme=float(far))
    return rule


def _no_filter(bars, side, fill_bar, opposite_trigger, atr):
    before = slice(0, fill_bar)
    range_atr = float((bars.touch_high[before].max() - bars.touch_low[before].min()) / atr)
    return rules.Filter("none-spike", True, None, None, range_atr)


def register() -> None:
    rules.ENTRY_RULES["strat-break"] = _strat_entry("strat-break")
    rules.FILTER_RULES["none-spike"] = _no_filter


def _brief_prices(record: dict) -> list[float]:
    prices = set()
    for side in trades.SIDES:
        rec = record["sides"][side]
        for value in [rec.get("trigger"), rec.get("stop")] + [t["price"] for t in rec.get("targets") or []]:
            if value is not None and math.isfinite(float(value)):
                prices.add(float(value))
    return sorted(prices)


def _first(signals: list[dict], side: str, atr: float, prices: list[float], need_tfc: bool) -> dict | None:
    pad = LEVEL_PAD_ATR * atr
    for s in signals:
        if s["side"] != side or (need_tfc and not s["tfc"]):
            continue
        if any(s["b_low"] - pad <= p <= s["b_high"] + pad for p in prices):
            return s
    return None


DT_CHOICES = {"entry": "strat-break", "filter": rules.FILTER_DAY_TYPE, "stop": rules.STOP_STRUCTURAL,
              "exits": EXITS}
DL_CHOICES = {"entry": "strat-break", "filter": "none-spike", "stop": rules.STOP_FIVE_MINUTE_FLOORED,
              "exits": EXITS}


def strat_rows(bars: rules.SideBars, record: dict, flagged: int, add) -> None:
    atr = float(record["atr"])
    brief = _brief_prices(record)
    for tf in TIMEFRAMES:
        signals = strat_signals(bars, tf)
        for need_tfc in (False, True):
            tag = f"{tf}{'-tfc' if need_tfc else ''}"
            # D-T: the pattern at the side's own trigger, the brief's plan.
            CTX.clear()
            for side in trades.SIDES:
                trigger = record["sides"][side]["trigger"]
                if trigger is not None and math.isfinite(float(trigger)):
                    CTX[side] = _first(signals, side, atr, [float(trigger)], need_tfc)
            for side in trades.SIDES:
                row = trades.run_side(bars, side, record, DT_CHOICES, TOUCH, flagged)
                row["pattern"] = CTX[side]["pattern"] if CTX.get(side) else ""
                add(f"dt-{tag}", row)
            # D-L: the pattern at any brief price, the setup bar's stop, brief prices ahead as targets.
            CTX.clear()
            synthetic = copy.copy(record)
            synthetic["sides"] = {}
            for side in trades.SIDES:
                sign = rules.direction_sign(side)
                signal = _first(signals, side, atr, brief, need_tfc)
                CTX[side] = signal
                if signal is None:
                    synthetic["sides"][side] = {"trigger": None, "stop": None, "targets": []}
                    continue
                fill = float(bars.open[signal["j"] + 1])
                ahead = sorted((p for p in brief if sign * (p - fill) > rules.LEVEL_TOLERANCE),
                               key=lambda p: sign * p)[:trades.MAX_TARGETS]
                near, far = ((signal["b_high"], signal["b_low"]) if sign == 1
                             else (signal["b_low"], signal["b_high"]))
                synthetic["sides"][side] = {"trigger": near, "stop": far,
                                            "targets": [{"price": p} for p in ahead]}
            for side in trades.SIDES:
                row = trades.run_side(bars, side, synthetic, DL_CHOICES, TOUCH, flagged)
                row["pattern"] = CTX[side]["pattern"] if CTX.get(side) else ""
                add(f"dl-{tag}", row)
    CTX.clear()


# ─── Volume ────────────────────────────────────────────────────────────────

def volume_tables(bars_dir: str, symbol: str) -> tuple[pd.Series, pd.DataFrame]:
    """Premarket volume (04:00 to 09:25 ET) per date, and cumulative regular
    session volume per date by minute after 09:30."""
    frames = [pd.read_parquet(f, columns=["ts", "volume"]) for f in trades.bars_files(bars_dir, symbol)]
    raw = pd.concat(frames, ignore_index=True)
    local = pd.to_datetime(raw["ts"]).dt.tz_convert("America/New_York")
    minute = (local.dt.hour * 60 + local.dt.minute).to_numpy()
    day = local.dt.strftime("%Y-%m-%d").to_numpy()
    volume = raw["volume"].to_numpy(dtype=float)
    pre = (minute >= 4 * 60) & (minute < 9 * 60 + 25)
    premarket = pd.Series(volume[pre]).groupby(day[pre]).sum()
    rth = (minute >= 9 * 60 + 30) & (minute < 16 * 60)
    table = (pd.DataFrame({"day": day[rth], "minute": minute[rth] - (9 * 60 + 30), "volume": volume[rth]})
             .pivot_table(index="day", columns="minute", values="volume", aggfunc="sum")
             .reindex(columns=range(390)))
    return premarket.sort_index(), table.sort_index().fillna(0.0).cumsum(axis=1)


def relative(series_by_day: pd.Series, day: str) -> float:
    """The day's value over the mean of the prior RVOL_SESSIONS dates that have one."""
    if day not in series_by_day.index:
        return math.nan
    prior = series_by_day.loc[:day].iloc[:-1].dropna().tail(RVOL_SESSIONS)
    value = series_by_day.loc[day]
    if len(prior) < RVOL_MIN_SESSIONS or not math.isfinite(value) or prior.mean() <= 0:
        return math.nan
    return float(value / prior.mean())


# ─── The run ───────────────────────────────────────────────────────────────

def run_symbol(args: tuple) -> str:
    symbol, maps_path, bars_dir, out_dir = args
    register()
    maps = trades.read_maps(Path(maps_path) / f"maps-{symbol}.jsonl")
    days = maps[symbol]
    tradable = sorted(day for day in days if trades.map_status(days[day]) == trades.MAP_OK)
    months = sorted({day[:7] for day in tradable})
    sessions = trades.sessions_by_day(trades.read_symbol_bars(bars_dir, symbol, months=months), tradable)
    premarket, cumulative = volume_tables(bars_dir, symbol)
    ledgers: dict[str, list[dict]] = {}
    paired: list[dict] = []
    volume_rows: list[dict] = []

    def add(run: str, row: dict) -> None:
        ledgers.setdefault(run, []).append(row)

    for day in tradable:
        if day not in sessions:
            continue
        record = days[day]
        touched, flagged = trades.touch_columns(sessions[day], TOUCH)
        bars = rules.SideBars.from_frame(touched)
        volume_rows.append({"symbol": symbol, "day": day, "pre_rvol": relative(premarket, day)})
        for side in trades.SIDES:
            row = trades.run_side(bars, side, record, BASE_CHOICES, TOUCH, flagged)
            add("parity", row)
            if row["traded"]:
                out = paired_row(bars, side, record, row)
                bar = int(row["confirm_bar"])
                out["entry_rvol"] = (relative(cumulative[bar], day) if bar in cumulative.columns else math.nan)
                paired.append(out)
        strat_rows(bars, record, flagged, add)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(paired).to_csv(out / f"paired-{symbol}.csv", index=False)
    pd.DataFrame(volume_rows).to_csv(out / f"volume-{symbol}.csv", index=False)
    for run, rows in ledgers.items():
        (out / run).mkdir(exist_ok=True)
        pd.DataFrame(rows).to_csv(out / run / f"trades-{symbol}.csv", index=False)
    return f"{symbol}: {len(volume_rows)} sessions, {len(paired)} baseline trades"


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--maps", required=True)
    p.add_argument("--bars-dir", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--symbols", default="IWM,QQQ,SPY")
    a = p.parse_args()
    jobs = [(s, a.maps, a.bars_dir, a.out) for s in a.symbols.split(",")]
    with Pool(len(jobs)) as pool:
        for line in pool.imap_unordered(run_symbol, jobs):
            print(line, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
