"""Print the forward run's tables from the ledgers forward.sh wrote.

Reads the study commands' output files and counts rows; it walks no bar and
decides no trade. A figure with no row prints its count and a dash, never 0.
"""
import sys
from pathlib import Path

import pandas as pd

WORK, START = Path(sys.argv[1]), sys.argv[2]
EDGES = (0.30, 0.60)


def shown(value, spec="+.2f"):
    return "-" if value is None or pd.isna(value) else format(value, spec)


def ledger(name):
    rows = pd.read_csv(WORK / name / "trades.csv")
    return rows[rows["day"] >= START]


def traded(rows):
    return rows[rows["traded"] == True]  # noqa: E712  (a CSV column of booleans)


def reach(rows):
    return (rows["hold_max_rung"] >= 1).mean() if len(rows) else None


def line(label, rows):
    return (f"| {label} | {len(rows)} | {shown(reach(rows), '.0%')} | {shown(rows['t1_or_loss_r'].sum() if len(rows) else None)} "
            f"| {shown(rows['ratchet_r'].sum() if len(rows) else None)} | {shown(rows['hold_r'].sum() if len(rows) else None)} |")


clean = ledger("clean")
days = sorted(clean["day"].unique())
measured = sorted(clean.loc[clean["skip_reason"].fillna("").isin(["session_bars_unavailable", "stale_daily"]) == False, "day"].unique())  # noqa: E712
newest = measured[-1] if measured else None
print(f"# Level study forward run, {START} to {newest or START}")
print(f"\nSessions in the maps: {len(days)}; with bars and a current daily row: {len(measured)}. R is in units of each trade's risk. No costs.\n")

print("## The four runs\n")
print("| Run | Trades | T1 reach | T1-or-loss R | Ratchet R | Hold R |")
print("|---|---|---|---|---|---|")
for label, name in (("Raw bars, production rules", "raw"), ("Clean bars", "clean"),
                    ("Clean bars, opened-through sessions entered", "anyopen"),
                    ("Clean bars, guides on blank cards", "guides")):
    print(line(label, traded(ledger(name))))

by_symbol = traded(clean)
print("\n## SPY and QQQ against IWM, clean bars (candidate of 2026-12-13, fairer-yardstick E1)\n")
print("| Symbols | Trades | T1 reach | T1-or-loss R | Ratchet R | Hold R |")
print("|---|---|---|---|---|---|")
print(line("SPY and QQQ", by_symbol[by_symbol["symbol"] != "IWM"]))
print(line("IWM", by_symbol[by_symbol["symbol"] == "IWM"]))

anyopen = traded(ledger("anyopen"))
print("\n## Opened-through sessions alone (Rule 2 cohort)\n")
print("| Cohort | Trades | T1 reach | T1-or-loss R | Ratchet R | Hold R |")
print("|---|---|---|---|---|---|")
print(line("Opened through the trigger", anyopen[anyopen["opened_through"] == True]))  # noqa: E712
guides = traded(ledger("guides"))
print(line("Blank card, guide as target", guides[guides["ladder_source"] == "guides"]))

print("\n## Card rates by trigger-to-T1 distance (Rule 1), clean bars\n")
rows = traded(clean).copy()
rows["distance"] = (rows["T1"] - rows["trigger"]).abs() / rows["atr"]
print("| Bucket | Trades | Reached T1 | Rate |")
print("|---|---|---|---|")
for label, low, high in (("under 0.30 ATR", -1, EDGES[0]), ("0.30 to 0.60 ATR", EDGES[0], EDGES[1]), ("over 0.60 ATR", EDGES[1], 1e9)):
    part = rows[(rows["distance"] >= low) & (rows["distance"] < high)] if low >= 0 else rows[rows["distance"] < high]
    print(f"| {label} | {len(part)} | {int((part['hold_max_rung'] >= 1).sum())} | {shown(reach(part), '.0%')} |")

readings = pd.read_csv(WORK / "ten-minute" / "readings.csv")
readings = readings[readings["day"] >= START]
still_open = readings[readings["resolved_by_10"] == False]  # noqa: E712
print("\n## Ten minutes after the fill (E-B), clean bars\n")
print(f"Trades: {len(readings)}; resolved inside ten minutes: {int(readings['resolved_by_10'].sum())}; still open: {len(still_open)}.\n")
print("| Group | Trades | Reached T1 | Rate |")
print("|---|---|---|---|")
for label, flag in (("Warned (EMA spread and RSI both against)", True), ("Not warned", False)):
    part = still_open[still_open["warned"] == flag]
    print(f"| {label} | {len(part)} | {int(part['t1_hit'].sum())} | {shown(part['t1_hit'].mean() if len(part) else None, '.0%')} |")

print("\n## Prior-month 50% cluster, touches before 11:00 ET (E-C), clean bars\n")
print("| Fill | Kind | Entries | Mean R | Sum R |")
print("|---|---|---|---|---|")
for fill in ("touch", "next-open"):
    entries = pd.read_csv(WORK / f"clusters-{fill}" / "entries.csv")
    entries = entries[(entries["day"] >= START) & (entries["before_11"] == True)]  # noqa: E712
    for kind in ("PM50 cluster", "other cluster"):
        part = entries[entries["kind"] == kind]
        print(f"| {fill} | {kind} | {len(part)} | {shown(part['r'].mean() if len(part) else None, '+.3f')} | {shown(part['r'].sum() if len(part) else None)} |")

print(f"\n## The newest session with bars, {newest or '-'}, clean bars\n")
last = clean[clean["day"] == newest]
print("| Ticker | Side | Entry | Fill | Stop | T1 | Ratchet R | Hold R |")
print("|---|---|---|---|---|---|---|---|")
for row in last.itertuples():
    status = "entered" if row.traded else (row.skip_reason if isinstance(row.skip_reason, str) and row.skip_reason else row.entry_status)
    print(f"| {row.symbol} | {row.side} | {status} | {shown(row.fill, '.2f')} | {shown(row.stop, '.2f')} | {shown(row.T1, '.2f')} "
          f"| {shown(row.ratchet_r)} | {shown(row.hold_r)} |")
