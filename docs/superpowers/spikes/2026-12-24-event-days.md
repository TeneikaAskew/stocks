# Event days: do FOMC, CPI and payroll days change how the levels behave?

**Date:** 2026-12-25 (UTC). **Kind:** SPIKE, analysis only. No production write, spec or card change.
**Asked for by:** the research program. Entry 17 of the experiment log left this test out because the
stored events table was not fit to test on.
**Rules:** `2026-12-24-event-days/prereg.md`, committed with the calendar before any outcome was
split by event day (commit `0699242`, stamped 13:19Z; the file's own header says 13:30Z, which was
an estimate, so the commit time is the one to trust).
**Data:** production's trades 2017 to 2026-12-07 on SPY, QQQ and IWM, both builds of the cards (the
study's, 3,609 trades; official daily bars, 3,835 trades), re-scored by date. No bar was walked and
no entry or exit was simulated. No costs, fees or slippage: this is about price on the chart.

## What was asked

The 09:25 brief prints a trigger, a stop and targets for the three tickers. Do those levels behave
differently on days with a scheduled macro release: FOMC decision days (statement at 14:00 ET), CPI
days (08:30 ET) and payroll days (08:30 ET)? Five outcomes, event days against all other days, for
each kind and for the three together: T1 reached before the stop, stopped out, R per trade under the
ratchet, the first quarter-ATR mark reached, and whether the day was a big-range day (the session's
range is 1 ATR or more, the program's own definition).

## The calendar

`2026-12-24-event-days/events.csv`, 323 rows, built from primary sources. The production table
`economic_events` was not used.

- **FOMC:** the Federal Reserve's own meeting pages (`fomchistorical2017.htm` to
  `fomchistorical2020.htm`, and `fomccalendars.htm` for 2021 on), downloaded and parsed. The decision
  day is the last day of each scheduled meeting, and for all 78 the statement the page links to is
  dated that day. Eight more rows the pages list are recorded as not scheduled and kept out of every
  test: the 2020 emergency actions (statements of 2020-03-03 and 2020-03-15), the unscheduled meeting
  whose statement came on 2019-10-11, and five notation votes (2020-03-19, 2020-03-23, 2020-03-31,
  2020-08-27, 2025-08-22). The cancelled meeting of March 17 to 18, 2020 has no row.
- **CPI and payrolls:** the Bureau of Labor Statistics' archive of its own news releases, where each
  release's file name carries its date. The bureau's site refuses plain downloads, so the two archive
  pages were read through a web-fetch tool and the dates typed in. Every date was then compared by
  program with the St. Louis Fed's ALFRED release dates (release 10 and release 50): all 118 CPI and
  119 payroll dates are there. 2025 and 2026 were also compared with the bureau's yearly schedules,
  and three shutdown-moved releases were opened to read their own dates.

| Year | FOMC decision days | Not scheduled | CPI days | Payroll days |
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
| 2026 (to December 7) | 7 | 0 | 11 | 12 |
| All | 78 | 8 | 118 | 119 |

2020 has seven scheduled decision days because the March meeting was cancelled. 2025 has eleven CPI
and eleven payroll days because of the shutdown: the bureau published no October 2025 jobs report
and no October 2025 CPI, and the dates it did publish on were moved (CPI on 2025-10-24 and
2025-12-18, payrolls on 2025-11-20 and 2025-12-16). Nothing was filled in by rule. 2026 stops at the
data's end: the December meeting (decision on the 9th) and the November CPI (December 10) are after
it. Payroll days are 113 Fridays, 4 Thursdays, 1 Tuesday and 1 Wednesday; decision days are 75
Wednesdays and 3 Thursdays. Six days are both a CPI day and a decision day. Five releases came on a
Good Friday with the market closed and have no session; they were not moved to the next one.

## Short answer

1. **The levels do not behave differently on event days in any way that holds.** Sixteen tests on
   the trades (T1 reached, stopped out, R, the quarter mark; for FOMC, CPI, payrolls and all three
   together): none holds on both builds.
2. **The day itself is different, and that does hold.** On FOMC decision days a ticker's session is
   a big-range day about twice as often: 58% against 28% in 2017 to 2023 and 52% against 28% in 2024
   to 2026 (study cards; 56% and 52% against 29% and 28% on the official-daily cards), in 8 of 10
   years. This passes Holm on both builds. All three kinds together: 42% against 28% and 41% against
   28%, also past Holm. CPI days hold (41% against 28%, then 36% against 28%) and do not pass Holm.
   Payroll days do not hold (32% against 28% in the fit period, z 0.9).
3. **Three things looked like leads and are not results.**
   - *FOMC stop-outs.* In 2017 to 2023, 56% of FOMC-day trades ended at their first stop against 40%
     on other days (z 2.3 and 2.8). In 2024 to 2026 it was 31% against 35%: the sign turned over. The
     fit-period gap was SPY's (+36 points; QQQ +7, IWM +10).
   - *CPI days.* T1 was reached more often on CPI days in all ten years on both builds (40% against
     34%, then 39% against 34%) and trades stopped out less often in eight of ten. The fit-period z
     is 1.9 and 1.8 for T1 and -1.5 and -2.0 for stop-outs, short of the bar, and it weakens when
     trades are weighted equally (z 1.1 to 1.3, and -0.6 to -1.1). Worth a look if more history
     arrives; not a finding.
   - *Payroll days.* T1 was reached more often in the fit period (+7 and +5 points) and less often
     in the holdout (-14 and -17 points, z -2.0 and -2.4). No stable sign.
4. **R says nothing.** FOMC days lost in the fit period (-0.23 and -0.31 R per trade against other
   days, z -1.4 and -2.2) and gained in the holdout (+0.41 and +0.18). CPI, payrolls and all three
   together are within one or two standard errors of zero with mixed signs.
5. **No trade is filled after the FOMC statement.** Production takes no entry after 11:30 ET; the
   latest FOMC-day fill in ten years is 10:30. So the split by fill time has one side (123 and 0
   trades on the study cards, 134 and 0 on the official-daily cards). The ledger does allow one
   related reading: closing a trade that has reached no target 120 minutes after its fill (13:30 at
   the latest) against holding it through the statement. Holding was worse on FOMC days in the fit
   period (-0.21 and -0.25 R per trade against other days, z -1.6 and -2.5) and better in the
   holdout (+0.43 and +0.24). No stable sign there either.

## How it was judged

Rules frozen in `prereg.md`. The unit is the session date, because a day's trades are not
independent: each date's trades are averaged first, then event dates are compared with other dates
(the program's per-date method). "Other days" are session dates with no row in the calendar, the same
for every comparison. Fit period 2017 to 2023, holdout 2024 to 2026. A result **holds** only if, on
both builds of the cards, the difference is at least 1.96 standard errors from zero in the fit
period, with the same sign on the two builds and the same sign again in the holdout. Holm at 5% over
the 20 headline tests, per build. Every test is two-sided.

## The headline table

"Rows" are event-day trades (for the quarter mark, trades with the mark ahead of the fill; for the
big-range day, ticker sessions), fit period then holdout. The two rate columns are plain per-row
rates. The difference is per session date, in points (R for the R rows), so it can differ a little
from the gap between the two rates. "Years positive" counts the years 2017 to 2026 in which the
difference was above zero.

**Study cards**

| Day | Outcome | Rows, fit / holdout | Fit: event days | Fit: other days | Fit: difference (z) | Holdout: event days | Holdout: other days | Holdout: difference (z) | Years positive |
|---|---|---|---|---|---|---|---|---|---|
| FOMC | T1 reached | 87 / 36 | 33.3% | 34.1% | +1.9 (+0.3) | 50.0% | 34.3% | +18.6 (+1.8) | 6 of 10 |
| FOMC | Stopped out | 87 / 36 | 56.3% | 39.5% | +15.0 (+2.3) | 30.6% | 34.9% | -4.6 (-0.5) | 6 of 10 |
| FOMC | R per trade | 87 / 36 | -0.240 | +0.069 | -0.226 (-1.4) | +0.347 | +0.064 | +0.411 (+1.2) | 4 of 10 |
| FOMC | Quarter mark reached | 85 / 36 | 64.7% | 64.0% | +0.7 (+0.1) | 77.8% | 63.0% | +13.1 (+1.4) | 8 of 10 |
| FOMC | Big-range day | 153 / 69 | 58.2% | 28.2% | +27.7 (+4.4) | 52.2% | 28.0% | +24.1 (+2.8) | 8 of 10 |
| CPI | T1 reached | 111 / 44 | 40.5% | 34.1% | +11.2 (+1.9) | 38.6% | 34.3% | +9.5 (+1.0) | 10 of 10 |
| CPI | Stopped out | 111 / 44 | 36.0% | 39.5% | -8.2 (-1.5) | 25.0% | 34.9% | -13.6 (-2.1) | 2 of 10 |
| CPI | R per trade | 111 / 44 | -0.081 | +0.069 | -0.085 (-0.8) | +0.045 | +0.064 | +0.067 (+0.3) | 4 of 10 |
| CPI | Quarter mark reached | 108 / 41 | 63.9% | 64.0% | +5.8 (+1.1) | 75.6% | 63.0% | +14.0 (+1.6) | 9 of 10 |
| CPI | Big-range day | 229 / 100 | 40.6% | 28.2% | +12.5 (+2.6) | 36.0% | 28.0% | +9.2 (+1.3) | 9 of 10 |
| NFP | T1 reached | 98 / 45 | 40.8% | 34.1% | +7.4 (+1.3) | 22.2% | 34.3% | -14.1 (-2.0) | 6 of 10 |
| NFP | Stopped out | 98 / 45 | 33.7% | 39.5% | -7.4 (-1.3) | 24.4% | 34.9% | -10.9 (-1.2) | 4 of 10 |
| NFP | R per trade | 98 / 45 | +0.117 | +0.069 | +0.050 (+0.4) | +0.077 | +0.064 | -0.055 (-0.2) | 5 of 10 |
| NFP | Quarter mark reached | 95 / 44 | 63.2% | 64.0% | -1.3 (-0.2) | 56.8% | 63.0% | -8.8 (-0.9) | 4 of 10 |
| NFP | Big-range day | 223 / 100 | 32.3% | 28.2% | +4.0 (+0.9) | 39.0% | 28.0% | +12.1 (+1.6) | 6 of 10 |
| Any event | T1 reached | 291 / 124 | 37.8% | 34.1% | +6.4 (+1.8) | 36.3% | 34.3% | +4.5 (+0.8) | 8 of 10 |
| Any event | Stopped out | 291 / 124 | 41.9% | 39.5% | -0.6 (-0.2) | 26.6% | 34.9% | -9.5 (-1.8) | 2 of 10 |
| Any event | R per trade | 291 / 124 | -0.076 | +0.069 | -0.097 (-1.2) | +0.149 | +0.064 | +0.141 (+0.9) | 5 of 10 |
| Any event | Quarter mark reached | 284 / 120 | 63.4% | 64.0% | +1.0 (+0.3) | 70.0% | 63.0% | +6.7 (+1.2) | 7 of 10 |
| Any event | Big-range day | 592 / 266 | 41.9% | 28.2% | +13.2 (+4.2) | 41.4% | 28.0% | +14.1 (+3.0) | 9 of 10 |

**Official-daily cards**

| Day | Outcome | Rows, fit / holdout | Fit: event days | Fit: other days | Fit: difference (z) | Holdout: event days | Holdout: other days | Holdout: difference (z) | Years positive |
|---|---|---|---|---|---|---|---|---|---|
| FOMC | T1 reached | 96 / 38 | 31.2% | 33.8% | -0.9 (-0.2) | 50.0% | 34.7% | +13.6 (+1.4) | 5 of 10 |
| FOMC | Stopped out | 96 / 38 | 57.3% | 39.5% | +16.4 (+2.8) | 28.9% | 35.7% | -1.9 (-0.2) | 6 of 10 |
| FOMC | R per trade | 96 / 38 | -0.284 | +0.069 | -0.305 (-2.2) | +0.250 | +0.072 | +0.177 (+0.6) | 3 of 10 |
| FOMC | Quarter mark reached | 94 / 38 | 63.8% | 64.6% | -2.6 (-0.5) | 78.9% | 63.1% | +12.3 (+1.3) | 7 of 10 |
| FOMC | Big-range day | 162 / 69 | 55.6% | 29.3% | +25.7 (+4.1) | 52.2% | 27.8% | +24.3 (+2.8) | 8 of 10 |
| CPI | T1 reached | 120 / 45 | 40.8% | 33.8% | +9.8 (+1.8) | 40.0% | 34.7% | +11.5 (+1.1) | 10 of 10 |
| CPI | Stopped out | 120 / 45 | 33.3% | 39.5% | -10.3 (-2.0) | 22.2% | 35.7% | -15.6 (-2.4) | 2 of 10 |
| CPI | R per trade | 120 / 45 | -0.061 | +0.069 | -0.071 (-0.7) | +0.089 | +0.072 | +0.098 (+0.5) | 3 of 10 |
| CPI | Quarter mark reached | 116 / 42 | 63.8% | 64.6% | +4.1 (+0.8) | 78.6% | 63.1% | +15.8 (+1.8) | 7 of 10 |
| CPI | Big-range day | 238 / 101 | 41.6% | 29.3% | +11.9 (+2.5) | 36.6% | 27.8% | +9.4 (+1.3) | 9 of 10 |
| NFP | T1 reached | 105 / 44 | 37.1% | 33.8% | +4.7 (+0.8) | 20.5% | 34.7% | -16.5 (-2.4) | 4 of 10 |
| NFP | Stopped out | 105 / 44 | 36.2% | 39.5% | -5.4 (-1.0) | 27.3% | 35.7% | -7.1 (-0.8) | 4 of 10 |
| NFP | R per trade | 105 / 44 | +0.049 | +0.069 | +0.000 (+0.0) | +0.062 | +0.072 | -0.095 (-0.4) | 5 of 10 |
| NFP | Quarter mark reached | 102 / 43 | 62.7% | 64.6% | -1.5 (-0.3) | 55.8% | 63.1% | -10.7 (-1.1) | 4 of 10 |
| NFP | Big-range day | 231 / 101 | 34.2% | 29.3% | +4.4 (+1.0) | 39.6% | 27.8% | +12.4 (+1.6) | 6 of 10 |
| Any event | T1 reached | 315 / 126 | 36.2% | 33.8% | +4.2 (+1.2) | 36.5% | 34.7% | +2.9 (+0.5) | 7 of 10 |
| Any event | Stopped out | 315 / 126 | 41.9% | 39.5% | -0.6 (-0.2) | 26.2% | 35.7% | -7.8 (-1.5) | 2 of 10 |
| Any event | R per trade | 315 / 126 | -0.103 | +0.069 | -0.123 (-1.7) | +0.133 | +0.072 | +0.066 (+0.4) | 4 of 10 |
| Any event | Quarter mark reached | 307 / 122 | 63.2% | 64.6% | -0.4 (-0.1) | 71.3% | 63.1% | +6.5 (+1.1) | 6 of 10 |
| Any event | Big-range day | 617 / 268 | 42.5% | 29.3% | +12.6 (+4.1) | 41.8% | 27.8% | +14.4 (+3.1) | 10 of 10 |

## Which results hold, and which pass Holm

| Test | Holds on both builds | Passes Holm on both builds |
|---|---|---|
| 5. FOMC day: big-range day | yes | yes |
| 20. Any event: big-range day | yes | yes |
| 10. CPI day: big-range day | yes | no |
| The other 17 | no | no |

The two checks on the method named in the frozen rules agree with this. Against every other session
date (other kinds' event days left in the comparison group) no z moves by more than 0.4. With
every row weighted equally and the standard error clustered by date, the three big-range results
stand (z 4.2 to 4.8, 2.5 and 4.2 to 4.3) and so does the FOMC stop-out gap in the fit period (z 2.7
and 3.2), which still fails on the holdout sign.

## How big an effect could have been missed

The FOMC tests are small: 46 to 49 fit dates with a trade. Their standard error is about 6 points on
the hit rates and 0.15 R, so a real difference under about 10 to 13 points, or under about 0.3 R per
trade, would not have reached the bar. CPI and payroll days: 5 to 6 points and 0.10 to 0.13 R. All
three together: 3.5 points and 0.08 R, so a shift of 7 points or more in the T1 or stop rate on
event days as a whole would have shown, and did not.

## Also read

- **Each ticker alone** (60 comparisons, no correction, leads only): the big-range result shows on
  each ticker for FOMC days and for all three kinds together, and on QQQ for CPI days. One trade
  lead: on IWM the quarter mark was reached more often on FOMC days (+16 points in the fit period,
  z 2.0 and 2.2; +17 in the holdout).
- **How often the card produces a trade.** Fewer on payroll days: 1.23 trades per session date
  against 1.47 on other days (study cards; 1.28 against 1.55 on the official-daily cards), z -2.0
  and -2.1 in the fit period with the same sign in the holdout. A description, not one of the 20.
- **The range itself.** A ticker's session range averages 1.16 ATR on FOMC days against 0.88 on other
  days (median 1.05 against 0.79).

## What this means for the card

Nothing here supports printing different T1 or stop rates on event days. What the evidence does
support is a plain statement about the day: on an FOMC decision day the session's range reaches a
full ATR more than half the time, against a little over a quarter on an ordinary day. Every trade on
those days is filled hours before the statement; when in the day the extra range comes was not
measured. Whether an FOMC flag adds anything to the program's big-range model (round three, D1),
which already reads the premarket range, was tested afterwards: see the follow-on section below.

## Follow-on: does an event flag add to the program's own big-range model?

Asked after the results above were read. Rules: the addendum of `prereg.md`, committed before any
model was fit (commit `119a994`). The baseline is round three's model with its ten inputs at the
open (the experiment program's headline test 19), called through `round3.py`. Its printed line and
its five calibration bands were reproduced character for character on both builds before anything
else was scored. The test adds three flags to it (scheduled FOMC decision day, CPI day, NFP day),
walking forward by year, test years 2019 to 2026.

**By the frozen rule the flags do not add.** The gain is above zero in both periods on both builds,
and reaches 1.96 standard errors on one build only.

| Build | Period | Brier, baseline | Brier, with flags | Gain per date | Standard error | z |
|---|---|---|---|---|---|---|
| Study cards | 2019 to 2023 | 0.1871 | 0.1841 | +0.00260 | 0.00127 | +2.05 |
| Study cards | 2024 to 2026 | 0.1991 | 0.1972 | +0.00196 | 0.00181 | +1.08 |
| Official-daily cards | 2019 to 2023 | 0.1896 | 0.1879 | +0.00171 | 0.00115 | +1.49 |
| Official-daily cards | 2024 to 2026 | 0.1975 | 0.1954 | +0.00212 | 0.00166 | +1.28 |

**The premarket range already carries CPI and payroll days. It does not carry FOMC days.** What each
model predicted on 2024 to 2026 against what happened, per ticker session; the gap is actual less
predicted, in points, and the bar is the program's 5 points:

| Build | Days | Ticker sessions (dates) | Actual | Predicted without flags | Gap | Within 5 | Predicted with flags | Gap | Within 5 |
|---|---|---|---|---|---|---|---|---|---|
| Study cards | FOMC | 69 (23) | 52.2% | 30.0% | +22.2 | no | 60.8% | -8.7 | no |
| Study cards | CPI | 100 (34) | 36.0% | 45.3% | -9.3 | no | 46.8% | -10.8 | no |
| Study cards | NFP | 100 (34) | 39.0% | 40.6% | -1.6 | yes | 42.2% | -3.2 | yes |
| Study cards | Other | 1931 (645) | 28.0% | 32.2% | -4.2 | yes | 30.9% | -2.9 | yes |
| Official-daily cards | FOMC | 69 (23) | 52.2% | 30.0% | +22.2 | no | 57.8% | -5.6 | no |
| Official-daily cards | CPI | 101 (34) | 36.6% | 45.8% | -9.2 | no | 47.8% | -11.2 | no |
| Official-daily cards | NFP | 101 (34) | 39.6% | 40.7% | -1.1 | yes | 43.0% | -3.4 | yes |
| Official-daily cards | Other | 1933 (645) | 27.8% | 32.2% | -4.4 | yes | 30.9% | -3.1 | yes |

- Without the flags the model gives an FOMC day the odds of an ordinary day (30%, against 32% on
  other days), and the day was a big-range day 52% of the time: 22 points short. On 2019 to 2023 it
  was 39 and 33 points short (26% and 27% predicted against 65% and 61%). With the flags the gap on FOMC
  days is -9 and -6 points on 2024 to 2026 and +17 and +14 on 2019 to 2023. That is much closer and
  still outside the bar; with 23 dates the standard error of the 2024 to 2026 gap is about 9 points.
- On CPI days the model without flags already predicts 45%, and on payroll days 41%: the release
  is in the premarket range it reads. It was 9 points too high on CPI days on 2024 to 2026 and
  within 2 points on 2019 to 2023. The CPI and NFP flags do not help.
- Most of the gain is on FOMC days: +0.097 and +0.074 Brier on those days on 2019 to 2023 (z 2.8
  and 2.3), +0.051 and +0.050 on 2024 to 2026 (z 0.9 and 1.0). Other days gain a little (+0.0005 to
  +0.0010 per date). On CPI and payroll days the flagged model is worse (z -1.7 to -2.8 on 2019 to
  2023, below zero again on 2024 to 2026).
- **The FOMC flag alone**, a variant named in the addendum as a description: +0.00371 (z 3.05) and
  +0.00292 (z 2.74) on 2019 to 2023, +0.00188 and +0.00199 on 2024 to 2026 (z 1.0 and 1.2). It would
  meet the same rule on both builds. It was frozen as a description, so it is a lead and not a
  verdict.
- The flags do not mend the model's known fault, its top band (still 17 and 15 points too high on
  2024 to 2026). AUC goes from 0.673 to 0.690 and from 0.675 to 0.689.

So the calendar matters to this model for FOMC days only. The counted rate says the same thing with
no model: a ticker's session was a big-range day on 52% to 58% of FOMC days.

## What was not checked

- The 237 CPI and payroll dates were read off two archive pages through a web-fetch tool and typed
  in. They were cross-checked against ALFRED (read the same way) and, for 2025 and 2026, against the
  bureau's yearly schedules; only three of the releases themselves were opened. The FOMC dates were
  parsed from the downloaded pages and need no such caveat.
- What the ten extra dates in ALFRED's listings are (seven for CPI, three for the jobs report). They
  are not in the calendar.
- Price after 14:00 on FOMC days, minute by minute, and which trades were still open at the
  statement: the ledgers carry no exit minute, and this experiment walks no bars.
- Whether round four's recalibration of the big-range model behaves differently with an event flag,
  and the FOMC flag alone as a frozen test of its own (the follow-on below read it as a description).
- Other releases (PCE, PPI, GDP, retail sales, jobless claims, minutes, speeches). Days with those
  are among the "other days". The day before and the day after an event were not looked at.
- Releases that fell on a market holiday were not moved to the next session.
- Costs, fees and slippage: none anywhere.
- The production `economic_events` table was not read, fixed or changed by this experiment.

## Files

`2026-12-24-event-days/`: `prereg.md` (the frozen rules and the addendum), `events.csv` (the
calendar), `score.py`, `results/results.md` (every table, including the checks and the ticker split)
and `results/summary.json`; for the follow-on, `event_flag.py`, `results/event-flag.md` and
`results/event-flag.json`. Rerun from the repo root:

    python3 docs/superpowers/spikes/2026-12-24-event-days/score.py
    python3 docs/superpowers/spikes/2026-12-24-event-days/event_flag.py
