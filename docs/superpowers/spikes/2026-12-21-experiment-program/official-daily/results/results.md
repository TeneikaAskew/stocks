# Experiment program: results

Rules: `prereg.md`. 3,609 production trades, 2017 to 2026; every model and every choice for a test year uses only the years before it. Test years 2019 to 2026.

## The twelve headline tests

Positive is better than the baseline. Holds: z at least 1.96 and the same sign on 2024 to 2026.

| # | Test | Effect, 2019 to 2026 | z | 2024 to 2026 | Holds | Passes Holm |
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

## E1. Distance: predicting whether a level is reached before the stop

19029 level rows in the test years 2019 to 2026 (card T1 to T3 and the four quarter marks ahead of the fill). Brier score: lower is better; 0.25 is a coin flip.

| Predictor | Brier 2019 to 2026 | Brier 2024 to 2026 | AUC | Gain over the printed rate | Gain 2024 to 2026 |
|---|---|---|---|---|---|
| Printed rate (the level kind's rate in earlier years) | 0.1649 | 0.1698 | 0.758 |  |  |
| Random walk, no fitting | 0.1778 | 0.1861 | 0.795 | -0.0176 (z -7.2) | -0.0238 |
| Distance model | 0.1565 | 0.1637 | 0.795 | +0.0075 (z +4.0) | +0.0032 |
| Distance plus | 0.1509 | 0.1572 | 0.813 | +0.0136 (z +10.4) | +0.0110 |

Calibration of the printed rate on 2024 to 2026 (five bands of the prediction):

| Predicted band | Rows | Mean predicted | Actual | Actual less predicted (points) |
|---|---|---|---|---|
| 0.04 to 0.09 | 1541 | 7.7% | 9.3% | +1.6 |
| 0.10 to 0.18 | 1554 | 14.1% | 15.2% | +1.1 |
| 0.19 to 0.34 | 1182 | 28.7% | 29.8% | +1.1 |
| 0.34 to 0.36 | 1590 | 35.7% | 34.9% | -0.8 |
| 0.64 to 0.65 | 1154 | 64.5% | 64.0% | -0.5 |

Calibration of the distance model on 2024 to 2026 (five bands of the prediction):

| Predicted band | Rows | Mean predicted | Actual | Actual less predicted (points) |
|---|---|---|---|---|
| 0.01 to 0.11 | 1405 | 6.8% | 5.6% | -1.2 |
| 0.11 to 0.19 | 1404 | 14.7% | 14.9% | +0.2 |
| 0.19 to 0.30 | 1404 | 24.0% | 23.5% | -0.5 |
| 0.30 to 0.50 | 1404 | 39.1% | 38.1% | -1.0 |
| 0.50 to 1.00 | 1404 | 68.0% | 62.2% | -5.8 |

At the same distance, are card targets reached more often than plain ATR marks? Actual less the distance model's prediction:

| Level kind | Rows | Reached | Predicted from distance alone | Actual less predicted (points) |
|---|---|---|---|---|
| card | 6309 | 20.9% | 23.4% | -4.0 (z -6.2) |
| mark | 12720 | 31.8% | 32.9% | -2.7 (z -4.0) |

By level, test years:

| Level | Rows | Median distance (ATR) | Median distance in stop distances | Reached | Printed rate | Distance model | Random walk |
|---|---|---|---|---|---|---|---|
| M025 | 3135 | 0.20 | 0.50 | 64.3% | 64.0% | 61.2% | 66.7% |
| M050 | 3195 | 0.45 | 1.14 | 36.2% | 36.4% | 34.2% | 47.6% |
| M075 | 3195 | 0.70 | 1.78 | 18.5% | 19.0% | 21.6% | 37.0% |
| M100 | 3195 | 0.95 | 2.42 | 9.0% | 9.8% | 14.9% | 30.3% |
| T1 | 3192 | 0.43 | 1.18 | 33.8% | 35.1% | 34.3% | 46.5% |
| T2 | 2131 | 1.00 | 2.63 | 9.7% | 10.5% | 14.3% | 28.9% |
| T3 | 986 | 1.43 | 4.03 | 3.3% | 4.1% | 8.0% | 21.2% |

## E2. Stop-out advice at the entry: indicators known at the fill

20 inputs (list in the prereg). Each year's model is fitted on the years before it.

| Outcome | Model | Base rate | AUC | Brier, base rate | Brier, model | Gain | Gain 2024 to 2026 |
|---|---|---|---|---|---|---|---|
| Stopped at the first stop | logistic | 37.5% | 0.657 | 0.2352 | 0.2199 | +0.0164 (z +5.4) | +0.0187 |
| Stopped at the first stop | boosted trees | 37.5% | 0.643 | 0.2352 | 0.2230 | +0.0125 (z +4.1) | +0.0146 |
| T1 reached before the stop | logistic | 33.8% | 0.765 | 0.2240 | 0.1810 | +0.0409 (z +12.2) | +0.0366 |
| T1 reached before the stop | boosted trees | 33.8% | 0.752 | 0.2240 | 0.1882 | +0.0324 (z +8.3) | +0.0319 |
| First mark beyond the fill reached | logistic | 64.6% | 0.633 | 0.2290 | 0.2185 | +0.0115 (z +4.5) | +0.0126 |
| First mark beyond the fill reached | boosted trees | 64.6% | 0.622 | 0.2290 | 0.2208 | +0.0085 (z +3.2) | +0.0085 |
| R above zero | logistic | 38.6% | 0.566 | 0.2377 | 0.2367 | +0.0009 (z +0.5) | -0.0005 |
| R above zero | boosted trees | 38.6% | 0.555 | 0.2377 | 0.2408 | -0.0035 (z -1.5) | +0.0007 |

**As advice.** Test-year trades by the model's stop risk (thirds set on the training years):

| Stop-risk third | Trades | Predicted stop rate | Actual stop rate | T1 reached | R per trade | ATR per trade |
|---|---|---|---|---|---|---|
| low | 1121 | 21.9% | 23.6% | 44.1% | +0.046 | +0.024 |
| middle | 979 | 40.0% | 37.8% | 36.2% | +0.069 | +0.024 |
| high | 1097 | 58.2% | 51.5% | 21.1% | +0.071 | +0.011 |

High third less low third, stop rate: +27.9 points (z +14.1). Dropping the high third changes R per day by -0.039 (z -1.4); 2024 to 2026: -0.044.

Largest standardised weights of the stop model fitted on all years (a description; + means more stop-outs): risk_atr -0.84, entry_minute -0.33, range_so_far_atr +0.32, pre_range_atr +0.14, vix_prev +0.14, ema5_with_missing +0.14, ext_atr -0.12, ftfc_aligned +0.10.

## E3. Stops: other stop distances, same entries and targets, ratchet exit

ATR per day is movement in ATR summed per session date, all ten years.

| Stop | ATR per day | T1 before the stop | Stopped at the first stop | ATR per day less structural |
|---|---|---|---|---|
| Structural (production) | +0.0310 | 34.3% | 38.3% |  |
| 0.20 ATR from the fill | +0.0292 | 27.3% | 60.3% | -0.0018 (z -0.2) |
| 0.30 ATR from the fill | +0.0282 | 32.4% | 47.1% | -0.0028 (z -0.5) |
| 0.40 ATR from the fill | +0.0252 | 34.4% | 37.1% | -0.0058 (z -1.2) |
| 0.50 ATR from the fill | +0.0196 | 35.1% | 29.0% | -0.0114 (z -2.3) |
| 0.65 ATR from the fill | +0.0204 | 36.0% | 18.9% | -0.0106 (z -1.9) |
| 0.80 ATR from the fill | +0.0270 | 36.6% | 11.7% | -0.0040 (z -0.6) |
| 1.00 ATR from the fill | +0.0216 | 36.6% | 6.4% | -0.0094 (z -1.3) |
| Structural, never nearer than 0.25 ATR | +0.0286 | 34.4% | 37.2% | -0.0024 (z -1.9) |
| Structural, never further than 0.50 ATR | +0.0290 | 33.7% | 41.4% | -0.0020 (z -0.7) |
| Structural, kept between 0.25 and 0.50 ATR | +0.0266 | 33.9% | 40.3% | -0.0044 (z -1.4) |

Walk-forward (each year uses the stop with the most ATR per day in the earlier years): 2019 Structural (production) (+0.0000); 2020 0.80 ATR from the fill (+0.0238); 2021 0.80 ATR from the fill (-0.0561); 2022 0.20 ATR from the fill (+0.0209); 2023 0.20 ATR from the fill (-0.0477); 2024 0.20 ATR from the fill (-0.0368); 2025 Structural (production) (+0.0000); 2026 Structural (production) (+0.0000). Together: -0.0121 ATR per day against structural (z -1.7), ahead in 2 of 8 years; 2024 to 2026 -0.0126.

Trades whose T1 was touched at some point in the session (1407 of 3835): how far price went against the fill before that, in ATR: median 0.10, 75% within 0.20, 90% within 0.33, 95% within 0.45. The structural stop sits a median 0.38 ATR from the fill (25% under 0.28, 75% under 0.52).

Production's trades by how far the structural stop is from the fill (fifths, all years):

| Stop distance (ATR) | Trades | Stopped | T1 reached | First mark reached | R per trade | ATR per trade |
|---|---|---|---|---|---|---|
| 0.08 to 0.26 | 767 | 58.0% | 23.6% | 49.8% | +0.075 | +0.015 |
| 0.26 to 0.34 | 767 | 44.9% | 30.8% | 61.9% | +0.081 | +0.024 |
| 0.34 to 0.43 | 767 | 35.9% | 36.2% | 66.4% | +0.060 | +0.024 |
| 0.43 to 0.56 | 767 | 32.3% | 36.6% | 67.5% | +0.005 | +0.002 |
| 0.56 to 2.67 | 767 | 20.2% | 44.2% | 77.1% | +0.062 | +0.036 |

## E4. Advice during the trade

Trades still open at the checkpoint with T1 not yet reached. Outcome: the first stop is hit before T1.

| Minutes after the fill | Open trades | Stopped before T1 | AUC | Brier, base rate | Brier, model | Gain | Gain 2024 to 2026 |
|---|---|---|---|---|---|---|---|
| 5 | 3120 | 38.0% | 0.694 | 0.2364 | 0.2093 | +0.0281 (z +8.9) | +0.0261 |
| 10 | 3005 | 38.0% | 0.724 | 0.2363 | 0.2009 | +0.0362 (z +10.3) | +0.0346 |
| 15 | 2890 | 37.8% | 0.747 | 0.2355 | 0.1930 | +0.0430 (z +11.8) | +0.0425 |
| 30 | 2547 | 35.1% | 0.759 | 0.2285 | 0.1832 | +0.0467 (z +10.9) | +0.0469 |
| 60 | 2114 | 31.1% | 0.775 | 0.2151 | 0.1674 | +0.0488 (z +11.2) | +0.0467 |

Calibration at 15 minutes, 2024 to 2026:

| Predicted band | Trades | Mean predicted | Actual | Actual less predicted (points) |
|---|---|---|---|---|
| 0.00 to 0.20 | 214 | 14.6% | 6.5% | -8.1 |
| 0.20 to 0.27 | 213 | 23.1% | 21.1% | -1.9 |
| 0.27 to 0.36 | 214 | 31.0% | 37.9% | +6.8 |
| 0.36 to 0.52 | 213 | 42.9% | 44.6% | +1.7 |
| 0.52 to 0.97 | 214 | 68.8% | 66.4% | -2.5 |

The plain reading at 15 minutes, test years: where the trade stands (in stop distances) and what followed:

| Move so far (R) | Trades | Stopped before T1 | Final R per trade under the ratchet |
|---|---|---|---|
| (-9.0, -0.5] | 267 | 76.4% | -0.624 |
| (-0.5, -0.25] | 392 | 57.1% | -0.396 |
| (-0.25, 0.0] | 775 | 38.6% | -0.122 |
| (0.0, 0.25] | 768 | 27.5% | +0.160 |
| (0.25, 0.5] | 414 | 24.2% | +0.575 |
| (0.5, 9.0] | 274 | 19.3% | +0.991 |

**As a rule**, all ten years:

| Rule | R per day | Trades above zero | R per day less the ratchet |
|---|---|---|---|
| Ratchet, no early exit | +0.087 | 37.6% |  |
| Leave at 5 min if at or below +0.00 R and no target yet | +0.046 | 23.0% | -0.041 (z -1.9) |
| Leave at 5 min if at or below -0.25 R and no target yet | +0.080 | 35.0% | -0.007 (z -0.7) |
| Leave at 5 min if at or below -0.50 R and no target yet | +0.073 | 37.0% | -0.014 (z -2.2) |
| Leave at 10 min if at or below +0.00 R and no target yet | +0.060 | 23.9% | -0.027 (z -1.3) |
| Leave at 10 min if at or below -0.25 R and no target yet | +0.066 | 33.5% | -0.020 (z -1.6) |
| Leave at 10 min if at or below -0.50 R and no target yet | +0.084 | 36.7% | -0.003 (z -0.5) |
| Leave at 15 min if at or below +0.00 R and no target yet | +0.083 | 25.8% | -0.004 (z -0.2) |
| Leave at 15 min if at or below -0.25 R and no target yet | +0.085 | 33.6% | -0.002 (z -0.2) |
| Leave at 15 min if at or below -0.50 R and no target yet | +0.083 | 36.6% | -0.004 (z -0.6) |
| Leave at 30 min if at or below +0.00 R and no target yet | +0.079 | 27.5% | -0.008 (z -0.5) |
| Leave at 30 min if at or below -0.25 R and no target yet | +0.083 | 33.5% | -0.003 (z -0.3) |
| Leave at 30 min if at or below -0.50 R and no target yet | +0.091 | 36.6% | +0.004 (z +0.7) |
| Leave at 60 min if no target yet | +0.068 | 42.9% | -0.019 (z -0.8) |
| Leave at 120 min if no target yet | +0.043 | 40.2% | -0.044 (z -2.3) |

Walk-forward: 2019 Leave at 5 min if at or below -0.25 R and no target yet (-0.066); 2020 Leave at 60 min if no target yet (-0.051); 2021 Leave at 30 min if at or below -0.25 R and no target yet (+0.001); 2022 Leave at 30 min if at or below -0.25 R and no target yet (+0.026); 2023 Leave at 30 min if at or below -0.25 R and no target yet (-0.043); 2024 Leave at 30 min if at or below -0.25 R and no target yet (-0.036); 2025 Leave at 30 min if at or below -0.50 R and no target yet (-0.003); 2026 Leave at 30 min if at or below -0.50 R and no target yet (+0.015). Together: -0.020 R per day against the ratchet (z -1.4), ahead in 3 of 8 years; 2024 to 2026 -0.009.

## E5. Entry distance and time: single skip rules

All ten years. "Dropped" are the trades the rule skips.

| Skip when | Dropped | T1 kept | T1 dropped | Stopped kept | Stopped dropped | R per trade kept | R per trade dropped | Kept less dropped | R per day change |
|---|---|---|---|---|---|---|---|---|---|
| Fill more than 0.05 ATR beyond the trigger | 1907 | 28.5% | 40.2% | 41.9% | 34.6% | +0.065 | +0.048 | +0.017 (z +0.4) | -0.037 (z -1.6) |
| Fill more than 0.10 ATR beyond the trigger | 874 | 30.5% | 47.3% | 41.1% | 28.7% | +0.051 | +0.074 | -0.022 (z -0.5) | -0.026 (z -1.8) |
| Fill more than 0.15 ATR beyond the trigger | 369 | 32.2% | 53.7% | 40.0% | 22.0% | +0.050 | +0.114 | -0.064 (z -1.1) | -0.017 (z -1.8) |
| Fill more than 0.25 ATR beyond the trigger | 74 | 33.8% | 58.1% | 38.6% | 18.9% | +0.056 | +0.082 | -0.027 (z -0.3) | -0.002 (z -0.8) |
| Entry after 10:00 | 754 | 35.1% | 30.9% | 40.4% | 29.4% | +0.062 | +0.032 | +0.031 (z +0.7) | -0.010 (z -0.8) |
| Entry after 10:30 | 153 | 34.4% | 32.0% | 39.1% | 19.0% | +0.058 | +0.014 | +0.045 (z +0.6) | -0.001 (z -0.2) |
| Entry after 11:00 | 54 | 34.2% | 40.7% | 38.6% | 13.0% | +0.055 | +0.121 | -0.066 (z -0.6) | -0.003 (z -0.9) |
| Stop nearer than 0.15 ATR | 75 | 34.6% | 17.3% | 37.6% | 69.3% | +0.056 | +0.066 | -0.010 (z -0.0) | -0.002 (z -0.3) |
| Stop nearer than 0.25 ATR | 670 | 36.8% | 22.5% | 33.8% | 59.1% | +0.050 | +0.085 | -0.035 (z -0.5) | -0.023 (z -1.2) |
| Stop further than 0.60 ATR | 612 | 32.8% | 42.3% | 41.7% | 20.3% | +0.062 | +0.026 | +0.036 (z +0.9) | -0.007 (z -0.7) |
| Stop further than 0.80 ATR | 195 | 33.9% | 41.5% | 39.6% | 12.3% | +0.059 | +0.002 | +0.057 (z +1.1) | -0.000 (z -0.0) |
| T1 nearer than 0.5 stop distances | 499 | 29.0% | 69.3% | 41.5% | 16.4% | +0.055 | +0.067 | -0.013 (z -0.3) | -0.013 (z -1.8) |
| T1 further than 2 stop distances | 899 | 41.9% | 9.6% | 34.6% | 50.3% | +0.055 | +0.060 | -0.005 (z -0.1) | -0.022 (z -1.2) |
| T1 further than 3 stop distances | 427 | 37.9% | 5.6% | 36.1% | 55.5% | +0.052 | +0.094 | -0.042 (z -0.5) | -0.016 (z -1.2) |

Walk-forward: 2019 Stop nearer than 0.25 ATR (-0.004); 2020 Stop nearer than 0.25 ATR (-0.017); 2021 Stop nearer than 0.25 ATR (+0.014); 2022 Stop nearer than 0.25 ATR (-0.115); 2023 Stop further than 0.60 ATR (-0.045); 2024 no rule (+0.000); 2025 no rule (+0.000); 2026 no rule (+0.000). Together: -0.021 R per day against taking every trade (z -1.3); 2024 to 2026 +0.000. T1 reached: kept 34.7% (2830 trades), dropped 26.4% (367).
