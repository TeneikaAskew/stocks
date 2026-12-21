# w-daytype: frozen rules (frozen 2026-12-21, before any 2025-2026 bar was read)

Status in one line: **no day-type rule reached the bar under strict walk-forward selection on 2019-2024.** The rule
below is the best candidate, frozen anyway so the holdout can judge it. What did hold up is the *direction read*
(a hit rate, not a money rule); it is stated at the bottom with its measured odds.

All rules: SPY, QQQ, IWM; full sessions only (half days skipped); at most one trade per ticker per day per rule;
only 1-minute bars are needed (no level map). "Price at 10:00" means the close of the 09:59 bar. Entries fill at
the open of the next bar (the 10:00 or 12:00 bar). Stops are judged on 1-minute **closes** and exit at the next
bar's open (so a bad-print wick cannot stop the trade). The prior-day high and low are taken from 1-minute opens and
closes of the prior regular session (wicks ignored).

## The one rule: R1_mom1000_vwap ("10:00 day read with a VWAP stop")

1. At 10:00 ET compute `move = price at 10:00 / prior regular-session close - 1`.
2. `sigma` = root-mean-square of that same 10:00 move over the previous 20 sessions (today excluded).
3. `z = move / sigma`. Signal if `|z| > 1.0` **and** price is on the same side of session VWAP as the move
   (above VWAP for an up move, below for a down move). VWAP = sum(1-minute close x volume) / sum(volume) from 09:30.
4. Enter in the direction of the move at the 10:00 bar open (long if z > 0, short if z < 0).
5. Stop: the first 1-minute close back through the running session VWAP; exit at the next bar's open.
6. Otherwise exit at the 15:59 close. No target.

Parameters: checkpoint 10:00, sigma window 20 sessions, threshold 1.0, stop = session VWAP. Nothing is fitted.

Development record (net of 1 cent round trip; z is clustered by session):

| window | trades | sessions | win rate | gross % | net % | net ATR | z |
|---|---|---|---|---|---|---|---|
| 2015-2018 | 716 | 376 | 30% | +0.033 | +0.027 | +0.034 | 1.49 |
| 2019-2024 | 1,033 | 589 | 33% | +0.046 | +0.043 | +0.034 | 2.38 |
| 2023-2024 only (the two years the family-B walk-forward selector picked this exact variant from earlier years alone) | 336 | 208 | 31% | +0.038 | +0.035 | +0.030 | 1.37 |

What to expect, honestly: about 175 trades a year across the three tickers; 88% are stopped at VWAP (median trade
-0.08%); the profit is a few long runs. In 2019-2024 the ten best sessions hold 79% of the net profit and the rest
average +0.009% per trade. SPY (+0.065%) and QQQ (+0.077%) carry it; IWM is flat (-0.011%, positive in 2 of 6 test
years). Positive in 9 of 10 development years (2020 negative).

## Runner-up 1: R2_mom1200_hold ("noon read, hold to the close")

Same `z` computed at 12:00 ET (move from prior close to the 12:00 price, sigma over the previous 20 sessions).
If `|z| > 1.0` enter in that direction at the 12:00 bar open. No stop. Exit at the 15:59 close.
Dev 2019-2024: 1,388 trades, win 55%, net +0.043%, z 1.33 (2015-2018: +0.075%, z 2.15). Positive in all three tickers.

## Runner-up 2: R3_failedgap_fade ("gap outside yesterday's range that fails by 10:00")

Open above the prior-day high and, at 10:00, price back between the prior close and the prior high: short at the
10:00 bar open. Open below the prior-day low and back between the prior low and the prior close: long. Stop: a
1-minute close beyond the 09:30-10:00 extreme (exit next bar open). Otherwise exit at the 15:59 close.
Dev 2019-2024: 234 trades (about 39 a year), win 41%, net +0.083%, z 1.30 (2015-2018: +0.048%, z 0.78). Small sample.

## The read that did hold up (not a trade; no cost, no stop)

When the move from the prior close exceeds 1 sigma at 10:00, the close finishes beyond the 10:00 price in the same
direction **56.3%** of the time over 2015-2024 (2,235 ticker-days, z 4.3 against 50%; 54.5% in 2015-2018, 57.5% in
2019-2024; SPY 58%, QQQ 59%, IWM 55% in 2019-2024). Inside +/-0.5 sigma it is 48.7%. The same holds at 10:30
(55.9%), 11:00 (56.0%) and 12:00 (55.7%), and fades by 14:00 (53.1%).

## How to run

`python3 run_frozen.py <bars_dir> <maps_file_dir> <start> <end> <out.csv>` (the maps directory is accepted and not
read; 7 months of bars before `<start>` are read as warm-up). Output: one row per trade with rule, ticker, date,
entry time ET, side, entry, stop, exit time, exit price, R, ATR units, percent, plus net-of-cost columns.
Tested on 2023-01-01 to 2024-12-31 (`frozen_2023_2024.csv`, 873 trades; `parity.py` matches the exploration
trades one for one, max difference 6e-6 percent).
