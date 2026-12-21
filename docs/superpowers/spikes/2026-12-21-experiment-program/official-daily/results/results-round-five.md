# Experiment program, round five: each ticker and side on its own

Rules: `prereg.md`, "Round five".

## T1. Each ticker and each side on its own

Each year's choice is made from that scope's own earlier years. Positive is better than production in that scope.

| Ticker | Side | Trades | What is chosen | Unit | Walk-forward against production | 2024 to 2026 | Years ahead | Choice for 2026 | Holds | Passes Holm (27) |
|---|---|---|---|---|---|---|---|---|---|---|
| IWM | both | 1272 | stop | ATR per day | -0.0065 (z -1.8) | -0.0040 | 1 of 8 | structural | no | no |
| IWM | both | 1272 | leave early | R per day | +0.0079 (z +0.7) | +0.0018 | 5 of 8 | 60_none | no | no |
| IWM | both | 1272 | skip | R per day | +0.0026 (z +0.2) | +0.0072 | 5 of 8 | T1 further than 2 stops | no | no |
| IWM | up | 599 | stop | ATR per day | +0.0027 (z +1.0) | +0.0003 | 6 of 8 | 0.020 | no | no |
| IWM | up | 599 | leave early | R per day | -0.0005 (z -0.1) | -0.0018 | 4 of 8 | 5_00 | no | no |
| IWM | up | 599 | skip | R per day | -0.0049 (z -0.7) | +0.0009 | 3 of 8 | T1 further than 3 stops | no | no |
| IWM | down | 673 | stop | ATR per day | -0.0032 (z -1.3) | -0.0027 | 1 of 8 | structural | no | no |
| IWM | down | 673 | leave early | R per day | +0.0058 (z +0.7) | +0.0022 | 5 of 8 | 60_none | no | no |
| IWM | down | 673 | skip | R per day | -0.0100 (z -1.2) | -0.0088 | 1 of 8 | T1 further than 2 stops | no | no |
| QQQ | both | 1360 | stop | ATR per day | -0.0018 (z -0.4) | -0.0082 | 3 of 8 | 0.080 | no | no |
| QQQ | both | 1360 | leave early | R per day | +0.0032 (z +0.4) | +0.0091 | 6 of 8 | 15_25 | no | no |
| QQQ | both | 1360 | skip | R per day | -0.0008 (z -0.5) | +0.0000 | 1 of 8 | none | no | no |
| QQQ | up | 634 | stop | ATR per day | -0.0011 (z -0.4) | +0.0045 | 4 of 8 | 0.100 | no | no |
| QQQ | up | 634 | leave early | R per day | -0.0011 (z -0.2) | -0.0082 | 3 of 8 | 30_00 | no | no |
| QQQ | up | 634 | skip | R per day | -0.0054 (z -1.3) | -0.0015 | 2 of 8 | fill over 0.15 ATR past trigger | no | no |
| QQQ | down | 726 | stop | ATR per day | +0.0035 (z +1.0) | +0.0042 | 5 of 8 | 0.020 | no | no |
| QQQ | down | 726 | leave early | R per day | -0.0122 (z -1.5) | -0.0135 | 2 of 8 | 15_25 | no | no |
| QQQ | down | 726 | skip | R per day | -0.0047 (z -0.6) | -0.0124 | 3 of 8 | stop nearer than 0.25 ATR | no | no |
| SPY | both | 1203 | stop | ATR per day | -0.0046 (z -1.5) | -0.0077 | 2 of 8 | 0.080 | no | no |
| SPY | both | 1203 | leave early | R per day | -0.0079 (z -1.1) | +0.0039 | 3 of 8 | 30_50 | no | no |
| SPY | both | 1203 | skip | R per day | -0.0133 (z -1.2) | -0.0124 | 3 of 8 | stop nearer than 0.15 ATR | no | no |
| SPY | up | 570 | stop | ATR per day | -0.0008 (z -1.6) | +0.0000 | 0 of 8 | structural | no | no |
| SPY | up | 570 | leave early | R per day | -0.0012 (z -0.3) | +0.0039 | 2 of 8 | 30_50 | no | no |
| SPY | up | 570 | skip | R per day | -0.0097 (z -1.3) | -0.0011 | 2 of 8 | stop nearer than 0.15 ATR | no | no |
| SPY | down | 633 | stop | ATR per day | -0.0002 (z -0.1) | -0.0001 | 6 of 8 | 0.040 | no | no |
| SPY | down | 633 | leave early | R per day | -0.0055 (z -0.8) | -0.0012 | 2 of 8 | 30_50 | no | no |
| SPY | down | 633 | skip | R per day | -0.0024 (z -0.3) | -0.0102 | 3 of 8 | fill over 0.10 ATR past trigger | no | no |

Of 27 comparisons, 0 hold and 0 pass Holm.

## T2. Does a ticker need its own model?

Positive means the ticker's own model is better than the pooled one.

| Outcome | Ticker | Test trades | Brier, pooled model | Brier, own model | Own less pooled (gain) |
|---|---|---|---|---|---|
| Stopped at the first stop | IWM | 1067 | 0.2163 | 0.2201 | -0.0037 (z -1.6) |
| Stopped at the first stop | QQQ | 1117 | 0.2221 | 0.2242 | -0.0021 (z -1.0) |
| Stopped at the first stop | SPY | 1013 | 0.2212 | 0.2320 | -0.0108 (z -4.7) |
| T1 reached before the stop | IWM | 1067 | 0.1728 | 0.1762 | -0.0034 (z -1.4) |
| T1 reached before the stop | QQQ | 1117 | 0.1866 | 0.1904 | -0.0038 (z -1.7) |
| T1 reached before the stop | SPY | 1013 | 0.1835 | 0.1943 | -0.0108 (z -4.2) |

## T3. Where each ticker's levels sit

| Ticker | Side | Trades | Median stop distance (ATR) | Median T1 distance (ATR) | Median T1 distance (stop distances) | T1 more than 0.60 ATR away | T1 reached | when over 0.60 ATR | when 0.60 or nearer | First mark reached | Stopped | R per trade | ATR per trade |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| IWM | both | 1272 | 0.39 | 0.41 | 1.13 | 28.0% | 34.5% | 7.0% | 45.3% | 65.8% | 37.3% | -0.006 | +0.002 |
| IWM | up | 599 | 0.38 | 0.42 | 1.16 | 29.6% | 33.1% | 6.8% | 44.3% | 63.3% | 40.2% | -0.055 | -0.014 |
| IWM | down | 673 | 0.39 | 0.40 | 1.10 | 26.6% | 35.8% | 7.3% | 46.2% | 68.1% | 34.8% | +0.037 | +0.017 |
| QQQ | both | 1360 | 0.38 | 0.43 | 1.22 | 31.1% | 32.9% | 10.7% | 43.0% | 63.4% | 38.8% | +0.077 | +0.024 |
| QQQ | up | 634 | 0.36 | 0.43 | 1.23 | 31.3% | 33.1% | 7.6% | 44.8% | 64.0% | 37.2% | +0.154 | +0.047 |
| QQQ | down | 726 | 0.39 | 0.43 | 1.22 | 30.9% | 32.8% | 13.4% | 41.4% | 62.8% | 40.1% | +0.009 | +0.004 |
| SPY | both | 1203 | 0.37 | 0.43 | 1.22 | 31.2% | 35.6% | 11.2% | 46.7% | 64.6% | 38.7% | +0.099 | +0.034 |
| SPY | up | 570 | 0.37 | 0.43 | 1.20 | 30.1% | 36.1% | 8.2% | 48.2% | 64.9% | 39.3% | +0.135 | +0.048 |
| SPY | down | 633 | 0.38 | 0.44 | 1.25 | 32.3% | 35.1% | 13.7% | 45.3% | 64.3% | 38.1% | +0.067 | +0.023 |
| all | both | 3835 | 0.38 | 0.43 | 1.19 | 30.1% | 34.3% | 9.7% | 44.9% | 64.5% | 38.3% | +0.056 | +0.020 |
| all | up | 1803 | 0.37 | 0.43 | 1.20 | 30.4% | 34.1% | 7.5% | 45.7% | 64.0% | 38.9% | +0.078 | +0.027 |
| all | down | 2032 | 0.39 | 0.42 | 1.18 | 29.9% | 34.5% | 11.7% | 44.2% | 65.0% | 37.7% | +0.037 | +0.014 |

## T4. A plan that changes with the day

Test-year trades by the kind of day the model expected at the open (thirds set on earlier years):

| Expected day | Trades | Median session range that day (ATR) | First mark reached | T1 reached | T2 reached | 0.75 ATR mark | 1.00 ATR mark | Stopped | R per trade, ratchet | out at T1 | out at the first mark | ATR per trade, ratchet |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| small | 837 | 0.71 | 57.9% | 30.3% | 4.7% | 13.4% | 6.0% | 42.3% | +0.108 | +0.089 | +0.055 | +0.028 |
| middle | 1172 | 0.81 | 63.9% | 32.8% | 5.9% | 16.1% | 7.2% | 39.2% | +0.042 | +0.012 | +0.022 | +0.016 |
| big | 1188 | 0.98 | 69.9% | 37.1% | 8.3% | 24.4% | 13.0% | 32.5% | +0.047 | -0.000 | +0.005 | +0.018 |

Ratchet on every trade: +0.099 R per day.

| Rule | R per day | Against the ratchet | 2024 to 2026 | Holds |
|---|---|---|---|---|
| (a) small-range days: leave at the first quarter mark; otherwise the ratchet | +0.076 | -0.022 (z -1.3) | -0.023 | no |
| (b) small-range days: leave at T1; otherwise the ratchet | +0.091 | -0.008 (z -0.9) | -0.016 | no |
| (c) trade only the big-range third | +0.028 | -0.070 (z -2.1) | -0.110 | no |
