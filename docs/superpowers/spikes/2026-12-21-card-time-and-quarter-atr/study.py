"""The card at 09:29 against 09:25, quarter-ATR levels, and continuation (prereg.md). Counts only.

    python3 docs/superpowers/spikes/2026-12-21-card-time-and-quarter-atr/study.py build \
        --maps-0925 <maps dir> --maps-0929 <dir holding IWM/, QQQ/, SPY/ maps dirs> --bars-dir <bars dir> \
        --baseline-days <baseline-days.csv.gz> \
        --out docs/superpowers/spikes/2026-12-21-card-time-and-quarter-atr/ledgers
    python3 docs/superpowers/spikes/2026-12-21-card-time-and-quarter-atr/study.py tables \
        --ledgers docs/superpowers/spikes/2026-12-21-card-time-and-quarter-atr/ledgers \
        --out docs/superpowers/spikes/2026-12-21-card-time-and-quarter-atr/results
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
CUTOFFS = ("09:25", "09:29")
NAMES = ("trigger", "T1", "T2", "T3")
MULTIPLES = (0.25, 0.50, 0.75, 1.00, 1.50, 2.00)
TRAVEL = (0.10, 0.25, 0.35, 0.50, 0.75, 1.00)
Z_BAR = 1.96


def blocks_of(days) -> dict:
    days = sorted(days)
    size = len(days) // len(BLOCKS)
    kept = days[len(days) - size * len(BLOCKS):]
    return {day: f"P{i // size + 1}" for i, day in enumerate(kept)}


def _card_levels(record: dict) -> dict:
    out = {}
    for side, direction in (("CALL", "up"), ("PUT", "down")):
        card = record["sides"][side]
        if card.get("trigger") is not None:
            out[(direction, "trigger")] = float(card["trigger"])
        for i, target in enumerate((card.get("targets") or [])[:3], start=1):
            out[(direction, f"T{i}")] = float(target["price"])
    return out


def run_symbol(args: tuple) -> dict:
    from lib import playbook_rules as rules
    from scripts.analysis.level_study import trades
    symbol, maps_0925, maps_0929, bars_dir = args
    cards = {"09:25": trades.read_maps(Path(maps_0925) / f"maps-{symbol}.jsonl")[symbol],
             "09:29": trades.read_maps(Path(maps_0929) / symbol / f"maps-{symbol}.jsonl")[symbol]}
    ok = {c: {d for d in cards[c] if trades.map_status(cards[c][d]) == trades.MAP_OK} for c in CUTOFFS}
    wanted = sorted(ok["09:25"] | ok["09:29"])
    months = sorted({d[:7] for d in wanted})
    sessions = trades.sessions_by_day(trades.read_symbol_bars(bars_dir, symbol, months=months), wanted)
    levels, rungs, travel, after = [], [], [], []
    for day in wanted:
        if day not in sessions:
            continue
        touched, _flagged = trades.touch_columns(sessions[day], TOUCH)
        bars = rules.SideBars.from_frame(touched)
        open_ = float(bars.open[0])
        high, low = float(bars.touch_high.max()), float(bars.touch_low.min())

        def first_hit(direction: str, price: float):
            reach = (bars.touch_high >= price) if direction == "up" else (bars.touch_low <= price)
            where = np.flatnonzero(reach)
            return int(where[0]) if len(where) else None

        def score(direction: str, price: float, atr: float) -> dict:
            sign = 1 if direction == "up" else -1
            ahead = sign * (price - open_) > 0
            bar = first_hit(direction, price) if ahead else None
            return {"price": price, "distance_atr": sign * (price - open_) / atr, "ahead": int(ahead),
                    "hit": int(bar is not None), "hit_bar": bar if bar is not None else -1}

        for cutoff in CUTOFFS:
            if day not in ok[cutoff]:
                continue
            record = cards[cutoff][day]
            atr = float(record["atr"])
            for (direction, name), price in _card_levels(record).items():
                levels.append({"symbol": symbol, "day": day, "cutoff": cutoff, "direction": direction,
                               "name": name, **score(direction, price, atr)})
        if day not in ok["09:25"]:
            continue
        record = cards["09:25"][day]
        atr = float(record["atr"])
        travel.append({"symbol": symbol, "day": day, "up_atr": (high - open_) / atr,
                       "down_atr": (open_ - low) / atr, "both": int(day in ok["09:29"])})

        # Quarter-ATR levels from the card's own anchors.
        anchors = {lv["name"]: float(lv["price"]) for lv in record.get("levels") or []
                   if lv.get("name") in ("PDH", "PDL") and lv.get("price") is not None}
        for name, key in (("PMK_H", "pre_high"), ("PMK_L", "pre_low")):
            if record.get(key) is not None:
                anchors[name] = float(record[key])
        for anchor, base in anchors.items():
            for multiple in MULTIPLES:
                for direction, sign in (("up", 1), ("down", -1)):
                    price = base + sign * multiple * atr
                    side = "up" if price > open_ else "down"       # which way price must go to reach it
                    if price == open_:
                        continue
                    s = score(side, price, atr)
                    rungs.append({"symbol": symbol, "day": day, "anchor": anchor,
                                  "sign": "+" if sign == 1 else "-", "multiple": multiple, "direction": side,
                                  "distance_atr": s["distance_atr"], "hit": s["hit"]})

        # Continuation, on the 09:25 card.
        card = _card_levels(record)
        for direction, sign in (("up", 1), ("down", -1)):
            other = "down" if direction == "up" else "up"
            for name in ("trigger", "T1"):
                if (direction, name) not in card:
                    continue
                price = card[(direction, name)]
                if sign * (price - open_) <= 0:
                    continue
                bar = first_hit(direction, price)
                if bar is None:
                    continue
                extreme = float(bars.touch_high[bar:].max()) if sign == 1 else float(bars.touch_low[bar:].min())
                row = {"symbol": symbol, "day": day, "direction": direction, "from": name,
                       "hit_minute": int(bars.minute[bar]), "beyond_atr": sign * (extreme - price) / atr,
                       "close_beyond_atr": sign * (float(bars.close[-1]) - price) / atr,
                       "next_on_card": 0, "next_hit": 0, "opposite_later": 0}
                nxt = "T1" if name == "trigger" else "T2"
                if (direction, nxt) in card and sign * (card[(direction, nxt)] - price) > 0:
                    row["next_on_card"] = 1
                    row["next_hit"] = int(first_hit(direction, card[(direction, nxt)]) is not None)
                if name == "trigger" and (other, "trigger") in card:
                    opposite = card[(other, "trigger")]
                    if -sign * (opposite - open_) > 0:
                        later = (bars.touch_low[bar + 1:] <= opposite) if sign == 1 else (bars.touch_high[bar + 1:] >= opposite)
                        row["opposite_later"] = int(bool(later.any()))
                after.append(row)
    print(f"{symbol}: {len(travel)} sessions with a 09:25 card, {len(ok['09:25'] & ok['09:29'])} with both cards",
          flush=True)
    return {"levels": pd.DataFrame(levels), "rungs": pd.DataFrame(rungs), "travel": pd.DataFrame(travel),
            "after": pd.DataFrame(after)}


def build(a) -> int:
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    block = blocks_of(pd.read_csv(a.baseline_days)["day"])
    with Pool(len(SYMBOLS)) as pool:
        results = pool.map(run_symbol, [(s, a.maps_0925, a.maps_0929, a.bars_dir) for s in SYMBOLS])
    sums = []
    for key in ("levels", "rungs", "travel", "after"):
        frame = pd.concat([r[key] for r in results], ignore_index=True)
        frame["block"] = frame["day"].map(block).fillna("")
        name = f"{key}.csv.gz"
        with open(out / name, "wb") as handle:
            with gzip.GzipFile(filename="", mode="wb", fileobj=handle, mtime=0) as zipped:
                zipped.write(frame.to_csv(index=False, float_format="%.7g").encode())
        sums.append(f"{hashlib.sha256((out / name).read_bytes()).hexdigest()}  {name}")
        print(f"{name}: {len(frame)} rows, {(out / name).stat().st_size} bytes")
    (out / "SHA256SUMS").write_text("\n".join(sums) + "\n")
    return 0


def pct(v, d=0) -> str:
    return "n/a" if v is None or not math.isfinite(v) else f"{100 * v:.{d}f}%"


def tables(a) -> int:
    src, out = Path(a.ledgers), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for line in (src / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split()
        if hashlib.sha256((src / name).read_bytes()).hexdigest() != digest:
            raise RuntimeError(f"{name} does not match SHA256SUMS")
    read = lambda name: pd.read_csv(src / f"{name}.csv.gz").query("block in @BLOCKS")  # noqa: E731
    levels, rungs, travel, after = read("levels"), read("rungs"), read("travel"), read("after")
    result: dict = {}
    md = ["# The card at 09:29 against 09:25, quarter-ATR levels, and continuation: results", "",
          "Counts of price reaching levels from the 09:30 open. No entry, no stop, no R.", ""]

    # ── 0 ──
    base = levels[levels["cutoff"] == "09:25"]
    sessions = {s: sorted(travel.loc[travel["symbol"] == s, "day"]) for s in SYMBOLS}
    md += ["## 0. The two directions are counted separately (09:25 card, share of all sessions)", "",
           "| Level | Ticker | Sessions | Upper only | Lower only | Both | Neither | Upper hit | Lower hit |",
           "|---|---|---|---|---|---|---|---|---|"]
    result["breakdown"] = {}
    for name in ("trigger", "T1"):
        for symbol in SYMBOLS:
            part = base[(base["symbol"] == symbol) & (base["name"] == name) & (base["hit"] == 1)]
            up, down = set(part.loc[part["direction"] == "up", "day"]), set(part.loc[part["direction"] == "down", "day"])
            n = len(sessions[symbol])
            row = {"sessions": n, "up_only": len(up - down) / n, "down_only": len(down - up) / n,
                   "both": len(up & down) / n, "neither": 1 - len(up | down) / n, "up": len(up) / n,
                   "down": len(down) / n}
            result["breakdown"][f"{name}|{symbol}"] = row
            md.append(f"| {name} | {symbol} | {n} | {pct(row['up_only'])} | {pct(row['down_only'])} "
                      f"| {pct(row['both'])} | {pct(row['neither'])} | {pct(row['up'])} | {pct(row['down'])} |")

    # ── 1 ──
    both_days = {s: set(travel.loc[(travel["symbol"] == s) & (travel["both"] == 1), "day"]) for s in SYMBOLS}
    paired = levels[[d in both_days[s] for s, d in zip(levels["symbol"], levels["day"])]]
    wide = paired.pivot_table(index=["symbol", "day", "direction", "name"], columns="cutoff",
                              values=["price", "distance_atr", "hit", "ahead"], aggfunc="first")
    md += ["", "## 1. The card at 09:29 against 09:25", "",
           "Sessions with both cards: " + ", ".join(f"{s} {len(both_days[s])}" for s in SYMBOLS) + ".", "",
           "### How often the level itself changes", "",
           "| Level | Direction | Ticker | On both cards | Different price | Median move when different "
           "| On the 09:25 card only | On the 09:29 card only |", "|---|---|---|---|---|---|---|---|"]
    result["changes"] = {}
    atr_of = None
    for name in NAMES:
        for direction in ("up", "down"):
            for symbol in SYMBOLS:
                w = wide.xs((symbol, direction, name), level=("symbol", "direction", "name"), drop_level=False) \
                    if (symbol, direction, name) in wide.reset_index().set_index(["symbol", "direction", "name"]).index else None
                if w is None or w.empty:
                    continue
                p25, p29 = w[("price", "09:25")], w[("price", "09:29")]
                on_both = p25.notna() & p29.notna()
                moved = on_both & ((p25 - p29).abs() > 1e-9)
                # distance_atr differs by (price move)/atr, the open being the same
                move_atr = (w[("distance_atr", "09:29")] - w[("distance_atr", "09:25")]).abs()[moved]
                row = {"both": int(on_both.sum()), "different": float(moved.sum() / on_both.sum()) if on_both.sum() else math.nan,
                       "median_move_atr": float(move_atr.median()) if len(move_atr) else math.nan,
                       "only_0925": int((p25.notna() & p29.isna()).sum()), "only_0929": int((p29.notna() & p25.isna()).sum())}
                result["changes"][f"{name}|{direction}|{symbol}"] = row
                md.append(f"| {name} | {direction} | {symbol} | {row['both']} | {pct(row['different'])} "
                          f"| {row['median_move_atr']:.2f} ATR | {row['only_0925']} | {row['only_0929']} |")

    md += ["", "### Hit rates under each card", "",
           "| Level | Direction | Ticker | 09:25: on the card / through at the open / hit of those ahead / median "
           "distance | 09:29: the same | Hit, share of all sessions: 09:25 then 09:29 |", "|---|---|---|---|---|---|"]
    result["rates"] = {}
    for name in NAMES:
        for direction in ("up", "down"):
            for symbol in SYMBOLS:
                cells, of_all = [], []
                for cutoff in CUTOFFS:
                    part = paired[(paired["symbol"] == symbol) & (paired["name"] == name)
                                  & (paired["direction"] == direction) & (paired["cutoff"] == cutoff)]
                    ahead = part[part["ahead"] == 1]
                    n = len(both_days[symbol])
                    row = {"days": int(len(part)), "through": float(1 - part["ahead"].mean()) if len(part) else math.nan,
                           "hit": float(ahead["hit"].mean()) if len(ahead) else math.nan,
                           "distance": float(ahead["distance_atr"].median()) if len(ahead) else math.nan,
                           "hit_of_sessions": float(part["hit"].sum() / n)}
                    result["rates"][f"{name}|{direction}|{symbol}|{cutoff}"] = row
                    cells.append(f"{row['days']} / {pct(row['through'])} / {pct(row['hit'], 1)} / {row['distance']:.2f} ATR")
                    of_all.append(pct(row["hit_of_sessions"], 1))
                md.append(f"| {name} | {direction} | {symbol} | {cells[0]} | {cells[1]} | {of_all[0]} then {of_all[1]} |")

    md += ["", "### Per day, paired (09:29 less 09:25)", "",
           "| Ticker | Sessions | T1 hit on either side: 09:25 / 09:29 | Difference (SE, z) | Any target hit: 09:25 / "
           "09:29 | Either trigger hit: 09:25 / 09:29 | Difference (SE, z) | Changes how often targets are hit |",
           "|---|---|---|---|---|---|---|---|"]
    result["paired"] = {}
    for symbol in SYMBOLS:
        days = sorted(both_days[symbol])
        part = paired[paired["symbol"] == symbol]

        def flag(cutoff: str, names) -> np.ndarray:
            hit = set(part.loc[(part["cutoff"] == cutoff) & part["name"].isin(names) & (part["hit"] == 1), "day"])
            return np.array([d in hit for d in days], dtype=float)

        def diff(x: np.ndarray, y: np.ndarray) -> dict:
            d = y - x
            se = float(d.std(ddof=1) / math.sqrt(len(d)))
            return {"a": float(x.mean()), "b": float(y.mean()), "diff": float(d.mean()), "se": se,
                    "z": float(d.mean() / se) if se > 0 else math.nan,
                    "gained": int((d > 0).sum()), "lost": int((d < 0).sum())}

        t1 = diff(flag("09:25", ["T1"]), flag("09:29", ["T1"]))
        anyt = diff(flag("09:25", ["T1", "T2", "T3"]), flag("09:29", ["T1", "T2", "T3"]))
        trig = diff(flag("09:25", ["trigger"]), flag("09:29", ["trigger"]))
        changes = bool(math.isfinite(t1["z"]) and abs(t1["z"]) >= Z_BAR)
        result["paired"][symbol] = {"sessions": len(days), "t1": t1, "any_target": anyt, "trigger": trig,
                                    "changes": changes}
        md.append(f"| {symbol} | {len(days)} | {pct(t1['a'], 1)} / {pct(t1['b'], 1)} "
                  f"| {100 * t1['diff']:+.1f} pts ({100 * t1['se']:.1f}, {t1['z']:+.2f}); {t1['gained']} days gained, "
                  f"{t1['lost']} lost | {pct(anyt['a'], 1)} / {pct(anyt['b'], 1)} | {pct(trig['a'], 1)} / "
                  f"{pct(trig['b'], 1)} | {100 * trig['diff']:+.1f} pts ({100 * trig['se']:.1f}, {trig['z']:+.2f}) "
                  f"| {'yes' if changes else 'no'} |")

    # ── 2 ──
    md += ["", "## 2. Quarter-ATR levels (09:25 card's anchors, levels ahead of the open)", "",
           "| Multiple from the anchor | " + " | ".join(f"{s}: hit, median distance from the open" for s in SYMBOLS)
           + " |", "|---|---|---|---|"]
    result["rungs"] = {}
    for multiple in MULTIPLES:
        cells = []
        for symbol in SYMBOLS:
            part = rungs[(rungs["symbol"] == symbol) & (rungs["multiple"] == multiple)]
            row = {"n": int(len(part)), "hit": float(part["hit"].mean()), "distance": float(part["distance_atr"].median())}
            result["rungs"][f"{multiple}|{symbol}"] = row
            cells.append(f"{pct(row['hit'])}, {row['distance']:.2f} ATR")
        md.append(f"| {multiple:.2f} ATR | " + " | ".join(cells) + " |")
    md += ["", "The same, for the levels on the far side of the anchor only (the anchor plus the multiple when the "
           "level is above the open, minus it when below: the direction the card prints them in).", "",
           "| Multiple | Anchor | " + " | ".join(f"{s}: hit, median distance" for s in SYMBOLS) + " |",
           "|---|---|---|---|---|"]
    outward = rungs[((rungs["sign"] == "+") & (rungs["direction"] == "up"))
                    | ((rungs["sign"] == "-") & (rungs["direction"] == "down"))]
    result["rungs_outward"] = {}
    for multiple in MULTIPLES:
        for anchors, label in ((("PMK_H", "PMK_L"), "premarket high and low"), (("PDH", "PDL"), "prior day high and low")):
            cells = []
            for symbol in SYMBOLS:
                part = outward[(outward["symbol"] == symbol) & (outward["multiple"] == multiple)
                               & outward["anchor"].isin(anchors)]
                row = {"n": int(len(part)), "hit": float(part["hit"].mean()), "distance": float(part["distance_atr"].median())}
                result["rungs_outward"][f"{multiple}|{label}|{symbol}"] = row
                cells.append(f"{pct(row['hit'])}, {row['distance']:.2f} ATR")
            md.append(f"| {multiple:.2f} ATR | {label} | " + " | ".join(cells) + " |")
    md += ["", "Levels measured from the open itself: share of sessions in which price travels at least this far.", "",
           "| Distance from the open | " + " | ".join(f"{s}: above / below / either" for s in SYMBOLS) + " |",
           "|---|---|---|---|"]
    result["travel"] = {}
    for x in TRAVEL:
        cells = []
        for symbol in SYMBOLS:
            part = travel[travel["symbol"] == symbol]
            row = {"up": float((part["up_atr"] >= x).mean()), "down": float((part["down_atr"] >= x).mean()),
                   "either": float(((part["up_atr"] >= x) | (part["down_atr"] >= x)).mean())}
            result["travel"][f"{x}|{symbol}"] = row
            cells.append(f"{pct(row['up'])} / {pct(row['down'])} / {pct(row['either'])}")
        md.append(f"| {x:.2f} ATR | " + " | ".join(cells) + " |")

    # ── 3 ──
    md += ["", "## 3. How far price continues (09:25 card)", "",
           "| After | Direction | Ticker | Cases | Median further travel | Goes 0.25 ATR further | 0.50 ATR | 1.00 ATR "
           "| Goes on to the next target (of those with one) | Opposite trigger hit later | Median at the close, "
           "beyond the level |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    result["after"] = {}
    for start in ("trigger", "T1"):
        for direction in ("up", "down"):
            for symbol in SYMBOLS:
                part = after[(after["symbol"] == symbol) & (after["from"] == start) & (after["direction"] == direction)]
                has_next = part[part["next_on_card"] == 1]
                row = {"n": int(len(part)), "median": float(part["beyond_atr"].median()),
                       "q25": float((part["beyond_atr"] >= 0.25).mean()), "q50": float((part["beyond_atr"] >= 0.50).mean()),
                       "q100": float((part["beyond_atr"] >= 1.00).mean()),
                       "next": float(has_next["next_hit"].mean()) if len(has_next) else math.nan,
                       "opposite": float(part["opposite_later"].mean()) if start == "trigger" else math.nan,
                       "close": float(part["close_beyond_atr"].median())}
                result["after"][f"{start}|{direction}|{symbol}"] = row
                md.append(f"| {start} hit | {direction} | {symbol} | {row['n']} | {row['median']:.2f} ATR "
                          f"| {pct(row['q25'])} | {pct(row['q50'])} | {pct(row['q100'])} | {pct(row['next'])} "
                          f"| {pct(row['opposite'])} | {row['close']:+.2f} ATR |")
    (out / "results.json").write_text(json.dumps(result, indent=1))
    (out / "results.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))
    return 0


def main() -> int:
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build")
    for name in ("maps-0925", "maps-0929", "bars-dir", "baseline-days", "out"):
        b.add_argument(f"--{name}", required=True)
    t = sub.add_parser("tables")
    t.add_argument("--ledgers", required=True)
    t.add_argument("--out", required=True)
    a = p.parse_args()
    return build(a) if a.command == "build" else tables(a)


if __name__ == "__main__":
    raise SystemExit(main())
