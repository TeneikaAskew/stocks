# T1 reach: which variants hit more often, and what a take-the-hit plan earns

**Written:** 2026-12-13, before any command of this study was run.
**Asked for by:** the owner, through another chat (note of 2026-12-13 13:51Z): explore the variants
that reached T1 more often than production's about 36%, as possible opportunities even where R is lower.
**Kind:** SPIKE. Analysis only. Nothing in production, `lib/` or `scripts/` changes. No pull request.

## What had already been seen

Every variant below except one was run in an earlier round, and its T1 reach and ratchet R on these
same blocks are known: opening range breakout 54 to 57%, waiting for 10:00 about 41%, nearest-level
triggers 80 to 85% to their first rung, Strat entries at any brief level 45 to 51%. What has not been
computed for any of them is the outcome of exiting at T1 or T2 as the plan (except T1-or-loss for the
runs of the first round), the reach on one common definition, and a test of the reach itself. Nothing
is fitted here: no parameter is chosen from the data.

## Data

Unadjusted one-minute bars, the `market_data_intraday` export of 2026-12-08, SPY, QQQ, IWM; maps from
the repo's maps command at the 09:25 cutoff; sessions 2017-01-03 to 2026-12-07; touch columns
`touch-extremes-v1`. R is the stock's movement in stop distances. No costs. Blocks as before: five of
499 dates; verdicts on P3, P4, P5 (1,497 dates); P1 and P2 are printed beside them.

## The variants (every one with a trade list)

Each row of each list is one trade a rule already took: its fill, its stop and its targets are read
from the list. Only the exits below are recomputed, from the same bars.

| Group | Variants | Source |
|---|---|---|
| Production | confirmed five-minute close, day-type filter, structural stop, brief ladder | baseline ledger |
| Stops | five-minute floored; 0.15, 0.25, 0.50, 0.75, 1.00 ATR from the fill (same entries) | second and third rounds |
| Triggers | nearest any level, nearest any at least a floor away, nearest structural (full ladder), under both stops | record E3, reruns of 2026-12-12 |
| Ladders | full, nearest first, brief plus guides, brief plus midpoints, builder unspaced | record E13, reruns |
| Re-entry | after a stop, under both stops (both attempts) | record E8, reruns |
| Entry scope | opened-through sessions entered; ATR guides on blank cards | 2026-12-08 experiments |
| Opening range | 15 and 30 minute range, brief targets and range-multiple targets | first round, 3 |
| Wait | no entry before 10:00 | first round, 2 |
| Confirmation bar | 1, 2, 3, 10, 15 minute closes | first round, 6 |
| Strat, next-open fill | at the trigger and at any brief level, 5/15/60 minutes, with and without 5/15/60 continuity | second round, D |
| Strat, on the break | families L and T, 5/15/60 minutes, with and without 15/60 continuity, by pattern | third round, step 2 |
| Close past the next level | record E12, rebuilt here (below) | record E12 |
| Subsets of production's trades | by symbol, gap direction, side, prior day's bar, stop-width tercile, opening-volume tercile, and the distance to T1 (under 0.30, 0.30 to 0.60, over 0.60 ATR, from the trigger and from the fill) | rounds two and three, record section 8 |
| First-round filters | continuity, gap, ATR and VIX regime (21 variants) | first round's stored results: reach and T1-or-loss only |
| Prior-month 50% cluster | morning entries, both fills, with the cluster's own target and stop | record E14, second round C |

**E12 rebuilt.** The record's E12 ("confirm the five-minute close beyond the first level past the
trigger") left no saved definition. Here: the side's trigger is replaced by the nearest price of the
map's level set strictly beyond the brief's trigger in the trade's direction; everything else is
production's (`confirmed-close-v1` on that price, `day-type-v1`, structural stop, the brief's targets).
A side whose map has no level set, or no level beyond the trigger, is no trade. The record's figures
(2,525 trades, 46% reach) are the check on whether this is the same rule.

## Definitions

- **Ladder.** The list's targets that lie strictly beyond the fill, in order. T1 and T2 are its first
  two rungs. A trade with no target beyond the fill has nothing to reach and is held under its stop.
- **T1 reach** (the record's count): T1 is touched on or before the bar that touches the first stop.
- **T1 banked**: T1 is touched on a bar strictly before the bar that touches the first stop (a bar
  that touches both counts the stop first, production's tie rule). This is what a hit plan collects.
- **Plans** (a stop exit is at the stop, or the bar's open if it opens beyond it; otherwise the close):
  - **H1**: out at T1, else the first stop, else the close.
  - **H2**: out at T2 (at T1 when the ladder has one rung), else the first stop, else the close.
  - **H2b**: as H2, with the stop moved to the fill once T1 is touched.
  - **H12**: half out at T1, half by H2b.
- The spike's plan arithmetic must return the list's own T1-or-loss R wherever the ladder is unchanged,
  and must equal the verified bar walk of the second round on a random sample, or the run stops.

## Rules, frozen

Dates are the unit. A rate or an R per trade is a ratio of per-date sums; its standard error is by
date (the linearised ratio), as in the second round.

**Rule H (a higher hit rate that is real and stable).** At least 100 trades in each test block, else
NOT EVALUABLE; T1 reach above production's in each of P3, P4, P5; and the pooled test difference in
reach at least 1.96 SE above zero.

**Rule T (a take-the-hit plan that holds).** For a variant and a plan: R per trade above zero in each
of P3, P4, P5 ("positive in every test block"), and the pooled test R per trade at least 1.96 SE above
zero. Holm at 5% over every evaluable variant-and-plan row is printed beside it. Subsets and the
first-round filters are printed without a Rule T verdict when they have under 100 trades a block.

**What "it costs" means.** For every variant: trades per day, R per trade and R per day under its own
exit and under each plan, beside production's ratchet (the money baseline) and production's own H1.
A plan is called better than production only if its R per day is above production's ratchet R per day
in each test block; otherwise the table states the gap.

## Output

1. Every variant ranked by test-block T1 reach: source, trades per day, reach pooled and by block
   (P1 to P5), T1 banked, reward at T1 in R (median), risk in ATR, R per trade and R per day under its
   own exit, Rule H.
2. The variants that reach more often than production in every test block, under H1, H2, H2b, H12:
   R per trade by block, pooled with z, R per day, positive in every test block, Rule T, Holm.
3. Plain words: where a higher hit rate is real and stable, and what it costs in R and trade count.

Trade lists with the plan outcomes are committed gzipped with `SHA256SUMS` under `ledgers/`; the
evaluator reads only that folder. Note: `docs/superpowers/spikes/2026-12-13-t1-reach.md`.
