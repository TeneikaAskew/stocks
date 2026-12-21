# brief-hitrate: can we know in advance which briefing setups will work?

**Short answer.** We can predict *how often* a card reaches T1, and the prediction is well calibrated out of
sample. But almost all of that predictability is the distance to T1: near targets get hit more often, far ones
less. No setup, bucket, model or rule reaches T1 more often than chance for its distance, and picking the
"high-probability" cards does not make more money per trade (the point estimate is lower). The honest card shows
a distance-based reach rate, not a "better" hit rate.

## Data and method

- Window: 2017-05-15 to 2026-11-18, SPY/QQQ/IWM, 2,380 session days.
- 13,439 brief sides with a trigger; 11,265 are full cards (trigger, stop and at least one target).
- Outcomes come from the repo's production rules (`scripts.analysis.level_study.trades`: 5-minute confirmed-close
  entry, day-type filter, structural stop, exits T1-or-loss / ratchet / hold, clean-bar touch source).
  3,591 cards traded (32% of cards) on 1,957 days.
- Walk-forward: every model, table, threshold and rule for year Y is fitted on years before Y. Test years are
  2020 to 2026 (2,672 trades, 1,440 days). "In-sample" is the fit on the training years.
- Standard errors are clustered by session day (the three tickers on one day count as one cluster).
- Units: ATR per trade (prior-session 14-day ATR) and R (own stop). One cent round trip is about 0.002 to
  0.003 ATR.
- Two chance baselines. The textbook one, R/(R+T), overstates because the session ends before far targets can
  be reached (it predicts 47%, the real rate is 35%). So each trade also gets a **mirror**: same fill bar, same
  stop and target distances, opposite direction. Hit rate minus mirror hit rate is the directional edge.
- Scripts: `build.py` (features and outcomes), `analyze.py` (every table; full output in `analyze.out`),
  `live_check.py`, `touch_sensitivity.py`. `build.py` reads `ledger/trades.csv`, written by (from the repo root,
  about 80 s): `python3 -m scripts.analysis.level_study.trades --maps <this folder>/maps_in --bars-dir <lab>/bars
  --entry confirmed-close-v1 --filter day-type-v1 --stop structural-v1 --exits t1-or-loss-v1,ratchet-v1,hold-v1
  --touch touch-extremes-v1 --out <this folder>/ledger` (`--touch raw --out .../ledger_raw` for the sensitivity run).

## Baseline (do nothing)

| Set | Trades | Days | T1 before stop | Mirror | Edge (z) | Ratchet ATR (z) | Hold ATR (z) | Exit at T1 ATR (z) |
|---|---|---|---|---|---|---|---|---|
| All production trades 2017-2026 | 3,591 | 1,957 | 34.7% | 34.0% | +0.5 pt (0.3) | +0.020 (2.1) | +0.026 (2.4) | +0.005 (0.7) |
| 2017-2019 | 919 | 517 | 37.0% | 32.9% | +4.0 pt (1.4) | +0.023 (1.2) | +0.035 (1.6) | +0.006 (0.4) |
| 2020-2026 (test years) | 2,672 | 1,440 | 33.9% | 34.4% | -0.8 pt (-0.5) | +0.019 (1.7) | +0.023 (1.9) | +0.005 (0.6) |
| Refused by filter: other side printed first | 1,255 | 863 | 30.8% | 28.4% | +2.2 pt (1.0) | +0.012 (0.8) | +0.003 (0.2) | +0.002 (0.1) |
| Refused by filter: late and flat | 242 | 220 | 19.8% | 26.9% | -7.0 pt (-1.7) | -0.039 (-1.9) | -0.043 (-2.1) | -0.033 (-1.7) |

Across all cards, 11.1% both trade and reach T1 (SE 0.3 pt, 11,265 cards). The "late and flat" filter removes
trades that lose; "other side printed first" removes trades that look like the ones it keeps.

## H1. Reach rate depends on target distance: SUPPORTED. Any bucket beats chance: NOT SUPPORTED.

Trigger-to-T1 distance in ATR (the builder never places T1 nearer than 0.25 ATR). `h1_distance_buckets.csv`.

| T1 distance | In-sample 2017-2021: trades, hit, mirror | Out-of-sample 2022-2026: trades, hit, mirror, edge z | Formula R/(R+T) |
|---|---|---|---|
| 0.25-0.30 | 226, 64.2%, 57.0% | 241, 59.8%, 58.1%, 0.1 | 65% |
| 0.30-0.40 | 402, 50.2%, 48.4% | 426, 49.8%, 49.4%, 0.1 | 58% |
| 0.40-0.50 | 278, 39.6%, 38.8% | 334, 36.5%, 44.3%, -1.6 | 50% |
| 0.50-0.70 | 340, 26.5%, 28.5% | 400, 32.0%, 26.5%, 1.4 | 43% |
| 0.70-1.00 | 192, 14.1%, 16.1% | 289, 14.5%, 14.5%, 0.0 | 35% |
| over 1.00 | 195, 6.2%, 4.1% | 268, 4.9%, 4.1%, 0.4 | 26% |

Reach falls from about 60% to about 5% with distance and the table holds out of sample. In no bucket is the
reach rate distinguishable from its mirror (largest |z| 1.6, and that one is negative). Money per trade
(ratchet, ATR) is small and positive in most buckets and does not rise with reach rate.

## H2. A walk-forward model predicts T1 reach with calibrated probabilities: SUPPORTED, but it is the distance.

Pooled 2020-2026, each year predicted from earlier years. `h2_model_metrics.csv`, `h2_reliability.csv`.

| Model (production trades, T1 before stop) | AUC in-sample | AUC out-of-sample (95%) | Brier skill vs base rate, out-of-sample |
|---|---|---|---|
| Base rate | 0.50 | 0.48 | 0% |
| Formula R/(R+T), no fitting | 0.76 | 0.74 (0.72-0.76) | 8.5% (overstates the level) |
| Table by T1 distance bucket | 0.73 | 0.72 (0.70-0.74) | 13.5% |
| Logistic, distance only (3 inputs: fill-to-T1, risk, their ratio) | 0.78 | **0.76 (0.74-0.78)** | **18.2%** |
| Logistic, all 09:25 features | 0.77 | 0.73 (0.71-0.75) | 14.0% |
| Gradient boosting, all 09:25 features | 0.84 | 0.73 (0.71-0.75) | 14.0% |
| Logistic, 09:25 + entry-bar features | 0.80 | 0.75 (0.73-0.77) | 16.7% |
| Gradient boosting, 09:25 + entry-bar features | 0.86 | 0.75 (0.73-0.76) | 16.1% |

Reliability of the distance-only logistic by decile, out of sample: predicted 4%, 10%, 17%, 24%, 30%, 37%, 44%,
52%, 61%, 75%; observed 3%, 9%, 16%, 27%, 33%, 37%, 40%, 49%, 55%, 71%. Calibrated.

The other features (gap, premarket range, position in prior day's range, daily RSI, prior-day strat type,
ATR5/ATR14, day of week, level types, levels between, entry minute, range so far, relative volume, VWAP side and
more) add nothing out of sample: the three-input distance model beats every larger model, and the boosted
model's large in-sample gain (0.86) disappears (0.75). Direct test: the boosted model's disagreement with the
distance model carries no information (slope 0.04, z 0.3; `h2_beyond_distance.csv`). Adding "other side printed
first" as a feature over all entered sides changes nothing (AUC 0.758 with and without).

At 09:25, over all cards (target: trades and reaches T1, base 11.1%): boosting AUC 0.71, Brier skill 5%;
top decile predicted 28%, observed 26%; bottom decile predicted 1.7%, observed 1.6%. Most of that skill is
predicting whether the card trades at all (see "Will the card trade?" below).

## H3. Selecting the top setups raises reach rate AND does not lower money: NOT SUPPORTED.

Threshold fixed on training years; out of sample 2020-2026. `h3_selection.csv`.

| Selection | Set | Trades | Days | T1 reach | Ratchet ATR (SE) | Hold ATR (SE) | Ratchet R | Hold R |
|---|---|---|---|---|---|---|---|---|
| none | all | 2,672 | 1,440 | 33.9% | +0.019 (0.011) | +0.023 (0.012) | +0.062 | +0.069 |
| boosting, top half | selected | 1,322 | 943 | 50.1% | +0.009 (0.014) | +0.015 (0.016) | +0.021 | +0.030 |
| | rejected | 1,350 | 971 | 18.2% | +0.029 (0.015) | +0.030 (0.015) | +0.103 | +0.108 |
| | selected minus rejected | | | +31.9 pt | -0.020 (z -1.2) | -0.016 (z -0.8) | -0.082 | -0.077 |
| boosting, top 30% | selected | 781 | 624 | 57.1% | +0.004 (0.017) | +0.014 (0.021) | +0.020 | +0.036 |
| | rejected | 1,891 | 1,220 | 24.4% | +0.025 (0.013) | +0.026 (0.013) | +0.080 | +0.083 |
| 09:25-only logistic, top half | selected | 1,356 | 961 | 48.4% | +0.007 (0.014) | +0.018 (0.016) | +0.044 | +0.067 |
| | rejected | 1,316 | 936 | 19.1% | +0.031 (0.015) | +0.028 (0.015) | +0.082 | +0.072 |

Every one of the 12 probability selections raised reach rate by 28 to 35 points and every one had lower ratchet
money per trade than the trades it rejected (-0.009 to -0.033 ATR, none significant). A model trained to predict
money directly did no better (selected +0.010, rejected +0.027 ATR). A higher hit rate here means a nearer
target, not a better trade.

## H4. A simple rule captures the model's lift: SUPPORTED for reach rate, and it shows why that lift is worthless.

Best rule of at most two conditions, searched over about 13,900 candidates on the training years of each fold.
`h4_rules_by_fold.csv`, `h4_rules_oos.csv`.

- The winner in every fold is the same idea: T1 close to the fill (within about 0.32 to 0.40 ATR) and a card
  target-to-stop ratio under about 1.6. Fitted on all years: `tr_card <= 1.59 AND fill_t1_atr <= 0.324`.
- Out of sample it selects 28% of trades: reach 58.0% (748 trades, 611 days) vs 24.6% for the rest. The model's
  top 30% reaches 57.1%, so the rule captures all of the model's lift.
- Its mirror reaches 58.9%, so the edge is -1.5 points (z -0.5). Ratchet money: +0.001 ATR selected vs +0.026
  rejected (difference -0.025, z -1.3).
- Rule searched for money instead ("gap at least 0.215 ATR and ATR under 1.57% of price"): out of sample +0.034
  vs +0.014 ATR ratchet (difference +0.019, z 0.8; hold +0.035, z 1.4). Not significant after a 13,900-rule
  search: exploratory only.
- Fixed rule, no search, "T1 within 0.30 ATR": 2020-2026 reach 60.4% vs 30.1%, mirror 59.9%, ratchet +0.008 vs
  +0.020 ATR.

## H5. Per trigger level and per ticker: NOTHING SURVIVES the correction; SPY vs IWM is the only persistent pattern.

24 groups compared, Bonferroni needs |z| of 3.08. `h5_groups.csv`, `h5_stability.csv`.

- Trigger level type cannot be compared: 3,455 of 3,591 trades trigger on the premarket high or low.
- T1 at the prior close reaches 54.9% vs 33.8% for the rest (z 4.8), but its mirror reaches 46.6%: the targets
  are simply nearer. Edge vs the rest z 1.0.
- SPY: edge +5.2 points (z 2.3), +6.8 points vs the other two (z 2.9), above them in 8 of 10 years; ratchet
  +0.027 ATR vs the rest (z 2.2). IWM: ratchet -0.034 ATR vs the rest (z -2.4), edge above the rest in 1 of
  10 years. The ticker ranking in training years repeats in the next year 86% of the time (21 pairs). Just under
  the corrected threshold: treat as exploratory, worth a note, not a rule.
- Side (CALL/PUT), stop level type, T1 level type: no difference; a group's lead in training years carries into
  the next year 59% of the time overall, barely above a coin.

## Feature scan and the one lead worth following (exploratory)

Top third minus bottom third for each of 36 features, terciles from earlier years (`feature_scan.csv`;
Bonferroni needs |z| 3.2). Every feature that moves the reach rate out of sample is a distance or range proxy and
leaves the edge and the money unchanged. The exception is the daily trend position: trades taken **with** an
already stretched move do worse.

Position of the prior close in the prior 20 sessions' range, signed in the trade's direction, thirds fixed in
advance (`extra_trend_position.csv`):

| Period | Side is | Trades | Reach | Mirror | Edge (z) | Ratchet ATR (z) | Hold ATR (z) |
|---|---|---|---|---|---|---|---|
| 2017-2019 | against the 20-day move (lower third) | 394 | 38.1% | 32.1% | +5.9 pt (1.3) | +0.036 (1.3) | +0.038 (1.3) |
| 2017-2019 | with it (upper third) | 269 | 32.3% | 37.9% | -5.6 pt (-1.1) | -0.009 (-0.3) | -0.008 (-0.2) |
| 2020-2026 | against (lower third) | 1,127 | 35.8% | 32.5% | +2.9 pt (1.1) | +0.026 (1.5) | +0.036 (1.9) |
| 2020-2026 | middle | 729 | 36.6% | 36.1% | +0.4 pt (0.1) | +0.042 (2.1) | +0.041 (2.0) |
| 2020-2026 | with (upper third) | 816 | 29.0% | 35.6% | -6.9 pt (-2.5) | -0.011 (-0.7) | -0.012 (-0.7) |
| 2020-2026 | against minus with | | +6.7 pt | | +9.8 pt (2.5) | +0.037 (1.5) | +0.049 (1.8) |

Same sign in both periods, and in 7 of 10 years for ratchet money, but it came out of a 36-feature scan, the
money difference is not significant and three years (2017, 2024, 2025) carry most of it. Not ready for a rule;
the cheapest next test is a "stretched, trading with the move" caution tag tracked live.

## Will the card trade at all? (calibrated, useful on the card)

Probability the trigger confirms and passes the filter, from 09:25 features (`extra_trade_probability_*.csv`):
boosting AUC 0.68 out of sample, Brier skill 9%; quintiles predicted 15%, 24%, 35%, 42%, 50%, observed 13%,
22%, 35%, 44%, 49%. The simple version, by distance from the 09:25 price to the trigger, published from earlier
years vs observed 2020-2026: 0.05-0.10 ATR 40% vs 41% (710 cards); 0.10-0.20 ATR 37% vs 40% (3,266);
0.20-0.35 ATR 28% vs 31% (2,630); over 0.35 ATR 17% vs 16% (1,565).

## What I would put on the card

A reach rate from the T1 distance, stated as what it is. Published from earlier years and checked on 2020-2026
(`card_table_walkforward_calibration.csv`, `card_table_walkforward_calibration_allcards.csv`):

| T1 distance from trigger | Reach T1 before stop, once the trade is on: published / observed (trades) | Card trades AND reaches T1: published / observed (cards) | Ratchet ATR per trade (SE) |
|---|---|---|---|
| 0.25-0.30 ATR | 62% / 60% (336) | 18% / 17% (1,208) | +0.008 (0.022) |
| 0.30-0.40 ATR | 50% / 49% (602) | 17% / 16% (1,857) | +0.015 (0.018) |
| 0.40-0.50 ATR | 38% / 36% (451) | 12% / 12% (1,321) | -0.012 (0.020) |
| 0.50-0.70 ATR | 27% / 32% (561) | 9% / 11% (1,709) | +0.056 (0.023) |
| 0.70-1.00 ATR | 16% / 14% (379) | 4% / 4% (1,186) | +0.027 (0.027) |
| over 1.00 ATR | 8% / 4% (343) | 2% / 1% (929) | +0.006 (0.028) |

Wording that stays honest: "T1 is 0.35 ATR away: reached before the stop on about half of trades like this.
That is what the distance alone gives; a nearer target is hit more often and pays less." Do not sort or
highlight cards by this number: it does not rank money.

## Check on the live 2026 legs (`live_check.py`, `live_check.csv`)

The 311 live legs that filled in 2026 use the live card's own trigger, stop and T1 and an instant touch fill, so
they are a different rule from the ten-year study. 230 could be walked on stored bars (39 are after the stored
bars end on 2026-12-07, 10 have no T1, 31 have T1 at or behind the fill, 1 fill bar was not found). Walked from
the bar after the fill, raw highs and lows:

| Live legs | n | Days | T1 before stop | Mirror | Edge (z) | Formula R/(R+T) |
|---|---|---|---|---|---|---|
| All walked | 230 | 98 | 53.0% | 50.4% | +2.6 pt (0.6) | 61% |
| T1 under 0.15 ATR from the fill | 78 | 55 | 79.5% | 70.5% | +9.0 pt (1.2) | 82% |
| 0.15-0.30 ATR | 54 | 38 | 57.4% | 57.4% | 0.0 pt (0.0) | 60% |
| 0.30-0.50 ATR | 23 | 21 | 26.1% | 30.4% | -4.3 pt (-0.3) | 46% |
| over 0.50 ATR | 41 | 32 | 14.6% | 7.3% | +7.3 pt (0.9) | 32% |

Same picture on live data: the reach rate is set by how near T1 is, and it is not distinguishable from the
mirror. The live card's T1 is much nearer than the study's (median 0.21 ATR vs 0.48 ATR), which is why its raw
hit rate looks higher. The file's own "T1 first" rate on these legs is 52.6%, against 53.0% from this walk.
Small sample (98 days): a check, not a result.

## Touch source sensitivity (`touch_sensitivity.py`)

Raw highs and lows instead of the clean-bar touch source: 3,592 trades instead of 3,591, reach 34.7% in both,
bucket reach rates identical to the third decimal except one (37.9% vs 38.0%); ratchet +0.016 ATR instead of
+0.020, hold +0.024 instead of +0.026. The findings do not depend on the touch source.

## How many things were tried

H1: two fixed bucketings (the first distance edges were redrawn once after two buckets came out empty).
H2: 18 model-by-population fits, no tuning. H3: 13 selections. H4: about 13,900 candidate rules per fold for each
of two objectives, plus 3 fixed rules. H5: 24 groups by 4 measures. Feature scan: 36 features by 4 measures.
Trend position: 2 features, 2 populations, 3 periods. Card-trades model: 4 fits. Live check: 2 bucketings.

## Not run

- The 39 live legs after 2026-12-07 (no stored bars), and a like-for-like replay of the live card's trigger rule
  over ten years (the maps here carry the study's trigger, 96% premarket high or low; live legs trigger on many
  level types).
- The guides-on-blank ladder and second attempts. The mirror baseline and the models were not rerun under raw
  touch (only the headline table was).
- The 700 sides that confirmed but have no target are not cards and are left out. The 785 sides that opened
  through the trigger count as cards that did not trade (production rule) and were not walked.
- Model tuning (one setting each), option P&L, slippage beyond one cent.
