# Indicators minute by minute and by timeframe: rules frozen before any run

**Written:** 2026-12-22, before any command of this study was run.
**Asked for by:** the owner: no experiment so far looked at what the indicators were doing. Check
them each minute; find what goes with stop-outs, with missed targets and with targets reached; look
for abnormal patterns; EMAs, RSI, VWAP, volume; and compare 1, 5, 15 and 30 minute charts. Judge it
as a market analyst would.
**Kind:** SPIKE. Analysis only. No production write, spec or card change.

**What had been done before, stated plainly:** the experiment program's models used six indicator
readings at the fill (price against the 9 and 21 EMA on 5 minute and daily bars, opening volume
ratio, FTFC, strength against SPY, with the prior day). RSI, VWAP, MACD, stochastics, per-bar
volume, the 15 and 30 minute charts, and anything minute by minute had not been computed.

## Data

Production's trades 2017 to 2026 on SPY, QQQ and IWM (confirmed close, day-type filter, structural
stop, ratchet), on both builds of the cards. Raw one-minute bars with volume, unadjusted. No costs.

## The indicators

Computed with the repo's own functions (`lib.indicators`), never re-derived.
- **1 minute, as the live monitor computes them:** `add_signal_indicators` on each day's bars from 99
  minutes before the open (the monitor's warm-up) to the close: RSI 14 and 9, EMA 9, 20 and 50, MACD
  histogram, stochastic RSI, VWAP, relative volume (mean and median based), ATR expansion.
- **VWAP as a chart shows it:** anchored at 09:30, regular session only, beside the monitor's.
- **5, 15 and 30 minute:** regular-session bars joined across days, as a chart with regular hours
  shows them: RSI 14, EMA 9 and 20, MACD histogram.
- **Volume against the clock:** a bar's volume over the median volume of the same minute in the
  prior 20 sessions; the same for the last five bars and for the session so far.
Every reading is signed toward the trade (a down trade reads 100 less RSI, and distances are
positive when price is on the trade's side) and price distances are in the ticker's daily ATR. A
reading "at the fill" uses only bars completed before the fill.

## What is measured

Outcomes per trade: stopped at the first stop; T1 reached before the stop; the first quarter mark
reached; R under the ratchet; **the move over the next 30 minutes in ATR**, which does not depend on
where the stop or target sits; the furthest move for and against over the next 60 minutes.

1. **Information at the fill.** For every reading and every outcome: the rank correlation, per year
   and pooled; the spread between the top and bottom fifth (cut points from 2017 to 2023).
   A reading **holds** for an outcome when its pooled rank correlation is at least 1.96 standard
   errors from zero on 2017 to 2023 and again, with the same sign, on 2024 to 2026, on both builds of
   the cards. Holm at 5% over every reading and outcome on the holdout.
2. **Beyond distance.** The experiment program showed that distance to the stop and to the target
   sets most of the odds. So each reading is added alone to a distance-only model (stop distance, T1
   distance, entry time), walking forward by year, and all readings together are added to the
   program's 20-reading model. Brier gain for stopped, T1 reached and R above zero; and for the next
   30 minutes' move, the out-of-sample share of variance explained. Headline: all readings added to
   the 20-reading model, for stopped, T1 and R above zero.
3. **Timeframes.** The same reading on 1, 5, 15 and 30 minute bars side by side; and the number of
   timeframes aligned with the trade (price beyond that timeframe's 20 EMA and RSI above 50), from
   none to four, against every outcome.
4. **During the trade.** For trades still open with no T1 at 5, 10, 15 and 30 minutes after the
   fill: price back through VWAP, back through the 1 minute 9 EMA, 1 minute RSI under 50, MACD
   against the trade, 5 minute RSI under 50, a heavy bar against the trade in the last five bars
   (volume at least twice its usual). For each: how often it is present, and the rate of stopping
   before T1 with and without it. Then all of them added to the program's 15 minute model (where the
   trade stands, its worst and best so far): Brier gain, walking forward. Headline: that gain.
5. **Before the stop and before the target.** The readings 10, 5 and 1 minutes before the stop bar of
   trades that stopped, and before the T1 bar of trades that reached it; and the median path of each
   reading from 15 minutes before the fill to 30 after, for trades that stopped, reached T1, or did
   neither. Descriptions: after the fill a reading partly restates where price has gone.
6. **Abnormal states at the fill.** 1 minute RSI at 80 or more; at 50 or less; 5 minute RSI at 70 or
   more; price on the wrong side of VWAP; more than 0.5 ATR beyond VWAP; the 1 minute 9 EMA on the
   wrong side of the 20; all four timeframes aligned; none aligned; the last bar's volume three times
   its usual or more; half its usual or less; stochastic RSI at 95 or more; MACD against the trade.
   For each: how often, and stop rate, T1 rate, next 30 minutes and R against the other trades, on
   2017 to 2023 and on 2024 to 2026. Holds as in part 1, on the stop rate or the T1 rate.
7. **As rules.** Trade only when: price is on the trade's side of VWAP; the 1 minute EMAs are stacked
   with the trade; 1 minute RSI is between 50 and 70; 1 minute RSI is 70 or more; 5 minute RSI is
   above 50; at least three timeframes are aligned; the last five bars' volume is at least 1.5 times
   usual; MACD is with the trade on 1 and 5 minutes. Each against production in R per day on 2019 to
   2026, per session date, with the 2024 to 2026 sign, pooled and per ticker, both builds.

## Reading the result

An indicator "contributes" only if it holds in part 1 **and** adds beyond distance in part 2.
Everything else is reported as looked at and not contributing, with its numbers.
