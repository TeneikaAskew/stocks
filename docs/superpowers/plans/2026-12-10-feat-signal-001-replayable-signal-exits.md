---
feat_id: FEAT-SIGNAL-001
spec: docs/superpowers/specs/2026-12-02-feat-signal-001-replayable-signal-exits.md
branch: feature/feat-signal-001-replayable-exits
pr: null
status: ready
---

# Replayable signal exits implementation plan

> For agentic workers: use superpowers:subagent-driven-development or superpowers:executing-plans.
> Every task cites a spec section and the done_when item it advances. Items are
> numbered 1 to 12 in the spec's `done_when` order.

**Goal:** A replay of the signal monitor yields each fire's real entry terms and its exit, decided by the monitor's own exit check, with one exit policy shared by the monitor, the EOD resolver and the replay.

**Architecture:** `lib/signal_exits.py` holds the policy as three pure functions (`exit_reason`, `exit_return_pct`, `eod_close`). `SignalMonitor._check_exits` and `EODResolver._detect_exit` call it; neither compares a price, a time or an RSI against a term itself. The replay registers each captured fire's position through the monitor's own `_open_position` with the terms of `_exit_terms`, replaces only the two outward calls of an exit, closes what is left open at a session's end through `eod_close`, and reads the exit-config overrides as of each session's Eastern date (`exit_config_overrides.set_as_of`).

**Tech stack:** Python, pandas, pytest, the AST for the single-source tests.

**Spec:** docs/superpowers/specs/2026-12-02-feat-signal-001-replayable-signal-exits.md.

**Source of the code:** a spike built this spec on `spike/feat-signal-001-replayable-exits` (12 commits on main `92aebe352`; its note is `docs/superpowers/spikes/2026-12-10-replayable-signal-exits.md` on the level study experiments branch). Three ranges of its commits are red on their own, so this branch is cut from the spike head's content, re-committed as the tasks below, each commit green for the tests it touches. Nothing is cherry-picked. The inventory blocks are rendered on this branch, not copied.

## Global constraints

- Returns are price only: no cost, fee, slippage or commission in any number (owner instruction).
- No change to what the live monitor fires, when it exits, what it posts or what it writes; `run_loop` is untouched (spec Non-goals). With `replay_clock_ts` unset, `_now()` is `datetime.now()`, the read `_check_exits` makes on main.
- The diff of `gcp/signal_monitor.py` is limited to `_check_exits`, `_persist_signal_alert`, `fire_alert`, the two new methods and imports (item 11). The `reset_session_state` docstring, which still says a replay never appends to `active_positions`, is outside that limit and stays as it is; the PR body names it.
- Not in the diff (item 11): `gcp/schema.sql`, `gcp/deploy.sh`, `lib/config.py`, `lib/bar_prints.py`, `lib/strat_levels.py`, `gcp/premarket_playbook_resolver.py`, every file under `gcp/fetchers/`.
- CLAUDE.md 3.7: a missing RSI is `None`, never 0; a fire with no exit keeps `None` in its four exit fields and says why in `exit_unresolved`; a persisted replay row writes NULL for a value the fire does not carry, never a placeholder.
- CLAUDE.md 3.6: the replay runs the monitor's own `_check_exits`; no second exit walk exists once `simulate_exit` is deleted.
- No gate file is edited (`scripts/gate/`, `.githooks/pre-commit`, the gate workflows, their suites). `python3 scripts/gate/spec_gate.py --commit` runs before every commit.
- The CSV fixtures under `tests/fixtures/signal_exits/` are added with `git add -f` (`*.csv` is ignored).

## The spike's choices, reviewed against the spec

Kept, because the spec permits each: (1) `eod_close` returns `(close_utc, float(last_close))` and None for a last bar at or after the close, which is "no bar before the close"; (2) `exit_reason` reads the mode fields as the monitor does on main, the reference where the two copies differ, and reads a non-numeric RSI as missing, as `SignalMonitor._bar_float` does; (3) the monitor keeps its static `_exit_return_pct` (item 11's diff limit) and the resolver's delegates; (5) `set_as_of` refuses anything but a date or None, and `as_of()` reads it; (6) the `AUDIT-2026-05-13` marker beside the resolver's `time_stop_minutes or 30`; (7) and (8) the ratchet edits and inventory renders the spec's last section names; (9) a replayed position's `alert_ts` is the bar's start in naive UTC, tied to its fire by identity; (10) installing the fire capture installs the exit capture; (12) the as-of date and the replay clock are cleared in a `finally`; (13) the ceiling guard raises `SystemExit` before a bar is loaded; (14) NULL for an entry term a hand-built fire lacks; (15) `daily_pnl` moves on replayed exits, which is the live behaviour; (17) no cherry-pick.

Kept, where the spec's text is silent or pulls two ways, and named in the PR body for the owner:

- (4) With no as-of date set, the newest row is read whatever its date and aged against `market_today()`, exactly as on main. Design 5 says the unset as-of date "is `market_today()`"; applied literally that would drop a row dated after today from the live path, which the first Non-goal forbids. Item 5 asks that `set_as_of(None)` restores today's behaviour, and a test pins the one case where the two readings differ.
- (11) A position fired at or after a half day's close and still open when the bars end gets no exit and `exit_unresolved='fired_after_session_close'`. Item 6 names `bars_stop_early` for the case where `eod_close` returns None. Here the rule is not the reason: the only bars that can price a close are before the fire, the case the resolver refuses on main too. The label says what happened.

Not corrected: (16) the stale `reset_session_state` docstring, by item 11's limit on that file's diff.

Changed, test first: the spike raised a plain `LookupError` for an exit no captured fire holds, and `replay_ticker`'s existing log-and-continue around `evaluate_ticker` caught it: run on the spike's code, the replay logged it on 20 bars and returned normally with the position still held. The adapter now raises `ExitWithoutFire`, and `replay_ticker` lets that one exception through (`test_an_exit_no_captured_fire_holds_stops_the_replay`). Added as pins, with no code change: `test_exits_are_stamped_in_the_frame_of_the_bars`, `test_persist_writes_null_for_what_a_fire_does_not_carry` and `test_a_null_knob_in_the_row_in_force_is_the_default_whatever_other_rows_hold`; and two `AUDIT-2026-05-13` markers on expressions that are main's and stay as they are: the entry price `_persist_signal_alert` hands `_open_position`, and `replay_ticker`'s log-and-continue, which still counts a bar whose evaluation raised as evaluated.

## Review focus

Inputs the spec implies and does not spell out, each pinned by a test in the task that owns the code:

1. A fire at or after a half day's 13:00 close, still open when the bars end: no exit and no `eod_close` stamped before the fire (Task 7, the half-day session).
2. An override row dated after the replayed session, or after today with no as-of date set: the session reads the row in force on its own date; unset reads as on main (Task 5).
3. An exit for a position no captured fire holds: `ExitWithoutFire` (a `LookupError`) that stops the replay, never a dropped exit (Task 7).
4. Bars stamped naive UTC instead of tz-aware UTC: `exit_ts` comes back in the fire stamp's own frame (Task 7).
5. A hand-built `FireRecord` with no entry terms reaching `--persist`: NULL in each column, no placeholder (Task 7).

## Task 1: the shared policy, `lib/signal_exits.py`
Spec: § Design 1. Advances done_when[1].
- [x] Add `tests/lib/test_signal_exits.py` (precedence target, time stop, RSI; missing RSI as None, NaN, NA; a real 0.0 exits a PUT; fixed horizon whatever the price and RSI; `exit_return_pct` equal to `SignalMonitor._exit_return_pct`; `eod_close` reach of five minutes; the module reads no clock, database, high or low)
- [x] Run: `pytest tests/lib/test_signal_exits.py` (expect FAIL: no module)
- [x] Add `lib/signal_exits.py`: `exit_reason(direction, price, rsi, elapsed_min, target_price, time_stop_minutes, exit_cfg) -> Optional[str]`, `exit_return_pct(direction, entry_price, exit_price)`, `eod_close(last_bar_ts, last_close, close_utc) -> Optional[tuple]`, `EOD_CLOSE_REACH = timedelta(minutes=5)`
- [x] Re-render the inventory block of `docs/product/infrastructure/05-a-ARCHITECTURE.md` with `scripts/maintenance/doc_inventory.py` (the new module)
- [x] Run again, with the inventory tests (expect PASS)
- [x] Commit: `feat(signal): add lib.signal_exits, the one exit policy`

## Task 2: stop pinning the three files this spec changes
Spec: § Found while building the spike, first bullet. Advances done_when[11].
- [x] In `tests/gcp/test_playbook_rules.py::test_rules_module_is_import_only`, drop exactly `gcp/signal_monitor.py`, `gcp/signal_monitor_eod_resolver.py` and `scripts/replay_signal_monitor.py` from the `git diff --quiet origin/main` list; the rest of the test stays
- [x] Run: `pytest tests/gcp/test_playbook_rules.py` (expect PASS)
- [x] Commit: `test(playbook-rules): stop pinning the three files replayable exits change`

## Task 3: the monitor decides through the policy and its own clock
Spec: § Design 2; § Found while building the spike, bullets 2 and 3. Advances done_when[2], [11].
- [x] Add the new tests to `tests/gcp/test_signal_monitor_exit_watcher.py`; no existing line changes
- [x] Run: `pytest tests/gcp/test_signal_monitor_exit_watcher.py` (expect FAIL: no `_open_position`, no `_exit_terms`, wall clock in `_check_exits`)
- [x] In `gcp/signal_monitor.py`: `_check_exits` calls `signal_exits.exit_reason` and reads `self._now()`; `_open_position(ticker, alert_ts, direction, entry_price, target_price, time_stop_minutes, score, strength, size) -> dict` holds the append, called from `_persist_signal_alert` at the same point with the same values; `_exit_terms(ticker, direction, price) -> (target_price, time_stop_minutes)` holds what `fire_alert` computes inline, and `fire_alert` calls it
- [x] Drop `SignalMonitor._check_exits::datetime.now()` from `tests/fixtures/timezone_boundary_baseline.json`, and from STAYS in `tests/meta/test_market_date_stage_one.py` (count 31 to 30)
- [x] Run again, with `tests/gcp/test_signal_monitor.py`, `tests/meta/` and `tests/gcp/test_playbook_rules.py` (expect PASS)
- [x] Check the diff by AST: only `_check_exits`, `_persist_signal_alert`, `fire_alert`, the two new methods and the import differ from origin/main; `run_loop` is byte-identical
- [x] Commit: `feat(signal): decide monitor exits through the shared policy and clock`

## Task 4: the EOD resolver decides through the policy
Spec: § Design 3. Advances done_when[3].
- [x] Add the new tests to `tests/gcp/test_signal_monitor_eod_resolver.py`; no existing assertion changes
- [x] Run (expect FAIL: a stored RSI of 0.0 does not exit a PUT; the fire bar of an on-the-minute alert is walked)
- [x] In `gcp/signal_monitor_eod_resolver.py`: `_detect_exit` returns `signal_exits.exit_reason(...)` with None for a missing RSI; `resolve_one` walks `session.index > alert_ts.floor('min')`; `_eod_close_resolution` builds its result from `signal_exits.eod_close`; `_exit_return_pct` delegates
- [x] Run again (expect PASS)
- [x] Commit: `feat(signal): resolve EOD exits through the shared policy`

## Task 5: overrides as of a date
Spec: § Design 5. Advances done_when[5].
- [x] Add `tests/lib/test_exit_config_overrides_as_of.py` (the 2026-05-08 rows read as of 2026-10-15 and 2026-11-10; every getter; one query a ticker a process; `OverridesUnavailable` on a failed read; nothing on the live path calls `set_as_of`; Review focus 2)
- [x] Run (expect FAIL: no `set_as_of`)
- [x] In `lib/strategies/exit_config_overrides.py`: `set_as_of(day: Optional[date]) -> None`, `as_of() -> Optional[date]`; one read of a ticker's rows a process; the row in force is the latest at or before the as-of date, aged against it
- [x] Run again, with the existing overrides tests (expect PASS)
- [x] Commit: `feat(signal): read exit-config overrides as of a date`

## Task 6: the stored sessions
Spec: § done_when item 6 (fixtures). Advances done_when[6].
- [x] Add `tests/fixtures/signal_exits/{SPY,QQQ,IWM}_2026-12-01.csv` and `sources.json` (`git add -f` for the CSVs)
- [x] Check each file's sha256 and row counts against `sources.json`
- [x] Commit: `test(signal): store the 2026-12-01 sessions the replay exits run on`

## Task 7: the replay registers positions and records exits
Spec: § Design 4; § Decisions 4; § Found while building the spike, bullet 4. Advances done_when[6], [7], [8], [9], and the removals of [4].
- [x] Add `tests/scripts/test_replay_exits.py`; in `tests/scripts/test_replay_persist_mode.py` remove the four `simulate_exit` tests, replace `test_persist_fire_strength_label_thresholds` with the production-label test, add the `--persist` entry-terms-and-exit test and the no-statement-without-`--persist` test; add the tests of Review focus 1, 3, 4 and 5
- [x] Run (expect FAIL: no exits on a fire record)
- [x] In `scripts/replay_signal_monitor.py`: the fire record gains `price_at_signal`, `target_price`, `time_stop_minutes`, `position_size`, `strength`, `exit_ts`, `exit_reason`, `exit_price`, `exit_return_pct`, `exit_unresolved`; the capturing stub calls `_exit_terms` and `_open_position`; `capture_exits` replaces `_fire_exit_alert` and `_persist_exit`; `_close_session_positions` runs after `finalize_session` and before `reset_session_state`; `set_as_of` per session, cleared in a `finally`; `refuse_if_ticker_order_can_matter` before any bar load; `--persist` writes the entry terms and the exit columns; `simulate_exit` is deleted
- [x] In `tests/meta/test_bar_touch_single_source.py` drop `OUT_OF_SCOPE`, `SIMULATE_EXIT_SHA256` and `test_the_replay_exit_simulation_is_named_out_of_scope_and_unchanged`; its other tests keep every assertion
- [x] Re-render the inventory block of `docs/product/infrastructure/05-c-DATA_DEPENDENCIES.md` (the read that leaves with `simulate_exit`)
- [x] Run again, with `tests/scripts/test_replay_signal_monitor.py`, `tests/gcp/test_replay_misprints.py` and `tests/meta/` (expect PASS)
- [x] Commit: `feat(signal): give a replay the monitor's own exits`

## Task 8: the exit policy has one source, by AST
Spec: § done_when item 4. Advances done_when[4].
- [x] Add `tests/meta/test_signal_exit_single_source.py` (`_check_exits` and `_detect_exit` compare nothing against a term and call `exit_reason`; `_check_exits` and `_open_position` call no `datetime.now`; the replay defines no `simulate_exit`; the detectors refuse a spelled-out policy)
- [x] Run it against origin/main's sources before Task 3 (expect FAIL), and here: `pytest tests/meta/test_signal_exit_single_source.py tests/meta/test_bar_touch_single_source.py` (expect PASS)
- [x] Commit: `test(meta): hold the exit policy to its one source`

## Task 9: the PR body's results
Spec: § done_when item 10; § Design 7. Advances done_when[10].
- [x] From this head, run `scripts.replay_signal_monitor.replay_ticker` over the three stored sessions through the test module's stored-session helper and write the table of every fire (entry, target, time stop, exit minute, exit reason, return percent)
- [x] Time the hermetic replay of one stored session a ticker on this head and on origin/main
- [x] State what was not run: the fires beside the 15 live `signal_alerts` rows of 2026-12-01 (needs the read-only query and its run id) and the replay through the deployed path (needs the merge and the owner's deploy)

## Task 10: make test and the diff limits
Spec: § done_when item 11. Advances done_when[11].
- [ ] `make test` passes with nothing deselected
- [ ] `git diff --stat origin/main` shows none of the files the item excludes

## Task 11: close
Spec: § Done when, item 12; § Design 6. Closes done_when[12].
- [x] Update the 02-FEATURE-CATALOG FEAT-SIGNAL-001 record (Status, Last reviewed)
- [x] Update the 03-SITE-TRACEABILITY implementation-source note for (FEAT-SIGNAL-001, SIGNALS-04) with the source identity, then produce and verify `docs/review-evidence/site-source-snapshot.json`
- [ ] Add this PR to 12-PR-ISSUE-TRACEABILITY and set this plan's `pr` (both need the PR number)
- [ ] Docs audit reports nothing new over origin/main (`python3 scripts/maintenance/docs_audit.py`)
- [ ] `python3 scripts/gate/spec_gate.py --pr origin/main`
