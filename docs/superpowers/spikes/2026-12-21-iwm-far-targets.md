# IWM's far targets and up side, and more experiments on QQQ and SPY

**Date:** 2026-12-21. **Kind:** SPIKE, analysis only. No production write, spec or card change.
**Asked for by:** the owner: "run the IWM far targets and up side test", then "Any other experiments
you can run with spy and qqq as well do so".
**Rules:** `2026-12-21-iwm-far-targets/prereg.md`, both parts committed before any run.
**Data:** production's trades 2017 to 2026 on SPY, QQQ and IWM, unadjusted one-minute bars, no costs,
on both builds of the cards (the study's, 3,609 trades; official daily bars, 3,835 trades).

## Why this had to be judged carefully

Both IWM leads were found by looking at all ten years, so a rule built on them will look good on
those years. Nothing was judged on the ten years together. Each rule was judged on 2019 to 2026 per
session date; each ticker also got a walk-forward choice (every year, the rule that had earned most
on that ticker in the earlier years, production included); QQQ and SPY stood beside IWM; and a rule
had to hold on both builds of the cards.

## Short answer

1. **Nothing holds, on any ticker, on either build.** 21 rules and a walk-forward choice per ticker:
   66 tests, none reaches 1.96 standard errors in the right direction on both builds.
2. **The IWM leads are real descriptions and not rules.** IWM's far T1s were reached less often than
   the others' in 8 of 10 years, and its up side earned less than its down side in 7 of 10. Dropping
   the far-target trades changes IWM's result by 0.000 R per day. Dropping the up side adds 0.009
   (z 0.8). Neither would have been a reliable choice walking forward.
3. **On QQQ and SPY every restriction costs.** QQQ's result is its up side: without it QQQ loses
   0.041 R per day (z -2.9, behind in 8 of 8 years).
4. **One new reading is worth knowing: whether the other two indexes agree.** When both are beyond
   their own trigger at the fill, T1 is reached 38% of the time against 32% when neither is, in 8 of
   10 years. It is a better hit rate, not a better rule, and the 20-reading model already knows it.

## IWM

Production on IWM, test years: 1,021 trades, -0.001 R per day.

| Rule | Trades changed | R per day against production, study cards | Years ahead | Official-daily cards | Holds |
|---|---|---|---|---|---|
| No trade when T1 is far | 338 | +0.000 (z 0.0) | 4 of 8 | +0.002 (z 0.2) | no |
| T1 far: add the 0.50 ATR mark to the ladder | 32 | -0.003 (z -1.1) | 3 of 8 | -0.003 (z -1.3) | no |
| T1 far: leave at the 0.50 ATR mark | 104 | -0.001 (z -0.2) | 4 of 8 | -0.000 (z -0.0) | no |
| Up side: no trade | 495 | +0.009 (z 0.8) | 6 of 8 | +0.010 (z 0.8) | no |
| Up side: leave at T1 | 175 | -0.004 (z -0.9) | 3 of 8 | -0.002 (z -0.4) | no |
| Up side: leave at the first quarter mark | 358 | +0.002 (z 0.2) | 5 of 8 | +0.003 (z 0.4) | no |
| Up side: stop at 0.20 ATR | 502 | +0.006 (z 1.1) | 6 of 8 | +0.003 (z 0.5) | no |
| Far-target and up-side rules together | 197 | -0.007 (z -1.3) | 2 of 8 | -0.005 (z -0.8) | no |
| Walk-forward choice among all 21 rules | | -0.009 (z -0.6) | 3 of 8 | +0.001 (z 0.1) | no |

**Why dropping the far-target trades does nothing.** A trade whose T1 is far is not a losing trade.
Its T1 is rarely reached, so the ratchet never moves and the trade runs under its first stop to the
close; on average that comes out level. The far target is a wrong number on the card, not a bad
trade.

**The leads, year by year.**

| Year | IWM far T1s reached | QQQ and SPY far T1s reached | IWM up side, R per trade | IWM down side |
|---|---|---|---|---|
| 2017 | 0% of 15 | 23% of 39 | -0.136 | +0.113 |
| 2018 | 4% of 24 | 15% of 65 | -0.120 | -0.071 |
| 2019 | 5% of 22 | 14% of 76 | +0.037 | +0.119 |
| 2020 | 6% of 35 | 9% of 45 | -0.001 | -0.018 |
| 2021 | 7% of 42 | 6% of 67 | -0.020 | -0.026 |
| 2022 | 2% of 50 | 9% of 109 | -0.121 | -0.062 |
| 2023 | 16% of 32 | 14% of 84 | -0.054 | -0.005 |
| 2024 | 4% of 49 | 9% of 69 | -0.018 | -0.009 |
| 2025 | 13% of 38 | 14% of 79 | +0.074 | +0.041 |
| 2026 | 9% of 32 | 14% of 85 | -0.151 | +0.263 |

The far-target gap was widest in 2017 to 2019 and has been absent in three of the last six years.
The up side was above zero in 2 of 10 years and the down side in 4 of 10: IWM is close to flat on
both, with the up side a little lower.

**What IWM's far T1s are.** A quarter are prior-day levels, a third prior-week, a quarter
prior-month, the rest quarter and year; the same mix as QQQ and SPY. The difference is in the weekly
and monthly ones: reached 4.5% and 2.6% of the time on IWM against 12.0% and 3.9% on QQQ and 10.9%
and 14.3% on SPY.

## QQQ and SPY

Production, test years: QQQ 1,087 trades, +0.047 R per day; SPY 923 trades, +0.051.

| Rule | QQQ, study cards | QQQ, official daily | SPY, study cards | SPY, official daily |
|---|---|---|---|---|
| No trade when T1 is far | -0.019 (z -1.5) | -0.012 (z -1.0) | -0.018 (z -1.4) | -0.016 (z -1.2) |
| Up side: no trade | -0.041 (z -2.9) | -0.045 (z -3.1) | -0.031 (z -2.3) | -0.042 (z -3.0) |
| Up side: leave at T1 | -0.014 (z -2.3) | -0.015 (z -2.4) | -0.011 (z -1.9) | -0.015 (z -2.6) |
| Down side: no trade | -0.006 (z -0.4) | +0.001 (z 0.0) | -0.020 (z -1.3) | -0.016 (z -1.1) |
| Down side: stop at 0.20 ATR | +0.006 (z 0.8) | +0.011 (z 1.2) | -0.006 (z -0.9) | -0.008 (z -1.0) |
| Only when both other indexes agree | -0.029 (z -1.6) | -0.030 (z -1.6) | -0.034 (z -1.9) | -0.042 (z -2.4) |
| Only with the gap | -0.005 (z -0.4) | -0.008 (z -0.6) | -0.020 (z -1.7) | -0.030 (z -2.3) |
| Only against the gap | -0.042 (z -2.5) | -0.037 (z -2.2) | -0.031 (z -1.9) | -0.028 (z -1.7) |
| Only when VIX is under 15 | -0.038 (z -1.9) | -0.037 (z -1.9) | -0.037 (z -2.0) | -0.035 (z -1.9) |
| Only when VIX is 20 or more | -0.039 (z -2.3) | -0.036 (z -2.2) | -0.037 (z -2.2) | -0.050 (z -3.0) |
| Only when the first five minutes went the trade's way | -0.012 (z -1.0) | -0.006 (z -0.6) | -0.013 (z -1.2) | -0.012 (z -1.2) |
| Walk-forward choice among all 21 rules | -0.014 (z -1.3) | -0.006 (z -0.6) | -0.008 (z -1.2) | -0.006 (z -0.7) |

- **QQQ lives on its up side**: +0.141 R per trade up, above zero in 9 of 10 years; +0.027 down,
  6 of 10. The only rule with a positive sign on both builds is a 0.20 ATR stop on QQQ's down side
  (+0.006 and +0.011, z 0.8 and 1.2): not a result.
- **SPY earns on both sides** (+0.094 up, +0.118 down; above zero in 7 and 8 of 10 years).
- On both, trading only in one VIX band, only with or against the gap, or only after an opening
  drive gives up more than it saves. Each half of each split is worth having.

Every ticker and side, all years:

| | Trades | R per trade | Stopped | T1 reached | Years above zero |
|---|---|---|---|---|---|
| IWM up | 566 | -0.052 | 40% | 33% | 2 of 10 |
| IWM down | 642 | +0.026 | 34% | 36% | 4 of 10 |
| QQQ up | 608 | +0.141 | 38% | 33% | 9 of 10 |
| QQQ down | 711 | +0.027 | 40% | 33% | 6 of 10 |
| SPY up | 515 | +0.094 | 40% | 36% | 7 of 10 |
| SPY down | 567 | +0.118 | 36% | 37% | 8 of 10 |

## Do the indexes agree?

At the fill, how many of the other two tickers have their last close beyond their own same-side
trigger. All tickers, all years:

| Other indexes that agree | Trades | T1 reached | First mark reached | Stopped | R per trade |
|---|---|---|---|---|---|
| None | 1,508 | 32.3% | 61.7% | 39.3% | +0.044 |
| One | 1,275 | 35.1% | 64.2% | 38.1% | +0.043 |
| Both | 826 | 37.7% | 68.6% | 35.5% | +0.106 |

- Both against none, T1 reached: 5.4 points (z 2.6) on all years; 36.4% against 32.3% on 2019 to 2026
  (z 1.8); 39.6% against 31.5% on 2024 to 2026 (z 2.1); higher in 8 of 10 years. On the
  official-daily cards 36.7% against 32.1% (z 2.3), 2024 to 2026 40.5% against 31.3%, 9 of 10 years.
- Strongest on SPY: 41% against 31%.
- R per trade is not reliably higher (z 1.2 and 0.6).
- **As a rule it loses**: trading only when both agree drops two trades in three that were still
  worth taking (QQQ -0.029 R per day, SPY -0.034).
- **As a model input it adds nothing**: added to the 20 readings, Brier for T1 moves by +0.0005
  (z 1.6) and for stop-outs by -0.0009. The model already has it through the day's range and timing.
- So it is a reading for the card ("both other indexes are through their triggers: T1 about 38%,
  against 32% when neither is"), not a filter.

## Not run

Event days (FOMC, CPI, jobs). The stored economic events file marks every day of 2024 as an FOMC day
and has no CPI or jobs dates before 2024. A test on it would test the file. It needs a clean
calendar first.

## Limits

- Twenty-two tests per ticker and build; Holm was applied per ticker and build and nothing passes.
- The index-agreement rates are descriptions with a plain two-sample z; they were not one of the
  frozen headline tests.
- R is in the structural stop's distance for every rule, so the 0.20 ATR stop rules are comparable.
- The 2017 official-daily cards rest on daily history that starts in May 2016.

## Reproduce

```
D=docs/superpowers/spikes/2026-12-21-iwm-far-targets
python3 $D/tickers.py build --maps <study maps> --bars-dir <bars> --out $D/ledgers/study
python3 $D/tickers.py build --maps <official-daily maps> --bars-dir <bars> --out $D/ledgers/official
python3 $D/tickers.py score
```
`score` reads the committed ledgers of this folder and of `2026-12-21-experiment-program/`.
