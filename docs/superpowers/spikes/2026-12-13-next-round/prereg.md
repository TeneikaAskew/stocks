# Next intraday round: rules frozen before any run

**Written:** 2026-12-13, before any command of this round was run.
**Asked for by:** the stocks channel's audit of the 2026-12-13 rounds, sent on the owner's instruction
(note of 2026-12-13 05:58Z). It replaces the 05:40Z note.
**Kind:** SPIKE. Analysis only. No production change, no deploy, no merge, no pull request. Nothing in
`lib/` or `scripts/` is edited: every change of behaviour below lives in this folder.

## What had already been seen when this was written

The 05:40Z note was run to the end before this one arrived
(`docs/superpowers/spikes/2026-12-13-fairer-yardstick.md`, commit `b2de3a1ba`). So results on the same
test blocks P3 to P5 are already known for close relatives of most variants here:

- hold to the close, half off at T1, ATR trails at 0.25 to 1.00 ATR, the five-minute close back through
  the trigger and the 12:00 exit (both only before T1 there), the five-minute-floored stop, fixed ATR
  stops: none passed; hold and the 1.00 ATR trail were positive and small.
- Strat entries filled at the next bar's open with 5/15/60 minute continuity: none passed. The
  per-pattern split was printed without a verdict (5 minute 2-1-2 at the trigger: 647 test trades at
  +0.151 R per trade). That split is judged here, so its test-block figure is not unseen.
- drop IWM passed at 1.96 SE and failed Holm; with the gap, the prior day's bar, stop width and volume
  filters did not pass.
- the prior-month 50% cluster passed at 1.96 SE on history and failed Holm; it was found on all ten
  years on 2026-11-29.

Nothing below was tuned to those results: the lists are the audit's, and where the audit's wording
leaves a choice it is made here in words before the run. A pass in this round is still a second look
at the same test blocks, and the summary will say so.

## Data

- One-minute bars: the unadjusted `market_data_intraday` export of 2026-12-08, SPY, QQQ, IWM.
- Maps: `python -m scripts.analysis.level_study.maps` on that export, 09:25 cutoff.
- Sessions 2017-01-03 to 2026-12-07. Touch columns `touch-extremes-v1`.
- R is the stock's movement in stop distances. No costs, fees or slippage anywhere.
- Blocks: the decision set's session dates less the earliest, five blocks of 499:
  P1 2017-01-04 to 2018-12-27, P2 to 2020-12-18, P3 to 2022-12-13, P4 to 2024-12-09, P5 to 2026-12-07.
  Anything fitted is fitted on P1 and P2. Every verdict is read on P3, P4 and P5 (1,497 dates).

## Baseline, and audit defect (a)

Production's choice: `confirmed-close-v1` entry, `day-type-v1` filter, `structural-v1` stop, the
brief's ladder, `ratchet-v1` exit. Its ledger (14,976 rows, 3,609 traded) is committed under `data/`.

Defect (a): the bar walk counts a target at or behind the fill as reached on the fill bar, which moves
the stop to the fill at once (`lib/playbook_rules.py` `_walk`; the ladder is handed over unfiltered at
`scripts/analysis/level_study/trades.py` `_after_entry`). The fix is made here, not in `lib/`: the
ladder of every trade in this round is the brief's targets for the side that lie strictly beyond the
fill, in the brief's order. A trade with no target beyond the fill is held under its stop.

- **Fixed baseline**: production's entries, fills and stops, that ladder, the ratchet. Every comparison
  in this round is against the fixed baseline, with the same ladder on both sides.
- The production-ladder baseline is printed beside it with the number of trades whose R changes. The
  spike's walk must return production's ratchet R to 1e-9 on the unfiltered ladder, or the run stops.

## Audit defect (b)

Every table carries R per day in ATR (each trade's R times its risk in ATR, summed per date). A variant
whose stop is not production's passes its rule only if the rule also passes in ATR.

## Rules

Dates are the unit for P and N. SE of a per-date series is its standard deviation over the square root
of the number of dates. p values are one-sided normal.

**Rule P (exits and stops on the baseline's own trades).** Per-date paired difference (variant less
fixed baseline) over the 1,497 test dates at least 1.96 SE above zero, and above zero in at least 2 of
the 3 test blocks. For a changed stop the same must hold for the difference in ATR.

**Rule K (filters).** R per trade of the kept trades less that of the dropped trades on the test
blocks at least 1.96 SE above zero, SE by Welch (unequal variances, trades as the unit); kept above
dropped in at least 2 of the 3 test blocks; at least 100 kept trades in each test block, else NOT
EVALUABLE. The stop-width filter must also pass the same test on R times risk in ATR.

**Rule N (new entries).** Rule A of the first round as frozen there, plus one line:
1. R per day above the baseline's in each of P3, P4, P5;
2. R per trade at or above the baseline's in each;
3. the per-date difference (variant less baseline) at least 2.58 SE above zero over the test dates;
4. at least 100 trades in each test block, else NOT EVALUABLE;
5. new: R per day in ATR above the baseline's in each of P3, P4, P5.

**Holm.** One family: every evaluable verdict row of steps 1 to 4. Step-down at 5% on the one-sided p
of each row's own statistic (P: the per-date paired z; K: the Welch z; N: the per-date difference z).
Rows printed "no verdict" are not in the family.

**Columns.** Each rule is reported under both yardsticks: R per day and R per trade. The rule's own
statistic decides; the other is printed beside it.

## Step 0: power

Before the runs, from the baseline ledger alone; again after the runs for each variant. 500 draws,
seed 20261213. A rule that detects under 70% is flagged.

**Rule P, +0.03 R.** A variant is its per-trade paired differences from the baseline. They are centred
(their test-block mean is subtracted from every trade, so the true effect is zero), then the effect is
added. The audit's "+0.03 R" does not say per trade or per day, so both are run: +0.03 R on every
trade, and +0.03 R on every date. Each draw resamples the dates of each test block with replacement
and applies Rule P. Before the runs the two templates are the ledger's own other exits: hold less
ratchet, and T1-or-loss less ratchet. After the runs, each step 1 variant is its own template.

**Rule K, +0.05 R.** Each draw shuffles which test trades are "kept" within each test block (so the
labels carry no real effect), adds +0.05 R to every kept trade and applies Rule K. Before the runs:
kept shares of one third, one half and two thirds. After the runs: each step 3 filter's own kept count
per block.

Both are reported twice: detection by the rule alone, and by the rule plus the strictest Holm step
(p at or under 0.05 over the family's size). The effect each rule detects 70% of the time is printed
beside it.

## Step 1: exits and stops (Rule P)

On the fixed baseline's own trades, same fill. One row each:

| Id | Variant |
|---|---|
| 1.1 | Hold to the close under the first stop |
| 1.2 | Partial at T1 plus runner: half out at T1, half under the ratchet |
| 1.3 | Partial at T1 plus runner: half out at T1, half held to the close with the stop at the fill once T1 is touched |
| 1.4 | ATR trail 0.5: the stop trails the best touch since the fill by 0.5 ATR, never back, held to the close |
| 1.5 | ATR trail 1.0 |
| 1.6 | Ratchet, and out at the next bar's open after any five-minute group (production's groups: bars 1 to 5, 6 to 10, ...) that closes at or back through the trigger |
| 1.7 | Ratchet, and out at the open of the 12:00 ET bar if still in the trade |
| 1.8 | Stop: `five-minute-floored-v1`, ratchet |
| 1.9 | Stop: 0.25 ATR from the fill, ratchet |

"Ratchet" and "structural" in the audit's list are the baseline itself. The audit's "partial at T1 plus
runner" has two common readings, so both run (1.2, 1.3). 1.6 and 1.7 apply at any time in the trade
(the earlier round applied them only before T1). 1.8 and 1.9 change the stop: Rule P must hold in R
and in ATR.

No verdict: the full grid of the seven exits (baseline included) by the three stops, R per trade,
R per day and R per day in ATR on the test blocks.

## Step 2: entries (Rule N)

Strat bars are built from the session's clean one-minute bars on the session clock from 09:30, at 5,
15 and 60 minutes, and classed by `lib.strat.StratClassifier.classify_candle`.

- **Patterns.** 2-1-2: an inside bar after a 2U or 2D, broken either way. 3-1-2: an inside bar after a
  3, broken either way. 2-2 reversal: a 2D bar broken upward or a 2U bar broken downward. The setup bar
  is the bar that is broken; the break must come inside the next bar.
- **Entry on the break.** The fill is the setup bar's extreme, on the first one-minute bar whose touch
  goes beyond it, or that bar's open if it opens beyond it. A one-minute bar that breaks both extremes
  is skipped. Last fill 15:00 ET. One entry per side, symbol and day: the first that qualifies.
- **Continuity (15/60).** With it, the fill must be above (CALL) or below (PUT) the open of both the
  15 minute and the 60 minute bar then in progress.
- **At the brief's levels.** Two families, because the wording allows both:
  - **L**: the setup bar's range, widened by 0.10 ATR, contains any price printed in the brief (either
    side's trigger, stop or targets). Stop: the setup bar's far extreme through the floor of
    `five-minute-floored-v1`. Targets: the brief's prices strictly beyond the fill, nearest first, up
    to three. No day-type filter. Ratchet.
  - **T**: the range contains the side's own trigger. The brief's plan for that side: structural stop,
    the side's targets strictly beyond the fill, `day-type-v1` filter, ratchet.
- **Rows.** Family (L, T) by timeframe (5, 15, 60) by continuity (without, with) by pattern (2-1-2,
  3-1-2, 2-2, any of the three): 48 rows. Each is a replacement for the baseline's entry and is
  compared with the fixed baseline under Rule N.

**Prior-month 50% cluster, scored forward.** The repo's `clusters` command on the newest production
export, sessions from 2026-11-19, morning entries (before 11:00 ET) of kind "PM50 cluster", touch fill
and next-open fill. Every entry is listed with its R and its R in ATR. It cannot reach 100 trades a
block, so it is printed as a forward score with no verdict.

## Step 3: filters (Rule K)

On the fixed baseline's trades. Every feature is known before the fill.

| Id | Kept |
|---|---|
| 3.1 | SPY and QQQ (drop IWM) |
| 3.2 | With the gap: the side matches the sign of the 09:30 open less the prior close |
| 3.3 | Side: the side (CALL or PUT) with the higher R per trade on P1 and P2 |
| 3.4a | Prior day's bar agrees: CALL after a 2U day, PUT after a 2D day |
| 3.4b | Prior day's bar type: the classes (1, 3, 2U with, 2U against, 2D with, 2D against the side) whose R per trade on P1 and P2 is above the baseline's there |
| 3.5 | Stop width terciles (cuts on P1 and P2 risk in ATR): the form with the highest Welch z on P1 and P2 among narrow only, middle only, wide only, skip narrow, skip wide |
| 3.6 | First five minutes' relative volume (09:30 to 09:35 volume over its mean on the prior 20 sessions, at least 10): terciles on P1 and P2, the form chosen the same way among low only, middle only, high only, skip low, skip high |

No verdict: every form of 3.5 and 3.6, and every class of 3.4b, on the test blocks.

## Step 4: two-factor combinations (Rule K)

- **Survivors**: the step 3 rows that pass Rule K before Holm. Each pair of survivors is a filter that
  keeps a trade only if both keep it. Thresholds are fitted walk-forward: for test block Pk every
  fitted part of both factors (tercile cuts, the chosen form, the kept classes, the kept side) is
  refitted on the blocks before Pk. Judged by Rule K. The pair was picked with the test blocks in
  view, so a pass is printed as a candidate and the summary says so.
- With fewer than two survivors there is no pair to run, and the table says so.
- Added beyond the audit's list, so the step is not empty by construction: the one pair of 3.1, 3.2,
  3.3, 3.4b, 3.5, 3.6 with the highest Welch z on P1 and P2, judged by Rule K with walk-forward
  thresholds. And, no verdict, all fifteen pairs on the test blocks.

## Audit defect (c): the monitor's with-stop check

The stored live alerts are scored as in the first round (no fire decision is simulated; the stop is
`five-minute-floored-v1` at the alert). The check for whether that stop is touched before the stored
exit used the one-minute bar holding the alert through the bar holding the exit. Here it uses only
bars that lie wholly inside the trade: from the first bar that opens at or after the alert's timestamp
through the last bar that closes at or before the stored exit's timestamp. Both windows are printed:
alerts stopped first, R with the stop, and the move in ATR. No verdict.

## Output

One table per step: variant, trades in P3 / P4 / P5, R per trade, R per day, R per day in ATR, the
test statistic, rule passed, Holm passed. A plain-words summary. The note is
`docs/superpowers/spikes/2026-12-13-next-round.md`.

## Data committed for the audit

Under `data/`, gzipped, with `SHA256SUMS`: the production baseline ledger; one row per baseline trade
with every step 1 variant, the fixed baseline and the step 3 features; every trade of every step 2
run; the cluster's forward entries; the scored alerts. `evaluate3.py` reads only `data/`, so the
tables can be recomputed from the commit without the bar export.

## Commands

```
python3 docs/superpowers/spikes/2026-12-13-next-round/sim3.py --maps <maps dir> --bars-dir <bars dir> \
    --baseline <baseline trades.csv> --round-one <first round out dir> --alerts <signal_alerts_live.csv> \
    --forward <forward.sh work dir> --data docs/superpowers/spikes/2026-12-13-next-round/data
python3 docs/superpowers/spikes/2026-12-13-next-round/evaluate3.py \
    --data docs/superpowers/spikes/2026-12-13-next-round/data \
    --out docs/superpowers/spikes/2026-12-13-next-round/results
```
