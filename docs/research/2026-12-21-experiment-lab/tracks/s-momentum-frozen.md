# s-momentum: frozen rule (frozen 2026-12-25 00:01 ET, development data to 2024-12-31 only)

Holdout (`r4/holdout/`) was never opened. Nothing below may be changed after the examiner runs it.

## The rule, in a trader's words: `weekend_reversal`

Every weekend, after the last session of the week has closed:

1. Take the liquid stock universe: a company (ticker appears in `earnings_history.parquet`, which drops ETFs), raw
   close on the signal day at least $5, median dollar volume over the last 20 sessions (signal day included) at
   least $20M, no suspect overnight gap and no low-confidence split in the last 10 sessions.
2. Remove every name that reported earnings in the last 6 sessions (signal day included; a Friday after-close report
   is known before Monday's open).
3. Rank what is left by the 5-session close-to-close return (split-adjusted).
4. At the next session's open (normally Monday 09:30 ET) buy the worst 10% and short the best 10%, equal weight
   per name. Skip the week if fewer than 100 names are eligible.
5. Close everything at the close of the session after that (normally Tuesday 16:00 ET). Two sessions held.
6. No stop, no target, no other filter.

It is a long-short basket rule. One row per name per week in the trade file; the unit that carries the statistics is
the week (mean of the long names plus mean of the short names).

## Every parameter

| Parameter | Value |
|---|---|
| Signal time | close of the last session of each ISO week |
| Ranking return | 5 sessions, `adj_close[t] / adj_close[t-5] - 1` |
| Tail size | 10% each side (cut-offs from the eligible names that day) |
| Earnings exclusion | `reported_date` within the last 6 sessions through the signal day |
| Price floor | raw close on the signal day at least 5 |
| Liquidity floor | median of `close x volume` over the last 20 sessions at least $20M |
| Data-defect screen | no `suspect_gap` and no `split_conf == 'low'` in the last 10 sessions |
| Minimum eligible names | 100 |
| Entry | open of the session after the signal day, both sides |
| Exit | close of the session after the entry session |
| Stop | none (R is not defined) |
| Cost charged (round trip, per name) | 5 bp when 20-day median dollar volume is at least $100M, 15 bp otherwise |
| Headline exclusion | rows with `flagged_window == True` (a suspect gap or low-confidence split on the exit day): 0.04% of trades. They stay in the file; the result with them included is reported too |

Not charged: short borrow, and any spread wider than the cost above. The winners being shorted include
hard-to-borrow names.

## How to run

```
python /tmp/claude-0/s/510220333166/scratchpad/lab/s-momentum/run_frozen.py <data_dir> <start> <end> <out.csv>
python /tmp/claude-0/s/510220333166/scratchpad/lab/s-momentum/analyze.py <out.csv> <first_year>
```

`run_frozen.py` reads `<data_dir>/daily.parquet` and `<data_dir>/earnings_history.parquet`, and
`<data_dir>/daily_warmup_2024.parquet` when it is there (the holdout folder ships it; rows before the first date of
`daily.parquet` are used as warm-up). Nothing is fitted inside the window. A trade is included when its entry is on
or after `<start>` and its exit is on or before `<end>`. Columns: rule, ticker, signal_date, entry_date, entry_time,
side, entry, stop (empty), exit_date, exit_time, exit, gross_ret_pct, net_ret_pct, R (empty), ret5_pct, dv20,
liq_half, cost_bp, univ_ret_pct (equal-weight eligible universe over the same window), spy_ret_pct, flagged_window.
Prices are on the file's split-adjusted basis.

In the holdout folder the earnings file starts 2025-01-01, so the earnings exclusion misses reports from the last
sessions of December 2024 for the first signal of 2025 (3 trades differed in the equivalent development test).

Proof run (development data): `trades_2023_2024.csv`, 17,574 trades on 105 entry dates, 2023-01-03 to 2024-12-30.

## What the examiner should score

The weekly long-short net series from `analyze.py` (line `L/S net (5/15bp rt)`): mean, standard error across weeks,
z. Development values for comparison: 2019 to 2024 net +37.9 bp per week, SE 14.1, z 2.69 (313 weeks); 2023 to 2024
net +23.9 bp, z 1.60 (105 weeks). Read `incl. flagged windows` as the stricter number: the 27 flagged trades in
development are almost all real news gaps against a short (VKTX 2024-02-26, CLOV 2021-06-07, GME 2024-05-13), not
data defects; with them 2019 to 2024 is +35.3 bp, z 2.53. Also read `drop top 5 weeks`, the two liquidity halves and
`L/S net, costs x2`: in development the result does not survive removing its ten best weeks or doubling the cost.

## Runner-ups (both implemented, `--rule <name>`)

1. `vix_gated`: the same trades, taken only in weeks where the VIX close on the signal day is at or above the median
   of its prior 252 closes (at least 120 needed). Development 2019 to 2024: net +74.9 bp per week, z 2.93, 133 weeks;
   below the median the base rule earns +10.7 bp, z 0.69. Found after the base rule, by one split, so it carries one
   more selection step than the base rule.
2. `week_hold`: the same list, exit at the open of the session after the next week's last session (about five
   sessions). Development 2019 to 2024: net +47.7 bp per week, z 1.98, 312 weeks.
