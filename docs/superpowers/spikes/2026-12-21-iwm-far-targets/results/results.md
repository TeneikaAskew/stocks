# IWM's far targets and up side, and the same rules on QQQ and SPY: results

Rules: `prereg.md`. Test years 2019 to 2026. R per day against production on that ticker; positive is better. A rule holds only when, on both builds of the cards, z is at least 1.96 and 2024 to 2026 has the same sign.

**Rules that hold on both builds:** none. **Pass Holm on both:** none.

## IWM

Production on the test years: 1021 trades, -0.001 R per day.

| Rule | Trades changed (all years) | Study cards: R per day against production | 2024 to 2026 | Years ahead | ATR per day | Official-daily cards | 2024 to 2026 | Years ahead | Holds on both | Passes Holm on both |
|---|---|---|---|---|---|---|---|---|---|---|
| F1: No trade when T1 is far | 338 | +0.000 (z +0.0) | +0.009 | 4 of 8 | +0.0009 | +0.002 (z +0.2) | +0.006 | 5 of 8 | no | no |
| F2: T1 far: add the 0.50 ATR mark to the ladder | 32 | -0.003 (z -1.1) | -0.008 | 3 of 8 | -0.0015 | -0.003 (z -1.3) | -0.009 | 3 of 8 | no | no |
| F3: T1 far: leave at the 0.50 ATR mark | 104 | -0.001 (z -0.2) | -0.006 | 4 of 8 | +0.0001 | -0.000 (z -0.0) | -0.008 | 3 of 8 | no | no |
| U1: Up side: no trade | 495 | +0.009 (z +0.8) | +0.007 | 6 of 8 | +0.0024 | +0.010 (z +0.8) | +0.008 | 6 of 8 | no | no |
| U2: Up side: leave at T1 | 175 | -0.004 (z -0.9) | -0.012 | 3 of 8 | -0.0018 | -0.002 (z -0.4) | -0.010 | 3 of 8 | no | no |
| U3: Up side: leave at the first quarter mark | 358 | +0.002 (z +0.2) | -0.011 | 5 of 8 | +0.0004 | +0.003 (z +0.4) | -0.007 | 5 of 8 | no | no |
| U4: Up side: stop at 0.20 ATR | 502 | +0.006 (z +1.1) | -0.003 | 6 of 8 | +0.0041 | +0.003 (z +0.5) | -0.006 | 5 of 8 | no | no |
| D1: Down side: no trade | 542 | -0.009 (z -0.6) | -0.027 | 5 of 8 | -0.0020 | -0.009 (z -0.7) | -0.031 | 4 of 8 | no | no |
| D2: Down side: leave at T1 | 221 | -0.005 (z -0.8) | -0.020 | 4 of 8 | -0.0015 | -0.006 (z -0.9) | -0.017 | 3 of 8 | no | no |
| D3: Down side: leave at the first quarter mark | 430 | +0.000 (z +0.0) | -0.010 | 4 of 8 | +0.0013 | +0.001 (z +0.1) | -0.012 | 4 of 8 | no | no |
| D4: Down side: stop at 0.20 ATR | 560 | -0.001 (z -0.2) | +0.002 | 5 of 8 | -0.0013 | -0.006 (z -0.8) | -0.012 | 4 of 8 | no | no |
| C1: F2 and U2 together | 197 | -0.007 (z -1.3) | -0.020 | 2 of 8 | -0.0030 | -0.005 (z -0.8) | -0.018 | 4 of 8 | no | no |
| X1: Only when at least one other index agrees | 608 | -0.005 (z -0.4) | -0.002 | 4 of 8 | +0.0000 | -0.002 (z -0.2) | +0.005 | 5 of 8 | no | no |
| X2: Only when both other indexes agree | 837 | +0.003 (z +0.2) | +0.003 | 5 of 8 | +0.0022 | +0.001 (z +0.1) | -0.000 | 5 of 8 | no | no |
| X3: No trade when an index is against it | 111 | +0.001 (z +0.1) | +0.013 | 4 of 8 | -0.0004 | -0.000 (z -0.1) | +0.012 | 4 of 8 | no | no |
| G1: Only with the gap | 403 | -0.003 (z -0.2) | -0.015 | 4 of 8 | -0.0018 | -0.003 (z -0.2) | -0.013 | 4 of 8 | no | no |
| G2: Only against the gap | 634 | +0.003 (z +0.2) | -0.005 | 4 of 8 | +0.0022 | +0.003 (z +0.2) | -0.010 | 4 of 8 | no | no |
| V1: Only when VIX is under 15 | 755 | +0.014 (z +0.9) | +0.001 | 5 of 8 | +0.0043 | +0.015 (z +0.9) | -0.004 | 6 of 8 | no | no |
| V2: Only when VIX is 20 or more | 668 | -0.007 (z -0.4) | -0.019 | 3 of 8 | -0.0031 | -0.009 (z -0.6) | -0.022 | 4 of 8 | no | no |
| O1: Only when the first five minutes went the trade's way | 226 | -0.003 (z -0.3) | -0.017 | 4 of 8 | -0.0030 | -0.004 (z -0.4) | -0.022 | 3 of 8 | no | no |
| O2: Only when they did not | 811 | +0.003 (z +0.2) | -0.003 | 5 of 8 | +0.0034 | +0.004 (z +0.2) | -0.000 | 4 of 8 | no | no |
| Walk-forward choice among all of them |  | -0.009 (z -0.6) | +0.001 | 3 of 8 |  | +0.001 (z +0.1) | -0.004 | 5 of 8 | no | no |

Walk-forward picks by year (study cards): 2019 X1, 2020 X1, 2021 X1, 2022 V2, 2023 V1, 2024 V1, 2025 V1, 2026 V1.

## QQQ

Production on the test years: 1087 trades, +0.047 R per day.

| Rule | Trades changed (all years) | Study cards: R per day against production | 2024 to 2026 | Years ahead | ATR per day | Official-daily cards | 2024 to 2026 | Years ahead | Holds on both | Passes Holm on both |
|---|---|---|---|---|---|---|---|---|---|---|
| F1: No trade when T1 is far | 387 | -0.019 (z -1.5) | -0.011 | 3 of 8 | -0.0028 | -0.012 (z -1.0) | -0.004 | 3 of 8 | no | no |
| F2: T1 far: add the 0.50 ATR mark to the ladder | 54 | -0.001 (z -0.2) | -0.001 | 4 of 8 | +0.0004 | +0.000 (z +0.1) | +0.001 | 4 of 8 | no | no |
| F3: T1 far: leave at the 0.50 ATR mark | 144 | -0.005 (z -0.8) | -0.010 | 3 of 8 | -0.0024 | -0.004 (z -0.7) | -0.004 | 3 of 8 | no | no |
| U1: Up side: no trade | 543 | -0.041 (z -2.9) | -0.027 | 0 of 8 | -0.0141 | -0.045 (z -3.1) | -0.020 | 0 of 8 | no | no |
| U2: Up side: leave at T1 | 199 | -0.014 (z -2.3) | -0.005 | 2 of 8 | -0.0058 | -0.015 (z -2.4) | -0.006 | 2 of 8 | no | no |
| U3: Up side: leave at the first quarter mark | 394 | -0.022 (z -2.1) | -0.015 | 1 of 8 | -0.0091 | -0.028 (z -2.5) | -0.013 | 1 of 8 | no | no |
| U4: Up side: stop at 0.20 ATR | 555 | -0.007 (z -0.9) | -0.026 | 1 of 8 | -0.0058 | -0.009 (z -1.2) | -0.018 | 2 of 8 | no | no |
| D1: Down side: no trade | 622 | -0.006 (z -0.4) | -0.029 | 4 of 8 | +0.0001 | +0.001 (z +0.0) | -0.029 | 4 of 8 | no | no |
| D2: Down side: leave at T1 | 224 | -0.010 (z -1.2) | -0.027 | 2 of 8 | -0.0047 | -0.008 (z -1.0) | -0.029 | 3 of 8 | no | no |
| D3: Down side: leave at the first quarter mark | 444 | -0.008 (z -0.6) | -0.039 | 3 of 8 | -0.0025 | -0.003 (z -0.2) | -0.036 | 4 of 8 | no | no |
| D4: Down side: stop at 0.20 ATR | 634 | +0.006 (z +0.8) | +0.013 | 4 of 8 | +0.0033 | +0.011 (z +1.2) | +0.009 | 6 of 8 | no | no |
| C1: F2 and U2 together | 238 | -0.016 (z -2.3) | -0.006 | 3 of 8 | -0.0056 | -0.015 (z -2.1) | -0.005 | 2 of 8 | no | no |
| X1: Only when at least one other index agrees | 534 | -0.016 (z -1.1) | -0.016 | 3 of 8 | -0.0029 | -0.016 (z -1.1) | -0.005 | 3 of 8 | no | no |
| X2: Only when both other indexes agree | 914 | -0.029 (z -1.6) | -0.030 | 1 of 8 | -0.0106 | -0.030 (z -1.6) | -0.024 | 0 of 8 | no | no |
| X3: No trade when an index is against it | 129 | -0.007 (z -0.9) | -0.012 | 5 of 8 | -0.0015 | -0.008 (z -1.1) | -0.013 | 5 of 8 | no | no |
| G1: Only with the gap | 467 | -0.005 (z -0.4) | -0.009 | 3 of 8 | -0.0007 | -0.008 (z -0.6) | -0.012 | 4 of 8 | no | no |
| G2: Only against the gap | 698 | -0.042 (z -2.5) | -0.047 | 0 of 8 | -0.0132 | -0.037 (z -2.2) | -0.038 | 0 of 8 | no | no |
| V1: Only when VIX is under 15 | 849 | -0.038 (z -1.9) | -0.042 | 1 of 8 | -0.0097 | -0.037 (z -1.9) | -0.037 | 1 of 8 | no | no |
| V2: Only when VIX is 20 or more | 753 | -0.039 (z -2.3) | -0.055 | 0 of 8 | -0.0125 | -0.036 (z -2.2) | -0.052 | 1 of 8 | no | no |
| O1: Only when the first five minutes went the trade's way | 316 | -0.012 (z -1.0) | -0.006 | 3 of 8 | +0.0000 | -0.006 (z -0.6) | -0.007 | 3 of 8 | no | no |
| O2: Only when they did not | 849 | -0.035 (z -2.0) | -0.050 | 1 of 8 | -0.0139 | -0.038 (z -2.1) | -0.043 | 1 of 8 | no | no |
| Walk-forward choice among all of them |  | -0.014 (z -1.3) | -0.025 | 1 of 8 |  | -0.006 (z -0.6) | -0.002 | 4 of 8 | no | no |

Walk-forward picks by year (study cards): 2019 U4, 2020 U4, 2021 U4, 2022 D1, 2023 U4, 2024 U4, 2025 U4, 2026 production.

## SPY

Production on the test years: 923 trades, +0.051 R per day.

| Rule | Trades changed (all years) | Study cards: R per day against production | 2024 to 2026 | Years ahead | ATR per day | Official-daily cards | 2024 to 2026 | Years ahead | Holds on both | Passes Holm on both |
|---|---|---|---|---|---|---|---|---|---|---|
| F1: No trade when T1 is far | 321 | -0.018 (z -1.4) | -0.012 | 3 of 8 | -0.0036 | -0.016 (z -1.2) | -0.013 | 3 of 8 | no | no |
| F2: T1 far: add the 0.50 ATR mark to the ladder | 33 | +0.003 (z +0.9) | -0.004 | 5 of 8 | +0.0022 | +0.003 (z +0.9) | -0.003 | 5 of 8 | no | no |
| F3: T1 far: leave at the 0.50 ATR mark | 106 | -0.003 (z -0.5) | -0.005 | 3 of 8 | +0.0002 | -0.004 (z -0.6) | -0.002 | 3 of 8 | no | no |
| U1: Up side: no trade | 468 | -0.031 (z -2.3) | +0.003 | 1 of 8 | -0.0100 | -0.042 (z -3.0) | -0.011 | 1 of 8 | no | no |
| U2: Up side: leave at T1 | 181 | -0.011 (z -1.9) | +0.007 | 5 of 8 | -0.0035 | -0.015 (z -2.6) | +0.001 | 1 of 8 | no | no |
| U3: Up side: leave at the first quarter mark | 325 | -0.020 (z -2.1) | +0.003 | 3 of 8 | -0.0061 | -0.028 (z -2.8) | -0.007 | 1 of 8 | no | no |
| U4: Up side: stop at 0.20 ATR | 478 | -0.008 (z -1.1) | +0.006 | 2 of 8 | -0.0031 | -0.006 (z -0.9) | +0.006 | 1 of 8 | no | no |
| D1: Down side: no trade | 491 | -0.020 (z -1.3) | -0.045 | 2 of 8 | -0.0067 | -0.016 (z -1.1) | -0.046 | 3 of 8 | no | no |
| D2: Down side: leave at T1 | 195 | -0.008 (z -1.0) | -0.016 | 3 of 8 | -0.0022 | -0.011 (z -1.4) | -0.013 | 3 of 8 | no | no |
| D3: Down side: leave at the first quarter mark | 365 | -0.016 (z -1.3) | -0.032 | 1 of 8 | -0.0046 | -0.007 (z -0.6) | -0.027 | 3 of 8 | no | no |
| D4: Down side: stop at 0.20 ATR | 510 | -0.006 (z -0.9) | -0.020 | 4 of 8 | -0.0007 | -0.008 (z -1.0) | -0.023 | 3 of 8 | no | no |
| C1: F2 and U2 together | 204 | -0.009 (z -1.5) | +0.003 | 4 of 8 | -0.0022 | -0.014 (z -2.1) | -0.001 | 3 of 8 | no | no |
| X1: Only when at least one other index agrees | 185 | -0.010 (z -1.0) | -0.016 | 2 of 8 | -0.0022 | -0.007 (z -0.8) | -0.014 | 3 of 8 | no | no |
| X2: Only when both other indexes agree | 692 | -0.034 (z -1.9) | -0.035 | 1 of 8 | -0.0104 | -0.042 (z -2.4) | -0.050 | 1 of 8 | no | no |
| X3: No trade when an index is against it | 49 | -0.002 (z -0.4) | -0.013 | 5 of 8 | -0.0010 | -0.008 (z -1.5) | -0.015 | 4 of 8 | no | no |
| G1: Only with the gap | 376 | -0.020 (z -1.7) | -0.008 | 2 of 8 | -0.0093 | -0.030 (z -2.3) | -0.022 | 1 of 8 | no | no |
| G2: Only against the gap | 583 | -0.031 (z -1.9) | -0.034 | 0 of 8 | -0.0074 | -0.028 (z -1.7) | -0.035 | 0 of 8 | no | no |
| V1: Only when VIX is under 15 | 722 | -0.037 (z -2.0) | -0.014 | 1 of 8 | -0.0111 | -0.035 (z -1.9) | -0.027 | 2 of 8 | no | no |
| V2: Only when VIX is 20 or more | 632 | -0.037 (z -2.2) | -0.060 | 2 of 8 | -0.0144 | -0.050 (z -3.0) | -0.066 | 1 of 8 | no | no |
| O1: Only when the first five minutes went the trade's way | 262 | -0.013 (z -1.2) | +0.002 | 3 of 8 | -0.0043 | -0.012 (z -1.2) | -0.003 | 3 of 8 | no | no |
| O2: Only when they did not | 697 | -0.038 (z -2.2) | -0.043 | 1 of 8 | -0.0125 | -0.046 (z -2.6) | -0.055 | 1 of 8 | no | no |
| Walk-forward choice among all of them |  | -0.008 (z -1.2) | -0.005 | 4 of 8 |  | -0.006 (z -0.7) | -0.003 | 3 of 8 | no | no |

Walk-forward picks by year (study cards): 2019 U1, 2020 X3, 2021 X3, 2022 X3, 2023 X3, 2024 X3, 2025 F2, 2026 F2.

## The two IWM leads, year by year (study cards)

| Year | IWM far T1s: reached | QQQ and SPY far T1s: reached | Seen in earlier years (IWM / others) | IWM up side, R per trade | IWM down side | Seen in earlier years (up / down) |
|---|---|---|---|---|---|---|
| 2017 | 15: 0.0% | 39: 23.1% | n/a | -0.136 | +0.113 | n/a |
| 2018 | 24: 4.2% | 65: 15.4% | 0.0% / 23.1% | -0.120 | -0.071 | -0.136 / +0.113 |
| 2019 | 22: 4.5% | 76: 14.5% | 2.6% / 18.3% | +0.037 | +0.119 | -0.127 / +0.006 |
| 2020 | 35: 5.7% | 45: 8.9% | 3.3% / 16.7% | -0.001 | -0.018 | -0.081 / +0.040 |
| 2021 | 42: 7.1% | 67: 6.0% | 4.2% / 15.1% | -0.020 | -0.026 | -0.059 / +0.024 |
| 2022 | 50: 2.0% | 109: 9.2% | 5.1% / 13.0% | -0.121 | -0.062 | -0.049 / +0.009 |
| 2023 | 32: 15.6% | 84: 14.3% | 4.3% / 12.0% | -0.054 | -0.005 | -0.066 / -0.007 |
| 2024 | 49: 4.1% | 69: 8.7% | 5.9% / 12.4% | -0.018 | -0.009 | -0.064 / -0.007 |
| 2025 | 38: 13.2% | 79: 13.9% | 5.6% / 11.9% | +0.074 | +0.041 | -0.057 / -0.007 |
| 2026 | 32: 9.4% | 85: 14.1% | 6.5% / 12.2% | -0.151 | +0.263 | -0.041 / -0.000 |

IWM's far T1s were reached less often than the others' in 8 of 10 years. IWM's up side earned less than its down side in 7 of 10 years.

Every ticker and side, all years (study cards):

| Ticker | Side | Trades | R per trade | Stopped | T1 reached | Years above zero |
|---|---|---|---|---|---|---|
| IWM | up | 566 | -0.052 | 40.3% | 32.7% | 2 of 10 |
| IWM | down | 642 | +0.026 | 34.4% | 36.0% | 4 of 10 |
| QQQ | up | 608 | +0.141 | 37.7% | 33.2% | 9 of 10 |
| QQQ | down | 711 | +0.027 | 39.8% | 32.9% | 6 of 10 |
| SPY | up | 515 | +0.094 | 40.0% | 35.9% | 7 of 10 |
| SPY | down | 567 | +0.118 | 36.0% | 36.9% | 8 of 10 |

What the far T1s are: share of far T1s by the level's timeframe, and how often that kind was reached:

| Ticker | Far T1s | Day | Week | Month | Quarter | Year | Other |
|---|---|---|---|---|---|---|---|
| IWM | 339 | 25% (14.0%) | 32% (4.5%) | 23% (2.6%) | 12% (9.5%) | 7% (0.0%) | 0% (n/a) |
| QQQ | 394 | 33% (18.6%) | 32% (12.0%) | 20% (3.9%) | 11% (7.0%) | 5% (5.0%) | 0% (n/a) |
| SPY | 324 | 35% (14.9%) | 31% (10.9%) | 22% (14.3%) | 9% (17.2%) | 3% (0.0%) | 0% (n/a) |

## B2. Do the indexes agree at the fill? (study cards, all years)

| Ticker | Other indexes beyond their own trigger | Trades | T1 reached | First mark reached | Stopped | R per trade | ATR per trade |
|---|---|---|---|---|---|---|---|
| IWM | 0 | 711 | 33.8% | 64.4% | 37.8% | -0.013 | -0.009 |
| IWM | 1 | 268 | 35.1% | 64.6% | 38.8% | -0.050 | -0.005 |
| IWM | 2 | 229 | 35.8% | 68.6% | 33.2% | +0.044 | +0.017 |
| QQQ | 0 | 595 | 30.9% | 60.0% | 39.7% | +0.091 | +0.023 |
| QQQ | 1 | 436 | 34.4% | 65.6% | 37.8% | +0.055 | +0.035 |
| QQQ | 2 | 288 | 35.4% | 67.7% | 38.5% | +0.094 | +0.015 |
| SPY | 0 | 202 | 31.2% | 57.4% | 43.1% | +0.108 | +0.028 |
| SPY | 1 | 571 | 35.7% | 62.9% | 38.0% | +0.077 | +0.029 |
| SPY | 2 | 309 | 41.1% | 69.6% | 34.3% | +0.163 | +0.062 |
| all | 0 | 1508 | 32.3% | 61.7% | 39.3% | +0.044 | +0.008 |
| all | 1 | 1275 | 35.1% | 64.2% | 38.1% | +0.043 | +0.024 |
| all | 2 | 826 | 37.7% | 68.6% | 35.5% | +0.106 | +0.033 |

As model inputs, added to the 20 readings of the experiment program (all tickers, walking forward):

| Outcome | Brier, 20 inputs | Brier, with index agreement | Gain | Gain 2024 to 2026 |
|---|---|---|---|---|
| Stopped at the first stop | 0.2185 | 0.2194 | -0.0009 (z -1.8) | -0.0002 |
| T1 reached before the stop | 0.1832 | 0.1832 | +0.0005 (z +1.6) | +0.0006 |
| R above zero | 0.2361 | 0.2365 | -0.0005 (z -1.7) | -0.0002 |
