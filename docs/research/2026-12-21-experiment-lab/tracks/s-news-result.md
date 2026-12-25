# s-news: does the stored news sentiment say anything about the following sessions?

Track of round four. Development data only (`r4/dev`, to 2024-12-31); the holdout was never opened.
Started 2026-12-24 23:48 ET. Every number below comes from a saved script in this folder (named in brackets).

## Answer

**Not proven, and development data cannot prove it either way.** The news table is a 2026 product: development
holds 3,737 stories in 15 years against 290,642 in the holdout. On what there is, following the sentiment tails
for five sessions leans positive (+69 bp net per trade, week-clustered z 1.67, 5 of 6 years) but fails the bar: the
honest walk-forward that also chooses the variant scores z 0.47, the liquid half scores z 0.44, and the best five
weeks supply 84% of the profit. The "news plus gap" in-play flag has 107 trades and z 1.2. The best candidate is
frozen so the holdout, where the feed holds 78 times as many stories, can judge it. Until then the catalyst feed should stay
descriptive.

## 1. Coverage first [`explore1.py`, `build.py`, `deciles.py`]

| Year | stories | tickers | liquid-stock ticker-days with a story |
|---|---|---|---|
| 2016-2018 | 124 | 16 to 23 | 71 |
| 2019 | 67 | 29 | 47 |
| 2020 | 192 | 49 | 149 |
| 2021 | 283 | 52 | 229 |
| 2022 | 357 | 53 | 290 |
| 2023 | 834 | 250 | 538 |
| 2024 | 1,746 | 463 | 1,088 |

- 589 tickers, median one story each. Ten tickers hold 45% of ticker-days (MCK, TSM, NVDA, MRVL, INTC, QCOM, AAPL,
  AMD, MSFT, AMAT): this is a semiconductor-and-MCK sample, not a market sample.
- Median 4 story-days per date, so a daily cross-sectional decile sort is impossible; thresholds are pooled
  quantiles from earlier years instead.
- 90% of story-days carry exactly one story. "Abnormal count versus the trailing 20 days" is therefore almost the
  same thing as "a story exists", and the count itself is set by what the 2026 back-fill happened to request.
- Sentiment is skewed positive: 14% of ticker-days are below zero, 6% at or below -0.15. The short leg is thin.

## 2. Can the timing be trusted? Publish time yes, the selection no [`explore1.py`, `analyze1.py`]

- `published_ts` is not a fetch stamp: hours peak 07:00 to 11:00 ET, weekends hold 5% of stories, and only 6% sit
  on an exact hour. Every development row was inserted between 2026-04-28 and 2026-11-03, 497 to 5,956 days after
  it was published, so insert time and publish time are plainly different fields.
- Sentiment lines up with what already happened more than with what follows, as real publish times should: rank
  correlation with the prior day's market-relative return 0.065 and with the overnight gap 0.057, against 0.023
  (same session), 0.028, 0.024 and 0.041 (1, 3, 5 sessions) afterwards (n = 2,412; one standard error is about 0.02
  before clustering).
- What cannot be trusted is point-in-time availability: which stories exist was decided by back-fill requests in
  2026, and the scores were computed by the vendor at an unknown time. Not checked: whether a live row reaches the
  table soon enough to alert on. Development has no live rows; `run_frozen.py --asof-inserted` lets the examiner
  measure that on the holdout.

## 3. Sentiment long-short [`analyze1.py`, `walkfwd.py`, `decompose.py`, `inplay.py`]

Set-up: a story published by 09:25 ET trades that day's open, anything later the next open; return is stock minus
SPY from the entry open to the close 0, 1, 3 or 5 sessions later; liquid stocks only; costs 5 or 15 bp plus 2 bp
for the hedge; standard errors clustered by date (same session) or week (multi-day).

**By pooled decile, 2019-2024 (descriptive):** not monotone. Five-session market-relative return by sentiment
decile, lowest to highest: +22, +71, +18, +23, -1, -22, -33, +16, +53, +94 bp. Only the top decile stands out
(z 2.2), and every story-day already beats SPY by 24 bp over five sessions (z 1.4), which is survivorship plus a
semiconductor-heavy sample in 2023 and 2024.

**Walk-forward, 128 fixed variants** (4 measures x relevance filter x decile or quintile x 4 horizons x overnight-only
or not; thresholds from years before Y, scored on Y, 2019-2024):

| | result |
|---|---|
| variants with net mean above zero | 59% |
| variants with z >= 2 | 4 of 128, all one family: ticker sentiment, decile tails, 5-session hold, fresh overnight story |
| best two (relevance-weighted and plain mean) | z 2.62 and 2.59; the plain one: +110 bp net, 235 trades, 123 weeks, 5 of 6 years |
| the plain one, liquid half / less liquid half | z 1.44 / z 2.45 |
| the plain one without its best 5 weeks / best 10 weeks | +52 bp (z 1.33) / +7 bp (z 0.19) |
| the plain one, thresholds from all development instead of walking forward | +48 bp, z 1.29 |
| same-session (open to close) variants | all between -17 and +9 bp net: nothing |
| sentiment change versus the ticker's previous story-day | best z 1.18, never positive in more than 3 of 5 years: nothing |

**Walk-forward that also chooses the variant** (best prior net z among the 128 x 2 directions, at least 40 prior
trades): 475 trades, +13 bp net, z 0.47; years +167, +26, -44, -35, +2 bp (2020 to 2024; nothing eligible in 2019).
This is the honest number for "would a process run in real time have found it", and it is no edge. A z of 2.6 as
the best of 128 correlated variants is what chance produces.

**Frozen candidate** (vendor label cuts instead of fitted deciles, so nothing depends on this sample's score
distribution: long at 0.35 or higher, short at -0.15 or lower, fresh overnight story, 5-session hold)
[`run_frozen.py`, `eval_frozen.py`, `eval_frozen.out`]:

| 2019-2024 | n | weeks | mean | z |
|---|---|---|---|---|
| net | 270 | 130 | +69 bp | 1.67 |
| gross | 270 | 130 | +77 bp | 1.86 |
| long leg (stock minus SPY) | 176 | 105 | +93 bp | 1.74 |
| short leg (SPY minus stock) | 94 | 53 | +48 bp | 0.74 |
| liquid half (dv20 >= $841M) | 135 | 74 | +21 bp | 0.44 |
| less liquid half | 135 | 86 | +118 bp | 2.00 |
| without TSM (69 trades) | 201 | 98 | +69 bp | 1.34 |
| without the best 5 weeks | 246 | 125 | +13 bp | 0.33 |
| without the best 10 weeks | 231 | 120 | -34 bp | -1.01 |
| net with a beta-adjusted SPY hedge | 269 | 130 | +74 bp | 2.08 |
| net with a QQQ hedge | 270 | 130 | +67 bp | 1.74 |

By year, net: +46 (2019, 18 trades), +195 (2020, 25), -57 (2021, 41), +98 (2022, 58), +87 (2023, 51), +68 bp
(2024, 77). Win rate 55%, 45 trades a year. Longs and shorts both average a trailing beta near 1.45, so a
dollar-neutral SPY hedge leaves market exposure; hedging by beta does not remove the result (z 2.08), which says
it is not only beta. On the test the brief asked for (2023-2024) the script writes 128 trades, +76 bp net, z 1.11.

Against the bar: z >= 2 no (1.67); majority of years yes; not a handful of dates no (5 of 130 weeks give 84% of
the profit); both liquidity halves no (liquid half z 0.44). **Does not reach the bar.**

## 4. In-play flag: story plus opening gap [`inplay.py`, `inplay.csv`]

sign(gap) x market-relative return, 2019-2024, gap measured against SPY's gap:

| Flag | gap | hold | n | continuation, net | z |
|---|---|---|---|---|---|
| any story | >= 2% | same session | 195 | +7 bp | 0.27 |
| any story | >= 3% | same session | 107 | +17 bp | 0.56 |
| any story | >= 3% | 3 sessions | 107 | +85 bp | 1.20 |
| two or more stories, abnormal count | >= 2% | same session | 24 | +34 bp | 0.29 |
| two or more stories, abnormal count | >= 3% | 3 sessions | 17 | +170 bp | 0.82 |
| no stored story, same tickers (baseline, gross) | >= 3% | 3 sessions | 13,748 | -21 bp | -1.39 |
| no stored story, all liquid stocks (baseline, gross) | >= 3% | 5 sessions | 51,870 | -37 bp | -2.41 |

Gaps without a stored story lean to reversal; gaps with a story lean to continuation. The direction is the one a
catalyst story would predict, but 107 trades in 46 weeks (56 of them in 2024) cannot carry it, and "no stored
story" in a back-filled table does not mean "no news". The abnormal-count version has 17 to 43 trades: untestable.
Story count does not mark bigger moves either (mean absolute five-session move 369 bp with one story, 371 with
two, 406 with three or more).

## 5. Hazards, as handled

- **Survivorship:** total (no ticker ends before 2025). Everything is market-relative and long-short; the long leg
  alone is biased upward and is where most of the result sits. Universe screen uses only data to D-1 (20-session
  median dollar volume >= $20M, prior close >= $5); ETFs excluded by list.
- **Splits and dividends:** returns from the detector's `adj_*` prices; any trade whose window contains a
  `suspect_gap` or a low-confidence split date is dropped (6 of 2,412 story-days). Dividends are not adjusted: an
  ex-date inside a five-session hold costs a long about a quarter's yield and helps a short by the same.
- **Look-ahead:** publish time strictly, 09:25 cutoff, entry at the open; `eval_frozen.py` asserts no trade has a
  story after its cutoff. A first build mapped pre-2016 stories to the first available session; caught, fixed by
  the 5-day stale limit before any result above.
- **Timestamps:** daily bars only, no minute data, so the intraday convention issue does not arise.
- **Costs:** 5 bp (dv20 >= $200M, 249 of 270 frozen trades) or 15 bp, plus 2 bp for SPY. Net reported throughout.
- **Clustering:** by week for multi-day holds, by date for same-session; 43 of 270 frozen trades overlap an open
  trade in the same ticker and up to 11 positions are open at once.
- **Variants tried:** 172 (128 sentiment grid, each in two directions for the selecting walk-forward; 36 in-play;
  8 vendor-label), plus descriptive pooled tables of the same families.

## 6. What it means for the product

Keep the catalyst feed descriptive. Nothing here supports an alert that says "bullish news, expect follow-through":
same-session returns after a story are zero at every sentiment level, and the multi-day lean is unproven and absent
in the most liquid names. If the frozen rule passes the holdout the change would be small and specific: a
"fresh bullish / bearish story" tag on a stock's card as a multi-day swing context, not an intraday alert, and a
"gap with a story" versus "gap without a story" label on gap alerts. Two things need the holdout or production
data, not this sample: whether live stories arrive in the table soon enough to act on (`inserted_at` against
`published_ts`), and whether the result survives a broad universe instead of 60 mostly semiconductor names.

## Files (all under `/tmp/claude-0/s/510220333166/scratchpad/lab/s-news/`)

`FROZEN.md`, `run_frozen.py`, `RESULT.md`; analysis `build.py`, `common.py`, `explore1.py`, `analyze1.py`,
`walkfwd.py`, `decompose.py`, `inplay.py`, `deciles.py`, `eval_frozen.py`; outputs `*.out`, `wf_fixed.csv`,
`pooled_ls.csv`, `inplay.csv`, `vendor_label.csv`, `deciles.csv`, `select_alldev.csv`; trades
`trades_2023_2024.csv`, `trades_2019_2024.csv`, `trades_ru1_*.csv`, `trades_ru2_*.csv`.
