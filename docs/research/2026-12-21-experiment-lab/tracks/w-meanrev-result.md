# w-meanrev: can a mean-reversion signal work on SPY / QQQ / IWM intraday?

**Answer: no rule reached the bar.** Four families, 55 base variants (275 variant x filter cells, plus 315 volatility-regime
cells and 275 mirror cells), development window 2017-2024 only, walk-forward test years 2019-2024 with every choice made on
earlier years. Fading a stretch on these ETFs loses a little almost everywhere; the mirror trade (going with the stretch)
is slightly positive gross but does not survive selection either. Mean reversion as a rule set is **not worth having in the
monitor**; one narrow candidate is frozen for the holdout (FROZEN.md).

Scripts (run from this folder): `explore.py` (all trades) -> `wf.py` (in-sample table + walk-forward) -> `wf_mirror.py`
(mirror side, candidate cells) -> `regime.py` (volatility regime) -> `frozen_stats.py` (frozen-rule tables) ; `mr.py` is the
library; `run_frozen.py` the frozen runner. Units: ATR = the 09:25 map ATR. Net = 1 cent per share round trip.
z = session-clustered (cluster = calendar date, tickers pooled). "No-edge" = 1/(1+T); it ignores the time limit, so the
fair comparison for "target before stop" is the mirror trade (same entry, opposite side, same distances).

## 1. Walk-forward, out of sample 2019-2024 (wf_by_family.csv, wf_picks.csv)

| Family (fade) | trades | sessions | target first | no-edge | mirror target | ATR gross | ATR net | z | R net | years > 0 |
|---|---|---|---|---|---|---|---|---|---|---|
| C1 VWAP stretch in time-of-day sigma (2.0/2.5/3.0) | 1,272 | 355 | 10.3% | 24.3% | 13.5% | -0.007 | -0.009 | -1.40 | -0.06 | 1 of 6 |
| C2 opening-drive fade on range-day opens | 348 | 248 | 39.4% | 38.1% | 34.2% | +0.014 | +0.011 | +0.86 | +0.08 | 4 of 6 |
| C3 failed breakout (opening range 15/30 min, brief trigger) | 1,006 | 596 | 50.7% | 61.9% | 49.6% | -0.003 | -0.006 | -1.07 | -0.02 | 3 of 6 |
| C4 RSI(2) / 3-bar exhaustion on 15-min bars at a named level | 2,146 | 830 | 23.3% | 52.7% | 23.4% | -0.010 | -0.012 | -2.32 | -0.04 | 2 of 6 |
| Best cell of any family each year | 794 | 288 | 18.3% | 29.3% | 21.8% | -0.011 | -0.013 | -1.63 | -0.11 | 3 of 6 |
| Fades restricted to a high-ATR regime (regime_wf_oos.csv) | 573 | 156 | | | | +0.007 | +0.005 | +0.46 | +0.04 | |
| Mirror (go with the stretch), best cell each year (mirror_wf_oos.csv) | 1,666 | 677 | 26.7% | | | -0.005 | -0.008 | -0.94 | -0.02 | |

Per ticker, C2 out of sample: SPY +0.038 (z 1.6, 77 trades), QQQ +0.010, IWM -0.001 ATR net. No family has z >= 2.
For reference the live monitor's fires mark out at -0.007 ATR at 30 minutes (DATA.md): the designed fades are no better.

## 2. In sample, 2017-2024, every variant with no filter (insample_variants.csv)

- 51 of 55 fade variants are negative net; the four positive ones are all C2 opening-drive fades with the open as target (three at 15 minutes, one at 30), best z 0.82. 17 of 55 are significantly negative (z <= -2), in all four families.
- C1 VWAP sigma (18 variants): all negative net, -0.001 to -0.015 ATR, z down to -3.3. Target first 11-29% vs mirror 11-32%:
  the mirror reaches its target MORE often in 18 of 18.
- C2: fading the first 15 minutes is about zero; fading the first 30 minutes is clearly bad (a=0.25 ATR, target VWAP:
  -0.023 ATR net, z -3.35; target first 41.9% vs mirror 50.6%).
- C3 failed breakout as an entry: -0.001 to -0.006 ATR net (z -0.2 to -2.6), target first 56-66% vs no-edge 63-70% vs
  mirror 54-64%. A failed break is neither a good exit (round one) nor a good fade entry.
- C4 level exhaustion: the worst family, -0.012 to -0.016 ATR net, z -4.0 to -4.4. A named level adds nothing to RSI(2).
- Stop distance does not rescue anything: tight stops (extreme + 0.1 ATR, median 0.12 ATR) are hit 56-69% of the time;
  0.5 ATR stops are hit 7-21% but the trade then drifts to the time limit and loses more in ATR.

## 3. Volatility regime (regime_buckets.csv)

The only consistent tilt: fades are least bad, sometimes positive, when the ATR percentile is high (C1 3-sigma, top 15% of
the 250-session ATR regime: +0.039 ATR net 2017-2020, +0.009 2021-2024; 30-minute drive fade top 15%: +0.012 / +0.084),
and worst in calm-to-middling regimes, where the mirror wins. Chosen walk-forward it is worth +0.005 ATR (z 0.46): real
direction of effect, too small and too rare to trade.

## 4. Frozen candidates on development data (frozen_summary.csv, frozen_by_year.csv, frozen_by_ticker.csv)

| Rule | window | trades | per year | target / no-edge | ATR gross | ATR net (1c) | z | ATR net (0.5bp each way) | R net | years > 0 | best 5 sessions / total ATR |
|---|---|---|---|---|---|---|---|---|---|---|---|
| MR_A open-fade 15m, ATR regime >= 0.5 | 2019-2024 | 309 | 52 | 43.4% / 38.2% | +0.030 | +0.028 | 2.04 | +0.025 (z 1.83) | +0.16 | 5 of 6 | 4.7 / 8.6 |
| same | 2017-2018 | 107 | 54 | 33.6% / 39.1% | -0.011 | -0.015 | -0.77 | -0.018 | -0.16 | 0 of 2 | |
| MR_B VWAP 3-sigma, ATR regime >= 0.7 | 2019-2024 | 619 | 103 | 14.2% / 23.8% | +0.008 | +0.007 | 0.64 | +0.004 | +0.04 | 4 of 6 | 7.3 / 4.1 |
| MOM_C follow 30m drive (mirror) | 2019-2024 | 525 | 88 | 25.3% / 30.4% | +0.027 | +0.025 | 2.06 | +0.021 (z 1.73) | +0.17 | 4 of 6 | 6.4 / 13.1 |

MR_A by year (ATR net): 2017 -0.023, 2018 -0.014, 2019 +0.052, 2020 +0.078, 2021 -0.054, 2022 +0.021, 2023 +0.035, 2024 +0.002.
By ticker 2019-2024: SPY +0.078 (z 3.2, 63 trades), QQQ +0.016 (z 0.9), IWM +0.014 (z 0.8).
The 2019-2024 z of 2.04 is a fixed-cell figure; the walk-forward that had to find it scored z 0.86 (section 1), 2020 is 60% of
the total and five sessions are more than half. **Not at the bar.**

## 5. Plain verdict

1. Mean reversion on SPY / QQQ / IWM intraday, as a stand-alone alert, is not worth having in the monitor. The monitor's
   current mean-reversion set has no edge and four purpose-built replacements have none either (in sample all four
   families contain variants significantly negative after cost; out of sample C4 is, z -2.3).
2. A stretch from VWAP, an RSI extreme, a level touch or a failed breakout is not a reason to fade. If anything the price
   continues slightly (the mirror is positive gross in 42 of 55 variants and net in 34, up to +0.028 ATR gross; 3 of 55
   reach z >= 2 in sample), but that too failed walk-forward selection here.
3. The one place a fade is not negative is the first 15 minutes of a range-day open in a high-ATR regime (MR_A), about 52
   trades a year over three tickers. Frozen for the holdout; treat a pass as a surprise, not an expectation.
4. Not run: dynamic (moving) VWAP targets, partial exits, 1-minute RSI variants, cross-ticker confirmation.

## 6. Method notes and caveats

- Walk-forward: for test year Y the variant x filter cell with the highest session-clustered z of net ATR per trade on
  2017..Y-1 is traded in Y (cells need >= 300 trades overall and >= 150 in training). Filters searched, all known at the
  time: none, open inside / outside the prior day's range, ATR percentile above / below 0.5, signal before / after 12:00,
  and for C2 the drive inside the 14-session noise band. Regime walk-forward adds ATR-percentile thresholds 0.5-0.8.
- Entries at the next minute's open; the stop wins a bar that touches both; a gap through the stop fills at the open;
  no overlapping trades per ticker-session and at most 3 a day. Missing bars are left missing.
- Bad-print clip (0.3 ATR beyond the body and both neighbouring bars) is the prior study's rule; it looks one bar ahead to
  recognise an isolated wick, which a live system would also need a bar to confirm. 50-104 bars per ticker were clipped.
- The frozen-rule tables come from run_frozen.py with 15 months of warm-up; the exploration used 3 months, so the ATR
  percentile differs slightly in early 2017 only (416 vs 423 MR_A trades over 2017-2024; identical from 2019).
- C4 uses every named level on the map; RSI(2) restarts each session (Wilder smoothing from the third 15-minute bar).
- Multiple testing: about 865 cells were searched across fades, regimes and mirrors. Any in-sample z near 2 (MR_A fixed
  cell 2.04, MOM_C 2.06) is what chance alone would produce; only the walk-forward rows in section 1 are evidence.
