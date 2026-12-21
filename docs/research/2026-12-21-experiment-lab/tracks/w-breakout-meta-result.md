# RESULT: w-breakout-meta (round three). Development window 2017-2024 only; holdout untouched.

## Verdict

**The idea does not reach the bar.** The registry's "one real edge" (E-18 / E-32) reproduces on the lab's bars only
under the registry's own event definition, and that definition contains a look-ahead: it skips every bar `t+1` that
ends as an outside bar. At the moment of the break nobody knows whether the bar will later take out the other side.
Those skipped breaks are 10% of all first breaks and they follow through 1% of the time (gross about -0.97 R): four
in five come off a decision bar wider than the 0.5-ATR stop, so taking out its other side is the stop by construction. Put
them back (trade the first break, which is what a resting stop order does) and the unconditional gross result is
zero, the model's net edge is gone in all six cells, and no readable rule is net positive in any year.

## 1. Event set (script `build_events.py`, library `bm.py`)

SPY/QQQ/IWM, 5m and 15m regular-session bars, 2017-01-03 to 2024-12-31. Barriers +1.0 / -0.5 bar ATR-20 from the
trigger, 12 bars, resolved on 1-minute bars, fill at the trigger or the 1-minute open beyond it. 527,737 events
under the tradeable definition (first break inside bar `t+1`); 473,926 under the registry definition.

Decomposition, all tickers, 2017-2024 (`decomp.py` -> `decomp_outside_bar.csv`):

| tf | set | events | follow-through | gross R | net of 1 cent | net full cost |
|---|---|---|---|---|---|---|
| 5m | kept by registry (bar t+1 one-sided) | 356,975 | 35.5% | +0.080 | +0.000 | -0.138 |
| 5m | dropped by registry (bar t+1 became outside) | 39,746 | 1.0% | -0.974 | -1.052 | -1.204 |
| 5m | all tradeable first breaks | 396,721 | 32.1% | -0.026 | -0.105 | -0.244 |
| 15m | kept by registry | 116,951 | 34.8% | +0.124 | +0.083 | +0.001 |
| 15m | dropped by registry | 14,065 | 1.6% | -0.945 | -0.986 | -1.085 |
| 15m | all tradeable first breaks | 131,016 | 31.3% | +0.010 | -0.032 | -0.116 |

Barrier-free confirmation (`sanity_markout.py`): under the registry set the plain 30-minute markout from the cross
minute's close was +0.084 to +0.093 bar ATR for ALL events, by cell (an unconditional "edge", which is the signature of the selection);
under the tradeable set it is -0.009 to +0.008 by cell (`sanity_markout.csv`; the registry-set copy is in `v1_registry_def/`).

## 2. Walk-forward model (scripts `wf.py`, `assemble.py`, `report.py` -> `wf_cells.csv`, `wf_years.csv`)

Train < Y, test Y, Y = 2019..2024; HistGradientBoosting and logistic per ticker x timeframe; the take threshold for
year Y is the grid value that maximised full-cost net R on the walk-forward predictions of the years before Y
(2018 is a seed year, not reported). Cost stack "full" = 1 cent + 0.6 bp + 0.02 ATR on stop exits.

Tradeable event definition, HGB, test years 2019-2024:

| cell | base follow-through | base net R | taken | taken follow-through | gross R | net 1c R | net full R | net full ATR | session z (full) | years + |
|---|---|---|---|---|---|---|---|---|---|---|
| IWM 5m | 32.6% | -0.193 | 89 | 39.3% | +0.186 | +0.073 | -0.059 | -0.029 | -0.3 | 3/5 |
| QQQ 5m | 31.4% | -0.225 | 44 | 27.3% | -0.195 | -0.344 | -0.554 | -0.277 | -2.5 | 0/4 |
| SPY 5m | 31.2% | -0.262 | 391 | 39.4% | +0.206 | +0.142 | +0.001 | +0.001 | 0.0 | 3/5 |
| IWM 15m | 30.9% | -0.094 | 823 | 32.9% | +0.035 | -0.025 | -0.107 | -0.054 | -2.1 | 2/6 |
| QQQ 15m | 30.7% | -0.105 | 1,221 | 34.8% | +0.119 | +0.081 | +0.006 | +0.003 | 0.1 | 4/6 |
| SPY 15m | 31.3% | -0.131 | 305 | 35.7% | +0.130 | +0.099 | +0.018 | +0.009 | 0.2 | 4/6 |
| all six | 31.5% | -0.197 | 2,873 | 35.0% | +0.105 | +0.054 | -0.037 | -0.018 | -1.1 | 2/6 |

Logistic baseline, all six cells: 6,148 taken, gross +0.055 R, net full -0.127 R, z -4.7. Fixed 0.55 threshold
(the registry's): 184 trades in six years, net full -0.016 R. Out-of-sample AUC 0.52 to 0.55.

The model still ranks follow-through (`score_deciles.csv`): on 5m the bottom score decile follows through 20.6%
(net -0.56 R) and the top decile 35.4% (gross +0.07 R, net -0.13 R); on 15m 23.9% versus 33.8% (top decile gross
+0.06 R, net -0.04 R). The spread is real but the top is not far enough above one-in-three to pay a 0.5-ATR stop's
costs. Only QQQ 15m's top decile is positive after 1 cent (+0.087 R, z 2.9, 6/6 years) and it is +0.019 R, z 0.6
after the full stack (`top_decile_cells.csv`).

For the record, the same pipeline on the REGISTRY event definition (`v1_registry_def/report.log`) gives what E-32
reported and more: all six cells net positive at full cost, +0.06 to +0.14 R, session z 3.9 to 8.4, 5 or 6 of 6
years. That whole result is the look-ahead in the event set, not the model.

## 3. Frozen candidate on development data (`frozen_dev_stats.py` -> `frozen_dev_stats.csv`, `frozen_dev_years.csv`)

Walk-forward predictions 2019-2024 at the frozen thresholds (mildly optimistic: thresholds were chosen on these
predictions):

| rule | cell | trades | per year | follow-through | gross R | net 1c R | net 1c + half bp each way | net full R | z full | years + | net R without the 10 best sessions |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A model | QQQ 15m (0.42) | 2,279 | 380 | 35.8% | +0.143 | +0.110 | +0.032 | +0.040 | 1.1 | 5/6 | -5.5 R total (was +90.3) |
| A model | SPY 15m (0.50) | 305 | 51 | 35.7% | +0.130 | +0.099 | +0.004 | +0.018 | 0.2 | 4/6 | -55.2 R total (was +5.5) |
| A model | QQQ+SPY 15m | 2,584 | 431 | 35.8% | +0.142 | +0.109 | +0.029 | +0.037 | 1.1 | 4/6 | -20.1 R total (was +95.8) |
| B readable | SPY 15m | 1,879 | 313 | 32.5% | +0.024 | -0.005 | -0.120 | -0.099 | -2.4 | 1/6 | |
| B readable | QQQ 15m | 1,762 | 294 | 32.1% | +0.070 | +0.042 | -0.040 | -0.032 | -0.7 | 2/6 | |
| B readable | IWM 15m | 1,530 | 255 | 31.4% | +0.049 | +0.012 | -0.057 | -0.054 | -1.1 | 1/6 | |

Rule A against the bar: net positive but z 1.1 (bar: 2), carried by ten sessions, single-ticker in practice, and its
trade count falls from 867 in 2019 to 140 in 2024. It fails the bar. QQQ 15m by year, net full R: 2019 -0.083,
2020 +0.179, 2021 +0.047, 2022 +0.020, 2023 +0.046, 2024 +0.299.

Costs: 1 cent is 0.03 to 0.04 R on 15m and 0.05 to 0.08 R on 5m. Half a basis point each way on top of the cent
costs a further 0.07 to 0.11 R on 15m and 0.14 to 0.22 R on 5m, more than any gross lift found here.

## 4. Which features carry it, and the readable rule (`rule.py` -> `feature_importance.csv`, `rule_tree_wf.csv`)

Permutation importance (AUC drop, model trained < 2023, scored 2023-2024). 5m: distance from the close to the trigger
(0.017), time of day (0.004), break-side wick (0.004), bar range / ATR (0.003). 15m: time of day (0.026), gap versus
prior close (0.005), trigger versus prior close (0.003). Almost all of it is "skip" information: a break that needs
a run of more than about 0.47 ATR from the prior close, follows through 24% of the time on 5m (17% when the bar's volume is above 1.64x
its 20-bar mean), against 33.5% for the rest. Part of that is mechanical (in a volatility spike the stale 20-bar ATR makes the barriers tiny and the
same-minute rule books the stop), so it is a statement about this stop, not about direction.

Readable rule, depth-3 tree, walk-forward by year, best training leaf applied to the next year: 5m 112,223 trades,
gross +0.028 R, net full -0.149 R, 0/6 years positive; 15m 20,576 trades, gross +0.022 R, net -0.085 R, 0/6 years.
No rule of three conditions keeps a tradeable lift, because there is none to keep.

## 5. What this means for the product

- Do not ship a "take this break" score on the signal monitor or the brief card. Under a tradeable event definition
  the taken set is at best break-even after costs.
- A "skip" flag is supportable as an advisory, not as an edge: bottom-decile scores follow through about 21% on 5m
  against 32% for all breaks. In words: the break came after a wide bar and needed a long run from the prior close.
- The registry entry E-18 / E-32 should be re-opened. `gcp/research/strat_engine/breakout_meta_walk_forward.py`
  `build_breakout_events` does `if up_break == dn_break: continue` on the completed bar `t+1`; that removes the
  first-break-then-reversal trades before the model ever sees them. I did not run the repo script itself (it needs
  the database); the claim rests on reproducing its definition on the lab's bars.

## Variants tried

Two event definitions x (HGB, logistic) per cell x three threshold modes (walk-forward-picked, fixed 0.55, fixed
0.45), a pooled-per-timeframe model (registry definition, 15m only; the 5m pooled run was stopped), a top-decile
cut, a depth-3 tree rule per timeframe, a one-position-at-a-time variant: about 18 configurations. One barrier set
(1.0 / 0.5 / 12) and one HGB setting; no tuning of either.

## Not checked

- The registry's stored `atr_20` column: I used a simple 20-bar mean of true range on regular-session bars.
- The repo script end to end, LightGBM (not installed), and 30m bars.
- Anything in 2025-2026.
- Time-outs are marked to the last 1-minute close here; the registry books them as 0.

## Files

`bm.py` (library), `build_events.py`, `wf.py`, `assemble.py`, `report.py`, `rule.py`, `decomp.py`,
`sanity_markout.py`, `train_final.py`, `frozen_dev_stats.py`, `run_frozen.py`; tables `base_by_cell.csv`,
`wf_cells.csv`, `wf_years.csv`, `decomp_outside_bar.csv`, `score_deciles.csv`, `top_decile_cells.csv`,
`feature_importance.csv`, `rule_tree_wf.csv`, `sanity_markout.csv`, `frozen_dev_stats.csv`, `frozen_dev_years.csv`,
`frozen_thresholds.csv`; frozen `frozen_model.pkl`, `frozen_config.json`, `FROZEN.md`; `v1_registry_def/` holds the
first pass under the registry event definition (re-create with `BM_DEF=registry python3 build_events.py`, then the
same scripts; that first pass detected the cross with >= where the current code uses a strict break, so a re-run
differs slightly: 0.5% of labels on the shared events).
