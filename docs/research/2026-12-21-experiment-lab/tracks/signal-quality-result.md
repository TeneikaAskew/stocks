# Track signal-quality: is there a subset of signal-monitor fires with real, repeatable edge?

**Short answer: no.** Across twelve years of replayed fires, ten years of an independent re-implementation and the
eight months of live fires, no single-feature bucket and no fixed rule gives a positive 30-minute markout after a
1-cent round trip that holds out of sample. The fires are flat before costs and slightly negative after. What does
repeat is on the losing side: a few kinds of fire are reliably worse than the rest, so the usable output is a
**caution tag**, not a "take these fires" filter. A gradient-boosting ranker shows a small, repeatable ranking signal
on the replayed history (top fifth about +0.007 ATR net, z 2.5), too small and too unconfirmed on live fires to ship.

Everything below is 30-minute markout in ATR units, net of 1 cent, entry at the next bar's open, unless stated.
`n` = fires, `N` = session dates. Standard errors are clustered by session date (the three tickers on one date are one
cluster). ATR = prior-session 14-day Wilder ATR. No missing bar or horizon is filled.

## Fire sets used

| Tag | What | Window | n (with a 30-min horizon) | N |
|---|---|---|---|---|
| `hist` | fires track `fires.parquet`: production rules, daily cap of 5 per ticker. 95% of these fire before 09:45 | 2015-01 to 2026-12-07 | 44,790 | 2,986 |
| `histu` | fires track `signals_uncapped.parquet`: every bar the production entry functions flag, 09:30 to about 11:10 | 2015-01 to 2026-12-07 | 437,327 | 2,986 |
| `thin10` | my own vectorised copy of the mean-reversion rule on all regular-session bars, one fire per ticker per 30 minutes (non-overlapping) | 2017-01 to 2026-12-07 | 84,305 | 2,496 |
| `raw` | the same rule, every qualifying bar, no cooldown | 2023-01 to 2026-12-07 | 443,469 | 986 |
| `live` | the live fires file | 2026-05-01 to 2026-12-07 | 3,182 | 151 |

The fires track's READY arrived at about 06:31 ET, so its history is the primary set. Its README says the capped
replay reproduces only 37.5% of live fires (live adds a direction gate the offline replay cannot see), while 93% of
live fires sit on an uncapped replayed signal. My own rule copy (`gen_raw.py`) reproduces 89.1% of live regular-session
fires within one minute and same direction (72.9% on the exact bar); the placebo (previous session, same minute) gives
32.2% (22.2%), because the rule flags 42% of all bars. My markouts equal the fires track's (correlation 0.99999) and
the live file's own `c5/c15/c30` (difference 0.0 on every overlapping fire).

## Baseline: follow every fire

| Set | gross 30 min (z) | net 30 min (z) | net 30 min, % of price (z) | net to close (z) | reached +0.25 ATR before -0.25 ATR (no-edge 50%) |
|---|---|---|---|---|---|
| hist | -0.0012 (-0.5) | -0.0046 (-1.8) | -0.0018% (-0.4) | -0.0203 (-3.0) | 49.3% (z -1.3) |
| histu | -0.0007 (-0.6) | -0.0041 (-3.9) | -0.0034% (-2.0) | -0.0084 (-2.2) | 49.3% (z -2.2) |
| thin10 | -0.0005 (-0.7) | -0.0034 (-4.6) | -0.0029% (-2.3) | -0.0096 (-3.9) | 49.4% (z -2.1) |
| raw | -0.0003 (-0.3) | -0.0022 (-2.3) | -0.0024% (-1.5) | -0.0054 (-1.5) | 49.6% (z -0.8) |
| live | -0.0098 (-1.6) | -0.0113 (-1.8) | -0.0157% (-1.6) | -0.0271 (-1.1) | 43.7% (z -2.4) |

The 5-minute gross markout is the only positive cell (+0.0007 ATR, z 2.6 on thin10; +0.0003, z 1.1 on histu) and it is
a quarter of the cost of a 1-cent round trip (0.002 to 0.007 ATR depending on the year).

## H1 Single-feature buckets: NOT SUPPORTED

About 135 buckets per set (ticker, direction, time of day, weekday, conditions met, score, RSI, VWAP distance, distance
to the level ahead / behind, at a level, with or against the day's move, brief side triggered, 5/15/30/60-minute bar
colour and strat 2U/2D, full continuity, burst position, gap, premarket range, range so far). Bonferroni threshold
|z| > 3.55. In-sample = first half of the years, out-of-sample = second half; the walk-forward line trains on all
earlier years (z >= 2, n >= 100) and scores the next year.

| Set | Buckets | Positive, Bonferroni-significant | In-sample z > 2 (chance about 3) | of those out-of-sample z > 2 | Walk-forward: fires in a bucket selected positive in training |
|---|---|---|---|---|---|
| hist | 132 | 0 | 2 | 0 | n 3,913, N 1,386, +0.0029, z 0.5 |
| histu | 137 | 0 | 0 | 0 | none ever qualified |
| thin10 | 134 | 0 | 0 | 0 | none ever qualified |
| raw | 138 | 0 | 0 | 0 | n 7,359, N 124, +0.0007, z 0.2 |
| live | 138 | 1 (40 fires on 4 dates, not usable) | 1 | 0 | none ever qualified |

Negative buckets do repeat (histu: 69 buckets with in-sample z < -2, 61 still negative out of sample, 27 with z < -2;
thin10: 62, 61, 41), but the baseline itself is negative after costs, so most of that is the cost, not a signal.

## H2 Walk-forward model: INCONCLUSIVE (a small ranking signal on replayed history, not confirmed live)

Gradient boosting (depth 3, 150 trees) and logistic regression on about 65 fire-time features, trained on all earlier
years, scored on the next year; quintiles by rank inside the test year, and by thresholds taken from the training
predictions (the deployable version).

| Set (test years) | Model | Top fifth net (z), n, N | Bottom fifth net (z) | Top minus bottom (z) | Top fifth, deployable thresholds |
|---|---|---|---|---|---|
| histu (2018 to 2026) | boosting | **+0.0071 (2.5)**, 65,023, 2,078 | -0.0088 (-3.3) | 0.0160 (4.0) | +0.0046 (1.7), n 80,290, N 2,147 |
| hist (2018 to 2026) | boosting | **+0.0150 (2.4)**, 6,735, 1,516 | -0.0125 (-1.8) | 0.0275 (2.9) | +0.0112 (2.0), n 8,401, N 1,720 |
| thin10 (2020 to 2026) | boosting | +0.0025 (1.2), 11,809, 1,620 | -0.0061 (-3.0) | 0.0086 (3.1) | +0.0004 (0.2), n 14,399, N 1,615 |
| raw (2024 to 2026) | boosting | -0.0030 (-1.3), 66,347 | -0.0030 (-1.2) | 0.0000 (0.0) | -0.0025 (-1.0) |
| live (Jul to Dec 2026) | boosting | -0.0381 (-1.4), 266, 76 | -0.0297 (-1.5) | -0.0084 (-0.2) | -0.0213 (-0.8) |
| histu / hist / thin10 | logistic | -0.0025 / +0.0030 / -0.0007 | | 0.0006 (0.1) / 0.0096 (1.1) / 0.0007 (0.2) | |

In-sample the same model shows top +0.035 / bottom -0.045 on histu (five times the out-of-sample spread). The top
fifth is positive in 7 of 9 test years on histu and 8 of 9 on hist. In money: +0.007 ATR is about +0.02% of price
and moves "reached +0.25 ATR first" from 49.3% to 51.1%. The features the model leans on are not the same from one
fire set to the next (`model_drivers.csv`); the only common one is the volatility regime (see below). Two models, two
quintile definitions and six fire sets were tried, so z 2.5 is exploratory. It is a reason to log the score in
shadow, not to act on it.

## H3 Regimes; "fires against 30/60-minute continuity are worse": INCONCLUSIVE

| Set | Against 30+60 continuity | With | Against minus with (z) | First half / second half (z) | Years where against is worse |
|---|---|---|---|---|---|
| hist | -0.0059 (n 41,957) | +0.0145 (n 2,500, z 2.2) | -0.0204 (-2.8) | -0.0175 (-1.7) / -0.0231 (-2.3) | 10 of 12 |
| histu | -0.0046 | -0.0021 | -0.0025 (-0.8) | +0.0001 (0.0) / -0.0050 (-1.1) | 7 of 12 |
| thin10 | -0.0039 | -0.0021 | -0.0019 (-0.9) | +0.0005 (0.2) / -0.0044 (-1.4) | 7 of 10 |
| raw | -0.0029 | -0.0009 | -0.0020 (-0.8) | | 5 of 8 half-years |
| live | -0.0033 | -0.0143 | +0.0110 (0.6), the other way | | 3 of 8 months |

The claim holds on the capped production fires, where nearly every fire is in the first fifteen minutes and "30/60
continuity" is just "which side of the open are we on". On every broader set the sign agrees but the size is a tenth
and not significant, and the live fires point the other way. The strat 2-up / 2-down versions show nothing (|z| under
1.4 everywhere, and the sign flips between sets). Other regime cuts:

- **At a level (within 0.05 ATR) is worse than away from one in every set**: hist -0.0064 vs +0.0012 (z -1.9), histu
  -0.0062 vs -0.0020 (z -2.8, worse in 9 of 10 years), thin10 -0.0042 vs -0.0032 (z -0.9), live -0.0216 vs -0.0074
  (z -1.1). "Away" is never positive.
- **Range days do not help mean reversion.** Fires on days whose range so far is under 0.7 ATR are worse, not better
  (thin10 -0.0045 vs -0.0012, z -2.2; histu -0.0042 vs -0.0032, z -0.3).
- **With the day's move so far** (CALL above the open, PUT below): +0.0150 (z 2.3, n 2,540, N 1,428, 11 of 12 years) on
  hist and 10 of 10 years better than "against" on thin10 (-0.0002 vs -0.0049, z 3.1), but no difference at all on
  histu (-0.0038 vs -0.0042, z 0.1), driven by PUTs only on hist (PUT +0.030, CALL -0.001), and negative on live
  (-0.0225, z -2.2). A walk-forward "pick last years' best rule" chain over thirteen such rules gives +0.0153 (z 2.1,
  n 1,971) on hist, +0.0067 (z 1.9) on thin10, **-0.0194 (z -1.6) on histu** and -0.0004 on raw. Not repeatable.
- **Low-volatility regime is reliably bad**: day ATR under 1.5% of price gives -0.004 to -0.013 (z -2.5 to -4.8) on
  hist, histu and thin10, negative in both halves; ATR over 2% is about zero (histu +0.0018, z 0.9; second half +0.0007).

## H4 First fire of a burst; first 30 minutes: NOT SUPPORTED

The first fire is worse, not better. First fire after 15 quiet minutes vs later fires: hist -0.0088 vs -0.0036
(z -1.7; first is better in 4 of 12 years), histu -0.0086 vs -0.0040 (z -1.8), raw -0.0072 vs -0.0021 (z -2.2), live
-0.0141 vs -0.0105 (z -0.5). First fire of the session: thin10 -0.0108 vs -0.0027 (z -2.3). First 30 minutes vs
later: histu -0.0039 vs -0.0042 (z 0.1), live -0.0076 vs -0.0140 (z 0.4): no difference.

## H5 Fading the fires: SUPPORTED (fading does not pay either)

Opposite side, net of 1 cent, 30 minutes: hist -0.0022 (z -0.8), histu -0.0028 (z -2.6), thin10 -0.0024 (z -3.3), raw
-0.0016 (z -1.7), live +0.0084 (z 1.3). Fade "reached +0.25 ATR first": 50.7% on hist and histu, which a 1-cent cost
eats. The one cell that looks like an inverted signal, fading capped production fires to the close (+0.0135, z 2.0),
does not repeat on the uncapped set (+0.0015, z 0.4). The flat result is noise around zero, not an upside-down signal.

## What I would ship

1. **No selection rule that claims an edge.** None survives: 0 of about 135 buckets per set, 0 of 13 fixed rules across
   sets, and the model's top fifth is +0.007 ATR at best.
2. **A caution tag on the fire (advisory only, shadow first).** Three flags were worse than the rest in every fire set:
   RSI already past the zone (RSI <= 25 on a CALL, >= 75 on a PUT, so the RSI condition is not among those met), the
   first fire of the session in that ticker, and a fire within 0.05 ATR of a mapped level.

| Set | Flagged share | Flagged net (z) | Not flagged net (z), n, N | Flagged minus rest (z) | Second half only: rest, n, N, mean (z) | Periods where flagged is worse |
|---|---|---|---|---|---|---|
| hist | 58% | -0.0085 (-2.9) | +0.0008 (0.2), 18,624, 2,870 | -0.0094 (-2.5) | 7,694, 1,410, +0.0025 (0.5) | 7 of 12 years |
| histu | 41% | -0.0063 (-4.7) | -0.0027 (-2.2), 258,899, 2,986 | -0.0036 (-2.6) | 107,596, 1,489, -0.0014 (-0.8) | 10 of 12 years |
| thin10 | 47% | -0.0044 (-4.3) | -0.0025 (-2.7), 44,435, 2,496 | -0.0020 (-1.6) | 21,698, 1,237, -0.0019 (-1.5) | 6 of 10 years |
| live | 50% | -0.0196 (-2.3) | -0.0028 (-0.3), 1,578, 143 | -0.0168 (-1.5) | 409, 63, +0.0028 (0.1) | 7 of 8 months |

   The RSI flag alone is the strongest: hist -0.0257 (z -3.8) vs -0.0020, worse in 9 of 12 years; histu -0.0125 (z -3.1)
   vs -0.0038; live -0.0285 (z -2.2, n 586) vs -0.0074. The tag removes the worst half and leaves fires at about
   break-even, never at a profit. These flags were chosen after looking at all sets, so treat the sizes as upper bounds.
3. **Log the boosting score in shadow** next to each live fire and re-score once the live direction gate can be
   replayed (it reads the insight tables; that needs database access this lab did not have).

## Variants tried

About 175 cuts per fire set (135 buckets, 10 regime contrasts, 3 burst contrasts, 13 fixed rules, 6 caution flags,
4 volatility bins, 2 models by 2 quintile definitions) on 6 fire sets. Anything quoted with |z| under 3.5 is
exploratory.

## Not run

- Replay with the live direction gate (needs the database); so "what live would have fired" over history is not tested.
- Production-function signals after about 11:10 ET (the fast replay stops when the 200-bar window rolls); the rest of
  the day is covered only by my vectorised copy (thin10, raw).
- Stand-alone momentum fires: off in production; only the 426 "both" fires exist (histu `strategy=both` +0.0007, z 0.1).
- Model on horizons other than 30 minutes; option P&L; permutation importance.

## Files (all in this folder)

Scripts: `panel.py` (per-minute features and outcomes), `features.py` (join to a fire list), `gen_raw.py`,
`run_raw.py`, `run_live.py`, `run_hist.py` (fire sets), `analyze.py` (H1 to H5), `rules.py`, `suppress.py`,
`r1_detail.py`, `regime_vol.py`, `model_drivers.py`, `parity_placebo.py`, `live_window_check.py`.
Logs: `hist_out.txt`, `histu_out.txt`, `thin10_out.txt`, `thin_out.txt`, `raw_out.txt`, `live_out.txt`, `rules_out.txt`,
`suppress_out.txt`. Tables: `<set>_baseline.csv`, `<set>_baseline_by_block.csv`, `<set>_reach25.csv`,
`<set>_H1_buckets.csv`, `<set>_H1_walkforward_summary.csv`, `<set>_H2_model_oos.csv`, `<set>_H2_model_by_block.csv`,
`<set>_H2_model_insample.csv`, `<set>_H3_regimes.csv`, `<set>_H4_bursts.csv`, `<set>_H5_fade.csv`,
`rules_all_sets.csv`, `rules_walkforward_chain.csv`, `suppress_all_sets.csv`, `r1_detail.csv`, `r1_by_year.csv`,
`regime_vol.csv`, `model_drivers.csv`, `raw_parity.csv`, `raw_parity_placebo.csv`.
