---
feat_id: FEAT-STRAT-001
spec: docs/superpowers/specs/2026-11-30-feat-strat-001-level-study-maps-r2.md
branch: feature/feat-strat-001-level-study-maps
pr: null
status: ready
---

# The level study in the repository, part 1: the 09:25 map for any date, from production code: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
> Every task cites a spec section and the done_when item it advances. done_when items are numbered from 0 in the order of the spec's frontmatter, [0] (the verified days) to [8] (make test, the untouched files, catalog, gate).

**Goal:** One command, `python -m scripts.analysis.level_study.maps`, that rebuilds the brief's premarket map for every NYSE session of a date range from the production level code with a declared cutoff (09:25 ET, or the stored brief row's recorded cutoff) and writes one JSON line per ticker-day plus a manifest, so the level study record's census (#2158) can be regenerated inside the repository and reconciled with it row by row.

**Architecture:** `scripts/analysis/level_study/maps.py` selects dates, assembles inputs, declares the cutoff and writes the ledger; every price comes from `lib.strat_levels.build_session_levels`, `gcp.fetchers.fetch_market_data.premarket_snapshot`, `lib.level_calibration` (`trigger_window`, `HistoryCalibrator`'s `_pm_spike`, `_pm_stale_print`, `_level_cluster`, `policy_seeds`), `lib.strat_levels.policy_wide_param`, `lib.indicators.calculate_atr`, `lib.data_loader.DataLoader.aggregate_to_timeframe` and `lib.eastern_time`. `reconcile_census.py` compares a ledger with the record's census files. Inputs come from `market_data_intraday` (one query per ticker-month through `stored_intraday_to_eastern`) and `market_data_daily` (one query per ticker), or from the pinned parquet months (`--bars-dir`) with the daily bars derived from the regular-session bars, or from `--daily-dir`.

**Tech Stack:** Python, pandas, pyarrow (parquet), argparse, pytest.

**Spec:** docs/superpowers/specs/2026-11-30-feat-strat-001-level-study-maps-r2.md.

## Global constraints

- The weekly fit is the record's composition: `HistoryCalibrator`'s normalized frames cut strictly before the effective date and re-indexed to the NYSE sessions (a session with no bar is a missing sample, not an older replacement), the five history-fit keys from `lib.level_calibration`, the policy_seed keys at their seeds, the policy-wide keys from their rows. Break-derived persona parameters are not part of the map and are not fit.
- No silent fallbacks (CLAUDE.md 3.7): a session whose cutoff, filter, bars or daily history is unavailable is written with that reason on its line (`status`, `bars.status`, `premarket_status`), never with a default.
- Byte-identical reruns: no clock on any ledger line or in the manifest (`built_at` is not copied; timings go to stderr).
- `gcp/premarket_brief.py`, `gcp/premarket_playbook_resolver.py`, `lib/strat_levels.py`, `lib/level_calibration.py` and `gcp/fetchers/fetch_market_data.py` are not touched (done_when[8]).
- Fixtures name their source (`tests/fixtures/level_study/provenance.json`): the policy copy is the `gcp/schema.sql` seed, the stored rows and daily copies are read-only `scripts/db_query_cr.sh` reads with their execution id and query text, the IWM bars are the record's pinned export months 2023-07 to 2026-11 re-encoded (after-hours bars dropped, zstd, 9.8 MB) with the export's sha256 kept per month.

## Facts the spike run established (2026-11-30, branch `spike/feat-strat-001-level-study-maps`)

- Over IWM, QQQ and SPY, 2017-01-03 to 2026-11-18, from the pinned bars at 09:25: every census ticker-day's trigger, stop and first spaced target on both sides agrees with the record's census within 0.005 (0 differing days of 7,008). The ledger writes every NYSE session (2,484 per ticker) and the census lacks 97 (IWM), 106 (QQQ) and 241 (SPY) of them, in two groups, with no census day the ledger lacks:
  - 50, 54 and 127 sessions the export's basis lists as not measured (all `odd` but one `incomplete` per ticker, 2021-04-12 on all three). The record's `reconstruct.market` drops such a session whole (no daily bar, no minute bars), so `wf_ladder.py` and `census.py`, which skip a day whose prior session is not in the daily frame and then a day with no premarket bars, wrote nothing for it. The command drops the same bars (`_manifest_exclusions`) and writes the line with status `session_bars_unavailable`, the export's reason in `bars.status` and no map. Example: SPY 2017-01-20, whose export holds 177 premarket and 390 regular-session bars but whose one-minute low 226.05 is 1.00035 of the daily row's 225.97 while the highs agree (227.31), so `session_basis_verdicts` calls it ODD (`db-query-4vdsd`).
  - 47, 52 and 114 sessions after one, whose own bars are kept. The daily frame derived from the kept bars lacks the prior session, so `lib.strat_levels.build_session_levels` marks the day `stale_daily` by `daily_data_freshness` (the last bar is before `previous_session`) and publishes no level; the census skipped them because the prior session was not in its daily frame. The line's `prior_session` names that session and its bars status. Example: SPY 2017-01-23, last daily bar 2017-01-19, although its own bars are whole. With `--daily-dir` (the market_data_daily copies) the prior session's bar would be there; the derived frame is the record's composition.
  - The ledger's `ok` lines are exactly the census's days, with its 4,583, 4,571 and 4,285 sides with a trigger. Until `fix(level-study): write no map for a session whose bars the run does not keep`, the first group kept the builder's no-snapshot map under status `ok` (90, 104 and 217 sides with a trigger; the trades command traded 38 of them, IWM 13, QQQ 6 and SPY 19, on 37 `odd` and 1 `incomplete` sessions), and until `fix(level-study): keep the session's own bars status on its ledger line` its `bars.status` read `no_premarket_bars`, which was false. `test_unmeasured_session_and_the_session_after` pins both groups on SPY 2017-01-20 and 2017-01-23.
- The record's "IWM 4,774, QQQ 4,756, SPY 4,486 sides with a trigger" are the ladder dumps' line counts: `wf_ladder.py` writes one line per side (CALL and PUT) of each census day (2,387, 2,378, 2,243), with a trigger or without. 4,583, 4,571 and 4,285 of those lines have a trigger, as many as the census and the ledger hold.
- Spec done_when[0]'s IWM 2026-11-04 PUT stop (277.41) was that side's first spaced target; the stop is 285.05. Its IWM 2026-10-28 values (PUT trigger 280.57, stop 280.76, T1 282.21) were not that day's: 280.57 is the day's premarket high and CALL trigger, 280.76 the PUT stop of 2026-10-07 and 2026-10-08, 282.21 the day's first up ATR guide. The spec PR now carries the values the census and the builder give (the owner's reviewer's correction), and the tests assert them with no xfail.
- Live `premarket_analysis` rows carry a `level_basis` only from 2026-11-11: 21 rows over the three tickers (v1 on 11-11 to 11-13, v3 on 11-15, a Sunday row with no premarket, and 11-16, v5 on 11-17 and 11-18). done_when[4] is restated as a per-row account. Under `--cutoff recorded` the 15 v1 and v3 rows are not comparable with v5 (the v1 rows also record no premarket filter: `recorded_filter_unavailable`); of the 6 v5 rows, 4 equal the stored triggers, stops and first spaced targets on both sides and 2 differ where the live 09:20 bars and the month export differ: IWM 2026-11-17's CALL trigger (272.36 against 272.3679; 108 thin bars and one prior-close print against 75 and none) and QQQ 2026-11-17's CALL trigger and PUT stop (666.16 against 666.15; 7 thin bars and 20 stale prints against 1 and 18). The same over the pinned months and over the fixture's QQQ and SPY 2026-11 months.
- The manifest of the spike's first full run names 8a14bc81, a commit made while the run was going: `git rev-parse HEAD` was read when the manifest was written. The commit is now read when the run starts, with `git_tracked_changes`.

## Task 0: Fixtures
Spec: § Design 3 (Reproducibility). Supports done_when[0], [2], [3], [4].
- [x] `tests/fixtures/level_study/level_param_policy.json`: the 34 seed rows of `gcp/schema.sql`, with `test_policy_fixture_matches_schema_seed` re-parsing the schema.
- [x] `tests/fixtures/level_study/stored_rows_2026-10-01_2026-11-18.csv` (105 live rows, 21 with `level_basis`) and `daily/<T>-daily.csv` (market_data_daily 2022-10-03 to 2026-11-18), each by a read-only `scripts/db_query_cr.sh` dispatch recorded in `provenance.json`.
- [x] `tests/fixtures/level_study/bars/IWM-2023-07.parquet` to `IWM-2026-11.parquet` and `IWM-manifest.json` (the export's basis block and sha256 per month, the fixture's own sha256 beside it), `test_bars_fixture_is_signed`.
- [x] `QQQ-2026-11`, `SPY-2016-12`, `SPY-2017-01` and `SPY-2026-11` re-encoded the same way with their manifests, so the stored-row reconciliation covers the three tickers and the unmeasured-session test has SPY 2017-01-20; `test_bars_fixture_is_signed` checks every manifest; `provenance.json` records the daily-row read behind the ODD verdict (`db-query-4vdsd`).
- [x] `daily/<T>-daily.csv` and `stored_rows_2026-10-01_2026-11-18.csv` force-added: `.gitignore`'s `*.csv` had kept them out of git, so a clean checkout failed the maps tests that read them (a fresh clone at 1e957ce9: 4 failed, 16 passed; at a882f6be: 21 passed). `test_fixtures_are_tracked` fails on any fixture file git does not track.
- [x] Commit: with the tests (`test(level-study): add the maps command tests and fixtures (red)`), the new months with the tests that read them, and `test(level-study): track the CSV fixtures .gitignore hid`

## Task 1: Tests first
Spec: § Done when. Advances every done_when item.
- [x] `tests/scripts/test_level_study_maps.py`: `test_verified_day_2026_11_17`, `_2026_11_04`, `_2026_10_28` ([0]); `test_production_functions_only` ([1]); `test_walk_forward_calibration`, `test_fit_excludes_the_effective_date` ([2]); `test_cutoff_is_declared`, `test_recorded_cutoff_names_the_stored_row`, `test_recorded_cutoff_absent_is_named` ([3]); `test_stored_rows_reconcile` ([4]); `test_ledger_shape`, `test_reproducible` ([5]); `test_read_shape`, `test_bars_dir_reads_no_database` ([6]).
- [x] Run: `pytest tests/scripts/test_level_study_maps.py -q` (expect: collection error, no module)
- [x] Commit: `test(level-study): add the maps command tests and fixtures (red)`

## Task 2: The command's inputs
Spec: § Design 1 (Module and command). Advances done_when[6].
- [x] `scripts/analysis/level_study/__init__.py`, `maps.py`: `parse_args` (the spec's CLI plus `--policy`, `--stored`, `--history-start`), `schedule_for`, `load_policy_file` / `read_policy_table` / `policy_for`, `load_parquet_inputs` (manifest sha256 check, the export's measured-session rule, sane and one-minute-grid checks, `daily_from_bars` through `DataLoader.aggregate_to_timeframe` and `calculate_atr`), `load_table_inputs` (one `INTRADAY_MONTH_SQL` per ticker-month through `stored_intraday_to_eastern`, one `DAILY_SQL` per ticker), `load_daily_file`, `RunLog`.
- [x] Run: `pytest tests/scripts/test_level_study_maps.py -k "read_shape or no_database" -q` (expect PASS once Tasks 3 to 5 land; red until then)

## Task 3: The weekly walk-forward fit
Spec: § Design 2.1 (Calibration). Advances done_when[2].
- [x] `week_effective`, `fit_week` (the record's `calibrated()` over `HistoryCalibrator`'s frames; `LevelParams` with `source='offline_recalibration'`; the ledger record names `effective_date`, `policy_rows` by key and effective_from, every parameter's `to_basis()`), one fit per week cached in `run_ticker`.
- [x] Run: `pytest tests/scripts/test_level_study_maps.py -k "walk_forward or excludes_the_effective_date" -q` (expect PASS)

## Task 4: The declared cutoff and the premarket snapshot
Spec: § Design 2.2 (Premarket snapshot). Advances done_when[3].
- [x] `declared_cutoff` (HH:MM ET as an instant; `recorded` from `level_basis.premarket.fetched_at` bounded by the 09:30 open, or None with the reason), `recorded_filter_for` (the brief's own `_recorded_premarket_filter`), `premarket_for` (bars with `ts` strictly before the cutoff into `premarket_snapshot`, then `premarket_snapshot_from_row`).
- [x] Run: `pytest tests/scripts/test_level_study_maps.py -k "cutoff" -q` (expect PASS)

## Task 5: The map, the ledger and the manifest
Spec: § Design 2.3, 2.4, 3. Advances done_when[0], [5].
- [x] `build_session_levels` twice (`with_spacing(params, 0.0)` for the unspaced rungs), `ledger_line` (item 6's keys: cutoff, calibration, atr and basis, reference, prior_close, pre_high, pre_low, pre_filter, per side trigger, stop, spaced and unspaced targets, candidates with broken and in_window, the ATR guides, the family-tagged levels), `_blank_line` for a session that cannot be built, `manifest.json` (git commit, command, cutoff, range, policy rows, every file's sha256 or query's text and row count, outputs).
- [x] Run: `pytest tests/scripts/test_level_study_maps.py -q` (expect: 14 passed, 3 xfailed as the facts above say)
- [x] Commit: `feat(level-study): add the maps command composing the production level code`
- [x] Every session's line keeps its own `bars.status` (ok, the reason its bars were dropped, or `no_bars`), with the premarket selection in `bars.premarket` and `prior_session` (day, bars status, `in_daily`); a session whose `bars.status` is not ok is written with status `session_bars_unavailable` and no map; `pre_filter.pre_filter_params` carries the snapshot's own filter record; the manifest's commit is read when the run starts, with `git_tracked_changes`. Tests: `test_unmeasured_session_and_the_session_after`, `test_manifest_names_the_commit_the_run_started_on`. Commits: `fix(level-study): keep the session's own bars status on its ledger line`, `feat(level-study): carry the premarket snapshot's filter record on each line`, `fix(level-study): name the commit the run started on in the manifest`, `fix(level-study): write no map for a session whose bars the run does not keep`
- [x] Spec r2 (#2174), item 7: each month's database rows are selected with `inserted_at` and placed with `lib.eastern_time.place_stored_rows`, as `gcp.calibrate_level_params.read_minutes` places them, and a read without `inserted_at` raises (`test_database_reader_places_proven_rows` on tests/gcp/test_recompute_readers_by_proof.py's SPY 2025-05-05 session; red before the fix with the proven bars four hours late); a later `--start` reproduces the longer run within 1e-9 (`test_subrange_equals_longer_run`; red before the fix: the derived daily ATR, Wilder's smoothing, started at `--history-start`, so the trigger-window fits depended on `--start`, and the daily bars are now derived from every pinned month through `--end`); `test_production_functions_only` holds `maps.py` and `reconcile_census.py`. Commits: `test(level-study): a later --start reproduces the longer run (red)`, `fix(level-study): derive the daily bars from every pinned month`, `test(level-study): the database reader places proven rows as the calibrator (red)`, `fix(level-study): place intraday rows by proof, as the production calibrator does` (closes #2173)
- [x] Run: `pytest tests/scripts/test_level_study_maps.py -q` (24 passed, no xfail)
- [x] The approved spec's wording held by the tests: `test_verified_days_equal_the_census` runs the one-day command for IWM 2026-11-17 and checks the three verified days against the record's census lines (`census_IWM_verified_days.jsonl`, copied verbatim); `test_walk_forward_calibration` runs the sentinel check; `test_cutoff_is_declared` checks every day of the two-month run. Commit: `test(level-study): hold the approved done_when wording in the maps tests`

## Task 6: Recorded mode against the stored rows
Spec: § Design 2.2, Risks. Advances done_when[4].
- [x] `--cutoff recorded --stored <csv>`: the ledger's `stored` block (rule_version, fetched_at, published prices), statuses `recorded_cutoff_unavailable`, `recorded_filter_unavailable`, `rule_version_refused`.
- [x] Run: `pytest tests/scripts/test_level_study_maps.py -k "stored_rows_reconcile" -q -s` and read the listing (every stored row with a level_basis, with its comparison or why it is not comparable); the test covers the three tickers from the fixture months.
- [x] With the pinned bars: `LEVEL_STUDY_BARS_DIR=<pinned> LEVEL_STUDY_DAILY_DIR=tests/fixtures/level_study/daily pytest tests/scripts/test_level_study_maps.py -k stored_rows_reconcile -s` gives the same listing; put it in the PR body.

## Task 7: The AST guard
Spec: § Non-goals, Risks. Advances done_when[1].
- [x] `test_production_functions_only` walks every module under `scripts/analysis/level_study/`: no arithmetic or statistic on a price-like name, and the production calls present. `reconcile_census.py` compares with `math.isclose` and computes nothing.
- [x] Run: `pytest tests/scripts/test_level_study_maps.py -k production_functions_only -q` (expect PASS)

## Task 8: The full run and the census reconciliation
Spec: § Design 4 (Capacity), done_when[7].
- [x] `python -m scripts.analysis.level_study.maps --tickers IWM,QQQ,SPY --start 2017-01-03 --end 2026-11-18 --cutoff 09:25 --history-start 2015-01-01 --bars-dir <pinned> --policy tests/fixtures/level_study/level_param_policy.json --out <dir>`; record the wall-clock stderr prints. Run at a882f6be (manifest `git_tracked_changes` false; scratch output `runs/full-v2`): IWM 233.4 s, QQQ 242.8 s, SPY 225.2 s, 701.4 s in all. Earlier runs: 713.0 s (the spike's first, from a working tree its manifest misnamed) and 763.1 s at a4420d98 (another session's test suite ran beside it).
- [x] `python -m scripts.analysis.level_study.reconcile_census --ledger <dir>/maps-<T>.jsonl --census <scratch>/census-<T>.jsonl --ladder <scratch>/ladder-<T>.jsonl --run-log <the run's stderr>` per ticker; the PR body carries the line counts per ticker against the record's and the count and list of differing ticker-days. 0 differing ticker-days for each ticker (2,387, 2,378 and 2,243 days in both). Sides with a trigger: ledger 4,583, 4,571 and 4,285 over 2,484 sessions each, all on the days in both; census the same; ladder dumps 4,774, 4,756 and 4,486 lines (two per census day), 4,583, 4,571 and 4,285 with a trigger. Ledger-only days, none with a trigger: `session_bars_unavailable` 50, 54 and 127, `stale_daily` 47, 52 and 114.
- [x] Commit: `feat(level-study): report the item 8 counts in the census reconciliation`, `feat(level-study): total the ledger-only days by kind in the reconciliation` and `fix(level-study): name the census loop's first skip for consecutive sessions`, with `test_census_reconciliation_counts`

## Task 9: Close
Spec: § Done when. Closes done_when[8].
- [x] Correct the spec's done_when[0] IWM 2026-11-04 and 2026-10-28 values and done_when[4]'s bound from the facts above (its own docs PR), then flip the three strict xfails. The owner's reviewer corrects the spec on the spec PR; the three strict xfails are ordinary tests on this branch (`test(level-study): assert the corrected verified-day values`, `test(level-study): reconcile every stored row that carries a level_basis (red)`).
- [x] `python -m scripts.maintenance.doc_inventory --snapshot tests/fixtures/live_gcp_snapshot_2026-09-07.json --restore` after the last edit to `maps.py`: its SQL makes it a reader of four tables in `docs/product/infrastructure/05-c-DATA_DEPENDENCIES.md`, with line numbers, so `test_committed_docs_pass_every_gate` fails until the blocks are re-rendered (`docs(inventory): list the level study maps command's table reads`). Re-render after any later edit that moves those lines.
- [ ] Update the 02-FEATURE-CATALOG FEAT-STRAT-001 record (Status, Last reviewed, this command under Code and Tests)
- [ ] Add this PR to 12-PR-ISSUE-TRACEABILITY
- [ ] `python3 scripts/maintenance/docs_audit.py` reports nothing origin/main does not
- [ ] `python3 scripts/gate/spec_gate.py --pr origin/main`
- [x] `make test`: 11479 passed, 77 skipped (2026-11-30, at 474d1e03 with a clean tree, OMP_NUM_THREADS=1)
