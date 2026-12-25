# Event days: do FOMC, CPI and payroll days change how the levels behave? Rules frozen before any run

**Written:** 2026-12-25 13:30Z, before any outcome was computed by event day.
**Asked for by:** the research program. Entry 17 of the experiment log left this test out because
the stored events table was not fit to test on.
**Kind:** SPIKE. Analysis only. No production write, deploy, spec or card change.

## What had been looked at before this file was written, stated plainly

- The columns of the committed ledgers, their row counts, and three facts about all trades together:
  every fill is within 120 minutes of the open (production takes no entry after 11:30 ET),
  3,542 of 3,609 trades (study build) and 3,761 of 3,835 (official-daily build) have the 0.25 ATR
  mark ahead of the fill, and about 30% of ticker sessions have a range of 1 ATR or more.
- Which calendar dates are session dates in each build (to count event days, below).
- No outcome, and no count of trades, had been split by event day.

## The question

The 09:25 brief prints a trigger, a stop and targets T1 to T3 for SPY, QQQ and IWM. Do those levels
behave differently on days with a scheduled macro release?
- **FOMC day:** the last day of a scheduled FOMC meeting. The statement comes at 14:00 ET.
- **CPI day:** the day the Consumer Price Index is released, 08:30 ET.
- **NFP day:** the day the Employment Situation (nonfarm payrolls) is released, 08:30 ET.
- **Any event:** a day that is at least one of the three.

No direction is assumed and every test is two-sided. What one might expect: on CPI and NFP days the
number lands before the card is printed, so the premarket levels already hold the first reaction and
the day may be wider than usual; on FOMC days the morning may wait for 14:00 and the range may come
late, after every fill.

## The calendar: `events.csv`

Columns: `date`, `kind` (FOMC, CPI, NFP), `scheduled` (yes or no), `source_url`. 323 rows,
2017-01-01 to 2026-12-07. The production table `economic_events` is not used anywhere.

**FOMC, from the Federal Reserve's own pages** (downloaded and parsed, not typed in):
`federalreserve.gov/monetarypolicy/fomchistorical2017.htm` to `fomchistorical2020.htm` for 2017 to
2020 and `fomccalendars.htm` for 2021 to 2026. The decision day is the last day of each scheduled
meeting. For every scheduled meeting the statement the page links to is dated that same day (checked
by program for all 78). The 2026 meeting of December 8 to 9 is after the data ends and is left out.

Every row those pages list that is not a scheduled meeting is recorded with `scheduled=no`, dated by
the statement the page links for it: 2019-10-11 (unscheduled meeting of October 4), 2020-03-03
(unscheduled meeting of March 2; the cut was announced on the 3rd), 2020-03-15 (unscheduled, a
Sunday), 2020-03-19, 2020-03-23, 2020-03-31, 2020-08-27 and 2025-08-22 (notation votes). The
scheduled meeting of 2020-03-17 to 18 was cancelled and has no row.

**CPI and NFP, from the Bureau of Labor Statistics.** The source is the bureau's archive of its own
news releases, `bls.gov/bls/news-release/cpi.htm` and `bls.gov/bls/news-release/empsit.htm`, where
each release's file name carries its release date (for example `cpi_10242025.htm`). The bureau's
site refuses plain downloads, so these two pages were read through a web-fetch tool and the dates
typed into a list. That step can introduce errors, so it was checked three ways:
1. Every date was compared by program with the ALFRED release-date listing of the St. Louis Fed
   (release 10 for CPI, release 50 for the Employment Situation), read the same way. All 118 CPI and
   119 NFP dates are in ALFRED. ALFRED carries ten more dates that the bureau's archive does not list
   as a release (2017-02-13, 2019-02-11, 2020-02-11, 2021-02-08, 2022-02-08, 2023-02-10, 2024-02-09
   for release 10; 2020-05-11, 2024-01-10, 2024-08-21 for release 50); they are not in the calendar.
   What those ten dates are was not looked up.
2. 2025 and 2026 were also compared with the bureau's yearly schedules
   (`bls.gov/schedule/2025/home.htm`, `bls.gov/schedule/2026/home.htm`). They agree.
3. Three releases moved by the 2025 shutdown were opened and their own embargo lines read:
   `cpi_10242025.htm` (Friday, October 24, 2025), `empsit_12162025.htm` (Tuesday, December 16, 2025)
   and `empsit_02112026.htm` (Wednesday, February 11, 2026).

**What the 2025 shutdown did, as the bureau's pages say it.** No October 2025 Employment Situation
release and no October 2025 CPI release were published. The September 2025 CPI came on 2025-10-24,
the September 2025 jobs report on 2025-11-20, the November 2025 jobs report on 2025-12-16 and the
November 2025 CPI on 2025-12-18. So 2025 has 11 CPI days and 11 NFP days. Nothing was filled in by
rule. The January 2026 jobs report came on Wednesday 2026-02-11 and the January 2026 CPI on Friday
2026-02-13.

**Counts per year** (scheduled FOMC / unscheduled rows / CPI / NFP): 2017 8/0/12/12, 2018 8/0/12/12,
2019 8/1/12/12, 2020 7/6/12/12, 2021 8/0/12/12, 2022 8/0/12/12, 2023 8/0/12/12, 2024 8/0/12/12,
2025 8/1/11/11, 2026 7/0/11/12 (to 2026-12-07; the November 2026 CPI came on December 10, after the
data ends). Totals: 78 scheduled FOMC days, 8 unscheduled rows, 118 CPI days, 119 NFP days.

**Sanity checks run on the file:** every date is inside the range; every date is a weekday except
the unscheduled 2020-03-15; scheduled FOMC days are 75 Wednesdays and 3 Thursdays; NFP days are 113
Fridays, 4 Thursdays, 1 Tuesday and 1 Wednesday; CPI days are 28 Tuesdays, 48 Wednesdays, 25
Thursdays and 17 Fridays; six dates are both a CPI day and an FOMC day (2017-03-15, 2017-06-14,
2017-12-13, 2019-12-11, 2020-06-10, 2024-06-12). `score.py` reruns these checks and prints them.

**Event dates that are not sessions.** Five releases came on Good Friday with the market closed
(CPI 2017-04-14 and 2020-04-10; NFP 2021-04-02, 2023-04-07 and 2026-04-03). They have no trades and
are not moved to the next session. The study build also has no card for two CPI days (2020-11-12,
2021-04-13). Event session dates: FOMC 55 in the fit period and 23 in the holdout; CPI 80 (study) or
82 (official-daily) and 34; NFP 82 and 34.

## Data

The committed ledgers of the experiment program, both builds of the cards, not rebuilt:
- study build: `2026-12-21-experiment-program/ledgers/` (3,609 trades);
- official-daily build: `2026-12-21-experiment-program/official-daily/ledgers/` (3,835 trades).
Files used: `trades.csv.gz` (one row per production trade: confirmed close, day-type filter,
structural stop, ratchet exit), `levels.csv.gz` (the 0.25 ATR mark), `days.csv.gz` (the sessions) and
`daylevel.csv.gz` (the session's range). SPY, QQQ, IWM, 2017-01-03 to 2026-12-07, unadjusted
one-minute bars. **No costs, fees or slippage anywhere: this is about price on the chart.**
This is a re-scoring of those ledgers by date. No entry or exit is simulated and no bar is walked.

## Groups

For each build, over that build's session dates:
- **Event days** of a kind: session dates with a `scheduled=yes` row of that kind. A date that is
  both a CPI day and an FOMC day counts in each of those two tests and once in "any event".
- **Other days**, the same for all four comparisons: session dates with no row in `events.csv` at
  all.
- Dates with a `scheduled=no` row are in neither group.

## Outcomes

| # | Outcome | Exactly |
|---|---|---|
| 1 | T1 reached | `reach_t1`: T1 is touched on or before the bar of the first stop. A trade with no T1 ahead of its fill counts as not reached (4 trades). |
| 2 | Stopped out | `stopped`: the trade ends at its first, structural stop, before any target has moved the stop. |
| 3 | R per trade | `r`: the result in stop distances under production's ratchet exit (stop to the fill at T1, to the target before at each later target, else the close). |
| 4 | First quarter mark reached | The mark 0.25 ATR past the trigger is touched on or before the bar of the first stop (`levels.csv.gz`, level `M025`, column `reached`). Only trades whose fill is short of that mark. |
| 5 | Big-range day | Per ticker and session: the session's range is 1 ATR or more (`daylevel.csv.gz`, `range_atr >= 1.0`), the program's own definition (round three, D1). |

Hit rates and price outcomes are reported first; R is the third outcome and is never the headline.

## The statistic

A day's trades are not independent, so the unit is the session date, as in the program's `score.py`
(`per_date_mean`, then the standard error over dates).
- Outcomes 1 to 4: a date's value is the mean of the outcome over that date's trades, all three
  tickers together. A date with no trade has no value.
- Outcome 5: a date's value is the share of that date's ticker sessions with a big range.
- **Difference** = mean over event dates less mean over other dates. **Standard error** = the square
  root of the two groups' squared standard errors, each the standard deviation of its date values
  over the square root of its number of dates. z = difference over standard error.

The plain per-trade rates and the trade counts are printed beside every test. They can differ a
little from the per-date difference, which gives every date the same weight.

## Periods

**Fit period: 2017 to 2023. Holdout: 2024 to 2026** (the data ends 2026-12-07).

## The tests: 20 headline tests

Four comparisons (FOMC, CPI, NFP, any event) by five outcomes, on each build.

| | T1 reached | Stopped out | R per trade | Quarter mark | Big-range day |
|---|---|---|---|---|---|
| FOMC | 1 | 2 | 3 | 4 | 5 |
| CPI | 6 | 7 | 8 | 9 | 10 |
| NFP | 11 | 12 | 13 | 14 | 15 |
| Any event | 16 | 17 | 18 | 19 | 20 |

**A result holds** only if, on **both** builds, the event-less-other difference is at least 1.96
standard errors from zero in the fit period, has the same sign on the two builds, and has that same
sign in the holdout. A holdout difference of exactly zero, or one that cannot be computed, does not
hold.

**Holm at 5%** over the 20 headline tests, on the two-sided p-value of the fit-period z, per build.
A test passes Holm only if it passes on both builds.

**Year by year:** for every test and build, the sign of the difference in each year 2017 to 2026
(event dates of that year less other dates of that year), and in how many years it is positive.

## Also read, as descriptions (no verdict)

1. All ten years together: the difference and its z.
2. Two checks on the method, fit period: the same 20 differences against every other session date
   (other kinds' event days and unscheduled dates included); and the per-trade difference with a
   standard error clustered by date. The verdict uses the frozen statistic above, not these.
3. How many trades the card produces per session date, and R per session date (dates with no trade
   count as zero), on event days against other days.
4. The first mark ahead of the fill (`reach_m1`, the program's "first mark"), and the mean and
   median session range in ATR.
5. The 20 tests for each ticker on its own. A single ticker's result is a lead, not a finding.
6. **FOMC days by fill time, before or after 14:00 ET.** Known before scoring: production takes no
   entry after 11:30 ET, so every FOMC-day trade fills before the statement and the split has one
   side. The counts are printed to show it. In its place, one reading the ledger does
   carry: R under the ratchet less R when a trade with no target yet is closed 120 minutes after
   its fill (`r_e120_none`; at the latest 13:30 ET, before the statement). On FOMC days against other
   days this says whether holding an undecided trade into the statement helps or hurts.

## What this cannot say

- What price does after 14:00 on FOMC days, minute by minute: the ledgers carry no exit minute.
- Anything about entries the card did not take, or about the levels on days with no trade, beyond
  outcome 5.
- Other releases (PCE, PPI, GDP, retail sales, jobless claims, Fed speeches, minutes) are not in the
  calendar; days with those are among the "other days".
- With about 8 FOMC days a year the FOMC tests are small: 55 fit dates and 23 holdout dates before
  dates with no trade are dropped. The standard error is printed with every test so the size of
  effect that could have been missed can be read off.

## Run

    python3 docs/superpowers/spikes/2026-12-24-event-days/score.py

from the repo root, pandas and numpy only, writing `results/results.md` and `results/summary.json`.

---

# Addendum: does an event flag add to the program's own big-range model? Frozen before any model was fit

**Written:** 2026-12-25, after the results of the 20 tests above had been read, and before any model
of this addendum was fit, the baseline included. Nothing above this line was changed. The commit
that adds this section carries the time.
**Asked for by:** the research program, after reading those results.

## Why

The one result that held is about the day: FOMC days, and more weakly CPI days, are big-range days
more often. Round three of the experiment program (D1) already predicts a big-range day from what is
known at the open, the premarket range included. A number released at 08:30 moves the premarket, so
that model may already carry CPI and payroll days. The FOMC statement comes at 14:00 and moves no
premarket. The question: does the calendar add anything to that model?

## What was known before this was written

- The 20 results above, on both builds.
- Round three's and round four's printed results for the big-range model on both builds, read from
  the committed results files (gain over the base rate +0.0170 and +0.0176; top calibration band off
  by 16.7 and 16.4 points on 2024 to 2026).
- No model had been fit in this experiment, by its author, on either build.

## The baseline, unchanged

Round three, D1, inputs at the open: headline test 19 of the experiment program, the model round
four tried to recalibrate. One row per ticker and session (`daylevel.csv.gz`); outcome: the session's
range is 1 ATR or more. A logistic regression on ten inputs known at 09:30 (`gap_atr`, `abs_gap_atr`,
`pre_range_atr`, `open_pos`, `prior_range_atr`, `vix_prev`, `dow_mon`, `dow_fri`, `is_iwm`,
`is_qqq`), standardised, missing values set to the training median with a flag. Walk-forward: each
test year 2019 to 2026 is predicted by a model fitted only on the years before it. It is called
through `round3.py`'s own `day_frame`, `walk` and `AT_OPEN`, not written again.

**Reproduction gate.** Before any flag is scored, the script recomputes round three's printed line
for test 19 (base rate, AUC, both Brier scores, the gain with its z, the gain on 2024 to 2026) and
its five calibration bands on 2024 to 2026, on both builds, and compares them character for
character with the committed results files. If anything differs the script stops and says so. No
other model takes the baseline's place.

## The model with flags

The same ten inputs and three more, from `events.csv`: the session date is a scheduled FOMC decision
day; a CPI day; an NFP day. Dates with a `scheduled=no` row carry no flag. Same fit, same
walk-forward, and every row is scored, as in round three.

## The measure, and what "adds" means

Brier gain = the baseline's squared error less the flagged model's, averaged per session date (a
date's tickers first), with the standard error over dates: the method of `brier_gain` in the
program's `score.py`. Reported for **2019 to 2023** and for **2024 to 2026** separately, on both
builds; 2019 to 2026 together is printed as a description.

**The flags add** only if, on **both** builds, the gain is at least 1.96 standard errors above zero
on 2019 to 2023 and is above zero on 2024 to 2026. This is one test, number 21 of this experiment.

## The calibration check

On 2024 to 2026, for four groups of ticker sessions (FOMC days, CPI days, NFP days, and other days,
grouped as in the tests above: scheduled days of the kind, and dates with no row in the calendar),
with the flags and without: the mean predicted probability, the actual big-range rate, and the gap
between them in points. A group is **within the bar** when the gap is 5 points or less either way,
the program's bar for printing a number on the card. The raw predictions are used, with no
recalibration. The standard error of each gap over dates is printed beside it: the FOMC group is 23
dates and 69 ticker sessions, so its gap is a rough number.

## Also read, as descriptions (no verdict)

1. The program's five calibration bands on 2024 to 2026 for both models.
2. Where any gain comes from: the gain on FOMC days, CPI days, NFP days and other days, each period.
3. Two variants: the baseline with the FOMC flag alone; and the three flags added to round three's
   inputs at 09:35 (headline test 20's model).
4. The AUC of both models, and the flags' standardised weights in a fit on all years.

## What this cannot say

- Whether round four's recalibration would behave differently with the flags: it is not rerun.
- Anything about direction, or about when in the session the range comes.

## Run

    python3 docs/superpowers/spikes/2026-12-24-event-days/event_flag.py

from the repo root, with pandas, numpy and scikit-learn (what `round3.py` uses), writing
`results/event-flag.md` and `results/event-flag.json`.
