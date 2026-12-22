# Indicator study: results

Rules: `prereg.md`. 3609 production trades on the study's cards (3835 on the official-daily cards), 2017 to 2026. Readings are signed toward the trade. A reading holds for an outcome when its rank correlation is at least 1.96 standard errors from zero on 2017 to 2023 and again, same sign, on 2024 to 2026, on both builds.

## Summary of the tests

32 readings by 4 outcomes = 128 tests. **Hold on both builds: 19. Pass Holm on both: 10.** Of the ones that hold for stop-outs or T1, **0 also add to a distance-only model** (walk-forward Brier gain at least 1.96 standard errors, same sign on 2024 to 2026, both builds).

Every reading and outcome that holds (rank correlation: positive means a higher reading goes with more of the outcome):

| Reading | Outcome | Rank correlation 2017 to 2023 | 2024 to 2026 | Years with that sign | IWM / QQQ / SPY | Passes Holm | Adds to distance alone (Brier gain) | Contributes |
|---|---|---|---|---|---|---|---|---|
| 1 minute: RSI 14 | stopped | -0.124 | -0.085 | 10 of 10 | -0.12 / -0.10 / -0.11 | no | +0.0001 (z +0.0) | no |
| 1 minute: RSI 14 | T1 reached | +0.135 | +0.108 | 10 of 10 | +0.15 / +0.09 / +0.15 | yes | -0.0009 (z -1.0) | no |
| 1 minute: RSI 9 | stopped | -0.111 | -0.088 | 10 of 10 | -0.11 / -0.09 / -0.11 | no | -0.0001 (z -0.1) | no |
| 1 minute: RSI 9 | T1 reached | +0.125 | +0.106 | 10 of 10 | +0.14 / +0.09 / +0.14 | yes | -0.0010 (z -1.1) | no |
| 1 minute: Stochastic RSI | T1 reached | +0.067 | +0.089 | 9 of 10 | +0.09 / +0.04 / +0.10 | no | -0.0005 (z -1.0) | no |
| 1 minute: MACD histogram | T1 reached | +0.126 | +0.126 | 10 of 10 | +0.12 / +0.11 / +0.17 | yes | +0.0006 (z +0.7) | no |
| 1 minute: Price beyond the 9 EMA | stopped | -0.092 | -0.086 | 9 of 10 | -0.13 / -0.05 / -0.11 | no | -0.0002 (z -0.9) | no |
| 1 minute: Price beyond the 9 EMA | T1 reached | +0.151 | +0.162 | 9 of 10 | +0.19 / +0.12 / +0.17 | yes | +0.0014 (z +1.4) | no |
| 1 minute: Price beyond the 20 EMA | stopped | -0.130 | -0.093 | 9 of 10 | -0.16 / -0.09 / -0.13 | no | -0.0002 (z -1.0) | no |
| 1 minute: Price beyond the 20 EMA | T1 reached | +0.173 | +0.153 | 10 of 10 | +0.20 / +0.13 / +0.19 | yes | +0.0014 (z +1.4) | no |
| 1 minute: Price beyond the 50 EMA | stopped | -0.165 | -0.120 | 10 of 10 | -0.20 / -0.13 / -0.15 | yes | -0.0003 (z -1.1) | no |
| 1 minute: Price beyond the 50 EMA | T1 reached | +0.183 | +0.130 | 10 of 10 | +0.21 / +0.13 / +0.18 | yes | +0.0010 (z +1.1) | no |
| 1 minute: ATR expansion (5 over 20 bars) | stopped | +0.050 | +0.066 | 9 of 10 | +0.09 / +0.06 / +0.06 | no | -0.0000 (z -0.0) | no |
| Price beyond VWAP (from 09:30) | stopped | -0.132 | -0.136 | 9 of 10 | -0.20 / -0.09 / -0.14 | yes | +0.0003 (z +1.1) | no |
| Price beyond VWAP (as the monitor computes it) | stopped | -0.160 | -0.143 | 10 of 10 | -0.22 / -0.11 / -0.16 | yes | +0.0004 (z +1.4) | no |
| Price beyond VWAP (as the monitor computes it) | T1 reached | +0.143 | +0.065 | 9 of 10 | +0.16 / +0.06 / +0.14 | no | +0.0002 (z +0.3) | no |
| Last bar's volume against usual for that minute | stopped | -0.081 | -0.069 | 10 of 10 | -0.08 / -0.07 / -0.09 | no | +0.0004 (z +1.3) | no |
| Last five bars' volume against usual | stopped | -0.099 | -0.112 | 10 of 10 | -0.12 / -0.09 / -0.11 | no | +0.0006 (z +1.6) | no |
| Session volume so far against usual | stopped | -0.097 | -0.123 | 10 of 10 | -0.12 / -0.10 / -0.10 | yes | +0.0005 (z +1.2) | no |

## Part 1. Every reading at the fill

Rank correlation with each outcome, 2017 to 2023 then 2024 to 2026. Bold holds on both builds.

### 1 minute

| Reading | Stopped | T1 reached | Next 30 minutes | R |
|---|---|---|---|---|
| RSI 14 | **-0.124 / -0.085** | **+0.135 / +0.108** | +0.027 / -0.003 | +0.071 / +0.041 |
| RSI 9 | **-0.111 / -0.088** | **+0.125 / +0.106** | +0.025 / +0.005 | +0.064 / +0.047 |
| Stochastic RSI | -0.035 / -0.059 | **+0.067 / +0.089** | +0.023 / +0.013 | +0.020 / +0.039 |
| MACD histogram | -0.060 / -0.027 | **+0.126 / +0.126** | -0.004 / -0.006 | +0.029 / +0.010 |
| Price beyond the 9 EMA | **-0.092 / -0.086** | **+0.151 / +0.162** | -0.016 / -0.020 | +0.033 / +0.049 |
| Price beyond the 20 EMA | **-0.130 / -0.093** | **+0.173 / +0.153** | -0.011 / -0.011 | +0.054 / +0.036 |
| Price beyond the 50 EMA | **-0.165 / -0.120** | **+0.183 / +0.130** | -0.015 / -0.015 | +0.074 / +0.032 |
| 9, 20 and 50 EMA stacked with the trade | -0.012 / -0.025 | +0.007 / +0.027 | +0.017 / +0.028 | +0.017 / +0.024 |
| ATR expansion (5 over 20 bars) | **+0.050 / +0.066** | +0.036 / +0.091 | +0.005 / -0.029 | -0.031 / +0.013 |

### VWAP

| Reading | Stopped | T1 reached | Next 30 minutes | R |
|---|---|---|---|---|
| Price beyond VWAP (from 09:30) | **-0.132 / -0.136** | +0.111 / +0.057 | -0.018 / -0.015 | +0.059 / +0.029 |
| Price beyond VWAP (as the monitor computes it) | **-0.160 / -0.143** | **+0.143 / +0.065** | -0.017 / -0.024 | +0.073 / +0.023 |

### Volume

| Reading | Stopped | T1 reached | Next 30 minutes | R |
|---|---|---|---|---|
| Last bar's volume against usual for that minute | **-0.081 / -0.069** | +0.096 / +0.040 | -0.021 / -0.071 | +0.043 / +0.003 |
| Last five bars' volume against usual | **-0.099 / -0.112** | +0.105 / +0.042 | -0.006 / +0.005 | +0.051 / +0.029 |
| Session volume so far against usual | **-0.097 / -0.123** | +0.109 / +0.059 | +0.016 / +0.018 | +0.052 / +0.041 |
| Relative volume, monitor's (mean of 20 bars) | +0.011 / +0.032 | +0.046 / +0.052 | +0.007 / -0.070 | -0.001 / +0.005 |
| Relative volume, monitor's (median of 20 bars) | +0.034 / +0.043 | +0.027 / +0.051 | +0.005 / -0.053 | -0.023 / +0.002 |

### 5 minute

| Reading | Stopped | T1 reached | Next 30 minutes | R |
|---|---|---|---|---|
| RSI 14 | -0.058 / -0.031 | -0.030 / -0.056 | +0.057 / +0.032 | +0.042 / -0.008 |
| Price beyond the 9 EMA | -0.060 / -0.062 | +0.016 / +0.022 | +0.057 / +0.031 | +0.046 / +0.012 |
| Price beyond the 20 EMA | -0.069 / -0.062 | +0.002 / -0.012 | +0.061 / +0.035 | +0.053 / +0.005 |
| 9 EMA beyond the 20 EMA | -0.043 / +0.012 | -0.023 / -0.058 | +0.048 / +0.015 | +0.029 / -0.039 |
| MACD histogram | -0.060 / -0.048 | -0.005 / -0.035 | +0.047 / +0.016 | +0.040 / -0.005 |

### 15 minute

| Reading | Stopped | T1 reached | Next 30 minutes | R |
|---|---|---|---|---|
| RSI 14 | -0.051 / +0.017 | -0.010 / -0.123 | +0.032 / -0.042 | +0.049 / -0.038 |
| Price beyond the 9 EMA | -0.066 / -0.060 | -0.003 / -0.013 | +0.062 / +0.039 | +0.050 / +0.004 |
| Price beyond the 20 EMA | -0.069 / -0.040 | -0.009 / -0.045 | +0.064 / +0.021 | +0.054 / -0.011 |
| 9 EMA beyond the 20 EMA | -0.056 / +0.045 | +0.008 / -0.109 | +0.045 / -0.056 | +0.053 / -0.058 |
| MACD histogram | -0.055 / -0.086 | -0.016 / -0.013 | +0.015 / +0.087 | +0.034 / +0.050 |

### 30 minute

| Reading | Stopped | T1 reached | Next 30 minutes | R |
|---|---|---|---|---|
| RSI 14 | -0.043 / +0.042 | +0.010 / -0.106 | +0.060 / -0.057 | +0.048 / -0.040 |
| Price beyond the 9 EMA | -0.067 / -0.044 | -0.011 / -0.039 | +0.064 / +0.027 | +0.052 / -0.007 |
| Price beyond the 20 EMA | -0.059 / +0.004 | -0.012 / -0.073 | +0.068 / -0.026 | +0.051 / -0.039 |
| 9 EMA beyond the 20 EMA | +0.011 / +0.066 | +0.008 / -0.087 | +0.033 / -0.077 | +0.011 / -0.050 |
| MACD histogram | -0.051 / +0.023 | +0.003 / -0.066 | +0.010 / +0.023 | +0.039 / -0.035 |

### All timeframes

| Reading | Stopped | T1 reached | Next 30 minutes | R |
|---|---|---|---|---|
| Timeframes aligned with the trade (0 to 4) | -0.048 / +0.041 | -0.034 / -0.143 | +0.041 / -0.069 | +0.042 / -0.069 |

**1 minute: RSI 14**, by fifths (cut on 2017 to 2023):

| Reading | Trades | Stopped | T1 reached | First mark reached | Next 30 min (ATR) | R per trade | 2024 to 2026: stopped / T1 |
|---|---|---|---|---|---|---|---|
| under 63.11 | 695 | 46.2% | 27.1% | 55.8% | -0.006 | +0.018 | 41.3% / 25.4% |
| 63.11 to 67.20 | 749 | 40.3% | 29.5% | 60.3% | -0.002 | +0.063 | 35.3% / 32.9% |
| 67.20 to 71.08 | 736 | 37.6% | 35.5% | 63.7% | +0.003 | +0.028 | 31.8% / 36.4% |
| 71.08 to 75.93 | 722 | 36.3% | 36.8% | 67.6% | -0.005 | +0.095 | 34.6% / 35.5% |
| 75.93 or more | 707 | 29.6% | 43.8% | 73.4% | +0.013 | +0.085 | 27.2% / 42.3% |

**5 minute: RSI 14**, by fifths (cut on 2017 to 2023):

| Reading | Trades | Stopped | T1 reached | First mark reached | Next 30 min (ATR) | R per trade | 2024 to 2026: stopped / T1 |
|---|---|---|---|---|---|---|---|
| under 50.44 | 646 | 40.4% | 38.1% | 63.0% | -0.009 | +0.073 | 33.6% / 40.1% |
| 50.44 to 61.37 | 710 | 40.1% | 35.9% | 61.1% | -0.008 | +0.051 | 35.2% / 37.5% |
| 61.37 to 68.76 | 708 | 38.4% | 33.8% | 59.5% | +0.000 | +0.041 | 35.0% / 31.8% |
| 68.76 to 75.92 | 766 | 39.3% | 31.9% | 65.7% | -0.001 | +0.017 | 35.3% / 34.6% |
| 75.92 or more | 779 | 32.3% | 33.6% | 70.7% | +0.019 | +0.107 | 31.2% / 31.6% |

**15 minute: RSI 14**, by fifths (cut on 2017 to 2023):

| Reading | Trades | Stopped | T1 reached | First mark reached | Next 30 min (ATR) | R per trade | 2024 to 2026: stopped / T1 |
|---|---|---|---|---|---|---|---|
| under 39.55 | 659 | 39.9% | 34.0% | 62.2% | -0.009 | +0.058 | 29.7% / 40.0% |
| 39.55 to 48.45 | 736 | 37.0% | 40.1% | 65.9% | +0.014 | +0.124 | 32.2% / 43.4% |
| 48.45 to 55.79 | 722 | 41.3% | 34.2% | 61.6% | -0.007 | -0.024 | 37.3% / 36.0% |
| 55.79 to 64.22 | 759 | 38.7% | 33.6% | 63.9% | -0.005 | +0.007 | 39.6% / 28.3% |
| 64.22 or more | 733 | 33.3% | 30.7% | 67.0% | +0.010 | +0.125 | 29.3% / 27.6% |

**30 minute: RSI 14**, by fifths (cut on 2017 to 2023):

| Reading | Trades | Stopped | T1 reached | First mark reached | Next 30 min (ATR) | R per trade | 2024 to 2026: stopped / T1 |
|---|---|---|---|---|---|---|---|
| under 37.52 | 666 | 39.8% | 33.2% | 60.4% | -0.025 | -0.006 | 30.8% / 38.4% |
| 37.52 to 45.07 | 724 | 37.7% | 37.4% | 65.5% | +0.020 | +0.133 | 32.2% / 40.9% |
| 45.07 to 52.43 | 752 | 38.6% | 35.9% | 63.4% | +0.008 | +0.001 | 32.9% / 38.0% |
| 52.43 to 60.11 | 734 | 36.5% | 36.2% | 67.7% | +0.005 | +0.090 | 36.7% / 30.0% |
| 60.11 or more | 733 | 37.5% | 29.7% | 63.6% | -0.006 | +0.067 | 36.4% / 26.8% |

**Price beyond VWAP (from 09:30)**, by fifths (cut on 2017 to 2023):

| Reading | Trades | Stopped | T1 reached | First mark reached | Next 30 min (ATR) | R per trade | 2024 to 2026: stopped / T1 |
|---|---|---|---|---|---|---|---|
| under 0.06 | 671 | 45.6% | 30.0% | 58.3% | +0.005 | +0.081 | 43.5% / 31.6% |
| 0.06 to 0.09 | 685 | 45.1% | 29.3% | 58.5% | +0.001 | +0.040 | 42.4% / 29.3% |
| 0.09 to 0.13 | 691 | 38.5% | 33.6% | 63.7% | +0.004 | +0.098 | 32.0% / 36.0% |
| 0.13 to 0.19 | 733 | 35.3% | 37.8% | 66.4% | +0.001 | +0.058 | 32.6% / 36.8% |
| 0.19 or more | 829 | 27.9% | 40.4% | 72.0% | -0.005 | +0.019 | 26.3% / 36.7% |

**1 minute: Price beyond the 20 EMA**, by fifths (cut on 2017 to 2023):

| Reading | Trades | Stopped | T1 reached | First mark reached | Next 30 min (ATR) | R per trade | 2024 to 2026: stopped / T1 |
|---|---|---|---|---|---|---|---|
| under 0.07 | 698 | 45.3% | 26.5% | 52.4% | +0.006 | +0.081 | 40.2% / 27.0% |
| 0.07 to 0.10 | 687 | 41.5% | 27.8% | 57.9% | +0.005 | +0.081 | 33.7% / 29.0% |
| 0.10 to 0.13 | 707 | 39.0% | 33.0% | 62.0% | -0.002 | +0.045 | 38.0% / 31.5% |
| 0.13 to 0.17 | 734 | 36.9% | 36.0% | 68.0% | -0.003 | +0.038 | 33.3% / 34.2% |
| 0.17 or more | 783 | 28.5% | 47.6% | 78.5% | -0.001 | +0.047 | 27.3% / 46.4% |

**5 minute: Price beyond the 20 EMA**, by fifths (cut on 2017 to 2023):

| Reading | Trades | Stopped | T1 reached | First mark reached | Next 30 min (ATR) | R per trade | 2024 to 2026: stopped / T1 |
|---|---|---|---|---|---|---|---|
| under 0.02 | 633 | 40.1% | 38.9% | 63.3% | -0.007 | +0.072 | 33.1% / 40.3% |
| 0.02 to 0.16 | 733 | 41.5% | 32.6% | 56.3% | -0.012 | +0.045 | 40.2% / 32.6% |
| 0.16 to 0.28 | 730 | 40.7% | 31.0% | 59.0% | -0.001 | -0.023 | 34.3% / 32.6% |
| 0.28 to 0.44 | 759 | 35.7% | 34.3% | 68.4% | +0.010 | +0.131 | 34.3% / 32.5% |
| 0.44 or more | 754 | 32.5% | 36.5% | 73.2% | +0.012 | +0.063 | 28.1% / 37.3% |

**15 minute: Price beyond the 20 EMA**, by fifths (cut on 2017 to 2023):

| Reading | Trades | Stopped | T1 reached | First mark reached | Next 30 min (ATR) | R per trade | 2024 to 2026: stopped / T1 |
|---|---|---|---|---|---|---|---|
| under -0.04 | 654 | 38.4% | 37.0% | 64.5% | -0.015 | +0.080 | 28.7% / 38.8% |
| -0.04 to 0.15 | 709 | 42.6% | 36.7% | 56.8% | -0.000 | +0.062 | 39.5% / 37.2% |
| 0.15 to 0.32 | 739 | 42.4% | 31.1% | 58.1% | -0.007 | -0.054 | 39.2% / 32.7% |
| 0.32 to 0.54 | 759 | 34.1% | 33.3% | 68.4% | +0.005 | +0.122 | 31.3% / 32.8% |
| 0.54 or more | 748 | 32.9% | 34.9% | 72.6% | +0.019 | +0.080 | 30.3% / 33.5% |

**30 minute: Price beyond the 20 EMA**, by fifths (cut on 2017 to 2023):

| Reading | Trades | Stopped | T1 reached | First mark reached | Next 30 min (ATR) | R per trade | 2024 to 2026: stopped / T1 |
|---|---|---|---|---|---|---|---|
| under -0.11 | 688 | 38.4% | 36.2% | 62.4% | -0.006 | +0.055 | 29.4% / 38.7% |
| -0.11 to 0.12 | 675 | 41.0% | 37.3% | 60.9% | -0.004 | +0.078 | 33.7% / 42.0% |
| 0.12 to 0.32 | 736 | 39.9% | 34.1% | 62.0% | +0.005 | +0.022 | 38.8% / 31.8% |
| 0.32 to 0.59 | 773 | 38.0% | 31.0% | 62.7% | -0.007 | +0.057 | 36.2% / 32.3% |
| 0.59 or more | 737 | 32.8% | 34.5% | 72.6% | +0.016 | +0.078 | 30.5% / 31.3% |

**Last bar's volume against usual for that minute**, by fifths (cut on 2017 to 2023):

| Reading | Trades | Stopped | T1 reached | First mark reached | Next 30 min (ATR) | R per trade | 2024 to 2026: stopped / T1 |
|---|---|---|---|---|---|---|---|
| under 0.74 | 699 | 42.9% | 29.9% | 57.7% | +0.017 | +0.035 | 34.1% / 34.6% |
| 0.74 to 1.02 | 736 | 41.3% | 31.1% | 60.1% | +0.001 | +0.063 | 39.3% / 31.4% |
| 1.02 to 1.34 | 727 | 38.5% | 34.1% | 65.3% | -0.003 | +0.088 | 36.5% / 32.6% |
| 1.34 to 1.93 | 736 | 35.1% | 37.2% | 66.7% | -0.008 | +0.046 | 31.8% / 38.4% |
| 1.93 or more | 711 | 32.2% | 40.2% | 71.0% | -0.003 | +0.056 | 27.6% / 35.9% |

**Last five bars' volume against usual**, by fifths (cut on 2017 to 2023):

| Reading | Trades | Stopped | T1 reached | First mark reached | Next 30 min (ATR) | R per trade | 2024 to 2026: stopped / T1 |
|---|---|---|---|---|---|---|---|
| under 0.81 | 705 | 44.5% | 27.7% | 55.3% | +0.004 | +0.018 | 42.7% / 29.4% |
| 0.81 to 1.02 | 711 | 42.6% | 32.1% | 59.5% | -0.003 | +0.040 | 39.2% / 33.6% |
| 1.02 to 1.26 | 737 | 37.4% | 36.0% | 64.5% | -0.000 | +0.124 | 31.7% / 37.9% |
| 1.26 to 1.67 | 748 | 35.0% | 37.4% | 70.1% | +0.014 | +0.071 | 30.3% / 35.4% |
| 1.67 or more | 708 | 30.5% | 39.3% | 71.2% | -0.012 | +0.032 | 27.1% / 36.0% |

**Session volume so far against usual**, by fifths (cut on 2017 to 2023):

| Reading | Trades | Stopped | T1 reached | First mark reached | Next 30 min (ATR) | R per trade | 2024 to 2026: stopped / T1 |
|---|---|---|---|---|---|---|---|
| under 0.79 | 680 | 43.7% | 28.5% | 55.0% | -0.001 | +0.077 | 39.8% / 33.3% |
| 0.79 to 0.95 | 713 | 44.2% | 30.4% | 58.1% | +0.003 | +0.009 | 45.7% / 26.5% |
| 0.95 to 1.14 | 773 | 37.4% | 34.2% | 64.6% | -0.008 | +0.049 | 30.8% / 35.8% |
| 1.14 to 1.43 | 755 | 33.2% | 39.3% | 69.1% | +0.010 | +0.105 | 27.2% / 39.8% |
| 1.43 or more | 688 | 31.8% | 39.8% | 73.7% | +0.000 | +0.047 | 28.9% / 36.1% |

**5 minute: MACD histogram**, by fifths (cut on 2017 to 2023):

| Reading | Trades | Stopped | T1 reached | First mark reached | Next 30 min (ATR) | R per trade | 2024 to 2026: stopped / T1 |
|---|---|---|---|---|---|---|---|
| under -0.01 | 651 | 39.6% | 38.6% | 63.1% | -0.008 | +0.062 | 35.0% / 39.5% |
| -0.01 to 0.01 | 696 | 39.1% | 34.9% | 60.3% | -0.000 | +0.133 | 33.2% / 41.1% |
| 0.01 to 0.03 | 745 | 44.6% | 30.7% | 58.4% | -0.007 | -0.063 | 40.6% / 29.1% |
| 0.03 to 0.05 | 752 | 33.9% | 33.5% | 68.1% | +0.014 | +0.121 | 32.2% / 31.0% |
| 0.05 or more | 765 | 33.2% | 35.4% | 70.3% | +0.003 | +0.041 | 29.5% / 35.4% |

**Timeframes aligned with the trade (0 to 4)**, by fifths (cut on 2017 to 2023):

| Reading | Trades | Stopped | T1 reached | First mark reached | Next 30 min (ATR) | R per trade | 2024 to 2026: stopped / T1 |
|---|---|---|---|---|---|---|---|
| 1 | 527 | 40.2% | 37.8% | 63.0% | -0.008 | +0.079 | 31.7% / 40.8% |
| 2 | 1025 | 38.3% | 37.9% | 64.2% | +0.004 | +0.101 | 31.9% / 42.1% |
| 3 | 684 | 38.7% | 35.1% | 63.0% | -0.001 | -0.020 | 33.5% / 37.7% |
| 4 | 1373 | 36.5% | 30.5% | 65.2% | +0.003 | +0.056 | 36.2% / 26.3% |

## Part 2. Beyond distance

All readings added to the program's 20-reading model, walking forward:

| Outcome | AUC, distance only | AUC, indicators only | AUC, 20 readings | AUC, 20 plus all indicators | Brier gain from adding the indicators | 2024 to 2026 | Official-daily cards |
|---|---|---|---|---|---|---|---|
| Stopped at the first stop | 0.658 | 0.599 | 0.660 | 0.659 | -0.0032 (z -1.7) | -0.0016 | -0.0030 (z -1.7) |
| T1 reached before the stop | 0.757 | 0.584 | 0.759 | 0.753 | -0.0030 (z -1.9) | +0.0012 | -0.0022 (z -1.5) |
| R above zero | 0.567 | 0.512 | 0.568 | 0.552 | -0.0054 (z -3.8) | -0.0003 | -0.0058 (z -4.5) |

The next 30 minutes' move, predicted from every reading: out-of-sample share of variance explained -4.30% (z -5.4); AUC for its direction 0.504. Official-daily cards: -3.72%, 0.504.

Each reading added alone to a distance-only model (stop distance, T1 distance, entry time), ranked:

| Reading | Stopped: Brier gain | T1 reached | R above zero | Official-daily z (stopped / T1) |
|---|---|---|---|---|
| Session volume so far against usual | +0.0005 (z +1.2) | +0.0012 (z +2.6) | -0.0000 (z -0.2) | +1.6 / +2.1 |
| Last five bars' volume against usual | +0.0006 (z +1.6) | +0.0010 (z +2.0) | +0.0001 (z +0.3) | +2.0 / +1.2 |
| Last bar's volume against usual for that minute | +0.0004 (z +1.3) | +0.0005 (z +1.7) | +0.0001 (z +0.6) | +1.2 / +0.6 |
| 1 minute: Price beyond the 9 EMA | -0.0002 (z -0.9) | +0.0014 (z +1.4) | +0.0003 (z +0.7) | -0.9 / +1.7 |
| 1 minute: Price beyond the 20 EMA | -0.0002 (z -1.0) | +0.0014 (z +1.4) | +0.0004 (z +0.9) | -1.1 / +1.8 |
| Price beyond VWAP (as the monitor computes it) | +0.0004 (z +1.4) | +0.0002 (z +0.3) | +0.0008 (z +1.9) | +2.1 / +0.5 |
| Price beyond VWAP (from 09:30) | +0.0003 (z +1.1) | +0.0007 (z +1.0) | +0.0005 (z +1.2) | +1.4 / +1.3 |
| 1 minute: Price beyond the 50 EMA | -0.0003 (z -1.1) | +0.0010 (z +1.1) | +0.0005 (z +1.3) | -1.1 / +1.5 |
| 1 minute: ATR expansion (5 over 20 bars) | -0.0000 (z -0.0) | +0.0005 (z +1.0) | -0.0001 (z -0.5) | -0.4 / +0.2 |
| 1 minute: MACD histogram | -0.0000 (z -0.1) | +0.0006 (z +0.7) | +0.0002 (z +0.7) | -0.3 / +0.9 |
| 15 minute: MACD histogram | +0.0002 (z +0.4) | -0.0003 (z -0.9) | -0.0001 (z -0.3) | +0.1 / -1.1 |
| Relative volume, monitor's (median of 20 bars) | +0.0001 (z +0.3) | -0.0002 (z -0.8) | -0.0002 (z -1.1) | -0.4 / -1.8 |
| 1 minute: 9, 20 and 50 EMA stacked with the trade | +0.0000 (z +0.3) | -0.0000 (z -0.6) | +0.0001 (z +1.3) | -0.2 / -0.5 |
| 1 minute: RSI 14 | +0.0001 (z +0.0) | -0.0009 (z -1.0) | -0.0006 (z -1.4) | +0.2 / -0.4 |
| 30 minute: MACD histogram | +0.0000 (z +0.0) | -0.0006 (z -1.6) | -0.0003 (z -1.5) | -0.1 / -1.2 |
| Relative volume, monitor's (mean of 20 bars) | +0.0000 (z +0.0) | -0.0003 (z -0.6) | -0.0002 (z -1.2) | -0.2 / -1.5 |
| 30 minute: RSI 14 | -0.0000 (z -0.1) | -0.0003 (z -1.1) | -0.0003 (z -1.2) | -0.2 / -1.0 |
| 1 minute: RSI 9 | -0.0001 (z -0.1) | -0.0010 (z -1.1) | -0.0006 (z -1.3) | +0.3 / -0.5 |
| 5 minute: Price beyond the 9 EMA | -0.0002 (z -1.0) | -0.0000 (z -0.1) | -0.0002 (z -1.6) | -0.8 / -0.5 |
| 5 minute: Price beyond the 20 EMA | -0.0001 (z -1.2) | -0.0000 (z -0.2) | -0.0002 (z -1.2) | -0.9 / -0.0 |
| 30 minute: 9 EMA beyond the 20 EMA | -0.0000 (z -0.2) | -0.0002 (z -1.0) | -0.0003 (z -1.7) | +0.1 / -0.7 |
| 15 minute: Price beyond the 9 EMA | -0.0001 (z -1.2) | -0.0001 (z -0.2) | -0.0002 (z -1.0) | -0.9 / +0.0 |
| Timeframes aligned with the trade (0 to 4) | -0.0001 (z -0.2) | -0.0003 (z -1.6) | -0.0002 (z -0.7) | -0.5 / -0.4 |
| 5 minute: RSI 14 | -0.0001 (z -0.8) | -0.0000 (z -0.2) | -0.0001 (z -0.6) | -1.3 / +1.4 |
| 30 minute: Price beyond the 9 EMA | -0.0001 (z -1.3) | -0.0002 (z -0.5) | -0.0002 (z -1.1) | -0.9 / -0.1 |
| 1 minute: Stochastic RSI | -0.0002 (z -0.5) | -0.0005 (z -1.0) | -0.0002 (z -0.4) | +0.0 / -0.9 |
| 15 minute: Price beyond the 20 EMA | -0.0001 (z -1.2) | -0.0002 (z -0.5) | -0.0001 (z -1.0) | -1.0 / -0.1 |
| 5 minute: MACD histogram | -0.0005 (z -2.0) | -0.0001 (z -0.6) | -0.0004 (z -1.6) | -1.3 / -0.4 |
| 30 minute: Price beyond the 20 EMA | -0.0002 (z -1.5) | -0.0002 (z -0.6) | -0.0003 (z -2.4) | -1.0 / -0.0 |
| 5 minute: 9 EMA beyond the 20 EMA | -0.0002 (z -0.8) | -0.0005 (z -1.6) | -0.0003 (z -1.7) | -1.3 / -1.5 |
| 15 minute: 9 EMA beyond the 20 EMA | -0.0005 (z -0.9) | -0.0010 (z -1.7) | -0.0005 (z -2.2) | -0.9 / -1.4 |
| 15 minute: RSI 14 | -0.0003 (z -2.0) | -0.0004 (z -1.5) | -0.0002 (z -1.1) | -2.7 / -1.5 |

## Part 3. Timeframes side by side

Rank correlation of the same reading on each chart, all years (2024 to 2026 in brackets):

| Reading | Chart | Stopped | T1 reached | Next 30 minutes | R |
|---|---|---|---|---|---|
| RSI 14 | 1 minute | -0.112 (-0.085) | +0.127 (+0.108) | +0.017 (-0.003) | +0.062 (+0.041) |
| RSI 14 | 5 minute | -0.055 (-0.031) | -0.037 (-0.056) | +0.048 (+0.032) | +0.030 (-0.008) |
| RSI 14 | 15 minute | -0.033 (+0.017) | -0.045 (-0.123) | +0.008 (-0.042) | +0.025 (-0.038) |
| RSI 14 | 30 minute | -0.019 (+0.042) | -0.026 (-0.106) | +0.022 (-0.057) | +0.022 (-0.040) |
| Price beyond the 20 EMA | 1 minute | -0.122 (-0.093) | +0.166 (+0.153) | -0.012 (-0.011) | +0.050 (+0.036) |
| Price beyond the 20 EMA | 5 minute | -0.071 (-0.062) | -0.001 (-0.012) | +0.052 (+0.035) | +0.040 (+0.005) |
| Price beyond the 20 EMA | 15 minute | -0.064 (-0.040) | -0.020 (-0.045) | +0.049 (+0.021) | +0.037 (-0.011) |
| Price beyond the 20 EMA | 30 minute | -0.042 (+0.004) | -0.031 (-0.073) | +0.036 (-0.026) | +0.025 (-0.039) |
| MACD histogram | 1 minute | -0.051 (-0.027) | +0.126 (+0.126) | -0.006 (-0.006) | +0.022 (+0.010) |
| MACD histogram | 5 minute | -0.061 (-0.048) | -0.014 (-0.035) | +0.037 (+0.016) | +0.029 (-0.005) |
| MACD histogram | 15 minute | -0.066 (-0.086) | -0.015 (-0.013) | +0.038 (+0.087) | +0.040 (+0.050) |
| MACD histogram | 30 minute | -0.030 (+0.023) | -0.018 (-0.066) | +0.014 (+0.023) | +0.018 (-0.035) |

## Part 4. During the trade

Trades still open with no T1 at the checkpoint. "Stopped" is the first stop before T1.

| Minutes after the fill | Warning sign | Present on | Stopped when present | when absent | z 2017 to 2023 | z 2024 to 2026 |
|---|---|---|---|---|---|---|
| 5 | Price back through VWAP | 15.8% | 59.3% | 34.4% | +9.6 | +5.3 |
| 5 | Price back through the 1 minute 9 EMA | 30.6% | 50.3% | 33.1% | +7.9 | +5.4 |
| 5 | 1 minute RSI under 50 | 11.1% | 64.2% | 35.1% | +9.7 | +5.7 |
| 5 | 1 minute MACD against the trade | 22.3% | 50.3% | 34.9% | +5.7 | +5.4 |
| 5 | 5 minute RSI under 50 | 19.2% | 44.7% | 36.9% | +2.9 | +1.9 |
| 5 | A heavy bar against the trade in the last five | 23.4% | 35.1% | 39.4% | -1.7 | -1.5 |
| 10 | Price back through VWAP | 21.9% | 59.3% | 32.4% | +10.5 | +8.0 |
| 10 | Price back through the 1 minute 9 EMA | 42.9% | 51.4% | 28.5% | +11.0 | +8.0 |
| 10 | 1 minute RSI under 50 | 21.7% | 59.9% | 32.3% | +10.6 | +8.5 |
| 10 | 1 minute MACD against the trade | 54.3% | 46.2% | 28.9% | +8.9 | +5.7 |
| 10 | 5 minute RSI under 50 | 20.8% | 48.6% | 35.6% | +4.6 | +3.9 |
| 10 | A heavy bar against the trade in the last five | 22.9% | 35.9% | 39.0% | -0.9 | -1.5 |
| 15 | Price back through VWAP | 25.9% | 58.4% | 30.6% | +11.5 | +8.3 |
| 15 | Price back through the 1 minute 9 EMA | 47.2% | 49.6% | 27.3% | +10.5 | +8.2 |
| 15 | 1 minute RSI under 50 | 29.3% | 57.8% | 29.5% | +12.5 | +8.4 |
| 15 | 1 minute MACD against the trade | 68.9% | 43.3% | 25.6% | +7.5 | +7.2 |
| 15 | 5 minute RSI under 50 | 20.8% | 49.3% | 34.8% | +4.5 | +5.4 |
| 15 | A heavy bar against the trade in the last five | 21.7% | 37.1% | 38.0% | +0.0 | -0.8 |
| 30 | Price back through VWAP | 30.2% | 57.0% | 26.3% | +13.3 | +8.5 |
| 30 | Price back through the 1 minute 9 EMA | 49.5% | 43.7% | 27.6% | +7.1 | +5.7 |
| 30 | 1 minute RSI under 50 | 40.5% | 51.0% | 25.1% | +11.8 | +8.1 |
| 30 | 1 minute MACD against the trade | 67.8% | 38.0% | 30.5% | +3.8 | +1.6 |
| 30 | 5 minute RSI under 50 | 22.4% | 52.4% | 30.7% | +7.2 | +6.8 |
| 30 | A heavy bar against the trade in the last five | 21.2% | 35.3% | 35.6% | +0.1 | -0.5 |

The same at 15 minutes, among trades standing at about the same place. If the sign only restates where price is, the gap disappears:

| Warning sign | Where the trade stands | Trades with it | Stopped | Trades without | Stopped | z |
|---|---|---|---|---|---|---|
| Price back through VWAP | down 0.25 R or more | 607 | 64.3% | 140 | 63.6% | +0.2 |
| Price back through VWAP | within 0.25 R of the fill | 228 | 43.0% | 1494 | 31.7% | +3.2 |
| Price back through VWAP | up 0.25 R or more | 3 | 33.3% | 758 | 22.3% | +0.3 |
| Price back through the 1 minute 9 EMA | down 0.25 R or more | 653 | 65.1% | 94 | 57.4% | +1.4 |
| Price back through the 1 minute 9 EMA | within 0.25 R of the fill | 789 | 38.4% | 933 | 28.8% | +4.2 |
| Price back through the 1 minute 9 EMA | up 0.25 R or more | 83 | 33.7% | 678 | 20.9% | +2.3 |
| 1 minute RSI under 50 | down 0.25 R or more | 661 | 64.9% | 86 | 58.1% | +1.2 |
| 1 minute RSI under 50 | within 0.25 R of the fill | 283 | 41.7% | 1439 | 31.5% | +3.2 |
| 1 minute RSI under 50 | up 0.25 R or more | 4 | 25.0% | 757 | 22.3% | +0.1 |
| 1 minute MACD against the trade | down 0.25 R or more | 735 | 63.8% | 12 | 83.3% | -1.7 |
| 1 minute MACD against the trade | within 0.25 R of the fill | 1291 | 34.2% | 431 | 30.4% | +1.5 |
| 1 minute MACD against the trade | up 0.25 R or more | 200 | 27.0% | 561 | 20.7% | +1.8 |
| 5 minute RSI under 50 | down 0.25 R or more | 320 | 63.4% | 427 | 64.6% | -0.3 |
| 5 minute RSI under 50 | within 0.25 R of the fill | 292 | 40.1% | 1430 | 31.8% | +2.6 |
| 5 minute RSI under 50 | up 0.25 R or more | 59 | 18.6% | 702 | 22.6% | -0.7 |
| A heavy bar against the trade in the last five | down 0.25 R or more | 175 | 69.1% | 572 | 62.6% | +1.6 |
| A heavy bar against the trade in the last five | within 0.25 R of the fill | 372 | 29.8% | 1350 | 34.1% | -1.6 |
| A heavy bar against the trade in the last five | up 0.25 R or more | 153 | 18.3% | 608 | 23.4% | -1.4 |

All the warning signs and readings added to the program's in-trade model (where the trade stands, its worst and best so far, the distances), walking forward:

| Minutes after the fill | AUC, indicators only | AUC, where the trade stands | AUC, both | Brier gain from the indicators | 2024 to 2026 | Official-daily cards |
|---|---|---|---|---|---|---|
| 5 | 0.639 | 0.703 | 0.698 | -0.0009 (z -0.9) | -0.0004 | -0.0014 (z -1.4) |
| 10 | 0.689 | 0.731 | 0.728 | -0.0018 (z -1.7) | -0.0023 | -0.0014 (z -1.2) |
| 15 | 0.707 | 0.754 | 0.748 | -0.0029 (z -2.1) | -0.0016 | -0.0020 (z -1.5) |
| 30 | 0.716 | 0.762 | 0.760 | -0.0009 (z -0.8) | +0.0008 | -0.0015 (z -1.3) |

## Part 5. Before the stop and before the target (descriptions)

Median readings:

|  | Minutes before | Trades | Price against the fill (R) | 1 min RSI | 5 min RSI | Beyond VWAP (ATR) | Beyond the 9 EMA (ATR) | MACD (ATR) | Bar volume against usual |
|---|---|---|---|---|---|---|---|---|---|
| Before the stop | 10 | 1308 | -0.56 | 42.82 | 46.13 | -0.10 | -0.02 | -0.00 | 0.98 |
| Before the stop | 5 | 1356 | -0.69 | 39.81 | 44.30 | -0.13 | -0.03 | -0.00 | 1.03 |
| Before the stop | 1 | 1372 | -0.90 | 33.60 | 41.60 | -0.20 | -0.05 | -0.01 | 1.24 |
| Before T1 | 10 | 1107 | 0.46 | 61.93 | 63.86 | 0.19 | 0.02 | 0.00 | 1.15 |
| Before T1 | 5 | 1183 | 0.51 | 63.97 | 65.32 | 0.22 | 0.03 | 0.00 | 1.26 |
| Before T1 | 1 | 1243 | 0.68 | 70.07 | 67.51 | 0.27 | 0.06 | 0.01 | 1.50 |

Median path by how the trade ended (minute 0 is the last bar before the fill). Chart: `paths.png`.

| Trade | Minute | Price against the fill (R) | 1 min RSI | 5 min RSI | Beyond VWAP (ATR) | Beyond the 9 EMA (ATR) | Bar volume against usual |
|---|---|---|---|---|---|---|---|
| stopped | -15 | -0.50 | 53.03 | 54.94 | 0.02 | 0.01 | 0.89 |
| stopped | -10 | -0.43 | 54.25 | 56.89 | 0.03 | 0.01 | 0.93 |
| stopped | -5 | -0.32 | 57.78 | 59.12 | 0.05 | 0.02 | 0.92 |
| stopped | 0 | 0.00 | 67.86 | 65.23 | 0.10 | 0.07 | 1.11 |
| stopped | 5 | -0.06 | 59.83 | 61.93 | 0.06 | 0.01 | 0.99 |
| stopped | 10 | -0.13 | 53.86 | 59.13 | 0.03 | -0.01 | 0.96 |
| stopped | 15 | -0.21 | 50.11 | 56.94 | 0.01 | -0.02 | 0.96 |
| stopped | 30 | -0.36 | 46.11 | 52.85 | -0.03 | -0.01 | 0.95 |
| reached T1 | -15 | -0.47 | 55.06 | 53.99 | 0.03 | 0.01 | 0.99 |
| reached T1 | -10 | -0.40 | 56.28 | 56.15 | 0.04 | 0.02 | 0.98 |
| reached T1 | -5 | -0.30 | 59.71 | 58.61 | 0.06 | 0.03 | 0.99 |
| reached T1 | 0 | -0.00 | 70.47 | 65.53 | 0.13 | 0.08 | 1.23 |
| reached T1 | 5 | 0.06 | 66.54 | 65.60 | 0.12 | 0.04 | 1.16 |
| reached T1 | 10 | 0.13 | 64.08 | 65.96 | 0.13 | 0.03 | 1.17 |
| reached T1 | 15 | 0.18 | 62.09 | 65.80 | 0.13 | 0.02 | 1.16 |
| reached T1 | 30 | 0.31 | 58.12 | 65.32 | 0.14 | 0.01 | 1.16 |
| neither | -15 | -0.36 | 55.37 | 58.71 | 0.04 | 0.01 | 0.92 |
| neither | -10 | -0.33 | 56.72 | 59.91 | 0.05 | 0.02 | 0.96 |
| neither | -5 | -0.24 | 59.98 | 62.54 | 0.07 | 0.03 | 0.94 |
| neither | 0 | -0.00 | 68.73 | 68.46 | 0.12 | 0.07 | 1.16 |
| neither | 5 | 0.01 | 63.20 | 67.03 | 0.10 | 0.02 | 1.04 |
| neither | 10 | 0.02 | 60.20 | 66.18 | 0.10 | 0.01 | 1.04 |
| neither | 15 | 0.02 | 57.75 | 65.61 | 0.09 | 0.01 | 1.03 |
| neither | 30 | 0.05 | 53.88 | 62.56 | 0.09 | 0.00 | 0.95 |

## Part 6. Abnormal states at the fill

Each state against all other trades. z on 2017 to 2023 / 2024 to 2026.

| State | Trades | Share | Stopped: state vs rest | z | T1 reached: state vs rest | z | Next 30 min (ATR) | R per trade | Holds on both builds |
|---|---|---|---|---|---|---|---|---|---|
| 1 minute RSI at 80 or more | 317 | 8.8% | 27.1% vs 39.0% | -3.9 / -2.4 | 47.0% vs 33.3% | +3.8 / +2.7 | +0.035 vs -0.003 | +0.067 vs +0.057 | **yes** |
| 1 minute RSI at 50 or less | 0 | 0.0% | n/a vs 38.0% | n/a / n/a | n/a vs 34.5% | n/a / n/a | n/a vs +0.001 | n/a vs +0.058 | no |
| 5 minute RSI at 70 or more | 1415 | 39.2% | 35.4% vs 39.7% | -2.3 / -0.8 | 32.7% vs 35.7% | -1.5 / -1.2 | +0.012 vs -0.006 | +0.069 vs +0.050 | no |
| Price on the wrong side of VWAP | 86 | 2.4% | 47.7% vs 37.8% | +1.3 / +1.1 | 26.7% vs 34.7% | -1.3 / -1.0 | -0.001 vs +0.001 | +0.053 vs +0.058 | no |
| Price more than 0.5 ATR beyond VWAP | 15 | 0.4% | 0.0% vs 38.1% | -40.5 / -24.2 | 80.0% vs 34.3% | +2.9 / +2.9 | +0.090 vs +0.000 | +0.320 vs +0.057 | **yes** |
| 1 minute 9 EMA on the wrong side of the 20 | 9 | 0.2% | 55.6% vs 37.9% | +0.9 / n/a | 22.2% vs 34.6% | -0.8 / n/a | -0.069 vs +0.001 | -0.022 vs +0.058 | no |
| All four timeframes aligned | 1373 | 38.0% | 36.5% vs 38.9% | -2.5 / +1.3 | 30.5% vs 37.0% | -1.4 / -5.1 | +0.003 vs -0.000 | +0.056 vs +0.059 | no |
| No timeframe aligned | 0 | 0.0% | n/a vs 38.0% | n/a / n/a | n/a vs 34.5% | n/a / n/a | n/a vs +0.001 | n/a vs +0.058 | no |
| Last bar's volume three times usual or more | 239 | 6.6% | 36.0% vs 38.1% | -0.5 / -0.6 | 40.6% vs 34.1% | +1.6 / +1.1 | -0.012 vs +0.002 | +0.061 vs +0.058 | no |
| Last bar's volume half of usual or less | 194 | 5.4% | 50.0% vs 37.3% | +3.4 / +0.8 | 22.7% vs 35.2% | -3.5 / -1.9 | -0.011 vs +0.001 | -0.156 vs +0.070 | no |
| Stochastic RSI at 95 or more | 1314 | 36.4% | 35.5% vs 39.4% | -1.3 / -2.2 | 38.9% vs 32.0% | +2.9 / +3.1 | +0.004 vs -0.001 | +0.060 vs +0.056 | **yes** |
| 1 minute MACD against the trade | 88 | 2.4% | 35.2% vs 38.1% | +0.3 / -1.3 | 37.5% vs 34.5% | -0.6 / +1.6 | -0.002 vs +0.001 | +0.263 vs +0.053 | no |

## Part 7. As rules

Trade only when the statement is true. R per day against production on 2019 to 2026.

| Ticker | Trade only when | Trades kept | T1: kept / dropped | Stopped: kept / dropped | R per day against production | 2024 to 2026 | Official-daily cards | Holds |
|---|---|---|---|---|---|---|---|---|
| all | Price on the trade's side of VWAP | 97.6% | 34.7% / 26.7% | 37.8% / 47.7% | -0.002 (z -0.3) | +0.005 | -0.001 (z -0.2) | no |
| all | 1 minute EMAs stacked with the trade | 97.0% | 34.6% / 32.1% | 37.8% / 43.1% | +0.001 (z +0.2) | +0.003 | +0.000 (z +0.0) | no |
| all | 1 minute RSI between 50 and 70 | 54.8% | 29.8% / 40.2% | 42.2% / 32.8% | -0.046 (z -1.9) | -0.033 | -0.052 (z -2.1) | no |
| all | 1 minute RSI 70 or more | 45.2% | 40.2% / 29.8% | 32.8% / 42.2% | -0.046 (z -1.5) | -0.084 | -0.046 (z -1.5) | no |
| all | 5 minute RSI above 50 | 82.7% | 33.8% / 37.8% | 37.5% / 40.5% | -0.018 (z -1.1) | -0.045 | -0.037 (z -1.9) | no |
| all | At least three timeframes aligned | 57.0% | 32.0% / 37.8% | 37.2% / 39.0% | -0.072 (z -2.6) | -0.133 | -0.086 (z -2.9) | no |
| all | Last five bars' volume at least 1.5 times usual | 26.2% | 39.9% / 32.6% | 30.5% / 40.6% | -0.082 (z -2.3) | -0.124 | -0.094 (z -2.5) | no |
| all | MACD with the trade on 1 and 5 minutes | 75.5% | 33.4% / 37.9% | 37.6% / 39.1% | -0.027 (z -1.4) | -0.057 | -0.043 (z -2.0) | no |
| IWM | Price on the trade's side of VWAP | 96.9% | 34.7% / 26.3% | 36.8% / 47.4% | -0.001 (z -0.3) | +0.001 | -0.000 (z -0.1) | no |
| IWM | 1 minute EMAs stacked with the trade | 93.9% | 34.5% / 33.8% | 36.9% / 40.5% | +0.004 (z +1.4) | +0.001 | +0.005 (z +1.8) | no |
| IWM | 1 minute RSI between 50 and 70 | 55.5% | 29.1% / 41.1% | 41.6% / 31.6% | -0.001 (z -0.1) | -0.017 | -0.003 (z -0.3) | no |
| IWM | 1 minute RSI 70 or more | 44.5% | 41.1% / 29.1% | 31.6% / 41.6% | +0.002 (z +0.1) | -0.003 | +0.004 (z +0.3) | no |
| IWM | 5 minute RSI above 50 | 85.4% | 33.5% / 39.8% | 36.7% / 39.8% | -0.002 (z -0.3) | -0.009 | -0.005 (z -0.6) | no |
| IWM | At least three timeframes aligned | 58.9% | 29.5% / 41.4% | 36.3% / 38.4% | -0.016 (z -1.2) | -0.041 | -0.014 (z -1.1) | no |
| IWM | Last five bars' volume at least 1.5 times usual | 22.3% | 40.1% / 32.8% | 25.7% / 40.5% | +0.004 (z +0.2) | -0.015 | +0.004 (z +0.3) | no |
| IWM | MACD with the trade on 1 and 5 minutes | 77.7% | 32.6% / 40.9% | 37.2% / 37.2% | -0.005 (z -0.6) | -0.016 | -0.009 (z -1.0) | no |
| QQQ | Price on the trade's side of VWAP | 97.6% | 33.1% / 32.3% | 38.7% / 41.9% | -0.002 (z -0.5) | +0.003 | -0.001 (z -0.4) | no |
| QQQ | 1 minute EMAs stacked with the trade | 98.2% | 33.1% / 29.2% | 38.6% / 50.0% | -0.004 (z -0.8) | +0.001 | -0.006 (z -1.1) | no |
| QQQ | 1 minute RSI between 50 and 70 | 54.1% | 29.7% / 37.0% | 43.0% / 33.9% | -0.028 (z -2.0) | -0.010 | -0.027 (z -2.0) | no |
| QQQ | 1 minute RSI 70 or more | 45.9% | 37.0% / 29.7% | 33.9% / 43.0% | -0.019 (z -1.1) | -0.046 | -0.018 (z -1.1) | no |
| QQQ | 5 minute RSI above 50 | 80.5% | 32.3% / 36.2% | 38.1% / 41.6% | -0.011 (z -1.1) | -0.019 | -0.013 (z -1.3) | no |
| QQQ | At least three timeframes aligned | 54.6% | 30.7% / 35.9% | 38.8% / 38.9% | -0.035 (z -2.3) | -0.052 | -0.037 (z -2.5) | no |
| QQQ | Last five bars' volume at least 1.5 times usual | 27.5% | 38.3% / 31.1% | 33.1% / 41.0% | -0.043 (z -2.3) | -0.063 | -0.047 (z -2.5) | no |
| QQQ | MACD with the trade on 1 and 5 minutes | 73.7% | 32.3% / 35.2% | 38.3% / 40.3% | -0.014 (z -1.2) | -0.036 | -0.014 (z -1.3) | no |
| SPY | Price on the trade's side of VWAP | 98.4% | 36.7% / 17.6% | 37.6% / 58.8% | +0.001 (z +0.4) | +0.000 | +0.000 (z +0.2) | no |
| SPY | 1 minute EMAs stacked with the trade | 99.0% | 36.5% / 27.3% | 37.8% / 45.5% | +0.001 (z +0.3) | +0.001 | +0.001 (z +0.3) | no |
| SPY | 1 minute RSI between 50 and 70 | 54.8% | 30.9% / 43.1% | 42.0% / 32.9% | -0.019 (z -1.5) | -0.006 | -0.024 (z -1.8) | no |
| SPY | 1 minute RSI 70 or more | 45.2% | 43.1% / 30.9% | 32.9% / 42.0% | -0.032 (z -2.0) | -0.036 | -0.034 (z -2.1) | no |
| SPY | 5 minute RSI above 50 | 82.3% | 36.0% / 38.2% | 37.5% / 39.8% | -0.006 (z -0.6) | -0.017 | -0.020 (z -2.0) | no |
| SPY | At least three timeframes aligned | 57.9% | 36.4% / 36.4% | 36.6% / 39.7% | -0.026 (z -1.8) | -0.040 | -0.038 (z -2.7) | no |
| SPY | Last five bars' volume at least 1.5 times usual | 28.8% | 41.7% / 34.3% | 31.7% / 40.4% | -0.048 (z -2.6) | -0.046 | -0.055 (z -3.0) | no |
| SPY | MACD with the trade on 1 and 5 minutes | 75.1% | 35.8% / 38.3% | 37.4% / 39.4% | -0.010 (z -0.9) | -0.006 | -0.020 (z -1.8) | no |
