# RESULT — track w-orb: opening-range breakout as a replacement entry (development window only)

Data: `bars_dev` 1-minute bars, SPY/QQQ/IWM, development window 2017-2024 (2016-06 on as warm-up). Holdout 2025-2026
never opened. Units: R (own stop), ATR (14-session Wilder ATR of the regular session, prior session), % of price.
"Net" = minus 1 cent per share round trip. z is session-clustered (all tickers on one date = one cluster).
Scripts: `orb.py` (engine), `explore.py` (grid -> `trades_dev.parquet`), `analyze.py`, `walkforward.py`, `detail.py`,
`sensitivity.py`, `run_frozen.py`. Variants tried: **288 base rules** (3 ranges x 2 confirm bars x 2 first-candle
settings x 4 stops x 6 exits), each with a mirror trade, x **11 filters = 3,168 candidates** in the walk-forward,
plus 21 one-at-a-time sensitivity runs around the frozen rule, 4 null-baseline splits, and a meta-label model with
2 feature sets (one hyper-parameter setting). Extra scripts: `extras.py`, `meta.py`, `meta_importance.py`.

## Verdict in one paragraph

A plain opening-range breakout carries a **small, real-looking, low-margin** edge on development data: 15-minute range,
first 5-minute close beyond it before noon, stop 0.25 ATR, target 3R or the close. Chosen year by year on earlier
data only, the walk-forward test years 2019-2024 give **+0.0195 ATR per trade net (+0.078 R, about +0.027% of price),
z 2.25, positive in 5 of 6 years, positive in all three tickers**. That clears the round's bar narrowly at 1 cent.
It does **not** clear it at half a basis point each way (z 1.73), the 10 best sessions of 1,296 carry 40% of the
walk-forward profit (z 1.39 without them), and 2023-2024 are close to zero (+0.006 ATR, z 0.5). The mirror trade loses
(-0.010 ATR), so the direction information is real, but the follow-through rate is 51.6% against a 50% coin flip:
the money comes from a 40% win rate with winners 1.7x the size of losers, i.e. from trend days. The "in play"
effect (high relative-volume opening ranges follow through more) is **not there** on index ETFs. No single entry filter
survived walk-forward; adding filters made the out-of-sample result worse. One thing did add: a small meta-label model
on the ORB trades (H8), refitted on earlier years only, whose top half made +0.036 ATR net (z 3.7, still z 3.3 at half a
basis point each way) against +0.008 for the half it rejected. It is frozen as runner-up 1, not as the main rule,
because its incremental evidence is thinner (difference z 2.2) and it leans long in a rising sample.

## H1. Does any ORB structure have an edge? (all 288 base rules, dev 2017-2024, in-sample)

222 of 288 are net positive; 28 have z >= 2; 3 have z >= 3; median z 0.94. Mirrors: 49 of 288 positive, median z -1.16.
Mean net ATR per trade across variants (`base_variants.csv`):

| Choice | values (net ATR/trade, mean over variants) |
|---|---|
| Opening range | 5 min +0.0027 · **15 min +0.0097** · 30 min +0.0059 |
| Confirm bar | 1-min close +0.0067 · 5-min close +0.0055 |
| First-5-min-candle direction only | off +0.0039 · on +0.0083 (fewer trades, same z) |
| Stop | **0.25 ATR +0.0081** · other side of range +0.0062 · 0.5 ATR +0.0061 · range midpoint +0.0040 |
| Exit | **hold to close +0.0122 · 3R +0.0111** · 2R +0.0092 · VWAP trail +0.0054 · 1R +0.0026 · 5-min swing trail **-0.0041** |

Trailing by the prior 5-minute bar's low/high destroys it (every such variant negative after cost, stopped 100%).
Trailing by VWAP keeps about a third. Taking 1R gives it back. Same message as the brief study: the money is in runs.

## H2. Walk-forward by year (test 2019-2024, choices fixed on earlier years) — `walkforward_summary.csv`, `walkforward_picks.csv`

| Selection (on training years only) | OOS trades | sessions | gross ATR | net ATR | z | net R | net at 0.5bp each way (z) | years + | SPY / QQQ / IWM net ATR | in-sample (train) net ATR |
|---|---|---|---|---|---|---|---|---|---|---|
| best of 288 no-filter rules | 2,845 | 1,296 | +0.0219 | **+0.0195** | **2.25** | +0.078 | +0.0150 (1.73) | 5/6 | +0.020 / +0.022 / +0.016 | +0.0258 |
| top-10 ensemble of the 288 | 31,312 | 1,498 | +0.0217 | +0.0193 | 2.60 | +0.076 | +0.0150 (2.02) | 5/6 | all positive | +0.0219 |
| hold-to-close rules only | 2,845 | 1,296 | +0.0231 | +0.0207 | 2.11 | +0.083 | +0.0162 (1.66) | 5/6 | all positive | +0.0269 |
| best of 3,168 (with filters) | 1,063 | 595 | +0.0244 | +0.0219 | 1.58 | +0.088 | +0.0177 (1.27) | 5/6 | +0.043 / +0.027 / **-0.006** | +0.0613 |
| top-10 of 3,168 (with filters) | 11,854 | 1,142 | +0.0185 | +0.0160 | 1.61 | +0.077 | +0.0117 (1.18) | 4/6 | — | +0.0519 |

No-filter pick by test year (net ATR): 2019 +0.021 · 2020 +0.010 · 2021 +0.073 · 2022 +0.028 · **2023 -0.013** · 2024 +0.009.
Picks: 2019-2023 "15m range, 5m close, first-candle direction, 0.25 ATR stop, 3R (2R in 2022)"; 2024 = the frozen rule.
Without the 10 best sessions: +0.0117 ATR, z 1.39. With filters the pick was "gap > 0.3 ATR in the breakout direction"
every year from 2020 (training z up to 3.9) and it lost 0.051 ATR per trade in 2023: the filter is over-fitted.

## H3. The frozen rule as a fixed rule (`frozen_detail.csv`; in-sample for the choice of rule)

15-min range, first 5-min close beyond it before 12:00, enter next bar open, stop 0.25 ATR, target 0.75 ATR, else close.

| Slice | trades | win | stopped | target | gross R | net R | gross ATR | net ATR | z | net ATR @0.5bp e/w (z) | net % of price |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2017-2018 (never a test year) | 1,464 | 36.4% | 57.6% | 14.4% | +0.074 | +0.051 | +0.0185 | +0.0129 | 0.96 | +0.0082 (0.61) | +0.008 |
| 2019-2024 | 4,411 | 40.1% | 54.1% | 11.0% | +0.099 | +0.089 | +0.0247 | **+0.0223** | 3.01 | +0.0180 (2.43) | +0.032 |
| 2019 / 2020 / 2021 | 731 / 736 / 739 | | | | | | | +0.026 / +0.007 / +0.053 | 1.4 / 0.4 / 3.1 | | |
| 2022 / 2023 / 2024 | 747 / 726 / 732 | | | | | | | +0.036 / +0.003 / +0.009 | 1.8 / 0.2 / 0.5 | | |
| SPY / QQQ / IWM 2019-2024 | 1,480 / 1,476 / 1,455 | | | | | | | +0.025 / +0.023 / +0.019 | 2.7 / 2.3 / 2.1 | | |
| LONG / SHORT 2019-2024 | 2,252 / 2,159 | 43.5% / 36.5% | | | | | | +0.029 / +0.016 | 2.8 / 1.4 | | |
| 2019-2024 minus 10 best sessions | 4,381 | | | | | | | +0.0173 | 2.37 | +0.0131 (1.79) | |
| 2019-2024 minus best 1% of sessions | 4,366 | | | | | | | +0.0148 | 2.05 | +0.0105 (1.46) | |

About 735 trades a year (245 per ticker: it triggers on 98% of sessions), median entry 09:55 ET. Average win
+0.41 ATR, average loss -0.24 ATR. Top 10 sessions = 23% of the profit; 44% of sessions are net positive.
Sensitivity (`sensitivity.csv`, 2019-2024 net ATR / z): range 10m +0.021/2.8, 20m +0.019/2.5, 45m +0.016/2.1,
60m +0.009/1.2; stop 0.15 ATR +0.010/2.0, 0.2 +0.018/2.8, 0.3 +0.026/3.2, 0.4 +0.023/2.5; target 1.5R +0.017, 4R
+0.023, 5R +0.024; cutoff 10:15 to 15:30 +0.021 to +0.023; 1-minute confirm +0.022/2.9. A plateau, not a spike.
Variants: hold to close +0.0206 (z 2.5, 6/6 years, but 48% of profit from 10 sessions; not frozen); frozen runner-up 2,
1-min close + first-candle direction + 2R, +0.0221 (z 2.8, 5/6 years, 2023 -0.015). Runner-up 1 is the meta-label (H8).

## H4. Honest hit rates: target before stop vs the no-edge rate and vs a mirror trade (`hit_rates.csv`)

Frozen entry, stop 0.25 ATR, 2019-2024, 4,411 trades. "Mirror" = opposite direction at the same bar, same distances.

| Target | hit | stopped | neither (close) | hit of resolved | no-edge 1/(1+T) | mirror hit of resolved | R | mirror R |
|---|---|---|---|---|---|---|---|---|
| 1R (0.25 ATR) | 48.1% | 45.2% | 6.7% | **51.6%** | 50.0% | 48.4% | +0.033 | -0.033 |
| 2R (0.50 ATR) | 24.6% | 52.6% | 22.9% | 31.9% | 33.3% | 28.1% | +0.088 | -0.031 |
| 3R (0.75 ATR) | 11.0% | 54.1% | 35.0% | 16.8% | 25.0% | 15.0% | +0.099 | -0.032 |

Read: the breakout direction is right about 1.6 points more often than a coin (and 3 points more than its mirror).
At 2R and 3R the resolved rate is *below* the no-edge rate because a quarter to a third of trades reach neither and
are closed at the bell, mostly in profit; that is where the expectancy comes from. Over all 48 1R-target variants the
pooled 1R resolved rate is 50.8% vs mirror 49.2%. 2017-2018: 1R 50.9% vs mirror 49.1%.

## H5. "In play": do high relative-volume opening ranges follow through more? No. (`inplay_frozen.csv`, `inplay_rvol.csv`)

Relative volume = opening-range volume / mean of the same window over the prior 14 sessions. Frozen rule, 2019-2024:

| RVOL | trades | win | stopped | hit 3R | max favourable (ATR) | net ATR | z | years + |
|---|---|---|---|---|---|---|---|---|
| < 0.8 | 1,389 | 42.8% | 49.0% | 7.6% | 0.285 | +0.021 | 1.9 | 6/6 |
| 0.8-1.0 | 1,249 | 41.3% | 51.8% | 10.1% | 0.300 | +0.030 | 2.5 | 4/6 |
| 1.0-1.2 | 754 | 38.7% | 56.9% | 12.3% | 0.317 | +0.022 | 1.5 | 4/6 |
| 1.2-1.5 | 588 | 36.4% | 60.2% | 13.8% | 0.304 | +0.011 | 0.6 | 2/6 |
| >= 1.5 | 431 | 35.3% | 63.6% | 17.9% | 0.331 | +0.020 | 0.8 | 5/6 |
| >= 1.2 minus < 1.2 | | -5.4 pts | +9.8 pts | | | **-0.0096** (se 0.016) | -0.6 | SPY -0.018, QQQ +0.009, IWM -0.020 |

High-volume opens move further in both directions (bigger excursion, more targets *and* more stops); the win rate
falls and the net difference is zero to slightly negative. Rank correlation of RVOL with net result -0.06. With the
range-based stop and hold to close (`inplay_rvol.csv`) RVOL >= 1.2 is flat to negative for 15- and 30-minute ranges.
The stock-picking "in play" effect does not transfer to index ETFs. Do not gate on relative volume.

## H6. Other entry-time filters (15m range, 5m close, range stop, hold to close; dev in-sample; `filters.csv`)

| Filter | trades | net ATR | z |
|---|---|---|---|
| none | 5,875 | +0.013 | 1.6 |
| range 0.2-0.35 ATR / < 0.2 / >= 0.35 | 2,995 / 1,328 / 1,552 | +0.024 / +0.010 / -0.006 | 2.4 / 0.9 / -0.3 |
| gap with breakout / against | 2,890 / 2,967 | +0.020 / +0.007 | 1.7 / 0.6 |
| gap > 0.3 ATR with / against | 1,272 / 1,266 | +0.032 / +0.022 | 1.7 / 1.1 |
| open inside prior-day range / outside with / outside against | 3,525 / 1,193 / 1,157 | +0.010 / +0.016 / +0.019 | 1.0 / 1.0 / 1.0 |
| map level within 0.1 ATR beyond the range edge / none within 0.1 / none within 0.3 | 2,543 / 2,907 / 1,155 | +0.017 / +0.010 / -0.001 | 1.7 / 0.9 / -0.1 |
| first 5-min candle with / against | 3,358 / 2,471 | +0.017 / +0.007 | 1.7 / 0.6 |
| entry before 10:30 / after | 5,163 / 712 | +0.017 / -0.014 | 1.9 / -0.9 |

Nothing here is strong enough to trust: "room to run" on the level map points the wrong way, a too-wide range is the
only consistent negative, and when filters were allowed into the walk-forward (H2) the result got worse (z 1.58 vs
2.25, IWM negative). Filters are **not supported**; the frozen rule uses none.

## H7. Is the breakout needed, or is it just early momentum? (`null_baseline.csv`, 2019-2024, same stop/target)

| Entry | trades | win | net ATR | z | years + |
|---|---|---|---|---|---|
| Frozen ORB | 4,411 | 40.1% | +0.0223 | 3.0 | 6/6 |
| Momentum, no breakout needed: 09:50 open in the direction of the 09:30-09:49 move | 4,503 | 37.4% | +0.0153 | 2.2 | 5/6 |
| ... of which sessions with no breakout by 09:49 | 3,061 | 36.1% | +0.0050 | 0.6 | 3/6 |
| Frozen ORB, breakout on the first eligible bar (09:45-09:49) | 1,442 | 40.3% | +0.0370 | 2.9 | 5/6 |
| Frozen ORB, breakout later than 09:49 | 2,969 | 40.0% | +0.0152 | 1.8 | 5/6 |

The close beyond the range carries the information: early direction without a breakout is worth nothing. Breakouts on
the very first 5-minute bar after the range are the strongest (exploratory split, not used to re-tune the rule).

## H8. Meta-label on the ORB: can a model pick the breakouts that follow through? (`meta_label.csv`, `meta_importance.csv`)

Gradient-boosted classifier of "trade ends net positive" on the frozen rule's trades, refitted each year on earlier
years only; take the trade when the score is at or above the training median. 11 entry-time features, no level map.

| Walk-forward 2019-2024 | trades | win | stopped | net R | net ATR | z | net ATR @0.5bp e/w (z) | net % | years + |
|---|---|---|---|---|---|---|---|---|---|
| all ORB trades | 4,411 | 40.1% | 54.1% | +0.089 | +0.0223 | 3.0 | +0.0180 (2.4) | +0.032 | 6/6 |
| **model's top half** | 2,227 | 43.6% | 50.3% | +0.145 | **+0.0362** | **3.7** | +0.0320 (3.3) | +0.050 | 5/6 |
| model's bottom half | 2,184 | 36.6% | 58.0% | +0.033 | +0.0081 | 0.8 | +0.0038 (0.4) | +0.013 | 3/6 |
| top half SPY / QQQ / IWM | 724 / 667 / 836 | | | | +0.047 / +0.036 / +0.027 | 3.6 / 2.4 / 2.3 | | | |
| top half minus 10 best sessions | 2,197 | | | | +0.0265 | 2.9 | +0.0224 (2.4) | | |

Top minus bottom +0.028 ATR, z 2.2; top beats bottom in 4 of 6 years (not 2022, 2023). Top half by year: 2019 +0.058,
2020 +0.024, 2021 +0.076, 2022 +0.032, 2023 -0.004, 2024 +0.033. The first feature set tried (13 features incl. raw ATR
and level-map room) gave the same picture (+0.0353, z 3.7; difference z 2.1). What it keys on (permutation importance):
side (it takes 70% of longs, 30% of shorts), gap size, weekday, relative volume (prefers *lower*), range width, entry
minute. Caveats: part of this is the long drift of 2017-2024; the base rule was itself chosen on the same years; the
weekday feature is probably noise. This is the E-18 result again in a new place: a meta-label on a rule-based
breakout is where the predictability sits. Frozen as runner-up 1 (`meta_model.pkl`), to be judged by the holdout.

## What the product change would be

Replace the monitor's momentum/mean-reversion fire and the brief's trigger with **one ORB card per ticker per day**:
"first 5-minute close outside the 09:30-09:44 range before noon; stop 0.25 ATR; target 0.75 ATR; otherwise out at the
close", published with its measured numbers: +0.25 ATR is reached before -0.25 ATR 51.6% of resolved cases (coin 50%,
opposite trade 48.4%); 40% of trades win, 54% stop out; average win 0.41 ATR vs loss 0.24 ATR; expectancy about
+0.02 ATR (+0.03% of price) per trade net of a cent; the gross edge is about 3.5 basis points of price round trip
(about 7 cents a share on IWM, 13 cents on SPY and QQQ, `breakeven_cost.csv`), so it is gone if all-in costs reach that.
It gives every alert a stop price (today a fire has none), caps alerts at one per ticker per day (today: bursts), and
drops trailing exits that the data says destroy the result. It is an index-share edge of a few basis points, not an
options signal by itself. If the holdout confirms H8, the card also carries a model score and only the top half is
shown as "A-grade" (+0.036 ATR per trade net, 44% win rate in walk-forward).

## Caveats
- Marginal: passes at 1 cent, fails z 2 at half a basis point each way in the walk-forward; 2023-2024 near zero.
- 2017-2018 alone is positive but insignificant (z 1.0); most of the evidence is 2019, 2021 and 2022.
- Fills assume next-bar-open entry and stop fills at the stop price (bar open on a gap); no extra slippage on stops.
- ATR is computed from regular-session bars (median ratio to the brief map's ATR 1.00, 5th-95th pct 0.92-1.06).
- Not run: hyper-parameter search or probability calibration for the meta-label; a nested walk-forward that re-picks the
  base rule and refits the meta-label together; 10/20-minute ranges and other stops only as sensitivity.
