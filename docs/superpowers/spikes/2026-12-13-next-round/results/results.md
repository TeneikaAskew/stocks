# Next intraday round: results

Test blocks P3 to P5: 1497 dates, 2374 baseline trades. Holm family: 53 evaluable rows, strictest step p <= 0.00094 (z 3.11).

## Baseline

| Baseline | R per trade | R per day | R per day in ATR |
|---|---|---|---|
| Fixed ladder (targets strictly beyond the fill) | +0.067 | +0.107 | +0.033 |
| Production ladder | +0.068 | +0.107 | +0.034 |

Defect (a): 12 of 3609 trades had a target at or behind the fill; the R of 8 changes (8 in the test blocks).

| Block | Dates | Trades | Fixed R per trade | Fixed R per day | Fixed R per day in ATR | Production-ladder R per day |
|---|---|---|---|---|---|---|
| P1 2017-01-04 to 2018-12-27 | 499 | 576 | +0.049 | +0.057 | +0.030 | +0.057 |
| P2 2018-12-28 to 2020-12-18 | 499 | 659 | +0.031 | +0.041 | +0.012 | +0.041 |
| P3 2020-12-21 to 2022-12-13 | 499 | 814 | +0.050 | +0.081 | +0.011 | +0.081 |
| P4 2022-12-14 to 2024-12-09 | 499 | 760 | +0.070 | +0.107 | +0.044 | +0.109 |
| P5 2024-12-10 to 2026-12-07 | 499 | 800 | +0.082 | +0.132 | +0.045 | +0.132 |

## Step 0: power (500 draws)

| Rule | Template | Effect added | Detected by the rule | Rule plus strictest Holm step | Effect detected 70% of the time | Flag |
|---|---|---|---|---|---|---|
| P | hold less ratchet (ledger) (before the runs) | +0.03 R on every trade | 96% | 62% | +0.022 R on every trade |  |
| P | hold less ratchet (ledger) (before the runs) | +0.03 R on every date | 58% | 12% | +0.035 R on every date | under 70% |
| P | T1-or-loss less ratchet (ledger) (before the runs) | +0.03 R on every trade | 57% | 25% | +0.035 R on every trade | under 70% |
| P | T1-or-loss less ratchet (ledger) (before the runs) | +0.03 R on every date | 31% | 9% | +0.056 R on every date | under 70% |
| K | one third kept (before the runs; kept 271 / 253 / 267) | +0.05 R on every kept trade | 17% | 2% | +0.128 R per trade | under 70% |
| K | one half kept (before the runs; kept 407 / 380 / 400) | +0.05 R on every kept trade | 20% | 3% | +0.122 R per trade | under 70% |
| K | two thirds kept (before the runs; kept 543 / 507 / 533) | +0.05 R on every kept trade | 17% | 3% | +0.130 R per trade | under 70% |
| P | 1.1 (after the runs) | +0.03 R on every trade | 96% | 63% | +0.022 R on every trade |  |
| P | 1.1 (after the runs) | +0.03 R on every date | 58% | 12% | +0.035 R on every date | under 70% |
| P | 1.2 (after the runs) | +0.03 R on every trade | 98% | 84% | +0.018 R on every trade |  |
| P | 1.2 (after the runs) | +0.03 R on every date | 74% | 39% | +0.028 R on every date |  |
| P | 1.3 (after the runs) | +0.03 R on every trade | 98% | 82% | +0.018 R on every trade |  |
| P | 1.3 (after the runs) | +0.03 R on every date | 76% | 39% | +0.028 R on every date |  |
| P | 1.4 (after the runs) | +0.03 R on every trade | 76% | 39% | +0.028 R on every trade |  |
| P | 1.4 (after the runs) | +0.03 R on every date | 42% | 12% | +0.044 R on every date | under 70% |
| P | 1.5 (after the runs) | +0.03 R on every trade | 96% | 70% | +0.021 R on every trade |  |
| P | 1.5 (after the runs) | +0.03 R on every date | 58% | 15% | +0.033 R on every date | under 70% |
| P | 1.6 (after the runs) | +0.03 R on every trade | 37% | 8% | +0.049 R on every trade | under 70% |
| P | 1.6 (after the runs) | +0.03 R on every date | 18% | 3% | +0.077 R on every date | under 70% |
| P | 1.7 (after the runs) | +0.03 R on every trade | 39% | 10% | +0.046 R on every trade | under 70% |
| P | 1.7 (after the runs) | +0.03 R on every date | 18% | 4% | +0.073 R on every date | under 70% |
| P | 1.8 (after the runs) | +0.03 R on every trade | 11% | 1% | +0.088 R on every trade | under 70% |
| P | 1.8 (after the runs) | +0.03 R on every date | 5% | 0% | +0.139 R on every date | under 70% |
| P | 1.9 (after the runs) | +0.03 R on every trade | 27% | 3% | +0.051 R on every trade | under 70% |
| P | 1.9 (after the runs) | +0.03 R on every date | 12% | 1% | +0.080 R on every date | under 70% |
| K | 3.1 (after the runs; kept 521 / 486 / 521) | +0.05 R on every kept trade | 16% | 2% | +0.125 R per trade | under 70% |
| K | 3.2 (after the runs; kept 486 / 499 / 492) | +0.05 R on every kept trade | 18% | 2% | +0.127 R per trade | under 70% |
| K | 3.3 (after the runs; kept 371 / 372 / 362) | +0.05 R on every kept trade | 20% | 3% | +0.123 R per trade | under 70% |
| K | 3.4a (after the runs; kept 296 / 270 / 298) | +0.05 R on every kept trade | 15% | 2% | +0.127 R per trade | under 70% |
| K | 3.4b (after the runs; kept 399 / 369 / 388) | +0.05 R on every kept trade | 16% | 1% | +0.127 R per trade | under 70% |
| K | 3.5 (after the runs; kept 276 / 333 / 360) | +0.05 R on every kept trade | 20% | 2% | +0.120 R per trade | under 70% |
| K | 3.6 (after the runs; kept 619 / 593 / 598) | +0.05 R on every kept trade | 16% | 2% | +0.146 R per trade | under 70% |

## Step 1: exits and stops (Rule P)

| Variant | Trades P3 / P4 / P5 | R per trade | R per day | R per day in ATR | Test statistic | Rule passed | Holm passed |
|---|---|---|---|---|---|---|---|
| 1.1 Hold to the close | 814 / 760 / 800 | +0.078 | +0.124 | +0.042 | per day +0.017 (z +1.24, 2/3 blocks); per trade +0.011; in ATR per day +0.009 (z +1.27, 2/3) | no | no |
| 1.2 Half at T1, half under the ratchet | 814 / 760 / 800 | +0.051 | +0.080 | +0.023 | per day -0.026 (z -2.43, 1/3 blocks); per trade -0.017; in ATR per day -0.010 (z -2.25, 1/3) | no | no |
| 1.3 Half at T1, half held with the stop at the fill | 814 / 760 / 800 | +0.051 | +0.081 | +0.023 | per day -0.026 (z -2.41, 1/3 blocks); per trade -0.017; in ATR per day -0.010 (z -2.28, 1/3) | no | no |
| 1.4 ATR trail 0.5 | 814 / 760 / 800 | +0.066 | +0.104 | +0.031 | per day -0.002 (z -0.14, 1/3 blocks); per trade -0.002; in ATR per day -0.002 (z -0.26, 1/3) | no | no |
| 1.5 ATR trail 1.0 | 814 / 760 / 800 | +0.075 | +0.119 | +0.039 | per day +0.013 (z +0.96, 2/3 blocks); per trade +0.008; in ATR per day +0.006 (z +0.85, 2/3) | no | no |
| 1.6 Out on a five-minute close back through the trigger | 814 / 760 / 800 | +0.034 | +0.054 | +0.016 | per day -0.052 (z -1.67, 1/3 blocks); per trade -0.033; in ATR per day -0.017 (z -1.35, 1/3) | no | no |
| 1.7 Out at 12:00 | 814 / 760 / 800 | +0.032 | +0.051 | +0.010 | per day -0.055 (z -1.89, 0/3 blocks); per trade -0.035; in ATR per day -0.023 (z -1.97, 0/3) | no | no |
| 1.8 Stop: five-minute floored, ratchet | 814 / 760 / 800 | +0.078 | +0.124 | +0.012 | per day +0.017 (z +0.30, 1/3 blocks); per trade +0.011; in ATR per day -0.022 (z -1.87, 1/3) | no | no |
| 1.9 Stop: 0.25 ATR, ratchet | 814 / 760 / 800 | +0.065 | +0.103 | +0.026 | per day -0.004 (z -0.12, 2/3 blocks); per trade -0.003; in ATR per day -0.008 (z -0.84, 1/3) | no | no |

No verdict: every exit under every stop, test blocks (R per trade / R per day / R per day in ATR).

| Exit | structural (baseline) | five-minute floored | 0.25 ATR |
|---|---|---|---|
| Ratchet (baseline) | +0.067 / +0.107 / +0.033 | +0.078 / +0.124 / +0.012 | +0.065 / +0.103 / +0.026 |
| Hold to the close | +0.078 / +0.124 / +0.042 | +0.085 / +0.135 / +0.014 | +0.071 / +0.113 / +0.028 |
| Half at T1, half under the ratchet | +0.051 / +0.080 / +0.023 | +0.055 / +0.088 / +0.007 | +0.042 / +0.067 / +0.017 |
| Half at T1, half held with the stop at the fill | +0.051 / +0.081 / +0.023 | +0.053 / +0.084 / +0.007 | +0.042 / +0.066 / +0.017 |
| ATR trail 0.5 | +0.066 / +0.104 / +0.031 | +0.100 / +0.159 / +0.019 | +0.078 / +0.123 / +0.031 |
| ATR trail 1.0 | +0.075 / +0.119 / +0.039 | +0.083 / +0.132 / +0.011 | +0.069 / +0.110 / +0.028 |
| Out on a five-minute close back through the trigger | +0.034 / +0.054 / +0.016 | +0.071 / +0.113 / +0.014 | +0.039 / +0.062 / +0.016 |
| Out at 12:00 | +0.032 / +0.051 / +0.010 | +0.033 / +0.053 / +0.003 | +0.024 / +0.038 / +0.010 |

## Step 2: entries (Rule N)

| Variant | Trades P3 / P4 / P5 | R per trade | R per day | R per day in ATR | Test statistic | Rule passed | Holm passed |
|---|---|---|---|---|---|---|---|
| L 5m 2-1-2 Family L, 5 minute, 2-1-2 | 2155 / 2368 / 2335 | +0.011 | +0.050 | +0.002 | per day less baseline -0.056 (z -0.52); lines met 0/4 | no | no |
| L 5m 3-1-2 Family L, 5 minute, 3-1-2 | 850 / 823 / 862 | +0.077 | +0.131 | +0.011 | per day less baseline +0.024 (z +0.32); lines met 0/4 | no | no |
| L 5m 2-2 Family L, 5 minute, 2-2 reversal | 2593 / 2814 / 2834 | +0.027 | +0.149 | +0.017 | per day less baseline +0.042 (z +0.38); lines met 0/4 | no | no |
| L 5m any Family L, 5 minute, any of the three | 2633 / 2851 / 2877 | +0.024 | +0.134 | +0.013 | per day less baseline +0.027 (z +0.24); lines met 0/4 | no | no |
| L 5m 15/60 2-1-2 Family L, 5 minute, 2-1-2, with 15/60 continuity | 1714 / 1904 / 1856 | +0.032 | +0.115 | +0.011 | per day less baseline +0.008 (z +0.08); lines met 0/4 | no | no |
| L 5m 15/60 3-1-2 Family L, 5 minute, 3-1-2, with 15/60 continuity | 564 / 573 / 601 | +0.098 | +0.113 | +0.011 | per day less baseline +0.006 (z +0.09); lines met 0/4 | no | no |
| L 5m 15/60 2-2 Family L, 5 minute, 2-2 reversal, with 15/60 continuity | 2292 / 2506 / 2527 | +0.048 | +0.236 | +0.029 | per day less baseline +0.129 (z +1.18); lines met 0/4 | no | no |
| L 5m 15/60 any Family L, 5 minute, any of the three, with 15/60 continuity | 2458 / 2676 / 2700 | +0.035 | +0.181 | +0.020 | per day less baseline +0.074 (z +0.65); lines met 0/4 | no | no |
| L 15m 2-1-2 Family L, 15 minute, 2-1-2 | 1270 / 1345 / 1460 | +0.043 | +0.117 | +0.007 | per day less baseline +0.010 (z +0.12); lines met 0/4 | no | no |
| L 15m 3-1-2 Family L, 15 minute, 3-1-2 | 299 / 350 / 345 | -0.013 | -0.009 | -0.001 | per day less baseline -0.115 (z -2.04); lines met 0/4 | no | no |
| L 15m 2-2 Family L, 15 minute, 2-2 reversal | 2258 / 2445 / 2451 | +0.055 | +0.263 | +0.042 | per day less baseline +0.157 (z +1.54); lines met 1/4 | no | no |
| L 15m any Family L, 15 minute, any of the three | 2430 / 2627 / 2666 | +0.048 | +0.248 | +0.039 | per day less baseline +0.141 (z +1.40); lines met 1/4 | no | no |
| L 15m 15/60 2-1-2 Family L, 15 minute, 2-1-2, with 15/60 continuity | 1054 / 1142 / 1213 | +0.051 | +0.117 | +0.007 | per day less baseline +0.010 (z +0.12); lines met 0/4 | no | no |
| L 15m 15/60 3-1-2 Family L, 15 minute, 3-1-2, with 15/60 continuity | 263 / 315 / 310 | -0.023 | -0.014 | -0.002 | per day less baseline -0.120 (z -2.17); lines met 0/4 | no | no |
| L 15m 15/60 2-2 Family L, 15 minute, 2-2 reversal, with 15/60 continuity | 1947 / 2058 / 2106 | +0.051 | +0.208 | +0.036 | per day less baseline +0.101 (z +1.08); lines met 0/4 | no | no |
| L 15m 15/60 any Family L, 15 minute, any of the three, with 15/60 continuity | 2238 / 2400 / 2446 | +0.057 | +0.270 | +0.043 | per day less baseline +0.163 (z +1.61); lines met 1/4 | no | no |
| L 60m 2-1-2 Family L, 60 minute, 2-1-2 | 350 / 332 / 368 | +0.059 | +0.041 | +0.008 | per day less baseline -0.066 (z -1.13); lines met 0/4 | no | no |
| L 60m 3-1-2 Family L, 60 minute, 3-1-2 | 37 / 33 / 37 | +0.143 | +0.010 | +0.002 | per day less baseline -0.097 (z -1.96); lines met 0/4 | not evaluable | n/a |
| L 60m 2-2 Family L, 60 minute, 2-2 reversal | 981 / 1092 / 992 | +0.011 | +0.023 | -0.006 | per day less baseline -0.084 (z -1.28); lines met 0/4 | no | no |
| L 60m any Family L, 60 minute, any of the three | 1310 / 1407 / 1329 | +0.024 | +0.066 | +0.002 | per day less baseline -0.041 (z -0.54); lines met 0/4 | no | no |
| L 60m 15/60 2-1-2 Family L, 60 minute, 2-1-2, with 15/60 continuity | 347 / 327 / 367 | +0.060 | +0.042 | +0.008 | per day less baseline -0.065 (z -1.12); lines met 0/4 | no | no |
| L 60m 15/60 3-1-2 Family L, 60 minute, 3-1-2, with 15/60 continuity | 37 / 32 / 37 | +0.145 | +0.010 | +0.002 | per day less baseline -0.096 (z -1.96); lines met 0/4 | not evaluable | n/a |
| L 60m 15/60 2-2 Family L, 60 minute, 2-2 reversal, with 15/60 continuity | 973 / 1074 / 986 | +0.015 | +0.030 | -0.004 | per day less baseline -0.077 (z -1.18); lines met 0/4 | no | no |
| L 60m 15/60 any Family L, 60 minute, any of the three, with 15/60 continuity | 1299 / 1387 / 1324 | +0.027 | +0.073 | +0.004 | per day less baseline -0.034 (z -0.45); lines met 0/4 | no | no |
| T 5m 2-1-2 Family T, 5 minute, 2-1-2 | 408 / 430 / 405 | +0.102 | +0.084 | +0.024 | per day less baseline -0.022 (z -0.52); lines met 0/4 | no | no |
| T 5m 3-1-2 Family T, 5 minute, 3-1-2 | 111 / 106 / 95 | +0.111 | +0.023 | +0.004 | per day less baseline -0.084 (z -1.78); lines met 0/4 | not evaluable | n/a |
| T 5m 2-2 Family T, 5 minute, 2-2 reversal | 657 / 751 / 739 | +0.057 | +0.081 | +0.032 | per day less baseline -0.026 (z -0.63); lines met 0/4 | no | no |
| T 5m any Family T, 5 minute, any of the three | 770 / 842 / 828 | +0.066 | +0.108 | +0.034 | per day less baseline +0.001 (z +0.02); lines met 0/4 | no | no |
| T 5m 15/60 2-1-2 Family T, 5 minute, 2-1-2, with 15/60 continuity | 313 / 338 / 337 | +0.062 | +0.041 | +0.012 | per day less baseline -0.066 (z -1.57); lines met 0/4 | no | no |
| T 5m 15/60 3-1-2 Family T, 5 minute, 3-1-2, with 15/60 continuity | 83 / 72 / 73 | +0.023 | +0.004 | -0.001 | per day less baseline -0.103 (z -2.18); lines met 0/4 | not evaluable | n/a |
| T 5m 15/60 2-2 Family T, 5 minute, 2-2 reversal, with 15/60 continuity | 513 / 600 / 593 | +0.084 | +0.096 | +0.035 | per day less baseline -0.011 (z -0.28); lines met 1/4 | no | no |
| T 5m 15/60 any Family T, 5 minute, any of the three, with 15/60 continuity | 651 / 705 / 713 | +0.070 | +0.096 | +0.031 | per day less baseline -0.011 (z -0.28); lines met 0/4 | no | no |
| T 15m 2-1-2 Family T, 15 minute, 2-1-2 | 149 / 168 / 149 | +0.012 | +0.004 | +0.004 | per day less baseline -0.103 (z -2.19); lines met 0/4 | no | no |
| T 15m 3-1-2 Family T, 15 minute, 3-1-2 | 29 / 41 / 39 | +0.108 | +0.008 | +0.004 | per day less baseline -0.099 (z -2.06); lines met 0/4 | not evaluable | n/a |
| T 15m 2-2 Family T, 15 minute, 2-2 reversal | 352 / 396 / 355 | +0.048 | +0.036 | +0.022 | per day less baseline -0.071 (z -1.57); lines met 0/4 | no | no |
| T 15m any Family T, 15 minute, any of the three | 414 / 447 / 418 | +0.030 | +0.025 | +0.018 | per day less baseline -0.081 (z -1.82); lines met 0/4 | no | no |
| T 15m 15/60 2-1-2 Family T, 15 minute, 2-1-2, with 15/60 continuity | 129 / 145 / 133 | +0.039 | +0.011 | +0.007 | per day less baseline -0.096 (z -2.04); lines met 0/4 | no | no |
| T 15m 15/60 3-1-2 Family T, 15 minute, 3-1-2, with 15/60 continuity | 26 / 36 / 34 | +0.107 | +0.007 | +0.004 | per day less baseline -0.100 (z -2.08); lines met 0/4 | not evaluable | n/a |
| T 15m 15/60 2-2 Family T, 15 minute, 2-2 reversal, with 15/60 continuity | 288 / 324 / 296 | +0.058 | +0.035 | +0.018 | per day less baseline -0.071 (z -1.56); lines met 0/4 | no | no |
| T 15m 15/60 any Family T, 15 minute, any of the three, with 15/60 continuity | 357 / 389 / 367 | +0.050 | +0.037 | +0.021 | per day less baseline -0.070 (z -1.55); lines met 0/4 | no | no |
| T 60m 2-1-2 Family T, 60 minute, 2-1-2 | 30 / 37 / 51 | +0.065 | +0.005 | +0.002 | per day less baseline -0.102 (z -2.11); lines met 0/4 | not evaluable | n/a |
| T 60m 3-1-2 Family T, 60 minute, 3-1-2 | 2 / 4 / 3 | +0.055 | +0.000 | +0.000 | per day less baseline -0.106 (z -2.21); lines met 0/4 | not evaluable | n/a |
| T 60m 2-2 Family T, 60 minute, 2-2 reversal | 97 / 113 / 96 | +0.065 | +0.013 | +0.007 | per day less baseline -0.093 (z -1.95); lines met 0/4 | not evaluable | n/a |
| T 60m any Family T, 60 minute, any of the three | 127 / 152 / 146 | +0.060 | +0.017 | +0.008 | per day less baseline -0.090 (z -1.88); lines met 0/4 | no | no |
| T 60m 15/60 2-1-2 Family T, 60 minute, 2-1-2, with 15/60 continuity | 29 / 37 / 51 | +0.065 | +0.005 | +0.002 | per day less baseline -0.102 (z -2.11); lines met 0/4 | not evaluable | n/a |
| T 60m 15/60 3-1-2 Family T, 60 minute, 3-1-2, with 15/60 continuity | 2 / 4 / 3 | +0.055 | +0.000 | +0.000 | per day less baseline -0.106 (z -2.21); lines met 0/4 | not evaluable | n/a |
| T 60m 15/60 2-2 Family T, 60 minute, 2-2 reversal, with 15/60 continuity | 97 / 110 / 95 | +0.069 | +0.014 | +0.007 | per day less baseline -0.093 (z -1.94); lines met 0/4 | not evaluable | n/a |
| T 60m 15/60 any Family T, 60 minute, any of the three, with 15/60 continuity | 126 / 149 / 145 | +0.063 | +0.018 | +0.008 | per day less baseline -0.089 (z -1.86); lines met 0/4 | no | no |

Prior-month 50% cluster, forward: sessions 2026-11-19 to 2026-12-11 (16 sessions). No verdict.

| Fill | Symbol | Day | Time | Direction | Levels | Entry | Stop | Outcome | R | R in ATR |
|---|---|---|---|---|---|---|---|---|---|---|
| touch | IWM | 2026-12-08 | 09:31 | down | PDC/PM 50%/PMK_L | 271.25 | 271.95 | target | +0.80 | +0.112 |
| touch | QQQ | 2026-12-10 | 09:37 | up | PDC/PDH/PM 50%/PWC | 653.81 | 652.06 | stop | -1.00 | -0.101 |
| next-open | IWM | 2026-12-08 | 09:31 | down | PDC/PM 50%/PMK_L | 271.35 | 271.95 | target | +1.12 | +0.133 |
| next-open | QQQ | 2026-12-10 | 09:37 | up | PDC/PDH/PM 50%/PWC | 654.59 | 652.06 | stop | -1.00 | -0.146 |
| touch total | | | | | | | | 2 entries | -0.20 | +0.011 |
| next-open total | | | | | | | | 2 entries | +0.12 | -0.013 |

## Step 3: filters (Rule K)

| Variant | Trades P3 / P4 / P5 | R per trade | R per day | R per day in ATR | Test statistic | Rule passed | Holm passed |
|---|---|---|---|---|---|---|---|
| 3.1 Drop IWM: SPY and QQQ | 521 / 486 / 521 | +0.108 | +0.110 | +0.034 | kept +0.108 less dropped -0.006 = +0.114 per trade (Welch z +2.32, 3/3 blocks); dropping adds +0.003 per day (z +0.15) | yes | no |
| 3.2 With the gap | 486 / 499 / 492 | +0.075 | +0.074 | +0.020 | kept +0.075 less dropped +0.055 = +0.019 per trade (Welch z +0.39, 2/3 blocks); dropping adds -0.033 per day (z -1.22) | no | no |
| 3.3 Side: CALL only | 371 / 372 / 362 | +0.074 | +0.055 | +0.018 | kept +0.074 less dropped +0.061 = +0.013 per trade (Welch z +0.26, 1/3 blocks); dropping adds -0.052 per day (z -1.40) | no | no |
| 3.4a Prior day's bar agrees: prior day agrees | 296 / 270 / 298 | +0.004 | +0.002 | -0.004 | kept +0.004 less dropped +0.098 = -0.093 per trade (Welch z -1.84, 0/3 blocks); dropping adds -0.096 per day (z -2.59) | no | no |
| 3.4b Prior day's bar type: classes 1, 2D against, 2D with | 399 / 369 / 388 | +0.030 | +0.023 | +0.004 | kept +0.030 less dropped +0.096 = -0.066 per trade (Welch z -1.36, 1/3 blocks); dropping adds -0.076 per day (z -2.32) | no | no |
| 3.5 Stop width terciles: stop width, wide only | 276 / 333 / 360 | +0.006 | +0.004 | +0.005 | kept +0.006 less dropped +0.109 = -0.103 per trade (Welch z -2.26, 0/3 blocks); dropping adds -0.103 per day (z -2.50); in ATR per trade -0.023 (z -1.16) | no | no |
| 3.6 First five minutes' relative volume: first five minutes' volume, skip low | 619 / 593 / 598 | +0.057 | +0.068 | +0.021 | kept +0.057 less dropped +0.102 = -0.045 per trade (Welch z -0.74, 1/3 blocks); dropping adds -0.038 per day (z -1.66) | no | no |

## Step 4: two-factor combinations (Rule K)

Step 3 survivors: 3.1.

| Variant | Trades P3 / P4 / P5 | R per trade | R per day | R per day in ATR | Test statistic | Rule passed | Holm passed |
|---|---|---|---|---|---|---|---|
| 4.F Drop IWM and Prior day's bar type | 264 / 255 / 310 | +0.069 | +0.038 | +0.010 | kept +0.069 less dropped +0.060 = +0.009 per trade (Welch z +0.18, 2/3 blocks); dropping adds -0.060 per day (z -1.65) | no | no |

No verdict: all fifteen pairs, walk-forward thresholds, test blocks.

| Pair | Kept P3 / P4 / P5 | Kept R per trade | Dropped R per trade | Difference | Welch z | Blocks |
|---|---|---|---|---|---|---|
| 3.1 + 3.2 | 308 / 321 / 327 | +0.125 | +0.028 | +0.097 | +1.92 | 3/3 |
| 3.1 + 3.3 | 235 / 238 / 238 | +0.139 | +0.037 | +0.103 | +1.95 | 2/3 |
| 3.1 + 3.4b | 264 / 255 / 310 | +0.069 | +0.060 | +0.009 | +0.18 | 2/3 |
| 3.1 + 3.5 | 176 / 276 / 283 | +0.134 | +0.038 | +0.096 | +1.72 | 2/3 |
| 3.1 + 3.6 | 392 / 372 / 177 | +0.092 | +0.051 | +0.041 | +0.83 | 2/3 |
| 3.2 + 3.3 | 230 / 261 / 252 | +0.081 | +0.061 | +0.019 | +0.37 | 1/3 |
| 3.2 + 3.4b | 243 / 266 / 306 | +0.022 | +0.085 | -0.063 | -1.23 | 0/3 |
| 3.2 + 3.5 | 163 / 292 / 294 | +0.057 | +0.072 | -0.016 | -0.29 | 2/3 |
| 3.2 + 3.6 | 374 / 390 / 170 | +0.053 | +0.076 | -0.023 | -0.47 | 1/3 |
| 3.3 + 3.4b | 191 / 336 / 283 | +0.034 | +0.078 | -0.044 | -0.88 | 1/3 |
| 3.3 + 3.5 | 121 / 222 / 202 | +0.032 | +0.078 | -0.046 | -0.79 | 1/3 |
| 3.3 + 3.6 | 286 / 273 / 132 | +0.064 | +0.069 | -0.005 | -0.09 | 1/3 |
| 3.4b + 3.5 | 160 / 231 / 290 | +0.002 | +0.088 | -0.087 | -1.60 | 0/3 |
| 3.4b + 3.6 | 318 / 280 / 152 | +0.018 | +0.084 | -0.067 | -1.30 | 1/3 |
| 3.5 + 3.6 | 249 / 280 / 109 | -0.035 | +0.105 | -0.140 | -2.60 | 0/3 |

## Audit defect (c): the monitor's with-stop window

3269 of 3431 stored alerts scored, 2026-05-01 to 2026-12-07. Stored move per alert -0.070 R (-0.007 ATR).

| Window | Alerts stopped first | Share | R with the stop, per alert | In ATR, per alert | Per date (SE) |
|---|---|---|---|---|---|
| Old: bar holding the alert through bar holding the exit | 1569 | 48% | -0.004 | -0.000 | -0.083 (0.773) |
| New: bars wholly after the alert and before the exit | 1553 | 48% | -0.003 | -0.000 | -0.068 (0.772) |
