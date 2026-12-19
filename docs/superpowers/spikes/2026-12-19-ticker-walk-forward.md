# Does choosing tickers from past results help? A walk-forward on history

**Date:** 2026-12-19
**Kind:** SPIKE. Analysis only. Nothing in production changes.
**Asked for by:** the owner: answer the SPY and QQQ against IWM question from history, not from a
nightly split.
**Rules frozen first:** `2026-12-19-ticker-walk-forward/prereg.md`, commit `b923ccf1a`.
**Tables:** `2026-12-19-ticker-walk-forward/results/results.md`. The script reads only the committed
ledger of production's 3,609 trades (`2026-12-13-next-round/data/step1-trades.csv.gz`).

R is per trade under production's exit, in stop distances. No costs. Trades run 2017-05-15 to
2026-12-07.

## Plain words

1. **A rule set at the start of 2018 would have dropped IWM every single year.** "Drop the ticker
   with the worst record so far" picks IWM in each of 2018 to 2026, because IWM was already the worst
   in 2017 and never caught up. So the choice was available in time, not only in hindsight.
2. **The trades it keeps do better per trade: +0.087 R against -0.010 R**, a gap of +0.097 (z 2.29),
   and better in 8 of the 9 years. That passes the reading frozen beforehand. It does not pass the
   correction for having tried six rules (p 0.011 against 0.008 needed), so it is a strong candidate
   and not a proven result.
3. **It does not add money.** Per day the change is +0.006 R, with a standard error of 0.020. IWM's
   1,126 trades net to about zero, so dropping them gives the same total from a third fewer trades.
   That is what "better" means here: a higher average per trade, not a higher total.
4. **On the years the idea was not found on (2017 to 2020) it points the same way and is not
   conclusive:** SPY and QQQ +0.064 against IWM -0.021, a gap of +0.085, z 1.14.
5. **The gap has been closing.** IWM was the worst ticker in 2018 and in 2021 to 2024. In 2025 it
   was not the worst, and in 2025 and 2026 it made +0.055 and +0.068 R per trade.
6. **Rules that wait for evidence act too late.** "Drop a ticker only once it is worse by a clear
   margin" does not drop IWM until 2023 and shows nothing (z 0.80). Looking back only two years is
   weaker too (z 1.83): it dropped QQQ for 2021, which was the wrong call.

## The walk-forward, 2018 to 2026

Each year is decided only from trades before it. Trading all three: 3,392 trades, +0.055 R per trade,
+0.101 R per day.

| Rule | Dropped, 2018 to 2026 | Kept / dropped trades | Kept R per trade | Dropped R per trade | Difference (z) | Years kept did better | Change in R per day (SE) | Helps | Holm |
|---|---|---|---|---|---|---|---|---|---|
| Drop the worst, all earlier years | IWM every year | 2,266 / 1,126 | +0.087 | -0.010 | +0.097 (2.29) | 8 of 9 | +0.006 (0.020) | yes | no |
| Drop the worst, two years back | IWM, except QQQ for 2021 | 2,274 / 1,118 | +0.080 | +0.002 | +0.078 (1.83) | 7 of 9 | -0.001 (0.020) | no | no |
| Keep the positive, all earlier years | IWM every year | 2,266 / 1,126 | +0.087 | -0.010 | +0.097 (2.29) | 8 of 9 | +0.006 (0.020) | yes | no |
| Keep the positive, two years back | IWM, except none for 2021 and 2026 | 2,532 / 860 | +0.079 | -0.019 | +0.098 (2.18) | 6 of 7 | +0.009 (0.018) | yes | no |
| Drop on evidence, all earlier years | none until 2023, then IWM | 2,848 / 544 | +0.061 | +0.019 | +0.042 (0.80) | 4 of 4 | -0.006 (0.014) | no | no |
| Drop on evidence, two years back | IWM for 2023 and 2024 only | 3,115 / 277 | +0.061 | -0.021 | +0.082 (1.28) | 2 of 2 | +0.003 (0.009) | no | no |
| Always drop QQQ (no verdict) | QQQ | 2,162 / 1,230 | +0.042 | +0.076 | -0.033 (-0.76) | 1 of 9 | -0.051 (0.024) | | |
| Always drop SPY (no verdict) | SPY | 2,356 / 1,036 | +0.035 | +0.099 | -0.065 (-1.43) | 2 of 9 | -0.056 (0.021) | | |

Three of the six rules pass and they are close to one rule: on this history "drop the worst so far"
and "keep the positive so far" both mean "drop IWM".

## By ticker and year (R per trade, trades in brackets)

| Year | IWM | QQQ | SPY | Lowest |
|---|---|---|---|---|
| 2017 | -0.015 (82) | +0.134 (89) | +0.278 (46) | IWM |
| 2018 | -0.094 (105) | +0.023 (143) | +0.091 (113) | IWM |
| 2019 | +0.081 (78) | +0.068 (138) | -0.022 (125) | SPY |
| 2020 | -0.010 (101) | -0.027 (136) | +0.164 (89) | QQQ |
| 2021 | -0.023 (143) | +0.078 (135) | +0.039 (110) | IWM |
| 2022 | -0.090 (155) | +0.134 (155) | +0.168 (134) | IWM |
| 2023 | -0.029 (136) | +0.089 (134) | +0.191 (123) | IWM |
| 2024 | -0.013 (141) | +0.125 (126) | +0.121 (101) | IWM |
| 2025 | +0.055 (144) | +0.097 (138) | +0.051 (112) | SPY |
| 2026 | +0.068 (123) | +0.094 (125) | +0.098 (129) | IWM |

IWM is the lowest in 7 of 10 years and negative in 7 of 10.

## What this supports

- Showing IWM's own record beside its card is supported: on ten years its trades under this plan
  average about zero.
- Removing IWM from the plan is not something this decides. It would not change R per day, the last
  two years do not show the gap, and the result does not clear the correction for six rules.
- Why IWM differs is still not established. Its targets are hit as often and sit as far away as the
  others' (T1 reach study and rung count), so the difference is in how far its trades run.

## Disclosures

- "Drop IWM" was first read on 2020-12-21 to 2026-12-07. Those years are inside the walk-forward's
  2018 to 2026, so the walk-forward shows the choice could have been made in time; it is not a second
  independent sample. The independent part is 2017 to 2020 (point 4).
- 2017 is the only history for the 2018 decision: 217 trades.
- The nightly forward report's SPY and QQQ against IWM table is removed in the same commit. Earlier
  nightly reports keep the table they were written with.

## Recompute

```
python3 docs/superpowers/spikes/2026-12-19-ticker-walk-forward/walk_forward.py \
    --ledger docs/superpowers/spikes/2026-12-13-next-round/data/step1-trades.csv.gz \
    --out docs/superpowers/spikes/2026-12-19-ticker-walk-forward/results
```
