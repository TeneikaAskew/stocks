# Follow-through after a level is touched: what holds on the holdout

**Date:** 2026-12-21. **Kind:** SPIKE, analysis only. No production write, deploy, pull request or card change.
**Asked for by:** the owner (note of 2026-12-21 03:48Z): a touch that reverses means nothing; find the
targets and entries that lead to real runs, continuations or 2-2 setups.
**Rules:** frozen in `2026-12-21-follow-through/prereg.md` before any run. The fit years (2017 to 2023)
were built, scored and committed with `frozen.json` (commit `f9c4b5bde`) before the holdout ledger
(2024-01-02 to 2026-12-07) existed.
**Data:** unadjusted one-minute bars, SPY, QQQ, IWM, the 09:25 cards. No costs anywhere. R is movement
in stop distances.

## The definition, fixed before scoring

A **real run** after a touch: price is still beyond the level 30 minutes later **and** it goes at least
a further 0.25 ATR beyond the level before it comes back to the trigger. For an entry the same,
measured from the entry price, and "back to the trigger" is a one-minute close on the wrong side of it.

## Short answer

1. **A touch tells you nothing about what comes next.** After the first touch of any level (trigger,
   quarter-ATR marks, card T1 to T3), price is beyond that level 5, 15, 30 and 60 minutes later and at
   the close about half the time: 46% to 57% for every level with enough touches, in both periods.
2. **The trigger touch is the weakest signal of all.** 70% of trigger touches are followed by a
   one-minute close back through the trigger within five minutes. Only 12% to 14% become a real run.
3. **Waiting for confirmation is the one thing that holds.** Measured on the same days, an entry after
   a 5 minute or 15 minute 2-2 beyond the trigger becomes a real run about twice as often as the touch,
   and reaches the next card target about four times as often. All twelve entry tests hold on the
   holdout and pass Holm. It is true in every single year, 2017 to 2026. **But it does not carry over
   to a trade with a stop:** run the same day with production's stop and ratchet, the 2-2 entries
   reach T1 less often than production's entry (29% against 35%) and earn no more.
4. **No exit beats production's ratchet.** Every alternative earned less on the holdout. Taking the
   whole trade off at the first quarter mark wins on 66% of trades and still earns less.
5. **No filter holds on R.** Opening volume lifts the real-run rate a little; it does not change R.
   FTFC went the wrong way on the holdout.
6. **Hit rates are stable enough to print on a card.** Walking forward by year, the rate from all
   earlier years lands within 1 to 4 points of what happened the next year for the trigger, the
   quarter marks, T1 and T2.

## Part 1: what happens after the first touch

All three tickers together. "Ahead" means the level was ahead of the 09:30 open that day.
Fit is 2017 to 2023 (1,747 dates), holdout is 2024 to 2026 (736 dates). Up / down sides.

| Level | Touched, fit | Touched, holdout | Beyond +30 min, holdout | Median further run, holdout (ATR) | Real run, fit | Real run, holdout |
|---|---|---|---|---|---|---|
| Trigger | 69% / 66% | 63% / 60% | 51% / 48% | 0.04 / 0.05 | 13% / 14% | 12% / 12% |
| 0.25 ATR past trigger | 40% / 39% | 35% / 36% | 54% / 48% | 0.17 / 0.20 | 31% / 36% | 32% / 34% |
| 0.50 ATR past trigger | 19% / 23% | 16% / 20% | 54% / 46% | 0.18 / 0.27 | 29% / 39% | 29% / 36% |
| 0.75 ATR past trigger | 8% / 13% | 6% / 11% | 52% / 53% | 0.22 / 0.31 | 26% / 37% | 32% / 42% |
| 1.00 ATR past trigger | 3% / 7% | 3% / 6% | 70% / 54% | 0.20 / 0.30 | 32% / 40% | 36% / 43% |
| Card T1 | 20% / 21% | 18% / 19% | 52% / 50% | 0.18 / 0.29 | 35% / 39% | 28% / 42% |
| Card T2 | 6% / 6% | 4% / 7% | 56% / 49% | 0.18 / 0.27 | 31% / 38% | 24% / 40% |
| Card T3 | 2% / 2% | 1% / 3% | too few (3 and 21 touches) | | | |

What to read from it:

- **Still beyond the level later is a coin flip at every level and every horizon.** The full tables
  (`results/fit.md`, `results/holdout.md`) give +5, +15, +30, +60 and the close per ticker and side.
  No level sits clearly above 50%.
- **Real-run rates cannot be compared between levels.** A level far from the trigger has more room
  before price is "back at the trigger", so its rate is higher for that reason alone. Compare a level
  with itself across periods, tickers and sides. On that reading the rates repeat: 0.25 ATR past the
  trigger is 31% to 36% in both periods.
- **The down side runs further than the up side.** After the same touch the median further run is
  about 0.27 to 0.31 ATR down against 0.17 to 0.22 up, in both periods, and the real-run rate after
  card T1 is 39% and 42% down against 35% and 28% up.
- **A 2-2 continuation follows about as often after every level.** A 5 minute 2-2 in the same
  direction inside the next 30 minutes follows 53% to 61% of touches; a 15 minute one inside 60 minutes
  follows 32% to 46%. The trigger's rate is the same as a target's. No level predicts a 2-2.
- **The three tickers agree.** On the holdout the real-run rate after the 0.25 ATR mark is
  31% / 32% (IWM), 34% / 35% (QQQ), 30% / 37% (SPY). IWM is not different here.

## Part 1: entries, measured from the entry

All three tickers, both sides. "Next card target" is reached before a close back through the trigger.

| Entry | Entries, holdout | Median minute after 09:30 | Real run, fit | Real run, holdout | Next card target, fit | holdout | Real run less the touch on the same side-days, holdout |
|---|---|---|---|---|---|---|---|
| Touch of the trigger | 2,592 | 19 | 13% | 12% | 7% | 7% | |
| Confirmed close (production) | 1,139 | 15 | 26% | 25% | 18% | 17% | +7.8 points (z 7.4) |
| 5 minute 2-2 beyond the trigger | 1,909 | 65 | 35% | 32% | 26% | 26% | +16.3 points (z 13.6) |
| 15 minute 2-2 beyond the trigger | 1,533 | 105 | 38% | 36% | 32% | 31% | +18.5 points (z 12.4) |

- Each ticker shows the same: on the holdout the 5 minute 2-2 is 33% / 31% / 32% and the 15 minute
  2-2 is 36% / 34% / 37% (IWM / QQQ / SPY), against 12% for the touch.
- By year (table in `results/walk-forward.md`): the touch is 11% to 16% every year, production's entry
  21% to 32%, the 5 minute 2-2 31% to 39%, the 15 minute 2-2 35% to 44%. The order never changes.
- **A caution that belongs with this result.** The 2-2 entries come later (about an hour and about
  an hour and three quarters after the open) and further beyond the trigger. Being further from the
  trigger makes "no close back through it" easier, while "a further 0.25 ATR from the entry price" is
  harder. This table says the confirmed entries lead to runs more often. It does not say what they
  earn with a stop. The T1 reach study of 2026-12-13 did measure Strat entries with stops (T1 reached
  about 50% of the time against 35% for production).

## Part 2: exits on production's trades, in R

Holdout, all three tickers, 1,139 trades.

| Exit | R per trade | R per day | Trades above zero | Mean worst move (R) | R per day less the ratchet |
|---|---|---|---|---|---|
| Ratchet (production) | +0.075 | +0.117 | 40% | -0.61 | |
| Out at T1 | +0.028 | +0.044 | 52% | -0.61 | -0.073 (z -2.1) |
| Out at the first quarter mark | +0.008 | +0.013 | 66% | -0.50 | -0.104 (z -2.0) |
| Half at the first quarter mark, rest at the second | +0.014 | +0.022 | 54% | -0.63 | -0.095 (z -2.2) |
| Trail to the last broken level | +0.020 | +0.031 | 37% | -0.50 | -0.086 (z -2.1) |
| Hold while 5 and 15 minute bars make 2s | +0.020 | +0.031 | 43% | -0.28 | -0.086 (z -1.4) |

- **Nothing beats the ratchet.** On the fit years the ratchet was already the best exit for QQQ, SPY
  and all three together, so nothing was switched. On the holdout every alternative earned less, three
  of them by about two standard errors. None of these passes Holm.
- **IWM's own exit did not survive.** On the fit years all five alternatives were ahead of the ratchet
  on IWM (+0.004 to +0.017 R per day) and "out at the first quarter mark" was chosen. On the holdout
  all five were behind it (-0.020 to -0.033). Walking forward by year the chosen exit nets to 0.000
  against the ratchet and is ahead in 4 of 8 years.
- **Hold while 2s halves the worst move against the trade** (-0.28 R against -0.61) and gives up the
  gain to do it.

Reached before the first stop, of all production trades (fit / holdout):

| | First quarter mark beyond the fill | Second | Third | Fourth | Card T1 | T2 | T3 |
|---|---|---|---|---|---|---|---|
| All three tickers | 64% / 64% | 35% / 35% | 18% / 18% | 8% / 10% | 34% / 35% | 6% / 7% | 1% / 1% |

IWM, QQQ and SPY are within four points of each other on every column in both periods.

## Part 3: filters on production's trades

Seven filters, each per ticker and together, each on the real-run rate and on R per trade: 54 tests.

- **Four hold on the real-run rate, none on R, none passes Holm.** Opening volume in the first five
  minutes at or above the ticker's own median: real run 28% against 21% on the holdout (z 2.9, all
  three tickers) and the same sign on the fit years (27% against 25%). R per trade is identical on
  both sides (+0.076 and +0.075). The other three are single-ticker results (QQQ volume, SPY with the
  prior day, IWM against FTFC) with nothing behind them on the other tickers.
- **FTFC reversed.** On the fit years trades that agreed with FTFC were slightly more likely to run
  (27% against 26%). On the holdout they were less likely (19% against 28%, z -3.6 against the frozen
  direction) and earned less (-0.028 against +0.137 R per trade).
- **EMAs and relative strength do nothing.** Price beyond the 9 and 21 EMA on 5 minute bars, on daily
  bars, and stronger than SPY: no holdout difference beyond noise on either measure.
- **Dropping the worse side of any filter lowers R per day** (-0.016 to -0.134 on the holdout),
  because the dropped trades were positive in total.

## Part 4: validation

- 86 holdout tests. 22 hold (at least 1.96 standard errors in the frozen direction with the fit
  period's sign). 12 pass Holm at 5% across all 86: the twelve entry tests.
- Of the other ten that hold, six say an alternative exit is **worse** than the ratchet and four are
  the filter results above.
- **Walking forward by year, exits:** QQQ, SPY and all three together pick the ratchet in every year
  2019 to 2026. IWM picks a quarter-mark exit each year and ends level with the ratchet.
- **Walking forward by year, levels (added at the owner's request of 03:52Z, a description):** the
  rate over all earlier years against the next year's actual rate, 2019 to 2026.

| Level | Touched from the open: mean gap | Largest gap | Real run after a touch: mean gap | Largest gap |
|---|---|---|---|---|
| Trigger | 4.0 points | 7.9 | 1.9 points | 4.3 |
| 0.25 ATR past trigger | 3.3 | 6.3 | 1.4 | 4.9 |
| 0.50 ATR past trigger | 2.2 | 3.9 | 3.6 | 7.3 |
| Card T1 | 2.0 | 3.4 | 1.6 | 3.3 |
| Card T2 | 1.1 | 2.1 | 3.4 | 5.9 |
| Card T3 | 0.4 | 0.9 | 20.5 | 49.0 |

  For production's trades the first quarter mark beyond the fill was reached before the stop in 59% to
  69% of trades each year against a printed 63% to 65% (mean gap 2.5 points); card T1 30% to 36%
  against 34% to 38% (2.6 points). Touch rates were a few points lower in 2024 to 2026 than before.
  T3's real-run rate cannot be printed: too few touches per year.

## What holds, what does not

**Holds on the holdout:**
- A confirmed entry (a close, and more so a 5 or 15 minute 2-2, beyond the trigger) leads to a real
  run two to three times as often as the touch. Every ticker, every year, passes Holm.
- Level hit rates and real-run rates repeat year after year closely enough to print.
- The ratchet is at least as good as every exit tried.

**Does not hold:**
- Any target or level as a signal that price will continue: after a touch it is a coin flip.
- A separate exit for IWM.
- Every filter as a way to earn more R. FTFC as a filter in either direction.
- Taking profit at the close marks: hit 64% of the time and worth less than the ratchet.

## The next step, taken the same day: the 2-2 entries with a stop

The entry result above was the only thing that survived the holdout, and it was measured without a
stop. So it was run at once with production's own stop and ratchet (rules: second addendum of the
prereg, written before the run; tables in `results/entries-r.md`). All three tickers:

| Entry | Trades, holdout | Mean stop distance (ATR) | Stopped at the first stop | T1 before the stop, fit / holdout | R per day, fit | R per day, holdout | R per day less production, holdout |
|---|---|---|---|---|---|---|---|
| Confirmed close (production) | 1,139 | 0.46 | 34% | 34% / 35% | +0.070 | +0.117 | |
| 5 minute 2-2 beyond the trigger | 1,909 | 0.54 | 20% | 30% / 29% | +0.068 | +0.037 | -0.080 (z -1.5) |
| 15 minute 2-2 beyond the trigger | 1,533 | 0.63 | 12% | 30% / 29% | +0.069 | +0.011 | -0.106 (z -1.8) |

- **The 2-2 entries do not beat production's entry.** They are stopped far less often because they
  sit further from the stop, and for the same reason each target is further away in stop distances.
  T1 is reached before the stop on 29% to 30% of their trades against 34% to 35% for production. On
  the fit years they earn the same R per day as production; on the holdout less. None of the four
  tests holds.
- **Walking forward by year** (each year using the entry that earned most in the years before): all
  three tickers together are ahead of production in 0 of 8 years (-0.022 R per day, z -0.8). IWM alone
  picks the 15 minute 2-2 every year and is ahead in 6 of 8 years, by +0.011 R per day (z 0.6), which
  is not a difference.
- So the higher real-run rate of the later entries was the caution spelled out above: they start
  further from the trigger. With a stop in place they are no better.

## Where this leaves the program

Tried on these ten years and now closed: other exits, other stops, filters, other entries, a separate
plan for IWM, a later card time. None beats production's confirmed close with the ratchet on a holdout.
What did validate is the map itself: how often each level is reached, and how often a touch runs, is
the same year after year.

## Single best next step

Put those validated numbers on the card and leave the trade rules alone: beside each level print how
often it is reached and how often a touch becomes a real run, computed only from sessions before the
card's date, and add the 0.25 and 0.50 ATR marks past the trigger as nearer marks with their own
rates (reached before the stop on 64% and 35% of production's trades). The walk-forward table above is
its validation.

**Started the same day.** The draft card spec (pull request #2233, FEAT-STRAT-001, still draft) was
amended in commit 62ca6871a with the two marks, their rates and four decisions for the owner. Two
things found while doing it belong on the record:
- The committed trade list alone gives each mark's rate: its furthest-move column and a bar-by-bar
  walk agree on all 3,542 trades filled short of the 0.25 mark. All years: 63.8% (2,261 of 3,542) for
  0.25 ATR, 35.9% (1,295 of 3,609) for 0.50, 18.5% for 0.75, 9.1% for 1.00. Walking forward by year the
  printed rate misses the next year by a mean 2.6, 1.8, 1.6 and 2.6 points.
- Main already holds an approved spec that makes the four quarter marks the targets and sells a
  quarter at each (`docs/superpowers/specs/2026-11-17-feat-strat-001-atr-quarter-targets-r3.md`,
  approved 2026-11-17, not built), with its own hit-rate spec. Its spike measured that exit plan at
  -24.3 R against today's over 3,463 trades (90% range -71.8 to +21.8), the same direction as the
  holdout result here. Whether that exit change still goes ahead is the owner's decision; the card
  amendment does not depend on it.

## Limits

- The holdout years were not unseen for earlier studies of touch rates, the ratchet, out at T1 and
  FTFC (listed in the prereg). They were unseen for everything else here.
- Five points left open by the prereg were settled in its addendum after the fit ledger was first
  built and before any result was read (one return rule for all entries, worst move per exit, volume
  medians over sessions, the 2-2 window, the further-run end).
- After the first holdout scoring the "holds" rule for filter tests was corrected to the frozen
  direction as the prereg states (the first run used each statistic's own fit sign); the count of
  tests that hold went from 23 to 22. The entries-by-year table was added after the holdout was read.
- The second addendum says "six tests"; the arithmetic is two entries by two measures, four tests,
  and four were run.
- The 2-2 follow rates have no baseline (how often a 2-2 appears with no touch at all).
- 6 of the 2,470 fit trades differ from the baseline trade list by the known fix (targets at or behind
  the fill are not targets); fills and stops match on all 3,609 trades.

## Reproduce

```
D=docs/superpowers/spikes/2026-12-21-follow-through
python3 $D/follow.py --maps <maps> --bars-dir <bars> --ftfc <ftfc> --start 2017-01-03 --end 2023-12-29 --out $D/ledgers/fit
python3 $D/score.py fit
python3 $D/follow.py --maps <maps> --bars-dir <bars> --ftfc <ftfc> --start 2024-01-02 --end 2026-12-07 --out $D/ledgers/holdout
python3 $D/score.py holdout
python3 $D/score.py walk
```

`score.py` reads only the committed ledgers (one row per level and day, per entry, per trade, per
session; `SHA256SUMS` beside them), so every table above can be rebuilt without the bar export.
