# Track brief-markout: how long to hold a briefing trade, and where its targets should sit

Folder: `/tmp/claude-0/s/510220333166/scratchpad/lab/brief-markout/`. Every number below comes from a script in it
(`build.py`, `h1_h4_markout.py`, `h2_h3_h5.py`, `h6_mirror_holdtime.py`, `h7_parity_byyear.py`, `h8_live_legs.py`);
the tables at the end are read straight from the CSVs.

## The short answer

1. **The markout curve is flat.** With no exit applied, a briefing trade is worth about nothing at every horizon from
   1 to 120 minutes, in sample and out of sample. The only point estimate that leans positive is the close
   (confirmed entry, 2023 to 2026: +0.031 ATR, z 1.6). Nothing clears z 2 once the 33 cells tried are counted.
2. **No time exit beats holding to the close.** The walk-forward picked "the close" in every test year for the
   confirmed entry. Hold-to-close with the structural stop made +0.024 ATR a trade over 2018 to 2026 (z 2.2,
   +0.066 R) and +0.033 ATR over 2023 to 2026 (z 2.0). The ratchet is within noise of it out of sample.
3. **Targets used as exits cost money, and the far ones are rarely reachable.** Any target nearer than about 1 ATR
   lowers ATR per trade; the walk-forward kept choosing 1.1 to 1.5 ATR, which is reached 3% of the time, so it is
   "no target" by another name. T1 (median 0.42 ATR, 1.2 R) is reached before the stop 35% of the time, exactly as
   often as the same-distance target on the opposite side of the fill (34%). T2 is beyond the 75th percentile of what
   price travels on 91% of cards, T3 on effectively all of them.
4. **Neither the stop nor the target is the binding problem. The entry is.** Stopped trades would have closed at
   -1.10 R on average without the stop, so the stop is not shaking out winners. Half-width stops are clearly worse
   out of sample; double-width and no stop are no better. The trade's direction carries little information: the real
   trade beats its mirror image by 0.033 ATR (z 1.8), not reliably different from zero.
5. **No context split is stable.** Across 66 cells (entry time bucket, trigger type, ticker, side, at 30 minutes,
   60 minutes and the close) the in-sample sign matched the out-of-sample sign in exactly 50% of cells.

The honest size of what is there: about +0.02 to +0.03 ATR per trade (roughly 3 to 5 basis points of price, against
a 1 cent round trip of about 0.003 ATR), from holding to the close with the structural stop. It is positive in 10 of
10 years for the confirmed entry, but its z is about 2 before any correction for the roughly 40 exit variants tried.
Treat it as a weak lean, not a proven edge.

## Population and method

- Ten-year census maps (2017-01-03 to 2026-11-18), SPY, QQQ, IWM, run through `lib.playbook_rules` with the repo's
  `level_study.trades` helpers and the `touch-extremes-v1` clean-touch source.
- **Confirmed entry**: `confirmed-close-v1` + `day-type-v1` + `structural-v1` stop + `brief-v1` ladder; fill at the
  next bar's open. 3,591 trades on 1,957 sessions.
- **Cross fill**: first bar whose touch reaches the trigger, opening-gap exclusion, 11:30 cutoff, fill at the trigger
  (at the bar's open if it gaps beyond), structural stop, brief ladder. 5,999 trades on 2,230 sessions. The day-type
  verdict is kept as a flag; a filtered version is reported too.
- R is the structural stop distance from the fill (median 0.38 ATR confirmed, 0.30 ATR cross). ATR is the map's
  prior-session 14-day ATR (about 1.5% of price). Cost: 1 cent per share, about 0.003 ATR.
- A markout h minutes after the fill is the close of the bar that ends h minutes after it (confirmed) or of the bar
  h bars after the fill bar (cross). A horizon past the session's end is missing, not carried.
- Standard errors treat each calendar session (all three tickers, both sides) as one cluster.
- In sample = 2017 to 2022, out of sample = 2023 to 2026. Walk-forward = expanding window by year, parameter chosen
  on years before Y by best ATR per trade, scored on Y, Y = 2018 to 2026.
- **Parity**: my vectorised stop walk reproduces the production `hold-v1` and `t1-or-loss-v1` R on all 9,590 trades
  (maximum difference 0.0). An earlier float32 version mis-judged 29 exact stop ties and was rebuilt in float64.

## H1. Markout curve: not supported (no horizon is above zero out of sample)

Confirmed entry, ATR per trade:

| Horizon | In sample 2017-2022 (n 2,077, N 1,144) | Out of sample 2023-2026 (n 1,514, N 813) |
|---|---|---|
| 5 min | -0.0018 (z -0.7) | -0.0004 (z -0.2) |
| 15 min | -0.0049 (z -1.1) | +0.0053 (z 1.1) |
| 30 min | +0.0016 (z 0.3) | +0.0006 (z 0.1) |
| 60 min | +0.0033 (z 0.4) | +0.0114 (z 1.2) |
| 120 min | +0.0018 (z 0.2) | -0.0023 (z -0.2) |
| close | +0.0072 (z 0.4) | +0.0308 (se 0.0191, z 1.6); +0.069 R (z 1.4); +0.029 net of 1 cent |

- It peaks at the close in both periods for the confirmed entry. The in-sample peak horizon (the close) scores
  +0.031 ATR out of sample at z 1.6: positive, not significant.
- Cross fill, out of sample: 15 min +0.0092 (z 2.1), 60 min +0.0135 (z 1.8), close +0.0153 (z 1.2). In sample the
  same cells are +0.0013, +0.0024 and +0.0013 (all z under 0.5). One cell of 33 over z 2 is what chance gives.
- The 1 and 2 minute cross markouts are positive in sample (+0.0033, z 2.6 and 2.2) but are a fill-at-the-trigger
  artefact the size of the cost: out of sample 1 minute is +0.0016 gross, -0.0003 net of a cent.
- By year the 30-minute markout flips sign (2019 +0.043, z 2.8; 2020 -0.036, z -2.8). The close is positive in 8 of
  10 years for the confirmed entry (negative 2021 and 2022).
- Cross-check on the cards actually published: the 311 live legs of 2026 are flat too (30 min -0.010 R, z -0.2;
  close -0.050 R, z -0.5; 116 sessions).

## H2. Time exits: not supported (hold-to-close wins; the walk-forward chose it)

Stop on throughout. Candidates: 5, 10, 15, 30, 45, 60, 90, 120, 180, 240 minutes and the close (11 variants).

| Confirmed entry | 2018-2026 walk-forward (n 3,374, N 1,829) | 2023-2026 (n 1,514, N 813) |
|---|---|---|
| Walk-forward time exit (picked the close every year) | +0.0241 ATR (z 2.2), +0.066 R | +0.0329 ATR (z 2.0), +0.078 R |
| Hold to close | +0.0241 ATR (z 2.2); +0.0218 net of 1 cent | +0.0329 ATR (z 2.0); +0.0310 net |
| Ratchet | +0.0173 ATR (z 1.8), +0.054 R | +0.0293 ATR (z 1.9), +0.077 R |
| Hold minus ratchet | +0.0068 ATR (se 0.0036, z 1.9) | +0.0036 ATR (z 0.7) |
| Fixed 60-minute exit (for reference) | | +0.0104 ATR (z 1.1) |
| Fixed 30-minute exit (for reference) | | +0.0008 ATR (z 0.1) |

- Cross fill: the walk-forward picked the close in 7 of 9 years (15 minutes for 2018, 240 minutes for 2022) and
  made +0.0095 ATR against hold-to-close's +0.0150 (difference -0.0056, z -1.8). Out of sample hold is +0.0207 ATR
  (z 1.6), ratchet +0.0196 (z 1.7).
- ATR per trade rises with holding time in both periods and the close is the best cell in each, so this is not a
  fragile optimum.
- For trades still open, the expected remaining move to the exit stays positive until about four hours after the
  fill (confirmed, still open at 30 min: +0.027 ATR, z 2.6; at 120 min: +0.029, z 2.9; at 240 min: +0.013, z 1.7;
  at 300 min: +0.002). There is no minute after which holding on turns negative.
- By year: hold-to-close is positive in 10 of 10 years (confirmed), the ratchet 9, a 60-minute exit 7, T1-or-loss 5.

## H3. Target placement: not supported as an exit; the reachability finding stands

Stop on; a target touch exits, the stop wins a shared bar, else the close. 15 ATR distances (0.1 to 1.5), 5 trailing
quantiles of favourable excursion (last 500 earlier trades), and the brief's T1.

| Confirmed entry, 2023-2026 | Reach before stop | No-edge reach 1/(1+T) | Mean R | ATR per trade |
|---|---|---|---|---|
| Target 0.1 ATR | 79% | 80% | +0.012 | +0.003 (z 0.5) |
| Target 0.3 ATR | 48% | 57% | +0.005 | -0.001 (z -0.1) |
| Brief T1 (median 0.43 ATR, 1.1 R) | 35% | 48% | +0.048 | +0.015 (z 1.3) |
| Target 0.6 ATR | 22% | 41% | +0.059 | +0.021 (z 1.6) |
| Target 1.0 ATR | 7% | 30% | +0.076 | +0.029 (z 2.0) |
| Trailing 75th percentile (about 0.58 ATR) | 24% | 42% | +0.056 | +0.020 (z 1.5) |
| Hold to close (no target) | | | +0.078 | +0.033 (z 2.0) |

- Walk-forward choice of the distance picked 1.2 to 1.5 ATR every year (confirmed), reached 3% of the time: it made
  +0.0238 ATR over 2018 to 2026 against hold's +0.0241 (difference -0.0003, z -0.1). The data's answer to "where
  should the target sit" is "far enough that it is not an exit".
- Against the brief's T1 as an exit, that far target is better by +0.019 ATR (z 3.4) over 2018 to 2026 and +0.015
  (z 1.9) over 2023 to 2026. T1-or-loss itself is -0.002 ATR in sample and +0.015 out of sample (z 1.3).
- Reach rates sit below the 1/(1+T) no-edge line at every distance, because the close ends the trade. The fairer
  baseline is the mirror trade: T1 is reached 34.5% of the time against 34.0% for the same distance on the wrong
  side (z 0.3). Reaching T1 says nothing about the card having been right.
- Reachability (favourable excursion from the fill to the close, no exit; median 0.32 ATR, 75th percentile 0.58 ATR):

| | T1 | T2 | T3 |
|---|---|---|---|
| Median distance from the fill (confirmed) | 0.42 ATR | 0.98 ATR | 1.40 ATR |
| Beyond the trailing 75th percentile of travel, confirmed / cross | 30% / 35% | 91% / 97% | 100% / 100% |
| Beyond the trailing median of travel, confirmed / cross | 67% / 81% | 100% / 100% | 100% / 100% |
| Reached by the close with no stop, confirmed / cross | 37% / 31% | 11% / 9% | 4% / 3% |

- T1 takes time: of the trades that reach it, half need an hour or more (median 58 to 60 minutes confirmed, 69 to 72
  cross) and a third need over two hours.

## H4. Entry quality by context: not supported (no stable split)

Curves by entry time bucket, trigger type, ticker and side are in `h4_markout_by_context.csv`; stability in
`h4_sign_stability.csv` (84 cells, 66 with at least 50 out-of-sample trades).

- In-sample and out-of-sample signs agree in 50% of the 66 cells. Walk-forward sign agreement (sign of all earlier
  years against the sign of year Y) averages 49%.
- Two cells pass z 2 out of sample, both SPY cross fills (30 min +0.017 ATR z 2.0, 60 min +0.025 z 2.3), and both
  were flat in sample (-0.003 and +0.001). Two of 66 is chance.
- The steadiest cell is QQQ confirmed, markout at the close: +0.027 ATR in sample (z 1.3), +0.047 out of sample
  (z 1.9), positive in 9 of 10 years. Exploratory only.
- No time bucket is reliably better or worse. IWM is the weakest ticker (close: -0.017 in sample, +0.009 out).
- Trigger type cannot be tested on this population: 96% of census triggers are the premarket high or low. The
  prior-day and prior-week triggers have 4 to 9 out-of-sample trades.

## H5. Excursions: neither the stop nor the target is the binding problem

Confirmed entry, all years (cross in brackets):

- Outcomes: stopped 41% (50%), T1 before the stop 35% (27%), neither by the close 27% (26%). The first two overlap: a trade can touch T1 and then be stopped under hold-to-close.
- Stops are slow, not instant: median 73 minutes to the stop (51); 2% (8%) inside 5 minutes, 25% (37%) inside 30.
- Is the stop shaking out winners? No. Stopped trades, left alone, close at -1.10 R on average (-1.09), slightly
  worse than the -1 R they took. 18% (22%) would have closed positive; 48% would have closed above the stop.
- Before being stopped, 33% (40%) had been up at least 0.5 R, 13% (18%) at least 1 R, 8% (5%) had touched T1.
- The typical best excursion before the trade ends is 0.73 R, 0.29 ATR (0.79 R, 0.26 ATR), short of the median T1 at
  1.17 R, 0.42 ATR (1.61 R, 0.47 ATR).
- Trades that are not stopped close at +0.82 R, +0.30 ATR on average (+1.10 R); 54% (49%) of them touch T1.

Stop width (structural distance times m, hold to the close, 9 variants):

| Confirmed, ATR per trade | In sample | Out of sample | Stop rate out of sample |
|---|---|---|---|
| 0.25x | +0.022 (z 2.7) | +0.008 (z 0.7) | 81% |
| 0.5x | +0.025 (z 2.2) | +0.013 (z 0.9) | 65% |
| 1.0x (structural) | +0.021 (z 1.5) | +0.033 (z 2.0) | 37% |
| 2.0x | +0.012 (z 0.7) | +0.033 (z 1.8) | 13% |
| No stop | +0.007 (z 0.4) | +0.031 (z 1.6) | 0% |

- The tight stops that looked best in sample were the worst out of sample. A walk-forward-chosen width lost to the
  structural stop by -0.010 ATR (z -2.6) over 2018 to 2026 (confirmed) and -0.005 (z -1.4) for the cross fill.
- Half-width against structural, out of sample: -0.020 ATR (z -2.4) confirmed, -0.018 (z -2.7) cross. Double width:
  +0.000 (z 0.0) and -0.001 (z -0.2). No stop: -0.002 (z -0.2) and -0.005 (z -0.8); over 2018 to 2026 no stop is
  -0.012 (z -1.9) and -0.009 (z -2.0).
- Mirror placebo (same fill, stop distance and T1 distance, opposite direction): stop rate 41.4% real against 43.3%
  mirror (z -1.1), T1 reach 34.5% against 34.0% (z 0.3), hold-to-close +0.026 ATR against -0.007, difference +0.033
  (se 0.019, z 1.8); out of sample +0.048 (z 1.6). Cross fill: +0.014 (z 1.2).

## What this means for the brief

- **Holding time**: no time stop. Hold with the structural stop to the close. The ratchet is an acceptable
  alternative (not distinguishable out of sample) if giving back open profit is unwelcome.
- **Targets**: publish T1 to T3 as reference levels with their odds, not as exits: T1 about 35% (confirmed) or 27%
  (cross) before the stop, T2 about 10%, T3 about 4%. A level meant to be reachable on a typical day should sit
  near 0.3 ATR from the entry (the median travel); 0.6 ATR is already the 75th percentile.
- **Stop**: leave the structural stop where it is. Tighter is worse out of sample, wider buys nothing.
- **Where the work is**: the entry's direction. Stop, target and holding time cannot add what the entry does not
  have; the mirror test puts the directional content at 0.03 ATR a trade with z 1.8.

## Caveats

- The census maps are the current production builder replayed over ten years. Their trigger is the premarket high or
  low on 96% of sides. The cards published live in 2026 used a wider mix (prior-day open, high, low, weekly close):
  of 156 live legs that match one of my cross trades by ticker, day and side, only 13 share the trigger within a
  cent. So the ten-year result describes the builder as it stands, not the 2026 live cards; the live legs' own
  markout (flat) is the only check on those.
- My confirmed population is 3,591 trades, not the prior study's 4,128: this run uses the structural stop, the
  brief's own ladder (a side with no target is not traded) and the clean-touch source.
- About 40 exit variants and 66 context cells were tried per entry. Hold-to-close at z 2.0 to 2.2 does not survive a
  correction for that; I report it as the baseline it is, not as a discovery.
- The cross fill assumes a fill at the trigger price with no slippage.
- No costs beyond the 1 cent round trip; no option pricing. A flat underlying markout with a long hold is worse for
  a long option than these ATR numbers show, because of time decay. That was not measured here.

## Not run

- Splits by trigger level type beyond premarket high/low (too few trades in this population).
- Targets and holding times on the live 2026 cards' own level mix (only 311 legs, markouts to 30 minutes and the
  close only).
- Option-premium markouts (no option data in the lab).
- Bootstrap confidence intervals; the clustered standard error is the analytic equivalent.

---

# Tables (read from the CSVs in this folder)

## H1. Markout curve, ATR per trade, confirmed entry (`h1_markout_curves.csv`)
```
horizon_min  IS_mean  IS_se    IS_z  IS_n  IS_N  OOS_mean  OOS_se   OOS_z  OOS_n  OOS_N
          1   0.0031 0.0012  2.5685  2077  1144   -0.0005  0.0014 -0.3775   1514    813
          2   0.0004 0.0016  0.2691  2077  1144    0.0005  0.0020  0.2379   1514    813
          5  -0.0018 0.0025 -0.7437  2077  1144   -0.0004  0.0029 -0.1502   1514    813
         10  -0.0011 0.0035 -0.3041  2077  1144    0.0052  0.0041  1.2615   1514    813
         15  -0.0049 0.0043 -1.1489  2077  1144    0.0053  0.0050  1.0631   1514    813
         30   0.0016 0.0059  0.2709  2077  1144    0.0006  0.0070  0.0798   1514    813
         45   0.0028 0.0070  0.4012  2077  1144    0.0077  0.0083  0.9266   1514    813
         60   0.0033 0.0078  0.4256  2077  1144    0.0114  0.0095  1.2037   1514    813
         90   0.0015 0.0093  0.1574  2077  1144    0.0014  0.0117  0.1179   1514    813
        120   0.0018 0.0103  0.1744  2076  1144   -0.0023  0.0129 -0.1804   1514    813
      close   0.0072 0.0167  0.4317  2077  1144    0.0308  0.0191  1.6089   1514    813
```

## H1. Markout curve, R per trade (structural stop), confirmed entry
```
horizon_min  IS_mean  IS_se    IS_z  IS_n  IS_N  OOS_mean  OOS_se   OOS_z  OOS_n  OOS_N
          1   0.0109 0.0034  3.1735  2077  1144   -0.0012  0.0036 -0.3302   1514    813
          2   0.0058 0.0046  1.2771  2077  1144    0.0007  0.0050  0.1431   1514    813
          5  -0.0006 0.0069 -0.0822  2077  1144   -0.0042  0.0075 -0.5663   1514    813
         10  -0.0026 0.0100 -0.2549  2077  1144    0.0059  0.0108  0.5496   1514    813
         15  -0.0118 0.0121 -0.9743  2077  1144    0.0116  0.0129  0.8971   1514    813
         30   0.0063 0.0170  0.3698  2077  1144    0.0049  0.0185  0.2622   1514    813
         45   0.0119 0.0200  0.5956  2077  1144    0.0253  0.0217  1.1647   1514    813
         60   0.0115 0.0226  0.5092  2077  1144    0.0351  0.0249  1.4121   1514    813
         90  -0.0013 0.0261 -0.0502  2077  1144    0.0090  0.0301  0.2998   1514    813
        120  -0.0087 0.0290 -0.2995  2076  1144    0.0003  0.0335  0.0078   1514    813
      close  -0.0051 0.0493 -0.1036  2077  1144    0.0691  0.0480  1.4388   1514    813
```

## H1. Markout curve, ATR per trade net of 1 cent, confirmed entry
```
horizon_min  IS_mean  IS_se    IS_z  IS_n  IS_N  OOS_mean  OOS_se   OOS_z  OOS_n  OOS_N
          1  -0.0001 0.0012 -0.0713  2077  1144   -0.0024  0.0014 -1.7744   1514    813
          2  -0.0027 0.0016 -1.7201  2077  1144   -0.0014  0.0020 -0.7266   1514    813
          5  -0.0050 0.0025 -2.0261  2077  1144   -0.0023  0.0029 -0.8175   1514    813
         10  -0.0042 0.0035 -1.2018  2077  1144    0.0033  0.0041  0.8003   1514    813
         15  -0.0081 0.0043 -1.8880  2077  1144    0.0034  0.0050  0.6769   1514    813
         30  -0.0016 0.0059 -0.2636  2077  1144   -0.0014  0.0070 -0.1933   1514    813
         45  -0.0003 0.0070 -0.0489  2077  1144    0.0058  0.0083  0.6976   1514    813
         60   0.0002 0.0078  0.0210  2077  1144    0.0095  0.0095  1.0020   1514    813
         90  -0.0017 0.0093 -0.1839  2077  1144   -0.0005  0.0117 -0.0458   1514    813
        120  -0.0014 0.0103 -0.1337  2076  1144   -0.0042  0.0129 -0.3288   1514    813
      close   0.0041 0.0167  0.2427  2077  1144    0.0289  0.0191  1.5089   1514    813
```

## H1. Markout curve, ATR per trade, cross fill (all crosses)
```
horizon_min  IS_mean  IS_se    IS_z  IS_n  IS_N  OOS_mean  OOS_se  OOS_z  OOS_n  OOS_N
          1   0.0033 0.0012  2.6393  3554  1319    0.0016  0.0015 1.0861   2445    911
          2   0.0033 0.0015  2.2101  3554  1319    0.0008  0.0019 0.4484   2445    911
          5   0.0013 0.0022  0.6127  3554  1319    0.0010  0.0027 0.3771   2445    911
         10   0.0017 0.0029  0.5954  3554  1319    0.0053  0.0036 1.4662   2445    911
         15   0.0013 0.0034  0.3628  3554  1319    0.0092  0.0044 2.1019   2445    911
         30  -0.0001 0.0046 -0.0229  3554  1319    0.0059  0.0058 1.0150   2445    911
         45   0.0019 0.0054  0.3516  3554  1319    0.0089  0.0067 1.3384   2445    911
         60   0.0024 0.0058  0.4206  3554  1319    0.0135  0.0074 1.8152   2445    911
         90   0.0006 0.0065  0.0948  3554  1319    0.0070  0.0084 0.8339   2445    911
        120  -0.0017 0.0072 -0.2393  3553  1319    0.0047  0.0087 0.5395   2443    911
      close   0.0013 0.0106  0.1226  3554  1319    0.0153  0.0128 1.2029   2445    911
```

## H1. Markout curve, R per trade, cross fill
```
horizon_min  IS_mean  IS_se    IS_z  IS_n  IS_N  OOS_mean  OOS_se  OOS_z  OOS_n  OOS_N
          1   0.0132 0.0048  2.7578  3554  1319    0.0025  0.0053 0.4786   2445    911
          2   0.0179 0.0058  3.0769  3554  1319    0.0047  0.0066 0.7166   2445    911
          5   0.0122 0.0083  1.4691  3554  1319    0.0023  0.0092 0.2550   2445    911
         10   0.0146 0.0107  1.3625  3554  1319    0.0110  0.0119 0.9297   2445    911
         15   0.0173 0.0126  1.3733  3554  1319    0.0212  0.0140 1.5093   2445    911
         30   0.0111 0.0168  0.6626  3554  1319    0.0220  0.0192 1.1474   2445    911
         45   0.0203 0.0196  1.0391  3554  1319    0.0279  0.0219 1.2747   2445    911
         60   0.0230 0.0210  1.0952  3554  1319    0.0462  0.0243 1.8975   2445    911
         90   0.0079 0.0240  0.3311  3554  1319    0.0252  0.0273 0.9252   2445    911
        120   0.0012 0.0259  0.0449  3553  1319    0.0143  0.0291 0.4920   2443    911
      close  -0.0091 0.0404 -0.2240  3554  1319    0.0237  0.0403 0.5877   2445    911
```

## H1. Markout curve, ATR per trade, cross fill that passes the day-type filter
```
horizon_min  IS_mean  IS_se   IS_z  IS_n  IS_N  OOS_mean  OOS_se   OOS_z  OOS_n  OOS_N
          1   0.0048 0.0015 3.0871  2555  1248    0.0026  0.0018  1.4826   1862    883
          2   0.0059 0.0019 3.1473  2555  1248    0.0015  0.0021  0.7115   1862    883
          5   0.0032 0.0028 1.1705  2555  1248    0.0028  0.0031  0.9064   1862    883
         10   0.0035 0.0035 0.9778  2555  1248    0.0064  0.0042  1.5164   1862    883
         15   0.0012 0.0042 0.2850  2555  1248    0.0081  0.0051  1.5817   1862    883
         30   0.0012 0.0058 0.2053  2555  1248    0.0032  0.0070  0.4607   1862    883
         45   0.0051 0.0068 0.7407  2555  1248    0.0035  0.0082  0.4328   1862    883
         60   0.0047 0.0074 0.6305  2555  1248    0.0093  0.0093  0.9980   1862    883
         90   0.0027 0.0086 0.3170  2555  1248   -0.0018  0.0109 -0.1602   1862    883
        120   0.0011 0.0096 0.1166  2555  1248   -0.0090  0.0119 -0.7590   1862    883
      close   0.0069 0.0154 0.4481  2555  1248    0.0169  0.0172  0.9804   1862    883
```

## H1. Peak (`h1_peak.csv`)
```
               pop is_peak_horizon  is_peak_mean  is_peak_z  oos_at_is_peak_mean  oos_at_is_peak_se  oos_at_is_peak_z oos_peak_horizon  oos_peak_mean  oos_peak_z  oos_max_abs_z  n_oos  N_oos
         confirmed           close        0.0072     0.4317               0.0308             0.0191            1.6089            close         0.0308      1.6089         1.6089   1514    813
             cross               2        0.0033     2.2101               0.0008             0.0019            0.4484            close         0.0153      1.2029         2.1019   2445    911
cross_daytype_pass           close        0.0069     0.4481               0.0169             0.0172            0.9804            close         0.0169      0.9804         1.5817   1862    883
```

## H1 cross-check. The 311 live brief legs of 2026 (`h8_live_legs_markout.csv`)
```
       horizon        unit    mean     se       z   n   N
fill_bar_close           R  0.0346 0.0145  2.3918 311 116
fill_bar_close bp_of_price  0.8652 0.4324  2.0011 311 116
             1           R  0.0205 0.0188  1.0859 310 116
             1 bp_of_price  0.6513 0.6641  0.9807 310 116
             5           R  0.0005 0.0280  0.0190 310 116
             5 bp_of_price  0.6886 1.3433  0.5126 310 116
            15           R  0.0393 0.0445  0.8844 310 116
            15 bp_of_price  3.7676 2.1759  1.7315 310 116
            30           R -0.0104 0.0564 -0.1843 309 116
            30 bp_of_price  1.1156 2.5733  0.4335 309 116
         close           R -0.0497 0.1007 -0.4938 311 116
         close bp_of_price  0.4709 4.5745  0.1029 311 116
```

## H2. Fixed time exits with the stop on, ATR per trade (`h2_time_exit_grid.csv`)
```
                         atr_mean                      atr_z                     r_mean              
period               IS_2017_2022 OOS_2023_2026 IS_2017_2022 OOS_2023_2026 IS_2017_2022 OOS_2023_2026
pop       exit                                                                                       
confirmed t5              -0.0017       -0.0005      -0.6917       -0.1897      -0.0001       -0.0046
          t10             -0.0004        0.0049      -0.1247        1.1840       0.0005        0.0053
          t15             -0.0040        0.0051      -0.9339        1.0478      -0.0075        0.0110
          t30              0.0024        0.0008       0.4074        0.1228       0.0137        0.0062
          t45              0.0055        0.0062       0.8045        0.7566       0.0241        0.0207
          t60              0.0065        0.0104       0.8691        1.1319       0.0289        0.0277
          t90              0.0034        0.0051       0.3829        0.4644       0.0135        0.0169
          t120             0.0053        0.0044       0.5488        0.3842       0.0163        0.0135
          t180             0.0133        0.0105       1.2280        0.8155       0.0384        0.0362
          t240             0.0147        0.0215       1.2620        1.4934       0.0452        0.0554
          close            0.0209        0.0329       1.4982        1.9748       0.0616        0.0775
          ratchet-v1       0.0130        0.0293       1.0653        1.8919       0.0438        0.0766
cross     t5               0.0000        0.0003       0.0029        0.1015       0.0030       -0.0026
          t10              0.0004        0.0029       0.1440        0.8105       0.0054       -0.0008
          t15              0.0005        0.0064       0.1385        1.4724       0.0067        0.0075
          t30              0.0000        0.0042       0.0065        0.7259       0.0088        0.0109
          t45              0.0032        0.0064       0.6088        0.9733       0.0231        0.0182
          t60              0.0029        0.0106       0.4906        1.4702       0.0239        0.0305
          t90              0.0013        0.0082       0.2013        0.9934       0.0156        0.0224
          t120             0.0009        0.0091       0.1317        1.0192       0.0166        0.0268
          t180             0.0044        0.0107       0.5615        1.0932       0.0299        0.0351
          t240             0.0056        0.0168       0.6635        1.5532       0.0369        0.0466
          close            0.0086        0.0207       0.8824        1.6402       0.0466        0.0519
          ratchet-v1       0.0096        0.0196       1.0539        1.6532       0.0500        0.0552
```
## H2. Walk-forward time exit against hold-to-close and the ratchet (`h2_walk_forward.csv`)
```
      pop             rule           period  atr_mean  atr_se   atr_z  r_mean   r_se     r_z  atr_net_mean  atr_net_se  atr_net_z    n    N
confirmed     wf_time_exit     WF_2018_2026    0.0241  0.0109  2.2063  0.0657 0.0275  2.3880        0.0218      0.0109     1.9909 3374 1829
confirmed    hold_to_close     WF_2018_2026    0.0241  0.0109  2.2063  0.0657 0.0275  2.3880        0.0218      0.0109     1.9909 3374 1829
confirmed       ratchet-v1     WF_2018_2026    0.0173  0.0098  1.7665  0.0544 0.0257  2.1203        0.0150      0.0098     1.5263 3374 1829
confirmed    wf_minus_hold     WF_2018_2026    0.0000  0.0000     NaN  0.0000 0.0000     NaN           NaN         NaN        NaN 3374 1829
confirmed wf_minus_ratchet     WF_2018_2026    0.0068  0.0036  1.8918  0.0113 0.0073  1.5375           NaN         NaN        NaN 3374 1829
confirmed     wf_time_exit WF_OOS_2023_2026    0.0329  0.0167  1.9748  0.0775 0.0394  1.9705        0.0310      0.0167     1.8601 1514  813
confirmed    hold_to_close WF_OOS_2023_2026    0.0329  0.0167  1.9748  0.0775 0.0394  1.9705        0.0310      0.0167     1.8601 1514  813
confirmed       ratchet-v1 WF_OOS_2023_2026    0.0293  0.0155  1.8919  0.0766 0.0376  2.0368        0.0273      0.0155     1.7683 1514  813
confirmed    wf_minus_hold WF_OOS_2023_2026    0.0000  0.0000     NaN  0.0000 0.0000     NaN           NaN         NaN        NaN 1514  813
confirmed wf_minus_ratchet WF_OOS_2023_2026    0.0036  0.0050  0.7306  0.0009 0.0093  0.1001           NaN         NaN        NaN 1514  813
    cross     wf_time_exit     WF_2018_2026    0.0095  0.0073  1.2908  0.0382 0.0231  1.6543        0.0071      0.0073     0.9640 5568 2078
    cross    hold_to_close     WF_2018_2026    0.0150  0.0081  1.8676  0.0560 0.0255  2.1949        0.0126      0.0081     1.5696 5568 2078
    cross       ratchet-v1     WF_2018_2026    0.0141  0.0075  1.8826  0.0568 0.0242  2.3445        0.0117      0.0075     1.5623 5568 2078
    cross    wf_minus_hold     WF_2018_2026   -0.0056  0.0030 -1.8483 -0.0178 0.0101 -1.7621           NaN         NaN        NaN 5568 2078
    cross wf_minus_ratchet     WF_2018_2026   -0.0046  0.0031 -1.4900 -0.0187 0.0102 -1.8347           NaN         NaN        NaN 5568 2078
    cross     wf_time_exit WF_OOS_2023_2026    0.0207  0.0126  1.6402  0.0519 0.0371  1.3985        0.0188      0.0126     1.4870 2445  911
    cross    hold_to_close WF_OOS_2023_2026    0.0207  0.0126  1.6402  0.0519 0.0371  1.3985        0.0188      0.0126     1.4870 2445  911
    cross       ratchet-v1 WF_OOS_2023_2026    0.0196  0.0119  1.6532  0.0552 0.0355  1.5546        0.0177      0.0119     1.4902 2445  911
    cross    wf_minus_hold WF_OOS_2023_2026    0.0000  0.0000     NaN  0.0000 0.0000     NaN           NaN         NaN        NaN 2445  911
    cross wf_minus_ratchet WF_OOS_2023_2026    0.0011  0.0028  0.3960 -0.0033 0.0070 -0.4730           NaN         NaN        NaN 2445  911
```

## H2. Exits by year, ATR per trade (`h2_exits_by_year.csv`)
```
rule            hold_to_close  ratchet-v1  t1_or_loss  time_exit_60m
pop       year                                                      
confirmed 2017         0.0542      0.0591      0.0113        -0.0011
          2018         0.0296      0.0057     -0.0078        -0.0051
          2019         0.0291      0.0191      0.0161         0.0536
          2020         0.0007      0.0002     -0.0166        -0.0222
          2021         0.0005     -0.0024     -0.0030         0.0095
          2022         0.0238      0.0145     -0.0078         0.0021
          2023         0.0415      0.0368      0.0398         0.0142
          2024         0.0218      0.0315      0.0205         0.0151
          2025         0.0293      0.0214      0.0062         0.0029
          2026         0.0387      0.0273     -0.0071         0.0098
cross     2017        -0.0055      0.0080     -0.0111        -0.0145
          2018         0.0127      0.0084     -0.0113        -0.0129
          2019         0.0118      0.0107      0.0120         0.0371
          2020        -0.0103     -0.0050     -0.0182        -0.0132
          2021         0.0129      0.0147      0.0199         0.0180
          2022         0.0211      0.0169     -0.0046        -0.0007
          2023         0.0271      0.0265      0.0276         0.0136
          2024         0.0124      0.0183      0.0124         0.0148
          2025         0.0312      0.0266      0.0067         0.0084
          2026         0.0103      0.0053     -0.0143         0.0055
```
## H3. Target grid: reach rate, no-edge reach 1/(1+T), mean R and ATR per trade (`h3_target_grid.csv`)
```
      pop        period        target  reach  no_edge_reach  median_dist_atr  median_dist_r  r_mean  atr_mean  atr_se   atr_z  atr_net_mean    n    N
confirmed  IS_2017_2022      brief_T1 0.3471         0.4602           0.4135         1.2184  0.0010   -0.0024  0.0097 -0.2448       -0.0055 2077 1144
confirmed  IS_2017_2022          d0.1 0.7752         0.7748           0.1000         0.2776  0.0142    0.0022  0.0046  0.4693       -0.0010 2077 1144
confirmed  IS_2017_2022          d0.2 0.6115         0.6390           0.2000         0.5553  0.0088    0.0022  0.0068  0.3312       -0.0009 2077 1144
confirmed  IS_2017_2022          d0.3 0.4916         0.5460           0.3000         0.8329  0.0135    0.0043  0.0083  0.5175        0.0011 2077 1144
confirmed  IS_2017_2022          d0.4 0.3890         0.4777           0.4000         1.1105  0.0314    0.0089  0.0097  0.9189        0.0057 2077 1144
confirmed  IS_2017_2022          d0.5 0.3028         0.4252           0.5000         1.3882  0.0313    0.0102  0.0107  0.9546        0.0070 2077 1144
confirmed  IS_2017_2022          d0.6 0.2292         0.3834           0.6000         1.6658  0.0443    0.0145  0.0113  1.2828        0.0114 2077 1144
confirmed  IS_2017_2022          d0.7 0.1724         0.3493           0.7000         1.9434  0.0489    0.0160  0.0119  1.3409        0.0128 2077 1144
confirmed  IS_2017_2022          d0.8 0.1261         0.3209           0.8000         2.2210  0.0537    0.0165  0.0123  1.3473        0.0134 2077 1144
confirmed  IS_2017_2022          d0.9 0.0924         0.2969           0.9000         2.4987  0.0571    0.0189  0.0126  1.4943        0.0157 2077 1144
confirmed  IS_2017_2022          d1.0 0.0708         0.2762           1.0000         2.7763  0.0605    0.0204  0.0130  1.5704        0.0172 2077 1144
confirmed  IS_2017_2022          d1.1 0.0583         0.2583           1.1000         3.0539  0.0668    0.0239  0.0132  1.8062        0.0207 2077 1144
confirmed  IS_2017_2022          d1.2 0.0438         0.2426           1.2000         3.3316  0.0647    0.0236  0.0134  1.7629        0.0205 2077 1144
confirmed  IS_2017_2022          d1.3 0.0337         0.2288           1.3000         3.6092  0.0650    0.0237  0.0135  1.7575        0.0206 2077 1144
confirmed  IS_2017_2022          d1.4 0.0236         0.2164           1.4000         3.8868  0.0632    0.0222  0.0136  1.6321        0.0191 2077 1144
confirmed  IS_2017_2022          d1.5 0.0212         0.2053           1.5000         4.1645  0.0669    0.0240  0.0138  1.7427        0.0209 2077 1144
confirmed  IS_2017_2022         q0.25 0.6834         0.6950           0.1531         0.4258  0.0153    0.0024  0.0061  0.3931       -0.0006 1977 1086
confirmed  IS_2017_2022          q0.4 0.5473         0.5886           0.2519         0.6971  0.0076    0.0010  0.0079  0.1284       -0.0020 1977 1086
confirmed  IS_2017_2022          q0.5 0.4603         0.5216           0.3384         0.9285  0.0273    0.0055  0.0091  0.6059        0.0025 1977 1086
confirmed  IS_2017_2022          q0.6 0.3687         0.4610           0.4343         1.1973  0.0378    0.0110  0.0102  1.0767        0.0080 1977 1086
confirmed  IS_2017_2022         q0.75 0.2276         0.3838           0.5969         1.6661  0.0438    0.0129  0.0115  1.1142        0.0099 1977 1086
confirmed  IS_2017_2022 hold_to_close    NaN            NaN              NaN            NaN  0.0616    0.0209  0.0139  1.4982        0.0177 2077 1144
confirmed  IS_2017_2022    ratchet-v1    NaN            NaN              NaN            NaN  0.0438    0.0130  0.0122  1.0653        0.0098 2077 1144
confirmed OOS_2023_2026      brief_T1 0.3474         0.4830           0.4284         1.0994  0.0480    0.0152  0.0118  1.2876        0.0133 1514  813
confirmed OOS_2023_2026          d0.1 0.7886         0.7951           0.1000         0.2418  0.0118    0.0027  0.0057  0.4669        0.0007 1514  813
confirmed OOS_2023_2026          d0.2 0.6262         0.6657           0.2000         0.4836  0.0142    0.0053  0.0081  0.6622        0.0034 1514  813
confirmed OOS_2023_2026          d0.3 0.4802         0.5747           0.3000         0.7255  0.0047   -0.0010  0.0099 -0.1033       -0.0029 1514  813
confirmed OOS_2023_2026          d0.4 0.3851         0.5066           0.4000         0.9673  0.0313    0.0094  0.0114  0.8293        0.0075 1514  813
confirmed OOS_2023_2026          d0.5 0.2906         0.4535           0.5000         1.2091  0.0418    0.0141  0.0122  1.1493        0.0121 1514  813
confirmed OOS_2023_2026          d0.6 0.2206         0.4107           0.6000         1.4509  0.0586    0.0208  0.0132  1.5798        0.0189 1514  813
confirmed OOS_2023_2026          d0.7 0.1750         0.3755           0.7000         1.6927  0.0705    0.0264  0.0138  1.9186        0.0245 1514  813
confirmed OOS_2023_2026          d0.8 0.1334         0.3461           0.8000         1.9346  0.0792    0.0291  0.0144  2.0242        0.0272 1514  813
confirmed OOS_2023_2026          d0.9 0.1011         0.3209           0.9000         2.1764  0.0818    0.0313  0.0148  2.1198        0.0294 1514  813
confirmed OOS_2023_2026          d1.0 0.0727         0.2993           1.0000         2.4182  0.0758    0.0292  0.0150  1.9507        0.0273 1514  813
confirmed OOS_2023_2026          d1.1 0.0568         0.2804           1.1000         2.6600  0.0769    0.0297  0.0153  1.9457        0.0278 1514  813
confirmed OOS_2023_2026          d1.2 0.0423         0.2638           1.2000         2.9018  0.0805    0.0310  0.0154  2.0164        0.0291 1514  813
confirmed OOS_2023_2026          d1.3 0.0324         0.2491           1.3000         3.1437  0.0789    0.0311  0.0155  2.0085        0.0292 1514  813
confirmed OOS_2023_2026          d1.4 0.0264         0.2359           1.4000         3.3855  0.0809    0.0320  0.0157  2.0442        0.0301 1514  813
confirmed OOS_2023_2026          d1.5 0.0178         0.2241           1.5000         3.6273  0.0781    0.0312  0.0157  1.9935        0.0293 1514  813
confirmed OOS_2023_2026         q0.25 0.6975         0.7191           0.1521         0.3704  0.0111    0.0038  0.0070  0.5401        0.0019 1514  813
confirmed OOS_2023_2026          q0.4 0.5568         0.6199           0.2467         0.5917  0.0150    0.0044  0.0089  0.4870        0.0024 1514  813
confirmed OOS_2023_2026          q0.5 0.4624         0.5647           0.3108         0.7510  0.0044   -0.0010  0.0101 -0.1005       -0.0029 1514  813
confirmed OOS_2023_2026          q0.6 0.3752         0.4992           0.4152         0.9894  0.0360    0.0114  0.0115  0.9913        0.0095 1514  813
confirmed OOS_2023_2026         q0.75 0.2365         0.4200           0.5753         1.3848  0.0557    0.0198  0.0130  1.5280        0.0179 1514  813
confirmed OOS_2023_2026 hold_to_close    NaN            NaN              NaN            NaN  0.0775    0.0329  0.0167  1.9748        0.0310 1514  813
confirmed OOS_2023_2026    ratchet-v1    NaN            NaN              NaN            NaN  0.0766    0.0293  0.0155  1.8919        0.0273 1514  813
    cross  IS_2017_2022      brief_T1 0.2681         0.3746           0.4676         1.6970  0.0086   -0.0016  0.0072 -0.2207       -0.0049 3554 1319
    cross  IS_2017_2022          d0.1 0.7338         0.7324           0.1000         0.3504  0.0131    0.0021  0.0032  0.6394       -0.0012 3554 1319
    cross  IS_2017_2022          d0.2 0.5661         0.5862           0.2000         0.7008  0.0085   -0.0002  0.0046 -0.0459       -0.0035 3554 1319
    cross  IS_2017_2022          d0.3 0.4465         0.4914           0.3000         1.0512  0.0056    0.0002  0.0057  0.0402       -0.0031 3554 1319
    cross  IS_2017_2022          d0.4 0.3481         0.4241           0.4000         1.4016  0.0200    0.0017  0.0066  0.2611       -0.0015 3554 1319
    cross  IS_2017_2022          d0.5 0.2701         0.3736           0.5000         1.7520  0.0224    0.0036  0.0074  0.4880        0.0003 3554 1319
    cross  IS_2017_2022          d0.6 0.2093         0.3341           0.6000         2.1024  0.0347    0.0073  0.0079  0.9143        0.0040 3554 1319
    cross  IS_2017_2022          d0.7 0.1579         0.3024           0.7000         2.4528  0.0416    0.0084  0.0084  1.0093        0.0052 3554 1319
    cross  IS_2017_2022          d0.8 0.1207         0.2763           0.8000         2.8032  0.0499    0.0104  0.0087  1.1952        0.0071 3554 1319
    cross  IS_2017_2022          d0.9 0.0878         0.2544           0.9000         3.1536  0.0496    0.0107  0.0089  1.1966        0.0074 3554 1319
    cross  IS_2017_2022          d1.0 0.0658         0.2358           1.0000         3.5040  0.0524    0.0113  0.0091  1.2454        0.0080 3554 1319
    cross  IS_2017_2022          d1.1 0.0498         0.2198           1.1000         3.8543  0.0531    0.0122  0.0092  1.3148        0.0089 3554 1319
    cross  IS_2017_2022          d1.2 0.0388         0.2058           1.2000         4.2047  0.0512    0.0117  0.0094  1.2452        0.0084 3554 1319
    cross  IS_2017_2022          d1.3 0.0329         0.1936           1.3000         4.5551  0.0546    0.0126  0.0096  1.3135        0.0093 3554 1319
    cross  IS_2017_2022          d1.4 0.0239         0.1827           1.4000         4.9055  0.0537    0.0115  0.0097  1.1877        0.0082 3554 1319
    cross  IS_2017_2022          d1.5 0.0200         0.1730           1.5000         5.2559  0.0541    0.0117  0.0098  1.2013        0.0084 3554 1319
    cross  IS_2017_2022         q0.25 0.6356         0.6482           0.1520         0.5309  0.0030   -0.0007  0.0041 -0.1759       -0.0039 3452 1280
    cross  IS_2017_2022          q0.4 0.5070         0.5380           0.2431         0.8696  0.0109   -0.0004  0.0053 -0.0744       -0.0036 3452 1280
    cross  IS_2017_2022          q0.5 0.4221         0.4744           0.3236         1.1344  0.0141    0.0001  0.0060  0.0203       -0.0031 3452 1280
    cross  IS_2017_2022          q0.6 0.3398         0.4187           0.4086         1.4380  0.0224    0.0022  0.0068  0.3238       -0.0010 3452 1280
    cross  IS_2017_2022         q0.75 0.2129         0.3351           0.5945         2.0989  0.0433    0.0089  0.0081  1.1021        0.0057 3452 1280
    cross  IS_2017_2022 hold_to_close    NaN            NaN              NaN            NaN  0.0466    0.0086  0.0098  0.8824        0.0054 3554 1319
    cross  IS_2017_2022    ratchet-v1    NaN            NaN              NaN            NaN  0.0500    0.0096  0.0091  1.0539        0.0063 3554 1319
    cross OOS_2023_2026      brief_T1 0.2748         0.4009           0.4856         1.5161  0.0337    0.0087  0.0092  0.9411        0.0067 2445  911
    cross OOS_2023_2026          d0.1 0.7509         0.7582           0.1000         0.3000  0.0046    0.0031  0.0039  0.7996        0.0011 2445  911
    cross OOS_2023_2026          d0.2 0.5906         0.6180           0.2000         0.6000  0.0098    0.0044  0.0057  0.7735        0.0025 2445  911
    cross OOS_2023_2026          d0.3 0.4593         0.5241           0.3000         0.9000  0.0063    0.0035  0.0071  0.4856        0.0015 2445  911
    cross OOS_2023_2026          d0.4 0.3521         0.4560           0.4000         1.2000  0.0094    0.0024  0.0082  0.2968        0.0005 2445  911
    cross OOS_2023_2026          d0.5 0.2724         0.4041           0.5000         1.5000  0.0158    0.0057  0.0091  0.6288        0.0038 2445  911
    cross OOS_2023_2026          d0.6 0.2061         0.3632           0.6000         1.8000  0.0270    0.0096  0.0097  0.9867        0.0077 2445  911
    cross OOS_2023_2026          d0.7 0.1595         0.3299           0.7000         2.1000  0.0410    0.0136  0.0102  1.3231        0.0116 2445  911
    cross OOS_2023_2026          d0.8 0.1178         0.3024           0.8000         2.4000  0.0432    0.0154  0.0106  1.4498        0.0135 2445  911
    cross OOS_2023_2026          d0.9 0.0883         0.2792           0.9000         2.7000  0.0457    0.0162  0.0109  1.4813        0.0143 2445  911
    cross OOS_2023_2026          d1.0 0.0683         0.2593           1.0000         3.0000  0.0472    0.0169  0.0112  1.5083        0.0149 2445  911
    cross OOS_2023_2026          d1.1 0.0515         0.2421           1.1000         3.3000  0.0509    0.0180  0.0114  1.5842        0.0161 2445  911
    cross OOS_2023_2026          d1.2 0.0384         0.2271           1.2000         3.6000  0.0498    0.0176  0.0115  1.5305        0.0157 2445  911
    cross OOS_2023_2026          d1.3 0.0303         0.2139           1.3000         3.9000  0.0501    0.0186  0.0116  1.5977        0.0167 2445  911
    cross OOS_2023_2026          d1.4 0.0254         0.2021           1.4000         4.2000  0.0505    0.0190  0.0117  1.6173        0.0170 2445  911
    cross OOS_2023_2026          d1.5 0.0204         0.1916           1.5000         4.5000  0.0500    0.0195  0.0118  1.6516        0.0176 2445  911
    cross OOS_2023_2026         q0.25 0.6618         0.6797           0.1502         0.4497  0.0011    0.0020  0.0049  0.4072        0.0001 2445  911
    cross OOS_2023_2026          q0.4 0.5297         0.5670           0.2505         0.7524  0.0181    0.0074  0.0064  1.1485        0.0054 2445  911
    cross OOS_2023_2026          q0.5 0.4364         0.5104           0.3160         0.9551  0.0040    0.0015  0.0073  0.2025       -0.0005 2445  911
    cross OOS_2023_2026          q0.6 0.3501         0.4557           0.3978         1.2023  0.0062    0.0019  0.0082  0.2264       -0.0001 2445  911
    cross OOS_2023_2026         q0.75 0.2258         0.3740           0.5677         1.7110  0.0276    0.0102  0.0095  1.0651        0.0082 2445  911
    cross OOS_2023_2026 hold_to_close    NaN            NaN              NaN            NaN  0.0519    0.0207  0.0126  1.6402        0.0188 2445  911
    cross OOS_2023_2026    ratchet-v1    NaN            NaN              NaN            NaN  0.0552    0.0196  0.0119  1.6532        0.0177 2445  911
```

## H3. Walk-forward target choice (`h3_walk_forward.csv`)
```
      pop                 rule           period  atr_mean  atr_se   atr_z  r_mean   r_se     r_z  atr_net_mean  atr_net_se  atr_net_z    n    N  reach
confirmed        wf_atr_target     WF_2018_2026    0.0238  0.0105  2.2734  0.0673 0.0270  2.4905        0.0215      0.0105     2.0486 3374 1829 0.0282
confirmed   wf_quantile_target     WF_2018_2026    0.0128  0.0086  1.4965  0.0386 0.0229  1.6837        0.0105      0.0086     1.2219 3374 1829 0.2582
confirmed             brief_T1     WF_2018_2026    0.0047  0.0077  0.6055  0.0215 0.0208  1.0330        0.0023      0.0077     0.2992 3374 1829 0.3450
confirmed        hold_to_close     WF_2018_2026    0.0241  0.0109  2.2063  0.0657 0.0275  2.3880        0.0218      0.0109     1.9909 3374 1829    NaN
confirmed           ratchet-v1     WF_2018_2026    0.0173  0.0098  1.7665  0.0544 0.0257  2.1203        0.0150      0.0098     1.5263 3374 1829    NaN
confirmed      wf_atr_minus_T1     WF_2018_2026    0.0192  0.0057  3.3703  0.0458 0.0136  3.3577           NaN         NaN        NaN 3374 1829    NaN
confirmed wf_quantile_minus_T1     WF_2018_2026    0.0082  0.0035  2.3314  0.0171 0.0092  1.8610           NaN         NaN        NaN 3374 1829    NaN
confirmed    wf_atr_minus_hold     WF_2018_2026   -0.0003  0.0023 -0.1339  0.0016 0.0045  0.3608           NaN         NaN        NaN 3374 1829    NaN
confirmed wf_atr_minus_ratchet     WF_2018_2026    0.0065  0.0041  1.5758  0.0129 0.0084  1.5347           NaN         NaN        NaN 3374 1829    NaN
confirmed        wf_atr_target WF_OOS_2023_2026    0.0299  0.0153  1.9491  0.0765 0.0378  2.0218        0.0280      0.0153     1.8244 1514  813 0.0357
confirmed   wf_quantile_target WF_OOS_2023_2026    0.0198  0.0130  1.5280  0.0557 0.0328  1.7000        0.0179      0.0130     1.3807 1514  813 0.2365
confirmed             brief_T1 WF_OOS_2023_2026    0.0152  0.0118  1.2876  0.0480 0.0307  1.5654        0.0133      0.0118     1.1262 1514  813 0.3474
confirmed        hold_to_close WF_OOS_2023_2026    0.0329  0.0167  1.9748  0.0775 0.0394  1.9705        0.0310      0.0167     1.8601 1514  813    NaN
confirmed           ratchet-v1 WF_OOS_2023_2026    0.0293  0.0155  1.8919  0.0766 0.0376  2.0368        0.0273      0.0155     1.7683 1514  813    NaN
confirmed      wf_atr_minus_T1 WF_OOS_2023_2026    0.0146  0.0077  1.8958  0.0285 0.0182  1.5659           NaN         NaN        NaN 1514  813    NaN
confirmed wf_quantile_minus_T1 WF_OOS_2023_2026    0.0046  0.0053  0.8655  0.0077 0.0120  0.6406           NaN         NaN        NaN 1514  813    NaN
confirmed    wf_atr_minus_hold WF_OOS_2023_2026   -0.0030  0.0046 -0.6618 -0.0010 0.0089 -0.1166           NaN         NaN        NaN 1514  813    NaN
confirmed wf_atr_minus_ratchet WF_OOS_2023_2026    0.0006  0.0065  0.0923 -0.0001 0.0125 -0.0085           NaN         NaN        NaN 1514  813    NaN
    cross        wf_atr_target     WF_2018_2026    0.0147  0.0075  1.9504  0.0552 0.0247  2.2369        0.0123      0.0075     1.6322 5568 2078 0.0363
    cross   wf_quantile_target     WF_2018_2026    0.0103  0.0063  1.6269  0.0390 0.0211  1.8483        0.0079      0.0063     1.2488 5568 2078 0.2198
    cross             brief_T1     WF_2018_2026    0.0036  0.0059  0.6170  0.0250 0.0196  1.2780        0.0012      0.0059     0.2103 5568 2078 0.2732
    cross        hold_to_close     WF_2018_2026    0.0150  0.0081  1.8676  0.0560 0.0255  2.1949        0.0126      0.0081     1.5696 5568 2078    NaN
    cross           ratchet-v1     WF_2018_2026    0.0141  0.0075  1.8826  0.0568 0.0242  2.3445        0.0117      0.0075     1.5623 5568 2078    NaN
    cross      wf_atr_minus_T1     WF_2018_2026    0.0111  0.0037  2.9886  0.0302 0.0120  2.5117           NaN         NaN        NaN 5568 2078    NaN
    cross wf_quantile_minus_T1     WF_2018_2026    0.0067  0.0025  2.7248  0.0140 0.0082  1.7119           NaN         NaN        NaN 5568 2078    NaN
    cross    wf_atr_minus_hold     WF_2018_2026   -0.0003  0.0023 -0.1445 -0.0007 0.0058 -0.1299           NaN         NaN        NaN 5568 2078    NaN
    cross wf_atr_minus_ratchet     WF_2018_2026    0.0006  0.0025  0.2392 -0.0016 0.0069 -0.2384           NaN         NaN        NaN 5568 2078    NaN
    cross        wf_atr_target WF_OOS_2023_2026    0.0175  0.0115  1.5170  0.0477 0.0354  1.3486        0.0156      0.0115     1.3494 2445  911 0.0339
    cross   wf_quantile_target WF_OOS_2023_2026    0.0102  0.0095  1.0651  0.0276 0.0297  0.9302        0.0082      0.0095     0.8623 2445  911 0.2258
    cross             brief_T1 WF_OOS_2023_2026    0.0087  0.0092  0.9411  0.0337 0.0291  1.1600        0.0067      0.0092     0.7309 2445  911 0.2748
    cross        hold_to_close WF_OOS_2023_2026    0.0207  0.0126  1.6402  0.0519 0.0371  1.3985        0.0188      0.0126     1.4870 2445  911    NaN
    cross           ratchet-v1 WF_OOS_2023_2026    0.0196  0.0119  1.6532  0.0552 0.0355  1.5546        0.0177      0.0119     1.4902 2445  911    NaN
    cross      wf_atr_minus_T1 WF_OOS_2023_2026    0.0088  0.0053  1.6585  0.0140 0.0165  0.8494           NaN         NaN        NaN 2445  911    NaN
    cross wf_quantile_minus_T1 WF_OOS_2023_2026    0.0015  0.0037  0.4103 -0.0061 0.0109 -0.5565           NaN         NaN        NaN 2445  911    NaN
    cross    wf_atr_minus_hold WF_OOS_2023_2026   -0.0032  0.0040 -0.8091 -0.0042 0.0106 -0.3930           NaN         NaN        NaN 2445  911    NaN
    cross wf_atr_minus_ratchet WF_OOS_2023_2026   -0.0021  0.0040 -0.5308 -0.0075 0.0106 -0.7066           NaN         NaN        NaN 2445  911    NaN
```

## H3. Brief targets against the favourable-excursion distribution (`h3_target_reachability.csv`)
```
      pop        period target    n  median_dist_atr  mfe_p50_atr  mfe_p75_atr  share_beyond_trailing_p75  n_trailing  share_beyond_pooled_p75  share_beyond_trailing_p50  reached_by_close_no_stop  reached_before_stop
confirmed  IS_2017_2022     T1 2077            0.413        0.337        0.597                      0.287        1977                    0.286                      0.648                     0.373                0.347
confirmed  IS_2017_2022     T2 1418            0.990        0.337        0.597                      0.906        1346                    0.906                      0.999                     0.115                0.104
confirmed  IS_2017_2022     T3  730            1.433        0.337        0.597                      0.999         685                    0.999                      1.000                     0.044                0.038
confirmed OOS_2023_2026     T1 1514            0.428        0.309        0.576                      0.322        1514                    0.324                      0.700                     0.369                0.347
confirmed OOS_2023_2026     T2  981            0.953        0.309        0.576                      0.916         981                    0.915                      0.999                     0.102                0.094
confirmed OOS_2023_2026     T3  414            1.351        0.309        0.576                      1.000         414                    1.000                      1.000                     0.041                0.036
confirmed           all     T1 3591            0.420        0.325        0.587                      0.302        3491                    0.302                      0.671                     0.371                0.347
confirmed           all     T2 2399            0.978        0.325        0.587                      0.910        2327                    0.915                      0.999                     0.110                0.100
confirmed           all     T3 1144            1.402        0.325        0.587                      0.999        1099                    0.999                      1.000                     0.043                0.038
    cross  IS_2017_2022     T1 3554            0.468        0.325        0.593                      0.332        3452                    0.340                      0.798                     0.313                0.268
    cross  IS_2017_2022     T2 2498            1.050        0.325        0.593                      0.968        2420                    0.972                      1.000                     0.092                0.076
    cross  IS_2017_2022     T3 1315            1.545        0.325        0.593                      1.000        1264                    1.000                      1.000                     0.030                0.023
    cross OOS_2023_2026     T1 2445            0.486        0.318        0.570                      0.380        2445                    0.382                      0.818                     0.308                0.275
    cross OOS_2023_2026     T2 1595            1.022        0.318        0.570                      0.976        1595                    0.978                      1.000                     0.083                0.075
    cross OOS_2023_2026     T3  689            1.420        0.318        0.570                      1.000         689                    1.000                      1.000                     0.035                0.030
    cross           all     T1 5999            0.473        0.322        0.583                      0.352        5897                    0.359                      0.806                     0.311                0.271
    cross           all     T2 4093            1.037        0.322        0.583                      0.971        4015                    0.976                      1.000                     0.088                0.075
    cross           all     T3 2004            1.489        0.322        0.583                      1.000        1953                    1.000                      1.000                     0.032                0.025
```

## H4. Context splits with at least 50 OOS trades: IS, OOS and walk-forward sign stability, ATR (`h4_sign_stability.csv`)
```
      pop       split              group horizon  is_mean    is_z  is_n  oos_mean  oos_se   oos_z  oos_n  oos_N  years_positive  years_with_10plus  wf_sign_agree  wf_years_tested
confirmed time_bucket        09:30-09:35      30   0.0091  0.8422   729   -0.0053  0.0132 -0.4005    479    378               6                 10              5                8
confirmed time_bucket        09:30-09:35      60   0.0201  1.4643   729    0.0102  0.0180  0.5650    479    378               8                 10              6                8
confirmed time_bucket        09:30-09:35   close   0.0173  0.6160   729    0.0442  0.0308  1.4351    479    378               7                 10              5                8
confirmed time_bucket        09:36-09:45      30   0.0026  0.2552   612   -0.0059  0.0149 -0.3963    371    295               3                 10              3                8
confirmed time_bucket        09:36-09:45      60   0.0017  0.1241   612    0.0126  0.0189  0.6658    371    295               6                 10              4                8
confirmed time_bucket        09:36-09:45   close  -0.0202 -0.7587   612    0.0161  0.0418  0.3851    371    295               6                 10              2                8
confirmed time_bucket        09:46-10:00      30  -0.0166 -1.4007   386    0.0082  0.0149  0.5468    295    240               5                 10              4                8
confirmed time_bucket        09:46-10:00      60  -0.0132 -0.7631   386    0.0192  0.0188  1.0174    295    240               4                 10              3                8
confirmed time_bucket        09:46-10:00   close   0.0236  0.6805   386    0.0710  0.0404  1.7578    295    240               8                 10              7                8
confirmed time_bucket        10:01-10:30      30   0.0072  0.5866   282    0.0118  0.0125  0.9440    292    239               5                 10              4                8
confirmed time_bucket        10:01-10:30      60  -0.0074 -0.4190   282    0.0012  0.0165  0.0758    292    239               6                 10              3                8
confirmed time_bucket        10:01-10:30   close   0.0187  0.4617   282   -0.0073  0.0315 -0.2315    292    239               5                 10              2                8
confirmed time_bucket        10:31-11:30      30  -0.0068 -0.2203    68   -0.0036  0.0171 -0.2108     77     65               3                  8              1                6
confirmed time_bucket        10:31-11:30      60  -0.0228 -0.6202    68    0.0221  0.0279  0.7940     77     65               5                  8              2                6
confirmed time_bucket        10:31-11:30   close   0.0064  0.0524    68    0.0084  0.0536  0.1559     77     65               4                  8              2                6
confirmed   trig_type premarket_high_low      30   0.0017  0.2810  1947    0.0010  0.0070  0.1458   1508    812               6                 10              4                8
confirmed   trig_type premarket_high_low      60   0.0027  0.3433  1947    0.0120  0.0095  1.2689   1508    812               7                 10              5                8
confirmed   trig_type premarket_high_low   close   0.0098  0.5699  1947    0.0311  0.0191  1.6271   1508    812               8                 10              6                8
confirmed      symbol                IWM      30  -0.0108 -1.2069   664   -0.0056  0.0102 -0.5451    535    535               2                 10              6                8
confirmed      symbol                IWM      60  -0.0054 -0.4596   664    0.0035  0.0133  0.2649    535    535               4                 10              4                8
confirmed      symbol                IWM   close  -0.0174 -0.8162   664    0.0085  0.0237  0.3611    535    535               5                 10              4                8
confirmed      symbol                QQQ      30   0.0078  0.9862   796   -0.0032  0.0107 -0.2947    518    518               5                 10              4                8
confirmed      symbol                QQQ      60   0.0110  1.0015   796    0.0138  0.0137  1.0073    518    518               8                 10              6                8
confirmed      symbol                QQQ   close   0.0267  1.2904   796    0.0470  0.0247  1.9011    518    518               9                 10              7                8
confirmed      symbol                SPY      30   0.0069  0.8297   617    0.0118  0.0103  1.1479    461    461               8                 10              6                8
confirmed      symbol                SPY      60   0.0028  0.2467   617    0.0179  0.0136  1.3205    461    461               7                 10              5                8
confirmed      symbol                SPY   close   0.0086  0.3438   617    0.0384  0.0280  1.3707    461    461               7                 10              6                8
confirmed        side               CALL      30   0.0039  0.4778   966   -0.0059  0.0097 -0.6047    719    456               3                 10              2                8
confirmed        side               CALL      60   0.0082  0.7152   966    0.0038  0.0131  0.2903    719    456               4                 10              3                8
confirmed        side               CALL   close  -0.0022 -0.0925   966    0.0225  0.0279  0.8068    719    456               7                 10              4                8
confirmed        side                PUT      30  -0.0004 -0.0396  1111    0.0064  0.0109  0.5842    795    509               7                 10              4                8
confirmed        side                PUT      60  -0.0009 -0.0778  1111    0.0183  0.0147  1.2455    795    509               8                 10              4                8
confirmed        side                PUT   close   0.0154  0.6101  1111    0.0382  0.0281  1.3608    795    509               8                 10              6                8
    cross time_bucket        09:30-09:35      30   0.0028  0.3738  1582   -0.0014  0.0104 -0.1324   1002    643               4                 10              2                8
    cross time_bucket        09:30-09:35      60   0.0061  0.6316  1582    0.0038  0.0134  0.2828   1002    643               6                 10              5                8
    cross time_bucket        09:30-09:35   close   0.0060  0.3213  1582   -0.0006  0.0245 -0.0242   1002    643               5                 10              1                8
    cross time_bucket        09:36-09:45      30  -0.0114 -1.0598   603   -0.0011  0.0139 -0.0826    382    297               3                 10              5                8
    cross time_bucket        09:36-09:45      60  -0.0066 -0.4745   603    0.0087  0.0184  0.4740    382    297               6                 10              0                8
    cross time_bucket        09:36-09:45   close  -0.0074 -0.2681   603    0.0470  0.0334  1.4077    382    297               6                 10              2                8
    cross time_bucket        09:46-10:00      30   0.0109  0.9745   468    0.0112  0.0137  0.8180    356    285               7                 10              6                8
    cross time_bucket        09:46-10:00      60   0.0092  0.5782   468    0.0227  0.0172  1.3167    356    285               6                 10              3                8
    cross time_bucket        09:46-10:00   close   0.0293  0.9770   468    0.0231  0.0311  0.7415    356    285               7                 10              5                8
    cross time_bucket        10:01-10:30      30  -0.0059 -0.5543   469    0.0135  0.0114  1.1776    365    292               5                 10              4                8
    cross time_bucket        10:01-10:30      60  -0.0034 -0.2478   469    0.0142  0.0146  0.9716    365    292               6                 10              3                8
    cross time_bucket        10:01-10:30   close  -0.0314 -1.0464   469    0.0338  0.0296  1.1425    365    292               4                 10              3                8
    cross time_bucket        10:31-11:30      30  -0.0007 -0.0670   432    0.0217  0.0139  1.5698    340    251               7                 10              4                8
    cross time_bucket        10:31-11:30      60   0.0007  0.0551   432    0.0370  0.0187  1.9812    340    251               6                 10              4                8
    cross time_bucket        10:31-11:30   close   0.0016  0.0530   432   -0.0012  0.0371 -0.0312    340    251               5                 10              4                8
    cross   trig_type premarket_high_low      30  -0.0018 -0.3772  3328    0.0063  0.0059  1.0738   2430    909               6                 10              2                8
    cross   trig_type premarket_high_low      60  -0.0002 -0.0354  3328    0.0140  0.0075  1.8714   2430    909               7                 10              4                8
    cross   trig_type premarket_high_low   close  -0.0001 -0.0076  3328    0.0153  0.0128  1.1971   2430    909               9                 10              5                8
    cross      symbol                IWM      30  -0.0005 -0.0764  1223   -0.0029  0.0079 -0.3611    915    746               3                 10              3                8
    cross      symbol                IWM      60  -0.0016 -0.2030  1223    0.0060  0.0096  0.6226    915    746               4                 10              1                8
    cross      symbol                IWM   close  -0.0114 -0.8910  1223    0.0051  0.0151  0.3337    915    746               5                 10              5                8
    cross      symbol                QQQ      30   0.0024  0.3847  1314    0.0059  0.0086  0.6940    796    699               5                 10              3                8
    cross      symbol                QQQ      60   0.0070  0.8573  1314    0.0114  0.0109  1.0408    796    699               7                 10              5                8
    cross      symbol                QQQ   close   0.0171  1.2396  1314    0.0261  0.0188  1.3903    796    699               7                 10              5                8
    cross      symbol                SPY      30  -0.0029 -0.4385  1017    0.0169  0.0084  2.0149    734    653               7                 10              3                8
    cross      symbol                SPY      60   0.0015  0.1750  1017    0.0251  0.0108  2.3310    734    653               8                 10              5                8
    cross      symbol                SPY   close  -0.0039 -0.2403  1017    0.0165  0.0191  0.8602    734    653               7                 10              4                8
    cross        side               CALL      30  -0.0014 -0.2019  1581    0.0061  0.0079  0.7755   1124    634               5                 10              2                8
    cross        side               CALL      60   0.0047  0.5144  1581    0.0131  0.0106  1.2288   1124    634               6                 10              5                8
    cross        side               CALL   close  -0.0217 -1.1219  1581    0.0112  0.0226  0.4955   1124    634               6                 10              3                8
    cross        side                PUT      30   0.0009  0.1335  1973    0.0058  0.0091  0.6342   1321    697               5                 10              2                8
    cross        side                PUT      60   0.0006  0.0673  1973    0.0138  0.0123  1.1278   1321    697               6                 10              4                8
    cross        side                PUT   close   0.0197  1.0398  1973    0.0189  0.0230  0.8191   1321    697               6                 10              4                8
```

## H5. Excursion summary (`h5_excursion_summary.csv`)
```
                                           0              1          2             3              4      5
pop                                confirmed      confirmed  confirmed         cross          cross  cross
period                          IS_2017_2022  OOS_2023_2026        all  IS_2017_2022  OOS_2023_2026    all
n                                       2077           1514       3591          3554           2445   5999
N                                       1144            813       1957          1319            911   2230
stop_rate                              0.443          0.371      0.413         0.528          0.463  0.501
t1_before_stop_rate                    0.347          0.347      0.347         0.268          0.275  0.271
neither_rate                           0.245           0.31      0.272         0.232          0.288  0.255
median_min_to_stop                      75.0           69.0       73.5          50.0           52.0   51.0
stopped_within_5min                    0.025           0.02      0.023         0.082          0.073  0.078
stopped_within_15min                   0.121          0.116      0.119         0.213          0.204   0.21
stopped_within_30min                   0.242          0.265      0.251         0.369           0.36  0.366
median_risk_atr                         0.36          0.414      0.384         0.285          0.333  0.304
median_t1_r                            1.218          1.099      1.167         1.697          1.516  1.613
median_t1_atr                          0.413          0.428       0.42         0.468          0.486  0.473
mfe_end_r_p50                          0.782          0.664      0.726         0.833          0.752  0.791
mfe_end_r_p75                          1.533           1.34      1.451         1.787          1.566  1.688
mfe_end_atr_p50                        0.292          0.285      0.288         0.254          0.271  0.261
mae_close_r_p50                       -0.849         -0.749     -0.804        -1.074         -0.918   -1.0
mae_close_atr_p50                     -0.321          -0.32     -0.321        -0.323         -0.311 -0.318
mae_close_atr_p75_worst               -0.601         -0.565     -0.582        -0.585         -0.555 -0.572
stopped_mfe_ge_0_5r                    0.353          0.286      0.328         0.422          0.365    0.4
stopped_mfe_ge_1r                      0.148          0.089      0.126         0.194          0.162  0.182
stopped_after_t1                       0.078          0.077      0.078         0.054          0.055  0.054
stopped_would_close_positive           0.179          0.178      0.179          0.23          0.212  0.223
stopped_would_close_above_stop         0.455          0.509      0.476          0.47          0.501  0.482
stopped_mean_close_r_no_stop          -1.151         -1.023     -1.102        -1.105         -1.061 -1.089
stopped_mean_close_atr_no_stop        -0.385         -0.387     -0.386          -0.3         -0.324 -0.309
stopped_mean_stop_atr                 -0.354         -0.382     -0.365        -0.286         -0.313 -0.296
not_stopped_mean_close_r               0.906          0.714      0.819         1.217          0.959  1.103
not_stopped_mean_close_atr             0.319          0.278        0.3         0.338          0.308  0.325
not_stopped_t1_reach                   0.561          0.507      0.537         0.508          0.465  0.489
not_stopped_mfe_ge_t1_share            0.561          0.507      0.537         0.508          0.465  0.489
```
## H5. Excursion quantiles (`h5_excursion_quantiles.csv`)
```
      pop        period                  measure    p10    p25    p50    p75    p90   mean    n
confirmed  IS_2017_2022         mfe_before_end_R  0.116  0.306  0.782  1.533  2.537  1.108 2077
confirmed  IS_2017_2022         mae_before_end_R -1.098 -1.032 -0.849 -0.346 -0.128 -0.714 2077
confirmed  IS_2017_2022   mfe_to_close_no_exit_R  0.162  0.394  0.900  1.633  2.718  1.225 2077
confirmed  IS_2017_2022   mae_to_close_no_exit_R -2.682 -1.677 -0.849 -0.346 -0.128 -1.225 2077
confirmed  IS_2017_2022 mfe_to_close_no_exit_ATR  0.059  0.151  0.337  0.597  0.906  0.432 2077
confirmed  IS_2017_2022 mae_to_close_no_exit_ATR -0.912 -0.601 -0.321 -0.134 -0.049 -0.421 2077
confirmed  IS_2017_2022            t1_distance_R  0.430  0.725  1.218  2.014  3.324  1.630 2077
confirmed  IS_2017_2022          t1_distance_ATR  0.214  0.285  0.413  0.642  1.055  0.534 2077
confirmed  IS_2017_2022                 risk_ATR  0.202  0.267  0.360  0.492  0.672  0.407 2077
confirmed OOS_2023_2026         mfe_before_end_R  0.114  0.299  0.664  1.340  2.299  1.010 1514
confirmed OOS_2023_2026         mae_before_end_R -1.083 -1.020 -0.749 -0.346 -0.111 -0.685 1514
confirmed OOS_2023_2026   mfe_to_close_no_exit_R  0.152  0.353  0.752  1.454  2.433  1.098 1514
confirmed OOS_2023_2026   mae_to_close_no_exit_R -2.349 -1.393 -0.749 -0.346 -0.111 -1.043 1514
confirmed OOS_2023_2026 mfe_to_close_no_exit_ATR  0.064  0.155  0.309  0.576  0.916  0.425 1514
confirmed OOS_2023_2026 mae_to_close_no_exit_ATR -0.830 -0.565 -0.320 -0.143 -0.053 -0.406 1514
confirmed OOS_2023_2026            t1_distance_R  0.412  0.665  1.099  1.776  2.818  1.447 1514
confirmed OOS_2023_2026          t1_distance_ATR  0.221  0.291  0.428  0.678  1.031  0.530 1514
confirmed OOS_2023_2026                 risk_ATR  0.230  0.305  0.414  0.558  0.724  0.453 1514
    cross  IS_2017_2022         mfe_before_end_R  0.118  0.325  0.833  1.787  3.115  1.307 3554
    cross  IS_2017_2022         mae_before_end_R -1.145 -1.054 -1.000 -0.475 -0.225 -0.801 3554
    cross  IS_2017_2022   mfe_to_close_no_exit_R  0.198  0.497  1.083  2.108  3.500  1.584 3554
    cross  IS_2017_2022   mae_to_close_no_exit_R -3.413 -2.048 -1.074 -0.475 -0.225 -1.560 3554
    cross  IS_2017_2022 mfe_to_close_no_exit_ATR  0.062  0.150  0.325  0.593  0.920  0.430 3554
    cross  IS_2017_2022 mae_to_close_no_exit_ATR -0.907 -0.585 -0.323 -0.142 -0.069 -0.421 3554
    cross  IS_2017_2022            t1_distance_R  0.762  1.105  1.697  2.759  4.331  2.252 3554
    cross  IS_2017_2022          t1_distance_ATR  0.285  0.342  0.468  0.695  1.076  0.589 3554
    cross  IS_2017_2022                 risk_ATR  0.153  0.209  0.285  0.397  0.554  0.330 3554
    cross OOS_2023_2026         mfe_before_end_R  0.108  0.309  0.752  1.566  2.683  1.167 2445
    cross OOS_2023_2026         mae_before_end_R -1.124 -1.043 -0.918 -0.444 -0.212 -0.769 2445
    cross OOS_2023_2026   mfe_to_close_no_exit_R  0.176  0.429  0.927  1.836  2.947  1.347 2445
    cross OOS_2023_2026   mae_to_close_no_exit_R -2.939 -1.744 -0.918 -0.444 -0.212 -1.342 2445
    cross OOS_2023_2026 mfe_to_close_no_exit_ATR  0.062  0.149  0.318  0.570  0.879  0.420 2445
    cross OOS_2023_2026 mae_to_close_no_exit_ATR -0.880 -0.555 -0.311 -0.151 -0.075 -0.412 2445
    cross OOS_2023_2026            t1_distance_R  0.688  0.971  1.516  2.383  3.808  1.974 2445
    cross OOS_2023_2026          t1_distance_ATR  0.285  0.349  0.486  0.723  1.058  0.589 2445
    cross OOS_2023_2026                 risk_ATR  0.179  0.239  0.333  0.462  0.616  0.372 2445
```

## H5. Stop width grid, hold to the close (`h5_stop_width_grid.csv`)
```
      pop        period stop_width  stop_rate  atr_mean  atr_se   atr_z  r_mean  atr_net_mean    n    N
confirmed  IS_2017_2022      m0.25     0.8156    0.0217  0.0081  2.6793  0.0642        0.0186 2077 1144
confirmed  IS_2017_2022       m0.5     0.6697    0.0250  0.0112  2.2281  0.0831        0.0219 2077 1144
confirmed  IS_2017_2022      m0.75     0.5412    0.0255  0.0130  1.9615  0.0816        0.0223 2077 1144
confirmed  IS_2017_2022       m1.0     0.4429    0.0209  0.0139  1.4982  0.0616        0.0177 2077 1144
confirmed  IS_2017_2022      m1.25     0.3601    0.0182  0.0147  1.2325  0.0483        0.0150 2077 1144
confirmed  IS_2017_2022       m1.5     0.2889    0.0160  0.0154  1.0409  0.0441        0.0128 2077 1144
confirmed  IS_2017_2022       m2.0     0.1839    0.0119  0.0159  0.7463  0.0274        0.0087 2077 1144
confirmed  IS_2017_2022       m3.0     0.0794    0.0084  0.0164  0.5113  0.0133        0.0052 2077 1144
confirmed  IS_2017_2022       none     0.0000    0.0072  0.0167  0.4317 -0.0051        0.0041 2077 1144
confirmed OOS_2023_2026      m0.25     0.8118    0.0078  0.0111  0.7011  0.0185        0.0058 1514  813
confirmed OOS_2023_2026       m0.5     0.6506    0.0126  0.0140  0.8986  0.0255        0.0107 1514  813
confirmed OOS_2023_2026      m0.75     0.4980    0.0205  0.0154  1.3242  0.0459        0.0185 1514  813
confirmed OOS_2023_2026       m1.0     0.3712    0.0329  0.0167  1.9748  0.0775        0.0310 1514  813
confirmed OOS_2023_2026      m1.25     0.2913    0.0309  0.0175  1.7692  0.0721        0.0290 1514  813
confirmed OOS_2023_2026       m1.5     0.2180    0.0346  0.0176  1.9618  0.0778        0.0327 1514  813
confirmed OOS_2023_2026       m2.0     0.1314    0.0331  0.0180  1.8341  0.0741        0.0312 1514  813
confirmed OOS_2023_2026       m3.0     0.0522    0.0301  0.0187  1.6121  0.0685        0.0282 1514  813
confirmed OOS_2023_2026       none     0.0000    0.0308  0.0191  1.6089  0.0691        0.0289 1514  813
    cross  IS_2017_2022      m0.25     0.8844   -0.0043  0.0051 -0.8407 -0.0284       -0.0075 3554 1319
    cross  IS_2017_2022       m0.5     0.7372    0.0108  0.0077  1.3991  0.0384        0.0076 3554 1319
    cross  IS_2017_2022      m0.75     0.6199    0.0114  0.0089  1.2738  0.0585        0.0081 3554 1319
    cross  IS_2017_2022       m1.0     0.5279    0.0086  0.0098  0.8824  0.0466        0.0054 3554 1319
    cross  IS_2017_2022      m1.25     0.4429    0.0095  0.0103  0.9207  0.0518        0.0062 3554 1319
    cross  IS_2017_2022       m1.5     0.3754    0.0108  0.0106  1.0152  0.0580        0.0075 3554 1319
    cross  IS_2017_2022       m2.0     0.2594    0.0094  0.0110  0.8553  0.0524        0.0061 3554 1319
    cross  IS_2017_2022       m3.0     0.1317    0.0061  0.0108  0.5628  0.0298        0.0028 3554 1319
    cross  IS_2017_2022       none     0.0000    0.0013  0.0106  0.1226 -0.0091       -0.0020 3554 1319
    cross OOS_2023_2026      m0.25     0.8720   -0.0132  0.0061 -2.1814 -0.0568       -0.0152 2445  911
    cross OOS_2023_2026       m0.5     0.7231    0.0031  0.0097  0.3135 -0.0063        0.0011 2445  911
    cross OOS_2023_2026      m0.75     0.5759    0.0138  0.0116  1.1891  0.0277        0.0119 2445  911
    cross OOS_2023_2026       m1.0     0.4630    0.0207  0.0126  1.6402  0.0519        0.0188 2445  911
    cross OOS_2023_2026      m1.25     0.3771    0.0212  0.0134  1.5814  0.0571        0.0193 2445  911
    cross OOS_2023_2026       m1.5     0.3076    0.0203  0.0135  1.4995  0.0534        0.0183 2445  911
    cross OOS_2023_2026       m2.0     0.2029    0.0196  0.0135  1.4563  0.0490        0.0177 2445  911
    cross OOS_2023_2026       m3.0     0.0945    0.0167  0.0134  1.2451  0.0389        0.0148 2445  911
    cross OOS_2023_2026       none     0.0000    0.0153  0.0128  1.2029  0.0237        0.0134 2445  911
```

## H5. Stop width walk-forward (`h5_stop_width_walk_forward.csv`)
```
      pop                     rule           period  atr_mean  atr_se   atr_z  r_mean   r_se     r_z  atr_net_mean  atr_net_se  atr_net_z    n    N
confirmed            wf_stop_width     WF_2018_2026    0.0141  0.0111  1.2715  0.0266 0.0293  0.9079        0.0117      0.0111     1.0586 3374 1829
confirmed          structural_m1.0     WF_2018_2026    0.0241  0.0109  2.2063  0.0657 0.0275  2.3880        0.0218      0.0109     1.9909 3374 1829
confirmed      wf_minus_structural     WF_2018_2026   -0.0101  0.0039 -2.5719 -0.0390 0.0134 -2.9163           NaN         NaN        NaN 3374 1829
confirmed no_stop_minus_structural     WF_2018_2026   -0.0116  0.0063 -1.8553 -0.0520 0.0216 -2.4053           NaN         NaN        NaN 3374 1829
confirmed    m2.0_minus_structural     WF_2018_2026   -0.0057  0.0046 -1.2383 -0.0225 0.0135 -1.6597           NaN         NaN        NaN 3374 1829
confirmed    m0.5_minus_structural     WF_2018_2026   -0.0067  0.0053 -1.2610 -0.0119 0.0140 -0.8514           NaN         NaN        NaN 3374 1829
confirmed            wf_stop_width WF_OOS_2023_2026    0.0247  0.0161  1.5274  0.0562 0.0375  1.4975        0.0228      0.0161     1.4090 1514  813
confirmed          structural_m1.0 WF_OOS_2023_2026    0.0329  0.0167  1.9748  0.0775 0.0394  1.9705        0.0310      0.0167     1.8601 1514  813
confirmed      wf_minus_structural WF_OOS_2023_2026   -0.0082  0.0044 -1.8865 -0.0214 0.0116 -1.8416           NaN         NaN        NaN 1514  813
confirmed no_stop_minus_structural WF_OOS_2023_2026   -0.0021  0.0087 -0.2427 -0.0085 0.0269 -0.3155           NaN         NaN        NaN 1514  813
confirmed    m2.0_minus_structural WF_OOS_2023_2026    0.0002  0.0061  0.0321 -0.0035 0.0179 -0.1938           NaN         NaN        NaN 1514  813
confirmed    m0.5_minus_structural WF_OOS_2023_2026   -0.0203  0.0084 -2.4147 -0.0521 0.0219 -2.3748           NaN         NaN        NaN 1514  813
    cross            wf_stop_width     WF_2018_2026    0.0104  0.0080  1.2986  0.0346 0.0257  1.3450        0.0080      0.0080     0.9978 5568 2078
    cross          structural_m1.0     WF_2018_2026    0.0150  0.0081  1.8676  0.0560 0.0255  2.1949        0.0126      0.0081     1.5696 5568 2078
    cross      wf_minus_structural     WF_2018_2026   -0.0047  0.0035 -1.3542 -0.0213 0.0135 -1.5868           NaN         NaN        NaN 5568 2078
    cross no_stop_minus_structural     WF_2018_2026   -0.0094  0.0047 -2.0095 -0.0541 0.0209 -2.5876           NaN         NaN        NaN 5568 2078
    cross    m2.0_minus_structural     WF_2018_2026   -0.0014  0.0036 -0.3962 -0.0028 0.0135 -0.2101           NaN         NaN        NaN 5568 2078
    cross    m0.5_minus_structural     WF_2018_2026   -0.0063  0.0040 -1.5739 -0.0312 0.0141 -2.2138           NaN         NaN        NaN 5568 2078
    cross            wf_stop_width WF_OOS_2023_2026    0.0179  0.0132  1.3573  0.0429 0.0390  1.0994        0.0160      0.0132     1.2107 2445  911
    cross          structural_m1.0 WF_OOS_2023_2026    0.0207  0.0126  1.6402  0.0519 0.0371  1.3985        0.0188      0.0126     1.4870 2445  911
    cross      wf_minus_structural WF_OOS_2023_2026   -0.0028  0.0039 -0.7118 -0.0090 0.0143 -0.6284           NaN         NaN        NaN 2445  911
    cross no_stop_minus_structural WF_OOS_2023_2026   -0.0054  0.0066 -0.8156 -0.0282 0.0276 -1.0191           NaN         NaN        NaN 2445  911
    cross    m2.0_minus_structural WF_OOS_2023_2026   -0.0011  0.0047 -0.2306 -0.0028 0.0169 -0.1682           NaN         NaN        NaN 2445  911
    cross    m0.5_minus_structural WF_OOS_2023_2026   -0.0177  0.0066 -2.6791 -0.0582 0.0211 -2.7551           NaN         NaN        NaN 2445  911
```

## Mirror placebo: the same trade in the opposite direction (`h6_mirror_placebo.csv`)
```
      pop        period              measure    real  mirror    diff  diff_se  diff_z    n    N
confirmed  IS_2017_2022            stop_rate  0.4437  0.4597 -0.0159   0.0219 -0.7267 2071 1143
confirmed  IS_2017_2022 t1_reach_before_stop  0.3452  0.3428  0.0024   0.0191  0.1267 2071 1143
confirmed  IS_2017_2022    hold_to_close_atr  0.0210 -0.0016  0.0227   0.0242  0.9374 2071 1143
confirmed  IS_2017_2022          t1_exit_atr -0.0022  0.0000 -0.0022   0.0184 -0.1209 2071 1143
confirmed  IS_2017_2022      hold_to_close_R  0.0618  0.0062  0.0557   0.0630  0.8841 2071 1143
confirmed OOS_2023_2026            stop_rate  0.3727  0.3952 -0.0225   0.0243 -0.9271 1508  812
confirmed OOS_2023_2026 t1_reach_before_stop  0.3448  0.3369  0.0080   0.0223  0.3563 1508  812
confirmed OOS_2023_2026    hold_to_close_atr  0.0336 -0.0146  0.0482   0.0294  1.6403 1508  812
confirmed OOS_2023_2026          t1_exit_atr  0.0155 -0.0109  0.0264   0.0224  1.1755 1508  812
confirmed OOS_2023_2026      hold_to_close_R  0.0786 -0.0264  0.1050   0.0680  1.5424 1508  812
confirmed           all            stop_rate  0.4138  0.4325 -0.0187   0.0163 -1.1482 3579 1955
confirmed           all t1_reach_before_stop  0.3451  0.3403  0.0047   0.0145  0.3277 3579 1955
confirmed           all    hold_to_close_atr  0.0263 -0.0071  0.0334   0.0187  1.7890 3579 1955
confirmed           all          t1_exit_atr  0.0053 -0.0046  0.0098   0.0142  0.6910 3579 1955
confirmed           all      hold_to_close_R  0.0689 -0.0076  0.0764   0.0464  1.6489 3579 1955
    cross  IS_2017_2022            stop_rate  0.5256  0.5318 -0.0062   0.0155 -0.3982 3554 1319
    cross  IS_2017_2022 t1_reach_before_stop  0.2690  0.2662  0.0028   0.0134  0.2107 3554 1319
    cross  IS_2017_2022    hold_to_close_atr  0.0099  0.0053  0.0046   0.0149  0.3050 3554 1319
    cross  IS_2017_2022          t1_exit_atr -0.0008 -0.0001 -0.0007   0.0126 -0.0531 3554 1319
    cross  IS_2017_2022      hold_to_close_R  0.0567  0.0224  0.0344   0.0470  0.7302 3554 1319
    cross OOS_2023_2026            stop_rate  0.4618  0.4748 -0.0131   0.0188 -0.6961 2445  911
    cross OOS_2023_2026 t1_reach_before_stop  0.2757  0.2597  0.0160   0.0159  1.0063 2445  911
    cross OOS_2023_2026    hold_to_close_atr  0.0214 -0.0058  0.0272   0.0195  1.3940 2445  911
    cross OOS_2023_2026          t1_exit_atr  0.0094 -0.0042  0.0136   0.0167  0.8143 2445  911
    cross OOS_2023_2026      hold_to_close_R  0.0570 -0.0210  0.0780   0.0544  1.4342 2445  911
    cross           all            stop_rate  0.4996  0.5086 -0.0090   0.0120 -0.7514 5999 2230
    cross           all t1_reach_before_stop  0.2717  0.2635  0.0082   0.0102  0.7998 5999 2230
    cross           all    hold_to_close_atr  0.0146  0.0008  0.0138   0.0119  1.1591 5999 2230
    cross           all          t1_exit_atr  0.0034 -0.0018  0.0051   0.0101  0.5086 5999 2230
    cross           all      hold_to_close_R  0.0568  0.0047  0.0521   0.0356  1.4640 5999 2230
```

## Remaining move for trades still open h minutes after the fill (`h6_remaining_move.csv`)
```
      pop        period  minutes_after_fill  share_still_open  open_pnl_atr_now  remaining_atr_mean     se       z    n    N
confirmed  IS_2017_2022                   5            0.9923            0.0001              0.0227 0.0139  1.6410 2061 1141
confirmed OOS_2023_2026                   5            0.9954            0.0005              0.0336 0.0162  2.0744 1507  812
confirmed           all                   5            0.9936            0.0003              0.0273 0.0105  2.5957 3568 1953
confirmed  IS_2017_2022                  15            0.9538            0.0088              0.0260 0.0138  1.8800 1981 1113
confirmed OOS_2023_2026                  15            0.9643            0.0152              0.0288 0.0156  1.8461 1460  799
confirmed           all                  15            0.9582            0.0115              0.0272 0.0104  2.6263 3441 1912
confirmed  IS_2017_2022                  30            0.8950            0.0364              0.0207 0.0137  1.5059 1859 1075
confirmed OOS_2023_2026                  30            0.9055            0.0319              0.0354 0.0159  2.2219 1371  777
confirmed           all                  30            0.8995            0.0345              0.0269 0.0104  2.5891 3230 1852
confirmed  IS_2017_2022                  45            0.8483            0.0602              0.0182 0.0140  1.2969 1762 1043
confirmed OOS_2023_2026                  45            0.8639            0.0580              0.0308 0.0156  1.9767 1308  755
confirmed           all                  45            0.8549            0.0593              0.0236 0.0104  2.2593 3070 1798
confirmed  IS_2017_2022                  60            0.8137            0.0794              0.0176 0.0140  1.2614 1690 1016
confirmed OOS_2023_2026                  60            0.8342            0.0779              0.0269 0.0155  1.7337 1263  736
confirmed           all                  60            0.8223            0.0787              0.0216 0.0104  2.0789 2953 1752
confirmed  IS_2017_2022                  90            0.7482            0.1126              0.0234 0.0137  1.7038 1554  958
confirmed OOS_2023_2026                  90            0.7787            0.1040              0.0357 0.0152  2.3505 1179  703
confirmed           all                  90            0.7611            0.1089              0.0287 0.0102  2.8165 2733 1661
confirmed  IS_2017_2022                 120            0.7121            0.1413              0.0219 0.0130  1.6824 1479  922
confirmed OOS_2023_2026                 120            0.7536            0.1190              0.0378 0.0149  2.5378 1141  687
confirmed           all                 120            0.7296            0.1316              0.0288 0.0098  2.9409 2620 1609
confirmed  IS_2017_2022                 180            0.6630            0.1924              0.0115 0.0123  0.9292 1377  867
confirmed OOS_2023_2026                 180            0.7127            0.1585              0.0313 0.0134  2.3416 1079  658
confirmed           all                 180            0.6839            0.1775              0.0202 0.0091  2.2248 2456 1525
confirmed  IS_2017_2022                 240            0.6259            0.2261              0.0099 0.0108  0.9100 1300  828
confirmed OOS_2023_2026                 240            0.6810            0.1998              0.0167 0.0110  1.5125 1031  628
confirmed           all                 240            0.6491            0.2144              0.0129 0.0078  1.6589 2331 1456
confirmed  IS_2017_2022                 300            0.5797            0.2733              0.0002 0.0089  0.0257 1204  783
confirmed OOS_2023_2026                 300            0.6308            0.2505              0.0041 0.0086  0.4733  955  589
confirmed           all                 300            0.6012            0.2632              0.0019 0.0063  0.3079 2159 1372
    cross  IS_2017_2022                   5            0.9569            0.0078              0.0090 0.0098  0.9181 3401 1310
    cross OOS_2023_2026                   5            0.9661            0.0071              0.0211 0.0127  1.6687 2362  907
    cross           all                   5            0.9607            0.0075              0.0140 0.0078  1.7971 5763 2217
    cross  IS_2017_2022                  15            0.8875            0.0271              0.0092 0.0103  0.8923 3154 1295
    cross OOS_2023_2026                  15            0.9055            0.0312              0.0158 0.0126  1.2518 2214  894
    cross           all                  15            0.8948            0.0288              0.0119 0.0080  1.4926 5368 2189
    cross  IS_2017_2022                  30            0.8050            0.0566              0.0107 0.0105  1.0189 2861 1277
    cross OOS_2023_2026                  30            0.8335            0.0557              0.0198 0.0127  1.5656 2038  884
    cross           all                  30            0.8166            0.0562              0.0145 0.0081  1.7932 4899 2161
    cross  IS_2017_2022                  45            0.7544            0.0842              0.0072 0.0107  0.6695 2681 1260
    cross OOS_2023_2026                  45            0.7857            0.0810              0.0182 0.0127  1.4332 1921  873
    cross           all                  45            0.7671            0.0829              0.0118 0.0082  1.4377 4602 2133
    cross  IS_2017_2022                  60            0.7127            0.1058              0.0081 0.0110  0.7424 2533 1242
    cross OOS_2023_2026                  60            0.7493            0.1060              0.0134 0.0127  1.0580 1832  866
    cross           all                  60            0.7276            0.1059              0.0104 0.0083  1.2491 4365 2108
    cross  IS_2017_2022                  90            0.6539            0.1411              0.0112 0.0110  1.0172 2324 1212
    cross OOS_2023_2026                  90            0.6965            0.1351              0.0179 0.0126  1.4286 1703  853
    cross           all                  90            0.6713            0.1386              0.0141 0.0083  1.6966 4027 2065
    cross  IS_2017_2022                 120            0.6171            0.1694              0.0125 0.0104  1.1990 2193 1179
    cross OOS_2023_2026                 120            0.6667            0.1581              0.0175 0.0126  1.3853 1630  843
    cross           all                 120            0.6373            0.1646              0.0146 0.0080  1.8182 3823 2022
    cross  IS_2017_2022                 180            0.5675            0.2171              0.0075 0.0099  0.7596 2017 1123
    cross OOS_2023_2026                 180            0.6245            0.1932              0.0161 0.0112  1.4285 1527  813
    cross           all                 180            0.5908            0.2068              0.0112 0.0074  1.5077 3544 1936
    cross  IS_2017_2022                 240            0.5340            0.2507              0.0057 0.0088  0.6555 1898 1078
    cross OOS_2023_2026                 240            0.5873            0.2381              0.0067 0.0092  0.7281 1436  770
    cross           all                 240            0.5558            0.2453              0.0061 0.0064  0.9663 3334 1848
    cross  IS_2017_2022                 300            0.4679            0.3008              0.0013 0.0073  0.1820 1663  983
    cross OOS_2023_2026                 300            0.5219            0.2905             -0.0008 0.0073 -0.1125 1276  714
    cross           all                 300            0.4899            0.2963              0.0004 0.0052  0.0758 2939 1697
```

## Minutes from the fill to T1 (`h6_minutes_to_t1.csv`)
```
      pop        period  n_reached  p25  p50    p75   p90  share_within_30  share_within_60  share_within_120
confirmed  IS_2017_2022        715 23.0 58.0 147.00 288.0            0.324            0.506             0.685
confirmed OOS_2023_2026        520 21.0 60.5 160.00 253.4            0.331            0.500             0.667
    cross  IS_2017_2022        953 28.0 72.0 151.00 287.6            0.268            0.446             0.668
    cross OOS_2023_2026        672 29.0 69.0 168.25 267.9            0.272            0.454             0.652
```

## Census cards against the live 2026 legs (`h7_live_parity.csv`)
```
                    Unnamed: 0      value
                     live_legs 311.000000
      live_legs_on_census_days 225.000000
      matched_to_a_cross_trade 156.000000
        same_trigger_within_1c  13.000000
           same_stop_within_1c  17.000000
         same_trigger_and_stop   5.000000
           mo30_R_corr_on_same        NaN
mo30_R_median_abs_diff_on_same        NaN
              live_mo30_R_mean  -0.010398
          live_mo_close_R_mean  -0.049746
```

