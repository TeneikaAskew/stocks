---
feat_id: FEAT-STRAT-001
spec: docs/superpowers/specs/2026-12-02-feat-strat-001-level-study-variants.md
branch: feature/feat-strat-001-level-study-variants
pr: null
status: ready
---

# The level study, Phase 2: the clean-bar rerun and two experiments with their decision rules frozen: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
> Every task cites a spec section and the done_when item it advances. done_when items are numbered from 0 in the order of the spec's frontmatter, [0] (the clean-bar touch source) to [7] (make test, the untouched files, the records, the gate).

**Goal:** Three switches on the level study's trades command (`--touch touch-extremes-v1`, `--entry confirmed-close-any-open-v1`, `--ladder guides-on-blank-v1`), the ledger columns that let each cohort be read out of a run (`opened_through`, `ladder_rule`, `ladder_source`), the fix for issue #2190, and an aggregate command that writes the cohort tables, R per day and `decisions.json`, the spec's three frozen rules evaluated mechanically from two ledgers.

**Architecture:** `lib/playbook_rules.py` gains one entry rule and two ladder rules as pure versioned functions; it still reads no bar high or low and no production module imports it. `scripts/analysis/level_study/trades.py` fills the touch columns from the stored high and low or from `lib.bar_prints.touch_extremes`, picks the ladder the exits walk, and reads a month's bars only when a day in it can be traded. `scripts/analysis/level_study/aggregate.py` reads ledgers and nothing else: `--cohort COLUMN`, `r_per_day.csv`, and `--decide BASELINE_TRADES`. The brief, the resolver, the monitor and every stored row are untouched.

**Tech Stack:** Python, numpy, pandas, pyarrow (parquet bars), argparse, pytest.

**Spec:** docs/superpowers/specs/2026-12-02-feat-strat-001-level-study-variants.md.

## Global constraints

- Not in the diff (done_when[7]): `gcp/premarket_playbook_resolver.py`, `gcp/signal_monitor.py`, `gcp/premarket_brief.py`, `lib/strat_levels.py`, `lib/bar_prints.py`. `tests/gcp/test_playbook_rules.py::test_rules_module_is_import_only` also holds `gcp/signal_monitor_eod_resolver.py`, `scripts/replay_signal_monitor.py` and `tests/gcp/test_premarket_playbook_resolver.py` to origin/main.
- No costs, no slippage, no sizing anywhere: price on the chart only, R only (spec, Non-goals).
- What `confirmed-close-v1`, `day-type-v1`, the stops and the exits return does not change (spec, Non-goals). Every assertion of `tests/scripts/test_level_study_trades.py` and of `TestEntryConfirmedClose` that is on main stays as written; a default run (`--touch raw`, `--ladder brief-v1`) writes main's columns in main's order with main's values, and the three new columns after them.
- CLAUDE.md 3.7: a side that is not traded stays on the ledger with its reason; an unavailable value is NaN in a CSV and null in a JSON file, never 0; a session the clean-bar source cannot judge is refused by name, never walked on the stored print.
- The decision rules are the spec's Design 4 as written: splits 2017-2022, 2023-2025, 2026; ratchet-v1's R under structural-v1 on touch-extremes-v1 bars; a period with fewer trades than a rule requires is "not evaluable", never "met". The thresholds are module constants; a changed value is a new spec.
- The code was first written on `spike/level-study-variants` (never a PR) from the spec as drafted. This branch carries it under this plan: each task below says what the branch does and the test or run that verifies it, and each done_when item is checked against the approved spec's text, with a failing test first wherever the code falls short of it.
- The pinned 2017-2026 bars and maps of #2180 are not committed (about 130 MB of parquet). The two input-gated tests read their location from `LEVEL_STUDY_MAPS` and `LEVEL_STUDY_BARS` and skip, saying so, when they are unset; they are run with the inputs for the PR body.
- Results in the PR body come from this branch's commands over those inputs (CLAUDE.md 3.6): no scratch simulator.

## Task 1: Entry rule `confirmed-close-any-open-v1`
Spec: § Design 2, "Opened-through sessions". Advances done_when[1].
- [x] Tests in `tests/gcp/test_playbook_rules.py::TestEntryConfirmedCloseAnyOpen`: the version string and `ENTRY_RULES` registration; field-for-field equality with `confirmed-close-v1` on sessions whose first bar opens inside the trigger (entered, no_cross, the last-group no_cross, late_cross); a session that opens at or beyond the trigger enters on the first complete five-minute group whose closing bar closes strictly beyond it, fill at the next bar's open, CALL and PUT; no_cross and late_cross as v1 defines them; equality with the reconciliation test's own `_without_opening_gap` deviation on the committed reconcile sessions
- [x] `lib/playbook_rules.py`: `opens_through`, one shared group scan with the first-bar check as its only switch, `entry_confirmed_close_any_open`, registered in `ENTRY_RULES`
- [x] Run: `python -m pytest tests/gcp/test_playbook_rules.py -q` (expect PASS; `TestEntryConfirmedClose` unchanged from main)
- [x] Commit: `feat(level-study): add the any-open entry rule and the ladder rules` (with Task 2)

## Task 2: Ladder rules `brief-v1` and `guides-on-blank-v1`
Spec: § Design 3, "Blank cards". Advances done_when[2].
- [x] Tests in `tests/gcp/test_playbook_rules.py::TestLadders`: brief-v1 takes the map's targets and never the guides, and a side with none is `no_targets`; guides-on-blank-v1 keeps a side's map targets, gives a blank side the guides strictly beyond its trigger in the trade's direction, nearest first, at most three, and is `no_targets` only when no guide lies beyond the trigger; a price that is not finite is refused
- [x] `lib/playbook_rules.py`: `Ladder`, `ladder_brief`, `ladder_guides_on_blank`, `LADDER_RULES`, `PARAMS['ladder_max_rungs']`
- [x] Run: `python -m pytest tests/gcp/test_playbook_rules.py -k "Ladders or touch_source" -q` (expect PASS; by AST the module reads no bar high or low)

## Task 3: Clean bars, the ladder switch and `opened_through` on the trades command
Spec: § Design 1, "Clean bars", § Design 2, § Design 3. Advances done_when[0], [2], [3].
- [x] Tests in `tests/scripts/test_level_study_trades.py` (section 7a) over hand-written sessions: the clean source fills `touch_high`/`touch_low` from `lib.bar_prints.touch_extremes` and counts its flagged bar-sides; a flagged wick to T1 is reached on raw bars and not on clean bars; a flagged wick to the opposite trigger before the entry skips the side on raw bars only; the entry (status, confirming bar, fill bar, fill) is the same under both sources; a session with an unjudged bar is refused by name; `opened_through` is true, false or empty as the spec says, under either entry rule; `--ladder` default and both values, `ladder_rule` and `ladder_source` on every row; a default run keeps main's columns and adds the three after them
- [x] `scripts/analysis/level_study/trades.py`: `touch_columns` gains `touch-extremes-v1`; `--ladder` and the ladder step between the stop and the exits; the three columns after main's
- [x] Run: `python -m pytest tests/scripts/test_level_study_trades.py -q` (expect PASS, the input-gated reconciliation skipped)
- [x] Commit: `feat(level-study): add clean-bar touches, ladders and opened_through to trades`

## Task 4: Issue #2190, bars only for months that hold a tradable day
Spec: § Design 5, "Issue #2190". Advances done_when[3].
- [x] Tests: `test_a_symbol_with_no_tradable_day_reads_no_bars` (a ledger whose only record for a symbol is `session_bars_unavailable`, against an empty bars directory, writes the day's two rows with the map's status as their reason) and `test_a_tradable_day_with_no_bar_file_still_raises`
- [x] `trades.run`: rows of non-tradable days from the maps alone; each month that holds a tradable day must have its file
- [x] Run: `python -m pytest tests/scripts/test_level_study_trades.py -k "tradable" -q` (expect PASS)
- [x] Commit: `fix(level-study): read bars only for months that hold a tradable day`

## Task 5: `aggregate --cohort` and `r_per_day.csv`
Spec: § Design 4, "The frozen decision rules" (R per day; the cohorts read alone). Advances done_when[4].
- [x] Tests in `tests/scripts/test_level_study_aggregate.py`: one block per value of the cohort column with counts that sum to the traded rows, an empty value its own block, an unknown column refused, the record's five tables the same bytes with or without `--cohort`; R per day with one traded day, one measured day without a trade and one no_bars day gives the sum over two days, the days left out counted as `sessions_without_map` and `sessions_without_bars`; an unavailable figure is NaN and `summary.json` parses under a strict parser
- [x] `scripts/analysis/level_study/aggregate.py`: `--cohort COLUMN` (repeatable), `sessions`, `r_per_day`
- [x] Run: `python -m pytest tests/scripts/test_level_study_aggregate.py -q` (expect PASS)

## Task 6: `aggregate --decide BASELINE_TRADES`
Spec: § Design 4, Rule 1, Rule 2, Rule 3. Advances done_when[5].
- [x] `tests/scripts/test_level_study_aggregate.py::test_frozen_decisions`: each rule driven to met, not met and not evaluable on small written ledgers (99 trades where 100 are required is not evaluable, also when another check fails beside it); every check carries the number read, the comparison and the threshold; a ledger that is not the run a rule is read on is not evaluable; `decisions.json` is strict JSON
- [x] `aggregate.decide`, `card_rates_rule`, `opened_through_rule`, `blank_cards_rule`; `--decide` writes `decisions.json`
- [x] Run: `python -m pytest tests/scripts/test_level_study_aggregate.py::test_frozen_decisions -q` (expect PASS)
- [x] Commit: `feat(level-study): add cohorts, R per day and frozen decisions to aggregate` (Tasks 5 and 6)

## Task 7: The checks that need the pinned inputs
Spec: § Design 2 (the 536 opened-through rows of the record), § Design 3 (a default run is main's run). Advances done_when[1], [2].
- [x] With `LEVEL_STUDY_MAPS` and `LEVEL_STUDY_BARS` set to #2180's pinned inputs, run `tests/scripts/test_level_study_trades.py::test_reconciles_with_record`: 586 differing rows, 0 unexplained, the count per cause set as #2180 recorded it
- [x] With the same inputs, run `tests/gcp/test_playbook_rules.py::TestEntryConfirmedCloseAnyOpen::test_equals_the_reconciliation_deviation_on_the_records_opened_through_rows`: 536 rows checked
- [x] Run main's `trades` command and this branch's default run over the pinned inputs and compare every column the two share, row for row
- [x] Record the three results for the PR body

## Task 8: The four runs and the PR-body tables
Spec: § Design 1 to 4, § Design 6 "Capacity". Advances done_when[6].
- [x] Over the pinned inputs (bar and map hashes named): raw baseline, clean baseline (`--touch touch-extremes-v1`), clean with `--entry confirmed-close-any-open-v1`, clean with `--ladder guides-on-blank-v1`; each run's wall-clock from its manifest
- [x] `aggregate --periods 2017-2022,2023-2025,2026 --cohort opened_through --cohort ladder_source --decide <clean>/trades.csv` on each run: traded rows, T1 reach, mean ratchet and hold R with standard errors, R per day per period; the opened-through cohort and the blank-card cohort each alone; the trigger-to-T1 card-rate table per period; `decisions.json` verbatim for the three rules
- [x] The rows that differ between the raw and the clean baseline, counted by what changed (entered or not, fill, exit, R)
- [ ] Write the tables into the PR body with the commands that produced them

## Task 9: close
Spec: § Done when. Closes done_when[7].
- [ ] `make test`; `git diff origin/main --stat` shows none of the untouched files; `test_touch_source` (the AST check on `lib/playbook_rules.py`) passes
- [x] Update the 02-FEATURE-CATALOG FEAT-STRAT-001 record (Status, Last reviewed)
- [ ] Add this PR to 12-PR-ISSUE-TRACEABILITY under FEAT-STRAT-001
- [x] Name the new rule versions in docs/EXPERIMENT_REGISTRY.md's level study row; run `python3 scripts/gate/export_model_registry.py` and commit the regenerated JSON
- [x] In 03-SITE-TRACEABILITY's `## Implementation-source notes`, the `FEAT-STRAT-001 | DASHBOARD-01` cell begins with this change's `source_identity_sha256=`, describes the variants and their tests, and keeps the prior prose after `Earlier: `; commit it, produce and commit `docs/review-evidence/site-source-snapshot.json`, and verify it from the committed head
- [ ] `python3 scripts/maintenance/docs_audit.py` reports nothing new over origin/main
- [ ] `python3 scripts/gate/spec_gate.py --pr origin/main`
