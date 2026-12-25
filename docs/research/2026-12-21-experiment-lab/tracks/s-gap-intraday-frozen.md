# FROZEN: track s-gap-intraday (opening-range breakout on single stocks in play), frozen 2026-12-24 23:59 ET

Development data only: `r4/dev` (single-stock minute bars exist for 2024 only; daily bars 2016-05 to 2024-12).
Nothing under `r4/holdout/` or `r4/raw/` was opened. Runner:
`python3 run_frozen.py <data_dir> <start> <end> <out.csv>` (constants only, no fitting inside the window; reads
`minute_sessions.parquet`, `minute_bars.parquet`, `daily.parquet` and, when present, `daily_warmup_2024.parquet`
from `<data_dir>`; up to 400 calendar days before `<start>` are read as ATR warm-up, nothing after `<end>`).
It writes all three rules below, one row per trade, column `rule`.

## The rule I would stake on: EARN_GAPSIDE_ORB5

In a trader's words: **on the first session a stock can be traded after an earnings report, wait five minutes.
Put a stop order at each end of the first five minutes' range. If the end on the side of the overnight gap is
hit first, take that trade (long above the range after a gap up, short below it after a gap down), stop at the
other end of the range, and hold to the close. If the other end is hit first, stand aside for the day.**

Every parameter:

1. **Universe, known the day before:** prior raw close at least 5 dollars and trailing 20-day median dollar volume
   at least 20 million dollars (the screen the minute export used; re-asserted in the runner).
2. **Session:** the earnings reaction session (`reason == 'earnings_reaction'`: the report date itself for a
   pre-market report, the next session for an after-close report), **Yahoo-confirmed timing only**
   (`timing_source == 'yahoo'`). The session's overnight gap (`gap_pct`, raw open times split ratio over prior raw
   close) must be non-zero; its sign is the "gap side". No minimum gap size.
3. **Opening range:** high and low of the one-minute bars 09:30 to 09:34 ET (at least 3 of the 5 bars present,
   first bar no later than 09:31).
4. **Entry:** resting stop orders at the range high and the range low from the 09:35 bar on, no new entry after the
   15:29 bar. The first level touched decides: touched on the gap side, the trade is taken at that level (at the
   bar's open if it opens beyond the level); touched on the other side first, no trade that day; both in the same
   one-minute bar, no trade.
5. **Stop:** the other end of the opening range (gap through it fills at the bar's open). One trade per ticker per
   session, no re-entry, no target.
6. **Exit:** the close of the last regular-session bar (13:00 on half days).
7. **Costs charged:** 5 basis points round trip when the trailing median dollar volume is at least 100 million
   dollars, 15 basis points otherwise.
8. **Hygiene:** sessions dropped when the session is a split day or flagged `suspect_gap`, when any of the prior
   20 daily bars is `suspect_gap` or a low-confidence split, with fewer than 30 prior daily bars, or with a minute
   status other than `ok`. Isolated one-bar wicks more than 0.30 daily ATR beyond the bar's body and both
   neighbouring bars are clipped (round three's rule; it looks one bar ahead, so the result without any cleaning
   is reported too: +0.47% instead of +0.51%).

Development numbers (2024, the only year available): 993 trades on 149 dates, 536 tickers; gross +0.608% of price,
**net +0.507% per trade (date-clustered SE 0.130, z 3.9)**; +0.215 R gross, **+0.176 R net (z 4.3)**;
+0.163 daily ATR net. Win rate 50%, stopped 29%, median risk 3.0% of price. Long +0.46% (z 2.3), short +0.56%
(z 2.8). Quarters +0.53 / +0.38 / +0.27 / +0.80%. These figures are in-sample for the choice of rule; the
walk-forward by quarter (pick on earlier quarters, score the next) picked this cell every time and scored
+0.52% net, z 3.4, over Q2 to Q4 (826 trades; the grid cell also holds the 69 trades on AlphaVantage-only timing,
which the frozen rule leaves out).

## Runner-up 1: EARN_CANDLE_ORB5 (the published form, restricted to earnings sessions)
Same sessions, range, stop, exit and costs. One stop order only, on the side of the first five-minute candle
(09:34 close above the 09:30 open: buy stop at the range high; below: sell stop at the range low; equal: no trade).
The gap is not used. 2024: 1,625 trades, 160 dates, net +0.239% (z 2.1), +0.090 R (z 2.4), +0.074 ATR;
quarters -0.04 / +0.20 / +0.04 / +0.73%; the ten best dates carry 99% of the total.

## Runner-up 2: INPLAY_CANDLE_ORB5 (the published "stocks in play" rule with no filter)
Runner-up 1's rule on every exported in-play session: earnings reaction sessions of either timing source, the
alternate earnings session, and every session with an opening gap of 3% or more. This is the direct comparison
with the index-ETF breakout. 2024: 6,039 trades, 252 dates, gross +0.182%, net +0.077% (z 0.8), +0.008 R (z 0.2),
+0.015 ATR (z 0.9); break-even cost 18 basis points.

## Expected on the holdout (stated before it is run)
About 1,500 to 1,900 EARN_GAPSIDE_ORB5 trades in 2025 and 2026. If the effect is real: net +0.2% to +0.5% per
trade, positive on both the long and the short side, z of 2 or more, positive in most quarters. A result between
zero and +0.1% with z under 1.5 means 2024 (and its fourth quarter in particular) flattered it and the rule should
not ship. Runner-up 2 is expected near zero net.
