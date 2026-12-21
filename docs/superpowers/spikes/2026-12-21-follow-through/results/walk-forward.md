# Follow-through: walking forward by year

Each year uses only the years before it.

## Exits: the exit with the highest R per day in all earlier years, used that year

| Ticker | Year | Exit picked from earlier years | Trades | Its R per day | Ratchet R per day | Difference |
|---|---|---|---|---|---|---|
| IWM | 2019 | Out at Q1 | 78 | +0.003 | +0.026 | -0.022 |
| IWM | 2020 | Trail to the last broken level | 101 | -0.032 | -0.005 | -0.027 |
| IWM | 2021 | Out at Q1 | 143 | +0.021 | -0.014 | +0.035 |
| IWM | 2022 | Half Q1, rest Q2 | 155 | +0.004 | -0.057 | +0.061 |
| IWM | 2023 | Half Q1, rest Q2 | 136 | -0.001 | -0.017 | +0.016 |
| IWM | 2024 | Out at Q1 | 141 | +0.004 | -0.007 | +0.012 |
| IWM | 2025 | Out at Q1 | 144 | -0.002 | +0.032 | -0.034 |
| IWM | 2026 | Out at Q1 | 123 | -0.007 | +0.036 | -0.042 |
| QQQ | 2019 | Ratchet (baseline) | 138 | +0.039 | +0.039 | +0.000 |
| QQQ | 2020 | Ratchet (baseline) | 136 | -0.016 | -0.016 | +0.000 |
| QQQ | 2021 | Ratchet (baseline) | 135 | +0.047 | +0.047 | +0.000 |
| QQQ | 2022 | Ratchet (baseline) | 155 | +0.085 | +0.085 | +0.000 |
| QQQ | 2023 | Ratchet (baseline) | 134 | +0.050 | +0.050 | +0.000 |
| QQQ | 2024 | Ratchet (baseline) | 126 | +0.063 | +0.063 | +0.000 |
| QQQ | 2025 | Ratchet (baseline) | 138 | +0.054 | +0.054 | +0.000 |
| QQQ | 2026 | Ratchet (baseline) | 125 | +0.050 | +0.050 | +0.000 |
| SPY | 2019 | Ratchet (baseline) | 125 | -0.012 | -0.012 | +0.000 |
| SPY | 2020 | Ratchet (baseline) | 89 | +0.080 | +0.080 | +0.000 |
| SPY | 2021 | Ratchet (baseline) | 110 | +0.020 | +0.020 | +0.000 |
| SPY | 2022 | Ratchet (baseline) | 134 | +0.098 | +0.098 | +0.000 |
| SPY | 2023 | Ratchet (baseline) | 123 | +0.096 | +0.096 | +0.000 |
| SPY | 2024 | Ratchet (baseline) | 101 | +0.049 | +0.049 | +0.000 |
| SPY | 2025 | Ratchet (baseline) | 112 | +0.023 | +0.023 | +0.000 |
| SPY | 2026 | Ratchet (baseline) | 129 | +0.054 | +0.054 | +0.000 |
| all | 2019 | Ratchet (baseline) | 341 | +0.051 | +0.051 | +0.000 |
| all | 2020 | Ratchet (baseline) | 326 | +0.040 | +0.040 | +0.000 |
| all | 2021 | Ratchet (baseline) | 388 | +0.046 | +0.046 | +0.000 |
| all | 2022 | Ratchet (baseline) | 444 | +0.116 | +0.116 | +0.000 |
| all | 2023 | Ratchet (baseline) | 393 | +0.127 | +0.127 | +0.000 |
| all | 2024 | Ratchet (baseline) | 368 | +0.104 | +0.104 | +0.000 |
| all | 2025 | Ratchet (baseline) | 394 | +0.108 | +0.108 | +0.000 |
| all | 2026 | Ratchet (baseline) | 377 | +0.140 | +0.140 | +0.000 |

Over 2019 to 2026 together:

| Ticker | Dates | R per day less the ratchet | z | Years ahead of the ratchet |
|---|---|---|---|---|
| IWM | 1909 | -0.000 | -0.00 | 4 of 8 |
| QQQ | 1913 | +0.000 | n/a | 0 of 8 |
| SPY | 1826 | +0.000 | n/a | 0 of 8 |
| all | 1986 | +0.000 | n/a | 0 of 8 |

## Levels by year: the rate a card would have printed, and what happened

"Printed" is the rate over all earlier years (from 2017). All three tickers, both sides.

### Touched from the open, of days the level was ahead of the open (printed / actual, %)

| Level | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 | Mean gap | Largest gap |
|---|---|---|---|---|---|---|---|---|---|---|
| Trigger | 71 / 63 | 68 / 66 | 67 / 69 | 67 / 70 | 68 / 66 | 68 / 60 | 67 / 64 | 66 / 60 | 4.0 pts | 7.9 pts |
| 0.25 ATR past trigger | 42 / 35 | 39 / 36 | 38 / 41 | 39 / 42 | 40 / 40 | 40 / 37 | 39 / 35 | 39 / 34 | 3.3 pts | 6.3 pts |
| 0.50 ATR past trigger | 22 / 19 | 21 / 19 | 20 / 23 | 21 / 22 | 21 / 20 | 21 / 18 | 20 / 19 | 20 / 16 | 2.2 pts | 3.9 pts |
| 0.75 ATR past trigger | 12 / 10 | 11 / 10 | 11 / 12 | 11 / 9 | 11 / 9 | 10 / 9 | 10 / 8 | 10 / 8 | 1.5 pts | 2.5 pts |
| 1.00 ATR past trigger | 7 / 5 | 6 / 4 | 6 / 5 | 6 / 4 | 5 / 3 | 5 / 4 | 5 / 4 | 5 / 5 | 1.3 pts | 2.1 pts |
| Card T1 | 23 / 19 | 21 / 19 | 21 / 23 | 21 / 21 | 21 / 20 | 21 / 18 | 21 / 19 | 20 / 19 | 2.0 pts | 3.4 pts |
| Card T2 | 7 / 5 | 6 / 5 | 6 / 8 | 6 / 5 | 6 / 4 | 6 / 6 | 6 / 5 | 6 / 6 | 1.1 pts | 2.1 pts |
| Card T3 | 2 / 3 | 2 / 2 | 2 / 2 | 2 / 2 | 2 / 1 | 2 / 2 | 2 / 3 | 2 / 2 | 0.4 pts | 0.9 pts |

### Real run, of touches (printed / actual, %)

| Level | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 | Mean gap | Largest gap |
|---|---|---|---|---|---|---|---|---|---|---|
| Trigger | 12 / 16 | 13 / 12 | 13 / 16 | 14 / 13 | 13 / 12 | 13 / 14 | 13 / 11 | 13 / 11 | 1.9 pts | 4.3 pts |
| 0.25 ATR past trigger | 32 / 34 | 33 / 32 | 33 / 38 | 34 / 33 | 34 / 34 | 34 / 34 | 34 / 31 | 33 / 34 | 1.4 pts | 4.9 pts |
| 0.50 ATR past trigger | 39 / 35 | 38 / 34 | 37 / 35 | 36 / 29 | 35 / 31 | 34 / 36 | 35 / 28 | 34 / 34 | 3.6 pts | 7.3 pts |
| 0.75 ATR past trigger | 40 / 38 | 39 / 29 | 37 / 24 | 34 / 33 | 34 / 28 | 33 / 36 | 33 / 34 | 33 / 45 | 5.7 pts | 12.9 pts |
| 1.00 ATR past trigger | 46 / 42 | 45 / 40 | 44 / 29 | 41 / 25 | 39 / 29 | 38 / 45 | 39 / 40 | 39 / 38 | 7.2 pts | 15.6 pts |
| Card T1 | 39 / 38 | 39 / 37 | 38 / 38 | 38 / 35 | 38 / 37 | 38 / 34 | 37 / 35 | 37 / 39 | 1.6 pts | 3.3 pts |
| Card T2 | 37 / 35 | 36 / 38 | 37 / 31 | 35 / 40 | 36 / 30 | 36 / 37 | 36 / 37 | 36 / 33 | 3.4 pts | 5.9 pts |
| Card T3 | 59 / 27 | 46 / 60 | 50 / 62 | 52 / 20 | 49 / 0 | 45 / 29 | 44 / 50 | 44 / 43 | 20.5 pts | 49.0 pts |

### The same per ticker: mean gap between printed and actual, 2019 to 2026 (points)

| Level | Touched: IWM | QQQ | SPY | Real run: IWM | QQQ | SPY |
|---|---|---|---|---|---|---|
| Trigger | 5.9 | 4.7 | 4.0 | 2.8 | 2.1 | 2.2 |
| 0.25 ATR past trigger | 4.0 | 4.1 | 2.8 | 4.8 | 3.1 | 2.6 |
| 0.50 ATR past trigger | 2.5 | 2.3 | 2.1 | 5.1 | 5.5 | 5.3 |
| 0.75 ATR past trigger | 1.7 | 1.8 | 1.2 | 9.8 | 8.2 | 4.8 |
| 1.00 ATR past trigger | 1.7 | 1.5 | 0.7 | 9.9 | 10.8 | 10.9 |
| Card T1 | 2.7 | 2.0 | 2.4 | 4.8 | 1.9 | 3.7 |
| Card T2 | 2.4 | 1.6 | 1.1 | 8.1 | 11.3 | 10.1 |
| Card T3 | 0.9 | 0.9 | 1.1 | 38.6 | 7.4 | 32.7 |

## Production's trades by year: reached before the first stop (printed / actual, %)

| Reached | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 | Mean gap |
|---|---|---|---|---|---|---|---|---|---|
| 1st quarter mark beyond the fill | 64 / 64 | 64 / 59 | 63 / 65 | 63 / 64 | 63 / 69 | 64 / 68 | 65 / 62 | 64 / 64 | 2.5 pts |
| 2nd quarter mark | 35 / 38 | 36 / 31 | 35 / 38 | 35 / 36 | 36 / 34 | 35 / 36 | 35 / 34 | 35 / 36 | 1.9 pts |
| Card T1 | 38 / 35 | 37 / 32 | 36 / 36 | 36 / 30 | 35 / 34 | 34 / 36 | 35 / 32 | 34 / 36 | 2.6 pts |
| Card T2 | 8 / 6 | 7 / 8 | 8 / 8 | 8 / 4 | 7 / 4 | 6 / 7 | 7 / 5 | 6 / 8 | 1.8 pts |
| Real run from the entry | 26 / 32 | 28 / 21 | 26 / 29 | 27 / 25 | 26 / 24 | 26 / 24 | 26 / 23 | 25 / 27 | 3.2 pts |

## Entries by year (added after the holdout was read; a description, no test)

Real-run rate from the entry, then the share reaching the next card target before a close back through the trigger. All three tickers, both sides.

| Measure (%) | Entry | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Real run | touch | 12 | 12 | 16 | 12 | 16 | 13 | 12 | 14 | 11 | 11 |
| Real run | confirmed close | 28 | 25 | 32 | 21 | 29 | 25 | 24 | 24 | 23 | 27 |
| Real run | 5 minute 2-2 | 33 | 36 | 36 | 31 | 39 | 34 | 32 | 32 | 32 | 32 |
| Real run | 15 minute 2-2 | 36 | 44 | 36 | 37 | 38 | 37 | 35 | 38 | 35 | 35 |
| Next card target | touch | 8 | 7 | 9 | 6 | 10 | 6 | 7 | 7 | 6 | 7 |
| Next card target | confirmed close | 22 | 17 | 22 | 13 | 21 | 16 | 15 | 18 | 16 | 18 |
| Next card target | 5 minute 2-2 | 26 | 27 | 29 | 24 | 29 | 25 | 23 | 25 | 25 | 27 |
| Next card target | 15 minute 2-2 | 32 | 36 | 30 | 30 | 33 | 31 | 29 | 30 | 30 | 32 |
