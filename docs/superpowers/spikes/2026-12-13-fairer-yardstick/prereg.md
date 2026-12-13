# A fairer yardstick: rules frozen before any run (2026-12-13, round two)

SPIKE under FEAT-STRAT-001. Analysis only: nothing here changes production, no job is run, no row is
written. This file is committed and pushed before any variant below is computed. The results note
(`../2026-12-13-fairer-yardstick.md`) is written after and may not change a rule in this file.

No costs, fees or slippage anywhere: R is price movement on the chart in stop distances.

## Why a second round

Round one (`../2026-12-13-untested-pathways.md`) rejected all 34 variants under its rule A. An
independent audit found the arithmetic honest and the yardstick weak in four ways. Each is answered here:

| Audit finding | What this round does |
|---|---|
| Rule A (2.58 standard errors, every block) catches a true +0.10 R per trade only 43% of the time | 1.96 standard errors, better in 2 of 3 test blocks, and exits and stops are compared on the same trades, which removes most of the noise |
| Filters were judged by what they did to the day total, so a filter whose kept trades were better per trade in every block still failed | Filters are judged kept trades against dropped trades, R per trade |
| ORB and the monitor used a different stop with no check in ATR units | Every variant that changes the stop must also win in ATR units |
| Two variants had 0 to 49 test trades | A variant with under 100 test trades gets no verdict |

Lowering the bar and running about forty tests raises the chance of keeping something by luck, so the
round applies the Holm correction across all its judged tests.

## What had been seen when this was frozen

- Everything in round one's results: the baseline by block, all 34 variants, and the descriptive tables.
  In particular: "with the gap" (4d) beat the baseline per trade in every test block; the baseline's R per
  trade by block is +0.049, +0.031, +0.050, +0.071, +0.082 (P1 to P5).
- The research record's E11 (rules aimed at the losses), E13 (ladders) and E14 (the prior-month 50%
  cluster), and the experiments note's E-C. Those were measured on other trade sets and period cuts.
- The baseline ledger carries hold and T1-or-loss columns beside the ratchet's, and the record of
  2026-11-29 compared those exits on a wider trade set. No paired difference on these trades or blocks
  had been computed.
- No variant below had been computed under these rules.

## Inputs (the same as round one)

| Input | Source | Range |
|---|---|---|
| One-minute bars, unadjusted, with volume | `market_data_intraday` export of 2026-12-08 | 2015-01 to 2026-12-07 |
| 09:25 maps | `scripts.analysis.level_study.maps` over that export (14,976 side rows) | sessions 2017-01-03 to 2026-12-07 |
| Baseline ledger | `scripts.analysis.level_study.trades` on main: confirmed-close-v1, day-type-v1, structural-v1, brief-v1, touch-extremes-v1, first attempts (3,609 trades) | same |
| Prior day's bar type | round one's `ftfc.py` output: `label_1d` from production's `lib.strat.compute_strat_status`, the day's own bar excluded | same |
| Day features | round one's `features-<S>.csv` (open, prior close, ATR) | same |

## Shared definitions

- **Baseline, R, clean bars, one attempt per side:** as round one. The headline R is the ratchet exit.
- **Blocks.** Round one's five equal blocks of 499 session dates, P1 to P5. P1 and P2 are the fitting
  blocks; P3, P4 and P5 are the test blocks (1,497 dates). Every threshold and every choice among
  parameter values is made on P1 and P2 only, by the code, and then fixed.
- **R per day.** A date's summed R across the three symbols; a date with no trade counts as zero.
- **R per trade.** Summed R over the number of trades.
- **Standard errors.** Dates are the unit. For a per-date series the standard error is the standard
  deviation over the 1,497 test dates over the root of 1,497. For a per-trade figure (a ratio of two
  date sums) and for a difference of two per-trade figures the standard error is the date-clustered
  linearisation: residual per date e = (sum of R on the date minus the ratio times trades on the date)
  over total trades, standard error = root of (n/(n-1) times the sum of squared residuals); for a
  difference the two residuals are subtracted date by date first.
- **z** is the estimate over its standard error; the one-sided p-value is the upper normal tail.
- **ATR units.** A trade's result in ATR is its R times its own risk in ATR (fill to stop over the day's
  ATR). Used wherever the stop differs from the baseline's, because a tighter stop makes R larger
  without price moving further.
- **Too few trades.** A variant, or either side of a kept-against-dropped comparison, with under 100
  trades in the test blocks gets no verdict (`TOO FEW`), is not kept, and is left out of the Holm set.

## Pass rules

**Rule P (paired; exits and stops, groups A and B).** The variant and the baseline are computed on the
same trades (the baseline's own entries). Per date, D = the variant's summed R minus the baseline's on
those trades. The variant passes when (1) the mean of D over the test dates is at least 1.96 standard
errors above zero and (2) the mean of D is above zero in at least 2 of P3, P4, P5. The per-trade form
(mean of variant R minus baseline R per trade, date-clustered) is reported beside it with its own z.

**ATR check.** A variant whose stop differs from the baseline's must also pass the same rule with every
trade's result in ATR units. Failing the ATR check is a rejection whatever R says.

**Rule F (filters and combinations, groups E and F).** On the baseline's trades in the test blocks:
kept trades' R per trade minus dropped trades' R per trade is at least 1.96 standard errors above zero
(date-clustered), and kept is above dropped in at least 2 of P3, P4, P5. The R per day form is reported
beside it: the dropped trades' summed R per date, which must be below zero for the filter to raise the
day total; its z is shown and decides nothing.

**Rule E (new entries, groups C and D).** The variant trades different entries, so it cannot be paired
trade by trade. Per date, D = the variant's summed R minus the baseline's. It passes when the mean of D
is at least 1.96 standard errors above zero and above zero in 2 of 3 test blocks. The per-trade form
(variant R per trade minus baseline R per trade, date-clustered) is reported with its own z. Group C
(an entry added beside the baseline, not instead of it) uses D = the added entries' summed R per date.

**Holm.** All judged tests of the round form one family per metric (one for the R per day figures, one
for the R per trade figures). Holm's step-down is applied to the one-sided p-values at a familywise
level of 0.025. Tests are counted once each: for a parameter family only the value chosen on the fitting
blocks is judged; the other values are printed and carry no verdict.

**Verdict.** The deciding metric is the one each rule names first: per date for rules P and E, per
trade for rule F.

- **KEPT**: passes its rule on the deciding metric, passes the ATR check where it applies, and its
  p-value survives Holm.
- **CANDIDATE**: passes its rule (and the ATR check) at 1.96 standard errors but does not survive Holm.
  Not adopted; it is a named thing to watch on the forward table.
- **REJECTED**: anything else. **TOO FEW**: under 100 test trades.

The results note also prints, for every test, its standard error and the smallest true edge the test
would catch 80% of the time (2.8 standard errors), so a rejection can be read as "no edge" or "could
not tell".

## Group A: exits, on the baseline's own trades

Entries, filter, structural stop and brief ladder are the baseline's. Only what happens after the fill
changes. A spike bar walk generalises production's `_walk` (same order on each bar: the stop first, then
targets, then the exit, then the stop move). Gate: with production's settings the spike walk must
reproduce the ledger's `ratchet_r`, `hold_r` and `t1_or_loss_r` on all 3,609 trades to 1e-9, or the run
stops.

| Id | Exit |
|---|---|
| A1 | hold-v1 (production): out at the original stop, else the last close |
| A2 | t1-or-loss-v1 (production): out at T1 or the stop |
| A3 | Half off at T1, the other half under ratchet-v1 |
| A4 | Half off at T1, the other half with the stop moved to the fill once and held to the close |
| A5 | A third off at T1, a third at T2, the last third under ratchet-v1 (with no T2 the remaining two thirds ratchet) |
| A6 | ATR trail: after each bar the stop is the better of the current stop and (the most favourable touch since the fill minus k ATR, mirrored for a PUT); no ladder moves; out at the stop, else the last close. k from 0.25, 0.50, 0.75, 1.00, chosen on P1 and P2 |
| A7 | Opposite signal: ratchet-v1, plus out at the next bar's open after the first complete five-minute group (production's groups) whose closing bar closes strictly beyond the opposite side's trigger |
| A8 | E11, close back through the trigger: ratchet-v1, plus, while T1 is untouched, out at the next bar's open after a five-minute group's closing bar closes at or behind the side's own trigger |
| A9 | E11, noon: ratchet-v1, plus out at the open of the first bar at or after 12:00 ET when T1 is untouched by then |
| A10 | E11, nearest level as the first rung: the level of the session's level set (`map`: the map's levels and its ATR guides) nearest the fill, strictly beyond the fill in the trade's direction and strictly before T1, is put in front of the brief ladder under ratchet-v1, so the stop goes to the fill when it is touched. No such level: the baseline's trade unchanged. A session whose level set is unavailable is left out of the pair and counted |
| A11 | E11, a third off at the nearest level: the same level as A10; a third of the position is booked there when it is touched before the original stop (stop first on a shared bar), the rest follows ratchet-v1 on the brief ladder. No such level: the baseline's trade unchanged |

The choice in A6 is the k with the highest mean per-date paired difference on P1 and P2.

**Amended before any run (second commit of this file, still 2026-12-13, nothing computed).** A10 and
A11 first named production's nearest-first-v1 ladder. That ladder takes the nearest level beyond the
trigger, which can sit at or behind the fill; the ratchet would then move the stop to the fill on the
fill bar. The level is now the nearest one strictly beyond the fill, which is what E11 describes.

## Group B: stops, on the baseline's own entries

Entries, filter, brief ladder and ratchet-v1 are the baseline's; the stop changes. Every row here
carries the ATR check except B3 and B4, whose stop price is the baseline's.

| Id | Stop |
|---|---|
| B1 | ATR multiple: the stop is k ATR from the fill, k from 0.15, 0.25, 0.35, 0.50, 0.75, 1.00, chosen on P1 and P2 by the mean per-date paired difference in ATR units |
| B2 | five-minute-floored-v1 (production's other stop rule) |
| B3 | Time stop, no T1: out at the open of the bar N minutes after the fill bar when T1 is untouched by then; N from 15, 30, 60, 90, 120, chosen on P1 and P2 |
| B4 | Time stop, behind: out at the open of the bar N minutes after the fill bar when the bar before it closed at or behind the fill; same N values, chosen on P1 and P2 |

## Group C: the prior-month 50% cluster as an entry

The repository's own command, `scripts.analysis.level_study.clusters`, on the same maps and bars, clean
touch values, unchanged: touches before 11:00 ET of a cluster of two or more levels that holds the prior
month's midpoint, entered in the direction of arrival, stop at the cluster price came from, target the
next cluster, marked at the close.

| Id | Entry |
|---|---|
| C1 | Touch fill |
| C2 | Next-open fill |

Judged under rule E as an added entry: the entries' summed R per date over the test dates, and their R
per trade against zero. The control (every other cluster) is printed with no verdict. Two disclosures
are fixed now: the cluster was found on all ten years in the record of 2026-11-29, so P3 to P5 is not
untouched by that search; and the only sessions no search has seen are those after the rule was written
down on 2026-12-02, which are listed separately and are too few to decide anything.

## Group D: Strat patterns on intraday bars at the brief's levels

Bars: the session's clean one-minute bars grouped into 5, 15 and 60 minute bars counted from 09:30 ET
(high and low are the touch extremes). Each bar is classed against the bar before it in the same session
by production's `StratClassifier.classify_candle` (1, 2U, 2D, 3); the first bar of a session has no
class.

Setups, bullish (bearish mirrored). Bar b is the setup bar and c is the bar right after it:

- **2-1-2**: the bar before b is a 2U or 2D, b is a 1, and price in c breaks above b's high.
- **3-1-2**: the bar before b is a 3, b is a 1, and price in c breaks above b's high.
- **2-2 reversal**: b is a 2D and price in c breaks above b's high.

The break is the first one-minute bar of c whose touch is strictly beyond b's extreme. When c breaks
both ends of b the end broken first counts; both in the same minute is no signal. The fill is the open
of the next one-minute bar, no later than 15:00 ET. One entry per side per session: the first
qualifying signal.

**Intraday continuity** at the break bar's close: for a bullish entry the close is above the open of the
5, the 15 and the 60 minute bar it sits in; mirrored for a bearish entry.

Two families, each on 5, 15 and 60 minute bars, with and without continuity (12 judged tests). The three
patterns are pooled for the verdict; per-pattern figures are printed with no verdict.

| Family | "At the brief's levels" means | Stop | Targets | Filter |
|---|---|---|---|---|
| D-T, at the trigger | b's range, widened by 0.10 ATR at each end, holds the side's own brief trigger (CALL for bullish) | the brief's structural stop | the brief's ladder | day-type-v1 |
| D-L, at any brief level | b's widened range holds any of the day's brief prices: either side's trigger, stop or targets | b's far extreme, moved to 0.10 ATR from the fill when nearer (five-minute-floored-v1 with b as the group) | the brief prices strictly beyond the fill in the trade's direction, nearest first, at most three | none |

Every row runs through production's `trades.run_side` (entry, filter, stop, ladder, ratchet-v1). D-T
has no opening-gap exclusion: the pattern, not the open, is the entry. Judged under rule E against the
baseline; D-L also carries the ATR check.

## Group E: filters on the baseline's trades, kept against dropped

| Id | Kept |
|---|---|
| E1 | Not IWM (SPY and QQQ) |
| E2a | With the gap: CALL when the 09:30 open is above the prior close, PUT when below |
| E2b | With the gap, and the gap at or above the fitting blocks' lower tercile of absolute gap in ATR (round one's 4d) |
| E3a | Prior day's bar agrees: CALL after a 2U day, PUT after a 2D day |
| E3b | Prior day's bar, fitted: the six classes (1, 3, 2U with, 2U against, 2D with, 2D against) whose R per trade on P1 and P2 is above the baseline's on P1 and P2 are kept |
| E4 | Stop width: risk in ATR cut at the fitting blocks' terciles; of five forms (skip narrow, skip wide, narrow only, middle only, wide only) the one with the highest kept-minus-dropped z on P1 and P2. Carries the ATR check (kept against dropped in ATR per trade) |
| E5a | Premarket volume: the day's 04:00 to 09:25 ET volume over the mean of the same window on the prior 20 sessions; tercile cuts and form (skip low, skip high, low only, high only) chosen on P1 and P2 as in E4 |
| E5b | Volume into the entry: 09:30 through the confirming bar, over the mean of the same minutes on the prior 20 sessions; chosen as E5a |

A trade whose feature is missing is in neither group and is counted.

## Group F: two-factor combinations

Factors: E1, E2a, E3a, E4's chosen form, and whichever of E5a and E5b has the higher z on P1 and P2. A
combination keeps the trades both factors keep.

- **F1, fitted pair.** Of the ten pairs, the one with the highest kept-minus-dropped z on P1 and P2 is
  judged on the test blocks under rule F. This pair is chosen without the test blocks.
- **F2, survivor pairs.** Every pair of factors that each pass rule F on the test blocks at 1.96
  standard errors is also judged. These pairs are chosen with the test blocks in view, so a pass is a
  CANDIDATE at most, never KEPT. With fewer than two survivors there is no F2 row.

## What is not done

No costs. No production change, no job execution, no database write. No variant, threshold or rule is
added, dropped or changed after the run. Anything KEPT or CANDIDATE is a proposal for the forward table
and, if the owner wants it built, a spec.
