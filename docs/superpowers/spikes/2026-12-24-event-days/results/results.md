# Event days: results

Rules: `prereg.md`, committed with `events.csv` before this was run. Production's trades on SPY, QQQ and IWM, 2017 to 2026-12-07, both builds of the cards. No costs. Event days are scheduled FOMC decision days, CPI days and NFP days; other days are session dates with no row in the calendar. A difference is event days less other days, per session date. Fit 2017 to 2023, holdout 2024 to 2026.

**Results that hold on both builds:** 5 (FOMC day: big-range day), 10 (CPI day: big-range day), 20 (Any event: big-range day). **Pass Holm on both builds:** 5 (FOMC day: big-range day), 20 (Any event: big-range day).

## The 20 headline tests

Holds: on both builds the fit difference is at least 1.96 standard errors from zero, has the same sign on the two builds, and the holdout has that sign too. Holm at 5% over the 20 tests on the fit z, per build. Rates are in points, R in R.

| # | Comparison | Outcome | Study cards: fit difference | Study cards: holdout difference | Official-daily cards: fit difference | Official-daily cards: holdout difference | Holds on both | Passes Holm on both |
|---|---|---|---|---|---|---|---|---|
| 1 | FOMC day | T1 reached | +1.9 pts (z +0.33) | +18.6 pts (z +1.82) | -0.9 pts (z -0.17) | +13.6 pts (z +1.41) | no | no |
| 2 | FOMC day | Stopped out | +15.0 pts (z +2.33) | -4.6 pts (z -0.47) | +16.4 pts (z +2.76) | -1.9 pts (z -0.19) | no | no |
| 3 | FOMC day | R per trade | -0.226 (z -1.41) | +0.411 (z +1.15) | -0.305 (z -2.18) | +0.177 (z +0.58) | no | no |
| 4 | FOMC day | Quarter mark reached | +0.7 pts (z +0.11) | +13.1 pts (z +1.40) | -2.6 pts (z -0.45) | +12.3 pts (z +1.28) | no | no |
| 5 | FOMC day | Big-range day | +27.7 pts (z +4.43) | +24.1 pts (z +2.76) | +25.7 pts (z +4.15) | +24.3 pts (z +2.79) | **yes** | yes |
| 6 | CPI day | T1 reached | +11.2 pts (z +1.91) | +9.5 pts (z +0.96) | +9.8 pts (z +1.75) | +11.5 pts (z +1.12) | no | no |
| 7 | CPI day | Stopped out | -8.2 pts (z -1.51) | -13.6 pts (z -2.11) | -10.3 pts (z -1.97) | -15.6 pts (z -2.41) | no | no |
| 8 | CPI day | R per trade | -0.085 (z -0.82) | +0.067 (z +0.33) | -0.071 (z -0.72) | +0.098 (z +0.46) | no | no |
| 9 | CPI day | Quarter mark reached | +5.8 pts (z +1.05) | +14.0 pts (z +1.58) | +4.1 pts (z +0.77) | +15.8 pts (z +1.82) | no | no |
| 10 | CPI day | Big-range day | +12.5 pts (z +2.57) | +9.2 pts (z +1.26) | +11.9 pts (z +2.47) | +9.4 pts (z +1.29) | **yes** | no |
| 11 | NFP day | T1 reached | +7.4 pts (z +1.27) | -14.1 pts (z -2.00) | +4.7 pts (z +0.82) | -16.5 pts (z -2.38) | no | no |
| 12 | NFP day | Stopped out | -7.4 pts (z -1.31) | -10.9 pts (z -1.22) | -5.4 pts (z -0.97) | -7.1 pts (z -0.75) | no | no |
| 13 | NFP day | R per trade | +0.050 (z +0.40) | -0.055 (z -0.23) | +0.000 (z +0.00) | -0.095 (z -0.39) | no | no |
| 14 | NFP day | Quarter mark reached | -1.3 pts (z -0.21) | -8.8 pts (z -0.93) | -1.5 pts (z -0.26) | -10.7 pts (z -1.10) | no | no |
| 15 | NFP day | Big-range day | +4.0 pts (z +0.89) | +12.1 pts (z +1.60) | +4.4 pts (z +0.98) | +12.4 pts (z +1.63) | no | no |
| 16 | Any event | T1 reached | +6.4 pts (z +1.83) | +4.5 pts (z +0.79) | +4.2 pts (z +1.24) | +2.9 pts (z +0.52) | no | no |
| 17 | Any event | Stopped out | -0.6 pts (z -0.16) | -9.5 pts (z -1.85) | -0.6 pts (z -0.17) | -7.8 pts (z -1.48) | no | no |
| 18 | Any event | R per trade | -0.097 (z -1.24) | +0.141 (z +0.88) | -0.123 (z -1.68) | +0.066 (z +0.44) | no | no |
| 19 | Any event | Quarter mark reached | +1.0 pts (z +0.28) | +6.7 pts (z +1.20) | -0.4 pts (z -0.10) | +6.5 pts (z +1.13) | no | no |
| 20 | Any event | Big-range day | +13.2 pts (z +4.21) | +14.1 pts (z +3.00) | +12.6 pts (z +4.06) | +14.4 pts (z +3.05) | **yes** | yes |

## How many event days and event-day trades

| Build | Group | Fit: session dates | Fit: dates with a trade | Fit: trades | Holdout: session dates | Holdout: dates with a trade | Holdout: trades |
|---|---|---|---|---|---|---|---|
| Study cards | FOMC day | 55 | 46 | 87 | 23 | 20 | 36 |
| Study cards | CPI day | 80 | 62 | 111 | 34 | 22 | 44 |
| Study cards | NFP day | 82 | 60 | 98 | 34 | 23 | 45 |
| Study cards | Any event | 212 | 164 | 291 | 90 | 64 | 124 |
| Study cards | Other days | 1529 | 1184 | 2171 | 645 | 548 | 1014 |
| Official-daily cards | FOMC day | 55 | 49 | 96 | 23 | 21 | 38 |
| Official-daily cards | CPI day | 82 | 66 | 120 | 34 | 22 | 45 |
| Official-daily cards | NFP day | 82 | 63 | 105 | 34 | 23 | 44 |
| Official-daily cards | Any event | 214 | 174 | 315 | 90 | 65 | 126 |
| Official-daily cards | Other days | 1535 | 1222 | 2328 | 645 | 555 | 1057 |

Scheduled event dates with no session, study cards: 2017-04-14 CPI, 2020-04-10 CPI, 2020-11-12 CPI, 2021-04-02 NFP, 2021-04-13 CPI, 2023-04-07 NFP, 2026-04-03 NFP.

Scheduled event dates with no session, official-daily cards: 2017-04-14 CPI, 2020-04-10 CPI, 2021-04-02 NFP, 2023-04-07 NFP, 2026-04-03 NFP.

## The calendar

`events.csv`: 323 rows, 2017-01-06 to 2026-12-04. Sources and how it was built: `prereg.md`.

| Year | FOMC decision days (scheduled) | FOMC rows not scheduled | CPI days | NFP days |
|---|---|---|---|---|
| 2017 | 8 | 0 | 12 | 12 |
| 2018 | 8 | 0 | 12 | 12 |
| 2019 | 8 | 1 | 12 | 12 |
| 2020 | 7 | 6 | 12 | 12 |
| 2021 | 8 | 0 | 12 | 12 |
| 2022 | 8 | 0 | 12 | 12 |
| 2023 | 8 | 0 | 12 | 12 |
| 2024 | 8 | 0 | 12 | 12 |
| 2025 | 8 | 1 | 11 | 11 |
| 2026 | 7 | 0 | 11 | 12 |
| All | 78 | 8 | 118 | 119 |

Checks, rerun on every scoring: every date is inside 2017-01-01 to 2026-12-07; no date is listed twice for a kind; weekend rows: 2020-03-15 FOMC scheduled=no.

Scheduled days by weekday:

| Kind | Monday | Tuesday | Wednesday | Thursday | Friday |
|---|---|---|---|---|---|
| FOMC | 0 | 0 | 75 | 3 | 0 |
| CPI | 0 | 28 | 48 | 25 | 17 |
| NFP | 0 | 1 | 1 | 4 | 113 |

Rows not scheduled (in neither group of any test): 2019-10-11, 2020-03-03, 2020-03-15, 2020-03-19, 2020-03-23, 2020-03-31, 2020-08-27, 2025-08-22.
Dates with two scheduled kinds: 2017-03-15 (CPI and FOMC), 2017-06-14 (CPI and FOMC), 2017-12-13 (CPI and FOMC), 2019-12-11 (CPI and FOMC), 2020-06-10 (CPI and FOMC), 2024-06-12 (CPI and FOMC).

## Every outcome on event days against other days: study cards

Rows are trades (for the quarter mark, trades with the mark ahead of the fill) and, for the big-range day, ticker sessions; dates in brackets are session dates with at least one row. The two rate columns are plain per-row rates. The difference and its standard error are per session date, so they can differ a little from the gap between the two rates. Years: the sign of the difference in each year 2017 to 2026 (a dot is a year with no event-day row), then the number of positive years.

| # | Comparison | Outcome | Fit: event-day rows (dates) | Fit: event days | Fit: other days | Fit: difference per date | Fit: standard error | Holdout: event-day rows (dates) | Holdout: event days | Holdout: other days | Holdout: difference per date | Years 2017 to 2026 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | FOMC day | T1 reached | 87 (46) | 33.3% | 34.1% | +1.9 pts (z +0.33) | 5.7 pts | 36 (20) | 50.0% | 34.3% | +18.6 pts (z +1.82) | +--+--++++ (6 of 10) |
| 2 | FOMC day | Stopped out | 87 (46) | 56.3% | 39.5% | +15.0 pts (z +2.33) | 6.4 pts | 36 (20) | 30.6% | 34.9% | -4.6 pts (z -0.47) | -++-+++-+- (6 of 10) |
| 3 | FOMC day | R per trade | 87 (46) | -0.240 | +0.069 | -0.226 (z -1.41) | 0.160 | 36 (20) | +0.347 | +0.064 | +0.411 (z +1.15) | +--+---+-+ (4 of 10) |
| 4 | FOMC day | Quarter mark reached | 85 (46) | 64.7% | 64.0% | +0.7 pts (z +0.11) | 6.1 pts | 36 (20) | 77.8% | 63.0% | +13.1 pts (z +1.40) | +-++-+++++ (8 of 10) |
| 5 | FOMC day | Big-range day | 153 (55) | 58.2% | 28.2% | +27.7 pts (z +4.43) | 6.3 pts | 69 (23) | 52.2% | 28.0% | +24.1 pts (z +2.76) | +-+-++++++ (8 of 10) |
| 6 | CPI day | T1 reached | 111 (62) | 40.5% | 34.1% | +11.2 pts (z +1.91) | 5.9 pts | 44 (22) | 38.6% | 34.3% | +9.5 pts (z +0.96) | ++++++++++ (10 of 10) |
| 7 | CPI day | Stopped out | 111 (62) | 36.0% | 39.5% | -8.2 pts (z -1.51) | 5.4 pts | 44 (22) | 25.0% | 34.9% | -13.6 pts (z -2.11) | ------+--+ (2 of 10) |
| 8 | CPI day | R per trade | 111 (62) | -0.081 | +0.069 | -0.085 (z -0.82) | 0.104 | 44 (22) | +0.045 | +0.064 | +0.067 (z +0.33) | ++-+----+- (4 of 10) |
| 9 | CPI day | Quarter mark reached | 108 (62) | 63.9% | 64.0% | +5.8 pts (z +1.05) | 5.5 pts | 41 (22) | 75.6% | 63.0% | +14.0 pts (z +1.58) | ++++++-+++ (9 of 10) |
| 10 | CPI day | Big-range day | 229 (80) | 40.6% | 28.2% | +12.5 pts (z +2.57) | 4.9 pts | 100 (34) | 36.0% | 28.0% | +9.2 pts (z +1.26) | ++-+++++++ (9 of 10) |
| 11 | NFP day | T1 reached | 98 (60) | 40.8% | 34.1% | +7.4 pts (z +1.27) | 5.8 pts | 45 (23) | 22.2% | 34.3% | -14.1 pts (z -2.00) | -++++-++-- (6 of 10) |
| 12 | NFP day | Stopped out | 98 (60) | 33.7% | 39.5% | -7.4 pts (z -1.31) | 5.6 pts | 45 (23) | 24.4% | 34.9% | -10.9 pts (z -1.22) | +--+++---- (4 of 10) |
| 13 | NFP day | R per trade | 98 (60) | +0.117 | +0.069 | +0.050 (z +0.40) | 0.125 | 45 (23) | +0.077 | +0.064 | -0.055 (z -0.23) | -++-+-+--+ (5 of 10) |
| 14 | NFP day | Quarter mark reached | 95 (59) | 63.2% | 64.0% | -1.3 pts (z -0.21) | 6.0 pts | 44 (23) | 56.8% | 63.0% | -8.8 pts (z -0.93) | -++---++-- (4 of 10) |
| 15 | NFP day | Big-range day | 223 (82) | 32.3% | 28.2% | +4.0 pts (z +0.89) | 4.5 pts | 100 (34) | 39.0% | 28.0% | +12.1 pts (z +1.60) | -++---++++ (6 of 10) |
| 16 | Any event | T1 reached | 291 (164) | 37.8% | 34.1% | +6.4 pts (z +1.83) | 3.5 pts | 124 (64) | 36.3% | 34.3% | +4.5 pts (z +0.79) | +-+++-++++ (8 of 10) |
| 17 | Any event | Stopped out | 291 (164) | 41.9% | 39.5% | -0.6 pts (z -0.16) | 3.6 pts | 124 (64) | 26.6% | 34.9% | -9.5 pts (z -1.85) | ----++---- (2 of 10) |
| 18 | Any event | R per trade | 291 (164) | -0.076 | +0.069 | -0.097 (z -1.24) | 0.078 | 124 (64) | +0.149 | +0.064 | +0.141 (z +0.88) | -+-+---+++ (5 of 10) |
| 19 | Any event | Quarter mark reached | 284 (163) | 63.4% | 64.0% | +1.0 pts (z +0.28) | 3.6 pts | 120 (64) | 70.0% | 63.0% | +6.7 pts (z +1.20) | +-++--++++ (7 of 10) |
| 20 | Any event | Big-range day | 592 (212) | 41.9% | 28.2% | +13.2 pts (z +4.21) | 3.1 pts | 266 (90) | 41.4% | 28.0% | +14.1 pts (z +3.00) | +++-++++++ (9 of 10) |

## Every outcome on event days against other days: official-daily cards

Rows are trades (for the quarter mark, trades with the mark ahead of the fill) and, for the big-range day, ticker sessions; dates in brackets are session dates with at least one row. The two rate columns are plain per-row rates. The difference and its standard error are per session date, so they can differ a little from the gap between the two rates. Years: the sign of the difference in each year 2017 to 2026 (a dot is a year with no event-day row), then the number of positive years.

| # | Comparison | Outcome | Fit: event-day rows (dates) | Fit: event days | Fit: other days | Fit: difference per date | Fit: standard error | Holdout: event-day rows (dates) | Holdout: event days | Holdout: other days | Holdout: difference per date | Years 2017 to 2026 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | FOMC day | T1 reached | 96 (49) | 31.2% | 33.8% | -0.9 pts (z -0.17) | 5.3 pts | 38 (21) | 50.0% | 34.7% | +13.6 pts (z +1.41) | +--+---+++ (5 of 10) |
| 2 | FOMC day | Stopped out | 96 (49) | 57.3% | 39.5% | +16.4 pts (z +2.76) | 6.0 pts | 38 (21) | 28.9% | 35.7% | -1.9 pts (z -0.19) | -++-+++-+- (6 of 10) |
| 3 | FOMC day | R per trade | 96 (49) | -0.284 | +0.069 | -0.305 (z -2.18) | 0.140 | 38 (21) | +0.250 | +0.072 | +0.177 (z +0.58) | +--+---+-- (3 of 10) |
| 4 | FOMC day | Quarter mark reached | 94 (49) | 63.8% | 64.6% | -2.6 pts (z -0.45) | 5.8 pts | 38 (21) | 78.9% | 63.1% | +12.3 pts (z +1.28) | +-++-+-+++ (7 of 10) |
| 5 | FOMC day | Big-range day | 162 (55) | 55.6% | 29.3% | +25.7 pts (z +4.15) | 6.2 pts | 69 (23) | 52.2% | 27.8% | +24.3 pts (z +2.79) | +-+-++++++ (8 of 10) |
| 6 | CPI day | T1 reached | 120 (66) | 40.8% | 33.8% | +9.8 pts (z +1.75) | 5.6 pts | 45 (22) | 40.0% | 34.7% | +11.5 pts (z +1.12) | ++++++++++ (10 of 10) |
| 7 | CPI day | Stopped out | 120 (66) | 33.3% | 39.5% | -10.3 pts (z -1.97) | 5.2 pts | 45 (22) | 22.2% | 35.7% | -15.6 pts (z -2.41) | ----+----+ (2 of 10) |
| 8 | CPI day | R per trade | 120 (66) | -0.061 | +0.069 | -0.071 (z -0.72) | 0.098 | 45 (22) | +0.089 | +0.072 | +0.098 (z +0.46) | -+-+----+- (3 of 10) |
| 9 | CPI day | Quarter mark reached | 116 (64) | 63.8% | 64.6% | +4.1 pts (z +0.77) | 5.3 pts | 42 (22) | 78.6% | 63.1% | +15.8 pts (z +1.82) | -+++-+-+++ (7 of 10) |
| 10 | CPI day | Big-range day | 238 (82) | 41.6% | 29.3% | +11.9 pts (z +2.47) | 4.8 pts | 101 (34) | 36.6% | 27.8% | +9.4 pts (z +1.29) | ++-+++++++ (9 of 10) |
| 11 | NFP day | T1 reached | 105 (63) | 37.1% | 33.8% | +4.7 pts (z +0.82) | 5.7 pts | 44 (23) | 20.5% | 34.7% | -16.5 pts (z -2.38) | --+++-+--- (4 of 10) |
| 12 | NFP day | Stopped out | 105 (63) | 36.2% | 39.5% | -5.4 pts (z -0.97) | 5.6 pts | 44 (23) | 27.3% | 35.7% | -7.1 pts (z -0.75) | +--+++---- (4 of 10) |
| 13 | NFP day | R per trade | 105 (63) | +0.049 | +0.069 | +0.000 (z +0.00) | 0.120 | 44 (23) | +0.062 | +0.072 | -0.095 (z -0.39) | -++-+-+--+ (5 of 10) |
| 14 | NFP day | Quarter mark reached | 102 (62) | 62.7% | 64.6% | -1.5 pts (z -0.26) | 5.9 pts | 43 (23) | 55.8% | 63.1% | -10.7 pts (z -1.10) | -++---++-- (4 of 10) |
| 15 | NFP day | Big-range day | 231 (82) | 34.2% | 29.3% | +4.4 pts (z +0.98) | 4.5 pts | 101 (34) | 39.6% | 27.8% | +12.4 pts (z +1.63) | -++---++++ (6 of 10) |
| 16 | Any event | T1 reached | 315 (174) | 36.2% | 33.8% | +4.2 pts (z +1.24) | 3.4 pts | 126 (65) | 36.5% | 34.7% | +2.9 pts (z +0.52) | +-+++-+++- (7 of 10) |
| 17 | Any event | Stopped out | 315 (174) | 41.9% | 39.5% | -0.6 pts (z -0.17) | 3.5 pts | 126 (65) | 26.2% | 35.7% | -7.8 pts (z -1.48) | ----++---- (2 of 10) |
| 18 | Any event | R per trade | 315 (174) | -0.103 | +0.069 | -0.123 (z -1.68) | 0.074 | 126 (65) | +0.133 | +0.072 | +0.066 (z +0.44) | -+-+---++- (4 of 10) |
| 19 | Any event | Quarter mark reached | 307 (171) | 63.2% | 64.6% | -0.4 pts (z -0.10) | 3.5 pts | 122 (65) | 71.3% | 63.1% | +6.5 pts (z +1.13) | +-++---+++ (6 of 10) |
| 20 | Any event | Big-range day | 617 (214) | 42.5% | 29.3% | +12.6 pts (z +4.06) | 3.1 pts | 268 (90) | 41.8% | 27.8% | +14.4 pts (z +3.05) | ++++++++++ (10 of 10) |

## Descriptions (no verdict)

### All ten years together

| # | Test | Study cards: difference | Official-daily cards: difference |
|---|---|---|---|
| 1 | FOMC day: T1 reached | +7.0 pts (z +1.37) | +3.4 pts (z +0.73) |
| 2 | FOMC day: stopped out | +9.1 pts (z +1.65) | +11.0 pts (z +2.10) |
| 3 | FOMC day: R per trade | -0.033 (z -0.21) | -0.161 (z -1.18) |
| 4 | FOMC day: quarter mark reached | +4.5 pts (z +0.88) | +1.9 pts (z +0.37) |
| 5 | FOMC day: big-range day | +26.7 pts (z +5.25) | +25.3 pts (z +5.02) |
| 6 | CPI day: T1 reached | +10.8 pts (z +2.15) | +10.3 pts (z +2.09) |
| 7 | CPI day: stopped out | -9.3 pts (z -2.15) | -11.4 pts (z -2.69) |
| 8 | CPI day: R per trade | -0.045 (z -0.49) | -0.028 (z -0.32) |
| 9 | CPI day: quarter mark reached | +8.0 pts (z +1.73) | +7.2 pts (z +1.60) |
| 10 | CPI day: big-range day | +11.5 pts (z +2.86) | +11.2 pts (z +2.79) |
| 11 | NFP day: T1 reached | +1.5 pts (z +0.31) | -1.0 pts (z -0.21) |
| 12 | NFP day: stopped out | -8.2 pts (z -1.72) | -5.7 pts (z -1.19) |
| 13 | NFP day: R per trade | +0.021 (z +0.19) | -0.025 (z -0.23) |
| 14 | NFP day: quarter mark reached | -3.3 pts (z -0.65) | -3.9 pts (z -0.77) |
| 15 | NFP day: big-range day | +6.4 pts (z +1.64) | +6.8 pts (z +1.74) |
| 16 | Any event: T1 reached | +5.9 pts (z +1.98) | +3.8 pts (z +1.33) |
| 17 | Any event: stopped out | -2.9 pts (z -0.98) | -2.4 pts (z -0.83) |
| 18 | Any event: R per trade | -0.030 (z -0.42) | -0.072 (z -1.06) |
| 19 | Any event: quarter mark reached | +2.7 pts (z +0.89) | +1.6 pts (z +0.55) |
| 20 | Any event: big-range day | +13.5 pts (z +5.17) | +13.2 pts (z +5.07) |

### Two checks on the method, fit period

The frozen z; the same against every other session date (other kinds' event days and unscheduled dates included); and the per-row difference with a standard error clustered by date.

| # | Test | Study: frozen z | Study: against every other date | Study: per row, clustered | Official-daily: frozen z | Official-daily: against every other date | Official-daily: per row, clustered |
|---|---|---|---|---|---|---|---|
| 1 | FOMC day: T1 reached | +0.33 | +0.22 | -0.15 | -0.17 | -0.26 | -0.53 |
| 2 | FOMC day: stopped out | +2.33 | +2.41 | +2.72 | +2.76 | +2.86 | +3.15 |
| 3 | FOMC day: R per trade | -1.41 | -1.36 | -2.00 | -2.18 | -2.13 | -2.52 |
| 4 | FOMC day: quarter mark reached | +0.11 | +0.12 | +0.12 | -0.45 | -0.43 | -0.15 |
| 5 | FOMC day: big-range day | +4.43 | +4.32 | +4.81 | +4.15 | +4.02 | +4.23 |
| 6 | CPI day: T1 reached | +1.91 | +1.88 | +1.09 | +1.75 | +1.76 | +1.25 |
| 7 | CPI day: stopped out | -1.51 | -1.59 | -0.61 | -1.97 | -2.09 | -1.12 |
| 8 | CPI day: R per trade | -0.82 | -0.71 | -1.29 | -0.72 | -0.56 | -1.19 |
| 9 | CPI day: quarter mark reached | +1.05 | +1.11 | -0.02 | +0.77 | +0.85 | -0.15 |
| 10 | CPI day: big-range day | +2.57 | +2.35 | +2.52 | +2.47 | +2.25 | +2.52 |
| 11 | NFP day: T1 reached | +1.27 | +1.21 | +1.19 | +0.82 | +0.78 | +0.61 |
| 12 | NFP day: stopped out | -1.31 | -1.38 | -1.07 | -0.97 | -1.03 | -0.60 |
| 13 | NFP day: R per trade | +0.40 | +0.54 | +0.34 | +0.00 | +0.16 | -0.15 |
| 14 | NFP day: quarter mark reached | -0.21 | -0.21 | -0.15 | -0.26 | -0.24 | -0.34 |
| 15 | NFP day: big-range day | +0.89 | +0.55 | +0.89 | +0.98 | +0.66 | +1.08 |
| 16 | Any event: T1 reached | +1.83 | +1.86 | +1.08 | +1.24 | +1.27 | +0.74 |
| 17 | Any event: stopped out | -0.16 | -0.20 | +0.69 | -0.17 | -0.22 | +0.70 |
| 18 | Any event: R per trade | -1.24 | -1.19 | -1.72 | -1.68 | -1.63 | -2.16 |
| 19 | Any event: quarter mark reached | +0.28 | +0.33 | -0.18 | -0.10 | -0.05 | -0.43 |
| 20 | Any event: big-range day | +4.21 | +4.20 | +4.30 | +4.06 | +4.05 | +4.19 |

### Trades and R per session date

Dates with no trade count as zero. Levels are all ten years.

| Build | Comparison | Trades per date: event days | Trades per date: other days | Fit difference | Holdout difference | R per date: event days | R per date: other days | Fit difference | Holdout difference |
|---|---|---|---|---|---|---|---|---|---|
| Study cards | FOMC day | 1.58 | 1.47 | +0.16 (z +1.21) | -0.01 (z -0.04) | -0.107 | +0.099 | -0.477 (z -1.92) | +0.442 (z +1.01) |
| Study cards | CPI day | 1.36 | 1.47 | -0.03 (z -0.28) | -0.28 (z -1.36) | -0.061 | +0.099 | -0.210 (z -1.30) | -0.043 (z -0.16) |
| Study cards | NFP day | 1.23 | 1.47 | -0.22 (z -2.03) | -0.25 (z -1.27) | +0.129 | +0.099 | +0.042 (z +0.25) | +0.001 (z +0.00) |
| Study cards | Any event | 1.37 | 1.47 | -0.05 (z -0.64) | -0.19 (z -1.61) | -0.012 | +0.099 | -0.203 (z -1.74) | +0.104 (z +0.45) |
| Official-daily cards | FOMC day | 1.72 | 1.55 | +0.23 (z +1.76) | +0.01 (z +0.07) | -0.228 | +0.108 | -0.600 (z -2.42) | +0.294 (z +0.72) |
| Official-daily cards | CPI day | 1.42 | 1.55 | -0.05 (z -0.46) | -0.32 (z -1.51) | -0.029 | +0.108 | -0.194 (z -1.21) | -0.001 (z -0.00) |
| Official-daily cards | NFP day | 1.28 | 1.55 | -0.24 (z -2.14) | -0.34 (z -1.77) | +0.068 | +0.108 | -0.041 (z -0.24) | -0.038 (z -0.09) |
| Official-daily cards | Any event | 1.45 | 1.55 | -0.04 (z -0.61) | -0.24 (z -1.95) | -0.051 | +0.108 | -0.255 (z -2.17) | +0.068 (z +0.30) |

### The first mark ahead of the fill, and the session's range in ATR

Levels are all ten years; the range is mean / median per ticker session.

| Build | Comparison | First mark reached: event days | Other days | Fit difference | Holdout difference | Range in ATR: event days | Other days | Fit difference of the mean | Holdout difference |
|---|---|---|---|---|---|---|---|---|---|
| Study cards | FOMC day | 69.1% | 64.0% | +0.9 pts (z +0.15) | +13.0 pts (z +1.39) | 1.16 / 1.05 | 0.88 / 0.79 | +0.241 (z +4.26) | +0.339 (z +2.24) |
| Study cards | CPI day | 68.4% | 64.0% | +6.7 pts (z +1.25) | +13.9 pts (z +1.57) | 0.95 / 0.86 | 0.88 / 0.79 | +0.077 (z +1.69) | +0.051 (z +0.78) |
| Study cards | NFP day | 61.5% | 64.0% | -1.3 pts (z -0.22) | -8.9 pts (z -0.94) | 0.97 / 0.88 | 0.88 / 0.79 | +0.064 (z +1.38) | +0.155 (z +1.77) |
| Study cards | Any event | 66.0% | 64.0% | +1.4 pts (z +0.39) | +6.6 pts (z +1.18) | 1.01 / 0.91 | 0.88 / 0.79 | +0.114 (z +3.80) | +0.163 (z +2.78) |
| Official-daily cards | FOMC day | 68.7% | 64.4% | -2.3 pts (z -0.40) | +12.3 pts (z +1.28) | 1.16 / 1.05 | 0.89 / 0.79 | +0.241 (z +4.18) | +0.340 (z +2.24) |
| Official-daily cards | CPI day | 69.1% | 64.4% | +5.3 pts (z +1.02) | +15.8 pts (z +1.82) | 0.95 / 0.86 | 0.89 / 0.79 | +0.067 (z +1.49) | +0.052 (z +0.79) |
| Official-daily cards | NFP day | 61.1% | 64.4% | -1.5 pts (z -0.25) | -10.7 pts (z -1.10) | 0.98 / 0.89 | 0.89 / 0.79 | +0.061 (z +1.29) | +0.162 (z +1.82) |
| Official-daily cards | Any event | 66.2% | 64.4% | +0.3 pts (z +0.08) | +6.5 pts (z +1.13) | 1.02 / 0.92 | 0.89 / 0.79 | +0.109 (z +3.60) | +0.166 (z +2.81) |

### Each ticker on its own, study cards

Fit difference (z); then the holdout difference. A single ticker's result is a lead, not a finding.

| # | Test | SPY | QQQ | IWM |
|---|---|---|---|---|
| 1 | FOMC day: T1 reached | -18.6 pts (z -2.37); +23.0 pts | +7.2 pts (z +0.82); +12.6 pts | +7.2 pts (z +0.74); +13.2 pts |
| 2 | FOMC day: stopped out | +35.8 pts (z +4.07); -15.3 pts | +7.2 pts (z +0.79); +2.4 pts | +9.7 pts (z +0.97); -2.1 pts |
| 3 | FOMC day: R per trade | -0.624 (z -2.65); +0.478 | -0.240 (z -1.09); +0.191 | -0.085 (z -0.41); +0.229 |
| 4 | FOMC day: quarter mark reached | -15.2 pts (z -1.53); +14.7 pts | +1.8 pts (z +0.21); +11.1 pts | +15.9 pts (z +1.97); +17.5 pts |
| 5 | FOMC day: big-range day | +32.6 pts (z +4.52); +19.5 pts | +26.2 pts (z +3.73); +6.1 pts | +31.4 pts (z +4.48); +46.9 pts |
| 6 | CPI day: T1 reached | -9.0 pts (z -1.09); +1.5 pts | +10.6 pts (z +1.35); -4.3 pts | +15.1 pts (z +1.78); +13.5 pts |
| 7 | CPI day: stopped out | +5.5 pts (z +0.61); -19.9 pts | -8.0 pts (z -1.06); +8.9 pts | -6.1 pts (z -0.76); -17.8 pts |
| 8 | CPI day: R per trade | -0.361 (z -2.33); -0.022 | -0.082 (z -0.40); -0.110 | -0.038 (z -0.28); +0.062 |
| 9 | CPI day: quarter mark reached | -7.1 pts (z -0.78); +11.6 pts | +5.2 pts (z +0.71); +2.6 pts | -0.2 pts (z -0.02); +23.2 pts |
| 10 | CPI day: big-range day | +9.1 pts (z +1.54); -0.2 pts | +17.0 pts (z +2.95); +6.6 pts | +10.6 pts (z +1.89); +17.1 pts |
| 11 | NFP day: T1 reached | +2.8 pts (z +0.28); -18.2 pts | +6.8 pts (z +0.86); -1.6 pts | +10.2 pts (z +1.13); -18.1 pts |
| 12 | NFP day: stopped out | -2.2 pts (z -0.22); -4.1 pts | -12.1 pts (z -1.63); -9.0 pts | -1.0 pts (z -0.11); -20.1 pts |
| 13 | NFP day: R per trade | +0.080 (z +0.32); -0.149 | -0.034 (z -0.21); +0.207 | +0.139 (z +0.76); -0.041 |
| 14 | NFP day: quarter mark reached | +3.3 pts (z +0.33); -12.0 pts | -5.3 pts (z -0.66); -5.4 pts | +1.8 pts (z +0.20); -0.9 pts |
| 15 | NFP day: big-range day | +7.7 pts (z +1.29); +20.1 pts | +2.2 pts (z +0.41); +10.7 pts | +2.7 pts (z +0.49); +2.4 pts |
| 16 | Any event: T1 reached | -8.6 pts (z -1.62); -1.1 pts | +7.2 pts (z +1.48); +1.3 pts | +10.6 pts (z +1.93); +5.1 pts |
| 17 | Any event: stopped out | +13.0 pts (z +2.23); -12.2 pts | -4.5 pts (z -0.92); +0.1 pts | +1.3 pts (z +0.24); -12.7 pts |
| 18 | Any event: R per trade | -0.314 (z -2.40); +0.054 | -0.124 (z -1.04); +0.094 | -0.018 (z -0.17); +0.103 |
| 19 | Any event: quarter mark reached | -6.7 pts (z -1.16); +3.1 pts | -0.1 pts (z -0.02); +1.8 pts | +4.4 pts (z +0.84); +15.6 pts |
| 20 | Any event: big-range day | +14.4 pts (z +3.74); +13.0 pts | +13.9 pts (z +3.79); +8.4 pts | +12.8 pts (z +3.49); +18.6 pts |

### Each ticker on its own, official-daily cards

Fit difference (z); then the holdout difference. A single ticker's result is a lead, not a finding.

| # | Test | SPY | QQQ | IWM |
|---|---|---|---|---|
| 1 | FOMC day: T1 reached | -19.6 pts (z -2.82); +16.9 pts | +6.6 pts (z +0.78); +17.6 pts | +4.5 pts (z +0.48); +12.4 pts |
| 2 | FOMC day: stopped out | +38.5 pts (z +4.91); -18.3 pts | +6.5 pts (z +0.75); -1.9 pts | +9.6 pts (z +1.00); -2.1 pts |
| 3 | FOMC day: R per trade | -0.677 (z -3.30); +0.424 | -0.273 (z -1.34); +0.151 | -0.113 (z -0.58); +0.024 |
| 4 | FOMC day: quarter mark reached | -19.6 pts (z -2.11); +16.4 pts | +2.1 pts (z +0.26); +13.6 pts | +16.5 pts (z +2.17); +17.3 pts |
| 5 | FOMC day: big-range day | +28.1 pts (z +4.03); +19.8 pts | +25.1 pts (z +3.65); +6.1 pts | +25.8 pts (z +3.72); +47.2 pts |
| 6 | CPI day: T1 reached | -4.2 pts (z -0.53); +5.2 pts | +10.6 pts (z +1.34); -3.8 pts | +14.0 pts (z +1.72); +12.7 pts |
| 7 | CPI day: stopped out | +0.6 pts (z +0.07); -22.2 pts | -9.8 pts (z -1.32); +7.6 pts | -8.6 pts (z -1.15); -23.6 pts |
| 8 | CPI day: R per trade | -0.289 (z -2.00); +0.064 | -0.073 (z -0.36); -0.099 | -0.035 (z -0.27); +0.076 |
| 9 | CPI day: quarter mark reached | -8.0 pts (z -0.95); +20.3 pts | +5.5 pts (z +0.74); +2.8 pts | -0.8 pts (z -0.10); +23.0 pts |
| 10 | CPI day: big-range day | +11.0 pts (z +1.90); +2.3 pts | +15.0 pts (z +2.64); +6.6 pts | +11.0 pts (z +1.95); +17.5 pts |
| 11 | NFP day: T1 reached | -5.7 pts (z -0.66); -18.9 pts | +6.7 pts (z +0.85); -5.7 pts | +7.7 pts (z +0.88); -18.9 pts |
| 12 | NFP day: stopped out | +1.1 pts (z +0.12); -5.2 pts | -11.5 pts (z -1.55); -8.5 pts | +2.5 pts (z +0.29); -12.3 pts |
| 13 | NFP day: R per trade | -0.078 (z -0.36); -0.160 | -0.042 (z -0.26); +0.203 | +0.063 (z +0.35); -0.085 |
| 14 | NFP day: quarter mark reached | +0.8 pts (z +0.09); -12.1 pts | -5.0 pts (z -0.63); -8.1 pts | -0.0 pts (z -0.00); -1.2 pts |
| 15 | NFP day: big-range day | +7.6 pts (z +1.30); +22.0 pts | +2.6 pts (z +0.48); +10.7 pts | +4.8 pts (z +0.88); +2.7 pts |
| 16 | Any event: T1 reached | -9.2 pts (z -1.91); -1.1 pts | +7.0 pts (z +1.46); +1.8 pts | +8.5 pts (z +1.63); +4.3 pts |
| 17 | Any event: stopped out | +12.1 pts (z +2.25); -14.5 pts | -4.8 pts (z -1.02); -1.1 pts | +1.4 pts (z +0.26); -12.7 pts |
| 18 | Any event: R per trade | -0.339 (z -2.92); +0.073 | -0.136 (z -1.17); +0.084 | -0.049 (z -0.49); +0.026 |
| 19 | Any event: quarter mark reached | -8.5 pts (z -1.57); +7.1 pts | +0.2 pts (z +0.04); +2.0 pts | +3.8 pts (z +0.75); +15.3 pts |
| 20 | Any event: big-range day | +14.1 pts (z +3.79); +14.7 pts | +13.2 pts (z +3.63); +8.4 pts | +12.4 pts (z +3.44); +18.9 pts |

Single-ticker results that meet the same rule on both builds (60 comparisons, no correction, leads only): SPY 5 (FOMC day: big-range day), SPY 20 (Any event: big-range day), QQQ 5 (FOMC day: big-range day), QQQ 10 (CPI day: big-range day), QQQ 20 (Any event: big-range day), IWM 4 (FOMC day: quarter mark reached), IWM 5 (FOMC day: big-range day), IWM 20 (Any event: big-range day).

### FOMC days: fills before and after 14:00 ET, and holding into the statement

Production takes no entry after 11:30 ET, so no trade fills after the statement. In its place: R under the ratchet less R when a trade with no target yet is closed 120 minutes after its fill (at the latest 13:30 ET). Positive means holding on was better. Per session date.

| Build | FOMC-day fills before 14:00 | At or after 14:00 | Latest FOMC-day fill, minutes after 09:30 | Fit: FOMC days | Fit: other days | Fit: difference | Holdout: FOMC days | Holdout: other days | Holdout: difference | All years: FOMC days | All years: other days | All years: difference | FOMC-day trades the early close changes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Study cards | 123 | 0 | 60 | -0.159 | +0.049 | -0.208 (z -1.62) | +0.467 | +0.040 | +0.426 (z +1.22) | +0.030 | +0.046 | -0.016 (z -0.11) | 74 of 123 |
| Official-daily cards | 134 | 0 | 60 | -0.216 | +0.037 | -0.254 (z -2.50) | +0.276 | +0.032 | +0.244 (z +0.81) | -0.069 | +0.036 | -0.104 (z -0.89) | 85 of 134 |
