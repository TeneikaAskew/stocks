# Track signal-stops: what stop and exit should a signal-monitor fire carry?

Folder: `/tmp/claude-0/s/510220333166/scratchpad/lab/signal-stops/`. Every number below is printed by a script in this folder
(`ss.py` simulation, `analyze.py` tables, `digest.py`, `extras.py`, `slippage.py`, `parity_exit.py`; outputs in `out_*.txt` and the CSVs).

## Short answer

1. **No stop and no exit makes these fires profitable.** On ten years of replayed production fires the current behaviour
   (percent target + time stop, no stop) earns +0.0019% per fire before costs and **-0.0021% after a 1 cent round trip
   (z -0.5)**. Across 16 stop rules x 7 exits = 112 variants the best one is +0.0033% (z 1.0); none reaches z 2, and with 112
   tries the bar is about z 3.3. A stop cannot fix the signal, because there is no directional edge to protect.
2. **The nearest-level stop (the approved spec's rule) is too tight.** Its median distance is 0.09 ATR (0.13% of price); 61% of
   fires are stopped inside the monitor's own 30 to 35 minute window, 79% by the close, and **33% of all fires are stopped within
   3 minutes** (median time to stop: 3 minutes). Requiring the level to be at least 0.16 ATR away cuts that to 22% / 52% and 1%.
3. **A wider stop does not earn more either.** Mean result per fire is flat across every stop distance (all paired differences
   against "no stop" under the monitor's exit are within +-0.0025% and |z| < 1.3). The best distance by year jumps across the whole
   grid (0.10, 0.16, 0.25, 0.35, 0.50, 0.75 ATR all win at least one year): that is noise, not a parameter.
4. **A stop is worth having as risk control only.** With no stop the worst session of the ten years costs 15.3 ATR across its 15
   fires (13 of them lost more than 1 ATR each); with a 0.25 ATR stop the worst session is 3.9 ATR, in every one of the ten years the worst
   day and the 5th-percentile day are better, and the mean per day does not get worse (-0.059 vs -0.046 ATR).
5. **Recommendation:** if a fire is to carry a stop, use a fixed distance in daily ATR (about 0.25 ATR, about 0.37% of price),
   keep the monitor's target and time stop, and describe it as a loss limit, not as an edge. Do not ship the nearest-level stop
   as is. Do not score fires in R against a nearest-level stop: 32% of those stops are closer than 0.05 ATR, so R is dominated by
   a few fires with a near-zero denominator.

## Fire sets used

| Tag | What | Fires simulated | Sessions | Window |
|---|---|---|---|---|
| `hist` (primary) | Fires track `fires.parquet`: production rules replayed, first 5 signals per ticker per session (the monitor's daily cap). 95% of them are in 09:30 to 09:44 | 35,034 | 2,471 | 2017-01-03 to 2026-11-18 |
| `unc` | Fires track `signals_uncapped.parquet`: every bar the entry rules flag, 09:30 until the monitor's window rolls (about 11:10) | 338,876 | 2,471 | same |
| `gate` | From `unc`: first 5 signals of each direction per ticker-session (the fires README's live-like sample) | 67,856 | 2,471 | same |
| `own` | My own independent set: mean-reversion conditions on production indicators, every regular-session bar, one fire per ticker per 30 minutes, spread evenly over the day (`gen_fires.py`) | 84,786 | 2,471 | same |
| `live` | The real monitor fires | 3,157 | 139 | 2026-05-01 to 2026-11-18 |

The fires track finished in time (READY at 06:31 ET), so its history is the primary set. Its README states the limits and I repeat
them because they bound every conclusion here: `fires.parquet` reproduces only 37.5% of live fires within one minute (the live
monitor takes about 5 fires of one direction per ticker-session; the offline replay has no direction gate), while 93.3% of live
fires inside the covered window sit on a signal in `signals_uncapped`. That is why I ran four historical sets and the live set, and
report where they agree and where they do not. The census maps cover 2017-01-03 to 2026-11-18, so fires of 2015, 2016 and after
2026-11-18 are dropped (9,960 of 45,000 in `hist`; 315 of 3,506 live fires, plus 34 live fires before 09:29).
My own set: 85% of live fires have one of my eligible bars within a minute in the same direction, but the conditions are true on
about 41% of all regular-session bars, so that figure is weak evidence of parity; after thinning, 15.5% match.

## Method (same for every set)

- Entry at the open of the next regular-session bar after the signal bar. Level map = the day's 09:25 census (`levels` + `extra`),
  ATR = the census prior-session daily ATR, signal bar high/low, brief structural stop of that side. Nothing later than the entry
  open is used to place a stop or target.
- A bar that touches stop and target counts as the stop; a gap through the stop fills at that bar's open. Isolated bad-print
  wicks clipped with the prior study's rule (`prior/cleanbars.py`).
- Stops: none; nearest level on the losing side (`lvl`); nearest level at least f x ATR away (`lvl_f`, f = 0.10, 0.16, 0.25, 0.35,
  0.50); k x ATR (`atr_k`, k = 0.10, 0.16, 0.25, 0.35, 0.50, 0.75); signal bar's opposite extreme with a floor of 0.05 or 0.10 ATR
  (`sigbar_fl`); the brief's structural stop for that side when it exists and is on the losing side (`brief`). A fire for which a
  rule gives no stop is traded without a stop (coverage is in the H1 table).
- Exits: `mon` = the monitor's own percent target and time stop (current behaviour when the stop is `none`); `T1` = next level on
  the winning side at least 0.05 ATR away, else the close; `thirds` = a third at each of the next three such levels, rest at the
  close; `hold` = the close; `t15`, `t30`, `t60` = fixed time exits.
- Cost: 1 cent per share round trip, subtracted from every fire. Means are per fire; standard errors are clustered by session date
  (the three tickers of a date are one cluster). Day-level risk sums the day's fires at one unit each.
- Walk-forward: expanding window by calendar year (and by quarter): the variant with the best mean on all earlier periods is
  scored on the next period, which it never saw. Reported next to the in-sample (training) mean.
- Check of the baseline against recorded exits (`parity_exit.py`): on the live fires my `none|mon` gives -0.0132% per fire and the
  monitor recorded -0.0131% (correlation 0.93); on the 2,514 fires the fires track ran through the full production replay mine
  gives +0.0314% and the replay +0.0421% (correlation 0.90; the replay enters at the signal close and exits on bar closes, mine
  enters at the next open and fills the target at its price, so mine is the more conservative of the two).
- Variants tried: 112 (16 stops x 7 exits) on each of 5 fire sets; walk-forward run for 5 candidate families x 2 objectives
  (percent, ATR) x 2 fold sizes. Anything short of z 3.3 on a single cell is exploratory.

## H1. The nearest-level stop is too tight: SUPPORTED

Stop-out rate inside the monitor's own window / by the close, share of ALL fires stopped within 3 minutes, median minutes to the stop:

| Stop rule | Coverage | Median distance | `hist` stopped (window / close) | `hist` within 3 min | `hist` median min | `live` stopped (window / close) | `live` within 3 min | `own` stopped (window / close) | `own` within 3 min |
|---|---|---|---|---|---|---|---|---|---|
| nearest level | 98% | 0.09 ATR | **61% / 79%** | **33%** | 3 | 44% / 69% | 22% | 40% / 60% | 18% |
| level >= 0.10 ATR | 97% | 0.20 ATR | 33% / 62% | 4% | 11 | 21% / 55% | 2% | 14% / 40% | 1% |
| level >= 0.16 ATR | 96% | 0.27 ATR | 22% / 52% | 1% | 15 | 13% / 46% | 0.4% | 8% / 31% | 0.3% |
| level >= 0.25 ATR | 94% | 0.38 ATR | 11% / 41% | 0.1% | 19 | 6% / 34% | 0% | 3% / 21% | 0% |
| 0.10 ATR | 100% | 0.10 ATR | 65% / 84% | 19% | 6 | 49% / 77% | 11% | 40% / 69% | 7% |
| 0.16 ATR | 100% | 0.16 ATR | 46% / 75% | 5% | 11 | 31% / 64% | 2% | 22% / 54% | 2% |
| 0.25 ATR | 100% | 0.25 ATR | 27% / 62% | 0.7% | 16 | 15% / 50% | 0.3% | 9% / 38% | 0.3% |
| 0.35 ATR | 100% | 0.35 ATR | 13% / 50% | 0.1% | 20 | 6% / 34% | 0% | 4% / 26% | 0.1% |
| 0.50 ATR | 100% | 0.50 ATR | 4% / 34% | 0% | 23 | 2% / 20% | 0% | 1% / 15% | 0% |
| signal bar extreme, floor 0.05 ATR | 100% | 0.05 ATR | 81% / 91% | 47% | 3 | 73% / 89% | 33% | 65% / 83% | 24% |
| brief structural stop | 55% | 0.12 ATR | 54% / 76% | 25% | 4 | 28% / 54% | 10% | 24% / 43% | 9% |

(`hist` columns for coverage and distance; live and own are close: nearest-level median 0.13 and 0.11 ATR.)
In `hist` 32% of nearest-level stops are closer than 0.05 ATR and 54% closer than 0.10 ATR (`stop_distance_quantiles.csv`).
The November preview (71% stopped, half within 3 minutes; 42% with a 0.16 ATR minimum) is confirmed on ten years: 79% and 52% by
the close. The brief's structural stop is only available for 55% of fires and is nearly as tight (0.12 ATR) because the fire is
usually not at the brief's trigger.

What "too tight" does **not** mean: the tight stop does not lose more money per fire. Under the monitor's exit the nearest-level
stop changes the mean by +0.0013% (z 0.4) against no stop; it just converts a 53% win rate into 33% with smaller losses. If a
stopped fire pays one more cent of slippage (a stop is a market order), the nearest-level stop is -0.0011% against no stop
(`slippage_hist.csv`), and the tight signal-bar stop goes from -0.0005% to -0.0037%. Tight stops are the ones that slippage hurts.

## H2. A stop + exit pair chosen by walk-forward beats the current no-stop behaviour out of sample in percent AND in ATR: NOT SUPPORTED on production fires; mixed on the wider signal sets

Pooled out-of-sample result, yearly folds 2018 to 2026 (chosen pair minus current behaviour `none|mon`, per fire, net of cost):

| Fire set | Test fires / sessions | Chosen, in-sample (train) | Chosen, out of sample | Baseline, out of sample | OOS difference in percent (z) | OOS difference in ATR (z) | Yearly folds won (pct / ATR) |
|---|---|---|---|---|---|---|---|
| `hist` production fires | 31,504 / 2,220 | +0.001 to +0.013% | -0.0062% (z -1.3) | -0.0030% (z -0.6) | **-0.0032% (z -0.9)** | +0.0026 (z 1.3) | 4 of 9 / 7 of 9 |
| `gate` | 60,988 / 2,220 | +0.001 to +0.013% | +0.0041% (z 1.0) | -0.0025% (z -0.8) | +0.0066% (z 1.5) | +0.0068 (z 2.3) | 8 of 9 / 6 of 9 |
| `unc` all signals | 304,092 / 2,220 | -0.001 to +0.007% | +0.0018% (z 0.5) | -0.0065% (z -3.0) | +0.0083% (z 2.1) | +0.0076 (z 3.4) | 6 of 9 / 8 of 9 |
| `own` all-day set | 76,378 / 2,220 | -0.004 to -0.001% | -0.0028% (z -3.2) | -0.0030% (z -2.8) | +0.0003% (z 0.3) | +0.0012 (z 2.2) | 5 of 9 / 6 of 9 |
| `live` (2 quarterly folds) | 1,208 / 98 | -0.011 to -0.007% | +0.0100% (z 0.8) | -0.0022% (z -0.2) | +0.0122% (z 1.3) | +0.0041 (z 0.6) | 2 of 2 / 1 of 2 |

Reading:
- On the production fires the walk-forward choice does **worse** than doing nothing in percent and is not distinguishable in ATR.
  In sample every chosen pair looked positive; out of sample it averaged negative. That is selection decay, exactly what
  walk-forward is for. Quarterly folds agree: -0.0005% (z -0.2) and +0.0035 ATR (z 1.7).
- Restricting the choice to "keep the monitor's exit, add a stop" gives -0.0028% (z -1.2) and +0.0015 ATR (z 0.9) on `hist`.
- On the uncapped signals the choice (nearest-level or signal-bar stop + **hold to the close**) beats the baseline in both units
  (z 2.1 and 3.4). It does so by losing less, not by winning: the chosen pair's own out-of-sample result is +0.0018% per fire
  (z 0.5), and with one extra cent on stopped fires the in-sample figure for `lvl|hold` drops from +0.0056% to +0.0028% (z 0.7).
  One of four historical sets passing at z > 2 in both units, with eight set-by-unit cells looked at, is exploratory.
- A consistent, real effect underneath: **holding a fire to the close without a stop is the worst thing to do** (`hist` -0.0239% net,
  z -1.9; `own` -0.0129%, z -3.2), and any stop repairs most of that (`hist` level >= 0.16 ATR + hold against no stop + hold:
  +0.0224%, z 2.6; +0.0159 ATR, z 3.0). But stop + hold only gets back to about zero (-0.0014%, z -0.2). The same holds for T1 and
  thirds exits: level targets without a stop are -0.021% and -0.025% (z -2.7, -2.6).

## H3. The best stop distance is stable across years and tickers: NOT SUPPORTED

Best k for the k x ATR stop under the monitor's exit, `hist`, by year 2017 to 2026:
0.50, 0.35, 0.10, 0.75, 0.10, 0.10, 0.75, 0.25, 0.50, 0.16. By ticker: IWM 0.75, QQQ 0.16, SPY 0.75. Best level floor by year:
0.50, 0.16, no floor, 0.50, no floor, no floor, 0.50, no floor, 0.25, 0.25. The best and worst k within a year differ by 0.001 to 0.036% per fire,
the same size as the year-to-year swing of the baseline itself. Walk-forward picked 7 different pairs in 9 yearly folds (percent
objective) and 5 in 9 (ATR). On the all-day `own` set the pick is steadier (the tightest stop, 9 of 9 folds, for "keep the exit,
add a stop") but its out-of-sample gain is +0.0014% (z 1.7) and it turns into -0.0013% with one cent of stop slippage.
The parameter jumps around: there is no distance to tune, by year or by ticker. Full tables: `H3_stability_<tag>.csv`.

## H4. With any stop, do fires have positive expectancy after a 1 cent round trip? NO

| Fire set | Baseline `none|mon` gross / net (z of net) | Variants with net > 0 (of 112) | Best variant, net (z) | Any z > 2 |
|---|---|---|---|---|
| `hist` | +0.0019% / -0.0021% (z -0.5) | 22 | level >= 0.35 ATR + 15 min exit: +0.0033% (z 1.0) | none |
| `gate` | +0.0017% / -0.0023% (z -0.8) | 44 | level >= 0.16 ATR + hold: +0.0096% (z 1.8) | none |
| `unc` | -0.0023% / -0.0064% (z -3.2) | 10 | nearest level + hold: +0.0056% (z 1.5) | none |
| `own` | +0.0007% / -0.0033% (z -3.3) | 0 | brief stop + 15 min exit: -0.0015% (z -1.9) | none |
| `live` | -0.0132% / -0.0153% (z -2.1) | 0 | signal-bar stop (floor 0.10) + 30 min: -0.0026% (z -0.4) | none |

One cent is about 0.004% of price here, twice the gross mean of the baseline. In ATR units the baseline is -0.0042 (z -1.5) on
`hist` and -0.0033 (z -5.3) on `own`. Walk-forward-chosen pairs, scored out of sample, are -0.0062% (hist), +0.0041% (gate),
+0.0018% (unc), -0.0028% (own): none is distinguishable from zero on the upside. **A stop cannot fix this signal.** The fires are
a coin flip before costs and a small loss after them. By year the `hist` baseline swings between -0.037% (2022) and +0.039% (2020,
z 2.9, the only one of ten years beyond z 2); 5 years are positive and 5 negative. No ticker and no direction is distinguishable
from zero (|z| at most 1.1). On `own` 9 of 10 years are negative (`H4_expectancy_groups_<tag>.csv`).

## H5. A stop helps as risk control even though it does not raise the mean: SUPPORTED

`hist`, monitor's exit, the day's total over its fires (15 per session), net, in daily ATR:

| Stop | Mean day | SD of day | Worst day | 5th pct day | 1st pct day | Worst single fire |
|---|---|---|---|---|---|---|
| none (current) | -0.059 | 1.98 | **-15.26** | -3.64 | -6.30 | -1.44 |
| nearest level | -0.021 | 1.08 | -8.23 | -1.73 | -2.87 | -1.25 |
| level >= 0.16 ATR | -0.037 | 1.64 | -11.84 | -2.96 | -4.23 | -1.25 |
| 0.16 ATR | -0.033 | 1.25 | -2.52 | -2.09 | -2.46 | -0.22 |
| **0.25 ATR** | -0.046 | 1.56 | **-3.87** | -2.80 | -3.77 | -0.27 |
| 0.35 ATR | -0.048 | 1.75 | -5.37 | -3.29 | -4.89 | -0.36 |
| 0.50 ATR | -0.054 | 1.89 | -7.62 | -3.57 | -5.91 | -0.51 |
| brief structural | -0.024 | 1.57 | -11.99 | -2.67 | -4.86 | -1.44 |

- The two worst sessions with no stop are real events, not data errors: 2025-08-22 (13 of the 15 fires were PUTs into a morning rally, each
  losing 1.1 to 1.4 ATR) and 2017-05-31 (15 CALL fires into an opening slide). A 0.25 ATR stop caps each fire at about 0.26 ATR.
- By year (`H5_worst_day_by_year_hist.csv`): the 0.25 ATR stop has a better worst day and a better 5th-percentile day than no stop
  in **10 of 10 years**, and a better mean day in 8 of 10. On `own`: 10 of 10, 9 of 10, 6 of 10.
- Level stops leave a tail because 2 to 6% of fires have no qualifying level and stay unprotected (worst day -8.2 and -11.8), and
  the worst single fire is still -1.25 ATR. A fixed ATR distance bounds every fire.
- Stops of 0.50 ATR or wider do almost nothing inside the monitor's window (4% are ever hit before the time stop).
- On the 139 live sessions the picture is weaker: the 5th-percentile day improves (-2.83 to -2.13 ATR with 0.25 ATR, -1.62 with
  0.16 ATR) but the worst day does not (-9.70 against -9.93): that day was an early-May burst with very many small losers, which a
  per-fire stop does not limit. A per-session cap on the number of fires is what limits that day, not a stop.

## A level-named stop that behaves like the ATR stop (hybrid, pre-specified, not selected)

`hybrid.py`: use the nearest level that is between 0.16 and 0.40 ATR away; if there is none, use 0.25 ATR. Each fire's result is
the stored result of the rule that applies to it, so nothing was fitted. Monitor's exit, net of cost:

| Fire set | Fires that get a level | Stopped in window | Within 3 min | Net % per fire (z) | Change vs no stop, % (z) | Change vs no stop, ATR (z) | Worst day (no stop) | 5th pct day (no stop) | Worst fire |
|---|---|---|---|---|---|---|---|---|---|
| `hist` | 70% | 28% | 1.2% | -0.0024% (z -0.7) | -0.0004% (z -0.2) | +0.0016 (z 1.2) | -4.09 (-15.26) | -2.78 (-3.64) | -0.41 |
| `gate` | 74% | 26% | 1.1% | -0.0017% (z -0.7) | +0.0005% (z 0.4) | +0.0013 (z 1.5) | -7.88 (-15.20) | -3.25 (-4.09) | -0.41 |
| `own` | 66% | 10% | 0.4% | -0.0033% (z -3.7) | 0.0000% (z -0.1) | +0.0002 (z 0.9) | -3.76 (-5.21) | -1.70 (-1.92) | -0.41 |
| `live` | 61% | 16% | 0.5% | -0.0161% (z -2.4) | -0.0008% (z -0.3) | -0.0012 (z -0.8) | -9.39 (-9.70) | -2.27 (-2.83) | -0.40 |

It gives the same risk control as the plain 0.25 ATR stop, the same absent effect on the mean, and lets about two thirds of fires
name a real level as their stop. A wider version (level 0.25 to 0.50 ATR, else 0.35 ATR) is stopped half as often (15% on `hist`)
and controls the tail less (worst day -5.69, 5th percentile -3.17). Full rows: `hybrid.csv`.

## Extra: can indicators advise how likely a fire is to be stopped out? Yes for the likelihood, no for the profit

`stopout_advisory.py`, production fires, target = stopped by the 0.25 ATR stop inside the monitor's window (base rate 27%). A
logistic regression on ten indicator readings taken at the signal bar (1-minute ATR over daily ATR, RSI, StochRSI, distance and
side versus VWAP, RVOL, MACD histogram, minute, number of conditions, direction) is fitted on all earlier years and scored on the
next year, 2018 to 2026 (31,484 fires, 2,220 sessions; 29 fires with a missing indicator are left out).

- Out-of-sample AUC 0.62 pooled (by year 0.56 to 0.71; in sample 0.60 to 0.66, so no decay). The 1-minute ATR over daily ATR
  alone gives 0.59: the advisory is mostly a volatility reading.
- Out of sample, the stop-out rate by predicted-risk fifth (cuts fixed on the training years) rises in order:
  **14%, 21%, 26%, 32%, 37%**. So a "high stop-out risk" label on a fire would be honest.
- The same fifths do **not** sort the fires by result: net % per fire with the stop is -0.0025, -0.0072, -0.0062, -0.0129, +0.0039
  (no |z| above 1.9), and without a stop -0.0031, -0.0076, -0.0095, -0.0180, +0.0162 (highest-risk fifth z 1.8, lowest z -0.4).
  The label says how bumpy the ride is, not whether the fire pays. It is not a filter.

Tables: `advisory_auc_by_year.csv`, `advisory_quintiles_oos.csv`.

## What to build, and what not to

- Carry a stop on the fire for risk control: **0.25 x daily ATR from the entry** (about 0.37% of price), with the monitor's
  existing target and time stop. Expected: stopped on about 27% of opening fires and 9 to 15% of fires later in the day, under 1%
  within 3 minutes, worst fire about -0.27 ATR instead of -1.4, no measurable change in the mean (-0.0012%, z -0.7; +0.0009 ATR,
  z 0.7). 0.16 ATR cuts the tail harder but is stopped on 46% of opening fires and is where slippage starts to matter.
- Do not ship "nearest level on the other side" for fires: a third of fires are out within 3 minutes.
  If a level must name the stop, use the hybrid above: nearest level between 0.16 and 0.40 ATR away, otherwise 0.25 ATR.
- Do not present any stop, target or exit as improving expectancy. The evidence says it does not.
- Do not hold fires to the close or to level targets without a stop; that is the one clearly worse choice.
- Do not tune the distance per ticker or per year.
- A "stop-out risk" label from the 1-minute volatility at the signal bar is supportable (14% to 37% stop-out rate across fifths,
  out of sample). Show it as risk information; do not use it to filter fires.

## Not run / limits

- The hybrid stop was scored only with the monitor's exit and only for two pre-specified settings; it was not put through the
  walk-forward selection.
- Trailing, ratchet and break-even exits, and stops whose distance is sized from the 1-minute ATR or other indicators at the
  signal bar, were not tested. The stop-out advisory was tested for one stop (0.25 ATR) with one model on the production fires only.
- The approved spec's stop-window filter on which levels qualify was not reproduced: `lvl` is the raw nearest level in the census
  `levels` + `extra` lists (ATR rungs excluded).
- The production `lib.bar_prints.touch_extremes` rule was not used; the prior study's clip was (about 300 wicks clipped in ten years of bars, 18 in the live window).
- The monitor's RSI-extreme exit (under 1% of exits) is not modelled. Results are on the underlying share price, not on options.
- The replayed sets stop when the monitor's 200-bar window rolls (about 11:10); later fires are covered only by `own` and `live`.
- Stand-alone momentum fires do not exist in production config, so they were not tested.
- All historical sets lack the live direction gate; the live set is 139 sessions. Agreement across the five sets is the evidence.

## Files

`ss.py` (simulation), `build_live.py`, `build_hist.py`, `gen_fires.py`, `build_own.py`, `make_gate.py`, `analyze.py`, `slippage.py`,
`digest.py`, `extras.py`, `hybrid.py`, `stopout_advisory.py`, `verify_h1.py`, `parity_exit.py`, `make_tables.py`. Per set `<tag>` in hist, unc, gate, own, live: `grid_<tag>.csv`,
`H1_stopouts_<tag>.csv`, `H2_walkforward_pooled_<tag>.csv`, `H2_walkforward_folds_<tag>.csv`, `H3_stability_<tag>.csv`,
`H4_expectancy_groups_<tag>.csv`, `H5_risk_<tag>.csv`, `H5_risk_by_year_<tag>.csv`, `stop_effect_paired_<tag>.csv`,
`slippage_<tag>.csv`, `target_before_stop_<tag>.csv`, `tables_<tag>.md` (all tables in markdown), `out_<tag>.txt` (raw print).

---

# Appendix: full tables for the primary set (in sample and out of sample)

### Fire set `hist`: 35034 fires simulated of 45000 (2471 sessions, 2017-01-03 to 2026-11-18); dropped {'no_census_map': 9960, 'no_next_bar_(last_minute_or_gap)': 6}

**H1. Stop-out rate and time to stop** (coverage = share of fires that get a stop under the rule; exit_window: mon = within the monitor's own time stop, hold = to the close)

| stop | exit_window | coverage | med_dist_atr | med_dist_pct | stopout_rate | med_min_to_stop | share_stopped_le3min | share_of_stops_le3min |
|---|---|---|---|---|---|---|---|---|
| lvl | mon | 0.982 | 0.09 | 0.13 | 0.608 | 3.0 | 0.326 | 0.536 |
| lvl | hold | 0.982 | 0.09 | 0.13 | 0.789 | 6.0 | 0.326 | 0.413 |
| lvl_f0.10 | mon | 0.966 | 0.201 | 0.311 | 0.333 | 11.0 | 0.042 | 0.128 |
| lvl_f0.10 | hold | 0.966 | 0.201 | 0.311 | 0.615 | 28.0 | 0.042 | 0.069 |
| lvl_f0.16 | mon | 0.955 | 0.273 | 0.429 | 0.219 | 15.0 | 0.01 | 0.045 |
| lvl_f0.16 | hold | 0.955 | 0.273 | 0.429 | 0.524 | 45.0 | 0.01 | 0.019 |
| lvl_f0.25 | mon | 0.941 | 0.383 | 0.607 | 0.111 | 19.0 | 0.001 | 0.009 |
| lvl_f0.25 | hold | 0.941 | 0.383 | 0.607 | 0.408 | 73.0 | 0.001 | 0.003 |
| lvl_f0.35 | mon | 0.929 | 0.5 | 0.8 | 0.05 | 22.0 | 0.0 | 0.002 |
| lvl_f0.35 | hold | 0.929 | 0.5 | 0.8 | 0.303 | 99.0 | 0.0 | 0.0 |
| lvl_f0.50 | mon | 0.909 | 0.677 | 1.091 | 0.016 | 24.0 | 0.0 | 0.002 |
| lvl_f0.50 | hold | 0.909 | 0.677 | 1.091 | 0.194 | 145.0 | 0.0 | 0.0 |
| atr_k0.10 | mon | 1.0 | 0.1 | 0.148 | 0.648 | 6.0 | 0.192 | 0.296 |
| atr_k0.10 | hold | 1.0 | 0.1 | 0.148 | 0.841 | 10.0 | 0.192 | 0.228 |
| atr_k0.16 | mon | 1.0 | 0.16 | 0.236 | 0.462 | 11.0 | 0.053 | 0.116 |
| atr_k0.16 | hold | 1.0 | 0.16 | 0.236 | 0.746 | 21.0 | 0.053 | 0.072 |
| atr_k0.25 | mon | 1.0 | 0.25 | 0.369 | 0.268 | 16.0 | 0.007 | 0.027 |
| atr_k0.25 | hold | 1.0 | 0.25 | 0.369 | 0.621 | 42.0 | 0.007 | 0.012 |
| atr_k0.35 | mon | 1.0 | 0.35 | 0.516 | 0.132 | 20.0 | 0.001 | 0.007 |
| atr_k0.35 | hold | 1.0 | 0.35 | 0.516 | 0.495 | 70.0 | 0.001 | 0.002 |
| atr_k0.50 | mon | 1.0 | 0.5 | 0.738 | 0.044 | 23.0 | 0.0 | 0.002 |
| atr_k0.50 | hold | 1.0 | 0.5 | 0.738 | 0.337 | 110.0 | 0.0 | 0.0 |
| atr_k0.75 | mon | 1.0 | 0.75 | 1.107 | 0.009 | 25.0 | 0.0 | 0.0 |
| atr_k0.75 | hold | 1.0 | 0.75 | 1.107 | 0.17 | 177.0 | 0.0 | 0.0 |
| sigbar_fl0.05 | mon | 1.0 | 0.05 | 0.076 | 0.808 | 3.0 | 0.469 | 0.58 |
| sigbar_fl0.05 | hold | 1.0 | 0.05 | 0.076 | 0.913 | 3.0 | 0.469 | 0.514 |
| sigbar_fl0.10 | mon | 1.0 | 0.1 | 0.148 | 0.647 | 6.0 | 0.191 | 0.294 |
| sigbar_fl0.10 | hold | 1.0 | 0.1 | 0.148 | 0.841 | 10.0 | 0.191 | 0.227 |
| brief | mon | 0.547 | 0.121 | 0.176 | 0.538 | 4.0 | 0.252 | 0.468 |
| brief | hold | 0.547 | 0.121 | 0.176 | 0.755 | 9.0 | 0.252 | 0.333 |

**Grid, whole window (in sample): net percent per fire after 1 cent round trip** (n=35034, N=2471 sessions)

| stop | mon | T1 | thirds | hold | t15 | t30 | t60 |
|---|---|---|---|---|---|---|---|
| none | -0.0021 | -0.0213 | -0.0249 | -0.0239 | 0.0031 | 0.0008 | -0.0052 |
| lvl | -0.0008 | -0.0045 | -0.0055 | -0.0072 | 0.0017 | 0.0001 | -0.0017 |
| lvl_f0.10 | -0.0022 | -0.0061 | -0.0066 | -0.0019 | 0.0022 | -0.0001 | -0.0013 |
| lvl_f0.16 | -0.0017 | -0.0067 | -0.0076 | -0.0014 | 0.0025 | 0.0004 | -0.0008 |
| lvl_f0.25 | -0.0008 | -0.0083 | -0.0084 | -0.0016 | 0.0032 | 0.0023 | -0.0001 |
| lvl_f0.35 | -0.0017 | -0.0118 | -0.0118 | -0.0063 | 0.0033 | 0.0015 | -0.0028 |
| lvl_f0.50 | -0.0018 | -0.0164 | -0.0181 | -0.015 | 0.0033 | 0.0012 | -0.0046 |
| atr_k0.10 | -0.0043 | -0.0079 | -0.0096 | -0.0065 | -0.0012 | -0.0044 | -0.0064 |
| atr_k0.16 | -0.0033 | -0.0071 | -0.0085 | -0.0029 | 0.0005 | -0.0029 | -0.0044 |
| atr_k0.25 | -0.0033 | -0.01 | -0.0131 | -0.0063 | 0.0016 | -0.0013 | -0.0034 |
| atr_k0.35 | -0.003 | -0.0137 | -0.0162 | -0.0099 | 0.0023 | -0.0004 | -0.0039 |
| atr_k0.50 | -0.0026 | -0.0164 | -0.0182 | -0.0126 | 0.0028 | 0.0002 | -0.0049 |
| atr_k0.75 | -0.0023 | -0.0223 | -0.0257 | -0.0229 | 0.0032 | 0.0007 | -0.0058 |
| sigbar_fl0.05 | -0.0026 | -0.0044 | -0.0052 | -0.0042 | -0.0001 | -0.0022 | -0.0035 |
| sigbar_fl0.10 | -0.0043 | -0.0079 | -0.0096 | -0.0067 | -0.0011 | -0.0043 | -0.0063 |
| brief | -0.001 | -0.0152 | -0.0178 | -0.0201 | 0.0028 | 0.0011 | -0.002 |

**Grid, whole window (in sample): z of net percent (SE over sessions)** (n=35034, N=2471 sessions)

| stop | mon | T1 | thirds | hold | t15 | t30 | t60 |
|---|---|---|---|---|---|---|---|
| none | -0.49 | -2.66 | -2.6 | -1.91 | 0.93 | 0.17 | -0.81 |
| lvl | -0.35 | -1.58 | -1.6 | -1.28 | 0.72 | 0.04 | -0.48 |
| lvl_f0.10 | -0.68 | -1.5 | -1.35 | -0.23 | 0.71 | -0.02 | -0.26 |
| lvl_f0.16 | -0.46 | -1.41 | -1.35 | -0.15 | 0.78 | 0.1 | -0.16 |
| lvl_f0.25 | -0.19 | -1.49 | -1.27 | -0.16 | 0.98 | 0.49 | -0.02 |
| lvl_f0.35 | -0.41 | -1.91 | -1.6 | -0.59 | 0.99 | 0.31 | -0.46 |
| lvl_f0.50 | -0.43 | -2.39 | -2.23 | -1.33 | 0.98 | 0.25 | -0.73 |
| atr_k0.10 | -2.06 | -3.75 | -3.65 | -1.28 | -0.52 | -1.59 | -1.94 |
| atr_k0.16 | -1.18 | -2.34 | -2.26 | -0.43 | 0.16 | -0.82 | -1.02 |
| atr_k0.25 | -0.94 | -2.46 | -2.64 | -0.73 | 0.5 | -0.32 | -0.66 |
| atr_k0.35 | -0.77 | -2.69 | -2.64 | -1.01 | 0.7 | -0.08 | -0.68 |
| atr_k0.50 | -0.63 | -2.68 | -2.5 | -1.18 | 0.85 | 0.05 | -0.79 |
| atr_k0.75 | -0.53 | -3.13 | -3.06 | -1.99 | 0.94 | 0.15 | -0.9 |
| sigbar_fl0.05 | -1.9 | -3.26 | -3.12 | -1.29 | -0.09 | -1.12 | -1.55 |
| sigbar_fl0.10 | -2.03 | -3.75 | -3.64 | -1.31 | -0.51 | -1.58 | -1.91 |
| brief | -0.3 | -2.85 | -2.68 | -2.08 | 0.94 | 0.27 | -0.41 |

**Grid, whole window (in sample): net ATR per fire** (n=35034, N=2471 sessions)

| stop | mon | T1 | thirds | hold | t15 | t30 | t60 |
|---|---|---|---|---|---|---|---|
| none | -0.0042 | -0.0174 | -0.02 | -0.0194 | -0.0003 | -0.0028 | -0.0089 |
| lvl | -0.0015 | -0.0037 | -0.004 | -0.0036 | 0.0 | -0.0008 | -0.0021 |
| lvl_f0.10 | -0.0026 | -0.0055 | -0.0055 | -0.0022 | -0.0 | -0.0013 | -0.0024 |
| lvl_f0.16 | -0.0026 | -0.0064 | -0.0072 | -0.0035 | -0.0002 | -0.0014 | -0.0031 |
| lvl_f0.25 | -0.0027 | -0.009 | -0.0097 | -0.006 | -0.0001 | -0.0012 | -0.0044 |
| lvl_f0.35 | -0.0035 | -0.011 | -0.0117 | -0.0083 | -0.0001 | -0.0019 | -0.0065 |
| lvl_f0.50 | -0.0039 | -0.014 | -0.0154 | -0.0137 | -0.0002 | -0.0024 | -0.008 |
| atr_k0.10 | -0.0029 | -0.0045 | -0.0051 | -0.0026 | -0.0012 | -0.0023 | -0.0032 |
| atr_k0.16 | -0.0024 | -0.0048 | -0.005 | -0.0015 | -0.0007 | -0.0016 | -0.0025 |
| atr_k0.25 | -0.0033 | -0.0076 | -0.0095 | -0.0059 | -0.0007 | -0.0019 | -0.0038 |
| atr_k0.35 | -0.0034 | -0.0106 | -0.0128 | -0.0096 | -0.0005 | -0.0019 | -0.0053 |
| atr_k0.50 | -0.0038 | -0.0124 | -0.0143 | -0.0113 | -0.0004 | -0.0023 | -0.0073 |
| atr_k0.75 | -0.0042 | -0.0165 | -0.0188 | -0.0169 | -0.0002 | -0.0027 | -0.0089 |
| sigbar_fl0.05 | -0.002 | -0.0027 | -0.0029 | -0.0017 | -0.0007 | -0.0012 | -0.0019 |
| sigbar_fl0.10 | -0.0028 | -0.0045 | -0.005 | -0.0026 | -0.0012 | -0.0022 | -0.0031 |
| brief | -0.0017 | -0.0113 | -0.0126 | -0.0131 | 0.0005 | -0.0005 | -0.0035 |

**Grid, whole window (in sample): GROSS percent per fire (no cost)** (n=35034, N=2471 sessions)

| stop | mon | T1 | thirds | hold | t15 | t30 | t60 |
|---|---|---|---|---|---|---|---|
| none | 0.0019 | -0.0173 | -0.021 | -0.0199 | 0.0071 | 0.0048 | -0.0012 |
| lvl | 0.0032 | -0.0005 | -0.0015 | -0.0033 | 0.0056 | 0.0041 | 0.0022 |
| lvl_f0.10 | 0.0017 | -0.0021 | -0.0026 | 0.0021 | 0.0061 | 0.0039 | 0.0027 |
| lvl_f0.16 | 0.0023 | -0.0027 | -0.0036 | 0.0025 | 0.0065 | 0.0044 | 0.0031 |
| lvl_f0.25 | 0.0032 | -0.0043 | -0.0045 | 0.0023 | 0.0072 | 0.0062 | 0.0039 |
| lvl_f0.35 | 0.0023 | -0.0079 | -0.0078 | -0.0023 | 0.0073 | 0.0054 | 0.0011 |
| lvl_f0.50 | 0.0021 | -0.0124 | -0.0141 | -0.0111 | 0.0072 | 0.0052 | -0.0006 |
| atr_k0.10 | -0.0004 | -0.004 | -0.0057 | -0.0026 | 0.0028 | -0.0004 | -0.0024 |
| atr_k0.16 | 0.0006 | -0.0032 | -0.0045 | 0.001 | 0.0044 | 0.0011 | -0.0004 |
| atr_k0.25 | 0.0007 | -0.0061 | -0.0091 | -0.0023 | 0.0056 | 0.0027 | 0.0006 |
| atr_k0.35 | 0.0009 | -0.0097 | -0.0122 | -0.0059 | 0.0063 | 0.0036 | 0.0 |
| atr_k0.50 | 0.0013 | -0.0125 | -0.0142 | -0.0086 | 0.0068 | 0.0042 | -0.0009 |
| atr_k0.75 | 0.0017 | -0.0184 | -0.0217 | -0.0189 | 0.0071 | 0.0047 | -0.0018 |
| sigbar_fl0.05 | 0.0014 | -0.0004 | -0.0013 | -0.0002 | 0.0038 | 0.0018 | 0.0005 |
| sigbar_fl0.10 | -0.0003 | -0.004 | -0.0057 | -0.0028 | 0.0028 | -0.0004 | -0.0023 |
| brief | 0.003 | -0.0112 | -0.0138 | -0.0161 | 0.0067 | 0.005 | 0.0019 |

**Grid, whole window (in sample): net R per fire (own stop; fires with a stop only)** (n=35034, N=2471 sessions)

| stop | mon | T1 | thirds | hold | t15 | t30 | t60 |
|---|---|---|---|---|---|---|---|
| none | nan | nan | nan | nan | nan | nan | nan |
| lvl | -0.0669 | -0.067 | -0.0701 | -0.0681 | -0.0292 | -0.0457 | -0.0656 |
| lvl_f0.10 | -0.0082 | -0.0192 | -0.0188 | 0.0047 | -0.0022 | -0.0052 | -0.0094 |
| lvl_f0.16 | -0.008 | -0.0216 | -0.0251 | -0.0068 | -0.0019 | -0.0056 | -0.0097 |
| lvl_f0.25 | -0.0077 | -0.0233 | -0.0263 | -0.0115 | -0.0009 | -0.0038 | -0.0084 |
| lvl_f0.35 | -0.0068 | -0.0201 | -0.0215 | -0.0122 | 0.0 | -0.0029 | -0.0095 |
| lvl_f0.50 | -0.0065 | -0.0199 | -0.023 | -0.0167 | -0.0007 | -0.0035 | -0.0112 |
| atr_k0.10 | -0.0286 | -0.0455 | -0.0505 | -0.0256 | -0.0119 | -0.0227 | -0.0323 |
| atr_k0.16 | -0.0147 | -0.0301 | -0.0314 | -0.0094 | -0.0043 | -0.0098 | -0.0159 |
| atr_k0.25 | -0.0131 | -0.0306 | -0.038 | -0.0238 | -0.0028 | -0.0077 | -0.015 |
| atr_k0.35 | -0.0097 | -0.0304 | -0.0367 | -0.0276 | -0.0014 | -0.0054 | -0.0153 |
| atr_k0.50 | -0.0076 | -0.0249 | -0.0286 | -0.0226 | -0.0008 | -0.0046 | -0.0146 |
| atr_k0.75 | -0.0056 | -0.022 | -0.0251 | -0.0226 | -0.0003 | -0.0037 | -0.0119 |
| sigbar_fl0.05 | -0.0408 | -0.0544 | -0.056 | -0.0281 | -0.018 | -0.0299 | -0.0402 |
| sigbar_fl0.10 | -0.0283 | -0.0456 | -0.0504 | -0.0251 | -0.012 | -0.0226 | -0.0315 |
| brief | -0.054 | -0.0385 | -0.0476 | -0.0153 | -0.0145 | -0.0335 | -0.0473 |

**H2. Walk-forward, pooled out of sample** (variant chosen on all earlier periods by the objective, scored on the next period; oos_diff = chosen minus current behaviour `none|mon`, per fire; SE over sessions)

| objective | by | candidates | n | N | oos_chosen | z_chosen | oos_base | z_base | oos_diff | diff_se | diff_z |
|---|---|---|---|---|---|---|---|---|---|---|---|
| net_pct | year | all112 | 31504 | 2220 | -0.0062 | -1.3213 | -0.003 | -0.6394 | -0.0032 | 0.0035 | -0.9053 |
| net_pct | year | stop_only_keep_mon_exit | 31504 | 2220 | -0.0058 | -1.5211 | -0.003 | -0.6394 | -0.0028 | 0.0024 | -1.2033 |
| net_pct | year | atr_k_only|mon | 31504 | 2220 | -0.0061 | -1.3345 | -0.003 | -0.6394 | -0.0031 | 0.0011 | -2.7349 |
| net_pct | year | atr_k_only|hold | 31504 | 2220 | -0.0031 | -0.4069 | -0.003 | -0.6394 | -0.0001 | 0.0077 | -0.0121 |
| net_pct | year | lvl_f_only|mon | 31504 | 2220 | -0.0054 | -1.3663 | -0.003 | -0.6394 | -0.0024 | 0.0023 | -1.0476 |
| net_atr | year | all112 | 31504 | 2220 | -0.0025 | -1.1933 | -0.0051 | -1.7549 | 0.0026 | 0.0021 | 1.2592 |
| net_atr | year | stop_only_keep_mon_exit | 31504 | 2220 | -0.0037 | -1.6914 | -0.0051 | -1.7549 | 0.0015 | 0.0016 | 0.9204 |
| net_atr | year | atr_k_only|mon | 31504 | 2220 | -0.0041 | -1.9806 | -0.0051 | -1.7549 | 0.001 | 0.0017 | 0.6054 |
| net_atr | year | atr_k_only|hold | 31504 | 2220 | -0.001 | -0.2244 | -0.0051 | -1.7549 | 0.0042 | 0.0044 | 0.9512 |
| net_atr | year | lvl_f_only|mon | 31504 | 2220 | -0.0033 | -1.5707 | -0.0051 | -1.7549 | 0.0018 | 0.0017 | 1.0499 |
| net_pct | q | all112 | 31504 | 2220 | -0.0035 | -0.8141 | -0.003 | -0.6394 | -0.0005 | 0.0032 | -0.1625 |
| net_pct | q | stop_only_keep_mon_exit | 31504 | 2220 | -0.0052 | -1.4059 | -0.003 | -0.6394 | -0.0022 | 0.0025 | -0.8931 |
| net_pct | q | atr_k_only|mon | 31504 | 2220 | -0.005 | -1.0846 | -0.003 | -0.6394 | -0.002 | 0.001 | -2.0307 |
| net_pct | q | atr_k_only|hold | 31504 | 2220 | -0.0035 | -0.4675 | -0.003 | -0.6394 | -0.0005 | 0.0077 | -0.0692 |
| net_pct | q | lvl_f_only|mon | 31504 | 2220 | -0.0035 | -0.9338 | -0.003 | -0.6394 | -0.0005 | 0.0024 | -0.2055 |
| net_atr | q | all112 | 31504 | 2220 | -0.0016 | -0.7906 | -0.0051 | -1.7549 | 0.0035 | 0.0021 | 1.6683 |
| net_atr | q | stop_only_keep_mon_exit | 31504 | 2220 | -0.0038 | -1.7732 | -0.0051 | -1.7549 | 0.0013 | 0.0016 | 0.8294 |
| net_atr | q | atr_k_only|mon | 31504 | 2220 | -0.0043 | -2.1379 | -0.0051 | -1.7549 | 0.0008 | 0.0017 | 0.4828 |
| net_atr | q | atr_k_only|hold | 31504 | 2220 | -0.001 | -0.2244 | -0.0051 | -1.7549 | 0.0042 | 0.0044 | 0.9512 |
| net_atr | q | lvl_f_only|mon | 31504 | 2220 | -0.0031 | -1.5033 | -0.0051 | -1.7549 | 0.002 | 0.0017 | 1.1551 |

**H2/H3. Folds: what was chosen, in sample (train) vs out of sample (test)**

| objective | by | candidates | test | chosen | train_mean_chosen | train_mean_base | n_test | N_test | test_chosen | test_base | test_diff | diff_z |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| net_pct | year | all112 | 2018 | brief|mon | 0.0085 | 0.006 | 3450 | 246 | 0.0044 | 0.0079 | -0.0035 | -0.6213 |
| net_pct | year | all112 | 2019 | lvl_f0.16|mon | 0.0098 | 0.0069 | 3555 | 252 | -0.0202 | -0.0231 | 0.0029 | 0.6811 |
| net_pct | year | all112 | 2020 | lvl_f0.10|t60 | 0.0006 | -0.0032 | 3144 | 249 | 0.0168 | 0.0388 | -0.022 | -0.9931 |
| net_pct | year | all112 | 2021 | atr_k0.75|t30 | 0.0126 | 0.0065 | 3340 | 250 | -0.0141 | -0.0179 | 0.0037 | 0.488 |
| net_pct | year | all112 | 2022 | lvl_f0.50|t30 | 0.0076 | 0.0017 | 3585 | 251 | -0.0373 | -0.037 | -0.0003 | -0.03 |
| net_pct | year | all112 | 2023 | brief|t15 | 0.0059 | -0.005 | 3610 | 248 | 0.0002 | 0.0162 | -0.016 | -1.6968 |
| net_pct | year | all112 | 2024 | lvl_f0.50|t15 | 0.0052 | -0.0019 | 3770 | 252 | 0.0052 | 0.002 | 0.0032 | 0.4111 |
| net_pct | year | all112 | 2025 | lvl_f0.50|t15 | 0.0052 | -0.0013 | 3720 | 250 | -0.0037 | -0.0022 | -0.0015 | -0.1431 |
| net_pct | year | all112 | 2026 | lvl_f0.50|t15 | 0.0041 | -0.0014 | 3330 | 222 | -0.0049 | -0.008 | 0.0031 | 0.3359 |
| net_pct | year | stop_only_keep_mon_exit | 2018 | brief|mon | 0.0085 | 0.006 | 3450 | 246 | 0.0044 | 0.0079 | -0.0035 | -0.6213 |
| net_pct | year | stop_only_keep_mon_exit | 2019 | lvl_f0.16|mon | 0.0098 | 0.0069 | 3555 | 252 | -0.0202 | -0.0231 | 0.0029 | 0.6811 |
| net_pct | year | stop_only_keep_mon_exit | 2020 | lvl_f0.16|mon | -0.0003 | -0.0032 | 3144 | 249 | 0.0205 | 0.0388 | -0.0184 | -2.9678 |
| net_pct | year | stop_only_keep_mon_exit | 2021 | atr_k0.75|mon | 0.007 | 0.0065 | 3340 | 250 | -0.0207 | -0.0179 | -0.0028 | -1.1566 |
| net_pct | year | stop_only_keep_mon_exit | 2022 | lvl_f0.50|mon | 0.0017 | 0.0017 | 3585 | 251 | -0.0368 | -0.037 | 0.0001 | 0.3382 |
| net_pct | year | stop_only_keep_mon_exit | 2023 | lvl|mon | -0.0018 | -0.005 | 3610 | 248 | 0.0042 | 0.0162 | -0.012 | -1.3625 |
| net_pct | year | stop_only_keep_mon_exit | 2024 | lvl|mon | -0.0009 | -0.0019 | 3770 | 252 | 0.0046 | 0.002 | 0.0025 | 0.3134 |
| net_pct | year | stop_only_keep_mon_exit | 2025 | lvl|mon | -0.0002 | -0.0013 | 3720 | 250 | -0.0015 | -0.0022 | 0.0007 | 0.0723 |
| net_pct | year | stop_only_keep_mon_exit | 2026 | lvl|mon | -0.0004 | -0.0014 | 3330 | 222 | -0.0051 | -0.008 | 0.0029 | 0.2855 |
| net_pct | year | atr_k_only|mon | 2018 | atr_k0.50|mon | 0.0081 | 0.006 | 3450 | 246 | 0.0086 | 0.0079 | 0.0007 | 0.4008 |
| net_pct | year | atr_k_only|mon | 2019 | atr_k0.35|mon | 0.0088 | 0.0069 | 3555 | 252 | -0.0201 | -0.0231 | 0.003 | 0.7893 |
| net_pct | year | atr_k_only|mon | 2020 | atr_k0.16|mon | -0.0003 | -0.0032 | 3144 | 249 | 0.0083 | 0.0388 | -0.0305 | -3.3381 |
| net_pct | year | atr_k_only|mon | 2021 | atr_k0.75|mon | 0.007 | 0.0065 | 3340 | 250 | -0.0207 | -0.0179 | -0.0028 | -1.1566 |
| net_pct | year | atr_k_only|mon | 2022 | atr_k0.75|mon | 0.0015 | 0.0017 | 3585 | 251 | -0.037 | -0.037 | -0.0001 | -1.0022 |
| net_pct | year | atr_k_only|mon | 2023 | atr_k0.75|mon | -0.0052 | -0.005 | 3610 | 248 | 0.0162 | 0.0162 | 0.0 | 0.023 |
| net_pct | year | atr_k_only|mon | 2024 | atr_k0.75|mon | -0.002 | -0.0019 | 3770 | 252 | -0.0007 | 0.002 | -0.0027 | -2.2609 |
| net_pct | year | atr_k_only|mon | 2025 | atr_k0.75|mon | -0.0018 | -0.0013 | 3720 | 250 | -0.0007 | -0.0022 | 0.0015 | 0.7993 |
| net_pct | year | atr_k_only|mon | 2026 | atr_k0.75|mon | -0.0017 | -0.0014 | 3330 | 222 | -0.0079 | -0.008 | 0.0002 | 0.0767 |
| net_atr | year | all112 | 2018 | atr_k0.50|mon | 0.0065 | 0.0043 | 3450 | 246 | 0.0033 | 0.002 | 0.0014 | 0.9546 |
| net_atr | year | all112 | 2019 | lvl_f0.25|t15 | 0.0067 | 0.0031 | 3555 | 252 | -0.0184 | -0.022 | 0.0036 | 0.5429 |
| net_atr | year | all112 | 2020 | atr_k0.16|t30 | -0.0003 | -0.0054 | 3144 | 249 | 0.0045 | 0.0112 | -0.0067 | -1.122 |
| net_atr | year | all112 | 2021 | atr_k0.35|t30 | 0.0015 | -0.0015 | 3340 | 250 | -0.0104 | -0.0125 | 0.0021 | 0.4032 |
| net_atr | year | all112 | 2022 | brief|t15 | 0.0013 | -0.0037 | 3585 | 251 | 0.0048 | -0.0145 | 0.0193 | 3.1235 |
| net_atr | year | all112 | 2023 | brief|t15 | 0.0019 | -0.0056 | 3610 | 248 | -0.0016 | 0.0066 | -0.0082 | -1.3356 |
| net_atr | year | all112 | 2024 | brief|t15 | 0.0014 | -0.0038 | 3770 | 252 | 0.0017 | -0.0016 | 0.0033 | 0.5283 |
| net_atr | year | all112 | 2025 | brief|t15 | 0.0014 | -0.0035 | 3720 | 250 | -0.0037 | -0.0086 | 0.0048 | 0.6145 |
| net_atr | year | all112 | 2026 | brief|t15 | 0.0008 | -0.0041 | 3330 | 222 | -0.0028 | -0.0052 | 0.0024 | 0.3535 |
| net_atr | year | stop_only_keep_mon_exit | 2018 | atr_k0.50|mon | 0.0065 | 0.0043 | 3450 | 246 | 0.0033 | 0.002 | 0.0014 | 0.9546 |
| net_atr | year | stop_only_keep_mon_exit | 2019 | lvl_f0.16|mon | 0.0057 | 0.0031 | 3555 | 252 | -0.0186 | -0.022 | 0.0035 | 1.0317 |
| net_atr | year | stop_only_keep_mon_exit | 2020 | atr_k0.16|mon | -0.0006 | -0.0054 | 3144 | 249 | 0.0007 | 0.0112 | -0.0105 | -2.4836 |
| net_atr | year | stop_only_keep_mon_exit | 2021 | atr_k0.16|mon | -0.0003 | -0.0015 | 3340 | 250 | -0.0076 | -0.0125 | 0.0049 | 0.8383 |
| net_atr | year | stop_only_keep_mon_exit | 2022 | brief|mon | -0.001 | -0.0037 | 3585 | 251 | -0.0079 | -0.0145 | 0.0066 | 1.6755 |
| net_atr | year | stop_only_keep_mon_exit | 2023 | brief|mon | -0.0022 | -0.0056 | 3610 | 248 | 0.0031 | 0.0066 | -0.0035 | -0.9786 |
| net_atr | year | stop_only_keep_mon_exit | 2024 | brief|mon | -0.0014 | -0.0038 | 3770 | 252 | 0.0002 | -0.0016 | 0.0019 | 0.5019 |
| net_atr | year | stop_only_keep_mon_exit | 2025 | lvl|mon | -0.0011 | -0.0035 | 3720 | 250 | -0.0033 | -0.0086 | 0.0053 | 0.7482 |
| net_atr | year | stop_only_keep_mon_exit | 2026 | lvl|mon | -0.0014 | -0.0041 | 3330 | 222 | -0.0029 | -0.0052 | 0.0024 | 0.3466 |
| net_atr | year | atr_k_only|mon | 2018 | atr_k0.50|mon | 0.0065 | 0.0043 | 3450 | 246 | 0.0033 | 0.002 | 0.0014 | 0.9546 |
| net_atr | year | atr_k_only|mon | 2019 | atr_k0.35|mon | 0.0057 | 0.0031 | 3555 | 252 | -0.0183 | -0.022 | 0.0038 | 1.1279 |
| net_atr | year | atr_k_only|mon | 2020 | atr_k0.16|mon | -0.0006 | -0.0054 | 3144 | 249 | 0.0007 | 0.0112 | -0.0105 | -2.4836 |
| net_atr | year | atr_k_only|mon | 2021 | atr_k0.16|mon | -0.0003 | -0.0015 | 3340 | 250 | -0.0076 | -0.0125 | 0.0049 | 0.8383 |
| net_atr | year | atr_k_only|mon | 2022 | atr_k0.16|mon | -0.0017 | -0.0037 | 3585 | 251 | -0.0097 | -0.0145 | 0.0049 | 0.9342 |
| net_atr | year | atr_k_only|mon | 2023 | atr_k0.16|mon | -0.0031 | -0.0056 | 3610 | 248 | -0.0027 | 0.0066 | -0.0093 | -2.0479 |
| net_atr | year | atr_k_only|mon | 2024 | atr_k0.16|mon | -0.003 | -0.0038 | 3770 | 252 | 0.0005 | -0.0016 | 0.0021 | 0.442 |
| net_atr | year | atr_k_only|mon | 2025 | atr_k0.16|mon | -0.0026 | -0.0035 | 3720 | 250 | -0.0031 | -0.0086 | 0.0055 | 0.8274 |
| net_atr | year | atr_k_only|mon | 2026 | atr_k0.16|mon | -0.0026 | -0.0041 | 3330 | 222 | 0.0002 | -0.0052 | 0.0055 | 0.8777 |

**H3. How often each variant was chosen across folds**

| objective | by | candidates | chosen |
|---|---|---|---|
| net_atr | q | all112 | brief|t15 x27, atr_k0.50|mon x2, brief|t30 x2, atr_k0.35|mon x1, lvl_f0.25|t15 x1, atr_k0.16|t30 x1, atr_k0.35|t30 x1, lvl_f0.35|t30 x1 |
| net_atr | q | atr_k_only|hold | atr_k0.16|hold x36 |
| net_atr | q | atr_k_only|mon | atr_k0.16|mon x30, atr_k0.35|mon x4, atr_k0.50|mon x2 |
| net_atr | q | lvl_f_only|mon | lvl|mon x21, lvl_f0.16|mon x7, lvl_f0.25|mon x5, lvl_f0.50|mon x2, lvl_f0.35|mon x1 |
| net_atr | q | stop_only_keep_mon_exit | brief|mon x17, lvl|mon x8, atr_k0.16|mon x5, atr_k0.35|mon x3, atr_k0.50|mon x2, lvl_f0.16|mon x1 |
| net_atr | year | all112 | brief|t15 x5, atr_k0.50|mon x1, lvl_f0.25|t15 x1, atr_k0.16|t30 x1, atr_k0.35|t30 x1 |
| net_atr | year | atr_k_only|hold | atr_k0.16|hold x9 |
| net_atr | year | atr_k_only|mon | atr_k0.16|mon x7, atr_k0.50|mon x1, atr_k0.35|mon x1 |
| net_atr | year | lvl_f_only|mon | lvl|mon x5, lvl_f0.16|mon x2, lvl_f0.50|mon x1, lvl_f0.25|mon x1 |
| net_atr | year | stop_only_keep_mon_exit | brief|mon x3, lvl|mon x2, atr_k0.16|mon x2, atr_k0.50|mon x1, lvl_f0.16|mon x1 |
| net_pct | q | all112 | lvl_f0.50|t15 x12, lvl_f0.50|t30 x5, brief|t15 x4, atr_k0.75|t30 x4, lvl_f0.16|mon x3, lvl_f0.35|t15 x2, atr_k0.50|mon x1, brief|mon x1, lvl_f0.25|t15 x1, lvl_f0.25|mon x1, lvl_f0.10|t60 x1, lvl_f0.16|t60 x1 |
| net_pct | q | atr_k_only|hold | atr_k0.16|hold x35, atr_k0.10|hold x1 |
| net_pct | q | atr_k_only|mon | atr_k0.75|mon x27, atr_k0.35|mon x5, atr_k0.50|mon x3, atr_k0.16|mon x1 |
| net_pct | q | lvl_f_only|mon | lvl|mon x15, lvl_f0.50|mon x10, lvl_f0.25|mon x6, lvl_f0.16|mon x5 |
| net_pct | q | stop_only_keep_mon_exit | lvl|mon x12, brief|mon x5, lvl_f0.16|mon x5, lvl_f0.25|mon x5, atr_k0.75|mon x4, lvl_f0.50|mon x2, none|mon x2, atr_k0.50|mon x1 |
| net_pct | year | all112 | lvl_f0.50|t15 x3, lvl_f0.16|mon x1, brief|mon x1, lvl_f0.10|t60 x1, atr_k0.75|t30 x1, lvl_f0.50|t30 x1, brief|t15 x1 |
| net_pct | year | atr_k_only|hold | atr_k0.16|hold x9 |
| net_pct | year | atr_k_only|mon | atr_k0.75|mon x6, atr_k0.50|mon x1, atr_k0.35|mon x1, atr_k0.16|mon x1 |
| net_pct | year | lvl_f_only|mon | lvl|mon x4, lvl_f0.50|mon x3, lvl_f0.16|mon x2 |
| net_pct | year | stop_only_keep_mon_exit | lvl|mon x4, lvl_f0.16|mon x2, brief|mon x1, atr_k0.75|mon x1, lvl_f0.50|mon x1 |

**H3. Best stop distance by year and by ticker (in-sample argmax per group; spread = best minus worst k)**

| family | group | n | best | best_by_atr | best_net_pct | worst_net_pct | spread | base_net_pct |
|---|---|---|---|---|---|---|---|---|
| atr_k|mon | 2017 | 3530 | atr_k0.50 | atr_k0.50 | 0.0081 | 0.0025 | 0.0056 | 0.006 |
| atr_k|mon | 2018 | 3450 | atr_k0.35 | atr_k0.16 | 0.0097 | -0.0003 | 0.01 | 0.0079 |
| atr_k|mon | 2019 | 3555 | atr_k0.10 | atr_k0.10 | -0.0142 | -0.0218 | 0.0076 | -0.0231 |
| atr_k|mon | 2020 | 3144 | atr_k0.75 | atr_k0.75 | 0.0383 | 0.0027 | 0.0356 | 0.0388 |
| atr_k|mon | 2021 | 3340 | atr_k0.10 | atr_k0.10 | -0.0082 | -0.0226 | 0.0144 | -0.0179 |
| atr_k|mon | 2022 | 3585 | atr_k0.10 | atr_k0.10 | -0.0194 | -0.037 | 0.0177 | -0.037 |
| atr_k|mon | 2023 | 3610 | atr_k0.75 | atr_k0.75 | 0.0162 | -0.0045 | 0.0207 | 0.0162 |
| atr_k|mon | 2024 | 3770 | atr_k0.25 | atr_k0.16 | 0.0021 | -0.0014 | 0.0035 | 0.002 |
| atr_k|mon | 2025 | 3720 | atr_k0.50 | atr_k0.10 | 0.0004 | -0.0009 | 0.0014 | -0.0022 |
| atr_k|mon | 2026 | 3330 | atr_k0.16 | atr_k0.16 | 0.0006 | -0.0079 | 0.0084 | -0.008 |
| atr_k|mon | IWM | 11933 | atr_k0.75 | atr_k0.16 | -0.0021 | -0.0042 | 0.0021 | -0.0016 |
| atr_k|mon | QQQ | 11888 | atr_k0.16 | atr_k0.16 | -0.004 | -0.0053 | 0.0013 | -0.0051 |
| atr_k|mon | SPY | 11213 | atr_k0.75 | atr_k0.16 | 0.0004 | -0.0037 | 0.0041 | 0.0006 |
| atr_k|hold | 2017 | 3530 | atr_k0.16 | atr_k0.16 | -0.0019 | -0.0152 | 0.0133 | 0.006 |
| atr_k|hold | 2018 | 3450 | atr_k0.16 | atr_k0.10 | -0.0165 | -0.0619 | 0.0453 | 0.0079 |
| atr_k|hold | 2019 | 3555 | atr_k0.16 | atr_k0.10 | -0.0045 | -0.0419 | 0.0374 | -0.0231 |
| atr_k|hold | 2020 | 3144 | atr_k0.35 | atr_k0.16 | 0.0191 | -0.015 | 0.0341 | 0.0388 |
| atr_k|hold | 2021 | 3340 | atr_k0.25 | atr_k0.25 | -0.0048 | -0.0313 | 0.0265 | -0.0179 |
| atr_k|hold | 2022 | 3585 | atr_k0.25 | atr_k0.25 | 0.0151 | -0.0135 | 0.0286 | -0.037 |
| atr_k|hold | 2023 | 3610 | atr_k0.50 | atr_k0.50 | 0.0057 | -0.0158 | 0.0215 | 0.0162 |
| atr_k|hold | 2024 | 3770 | atr_k0.25 | atr_k0.16 | 0.0101 | 0.0006 | 0.0095 | 0.002 |
| atr_k|hold | 2025 | 3720 | atr_k0.10 | atr_k0.10 | -0.0033 | -0.0225 | 0.0192 | -0.0022 |
| atr_k|hold | 2026 | 3330 | atr_k0.10 | atr_k0.10 | -0.0078 | -0.0308 | 0.023 | -0.008 |
| atr_k|hold | IWM | 11933 | atr_k0.50 | atr_k0.16 | 0.0022 | -0.0085 | 0.0107 | -0.0016 |
| atr_k|hold | QQQ | 11888 | atr_k0.16 | atr_k0.16 | -0.0082 | -0.0488 | 0.0406 | -0.0051 |
| atr_k|hold | SPY | 11213 | atr_k0.16 | atr_k0.10 | -0.0004 | -0.0149 | 0.0145 | 0.0006 |
| lvl_f|mon | 2017 | 3530 | lvl_f0.50 | lvl_f0.50 | 0.0072 | 0.0006 | 0.0066 | 0.006 |
| lvl_f|mon | 2018 | 3450 | lvl_f0.16 | lvl_f0.16 | 0.0132 | 0.004 | 0.0091 | 0.0079 |
| lvl_f|mon | 2019 | 3555 | lvl | lvl | -0.0086 | -0.0224 | 0.0138 | -0.0231 |
| lvl_f|mon | 2020 | 3144 | lvl_f0.50 | lvl_f0.50 | 0.0379 | 0.0073 | 0.0306 | 0.0388 |
| lvl_f|mon | 2021 | 3340 | lvl | lvl | -0.0059 | -0.0208 | 0.0149 | -0.0179 |
| lvl_f|mon | 2022 | 3585 | lvl | lvl | -0.0075 | -0.0368 | 0.0293 | -0.037 |
| lvl_f|mon | 2023 | 3610 | lvl_f0.50 | lvl_f0.50 | 0.0161 | 0.0042 | 0.0119 | 0.0162 |
| lvl_f|mon | 2024 | 3770 | lvl | lvl | 0.0046 | -0.0002 | 0.0047 | 0.002 |
| lvl_f|mon | 2025 | 3720 | lvl_f0.25 | lvl | 0.003 | -0.0015 | 0.0045 | -0.0022 |
| lvl_f|mon | 2026 | 3330 | lvl_f0.25 | lvl_f0.25 | -0.0011 | -0.0062 | 0.0051 | -0.008 |
| lvl_f|mon | IWM | 11933 | lvl_f0.50 | lvl_f0.25 | -0.0016 | -0.0046 | 0.003 | -0.0016 |
| lvl_f|mon | QQQ | 11888 | lvl | lvl | -0.0005 | -0.0039 | 0.0034 | -0.0051 |
| lvl_f|mon | SPY | 11213 | lvl_f0.25 | lvl | 0.0016 | -0.0007 | 0.0024 | 0.0006 |

**H4. Net percent per fire by group (z over sessions)**

| group | variant | n | N | gross_pct | z_gross | net_pct | z_net | net_atr |
|---|---|---|---|---|---|---|---|---|
| 2017 | none|mon | 3530 | 251 | 0.0122 | 1.4382 | 0.006 | 0.7061 | 0.0043 |
| 2017 | none|hold | 3530 | 251 | -0.0059 | -0.3132 | -0.0121 | -0.6453 | -0.0131 |
| 2017 | lvl|mon | 3530 | 251 | 0.0068 | 1.4728 | 0.0006 | 0.1321 | -0.0015 |
| 2017 | lvl_f0.16|mon | 3530 | 251 | 0.0127 | 1.8478 | 0.0065 | 0.9474 | 0.0049 |
| 2017 | atr_k0.25|mon | 3530 | 251 | 0.0126 | 1.8912 | 0.0064 | 0.962 | 0.0051 |
| 2017 | sigbar_fl0.10|mon | 3530 | 251 | 0.0088 | 2.113 | 0.0026 | 0.6161 | 0.0014 |
| 2018 | none|mon | 3450 | 246 | 0.0132 | 1.0697 | 0.0079 | 0.6391 | 0.002 |
| 2018 | none|hold | 3450 | 246 | -0.09 | -2.0419 | -0.0953 | -2.1628 | -0.0613 |
| 2018 | lvl|mon | 3450 | 246 | 0.0093 | 1.383 | 0.004 | 0.5943 | 0.0018 |
| 2018 | lvl_f0.16|mon | 3450 | 246 | 0.0185 | 1.7509 | 0.0132 | 1.2465 | 0.0066 |
| 2018 | atr_k0.25|mon | 3450 | 246 | 0.0132 | 1.2776 | 0.0079 | 0.7618 | 0.0041 |
| 2018 | sigbar_fl0.10|mon | 3450 | 246 | 0.0055 | 0.9161 | 0.0001 | 0.0213 | -0.0 |
| 2019 | none|mon | 3555 | 252 | -0.0179 | -1.4646 | -0.0231 | -1.8874 | -0.022 |
| 2019 | none|hold | 3555 | 252 | -0.0387 | -1.3372 | -0.0439 | -1.5158 | -0.0354 |
| 2019 | lvl|mon | 3555 | 252 | -0.0034 | -0.4563 | -0.0086 | -1.155 | -0.0086 |
| 2019 | lvl_f0.16|mon | 3555 | 252 | -0.015 | -1.4109 | -0.0202 | -1.8977 | -0.0186 |
| 2019 | atr_k0.25|mon | 3555 | 252 | -0.0124 | -1.2865 | -0.0176 | -1.8221 | -0.0155 |
| 2019 | sigbar_fl0.10|mon | 3555 | 252 | -0.0092 | -1.4987 | -0.0144 | -2.3413 | -0.0107 |
| 2020 | none|mon | 3144 | 249 | 0.0435 | 3.2949 | 0.0388 | 2.9388 | 0.0112 |
| 2020 | none|hold | 3144 | 249 | 0.0392 | 0.7554 | 0.0345 | 0.6646 | -0.0144 |
| 2020 | lvl|mon | 3144 | 249 | 0.012 | 1.3564 | 0.0073 | 0.8246 | -0.001 |
| 2020 | lvl_f0.16|mon | 3144 | 249 | 0.0252 | 1.9475 | 0.0205 | 1.5829 | 0.0032 |
| 2020 | atr_k0.25|mon | 3144 | 249 | 0.0211 | 1.6537 | 0.0164 | 1.2831 | 0.0034 |
| 2020 | sigbar_fl0.10|mon | 3144 | 249 | 0.0073 | 0.8624 | 0.0026 | 0.3038 | -0.0007 |
| 2021 | none|mon | 3340 | 250 | -0.0146 | -1.0719 | -0.0179 | -1.3105 | -0.0125 |
| 2021 | none|hold | 3340 | 250 | -0.0048 | -0.1231 | -0.008 | -0.2074 | -0.0025 |
| 2021 | lvl|mon | 3340 | 250 | -0.0026 | -0.3485 | -0.0059 | -0.7811 | -0.0022 |
| 2021 | lvl_f0.16|mon | 3340 | 250 | -0.0173 | -1.4376 | -0.0205 | -1.7086 | -0.0121 |
| 2021 | atr_k0.25|mon | 3340 | 250 | -0.0158 | -1.3976 | -0.0191 | -1.685 | -0.0112 |
| 2021 | sigbar_fl0.10|mon | 3340 | 250 | -0.0048 | -0.7395 | -0.0081 | -1.239 | -0.0043 |
| 2022 | none|mon | 3585 | 251 | -0.0332 | -1.5553 | -0.037 | -1.7292 | -0.0145 |
| 2022 | none|hold | 3585 | 251 | -0.0348 | -0.5519 | -0.0385 | -0.611 | -0.0132 |
| 2022 | lvl|mon | 3585 | 251 | -0.0038 | -0.3705 | -0.0075 | -0.733 | -0.002 |
| 2022 | lvl_f0.16|mon | 3585 | 251 | -0.0265 | -1.4825 | -0.0302 | -1.6907 | -0.0112 |
| 2022 | atr_k0.25|mon | 3585 | 251 | -0.0201 | -1.1513 | -0.0238 | -1.3644 | -0.0088 |
| 2022 | sigbar_fl0.10|mon | 3585 | 251 | -0.0156 | -1.6364 | -0.0193 | -2.0257 | -0.0068 |
| 2023 | none|mon | 3610 | 248 | 0.0198 | 1.727 | 0.0162 | 1.4152 | 0.0066 |
| 2023 | none|hold | 3610 | 248 | -0.0103 | -0.3383 | -0.0139 | -0.4554 | -0.0091 |
| 2023 | lvl|mon | 3610 | 248 | 0.0077 | 1.2003 | 0.0042 | 0.6462 | 0.0019 |
| 2023 | lvl_f0.16|mon | 3610 | 248 | 0.0154 | 1.5276 | 0.0118 | 1.1729 | 0.0049 |
| 2023 | atr_k0.25|mon | 3610 | 248 | 0.0032 | 0.3139 | -0.0004 | -0.0343 | -0.0027 |
| 2023 | sigbar_fl0.10|mon | 3610 | 248 | -0.001 | -0.1692 | -0.0046 | -0.7715 | -0.0042 |
| 2024 | none|mon | 3770 | 252 | 0.005 | 0.4458 | 0.002 | 0.1829 | -0.0016 |
| 2024 | none|hold | 3770 | 252 | 0.015 | 0.5669 | 0.012 | 0.4561 | -0.0066 |
| 2024 | lvl|mon | 3770 | 252 | 0.0075 | 1.1898 | 0.0046 | 0.7255 | 0.0026 |
| 2024 | lvl_f0.16|mon | 3770 | 252 | 0.006 | 0.6312 | 0.003 | 0.3209 | 0.0006 |
| 2024 | atr_k0.25|mon | 3770 | 252 | 0.005 | 0.5388 | 0.0021 | 0.225 | 0.0001 |
| 2024 | sigbar_fl0.10|mon | 3770 | 252 | 0.0012 | 0.2183 | -0.0017 | -0.2957 | -0.001 |
| 2025 | none|mon | 3720 | 250 | 0.0005 | 0.0365 | -0.0022 | -0.17 | -0.0086 |
| 2025 | none|hold | 3720 | 250 | -0.0362 | -0.8229 | -0.0389 | -0.8833 | -0.0137 |
| 2025 | lvl|mon | 3720 | 250 | 0.0012 | 0.1782 | -0.0015 | -0.2218 | -0.0033 |
| 2025 | lvl_f0.16|mon | 3720 | 250 | 0.0051 | 0.4942 | 0.0024 | 0.2358 | -0.0034 |
| 2025 | atr_k0.25|mon | 3720 | 250 | 0.0019 | 0.1854 | -0.0008 | -0.0778 | -0.005 |
| 2025 | sigbar_fl0.10|mon | 3720 | 250 | 0.0032 | 0.4932 | 0.0006 | 0.0866 | -0.0014 |
| 2026 | none|mon | 3330 | 222 | -0.0059 | -0.4251 | -0.008 | -0.5813 | -0.0052 |
| 2026 | none|hold | 3330 | 222 | -0.0288 | -1.0126 | -0.0309 | -1.0886 | -0.0257 |
| 2026 | lvl|mon | 3330 | 222 | -0.0029 | -0.4093 | -0.0051 | -0.71 | -0.0029 |
| 2026 | lvl_f0.16|mon | 3330 | 222 | 0.0004 | 0.0412 | -0.0017 | -0.1588 | -0.0011 |
| 2026 | atr_k0.25|mon | 3330 | 222 | -0.0006 | -0.057 | -0.0028 | -0.2602 | -0.0015 |
| 2026 | sigbar_fl0.10|mon | 3330 | 222 | 0.0025 | 0.4052 | 0.0003 | 0.0493 | -0.0001 |
| IWM | none|mon | 11933 | 2387 | 0.0039 | 0.5898 | -0.0016 | -0.2326 | -0.0024 |
| IWM | none|hold | 11933 | 2387 | 0.0036 | 0.2004 | -0.0019 | -0.1022 | -0.0062 |
| IWM | lvl|mon | 11933 | 2387 | 0.0023 | 0.5905 | -0.0032 | -0.8086 | -0.0025 |
| IWM | lvl_f0.16|mon | 11933 | 2387 | 0.0022 | 0.379 | -0.0033 | -0.5568 | -0.0022 |
| IWM | atr_k0.25|mon | 11933 | 2387 | 0.0013 | 0.2309 | -0.0042 | -0.7389 | -0.0026 |
| IWM | sigbar_fl0.10|mon | 11933 | 2387 | 0.0016 | 0.4724 | -0.0039 | -1.1576 | -0.0017 |
| QQQ | none|mon | 11888 | 2378 | -0.0014 | -0.2321 | -0.0051 | -0.8522 | -0.0064 |
| QQQ | none|hold | 11888 | 2378 | -0.0509 | -2.927 | -0.0546 | -3.1406 | -0.0362 |
| QQQ | lvl|mon | 11888 | 2378 | 0.0032 | 0.8879 | -0.0005 | -0.1529 | -0.0007 |
| QQQ | lvl_f0.16|mon | 11888 | 2378 | 0.0006 | 0.1191 | -0.0031 | -0.5865 | -0.0037 |
| QQQ | atr_k0.25|mon | 11888 | 2378 | -0.0004 | -0.0861 | -0.0041 | -0.8194 | -0.0041 |
| QQQ | sigbar_fl0.10|mon | 11888 | 2378 | -0.0015 | -0.4924 | -0.0053 | -1.6759 | -0.003 |
| SPY | none|mon | 11213 | 2243 | 0.0032 | 0.7472 | 0.0006 | 0.1381 | -0.0038 |
| SPY | none|hold | 11213 | 2243 | -0.0121 | -0.9098 | -0.0147 | -1.1045 | -0.0156 |
| SPY | lvl|mon | 11213 | 2243 | 0.004 | 1.4597 | 0.0014 | 0.5231 | -0.0013 |
| SPY | lvl_f0.16|mon | 11213 | 2243 | 0.0041 | 1.0724 | 0.0015 | 0.4014 | -0.0021 |
| SPY | atr_k0.25|mon | 11213 | 2243 | 0.0011 | 0.2874 | -0.0015 | -0.3873 | -0.0032 |
| SPY | sigbar_fl0.10|mon | 11213 | 2243 | -0.001 | -0.3906 | -0.0036 | -1.3763 | -0.0038 |
| CALL | none|mon | 17271 | 2241 | -0.003 | -0.4571 | -0.0069 | -1.0734 | -0.009 |
| CALL | none|hold | 17271 | 2241 | -0.0254 | -1.1348 | -0.0294 | -1.3123 | -0.0279 |
| CALL | lvl|mon | 17271 | 2241 | -0.0007 | -0.2179 | -0.0047 | -1.3817 | -0.0046 |
| CALL | lvl_f0.16|mon | 17271 | 2241 | -0.0035 | -0.6325 | -0.0074 | -1.3571 | -0.0074 |
| CALL | atr_k0.25|mon | 17271 | 2241 | -0.006 | -1.1184 | -0.0099 | -1.8638 | -0.0085 |
| CALL | sigbar_fl0.10|mon | 17271 | 2241 | -0.0045 | -1.4039 | -0.0085 | -2.6346 | -0.0056 |
| PUT | none|mon | 17763 | 2234 | 0.0066 | 0.9784 | 0.0027 | 0.3934 | 0.0005 |
| PUT | none|hold | 17763 | 2234 | -0.0145 | -0.648 | -0.0185 | -0.824 | -0.0112 |
| PUT | lvl|mon | 17763 | 2234 | 0.0069 | 1.827 | 0.003 | 0.7907 | 0.0016 |
| PUT | lvl_f0.16|mon | 17763 | 2234 | 0.0079 | 1.3435 | 0.004 | 0.6734 | 0.002 |
| PUT | atr_k0.25|mon | 17763 | 2234 | 0.0071 | 1.2258 | 0.0031 | 0.5441 | 0.0018 |
| PUT | sigbar_fl0.10|mon | 17763 | 2234 | 0.0038 | 1.0609 | -0.0001 | -0.0402 | -0.0001 |
| 0930-0944 | none|mon | 33348 | 2470 | 0.0017 | 0.3788 | -0.0023 | -0.5252 | -0.0048 |
| 0930-0944 | none|hold | 33348 | 2470 | -0.0161 | -1.2546 | -0.02 | -1.5639 | -0.0174 |
| 0930-0944 | lvl|mon | 33348 | 2470 | 0.0028 | 1.1643 | -0.0012 | -0.5042 | -0.0019 |
| 0930-0944 | lvl_f0.16|mon | 33348 | 2470 | 0.002 | 0.5456 | -0.0019 | -0.5143 | -0.0032 |
| 0930-0944 | atr_k0.25|mon | 33348 | 2470 | 0.0008 | 0.2292 | -0.0031 | -0.8619 | -0.0036 |
| 0930-0944 | sigbar_fl0.10|mon | 33348 | 2470 | -0.0006 | -0.2587 | -0.0045 | -2.0852 | -0.0032 |
| 0945-0959 | none|mon | 1593 | 703 | 0.0057 | 0.4392 | 0.0017 | 0.1345 | 0.0067 |
| 0945-0959 | none|hold | 1593 | 703 | -0.1012 | -2.1603 | -0.1051 | -2.2448 | -0.0621 |
| 0945-0959 | lvl|mon | 1593 | 703 | 0.0112 | 1.29 | 0.0073 | 0.8351 | 0.0067 |
| 0945-0959 | lvl_f0.16|mon | 1593 | 703 | 0.0068 | 0.592 | 0.0028 | 0.2458 | 0.0072 |
| 0945-0959 | atr_k0.25|mon | 1593 | 703 | -0.0048 | -0.3969 | -0.0087 | -0.7275 | 0.0014 |
| 0945-0959 | sigbar_fl0.10|mon | 1593 | 703 | 0.0033 | 0.4281 | -0.0007 | -0.0878 | 0.0048 |
| 1000-1129 | none|mon | 93 | 50 | 0.0186 | 0.5228 | 0.0148 | 0.4165 | 0.0163 |
| 1000-1129 | none|hold | 93 | 50 | -0.0033 | -0.0329 | -0.0071 | -0.0703 | 0.0119 |
| 1000-1129 | lvl|mon | 93 | 50 | 0.0058 | 0.1912 | 0.002 | 0.0659 | 0.0088 |
| 1000-1129 | lvl_f0.16|mon | 93 | 50 | 0.0179 | 0.5407 | 0.0141 | 0.4268 | 0.015 |
| 1000-1129 | atr_k0.25|mon | 93 | 50 | 0.0283 | 0.8418 | 0.0246 | 0.7298 | 0.0222 |
| 1000-1129 | sigbar_fl0.10|mon | 93 | 50 | 0.0281 | 0.993 | 0.0243 | 0.8608 | 0.0216 |

**Paired effect of adding the stop, exit held fixed (stop minus no stop, net percent per fire; z over sessions)**

| stop | mon | T1 | thirds | hold | t15 | t30 | t60 |
|---|---|---|---|---|---|---|---|
| lvl | 0.0013 | 0.0168 | 0.0195 | 0.0166 | -0.0015 | -0.0007 | 0.0035 |
| lvl_f0.10 | -0.0001 | 0.0152 | 0.0184 | 0.022 | -0.001 | -0.0009 | 0.0039 |
| lvl_f0.16 | 0.0004 | 0.0146 | 0.0174 | 0.0224 | -0.0006 | -0.0004 | 0.0044 |
| lvl_f0.25 | 0.0013 | 0.013 | 0.0165 | 0.0222 | 0.0001 | 0.0014 | 0.0051 |
| lvl_f0.35 | 0.0004 | 0.0094 | 0.0132 | 0.0176 | 0.0002 | 0.0006 | 0.0024 |
| lvl_f0.50 | 0.0003 | 0.0049 | 0.0069 | 0.0088 | 0.0001 | 0.0004 | 0.0006 |
| atr_k0.10 | -0.0022 | 0.0134 | 0.0153 | 0.0173 | -0.0043 | -0.0052 | -0.0012 |
| atr_k0.16 | -0.0013 | 0.0142 | 0.0165 | 0.0209 | -0.0027 | -0.0037 | 0.0008 |
| atr_k0.25 | -0.0012 | 0.0113 | 0.0119 | 0.0176 | -0.0015 | -0.0021 | 0.0018 |
| atr_k0.35 | -0.001 | 0.0076 | 0.0088 | 0.014 | -0.0008 | -0.0012 | 0.0012 |
| atr_k0.50 | -0.0005 | 0.0049 | 0.0068 | 0.0113 | -0.0003 | -0.0006 | 0.0003 |
| atr_k0.75 | -0.0002 | -0.0011 | -0.0007 | 0.001 | 0.0 | -0.0001 | -0.0006 |
| sigbar_fl0.05 | -0.0005 | 0.0169 | 0.0197 | 0.0197 | -0.0033 | -0.003 | 0.0017 |
| sigbar_fl0.10 | -0.0022 | 0.0133 | 0.0153 | 0.0171 | -0.0043 | -0.0052 | -0.0011 |
| brief | 0.0011 | 0.0061 | 0.0071 | 0.0038 | -0.0004 | 0.0002 | 0.0031 |

| stop | mon | T1 | thirds | hold | t15 | t30 | t60 |
|---|---|---|---|---|---|---|---|
| lvl | 0.41 | 2.4 | 2.26 | 1.52 | -0.72 | -0.2 | 0.66 |
| lvl_f0.10 | -0.07 | 2.49 | 2.4 | 2.26 | -0.92 | -0.38 | 0.99 |
| lvl_f0.16 | 0.24 | 2.64 | 2.5 | 2.56 | -0.86 | -0.23 | 1.4 |
| lvl_f0.25 | 1.26 | 2.75 | 2.8 | 2.96 | 0.26 | 1.41 | 2.63 |
| lvl_f0.35 | 0.53 | 2.32 | 2.61 | 2.73 | 0.78 | 0.97 | 1.76 |
| lvl_f0.50 | 0.75 | 1.49 | 1.66 | 1.69 | 1.52 | 1.08 | 0.66 |
| atr_k0.10 | -0.68 | 1.78 | 1.67 | 1.48 | -2.1 | -1.39 | -0.22 |
| atr_k0.16 | -0.47 | 2.01 | 1.89 | 1.9 | -1.93 | -1.2 | 0.17 |
| atr_k0.25 | -0.66 | 1.77 | 1.51 | 1.77 | -1.87 | -1.01 | 0.51 |
| atr_k0.35 | -0.73 | 1.36 | 1.26 | 1.6 | -1.58 | -0.86 | 0.51 |
| atr_k0.50 | -0.69 | 1.06 | 1.18 | 1.56 | -1.24 | -0.77 | 0.2 |
| atr_k0.75 | -0.48 | -0.31 | -0.17 | 0.18 | 0.72 | -0.27 | -0.68 |
| sigbar_fl0.05 | -0.13 | 2.17 | 2.09 | 1.61 | -1.25 | -0.72 | 0.28 |
| sigbar_fl0.10 | -0.67 | 1.78 | 1.67 | 1.46 | -2.1 | -1.39 | -0.2 |
| brief | 0.54 | 1.23 | 1.21 | 0.51 | -0.29 | 0.1 | 0.84 |

**H5. Risk: the day's total over its fires (one unit per fire), net, in ATR; and the single-fire tail**

| exit | stop | days | day_mean_atr | day_sd_atr | worst_day_atr | p5_day_atr | p1_day_atr | worst_day_pct | p5_day_pct | worst_fire_atr | p1_fire_atr | mean_fire_atr |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| mon | none | 2471 | -0.059 | 1.977 | -15.263 | -3.643 | -6.298 | -18.351 | -5.477 | -1.442 | -0.607 | -0.004 |
| mon | lvl | 2471 | -0.021 | 1.078 | -8.23 | -1.732 | -2.87 | -10.15 | -2.594 | -1.247 | -0.346 | -0.001 |
| mon | lvl_f0.10 | 2471 | -0.037 | 1.496 | -10.079 | -2.512 | -3.863 | -12.248 | -4.002 | -1.247 | -0.411 | -0.003 |
| mon | lvl_f0.16 | 2471 | -0.037 | 1.643 | -11.841 | -2.957 | -4.229 | -12.914 | -4.597 | -1.247 | -0.445 | -0.003 |
| mon | lvl_f0.25 | 2471 | -0.039 | 1.79 | -12.958 | -3.327 | -4.913 | -14.239 | -5.081 | -1.247 | -0.481 | -0.003 |
| mon | lvl_f0.35 | 2471 | -0.049 | 1.886 | -12.958 | -3.586 | -5.855 | -15.853 | -5.355 | -1.247 | -0.527 | -0.003 |
| mon | lvl_f0.50 | 2471 | -0.055 | 1.943 | -12.958 | -3.654 | -6.134 | -17.858 | -5.451 | -1.274 | -0.589 | -0.004 |
| mon | atr_k0.10 | 2471 | -0.041 | 0.931 | -1.627 | -1.521 | -1.579 | -5.917 | -2.351 | -0.132 | -0.109 | -0.003 |
| mon | atr_k0.16 | 2471 | -0.033 | 1.246 | -2.518 | -2.091 | -2.462 | -10.075 | -3.231 | -0.217 | -0.169 | -0.002 |
| mon | atr_k0.25 | 2471 | -0.046 | 1.56 | -3.868 | -2.798 | -3.774 | -11.328 | -4.467 | -0.267 | -0.257 | -0.003 |
| mon | atr_k0.35 | 2471 | -0.048 | 1.753 | -5.368 | -3.288 | -4.885 | -14.291 | -5.007 | -0.363 | -0.356 | -0.003 |
| mon | atr_k0.50 | 2471 | -0.054 | 1.885 | -7.618 | -3.569 | -5.906 | -17.568 | -5.433 | -0.513 | -0.505 | -0.004 |
| mon | atr_k0.75 | 2471 | -0.059 | 1.953 | -11.3 | -3.666 | -6.274 | -18.351 | -5.546 | -0.76 | -0.657 | -0.004 |
| mon | sigbar_fl0.05 | 2471 | -0.028 | 0.613 | -1.098 | -0.832 | -0.929 | -3.188 | -1.353 | -0.405 | -0.103 | -0.002 |
| mon | sigbar_fl0.10 | 2471 | -0.04 | 0.934 | -1.68 | -1.521 | -1.58 | -5.917 | -2.35 | -0.405 | -0.111 | -0.003 |
| mon | brief | 2471 | -0.024 | 1.574 | -11.986 | -2.667 | -4.858 | -15.679 | -4.08 | -1.442 | -0.507 | -0.002 |
| hold | none | 2471 | -0.275 | 5.248 | -40.769 | -8.358 | -15.289 | -101.388 | -13.246 | -4.104 | -1.457 | -0.019 |
| hold | lvl | 2471 | -0.052 | 2.45 | -12.41 | -2.862 | -4.564 | -22.925 | -4.722 | -3.258 | -0.58 | -0.004 |
| hold | lvl_f0.10 | 2471 | -0.031 | 3.458 | -19.9 | -3.931 | -6.244 | -24.744 | -6.956 | -3.258 | -0.709 | -0.002 |
| hold | lvl_f0.16 | 2471 | -0.05 | 3.858 | -19.9 | -4.585 | -7.02 | -24.792 | -8.305 | -3.258 | -0.751 | -0.004 |
| hold | lvl_f0.25 | 2471 | -0.085 | 4.199 | -26.647 | -5.452 | -8.253 | -28.322 | -9.765 | -3.627 | -0.844 | -0.006 |
| hold | lvl_f0.35 | 2471 | -0.117 | 4.458 | -26.647 | -6.503 | -9.055 | -36.594 | -10.882 | -3.627 | -0.911 | -0.008 |
| hold | lvl_f0.50 | 2471 | -0.194 | 4.703 | -34.32 | -7.519 | -10.725 | -44.33 | -12.098 | -4.104 | -1.019 | -0.014 |
| hold | atr_k0.10 | 2471 | -0.036 | 2.167 | -1.642 | -1.575 | -1.613 | -9.729 | -3.48 | -0.132 | -0.11 | -0.003 |
| hold | atr_k0.16 | 2471 | -0.021 | 2.842 | -2.543 | -2.454 | -2.508 | -15.506 | -5.179 | -0.217 | -0.17 | -0.002 |
| hold | atr_k0.25 | 2471 | -0.084 | 3.529 | -3.89 | -3.785 | -3.834 | -20.836 | -7.035 | -0.278 | -0.259 | -0.006 |
| hold | atr_k0.35 | 2471 | -0.137 | 4.023 | -5.382 | -5.274 | -5.33 | -21.587 | -8.942 | -0.373 | -0.359 | -0.01 |
| hold | atr_k0.50 | 2471 | -0.16 | 4.403 | -7.627 | -6.562 | -7.558 | -25.96 | -10.905 | -0.513 | -0.507 | -0.011 |
| hold | atr_k0.75 | 2471 | -0.24 | 4.759 | -11.377 | -8.214 | -11.273 | -38.901 | -12.319 | -0.763 | -0.757 | -0.017 |
| hold | sigbar_fl0.05 | 2471 | -0.024 | 1.4 | -1.509 | -0.916 | -1.029 | -5.268 | -1.952 | -0.405 | -0.111 | -0.002 |
| hold | sigbar_fl0.10 | 2471 | -0.037 | 2.169 | -2.029 | -1.581 | -1.628 | -9.729 | -3.492 | -0.405 | -0.112 | -0.003 |
| hold | brief | 2471 | -0.185 | 4.041 | -40.769 | -5.686 | -11.58 | -101.388 | -9.016 | -4.104 | -1.198 | -0.013 |

**Target (next level) before stop vs the no-edge rate s/(s+T)** (resolved fires only; wide stops are biased up because unresolved fires drop out)

| stop | n_with_stop_and_T1 | resolved | target_first | no_edge | edge | med_T1_atr | med_stop_atr |
|---|---|---|---|---|---|---|---|
| lvl | 34329 | 33808 | 0.402 | 0.401 | 0.001 | 0.136 | 0.09 |
| lvl_f0.10 | 33745 | 32453 | 0.6 | 0.601 | -0.001 | 0.136 | 0.201 |
| lvl_f0.16 | 33359 | 31590 | 0.667 | 0.668 | -0.001 | 0.136 | 0.273 |
| lvl_f0.25 | 32892 | 30331 | 0.736 | 0.735 | 0.001 | 0.136 | 0.383 |
| lvl_f0.35 | 32463 | 28766 | 0.796 | 0.784 | 0.012 | 0.136 | 0.501 |
| lvl_f0.50 | 31742 | 26659 | 0.858 | 0.831 | 0.027 | 0.136 | 0.677 |
| atr_k0.10 | 34946 | 34870 | 0.418 | 0.425 | -0.007 | 0.135 | 0.1 |
| atr_k0.16 | 34946 | 34736 | 0.525 | 0.533 | -0.008 | 0.135 | 0.16 |
| atr_k0.25 | 34946 | 34347 | 0.621 | 0.634 | -0.013 | 0.135 | 0.25 |
| atr_k0.35 | 34946 | 33532 | 0.693 | 0.705 | -0.012 | 0.135 | 0.35 |
| atr_k0.50 | 34946 | 31639 | 0.777 | 0.773 | 0.005 | 0.135 | 0.5 |
| atr_k0.75 | 34946 | 28973 | 0.872 | 0.837 | 0.035 | 0.135 | 0.75 |
| sigbar_fl0.05 | 34946 | 34915 | 0.29 | 0.289 | 0.001 | 0.135 | 0.05 |
| sigbar_fl0.10 | 34946 | 34870 | 0.419 | 0.425 | -0.007 | 0.135 | 0.1 |
| brief | 19085 | 18714 | 0.433 | 0.434 | -0.001 | 0.152 | 0.12 |
