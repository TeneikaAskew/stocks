# Spike: replayable signal exits (program item 1b), 2026-12-10

Spike code for the spec `docs/superpowers/specs/2026-12-02-feat-signal-001-replayable-signal-exits.md`
(approved 2026-12-08; on main once its re-cut PR merges). Built on
`spike/feat-signal-001-replayable-exits` from main `92aebe352` and merged into
this branch at `030590e8e`. Nothing here is on main, deployed, or reviewed. No
production call and no database access was made to build it. No cost or fee is
in any calculation: returns are price only.

## What it builds

- `lib/signal_exits.py`: one exit policy (`exit_reason`, `exit_return_pct`, `eod_close`).
- `gcp/signal_monitor.py`: `_check_exits` decides through it and reads the
  replay clock (`self._now()`); new `_open_position` and `_exit_terms`.
  `run_loop` is unchanged.
- `gcp/signal_monitor_eod_resolver.py`: `_detect_exit` decides through it.
- `lib/strategies/exit_config_overrides.py`: `set_as_of(day)`, so a replayed
  session reads the override rows of its own date.
- `scripts/replay_signal_monitor.py`: a replay registers positions and runs the
  monitor's own exit check; `simulate_exit` is deleted; a guard refuses a
  watchlist the portfolio ceiling can bind.
- `tests/fixtures/signal_exits/`: the SPY, QQQ and IWM 1-minute sessions of
  2026-12-01.

21 files, 5,612 insertions, 410 deletions against `92aebe352`.

## Tests

Rerun on the merged spike head `fb088e7e6`, 2026-12-10:

```
python -m pytest tests/lib/test_signal_exits.py tests/lib/test_exit_config_overrides_as_of.py \
  tests/scripts/test_replay_exits.py tests/scripts/test_replay_persist_mode.py \
  tests/meta/test_signal_exit_single_source.py tests/meta/test_bar_touch_single_source.py \
  tests/gcp/test_signal_monitor_exit_watcher.py tests/gcp/test_signal_monitor_eod_resolver.py \
  tests/gcp/test_playbook_rules.py::test_rules_module_is_import_only -q
1 failed, 220 passed
```

The build's own full run (`python -m pytest tests/ -q --ignore=tests/integration`
with that one test deselected): 11,743 passed, 78 skipped.

The one failure is `tests/gcp/test_playbook_rules.py::test_rules_module_is_import_only`.
It was added by #2180 and ends with `git diff --quiet origin/main` over six
production files, three of which this spec changes (`gcp/signal_monitor.py`,
`gcp/signal_monitor_eod_resolver.py`, `scripts/replay_signal_monitor.py`). That
line proved #2180 left those files alone; kept on main it fails `make test`
locally for every later branch that changes one of them. CI does not see it:
where `origin/main` is not readable the test skips. The implementation PR for
this spec has to drop the three paths from that list, and the spec's list of
tests that change has to name it.

## done_when, as the spike stands

| Item | State | Evidence |
|---|---|---|
| 1 | met | `tests/lib/test_signal_exits.py`, 51 tests |
| 2 | met | `tests/gcp/test_signal_monitor_exit_watcher.py`, 38 tests; no existing line removed |
| 3 | met | `tests/gcp/test_signal_monitor_eod_resolver.py`, 49 tests; the spec expected two existing assertions to change and none had to |
| 4 | met | `tests/meta/test_signal_exit_single_source.py`, 11 tests; `tests/meta/test_bar_touch_single_source.py`, 4 tests |
| 5 | met | `tests/lib/test_exit_config_overrides_as_of.py`, 14 tests |
| 6 | met | `tests/scripts/test_replay_exits.py`, 28 tests |
| 7 | met | `test_replay_exits_equal_the_eod_resolver`: zero differences on the full sessions; on the half day only the fires and exits after 13:00, all labelled `after_half_day_close` |
| 8 | met | `tests/scripts/test_replay_persist_mode.py`, 25 tests |
| 9 | met | `test_replay_refuses_a_watchlist_the_portfolio_ceiling_can_bind` |
| 10 | not done | belongs to the implementation PR (replay of real sessions through the deployed path) |
| 11 | not met | `make test` stops at the pin test above; the file-scope conditions hold |
| 12 | not done | product record updates belong to the implementation PR |

## Hermetic replay of the three stored 2026-12-01 sessions

Through `scripts.replay_signal_monitor.replay_ticker` with the test module's
stubs: no brief, no level map, no volume baseline, insight gate off, no
catalyst read, no override rows (configured terms: CALL 0.30% and 30 minutes,
PUT 0.38% and 35 minutes). These are not the deployed job's fires, which read
the rows stubbed out here.

| Ticker | Fire ET | Dir | Score | Entry | Target | Exit ET | Exit reason | Exit price | Return % |
|---|---|---|---|---|---|---|---|---|---|
| SPY | 09:30 | PUT | 2.25 | 735.8600 | 733.0637 | 10:05 | time_stop | 736.2800 | -0.0571 |
| SPY | 09:31 | PUT | 4 | 736.1800 | 733.3825 | 10:06 | time_stop | 736.4292 | -0.0339 |
| SPY | 09:32 | PUT | 3 | 736.1850 | 733.3875 | 10:07 | time_stop | 736.7400 | -0.0754 |
| SPY | 09:33 | PUT | 4 | 735.7300 | 732.9342 | 10:08 | time_stop | 736.1000 | -0.0503 |
| SPY | 09:35 | CALL | 3.25 | 735.0100 | 737.2150 | 09:49 | target_hit | 737.6483 | +0.3589 |
| QQQ | 09:31 | PUT | 4 | 661.9400 | 659.4246 | 10:06 | time_stop | 663.2700 | -0.2009 |
| QQQ | 09:32 | PUT | 2 | 661.9600 | 659.4446 | 10:07 | time_stop | 663.9200 | -0.2961 |
| QQQ | 09:35 | CALL | 2.25 | 660.4900 | 662.4715 | 09:45 | target_hit | 662.5750 | +0.3157 |
| QQQ | 09:36 | CALL | 2.25 | 660.4300 | 662.4113 | 09:45 | target_hit | 662.5750 | +0.3248 |
| QQQ | 09:37 | CALL | 3 | 659.8500 | 661.8295 | 09:44 | target_hit | 662.2550 | +0.3645 |
| IWM | 09:33 | CALL | 2.25 | 274.3200 | 275.1430 | 10:03 | time_stop | 273.5100 | -0.2953 |
| IWM | 09:34 | CALL | 3.25 | 274.1600 | 274.9825 | 10:04 | time_stop | 273.3900 | -0.2809 |
| IWM | 09:35 | CALL | 2.25 | 274.2400 | 275.0627 | 10:05 | time_stop | 273.1300 | -0.4048 |
| IWM | 09:36 | CALL | 3 | 273.9300 | 274.7518 | 09:43 | target_hit | 274.8100 | +0.3212 |
| IWM | 09:37 | CALL | 2.75 | 273.7600 | 274.5813 | 09:42 | target_hit | 274.6900 | +0.3397 |

15 fires, 5 a ticker (the daily cap). 9 `time_stop`, 6 `target_hit`, none unresolved.

## Choices the spike made that the implementation PR must keep or revisit

1. `eod_close` returns `(close_utc, float(last_close))`, and None when the last bar given is at or after the close.
2. `exit_reason` reads `exit_cfg.*_exit_mode` directly; a non-numeric RSI is treated as missing.
3. The monitor's static `_exit_return_pct` stays (diff limit); the resolver's delegates to the shared function.
4. With no as-of date set, overrides behave as on main (newest row, aged against `market_today()`), not the spec's literal "at or before `market_today()`".
5. `set_as_of` rejects anything but a date or None; an `as_of()` reader was added.
6. An `# AUDIT-2026-05-13` marker was added beside the existing `time_stop_minutes or 30` fallback in `resolve_one`; the fallback itself is not fixed.
7. Two assertions the spec does not name changed because the ratchets demand it once `datetime.now()` leaves `_check_exits`: one line out of `tests/fixtures/timezone_boundary_baseline.json`, and the STAYS entry and count (31 to 30) in `tests/meta/test_market_date_stage_one.py`.
8. The inventory blocks of `docs/product/infrastructure/05-a-ARCHITECTURE.md` and `05-c-DATA_DEPENDENCIES.md` were re-rendered with `scripts/maintenance/doc_inventory.py --insert`, because four tests compare them with a fresh render.
9. In a replay a position's `alert_ts` is the bar start in naive UTC; a fire is tied to its position by object identity.
10. `make_capturing_fire_alert` installs the exit adapter, so a registered position cannot reach Discord or the database.
11. A position fired at or after the close on a half day gets a label the spec does not name: `exit_unresolved='fired_after_session_close'`.
12. The as-of date and the replay clock are cleared in a `finally` (main cleared the clock only on success).
13. The ceiling guard raises `SystemExit` after the monitor is built and before any bar load; `get_engine()` still runs before it, as on main.
14. `persist_fire_to_signal_alerts` writes NULL for entry terms a hand-built fire lacks, so existing tests pass unchanged.
15. Behaviour to know: with positions registered, `daily_pnl` moves on exits during a replay, so on a session where the realized loss limit binds, later fires can differ from main's replay. That is the live behaviour. Fires were identical on every test session.
16. The `reset_session_state` docstring in `gcp/signal_monitor.py` still says the replay never appends to `active_positions`. It is stale and outside the diff the spec allows.
17. Three ranges of intermediate spike commits are red on their own; only the head is consistent. The implementation PR is cut from the head's content, not from the commit series.

## Can the replay run without Cloud SQL, from the export files?

No. `python -m scripts.replay_signal_monitor --date 2026-12-01 --tickers SPY,QQQ,IWM`
with the database variables unset raises `RuntimeError: Cloud SQL not configured`
at `get_engine()` before the monitor is built. Bars are read only by SQL. Two
further obstacles:

- `gcp/fetchers/export_intraday_bars.py` states that no job, replay, backtest or
  route reads the export files, and `test_nothing_in_the_tree_reads_the_copy`
  enforces it. A parquet-fed replay is a spec decision, not only code.
- A multi-year replay also reads level parameters, the live brief bias, catalyst
  proximity, the insight gate, exit overrides and RSI calibration from the
  database. Calibration is read with no as-of date, and brief and insight rows
  exist only for dates the live jobs ran.

What this means for the program: E-A (monitor against confirmed close) and E-F
(exit parity on real sessions) run through the deployed replay path
(`REPLAY_DATE` on the `signal-monitor` job), so they need this work merged and
deployed first. Until then the parity evidence is done_when item 7 on the
stored sessions.
