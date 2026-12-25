# Level study: the experiment log

One entry per experiment, oldest first, so the history can be read in one place. Each entry says what
was asked, what came out, and where the frozen rules, scripts, trade lists and results are. All of it
is analysis on history: SPY, QQQ, IWM, one-minute unadjusted bars, 2017-01-03 to 2026-12-07, the 09:25
cards unless stated. No costs anywhere. Nothing here changed the brief, the monitor or any stored row.

Paths are under `docs/superpowers/spikes/`. Every folder holds a `prereg.md` (rules written before the
run) where one is named, the scripts, gzipped ledgers with `SHA256SUMS`, and a `results/` folder.

Validation rule for this program (owner, 2026-12-19 and 2026-12-21): validate on history with
walk-forward and a holdout. Never wait for future sessions to decide.

| # | Date | Experiment | Note |
|---|---|---|---|
| 1 | 2026-12-08 | Phase 2 experiments on the full history | `2026-12-08-level-study-experiments.md` |
| 2 | 2026-12-10 | Replayable signal exits | `2026-12-10-replayable-signal-exits.md` |
| 3 | 2026-12-11 | Stops and cohorts | `2026-12-08-level-study-experiments/stops-and-cohorts-2026-12-11.md` |
| 4 | 2026-12-13 | A fairer yardstick (round two) | `2026-12-13-fairer-yardstick.md` |
| 5 | 2026-12-13 | Untested pathways (eight experiments) | `2026-12-13-untested-pathways.md` |
| 6 | 2026-12-13 | The next intraday round | `2026-12-13-next-round.md` |
| 7 | 2026-12-13 | T1 reach across every variant | `2026-12-13-t1-reach.md` |
| 8 | 2026-12-13 | Strat lead, tracked forward nightly | `2026-12-13-t1-reach/strat-lead.md` |
| 9 | 2026-12-14 | T1, T2, T3 reach by ticker and block | `2026-12-14-rung-reach.md` |
| 10 | 2026-12-19 | Ticker walk-forward (SPY and QQQ against IWM) | `2026-12-19-ticker-walk-forward.md` |
| 11 | 2026-12-19 | A strategy for IWM | `2026-12-19-iwm-strategy.md` |
| 12 | 2026-12-19 | Target census from the open | `2026-12-19-target-census.md` |
| 13 | 2026-12-21 | Card at 09:29 against 09:25, and quarter-ATR marks | `2026-12-21-card-time-and-quarter-atr.md` |
| 14 | 2026-12-21 | Follow-through after a touch | `2026-12-21-follow-through.md` |
| 15 | 2026-12-21 | November 2026 on the 09:25, 09:29 and live cards | `2026-12-21-november-card-check.md` |
| 16 | 2026-12-21 | Experiment program: rates, predictability, stop-outs, stops, distances | `2026-12-21-experiment-program.md` |
| 17 | 2026-12-21 | IWM's far targets and up side; side, index-agreement, gap, VIX and opening rules on all three | `2026-12-21-iwm-far-targets.md` |
| 18 | 2026-12-22 | Indicators minute by minute and by timeframe (RSI, EMAs, VWAP, MACD, volume; 1, 5, 15, 30 minute) | `2026-12-22-indicator-study.md` |
| 19 | 2026-12-25 | Event days: FOMC, CPI and payroll days against all other days | `2026-12-24-event-days.md` |

Entries 1 to 5 are summarised in their own notes. Entries 6 to 19 follow.

## 6. The next intraday round (2026-12-13)

**Asked:** exits, stops and filters on production's trades under frozen pass rules, five blocks of 499
dates, Holm across everything.
**Result:** 65 verdict rows, 53 could be judged, none passes Holm. One passes its own rule: leaving
IWM out (kept +0.108 against dropped -0.006 R per trade, z 2.32). A defect was found and fixed in the
study code: 12 of 3,609 trades carried a target at or behind the fill. The monitor's with-stop window
moved the share stopped from 48.0% to 47.5%.
**Files:** `2026-12-13-next-round/` (`prereg.md`, `sim3.py`, `evaluate3.py`, `data/`, `results/`).

## 7. T1 reach across every variant (2026-12-13)

**Asked:** rank every variant by how often T1 is reached, manage for the hit, say what it costs.
**Result:** 379,893 trades over 93 trade lists. 117 variants, 102 could be judged, 55 pass the reach
rule, none passes Holm. Production reaches T1 on 34% of trades (38 / 34 / 33 / 35 / 34 by block).
Entries read from Strat bars reach it about half the time. The 15 minute any-brief-level Strat entry
taken out at T2 was the lead (+0.23 to +0.25 R per day, about level with production in ATR per day).
**Files:** `2026-12-13-t1-reach/` (`prereg.md`, `hits.py`, `evaluate_hits.py`, `ledgers/`, `results/`).

## 8. Strat lead, tracked forward (from 2026-12-13)

**Asked:** track the Strat lead beside production on each new session.
**Result:** runs nightly through `2026-12-08-level-study-experiments/forward.sh`; cumulative file
`2026-12-13-t1-reach/strat-lead.md` with its trade list. It is a record, not a test: history decides.

## 9. T1, T2, T3 reach by ticker and block (2026-12-14)

**Result:** 51,025 trades. Production reaches T1 / T2 / T3 on 35% / 7% / 1% of trades. Strat entries
about 50% / 18% / 6%. The prior-month 50% cluster 55% / 25% / 12%. The three tickers do not differ.
**Files:** `2026-12-14-rung-reach/` (`prereg.md`, `rungs.py`, `ledgers/rungs.csv.gz`, `results/`).

## 10. Ticker walk-forward (2026-12-19)

**Asked:** is trading SPY and QQQ without IWM better, judged on history year by year.
**Result:** "drop the worst ticker so far" picks IWM in every year 2018 to 2026. Kept +0.087 against
dropped -0.010 R per trade (z 2.29), ahead in 8 of 9 years, p 0.011 against a Holm bar of 0.0083: it
does not pass. R per day barely moves (+0.006, standard error 0.020).
**Files:** `2026-12-19-ticker-walk-forward/` (`prereg.md`, `walk_forward.py`, `results/`).

## 11. A strategy for IWM (2026-12-19)

**Result:** IWM is stopped as often as the others (37% against 38%); its winners are smaller. 12 of 375
cells hold on IWM, all from one family: a Strat entry at any brief level, entered on the break. The
best is the 5 minute 2-2 reversal under the ratchet (+0.084 R per trade, z 3.2). None passes Holm;
walking forward it is ahead in 4 of 8 years.
**Files:** `2026-12-19-iwm-strategy/` (`prereg.md`, `iwm.py`, `results/`).

## 12. Target census from the open (2026-12-19)

**Asked:** forget R. From the 09:30 open, which levels does price reach by the close.
**Result:** the trigger on 61% to 69% of days it is ahead of the open. T1 on about 20% of days per
side (IWM / QQQ / SPY: 20 / 19 / 20 up, 22 / 20 / 20 down), on either side 34% / 31% / 30% of days.
T2 5% to 6%. T3 0% to 4%. ATR guides: 0.5 ATR 20% to 24%, 1.0 ATR 8% to 9%. Structural levels by
distance from the open: under 0.25 ATR about 80%, 0.25 to 0.50 about 50%, 0.50 to 1.00 about 22%, over
1.00 ATR 1% to 2%. Median travel from the open is 0.35 ATR each way; T1 sits about 0.7 ATR away. IWM's
levels are hit as often as the others'.
**Files:** `2026-12-19-target-census/` (`prereg.md`, `census.py`, `ledgers/`, `results/`).

## 13. Card at 09:29, and quarter-ATR marks (2026-12-21)

**Asked:** does printing the card at 09:29 change how often levels are hit; is the 0.25 ATR mark hit
more than the 0.5; how far does price continue.
**Result:** the 09:29 card differs from the 09:25 card on few days (trigger on 4% to 8% of days by a
median 0.02 ATR) and the hit rates do not move (T1 on either side 34.0% to 33.8% IWM, 31.4% to 31.3%
QQQ, 30.3% to 30.1% SPY). Marks beyond the premarket high or low: 0.25 ATR on 56% / 54% / 52% of
days, 0.50 on 37% / 36% / 34%, 0.75 on 21%, 1.00 on 12%. After a trigger is hit the median further
travel is 0.27 to 0.32 ATR and the opposite trigger is hit later on 33% to 38% of those days.
**Files:** `2026-12-21-card-time-and-quarter-atr/` (`prereg.md`, `study.py`, `ledgers/`, `results/`).

## 14. Follow-through after a touch (2026-12-21)

**Asked:** a touch that reverses is worthless; which levels and entries lead to real runs. Fit 2017
to 2023, holdout 2024 to 2026, walk-forward by year, Holm.
**Result:** after the first touch of any level price is beyond it later about half the time (46% to
57% at 5, 15, 30, 60 minutes and the close). 70% of trigger touches close back through the trigger
within five minutes; 12% become a real run. A confirmed entry does: production's close 25%, a 5 minute
2-2 beyond the trigger 32%, a 15 minute 2-2 36% on the holdout, in every year, passing Holm. No exit
beats the ratchet on the holdout; out at the first quarter mark wins on 66% of trades and earns less.
No filter holds on R; FTFC reversed. Walking forward, each level's hit rate from earlier years lands
within 1 to 4 points of the next year.
Follow-up the same day: the 2-2 entries traded with production's stop and ratchet reach T1 on 29% of
trades against 35% for production and earn no more R per day (holdout -0.080 and -0.106 against
production); walking forward they are ahead in 0 of 8 years. The entry result does not carry over.
Each quarter mark's rate of being reached before the stop, all years: 63.8% (0.25 ATR), 35.9% (0.50),
18.5% (0.75), 9.1% (1.00); the three tickers within 2 points. The draft card spec (pull request #2233)
was amended with the first two as marks beside T1.
**Files:** `2026-12-21-follow-through/` (`prereg.md` with its addendum, `follow.py`, `score.py`,
`entries_r.py`, `frozen.json`, `ledgers/`, `results/`).

## 15. November 2026 on three cards (2026-12-21)

**Asked:** check the 09:29 card result against what happened in November 2026, and against the card
that was live.
**Result:** the 09:29 card changes one production trade in 20 sessions (QQQ 11-23 becomes a call
trade, -0.28 R; 37 trades and +18.89 R against 36 and +19.17; target hits identical at 18 / 2 / 1).
The 5 minute 2-2 list loses one entry; the prior-month 50% cluster entries are identical. The live
09:20 card exists from 11-17 (9 sessions): its trigger equals the rebuilds to the cent on 24 of 54
sides and is more than 0.15 ATR away on 6; production's rules on it give 11 trades and -0.97 R
against 12 and +2.77 on the 09:25 rebuild, one trade (QQQ 11-20 put, +3.47 R) making the difference.
The cause of the gap between the live card and the rebuild was not checked.
**Files:** `2026-12-21-november-card-check/` (`prereg.md`, `november.py`, `ledgers/`, `results/`).

Follow-up to entry 15, the same day: the gap between the live card and the rebuild is the daily bars,
not the clock. The study derives the daily close from the last minute bar; production uses the
official daily bar, and so filters stale premarket prints at the official close that the study keeps.
A rebuild on official daily bars reproduces 52 of 53 live T1s. Over 2025-07 to 2026-12 the study's
T1 rate is 36.6% against 37.4% on official-daily cards (`2026-12-21-november-card-check/results/daily-source.md`).

## 16. Experiment program (2026-12-21)

**Asked:** serious experiments across several hypotheses, walk-forward, before any spec: better
rates, predictability, stop-out advice, stops, distances.
**Result:** 27 headline tests in four rounds, 15 hold, 14 pass Holm, all about knowing the odds.
Whether a level is reached is set by its distance against the stop's (Brier 0.164 for a flat rate,
0.151 for the distance model); from the open by its distance from the open (0.137 to 0.125). At the
fill trades sort into thirds that stop out 23%, 38% and 52% of the time; 15 minutes in the bands run
7% to 69%. A big-range day can be seen from the premarket range (16% to 48%); its direction cannot.
Nothing that acts on the predictions beats production: seven stop distances, three clamps, fourteen
leave-early rules, fourteen skip rules, model-chosen targets and model-advised exits all earn less
or the same. Which trade makes money is not predictable.
**Files:** `2026-12-21-experiment-program/` (`prereg.md`, `build.py`, `score.py`, `score2.py`,
`round3.py`, `ledgers/`, `results/`).

Rounds five and six, the same day. Each ticker and side on its own: 27 walk-forward comparisons of
stops, leave-early rules and skip rules, none holds; no ticker needs its own model. IWM's levels sit
where the others' do; its far T1s are reached half as often (7% against 12% and 13%) and its winners
give more back (+0.85 R against +1.16 and +1.12 after T1). The whole program rerun on cards built
from the official daily bars (3,835 trades against 3,609): 26 of 27 verdicts unchanged, T1 rate 34.3%
against 34.5% (`2026-12-21-experiment-program/official-daily/`).

## 17. IWM's far targets and up side, and more on QQQ and SPY (2026-12-21)

**Asked:** test the two IWM leads properly, and run whatever else can be run on SPY and QQQ.
**Result:** 21 rules and a walk-forward choice per ticker on both builds of the cards, 66 tests,
none holds. Dropping IWM's far-target trades changes nothing (+0.000 R per day): a far target is a
wrong number on the card, not a losing trade. Dropping IWM's up side adds 0.009 (z 0.8). QQQ's result
is its up side (without it -0.041 R per day, z -2.9). Splitting by gap, VIX or the opening drive
costs on QQQ and SPY. When both other indexes are beyond their own trigger at the fill, T1 is
reached 38% of the time against 32% when neither is (8 of 10 years); as a rule it loses and as a
model input it adds nothing. Event days were not run: the stored events file is not fit to test on.
**Files:** `2026-12-21-iwm-far-targets/` (`prereg.md`, `tickers.py`, `ledgers/`, `results/`).

## 18. Indicators minute by minute and by timeframe (2026-12-22)

**Asked:** what are the indicators doing before stop-outs, missed targets and targets reached; any
abnormal patterns; 1, 5, 15 and 30 minute charts.
**Result:** 32 readings by 4 outcomes; 19 hold on both periods and both builds, 10 pass Holm, all of
them 1 minute readings, VWAP or volume, and all against stop-outs or T1. 1 minute RSI 76 or more at
the fill: stopped 30%, T1 44%; under 63: 46% and 27%. None adds to a distance-only model and all
together make the 20-reading model worse: a hot reading is what a market that has already moved looks
like. Nothing predicts the next 30 minutes (direction called right 50.4%). The 5, 15 and 30 minute
charts hold for nothing. In-trade warning signs are real (back through VWAP at 5 minutes: 59% stopped
against 34%) and add nothing beside where price stands. RSI at 80 or more is a better entry on hit
rates. The monitor's relative volume is inflated in the first ten minutes by premarket bars.
**Files:** `2026-12-22-indicator-study/` (`prereg.md`, `build.py`, `score.py`, `ledgers/`,
`results/` with `paths.png`).

## 19. Event days: FOMC, CPI and payroll days (2026-12-25)

**Asked:** do scheduled macro days change how the levels behave: T1 reached, stopped out, R, the
first quarter mark, and whether the day is a big-range day, on FOMC decision days, CPI days and
payroll days against all other days. Entry 17 could not run it on the stored events table.
**Result:** a clean calendar was built first from the Federal Reserve's meeting pages and the BLS
release archive, checked against ALFRED: 78 scheduled FOMC days, 118 CPI days and 119 payroll days
(2025 has 11 and 11: the shutdown). 20 tests, fit 2017 to 2023, holdout 2024 to 2026, both builds,
per session date. Three hold and all three are about the day, not the levels: a ticker's session is
a big-range day on 58% of FOMC days against 28% of other days (holdout 52% against 28%; passes Holm),
on 41% of CPI days (holds, does not pass Holm) and on 42% of all event days (passes Holm). None of
the 16 tests on trades holds. FOMC-day trades stopped out more in the fit period (56% against 40%,
z 2.3 and 2.8) and less in the holdout. CPI days reached T1 more often in all ten years (40% against
34%) with z 1.9 and 1.8, short of the bar. R shows nothing. No trade fills after the 14:00
statement: production takes no entry after 11:30.
**Files:** `2026-12-24-event-days/` (`prereg.md`, `events.csv`, `score.py`, `event_flag.py`,
`results/`).

Follow-on, the same day: do FOMC, CPI and payroll flags add to round three's big-range model (the
program's test 19, reproduced to the printed digit on both builds first)? By the frozen rule, no:
the Brier gain is above zero in both periods on both builds (+0.0026 and +0.0017 on 2019 to 2023,
+0.0020 and +0.0021 on 2024 to 2026) and reaches 1.96 standard errors on one build only (z 2.05 and
1.49). The premarket range already carries CPI and payroll days (the model predicts 45% and 41% on
them without any flag) and does not carry FOMC days: it predicts 30% against an actual 52% on 2024
to 2026, and 58% to 61% with the flags. Most of the gain is on FOMC days. The FOMC flag alone, read
as a description, has z 3.05 and 2.74 on 2019 to 2023 and stays above zero after: a lead. No group
of event days is within the 5 point bar with or without the flags except payroll days.
