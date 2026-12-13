"""The Strat lead on the forward window, beside production (owner's request of 2026-12-13). No verdict here.

    python3 docs/superpowers/spikes/2026-12-13-t1-reach/forward_strat.py WORK [START] [--write DIR]

WORK is a ``forward.sh`` work folder (its maps, bars and ``clean/trades.csv``).
The Strat entries are the third round's family L on 15 minute bars
(``sim3.strat_rows`` through ``trades.run_side``); production's trades are
read from the clean run's ledger. Every trade is scored under the ratchet and
under the T1 reach study's plans H1 (out at T1) and H2 (out at T2). Prints the
nightly section; with ``--write DIR`` also writes ``strat-lead.md`` (the
cumulative summary) and ``strat-lead-trades.csv.gz`` there.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3]))
sys.path.insert(0, str(HERE.parent / "2026-12-13-next-round"))
sys.path.insert(0, str(HERE))

from lib import playbook_rules as rules  # noqa: E402
from scripts.analysis.level_study import trades  # noqa: E402
import hits  # noqa: E402
import sim3  # noqa: E402

DATA_CUT = "2026-12-07"          # the last session the T1 reach study saw
MIN_SESSIONS = 40
ENTRIES = {"production": "Production (confirmed close, structural stop)",
           "L-15-all-2-2": "Strat 15 min, any brief level, 2-2 reversal, on the break",
           "L-15-tfc-any": "Strat 15 min, any brief level, any pattern, 15/60 continuity, on the break"}
SHORT = {"production": "Production", "L-15-all-2-2": "Strat 2-2", "L-15-tfc-any": "Strat any, 15/60"}
PLANS = (("ratchet", "Ratchet"), ("h1", "H1 out at T1"), ("h2", "H2 out at T2"))


def score(work: Path, first: str) -> tuple[pd.DataFrame, list[str]]:
    sim3.register()
    ledger = pd.read_csv(work / "clean" / "trades.csv", float_precision="round_trip")
    ledger = ledger[ledger["traded"].astype(bool)]
    rows, sessions_seen = [], set()
    for symbol in ("IWM", "QQQ", "SPY"):
        days = trades.read_maps(work / "maps" / f"maps-{symbol}.jsonl")[symbol]
        tradable = sorted(d for d in days if d >= first and trades.map_status(days[d]) == trades.MAP_OK)
        months = sorted({d[:7] for d in tradable})
        sessions = trades.sessions_by_day(trades.read_symbol_bars(str(work / "bars"), symbol, months=months),
                                          tradable)
        for day in tradable:
            if day not in sessions:
                continue
            sessions_seen.add(day)
            touched, flagged = trades.touch_columns(sessions[day], sim3.TOUCH)
            bars = rules.SideBars.from_frame(touched)
            found: list[dict] = []
            sim3.strat_rows(bars, days[day], flagged, found.append, lambda run, why: None)
            own = ledger[(ledger["symbol"] == symbol) & (ledger["day"] == day)]
            found += [{"run": "production", "symbol": symbol, "day": day, "side": r.side, "pattern": "",
                       "entry_min": r.entry_min, "fill": r.fill, "stop": r.stop, "risk_atr": r.risk_atr,
                       "T1": r.T1, "T2": r.T2, "T3": r.T3, "ratchet_r": r.ratchet_r}
                      for r in own.itertuples(index=False)]
            for row in found:
                if row["run"] not in ENTRIES:
                    continue
                sign = rules.direction_sign(row["side"])
                fill_bar = int(np.searchsorted(bars.minute, int(row["entry_min"])))
                ladder = [float(row[c]) for c in ("T1", "T2", "T3")
                          if row[c] is not None and math.isfinite(float(row[c]))
                          and sign * (float(row[c]) - row["fill"]) > 0]
                got = hits.plans(bars, row["side"], fill_bar, float(row["fill"]), float(row["stop"]), ladder)
                rows.append({"entry": row["run"], "symbol": symbol, "day": day, "side": row["side"],
                             "pattern": row["pattern"], "entry_min": int(row["entry_min"]),
                             "fill": float(row["fill"]), "stop": float(row["stop"]),
                             "risk_atr": float(row["risk_atr"]), "t1": got["t1"], "t2": got["t2"],
                             "reach": int(got["reach"]), "ratchet": float(row["ratchet_r"]),
                             "h1": got["h1"], "h2": got["h2"]})
    frame = pd.DataFrame(rows).sort_values(["day", "entry", "symbol", "side"]).reset_index(drop=True)
    return frame, sorted(sessions_seen)


def f(v, digits=2) -> str:
    return "n/a" if v is None or not math.isfinite(v) else f"{v:+.{digits}f}"


def totals_table(frame: pd.DataFrame, sessions: list[str]) -> list[str]:
    n = len(sessions)
    lines = ["| Entry | Trades | A day | T1 reach | Ratchet: R per trade / per day / ATR per day "
             "| H1: R per trade / per day / ATR per day | H2: R per trade / per day / ATR per day |",
             "|---|---|---|---|---|---|---|"]
    for entry in ENTRIES:
        part = frame[(frame["entry"] == entry) & frame["day"].isin(sessions)]
        cells = []
        for column, _label in PLANS:
            if len(part) and n:
                cells.append(f"{f(part[column].mean(), 3)} / {f(part[column].sum() / n, 3)} / "
                             f"{f((part[column] * part['risk_atr']).sum() / n, 3)}")
            else:
                cells.append("n/a")
        reach = f"{part['reach'].mean():.0%}" if len(part) else "n/a"
        lines.append(f"| {SHORT[entry]} | {len(part)} | {len(part) / n if n else 0:.2f} | {reach} | "
                     + " | ".join(cells) + " |")
    return lines


def against_production(frame: pd.DataFrame, sessions: list[str]) -> list[str]:
    """Per-date H2 R of each Strat entry less production's ratchet R, over *sessions*."""
    lines = []

    def per_date(entry: str, column: str, scale: bool = False) -> np.ndarray:
        part = frame[frame["entry"] == entry]
        values = part[column] * part["risk_atr"] if scale else part[column]
        return values.groupby(part["day"]).sum().reindex(sessions, fill_value=0.0).to_numpy()

    base, base_atr = per_date("production", "ratchet"), per_date("production", "ratchet", True)
    for entry in ("L-15-all-2-2", "L-15-tfc-any"):
        d = per_date(entry, "h2") - base
        d_atr = per_date(entry, "h2", True) - base_atr
        n = len(d)
        if n < 2:
            lines.append(f"- {SHORT[entry]}: under two sessions.")
            continue
        se = d.std(ddof=1) / math.sqrt(n)
        lines.append(f"- {SHORT[entry]}, H2 less production's ratchet: {f(d.mean(), 3)} R per day "
                     f"(SE {se:.3f}, z {f(d.mean() / se if se > 0 else math.nan)}); in ATR {f(d_atr.mean(), 3)} "
                     f"per day; {n} sessions"
                     f"{'' if n >= MIN_SESSIONS else f', not evaluable before {MIN_SESSIONS}'}.")
    return lines


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("work")
    p.add_argument("start", nargs="?", default="2026-11-19")
    p.add_argument("--write")
    a = p.parse_args()
    frame, sessions = score(Path(a.work), a.start)
    after = [d for d in sessions if d > DATA_CUT]
    newest = sessions[-1]

    section = ["", f"## The Strat lead beside production, clean bars (tracked since 2026-12-13)", "",
               f"Running total, {sessions[0]} to {newest}, {len(sessions)} sessions. R in stop distances, no costs.",
               ""] + totals_table(frame, sessions)
    section += ["", f"Sessions after the study's data cut ({DATA_CUT}): {len(after)}.", ""]
    if after:
        section += totals_table(frame, after) + [""] + against_production(frame, after)
    section += ["", f"The newest session, {newest}:", ""] + totals_table(frame, [newest])
    print("\n".join(section))

    if a.write:
        out = Path(a.write)
        by_day = ["| Session | " + " | ".join(f"{SHORT[e]}: trades, reach, ratchet R, H1 R, H2 R" for e in ENTRIES)
                  + " |", "|---|---|---|---|"]
        for day in sessions:
            cells = []
            for entry in ENTRIES:
                part = frame[(frame["entry"] == entry) & (frame["day"] == day)]
                cells.append("0" if part.empty else
                             f"{len(part)}, {part['reach'].mean():.0%}, {f(part['ratchet'].sum())}, "
                             f"{f(part['h1'].sum())}, {f(part['h2'].sum())}")
            by_day.append(f"| {day}{'' if day <= DATA_CUT else ' *'} | " + " | ".join(cells) + " |")
        text = [
            "# The Strat lead: forward tracking beside production", "",
            f"**Updated through:** {newest}, by the nightly forward run (`forward.sh`). Analysis only; nothing in "
            "production reads this.", "",
            "**What is tracked.** The lead of the T1 reach study (`../2026-12-13-t1-reach.md`): a Strat setup bar "
            "on 15 minute bars whose range, widened by 0.10 ATR, holds a price printed in the 09:25 brief; entry on "
            "the break; stop at the setup bar's far side; T1 and T2 the brief's next prices ahead. Two versions: the "
            "2-2 reversal, and any of 2-1-2, 3-1-2 and 2-2 with 15/60 minute continuity. Beside them, production's "
            "own trades on the same sessions. SPY, QQQ, IWM; unadjusted one-minute bars, clean touches; R is "
            "movement in stop distances; ATR per day is R times each trade's risk in ATR; no costs.", "",
            "**Plans.** Ratchet: production's exit. H1: out at T1, else the stop, else the close. H2: out at T2 "
            "(T1 when there is one target), else the stop, else the close.", "",
            f"**How to read it (frozen 2026-12-13).** Sessions through {DATA_CUT} were inside the study that found "
            f"the lead, so only sessions after it (starred) are new evidence. Nothing is read before "
            f"{MIN_SESSIONS} of them. From then on the lead holds if its H2 R per day less production's ratchet R "
            "per day is at least 1.96 standard errors above zero by date and its H2 ATR per day is above "
            "production's ratchet ATR per day; it is dropped if its H2 R per day is below production's ratchet "
            "R per day. One trade can carry a small sample: the medians and the per-session rows are there for "
            "that.", "",
            f"## Running total since {sessions[0]} ({len(sessions)} sessions)", ""] + totals_table(frame, sessions)
        text += ["", f"## New evidence: sessions after {DATA_CUT} ({len(after)} sessions)", ""]
        text += (totals_table(frame, after) + [""] + against_production(frame, after)) if after else ["None yet."]
        medians = ", ".join(f"{SHORT[e]} {f(frame.loc[frame['entry'] == e, 'h2'].median())} R"
                            for e in ENTRIES if (frame["entry"] == e).any())
        top = frame[frame["entry"] != "production"].nlargest(3, "h2")
        text += ["", f"Median trade under H2 since {sessions[0]}: {medians}. Largest three Strat trades under H2: "
                 + "; ".join(f"{r.symbol} {r.day} {r.side} {f(r.h2)} R ({SHORT[r.entry]})"
                             for r in top.itertuples(index=False)) + ".",
                 "", "## By session (a star marks a session after the data cut)", ""] + by_day
        text += ["", "Every trade is in `strat-lead-trades.csv.gz` beside this file. Rebuild: "
                 "`python3 docs/superpowers/spikes/2026-12-13-t1-reach/forward_strat.py WORK START --write "
                 "docs/superpowers/spikes/2026-12-13-t1-reach` on a `forward.sh` work folder."]
        (out / "strat-lead.md").write_text("\n".join(text) + "\n")
        hits.write_gz(frame, out / "strat-lead-trades.csv.gz")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
