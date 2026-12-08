---
feat_id: FEAT-STRAT-001
req_ids: [REQ-REPLAY-001, REQ-REPLAY-002, REQ-MODEL-001, REQ-DATA-001, REQ-DATA-003]
issues: [2190]
site_source_notes: [DASHBOARD-01]
canvases: []
done_when:
  - "tests/scripts/test_level_study_trades.py passes for --touch touch-extremes-v1: scripts/analysis/level_study/trades.py fills each session's touch_high and touch_low from lib.bar_prints.touch_extremes over that session's regular-session bars, records touch_source touch-extremes-v1 and the session's count of flagged bar-sides in touch_flagged on every row, and refuses a session holding a bar the helper leaves unjudged; on a fixture session whose one flagged wick reaches T1 the raw run records T1 as reached and the clean run does not, and on a second whose one flagged wick reaches the opposite trigger before the entry the raw run's day-type filter skips the side and the clean run trades it, while in both sessions the entry (status, confirming bar, fill bar and fill) is the same under the two sources, because confirmed-close-v1 reads closes and opens only; under --touch raw every existing assertion of the file passes unchanged"
  - "tests/gcp/test_playbook_rules.py passes for the entry rule confirmed-close-any-open-v1 in lib/playbook_rules.py: it is confirmed-close-v1 with the opening-gap check off, so on every session whose first bar opens inside the trigger it returns what confirmed-close-v1 returns field for field, and on a session whose first bar opens at or beyond the trigger it returns the first complete five-minute group whose closing bar's close is strictly beyond the trigger with the fill at the next bar's open, and no_cross and late_cross as v1 defines them; it is registered in ENTRY_RULES; the existing confirmed-close-v1 tests pass with no assertion changed; and over the 536 rows of the committed ledger whose cause set contains opened_through, the test's own _without_opening_gap deviation and the new rule give the same entry"
  - "tests/scripts/test_level_study_trades.py passes for --ladder: brief-v1 (the default, today's behaviour) takes the side's targets from the map and skips a side that has none as no_targets; guides-on-blank-v1 takes a side's map targets when it has any and otherwise the map's ATR guides strictly beyond the trigger in the trade's direction, nearest first, at most three, and skips the side as no_targets only when no guide lies beyond the trigger; every row carries ladder_rule and ladder_source ('brief', 'guides' or empty for a side that did not reach the ladder); and a default run's other columns equal the same run on main row for row (test_reconciles_with_record passes with its cause counts unchanged)"
  - "tests/scripts/test_level_study_trades.py passes for the new ledger column opened_through (true when the session's first bar opens at or beyond the side's trigger, false otherwise, empty when the side has no trigger or no bars) and for issue 2190: a maps ledger whose only record for a symbol is session_bars_unavailable, run against an empty bars directory, writes that day's two rows with the map's status as skip_reason, and a tradable day whose month has no bar file still raises"
  - "tests/scripts/test_level_study_aggregate.py passes: python -m scripts.analysis.level_study.aggregate gains --cohort COLUMN (repeatable), writing mean_r_by_period_by_<column>.csv and reach_by_trigger_to_t1_by_<column>.csv with one block per value of that ledger column, and r_per_day.csv, per period and per ticker: the sum of each exit rule's R over traded rows divided by the number of measured sessions, a measured session being a ticker-day with an ok map and regular-session bars (a measured day with no trade counts as zero), with the ticker-days left out counted beside it as sessions_without_map and sessions_without_bars; a day whose rows are skipped as no_bars is in neither the numerator nor the denominator, and a test with one traded day, one measured day without a trade and one no_bars day gives the sum over two days; counts in every cohort file sum to the traded rows; an unavailable value is NaN and summary.json stays strict JSON"
  - "tests/scripts/test_level_study_aggregate.py::test_frozen_decisions passes: aggregate --decide BASELINE_TRADES evaluates this spec's three frozen rules (Design 4) from the two ledgers and writes decisions.json with, for each rule, every number it read, the threshold beside it and one of 'met', 'not met' or 'not evaluable' with the reason; the test drives each rule to each outcome on small written ledgers, including a period with too few trades ('not evaluable', never 'met')"
  - "The PR body gives, from the code that merges and over the pinned 2017 to 2026 inputs of #2180 (bar and map hashes named): four runs, raw baseline, clean baseline (--touch touch-extremes-v1), clean with confirmed-close-any-open-v1, clean with guides-on-blank-v1, each with its traded rows, T1 reach, mean ratchet and hold R with standard errors and R per day for 2017-2022, 2023-2025 and 2026; the rows that differ between the raw and the clean baseline counted by what changed (entered or not, fill, exit, R); the opened-through cohort and the blank-card cohort each alone; the card-rate table by trigger-to-T1 bucket per period; decisions.json for the three rules verbatim; and each run's wall-clock"
  - "make test passes; gcp/premarket_playbook_resolver.py, gcp/signal_monitor.py, gcp/premarket_brief.py, lib/strat_levels.py and lib/bar_prints.py are not in the PR's diff, and by AST lib/playbook_rules.py still reads no bar high or low; 02-FEATURE-CATALOG FEAT-STRAT-001 record shows Status and Last reviewed for this PR, 12-PR-ISSUE-TRACEABILITY lists it, docs/EXPERIMENT_REGISTRY.md's level study row names the new rule versions, 03-SITE-TRACEABILITY's implementation-source note for (FEAT-STRAT-001, DASHBOARD-01) carries the source identity with docs/review-evidence/site-source-snapshot.json verified, the branch run of python3 scripts/maintenance/docs_audit.py reports nothing that origin/main does not, and python3 scripts/gate/spec_gate.py --pr origin/main passes"
status: approved
supersedes: null
---

# The level study, Phase 2: the clean-bar rerun and two experiments with their decision rules frozen

Phase 2 of the level study delivery program (`docs/plans/2026-11-30-level-study-delivery-program.md`), the part that needs only the study commands of #2179 and #2180. It adds three switches to the trades command and the tables that judge them. The decision rule for each experiment is written here, before any run, and the aggregate command evaluates it mechanically. Every claim below was read on `origin/main` 92aebe35.

## Problem

The study commands on main answer one question: the record's rules on the stored bars. Three questions the record raised cannot be asked of them.

1. **Clean bars.** Production walks touch values since #2178 (`lib.bar_prints.touch_extremes`, rule `touch-extremes-v1`). The trades command accepts `--touch raw` only, so every study figure is still measured on bars production no longer reads as stored. The reconciliation counted 35 record rows that turn on a flagged bar; the size of the effect on the 3,592 production-rule trades is not measured.
2. **Sessions that open beyond the trigger.** Production's resolver never enters them, and `confirmed-close-v1` follows it (`lib/playbook_rules.py:158`). The record's simulator did enter them, and those 536 trades carried most of its later-period edge: mean ratchet R −0.043 (324 trades, 2017 to 2021), +0.329 (183, 2022 to 2025), +0.528 (29, 2026), as the record's simulator scored them on raw bars. Nothing in the repository can score that cohort.
3. **Blank cards.** A side with a trigger and no structural target is skipped as `no_targets`. The record's E13 filled those with the ATR guides (819 trades, +0.002 R, guide reached 44%) from scratch code.

Also open from #2180's review: the trades command reads a symbol's bar files before it looks at any map status (issue #2190).

## Non-goals

- No change to the brief, the resolver, the monitor or any stored row. `lib/playbook_rules.py` is still imported by the study commands only.
- No change to what `confirmed-close-v1`, `day-type-v1`, the stops or the exits return.
- No new stop, filter or exit rule, and no parameter search. Each experiment is one named variant against the baseline.
- No card change. What the card shows is Phase 3; this spec decides only whether the rates may be shown.
- The ten-minute status line (E-B) and the prior-month 50% cluster tracker (E-C) need their own inputs (intraminute indicators, the level legs) and get their own spec.
- E-A (the monitor against the confirmed-close entry) waits for the replayable-exits spec.
- No costs anywhere, by the owner's standing instruction.

## Design

### 1. Clean bars: `--touch touch-extremes-v1`

`touch_columns` gains the second source. For each session it calls `lib.bar_prints.touch_extremes` on the session's regular-session bars and takes `touch_high` and `touch_low` from it; `touch_flagged` is the session's flagged bar-sides. A stored session is whole, so the helper judges every bar; a session with an unjudged bar is refused by name. Fills still read the stored open and close, as production's resolver does.

The entry does not move: `confirmed-close-v1` reads closes and opens, so a flagged wick changes a trade only through what reads touches (the day-type filter, the stop and the exits).

Every table after this one is measured on clean bars. The raw run stays as the reconciliation's baseline and nothing else.

### 2. Opened-through sessions: entry rule `confirmed-close-any-open-v1`

The same group scan, fill, cutoff and stop inputs as `confirmed-close-v1`, without the first-bar check. The ledger gains `opened_through` so the cohort can be read out of either run. The other side of the same session is unaffected: the day-type filter reads touches, not whether the opposite side traded.

### 3. Blank cards: `--ladder guides-on-blank-v1`

A side with map targets keeps them. A side with none takes the map's ATR guides beyond its trigger in the trade's direction, nearest first, at most three, which is how the record's E13 built the blank-card ladder. `ladder_source` says which a row used. The default, `brief-v1`, is today's behaviour.

### 4. The frozen decision rules

Splits, fixed: 2017 to 2022 chooses, 2023 to 2025 and 2026 score, each alone. R is the ratchet exit's R under the structural stop, on clean bars. R per day counts a measured day with no trade as zero; a day with no map or no regular-session bars was not measured and is counted beside the figure, never inside it. A period with fewer trades than a rule requires is "not evaluable", which is never a pass.

**Rule 1, card rates (program E-D).** Bucket edges stay at 0.30 and 0.60 ATR of trigger-to-T1 distance. The card may show the three reach rates when, on the clean baseline: the buckets keep their order (near above middle above far) in all three periods; each bucket's 2023 to 2025 rate is within 10 points of its 2017 to 2022 rate, with at least 100 trades in each bucket in each of those two periods; and each bucket's 2026 rate is within 15 points of its 2017 to 2022 rate. If met, the card shows the pooled rate of all years with its count, labelled as conditional on entering. If not met, the card shows no rate. The program plan's wording, "only when the command's counts equal the record's", is replaced: the counts cannot be equal, because the record's simulator and production's rules differ in the five named ways the reconciliation lists.

**Rule 2, opened-through sessions.** The variant is a candidate only if the opened-through cohort's mean R is above zero in 2017 to 2022. A candidate goes to the owner as a proposal for a flagged resolver change only if, in both 2023 to 2025 and 2026, the cohort's mean R is above zero, the 2023 to 2025 cohort has at least 100 trades, and R per day with the cohort added is at or above the baseline's. Otherwise nothing changes, and the later periods are reported as an observation. The record already shows this cohort negative through 2021, so the expected outcome is "not a candidate"; the rule stands as written whichever way 2022 moves it.

**Rule 3, blank cards (program E-E).** No threshold decides anything: whatever the numbers, a guide on a blank card is labelled a guide, the structural T1 stays blank, and T1 stays the scored target. The run reports the blank-card cohort alone and the pooled figures per period, and `decisions.json` records that pooled R per day is or is not below the baseline's, which is the one fact the card's wording depends on.

`aggregate --decide` writes each rule's inputs, thresholds and outcome. The record gets the result as a dated addendum with the CSVs, on a docs branch after the implementation merges.

### 5. Issue #2190

The command builds the rows of non-tradable days from the maps first and reads a month's bars only when a day in it can be traded. A tradable day with no bar file still raises.

### 6. Capacity (CLAUDE.md rule 0)

- Volume: 14,016 side-rows over the pinned inputs, as on main; four runs.
- Velocity: no database, no network. The clean run adds one `touch_extremes` call a session (about 7,000 sessions).
- Wall-clock: the raw run took 110 seconds on main; the PR body reports each run.
- Cost: $0. No job, no schedule.

## Risks

- **Reading Rule 2 after the fact.** The later periods have been seen. The rule is written so that what was seen cannot pass it alone: the choice is made on 2017 to 2022.
- **Clean bars move a baseline people have quoted.** The addendum states the raw and clean figures side by side and the count of rows that moved.
- **Guides on blank cards read as targets.** Rule 3 fixes the label before the numbers exist.

## What was not checked

- Any clean-bar figure. No clean run exists yet.
- Whether 2022 alone turns the opened-through cohort positive in the choosing period.
