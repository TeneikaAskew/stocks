# Are the targets being hit? A count from the 09:30 open, by ticker

**Date:** 2026-12-19
**Kind:** SPIKE. A count of price reaching levels. No entry, no stop, no exit, no R, no money.
**Asked for by:** the owner: from the open, does price reach T1, T2, T3 and the ATR levels, and is IWM
different from SPY and QQQ?
**Definitions frozen first:** `2026-12-19-target-census/prereg.md`, commit `fd55f1920`.
**Full tables:** `2026-12-19-target-census/results/results.md` (every level, both directions, by block).
**Data:** `2026-12-19-target-census/ledgers/levels.csv.gz`, one row per level per day (239,288 rows).

Every session with a 09:25 card, 2017 to 2026: IWM 2,398, QQQ 2,389, SPY 2,254. A level is **hit**
when the session's high (for a level above the 09:30 open) or low (below it) reaches it by 16:00.

## Plain words

1. **IWM's targets are hit as often as SPY's and QQQ's. Nothing is wrong with IWM's levels.** T1
   above the open is hit on 20% of IWM's days, 19% of QQQ's and 20% of SPY's. T1 below the open: 22%,
   20%, 20%. T2 and T3 are the same story. On every kind of level IWM is level with or a point or two
   ahead of the other two.
2. **The earlier statement that "IWM is not doing well" was about money, not about targets.** It
   measured how far trades ran after an entry. Measured the way this question asks, by whether price
   goes to the levels, the three tickers behave the same.
3. **For all three, the targets are hit less often than the triggers because they sit further than
   price usually travels.** The trigger is hit about two days in three. T1 is hit about one day in
   five on each side, and on about one day in three on one side or the other. T2 is hit about one day
   in seventeen, T3 about one in fifty.
4. **Distance from the open decides it, the same for every ticker.** A level within 0.25 ATR of the
   open is hit 80% of the time; 0.25 to 0.50 ATR, about 50%; 0.50 to 1.00 ATR, about 22%; beyond
   1 ATR, 1% to 2%. The median day travels 0.35 ATR up and 0.35 down from the open. T1 sits a median
   0.7 ATR away, T2 1.2 to 1.3, T3 1.5 to 1.8.
5. **The ATR levels follow the same rule.** The 0.5 ATR guide is hit 20% to 24% of the time, the
   1 ATR guide 8% to 9%, 1.5 ATR 4% to 5%, 2 ATR 3%.
6. **One small difference:** IWM reaches its triggers a little earlier in the day (51% by 10:30 on
   both sides, against 47% and 41% for SPY).

## Levels above the open (the CALL side of the card)

Share hit is of the days the level was ahead of the open.

| Level | IWM hit | QQQ hit | SPY hit | Median distance from the open (IWM / QQQ / SPY) |
|---|---|---|---|---|
| Trigger | 66% | 69% | 67% | 0.19 / 0.18 / 0.18 ATR |
| T1 | 20% | 19% | 20% | 0.71 / 0.72 / 0.69 ATR |
| T2 | 6% | 5% | 5% | 1.23 / 1.24 / 1.20 ATR |
| T3 | 1% | 4% | 0% | 1.54 / 1.53 / 1.51 ATR |
| Nearest ATR guide | 16% | 16% | 15% | 0.85 / 0.79 / 0.77 ATR |

## Levels below the open (the PUT side of the card)

| Level | IWM hit | QQQ hit | SPY hit | Median distance from the open (IWM / QQQ / SPY) |
|---|---|---|---|---|
| Trigger | 66% | 65% | 61% | 0.22 / 0.20 / 0.22 ATR |
| T1 | 22% | 20% | 20% | 0.73 / 0.74 / 0.75 ATR |
| T2 | 6% | 6% | 6% | 1.28 / 1.33 / 1.32 ATR |
| T3 | 2% | 2% | 3% | 1.75 / 1.85 / 1.79 ATR |
| Nearest ATR guide | 18% | 17% | 16% | 0.96 / 0.97 / 0.99 ATR |

## Per day

| | IWM | QQQ | SPY |
|---|---|---|---|
| Either trigger hit | 84% | 90% | 87% |
| T1 hit on either side | 34% | 31% | 30% |
| T1 hit on both sides | 1% | 0% | 1% |
| Any ATR guide hit | 31% | 31% | 28% |
| No card level hit at all | 8% | 7% | 9% |

## ATR guides by their multiple

| Guide | IWM hit | QQQ hit | SPY hit | Median distance from the open |
|---|---|---|---|---|
| 0.5 ATR | 24% | 22% | 20% | 0.7 ATR |
| 1.0 ATR | 9% | 9% | 8% | 1.1 ATR |
| 1.5 ATR | 5% | 5% | 4% | 1.5 ATR |
| 2.0 ATR | 3% | 3% | 3% | 1.9 ATR |

A guide's multiple is measured from its anchor level, not from the open, which is why the 0.5 ATR
guide sits 0.7 ATR from the open.

## Every level on the map, by how far it is from the open

| Distance from the open | IWM hit | QQQ hit | SPY hit |
|---|---|---|---|
| Under 0.25 ATR | 81% | 81% | 79% |
| 0.25 to 0.50 ATR | 50% | 48% | 47% |
| 0.50 to 1.00 ATR | 22% | 22% | 21% |
| Over 1.00 ATR | 1% | 2% | 2% |

Median travel from the open: IWM 0.35 ATR up and 0.38 down, QQQ 0.35 and 0.34, SPY 0.33 and 0.33.

## By period

T1 hit rates by block (P1 to P5) run 18% to 25% for IWM, 15% to 22% for QQQ and 18% to 24% for SPY,
with no ticker consistently ahead. The newest block is the lowest for QQQ (15% up, 17% down). The
block table for every level is in `results/results.md`.

## What follows from this

- If the question is "does price go to the targets", the answer is the same for IWM as for the other
  two, and the thing that decides it is how far the target is from the open, not the ticker.
- A card that wants T1 hit more often needs T1 nearer: at 0.25 to 0.50 ATR from the open a level is
  hit about half the time, against one time in five where T1 sits now.

## Notes

- Hit rates here are from the open with nothing else required. The 34% to 36% "T1 reach" of earlier
  notes was after an entry at the trigger and before a stop, a different count.
- A level already through at the open (the open is beyond it) is not counted as hit or missed: 3% to
  9% of triggers, under 1% of targets.

## Recompute

```
cd docs/superpowers/spikes/2026-12-19-target-census
sha256sum -c ledgers/SHA256SUMS
python3 census.py tables --ledgers ledgers --out results
```
