# Experiment program, round four: walk-forward recalibration

Rules: `prereg.md`, "Round four". Test years 2021 to 2026; each year's recalibration is fitted on the model's out-of-sample predictions for the earlier test years.

| Predictor | Recalibrated gain over the base rate | Recalibrated against raw | Worst band before (points) | Worst band after (points) | Ready to print |
|---|---|---|---|---|---|
| At the fill: a level reached before the stop (E1, distance plus) | +0.0487 (z +22.8) | +0.0001 (z +0.4) | 2.7 | 3.2 | **yes** |
| 15 minutes in: stopped before T1 (E4) | +0.0395 (z +9.1) | -0.0017 (z -2.2) | 8.1 | 6.2 | no |
| At the open: session range of 1 ATR or more (D1) | +0.0131 (z +4.6) | +0.0001 (z +0.1) | 16.4 | 6.1 | no |

Headline tests 25 to 27 hold: [25, 26, 27]; pass Holm over all 27: [25, 26, 27]. Tests holding overall: 16 of 27; passing Holm: 15.

### At the fill: a level reached before the stop (E1, distance plus): bands on 2024 to 2026 after recalibration

| Predicted band | Rows | Mean predicted | Actual | Actual less predicted (points) |
|---|---|---|---|---|
| 0.00 to 0.06 | 1451 | 3.0% | 4.7% | +1.7 |
| 0.07 to 0.16 | 1409 | 10.4% | 13.6% | +3.2 |
| 0.16 to 0.30 | 1437 | 23.2% | 24.3% | +1.1 |
| 0.31 to 0.53 | 1345 | 40.9% | 38.4% | -2.5 |
| 0.53 to 1.00 | 1379 | 65.1% | 65.3% | +0.2 |

### 15 minutes in: stopped before T1 (E4): bands on 2024 to 2026 after recalibration

| Predicted band | Rows | Mean predicted | Actual | Actual less predicted (points) |
|---|---|---|---|---|
| 0.00 to 0.21 | 216 | 12.7% | 6.5% | -6.2 |
| 0.21 to 0.25 | 214 | 22.7% | 23.4% | +0.6 |
| 0.25 to 0.42 | 218 | 32.9% | 38.5% | +5.7 |
| 0.43 to 0.49 | 219 | 44.5% | 42.5% | -2.1 |
| 0.50 to 1.00 | 201 | 68.6% | 67.7% | -1.0 |

### At the open: session range of 1 ATR or more (D1): bands on 2024 to 2026 after recalibration

| Predicted band | Rows | Mean predicted | Actual | Actual less predicted (points) |
|---|---|---|---|---|
| 0.00 to 0.19 | 443 | 16.2% | 12.4% | -3.8 |
| 0.19 to 0.25 | 446 | 22.6% | 23.5% | +1.0 |
| 0.25 to 0.27 | 457 | 26.3% | 29.1% | +2.8 |
| 0.28 to 0.37 | 417 | 31.0% | 37.2% | +6.1 |
| 0.37 to 1.00 | 441 | 51.7% | 46.3% | -5.5 |
