# Fairer yardstick: results

Judged tests: 38. Test blocks P3 to P5, 1497 dates, 2374 baseline trades, baseline +0.107 R per day and +0.068 R per trade.

Per day: the difference from the baseline per date (for a filter: what dropping its dropped trades adds per date). Per trade: the difference in R per trade (for a filter: kept less dropped). z in brackets; blocks are P3 / P4 / P5.

| Id | Experiment | Rule | Trades | R per day, difference (z) | by block | R per trade, difference (z) | by block | ATR check | Catchable edge | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| A1 | Hold to the close (hold-v1) | P | 2374 | +0.016 (+1.20) | +0.043 / -0.011 / +0.017 | +0.010 (+1.20) | +0.026 / -0.007 / +0.011 | n/a | 0.039 R per day | REJECTED |
| A2 | Out at T1 or the stop (t1-or-loss-v1) | P | 2374 | -0.054 (-2.50) | -0.068 / +0.016 / -0.109 | -0.034 (-2.50) | -0.042 / +0.010 / -0.068 | n/a | 0.061 R per day | REJECTED |
| A3 | Half off at T1, half under the ratchet | P | 2374 | -0.027 (-2.50) | -0.034 / +0.008 / -0.055 | -0.017 (-2.50) | -0.021 / +0.005 / -0.034 | n/a | 0.030 R per day | REJECTED |
| A4 | Half off at T1, half held with the stop at the fill | P | 2374 | -0.027 (-2.48) | -0.032 / +0.009 / -0.057 | -0.017 (-2.48) | -0.020 / +0.006 / -0.036 | n/a | 0.030 R per day | REJECTED |
| A5 | Thirds at T1 and T2, last third under the ratchet | P | 2374 | -0.017 (-1.95) | -0.017 / +0.007 / -0.040 | -0.011 (-1.95) | -0.010 / +0.004 / -0.025 | n/a | 0.024 R per day | REJECTED |
| A6 | ATR trail, 1.00 ATR (chosen on P1 and P2) | P | 2374 | +0.012 (+0.91) | +0.042 / -0.011 / +0.006 | +0.008 (+0.91) | +0.025 / -0.007 / +0.004 | n/a | 0.037 R per day | REJECTED |
| A7 | Ratchet plus out on the opposite side's confirmed close | P | 2374 | +0.000 (n/a) | +0.000 / +0.000 / +0.000 | +0.000 (n/a) | +0.000 / +0.000 / +0.000 | n/a | 0.000 R per day | REJECTED |
| A8 | E11: out on a five-minute close back through the trigger before T1 | P | 2374 | -0.052 (-1.67) | +0.025 / -0.158 / -0.024 | -0.033 (-1.67) | +0.015 / -0.104 / -0.015 | n/a | 0.088 R per day | REJECTED |
| A9 | E11: out at 12:00 if T1 is untouched | P | 2374 | -0.049 (-2.03) | -0.007 / -0.091 / -0.048 | -0.031 (-2.03) | -0.004 / -0.060 / -0.030 | n/a | 0.067 R per day | REJECTED |
| A10 | E11: nearest level ahead as the first rung | P | 2374 | -0.025 (-1.06) | -0.023 / -0.060 / +0.007 | -0.016 (-1.06) | -0.014 / -0.039 / +0.004 | n/a | 0.067 R per day | REJECTED |
| A11 | E11: a third off at the nearest level ahead | P | 2374 | -0.021 (-1.89) | -0.016 / -0.026 / -0.022 | -0.013 (-1.90) | -0.010 / -0.017 / -0.014 | n/a | 0.031 R per day | REJECTED |
| B1 | Stop 0.75 ATR from the fill (chosen on P1 and P2) | P | 2374 | -0.079 (-2.73) | -0.109 / -0.053 / -0.076 | -0.050 (-2.74) | -0.067 / -0.035 / -0.047 | fail | 0.081 R per day | REJECTED |
| B2 | five-minute-floored-v1 stop | P | 2374 | +0.019 (+0.33) | +0.208 / -0.117 / -0.034 | +0.012 (+0.33) | +0.127 / -0.077 / -0.021 | fail | 0.162 R per day | REJECTED |
| B3 | Time stop: out after N minutes if T1 is untouched, N = 60 (chosen on P1 and P2) | P | 2374 | -0.037 (-1.19) | -0.004 / -0.060 / -0.047 | -0.023 (-1.19) | -0.003 / -0.039 / -0.029 | n/a | 0.086 R per day | REJECTED |
| B4 | Time stop: out after N minutes if behind the fill, N = 30 (chosen on P1 and P2) | P | 2374 | -0.012 (-0.64) | +0.022 / -0.027 / -0.031 | -0.008 (-0.64) | +0.013 / -0.018 / -0.019 | n/a | 0.054 R per day | REJECTED |
| C1 | Prior-month 50% cluster before 11:00, touch fill | E (added entry) | 250 | +0.045 (+3.08) | +0.031 / +0.046 / +0.059 | +0.272 (+3.10) | +0.193 / +0.356 / +0.279 | pass | 0.041 R per day | CANDIDATE |
| C2 | Prior-month 50% cluster before 11:00, next-open fill | E (added entry) | 247 | +0.043 (+2.93) | +0.017 / +0.056 / +0.057 | +0.261 (+2.94) | +0.105 / +0.443 / +0.270 | pass | 0.041 R per day | CANDIDATE |
| D-T 5m | Strat 2-1-2, 3-1-2, 2-2 on 5 minute bars at the trigger, brief plan | E | 2409 | -0.023 (-0.54) | -0.023 / -0.034 / -0.012 | -0.015 (-0.58) | -0.012 / -0.026 / -0.009 | n/a | 0.119 R per day | REJECTED |
| D-T 5m TFC | Strat 2-1-2, 3-1-2, 2-2 on 5 minute bars at the trigger, brief plan, with intraday continuity | E | 1889 | -0.036 (-0.93) | +0.014 / -0.019 / -0.102 | -0.011 (-0.42) | +0.031 / -0.002 / -0.060 | n/a | 0.109 R per day | REJECTED |
| D-T 15m | Strat 2-1-2, 3-1-2, 2-2 on 15 minute bars at the trigger, brief plan | E | 1198 | -0.088 (-1.91) | -0.132 / -0.103 / -0.028 | -0.043 (-1.22) | -0.116 / -0.064 / +0.047 | n/a | 0.129 R per day | REJECTED |
| D-T 15m TFC | Strat 2-1-2, 3-1-2, 2-2 on 15 minute bars at the trigger, brief plan, with intraday continuity | E | 979 | -0.080 (-1.78) | -0.120 / -0.056 / -0.065 | -0.026 (-0.75) | -0.113 / +0.005 / +0.017 | n/a | 0.126 R per day | REJECTED |
| D-T 60m | Strat 2-1-2, 3-1-2, 2-2 on 60 minute bars at the trigger, brief plan | E | 425 | -0.093 (-1.93) | -0.070 / -0.095 / -0.114 | -0.016 (-0.34) | -0.003 / -0.025 / -0.019 | n/a | 0.134 R per day | REJECTED |
| D-T 60m TFC | Strat 2-1-2, 3-1-2, 2-2 on 60 minute bars at the trigger, brief plan, with intraday continuity | E | 387 | -0.094 (-1.96) | -0.073 / -0.096 / -0.113 | -0.016 (-0.33) | -0.012 / -0.026 / -0.013 | n/a | 0.134 R per day | REJECTED |
| D-L 5m | Strat 2-1-2, 3-1-2, 2-2 on 5 minute bars at any brief level, setup-bar stop | E | 8067 | -0.081 (-0.75) | -0.007 / +0.012 / -0.248 | -0.063 (-1.94) | -0.035 / -0.049 / -0.103 | fail | 0.305 R per day | REJECTED |
| D-L 5m TFC | Strat 2-1-2, 3-1-2, 2-2 on 5 minute bars at any brief level, setup-bar stop, with intraday continuity | E | 7385 | -0.151 (-1.43) | -0.173 / -0.059 / -0.221 | -0.077 (-2.30) | -0.070 / -0.062 / -0.100 | fail | 0.296 R per day | REJECTED |
| D-L 15m | Strat 2-1-2, 3-1-2, 2-2 on 15 minute bars at any brief level, setup-bar stop | E | 7375 | +0.010 (+0.10) | +0.140 / -0.126 / +0.018 | -0.044 (-1.29) | -0.002 / -0.075 / -0.053 | fail | 0.277 R per day | REJECTED |
| D-L 15m TFC | Strat 2-1-2, 3-1-2, 2-2 on 15 minute bars at any brief level, setup-bar stop, with intraday continuity | E | 6565 | +0.017 (+0.17) | +0.216 / -0.202 / +0.036 | -0.039 (-1.14) | +0.022 / -0.092 / -0.046 | fail | 0.270 R per day | REJECTED |
| D-L 60m | Strat 2-1-2, 3-1-2, 2-2 on 60 minute bars at any brief level, setup-bar stop | E | 3830 | -0.088 (-1.27) | +0.072 / -0.069 / -0.266 | -0.060 (-1.67) | +0.012 / -0.056 / -0.135 | fail | 0.194 R per day | REJECTED |
| D-L 60m TFC | Strat 2-1-2, 3-1-2, 2-2 on 60 minute bars at any brief level, setup-bar stop, with intraday continuity | E | 3547 | -0.107 (-1.59) | +0.039 / -0.124 / -0.236 | -0.068 (-1.87) | +0.002 / -0.078 / -0.126 | fail | 0.189 R per day | REJECTED |
| E1 | Drop IWM (keep SPY and QQQ) | F | 846 | +0.003 (+0.12) | +0.030 / +0.003 / -0.025 | +0.112 (+2.39) | +0.157 / +0.119 / +0.059 | n/a | 0.132 R per trade | CANDIDATE |
| E2a | With the gap (any size) | F | 897 | -0.034 (-1.27) | -0.030 / -0.017 / -0.056 | +0.017 (+0.28) | +0.008 / +0.059 / -0.015 | n/a | 0.167 R per trade | REJECTED |
| E2b | With the gap, gap at least 0.156 ATR (fitted lower tercile) | F | 1054 | -0.032 (-0.91) | +0.015 / -0.043 / -0.067 | +0.072 (+1.21) | +0.155 / +0.037 / +0.020 | n/a | 0.165 R per trade | REJECTED |
| E3a | Prior day's bar agrees (CALL after 2U, PUT after 2D) | F | 864 | -0.097 (-2.60) | -0.046 / -0.100 / -0.145 | -0.094 (-1.53) | -0.034 / -0.081 / -0.163 | n/a | 0.172 R per trade | REJECTED |
| E3b | Prior day's bar, fitted classes kept: 1, 2D against, 2D with | F | 1156 | -0.077 (-2.36) | -0.049 / -0.140 / -0.041 | -0.068 (-1.18) | -0.059 / -0.221 / +0.069 | n/a | 0.162 R per trade | REJECTED |
| E4 | Stop width: wide only (cuts 0.296 and 0.438 ATR, fitted) | F | 969 | -0.103 (-2.50) | -0.140 / -0.076 / -0.092 | -0.102 (-1.93) | -0.236 / -0.040 / -0.049 | fail | 0.149 R per trade | REJECTED |
| E5a | Premarket relative volume: high only (cuts 0.63 and 1.08, fitted) | F | 725 | -0.104 (-2.55) | -0.098 / -0.081 / -0.132 | -0.087 (-1.50) | -0.122 / -0.007 / -0.120 | n/a | 0.163 R per trade | REJECTED |
| E5b | Relative volume into the entry: skip low (cuts 0.77 and 1.07, fitted) | F | 585 | -0.023 (-0.99) | -0.011 / -0.032 / -0.026 | +0.013 (+0.20) | +0.033 / -0.032 / +0.030 | n/a | 0.178 R per trade | REJECTED |
| F1 | Fitted pair: E1 not IWM and E5a premarket relative volume, high only | F | 479 | -0.108 (-2.52) | -0.081 / -0.080 / -0.163 | -0.086 (-1.40) | -0.061 / +0.042 / -0.220 | n/a | 0.173 R per trade | REJECTED |
