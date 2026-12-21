# Experiment program, round two: results

Rules: `prereg.md`, "Round two". Holm is over all eighteen headline tests of both rounds.

## All eighteen headline tests

| # | Test | Effect, 2019 to 2026 | z | 2024 to 2026 | Holds | Passes Holm (18 tests) |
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

## R1. How simple can the printed T1 rate be?

3192 trades with a T1 in the test years.

| Predictor of T1 reached before the stop | Brier 2019 to 2026 | Brier 2024 to 2026 | AUC | Gain over the three ATR buckets | Gain 2024 to 2026 |
|---|---|---|---|---|---|
| One rate for every T1 | 0.2242 | 0.2278 | 0.490 |  |  |
| Three buckets of T1 distance in ATR (the draft card spec) | 0.1902 | 0.1952 | 0.724 |  |  |
| Four buckets of T1 distance in stop distances | 0.1909 | 0.2000 | 0.725 | -0.0021 (z -0.8) | -0.0070 |
| Two-way table: T1 distance in ATR by stop distance in ATR | 0.1867 | 0.1937 | 0.745 | +0.0023 (z +1.5) | -0.0002 |
| Logistic model, 20 inputs | 0.1810 | 0.1869 | 0.765 | +0.0090 (z +4.2) | +0.0076 |

The two-way table on the test years (printed from earlier years, then what happened):

| T1 distance (ATR) | Stop distance (ATR) | Trades | Printed | Actual 2019 to 2026 | 2024 to 2026 (trades: actual) |
|---|---|---|---|---|---|
| 0.30 to 0.60 | (-inf, 0.3] | 429 | 24.2% | 28.7% | 136: 30.1% |
| 0.30 to 0.60 | (0.3, 0.5] | 575 | 36.2% | 37.6% | 205: 42.0% |
| 0.30 to 0.60 | (0.5, inf] | 340 | 47.3% | 45.0% | 152: 41.4% |
| over 0.60 | (-inf, 0.3] | 278 | 7.3% | 6.8% | 75: 8.0% |
| over 0.60 | (0.3, 0.5] | 407 | 10.6% | 9.1% | 148: 8.8% |
| over 0.60 | (0.5, inf] | 301 | 13.4% | 11.3% | 137: 12.4% |
| under 0.30 | (-inf, 0.3] | 205 | 47.6% | 43.4% | 59: 45.8% |
| under 0.30 | (0.3, 0.5] | 383 | 64.1% | 56.7% | 152: 54.6% |
| under 0.30 | (0.5, inf] | 274 | 72.7% | 70.1% | 117: 66.7% |

T1 reached by fifths of the logistic prediction, 2019 to 2026:

| Predicted band | Trades | Mean predicted | Actual | Actual less predicted (points) |
|---|---|---|---|---|
| 0.00 to 0.11 | 639 | 4.1% | 5.5% | +1.4 |
| 0.11 to 0.27 | 638 | 19.4% | 19.7% | +0.3 |
| 0.27 to 0.41 | 638 | 34.1% | 36.2% | +2.1 |
| 0.41 to 0.55 | 638 | 48.2% | 43.4% | -4.8 |
| 0.55 to 0.93 | 639 | 66.1% | 64.3% | -1.8 |

T1 reached by fifths of the logistic prediction, 2024 to 2026:

| Predicted band | Trades | Mean predicted | Actual | Actual less predicted (points) |
|---|---|---|---|---|
| 0.00 to 0.13 | 237 | 5.3% | 7.2% | +1.9 |
| 0.13 to 0.29 | 236 | 20.7% | 22.5% | +1.7 |
| 0.29 to 0.41 | 236 | 34.6% | 35.6% | +1.0 |
| 0.41 to 0.54 | 236 | 47.9% | 46.2% | -1.7 |
| 0.54 to 0.92 | 236 | 65.8% | 64.0% | -1.8 |

## R2. A target chosen by the model, the whole trade leaving there

Ratchet on the same test years: +0.0317 ATR per day, +0.099 R per day.

| Target | Trades | Target reached | Predicted | Median distance (ATR) | Most chosen | ATR per day | ATR per day less the ratchet | R per day less the ratchet | ATR per day less the ratchet, 2024 to 2026 |
|---|---|---|---|---|---|---|---|---|---|
| Rule A: the furthest level predicted at 50% or more | 3195 | 59.0% | 60.6% | 0.22 | M025 67%, T1 22%, M050 10% | +0.0069 | -0.0248 (z -2.0) | -0.061 (z -1.9) | -0.0407 |
| Rule B: the level with the most probability times distance | 3195 | 39.7% | 40.3% | 0.41 | M050 53%, T1 32%, M025 10% | +0.0152 | -0.0165 (z -1.6) | -0.047 (z -1.9) | -0.0370 |
| For reference: always the 0.25 ATR mark | 3135 | 64.3% | 66.0% | 0.20 | M025 100% | +0.0075 | -0.0242 (z -1.9) | -0.059 (z -1.8) | -0.0414 |
| For reference: always card T1 | 3192 | 33.8% | 35.7% | 0.43 | T1 100% | +0.0090 | -0.0227 (z -2.8) | -0.054 (z -2.8) | -0.0318 |

## R3. Leaving on the model's advice

| Checkpoint (min) | Leave when stop risk is at least | Trades flagged | Of those, stopped before T1 | Their R if they stay | Their R if they leave | R per day against the ratchet | 2024 to 2026 |
|---|---|---|---|---|---|---|---|
| 15 | 0.50 | 752 | 65.0% | -0.350 | -0.370 | -0.008 (z -0.4) | +0.009 |
| 15 | 0.60 | 495 | 73.3% | -0.487 | -0.470 | +0.004 (z +0.3) | +0.014 |
| 15 | 0.70 | 285 | 79.6% | -0.614 | -0.576 | +0.005 (z +0.6) | +0.014 |
| 30 | 0.50 | 682 | 64.8% | -0.385 | -0.404 | -0.006 (z -0.4) | -0.014 |
| 30 | 0.60 | 476 | 72.5% | -0.558 | -0.493 | +0.016 (z +1.5) | -0.000 |
| 30 | 0.70 | 310 | 76.5% | -0.621 | -0.561 | +0.009 (z +1.2) | -0.012 |

## R4. Is the skill stable? AUC by test year and by ticker (0.50 is no skill)

| Model | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 | IWM | QQQ | SPY |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Entry: stopped at the first stop | 0.70 | 0.62 | 0.64 | 0.60 | 0.67 | 0.68 | 0.66 | 0.65 | 0.66 | 0.65 | 0.65 |
| Entry: T1 reached before the stop | 0.77 | 0.78 | 0.81 | 0.77 | 0.73 | 0.79 | 0.72 | 0.76 | 0.79 | 0.74 | 0.76 |
| 15 minutes in: stopped before T1 | 0.77 | 0.73 | 0.74 | 0.73 | 0.73 | 0.73 | 0.78 | 0.77 | 0.75 | 0.76 | 0.73 |

## R5. From the open, before any entry: will the level be touched by the close?

76914 level-days in the test years (trigger, T1 to T3 and the four marks, both sides, ahead of the open).

| Predictor | Brier 2019 to 2026 | Brier 2024 to 2026 | AUC | Gain over the printed rate | Gain 2024 to 2026 |
|---|---|---|---|---|---|
| Printed rate (the level's rate in earlier years) | 0.1371 | 0.1358 | 0.800 |  |  |
| Distance from the open | 0.1262 | 0.1234 | 0.836 | +0.0113 (z +13.4) | +0.0127 |
| Distance, level kind and side | 0.1254 | 0.1226 | 0.837 | +0.0121 (z +17.5) | +0.0135 |

Calibration of the distance model on 2024 to 2026:

| Predicted band | Level-days | Mean predicted | Actual | Actual less predicted (points) |
|---|---|---|---|---|
| 0.01 to 0.06 | 3639 | 4.2% | 2.0% | -2.3 |
| 0.06 to 0.08 | 3638 | 6.9% | 4.2% | -2.7 |
| 0.08 to 0.10 | 3638 | 9.1% | 7.5% | -1.6 |
| 0.10 to 0.14 | 3638 | 11.9% | 10.7% | -1.1 |
| 0.14 to 0.19 | 3638 | 16.2% | 15.9% | -0.3 |
| 0.19 to 0.28 | 3638 | 23.4% | 26.6% | +3.1 |
| 0.28 to 0.49 | 3638 | 37.3% | 41.4% | +4.1 |
| 0.49 to 1.00 | 3638 | 72.9% | 70.2% | -2.7 |

By distance from the open, 2024 to 2026:

| Distance from the open (ATR) | Level-days | Touched | Distance model | Printed rate |
|---|---|---|---|---|
| (0.0, 0.1] | 887 | 89.2% | 95.3% | 67.8% |
| (0.1, 0.25] | 1661 | 70.6% | 73.5% | 64.1% |
| (0.25, 0.5] | 4458 | 44.9% | 41.9% | 43.8% |
| (0.5, 0.75] | 5467 | 24.5% | 22.1% | 27.9% |
| (0.75, 1.0] | 5566 | 12.3% | 13.1% | 17.1% |
| (1.0, 1.5] | 8204 | 5.6% | 7.8% | 9.8% |
| (1.5, 99.0] | 2862 | 1.6% | 3.9% | 7.7% |
