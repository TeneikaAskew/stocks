# s-momentum: result (round four, development data to 2024-12-31 only; holdout never opened)

Started 2026-12-24 23:48 ET. Folder: `/tmp/claude-0/s/510220333166/scratchpad/lab/s-momentum/`.

## Verdict

**The idea does not reach the bar on development data. The best candidate is frozen anyway.**

- Under honest walk-forward (each test year 2019 to 2024 uses the variant with the best net z on earlier years, from
  a pool of 34 long-short variants) the result is **net +38.2 bp per week, SE 24.1, z 1.58**, positive in 4 of 6
  years. Every yearly pick came from the short-term reversal family. The bar asks for z of at least 2.
- The frozen rule (`weekend_reversal`) scored as a fixed rule over the same years is net +37.9 bp per week, z 2.69,
  positive in 6 of 6 years and in both liquidity halves. Its two-session exit was chosen after looking at the
  full-sample decay curve, so that number is in-sample. The walk-forward first selects it for 2024 only, where it
  made +34.2 bp, z 1.48.
- It fails two parts of the bar outright: it is carried by a few weeks (drop the best 5 of 313 weeks: z 1.79; drop
  the best 10: z 0.98), and it does not survive double costs (z 1.18).
- Momentum, breakouts and trend filters show nothing after costs once the comparison is survivorship-safe.

## Universe, timing, costs

- Universe on each signal day, from data known that day: ticker has earnings history (drops ETFs), raw close at
  least $5, median 20-session dollar volume at least $20M, no suspect gap or low-confidence split in the look-back.
  About 700 to 800 eligible names per week after the earnings exclusion; 1,389 tickers traded 2017 to 2024.
- Returns from `adj_open` / `adj_close` (split-adjusted by the data track's detector; dividends not adjusted).
- Signals at a session close, entry at the next open. Weekly rules use the last session of the ISO week.
- Costs: 5 bp round trip per name when 20-day median dollar volume is at least $100M, 15 bp otherwise (mean charged
  10.6 bp; 44% of trades at 5 bp). Every name is charged a full round trip every week, both legs. Short borrow is
  not charged. No quote data exists here to check the 5 and 15.
- Errors: one long-short observation per week (holds do not overlap), so the weekly standard error is the
  week-clustered one. Event rules: clustered by entry week.

## What was tried (71 variants)

| Family | Variants | Best survivorship-safe result | Source |
|---|---|---|---|
| Weekly deciles, hold one week (reversal 1 and 5 day, vol-scaled, trend-filtered; momentum 20/60/120 skip 5, 12-1; 52-week-high proximity; momentum plus reversal), and 4-week holds for momentum | 17 | Reversal gross 38 to 62 bp per week (z 2.8 to 3.3), net 18 to 40 bp (z 1.3 to 1.9). Momentum 12-1, 4-week hold: net +30.9 bp, z 1.32. Momentum 20/60/120 and 52-week-high: net zero or negative | `logs/explore.log` |
| Reversal refinements (no earnings in the signal week, earnings only, 5% and 20% tails, 2-week hold) | 9 | No-earnings deciles: gross 55.3, net 33.8 bp, z 1.93. Names that just reported do not reverse (gross -19.7 bp) | `logs/rev_deep.log` |
| Breakout events: close above the prior 20-day or 252-day high with dollar volume at least 1.5x its 20-day mean, buy next open, hold 5/10/20 sessions, stop none / 2 / 3 ATR; mirror breakdown shorts | 36 | 20-day breakouts look good raw (+70 bp over 20 sessions, z 2.0) but are **-24 to -29 bp versus the equal-weight universe (z -1.9 to -2.9)**. 52-week breakouts: zero versus the universe (z -0.6 to +0.5). A 2-ATR stop cuts the win rate to 41 to 48% and does not raise the mean. Breakdown shorts lose | `logs/events.log` |
| Daily formation and short holds (1/2/3/5 sessions), week-end formation with 2 and 3 session holds | 8 | Daily formation, 2-session hold: gross 14.8, **net -6.5 bp** (z -0.9). Week-end formation, 2-session hold: gross 53.4, net 32.1 bp, z 2.77 | `logs/daily.log` |
| Volatility gate on the frozen rule | 1 | VIX at or above its 252-day median: net +74.9 bp, z 2.93 (133 weeks, 2019 to 2024); below: +10.7 bp, z 0.69 | `logs/vix_diag.log` |

Diagnostic cuts that are not counted as candidates: liquidity tiers, flag sensitivity, double costs, market regression.
The "keep-flag" lines in `logs/rev_deep.log` are inert (the universe mask already excluded those windows); the valid
flag sensitivity is the `incl. flagged windows` line of `analyze.py`.

## Frozen rule on development data (`logs/analyze_frozen_dev_2017_2024.log`)

Buy the worst 10% and short the best 10% of 5-session returns among liquid stocks with no earnings in the last 6
sessions, at the open after the week's last session; exit at the next session's close.

| | 2017 to 2024 | 2019 to 2024 (test years) | 2023 to 2024 (proof run) |
|---|---|---|---|
| Trades / weeks | 60,979 / 418 | 48,511 / 313 | 17,565 / 105 |
| Long-short gross, bp per week | 50.9 (z 4.58) | 59.2 (z 4.20) | 45.0 (z 3.02) |
| Long-short net | 29.5, SE 11.1, z 2.66 | 37.9, SE 14.1, z 2.69 | 23.9, SE 14.9, z 1.60 |
| Net including the flagged windows | 27.9, z 2.53 | 35.3, z 2.53 | 20.2, z 1.37 |
| Net at double costs | 8.1, z 0.73 | 16.7, z 1.18 | 2.7, z 0.18 |
| High-liquidity half, net | 35.0, z 2.58 | 46.1, z 2.66 | 35.8, z 1.83 |
| Low-liquidity half, net | 22.1, z 2.14 | 27.2, z 2.09 | 11.0, z 0.77 |
| Drop best 5 weeks / best 10 weeks | z 1.78 / 1.03 | z 1.79 / 0.98 | z 0.35 / -0.58 |
| Without 2020 | 22.3, z 2.28 | 29.6, z 2.35 | n/a |
| Weeks positive | 50.7% | 52.7% | 53.3% |

By year, net bp per week (share of weeks positive): 2017 -12 (44%), 2018 +20 (45%), 2019 +13 (60%), 2020 +80 (52%),
2021 +23 (44%), 2022 +64 (54%), 2023 +11 (48%), 2024 +36 (58%).

Concentration: the five best weeks are 2020-03-23 (+1,448 bp), 2022-06-27 (+1,009), 2020-11-09 (+948), 2020-04-06
(+946), 2021-02-01 (+787). The median week is +3.6 bp. Tickers: the top five (RUN, CHPT, COIN, BEKE, QUBT) are 9.9%
of summed net trade returns; without the top ticker z is 2.66. Trade returns clipped at plus or minus 20%: z 2.68.
The 28 trades beyond 50% are real events (VKTX, CLOV, GME, WAL, QUBT), checked in `logs/extremes.log`.

Odds per name (2019 to 2024): a long pick is net positive 50.7% of the time and beats the universe 50.2%; a short
pick is net positive 51.1% and beats the universe 53.8%. The edge is in the mean of a basket of about 80 names a
side, not in any one name.

Market exposure (`logs/beta_diag.log`): the basket has a beta of about 0.4 to SPY over its two sessions, and 0.7
after a down week. Market-neutral alpha 2019 to 2024 is +25.9 to +30.3 bp per week (z 2.1 to 2.3).

Two things that should lower confidence:

1. **It is a Monday effect.** The same ranking formed on any other weekday has no net edge. Net by entry weekday for
   the 2-session hold: Monday +41, Tuesday +2, Wednesday -22, Thursday -16, Friday -34 bp. Most of the gain comes on
   the second session (gross, entry open to first close +15 bp, to second close +47 bp), so it is not an opening-print
   artefact, but a one-weekday effect is the shape a false positive takes. The 43 weeks whose entry fell on a
   Tuesday after a holiday averaged -46 bp (z -1.76).
2. **It is a high-volatility effect.** Weeks with VIX below its one-year median earn about nothing after costs.

## Survivorship

The table holds only tickers alive in 2025, so no result here is free of it. What it does to each number:

- Long-only raw numbers are inflated. The loser basket earns +37.7 bp per two sessions raw (2019 to 2024), but the
  universe itself earns +18.4 bp in the same windows. Against the universe the long leg is +19.3 bp (z 2.14), against
  SPY +18.4 bp (z 1.45). Even the universe-relative figure is an upper bound: 5-day losers that later delisted are
  missing from the loser basket.
- The short leg (+18.7 bp versus the universe, z 2.39) does not get that help. Its missing names are mostly
  acquired companies, which would have hurt a short.
- The breakout study is the clearest case: +70 bp raw over 20 sessions turns into -29 bp against the same
  survivors-only universe.
- Momentum: the long leg looks good against the universe (12-1 winners +25.7 to +27.9 bp per week gross, z 1.9 to 2.2) and
  the short leg adds nothing. Dead losers are missing, so the short leg is understated and the long leg overstated;
  the long-short net is z 0.46 to 1.32.

## Other hazards

- Splits: split-adjusted columns used. Names with a suspect gap or low-confidence split inside the look-back are not
  ranked. Trades with a flag on the exit side are written to the file and marked; both versions are reported.
- Earnings timing: only `reported_date` is used, as an exclusion known before the entry open. No EPS field is used.
- No look-ahead: ranking inputs end at the signal close; cut-offs come from names eligible that day; entry is the
  next open. The ETF screen (ticker present in the earnings file) is a static instrument filter.
- Minute bars, news and the earnings calendar were not used.

## Files

- `/tmp/claude-0/s/510220333166/scratchpad/lab/s-momentum/FROZEN.md` (rule, parameters, runner-ups)
- `/tmp/claude-0/s/510220333166/scratchpad/lab/s-momentum/run_frozen.py` (frozen rule and both runner-ups)
- `/tmp/claude-0/s/510220333166/scratchpad/lab/s-momentum/analyze.py` (weekly statistics from a trade file)
- `/tmp/claude-0/s/510220333166/scratchpad/lab/s-momentum/trades_2023_2024.csv` (proof run, 17,574 trades)
- `/tmp/claude-0/s/510220333166/scratchpad/lab/s-momentum/trades_dev_2017_2024.csv` (all development trades)
- Layout check: `run_frozen.py` was also run on a holdout-style folder built from development rows (2024 as
  `daily.parquet`, 2023 as the warm-up file): 9,261 trades, 9,258 identical to the direct run; the 3 that differ are
  names whose late-December report fell outside the truncated earnings file.
- Research scripts: `build.py`, `core.py`, `explore.py`, `rev_deep.py`, `events.py`, `daily.py`, `wf.py`,
  `vix_diag.py`, `beta_diag.py`; their output is in `logs/`.
