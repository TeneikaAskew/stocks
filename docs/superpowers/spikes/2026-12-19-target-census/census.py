"""Targets hit from the 09:30 open, by ticker (prereg.md). A count: no entry, no stop, no R.

    python3 docs/superpowers/spikes/2026-12-19-target-census/census.py build --maps <maps dir> \
        --bars-dir <bars dir> --baseline-days <baseline-days.csv.gz> \
        --out docs/superpowers/spikes/2026-12-19-target-census/ledgers
    python3 docs/superpowers/spikes/2026-12-19-target-census/census.py tables \
        --ledgers docs/superpowers/spikes/2026-12-19-target-census/ledgers \
        --out docs/superpowers/spikes/2026-12-19-target-census/results
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO))

TOUCH = "touch-extremes-v1"
SYMBOLS = ("IWM", "QQQ", "SPY")
BLOCKS = ("P1", "P2", "P3", "P4", "P5")
BY_1030, BY_1200 = 60, 150
CARD = ("trigger", "T1", "T2", "T3", "guide 1", "guide 2", "guide 3")
BUCKETS = (("under 0.25 ATR", 0.0, 0.25), ("0.25 to 0.50 ATR", 0.25, 0.50), ("0.50 to 1.00 ATR", 0.50, 1.00),
           ("over 1.00 ATR", 1.00, 1e9))


def blocks_of(days) -> dict:
    days = sorted(days)
    size = len(days) // len(BLOCKS)
    kept = days[len(days) - size * len(BLOCKS):]
    return {day: f"P{i // size + 1}" for i, day in enumerate(kept)}


def run_symbol(args: tuple) -> tuple:
    from lib import playbook_rules as rules
    from scripts.analysis.level_study import trades
    symbol, maps_path, bars_dir = args
    days = trades.read_maps(Path(maps_path) / f"maps-{symbol}.jsonl")[symbol]
    tradable = sorted(day for day in days if trades.map_status(days[day]) == trades.MAP_OK)
    months = sorted({day[:7] for day in tradable})
    sessions = trades.sessions_by_day(trades.read_symbol_bars(bars_dir, symbol, months=months), tradable)
    levels, travel = [], []
    for day in tradable:
        if day not in sessions:
            continue
        record = days[day]
        touched, _flagged = trades.touch_columns(sessions[day], TOUCH)
        bars = rules.SideBars.from_frame(touched)
        atr = float(record["atr"])
        open_ = float(bars.open[0])
        high, low = float(bars.touch_high.max()), float(bars.touch_low.min())
        travel.append({"symbol": symbol, "day": day, "atr": atr, "open": open_,
                       "up_atr": (high - open_) / atr, "down_atr": (open_ - low) / atr,
                       "close_atr": (float(bars.close[-1]) - open_) / atr})

        def add(kind: str, name: str, direction: int, price, multiple=math.nan) -> None:
            if price is None or not math.isfinite(float(price)):
                return
            price = float(price)
            ahead = direction * (price - open_) > 0
            hit = hit_1030 = hit_1200 = False
            minute = math.nan
            if ahead:
                reach = (bars.touch_high >= price) if direction == 1 else (bars.touch_low <= price)
                where = np.flatnonzero(reach)
                if len(where):
                    hit = True
                    minute = int(bars.minute[where[0]])
                    hit_1030, hit_1200 = minute < BY_1030, minute < BY_1200
            levels.append({"symbol": symbol, "day": day, "kind": kind, "name": name,
                           "direction": "up" if direction == 1 else "down", "price": price,
                           "distance_atr": direction * (price - open_) / atr, "multiple": multiple,
                           "ahead": int(ahead), "hit": int(hit), "hit_1030": int(hit_1030),
                           "hit_1200": int(hit_1200), "hit_minute": minute})

        for side, direction in (("CALL", 1), ("PUT", -1)):
            card = record["sides"][side]
            add("card", "trigger", direction, card.get("trigger"))
            for i, target in enumerate((card.get("targets") or [])[:3], start=1):
                add("card", f"T{i}", direction, target.get("price"))
            guides = (record.get("guides") or {}).get("up" if direction == 1 else "down") or []
            for i, guide in enumerate(guides, start=1):
                price = guide.get("price") if isinstance(guide, dict) else guide
                multiple = float(guide.get("multiple")) if isinstance(guide, dict) and guide.get("multiple") else math.nan
                add("guide", f"guide {i}", direction, price, multiple)
        for level in record.get("levels") or []:
            price = level.get("price")
            if price is None or not math.isfinite(float(price)) or float(price) == open_:
                continue
            add("structural", str(level.get("name")), 1 if float(price) > open_ else -1, price)
    print(f"{symbol}: {len(travel)} sessions, {len(levels)} level-days", flush=True)
    return pd.DataFrame(levels), pd.DataFrame(travel)


def build(a) -> int:
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    block = blocks_of(pd.read_csv(a.baseline_days)["day"])
    with Pool(len(SYMBOLS)) as pool:
        results = pool.map(run_symbol, [(s, a.maps, a.bars_dir) for s in SYMBOLS])
    sums = []
    for name, frame in (("levels.csv.gz", pd.concat([r[0] for r in results], ignore_index=True)),
                        ("travel.csv.gz", pd.concat([r[1] for r in results], ignore_index=True))):
        frame["block"] = frame["day"].map(block).fillna("")
        with open(out / name, "wb") as handle:
            with gzip.GzipFile(filename="", mode="wb", fileobj=handle, mtime=0) as zipped:
                zipped.write(frame.to_csv(index=False, float_format="%.7g").encode())
        sums.append(f"{hashlib.sha256((out / name).read_bytes()).hexdigest()}  {name}")
        print(f"{name}: {len(frame)} rows, {(out / name).stat().st_size} bytes")
    (out / "SHA256SUMS").write_text("\n".join(sums) + "\n")
    return 0


def pct(v) -> str:
    return "n/a" if v is None or not math.isfinite(v) else f"{100 * v:.0f}%"


def summarise(part: pd.DataFrame) -> dict:
    n = len(part)
    ahead = part[part["ahead"] == 1]
    return {"days": int(n), "through": float(1 - part["ahead"].mean()) if n else math.nan,
            "ahead": int(len(ahead)), "hit": float(ahead["hit"].mean()) if len(ahead) else math.nan,
            "hit_1030": float(ahead["hit_1030"].mean()) if len(ahead) else math.nan,
            "hit_1200": float(ahead["hit_1200"].mean()) if len(ahead) else math.nan,
            "distance": float(ahead["distance_atr"].median()) if len(ahead) else math.nan,
            "hit_of_all": float(part["hit"].mean()) if n else math.nan}


def tables(a) -> int:
    src, out = Path(a.ledgers), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for line in (src / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split()
        if hashlib.sha256((src / name).read_bytes()).hexdigest() != digest:
            raise RuntimeError(f"{name} does not match SHA256SUMS")
    levels = pd.read_csv(src / "levels.csv.gz")
    travel = pd.read_csv(src / "travel.csv.gz")
    levels, travel = levels[levels["block"].isin(BLOCKS)], travel[travel["block"].isin(BLOCKS)]
    result: dict = {"sessions": {s: int((travel["symbol"] == s).sum()) for s in SYMBOLS}}
    md = ["# Targets hit from the 09:30 open: results", "",
          "A level is hit when the session's high (for a level above the open) or low (below it) reaches it "
          "between 09:30 and 16:00. No entry, no stop, no R. Sessions: "
          + ", ".join(f"{s} {result['sessions'][s]}" for s in SYMBOLS) + ".", ""]

    card = levels[levels["kind"].isin(["card", "guide"]) & levels["name"].isin(CARD)]
    result["card"] = {}
    for direction in ("up", "down"):
        md += [f"## Levels {'above' if direction == 'up' else 'below'} the open "
               f"({'CALL' if direction == 'up' else 'PUT'} side of the card)", "",
               "| Level | Ticker | Days on the card | Already through at the open | Ahead of the open | Hit in the "
               "session | Hit by 10:30 | Hit by 12:00 | Median distance from the open |",
               "|---|---|---|---|---|---|---|---|---|"]
        for name in CARD:
            for symbol in SYMBOLS:
                s = summarise(card[(card["direction"] == direction) & (card["name"] == name)
                                   & (card["symbol"] == symbol)])
                result["card"][f"{direction}|{name}|{symbol}"] = s
                md.append(f"| {name} | {symbol} | {s['days']} | {pct(s['through'])} | {s['ahead']} | {pct(s['hit'])} "
                          f"| {pct(s['hit_1030'])} | {pct(s['hit_1200'])} | {s['distance']:.2f} ATR |")
        md.append("")

    md += ["## By block: share hit in the session, of levels ahead of the open (P1 / P2 / P3 / P4 / P5)", "",
           "| Level | Direction | IWM | QQQ | SPY |", "|---|---|---|---|---|"]
    result["by_block"] = {}
    for name in ("trigger", "T1", "T2", "T3", "guide 1"):
        for direction in ("up", "down"):
            cells = []
            for symbol in SYMBOLS:
                part = card[(card["direction"] == direction) & (card["name"] == name) & (card["symbol"] == symbol)]
                rates = [summarise(part[part["block"] == b])["hit"] for b in BLOCKS]
                result["by_block"][f"{direction}|{name}|{symbol}"] = rates
                cells.append(" / ".join(pct(r) for r in rates))
            md.append(f"| {name} | {direction} | " + " | ".join(cells) + " |")

    guides = levels[(levels["kind"] == "guide") & levels["multiple"].notna()]
    md += ["", "## ATR guides by their multiple (levels ahead of the open, both directions)", "",
           "| Multiple | Ticker | Ahead of the open | Hit in the session | Median distance from the open |",
           "|---|---|---|---|---|"]
    result["guides"] = {}
    for multiple in (0.5, 1.0, 1.5, 2.0):
        for symbol in SYMBOLS:
            s = summarise(guides[(guides["multiple"] == multiple) & (guides["symbol"] == symbol)])
            result["guides"][f"{multiple}|{symbol}"] = s
            md.append(f"| {multiple} ATR | {symbol} | {s['ahead']} | {pct(s['hit'])} | {s['distance']:.2f} ATR |")

    md += ["", "## Per day", "", "| Ticker | Sessions | T1 on the card, either side | T1 hit on either side | on both "
           "| Any target hit (T1 to T3) | Any ATR guide hit | Either trigger hit | No card level hit at all |",
           "|---|---|---|---|---|---|---|---|---|"]
    result["per_day"] = {}
    for symbol in SYMBOLS:
        part = card[card["symbol"] == symbol]
        n = result["sessions"][symbol]

        def days_with(mask) -> set:
            return set(part.loc[mask, "day"])

        t1_any = days_with(part["name"] == "T1")
        t1_hit_up = days_with((part["name"] == "T1") & (part["hit"] == 1) & (part["direction"] == "up"))
        t1_hit_down = days_with((part["name"] == "T1") & (part["hit"] == 1) & (part["direction"] == "down"))
        target_hit = days_with(part["name"].isin(["T1", "T2", "T3"]) & (part["hit"] == 1))
        guide_hit = days_with((part["kind"] == "guide") & (part["hit"] == 1))
        trigger_hit = days_with((part["name"] == "trigger") & (part["hit"] == 1))
        anything = days_with(part["hit"] == 1)
        row = {"sessions": n, "t1_on_card": len(t1_any) / n, "t1_either": len(t1_hit_up | t1_hit_down) / n,
               "t1_both": len(t1_hit_up & t1_hit_down) / n, "any_target": len(target_hit) / n,
               "any_guide": len(guide_hit) / n, "trigger": len(trigger_hit) / n, "nothing": 1 - len(anything) / n}
        result["per_day"][symbol] = row
        md.append(f"| {symbol} | {n} | {pct(row['t1_on_card'])} | {pct(row['t1_either'])} | {pct(row['t1_both'])} "
                  f"| {pct(row['any_target'])} | {pct(row['any_guide'])} | {pct(row['trigger'])} "
                  f"| {pct(row['nothing'])} |")

    structural = levels[(levels["kind"] == "structural") & (levels["ahead"] == 1)]
    md += ["", "## Every structural level, by its distance from the open", "",
           "| Distance from the open | " + " | ".join(f"{s}: level-days, hit" for s in SYMBOLS) + " |",
           "|---|---|---|---|"]
    result["structural"] = {}
    for label, lo, hi in BUCKETS:
        cells = []
        for symbol in SYMBOLS:
            part = structural[(structural["symbol"] == symbol) & (structural["distance_atr"] >= lo)
                              & (structural["distance_atr"] < hi)]
            result["structural"][f"{label}|{symbol}"] = {"n": int(len(part)), "hit": float(part["hit"].mean())}
            cells.append(f"{len(part)}, {pct(part['hit'].mean())}")
        md.append(f"| {label} | " + " | ".join(cells) + " |")

    md += ["", "## How far price travels from the open (median, in ATR)", "",
           "| Ticker | Up from the open | Down from the open | The larger of the two | Open to close, absolute |",
           "|---|---|---|---|---|"]
    result["travel"] = {}
    for symbol in SYMBOLS:
        part = travel[travel["symbol"] == symbol]
        row = {"up": float(part["up_atr"].median()), "down": float(part["down_atr"].median()),
               "larger": float(part[["up_atr", "down_atr"]].max(axis=1).median()),
               "close": float(part["close_atr"].abs().median())}
        result["travel"][symbol] = row
        md.append(f"| {symbol} | {row['up']:.2f} | {row['down']:.2f} | {row['larger']:.2f} | {row['close']:.2f} |")
    (out / "results.json").write_text(json.dumps(result, indent=1))
    (out / "results.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))
    return 0


def main() -> int:
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build")
    for name in ("maps", "bars-dir", "baseline-days", "out"):
        b.add_argument(f"--{name}", required=True)
    t = sub.add_parser("tables")
    t.add_argument("--ledgers", required=True)
    t.add_argument("--out", required=True)
    a = p.parse_args()
    return build(a) if a.command == "build" else tables(a)


if __name__ == "__main__":
    raise SystemExit(main())
