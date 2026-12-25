# s-news: frozen rule (fixed 2026-12-24 23:58 ET on data to 2024-12-31; holdout never opened)

**Status: does NOT reach the bar on development data. Frozen anyway so the holdout can judge it.**

## The rule, in a trader's words (NEWS-SENT-5D)

Before the open, look at each liquid stock that has at least one stored news story published since yesterday's
close (16:00 ET) and no later than 09:25 ET today. Average the story-level *ticker* sentiment score for that stock
over every story that maps to today's open (stories since yesterday's 09:25 cutoff). If the average is Bullish
(0.35 or higher) buy the stock at today's open; if it is Somewhat-Bearish or worse (-0.15 or lower) short it at
today's open. Hedge each position with an equal-dollar opposite position in SPY. Hold through five more sessions
and close both legs at the close of the fifth session after the entry session. No stop, no target.

## Every parameter

| Parameter | Value | Where it came from |
|---|---|---|
| Story known at | `published_ts` (publish time). Cutoff 09:25 ET to trade that day's 09:30 open; later stories go to the next session | brief: publish time strictly |
| Fresh-story requirement | at least one story published at or after the previous session's 16:00 ET | best family in the walk-forward grid |
| Stale limit | story at most 5 calendar days old at the entry open | removes weekend/holiday pile-ups |
| Measure | mean of `sentiment_score` (per-ticker score) over the day's stories; duplicates on (ticker, publish time) dropped | grid |
| Long threshold | mean >= 0.35 (the vendor's "Bullish" cut) | vendor label; walk-forward top-decile cut was 0.33 to 0.42 |
| Short threshold | mean <= -0.15 (the vendor's "Somewhat-Bearish" cut) | vendor label; walk-forward bottom-decile cut was -0.14 to -0.25 |
| Entry | session open (daily `open`), 09:30 ET | |
| Exit | close of the 5th session after the entry session (entry open D, exit close D+5: six sessions in the market) | grid (0, 1, 3, 5 tried) |
| Hedge | equal-dollar opposite SPY, same open and close | market-relative by design |
| Universe (known the day before) | trailing 20-session median dollar volume >= $20M through D-1, prior raw close >= $5, ETFs and index tickers excluded (list in the script) | lab rule |
| Splits and bad prints | returns from `adj_open` / `adj_close`; trade dropped if any session from D to D+5 has `suspect_gap` or `split_conf == 'low'` | lab rule |
| Costs | 5 bp round trip if dv20 >= $200M, else 15 bp; plus 2 bp for the SPY leg | lab rule |
| Overlap | every qualifying ticker-day is a trade; a ticker can hold several overlapping positions (43 of 270 dev trades did) | as tested |

`run_frozen.py <data_dir> <start> <end> <out.csv>` applies exactly this (no fitting; reads `daily_warmup_2024.parquet`
when present for the trailing liquidity window).

## Runner-ups (same script, `--rule ru1` / `--rule ru2`)

1. **NEWS-SENT-5D-ANY** (`--rule ru1`): identical, without the fresh-story requirement (any story since the previous
   session's 09:25 cutoff). More trades (413 vs 270 in 2019-2024), slightly lower mean.
2. **NEWS-GAP-3D** (`--rule ru2`): the "in play" flag. Stock has a stored story for today's open AND opens 3% or more
   away from yesterday's close relative to SPY's gap: trade in the direction of the gap at the open, SPY-hedged,
   exit at the close of the 3rd session after entry. 107 dev trades.

## Development numbers for the frozen rule (from `eval_frozen.out`, week-clustered)

| | n | weeks | net mean | z | years positive |
|---|---|---|---|---|---|
| NEWS-SENT-5D, 2019-2024 | 270 | 130 | +69 bp | 1.67 | 5 of 6 |
| NEWS-SENT-5D-ANY, 2019-2024 | 413 | 166 | +57 bp | 1.79 | 5 of 6 |
| NEWS-GAP-3D, 2019-2024 | 107 | 46 | +85 bp | 1.20 | 6 of 6 (1 to 9 trades a year before 2023) |

What the holdout should show for this to count: net mean positive with week-clustered z >= 2, both legs
contributing or at least the long leg beating the all-story-day baseline, positive in the liquid half
(dv20 >= about $800M), and not dependent on its best 5 weeks.

## Proof it runs, and notes for the examiner

- `python3 run_frozen.py /tmp/claude-0/s/510220333166/scratchpad/lab/r4/dev 2023-01-01 2024-12-31 trades_2023_2024.csv`
  writes 128 trades (77 entry dates, 45 tickers), mean gross +0.838%, net +0.756%; week-clustered z 1.11
  (`eval_frozen_2023_2024.out`). 2019-2024: 270 trades, net +0.694%, z 1.67 (`eval_frozen.out`).
- Layout test: with development rows rearranged like the holdout folder (a `daily.parquet` starting on 1 January
  plus a prior-year `daily_warmup_2024.parquet`), the script reproduces 76 of the 77 trades of 2024 with identical
  returns. The missing one is a story published before the news file's first date: on the holdout folder the first
  session (2025-01-02) can miss a trade whose only story was published on 2024-12-31 after the close.
- A trade needs its full window in the data, so entries in the last five sessions of the file are not written.
- The holdout feed is a different regime (12,344 stories in 2025, 278,298 in 2026, 7,180 tickers against 589 here).
  Expect thousands of trades in 2026 and many per day; cluster by week, and read 2025 and 2026 separately.
- `--asof-inserted` (not part of the rule) re-times live-feed stories to the later of publish and insert time. It
  changes nothing in development (no live rows; output byte-identical). If the holdout result disappears with the
  switch on, the edge is not reachable by the product as it ingests news today.
