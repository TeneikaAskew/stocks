"""November 2026 on three cards: the 09:25 rebuild, the 09:29 rebuild and the stored live row (prereg.md).

    python3 docs/superpowers/spikes/2026-12-21-november-card-check/november.py \
        --maps-0925 <dir of November maps> --maps-0929 <dir> --bars-dir <bars> --live <live_rows.csv> \
        --clusters-0925 <clusters command out dir> --clusters-0929 <dir>
"""
from __future__ import annotations

import argparse
import copy
import gzip
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(HERE.parent / "2026-12-13-fairer-yardstick"))
sys.path.insert(0, str(HERE.parent / "2026-12-13-next-round"))

from lib import playbook_rules as rules  # noqa: E402
from scripts.analysis.level_study import trades  # noqa: E402
import sim2  # noqa: E402
import sim3  # noqa: E402

SYMBOLS = ("IWM", "QQQ", "SPY")
START, END = "2026-11-02", "2026-11-30"
KEY = ["symbol", "day", "side"]
QUOTED = {"IWM": 7.78, "QQQ": 5.73, "SPY": 5.67}


def _first(mask) -> int | None:
    hits = np.flatnonzero(mask)
    return int(hits[0]) if len(hits) else None


def finite(x) -> bool:
    return x is not None and isinstance(x, (int, float)) and math.isfinite(float(x))


def production(bars, side, record, flagged) -> dict | None:
    row = trades.run_side(bars, side, record, sim3.BASE_CHOICES, sim3.TOUCH, flagged)
    if not row["traded"]:
        return None
    sign = rules.direction_sign(side)
    fill_bar, fill, stop = int(row["confirm_bar"]) + 1, float(row["fill"]), float(row["stop"])
    listed = [float(t["price"]) for t in (record["sides"][side].get("targets") or [])[:3]]
    brief = [p for p in listed if sign * (p - fill) > 0]
    r, _bar, reason, _reached = sim2.walk(bars, side, fill_bar, fill, stop, brief, ratchet=True)
    fav = (bars.touch_high if sign == 1 else bars.touch_low)[fill_bar:]
    adv = (bars.touch_low if sign == 1 else bars.touch_high)[fill_bar:]
    s_bar = _first(sign * (adv - stop) <= 0)
    hits, ok = [], True
    for i in range(3):
        if i < len(brief):
            t = _first(sign * (fav - brief[i]) >= 0)
            ok = ok and t is not None and (s_bar is None or t <= s_bar)
        else:
            ok = False
        hits.append(int(ok))
    return {"entry_min": int(bars.minute[fill_bar]), "fill": fill, "stop": stop,
            "T1": brief[0] if len(brief) > 0 else np.nan, "T2": brief[1] if len(brief) > 1 else np.nan,
            "T3": brief[2] if len(brief) > 2 else np.nan, "hit1": hits[0], "hit2": hits[1], "hit3": hits[2],
            "r": r, "exit": reason}


def live_record(record: dict, live: pd.Series) -> dict:
    out = copy.deepcopy(record)
    if finite(live.get("basis_atr")):
        out["atr"] = float(live["basis_atr"])
    for side, prefix in (("CALL", "calls"), ("PUT", "puts")):
        trigger, stop = live.get(f"{prefix}_trigger_price"), live.get(f"{prefix}_stop_price")
        plan = [live.get(f"{prefix}_plan_t{i}_price") for i in (1, 2, 3)]
        out["sides"][side] = {
            "trigger": float(trigger) if finite(trigger) else None, "stop": float(stop) if finite(stop) else None,
            "targets": [{"name": f"T{i + 1}", "price": float(p)} for i, p in enumerate(plan) if finite(p)],
            "candidates": []}
    return out


def card_prices(record: dict, side: str) -> dict:
    own = record["sides"][side]
    targets = [float(t["price"]) for t in (own.get("targets") or [])[:3]]
    return {"trigger": own.get("trigger"), "stop": own.get("stop"),
            **{f"T{i + 1}": (targets[i] if i < len(targets) else None) for i in range(3)}}


def cents(x):
    if isinstance(x, str):
        return x
    return None if not finite(x) else int(round(float(x) * 100))


def run(a) -> dict:
    sim3.register()
    live = pd.read_csv(a.live)
    live = live[(live["analysis_date"] >= START) & (live["analysis_date"] <= END)]
    live = live.set_index(["ticker", "analysis_date"])
    prod, strat, compare, live_info = [], [], [], []
    for symbol in SYMBOLS:
        maps = {"0925": trades.read_maps(Path(a.maps_0925) / f"maps-{symbol}.jsonl")[symbol],
                "0929": trades.read_maps(Path(a.maps_0929) / f"maps-{symbol}.jsonl")[symbol]}
        days = sorted(d for d in maps["0925"] if START <= d <= END)
        sessions = trades.sessions_by_day(trades.read_symbol_bars(a.bars_dir, symbol, months=["2026-11"]), days)
        for day in days:
            if day not in sessions:
                continue
            touched, flagged = trades.touch_columns(sessions[day], sim3.TOUCH)
            bars = rules.SideBars.from_frame(touched)
            records = {c: m[day] for c, m in maps.items()
                       if day in m and trades.map_status(m[day]) == trades.MAP_OK}
            row = live.loc[(symbol, day)] if (symbol, day) in live.index else None
            if row is not None and "0925" in records:
                records["live"] = live_record(records["0925"], row)
                live_info.append({"symbol": symbol, "day": day, "run_kind": row["run_kind"],
                                  "rule_version": row["rule_version"],
                                  "written_et": pd.Timestamp(row["analysis_ts"]).tz_convert("America/New_York")
                                  .strftime("%Y-%m-%d %H:%M")})
            for card, record in records.items():
                for side in trades.SIDES:
                    got = production(bars, side, record, flagged)
                    if got is not None:
                        prod.append({"card": card, "symbol": symbol, "day": day, "side": side, **got})
                if card != "live":
                    sim3.strat_rows(bars, record, flagged,
                                    lambda r, card=card: strat.append({"card": card, **r}) if r["run"] == "L-5-all-2-2" else None,
                                    lambda run, why: None)
            for side in trades.SIDES:
                prices = {c: card_prices(r, side) for c, r in records.items()}
                for field in ("trigger", "stop", "T1", "T2", "T3"):
                    compare.append({"symbol": symbol, "day": day, "side": side, "field": field,
                                    **{c: (prices[c][field] if c in prices else None) for c in ("0925", "0929", "live")}})
    return {"prod": pd.DataFrame(prod), "strat": pd.DataFrame(strat), "compare": pd.DataFrame(compare),
            "live_info": pd.DataFrame(live_info)}


def diff(frame: pd.DataFrame, a: str, b: str, fields: list[str], hit_fields: list[str], r_field: str,
         KEY: list[str] = KEY) -> pd.DataFrame:
    """Rows of card *b* against card *a*: appears, disappears, changes."""
    left, right = frame[frame["card"] == a].set_index(KEY), frame[frame["card"] == b].set_index(KEY)
    rows = []
    for key in sorted(set(left.index) | set(right.index)):
        if key not in left.index:
            rows.append({"what": "appears", **dict(zip(KEY, key)), **{f"{f}_{b}": right.loc[key, f] for f in fields + hit_fields + [r_field]}})
        elif key not in right.index:
            rows.append({"what": "disappears", **dict(zip(KEY, key)), **{f"{f}_{a}": left.loc[key, f] for f in fields + hit_fields + [r_field]}})
        else:
            x, y = left.loc[key], right.loc[key]
            changed = [f for f in fields if cents(x[f]) != cents(y[f])] + [f for f in hit_fields if x[f] != y[f]]
            if abs(float(x[r_field]) - float(y[r_field])) >= 0.005:
                changed.append(r_field)
            if changed:
                rows.append({"what": "changes: " + ", ".join(changed), **dict(zip(KEY, key)),
                             **{f"{f}_{a}": x[f] for f in fields + hit_fields + [r_field]},
                             **{f"{f}_{b}": y[f] for f in fields + hit_fields + [r_field]}})
    return pd.DataFrame(rows)


def md(frame: pd.DataFrame, digits: int = 2) -> str:
    if not len(frame):
        return "None.\n"
    def show(v):
        if isinstance(v, float):
            return "" if not math.isfinite(v) else f"{v:.{digits}f}"
        return "" if v is None else str(v)
    head = "| " + " | ".join(frame.columns) + " |\n|" + "---|" * len(frame.columns) + "\n"
    return head + "\n".join("| " + " | ".join(show(v) for v in row) + " |" for row in frame.itertuples(index=False)) + "\n"


def totals(frame: pd.DataFrame, r_field: str, hits: list[str]) -> pd.DataFrame:
    rows = []
    for card in sorted(frame["card"].unique()):
        for symbol in SYMBOLS + ("all",):
            g = frame[(frame["card"] == card) & ((frame["symbol"] == symbol) | (symbol == "all"))]
            rows.append({"card": card, "ticker": symbol, "trades": len(g), "R": float(g[r_field].sum()),
                         **{h: int(g[h].sum()) for h in hits}})
    return pd.DataFrame(rows)


def main() -> int:
    p = argparse.ArgumentParser()
    for name in ("maps-0925", "maps-0929", "bars-dir", "live", "clusters-0925", "clusters-0929"):
        p.add_argument(f"--{name}", required=True)
    a = p.parse_args()
    got = run(a)
    prod, strat, compare = got["prod"], got["strat"], got["compare"]
    out = ["# November 2026 on three cards\n\nRules: `prereg.md`. 2026-11-02 to 2026-11-30, 20 sessions, SPY, QQQ, IWM. "
           "R is movement in stop distances; no costs.\n"]

    base = prod[prod["card"] == "0925"]
    check = {s: (int((base["symbol"] == s).sum()), float(base[base["symbol"] == s]["r"].sum())) for s in SYMBOLS}
    agrees = all(n == 12 and abs(r - QUOTED[s]) < 0.005 for s, (n, r) in check.items())
    out.append("\n## Check first: the 09:25 run against the T1 reach ledger's November figures\n\n"
               + ", ".join(f"{s}: {n} trades, {r:+.2f} R (ledger 12, {QUOTED[s]:+.2f})" for s, (n, r) in check.items())
               + (". **Equal.**\n" if agrees else ". **Not equal: read nothing below without this.**\n"))

    fields, hits = ["entry_min", "fill", "stop", "T1", "T2", "T3"], ["hit1", "hit2", "hit3"]
    out.append("\n## Part 1: production's entry and ratchet\n\n### Totals\n\n" + md(totals(prod, "r", hits)))
    out.append("\n### 09:29 card against the 09:25 card\n\n" + md(diff(prod, "0925", "0929", fields, hits, "r")))
    out.append("\n### Every trade on the 09:25 card\n\n" + md(prod[prod["card"] == "0925"].drop(columns="card")))
    out.append("\n### Every trade on the 09:29 card that is not identical to the 09:25 one is in the list above.\n")

    strat = strat.rename(columns={"ratchet_r": "r", "ratchet_max_rung": "rungs"})
    strat["hit1"], strat["hit2"], strat["hit3"] = [(strat["rungs"] >= k).astype(int) for k in (1, 2, 3)]
    out.append("\n## Part 2a: 5 minute 2-2 at a brief level, on the break\n\nHits are rungs reached while the trade "
               "was open under the ratchet.\n\n### Totals\n\n" + md(totals(strat, "r", hits)))
    out.append("\n### 09:29 against 09:25\n\n" + md(diff(strat, "0925", "0929", fields, hits, "r")))

    pm = []
    for card, folder in (("0925", a.clusters_0925), ("0929", a.clusters_0929)):
        e = pd.read_csv(Path(folder) / "entries.csv", float_precision="round_trip")
        e = e[(e["kind"] == "PM50 cluster") & e["before_11"].astype(bool) & (e["day"] >= START) & (e["day"] <= END)]
        pm.append(e.assign(card=card, side=np.where(e["direction"] == "up", "CALL", "PUT"),
                           hit1=(e["outcome"] == "target").astype(int)))
    pm = pd.concat(pm, ignore_index=True)
    pm["nth"] = pm.groupby(["card"] + KEY).cumcount() + 1          # a side can enter more than once a morning
    pm_fields = ["touch_time", "entry", "stop", "target"]
    out.append("\n## Part 2b: prior-month 50% cluster, morning entries\n\nHit is the cluster's own target.\n\n### Totals\n\n"
               + md(totals(pm, "r", ["hit1"])))
    out.append("\n### 09:29 against 09:25\n\n" + md(diff(pm, "0925", "0929", pm_fields, ["hit1"], "r", KEY + ["nth"])))

    info = got["live_info"]
    late = info[(info["written_et"].str[11:] >= "09:15") & (info["written_et"].str[:10] == info["day"])]
    late_days = sorted(late["day"].unique())
    out.append("\n## Part 3: the card that was live\n\n### What the stored rows are\n\n"
               + md(info.groupby(["run_kind", "rule_version"], dropna=False).agg(
                   ticker_days=("day", "count"), first=("day", "min"), last=("day", "max"),
                   earliest_write=("written_et", lambda s: min(x[11:] for x in s)),
                   latest_write=("written_et", lambda s: max(x[11:] for x in s))).reset_index())
               + f"\nRows written in the late slot on their own session date: {len(late)} ticker-days, "
                 f"{len(late_days)} sessions ({late_days[0] if late_days else ''} to {late_days[-1] if late_days else ''}).\n")

    def bucket(r) -> str:
        l, x, y = cents(r["live"]), cents(r["0925"]), cents(r["0929"])
        if l is None:
            return "live has none" if (x is not None or y is not None) else "none on any"
        if l == x and l == y:
            return "equals both"
        if l == x:
            return "equals 09:25 only"
        if l == y:
            return "equals 09:29 only"
        return "equals neither"
    compare = compare[compare["live"].notna() | compare["0925"].notna() | compare["0929"].notna()].copy()
    compare["result"] = compare.apply(bucket, axis=1)
    compare["late_slot"] = compare["day"].isin(late_days)
    for flag, title in ((True, "late-slot sessions"), (False, "sessions before the late slot")):
        g = compare[compare["late_slot"] == flag]
        table_ = g.pivot_table(index="field", columns="result", values="day", aggfunc="count", fill_value=0)
        out.append(f"\n### Live against the rebuilds, to the cent, sides counted: {title}\n\n"
                   + md(table_.reindex(["trigger", "stop", "T1", "T2", "T3"]).reset_index()))
    gaps = compare[(compare["late_slot"]) & (compare["field"] == "trigger") & (compare["result"] != "equals both")]
    out.append("\n### Late-slot trigger sides that do not equal both rebuilds\n\n"
               + md(gaps[["symbol", "day", "side", "live", "0925", "0929", "result"]], 3))

    prod["late_slot"] = prod["day"].isin(late_days)
    out.append("\n### Production's rules on the live card, late-slot sessions only, beside the rebuilds\n\n"
               + md(totals(prod[prod["late_slot"]], "r", hits)))
    out.append("\n### Live card against the 09:25 card, late-slot sessions\n\n"
               + md(diff(prod[prod["late_slot"]], "0925", "live", fields, hits, "r")))
    out.append("\n### Live card, sessions before the late slot (the stored rows carry no plan targets before "
               "2026-11-14, so production's rules take no trade on them)\n\n" + md(totals(prod[~prod["late_slot"]], "r", hits)))

    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "november.md").write_text("".join(out))
    (HERE / "ledgers").mkdir(exist_ok=True)
    for name, frame in (("production", prod), ("strat-5m-2-2", strat), ("pm50", pm), ("card-prices", compare),
                        ("live-rows", pd.read_csv(a.live))):
        with open(HERE / "ledgers" / f"{name}.csv.gz", "wb") as handle:
            with gzip.GzipFile(filename="", mode="wb", fileobj=handle, mtime=0) as zipped:
                zipped.write(frame.to_csv(index=False, float_format="%.8g").encode())
    print("".join(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
