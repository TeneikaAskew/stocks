# Experiment program, round four: walk-forward recalibration

Rules: `prereg.md`, "Round four". Test years 2021 to 2026; each year's recalibration is fitted on the model's out-of-sample predictions for the earlier test years.

| Predictor | Recalibrated gain over the base rate | Recalibrated against raw | Worst band before (points) | Worst band after (points) | Ready to print |
|---|---|---|---|---|---|
| At the fill: a level reached before the stop (E1, distance plus) | +0.0480 (z +21.9) | +0.0001 (z +0.5) | 3.3 | 2.8 | **yes** |
| 15 minutes in: stopped before T1 (E4) | +0.0426 (z +9.7) | -0.0011 (z -1.4) | 6.6 | 4.2 | **yes** |
| At the open: session range of 1 ATR or more (D1) | +0.0133 (z +4.6) | -0.0001 (z -0.0) | 16.7 | 6.8 | no |

Headline tests 25 to 27 hold: [25, 26, 27]; pass Holm over all 27: [25, 26, 27]. Tests holding overall: 15 of 27; passing Holm: 14.

### At the fill: a level reached before the stop (E1, distance plus): bands on 2024 to 2026 after recalibration

| Predicted band | Rows | Mean predicted | Actual | Actual less predicted (points) |
|---|---|---|---|---|
| 0.00 to 0.06 | 1346 | 3.0% | 5.2% | +2.2 |
| 0.06 to 0.15 | 1367 | 10.4% | 13.2% | +2.8 |
| 0.16 to 0.31 | 1358 | 22.8% | 23.7% | +0.9 |
| 0.31 to 0.53 | 1316 | 40.4% | 37.8% | -2.6 |
| 0.53 to 1.00 | 1338 | 65.6% | 64.6% | -1.0 |

### 15 minutes in: stopped before T1 (E4): bands on 2024 to 2026 after recalibration

| Predicted band | Rows | Mean predicted | Actual | Actual less predicted (points) |
|---|---|---|---|---|
| 0.00 to 0.17 | 238 | 12.4% | 9.2% | -3.1 |
| 0.17 to 0.27 | 175 | 18.5% | 17.1% | -1.4 |
| 0.27 to 0.38 | 209 | 31.2% | 35.4% | +4.2 |
| 0.39 to 0.45 | 202 | 43.6% | 44.6% | +0.9 |
| 0.53 to 1.00 | 200 | 68.4% | 69.0% | +0.6 |

### At the open: session range of 1 ATR or more (D1): bands on 2024 to 2026 after recalibration

| Predicted band | Rows | Mean predicted | Actual | Actual less predicted (points) |
|---|---|---|---|---|
| 0.00 to 0.20 | 451 | 16.4% | 12.4% | -4.0 |
| 0.20 to 0.24 | 526 | 23.2% | 23.4% | +0.2 |
| 0.24 to 0.27 | 387 | 25.7% | 31.5% | +5.8 |
| 0.28 to 0.36 | 401 | 31.9% | 38.7% | +6.8 |
| 0.38 to 1.00 | 435 | 51.5% | 45.5% | -6.0 |
