# s-pead: frozen rule (frozen 2026-12-25 00:00 ET, development data to 2024-12-31 only)

## The rule, in a trader's words

**Earnings follow-through, 10 sessions.** When a liquid stock opens its first session after an earnings report with a gap
of at least 4 of its own normal daily moves, trade in the direction of the gap from the NEXT session's open and hold to
the close of the tenth session after the reaction session, hedged with SPY.

| Parameter | Value |
|---|---|
| Event | A row of `earnings_history` with `timing_source == 'yahoo'`. Reaction session R = `reaction_date` (the report day if pre-market, the next session if post-market). |
| Universe (all known before R's open) | previous raw close >= $5; median dollar volume of the 20 sessions before R >= $20M (at least 15 of them present); the ticker traded the previous market session; R is not a `split_conf == 'low'` date. |
| Signal (known at R's open) | `z_gap` = (split-adjusted open of R / split-adjusted close of R-1 - 1) / (standard deviation of the 20 daily close-to-close returns ending R-1, at least 15 present). |
| Side | `z_gap >= +4`: LONG. `z_gap <= -4`: SHORT. Otherwise no trade. |
| Entry | Open of R+1 (09:30 ET). Equal dollars in the opposite SPY position at the same open. |
| Exit | Close of R+10 (16:00 ET): 10 sessions held counting the entry session. SPY leg closed at the same close. |
| Stop / target | None. |
| Dropped | Trades whose window R+1..R+10 has a missing session, a `suspect_gap` row or a `split_conf == 'low'` row (listed in `<out>.dropped.csv` with their unfiltered return). |
| Cost charged | Round trip 5 bp when the 20-session median dollar volume is >= $100M, else 15 bp, plus 1 bp for the SPY leg. Borrow fees on shorts are NOT charged. |
| Entry is deliberately late | The gap is known at R's open, so entering at R's close would be legal; R+1's open was used throughout and is what is frozen. |

No parameter is fitted inside the run window. `run_frozen.py` reads only trailing data for the two 20-session windows.

## Why this one

It is what the walk-forward procedure itself picks for the next year: the highest net z on all development trades in the
declared 420-variant grid (signal x threshold x condition x hold; `wf.py`, `grid_all.csv`). The same variant was the
out-of-sample pick for test years 2022 and 2024. It was not chosen by hand.

## Runner-ups (both in the grid; same universe, entry, exit and costs)

1. `runner1`: reaction-session return minus SPY >= +4% (long) or <= -4% (short) AND reaction-session volume >= 3x its
   20-session median. Uses the first session's close, so the next-open entry is required. Walk-forward pick for 2023.
2. `runner2`: open gap >= +5% (long) or <= -5% (short) AND reaction-session volume >= 3x its 20-session median.
   The plain-percent version of the frozen rule with a volume confirmation.

## How to run

```
python run_frozen.py <data_dir> <start> <end> <out.csv> [frozen|runner1|runner2]
python run_frozen.py /tmp/claude-0/s/510220333166/scratchpad/lab/r4/dev 2023-01-01 2024-12-31 trades_frozen_2023_2024.csv
```

`<data_dir>` needs `daily.parquet` and `earnings_history.parquet`; `daily_warmup_2024.parquet` is read as warm-up when it is
in the folder (the script never saw the holdout copy; it checks for the required columns and fails loudly if one is
missing). A trade counts when its entry date is in [start, end] and its 10-session window is complete in the data.
Output: one row per trade (rule, ticker, report date and timing, signal date, gap, z_gap, entry date/time/price, side,
stop (empty), exit date/time/price, stock-leg %, SPY-hedge %, gross %, cost bp, net %, R (empty: no stop)).
`gross_ret_pct` and `net_ret_pct` are the hedged pair (side x (stock - SPY)).

Proof run on 2023-01-01..2024-12-31 from dev (`log_frozen_2023_2024.txt`): 1,397 trades, 336 entry dates, net +60.8 bp per
trade, month-clustered SE 14.8, z 4.10; 2023 +55.9 bp (n 538), 2024 +63.9 bp (n 859).

## What the examiner should look at beyond the headline

- Long leg and short leg separately. In development the short leg carries most of it.
- Pre-market versus post-market reports (`report_timing` column). In 2019-2024 post-market reports carry almost all of it;
  before 2019 it was the other way round, so it was NOT made a condition.
- The `.dropped.csv` side file: one real crash (SYM, entry 2024-11-20, about -34% on the long) was removed by the
  suspect-gap filter in development.
