---
feat_id: FEAT-STRAT-001
req_ids: [REQ-REPLAY-001, REQ-REPLAY-002, REQ-MODEL-001, REQ-DATA-001, REQ-DATA-002, REQ-DATA-003]
issues: [815, 915]
canvases: []
done_when:
  - "tests/gcp/test_playbook_rules.py passes for lib.playbook_rules: entry rule confirmed-close-v1 over one side's regular-session bars (open, high, low, close, touch_high, touch_low) and a trigger returns opened_through when the session's first bar opens at or beyond the trigger, else the first five-minute group (bars 1-5, 6-10, ...) whose closing bar's close is beyond the trigger with the fill at the next bar's open, or no_cross when none closes beyond it before the last group, or late_cross when the first such fill would be after minute 120 (11:30 ET); on the fixture built from IWM 2026-11-17 stored bars the PUT side fills at the 10:40 open 270.64 after the 10:35 to 10:39 group closes below 270.74, and the CALL side's first touch is at 09:46"
  - "tests/gcp/test_playbook_rules.py passes for filter day-type-v1: a side is skipped when the opposite side's trigger was touched (touch_high or touch_low) at any bar before the fill bar, or when the fill is after minute 60 (10:30 ET) and the session's range so far (max touch_high minus min touch_low through the bar before the fill) is under 0.5 ATR; on the IWM 2026-11-17 fixture the PUT is skipped with reason opposite_printed_first, and the ledger keeps the skipped row with its reason rather than dropping it"
  - "tests/gcp/test_playbook_rules.py passes for stop rules: structural-v1 is the brief's stop unchanged; five-minute-floored-v1 is the extreme (touch_low for a call, touch_high for a put) of the five bars of the confirming group, moved to at least 0.10 ATR from the fill when nearer, and a fill at or beyond its stop is no trade; risk_atr is signed distance from fill to stop over the day's ATR"
  - "tests/gcp/test_playbook_rules.py passes for exit rules over the ladder (T1, T2, T3 from the map, in order): t1-or-loss-v1 exits at the first bar whose touch crosses the stop or T1 (stop first on a bar that crosses both, the resolver's existing tie rule) else at the last bar's close; ratchet-v1 moves the stop to the fill when T1 is touched and to T(k-1) when Tk is touched, exits on a touch of the current stop or at the close; hold-v1 exits on the original stop or at the close; every rule returns exit_bar, exit_price, exit_reason (stop, target, ratchet_stop, close), max_rung and R = (exit_price - fill) / (fill - stop) signed by side, and on the record's two hand-recomputed trades (SPY 2026-10-05 CALL and IWM 2026-10-16 PUT, bars and map values written in the test) the three rules' R equal the record's figures to 0.001"
  - "tests/gcp/test_playbook_rules.py::test_touch_source passes: the rules read touch_high and touch_low only (by AST no function in lib/playbook_rules.py reads a bar's high or low), and scripts/analysis/level_study/trades.py fills those columns from lib.bar_prints.touch_extremes when --touch touch-extremes is given and from the stored high and low when --touch raw is given, recording the choice and the flagged bar-side count on every ledger row; with --touch raw and no flags the two sources give identical ledgers"
  - "tests/gcp/test_premarket_playbook_resolver.py passes unchanged against origin/main: RESOLVER_VERSION, _traded_exit, resolve_leg and resolve_plan are not in the PR's diff, the nightly job reads no new rule, and the thirds plan and the first-target rule keep their own behaviour; lib/playbook_rules.py is a new module imported by the study command only"
  - "python -m scripts.analysis.level_study.trades --maps <ledger from the maps spec> --bars-dir tests/fixtures/level_study/bars --entry confirmed-close-v1 --filter day-type-v1 --stop structural-v1 --exits t1-or-loss-v1,ratchet-v1,hold-v1 --touch raw --out <dir> writes one CSV row per side per session with symbol, day, side, entry_status, skip_reason, entry_min, fill, stop, stop_rule, T1, T2, T3, touch source, flagged count, and per exit rule exit_bar, exit_price, exit_reason and R; and aggregate reads it and writes the record's tables: reach rate of T1, T2 and T3 overall and by ticker-year, mean R per exit rule for 2017-2021, 2022-2025 and 2026 with standard errors, and the reach rate by trigger-to-T1 and by fill-to-T1 distance bucket (under 0.30, 0.30 to 0.60, over 0.60 ATR) with counts that sum to the entered-row count"
  - "tests/scripts/test_level_study_trades.py::test_reconciles_with_record passes over the committed expected ledger tests/fixtures/level_study/trades-2017-2026.csv (the record's 4,128 structural-stop, final-rule trades, with symbol, day, side, entry_min, fill, stop, T1, max_rung and the ratchet, hold and t1-or-loss R, copied from the scratch run with the sha256 of the scratch files it came from in the fixture's header): the command's ledger over the pinned bars and maps matches it row for row on (symbol, day, side) with entry_min, fill, stop and T1 equal and every R within 0.001, except rows the test lists one by one with both values, and every listed difference is on a session that holds at least one bar-side flagged by lib.bar_prints.isolated_prints or by the scratch clip rule (a wick beyond 0.3 ATR past both neighbours' extremes), which the test reproduces from the bars; the count of listed differences is printed and is at most 40 rows"
  - "The PR body reports: the command's wall-clock over the pinned 2017-2026 inputs for the three tickers; the entered-row count and the T1 reach rate under the final rule against the record's 4,128 and 36.1%; the per-period mean ratchet R against +0.025, +0.096 and +0.118; and the full list of reconciled differences from item 8 with their flagged bars"
  - "make test passes; gcp/premarket_playbook_resolver.py, gcp/signal_monitor.py, gcp/signal_monitor_eod_resolver.py, scripts/replay_signal_monitor.py and lib/strat_levels.py are not in the PR's diff; 02-FEATURE-CATALOG FEAT-STRAT-001 record shows Status and Last reviewed for this PR, 12-PR-ISSUE-TRACEABILITY lists it, docs/EXPERIMENT_REGISTRY.md gains one row for the study command with its rule versions, the branch run of python3 scripts/maintenance/docs_audit.py reports nothing that origin/main does not, and python3 scripts/gate/spec_gate.py --pr origin/main passes"
status: draft
supersedes: null
---

# The level study in the repository, part 2: the study's entry, filter, stop and exit rules as versioned rule variants

## Problem

Every trade in the level study record (#2158) was scored by a scratch simulator (`exp3.py`, outside the repository): a confirmed five-minute close beyond the trigger with the fill at the next open, a day-type filter, the brief's structural stop or a five-minute stop floored at 0.10 ATR, and the exits (out at T1 or the stop, the ratchet, hold). None of those rules exists in the repository. Production scores two other rules, `cross-fill-t1-v1` and the thirds plan, in `gcp/premarket_playbook_resolver.py`. REQ-REPLAY-001 forbids a hand-rolled bar loop as the arbiter of a backtest, and the owner's instruction is that the walk-forward reruns from inside the repository. So the study's rules have to be written once, versioned, tested on the record's hand-recomputed trades, and run by a command that reconciles its ledger with the record's row for row.

The rules also carry the record's findings into the next experiments: E-A (the real monitor against the confirmed-close entry) and E-B (the ten-minute status line) in the program plan (#2160) both need these rules in the repository before they can run through a production path.

## Non-goals

- No change to the nightly playbook resolver, its `RESOLVER_VERSION`, `_traded_exit`, `resolve_leg` or `resolve_plan`. The new rules are a module the study command imports; the job does not read them (item 6). Making one of them the production rule is a later spec with its own walk-forward evidence.
- No signal monitor change, no replay harness change, no EOD resolver change. E-A's matched replay is a later spec that needs the replayable exits of the program plan's item 1b.
- No ten-minute status features, no prior-month 50% tracker. Both are experiments the program plan runs on this command's ledger (E-B, E-C); their code is theirs.
- No costs, no slippage, no sizing. Price only, by the project's design.
- No new table, no production write. The command reads the maps ledger and bars and writes files.

## Approaches considered

1. **A rules module (`lib/playbook_rules.py`) with versioned entry, filter, stop and exit rules, each a pure function over one side's bars and map values, plus a study command that runs them and reconciles the ledger.** Chosen: one definition per rule, tested on the record's hand-recomputed trades, usable later by the resolver or the monitor under its own spec.
2. Add the study's rules as options inside `_traded_exit` and `resolve_plan`. Rejected: it changes the production scorer's code for a research need and makes the nightly job carry rules it does not use; the resolver can import the module later when a rule is promoted.
3. Port `exp3.py` as is under `scripts/analysis/`. Rejected: a hand-rolled bar loop is what REQ-REPLAY-001 forbids, and its thirteen exit modes, environment-variable switches and ladder variants are the scratch's history, not a contract.

## Design

### 1. `lib/playbook_rules.py`

Pure functions over one side's regular-session bars (`open`, `high`, `low`, `close`, `touch_high`, `touch_low`, ts ascending, 09:30 to the close) and the side's map values (trigger, stop, T1 to T3, ATR, direction). Each rule has a string version and records it on its result.

- **Entry `confirmed-close-v1`.** `opened_through` when the first bar opens at or beyond the trigger (the resolver's existing opening-gap exclusion). Otherwise the five-minute groups are bars 1 to 5, 6 to 10, and so on from the open; the first group whose last bar's close is beyond the trigger confirms, and the fill is the next bar's open. `no_cross` when no group confirms before the session's last group; `late_cross` when the fill would be after minute 120. The confirming group's extreme is kept for the five-minute stop.
- **Filter `day-type-v1`.** Skip with `opposite_printed_first` when the opposite trigger was touched (on `touch_high` or `touch_low`) at any bar before the fill bar; skip with `late_and_flat` when the fill is after minute 60 and the session's range through the bar before the fill is under 0.5 ATR. A skipped side stays on the ledger with its reason.
- **Stops.** `structural-v1`: the brief's stop. `five-minute-floored-v1`: the confirming group's extreme, moved to at least 0.10 ATR from the fill when nearer. A fill at or beyond its stop is no trade (`fill_beyond_stop`).
- **Exits**, walked bar by bar from the fill bar on `touch_high` and `touch_low`, stop first on a bar that crosses both (the resolver's tie rule): `t1-or-loss-v1` (first of stop or T1, else the last close), `ratchet-v1` (T1 touched: stop to the fill; Tk touched: stop to T(k-1); exit on a touch of the current stop, else the last close), `hold-v1` (original stop, else the last close). Each returns `exit_bar`, `exit_price`, `exit_reason`, `max_rung`, `mfe` and `R = (exit_price - fill) / (fill - stop)` signed by side.
- **Touch source.** The rules never read `high` or `low` (item 5). The command fills `touch_high` and `touch_low` from `lib.bar_prints.touch_extremes` (`--touch touch-extremes`, the misprint-aware consumers spec's helper, once on main) or from the stored high and low (`--touch raw`), and records the choice and the flagged count on every row. The record's scratch clip (a wick beyond 0.3 ATR past both neighbours' extremes) is not reproduced as a rule; it is reproduced only inside the reconciliation test to explain differences (item 8).

### 2. The study command

```
python -m scripts.analysis.level_study.trades --maps <dir> --bars-dir <dir> \
    --entry confirmed-close-v1 --filter day-type-v1 --stop structural-v1 \
    --exits t1-or-loss-v1,ratchet-v1,hold-v1 --touch raw --out <dir>
python -m scripts.analysis.level_study.aggregate --trades <dir>/trades.csv --out <dir>
```

`trades` reads the maps ledger of part 1 and the bars, runs the rules per side per session, and writes `trades.csv` (item 7) and a manifest (git commit, rule versions, input hashes). `aggregate` writes the record's tables: reach rates overall and by ticker-year, mean R per exit rule by period with standard errors, and the two distance-bucket tables with counts that sum to the entered rows (the 45-row gap the owner found is a bucket definition, not a missing row; both tables name their denominator).

### 3. Reconciliation with the record

The expected ledger (`tests/fixtures/level_study/trades-2017-2026.csv`, the record's 4,128 final-rule trades under the structural stop, copied from the scratch run with the sha256 of its source files in the header) is committed once. The reconciliation test runs the command over the pinned maps and bars with `--touch raw` and matches rows on (symbol, day, side). Every difference is listed with both values, and the test asserts each lies on a session holding a flagged bar-side under either `isolated_prints` or the scratch clip, so the only admitted source of difference is the bad-print handling the record itself measured (E6: 32 changed outcomes over ten years). A matching average is not acceptance; the row list is.

### 4. Capacity (CLAUDE.md rule 0)

- Volume: about 14,000 sides x 390 bars over ten years for three tickers, read once from the pinned files or the maps ledger.
- Velocity: no database reads beyond part 1's; zero writes.
- Wall-clock: the scratch simulator ran the full range in under ten minutes per configuration on this container; the PR body reports the measured figure (item 9).
- Cost: $0 new. No job, no schedule.

## Risks

- A rule written from the scratch code can differ from it in an edge the record did not exercise (a confirming group at the session's last bars, a fill exactly on the stop). Item 4 pins the two hand-recomputed trades, and item 8 lists every row that differs from the 4,128.
- `--touch raw` reproduces the record's inputs only up to the clip; the record's clean numbers come back only with `touch-extremes` after that spec lands, and they will differ from the clip on the sessions E6 names. The ledger records the touch source, so no table can mix them silently.
- The rules module invites use by the monitor or the resolver. It is import-only here (item 6); promotion is its own spec with walk-forward evidence (REQ-MODEL-001).
