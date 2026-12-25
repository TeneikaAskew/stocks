# FROZEN: w-breakout-meta (frozen 2026-12-21, development data 2017-01-01 to 2024-12-31 only)

**Plain statement first: nothing in this track reaches the bar on development data.** The best candidate is frozen
below because the brief asks for it; the holdout will judge it. I would not stake money on it.

## Common mechanics (all rules)

- Bars: regular session only (09:30 to 15:59 ET), built from 1-minute bars, anchored at 09:30. Isolated one-bar
  bad-print wicks are clipped first (the prior study's rule, 0.3 x daily ATR).
- **Decision bar** = any completed 5-minute or 15-minute bar `t`. **Bar ATR** = mean true range of the last 20
  regular-session bars of that timeframe, including bar `t`.
- **Event (the trigger break)** = the FIRST time, inside the next bar `t+1`, that a 1-minute bar trades strictly above
  bar `t`'s high (LONG) or strictly below its low (SHORT). If one 1-minute bar does both, no trade. One event per bar.
  (This differs from the registry's E-18 definition on purpose, see RESULT.md: the registry skips bars that end as
  outside bars, which is not knowable at entry.)
- **Entry** = the trigger price (bar `t`'s high/low), or that 1-minute bar's open when it opened beyond the trigger.
- **Stop** = trigger minus 0.5 bar ATR (LONG; mirrored for SHORT). **Target** = trigger plus 1.0 bar ATR.
  Same-minute touch of both = stop. A stop that gaps fills at the bar open.
- **Time exit** = the 1-minute close 12 bars after the start of bar `t+1` (60 minutes on 5m, 3 hours on 15m), or the
  session close, whichever is first.
- 1R = 0.5 bar ATR. Costs reported: 1 cent per share round trip; and the full stack = 1 cent + 0.6 bp of price +
  0.02 bar ATR slip on stop exits.

## Rule A (the one frozen as "best candidate"): model take/skip score, 15-minute breaks on QQQ and SPY

Take the trigger break only when the frozen model's follow-through score is at or above the frozen threshold:

| ticker | timeframe | threshold |
|---|---|---|
| QQQ | 15m | 0.42 |
| SPY | 15m | 0.50 |

Model: scikit-learn `HistGradientBoostingClassifier` (100 trees, learning rate 0.1, 15 leaves, min 300 per leaf, L2 1.0,
seed 0), one per ticker and timeframe, fitted on all 2017-2024 events, stored in `frozen_model.pkl`. Target: target hit
before stop. 38 features, all known at the close of bar `t` (list: `bm.FEATS`; side, time of day, bar ATR in bp and
versus its 100-bar mean and versus daily ATR, bar range/body/wicks/close location, distance from close to trigger,
Strat type of bar `t` and `t-1`, run length, 3/6/12-bar momentum, trigger versus session VWAP / day open / gap / day
extreme / prior-day high-low-close / 30-minute opening range / prior 15m-30m-60m bar extremes, relative volume).
Thresholds: the grid value (0.34 to 0.62, step 0.02) that maximised total full-cost net R on the walk-forward
predictions for 2018-2024, minimum 300 trades (`train_final.py`).

## Runner-up B (readable, at most three conditions): 15-minute afternoon break near the day extreme

SPY, QQQ, IWM, 15-minute bars. Take the trigger break when all hold:
1. the decision bar closes at 14:15, 14:30, 14:45 or 15:00 ET (so the entry falls between 14:15 and 15:15), and
2. the trigger is no more than 0.70 bar ATR inside the session extreme so far (day high for a LONG, day low for a
   SHORT; a trigger at or beyond the extreme qualifies).
Same entry, stop, target and time exit as above. It is the best leaf of a depth-3 tree on development data and it is
**net negative there**; it is frozen only as the readable comparator.

## Runner-up C: the same model in the other four cells

IWM 5m (threshold 0.48), QQQ 5m (0.50), SPY 5m (0.48), IWM 15m (0.50). Very few trades at these thresholds.

## How to run

`python3 run_frozen.py <bars_dir> <maps_dir> <start> <end> <out.csv>` (maps dir is accepted but unused; about 45
calendar days before `<start>` are read as warm-up; no fitting). Rules appear in the `rule` column as
`A_model_staked`, `B_readable_15m_afternoon`, `C_model_other_cells`. Events overlap; `one_position` marks the subset
a trader holding one position per ticker/timeframe/rule would take. Tested on 2023-01-01 to 2024-12-31
(`frozen_test_2023_2024.csv`, 1,866 rows); rule A's result there is **in-sample** for the frozen pickle (72% hit on
QQQ) and is not evidence of anything. The development evidence is the walk-forward in RESULT.md.
