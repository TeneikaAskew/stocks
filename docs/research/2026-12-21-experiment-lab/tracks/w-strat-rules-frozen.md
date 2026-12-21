# FROZEN rules: track w-strat-rules (frozen before any 2025-2026 data was read)

**Plain statement first: no Strat setup reached the bar on development data.** No combo x timeframe x continuity x
time-of-day cell survives a family-wise test, and every walk-forward selection procedure collapses to about zero in
the next year. The rule below is the best candidate, frozen so the holdout can judge it. I expect it to be weak.

All rules use regular-session bars only (09:30 to 15:59 ET), 60-minute bars anchored at 09:30
(09:30, 10:30, 11:30, 12:30, 13:30, 14:30, 15:30), tickers SPY, QQQ, IWM. No parameter is fitted; nothing is loaded
from a pickle. Bar types are the production definitions in `lib/strat.py` (100% label agreement, `parity_classifier.py`).

## Primary rule: `ftfc60_all` (60-minute break with full timeframe continuity, hold to the close)

- **Signal bar:** the last closed 60-minute bar (may be yesterday's last bar only for the 09:30 bar, which this rule
  never trades because of the time window).
- **Trigger:** the current 60-minute bar trades one cent through the signal bar's high (long) or low (short). Only the
  first side broken counts; if both sides break in the same minute, no trade.
- **Time window:** the trigger minute is between 10:30 and 13:59 ET.
- **Continuity filter (FTFC with the trade):** at the trigger price, the month, the week, the day and the current
  60-minute bar are all trading above their opens (long) or all below (short). Opens are regular-session opens
  (first 09:30 print of the month / week / day; first print of the current 60-minute bar).
- **Entry:** stop order at signal-bar high + 0.01 (long) or low - 0.01 (short); if the trigger minute opens beyond it,
  fill at that minute's open.
- **Stop:** one cent beyond the other side of the signal bar. A minute that opens through the stop fills at its open.
- **Exit:** no target. Hold to the session close (last regular-session minute, 13:00 on half days).
- **Every qualifying break is taken** (about 890 trades a year across the three tickers; several per ticker on a trend day).
- Any combo qualifies (the combo does not matter in the data).

Development numbers (net of 1 cent round trip): 2017-2024 n=7,146, +0.054 R (session z 2.17); walk-forward test years
2019-2024 n=5,426, +0.038 R (z 1.32), +0.004 daily-ATR (z 0.45), positive 4 of 6 years, SPY +0.040 / QQQ +0.066 /
IWM +0.003, longs +0.069 / shorts -0.014, five sessions carry 95% of the net P&L. Half a basis point each way
instead of one cent: +0.021 R. **Below the bar (z < 2, concentrated, long-only in effect).**

## Runner-up 1: `ftfc60_first`

Same as the primary but only the **first** qualifying break per ticker per session (one position per ticker per day).
Test years 2019-2024: n=2,662, +0.031 R net (z 1.11), +0.009 ATR, positive 3 of 6 years, top five sessions 51% of P&L.

## Runner-up 2: `3W2_mag` (the one cell that passes a per-exit family-wise bar; in-sample pick, about 20 trades a year)

- 60-minute bars. The bar two back is an outside bar (3); the signal bar is a directional bar in the trade direction
  (2U for a long, 2D for a short); the current bar breaks the signal bar's high (long) / low (short): 3-2U-2U / 3-2D-2D.
- FTFC with the trade and trigger between 10:30 and 13:59 ET, entry and stop exactly as the primary.
- **Target:** the nearest prior 60-minute bar high above the trigger (long) / low below it (short) within the last
  20 bars before the signal bar; no such bar, no trade. Median target is 0.23 R away.
- **Time limit:** close of the third 60-minute bar counting the trigger bar, or the session close, whichever is first.
- Development 2017-2024: n=156, win 83%, +0.137 R net (z 3.81), positive 8 of 8 years. It was found by scanning
  1,960 cell-exit combinations whose pooled family-wise bar is z 4.05, so treat it as exploratory.

## How to run

`python3 run_frozen.py <bars_dir> <maps_file_dir> <start> <end> <out.csv>` (the maps directory is accepted and not
used). It reads bar files from 14 months before `<start>` for warm-up and never past `<end>`. Tested on
2023-01-01 to 2024-12-31: output `frozen_2023_2024.csv`, summary `frozen_2023_2024.log`, exact trade-for-trade parity
with the development table (1,815 / 886 / 38 trades).
