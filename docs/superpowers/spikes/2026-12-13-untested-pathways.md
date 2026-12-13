# Untested pathways: eight experiments under frozen rules (2026-12-13)

SPIKE under FEAT-STRAT-001. Analysis only; no production change, no job run, no row written. The pass
rules were committed before any run (`2026-12-13-untested-pathways/prereg.md`, commit `0e04917d6`) and
were not changed afterwards. Scripts and result files are in `2026-12-13-untested-pathways/`.

**Outcome in one line: 34 trade-selection variants were tested against production's rules, plus one
alert filter, and none is kept; the live monitor's stored alerts are not proven valuable in R.** "Rejected" means the variant did
not beat production's baseline under the frozen rule, not that it loses money.

## Inputs and checks

- Unadjusted one-minute bars: the `market_data_intraday` export of 2026-12-08; maps from the repository's
  maps command; sessions 2017-01-03 to 2026-12-07. R is stock movement in stop distances, ratchet exit,
  no costs.
- Baseline: production's rules (brief trigger, confirmed five-minute close, day-type filter, structural
  stop, brief targets, clean bars), 3,609 trades.
- Equal periods: five blocks of 499 session dates. P1 2017-01-04 to 2018-12-27, P2 to 2020-12-18,
  P3 to 2022-12-13, P4 to 2024-12-09, P5 to 2026-12-07. Thresholds were fitted on P1 and P2 only; P3,
  P4 and P5 decide.
- The spike's loop, run with production's choices, reproduces the baseline ledger: 14,088 of 14,088
  compared rows equal on traded, entry status and ratchet R. The interval runner at five bars reproduces
  all 14,976 rows.
- The recomputed continuity agrees with the brief's stored `ftfc_direction` on 99.6% of the 534 stored
  symbol-days from 2026-02-18 (daily label 99.6%, weekly 99.3%, monthly 100%).

## Baseline by block

| | P1 | P2 | P3 | P4 | P5 |
|---|---|---|---|---|---|
| Trades | 576 | 659 | 814 | 760 | 800 |
| R per day | +0.057 | +0.041 | +0.082 | +0.109 | +0.132 |
| R per trade | +0.049 | +0.031 | +0.050 | +0.071 | +0.082 |
| T1 reach | 38% | 34% | 33% | 36% | 34% |

## The pass rule (frozen)

Kept only if, in each of P3, P4 and P5, R per day is above the baseline's and R per trade is at or above
it; the per-date difference over the 1,497 test dates is at least 2.58 standard errors above zero; and
there are at least 100 trades in each test block. The full table of all 34 variants, with every block,
is `2026-12-13-untested-pathways/results/results.md`.

## Results by experiment

"Per-date difference" is the variant's summed R on a date minus the baseline's, averaged over the test
dates, with the size it needed in brackets.

**1. Timeframe continuity as an entry filter. Rejected (0 of 4).** Aligned with the brief's direction
-0.105 (+0.097 needed); not against it -0.075 (+0.079); all three labels agree -0.116 (13, 32 and 42
trades); price against every period open -0.109. Every form earns less per trade than the baseline in
every test block (aligned: +0.012 / +0.021 / -0.019 against +0.050 / +0.071 /
+0.082). Continuity does not pick the better side of the brief's levels.

**2. The 09:30 to 10:00 window. Rejected (0 of 4).** The first half hour covers a median 0.33 to 0.37
ATR, 44 to 46% of the day's range, and sets the day's high or low on 59 to 63% of symbol-sessions. The
rest of the day moves the same way as the first half hour 51 to 55% of the time, close to a coin flip. A
brief trigger is first touched inside the window on 39 to 49% of sides. Enter by 10:00 only -0.012
(+0.043); later entries only with the first half hour -0.013; wait for 10:00 -0.040, which lifts T1
reach to 39 / 42 / 41% but earns less per day in every test block; wait and trade with the first half hour
-0.059 (reach 41 / 42 / 43%). Earlier result (record section 8, wider trade set): the 09:35 entry was
the best bucket. On production's trades by equal block the 09:35 fills reach 42 / 36 / 34 / 36 / 36%
with +0.21 / +0.02 / +0.02 / +0.05 / +0.13 R per trade: not consistently the best bucket.

**3. Opening range breakout as its own entry. Rejected (0 of 4).** 15 minutes with the brief's targets
+0.011 (+0.135 needed; above the baseline in P3, below in P4 and P5); 15 minutes with range-height
targets -0.024 (T1 reach 57 / 54 / 56%, R per trade +0.078 / +0.019 / +0.013); 30 minutes with the
brief's targets +0.011; 30 minutes with range-height targets -0.019. Earlier result (E9): the opening
range as a level continued 45% of the time at -0.01 R per leg. A near first target is reached more often
and earns less.

**4. Opening gap as a filter. Rejected (0 of 5).** Cut points from P1 and P2: 0.156 and 0.362 ATR. Skip
flat opens -0.006 (+0.070); large gaps only -0.079; flat opens only -0.101; with the gap -0.032 (R per
trade above the baseline in every test block, +0.139 / +0.091 / +0.094, but too few trades to earn more
per day); against the gap -0.082 (reach 45 / 42 / 33%). Earlier result (record section 8): flat opens no
rule; against a gap, reach yes and money no. Both hold under production's rules.

**5. Volatility regime as a filter. Rejected (0 of 12).** ATR percent terciles per symbol, prior VIX
close terciles (12.65 and 18.05), and ATR(5) against ATR(14). The closest is skipping the low ATR
tercile, +0.003 (+0.014 needed). The low VIX tercile of 2017 to 2020 barely occurs afterwards (0, 49 and
0 trades in the test blocks), so a VIX rule fitted on the early years has almost nothing to act on.
Earlier result (record section 9): the ATR regime added nothing to T1 distance.

**6. Confirmation interval. Rejected (0 of 5).** One-minute groups +0.023 (+0.049 needed; above the
baseline in P3 and P5, below in P4); two -0.007; three -0.015; ten -0.015; fifteen -0.024. Longer groups
trade less and reach T1 more often (30% at one minute, 38 to 40% at fifteen) without earning more. The
one-minute form is the nearest miss of the 34 and is not consistent across blocks.

**7. Economic calendar and catalyst proximity. Rejected (7a); the study-wide form cannot be tested.**
On the stored live alerts, skipping those in a catalyst window gives -0.33 R per day (+1.15 needed).
The stored data points the other way: alerts tagged `during` and `post` averaged +0.37 and +0.27 R, and
`quiet` alerts -0.125 (standard error 0.033). The `economic_events` table has no row for 2023, an
`FOMC` row on every calendar day of 2024 and 2025, and CPI, NFP and PCE for 2024 and 2025 only, so a
day filter over 2017 to 2026 is not evaluable. Descriptive only: on the table's `FOMC` dates of 2017 to
2022 the baseline's 138 trades reached T1 27% of the time at -0.29 R per trade (standard error 0.086)
against 35% and +0.068 (0.028) on the other days; on its CPI, NFP and PCE dates of 2024 and 2025, 121
trades at +0.106 (0.097) against +0.064 (0.047). The FOMC gap is a lead, not a result: it was seen after
the rules were frozen and the years it covers are mostly fitting years.

**8. The live signal monitor in R. Not proven.** 3,269 of 3,431 stored live alerts scored (102 fired
before 09:31, 60 are after the bar export). The stop is the study's five-minute stop at the alert, which
is the 0.10 ATR floor for the median alert. R as stored: -0.070 per alert (standard error 0.028), 49%
positive. Per date: -1.51 R (1.22) against the +3.15 needed, and -3.89, -1.51 and +1.10 in three equal
blocks of 50 dates. With the stop applied: -0.004 per alert (0.021). Time stops are 81% of alerts at
-0.51 R; target hits 16% at +2.09 R. By month: May -0.10, June -0.30, July -0.17, August +0.14,
September -0.16, October +0.08, November -0.09, December (to the 7th) +0.86. The study baseline on the
same dates: 239 trades, +0.103 R per trade (0.082), +0.16 R per date (0.18). Alerts within 0.10 ATR of a
map level average -0.124 R against -0.139 beyond 0.25 ATR (difference +0.015, +0.183 needed): "near a
level is better" is not kept. By `level_state` (stored from August): fresh +0.03 (0.09), triggered
+0.09 (0.11), post T1 +0.02 (0.20), none distinguishable from zero.

## Closing table

| Experiment | Pass rule | Result | Kept or rejected |
|---|---|---|---|
| 1. Timeframe continuity as an entry filter | Rule A: beats the baseline on R per day and R per trade in P3, P4 and P5, per-date difference at least 2.58 SE, 100 trades a block | 0 of 4 variants pass; best -0.075 R per day against +0.079 needed | Rejected |
| 2. The 09:30 to 10:00 window | Rule A | 0 of 4 pass; waiting for 10:00 lifts T1 reach to about 41% and earns less per day | Rejected |
| 3. Opening range breakout, 15 and 30 minutes | Rule A | 0 of 4 pass; best +0.011 against +0.135 needed; range targets reach 54 to 57% at +0.01 to +0.08 R per trade | Rejected |
| 4. Opening gap as a filter | Rule A | 0 of 5 pass; best -0.006 against +0.070 needed | Rejected |
| 5. ATR and VIX regime as a filter | Rule A | 0 of 12 pass; best +0.003 against +0.014 needed | Rejected |
| 6. Confirmation interval of 1, 2, 3, 10, 15 minutes | Rule A | 0 of 5 pass; one minute +0.023 against +0.049 needed, below the baseline in P4 | Rejected |
| 7. Calendar and catalyst proximity | 7a: skipping catalyst-window alerts improves per-date R in three equal blocks and by 2.58 SE | -0.33 R per day against +1.15 needed; study-wide day filter not evaluable from the stored calendar | Rejected |
| 8. Live monitor in R | Rule M: per-date R at least 2.58 SE above zero and positive in three equal blocks | -1.51 R per date (SE 1.22); blocks -3.89, -1.51, +1.10 | Not proven (rejected) |

## Why these had not been tested

The study was scoped to what the brief's own levels do (trigger, stop, targets, exits). Gap, volatility
and entry time were screened only as features of T1 distance, the opening range only as a level, the
monitor comparison was waiting on replayable exits, and continuity, VIX, the calendar and other
confirmation intervals were never put on the experiment list.

## Limits

- Experiment 8 scores stored alerts with a stop the monitor does not use; a replay through the new exit
  path needs the deploy that has not been approved. The alert's own minute bar is included in the stop
  check, so a touch seconds before the alert can count. 317 alerts fired with fewer than five completed
  session bars and use the bars there were. The earliest alert date (2026-05-01, 342 alerts) falls
  outside the three equal blocks and inside the overall figures.
- Thirty-four variants and one alert filter were run. Under the frozen bar none passes, so there is no chance pass to
  discount; the near misses (one-minute confirmation, the 15-minute opening range in P3) are not
  evidence.
- The calendar table's gaps are a data defect worth fixing before any calendar rule is tested.
