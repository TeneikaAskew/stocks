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

- Over IWM, QQQ and SPY, 2017-01-03 to 2026-11-18, from the pinned bars at 09:25: every census ticker-day's trigger, stop and first spaced target on both sides agrees with the record's census within 0.005 (0 differing days of 7,008). The ledger has 97 (IWM), 106 (QQQ) and the SPY count of extra days the census skipped: sessions whose bars the export marks unmeasured (`bars.status` names it) and the session after each (`stale_daily`).
- The record's "IWM 4,774, QQQ 4,756, SPY 4,486 sides with a trigger" are twice the census day counts (2,387, 2,378, 2,243), i.e. sides, not sides with a trigger; the census holds 4,583, 4,571 and 4,285 sides with a trigger.
- Spec done_when[0]'s IWM 2026-11-04 PUT stop (277.41) is that side's first spaced target; the stop is 285.05. Its IWM 2026-10-28 values (PUT trigger 280.57, stop 280.76, T1 282.21) are not that day's: 280.57 is the day's premarket high and CALL trigger, 280.76 the PUT stop of 2026-10-07 and 2026-10-08, 282.21 on no IWM October or November line. The tests carry the spec's values as `xfail(strict=True)` with these reasons; correct the spec and flip the tests in the same change.
- Live `premarket_analysis` rows carry a `level_basis` only from 2026-11-11 (v1 on 11-11 to 11-13, v3 on 11-16, v5 on 11-17 and 11-18), so `--cutoff recorded` can rebuild two ticker-days per ticker under the current rule; IWM 2026-11-17 differs on the CALL trigger (272.36 against 272.3679) because the live 09:20 bars and the month export differ (108 thin bars and one prior-close print against 75 and none). done_when[4]'s 99% bound is `xfail(strict=True)` with the full listing.

## Task 0: Fixtures
Spec: § Design 3 (Reproducibility). Supports done_when[0], [2], [3], [4].
- [ ] `tests/fixtures/level_study/level_param_policy.json`: the 34 seed rows of `gcp/schema.sql`, with `test_policy_fixture_matches_schema_seed` re-parsing the schema.
- [ ] `tests/fixtures/level_study/stored_rows_2026-10-01_2026-11-18.csv` (105 live rows, 21 with `level_basis`) and `daily/<T>-daily.csv` (market_data_daily 2022-10-03 to 2026-11-18), each by a read-only `scripts/db_query_cr.sh` dispatch recorded in `provenance.json`.
- [ ] `tests/fixtures/level_study/bars/IWM-2023-07.parquet` to `IWM-2026-11.parquet` and `IWM-manifest.json` (the export's basis block and sha256 per month, the fixture's own sha256 beside it), `test_bars_fixture_is_signed`.
- [ ] Commit: `test(level-study): add the maps fixtures and their provenance`

## Task 1: Tests first
Spec: § Done when. Advances every done_when item.
- [ ] `tests/scripts/test_level_study_maps.py`: `test_verified_day_2026_11_17`, `_2026_11_04`, `_2026_10_28` ([0]); `test_production_functions_only` ([1]); `test_walk_forward_calibration`, `test_fit_excludes_the_effective_date` ([2]); `test_cutoff_is_declared`, `test_recorded_cutoff_names_the_stored_row`, `test_recorded_cutoff_absent_is_named` ([3]); `test_stored_rows_reconcile` ([4]); `test_ledger_shape`, `test_reproducible` ([5]); `test_read_shape`, `test_bars_dir_reads_no_database` ([6]).
- [ ] Run: `pytest tests/scripts/test_level_study_maps.py -q` (expect: collection error, no module)
- [ ] Commit: `test(level-study): add the maps command tests (red)`

## Task 2: The command's inputs
Spec: § Design 1 (Module and command). Advances done_when[6].
- [ ] `scripts/analysis/level_study/__init__.py`, `maps.py`: `parse_args` (the spec's CLI plus `--policy`, `--stored`, `--history-start`), `schedule_for`, `load_policy_file` / `read_policy_table` / `policy_for`, `load_parquet_inputs` (manifest sha256 check, the export's measured-session rule, sane and one-minute-grid checks, `daily_from_bars` through `DataLoader.aggregate_to_timeframe` and `calculate_atr`), `load_table_inputs` (one `INTRADAY_MONTH_SQL` per ticker-month through `stored_intraday_to_eastern`, one `DAILY_SQL` per ticker), `load_daily_file`, `RunLog`.
- [ ] Run: `pytest tests/scripts/test_level_study_maps.py -k "read_shape or no_database" -q` (expect PASS once Tasks 3 to 5 land; red until then)

## Task 3: The weekly walk-forward fit
Spec: § Design 2.1 (Calibration). Advances done_when[2].
- [ ] `week_effective`, `fit_week` (the record's `calibrated()` over `HistoryCalibrator`'s frames; `LevelParams` with `source='offline_recalibration'`; the ledger record names `effective_date`, `policy_rows` by key and effective_from, every parameter's `to_basis()`), one fit per week cached in `run_ticker`.
- [ ] Run: `pytest tests/scripts/test_level_study_maps.py -k "walk_forward or excludes_the_effective_date" -q` (expect PASS)

## Task 4: The declared cutoff and the premarket snapshot
Spec: § Design 2.2 (Premarket snapshot). Advances done_when[3].
- [ ] `declared_cutoff` (HH:MM ET as an instant; `recorded` from `level_basis.premarket.fetched_at` bounded by the 09:30 open, or None with the reason), `recorded_filter_for` (the brief's own `_recorded_premarket_filter`), `premarket_for` (bars with `ts` strictly before the cutoff into `premarket_snapshot`, then `premarket_snapshot_from_row`).
- [ ] Run: `pytest tests/scripts/test_level_study_maps.py -k "cutoff" -q` (expect PASS)

## Task 5: The map, the ledger and the manifest
Spec: § Design 2.3, 2.4, 3. Advances done_when[0], [5].
- [ ] `build_session_levels` twice (`with_spacing(params, 0.0)` for the unspaced rungs), `ledger_line` (item 6's keys: cutoff, calibration, atr and basis, reference, prior_close, pre_high, pre_low, pre_filter, per side trigger, stop, spaced and unspaced targets, candidates with broken and in_window, the ATR guides, the family-tagged levels), `_blank_line` for a session that cannot be built, `manifest.json` (git commit, command, cutoff, range, policy rows, every file's sha256 or query's text and row count, outputs).
- [ ] Run: `pytest tests/scripts/test_level_study_maps.py -q` (expect: 14 passed, 3 xfailed as the facts above say)
- [ ] Commit: `feat(level-study): add the maps command composing the production level code`

## Task 6: Recorded mode against the stored rows
Spec: § Design 2.2, Risks. Advances done_when[4].
- [ ] `--cutoff recorded --stored <csv>`: the ledger's `stored` block (rule_version, fetched_at, published prices), statuses `recorded_cutoff_unavailable`, `recorded_filter_unavailable`, `rule_version_refused`.
- [ ] Run: `pytest tests/scripts/test_level_study_maps.py -k "stored_rows_reconcile" -q -rx` and read the listing (every stored row with its reason).
- [ ] With the pinned bars: `LEVEL_STUDY_BARS_DIR=<pinned> LEVEL_STUDY_DAILY_DIR=tests/fixtures/level_study/daily pytest tests/scripts/test_level_study_maps.py -k stored_rows_reconcile -rx` over the three tickers; put the listing in the PR body.

## Task 7: The AST guard
Spec: § Non-goals, Risks. Advances done_when[1].
- [ ] `test_production_functions_only` walks every module under `scripts/analysis/level_study/`: no arithmetic or statistic on a price-like name, and the production calls present. `reconcile_census.py` compares with `math.isclose` and computes nothing.
- [ ] Run: `pytest tests/scripts/test_level_study_maps.py -k production_functions_only -q` (expect PASS)

## Task 8: The full run and the census reconciliation
Spec: § Design 4 (Capacity), done_when[7].
- [ ] `python -m scripts.analysis.level_study.maps --tickers IWM,QQQ,SPY --start 2017-01-03 --end 2026-11-18 --cutoff 09:25 --history-start 2015-01-01 --bars-dir <pinned> --policy tests/fixtures/level_study/level_param_policy.json --out <dir>`; record the wall-clock stderr prints (spike run: IWM 231.9 s, QQQ 245.2 s, SPY in the PR body).
- [ ] `python -m scripts.analysis.level_study.reconcile_census --ledger <dir>/maps-<T>.jsonl --census <scratch>/census-<T>.jsonl` per ticker; the PR body carries the line counts per ticker against the record's and the count and list of differing ticker-days.
- [ ] Commit: `feat(level-study): add the census reconciliation report`

## Task 9: Close
Spec: § Done when. Closes done_when[8].
- [ ] Correct the spec's done_when[0] IWM 2026-11-04 and 2026-10-28 values and done_when[4]'s bound from the facts above (its own docs PR), then flip the three strict xfails.
- [ ] Update the 02-FEATURE-CATALOG FEAT-STRAT-001 record (Status, Last reviewed, this command under Code and Tests)
- [ ] Add this PR to 12-PR-ISSUE-TRACEABILITY
- [ ] `python3 scripts/maintenance/docs_audit.py` reports nothing origin/main does not
- [ ] `python3 scripts/gate/spec_gate.py --pr origin/main`
- [ ] `make test`
