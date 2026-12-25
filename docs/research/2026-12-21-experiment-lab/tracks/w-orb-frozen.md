# FROZEN — track w-orb (opening-range breakout), frozen 2026-12-21 before any 2025-2026 data was read

Development data only (`bars_dev`, 2017-01 to 2024-12; 2016-06 onward read as indicator warm-up). Nothing from
`bars/` or `maps/` 2025-2026 was opened. Runner: `python3 run_frozen.py <bars_dir> <maps_dir> <start> <end> <out.csv>`
(no fitting inside the window; the main rule and runner-up 2 are constants only, runner-up 1 loads `meta_model.pkl`;
`<maps_dir>` is accepted but not read).

## The rule I would stake on: ORB15_FROZEN

Tickers SPY, QQQ, IWM. At most one trade per ticker per session.

1. **Opening range**: high and low of the regular-session 1-minute bars 09:30 to 09:44 ET (15 minutes).
2. **Trigger**: the first 5-minute bar (bars ending 09:49, 09:54, ... up to the bar ending 11:59 ET) whose **close** is
   above the range high (go LONG) or below the range low (go SHORT). Only the first such close counts; no re-entry.
3. **Entry**: market at the open of the next 1-minute bar (e.g. 09:50:00 after a 09:45-09:49 bar).
4. **Stop**: 0.25 x ATR from the entry price (below for longs, above for shorts). ATR = 14-session Wilder ATR of the
   regular session, through the prior session (close to the brief map's `atr`: median ratio 1.00, 5th-95th percentile 0.92-1.06).
5. **Target**: 3R = 0.75 x ATR from entry. If neither stop nor target is touched, exit at the session close
   (last regular bar; 13:00 on half days).
6. **No filter**. Not gated on relative volume, gap, range width, level map or first-candle direction.
7. Bar hygiene: isolated single-bar wicks more than 0.3 ATR beyond the bar's body and both neighbours are clipped
   (same rule as the prior study's `cleanbars.py`). A bar touching both stop and target counts as the stop; a gap
   through the stop fills at the bar open.

Why this one: in the walk-forward by year the procedure "pick the variant with the best session-clustered z of net
ATR per trade on all earlier years" chose this exact rule for test year 2024. On the whole development window it is
rank 2 of 288 no-filter variants (z 3.07, positive in 8 of 8 years); rank 1 (z 3.15, 7 of 8 years) is runner-up 2
below, a statistical tie that trades 40% fewer sessions. It sits on a plateau: range 10-20 min, stop 0.2-0.4 ATR,
target 2R-5R or hold, any entry cutoff from 10:15 to 15:30 all stay positive with z between 2.0 and 3.2
(`sensitivity.csv`; these neighbours were checked for robustness only, the frozen values were not re-tuned).

Development numbers (2019-2024, 4,411 trades, 1,503 sessions, about 735 trades a year = 245 per ticker):
gross +0.0247 ATR, net of 1 cent +0.0223 ATR per trade (+0.089 R, +0.032% of price), clustered z 3.0 as a fixed rule
(that z is in-sample for the choice of rule; the honest walk-forward figure is +0.0195 ATR, z 2.25). Win rate 40%,
stopped 54%, target 11%, closed at the bell 35%. 2023-2024 alone: +0.0062 ATR net, z 0.5 (weak).

## Runner-up 1: ORB15_META_RUNNERUP (the frozen rule plus a meta-label filter)
Take the frozen rule's trade only when the pickled model `meta_model.pkl` scores it at or above its threshold
(0.3822 = median score on its training trades, so about half the trades are taken). The model is a small
gradient-boosted classifier (depth 3, 150 trees) of "this ORB trade ends net positive", fitted by `meta.py` on the
frozen rule's 5,875 development trades 2017-2024, from 11 things known at entry: side, entry minute, ticker, weekday,
opening-range relative volume, range width in ATR, gap in ATR (signed, absolute, and aligned with the side), open
vs the prior day's range aligned with the side, first-5-minute-candle direction. No level map, no raw prices.
Walk-forward (model refitted on earlier years only, 2019-2024): 2,227 trades (371 a year), net +0.0362 ATR
(+0.145 R, +0.050% of price), z 3.7, still z 3.3 at half a basis point each way, 5/6 years (2023 -0.004), SPY/QQQ/IWM
+0.047/+0.036/+0.027; the rejected half made +0.008 (difference z 2.2). Caution: it takes 70% of longs and 30% of
shorts, so part of what it learned is the 2017-2024 long drift; one hyper-parameter setting and two feature sets
were tried. `run_frozen.py` on 2023-2024 is in-sample for this pickle (mechanical test only).

## Runner-up 2: ORB15_WFPICK_RUNNERUP
The variant the same mechanical procedure would pick for 2025 when trained on all of 2017-2024: 15-minute range,
trigger on the first **1-minute** close beyond it (signal bars 09:45 to 11:59), **only in the direction of the first
5-minute candle** (09:34 close vs 09:30 open), entry next bar open, stop 0.25 ATR, **target 2R (0.5 ATR)**, else close.
2019-2024 net +0.0221 ATR, z 2.8, 5/6 years (2023 negative), 430 trades a year, SPY strongest.

## Expected on the holdout (stated before it is run)
If the edge is real it should show +0.01 to +0.03 ATR per trade net of 1 cent, positive in all three tickers, over
roughly 1,400 trades. A result at or below zero, like 2023-2024's +0.006, would mean the 2019-2022 effect has decayed.
