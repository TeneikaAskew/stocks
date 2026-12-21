# Track brief-advisory: can indicators warn that an open brief trade is about to stop out?

**Short answer.** Yes, they can warn, and the warning is accurate and well calibrated out of sample. No, acting on it
(exiting early) does not make money in the ten-year walk-forward: the best of 216 exit-on-warning variants is +0.007 R
a trade (z +1.2) and 24 are significantly worse than holding. The indicators add nothing beyond where price already
sits between the stop and T1. A reversal signature is not a usable exit. No "strength" reading improves on simply
always holding past T1 with the ratchet. So: a status line, not an exit instruction.

## Data, population and method

- Population: the 3,591 brief trades of 2017-01 to 2026-11 (1,957 sessions; SPY, QQQ, IWM) under production's rules,
  rebuilt with the repo command `scripts.analysis.level_study.trades` (confirmed-close-v1, day-type-v1,
  structural-v1, touch-extremes-v1; exits t1-or-loss-v1, ratchet-v1, hold-v1). Same count as the 2026-12-10 addendum.
  Fill equals the stored open on every one of the 3,591 rows (`parity.txt`).
- Checkpoints K = 0, 5, 10, 15, 30 minutes after the fill. A reading at K uses only bars closed before bar fill+K
  opens; the action price is that bar's open. Trades still open (neither T1 nor stop touched): 3,591 / 3,485 /
  3,348 / 3,204 / 2,814. The K=10 readings reproduce the prior study's ten-minute file on all 3,591 common trades
  (correlation 1.000 on every shared column, `parity_prior.csv`).
- Walk-forward: test year Y = 2020 to 2026, every direction, threshold and model fitted on years before Y only.
  Model-based action thresholds are chosen on earlier years' walk-forward scores, so those tests cover 2021 to 2026.
- Standard errors are clustered by session day (the three tickers on one day are one cluster).
- Variants tried: about 640 in all (111 single-indicator cells, 70 model configurations, 243 exit-on-warning
  policies, 108 stop-tightening cells, 27 reversal-exit cells, 64 selective hold-past-T1 policies, 20 live-leg cells). Nothing positive survives
  even before a multiple-comparison correction, so none is needed to read the verdicts.

### Baseline (do nothing), `baseline_by_year.csv`

| Period | Trades | Sessions | T1 first | Stop first | Neither | T1 exit, R | Ratchet, R | Hold, R | Ratchet, ATR |
|---|---|---|---|---|---|---|---|---|---|
| 2017-2019 | 919 | 517 | 37.0% | 40.3% | 22.7% | +0.002 (z 0.1) | +0.044 (z 0.8) | +0.066 (z 1.2) | +0.023 |
| 2020-2026 | 2,672 | 1,440 | 33.9% | 37.3% | 28.7% | +0.027 (z 1.2) | +0.062 (z 2.2) | +0.069 (z 2.3) | +0.019 |
| All | 3,591 | 1,957 | 34.7% | 38.1% | 27.2% | +0.021 (z 1.0) | +0.058 (z 2.3) | +0.068 (z 2.5) | +0.020 |

## H1. Single-indicator warnings separate stop-outs from T1 reaches: SUPPORTED (as a description)

Warned = the worst quarter of the reading, direction and cut fixed on earlier years. Ten minutes after the fill,
2020-2026, 2,490 open trades on 1,400 sessions, base stop-out rate 37.8% (`h1_pooled.csv`, by year in `h1_by_year.csv`):

| Reading at +10 min | AUC 2017-19 | AUC out of sample | Years above 0.5 | Stop-out, warned | Stop-out, not warned | T1 reach, warned / not |
|---|---|---|---|---|---|---|
| RSI(14) on 5-minute closes, low | 0.681 | 0.688 | 7 of 7 | 61.5% | 30.1% | 15.7% / 36.4% |
| RSI(14) on 1-minute closes, low | 0.683 | 0.684 | 7 of 7 | 58.6% | 30.9% | 16.9% / 36.1% |
| Price below session VWAP | 0.669 | 0.676 | 7 of 7 | 58.0% | 30.9% | 19.2% / 35.5% |
| EMA9 minus EMA20, low | 0.672 | 0.662 | 7 of 7 | 58.2% | 30.9% | 16.6% / 36.4% |
| Last-5-bar slope against | 0.621 | 0.632 | 7 of 7 | 52.2% | 33.1% | 20.7% / 34.8% |
| Close back through the trigger | 0.605 | 0.623 | 7 of 7 | 55.6% | 29.4% | 18.0% / 37.7% |
| 5-minute bar is a 2 against the trade | 0.582 | 0.592 | 7 of 7 | 48.4% | 30.8% | 22.5% / 37.2% |
| 2-2 reversal against the trade | 0.532 | 0.526 | 6 of 7 | 42.5% | 36.3% | 25.1% / 33.3% |
| Inside bar / outside bar | 0.50 | 0.50 / 0.51 | 3 of 7 | 37.8% / 42.1% | 37.8% / 37.5% | no separation |
| Volume vs session so far | 0.527 | 0.521 | 6 of 7 | 39.0% | 37.5% | no separation |
| Time of day | 0.520 | 0.556 | 7 of 7 | 41.8% | 35.8% | weak |
| *Geometry only: distance to stop, ATR* | 0.735 | 0.711 | 7 of 7 | 65.6% | 30.0% | 15.7% / 35.7% |
| *Geometry only: move since entry, R* | 0.656 | 0.675 | 7 of 7 | 62.6% | 29.7% | 16.5% / 36.2% |

The separation is real, stable every year and grows with time since the fill (5-minute RSI: AUC 0.55 at the fill, 0.64 at
5 min, 0.69 at 10, 0.72 at 15 and 30). But the plain distance to the stop separates better than any indicator. Because
the fill bar is a multiple of five minutes, the 1-minute and 5-minute "close back through the trigger" are the same
reading at these checkpoints.

## H2. A model predicts stop-out better than the base rate: SUPPORTED; the indicators add nothing to geometry

Out of sample 2020-2026, geometry plus indicators (`h2_metrics.csv`, `h2_by_year.csv`, `h2_calibration.csv`, `h2_gain.csv`):

| Checkpoint | Open trades | Base stop rate | Logistic AUC in-sample | Logistic AUC out of sample | Brier / base-rate Brier | Boosting AUC in-sample / out |
|---|---|---|---|---|---|---|
| At fill | 2,672 | 37.3% | 0.684 | 0.651 | 0.220 / 0.235 | 0.761 / 0.636 |
| +5 min | 2,599 | 37.9% | 0.713 | 0.695 | 0.210 / 0.236 | 0.781 / 0.693 |
| +10 min | 2,490 | 37.8% | 0.748 | 0.732 (se 0.011) | 0.198 / 0.236 | 0.811 / 0.717 |
| +15 min | 2,391 | 37.4% | 0.758 | 0.744 | 0.194 / 0.235 | 0.817 / 0.742 |
| +30 min | 2,097 | 34.7% | 0.769 | 0.753 | 0.185 / 0.228 | 0.829 / 0.747 |

- By year at +10 min the logistic AUC is 0.69 to 0.78 (2020: 0.702, 2021: 0.748, 2022: 0.690, 2023: 0.726, 2024: 0.749,
  2025: 0.778, 2026: 0.714). Gradient boosting overfits (in-sample 0.81) and is no better out of sample.
- Calibration at +10 min (logistic, deciles of predicted probability, out of sample): predicted 10/17/22/28/33/39/45/53/63/78%
  against observed 11/16/23/29/36/39/39/49/61/77%. The probability can be quoted as is.
- Indicators over geometry (AUC of all features minus geometry only, 95% bootstrap by session): logistic -0.001 at 5 min,
  +0.007 (0.001 to 0.014) at 10, -0.006 at 15, -0.004 at 30, so the one interval that clears zero is not repeated at
  any other checkpoint; boosting is between -0.001 and +0.002 at every checkpoint with every interval spanning zero. Indicators alone reach 0.695 at +10 min against 0.724 for geometry alone.
- The go-ahead side: the same model for T1 reach scores AUC 0.75 at the fill and 0.79 to 0.81 afterwards. At +10 min the top
  fifth of the score reaches T1 67.7% of the time and the bottom fifth 4.2% (2021-2026; base 31.6%; `h3_goahead_rates.csv`).

## H3. Acting on the warning adds value: NOT SUPPORTED (accurate, but costs money when acted on)

"Exit at the checkpoint bar's next open when warned" against "hold as planned", gain per trade over every trade in the
test years (`h3_policies.csv`, `h3_by_year.csv`). 216 variants: 15 warning sources x 5 checkpoints x 3 exits.

- **0 of 216 are better than holding at z > 2 in R; 24 are worse at z < -2; the best is +0.007 R (z +1.2).** 45 of the 216
  are above zero at all. In ATR units one cell of 216 reaches z 2.1 (the EMA and RSI rule at +5 min against hold, 91
  warned trades, +0.003 ATR), which is what chance gives.
- Model warning at +10 min (threshold chosen on earlier years, 2021-2026, 2,346 trades, 1,244 sessions): 226 warned trades
  stop out 70.8% of the time against 33.5% for the rest. Exiting them: in-sample +0.004 R a trade, out of sample
  **-0.009 R (z -1.2), -0.002 ATR** against the T1 exit; -0.005 R (z -0.8) against the ratchet; -0.003 R (z -0.4) against hold.
  Boosting at +10 min against the ratchet: -0.020 R (z -2.6), zero of six years positive.
- The prior study's rule (EMA9 below EMA20 and RSI below 50) at +10 min: 304 warned, stop-out 68.1% against 33.6%; exiting
  gives +0.006 R (se 0.005, z +1.1), the same answer as the prior study (+0.004, se 0.005). At +30 min the same rule
  loses: -0.016 R (z -1.9) against the T1 exit and -0.023 R (z -2.3) against the ratchet.
- Sequential monitor (exit at the first of the 5/10/15/30 checkpoints with a worst-10% score, `h3_sequential.csv`): 490 of
  2,346 trades exited early, 74.5% of them would have stopped out against 27.1% of the rest, and the policy still
  loses: -0.008 R against the T1 exit (z -0.7), -0.009 R against the ratchet and hold (z -0.8). With the cut trained on
  earlier years: in-sample +0.009, out of sample -0.013 R (z -1.5).
- Exiting on a "no-go" (bottom fifth of the T1 score): -0.020 R a trade at +10 min (z -1.7), -0.026 at +5 min (z -2.0).
- Exiting every open trade at the checkpoint: -0.03 R (T1 exit), -0.06 R (ratchet, z -2.4), -0.07 R (hold, z -2.5).

**Why an accurate warning does not pay** (`h3_why.csv`, worst 10% of the model score, 2021-2026): at +10 min the 189
warned trades are already 0.56 R under water and only 0.44 R from the stop. Exiting locks in -0.555 R; holding ends at
-0.523 R (T1 exit) or -0.514 R (ratchet), because the 77% that stop out lose only the remaining 0.44 R while the rest
recover. Price at the checkpoint already contains the warning. Early exit adds no extra round trip, so the 1 cent cost
does not change the answer; there is no edge for it to erase.

### Tightening the stop on a warning instead of exiting (`h3_tighten.py`, `h3_tighten.csv`)

On a worst-10% or worst-20% model warning at +5/10/15/30 min, move the stop to half or a quarter of the remaining distance,
or to the adverse extreme of the last five bars, then let the trade run (2021-2026, 2,346 trades, 1,244 sessions; the walk
reproduces the ledger's three exits on all 2,281 trades open at +5 min, `h3_tighten_parity.txt`).

- 72 warned variants: gains between -0.013 and +0.006 R a trade, z scores centred on zero (mean +0.08, sd 0.87). One reaches
  z > 2 (worst 10% at +15 min, half the distance, T1 exit: +0.005 R, z 2.2, +0.001 ATR at z 1.1; 5 of 6 years positive).
  One in 72 is chance; the same rule at +5 min is -0.011 R (z -1.6) and at +30 min -0.001 R.
- Control, tightening every open trade without a warning: -0.037 to +0.002 R a trade, negative in 35 of 36 cells (worst z -1.8).

Tightening on a warning is harmless and worthless; tightening everything costs money. **Not supported.**

## H4. A reversal signature is a usable exit: NOT SUPPORTED

Exit at the next open after the first signature at any time after the fill (no fitted parameter; `h4_reversal.csv`,
`h4_by_year.csv`, `h4_wf_choice.csv`). Gain per trade against holding:

| Signature | Trades signalled | 2017-2019, T1 exit | 2020-2026, T1 exit | All years, T1 exit | All years, ratchet | All years, hold |
|---|---|---|---|---|---|---|
| 5-minute close back through the trigger | 71% | +0.022 R (z 0.8) | -0.015 R (z -0.9) | -0.006 R (z -0.4) | -0.021 R (z -1.3) | -0.024 R (z -1.4) |
| 2-2 reversal bar against the trade | 80% | -0.005 R | -0.021 R (z -1.1) | -0.017 R (z -1.0) | -0.054 R (z -2.5) | -0.064 R (z -2.8) |
| Either | 88% | -0.000 R | -0.018 R | -0.013 R (z -0.8) | -0.051 R (z -2.3) | -0.061 R (z -2.5) |
| Close back by 0.20 ATR or more | 29% | +0.004 R | +0.003 R (z 0.4) | +0.003 R (z 0.5) | -0.002 R (z -0.4) | -0.008 R (z -1.1) |
| Two closes back in a row | 61% | +0.016 R | -0.010 R | -0.004 R | -0.009 R | -0.014 R |

In ATR the all-years figures are -0.001 (close back, T1 exit), -0.009 (ratchet) and -0.011 (hold). A 5-minute close back
through the trigger happens on 71% of trades before they resolve, so it is far too common to be a signal: 51% of
signalled trades stop out, but the exit price (-0.30 R on average) is no better than what holding those trades returns
(-0.29 R). The close-back variants looked positive in 2017-2019 (up to +0.03 R, none at z > 2) and were zero or negative in
2020-2026; picking the best variant on earlier years gives -0.005 R (T1 exit, z -0.4), -0.013 R (ratchet) and -0.017 R (hold).

## H5. A strength reading that says hold past T1: NOT SUPPORTED as a selective signal; always holding past T1 is supported

1,247 trades touched T1 before the stop (873 sessions). Readings are taken before the T1-touch bar
(`h5_features.csv`, `h5_policies.csv`, `h5_by_year.csv`).

- Holding past T1 with the ratchet instead of exiting at T1 is worth **+0.106 R per T1-reaching trade over ten years
  (se 0.033, z 3.2)** and +0.104 R out of sample 2020-2026 (907 trades, 637 sessions, z 2.7, +0.041 ATR). Holding to the
  close: +0.137 R (z 3.4), +0.124 R out of sample (z 2.7).
- 32 selective rules ("hold only when the reading is strong, else take T1": 15 readings x two cuts, plus two models), each
  scored against both ways of holding (64 rows): **none beats always holding at z > 2, 17 are worse at z < -2**; the
  best is +0.008 R (minutes from fill to T1, z +0.6). Holding only the stronger half by 1-minute RSI loses 0.067 R per
  T1 trade (z -2.4) because the "weak" half still extends (+0.13 R).
- The direction is the opposite of a strength reading: a wider EMA9-EMA20 spread and a higher 5-minute RSI at the touch
  go with slightly *less* extension (rank correlation -0.11 and -0.08). The readings that rank extension at all
  (out-of-sample AUC 0.60 to 0.63) are a slower trip to T1, a later time of day and a larger T1.

## Transfer check on the live 2026 legs (exploratory)

`live_check.py` scores the live filled legs with the model trained only on the 2017-2025 ledger. 196 of 311 legs could
be scored (74 are after 2026-11-18, where the lab maps carry no ATR; 9 have no T1; 31 have the fill at or beyond the
stop or T1). At +10 min 131 legs were open on 72 sessions: AUC 0.743; the worst-10% warning flags 16 legs that stopped
out 81% of the time against 30% for the rest. Exiting them: +0.026 R per open leg (z +1.0) at +10 min, +0.031 at +5,
-0.050 at +15 (z -1.0), +0.027 at +30. Twenty cells on 72 sessions with mixed signs: the accuracy transfers to live
legs, the exit value is not shown.

## Recommendation

1. Ship the warning as information only: a calibrated stop-out probability (logistic on distance to stop, distance to T1
   and move since entry; the indicators are optional) at +10 and +15 minutes, quoted with the walk-forward rates
   (warned about 70 to 77% stop out, the rest about 33%; go-ahead top fifth reaches T1 about 68%, bottom fifth about 4%).
2. Do not tell the trader to exit on it or to tighten the stop on it, and do not build a reversal exit: every version
   tested loses a little or does nothing.
3. Keep holding past T1 with the ratchet on every trade; do not gate it on a strength reading.
4. The stop-out problem is not solved by an in-trade indicator. Whatever improves it has to act before or at entry
   (trade selection, stop distance), which other tracks test.

## Not run

- Scaling out (a partial exit) on a warning; only the full exit and the tightened stop were tested.
- A warning tested on live legs after 2026-11-18 (no ATR in the lab maps for those sessions).
- Checkpoints beyond 30 minutes and readings between checkpoints.

## Files

Scripts (run in this order from this folder): `build_panel.py`, `h123.py`, `h45.py`, `h3_seq.py`, `h3_goahead.py`,
`h3_tighten.py`, `live_check.py`, `parity_prior.py`. The ledger is `ledger/trades.csv` (repo command; log in `ledger/run.log`).
Tables: `baseline_by_year.csv`, `h1_pooled.csv`, `h1_by_year.csv`, `h2_metrics.csv`, `h2_by_year.csv`,
`h2_calibration.csv`, `h2_gain.csv`, `h3_policies.csv`, `h3_by_year.csv`, `h3_why.csv`, `h3_sequential.csv`,
`h3_by_group.csv`, `h3_goahead_rates.csv`, `h3_goahead_policy.csv`, `h3_tighten.csv`, `h4_reversal.csv`, `h4_by_year.csv`,
`h4_wf_choice.csv`, `h5_features.csv`, `h5_policies.csv`, `h5_by_year.csv`, `live_check.csv`, `parity_prior.csv`.
