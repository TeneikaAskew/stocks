# Spike: the level study's Phase 2 experiments, run before the specs are approved

**Date:** 2026-12-08 · **FEAT:** FEAT-STRAT-001 · **Branch:** `spike/level-study-experiments` (never a PR)

## What this is, and what it is not

The owner asked on 2026-12-08 for the experiments of the level study delivery program
(`docs/plans/2026-11-30-level-study-delivery-program.md`, Phase 2) to be run on the full history
and on the sessions arriving since the record was written. The three specs that would deliver
them (PRs #2192, #2193, #2196) are still `status: draft`, and no PR can merge while the spec gate
workflow fails to start (#2008). So this is a spike: the commands were built on a `spike/` branch
from the two drafted specs and run from that branch.

Every figure below therefore comes from **code that has not been reviewed or merged**, under the
**decision rules as drafted on 2026-12-02**, which the owner has not approved. Nothing here
changes the brief, the monitor, the resolver or any stored row. The runs read the production bar
export and write files; they read no database. No costs enter any figure.

When the specs are approved the same code moves to `feature/` branches under plans and review,
and the record (`docs/research/2026-11-29-intraday-brief-level-study/`) gets its dated addendum
from the merged commands. If a reviewed command gives a different number, that number replaces
the one here.

## Inputs

- Bars: `gs://adept-mountain-474619-d4-trading-data/intraday-bars/v1/1min/`, downloaded
  2026-12-08, 144 months per ticker, sessions through 2026-12-07. Manifest sha256: IWM
  `f3d47a8a…fe0631`, QQQ `59bb5b60…aa7789`, SPY `81e8b401…c4c82c`.
- Maps: `scripts.analysis.level_study.maps` on main `92aebe35`, 2017-01-03 to 2026-12-07,
  cutoff 09:25, `--history-start 2015-01-01`, policy `tests/fixtures/level_study/level_param_policy.json`.
  2,496 sessions per ticker; 672 s.
- Code: variants at `ee7f8add` (`ef6af9f0` after it changes a docstring only), trackers at `4e63f775`, merged
  on this branch. 133 study and rules tests pass.

Check on the inputs: the raw run on this branch equals the run of main's own `trades` command on
every column the two share (14,976 rows, 3,610 trades, zero differences). Main's run in turn equals
the ledger pinned in #2180 on every row the two share; it has 888 more rows through 2026-11-18,
all untraded (`session_bars_unavailable` 462, `stale_daily` 426).

## Results, 2017-01-03 to 2026-12-07

R is in units of each trade's risk; standard errors in brackets.

### The four runs

| Run | Trades | T1 reach | Ratchet R 2017-2022 | 2023-2025 | 2026 | Hold R 2017-2022 | 2023-2025 | 2026 |
|---|---|---|---|---|---|---|---|---|
| Raw bars | 3,610 | 34.7% | +0.034 (0.027) | +0.058 (0.034) | +0.074 (0.062) | +0.051 (0.029) | +0.067 (0.036) | +0.106 (0.064) |
| Clean bars (`touch-extremes-v1`) | 3,609 | 34.7% | +0.044 (0.027) | +0.074 (0.034) | +0.087 (0.062) | +0.062 (0.029) | +0.070 (0.036) | +0.107 (0.064) |
| Clean, opened-through sessions entered | 4,149 | 36.0% | +0.039 (0.024) | +0.099 (0.033) | +0.112 (0.060) | +0.058 (0.026) | +0.096 (0.034) | +0.137 (0.062) |
| Clean, guides on blank cards | 4,309 | 36.0% | +0.036 (0.025) | +0.081 (0.031) | +0.085 (0.055) | +0.050 (0.026) | +0.067 (0.032) | +0.094 (0.057) |

Raw against clean: 28 trades differ. In 27 the raw run was stopped or held back by a print the
clean bars set aside; one trade (SPY 2019-06-20 PUT) is not entered on clean bars. Two of the 28
are in the last two months (QQQ 2026-11-24, SPY 2026-11-04).

### Rule 1, card rates (E-D): met

T1 reach by trigger-to-T1 distance, clean baseline:

| Bucket | 2017-2022 | 2023-2025 | 2026 | All years |
|---|---|---|---|---|
| under 0.30 ATR | 64% (278) | 59% (141) | 60% (50) | 62% (469) |
| 0.30 to 0.60 ATR | 41% (1,098) | 42% (603) | 45% (182) | 42% (1,883) |
| over 0.60 ATR | 13% (701) | 15% (411) | 17% (145) | 14% (1,257) |

The order holds in every period and every later rate is within the rule's band. As drafted, the
card may show the pooled rates (62%, 42%, 14%), labelled as conditional on entering.

### Rule 2, opened-through sessions: met as written, on a thin first step

The cohort alone (sessions that opened through the trigger, entered on a confirmed close), ratchet R:

| Period | Trades | Mean R |
|---|---|---|
| 2017-2022 (chooses) | 373 | +0.013 (0.051) |
| 2023-2025 (scores) | 134 | +0.309 (0.120) |
| 2026 (scores) | 33 | +0.397 (0.211) |

R per day with the cohort added is above the baseline's in both scoring periods (0.057 against
0.039; 0.065 against 0.047). The rule's outcome is "a proposal for a flagged resolver change goes
to the owner".

Read it with two cautions. The choosing period passes on +0.013 with a standard error of 0.051,
which is a coin's width from failing; under the T1-or-loss exit the same cohort is -0.008 there.
By year the cohort is negative in 2018, 2019 and 2020 and positive from 2021 on, so the result is
"it has worked for six years", not "it always worked". And the four cohort trades since 2026-11-19
lost 2.22 R between them.

### Rule 3, blank cards (E-E): nothing to decide; pooled R per day is below the baseline's in 2017-2022

The blank-card cohort alone: -0.007 R (383) in 2017-2022, +0.111 (245) in 2023-2025, +0.077 (72)
in 2026. Whatever the numbers, the drafted rule keeps a guide labelled a guide and T1 the scored
target.

### E-B, ten minutes after the fill: met

Of 3,609 clean-bar trades, 245 resolved inside ten minutes (T1 166, stop 79); 3,364 were still open.

- Walk-forward (trained 2017-2022, scored 2023-2026): AUC 0.710 from the geometry at entry, 0.780
  from the geometry at ten minutes, 0.783 with the four indicators added. The indicators' gain is
  +0.003 (95% interval -0.002 to +0.008).
- The warning (EMA spread and RSI both against the trade at ten minutes) marks 404 trades. They
  reach T1 14.6% of the time against 34.7% for the rest: 17% against 35% in 2017-2022, 10% against
  34% in 2023-2025, 12% against 35% in 2026 (33 warned).
- Exiting on the warning is worth +0.004 R a trade (0.005): nothing. No exit rule, as the spec
  fixed before the run.

The record's own figures were AUC 0.780, +0.002, +0.003 R (0.005) and 17% against 35%. As drafted,
the status line may quote the two reach rates.

### E-C, the prior-month 50% cluster: met

Touches before 11:00 ET of a cluster holding the prior month's midpoint, entered in the direction
of arrival, clean bars:

| | Touch fill | Next-open fill |
|---|---|---|
| 2017-2022 | 208 entries, +0.208 R (0.086) | 208, +0.148 R (0.083) |
| 2023-2026 | 169 entries, +0.297 R (0.097), z 3.05 | 166, +0.324 R (0.102), z 3.17 |
| 2026 alone | 75 entries, +0.188 R (0.149) | 74, +0.234 R (0.160) |
| Control, other clusters, 2023-2026 | 3,890 entries, +0.011 R (0.019) | 3,858, +0.009 R (0.020) |

All three conditions hold on raw and on clean bars. Per ticker in 2023-2026 (touch fill): SPY
+0.363 (72), IWM +0.292 (43), QQQ +0.214 (54). As drafted, a log-only tracker may be proposed in
its own spec; nothing trades on it. The record had 212 entries at +0.205 R in sample and 151 at
+0.396 R out of sample.

## The sessions since the record: 2026-11-19 to 2026-12-07 (12 sessions)

`forward-2026-12-07.md` beside this note is the script's output. In short: 18 clean-bar trades,
T1 reach 33%, ratchet +2.37 R, hold +3.96 R; the four opened-through trades lost 2.22 R; no trade
was warned at ten minutes; no morning touch of a prior-month 50% cluster occurred (the control had
49 entries at -0.086 R). Twelve sessions decide nothing on their own; the table grows by one
session each night.

## Rerunning

```bash
# every session from 2026-11-19 to the newest in the export, about one minute
bash docs/superpowers/spikes/2026-12-08-level-study-experiments/forward.sh /path/to/workdir
```

The full-history commands are the ones `forward.sh` runs, with `--start 2017-01-03` on the maps
and `aggregate --periods 2017-2022,2023-2025,2026 --decide <clean trades.csv>` after each trades
run. Wall-clock here: maps 672 s, each trades run about 2 minutes, `ten_minute` 91 to 149 s, each
`clusters` run about 3 minutes.

`results/` holds the decision files verbatim, the per-period tables and the ten-minute text.

## Not done here

- E-A (monitor entry against confirmed-close entry) and E-F (exit parity) wait for replayable
  signal exits (spec PR #2192), which needs the owner's decisions and paid replay runs.
- The specs' PR-level items: the docs records, the docs audit, `spec_gate.py --pr`, external
  review. Those belong to the feature branches.
- Where each spec left a reading open the builders chose one and listed it; the lists are in the
  session's reports and go into the PR bodies. The choices that move a number: the ten-minute
  volume baseline is the 20 sessions before the day; cluster prices are not rounded to cents;
  Rule 2 and Rule 3 read ratchet R as the spec's Design 4 says.
