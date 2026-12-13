# Next intraday round: exits, entries, filters and combinations under the audit's rules

**Date:** 2026-12-13
**Kind:** SPIKE. Analysis only. No production change, deploy, merge or pull request.
**Asked for by:** the stocks channel's audit, on the owner's instruction (note of 2026-12-13 05:58Z).
**Rules frozen first:** `2026-12-13-next-round/prereg.md`, commit `961561bee`, before any run.
**Full tables:** `2026-12-13-next-round/results/results.md`. Everything in them recomputes from
`2026-12-13-next-round/data/` with `evaluate3.py`; no bar export is needed.

## Plain-words summary

1. **Nothing passes Holm. One row passes its rule: dropping IWM.** Of 65 verdict rows, 53 had enough
   trades to judge. Production's entry, stop and exit stand.
2. **Exits and stops.** No exit beats the ratchet. Hold to the close (+0.017 R per day) and the 1.0 ATR
   trail (+0.013) are a little ahead and inside the noise. Taking half off at T1 is worse (-0.026 R per
   day, 2.4 SE below). Getting out on a close back through the trigger, or at 12:00, costs about
   0.05 R per day. The five-minute stop looks better in R (+0.017 per day) only because its stop is
   tighter: in ATR, which is what the stock actually moved, it is worse (-0.022 ATR per day).
3. **Strat entries on the break.** None of the 48 rows passes; 12 have too few trades to judge. The
   family that trades at any brief level makes more R per day (up to +0.27 against +0.107) by taking
   about five trades a day on thin stops, but less per trade than the baseline, unevenly by block, and
   not more in ATR in every block. The family at the side's own trigger makes more per trade for the
   5 minute 2-1-2 (+0.102 against +0.067) on half as many trades, beats the baseline in two test blocks
   and loses in the newest.
4. **Filters.** Drop IWM passes its rule again (kept +0.108 R per trade, dropped -0.006, Welch z 2.32,
   all three blocks) and fails Holm (p 0.010 against a bar of 0.0009). This is the same six years
   looked at a second time, not a second confirmation. With the gap, side, the prior day's bar, stop
   width and opening volume do not pass. The stop-width form that looked best on 2017 to 2020 is the
   worst on 2021 to 2026.
5. **Combinations.** Only one filter survived, so there is no pair of survivors to run. The pair
   chosen on 2017 to 2020 alone (drop IWM with the prior day's bar type) does nothing on the test
   blocks (+0.009 R per trade, z 0.18).
6. **Power: the filter rule cannot see an effect of the size asked.** A real +0.05 R per trade filter
   edge is caught 15% to 20% of the time. A filter has to separate kept from dropped trades by about
   +0.12 to +0.15 R per trade to be caught 70% of the time, about twice the baseline's whole edge.
   The exit rule is strong for exits that change few trades (a real +0.03 R per trade is caught 96% of
   the time for hold) and weak for stops (11% to 27%).
7. **Audit defects.** (a) 12 of 3,609 baseline trades had a target at or behind the fill; fixing the
   ladder changes 8 trades and the baseline by -0.0006 R per day. (b) Every table carries R per day in
   ATR, and it changes one reading (the five-minute stop). (c) The corrected with-stop window moves the
   monitor's stopped share from 48.0% to 47.5% and changes no conclusion.

## Baseline and defect (a)

Test blocks P3 to P5: 1,497 dates, 2,374 baseline trades.

| Baseline | R per trade | R per day | R per day in ATR |
|---|---|---|---|
| Fixed ladder (targets strictly beyond the fill) | +0.067 | +0.107 | +0.033 |
| Production ladder | +0.068 | +0.107 | +0.034 |

12 trades (0.3%, not the 1% the audit estimated) had a brief target at or behind the fill; 4 of them
had no target beyond it and are held under their stop. The R of 8 trades changes, all in the test
blocks, by -0.112 R on average. Every comparison below is against the fixed ladder.

| Block | Dates | Trades | R per trade | R per day | R per day in ATR |
|---|---|---|---|---|---|
| P1 2017-01-04 to 2018-12-27 | 499 | 576 | +0.049 | +0.057 | +0.030 |
| P2 2018-12-28 to 2020-12-18 | 499 | 659 | +0.031 | +0.041 | +0.012 |
| P3 2020-12-21 to 2022-12-13 | 499 | 814 | +0.050 | +0.081 | +0.011 |
| P4 2022-12-14 to 2024-12-09 | 499 | 760 | +0.070 | +0.107 | +0.044 |
| P5 2024-12-10 to 2026-12-07 | 499 | 800 | +0.082 | +0.132 | +0.045 |

## Step 0: power

500 draws, seed 20261213. "Detected" is the rule alone; the last column adds the strictest Holm step
(53 rows, p at or under 0.00094, z 3.11).

**Rule P, +0.03 R.** The audit's note does not say per trade or per day, so both were run.

| Template | +0.03 R on every trade | +0.03 R on every date | Effect caught 70% of the time (per trade) | With Holm (per trade) |
|---|---|---|---|---|
| Hold less ratchet (ledger, before the runs) | 96% | 58%, flagged | 0.022 | 62% |
| T1-or-loss less ratchet (ledger, before the runs) | 57%, flagged | 31%, flagged | 0.035 | 25% |
| 1.1 Hold | 96% | 58%, flagged | 0.022 | 63% |
| 1.2 Half at T1, runner under the ratchet | 98% | 74% | 0.018 | 84% |
| 1.3 Half at T1, runner at breakeven | 98% | 76% | 0.018 | 82% |
| 1.4 ATR trail 0.5 | 76% | 42%, flagged | 0.028 | 39% |
| 1.5 ATR trail 1.0 | 96% | 58%, flagged | 0.021 | 70% |
| 1.6 Close back through the trigger | 37%, flagged | 18%, flagged | 0.049 | 8% |
| 1.7 Out at 12:00 | 39%, flagged | 18%, flagged | 0.046 | 10% |
| 1.8 Five-minute stop | 11%, flagged | 5%, flagged | 0.088 | 1% |
| 1.9 0.25 ATR stop | 27%, flagged | 12%, flagged | 0.051 | 3% |

**Rule K, +0.05 R on every kept trade.**

| Kept share or filter | Detected | Effect caught 70% of the time | With Holm |
|---|---|---|---|
| One third, one half, two thirds kept (before the runs) | 17%, 20%, 17%, all flagged | 0.128, 0.122, 0.130 R per trade | 2% to 3% |
| 3.1 to 3.6 with their own kept counts | 15% to 20%, all flagged | 0.120 to 0.146 R per trade | 1% to 3% |

Reading: with 2,374 test trades, Rule K is flagged everywhere. A filter that fails here has not been
shown useless; the test cannot tell a +0.05 R filter from none. Rule P can rule out a +0.03 R per trade
gain for hold, the partials and the 1.0 ATR trail, and cannot for the stops.

## Step 1: exits and stops (Rule P)

Same 814 / 760 / 800 trades in P3 / P4 / P5 on every row. Differences are from the fixed baseline.

| Variant | R per trade | R per day | R per day in ATR | Per-day difference (z, blocks) | In ATR per day (z) | Rule | Holm |
|---|---|---|---|---|---|---|---|
| Baseline: structural stop, ratchet | +0.067 | +0.107 | +0.033 | | | | |
| 1.1 Hold to the close | +0.078 | +0.124 | +0.042 | +0.017 (1.24, 2/3) | +0.009 (1.27) | no | no |
| 1.2 Half at T1, half under the ratchet | +0.051 | +0.080 | +0.023 | -0.026 (-2.43, 1/3) | -0.010 (-2.25) | no | no |
| 1.3 Half at T1, half held, stop at the fill | +0.051 | +0.081 | +0.023 | -0.026 (-2.41, 1/3) | -0.010 (-2.28) | no | no |
| 1.4 ATR trail 0.5 | +0.066 | +0.104 | +0.031 | -0.002 (-0.14, 1/3) | -0.002 (-0.26) | no | no |
| 1.5 ATR trail 1.0 | +0.075 | +0.119 | +0.039 | +0.013 (0.96, 2/3) | +0.006 (0.85) | no | no |
| 1.6 Out on a five-minute close back through the trigger | +0.034 | +0.054 | +0.016 | -0.052 (-1.67, 1/3) | -0.017 (-1.35) | no | no |
| 1.7 Out at 12:00 | +0.032 | +0.051 | +0.010 | -0.055 (-1.89, 0/3) | -0.023 (-1.97) | no | no |
| 1.8 Stop: five-minute floored | +0.078 | +0.124 | +0.012 | +0.017 (0.30, 1/3) | -0.022 (-1.87) | no | no |
| 1.9 Stop: 0.25 ATR from the fill | +0.065 | +0.103 | +0.026 | -0.004 (-0.12, 2/3) | -0.008 (-0.84) | no | no |

The grid of all eight exits under all three stops is in `results.md`, with no verdict. Its best R cell
is the 0.5 ATR trail under the five-minute stop (+0.159 R per day); in ATR that cell is +0.019 a day,
under the baseline's +0.033. That is defect (b) at work: a tighter stop inflates R without the stock
moving any further.

## Step 2: entries (Rule N)

48 rows: two families, three timeframes, with and without 15/60 minute continuity, three patterns and
"any of the three". The full table is in `results.md`. Counts: 36 judged, 12 not evaluable (under 100
trades in a test block: every 60 minute 3-1-2, most of family T on 60 minutes, family T 3-1-2 on 5 and
15 minutes). None passes. No row is 2.58 SE above the baseline per day; the highest is 1.61.

The rows nearest the baseline or above it:

| Variant | Trades P3 / P4 / P5 | R per trade | R per day | R per day in ATR | Per day less baseline (z) | Lines met | Rule |
|---|---|---|---|---|---|---|---|
| Baseline | 814 / 760 / 800 | +0.067 | +0.107 | +0.033 | | | |
| L 15m, any pattern, 15/60 continuity | 2238 / 2400 / 2446 | +0.057 | +0.270 | +0.043 | +0.163 (1.61) | 1 of 4 | no |
| L 15m 2-2 reversal | 2258 / 2445 / 2451 | +0.055 | +0.263 | +0.042 | +0.157 (1.54) | 1 of 4 | no |
| L 15m, any pattern | 2430 / 2627 / 2666 | +0.048 | +0.248 | +0.039 | +0.141 (1.40) | 1 of 4 | no |
| L 5m 2-2 reversal, 15/60 continuity | 2292 / 2506 / 2527 | +0.048 | +0.236 | +0.029 | +0.129 (1.18) | 0 of 4 | no |
| T 5m, any pattern | 770 / 842 / 828 | +0.066 | +0.108 | +0.034 | +0.001 (0.02) | 0 of 4 | no |
| T 5m 2-1-2 | 408 / 430 / 405 | +0.102 | +0.084 | +0.024 | -0.022 (-0.52) | 0 of 4 | no |
| T 5m 2-2 reversal, 15/60 continuity | 513 / 600 / 593 | +0.084 | +0.096 | +0.035 | -0.011 (-0.28) | 1 of 4 | no |

Family L (setup bar at any brief price, stop at the setup bar's far side): about five trades a day,
mean risk 0.12 to 0.18 ATR, T1 reached 45% to 51% of the time. Its R per day is two and a half times
the baseline's on some rows and its date-to-date swing is larger still, so no difference is
distinguishable from zero. By block the 15 minute 2-2 row is +0.429 / +0.214 / +0.147 R per day: above
the baseline each time and falling. Its R per trade is below the baseline's in P4 and P5 and its ATR
per day is below the baseline's in P4 and P5.

Family T (setup bar at the side's own trigger, the brief's stop and targets): the 5 minute 2-1-2 makes
+0.111 / +0.141 / +0.050 R per trade by block against the baseline's +0.050 / +0.070 / +0.082. It was
the standout of the earlier round's unjudged split; judged here, it is ahead per trade in two blocks,
behind in the newest, and behind per day throughout because it trades half as often.

**Prior-month 50% cluster, forward from 2026-11-19.** 16 sessions to 2026-12-11, 2 morning entries.
No verdict: it cannot reach 100 trades a block.

| Fill | Symbol | Day | Time | Direction | Entry | Stop | Outcome | R | R in ATR |
|---|---|---|---|---|---|---|---|---|---|
| touch | IWM | 2026-12-08 | 09:31 | down | 271.25 | 271.95 | target | +0.80 | +0.112 |
| touch | QQQ | 2026-12-10 | 09:37 | up | 653.81 | 652.06 | stop | -1.00 | -0.101 |
| next-open | IWM | 2026-12-08 | 09:31 | down | 271.35 | 271.95 | target | +1.12 | +0.133 |
| next-open | QQQ | 2026-12-10 | 09:37 | up | 654.59 | 652.06 | stop | -1.00 | -0.146 |

Totals: touch -0.20 R (+0.011 ATR); next-open +0.12 R (-0.013 ATR). One win and one loss.

## Step 3: filters (Rule K)

| Variant | Kept P3 / P4 / P5 | Kept R per trade | Dropped R per trade | Difference (Welch z, blocks) | Dropping adds per day (z) | Rule | Holm |
|---|---|---|---|---|---|---|---|
| 3.1 Drop IWM | 521 / 486 / 521 | +0.108 | -0.006 | +0.114 (2.32, 3/3) | +0.003 (0.15) | yes | no |
| 3.2 With the gap | 486 / 499 / 492 | +0.075 | +0.055 | +0.019 (0.39, 2/3) | -0.033 (-1.22) | no | no |
| 3.3 Side: CALL only (chosen on P1 and P2) | 371 / 372 / 362 | +0.074 | +0.061 | +0.013 (0.26, 1/3) | -0.052 (-1.40) | no | no |
| 3.4a Prior day's bar agrees | 296 / 270 / 298 | +0.004 | +0.098 | -0.093 (-1.84, 0/3) | -0.096 (-2.59) | no | no |
| 3.4b Prior day's bar type: 1, 2D against, 2D with (chosen on P1 and P2) | 399 / 369 / 388 | +0.030 | +0.096 | -0.066 (-1.36, 1/3) | -0.076 (-2.32) | no | no |
| 3.5 Stop width: wide only (chosen on P1 and P2; cuts 0.296 and 0.438 ATR) | 276 / 333 / 360 | +0.006 | +0.109 | -0.103 (-2.26, 0/3); in ATR -0.023 (-1.16) | -0.103 (-2.50) | no | no |
| 3.6 First five minutes' relative volume: skip low (chosen on P1 and P2) | 619 / 593 / 598 | +0.057 | +0.102 | -0.045 (-0.74, 1/3) | -0.038 (-1.66) | no | no |

- Drop IWM: the kept trades earn the baseline's R per day on two thirds of the trades. IWM's 846 test
  trades sum to about zero.
- Stop width: on 2017 to 2020 the wide third looked best, so "wide only" was the frozen form. On the
  test blocks the wide third is the worst (+0.006) and the narrow third the best (+0.144, no verdict).
  A form that flips between halves of the data is the signature of noise, and neither direction is
  adopted.
- Side: CALL +0.074, PUT +0.061 on the test blocks. No difference.
- Prior day's bar: trading with the prior day's direction is worse, not better, in every block.

## Step 4: two-factor combinations (Rule K)

Survivors of step 3: 3.1 alone. There is no pair of survivors, so the audit's step has no row.

| Variant | Kept P3 / P4 / P5 | Kept R per trade | Dropped R per trade | Difference (Welch z, blocks) | Rule | Holm |
|---|---|---|---|---|---|---|
| 4.F Pair with the highest Welch z on P1 and P2: drop IWM with the prior day's bar type (added beyond the audit's list; walk-forward thresholds) | 264 / 255 / 310 | +0.069 | +0.060 | +0.009 (0.18, 2/3) | no | no |

All fifteen pairs are in `results.md` with no verdict. The two highest are drop IWM with side
(+0.103, z 1.95) and drop IWM with the gap (+0.097, z 1.92): both are the IWM effect with a third to a
half of the trades removed, and neither is larger than dropping IWM alone (+0.114).

## Defect (c): the monitor's with-stop window

3,269 of 3,431 stored alerts scored, 2026-05-01 to 2026-12-07. Stored move per alert -0.070 R.

| Window | Alerts stopped first | Share | R with the stop, per alert | Per date (SE) |
|---|---|---|---|---|
| Old: the bar holding the alert through the bar holding the exit | 1,569 | 48.0% | -0.004 | -0.083 (0.773) |
| New: bars wholly after the alert and wholly before the stored exit | 1,553 | 47.5% | -0.003 | -0.068 (0.772) |

16 alerts counted as stopped only because of price inside the alert's own minute before it fired or
inside the exit's minute after it. 4 alerts have no whole bar between alert and exit. The old window's
figures equal the first round's to the last digit. The first round's reading stands: the monitor's
alerts are about flat in R with or without the stop. One-minute bars cannot see inside the alert's
minute or the exit's minute; that part of each trade is not checked by either window.

## What this round does and does not settle

- It settles that none of these exits, entries, filters or pairs is distinguishable from production's
  rule on 2021 to 2026 under rules that were frozen first.
- It does not show the filters are useless. Rule K was flagged at every kept share: a +0.05 R per trade
  filter would be missed four times in five.
- Drop IWM is a candidate for the second time on the same blocks. The forward table has printed SPY and
  QQQ against IWM since 2026-12-13 (16 sessions to 2026-12-11: SPY and QQQ 14 trades, -0.95 R; IWM 12
  trades, -1.67 R under the ratchet), which is far too little to read.

## Where this departs from the frozen text, and other disclosures

- The frozen text calls the no-verdict grid "seven exits (baseline included)". There are eight: the
  baseline and the seven variants. All eight are printed.
- Step 2 goes through `trades.run_side`, whose brief ladder refuses a side with no target. To keep the
  frozen line "a trade with no target beyond the fill is held under its stop", the step 2 runs let
  that ladder be empty. Family T still needs the side to have a brief plan (a trigger and at least one
  target in the map); a side without one is no trade, as in production.
- Holm uses each row's own statistic. For a changed stop that is the R statistic; the ATR test is a
  second condition on the rule, not a second Holm entry.
- The baseline ledger lists 888 rows for sessions the export has no bars for; none traded. The parity
  check compares the other 14,088 rows: the same 3,609 trade, ratchet R equal to 1e-12, and the spike's
  walk returns production's ratchet, hold and T1-or-loss R on every trade.
- One Strat trade was checked by hand against the bars (SPY 2026-06-02 CALL, 5 minute 2-1-2: 2U bar,
  inside bar with high 758.35, break at 10:20, fill 758.35, stop 756.40, T1 760.28).
- The prior day's bar labels are production's, taken from the first round's export. The stored alerts
  are the first round's read-only export of 2026-12-13.
- The cluster's forward score uses the production bar export as of 2026-12-13 (sessions to 2026-12-11).
- The repository's `.gitignore` ignores every folder named `data/`. The audit asked for the ledgers under
  `data/`, so the seven files and `SHA256SUMS` were added with `git add -f` (3.3 MB, this branch only).
- Results for close relatives of most rows were already known from the 05:40Z round on the same test
  blocks (listed in `prereg.md`). Nothing here is a fresh look at unseen data.

## Recompute

```
cd docs/superpowers/spikes/2026-12-13-next-round
sha256sum -c data/SHA256SUMS
python3 evaluate3.py --data data --out results
```

`sim3.py` rebuilds `data/` from the bar export, the maps, the baseline ledger, the first round's
outputs, the alerts export and a `forward.sh` work folder (command in `prereg.md`).
