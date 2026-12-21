# Experiment program, round two: results

Rules: `prereg.md`, "Round two". Holm is over all eighteen headline tests of both rounds.

## All eighteen headline tests

| # | Test | Effect, 2019 to 2026 | z | 2024 to 2026 | Holds | Passes Holm (18 tests) |
|---|---|---|---|---|---|---|
| 1 | E1 distance model against the printed rate (Brier gain) | +0.0069 | +3.67 | +0.0020 | **yes** | yes |
| 2 | E2 logistic model, stopped at the first stop (Brier gain) | +0.0172 | +5.69 | +0.0193 | **yes** | yes |
| 3 | E2 logistic model, t1 reached before the stop (Brier gain) | +0.0395 | +11.45 | +0.0328 | **yes** | yes |
| 4 | E2 logistic model, first mark beyond the fill reached (Brier gain) | +0.0122 | +4.58 | +0.0123 | **yes** | yes |
| 5 | E2 logistic model, r above zero (Brier gain) | +0.0010 | +0.52 | -0.0003 | no | no |
| 6 | E2 advice: stop rate, high-risk third less low-risk third | +28.8 pts | +14.29 | +27.8 pts | **yes** | yes |
| 7 | E2 advice: R per day after dropping the high-risk third | -0.0423 | -1.57 | -0.0578 | no | no |
| 8 | E3 walk-forward stop against the structural stop (ATR per day) | -0.0103 | -1.86 | +0.0000 | no | no |
| 9 | E4 in-trade model at 15 minutes (Brier gain) | +0.0446 | +12.40 | +0.0448 | **yes** | yes |
| 10 | E4 walk-forward early-exit rule against the ratchet (R per day) | -0.0171 | -1.31 | +0.0030 | no | no |
| 11 | E5 walk-forward skip rule against all trades (R per day) | -0.0183 | -1.18 | -0.0019 | no | no |
| 12 | E5 walk-forward skip rule: T1 rate, kept less dropped | +5.0 pts | +1.90 | -38.2 pts | no | no |
| 13 | R1 two-way table against the card spec's three buckets (Brier gain) | +0.0024 | +1.50 | -0.0025 | no | no |
| 14 | R1 logistic model against the card spec's three buckets (Brier gain) | +0.0089 | +4.03 | +0.0048 | **yes** | yes |
| 15 | R2 rule a against the ratchet (ATR per day) | -0.0232 | -2.00 | -0.0445 | no | no |
| 16 | R2 rule b against the ratchet (ATR per day) | -0.0163 | -1.72 | -0.0397 | no | no |
| 17 | R3 leave at 15 minutes when the model's stop risk is 0.60 or more (R per day) | -0.0038 | -0.30 | +0.0152 | no | no |
| 18 | R5 from the open: distance model against the printed rate (Brier gain) | +0.0119 | +13.94 | +0.0126 | **yes** | yes |

## R1. How simple can the printed T1 rate be?

3027 trades with a T1 in the test years.

| Predictor of T1 reached before the stop | Brier 2019 to 2026 | Brier 2024 to 2026 | AUC | Gain over the three ATR buckets | Gain 2024 to 2026 |
|---|---|---|---|---|---|
| One rate for every T1 | 0.2246 | 0.2264 | 0.488 |  |  |
| Three buckets of T1 distance in ATR (the draft card spec) | 0.1924 | 0.1950 | 0.713 |  |  |
| Four buckets of T1 distance in stop distances | 0.1929 | 0.2025 | 0.719 | -0.0020 (z -0.7) | -0.0112 |
| Two-way table: T1 distance in ATR by stop distance in ATR | 0.1890 | 0.1960 | 0.739 | +0.0024 (z +1.5) | -0.0025 |
| Logistic model, 20 inputs | 0.1833 | 0.1886 | 0.759 | +0.0089 (z +4.0) | +0.0048 |

The two-way table on the test years (printed from earlier years, then what happened):

| T1 distance (ATR) | Stop distance (ATR) | Trades | Printed | Actual 2019 to 2026 | 2024 to 2026 (trades: actual) |
|---|---|---|---|---|---|
| 0.30 to 0.60 | (-inf, 0.3] | 410 | 23.8% | 27.3% | 128: 30.5% |
| 0.30 to 0.60 | (0.3, 0.5] | 548 | 34.6% | 36.1% | 198: 39.9% |
| 0.30 to 0.60 | (0.5, inf] | 331 | 49.5% | 45.3% | 152: 38.8% |
| over 0.60 | (-inf, 0.3] | 257 | 9.8% | 8.9% | 71: 8.5% |
| over 0.60 | (0.3, 0.5] | 371 | 10.5% | 9.7% | 135: 10.4% |
| over 0.60 | (0.5, inf] | 286 | 13.0% | 11.5% | 146: 13.0% |
| under 0.30 | (-inf, 0.3] | 190 | 46.0% | 42.6% | 53: 49.1% |
| under 0.30 | (0.3, 0.5] | 354 | 65.7% | 58.2% | 130: 53.8% |
| under 0.30 | (0.5, inf] | 280 | 70.6% | 67.1% | 125: 65.6% |

T1 reached by fifths of the logistic prediction, 2019 to 2026:

| Predicted band | Trades | Mean predicted | Actual | Actual less predicted (points) |
|---|---|---|---|---|
| 0.00 to 0.11 | 606 | 4.4% | 6.3% | +1.9 |
| 0.11 to 0.28 | 605 | 19.5% | 19.0% | -0.5 |
| 0.28 to 0.41 | 605 | 34.4% | 37.7% | +3.2 |
| 0.41 to 0.55 | 605 | 48.2% | 44.0% | -4.2 |
| 0.55 to 0.93 | 606 | 66.5% | 62.7% | -3.8 |

T1 reached by fifths of the logistic prediction, 2024 to 2026:

| Predicted band | Trades | Mean predicted | Actual | Actual less predicted (points) |
|---|---|---|---|---|
| 0.00 to 0.12 | 228 | 5.5% | 7.9% | +2.4 |
| 0.12 to 0.29 | 227 | 20.5% | 21.1% | +0.6 |
| 0.29 to 0.41 | 228 | 34.8% | 38.2% | +3.4 |
| 0.41 to 0.54 | 227 | 47.7% | 42.7% | -5.0 |
| 0.54 to 0.93 | 228 | 65.9% | 63.2% | -2.7 |

## R2. A target chosen by the model, the whole trade leaving there

Ratchet on the same test years: +0.0283 ATR per day, +0.091 R per day.

| Target | Trades | Target reached | Predicted | Median distance (ATR) | Most chosen | ATR per day | ATR per day less the ratchet | R per day less the ratchet | ATR per day less the ratchet, 2024 to 2026 |
|---|---|---|---|---|---|---|---|---|---|
| Rule A: the furthest level predicted at 50% or more | 3031 | 58.6% | 60.3% | 0.22 | M025 68%, T1 22%, M050 10% | +0.0051 | -0.0232 (z -2.0) | -0.066 (z -2.2) | -0.0445 |
| Rule B: the level with the most probability times distance | 3031 | 39.3% | 40.0% | 0.41 | M050 53%, T1 30%, M025 11% | +0.0121 | -0.0163 (z -1.7) | -0.052 (z -2.1) | -0.0397 |
| For reference: always the 0.25 ATR mark | 2976 | 63.9% | 65.6% | 0.20 | M025 100% | +0.0069 | -0.0214 (z -1.7) | -0.063 (z -2.0) | -0.0394 |
| For reference: always card T1 | 3027 | 33.9% | 35.8% | 0.43 | T1 100% | +0.0098 | -0.0185 (z -2.4) | -0.049 (z -2.7) | -0.0305 |

## R3. Leaving on the model's advice

| Checkpoint (min) | Leave when stop risk is at least | Trades flagged | Of those, stopped before T1 | Their R if they stay | Their R if they leave | R per day against the ratchet | 2024 to 2026 |
|---|---|---|---|---|---|---|---|
| 15 | 0.50 | 690 | 66.1% | -0.372 | -0.379 | -0.002 (z -0.2) | +0.016 |
| 15 | 0.60 | 433 | 74.1% | -0.473 | -0.490 | -0.004 (z -0.3) | +0.015 |
| 15 | 0.70 | 266 | 81.2% | -0.642 | -0.584 | +0.008 (z +0.9) | +0.010 |
| 30 | 0.50 | 622 | 65.3% | -0.410 | -0.419 | -0.003 (z -0.2) | -0.005 |
| 30 | 0.60 | 428 | 72.4% | -0.555 | -0.510 | +0.010 (z +1.0) | -0.004 |
| 30 | 0.70 | 276 | 76.8% | -0.624 | -0.579 | +0.006 (z +0.9) | -0.014 |

## R4. Is the skill stable? AUC by test year and by ticker (0.50 is no skill)

| Model | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 | IWM | QQQ | SPY |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Entry: stopped at the first stop | 0.70 | 0.62 | 0.65 | 0.62 | 0.67 | 0.70 | 0.68 | 0.64 | 0.67 | 0.65 | 0.67 |
| Entry: T1 reached before the stop | 0.77 | 0.75 | 0.80 | 0.78 | 0.73 | 0.79 | 0.70 | 0.75 | 0.79 | 0.74 | 0.75 |
| 15 minutes in: stopped before T1 | 0.77 | 0.73 | 0.76 | 0.73 | 0.73 | 0.76 | 0.80 | 0.75 | 0.75 | 0.76 | 0.75 |

## R5. From the open, before any entry: will the level be touched by the close?

74318 level-days in the test years (trigger, T1 to T3 and the four marks, both sides, ahead of the open).

| Predictor | Brier 2019 to 2026 | Brier 2024 to 2026 | AUC | Gain over the printed rate | Gain 2024 to 2026 |
|---|---|---|---|---|---|
| Printed rate (the level's rate in earlier years) | 0.1365 | 0.1351 | 0.799 |  |  |
| Distance from the open | 0.1250 | 0.1227 | 0.836 | +0.0119 (z +13.9) | +0.0126 |
| Distance, level kind and side | 0.1242 | 0.1218 | 0.838 | +0.0128 (z +18.0) | +0.0136 |

Calibration of the distance model on 2024 to 2026:

| Predicted band | Level-days | Mean predicted | Actual | Actual less predicted (points) |
|---|---|---|---|---|
| 0.01 to 0.06 | 3596 | 4.2% | 2.1% | -2.1 |
| 0.06 to 0.08 | 3595 | 6.8% | 4.3% | -2.5 |
| 0.08 to 0.10 | 3595 | 8.9% | 7.4% | -1.5 |
| 0.10 to 0.13 | 3596 | 11.6% | 10.4% | -1.2 |
| 0.13 to 0.19 | 3595 | 15.7% | 15.4% | -0.3 |
| 0.19 to 0.27 | 3595 | 22.7% | 26.0% | +3.3 |
| 0.27 to 0.48 | 3595 | 36.2% | 40.3% | +4.1 |
| 0.48 to 1.00 | 3596 | 71.7% | 69.8% | -2.0 |

By distance from the open, 2024 to 2026:

| Distance from the open (ATR) | Level-days | Touched | Distance model | Printed rate |
|---|---|---|---|---|
| (0.0, 0.1] | 840 | 88.7% | 95.2% | 66.8% |
| (0.1, 0.25] | 1601 | 70.6% | 73.0% | 63.3% |
| (0.25, 0.5] | 4331 | 44.8% | 41.4% | 43.8% |
| (0.5, 0.75] | 5390 | 24.4% | 21.8% | 28.2% |
| (0.75, 1.0] | 5505 | 12.2% | 12.9% | 17.4% |
| (1.0, 1.5] | 8278 | 5.6% | 7.7% | 10.0% |
| (1.5, 99.0] | 2818 | 1.9% | 3.9% | 8.1% |
