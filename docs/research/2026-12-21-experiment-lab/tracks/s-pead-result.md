# s-pead: post-earnings follow-through on single stocks, multi-day holds

Track run 2026-12-24 23:48 to 2026-12-25 00:00 ET. Development data only (`r4/dev`, to 2024-12-31). The holdout folder
was never opened. Every number below is in a `log_*.txt` file produced by the script named beside it.

## Answer

**Yes on development data, with a short-side and a timing caveat.** After a large earnings gap, liquid stocks kept moving
in the direction of the gap for about ten sessions, measured against SPY and after costs. The honest out-of-sample size is
about half a percent per trade.

## Universe, events, costs

- 24,436 Yahoo-timed earnings reactions (1,242 tickers) from 2016-06 to 2024-12 that pass the screen (prior close >= $5, trailing 20-session
  median dollar volume >= $20M, both known the day before). 18,681 of them enter in the test years 2019 to 2024.
- Decision at the close of the reaction session R; entry at the open of R+1; exit at the close of R+h, h in 1, 3, 5, 10, 20.
- Every trade is hedged with SPY over the same open-to-close window, so results are market-relative.
- Costs: 5 bp round trip at >= $100M daily dollar volume, 15 bp below, plus 1 bp for the SPY leg. No borrow fee on shorts.

## Walk-forward (`wf.py`, `log_wf.txt`, `diag3.py`)

A grid of 420 variants was declared once: 4 signals (reaction return vs SPY, the same in sigma units, the open gap, the
gap in sigma units) x 3 or 4 thresholds x 6 conditions (none, close in the top/bottom of the range, EPS surprise sign
agrees, volume >= 3x, gap and intraday move agree, close location plus surprise) x 5 holds. For each test year the
variant with the best net z on earlier years was traded in that year.

| Test year | Variant picked on earlier years | Trades | Net per trade | z |
|---|---|---|---|---|
| 2019 | reaction >= 3 sigma, volume >= 3x, 20 sessions | 717 | +88.9 bp | 1.73 |
| 2020 | gap >= 2 sigma, volume >= 3x, 20 sessions | 424 | +1.4 bp | 0.02 |
| 2021 | reaction >= 3 sigma, volume >= 3x, 10 sessions | 640 | +86.5 bp | 1.76 |
| 2022 | gap >= 4 sigma, 10 sessions | 265 | +20.2 bp | 0.38 |
| 2023 | reaction >= 4%, volume >= 3x, 10 sessions | 1,007 | +19.5 bp | 0.88 |
| 2024 | gap >= 4 sigma, 10 sessions | 859 | +63.9 bp | 2.99 |
| **All** | | **3,912** (72 months) | **+51.0 bp** (SE 18.0) | **2.84** |

Gross +62.3 bp, z 3.46. Standard errors are clustered by entry month (holds of 10 and 20 sessions overlap within a month).

Against the bar, on these walk-forward trades:

| Test | Result |
|---|---|
| Net mean positive, z >= 2 | +51.0 bp, z 2.84 |
| Positive in a clear majority of years | 6 of 6, but 2020 is flat (+1.4 bp) and 2022, 2023 are weak |
| Both liquidity halves | liquid half +46.3 bp (z 2.20), illiquid half +55.7 bp (z 2.25) |
| Not one ticker | without the 5 best tickers +40.7 bp (z 2.34) |
| Not a handful of dates | without the 10 best entry dates +31.2 bp (z 1.97): borderline |
| Long leg vs SPY | +6.1 bp (z 0.17): nothing |
| Short leg vs SPY | +95.5 bp (z 2.80): carries the result |

## The frozen rule on its own (`run_frozen.py`, `log_frozen_2019_2024.txt`, `diag.py`, `diag2.py`, `diag4.py`)

Gap >= 4 sigma, enter next open, hold 10 sessions. It is the grid's best variant on all development years, so the figures
below are partly in-sample (it was the out-of-sample pick only in 2022 and 2024).

| Slice (2019 to 2024 unless stated) | Trades | Net per trade | z (month-clustered) |
|---|---|---|---|
| All | 2,701 (826 entry dates, 774 tickers) | +73.5 bp (SE 12.9) | 5.68 (week-clustered 5.08, quarter-clustered 5.28) |
| Gross | 2,701 | +84.4 bp | 6.50 |
| Long leg vs SPY | 1,425 | +46.9 bp | 1.83 |
| Short leg vs SPY | 1,276 | +103.2 bp | 3.85 |
| Liquid half / illiquid half | 1,352 / 1,349 | +68.8 / +78.2 bp | 4.18 / 3.73 |
| Without 5 best tickers / 20 best tickers | 2,665 / 2,568 | +58.9 / +35.7 bp | 4.35 / 2.82 |
| Without 10 best entry dates | 2,608 | +53.1 bp | 4.05 |
| Pre-market reports / post-market reports | 1,147 / 1,554 | +15.6 / +116.3 bp | 1.02 / 5.73 |

By year, net bp per trade (n): 2016 +32.6 (188), 2017 +30.2 (503), 2018 -6.7 (384), 2019 +136.4 (478), 2020 +28.9 (224),
2021 +108.5 (337), 2022 +20.2 (265), 2023 +55.9 (538), 2024 +63.9 (859). Positive in 22 of 24 quarters of 2019 to 2024.

Other holds of the same signal, all development years, net: 1 session +2.4 bp (z 0.46), 3 sessions +20.4 (2.50),
5 sessions +20.5 (2.09), 10 sessions +57.6 (5.36), 20 sessions +52.6 (2.96). The drift is over by about session 10.

Size of the gap matters (gross, 2019 to 2024): 2 to 3 sigma +43 bp, 3 to 4 sigma +9 bp, 4 to 6 sigma +56 bp, 6 to 9 sigma
+117 bp, above 9 sigma +131 bp.

Odds a product could quote (gross, 2019 to 2024, `diag4.py`):

- Follow-through in either direction versus SPY over 10 sessions: 54.7% of trades, mean +0.84%, median +0.65%, standard
  deviation 7.4%.
- After a gap up: beat SPY 51.2% of the time, mean +0.58%. After a gap down: lagged SPY 58.6% of the time, mean -1.14%.
- Baseline, any earnings report: beat SPY 46.8% of the time, mean -0.17%.
- It is a tilt in the average, not a high-probability call. About 15% of screened earnings reports trigger; about 450
  trades a year (859 in 2024).

## What did not help

- EPS surprise: no usable drift by surprise decile, and requiring the surprise sign to agree with the gap lowered the
  grid median (z 0.82 against 1.88 unconditioned). The estimates are not point-in-time.
- Close in the top or bottom of the reaction session's range: no improvement (grid median z 1.25).
- Reaction-session open-to-close move alone: no drift beyond one day.
- Holds of 1 and 5 sessions: grid median z 0.48 and 0.46. The 1-session follow-through is too small after costs.
- Volume alone (unsigned) predicts nothing; as a confirmation (>= 3x) it raised the grid median z to 2.49.

## Hazards, as handled

- **Survivorship:** total; every ticker is alive in 2025. Results are long-short and SPY-relative. Bankrupt names missing
  from the file would have helped the shorts, acquired names would have hurt them; not measurable here.
- **Splits and dividends:** returns use the split-adjusted columns. Windows containing a `suspect_gap` or a
  low-confidence split are dropped. That filter looks into the holding window: in 2019 to 2024 it removed 1 trade, a real
  crash (SYM, long, about -34%), worth 1.3 bp on the mean. Dividends are unadjusted on both the stock and SPY legs.
- **Timing / look-ahead:** only Yahoo-confirmed timing; features stop at the close of R; entry at the open of R+1. A wrong
  timing label makes the signal noisier but cannot leak the future.
- **Costs:** 6 or 16 bp per trade as stated. Short borrow fees and locates are not modelled, and the short leg is where
  the result sits.
- **Clustering:** month-clustered standard errors as the headline; week and quarter clustering give z 5.08 and 5.28 for
  the frozen rule.
- **Minute bars, news, earnings calendar:** not used.

## Things the holdout should settle

1. Is the short leg real after borrow costs, and does the long leg add anything?
2. The pre-market versus post-market split. In 2019 to 2024 post-market reports carry nearly all of it (+116 against
   +16 bp); before 2019 pre-market reports were the stronger group (39 against 19 bp gross). It is not part of the rule.
3. Is it specific to earnings? The same 4-sigma gap rule on non-earnings days earned +45.8 bp net over 2,195 trades but
   with z 1.05 (`diag2.py`): similar size, three times the noise. The edge may be "large gaps drift", with earnings gaps
   the reliable subset.

## Variants tried

420 in the declared grid (350 with positive net mean, 148 with z >= 2, 48 with z >= 3, 2 with z <= -2 on all development
years) plus 8 diagnostic cuts after the grid (timing split, close-of-R entry at +78.7 bp, five gap-size bands, the
non-earnings mirror). Seven descriptive decile tables were read before the grid was declared (`explore1.py`).

## Files (all under /tmp/claude-0/s/510220333166/scratchpad/lab/s-pead/)

`FROZEN.md`, `run_frozen.py`, `pead_lib.py` (event builder), `stats_lib.py` (screen, costs, clustered SE), `build_events.py`,
`explore1.py`, `wf.py`, `diag.py` to `diag5.py`, their `log_*.txt`, `grid_all.csv`, `wf_trades.csv`,
`trades_frozen_2023_2024.csv`, `trades_frozen_2019_2024.csv`, `trades_runner1_2019_2024.csv`, `trades_runner2_2019_2024.csv`.
