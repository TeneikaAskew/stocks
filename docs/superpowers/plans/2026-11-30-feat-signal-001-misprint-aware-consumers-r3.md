---
feat_id: FEAT-SIGNAL-001
spec: docs/superpowers/specs/2026-11-30-feat-signal-001-misprint-aware-consumers-r3.md
branch: feature/feat-signal-001-misprint-aware-r3
pr: null
status: ready
---

# Misprint-aware consumers r3 implementation plan

> For agentic workers: use superpowers:subagent-driven-development or superpowers:executing-plans.
> Every task cites a spec section and the done_when item it advances. Items are
> numbered 1 to 14 in the spec's `done_when` order.

Shared fixtures: the four named sessions (SPY 2026-10-16, SPY 2026-11-04,
SPY 2026-11-05, IWM 2026-10-16) are the regular-session bars of the level
study's pinned parquet copies of `market_data_intraday`, written to
`tests/fixtures/misprint_sessions/<TICKER>_<date>.csv` with a `sources.json`
naming the parquet and each file's sha256. The ten known sessions and the
clean sample stay in `tests/fixtures/bar_prints/` (unchanged).

## Task 1: the helper, rule touch-extremes-v1
Spec: § Design 1. Advances done_when[1].
- [ ] Write failing tests in `tests/lib/test_bar_prints_consumers.py` (columns, judging by position and `session_close`, reference, causal scale, threshold, body collapse, NaN for unjudged, version and params, no write)
- [ ] Run: `pytest tests/lib/test_bar_prints_consumers.py` (expect FAIL: no `touch_extremes`)
- [ ] Implement `touch_extremes`, `TOUCH_RULE_VERSION`, `TOUCH_PARAMS` appended to `lib/bar_prints.py`; no existing line changes
- [ ] Run again (expect PASS)
- [ ] Commit: `feat(bar-prints): add touch_extremes, the causal consumer rule`

## Task 2: agreement with the stored flags and prefix parity
Spec: § Design 1, "intraday_bar_flags stays the audit record". Advances done_when[2].
- [ ] Write `test_agreement_with_stored_flags`: ten known sessions and the clean sample, differences named bar by bar; changing-volatility fixture side by side; whole equals every prefix
- [ ] Run (expect FAIL), implement any helper correction, run again (expect PASS)
- [ ] Commit with Task 1

## Task 3: no earlier fill
Spec: § Approaches considered 4, § Design 1 "the touch value of a flagged side is the bar's own body". Advances done_when[3].
- [ ] Write `test_no_earlier_fill` (bars A, B, C; `_traded_exit` on touch values fills on C, stored walk fills on A and stops on B)
- [ ] Run (expect FAIL), implement the resolver walk on touch values (Task 7), run again (expect PASS)

## Task 4: terminal bars
Spec: § Design 1 "positional terminal policy". Advances done_when[4].
- [ ] Write `test_terminal_bars` (15:58-only, 15:59-only, half day 12:58 and 12:59)
- [ ] Run (expect FAIL), implement, run again (expect PASS)

## Task 5: LegStateTracker reads touch values and records the touch
Spec: § Design 2 (touched_ts, judged_ts). Advances done_when[5].
- [ ] Write `tests/lib/test_strat_levels.py::TestLegStateTrackerMisprints`
- [ ] Run: `pytest tests/lib/test_strat_levels.py -k Misprints` (expect FAIL)
- [ ] Add `touch_high`, `touch_low`, `touched_ts`, `judged_ts` keyword arguments and the touch record to `LegStateTracker.update`; existing positional behaviour unchanged
- [ ] Run `pytest tests/lib/test_strat_levels.py` (expect PASS, existing cases untouched)
- [ ] Commit: `feat(strat-levels): leg tracker folds touch values and records the touch`

## Task 6: the monitor's session buffer
Spec: § Design 2. Advances done_when[6].
- [ ] Write `tests/gcp/test_signal_monitor_misprints.py` (buffer, completeness, close-minute completion, `finalize_session`, four deliveries, SPY 2026-11-04, under-three-bars line, touched_ts/judged_ts)
- [ ] Run (expect FAIL)
- [ ] Implement `session_bars`, `_ingest_session_bars`, `_judge_session_bars`, `finalize_session`; `_update_session_extremes` and `_update_leg_trackers` fold judged bars only; `reset_session_state` clears the buffer
- [ ] Give the two named fire-path fixtures their completed follower bars and clock; run `tests/gcp/test_signal_monitor.py tests/gcp/test_signal_monitor_level_state.py` (expect PASS)
- [ ] Commit: `feat(signals): judge level touches on completed bars through a session buffer`

## Task 7: the playbook resolver walks touch values
Spec: § Design 3. Advances done_when[7] (and closes Tasks 3 and 4's resolver halves).
- [ ] Write `tests/gcp/test_premarket_playbook_resolver.py::TestMisprints` (four named sessions, stored and clean outcomes, terminal-minute sessions, misprint_rule, misprints_ignored, RESOLVER_VERSION bump, no-flag session byte for byte)
- [ ] Run (expect FAIL)
- [ ] `resolve_one` reads to `session_close`, runs `touch_extremes` once, binds the two new columns; `resolve_leg`, `_traded_exit`, `resolve_plan` walk `touch_high`/`touch_low`
- [ ] Run again (expect PASS)
- [ ] Commit: `feat(resolver): walk touch values and record the misprint rule`

## Task 8: the EOD resolver is untouched
Spec: § Design 3, second paragraph. Advances done_when[8].
- [ ] `git diff origin/main -- gcp/signal_monitor_eod_resolver.py tests/gcp/test_signal_monitor_eod_resolver.py` is empty
- [ ] `pytest tests/gcp/test_signal_monitor_eod_resolver.py` passes
- [ ] The single-source test (Task 10) asserts `_detect_exit` reads no high or low

## Task 9: replay completes the session
Spec: § Design 4. Advances done_when[9].
- [ ] Write `tests/gcp/test_replay_misprints.py` (clock at bar end, finalize at rollover and after the last bar, SPY 2026-11-04 equals the whole-session and sliding-poll deliveries, terminal-minute sessions through `replay_ticker`, revised-forming 15:59 decides nothing)
- [ ] Run (expect FAIL)
- [ ] Change `scripts/replay_signal_monitor.py`: `replay_clock_ts` at the end of the bar's minute, `finalize_session` at rollover and after the last bar, nothing else
- [ ] Run again, plus `pytest tests/scripts/test_replay_signal_monitor.py` unchanged (expect PASS)
- [ ] Commit: `feat(replay): complete the close-minute bar through finalize_session`

## Task 10: single source by AST
Spec: § Design 6. Advances done_when[10].
- [ ] Write `tests/meta/test_bar_touch_single_source.py`
- [ ] Run (expect FAIL until Tasks 6 and 7 land), run again (expect PASS)
- [ ] Commit: `test(meta): hold the monitor and resolver to touch values by AST`

## Task 11: schema
Spec: § Design 5. Advances done_when[11].
- [ ] Write `tests/gcp/test_misprint_columns_schema.py` (two columns, nullable, no default, on both tables; four CREATE TABLEs byte for byte as on main)
- [ ] Run (expect FAIL), add the `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` blocks to `gcp/schema.sql`, run again (expect PASS)
- [ ] Commit: `feat(schema): misprint_rule and misprints_ignored on the playbook outcome rows`

## Task 12: the PR body's measurements
Spec: § Design 7, § Non-goals (re-resolution). Advances done_when[12].
- [ ] Time `touch_extremes` over a 100-bar buffer and a 390-bar session (hermetic)
- [ ] Run the helper over the bucket copy 2026-09-01 to 2026-11-18 (needs the bucket copy)
- [ ] Count the affected resolved rows read-only through `scripts/db_query_cr.sh` and list the `PLAYBOOK_RESOLVE_*` invocations (needs Cloud SQL)

## Task 13: make test and the diff limits
Spec: § done_when 13. Advances done_when[13].
- [ ] `make test` passes
- [ ] `git diff origin/main --stat` shows none of the files the item excludes; `lib/bar_prints.py`'s diff is additive

## Task 14: close
Spec: § Done when. Closes done_when[14].
- [ ] Update the 02-FEATURE-CATALOG FEAT-SIGNAL-001 record (Status, Last reviewed)
- [ ] Add this PR to 12-PR-ISSUE-TRACEABILITY
- [ ] Docs audit reports nothing new over origin/main (`python3 scripts/maintenance/docs_audit.py`)
- [ ] `python3 scripts/gate/spec_gate.py --pr origin/main`
