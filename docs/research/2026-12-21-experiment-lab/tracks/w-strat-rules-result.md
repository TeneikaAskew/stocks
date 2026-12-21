# Track w-strat-rules: which Strat setups follow through above their base rate?

**Answer: none, on 15, 30 or 60-minute bars, 2017-2024.** A break of the prior bar's high or low reaches 1R before
the stop almost exactly half the time for every named combo, every continuity state and every time of day. No cell
survives a family-wise test, and setups selected on training years earn about zero the next year. The idea does not
reach the bar. The best candidate (60-minute breaks with full timeframe continuity, held to the close) is frozen for
the holdout anyway; see `FROZEN.md`.

Development window only (`bars_dev`, 2017-01-01 to 2024-12-31). No 2025-2026 file was read.

## Setup

- 240,806 actionable signals over 2,012 sessions and three tickers: 136,807 on 15-minute, 68,264 on 30-minute,
  35,735 on 60-minute bars (`build_dev.py`, `stratlib.py`).
- Signal = first break of the last closed bar's high/low. Combo = types of the two closed bars before the trigger
  bar, written relative to the trade: `W` = directional bar with the trade, `A` = against, `1` inside, `3` outside.
  So `A-1-2` is the 2-1-2 reversal, `W-1-2` the 2-1-2 continuation, `3-1-2`, `x-A-2` the 2-2 reversal, `1-A-2` the
  RevStrat 1-2-2, `x-W-2` the 2-2 continuation, `x-3-2` a break of an outside bar. 16 combos.
- Entry at the trigger plus one cent, or the minute's open on a gap. Stop wins a tie. Simulated on 1-minute bars.
- Exits tested (8): structural stop (other side of the signal bar) with 1R, 2R, the Strat magnitude target (nearest
  prior bar extreme beyond the trigger), no target for 3 bars, no target to the close, 2R to the close; 0.5 ATR
  (of that timeframe) stop with 1R and 2R. Time limit 3 bars and end of session unless stated.
- FTFC at the trigger price against the month, week, day and 60-minute opens: with / against / mixed.
- Time of day: open (09:30-10:29), mid (10:30-13:59), late (14:00-close).
- Bar-type labels agree 100% with `lib/strat.py` (`parity_classifier.py`).
- Cost: 1 cent round trip per share. z is clustered by session date.

## 1. Base rates: a Strat break is a coin flip (`base_rates.csv`)

| Timeframe | 1R target first | stop first | target share of resolved (no-edge 50%) | gross R | net R (z) | net R at half a bp each way |
|---|---|---|---|---|---|---|
| 15m | 29.7% | 30.5% | 49.3% | -0.009 | -0.034 (-10.1) | -0.068 |
| 30m | 28.0% | 28.0% | 50.0% | -0.002 | -0.019 (-4.3) | -0.043 |
| 60m | 23.9% | 23.9% | 50.0% | +0.002 | -0.010 (-1.7) | -0.027 |

- The rest ends on the 3-bar / session time limit. The median structural risk is 54, 78 and 110 cents, so one cent
  alone turns a zero gross result negative on 15-minute bars.
- **Magnitude target:** hit 63% / 61% / 57% of the time, but net expectancy is -0.050 R (z -19.9), -0.035 (z -9.9),
  -0.022 (z -4.9). It wins often and small and loses a full stop: the worst exit tested.
- **0.5 ATR stop** is worse than the structural stop: 1R net -0.061 / -0.032 / -0.013 R.
- **Hold to the close** with the structural stop is the only exit not negative: net +0.007 (z 0.5), +0.015 (z 1.2),
  +0.013 R (z 1.2). Not significant.
- **Mirror trade** (fade the break, 2R): gross +0.007 R (z 2.0) on 15m, -0.002 and -0.004 on 30m and 60m. No edge
  in fading either. The 3-bar markout with no stop is -0.0003, +0.0022, +0.0030 daily ATR (z -0.4, 1.4, 1.1).

## 2. Combo by timeframe (`combo_by_tf.csv`, all cells in `cells_full_dev.csv`)

- Of 48 combo x timeframe cells, none has net z of 2 or more on the 1R exit; 9 are positive at all.
- Named setups, 1R with structural stop, net R (z): 2-1-2 reversal `A-1-2` 15m -0.021 (-1.9), 30m -0.010 (-0.7),
  60m -0.037 (-2.0). 2-1-2 continuation `W-1-2` -0.052 (-4.0), +0.003 (0.2), +0.025 (1.1). `3-1-2` +0.012 (0.6),
  -0.034 (-1.2), +0.003 (0.1). 2-2 reversal after a same-way bar `A-A-2` -0.052 (-7.8), -0.038 (-4.0), -0.034 (-2.5).
  RevStrat `1-A-2` -0.008 (-0.6), -0.049 (-2.7), -0.030 (-1.4).
- Inside-bar setups do show a higher raw 1R rate (37% to 42% on 15m against 30% overall) but an equally higher stop
  rate (35% to 40%): the bar is small, so both sides are close. The share of resolved trades stays near 50%.
- Best-looking combo: `3-W-2` on 60m (outside bar, then a bar with the trade, then the break): +0.035 R (z 1.6) at
  1R, +0.071 (z 2.2) held to the close. One of 48, so expected by chance.

## 3. Continuity and time of day (`marginals.csv`)

| 1R net R (z) / hold-to-close net R (z) | FTFC with | mixed | against |
|---|---|---|---|
| 15m | -0.023 (-3.2) / +0.038 (1.3) | -0.038 (-9.8) / -0.004 (-0.3) | -0.042 (-2.6) / -0.044 (-1.0) |
| 30m | -0.006 (-0.7) / +0.047 (1.9) | -0.025 (-4.6) / +0.001 (0.1) | too few |
| 60m | +0.007 (0.6) / +0.039 (1.9) | -0.018 (-2.7) / +0.001 (0.0) | too few |

- The ordering the Strat teaches is there (with beats mixed in every timeframe, and against is worst on 15m, the
  only timeframe where it can be measured), but the size is 0.02 to 0.04 R and the "with" column never reaches z 2.
- "Against" is rare by construction: a break of a bar's high is usually above the 60-minute open.
- Time of day: late-session breaks are the worst (15m late -0.049 R, z -7.6). Mid-session 60m with continuity is
  the best cell at this level: +0.054 R held to the close (z 2.2), 30m +0.069 (z 2.1).
- IWM is negative on every timeframe held to the close; SPY and QQQ carry what little there is.

## 4. Family-wise control (`familywise.csv`, `extra.out`)

- 248 of the 432 fine cells (combo x timeframe x FTFC x time of day) have 100 or more signals.
- Per exit, the one-sided Bonferroni bar is z 3.54. **Positive survivors: 0 on seven of the eight exits, 1 on the
  magnitude exit** (`3-W-2` | 60m | with | mid, n=156, z 3.81). Benjamini-Hochberg at 10% gives the same single cell.
- Cells with z of 2 or more: 0 to 10 per exit, against 5.6 expected by chance.
- Pooled over all 1,960 cell x exit tests the bar is z 4.05 and **nothing survives** (maximum 3.81). Over all four
  levels, 4,212 tests, bar 4.23, nothing survives. Only 35% of the tests are positive net at all.
- Negative survivors exist (28 pooled) and are the cost: gross is flat, one cent of a small stop is not.

## 5. Walk-forward: select on earlier years, score the next (`walk_forward.csv`, `walk_forward_doctrine.csv`)

Selection: a cell with 200 or more training signals and training net z above the threshold, using its best exit by
training z. Test years 2019 to 2024, net of 1 cent.

| Cells | Train z bar | Test trades | Train net R | Test net R (z) | Positive test years | Note |
|---|---|---|---|---|---|---|
| combo x tf (48) | 2 | 2,542 | +0.073 | -0.035 (-0.7) | 0 of 4 | nothing selected in 2 years |
| combo x tf x FTFC | 2 | 5,859 | +0.115 | -0.028 (-0.8) | 2 of 6 | |
| combo x tf x time of day | 2 | 12,922 | +0.118 | +0.033 (1.1) | 4 of 6 | +0.004 ATR (z 0.6) |
| fine cells (432) | 2 | 7,513 | +0.160 | +0.008 (0.3) | 4 of 6 | five sessions exceed the whole net P&L |
| fine cells (432) | 3 | 242 | +0.211 | -0.033 (-0.3) | 0 of 2 | selected in 2 years only |
| tf x FTFC x time of day (27) | 2 | 7,063 | n/a | +0.021 (0.4) | 2 of 3 | picks 30m and 60m with/mid, hold to close |

- At a training bar of z 3 almost nothing is ever selected; at z 2 the selected set loses 70% to 100% of its
  training expectancy and never reaches z 2 out of sample.
- Cells that were significantly negative in training (gross z of -3 or less) earn +0.029 R gross the next year
  (z 0.85): fading them is not a rule either.

## 6. Candidate rules considered for freezing (`candidates.csv`)

| Rule | Window | n | net R (z) | net ATR (z) | Positive years | SPY / QQQ / IWM |
|---|---|---|---|---|---|---|
| 60m, FTFC with, 10:30-13:59, hold to close, all breaks (**frozen primary**) | 2019-24 | 5,426 | +0.038 (1.3) | +0.004 (0.4) | 4 of 6 | +0.040 / +0.066 / +0.003 |
| same, first break per ticker-session (runner-up) | 2019-24 | 2,662 | +0.031 (1.1) | +0.009 (0.9) | 3 of 6 | +0.038 / +0.046 / +0.007 |
| same on 30m, all breaks | 2019-24 | 8,893 | +0.043 (1.2) | +0.002 (0.3) | 5 of 6 | +0.050 / +0.092 / -0.020 |
| `3-W-2` 60m with/mid, magnitude target (runner-up, in-sample pick) | 2017-24 | 156 | +0.137 (3.8) | +0.056 (3.8) | 8 of 8 | +0.172 / +0.199 / +0.064 |
| baseline: every 60m break, hold to close | 2019-24 | 26,950 | +0.014 (1.1) | +0.004 (1.0) | 4 of 6 | +0.025 / +0.026 / -0.010 |
| baseline: 60m FTFC mixed, mid, hold to close | 2019-24 | 8,557 | +0.029 (1.2) | +0.012 (1.7) | 6 of 6 | +0.052 / +0.032 / +0.003 |

- The frozen primary by year: 2019 -0.021, 2020 -0.065, 2021 +0.049, 2022 +0.166, 2023 +0.010, 2024 +0.074.
  One year (2022) is most of it; the five best sessions equal 95% of the net P&L; longs +0.069, shorts -0.014.
- In ATR units the "mixed continuity" baseline is as good as the continuity rule. Continuity adds nothing
  measurable once the trade is held to the close.
- Against the bar: z below 2, single year dominant, IWM flat, concentrated. **Does not reach the bar.**

## 7. What this means for the product

- The monitor should not present any Strat combo as having follow-through above its base rate. The measured rate
  to show for every combo is "about half of resolved breaks reach 1R before the stop" (`combo_by_tf.csv` has the
  figure per combo and timeframe).
- The Strat magnitude target should not be the default exit: highest hit rate, most negative expectancy.
- If Strat signals are shown, prefer 60-minute over 15-minute (cost is a third of the damage), and label
  continuity as context, not as an edge.
- This agrees with E-18: the raw trigger break has base precision at the no-edge rate; any edge there came from a
  learned take/skip filter, not from the combo name.

## Limits

- Stop and target are checked from the minute after the entry minute; a stop hit inside the entry minute is missed
  (slightly favourable to the trades).
- Fills are at the trigger with no slippage beyond the 1-cent round trip.
- Signals on different timeframes and tickers overlap in time; the session-clustered z accounts for it, the trade
  counts do not.
- Variants examined: 432 fine cells (248 with enough data) x 8 exits, plus three coarser groupings (4,212 tests in
  all), 12 walk-forward selection procedures, 9 hand-written candidate rules.
- Not run: daily-bar setups as signals (daily bars were used only for ATR and continuity); 5-minute bars.

## Files

`stratlib.py` (builder and simulator), `build_dev.py`, `analyze.py` (base rates, cells, family-wise, walk-forward),
`marginals.py`, `candidates.py`, `extra.py`, `parity_classifier.py`, `run_frozen.py`; tables `base_rates.csv`,
`cells_full_dev.csv`, `combo_by_tf.csv`, `familywise.csv`, `walk_forward.csv`, `walk_forward_doctrine.csv`,
`marginals.csv`, `candidates.csv`, `frozen_2023_2024.csv`; logs `*.out`, `frozen_2023_2024.log`.
