# What should IWM's strategy be? Results

IWM, 2017-01-04 to 2026-12-07 (2495 dates). R in stop distances; ATR per day is R times each trade's risk in ATR. No costs.

## Part 1: how production's trades end, IWM against SPY and QQQ (no verdict)

| Ending | IWM share | IWM average R | SPY and QQQ share | SPY and QQQ average R |
|---|---|---|---|---|
| stopped at the first stop | 37% | -1.00 | 38% | -1.00 |
| stopped at the moved stop | 17% | +0.13 | 13% | +0.13 |
| at the close, ahead | 34% | +1.13 | 37% | +1.34 |
| at the close, behind | 12% | -0.38 | 11% | -0.34 |

| | Trades | R per trade | Winners: share, average | Losers: average | Best excursion reached 1 R | reached 2 R | Stop in ATR | CALL R (trades) | PUT R (trades) |
|---|---|---|---|---|---|---|---|---|---|
| IWM | 1208 | -0.009 | 36%, +1.13 | -0.65 | 36% | 13% | 0.44 | -0.053 (566) | +0.029 (642) |
| SPY and QQQ | 2401 | +0.092 | 39%, +1.33 | -0.69 | 40% | 17% | 0.42 | +0.119 (1123) | +0.068 (1278) |

| Entry time | IWM R per trade (trades) | SPY and QQQ R per trade (trades) |
|---|---|---|
| before 10:00 | -0.007 (951) | +0.091 (1799) |
| 10:00 to 10:30 | -0.017 (205) | +0.101 (448) |
| after 10:30 | -0.029 (52) | +0.074 (154) |

## Part 2: every cell on IWM alone

465 cells, 375 with at least 50 IWM trades in every block. Hold on IWM (positive in all five blocks and z at least 1.96): 12. Of those, pass Holm: 0. Beat production on IWM in R and in ATR: 11. IWM's own (hold, and better on IWM than on SPY and QQQ): 12.

Production, then the cells that hold, by z:

| Cell (entry and stop; exit) | IWM trades | IWM R per trade (z) | By block P1 to P5 | R per day | ATR per day | Less production on IWM, R per day (z) | In ATR (z) | Same cell on SPY and QQQ, R per trade | Holds | Holm |
|---|---|---|---|---|---|---|---|---|---|---|
| Production: confirmed close, day-type filter, structural stop, brief ladder; ratchet | 1208 | -0.009 (-0.3) | -0.06 / +0.02 / -0.05 / -0.00 / +0.04 | -0.005 | -0.001 | +0.000 (n/a) | +0.000 (n/a) | +0.092 | no | no |
| Strat family L, 5 minute, 2-2 reversal, on the break; ratchet | 4300 | +0.084 (+3.2) | +0.07 / +0.10 / +0.05 / +0.13 / +0.06 | +0.145 | +0.020 | +0.149 (+3.3) | +0.021 (+2.9) | +0.017 | yes | no |
| Strat family L, 15 minute, 2-2 reversal, on the break; ratchet | 3697 | +0.070 (+3.1) | +0.08 / +0.02 / +0.13 / +0.06 / +0.05 | +0.104 | +0.015 | +0.108 (+3.0) | +0.016 (+2.0) | +0.034 | yes | no |
| Strat family L, 5 minute, 2-2 reversal, on the break; out at T2, stop to the fill at T1 | 4300 | +0.064 (+2.8) | +0.02 / +0.10 / +0.04 / +0.11 / +0.04 | +0.110 | +0.016 | +0.115 (+2.9) | +0.017 (+2.4) | +0.004 | yes | no |
| Strat family L, 15 minute, 2-2 reversal, on the break; half at T1, half at T2 | 3697 | +0.050 (+2.8) | +0.04 / +0.02 / +0.08 / +0.05 / +0.06 | +0.074 | +0.010 | +0.079 (+2.6) | +0.012 (+1.6) | +0.018 | yes | no |
| Strat family L, 5 minute, 2-2 reversal, on the break; out at T2 | 4300 | +0.063 (+2.6) | +0.02 / +0.06 / +0.05 / +0.11 / +0.06 | +0.109 | +0.017 | +0.114 (+2.6) | +0.018 (+2.4) | +0.009 | yes | no |
| Strat family L, 15 minute, 2-2 reversal, on the break; out at T1 | 3697 | +0.042 (+2.4) | +0.03 / +0.04 / +0.05 / +0.05 / +0.04 | +0.062 | +0.009 | +0.067 (+2.3) | +0.010 (+1.4) | +0.015 | yes | no |
| Strat family L, 5 minute, any pattern, on the break; ratchet | 4378 | +0.061 (+2.4) | +0.04 / +0.10 / +0.06 / +0.07 / +0.03 | +0.107 | +0.014 | +0.111 (+2.5) | +0.015 (+2.0) | +0.033 | yes | no |
| Strat family L, 5 minute, any pattern, on the break; out at T2, stop to the fill at T1 | 4378 | +0.053 (+2.4) | +0.04 / +0.10 / +0.05 / +0.05 / +0.02 | +0.092 | +0.011 | +0.097 (+2.4) | +0.013 (+1.8) | +0.033 | yes | no |
| Strat family L, 5 minute, any pattern, on the break; half at T1, half at T2 | 4378 | +0.041 (+2.2) | +0.00 / +0.12 / +0.05 / +0.03 / +0.00 | +0.073 | +0.009 | +0.077 (+2.2) | +0.010 (+1.5) | +0.022 | yes | no |
| Strat family L, 5 minute, any pattern, on the break; out at T2 | 4378 | +0.054 (+2.2) | +0.03 / +0.08 / +0.05 / +0.05 / +0.06 | +0.095 | +0.013 | +0.099 (+2.3) | +0.014 (+1.8) | +0.043 | yes | no |
| Strat family L, 15 minute, any pattern, on the break; out at T1 | 4020 | +0.034 (+2.1) | +0.06 / +0.02 / +0.02 / +0.03 / +0.04 | +0.056 | +0.010 | +0.060 (+2.0) | +0.011 (+1.5) | +0.014 | yes | no |
| Strat family T, 5 minute, 2-1-2, on the break; ratchet | 652 | +0.094 (+2.0) | +0.11 / +0.14 / +0.06 / +0.10 / +0.07 | +0.025 | +0.007 | +0.029 (+1.8) | +0.008 (+1.4) | +0.076 | yes | no |

The fifteen highest R per day on IWM among evaluable cells, whether or not they hold:

| Cell (entry and stop; exit) | IWM trades | IWM R per trade (z) | By block P1 to P5 | R per day | ATR per day | Less production on IWM, R per day (z) | In ATR (z) | Same cell on SPY and QQQ, R per trade | Holds | Holm |
|---|---|---|---|---|---|---|---|---|---|---|
| Strat family L, 5 minute, 2-2 reversal, on the break; ratchet | 4300 | +0.084 (+3.2) | +0.07 / +0.10 / +0.05 / +0.13 / +0.06 | +0.145 | +0.020 | +0.149 (+3.3) | +0.021 (+2.9) | +0.017 | yes | no |
| Strat family L, 5 minute, 2-2 reversal, on the break, 15/60 continuity; ratchet | 3694 | +0.081 (+2.9) | +0.12 / -0.05 / +0.03 / +0.12 / +0.17 | +0.120 | +0.017 | +0.125 (+3.0) | +0.018 (+2.6) | +0.042 | no | no |
| Strat family L, 5 minute, 2-2 reversal, on the break, 15/60 continuity; out at T2, stop to the fill at T1 | 3694 | +0.077 (+3.0) | +0.14 / -0.05 / +0.03 / +0.10 / +0.15 | +0.115 | +0.015 | +0.119 (+3.1) | +0.016 (+2.4) | +0.031 | no | no |
| Strat family L, 5 minute, 2-2 reversal, on the break; out at T2, stop to the fill at T1 | 4300 | +0.064 (+2.8) | +0.02 / +0.10 / +0.04 / +0.11 / +0.04 | +0.110 | +0.016 | +0.115 (+2.9) | +0.017 (+2.4) | +0.004 | yes | no |
| Strat family L, 5 minute, 2-2 reversal, on the break; out at T2 | 4300 | +0.063 (+2.6) | +0.02 / +0.06 / +0.05 / +0.11 / +0.06 | +0.109 | +0.017 | +0.114 (+2.6) | +0.018 (+2.4) | +0.009 | yes | no |
| Strat family L, 5 minute, any pattern, on the break; ratchet | 4378 | +0.061 (+2.4) | +0.04 / +0.10 / +0.06 / +0.07 / +0.03 | +0.107 | +0.014 | +0.111 (+2.5) | +0.015 (+2.0) | +0.033 | yes | no |
| Strat family L, 15 minute, 2-2 reversal, on the break; ratchet | 3697 | +0.070 (+3.1) | +0.08 / +0.02 / +0.13 / +0.06 / +0.05 | +0.104 | +0.015 | +0.108 (+3.0) | +0.016 (+2.0) | +0.034 | yes | no |
| Strat family L, 5 minute, 2-2 reversal, on the break, 15/60 continuity; out at T2 | 3694 | +0.067 (+2.3) | +0.13 / -0.08 / +0.07 / +0.07 / +0.13 | +0.099 | +0.013 | +0.104 (+2.4) | +0.015 (+2.1) | +0.031 | no | no |
| Strat family L, 5 minute, any pattern, on the break; out at T2 | 4378 | +0.054 (+2.2) | +0.03 / +0.08 / +0.05 / +0.05 / +0.06 | +0.095 | +0.013 | +0.099 (+2.3) | +0.014 (+1.8) | +0.043 | yes | no |
| Strat family L, 5 minute, any pattern, on the break, 15/60 continuity; out at T2 | 4037 | +0.057 (+2.1) | +0.14 / -0.07 / +0.05 / +0.07 / +0.09 | +0.093 | +0.010 | +0.097 (+2.2) | +0.012 (+1.6) | +0.029 | no | no |
| Strat family L, 5 minute, any pattern, on the break; out at T2, stop to the fill at T1 | 4378 | +0.053 (+2.4) | +0.04 / +0.10 / +0.05 / +0.05 / +0.02 | +0.092 | +0.011 | +0.097 (+2.4) | +0.013 (+1.8) | +0.033 | yes | no |
| Strat family L, 5 minute, any pattern, on the break, 15/60 continuity; out at T2, stop to the fill at T1 | 4037 | +0.057 (+2.3) | +0.13 / -0.02 / -0.00 / +0.10 / +0.08 | +0.092 | +0.011 | +0.097 (+2.4) | +0.012 (+1.7) | +0.031 | no | no |
| Strat family L, 5 minute, 2-2 reversal, on the break, 15/60 continuity; half at T1, half at T2 | 3694 | +0.061 (+2.8) | +0.11 / -0.03 / +0.02 / +0.09 / +0.11 | +0.091 | +0.012 | +0.095 (+2.8) | +0.013 (+2.0) | +0.022 | no | no |
| Strat family L, 15 minute, any pattern, on the break; out at T2 | 4020 | +0.055 (+2.7) | +0.09 / -0.04 / +0.12 / +0.02 / +0.09 | +0.089 | +0.015 | +0.094 (+2.6) | +0.016 (+2.1) | +0.028 | no | no |
| Strat family L, 5 minute, 2-2 reversal, on the break; half at T1, half at T2 | 4300 | +0.051 (+2.6) | -0.00 / +0.11 / +0.04 / +0.09 / +0.02 | +0.088 | +0.013 | +0.093 (+2.6) | +0.014 (+2.0) | -0.003 | no | no |

## Part 3: a strategy for IWM chosen walking forward, 2019 to 2026

Production on IWM over those years: -0.000 R per day, -0.000 ATR per day.

| Walk | Trades | R per trade | R per day (z against zero) | ATR per day | Less production on IWM, R per day (z) | In ATR per day (z) | Years ahead of production | Finds a strategy | Holm |
|---|---|---|---|---|---|---|---|---|---|
| W1 highest R per day, all earlier years | 3317 | +0.048 | +0.080 (+1.77) | +0.011 | +0.080 (+1.77) | +0.011 (+1.47) | 4 of 8 | no | no |
| W2 highest ATR per day, all earlier years | 3210 | +0.023 | +0.037 (+0.90) | +0.003 | +0.037 (+0.87) | +0.003 (+0.33) | 5 of 8 | no | no |
| W3 highest R per day, three years back | 3289 | +0.026 | +0.043 (+1.05) | +0.007 | +0.043 (+1.03) | +0.007 (+0.88) | 4 of 8 | no | no |
| W4 highest ATR per day, three years back | 2979 | +0.010 | +0.014 (+0.37) | +0.001 | +0.015 (+0.36) | +0.001 (+0.11) | 5 of 8 | no | no |

W1 highest R per day, all earlier years: what it chose.

| Year | Cell chosen from the past | Its R per day that year | Production on IWM that year |
|---|---|---|---|
| 2019 | Strat family L, 5 minute, 2-1-2, on the break; ratchet | -0.077 | +0.025 |
| 2020 | Strat family L, 5 minute, 2-1-2, on the break; out at T2, stop to the fill at T1 | -0.020 | -0.004 |
| 2021 | Strat family L, 5 minute, 2-2 reversal, on the break; ratchet | -0.120 | -0.009 |
| 2022 | Strat family L, 5 minute, 2-1-2, on the break; out at T2, stop to the fill at T1 | +0.163 | -0.056 |
| 2023 | Strat family L, 5 minute, 2-2 reversal, on the break; ratchet | +0.213 | -0.016 |
| 2024 | Strat family L, 5 minute, 2-2 reversal, on the break; ratchet | +0.264 | -0.007 |
| 2025 | Strat family L, 5 minute, 2-2 reversal, on the break; ratchet | +0.266 | +0.032 |
| 2026 | Strat family L, 5 minute, 2-2 reversal, on the break; ratchet | -0.057 | +0.036 |

W2 highest ATR per day, all earlier years: what it chose.

| Year | Cell chosen from the past | Its R per day that year | Production on IWM that year |
|---|---|---|---|
| 2019 | Strat family L, 15 minute, any pattern, on the break; out at T2 | -0.091 | +0.025 |
| 2020 | Strat family L, 5 minute, 2-2 reversal, on the break; ratchet | +0.078 | -0.004 |
| 2021 | Strat family L, 5 minute, 2-2 reversal, on the break; ratchet | -0.120 | -0.009 |
| 2022 | Opening range 15 minutes, range-multiple targets; out at T2 | -0.025 | -0.056 |
| 2023 | Strat family L, 5 minute, 2-2 reversal, on the break; ratchet | +0.213 | -0.016 |
| 2024 | Strat family L, 15 minute, 2-2 reversal, on the break; ratchet | +0.028 | -0.007 |
| 2025 | Strat family L, 5 minute, 2-2 reversal, on the break; ratchet | +0.266 | +0.032 |
| 2026 | Strat family L, 5 minute, 2-2 reversal, on the break; ratchet | -0.057 | +0.036 |

W3 highest R per day, three years back: what it chose.

| Year | Cell chosen from the past | Its R per day that year | Production on IWM that year |
|---|---|---|---|
| 2019 | Strat family L, 5 minute, 2-1-2, on the break; ratchet | -0.077 | +0.025 |
| 2020 | Strat family L, 5 minute, 2-1-2, on the break; out at T2, stop to the fill at T1 | -0.020 | -0.004 |
| 2021 | Strat family L, 5 minute, 2-2 reversal, on the break; ratchet | -0.120 | -0.009 |
| 2022 | Strat family L, 5 minute, any pattern, on the break; out at T1 | +0.182 | -0.056 |
| 2023 | Strat family L, 15 minute, 2-2 reversal, on the break; ratchet | +0.136 | -0.016 |
| 2024 | Strat family L, 15 minute, 2-2 reversal, on the break; ratchet | +0.028 | -0.007 |
| 2025 | Strat family L, 5 minute, 2-2 reversal, on the break; ratchet | +0.266 | +0.032 |
| 2026 | Strat family L, 5 minute, 2-2 reversal, on the break; ratchet | -0.057 | +0.036 |

W4 highest ATR per day, three years back: what it chose.

| Year | Cell chosen from the past | Its R per day that year | Production on IWM that year |
|---|---|---|---|
| 2019 | Strat family L, 15 minute, any pattern, on the break; out at T2 | -0.091 | +0.025 |
| 2020 | Strat family L, 5 minute, 2-2 reversal, on the break; ratchet | +0.078 | -0.004 |
| 2021 | Strat family L, 5 minute, 2-2 reversal, on the break; ratchet | -0.120 | -0.009 |
| 2022 | Opening range 15 minutes, range-multiple targets; out at T2 | -0.025 | -0.056 |
| 2023 | Strat family L, 60 minute, any pattern, on the break, 15/60 continuity; ratchet | +0.050 | -0.016 |
| 2024 | Strat family L, 15 minute, 2-2 reversal, on the break; ratchet | +0.028 | -0.007 |
| 2025 | Strat family L, 5 minute, 2-2 reversal, on the break; ratchet | +0.266 | +0.032 |
| 2026 | Strat family L, 5 minute, 2-2 reversal, on the break; out at T2 | -0.076 | +0.036 |

For contrast, no verdict: the best cell in hindsight over 2019 to 2026 is "Strat family L, 5 minute, 2-2 reversal, on the break; ratchet" at +0.156 R per day.

## Part 4: the Strat 5 minute 2-2 reversal at any brief level, on IWM

| Cell (entry and stop; exit) | IWM trades | IWM R per trade (z) | By block P1 to P5 | R per day | ATR per day | Less production on IWM, R per day (z) | In ATR (z) | Same cell on SPY and QQQ, R per trade | Holds | Holm |
|---|---|---|---|---|---|---|---|---|---|---|
| Strat family L, 5 minute, 2-2 reversal, on the break; ratchet | 4300 | +0.084 (+3.2) | +0.07 / +0.10 / +0.05 / +0.13 / +0.06 | +0.145 | +0.020 | +0.149 (+3.3) | +0.021 (+2.9) | +0.017 | yes | no |
| Strat family L, 5 minute, 2-2 reversal, on the break; out at T1 | 4300 | +0.039 (+2.1) | -0.02 / +0.11 / +0.03 / +0.07 / +0.00 | +0.067 | +0.009 | +0.071 (+2.1) | +0.011 (+1.5) | -0.010 | no | no |
| Strat family L, 5 minute, 2-2 reversal, on the break; out at T2 | 4300 | +0.063 (+2.6) | +0.02 / +0.06 / +0.05 / +0.11 / +0.06 | +0.109 | +0.017 | +0.114 (+2.6) | +0.018 (+2.4) | +0.009 | yes | no |
| Strat family L, 5 minute, 2-2 reversal, on the break; out at T2, stop to the fill at T1 | 4300 | +0.064 (+2.8) | +0.02 / +0.10 / +0.04 / +0.11 / +0.04 | +0.110 | +0.016 | +0.115 (+2.9) | +0.017 (+2.4) | +0.004 | yes | no |
| Strat family L, 5 minute, 2-2 reversal, on the break; half at T1, half at T2 | 4300 | +0.051 (+2.6) | -0.00 / +0.11 / +0.04 / +0.09 / +0.02 | +0.088 | +0.013 | +0.093 (+2.6) | +0.014 (+2.0) | -0.003 | no | no |
