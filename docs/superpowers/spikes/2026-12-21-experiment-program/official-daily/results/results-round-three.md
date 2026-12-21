# Experiment program, round three: results

Rules: `prereg.md`, "Round three". Holm is over all twenty-four headline tests of the three rounds.

## All twenty-four headline tests

| # | Test | Effect, 2019 to 2026 | z | 2024 to 2026 | Holds | Passes Holm (24 tests) |
|---|---|---|---|---|---|---|
| 1 | E1 distance model against the printed rate (Brier gain) | +0.0075 | +4.01 | +0.0032 | **yes** | yes |
| 2 | E2 logistic model, stopped at the first stop (Brier gain) | +0.0164 | +5.41 | +0.0187 | **yes** | yes |
| 3 | E2 logistic model, t1 reached before the stop (Brier gain) | +0.0409 | +12.18 | +0.0366 | **yes** | yes |
| 4 | E2 logistic model, first mark beyond the fill reached (Brier gain) | +0.0115 | +4.48 | +0.0126 | **yes** | yes |
| 5 | E2 logistic model, r above zero (Brier gain) | +0.0009 | +0.48 | -0.0005 | no | no |
| 6 | E2 advice: stop rate, high-risk third less low-risk third | +27.9 pts | +14.13 | +29.8 pts | **yes** | yes |
| 7 | E2 advice: R per day after dropping the high-risk third | -0.0388 | -1.39 | -0.0436 | no | no |
| 8 | E3 walk-forward stop against the structural stop (ATR per day) | -0.0121 | -1.72 | -0.0126 | no | no |
| 9 | E4 in-trade model at 15 minutes (Brier gain) | +0.0430 | +11.78 | +0.0425 | **yes** | yes |
| 10 | E4 walk-forward early-exit rule against the ratchet (R per day) | -0.0200 | -1.44 | -0.0089 | no | no |
| 11 | E5 walk-forward skip rule against all trades (R per day) | -0.0209 | -1.27 | +0.0000 | no | no |
| 12 | E5 walk-forward skip rule: T1 rate, kept less dropped | +8.3 pts | +3.36 | -100.0 pts | no | yes |
| 13 | R1 two-way table against the card spec's three buckets (Brier gain) | +0.0023 | +1.54 | -0.0002 | no | no |
| 14 | R1 logistic model against the card spec's three buckets (Brier gain) | +0.0090 | +4.20 | +0.0076 | **yes** | yes |
| 15 | R2 rule a against the ratchet (ATR per day) | -0.0248 | -1.99 | -0.0407 | no | no |
| 16 | R2 rule b against the ratchet (ATR per day) | -0.0165 | -1.64 | -0.0370 | no | no |
| 17 | R3 leave at 15 minutes when the model's stop risk is 0.60 or more (R per day) | +0.0044 | +0.33 | +0.0142 | no | no |
| 18 | R5 from the open: distance model against the printed rate (Brier gain) | +0.0113 | +13.42 | +0.0127 | **yes** | yes |
| 19 | D1 range of 1 atr or more, inputs at 09:30 (Brier gain) | +0.0176 | +5.61 | +0.0115 | **yes** | yes |
| 20 | D1 range of 1 atr or more, inputs at 09:35 (Brier gain) | +0.0245 | +7.65 | +0.0201 | **yes** | yes |
| 21 | D1 0.5 atr or more above the open, inputs at 09:30 (Brier gain) | +0.0046 | +2.11 | +0.0046 | **yes** | no |
| 22 | D2 from the open: distance with the day's context against distance alone (Brier gain) | +0.0012 | +2.97 | +0.0008 | **yes** | yes |
| 23 | D3 runner model: ends at 2 R or better (Brier gain) | +0.0014 | +2.58 | +0.0018 | **yes** | no |
| 24 | D3 advice: ATR per trade, most-likely third less least-likely third | -0.0086 | -0.42 | +0.0094 | no | no |

## D1. How far the day runs, known in advance

7257 ticker-days. Median range 0.81 ATR; median travel above the open 0.35, below 0.36.

| Outcome | Inputs known at | Base rate | AUC | Brier, base rate | Brier, model | Gain | Gain 2024 to 2026 |
|---|---|---|---|---|---|---|---|
| Range of 1 ATR or more | 09:30 | 29.9% | 0.675 | 0.2100 | 0.1926 | +0.0176 (z +5.6) | +0.0115 |
| Range of 1 ATR or more | 09:35 | 29.9% | 0.700 | 0.2100 | 0.1857 | +0.0245 (z +7.6) | +0.0201 |
| 0.5 ATR or more above the open | 09:30 | 33.2% | 0.597 | 0.2218 | 0.2173 | +0.0046 (z +2.1) | +0.0046 |
| 0.5 ATR or more below the open | 09:30 | 36.2% | 0.564 | 0.2312 | 0.2290 | +0.0024 (z +1.6) | +0.0001 |
| 0.5 ATR or more above the open | 09:35 | 33.2% | 0.608 | 0.2218 | 0.2168 | +0.0052 (z +2.2) | +0.0059 |
| 0.5 ATR or more below the open | 09:35 | 36.2% | 0.579 | 0.2312 | 0.2272 | +0.0042 (z +2.7) | +0.0036 |

Range of 1 ATR or more, inputs at the open, by fifths of the prediction, 2024 to 2026:

| Predicted band | Ticker-days | Mean predicted | Actual | Actual less predicted (points) |
|---|---|---|---|---|
| 0.08 to 0.19 | 441 | 15.6% | 12.7% | -2.9 |
| 0.19 to 0.25 | 441 | 21.9% | 22.0% | +0.1 |
| 0.25 to 0.32 | 440 | 28.2% | 29.8% | +1.6 |
| 0.32 to 0.44 | 441 | 37.4% | 37.6% | +0.3 |
| 0.44 to 1.00 | 441 | 62.2% | 45.8% | -16.4 |

Largest standardised weights, range of 1 ATR or more, all years (a description): prior_range_atr +0.46, pre_range_atr +0.28, abs_gap_atr +0.24, gap_atr -0.17, dow_mon -0.14, dow_fri -0.10.

The plain reading, all years: the day's run by the size of the premarket range:

| Premarket range (ATR) | Ticker-days | Median session range (ATR) | Range of 1 ATR or more | Median travel above the open | below |
|---|---|---|---|---|---|
| 0.08 to 0.26 | 1378 | 0.66 | 17.2% | 0.30 | 0.28 |
| 0.26 to 0.35 | 1378 | 0.74 | 21.9% | 0.30 | 0.34 |
| 0.35 to 0.45 | 1377 | 0.79 | 27.8% | 0.35 | 0.35 |
| 0.45 to 0.62 | 1378 | 0.86 | 34.7% | 0.37 | 0.38 |
| 0.62 to 15.59 | 1378 | 0.97 | 48.0% | 0.44 | 0.43 |

By the prior day's VIX close:

| VIX | Ticker-days | Median session range (ATR) | Range of 1 ATR or more |
|---|---|---|---|
| 9.1 to 13.3 | 1453 | 0.79 | 28.1% |
| 13.3 to 16.0 | 1457 | 0.77 | 25.8% |
| 16.0 to 18.6 | 1446 | 0.80 | 29.8% |
| 18.6 to 22.9 | 1449 | 0.82 | 32.5% |
| 22.9 to 82.7 | 1452 | 0.86 | 36.4% |

## D2. From the open, with the day's context

| Predictor of a level touched by the close | Brier 2019 to 2026 | Brier 2024 to 2026 | AUC | Gain over distance alone |
|---|---|---|---|---|
| Distance from the open alone | 0.1262 | 0.1234 | 0.836 |  |
| Distance, gap toward the level, open's place in the premarket range, premarket range, prior range, VIX | 0.1248 | 0.1225 | 0.844 | +0.0012 (z +3.0); 2024 to 2026 +0.0008 |

Calibration of the context model on 2024 to 2026:

| Predicted band | Level-days | Mean predicted | Actual | Actual less predicted (points) |
|---|---|---|---|---|
| 0.01 to 0.06 | 3639 | 4.2% | 1.2% | -3.0 |
| 0.06 to 0.08 | 3638 | 6.7% | 3.8% | -2.9 |
| 0.08 to 0.10 | 3638 | 9.0% | 6.7% | -2.4 |
| 0.10 to 0.14 | 3638 | 12.1% | 10.8% | -1.3 |
| 0.14 to 0.20 | 3638 | 16.7% | 17.5% | +0.7 |
| 0.20 to 0.30 | 3638 | 24.2% | 26.7% | +2.5 |
| 0.30 to 0.51 | 3638 | 38.9% | 41.5% | +2.6 |
| 0.51 to 1.00 | 3638 | 75.2% | 70.5% | -4.7 |

## D3. Runners: can the trades that run be known at the entry?

| Outcome | Base rate | AUC | Brier gain over the base rate | Gain 2024 to 2026 |
|---|---|---|---|---|
| Ends at 2 R or better | 7.4% | 0.673 | +0.0014 (z +2.6) | +0.0018 |
| 0.75 ATR mark reached before the stop | 18.5% | 0.653 | +0.0047 (z +2.5) | +0.0053 |
| 1.00 ATR mark reached before the stop | 9.0% | 0.692 | +0.0020 (z +1.5) | +0.0022 |

Test-year trades by the model's rating (thirds within each year):

| Rated | Trades | Predicted runners | Actual runners | Stopped | R per trade | ATR per trade |
|---|---|---|---|---|---|---|
| least likely | 1065 | 2.3% | 3.1% | 24.1% | +0.065 | +0.030 |
| middle | 1063 | 6.7% | 7.2% | 38.8% | +0.028 | +0.007 |
| most likely | 1069 | 13.7% | 11.9% | 49.7% | +0.091 | +0.022 |

Most likely less least likely, ATR per trade: -0.009 (z -0.4); 2024 to 2026 +0.009.
