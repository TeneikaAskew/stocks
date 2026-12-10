---
feat_id: FEAT-STRAT-001
spec: docs/superpowers/specs/2026-12-02-feat-strat-001-level-study-trackers.md
branch: feature/feat-strat-001-level-study-trackers
pr: 2228
status: ready
---

# The level study, Phase 2: the ten-minute readings and the prior-month 50% cluster mornings as study commands: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
> Every task cites a spec section and the done_when item it advances. done_when items are numbered from 0 in the order of the spec's frontmatter: [0] the ten-minute readings, [1] the ten-minute summary, [2] the cluster entries, [3] the frozen cluster decision, [4] the PR body's figures, [5] make test, the untouched files and the records.

**Goal:** Two study commands that rerun experiments E-B and E-C of the level study delivery program from inside the repository. `python -m scripts.analysis.level_study.ten_minute` reads a trades ledger's traded rows at the fill bar and ten bars later and writes the readings, the walk-forward and the warning table. `python -m scripts.analysis.level_study.clusters` merges a map's levels into clusters, walks the touches under two fills and evaluates the frozen rule for the prior-month 50% cluster. Neither changes the brief, the monitor, the resolver or any stored row, and no tracker is built here.

**Architecture:** `scripts/analysis/level_study/study_common.py` holds what the two commands share: the touch source (`raw`, or `lib.bar_prints.touch_extremes` under `touch-extremes-v1`), period statistics that return NaN for an empty sample, strict JSON and the manifest. `ten_minute.py` takes RSI, EMA, VWAP and the minute-of-day volume baseline from `lib.indicators` and computes none of them. `clusters.py` adds four range midpoints to the levels a map already holds and computes no other level. Both read the maps ledger and the bars through `scripts.analysis.level_study.trades` (`read_maps`, `map_status`, `bars_files`, `read_symbol_bars`, `sessions_by_day`) and `aggregate.traded_rows`. No production module imports either command.

**Tech Stack:** Python, numpy, pandas, pyarrow (parquet bars), scikit-learn (already in `requirements.txt`), argparse, pytest.

**Spec:** docs/superpowers/specs/2026-12-02-feat-strat-001-level-study-trackers.md.

## Global constraints

- Not in the diff (done_when[5]): any file under `gcp/` or `platform/`, `lib/strat_levels.py`, `lib/bar_prints.py`, `lib/indicators.py`, `lib/playbook_rules.py`. `trades.py`, `aggregate.py` and `maps.py` are read, not edited.
- No costs, fees, slippage or commissions anywhere: price on the chart only.
- CLAUDE.md 3.7: an unavailable reading or statistic is NaN in a CSV and the text and null in JSON, never 0 and never 50; a map that is not walked is a row of `sessions.csv` with its reason; a ledger that does not match the run (touch source, fill price, missing columns) stops the run.
- CLAUDE.md 3.6: every figure in the PR body comes from the two commands on this branch. The scratch scripts (`tenmin.py`, `pm50.py`) are the source of the record's definitions, not of code or of numbers.
- The fixed values are the record's and this spec's and are not searched: ten bars, EMA 9 and 20, RSI 14, five bars of volume, 0.10 ATR, 11:00 ET, the warning rule (`ema9_20` below zero and `rsi14` below 50 at the ten-minute bar), z 2.0, 100 entries, 30 warned trades, bootstrap seed 20261130 with 2,000 draws.
- Byte-identical reruns: no clock in any output or manifest; timings go to stderr.

## Where the code comes from

The commands were built test-first on the local branch `spike/level-study-trackers` (four commits on main 92aebe35) before the spec was approved, and the figures of the spike note `2026-12-08-level-study-experiments.md` were produced from that build. That note is on the local branch `spike/level-study-experiments` only; it is not on main and not on this branch, and nothing here depends on it. Tasks 2 to 4 bring those commits onto this branch unchanged (the two ten-minute commits as one); main has moved only in documents and a requirements pin since. Tasks 5 to 7 are the changes this plan makes to them.

## Readings of the spec carried from the spike, each kept or changed

The ten-minute command:

1. The fill bar is the bar at the ledger's `entry_min` (minutes after 09:30), and its open must equal the ledger's fill; a mismatch stops the run. Kept: the ledger's own column, checked, fails loud.
2. "Holding to T1, the stop or the close" is the ledger's `t1_or_loss_r`; the eventual T1 hit is `hold_max_rung >= 1`, the `aggregate` command's reach definition. Kept: one definition of reach in the study.
3. `resolved_by_10` reads touch values over the fill bar and the nine after it; the stop wins on a bar that touches both or when it comes first. The warning exit is the open of the fill bar plus ten. Kept: Design 1's words.
4. Premarket closes are every bar of the Eastern date before 09:30 (the export starts at 04:00). Kept.
5. `rsi14` is NaN under 15 closes, because `calculate_rsi` answers on any length. Kept, and extended in Task 6: it is also NaN when the closes never change, where `calculate_rsi` returns its 50 fill.
6. `ema9_20` is NaN until `calculate_ema` itself has 20 closes (the scratch script asked for 21). Kept: production's function decides.
7. `relvol5` is the five bars' volume over the sum of `minute_of_day_volume_baseline` at those five minutes, the baseline built from the 20 sessions before the day (the record's window; the spec gives no count and no production caller defines one). NaN with fewer than 20 prior sessions, fewer than five closed bars or a minute the baseline lacks; the count is on the row as `baseline_sessions`. Kept; the scratch script accepted 10 sessions and a shorter window, and the PR names that.
8. `last5` is NaN until six session bars have closed. Kept.
9. Indicators read the stored closes, highs, lows and volumes under either touch source; only the T1 and stop decisions read touch values. Kept: the spec puts touch values on `resolved_by_10` alone.
10. The walk-forward is over the still-open rows that hold every feature of every set, so the five AUCs are over the same rows; the rows dropped are counted (`rows_incomplete`). "Indicators alone" is at ten minutes. Kept.
11. A correlation is over the still-open rows that hold that reading at that bar, with n beside it; a constant reading has no correlation (null). Kept. The spec's "the same rows for the at-entry and the ten-minute figures" is read as the same population (the still-open rows) for both bars; a reading that is unavailable at one bar for a row is absent from that one figure, and its n shows it.
12. The bootstrap draws the test rows with replacement 2,000 times; a draw holding one outcome has no AUC and is counted out (`draws_used`); the interval is the 2.5 and 97.5 percentiles. Kept.
13. In the warning table a still-open row without both ten-minute readings is neither warned nor unwarned and is counted (`readings_unavailable`). "Warning-exit R" is the mean R with the rule applied; the difference and its standard error are per row. A period with rows and no warned trade has a difference of exactly 0 (the rule never fires) and a warned reach of NaN. Kept.
14. The E-B decision is `not evaluable` when a rate is missing or a later period has under 30 warned trades, and that dominates `not met`. Kept: either way no rate is quoted, which is the spec's "otherwise".

The clusters command:

15. `extra` is read when a map record has it. Kept in code; corrected here after the full-history runs. The maps command's ledger on main has no `extra` key on any record. The record's census held 17 names there (PDO, PWO, PMO, PQO, PYO and the current week, month, quarter and year highs, lows and opens), and 12 of them are in main's ledger under no key: CWH, CWL, CMH, CML, CQH, CQL, CQO, CYH, CYL, CYO, PQO, PYO. So on main's maps the level set is smaller than the record's, and the cluster figures differ for that reason alone; the PR body measures it on both maps.
16. A guide is named by the ledger's guide name, or `ATR guide` when the ledger holds bare prices. A cluster's size counts distinct (name, price) members, so two differently named guides are two levels. Kept; the scratch script named every guide `ATR guide`, so two guides alone were not a cluster there, and the PR names that.
17. Prices are the ledger's, not rounded to cents (the scratch script rounded to 2 dp). Kept.
18. The merge is measured from the cluster's lowest member; exactly 0.10 ATR does not merge. Kept: the scratch script's rule.
19. A midpoint whose high or low the map lacks is not a level that day and is named in `sessions.csv`. Kept.
20. The stop fills at the stop price (R -1), the target at the target price, the stop first on a bar touching both; the walk starts on the bar after the touch bar under both fills. Kept.
21. A touch on a bar at or before the previous entry's exit bar is not an entry. Kept.
22. `--fill` selects `entries.csv` and `summary.json`; both fills are walked on every run, because the rule reads both, so `decision.json` is the same file under either. Kept.
23. "At least 100 entries" is read from the touch fill's 2023 to 2026 morning prior-month count; the control's z below 2.0 is required under both fills. Kept.
24. A missing number, or under 100 entries, makes the result `not evaluable`, which dominates `not met`. Kept: done_when[3] asks for it.
25. Points over no-memory are percentage points; the periods also include each year walked and all years. Kept.
26. `sessions.csv` is not in the spec; it gives every map a row and a reason. Kept (CLAUDE.md 3.7).

## Task 1: Read the two indicator functions the spec left unchecked
Spec: § What was not checked, first item. Advances done_when[0].
- [x] Read `lib.indicators.calculate_vwap` and `minute_of_day_volume_baseline` against the study's bars. Neither takes a frame. `calculate_vwap(high, low, close, volume, dates)` takes five Series and resets per value of `dates`: the command passes the session's bars so far with one day key. `minute_of_day_volume_baseline(times, volume)` reads `times.dt.hour` and `.dt.minute`, so the timestamps must be converted to Eastern before the call, and returns `{minute_of_day: median}`; a minute it lacks is absent, not 0.

## Task 2: The shared helpers and the clusters command
Spec: § Design 2, § Design 3. Advances done_when[2], [3].
- [x] Bring spike commit `c4f04c0b` (`study_common.py`, `clusters.py`, `tests/scripts/test_level_study_clusters.py`)
- [x] Run: `python -m pytest tests/scripts/test_level_study_clusters.py -q` (expect PASS)
- [x] Commit: `feat(level-study): add the clusters command and its frozen rule` (dadc328c3)

## Task 3: The ten-minute command
Spec: § Design 1. Advances done_when[0], [1].
- [x] Bring spike commits `4eaba6c4` and `4e63f775` (`ten_minute.py`, `tests/scripts/test_level_study_ten_minute.py`; the bars reader is `read_volume_bars`, because `tests/gcp/test_export_intraday_bars.py::test_nothing_in_the_tree_reads_the_copy` reserves `read_bars`)
- [x] Run: `python -m pytest tests/scripts/test_level_study_ten_minute.py tests/gcp/test_export_intraday_bars.py -q` (expect PASS)
- [x] Commit: `feat(level-study): add the ten-minute readings command` (5da60fce6). Landed as one commit: the rename is inside it, so no commit on this branch holds a reader named `read_bars`

## Task 4: The package docstring
Spec: § Design 1, § Design 2. Advances done_when[0], [2].
- [x] Bring spike commit `4d7df364`: `scripts/analysis/level_study/__init__.py` names the two commands and says the four midpoints are the one thing `clusters` adds to a map
- [x] Run: `python -m pytest tests/scripts/test_level_study_maps.py -q` (expect PASS: the package's production-functions AST guard still holds)
- [x] Commit: `docs(level-study): name the ten-minute and clusters commands in the package` (4e5a457eb)

## Task 5: A next-open fill exactly at the stop or the target is dropped (#2216)
Spec: § Design 2, the next-open fill, as issue #2216 fixes its reading: "at or beyond", since an open equal to the stop is an entry with no risk. Advances done_when[2].
- [x] Write `tests/scripts/test_level_study_clusters.py::test_a_next_open_fill_exactly_at_the_stop_is_dropped` and `::test_a_next_open_fill_exactly_at_the_target_is_dropped`: a hand-written session each, the bar after the touch opening at the stop's price and at the target's price; no row in `entries.csv` under `--fill next-open`, `dropped_at_next_open` 1 in `sessions.csv`, the same touch an entry under `--fill touch`, and every R in both files finite
- [x] Run: `python -m pytest tests/scripts/test_level_study_clusters.py -k exactly_at` (expect PASS on the spike's code, which already compares with `<=`; prove the tests bite by running them once against `<` and seeing both FAIL, then restore)
- [x] Commit: `test(level-study): drop a next-open fill exactly at the stop or target` (e6e5a7a11)

## Task 6: RSI on closes that never changed is unavailable
Spec: § Design 1 and done_when[0], "a reading whose inputs are short is NaN, never 0 or 50". Advances done_when[0].
- [x] Write failing `tests/scripts/test_level_study_ten_minute.py::test_rsi_of_closes_that_never_changed_is_nan`: the fixture's flat session (fifteen closes at one price by the ten-minute bar) must read `rsi14_ten` NaN; `calculate_rsi` fills its 0/0 with 50 there
- [x] Run (expect FAIL: 50.0)
- [x] In `ten_minute.readings_at`, leave `rsi14` NaN when the closes hold no change; `calculate_rsi` is still the only RSI computation (the AST test stays as it is)
- [x] Run again (expect PASS)
- [x] Commit: `fix(level-study): leave RSI unavailable when the closes never changed` (bb0f0526b)

## Task 7: Check done_when[0] to [3] against the spec line by line
Spec: § Done when. Advances done_when[0], [1], [2], [3].
- [x] Read each clause of the four items beside the code and the test that holds it; a clause with no test gets one, written first
- [x] Known at planning: done_when[1]'s last clause ("a period with no warned trade prints its count and NaN, never a zero rate") is asserted in the text for a period with no row; add the assertion for a ticker with rows and no warned trade
- [x] Run: `python -m pytest tests/scripts/test_level_study_ten_minute.py tests/scripts/test_level_study_clusters.py -q` (expect PASS)
- [x] Commit: `test(level-study): hold the boundaries the spec's done_when names` (e8cf95ecf), one commit for the gaps found

## Task 8: The full-history runs for the PR body
Spec: § Capacity, done_when[4].
- [x] Inputs, as run: the spec names no pin and two exist, so both were run and the PR body names every hash in full. The #2180 pin (its bars and the record's census maps, sessions through 2026-11-18) and the 12-08 export, which this box planned: the pinned bars (the production export `gs://adept-mountain-474619-d4-trading-data/intraday-bars/v1/1min/` as downloaded 2026-12-08, sessions through 2026-12-07; manifest sha256 IWM `f3d47a8a…fe0631`, QQQ `59bb5b60…aa7789`, SPY `81e8b401…c4c82c`) and the maps ledger main's `maps` command built from them (2017-01-03 to 2026-12-07, cutoff 09:25, 2,496 sessions per ticker); name every hash in the PR body
- [x] `clusters` under both fills and both touch sources; record the morning figures beside E14 and E15 (212 entries +8.2 points and +0.205 R in-sample, 151 at +15.9 points and +0.396 R out of sample), `decision.json` verbatim, the wall-clock and peak memory
- [x] `ten_minute --touch raw` on the ledger main's `trades` command writes from those maps and bars; set `ten_minute.txt` beside the record's `ten-minute-study-2026-11-30.txt` and attribute each difference to a named cause
- [x] `ten_minute --touch touch-extremes-v1` on the clean-bar baseline ledger. Done at `bbb320a2b`, after the variants change merged (#2227, `9c88b6664`): this branch's `trades --touch touch-extremes-v1` over the #2180 pin writes the ledger with sha256 `030d043b7f6223d982d1142e99f6ee00a9d52a680a4fec599e45b458078030ed`, and `ten_minute` on it writes `ten_minute.txt` with sha256 `81a5c7a81bc050f378c64108145da5e4c0e44a96ea516722179f31f2286a2c24`, the same file the earlier run on the variants branch's ledger wrote

## Task 9: The experiment registry row
Spec: § Done when. Advances done_when[5].
- [x] `docs/EXPERIMENT_REGISTRY.md`: the level study row names `ten_minute` and `clusters`
- [x] `python3 scripts/gate/export_model_registry.py`; commit the JSON if it changed
- [x] Commit: `docs(registry): name the ten-minute and clusters commands on the level study row` (cc5433ecc)

## Task 10: The implementation-source note
Spec: frontmatter `site_source_notes: [DASHBOARD-01]`, done_when[5].
- [x] In `docs/product/03-SITE-TRACEABILITY.md`'s `## Implementation-source notes`, the `FEAT-STRAT-001 | DASHBOARD-01` cell begins with this change's `source_identity_sha256=`, describes the two study commands and their tests, and keeps the prior prose after `Earlier: `
- [x] Commit it, produce and commit `docs/review-evidence/site-source-snapshot.json`, verify it from the committed head (7a7158c2e, 827fb8ad7; verified again after the merge of main at a07695190, which brought documents only)
- [x] Redo both after any later change to watched source, including a merge of main that brings one. Done after the merge of #2227: the note carries `source_identity_sha256=75862a5e4e53a1641ffd543dec13107826730d58e96cba0e78e57950c786b4bd` and the sidecar verifies `identity-matched`

## Task 11: Close
Spec: § Done when. Closes done_when[5].
- [x] `make test`; `git diff origin/main --stat` shows no file under `gcp/` or `platform/` and none of the four `lib/` files (run at a07695190)
- [x] Update the 02-FEATURE-CATALOG FEAT-STRAT-001 record (Status, Last reviewed, Code, Tests), after the variants change merged
- [x] Add this PR to 12-PR-ISSUE-TRACEABILITY (#2228)
- [x] `python3 scripts/maintenance/docs_audit.py` reports nothing new over origin/main
- [x] `python3 scripts/gate/spec_gate.py --pr origin/main`
