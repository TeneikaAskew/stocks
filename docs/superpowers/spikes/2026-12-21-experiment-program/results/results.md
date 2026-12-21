# Experiment program: results

Rules: `prereg.md`. 3,609 production trades, 2017 to 2026; every model and every choice for a test year uses only the years before it. Test years 2019 to 2026.

## The twelve headline tests

Positive is better than the baseline. Holds: z at least 1.96 and the same sign on 2024 to 2026.

| # | Test | Effect, 2019 to 2026 | z | 2024 to 2026 | Holds | Passes Holm |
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

## E1. Distance: predicting whether a level is reached before the stop

18009 level rows in the test years 2019 to 2026 (card T1 to T3 and the four quarter marks ahead of the fill). Brier score: lower is better; 0.25 is a coin flip.

| Predictor | Brier 2019 to 2026 | Brier 2024 to 2026 | AUC | Gain over the printed rate | Gain 2024 to 2026 |
|---|---|---|---|---|---|
| Printed rate (the level kind's rate in earlier years) | 0.1641 | 0.1695 | 0.759 |  |  |
| Random walk, no fitting | 0.1790 | 0.1895 | 0.792 | -0.0193 (z -7.8) | -0.0268 |
| Distance model | 0.1564 | 0.1647 | 0.792 | +0.0069 (z +3.7) | +0.0020 |
| Distance plus | 0.1506 | 0.1577 | 0.812 | +0.0131 (z +9.9) | +0.0100 |

Calibration of the printed rate on 2024 to 2026 (five bands of the prediction):

| Predicted band | Rows | Mean predicted | Actual | Actual less predicted (points) |
|---|---|---|---|---|
| 0.04 to 0.09 | 1455 | 7.5% | 9.2% | +1.7 |
| 0.10 to 0.18 | 1485 | 14.0% | 15.1% | +1.1 |
| 0.18 to 0.35 | 1139 | 28.9% | 29.5% | +0.6 |
| 0.35 to 0.36 | 1532 | 35.6% | 34.6% | -1.1 |
| 0.64 to 0.64 | 1114 | 64.0% | 63.8% | -0.2 |

Calibration of the distance model on 2024 to 2026 (five bands of the prediction):

| Predicted band | Rows | Mean predicted | Actual | Actual less predicted (points) |
|---|---|---|---|---|
| 0.01 to 0.11 | 1345 | 7.1% | 6.8% | -0.3 |
| 0.11 to 0.19 | 1345 | 15.1% | 15.0% | -0.1 |
| 0.19 to 0.31 | 1345 | 24.8% | 23.0% | -1.7 |
| 0.31 to 0.51 | 1345 | 39.8% | 37.1% | -2.7 |
| 0.51 to 1.00 | 1345 | 68.5% | 61.9% | -6.6 |

At the same distance, are card targets reached more often than plain ATR marks? Actual less the distance model's prediction:

| Level kind | Rows | Reached | Predicted from distance alone | Actual less predicted (points) |
|---|---|---|---|---|
| card | 5940 | 21.0% | 23.7% | -4.1 (z -6.2) |
| mark | 12069 | 31.5% | 32.7% | -2.8 (z -4.1) |

By level, test years:

| Level | Rows | Median distance (ATR) | Median distance in stop distances | Reached | Printed rate | Distance model | Random walk |
|---|---|---|---|---|---|---|---|
| M025 | 2976 | 0.20 | 0.49 | 63.9% | 63.3% | 60.9% | 66.7% |
| M050 | 3031 | 0.45 | 1.12 | 35.9% | 36.1% | 34.0% | 47.7% |
| M075 | 3031 | 0.70 | 1.76 | 18.2% | 18.7% | 21.4% | 37.1% |
| M100 | 3031 | 0.95 | 2.40 | 8.5% | 9.6% | 14.9% | 30.4% |
| T1 | 3027 | 0.43 | 1.16 | 33.9% | 35.5% | 34.5% | 46.9% |
| T2 | 1999 | 0.98 | 2.58 | 9.4% | 10.4% | 14.4% | 29.3% |
| T3 | 914 | 1.39 | 3.95 | 3.3% | 4.3% | 8.2% | 21.5% |

## E2. Stop-out advice at the entry: indicators known at the fill

20 inputs (list in the prereg). Each year's model is fitted on the years before it.

| Outcome | Model | Base rate | AUC | Brier, base rate | Brier, model | Gain | Gain 2024 to 2026 |
|---|---|---|---|---|---|---|---|
| Stopped at the first stop | logistic | 37.2% | 0.660 | 0.2345 | 0.2185 | +0.0172 (z +5.7) | +0.0193 |
| Stopped at the first stop | boosted trees | 37.2% | 0.643 | 0.2345 | 0.2232 | +0.0121 (z +3.8) | +0.0141 |
| T1 reached before the stop | logistic | 33.9% | 0.759 | 0.2245 | 0.1832 | +0.0395 (z +11.4) | +0.0328 |
| T1 reached before the stop | boosted trees | 33.9% | 0.743 | 0.2245 | 0.1916 | +0.0302 (z +7.5) | +0.0283 |
| First mark beyond the fill reached | logistic | 64.2% | 0.639 | 0.2299 | 0.2184 | +0.0122 (z +4.6) | +0.0123 |
| First mark beyond the fill reached | boosted trees | 64.2% | 0.615 | 0.2299 | 0.2236 | +0.0070 (z +2.5) | +0.0056 |
| R above zero | logistic | 38.6% | 0.568 | 0.2375 | 0.2361 | +0.0010 (z +0.5) | -0.0003 |
| R above zero | boosted trees | 38.6% | 0.552 | 0.2375 | 0.2403 | -0.0035 (z -1.4) | -0.0008 |

**As advice.** Test-year trades by the model's stop risk (thirds set on the training years):

| Stop-risk third | Trades | Predicted stop rate | Actual stop rate | T1 reached | R per trade | ATR per trade |
|---|---|---|---|---|---|---|
| low | 1080 | 22.6% | 22.8% | 43.1% | +0.031 | +0.015 |
| middle | 926 | 40.4% | 38.0% | 35.7% | +0.069 | +0.024 |
| high | 1025 | 58.0% | 51.6% | 22.4% | +0.082 | +0.018 |

High third less low third, stop rate: +28.8 points (z +14.3). Dropping the high third changes R per day by -0.042 (z -1.6); 2024 to 2026: -0.058.

Largest standardised weights of the stop model fitted on all years (a description; + means more stop-outs): risk_atr -0.82, entry_minute -0.36, range_so_far_atr +0.33, pre_range_atr +0.15, vix_prev +0.12, touch_to_fill +0.11, ext_atr -0.10, rs_spy -0.10.

## E3. Stops: other stop distances, same entries and targets, ratchet exit

ATR per day is movement in ATR summed per session date, all ten years.

| Stop | ATR per day | T1 before the stop | Stopped at the first stop | ATR per day less structural |
|---|---|---|---|---|
| Structural (production) | +0.0287 | 34.5% | 38.0% |  |
| 0.20 ATR from the fill | +0.0246 | 27.7% | 60.2% | -0.0041 (z -0.5) |
| 0.30 ATR from the fill | +0.0244 | 32.6% | 47.0% | -0.0042 (z -0.7) |
| 0.40 ATR from the fill | +0.0208 | 34.5% | 37.1% | -0.0079 (z -1.6) |
| 0.50 ATR from the fill | +0.0142 | 35.2% | 29.3% | -0.0144 (z -3.0) |
| 0.65 ATR from the fill | +0.0190 | 36.2% | 18.7% | -0.0096 (z -1.7) |
| 0.80 ATR from the fill | +0.0223 | 36.8% | 11.7% | -0.0064 (z -1.0) |
| 1.00 ATR from the fill | +0.0177 | 36.9% | 6.3% | -0.0109 (z -1.5) |
| Structural, never nearer than 0.25 ATR | +0.0271 | 34.7% | 36.7% | -0.0015 (z -1.1) |
| Structural, never further than 0.50 ATR | +0.0261 | 34.0% | 41.2% | -0.0026 (z -0.9) |
| Structural, kept between 0.25 and 0.50 ATR | +0.0245 | 34.2% | 40.0% | -0.0041 (z -1.3) |

Walk-forward (each year uses the stop with the most ATR per day in the earlier years): 2019 Structural (production) (+0.0000); 2020 0.80 ATR from the fill (+0.0053); 2021 0.80 ATR from the fill (-0.0553); 2022 0.20 ATR from the fill (+0.0176); 2023 0.30 ATR from the fill (-0.0496); 2024 Structural (production) (+0.0000); 2025 Structural (production) (+0.0000); 2026 Structural (production) (+0.0000). Together: -0.0103 ATR per day against structural (z -1.9), ahead in 2 of 8 years; 2024 to 2026 +0.0000.

Trades whose T1 was touched at some point in the session (1332 of 3609): how far price went against the fill before that, in ATR: median 0.09, 75% within 0.20, 90% within 0.33, 95% within 0.47. The structural stop sits a median 0.38 ATR from the fill (25% under 0.28, 75% under 0.52).

Production's trades by how far the structural stop is from the fill (fifths, all years):

| Stop distance (ATR) | Trades | Stopped | T1 reached | First mark reached | R per trade | ATR per trade |
|---|---|---|---|---|---|---|
| 0.09 to 0.26 | 722 | 57.3% | 25.1% | 49.0% | +0.090 | +0.020 |
| 0.26 to 0.34 | 722 | 45.8% | 30.3% | 62.2% | +0.089 | +0.026 |
| 0.34 to 0.43 | 721 | 35.2% | 35.9% | 64.6% | +0.044 | +0.016 |
| 0.43 to 0.56 | 722 | 31.3% | 38.6% | 69.0% | +0.029 | +0.015 |
| 0.57 to 2.07 | 722 | 20.2% | 42.7% | 76.0% | +0.037 | +0.021 |

## E4. Advice during the trade

Trades still open at the checkpoint with T1 not yet reached. Outcome: the first stop is hit before T1.

| Minutes after the fill | Open trades | Stopped before T1 | AUC | Brier, base rate | Brier, model | Gain | Gain 2024 to 2026 |
|---|---|---|---|---|---|---|---|
| 5 | 2958 | 37.6% | 0.703 | 0.2354 | 0.2066 | +0.0297 (z +9.4) | +0.0288 |
| 10 | 2838 | 37.6% | 0.731 | 0.2353 | 0.1971 | +0.0394 (z +11.1) | +0.0379 |
| 15 | 2730 | 37.3% | 0.754 | 0.2343 | 0.1898 | +0.0446 (z +12.4) | +0.0448 |
| 30 | 2396 | 34.8% | 0.762 | 0.2278 | 0.1818 | +0.0475 (z +11.1) | +0.0498 |
| 60 | 1986 | 30.6% | 0.780 | 0.2131 | 0.1649 | +0.0490 (z +11.2) | +0.0512 |

Calibration at 15 minutes, 2024 to 2026:

| Predicted band | Trades | Mean predicted | Actual | Actual less predicted (points) |
|---|---|---|---|---|
| 0.00 to 0.19 | 205 | 13.9% | 7.3% | -6.6 |
| 0.19 to 0.26 | 205 | 22.2% | 18.0% | -4.2 |
| 0.26 to 0.35 | 204 | 30.1% | 35.8% | +5.7 |
| 0.35 to 0.52 | 205 | 41.8% | 42.9% | +1.2 |
| 0.52 to 0.97 | 205 | 68.1% | 68.8% | +0.7 |

The plain reading at 15 minutes, test years: where the trade stands (in stop distances) and what followed:

| Move so far (R) | Trades | Stopped before T1 | Final R per trade under the ratchet |
|---|---|---|---|
| (-9.0, -0.5] | 243 | 77.8% | -0.653 |
| (-0.5, -0.25] | 365 | 56.7% | -0.384 |
| (-0.25, 0.0] | 734 | 38.3% | -0.121 |
| (0.0, 0.25] | 738 | 27.4% | +0.159 |
| (0.25, 0.5] | 398 | 23.1% | +0.578 |
| (0.5, 9.0] | 252 | 18.3% | +0.998 |

**As a rule**, all ten years:

| Rule | R per day | Trades above zero | R per day less the ratchet |
|---|---|---|---|
| Ratchet, no early exit | +0.084 | 37.8% |  |
| Leave at 5 min if at or below +0.00 R and no target yet | +0.042 | 23.1% | -0.042 (z -1.9) |
| Leave at 5 min if at or below -0.25 R and no target yet | +0.078 | 35.3% | -0.006 (z -0.6) |
| Leave at 5 min if at or below -0.50 R and no target yet | +0.069 | 37.2% | -0.015 (z -2.3) |
| Leave at 10 min if at or below +0.00 R and no target yet | +0.063 | 24.3% | -0.021 (z -1.1) |
| Leave at 10 min if at or below -0.25 R and no target yet | +0.070 | 33.8% | -0.014 (z -1.2) |
| Leave at 10 min if at or below -0.50 R and no target yet | +0.081 | 37.0% | -0.003 (z -0.5) |
| Leave at 15 min if at or below +0.00 R and no target yet | +0.080 | 25.9% | -0.004 (z -0.2) |
| Leave at 15 min if at or below -0.25 R and no target yet | +0.081 | 33.8% | -0.003 (z -0.3) |
| Leave at 15 min if at or below -0.50 R and no target yet | +0.082 | 36.9% | -0.002 (z -0.3) |
| Leave at 30 min if at or below +0.00 R and no target yet | +0.077 | 27.5% | -0.007 (z -0.5) |
| Leave at 30 min if at or below -0.25 R and no target yet | +0.079 | 33.7% | -0.005 (z -0.6) |
| Leave at 30 min if at or below -0.50 R and no target yet | +0.087 | 36.7% | +0.003 (z +0.6) |
| Leave at 60 min if no target yet | +0.056 | 42.7% | -0.028 (z -1.2) |
| Leave at 120 min if no target yet | +0.029 | 39.6% | -0.055 (z -3.0) |

Walk-forward: 2019 Leave at 5 min if at or below -0.25 R and no target yet (-0.036); 2020 Leave at 10 min if at or below +0.00 R and no target yet (-0.080); 2021 Leave at 30 min if at or below -0.25 R and no target yet (-0.002); 2022 Leave at 30 min if at or below -0.25 R and no target yet (+0.021); 2023 Leave at 30 min if at or below +0.00 R and no target yet (-0.047); 2024 Leave at 30 min if at or below -0.50 R and no target yet (-0.012); 2025 Leave at 30 min if at or below -0.50 R and no target yet (+0.005); 2026 Leave at 30 min if at or below -0.50 R and no target yet (+0.017). Together: -0.017 R per day against the ratchet (z -1.3), ahead in 3 of 8 years; 2024 to 2026 +0.003.

## E5. Entry distance and time: single skip rules

All ten years. "Dropped" are the trades the rule skips.

| Skip when | Dropped | T1 kept | T1 dropped | Stopped kept | Stopped dropped | R per trade kept | R per trade dropped | Kept less dropped | R per day change |
|---|---|---|---|---|---|---|---|---|---|
| Fill more than 0.05 ATR beyond the trigger | 1792 | 28.9% | 40.2% | 41.8% | 34.2% | +0.067 | +0.049 | +0.018 (z +0.5) | -0.035 (z -1.6) |
| Fill more than 0.10 ATR beyond the trigger | 817 | 30.9% | 47.0% | 40.7% | 28.8% | +0.063 | +0.042 | +0.021 (z +0.5) | -0.014 (z -1.1) |
| Fill more than 0.15 ATR beyond the trigger | 340 | 32.3% | 55.6% | 39.7% | 21.5% | +0.055 | +0.088 | -0.033 (z -0.6) | -0.012 (z -1.4) |
| Fill more than 0.25 ATR beyond the trigger | 67 | 34.0% | 61.2% | 38.4% | 17.9% | +0.059 | +0.007 | +0.052 (z +0.5) | -0.000 (z -0.1) |
| Entry after 10:00 | 725 | 35.2% | 31.7% | 40.2% | 29.1% | +0.059 | +0.051 | +0.008 (z +0.2) | -0.015 (z -1.2) |
| Entry after 10:30 | 147 | 34.5% | 34.7% | 38.9% | 17.7% | +0.060 | +0.012 | +0.048 (z +0.7) | -0.001 (z -0.2) |
| Entry after 11:00 | 50 | 34.4% | 44.0% | 38.4% | 12.0% | +0.056 | +0.153 | -0.096 (z -0.8) | -0.003 (z -1.1) |
| Stop nearer than 0.15 ATR | 76 | 34.9% | 15.8% | 37.3% | 71.1% | +0.059 | -0.014 | +0.073 (z +0.3) | +0.000 (z +0.1) |
| Stop nearer than 0.25 ATR | 630 | 36.9% | 23.3% | 33.4% | 59.5% | +0.053 | +0.080 | -0.026 (z -0.4) | -0.020 (z -1.1) |
| Stop further than 0.60 ATR | 606 | 33.1% | 41.6% | 41.5% | 20.5% | +0.068 | +0.005 | +0.063 (z +1.6) | -0.001 (z -0.1) |
| Stop further than 0.80 ATR | 187 | 34.2% | 40.6% | 39.3% | 13.9% | +0.062 | -0.019 | +0.081 (z +1.6) | +0.001 (z +0.4) |
| T1 nearer than 0.5 stop distances | 484 | 29.5% | 66.9% | 41.2% | 17.6% | +0.064 | +0.019 | +0.045 (z +1.1) | -0.004 (z -0.5) |
| T1 further than 2 stop distances | 822 | 41.6% | 10.5% | 34.4% | 50.0% | +0.052 | +0.079 | -0.027 (z -0.5) | -0.026 (z -1.4) |
| T1 further than 3 stop distances | 390 | 38.0% | 5.9% | 35.8% | 56.2% | +0.054 | +0.093 | -0.039 (z -0.5) | -0.015 (z -1.1) |

Walk-forward: 2019 T1 further than 3 stop distances (-0.000); 2020 Stop nearer than 0.25 ATR (-0.009); 2021 Stop nearer than 0.25 ATR (+0.004); 2022 Stop nearer than 0.25 ATR (-0.092); 2023 Stop further than 0.60 ATR (-0.043); 2024 Fill more than 0.25 ATR beyond the trigger (+0.006); 2025 Fill more than 0.25 ATR beyond the trigger (-0.002); 2026 Fill more than 0.25 ATR beyond the trigger (-0.010). Together: -0.018 R per day against taking every trade (z -1.2); 2024 to 2026 -0.002. T1 reached: kept 34.5% (2685 trades), dropped 29.5% (346).
