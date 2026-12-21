# w-daytype (round three): day type and direction as tradeable rules

Window: development only (`bars_dev`, 2015-01 to 2024-12; 2015-2018 are training-only years, test years 2019-2024).
No 2025-2026 bar or map was read. Costs: 1 cent per share round trip ("net"); half a basis point each way is shown
where it matters. z is clustered by session (all trades on one date are one cluster). Entries fill at the next
bar's open; stops are judged on 1-minute closes and exit at the next open; half days are skipped.
**301 variants were tried** (A 6, A2 4, B 120, B2 48, C 18, D 9, E 48, F 48). With that many, a single variant
needs z of about 3.6 to be significant after correction; none has it as a money rule.

## Verdict

1. **No rule reaches the bar.** Picking each year's rule from earlier years only (the mandated walk-forward), every
   family's stitched 2019-2024 record is flat: z between -1.2 and +0.9, net between -0.03% and +0.04% per trade.
2. **One thing is real and repeatable: the direction read.** When the move from the prior close is more than
   1 sigma at 10:00, the close finishes beyond the 10:00 price in the same direction 56.3% of the time
   (2,235 ticker-days, z 4.3; 54.5% in 2015-2018, 57.5% in 2019-2024; all three tickers). Inside +/-0.5 sigma it is
   48.7%. This is a hit rate, not a money rule: the average continuation is only about +0.05% and reversal days
   lose as much as trend days make.
3. **Best candidate, frozen anyway:** R1, the 10:00 read traded with a VWAP stop. On its own 2019-2024 record it is
   +0.043% net per trade, z 2.38, positive in 5 of 6 years, SPY and QQQ. It is **not** a clean pass: it was chosen
   among 301 variants with those years visible, the ten best sessions hold 79% of its profit, and IWM is flat.
   The holdout decides.

## Walk-forward selection, per family (test years 2019-2024, pick = best training z on all earlier years)

Script `explore.py` (families A to F), `explore2.py` (B2). Table `wf_family.csv`, `wf_B2.csv`.

| family | idea | variants | trades | sessions | gross % | net % | net ATR | z | win | positive years | worst year (net %) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A | open outside prior range, still outside at 10:00 / 10:30: go with the gap | 6 | 1,384 | 709 | -0.017 | -0.021 | -0.011 | -0.64 | 48% | 2 of 6 | 2022 (-0.083) |
| A2 | open outside, back inside by the checkpoint: fade | 4 | 197 | 164 | +0.046 | +0.042 | +0.025 | 0.88 | 53% | 2 of 5 | 2021 (-0.045) |
| B | momentum at 10:00 / 10:30 / 11:00 / 12:00 / 14:00 beyond a sigma threshold | 120 | 1,215 | 676 | -0.028 | -0.032 | -0.010 | -1.23 | 38% | 3 of 6 | 2020 (-0.147) |
| B2 | same, first checkpoint that qualifies | 48 | 1,141 | 601 | +0.002 | -0.002 | +0.007 | -0.05 | 49% | 3 of 6 | 2020 (-0.138) |
| C | IWM or QQQ leads SPY at 10:00: laggard follows / leader continues / laggard fades | 18 | 426 | 426 | +0.028 | +0.024 | +0.015 | 0.47 | 50% | 2 of 6 | 2021 (-0.043) |
| D | gap direction x first-hour direction, drift from 10:30 | 9 | 1,357 | 726 | +0.006 | +0.002 | -0.011 | 0.06 | 50% | 4 of 6 | 2022 (-0.339) |
| E | last-hour continuation by day move and relative volume | 48 | 236 | 139 | +0.020 | +0.016 | +0.001 | 0.30 | 45% | 4 of 6 | 2019 (-0.055) |
| F | breadth: all three ETFs beyond the threshold, or not | 48 | 678 | 476 | +0.013 | +0.009 | +0.007 | 0.24 | 56% | 3 of 6 | 2022 (-0.109) |
| all 253 (A to F) | one pick per year across everything | 253 | 716 | 443 | -0.004 | -0.007 | -0.015 | -0.22 | 47% | 3 of 6 | 2019 (-0.054) |

In-sample against out-of-sample, family averages over variants (`variants_alldev.csv`):

| family | mean z 2015-2018 | mean z 2019-2024 | share of variants with positive net, 2015-2024 |
|---|---|---|---|
| A | 0.68 | -0.16 | 83% |
| A2 | 0.25 | 0.61 | 75% |
| B | 1.04 | 0.45 | 92% |
| B2 | 1.22 | 0.52 | 92% |
| C | 0.25 | 0.25 | 61% |
| D | -0.17 | 0.52 | 56% |
| E | 1.88 | -0.08 | 96% |
| F | 0.93 | 0.74 | 92% |

Reading: momentum from the prior close (B, B2, F) is weakly positive almost everywhere (9.3% of all variants have
z above 2 on ten years against 2.3% by chance), but no single cell is stable enough for a selector to hold on to.
Last-hour continuation (E) was strong in 2015-2018 (best cell z 3.1) and is gone in 2019-2024 (z 0.6), which matches
the registry's E-16 null.

## Hypothesis by hypothesis

**(1) Opening location and acceptance.** Acceptance (A) does not pay: the best cell is +0.019% over ten years,
z 0.7. The failed-gap fade held to the close (A2, 10:00) is positive in both halves (+0.048% z 0.78; +0.084% z 1.31)
but only about 36 trades a year, all the profit is on the short side (failed gap up), and the fade to the prior
close as a target is worse than holding. Frozen as runner-up 2.

**(2) Rest-of-day momentum from checkpoints.** All 24 cells "move from prior close, threshold 0.5 / 1.0 / 1.5,
10:00 to 12:00, VWAP stop or none" are positive over ten years (`plateau_B_pdc.csv`), z from 0.2 to 2.8. Measured
from the open instead of the prior close it is weaker (mean z over cells 0.3 to 1.0 against 1.2;
`B_by_ref_stop.csv`). A VWAP stop lowers the average a little but makes it steadier at 10:00 and 10:30 (mean z 2.1 and
1.5 against 1.3 and 1.0 with no stop) and hurts from 11:00 on (2019-2024 net goes to zero or negative;
`B_pdc_by_checkpoint_stop.csv`). A 0.5 ATR stop is no better than no stop. QQQ is strongest, SPY next, IWM about zero.

**(3) Cross-ETF leadership.** Unstable: the selector flips between IWM and QQQ as leader and between thresholds;
stitched z 0.47. "QQQ leads by 0.5 sigma, buy/sell QQQ" is z 2.2 on ten years but z 0.5 in 2015-2018. Not supported.

**(4) Gap x first hour.** "Gap and first hour agree, continue from 10:30" is positive in 9 of 10 years but small
(+0.029%, z 1.5, and z -0.2 in 2015-2018). Disagreement cells are zero. Not supported as a trade.

**(5) Last hour.** Decayed (see above). Not supported.

## The frozen candidate and runner-ups on development data

Script `detail.py`, `r_units.py`. Tables `frozen_summary_dev.csv`, `by_year_*.csv`, `by_ticker_*.csv`,
`frozen_R_units_2019_2024.csv`, `dev_trades_*.csv`.

| rule | window | trades | win | direction right at close | mirror right at close | gross % | net 1c % | net 0.5bp each way % | net ATR | z net | z at 0.5bp |
|---|---|---|---|---|---|---|---|---|---|---|---|
| R1 10:00 read, VWAP stop | 2015-2018 | 716 | 30% | 53.6% | 46.1% | +0.033 | +0.027 | +0.023 | +0.034 | 1.49 | 1.30 |
| R1 | 2019-2024 | 1,033 | 33% | 56.9% | 42.8% | +0.046 | +0.043 | +0.036 | +0.034 | 2.38 | 2.03 |
| R2 12:00 read, hold | 2015-2018 | 912 | 57% | 56.8% | 42.5% | +0.082 | +0.075 | +0.072 | +0.053 | 2.15 | 2.05 |
| R2 | 2019-2024 | 1,388 | 55% | 54.8% | 45.2% | +0.047 | +0.043 | +0.037 | -0.001 | 1.33 | 1.14 |
| R3 failed-gap fade | 2015-2018 | 130 | 37% | 48.5% | 50.8% | +0.054 | +0.048 | +0.044 | +0.038 | 0.78 | 0.72 |
| R3 | 2019-2024 | 234 | 41% | 55.6% | 44.4% | +0.088 | +0.084 | +0.078 | +0.052 | 1.31 | 1.22 |

R1 by year, net % per trade (n): 2015 +0.044 (170), 2016 +0.004 (188), 2017 +0.023 (160), 2018 +0.037 (198),
2019 +0.038 (175), 2020 -0.034 (144), 2021 +0.110 (174), 2022 +0.056 (204), 2023 +0.000 (177), 2024 +0.074 (159).
Worst year 2020. R1 by ticker, 2019-2024 net %: SPY +0.065 (5 of 6 years positive), QQQ +0.077 (5 of 6),
IWM -0.011 (2 of 6).

R1 in R (own stop = distance to VWAP at entry, median 0.12 ATR): 88% of trades are stopped, median trade -0.59 R;
mean R is not meaningful because the VWAP distance is sometimes a few cents (mean R for trades with at least
0.05 ATR of risk: +0.30). Concentration, 2019-2024: the ten best sessions hold 79% of net profit; without them the
rest average +0.009% per trade. R2: 117% (negative without them). R3: 163%.

Why R1 does not pass even though its own 2019-2024 line reads z 2.38: (a) it is the top of 301 variants ranked on
data that include those years; (b) the walk-forward selector only arrived at this exact cell for 2023 and 2024,
where it made +0.000% and +0.074% (336 trades, z 1.37); (c) concentration; (d) one of three tickers is flat.
A breadth variant ("10:30, not all three ETFs agree, VWAP stop") scored a hair higher on ten years (z 2.94 against
2.80). I did not freeze it: the exclusion ran against the prior (I expected agreement to help), it adds a
condition, and the gap is noise.

## The day read, with measured odds (the product-usable finding)

Script `dayread.py`. Tables `day_read_hit.csv`, `day_read_hit_by_year.csv`, `day_read_odds.csv`.
"Continues" = the close finishes beyond the checkpoint price in the direction of the move from the prior close.

| checkpoint | move size | 2015-2018 continues (n, z) | 2019-2024 continues (n, z) | 2015-2024 |
|---|---|---|---|---|
| 10:00 | beyond 1 sigma | 54.5% (892, 1.9) | 57.5% (1,343, 4.0) | 56.3% (z 4.3) |
| 10:00 | inside 0.5 sigma | 48.2% (1,248) | 49.0% (1,840) | 48.7% |
| 10:30 | beyond 1 sigma | 54.3% (930, 1.9) | 57.0% (1,350, 3.7) | 55.9% (z 4.1) |
| 11:00 | beyond 1 sigma | 56.1% (895, 2.7) | 55.9% (1,326, 3.1) | 56.0% (z 4.1) |
| 12:00 | beyond 1 sigma | 57.1% (905, 3.2) | 54.8% (1,385, 2.6) | 55.7% (z 4.0) |
| 14:00 | beyond 1 sigma | 53.6% (908, 1.6) | 52.8% (1,359, 1.5) | 53.1% (z 2.1) |

10:00, beyond 1 sigma, 2019-2024 by ticker: SPY 58.2%, QQQ 59.4%, IWM 54.9%. By year (10:00): 62, 53, 47, 55, 56,
63, 60, 56, 54, 57 percent for 2015 to 2024: above 50% in 9 of 10 years (2017 below).
Mean continuation is small: +0.05% of price, so the read is worth a line and a bias, not a position by itself.

## Product meaning

- **Brief:** a 10:00 "day read" line per ticker: "SPY is +1.4 sigma from yesterday's close at 10:00; on such days
  the close finished above the 10:00 price 58% of the time (2019-2024), against 49% on quiet opens." Refresh at
  10:30, 11:00 and 12:00 with the odds in the table; say nothing after 14:00.
- **Monitor:** one time-stamped directional signal per ticker per day at 10:00 (R1) with a real stop (session VWAP).
  It must be shown as what it is: wins one time in three, most of the money in about two sessions a year. I would
  not ship it as a signal until the holdout confirms it.
- Not tested here: whether suppressing counter-read mean-reversion fires or brief cards helps. The read says the
  counter side is right 43% of the time at the close, which is a reason to test it, not a result.

## Checks

- `run_frozen.py` on 2023-01-01 to 2024-12-31: 873 trades (`frozen_2023_2024.csv`). `parity.py`: every trade matches
  the exploration frames (336 / 461 / 76 trades, largest difference 6e-6 percent).
- No look-ahead: the decision price is the close of the bar before the checkpoint, sigma uses earlier sessions
  only, ATR is the prior session's value, VWAP stop compares each bar's close with VWAP through that same bar.
- Not run: targets other than the prior close in A2, sigma windows other than 20 sessions, stops on touches
  instead of closes, and anything on 2025-2026.
