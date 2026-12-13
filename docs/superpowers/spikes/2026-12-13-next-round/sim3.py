"""Spike runner for the next intraday round (prereg.md): writes the ``data/`` folder.

One pass over the decision set per symbol.

- parity: production's own choice through ``trades.run_side``; must equal the
  baseline ledger row for row, and the spike's bar walk must return
  production's three exits on the unfiltered ladder, or the run stops.
- step 1: one row per baseline trade with every exit under every stop, on the
  ladder of audit defect (a): the brief's targets strictly beyond the fill.
- step 2: the Strat entries on the break. Every row is written by
  ``trades.run_side``; this file registers the entry scan, hands ``run_side``
  the record each family describes and, for these runs only, lets the brief's
  ladder be empty (a trade with no target beyond the fill is held).
- step 3 features on each baseline trade; the cluster's forward entries; the
  stored alerts on both with-stop windows.

    python3 docs/superpowers/spikes/2026-12-13-next-round/sim3.py --maps <maps dir> --bars-dir <bars dir> \
        --baseline <baseline trades.csv> --round-one <first round out dir> --alerts <signal_alerts_live.csv> \
        --forward <forward.sh work dir> --data docs/superpowers/spikes/2026-12-13-next-round/data
"""
from __future__ import annotations

import argparse
import copy
import gzip
import hashlib
import io
import math
import sys
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(HERE.parent / "2026-12-13-fairer-yardstick"))
sys.path.insert(0, str(HERE))

from lib import playbook_rules as rules  # noqa: E402
from lib.strat import StratClassifier  # noqa: E402
from scripts.analysis.level_study import trades  # noqa: E402
import monitor_window  # noqa: E402
import sim2  # noqa: E402  (the bar walk, the five-minute close scan, the volume tables)

TOUCH = "touch-extremes-v1"
EXITS = [rules.EXIT_T1_OR_LOSS, rules.EXIT_RATCHET, rules.EXIT_HOLD]
BASE_CHOICES = {"entry": rules.ENTRY_CONFIRMED_CLOSE, "filter": rules.FILTER_DAY_TYPE,
                "stop": rules.STOP_STRUCTURAL, "exits": EXITS}
T_CHOICES = {"entry": "strat-on-break", "filter": rules.FILTER_DAY_TYPE, "stop": rules.STOP_STRUCTURAL,
             "exits": EXITS}
L_CHOICES = {"entry": "strat-on-break", "filter": "none-spike", "stop": rules.STOP_FIVE_MINUTE_FLOORED,
             "exits": EXITS}

EXIT_NAMES = ("ratchet", "hold", "partial_runner", "partial_be", "trail050", "trail100", "closeback", "noon")
STOP_NAMES = ("structural", "five", "quarter")
QUARTER_ATR = 0.25
NOON_MINUTE = 150
TIMEFRAMES = (5, 15, 60)
CONTINUITY = (15, 60)
PATTERNS = ("2-1-2", "3-1-2", "2-2", "any")
LEVEL_PAD_ATR = 0.10
LAST_FILL_MINUTE = 330          # 15:00 ET
FIRST_MINUTES = 5
FORWARD_START = "2026-11-19"
PARITY_TOLERANCE = 1e-9
KEY = ["symbol", "day", "side"]
STEP2_COLUMNS = ["run", "symbol", "day", "side", "pattern", "atr", "entry_min", "fill", "stop", "risk_atr",
                 "T1", "T2", "T3", "ladder_rungs", "ratchet_r", "ratchet_max_rung", "ratchet_exit_reason",
                 "ratchet_exit_bar"]

CTX: dict = {}


# ─── Step 1: every exit under every stop, on the baseline's own trades ─────

def paired_row(bars: rules.SideBars, side: str, record: dict, row: dict) -> dict:
    sign = rules.direction_sign(side)
    atr = float(record["atr"])
    fill_bar = int(row["confirm_bar"]) + 1
    fill = float(row["fill"])
    stop0 = float(row["stop"])
    brief = trades._targets(record["sides"][side])
    trigger = float(record["sides"][side]["trigger"])

    # The gate: production's three exits from the spike's walk on production's ladder.
    for name, kw in (("ratchet_r", {"ratchet": True}), ("hold_r", {}), ("t1_or_loss_r", {"exit_rung": 1})):
        value = sim2.walk(bars, side, fill_bar, fill, stop0, brief, **kw)[0]
        if abs(value - float(row[name])) > PARITY_TOLERANCE:
            raise RuntimeError(f"{row['symbol']} {row['day']} {side}: spike walk {name} {value} "
                               f"is not production's {row[name]}")

    ladder = [t for t in brief if sign * (t - fill) > 0]     # audit defect (a)
    group = slice(fill_bar - rules.PARAMS["group_bars"], fill_bar)
    adverse = (bars.touch_low if sign == 1 else bars.touch_high)[group]
    five = rules.stop_five_minute_floored(side, fill=fill, group_extreme=float(adverse.min() if sign == 1
                                                                            else adverse.max()), atr=atr)
    stops = {"structural": stop0, "five": five.stop if five.status == "ok" else math.nan,
             "quarter": fill - sign * QUARTER_ATR * atr}
    back = sim2._group_close_exits(bars, fill_bar, lambda c: sign * (c - trigger) <= 0)
    later = np.nonzero(bars.minute >= NOON_MINUTE)[0]
    noon = int(later[0]) if len(later) else -1

    out = {"symbol": row["symbol"], "day": row["day"], "side": side, "atr": atr, "entry_min": row["entry_min"],
           "confirm_bar": int(row["confirm_bar"]), "fill": fill, "trigger": trigger, "stop": stop0,
           "brief_targets": len(brief), "targets_beyond_fill": len(ladder),
           "ledger_ratchet_r": row["ratchet_r"], "ledger_hold_r": row["hold_r"],
           "ledger_t1_or_loss_r": row["t1_or_loss_r"], "ledger_risk_atr": row["risk_atr"]}
    for i in range(trades.MAX_TARGETS):
        out[f"T{i + 1}"] = ladder[i] if i < len(ladder) else math.nan
    for name, stop in stops.items():
        if not math.isfinite(stop):
            out[f"risk_{name}"] = math.nan
            out.update({f"{exit_name}_{name}": math.nan for exit_name in EXIT_NAMES})
            continue

        def run(stop=stop, **kw):
            return sim2.walk(bars, side, fill_bar, fill, stop, ladder, **kw)

        ratchet = run(ratchet=True)
        t1 = run(exit_rung=1)[0]
        values = {"ratchet": ratchet[0], "hold": run()[0],
                  "partial_runner": 0.5 * t1 + 0.5 * ratchet[0],
                  "partial_be": 0.5 * t1 + 0.5 * run(be_once=True)[0],
                  "trail050": run(trail=0.5 * atr)[0], "trail100": run(trail=1.0 * atr)[0],
                  "closeback": run(ratchet=True, early=lambda i, reached: i in back)[0],
                  "noon": run(ratchet=True, early=lambda i, reached: i == noon)[0]}
        out[f"risk_{name}"] = sign * (fill - stop) / atr
        out.update({f"{exit_name}_{name}": value for exit_name, value in values.items()})
        if name == "structural":
            out["ratchet_max_rung"] = ratchet[3]
            out["ratchet_exit_reason"] = ratchet[2]
    return out


# ─── Step 2: Strat patterns, entry on the break ────────────────────────────

def strat_signals(bars: rules.SideBars, tf: int) -> list[dict]:
    """Every break of a setup bar on *tf*-minute bars, in time order, filled on the break."""
    ids = bars.minute // tf
    keys = np.unique(ids)
    index_of = {int(k): np.nonzero(ids == k)[0] for k in keys}
    high = {k: float(bars.touch_high[idx].max()) for k, idx in index_of.items()}
    low = {k: float(bars.touch_low[idx].min()) for k, idx in index_of.items()}
    ordered = [int(k) for k in keys]
    label = {}
    for prev, cur in zip(ordered, ordered[1:]):
        if cur == prev + 1:
            label[cur] = StratClassifier.classify_candle(high[cur], low[cur], high[prev], low[prev])
    opens = {t: {} for t in CONTINUITY}
    for t in CONTINUITY:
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
        minute = int(bars.minute[j])
        if minute > LAST_FILL_MINUTE:
            continue
        sign = 1 if bullish else -1
        fill = max(float(bars.open[j]), high[b]) if bullish else min(float(bars.open[j]), low[b])
        tfc = all(sign * (fill - opens[t][minute // t]) > 0 for t in CONTINUITY)
        out.append({"side": "CALL" if bullish else "PUT", "j": j, "fill": fill, "pattern": kind,
                    "b_high": high[b], "b_low": low[b], "tfc": tfc})
    out.sort(key=lambda s: s["j"])
    return out


def _entry_on_break(name: str):
    def rule(bars, side, trigger):
        signal = CTX.get(side)
        if signal is None:
            return rules.Entry(rule=name, status="no_cross", fill_bar=None, fill=math.nan, entry_min=None,
                               confirm_bar=None, group_extreme=math.nan)
        j = signal["j"]
        far = signal["b_low"] if side == "CALL" else signal["b_high"]
        return rules.Entry(rule=name, status="entered", fill_bar=j, fill=float(signal["fill"]),
                           entry_min=int(bars.minute[j]), confirm_bar=j, group_extreme=float(far))
    return rule


def _ladder_may_be_empty(side, *, trigger, targets, guides, levels=None, ranges=None, unspaced=None):
    """brief-v1 for the step 2 runs: the record's targets as given (already
    the prices beyond the fill), and an empty list is a trade held under its stop."""
    return rules.Ladder(rules.LADDER_BRIEF, "ok", "brief", rules._finite_prices(targets, "target"))


def register() -> None:
    rules.ENTRY_RULES["strat-on-break"] = _entry_on_break("strat-on-break")
    rules.FILTER_RULES["none-spike"] = sim2._no_filter


def _first(signals: list[dict], side: str, atr: float, prices: list[float], need_tfc: bool,
           pattern: str) -> dict | None:
    pad = LEVEL_PAD_ATR * atr
    for s in signals:
        if s["side"] != side or (need_tfc and not s["tfc"]) or (pattern != "any" and s["pattern"] != pattern):
            continue
        if any(s["b_low"] - pad <= p <= s["b_high"] + pad for p in prices):
            return s
    return None


def strat_rows(bars: rules.SideBars, record: dict, flagged: int, add, skip) -> None:
    atr = float(record["atr"])
    brief = sim2._brief_prices(record)
    production_ladder = rules.LADDER_RULES[rules.LADDER_BRIEF]
    rules.LADDER_RULES[rules.LADDER_BRIEF] = _ladder_may_be_empty
    try:
        for tf in TIMEFRAMES:
            signals = strat_signals(bars, tf)
            for need_tfc in (False, True):
                for pattern in PATTERNS:
                    tag = f"{tf}-{'tfc' if need_tfc else 'all'}-{pattern}"
                    for family, choices in (("L", L_CHOICES), ("T", T_CHOICES)):
                        run = f"{family}-{tag}"
                        CTX.clear()
                        synthetic = copy.copy(record)
                        synthetic["sides"] = {}
                        for side in trades.SIDES:
                            sign = rules.direction_sign(side)
                            own = record["sides"][side]
                            if family == "L":
                                signal = _first(signals, side, atr, brief, need_tfc, pattern)
                            else:
                                trigger = own["trigger"]
                                has_plan = (trigger is not None and math.isfinite(float(trigger))
                                            and len(own.get("targets") or []) > 0)
                                signal = (_first(signals, side, atr, [float(trigger)], need_tfc, pattern)
                                          if has_plan else None)
                            CTX[side] = signal
                            if signal is None:
                                synthetic["sides"][side] = (own if family == "T"
                                                            else {"trigger": None, "stop": None, "targets": []})
                                continue
                            fill = signal["fill"]
                            if family == "L":
                                ahead = sorted((p for p in brief if sign * (p - fill) > 0),
                                               key=lambda p: sign * p)[:trades.MAX_TARGETS]
                                near, far = ((signal["b_high"], signal["b_low"]) if sign == 1
                                             else (signal["b_low"], signal["b_high"]))
                                synthetic["sides"][side] = {"trigger": near, "stop": far,
                                                            "targets": [{"price": p} for p in ahead]}
                            else:
                                ahead = [p for p in trades._targets(own) if sign * (p - fill) > 0]
                                synthetic["sides"][side] = {"trigger": own["trigger"], "stop": own["stop"],
                                                            "targets": [{"price": p} for p in ahead]}
                        for side in trades.SIDES:
                            if CTX[side] is None:
                                skip(run, "no_signal")
                                continue
                            row = trades.run_side(bars, side, synthetic, choices, TOUCH, flagged)
                            if not row["traded"]:
                                skip(run, str(row["skip_reason"]))
                                continue
                            row["run"] = run
                            row["pattern"] = CTX[side]["pattern"]
                            add({column: row.get(column) for column in STEP2_COLUMNS})
    finally:
        rules.LADDER_RULES[rules.LADDER_BRIEF] = production_ladder
        CTX.clear()


# ─── The run ───────────────────────────────────────────────────────────────

def run_symbol(args: tuple) -> tuple:
    symbol, maps_path, bars_dir = args
    register()
    maps = trades.read_maps(Path(maps_path) / f"maps-{symbol}.jsonl")
    days = maps[symbol]
    tradable = sorted(day for day in days if trades.map_status(days[day]) == trades.MAP_OK)
    months = sorted({day[:7] for day in tradable})
    sessions = trades.sessions_by_day(trades.read_symbol_bars(bars_dir, symbol, months=months), tradable)
    _premarket, cumulative = sim2.volume_tables(bars_dir, symbol)
    first_volume = cumulative[FIRST_MINUTES - 1]
    parity, paired, step2 = [], [], []
    skips: Counter = Counter()
    n_sessions = 0
    for day in tradable:
        if day not in sessions:
            continue
        n_sessions += 1
        record = days[day]
        touched, flagged = trades.touch_columns(sessions[day], TOUCH)
        bars = rules.SideBars.from_frame(touched)
        prior_close = record.get("prior_close")
        gap_atr = ((float(bars.open[0]) - float(prior_close)) / float(record["atr"])
                   if prior_close is not None and math.isfinite(float(prior_close)) else math.nan)
        rvol5 = sim2.relative(first_volume, day)
        for side in trades.SIDES:
            row = trades.run_side(bars, side, record, BASE_CHOICES, TOUCH, flagged)
            parity.append({k: row.get(k) for k in KEY + ["traded", "ratchet_r", "hold_r", "t1_or_loss_r"]})
            if row["traded"]:
                out = paired_row(bars, side, record, row)
                out.update(gap_atr=gap_atr, rvol5=rvol5)
                paired.append(out)
        strat_rows(bars, record, flagged, step2.append, lambda run, why: skips.update([(run, why)]))
    print(f"{symbol}: {n_sessions} sessions, {len(paired)} baseline trades, {len(step2)} step 2 trades", flush=True)
    return pd.DataFrame(parity), pd.DataFrame(paired), pd.DataFrame(step2, columns=STEP2_COLUMNS), skips


def write_gz(frame: pd.DataFrame, path: Path) -> None:
    """A gzipped CSV whose bytes depend only on the rows (no timestamp in the header)."""
    text = frame.to_csv(index=False, float_format="%.10g").encode()
    with open(path, "wb") as handle:
        with gzip.GzipFile(filename="", mode="wb", fileobj=handle, mtime=0) as zipped:
            zipped.write(text)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--maps", required=True)
    p.add_argument("--bars-dir", required=True)
    p.add_argument("--baseline", required=True)
    p.add_argument("--round-one", required=True)
    p.add_argument("--alerts", required=True)
    p.add_argument("--forward", required=True)
    p.add_argument("--data", required=True)
    p.add_argument("--symbols", default="IWM,QQQ,SPY")
    a = p.parse_args()
    data = Path(a.data)
    data.mkdir(parents=True, exist_ok=True)

    jobs = [(s, a.maps, a.bars_dir) for s in a.symbols.split(",")]
    with Pool(len(jobs)) as pool:
        results = pool.map(run_symbol, jobs)
    parity = pd.concat([r[0] for r in results], ignore_index=True)
    paired = pd.concat([r[1] for r in results], ignore_index=True)
    step2 = pd.concat([r[2] for r in results], ignore_index=True)
    skips: Counter = Counter()
    for r in results:
        skips.update(r[3])

    # Parity with the ledger, row for row.
    baseline = pd.read_csv(a.baseline)
    baseline["traded"] = baseline["traded"].astype(bool)
    # The ledger also lists sessions the export has no bars for; none of those traded.
    merged = baseline[KEY + ["traded", "ratchet_r"]].merge(parity, on=KEY, how="left", suffixes=("", "_spike"),
                                                           indicator=True)
    absent = merged["_merge"] != "both"
    if merged.loc[absent, "traded"].any() or len(parity) != int((~absent).sum()):
        raise RuntimeError("the parity run does not cover the baseline ledger's traded rows")
    merged = merged[~absent]
    if not (merged["traded"] == merged["traded_spike"].astype(bool)).all():
        raise RuntimeError("the parity run does not trade the baseline ledger's rows")
    both = merged[merged["traded"]]
    if not np.allclose(both["ratchet_r"], both["ratchet_r_spike"], rtol=0, atol=1e-12):
        raise RuntimeError("the parity run's ratchet R is not the baseline ledger's")
    print(f"parity: {len(merged)} rows compared ({int(absent.sum())} ledger rows without bars, none traded), "
          f"{int(merged['traded'].sum())} traded in both, ratchet R equal to 1e-12")

    # The prior day's bar type, from the first round's export of production's labels.
    ftfc = pd.concat([pd.read_csv(f) for f in sorted((Path(a.round_one) / "ftfc").glob("ftfc-*.csv"))],
                     ignore_index=True)[["symbol", "day", "available", "label_1d"]]
    paired = paired.merge(ftfc.rename(columns={"available": "label_available"}), on=["symbol", "day"],
                          how="left", validate="m:1")

    # The cluster, forward.
    forward = []
    for fill in ("touch", "next-open"):
        entries = pd.read_csv(Path(a.forward) / f"clusters-{fill}" / "entries.csv")
        keep = entries[(entries["kind"] == "PM50 cluster") & entries["before_11"].astype(bool)
                       & (entries["day"] >= FORWARD_START)]
        forward.append(keep)
    forward = pd.concat(forward, ignore_index=True)
    sessions = sorted(p.stem for p in (Path(a.forward) / "maps").glob("*.jsonl"))
    forward_days = set()
    for symbol in a.symbols.split(","):
        days = trades.read_maps(Path(a.forward) / "maps" / f"maps-{symbol}.jsonl")[symbol]
        forward_days |= {d for d in days if d >= FORWARD_START}
    window = pd.DataFrame({"first_session": [min(forward_days)], "last_session": [max(forward_days)],
                           "sessions": [len(forward_days)], "map_files": [len(sessions)]})

    alerts = monitor_window.score(pd.read_csv(a.alerts), Path(a.maps), Path(a.bars_dir))
    skip_rows = pd.DataFrame([{"run": run, "skip_reason": why, "sides": n} for (run, why), n in sorted(skips.items())])

    files = {"baseline-ledger.csv.gz": baseline, "step1-trades.csv.gz": paired, "step2-trades.csv.gz": step2,
             "step2-skips.csv.gz": skip_rows, "cluster-forward.csv.gz": forward,
             "cluster-forward-window.csv.gz": window, "alerts-scored.csv.gz": alerts}
    sums = []
    for name, frame in files.items():
        write_gz(frame, data / name)
        digest = hashlib.sha256((data / name).read_bytes()).hexdigest()
        sums.append(f"{digest}  {name}")
        print(f"{name}: {len(frame)} rows, {(data / name).stat().st_size} bytes")
    (data / "SHA256SUMS").write_text("\n".join(sums) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
