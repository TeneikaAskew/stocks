# Follow-through: the holdout (2024-01-02 to 2026-12-07, 736 session dates)

Rules, volume medians, filter directions and the chosen exits were frozen on the fit period (2017-01-03 to 2023-12-29, 1747 session dates) and are read from `frozen.json`.

**Tests:** 86. **Hold on the holdout** (at least 1.96 standard errors in the fit period's direction): 22. **Pass Holm at 5% over all 86:** 12.

**The exit chosen on the fit period, against the ratchet on the holdout:** IWM: Out at Q1 (-0.021 R per day, z -0.85); QQQ: Ratchet (baseline); SPY: Ratchet (baseline); all: Ratchet (baseline)

## Every test

z is in the frozen direction (for a filter, the side the fit period's real-run rate favoured; for an exit or an entry, the sign the fit period showed), so a negative z means the holdout went the other way. A test holds only when z is at least 1.96 and the holdout has the fit period's sign.

| Test | Ticker | What | Fit | Holdout | z | Same sign | Holds | p vs Holm bar | Passes Holm |
|---|---|---|---|---|---|---|---|---|---|
| exit vs ratchet | IWM | Out at T1 | +0.004 | -0.032 | -2.00 | no | no | 0.9775 vs 0.01000 | no |
| exit vs ratchet | IWM | Out at Q1 | +0.017 | -0.021 | -0.85 | no | no | 0.8028 vs 0.00263 | no |
| exit vs ratchet | IWM | Half Q1, rest Q2 | +0.017 | -0.032 | -1.69 | no | no | 0.9547 vs 0.00625 | no |
| exit vs ratchet | IWM | Trail to the last broken level | +0.011 | -0.033 | -1.71 | no | no | 0.9561 vs 0.00714 | no |
| exit vs ratchet | IWM | Hold while 2s | +0.015 | -0.020 | -0.69 | no | no | 0.7564 vs 0.00217 | no |
| exit vs ratchet | QQQ | Out at T1 | -0.022 | -0.032 | +1.96 | yes | **holds** | 0.0250 vs 0.00078 | no |
| exit vs ratchet | QQQ | Out at Q1 | -0.020 | -0.055 | +2.12 | yes | **holds** | 0.0170 vs 0.00075 | no |
| exit vs ratchet | QQQ | Half Q1, rest Q2 | -0.022 | -0.044 | +2.10 | yes | **holds** | 0.0177 vs 0.00077 | no |
| exit vs ratchet | QQQ | Trail to the last broken level | -0.005 | -0.041 | +1.94 | yes | no | 0.0265 vs 0.00081 | no |
| exit vs ratchet | QQQ | Hold while 2s | -0.042 | -0.046 | +1.52 | yes | no | 0.0637 vs 0.00082 | no |
| exit vs ratchet | SPY | Out at T1 | -0.030 | -0.010 | +0.59 | yes | no | 0.2760 vs 0.00102 | no |
| exit vs ratchet | SPY | Out at Q1 | -0.042 | -0.029 | +1.23 | yes | no | 0.1094 vs 0.00086 | no |
| exit vs ratchet | SPY | Half Q1, rest Q2 | -0.030 | -0.019 | +0.99 | yes | no | 0.1611 vs 0.00091 | no |
| exit vs ratchet | SPY | Trail to the last broken level | -0.033 | -0.011 | +0.64 | yes | no | 0.2619 vs 0.00100 | no |
| exit vs ratchet | SPY | Hold while 2s | -0.056 | -0.020 | +0.75 | yes | no | 0.2279 vs 0.00096 | no |
| exit vs ratchet | all | Out at T1 | -0.044 | -0.073 | +2.10 | yes | **holds** | 0.0177 vs 0.00076 | no |
| exit vs ratchet | all | Out at Q1 | -0.039 | -0.104 | +1.96 | yes | no | 0.0253 vs 0.00079 | no |
| exit vs ratchet | all | Half Q1, rest Q2 | -0.031 | -0.095 | +2.17 | yes | **holds** | 0.0149 vs 0.00072 | no |
| exit vs ratchet | all | Trail to the last broken level | -0.023 | -0.086 | +2.12 | yes | **holds** | 0.0168 vs 0.00074 | no |
| exit vs ratchet | all | Hold while 2s | -0.075 | -0.086 | +1.42 | yes | no | 0.0780 vs 0.00085 | no |
| filter, real run | IWM | Volume, first 5 minutes (false is the better side) | +0.2 pts | -7.5 pts | -1.77 | no | no | 0.9617 vs 0.00833 | no |
| filter, R per trade | IWM | Volume, first 5 minutes (false is the better side) | -0.043 | -0.015 | -0.13 | yes | no | 0.5529 vs 0.00143 | no |
| filter, real run | IWM | Volume, first 15 minutes (true is the better side) | +7.7 pts | -0.1 pts | -0.02 | no | no | 0.5082 vs 0.00135 | no |
| filter, R per trade | IWM | Volume, first 15 minutes (true is the better side) | +0.270 | +0.097 | +0.68 | yes | no | 0.2475 vs 0.00098 | no |
| filter, real run | IWM | 5 minute EMAs (true is the better side) | +0.6 pts | -3.9 pts | -0.61 | no | no | 0.7292 vs 0.00192 | no |
| filter, R per trade | IWM | 5 minute EMAs (true is the better side) | +0.005 | -0.101 | -0.53 | no | no | 0.7026 vs 0.00179 | no |
| filter, real run | IWM | Daily EMAs (true is the better side) | +2.2 pts | -0.2 pts | -0.04 | no | no | 0.5147 vs 0.00139 | no |
| filter, R per trade | IWM | Daily EMAs (true is the better side) | -0.073 | +0.003 | +0.03 | no | no | 0.4893 vs 0.00125 | no |
| filter, real run | IWM | Stronger than SPY (true is the better side) | +12.8 pts | -2.4 pts | -0.30 | no | no | 0.6183 vs 0.00161 | no |
| filter, R per trade | IWM | Stronger than SPY (true is the better side) | +0.275 | -0.402 | -1.53 | no | no | 0.9368 vs 0.00500 | no |
| filter, real run | IWM | With the prior day (false is the better side) | +4.6 pts | -1.7 pts | -0.28 | no | no | 0.6101 vs 0.00156 | no |
| filter, R per trade | IWM | With the prior day (false is the better side) | +0.102 | +0.017 | +0.09 | yes | no | 0.4633 vs 0.00122 | no |
| filter, real run | IWM | FTFC (false is the better side) | +4.3 pts | +10.3 pts | +2.44 | yes | **holds** | 0.0073 vs 0.00069 | no |
| filter, R per trade | IWM | FTFC (false is the better side) | -0.005 | +0.313 | +2.82 | no | no | 0.0024 vs 0.00068 | no |
| filter, real run | QQQ | Volume, first 5 minutes (true is the better side) | +7.3 pts | +9.7 pts | +2.24 | yes | **holds** | 0.0126 vs 0.00070 | no |
| filter, R per trade | QQQ | Volume, first 5 minutes (true is the better side) | +0.082 | +0.123 | +0.99 | yes | no | 0.1600 vs 0.00089 | no |
| filter, real run | QQQ | Volume, first 15 minutes (true is the better side) | +3.1 pts | +0.6 pts | +0.10 | yes | no | 0.4583 vs 0.00116 | no |
| filter, R per trade | QQQ | Volume, first 15 minutes (true is the better side) | +0.087 | -0.023 | -0.16 | no | no | 0.5646 vs 0.00147 | no |
| filter, real run | QQQ | 5 minute EMAs (true is the better side) | +2.1 pts | +2.5 pts | +0.36 | yes | no | 0.3607 vs 0.00109 | no |
| filter, R per trade | QQQ | 5 minute EMAs (true is the better side) | +0.057 | -0.195 | -0.92 | no | no | 0.8202 vs 0.00294 | no |
| filter, real run | QQQ | Daily EMAs (false is the better side) | +1.8 pts | -3.5 pts | -0.77 | no | no | 0.7806 vs 0.00227 | no |
| filter, R per trade | QQQ | Daily EMAs (false is the better side) | +0.027 | +0.026 | +0.20 | yes | no | 0.4207 vs 0.00114 | no |
| filter, real run | QQQ | Stronger than SPY (true is the better side) | +6.8 pts | -6.5 pts | -0.85 | no | no | 0.8014 vs 0.00250 | no |
| filter, R per trade | QQQ | Stronger than SPY (true is the better side) | -0.018 | +0.165 | +0.82 | no | no | 0.2057 vs 0.00094 | no |
| filter, real run | QQQ | With the prior day (true is the better side) | +0.2 pts | +3.4 pts | +0.49 | yes | no | 0.3132 vs 0.00104 | no |
| filter, R per trade | QQQ | With the prior day (true is the better side) | +0.006 | -0.265 | -1.32 | no | no | 0.9060 vs 0.00385 | no |
| filter, real run | QQQ | FTFC (true is the better side) | +5.4 pts | -5.9 pts | -1.36 | no | no | 0.9130 vs 0.00417 | no |
| filter, R per trade | QQQ | FTFC (true is the better side) | -0.032 | -0.079 | -0.60 | yes | no | 0.7268 vs 0.00185 | no |
| filter, real run | SPY | Volume, first 5 minutes (true is the better side) | +0.7 pts | +4.6 pts | +0.98 | yes | no | 0.1626 vs 0.00093 | no |
| filter, R per trade | SPY | Volume, first 5 minutes (true is the better side) | -0.170 | -0.164 | -1.20 | yes | no | 0.8848 vs 0.00357 | no |
| filter, real run | SPY | Volume, first 15 minutes (true is the better side) | +8.2 pts | +0.0 pts | +0.01 | yes | no | 0.4978 vs 0.00132 | no |
| filter, R per trade | SPY | Volume, first 15 minutes (true is the better side) | -0.115 | -0.188 | -1.38 | yes | no | 0.9166 vs 0.00455 | no |
| filter, real run | SPY | 5 minute EMAs (true is the better side) | +11.0 pts | +7.3 pts | +1.04 | yes | no | 0.1481 vs 0.00088 | no |
| filter, R per trade | SPY | 5 minute EMAs (true is the better side) | +0.115 | -0.051 | -0.21 | no | no | 0.5818 vs 0.00152 | no |
| filter, real run | SPY | Daily EMAs (true is the better side) | +0.7 pts | -13.8 pts | -3.00 | no | no | 0.9987 vs 0.02500 | no |
| filter, R per trade | SPY | Daily EMAs (true is the better side) | -0.077 | -0.211 | -1.65 | yes | no | 0.9503 vs 0.00556 | no |
| filter, real run | SPY | With the prior day (true is the better side) | +9.5 pts | +14.3 pts | +2.21 | yes | **holds** | 0.0135 vs 0.00071 | no |
| filter, R per trade | SPY | With the prior day (true is the better side) | +0.025 | +0.092 | +0.38 | yes | no | 0.3508 vs 0.00106 | no |
| filter, real run | SPY | FTFC (true is the better side) | +3.7 pts | -11.8 pts | -2.52 | no | no | 0.9942 vs 0.01667 | no |
| filter, R per trade | SPY | FTFC (true is the better side) | -0.039 | -0.091 | -0.65 | yes | no | 0.7422 vs 0.00208 | no |
| filter, real run | all | Volume, first 5 minutes (true is the better side) | +2.8 pts | +7.4 pts | +2.93 | yes | **holds** | 0.0017 vs 0.00068 | no |
| filter, R per trade | all | Volume, first 5 minutes (true is the better side) | -0.004 | +0.001 | +0.02 | no | no | 0.4931 vs 0.00128 | no |
| filter, real run | all | Volume, first 15 minutes (true is the better side) | +6.2 pts | +0.3 pts | +0.10 | yes | no | 0.4593 vs 0.00119 | no |
| filter, R per trade | all | Volume, first 15 minutes (true is the better side) | +0.068 | -0.042 | -0.52 | no | no | 0.6990 vs 0.00172 | no |
| filter, real run | all | 5 minute EMAs (true is the better side) | +4.7 pts | +1.2 pts | +0.31 | yes | no | 0.3794 vs 0.00111 | no |
| filter, R per trade | all | 5 minute EMAs (true is the better side) | +0.050 | -0.111 | -0.90 | no | no | 0.8169 vs 0.00278 | no |
| filter, real run | all | Daily EMAs (true is the better side) | +0.3 pts | -2.9 pts | -1.12 | no | no | 0.8696 vs 0.00333 | no |
| filter, R per trade | all | Daily EMAs (true is the better side) | -0.056 | -0.070 | -0.98 | yes | no | 0.8364 vs 0.00313 | no |
| filter, real run | all | Stronger than SPY (true is the better side) | +9.3 pts | -4.6 pts | -0.83 | no | no | 0.7975 vs 0.00238 | no |
| filter, R per trade | all | Stronger than SPY (true is the better side) | +0.097 | -0.102 | -0.63 | no | no | 0.7340 vs 0.00200 | no |
| filter, real run | all | With the prior day (true is the better side) | +2.3 pts | +5.5 pts | +1.45 | yes | no | 0.0732 vs 0.00083 | no |
| filter, R per trade | all | With the prior day (true is the better side) | -0.028 | -0.058 | -0.49 | yes | no | 0.6884 vs 0.00167 | no |
| filter, real run | all | FTFC (true is the better side) | +1.7 pts | -9.2 pts | -3.63 | no | no | 0.9999 vs 0.05000 | no |
| filter, R per trade | all | FTFC (true is the better side) | -0.022 | -0.165 | -2.25 | yes | no | 0.9876 vs 0.01250 | no |
| entry vs touch | IWM | confirmed close | +6.2 pts | +7.1 pts | +3.84 | yes | **holds** | 0.0001 vs 0.00067 | yes |
| entry vs touch | IWM | 5 minute 2-2 | +15.5 pts | +16.8 pts | +7.60 | yes | **holds** | 0.0000 vs 0.00061 | yes |
| entry vs touch | IWM | 15 minute 2-2 | +15.7 pts | +19.0 pts | +7.25 | yes | **holds** | 0.0000 vs 0.00063 | yes |
| entry vs touch | QQQ | confirmed close | +6.6 pts | +6.9 pts | +4.01 | yes | **holds** | 0.0000 vs 0.00066 | yes |
| entry vs touch | QQQ | 5 minute 2-2 | +17.7 pts | +15.1 pts | +7.13 | yes | **holds** | 0.0000 vs 0.00063 | yes |
| entry vs touch | QQQ | 15 minute 2-2 | +17.8 pts | +16.9 pts | +6.45 | yes | **holds** | 0.0000 vs 0.00064 | yes |
| entry vs touch | SPY | confirmed close | +7.6 pts | +9.6 pts | +4.98 | yes | **holds** | 0.0000 vs 0.00065 | yes |
| entry vs touch | SPY | 5 minute 2-2 | +18.2 pts | +16.9 pts | +8.94 | yes | **holds** | 0.0000 vs 0.00060 | yes |
| entry vs touch | SPY | 15 minute 2-2 | +21.7 pts | +19.6 pts | +7.83 | yes | **holds** | 0.0000 vs 0.00060 | yes |
| entry vs touch | all | confirmed close | +6.8 pts | +7.8 pts | +7.36 | yes | **holds** | 0.0000 vs 0.00062 | yes |
| entry vs touch | all | 5 minute 2-2 | +17.1 pts | +16.3 pts | +13.58 | yes | **holds** | 0.0000 vs 0.00058 | yes |
| entry vs touch | all | 15 minute 2-2 | +18.3 pts | +18.5 pts | +12.41 | yes | **holds** | 0.0000 vs 0.00059 | yes |

## Part 1: follow-through after the first touch

### IWM
| Side | Level | Days ahead of the open | Touched | Touches | Beyond +5 | +15 | +30 | +60 | At the close | Back at trigger within 5 min | Median further run (ATR) | (R) | 5 min 2-2 follows | 15 min 2-2 follows | Real run |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| up | Trigger | 694 | 61% | 426 | 50% | 47% | 51% | 51% | 49% | 71% | 0.05 | 0.13 | 58% | 46% | 12% |
| up | 0.25 ATR past trigger | 734 | 36% | 264 | 49% | 50% | 50% | 56% | 51% | 4% | 0.18 | 0.55 | 56% | 44% | 31% |
| up | 0.50 ATR past trigger | 734 | 17% | 123 | 59% | 55% | 57% | 52% | 59% | 0% | 0.21 | 0.59 | 59% | 44% | 34% |
| up | 0.75 ATR past trigger | 734 | 8% | 56 | 45% | 42% | 47% | 60% | 54% | 0% | 0.27 | 0.58 | 57% | 39% | 36% |
| up | 1.00 ATR past trigger | 734 | 4% | 30 | 50% | 39% | 65% | 44% | 37% | 0% | 0.19 | 0.42 | 53% | 40% | 30% |
| up | Card T1 | 617 | 19% | 116 | 54% | 51% | 47% | 49% | 55% | 2% | 0.22 | 0.60 | 48% | 41% | 31% |
| up | Card T2 | 387 | 5% | 20 | 50% | 45% | 56% | 47% | 60% | 0% | 0.18 | 0.50 | 40% | 35% | 25% |
| up | Card T3 | 148 | 1% | 2 | 0% | 0% | 100% | 100% | 0% | 0% | 0.17 | 0.45 | 50% | 0% | 50% |
| down | Trigger | 711 | 66% | 467 | 49% | 48% | 48% | 47% | 47% | 74% | 0.05 | 0.15 | 57% | 42% | 12% |
| down | 0.25 ATR past trigger | 735 | 39% | 284 | 45% | 46% | 47% | 46% | 49% | 4% | 0.17 | 0.57 | 58% | 43% | 32% |
| down | 0.50 ATR past trigger | 735 | 20% | 144 | 53% | 49% | 46% | 48% | 47% | 0% | 0.23 | 0.62 | 58% | 42% | 33% |
| down | 0.75 ATR past trigger | 735 | 9% | 67 | 45% | 53% | 60% | 51% | 51% | 0% | 0.30 | 1.02 | 63% | 37% | 43% |
| down | 1.00 ATR past trigger | 735 | 5% | 35 | 60% | 46% | 47% | 53% | 60% | 0% | 0.27 | 0.99 | 66% | 46% | 37% |
| down | Card T1 | 657 | 21% | 136 | 43% | 50% | 49% | 49% | 57% | 1% | 0.24 | 0.75 | 57% | 43% | 38% |
| down | Card T2 | 468 | 5% | 24 | 50% | 54% | 73% | 50% | 50% | 0% | 0.30 | 1.29 | 75% | 33% | 58% |
| down | Card T3 | 231 | 3% | 6 | 50% | 67% | 67% | 40% | 67% | 0% | 0.51 | 1.77 | 67% | 67% | 50% |

### QQQ
| Side | Level | Days ahead of the open | Touched | Touches | Beyond +5 | +15 | +30 | +60 | At the close | Back at trigger within 5 min | Median further run (ATR) | (R) | 5 min 2-2 follows | 15 min 2-2 follows | Real run |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| up | Trigger | 686 | 63% | 430 | 52% | 55% | 53% | 54% | 53% | 67% | 0.04 | 0.11 | 59% | 42% | 13% |
| up | 0.25 ATR past trigger | 733 | 33% | 244 | 51% | 52% | 56% | 59% | 57% | 3% | 0.19 | 0.52 | 64% | 47% | 34% |
| up | 0.50 ATR past trigger | 733 | 15% | 111 | 55% | 58% | 57% | 52% | 60% | 0% | 0.18 | 0.53 | 55% | 38% | 27% |
| up | 0.75 ATR past trigger | 733 | 5% | 38 | 58% | 43% | 54% | 74% | 61% | 0% | 0.19 | 0.37 | 71% | 61% | 29% |
| up | 1.00 ATR past trigger | 733 | 2% | 13 | 58% | 58% | 82% | 56% | 46% | 0% | 0.23 | 0.65 | 54% | 54% | 38% |
| up | Card T1 | 551 | 16% | 90 | 49% | 46% | 56% | 59% | 60% | 0% | 0.18 | 0.56 | 52% | 46% | 29% |
| up | Card T2 | 286 | 3% | 8 | 75% | 62% | 38% | 67% | 38% | 0% | 0.18 | 0.63 | 50% | 50% | 25% |
| up | Card T3 | 86 | 1% | 1 | 100% | 100% | 100% | 100% | 0% | 0% | 0.42 | 0.49 | 100% | 100% | 100% |
| down | Trigger | 716 | 58% | 417 | 47% | 45% | 45% | 46% | 47% | 73% | 0.05 | 0.12 | 54% | 36% | 11% |
| down | 0.25 ATR past trigger | 732 | 34% | 250 | 47% | 51% | 46% | 53% | 49% | 3% | 0.22 | 0.57 | 55% | 37% | 35% |
| down | 0.50 ATR past trigger | 732 | 19% | 142 | 58% | 46% | 50% | 53% | 49% | 1% | 0.32 | 0.80 | 54% | 42% | 41% |
| down | 0.75 ATR past trigger | 732 | 11% | 84 | 49% | 49% | 54% | 54% | 54% | 0% | 0.34 | 0.83 | 61% | 50% | 46% |
| down | 1.00 ATR past trigger | 732 | 7% | 54 | 42% | 46% | 46% | 51% | 52% | 0% | 0.28 | 0.56 | 54% | 44% | 35% |
| down | Card T1 | 675 | 18% | 120 | 55% | 56% | 50% | 51% | 48% | 0% | 0.32 | 0.93 | 57% | 44% | 46% |
| down | Card T2 | 483 | 8% | 40 | 48% | 42% | 39% | 54% | 52% | 0% | 0.26 | 0.57 | 50% | 48% | 32% |
| down | Card T3 | 247 | 2% | 6 | 20% | 60% | 60% | 80% | 17% | 0% | 0.32 | 0.66 | 50% | 50% | 33% |

### SPY
| Side | Level | Days ahead of the open | Touched | Touches | Beyond +5 | +15 | +30 | +60 | At the close | Back at trigger within 5 min | Median further run (ATR) | (R) | 5 min 2-2 follows | 15 min 2-2 follows | Real run |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| up | Trigger | 688 | 65% | 450 | 51% | 53% | 51% | 53% | 53% | 73% | 0.03 | 0.09 | 58% | 43% | 11% |
| up | 0.25 ATR past trigger | 730 | 35% | 258 | 47% | 50% | 57% | 56% | 56% | 2% | 0.16 | 0.46 | 56% | 40% | 30% |
| up | 0.50 ATR past trigger | 730 | 15% | 112 | 50% | 47% | 47% | 55% | 49% | 0% | 0.18 | 0.37 | 50% | 38% | 24% |
| up | 0.75 ATR past trigger | 730 | 5% | 40 | 54% | 46% | 56% | 56% | 50% | 0% | 0.20 | 0.44 | 40% | 35% | 30% |
| up | 1.00 ATR past trigger | 730 | 2% | 16 | 60% | 50% | 69% | 58% | 38% | 0% | 0.22 | 0.37 | 44% | 50% | 44% |
| up | Card T1 | 499 | 19% | 96 | 47% | 48% | 55% | 51% | 54% | 0% | 0.14 | 0.37 | 57% | 35% | 25% |
| up | Card T2 | 251 | 4% | 10 | 33% | 57% | 83% | 100% | 40% | 0% | 0.14 | 0.24 | 40% | 30% | 20% |
| up | Card T3 | 64 | 0% | 0 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| down | Trigger | 710 | 57% | 402 | 48% | 55% | 51% | 48% | 48% | 70% | 0.04 | 0.12 | 53% | 41% | 13% |
| down | 0.25 ATR past trigger | 727 | 35% | 251 | 46% | 47% | 51% | 51% | 47% | 4% | 0.21 | 0.49 | 55% | 38% | 37% |
| down | 0.50 ATR past trigger | 728 | 20% | 143 | 51% | 42% | 43% | 46% | 47% | 1% | 0.27 | 0.68 | 56% | 44% | 34% |
| down | 0.75 ATR past trigger | 728 | 11% | 82 | 51% | 52% | 46% | 47% | 44% | 0% | 0.29 | 0.66 | 45% | 45% | 35% |
| down | 1.00 ATR past trigger | 728 | 6% | 46 | 49% | 51% | 69% | 62% | 50% | 0% | 0.38 | 0.91 | 61% | 61% | 57% |
| down | Card T1 | 664 | 18% | 120 | 54% | 50% | 51% | 56% | 52% | 0% | 0.33 | 0.93 | 52% | 47% | 42% |
| down | Card T2 | 474 | 7% | 33 | 27% | 32% | 45% | 50% | 45% | 0% | 0.19 | 0.42 | 48% | 48% | 36% |
| down | Card T3 | 203 | 4% | 9 | 56% | 33% | 43% | 43% | 33% | 0% | 0.25 | 0.85 | 56% | 44% | 33% |

### All three tickers
| Side | Level | Days ahead of the open | Touched | Touches | Beyond +5 | +15 | +30 | +60 | At the close | Back at trigger within 5 min | Median further run (ATR) | (R) | 5 min 2-2 follows | 15 min 2-2 follows | Real run |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| up | Trigger | 2068 | 63% | 1306 | 51% | 52% | 51% | 53% | 52% | 70% | 0.04 | 0.11 | 58% | 44% | 12% |
| up | 0.25 ATR past trigger | 2197 | 35% | 766 | 49% | 51% | 54% | 57% | 54% | 3% | 0.17 | 0.49 | 58% | 43% | 32% |
| up | 0.50 ATR past trigger | 2197 | 16% | 346 | 55% | 53% | 54% | 53% | 56% | 0% | 0.18 | 0.48 | 55% | 40% | 29% |
| up | 0.75 ATR past trigger | 2197 | 6% | 134 | 52% | 43% | 52% | 63% | 54% | 0% | 0.22 | 0.52 | 56% | 44% | 32% |
| up | 1.00 ATR past trigger | 2197 | 3% | 59 | 54% | 46% | 70% | 50% | 39% | 0% | 0.20 | 0.44 | 51% | 46% | 36% |
| up | Card T1 | 1667 | 18% | 302 | 51% | 48% | 52% | 53% | 56% | 1% | 0.18 | 0.48 | 52% | 40% | 28% |
| up | Card T2 | 924 | 4% | 38 | 51% | 51% | 56% | 61% | 50% | 0% | 0.18 | 0.50 | 42% | 37% | 24% |
| up | Card T3 | 298 | 1% | 3 | 33% | 33% | 100% | 100% | 0% | 0% | 0.28 | 0.49 | 67% | 33% | 67% |
| down | Trigger | 2137 | 60% | 1286 | 48% | 49% | 48% | 47% | 48% | 72% | 0.05 | 0.13 | 55% | 40% | 12% |
| down | 0.25 ATR past trigger | 2194 | 36% | 785 | 46% | 48% | 48% | 50% | 48% | 3% | 0.20 | 0.53 | 56% | 39% | 34% |
| down | 0.50 ATR past trigger | 2195 | 20% | 429 | 54% | 45% | 46% | 49% | 48% | 0% | 0.27 | 0.71 | 56% | 43% | 36% |
| down | 0.75 ATR past trigger | 2195 | 11% | 233 | 48% | 51% | 53% | 51% | 49% | 0% | 0.31 | 0.79 | 56% | 45% | 42% |
| down | 1.00 ATR past trigger | 2195 | 6% | 135 | 49% | 48% | 54% | 55% | 53% | 0% | 0.30 | 0.82 | 59% | 50% | 43% |
| down | Card T1 | 1996 | 19% | 376 | 50% | 52% | 50% | 52% | 53% | 0% | 0.29 | 0.89 | 56% | 45% | 42% |
| down | Card T2 | 1425 | 7% | 97 | 41% | 42% | 49% | 52% | 49% | 0% | 0.27 | 0.91 | 56% | 44% | 40% |
| down | Card T3 | 681 | 3% | 21 | 45% | 50% | 56% | 53% | 38% | 0% | 0.39 | 0.93 | 57% | 52% | 38% |

## Part 1: entries, measured from the entry

| Ticker | Side | Entry | Entries | Median minute | Real run | Median further run (ATR) | Reaches the next card target | Touch entry, same side-days | Real run less the touch |
|---|---|---|---|---|---|---|---|---|---|
| IWM | up | touch | 426 | 13 | 12% | 0.05 | 6% |  |  |
| IWM | up | confirmed close | 187 | 10 | 23% | 0.09 | 13% | 18% | +5.3 pts (z 2.3) |
| IWM | up | 5 minute 2-2 | 307 | 60 | 30% | 0.12 | 23% | 16% | +14.3 pts (z 4.6) |
| IWM | up | 15 minute 2-2 | 253 | 105 | 32% | 0.16 | 31% | 17% | +15.8 pts (z 4.3) |
| IWM | down | touch | 467 | 10 | 12% | 0.05 | 6% |  |  |
| IWM | down | confirmed close | 221 | 15 | 25% | 0.09 | 16% | 17% | +8.6 pts (z 3.1) |
| IWM | down | 5 minute 2-2 | 337 | 50 | 36% | 0.15 | 28% | 17% | +19.0 pts (z 6.1) |
| IWM | down | 15 minute 2-2 | 267 | 90 | 39% | 0.16 | 32% | 17% | +22.1 pts (z 5.9) |
| IWM | both | touch | 893 | 12 | 12% | 0.05 | 6% |  |  |
| IWM | both | confirmed close | 408 | 15 | 24% | 0.09 | 15% | 17% | +7.1 pts (z 3.8) |
| IWM | both | 5 minute 2-2 | 644 | 55 | 33% | 0.13 | 25% | 16% | +16.8 pts (z 7.6) |
| IWM | both | 15 minute 2-2 | 520 | 90 | 36% | 0.16 | 32% | 17% | +19.0 pts (z 7.2) |
| QQQ | up | touch | 430 | 18 | 13% | 0.04 | 7% |  |  |
| QQQ | up | confirmed close | 173 | 15 | 26% | 0.10 | 18% | 22% | +4.0 pts (z 1.6) |
| QQQ | up | 5 minute 2-2 | 326 | 70 | 27% | 0.11 | 19% | 17% | +10.4 pts (z 3.7) |
| QQQ | up | 15 minute 2-2 | 271 | 105 | 31% | 0.14 | 25% | 19% | +11.4 pts (z 3.2) |
| QQQ | down | touch | 417 | 18 | 11% | 0.05 | 7% |  |  |
| QQQ | down | confirmed close | 216 | 15 | 23% | 0.08 | 19% | 13% | +9.3 pts (z 3.9) |
| QQQ | down | 5 minute 2-2 | 295 | 70 | 35% | 0.14 | 31% | 15% | +20.3 pts (z 6.4) |
| QQQ | down | 15 minute 2-2 | 238 | 112 | 39% | 0.18 | 33% | 16% | +23.1 pts (z 6.0) |
| QQQ | both | touch | 847 | 18 | 12% | 0.05 | 7% |  |  |
| QQQ | both | confirmed close | 389 | 15 | 24% | 0.08 | 19% | 17% | +6.9 pts (z 4.0) |
| QQQ | both | 5 minute 2-2 | 621 | 70 | 31% | 0.12 | 25% | 16% | +15.1 pts (z 7.1) |
| QQQ | both | 15 minute 2-2 | 509 | 105 | 34% | 0.15 | 29% | 17% | +16.9 pts (z 6.4) |
| SPY | up | touch | 450 | 30 | 11% | 0.03 | 7% |  |  |
| SPY | up | confirmed close | 159 | 15 | 25% | 0.07 | 16% | 15% | +9.4 pts (z 3.4) |
| SPY | up | 5 minute 2-2 | 349 | 75 | 27% | 0.09 | 22% | 14% | +13.2 pts (z 5.5) |
| SPY | up | 15 minute 2-2 | 279 | 105 | 32% | 0.14 | 26% | 16% | +15.8 pts (z 4.9) |
| SPY | down | touch | 402 | 30 | 13% | 0.04 | 8% |  |  |
| SPY | down | confirmed close | 183 | 20 | 26% | 0.08 | 21% | 16% | +9.8 pts (z 3.6) |
| SPY | down | 5 minute 2-2 | 295 | 85 | 38% | 0.14 | 29% | 16% | +21.4 pts (z 7.1) |
| SPY | down | 15 minute 2-2 | 225 | 120 | 44% | 0.21 | 35% | 20% | +24.4 pts (z 6.2) |
| SPY | both | touch | 852 | 30 | 12% | 0.04 | 8% |  |  |
| SPY | both | confirmed close | 342 | 20 | 25% | 0.07 | 19% | 16% | +9.6 pts (z 5.0) |
| SPY | both | 5 minute 2-2 | 644 | 80 | 32% | 0.11 | 26% | 15% | +16.9 pts (z 8.9) |
| SPY | both | 15 minute 2-2 | 504 | 120 | 37% | 0.16 | 31% | 17% | +19.6 pts (z 7.8) |
| all | up | touch | 1306 | 19 | 12% | 0.04 | 7% |  |  |
| all | up | confirmed close | 519 | 15 | 24% | 0.08 | 16% | 18% | +6.2 pts (z 4.2) |
| all | up | 5 minute 2-2 | 982 | 65 | 28% | 0.11 | 21% | 15% | +12.6 pts (z 7.9) |
| all | up | 15 minute 2-2 | 803 | 105 | 32% | 0.14 | 28% | 17% | +14.3 pts (z 7.2) |
| all | down | touch | 1286 | 18 | 12% | 0.05 | 7% |  |  |
| all | down | confirmed close | 620 | 15 | 25% | 0.09 | 19% | 15% | +9.2 pts (z 6.1) |
| all | down | 5 minute 2-2 | 927 | 70 | 36% | 0.14 | 29% | 16% | +20.2 pts (z 11.3) |
| all | down | 15 minute 2-2 | 730 | 105 | 40% | 0.18 | 34% | 17% | +23.2 pts (z 10.4) |
| all | both | touch | 2592 | 19 | 12% | 0.04 | 7% |  |  |
| all | both | confirmed close | 1139 | 15 | 25% | 0.08 | 17% | 17% | +7.8 pts (z 7.4) |
| all | both | 5 minute 2-2 | 1909 | 65 | 32% | 0.12 | 26% | 16% | +16.3 pts (z 13.6) |
| all | both | 15 minute 2-2 | 1533 | 105 | 36% | 0.16 | 31% | 17% | +18.5 pts (z 12.4) |

## Part 2: exits on production's trades, in R

| Ticker | Exit | Trades | R per trade | R per day | Trades above zero | Mean worst move (R) | R per day less the ratchet |
|---|---|---|---|---|---|---|---|
| IWM | Ratchet (baseline) | 408 | +0.035 | +0.020 | 38% | -0.61 |  |
| IWM | Out at T1 | 408 | -0.022 | -0.012 | 51% | -0.61 | -0.032 (z -2.0) |
| IWM | Out at Q1 | 408 | -0.003 | -0.002 | 66% | -0.49 | -0.021 (z -0.9) |
| IWM | Half Q1, rest Q2 | 408 | -0.023 | -0.013 | 52% | -0.64 | -0.032 (z -1.7) |
| IWM | Trail to the last broken level | 408 | -0.025 | -0.014 | 32% | -0.49 | -0.033 (z -1.7) |
| IWM | Hold while 2s | 408 | -0.000 | -0.000 | 44% | -0.29 | -0.020 (z -0.7) |
| QQQ | Ratchet (baseline) | 389 | +0.105 | +0.056 | 40% | -0.61 |  |
| QQQ | Out at T1 | 389 | +0.045 | +0.024 | 50% | -0.61 | -0.032 (z -2.0) |
| QQQ | Out at Q1 | 389 | +0.002 | +0.001 | 64% | -0.51 | -0.055 (z -2.1) |
| QQQ | Half Q1, rest Q2 | 389 | +0.023 | +0.012 | 53% | -0.63 | -0.044 (z -2.1) |
| QQQ | Trail to the last broken level | 389 | +0.027 | +0.015 | 37% | -0.51 | -0.041 (z -1.9) |
| QQQ | Hold while 2s | 389 | +0.019 | +0.010 | 41% | -0.29 | -0.046 (z -1.5) |
| SPY | Ratchet (baseline) | 342 | +0.089 | +0.042 | 40% | -0.61 |  |
| SPY | Out at T1 | 342 | +0.069 | +0.032 | 54% | -0.61 | -0.010 (z -0.6) |
| SPY | Out at Q1 | 342 | +0.028 | +0.013 | 67% | -0.50 | -0.029 (z -1.2) |
| SPY | Half Q1, rest Q2 | 342 | +0.049 | +0.023 | 57% | -0.62 | -0.019 (z -1.0) |
| SPY | Trail to the last broken level | 342 | +0.065 | +0.030 | 42% | -0.51 | -0.011 (z -0.6) |
| SPY | Hold while 2s | 342 | +0.046 | +0.022 | 45% | -0.26 | -0.020 (z -0.7) |
| all | Ratchet (baseline) | 1139 | +0.075 | +0.117 | 40% | -0.61 |  |
| all | Out at T1 | 1139 | +0.028 | +0.044 | 52% | -0.61 | -0.073 (z -2.1) |
| all | Out at Q1 | 1139 | +0.008 | +0.013 | 66% | -0.50 | -0.104 (z -2.0) |
| all | Half Q1, rest Q2 | 1139 | +0.014 | +0.022 | 54% | -0.63 | -0.095 (z -2.2) |
| all | Trail to the last broken level | 1139 | +0.020 | +0.031 | 37% | -0.50 | -0.086 (z -2.1) |
| all | Hold while 2s | 1139 | +0.020 | +0.031 | 43% | -0.28 | -0.086 (z -1.4) |

Reached before the first stop, of all trades (quarter marks are the ones beyond the fill):

| Ticker | Trades | 1st quarter mark | 2nd | 3rd | 4th | Card T1 | T2 | T3 | Real run from the entry |
|---|---|---|---|---|---|---|---|---|---|
| IWM | 408 | 65% | 33% | 16% | 9% | 34% | 6% | 1% | 24% |
| QQQ | 389 | 62% | 35% | 20% | 11% | 33% | 7% | 1% | 24% |
| SPY | 342 | 66% | 37% | 19% | 11% | 37% | 8% | 2% | 25% |
| all | 1139 | 64% | 35% | 18% | 10% | 35% | 7% | 1% | 25% |

## Part 3: filters on production's trades

| Ticker | Filter | True | False | Real run when true | when false | Better side | Better less worse, real run | R per trade when true | when false | Better less worse, R per trade | R per day change from dropping the worse side |
|---|---|---|---|---|---|---|---|---|---|---|---|
| IWM | Volume, first 5 minutes | 195 | 213 | 28% | 21% | dropped | -7.5 pts (z -1.8) | +0.043 | +0.028 | -0.015 (z -0.1) | -0.011 (z -0.5) |
| IWM | Volume, first 15 minutes | 93 | 113 | 19% | 19% | kept | -0.1 pts (z -0.0) | +0.121 | +0.024 | +0.097 (z +0.7) | -0.004 (z -0.2) |
| IWM | 5 minute EMAs | 350 | 58 | 24% | 28% | kept | -3.9 pts (z -0.6) | +0.021 | +0.122 | -0.101 (z -0.5) | -0.010 (z -0.7) |
| IWM | Daily EMAs | 149 | 259 | 24% | 24% | kept | -0.2 pts (z -0.0) | +0.037 | +0.034 | +0.003 (z +0.0) | -0.012 (z -0.5) |
| IWM | Stronger than SPY | 374 | 34 | 24% | 26% | kept | -2.4 pts (z -0.3) | +0.002 | +0.404 | -0.402 (z -1.5) | -0.019 (z -1.5) |
| IWM | With the prior day | 351 | 57 | 25% | 23% | dropped | -1.7 pts (z -0.3) | +0.033 | +0.050 | +0.017 (z +0.1) | -0.016 (z -0.6) |
| IWM | FTFC | 147 | 261 | 18% | 28% | dropped | +10.3 pts (z +2.4) | -0.165 | +0.148 | +0.313 (z +2.8) | +0.033 (z +2.0) |
| QQQ | Volume, first 5 minutes | 197 | 192 | 29% | 19% | kept | +9.7 pts (z +2.2) | +0.166 | +0.043 | +0.123 (z +1.0) | -0.011 (z -0.5) |
| QQQ | Volume, first 15 minutes | 98 | 121 | 20% | 20% | kept | +0.6 pts (z +0.1) | -0.018 | +0.006 | -0.023 (z -0.2) | -0.001 (z -0.1) |
| QQQ | 5 minute EMAs | 348 | 41 | 24% | 22% | kept | +2.5 pts (z +0.4) | +0.085 | +0.280 | -0.195 (z -0.9) | -0.016 (z -1.4) |
| QQQ | Daily EMAs | 144 | 245 | 26% | 23% | dropped | -3.5 pts (z -0.8) | +0.089 | +0.115 | +0.026 (z +0.2) | -0.017 (z -0.9) |
| QQQ | Stronger than SPY | 349 | 40 | 23% | 30% | kept | -6.5 pts (z -0.8) | +0.122 | -0.043 | +0.165 (z +0.8) | +0.002 (z +0.2) |
| QQQ | With the prior day | 351 | 38 | 25% | 21% | kept | +3.4 pts (z +0.5) | +0.079 | +0.344 | -0.265 (z -1.3) | -0.018 (z -1.8) |
| QQQ | FTFC | 151 | 238 | 21% | 26% | kept | -5.9 pts (z -1.4) | +0.057 | +0.136 | -0.079 (z -0.6) | -0.044 (z -1.8) |
| SPY | Volume, first 5 minutes | 189 | 153 | 28% | 23% | kept | +4.6 pts (z +1.0) | +0.016 | +0.180 | -0.164 (z -1.2) | -0.038 (z -1.6) |
| SPY | Volume, first 15 minutes | 106 | 114 | 25% | 25% | kept | +0.0 pts (z +0.0) | -0.097 | +0.091 | -0.188 (z -1.4) | -0.014 (z -0.8) |
| SPY | 5 minute EMAs | 305 | 37 | 26% | 19% | kept | +7.3 pts (z +1.0) | +0.084 | +0.135 | -0.051 (z -0.2) | -0.007 (z -0.6) |
| SPY | Daily EMAs | 121 | 221 | 17% | 30% | kept | -13.8 pts (z -3.0) | -0.047 | +0.164 | -0.211 (z -1.6) | -0.050 (z -1.9) |
| SPY | With the prior day | 310 | 32 | 27% | 12% | kept | +14.3 pts (z +2.2) | +0.098 | +0.006 | +0.092 (z +0.4) | -0.000 (z -0.0) |
| SPY | FTFC | 118 | 223 | 18% | 30% | kept | -11.8 pts (z -2.5) | +0.033 | +0.124 | -0.091 (z -0.7) | -0.038 (z -1.5) |
| all | Volume, first 5 minutes | 581 | 558 | 28% | 21% | kept | +7.4 pts (z +2.9) | +0.076 | +0.075 | +0.001 (z +0.0) | -0.057 (z -1.2) |
| all | Volume, first 15 minutes | 297 | 348 | 22% | 22% | kept | +0.3 pts (z +0.1) | -0.003 | +0.039 | -0.042 (z -0.5) | -0.019 (z -0.5) |
| all | 5 minute EMAs | 1003 | 136 | 25% | 24% | kept | +1.2 pts (z +0.3) | +0.062 | +0.173 | -0.111 (z -0.9) | -0.032 (z -1.3) |
| all | Daily EMAs | 414 | 725 | 23% | 26% | kept | -2.9 pts (z -1.1) | +0.031 | +0.101 | -0.070 (z -1.0) | -0.100 (z -1.8) |
| all | Stronger than SPY | 723 | 74 | 24% | 28% | kept | -4.6 pts (z -0.8) | +0.060 | +0.162 | -0.102 (z -0.6) | -0.016 (z -1.0) |
| all | With the prior day | 1012 | 127 | 25% | 20% | kept | +5.5 pts (z +1.5) | +0.069 | +0.127 | -0.058 (z -0.5) | -0.022 (z -1.1) |
| all | FTFC | 416 | 722 | 19% | 28% | kept | -9.2 pts (z -3.6) | -0.028 | +0.137 | -0.165 (z -2.2) | -0.134 (z -2.6) |
