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
