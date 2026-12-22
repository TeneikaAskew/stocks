# Indicators minute by minute and by timeframe

**Date:** 2026-12-22. **Kind:** SPIKE, analysis only. No production write, spec or card change.
**Asked for by:** the owner: no experiment had looked at what the indicators were doing. Check them
each minute; find what goes with stop-outs, with missed targets and with targets reached; look for
abnormal patterns; EMAs, RSI, VWAP, volume; compare 1, 5, 15 and 30 minute charts; judge it as a
market analyst would.
**Rules:** `2026-12-22-indicator-study/prereg.md`, committed before any run.
**Data:** production's trades 2017 to 2026 on SPY, QQQ and IWM (3,609 on the study's cards, 3,835 on
the official-daily cards), raw one-minute bars with volume, no costs. Every indicator is computed by
the repo's own `lib.indicators`; the 1 minute set is the one the live monitor computes.

**What was missing before, stated plainly.** The earlier models used six indicator readings at the
fill. RSI, VWAP, MACD, stochastics, per-bar volume, the 15 and 30 minute charts and anything minute
by minute had never been computed. This study does all of it.

## Short answer

1. **The indicators do line up with stop-outs and targets, clearly and every year.** At the fill, a
   1 minute RSI of 76 or more goes with 30% stopped and 44% reaching T1; under 63 goes with 46%
   stopped and 27% reaching T1. Price well beyond VWAP, well beyond the 20 EMA, and volume above its
   usual for that minute all point the same way. 19 of 128 reading-and-outcome tests hold on both
   periods and both builds of the cards; 10 pass Holm.
2. **They are saying the same thing as distance.** A hot reading at the fill means price has already
   travelled: the stop is further behind and T1 is nearer. Once stop distance and T1 distance are in
   the model, none of the 19 adds anything. All indicators together make the model slightly worse.
3. **None of them says where price goes next.** Against the move over the following 30 minutes every
   reading is at zero: all of them together explain less than nothing out of sample, and call the
   direction right 50.4% of the time. None holds against R.
4. **Timeframe matters, and the answer is the 1 minute chart.** Every reading that holds is a
   1 minute reading, VWAP or volume. The 5, 15 and 30 minute RSI, EMAs and MACD hold for nothing.
5. **During a trade the warning signs are real and they restate where price already is.** Five
   minutes in, a trade back through VWAP stops out 59% of the time against 34%. Added to "where the
   trade stands against its fill and stop" they contribute nothing.
6. **Volume is the nearest thing to independent information.** It is the only family that adds a
   little beyond distance, and it does not clear the bar.
7. **Two abnormal patterns are worth knowing.** A 1 minute RSI of 80 or more at the fill is a better
   trade on hit rates, not a worse one. And the monitor's own relative-volume reading is not usable
   in the first ten minutes of the session.

## 1. At the fill: what goes with stop-outs and targets

Each reading uses only bars completed before the fill, signed toward the trade. Fifths are cut on
2017 to 2023. All tickers, all years, then 2024 to 2026 alone.

**1 minute RSI 14**

| RSI toward the trade | Trades | Stopped | T1 reached | First quarter mark | 2024 to 2026: stopped / T1 |
|---|---|---|---|---|---|
| Under 63 | 695 | 46% | 27% | 56% | 41% / 25% |
| 63 to 67 | 749 | 40% | 30% | 60% | 35% / 33% |
| 67 to 71 | 736 | 38% | 36% | 64% | 32% / 36% |
| 71 to 76 | 722 | 36% | 37% | 68% | 35% / 36% |
| 76 or more | 707 | 30% | 44% | 73% | 27% / 42% |

**Price beyond VWAP (anchored at 09:30), in ATR**

| Beyond VWAP | Trades | Stopped | T1 reached | First quarter mark | 2024 to 2026: stopped / T1 |
|---|---|---|---|---|---|
| Under 0.06 | 671 | 46% | 30% | 58% | 44% / 32% |
| 0.06 to 0.09 | 685 | 45% | 29% | 59% | 42% / 29% |
| 0.09 to 0.13 | 691 | 39% | 34% | 64% | 32% / 36% |
| 0.13 to 0.19 | 733 | 35% | 38% | 66% | 33% / 37% |
| 0.19 or more | 829 | 28% | 40% | 72% | 26% / 37% |

**Volume of the last five bars against what is usual for those minutes**

| Volume against usual | Trades | Stopped | T1 reached | First quarter mark | 2024 to 2026: stopped / T1 |
|---|---|---|---|---|---|
| Under 0.81 | 705 | 45% | 28% | 55% | 43% / 29% |
| 0.81 to 1.02 | 711 | 43% | 32% | 60% | 39% / 34% |
| 1.02 to 1.26 | 737 | 37% | 36% | 65% | 32% / 38% |
| 1.26 to 1.67 | 748 | 35% | 37% | 70% | 30% / 35% |
| 1.67 or more | 708 | 31% | 39% | 71% | 27% / 36% |

The readings that hold on both periods and both builds, by rank correlation (the sign held in 9 or
10 of the 10 years for every one, and on each ticker):

| Reading | With stop-outs, 2017 to 2023 / 2024 to 2026 | With T1 reached |
|---|---|---|
| 1 minute RSI 14 | -0.12 / -0.09 | +0.14 / +0.11 |
| 1 minute RSI 9 | -0.11 / -0.09 | +0.13 / +0.11 |
| 1 minute price beyond the 9 EMA | -0.09 / -0.09 | +0.15 / +0.16 |
| 1 minute price beyond the 20 EMA | -0.13 / -0.09 | +0.17 / +0.15 |
| 1 minute price beyond the 50 EMA | -0.17 / -0.12 | +0.18 / +0.13 |
| 1 minute MACD histogram | does not hold | +0.13 / +0.13 |
| 1 minute stochastic RSI | does not hold | +0.07 / +0.09 |
| Price beyond VWAP, from 09:30 | -0.13 / -0.14 | does not hold |
| Price beyond VWAP, as the monitor computes it | -0.16 / -0.14 | +0.14 / +0.07 |
| Last bar's volume against usual | -0.08 / -0.07 | does not hold |
| Last five bars' volume against usual | -0.10 / -0.11 | does not hold |
| Session volume so far against usual | -0.10 / -0.12 | does not hold |
| 1 minute ATR expansion | +0.05 / +0.07 | does not hold |

Looked at and holding for nothing: the 9, 20 and 50 EMA stacked with the trade (97% of entries are
stacked, so it cannot separate anything); the monitor's two relative-volume readings; every 5, 15
and 30 minute reading; the count of timeframes aligned. **No reading holds against R or against the
next 30 minutes.**

## 2. Why this is distance again

What each reading moves with at the fill (rank correlation, all trades):

| Reading | Stop distance in ATR | How far the fill is past the trigger | Session range used so far |
|---|---|---|---|
| 1 minute RSI | 0.21 | 0.52 | 0.20 |
| Price beyond the 1 minute 20 EMA | 0.51 | 0.61 | 0.64 |
| Price beyond VWAP | 0.51 | 0.32 | 0.85 |
| Last five bars' volume | 0.49 | 0.27 | 0.54 |

A strong reading is what a market that has already moved looks like. That same move puts the stop
further behind the fill and T1 closer in front, and those two distances are what set the odds.

| Model, walking forward by year | Stopped: AUC | T1 reached: AUC | R above zero: AUC |
|---|---|---|---|
| Distance only (stop distance, T1 distance, entry time) | 0.658 | 0.757 | 0.567 |
| Indicators only (all 32 readings) | 0.599 | 0.584 | 0.512 |
| The program's 20 readings | 0.660 | 0.759 | 0.568 |
| The 20 readings plus all 32 indicators | 0.659 | 0.753 | 0.552 |

- Adding all the indicators to the 20-reading model makes it **worse** on all three outcomes (Brier
  -0.0032, -0.0030, -0.0054; the last by 3.8 standard errors), on both builds. That is what adding
  noise does.
- Added one at a time to the distance-only model, **none of the 19 that hold adds a significant
  amount.**
- **Volume is the nearest.** Session volume so far adds +0.0012 for T1 (z 2.6 on the study's cards,
  2.1 on the official-daily cards) and the last five bars' volume +0.0010 (z 2.0 and 1.2). But
  volume's own link to T1 fades on 2024 to 2026 (rank correlation 0.11 down to 0.06), so by the frozen
  rule it does not contribute. It is the one reading I would keep watching.
- **The next 30 minutes.** Every reading together explains -4.3% of the variance out of sample (worse
  than guessing the average) and calls the direction right 50.4% of the time.

## 3. The four timeframes

Rank correlation of the same reading on each chart, all years (2024 to 2026 in brackets):

| Reading | Chart | With stop-outs | With T1 reached | With the next 30 minutes |
|---|---|---|---|---|
| RSI 14 | 1 minute | -0.11 (-0.09) | +0.13 (+0.11) | +0.02 (-0.00) |
| | 5 minute | -0.06 (-0.03) | -0.04 (-0.06) | +0.05 (+0.03) |
| | 15 minute | -0.03 (+0.02) | -0.05 (-0.12) | +0.01 (-0.04) |
| | 30 minute | -0.02 (+0.04) | -0.03 (-0.11) | +0.02 (-0.06) |
| Price beyond the 20 EMA | 1 minute | -0.12 (-0.09) | +0.17 (+0.15) | -0.01 (-0.01) |
| | 5 minute | -0.07 (-0.06) | -0.00 (-0.01) | +0.05 (+0.04) |
| | 15 minute | -0.06 (-0.04) | -0.02 (-0.05) | +0.05 (+0.02) |
| | 30 minute | -0.04 (+0.00) | -0.03 (-0.07) | +0.04 (-0.03) |
| MACD histogram | 1 minute | -0.05 (-0.03) | +0.13 (+0.13) | -0.01 (-0.01) |
| | 5 minute | -0.06 (-0.05) | -0.01 (-0.04) | +0.04 (+0.02) |
| | 15 minute | -0.07 (-0.09) | -0.02 (-0.01) | +0.04 (+0.09) |
| | 30 minute | -0.03 (+0.02) | -0.02 (-0.07) | +0.01 (+0.02) |

- **The information is on the 1 minute chart and falls away as the chart gets slower.** The slower
  charts describe a trend that began before this entry and say nothing about this entry's stop.
- **A recent pattern, not a validated one.** On 2024 to 2026, entries taken when the 15 and 30
  minute charts were already extended with the trade reached T1 less often: with all four timeframes
  aligned, 26% against about 41% (z -5.1). On 2017 to 2023 the same split shows nothing (z -1.4). It
  fails the two-period rule, so it is a lead and no more.

| Timeframes aligned with the trade | Trades | Stopped | T1 reached | R per trade | 2024 to 2026: stopped / T1 |
|---|---|---|---|---|---|
| 1 | 527 | 40% | 38% | +0.079 | 32% / 41% |
| 2 | 1,025 | 38% | 38% | +0.101 | 32% / 42% |
| 3 | 684 | 39% | 35% | -0.020 | 34% / 38% |
| 4 | 1,373 | 37% | 31% | +0.056 | 36% / 26% |

## 4. During the trade: the warning signs

Trades still open with no T1 yet. "Stopped" means the first stop came before T1.

| Warning sign | At 5 minutes: on how many | Stopped with it / without | At 15 minutes: on how many | Stopped with it / without |
|---|---|---|---|---|
| Price back through VWAP | 16% | 59% / 34% | 26% | 58% / 31% |
| Price back through the 1 minute 9 EMA | 31% | 50% / 33% | 47% | 50% / 27% |
| 1 minute RSI under 50 | 11% | 64% / 35% | 29% | 58% / 30% |
| 1 minute MACD against the trade | 22% | 50% / 35% | 69% | 43% / 26% |
| 5 minute RSI under 50 | 19% | 45% / 37% | 21% | 49% / 35% |
| A heavy bar against the trade in the last five | 23% | 35% / 39% | 22% | 37% / 38% |

- The first five hold on both periods with large margins (z 5 to 13). **A heavy bar against the trade
  means nothing**: trades stop out no more often after one.
- **They restate where price is.** At 15 minutes, among trades that are already down 0.25 stop
  distances or more, back through VWAP or not makes no difference (64% against 64%). Among trades
  still within 0.25 of the fill it does: 43% against 32% for VWAP, 38% against 29% for the 9 EMA,
  42% against 32% for RSI.
- Put in a model beside where the trade stands, its worst and its best so far, the signs add nothing
  at any checkpoint (Brier -0.0009 to -0.0029 at 5, 10, 15 and 30 minutes, both builds). The position
  model alone has AUC 0.75 at 15 minutes; the indicators alone 0.71; both together 0.75.
- So a trader watching VWAP and the 9 EMA is reading the same thing as a trader watching distance to
  the stop. The signs are valid shorthand. They are not an edge over the price.

## 5. Before the stop and before the target

Median readings (descriptions; these are measured with the ending already known):

| | Minutes before | Price against the fill (stop distances) | 1 minute RSI | 5 minute RSI | Beyond VWAP (ATR) | Bar volume against usual |
|---|---|---|---|---|---|---|
| Before a stop-out | 10 | -0.56 | 43 | 46 | -0.10 | 0.98 |
| | 5 | -0.69 | 40 | 44 | -0.13 | 1.03 |
| | 1 | -0.90 | 34 | 42 | -0.20 | 1.24 |
| Before T1 | 10 | +0.46 | 62 | 64 | +0.19 | 1.15 |
| | 5 | +0.51 | 64 | 65 | +0.22 | 1.26 |
| | 1 | +0.68 | 70 | 68 | +0.27 | 1.50 |

Ten minutes before a stop-out the typical trade is already more than halfway to its stop, below VWAP
and with RSI under 50. Volume rises into both endings, more into the target (1.5 times usual in the
last minute) than into the stop (1.24).

**Paths.** `2026-12-22-indicator-study/results/paths.png` shows the median of each reading from 15
minutes before the fill to 30 after, for trades that stopped, reached T1, or did neither. Before the
fill the three groups are nearly on top of each other: RSI 53 to 55 fifteen minutes out, 68 to 70 at
the fill. They separate only afterwards, as price does. The one visible gap before the fill is
volume: trades that went on to T1 had bar volume about 0.99 of usual in the run-up and 1.23 at the
fill, against 0.92 and 1.11 for trades that stopped.

## 6. Abnormal states at the fill

| State | Trades | Stopped: state / others | T1 reached: state / others | R per trade: state / others | Holds |
|---|---|---|---|---|---|
| 1 minute RSI at 80 or more | 317 (9%) | 27% / 39% | 47% / 33% | +0.067 / +0.057 | **yes** |
| Stochastic RSI at 95 or more | 1,314 (36%) | 36% / 39% | 39% / 32% | +0.060 / +0.056 | **yes** |
| Price more than 0.5 ATR beyond VWAP | 15 | 0% / 38% | 80% / 34% | +0.320 / +0.057 | yes, on 15 trades |
| Last bar's volume half of usual or less | 194 (5%) | 50% / 37% | 23% / 35% | -0.156 / +0.070 | no (2024 to 2026 too weak) |
| Last bar's volume three times usual or more | 239 (7%) | 36% / 38% | 41% / 34% | +0.061 / +0.058 | no |
| Price on the wrong side of VWAP | 86 (2%) | 48% / 38% | 27% / 35% | +0.053 / +0.058 | no |
| All four timeframes aligned | 1,373 (38%) | 37% / 39% | 31% / 37% | +0.056 / +0.059 | no |
| 5 minute RSI at 70 or more | 1,415 (39%) | 35% / 40% | 33% / 36% | +0.069 / +0.050 | no |
| 1 minute MACD against the trade | 88 (2%) | 35% / 38% | 38% / 35% | +0.263 / +0.053 | no |

- **"Overbought" is not a warning here.** A breakout entered with the 1 minute RSI at 80 or more is
  stopped less and reaches T1 more, in both periods. The textbook reading (overbought, expect a
  pullback) is wrong for these entries.
- **A thin-volume entry is the nearest thing to a red flag**: half the usual volume or less on the
  bar before the fill, 5% of trades, stopped 50% of the time and negative on average. It is clear on
  2017 to 2023 (z 3.4) and too weak on 2024 to 2026 (z 0.8) to pass.
- Never seen at a fill: 1 minute RSI at 50 or less, and no timeframe aligned. The entry rule (a five
  minute close through the trigger) cannot produce them.

**An abnormal pattern in the monitor's own reading.** The monitor's relative volume divides a bar by
the last 20 bars in its window. In the first ten minutes of the session that window still holds
thin premarket bars, so the reading is inflated: the median-based version has a median of 15.7 for
entries in the first ten minutes and about 1.0 afterwards; the mean-based version 2.2 against 0.9.
Neither of the monitor's two volume readings holds for any outcome. Volume measured against the same
minute on the prior 20 sessions does. This is a reading to fix before anything is built on it; it
was not changed here.

## 7. As rules

Trade only when the statement is true, against production, 2019 to 2026:

| Trade only when | Trades kept | T1: kept / dropped | Stopped: kept / dropped | R per day against production |
|---|---|---|---|---|
| Price is on the trade's side of VWAP | 98% | 35% / 27% | 38% / 48% | -0.002 (z -0.3) |
| The 1 minute EMAs are stacked with the trade | 97% | 35% / 32% | 38% / 43% | +0.001 (z 0.2) |
| 1 minute RSI is between 50 and 70 | 55% | 30% / 40% | 42% / 33% | -0.046 (z -1.9) |
| 1 minute RSI is 70 or more | 45% | 40% / 30% | 33% / 42% | -0.046 (z -1.5) |
| 5 minute RSI is above 50 | 83% | 34% / 38% | 38% / 41% | -0.018 (z -1.1) |
| At least three timeframes are aligned | 57% | 32% / 38% | 37% / 39% | -0.072 (z -2.6) |
| The last five bars' volume is at least 1.5 times usual | 26% | 40% / 33% | 31% / 41% | -0.082 (z -2.3) |
| MACD is with the trade on 1 and 5 minutes | 76% | 33% / 38% | 38% / 39% | -0.027 (z -1.4) |

None holds, pooled or on any single ticker, on either build. The rules that raise the hit rate
(RSI 70 or more; high volume) do it by keeping the trades with far stops and near targets, which win
more often and win less each time.

## What this means for the card

- An indicator line on the card is honest as a description of the odds: "RSI 76 or more at entry:
  stopped 30%, T1 44%". It must not be read as a second, independent reason beside distance. A card
  that prints the distance-based probability already contains it.
- If one reading is added, it should be volume against the same minute on prior sessions, with the
  monitor's own volume reading fixed or dropped first.
- During a trade, "back through VWAP" and "RSI under 50" are fair plain-words warnings. The number
  behind them is the same number as "how close is the stop".

## Limits

- The trades are production's entries only: a five minute close through the trigger. At that moment
  the 1 minute readings are always hot (median RSI 69, EMAs stacked 97% of the time), so this study
  cannot say what the indicators do at other kinds of entry.
- The 5, 15 and 30 minute charts are regular hours joined across days; the 1 minute set starts 99
  minutes before the open, as the monitor's does. The monitor's window rolls after 200 bars, which
  changes its VWAP after about 11:10; that roll was not reproduced.
- 128 tests in part 1; Holm was applied on the holdout. The fifths and state tables are descriptions.
- Part 5 and the chart are hindsight by construction.

## Reproduce

```
D=docs/superpowers/spikes/2026-12-22-indicator-study
P=docs/superpowers/spikes/2026-12-21-experiment-program
python3 $D/build.py --program $P --bars-dir <bars> --out $D/ledgers/study
python3 $D/build.py --program $P/official-daily --bars-dir <bars> --out $D/ledgers/official
python3 $D/score.py
```
`score.py` reads only the committed ledgers. Full tables: `results/results.md`.
