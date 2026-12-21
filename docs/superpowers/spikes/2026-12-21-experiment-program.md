# Experiment program: better rates, predictability, stop-out advice, stops and distances

**Date:** 2026-12-21. **Kind:** SPIKE, analysis only. No production write, deploy, spec or card change.
**Asked for by:** the owner (06:00 ET): serious experiments across several hypotheses, walk-forward on
history, before any spec; done by 07:59 ET.
**Rules:** `2026-12-21-experiment-program/prereg.md`. Round one was frozen before any run; rounds two
and three were each frozen after the round before was read and before their own run.
**Data:** SPY, QQQ, IWM, 2017 to 2026, unadjusted one-minute bars, the 09:25 cards, production's own
3,609 trades (confirmed close, day-type filter, structural stop, ratchet). No costs.
**Method:** every model and every choice for a test year uses only the years before it. Test years
2019 to 2026. A result holds when it is at least 1.96 standard errors better than the baseline and
has the same sign on 2024 to 2026. Holm at 5% over all 27 headline tests.

## Short answer

Twenty-seven headline tests in four rounds. **Fifteen hold; fourteen of them pass Holm. All fifteen
are about knowing the odds. None of the tests of a changed stop, exit, target or skip rule holds.**

| What was asked | Answer | Evidence |
|---|---|---|
| Better predictability | **Yes.** Whether a level is reached, and whether a trade stops out, can be predicted from distances and a few readings at the fill, every year and on every ticker | tests 1 to 4, 9, 14, 18, 22 |
| Better rates | **Yes, as an honest number per level per day**, not as one flat rate. The same T1 is a 6% target on one day and a 63% target on another, and that can be told in advance | tests 3, 14; R1 table |
| Advice on stop-outs | **Yes, as advice.** At the fill, trades sort into thirds that stop out 23%, 38% and 52% of the time. Fifteen minutes in, the bands run from 7% to 69% | tests 2, 6, 9 |
| Acting on that advice | **No gain.** Skipping the risky third, or leaving when the model says the stop is likely, earns no more | tests 7, 10, 17 |
| Better stops | **No.** Seven fixed distances and three clamps of the structural stop: none beats it | test 8 |
| Distance issues | **Yes, this is the main finding.** How far away a level is, measured against how far away the stop is, decides how often it is reached. Card targets more than 0.60 ATR away are reached about 10% of the time; T2 9%; T3 3% | E1, R1 |
| How far the day runs | **Partly.** A big-range day can be seen coming (premarket range and yesterday's range). The direction cannot | tests 19, 20 hold; 21 does not |
| Which trade makes money | **No.** Not predictable from anything tried | tests 5, 24 |

## The best state these results support

1. **Keep the entry, the structural stop and the ratchet.** Across this program and the earlier
   studies nothing has beaten them on years it was not chosen on.
2. **Replace the flat hit rate with a probability for each level on each day.** From the open it
   comes from the level's distance from the open; after an entry from its distance against the
   stop's. Both hold on every test year and pass Holm.
3. **Add a stop-out line**: low, middle or high at the fill, and a reading 15 minutes in. It is
   information. The results say do not turn it into an automatic exit.
4. **Say plainly which targets are out of reach.** A target the model puts under 15% is not a
   target for that day.
5. **Build the cards from the official daily bars before any rate is printed** (last section).

None of this is a spec. It is what the experiments support.

**Which predictors are ready to print, by the bar frozen in the prereg** (Brier gain holds and every
one of five bands on 2024 to 2026 within 5 points of what happened). Round four added one fix for
the ones that missed, tested walking forward: each year's prediction is recalibrated on the model's
own out-of-sample predictions from earlier years.

| Predictor | Gain holds | Worst band, raw | Worst band, recalibrated | Ready |
|---|---|---|---|---|
| From the open: a level touched by the close, from its distance (R5) | yes | 4.1 points | not needed | **yes** |
| At the fill: a level reached before the stop, from distance, stop distance and entry time (E1) | yes | 3.3 | 2.8 | **yes** |
| At the fill: T1 reached before the stop, 20 readings (R1) | yes | 5.0 | not run | yes, at the limit |
| 15 minutes in: stopped before T1 (E4) | yes | 6.6 | 4.2 (6.2 on the official-daily cards) | **not yet** |
| At the open: session range of 1 ATR or more (D1) | yes | 16.7 | 6.8 | **no** |

After recalibration the level model on 2024 to 2026 predicted 3%, 10%, 23%, 40%, 66% and got 5%,
13%, 24%, 38%, 65%. The 15 minute model predicted 12%, 19%, 31%, 44%, 68% and got 9%, 17%, 35%,
45%, 69%. The big-day model is still off by up to 7 points and stays a rough reading, not a number
to print. (The plain distance-only level model of E1 misses the bar at 6.6 points; the fuller one
above is the one that passes.) Round four's three tests bring the total to 27 headline tests: 15
hold, 14 pass Holm.

## Round one

**E1. Distance decides the hit rate.** 18,009 level rows in the test years (card T1 to T3 and the
four quarter marks ahead of the fill). Brier score, lower is better:

| Predictor of "reached before the stop" | Brier 2019 to 2026 | 2024 to 2026 | AUC |
|---|---|---|---|
| The level kind's own past rate (a flat printed rate) | 0.1641 | 0.1695 | 0.759 |
| Random walk: stop distance / (stop distance + level distance) | 0.1790 | 0.1895 | 0.792 |
| Distance model (level distance over stop distance) | 0.1564 | 0.1647 | 0.792 |
| Distance, stop distance, entry time, card or mark | 0.1506 | 0.1577 | 0.812 |

- The distance model beats the flat rate (test 1, z 3.7) and the fuller one beats it by more (z 9.9).
- **Far levels are reached far less than a coin-flip walk says.** The 1.00 ATR mark: 8.5% actual
  against 30% for a random walk. T2: 9.4% against 29%. T3: 3.3% against 22%. The day runs out of
  time and range before it gets there.
- **Card targets are not magnets.** At the same distance a card target is reached 4.1 points less
  often than distance alone predicts, an ATR mark 2.8 points less. The structural level adds nothing
  to the odds of getting there.
- Calibration on 2024 to 2026: within 3 points in four bands; the top band (predicted 69%) came in
  at 62%.

**E2. Stop-outs can be predicted at the fill.** Twenty readings known at the fill, logistic model:

| Outcome | Base rate | AUC | Brier gain | Holds |
|---|---|---|---|---|
| Stopped at the first stop | 37% | 0.66 | +0.017 (z 5.7) | yes |
| T1 reached before the stop | 34% | 0.76 | +0.040 (z 11.4) | yes |
| First mark beyond the fill reached | 64% | 0.64 | +0.012 (z 4.6) | yes |
| R above zero | 39% | 0.57 | +0.001 (z 0.5) | **no** |

| Stop-risk third (set on earlier years) | Trades | Predicted to stop | Did stop | T1 reached | R per trade |
|---|---|---|---|---|---|
| Low | 1,080 | 23% | 23% | 43% | +0.031 |
| Middle | 926 | 40% | 38% | 36% | +0.069 |
| High | 1,025 | 58% | 52% | 22% | +0.082 |

- The split is real (29 points, z 14.3, the same on 2024 to 2026).
- **It is not a reason to skip.** The high-risk third earns as much or more per trade, because its
  stops are near: it loses often and little, and wins big in stop distances. Dropping it lowers R
  per day (-0.042, test 7).
- What drives it: stop distance in ATR (near stops get hit), entry time, how much of the day's range
  is already used, premarket range, VIX. Boosted trees did no better than the plain model.

**E3. Stops.** ATR per day, all years: structural +0.0287. Every alternative is lower: 0.20 ATR
+0.0246, 0.30 +0.0244, 0.40 +0.0208, 0.50 +0.0142, 0.65 +0.0190, 0.80 +0.0223, 1.00 +0.0177; never
nearer than 0.25 ATR +0.0271; never further than 0.50 +0.0261. Walking forward, the stop that looked
best on earlier years lost 0.010 ATR per day to the structural stop (test 8). Wider stops raise the
T1 rate only from 34.5% to 36.9% while cutting stop-outs from 38% to 6%: the trades that are saved
mostly drift to the close. Among trades whose T1 was touched, price went against them a median 0.09
ATR first; 90% within 0.33 ATR. The structural stop sits a median 0.38 ATR away.

**E4. Fifteen minutes in, the odds are clearer.**

| Move so far at 15 minutes (stop distances) | Trades | Stopped before T1 | Final R under the ratchet |
|---|---|---|---|
| At or below -0.5 | 243 | 78% | -0.65 |
| -0.5 to -0.25 | 365 | 57% | -0.38 |
| -0.25 to 0 | 734 | 38% | -0.12 |
| 0 to +0.25 | 738 | 27% | +0.16 |
| +0.25 to +0.5 | 398 | 23% | +0.58 |
| Above +0.5 | 252 | 18% | +1.00 |

The in-trade model has AUC 0.70 at 5 minutes, 0.75 at 15, 0.78 at 60 (test 9, z 12.4). Fourteen
leave-early rules were tried; walking forward the chosen one lost 0.017 R per day to the ratchet
(test 10). A trade already near its stop has little left to lose, so leaving early saves almost
nothing and gives up the ones that turn.

**E5. Late or stretched entries.** Fourteen single skip rules (fill too far past the trigger, entry
after 10:00, 10:30 or 11:00, stop too near or too far, T1 too near or too far). None raises R per
day; the walk-forward choice lost 0.018 (test 11). Stretched fills reach T1 more often, not less
(47% when the fill is more than 0.10 ATR past the trigger against 31%), because T1 is then nearer.

## Round two: can the predictions be used?

**R1. How simple can the printed T1 rate be?** Trades with a T1:

| Predictor of T1 reached before the stop | Brier 2019 to 2026 | 2024 to 2026 |
|---|---|---|
| One rate for every T1 | 0.2246 | 0.2264 |
| Three buckets of T1 distance in ATR (the draft card spec) | 0.1924 | 0.1950 |
| Two-way table: T1 distance by stop distance | 0.1890 | 0.1960 |
| Logistic model, 20 readings | 0.1833 | 0.1886 |

- The draft card spec's three buckets already carry most of it. The two-way table does not hold
  (test 13). The model does (test 14, z 4.0).
- By fifths of the model's prediction, 2024 to 2026: predicted 6%, 21%, 35%, 48%, 66%; actual 8%,
  21%, 38%, 43%, 63%. All within 5 points.
- The two-way table still reads well by eye: T1 under 0.30 ATR away with a stop more than 0.50 ATR
  away was reached 67%; T1 over 0.60 ATR away with a stop under 0.30 was reached 9%.

**R2. A target chosen by the model.** The whole trade leaves at the furthest level the model puts at
50% or more: reached 59% of the time at a median 0.22 ATR, and earns 0.023 ATR per day **less** than
the ratchet (test 15, z -2.0). The level with the most probability times distance: reached 39%,
0.016 less (test 16). Taking profit at a likely target is still worse than letting the ratchet run.

**R3. Leaving on the model's advice.** Trades the 15 minute model puts at 60% or more to stop: 433
of them, 74% did stop, and they averaged -0.47 R staying against -0.49 R leaving. No gain (test 17).

**R4. The skill is stable.** AUC by test year: entry stop model 0.62 to 0.70; entry T1 model 0.70 to
0.80; 15 minute model 0.73 to 0.80. By ticker: 0.65 to 0.67, 0.74 to 0.79, 0.75 to 0.76. IWM is no
harder to predict than the others.

**R5. From the open, before any entry.** 74,318 level-days. Whether a level is touched by the close:
flat rate per level Brier 0.1365; distance from the open 0.1250 (test 18, z 13.9). On 2024 to 2026:

| Distance from the open (ATR) | Touched | Distance model | Flat rate |
|---|---|---|---|
| Under 0.10 | 89% | 95% | 67% |
| 0.10 to 0.25 | 71% | 73% | 63% |
| 0.25 to 0.50 | 45% | 41% | 44% |
| 0.50 to 0.75 | 24% | 22% | 28% |
| 0.75 to 1.00 | 12% | 13% | 17% |
| 1.00 to 1.50 | 6% | 8% | 10% |
| Over 1.50 | 2% | 4% | 8% |

## Round three: how far does it run?

**D1. A big day can be seen coming; its direction cannot.** 7,044 ticker-days; the median session
range is 0.80 ATR and price travels a median 0.34 ATR above the open and 0.35 below.

| Outcome | Known at | Base rate | AUC | Holds |
|---|---|---|---|---|
| Session range of 1 ATR or more | 09:30 | 29% | 0.67 | yes (test 19) |
| Session range of 1 ATR or more | 09:35 | 29% | 0.70 | yes (test 20) |
| 0.5 ATR or more above the open | 09:30 | 33% | 0.59 | no (test 21) |
| 0.5 ATR or more below the open | 09:30 | 36% | 0.56 | no |

The plain reading: with the premarket range in its smallest fifth (under 0.27 ATR) the session range
reached 1 ATR on 16% of days; in its largest fifth (over 0.64 ATR) on 48%. Yesterday's range is the
strongest single reading. The model is not ready to print: on 2024 to 2026 its top band predicted 63%
and got 46%.

**D2. Context adds a little to distance from the open** (gap toward the level, where the open sits
in the premarket range, premarket range, VIX): Brier 0.1250 to 0.1237 (test 22, z 3.1). Real, small.

**D3. Runners.** Trades that end at 2 R or better are 7% of trades. The model has some skill (AUC
0.67; test 23 holds, does not pass Holm) but its "most likely" third does not move further in ATR
than its "least likely" third (+0.005 ATR per trade, z 0.3, test 24).

## Round five: each ticker and each side on its own

Asked by the owner after the first report. Everything above pooled the three tickers.

**T1. No ticker and no side has its own better rule.** Nine scopes (IWM, QQQ, SPY, each also split
into up and down), three walk-forward choices in each (the stop, a leave-early rule, a skip rule),
each made from that scope's own earlier years: 27 comparisons, **none holds**. The nearest to a lead
is IWM on the up side with a 0.20 ATR stop (+0.004 ATR per day, z 1.5, ahead in 6 of 8 years). SPY
is worse with any other stop than its own (z -2.7).

**T2. No ticker needs its own model.** A model fitted on one ticker's own trades is worse than the
pooled model on that ticker in all six cases, clearly so for SPY (z -4.8 and -4.6). The three behave
alike, and pooling them is the better estimate.

**T3. The levels sit in the same place on all three.**

| | Median stop distance (ATR) | Median T1 distance (ATR) | T1 more than 0.60 ATR away | T1 reached | of the far ones | of the near ones | First mark reached | Stopped | R per trade |
|---|---|---|---|---|---|---|---|---|---|
| IWM | 0.40 | 0.41 | 28% | 34% | **7%** | 45% | 65% | 37% | -0.010 |
| QQQ | 0.38 | 0.43 | 30% | 33% | 12% | 42% | 64% | 39% | +0.080 |
| SPY | 0.38 | 0.43 | 30% | 36% | 13% | 46% | 64% | 38% | +0.107 |

**What is different about IWM, as far as the data shows.** Its stops, its target distances, its stop-out
rate and its near targets match the others. Its days run as far in ATR (median session range 0.82
ATR against 0.80 and 0.78). Two things differ. Its far targets are reached about half as often (7%
against 12% and 13%; by period 4%, 7%, 8% for IWM against 14% to 16%, 7% to 13%, 12% to 13% for the
others; z 3.1, found after looking, so a lead). And its winners give more back: trades that reached
T1 end at +0.85 R on IWM against +1.16 and +1.12, and at 0.33 ATR against 0.43 and 0.42. The loss on
IWM is all on the up side (-0.052 R per trade up, +0.026 down). None of the rules tried turns this
into a better IWM plan on years it was not chosen on.

**T4. A plan that changes with the day.** The big-day model sorts days correctly: on days it expected
to be big, T1 was reached 37% of the time against 30% on small days, T2 8% against 5%, the 1.00 ATR
mark 13% against 5%, and stop-outs fell from 42% to 32%. But R per trade was not higher on those days
(+0.039 against +0.091), and none of three day-dependent rules beats the ratchet: leave at the first
mark on small days (-0.024 R per day), leave at T1 on small days (-0.009), trade only the big third
(-0.069, z -2.1).

## Round six: the whole program again on cards built from the official daily bars

The cards for all ten years were rebuilt with production's daily bars, then every round was run
unchanged (`official-daily/`).

| | Study's cards | Official-daily cards |
|---|---|---|
| Sessions with a card | 2,483 | 2,491 |
| Production trades | 3,609 | 3,835 |
| T1 reached before the stop | 34.5% | 34.3% |
| First mark reached | 64.2% | 64.5% |
| Stopped at the first stop | 38.0% | 38.3% |
| R per day | +0.084 | +0.087 |
| Headline tests that hold, of 27 | 15 | 16 |

- **Every verdict stands.** 26 of 27 tests have the same answer. The one that moved is test 21
  (0.5 ATR above the open, known at 09:30): z 1.7 became z 2.1, and it still does not pass Holm.
- Round five on these cards: again 0 of 27 per-ticker comparisons hold; IWM's far T1s again 7%
  against 11%.
- One thing got worse: the 15 minute model's recalibrated bands are within 6.2 points, not 4.2. By
  the frozen bar it is ready on one build and not on the other, so it is **not ready**; it still
  sorts trades correctly.
- Limit: `market_data_daily` starts 2016-05-02 for these tickers, so the 2017 cards have less than
  a year of official daily history behind them (prior-year levels come from a partial 2016).

## The cause of the gap between the live card and the study's rebuilds

Asked on 2026-12-21 after the November check. Checked by rebuilding the nine late-slot sessions of
November four ways with the repo's own maps command, and comparing each to the stored live prices
(54 sides):

| Rebuild | Trigger equal to the cent | Stop | T1 | T2 | T3 |
|---|---|---|---|---|---|
| The study's (09:25, daily bars derived from minute bars) | 25 of 54 | 33 of 54 | 40 of 53 | 16 of 36 | 7 of 16 |
| The same at 09:20 | 25 | 33 | 40 | 16 | 7 |
| At the live row's own snapshot time, with its recorded print filter | 26 | 33 | 40 | 16 | 7 |
| The same, on production's official daily bars | 30 | 39 | **52 of 53** | **36 of 36** | 15 of 16 |

- **It is not the clock.** Moving the rebuild to 09:20 changes nothing.
- **It is the daily bars.** The study derives each day's close from the last regular-session minute
  bar. Production uses the official daily bar. They differ by a median 3 cents and on some days by a
  dollar or more (QQQ 2026-11-20: 610.04 against 608.45). Two things follow. Levels built on the
  close move. And the premarket bars carry stale prints at the official prior close (QQQ printed
  608.45 repeatedly from 07:00 to 07:41 on 11-23 while trading near 628): production knows the
  official close and filters them out; the study does not, and took 608.45 as the premarket low. That
  is every one of the 1 ATR trigger gaps on 11-23.
- With the official daily bars the trigger is within one cent on 37 of 54 sides and within 0.02 ATR
  on 49. One side is still far off (IWM 11-27 put, a half day). What is left is the live premarket
  snapshot against the stored bars, by cents.
- **How much it matters to the study's numbers.** Both ways over 2025-07-01 to 2026-12-07 (362
  sessions): the trigger is the same to the cent on 90% of sides and more than 0.15 ATR apart on 68
  of 2,172. Production's rules take 601 trades on the official-daily cards against 574 on the
  study's; T1 is reached on 37.4% against 36.6%, and R per trade is +0.121 against +0.112. So the
  study's rates stand to within about a point, and its cards lose about one trade in twenty to
  false far triggers.
- Done afterwards for all ten years: round six above.

## Limits

- The test years were used by earlier studies for other questions. Here each year's model saw only
  earlier years, so each prediction is out of sample by construction.
- Rounds two and three were designed after seeing the round before. Their rules were written before
  their own runs, and Holm covers all 24 tests.
- Missing readings were set to the training median with a flag. This is inside a model, not a
  displayed value.
- In D3 the thirds are ranked within each test year.
- The models are plain logistic regressions. They were not tuned.
- Everything is on rebuilt cards with the daily-bar flaw above, measured at about one point on the
  T1 rate.

## Reproduce

```
D=docs/superpowers/spikes/2026-12-21-experiment-program
python3 $D/build.py --maps <maps> --bars-dir <bars> --follow docs/superpowers/spikes/2026-12-21-follow-through/ledgers --vix <vix_daily.csv>
python3 $D/score.py
(cd $D && python3 score2.py)
(cd $D && python3 round3.py build --maps <maps> --bars-dir <bars> --vix <vix_daily.csv> && python3 round3.py score)
(cd $D && python3 round4.py && python3 round5.py)
# round six: the same with LAB_OUT=$D/official-daily FOLLOW_LEDGERS=$D/official-daily/follow, on maps built with --daily-dir
```
The scoring reads only the committed ledgers. Results: `results/results.md`,
`results/results-round-two.md`, `results/results-round-three.md`, `results/results-round-four.md`;
all 27 tests are in `results/tests-final.json`.
