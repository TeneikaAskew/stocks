# r2-regime: does a regime known at 09:25 tell good brief trades from bad ones?

**Short answer.** Two regime effects show up out of sample, both small and neither clears a strict
multiple-comparison bar on its own.

1. **Volatility (the lead).** It reproduces, but it is mostly "the high-volatility third is weak", it is absent
   in 2017-2019, and its family-wise p is 0.06 to 0.08. Not proven.
2. **Trend.** The hypothesis as written is wrong. Trades WITH the higher-timeframe direction do **not** beat
   trades against it. The reverse holds: counter-trend cards beat with-trend cards on every one of seven trend
   definitions, in 2017-2019 and in 2020-2026. As a family the direction is unlikely to be chance (p 0.002 to
   0.03 by permutation), but no single definition clears the bar (largest single |z| 2.9 against a bar of 3.7).

No rule here is ready to gate trades. The most defensible card item is a context line to track forward, not a
filter (see "Card rule" at the end).

## Data and method

- Trades: round one's production-rule ledger, reused (`brief-hitrate/verify/T.parquet` and `V.parquet`):
  3,591 brief trades on 1,957 sessions, 2017-05-15 to 2026-11-18, SPY/QQQ/IWM. Confirmed 5-minute-close entry,
  day-type filter, structural stop; outcomes under exit-at-T1, ratchet and hold-to-close.
- Regime features use completed sessions only (daily regular-session bars, shifted one session) plus the 09:25
  map (gap, premarket range). Weekly and monthly bars are the prior completed week and month. My ATR14 matches
  the map's production ATR (correlation 0.996, median ratio 0.999).
- Walk-forward: tercile thresholds, rule directions and models for year Y are fitted on years before Y.
  Out-of-sample (OOS) is 2020-2026 (2,672 trades, 1,440 sessions). In-sample (IS) is 2017-2019 (919 trades).
- Standard errors are clustered by session (three tickers on a day are one cluster).
- No-edge baselines: the **mirror** (same fill bar, same stop and target distances, opposite direction; from
  round one) and the formula 1/(1+T). "Edge" = T1 reach minus mirror reach. The formula predicts 47% and
  overstates, as round one found; the mirror is the baseline used.
- Units: ATR per trade (R in the CSVs). One cent round trip is 0.0026 ATR on average, so it does not change
  any conclusion below.
- Scripts: `build_regime.py` (features), `analyze.py` (H1 to H5 tables, `analyze.out`), `followup.py`
  (cuts made after seeing the tables, `followup.out`), `perm.py` (family-wise permutation, `perm.out`).

## Baseline (do nothing) — `baseline.csv`

| Set | Trades | Sessions | T1 reach | Mirror | Edge (z) | Exit at T1, ATR (z) | Ratchet, ATR (z) | Hold, ATR (z) |
|---|---|---|---|---|---|---|---|---|
| All 2017-2026 | 3,591 | 1,957 | 34.7% | 34.1% | +0.4 pt (0.3) | +0.005 (0.7) | +0.020 (2.1) | +0.026 (2.4) |
| IS 2017-2019 | 919 | 517 | 37.0% | 33.0% | +3.9 pt (1.3) | +0.006 (0.4) | +0.023 (1.2) | +0.035 (1.6) |
| OOS 2020-2026 | 2,672 | 1,440 | 33.9% | 34.5% | -0.8 pt (-0.5) | +0.005 (0.6) | +0.019 (1.7) | +0.023 (1.9) |

## H1. Volatility regime at 09:25: INCONCLUSIVE (reproduces, not proven)

Terciles with thresholds from earlier years. `h1_vol_terciles.csv`, `h1_vol_low_minus_high.csv`.

Low third minus high third:

| Feature | IS 2017-2019: edge, hold ATR (z) | OOS 2020-2026: edge (z) | OOS exit-at-T1 ATR (z) | OOS ratchet ATR (z) | OOS hold ATR (z) |
|---|---|---|---|---|---|
| ATR5 / ATR14 | -2.6 pt, +0.021 (0.4) | +5.9 pt (1.4) | +0.036 (1.7) | +0.032 (1.1) | +0.023 (0.7) |
| ATR14 percentile of trailing 250 days | -3.2 pt, -0.013 (-0.3) | +8.8 pt (2.3) | +0.041 (2.0) | +0.047 (2.0) | +0.051 (1.9) |
| Prior-day range / ATR | +5.2 pt, +0.020 (0.4) | +4.5 pt (1.1) | +0.024 (1.1) | -0.007 (-0.3) | -0.011 (-0.4) |
| Premarket range / ATR | -4.6 pt, -0.061 (-1.2) | +5.7 pt (1.4) | +0.043 (2.2) | +0.039 (1.6) | +0.025 (0.9) |
| Gap size / ATR | -3.3 pt, -0.067 (-1.4) | -3.7 pt (-0.9) | -0.022 (-1.1) | -0.032 (-1.3) | -0.052 (-1.9) |
| ATR % of price, pooled (the lead) | +3.3 pt, -0.001 (0.0) | +13.8 pt (3.3) | +0.051 (2.3) | +0.051 (1.9) | +0.052 (1.8) |
| ATR % of price, within ticker | +1.3 pt, +0.021 (0.4) | +11.5 pt (2.6) | +0.051 (2.2) | +0.052 (1.8) | +0.047 (1.5) |

The cleanest version (ATR14 percentile, scale-free, no ticker mix), OOS 2020-2026:

| Third | Trades | Reach | Mirror | Edge (z) | Exit at T1 ATR | Ratchet ATR | Hold ATR (z) |
|---|---|---|---|---|---|---|---|
| Low | 1,062 | 36.1% | 33.2% | +2.4 pt (1.0) | +0.022 | +0.033 | +0.035 (2.0) |
| Mid | 734 | 36.6% | 35.2% | +1.2 pt (0.4) | +0.009 | +0.036 | +0.050 (2.3) |
| High | 876 | 29.1% | 35.4% | -6.4 pt (-2.2) | -0.019 | -0.014 | -0.016 (-0.8) |

What this says:

- The lead reproduces: low ATR % (pooled) reached T1 38.6% against a mirror of 30.8% (+7.5 pt, z 2.2) and
  earned +0.057 ATR held (z 2.4), 549 trades. That is the same OOS window the lead came from, so it is a
  reproduction, not a confirmation.
- 73% of that pooled low bucket is SPY. Within ticker the effect is a little smaller (+6.3 pt, hold +0.052,
  z 2.1), so it is not only ticker mix.
- The effect is mostly one-sided: the high-volatility third is weak (reach 29% against a mirror of 35%, money
  about zero or negative). Low and mid look alike.
- It is not in 2017-2019 under any definition (low minus high hold between -0.07 and +0.02).
- A rule that picks the best volatility cell on earlier years and applies it to the next year did not work:
  chosen cell +0.036 ATR against +0.016 for the rest (difference +0.020, z 0.9), and the chosen feature changed
  three times (`h1_wf_selected_by_year.csv`). Training never chose "low volatility" before 2026.
- Fixed thresholds with no fitting (`h1_fixed_thresholds.csv`): ATR percentile above 0.67, OOS: 875 trades,
  edge -6.8 pt (z -2.3), hold -0.017 ATR. Same rule in 2017-2019: edge +2.8 pt, hold +0.054 ATR. Opposite sign.

## H2. Trend regime at 09:25: NOT SUPPORTED as stated; the reverse is the finding

"With" means the card's side agrees with the higher-timeframe direction (CALL in an up-trend, PUT in a
down-trend). `h2_trend_alignment.csv`, `h2_with_minus_against.csv`, `h2_walk_forward.csv`.

With minus against:

| Trend definition (prior completed bars) | IS 2017-2019: edge (z), hold ATR (z) | OOS 2020-2026: edge (z) | OOS exit-at-T1 ATR (z) | OOS ratchet ATR (z) | OOS hold ATR (z) |
|---|---|---|---|---|---|
| Close vs 20-day average | -10.0 pt (-1.8), -0.032 (-0.8) | -7.8 pt (-2.4) | -0.016 (-0.9) | -0.022 (-1.1) | -0.034 (-1.5) |
| Close vs 50-day average | -4.0 pt (-0.7), +0.003 (0.1) | -8.1 pt (-2.4) | -0.020 (-1.2) | -0.027 (-1.3) | -0.030 (-1.3) |
| Daily RSI14 above / below 50 | -2.6 pt (-0.5), +0.003 (0.1) | -7.5 pt (-2.3) | -0.017 (-1.0) | -0.030 (-1.5) | -0.039 (-1.7) |
| Prior-day strat 2U / 2D | -5.0 pt (-0.8), -0.023 (-0.5) | -5.6 pt (-1.5) | -0.042 (-2.2) | -0.049 (-2.0) | -0.063 (-2.3) |
| Prior-week strat 2U / 2D | -6.3 pt (-1.0), -0.017 (-0.4) | -9.0 pt (-2.4) | -0.027 (-1.4) | -0.020 (-0.9) | -0.040 (-1.6) |
| Prior day + week + month bars all one colour | -2.0 pt (-0.2), -0.023 (-0.3) | -18.3 pt (-2.9) | -0.058 (-1.8) | -0.085 (-2.0) | -0.107 (-2.3) |
| 09:25 price vs day / week / month opens | -1.2 pt (-0.1), +0.004 (0.1) | -9.0 pt (-1.9) | -0.001 (0.0) | -0.028 (-0.9) | -0.035 (-1.0) |

Every OOS cell is negative: with-trend cards reach T1 less often than their mirror and earn less.

The two groups under the 20-day average, OOS 2020-2026:

| Group | Trades | Reach | Mirror | Edge (z) | Ratchet ATR (z) | Hold ATR (z) |
|---|---|---|---|---|---|---|
| With trend | 1,180 | 30.9% | 35.9% | -5.2 pt (-2.2) | +0.007 (0.4) | +0.004 (0.2) |
| Against trend | 1,492 | 36.3% | 33.4% | +2.6 pt (1.2) | +0.028 (1.9) | +0.038 (2.3) |

- Walk-forward direction rule (each year, favour whichever side of the split earned more in earlier years):
  training chose "against" in every test year for the 20-day average, prior-day strat and the three-bar colour
  rule. Favoured minus other, hold ATR: +0.034 (z 1.5), +0.063 (z 2.3), +0.107 (z 2.3).
- Both sides show it (`f_trend_by_side.csv`): against the 20-day average, calls after a down-trend hold +0.042
  ATR and puts in an up-trend +0.035; with-trend calls +0.005 and puts +0.002.
- Strongest cell: side against prior day, week and month all one colour. OOS 430 trades, reach 39.5% against
  a mirror of 29.6% (+9.8 pt, z 2.4), hold +0.104 ATR (z 3.2). In 2017-2019: 135 trades, +5.2 pt, +0.064 ATR
  (z 1.2). It is 16% of trades.
- A composite of five alignments (made after seeing the table, so exploratory; `f_trend_score.csv`): OOS
  with-trend 909 trades hold -0.015 ATR, against-trend 1,176 trades hold +0.045 ATR (z 2.4); difference
  -0.060 (z -2.4), edge -11.0 pt (z -2.9). IS difference: -0.029 (z -0.6), edge -11.4 pt (z -1.7).

## H3. Combined model on 09:25 regime features, target hold-to-close money: NOT SUPPORTED

15 regime features plus ticker; expanding fit by year; test 2020-2026. `h3_model_top_vs_bottom.csv`,
`h3_model_by_year.csv`.

| Model | Sample | Split | Top half hold ATR (z) | Bottom half hold ATR (z) | Top minus bottom (z) |
|---|---|---|---|---|---|
| Ridge | IS 2017-2019 (fit and scored on same trades) | median | +0.068 | +0.003 | +0.065 (1.7) |
| Ridge | OOS 2020-2026 | training-prediction median | +0.042 (2.1) | +0.012 (0.8) | +0.030 (1.3) |
| Ridge | OOS 2020-2026 | test-year median | +0.035 (2.1) | +0.010 (0.6) | +0.025 (1.1) |
| Boosted trees | IS 2017-2019 (fit and scored on same trades) | median | +0.169 | -0.098 | +0.267 (7.2) |
| Boosted trees | OOS 2020-2026 | training-prediction median | +0.035 (1.9) | +0.014 (1.0) | +0.021 (1.0) |
| Boosted trees | OOS 2020-2026 | test-year median | +0.043 (2.6) | +0.003 (0.2) | +0.040 (2.0) |

The top half is ahead in all four OOS variants, but only one reaches z 2 and that split uses the test year's
own prediction median. Rank correlation of prediction with money is 0.02 to 0.03. Ridge was ahead in 5 of 7
years, boosted trees in 4 of 7; both were behind in 2025 and 2026. The boosted model's in-sample gap (+0.267)
collapsing to +0.02 out of sample is the overfitting warning.

## H4. Stability across tickers and eras: INCONCLUSIVE (signs agree, sizes do not)

Sign of each contrast in six groups: SPY, QQQ, IWM, 2017-2021, 2022-2025, 2026. `h4_stability.csv`,
`h4_sign_count.csv`. For volatility terciles 2017 uses its own year's thresholds (flagged in-sample).

| Contrast | Groups with the expected hold sign | Same for edge | Weak spots |
|---|---|---|---|
| ATR14 percentile, low minus high | 6 of 6 positive | 6 of 6 | 2017-2021 is +0.001 ATR; QQQ +0.003 |
| ATR % within ticker, low minus high | 6 of 6 positive | 6 of 6 | 2017-2021 +0.018 (z 0.4) |
| Prior-day strat, with minus against | 6 of 6 negative | 6 of 6 | none above z 2.0 alone except IWM (-2.0) |
| Day + week + month colour, with minus against | 6 of 6 negative | 5 of 6 | 2017-2021 -0.031 (z -0.6), edge about zero |
| 20-day average, with minus against | 5 of 6 negative | 6 of 6 | 2026 is +0.020 ATR (359 trades) |
| Gap size, low minus high | 1 of 6 positive | 2 of 6 | no effect |

By year (`f_by_year.csv`): with minus against hold was negative in 6 of 10 years (20-day average), 7 of 10
(prior-day strat) and 8 of 10 (three-bar colour). ATR percentile low minus high was positive in 8 of 10.

The volatility effect lives in 2022-2026 and is flat before. The counter-trend effect is present in all three
tickers and all three eras by sign, with every per-group z below about 2.

## H5. How much was tried, and does anything survive?

- Main run: 69 rules and cells (21 volatility tercile cells, 7 low-minus-high contrasts, 1 walk-forward chosen
  cell, 4 fixed thresholds, 7 trend contrasts with 18 cells, 7 walk-forward direction rules, 4 model variants),
  read on up to four outcomes: 240 out-of-sample z statistics. Follow-up added 30 exploratory cells. Total
  **99 rules and cells, about 360 z statistics** (`h5_count_final.json`).
- Bonferroni bar for 240 tests is |z| 3.71 (3.81 for 360). The largest single OOS |z| is 3.27 (pooled ATR %
  low minus high, T1 edge; partly ticker mix). **Nothing clears it.**
- 53 of 240 OOS statistics exceed |z| 2 against 11 expected by chance, but the tests share trades and
  features, so that count overstates.
- Family-wise permutation (`perm.py`): shuffle the whole day-level regime vector across sessions 3,000 times,
  recompute 18 contrasts (6 trend, 3 volatility, edge and hold) and compare the largest |z|.

| Family | Largest observed z | Family-wise p (free shuffle) | Family-wise p (shuffle within year) |
|---|---|---|---|
| All 18 | 2.87 | 0.055 | 0.053 |
| Trend (12) | 2.87 | 0.032 | 0.033 |
| Volatility (6) | 2.41 | 0.083 | 0.063 |
| Trend, mean z across the family (direction pooled) | -2.06 | 0.002 | 0.002 |
| Trend, hold money only, mean z | -1.80 | 0.012 | 0.007 |
| Volatility, hold money only, mean z | +1.36 | 0.060 | 0.030 |

Verdict: the counter-trend direction survives as a family (p 0.002 to 0.03) and had the same sign in
2017-2019, so it is more than a fishing result, but its size per trade (0.03 to 0.06 ATR) is the same order
as the brief's whole unproven hold edge. The volatility effect does not survive (p 0.06 to 0.08, absent in
2017-2019). The combined card flag below was built after seeing the tables and is exploratory.

## Card rule

**Do not put a regime filter on the card.** Nothing here clears the bar for a rule that removes trades.

If one regime line goes on the card, make it a context label tracked forward:

- **"Counter-trend card" / "with-trend card"** from the prior close against the 20-day average (no parameter
  to fit). OOS 2020-2026: with-trend 1,180 trades, reach 30.9% against 35.9% mirror, hold +0.004 ATR (z 0.2);
  counter-trend 1,492 trades, reach 36.3% against 33.4%, hold +0.038 ATR (z 2.3). In R: +0.02 and +0.11.
- Optional second label, **high volatility** = ATR14 above the 67th percentile of its trailing 250 days. OOS:
  875 trades, reach 29.1% against 35.8% mirror, hold -0.017 ATR. It failed in 2017-2019.
- Both together (exploratory, `f_card_rule.csv`): "high volatility and with-trend" was the weakest quarter
  out of sample, 428 trades, reach 27.1% against 35.4% mirror, hold -0.034 ATR, against +0.034 ATR (z 2.6)
  for the other 2,244. It failed in 2017-2019 (+0.059 against +0.031) and in 2026 (61 trades, +0.055). Not
  stable enough to act on.

The with-trend finding contradicts the app's full-timeframe-continuity framing: on this ledger, agreement
with day, week and month direction marked the worse brief trades, not the better ones.

## Limits

- The volatility lead was found on the same 2020-2026 trades it is tested on here; only the pre-2020 years
  are independent and they do not show it.
- "Trend" and "volatility" features are correlated with each other and across definitions; the seven trend
  rows are closer to two or three independent looks than seven.
- The permutation shuffles regimes across sessions, which assumes one session's outcome does not depend on the
  next; the within-year variant gives the same answer.
- Outcomes are the production-rule replay, not live fills. The 311 live 2026 legs were not re-scored here.
