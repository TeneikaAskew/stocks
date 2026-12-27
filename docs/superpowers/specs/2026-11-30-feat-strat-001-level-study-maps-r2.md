---
feat_id: FEAT-STRAT-001
req_ids: [REQ-REPLAY-001, REQ-REPLAY-002, REQ-DATA-001, REQ-DATA-002, REQ-DATA-003]
issues: []
site_source_notes: [DASHBOARD-01]
canvases: []
done_when:
  - "python -m scripts.analysis.level_study.maps --tickers IWM --start 2026-11-17 --end 2026-11-17 --cutoff 09:25 --bars-dir tests/fixtures/level_study/bars --out <dir> writes one JSON line for IWM 2026-11-17 whose CALL trigger is 272.94, CALL stop 270.74, CALL first spaced target 274.665, PUT trigger 270.74, PUT stop 271.97, PUT spaced T1 absent and first down ATR guide 268.28, and tests/scripts/test_level_study_maps.py asserts those values and, from the same fixture bars, IWM 2026-11-04 (CALL trigger 285.05, CALL stop 283.19, CALL spaced T1 absent; PUT trigger 278.46, PUT stop 285.05, PUT first spaced target 277.41) and IWM 2026-10-28 (CALL trigger 280.57, CALL stop 279.38, CALL spaced T1 absent; PUT trigger 279.38, PUT stop 280.17, PUT first spaced target 277.95), each of which equals the record's census line for that day"
  - "tests/scripts/test_level_study_maps.py::test_production_functions_only passes: by AST, scripts/analysis/level_study/maps.py defines no function that computes a level, a trigger, a stop, a target, an ATR, a premarket extreme or a calibration value; every such value comes from lib.strat_levels.build_session_levels, lib.strat_levels.LevelParams, lib.level_calibration (trigger_window, pm_spike, pm_stale_print, level_cluster and HistoryCalibrator's frames), gcp.fetchers.fetch_market_data.premarket_snapshot, lib.indicators and lib.eastern_time, and the module's own code only selects dates, assembles inputs, declares the cutoff and writes the ledger"
  - "tests/scripts/test_level_study_maps.py::test_walk_forward_calibration passes: for every session in a two-month fixture the calibration row the ledger records has effective_date equal to the first session of that session's week and was fit on daily and minute observations strictly before effective_date (the test feeds a frame with a sentinel value on effective_date and asserts it is absent from every fit), and the policy rows used are the level_param_policy rows the ledger names by key and version"
  - "tests/scripts/test_level_study_maps.py::test_cutoff_is_declared passes: the premarket snapshot of each day is built from bars with ts strictly before the declared cutoff (09:25 ET by default; --cutoff recorded uses the stored premarket_analysis row's level_basis.premarket.fetched_at, and the ledger line names which), and a bar at or after the cutoff with a higher high than any earlier bar never moves the day's pre_high"
  - "tests/scripts/test_level_study_maps.py::test_stored_rows_reconcile passes over the fixture copy of premarket_analysis rows for 2026-10-01 to 2026-11-18, read once through scripts/db_query_cr.sh and committed with its execution id: every row with a readable level_basis (2026-11-11 onward, 21 rows; earlier rows carry none) is rebuilt with --cutoff recorded; a row whose level_basis rule_version differs from the one the command builds is listed as not comparable with both versions; every comparable row's triggers, stops and first spaced targets equal the stored values within 0.005 or are listed with both values and the premarket inputs on each side: the stored basis's print-filter counts (thin bars excluded, prior-close print bars, stale prints and spikes excluded) and its filtered premarket high, low and VWAP, against the same from the export's bars before the same cutoff; a stored level_basis records no total premarket bar count, so none is compared and its absence excuses nothing; the test fails on any difference whose filtered premarket high, low and VWAP agree within 0.005, and prints the full list"
  - "The ledger is one JSON line per ticker-day with: symbol, day, cutoff, calibration effective_date and the parameter values used, atr and its basis, reference, prior_close, pre_high, pre_low, pre_filter (spike and stale-print verdicts), and per side trigger, stop, spaced targets, unspaced targets (spacing 0), candidates with broken and in_window, the ATR guides, and the family-tagged level list (prior day, week, month, quarter, year highs, lows, closes, opens and the gap edges) the builder emitted; the run writes a manifest with the git commit, the sha256 of every input file or the query text and row count of every table read, the policy rows, the cutoff and the date range; and a second run over the same inputs produces a byte-identical ledger (tests/scripts/test_level_study_maps.py::test_reproducible)"
  - "Reads are batched: one market_data_intraday query per ticker per calendar month from --history-start through --end and one market_data_daily query per ticker for that range, never a query per day; each month's minute rows are selected with inserted_at and placed with lib.eastern_time.place_stored_rows, as the production calibrator's gcp.calibrate_level_params.read_minutes places them (a row its inserted_at proves a true UTC instant is read where it is stored, and lib.eastern_time.stored_intraday_to_eastern places only the others), and a read that returns no inserted_at raises (tests/scripts/test_level_study_maps.py::test_database_reader_places_proven_rows reads the SPY 2025-05-05 session built by tests/gcp/test_recompute_readers_by_proof.py through the command's reader and gets the premarket bars the calibrator's reader gets, where the inference-only reader moves them four hours); --history-start defaults to 1,150 days before --start, which covers the 750-session calibration lookback and the daily warm-up, so the months before --start are read and counted like the rest (tests/scripts/test_level_study_maps.py::test_read_shape counts queries on a fake query_fn: 3 tickers x 2 months from --history-start through --end gives 6 intraday and 3 daily reads); a run from a later --start gives, for every session both runs cover, the same triggers, stops, targets, ATR and calibrated parameters as the longer run within 1e-9 (tests/scripts/test_level_study_maps.py::test_subrange_equals_longer_run, over the fixture bars with each run's default --history-start); with --bars-dir the run reads no database at all"
  - "The PR body reports the measured wall-clock of the command over 2017-01-03 to 2026-11-18 for the three tickers from pinned bars, the sides with a trigger per ticker in the ledger, in the record's census and in the record's ladder dumps, with what each counts, the count and list of ticker-days whose trigger, stop or first spaced target differs from the record's census by more than 0.005 (scripts/analysis/level_study/reconcile_census.py), and every ticker-day the ledger holds and the census lacks, grouped by the ledger's status for it with the root cause of each group"
  - "make test passes; gcp/premarket_brief.py, gcp/premarket_playbook_resolver.py, lib/strat_levels.py, lib/level_calibration.py and gcp/fetchers/fetch_market_data.py are not in the PR's diff; 02-FEATURE-CATALOG FEAT-STRAT-001 record shows Status and Last reviewed for this PR, 12-PR-ISSUE-TRACEABILITY lists it, the branch run of python3 scripts/maintenance/docs_audit.py reports nothing that origin/main does not, and python3 scripts/gate/spec_gate.py --pr origin/main passes; 03-SITE-TRACEABILITY's FEAT-STRAT-001 DASHBOARD-01 implementation-source note begins with this change's source_identity_sha256 and describes the study command and its tests ahead of an Earlier: clause holding the prior prose unchanged, and docs/review-evidence/site-source-snapshot.json regenerated from the final committed source passes scripts/maintenance/doc_source_snapshot.py verify against origin/main"
status: approved
supersedes: null
---

# The level study in the repository, part 1: the 09:25 map for any date, from production code (r2)

This spec replaces the unmerged spec of #2162 (`docs/superpowers/specs/2026-11-30-feat-strat-001-level-study-maps.md` on that PR's branch, never on main), re-cut under the review cap after Codex's second round there. The owner approved that text on 2026-11-30; what differs here is listed so the approval can be given again on the difference alone:

- **Item 5** names the premarket inputs a stored `level_basis` actually records, the print filter's counts and the filtered high, low and VWAP, in place of a total bar count it does not record (Codex, first round on 730e44aa).
- **Item 7** counts the months read from `--history-start` and requires a run from a later `--start` to give the same maps as the longer run (Codex, first round on 730e44aa).
- **Item 7** reads minute bars through `place_stored_rows` with `inserted_at`, as the production calibrator does, in place of the inference-only `stored_intraday_to_eastern`, with a regression test on the session the inference gets wrong (Codex, second round on a0560c2b, missed on 730e44aa; issue #2173).
- **Frontmatter and item 9** declare the site component the code sits behind (`site_source_notes: [DASHBOARD-01]`) and require its implementation-source note and snapshot, without which the docs-audit clause of item 9 could not be met (found by the first implementation, not by review).

Nothing else changed.

## Problem

The level study record (`docs/research/2026-11-29-intraday-brief-level-study/`, #2158) rebuilt the brief's 09:25 map for every session of SPY, QQQ and IWM from 2017 to 2026: 14,016 sides with a trigger, the census every experiment in the record stands on. It did so with a scratch wrapper (`wf_ladder.py`, `reconstruct.py`, `late.py`, outside the repository) that composes the production functions, `lib.level_calibration` for the weekly walk-forward parameters, `gcp.fetchers.fetch_market_data.premarket_snapshot` for the premarket extremes and filter, and `lib.strat_levels.build_session_levels` for the map, with a 09:25 cutoff on the stored one-minute bars. Nothing in the repository can run that again. `BRIEF_AS_OF` rebuilds a brief for one date through the brief job, but its premarket cutoff is the stored row's recorded `fetched_at` (rows exist from 2026-01-20 only), its Strat clock is 08:30, and it writes a brief, not a ledger.

The owner's instruction (2026-11-29): the walk-forward and the prior-month 50% tracker must be rerun from inside the repository. REQ-REPLAY-002 says the same: where a production job lacks the as-of flag an audit needs, add it to the production path rather than keep the bespoke harness. This spec is the map half; the trade rules are `docs/superpowers/specs/2026-11-30-feat-strat-001-level-study-rules-r2.md`.

## Non-goals

- No change to how any level, trigger, stop, target, ATR, premarket extreme or calibration value is computed. The module calls the production functions and nothing else computes a price (item 2 holds it by AST).
- No change to the brief job, the playbook resolver, the level builder, the calibrator or the premarket snapshot function (item 9).
- No current-period levels (current week, month, quarter, year highs and lows) and no opens beyond what the builder already emits. The record's E9 census added them in scratch; they are not in the production map and are not added here. The session 50% levels of E14 are derived from emitted prior-period highs and lows by the rules spec, not stored here.
- No trades, no entries, no outcomes. The ledger is the map.
- No production write. The command reads and writes files only.

## Approaches considered

1. **A study command under `scripts/analysis/level_study/` that composes the production functions with a declared cutoff and writes a ledger.** Chosen: it is the scratch wrapper rewritten against the repository's own modules, with the cutoff, the calibration date and every input hash on the ledger.
2. Extend `BRIEF_AS_OF` in the brief job with a `--cutoff` and a ledger output. Rejected: the brief job writes `premarket_analysis` and posts to Discord; threading a no-write ledger mode through it touches the production path for a research need, and its 08:30 Strat clock and recorded-cutoff semantics are the live contract, not the study's.
3. Commit the scratch census files as fixtures and skip the rebuild. Rejected: a fixture nobody can regenerate is a claim, not evidence (CLAUDE.md 3.11).

## Design

### 1. Module and command

`scripts/analysis/level_study/__init__.py`, `maps.py`. Command:

```
python -m scripts.analysis.level_study.maps --tickers SPY,QQQ,IWM --start 2017-01-03 --end 2026-11-18 \
    --cutoff 09:25 --out <dir> [--bars-dir <dir>] [--daily-dir <dir>] [--cutoff recorded]
```

Inputs: one-minute bars and daily bars, from `market_data_intraday` and `market_data_daily` through `gcp.database` and `lib.eastern_time.place_stored_rows` with `inserted_at` (one intraday query per ticker-month from `--history-start`, one daily query per ticker), or from parquet files under `--bars-dir` and `--daily-dir` for a pinned run. Policy rows from `level_param_policy` as of each calibration date, or from a committed copy under `--policy`.

### 2. Per session

For each NYSE session in the range (`lib.eastern_time.session_schedule`):

1. **Calibration.** The parameters in force are the weekly walk-forward fit the production calibrator makes: effective at the first session of the week, fit on daily and minute observations strictly before that date, through `lib.level_calibration` (`trigger_window`, `pm_spike`, `pm_stale_print`, `level_cluster`, over `HistoryCalibrator`'s normalized frames). One fit per week, cached. The ledger names the effective date, the policy rows by key and version, and every parameter value.
2. **Premarket snapshot.** `gcp.fetchers.fetch_market_data.premarket_snapshot(ticker, session_date, bars, prior, level_params, cutoff, recorded_filter=...)` over the day's bars from 04:00 ET to strictly before the cutoff, with the calibrated filter. Default cutoff 09:25 ET, the study's; `--cutoff recorded` reads the stored row's `level_basis.premarket.fetched_at` where a row exists (2026-01-20 onward) so the rebuild can be reconciled against production (item 5).
3. **Map.** `lib.strat_levels.build_session_levels(ticker, day, history, atrs, snapshot, params)`, twice: with the calibrated spacing and with spacing 0, so the ledger carries both the spaced targets the brief publishes and the unspaced rungs the record's E12 to E13 used. The ATR guides come from the builder's own level map.
4. **Ledger line.** Everything item 6 lists, in the builder's own units, no rounding.

### 3. Reproducibility

The run writes `manifest.json`: git commit, command line, cutoff, date range, policy rows, and for every input file its sha256 or for every table read the query text and row count. A second run over the same inputs is byte-identical (item 6). The record's census files are not committed; the fixture is one ticker-month of bars and the three verified days plus the 2026-10-01 to 2026-11-18 stored rows already in the bucket copy the record used.

### 4. Capacity (CLAUDE.md rule 0)

- Volume: 3 tickers x about 2,480 sessions; about 143 ticker-months of one-minute bars (about 2.0 million rows per ticker); daily bars about 2,500 rows per ticker.
- Velocity: 143 intraday reads and 3 daily reads for the full range; zero writes to any table. A run from a later `--start` also reads the months from `--history-start` (default 1,150 days before `--start`: about 38 more months a ticker), since the weekly fit needs up to 750 sessions before its effective date.
- Wall-clock: the scratch wrapper measured about 220 s per ticker for the full range at one cutoff on this container; the expectation is under 15 minutes for three tickers, reported in the PR body (item 8). No Cloud Run job, no scheduler; the command runs where the bars are readable.
- Cost: $0 new.

## Risks

- Corrections made before approval (2026-11-30), from the first implementation: item 1's values for 2026-11-04 and 2026-10-28 had been transcribed wrongly into the draft; the corrected values are the production builder's on the pinned bars and equal the record's census line for each day. Item 5 assumed stored level_basis rows from 2026-01-20; production holds them only from 2026-11-11 (21 rows in the window), so it compares those rows and explains every difference by its premarket inputs instead of a share. The implementation reproduced the record's census on every shared ticker-day of all three tickers (0 differing days over IWM 2,387, QQQ 2,378 and SPY 2,243 days) and builds maps for some days the census lacks, which item 8 lists with their cause.
- `market_data_intraday` holds two timestamp conventions before 2026-09-28 (CLAUDE.md 3.9); the read goes through `place_stored_rows` with `inserted_at`, the production calibrator's reader, which reads a proven true-UTC row where it is stored and leaves only the unproven ones to `stored_intraday_to_eastern`. Item 7's regression test holds the session the inference alone gets wrong; item 5's reconciliation and item 1's verified days cover 2026 only and could not catch it. A pinned parquet run (`--bars-dir`) bypasses the table and is the reference for the record's numbers.
- The weekly calibration fit on history can differ from the parameters the live brief recorded on a given day (the live calibrator ran on the data it had then). Item 5 bounds the difference on the 2026 rows and lists every exception; the ledger records which parameters it used so no number is unexplained.
- The AST test (item 2) can be satisfied by moving a computation into a helper module. The test walks every module under `scripts/analysis/level_study/`.
