---
feat_id: FEAT-STRAT-001
req_ids: [REQ-PLAYBOOK-001, REQ-DATA-001, REQ-DATA-002, REQ-DATA-003, REQ-REPLAY-001, REQ-REPLAY-002, REQ-CAP-001]
issues: []
site_source_notes: [DASHBOARD-01]
canvases: []
done_when:
  - "tests/lib/test_playbook_tracker.py::test_iwm_2026_11_17_confirmation passes: lib.playbook_tracker, fed the committed stored row of tests/fixtures/level_study/stored_rows_2026-10-01_2026-11-18.csv and the bars of tests/fixtures/level_study/bars/IWM-2026-11.parquet one judged bar at a time, builds no message before the 09:45 bar is judged and then one CALL confirmation card that names the confirming group 09:40 to 09:44 (close 272.53 beyond the trigger 272.3679), the fill 272.54 at 09:45, and from that fill the stop 270.74 (1.80, 0.3655 ATR behind), the checkpoint 272.94 (0.40, 0.0812 ATR), T1 274.665 (2.125, 0.4315 ATR) and the ATR guide 280.59 (8.05, 1.6347 ATR), with the rate 784 of 1,876 for the bucket 0.30 to 0.60 looked up by the trigger-to-T1 distance 0.4665 ATR; and one PUT card for the fill 270.64 at 10:40 whose rate is null with status opposite_printed_first and whose T1 row is null with status no_structural_target"
  - "tests/lib/test_playbook_tracker.py::test_iwm_2026_11_17_status_line passes: the CALL status line is built when the 09:54 bar is judged and not before, reads only bars 09:45 to 09:54, and states last close 272.45 (0.4498 ATR short of T1), best print 273.05 (0.240 of the way from the fill to T1), the checkpoint 272.94 printed, the next rung T1 274.665, momentum held (ema9_20 +0.0103 ATR, rsi14 51.585 to three decimals) and the rates 1,024 of 2,944 for held beside 59 of 404 for faded; the PUT side, outside the measured cohort, gets a line built when the 10:49 bar is judged that states last close 268.70, best print 268.31, the checkpoint 269.875 printed and the next rung the ATR guide 268.28, with progress toward T1 null (status no_structural_target) and the momentum label and the rate null (status opposite_printed_first)"
  - "tests/lib/test_playbook_tracker.py passes for parity with the study: for every ticker and session in the committed fixture bars that has a stored row, the tracker fed one judged bar at a time ends with the same entry status, fill bar, fill, filter outcome and reason, and stop status as lib.playbook_rules run once on the whole session, and no decision changes after it is first made; with LEVEL_STUDY_MAPS and LEVEL_STUDY_BARS set the same holds against every row of the pinned clean ledger (sha256 030d043b7f6223d982d1142e99f6ee00a9d52a680a4fec599e45b458078030ed) and the tracker's warned flag equals readings.csv on every still-open row when given the full premarket closes; without them that half is skipped and says so"
  - "tests/lib/test_playbook_tracker.py passes for the missing cases, each asserted as null with a status that names the reason and never as 0, 50, an empty string or a default: no live basis for the session (no_basis), a basis built at or after 09:30 ET of the session or dated another day (basis_not_for_session), a rule version lib.strat_levels refuses, a side with no trigger, a first session bar that is not the 09:30 bar (bars_incomplete), a side with no stop, a fill at or beyond the stop, a blank T1, a T1 at or behind the fill, a ticker or rule version or distance outside the rates table, fewer closes than the EMA or RSI need (readings_unavailable), and T1 or the stop printed inside the ten bars (resolved_by_10 with which one, the stop first on a bar that prints both); opened_through, no_cross and late_cross build no message and exactly one log record each"
  - "tests/scripts/test_level_study_ten_minute.py passes for ten_minute --status-table PATH: the table is written only when the frozen rule's decision is met and is refused when the ledger has no manifest.json beside it; it holds warned and unwarned n and reached for 2017-2022, 2023-2025, 2026 and all years, the rule's constants (bars 10, EMA 9 and 20, RSI 14, warned below 0 and below 50), the tickers, the first and last session, the touch source and the sha256 of the ledger and of readings.csv; and tests/lib/test_playbook_tracker.py::test_committed_status_table passes: lib/playbook_status_rates.json validates, its all-years rows are 59 of 404 and 1,024 of 2,944, its period rows are 43 of 251, 12 of 120, 4 of 33 and 589 of 1,689, 326 of 952, 109 of 303, and every rate equals reached divided by n"
  - "tests/lib/test_playbook_tracker.py::test_wording passes: every label and sentence either message can print comes from one fixed set in lib/playbook_tracker.py; each rate sentence names the entry rule, the period, the tickers and the count it is conditional on; no message contains a cost, fee, slippage, R multiple, profit or loss figure, or any of the whole words buy, sell, enter, exit, trim, take or hold; a blank-T1 side prints 'not a trade' and its guide is labelled a guide"
  - "tests/gcp/test_signal_monitor_playbook_tracker.py passes: update_window and finalize_session hand the tracker only the bars judged on that call; the tracker runs with level_gate_mode off; playbook_tracker_mode off builds nothing, log builds and logs and posts nothing, post sends each message once per ticker, side and kind; the live basis is read once per ticker per session and never per poll (asserted on the statement count); a tracker exception stops that ticker's tracker for the session, is logged with its traceback, counted in session_summary and posted once as an unavailable line, and the captured fires of the same session are byte-equal with the tracker on and off"
  - "tests/scripts/test_replay_signal_monitor.py passes for the tracker under replay: python -m scripts.replay_signal_monitor --date 2026-11-17 --tickers IWM, driven hermetically with the committed row and bars, prints the two cards and two status lines of the first two items, posts nothing and writes nothing, prints the same bytes on two runs, and prints the same messages when the same session is delivered as sliding 100-bar snapshots, as one bar per call and as the whole session at once"
  - "The PR body gives: the capacity numbers of the Capacity section measured on the merged code (per-call tracker time on the fixture session, statements per session, posts per session); the exact ten_minute command that produced lib/playbook_status_rates.json with the ledger and readings sha256; and the printed output of the hermetic replay of 2026-11-17"
  - "make test passes; gcp/schema.sql, gcp/deploy.sh, gcp/premarket_brief.py, gcp/premarket_playbook_resolver.py, lib/playbook_rules.py and lib/bar_prints.py are not in the PR's diff and the PR adds no INSERT, UPDATE or DDL statement and no vendor call; 02-FEATURE-CATALOG FEAT-STRAT-001 record shows Status and Last reviewed for this PR and names lib/playbook_tracker.py as the first production importer of lib/playbook_rules.py, 12-PR-ISSUE-TRACEABILITY lists it, 03-SITE-TRACEABILITY's implementation-source note for (FEAT-STRAT-001, DASHBOARD-01) carries the source identity with docs/review-evidence/site-source-snapshot.json verified, the branch run of python3 scripts/maintenance/docs_audit.py reports nothing that origin/main does not, and python3 scripts/gate/spec_gate.py --pr origin/main passes"
status: draft
supersedes: null
---

# The live playbook tracker: a card when the trigger is confirmed, and one status line ten minutes in

Phase 3 of the level study delivery program (`docs/plans/2026-11-30-level-study-delivery-program.md`, section "Phase 3: finalize"), the two items that need a live component:

- "Card at confirmation: distance to each rung from the actual fill and the confirmation-time rate."
- "Ten minutes in: one status line from E-B (progress toward T1, next rung, momentum held or faded, warned-trade reach rate). No exit."

This is one spec for the tracker and both messages. They cannot be cut apart cleanly: the status line needs the confirmed fill the card is built from, and both hang on the same hook, the same replay path and the same wording set. If the plan passes about 15 tasks, the cut is after Design 5: the tracker and the card first, the status line and its table second.

Every claim below was read on `origin/main` 38c5cc1d. A statement about what code does at runtime was executed where a run, a query or a suite is named beside it; what was only read from the code, or could not be executed, is listed under "What was not checked". Suites run at that commit: `tests/scripts/test_level_study_ten_minute.py` and `tests/gcp/test_playbook_rules.py` (61 passed, 1 skipped), `tests/gcp/test_signal_monitor_misprints.py`, `tests/gcp/test_replay_misprints.py` and `tests/scripts/test_replay_signal_monitor.py` (44 passed).

**This spec builds on two drafts that may change.** The card rows (stop, trigger, checkpoint, T1, ATR guide), `lib.brief_card.build_card` and `lib/brief_card_rates.json` are defined by the draft card spec (PR #2233, head 7bfbf266). The rung list and `fraction_to_t1` are defined by the draft rung record spec (PR #2234, head aa0a4e6b). Neither is approved. Where the owner changes a definition there, this spec follows it, and its implementation waits until the card spec's implementation is on main.

## Problem

Nothing in production watches for the brief's trigger being confirmed the way the study enters, and nothing posts when it is.

1. **The study's entry exists only in study code.** `lib/playbook_rules.py` holds it (`confirmed-close-v1`: the first complete five-minute group that closes beyond the trigger, filled at the next bar's open, a fill after minute 120, 11:30 ET, is `late_cross`; `PARAMS` at line 47, `_confirmed_close` at line 153). At 38c5cc1d the only importers are `scripts/analysis/level_study/trades.py`, `aggregate.py` and `ten_minute.py` (grep over the tree). The module's own docstring says the promotion of a rule to the monitor is its own spec. This is that spec.
2. **The signal monitor watches a different event.** `gcp/signal_monitor.py` builds a `LegStateTracker` per side (`lib/strat_levels.py:109`) from the brief's trigger, gating T1 and stop. It tracks a wick touch of those levels, it reads the gating T1 (`calls_t1_price`), not the plan T1 the study scores (`calls_plan_t1_price`), it runs only when `level_gate_mode` is not `off` (`gcp/signal_monitor.py:784`), and it posts nothing: it tags the monitor's own fires. On the live rows of 2026-12-08 to 2026-12-10 the two T1 columns differ on most rows, and IWM's `puts_plan_t1_price` is NULL beside a gating T1 on 2026-12-09 and 2026-12-10 (run db-query-nq2c7).
3. **Only the monitor's poll loop holds today's bars during the session.** At 15:46 ET on 2026-12-10, `market_data_intraday` held no bar of that day for IWM, QQQ or SPY (run db-query-w9ljh). A component that read stored bars would see the session only after the night's ingestion.
4. **The ten-minute reading exists only in the study command.** `scripts/analysis/level_study/ten_minute.py` computes the readings and the warning rule over a finished ledger. It writes no table a production path can read.
5. **The record allows both messages.** The record's addendum of 2026-12-10 (`docs/research/2026-11-29-intraday-brief-level-study/README.md`) reports Rule 1 of the variants spec as met (card rates by trigger-to-T1 distance) and the frozen rule of E-B as met: "A status line may quote the warned and unwarned T1 reach rates. It may not tell the trader to exit." The blank-card rule is not met: a side with no structural T1 stays untraded.

What the monitor already gives, and this spec reuses: one ingestion path for bars live and under replay (`update_window`, line 424), a session buffer of today's regular-session bars, complete bars judged under `touch-extremes-v1` and handed on exactly once (`_judge_session_bars`, line 529), a shared end-of-session step (`finalize_session`, line 444), and a replay that feeds stored bars through that same path with Discord off (`scripts/replay_signal_monitor.py`).

## The owner's standing constraints

These hold for every section below and are tested where a test can hold them.

- **No costs, fees or slippage anywhere. Price on the chart only.** No R multiple and no profit figure on a message.
- **The messages state measured rates and progress.** They give no instruction to trade and add no exit rule. The program's words for the status line are "No exit".
- **A missing value is null end to end with a named reason**, never 0, 50 or a default (CLAUDE.md 3.7).
- **Everything is replayable for a historical date through a production path**, with no throwaway harness. The Replay section says how.
- **Nothing here waits on future data.** Every acceptance check runs on stored or committed sessions now.

## Non-goals

- No exit rule, no stop management, no order, no position size. The record measured the warning as an exit at +0.004 R (se 0.005) and says it is not an exit rule.
- No change to the monitor's fires, its gate, its leg trackers, `signal_alerts`, the brief, the late slot, the resolver, the level builder or `lib/playbook_rules.py`.
- No schema change, no new job, no new schedule and no new vendor call under the defaults.
- No new study rule and no new measurement. Every rate shown is the record's, read from a committed table that a study command wrote.
- The opened-through result is out of scope: the owner holds it. A side that opens beyond its trigger gets no message.
- Blank cards stay untraded. A side with no structural T1 is labelled "not a trade".
- No solyra change. A site element for these messages is a later solyra spec.
- No fix here for a session whose live bars differ from the bars stored that night; the Risks section names it.

## Decisions for the owner

Each takes the first option unless the owner says otherwise.

1. **Host: inside the signal monitor's poll loop.** The `signal-monitor` job already runs every session from 09:25 ET (`signal-monitor-daily`, `25 9 * * 1-5`, America/New_York, ENABLED, read from GCP; today's execution `signal-monitor-vrvvh`), polls one-minute bars every 60 s (`lib/config.py:208`), and is the only process that holds them (Problem 3). The tracker adds no job, no schedule and no vendor call. The alternative is a new Cloud Run job with its own scheduler entry that polls AlphaVantage itself from 09:25 to about 11:45 ET: one execution a session of about 2.3 hours, about 21 a month, and about 420 more vendor calls a session (3 tickers by 140 minutes). Its dollars per run times runs per day times 30: not checked (Cloud Run unit prices and the AlphaVantage plan's rate limit were not read). A new job and schedule need the owner's yes.
2. **FEAT-STRAT-001 owns the tracker.** The program names it, and the catalog record lists `lib/playbook_rules.py` and the study commands. `gcp/signal_monitor.py` sits in FEAT-SIGNAL-001's record, and FEAT-STRAT-001 work has edited it before (the level refresh counters at `gcp/signal_monitor.py:189-192` and `:2743` are marked FEAT-STRAT-001). The alternative is to keep the pure module and the table here and move the monitor hook into a FEAT-SIGNAL-001 spec.
3. **A message is posted once, when everything it states is final.** The tracker reads only judged bars, the contract the monitor's other consumers follow. The card is therefore decided when the fill bar itself is judged: fill-bar open plus 3 minutes of bar time, plus the poll's lag (executed on the IWM 2026-11-17 fixture: fill bar 09:45, decided on the clock 09:48:00, and never changed after). The status line is decided at fill-bar open plus 12 minutes. Nothing is ever revised, and live and replay build the same bytes. Alternatives: (a) one minute sooner, by an added entry point in `lib/playbook_rules.py` that accepts a fill bar whose touch values are not judged yet (the day-type filter reads only bars before the fill bar; executed: correct from 09:47:00 on the fixture), at the price of editing the study's rule module; (b) an extra early line when the fill bar is complete, with the day-type check marked pending and no rate, followed by the final card.
4. **The confirmation-time rate is Rule 1's rate, now that its condition is true.** The 09:25 card's T1 rate is conditional on entering under the study's rule and passing the day-type filter. At confirmation that condition has just been met, so the card repeats that rate (looked up by trigger-to-T1 distance, the only table a frozen rule covers) and prints the measured distance from the actual fill to T1 beside it. No rate by fill-to-T1 distance is shown: the program's correction of 2026-12-02 replaced that table's rule with Rule 1, so no frozen rule covers it. For the owner's information only, and computed after the fact on the pinned clean ledger: under 0.30 ATR 585 of 993 (58.9%), 0.30 to 0.60 539 of 1,537 (35.1%), over 0.60 111 of 1,049 (10.6%), T1 at or behind the fill 12 of 12; the ordering holds in each period, and the 2026 under-0.30 bucket has 93 trades. The alternative is to apply Rule 1's thresholds unchanged to the fill-distance table and show it if met; the spec would have to say that rule was written after these numbers were seen.
5. **Every confirmed close posts a card and, ten minutes in, one line.** A side inside the measured cohort gets its rate. A side outside it (filtered by the day-type rule, no stop, blank T1, a ticker or level rule the table does not hold) gets the same distances and progress, a null rate and the reason in words. `opened_through`, `no_cross` and `late_cross` post nothing and are logged. On the pinned ledger this is 2.44 cards a session over three tickers, at most 6. The alternative posts only for sides inside the cohort (1.45 a session), and leaves a filtered confirmation looking the same as a missed one.
6. **The card's rungs are the 09:25 card's rows**: checkpoint, T1 and the nearest ATR guide, with the stop behind. The alternative is the rung record spec's full rung list (gating targets, plan targets, passed-over levels and every guide), which is longer than a card and not what the 09:25 card showed.
7. **Nothing is stored.** A message goes to Discord and, as one structured record, to Cloud Logging; any session is rebuilt by replay. A restart of the job inside the session can post the same message again, word for word. The alternative is a JSONB column on `premarket_analysis` holding the messages posted: a schema change, which needs the owner's explicit approval and a migration the owner runs.
8. **The status line quotes both rates, pooled over all years, with counts**: 59 of 404 (14.6%) for faded and 1,024 of 2,944 (34.8%) for held, the trade's own state first. The frozen rule passed in each of the three periods (17.1% against 34.9%, 10.0% against 34.2%, 12.1% against 36.0%); the pooled figure is the one with the largest count, as on the 09:25 card. The alternative quotes the 2026 row (4 of 33 against 109 of 303) or all three periods.
9. **A fault in the tracker does not stop the monitor.** The hook catches an exception at its one boundary, logs it with the traceback, counts it in `session_summary`, posts one line saying the tracker is unavailable for that ticker and why, and stops that ticker's tracker for the session. The monitor's fires go on. The alternative lets the exception end the job (`maxRetries` 0, read from GCP), which also ends every signal for the session.
10. **The messages go to the signals channel the monitor already posts to** (`DISCORD_WEBHOOK_SIGNALS_URL`, else `DISCORD_WEBHOOK_URL`, `gcp/signal_monitor.py:143`), under a new setting `signal.playbook_tracker_mode` with values `off`, `log` and `post`, shipped as `post`. Replay never posts whatever the setting. The alternatives are the brief's channel, or shipping as `log` (built and logged, not posted) until the owner switches it.
11. **The rates measured from a 09:25 cutoff are shown on levels built from the 09:20 snapshot**, as the draft card spec's Decision 9 states for the 09:25 card. The live rows read were built at 09:21:37 to 09:21:59 ET (run db-query-nq2c7). The message prints when its levels were built.

## Approaches considered

- **A. A pure tracker module called from the monitor's bar path (chosen).** The live bars, the judged-bar contract and the replay already exist there. The study's rule functions run unchanged, so the code that produced the rates is the code that decides live.
- **B. A new Cloud Run job.** A second poller of the same vendor, a second place where bars are judged, a new replay flag to build, and new spend (Decision 1).
- **C. Read stored bars on a schedule.** Today's bars are not stored during the session (Problem 3).
- **D. Extend `LegStateTracker`.** It answers a different question (wick touch of the gating levels) for a different consumer (the gate), and it is off when the gate is off. Folding the study's entry into it would change what the gate records.
- **E. Rates computed from resolved `premarket_analysis` outcomes.** Seventeen sessions of v5 rows against a frozen study of 2,471 sessions, and not the study's entry.

## Design

### 1. One module: `lib/playbook_tracker.py`

Pure, no I/O. It imports `lib.playbook_rules` (entry `confirmed-close-v1`, filter `day-type-v1`, stop `structural-v1`), `lib.brief_card.build_card` and `lib.indicators` (`calculate_ema`, `calculate_rsi`). It is the first production importer of the rule module, and it changes no line of it.

State per ticker and session: the basis and its card (or the reason there is none), the judged bars received so far, the premarket closes received before 09:30, and for each side which messages have been built. Input per call: the bars judged on that call, each with its open, close and touch values. Output: zero or more messages, each a payload dict plus the text built from it.

The tracker reads **only judged bars**. A bar's touch values are final once two later regular-session bars are in (`lib/bar_prints.py`, `touch-extremes-v1`), and the monitor hands each judged bar on exactly once. A decision is made on the shortest prefix that decides it and reads only the bars its definition names, however many more have arrived: this is what makes a message the same bytes live, under replay and after a stalled poll.

### 2. The basis

At the first judged bar of the session the tracker's caller reads the session's live basis once per ticker (`read_live_level_basis`, `lib/strat_levels.py`, the row with `run_kind = 'live'` and a `level_basis`). The late slot's write cutoff is 09:29:30 ET (`gcp/premarket_brief.py:3334`), so by the first judged bar the row in force is settled for the scheduled paths. The tracker uses the stored basis as it is and never the monitor's own rebuilt level map.

No message carries a price, and one unavailable line is posted, when: no live row or no basis exists (`no_basis`); the basis is dated another day or its `built_at` is at or after 09:30 ET of the session (`basis_not_for_session`); `lib.strat_levels` refuses its rule version. A failed read raises as the reader raises; under Decision 9 that becomes the unavailable line. Of the 26 live rows per ticker that carry a basis today, the ones built at or after their date's 09:30 are the Sunday run's rows, dated a Sunday, which is not a session (runs db-query-c47hd and db-query-kdrsv).

### 3. Confirmation

For each side with a trigger, over the judged bars: `entry_confirmed_close`, and when it answers `entered`, `filter_day_type` (with the other side's trigger and the basis's ATR) and `stop_structural`. The study's order is entry, filter, stop, ladder (`scripts/analysis/level_study/trades.py`, `run_side`). The side's `cohort_status` is `traded` when all four pass, as the study's ledger marks a traded row, and otherwise the reason of the first step that fails; a side that passes the first three and has no structural T1 is `no_structural_target`.

- `entered`: the card is built when the fill bar is among the judged bars. Fill is the fill bar's open.
- `opened_through`, `no_cross`, `late_cross`: no message, one log record. The tracker stops looking for an entry once the bar of minute 121 is judged, since any later fill is `late_cross`.
- A side with no trigger: nothing to track, one log record (`no_trigger`).

The session buffer must begin with the 09:30 bar. If it does not (a job started or restarted long after the open), the side's status is `bars_incomplete`, one unavailable line is posted for the ticker, and no card is built. Groups are counted by bar position, as the rule module counts them (`range(size - 1, n, size)`, `lib/playbook_rules.py:165`); the tracker does not re-align them by clock minute, so it agrees with the study on the same bars. All 63 stored ticker-sessions read have a 09:30 bar; one IWM session holds 371 bars, so sessions with a missing minute do occur (run db-query-c47hd).

### 4. The confirmation card

The card is `build_card(basis, rates)` of the draft card spec for that side, re-expressed from the fill:

- header: ticker, side, the confirming group's first and last minute and its close, the trigger with its level name, the fill and its minute, when the levels were built;
- one row each for stop, checkpoint, T1 and ATR guide: price, level name, distance from the fill in price and in ATR (the basis's ATR), and "behind" or "ahead"; a row the 09:25 card holds as null stays null with the same status (`no_structural_target`, `same_as_t1`, `no_structural_level`, `no_guide`, `guides_unavailable`); a T1 at or behind the fill keeps its price and carries status `t1_at_or_behind_fill`;
- the rate: the 09:25 card's rate rows unchanged (Decision 4). A `traded` side shows its T1 rate. A `no_structural_target` side prints "not a trade" and the first-guide rate labelled a guide, exactly as the 09:25 card does. Every other side shows no rate, with `cohort_status` as the reason: `opposite_printed_first`, `late_and_flat`, `opposite_trigger_unavailable`, `no_stop`, `fill_beyond_stop`. The table's own refusals (`ticker_not_measured`, `rule_not_measured`, `distance_not_measured`) pass through as the card gives them;
- the rate's sentence names what it is conditional on: this entry rule, the day-type filter, SPY, QQQ and IWM, the table's period, the count, and whether the session lies inside that period.

Worked example, executed on the committed fixture (stored row IWM 2026-11-17, rule v5, ATR 4.9246, built 09:21:54 ET; `tests/fixtures/level_study/bars/IWM-2026-11.parquet`):

| | CALL | PUT |
|---|---|---|
| Trigger | 272.3679 (PMK_H) | 270.74 (PMK_L) |
| Group closes | 09:34 272.01, 09:39 272.275, 09:44 272.53 | 10:39 270.66 |
| Fill | 272.54 at 09:45 | 270.64 at 10:40 |
| Decided on the clock | 09:48:00 | 10:43:00 |
| Stop | 270.74 (PMK_L), 1.80 behind, 0.3655 ATR | 271.97 (PDL), 1.33 behind, 0.2701 ATR |
| Checkpoint | 272.94 (PDC), 0.40 ahead, 0.0812 ATR | 269.875 (PML), 0.765 ahead, 0.1553 ATR |
| T1 | 274.665 (PWL), 2.125 ahead, 0.4315 ATR | null, `no_structural_target` |
| ATR guide | 280.59, 8.05 ahead, 1.6347 ATR | 268.28, 2.36 ahead, 0.4792 ATR |
| Cohort | traded | `opposite_printed_first` |
| Rate | 784 of 1,876 (41.8%), bucket 0.30 to 0.60, trigger to T1 0.4665 ATR | null |

### 5. The monitor hook

`update_window` already ends with the bars judged on that call. One added call hands them, with their closes from the session buffer, to the tracker; `finalize_session` does the same for the bars it judges. Bars dated before 09:30 contribute their closes to the tracker's premarket list. The hook does not read `level_gate_mode`, the leg trackers or the fires, and writes to none of them.

Per message the hook, by `playbook_tracker_mode`: logs one structured record (`playbook_tracker` with ticker, side, kind, the decision bar's time, every status and the payload), and under `post` sends the text to the webhook once per ticker, side and kind. A post that fails is logged and counted; the message is not retried and the log record says it was not delivered. Under replay the webhook is empty (`scripts/replay_signal_monitor.py:824`), so the hook posts nothing and the replay prints the messages.

### 6. The status line

Built once per confirmed side, when the tenth bar from the fill bar (the fill bar and the nine after it) is judged. It reads the closes before the ten-minute bar and the touch values of those ten bars, as `ten_minute.py` reads them (`read_trade`, `readings_at`).

- **Resolved inside ten minutes.** If T1 or the stop printed in the ten bars (the stop first on a bar that prints both), the line states which and at what minute, and carries no momentum label and no rate (`resolved_by_10`). The study holds such rows out of every statistic: 243 of 3,591 traded rows.
- **Progress toward T1.** The last close and its distance to T1 in price and ATR; the best print in the ten bars and `(best print - fill) / (T1 - fill)`, the rung record draft's `fraction_to_t1`. With a blank T1 both are null (`no_structural_target`).
- **Next rung.** The nearest card row beyond the best print, with its name and price, and which rows have already printed.
- **Momentum held or faded.** Faded is the study's warning, fixed before any run: at the ten-minute bar `ema9_20` below 0 and `rsi14` below 50, both signed for the side. Held is its absence. The closes are the premarket closes the monitor held at the open followed by the session's closes. A reading whose inputs are short is null (`readings_unavailable`), as in the study, never 50.
- **The rate.** Both rates of Decision 8, from `lib/playbook_status_rates.json`, each with its count, labelled as measured over trades still open at ten minutes under this entry rule. Shown only when `cohort_status` is `traded`, the only sides the ten-minute study measured; otherwise the momentum label and the rate are null with that reason, and the line carries progress and the next rung alone.

The line states no action. The wording test forbids the whole words buy, sell, enter, exit, trim, take and hold in either message; "close" appears only as a bar's closing price, in sentences the fixed set holds.

Worked example, executed on the same fixture, CALL: ten-minute bar 09:55, decided on the clock 09:57:00. Last close 272.45, 2.215 and 0.4498 ATR short of T1. Best print 273.05, 0.240 of the way from the fill to T1; the checkpoint 272.94 has printed; the next rung is T1 274.665. Neither T1 nor the stop printed. `ema9_20` +0.0103 ATR and `rsi14` 51.585: momentum held. Rates: held 1,024 of 2,944 (34.8%), faded 59 of 404 (14.6%).

The PUT side of the same session, outside the cohort: bars 10:40 to 10:49, last close 268.70, best print 268.31, the checkpoint 269.875 printed, the next rung the ATR guide 268.28, the stop 271.97 not printed. Progress toward T1 is null (`no_structural_target`); the momentum label and the rate are null (`opposite_printed_first`).

### 7. The status table: `lib/playbook_status_rates.json`

Written by a new flag, `python -m scripts.analysis.level_study.ten_minute ... --status-table PATH`, and never typed in. The command writes it only when its own decision for the frozen rule is `met`, and refuses when the ledger has no `manifest.json`. It mirrors the draft card spec's `aggregate --card-table`. Contents: warned and unwarned `n` and `reached` per period and pooled, the rule's constants, the tickers, the first and last session, the touch source, and the sha256 of the ledger and of `readings.csv`.

The figures it will hold were reproduced at 38c5cc1d on the pinned clean ledger (sha256 030d043b..., the ledger the card draft cites): 3,591 traded rows, 243 resolved inside ten minutes, 3,348 still open, decision `met`; outputs byte-equal to the earlier run (`readings.csv` sha256 ccc08e07..., `summary.json` 7c5032d4...). Counts from `readings.csv`: faded 43 of 251, 12 of 120, 4 of 33, pooled 59 of 404; held 589 of 1,689, 326 of 952, 109 of 303, pooled 1,024 of 2,944.

A table that is missing or invalid is a bug in code we ship: the tracker raises, which under Decision 9 is the unavailable line. A test in `make test` validates the committed file.

### 8. The premarket closes

The study feeds the indicators every premarket close of the day (20 to 330 per day on the ledger, median 266). The monitor holds fewer: its first fetch is the vendor's latest 100 points, and the replay keeps the last 99 premarket bars for the same reason (`_LIVE_WARMUP_BARS`, `scripts/replay_signal_monitor.py:283`). Executed over the 3,348 still-open rows: with only the last 99 premarket closes, `ema9_20` moves by at most 2.4e-06 ATR and `rsi14` by at most 0.0375, and the warning flag differs on 0 rows. With the last 50 it differs on 1 row, with the last 20 on 10. The tracker therefore uses up to the last 99 premarket closes it received, records the number used on the status line's log record, and the parity test of `done_when` holds the flag equal on the full input.

### 9. Site record

The implementation changes `gcp`, `lib` and `scripts`, which `docs/product/03-SITE-TRACEABILITY.md` watches (`docs/DOC_REGISTRY.md` line 196). The frontmatter declares DASHBOARD-01, as both drafts do: the Briefing strip is the site element fed by the live `premarket_analysis` row and `lib/indicators.py`, which the tracker also reads. The implementation PR updates that implementation-source note and the source snapshot. The messages have no site element of their own.

## Replay

The tracker has no replay code of its own. It sits on the monitor's one bar path, so the monitor's production replay drives it:

- on Cloud Run: `gcloud run jobs execute signal-monitor --update-env-vars="REPLAY_DATE=YYYY-MM-DD,REPLAY_TICKERS=SPY,QQQ,IWM" --wait`;
- hermetic: `python -m scripts.replay_signal_monitor --date YYYY-MM-DD --tickers SPY,QQQ,IWM`.

Both feed the stored bars of the date one at a time through `update_window`, set the replay clock per bar, end with `finalize_session`, post nothing and persist nothing. The basis is the stored live row of that date, read by the same reader as live; Design 2's `built_at` guard keeps a row rebuilt after the open out of both. The replay prints each message's payload and text.

What can be replayed today: every session with a stored live basis and stored bars. Read on 2026-12-10 (runs db-query-c47hd and db-query-kdrsv): SPY, QQQ and IWM each hold 26 live rows with a basis, 21 of them under rule v5 from 2026-11-17; 17 of those are sessions, each built before its open (between 09:15 and 09:30 ET, and at 08:30 ET on 2026-12-07, when the early row stayed in force); stored one-minute bars cover 21 sessions from 2026-11-10 to 2026-12-09 per ticker. So 16 v5 sessions replay now, and 2026-12-10 once that night's bars are stored. The rows of 2026-11-11 to 2026-11-16 are under rules v1 and v3: they replay with distances and with the rate null (`rule_not_measured`).

For dates before 2026-11-11 no live basis is stored. The rates do not come from the tracker's replay: they come from the study commands over 2017 to 2026 (`trades`, `aggregate`, `ten_minute`), and the parity test ties the tracker's decisions to that ledger row by row where the pinned inputs are present.

The delivery-order test (`done_when`) holds that sliding live snapshots, one bar per call and the whole session at once give the same messages, the property the monitor's own suite already holds for judged bars (`test_the_same_session_delivered_four_ways_agrees_and_no_flag_changes_once_judged`, passed at 38c5cc1d).

## Capacity (CLAUDE.md rule 0)

- **Volume.** Three tickers (the watchlist rows with signals and in the brief: IWM, QQQ, SPY, run db-query-4vlld), two sides each. One basis per ticker a session, 32,313 bytes on the fixture row. At most 133 judged bars per ticker matter (fill by minute 120, plus 12). The status table is under 2 KB.
- **Velocity.** One keyed basis read per ticker per session: 3 statements a session, never per poll. No vendor call. Discord posts on the pinned ledger (2,471 sessions): 2.44 confirmed sides a session over the three tickers, 4 at the 95th percentile, 6 at most, so about 5 posts a session and at most 12, plus at most 3 unavailable lines.
- **Wall-clock.** Entry, filter and stop for both sides of one ticker over 131 judged bars, plus the two EMAs and the RSI: 1.6 ms per call (200 calls, this sandbox, fixture session). `SessionLevels.from_basis`: 0.89 ms. Three tickers a poll: under 10 ms against a 60 s poll. The basis reads add 3 round trips once a session (0.5 to 2 s each on pg8000). The job's timeout is 28,800 s with 1 CPU and 2 GiB (read from GCP); nothing here moves it.
- **Cost.** No new job, schedule, model call, vendor call or stored byte. Under the alternative of Decision 1: not checked.

## Close-out (after the merge; the deploy is the owner's step)

The monitor runs the tracker only once deployed. After a deploy: one `REPLAY_DATE` execution of the job for a stored v5 session (2026-12-09 holds one for all three tickers), its printed messages quoted on the PR beside a `SELECT` of that session's stored trigger, stop and plan T1; and the first live session's posted messages quoted beside the replay of the same date once its bars are stored. Neither gates the merge, and neither waits: the hermetic replay and the stored-date replay run on existing data at once. A Cloud Run execution is the owner's call.

## Risks

- **A rate read as advice.** The messages name what each rate is conditional on and carry no instruction; the wording test holds both. Decision 4 keeps any rate without a frozen rule off the card.
- **Live bars that differ from the bars stored later.** The tracker decides on what the vendor served during the session; the replay reads what was stored that night. A bar that differs, or a minute present in one and absent in the other, can move a group boundary and so a confirmation. The close-out comparison is the check; how often it happens was not measured.
- **Lateness.** The card arrives about 3 to 4 minutes after the fill and the line about 12 to 13 minutes after it. Decision 3 names the faster options and what each costs.
- **A repeat after a restart.** With nothing stored, a job restarted before about 11:10 ET holds the session from 09:30 again and posts the same messages again. They are word for word the same; Decision 7 names the stored alternative.
- **A tracker fault.** Isolated to its ticker and made visible (Decision 9); the equal-fires test holds that the tracker cannot change a fire.
- **The drafts move.** A change to the card rows or to the rates table changes this card. The implementation starts only after the card spec's implementation is on main, and this spec is revised first if a definition it reuses changed.
- **The table drifts from the study.** The committed-table test fixes the counts and regenerates the table where the pinned inputs are present; the command refuses to write when the frozen rule is not met.
- **Short premarket input.** Design 8 measured the 99-bar case; a session whose monitor started late has fewer closes, and the line then says `readings_unavailable` or `bars_incomplete` instead of guessing.

## What was not checked

- No Cloud Run job was executed, no replay ran on Cloud Run and nothing was deployed or written. The replay claim rests on reading `scripts/replay_signal_monitor.py`, on its suites passing at 38c5cc1d and on the hermetic fixture runs named above.
- The monitor's live behaviour was read from the code at 38c5cc1d and not executed against the vendor: the 60 s poll, the wait before the open, the 100-point reply, and what `LegStateTracker` tracks and when it runs (Problem 2). The judged-bar contract and the replay were executed through their suites.
- Whether a complete bar as the vendor serves it during the session equals the bar stored that night was not checked, nor how often a live minute is missing.
- How many premarket bars the live monitor holds at 09:30 was not checked; the 99 comes from the replay's constant and the vendor's 100-point reply, not from a live reading.
- The poll's real lag behind bar time, and how soon the vendor publishes a finished minute, were not measured. The clock times above are bar times.
- Cloud Run unit prices, the AlphaVantage plan's rate limit and Discord's webhook rate limit were not read.
- The production value of `level_gate_mode` was not read; the tracker does not depend on it.
- How often the monitor job restarts inside a session was not checked. One extra execution on 2026-12-08 (`signal-monitor-lvn6k`, 17:57Z) was seen and not investigated.
- Whether the spec gate ties `gcp/signal_monitor.py` to FEAT-SIGNAL-001 for a `feature/feat-strat-001-` branch was not checked (Decision 2).
- The premarket section of `gcp/premarket_brief.py` beyond the late slot's constants, and `gcp/deploy.sh` beyond the monitor's job block and schedule lines, were not read.
- Which level rule version and cutoff the pinned census maps were built under is not recorded in them; the draft card spec lists the same gap.
- The fill-to-T1 figures of Decision 4 were computed once on the clean ledger for the owner's information; they are under no frozen rule and were not reviewed.
- The relative-volume reading was not reproduced on the fixture (the snippet loaded one month of bars). The status line does not use it.
- Message sizes against Discord's limits were not measured on a built payload.
- Nothing in solyra was read for this spec beyond its `CLAUDE.md`.
