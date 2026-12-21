# November 2026 on three cards: 09:25, 09:29 and what was live

**Date:** 2026-12-21. **Kind:** SPIKE, analysis only. One read-only production query (run
`db-query-57fm5`); nothing written there.
**Asked for by:** the owner through the stocks inventory thread (04:10Z): check the 09:29 card result
(commit 3e5c986d6) against what happened in November 2026.
**Rules:** `2026-12-21-november-card-check/prereg.md`, committed before any run (`bb6b394e6`).
**Data:** SPY, QQQ, IWM, 2026-11-02 to 2026-11-30, 20 sessions, unadjusted one-minute bars. R is
movement in stop distances. No costs. Twenty sessions is a list, not a test.

## Short answer

1. **The 09:29 card changes one production trade in November.** QQQ 2026-11-23 becomes a call trade
   and loses 0.28 R; T1 is not hit. Everything else is identical, target hits included (18 / 2 / 1).
2. **The other two entries barely move.** The 5 minute 2-2 list loses one QQQ entry on 11-23; the
   prior-month 50% cluster entries are identical.
3. **The card that was actually live differs from both rebuilds far more than they differ from each
   other.** The 09:20 late-slot card exists only from 2026-11-17 (9 of the 20 sessions). On those 9
   sessions the live trigger equals the rebuilds to the cent on 24 of 54 sides, is within 0.02 ATR on
   38, and is more than 0.15 ATR away on 6. Production's rules on the live card give 11 trades and
   -0.97 R against 12 trades and +2.77 R on the 09:25 rebuild.

## Check first

The 09:25 run equals the T1 reach ledger's November figures: 12 trades per ticker, IWM +7.78,
QQQ +5.73, SPY +5.67 R.

## Part 1: production's entry and ratchet

| Card | Trades | R | T1 / T2 / T3 hit | IWM | QQQ | SPY |
|---|---|---|---|---|---|---|
| 09:25 | 36 | +19.17 | 18 / 2 / 1 | 12, +7.78 | 12, +5.73 | 12, +5.67 |
| 09:29 | 37 | +18.89 | 18 / 2 / 1 | 12, +7.78 | 13, +5.45 | 12, +5.67 |

Every difference:

| What | Trade | 09:25 | 09:29 |
|---|---|---|---|
| Appears | QQQ 2026-11-23 call | no trade (the trigger 653.04 was behind the open) | trigger 656.07, filled 10:25 at 656.39, stop 637.01, T1 661.14 not hit, T2 676.49 not hit, **-0.28 R** |
| Changes | QQQ 2026-11-04 call | filled 09:45 at 697.58, stop 685.34, T1 698.63 hit, no T2, 0.00 R | the same, with a T2 at 711.62 that is not hit, 0.00 R |

So yes: QQQ 11-23 becomes a trade on the 09:29 card, a small loser.

## Part 2: the two other entries

| Entry | Card | Trades | R | Hits |
|---|---|---|---|---|
| 5 minute 2-2 at a brief level | 09:25 | 111 | +41.62 | 55 / 7 / 2 |
| | 09:29 | 110 | +42.62 | 55 / 7 / 2 |
| Prior-month 50% cluster, morning | 09:25 | 4 | +3.64 | 3 targets |
| | 09:29 | 4 | +3.64 | 3 targets |

- **5 minute 2-2:** one entry disappears on the 09:29 card, QQQ 2026-11-23 put (filled 11:16 at
  651.11, stop 653.99, -1.00 R on the 09:25 card). Four trades keep their fill, stop, hits and R and
  print a different target price (QQQ 11-04 call, QQQ 11-23 call, SPY 11-23 call and put, SPY 11-27
  call). Hits here are rungs reached while the trade was open under the ratchet.
- **Cluster:** no entry differs (IWM 1, SPY 3, QQQ none on both cards).

## Part 3: what was live

**What the stored rows are.** `premarket_analysis` holds a row for every one of the 60 ticker-days.
- 2026-11-02 to 11-13 (10 sessions): written at 08:30 ET (two on the Sunday evening run), level rule
  v1 or none recorded, **no plan targets stored**.
- 2026-11-16: written 08:31, rule v3, plan targets stored.
- 2026-11-17 to 11-30 (9 sessions): written 09:21 or 09:22 ET by the late slot, rule v5. The
  scheduler `premarket-brief-late` reads `20 9 * * 1-5 America/New_York`, enabled (read 2026-12-21).

So "the live 09:20 card" can be compared on 9 sessions, 54 sides.

**Live against the rebuilds, late-slot sessions, sides counted to the cent:**

| | Equals both rebuilds | Equals 09:25 only | Equals neither | Live has none |
|---|---|---|---|---|
| Trigger | 24 | 1 | 29 | 0 |
| Stop | 32 | 1 | 21 | 0 |
| T1 | 40 | 0 | 13 | 0 |
| T2 | 16 | 0 | 20 | 1 |
| T3 | 7 | 0 | 8 | 1 |

How far apart, live against the 09:25 rebuild: the trigger is within one cent on 30 of 54 sides,
within 0.02 ATR on 38, between 0.02 and 0.15 ATR on 10, and further on 6. T1 is within one cent on
44 of 51 sides and more than 0.15 ATR away on 3. The six large trigger gaps are all on four dates:

| Side | Live trigger | 09:25 rebuild | Gap (ATR) |
|---|---|---|---|
| SPY 2026-11-23 put | 704.02 | 689.81 | 1.05 |
| QQQ 2026-11-23 put | 626.44 | 608.45 | 0.96 |
| IWM 2026-11-23 put | 261.60 | 256.61 | 0.92 |
| SPY 2026-11-19 put | 734.58 | 730.20 | 0.39 |
| IWM 2026-11-27 put | 272.14 | 270.54 | 0.27 |
| QQQ 2026-11-20 call | 641.85 | 645.04 | 0.19 |

The 09:29 rebuild is no closer to the live card than the 09:25 one: no side equals 09:29 only.

**Production's rules on each card, the 9 late-slot sessions:**

| Card | Trades | R | T1 / T2 / T3 hit | IWM | QQQ | SPY |
|---|---|---|---|---|---|---|
| Live (09:20) | 11 | -0.97 | 4 / 1 / 0 | 5, +0.96 | 3, -1.58 | 3, -0.35 |
| 09:25 rebuild | 12 | +2.77 | 5 / 0 / 0 | 5, +1.88 | 4, +1.89 | 3, -1.00 |
| 09:29 rebuild | 13 | +2.48 | 5 / 0 / 0 | 5, +1.88 | 5, +1.60 | 3, -1.00 |

What moves the total between the live card and the 09:25 rebuild:

| Trade | Live card | 09:25 rebuild |
|---|---|---|
| QQQ 2026-11-20 put | no trade | filled 10:25 at 630.97, T1 614.28 hit, **+3.47 R** |
| IWM 2026-11-17 call | trigger 272.37, filled 09:45 at 272.54, stopped, **-1.00 R** | no trade (trigger 272.94) |
| SPY 2026-11-19 put | filled 10:15 at 734.15, T1 730.20 and T2 726.79 hit, **+0.65 R** | filled 10:35 at 728.67, T1 726.79 hit, 0.00 R |
| IWM 2026-11-30 put | no trade | filled 10:00 at 273.44, -0.07 R |

Four more trades differ only by a cent on the stop or by a target price, with the same result.
One trade (QQQ 11-20) is the whole difference in R.

**Before the late slot (11 sessions).** The live trigger equals the rebuilds on 6 of 66 sides: those
rows are the 08:30 brief under older level rules. With no plan targets stored before 11-16,
production's rules take 3 trades on the live rows (all on 11-16, +5.25 R) against 24 on either
rebuild (+16.41 R). That is a comparison of rule versions, not of card times.

## What this does and does not say

- November agrees with the ten-year result: moving the card from 09:25 to 09:29 changes almost
  nothing.
- **Checked later the same day: the cause is the daily bars, not the clock.** See "The cause of the gap" in
  `2026-12-21-experiment-program.md` and `2026-12-21-november-card-check/results/daily-source.md`.
- When this note was first written the cause had not been checked. The candidates listed then:
  Candidates, none confirmed: the live row is built from the 09:20 premarket snapshot and not from
  stored bars; the rebuild's parameters come from the study's fixture
  (`tests/fixtures/level_study/level_param_policy.json`) and not from the production parameter
  tables; the live prices are not rounded to the cent.
- "Production's rules on the live card" is the study's entry, stop and ratchet run on the stored
  prices (with the live basis's ATR). It is not what the signal monitor did those days.
- Rows stored for dates that are not sessions (11-14, 11-15, 11-22, 11-26, 11-29) were not used.

## Files

`2026-12-21-november-card-check/`: `prereg.md`, `november.py`, `results/november.md` (every table,
including every 09:25 trade), `ledgers/` (`production`, `strat-5m-2-2`, `pm50`, `card-prices`,
`live-rows`, all `.csv.gz`). The cluster entries come from
`python -m scripts.analysis.level_study.clusters` run on each card's November maps.
