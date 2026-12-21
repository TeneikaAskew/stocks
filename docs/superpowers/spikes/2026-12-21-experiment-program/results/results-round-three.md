# Experiment program, round three: results

Rules: `prereg.md`, "Round three". Holm is over all twenty-four headline tests of the three rounds.

## All twenty-four headline tests

| # | Test | Effect, 2019 to 2026 | z | 2024 to 2026 | Holds | Passes Holm (24 tests) |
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
| 19 | D1 range of 1 atr or more, inputs at 09:30 (Brier gain) | +0.0170 | +5.41 | +0.0109 | **yes** | yes |
| 20 | D1 range of 1 atr or more, inputs at 09:35 (Brier gain) | +0.0234 | +7.29 | +0.0199 | **yes** | yes |
| 21 | D1 0.5 atr or more above the open, inputs at 09:30 (Brier gain) | +0.0036 | +1.67 | +0.0043 | no | no |
| 22 | D2 from the open: distance with the day's context against distance alone (Brier gain) | +0.0012 | +3.06 | +0.0008 | **yes** | yes |
| 23 | D3 runner model: ends at 2 R or better (Brier gain) | +0.0012 | +2.04 | +0.0017 | **yes** | no |
| 24 | D3 advice: ATR per trade, most-likely third less least-likely third | +0.0053 | +0.27 | +0.0227 | no | no |

## D1. How far the day runs, known in advance

7044 ticker-days. Median range 0.80 ATR; median travel above the open 0.34, below 0.35.

| Outcome | Inputs known at | Base rate | AUC | Brier, base rate | Brier, model | Gain | Gain 2024 to 2026 |
|---|---|---|---|---|---|---|---|
| Range of 1 ATR or more | 09:30 | 29.4% | 0.673 | 0.2080 | 0.1918 | +0.0170 (z +5.4) | +0.0109 |
| Range of 1 ATR or more | 09:35 | 29.4% | 0.698 | 0.2080 | 0.1853 | +0.0234 (z +7.3) | +0.0199 |
| 0.5 ATR or more above the open | 09:30 | 32.7% | 0.592 | 0.2203 | 0.2170 | +0.0036 (z +1.7) | +0.0043 |
| 0.5 ATR or more below the open | 09:30 | 36.1% | 0.562 | 0.2308 | 0.2291 | +0.0021 (z +1.4) | -0.0002 |
| 0.5 ATR or more above the open | 09:35 | 32.7% | 0.603 | 0.2203 | 0.2164 | +0.0041 (z +1.7) | +0.0056 |
| 0.5 ATR or more below the open | 09:35 | 36.1% | 0.576 | 0.2308 | 0.2273 | +0.0039 (z +2.4) | +0.0033 |

Range of 1 ATR or more, inputs at the open, by fifths of the prediction, 2024 to 2026:

| Predicted band | Ticker-days | Mean predicted | Actual | Actual less predicted (points) |
|---|---|---|---|---|
| 0.08 to 0.19 | 440 | 15.2% | 12.5% | -2.7 |
| 0.19 to 0.25 | 440 | 21.7% | 21.6% | -0.1 |
| 0.25 to 0.32 | 440 | 28.1% | 31.4% | +3.2 |
| 0.32 to 0.44 | 440 | 37.4% | 37.3% | -0.2 |
| 0.44 to 1.00 | 440 | 62.6% | 45.9% | -16.7 |

Largest standardised weights, range of 1 ATR or more, all years (a description): prior_range_atr +0.44, pre_range_atr +0.30, abs_gap_atr +0.22, gap_atr -0.18, dow_mon -0.15, dow_fri -0.10.

The plain reading, all years: the day's run by the size of the premarket range:

| Premarket range (ATR) | Ticker-days | Median session range (ATR) | Range of 1 ATR or more | Median travel above the open | below |
|---|---|---|---|---|---|
| 0.08 to 0.27 | 1312 | 0.66 | 16.3% | 0.30 | 0.28 |
| 0.27 to 0.36 | 1311 | 0.75 | 21.9% | 0.30 | 0.34 |
| 0.36 to 0.46 | 1311 | 0.77 | 26.2% | 0.34 | 0.34 |
| 0.46 to 0.64 | 1311 | 0.85 | 33.7% | 0.38 | 0.38 |
| 0.64 to 15.61 | 1312 | 0.98 | 48.5% | 0.44 | 0.43 |

By the prior day's VIX close:

| VIX | Ticker-days | Median session range (ATR) | Range of 1 ATR or more |
|---|---|---|---|
| 9.1 to 13.3 | 1413 | 0.78 | 27.0% |
| 13.3 to 15.9 | 1410 | 0.76 | 25.2% |
| 15.9 to 18.4 | 1404 | 0.80 | 30.1% |
| 18.5 to 22.7 | 1409 | 0.81 | 31.8% |
| 22.7 to 82.7 | 1408 | 0.85 | 35.3% |

## D2. From the open, with the day's context

| Predictor of a level touched by the close | Brier 2019 to 2026 | Brier 2024 to 2026 | AUC | Gain over distance alone |
|---|---|---|---|---|
| Distance from the open alone | 0.1250 | 0.1227 | 0.836 |  |
| Distance, gap toward the level, open's place in the premarket range, premarket range, prior range, VIX | 0.1237 | 0.1218 | 0.844 | +0.0012 (z +3.1); 2024 to 2026 +0.0008 |

Calibration of the context model on 2024 to 2026:

| Predicted band | Level-days | Mean predicted | Actual | Actual less predicted (points) |
|---|---|---|---|---|
| 0.01 to 0.06 | 3596 | 4.3% | 1.3% | -3.0 |
| 0.06 to 0.08 | 3595 | 6.7% | 3.6% | -3.1 |
| 0.08 to 0.10 | 3595 | 9.0% | 6.5% | -2.5 |
| 0.10 to 0.14 | 3596 | 12.1% | 10.8% | -1.3 |
| 0.14 to 0.20 | 3595 | 16.6% | 16.9% | +0.3 |
| 0.20 to 0.29 | 3595 | 23.8% | 26.1% | +2.3 |
| 0.29 to 0.50 | 3595 | 38.2% | 40.4% | +2.2 |
| 0.50 to 1.00 | 3596 | 74.3% | 69.9% | -4.4 |

## D3. Runners: can the trades that run be known at the entry?

| Outcome | Base rate | AUC | Brier gain over the base rate | Gain 2024 to 2026 |
|---|---|---|---|---|
| Ends at 2 R or better | 7.2% | 0.674 | +0.0012 (z +2.0) | +0.0017 |
| 0.75 ATR mark reached before the stop | 18.2% | 0.645 | +0.0025 (z +1.2) | +0.0063 |
| 1.00 ATR mark reached before the stop | 8.5% | 0.685 | +0.0021 (z +1.7) | +0.0027 |

Test-year trades by the model's rating (thirds within each year):

| Rated | Trades | Predicted runners | Actual runners | Stopped | R per trade | ATR per trade |
|---|---|---|---|---|---|---|
| least likely | 1011 | 2.2% | 2.1% | 24.9% | +0.030 | +0.014 |
| middle | 1007 | 6.3% | 8.6% | 38.2% | +0.069 | +0.023 |
| most likely | 1013 | 14.0% | 11.0% | 48.4% | +0.081 | +0.019 |

Most likely less least likely, ATR per trade: +0.005 (z +0.3); 2024 to 2026 +0.023.
