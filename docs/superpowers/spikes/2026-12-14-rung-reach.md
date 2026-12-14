# T1, T2 and T3 reach by ticker and block

**Date:** 2026-12-14
**Kind:** SPIKE. Analysis only. A count from history; nothing in production changes.
**Asked for by:** the owner, through the strategy-inventory chat (note of 2026-12-14 01:31Z).
**Definitions frozen first:** `2026-12-14-rung-reach/prereg.md`, commit `17a0a7853`, before any run.
**Full tables (every ticker by every block):** `2026-12-14-rung-reach/results/results.md`.
**Trade list:** `2026-12-14-rung-reach/ledgers/rungs.csv.gz` (51,025 trades, one row each, `SHA256SUMS`).

Sessions 2017-01-04 to 2026-12-07, five blocks of 499 dates, SPY, QQQ, IWM, unadjusted one-minute bars, no
costs. A rung is reached when it is touched on or before the first bar that touches the stop; the stop never
moves. Every rate is of all trades of the entry, so a card with no T2 or T3 counts as a miss for that rung.

## Plain words

1. **Production reaches T1 on 35% of trades, T2 on 7% and T3 on 1%.** Only 67% of its cards have a T2 and
   32% a T3; among the cards that have one, T2 is reached 10% of the time and T3 4%.
2. **The Strat entries reach T1 about half the time, T2 about one time in five and T3 about one in
   twenty.** 15 minute any pattern: 50% / 19% / 6%. With 15/60 continuity: 48% / 16% / 4%. 15 minute 2-2:
   50% / 18% / 5%. 5 minute 2-2: 48% / 18% / 6%.
3. **The prior-month 50% cluster reaches furthest: 55% / 25% / 12%**, on 360 trades in ten years.
4. **The rates are steady.** By block, production's T1 is 38 / 34 / 33 / 35 / 34% and the 15 minute Strat
   entry's is 50 / 48 / 50 / 51 / 51%. T2 and T3 move by a few points. The weakest cell is IWM in P2
   (2019 to 2020): T2 falls to 9% to 12% on the Strat entries.
5. **Tickers do not differ in reach.** For production and the Strat entries the three tickers are within
   a few points of each other on every rung (the cluster's 108 to 136 trades a ticker are too few to split). The 5 minute 2-2 reaches 48 / 18 / 6% on IWM, 49 / 18 / 6% on QQQ and 48 / 18 / 6% on
   SPY. Whatever sets IWM apart on that setup is not how often its targets are hit.
6. **The rungs are not the same distance apart across entries.** In stop distances the Strat T2 (2.9) looks
   like production's T2 (2.6). In ATR, which is the chart's unit, the Strat T2 is 0.47 away and production's
   T1 is 0.42 away: the Strat entry's second target is about where production's first is, reached 19% of the
   time on a stop of 0.16 ATR against 35% on a stop of 0.38 ATR.

## All tickers

| Entry | Trades | Has T2 / T3 | T1 / T2 / T3 reach | Among cards with the rung: T2 / T3 | Median distance in stop distances | In ATR | Median stop, ATR |
|---|---|---|---|---|---|---|---|
| Production | 3609 | 67% / 32% | 35% / 7% / 1% | 10% / 4% | 1.17 / 2.63 / 4.12 | 0.42 / 0.98 / 1.40 | 0.38 |
| Strat 15 min, any pattern | 12045 | 83% / 63% | 50% / 19% / 6% | 22% / 9% | 0.85 / 2.91 / 5.26 | 0.14 / 0.47 / 0.86 | 0.16 |
| Strat 15 min, any pattern, 15/60 | 11047 | 82% / 62% | 48% / 16% / 4% | 20% / 7% | 0.93 / 3.24 / 5.74 | 0.15 / 0.49 / 0.87 | 0.14 |
| Strat 15 min, 2-2 reversal | 11150 | 83% / 63% | 50% / 18% / 5% | 22% / 9% | 0.85 / 2.94 / 5.30 | 0.14 / 0.47 / 0.86 | 0.15 |
| Strat 5 min, 2-2 reversal | 12814 | 85% / 66% | 48% / 18% / 6% | 21% / 9% | 0.98 / 3.70 / 6.96 | 0.13 / 0.46 / 0.87 | 0.11 |
| Prior-month 50% cluster, morning | 360 | 100% / 100% | 55% / 25% / 12% | 25% / 12% | 1.22 / 2.96 / 4.90 | 0.20 / 0.50 / 0.81 | 0.15 |

## By block, all tickers (trades; T1 / T2 / T3 reach)

| Entry | P1 2017-18 | P2 2019-20 | P3 2021-22 | P4 2023-24 | P5 2025-26 |
|---|---|---|---|---|---|
| Production | 576; 38% / 8% / 2% | 659; 34% / 7% / 2% | 814; 33% / 6% / 1% | 760; 35% / 5% / 1% | 800; 34% / 6% / 1% |
| Strat 15 min, any pattern | 2009; 50% / 19% / 7% | 2313; 48% / 16% / 5% | 2430; 50% / 20% / 7% | 2627; 51% / 20% / 6% | 2666; 51% / 19% / 5% |
| Strat 15 min, any pattern, 15/60 | 1859; 48% / 17% / 6% | 2104; 46% / 14% / 4% | 2238; 48% / 18% / 6% | 2400; 49% / 17% / 4% | 2446; 49% / 16% / 4% |
| Strat 15 min, 2-2 reversal | 1858; 48% / 18% / 6% | 2138; 49% / 15% / 5% | 2258; 52% / 20% / 7% | 2445; 51% / 20% / 6% | 2451; 50% / 17% / 5% |
| Strat 5 min, 2-2 reversal | 2120; 48% / 19% / 7% | 2453; 46% / 15% / 5% | 2593; 49% / 19% / 6% | 2814; 50% / 19% / 5% | 2834; 47% / 18% / 5% |
| Prior-month 50% cluster, morning | 53; 47% / 21% / 9% | 57; 60% / 35% / 25% | 79; 54% / 25% / 11% | 65; 60% / 25% / 6% | 106; 53% / 22% / 11% |

## By ticker, all five blocks (trades; T1 / T2 / T3 reach)

| Entry | IWM | QQQ | SPY |
|---|---|---|---|
| Production | 1208; 34% / 6% / 1% | 1319; 33% / 7% / 1% | 1082; 36% / 6% / 1% |
| Strat 15 min, any pattern | 4020; 49% / 18% / 6% | 4109; 51% / 20% / 6% | 3916; 51% / 18% / 6% |
| Strat 15 min, any pattern, 15/60 | 3638; 46% / 14% / 4% | 3785; 49% / 17% / 5% | 3624; 49% / 17% / 4% |
| Strat 15 min, 2-2 reversal | 3697; 49% / 17% / 5% | 3823; 51% / 19% / 6% | 3630; 50% / 18% / 5% |
| Strat 5 min, 2-2 reversal | 4300; 48% / 18% / 6% | 4372; 49% / 18% / 6% | 4142; 48% / 18% / 6% |
| Prior-month 50% cluster, morning | 116; 54% / 20% / 8% | 136; 51% / 31% / 15% | 108; 59% / 23% / 13% |

The ticker-by-block cells (15 per entry) are in `results/results.md`. The cluster's are thin: SPY has 4 and 9
trades in P1 and P2.

## Notes and disclosures

- Block edges are by date count, so the year labels above are approximate: P1 2017-01-04 to 2018-12-27, P2 to
  2020-12-18, P3 to 2022-12-13, P4 to 2024-12-09, P5 to 2026-12-07.
- Nothing is fitted or chosen here, so all five blocks are shown and none is held out. T1 reach of these
  entries on these blocks was already known; T2, T3 and the ticker split are new.
- Rungs are walked in order, as production's ladder does: a T2 counts only if T1 counts.
- Banked (the rung touched strictly before the stop's bar) differs from reach by under one point in every
  cell.
- The cluster entry's T1 is its own target (the next cluster of levels ahead); T2 and T3 are the next two
  clusters beyond it from the session's level set as the `clusters` command builds it, so every cluster trade
  has all three. Its walk starts on the bar after the touch, as that command's does.
- Checks that passed: production's rung count equals the ledger's `hold_max_rung` on every trade with no
  target behind the fill; T1 reach equals the T1 reach study's on all 50,665 production and Strat trades; the
  cluster's banked T1 equals the command's `outcome == target` on all 360.
- Not computed here: R under any exit. Those are in `2026-12-13-t1-reach.md`.

## Recompute

```
cd docs/superpowers/spikes/2026-12-14-rung-reach
sha256sum -c ledgers/SHA256SUMS
python3 rungs.py tables --ledgers ledgers --out results
```
