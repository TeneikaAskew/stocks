# Event flags on the big-range model: results

Rules: the addendum of `prereg.md`, committed before any model was fit. Baseline: round three's big-range model with its ten inputs at the open (headline test 19 of the experiment program), called through `round3.py`. With flags: the same plus a scheduled FOMC decision day, a CPI day and an NFP day. Walk-forward by year, test years 2019 to 2026. Gain is the baseline's Brier score less the flagged model's, per session date; positive means the flags help.

**Do the flags add (test 21)?** **No**. The rule: on both builds the gain is at least 1.96 standard errors above zero on 2019 to 2023 and above zero on 2024 to 2026.

## The baseline was reproduced

Round three's printed line for test 19 and its five calibration bands on 2024 to 2026 were recomputed and matched the committed results files character for character on both builds (the script stops otherwise).

| Build | Recomputed line (outcome, inputs at, base rate, AUC, Brier of the base rate, Brier of the model, gain, gain 2024 to 2026) |
|---|---|
| Study cards | Range of 1 ATR or more; 09:30; 29.4%; 0.673; 0.2080; 0.1918; +0.0170 (z +5.4); +0.0109 |
| Official-daily cards | Range of 1 ATR or more; 09:30; 29.9%; 0.675; 0.2100; 0.1926; +0.0176 (z +5.6); +0.0115 |

## Test 21: Brier gain from the three flags

| Build | Period | Session dates | Brier, baseline | Brier, with flags | Gain per date (standard error, z) |
|---|---|---|---|---|---|
| Study cards | 2019 to 2023 | 1250 | 0.1871 | 0.1841 | +0.00260 (se 0.00127, z +2.05) |
| Study cards | 2024 to 2026 | 736 | 0.1991 | 0.1972 | +0.00196 (se 0.00181, z +1.08) |
| Study cards | 2019 to 2026 | 1986 | 0.1918 | 0.1892 | +0.00236 (se 0.00104, z +2.27) |
| Official-daily cards | 2019 to 2023 | 1255 | 0.1896 | 0.1879 | +0.00171 (se 0.00115, z +1.49) |
| Official-daily cards | 2024 to 2026 | 736 | 0.1975 | 0.1954 | +0.00212 (se 0.00166, z +1.28) |
| Official-daily cards | 2019 to 2026 | 1991 | 0.1926 | 0.1907 | +0.00186 (se 0.00095, z +1.96) |

AUC over 2019 to 2026: study cards 0.673 without the flags, 0.690 with; official-daily cards 0.675 without the flags, 0.689 with.

## The calibration check, 2024 to 2026

Per group of ticker sessions: what each model predicted on average and what happened. The bar is the program's: within 5 points. The standard error of the gap is over dates.

| Build | Days | Ticker sessions (dates) | Actual big-range rate | Predicted, without flags | Actual less predicted, points | Within 5 points | Predicted, with flags | Actual less predicted, points | Within 5 points |
|---|---|---|---|---|---|---|---|---|---|
| Study cards | FOMC days | 69 (23) | 52.2% | 30.0% | +22.2 (se 8.9) | no | 60.8% | -8.7 (se 8.7) | no |
| Study cards | CPI days | 100 (34) | 36.0% | 45.3% | -9.3 (se 6.9) | no | 46.8% | -10.8 (se 7.0) | no |
| Study cards | NFP days | 100 (34) | 39.0% | 40.6% | -1.6 (se 7.8) | yes | 42.2% | -3.2 (se 7.8) | yes |
| Study cards | Other days | 1931 (645) | 28.0% | 32.2% | -4.2 (se 1.4) | yes | 30.9% | -2.9 (se 1.4) | yes |
| Official-daily cards | FOMC days | 69 (23) | 52.2% | 30.0% | +22.2 (se 8.9) | no | 57.8% | -5.6 (se 8.7) | no |
| Official-daily cards | CPI days | 101 (34) | 36.6% | 45.8% | -9.2 (se 6.9) | no | 47.8% | -11.2 (se 7.0) | no |
| Official-daily cards | NFP days | 101 (34) | 39.6% | 40.7% | -1.1 (se 7.8) | yes | 43.0% | -3.4 (se 7.9) | yes |
| Official-daily cards | Other days | 1933 (645) | 27.8% | 32.2% | -4.4 (se 1.4) | yes | 30.9% | -3.1 (se 1.4) | yes |

## Descriptions (no verdict)

### The same calibration table on 2019 to 2023 and on all eight test years

Added after the freeze, to show whether a gap on 2024 to 2026 is a habit or a small sample. A description.

2019 to 2023:

| Build | Days | Ticker sessions (dates) | Actual big-range rate | Predicted, without flags | Actual less predicted, points | Within 5 points | Predicted, with flags | Actual less predicted, points | Within 5 points |
|---|---|---|---|---|---|---|---|---|---|
| Study cards | FOMC days | 107 (39) | 65.4% | 26.5% | +38.9 (se 7.6) | no | 48.3% | +17.2 (se 7.8) | no |
| Study cards | CPI days | 165 (57) | 42.4% | 43.7% | -1.3 (se 5.0) | yes | 43.8% | -1.4 (se 5.2) | yes |
| Study cards | NFP days | 159 (58) | 28.9% | 33.9% | -5.0 (se 4.2) | yes | 38.8% | -9.8 (se 4.4) | no |
| Study cards | Other days | 3006 (1092) | 27.1% | 32.5% | -5.4 (se 1.1) | no | 31.5% | -4.4 (se 1.1) | yes |
| Official-daily cards | FOMC days | 115 (39) | 60.9% | 27.4% | +33.4 (se 7.6) | no | 46.6% | +14.2 (se 7.8) | no |
| Official-daily cards | CPI days | 173 (59) | 42.8% | 43.9% | -1.1 (se 5.1) | yes | 45.3% | -2.5 (se 5.2) | yes |
| Official-daily cards | NFP days | 163 (58) | 30.1% | 35.6% | -5.5 (se 4.3) | no | 41.3% | -11.3 (se 4.5) | no |
| Official-daily cards | Other days | 3143 (1095) | 28.1% | 33.5% | -5.5 (se 1.1) | no | 32.5% | -4.5 (se 1.1) | yes |

2019 to 2026:

| Build | Days | Ticker sessions (dates) | Actual big-range rate | Predicted, without flags | Actual less predicted, points | Within 5 points | Predicted, with flags | Actual less predicted, points | Within 5 points |
|---|---|---|---|---|---|---|---|---|---|
| Study cards | FOMC days | 176 (62) | 60.2% | 27.9% | +32.4 (se 5.8) | no | 53.2% | +7.0 (se 6.0) | no |
| Study cards | CPI days | 265 (91) | 40.0% | 44.3% | -4.3 (se 4.0) | yes | 45.0% | -5.0 (se 4.2) | yes |
| Study cards | NFP days | 259 (92) | 32.8% | 36.5% | -3.7 (se 3.9) | yes | 40.1% | -7.3 (se 4.0) | no |
| Study cards | Other days | 4937 (1737) | 27.5% | 32.4% | -4.9 (se 0.8) | yes | 31.3% | -3.8 (se 0.8) | yes |
| Official-daily cards | FOMC days | 184 (62) | 57.6% | 28.4% | +29.2 (se 5.8) | no | 50.8% | +6.8 (se 6.0) | no |
| Official-daily cards | CPI days | 274 (93) | 40.5% | 44.6% | -4.1 (se 4.1) | yes | 46.2% | -5.7 (se 4.2) | no |
| Official-daily cards | NFP days | 264 (92) | 33.7% | 37.6% | -3.9 (se 4.0) | yes | 42.0% | -8.3 (se 4.1) | no |
| Official-daily cards | Other days | 5076 (1740) | 28.0% | 33.0% | -5.0 (se 0.9) | no | 31.9% | -3.9 (se 0.9) | yes |

### The program's five bands on 2024 to 2026, study cards

Without the flags:

| Predicted band | Ticker-days | Mean predicted | Actual | Actual less predicted (points) |
|---|---|---|---|---|
| 0.08 to 0.19 | 440 | 15.2% | 12.5% | -2.7 |
| 0.19 to 0.25 | 440 | 21.7% | 21.6% | -0.1 |
| 0.25 to 0.32 | 440 | 28.1% | 31.4% | +3.2 |
| 0.32 to 0.44 | 440 | 37.4% | 37.3% | -0.2 |
| 0.44 to 1.00 | 440 | 62.6% | 45.9% | -16.7 |

With the flags:

| Predicted band | Ticker-days | Mean predicted | Actual | Actual less predicted (points) |
|---|---|---|---|---|
| 0.08 to 0.18 | 440 | 14.3% | 11.1% | -3.2 |
| 0.18 to 0.24 | 440 | 20.9% | 20.9% | +0.1 |
| 0.24 to 0.31 | 440 | 27.5% | 31.1% | +3.6 |
| 0.31 to 0.46 | 440 | 38.0% | 38.0% | -0.0 |
| 0.46 to 1.00 | 440 | 64.3% | 47.5% | -16.8 |

### The program's five bands on 2024 to 2026, official-daily cards

Without the flags:

| Predicted band | Ticker-days | Mean predicted | Actual | Actual less predicted (points) |
|---|---|---|---|---|
| 0.08 to 0.19 | 441 | 15.6% | 12.7% | -2.9 |
| 0.19 to 0.25 | 441 | 21.9% | 22.0% | +0.1 |
| 0.25 to 0.32 | 440 | 28.2% | 29.8% | +1.6 |
| 0.32 to 0.44 | 441 | 37.4% | 37.6% | +0.3 |
| 0.44 to 1.00 | 441 | 62.2% | 45.8% | -16.4 |

With the flags:

| Predicted band | Ticker-days | Mean predicted | Actual | Actual less predicted (points) |
|---|---|---|---|---|
| 0.08 to 0.18 | 441 | 14.7% | 10.4% | -4.3 |
| 0.18 to 0.24 | 441 | 21.1% | 22.2% | +1.2 |
| 0.24 to 0.32 | 440 | 27.6% | 28.6% | +1.0 |
| 0.32 to 0.45 | 441 | 37.9% | 38.5% | +0.6 |
| 0.45 to 1.00 | 441 | 63.4% | 48.1% | -15.4 |

### Where the gain comes from

The gain on each kind of day alone.

| Build | Period | FOMC days | CPI days | NFP days | Other days |
|---|---|---|---|---|---|
| Study cards | 2019 to 2023 | +0.09738 (se 0.03537, z +2.75), 39 dates | -0.00975 (se 0.00537, z -1.82), 57 dates | -0.01666 (se 0.00646, z -2.58), 58 dates | +0.00050 (se 0.00032, z +1.56), 1092 dates |
| Study cards | 2024 to 2026 | +0.05072 (se 0.05636, z +0.90), 23 dates | -0.01147 (se 0.00845, z -1.36), 34 dates | -0.00393 (se 0.00325, z -1.21), 34 dates | +0.00081 (se 0.00047, z +1.73), 645 dates |
| Study cards | 2019 to 2026 | +0.08007 (se 0.03039, z +2.63), 62 dates | -0.01039 (se 0.00458, z -2.27), 91 dates | -0.01195 (se 0.00428, z -2.79), 92 dates | +0.00061 (se 0.00027, z +2.32), 1737 dates |
| Official-daily cards | 2019 to 2023 | +0.07425 (se 0.03176, z +2.34), 39 dates | -0.00886 (se 0.00523, z -1.69), 59 dates | -0.02103 (se 0.00752, z -2.80), 58 dates | +0.00050 (se 0.00033, z +1.53), 1095 dates |
| Official-daily cards | 2024 to 2026 | +0.05003 (se 0.05104, z +0.98), 23 dates | -0.01101 (se 0.00799, z -1.38), 34 dates | -0.00342 (se 0.00399, z -0.86), 34 dates | +0.00100 (se 0.00046, z +2.18), 645 dates |
| Official-daily cards | 2019 to 2026 | +0.06527 (se 0.02731, z +2.39), 62 dates | -0.00965 (se 0.00440, z -2.19), 93 dates | -0.01452 (se 0.00502, z -2.89), 92 dates | +0.00069 (se 0.00027, z +2.57), 1740 dates |

### Two variants

The FOMC flag alone added to the baseline; and the three flags added to round three's inputs at 09:35 (headline test 20's model, against that model without them).

| Build | Period | Three flags (test 21) | FOMC flag alone | Three flags on the 09:35 inputs |
|---|---|---|---|---|
| Study cards | 2019 to 2023 | +0.00260 (se 0.00127, z +2.05) | +0.00371 (se 0.00122, z +3.05) | +0.00264 (se 0.00129, z +2.04) |
| Study cards | 2024 to 2026 | +0.00196 (se 0.00181, z +1.08) | +0.00188 (se 0.00181, z +1.04) | +0.00233 (se 0.00177, z +1.32) |
| Study cards | 2019 to 2026 | +0.00236 (se 0.00104, z +2.27) | +0.00303 (se 0.00102, z +2.98) | +0.00252 (se 0.00104, z +2.42) |
| Official-daily cards | 2019 to 2023 | +0.00171 (se 0.00115, z +1.49) | +0.00292 (se 0.00107, z +2.74) | +0.00174 (se 0.00117, z +1.49) |
| Official-daily cards | 2024 to 2026 | +0.00212 (se 0.00166, z +1.28) | +0.00199 (se 0.00164, z +1.21) | +0.00251 (se 0.00162, z +1.55) |
| Official-daily cards | 2019 to 2026 | +0.00186 (se 0.00095, z +1.96) | +0.00258 (se 0.00091, z +2.84) | +0.00203 (se 0.00095, z +2.13) |

Round three's printed line for the 09:35 model was reproduced on the study cards; reproduced on the official-daily cards.

### Standardised weights, one fit on all years

A description, as round three prints it. A weight is per standard deviation of the input, and a flag that is on for 3% of days has a small standard deviation.

| Build | FOMC flag | CPI flag | NFP flag | Largest five weights |
|---|---|---|---|---|
| Study cards | +0.26 | +0.04 | +0.04 | prior_range_atr +0.46, pre_range_atr +0.29, ev_fomc +0.26, abs_gap_atr +0.23, gap_atr -0.21 |
| Official-daily cards | +0.24 | +0.04 | +0.05 | prior_range_atr +0.47, pre_range_atr +0.27, abs_gap_atr +0.25, ev_fomc +0.24, gap_atr -0.19 |
