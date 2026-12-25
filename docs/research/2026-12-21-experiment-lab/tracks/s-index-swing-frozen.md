# FROZEN: track s-index-swing (round four), frozen 2026-12-24 on development data only (to 2024-12-31)

Verdict on development data: **the bar is not reached.** The rule below is the best walk-forward candidate and is
frozen so the holdout can judge it. Runner: `python3 run_frozen.py <data_dir> <start> <end> <out.csv> [round_trip_bp=5]`.

## Primary rule: weak-close rebound (SPY, QQQ, IWM; long only)

In a trader's words: when an index ETF has a wide day and closes on its low, buy the next open and hold three sessions.

- **Signal (at the close of day t), per ticker:**
  1. close location = (close - low) / (high - low) is 0.10 or less (close in the bottom tenth of the day's range), and
  2. true range of day t (max of high-low, |high - prior close|, |low - prior close|) is at least 1.0 times the
     average true range of the 20 sessions before t (day t itself excluded).
- **Entry:** market at the open of t+1.
- **Exit:** market at the open three sessions later (the open of t+4). A new signal while long restarts the
  three-session clock, so one position can last longer (average 3.5 sessions in development).
- **Stop:** none. **Size:** one unit per ticker; tickers are traded independently.
- **Costs assumed:** 5 basis points per round trip (2 basis points shown as a sensitivity).
- Parameters: close location 0.10, range multiple 1.0, average-true-range window 20, hold 3. Nothing else.

Development numbers for this exact rule (test years 2019 to 2024, net of 5 basis points): 232 trades on 136 entry
dates, mean +0.72% per trade, week-clustered z 2.44, 65% winners, every year positive (2020 +0.33%, 2022 +0.02%).
Against buy-and-hold with the same time in market: +6.3% a year, z 1.81. By ticker: QQQ +1.18% (z 4.2), SPY +0.38%
(z 1.1), IWM +0.55% (z 1.2).

**What the holdout should be read against (set before looking):**
- Confirmed: pooled mean net per trade above zero with week-clustered z of 2 or more, timing alpha versus
  exposure-matched buy-and-hold above zero (`pooled_timing_alpha_ann` in the summary), and positive on at least two
  tickers with SPY or IWM among them.
- Consistent but unproven: mean net positive and above the ordinary same-length drift, z below 2. Two holdout years
  give about 45 entry dates, so the standard error is about 0.5% per trade: a true effect of 0.7% would show z near
  1.4. The holdout alone cannot prove this rule; it can refute it.
- Refuted: pooled mean net at or below zero, or timing alpha at or below zero.

## Runner-up 1: two lower closes, hold five (SPY, QQQ, IWM; long only)

Signal at the close of day t: the second (or later) consecutive lower close. Buy the open of t+1, sell at the open
five sessions later; a new signal while long restarts the clock. Long about 60% of the time.
Development, 2019 to 2024, net of 5 basis points: 299 trades, mean +1.15%, z 3.39; timing alpha +8.8% a year, z 2.46,
positive in all six years and on all three tickers. **Why it is not the primary:** in 2016 to 2018 its timing alpha
was negative (z -1.1 to -1.3), walk-forward selection would not have chosen it before 2024, and its neighbours in
the grid are weak (hold 3: z 0.9; three lower closes: z 0.5). It was found by looking at the test years.

## Runner-up 2: IWM overnight only

Buy IWM at every close, sell at the next open. Development 2019 to 2024: gross +7.4 basis points a night (z 2.8),
five of six years positive (2022 negative). Net depends entirely on cost: at 5 basis points a round trip +2.4 basis
points (z 0.97, Sharpe below buy-and-hold); at 2 basis points +5.4 (z 2.17). About 250 round trips a year. Not
present on SPY or QQQ (overnight minus intraday z 0.2 and 0.1).

## What is deliberately NOT frozen

Trend filters (close above the 20/50/100/200-day average, 21 to 252-day momentum, 50/200 cross) and volatility
switches (VIX level, VIX against its average, VIX/VIX3M) as long-or-flat rules: none improved risk-adjusted return in
the test years. They are exposure reducers, not edges.
