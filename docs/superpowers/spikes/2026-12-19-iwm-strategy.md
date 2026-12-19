# What should IWM's strategy be?

**Date:** 2026-12-19
**Kind:** SPIKE. Analysis only, on history. Nothing in production changes.
**Asked for by:** the owner: IWM may need a different strategy from SPY and QQQ.
**Rules frozen first:** `2026-12-19-iwm-strategy/prereg.md`, commit `394f78e20`.
**Full tables:** `2026-12-19-iwm-strategy/results/results.md`. `iwm.py` reads only committed ledgers.

IWM, 2017-05-15 to 2026-12-07. R is movement in stop distances; ATR per day is the same in chart
terms. No costs.

## Plain words

1. **What goes wrong on IWM is that its breakouts do not run.** IWM is stopped out as often as SPY
   and QQQ (37% against 38%). The difference is on the winning side: its winners average +1.13 R
   against +1.33, 13% of its trades get as far as 2 R against 17%, and more of them reach T1 and then
   come back to breakeven (17% against 13%). The CALL side is the weak one (-0.053 R per trade; PUTs
   +0.029). The premarket-breakout plan that pays on SPY and QQQ nets to zero on IWM.
2. **One family of entries holds on IWM in every period: the Strat setup at a brief level, entered on
   the break.** The strongest is the 5 minute 2-2 reversal at any brief level, managed with the
   ratchet: +0.084 R per trade (z 3.2), positive in all five blocks, +0.145 R per day on IWM against
   production's -0.005, and +0.020 ATR per day against -0.001. It beats production on IWM in R
   (z 3.3) and in ATR (z 2.9). All twelve cells that hold on IWM are this family.
3. **It is IWM's own.** The same entry makes +0.016 R per trade on SPY and +0.018 on QQQ. So the
   picture is two instruments that reward following the premarket breakout and one that rewards
   reversals at levels.
4. **It is a candidate, not a proven strategy, for four reasons.**
   - It does not clear the correction for having looked at 375 cells (z 3.2 against about 3.7).
   - Picked walking forward, without hindsight, the result is positive and not conclusive: +0.080 R
     per day on 2019 to 2026 (z 1.77), ahead of production on IWM in 4 of 8 years. The picker chose
     other members of the family in 2019, 2020 and 2022 and lost in 2019 to 2021.
   - It lives on rare large winners: 21% of its trades make money, the median trade is -0.09 R, and
     the 43 largest trades of 4,300 carry more than all of its profit.
   - 2021 and 2026 were losing years (-0.120 and -0.057 R per day), and the last 20 sessions
     (2026-11-19 to 12-17) are -7.2 R on 37 trades.
5. **No walk-forward rule met the frozen bar for "a strategy for IWM that could have been picked in
   time".** The honest state is: there is one specific, consistent lead for IWM, and history alone
   does not prove it.

## Part 1: how production's trades end

| Ending | IWM share | IWM average R | SPY and QQQ share | SPY and QQQ average R |
|---|---|---|---|---|
| Stopped at the first stop | 37% | -1.00 | 38% | -1.00 |
| Reached T1, then stopped at the moved stop | 17% | +0.13 | 13% | +0.13 |
| At the close, ahead | 34% | +1.13 | 37% | +1.34 |
| At the close, behind | 12% | -0.38 | 11% | -0.34 |

| | Trades | R per trade | Winners: share, average | Best excursion reached 1 R | reached 2 R | Stop in ATR | CALL R | PUT R |
|---|---|---|---|---|---|---|---|---|
| IWM | 1,208 | -0.009 | 36%, +1.13 | 36% | 13% | 0.44 | -0.053 | +0.029 |
| SPY and QQQ | 2,401 | +0.092 | 39%, +1.33 | 40% | 17% | 0.42 | +0.119 | +0.068 |

Entry time does not explain it: IWM is about zero before 10:00, from 10:00 to 10:30 and after 10:30.
Stop width does not either (0.44 against 0.42 ATR).

## Part 2: every entry, stop and exit already built, on IWM alone

465 cells (93 trade lists by five exits), 375 with at least 50 IWM trades in every block. 12 hold on
IWM (positive in all five blocks, z at least 1.96); none passes Holm; 11 beat production on IWM in
both R and ATR. The leaders:

| Entry; exit | IWM trades | R per trade (z) | By block P1 to P5 | R per day | ATR per day | Less production on IWM (z) | Same on SPY and QQQ |
|---|---|---|---|---|---|---|---|
| Production; ratchet | 1,208 | -0.009 (-0.3) | -0.06 / +0.02 / -0.05 / -0.00 / +0.04 | -0.005 | -0.001 | | +0.092 |
| Strat 5 min 2-2 reversal, any brief level, on the break; ratchet | 4,300 | +0.084 (3.2) | +0.07 / +0.10 / +0.05 / +0.13 / +0.06 | +0.145 | +0.020 | +0.149 (3.3) | +0.017 |
| Strat 15 min 2-2 reversal, any brief level, on the break; ratchet | 3,697 | +0.070 (3.1) | +0.08 / +0.02 / +0.13 / +0.06 / +0.05 | +0.104 | +0.015 | +0.108 (3.0) | +0.034 |
| Strat 5 min 2-2, same entry; out at T2, stop to the fill at T1 | 4,300 | +0.064 (2.8) | +0.02 / +0.10 / +0.04 / +0.11 / +0.04 | +0.110 | +0.016 | +0.115 (2.9) | +0.004 |
| Strat 5 min any pattern, any brief level, on the break; ratchet | 4,378 | +0.061 (2.4) | +0.04 / +0.10 / +0.06 / +0.07 / +0.03 | +0.107 | +0.014 | +0.111 (2.5) | +0.033 |
| Strat 15 min 2-2, same entry; out at T1 | 3,697 | +0.042 (2.4) | +0.03 / +0.04 / +0.05 / +0.05 / +0.04 | +0.062 | +0.009 | +0.067 (2.3) | +0.015 |
| Strat 5 min 2-1-2 at the side's own trigger, on the break; ratchet | 652 | +0.094 (2.0) | +0.11 / +0.14 / +0.06 / +0.10 / +0.07 | +0.025 | +0.007 | +0.029 (1.8) | +0.076 |

Nothing from the other families holds on IWM: not the opening range, not waiting for 10:00, not
longer confirmation bars, not the nearest-level triggers, not the wider or tighter stops, not taking
T1 or T2 on production's own entry.

The leading cell by year on IWM (R per day; production on IWM beside it):

| | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|---|
| Strat 5 min 2-2, ratchet | +0.090 | +0.115 | +0.271 | +0.078 | -0.120 | +0.316 | +0.213 | +0.264 | +0.266 | -0.057 |
| Production | -0.005 | -0.039 | +0.025 | -0.004 | -0.009 | -0.056 | -0.016 | -0.007 | +0.032 | +0.036 |

About 1.7 trades a day on IWM, median stop 0.12 ATR, CALL +0.092 and PUT +0.076 R per trade.

## Part 3: chosen walking forward, 2019 to 2026

Each year's entry and exit were picked from IWM's own trades before that year. Production on IWM over
those years: 0.000 R per day.

| Walk | R per day (z against zero) | ATR per day | Less production on IWM, R per day (z) | Years ahead of production | Finds a strategy |
|---|---|---|---|---|---|
| Highest R per day, all earlier years | +0.080 (1.77) | +0.011 | +0.080 (1.77) | 4 of 8 | no |
| Highest ATR per day, all earlier years | +0.037 (0.90) | +0.003 | +0.037 (0.87) | 5 of 8 | no |
| Highest R per day, three years back | +0.043 (1.05) | +0.007 | +0.043 (1.03) | 4 of 8 | no |
| Highest ATR per day, three years back | +0.014 (0.37) | +0.001 | +0.015 (0.36) | 5 of 8 | no |

Every walk chose from the same Strat any-level family in nearly every year (the exception is the
opening range for 2022 in two of them). The best cell in hindsight over the same years made +0.156 R
per day; picking in time got about half of that.

## What this means for IWM

- The description is clear and stable: IWM breakouts stall, so a plan built on running past T1 has
  nothing to collect there.
- The direction is clear: on IWM the setups that pay are reversals at the brief's levels on short
  bars with a tight stop, managed with the ratchet. That is a different kind of trade from SPY's and
  QQQ's, which is what the question supposed.
- The size of the edge is not established. History supports "candidate", and the last two calendar
  signals (2026 as a year, and the last 20 sessions) are against it.
- The evidence that would settle it without waiting for new sessions is other instruments: the same
  two plans on other index and small-cap funds (for example DIA, MDY, IJR, RSP), to see whether
  "breakouts run on large-cap indexes and reverse on small caps" is a property of the market or an
  accident of these three tickers. That needs their one-minute bars and maps, which this study did not
  have.

## Disclosures

- The 465 cells were built for other questions and scored pooled over the three tickers before; only
  the IWM split is new. The other chat's reading of the 5 minute 2-2 on IWM is confirmed under the
  ratchet, out at T2 and out at T2 with the stop to the fill; out at T1 and half-and-half are not
  positive in every block.
- R for the Strat entries is in stop distances of about 0.12 ATR, against 0.44 for production, so
  the ATR column is the like-for-like comparison: +0.020 ATR per day against about zero.
- The walk-forward's first test year is 2019 because 2017 has trades only from May.
- The last-20-sessions figure uses the forward export of 2026-12-18 and is a count, not a test.

## Recompute

```
D=docs/superpowers/spikes
python3 $D/2026-12-19-iwm-strategy/iwm.py --ledgers $D/2026-12-13-t1-reach/ledgers \
    --baseline $D/2026-12-13-next-round/data/baseline-ledger.csv.gz --out $D/2026-12-19-iwm-strategy/results
```
