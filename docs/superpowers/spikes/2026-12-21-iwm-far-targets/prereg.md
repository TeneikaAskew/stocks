# IWM: far targets and the up side. Rules frozen before any run

**Written:** 2026-12-21, before any command of this test was run.
**Asked for by:** the owner: "run the IWM far targets and up side test".
**Kind:** SPIKE. Analysis only.

## Why this test has to be careful

The two leads were found by looking at all ten years: IWM's T1s more than 0.60 ATR from the fill
were reached 7% of the time against 12% and 13% on QQQ and SPY, and IWM lost on the up side
(-0.052 R per trade) and not on the down side. A rule built on a pattern seen in all the data will
look good on that data. So nothing here is judged on the ten years together. It is judged three ways:
1. **Walk-forward choice.** For each test year 2019 to 2026 the rule used on IWM is the one that
   earned the most R per day on IWM in the earlier years, production included. This is what would
   have happened to someone who followed the lead as it appeared.
2. **Controls.** The same rules on QQQ and SPY. A rule that "works" everywhere is not an IWM rule.
3. **Both builds of the cards**: the study's and the one on official daily bars.
A rule **holds** only if, on IWM, on both builds, its walk-forward or fixed-rule difference from
production is at least 1.96 standard errors over 2019 to 2026 with the same sign on 2024 to 2026.
Holm over the nine IWM tests of each build.

## Data

Production's trades (confirmed close, day-type filter, structural stop, ratchet), 2017 to 2026,
unadjusted one-minute bars, no costs. R is movement in the structural stop's distance for every rule,
so rules with a different stop are compared in the same unit; ATR per day is printed beside it.
Differences are per IWM session date (no-trade dates count as zero).

## The rules

"Far" means T1 is more than 0.60 ATR beyond the fill, known at the fill.

| Rule | What changes |
|---|---|
| F1 | No trade when T1 is far |
| F2 | When T1 is far, the 0.50 ATR mark past the trigger is added to the ladder in front of T1; the ratchet runs as usual (stop to the fill at the mark, to the mark at T1) |
| F3 | When T1 is far, the whole trade leaves at the 0.50 ATR mark past the trigger |
| U1 | No trade on the up side |
| U2 | Up side: the whole trade leaves at T1 |
| U3 | Up side: the whole trade leaves at the first quarter mark beyond the fill |
| U4 | Up side: the stop is 0.20 ATR from the fill |
| C1 | F2 and U2 together (U2 where both apply) |

Nine tests on IWM per build: the eight rules, each fixed, and the walk-forward choice among them.

## Also read, as descriptions

- By year: T1 reached when far, IWM against QQQ and SPY together; and R per trade on IWM's up and
  down sides. In how many of the ten years does each lead show.
- Would the leads have been visible early: the same two gaps computed on the years before each test
  year.
- What IWM's far T1s are: the level's name and timeframe, against the other two tickers.

## Part B: SPY and QQQ as well. Written before any command of this test was run

The owner added, before anything had run: "Any other experiments you can run with spy and qqq as
well do so". So QQQ and SPY are not only controls. Each ticker gets the same treatment and its own
verdict, and three more families of rules are added. The same three safeguards apply (walk-forward
choice from the ticker's own earlier years, the other tickers beside it, both builds of the cards)
and the same "holds" rule. Holm per ticker and build over that ticker's tests (21 rules and the
walk-forward choice).

**B1. The mirror of the side rules.** D1 to D4 are U1 to U4 on the down side: no trade; leave at T1;
leave at the first quarter mark; stop at 0.20 ATR.

**B2. Do the indexes agree?** At the fill, each of the other two tickers either has its last
one-minute close beyond its own same-side trigger (it agrees) or not; a ticker with no card or no
bars that day counts as not agreeing. A ticker is against the trade when its last close is beyond
its own opposite-side trigger.
- X1: trade only when at least one other ticker agrees. X2: only when both agree. X3: no trade when
  a ticker is against it.
- Read first: T1 rate, stop rate and R per trade by the number that agree, per ticker.
- As model inputs: the three readings added to the 20 inputs of the stop-out and T1 models of the
  experiment program; Brier gain over the 20-input model, walking forward, all tickers together.

**B3. Gap, VIX and the opening drive.** G1: trade only with the gap (the open is beyond the prior
close in the trade's direction). G2: only against it. V1: only when the prior day's VIX close is
under 15. V2: only when it is 20 or more. O1: only when the first five minutes moved in the trade's
direction. O2: only when they did not.

**Not run: event days.** The stored economic events file marks every day of 2024 as an FOMC day and
has no CPI or jobs dates before 2024, so a test on it would be a test of the file.
