---
feat_id: FEAT-SIGNAL-001
req_ids: [REQ-SIGNAL-001, REQ-REL-001, REQ-REPLAY-001, REQ-REPLAY-002, REQ-CAP-001]
issues: [873, 899]
site_source_notes: [SIGNALS-04]
canvases: []
done_when:
  - "tests/lib/test_signal_exits.py passes for the new module lib/signal_exits.py: exit_reason(direction, price, rsi, elapsed_min, target_price, time_stop_minutes, exit_cfg) returns, for a direction in 'target_stop' mode, 'target_hit' when a CALL's price is at or above its target or a PUT's at or below, else 'time_stop' when elapsed_min is at or past time_stop_minutes, else 'rsi_extreme' when the RSI is at or above call_rsi_exit for a CALL or at or below put_rsi_exit for a PUT, else None, in that order of precedence; a missing RSI (None or NaN) never exits and is never read as 0, and a real RSI of 0.0 exits a PUT; in 'fixed_horizon' mode it returns 'fixed_horizon' when elapsed_min is at or past that direction's horizon and None otherwise, whatever the price and RSI; exit_return_pct(direction, entry_price, exit_price) returns the signed percent as SignalMonitor._exit_return_pct does on main; eod_close(last_bar_ts, last_close, close_utc) returns the session close as the exit time and last_close as the price, and None when there is no bar before the close or the last one is more than five minutes before it"
  - "tests/gcp/test_signal_monitor_exit_watcher.py passes with no existing assertion changed (a test's monitor setup may set replay_clock_ts to None) and gains tests proving: SignalMonitor._check_exits takes its decision from lib.signal_exits.exit_reason and its clock from self._now(), so with replay_clock_ts set the elapsed minutes are bar time and with it unset the wall clock as on main; the position record is appended by one method, SignalMonitor._open_position, called from _persist_signal_alert at the point the append sits on main with the same keys and values; the target and the time stop of a fire come from one method, SignalMonitor._exit_terms(ticker, direction, price), which fire_alert calls and which returns what fire_alert computes on main"
  - "tests/gcp/test_signal_monitor_eod_resolver.py passes with no existing assertion changed except the two this item names, each with a new test: EODResolver._detect_exit returns lib.signal_exits.exit_reason's answer, so a stored RSI of exactly 0.0 now exits a PUT as it does in the live monitor and a missing RSI exits nothing; and resolve_one walks the bars after the alert's own minute (bar ts greater than alert_ts floored to the minute), which is the same set of bars as on main for every alert whose alert_ts is not on a whole minute and leaves out the fire bar itself for a replay row stamped on the minute; the eod_close rule is lib.signal_exits.eod_close and gives the values it gives on main"
  - "tests/meta/test_signal_exit_single_source.py passes: by AST, _check_exits in gcp/signal_monitor.py and _detect_exit in gcp/signal_monitor_eod_resolver.py compare nothing against a target, a time stop, a horizon or an RSI threshold themselves and each calls lib.signal_exits.exit_reason; _check_exits and _open_position call no datetime.now; scripts/replay_signal_monitor.py defines no simulate_exit; tests/meta/test_bar_touch_single_source.py drops OUT_OF_SCOPE, SIMULATE_EXIT_SHA256 and the one test that reads them (test_the_replay_exit_simulation_is_named_out_of_scope_and_unchanged) in the same PR, because the function they exempt is gone, and its other tests pass with no assertion changed; and the four simulate_exit tests in tests/scripts/test_replay_persist_mode.py are removed with the function"
  - "tests/lib/test_exit_config_overrides_as_of.py passes: lib.strategies.exit_config_overrides.set_as_of(day) makes every getter of that module answer from the row with the latest calibration_date at or before day, aged against day instead of today, and set_as_of(None) restores today's behaviour; with rows dated 2026-05-08 only, the SPY call target read as of 2026-10-15 is the row's 0.00184 with a 25 minute time stop and read as of 2026-11-10 it is the default 0.0030 with 30 minutes, the values live signal_alerts rows of those dates carry; the module reads each ticker's rows once a process (one query a ticker, the recording engine in the test counts them) and a failed read raises OverridesUnavailable as on main; nothing on the live path calls set_as_of"
  - "tests/scripts/test_replay_exits.py passes, hermetic (no network, no database; requests.post and the engine are recording stubs that fail the test when called): scripts.replay_signal_monitor.replay_ticker over stored-bar fixture sessions in tests/fixtures/signal_exits/ (the 1-minute bars of SPY, QQQ and IWM for 2026-12-01 from 04:00 to 20:00 ET, with a sources.json naming the read) and over synthetic sessions written in the test yields, for every captured fire, price_at_signal, target_price and time_stop_minutes equal to SignalMonitor._exit_terms at the fire bar and the production position size and strength, and an exit (exit_ts, exit_reason, exit_price, exit_return_pct) decided by the unmodified SignalMonitor._check_exits on a later bar with the clock at that bar's start; a position still open after the session's last evaluated bar is closed by lib.signal_exits.eod_close as 'eod_close', or left with no exit and exit_unresolved 'bars_stop_early' when that rule returns None; across the sessions at least one target_hit, one time_stop, one rsi_extreme and one eod_close are asserted by name; the captured fires (ticker, minute, direction, scores) are identical to those of the same replay with _open_position replaced by a no-op, which is main's behaviour; and the replay sets the overrides as-of date to each session's Eastern date and clears it when it ends, including when it raises"
  - "tests/scripts/test_replay_exits.py::test_replay_exits_equal_the_eod_resolver passes: for every fire of item 6's sessions, the replay's exit equals EODResolver.resolve_one called with the fire's row (ticker, alert_ts, alert_date, direction, price_at_signal, target_price, time_stop_minutes) and the same session's bars shaped as _load_day shapes them, in reason, exit_ts, exit_price and exit_return_pct, with zero differences on a full session; on a half-day session written in the test the differences are exactly the fires and exits after the 13:00 ET close, which the live monitor still evaluates (issue 2166) and the resolver does not, each reported under the cause after_half_day_close and none under any other cause"
  - "tests/scripts/test_replay_persist_mode.py passes with its remaining assertions unchanged except one test this item names (a test's hand-built FireRecord may be given the new entry-term fields): test_persist_fire_strength_label_thresholds, which asserts the 'replay-weak', 'replay-medium' and 'replay-strong' labels, is replaced by a test that the stored strength_label is the fire's own production label for scores on each side of the production thresholds; and the file gains a test: with --persist a replay row is inserted with the fire's price_at_signal, target_price, time_stop_minutes, position_size and strength_label as production computes them (no 0.5 percent placeholder target, no expected_hold_min standing in for the time stop, no 'replay-strong' label, no size of 1.0), and with exit_ts, exit_reason, exit_price, exit_return_pct and is_open set from the replay's exit, is_open TRUE and the exit columns NULL when the exit is unresolved; without --persist no statement reaches the engine"
  - "tests/scripts/test_replay_exits.py::test_replay_refuses_a_watchlist_the_portfolio_ceiling_can_bind passes: scripts.replay_signal_monitor.main exits non-zero before loading a bar, naming the three numbers, when len(tickers) times risk.max_daily_trades times SignalMonitor.max_position_size() exceeds risk.emergency_max_portfolio_gross, because a replay that runs one ticker after another cannot reproduce a bound that looks across tickers; for SPY, QQQ and IWM at the shipped configuration (3 times 5 times 1.00 against 15.0) it runs"
  - "The PR body gives, from the code that merges: the hermetic replay of item 6's three stored sessions as a table of every fire with its entry price, target, time stop, exit minute, exit reason and return percent; the same fires' minutes beside the 15 live signal_alerts rows of 2026-12-01 (read-only query, run id named), counted as same minute and direction, live only and replay only, with the sentence that the live monitor decides on the forming bar at poll time and the replay on the stored final bar; and the measured seconds of the replay of one session a ticker before and after the change"
  - "make test passes on the PR head with gcp/schema.sql, gcp/deploy.sh, lib/config.py, lib/bar_prints.py, lib/strat_levels.py, gcp/premarket_playbook_resolver.py and every file under gcp/fetchers/ not in the PR's diff; the diff of gcp/signal_monitor.py is limited to _check_exits, _persist_signal_alert, fire_alert, the two new methods and imports, and run_loop is unchanged"
  - "02-FEATURE-CATALOG FEAT-SIGNAL-001 record shows Status and Last reviewed for this PR, 12-PR-ISSUE-TRACEABILITY lists it, 03-SITE-TRACEABILITY's implementation-source note for (FEAT-SIGNAL-001, SIGNALS-04) carries the source identity with docs/review-evidence/site-source-snapshot.json verified, the branch run of python3 scripts/maintenance/docs_audit.py reports nothing that origin/main does not, and python3 scripts/gate/spec_gate.py --pr origin/main passes"
status: approved
supersedes: null
---

# Replayable signal exits: one exit policy for the monitor, the EOD resolver and the replay

Item 1b of the level study delivery program (`docs/plans/2026-11-30-level-study-delivery-program.md`). It opens now that item 1a is on main (#2178). Every claim below was read on `origin/main` 92aebe35 or measured on 2026-12-02; what was not checked says so.

## Problem

A replay of the signal monitor produces entries and nothing else.

1. **No exits.** `scripts/replay_signal_monitor.py` replaces `SignalMonitor.fire_alert` with a capturing stub (`make_capturing_fire_alert`, `:642`). The live monitor appends its open position inside `_persist_signal_alert` (`gcp/signal_monitor.py:2043`), which the stub never reaches, so `active_positions` stays empty and `_check_exits` (`:2308`) returns at its first line on every replayed bar. `simulate_exit` (`scripts/replay_signal_monitor.py:516`) is a separate exit walk that reads bar highs and lows against a target; nothing but its own four tests calls it.
2. **The exit clock is the wall clock.** `_check_exits` measures a position's age from `datetime.now()`, not from the monitor's `_now()`, which is what follows the replay clock (issue #873). With positions registered and nothing else changed, every replayed position would age by the seconds the replay takes to run.
3. **The exit policy is written twice.** `_check_exits` and `EODResolver._detect_exit` (`gcp/signal_monitor_eod_resolver.py:303`) each spell out the target, time stop, RSI and fixed-horizon rules, kept alike by a comment. They already differ: the monitor skips the RSI exit when the bar has no RSI and exits a PUT on a real RSI of 0.0; the resolver reads a missing RSI as 0 and then refuses any PUT exit at 0. The resolver also starts its walk at the first bar at or after `alert_ts`, which for a replay row stamped on the minute is the fire bar itself, a bar the monitor never checks an exit on.
4. **Exit terms are read as of today.** `lib/strategies/exit_config_overrides._latest_overrides` takes the newest row and ages it against `market_today()`. The only rows for SPY, QQQ and IWM are dated 2026-05-08 (read-only, db-query-sqhr4), and they went past the 180-day limit after 2026-11-04. Live rows show the change: SPY CALL alerts carry a 0.184% target and a 25 minute stop through 2026-11-02 and 0.30% and 30 minutes from 2026-11-09; PUTs go from 0.202% and 25 minutes to 0.38% and 35. A replay of 2026-10-15 run today would give that day's fires November's terms.
5. **Persisted replay rows carry placeholders.** `persist_fire_to_signal_alerts` writes `expected_hold_min or 60` as the time stop, a size of 1.0, a `replay-strong` style label, and no entry price, target or exit (issue #899).

**What live looks like (read-only, db-query-96pbs).** October 2026, the three tickers: 258 live alerts, every one closed. The monitor closed 252 itself (204 `time_stop`, 48 `target_hit`) and the nightly EOD resolver closed 6 as `eod_close`. No `rsi_extreme` and no `fixed_horizon` exit occurred.

**How close a replay's fires are to live's (measured, executions signal-monitor-hh2rb and signal-monitor-vpxn7 of the deployed job, hermetic, nothing written).**

- 2026-12-01, the same code and the same exit terms as live: the replay fires 15 times and live fired 15 times, 5 a ticker in both, because both hit the daily cap. 7 of the 15 share a minute and a direction (SPY 3, QQQ 2, IWM 2). The live monitor polls about every 61 seconds and decides on the bar that is still forming; the table keeps only the final bar. The stored bars cannot reproduce what a poll saw (the override lifecycle spec's capture check of 2026-11-04 found no stored poll snapshots).
- 2026-10-15, replayed with today's code and today's settings: 15 PUT fires between 09:38 and 09:43 ET, 5 a ticker. Live that day: 5 SPY PUTs between 09:40 and 09:44 ET, then 5 QQQ CALLs and 2 IWM CALLs later, and no QQQ or IWM PUT. Gates and settings have changed since October, so today's replay of an October session is not October's monitor.

So the program plan's proof for this item, "replay of 2026-10 diffed against `signal_alerts`, zero mismatches", cannot be met by any replay of final bars, and this spec does not claim it. It is restated in Decisions.

## Non-goals

- No change to what the live monitor fires, when it exits, what it posts or what it writes. `run_loop` is untouched.
- No change to the exit rules or their numbers, and no stop (issue #815 stands as it is).
- No fix for the live monitor evaluating after a half day's 13:00 close (issue #2166). The replay mirrors live there and the comparison names it.
- No capture of what each live poll saw. That is the only route to an exact live comparison and it is separate work on the live path.
- No replay store. Signal-monitor replay into the FEAT-REPLAY-001 store is that capability's later spec; `--persist` stays the only write, into `signal_alerts` with `run_kind='replay'`, run only on the owner's word.
- No time-ordered replay across tickers (see Design 4 for the guard that stands in for it).
- No schema change, no `gcp/deploy.sh` change, no new job, no change to `lib/backtest.py`'s own `simulate_exit`.
- The remaining fields issue #899 lists for a persisted replay row (catalyst, brief and gate columns) are not added here.

## Decisions for the owner

Each takes the first option unless the owner says otherwise.

1. **What "parity" means for this item.** (a) Required, zero differences: on identical stored bars, the replay's exit for a fire equals the EOD resolver's exit for that same fire. Both now run one function, and the test holds it. (b) Reported, not gated: how replayed fires line up with live alerts, with the 2026-12-01 baseline of 7 in 15 stated wherever a replay result is quoted. The alternative, a tolerance (same direction within one or two minutes counts as a match), hides the difference it is meant to measure and is not taken.
2. **No R for a signal.** The program plan says the replay records "R against the original risk". A signal alert has a target and a time stop and no stop, so it has no risk to divide by. The replay records what production records: exit price and return percent. Experiment E-A, which compares the monitor with the confirmed-close entry, chooses its common unit in its own spec.
3. **Exit terms as of the replayed session.** The replay reads the override row in force on the session's date. The alternative, today's terms on every replayed day, is what the code does now and misdates every session before 2026-11-05.
4. **`simulate_exit` is deleted**, with its tests and its pin in `tests/meta/test_bar_touch_single_source.py`, since the monitor's own exit check replaces it.

## Approaches considered

- **Call `simulate_exit` from the replay.** Smallest change. It enters at the next bar's open and exits on a high or low touch; the live monitor enters at the fire bar's close and exits on a close. It would add a third exit policy.
- **Resolve replayed fires with the EOD resolver after the replay.** One policy, but none of the monitor's state would move during the replay: no open positions, no running P&L, no exposure counts on later fires, so the replay would still differ from live in ways nobody could see.
- **Register positions in the replay and let the monitor's own `_check_exits` run, with one policy function shared with the resolver (chosen).** The replay exercises the code that runs live, and the resolver cannot drift from it.

## Design

### 1. One policy: `lib/signal_exits.py`

A new module, because three callers in three places need the same pure functions and none of them is a natural home for the other two: `gcp/signal_monitor.py`, `gcp/signal_monitor_eod_resolver.py` and `scripts/replay_signal_monitor.py`.

- `exit_reason(direction, price, rsi, elapsed_min, target_price, time_stop_minutes, exit_cfg) -> Optional[str]`. The monitor's rules as they stand on main, which are the reference wherever the two copies differ: target, then time stop, then RSI extreme in `target_stop` mode; the horizon alone in `fixed_horizon` mode. `rsi` is `None` when the bar has none; `None` and NaN never exit.
- `exit_return_pct(direction, entry_price, exit_price)`. The one-line percent both callers define today.
- `eod_close(last_bar_ts, last_close, close_utc)`. The resolver's fallback as it stands: exit at the session close, priced at the last bar before it, or `None` when the bars stop more than five minutes early.

It reads no clock, no database and no bar high or low.

### 2. The monitor

- `_check_exits` calls `exit_reason` and takes the time from `self._now()`. Live, `_now()` returns `datetime.now()`, so nothing changes; in replay it returns the bar's start.
- `_open_position(...)` holds the dictionary append that sits at the end of `_persist_signal_alert` today. `_persist_signal_alert` calls it at the same point with the same values.
- `_exit_terms(ticker, direction, price)` returns the target price and the time stop that `fire_alert` computes inline today from the override getters. `fire_alert` calls it.

### 3. The EOD resolver

`_detect_exit` returns `exit_reason(...)`, passing `None` for a missing RSI. `resolve_one` walks the bars after the alert's own minute. `_eod_close_resolution` builds its result from `eod_close`. For live rows, whose `alert_ts` carries seconds, the walk covers the bars it covers today; the two behaviour changes are the ones Problem 3 names, each pinned by a test.

### 4. The replay

- The capturing stub keeps every gate it mirrors today. After it records a fire it asks the monitor for `_exit_terms` at the fire bar's price and calls `_open_position` with the bar's time as `alert_ts`, so the position is the record production would hold. The fire record gains `price_at_signal`, `target_price`, `time_stop_minutes`, `position_size`, `strength`, `exit_ts`, `exit_reason`, `exit_price`, `exit_return_pct` and `exit_unresolved`.
- `evaluate_ticker` already calls `_check_exits` first on every bar. The replay replaces only the two outward calls an exit makes, `_fire_exit_alert` (Discord) and `_persist_exit` (the database), with one adapter that writes the exit onto the fire that opened the position. The decision, the P&L counter and the position list are the monitor's own code.
- End of session, at each rollover and after the last bar, after `finalize_session` and before `reset_session_state` clears the positions: every position still open is closed through `eod_close` on the session's last evaluated bar, as the nightly resolver would close it.
- At the start of each session the replay calls `exit_config_overrides.set_as_of(session date)` and clears it in a `finally`.
- **Order across tickers.** The replay runs one ticker's bars, then the next. With positions registered, the only state that looks across tickers is the portfolio ceiling in `_emergency_ceiling_block` (`emergency_max_portfolio_gross`, 15.0). Three tickers at five fires a day and a size of at most 1.00 cannot exceed it, so ticker-by-ticker order gives the same fires as time order. The replay refuses to start when that arithmetic no longer holds, instead of replaying a bound it cannot reproduce.
- `--persist` writes the real entry terms and the exit columns in the row it already inserts.
- `simulate_exit` is removed.

### 5. Overrides as of a date

`exit_config_overrides` gains `set_as_of(day)`. The module reads each ticker's rows once (one query, as today) and picks the newest at or before the as-of date, aged against that date; unset, the as-of date is `market_today()` and every answer is today's. The live monitor, the brief and the insight never set it. This also dates the same row's entry-side settings (disabled directions and conditions, consecutive periods) in a replay, which is what the session ran under.

### 6. Site record

The monitor's alerts feed the signals table (SIGNALS-04). The frontmatter declares it under `site_source_notes`; the implementation PR updates that note and the source snapshot as #2178 did.

### 7. Capacity (CLAUDE.md rule 0)

- Volume: one position dictionary and one exit record a fire; at the daily cap, 15 a session for three tickers.
- Velocity: no new query on the live path. In replay, one overrides query a ticker a process, as today, now covering every replayed session; the per-fire work is arithmetic.
- Wall-clock: the two measured one-session replays of three tickers took 82 and 64 seconds in the deployed job, first log line to last; `_check_exits` adds a loop over at most five positions a bar. The PR body reports before and after.
- Cost: $0 new. No job, no schedule.

## Close-out (after the merge; the deploy is the owner's step)

The live monitor and the EOD resolver run this code only after `./gcp/deploy.sh signal-monitor` and the resolver's job are redeployed, which this spec does not do. After a deploy: one `REPLAY_DATE` execution a recent session with `--json`, its exits posted on the PR beside that day's live rows; and the first nightly EOD resolver run checked for rows closed as before.

## Risks

- **A replay result read as "what the monitor did".** It is the monitor's rules on final bars. Decision 1 keeps the 7-in-15 baseline beside any quoted result; E-A's spec must use live rows for the months that have them.
- **An RSI at the threshold.** The monitor computes RSI over its 200-bar window and the resolver over the day's bars. With Wilder smoothing the two agree to about five decimal places once the window is full, so they can disagree only on a bar whose RSI sits on a threshold. Item 7's test reports both values on any `rsi_extreme` difference and requires none on its sessions.
- **The resolver's two edge changes reach production** at the next resolver deploy: a PUT held open at a stored RSI of exactly 0.0 would now close as `rsi_extreme`. No live exit of either kind occurred in October.
- **`set_as_of` is module state.** A replay that died without clearing it would leave the date set in that process; the `finally` and a test cover it, and the live jobs are separate processes that never set it.

## What was not checked

- Whether the hermetic replay of the 2026-12-01 bars fires as the deployed job's replay did; the brief, insight and gate reads are stubbed in tests. Item 6 does not depend on it: synthetic sessions supply any exit kind the stored sessions do not.
- How replayed exits line up with live exits. No replay has produced an exit yet.
- Any session before 2026-12-01 under the code that ran it.

## Found while building the spike, 2026-12-10 (appended; no decision and no `done_when` item changes)

A spike build of this spec (branch `ccr-e0977f99-a442vm`, note `docs/superpowers/spikes/2026-12-10-replayable-signal-exits.md` there) met items 1 to 9 and showed four existing checks, outside the test files the items name, that the implementation PR has to change for item 11's `make test` to pass. They follow from the design above and add nothing to it.

- `tests/gcp/test_playbook_rules.py::test_rules_module_is_import_only` (added by #2180) ends with `git diff --quiet origin/main` over six production files and fails when any differs. That proved #2180 left them alone; on main it fails `make test` for any later branch that changes one, and it skips where `origin/main` is not readable, so CI does not show it. This spec changes three of the six: `gcp/signal_monitor.py`, `gcp/signal_monitor_eod_resolver.py` and `scripts/replay_signal_monitor.py`. The implementation drops those three paths from that list and leaves the rest of the test as it is.
- `tests/fixtures/timezone_boundary_baseline.json` loses the one line that records `_check_exits` reading the host clock, since section 2 replaces that read with `self._now()`.
- `tests/meta/test_market_date_stage_one.py` loses the same site from its STAYS list, and its count goes from 31 to 30.
- The inventory blocks of `docs/product/infrastructure/05-a-ARCHITECTURE.md` and `05-c-DATA_DEPENDENCIES.md` are re-rendered with `scripts/maintenance/doc_inventory.py`, for the new module and for the read that leaves with `simulate_exit`.

Item 3 allows two existing resolver assertions to change. The spike changed none; the allowance stays and is not required.

The spike also answered a question this spec left open: the replay cannot run without the database. `get_engine()` raises before the monitor is built, bars are read only by SQL, and `tests/gcp/test_export_intraday_bars.py::test_nothing_in_the_tree_reads_the_copy` forbids a reader of the export files. Item 10's replays therefore run through the deployed path, as written.
