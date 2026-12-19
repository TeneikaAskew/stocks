---
feat_id: FEAT-SIGNAL-001
req_ids: [REQ-DATA-004, REQ-REL-001]
issues: [2166]
canvases: []
done_when:
  - "tests/gcp/test_signal_monitor_timezone.py holds tests that set the monitor's clock to 2026-12-24 12:59, 13:00 and 13:01 Eastern and assert is_market_hours() is True, False and False; to 2026-12-14 15:59, 16:00 and 16:01 and assert True, True and False (the full-day behaviour is unchanged); and to 2026-12-25 11:00 and assert False. The half-day and holiday tests fail on the merge base."
  - "A test drives run_loop with a stubbed clock on 2026-12-24 and asserts that after 13:00 Eastern the loop logs its session summary and returns without one more call to fetch_latest_bar or evaluate_ticker."
  - "A test drives run_loop with a stubbed clock on the weekday holiday 2026-12-25 during regular hours and asserts that the loop returns at its first check, logs that the day is not an NYSE session, and makes no call to fetch_latest_bar or evaluate_ticker. It fails on the merge base."
  - "A test asserts that a calendar failure inside is_market_hours (lib.eastern_time.session_close raising anything other than 'not a session') propagates and is not answered with a 16:00 close."
  - "tests/scripts/test_replay_signal_monitor*.py holds a test that replays a half day's bars (09:30 to 16:00 present) and asserts no bar stamped at or after 13:00 Eastern is evaluated, and a test on a full day asserting the evaluated bar set equals the merge base's."
  - "The replay's shared-fixture parity tests under tests/scripts and tests/gcp pass unchanged, with one named exception: the half-day session of tests/scripts/test_replay_exits.py::test_replay_exits_equal_the_eod_resolver, which pinned the defect of #2166 (fires at 13:10 and 13:40 and an exit at 13:15 on a 13:00 close). It now asserts that only the 12:15 and 12:45 entries fire, that the 12:45 position is closed at 13:00 as eod_close, and that exit_differences for the half day is empty."
  - "A direct test hands scripts.replay_signal_monitor._close_session_positions a recorded open fire stamped at or after its session's close and asserts exit_unresolved is 'fired_after_session_close' and no exit is written."
  - "git diff against the merge base shows changes only in gcp/signal_monitor.py, scripts/replay_signal_monitor.py, their tests, the plan, and this capability's own catalog and traceability records."
status: approved
supersedes: null
---

# The signal monitor and its replay stop at the exchange's close on a half day

## Problem

Issue #2166, confirmed again on main `4654edd17` (2026-12-13).

- `gcp/signal_monitor.py:335-349`: `is_market_hours` compares the Eastern wall clock with the configured `market_open_time` and `market_close_time`. `lib/config.py:183` sets the close to `16:00` for every day. Holidays are not checked.
- `gcp/signal_monitor.py:2723-2725`: `run_loop` shuts down only when the clock passes that same 16:00.
- So on a half day (13:00 close) the live monitor keeps calling `fetch_latest_bar`, `update_window` and `evaluate_ticker` for three more hours on extended-hours bars, and a signal can fire on them. On 2026-11-27 it ran until 16:00 and fired nothing after 13:00 only because the daily trade cap had been reached by 10:25 (triage on #2166, run `db-query-7vlrz`).
- `lib.eastern_time.session_close` already answers 13:00 for those days (checked 2026-12-13: 2026-11-27 and 2026-12-24 give 13:00, 2026-12-14 gives 16:00, 2026-12-25 is not a session). The monitor already calls it for its session buffer (`_ingest_session_bars`), so a half day's late bars are kept out of the misprint fold but are still evaluated.
- The replay has the same fixed bound in three places (`scripts/replay_signal_monitor.py`: `_is_rth`, `trim_to_live_window_scope`, `filter_to_rth`, each `< time(16, 0)`), and labels a half-day fire after the close `fired_after_session_close`.

The next half day is 2026-12-24.

## Non-goals

- No change to which strategies run, to scoring, caps, exits or the EOD resolver.
- No change to the full-day boundary. Live stays inclusive at 16:00 (`<=`) and the replay stays exclusive (`<`); that existing difference is documented in `trim_to_live_window_scope` and is its own change.
- No change to the open (09:30) or to `lib/config.py`'s `market_open` and `market_close` fields, which other code reads.
- No rewrite of stored `signal_alerts` rows or of stored replay runs. The `fired_after_session_close` label stays readable for rows that carry it.
- No Cloud Scheduler change. The job is still started on every weekday; on a holiday it now exits at its first check.

## Approaches considered

- **Stop the job from Cloud Scheduler on half days.** Needs a hand-kept list of dates in a second place; REQ-DATA-004 asks for one calendar.
- **Drop late bars in `fetch_latest_bar`.** The loop would still poll the vendor for three hours and the shutdown summary would still wait for 16:00.
- **Read the day's close from `lib.eastern_time` in the gate itself, live and replay (chosen).** One calendar, one rule, and the loop ends when the session does.

## Design

### Live: `gcp/signal_monitor.py`

`is_market_hours()`:

1. `today = now.date()` on the Eastern clock. If `not is_session(today)`, return False (weekends and holidays).
2. `close_et = session_close(today)` converted to Eastern. On a day whose close is the regular 16:00, keep today's rule unchanged: `market_open_time <= now.time() <= market_close_time`. On a day whose close is earlier than the configured `market_close_time`, return `market_open_time <= now.time() and now < close_et`: the session ends at the close, exclusive, which is the bound `_ingest_session_bars` already uses.
3. A calendar error propagates (REQ-DATA-001, Rule 3.7, INTERNAL). There is no 16:00 answer when the calendar cannot be read.

`run_loop`'s shutdown test (`now.time() > market_close_time`) becomes "the session's close has passed or today is not a session", computed by one small helper that `is_market_hours` shares, so the two cannot disagree. Before the open on a session day the loop waits as it does today.

On a holiday the job logs `not an NYSE session; shutting down` once and returns 0. A `run_loop` test on a weekday holiday pins this, so a gate that is right and a shutdown that still waits for 16:00 cannot pass together.

### Replay: `scripts/replay_signal_monitor.py`

The three `< time(16, 0)` bounds become "before the close of that bar's own session date": `min(16:00 Eastern, session_close(date))`. On a full day the mask is identical to today's. On a half day bars from 13:00 on are not evaluated and do not enter the trimmed window, which matches what live will do. A bar on a date that is not a session is not regular-hours (today such a bar passes the time-of-day test).

The close is looked up once per distinct date in the frame, not per bar.

`fired_after_session_close` stays in the code as a reachable label only for a fire the monitor itself records at or after the close; with the gates above a replay of stored bars no longer produces one. The one existing test that reaches the label does so by replaying a half day past its close (`tests/scripts/test_replay_exits.py::test_replay_exits_equal_the_eod_resolver`, written to pin #2166 as it stood). That half-day session is rewritten to the corrected behaviour: the entries offered at 13:10 and 13:40 do not fire, the 12:45 position is closed at the 13:00 close as the EOD resolver closes it, and the replay and the resolver no longer differ on the day. The label keeps its coverage through a direct test of `_close_session_positions` on an already recorded late fire.

### Capacity

n/a for volume and cost: no new workload, no new query. Live makes two in-memory calendar lookups per poll (the calendar is cached per process). On a half day the job stops three hours of vendor polls for every ticker. Replay adds one calendar lookup per session date.

## Risks

- **The monitor stops early on a normal day.** The full-day branch is today's expression, and the first `done_when` item pins 15:59, 16:00 and 16:01.
- **Replay fire counts move for past half days.** Intended, and limited to bars from 13:00 on on half days; the full-day equality test bounds it. Stored runs are not rewritten.
- **A calendar outage stops the monitor.** It already depends on the same calendar for its session buffer; failing loudly is the rule here, and the failure notifier reports it.
- **Deploy timing.** The change reaches production only when the signal-monitor job is deployed from main, which is the owner's step. If that has not happened by 2026-12-24 the monitor runs until 16:00 that day as it does now.
