# r2-runner: can runner days be told apart early?

**Short answer: no.** Nothing known by the entry bar, and nothing known at the T1 touch, separates runner trades from
the rest well enough to change what to do. Every hold-or-take-T1 switch chosen in training ended up equal to, or
slightly worse than, "hold everything to the close" out of sample. The one thing that does carry information
(how many of the other two tickers are already in the same-side trade) only says where holding pays most; it never
says "take T1 instead". Nothing to ship beyond what round one already concluded: do not exit at T1.

76 variants were tried in total (H1 18, H2 10, H3 22, H4 2, H5 17, the extra "alone" exit 7). No winner is claimed.

## Data and method

- Trades: the ten-year production-rule brief ledger saved by the `brief-markout` track (confirmed 5-minute close,
  day-type filter, structural stop), 3,591 trades on 1,957 sessions, May 2017 to November 2026, with R under
  exit-at-T1 (`t1_or_loss`), ratchet and hold-to-close, and each trade's minute path from fill to close. Not rebuilt.
- Features (`build.py`): computed from the 1-minute bars using only bars before the fill bar. Opening range of the
  first 5/15/30 minutes in ATR (truncated at the entry when the entry comes earlier: half of the trades fill before
  09:45), where price sits in the range so far, first-5-minute drive, volume to the same minute against the trailing
  20-session mean, gap and how much of it has been given back, path travelled before the trigger, premarket range.
  Ranges use candle bodies so a bad-print wick cannot inflate them.
- Walk-forward (`analyze.py`): test year Y = 2020 to 2026, trained on all years before Y. Every threshold, split,
  model and hold-or-T1 choice is fitted on the training years only. Out of sample = 2,672 trades on 1,440 sessions.
  "In sample" = the same rule scored on its own training years.
- Statistics: one session (all three tickers, both sides) is one cluster. ATR per trade = R x stop distance in ATR.
- Cost: one cent a share is about 0.002 ATR per trade (mean ATR 5.13 dollars); it does not change any conclusion.

Baseline, out of sample 2020 to 2026 (`baselines.csv`):

| Exit | ATR per trade | z | R per trade |
|---|---|---|---|
| Exit at T1 (or stop, or close) | +0.005 | 0.6 | +0.027 |
| Ratchet | +0.019 | 1.7 | +0.062 |
| Hold to close | +0.023 | 1.9 | +0.069 |
| Hold minus T1 (paired) | +0.018 | 2.6 | |

Runner rate (hold R at or above +1) 19.7%, full stop 40.5%, T1 touched 33.9%. Over the ten years runners made
+528 ATR and everything else lost 434 ATR (net +93), so the lead was right about where the money is.

## H1 Opening features predict runners: not supported

`h1_models.csv`, `h1_folds.csv`, `h1_univariate.csv`, `h1_top_quintile_decile.csv`

| Outcome | Features | Model | AUC in sample | AUC out of sample (SE) | Base rate | Top-decile rate | Lift |
|---|---|---|---|---|---|---|---|
| Runner (R >= 1) | opening only | logistic | 0.60 | 0.54 (0.016) | 19.7% | 19.6% | 0.99 |
| Runner | opening only | boosted trees | 0.83 | 0.53 (0.015) | 19.7% | 20.4% | 1.04 |
| Runner | card geometry only (stop and T1 distance, entry minute) | logistic | 0.57 | 0.59 (0.016) | 19.7% | 24.0% | 1.22 |
| Runner | everything | logistic | 0.63 | 0.55 (0.016) | 19.7% | 21.5% | 1.09 |
| Runner | everything | boosted trees | 0.84 | 0.54 (0.016) | 19.7% | 16.9% | 0.86 |
| Top quintile of ATR per trade | opening only | logistic | 0.62 | 0.53 (0.017) | 20.0% | 27.8% | 1.39 |
| Top quintile of ATR per trade | everything | logistic | 0.63 | 0.54 (0.016) | 20.0% | 28.7% | 1.43 |
| Full stop | opening only | logistic | 0.63 | 0.59 (0.012) | 40.5% | 55.3% | 1.36 |
| Full stop | everything | logistic | 0.69 | 0.64 (0.011) | 40.5% | 59.3% | 1.46 |

- Opening features alone rank runners barely above chance (0.53 to 0.54, about two standard errors from 0.50) and the
  top decile holds no more runners than average. The worst single test year is below 0.50 for every model that
  uses them (0.46 to 0.47).
- No single feature reaches 0.55 in both halves: first-5-minute drive efficiency 0.545 then 0.537, path efficiency
  0.549 then 0.519; relative volume, opening-range size, gap and gap fill all sit between 0.44 and 0.52.
- The 1.4 lift on "top quintile of ATR" is a prediction of big moves, not of winners: the flagged decile has stops of
  0.68 ATR against 0.40 and absolute outcomes of 0.50 ATR against 0.37, and its hold result is not different from the
  rest (+0.008 ATR, z 0.2, opening features; +0.041, z 1.0, with geometry added).
- What predicts a full stop is stop distance (the card geometry alone gives 0.64), which round one already found.

## H2 Size rule (hold predicted runners, T1 for the rest): not supported

`h2_size_rule.csv`. Out of sample, ATR per trade.

| Rule | Share held | In sample | Out of sample | vs hold all (z) | vs T1 all (z) |
|---|---|---|---|---|---|
| Hold all | 100% | | +0.0227 | | |
| T1 all | 0% | | +0.0049 | | |
| Ratchet all | | | +0.0187 | | |
| Ridge on (hold minus T1), everything | 73% | +0.030 | +0.0222 | -0.0005 (-0.2) | +0.017 (2.9) |
| Ridge on (hold minus T1), opening only | 77% | +0.030 | +0.0211 | -0.0016 (-0.6) | +0.016 (2.8) |
| Boosted regression, everything | 73% | +0.048 | +0.0200 | -0.0027 (-1.0) | +0.015 (2.5) |
| Logistic runner score, training cut, everything | 89% | +0.027 | +0.0184 | -0.0043 (-1.8) | +0.014 (2.2) |
| Boosted runner score, training cut, opening | 40% | +0.042 | +0.0120 | -0.0108 (-2.2) | +0.007 (1.8) |
| Perfect foresight (upper bound) | 19% | | +0.0726 | | |

All eight rules land below "hold all"; they beat "T1 all" only in proportion to how much they hold. The more a rule
trusts its runner score, the more it loses. In R the best rule gives +0.066 against +0.069 for hold all.

## H3 Selection (trade only predicted runners): not supported

`h3_selection.csv`, `h3_gbm_robustness.csv`, `h3_gbm_by_year.csv`. Hold to close, out of sample.

| Rule | Trades kept | ATR per trade (z) | ATR per year | Rejected trades, ATR per trade |
|---|---|---|---|---|
| Take all | 100% (2,672) | +0.023 (1.9) | 8.7 | |
| Logistic, opening, top half | 43% | +0.027 (1.8) | 4.4 | +0.020 |
| Logistic, everything, top 30% | 25% | +0.025 (1.3) | 2.4 | +0.022 |
| Boosted, everything, training cut | 35% | +0.026 (1.6) | 3.5 | +0.021 |
| Boosted, opening, training cut (best of 12) | 36% (959) | +0.041 (2.3) | 5.6 | +0.013 |

- Every one of the 12 rules earns less ATR per year than taking everything, because the rejected trades are still
  positive.
- The best rule's per-trade figure is exploratory: selected minus rejected is +0.029 ATR (SE 0.021, z 1.4); its own
  training years promised +0.20 a trade; in 2023 it selected -0.019 while all trades made +0.042; and across nine
  nearby settings of the same model the selected-minus-rejected gap runs from +0.001 to +0.029 (z 0.03 to 1.4), with
  yearly totals of 3.2 to 6.3 ATR against 8.7.
- Selecting on "another ticker is already in the same-side trade" (`breadth_rules.csv`): at least one, +0.031 a trade
  (z 1.4, 646 trades, 2.8 ATR a year); both, +0.071 (z 1.7, 133 trades, 1.4 ATR a year). Positive, thin, unproven.

## H4 Time of entry as a hold-or-T1 switch: not supported

`h4_buckets.csv`, `h4_time_switch.csv`

| Entry | Period | Trades | T1 exit | Hold | Hold minus T1 (z) | Runner rate |
|---|---|---|---|---|---|---|
| Before 10:00 | 2017-19 | 726 | +0.003 | +0.027 | +0.025 (2.0) | 21% |
| Before 10:00 | 2020-26 | 2,013 | +0.003 | +0.026 | +0.023 (2.7) | 21% |
| 10:00 to 10:30 | 2017-19 | 150 | +0.003 | +0.014 | +0.011 (0.4) | 17% |
| 10:00 to 10:30 | 2020-26 | 498 | +0.018 | +0.022 | +0.005 (0.5) | 17% |
| After 10:30 | 2017-19 | 43 | +0.064 | +0.245 | +0.181 (1.6) | 28% |
| After 10:30 | 2020-26 | 161 | -0.008 | -0.010 | -0.002 (-0.1) | 8% |

Training picked "hold" in every bucket in every year, so the switch is identical to hold all (+0.0227). Allowing
ratchet as a third choice gave -0.0009 against hold all (z -0.9). What the table does show: the gain from holding
past T1 is earned on entries before 10:00; for later entries holding and taking T1 are the same, and entries after
10:30 are flat either way (the strong 2017-19 figure was 43 trades and did not repeat).

## H5 At the T1 touch, hold or take profit: not supported as a switch

`h5_baseline.csv`, `h5_buckets.csv`, `h5_rules.csv`, `breadth_groups.csv`. Trades that touched T1 before the stop:
896 out of sample on 633 sessions.

| After the T1 touch | 2017-19 (339 trades) | 2020-26 (896 trades) |
|---|---|---|
| Hold to close minus taking T1, ATR per touched trade | +0.080 (z 2.4) | +0.054 (z 2.7) |
| Ratchet minus taking T1 | +0.048 (z 1.9) | +0.041 (z 2.6) |

- Six single-feature switches (minutes to T1, clock time of the touch, speed to T1, relative volume, distance to T2,
  minutes left): in every training window "always hold" beat every split, so each rule equals always hold.
  (With ratchet as the alternative, one split on minutes-to-T1 was picked in some years and gave -0.006 against
  always ratchet, z -0.8.)
  Two models on all twelve touch features did worse than always hold: ridge -0.006 (z -1.5), boosted -0.012 (z -1.7).
- Speed to T1 does not help. Fast touches (within 31 minutes) looked best in 2017-19 (+0.16, z 2.6) and were the
  weakest group afterwards (+0.03, z 0.8); slow touches (over 106 minutes) gave +0.063 (z 3.0).
- Time of day of the touch is flat: +0.062, +0.040, +0.056 for early, middle and late touches.
- Two gradients hold in both periods, neither ever turning negative, so neither is a reason to take T1:
  relative volume at the touch (low +0.014, middle +0.052, high +0.093 out of sample) and the number of other
  tickers already in the same-side trade at the touch:

| Other tickers already in, same side, at the T1 touch | 2017-19 hold minus T1 | 2020-26 hold minus T1 (z, trades) |
|---|---|---|
| None | +0.032 | +0.023 (0.8, 296) |
| One | +0.069 | +0.047 (1.7, 344) |
| Both | +0.145 | +0.099 (2.1, 256) |

## Extra: is "trading alone" an early tell? No

`alone_exit_checkpoints.csv`, `alone_exit_wf.csv`. After the fact, a trade whose side triggered on one ticker only
lost 0.051 ATR (z -3.9, 932 trades) and three-ticker sides made +0.111 (z 3.4, 702 trades), which restates round
one. Tested as a rule: at a checkpoint (15, 30, 60 or 90 minutes after the fill, or 11:30, or 12:00), exit any trade
still open with no other ticker in on its side. Out of sample the exited trades' remaining move was not negative at
any checkpoint (+0.002 to +0.016 ATR, z 0.1 to 1.2), so the rule changed nothing (-0.001 to -0.004 against hold all);
the checkpoint chosen in training (60 minutes, which looked like +0.010 there) gave -0.0025 (z -0.7). The loss on
"alone" trades has already happened by the time they can be recognised: being alone is a result of failing, not a
warning of it. Trades that do have company at the checkpoint went on to make +0.03 to +0.04 ATR (z 1.8 to 2.3).

## What I would ship

No new rule. Keep round one's conclusion (hold to the close or ratchet; do not exit at T1) for every trade and every
entry time. If the card shows anything at the T1 touch, the only reading with support in both periods is the count
of other tickers already in the same-side trade: holding past T1 was worth about +0.10 ATR with both in and about
+0.02 with none. That is a description of where holding pays, from two terciles of a few hundred trades, not a
tested switch, and it should be labelled as such.

## Caveats

- 2017 to 2019 (919 trades) is training only; out-of-sample figures cover 2020 to 2026.
- OR15 and OR30 are "range so far" for the half of trades that fill before 09:45 and the three quarters before 10:00.
- Ranges and the gap-fill share use candle bodies, not wicks. Volume for a minute with no stored bar counts as zero.
- Runner defined in R leans on stop distance; that is why the ATR top-quintile outcome is reported beside it.
- One H5 model input (worst adverse move before T1) includes the touch bar's own adverse extreme, which can fall
  after the touch inside that minute; it only fed the two models that failed.
- Pooled out-of-sample AUC mixes seven yearly models; the fold mean is in `h1_models.csv` and tells the same story.

Scripts: `build.py` (features, `feat.parquet`), `analyze.py` (H1 to H5, `analyze.log`), `followup.py` (H3
robustness, H1 decile check), `breadth.py` (other-ticker counts), `alone_exit.py` (checkpoint exit).
