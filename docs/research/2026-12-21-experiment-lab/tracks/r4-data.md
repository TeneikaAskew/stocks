# Round four data (`$LAB/r4`), built 2026-12-24 by the r4-data track

Source: production Cloud SQL `trading` (read-only, through `scripts/db_query_cr.sh`; the server-side
`gcloud sql export` was refused with 403 for this identity, so everything came through batched read-only queries).
Build scripts and raw query results: `$LAB/r4/raw/` (`build_daily.py`, `build_daily2.py`, `build_catalysts.py`,
`select_sessions.py`, `sql/`, `q/`). **Discovery tracks read only `$LAB/r4/dev/`.** `$LAB/r4/holdout/` is the
examiner's. Nothing in `raw/` is split by date: do not read it for research.

Split rule: `dev/` = rows dated on or before 2024-12-31; `holdout/` = 2025-01-01 onward. The key date per file is
given below.

## Read these five things first

1. **Daily open/high/low/close/volume are RAW (not split-adjusted, not dividend-adjusted).** Checked on known
   splits: NVDA 2024-06-07 close 1208.88 -> 2024-06-10 open 120.37; AAPL 2020-08-28 499.23 -> 2020-08-31 127.58;
   TSLA 2022-08-24 891.29 -> 2022-08-25 302.36; GOOG 2022-07-15 2255.34 -> 2022-07-18 113.44. The table's
   `adjusted_close` is NULL on 99.4% of rows (kept as `vendor_adjusted_close`; do not use it). I added split-adjusted
   columns (`adj_*`) from a detector described below. **For returns use `adj_close` / `adj_open`.** Dividends are
   NOT adjusted anywhere (a quarterly dividend is a small negative overnight move on the ex-date; unimportant for
   holds of days, a drag of about the yield for long holds).
2. **Pure survivorship.** 2,717 tickers; none ends before 2025 (75 end before 2026-12, the rest run to 2026-12-24).
   No delisted name is present in any year. Long-only results are biased upward.
3. **Earnings timing is only reliable where Yahoo confirms it.** `timing_source == 'yahoo'` (80% of rows from 2015):
   the larger gap falls on the session the timing implies 89% of the time. `timing_source == 'av_only'`: 61%, close
   to a coin flip. Use yahoo-confirmed rows, or enter no earlier than the open of the SECOND session after
   `reported_date` (safe under both timings).
4. **Minute bars for single stocks start 2024-01-02, cover catalyst sessions only, and are on a vendor-adjusted
   price basis (daily is raw).** Development therefore has ONE year (2024) of single-stock minute data; walk-forward test years 2019 to 2023 are impossible on minute bars. Multi-day work on daily bars has
   2016-05 to 2024-12.
5. **News and the earnings calendar are 2026 products.** `news_sentiment`: 3,737 rows before 2025 against 290,642
   after (278k in 2026). `earnings_calendar`: nothing before 2026-04. Neither supports discovery in `dev/`.

## Files

| File (under `dev/` and `holdout/`) | Key date | dev rows | holdout rows |
|---|---|---|---|
| `daily.parquet` | `date` | 4,663,516 (2,576 tickers, 1999-11-01..2024-12-31; 99.9% of rows from 2016-05-02) | 1,314,396 (2,717 tickers, 2025-01-02..2026-12-24) |
| `holdout/daily_warmup_2024.parquet` | `date` | n/a | 638,457 rows, calendar 2024 only, on the HOLDOUT price basis. For trailing windows at the start of 2025. It is development-period data placed in `holdout/` so no discovery track reads holdout rows by accident. |
| `earnings_history.parquet` | `reported_date` | 128,558 (2,010 tickers, 1996..2024) | 16,266 (2,095 tickers) |
| `earnings_reactions.parquet` | `reported_date` | 55,010 (1,967 tickers, 2000..2024) | 14,150 (2,088 tickers) |
| `earnings_calendar.parquet` | `earnings_date` | 0 (empty file) | 90,678 (2026-04-09..2026-12-30) |
| `news_sentiment.parquet` | publish time in Eastern | 3,737 (589 tickers) | 290,642 (7,180 tickers) |
| `splits_detected.csv`, `suspect_gaps.csv` | `date` | 518 / 2,916 | 135 / 966 |
| `minute_sessions.parquet`, `minute_bars.parquet` | session date | 7,846 sessions requested, 7,744 kept, 2,905,598 bars (2024 only) | 29,213 requested, 22,269 kept, 8,385,256 bars |

108 `earnings_history` rows have no timing at all (`timing_source == 'none'`, `reaction_date` NaT).

### `daily.parquet`

One row per ticker per session. Universe: 2,714 stocks and ETFs plus `^VIX`, `^VIX3M`, `^VVIX` (index levels;
no split logic applied; `^VIX3M`/`^VVIX` end 2026-05-22). Includes SPY, QQQ, IWM and the SPDR sector ETFs for
market-relative returns. Tickers per year: 1,773 (2016), 1,861, 1,964, 2,060, 2,193, 2,399, 2,451, 2,502,
2,569 (2024), 2,670 (2025), 2,716 (2026). Before 2016-05-02 only 2 to 6 tickers exist: start at 2016-05-02.

| Column | Meaning |
|---|---|
| `ticker`, `date` | `date` is the session date (datetime64, no time). |
| `open`, `high`, `low`, `close`, `volume` | RAW as traded on that date. Known only after that session's close (open: at the open). |
| `split_ratio` | New shares per old share taking effect at this session's open (10.0 for NVDA 2024-06-10; 0.1 for a 1-for-10 reverse split). 1.0 otherwise. Detected, not vendor-supplied. |
| `split_conf` | `high`, `low` or empty. See detector. |
| `adj_factor` | Divide a raw price by this to put it on the file's reference share basis. |
| `adj_open`, `adj_high`, `adj_low`, `adj_close`, `adj_volume` | Split-adjusted (price / `adj_factor`, volume x `adj_factor`). **In `dev/` the reference basis is the share count at 2024-12-31**, so no holdout split leaks into dev prices. In `holdout/` (and its warm-up file) the basis is the latest date. Returns are identical on either basis. |
| `suspect_gap` | True when the overnight move (prior raw close to this raw open) exceeds about 35% and was NOT accepted as a split. Could be a real collapse or spike, a spin-off, an unrecognised split, or a bad print. |
| `vendor_adjusted_close` | The table's `adjusted_close`; populated on 35,780 rows only. Ignore. |
| `data_source` | NULL (4.76M rows, origin not recorded), `av_daily_backfill`, `alphavantage_daily`, `alphavantage`, `yahoo` (`^VIX` only). |

**Split detector** (`raw/build_daily2.py`): r = prior close / open. A split is accepted when r is within 6% (log)
of a clean ratio N or 1/N (N in 2, 3, 4, 5, 6, 7, 8, 10, 12, 15, 20, 25, 30, 40, 50, 100), the day's dollar volume
is below 5x its trailing 20-day median (a real 50% collapse trades far more) and the prior bar is at most 10 days
back: `split_conf = 'high'` (505 events). For the ambiguous ratios 1.5, 2.5 and their inverses (a 3-for-2 split
looks like a 33% crash) the tolerance is 2% and dollar volume below 3x: `split_conf = 'low'` (148 events; this
class contains real 3-for-2 splits such as SNEX 2023-11-27, spin-offs such as XPO 2022-11-01, and some true
crashes such as MAC 2020-03-16). All four splits named in the brief plus AMZN, AVGO, CMG, WMT, SHOP, GE (reverse),
XLK/XLE 2025-12-05 are detected with the right ratio. Validation against the vendor's adjusted close was possible
on 45 tickers only (one split, matched). **Not checked against an authoritative corporate-actions feed.**

**How to get consistent returns:** close-to-close `adj_close.pct_change()` within ticker; overnight gap
`adj_open / adj_close.shift(1) - 1`; intraday `close / open - 1` (raw is fine inside one session). Then drop any
trade whose holding window contains a row with `suspect_gap` (unless it is the earnings reaction session you are
trading), and state whether you kept or dropped `split_conf == 'low'` dates (dropping the window is the safe choice).

Defects: 3 rows with a NULL price, 156 NULL volume, 28,547 zero-volume rows (25 inside a liquid universe of
trailing-20-day median dollar volume of at least $20M and price of at least 5); 64 of 2,576 tickers miss more than
5 sessions inside their own span (8,845 missing ticker-sessions in total, 2017 to 2024); no duplicate
(ticker, date); no high below low. Penny names (prices down to 0.0001) are in the file: screen them out.
Liquid universe size for orientation (prior close at least 5, trailing 20-day median dollar volume at least $20M,
both known the day before): 974 tickers (2016) rising to 1,608 (2024); at $100M: 476 to 858.

### `earnings_history.parquet` (AlphaVantage EARNINGS, loaded into the table from 2026-04-25)

| Column | Meaning and when it was known |
|---|---|
| `fiscal_date_ending` | Quarter end. |
| `reported_date` | Calendar date of the release (AlphaVantage). |
| `report_time` | AlphaVantage `reportTime`: `pre-market` or `post-market`. Unreliable alone (see point 3). |
| `yahoo_report_time` | Yahoo event time bucketed to `pre-market` / `post-market`. Present on 68,905 of 144,824 rows (about 80% from 2015). |
| `timing`, `timing_source`, `timing_conflict` | `timing` = Yahoo value if present, else AlphaVantage. `timing_source` = `yahoo`, `av_only`, `none`. `timing_conflict` = both present and different (1,459 rows; on those the Yahoo value matches the price reaction 75% of the time). |
| `reaction_date` | **First session at which the result could be traded**: `reported_date` itself for `pre-market` (known before that open), the next session for `post-market` (known at the next open, NOT at the `reported_date` close). NaT before 2016-05-02 (no trading calendar) and when timing is missing. Calendar = SPY's sessions. |
| `reaction_date_if_amc` | The session after `reported_date`, whatever the timing. Entering at the open AFTER this date is safe under both timings. |
| `reported_eps`, `estimated_eps`, `surprise`, `surprise_pct` | Known from the release (so tradable from `reaction_date`'s open). `estimated_eps` is the vendor's consensus as stored in 2026, not a point-in-time snapshot from before the release; a restated or late-revised estimate cannot be ruled out. `surprise_pct` is NULL on 15% of rows and explodes when the estimate is near zero (99th percentile of the absolute value is 950): winsorise or rank it. |
| `inserted_at` | Load time into the table (2026). Not a vintage. |

Coverage: 5,380 reports (1,388 tickers) in 2016 rising to 7,889 (2,003 tickers) in 2024. 98.9% of rows belong to
tickers present in `daily.parquet`.

### `earnings_reactions.parquet` (production's derived table; convenience only)

`reaction_basis` (`AMC` / `BMO`, production's resolved timing; agrees with `reaction_date` above on 99.8% of
rows), `reaction_date` (added here, same rule), EPS fields, and production's precomputed moves from RAW daily bars:
`d_minus_1_close`, `d_open`, `d_close`, `d_plus_1_open`, `d_plus_1_close`, `pre_report_gap_pct`, `post_gap_pct`,
`reaction_gap_pct`, `reaction_anchor_price`, `sustain_3d_pct`, `sustain_5d_pct`, `sustain_10d_pct`,
`pre_report_atr_pct`. **Every `*_pct` and `d_plus_*` field after the report is an outcome (look-ahead for a
decision at the reaction open) and is computed on unadjusted prices.** Recompute from `daily.parquet` rather than
trusting these; use them to cross-check. In `dev/` the outcome fields of the 80 rows reported after 2024-12-11 are blanked, because their 10-day windows reach into 2025.

### `earnings_calendar.parquet` (holdout only)

Forward calendar from four sources (`data_source`: alphavantage, yahoo, unusual_whales, earnings_whispers), dates
2026-04-09 to 2026-12-30: `earnings_date`, `earnings_time` (premarket / postmarket / intraday / unknown),
`eps_estimate`, `market_cap`, `sector`, `expected_move`, `av_earnings_date`, `fetched_at`. `fetched_at` is the LAST
refresh of the row and is often after the earnings date, so it does not prove the row was known beforehand.

### `news_sentiment.parquet` (AlphaVantage NEWS_SENTIMENT)

`published_ts` (true UTC, tz-aware; the article is known from this instant), `published_et` (Eastern),
`published_et_naive` (Eastern wall clock without tz; the split key), `sentiment_score` and `relevance_score`
(per ticker), `overall_sentiment_score`, `overall_sentiment_label` (article level), `topics` (joined with `+`),
`source`, `data_source`, `match_method`, `inserted_at` (when the row reached the table: from 2026-04-18; older
articles were back-filled, so the scores were computed by the vendor at an unknown time). Title, URL and summary
were left out. Rows per year: under 100 until 2019, 192 (2020), 283, 357, 834 (2023), 1,746 (2024), 12,344 (2025),
278,298 (2026). Usable as a holdout-era descriptive input only; no walk-forward is possible in `dev/`.

## Loading example

```python
import pandas as pd
D = '/tmp/claude-0/s/510220333166/scratchpad/lab/r4/dev'
px = pd.read_parquet(f'{D}/daily.parquet').query("date >= '2016-05-02'").sort_values(['ticker', 'date'])
g = px.groupby('ticker', sort=False)
px['ret_cc'] = g.adj_close.pct_change()                      # close to close, split-safe
px['gap'] = px.adj_open / g.adj_close.shift(1) - 1           # overnight gap, split-safe
px['dv20'] = (px.close * px.volume).groupby(px.ticker).transform(lambda s: s.shift(1).rolling(20).median())
eh = pd.read_parquet(f'{D}/earnings_history.parquet').query("timing_source == 'yahoo'")
ev = eh.merge(px, left_on=['ticker', 'reaction_date'], right_on=['ticker', 'date'])   # reaction session rows
ev = ev[(ev.dv20 >= 2e7) & (ev.close / (1 + ev.ret_cc) >= 5) & ~ev.suspect_gap]       # screen known the day before
```

## Minute bars (single stocks, catalyst sessions only)

Source: `market_data_intraday_other` (270M rows, 2,673 tickers, 1-minute). Profiled with loose index scans
(`raw/sql/intra_profile.sql`, `intra_months.sql`): the earliest bar of any ticker is 2024-01-02; 1,148 to 1,290
tickers have bars in each month from 2024-01 to 2026-03, 1,465 to 1,489 in 2026-04/05, then patchy (282 in 2026-06,
1,279 in 07, 1,182 in 08, 268 in 09, 443 in 10, 654 in 11, 242 in 12).

**What was exported** (`raw/select_sessions.py`): every ticker-session from 2024-01-02 on where
(a) the ticker has minute bars in that month, (b) prior raw close is at least 5 and trailing 20-day median dollar
volume (to the prior day) is at least $20M, and (c) the session is an earnings reaction session
(`earnings_history.reaction_date`; for rows without Yahoo timing also the session after `reported_date`, reason
`earnings_alt_session`) OR the split-corrected opening gap is at least 3% in absolute value (reason `gap3`).
37,059 sessions requested, all 62 batches completed.

| | dev (2024) | holdout (2025-01-02..2026-12-23) |
|---|---|---|
| `minute_sessions.parquet` rows (requested) | 7,846 | 29,213 |
| status `ok` (bars kept) | 7,744 (722 tickers) | 22,269 (1,096 tickers) |
| `minute_bars.parquet` rows | 2,905,598 | 8,385,256 |
| ok sessions per quarter | 1,661 / 1,514 / 2,388 / 2,181 | 2025: 3,116 / 5,107 / 2,234 / 3,453; 2026: 4,070 / 3,104 / 718 / 467 |

Kept sessions by reason, all years: 6,513 earnings reaction (dev: 2,306, of which 2,167 Yahoo-timed), 223 earnings
alternate session, 23,277 gap-only; 27,075 kept sessions have an absolute gap of at least 3%. Median 18 kept
sessions per ticker (10th percentile 1, 90th 62).

`minute_bars.parquet`: `ticker`, `date` (session), `minute` (0 = the 09:30 ET bar, 389 = 15:59), `ts_et`
(bar start, tz-aware America/New_York), `open`, `high`, `low`, `close`, `volume`. Regular session only. Missing
minutes are missing (no fill). Median 390 bars per session; 5th percentile 306; 135 half days.

`minute_sessions.parquet` (one row per requested session, including the dropped ones):

| Column | Meaning |
|---|---|
| `reason`, `gap3`, `gap_pct` | Why selected. `gap_pct` = raw open x `split_ratio` / prior raw close - 1, in percent: known at the open. |
| `prev_close`, `med_dv20` | Screen inputs, known the day before. |
| `timing_source` | Of the earnings row that made it a reaction session (NaN for gap-only). |
| `convention` | Timestamp verdict for that ticker-session: `true-UTC`, `ET-as-UTC`, `mixed`, `no-open-bars`, `no-rows`. |
| `v_true_0930`, `v_label_0930` | Volume in 09:30 to 10:00 read as a true instant, and read as a raw clock label: the classifier's inputs. |
| `status` | `ok` (bars kept), `mixed` (dropped), `no-open-bars`, `no-rows` (month had bars, this session none), `sparse` (fewer than 195 bars or first bar after 09:35; dropped), `convention-conflict` (none occurred). |
| `n_window_bars`, `n_rth_bars`, `first_minute`, `last_minute`, `m_open`, `m_close`, `m_volume`, `d_open`, `d_close`, `d_volume`, `px_ratio_vs_daily`, `close_ratio_vs_daily`, `vol_ratio_vs_daily` | Quality checks against the daily bar. **All except `m_open`, `d_open`, `px_ratio_vs_daily` are end-of-session facts: never use them in a decision.** |

**Timestamp convention.** Applied the rule of `gcp/queries/classify_intraday_ts_convention.sql` per
ticker-session, server-side (`raw/sql/min/*.sql`): ratio = label volume / true-instant volume; below 0.2 true UTC,
above 1.5 Eastern-stamped-as-UTC, otherwise mixed. Result over the 30,548 sessions that returned rows: 29,048
true-UTC kept, 965 ET-as-UTC kept (all between 2026-04-01 and 2026-09-25, read by their clock label), 254 mixed
dropped (252 in 2026), 11 no-open-bars, 270 sparse dropped. Every 2024 and 2025 session classified true-UTC.
`ts_et` and `minute` are already Eastern session time under the verdict. Independent check on the kept sessions:
the busiest half hour is the first or the last in 93.9% of sessions (first 50.3%, last 43.6%), and regular-session
minute volume is a median 0.89 of the daily bar's volume.

**Price basis: minute bars are vendor-ADJUSTED (splits and dividends, as of the fetch date); daily bars are RAW.**
Example NVDA 2024-05-23: minute open 101.97, daily open 1020.28 (`px_ratio_vs_daily` 0.0999). The first minute
open is within 0.5% of the daily open in 76% of kept sessions (63% in 2024, 92% in 2026); the rest are below it.
Minute volume is on the same adjusted basis. So: use minute bars for moves inside the session (returns, ranges in
percent, position of price relative to the session open). To compare with a daily level (prior close, prior high),
divide minute prices by `px_ratio_vs_daily` (uses that day's daily open, known at 09:30) or work in percent from
the open. A 0.5% tolerance on that ratio also covers opening-auction versus first-trade differences.

**Left out:** every non-catalyst session (there is no "ordinary day" minute baseline for single stocks: compare
against SPY/QQQ/IWM in `$LAB/bars`, or between catalyst groups), premarket and after-hours bars, tickers below the
$20M / price 5 screen, sessions before 2024, the 6,511 requested sessions with no bars (6,499 in 2026, the patchy
months), 5-minute and other intervals. Bad-print wicks were not cleaned (`lib/bar_prints.py` is the production
rule). 143 kept sessions carry `suspect_gap` and 2 are split days: filter on those columns.

```python
D = '/tmp/claude-0/s/510220333166/scratchpad/lab/r4/dev'
ms = pd.read_parquet(f'{D}/minute_sessions.parquet').query("status == 'ok' and not suspect_gap")
mb = pd.read_parquet(f'{D}/minute_bars.parquet').merge(ms[['ticker', 'date', 'gap_pct', 'reason']], on=['ticker', 'date'])
mb['ret_from_open'] = mb.close / mb.groupby(['ticker', 'date']).open.transform('first') - 1
```

## Split-detector spot check against AlphaVantage SPLITS (6 tickers, run 2026-12-24)

NVDA: both splits match. SNEX: 3 of the vendor's 4 three-for-two splits detected (`low`); the fourth (2026-03-23) is
flagged `suspect_gap`. ITUB: the 3-for-2 of 2018-11-28 matches; the vendor's 10% and 3% stock dividends are below
the 35% threshold and are NOT adjusted or flagged. XPO: the vendor's two spin-off factors (1.718, 1.683) are not
adjusted; both dates are flagged `suspect_gap`. MAC 2020-03-16 and MSGS 2020-04-20 are marked `low`-confidence
splits here but the vendor lists none (a crash and a spin-off): **two of six `low` events in the sample were not
splits**, so drop windows containing a `split_conf == 'low'` date instead of trusting the adjustment. Small stock
dividends and splits under 35% are invisible to the detector everywhere.
