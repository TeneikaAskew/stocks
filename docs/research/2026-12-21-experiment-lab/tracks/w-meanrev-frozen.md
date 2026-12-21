# w-meanrev: frozen rules (frozen 2026-12-21, development data 2017-2024 only; 2025-2026 never read)

Status in one line: **no mean-reversion rule reached the bar under walk-forward.** The rule below is the best
candidate, frozen as the brief requires so the holdout can judge it. Expect it to fail or be marginal.

Common definitions (all known at the time of the decision):

- ATR = the 09:25 map's `atr` (prior-session 14-day Wilder ATR).
- "Range-day open" = the 09:30 open is inside yesterday's regular-session high/low AND |open - yesterday's close| <= 0.30 ATR.
- "ATR regime" = percentile of today's ATR / yesterday's close against the prior 250 sessions (0 = calmest, 1 = wildest).
- Session VWAP = cumulative (H+L+C)/3 x volume from 09:30. Bars: 1-minute, bad-print wicks clipped (0.3 ATR rule).
- Entry fills at the open of the minute after the signal bar closes. Stop wins a bar that touches both. Time exit at that minute's close.
- Cost: 1 cent per share round trip.

## PRIMARY: `MR_A_openfade15_hiATR` (fade the first 15 minutes on a quiet open in a lively market)

1. Only on a range-day open, and only when the ATR regime is >= 0.50.
2. At 09:45 (close of the 09:44 bar) measure the drive = close - 09:30 open. Act only if |drive| >= 0.15 ATR.
3. Trade AGAINST the drive at the 09:45 open: drive up -> short, drive down -> long.
4. Stop: the session extreme so far in the drive's direction plus 0.10 ATR beyond it (median risk 0.14 ATR).
5. Target: the 09:30 open (full retrace). Skip if the entry is within 0.02 ATR of the stop or the target.
6. Time limit: 90 minutes (exit at the 11:15 bar's close). One trade per ticker per day.

Development result (run_frozen.py, 2019-2024, three tickers): 309 trades / 226 sessions, about 52 a year; target first 43.4%
vs no-edge 38.2% vs mirror trade 31.7%; +0.030 ATR gross, +0.028 ATR net (z 2.04, session-clustered), +0.16 R net; 5 of 6 years
positive. BUT: 2017-2018 were negative (-0.015 ATR net, 107 trades); the walk-forward that had to CHOOSE this cell year by year
earned only +0.011 ATR net (z 0.86, 4 of 6 years); SPY carries it (SPY +0.078, QQQ +0.016, IWM +0.014 ATR net); 2020 alone is
5.2 of the 8.6 ATR total and the best five sessions are 4.7 of 8.6. It does not meet the bar.

## RUNNER-UP 1: `MR_B_vwap3sig_hiATR70` (fade a 3-sigma stretch from VWAP, only in a wild market)

1. Only when the ATR regime is >= 0.70.
2. On each 5-minute close from 10:00 to 15:00: stretch = close - session VWAP; sigma = the average |close - VWAP| at that same
   minute over the prior 20 sessions. Signal when |stretch| >= 3.0 sigma.
3. Fade it at the next minute's open. Stop: session extreme so far on the stretched side + 0.10 ATR. Target: the VWAP value at
   the signal. Time limit 60 minutes. No overlapping trades, at most 3 per ticker per day.

Development 2019-2024: 619 trades / 158 sessions; +0.007 ATR net (z 0.64); IWM +0.026, QQQ +0.004, SPY -0.009. Not at the bar.

## RUNNER-UP 2: `MOM_C_drive30_follow` (NOT mean reversion: the mirror of the fade that loses most)

1. Only on a range-day open (any ATR regime).
2. At 10:00 (close of the 09:59 bar): drive = close - 09:30 open; act only if |drive| >= 0.25 ATR.
3. Trade WITH the drive at the 10:00 open. Stop distance = (session extreme so far on the drive side + 0.10 ATR) minus entry,
   placed on the other side of the entry (median 0.15 ATR). Target distance = |entry - 09:30 open| beyond the entry
   (the drive again). Time limit 90 minutes. One per ticker per day.

Development 2019-2024: 525 trades / 386 sessions (about 87 a year); +0.027 ATR gross, +0.025 net (z 2.06), +0.17 R net;
4 of 6 years positive (2020 and 2022 negative); IWM +0.026, QQQ +0.032, SPY +0.012. Exploratory: it was found by flipping
a losing fade, and the walk-forward over ALL mirror cells did not select it consistently (mirror WF OOS -0.008 ATR, z -0.94).

## How to run

`python3 run_frozen.py <bars_dir> <maps_file_dir> <start> <end> <out.csv>` (no fitting; reads about 15 months of warm-up bars
before `<start>`). Tested: `python3 run_frozen.py $LAB/bars_dev $LAB/maps_dev 2023-01-01 2024-12-31 frozen_2023_2024.csv`
reproduces the development trades exactly (67 / 128 / 195 trades for A / B / C).
