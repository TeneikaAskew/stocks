# What should IWM's strategy be? Rules frozen before any run

**Written:** 2026-12-19, before any command of this study was run.
**Asked for by:** the owner: IWM may need a different strategy from SPY and QQQ; work out what.
**Kind:** SPIKE. Analysis only, on history. Nothing in production, `lib/` or `scripts/` changes.

## What had already been seen

- Under production's plan IWM's trades average about zero R (-0.010 on 2018 to 2026) while SPY's and
  QQQ's average +0.087. IWM's targets are hit as often and sit as far away as the others'.
- Every variant below was scored pooled over the three tickers in the T1 reach study. Per-ticker
  results of the variants have not been printed, except T1 to T3 reach of six entries (no R).
- Another chat reported, from the same committed ledger, that the Strat 5 minute 2-2 at any brief level
  is "positive in all five blocks on IWM alone". That claim is checked here as a named item.

## Data

Committed ledgers only: `2026-12-13-t1-reach/ledgers/trades.csv.gz` (93 trade lists, each trade with
its R under the list's own exit, the ratchet, and under H1 out at T1, H2 out at T2, H2b out at T2 with
the stop to the fill at T1, H12 half and half), and the baseline ledger for production's outcomes.
IWM rows, 2017-05-15 to 2026-12-07. Unadjusted one-minute bars, clean touches, R in stop distances,
ATR per day beside it, no costs. Blocks: the same five of 499 dates.

A **cell** is one trade list under one exit: 93 lists by 5 exits, 465 cells.

## Part 1: what goes wrong on IWM (no verdict)

Production's trades on IWM against SPY and QQQ: how each trade ends (stopped at the first stop,
stopped at the moved stop, at the close ahead, at the close behind), the average R of each ending, the
best excursion, by side, and by entry time. This is a description to aim the rest, not a test.

## Part 2: every cell on IWM alone

For each cell with at least 50 IWM trades in every block: trades, R per trade with its standard error
by date, R per day, ATR per day, R per trade by block, and the same cell on SPY and QQQ together.

- **Holds on IWM**: R per trade above zero in all five blocks and at least 1.96 standard errors above
  zero over all five. Holm at 5% over every evaluable cell is printed beside it.
- **Beats production on IWM**: its per-date R on IWM less production's per-date R on IWM is at least
  1.96 standard errors above zero, and the same in ATR.
- **IWM's own**: it holds on IWM and its R per trade on IWM is above its R per trade on SPY and QQQ.

Nothing is fitted in Part 2, so all five blocks are used. With 465 cells some will pass at 1.96 by
chance; that is what Holm and Part 3 are for.

## Part 3: a strategy for IWM chosen walking forward

For each test year 2019 to 2026, the cell is chosen from IWM's own trades before that year, among
cells with at least 100 IWM trades in that history, and traded on IWM in the test year.

| Walk | Chosen by | History |
|---|---|---|
| W1 | highest R per day | every earlier year |
| W2 | highest ATR per day | every earlier year |
| W3 | highest R per day | the three years before |
| W4 | highest ATR per day | the three years before |

For each walk, over 2019 to 2026: the chosen cell each year, trades, R per trade, R per day and ATR per
day; its per-date result against zero and against production on IWM (R and ATR), with standard errors
by date; and the years it beat production on IWM.

**Reading, frozen.** A walk **finds a strategy for IWM** if its out-of-sample R per day is at least
1.96 standard errors above zero, its per-date result less production's on IWM is at least 1.96
standard errors above zero in R and above zero in ATR, and it beat production on IWM in at least 5 of
the 8 years. Holm at 5% over the four walks is printed. If no walk does, the answer is that history
does not show a strategy for IWM that could have been picked in time, and the note says what the
strongest cells of Part 2 are and what they would need.

For contrast only, no verdict: the best cell of Part 2 in hindsight over the same years.

## Part 4: the named claim

Strat 5 minute 2-2 reversal at any brief level, on the break (`break-L-5-all-2-2`), on IWM under each
of the five exits, by block, beside SPY and QQQ, read by the Part 2 rules.

## Output

`docs/superpowers/spikes/2026-12-19-iwm-strategy.md` and `results/`. One script, reading only the
committed ledgers.
