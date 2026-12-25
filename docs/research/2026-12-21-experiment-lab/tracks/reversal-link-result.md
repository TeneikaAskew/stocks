# Track reversal-link: would connecting the brief's open positions to the signal monitor help?

**Short answer: no link is worth building as an exit rule or a gate.** Across ten years of brief trades and seven different
versions of the monitor's fire stream, exiting a brief trade when the monitor fires against it loses a little on average,
before T1 and (more per trade) after T1. Opposite fires do not predict stop-outs. A confirming fire does not make a better
entry. Price-only reversal signatures are no better. The reverse link (take a fire only when it agrees with an open brief
side) is flat over ten years; it looks positive in the live 2026 fires at 60 minutes, but that cell is not confirmed by the
replays and disappears when the brief's state is taken from the real filled legs. Everything below comes from the scripts in this folder; tables are at the end.

## What was built

- **Brief trades** (`build_trades.py`, 52 s): production 09:25 maps 2017-01-03 to 2026-11-18 (first card with a trigger: 2017-05-15), production trigger and structural
  stop, clipped regular-session 1-minute bars. Two entries: `cross` (first bar that touches the trigger, fill at the trigger or
  at the open if it opens beyond) and `conf` (first 5-minute close beyond the trigger, fill at the next open). Three exits: all
  out at T1, ratchet (stop to entry after T1, to T1 after T2, ...), hold to the close. Stop wins a bar that touches both.
  7,656 cross trades on 2,329 sessions and 6,856 confirmed trades on 2,299 sessions, each with entry, T1 and exit bar.
  Baseline: confirmed entry stops out 37.4%, reaches T1 30.7%, mean +0.038 R hold (z 2.0), +0.036 R ratchet, +0.009 R at T1.
- **Fire sets** (a fire is known at the close of its signal bar; every advisory exit fills at the NEXT bar's open):

| Name | What | Window | Fidelity to the live fires |
|---|---|---|---|
| `live` | the 3,506 real monitor fires | 2026-05-01 to 12-18 (maps end 11-18: 131 sessions of trades) | it is the real thing; small |
| `replay` | fires-track `fires.parquet`: production rules, first 5 signals per ticker-session | 2017 to 2026 | 37% of live fires reproduced within 1 minute (fires README; my own check 37% Jun to Dec); 95% of these fires are before 09:45 |
| `replaydir` | fires-track `signals_uncapped.parquet`, first 5 signals per direction per ticker-session (the "live-like" set the fires README recommends: live takes one direction per session) | 2017 to 2026 | 69% of live fires reproduced within 1 minute; 31% of its fires have a live twin |
| `replaycand` | fires-track uncapped signals thinned to run onsets (new run after a 5-minute gap), 09:30 to about 11:10 | 2017 to 2026 | 82% of Jun to Dec live fires reproduced within 1 minute (uncapped, before thinning) |
| `rawMR`, `rawMR4` | my own stream: mean-reversion entry conditions of `lib/strategies/mean_reversion.py` on every bar, all day, with the production indicator code (`gen_fires.py`), thinned to run onsets; `rawMR4` needs all four conditions | 2017 to 2026 | 81% of live fires reproduced within 1 minute, but it fires 169 times per ticker-session against 8 live |
| `cap5` | first five `rawMR` bars from 09:24 | 2017 to 2026 | 25% (Jun to Dec) |

  The fires track's READY flag appeared at 06:33 ET; I used its history as the main ten-year set and kept my own streams as
  cross-checks. **No set reproduces which signals the live monitor actually takes** (the direction gate reads the database), so
  the ten-year results are about the rules' signals, and `live` is the only exact sample.
- **Statistics**: one cluster = one session date (all three tickers). Delta = advisory outcome minus the do-nothing outcome on
  the same trade (0 when the advisory never acts), averaged over ALL trades. Walk-forward = choose on earlier years (quarters
  for `live`), score the next year; "do nothing" is always a choice.

## H1. Opposite fires as a stop-out advisory: NOT SUPPORTED

Exit at the next open after the first opposite fire (no fitting), confirmed entry, hold exit, R and ATR per trade:

| Fire set | Before T1: delta R (z) | delta ATR (z) | acted on | After T1: delta R (z) | R per acted trade | acted on |
|---|---|---|---|---|---|---|
| live (339 trades, 131 sessions) | -0.011 (-0.5) | -0.004 (-0.5) | 52 | -0.022 (-1.1) | -0.44 | 17 |
| replay (6,856 trades, 2,299 sessions) | -0.023 (-2.7) | -0.010 (-2.9) | 1,323 | -0.003 (-3.3) | -0.44 | 49 |
| replaydir | -0.021 (-2.2) | -0.008 (-2.3) | 1,722 | -0.004 (-2.9) | -0.36 | 66 |
| replaycand | -0.033 (-2.3) | -0.011 (-2.0) | 4,240 | -0.014 (-2.1) | -0.11 | 856 |
| rawMR | -0.031 (-1.9) | -0.010 (-1.7) | 5,776 | -0.021 (-2.2) | -0.07 | 1,998 |

- **Walk-forward** (K = first, second or third opposite fire within 15 minutes, chosen on earlier years): on `replay` the
  training years never show a positive K, so the rule chosen is "do nothing" in all nine test years. Where a K is chosen the
  out-of-sample result is zero or negative: `replaydir` before T1 -0.004 R per trade (z -0.9, 1 of 9 years positive),
  `replaycand` +0.000 (z 0.0), `rawMR` -0.007 (z -0.6), `live` 2026 Q3 to Q4 -0.025 (z -1.7). After T1 the out-of-sample
  cells are zero or negative in every set (the single positive one is +0.0001 R, z 0.2).
- **In-sample vs out-of-sample**: the best in-sample K averages +0.001 to +0.014 R in training and turns into +0.000 to -0.012 R
  out of sample (table H1-B).
- **Real legs, real fires** (`live_legs.py`: 213 filled 2026 brief legs, 86 sessions): first opposite fire before T1 +0.003 R
  per leg (z 0.1) on hold, -0.014 (z -0.4) on ratchet; after T1 -0.005 (z -0.2). Second fire within 15 minutes: -0.017 (z -0.5).
- **Why**: the monitor's rules are mean reversion. A PUT fire needs price above VWAP, RSI 50 to 75 and overbought StochRSI,
  which is what a working CALL breakout looks like. The advisory therefore mostly cuts trades that are going the right way.
  Before T1 46 to 60% of acted-on trades end better, but the ones that end worse are the runs past T1 where the money is.
- **Units and cost**: the result has the same sign in R and in ATR. An advisory exit replaces an exit, so it adds no round
  trip; the per-acted-trade loss is 3 to 45 cents a share before T1 and 57 to 216 cents after T1 on the live and capped sets.
- **The 2026-12-10 QQQ call** (`case_dec10.py`, from the live files; the lab bars stop on 12-07): filled 652.37 at 09:33, T1
  653.69 (0.16 R away) hit at 09:36, PUT fires at 09:37 (653.66, +0.16 R) and 09:38, +0.29 R five minutes after the fill,
  -0.17 R at 30 minutes, -2.41 R at the close (stop 644.08 = -1 R at 10:24). An exit on the 09:37 fire would have saved
  about 1.2 R that day. It is the exception: after-T1 exits on an opposite fire end worse 60 to 73% of the time on the live
  and capped sets and cost 0.34 to 0.44 R per acted trade.
- **One small positive, exploratory**: the second opposite fire within 15 minutes while the trade is under water before T1
  (`preU`): `replaydir` confirmed entry +0.006 R per trade (z 1.6; ATR +0.002, z 1.1), walk-forward +0.004 to +0.005 R
  (z 1.0 to 1.5, 7 of 9 years); cross entry about zero (z -0.2 to -1.2). One of roughly 2,000 advisory cells; not a result.

## H2. Do opposite fires predict the stop-out? NOT SUPPORTED (if anything the reverse)

- `live`: stop-out rate with vs without an opposite fire in the first 15 minutes (trades still open at minute 15): confirmed
  22.6% vs 26.8% (z -0.5), cross 33.3% vs 32.5% (z 0.2). 30 minutes: z -0.7 and 0.1.
- `replay` / `replaydir` raw numbers look like a signal for cross entries (+5.8 and +7.1 points, z 4.2 and 5.2). **That is an
  entry-time artefact**: those fires only exist in the first minutes of the session, so "a fire soon after entry" means
  "entered at the open", and early entries have the whole session in which to be stopped. Comparing trades entered in the
  same minute (`adjusted.py`) the sign flips: -3.0 points (z -2.2) and -2.6 points (z -1.9); also holding the sign of the
  open P&L fixed: -1.0 (z -0.8) and -0.9 (z -0.7). A fire goes with a HIGHER adjusted stop rate in only 2 to 4 of 10 years.
- `rawMR` (fires all day, no time artefact): an opposite fire in the first 15 minutes goes with FEWER stop-outs, 30.2% vs
  38.6% (z -6.9, confirmed entry), -4.2 points after the entry-time and P&L controls (z -3.6); lower in 8 to 9 of 10 years.

## H3. Confirming fire as an entry filter: NOT SUPPORTED

- Same-direction fire in the 15 minutes before entry vs none, hold exit: `replay` -0.026 R (z -0.5), `replaydir` -0.030
  (z -0.7), `replaycand` -0.021 (z -0.5), `rawMR` -0.013 (z -0.4); all |z| below 1.1 after the entry-time control.
  `live` confirmed entry shows +0.59 R (z 1.8) on 26 trades, +0.40 (z 1.3) after the control; cross entry -0.02 (z -0.1).
- An OPPOSITE fire shortly before entry looked good on raw numbers (`replaycand` confirmed +0.085 R, z 2.7); after the
  entry-time control it is +0.029 (z 0.9). Not a warning sign either.
- Walk-forward (best filter picked on earlier years, kept vs dropped next year): ten-year sets -0.09 to +0.05 R, largest
  positive z 1.6 (`replaycand` confirmed, ratchet), largest |z| 2.3 and negative (`rawMR4` cross); `live` -0.27 to +0.10
  (|z| at most 1.5). The filters picked are mostly "opposite fire before entry", the entry-time proxy above. No filter survives.

## H4. Reverse link (take a fire only with an open brief side): NOT SUPPORTED over ten years; live hint not robust

Markout in ATR from the next open, fire direction, fires with the brief (same-direction side triggered and not stopped) minus
fires against it:

| Fire set | 15 min (z) | 30 min (z) | 60 min (z) | to close (z) |
|---|---|---|---|---|
| live 2026 (1,083 fires, 86 sessions) | +0.007 (0.4) | +0.008 (0.3) | +0.063 (2.0) | +0.139 (2.0) |
| replay 2017 to 2026 (14,399 fires) | +0.003 (0.5) | +0.005 (0.4) | +0.002 (0.1) | +0.020 (0.7) |
| replaydir (32,805 fires) | +0.000 (0.1) | -0.001 (-0.1) | -0.000 (-0.0) | +0.014 (0.6) |
| rawMR (about 110,000 fires) | +0.002 (1.8) | +0.004 (1.9) | +0.005 (1.4) | +0.014 (1.2) |

  The live 60-minute number is driven by fires AGAINST an open brief side losing 0.049 ATR (z -2.6); it is +0.032 (z 0.7) in
  May to July and +0.101 (z 2.1) in August to November, positive in 5 of 7 months. The replays do not confirm it: by year the
  30-minute difference is positive in 4 of 10 years on `replay` and 5 of 10 on `replaydir`. At 15 and 30 minutes, the
  horizons the monitor trades, there is nothing in any set. Four horizons by seven sets were looked at.
- **Robustness of the live cell** (`h4_live_legs.py`, table H4-D): with the brief state taken from the REAL filled legs (open
  from the fill to the leg's own stop time; 612 fires on 71 sessions) the difference is -0.007 ATR at 15 minutes (z -0.3),
  -0.021 at 30 (z -0.5), -0.009 at 60 (z -0.1), +0.023 to the close (z 0.2); with burst sessions removed -0.067 at 60 minutes
  (z -0.8). With the map-based state and bursts removed it is +0.059 at 60 minutes (z 1.6). The sign depends on how the
  brief's state is reconstructed, so the live hint is not a finding.

## H5. Reversal without the monitor: NOT SUPPORTED

Ten years, confirmed entry, hold exit, before T1 (fixed rules): failed breakout (5-minute close back through the trigger within
15 minutes) -0.005 R per trade (z -0.6; 3,049 trades acted on, 63% of them end better, -1 cent a share); 2-up/2-down reversal bar
against the trade -0.031 R (z -2.1); any 5-minute 2-bar against the trade in the first 30 minutes -0.026 (z -1.8). Cross entry:
-0.015, -0.027, -0.027. Walk-forward (best signature or nothing, chosen on earlier years): -0.001 R (z -0.1) confirmed, -0.005
(z -0.5) cross, positive in 2 of 9 years. In the live window the failed breakout is +0.026 R (z 0.7; ATR +0.022, z 1.5) for the
confirmed entry and -0.045 (z -0.6) for cross. Compared on the same trades, the failed breakout is the least harmful advisory and
the opposite fire is no better than it; neither beats holding.

## Which link is worth building

None as a rule. If anything is shown to the trader it should be information, not an instruction, and it should not say
"reversal": an opposite mean-reversion fire on an open brief trade is, on ten years of data, a sign the trade is working.
The one place a link showed anything, the live 60-minute markout of fires against an open brief side, does not survive the
check against the real filled legs, so it does not justify a build either. If the two systems are joined for display, the
join should carry no advice until the real fires and real legs, logged together, show an effect.

## Not run / limits

- The monitor's real selection of signals (direction gate, database-dependent gates) cannot be replayed offline; ten-year sets
  are the rules' signals. Only `live` (131 sessions) and the 213 real legs are exact.
- 2026-12-10 could not be replayed bar by bar (lab bars end 2026-12-07); the case uses the live legs file's own markouts.
- Stand-alone momentum fires: off in production config, so not tested separately (the replay's "both" fires are included).
- Sensitivity to a one-minute alert delay (the live alert lands about 27 s into the next bar): not run. Results are negative at
  the favourable next-open fill, so a later fill was not explored.
- Option P&L: everything is on the underlying in R and ATR.
- Many cells were examined (table V). No correction was applied because nothing positive is being claimed; the two cells
  called out as "exploratory" would not survive one.

## Files

`build_trades.py` (trades.parquet), `gen_fires.py`, `parity.py`, `parity_capped.py`, `live_fires.py`, `replay_fires.py`,
`replay_dir_fires.py` (fire sets and parity), `link.py <fires> <tag>` (H1 to H5 per fire set, writes `out_<tag>/`),
`summary.py`, `extras.py`, `adjusted.py`, `live_legs.py`, `h4_live_legs.py`, `case_dec10.py`, `make_tables.py` (tables below), and the CSVs
`summary_*.csv`, `adjusted_*.csv`, `h4_by_period.csv`, `sign_consistency_by_year.csv`, `live_legs_advisory.csv`,
`h4_live_robustness.csv`, `baseline_trades.csv`, `parity_*.csv`, `variants_tried.csv`, `case_2026-12-10.csv`.

---

# Tables

### T0. Brief trades built (2017-01 to 2026-11, production map, structural stop)
| entry | n_trades | N_sessions | stop_out_rate | T1_reach | median_risk_ATR | R_t1 | z_t1 | ATR_t1 | R_ratchet | z_ratchet | ATR_ratchet | R_hold | z_hold | ATR_hold |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| conf | 6856 | 2299 | 0.374 | 0.307 | 0.378 | 0.009 | 0.63 | 0.001 | 0.036 | 2.03 | 0.013 | 0.038 | 1.99 | 0.015 |
| cross | 7656 | 2329 | 0.461 | 0.259 | 0.317 | 0.017 | 1.02 | 0.002 | 0.049 | 2.40 | 0.013 | 0.047 | 2.22 | 0.013 |

### T0b. Own raw mean-reversion stream vs the live fires
| metric | value |
|---|---|
| live fires (09:00-15:59 ET) | 3506.000 |
| share of live fires reproduced within 1 minute, same direction | 0.811 |
| share reproduced on the exact minute | 0.646 |
| raw fires in the live window | 77220.000 |
| share of raw fires that are live fires (exact minute) | 0.029 |
| raw fires per ticker-session | 169.342 |
| live fires per ticker-session | 8.060 |

### T0c. Daily-capped raw stream vs the live fires (cap from 09:24 = start_m -6, or from 09:30)
| start_m | cap | n_capped | n_live | live_reproduced_1min | live_reproduced_1min_JunDec | capped_with_live_twin_1min |
|---|---|---|---|---|---|---|
| -6.000 | 5.000 | 2280.000 | 3371.000 | 0.157 | 0.247 | 0.229 |
| -6.000 | 8.000 | 3648.000 | 3371.000 | 0.247 | 0.393 | 0.247 |
| -6.000 | 10.000 | 4560.000 | 3371.000 | 0.292 | 0.462 | 0.247 |
| -6.000 | 15.000 | 6840.000 | 3371.000 | 0.371 | 0.576 | 0.217 |
| 0.000 | 5.000 | 2280.000 | 3371.000 | 0.228 | 0.376 | 0.329 |
| 0.000 | 8.000 | 3648.000 | 3371.000 | 0.295 | 0.480 | 0.295 |
| 0.000 | 10.000 | 4560.000 | 3371.000 | 0.325 | 0.521 | 0.270 |
| 0.000 | 15.000 | 6840.000 | 3371.000 | 0.385 | 0.596 | 0.219 |

### T0d. fires-track replay set vs the live fires (my own check)
| set | live_window | n_live_rth | n_replay | live_reproduced_within_1min | replay_with_live_twin_within_1min |
|---|---|---|---|---|---|
| replay production fires (first 5 per session) | May-Dec | 3269 | 2280 | 0.221 | 0.328 |
| replay production fires (first 5 per session) | Jun-Dec (without the May bursts) | 1600 | 1980 | 0.371 | 0.306 |
| replay all candidates | May-Dec | 3269 | 21760 | 0.615 | 0.116 |
| replay all candidates | Jun-Dec (without the May bursts) | 1600 | 18843 | 0.816 | 0.089 |

### H1-A. Fixed rule, no fitting: exit at the next open after the FIRST opposite fire (delta vs holding; all periods of each fire set)
| fires | entry_mode | phase | exit | n_trades | N_sessions | n_advised | base_R | dR_per_trade | z_R | dATR_per_trade | z_ATR | dR_per_advised | dcents_per_advised | share_advised_improved |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| live | conf | post | hold | 339 | 131 | 17 | 0.037 | -0.0223 | -1.10 | -0.0070 | -1.01 | -0.445 | -142.4 | 0.35 |
| live | conf | post | ratchet | 339 | 131 | 13 | 0.024 | -0.0202 | -1.04 | -0.0054 | -0.86 | -0.528 | -131.6 | 0.38 |
| live | conf | pre | hold | 339 | 131 | 52 | 0.037 | -0.0113 | -0.48 | -0.0039 | -0.51 | -0.073 | -23.5 | 0.46 |
| live | conf | pre | ratchet | 339 | 131 | 52 | 0.024 | -0.0082 | -0.36 | -0.0032 | -0.43 | -0.053 | -16.5 | 0.50 |
| live | cross | post | hold | 382 | 136 | 16 | 0.039 | -0.0143 | -0.59 | -0.0056 | -0.92 | -0.342 | -144.6 | 0.38 |
| live | cross | post | ratchet | 382 | 136 | 13 | 0.028 | -0.0109 | -0.46 | -0.0040 | -0.70 | -0.321 | -118.1 | 0.38 |
| live | cross | pre | hold | 382 | 136 | 102 | 0.039 | -0.0571 | -1.19 | -0.0173 | -1.14 | -0.214 | -44.5 | 0.54 |
| live | cross | pre | ratchet | 382 | 136 | 102 | 0.028 | -0.0464 | -0.98 | -0.0116 | -0.79 | -0.174 | -23.8 | 0.58 |
| replay | conf | post | hold | 6856 | 2299 | 49 | 0.038 | -0.0032 | -3.31 | -0.0019 | -3.31 | -0.442 | -127.8 | 0.27 |
| replay | conf | post | ratchet | 6856 | 2299 | 44 | 0.036 | 0.0002 | 0.47 | 0.0001 | 0.27 | 0.036 | 5.1 | 0.61 |
| replay | conf | pre | hold | 6856 | 2299 | 1323 | 0.038 | -0.0228 | -2.68 | -0.0096 | -2.95 | -0.118 | -30.9 | 0.53 |
| replay | conf | pre | ratchet | 6856 | 2299 | 1323 | 0.036 | -0.0190 | -2.38 | -0.0076 | -2.56 | -0.098 | -26.5 | 0.55 |
| replay | cross | post | hold | 7656 | 2329 | 71 | 0.047 | -0.0037 | -2.50 | -0.0017 | -2.72 | -0.403 | -86.3 | 0.37 |
| replay | cross | post | ratchet | 7656 | 2329 | 67 | 0.049 | -0.0013 | -1.21 | -0.0009 | -1.76 | -0.154 | -52.5 | 0.54 |
| replay | cross | pre | hold | 7656 | 2329 | 3108 | 0.047 | -0.0328 | -2.23 | -0.0093 | -2.07 | -0.081 | -15.9 | 0.59 |
| replay | cross | pre | ratchet | 7656 | 2329 | 3108 | 0.049 | -0.0330 | -2.33 | -0.0085 | -1.99 | -0.081 | -14.7 | 0.60 |
| replaydir | conf | post | hold | 6856 | 2299 | 66 | 0.038 | -0.0035 | -2.93 | -0.0018 | -2.79 | -0.363 | -94.5 | 0.35 |
| replaydir | conf | post | ratchet | 6856 | 2299 | 53 | 0.036 | -0.0007 | -0.82 | -0.0002 | -0.54 | -0.086 | -3.0 | 0.58 |
| replaydir | conf | pre | hold | 6856 | 2299 | 1722 | 0.038 | -0.0208 | -2.20 | -0.0084 | -2.28 | -0.083 | -20.8 | 0.55 |
| replaydir | conf | pre | ratchet | 6856 | 2299 | 1722 | 0.036 | -0.0187 | -2.09 | -0.0070 | -2.04 | -0.074 | -18.4 | 0.56 |
| replaydir | cross | post | hold | 7656 | 2329 | 85 | 0.047 | -0.0038 | -2.18 | -0.0014 | -2.01 | -0.341 | -56.9 | 0.40 |
| replaydir | cross | post | ratchet | 7656 | 2329 | 77 | 0.049 | -0.0021 | -1.52 | -0.0010 | -1.78 | -0.209 | -42.3 | 0.55 |
| replaydir | cross | pre | hold | 7656 | 2329 | 3614 | 0.047 | -0.0351 | -2.22 | -0.0092 | -1.87 | -0.074 | -13.2 | 0.60 |
| replaydir | cross | pre | ratchet | 7656 | 2329 | 3614 | 0.049 | -0.0349 | -2.30 | -0.0083 | -1.77 | -0.074 | -11.8 | 0.61 |
| replaycand | conf | post | hold | 6856 | 2299 | 856 | 0.038 | -0.0135 | -2.11 | -0.0068 | -2.48 | -0.108 | -32.5 | 0.46 |
| replaycand | conf | post | ratchet | 6856 | 2299 | 686 | 0.036 | -0.0089 | -1.73 | -0.0039 | -1.97 | -0.089 | -23.2 | 0.55 |
| replaycand | conf | pre | hold | 6856 | 2299 | 4240 | 0.038 | -0.0332 | -2.25 | -0.0109 | -1.98 | -0.054 | -10.8 | 0.54 |
| replaycand | conf | pre | ratchet | 6856 | 2299 | 4240 | 0.036 | -0.0318 | -2.26 | -0.0099 | -1.93 | -0.051 | -9.6 | 0.55 |
| replaycand | cross | post | hold | 7656 | 2329 | 844 | 0.047 | -0.0156 | -2.11 | -0.0055 | -2.21 | -0.142 | -30.9 | 0.46 |
| replaycand | cross | post | ratchet | 7656 | 2329 | 763 | 0.049 | -0.0147 | -2.32 | -0.0048 | -2.38 | -0.148 | -27.1 | 0.52 |
| replaycand | cross | pre | hold | 7656 | 2329 | 5292 | 0.047 | -0.0366 | -2.02 | -0.0099 | -1.73 | -0.053 | -8.5 | 0.58 |
| replaycand | cross | pre | ratchet | 7656 | 2329 | 5292 | 0.049 | -0.0369 | -2.12 | -0.0092 | -1.69 | -0.053 | -7.4 | 0.59 |
| cap5 | conf | post | hold | 6856 | 2299 | 18 | 0.038 | -0.0022 | -2.65 | -0.0013 | -2.69 | -0.824 | -216.4 | 0.17 |
| cap5 | conf | post | ratchet | 6856 | 2299 | 17 | 0.036 | -0.0001 | -0.25 | -0.0001 | -0.63 | -0.031 | -2.6 | 0.65 |
| cap5 | conf | pre | hold | 6856 | 2299 | 619 | 0.038 | -0.0119 | -2.22 | -0.0045 | -2.16 | -0.132 | -24.9 | 0.53 |
| cap5 | conf | pre | ratchet | 6856 | 2299 | 619 | 0.036 | -0.0109 | -2.12 | -0.0039 | -1.98 | -0.120 | -23.6 | 0.55 |
| cap5 | cross | post | hold | 7656 | 2329 | 31 | 0.047 | -0.0025 | -2.11 | -0.0012 | -2.26 | -0.625 | -123.7 | 0.35 |
| cap5 | cross | post | ratchet | 7656 | 2329 | 28 | 0.049 | -0.0009 | -1.26 | -0.0006 | -1.56 | -0.251 | -68.7 | 0.57 |
| cap5 | cross | pre | hold | 7656 | 2329 | 2232 | 0.047 | -0.0228 | -1.87 | -0.0067 | -1.76 | -0.078 | -16.5 | 0.59 |
| cap5 | cross | pre | ratchet | 7656 | 2329 | 2232 | 0.049 | -0.0224 | -1.92 | -0.0058 | -1.61 | -0.077 | -14.6 | 0.60 |
| rawMR4 | conf | post | hold | 6856 | 2299 | 1925 | 0.038 | -0.0161 | -1.82 | -0.0089 | -2.40 | -0.057 | -19.1 | 0.47 |
| rawMR4 | conf | post | ratchet | 6856 | 2299 | 1622 | 0.036 | -0.0146 | -2.02 | -0.0073 | -2.56 | -0.062 | -18.4 | 0.52 |
| rawMR4 | conf | pre | hold | 6856 | 2299 | 5238 | 0.038 | -0.0252 | -1.66 | -0.0084 | -1.48 | -0.033 | -4.6 | 0.53 |
| rawMR4 | conf | pre | ratchet | 6856 | 2299 | 5238 | 0.036 | -0.0260 | -1.80 | -0.0081 | -1.53 | -0.034 | -4.3 | 0.54 |
| rawMR4 | cross | post | hold | 7656 | 2329 | 1832 | 0.047 | -0.0160 | -1.67 | -0.0067 | -2.11 | -0.067 | -17.6 | 0.47 |
| rawMR4 | cross | post | ratchet | 7656 | 2329 | 1646 | 0.049 | -0.0191 | -2.35 | -0.0074 | -2.92 | -0.089 | -19.6 | 0.50 |
| rawMR4 | cross | pre | hold | 7656 | 2329 | 5770 | 0.047 | -0.0243 | -1.42 | -0.0065 | -1.19 | -0.032 | -3.3 | 0.55 |
| rawMR4 | cross | pre | ratchet | 7656 | 2329 | 5770 | 0.049 | -0.0250 | -1.52 | -0.0060 | -1.17 | -0.033 | -2.5 | 0.56 |
| rawMR | conf | post | hold | 6856 | 2299 | 1998 | 0.038 | -0.0209 | -2.25 | -0.0110 | -2.75 | -0.072 | -22.9 | 0.48 |
| rawMR | conf | post | ratchet | 6856 | 2299 | 1742 | 0.036 | -0.0198 | -2.60 | -0.0096 | -3.13 | -0.078 | -21.9 | 0.53 |
| rawMR | conf | pre | hold | 6856 | 2299 | 5776 | 0.038 | -0.0311 | -1.93 | -0.0104 | -1.72 | -0.037 | -6.1 | 0.54 |
| rawMR | conf | pre | ratchet | 6856 | 2299 | 5776 | 0.036 | -0.0310 | -2.01 | -0.0097 | -1.71 | -0.037 | -5.5 | 0.55 |
| rawMR | cross | post | hold | 7656 | 2329 | 1896 | 0.047 | -0.0218 | -2.13 | -0.0086 | -2.49 | -0.088 | -21.5 | 0.48 |
| rawMR | cross | post | ratchet | 7656 | 2329 | 1770 | 0.049 | -0.0245 | -2.80 | -0.0090 | -3.20 | -0.106 | -22.3 | 0.51 |
| rawMR | cross | pre | hold | 7656 | 2329 | 6313 | 0.047 | -0.0341 | -1.85 | -0.0088 | -1.51 | -0.041 | -5.4 | 0.57 |
| rawMR | cross | pre | ratchet | 7656 | 2329 | 6313 | 0.049 | -0.0359 | -2.03 | -0.0084 | -1.51 | -0.044 | -4.7 | 0.57 |

### H1-B. Walk-forward: K (1st/2nd/3rd opposite fire within 15 min, or do nothing) chosen on earlier periods only, scored on the next period
| fires | entry_mode | phase | exit | test_years | train_dR_avg_of_picks | n_trades | N_sessions | n_advised | oos_dR_per_trade | z_R | oos_dATR_per_trade | z_ATR | oos_dR_per_advised | years_positive | years_tested |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| live | conf | post | hold | 2026Q3-2026Q4 | 0.0000 | 249 | 92 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 2 |
| live | conf | post | ratchet | 2026Q3-2026Q4 | 0.0000 | 249 | 92 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 2 |
| live | conf | pre | hold | 2026Q3-2026Q4 | 0.0046 | 249 | 92 | 13 | -0.0246 | -1.69 | -0.0110 | -1.67 | -0.471 | 0 | 2 |
| live | conf | pre | ratchet | 2026Q3-2026Q4 | 0.0065 | 249 | 92 | 13 | -0.0242 | -1.66 | -0.0107 | -1.61 | -0.464 | 0 | 2 |
| live | cross | post | hold | 2026Q3-2026Q4 | 0.0001 | 274 | 96 | 2 | -0.0122 | -1.25 | -0.0022 | -1.30 | -1.669 | 0 | 2 |
| live | cross | post | ratchet | 2026Q3-2026Q4 | 0.0000 | 274 | 96 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 2 |
| live | cross | pre | hold | 2026Q3-2026Q4 | 0.0000 | 274 | 96 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 2 |
| live | cross | pre | ratchet | 2026Q3-2026Q4 | 0.0000 | 274 | 96 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 2 |
| replay | conf | post | hold | 2018-2026 | 0.0000 | 6399 | 2141 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 9 |
| replay | conf | post | ratchet | 2018-2026 | 0.0006 | 6399 | 2141 | 38 | 0.0001 | 0.21 | 0.0000 | 0.11 | 0.018 | 6 | 9 |
| replay | conf | pre | hold | 2018-2026 | 0.0000 | 6399 | 2141 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 9 |
| replay | conf | pre | ratchet | 2018-2026 | 0.0000 | 6399 | 2141 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 9 |
| replay | cross | post | hold | 2018-2026 | 0.0000 | 7139 | 2171 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 9 |
| replay | cross | post | ratchet | 2018-2026 | 0.0000 | 7139 | 2171 | 13 | -0.0008 | -1.75 | -0.0004 | -1.75 | -0.447 | 0 | 9 |
| replay | cross | pre | hold | 2018-2026 | 0.0000 | 7139 | 2171 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 9 |
| replay | cross | pre | ratchet | 2018-2026 | 0.0000 | 7139 | 2171 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 9 |
| replaydir | conf | post | hold | 2018-2026 | 0.0000 | 6399 | 2141 | 9 | -0.0012 | -1.50 | -0.0006 | -1.47 | -0.862 | 0 | 9 |
| replaydir | conf | post | ratchet | 2018-2026 | 0.0003 | 6399 | 2141 | 20 | -0.0004 | -0.73 | -0.0002 | -0.61 | -0.123 | 1 | 9 |
| replaydir | conf | pre | hold | 2018-2026 | 0.0012 | 6399 | 2141 | 395 | -0.0038 | -0.88 | -0.0019 | -1.05 | -0.061 | 1 | 9 |
| replaydir | conf | pre | ratchet | 2018-2026 | 0.0025 | 6399 | 2141 | 636 | -0.0077 | -1.44 | -0.0027 | -1.31 | -0.078 | 1 | 9 |
| replaydir | cross | post | hold | 2018-2026 | 0.0000 | 7139 | 2171 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 9 |
| replaydir | cross | post | ratchet | 2018-2026 | 0.0000 | 7139 | 2171 | 9 | -0.0005 | -1.52 | -0.0003 | -1.60 | -0.432 | 0 | 9 |
| replaydir | cross | pre | hold | 2018-2026 | 0.0000 | 7139 | 2171 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 9 |
| replaydir | cross | pre | ratchet | 2018-2026 | 0.0000 | 7139 | 2171 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 9 |
| replaycand | conf | post | hold | 2018-2026 | 0.0000 | 6399 | 2141 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 9 |
| replaycand | conf | post | ratchet | 2018-2026 | 0.0002 | 6399 | 2141 | 82 | -0.0004 | -0.25 | -0.0003 | -0.45 | -0.033 | 0 | 9 |
| replaycand | conf | pre | hold | 2018-2026 | 0.0049 | 6399 | 2141 | 1361 | 0.0003 | 0.03 | 0.0002 | 0.07 | 0.001 | 6 | 9 |
| replaycand | conf | pre | ratchet | 2018-2026 | 0.0043 | 6399 | 2141 | 888 | -0.0017 | -0.25 | -0.0002 | -0.08 | -0.012 | 6 | 9 |
| replaycand | cross | post | hold | 2018-2026 | 0.0000 | 7139 | 2171 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 9 |
| replaycand | cross | post | ratchet | 2018-2026 | 0.0000 | 7139 | 2171 | 1 | -0.0005 | -1.00 | -0.0001 | -1.00 | -3.398 | 0 | 9 |
| replaycand | cross | pre | hold | 2018-2026 | 0.0064 | 7139 | 2171 | 1194 | -0.0028 | -0.30 | -0.0003 | -0.11 | -0.016 | 4 | 9 |
| replaycand | cross | pre | ratchet | 2018-2026 | 0.0039 | 7139 | 2171 | 1194 | -0.0016 | -0.18 | 0.0003 | 0.10 | -0.009 | 4 | 9 |
| cap5 | conf | post | hold | 2018-2026 | 0.0000 | 6399 | 2141 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 9 |
| cap5 | conf | post | ratchet | 2018-2026 | 0.0001 | 6399 | 2141 | 1 | -0.0002 | -1.00 | -0.0002 | -1.00 | -0.979 | 0 | 9 |
| cap5 | conf | pre | hold | 2018-2026 | 0.0000 | 6399 | 2141 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 9 |
| cap5 | conf | pre | ratchet | 2018-2026 | 0.0000 | 6399 | 2141 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 9 |
| cap5 | cross | post | hold | 2018-2026 | 0.0000 | 7139 | 2171 | 5 | -0.0012 | -1.27 | -0.0003 | -1.25 | -1.749 | 0 | 9 |
| cap5 | cross | post | ratchet | 2018-2026 | 0.0001 | 7139 | 2171 | 9 | -0.0005 | -1.22 | -0.0002 | -1.02 | -0.369 | 0 | 9 |
| cap5 | cross | pre | hold | 2018-2026 | 0.0000 | 7139 | 2171 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 9 |
| cap5 | cross | pre | ratchet | 2018-2026 | 0.0000 | 7139 | 2171 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 9 |
| rawMR4 | conf | post | hold | 2018-2026 | 0.0001 | 6399 | 2141 | 11 | -0.0016 | -1.60 | -0.0005 | -1.53 | -0.904 | 0 | 9 |
| rawMR4 | conf | post | ratchet | 2018-2026 | 0.0000 | 6399 | 2141 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 9 |
| rawMR4 | conf | pre | hold | 2018-2026 | 0.0032 | 6399 | 2141 | 1076 | -0.0062 | -0.93 | -0.0022 | -0.91 | -0.037 | 2 | 9 |
| rawMR4 | conf | pre | ratchet | 2018-2026 | 0.0020 | 6399 | 2141 | 785 | -0.0077 | -1.37 | -0.0019 | -0.94 | -0.063 | 2 | 9 |
| rawMR4 | cross | post | hold | 2018-2026 | 0.0001 | 7139 | 2171 | 208 | -0.0077 | -1.96 | -0.0023 | -1.85 | -0.264 | 0 | 9 |
| rawMR4 | cross | post | ratchet | 2018-2026 | 0.0000 | 7139 | 2171 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 9 |
| rawMR4 | cross | pre | hold | 2018-2026 | 0.0086 | 7139 | 2171 | 948 | -0.0096 | -1.24 | -0.0022 | -0.92 | -0.072 | 0 | 9 |
| rawMR4 | cross | pre | ratchet | 2018-2026 | 0.0060 | 7139 | 2171 | 927 | -0.0066 | -0.93 | -0.0012 | -0.58 | -0.051 | 0 | 9 |
| rawMR | conf | post | hold | 2018-2026 | 0.0002 | 6399 | 2141 | 5 | -0.0002 | -1.31 | -0.0001 | -1.45 | -0.302 | 0 | 9 |
| rawMR | conf | post | ratchet | 2018-2026 | 0.0000 | 6399 | 2141 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 9 |
| rawMR | conf | pre | hold | 2018-2026 | 0.0092 | 6399 | 2141 | 2417 | -0.0067 | -0.62 | -0.0030 | -0.74 | -0.018 | 4 | 9 |
| rawMR | conf | pre | ratchet | 2018-2026 | 0.0068 | 6399 | 2141 | 2417 | -0.0050 | -0.49 | -0.0019 | -0.52 | -0.013 | 5 | 9 |
| rawMR | cross | post | hold | 2018-2026 | 0.0003 | 7139 | 2171 | 5 | -0.0002 | -1.29 | -0.0001 | -1.45 | -0.342 | 0 | 9 |
| rawMR | cross | post | ratchet | 2018-2026 | 0.0004 | 7139 | 2171 | 10 | -0.0005 | -0.95 | -0.0001 | -1.23 | -0.392 | 0 | 9 |
| rawMR | cross | pre | hold | 2018-2026 | 0.0144 | 7139 | 2171 | 2615 | -0.0121 | -1.00 | -0.0026 | -0.67 | -0.033 | 3 | 9 |
| rawMR | cross | pre | ratchet | 2018-2026 | 0.0101 | 7139 | 2171 | 2615 | -0.0112 | -0.99 | -0.0019 | -0.53 | -0.031 | 3 | 9 |

### H1-C. Walk-forward, "all out at T1" exit (before-T1 advisory only)
| fires | entry_mode | phase | exit | test_years | train_dR_avg_of_picks | n_trades | n_advised | oos_dR_per_trade | z_R | oos_dATR_per_trade | z_ATR | years_positive | years_tested |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| live | conf | any | t1 | 2026Q3-2026Q4 | 0.0002 | 249 | 13 | -0.0280 | -1.80 | -0.0128 | -1.78 | 0 | 2 |
| live | conf | pre | t1 | 2026Q3-2026Q4 | 0.0002 | 249 | 13 | -0.0280 | -1.80 | -0.0128 | -1.78 | 0 | 2 |
| live | cross | any | t1 | 2026Q3-2026Q4 | 0.0000 | 274 | 0 | 0.0000 |  | 0.0000 |  | 0 | 2 |
| live | cross | pre | t1 | 2026Q3-2026Q4 | 0.0000 | 274 | 0 | 0.0000 |  | 0.0000 |  | 0 | 2 |
| replay | conf | any | t1 | 2018-2026 | 0.0015 | 6399 | 590 | -0.0037 | -0.92 | -0.0014 | -0.92 | 1 | 9 |
| replay | conf | pre | t1 | 2018-2026 | 0.0015 | 6399 | 590 | -0.0037 | -0.92 | -0.0014 | -0.92 | 1 | 9 |
| replay | cross | any | t1 | 2018-2026 | 0.0026 | 7139 | 1748 | -0.0066 | -0.73 | -0.0011 | -0.41 | 2 | 9 |
| replay | cross | pre | t1 | 2018-2026 | 0.0026 | 7139 | 1748 | -0.0066 | -0.73 | -0.0011 | -0.41 | 2 | 9 |
| replaydir | conf | any | t1 | 2018-2026 | 0.0072 | 6399 | 1031 | 0.0004 | 0.06 | 0.0009 | 0.42 | 4 | 9 |
| replaydir | conf | pre | t1 | 2018-2026 | 0.0072 | 6399 | 1031 | 0.0004 | 0.06 | 0.0009 | 0.42 | 4 | 9 |
| replaydir | cross | any | t1 | 2018-2026 | 0.0101 | 7139 | 2505 | -0.0088 | -0.83 | -0.0015 | -0.48 | 3 | 9 |
| replaydir | cross | pre | t1 | 2018-2026 | 0.0101 | 7139 | 2505 | -0.0088 | -0.83 | -0.0015 | -0.48 | 3 | 9 |
| replaycand | conf | any | t1 | 2018-2026 | 0.0157 | 6399 | 2749 | -0.0071 | -0.72 | -0.0005 | -0.14 | 3 | 9 |
| replaycand | conf | pre | t1 | 2018-2026 | 0.0157 | 6399 | 2749 | -0.0071 | -0.72 | -0.0005 | -0.14 | 3 | 9 |
| replaycand | cross | any | t1 | 2018-2026 | 0.0193 | 7139 | 3376 | -0.0070 | -0.58 | 0.0008 | 0.21 | 3 | 9 |
| replaycand | cross | pre | t1 | 2018-2026 | 0.0193 | 7139 | 3376 | -0.0070 | -0.58 | 0.0008 | 0.21 | 3 | 9 |
| cap5 | conf | any | t1 | 2018-2026 | 0.0002 | 6399 | 73 | -0.0014 | -1.10 | -0.0008 | -1.58 | 0 | 9 |
| cap5 | conf | pre | t1 | 2018-2026 | 0.0002 | 6399 | 73 | -0.0014 | -1.10 | -0.0008 | -1.58 | 0 | 9 |
| cap5 | cross | any | t1 | 2018-2026 | 0.0007 | 7139 | 405 | -0.0024 | -0.56 | -0.0005 | -0.43 | 1 | 9 |
| cap5 | cross | pre | t1 | 2018-2026 | 0.0007 | 7139 | 405 | -0.0024 | -0.56 | -0.0005 | -0.43 | 1 | 9 |
| rawMR4 | conf | any | t1 | 2018-2026 | 0.0118 | 6399 | 2766 | -0.0029 | -0.31 | 0.0005 | 0.16 | 2 | 9 |
| rawMR4 | conf | pre | t1 | 2018-2026 | 0.0118 | 6399 | 2766 | -0.0029 | -0.31 | 0.0005 | 0.16 | 2 | 9 |
| rawMR4 | cross | any | t1 | 2018-2026 | 0.0139 | 7139 | 3643 | -0.0060 | -0.52 | -0.0001 | -0.04 | 3 | 9 |
| rawMR4 | cross | pre | t1 | 2018-2026 | 0.0139 | 7139 | 3643 | -0.0060 | -0.52 | -0.0001 | -0.04 | 3 | 9 |
| rawMR | conf | any | t1 | 2018-2026 | 0.0195 | 6399 | 3102 | -0.0057 | -0.59 | -0.0003 | -0.09 | 2 | 9 |
| rawMR | conf | pre | t1 | 2018-2026 | 0.0195 | 6399 | 3102 | -0.0057 | -0.59 | -0.0003 | -0.09 | 2 | 9 |
| rawMR | cross | any | t1 | 2018-2026 | 0.0231 | 7139 | 4026 | -0.0112 | -0.94 | -0.0006 | -0.17 | 2 | 9 |
| rawMR | cross | pre | t1 | 2018-2026 | 0.0231 | 7139 | 4026 | -0.0112 | -0.94 | -0.0006 | -0.17 | 2 | 9 |

### H1-D. The same advisory on the REAL 2026 brief legs with the REAL live fires (May-Dec 2026, bars to 2026-12-07)
| K | phase | exit | n_legs | N_sessions | n_advised | base_R | dR_per_leg | se | z | dATR_per_leg | z_ATR | dR_per_advised | share_advised_improved |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | pre | t1 | 213 | 86 | 45 | -0.008 | -0.0128 | 0.0363 | -0.35 | -0.0093 | -0.90 | -0.061 | 0.400 |
| 1 | pre | ratchet | 213 | 86 | 45 | -0.058 | -0.0140 | 0.0381 | -0.37 | -0.0086 | -0.78 | -0.066 | 0.533 |
| 1 | pre | hold | 213 | 86 | 45 | -0.088 | 0.0029 | 0.0505 | 0.06 | -0.0029 | -0.20 | 0.014 | 0.622 |
| 1 | post | ratchet | 213 | 86 | 10 | -0.058 | -0.0039 | 0.0058 | -0.67 | -0.0007 | -0.34 | -0.084 | 0.700 |
| 1 | post | hold | 213 | 86 | 17 | -0.088 | -0.0049 | 0.0287 | -0.17 | -0.0031 | -0.29 | -0.062 | 0.529 |
| 2 | pre | t1 | 213 | 86 | 27 | -0.008 | -0.0133 | 0.0257 | -0.52 | -0.0125 | -1.66 | -0.105 | 0.370 |
| 2 | pre | ratchet | 213 | 86 | 27 | -0.058 | -0.0173 | 0.0273 | -0.64 | -0.0137 | -1.63 | -0.137 | 0.519 |
| 2 | pre | hold | 213 | 86 | 27 | -0.088 | -0.0167 | 0.0349 | -0.48 | -0.0122 | -1.12 | -0.131 | 0.556 |
| 2 | post | ratchet | 213 | 86 | 8 | -0.058 | -0.0014 | 0.0073 | -0.20 | 0.0007 | 0.22 | -0.038 | 0.625 |
| 2 | post | hold | 213 | 86 | 12 | -0.088 | 0.0029 | 0.0258 | 0.11 | 0.0006 | 0.07 | 0.051 | 0.583 |
| 3 | pre | t1 | 213 | 86 | 22 | -0.008 | -0.0227 | 0.0237 | -0.96 | -0.0124 | -1.76 | -0.220 | 0.273 |
| 3 | pre | ratchet | 213 | 86 | 22 | -0.058 | -0.0241 | 0.0247 | -0.98 | -0.0138 | -1.71 | -0.233 | 0.409 |
| 3 | pre | hold | 213 | 86 | 22 | -0.088 | -0.0188 | 0.0325 | -0.58 | -0.0099 | -0.98 | -0.182 | 0.500 |
| 3 | post | ratchet | 213 | 86 | 5 | -0.058 | -0.0073 | 0.0054 | -1.35 | -0.0027 | -1.57 | -0.310 | 0.400 |
| 3 | post | hold | 213 | 86 | 10 | -0.088 | 0.0055 | 0.0259 | 0.21 | 0.0009 | 0.11 | 0.118 | 0.500 |

### H2. Stop-out rate (original stop hit before the close) with vs without an opposite fire in the first W minutes after entry
| fires | entry_mode | window | sample | n_fire | n_nofire | stop_rate_fire | stop_rate_nofire | diff | se | z |
|---|---|---|---|---|---|---|---|---|---|---|
| live | conf | 15 | raw_all_trades | 32 | 307 | 0.250 | 0.287 | -0.037 | 0.079 | -0.47 |
| live | conf | 15 | landmark_open_at_W | 31 | 299 | 0.226 | 0.268 | -0.042 | 0.080 | -0.52 |
| live | conf | 15 | landmark_unrl<=0 | 12 | 143 | 0.333 | 0.392 | -0.058 | 0.143 | -0.41 |
| live | conf | 15 | landmark_unrl>0 | 19 | 156 | 0.158 | 0.154 | 0.004 | 0.087 | 0.05 |
| live | conf | 30 | raw_all_trades | 41 | 298 | 0.244 | 0.289 | -0.045 | 0.070 | -0.64 |
| live | conf | 30 | landmark_open_at_W | 38 | 275 | 0.184 | 0.229 | -0.045 | 0.068 | -0.66 |
| live | conf | 30 | landmark_unrl<=0 | 16 | 129 | 0.250 | 0.357 | -0.107 | 0.117 | -0.91 |
| live | conf | 30 | landmark_unrl>0 | 22 | 146 | 0.136 | 0.116 | 0.020 | 0.077 | 0.26 |
| live | cross | 15 | raw_all_trades | 81 | 301 | 0.383 | 0.355 | 0.027 | 0.053 | 0.51 |
| live | cross | 15 | landmark_open_at_W | 75 | 283 | 0.333 | 0.325 | 0.008 | 0.054 | 0.15 |
| live | cross | 15 | landmark_unrl<=0 | 34 | 133 | 0.412 | 0.436 | -0.024 | 0.091 | -0.27 |
| live | cross | 15 | landmark_unrl>0 | 41 | 150 | 0.268 | 0.227 | 0.042 | 0.068 | 0.61 |
| live | cross | 30 | raw_all_trades | 88 | 294 | 0.375 | 0.357 | 0.018 | 0.054 | 0.33 |
| live | cross | 30 | landmark_open_at_W | 76 | 255 | 0.276 | 0.271 | 0.006 | 0.055 | 0.10 |
| live | cross | 30 | landmark_unrl<=0 | 37 | 113 | 0.405 | 0.398 | 0.007 | 0.096 | 0.08 |
| live | cross | 30 | landmark_unrl>0 | 39 | 142 | 0.154 | 0.169 | -0.015 | 0.061 | -0.25 |
| replay | conf | 15 | raw_all_trades | 1324 | 5532 | 0.376 | 0.374 | 0.002 | 0.016 | 0.13 |
| replay | conf | 15 | landmark_open_at_W | 1276 | 5236 | 0.353 | 0.349 | 0.003 | 0.016 | 0.21 |
| replay | conf | 15 | landmark_unrl<=0 | 492 | 2598 | 0.553 | 0.460 | 0.093 | 0.026 | 3.61 |
| replay | conf | 15 | landmark_unrl>0 | 784 | 2638 | 0.227 | 0.240 | -0.013 | 0.018 | -0.73 |
| replay | conf | 30 | raw_all_trades | 1344 | 5512 | 0.374 | 0.374 | -0.000 | 0.016 | -0.01 |
| replay | conf | 30 | landmark_open_at_W | 1209 | 4949 | 0.304 | 0.322 | -0.018 | 0.016 | -1.11 |
| replay | conf | 30 | landmark_unrl<=0 | 429 | 2357 | 0.503 | 0.450 | 0.053 | 0.027 | 1.94 |
| replay | conf | 30 | landmark_unrl>0 | 780 | 2592 | 0.195 | 0.206 | -0.011 | 0.017 | -0.64 |
| replay | cross | 15 | raw_all_trades | 3090 | 4566 | 0.496 | 0.436 | 0.060 | 0.013 | 4.48 |
| replay | cross | 15 | landmark_open_at_W | 2791 | 4042 | 0.442 | 0.385 | 0.058 | 0.014 | 4.16 |
| replay | cross | 15 | landmark_unrl<=0 | 1068 | 2022 | 0.617 | 0.483 | 0.134 | 0.020 | 6.61 |
| replay | cross | 15 | landmark_unrl>0 | 1723 | 2020 | 0.334 | 0.287 | 0.048 | 0.017 | 2.82 |
| replay | cross | 30 | raw_all_trades | 3119 | 4537 | 0.496 | 0.437 | 0.059 | 0.013 | 4.40 |
| replay | cross | 30 | landmark_open_at_W | 2552 | 3718 | 0.384 | 0.341 | 0.042 | 0.014 | 3.00 |
| replay | cross | 30 | landmark_unrl<=0 | 846 | 1752 | 0.595 | 0.472 | 0.123 | 0.022 | 5.58 |
| replay | cross | 30 | landmark_unrl>0 | 1706 | 1966 | 0.279 | 0.225 | 0.054 | 0.016 | 3.33 |
| replaydir | conf | 15 | raw_all_trades | 1619 | 5237 | 0.393 | 0.369 | 0.024 | 0.015 | 1.59 |
| replaydir | conf | 15 | landmark_open_at_W | 1552 | 4960 | 0.367 | 0.345 | 0.022 | 0.015 | 1.44 |
| replaydir | conf | 15 | landmark_unrl<=0 | 624 | 2466 | 0.556 | 0.454 | 0.102 | 0.023 | 4.36 |
| replaydir | conf | 15 | landmark_unrl>0 | 928 | 2494 | 0.239 | 0.237 | 0.003 | 0.017 | 0.15 |
| replaydir | conf | 30 | raw_all_trades | 1717 | 5139 | 0.400 | 0.366 | 0.034 | 0.015 | 2.22 |
| replaydir | conf | 30 | landmark_open_at_W | 1550 | 4608 | 0.335 | 0.313 | 0.022 | 0.015 | 1.44 |
| replaydir | conf | 30 | landmark_unrl<=0 | 606 | 2180 | 0.535 | 0.437 | 0.097 | 0.024 | 4.05 |
| replaydir | conf | 30 | landmark_unrl>0 | 944 | 2428 | 0.207 | 0.202 | 0.005 | 0.017 | 0.28 |
| replaydir | cross | 15 | raw_all_trades | 3476 | 4180 | 0.499 | 0.429 | 0.070 | 0.013 | 5.26 |
| replaydir | cross | 15 | landmark_open_at_W | 3146 | 3687 | 0.447 | 0.376 | 0.071 | 0.014 | 5.16 |
| replaydir | cross | 15 | landmark_unrl<=0 | 1241 | 1849 | 0.612 | 0.473 | 0.139 | 0.020 | 7.01 |
| replaydir | cross | 15 | landmark_unrl>0 | 1905 | 1838 | 0.339 | 0.277 | 0.061 | 0.017 | 3.65 |
| replaydir | cross | 30 | raw_all_trades | 3600 | 4056 | 0.501 | 0.425 | 0.076 | 0.013 | 5.67 |
| replaydir | cross | 30 | landmark_open_at_W | 2961 | 3309 | 0.393 | 0.327 | 0.066 | 0.014 | 4.71 |
| replaydir | cross | 30 | landmark_unrl<=0 | 1070 | 1528 | 0.598 | 0.452 | 0.147 | 0.021 | 6.87 |
| replaydir | cross | 30 | landmark_unrl>0 | 1891 | 1781 | 0.278 | 0.221 | 0.057 | 0.016 | 3.50 |
| replaycand | conf | 15 | raw_all_trades | 2173 | 4683 | 0.347 | 0.387 | -0.039 | 0.013 | -3.01 |
| replaycand | conf | 15 | landmark_open_at_W | 2154 | 4358 | 0.342 | 0.354 | -0.012 | 0.013 | -0.94 |
| replaycand | conf | 15 | landmark_unrl<=0 | 808 | 2282 | 0.473 | 0.475 | -0.003 | 0.021 | -0.13 |
| replaycand | conf | 15 | landmark_unrl>0 | 1346 | 2076 | 0.263 | 0.221 | 0.042 | 0.016 | 2.72 |
| replaycand | conf | 30 | raw_all_trades | 3972 | 2884 | 0.350 | 0.408 | -0.059 | 0.013 | -4.44 |
| replaycand | conf | 30 | landmark_open_at_W | 3855 | 2303 | 0.330 | 0.300 | 0.030 | 0.013 | 2.27 |
| replaycand | conf | 30 | landmark_unrl<=0 | 1488 | 1298 | 0.499 | 0.411 | 0.088 | 0.019 | 4.53 |
| replaycand | conf | 30 | landmark_unrl>0 | 2367 | 1005 | 0.223 | 0.155 | 0.068 | 0.015 | 4.46 |
| replaycand | cross | 15 | raw_all_trades | 3468 | 4188 | 0.466 | 0.457 | 0.009 | 0.013 | 0.73 |
| replaycand | cross | 15 | landmark_open_at_W | 3249 | 3584 | 0.430 | 0.389 | 0.041 | 0.013 | 3.12 |
| replaycand | cross | 15 | landmark_unrl<=0 | 1310 | 1780 | 0.559 | 0.507 | 0.051 | 0.019 | 2.67 |
| replaycand | cross | 15 | landmark_unrl>0 | 1939 | 1804 | 0.342 | 0.272 | 0.070 | 0.016 | 4.31 |
| replaycand | cross | 30 | raw_all_trades | 4943 | 2713 | 0.438 | 0.501 | -0.063 | 0.014 | -4.63 |
| replaycand | cross | 30 | landmark_open_at_W | 4450 | 1820 | 0.376 | 0.315 | 0.061 | 0.014 | 4.24 |
| replaycand | cross | 30 | landmark_unrl<=0 | 1632 | 966 | 0.555 | 0.439 | 0.116 | 0.021 | 5.50 |
| replaycand | cross | 30 | landmark_unrl>0 | 2818 | 854 | 0.273 | 0.176 | 0.097 | 0.017 | 5.81 |
| cap5 | conf | 15 | raw_all_trades | 620 | 6236 | 0.353 | 0.377 | -0.023 | 0.021 | -1.08 |
| cap5 | conf | 15 | landmark_open_at_W | 600 | 5912 | 0.332 | 0.352 | -0.020 | 0.021 | -0.94 |
| cap5 | conf | 15 | landmark_unrl<=0 | 235 | 2855 | 0.511 | 0.472 | 0.039 | 0.035 | 1.11 |
| cap5 | conf | 15 | landmark_unrl>0 | 365 | 3057 | 0.216 | 0.240 | -0.023 | 0.024 | -0.96 |
| cap5 | conf | 30 | raw_all_trades | 628 | 6228 | 0.349 | 0.377 | -0.028 | 0.021 | -1.32 |
| cap5 | conf | 30 | landmark_open_at_W | 573 | 5585 | 0.286 | 0.322 | -0.036 | 0.021 | -1.72 |
| cap5 | conf | 30 | landmark_unrl<=0 | 219 | 2567 | 0.479 | 0.457 | 0.023 | 0.035 | 0.65 |
| cap5 | conf | 30 | landmark_unrl>0 | 354 | 3018 | 0.167 | 0.207 | -0.041 | 0.022 | -1.83 |
| cap5 | cross | 15 | raw_all_trades | 2218 | 5438 | 0.489 | 0.449 | 0.040 | 0.014 | 2.80 |
| cap5 | cross | 15 | landmark_open_at_W | 2020 | 4813 | 0.439 | 0.395 | 0.044 | 0.015 | 2.93 |
| cap5 | cross | 15 | landmark_unrl<=0 | 758 | 2332 | 0.619 | 0.500 | 0.119 | 0.022 | 5.36 |
| cap5 | cross | 15 | landmark_unrl>0 | 1262 | 2481 | 0.331 | 0.297 | 0.034 | 0.018 | 1.94 |
| cap5 | cross | 30 | raw_all_trades | 2239 | 5417 | 0.488 | 0.450 | 0.038 | 0.014 | 2.67 |
| cap5 | cross | 30 | landmark_open_at_W | 1846 | 4424 | 0.379 | 0.350 | 0.029 | 0.015 | 1.89 |
| cap5 | cross | 30 | landmark_unrl<=0 | 613 | 1985 | 0.600 | 0.485 | 0.116 | 0.024 | 4.81 |
| cap5 | cross | 30 | landmark_unrl>0 | 1233 | 2439 | 0.268 | 0.241 | 0.028 | 0.017 | 1.62 |
| rawMR4 | conf | 15 | raw_all_trades | 1591 | 5265 | 0.308 | 0.394 | -0.087 | 0.014 | -6.28 |
| rawMR4 | conf | 15 | landmark_open_at_W | 1571 | 4941 | 0.304 | 0.365 | -0.061 | 0.014 | -4.41 |
| rawMR4 | conf | 15 | landmark_unrl<=0 | 351 | 2739 | 0.490 | 0.473 | 0.017 | 0.029 | 0.59 |
| rawMR4 | conf | 15 | landmark_unrl>0 | 1220 | 2202 | 0.250 | 0.230 | 0.020 | 0.016 | 1.25 |
| rawMR4 | conf | 30 | raw_all_trades | 3281 | 3575 | 0.300 | 0.443 | -0.143 | 0.012 | -11.86 |
| rawMR4 | conf | 30 | landmark_open_at_W | 3204 | 2954 | 0.289 | 0.351 | -0.062 | 0.012 | -5.03 |
| rawMR4 | conf | 30 | landmark_unrl<=0 | 1077 | 1709 | 0.430 | 0.476 | -0.046 | 0.020 | -2.36 |
| rawMR4 | conf | 30 | landmark_unrl>0 | 2127 | 1245 | 0.218 | 0.178 | 0.039 | 0.014 | 2.76 |
| rawMR4 | cross | 15 | raw_all_trades | 2605 | 5051 | 0.417 | 0.483 | -0.067 | 0.012 | -5.41 |
| rawMR4 | cross | 15 | landmark_open_at_W | 2476 | 4357 | 0.392 | 0.417 | -0.025 | 0.013 | -1.99 |
| rawMR4 | cross | 15 | landmark_unrl<=0 | 823 | 2267 | 0.533 | 0.528 | 0.006 | 0.021 | 0.28 |
| rawMR4 | cross | 15 | landmark_unrl>0 | 1653 | 2090 | 0.322 | 0.298 | 0.024 | 0.016 | 1.52 |
| rawMR4 | cross | 30 | raw_all_trades | 4011 | 3645 | 0.386 | 0.543 | -0.158 | 0.012 | -13.37 |
| rawMR4 | cross | 30 | landmark_open_at_W | 3700 | 2570 | 0.340 | 0.385 | -0.045 | 0.013 | -3.44 |
| rawMR4 | cross | 30 | landmark_unrl<=0 | 1248 | 1350 | 0.493 | 0.530 | -0.037 | 0.020 | -1.83 |
| rawMR4 | cross | 30 | landmark_unrl>0 | 2452 | 1220 | 0.263 | 0.225 | 0.038 | 0.016 | 2.45 |
| rawMR | conf | 15 | raw_all_trades | 2828 | 4028 | 0.307 | 0.422 | -0.115 | 0.012 | -9.56 |
| rawMR | conf | 15 | landmark_open_at_W | 2802 | 3710 | 0.302 | 0.386 | -0.084 | 0.012 | -6.86 |
| rawMR | conf | 15 | landmark_unrl<=0 | 1061 | 2029 | 0.417 | 0.505 | -0.089 | 0.019 | -4.72 |
| rawMR | conf | 15 | landmark_unrl>0 | 1741 | 1681 | 0.233 | 0.242 | -0.009 | 0.015 | -0.63 |
| rawMR | conf | 30 | raw_all_trades | 5269 | 1587 | 0.314 | 0.575 | -0.261 | 0.014 | -18.24 |
| rawMR | conf | 30 | landmark_open_at_W | 5107 | 1051 | 0.298 | 0.417 | -0.118 | 0.017 | -7.08 |
| rawMR | conf | 30 | landmark_unrl<=0 | 2070 | 716 | 0.441 | 0.510 | -0.069 | 0.022 | -3.20 |
| rawMR | conf | 30 | landmark_unrl>0 | 3037 | 335 | 0.202 | 0.218 | -0.016 | 0.024 | -0.67 |
| rawMR | cross | 15 | raw_all_trades | 3385 | 4271 | 0.416 | 0.496 | -0.081 | 0.012 | -6.81 |
| rawMR | cross | 15 | landmark_open_at_W | 3233 | 3600 | 0.394 | 0.421 | -0.027 | 0.012 | -2.21 |
| rawMR | cross | 15 | landmark_unrl<=0 | 1324 | 1766 | 0.511 | 0.543 | -0.032 | 0.018 | -1.77 |
| rawMR | cross | 15 | landmark_unrl>0 | 1909 | 1834 | 0.313 | 0.304 | 0.010 | 0.016 | 0.61 |
| rawMR | cross | 30 | raw_all_trades | 5674 | 1982 | 0.387 | 0.672 | -0.285 | 0.013 | -21.87 |
| rawMR | cross | 30 | landmark_open_at_W | 5247 | 1023 | 0.344 | 0.435 | -0.091 | 0.017 | -5.23 |
| rawMR | cross | 30 | landmark_unrl<=0 | 1974 | 624 | 0.498 | 0.556 | -0.058 | 0.023 | -2.54 |
| rawMR | cross | 30 | landmark_unrl>0 | 3273 | 399 | 0.251 | 0.246 | 0.005 | 0.025 | 0.20 |

### H2-B. By period: in how many years is the stop rate HIGHER after an opposite fire (landmark sample)
| fires | entry_mode | signal | years | years_fire_has_higher_stop_rate | min_year_diff | max_year_diff | n_with_fire |
|---|---|---|---|---|---|---|---|
| live | conf | H2_stop_rate_diff_W15 | 1 | 0 | -0.042 | -0.042 | 31 |
| live | conf | H2_stop_rate_diff_W30 | 1 | 0 | -0.045 | -0.045 | 38 |
| live | cross | H2_stop_rate_diff_W15 | 1 | 1 | 0.008 | 0.008 | 75 |
| live | cross | H2_stop_rate_diff_W30 | 1 | 1 | 0.006 | 0.006 | 76 |
| replay | conf | H2_stop_rate_diff_W15 | 10 | 4 | -0.045 | 0.057 | 1276 |
| replay | conf | H2_stop_rate_diff_W30 | 10 | 3 | -0.057 | 0.036 | 1209 |
| replay | cross | H2_stop_rate_diff_W15 | 10 | 9 | -0.035 | 0.081 | 2791 |
| replay | cross | H2_stop_rate_diff_W30 | 10 | 9 | -0.065 | 0.081 | 2552 |
| replaydir | conf | H2_stop_rate_diff_W15 | 10 | 9 | -0.072 | 0.059 | 1552 |
| replaydir | conf | H2_stop_rate_diff_W30 | 10 | 7 | -0.036 | 0.071 | 1550 |
| replaydir | cross | H2_stop_rate_diff_W15 | 10 | 9 | -0.014 | 0.099 | 3146 |
| replaydir | cross | H2_stop_rate_diff_W30 | 10 | 9 | -0.053 | 0.101 | 2961 |
| replaycand | conf | H2_stop_rate_diff_W15 | 10 | 4 | -0.093 | 0.056 | 2154 |
| replaycand | conf | H2_stop_rate_diff_W30 | 10 | 8 | -0.078 | 0.060 | 3855 |
| replaycand | cross | H2_stop_rate_diff_W15 | 10 | 8 | -0.034 | 0.101 | 3249 |
| replaycand | cross | H2_stop_rate_diff_W30 | 10 | 9 | -0.054 | 0.100 | 4450 |
| rawMR | conf | H2_stop_rate_diff_W15 | 10 | 0 | -0.161 | -0.042 | 2802 |
| rawMR | conf | H2_stop_rate_diff_W30 | 10 | 0 | -0.186 | -0.054 | 5107 |
| rawMR | cross | H2_stop_rate_diff_W15 | 10 | 2 | -0.070 | 0.033 | 3233 |
| rawMR | cross | H2_stop_rate_diff_W30 | 10 | 0 | -0.176 | -0.021 | 5247 |
| rawMR4 | conf | H2_stop_rate_diff_W15 | 10 | 0 | -0.150 | -0.012 | 1571 |
| rawMR4 | conf | H2_stop_rate_diff_W30 | 10 | 0 | -0.134 | -0.034 | 3204 |
| rawMR4 | cross | H2_stop_rate_diff_W15 | 10 | 1 | -0.078 | 0.046 | 2476 |
| rawMR4 | cross | H2_stop_rate_diff_W30 | 10 | 2 | -0.139 | 0.051 | 3700 |
| cap5 | conf | H2_stop_rate_diff_W15 | 10 | 3 | -0.155 | 0.082 | 600 |
| cap5 | conf | H2_stop_rate_diff_W30 | 10 | 2 | -0.159 | 0.051 | 573 |
| cap5 | cross | H2_stop_rate_diff_W15 | 10 | 9 | -0.033 | 0.092 | 2020 |
| cap5 | cross | H2_stop_rate_diff_W30 | 10 | 8 | -0.057 | 0.077 | 1846 |

### H3. Entry filter: brief trades with vs without a monitor fire in the N minutes before entry (exit = hold; R and ATR)
| fires | entry_mode | fire | N | n_with | n_without | R_with | R_without | dR | z_R | ATR_with | ATR_without | dATR | z_ATR | stop_with | stop_without |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| live | conf | same_dir | 5 | 3 | 336 |  |  |  |  |  |  |  |  |  |  |
| live | conf | opposite_dir | 5 | 51 | 288 | 0.404 | -0.028 | 0.432 | 1.75 | 0.142 | -0.031 | 0.173 | 1.87 | 0.314 | 0.278 |
| live | conf | same_dir | 15 | 26 | 313 | 0.577 | -0.008 | 0.585 | 1.81 | 0.200 | -0.022 | 0.222 | 1.62 | 0.385 | 0.275 |
| live | conf | opposite_dir | 15 | 91 | 248 | 0.213 | -0.028 | 0.241 | 1.41 | 0.072 | -0.034 | 0.105 | 1.66 | 0.308 | 0.274 |
| live | conf | same_dir | 30 | 42 | 297 | 0.232 | 0.009 | 0.223 | 0.99 | 0.062 | -0.015 | 0.076 | 0.84 | 0.405 | 0.266 |
| live | conf | opposite_dir | 30 | 107 | 232 | 0.195 | -0.036 | 0.231 | 1.54 | 0.056 | -0.034 | 0.090 | 1.61 | 0.318 | 0.267 |
| live | cross | same_dir | 5 | 13 | 369 | 0.001 | 0.040 | -0.039 | -0.10 | 0.001 | -0.008 | 0.009 | 0.08 | 0.538 | 0.355 |
| live | cross | opposite_dir | 5 | 71 | 311 | -0.011 | 0.050 | -0.062 | -0.38 | 0.006 | -0.010 | 0.016 | 0.25 | 0.451 | 0.341 |
| live | cross | same_dir | 15 | 30 | 352 | 0.017 | 0.041 | -0.023 | -0.09 | -0.009 | -0.007 | -0.002 | -0.02 | 0.500 | 0.349 |
| live | cross | opposite_dir | 15 | 94 | 288 | -0.008 | 0.054 | -0.062 | -0.44 | -0.010 | -0.007 | -0.003 | -0.06 | 0.436 | 0.337 |
| live | cross | same_dir | 30 | 43 | 339 | 0.036 | 0.039 | -0.003 | -0.01 | -0.007 | -0.007 | 0.001 | 0.01 | 0.442 | 0.351 |
| live | cross | opposite_dir | 30 | 108 | 274 | -0.033 | 0.067 | -0.101 | -0.70 | -0.033 | 0.003 | -0.035 | -0.68 | 0.444 | 0.328 |
| replay | conf | same_dir | 5 | 273 | 6583 | 0.040 | 0.037 | 0.002 | 0.03 | 0.017 | 0.015 | 0.002 | 0.07 | 0.436 | 0.372 |
| replay | conf | opposite_dir | 5 | 2155 | 4701 | 0.074 | 0.021 | 0.053 | 1.45 | 0.029 | 0.008 | 0.021 | 1.50 | 0.428 | 0.350 |
| replay | conf | same_dir | 15 | 986 | 5870 | 0.015 | 0.041 | -0.026 | -0.54 | 0.004 | 0.017 | -0.013 | -0.75 | 0.458 | 0.360 |
| replay | conf | opposite_dir | 15 | 2856 | 4000 | 0.072 | 0.013 | 0.059 | 1.70 | 0.027 | 0.006 | 0.021 | 1.54 | 0.428 | 0.336 |
| replay | conf | same_dir | 30 | 1623 | 5233 | 0.031 | 0.039 | -0.008 | -0.21 | 0.013 | 0.016 | -0.003 | -0.19 | 0.457 | 0.349 |
| replay | conf | opposite_dir | 30 | 3480 | 3376 | 0.061 | 0.014 | 0.047 | 1.38 | 0.024 | 0.005 | 0.019 | 1.44 | 0.428 | 0.319 |
| replay | cross | same_dir | 5 | 459 | 7197 | 0.010 | 0.049 | -0.040 | -0.50 | 0.003 | 0.013 | -0.011 | -0.48 | 0.577 | 0.453 |
| replay | cross | opposite_dir | 5 | 1477 | 6179 | 0.085 | 0.038 | 0.047 | 1.01 | 0.028 | 0.009 | 0.018 | 1.27 | 0.515 | 0.448 |
| replay | cross | same_dir | 15 | 1039 | 6617 | 0.023 | 0.051 | -0.027 | -0.49 | 0.005 | 0.014 | -0.009 | -0.51 | 0.556 | 0.446 |
| replay | cross | opposite_dir | 15 | 1988 | 5668 | 0.072 | 0.038 | 0.034 | 0.80 | 0.023 | 0.009 | 0.014 | 1.01 | 0.508 | 0.444 |
| replay | cross | same_dir | 30 | 1557 | 6099 | 0.017 | 0.055 | -0.038 | -0.81 | 0.003 | 0.015 | -0.012 | -0.86 | 0.538 | 0.441 |
| replay | cross | opposite_dir | 30 | 2463 | 5193 | 0.058 | 0.041 | 0.017 | 0.44 | 0.020 | 0.009 | 0.011 | 0.88 | 0.498 | 0.443 |
| replaydir | conf | same_dir | 5 | 312 | 6544 | 0.016 | 0.039 | -0.023 | -0.29 | 0.011 | 0.015 | -0.005 | -0.15 | 0.452 | 0.371 |
| replaydir | conf | opposite_dir | 5 | 2564 | 4292 | 0.068 | 0.019 | 0.049 | 1.38 | 0.028 | 0.007 | 0.021 | 1.49 | 0.435 | 0.338 |
| replaydir | conf | same_dir | 15 | 1251 | 5605 | 0.013 | 0.043 | -0.030 | -0.71 | 0.005 | 0.017 | -0.013 | -0.82 | 0.450 | 0.358 |
| replaydir | conf | opposite_dir | 15 | 3517 | 3339 | 0.067 | 0.006 | 0.061 | 1.88 | 0.024 | 0.005 | 0.019 | 1.43 | 0.436 | 0.310 |
| replaydir | conf | same_dir | 30 | 2026 | 4830 | 0.017 | 0.046 | -0.028 | -0.79 | 0.009 | 0.018 | -0.009 | -0.67 | 0.447 | 0.344 |
| replaydir | conf | opposite_dir | 30 | 4174 | 2682 | 0.053 | 0.013 | 0.041 | 1.24 | 0.020 | 0.007 | 0.014 | 1.03 | 0.433 | 0.283 |
| replaydir | cross | same_dir | 5 | 525 | 7131 | 0.006 | 0.050 | -0.044 | -0.61 | -0.001 | 0.014 | -0.015 | -0.71 | 0.570 | 0.453 |
| replaydir | cross | opposite_dir | 5 | 1894 | 5762 | 0.089 | 0.033 | 0.056 | 1.28 | 0.027 | 0.008 | 0.019 | 1.41 | 0.521 | 0.441 |
| replaydir | cross | same_dir | 15 | 1297 | 6359 | 0.022 | 0.052 | -0.030 | -0.61 | 0.009 | 0.014 | -0.005 | -0.35 | 0.537 | 0.445 |
| replaydir | cross | opposite_dir | 15 | 2582 | 5074 | 0.082 | 0.029 | 0.054 | 1.36 | 0.025 | 0.006 | 0.019 | 1.52 | 0.505 | 0.438 |
| replaydir | cross | same_dir | 30 | 1905 | 5751 | 0.020 | 0.056 | -0.035 | -0.84 | 0.009 | 0.014 | -0.006 | -0.43 | 0.512 | 0.444 |
| replaydir | cross | opposite_dir | 30 | 3124 | 4532 | 0.055 | 0.042 | 0.013 | 0.34 | 0.016 | 0.010 | 0.006 | 0.47 | 0.500 | 0.433 |
| replaycand | conf | same_dir | 5 | 263 | 6593 | 0.018 | 0.038 | -0.021 | -0.25 | 0.005 | 0.015 | -0.010 | -0.32 | 0.445 | 0.372 |
| replaycand | conf | opposite_dir | 5 | 2507 | 4349 | 0.074 | 0.016 | 0.058 | 1.78 | 0.030 | 0.006 | 0.024 | 1.90 | 0.414 | 0.352 |
| replaycand | conf | same_dir | 15 | 1300 | 5556 | 0.021 | 0.041 | -0.021 | -0.49 | 0.011 | 0.016 | -0.005 | -0.33 | 0.445 | 0.358 |
| replaycand | conf | opposite_dir | 15 | 4581 | 2275 | 0.066 | -0.019 | 0.085 | 2.74 | 0.026 | -0.007 | 0.033 | 2.63 | 0.414 | 0.295 |
| replaycand | conf | same_dir | 30 | 2522 | 4334 | 0.007 | 0.055 | -0.048 | -1.42 | 0.004 | 0.021 | -0.016 | -1.26 | 0.439 | 0.337 |
| replaycand | conf | opposite_dir | 30 | 5345 | 1511 | 0.050 | -0.007 | 0.057 | 1.65 | 0.020 | -0.004 | 0.024 | 1.69 | 0.411 | 0.246 |
| replaycand | cross | same_dir | 5 | 433 | 7223 | 0.022 | 0.048 | -0.027 | -0.34 | -0.000 | 0.014 | -0.014 | -0.62 | 0.559 | 0.455 |
| replaycand | cross | opposite_dir | 5 | 1891 | 5765 | 0.079 | 0.036 | 0.043 | 1.06 | 0.025 | 0.009 | 0.016 | 1.28 | 0.489 | 0.451 |
| replaycand | cross | same_dir | 15 | 1401 | 6255 | 0.041 | 0.048 | -0.007 | -0.13 | 0.011 | 0.013 | -0.002 | -0.16 | 0.525 | 0.446 |
| replaycand | cross | opposite_dir | 15 | 3436 | 4220 | 0.065 | 0.032 | 0.033 | 0.90 | 0.020 | 0.007 | 0.013 | 1.11 | 0.477 | 0.447 |
| replaycand | cross | same_dir | 30 | 2360 | 5296 | 0.022 | 0.058 | -0.036 | -0.90 | 0.006 | 0.016 | -0.010 | -0.80 | 0.497 | 0.444 |
| replaycand | cross | opposite_dir | 30 | 4048 | 3608 | 0.058 | 0.034 | 0.024 | 0.63 | 0.019 | 0.006 | 0.012 | 1.01 | 0.464 | 0.456 |
| cap5 | conf | same_dir | 5 | 184 | 6672 | 0.017 | 0.038 | -0.021 | -0.20 | -0.015 | 0.016 | -0.031 | -0.76 | 0.446 | 0.372 |
| cap5 | conf | opposite_dir | 5 | 1571 | 5285 | 0.072 | 0.027 | 0.045 | 1.11 | 0.031 | 0.010 | 0.020 | 1.30 | 0.425 | 0.360 |
| cap5 | conf | same_dir | 15 | 1145 | 5711 | 0.038 | 0.037 | 0.000 | 0.01 | 0.008 | 0.016 | -0.009 | -0.50 | 0.462 | 0.357 |
| cap5 | conf | opposite_dir | 15 | 2665 | 4191 | 0.082 | 0.009 | 0.073 | 2.01 | 0.029 | 0.006 | 0.022 | 1.56 | 0.425 | 0.342 |
| cap5 | conf | same_dir | 30 | 1922 | 4934 | 0.025 | 0.042 | -0.017 | -0.44 | 0.005 | 0.019 | -0.014 | -1.01 | 0.461 | 0.340 |
| cap5 | conf | opposite_dir | 30 | 3416 | 3440 | 0.071 | 0.004 | 0.067 | 1.96 | 0.028 | 0.002 | 0.027 | 1.97 | 0.425 | 0.324 |
| cap5 | cross | same_dir | 5 | 816 | 6840 | 0.081 | 0.043 | 0.038 | 0.61 | 0.018 | 0.012 | 0.005 | 0.31 | 0.556 | 0.449 |
| cap5 | cross | opposite_dir | 5 | 2464 | 5192 | 0.104 | 0.020 | 0.084 | 1.99 | 0.026 | 0.007 | 0.019 | 1.43 | 0.518 | 0.433 |
| cap5 | cross | same_dir | 15 | 1700 | 5956 | 0.050 | 0.046 | 0.004 | 0.09 | 0.008 | 0.014 | -0.006 | -0.41 | 0.552 | 0.435 |
| cap5 | cross | opposite_dir | 15 | 3310 | 4346 | 0.090 | 0.014 | 0.076 | 1.95 | 0.021 | 0.007 | 0.014 | 1.11 | 0.517 | 0.418 |
| cap5 | cross | same_dir | 30 | 2311 | 5345 | 0.032 | 0.053 | -0.021 | -0.51 | 0.004 | 0.017 | -0.013 | -1.04 | 0.542 | 0.426 |
| cap5 | cross | opposite_dir | 30 | 3842 | 3814 | 0.086 | 0.007 | 0.079 | 2.08 | 0.022 | 0.004 | 0.018 | 1.43 | 0.510 | 0.411 |
| rawMR4 | conf | same_dir | 5 | 63 | 6793 | -0.017 | 0.038 | -0.055 | -0.34 | -0.006 | 0.015 | -0.021 | -0.28 | 0.413 | 0.374 |
| rawMR4 | conf | opposite_dir | 5 | 2390 | 4466 | 0.019 | 0.048 | -0.029 | -0.93 | 0.006 | 0.020 | -0.013 | -1.12 | 0.391 | 0.365 |
| rawMR4 | conf | same_dir | 15 | 626 | 6230 | 0.005 | 0.041 | -0.036 | -0.66 | 0.014 | 0.015 | -0.001 | -0.02 | 0.457 | 0.366 |
| rawMR4 | conf | opposite_dir | 15 | 4556 | 2300 | 0.033 | 0.047 | -0.014 | -0.43 | 0.011 | 0.022 | -0.011 | -0.82 | 0.378 | 0.368 |
| rawMR4 | conf | same_dir | 30 | 1737 | 5119 | 0.040 | 0.037 | 0.003 | 0.09 | 0.015 | 0.015 | -0.000 | -0.03 | 0.445 | 0.350 |
| rawMR4 | conf | opposite_dir | 30 | 5672 | 1184 | 0.032 | 0.065 | -0.033 | -0.76 | 0.012 | 0.031 | -0.019 | -1.11 | 0.374 | 0.375 |
| rawMR4 | cross | same_dir | 5 | 202 | 7454 | -0.091 | 0.051 | -0.141 | -1.28 | 0.002 | 0.013 | -0.011 | -0.34 | 0.624 | 0.456 |
| rawMR4 | cross | opposite_dir | 5 | 2167 | 5489 | 0.021 | 0.057 | -0.037 | -0.99 | 0.003 | 0.017 | -0.014 | -1.17 | 0.469 | 0.457 |
| rawMR4 | cross | same_dir | 15 | 960 | 6696 | 0.069 | 0.044 | 0.026 | 0.42 | 0.020 | 0.012 | 0.008 | 0.48 | 0.552 | 0.448 |
| rawMR4 | cross | opposite_dir | 15 | 4271 | 3385 | 0.028 | 0.070 | -0.042 | -1.16 | 0.006 | 0.021 | -0.015 | -1.34 | 0.456 | 0.467 |
| rawMR4 | cross | same_dir | 30 | 2118 | 5538 | 0.034 | 0.052 | -0.017 | -0.41 | 0.006 | 0.016 | -0.010 | -0.78 | 0.529 | 0.434 |
| rawMR4 | cross | opposite_dir | 30 | 5786 | 1870 | 0.042 | 0.061 | -0.019 | -0.43 | 0.011 | 0.019 | -0.009 | -0.65 | 0.451 | 0.491 |
| rawMR | conf | same_dir | 5 | 185 | 6671 | 0.032 | 0.038 | -0.006 | -0.06 | 0.007 | 0.015 | -0.008 | -0.21 | 0.427 | 0.373 |
| rawMR | conf | opposite_dir | 5 | 2209 | 4647 | 0.020 | 0.046 | -0.025 | -0.79 | 0.010 | 0.017 | -0.007 | -0.61 | 0.393 | 0.365 |
| rawMR | conf | same_dir | 15 | 1698 | 5158 | 0.028 | 0.041 | -0.013 | -0.36 | 0.015 | 0.015 | 0.000 | 0.02 | 0.418 | 0.360 |
| rawMR | conf | opposite_dir | 15 | 5317 | 1539 | 0.053 | -0.015 | 0.068 | 1.95 | 0.020 | -0.001 | 0.021 | 1.51 | 0.381 | 0.352 |
| rawMR | conf | same_dir | 30 | 3960 | 2896 | 0.036 | 0.040 | -0.004 | -0.15 | 0.011 | 0.020 | -0.009 | -0.78 | 0.413 | 0.322 |
| rawMR | conf | opposite_dir | 30 | 6670 | 186 | 0.040 | -0.064 | 0.104 | 1.47 | 0.016 | -0.029 | 0.045 | 1.39 | 0.376 | 0.328 |
| rawMR | cross | same_dir | 5 | 633 | 7023 | 0.049 | 0.047 | 0.002 | 0.03 | 0.008 | 0.013 | -0.005 | -0.26 | 0.548 | 0.453 |
| rawMR | cross | opposite_dir | 5 | 2554 | 5102 | 0.095 | 0.023 | 0.073 | 1.97 | 0.029 | 0.005 | 0.024 | 2.06 | 0.460 | 0.461 |
| rawMR | cross | same_dir | 15 | 2487 | 5169 | 0.064 | 0.039 | 0.025 | 0.63 | 0.017 | 0.011 | 0.007 | 0.55 | 0.506 | 0.439 |
| rawMR | cross | opposite_dir | 15 | 5689 | 1967 | 0.062 | 0.005 | 0.057 | 1.57 | 0.014 | 0.009 | 0.005 | 0.42 | 0.461 | 0.460 |
| rawMR | cross | same_dir | 30 | 4837 | 2819 | 0.050 | 0.042 | 0.008 | 0.21 | 0.011 | 0.017 | -0.006 | -0.52 | 0.493 | 0.406 |
| rawMR | cross | opposite_dir | 30 | 7367 | 289 | 0.050 | -0.029 | 0.078 | 0.88 | 0.014 | -0.024 | 0.039 | 1.49 | 0.459 | 0.502 |

### H3-B. Walk-forward: best filter (same/opposite fire, N, require/forbid) picked on earlier periods; kept vs dropped trades in the next period
| fires | entry_mode | exit | test_years | n_kept | n_dropped | R_kept | R_dropped | dR | se | z | ATR_kept | ATR_dropped | z_ATR | R_all |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| live | conf | hold | 2026Q3-2026Q4 | 58 | 191 | 0.100 | 0.003 | 0.096 | 0.151 | 0.64 | 0.048 | -0.010 | 0.93 | 0.026 |
| live | conf | ratchet | 2026Q3-2026Q4 | 54 | 195 | 0.063 | -0.014 | 0.077 | 0.156 | 0.50 | 0.017 | -0.015 | 0.51 | 0.002 |
| live | cross | hold | 2026Q3-2026Q4 | 170 | 104 | -0.050 | 0.218 | -0.268 | 0.179 | -1.50 | -0.016 | 0.056 | -1.20 | 0.052 |
| live | cross | ratchet | 2026Q3-2026Q4 | 228 | 46 | 0.016 | 0.101 | -0.085 | 0.216 | -0.39 | -0.005 | 0.017 | -0.28 | 0.030 |
| replay | conf | hold | 2018-2026 | 2084 | 4315 | 0.042 | 0.043 | -0.001 | 0.039 | -0.03 | 0.023 | 0.013 | 0.67 | 0.043 |
| replay | conf | ratchet | 2018-2026 | 2543 | 3856 | 0.032 | 0.045 | -0.013 | 0.034 | -0.40 | 0.016 | 0.011 | 0.35 | 0.040 |
| replay | cross | hold | 2018-2026 | 1269 | 5870 | 0.092 | 0.047 | 0.046 | 0.050 | 0.92 | 0.029 | 0.012 | 1.13 | 0.055 |
| replay | cross | ratchet | 2018-2026 | 1269 | 5870 | 0.085 | 0.047 | 0.038 | 0.048 | 0.79 | 0.025 | 0.011 | 0.99 | 0.054 |
| replaydir | conf | hold | 2018-2026 | 3090 | 3309 | 0.056 | 0.030 | 0.026 | 0.035 | 0.74 | 0.026 | 0.007 | 1.36 | 0.043 |
| replaydir | conf | ratchet | 2018-2026 | 3845 | 2554 | 0.049 | 0.026 | 0.024 | 0.034 | 0.70 | 0.016 | 0.009 | 0.50 | 0.040 |
| replaydir | cross | hold | 2018-2026 | 2109 | 5030 | 0.083 | 0.043 | 0.041 | 0.042 | 0.98 | 0.027 | 0.009 | 1.39 | 0.055 |
| replaydir | cross | ratchet | 2018-2026 | 1673 | 5466 | 0.089 | 0.043 | 0.046 | 0.044 | 1.06 | 0.023 | 0.011 | 0.88 | 0.054 |
| replaycand | conf | hold | 2018-2026 | 2496 | 3903 | 0.064 | 0.030 | 0.034 | 0.034 | 1.01 | 0.027 | 0.009 | 1.36 | 0.043 |
| replaycand | conf | ratchet | 2018-2026 | 2943 | 3456 | 0.067 | 0.017 | 0.051 | 0.031 | 1.62 | 0.023 | 0.005 | 1.52 | 0.040 |
| replaycand | cross | hold | 2018-2026 | 1429 | 5710 | 0.082 | 0.048 | 0.034 | 0.045 | 0.75 | 0.017 | 0.014 | 0.20 | 0.055 |
| replaycand | cross | ratchet | 2018-2026 | 1429 | 5710 | 0.081 | 0.047 | 0.034 | 0.044 | 0.78 | 0.017 | 0.013 | 0.31 | 0.054 |
| cap5 | conf | hold | 2018-2026 | 2228 | 4171 | 0.077 | 0.025 | 0.052 | 0.039 | 1.34 | 0.027 | 0.010 | 1.11 | 0.043 |
| cap5 | conf | ratchet | 2018-2026 | 2228 | 4171 | 0.070 | 0.024 | 0.046 | 0.037 | 1.24 | 0.021 | 0.009 | 0.87 | 0.040 |
| cap5 | cross | hold | 2018-2026 | 1612 | 5527 | 0.084 | 0.046 | 0.038 | 0.049 | 0.78 | 0.023 | 0.012 | 0.70 | 0.055 |
| cap5 | cross | ratchet | 2018-2026 | 892 | 6247 | 0.102 | 0.047 | 0.055 | 0.062 | 0.87 | 0.028 | 0.012 | 0.80 | 0.054 |
| rawMR4 | conf | hold | 2018-2026 | 2170 | 4229 | 0.037 | 0.046 | -0.009 | 0.036 | -0.25 | 0.017 | 0.016 | 0.08 | 0.043 |
| rawMR4 | conf | ratchet | 2018-2026 | 2401 | 3998 | 0.026 | 0.048 | -0.022 | 0.033 | -0.66 | 0.009 | 0.016 | -0.59 | 0.040 |
| rawMR4 | cross | hold | 2018-2026 | 4048 | 3091 | 0.028 | 0.090 | -0.062 | 0.039 | -1.60 | 0.005 | 0.027 | -1.76 | 0.055 |
| rawMR4 | cross | ratchet | 2018-2026 | 2379 | 4760 | -0.008 | 0.085 | -0.093 | 0.040 | -2.34 | -0.005 | 0.023 | -2.16 | 0.054 |
| rawMR | conf | hold | 2018-2026 | 4155 | 2244 | 0.042 | 0.045 | -0.003 | 0.035 | -0.09 | 0.012 | 0.023 | -0.78 | 0.043 |
| rawMR | conf | ratchet | 2018-2026 | 4192 | 2207 | 0.058 | 0.007 | 0.051 | 0.032 | 1.57 | 0.018 | 0.003 | 1.25 | 0.040 |
| rawMR | cross | hold | 2018-2026 | 1751 | 5388 | 0.083 | 0.045 | 0.038 | 0.043 | 0.88 | 0.021 | 0.013 | 0.59 | 0.055 |
| rawMR | cross | ratchet | 2018-2026 | 1751 | 5388 | 0.081 | 0.045 | 0.035 | 0.041 | 0.85 | 0.020 | 0.012 | 0.63 | 0.054 |

### H4. Monitor-fire markout (ATR, in the fire direction, from the next open) by the state of the brief
| fires | horizon | state | n | N | mean | se | z |
|---|---|---|---|---|---|---|---|
| live | mo15 | against_brief | 525 | 78 | -0.0093 | 0.0096 | -0.97 |
| live | mo30 | against_brief | 516 | 78 | -0.0138 | 0.0158 | -0.87 |
| live | mo60 | against_brief | 489 | 78 | -0.0493 | 0.0194 | -2.55 |
| live | mo_close | against_brief | 534 | 78 | -0.0759 | 0.0504 | -1.50 |
| live | mo30 | with_brief | 567 | 86 | -0.0056 | 0.0185 | -0.30 |
| live | mo30 | with_minus_against | 1083 | 86 | 0.0082 | 0.0270 | 0.30 |
| live | mo60 | with_brief | 561 | 86 | 0.0133 | 0.0215 | 0.62 |
| live | mo60 | with_minus_against | 1050 | 86 | 0.0627 | 0.0310 | 2.02 |
| live | mo15 | with_brief | 583 | 87 | -0.0023 | 0.0109 | -0.21 |
| live | mo15 | with_minus_against | 1108 | 87 | 0.0070 | 0.0161 | 0.44 |
| live | mo_close | with_brief | 593 | 87 | 0.0626 | 0.0424 | 1.48 |
| live | mo_close | with_minus_against | 1127 | 87 | 0.1385 | 0.0680 | 2.04 |
| live | mo15 | no_brief_open | 1951 | 120 | -0.0080 | 0.0058 | -1.38 |
| live | mo30 | no_brief_open | 1925 | 120 | -0.0118 | 0.0078 | -1.51 |
| live | mo60 | no_brief_open | 1892 | 120 | -0.0214 | 0.0121 | -1.77 |
| live | mo_close | no_brief_open | 1971 | 121 | -0.0437 | 0.0274 | -1.59 |
| replay | mo15 | with_brief | 4247 | 1131 | 0.0028 | 0.0055 | 0.51 |
| replay | mo15 | with_minus_against | 14399 | 1131 | 0.0034 | 0.0073 | 0.46 |
| replay | mo30 | with_brief | 4247 | 1131 | -0.0002 | 0.0080 | -0.03 |
| replay | mo30 | with_minus_against | 14399 | 1131 | 0.0049 | 0.0110 | 0.44 |
| replay | mo60 | with_brief | 4247 | 1131 | -0.0096 | 0.0103 | -0.94 |
| replay | mo60 | with_minus_against | 14399 | 1131 | 0.0019 | 0.0145 | 0.13 |
| replay | mo_close | with_brief | 4247 | 1131 | 0.0022 | 0.0217 | 0.10 |
| replay | mo_close | with_minus_against | 14399 | 1131 | 0.0197 | 0.0300 | 0.66 |
| replay | mo15 | against_brief | 10152 | 1780 | -0.0006 | 0.0039 | -0.15 |
| replay | mo30 | against_brief | 10152 | 1780 | -0.0051 | 0.0058 | -0.88 |
| replay | mo60 | against_brief | 10152 | 1780 | -0.0115 | 0.0077 | -1.49 |
| replay | mo_close | against_brief | 10152 | 1780 | -0.0176 | 0.0153 | -1.15 |
| replay | mo15 | no_brief_open | 20636 | 2254 | 0.0041 | 0.0025 | 1.66 |
| replay | mo30 | no_brief_open | 20641 | 2254 | 0.0027 | 0.0036 | 0.75 |
| replay | mo60 | no_brief_open | 20641 | 2254 | -0.0025 | 0.0047 | -0.52 |
| replay | mo_close | no_brief_open | 20641 | 2254 | -0.0198 | 0.0090 | -2.20 |
| replaydir | mo15 | against_brief | 14099 | 1926 | 0.0005 | 0.0032 | 0.16 |
| replaydir | mo30 | against_brief | 14099 | 1926 | -0.0002 | 0.0049 | -0.05 |
| replaydir | mo60 | against_brief | 14099 | 1926 | -0.0027 | 0.0068 | -0.40 |
| replaydir | mo_close | against_brief | 14099 | 1926 | -0.0092 | 0.0139 | -0.66 |
| replaydir | mo15 | with_brief | 18706 | 2122 | 0.0008 | 0.0026 | 0.32 |
| replaydir | mo15 | with_minus_against | 32805 | 2122 | 0.0003 | 0.0047 | 0.07 |
| replaydir | mo30 | with_brief | 18706 | 2122 | -0.0009 | 0.0038 | -0.23 |
| replaydir | mo30 | with_minus_against | 32805 | 2122 | -0.0006 | 0.0075 | -0.08 |
| replaydir | mo60 | with_brief | 18706 | 2122 | -0.0030 | 0.0051 | -0.59 |
| replaydir | mo60 | with_minus_against | 32805 | 2122 | -0.0003 | 0.0106 | -0.03 |
| replaydir | mo_close | with_brief | 18706 | 2122 | 0.0052 | 0.0109 | 0.48 |
| replaydir | mo_close | with_minus_against | 32805 | 2122 | 0.0144 | 0.0239 | 0.60 |
| replaydir | mo15 | no_brief_open | 35046 | 2295 | 0.0039 | 0.0017 | 2.32 |
| replaydir | mo30 | no_brief_open | 35051 | 2295 | 0.0031 | 0.0022 | 1.46 |
| replaydir | mo60 | no_brief_open | 35051 | 2295 | 0.0007 | 0.0025 | 0.28 |
| replaydir | mo_close | no_brief_open | 35051 | 2295 | -0.0041 | 0.0035 | -1.18 |
| replaycand | mo15 | against_brief | 17562 | 2224 | -0.0004 | 0.0014 | -0.30 |
| replaycand | mo30 | against_brief | 17562 | 2224 | -0.0013 | 0.0024 | -0.54 |
| replaycand | mo60 | against_brief | 17561 | 2224 | -0.0055 | 0.0038 | -1.44 |
| replaycand | mo_close | against_brief | 17562 | 2224 | -0.0161 | 0.0101 | -1.60 |
| replaycand | mo15 | with_brief | 14391 | 2230 | -0.0008 | 0.0015 | -0.51 |
| replaycand | mo15 | with_minus_against | 31953 | 2230 | -0.0003 | 0.0025 | -0.13 |
| replaycand | mo30 | with_brief | 14391 | 2230 | -0.0019 | 0.0023 | -0.83 |
| replaycand | mo30 | with_minus_against | 31953 | 2230 | -0.0006 | 0.0043 | -0.15 |
| replaycand | mo60 | with_brief | 14389 | 2230 | -0.0037 | 0.0036 | -1.05 |
| replaycand | mo60 | with_minus_against | 31950 | 2230 | 0.0017 | 0.0069 | 0.26 |
| replaycand | mo_close | with_brief | 14391 | 2230 | 0.0070 | 0.0094 | 0.74 |
| replaycand | mo_close | with_minus_against | 31953 | 2230 | 0.0230 | 0.0185 | 1.24 |
| replaycand | mo15 | no_brief_open | 25743 | 2321 | 0.0006 | 0.0009 | 0.63 |
| replaycand | mo30 | no_brief_open | 25747 | 2321 | -0.0012 | 0.0011 | -1.02 |
| replaycand | mo60 | no_brief_open | 25747 | 2321 | -0.0038 | 0.0015 | -2.58 |
| replaycand | mo_close | no_brief_open | 25747 | 2321 | -0.0090 | 0.0032 | -2.83 |
| cap5 | mo15 | with_brief | 1987 | 723 | -0.0064 | 0.0069 | -0.92 |
| cap5 | mo15 | with_minus_against | 7625 | 723 | -0.0089 | 0.0090 | -0.99 |
| cap5 | mo30 | with_brief | 1987 | 723 | -0.0076 | 0.0098 | -0.77 |
| cap5 | mo30 | with_minus_against | 7625 | 723 | -0.0097 | 0.0129 | -0.75 |
| cap5 | mo60 | with_brief | 1987 | 723 | -0.0283 | 0.0128 | -2.21 |
| cap5 | mo60 | with_minus_against | 7625 | 723 | -0.0180 | 0.0170 | -1.06 |
| cap5 | mo_close | with_brief | 1987 | 723 | -0.0241 | 0.0255 | -0.95 |
| cap5 | mo_close | with_minus_against | 7625 | 723 | -0.0175 | 0.0356 | -0.49 |
| cap5 | mo15 | against_brief | 5638 | 1450 | 0.0025 | 0.0047 | 0.54 |
| cap5 | mo30 | against_brief | 5638 | 1450 | 0.0021 | 0.0068 | 0.31 |
| cap5 | mo60 | against_brief | 5638 | 1450 | -0.0102 | 0.0089 | -1.15 |
| cap5 | mo_close | against_brief | 5638 | 1450 | -0.0067 | 0.0193 | -0.35 |
| cap5 | mo15 | no_brief_open | 12135 | 2101 | 0.0030 | 0.0028 | 1.07 |
| cap5 | mo30 | no_brief_open | 12140 | 2101 | -0.0011 | 0.0041 | -0.26 |
| cap5 | mo60 | no_brief_open | 12140 | 2101 | -0.0051 | 0.0053 | -0.97 |
| cap5 | mo_close | no_brief_open | 12140 | 2101 | -0.0264 | 0.0099 | -2.67 |
| rawMR4 | mo60 | with_brief | 16587 | 2130 | -0.0016 | 0.0028 | -0.57 |
| rawMR4 | mo60 | with_minus_against | 51849 | 2130 | 0.0008 | 0.0041 | 0.20 |
| rawMR4 | mo30 | with_brief | 17734 | 2150 | -0.0003 | 0.0017 | -0.17 |
| rawMR4 | mo30 | with_minus_against | 56196 | 2150 | -0.0001 | 0.0023 | -0.03 |
| rawMR4 | mo15 | with_brief | 18337 | 2154 | 0.0015 | 0.0011 | 1.40 |
| rawMR4 | mo15 | with_minus_against | 58404 | 2154 | 0.0013 | 0.0013 | 0.93 |
| rawMR4 | mo_close | with_brief | 19048 | 2161 | 0.0052 | 0.0079 | 0.65 |
| rawMR4 | mo_close | with_minus_against | 60825 | 2161 | 0.0149 | 0.0122 | 1.22 |
| rawMR4 | mo60 | no_brief_open | 35444 | 2263 | -0.0028 | 0.0016 | -1.71 |
| rawMR4 | mo30 | no_brief_open | 38382 | 2269 | -0.0006 | 0.0011 | -0.58 |
| rawMR4 | mo15 | no_brief_open | 39980 | 2276 | 0.0003 | 0.0007 | 0.48 |
| rawMR4 | mo_close | no_brief_open | 41560 | 2277 | -0.0076 | 0.0041 | -1.85 |
| rawMR4 | mo60 | against_brief | 35262 | 2284 | -0.0024 | 0.0022 | -1.10 |
| rawMR4 | mo15 | against_brief | 40067 | 2287 | 0.0003 | 0.0007 | 0.35 |
| rawMR4 | mo30 | against_brief | 38462 | 2287 | -0.0002 | 0.0012 | -0.17 |
| rawMR4 | mo_close | against_brief | 41777 | 2291 | -0.0097 | 0.0062 | -1.56 |
| rawMR | mo60 | against_brief | 54527 | 2296 | -0.0043 | 0.0020 | -2.17 |
| rawMR | mo30 | against_brief | 59614 | 2299 | -0.0017 | 0.0011 | -1.61 |
| rawMR | mo15 | against_brief | 62110 | 2300 | -0.0002 | 0.0006 | -0.37 |
| rawMR | mo_close | against_brief | 64639 | 2302 | -0.0081 | 0.0058 | -1.39 |
| rawMR | mo60 | no_brief_open | 65936 | 2309 | -0.0014 | 0.0008 | -1.68 |
| rawMR | mo60 | with_brief | 46106 | 2312 | 0.0009 | 0.0020 | 0.46 |
| rawMR | mo60 | with_minus_against | 100633 | 2312 | 0.0052 | 0.0037 | 1.40 |
| rawMR | mo30 | no_brief_open | 72074 | 2314 | -0.0006 | 0.0006 | -1.12 |
| rawMR | mo30 | with_brief | 50168 | 2314 | 0.0020 | 0.0011 | 1.78 |
| rawMR | mo30 | with_minus_against | 109782 | 2314 | 0.0037 | 0.0020 | 1.87 |
| rawMR | mo15 | no_brief_open | 75279 | 2315 | 0.0007 | 0.0004 | 1.58 |
| rawMR | mo15 | with_brief | 52376 | 2316 | 0.0017 | 0.0007 | 2.52 |
| rawMR | mo15 | with_minus_against | 114486 | 2316 | 0.0019 | 0.0011 | 1.75 |
| rawMR | mo_close | with_brief | 54648 | 2316 | 0.0054 | 0.0056 | 0.97 |
| rawMR | mo_close | with_minus_against | 119287 | 2316 | 0.0136 | 0.0112 | 1.21 |
| rawMR | mo_close | no_brief_open | 78480 | 2317 | -0.0041 | 0.0016 | -2.55 |

### H4-B. with-brief minus against-brief, by year (each year is out of sample: the rule has no fitted parameter)
| fires | year | horizon | n | mean | se | z |
|---|---|---|---|---|---|---|
| live | 2026 | mo30 | 1083 | 0.0082 | 0.0270 | 0.30 |
| live | 2026 | mo60 | 1050 | 0.0627 | 0.0310 | 2.02 |
| live | 2026 | mo15 | 1108 | 0.0070 | 0.0161 | 0.44 |
| live | 2026 | mo_close | 1127 | 0.1385 | 0.0680 | 2.04 |
| replay | 2017 | mo15 | 1104 | 0.0123 | 0.0229 | 0.54 |
| replay | 2017 | mo30 | 1104 | 0.0382 | 0.0340 | 1.12 |
| replay | 2017 | mo60 | 1104 | 0.0541 | 0.0408 | 1.33 |
| replay | 2017 | mo_close | 1104 | 0.2684 | 0.0872 | 3.08 |
| replay | 2026 | mo15 | 1190 | 0.0499 | 0.0320 | 1.56 |
| replay | 2026 | mo30 | 1190 | 0.0397 | 0.0493 | 0.80 |
| replay | 2026 | mo60 | 1190 | 0.0950 | 0.0663 | 1.43 |
| replay | 2026 | mo_close | 1190 | 0.2483 | 0.1150 | 2.16 |
| replay | 2022 | mo15 | 1765 | 0.0126 | 0.0237 | 0.53 |
| replay | 2022 | mo30 | 1765 | 0.0179 | 0.0294 | 0.61 |
| replay | 2022 | mo60 | 1765 | 0.0103 | 0.0384 | 0.27 |
| replay | 2022 | mo_close | 1765 | 0.0146 | 0.0869 | 0.17 |
| replay | 2025 | mo15 | 1403 | -0.0071 | 0.0244 | -0.29 |
| replay | 2025 | mo30 | 1403 | -0.0135 | 0.0398 | -0.34 |
| replay | 2025 | mo60 | 1403 | -0.0151 | 0.0511 | -0.29 |
| replay | 2025 | mo_close | 1403 | -0.0425 | 0.0936 | -0.45 |
| replay | 2019 | mo15 | 1617 | 0.0239 | 0.0228 | 1.05 |
| replay | 2019 | mo30 | 1617 | 0.0479 | 0.0348 | 1.37 |
| replay | 2019 | mo60 | 1617 | 0.0629 | 0.0410 | 1.53 |
| replay | 2019 | mo_close | 1617 | 0.0511 | 0.0812 | 0.63 |
| replay | 2024 | mo15 | 1367 | 0.0083 | 0.0216 | 0.38 |
| replay | 2024 | mo30 | 1367 | -0.0081 | 0.0332 | -0.24 |
| replay | 2024 | mo60 | 1367 | 0.0036 | 0.0493 | 0.07 |
| replay | 2024 | mo_close | 1367 | 0.0678 | 0.1009 | 0.67 |
| replay | 2020 | mo15 | 1342 | -0.0366 | 0.0222 | -1.65 |
| replay | 2023 | mo15 | 1554 | 0.0037 | 0.0200 | 0.18 |
| replay | 2020 | mo30 | 1342 | -0.0284 | 0.0303 | -0.93 |
| replay | 2023 | mo30 | 1554 | -0.0110 | 0.0287 | -0.39 |
| replay | 2020 | mo60 | 1342 | -0.1038 | 0.0454 | -2.29 |
| replay | 2023 | mo60 | 1554 | 0.0058 | 0.0404 | 0.14 |
| replay | 2020 | mo_close | 1342 | -0.0788 | 0.0939 | -0.84 |
| replay | 2023 | mo_close | 1554 | -0.0543 | 0.0827 | -0.66 |
| replay | 2021 | mo15 | 1479 | -0.0258 | 0.0222 | -1.16 |
| replay | 2021 | mo30 | 1479 | -0.0346 | 0.0356 | -0.97 |
| replay | 2021 | mo60 | 1479 | -0.0509 | 0.0435 | -1.17 |
| replay | 2021 | mo_close | 1479 | -0.1417 | 0.0788 | -1.80 |
| replay | 2018 | mo15 | 1578 | -0.0061 | 0.0196 | -0.31 |
| replay | 2018 | mo30 | 1578 | -0.0016 | 0.0295 | -0.06 |
| replay | 2018 | mo60 | 1578 | -0.0253 | 0.0378 | -0.67 |
| replay | 2018 | mo_close | 1578 | -0.0280 | 0.1028 | -0.27 |
| replaydir | 2017 | mo15 | 2448 | 0.0004 | 0.0162 | 0.02 |
| replaydir | 2017 | mo30 | 2448 | 0.0110 | 0.0262 | 0.42 |
| replaydir | 2017 | mo60 | 2448 | 0.0424 | 0.0339 | 1.25 |
| replaydir | 2017 | mo_close | 2448 | 0.2049 | 0.0704 | 2.91 |
| replaydir | 2026 | mo15 | 2839 | 0.0132 | 0.0187 | 0.71 |
| replaydir | 2026 | mo30 | 2839 | 0.0067 | 0.0301 | 0.22 |
| replaydir | 2026 | mo60 | 2839 | 0.0472 | 0.0421 | 1.12 |
| replaydir | 2026 | mo_close | 2839 | 0.1778 | 0.0875 | 2.03 |
| replaydir | 2024 | mo15 | 3126 | -0.0011 | 0.0159 | -0.07 |
| replaydir | 2024 | mo30 | 3126 | -0.0038 | 0.0240 | -0.16 |
| replaydir | 2024 | mo60 | 3126 | -0.0146 | 0.0378 | -0.39 |
| replaydir | 2024 | mo_close | 3126 | 0.0625 | 0.0854 | 0.73 |
| replaydir | 2020 | mo15 | 3134 | -0.0276 | 0.0140 | -1.98 |
| replaydir | 2020 | mo30 | 3134 | -0.0433 | 0.0207 | -2.09 |
| replaydir | 2020 | mo60 | 3134 | -0.0779 | 0.0357 | -2.18 |
| replaydir | 2020 | mo_close | 3134 | -0.0355 | 0.0755 | -0.47 |
| replaydir | 2022 | mo15 | 3913 | 0.0005 | 0.0135 | 0.04 |
| replaydir | 2022 | mo30 | 3913 | 0.0012 | 0.0205 | 0.06 |
| replaydir | 2022 | mo60 | 3913 | -0.0026 | 0.0293 | -0.09 |
| replaydir | 2022 | mo_close | 3913 | -0.0357 | 0.0745 | -0.48 |
| replaydir | 2019 | mo15 | 3644 | 0.0285 | 0.0131 | 2.18 |
| replaydir | 2019 | mo30 | 3644 | 0.0309 | 0.0204 | 1.51 |
| replaydir | 2019 | mo60 | 3644 | 0.0275 | 0.0291 | 0.95 |
| replaydir | 2019 | mo_close | 3644 | 0.0171 | 0.0635 | 0.27 |
| replaydir | 2025 | mo15 | 3269 | 0.0057 | 0.0168 | 0.34 |
| replaydir | 2025 | mo30 | 3269 | 0.0060 | 0.0292 | 0.20 |
| replaydir | 2025 | mo60 | 3269 | 0.0114 | 0.0398 | 0.29 |
| replaydir | 2025 | mo_close | 3269 | 0.0203 | 0.0859 | 0.24 |
| replaydir | 2018 | mo15 | 3621 | -0.0100 | 0.0139 | -0.71 |
| replaydir | 2018 | mo30 | 3621 | -0.0055 | 0.0214 | -0.26 |
| replaydir | 2018 | mo60 | 3621 | -0.0219 | 0.0298 | -0.73 |
| replaydir | 2018 | mo_close | 3621 | -0.0290 | 0.0757 | -0.38 |
| replaydir | 2021 | mo15 | 3349 | -0.0050 | 0.0130 | -0.38 |
| replaydir | 2021 | mo30 | 3349 | -0.0011 | 0.0238 | -0.04 |
| replaydir | 2021 | mo60 | 3349 | -0.0067 | 0.0305 | -0.22 |
| replaydir | 2021 | mo_close | 3349 | -0.1237 | 0.0640 | -1.93 |
| replaydir | 2023 | mo15 | 3462 | -0.0021 | 0.0138 | -0.15 |
| replaydir | 2023 | mo30 | 3462 | -0.0098 | 0.0218 | -0.45 |
| replaydir | 2023 | mo60 | 3462 | 0.0053 | 0.0296 | 0.18 |
| replaydir | 2023 | mo_close | 3462 | -0.0235 | 0.0648 | -0.36 |
| replaycand | 2017 | mo15 | 2328 | -0.0158 | 0.0093 | -1.70 |
| replaycand | 2017 | mo30 | 2328 | -0.0153 | 0.0171 | -0.89 |
| replaycand | 2017 | mo60 | 2328 | -0.0087 | 0.0264 | -0.33 |
| replaycand | 2017 | mo_close | 2328 | 0.1414 | 0.0580 | 2.44 |
| replaycand | 2026 | mo15 | 2798 | 0.0034 | 0.0098 | 0.35 |
| replaycand | 2026 | mo30 | 2798 | 0.0005 | 0.0162 | 0.03 |
| replaycand | 2026 | mo60 | 2798 | 0.0195 | 0.0252 | 0.78 |
| replaycand | 2026 | mo_close | 2798 | 0.0744 | 0.0594 | 1.25 |
| replaycand | 2019 | mo15 | 3875 | 0.0072 | 0.0068 | 1.07 |
| replaycand | 2021 | mo15 | 3170 | -0.0015 | 0.0073 | -0.21 |
| replaycand | 2019 | mo30 | 3875 | 0.0070 | 0.0118 | 0.59 |
| replaycand | 2021 | mo30 | 3170 | -0.0010 | 0.0128 | -0.08 |
| replaycand | 2019 | mo60 | 3872 | 0.0134 | 0.0190 | 0.71 |
| replaycand | 2021 | mo60 | 3170 | 0.0006 | 0.0219 | 0.03 |
| replaycand | 2019 | mo_close | 3875 | -0.0161 | 0.0519 | -0.31 |
| replaycand | 2021 | mo_close | 3170 | -0.0902 | 0.0534 | -1.69 |
| replaycand | 2020 | mo15 | 3023 | -0.0144 | 0.0071 | -2.02 |
| replaycand | 2023 | mo15 | 3225 | -0.0024 | 0.0068 | -0.35 |
| replaycand | 2020 | mo30 | 3023 | -0.0128 | 0.0135 | -0.94 |
| replaycand | 2023 | mo30 | 3225 | 0.0058 | 0.0119 | 0.49 |
| replaycand | 2020 | mo60 | 3023 | -0.0153 | 0.0231 | -0.66 |
| replaycand | 2023 | mo60 | 3225 | 0.0179 | 0.0193 | 0.93 |
| replaycand | 2020 | mo_close | 3023 | 0.0461 | 0.0599 | 0.77 |
| replaycand | 2023 | mo_close | 3225 | 0.0478 | 0.0510 | 0.94 |
| replaycand | 2025 | mo15 | 3092 | 0.0101 | 0.0083 | 1.22 |
| replaycand | 2025 | mo30 | 3092 | 0.0114 | 0.0146 | 0.78 |
| replaycand | 2025 | mo60 | 3092 | 0.0148 | 0.0235 | 0.63 |
| replaycand | 2025 | mo_close | 3092 | 0.0788 | 0.0661 | 1.19 |
| replaycand | 2022 | mo15 | 3686 | 0.0074 | 0.0077 | 0.96 |
| replaycand | 2022 | mo30 | 3686 | 0.0113 | 0.0129 | 0.88 |
| replaycand | 2022 | mo60 | 3686 | 0.0163 | 0.0201 | 0.81 |
| replaycand | 2022 | mo_close | 3686 | 0.0051 | 0.0631 | 0.08 |
| replaycand | 2024 | mo15 | 3080 | 0.0043 | 0.0079 | 0.55 |
| replaycand | 2024 | mo30 | 3080 | -0.0062 | 0.0139 | -0.45 |
| replaycand | 2024 | mo60 | 3080 | -0.0150 | 0.0218 | -0.69 |
| replaycand | 2024 | mo_close | 3080 | 0.0452 | 0.0630 | 0.72 |
| replaycand | 2018 | mo15 | 3676 | -0.0073 | 0.0072 | -1.02 |
| replaycand | 2018 | mo30 | 3676 | -0.0128 | 0.0116 | -1.10 |
| replaycand | 2018 | mo60 | 3676 | -0.0279 | 0.0190 | -1.47 |
| replaycand | 2018 | mo_close | 3676 | -0.0408 | 0.0539 | -0.76 |
| cap5 | 2017 | mo15 | 620 | -0.0081 | 0.0293 | -0.28 |
| cap5 | 2026 | mo15 | 661 | 0.0449 | 0.0397 | 1.13 |
| cap5 | 2017 | mo30 | 620 | 0.0295 | 0.0449 | 0.66 |
| cap5 | 2026 | mo30 | 661 | 0.0421 | 0.0593 | 0.71 |
| cap5 | 2017 | mo60 | 620 | 0.0431 | 0.0519 | 0.83 |
| cap5 | 2026 | mo60 | 661 | 0.0950 | 0.0741 | 1.28 |
| cap5 | 2017 | mo_close | 620 | 0.3116 | 0.1201 | 2.59 |
| cap5 | 2026 | mo_close | 661 | 0.2527 | 0.1379 | 1.83 |
| cap5 | 2022 | mo15 | 895 | 0.0082 | 0.0284 | 0.29 |
| cap5 | 2022 | mo30 | 895 | -0.0017 | 0.0341 | -0.05 |
| cap5 | 2022 | mo60 | 895 | -0.0265 | 0.0502 | -0.53 |
| cap5 | 2022 | mo_close | 895 | -0.1107 | 0.1051 | -1.05 |
| cap5 | 2025 | mo15 | 702 | -0.0189 | 0.0241 | -0.78 |
| cap5 | 2025 | mo30 | 702 | -0.0732 | 0.0412 | -1.78 |
| cap5 | 2025 | mo60 | 702 | -0.0907 | 0.0557 | -1.63 |
| cap5 | 2025 | mo_close | 702 | -0.1151 | 0.1126 | -1.02 |
| cap5 | 2021 | mo15 | 761 | -0.0411 | 0.0275 | -1.50 |
| cap5 | 2021 | mo30 | 761 | -0.0250 | 0.0358 | -0.70 |
| cap5 | 2021 | mo60 | 761 | -0.0563 | 0.0521 | -1.08 |
| cap5 | 2021 | mo_close | 761 | -0.1426 | 0.0983 | -1.45 |
| cap5 | 2024 | mo15 | 728 | -0.0133 | 0.0246 | -0.54 |
| cap5 | 2024 | mo30 | 728 | -0.0388 | 0.0385 | -1.01 |
| cap5 | 2024 | mo60 | 728 | -0.0418 | 0.0563 | -0.74 |
| cap5 | 2024 | mo_close | 728 | -0.0308 | 0.1327 | -0.23 |
| cap5 | 2019 | mo15 | 818 | 0.0029 | 0.0305 | 0.10 |
| cap5 | 2019 | mo30 | 818 | 0.0323 | 0.0421 | 0.77 |
| cap5 | 2019 | mo60 | 818 | 0.0549 | 0.0478 | 1.15 |
| cap5 | 2019 | mo_close | 818 | -0.0151 | 0.0948 | -0.16 |
| cap5 | 2023 | mo15 | 854 | 0.0018 | 0.0275 | 0.06 |
| cap5 | 2023 | mo30 | 854 | -0.0094 | 0.0406 | -0.23 |
| cap5 | 2023 | mo60 | 854 | 0.0369 | 0.0521 | 0.71 |
| cap5 | 2023 | mo_close | 854 | -0.0285 | 0.1085 | -0.26 |
| cap5 | 2020 | mo15 | 747 | -0.0378 | 0.0254 | -1.49 |
| cap5 | 2020 | mo30 | 747 | -0.0394 | 0.0349 | -1.13 |
| cap5 | 2020 | mo60 | 747 | -0.1222 | 0.0487 | -2.51 |
| cap5 | 2020 | mo_close | 747 | -0.1239 | 0.1024 | -1.21 |
| cap5 | 2018 | mo15 | 839 | -0.0281 | 0.0242 | -1.16 |
| cap5 | 2018 | mo30 | 839 | -0.0254 | 0.0344 | -0.74 |
| cap5 | 2018 | mo60 | 839 | -0.0661 | 0.0445 | -1.48 |
| cap5 | 2018 | mo_close | 839 | -0.0690 | 0.1040 | -0.66 |
| rawMR4 | 2017 | mo15 | 3104 | -0.0032 | 0.0062 | -0.51 |
| rawMR4 | 2017 | mo30 | 3002 | 0.0016 | 0.0103 | 0.16 |
| rawMR4 | 2017 | mo60 | 2786 | 0.0095 | 0.0167 | 0.57 |
| rawMR4 | 2017 | mo_close | 3227 | 0.0633 | 0.0403 | 1.57 |
| rawMR4 | 2026 | mo60 | 4997 | 0.0138 | 0.0143 | 0.97 |
| rawMR4 | 2026 | mo30 | 5422 | 0.0069 | 0.0080 | 0.87 |
| rawMR4 | 2026 | mo15 | 5654 | 0.0056 | 0.0045 | 1.25 |
| rawMR4 | 2026 | mo_close | 5878 | 0.0214 | 0.0353 | 0.61 |
| rawMR4 | 2022 | mo60 | 6180 | 0.0009 | 0.0125 | 0.07 |
| rawMR4 | 2022 | mo30 | 6699 | 0.0030 | 0.0069 | 0.44 |
| rawMR4 | 2022 | mo15 | 6950 | 0.0029 | 0.0041 | 0.70 |
| rawMR4 | 2022 | mo_close | 7223 | -0.0116 | 0.0428 | -0.27 |
| rawMR4 | 2025 | mo60 | 5407 | 0.0100 | 0.0148 | 0.68 |
| rawMR4 | 2025 | mo15 | 6090 | 0.0025 | 0.0052 | 0.49 |
| rawMR4 | 2025 | mo30 | 5857 | 0.0036 | 0.0085 | 0.43 |
| rawMR4 | 2025 | mo_close | 6367 | 0.0614 | 0.0409 | 1.50 |
| rawMR4 | 2024 | mo60 | 5406 | 0.0001 | 0.0123 | 0.01 |
| rawMR4 | 2020 | mo60 | 5111 | -0.0051 | 0.0120 | -0.43 |
| rawMR4 | 2021 | mo60 | 5353 | -0.0069 | 0.0128 | -0.54 |
| rawMR4 | 2024 | mo15 | 6142 | 0.0058 | 0.0041 | 1.40 |
| rawMR4 | 2024 | mo30 | 5895 | 0.0029 | 0.0070 | 0.42 |
| rawMR4 | 2019 | mo60 | 5478 | -0.0071 | 0.0122 | -0.58 |
| rawMR4 | 2024 | mo_close | 6415 | 0.0471 | 0.0465 | 1.01 |
| rawMR4 | 2020 | mo15 | 5774 | -0.0042 | 0.0035 | -1.19 |
| rawMR4 | 2020 | mo30 | 5544 | -0.0058 | 0.0065 | -0.89 |
| rawMR4 | 2021 | mo30 | 5813 | -0.0014 | 0.0069 | -0.20 |
| rawMR4 | 2023 | mo60 | 5623 | 0.0014 | 0.0110 | 0.13 |
| rawMR4 | 2019 | mo15 | 6170 | 0.0024 | 0.0038 | 0.63 |
| rawMR4 | 2019 | mo30 | 5931 | -0.0057 | 0.0069 | -0.83 |
| rawMR4 | 2019 | mo_close | 6435 | -0.0163 | 0.0313 | -0.52 |
| rawMR4 | 2021 | mo15 | 6043 | 0.0021 | 0.0038 | 0.56 |
| rawMR4 | 2023 | mo15 | 6305 | 0.0013 | 0.0039 | 0.34 |
| rawMR4 | 2023 | mo30 | 6096 | 0.0027 | 0.0065 | 0.42 |
| rawMR4 | 2020 | mo_close | 6013 | 0.0146 | 0.0362 | 0.40 |
| rawMR4 | 2021 | mo_close | 6293 | -0.0632 | 0.0386 | -1.64 |
| rawMR4 | 2023 | mo_close | 6571 | 0.0408 | 0.0293 | 1.39 |
| rawMR4 | 2018 | mo60 | 5508 | -0.0038 | 0.0122 | -0.31 |
| rawMR4 | 2018 | mo15 | 6172 | -0.0052 | 0.0042 | -1.25 |
| rawMR4 | 2018 | mo30 | 5937 | -0.0078 | 0.0070 | -1.11 |
| rawMR4 | 2018 | mo_close | 6403 | 0.0150 | 0.0383 | 0.39 |
| rawMR | 2017 | mo15 | 6752 | -0.0054 | 0.0050 | -1.07 |
| rawMR | 2017 | mo30 | 6527 | -0.0054 | 0.0090 | -0.60 |
| rawMR | 2017 | mo60 | 6032 | 0.0016 | 0.0158 | 0.10 |
| rawMR | 2017 | mo_close | 6980 | 0.0542 | 0.0421 | 1.29 |
| rawMR | 2026 | mo30 | 10774 | 0.0063 | 0.0065 | 0.98 |
| rawMR | 2026 | mo60 | 9829 | 0.0116 | 0.0118 | 0.99 |
| rawMR | 2026 | mo15 | 11262 | 0.0029 | 0.0038 | 0.78 |
| rawMR | 2026 | mo_close | 11746 | -0.0038 | 0.0329 | -0.11 |
| rawMR | 2019 | mo15 | 12471 | 0.0012 | 0.0031 | 0.37 |
| rawMR | 2019 | mo30 | 11973 | -0.0023 | 0.0061 | -0.38 |
| rawMR | 2019 | mo60 | 10975 | -0.0042 | 0.0114 | -0.37 |
| rawMR | 2025 | mo60 | 10436 | 0.0193 | 0.0131 | 1.47 |
| rawMR | 2019 | mo_close | 13037 | -0.0299 | 0.0314 | -0.95 |
| rawMR | 2018 | mo15 | 11903 | 0.0005 | 0.0036 | 0.15 |
| rawMR | 2020 | mo15 | 10862 | -0.0019 | 0.0032 | -0.58 |
| rawMR | 2025 | mo15 | 11953 | 0.0056 | 0.0038 | 1.49 |
| rawMR | 2018 | mo30 | 11440 | -0.0012 | 0.0058 | -0.20 |
| rawMR | 2020 | mo30 | 10421 | -0.0000 | 0.0062 | -0.01 |
| rawMR | 2021 | mo30 | 11331 | 0.0045 | 0.0053 | 0.85 |
| rawMR | 2025 | mo30 | 11400 | 0.0131 | 0.0070 | 1.87 |
| rawMR | 2018 | mo60 | 10480 | 0.0003 | 0.0109 | 0.02 |
| rawMR | 2020 | mo60 | 9601 | -0.0031 | 0.0130 | -0.24 |
| rawMR | 2021 | mo60 | 10375 | -0.0002 | 0.0101 | -0.02 |
| rawMR | 2023 | mo60 | 10884 | 0.0077 | 0.0097 | 0.79 |
| rawMR | 2018 | mo_close | 12360 | 0.0144 | 0.0366 | 0.39 |
| rawMR | 2020 | mo_close | 11316 | 0.0045 | 0.0345 | 0.13 |
| rawMR | 2025 | mo_close | 12507 | 0.0492 | 0.0344 | 1.43 |
| rawMR | 2021 | mo15 | 11813 | 0.0016 | 0.0027 | 0.60 |
| rawMR | 2022 | mo15 | 12859 | 0.0050 | 0.0037 | 1.36 |
| rawMR | 2023 | mo15 | 12400 | 0.0010 | 0.0028 | 0.37 |
| rawMR | 2022 | mo30 | 12355 | 0.0081 | 0.0066 | 1.23 |
| rawMR | 2023 | mo30 | 11880 | 0.0057 | 0.0052 | 1.11 |
| rawMR | 2022 | mo60 | 11412 | 0.0143 | 0.0120 | 1.19 |
| rawMR | 2021 | mo_close | 12263 | -0.0398 | 0.0340 | -1.17 |
| rawMR | 2022 | mo_close | 13399 | 0.0371 | 0.0405 | 0.92 |
| rawMR | 2023 | mo_close | 12916 | 0.0444 | 0.0280 | 1.58 |
| rawMR | 2024 | mo15 | 12211 | 0.0047 | 0.0030 | 1.53 |
| rawMR | 2024 | mo30 | 11681 | 0.0039 | 0.0056 | 0.69 |
| rawMR | 2024 | mo60 | 10609 | 0.0023 | 0.0104 | 0.22 |
| rawMR | 2024 | mo_close | 12763 | 0.0187 | 0.0381 | 0.49 |

### H4-C. Live fires by month and by half
| fires | period | horizon | n_with | n_against | with_minus_against_ATR | z |
|---|---|---|---|---|---|---|
| live | 2026-05 | mo15 | 142 | 242 | -0.0023 | -0.09 |
| live | 2026-05 | mo30 | 133 | 233 | 0.0130 | 0.30 |
| live | 2026-05 | mo60 | 129 | 206 | 0.1039 | 2.82 |
| live | 2026-05 | mo_close | 147 | 251 | 0.0726 | 0.71 |
| live | 2026-06 | mo15 | 84 | 65 | -0.0136 | -0.28 |
| live | 2026-06 | mo30 | 84 | 65 | -0.0719 | -0.74 |
| live | 2026-06 | mo60 | 84 | 65 | -0.0860 | -0.83 |
| live | 2026-06 | mo_close | 84 | 65 | 0.2766 | 0.71 |
| live | 2026-07 | mo15 | 91 | 46 | -0.0207 | -0.44 |
| live | 2026-07 | mo30 | 91 | 46 | -0.0294 | -0.39 |
| live | 2026-07 | mo60 | 91 | 46 | 0.0578 | 0.80 |
| live | 2026-07 | mo_close | 92 | 46 | 0.0990 | 0.83 |
| live | 2026-08 | mo15 | 74 | 69 | -0.0474 | -1.28 |
| live | 2026-08 | mo30 | 74 | 69 | -0.0477 | -1.14 |
| live | 2026-08 | mo60 | 74 | 69 | -0.0319 | -0.45 |
| live | 2026-08 | mo_close | 74 | 69 | 0.0561 | 0.72 |
| live | 2026-09 | mo15 | 75 | 18 | 0.0951 | 2.06 |
| live | 2026-09 | mo30 | 72 | 18 | 0.0888 | 1.26 |
| live | 2026-09 | mo60 | 70 | 18 | 0.1524 | 1.59 |
| live | 2026-09 | mo_close | 76 | 18 | 0.4179 | 2.45 |
| live | 2026-10 | mo15 | 66 | 54 | 0.0610 | 1.62 |
| live | 2026-10 | mo30 | 62 | 54 | 0.0853 | 1.10 |
| live | 2026-10 | mo60 | 62 | 54 | 0.1247 | 1.61 |
| live | 2026-10 | mo_close | 69 | 54 | 0.2784 | 1.44 |
| live | 2026-11 | mo15 | 51 | 31 | 0.1047 | 1.21 |
| live | 2026-11 | mo30 | 51 | 31 | 0.2440 | 2.35 |
| live | 2026-11 | mo60 | 51 | 31 | 0.3141 | 3.49 |
| live | 2026-11 | mo_close | 51 | 31 | 0.3838 | 1.63 |
| live | first_half | mo15 | 317 | 353 | -0.0135 | -0.65 |
| live | first_half | mo30 | 308 | 344 | -0.0301 | -0.76 |
| live | first_half | mo60 | 304 | 317 | 0.0316 | 0.72 |
| live | first_half | mo_close | 323 | 362 | 0.0949 | 0.96 |
| live | second_half | mo15 | 266 | 172 | 0.0319 | 1.17 |
| live | second_half | mo30 | 259 | 172 | 0.0616 | 1.52 |
| live | second_half | mo60 | 257 | 172 | 0.1012 | 2.13 |
| live | second_half | mo_close | 270 | 172 | 0.2304 | 2.68 |
| replay | 2017 | mo15 | 314 | 790 | 0.0123 | 0.54 |
| replay | 2017 | mo30 | 314 | 790 | 0.0382 | 1.12 |
| replay | 2017 | mo60 | 314 | 790 | 0.0541 | 1.33 |
| replay | 2017 | mo_close | 314 | 790 | 0.2684 | 3.08 |
| replay | 2018 | mo15 | 578 | 1000 | -0.0061 | -0.31 |
| replay | 2018 | mo30 | 578 | 1000 | -0.0016 | -0.06 |
| replay | 2018 | mo60 | 578 | 1000 | -0.0253 | -0.67 |
| replay | 2018 | mo_close | 578 | 1000 | -0.0280 | -0.27 |
| replay | 2019 | mo15 | 494 | 1123 | 0.0239 | 1.05 |
| replay | 2019 | mo30 | 494 | 1123 | 0.0479 | 1.37 |
| replay | 2019 | mo60 | 494 | 1123 | 0.0629 | 1.53 |
| replay | 2019 | mo_close | 494 | 1123 | 0.0511 | 0.63 |
| replay | 2020 | mo15 | 432 | 910 | -0.0366 | -1.65 |
| replay | 2020 | mo30 | 432 | 910 | -0.0284 | -0.93 |
| replay | 2020 | mo60 | 432 | 910 | -0.1038 | -2.29 |
| replay | 2020 | mo_close | 432 | 910 | -0.0788 | -0.84 |
| replay | 2021 | mo15 | 388 | 1091 | -0.0258 | -1.16 |
| replay | 2021 | mo30 | 388 | 1091 | -0.0346 | -0.97 |
| replay | 2021 | mo60 | 388 | 1091 | -0.0509 | -1.17 |
| replay | 2021 | mo_close | 388 | 1091 | -0.1417 | -1.80 |
| replay | 2022 | mo15 | 411 | 1354 | 0.0126 | 0.53 |
| replay | 2022 | mo30 | 411 | 1354 | 0.0179 | 0.61 |
| replay | 2022 | mo60 | 411 | 1354 | 0.0103 | 0.27 |
| replay | 2022 | mo_close | 411 | 1354 | 0.0146 | 0.17 |
| replay | 2023 | mo15 | 420 | 1134 | 0.0037 | 0.18 |
| replay | 2023 | mo30 | 420 | 1134 | -0.0110 | -0.39 |
| replay | 2023 | mo60 | 420 | 1134 | 0.0058 | 0.14 |
| replay | 2023 | mo_close | 420 | 1134 | -0.0543 | -0.66 |
| replay | 2024 | mo15 | 430 | 937 | 0.0083 | 0.38 |
| replay | 2024 | mo30 | 430 | 937 | -0.0081 | -0.24 |
| replay | 2024 | mo60 | 430 | 937 | 0.0036 | 0.07 |
| replay | 2024 | mo_close | 430 | 937 | 0.0678 | 0.67 |
| replay | 2025 | mo15 | 420 | 983 | -0.0071 | -0.29 |
| replay | 2025 | mo30 | 420 | 983 | -0.0135 | -0.34 |
| replay | 2025 | mo60 | 420 | 983 | -0.0151 | -0.29 |
| replay | 2025 | mo_close | 420 | 983 | -0.0425 | -0.45 |
| replay | 2026 | mo15 | 360 | 830 | 0.0499 | 1.56 |
| replay | 2026 | mo30 | 360 | 830 | 0.0397 | 0.80 |
| replay | 2026 | mo60 | 360 | 830 | 0.0950 | 1.43 |
| replay | 2026 | mo_close | 360 | 830 | 0.2483 | 2.16 |
| replay | first_half | mo15 | 2206 | 4914 | -0.0051 | -0.52 |
| replay | first_half | mo30 | 2206 | 4914 | 0.0056 | 0.37 |
| replay | first_half | mo60 | 2206 | 4914 | -0.0126 | -0.66 |
| replay | first_half | mo_close | 2206 | 4914 | 0.0033 | 0.08 |
| replay | second_half | mo15 | 2041 | 5238 | 0.0120 | 1.11 |
| replay | second_half | mo30 | 2041 | 5238 | 0.0039 | 0.24 |
| replay | second_half | mo60 | 2041 | 5238 | 0.0166 | 0.76 |
| replay | second_half | mo_close | 2041 | 5238 | 0.0357 | 0.84 |

### H4-D. Live fires, robustness: brief state from the REAL filled legs, and burst sessions (more than 30 fires for a ticker) removed
| sample | horizon | state | n | N | mean | z |
|---|---|---|---|---|---|---|
| real legs, all live fires | mo15 | against_brief | 345 | 48 | -0.0013 | -0.10 |
| real legs, all live fires | mo15 | with_brief | 267 | 47 | -0.0082 | -0.47 |
| real legs, all live fires | mo15 | with_minus_against | 612 | 71 | -0.0069 | -0.28 |
| real legs, all live fires | mo30 | against_brief | 339 | 47 | 0.0205 | 0.84 |
| real legs, all live fires | mo30 | with_brief | 258 | 47 | -0.0002 | -0.01 |
| real legs, all live fires | mo30 | with_minus_against | 597 | 71 | -0.0207 | -0.47 |
| real legs, all live fires | mo60 | against_brief | 328 | 47 | 0.0047 | 0.12 |
| real legs, all live fires | mo60 | with_brief | 254 | 47 | -0.0044 | -0.10 |
| real legs, all live fires | mo60 | with_minus_against | 582 | 71 | -0.0091 | -0.13 |
| real legs, all live fires | mo_close | against_brief | 356 | 48 | -0.0300 | -0.64 |
| real legs, all live fires | mo_close | with_brief | 268 | 47 | -0.0074 | -0.09 |
| real legs, all live fires | mo_close | with_minus_against | 624 | 71 | 0.0225 | 0.23 |
| real legs, burst sessions removed | mo15 | against_brief | 174 | 45 | 0.0086 | 0.44 |
| real legs, burst sessions removed | mo15 | with_brief | 215 | 44 | -0.0120 | -0.58 |
| real legs, burst sessions removed | mo15 | with_minus_against | 389 | 68 | -0.0206 | -0.67 |
| real legs, burst sessions removed | mo30 | against_brief | 172 | 44 | 0.0448 | 1.24 |
| real legs, burst sessions removed | mo30 | with_brief | 215 | 44 | -0.0037 | -0.10 |
| real legs, burst sessions removed | mo30 | with_minus_against | 387 | 68 | -0.0485 | -0.86 |
| real legs, burst sessions removed | mo60 | against_brief | 172 | 44 | 0.0513 | 1.02 |
| real legs, burst sessions removed | mo60 | with_brief | 215 | 44 | -0.0159 | -0.31 |
| real legs, burst sessions removed | mo60 | with_minus_against | 387 | 68 | -0.0672 | -0.80 |
| real legs, burst sessions removed | mo_close | against_brief | 174 | 45 | 0.0106 | 0.13 |
| real legs, burst sessions removed | mo_close | with_brief | 215 | 44 | -0.0424 | -0.44 |
| real legs, burst sessions removed | mo_close | with_minus_against | 389 | 68 | -0.0530 | -0.44 |
| map-based state, burst sessions removed | mo15 | against_brief | 318 | 74 | -0.0169 | -1.17 |
| map-based state, burst sessions removed | mo15 | with_brief | 467 | 83 | -0.0027 | -0.21 |
| map-based state, burst sessions removed | mo15 | with_minus_against | 785 | 116 | 0.0143 | 0.68 |
| map-based state, burst sessions removed | mo30 | against_brief | 318 | 74 | -0.0266 | -1.15 |
| map-based state, burst sessions removed | mo30 | with_brief | 460 | 82 | -0.0094 | -0.45 |
| map-based state, burst sessions removed | mo30 | with_minus_against | 778 | 116 | 0.0172 | 0.51 |
| map-based state, burst sessions removed | mo60 | against_brief | 318 | 74 | -0.0540 | -2.05 |
| map-based state, burst sessions removed | mo60 | with_brief | 458 | 82 | 0.0050 | 0.20 |
| map-based state, burst sessions removed | mo60 | with_minus_against | 776 | 116 | 0.0590 | 1.57 |
| map-based state, burst sessions removed | mo_close | against_brief | 318 | 74 | -0.1399 | -1.99 |
| map-based state, burst sessions removed | mo_close | with_brief | 472 | 83 | 0.0442 | 1.00 |
| map-based state, burst sessions removed | mo_close | with_minus_against | 790 | 116 | 0.1841 | 1.91 |

### H5-A. Price-only reversal signatures vs the opposite-fire advisory on the same trades (fixed rules, exit = hold). `rawMR` rows = all ten years of trades; `live` rows = May-Nov 2026
| fires | entry_mode | signal | phase | n_trades | N_sessions | n_advised | dR_per_trade | z_R | dATR_per_trade | z_ATR | dR_per_advised | dcents_per_advised | share_advised_improved |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| live | conf | failbrk | post | 339 | 131 | 1 | -0.0025 | -1.00 | -0.0015 | -1.00 | -0.848 | -819.0 | 0.00 |
| live | conf | fire1 | post | 339 | 131 | 17 | -0.0223 | -1.10 | -0.0070 | -1.01 | -0.445 | -142.4 | 0.35 |
| live | conf | strat2 | post | 339 | 131 | 23 | -0.0227 | -0.88 | -0.0081 | -0.78 | -0.335 | -103.9 | 0.39 |
| live | conf | strat22 | post | 339 | 131 | 97 | -0.0318 | -0.79 | -0.0138 | -0.83 | -0.111 | -35.3 | 0.42 |
| live | conf | failbrk | pre | 339 | 131 | 165 | 0.0263 | 0.70 | 0.0216 | 1.50 | 0.054 | 39.7 | 0.63 |
| live | conf | fire1 | pre | 339 | 131 | 52 | -0.0113 | -0.48 | -0.0039 | -0.51 | -0.073 | -23.5 | 0.46 |
| live | conf | strat2 | pre | 339 | 131 | 279 | 0.0162 | 0.32 | 0.0183 | 0.86 | 0.020 | 25.1 | 0.59 |
| live | conf | strat22 | pre | 339 | 131 | 277 | -0.0127 | -0.26 | 0.0089 | 0.43 | -0.016 | 16.8 | 0.57 |
| live | cross | failbrk | post | 382 | 136 | 0 | 0.0000 |  | 0.0000 |  |  |  |  |
| live | cross | fire1 | post | 382 | 136 | 16 | -0.0143 | -0.59 | -0.0056 | -0.92 | -0.342 | -144.6 | 0.38 |
| live | cross | strat2 | post | 382 | 136 | 12 | -0.0055 | -0.95 | -0.0023 | -0.90 | -0.175 | -8.1 | 0.33 |
| live | cross | strat22 | post | 382 | 136 | 90 | -0.0218 | -0.47 | -0.0096 | -0.67 | -0.092 | -28.0 | 0.42 |
| live | cross | failbrk | pre | 382 | 136 | 269 | -0.0453 | -0.61 | -0.0040 | -0.16 | -0.064 | 5.7 | 0.61 |
| live | cross | fire1 | pre | 382 | 136 | 102 | -0.0571 | -1.19 | -0.0173 | -1.14 | -0.214 | -44.5 | 0.54 |
| live | cross | strat2 | pre | 382 | 136 | 300 | 0.0345 | 0.64 | 0.0242 | 1.23 | 0.044 | 31.1 | 0.63 |
| live | cross | strat22 | pre | 382 | 136 | 301 | 0.0019 | 0.04 | 0.0112 | 0.58 | 0.002 | 15.6 | 0.59 |
| rawMR | conf | failbrk | post | 6856 | 2299 | 8 | -0.0001 | -0.32 | -0.0000 | -0.20 | -0.093 | -62.9 | 0.62 |
| rawMR | conf | fire1 | post | 6856 | 2299 | 1998 | -0.0209 | -2.25 | -0.0110 | -2.75 | -0.072 | -22.9 | 0.48 |
| rawMR | conf | strat2 | post | 6856 | 2299 | 378 | -0.0078 | -1.96 | -0.0041 | -2.13 | -0.141 | -40.0 | 0.47 |
| rawMR | conf | strat22 | post | 6856 | 2299 | 1948 | -0.0156 | -1.79 | -0.0083 | -2.26 | -0.055 | -17.7 | 0.48 |
| rawMR | conf | failbrk | pre | 6856 | 2299 | 3049 | -0.0053 | -0.56 | -0.0028 | -0.78 | -0.012 | -0.9 | 0.63 |
| rawMR | conf | fire1 | pre | 6856 | 2299 | 5776 | -0.0311 | -1.93 | -0.0104 | -1.72 | -0.037 | -6.1 | 0.54 |
| rawMR | conf | strat2 | pre | 6856 | 2299 | 5581 | -0.0258 | -1.77 | -0.0093 | -1.68 | -0.032 | -2.9 | 0.58 |
| rawMR | conf | strat22 | pre | 6856 | 2299 | 5531 | -0.0307 | -2.15 | -0.0105 | -1.94 | -0.038 | -4.6 | 0.56 |
| rawMR | cross | failbrk | post | 7656 | 2329 | 6 | 0.0000 | 0.11 | 0.0002 | 0.96 | 0.054 | 78.1 | 0.83 |
| rawMR | cross | fire1 | post | 7656 | 2329 | 1896 | -0.0218 | -2.13 | -0.0086 | -2.49 | -0.088 | -21.5 | 0.48 |
| rawMR | cross | strat2 | post | 7656 | 2329 | 255 | -0.0020 | -0.55 | -0.0010 | -0.76 | -0.060 | -25.5 | 0.50 |
| rawMR | cross | strat22 | post | 7656 | 2329 | 1850 | -0.0147 | -1.56 | -0.0061 | -1.96 | -0.061 | -16.2 | 0.48 |
| rawMR | cross | failbrk | pre | 7656 | 2329 | 4994 | -0.0150 | -1.11 | -0.0033 | -0.75 | -0.023 | -2.6 | 0.64 |
| rawMR | cross | fire1 | pre | 7656 | 2329 | 6313 | -0.0341 | -1.85 | -0.0088 | -1.51 | -0.041 | -5.4 | 0.57 |
| rawMR | cross | strat2 | pre | 7656 | 2329 | 5765 | -0.0270 | -1.77 | -0.0080 | -1.62 | -0.036 | -2.9 | 0.62 |
| rawMR | cross | strat22 | pre | 7656 | 2329 | 5756 | -0.0272 | -1.78 | -0.0080 | -1.64 | -0.036 | -3.8 | 0.58 |

### H5-B. Walk-forward: best price signature (failed breakout / 2-2 reversal / any 2-bar against, or do nothing) chosen on earlier periods
| fires | entry_mode | phase | exit | test_years | train_dR_avg_of_picks | n_trades | n_advised | oos_dR_per_trade | z_R | oos_dATR_per_trade | z_ATR | oos_dR_per_advised | years_positive | years_tested |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| live | conf | post | hold | 2026Q3-2026Q4 | 0.0000 | 249 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 2 |
| live | conf | post | ratchet | 2026Q3-2026Q4 | 0.0000 | 249 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 2 |
| live | conf | pre | hold | 2026Q3-2026Q4 | 0.0390 | 249 | 154 | 0.0081 | 0.15 | 0.0124 | 0.59 | 0.013 | 1 | 2 |
| live | conf | pre | ratchet | 2026Q3-2026Q4 | 0.0321 | 249 | 72 | -0.0357 | -0.85 | -0.0011 | -0.07 | -0.124 | 0 | 2 |
| live | cross | post | hold | 2026Q3-2026Q4 | 0.0000 | 274 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 2 |
| live | cross | post | ratchet | 2026Q3-2026Q4 | 0.0038 | 274 | 7 | 0.0042 | 0.90 | 0.0035 | 1.46 | 0.166 | 1 | 2 |
| live | cross | pre | hold | 2026Q3-2026Q4 | 0.0540 | 274 | 213 | 0.0362 | 0.54 | 0.0164 | 0.70 | 0.047 | 1 | 2 |
| live | cross | pre | ratchet | 2026Q3-2026Q4 | 0.0453 | 274 | 213 | 0.0452 | 0.68 | 0.0207 | 0.91 | 0.058 | 1 | 2 |
| rawMR | conf | post | hold | 2018-2026 | 0.0001 | 6399 | 2 | -0.0004 | -1.34 | -0.0002 | -1.38 | -1.275 | 0 | 9 |
| rawMR | conf | post | ratchet | 2018-2026 | 0.0000 | 6399 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 9 |
| rawMR | conf | pre | hold | 2018-2026 | 0.0042 | 6399 | 1239 | -0.0008 | -0.13 | -0.0009 | -0.37 | -0.004 | 2 | 9 |
| rawMR | conf | pre | ratchet | 2018-2026 | 0.0013 | 6399 | 561 | -0.0016 | -0.37 | -0.0006 | -0.38 | -0.018 | 1 | 9 |
| rawMR | cross | post | hold | 2018-2026 | 0.0007 | 7139 | 145 | -0.0025 | -0.79 | -0.0013 | -1.05 | -0.124 | 1 | 9 |
| rawMR | cross | post | ratchet | 2018-2026 | 0.0003 | 7139 | 79 | -0.0020 | -1.01 | -0.0007 | -1.11 | -0.176 | 0 | 9 |
| rawMR | cross | pre | hold | 2018-2026 | 0.0157 | 7139 | 2561 | -0.0048 | -0.46 | 0.0006 | 0.17 | -0.014 | 2 | 9 |
| rawMR | cross | pre | ratchet | 2018-2026 | 0.0082 | 7139 | 2561 | -0.0057 | -0.56 | 0.0006 | 0.18 | -0.016 | 2 | 9 |

### H1/H5-C. Year-by-year sign of the fixed rules (exit = hold): years with a positive delta
| fires | entry_mode | signal | phase | years | years_dR_positive | min_year_dR | max_year_dR | n_advised |
|---|---|---|---|---|---|---|---|---|
| replay | conf | failbrk | post | 10 | 4 | -0.002 | 0.001 | 8 |
| replay | conf | failbrk | pre | 10 | 4 | -0.044 | 0.020 | 3049 |
| replay | conf | fire1 | post | 10 | 1 | -0.007 | 0.001 | 49 |
| replay | conf | fire1 | pre | 10 | 2 | -0.053 | 0.004 | 1323 |
| replay | conf | strat22 | post | 10 | 3 | -0.076 | 0.024 | 1948 |
| replay | conf | strat22 | pre | 10 | 2 | -0.089 | 0.026 | 5531 |
| replay | cross | failbrk | post | 10 | 3 | -0.002 | 0.001 | 6 |
| replay | cross | failbrk | pre | 10 | 3 | -0.067 | 0.040 | 4994 |
| replay | cross | fire1 | post | 10 | 1 | -0.009 | 0.003 | 71 |
| replay | cross | fire1 | pre | 10 | 3 | -0.119 | 0.019 | 3108 |
| replay | cross | strat22 | post | 10 | 4 | -0.089 | 0.035 | 1850 |
| replay | cross | strat22 | pre | 10 | 3 | -0.092 | 0.027 | 5756 |
| replaydir | conf | failbrk | post | 10 | 4 | -0.002 | 0.001 | 8 |
| replaydir | conf | failbrk | pre | 10 | 4 | -0.044 | 0.020 | 3049 |
| replaydir | conf | fire1 | post | 10 | 2 | -0.010 | 0.002 | 66 |
| replaydir | conf | fire1 | pre | 10 | 2 | -0.064 | 0.014 | 1722 |
| replaydir | conf | strat22 | post | 10 | 3 | -0.076 | 0.024 | 1948 |
| replaydir | conf | strat22 | pre | 10 | 2 | -0.089 | 0.026 | 5531 |
| replaydir | cross | failbrk | post | 10 | 3 | -0.002 | 0.001 | 6 |
| replaydir | cross | failbrk | pre | 10 | 3 | -0.067 | 0.040 | 4994 |
| replaydir | cross | fire1 | post | 10 | 1 | -0.010 | 0.005 | 85 |
| replaydir | cross | fire1 | pre | 10 | 2 | -0.142 | 0.034 | 3614 |
| replaydir | cross | strat22 | post | 10 | 4 | -0.089 | 0.035 | 1850 |
| replaydir | cross | strat22 | pre | 10 | 3 | -0.092 | 0.027 | 5756 |
| replaycand | conf | failbrk | post | 10 | 4 | -0.002 | 0.001 | 8 |
| replaycand | conf | failbrk | pre | 10 | 4 | -0.044 | 0.020 | 3049 |
| replaycand | conf | fire1 | post | 10 | 1 | -0.044 | 0.023 | 856 |
| replaycand | conf | fire1 | pre | 10 | 3 | -0.080 | 0.017 | 4240 |
| replaycand | conf | strat22 | post | 10 | 3 | -0.076 | 0.024 | 1948 |
| replaycand | conf | strat22 | pre | 10 | 2 | -0.089 | 0.026 | 5531 |
| replaycand | cross | failbrk | post | 10 | 3 | -0.002 | 0.001 | 6 |
| replaycand | cross | failbrk | pre | 10 | 3 | -0.067 | 0.040 | 4994 |
| replaycand | cross | fire1 | post | 10 | 1 | -0.050 | 0.027 | 844 |
| replaycand | cross | fire1 | pre | 10 | 2 | -0.101 | 0.024 | 5292 |
| replaycand | cross | strat22 | post | 10 | 4 | -0.089 | 0.035 | 1850 |
| replaycand | cross | strat22 | pre | 10 | 3 | -0.092 | 0.027 | 5756 |
| rawMR | conf | failbrk | post | 10 | 4 | -0.002 | 0.001 | 8 |
| rawMR | conf | failbrk | pre | 10 | 4 | -0.044 | 0.020 | 3049 |
| rawMR | conf | fire1 | post | 10 | 3 | -0.083 | 0.021 | 1998 |
| rawMR | conf | fire1 | pre | 10 | 2 | -0.116 | 0.035 | 5776 |
| rawMR | conf | strat22 | post | 10 | 3 | -0.076 | 0.024 | 1948 |
| rawMR | conf | strat22 | pre | 10 | 2 | -0.089 | 0.026 | 5531 |
| rawMR | cross | failbrk | post | 10 | 3 | -0.002 | 0.001 | 6 |
| rawMR | cross | failbrk | pre | 10 | 3 | -0.067 | 0.040 | 4994 |
| rawMR | cross | fire1 | post | 10 | 2 | -0.094 | 0.033 | 1896 |
| rawMR | cross | fire1 | pre | 10 | 2 | -0.121 | 0.078 | 6313 |
| rawMR | cross | strat22 | post | 10 | 4 | -0.089 | 0.035 | 1850 |
| rawMR | cross | strat22 | pre | 10 | 3 | -0.092 | 0.027 | 5756 |
| rawMR4 | conf | failbrk | post | 10 | 4 | -0.002 | 0.001 | 8 |
| rawMR4 | conf | failbrk | pre | 10 | 4 | -0.044 | 0.020 | 3049 |
| rawMR4 | conf | fire1 | post | 10 | 4 | -0.078 | 0.017 | 1925 |
| rawMR4 | conf | fire1 | pre | 10 | 3 | -0.076 | 0.014 | 5238 |
| rawMR4 | conf | strat22 | post | 10 | 3 | -0.076 | 0.024 | 1948 |
| rawMR4 | conf | strat22 | pre | 10 | 2 | -0.089 | 0.026 | 5531 |
| rawMR4 | cross | failbrk | post | 10 | 3 | -0.002 | 0.001 | 6 |
| rawMR4 | cross | failbrk | pre | 10 | 3 | -0.067 | 0.040 | 4994 |
| rawMR4 | cross | fire1 | post | 10 | 6 | -0.086 | 0.030 | 1832 |
| rawMR4 | cross | fire1 | pre | 10 | 1 | -0.068 | 0.063 | 5770 |
| rawMR4 | cross | strat22 | post | 10 | 4 | -0.089 | 0.035 | 1850 |
| rawMR4 | cross | strat22 | pre | 10 | 3 | -0.092 | 0.027 | 5756 |
| cap5 | conf | failbrk | post | 10 | 4 | -0.002 | 0.001 | 8 |
| cap5 | conf | failbrk | pre | 10 | 4 | -0.044 | 0.020 | 3049 |
| cap5 | conf | fire1 | post | 10 | 0 | -0.008 | 0.000 | 18 |
| cap5 | conf | fire1 | pre | 10 | 3 | -0.039 | 0.005 | 619 |
| cap5 | conf | strat22 | post | 10 | 3 | -0.076 | 0.024 | 1948 |
| cap5 | conf | strat22 | pre | 10 | 2 | -0.089 | 0.026 | 5531 |
| cap5 | cross | failbrk | post | 10 | 3 | -0.002 | 0.001 | 6 |
| cap5 | cross | failbrk | pre | 10 | 3 | -0.067 | 0.040 | 4994 |
| cap5 | cross | fire1 | post | 10 | 2 | -0.010 | 0.001 | 31 |
| cap5 | cross | fire1 | pre | 10 | 2 | -0.115 | 0.023 | 2232 |
| cap5 | cross | strat22 | post | 10 | 4 | -0.089 | 0.035 | 1850 |
| cap5 | cross | strat22 | pre | 10 | 3 | -0.092 | 0.027 | 5756 |

### H2/H3-ADJ. Entry-time control (outcome demeaned within entry-minute bins; last pair for H2 also within the sign of unrealised P&L at the landmark, for H3 it is the ATR result)
| test | fires | entry_mode | W_or_N | n_fire | n_nofire | raw_diff | raw_z | adj_entry_time_diff | adj_entry_time_z | adj_time_and_pnl_diff | adj_time_and_pnl_z |
|---|---|---|---|---|---|---|---|---|---|---|---|
| H2 stop-out rate, opposite fire within W min (landmark) | live | conf | 15 | 31 | 299 | -0.042 | -0.52 | -0.128 | -1.61 | -0.122 | -1.58 |
| H2 stop-out rate, opposite fire within W min (landmark) | live | conf | 30 | 38 | 275 | -0.045 | -0.66 | -0.094 | -1.37 | -0.080 | -1.18 |
| H3 R_hold, same-direction fire within N min before entry (last two columns: ATR, entry-time adjusted) | live | conf | 15 | 26 | 313 | 0.585 | 1.81 | 0.396 | 1.26 | 0.129 | 0.99 |
| H3 R_hold, opposite-direction fire within N min before entry (last two columns: ATR, entry-time adjusted) | live | conf | 15 | 91 | 248 | 0.241 | 1.41 | 0.169 | 1.00 | 0.073 | 1.17 |
| H2 stop-out rate, opposite fire within W min (landmark) | live | cross | 15 | 75 | 283 | 0.008 | 0.15 | -0.047 | -0.94 | -0.028 | -0.58 |
| H2 stop-out rate, opposite fire within W min (landmark) | live | cross | 30 | 76 | 255 | 0.006 | 0.10 | -0.036 | -0.71 | -0.050 | -0.98 |
| H3 R_hold, same-direction fire within N min before entry (last two columns: ATR, entry-time adjusted) | live | cross | 15 | 30 | 352 | -0.023 | -0.09 | -0.064 | -0.27 | -0.027 | -0.33 |
| H3 R_hold, opposite-direction fire within N min before entry (last two columns: ATR, entry-time adjusted) | live | cross | 15 | 94 | 288 | -0.062 | -0.44 | -0.072 | -0.56 | 0.010 | 0.20 |
| H2 stop-out rate, opposite fire within W min (landmark) | replay | conf | 15 | 1276 | 5236 | 0.003 | 0.21 | -0.044 | -2.71 | -0.021 | -1.41 |
| H2 stop-out rate, opposite fire within W min (landmark) | replay | conf | 30 | 1209 | 4949 | -0.018 | -1.11 | -0.045 | -2.84 | -0.026 | -1.72 |
| H3 R_hold, same-direction fire within N min before entry (last two columns: ATR, entry-time adjusted) | replay | conf | 15 | 986 | 5870 | -0.026 | -0.54 | -0.041 | -0.85 | -0.016 | -0.92 |
| H3 R_hold, opposite-direction fire within N min before entry (last two columns: ATR, entry-time adjusted) | replay | conf | 15 | 2856 | 4000 | 0.059 | 1.70 | 0.001 | 0.02 | 0.003 | 0.22 |
| H2 stop-out rate, opposite fire within W min (landmark) | replay | cross | 15 | 2791 | 4042 | 0.058 | 4.16 | -0.030 | -2.24 | -0.010 | -0.76 |
| H2 stop-out rate, opposite fire within W min (landmark) | replay | cross | 30 | 2552 | 3718 | 0.042 | 3.00 | -0.025 | -1.84 | -0.004 | -0.34 |
| H3 R_hold, same-direction fire within N min before entry (last two columns: ATR, entry-time adjusted) | replay | cross | 15 | 1039 | 6617 | -0.027 | -0.49 | -0.043 | -0.77 | -0.016 | -0.99 |
| H3 R_hold, opposite-direction fire within N min before entry (last two columns: ATR, entry-time adjusted) | replay | cross | 15 | 1988 | 5668 | 0.034 | 0.80 | 0.018 | 0.42 | 0.002 | 0.18 |
| H2 stop-out rate, opposite fire within W min (landmark) | replaydir | conf | 15 | 1552 | 4960 | 0.022 | 1.44 | -0.031 | -2.10 | -0.014 | -1.00 |
| H2 stop-out rate, opposite fire within W min (landmark) | replaydir | conf | 30 | 1550 | 4608 | 0.022 | 1.44 | -0.012 | -0.80 | -0.005 | -0.37 |
| H3 R_hold, same-direction fire within N min before entry (last two columns: ATR, entry-time adjusted) | replaydir | conf | 15 | 1251 | 5605 | -0.030 | -0.71 | -0.043 | -1.01 | -0.016 | -1.02 |
| H3 R_hold, opposite-direction fire within N min before entry (last two columns: ATR, entry-time adjusted) | replaydir | conf | 15 | 3517 | 3339 | 0.061 | 1.88 | 0.004 | 0.14 | -0.000 | -0.03 |
| H2 stop-out rate, opposite fire within W min (landmark) | replaydir | cross | 15 | 3146 | 3687 | 0.071 | 5.16 | -0.026 | -1.91 | -0.009 | -0.71 |
| H2 stop-out rate, opposite fire within W min (landmark) | replaydir | cross | 30 | 2961 | 3309 | 0.066 | 4.71 | -0.010 | -0.76 | -0.003 | -0.26 |
| H3 R_hold, same-direction fire within N min before entry (last two columns: ATR, entry-time adjusted) | replaydir | cross | 15 | 1297 | 6359 | -0.030 | -0.61 | -0.035 | -0.72 | -0.011 | -0.72 |
| H3 R_hold, opposite-direction fire within N min before entry (last two columns: ATR, entry-time adjusted) | replaydir | cross | 15 | 2582 | 5074 | 0.054 | 1.36 | 0.045 | 1.16 | 0.010 | 0.83 |
| H2 stop-out rate, opposite fire within W min (landmark) | replaycand | conf | 15 | 2154 | 4358 | -0.012 | -0.94 | -0.066 | -5.17 | -0.031 | -2.47 |
| H2 stop-out rate, opposite fire within W min (landmark) | replaycand | conf | 30 | 3855 | 2303 | 0.030 | 2.27 | -0.056 | -4.36 | -0.019 | -1.56 |
| H3 R_hold, same-direction fire within N min before entry (last two columns: ATR, entry-time adjusted) | replaycand | conf | 15 | 1300 | 5556 | -0.021 | -0.49 | -0.031 | -0.75 | -0.007 | -0.42 |
| H3 R_hold, opposite-direction fire within N min before entry (last two columns: ATR, entry-time adjusted) | replaycand | conf | 15 | 4581 | 2275 | 0.085 | 2.74 | 0.029 | 0.95 | 0.015 | 1.23 |
| H2 stop-out rate, opposite fire within W min (landmark) | replaycand | cross | 15 | 3249 | 3584 | 0.041 | 3.12 | -0.030 | -2.38 | -0.014 | -1.17 |
| H2 stop-out rate, opposite fire within W min (landmark) | replaycand | cross | 30 | 4450 | 1820 | 0.061 | 4.24 | -0.042 | -3.11 | -0.015 | -1.20 |
| H3 R_hold, same-direction fire within N min before entry (last two columns: ATR, entry-time adjusted) | replaycand | cross | 15 | 1401 | 6255 | -0.007 | -0.13 | -0.014 | -0.28 | -0.006 | -0.41 |
| H3 R_hold, opposite-direction fire within N min before entry (last two columns: ATR, entry-time adjusted) | replaycand | cross | 15 | 3436 | 4220 | 0.033 | 0.90 | 0.021 | 0.59 | 0.005 | 0.46 |
| H2 stop-out rate, opposite fire within W min (landmark) | cap5 | conf | 15 | 600 | 5912 | -0.020 | -0.94 | -0.062 | -2.89 | -0.043 | -2.13 |
| H2 stop-out rate, opposite fire within W min (landmark) | cap5 | conf | 30 | 573 | 5585 | -0.036 | -1.72 | -0.060 | -2.92 | -0.052 | -2.69 |
| H3 R_hold, same-direction fire within N min before entry (last two columns: ATR, entry-time adjusted) | cap5 | conf | 15 | 1145 | 5711 | 0.000 | 0.01 | -0.039 | -0.82 | -0.020 | -1.19 |
| H3 R_hold, opposite-direction fire within N min before entry (last two columns: ATR, entry-time adjusted) | cap5 | conf | 15 | 2665 | 4191 | 0.073 | 2.01 | 0.008 | 0.22 | 0.002 | 0.15 |
| H2 stop-out rate, opposite fire within W min (landmark) | cap5 | cross | 15 | 2020 | 4813 | 0.044 | 2.93 | -0.031 | -2.13 | -0.012 | -0.84 |
| H2 stop-out rate, opposite fire within W min (landmark) | cap5 | cross | 30 | 1846 | 4424 | 0.029 | 1.89 | -0.030 | -2.03 | -0.012 | -0.87 |
| H3 R_hold, same-direction fire within N min before entry (last two columns: ATR, entry-time adjusted) | cap5 | cross | 15 | 1700 | 5956 | 0.004 | 0.09 | -0.018 | -0.38 | -0.013 | -0.99 |
| H3 R_hold, opposite-direction fire within N min before entry (last two columns: ATR, entry-time adjusted) | cap5 | cross | 15 | 3310 | 4346 | 0.076 | 1.95 | 0.047 | 1.21 | 0.007 | 0.57 |
| H2 stop-out rate, opposite fire within W min (landmark) | rawMR4 | conf | 15 | 1571 | 4941 | -0.061 | -4.41 | -0.073 | -5.35 | 0.006 | 0.46 |
| H2 stop-out rate, opposite fire within W min (landmark) | rawMR4 | conf | 30 | 3204 | 2954 | -0.062 | -5.03 | -0.070 | -5.79 | -0.007 | -0.58 |
| H3 R_hold, same-direction fire within N min before entry (last two columns: ATR, entry-time adjusted) | rawMR4 | conf | 15 | 626 | 6230 | -0.036 | -0.66 | -0.057 | -1.05 | -0.007 | -0.31 |
| H3 R_hold, opposite-direction fire within N min before entry (last two columns: ATR, entry-time adjusted) | rawMR4 | conf | 15 | 4556 | 2300 | -0.014 | -0.43 | -0.004 | -0.11 | -0.008 | -0.58 |
| H2 stop-out rate, opposite fire within W min (landmark) | rawMR4 | cross | 15 | 2476 | 4357 | -0.025 | -1.99 | -0.037 | -2.91 | 0.006 | 0.48 |
| H2 stop-out rate, opposite fire within W min (landmark) | rawMR4 | cross | 30 | 3700 | 2570 | -0.045 | -3.44 | -0.053 | -4.16 | -0.003 | -0.23 |
| H3 R_hold, same-direction fire within N min before entry (last two columns: ATR, entry-time adjusted) | rawMR4 | cross | 15 | 960 | 6696 | 0.026 | 0.42 | 0.020 | 0.33 | 0.005 | 0.26 |
| H3 R_hold, opposite-direction fire within N min before entry (last two columns: ATR, entry-time adjusted) | rawMR4 | cross | 15 | 4271 | 3385 | -0.042 | -1.16 | -0.035 | -0.96 | -0.014 | -1.22 |
| H2 stop-out rate, opposite fire within W min (landmark) | rawMR | conf | 15 | 2802 | 3710 | -0.084 | -6.86 | -0.080 | -6.72 | -0.042 | -3.64 |
| H2 stop-out rate, opposite fire within W min (landmark) | rawMR | conf | 30 | 5107 | 1051 | -0.118 | -7.08 | -0.114 | -6.91 | -0.042 | -2.62 |
| H3 R_hold, same-direction fire within N min before entry (last two columns: ATR, entry-time adjusted) | rawMR | conf | 15 | 1698 | 5158 | -0.013 | -0.36 | -0.033 | -0.90 | -0.006 | -0.42 |
| H3 R_hold, opposite-direction fire within N min before entry (last two columns: ATR, entry-time adjusted) | rawMR | conf | 15 | 5317 | 1539 | 0.068 | 1.95 | 0.056 | 1.63 | 0.017 | 1.25 |
| H2 stop-out rate, opposite fire within W min (landmark) | rawMR | cross | 15 | 3233 | 3600 | -0.027 | -2.21 | -0.036 | -3.01 | -0.018 | -1.55 |
| H2 stop-out rate, opposite fire within W min (landmark) | rawMR | cross | 30 | 5247 | 1023 | -0.091 | -5.23 | -0.096 | -5.61 | -0.034 | -2.08 |
| H3 R_hold, same-direction fire within N min before entry (last two columns: ATR, entry-time adjusted) | rawMR | cross | 15 | 2487 | 5169 | 0.025 | 0.63 | 0.021 | 0.54 | 0.004 | 0.36 |
| H3 R_hold, opposite-direction fire within N min before entry (last two columns: ATR, entry-time adjusted) | rawMR | cross | 15 | 5689 | 1967 | 0.057 | 1.57 | 0.054 | 1.50 | 0.003 | 0.28 |

### H2-ADJ-B. Adjusted stop-rate difference by year: years in which a fire goes with a HIGHER stop rate
| fires | entry_mode | W | years | years_fire_higher_stop | min_diff | max_diff |
|---|---|---|---|---|---|---|
| cap5 | conf | 15 | 10 | 1 | -0.164 | 0.067 |
| cap5 | conf | 30 | 10 | 1 | -0.122 | 0.022 |
| cap5 | cross | 15 | 10 | 4 | -0.075 | 0.027 |
| cap5 | cross | 30 | 10 | 5 | -0.074 | 0.015 |
| live | conf | 15 | 1 | 0 | -0.122 | -0.122 |
| live | conf | 30 | 1 | 0 | -0.080 | -0.080 |
| live | cross | 15 | 1 | 0 | -0.028 | -0.028 |
| live | cross | 30 | 1 | 0 | -0.050 | -0.050 |
| rawMR | conf | 15 | 10 | 2 | -0.123 | 0.016 |
| rawMR | conf | 30 | 10 | 1 | -0.104 | 0.007 |
| rawMR | cross | 15 | 10 | 2 | -0.079 | 0.064 |
| rawMR | cross | 30 | 10 | 2 | -0.117 | 0.043 |
| rawMR4 | conf | 15 | 10 | 6 | -0.063 | 0.044 |
| rawMR4 | conf | 30 | 10 | 4 | -0.060 | 0.027 |
| rawMR4 | cross | 15 | 10 | 5 | -0.061 | 0.056 |
| rawMR4 | cross | 30 | 10 | 4 | -0.089 | 0.086 |
| replay | conf | 15 | 10 | 2 | -0.071 | 0.034 |
| replay | conf | 30 | 10 | 2 | -0.068 | 0.011 |
| replay | cross | 15 | 10 | 2 | -0.085 | 0.014 |
| replay | cross | 30 | 10 | 3 | -0.088 | 0.034 |
| replaycand | conf | 15 | 10 | 3 | -0.122 | 0.051 |
| replaycand | conf | 30 | 10 | 2 | -0.094 | 0.016 |
| replaycand | cross | 15 | 10 | 3 | -0.071 | 0.039 |
| replaycand | cross | 30 | 10 | 4 | -0.095 | 0.029 |
| replaydir | conf | 15 | 10 | 4 | -0.126 | 0.023 |
| replaydir | conf | 30 | 10 | 4 | -0.051 | 0.035 |
| replaydir | cross | 15 | 10 | 4 | -0.068 | 0.012 |
| replaydir | cross | 30 | 10 | 3 | -0.094 | 0.028 |

### X1. Exploratory mirror: exit on the first / second SAME-direction fire after entry (fixed rules, exit = hold)
| fires | entry_mode | signal | phase | n_trades | N_sessions | n_advised | dR_per_trade | z_R | dATR_per_trade | z_ATR | dR_per_advised | share_advised_improved |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| live | conf | same1 | post | 339 | 131 | 18 | -0.0073 | -0.90 | -0.0046 | -0.96 | -0.138 | 0.44 |
| live | conf | same2 | post | 339 | 131 | 16 | -0.0120 | -1.68 | -0.0071 | -1.74 | -0.254 | 0.44 |
| live | conf | same1 | pre | 339 | 131 | 89 | 0.0100 | 0.35 | 0.0071 | 0.59 | 0.038 | 0.63 |
| live | conf | same2 | pre | 339 | 131 | 75 | -0.0063 | -0.23 | 0.0007 | 0.06 | -0.029 | 0.60 |
| live | cross | same1 | post | 382 | 136 | 17 | -0.0055 | -0.61 | -0.0038 | -0.89 | -0.124 | 0.47 |
| live | cross | same2 | post | 382 | 136 | 15 | -0.0109 | -1.43 | -0.0059 | -1.65 | -0.278 | 0.47 |
| live | cross | same1 | pre | 382 | 136 | 112 | 0.0113 | 0.34 | 0.0041 | 0.33 | 0.039 | 0.63 |
| live | cross | same2 | pre | 382 | 136 | 95 | 0.0020 | 0.07 | 0.0018 | 0.17 | 0.008 | 0.62 |
| replay | conf | same1 | post | 6856 | 2299 | 17 | -0.0005 | -0.89 | -0.0001 | -0.54 | -0.195 | 0.41 |
| replay | conf | same2 | post | 6856 | 2299 | 11 | -0.0004 | -0.80 | -0.0001 | -0.48 | -0.259 | 0.55 |
| replay | conf | same1 | pre | 6856 | 2299 | 556 | -0.0023 | -0.59 | 0.0009 | 0.57 | -0.029 | 0.65 |
| replay | conf | same2 | pre | 6856 | 2299 | 317 | -0.0011 | -0.37 | 0.0009 | 0.72 | -0.025 | 0.67 |
| replay | cross | same1 | post | 7656 | 2329 | 23 | -0.0012 | -1.48 | -0.0004 | -1.46 | -0.408 | 0.39 |
| replay | cross | same2 | post | 7656 | 2329 | 13 | -0.0008 | -1.06 | -0.0003 | -1.12 | -0.460 | 0.46 |
| replay | cross | same1 | pre | 7656 | 2329 | 1534 | -0.0053 | -0.71 | 0.0006 | 0.23 | -0.027 | 0.70 |
| replay | cross | same2 | pre | 7656 | 2329 | 1113 | -0.0039 | -0.62 | 0.0004 | 0.19 | -0.027 | 0.71 |
| replaydir | conf | same1 | post | 6856 | 2299 | 558 | -0.0121 | -2.45 | -0.0056 | -2.74 | -0.148 | 0.47 |
| replaydir | conf | same2 | post | 6856 | 2299 | 433 | -0.0083 | -1.98 | -0.0041 | -2.37 | -0.131 | 0.48 |
| replaydir | conf | same1 | pre | 6856 | 2299 | 2998 | -0.0065 | -0.61 | -0.0007 | -0.18 | -0.015 | 0.61 |
| replaydir | conf | same2 | pre | 6856 | 2299 | 2601 | -0.0047 | -0.51 | -0.0007 | -0.21 | -0.013 | 0.62 |
| replaydir | cross | same1 | post | 7656 | 2329 | 568 | -0.0144 | -2.45 | -0.0052 | -2.80 | -0.194 | 0.47 |
| replaydir | cross | same2 | post | 7656 | 2329 | 447 | -0.0091 | -1.82 | -0.0038 | -2.39 | -0.156 | 0.48 |
| replaydir | cross | same1 | pre | 7656 | 2329 | 4148 | -0.0041 | -0.31 | 0.0003 | 0.07 | -0.007 | 0.65 |
| replaydir | cross | same2 | pre | 7656 | 2329 | 3702 | -0.0027 | -0.23 | -0.0002 | -0.05 | -0.006 | 0.66 |
| replaycand | conf | same1 | post | 6856 | 2299 | 753 | -0.0123 | -2.05 | -0.0058 | -2.37 | -0.112 | 0.49 |
| replaycand | conf | same2 | post | 6856 | 2299 | 252 | -0.0036 | -1.17 | -0.0013 | -1.13 | -0.099 | 0.50 |
| replaycand | conf | same1 | pre | 6856 | 2299 | 4174 | -0.0156 | -1.22 | -0.0040 | -0.84 | -0.026 | 0.60 |
| replaycand | conf | same2 | pre | 6856 | 2299 | 1500 | -0.0079 | -1.22 | -0.0012 | -0.48 | -0.036 | 0.61 |
| replaycand | cross | same1 | post | 7656 | 2329 | 745 | -0.0160 | -2.37 | -0.0048 | -2.24 | -0.164 | 0.48 |
| replaycand | cross | same2 | post | 7656 | 2329 | 254 | -0.0028 | -0.86 | -0.0006 | -0.67 | -0.085 | 0.51 |
| replaycand | cross | same1 | pre | 7656 | 2329 | 5163 | -0.0175 | -1.19 | -0.0031 | -0.66 | -0.026 | 0.65 |
| replaycand | cross | same2 | pre | 7656 | 2329 | 1821 | -0.0071 | -0.94 | -0.0005 | -0.21 | -0.030 | 0.63 |
| cap5 | conf | same1 | post | 6856 | 2299 | 5 | 0.0000 | 0.10 | -0.0000 | -0.02 | 0.051 | 0.60 |
| cap5 | conf | same2 | post | 6856 | 2299 | 3 | -0.0003 | -0.88 | -0.0001 | -0.89 | -0.607 | 0.33 |
| cap5 | conf | same1 | pre | 6856 | 2299 | 240 | -0.0002 | -0.08 | 0.0001 | 0.06 | -0.005 | 0.62 |
| cap5 | conf | same2 | pre | 6856 | 2299 | 120 | 0.0020 | 1.44 | 0.0012 | 1.94 | 0.117 | 0.68 |
| cap5 | cross | same1 | post | 7656 | 2329 | 7 | 0.0001 | 0.26 | 0.0000 | 0.18 | 0.138 | 0.71 |
| cap5 | cross | same2 | post | 7656 | 2329 | 4 | -0.0004 | -1.08 | -0.0001 | -0.79 | -0.783 | 0.50 |
| cap5 | cross | same1 | pre | 7656 | 2329 | 883 | 0.0004 | 0.09 | 0.0013 | 0.67 | 0.004 | 0.71 |
| cap5 | cross | same2 | pre | 7656 | 2329 | 538 | 0.0019 | 0.48 | 0.0019 | 1.33 | 0.026 | 0.74 |
| rawMR4 | conf | same1 | post | 6856 | 2299 | 875 | -0.0054 | -1.14 | -0.0031 | -1.54 | -0.042 | 0.51 |
| rawMR4 | conf | same2 | post | 6856 | 2299 | 373 | -0.0021 | -0.83 | -0.0007 | -0.60 | -0.038 | 0.55 |
| rawMR4 | conf | same1 | pre | 6856 | 2299 | 3904 | -0.0051 | -0.54 | -0.0019 | -0.50 | -0.009 | 0.63 |
| rawMR4 | conf | same2 | pre | 6856 | 2299 | 1595 | -0.0069 | -1.40 | -0.0019 | -0.96 | -0.030 | 0.64 |
| rawMR4 | cross | same1 | post | 7656 | 2329 | 855 | -0.0076 | -1.42 | -0.0028 | -1.52 | -0.068 | 0.50 |
| rawMR4 | cross | same2 | post | 7656 | 2329 | 366 | -0.0026 | -0.86 | -0.0005 | -0.46 | -0.053 | 0.55 |
| rawMR4 | cross | same1 | pre | 7656 | 2329 | 4572 | -0.0022 | -0.19 | -0.0002 | -0.07 | -0.004 | 0.67 |
| rawMR4 | cross | same2 | pre | 7656 | 2329 | 1804 | -0.0073 | -1.31 | -0.0018 | -0.96 | -0.031 | 0.65 |
| rawMR | conf | same1 | post | 6856 | 2299 | 1978 | -0.0204 | -2.28 | -0.0098 | -2.60 | -0.071 | 0.49 |
| rawMR | conf | same2 | post | 6856 | 2299 | 1468 | -0.0054 | -0.84 | -0.0029 | -1.13 | -0.025 | 0.51 |
| rawMR | conf | same1 | pre | 6856 | 2299 | 5842 | -0.0179 | -1.25 | -0.0048 | -0.90 | -0.021 | 0.58 |
| rawMR | conf | same2 | pre | 6856 | 2299 | 3657 | -0.0180 | -2.00 | -0.0051 | -1.48 | -0.034 | 0.57 |
| rawMR | cross | same1 | post | 7656 | 2329 | 1873 | -0.0219 | -2.27 | -0.0078 | -2.42 | -0.090 | 0.49 |
| rawMR | cross | same2 | post | 7656 | 2329 | 1399 | -0.0033 | -0.49 | -0.0015 | -0.69 | -0.018 | 0.52 |
| rawMR | cross | same1 | pre | 7656 | 2329 | 6516 | -0.0217 | -1.37 | -0.0042 | -0.83 | -0.026 | 0.62 |
| rawMR | cross | same2 | pre | 7656 | 2329 | 3808 | -0.0176 | -1.83 | -0.0043 | -1.39 | -0.035 | 0.58 |

### X2. Opposite fire before T1 split by whether the trade is under water (preU) or in profit (preP) at the signal bar (fixed rules, exit = hold)
| fires | entry_mode | signal | phase | n_trades | n_advised | dR_per_trade | z_R | dATR_per_trade | z_ATR | dR_per_advised | share_advised_improved |
|---|---|---|---|---|---|---|---|---|---|---|---|
| live | conf | fire1 | preP | 339 | 36 | -0.0060 | -0.28 | -0.0014 | -0.20 | -0.056 | 0.50 |
| live | conf | fire2 | preP | 339 | 19 | -0.0159 | -0.86 | -0.0044 | -0.75 | -0.283 | 0.37 |
| live | conf | fire3 | preP | 339 | 11 | -0.0121 | -0.85 | -0.0022 | -0.59 | -0.374 | 0.45 |
| live | conf | fire1 | preU | 339 | 31 | -0.0044 | -0.46 | -0.0012 | -0.33 | -0.049 | 0.45 |
| live | conf | fire2 | preU | 339 | 18 | -0.0031 | -0.42 | -0.0012 | -0.46 | -0.059 | 0.44 |
| live | conf | fire3 | preU | 339 | 10 | -0.0011 | -0.16 | -0.0002 | -0.08 | -0.038 | 0.40 |
| live | cross | fire1 | preP | 382 | 77 | -0.0500 | -1.09 | -0.0138 | -0.99 | -0.248 | 0.55 |
| live | cross | fire2 | preP | 382 | 46 | -0.0373 | -0.88 | -0.0101 | -0.83 | -0.310 | 0.48 |
| live | cross | fire3 | preP | 382 | 29 | -0.0185 | -0.88 | -0.0045 | -0.79 | -0.244 | 0.48 |
| live | cross | fire1 | preU | 382 | 59 | -0.0361 | -1.49 | -0.0113 | -1.41 | -0.233 | 0.47 |
| live | cross | fire2 | preU | 382 | 38 | -0.0458 | -2.15 | -0.0154 | -2.27 | -0.460 | 0.39 |
| live | cross | fire3 | preU | 382 | 20 | -0.0127 | -0.90 | -0.0059 | -1.11 | -0.242 | 0.50 |
| replay | conf | fire1 | preP | 6856 | 1047 | -0.0199 | -2.63 | -0.0085 | -2.97 | -0.131 | 0.51 |
| replay | conf | fire2 | preP | 6856 | 666 | -0.0150 | -2.48 | -0.0053 | -2.46 | -0.154 | 0.50 |
| replay | conf | fire3 | preP | 6856 | 306 | -0.0107 | -2.64 | -0.0041 | -2.79 | -0.240 | 0.45 |
| replay | conf | fire1 | preU | 6856 | 502 | -0.0058 | -1.24 | -0.0022 | -1.24 | -0.079 | 0.57 |
| replay | conf | fire2 | preU | 6856 | 233 | 0.0037 | 1.45 | 0.0007 | 0.64 | 0.110 | 0.62 |
| replay | conf | fire3 | preU | 6856 | 61 | 0.0009 | 0.72 | 0.0001 | 0.28 | 0.104 | 0.62 |
| replay | cross | fire1 | preP | 7656 | 2591 | -0.0266 | -1.95 | -0.0073 | -1.79 | -0.079 | 0.58 |
| replay | cross | fire2 | preP | 7656 | 2138 | -0.0216 | -1.73 | -0.0065 | -1.78 | -0.078 | 0.57 |
| replay | cross | fire3 | preP | 7656 | 1733 | -0.0188 | -1.65 | -0.0065 | -2.00 | -0.083 | 0.56 |
| replay | cross | fire1 | preU | 7656 | 1407 | -0.0088 | -1.12 | -0.0029 | -1.14 | -0.048 | 0.64 |
| replay | cross | fire2 | preU | 7656 | 864 | -0.0034 | -0.58 | -0.0009 | -0.54 | -0.030 | 0.65 |
| replay | cross | fire3 | preU | 7656 | 433 | 0.0023 | 0.62 | 0.0006 | 0.59 | 0.041 | 0.68 |
| replaydir | conf | fire1 | preP | 6856 | 1298 | -0.0193 | -2.27 | -0.0077 | -2.34 | -0.102 | 0.53 |
| replaydir | conf | fire2 | preP | 6856 | 897 | -0.0157 | -2.24 | -0.0050 | -1.93 | -0.120 | 0.52 |
| replaydir | conf | fire3 | preP | 6856 | 519 | -0.0061 | -1.23 | -0.0019 | -0.96 | -0.081 | 0.52 |
| replaydir | conf | fire1 | preU | 6856 | 807 | -0.0024 | -0.44 | -0.0008 | -0.36 | -0.020 | 0.60 |
| replaydir | conf | fire2 | preU | 6856 | 467 | 0.0057 | 1.55 | 0.0017 | 1.11 | 0.083 | 0.62 |
| replaydir | conf | fire3 | preU | 6856 | 207 | 0.0012 | 0.48 | 0.0007 | 0.72 | 0.039 | 0.63 |
| replaydir | cross | fire1 | preP | 7656 | 2958 | -0.0286 | -1.95 | -0.0083 | -1.82 | -0.074 | 0.58 |
| replaydir | cross | fire2 | preP | 7656 | 2560 | -0.0228 | -1.65 | -0.0067 | -1.59 | -0.068 | 0.58 |
| replaydir | cross | fire3 | preP | 7656 | 2201 | -0.0192 | -1.49 | -0.0061 | -1.57 | -0.067 | 0.56 |
| replaydir | cross | fire1 | preU | 7656 | 1971 | -0.0112 | -1.23 | -0.0022 | -0.72 | -0.043 | 0.64 |
| replaydir | cross | fire2 | preU | 7656 | 1384 | -0.0016 | -0.23 | 0.0005 | 0.23 | -0.009 | 0.65 |
| replaydir | cross | fire3 | preU | 7656 | 917 | 0.0029 | 0.54 | 0.0018 | 1.02 | 0.024 | 0.66 |
| replaycand | conf | fire1 | preP | 6856 | 3152 | -0.0288 | -2.16 | -0.0087 | -1.82 | -0.063 | 0.51 |
| replaycand | conf | fire2 | preP | 6856 | 1274 | -0.0150 | -1.94 | -0.0056 | -2.07 | -0.081 | 0.49 |
| replaycand | conf | fire3 | preP | 6856 | 22 | 0.0004 | 0.38 | 0.0001 | 0.20 | 0.120 | 0.64 |
| replaycand | conf | fire1 | preU | 6856 | 2233 | -0.0025 | -0.31 | -0.0007 | -0.20 | -0.008 | 0.59 |
| replaycand | conf | fire2 | preU | 6856 | 660 | -0.0023 | -0.61 | -0.0011 | -0.68 | -0.024 | 0.57 |
| replaycand | conf | fire3 | preU | 6856 | 9 | 0.0007 | 2.38 | 0.0003 | 2.09 | 0.535 | 0.78 |
| replaycand | cross | fire1 | preP | 7656 | 4162 | -0.0407 | -2.42 | -0.0121 | -2.35 | -0.075 | 0.55 |
| replaycand | cross | fire2 | preP | 7656 | 1719 | -0.0180 | -1.84 | -0.0058 | -1.98 | -0.080 | 0.51 |
| replaycand | cross | fire3 | preP | 7656 | 29 | 0.0002 | 0.15 | 0.0000 | 0.09 | 0.046 | 0.59 |
| replaycand | cross | fire1 | preU | 7656 | 2653 | -0.0020 | -0.22 | -0.0001 | -0.03 | -0.006 | 0.62 |
| replaycand | cross | fire2 | preU | 7656 | 731 | -0.0020 | -0.50 | -0.0007 | -0.44 | -0.021 | 0.60 |
| replaycand | cross | fire3 | preU | 7656 | 15 | 0.0005 | 1.14 | 0.0003 | 1.08 | 0.273 | 0.73 |
| cap5 | conf | fire1 | preP | 6856 | 501 | -0.0104 | -2.12 | -0.0039 | -2.08 | -0.142 | 0.51 |
| cap5 | conf | fire2 | preP | 6856 | 272 | -0.0053 | -1.39 | -0.0022 | -1.54 | -0.134 | 0.53 |
| cap5 | conf | fire3 | preP | 6856 | 116 | -0.0028 | -1.08 | -0.0014 | -1.48 | -0.163 | 0.52 |
| cap5 | conf | fire1 | preU | 6856 | 198 | -0.0027 | -0.96 | -0.0012 | -1.07 | -0.095 | 0.60 |
| cap5 | conf | fire2 | preU | 6856 | 82 | -0.0003 | -0.20 | -0.0003 | -0.36 | -0.029 | 0.61 |
| cap5 | conf | fire3 | preU | 6856 | 20 | 0.0001 | 0.13 | 0.0000 | 0.14 | 0.032 | 0.65 |
| cap5 | cross | fire1 | preP | 7656 | 1807 | -0.0202 | -1.82 | -0.0063 | -1.84 | -0.086 | 0.58 |
| cap5 | cross | fire2 | preP | 7656 | 1284 | -0.0155 | -1.66 | -0.0049 | -1.76 | -0.092 | 0.56 |
| cap5 | cross | fire3 | preP | 7656 | 845 | -0.0066 | -0.88 | -0.0032 | -1.50 | -0.060 | 0.57 |
| cap5 | cross | fire1 | preU | 7656 | 886 | -0.0036 | -0.58 | -0.0011 | -0.56 | -0.031 | 0.64 |
| cap5 | cross | fire2 | preU | 7656 | 465 | 0.0002 | 0.04 | -0.0004 | -0.32 | 0.003 | 0.67 |
| cap5 | cross | fire3 | preU | 7656 | 199 | 0.0008 | 0.30 | 0.0001 | 0.10 | 0.029 | 0.66 |
| rawMR4 | conf | fire1 | preP | 6856 | 4472 | -0.0251 | -1.75 | -0.0073 | -1.40 | -0.038 | 0.51 |
| rawMR4 | conf | fire2 | preP | 6856 | 2315 | -0.0124 | -1.47 | -0.0039 | -1.30 | -0.037 | 0.49 |
| rawMR4 | conf | fire3 | preP | 6856 | 70 | -0.0002 | -0.25 | -0.0001 | -0.26 | -0.024 | 0.49 |
| rawMR4 | conf | fire1 | preU | 6856 | 2600 | -0.0027 | -0.38 | -0.0018 | -0.58 | -0.007 | 0.55 |
| rawMR4 | conf | fire2 | preU | 6856 | 819 | -0.0015 | -0.46 | -0.0015 | -0.96 | -0.012 | 0.52 |
| rawMR4 | conf | fire3 | preU | 6856 | 12 | 0.0004 | 2.03 | 0.0002 | 1.91 | 0.222 | 0.58 |
| rawMR4 | cross | fire1 | preP | 7656 | 5037 | -0.0206 | -1.24 | -0.0053 | -1.04 | -0.031 | 0.54 |
| rawMR4 | cross | fire2 | preP | 7656 | 2567 | -0.0097 | -1.00 | -0.0024 | -0.80 | -0.029 | 0.50 |
| rawMR4 | cross | fire3 | preP | 7656 | 70 | -0.0007 | -0.68 | -0.0002 | -0.73 | -0.079 | 0.46 |
| rawMR4 | cross | fire1 | preU | 7656 | 2542 | 0.0026 | 0.38 | 0.0004 | 0.15 | 0.008 | 0.57 |
| rawMR4 | cross | fire2 | preU | 7656 | 644 | -0.0022 | -0.83 | -0.0014 | -1.18 | -0.027 | 0.50 |
| rawMR4 | cross | fire3 | preU | 7656 | 15 | 0.0003 | 1.75 | 0.0001 | 1.41 | 0.178 | 0.67 |
| rawMR | conf | fire1 | preP | 6856 | 4665 | -0.0293 | -1.96 | -0.0088 | -1.60 | -0.043 | 0.52 |
| rawMR | conf | fire2 | preP | 6856 | 2887 | -0.0253 | -2.50 | -0.0078 | -2.19 | -0.060 | 0.49 |
| rawMR | conf | fire3 | preP | 6856 | 71 | -0.0003 | -0.25 | -0.0002 | -0.55 | -0.032 | 0.51 |
| rawMR | conf | fire1 | preU | 6856 | 3865 | -0.0061 | -0.63 | -0.0028 | -0.71 | -0.011 | 0.57 |
| rawMR | conf | fire2 | preU | 6856 | 1926 | -0.0069 | -1.29 | -0.0031 | -1.36 | -0.025 | 0.55 |
| rawMR | conf | fire3 | preU | 6856 | 38 | 0.0007 | 1.52 | 0.0003 | 1.39 | 0.130 | 0.61 |
| rawMR | cross | fire1 | preP | 7656 | 5183 | -0.0374 | -2.15 | -0.0100 | -1.85 | -0.055 | 0.54 |
| rawMR | cross | fire2 | preP | 7656 | 3150 | -0.0261 | -2.27 | -0.0072 | -2.09 | -0.064 | 0.51 |
| rawMR | cross | fire3 | preP | 7656 | 83 | -0.0009 | -0.55 | -0.0002 | -0.43 | -0.080 | 0.51 |
| rawMR | cross | fire1 | preU | 7656 | 3897 | 0.0030 | 0.31 | 0.0015 | 0.42 | 0.006 | 0.60 |
| rawMR | cross | fire2 | preU | 7656 | 1774 | -0.0015 | -0.30 | -0.0008 | -0.43 | -0.006 | 0.56 |
| rawMR | cross | fire3 | preU | 7656 | 37 | 0.0004 | 0.68 | 0.0001 | 0.51 | 0.073 | 0.57 |

### X2-B. Walk-forward for the under-water / in-profit split
| fires | entry_mode | phase | exit | test_years | train_dR_avg_of_picks | n_trades | n_advised | oos_dR_per_trade | z_R | oos_dATR_per_trade | z_ATR | oos_dR_per_advised | years_positive | years_tested |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| live | conf | preP | hold | 2026Q3-2026Q4 | 0.0062 | 249 | 9 | -0.0205 | -1.44 | -0.0095 | -1.47 | -0.567 | 0 | 2 |
| live | conf | preP | ratchet | 2026Q3-2026Q4 | 0.0079 | 249 | 9 | -0.0205 | -1.44 | -0.0095 | -1.47 | -0.567 | 0 | 2 |
| live | conf | preU | hold | 2026Q3-2026Q4 | 0.0121 | 249 | 14 | -0.0127 | -1.49 | -0.0055 | -1.79 | -0.227 | 0 | 2 |
| live | conf | preU | ratchet | 2026Q3-2026Q4 | 0.0113 | 249 | 14 | -0.0102 | -1.25 | -0.0046 | -1.57 | -0.182 | 0 | 2 |
| live | cross | preP | hold | 2026Q3-2026Q4 | 0.0000 | 274 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 2 |
| live | cross | preP | ratchet | 2026Q3-2026Q4 | 0.0000 | 274 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 2 |
| live | cross | preU | hold | 2026Q3-2026Q4 | 0.0000 | 274 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 2 |
| live | cross | preU | ratchet | 2026Q3-2026Q4 | 0.0000 | 274 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 2 |
| replay | conf | preP | hold | 2018-2026 | 0.0000 | 6399 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 9 |
| replay | conf | preP | ratchet | 2018-2026 | 0.0000 | 6399 | 118 | -0.0031 | -1.37 | -0.0009 | -1.09 | -0.170 | 0 | 9 |
| replay | conf | preU | hold | 2018-2026 | 0.0028 | 6399 | 108 | 0.0020 | 1.15 | 0.0003 | 0.38 | 0.117 | 5 | 9 |
| replay | conf | preU | ratchet | 2018-2026 | 0.0040 | 6399 | 140 | 0.0047 | 2.50 | 0.0011 | 1.36 | 0.213 | 7 | 9 |
| replay | cross | preP | hold | 2018-2026 | 0.0000 | 7139 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 9 |
| replay | cross | preP | ratchet | 2018-2026 | 0.0000 | 7139 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 9 |
| replay | cross | preU | hold | 2018-2026 | 0.0037 | 7139 | 588 | -0.0004 | -0.07 | 0.0005 | 0.34 | -0.004 | 2 | 9 |
| replay | cross | preU | ratchet | 2018-2026 | 0.0017 | 7139 | 444 | 0.0002 | 0.04 | 0.0002 | 0.19 | 0.003 | 2 | 9 |
| replaydir | conf | preP | hold | 2018-2026 | 0.0006 | 6399 | 61 | -0.0016 | -1.04 | -0.0004 | -0.54 | -0.165 | 0 | 9 |
| replaydir | conf | preP | ratchet | 2018-2026 | 0.0013 | 6399 | 447 | -0.0031 | -0.70 | -0.0010 | -0.55 | -0.044 | 1 | 9 |
| replaydir | conf | preU | hold | 2018-2026 | 0.0056 | 6399 | 369 | 0.0037 | 1.01 | 0.0015 | 1.02 | 0.064 | 7 | 9 |
| replaydir | conf | preU | ratchet | 2018-2026 | 0.0073 | 6399 | 376 | 0.0052 | 1.48 | 0.0020 | 1.39 | 0.088 | 7 | 9 |
| replaydir | cross | preP | hold | 2018-2026 | 0.0000 | 7139 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 9 |
| replaydir | cross | preP | ratchet | 2018-2026 | 0.0000 | 7139 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 9 |
| replaydir | cross | preU | hold | 2018-2026 | 0.0066 | 7139 | 723 | -0.0009 | -0.18 | 0.0001 | 0.03 | -0.009 | 2 | 9 |
| replaydir | cross | preU | ratchet | 2018-2026 | 0.0042 | 7139 | 536 | -0.0053 | -1.15 | -0.0007 | -0.50 | -0.070 | 0 | 9 |
| replaycand | conf | preP | hold | 2018-2026 | 0.0054 | 6399 | 970 | -0.0035 | -0.46 | -0.0004 | -0.13 | -0.023 | 3 | 9 |
| replaycand | conf | preP | ratchet | 2018-2026 | 0.0054 | 6399 | 970 | -0.0033 | -0.46 | -0.0006 | -0.24 | -0.022 | 4 | 9 |
| replaycand | conf | preU | hold | 2018-2026 | 0.0039 | 6399 | 1197 | -0.0030 | -0.48 | -0.0007 | -0.26 | -0.016 | 4 | 9 |
| replaycand | conf | preU | ratchet | 2018-2026 | 0.0034 | 6399 | 952 | -0.0045 | -0.82 | -0.0013 | -0.60 | -0.030 | 4 | 9 |
| replaycand | cross | preP | hold | 2018-2026 | 0.0034 | 7139 | 486 | -0.0015 | -0.23 | -0.0007 | -0.36 | -0.022 | 5 | 9 |
| replaycand | cross | preP | ratchet | 2018-2026 | 0.0020 | 7139 | 486 | -0.0006 | -0.11 | -0.0002 | -0.10 | -0.009 | 6 | 9 |
| replaycand | cross | preU | hold | 2018-2026 | 0.0111 | 7139 | 2204 | -0.0028 | -0.33 | -0.0008 | -0.25 | -0.009 | 6 | 9 |
| replaycand | cross | preU | ratchet | 2018-2026 | 0.0080 | 7139 | 1672 | -0.0028 | -0.38 | 0.0005 | 0.20 | -0.012 | 6 | 9 |
| cap5 | conf | preP | hold | 2018-2026 | 0.0000 | 6399 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 9 |
| cap5 | conf | preP | ratchet | 2018-2026 | 0.0000 | 6399 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 9 |
| cap5 | conf | preU | hold | 2018-2026 | 0.0002 | 6399 | 14 | -0.0002 | -0.37 | -0.0001 | -0.37 | -0.109 | 4 | 9 |
| cap5 | conf | preU | ratchet | 2018-2026 | 0.0002 | 6399 | 43 | -0.0014 | -0.89 | -0.0004 | -0.65 | -0.203 | 2 | 9 |
| cap5 | cross | preP | hold | 2018-2026 | 0.0000 | 7139 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 9 |
| cap5 | cross | preP | ratchet | 2018-2026 | 0.0000 | 7139 | 0 | 0.0000 |  | 0.0000 |  |  | 0 | 9 |
| cap5 | cross | preU | hold | 2018-2026 | 0.0078 | 7139 | 689 | -0.0032 | -0.55 | -0.0004 | -0.25 | -0.033 | 5 | 9 |
| cap5 | cross | preU | ratchet | 2018-2026 | 0.0064 | 7139 | 689 | -0.0038 | -0.68 | -0.0001 | -0.08 | -0.039 | 5 | 9 |
| rawMR4 | conf | preP | hold | 2018-2026 | 0.0019 | 6399 | 652 | -0.0091 | -1.66 | -0.0022 | -1.15 | -0.090 | 2 | 9 |
| rawMR4 | conf | preP | ratchet | 2018-2026 | 0.0015 | 6399 | 652 | -0.0090 | -1.69 | -0.0024 | -1.27 | -0.088 | 2 | 9 |
| rawMR4 | conf | preU | hold | 2018-2026 | 0.0018 | 6399 | 427 | -0.0009 | -0.31 | -0.0004 | -0.30 | -0.013 | 4 | 9 |
| rawMR4 | conf | preU | ratchet | 2018-2026 | 0.0011 | 6399 | 427 | -0.0019 | -0.67 | -0.0008 | -0.66 | -0.028 | 3 | 9 |
| rawMR4 | cross | preP | hold | 2018-2026 | 0.0106 | 7139 | 1797 | -0.0175 | -1.68 | -0.0036 | -1.14 | -0.070 | 0 | 9 |
| rawMR4 | cross | preP | ratchet | 2018-2026 | 0.0083 | 7139 | 1783 | -0.0150 | -1.58 | -0.0030 | -1.11 | -0.060 | 0 | 9 |
| rawMR4 | cross | preU | hold | 2018-2026 | 0.0040 | 7139 | 1930 | -0.0018 | -0.29 | -0.0016 | -0.67 | -0.007 | 4 | 9 |
| rawMR4 | cross | preU | ratchet | 2018-2026 | 0.0025 | 7139 | 1669 | -0.0046 | -0.78 | -0.0028 | -1.24 | -0.019 | 3 | 9 |
| rawMR | conf | preP | hold | 2018-2026 | 0.0064 | 6399 | 1941 | -0.0048 | -0.48 | -0.0018 | -0.48 | -0.016 | 4 | 9 |
| rawMR | conf | preP | ratchet | 2018-2026 | 0.0057 | 6399 | 1941 | -0.0043 | -0.46 | -0.0012 | -0.37 | -0.014 | 4 | 9 |
| rawMR | conf | preU | hold | 2018-2026 | 0.0040 | 6399 | 1200 | -0.0071 | -1.21 | -0.0031 | -1.30 | -0.038 | 4 | 9 |
| rawMR | conf | preU | ratchet | 2018-2026 | 0.0029 | 6399 | 1200 | -0.0063 | -1.11 | -0.0027 | -1.21 | -0.033 | 4 | 9 |
| rawMR | cross | preP | hold | 2018-2026 | 0.0067 | 7139 | 1163 | -0.0049 | -0.54 | -0.0009 | -0.33 | -0.030 | 3 | 9 |
| rawMR | cross | preP | ratchet | 2018-2026 | 0.0045 | 7139 | 1163 | -0.0033 | -0.40 | -0.0002 | -0.08 | -0.021 | 3 | 9 |
| rawMR | cross | preU | hold | 2018-2026 | 0.0159 | 7139 | 3662 | -0.0001 | -0.01 | 0.0006 | 0.17 | -0.000 | 6 | 9 |
| rawMR | cross | preU | ratchet | 2018-2026 | 0.0124 | 7139 | 3274 | -0.0025 | -0.27 | -0.0009 | -0.27 | -0.005 | 6 | 9 |

### T0e. replaydir (first 5 signals per direction) vs the live fires
| set | live_window | n_live_rth | n_replay | live_reproduced_within_1min | replay_with_live_twin_within_1min |
|---|---|---|---|---|---|
| replaydir (first 5 per direction) | 2026-05-11..12-07 | 1776 | 4279 | 0.694 | 0.310 |

### V. Variants tried
| table | cells |
|---|---|
| fixed-rule advisory cells (signal x phase x exit x entry x fire set) | 1568 |
| walk-forward advisory cells | 588 |
| H2 cells (all-period rows) | 112 |
| H3 cells (all-period rows) | 252 |
| H3 walk-forward cells | 28 |
| H4 with-minus-against cells (all-period rows) | 28 |

### Case: 2026-12-10 QQQ CALL (from the live legs file and live fires)
| item | value |
|---|---|
| fill | 652.37 |
| stop | 644.08 |
| t1 | 653.69 |
| risk | 8.289999999999964 |
| t1_R | 0.1592279855247353 |
| fill_time | 2026-12-10 09:33:00 |
| t1_time_utc | 2026-12-10 14:36:00+00:00 |
| R_5min | 0.2907117008443882 |
| R_15min | 0.1990349819059088 |
| R_30min | -0.1652593486127877 |
| R_close | -2.4065138721351187 |
| put_fires_total | 5 |
| put_fires_after_fill | 2 |
| first_put_fire_after_fill | 2026-12-10 09:37:00 |
| price_at_first_put_fire_after_fill | 653.66 |
| R_at_first_put_fire_signal_price | 0.15560916767189015 |
