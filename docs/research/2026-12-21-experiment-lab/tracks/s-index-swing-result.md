# RESULT: s-index-swing (round four). Multi-day holds on SPY, QQQ, IWM

Started 2026-12-24 23:48 ET. Development data only (`r4/dev/daily.parquet`, to 2024-12-31); the holdout folder was
never opened. Every number below comes from a saved script in this folder (`research.py`, `wf.py`, `detail.py`,
`checks.py`, `run_frozen.py`; logs alongside).

## Answer

**No multi-day rule reaches the bar on development data.** Honest walk-forward selection over all 112 first-pass
variants gives nothing out of sample (timing alpha +0.4% a year, z 0.10, positive in 3 of 6 years). One family is
consistently on the right side: **buying after a wide day that closes on its low** (the opposite of the "trend day
continues" idea). It is frozen as the best candidate. It falls short on two counts: against buy-and-hold with the
same time in market its z is 1.8, not 2, and most of it comes from QQQ.

## Method

- Signal uses bars through the close of day t; entry at the open of t+1; returns open to open. VIX closes are
  known at 16:15 ET, before the next open.
- Costs: 5 basis points per round trip as the headline (the round's floor for liquid large caps; conservative for
  index ETFs), 2 basis points as a sensitivity.
- Each rule is a daily position (1 long, 0 flat). **Timing alpha** = rule return minus (rule's average time in
  market) x buy-and-hold return. This is the test of "does it pick better days", not "does it reduce exposure".
  z-scores are clustered by week, with the three tickers averaged per day first.
- Walk-forward: for each test year 2019 to 2024, pick the variant with the best timing-alpha z on 2016-05 to the
  prior year-end, apply it unchanged. Indicator warm-up before 2016-05 uses daily bars built from the round-three
  development minute bars (2015-01 to 2016-04; they match the raw daily basis within 0.1% in the overlap month).
- Variants tried: 192 (112 first pass: 18 trend, 20 volatility, 52 mean reversion, 18 trend-day, 4 combinations;
  2 overnight/intraday legs; 74 more cells of the weak-close grid; 4 mirror cells).

## What each idea in the brief gave (test years 2019 to 2024, three tickers pooled, net of 5 basis points)

Buy-and-hold, open to open, pooled: +17.0% a year, volatility 21.1%, Sharpe 0.81, worst drawdown -33%.

| Idea | Time in market | Return / yr | Sharpe | Worst drawdown | Timing alpha / yr (z) | Read |
|---|---|---|---|---|---|---|
| Long above 200-day average | 72% | 10.9% | 0.80 | -18% | -1.7% (-0.42) | Same Sharpe, smaller drawdown, lower return: exposure reduction only |
| Long above 50-day average | 68% | 8.6% | 0.63 | -20% | -3.2% (-0.78) | Worse than holding |
| 252-day momentum positive | 71% | 11.3% | 0.80 | -19% | -1.2% (-0.34) | Exposure reduction only |
| 50-day above 200-day | 72% | 9.6% | 0.61 | -32% | -2.9% (-0.78) | Worse |
| VIX below VIX3M | 94% | 13.9% | 0.77 | -37% | -2.0% (-0.49) | Worse on every measure |
| VIX below its 20-day average | 59% | 12.2% | 0.89 | -23% | +2.1% (+0.49) | Not distinguishable from chance; about 19 round trips a year per ticker |
| VIX below 25 | 79% | 10.7% | 0.75 | -27% | -2.8% (-0.57) | Worse |
| RSI(2) below 10, hold 5 | 28% | 3.1% | 0.24 | -33% | -1.6% (-0.40) | Nothing |
| RSI(2) below 10, exit above 5-day average | 16% | 4.3% | 0.38 | -24% | +1.5% (+0.44) | Nothing |
| Two lower closes, hold 5 | 60% | 19.0% | 1.13 | -28% | +8.8% (+2.46) | Best in the test years, but negative in 2016-18 and isolated in its grid (runner-up 1) |
| **Wide day closing on its low, hold 3** | 18% | 9.3% | 0.89 | -20% | +6.3% (+1.81) | Frozen candidate |
| Wide day closing on its HIGH, hold 3 | 22% | -1.5% | -0.15 | -32% | -5.3% (-1.45) | Continuation after an up trend day does not exist; it leans the other way |

Walk-forward selection, out of sample 2019 to 2024 (timing alpha per year, z, years positive):
all 112: +0.4%, z 0.10, 3/6 · trend: -4.4%, z -0.91, 1/6 · volatility: -1.4%, z -0.25, 2/6 · mean reversion:
+1.7%, z 0.81, 3/6 · trend-day family: +6.2%, z 1.77, 6/6 · combinations: -3.2%, z -0.91, 2/6.
Rank correlation between a variant's z in 2016-18 and in 2019-24: 0.04. Past ranking did not predict later ranking.

**Overnight versus intraday** (unconditional, 2019 to 2024, gross basis points per day):

| | Overnight (close to open) | Intraday (open to close) | Overnight minus intraday, z | Overnight net of 5 bp, per year | Overnight net of 2 bp, per year |
|---|---|---|---|---|---|
| SPY | +3.5 (z 1.7) | +2.9 | 0.20 | -3.9% (Sharpe -0.29) | +3.7% (Sharpe 0.28; hold 0.81) |
| QQQ | +4.6 (z 2.2) | +4.4 | 0.07 | -0.9% (Sharpe -0.06) | +6.7% (Sharpe 0.44; hold 0.94) |
| IWM | +7.3 (z 2.8) | -2.7 | 2.83 | +5.8% (Sharpe 0.35; hold 0.45) | +13.4% (Sharpe 0.81, z 2.04, 5 of 6 years) |

On SPY and QQQ the two halves of the day earn about the same per unit of risk in the test years: no tradeable split.
On IWM all of the return came overnight and the intraday leg lost money, in both 2016-18 and 2019-24. It survives
only if a round trip costs under about 3 basis points (break-even is the gross figure, 7.3). Raw prices include
the ex-dividend drop, which understates the overnight leg slightly.

## The frozen candidate in detail (wide day closing on its low, hold 3)

Exact rule in `FROZEN.md`. From `run_frozen.py` on `r4/dev`, 2019-01-01 to 2024-12-31, net of 5 basis points:

- 232 closed trades, 136 entry dates, 117 entry weeks; about 13 trades per ticker per year.
- Mean per trade +0.72% net (+0.77% gross), SE 0.30%, week-clustered z 2.44; 65% winners; average hold 3.5 sessions.
  At 2 basis points: +0.75%, z 2.54. Cost is immaterial at this trade frequency.
- The ordinary same-length drift is +0.14% to +0.28%. Against random entry dates (same count per year, same dates
  across tickers, 3,000 draws): random +0.18%, observed +0.77%, z 2.58, p 0.004. Against exposure-matched
  buy-and-hold: +6.3% a year, z 1.81 (5 of 6 years positive; 2020 -1.4%).
- By year (mean net per trade, trades): 2019 +1.20% (24), 2020 +0.33% (35), 2021 +0.97% (34), 2022 +0.02% (48),
  2023 +0.97% (51), 2024 +1.09% (40).
- By ticker: QQQ +1.18% (84 trades, z 4.16), SPY +0.38% (75, z 1.12), IWM +0.55% (73, z 1.16). Without QQQ: +0.46%,
  z 1.23. **Carried by QQQ.**
- As a stand-alone position: SPY Sharpe 0.45 against 0.87 for holding; QQQ 1.40 against 0.99; IWM 0.48 against 0.46.
  It does not beat simply holding SPY.
- 2016-06 to 2018 (before the test years): 78 trades, +0.42%, z 1.46; timing alpha z 0.92. Same sign, weaker.
- 2023-01-01 to 2024-12-31 (the required proof run, `frozen_2023_2024.csv`): 91 trades, +1.02% net, z 3.38.
- Concentration: the five best weeks hold 57 of the 168 percentage points summed over all trades; without them the
  mean is still +0.51%. 67.5% of entry weeks are positive. **The risk is on the other side:** the rule buys into
  crashes with no stop. The week of 2020-03-09 cost 43.5 points across the three tickers (IWM -23.6%, SPY -17.1% on
  one trade each). Worst drawdowns while in the market only 17 to 19% of the time: SPY -24%, QQQ -15%, IWM -31%.
  Without 2020 the z is 3.37.
- Sensitivity (80-cell grid, test-years timing-alpha z): a plateau at close location 0.10 to 0.15, range multiple
  0.75 to 1.0, hold 3 to 5 (z 1.6 to 2.9); it fades to zero or negative when the range filter is tightened to 1.5
  (few events, dominated by March 2020). 48 of 80 cells positive, 5 at z 2 or more, median 0.17. Walk-forward over
  the whole grid: +6.8% a year, z 1.72, 5 of 6 years. So the effect is "weak close", not "extreme trend day".
- Where the return arrives after a signal: the first overnight, which the rule misses by waiting for the open, was
  worth +10 to +19 basis points; the three held sessions add the rest (QQQ +37, +41, +32 basis points per session).
  The result does not depend on getting the closing print.

## Against the bar

| Requirement | Result |
|---|---|
| Net mean positive, z of 2 or more in walk-forward test years | Per-trade z 2.44, but that includes ordinary market drift. Versus exposure-matched holding z 1.81 (fixed rule), 1.77 and 1.72 (walk-forward). **Not met on the fair test.** |
| Positive in a clear majority of years | Met (6 of 6 per trade; 5 of 6 versus holding) |
| Not carried by a handful of dates or one ticker | Dates: met. Ticker: **not met** (QQQ carries it) |
| Variants counted | 192; the family was chosen after seeing five families, one of which had to look best |

## Hazards and how each was handled

- Survivorship: not applicable to three index ETFs present throughout; no ticker selection.
- Splits: none on SPY, QQQ or IWM in development (checked); `adj_*` columns used anyway; the runner drops any trade
  whose window contains a low-confidence split or suspect gap.
- Dividends: not adjusted. Long returns and buy-and-hold are both understated by about the yield (roughly 1.3% a
  year SPY and IWM, 0.6% QQQ). Comparisons at equal exposure are unaffected to first order.
- Cash yield while flat is ignored (zero). This slightly understates every long-or-flat rule in 2023-24.
- Timestamps: daily bars only. Minute bars were used solely to build 2015-16 warm-up bars (true UTC, converted to
  Eastern, regular session).
- Look-ahead: signal at the close, entry at the next open; no outcome column used.
- Clustering: tickers averaged per day, then clustered by week.
- Only 6 test years and one regime mix (2020 crash, 2022 bear, three strong years). 2016-18 is the only earlier
  check and has 78 trades.

## Product meaning (daily posture line)

- A posture line built on trend or volatility state has no measured edge. "Above the 200-day average" can be shown
  as a **risk** label, not as a return call. Below it, 2019-24 volatility was about double (SPY 29% against 14%
  annualised, QQQ 33% against 20%, IWM 31% against 21%) while the average daily return was not lower (SPY +10.9
  basis points a day below against +5.2 above; IWM +7.5 against +2.6; QQQ +7.4 against +9.6). A long-above-only
  stance had a -18% worst drawdown against -33% for holding, at the same Sharpe (`checks2.py`).
- The one line with a measured lean: **"Rebound window: yesterday was a wide day that closed on its low. In
  2019-24 the next three sessions averaged +0.77% against +0.2% normally; 65% positive; strongest on QQQ; it failed
  badly in March 2020."** It is on about 18% of days.
- Its mirror is worth stating too: after a wide day that closes on its high, the next sessions were below average,
  so the brief should not present a strong close as a reason to expect follow-through.
- None of this should ship as a signal before the holdout result.

## Files

`FROZEN.md`, `run_frozen.py`, `frozen_2023_2024.csv` (+ `.summary.json`, `.log`), `frozen_2019_2024.csv`,
`frozen_2019_2024_2bp.csv`, `frozen_2016_2018.csv`, `research.py` / `research.log` (112 variants, overnight split),
`wf.py` / `wf.log` (walk-forward), `detail.py` / `detail.log` (grid, trades, concentration), `checks.py` /
`checks.log` (placebo, return decomposition, grid walk-forward), `checks2.py` / `checks2.log` (above and below the
200-day average), `load.py` and `warm.py` (extracts), `out_*.csv`, `sim_layout/` (test of the holdout
folder layout built from development rows).
