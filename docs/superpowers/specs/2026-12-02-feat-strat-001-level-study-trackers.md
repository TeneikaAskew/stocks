---
feat_id: FEAT-STRAT-001
req_ids: [REQ-REPLAY-001, REQ-REPLAY-002, REQ-MODEL-001, REQ-DATA-001, REQ-DATA-003]
issues: []
site_source_notes: [DASHBOARD-01]
canvases: []
done_when:
  - "tests/scripts/test_level_study_ten_minute.py passes for the readings: python -m scripts.analysis.level_study.ten_minute --trades LEDGER --bars-dir DIR --touch SOURCE --out DIR writes readings.csv with one row per traded ledger row that has at least ten regular-session bars after its fill bar; each row carries resolved_by_10 (T1 or the stop touched, on touch values, in the ten bars from the fill bar) and, at the fill bar and ten bars later, dist_left, move_since_entry, last5, ema9_20, rsi14, relvol5 and vwap_dist as Design 1 defines them, each read from bars that had closed before that bar opened; RSI, EMA, VWAP and the minute-of-day volume baseline come from lib.indicators (calculate_rsi, calculate_ema, calculate_vwap, minute_of_day_volume_baseline) and by AST the command computes none of the four itself; a reading whose inputs are short is NaN, never 0 or 50; and on a fixture session written in the test every reading equals a value computed by hand in the test"
  - "tests/scripts/test_level_study_ten_minute.py passes for the summary: the command writes summary.json and ten_minute.txt with the count resolved by ten minutes (T1, stop) and the count still open, and computes every statistic that follows over the still-open rows only (resolved_by_10 false), the same rows for the at-entry and the ten-minute figures, so no reading taken after a trade ended and no warning exit on a closed trade enters a figure; a fixture with one trade that reaches T1 in the first ten bars, one that stops in them and trades that stay open asserts the two early trades are counted as resolved and are in no correlation, model, warning table or reach rate; over the still-open rows it gives the correlation of each reading with the eventual T1 hit at entry and at ten minutes for 2017-2022 and 2023-2026, the walk-forward AUC and Brier score (standardised logistic regression, C 1.0, trained on 2017-2022, scored on 2023-2026) for the five feature sets Design 1 names, the AUC gain from the indicators at ten minutes with a 95 percent bootstrap interval from a seeded generator, and the warning rule's table (warned count, hold R, warning-exit R, their difference with its standard error, T1 reach warned against unwarned) for 2017-2022, 2023-2025, 2026 and all years and per ticker; two runs on the same inputs write identical files; a period with no warned trade prints its count and NaN, never a zero rate"
  - "tests/scripts/test_level_study_clusters.py passes for the entries: python -m scripts.analysis.level_study.clusters --maps DIR --bars-dir DIR --touch SOURCE --fill {touch,next-open} --out DIR builds, for each map with status ok, the level set Design 2 defines (the map's levels and extra levels without the parent-bar pair, its ATR guides, and the midpoints of the prior day, prior week, prior month and premarket ranges), merges levels closer than 0.10 ATR into clusters, walks the regular session's touch values for the sequence of clusters touched, and writes entries.csv with one row per touch of a cluster of two or more levels that arrives from a different cluster and has a cluster ahead: kind ('PM50 cluster' when the cluster holds the prior-month midpoint, else 'other cluster'), the level names, touch time, direction, entry, stop (the level or cluster it came from), target (the nearest level or cluster ahead), outcome (target, stop or close), R and the no-memory probability back divided by back plus ahead; no entry opens while an earlier one is open; on fixture sessions written in the test the rows equal rows written by hand, under both fills"
  - "tests/scripts/test_level_study_clusters.py::test_frozen_decision passes: the command writes summary.json and decision.json; summary.json gives, for each kind, all day and for touches before 11:00 ET, per period (2017-2022, 2023-2026, 2026 alone, each year) and per ticker: entries, mean R with its standard error and z, and points over no-memory over resolved entries and over all entries; decision.json evaluates Design 3's rule from the two fills' summaries and records every number read, each threshold and one of 'met', 'not met' or 'not evaluable'; the test drives the rule to each outcome on written ledgers, including a period with fewer than 100 entries ('not evaluable', never 'met')"
  - "The PR body gives, from the code that merges and over the pinned 2017 to 2026 bars and maps (hashes named): ten_minute.txt for the clean-bar baseline ledger beside the record's ten-minute-study-2026-11-30.txt, with each figure that differs attributed to a named cause (production-rule trades against the record's 4,128, clean bars, lib.indicators definitions against the record's scratch definitions); the cluster summary under both fills beside the record's E14 and E15 figures (212 morning entries +8.2 points and +0.205 R in-sample, 151 at +15.9 points and +0.396 R out of sample); decision.json verbatim; and each command's wall-clock"
  - "make test passes; no file under gcp/ or platform/ and neither lib/strat_levels.py, lib/bar_prints.py, lib/indicators.py nor lib/playbook_rules.py is in the PR's diff; 02-FEATURE-CATALOG FEAT-STRAT-001 record shows Status and Last reviewed for this PR, 12-PR-ISSUE-TRACEABILITY lists it, docs/EXPERIMENT_REGISTRY.md's level study row names the two commands, 03-SITE-TRACEABILITY's implementation-source note for (FEAT-STRAT-001, DASHBOARD-01) carries the source identity with docs/review-evidence/site-source-snapshot.json verified, the branch run of python3 scripts/maintenance/docs_audit.py reports nothing that origin/main does not, and python3 scripts/gate/spec_gate.py --pr origin/main passes"
status: approved
supersedes: null
---

# The level study, Phase 2: the ten-minute readings and the prior-month 50% cluster mornings, rerun from the repository

Experiments E-B and E-C of the level study delivery program (`docs/plans/2026-11-30-level-study-delivery-program.md`). Both exist only as scratch scripts and one committed text file. This spec moves each into a study command that reads the committed maps and trades ledgers, and fixes each decision rule before the command exists. Read on `origin/main` 92aebe35.

## Problem

1. **The ten-minute readings.** The record's addendum (`docs/research/2026-11-29-intraday-brief-level-study/README.md:303`, output in `ten-minute-study-2026-11-30.txt`) says: of 4,128 trades, 3,799 were open ten minutes after the fill; the updated distance to T1 carries the information (walk-forward AUC 0.780), the four momentum readings add +0.002 (interval −0.004 to +0.007), and a warning exit is worth +0.003 R (standard error 0.005) while warned trades reach T1 17% of the time against 35%. Those figures came from a script outside the repository, on the record's simulator's trades, on raw bars, with indicators written by hand in the script.
2. **The prior-month 50% cluster.** The record's one directional finding (E14 and E15, README lines 111 to 115 and finding 4): a touch before 11:00 of a cluster that contains the prior-month midpoint continued more often than chance, 212 entries at +8.2 points in 2017 to 2022 and 151 at +15.9 in 2023 to 2026, with other clusters flat. Same provenance: scratch code, and the tables were aggregated inline and not saved.

The program plan's rule for each is fixed already: the ten-minute line is informational whatever the numbers and no exit rule ships; the cluster gets a log-only tracker if it reproduces, and nothing trades on it. What is missing is the reproduction and an exact statement of "reproduces".

## Non-goals

- No change to the brief, the monitor, the resolver or any stored row. No tracker is built here: a log-only tracker in the monitor is a production change with its own spec, opened only if Design 3's rule is met.
- No exit rule from the ten-minute readings, whatever they show.
- No new level, no parameter search: ten bars, 0.10 ATR and 11:00 are the record's values and stay fixed.
- No costs anywhere, by the owner's standing instruction.

## Design

### 1. `ten_minute`: the same trade read at the fill and ten bars later

Input: a trades ledger from `scripts.analysis.level_study.trades` and the bars it was built from, with the same `--touch` source. For each traded row with at least ten regular-session bars after the fill bar the readings are written; a row whose T1 or stop is touched in those ten bars is marked `resolved_by_10` and is counted, and every correlation, model and warning figure is over the rows still open at ten minutes, as the record's were (3,799 of 4,128):

| Reading | Definition, at bar j (the fill bar, then the fill bar plus ten), from bars closed before j |
|---|---|
| `dist_left` | signed distance from the last close to T1, in ATR |
| `move_since_entry` | signed move from the fill to the last close, in ATR (0 at the fill) |
| `last5` | signed change of the close over the last five bars, in ATR |
| `ema9_20` | `calculate_ema` 9 minus 20 over the session's closes with its premarket closes ahead of them, signed, in ATR |
| `rsi14` | `calculate_rsi` 14 over the same closes; 100 minus it for a PUT |
| `relvol5` | volume of the last five bars over `minute_of_day_volume_baseline` for those minutes (prior sessions only) |
| `vwap_dist` | signed distance of the last close from `calculate_vwap` for the session so far, in ATR |

The record's script wrote its own EMA, a close-weighted VWAP and a 20-session median baseline. Production's functions replace them, because the status line will be drawn from production's readings; the PR names each definition that differs and what it moved.

Feature sets for the walk-forward: geometry at entry (`dist_left`, risk in ATR, entry minute); geometry plus the four indicators at entry; updated geometry at ten minutes (`dist_left`, `move_since_entry`, `last5`, risk, entry minute); updated geometry plus indicators; indicators alone. The warning rule is fixed here as the record words it ("the EMA spread and RSI both oppose the trade"): at the ten-minute bar, `ema9_20` below zero and `rsi14` below 50; its exit is the open of that bar, compared with holding to T1, the stop or the close. The record's own thresholds were typed inline and not saved, so these two are this spec's and are stated before any run.

**Decision (E-B), fixed now.** No exit rule ships, whatever the numbers. The status line in Phase 3 may quote the warned and unwarned reach rates only if warned is below unwarned in 2017 to 2022, in 2023 to 2025 and in 2026, with at least 30 warned trades in each of the two later periods; otherwise the line reports progress toward T1 and the next rung and no rate. The command prints the comparison; nothing else turns on it.

### 2. `clusters`: touches of a level cluster, entered in the direction of arrival

The level set of a session is everything the 09:25 map holds (its `levels` and `extra` entries except the parent-bar pair, its ATR guides) plus four midpoints, (high + low) ÷ 2 of the prior day, the prior week, the prior month and the premarket range, which is the definition of the Pine script `session-levels-trends` the record followed. Levels closer than 0.10 ATR merge into one cluster, priced at its lowest member, as the record's script did.

The session is walked bar by bar on touch values. A bar touches every cluster inside its range; touches are ordered by distance from the previous cluster touched (from the bar's open for the first). An entry is a touch of a cluster of two or more levels arriving from a different cluster: direction is the direction of arrival, the stop is the level or cluster it came from, the target is the nearest level or cluster ahead, and a position still open at the close is marked there. Under `--fill touch` the entry price is the cluster's; under `--fill next-open` it is the next bar's open, and the entry is dropped when that open is already beyond the stop or the target. One entry at a time.

The statistic is mean R. Under a walk with no memory the expected R of any such entry is zero whatever the stop, target and close marking, so mean R over its standard error needs no assumption about entries that end at the close. Points over no-memory (share reaching the target minus the mean of back ÷ (back + ahead)) are reported both over resolved entries and over all entries, because the record's inline table did not keep which it used.

### 3. The frozen rule for the cluster (E-C)

Over touches before 11:00 ET of clusters that contain the prior-month midpoint, a log-only tracker is proposed (its own spec; nothing trades on it) only if all of these hold:

1. mean R is above zero in 2017 to 2022 under both fills;
2. mean R is above zero in 2023 to 2026 under both fills, with z at or above 2.0 under the touch fill and at least 100 entries;
3. the control (morning touches of other clusters) has a lower mean R than the prior-month clusters in 2023 to 2026 under both fills, and its own z there is below 2.0.

2026 alone and each year are reported without a threshold: the record counts about 150 morning entries in four years, so one year cannot carry a test. If the rule is not met, no tracker is proposed and the record's finding 4 gets a dated addendum saying what the repository run found.

### 4. Capacity (CLAUDE.md rule 0)

- Volume: the pinned bars (three tickers, 2017 to 2026, one-minute) and about 7,000 maps; the ten-minute command reads about 3,600 traded rows.
- Velocity: no database, no network. One pass over each session's bars per command; the walk-forward fits five logistic regressions on a few thousand rows and one 2,000-draw bootstrap.
- Wall-clock: not measured, since neither command exists; both are single passes over data the trades command reads in 110 seconds, and the PR reports each command's seconds.
- Cost: $0. No job, no schedule.

## Risks

- **The reproduction differs from the record.** It will: the trades are production's rules on clean bars, not the record's 4,128. The PR attributes each difference; the rules above read the repository run alone.
- **A positive cluster result invites trading it.** The rule's only outcome is a proposal for a log, and the non-goals say so.
- **Indicator definitions.** Using production's functions means the reproduced AUC can move for a reason that is not the market. The PR names each definition that differs.

## What was not checked

- Whether `calculate_vwap` and `minute_of_day_volume_baseline` accept a session frame shaped as the study's bars are; the plan's first task reads both before any code.
- Any figure from the repository commands. Neither exists yet.
- How the record's inline cluster table treated entries that ended at the close.
