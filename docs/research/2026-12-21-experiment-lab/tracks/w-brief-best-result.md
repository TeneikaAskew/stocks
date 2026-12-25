# w-brief-best: the best provable briefing, tested as one system (development window only)

Data: `bars_dev`, `maps_dev` (2017-01-03 to 2024-12-31). Nothing from 2025 or 2026 was read. Every brief trade is
the repo's `level_study.trades` command (production rules in `lib.playbook_rules`, clean touches); every cluster
trade is the repo's `level_study.clusters` command. Walk-forward test years are 2019 to 2024; 2017 to 2018 are
shown beside them. Money is net of a 1-cent round trip unless a column says gross. Standard errors are clustered
on the session date (all three tickers of a date together). ATR = the map's prior-session 14-day ATR.
About 10 variants were tried in this track (2 exits, re-entry, cluster leg, 3 score variants, 2 triggers, 1
ticker gate); the pm50 result survives a correction for that (z 4.5), nothing else here does.

## Verdict in five lines

1. **One ingredient reaches the bar on its own: the prior-month 50% cluster morning leg.** 187 trades in the test
   years, 61.5% reach the target, +0.37 R / +0.063 ATR per trade net, z 4.5, 6 of 6 years, all three tickers,
   not carried by a few sessions. It is the frozen primary rule.
2. **The card itself (production trigger, confirmed entry, structural stop, hold to the close) does not reach the
   bar**: +0.018 ATR per trade net, z 1.4, 4 of 6 test years, IWM negative, and all of its money sits in its best
   2% of sessions.
3. **Re-entry is positive but thin**: 52 second attempts in six years, +0.19 ATR each (z 2.1, 6 of 6 years), and
   9.3 of its 10.1 ATR come from five sessions.
4. **The take/skip score, used as the track asked (skip the lowest third), raises hit rate and not money.** Used
   the other way round (take only the top third) it separates money: +0.056 against +0.004 ATR per trade
   (difference z 2.07, 5 of 6 years). That is exploratory and frozen as a runner-up for the holdout to judge.
5. **Neither earlier/cleaner trigger changes money per trade.**

The combined system (card + re-entry + pm50 leg) is +0.025 ATR per trade net over 2,499 test-year trades, z 2.07,
positive in 6 of 6 years, but without its best 25 sessions it is -16 ATR: it passes the z test and fails the
"not carried by a handful of sessions" test. I would stake on the pm50 leg, not on the system as a whole.

## 1. Baseline: the card as production trades it (script `analyze.py`, tables `t1_*.csv`)

First attempts only. "Green" = R after cost above zero at the exit. "T1" = price reached the first target.
No-edge baseline for the score label (+0.25 ATR before the stop) is risk / (risk + 0.25) = 59.6%; the trades
score 55.3%, i.e. slightly below a driftless walk on that measure.

| Hold to close | trades | sessions | green | T1 | R net | ATR net | SE | z | total ATR | worst DD |
|---|---|---|---|---|---|---|---|---|---|---|
| 2017 | 217 | 128 | 39.6% | 38.2% | +0.088 | +0.047 | 0.049 | 1.0 | +10.2 | -4.6 |
| 2018 | 361 | 204 | 41.0% | 37.7% | +0.034 | +0.026 | 0.034 | 0.7 | +9.3 | -7.7 |
| 2019 | 341 | 185 | 42.2% | 35.5% | +0.047 | +0.025 | 0.034 | 0.7 | +8.6 | -5.0 |
| 2020 | 326 | 196 | 42.0% | 31.9% | +0.014 | -0.002 | 0.034 | -0.0 | -0.5 | -9.5 |
| 2021 | 388 | 216 | 44.3% | 36.6% | +0.043 | -0.002 | 0.029 | -0.1 | -0.6 | -11.1 |
| 2022 | 444 | 215 | 44.1% | 30.4% | +0.090 | +0.022 | 0.031 | 0.7 | +9.9 | -14.7 |
| 2023 | 393 | 210 | 47.6% | 34.6% | +0.083 | +0.039 | 0.026 | 1.5 | +15.4 | -5.1 |
| 2024 | 368 | 206 | 44.3% | 36.1% | +0.044 | +0.020 | 0.032 | 0.6 | +7.3 | -7.1 |
| **2017-2018 (in-sample era)** | 578 | 332 | 40.5% | 37.9% | +0.054 | +0.034 | 0.028 | 1.2 | +19.5 | -7.7 |
| **Test 2019-2024** | 2,260 | 1,228 | 44.2% | 34.1% | +0.056 | +0.018 | 0.013 | 1.4 | +39.9 | -23.0 |

- Ratchet instead of hold, test years: +0.047 R, +0.0145 ATR net (z 1.3), +32.8 ATR. The walk-forward choice
  (higher net ATR on prior years) picks hold in all six test years (`t1_exit_walkforward.csv`).
- By ticker, test years, hold: SPY +0.039 ATR (z 2.1), QQQ +0.024 (z 1.4), IWM -0.008 (z -0.5).
- Cost: 1 cent is 0.003 ATR per trade. Half a basis point each way is 0.007 ATR per trade (more than 1 cent on
  these prices) and leaves +0.0135 ATR per trade in the test years.
- Concentration: the test-year total is +39.9 ATR; without the best 25 sessions (2%) it is -32.0.

## 2. Re-entry after a losing first attempt (`--reentry after-losing-ratchet-v1`; `t2_*.csv`)

1,419 first attempts lost; 67 second attempts traded in 2017 to 2024 (992 never crossed again, 259 crossed after
11:30, 67 refused by the day-type filter's opposite print, 34 late and flat).

| | trades | green | R net | ATR net | SE | z | total ATR |
|---|---|---|---|---|---|---|---|
| 2017-2018 | 15 | 20% | -0.48 | -0.048 | | | -0.7 |
| Test 2019-2024 | 52 | 55.8% | +0.711 | +0.195 | 0.094 | 2.1 | +10.1 |
| Dev 2017-2024 | 67 | 47.8% | +0.444 | +0.140 | 0.078 | 1.8 | +9.4 |

Positive in each of the six test years (5 to 14 trades a year). Walk-forward gate (switch it on when prior
years are positive with at least 10 trades): off in 2019, on from 2020, +8.5 ATR collected. Caveat: 9.3 of the
10.1 test-year ATR come from five sessions, so "supported, thin". It agrees with the prior study's +0.13 to
+0.34 R on a different trade set; it costs nothing to allow.

## 3. Prior-month 50% cluster, morning (repo `clusters`, next-open fill; `t3_*.csv`)

| | trades | sessions | green | R net | ATR net | SE | z | total ATR | worst DD |
|---|---|---|---|---|---|---|---|---|---|
| 2017 | 49 | 31 | 42.9% | -0.150 | -0.025 | 0.024 | -1.0 | -1.2 | -1.4 |
| 2018 | 30 | 21 | 53.3% | -0.031 | +0.021 | 0.038 | 0.5 | +0.6 | -0.7 |
| 2019 | 28 | 19 | 60.7% | +0.445 | +0.068 | 0.048 | 1.4 | +1.9 | -0.7 |
| 2020 | 34 | 19 | 55.9% | +0.212 | +0.053 | 0.029 | 1.8 | +1.8 | -0.4 |
| 2021 | 34 | 23 | 58.8% | +0.438 | +0.057 | 0.035 | 1.6 | +1.9 | -0.5 |
| 2022 | 35 | 24 | 57.1% | +0.134 | +0.029 | 0.029 | 1.0 | +1.0 | -0.6 |
| 2023 | 23 | 16 | 78.3% | +0.728 | +0.083 | 0.032 | 2.6 | +1.9 | -0.3 |
| 2024 | 33 | 21 | 63.6% | +0.382 | +0.100 | 0.034 | 2.9 | +3.3 | -0.2 |
| **2017-2018** | 79 | 52 | 46.8% | -0.105 | -0.007 | 0.021 | -0.4 | -0.6 | -1.4 |
| **Test 2019-2024** | 187 | 122 | 61.5% | +0.367 | +0.063 | 0.014 | 4.5 | +11.9 | -0.7 |
| Control: other clusters, morning, 2019-2024 | 6,119 | 1,410 | 45.6% | -0.007 | -0.001 | 0.003 | -0.3 | -4.1 | -31.8 |
| pm50 cluster after 11:00, 2019-2024 | 224 | 125 | 43.8% | -0.071 | -0.018 | 0.014 | -1.3 | -4.0 | -5.2 |

("Green" = R after cost above zero. In the test years the share of trades that reach the target is also 61.5%; the rest stop out or end at the close.)

- By ticker, test years: IWM 72 trades +0.055 ATR (z 2.8), QQQ 75 +0.057 (z 2.5), SPY 40 +0.091 (z 2.5).
- Not a handful of sessions: +11.9 ATR in total, +8.6 without the best 5 of 122 sessions; 62% of sessions green.
- Stop distance: median 0.16 ATR (quartiles 0.13 to 0.22). 1 cent is 0.028 R. Half a basis point each way
  leaves +0.060 ATR per trade.
- Walk-forward gate: off in 2019 (2017-2018 was flat), on from 2020; +10.0 ATR collected in 2020 to 2024.
- Honest caveats: (a) 2017-2018 shows nothing, so the effect is a 2019-onward fact; (b) the rule was found by the
  earlier study on data that included the holdout years, so the holdout confirms my freeze, not a blind
  discovery; (c) 31 trades a year; (d) fills at the stop price and the target price are assumed.

## 4. Take/skip score on the brief's trigger (`analyze.py`, `meta_extra.py`, `freeze_meta.py`; `t4_*.csv`)

Label chosen up front: price reaches fill + 0.25 daily ATR before the stop. 19 features known at the confirm
bar. HistGradientBoosting, fitted on years before the test year. The skip line for year Y is the lowest-third
line of the previous year's honest scores (model fitted before Y-1, scored on Y-1).

| Year | AUC in-sample | AUC out-of-sample |
|---|---|---|
| 2019 | 0.89 | 0.64 |
| 2020 | 0.86 | 0.56 |
| 2021 | 0.83 | 0.59 |
| 2022 | 0.81 | 0.52 |
| 2023 | 0.78 | 0.49 |
| 2024 | 0.76 | 0.57 |
| pooled 2019-2024 | 0.75 (full-dev fit on itself) | 0.564 |

**The track's question: does skipping the lowest third raise money per trade? No.**

| Out-of-sample 2019-2024 (first attempts + re-entries) | trades | label hit | green | R net | ATR net | z | total ATR |
|---|---|---|---|---|---|---|---|
| All | 2,312 | 55.3% | 44.5% | +0.070 | +0.0216 | 1.7 | +50.0 |
| Kept (score at or above the line) | 1,607 | 57.1% | 45.9% | +0.061 | +0.0218 | 1.4 | +35.0 |
| Skipped (lowest third) | 705 | 51.4% | 41.3% | +0.091 | +0.0214 | 1.3 | +15.1 |

Kept minus skipped: +0.0004 ATR per trade (session bootstrap SE 0.021, z 0.02). Hit rate rises 1.4 to 1.8
points; the skipped trades win less often but win bigger, so 15 ATR of total would be thrown away for nothing.
In-sample the same cut looks like +0.067 against -0.067 ATR: an overfit mirage, shown for contrast.

Two more variants (exploratory, `t4_meta_extra_variants.csv`):

| Variant | kept n | kept ATR net (z) | skipped ATR net | kept minus skipped (z) | kept beats all in |
|---|---|---|---|---|---|
| V2: take only the top third (line from the prior year) | 786 | +0.056 (2.3) | +0.004 | +0.052 (2.07) | 5 of 6 years |
| V3: money regressor, skip lowest third | 1,648 | +0.014 (1.0) | +0.041 | -0.026 (-1.2) | 2 of 6 years |

V2 is the only version with money in it: 50.4% green, +0.130 R, +44 of the +50 ATR in a third of the trades. It
is not just "wide stop" (the widest-stop third by a prior-year line earns +0.012 ATR, z 0.5). The top third has
a larger gap in the trade's direction, a stronger confirming close beyond the trigger and a wider premarket
range (`t4_meta_top_third_profile.csv`). It was the third variant tried and was chosen after looking at the
tercile table, so it is frozen as runner-up 2 and not claimed.

## 5. Trigger alternatives (`trigger_alts_build.py`, `trigger_alts_analyze.py`; `t5_*.csv`)

Both were run through the production rules by rewriting the map's trigger (stop and filter unchanged).

| Test 2019-2024, hold, net | trades | green | median entry minute | R net | ATR net | z | total ATR |
|---|---|---|---|---|---|---|---|
| Production trigger | 2,260 | 44.2% | 10 | +0.056 | +0.018 | 1.4 | +39.9 |
| 15-minute opening range when beyond the trigger | 1,912 | 49.9% | 30 | +0.065 | +0.020 | 1.4 | +38.0 |
| Production trigger, confluence sides only | 382 | 42.4% | 10 | -0.066 | -0.022 | -0.9 | -8.5 |
| Confluence trigger (nearer of premarket / prior-day extreme within 0.1 ATR) | 376 | 42.3% | 10 | -0.064 | -0.022 | -0.9 | -8.1 |

- Opening range: later and cleaner, 5.7 points more green trades, same money. Paired per session: -0.0015 ATR
  (z -0.13); better in 3 of 6 years. Does not earn a place. It is an honest way to raise the hit rate at no cost
  in money per trade if the owner values that, at 15% fewer trades.
- Confluence: 953 of the 1,848 confluence sides already have the brief trigger at the confluence level. Changing
  the others moves nothing (paired z +0.14). Sides with confluence lose under either trigger (not significant).

## 6. The combined system per year (`combined.py`; `combined_*.csv`, `concentration.csv`)

Frozen system = card first attempts + re-entries (hold to close, structural stop) + pm50 morning leg.

| Year | trades | sessions | green | first target reached | R net | ATR gross | ATR net | z | total ATR net | worst DD (ATR) |
|---|---|---|---|---|---|---|---|---|---|---|
| 2017 | 272 | 145 | 39.7% | 38.6% | +0.035 | +0.040 | +0.033 | 0.8 | +9.0 | -5.5 |
| 2018 | 400 | 206 | 41.5% | 38.8% | +0.016 | +0.027 | +0.023 | 0.7 | +9.2 | -7.7 |
| 2019 | 374 | 189 | 44.1% | 37.7% | +0.087 | +0.036 | +0.032 | 1.0 | +12.1 | -4.9 |
| 2020 | 367 | 200 | 43.3% | 34.6% | +0.075 | +0.014 | +0.011 | 0.3 | +4.2 | -9.3 |
| 2021 | 432 | 220 | 45.6% | 39.4% | +0.084 | +0.007 | +0.005 | 0.2 | +2.2 | -10.2 |
| 2022 | 488 | 217 | 45.3% | 32.4% | +0.106 | +0.031 | +0.029 | 1.0 | +14.2 | -14.6 |
| 2023 | 430 | 213 | 49.8% | 36.5% | +0.123 | +0.044 | +0.041 | 1.7 | +17.8 | -5.3 |
| 2024 | 408 | 211 | 45.8% | 38.2% | +0.074 | +0.030 | +0.028 | 0.9 | +11.4 | -7.0 |
| **2017-2018** | 672 | 351 | 40.8% | 38.7% | +0.024 | +0.032 | +0.027 | 1.1 | +18.2 | -7.7 |
| **Test 2019-2024** | 2,499 | 1,250 | 45.7% | 36.4% | +0.093 | +0.027 | +0.025 | 2.07 | +61.9 | -19.0 |

- Honest hit rate: 45.7% of trades end green after cost; 36.4% reach their first target. Neither is a "win rate"
  to print alone: the money is in the size of the winners.
- By rule, test years: card +0.018 ATR (z 1.4, +39.9), re-entry +0.195 (z 2.1, +10.1), pm50 +0.063 (z 4.5,
  +11.9). By ticker: SPY +0.043 (z 2.5), QQQ +0.032 (z 2.1), IWM +0.001 (z 0.1).
- Half a basis point each way instead of 1 cent: +0.021 ATR per trade.
- Walk-forward assembled (each ingredient on only after it earned it on earlier years): re-entry and pm50 on from
  2020; 2,466 trades, +0.024 ATR net, z 1.96, +58.4 ATR, 6 of 6 years (`combined_wf_by_year.csv`). With a
  walk-forward ticker gate on the card (IWM dropped in 2019, 2022, 2023, 2024): 1,944 trades, +0.029 ATR, z 2.18,
  +56.2 ATR, worst drawdown -14.1 (`combined_wf_gated_by_year.csv`). The score gate never switched itself on.
- **Concentration (`concentration.csv`).** System: +61.9 ATR in the test years; best 5 sessions +23.8; without
  the best 25 sessions (2%) -16.1; the median session is -0.09 ATR. pm50 alone: +11.9, +10.3 without its best
  2%. Re-entry: +10.1, +0.8 without its best 5. Card top-third score: +44.3, +7.7 without its best 2%.

## Product meaning: what I would ship, with the dev numbers

1. **Keep the card as it is and state its exit honestly.** Trigger, structural stop, T1 to T3 unchanged. Entry =
   first 5-minute close beyond the trigger by 11:30. Exit rule to print: "hold to the close; the targets are
   reference lines". Print "44% of these end green; 34% reach T1; average +0.02 ATR after cost, not proven
   (z 1.4)". Do not print a win rate that implies an edge.
2. **Allow one second attempt** after a losing first attempt, same trigger and stop: about 9 a year, +0.19 ATR
   each in the test years, thin evidence.
3. **Add a second trade type, the "prior-month 50% morning leg"** (the frozen primary rule): about 31 a year
   across the three tickers, 61% reach the target, +0.37 R / +0.06 ATR after cost, stop about 0.16 ATR.
   This is the only part with a provable edge on development data.
4. **Do not ship a take/skip gate.** A "strong setup" badge for the top third of the score is worth testing on
   the holdout (runner-up 2): +0.056 against +0.004 ATR per trade on development data, exploratory.
5. **Do not change the trigger.** The opening-range version only trades hit rate for frequency.

## Not run / limits

- Bars after the confirm bar are read only for outcomes. The score label uses raw highs and lows for the +0.25
  ATR touch and the ledger's clean-touch stop bar; a bad print could set a label, not a result.
- The pm50 leg and a card trade can be open on one ticker at once, sometimes in opposite directions; they are
  scored as independent trades (no netting, no sizing).
- Slippage beyond the 1-cent and half-basis-point figures is not modelled; the pm50 stop is tight, so stop
  slippage matters most there.
- The opening-range and confluence variants keep the map's stop and targets; no alternative stop was tried.
- `run_frozen.py` on 2023 to 2024 reproduces the dev tables for those years exactly (838 trades, +29.16 ATR net);
  its `meta_*` columns on that window are in-sample.
