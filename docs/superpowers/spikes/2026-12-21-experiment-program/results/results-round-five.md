# Experiment program, round five: each ticker and side on its own

Rules: `prereg.md`, "Round five".

## T1. Each ticker and each side on its own

Each year's choice is made from that scope's own earlier years. Positive is better than production in that scope.

| Ticker | Side | Trades | What is chosen | Unit | Walk-forward against production | 2024 to 2026 | Years ahead | Choice for 2026 | Holds | Passes Holm (27) |
|---|---|---|---|---|---|---|---|---|---|---|
| IWM | both | 1208 | stop | ATR per day | -0.0026 (z -0.7) | -0.0020 | 2 of 8 | 0.030 | no | no |
| IWM | both | 1208 | leave early | R per day | -0.0005 (z -0.0) | +0.0032 | 5 of 8 | 60_none | no | no |
| IWM | both | 1208 | skip | R per day | -0.0095 (z -0.9) | -0.0094 | 3 of 8 | T1 further than 3 stops | no | no |
| IWM | up | 566 | stop | ATR per day | +0.0041 (z +1.5) | +0.0017 | 6 of 8 | 0.020 | no | no |
| IWM | up | 566 | leave early | R per day | -0.0035 (z -0.5) | -0.0133 | 4 of 8 | 15_00 | no | no |
| IWM | up | 566 | skip | R per day | +0.0015 (z +0.2) | +0.0076 | 4 of 8 | fill over 0.05 ATR past trigger | no | no |
| IWM | down | 642 | stop | ATR per day | -0.0035 (z -1.5) | -0.0029 | 1 of 8 | structural | no | no |
| IWM | down | 642 | leave early | R per day | +0.0023 (z +0.3) | +0.0029 | 3 of 8 | 60_none | no | no |
| IWM | down | 642 | skip | R per day | -0.0093 (z -1.1) | -0.0056 | 2 of 8 | T1 further than 2 stops | no | no |
| QQQ | both | 1319 | stop | ATR per day | -0.0016 (z -0.4) | -0.0058 | 4 of 8 | 0.080 | no | no |
| QQQ | both | 1319 | leave early | R per day | -0.0056 (z -0.5) | -0.0053 | 4 of 8 | 15_25 | no | no |
| QQQ | both | 1319 | skip | R per day | -0.0010 (z -0.2) | -0.0013 | 2 of 8 | stop further than 0.60 ATR | no | no |
| QQQ | up | 608 | stop | ATR per day | +0.0007 (z +0.2) | +0.0068 | 4 of 8 | 0.080 | no | no |
| QQQ | up | 608 | leave early | R per day | -0.0044 (z -0.8) | -0.0155 | 2 of 8 | 30_00 | no | no |
| QQQ | up | 608 | skip | R per day | -0.0044 (z -1.2) | -0.0009 | 2 of 8 | fill over 0.15 ATR past trigger | no | no |
| QQQ | down | 711 | stop | ATR per day | -0.0001 (z -0.0) | -0.0015 | 3 of 8 | cap50 | no | no |
| QQQ | down | 711 | leave early | R per day | -0.0106 (z -1.1) | -0.0159 | 2 of 8 | 15_00 | no | no |
| QQQ | down | 711 | skip | R per day | -0.0031 (z -0.4) | +0.0081 | 3 of 8 | stop further than 0.60 ATR | no | no |
| SPY | both | 1082 | stop | ATR per day | -0.0053 (z -2.7) | +0.0000 | 0 of 8 | structural | no | no |
| SPY | both | 1082 | leave early | R per day | +0.0001 (z +0.0) | +0.0023 | 6 of 8 | 30_50 | no | no |
| SPY | both | 1082 | skip | R per day | -0.0125 (z -1.2) | +0.0010 | 4 of 8 | stop nearer than 0.15 ATR | no | no |
| SPY | up | 515 | stop | ATR per day | -0.0018 (z -1.2) | +0.0000 | 0 of 8 | structural | no | no |
| SPY | up | 515 | leave early | R per day | -0.0028 (z -0.5) | +0.0032 | 3 of 8 | 30_50 | no | no |
| SPY | up | 515 | skip | R per day | -0.0079 (z -1.2) | -0.0011 | 3 of 8 | stop nearer than 0.15 ATR | no | no |
| SPY | down | 567 | stop | ATR per day | -0.0026 (z -1.3) | -0.0027 | 2 of 8 | 0.040 | no | no |
| SPY | down | 567 | leave early | R per day | -0.0031 (z -0.7) | -0.0009 | 4 of 8 | 30_50 | no | no |
| SPY | down | 567 | skip | R per day | +0.0002 (z +0.0) | -0.0010 | 5 of 8 | T1 nearer than 0.5 stops | no | no |

Of 27 comparisons, 0 hold and 0 pass Holm.

## T2. Does a ticker need its own model?

Positive means the ticker's own model is better than the pooled one.

| Outcome | Ticker | Test trades | Brier, pooled model | Brier, own model | Own less pooled (gain) |
|---|---|---|---|---|---|
| Stopped at the first stop | IWM | 1021 | 0.2152 | 0.2187 | -0.0034 (z -1.5) |
| Stopped at the first stop | QQQ | 1087 | 0.2243 | 0.2263 | -0.0019 (z -1.1) |
| Stopped at the first stop | SPY | 923 | 0.2152 | 0.2268 | -0.0116 (z -4.8) |
| T1 reached before the stop | IWM | 1021 | 0.1712 | 0.1760 | -0.0047 (z -1.8) |
| T1 reached before the stop | QQQ | 1087 | 0.1892 | 0.1917 | -0.0025 (z -1.2) |
| T1 reached before the stop | SPY | 923 | 0.1894 | 0.2043 | -0.0148 (z -4.6) |

## T3. Where each ticker's levels sit

| Ticker | Side | Trades | Median stop distance (ATR) | Median T1 distance (ATR) | Median T1 distance (stop distances) | T1 more than 0.60 ATR away | T1 reached | when over 0.60 ATR | when 0.60 or nearer | First mark reached | Stopped | R per trade | ATR per trade |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| IWM | both | 1208 | 0.40 | 0.41 | 1.10 | 28.1% | 34.4% | 6.8% | 45.3% | 65.2% | 37.2% | -0.010 | -0.003 |
| IWM | up | 566 | 0.39 | 0.42 | 1.15 | 30.1% | 32.7% | 7.1% | 43.9% | 63.3% | 40.3% | -0.052 | -0.015 |
| IWM | down | 642 | 0.40 | 0.40 | 1.07 | 26.3% | 36.0% | 6.5% | 46.5% | 67.0% | 34.4% | +0.026 | +0.007 |
| QQQ | both | 1319 | 0.38 | 0.43 | 1.22 | 29.9% | 33.1% | 11.7% | 42.2% | 63.5% | 38.8% | +0.080 | +0.025 |
| QQQ | up | 608 | 0.36 | 0.43 | 1.22 | 29.3% | 33.2% | 8.4% | 43.5% | 64.8% | 37.7% | +0.141 | +0.047 |
| QQQ | down | 711 | 0.39 | 0.43 | 1.21 | 30.4% | 32.9% | 14.4% | 41.0% | 62.4% | 39.8% | +0.027 | +0.007 |
| SPY | both | 1082 | 0.38 | 0.43 | 1.18 | 30.0% | 36.4% | 13.3% | 46.4% | 63.8% | 37.9% | +0.107 | +0.039 |
| SPY | up | 515 | 0.37 | 0.41 | 1.17 | 28.2% | 35.9% | 9.7% | 46.3% | 63.1% | 40.0% | +0.094 | +0.033 |
| SPY | down | 567 | 0.38 | 0.44 | 1.19 | 31.6% | 36.9% | 16.2% | 46.5% | 64.4% | 36.0% | +0.118 | +0.044 |
| all | both | 3609 | 0.38 | 0.42 | 1.17 | 29.3% | 34.5% | 10.6% | 44.5% | 64.2% | 38.0% | +0.058 | +0.020 |
| all | up | 1689 | 0.37 | 0.42 | 1.19 | 29.2% | 33.9% | 8.3% | 44.5% | 63.8% | 39.3% | +0.062 | +0.022 |
| all | down | 1920 | 0.39 | 0.42 | 1.15 | 29.4% | 35.1% | 12.6% | 44.5% | 64.5% | 36.9% | +0.054 | +0.018 |

## T4. A plan that changes with the day

Test-year trades by the kind of day the model expected at the open (thirds set on earlier years):

| Expected day | Trades | Median session range that day (ATR) | First mark reached | T1 reached | T2 reached | 0.75 ATR mark | 1.00 ATR mark | Stopped | R per trade, ratchet | out at T1 | out at the first mark | ATR per trade, ratchet |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| small | 782 | 0.71 | 57.0% | 29.9% | 4.5% | 13.0% | 5.4% | 42.3% | +0.091 | +0.069 | +0.030 | +0.025 |
| middle | 1100 | 0.79 | 63.8% | 33.1% | 5.4% | 15.9% | 6.2% | 39.0% | +0.059 | +0.024 | +0.033 | +0.021 |
| big | 1149 | 0.98 | 69.5% | 37.3% | 8.2% | 24.0% | 13.0% | 31.9% | +0.039 | +0.002 | +0.001 | +0.012 |

Ratchet on every trade: +0.091 R per day.

| Rule | R per day | Against the ratchet | 2024 to 2026 | Holds |
|---|---|---|---|---|
| (a) small-range days: leave at the first quarter mark; otherwise the ratchet | +0.067 | -0.024 (z -1.5) | -0.025 | no |
| (b) small-range days: leave at T1; otherwise the ratchet | +0.082 | -0.009 (z -1.0) | -0.015 | no |
| (c) trade only the big-range third | +0.023 | -0.069 (z -2.1) | -0.095 | no |
