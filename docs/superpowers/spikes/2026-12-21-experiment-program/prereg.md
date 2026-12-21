# Experiment program: better rates, predictability, stop-out advice, stops and distances. Rules frozen before any run

**Written:** 2026-12-21 11:20Z, before any command of this program was run.
**Asked for by:** the owner (06:00 ET): serious experiments across several hypotheses, validated by
walk-forward on history, before any spec. Done by 07:59 ET.
**Kind:** SPIKE. Analysis only. No production write, deploy or card change.

## Data and population

SPY, QQQ, IWM, 2017-01-03 to 2026-12-07, unadjusted one-minute bars, the 09:25 cards, clean touch
columns. No costs. The population is production's own trades (confirmed close, day-type filter,
structural stop): 3,609 trades. R is movement in stop distances; "ATR" is movement in the ticker's own
ATR for the day, used wherever stops of different sizes are compared.

## Walk-forward, the same for every experiment

For each test year 2019 to 2026 everything that is chosen or fitted uses only the years before it
(from 2017). Results are read on the eight test years together, and on 2024 to 2026 alone.
Differences are per session date (dates with no trade count as zero), standard error over dates.
A result **holds** when it is at least 1.96 standard errors better than the baseline over 2019 to
2026 **and** has the same sign on 2024 to 2026. Holm at 5% over the headline tests listed below.

## E1. Distance: can the hit rate of a level be predicted from how far away it is?

One row per trade and level ahead of the fill: card T1, T2, T3 and the marks 0.25, 0.50, 0.75 and 1.00
ATR past the trigger. Outcome: reached on or before the first stop bar. Four predictors of the
outcome, each walking forward:
- **Printed rate:** the level kind's rate in the earlier years (what a card would print today).
- **Random walk:** stop distance / (stop distance + level distance). No fitting.
- **Distance model:** logistic on the log of level distance over stop distance.
- **Distance plus:** the same with level distance in ATR, stop distance in ATR, entry minute and
  whether the level is a card target or a mark.
Measured by Brier score against the printed rate, and by calibration (predicted against actual in
five bands). Headline test 1: distance model against printed rate.
Also read: at the same predicted probability, are card targets reached more or less often than marks.

## E2. Stop-out advice at the entry: do indicators known at the fill predict the outcome?

Features at the fill: entry minute, stop distance in ATR, how far the fill is beyond the trigger in
ATR, T1 distance in ATR and in stop distances, gap in the trade's direction in ATR, premarket range
in ATR, session range so far in ATR, minutes from the trigger's first touch to the fill, the last 15
minutes' move in the trade's direction in ATR, opening volume ratio (first 5 minutes), 5 minute and
daily EMA position, with the prior day, FTFC, strength against SPY, VIX close of the prior day, side,
ticker. Outcomes: stopped at the first stop; T1 reached before the stop; first mark beyond the fill
reached; R above zero.
Two models per outcome, walking forward: a logistic regression (standardised, missing values set to
the training median with a flag) and gradient-boosted trees (depth 3). Measured by AUC and Brier
against the earlier years' base rate. Headline tests 2 to 5: the logistic model's Brier gain on each
outcome.
**As advice:** each test year's trades are split at the training predictions' terciles of stop risk.
Read: stop rate, T1 rate and R per trade in the high third against the low third. Headline test 6:
high-third stop rate less low-third. Headline test 7: R per day after dropping the high third,
against all trades.

## E3. Stops: is there a better stop distance?

Same entries and targets, ratchet exit, with the stop at 0.20, 0.30, 0.40, 0.50, 0.65, 0.80 and 1.00
ATR from the fill, and three clamps of the structural stop (never nearer than 0.25 ATR; never
further than 0.50 ATR; both). Measured in ATR per day, T1 reached before the stop, and share stopped
at the first stop. Walk-forward: each year uses the stop with the highest ATR per day in the earlier
years. Headline test 8: that against the structural stop in ATR per day. Also read: for trades that
reached T1, how far price went against them first, in ATR (the stop that would have kept 90% and 95%
of them).

## E4. Advice during the trade: does the first half hour say whether it will stop out?

At 5, 10, 15, 30 and 60 minutes after the fill, for trades still open with T1 not yet reached: the
current move in stop distances, the worst and best so far, T1 distance and stop distance in ATR.
Outcome: the first stop is hit before T1. Logistic model per checkpoint, walking forward; AUC and
Brier against the base rate. Headline test 9: Brier gain at 15 minutes.
**As a rule:** leave at the checkpoint (next bar's open) when the trade has no target yet and its
last close is at or below a threshold: checkpoints 5, 10, 15, 30; thresholds 0, -0.25 and -0.5 stop
distances; plus leave at 60 or 120 minutes if no target has been reached. Fourteen rules. Each year
uses the rule with the highest R per day in the earlier years. Headline test 10: that against the
ratchet in R per day.

## E5. Entry distance and time: are late or stretched entries worse?

Single rules, each a skip: fill more than 0.05, 0.10, 0.15 or 0.25 ATR beyond the trigger; entry
after 10:00, 10:30 or 11:00; stop distance under 0.15 or 0.25 ATR, or over 0.60 or 0.80 ATR; T1
nearer than 0.5 stop distances or further than 2 or 3. Read for each: trades dropped, T1 rate and R
per trade kept against dropped. Walk-forward: each year uses the rule with the highest R per day in
the earlier years (or no rule if none beats all trades). Headline test 11: that against all trades
in R per day. Headline test 12: the same for T1 rate of kept trades against all trades.

## What counts as better

A change is recommended only if its headline test holds. A predictor is recommended for printing
only if its Brier gain holds and its calibration bands are within 5 points of actual on 2024 to
2026. Everything else is reported as tried and not better.

## Round two, written after round one was read and before any round two command was run

Round one: the predictors hold (tests 1 to 4, 6, 9); no stop, early-exit or skip rule beats
production (tests 7, 8, 10, 11, 12). Round two asks whether the predictions can be turned into
something better, and how simple a printed version can be. Same data, same walk-forward, same
"holds" rule. Holm is taken over all eighteen headline tests of both rounds.

**R1. How simple can the printed T1 rate be?** Trades with a T1. Predictors of "T1 reached before
the stop", each from the earlier years only: one rate for all; the draft card spec's three buckets of
T1 distance in ATR (under 0.30, 0.30 to 0.60, over 0.60); four buckets of T1 distance in stop
distances (under 0.75, 0.75 to 1.5, 1.5 to 2.5, over 2.5); a two-way table (the three ATR buckets by
stop distance under 0.30, 0.30 to 0.50, over 0.50 ATR); the logistic model of E2. Brier on the test
years. Headline 13: the two-way table against the three ATR buckets. Headline 14: the logistic model
against the three ATR buckets. Also read: T1 reached by fifths of the logistic prediction.

**R2. A target chosen by the model.** For each trade the candidates are its levels ahead of the fill
(card T1 to T3 and the four marks) with the "distance plus" prediction of E1. Rule A: the furthest
level predicted at 50% or more (the nearest level if none). Rule B: the level with the highest
predicted probability times distance in ATR. The whole trade leaves at the chosen level, else at
the structural stop, else at the close. Read: how often the chosen level is reached, its median
distance, ATR per day and R per day. Headline 15: rule A against the ratchet in ATR per day.
Headline 16: rule B against the ratchet in ATR per day.

**R3. Leaving on the model's advice.** At the 15 minute checkpoint, a trade still open with no T1
leaves at the next bar's open when the E4 model's stop risk is 0.60 or more. Headline 17: that
against the ratchet in R per day. Also read: the same at 0.50 and 0.70, and at 30 minutes; and for
trades flagged at 0.60, how often they did stop and their R had they stayed.

**R4. Is the skill stable?** AUC of the entry stop model, the entry T1 model and the 15 minute
model by test year and by ticker. A description.

**R5. From the open, before any entry.** One row per level and day the level is ahead of the 09:30
open (trigger, T1 to T3, the four marks; both sides). Outcome: touched by the close. Predictors from
the earlier years: the level's printed rate; a logistic on the log of its distance from the open in
ATR; the same with the level's kind and side. Headline 18: the distance logistic against the printed
rate (Brier).

## Round three, written after round two was read and before any round three command was run

Rounds one and two: whether a level is reached and whether a trade stops out can be predicted; which
trade makes money cannot (test 5), and no rule built on the predictions beats production (tests 7,
8, 10, 11, 15, 16, 17). Round three asks the owner's other question: how far does price run, and can
that be known in advance. Same walk-forward and "holds" rule; Holm over all twenty-four tests.

**D1. How far the day runs, known before the open.** One row per ticker and session. Outcomes: the
session's range is 1 ATR or more; price travels 0.5 ATR or more above the open; the same below.
Inputs known at 09:30: the gap in ATR (signed and absolute), premarket range in ATR, where the open
sits in the premarket range, the prior session's range in ATR, VIX close of the prior day, day of the
week, ticker. A second set adds what is known at 09:35: the first five minutes' range and move in
ATR and the opening volume ratio. Logistic models, walking forward; Brier against the earlier years'
base rate. Headline 19: range of 1 ATR or more, inputs at the open. Headline 20: the same with the
09:35 inputs. Headline 21: 0.5 ATR above the open, inputs at the open (below the open is read beside
it).

**D2. From the open with the day's context.** The level-day rows of R5 with the D1 inputs at the
open added (gap and open position signed toward the level's side). Headline 22: that model against
R5's distance-only model (Brier).

**D3. Runners.** Production's trades. Outcome: the trade ends at 2 R or better under the ratchet;
also read: the 0.75 and 1.00 ATR marks reached before the stop. The E2 inputs, logistic, walking
forward. Headline 23: Brier gain on "2 R or better". Headline 24: movement in ATR per trade, the
third of test-year trades the model rates most likely to run less the third it rates least likely.

## Round four, written after round three was read and before any round four command was run

Three predictors hold on Brier and miss the calibration bar on 2024 to 2026: the level model of E1
(distance plus), the 15 minute model of E4, and the big-range day model of D1 at the open. Round four
tests one fix, walking forward: for each test year from 2021, an isotonic recalibration fitted only
on the model's own out-of-sample predictions for the earlier test years (2019 up to the year before)
is applied to that year's predictions. Read on 2021 to 2026: Brier of the recalibrated prediction
against the base rate (holds as before) and against the raw prediction; and the five bands on 2024
to 2026. **A predictor is ready to print when its gain over the base rate holds and every one of the
five bands on 2024 to 2026 is within 5 points.** Headline tests 25 to 27: the recalibrated gain over
the base rate for the three predictors. Holm over all twenty-seven.

## Round five, written after round four was read and before any round five command was run

Asked by the owner after the first report: go deeper, ticker by ticker. Everything so far pooled the
three tickers. Same data, walk-forward and "holds" rule. These are 30 more comparisons; they are
read with Holm inside this round, and a single ticker's result is a lead, not a finding, unless it
passes it.

**T1. Each ticker and each side on its own.** Nine scopes: IWM, QQQ, SPY, and each split into up and
down. In each scope, three walk-forward choices, each year from the scope's own earlier years:
the stop (the eleven of E3, in ATR per day), the leave-early rule (the fifteen of E4, in R per day),
the skip rule (the fourteen of E5 or none, in R per day). Each against production in that scope.
27 tests.

**T2. Does a ticker need its own model?** For "stopped at the first stop" and "T1 reached before the
stop": a model fitted on the ticker's own earlier trades against the pooled model, scored on that
ticker's test-year trades (Brier). A description.

**T3. Where each ticker's levels sit.** Per ticker: the stop's distance from the fill, T1's distance
in ATR and in stop distances, the share of T1s more than 0.60 ATR away, and the rate each is reached.
A description: it asks whether IWM's targets are simply placed further away.

**T4. A plan that changes with the day.** The big-range model of D1 with inputs at the open, walking
forward, splits each test year's trades into thirds by its training-year cut points. Read per third:
T1, T2 and the 0.75 and 1.00 ATR marks reached, and R per trade under the ratchet, out at T1 and out
at the first quarter mark. Three rules, each against the ratchet in R per day: (a) on small-range
days leave at the first quarter mark, otherwise the ratchet; (b) on small-range days leave at T1,
otherwise the ratchet; (c) trade only the big-range third. Headline tests: the three rules.

## Round six: the whole program again on cards built from the official daily bars

The cards are rebuilt for all ten years with production's daily bars (`market_data_daily`) in place
of daily bars derived from minute bars, the flaw found in the November check. Then the follow-through
ledgers, the program's ledgers and rounds one to four are run unchanged on those cards. Read: the
number of trades, T1 and first-mark rates, R per day, and each of the 27 headline tests beside its
first value. A test that held and no longer holds, or the reverse, is named.
