# RESULT: s-gap-intraday (opening-range breakout on single stocks in play)

Started 2026-12-24 23:48 ET, frozen 2026-12-24 23:59 ET. Development data only (`r4/dev`); the holdout
folder and `r4/raw` were never opened. Every number below is printed by a saved script in this folder.

## Answer in one paragraph

The published "stocks in play" breakout, applied to every gapping or reporting stock, is not an edge here: net
+0.08% per trade (z 0.8), +0.015 daily ATR (z 0.9), which is the same size as the index-ETF breakout from round
three (+0.012 ATR, z 0.95 on its holdout). A gap by itself is not a reason to watch a stock: on non-earnings gap
days a break on the gap side loses (net -0.26%, z -2.1). One narrow slice is strong in the single year of minute
data available: **on earnings reaction sessions, a break of the first five minutes' range on the side of the
overnight gap, held to the close: net +0.51% per trade, +0.18 R, z 3.9 to 4.3, 993 trades, both sides, both
liquidity halves, four of four quarters.** It does **not** reach the bar as written, because the bar asks for
walk-forward test years 2019 to 2024 and single-stock minute bars exist for 2024 only; the multi-year daily-bar
proxy (enter at the open in the gap direction on earnings days) is flat to negative over 2017 to 2024, and 2024
was that proxy's best year since 2017. The rule is frozen so the two-year holdout can judge it.

## Data and universe

- `minute_sessions.parquet` / `minute_bars.parquet`, 2024 only: 7,744 kept sessions; after hygiene 7,589 sessions,
  715 tickers, 252 dates (2,306 earnings reaction sessions before hygiene, 2,167 of them Yahoo-timed).
- Universe screen known the day before: prior close at least 5, trailing 20-day median dollar volume at least
  20 million dollars. Minute bars cover catalyst sessions only; there is no ordinary-day baseline.
- "Opening relative volume" is not measurable the published way (no ordinary-day minute bars). Proxy used: the
  opening range's dollar volume as a share of the trailing median daily dollar volume.
- Costs: 5 basis points round trip at 100 million dollars or more of median dollar volume, 15 below. Sensitivity at
  two and three times that.
- R = return over the distance from entry to stop. ATR = 14-day Wilder ATR on split-adjusted daily bars through the
  prior session.

## Hazards, each as handled

- **Survivorship (total):** stated; long and short reported separately and net of SPY's same-day open-to-close.
  The frozen rule is positive on both sides (long +0.46%, short +0.56%) and +0.46% net of SPY (z 3.6).
- **Splits / dividends:** split days, `suspect_gap` sessions and any session with a `suspect_gap` or
  low-confidence split in the prior 20 daily bars are dropped. Minute bars are vendor-adjusted, daily raw; only
  within-session returns and percent-of-ATR are used, so the basis cancels.
- **Timestamps:** only `status == 'ok'` sessions (the data track's per-session verdict); every 2024 session is
  true UTC.
- **Earnings timing:** the frozen rule uses Yahoo-confirmed reaction sessions only. Including the 69 extra trades
  on AlphaVantage-only timing changes nothing (+0.52%, z 4.1).
- **Costs:** above; break-even round trip for the frozen rule is 61 basis points.
- **Clustering:** every z is clustered by session date (6.7 trades per trade date, up to 42).
- **Look-ahead:** entries are resting stop orders at levels fixed at 09:35; gap, liquidity and ATR are known
  before the open. End-of-session columns of the session file are never read. The wick cleaner looks one bar
  ahead; with it switched off the frozen rule is +0.47% (z 3.9), +0.137 R (z 3.5).
- **One-minute ambiguity:** when a bar touches both the entry and the stop the trade is counted as stopped (or
  skipped when both range ends are hit in one bar). This matters only for the tight ATR stops, below.

## The published rule, all in-play sessions (2024, 6,039 to 7,280 trades, 252 dates) -- `base_variants.csv`

| Variant (first five minutes unless stated) | gross % | net % | z | R net | ATR net |
|---|---|---|---|---|---|
| candle direction, stop at other side of range | +0.182 | +0.077 | 0.8 | +0.008 | +0.015 |
| either side, stop at other side of range | +0.185 | +0.080 | 0.8 | +0.015 | +0.016 |
| candle direction, stop 0.10 ATR (the published stop), both-touched bar counted as stopped | -0.120 | -0.225 | -6.3 | -0.570 | -0.057 |
| same, both-touched entry bar decided by its close (optimistic) | +0.135 | +0.030 | 0.6 | +0.016 | +0.001 |
| candle direction, stop 0.25 ATR | +0.010 | -0.096 | -1.2 | -0.125 | -0.032 |
| 15-minute range, candle direction, stop at other side | +0.137 | +0.031 | 0.3 | -0.011 | +0.002 |
| no breakout: market at 09:35 in candle direction, no stop | +0.072 | -0.034 | -0.5 | n/a | -0.006 |
| mirror (fade the first candle on the opposite break) | +0.062 | -0.043 | -0.5 | -0.015 | -0.015 |

The 0.10 ATR stop cannot be judged on one-minute bars: the answer swings from -0.57 R to +0.02 R net with the
assumption about the entry bar. 43 of 96 grid cells are negative with z at or below -2, all with ATR stops.

Filters known at entry, on the first row (`filters.csv`): opening dollar volume at least 10% of a normal day
+0.157% (z 1.7) against +0.02% at 3% to 10% and -0.12% at 1% to 3% (the 85 trades under 1% are +1.2%, z 1.6); breakout with the gap -0.003%, against it +0.145% (z 0.7);
gap 3% to 6% -0.095%, gap 10% or more +0.97% (z 1.9, 493 trades); long +0.207%, short -0.043%;
**earnings sessions +0.266% (z 2.4), gap-only sessions +0.001% (z 0.0).**

## Walk-forward (by quarter inside 2024; the only kind possible) -- `walkforward.log`, `grid_rank.csv`

Grid: 12 breakout variants x 8 filters = 96 cells. For each test quarter the cell with the best date-clustered z
on earlier quarters was picked and scored on the next. Picked: five-minute range, either side, stop at the other
side, earnings sessions, break on the gap side, in all three test quarters (by R; by percent the Q2 pick was the
15-minute twin). Out of sample Q2 to Q4: 826 trades, 114 dates, net +0.524% (z 3.4), +0.142 R (z 3.0);
Q2 +0.36% (z 1.9), Q3 +0.45% (z 1.5), Q4 +0.74% (z 2.7). Six of 96 cells have full-year z of 2 or more; all six
are earnings cells.

## Frozen rule EARN_GAPSIDE_ORB5, 2024 -- `frozen_stats.log` (from `frozen_2023_2024.csv`)

| | n | dates | net % | z | R net | z |
|---|---|---|---|---|---|---|
| All | 993 | 149 | +0.507 | 3.9 | +0.176 | 4.3 |
| Long (gap up) | 524 | 118 | +0.458 | 2.3 | +0.137 | 2.1 |
| Short (gap down) | 469 | 121 | +0.562 | 2.8 | +0.220 | 3.5 |
| Liquidity top half | 497 | 125 | +0.364 | 2.3 | +0.146 | 2.5 |
| Liquidity bottom half | 496 | 108 | +0.650 | 3.1 | +0.206 | 3.5 |
| Q1 / Q2 / Q3 / Q4 | 225 / 239 / 248 / 281 | | +0.53 / +0.38 / +0.27 / +0.80 | 2.6 / 1.9 / 0.9 / 3.0 | +0.30 / +0.09 / +0.06 / +0.24 | |
| Entry by 09:59 | 885 | 147 | +0.589 | 4.3 | +0.201 | 4.4 |
| Entry 10:00 or later | 108 | 53 | -0.164 | -0.7 | -0.033 | -0.8 |

Gross +0.608% of price, +0.215 R, +0.201 ATR; net +0.163 ATR (z 4.2). Win rate 50.4%, stopped 29%, median net
+0.03%, median risk 3.0% of price. Net of SPY +0.456% (z 3.6). Cost doubled +0.406% (z 3.1), tripled +0.306%
(z 2.3).

Concentration: the five best dates carry 43% of the total and the ten best 64% (58% of dates are positive).
Dropping the ten best dates leaves +0.232% (z 2.0); dropping the ten best and ten worst +0.478% (z 4.6);
dropping the ten best tickers +0.316% (z 2.6); the top ticker is 5.9% of the total.

Contrasts on the same engine: earnings sessions where the first break is **against** the gap, traded that way,
-0.066% (z -0.6); gap-only sessions, break on the gap side, -0.263% (z -2.1); gap-only, break against the gap,
+0.227% (z 0.8). So it is earnings plus gap side, not gaps and not breakouts in general.

Neighbourhood (`sensitivity.csv`; robustness only, not re-tuned): range 3 / 10 / 15 / 30 minutes
+0.53 / +0.36 / +0.30 / +0.21% (z 3.7 / 3.0 / 2.3 / 2.0); stop 0.5 ATR +0.36%, 1.0 ATR +0.45%, no stop +0.59%
(z 4.4); entries to 09:59 only +0.59%, to 11:59 +0.53%; gap under 3% +0.34% (z 2.5), 3% or more +0.62% (z 3.2);
first candle agreeing with the gap +0.59% (z 3.3), disagreeing +0.32% (z 1.9). The stop adds nothing; the edge
is drift after the break, not the stop.

## Why this does not reach the bar

1. **One year.** The bar is z of 2 or more over walk-forward test years 2019 to 2024 and a clear majority of
   years positive. Minute bars start 2024-01-02. Four quarters of one bull-market year are four earnings seasons,
   not six years.
2. **The multi-year daily proxy does not support the broader idea** (`daily_proxy.csv`): entering at the open in
   the direction of the gap on Yahoo-timed earnings sessions and holding to the close nets -0.07% a trade over
   2019 to 2024 (z -1.1; by year -0.11, -0.32, -0.03, -0.07, +0.02, +0.06) and 2024 is the best year since 2017.
   Non-earnings gaps of 3% or more are negative in five of six years. The proxy cannot see the first five
   minutes, so it neither confirms nor refutes the conditional rule, but the rule and the proxy move together
   (per-date correlation 0.54 in 2024, `proxy_link.log`), so weaker proxy years probably mean weaker rule years.
3. **What the rule keeps is the smaller part of the move.** On traded sessions the stock goes +2.9% from open
   to close in the gap direction; the rule, entering at the range break, keeps +0.6% of it.
4. **Selection.** 103 rule variants were scored (96 grid cells plus 7 nulls and sensitivities), about 450
   descriptive slice cells were looked at, and 18 neighbourhood checks were run after the choice. The frozen cell's full-year z of 4.3 survives a 96-way correction, and
   the quarterly walk-forward picked it without seeing the test quarter, but all of that is inside 2024.
5. **Fill realism.** 39% of entries fill in the 09:35 bar and 69% by 09:40, on earnings mornings, with stop
   orders. 5 to 15 basis points may be light there; the result survives three times the cost.

## Comparison with the index ETFs (round three)

| | per trade, daily ATR, net | z | note |
|---|---|---|---|
| Index-ETF breakout, holdout 2025-2026 | +0.012 | 0.95 | round three |
| Stocks in play, published rule, no filter (2024) | +0.015 | 0.9 | +0.077% of price, +0.008 R |
| Earnings sessions, first-candle direction (2024) | +0.074 | 2.1 | +0.239%, +0.090 R; ten dates carry it |
| Earnings sessions, gap-side break (2024, frozen) | +0.163 | 4.2 | +0.507%, +0.176 R; in-sample choice |

## Product meaning

- Swapping the monitor from index ETFs to "gapping stocks" buys nothing: the unfiltered rule is the same weak
  lean as on the ETFs, and gap-only days lean the other way.
- If the holdout confirms the frozen rule, the thing to watch is the **earnings calendar**, not the gap scanner:
  about 2,200 reaction sessions a year in this universe, about 1,000 trades, nearly all entered between 09:35 and
  10:00, flat by the close. That needs a reliable pre-market / after-close flag for each report and one-minute
  bars at the open for several hundred names.
- Nothing should change in the product before the holdout result.

## Files

`orb_lib.py` (engine), `build_trades.py` -> `trades_dev.parquet`, `analyze.py` -> `base_variants.csv`,
`filters.csv`, `analyze.log`; `detail.py` -> `earn_detail.csv`, `detail.log`; `walkforward.py` ->
`walkforward_picks_*.csv`, `grid_rank.csv`, `walkforward.log`; `daily_proxy.py` -> `daily_proxy.csv`;
`proxy_link.py` -> `proxy_link.log`; `sensitivity.py` -> `sensitivity.csv`; `run_frozen.py` ->
`frozen_2023_2024.csv` (log `run_frozen_2023_2024.log`), `frozen_smoke_2024q4.csv`; `frozen_stats.py` ->
`frozen_stats.log`; `FROZEN.md`. `verify/dev_out.csv` is the 2024-07..12 run: its rows equal the same dates of the
2023-2024 run (output does not depend on the window start), and a run from a scratch folder holding daily bars
from 2024-07 plus a `daily_warmup_2024.parquet` built from dev rows gave a byte-identical file (scratch folder
deleted afterwards).
