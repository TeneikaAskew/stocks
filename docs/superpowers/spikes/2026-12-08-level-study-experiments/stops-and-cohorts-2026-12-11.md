# Level study: the two stop rules and the ticker and direction split, 2026-12-11

Run on 2026-12-11 from `main` at `0d8db1133` with the committed commands only. Nothing here is a new rule and nothing in production was read or changed. Figures are price on the chart only.

## Why

The record's stop comparison (E7), and its statement that the result is stable by ticker, came from the archived scratch harness on 4,128 trades, 536 of which production does not take. Neither had been rerun from the repository commands under production's rules. Both stop rules are already rule functions in `lib/playbook_rules.py`, so no new code was needed.

## Inputs

- Maps: the repository's own `maps` output from the 2026-12-08 export, sessions through 2026-12-07. sha256: `maps-IWM.jsonl` `98cb260f51b9...85e93b`, `maps-QQQ.jsonl` `643f8406150d...018342`, `maps-SPY.jsonl` `5c90fcb7dc83...de5fe5`.
- Bars: the 2026-12-08 production export, 435 monthly files. sha256 of the sorted `sha256sum *.parquet` listing: `ecd520e9738966d64c3732a6e0a9005ddf0ef5e54bbf13abe228e2808d8a1fef`.

## Commands

```
python -m scripts.analysis.level_study.trades --maps <maps> --bars-dir <bars> \
    --entry confirmed-close-v1 --filter day-type-v1 --stop <structural-v1 | five-minute-floored-v1> \
    --exits t1-or-loss-v1,ratchet-v1,hold-v1 --touch touch-extremes-v1 --out <out>
python -m scripts.analysis.level_study.aggregate --trades <out>/trades.csv --out <agg> \
    --cohort symbol --cohort side
```

Each ledger has 14,976 side-rows and 3,609 traded sides, 2017-05-15 to 2026-12-07. The aggregate tables are in `results/2026-12-11/`.

## The production rule over the whole span (structural stop, clean bars)

| Exit | Mean R per trade | Standard error | Mean over its standard error | Total R |
|---|---|---|---|---|
| T1 or loss | +0.021 | 0.017 | 1.2 | +75.7 |
| Ratchet | +0.058 | 0.020 | 2.9 | +209.4 |
| Hold | +0.069 | 0.021 | 3.3 | +249.3 |

T1 is reached on 34.7% of trades. By calendar year the ratchet and the hold are above zero in each of the ten years 2017 to 2026 (ratchet from +0.010 in 2018 to +0.108 in 2017; hold from +0.020 in 2020 to +0.110 in 2017). No single year is two standard errors from zero on its own.

## By ticker (structural stop)

| Ticker | Trades | Ratchet, mean R (SE) | Ratchet, total R | Hold, mean R (SE) | Hold, total R |
|---|---|---|---|---|---|
| SPY | 1,082 | +0.107 (0.038) | +115.7 | +0.114 (0.040) | +123.5 |
| QQQ | 1,319 | +0.080 (0.035) | +105.1 | +0.088 (0.036) | +116.4 |
| IWM | 1,208 | -0.009 (0.032) | -11.4 | +0.008 (0.034) | +9.4 |

IWM's ratchet is below zero in 2017-2021 (-0.016) and in 2022-2025 (-0.020) and above it in 2026 (+0.068, standard error 0.105). The ten-year result is SPY's and QQQ's. This is a split looked at after the fact, with no rule frozen before it, so it is a description and not a reason to change what is traded.

## By direction (structural stop, ratchet)

| Side | 2017-2021 | 2022-2025 | 2026 |
|---|---|---|---|
| CALL | +0.069 (0.042), n 764 | +0.071 (0.043), n 756 | -0.017 (0.074), n 169 |
| PUT | +0.011 (0.044), n 869 | +0.072 (0.042), n 843 | +0.171 (0.095), n 208 |

Neither side is reliably better than the other.

## The two stop rules

The five-minute stop is much closer to the fill (median risk 0.153 ATR against 0.384), so an R under it is a smaller price move. Both units are shown.

| | Structural | Five-minute, floored |
|---|---|---|
| T1 reached | 34.7% | 25.4% |
| Ratchet, mean R (SE) | +0.058 (0.020) | +0.076 (0.035) |
| Hold, mean R (SE) | +0.069 (0.021) | +0.092 (0.037) |
| Ratchet, mean price move in ATR (SE) | +0.0199 (0.0075) | +0.0106 (0.0057) |
| Hold, mean price move in ATR (SE) | +0.0262 (0.0081) | +0.0138 (0.0061) |
| Calendar years with a negative ratchet | none | 2018, 2020, 2023, 2025 |

Paired on the same 3,609 trades, in ATR: the structural stop is ahead by +0.0093 (0.0050) under the ratchet and +0.0124 (0.0054) under the hold. By period under the hold the difference is -0.0002 (0.0076) in 2017-2021, +0.0272 (0.0085) in 2022-2025 and +0.0039 (0.0170) in 2026. The structural stop is the steadier of the two and ahead in price terms overall, and that lead comes from 2022-2025. Per unit of risk the five-minute stop reads higher and is less consistent year to year. This agrees with the record's E7 and E12.

## What the forward table can and cannot show

One trade's hold R has a standard deviation of 1.27. Twenty-four forward trades therefore carry a standard error of 6.2 R on their total, against an expected total of +1.7 R at the ten-year mean. The forward total of -0.82 R on clean bars through 2026-12-09 is inside that range and says nothing either way. Telling a +0.069 R mean from zero at two standard errors takes about 1,350 trades, close to four years at 363 trades a year. The evidence for or against the rule is the ten-year walk-forward above, not the forward table.
