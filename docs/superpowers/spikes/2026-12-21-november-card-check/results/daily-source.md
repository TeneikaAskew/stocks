# The study's cards against cards built on the official daily bars, 2025-07-01 to 2026-12-07

362 sessions, 2172 sides. Same command, same bars, same 09:25 cutoff; only the daily bars differ (derived from the last regular-session minute bar in the study, `market_data_daily` here).

| field | same to the cent | differs by more than 0.05 ATR | by more than 0.15 ATR | by more than 0.50 ATR |
|---|---|---|---|---|
| trigger | 89.7% | 140 | 68 | 19 |
| stop | 67.3% | 115 | 53 | 7 |
| T1 | 79.2% | 62 | 55 | 29 |

Prior close: differs by more than a cent on 72% of ticker-days; median gap 0.03, 95th percentile 0.13.

## Production's trades on each set of cards

| card | ticker | trades | R | hit1 | hit2 | hit3 |
|---|---|---|---|---|---|---|
| official | IWM | 203 | 26.91 | 79 | 14 | 2 |
| official | QQQ | 199 | 16.34 | 64 | 14 | 2 |
| official | SPY | 199 | 29.54 | 82 | 19 | 4 |
| official | all | 601 | 72.79 | 225 | 47 | 8 |
| study | IWM | 200 | 25.62 | 76 | 15 | 2 |
| study | QQQ | 192 | 20.72 | 62 | 12 | 2 |
| study | SPY | 182 | 18.04 | 72 | 16 | 4 |
| study | all | 574 | 64.39 | 210 | 43 | 8 |

Trades on both sets: 567; only on the study's cards: 7; only on the official-daily cards: 34; on both with a different R: 104.

study: T1 reached on 36.6% of 574 trades, R per trade +0.112.

official: T1 reached on 37.4% of 601 trades, R per trade +0.121.
