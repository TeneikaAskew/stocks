# Ticker choice walked forward on history: results

3609 production trades, 2017-05-15 to 2026-12-07. R per trade under production's exit. No costs.

## Question 1: drop IWM on the years it was not found on (2017-01-04 to 2020-12-18)

| Ticker | Trades | R per trade |
|---|---|---|
| IWM | 362 | -0.021 |
| QQQ | 502 | +0.046 |
| SPY | 371 | +0.089 |

SPY and QQQ +0.064 (873 trades) less IWM -0.021 (362 trades) = +0.085, standard error 0.075, z +1.14. Reading: **not shown either way**.

R per trade by ticker and year (trades), no verdict:

| Year | IWM | QQQ | SPY | Lowest |
|---|---|---|---|---|
| 2017 | -0.015 (82) | +0.134 (89) | +0.278 (46) | IWM |
| 2018 | -0.094 (105) | +0.023 (143) | +0.091 (113) | IWM |
| 2019 | +0.081 (78) | +0.068 (138) | -0.022 (125) | SPY |
| 2020 | -0.010 (101) | -0.027 (136) | +0.164 (89) | QQQ |
| 2021 | -0.023 (143) | +0.078 (135) | +0.039 (110) | IWM |
| 2022 | -0.090 (155) | +0.134 (155) | +0.168 (134) | IWM |
| 2023 | -0.029 (136) | +0.089 (134) | +0.191 (123) | IWM |
| 2024 | -0.013 (141) | +0.125 (126) | +0.121 (101) | IWM |
| 2025 | +0.055 (144) | +0.097 (138) | +0.051 (112) | SPY |
| 2026 | +0.068 (123) | +0.094 (125) | +0.098 (129) | IWM |

## Question 2: rules that pick tickers from the past, 2018 to 2026

Trading all three: 3392 trades, +0.055 R per trade, +0.101 R per day, +0.032 ATR per day.

| Rule | Dropped each year 2018 to 2026 | Kept / dropped trades | Kept R per trade | Dropped R per trade | Difference (z) | Years kept did better | Change in R per day (SE) | Change in ATR per day | Helps | Holm |
|---|---|---|---|---|---|---|---|---|---|---|
| D1 Drop the worst, every earlier year | IWM IWM IWM IWM IWM IWM IWM IWM IWM | 2266 / 1126 | +0.087 | -0.010 | +0.097 (+2.29) | 8 of 9 | +0.006 (0.020) | +0.003 | yes | no |
| D1 Drop the worst, the two years before | IWM IWM IWM QQQ IWM IWM IWM IWM IWM | 2274 / 1118 | +0.080 | +0.002 | +0.078 (+1.83) | 7 of 9 | -0.001 (0.020) | -0.001 | no | no |
| D2 Keep the positive, every earlier year | IWM IWM IWM IWM IWM IWM IWM IWM IWM | 2266 / 1126 | +0.087 | -0.010 | +0.097 (+2.29) | 8 of 9 | +0.006 (0.020) | +0.003 | yes | no |
| D2 Keep the positive, the two years before | IWM IWM IWM none IWM IWM IWM IWM none | 2532 / 860 | +0.079 | -0.019 | +0.098 (+2.18) | 6 of 7 | +0.009 (0.018) | +0.003 | yes | no |
| D3 Drop on evidence, every earlier year | none none none none none IWM IWM IWM IWM | 2848 / 544 | +0.061 | +0.019 | +0.042 (+0.80) | 4 of 4 | -0.006 (0.014) | -0.005 | no | no |
| D3 Drop on evidence, the two years before | none none none none none IWM IWM none none | 3115 / 277 | +0.061 | -0.021 | +0.082 (+1.28) | 2 of 2 | +0.003 (0.009) | -0.000 | no | no |
| Always drop IWM | IWM IWM IWM IWM IWM IWM IWM IWM IWM | 2266 / 1126 | +0.087 | -0.010 | +0.097 (+2.29) | 8 of 9 | +0.006 (0.020) | +0.003 | no verdict |  |
| Always drop QQQ | QQQ QQQ QQQ QQQ QQQ QQQ QQQ QQQ QQQ | 2162 / 1230 | +0.042 | +0.076 | -0.033 (-0.76) | 1 of 9 | -0.051 (0.024) | -0.015 | no verdict |  |
| Always drop SPY | SPY SPY SPY SPY SPY SPY SPY SPY SPY | 2356 / 1036 | +0.035 | +0.099 | -0.065 (-1.43) | 2 of 9 | -0.056 (0.021) | -0.020 | no verdict |  |
