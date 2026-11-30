---
feat_id: FEAT-STRAT-001
spec: docs/superpowers/specs/2026-11-30-feat-strat-001-level-study-rules-r2.md
branch: feature/feat-strat-001-level-study-rules
pr: null
status: ready
---

# The level study's entry, filter, stop and exit rules as versioned rule variants: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
> Every task cites a spec section and the done_when item it advances. done_when items are numbered from 0 in the order of the spec's frontmatter, [0] (the entry rule) to [9] (make test, untouched files, the record).

**Goal:** Write the level study record's rules once, in the repository, as pure versioned functions over one side's regular-session bars and map values (`lib/playbook_rules.py`); run them from a study command that assembles inputs and writes a ledger (`scripts/analysis/level_study/trades.py`) and a second command that writes the record's tables (`aggregate.py`); and reconcile the ledger row for row with the record's 4,128 structural-stop trades.

**Architecture:** `lib/playbook_rules.py` holds one function per rule, each named by a string version (`confirmed-close-v1`, `day-type-v1`, `structural-v1`, `five-minute-floored-v1`, `t1-or-loss-v1`, `ratchet-v1`, `hold-v1`), reading a side's bars as numpy arrays of `open`, `close`, `touch_high`, `touch_low` and the bar's minute of the session; the rules never read `high` or `low`. `scripts/analysis/level_study/trades.py` reads the maps ledger (one JSON line per ticker-day: `day`, `atr`, `sides[CALL|PUT]{trigger, stop, targets[{price}]}`, the census ledger's schema, which the maps command's ledger must keep), selects each session's bars from 09:30 ET to `lib.eastern_time.session_close`, fills `touch_high`/`touch_low` from the stored high and low (`--touch raw`) or from `lib.bar_prints.touch_extremes` (`--touch touch-extremes`), runs the rules per side and writes `trades.csv` and `manifest.json`. `aggregate.py` reads `trades.csv` and writes the record's tables. No production module imports the rules.

**Tech Stack:** Python, numpy, pandas, pyarrow (parquet bars), argparse, pytest.

**Spec:** docs/superpowers/specs/2026-11-30-feat-strat-001-level-study-rules-r2.md.

## Global Constraints

- Not in the diff (done_when[5], [9]): `gcp/premarket_playbook_resolver.py`, `gcp/signal_monitor.py`, `gcp/signal_monitor_eod_resolver.py`, `scripts/replay_signal_monitor.py`, `lib/strat_levels.py`, `tests/gcp/test_premarket_playbook_resolver.py`.
- No costs, no slippage, no sizing: price only.
- CLAUDE.md 3.7: a side that is not traded stays on the ledger with `entry_status` and `skip_reason`; an unavailable value is NaN, never 0; a map whose trigger or stop is missing is a skipped side with a reason, never a default.
- The scratch simulator (`exp3.py`) is the source of the rule semantics, not of the code: no bar loop is ported; the rules are per-side pure functions and the command only assembles inputs and writes the ledger (REQ-REPLAY-001).
- The reconciliation test matches rows on (symbol, day, side); every difference is listed with both values; the only admitted cause is a flagged bar-side under `lib.bar_prints.isolated_prints` or the scratch clip (a wick beyond 0.3 ATR past both neighbours' extremes and the bar's own body), reproduced inside the test only. Thresholds in the test are the spec's (at most 40 rows), never adjusted to fit.
- The pinned 2017-2026 bars and maps are not committed (about 130 MB of parquet); the reconciliation test reads their location from `LEVEL_STUDY_MAPS` and `LEVEL_STUDY_BARS` and skips, saying so, when they are unset. The expected ledger is committed.

## Task 1: Fixtures from the record
Spec: § 3 Reconciliation, § 1 Touch source. Advances done_when[0], [1], [7].
- [ ] Copy the record's 4,128 structural-stop final-rule trades to `tests/fixtures/level_study/trades-2017-2026.csv` with `symbol, day, side, entry_min, trigger, stop, T1, atr, fill, exit_t1_or_loss_r, ratchet_r, hold_r, max_rung, exit_bar`; header comment lines give the sha256 of the scratch source file.
- [ ] Write IWM 2026-11-17's regular-session stored bars to `tests/fixtures/level_study/bars/IWM-2026-11.parquet` and its map record to `tests/fixtures/level_study/maps/IWM.jsonl` (census schema).
- [ ] Commit: `test(level-study): pin the record's ledger and the IWM 2026-11-17 fixture`

## Task 2: Entry rule `confirmed-close-v1`
Spec: § 1 Entry. Advances done_when[0].
- [ ] Write failing tests in `tests/gcp/test_playbook_rules.py`: opened_through at the first bar, group confirmation and fill at the next open, no_cross, late_cross after minute 120, the IWM 2026-11-17 PUT fill at 270.64 on the 10:40 bar and the CALL first touch at 09:46.
- [ ] Run: `pytest tests/gcp/test_playbook_rules.py -k entry` (expect FAIL: module missing)
- [ ] Implement `entry_confirmed_close` in `lib/playbook_rules.py`
- [ ] Run again (expect PASS)
- [ ] Commit: `feat(playbook-rules): confirmed-close-v1 entry rule`

## Task 3: Filter `day-type-v1`
Spec: § 1 Filter. Advances done_when[1].
- [ ] Write failing tests: opposite_printed_first (IWM 2026-11-17 PUT), late_and_flat after minute 60 under 0.5 ATR, a passing side; the skipped row stays on the ledger with its reason.
- [ ] Run (expect FAIL), implement `filter_day_type`, run again (expect PASS)
- [ ] Commit: `feat(playbook-rules): day-type-v1 filter`

## Task 4: Stop rules
Spec: § 1 Stops. Advances done_when[2].
- [ ] Write failing tests: structural-v1 returns the brief's stop unchanged; five-minute-floored-v1 takes the confirming group's extreme and moves it to 0.10 ATR from the fill when nearer; a fill at or beyond the stop is `fill_beyond_stop`; `risk_atr` is the signed distance over ATR.
- [ ] Run (expect FAIL), implement `stop_structural`, `stop_five_minute_floored`, run again (expect PASS)
- [ ] Commit: `feat(playbook-rules): structural-v1 and five-minute-floored-v1 stops`

## Task 5: Exit rules and the record's two hand-recomputed trades
Spec: § 1 Exits. Advances done_when[3].
- [ ] Write failing tests: t1-or-loss-v1 (stop first on a bar crossing both, else T1, else the close), ratchet-v1 (stop to the fill at T1, to T(k-1) at Tk, exit on a touch of the current stop or a gap open beyond it), hold-v1; every result carries exit_bar, exit_price, exit_reason, max_rung, mfe and R; SPY 2026-10-05 CALL and IWM 2026-10-16 PUT, bars and map values in the test, equal the record's R to 0.001.
- [ ] Run (expect FAIL), implement `exit_t1_or_loss`, `exit_ratchet`, `exit_hold` over a shared bar walk, run again (expect PASS)
- [ ] Commit: `feat(playbook-rules): t1-or-loss-v1, ratchet-v1 and hold-v1 exits`

## Task 6: Touch source
Spec: § 1 Touch source. Advances done_when[4].
- [ ] Write failing `test_touch_source`: by AST no function in `lib/playbook_rules.py` subscripts or attributes `high` or `low`; `trades.touch_columns` fills from the stored high and low under `raw` and from `lib.bar_prints.touch_extremes` under `touch-extremes`; with no flags the two ledgers are identical; the ledger records the source and the flagged count on every row.
- [ ] Run (expect FAIL), implement `touch_columns` in `scripts/analysis/level_study/trades.py`, run again (expect PASS)
- [ ] Commit: `feat(level-study): touch source for the study's bars`

## Task 7: Import-only
Spec: § Non-goals, § 1. Advances done_when[5].
- [ ] Write a test that no module under `gcp/` or `scripts/replay_signal_monitor.py` imports `lib.playbook_rules`, and that `tests/gcp/test_premarket_playbook_resolver.py` is byte-identical to `origin/main`.
- [ ] Run (expect PASS: nothing imports it), commit with Task 8.

## Task 8: The study command `trades`
Spec: § 2. Advances done_when[6].
- [ ] Write failing `tests/scripts/test_level_study_trades.py::test_writes_one_row_per_side` over the IWM 2026-11-17 fixture: two rows, the column set of done_when[6], the PUT's skip reason, the manifest's rule versions and input hashes.
- [ ] Run (expect FAIL), implement the maps reader, the bars reader (09:30 ET to `session_close`), the per-side run and the writer, run again (expect PASS)
- [ ] Commit: `feat(level-study): trades command over the maps ledger and stored bars`

## Task 9: `aggregate`
Spec: § 2. Advances done_when[6].
- [ ] Write failing test: reach rates overall and by ticker-year, mean R per exit rule by period with standard errors, the two distance-bucket tables whose counts sum to the entered rows and name their denominator.
- [ ] Run (expect FAIL), implement `scripts/analysis/level_study/aggregate.py`, run again (expect PASS)
- [ ] Commit: `feat(level-study): aggregate command for the record's tables`

## Task 10: Reconciliation with the record
Spec: § 3. Advances done_when[7].
- [ ] Write `test_reconciles_with_record`: run the command over `LEVEL_STUDY_MAPS` and `LEVEL_STUDY_BARS` with `--touch raw`, match on (symbol, day, side), list every difference with both values, classify each by cause (`isolated_prints`, the scratch clip reproduced in the test, or none), print the count and assert at most 40 rows, every one on a flagged session.
- [ ] Run with the inputs; record the list and the count.
- [ ] Commit: `test(level-study): reconcile the ledger with the record row for row`

## Task 11: The full run
Spec: § 4 Capacity, done_when[8].
- [ ] Run the command over the three tickers 2017-2026 with `--touch raw`; record wall-clock, entered rows and T1 reach against 4,128 and 36.1%, mean ratchet R by period against +0.025, +0.096, +0.118, and the reconciled differences with their flagged bars, for the PR body.

## Task 12: close
Spec: § Done when. Closes done_when[9].
- [ ] `make test`; `git diff origin/main --stat` shows none of the untouched files
- [ ] Update the 02-FEATURE-CATALOG FEAT-STRAT-001 record (Status, Last reviewed)
- [ ] Add this PR to 12-PR-ISSUE-TRACEABILITY
- [ ] Add one row to docs/EXPERIMENT_REGISTRY.md for the study command with its rule versions
- [ ] `python3 scripts/maintenance/docs_audit.py` reports nothing new over origin/main
- [ ] `python3 scripts/gate/spec_gate.py --pr origin/main`
