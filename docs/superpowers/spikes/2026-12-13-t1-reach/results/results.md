# T1 reach: results

Test blocks P3 to P5, 1497 dates. Production: 34% reach (38% / 34% / 33% / 35% / 34% in P1 to P5), 1.59 trades a day, +0.068 R per trade and +0.107 R per day under the ratchet.

## 1. Every variant with a trade list, ranked by T1 reach on the test blocks

Reach and banked are of all trades. Reward at T1 is the median distance to T1 in stop distances. R per trade and R per day are under the variant's own exit (the ratchet). Rule H: at least 100 trades a block, reach above production's in every test block, pooled difference at least 1.96 SE.

| # | Variant | Source | Trades a day | Reach | Reach P1 / P2 / P3 / P4 / P5 | Banked | Reward at T1 | Risk in ATR | R per trade | R per day | Reach less production (z) | Rule H |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Trigger: nearest structural level, full ladder | reruns of 2026-12-12 | 1.30 | 75% | 74% / 73% / 75% / 74% / 76% | 75% | 0.17 R | 0.73 | +0.016 | +0.021 | +41 pts (+30.4) | yes |
| 2 | Trigger: nearest level of any kind, full ladder | reruns of 2026-12-12 | 1.36 | 70% | 67% / 70% / 69% / 69% / 70% | 70% | 0.34 R | 0.37 | +0.034 | +0.046 | +36 pts (+26.9) | yes |
| 3 | Trigger: nearest level at least a floor away, full ladder | reruns of 2026-12-12 | 1.86 | 69% | 70% / 70% / 68% / 70% / 70% | 69% | 0.30 R | 0.46 | +0.015 | +0.027 | +36 pts (+30.4) | yes |
| 4 | Ladder: every level beyond the trigger (full) | reruns of 2026-12-12 | 1.89 | 64% | 64% / 63% / 64% / 64% / 63% | 64% | 0.43 R | 0.44 | +0.032 | +0.061 | +30 pts (+28.5) | yes |
| 5 | Trigger: nearest structural level, full ladder, five-minute stop | reruns of 2026-12-12 | 1.30 | 61% | 56% / 59% / 62% / 60% / 61% | 61% | 0.59 R | 0.17 | +0.030 | +0.039 | +27 pts (+18.6) | yes |
| 6 | Production's trades, T1 from the trigger: under 0.30 ATR | production's own trades | 0.19 | 59% | 71% / 56% / 63% / 63% / 53% | 59% | 0.54 R | 0.44 | +0.028 | +0.005 | +25 pts (+9.2) | not evaluable |
| 7 | Trigger: nearest any level, full ladder, five-minute stop | reruns of 2026-12-12 | 1.36 | 58% | 54% / 59% / 60% / 57% / 58% | 58% | 0.69 R | 0.17 | +0.045 | +0.062 | +25 pts (+17.1) | yes |
| 8 | Production's trades, T1 from the fill: under 0.30 ATR | production's own trades | 0.42 | 58% | 65% / 56% / 59% / 61% / 55% | 58% | 0.54 R | 0.46 | +0.029 | +0.012 | +24 pts (+14.0) | yes |
| 9 | Ladder: nearest level first | reruns of 2026-12-12 | 1.59 | 58% | 62% / 60% / 57% / 59% / 56% | 58% | 0.53 R | 0.44 | +0.045 | +0.071 | +24 pts (+26.0) | yes |
| 10 | Trigger: nearest any at least a floor away, full ladder, five-minute stop | reruns of 2026-12-12 | 1.86 | 56% | 53% / 56% / 56% / 55% / 55% | 55% | 0.80 R | 0.18 | +0.032 | +0.059 | +22 pts (+17.0) | yes |
| 11 | Opening range 15 minutes, range-multiple targets | first round | 2.31 | 55% | 55% / 56% / 57% / 54% / 55% | 55% | 0.73 R | 0.36 | +0.036 | +0.084 | +22 pts (+16.5) | yes |
| 12 | Ladder: builder's targets without spacing | reruns of 2026-12-12 | 1.72 | 54% | 54% / 56% / 53% / 55% / 55% | 54% | 0.56 R | 0.43 | +0.042 | +0.073 | +20 pts (+23.0) | yes |
| 13 | Strat on 15 minute bars at any brief level, setup-bar stop, next-open fill | second round | 4.93 | 52% | 51% / 50% / 52% / 52% / 52% | 52% | 0.83 R | 0.18 | +0.024 | +0.118 | +18 pts (+14.1) | yes |
| 14 | Strat family L, 15 minute, 2-2 reversal, on the break | third round | 4.78 | 51% | 48% / 49% / 52% / 51% / 50% | 51% | 0.83 R | 0.18 | +0.055 | +0.263 | +17 pts (+13.4) | yes |
| 15 | Strat family L, 15 minute, any pattern, on the break | third round | 5.16 | 51% | 50% / 48% / 50% / 51% / 51% | 51% | 0.82 R | 0.18 | +0.048 | +0.248 | +17 pts (+13.4) | yes |
| 16 | Strat on 15 minute bars at any brief level, setup-bar stop, next-open fill, 5/15/60 continuity | second round | 4.39 | 50% | 50% / 49% / 50% / 50% / 50% | 50% | 0.92 R | 0.17 | +0.028 | +0.124 | +16 pts (+12.8) | yes |
| 17 | Strat on 5 minute bars at any brief level, setup-bar stop, next-open fill | second round | 5.39 | 49% | 49% / 49% / 48% / 49% / 50% | 49% | 0.99 R | 0.14 | +0.005 | +0.026 | +15 pts (+12.1) | yes |
| 18 | Strat family L, 5 minute, any pattern, on the break | third round | 5.59 | 49% | 49% / 49% / 50% / 50% / 48% | 49% | 0.95 R | 0.13 | +0.024 | +0.134 | +15 pts (+12.1) | yes |
| 19 | Strat family L, 15 minute, any pattern, on the break, 15/60 continuity | third round | 4.73 | 49% | 48% / 46% / 48% / 49% / 49% | 49% | 0.90 R | 0.17 | +0.057 | +0.270 | +15 pts (+12.0) | yes |
| 20 | Strat family L, 15 minute, 2-2 reversal, on the break, 15/60 continuity | third round | 4.08 | 49% | 47% / 46% / 50% / 50% / 47% | 49% | 0.91 R | 0.17 | +0.051 | +0.208 | +15 pts (+11.8) | yes |
| 21 | Strat family L, 5 minute, 2-2 reversal, on the break | third round | 5.51 | 49% | 48% / 46% / 49% / 50% / 47% | 49% | 0.95 R | 0.13 | +0.027 | +0.149 | +15 pts (+11.8) | yes |
| 22 | Strat family L, 60 minute, 2-2 reversal, on the break | third round | 2.05 | 48% | 49% / 46% / 51% / 48% / 47% | 48% | 0.59 R | 0.27 | +0.011 | +0.023 | +15 pts (+9.4) | yes |
| 23 | Strat family L, 60 minute, 2-2 reversal, on the break, 15/60 continuity | third round | 2.03 | 48% | 49% / 46% / 51% / 48% / 47% | 48% | 0.59 R | 0.27 | +0.015 | +0.030 | +15 pts (+9.4) | yes |
| 24 | Strat on 60 minute bars at any brief level, setup-bar stop, next-open fill, 5/15/60 continuity | second round | 2.37 | 48% | 50% / 47% / 51% / 47% / 46% | 48% | 0.63 R | 0.27 | -0.000 | -0.000 | +14 pts (+9.5) | yes |
| 25 | Strat on 60 minute bars at any brief level, setup-bar stop, next-open fill | second round | 2.56 | 48% | 51% / 47% / 50% / 48% / 45% | 48% | 0.64 R | 0.26 | +0.008 | +0.020 | +14 pts (+9.5) | yes |
| 26 | Ladder: brief targets plus range midpoints | reruns of 2026-12-12 | 1.59 | 47% | 51% / 49% / 47% / 47% / 45% | 47% | 0.75 R | 0.44 | +0.067 | +0.106 | +13 pts (+17.5) | yes |
| 27 | Strat family L, 60 minute, any pattern, on the break | third round | 2.70 | 46% | 49% / 45% / 49% / 46% / 44% | 46% | 0.63 R | 0.26 | +0.024 | +0.066 | +12 pts (+8.5) | yes |
| 28 | Strat family L, 60 minute, any pattern, on the break, 15/60 continuity | third round | 2.68 | 46% | 49% / 45% / 49% / 46% / 44% | 46% | 0.63 R | 0.26 | +0.027 | +0.073 | +12 pts (+8.5) | yes |
| 29 | Strat on 5 minute bars at any brief level, setup-bar stop, next-open fill, 5/15/60 continuity | second round | 4.93 | 46% | 49% / 47% / 44% / 46% / 48% | 46% | 1.08 R | 0.13 | -0.009 | -0.044 | +12 pts (+9.9) | yes |
| 30 | Strat family L, 5 minute, any pattern, on the break, 15/60 continuity | third round | 5.23 | 46% | 48% / 46% / 45% / 46% / 46% | 46% | 1.04 R | 0.12 | +0.035 | +0.181 | +12 pts (+9.4) | yes |
| 31 | Ladder: brief targets plus ATR guides | reruns of 2026-12-12 | 1.59 | 45% | 47% / 43% / 46% / 48% / 43% | 45% | 0.83 R | 0.44 | +0.067 | +0.106 | +11 pts (+16.5) | yes |
| 32 | Strat family L, 5 minute, 2-1-2, on the break | third round | 4.58 | 45% | 47% / 45% / 47% / 44% / 45% | 45% | 1.12 R | 0.11 | +0.011 | +0.050 | +11 pts (+8.8) | yes |
| 33 | Strat family L, 5 minute, 2-2 reversal, on the break, 15/60 continuity | third round | 4.89 | 45% | 48% / 44% / 45% / 46% / 45% | 45% | 1.09 R | 0.12 | +0.048 | +0.236 | +11 pts (+9.0) | yes |
| 34 | Strat family L, 15 minute, 2-1-2, on the break | third round | 2.72 | 45% | 49% / 45% / 46% / 44% / 46% | 45% | 1.06 R | 0.14 | +0.043 | +0.117 | +11 pts (+8.2) | yes |
| 35 | Strat family L, 5 minute, 3-1-2, on the break, 15/60 continuity | third round | 1.16 | 45% | 43% / 42% / 46% / 47% / 43% | 45% | 1.03 R | 0.11 | +0.098 | +0.113 | +11 pts (+6.7) | yes |
| 36 | Opening range 30 minutes, range-multiple targets | first round | 2.05 | 45% | 47% / 47% / 43% / 48% / 44% | 45% | 0.79 R | 0.45 | +0.043 | +0.088 | +11 pts (+7.9) | yes |
| 37 | Strat family L, 5 minute, 3-1-2, on the break | third round | 1.69 | 45% | 46% / 45% / 46% / 46% / 43% | 45% | 1.07 R | 0.11 | +0.077 | +0.131 | +11 pts (+7.2) | yes |
| 38 | Strat family L, 15 minute, 2-1-2, on the break, 15/60 continuity | third round | 2.28 | 44% | 47% / 43% / 44% / 44% / 45% | 44% | 1.10 R | 0.14 | +0.051 | +0.117 | +10 pts (+7.4) | yes |
| 39 | Strat family L, 5 minute, 2-1-2, on the break, 15/60 continuity | third round | 3.66 | 44% | 45% / 43% / 45% / 43% / 44% | 44% | 1.18 R | 0.11 | +0.032 | +0.115 | +10 pts (+7.8) | yes |
| 40 | Strat family L, 15 minute, 3-1-2, on the break, 15/60 continuity | third round | 0.59 | 42% | 49% / 43% / 40% / 47% / 40% | 42% | 1.08 R | 0.14 | -0.023 | -0.014 | +9 pts (+4.2) | yes |
| 41 | Production's trades, T1 from the trigger: 0.30 to 0.60 ATR | production's own trades | 0.81 | 42% | 41% / 40% / 42% / 45% / 41% | 42% | 0.93 R | 0.43 | +0.058 | +0.047 | +8 pts (+8.6) | yes |
| 42 | Strat family L, 15 minute, 3-1-2, on the break | third round | 0.66 | 42% | 50% / 45% / 41% / 47% / 39% | 42% | 1.08 R | 0.14 | -0.013 | -0.009 | +8 pts (+4.3) | yes |
| 43 | E12: confirm the close beyond the next level past the trigger | record E12, rebuilt here | 1.04 | 42% | 47% / 41% / 41% / 43% / 43% | 42% | 0.73 R | 0.56 | +0.055 | +0.057 | +8 pts (+8.5) | yes |
| 44 | Strat family L, 60 minute, 3-1-2, on the break, 15/60 continuity | third round | 0.07 | 42% | 64% / 38% / 49% / 38% / 38% | 42% | 0.68 R | 0.23 | +0.145 | +0.010 | +8 pts (+1.5) | not evaluable |
| 45 | Strat family L, 60 minute, 3-1-2, on the break | third round | 0.07 | 41% | 62% / 38% / 49% / 36% / 38% | 41% | 0.68 R | 0.23 | +0.143 | +0.010 | +7 pts (+1.4) | not evaluable |
| 46 | Strat family L, 60 minute, 2-1-2, on the break | third round | 0.70 | 40% | 47% / 45% / 43% / 39% / 38% | 40% | 0.82 R | 0.21 | +0.059 | +0.041 | +6 pts (+3.2) | yes |
| 47 | Strat family L, 60 minute, 2-1-2, on the break, 15/60 continuity | third round | 0.70 | 40% | 47% / 45% / 43% / 39% / 38% | 40% | 0.82 R | 0.21 | +0.060 | +0.042 | +6 pts (+3.2) | yes |
| 48 | Production's trades, Stop width: wide third (from 0.44) | production's own trades | 0.65 | 39% | 47% / 46% / 39% / 41% / 36% | 39% | 0.73 R | 0.62 | +0.007 | +0.005 | +5 pts (+3.8) | yes |
| 49 | Production's trades, Prior day's bar 1 | production's own trades | 0.17 | 38% | 49% / 36% / 30% / 39% / 45% | 38% | 1.05 R | 0.42 | +0.077 | +0.013 | +5 pts (+1.5) | not evaluable |
| 50 | Production's trades, Against the gap | production's own trades | 0.60 | 37% | 39% / 35% / 39% / 39% / 33% | 37% | 1.04 R | 0.45 | +0.058 | +0.034 | +3 pts (+2.2) | no |
| 51 | Production's trades, First five minutes' volume: high third (from 1.04) | production's own trades | 0.58 | 37% | 42% / 40% / 36% / 41% / 35% | 37% | 1.00 R | 0.52 | +0.061 | +0.035 | +3 pts (+2.3) | yes |
| 52 | Confirmation on a 15 minute close | first round | 1.40 | 37% | 42% / 36% / 37% / 38% / 36% | 37% | 0.95 R | 0.49 | +0.060 | +0.084 | +3 pts (+6.5) | yes |
| 53 | No entry before 10:00 | first round | 1.31 | 36% | 42% / 37% / 35% / 38% / 37% | 36% | 0.91 R | 0.52 | +0.052 | +0.067 | +3 pts (+4.0) | yes |
| 54 | Stop: 1.00 ATR from the fill | second and third rounds | 1.59 | 36% | 40% / 36% / 36% / 37% / 36% | 36% | 0.43 R | 1.00 | +0.009 | +0.015 | +2 pts (+7.3) | yes |
| 55 | Stop: 0.75 ATR from the fill | second and third rounds | 1.59 | 36% | 40% / 36% / 36% / 37% / 36% | 36% | 0.58 R | 0.75 | +0.018 | +0.028 | +2 pts (+7.2) | yes |
| 56 | Production's trades, T1 from the fill: 0.30 to 0.60 ATR | production's own trades | 0.67 | 36% | 32% / 34% / 36% / 37% / 35% | 36% | 1.13 R | 0.41 | +0.083 | +0.056 | +2 pts (+2.0) | yes |
| 57 | Production's trades, Prior day's bar 2U against | production's own trades | 0.35 | 36% | 42% / 32% / 32% / 45% / 33% | 36% | 1.17 R | 0.41 | +0.147 | +0.052 | +2 pts (+1.1) | no |
| 58 | Confirmation on a 10 minute close | first round | 1.50 | 36% | 40% / 36% / 35% / 38% / 36% | 36% | 1.04 R | 0.46 | +0.062 | +0.092 | +2 pts (+7.0) | yes |
| 59 | ATR guides as targets on blank cards | 2026-12-08 experiments | 1.89 | 36% | 39% / 34% / 34% / 37% / 36% | 36% | 1.10 R | 0.44 | +0.063 | +0.119 | +2 pts (+4.1) | yes |
| 60 | Opened-through sessions entered | 2026-12-08 experiments | 1.76 | 35% | 38% / 35% / 34% / 36% / 35% | 35% | 1.14 R | 0.44 | +0.091 | +0.160 | +1 pts (+2.6) | yes |
| 61 | Production's trades, Prior day's bar 3 | production's own trades | 0.16 | 35% | 31% / 36% / 33% / 40% / 32% | 35% | 1.14 R | 0.48 | +0.058 | +0.009 | +1 pts (+0.3) | not evaluable |
| 62 | Production's trades, Stop width: middle third | production's own trades | 0.53 | 35% | 38% / 32% / 34% / 36% / 34% | 35% | 1.16 R | 0.37 | +0.082 | +0.044 | +1 pts (+0.5) | no |
| 63 | Stop: 0.50 ATR from the fill | second and third rounds | 1.59 | 35% | 38% / 35% / 33% / 36% / 34% | 35% | 0.86 R | 0.50 | +0.015 | +0.024 | +1 pts (+2.1) | yes |
| 64 | Production's trades, PUT | production's own trades | 0.85 | 34% | 40% / 34% / 31% / 40% / 33% | 34% | 1.14 R | 0.44 | +0.063 | +0.054 | +0 pts (+0.3) | no |
| 65 | Production's trades, Prior day's bar 2D against | production's own trades | 0.30 | 34% | 34% / 37% / 37% / 26% / 39% | 34% | 1.10 R | 0.46 | +0.075 | +0.023 | +0 pts (+0.0) | no |
| 66 | Re-entry after a stop, structural stop | reruns of 2026-12-12 | 1.62 | 34% | 37% / 34% / 33% / 35% / 34% | 34% | 1.16 R | 0.43 | +0.074 | +0.120 | +0 pts (+0.2) | no |
| 67 | Production's trades, IWM | production's own trades | 0.57 | 34% | 39% / 32% / 33% / 34% / 34% | 34% | 1.15 R | 0.43 | -0.005 | -0.003 | +0 pts (+0.0) | no |
| 68 | Production: confirmed close, day-type filter, structural stop, brief ladder | baseline ledger | 1.59 | 34% | 38% / 34% / 33% / 35% / 34% | 34% | 1.15 R | 0.44 | +0.068 | +0.107 |  | baseline |
| 69 | Production's trades, SPY and QQQ | production's own trades | 1.02 | 34% | 37% / 34% / 33% / 36% / 33% | 34% | 1.16 R | 0.44 | +0.108 | +0.110 | -0 pts (-0.0) | no |
| 70 | Production's trades, First five minutes' volume: middle third | production's own trades | 0.63 | 34% | 37% / 35% / 34% / 32% / 35% | 34% | 1.14 R | 0.42 | +0.053 | +0.033 | -0 pts (-0.2) | no |
| 71 | Production's trades, CALL | production's own trades | 0.74 | 33% | 35% / 34% / 35% / 31% / 35% | 33% | 1.19 R | 0.43 | +0.073 | +0.054 | -0 pts (-0.3) | no |
| 72 | Confirmation on a 3 minute close | first round | 1.66 | 32% | 36% / 32% / 32% / 34% / 32% | 32% | 1.21 R | 0.42 | +0.056 | +0.092 | -1 pts (-5.8) | no |
| 73 | Production's trades, Prior day's bar 2D with | production's own trades | 0.30 | 32% | 40% / 36% / 31% / 35% / 32% | 32% | 1.11 R | 0.46 | -0.046 | -0.014 | -2 pts (-0.7) | no |
| 74 | Production's trades, With the gap | production's own trades | 0.99 | 32% | 37% / 33% / 29% / 33% / 34% | 32% | 1.25 R | 0.43 | +0.074 | +0.073 | -2 pts (-2.3) | no |
| 75 | Confirmation on a 2 minute close | first round | 1.71 | 32% | 34% / 31% / 31% / 33% / 31% | 32% | 1.29 R | 0.41 | +0.059 | +0.100 | -2 pts (-9.0) | no |
| 76 | Opening range 30 minutes, brief targets | first round | 1.69 | 31% | 37% / 30% / 31% / 30% / 32% | 31% | 1.20 R | 0.45 | +0.070 | +0.119 | -3 pts (-2.8) | no |
| 77 | Confirmation on a 1 minute close | first round | 1.76 | 31% | 33% / 30% / 30% / 32% / 30% | 31% | 1.36 R | 0.40 | +0.074 | +0.130 | -3 pts (-10.8) | no |
| 78 | Strat family T, 15 minute, 2-2 reversal, on the break, 15/60 continuity | third round | 0.61 | 30% | 28% / 27% / 27% / 30% / 33% | 30% | 1.01 R | 0.49 | +0.058 | +0.035 | -4 pts (-2.6) | no |
| 79 | Strat on 5 minute bars at the trigger, brief plan, next-open fill, 5/15/60 continuity | second round | 1.26 | 30% | 33% / 30% / 31% / 30% / 29% | 30% | 1.18 R | 0.44 | +0.057 | +0.071 | -4 pts (-4.6) | no |
| 80 | Strat family T, 15 minute, 2-2 reversal, on the break | third round | 0.74 | 30% | 29% / 29% / 27% / 30% / 32% | 30% | 1.04 R | 0.49 | +0.048 | +0.036 | -4 pts (-3.1) | no |
| 81 | Stop: 0.25 ATR from the fill | second and third rounds | 1.59 | 30% | 32% / 32% / 29% / 31% / 29% | 30% | 1.73 R | 0.25 | +0.065 | +0.103 | -4 pts (-9.4) | no |
| 82 | Production's trades, First five minutes' volume: low third (under 0.74) | production's own trades | 0.38 | 29% | 34% / 27% / 27% / 34% / 29% | 29% | 1.43 R | 0.33 | +0.103 | +0.039 | -4 pts (-2.4) | no |
| 83 | Strat on 15 minute bars at the trigger, brief plan, next-open fill, 5/15/60 continuity | second round | 0.65 | 29% | 31% / 28% / 26% / 30% / 31% | 29% | 0.98 R | 0.51 | +0.041 | +0.027 | -4 pts (-3.1) | no |
| 84 | Strat family T, 15 minute, any pattern, on the break, 15/60 continuity | third round | 0.74 | 29% | 29% / 29% / 25% / 30% / 31% | 29% | 1.03 R | 0.49 | +0.050 | +0.037 | -5 pts (-3.7) | no |
| 85 | Opening range 15 minutes, brief targets | first round | 1.93 | 29% | 34% / 28% / 31% / 28% / 27% | 29% | 1.64 R | 0.36 | +0.061 | +0.118 | -5 pts (-5.7) | no |
| 86 | Strat family T, 5 minute, any pattern, on the break, 15/60 continuity | third round | 1.38 | 29% | 33% / 29% / 29% / 29% / 29% | 29% | 1.24 R | 0.42 | +0.070 | +0.096 | -5 pts (-6.1) | no |
| 87 | Production's trades, Prior day's bar 2U with | production's own trades | 0.28 | 29% | 31% / 30% / 31% / 31% / 25% | 29% | 1.36 R | 0.39 | +0.058 | +0.016 | -5 pts (-2.3) | no |
| 88 | Strat on 15 minute bars at the trigger, brief plan, next-open fill | second round | 0.80 | 29% | 31% / 30% / 26% / 29% / 31% | 29% | 1.02 R | 0.49 | +0.024 | +0.020 | -5 pts (-4.0) | no |
| 89 | Strat family T, 5 minute, 2-2 reversal, on the break, 15/60 continuity | third round | 1.14 | 29% | 31% / 27% / 28% / 28% / 29% | 29% | 1.22 R | 0.43 | +0.084 | +0.096 | -5 pts (-5.6) | no |
| 90 | Strat on 5 minute bars at the trigger, brief plan, next-open fill | second round | 1.61 | 28% | 33% / 29% / 28% / 28% / 29% | 28% | 1.32 R | 0.42 | +0.052 | +0.084 | -5 pts (-7.2) | no |
| 91 | Strat family T, 15 minute, any pattern, on the break | third round | 0.85 | 28% | 31% / 31% / 26% / 29% / 30% | 28% | 1.04 R | 0.48 | +0.030 | +0.025 | -5 pts (-4.4) | no |
| 92 | Strat family T, 5 minute, any pattern, on the break | third round | 1.63 | 28% | 33% / 29% / 28% / 28% / 29% | 28% | 1.34 R | 0.41 | +0.066 | +0.108 | -6 pts (-7.4) | no |
| 93 | Strat family T, 5 minute, 2-2 reversal, on the break | third round | 1.43 | 28% | 33% / 28% / 28% / 27% / 29% | 28% | 1.31 R | 0.41 | +0.057 | +0.081 | -6 pts (-7.1) | no |
| 94 | Strat family T, 5 minute, 2-1-2, on the break | third round | 0.83 | 27% | 31% / 26% / 28% / 29% / 25% | 27% | 1.20 R | 0.43 | +0.102 | +0.084 | -7 pts (-5.2) | no |
| 95 | Strat family T, 5 minute, 2-1-2, on the break, 15/60 continuity | third round | 0.66 | 27% | 33% / 27% / 27% / 29% / 26% | 27% | 1.16 R | 0.45 | +0.062 | +0.041 | -7 pts (-4.8) | no |
| 96 | Strat family T, 5 minute, 3-1-2, on the break | third round | 0.21 | 26% | 35% / 24% / 24% / 28% / 26% | 26% | 1.16 R | 0.47 | +0.111 | +0.023 | -8 pts (-3.0) | not evaluable |
| 97 | Production's trades, Stop width: narrow third (under 0.30) | production's own trades | 0.41 | 25% | 29% / 23% / 24% / 25% / 28% | 25% | 1.99 R | 0.23 | +0.144 | +0.059 | -8 pts (-5.3) | no |
| 98 | Strat family T, 5 minute, 3-1-2, on the break, 15/60 continuity | third round | 0.15 | 25% | 39% / 25% / 25% / 28% / 23% | 25% | 1.16 R | 0.47 | +0.023 | +0.004 | -8 pts (-2.9) | not evaluable |
| 99 | Stop: five-minute floored | reruns of 2026-12-12 | 1.59 | 25% | 27% / 25% / 25% / 25% / 24% | 25% | 2.96 R | 0.18 | +0.080 | +0.126 | -9 pts (-14.2) | no |
| 100 | Re-entry after a stop, five-minute stop | reruns of 2026-12-12 | 1.96 | 24% | 27% / 25% / 24% / 25% / 24% | 24% | 3.01 R | 0.17 | +0.085 | +0.167 | -10 pts (-17.9) | no |
| 101 | Strat family T, 15 minute, 3-1-2, on the break, 15/60 continuity | third round | 0.06 | 24% | 25% / 18% / 15% / 25% / 29% | 24% | 1.02 R | 0.50 | +0.107 | +0.007 | -10 pts (-2.1) | not evaluable |
| 102 | Strat family T, 15 minute, 3-1-2, on the break | third round | 0.07 | 24% | 26% / 14% / 17% / 24% / 28% | 24% | 1.01 R | 0.51 | +0.108 | +0.008 | -10 pts (-2.3) | not evaluable |
| 103 | Stop: 0.15 ATR from the fill | second and third rounds | 1.59 | 24% | 26% / 24% / 24% / 25% / 22% | 24% | 2.88 R | 0.15 | +0.112 | +0.178 | -10 pts (-14.8) | no |
| 104 | Strat family T, 15 minute, 2-1-2, on the break, 15/60 continuity | third round | 0.27 | 23% | 27% / 30% / 21% / 26% / 23% | 23% | 0.93 R | 0.51 | +0.039 | +0.011 | -11 pts (-4.8) | no |
| 105 | Strat family T, 60 minute, 2-1-2, on the break | third round | 0.08 | 23% | 31% / 33% / 37% / 14% / 22% | 23% | 0.82 R | 0.53 | +0.065 | +0.005 | -11 pts (-2.8) | not evaluable |
| 106 | Strat family T, 15 minute, 2-1-2, on the break | third round | 0.31 | 22% | 28% / 31% / 21% / 24% / 21% | 22% | 0.93 R | 0.51 | +0.012 | +0.004 | -12 pts (-5.7) | no |
| 107 | Strat family T, 60 minute, 2-2 reversal, on the break | third round | 0.20 | 22% | 29% / 19% / 21% / 22% / 24% | 22% | 0.89 R | 0.57 | +0.065 | +0.013 | -12 pts (-4.5) | not evaluable |
| 108 | Strat family T, 60 minute, 2-1-2, on the break, 15/60 continuity | third round | 0.08 | 22% | 31% / 34% / 34% / 14% / 22% | 22% | 0.82 R | 0.53 | +0.065 | +0.005 | -12 pts (-2.9) | not evaluable |
| 109 | Strat family T, 60 minute, 2-2 reversal, on the break, 15/60 continuity | third round | 0.20 | 22% | 29% / 20% / 21% / 23% / 23% | 22% | 0.89 R | 0.57 | +0.069 | +0.014 | -12 pts (-4.4) | not evaluable |
| 110 | Strat family T, 60 minute, any pattern, on the break | third round | 0.28 | 22% | 30% / 24% / 24% / 20% / 23% | 22% | 0.85 R | 0.56 | +0.060 | +0.017 | -12 pts (-5.4) | no |
| 111 | Strat on 60 minute bars at the trigger, brief plan, next-open fill, 5/15/60 continuity | second round | 0.26 | 22% | 28% / 24% / 24% / 18% / 24% | 22% | 0.86 R | 0.57 | +0.052 | +0.013 | -12 pts (-5.2) | no |
| 112 | Strat family T, 60 minute, any pattern, on the break, 15/60 continuity | third round | 0.28 | 22% | 30% / 25% / 23% / 20% / 23% | 22% | 0.85 R | 0.56 | +0.063 | +0.018 | -12 pts (-5.5) | no |
| 113 | Strat on 60 minute bars at the trigger, brief plan, next-open fill | second round | 0.28 | 22% | 29% / 23% / 23% / 20% / 23% | 22% | 0.86 R | 0.56 | +0.052 | +0.015 | -12 pts (-5.5) | no |
| 114 | Production's trades, T1 from the trigger: over 0.60 ATR | production's own trades | 0.58 | 14% | 17% / 13% / 11% / 14% / 16% | 14% | 2.05 R | 0.44 | +0.095 | +0.055 | -20 pts (-16.3) | no |
| 115 | Production's trades, T1 from the fill: over 0.60 ATR | production's own trades | 0.49 | 10% | 14% / 10% / 7% / 11% / 13% | 10% | 2.26 R | 0.44 | +0.081 | +0.040 | -24 pts (-18.5) | no |
| 116 | Strat family T, 60 minute, 3-1-2, on the break | third round | 0.01 | 0% | 40% / 100% / 0% / 0% / 0% | 0% | 1.16 R | 0.51 | +0.055 | +0.000 | -34 pts (-30.1) | not evaluable |
| 117 | Strat family T, 60 minute, 3-1-2, on the break, 15/60 continuity | third round | 0.01 | 0% | 40% / 100% / 0% / 0% / 0% | 0% | 1.16 R | 0.51 | +0.055 | +0.000 | -34 pts (-30.1) | not evaluable |

### The first round's filters (stored statistics, no trade list)

| Variant | Trades P3 / P4 / P5 | Reach | Reach P1 / P2 / P3 / P4 / P5 | R per trade | R per day | H1 R per trade (P3 / P4 / P5) | Above production in every test block |
|---|---|---|---|---|---|---|---|
| first round 5f prior VIX close: low tercile only | 0 / 49 / 0 | 47% | 36% / 46% / n/a / 47% / n/a | +0.031 | +0.001 | +0.128 (n/a / +0.128 / n/a) | no |
| first round 4e Against the gap (at or above q33) | 184 / 137 / 197 | 39% | 43% / 41% / 45% / 42% / 33% | +0.074 | +0.025 | +0.039 (+0.077 / +0.079 / -0.026) | no |
| first round 5b ATR percent: middle tercile only | 191 / 430 / 436 | 37% | 41% / 36% / 41% / 38% / 34% | +0.111 | +0.078 | +0.070 (+0.008 / +0.130 / +0.037) | yes |
| first round 5e ATR percent: skip the high tercile | 211 / 433 / 465 | 37% | 39% / 38% / 39% / 38% / 34% | +0.102 | +0.076 | +0.060 (-0.038 / +0.135 / +0.035) | yes |
| first round 5k ATR(5) at or above ATR(14) (expanding) | 376 / 329 / 401 | 37% | 35% / 41% / 35% / 38% / 37% | +0.062 | +0.046 | +0.027 (+0.013 / +0.030 / +0.039) | yes |
| first round 4b Large gaps only (at or above q67) | 248 / 243 / 281 | 36% | 43% / 40% / 38% / 36% / 34% | +0.055 | +0.029 | +0.027 (+0.021 / +0.083 / -0.014) | yes |
| first round 4a Skip flat opens (gap at or above q33) | 532 / 497 / 543 | 36% | 38% / 37% / 37% / 37% / 33% | +0.096 | +0.101 | +0.058 (+0.065 / +0.088 / +0.023) | no |
| first round 5j prior VIX close: skip the high tercile | 155 / 508 / 455 | 35% | 39% / 36% / 30% / 37% / 33% | +0.081 | +0.060 | +0.039 (-0.088 / +0.074 / +0.043) | no |
| first round 5d ATR percent: skip the low tercile | 794 / 757 / 771 | 34% | 38% / 33% / 33% / 36% / 34% | +0.071 | +0.110 | +0.037 (+0.020 / +0.079 / +0.014) | no |
| first round 5g prior VIX close: middle tercile only | 155 / 459 / 455 | 34% | 43% / 34% / 30% / 36% / 33% | +0.083 | +0.059 | +0.035 (-0.088 / +0.068 / +0.043) | no |
| first round 5i prior VIX close: skip the low tercile | 814 / 711 / 800 | 34% | 39% / 33% / 33% / 35% / 34% | +0.068 | +0.106 | +0.032 (+0.008 / +0.078 / +0.014) | no |
| first round 5h prior VIX close: high tercile only | 659 / 252 / 345 | 34% | 34% / 32% / 34% / 34% / 34% | +0.056 | +0.047 | +0.029 (+0.031 / +0.096 / -0.024) | no |
| first round 4d With the gap (at or above q33) | 348 / 360 / 346 | 34% | 35% / 35% / 33% / 35% / 34% | +0.108 | +0.076 | +0.067 (+0.058 / +0.091 / +0.050) | no |
| first round 1b FTFC not against (skip CALL when bearish, PUT when bullish) | 478 / 449 / 465 | 33% | 37% / 34% / 32% / 36% / 32% | +0.035 | +0.033 | +0.002 (-0.003 / +0.062 / -0.051) | no |
| first round 1c All three labels agree (2U for a CALL, 2D for a PUT) | 13 / 32 / 42 | 32% | 35% / 30% / 31% / 38% / 29% | -0.145 | -0.008 | -0.103 (+0.017 / -0.035 / -0.191) | no |
| first round 5l ATR(5) below ATR(14) (contracting) | 438 / 431 / 399 | 32% | 41% / 29% / 31% / 35% / 31% | +0.072 | +0.061 | +0.039 (+0.004 / +0.121 / -0.010) | no |
| first round 5c ATR percent: high tercile only | 603 / 327 / 335 | 32% | 36% / 30% / 31% / 33% / 33% | +0.037 | +0.032 | +0.010 (+0.024 / +0.011 / -0.015) | no |
| first round 4c Flat opens only (below q33) | 282 / 263 / 257 | 32% | 37% / 28% / 26% / 35% / 35% | +0.012 | +0.006 | -0.013 (-0.099 / +0.070 / -0.004) | no |
| first round 1a FTFC aligned (CALL when bullish, PUT when bearish) | 296 / 270 / 298 | 31% | 35% / 33% / 31% / 33% / 29% | +0.004 | +0.002 | -0.038 (-0.020 / +0.042 / -0.128) | no |
| first round 5a ATR percent: low tercile only | 20 / 3 / 29 | 31% | 37% / 43% / 20% / 33% / 38% | -0.071 | -0.002 | -0.130 (-0.469 / +0.755 / +0.012) | no |
| first round 1d Price against every period open (above for a CALL, below for a PUT) | 250 / 204 / 206 | 30% | 32% / 36% / 29% / 28% / 33% | -0.003 | -0.001 | +0.000 (-0.007 / +0.036 / -0.027) | no |

### Level clusters, morning entries (their own target and stop; the plan is out at the target)

| Variant | Trades P3 / P4 / P5 | Target reached | By block P1 to P5 | R per trade (z) | By block | R per day |
|---|---|---|---|---|---|---|
| PM50 cluster, next-open fill | 79 / 63 / 105 | 56% | 47% / 60% / 54% / 62% / 53% | +0.261 (+2.94) | +0.105 / +0.443 / +0.270 | +0.043 |
| other cluster, next-open fill | 1958 / 1916 / 1987 | 44% | 43% / 44% / 45% / 43% / 46% | +0.014 (+0.79) | +0.014 / -0.020 / +0.047 | +0.055 |
| PM50 cluster, touch fill | 79 / 65 / 106 | 55% | 47% / 60% / 54% / 60% / 53% | +0.272 (+3.10) | +0.193 / +0.356 / +0.279 | +0.045 |
| other cluster, touch fill | 1963 / 1931 / 2004 | 44% | 43% / 44% / 44% / 42% / 46% | +0.018 (+1.09) | +0.029 / -0.026 / +0.052 | +0.073 |

## 2. The variants that reach more often than production in every test block, managed for the hit

56 variants. Each plan cell: R per trade in P3 / P4 / P5, then pooled (z), then R per day and, in brackets, the same in ATR per day. A cell ends in **T** when Rule T holds (positive in every test block and pooled at least 1.96 SE above zero), **T+H** when it also passes Holm over 408 rows, and **>P** when its R per day is above production's ratchet in every test block.

| Variant | Reach | Trades a day | Ratchet R per trade / per day [ATR per day] | H1 out at T1 | H2 out at T2 | H2b out at T2, stop to the fill at T1 | H12 half at T1, half by H2b |
|---|---|---|---|---|---|---|---|
| Production: confirmed close, day-type filter, structural stop, brief ladder | 34% | 1.59 | +0.068 / +0.107 [+0.034] | +0.010 / +0.081 / +0.014; +0.034 (+1.4); +0.054 [+0.013] | +0.059 / +0.074 / +0.062; +0.065 (+2.2); +0.103 [+0.032] **T** | +0.042 / +0.080 / +0.052; +0.058 (+2.0); +0.091 [+0.025] **T** | +0.026 / +0.081 / +0.033; +0.046 (+1.8); +0.073 [+0.019] |
| Trigger: nearest structural level, full ladder | 75% | 1.30 | +0.016 / +0.021 [+0.007] | -0.005 / +0.019 / +0.031; +0.015 (+1.3); +0.020 [+0.012] | +0.021 / +0.031 / +0.072; +0.042 (+2.4); +0.054 [+0.028] **T** | +0.013 / +0.007 / +0.035; +0.018 (+1.3); +0.024 [+0.011] | +0.004 / +0.013 / +0.033; +0.017 (+1.3); +0.022 [+0.012] |
| Trigger: nearest level of any kind, full ladder | 70% | 1.36 | +0.034 / +0.046 [+0.003] | +0.015 / +0.023 / +0.024; +0.021 (+1.3); +0.028 [+0.006] | +0.035 / +0.046 / +0.057; +0.046 (+2.0); +0.062 [+0.011] **T** | +0.034 / +0.034 / +0.040; +0.036 (+1.9); +0.049 [+0.008] | +0.025 / +0.029 / +0.032; +0.028 (+1.7); +0.039 [+0.007] |
| Trigger: nearest level at least a floor away, full ladder | 69% | 1.86 | +0.015 / +0.027 [+0.003] | -0.033 / +0.039 / +0.027; +0.011 (+0.9); +0.021 [+0.007] | -0.000 / +0.046 / +0.051; +0.032 (+1.8); +0.060 [+0.018] | -0.009 / +0.052 / +0.048; +0.031 (+2.1); +0.057 [+0.019] | -0.021 / +0.045 / +0.038; +0.021 (+1.6); +0.039 [+0.013] |
| Ladder: every level beyond the trigger (full) | 64% | 1.89 | +0.032 / +0.061 [+0.009] | -0.009 / +0.018 / +0.026; +0.012 (+0.8); +0.022 [-0.001] | +0.001 / +0.035 / +0.033; +0.023 (+1.1); +0.043 [+0.006] | +0.004 / +0.041 / +0.040; +0.028 (+1.6); +0.053 [+0.009] | -0.003 / +0.029 / +0.033; +0.020 (+1.2); +0.038 [+0.004] |
| Trigger: nearest structural level, full ladder, five-minute stop | 61% | 1.30 | +0.030 / +0.039 [+0.001] | +0.008 / +0.002 / +0.034; +0.015 (+0.7); +0.019 [+0.002] | +0.113 / -0.018 / +0.054; +0.050 (+1.4); +0.065 [+0.009] | +0.069 / -0.014 / +0.019; +0.024 (+0.9); +0.032 [+0.003] | +0.038 / -0.006 / +0.026; +0.020 (+0.8); +0.026 [+0.002] |
| Trigger: nearest any level, full ladder, five-minute stop | 58% | 1.36 | +0.045 / +0.062 [+0.006] | +0.055 / +0.003 / +0.034; +0.031 (+1.2); +0.042 [+0.007] | +0.117 / +0.012 / +0.009; +0.046 (+1.3); +0.062 [+0.008] | +0.108 / +0.009 / +0.031; +0.049 (+1.6); +0.067 [+0.008] | +0.081 / +0.006 / +0.032; +0.040 (+1.5); +0.054 [+0.008] |
| Production's trades, T1 from the fill: under 0.30 ATR | 58% | 0.42 | +0.029 / +0.012 [+0.001] | +0.010 / +0.021 / -0.055; -0.009 (-0.3); -0.004 [-0.002] | +0.095 / -0.093 / +0.002; +0.003 (+0.1); +0.001 [-0.001] | +0.084 / -0.040 / -0.039; +0.002 (+0.0); +0.001 [-0.003] | +0.047 / -0.009 / -0.047; -0.003 (-0.1); -0.001 [-0.002] |
| Ladder: nearest level first | 58% | 1.59 | +0.045 / +0.071 [+0.015] | -0.015 / +0.049 / +0.022; +0.018 (+1.0); +0.029 [+0.003] | +0.032 / +0.068 / +0.053; +0.051 (+1.9); +0.080 [+0.023] | +0.017 / +0.059 / +0.054; +0.043 (+1.9); +0.068 [+0.013] | +0.001 / +0.054 / +0.038; +0.030 (+1.5); +0.048 [+0.008] |
| Trigger: nearest any at least a floor away, full ladder, five-minute stop | 56% | 1.86 | +0.032 / +0.059 [+0.006] | +0.005 / +0.022 / +0.037; +0.022 (+1.0); +0.040 [+0.008] | +0.106 / +0.021 / +0.061; +0.063 (+1.9); +0.116 [+0.017] | +0.087 / +0.028 / +0.068; +0.061 (+2.1); +0.113 [+0.016] **T** | +0.046 / +0.025 / +0.053; +0.041 (+1.6); +0.077 [+0.012] |
| Opening range 15 minutes, range-multiple targets | 55% | 2.31 | +0.036 / +0.084 [+0.021] | +0.026 / +0.004 / +0.023; +0.018 (+1.1); +0.041 [+0.014] | +0.063 / +0.035 / +0.053; +0.050 (+2.1); +0.116 [+0.030] **T** | +0.055 / +0.032 / +0.028; +0.038 (+1.9); +0.088 [+0.023] | +0.040 / +0.018 / +0.025; +0.028 (+1.6); +0.064 [+0.019] |
| Ladder: builder's targets without spacing | 54% | 1.72 | +0.042 / +0.073 [+0.015] | -0.002 / +0.043 / +0.018; +0.020 (+1.1); +0.034 [+0.003] | +0.041 / +0.053 / +0.031; +0.042 (+1.8); +0.071 [+0.018] | +0.040 / +0.042 / +0.033; +0.038 (+1.8); +0.066 [+0.011] | +0.019 / +0.042 / +0.026; +0.029 (+1.5); +0.050 [+0.007] |
| Strat on 15 minute bars at any brief level, setup-bar stop, next-open fill | 52% | 4.93 | +0.024 / +0.118 [+0.020] | -0.013 / -0.016 / +0.016; -0.004 (-0.3); -0.019 [-0.006] | +0.051 / -0.011 / +0.034; +0.024 (+1.4); +0.118 [+0.015] | +0.018 / -0.014 / +0.024; +0.009 (+0.6); +0.046 [+0.007] | +0.003 / -0.015 / +0.020; +0.003 (+0.2); +0.013 [+0.001] |
| Strat family L, 15 minute, 2-2 reversal, on the break | 51% | 4.78 | +0.055 / +0.263 [+0.042] | +0.034 / +0.034 / +0.010; +0.026 (+2.0); +0.123 [+0.020] **T** | +0.095 / +0.027 / +0.024; +0.047 (+2.6); +0.227 [+0.033] **T** | +0.076 / +0.030 / +0.024; +0.042 (+2.6); +0.202 [+0.032] **T** | +0.055 / +0.032 / +0.017; +0.034 (+2.4); +0.162 [+0.026] **T** |
| Strat family L, 15 minute, any pattern, on the break | 51% | 5.16 | +0.048 / +0.248 [+0.039] | +0.001 / +0.032 / +0.026; +0.021 (+1.7); +0.106 [+0.016] | +0.054 / +0.035 / +0.045; +0.044 (+2.6); +0.229 [+0.032] **T** **>P** | +0.032 / +0.040 / +0.034; +0.036 (+2.3); +0.183 [+0.029] **T** **>P** | +0.016 / +0.036 / +0.030; +0.028 (+2.1); +0.145 [+0.023] **T** |
| Strat on 15 minute bars at any brief level, setup-bar stop, next-open fill, 5/15/60 continuity | 50% | 4.39 | +0.028 / +0.124 [+0.022] | +0.019 / -0.006 / +0.014; +0.009 (+0.6); +0.038 [+0.007] | +0.088 / -0.018 / +0.020; +0.029 (+1.5); +0.125 [+0.026] | +0.045 / -0.018 / +0.024; +0.017 (+1.0); +0.072 [+0.016] | +0.032 / -0.012 / +0.019; +0.013 (+0.9); +0.055 [+0.011] |
| Strat on 5 minute bars at any brief level, setup-bar stop, next-open fill | 49% | 5.39 | +0.005 / +0.026 [+0.004] | -0.036 / -0.006 / -0.031; -0.024 (-1.8); -0.130 [-0.018] | +0.012 / +0.008 / +0.007; +0.009 (+0.4); +0.047 [+0.006] | +0.011 / +0.001 / -0.007; +0.001 (+0.1); +0.008 [+0.002] | -0.012 / -0.002 / -0.019; -0.011 (-0.8); -0.061 [-0.008] |
| Strat family L, 5 minute, any pattern, on the break | 49% | 5.59 | +0.024 / +0.134 [+0.013] | +0.010 / +0.024 / -0.023; +0.003 (+0.3); +0.019 [+0.000] | +0.035 / +0.044 / +0.018; +0.032 (+1.6); +0.179 [+0.022] | +0.055 / +0.041 / -0.018; +0.025 (+1.5); +0.141 [+0.016] | +0.032 / +0.033 / -0.020; +0.014 (+1.0); +0.080 [+0.008] |
| Strat family L, 15 minute, any pattern, on the break, 15/60 continuity | 49% | 4.73 | +0.057 / +0.270 [+0.043] | +0.014 / +0.056 / +0.033; +0.035 (+2.5); +0.166 [+0.029] **T** | +0.078 / +0.038 / +0.042; +0.052 (+2.7); +0.247 [+0.044] **T** **>P** | +0.051 / +0.053 / +0.041; +0.048 (+2.8); +0.228 [+0.039] **T** **>P** | +0.032 / +0.055 / +0.037; +0.042 (+2.8); +0.197 [+0.034] **T** **>P** |
| Strat family L, 15 minute, 2-2 reversal, on the break, 15/60 continuity | 49% | 4.08 | +0.051 / +0.208 [+0.036] | +0.047 / +0.045 / -0.001; +0.030 (+2.1); +0.121 [+0.023] | +0.116 / +0.010 / +0.008; +0.043 (+2.2); +0.177 [+0.035] **T** | +0.090 / +0.024 / +0.010; +0.040 (+2.3); +0.163 [+0.031] **T** | +0.068 / +0.035 / +0.004; +0.035 (+2.3); +0.142 [+0.027] **T** |
| Strat family L, 5 minute, 2-2 reversal, on the break | 49% | 5.51 | +0.027 / +0.149 [+0.017] | -0.019 / +0.038 / -0.025; -0.002 (-0.1); -0.009 [-0.001] | +0.013 / +0.052 / -0.001; +0.021 (+1.1); +0.117 [+0.018] | +0.015 / +0.059 / -0.024; +0.016 (+1.0); +0.091 [+0.013] | -0.002 / +0.048 / -0.024; +0.007 (+0.5); +0.041 [+0.006] |
| Strat family L, 60 minute, 2-2 reversal, on the break | 48% | 2.05 | +0.011 / +0.023 [-0.006] | +0.034 / -0.000 / -0.055; -0.007 (-0.4); -0.014 [-0.009] | +0.040 / +0.015 / -0.025; +0.010 (+0.5); +0.020 [-0.002] | +0.043 / +0.017 / -0.066; -0.001 (-0.1); -0.003 [-0.008] | +0.039 / +0.008 / -0.060; -0.004 (-0.3); -0.008 [-0.009] |
| Strat family L, 60 minute, 2-2 reversal, on the break, 15/60 continuity | 48% | 2.03 | +0.015 / +0.030 [-0.004] | +0.039 / +0.005 / -0.055; -0.004 (-0.2); -0.007 [-0.008] | +0.044 / +0.022 / -0.026; +0.013 (+0.7); +0.027 [-0.001] | +0.047 / +0.023 / -0.066; +0.002 (+0.1); +0.004 [-0.007] | +0.043 / +0.014 / -0.061; -0.001 (-0.1); -0.002 [-0.007] |
| Strat on 60 minute bars at any brief level, setup-bar stop, next-open fill, 5/15/60 continuity | 48% | 2.37 | -0.000 / -0.000 [-0.005] | +0.025 / -0.032 / -0.040; -0.016 (-1.1); -0.039 [-0.011] | +0.027 / -0.024 / -0.015; -0.005 (-0.2); -0.011 [-0.004] | +0.032 / -0.024 / -0.043; -0.012 (-0.7); -0.029 [-0.010] | +0.028 / -0.028 / -0.042; -0.014 (-1.0); -0.034 [-0.010] |
| Strat on 60 minute bars at any brief level, setup-bar stop, next-open fill | 48% | 2.56 | +0.008 / +0.020 [-0.004] | +0.021 / -0.024 / -0.046; -0.017 (-1.2); -0.043 [-0.013] | +0.027 / -0.015 / -0.024; -0.004 (-0.2); -0.011 [-0.006] | +0.037 / -0.012 / -0.051; -0.009 (-0.5); -0.022 [-0.010] | +0.029 / -0.018 / -0.048; -0.013 (-0.9); -0.033 [-0.011] |
| Ladder: brief targets plus range midpoints | 47% | 1.59 | +0.067 / +0.106 [+0.034] | +0.005 / +0.071 / -0.009; +0.021 (+1.0); +0.034 [+0.006] | +0.033 / +0.083 / +0.050; +0.055 (+1.9); +0.087 [+0.026] | +0.033 / +0.100 / +0.030; +0.053 (+2.1); +0.084 [+0.024] **T** | +0.019 / +0.085 / +0.010; +0.037 (+1.6); +0.059 [+0.015] |
| Strat family L, 60 minute, any pattern, on the break | 46% | 2.70 | +0.024 / +0.066 [+0.002] | +0.034 / +0.001 / -0.056; -0.007 (-0.5); -0.019 [-0.009] | +0.050 / +0.014 / -0.025; +0.013 (+0.7); +0.035 [+0.002] | +0.050 / +0.023 / -0.056; +0.006 (+0.4); +0.016 [-0.004] | +0.042 / +0.012 / -0.056; -0.001 (-0.0); -0.002 [-0.007] |
| Strat family L, 60 minute, any pattern, on the break, 15/60 continuity | 46% | 2.68 | +0.027 / +0.073 [+0.004] | +0.038 / +0.005 / -0.056; -0.004 (-0.3); -0.012 [-0.008] | +0.055 / +0.018 / -0.026; +0.016 (+0.9); +0.042 [+0.004] | +0.054 / +0.027 / -0.056; +0.008 (+0.5); +0.022 [-0.003] | +0.046 / +0.016 / -0.056; +0.002 (+0.1); +0.005 [-0.005] |
| Strat on 5 minute bars at any brief level, setup-bar stop, next-open fill, 5/15/60 continuity | 46% | 4.93 | -0.009 / -0.044 [-0.003] | -0.068 / +0.002 / +0.017; -0.015 (-1.0); -0.073 [-0.010] | -0.015 / +0.005 / +0.018; +0.003 (+0.1); +0.014 [+0.004] | -0.039 / +0.000 / +0.005; -0.010 (-0.6); -0.051 [-0.006] | -0.053 / +0.001 / +0.011; -0.013 (-0.8); -0.062 [-0.008] |
| Strat family L, 5 minute, any pattern, on the break, 15/60 continuity | 46% | 5.23 | +0.035 / +0.181 [+0.020] | -0.009 / +0.041 / +0.022; +0.019 (+1.2); +0.099 [+0.007] | +0.024 / +0.040 / +0.013; +0.026 (+1.2); +0.135 [+0.012] | +0.033 / +0.048 / +0.010; +0.030 (+1.6); +0.158 [+0.016] | +0.012 / +0.045 / +0.016; +0.025 (+1.5); +0.129 [+0.012] |
| Ladder: brief targets plus ATR guides | 45% | 1.59 | +0.067 / +0.106 [+0.033] | +0.005 / +0.060 / +0.003; +0.022 (+1.0); +0.035 [+0.007] | +0.081 / +0.087 / +0.077; +0.082 (+2.8); +0.129 [+0.043] **T** | +0.047 / +0.076 / +0.063; +0.062 (+2.3); +0.098 [+0.028] **T** | +0.026 / +0.068 / +0.033; +0.042 (+1.7); +0.066 [+0.018] |
| Strat family L, 5 minute, 2-1-2, on the break | 45% | 4.58 | +0.011 / +0.050 [+0.002] | +0.035 / -0.003 / +0.027; +0.019 (+1.1); +0.087 [+0.006] | +0.061 / +0.007 / -0.017; +0.016 (+0.7); +0.072 [+0.006] | +0.063 / -0.002 / -0.005; +0.017 (+0.9); +0.080 [+0.005] | +0.049 / -0.003 / +0.011; +0.018 (+1.0); +0.084 [+0.006] |
| Strat family L, 5 minute, 2-2 reversal, on the break, 15/60 continuity | 45% | 4.89 | +0.048 / +0.236 [+0.029] | -0.016 / +0.054 / +0.018; +0.019 (+1.2); +0.095 [+0.010] | +0.028 / +0.066 / +0.008; +0.034 (+1.5); +0.166 [+0.019] | +0.015 / +0.078 / +0.019; +0.038 (+2.0); +0.185 [+0.022] **T** | -0.001 / +0.066 / +0.018; +0.029 (+1.7); +0.140 [+0.016] |
| Strat family L, 15 minute, 2-1-2, on the break | 45% | 2.72 | +0.043 / +0.117 [+0.007] | -0.023 / +0.019 / +0.039; +0.013 (+0.7); +0.036 [-0.002] | -0.025 / +0.033 / +0.025; +0.012 (+0.5); +0.033 [-0.002] | -0.001 / +0.052 / +0.022; +0.025 (+1.1); +0.068 [+0.003] | -0.012 / +0.036 / +0.031; +0.019 (+0.9); +0.052 [+0.000] |
| Strat family L, 5 minute, 3-1-2, on the break, 15/60 continuity | 45% | 1.16 | +0.098 / +0.113 [+0.011] | +0.092 / +0.124 / -0.023; +0.063 (+1.9); +0.073 [+0.007] | +0.150 / +0.206 / +0.007; +0.119 (+2.6); +0.138 [+0.013] **T** | +0.202 / +0.143 / -0.010; +0.109 (+2.7); +0.127 [+0.013] | +0.147 / +0.133 / -0.017; +0.086 (+2.4); +0.100 [+0.010] |
| Opening range 30 minutes, range-multiple targets | 45% | 2.05 | +0.043 / +0.088 [+0.027] | +0.006 / +0.036 / +0.025; +0.023 (+1.3); +0.046 [+0.016] | +0.047 / +0.077 / +0.039; +0.054 (+2.3); +0.111 [+0.036] **T** | +0.039 / +0.056 / +0.035; +0.044 (+2.1); +0.089 [+0.029] **T** | +0.023 / +0.046 / +0.030; +0.033 (+1.7); +0.068 [+0.023] |
| Strat family L, 5 minute, 3-1-2, on the break | 45% | 1.69 | +0.077 / +0.131 [+0.011] | +0.081 / +0.079 / -0.029; +0.043 (+1.6); +0.073 [+0.006] | +0.103 / +0.157 / +0.017; +0.091 (+2.4); +0.155 [+0.013] **T** | +0.132 / +0.112 / -0.005; +0.079 (+2.4); +0.134 [+0.011] | +0.106 / +0.096 / -0.017; +0.061 (+2.1); +0.103 [+0.008] |
| Strat family L, 15 minute, 2-1-2, on the break, 15/60 continuity | 44% | 2.28 | +0.051 / +0.117 [+0.007] | -0.024 / +0.036 / +0.038; +0.018 (+0.8); +0.041 [+0.000] | -0.007 / +0.033 / +0.032; +0.021 (+0.7); +0.047 [+0.002] | +0.019 / +0.054 / +0.028; +0.034 (+1.3); +0.078 [+0.005] | -0.003 / +0.045 / +0.033; +0.026 (+1.1); +0.059 [+0.003] |
| Strat family L, 5 minute, 2-1-2, on the break, 15/60 continuity | 44% | 3.66 | +0.032 / +0.115 [+0.011] | +0.029 / +0.031 / +0.036; +0.032 (+1.6); +0.118 [+0.011] **>P** | +0.063 / +0.025 / +0.006; +0.031 (+1.1); +0.112 [+0.011] | +0.089 / +0.028 / +0.015; +0.043 (+1.8); +0.156 [+0.015] | +0.059 / +0.030 / +0.025; +0.037 (+1.8); +0.137 [+0.013] |
| Strat family L, 15 minute, 3-1-2, on the break, 15/60 continuity | 42% | 0.59 | -0.023 / -0.014 [-0.002] | -0.009 / +0.112 / -0.088; +0.007 (+0.2); +0.004 [+0.000] | +0.031 / +0.043 / -0.046; +0.008 (+0.1); +0.005 [-0.000] | +0.013 / +0.107 / -0.091; +0.010 (+0.2); +0.006 [+0.000] | +0.002 / +0.109 / -0.089; +0.008 (+0.2); +0.005 [+0.000] |
| Production's trades, T1 from the trigger: 0.30 to 0.60 ATR | 42% | 0.81 | +0.058 / +0.047 [+0.015] | -0.035 / +0.051 / +0.022; +0.012 (+0.4); +0.010 [+0.002] | +0.037 / +0.073 / +0.097; +0.069 (+1.8); +0.056 [+0.018] | -0.002 / +0.079 / +0.084; +0.053 (+1.5); +0.043 [+0.012] | -0.019 / +0.065 / +0.053; +0.032 (+1.0); +0.026 [+0.007] |
| Strat family L, 15 minute, 3-1-2, on the break | 42% | 0.66 | -0.013 / -0.009 [-0.001] | +0.022 / +0.099 / -0.116; +0.001 (+0.0); +0.001 [-0.001] | +0.059 / +0.042 / -0.076; +0.006 (+0.1); +0.004 [+0.000] | +0.063 / +0.104 / -0.110; +0.017 (+0.4); +0.011 [+0.001] | +0.042 / +0.102 / -0.113; +0.009 (+0.2); +0.006 [+0.000] |
| E12: confirm the close beyond the next level past the trigger | 42% | 1.04 | +0.055 / +0.057 [+0.024] | -0.016 / +0.061 / +0.064; +0.036 (+1.5); +0.037 [+0.018] | +0.042 / +0.057 / +0.109; +0.070 (+2.5); +0.072 [+0.035] **T** | +0.008 / +0.064 / +0.089; +0.053 (+2.0); +0.055 [+0.026] **T** | -0.004 / +0.063 / +0.077; +0.045 (+1.8); +0.046 [+0.022] |
| Strat family L, 60 minute, 2-1-2, on the break | 40% | 0.70 | +0.059 / +0.041 [+0.008] | +0.033 / +0.008 / -0.038; +0.000 (+0.0); +0.000 [+0.001] | +0.070 / +0.022 / -0.031; +0.019 (+0.5); +0.014 [+0.004] | +0.065 / +0.052 / -0.022; +0.030 (+0.9); +0.021 [+0.005] | +0.049 / +0.030 / -0.030; +0.015 (+0.5); +0.011 [+0.003] |
| Strat family L, 60 minute, 2-1-2, on the break, 15/60 continuity | 40% | 0.70 | +0.060 / +0.042 [+0.008] | +0.035 / +0.012 / -0.043; +0.000 (+0.0); +0.000 [+0.001] | +0.077 / +0.025 / -0.036; +0.021 (+0.5); +0.015 [+0.004] | +0.068 / +0.057 / -0.028; +0.031 (+0.9); +0.021 [+0.005] | +0.052 / +0.035 / -0.035; +0.016 (+0.5); +0.011 [+0.003] |
| Production's trades, Stop width: wide third (from 0.44) | 39% | 0.65 | +0.007 / +0.005 [+0.005] | -0.098 / +0.060 / -0.014; -0.013 (-0.5); -0.008 [-0.004] | -0.108 / +0.052 / +0.039; +0.002 (+0.1); +0.001 [+0.004] | -0.096 / +0.046 / +0.022; -0.003 (-0.1); -0.002 [+0.000] | -0.097 / +0.053 / +0.004; -0.008 (-0.3); -0.005 [-0.002] |
| Production's trades, First five minutes' volume: high third (from 1.04) | 37% | 0.58 | +0.061 / +0.035 [+0.013] | -0.022 / +0.153 / -0.019; +0.032 (+0.9); +0.018 [+0.004] | +0.032 / +0.160 / +0.016; +0.066 (+1.5); +0.038 [+0.014] | +0.028 / +0.141 / +0.000; +0.053 (+1.3); +0.030 [+0.008] | +0.003 / +0.147 / -0.009; +0.043 (+1.1); +0.024 [+0.006] |
| Confirmation on a 15 minute close | 37% | 1.40 | +0.060 / +0.084 [+0.029] | +0.030 / +0.090 / -0.006; +0.037 (+1.6); +0.052 [+0.014] | +0.078 / +0.075 / +0.040; +0.064 (+2.3); +0.090 [+0.032] **T** | +0.066 / +0.077 / +0.028; +0.057 (+2.1); +0.079 [+0.025] **T** | +0.048 / +0.083 / +0.011; +0.047 (+1.9); +0.065 [+0.019] |
| No entry before 10:00 | 36% | 1.31 | +0.052 / +0.067 [+0.025] | -0.017 / +0.099 / +0.009; +0.029 (+1.3); +0.038 [+0.014] | +0.043 / +0.094 / +0.063; +0.066 (+2.4); +0.086 [+0.037] **T** | +0.013 / +0.102 / +0.039; +0.051 (+2.0); +0.066 [+0.026] **T** | -0.002 / +0.101 / +0.024; +0.040 (+1.7); +0.052 [+0.020] |
| Stop: 1.00 ATR from the fill | 36% | 1.59 | +0.009 / +0.015 [+0.015] | -0.039 / +0.027 / -0.005; -0.006 (-0.6); -0.010 [-0.010] | -0.024 / +0.031 / +0.021; +0.009 (+0.7); +0.014 [+0.014] | -0.030 / +0.027 / +0.011; +0.002 (+0.2); +0.003 [+0.003] | -0.034 / +0.027 / +0.003; -0.002 (-0.2); -0.003 [-0.003] |
| Stop: 0.75 ATR from the fill | 36% | 1.59 | +0.018 / +0.028 [+0.021] | -0.037 / +0.035 / -0.005; -0.003 (-0.2); -0.005 [-0.004] | -0.011 / +0.039 / +0.030; +0.019 (+1.1); +0.030 [+0.022] | -0.024 / +0.035 / +0.015; +0.008 (+0.5); +0.013 [+0.010] | -0.031 / +0.035 / +0.005; +0.002 (+0.2); +0.004 [+0.003] |
| Production's trades, T1 from the fill: 0.30 to 0.60 ATR | 36% | 0.67 | +0.083 / +0.056 [+0.023] | -0.022 / +0.046 / +0.060; +0.028 (+0.8); +0.019 [+0.006] | +0.038 / +0.104 / +0.129; +0.090 (+2.1); +0.060 [+0.023] **T** | +0.001 / +0.085 / +0.131; +0.072 (+1.7); +0.048 [+0.017] | -0.010 / +0.065 / +0.095; +0.050 (+1.3); +0.033 [+0.012] |
| Confirmation on a 10 minute close | 36% | 1.50 | +0.062 / +0.092 [+0.031] | +0.008 / +0.090 / -0.000; +0.031 (+1.3); +0.047 [+0.010] | +0.061 / +0.082 / +0.044; +0.062 (+2.1); +0.093 [+0.029] **T** | +0.037 / +0.092 / +0.033; +0.053 (+1.9); +0.079 [+0.023] | +0.022 / +0.091 / +0.016; +0.042 (+1.6); +0.063 [+0.017] |
| ATR guides as targets on blank cards | 36% | 1.89 | +0.063 / +0.119 [+0.036] | -0.001 / +0.071 / +0.039; +0.036 (+1.6); +0.068 [+0.016] | +0.035 / +0.073 / +0.063; +0.057 (+2.1); +0.107 [+0.028] **T** | +0.023 / +0.083 / +0.062; +0.056 (+2.2); +0.105 [+0.027] **T** | +0.011 / +0.077 / +0.051; +0.046 (+1.9); +0.087 [+0.022] |
| Opened-through sessions entered | 35% | 1.76 | +0.091 / +0.160 [+0.050] | +0.028 / +0.093 / +0.035; +0.052 (+2.2); +0.091 [+0.024] **T** | +0.082 / +0.088 / +0.092; +0.087 (+3.0); +0.153 [+0.049] **T** **>P** | +0.064 / +0.094 / +0.080; +0.079 (+2.9); +0.139 [+0.040] **T** **>P** | +0.046 / +0.094 / +0.057; +0.065 (+2.6); +0.115 [+0.032] **T** |
| Production's trades, Stop width: middle third | 35% | 0.53 | +0.082 / +0.044 [+0.015] | +0.033 / +0.081 / +0.015; +0.042 (+1.1); +0.022 [+0.008] | +0.129 / +0.070 / +0.032; +0.078 (+1.8); +0.041 [+0.015] | +0.059 / +0.089 / +0.024; +0.056 (+1.3); +0.030 [+0.010] | +0.046 / +0.085 / +0.019; +0.049 (+1.2); +0.026 [+0.009] |
| Stop: 0.50 ATR from the fill | 35% | 1.59 | +0.015 / +0.024 [+0.012] | -0.049 / +0.038 / -0.016; -0.010 (-0.5); -0.016 [-0.008] | -0.018 / +0.038 / +0.027; +0.015 (+0.7); +0.024 [+0.012] | -0.031 / +0.035 / +0.011; +0.004 (+0.2); +0.007 [+0.004] | -0.040 / +0.036 / -0.003; -0.003 (-0.1); -0.005 [-0.002] |

## 3. Every variant under the plans (all rows, for reference)

| Variant | Reach | H1 R per trade (z) / per day | H2 | H2b | H12 | Any plan passes Rule T |
|---|---|---|---|---|---|---|
| Trigger: nearest structural level, full ladder | 75% | +0.015 (+1.3) / +0.020 | +0.042 (+2.4) / +0.054 | +0.018 (+1.3) / +0.024 | +0.017 (+1.3) / +0.022 | H2 |
| Trigger: nearest level of any kind, full ladder | 70% | +0.021 (+1.3) / +0.028 | +0.046 (+2.0) / +0.062 | +0.036 (+1.9) / +0.049 | +0.028 (+1.7) / +0.039 | H2 |
| Trigger: nearest level at least a floor away, full ladder | 69% | +0.011 (+0.9) / +0.021 | +0.032 (+1.8) / +0.060 | +0.031 (+2.1) / +0.057 | +0.021 (+1.6) / +0.039 | no |
| Ladder: every level beyond the trigger (full) | 64% | +0.012 (+0.8) / +0.022 | +0.023 (+1.1) / +0.043 | +0.028 (+1.6) / +0.053 | +0.020 (+1.2) / +0.038 | no |
| Trigger: nearest structural level, full ladder, five-minute stop | 61% | +0.015 (+0.7) / +0.019 | +0.050 (+1.4) / +0.065 | +0.024 (+0.9) / +0.032 | +0.020 (+0.8) / +0.026 | no |
| Production's trades, T1 from the trigger: under 0.30 ATR | 59% | -0.018 (-0.4) / -0.003 | -0.016 (-0.3) / -0.003 | -0.016 (-0.3) / -0.003 | -0.017 (-0.4) / -0.003 | not evaluable |
| Trigger: nearest any level, full ladder, five-minute stop | 58% | +0.031 (+1.2) / +0.042 | +0.046 (+1.3) / +0.062 | +0.049 (+1.6) / +0.067 | +0.040 (+1.5) / +0.054 | no |
| Production's trades, T1 from the fill: under 0.30 ATR | 58% | -0.009 (-0.3) / -0.004 | +0.003 (+0.1) / +0.001 | +0.002 (+0.0) / +0.001 | -0.003 (-0.1) / -0.001 | no |
| Ladder: nearest level first | 58% | +0.018 (+1.0) / +0.029 | +0.051 (+1.9) / +0.080 | +0.043 (+1.9) / +0.068 | +0.030 (+1.5) / +0.048 | no |
| Trigger: nearest any at least a floor away, full ladder, five-minute stop | 56% | +0.022 (+1.0) / +0.040 | +0.063 (+1.9) / +0.116 | +0.061 (+2.1) / +0.113 | +0.041 (+1.6) / +0.077 | H2B |
| Opening range 15 minutes, range-multiple targets | 55% | +0.018 (+1.1) / +0.041 | +0.050 (+2.1) / +0.116 | +0.038 (+1.9) / +0.088 | +0.028 (+1.6) / +0.064 | H2 |
| Ladder: builder's targets without spacing | 54% | +0.020 (+1.1) / +0.034 | +0.042 (+1.8) / +0.071 | +0.038 (+1.8) / +0.066 | +0.029 (+1.5) / +0.050 | no |
| Strat on 15 minute bars at any brief level, setup-bar stop, next-open fill | 52% | -0.004 (-0.3) / -0.019 | +0.024 (+1.4) / +0.118 | +0.009 (+0.6) / +0.046 | +0.003 (+0.2) / +0.013 | no |
| Strat family L, 15 minute, 2-2 reversal, on the break | 51% | +0.026 (+2.0) / +0.123 | +0.047 (+2.6) / +0.227 | +0.042 (+2.6) / +0.202 | +0.034 (+2.4) / +0.162 | H1, H2, H2B, H12 |
| Strat family L, 15 minute, any pattern, on the break | 51% | +0.021 (+1.7) / +0.106 | +0.044 (+2.6) / +0.229 | +0.036 (+2.3) / +0.183 | +0.028 (+2.1) / +0.145 | H2, H2B, H12 |
| Strat on 15 minute bars at any brief level, setup-bar stop, next-open fill, 5/15/60 continuity | 50% | +0.009 (+0.6) / +0.038 | +0.029 (+1.5) / +0.125 | +0.017 (+1.0) / +0.072 | +0.013 (+0.9) / +0.055 | no |
| Strat on 5 minute bars at any brief level, setup-bar stop, next-open fill | 49% | -0.024 (-1.8) / -0.130 | +0.009 (+0.4) / +0.047 | +0.001 (+0.1) / +0.008 | -0.011 (-0.8) / -0.061 | no |
| Strat family L, 5 minute, any pattern, on the break | 49% | +0.003 (+0.3) / +0.019 | +0.032 (+1.6) / +0.179 | +0.025 (+1.5) / +0.141 | +0.014 (+1.0) / +0.080 | no |
| Strat family L, 15 minute, any pattern, on the break, 15/60 continuity | 49% | +0.035 (+2.5) / +0.166 | +0.052 (+2.7) / +0.247 | +0.048 (+2.8) / +0.228 | +0.042 (+2.8) / +0.197 | H1, H2, H2B, H12 |
| Strat family L, 15 minute, 2-2 reversal, on the break, 15/60 continuity | 49% | +0.030 (+2.1) / +0.121 | +0.043 (+2.2) / +0.177 | +0.040 (+2.3) / +0.163 | +0.035 (+2.3) / +0.142 | H2, H2B, H12 |
| Strat family L, 5 minute, 2-2 reversal, on the break | 49% | -0.002 (-0.1) / -0.009 | +0.021 (+1.1) / +0.117 | +0.016 (+1.0) / +0.091 | +0.007 (+0.5) / +0.041 | no |
| Strat family L, 60 minute, 2-2 reversal, on the break | 48% | -0.007 (-0.4) / -0.014 | +0.010 (+0.5) / +0.020 | -0.001 (-0.1) / -0.003 | -0.004 (-0.3) / -0.008 | no |
| Strat family L, 60 minute, 2-2 reversal, on the break, 15/60 continuity | 48% | -0.004 (-0.2) / -0.007 | +0.013 (+0.7) / +0.027 | +0.002 (+0.1) / +0.004 | -0.001 (-0.1) / -0.002 | no |
| Strat on 60 minute bars at any brief level, setup-bar stop, next-open fill, 5/15/60 continuity | 48% | -0.016 (-1.1) / -0.039 | -0.005 (-0.2) / -0.011 | -0.012 (-0.7) / -0.029 | -0.014 (-1.0) / -0.034 | no |
| Strat on 60 minute bars at any brief level, setup-bar stop, next-open fill | 48% | -0.017 (-1.2) / -0.043 | -0.004 (-0.2) / -0.011 | -0.009 (-0.5) / -0.022 | -0.013 (-0.9) / -0.033 | no |
| Ladder: brief targets plus range midpoints | 47% | +0.021 (+1.0) / +0.034 | +0.055 (+1.9) / +0.087 | +0.053 (+2.1) / +0.084 | +0.037 (+1.6) / +0.059 | H2B |
| Strat family L, 60 minute, any pattern, on the break | 46% | -0.007 (-0.5) / -0.019 | +0.013 (+0.7) / +0.035 | +0.006 (+0.4) / +0.016 | -0.001 (-0.0) / -0.002 | no |
| Strat family L, 60 minute, any pattern, on the break, 15/60 continuity | 46% | -0.004 (-0.3) / -0.012 | +0.016 (+0.9) / +0.042 | +0.008 (+0.5) / +0.022 | +0.002 (+0.1) / +0.005 | no |
| Strat on 5 minute bars at any brief level, setup-bar stop, next-open fill, 5/15/60 continuity | 46% | -0.015 (-1.0) / -0.073 | +0.003 (+0.1) / +0.014 | -0.010 (-0.6) / -0.051 | -0.013 (-0.8) / -0.062 | no |
| Strat family L, 5 minute, any pattern, on the break, 15/60 continuity | 46% | +0.019 (+1.2) / +0.099 | +0.026 (+1.2) / +0.135 | +0.030 (+1.6) / +0.158 | +0.025 (+1.5) / +0.129 | no |
| Ladder: brief targets plus ATR guides | 45% | +0.022 (+1.0) / +0.035 | +0.082 (+2.8) / +0.129 | +0.062 (+2.3) / +0.098 | +0.042 (+1.7) / +0.066 | H2, H2B |
| Strat family L, 5 minute, 2-1-2, on the break | 45% | +0.019 (+1.1) / +0.087 | +0.016 (+0.7) / +0.072 | +0.017 (+0.9) / +0.080 | +0.018 (+1.0) / +0.084 | no |
| Strat family L, 5 minute, 2-2 reversal, on the break, 15/60 continuity | 45% | +0.019 (+1.2) / +0.095 | +0.034 (+1.5) / +0.166 | +0.038 (+2.0) / +0.185 | +0.029 (+1.7) / +0.140 | H2B |
| Strat family L, 15 minute, 2-1-2, on the break | 45% | +0.013 (+0.7) / +0.036 | +0.012 (+0.5) / +0.033 | +0.025 (+1.1) / +0.068 | +0.019 (+0.9) / +0.052 | no |
| Strat family L, 5 minute, 3-1-2, on the break, 15/60 continuity | 45% | +0.063 (+1.9) / +0.073 | +0.119 (+2.6) / +0.138 | +0.109 (+2.7) / +0.127 | +0.086 (+2.4) / +0.100 | H2 |
| Opening range 30 minutes, range-multiple targets | 45% | +0.023 (+1.3) / +0.046 | +0.054 (+2.3) / +0.111 | +0.044 (+2.1) / +0.089 | +0.033 (+1.7) / +0.068 | H2, H2B |
| Strat family L, 5 minute, 3-1-2, on the break | 45% | +0.043 (+1.6) / +0.073 | +0.091 (+2.4) / +0.155 | +0.079 (+2.4) / +0.134 | +0.061 (+2.1) / +0.103 | H2 |
| Strat family L, 15 minute, 2-1-2, on the break, 15/60 continuity | 44% | +0.018 (+0.8) / +0.041 | +0.021 (+0.7) / +0.047 | +0.034 (+1.3) / +0.078 | +0.026 (+1.1) / +0.059 | no |
| Strat family L, 5 minute, 2-1-2, on the break, 15/60 continuity | 44% | +0.032 (+1.6) / +0.118 | +0.031 (+1.1) / +0.112 | +0.043 (+1.8) / +0.156 | +0.037 (+1.8) / +0.137 | no |
| Strat family L, 15 minute, 3-1-2, on the break, 15/60 continuity | 42% | +0.007 (+0.2) / +0.004 | +0.008 (+0.1) / +0.005 | +0.010 (+0.2) / +0.006 | +0.008 (+0.2) / +0.005 | no |
| Production's trades, T1 from the trigger: 0.30 to 0.60 ATR | 42% | +0.012 (+0.4) / +0.010 | +0.069 (+1.8) / +0.056 | +0.053 (+1.5) / +0.043 | +0.032 (+1.0) / +0.026 | no |
| Strat family L, 15 minute, 3-1-2, on the break | 42% | +0.001 (+0.0) / +0.001 | +0.006 (+0.1) / +0.004 | +0.017 (+0.4) / +0.011 | +0.009 (+0.2) / +0.006 | no |
| E12: confirm the close beyond the next level past the trigger | 42% | +0.036 (+1.5) / +0.037 | +0.070 (+2.5) / +0.072 | +0.053 (+2.0) / +0.055 | +0.045 (+1.8) / +0.046 | H2, H2B |
| Strat family L, 60 minute, 3-1-2, on the break, 15/60 continuity | 42% | -0.021 (-0.3) / -0.002 | +0.079 (+0.8) / +0.006 | +0.053 (+0.6) / +0.004 | +0.016 (+0.2) / +0.001 | not evaluable |
| Strat family L, 60 minute, 3-1-2, on the break | 41% | -0.022 (-0.3) / -0.002 | +0.078 (+0.7) / +0.006 | +0.052 (+0.5) / +0.004 | +0.015 (+0.2) / +0.001 | not evaluable |
| Strat family L, 60 minute, 2-1-2, on the break | 40% | +0.000 (+0.0) / +0.000 | +0.019 (+0.5) / +0.014 | +0.030 (+0.9) / +0.021 | +0.015 (+0.5) / +0.011 | no |
| Strat family L, 60 minute, 2-1-2, on the break, 15/60 continuity | 40% | +0.000 (+0.0) / +0.000 | +0.021 (+0.5) / +0.015 | +0.031 (+0.9) / +0.021 | +0.016 (+0.5) / +0.011 | no |
| Production's trades, Stop width: wide third (from 0.44) | 39% | -0.013 (-0.5) / -0.008 | +0.002 (+0.1) / +0.001 | -0.003 (-0.1) / -0.002 | -0.008 (-0.3) / -0.005 | no |
| Production's trades, Prior day's bar 1 | 38% | +0.091 (+1.3) / +0.015 | +0.084 (+1.0) / +0.014 | +0.090 (+1.1) / +0.015 | +0.090 (+1.2) / +0.015 | not evaluable |
| Production's trades, Against the gap | 37% | +0.021 (+0.6) / +0.013 | +0.057 (+1.3) / +0.034 | +0.043 (+1.0) / +0.026 | +0.032 (+0.8) / +0.019 | no |
| Production's trades, First five minutes' volume: high third (from 1.04) | 37% | +0.032 (+0.9) / +0.018 | +0.066 (+1.5) / +0.038 | +0.053 (+1.3) / +0.030 | +0.043 (+1.1) / +0.024 | no |
| Confirmation on a 15 minute close | 37% | +0.037 (+1.6) / +0.052 | +0.064 (+2.3) / +0.090 | +0.057 (+2.1) / +0.079 | +0.047 (+1.9) / +0.065 | H2, H2B |
| No entry before 10:00 | 36% | +0.029 (+1.3) / +0.038 | +0.066 (+2.4) / +0.086 | +0.051 (+2.0) / +0.066 | +0.040 (+1.7) / +0.052 | H2, H2B |
| Stop: 1.00 ATR from the fill | 36% | -0.006 (-0.6) / -0.010 | +0.009 (+0.7) / +0.014 | +0.002 (+0.2) / +0.003 | -0.002 (-0.2) / -0.003 | no |
| Stop: 0.75 ATR from the fill | 36% | -0.003 (-0.2) / -0.005 | +0.019 (+1.1) / +0.030 | +0.008 (+0.5) / +0.013 | +0.002 (+0.2) / +0.004 | no |
| Production's trades, T1 from the fill: 0.30 to 0.60 ATR | 36% | +0.028 (+0.8) / +0.019 | +0.090 (+2.1) / +0.060 | +0.072 (+1.7) / +0.048 | +0.050 (+1.3) / +0.033 | H2 |
| Production's trades, Prior day's bar 2U against | 36% | +0.123 (+2.3) / +0.043 | +0.168 (+2.6) / +0.059 | +0.141 (+2.3) / +0.049 | +0.132 (+2.3) / +0.046 | H2 |
| Confirmation on a 10 minute close | 36% | +0.031 (+1.3) / +0.047 | +0.062 (+2.1) / +0.093 | +0.053 (+1.9) / +0.079 | +0.042 (+1.6) / +0.063 | H2 |
| ATR guides as targets on blank cards | 36% | +0.036 (+1.6) / +0.068 | +0.057 (+2.1) / +0.107 | +0.056 (+2.2) / +0.105 | +0.046 (+1.9) / +0.087 | H2, H2B |
| Opened-through sessions entered | 35% | +0.052 (+2.2) / +0.091 | +0.087 (+3.0) / +0.153 | +0.079 (+2.9) / +0.139 | +0.065 (+2.6) / +0.115 | H1, H2, H2B, H12 |
| Production's trades, Prior day's bar 3 | 35% | +0.027 (+0.4) / +0.004 | +0.046 (+0.6) / +0.007 | +0.039 (+0.5) / +0.006 | +0.033 (+0.5) / +0.005 | not evaluable |
| Production's trades, Stop width: middle third | 35% | +0.042 (+1.1) / +0.022 | +0.078 (+1.8) / +0.041 | +0.056 (+1.3) / +0.030 | +0.049 (+1.2) / +0.026 | no |
| Stop: 0.50 ATR from the fill | 35% | -0.010 (-0.5) / -0.016 | +0.015 (+0.7) / +0.024 | +0.004 (+0.2) / +0.007 | -0.003 (-0.1) / -0.005 | no |
| Production's trades, PUT | 34% | +0.026 (+0.8) / +0.022 | +0.061 (+1.5) / +0.052 | +0.051 (+1.3) / +0.043 | +0.038 (+1.0) / +0.032 | no |
| Production's trades, Prior day's bar 2D against | 34% | +0.029 (+0.5) / +0.009 | +0.071 (+1.1) / +0.022 | +0.060 (+1.0) / +0.018 | +0.045 (+0.8) / +0.014 | no |
| Re-entry after a stop, structural stop | 34% | +0.037 (+1.5) / +0.061 | +0.073 (+2.5) / +0.118 | +0.062 (+2.2) / +0.100 | +0.050 (+1.9) / +0.081 | H2, H2B |
| Production's trades, IWM | 34% | -0.024 (-0.8) / -0.014 | -0.007 (-0.2) / -0.004 | -0.011 (-0.3) / -0.006 | -0.018 (-0.5) / -0.010 | no |
| Production: confirmed close, day-type filter, structural stop, brief ladder | 34% | +0.034 (+1.4) / +0.054 | +0.065 (+2.2) / +0.103 | +0.058 (+2.0) / +0.091 | +0.046 (+1.8) / +0.073 | H2, H2B |
| Production's trades, SPY and QQQ | 34% | +0.067 (+2.1) / +0.068 | +0.105 (+2.9) / +0.107 | +0.095 (+2.7) / +0.097 | +0.081 (+2.5) / +0.083 | H1, H2, H2B, H12 |
| Production's trades, First five minutes' volume: middle third | 34% | +0.011 (+0.3) / +0.007 | +0.042 (+1.0) / +0.026 | +0.041 (+1.0) / +0.026 | +0.026 (+0.7) / +0.017 | no |
| Production's trades, CALL | 33% | +0.044 (+1.2) / +0.032 | +0.070 (+1.6) / +0.052 | +0.065 (+1.6) / +0.048 | +0.054 (+1.4) / +0.040 | no |
| Confirmation on a 3 minute close | 32% | +0.021 (+0.9) / +0.035 | +0.052 (+1.8) / +0.087 | +0.046 (+1.6) / +0.077 | +0.034 (+1.3) / +0.056 | no |
| Production's trades, Prior day's bar 2D with | 32% | -0.095 (-1.7) / -0.028 | -0.065 (-1.0) / -0.019 | -0.060 (-0.9) / -0.018 | -0.078 (-1.3) / -0.023 | no |
| Production's trades, With the gap | 32% | +0.042 (+1.2) / +0.041 | +0.069 (+1.8) / +0.068 | +0.066 (+1.8) / +0.065 | +0.054 (+1.5) / +0.053 | no |
| Confirmation on a 2 minute close | 32% | +0.025 (+1.0) / +0.042 | +0.055 (+1.8) / +0.094 | +0.048 (+1.7) / +0.082 | +0.036 (+1.3) / +0.062 | no |
| Opening range 30 minutes, brief targets | 31% | +0.039 (+1.7) / +0.065 | +0.077 (+2.8) / +0.130 | +0.067 (+2.6) / +0.113 | +0.053 (+2.2) / +0.089 | H2, H2B, H12 |
| Confirmation on a 1 minute close | 31% | +0.036 (+1.4) / +0.064 | +0.068 (+2.2) / +0.120 | +0.065 (+2.2) / +0.115 | +0.051 (+1.8) / +0.089 | H2, H2B |
| Strat family T, 15 minute, 2-2 reversal, on the break, 15/60 continuity | 30% | +0.021 (+0.7) / +0.013 | +0.052 (+1.5) / +0.032 | +0.045 (+1.3) / +0.028 | +0.033 (+1.1) / +0.020 | no |
| Strat on 5 minute bars at the trigger, brief plan, next-open fill, 5/15/60 continuity | 30% | +0.036 (+1.4) / +0.045 | +0.059 (+2.0) / +0.074 | +0.051 (+1.8) / +0.065 | +0.044 (+1.6) / +0.055 | no |
| Strat family T, 15 minute, 2-2 reversal, on the break | 30% | +0.020 (+0.7) / +0.014 | +0.046 (+1.4) / +0.034 | +0.038 (+1.2) / +0.028 | +0.029 (+1.0) / +0.021 | no |
| Stop: 0.25 ATR from the fill | 30% | +0.020 (+0.6) / +0.031 | +0.052 (+1.4) / +0.083 | +0.046 (+1.3) / +0.073 | +0.033 (+1.0) / +0.052 | no |
| Production's trades, First five minutes' volume: low third (under 0.74) | 29% | +0.075 (+1.4) / +0.028 | +0.103 (+1.7) / +0.039 | +0.092 (+1.6) / +0.035 | +0.084 (+1.5) / +0.031 | no |
| Strat on 15 minute bars at the trigger, brief plan, next-open fill, 5/15/60 continuity | 29% | +0.028 (+1.0) / +0.018 | +0.041 (+1.3) / +0.027 | +0.035 (+1.2) / +0.023 | +0.031 (+1.1) / +0.021 | no |
| Strat family T, 15 minute, any pattern, on the break, 15/60 continuity | 29% | +0.015 (+0.5) / +0.011 | +0.044 (+1.4) / +0.033 | +0.039 (+1.3) / +0.029 | +0.027 (+0.9) / +0.020 | no |
| Opening range 15 minutes, brief targets | 29% | +0.034 (+1.3) / +0.065 | +0.066 (+2.2) / +0.127 | +0.061 (+2.1) / +0.117 | +0.047 (+1.7) / +0.091 | H2, H2B |
| Strat family T, 5 minute, any pattern, on the break, 15/60 continuity | 29% | +0.044 (+1.6) / +0.060 | +0.068 (+2.2) / +0.094 | +0.062 (+2.1) / +0.085 | +0.053 (+1.9) / +0.073 | H2, H2B |
| Production's trades, Prior day's bar 2U with | 29% | +0.023 (+0.4) / +0.007 | +0.042 (+0.7) / +0.012 | +0.039 (+0.6) / +0.011 | +0.031 (+0.5) / +0.009 | no |
| Strat on 15 minute bars at the trigger, brief plan, next-open fill | 29% | +0.005 (+0.2) / +0.004 | +0.024 (+0.8) / +0.019 | +0.022 (+0.7) / +0.017 | +0.013 (+0.5) / +0.011 | no |
| Strat family T, 5 minute, 2-2 reversal, on the break, 15/60 continuity | 29% | +0.052 (+1.8) / +0.059 | +0.084 (+2.6) / +0.096 | +0.076 (+2.4) / +0.087 | +0.064 (+2.2) / +0.073 | H2, H2B, H12 |
| Strat on 5 minute bars at the trigger, brief plan, next-open fill | 28% | +0.027 (+1.0) / +0.043 | +0.051 (+1.6) / +0.083 | +0.045 (+1.5) / +0.072 | +0.036 (+1.2) / +0.057 | no |
| Strat family T, 15 minute, any pattern, on the break | 28% | +0.003 (+0.1) / +0.002 | +0.028 (+0.9) / +0.024 | +0.023 (+0.8) / +0.020 | +0.013 (+0.5) / +0.011 | no |
| Strat family T, 5 minute, any pattern, on the break | 28% | +0.042 (+1.5) / +0.068 | +0.064 (+2.1) / +0.104 | +0.057 (+1.9) / +0.093 | +0.049 (+1.7) / +0.081 | H2 |
| Strat family T, 5 minute, 2-2 reversal, on the break | 28% | +0.031 (+1.1) / +0.045 | +0.061 (+1.9) / +0.088 | +0.049 (+1.6) / +0.070 | +0.040 (+1.4) / +0.058 | no |
| Strat family T, 5 minute, 2-1-2, on the break | 27% | +0.065 (+1.9) / +0.054 | +0.086 (+2.3) / +0.072 | +0.081 (+2.2) / +0.067 | +0.073 (+2.1) / +0.061 | H2, H2B, H12 |
| Strat family T, 5 minute, 2-1-2, on the break, 15/60 continuity | 27% | +0.027 (+0.8) / +0.018 | +0.047 (+1.3) / +0.031 | +0.042 (+1.2) / +0.028 | +0.034 (+1.0) / +0.023 | no |
| Strat family T, 5 minute, 3-1-2, on the break | 26% | +0.091 (+1.6) / +0.019 | +0.097 (+1.4) / +0.020 | +0.122 (+1.8) / +0.026 | +0.107 (+1.7) / +0.022 | not evaluable |
| Production's trades, Stop width: narrow third (under 0.30) | 25% | +0.098 (+1.6) / +0.040 | +0.148 (+2.1) / +0.060 | +0.155 (+2.3) / +0.064 | +0.127 (+2.0) / +0.052 | H2, H2B, H12 |
| Strat family T, 5 minute, 3-1-2, on the break, 15/60 continuity | 25% | +0.031 (+0.5) / +0.005 | -0.002 (-0.0) / -0.000 | +0.033 (+0.5) / +0.005 | +0.032 (+0.5) / +0.005 | not evaluable |
| Stop: five-minute floored | 25% | +0.033 (+0.8) / +0.052 | +0.078 (+1.6) / +0.123 | +0.065 (+1.4) / +0.103 | +0.049 (+1.1) / +0.077 | no |
| Re-entry after a stop, five-minute stop | 24% | +0.029 (+0.8) / +0.057 | +0.081 (+1.8) / +0.159 | +0.064 (+1.5) / +0.126 | +0.047 (+1.2) / +0.092 | no |
| Strat family T, 15 minute, 3-1-2, on the break, 15/60 continuity | 24% | +0.079 (+1.1) / +0.005 | +0.103 (+1.3) / +0.007 | +0.107 (+1.4) / +0.007 | +0.093 (+1.3) / +0.006 | not evaluable |
| Strat family T, 15 minute, 3-1-2, on the break | 24% | +0.087 (+1.3) / +0.006 | +0.104 (+1.4) / +0.008 | +0.108 (+1.5) / +0.008 | +0.098 (+1.5) / +0.007 | not evaluable |
| Stop: 0.15 ATR from the fill | 24% | +0.041 (+1.0) / +0.065 | +0.100 (+2.0) / +0.158 | +0.085 (+1.7) / +0.135 | +0.063 (+1.4) / +0.100 | H2 |
| Strat family T, 15 minute, 2-1-2, on the break, 15/60 continuity | 23% | +0.013 (+0.3) / +0.004 | +0.032 (+0.8) / +0.009 | +0.027 (+0.7) / +0.007 | +0.020 (+0.5) / +0.005 | no |
| Strat family T, 60 minute, 2-1-2, on the break | 23% | -0.025 (-0.5) / -0.002 | -0.004 (-0.1) / -0.000 | -0.002 (-0.0) / -0.000 | -0.014 (-0.2) / -0.001 | not evaluable |
| Strat family T, 15 minute, 2-1-2, on the break | 22% | -0.013 (-0.4) / -0.004 | +0.003 (+0.1) / +0.001 | -0.001 (-0.0) / -0.000 | -0.007 (-0.2) / -0.002 | no |
| Strat family T, 60 minute, 2-2 reversal, on the break | 22% | +0.027 (+0.8) / +0.005 | +0.064 (+1.6) / +0.013 | +0.058 (+1.5) / +0.012 | +0.042 (+1.2) / +0.009 | not evaluable |
| Strat family T, 60 minute, 2-1-2, on the break, 15/60 continuity | 22% | -0.026 (-0.5) / -0.002 | -0.004 (-0.1) / -0.000 | -0.002 (-0.0) / -0.000 | -0.014 (-0.2) / -0.001 | not evaluable |
| Strat family T, 60 minute, 2-2 reversal, on the break, 15/60 continuity | 22% | +0.032 (+0.9) / +0.006 | +0.069 (+1.7) / +0.014 | +0.063 (+1.6) / +0.013 | +0.047 (+1.3) / +0.010 | not evaluable |
| Strat family T, 60 minute, any pattern, on the break | 22% | +0.008 (+0.3) / +0.002 | +0.040 (+1.2) / +0.011 | +0.036 (+1.1) / +0.010 | +0.022 (+0.7) / +0.006 | no |
| Strat on 60 minute bars at the trigger, brief plan, next-open fill, 5/15/60 continuity | 22% | +0.007 (+0.2) / +0.002 | +0.037 (+1.0) / +0.010 | +0.030 (+0.9) / +0.008 | +0.019 (+0.6) / +0.005 | no |
| Strat family T, 60 minute, any pattern, on the break, 15/60 continuity | 22% | +0.011 (+0.4) / +0.003 | +0.043 (+1.3) / +0.012 | +0.040 (+1.2) / +0.011 | +0.026 (+0.8) / +0.007 | no |
| Strat on 60 minute bars at the trigger, brief plan, next-open fill | 22% | +0.009 (+0.3) / +0.003 | +0.036 (+1.1) / +0.010 | +0.031 (+0.9) / +0.009 | +0.020 (+0.6) / +0.006 | no |
| Production's trades, T1 from the trigger: over 0.60 ATR | 14% | +0.083 (+1.8) / +0.048 | +0.086 (+1.8) / +0.050 | +0.089 (+1.9) / +0.051 | +0.086 (+1.9) / +0.050 | no |
| Production's trades, T1 from the fill: over 0.60 ATR | 10% | +0.078 (+1.6) / +0.039 | +0.083 (+1.7) / +0.041 | +0.085 (+1.7) / +0.042 | +0.082 (+1.6) / +0.040 | no |
| Strat family T, 60 minute, 3-1-2, on the break | 0% | +0.055 (+0.3) / +0.000 | +0.055 (+0.3) / +0.000 | +0.055 (+0.3) / +0.000 | +0.055 (+0.3) / +0.000 | not evaluable |
| Strat family T, 60 minute, 3-1-2, on the break, 15/60 continuity | 0% | +0.055 (+0.3) / +0.000 | +0.055 (+0.3) / +0.000 | +0.055 (+0.3) / +0.000 | +0.055 (+0.3) / +0.000 | not evaluable |
