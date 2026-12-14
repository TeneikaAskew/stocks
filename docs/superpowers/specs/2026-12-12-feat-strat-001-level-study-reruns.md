---
feat_id: FEAT-STRAT-001
req_ids: [REQ-REPLAY-001, REQ-REPLAY-002, REQ-MODEL-001, REQ-DATA-001, REQ-DATA-003]
issues: []
site_source_notes: [DASHBOARD-01]
canvases: []
done_when:
  - "tests/gcp/test_playbook_rules.py passes for the new registry TRIGGER_RULES in lib/playbook_rules.py: brief-trigger-v1 returns the map's trigger and stop unchanged; nearest-any-v1 returns as trigger the level nearest the 09:25 reference strictly beyond it in the trade's direction and as stop the level nearest the reference strictly on the other side, over a level set merged at the cent; nearest-any-floored-v1 is the same with both levels strictly more than PARAMS['trigger_min_atr'] (0.10) ATR from the reference; nearest-structural-v1 is nearest-any-v1 with the trigger and the stop taken only from levels that carry a prior-period high, low or close name; a side with no level beyond the reference returns no_trigger, a side with none on the other side returns no_stop, and a level set given as unavailable returns guides_unavailable and never a trigger built without the guides; each rule is driven on written level lists, including two names at one cent, a level exactly at the reference and a level exactly 0.10 ATR from it"
  - "tests/gcp/test_playbook_rules.py passes for five ladder rules registered in LADDER_RULES: full-v1 (every level of the set strictly beyond the trigger in the trade's direction, nearest first, no cap on rungs), nearest-first-v1 (the nearest level of the set beyond the trigger, then the map's targets strictly beyond that rung; no_targets on a side the map gives no target), brief-plus-guides-v1 (the map's targets and the ATR guides beyond the trigger, merged at the cent, nearest first; no_targets on a side the map gives no target), brief-plus-mids-v1 (the map's targets and the midpoints of the prior day, prior week, prior month and premarket ranges beyond the trigger, at the cent, nearest first; no_targets on a side the map gives no target) and builder-unspaced-v1 (the map's targets_unspaced in the map's order; refused by name on a map without that key); the existing brief-v1 and guides-on-blank-v1 tests pass with no assertion changed; and exit_ratchet on a six-rung ladder moves the stop to the fill at the first rung and to rung k-1 at rung k"
  - "tests/scripts/test_level_study_trades.py passes for --trigger, --levels and the longer ladders: python -m scripts.analysis.level_study.trades takes --trigger (default brief-trigger-v1) and --levels map or map-and-extra (default map; map-and-extra refuses a map without an extra key); under a nearest-level trigger the entry, the opened_through column and the stop rule read the rule's trigger and stop, the day-type filter reads the opposite side's trigger under the same rule, and any ladder but full-v1 is refused by name; every row carries trigger_rule, level_set, trigger_names and ladder_rungs, and T1 to T3 hold the first three rungs with no T4 column; a default run's other columns equal the same run on main row for row (test_reconciles_with_record passes with its cause counts unchanged)"
  - "tests/scripts/test_level_study_trades.py passes for --reentry none (default), after-stop-v1 and after-losing-ratchet-v1: a side whose first attempt traded and ended as the gate names gets one more row with attempt 2 when a complete five-minute group whose closing bar is at or after the first attempt's ratchet exit bar closes strictly beyond the trigger, filled at the next bar's open, with the entry cutoff and the day-type filter applied at the second fill and the same stop rule, ladder and exits; never a third row; attempt is 1 on every other row; fixtures cover a first attempt stopped at its original stop (both gates add the row), one that touched T1 and then lost at the moved stop (only after-losing-ratchet-v1 adds it), a second close after the cutoff (no row) and a second fill after the opposite trigger printed (no row); with --reentry none the ledger equals the same run without the option; and ten_minute refuses a ledger holding an attempt 2 row by name"
  - "tests/scripts/test_level_study_aggregate.py::test_frozen_comparison passes: aggregate --compare BASELINE_TRADES evaluates the frozen rule of this spec's Design 5 from the two ledgers and writes comparison.json with every number each condition read, the threshold beside it, each condition's outcome and one overall outcome of 'candidate', 'not a candidate' or 'not evaluable' with the reason; it refuses two ledgers that differ in touch source, stop rule or measured sessions; the test drives each condition to each outcome on small written ledgers, including a period below its minimum sample ('not evaluable', never 'candidate'), a variant ahead in one scoring period only ('not a candidate') and a variant ahead in every period whose pooled paired difference is under 2.58 standard errors ('not a candidate'); aggregate --decide and its test pass unchanged"
  - "tests/scripts/test_level_study_trades.py::test_variants_reconcile_with_record passes when LEVEL_STUDY_MAPS and LEVEL_STUDY_BARS point at the pinned inputs of #2180, against committed fixtures cut from the record's archived output files (their sha256 in tests/fixtures/level_study/provenance.json): under --levels map-and-extra each nearest-level rule's trigger and stop and the full ladder's rung count equal the record's on every side the record lists, or the side is listed under a named cause; under confirmed-close-any-open-v1 on raw bars the nearest-first-v1, brief-plus-guides-v1 and brief-plus-mids-v1 runs give the record's ratchet R within 0.001 and its rungs reached on each of its 4,128 trades, or the row is reproduced by one of the test's named deviations; under after-losing-ratchet-v1 with the structural stop each of the record's 108 second attempts is reproduced (same entry minute, ratchet R within 0.001) or carries a named cause; the test asserts the count per cause and an unexplained row fails it"
  - "The PR body gives, from the code that merges, over the repository's own maps built from the 2026-12-08 export (map and bar hashes named): the two clean baselines; the ten comparisons of Design 5, each with its traded rows, first-rung reach, mean ratchet and hold R with standard errors, R per day in R and in ATR for 2017-2022, 2023-2025 and 2026, and its comparison.json verbatim; the three nearest-level triggers under five-minute-floored-v1 as observations; the full-v1 and builder-unspaced-v1 runs each split by whether the map gave the side a target; comparisons 1 to 5 over the pinned inputs of #2180 with --levels map and with --levels map-and-extra, beside the clean baseline over the same inputs; the count per cause from the reconciliation test; and each run's wall-clock"
  - "make test passes; gcp/premarket_playbook_resolver.py, gcp/signal_monitor.py, gcp/premarket_brief.py, lib/strat_levels.py, lib/bar_prints.py and scripts/analysis/level_study/maps.py are not in the PR's diff, and by AST lib/playbook_rules.py still reads no bar high or low; 02-FEATURE-CATALOG FEAT-STRAT-001 record shows Status and Last reviewed for this PR, 12-PR-ISSUE-TRACEABILITY lists it, docs/EXPERIMENT_REGISTRY.md's level study row names the new rule versions, 03-SITE-TRACEABILITY's implementation-source note for (FEAT-STRAT-001, DASHBOARD-01) carries the source identity with docs/review-evidence/site-source-snapshot.json verified, the branch run of python3 scripts/maintenance/docs_audit.py reports nothing that origin/main does not, and python3 scripts/gate/spec_gate.py --pr origin/main passes"
status: approved
supersedes: null
---

# The level study: E3, E8 and E13 rerun under production's rules, with the decision rule frozen first

Three of the record's conclusions were measured only by an archived scratch harness: keep the trigger (E3), keep the spaced ladder (E13), and add a re-entry after a losing first attempt (E8). This spec adds the rule variants and command options needed to rerun them from committed commands under production's entry, filter, stop and exits, and it writes the rule that judges each one before any run exists. Nothing in production changes. Every figure is price on the chart only. Every claim below was read on `origin/main` 0d8db113 or in the files named beside it.

Catalog row (`docs/product/02-FEATURE-CATALOG.md`, links removed):

> | FEAT-STRAT-001 | STRAT / levels | Candle classification, FTFC, structural levels | `/charts`, `/live` | via `lib/` | `strat_levels`, `strat_combo_results`, `level_param_policy`, `ticker_level_params` | Production but needs remediation | P0 | 1 | 5 | #866 #908 #907 #884 |

Requirements: REQ-REPLAY-001 and REQ-REPLAY-002 (evidence comes from a committed replay path, never a throwaway harness), REQ-MODEL-001 (a frozen validation set), REQ-DATA-001 (an unavailable input is never a default) and REQ-DATA-003 (every derived record carries its source and configuration).

## Problem

The record (`docs/research/2026-11-29-intraday-brief-level-study/README.md`) ran E3, E8, E11, E12 and E13 in a scratch harness over 4,128 trades. Its 2026-11-30 addendum found that 536 of those trades are sessions that open beyond the trigger, which production never enters, and that production's rules on the stored bars give 3,592 trades. The clean-bar baseline of the 2026-12-10 addendum is 3,591 trades on the record's pinned inputs. The study commands on main (`maps`, `trades`, `aggregate`, `ten_minute`, `clusters`) can score one trigger (the brief's), two ladders (`brief-v1`, `guides-on-blank-v1`) and one attempt a side. So three conclusions the delivery program treats as closed (`docs/plans/2026-11-30-level-study-delivery-program.md`, "this program does not reopen") rest on code that is not in the repository and on a cohort production does not trade:

- **E3, keep the trigger.** No command can move the trigger.
- **E13, keep the spaced ladder.** No command can lengthen a ladder on a side that already has targets.
- **E8, re-entry.** The record recommends it for the monitor from 108 second attempts under the structural stop. No command can take a second attempt.

### What the archived scripts did, and where the record's prose differs

Read in the archived harness (`wf/trigger_defs.py`, `wf/exp3.py`, `wf/agg3.py`; kept on branch `ccr-e0977f99-a442vm` under `docs/superpowers/spikes/2026-12-08-level-study-scratch-archive/`, not on main) and in its output files. The scripts were read, never run.

- **E3 level set.** Every `levels` entry of the census record, every `extra` entry and the ATR guides on both sides, rounded to the cent and merged. The parent-bar pair is in the set.
- **E3 variants.** Nearest-any: trigger is the nearest level strictly beyond the 09:25 reference; stop is the nearest level strictly on the other side of the reference; ladder is every level beyond the trigger, nearest first, with no cap. The 0.10 ATR variant applies the minimum distance to the trigger and to the stop. Nearest-structural restricts the trigger and the stop to prior-period high, low and close names; its ladder is still the full set. The fourth variant keeps the brief's trigger and stop with the full ladder.
- **E3 was not run under production's rules.** It applied no day-type filter. Its confirmed-close entry took opened-through sessions (2,490 of nearest-any's 10,100 confirmed entries). Under that entry it used the five-minute stop floored at 0.10 ATR; the variant's own level stop was used only with a touch entry. The record's "+0.006 to +0.020 R against +0.044" is the touch-entry range; the confirmed-entry rows read +0.014 to +0.019.
- **E8 gate.** The script re-enters after any first attempt whose ratchet R is below zero. Of the 108 second attempts, 78 follow a first attempt stopped at its original stop and 30 follow one that had already touched T1 and then lost a little at the moved stop (-0.146 to -0.005 R). The output marks T1 as reached on all 30 of those second attempts; why was not traced. The record's "53% reach T1, +0.34 R" is the 108 together; on the 78 it is 35% and +0.385 R (standard error 0.232), in 41, 28 and 9 trades over 2017-2022, 2023-2025 and 2026.
- **E8 entry.** The second attempt is the next complete five-minute group that closes beyond the trigger with its closing bar at or after the exit bar, filled at the next open. The filter is applied at the second fill. One re-entry at most.
- **E13 rows.** B adds the guides to the brief's targets, C adds the four range midpoints, and "nearest map level first" puts the nearest level of the full set ahead of the brief's targets. E11's row "nearest level as rung 1" (+0.034) is that same ladder counted over 4,947 trades including blank-card sides, beside a 4,128-trade baseline.
- **Not saved.** No archived script holds E12's sizing by stop width or E11's "book a third at the nearest level". Both were typed inline.

## Non-goals

- No change to the brief, the resolver, the monitor, any job, schema, API response, card or stored row. `lib/playbook_rules.py` is still imported by the study commands only.
- No change to what any existing rule returns. Every new rule is a new name; every new option defaults to today's behaviour.
- No change to the `maps` command (decision 1).
- **E11 is out.** Its two saved exits (exit on a re-cross, exit at noon) are exit rules the record scored below the ratchet it keeps (+0.052 and +0.036 against +0.064), one row is the nearest-first ladder this spec covers, and "book a third at the nearest level" has no saved definition to rerun.
- **E12 sizing is out.** It has no saved definition, and the ledger measures R on one unit of risk and holds no position size. E12's confirmation beyond the nearest level has a saved definition (2,525 trades, 46% reach T1, +0.061 R in the record) and could be written as an entry rule; it is left out to keep this spec to the three conclusions above (decision 6).
- The monitor's own fires against the confirmed close (E-A) and exit parity (E-F) are out. They read the replayable exits of #2230 and get their own spec.
- No other ticker. IWM, QQQ and SPY only.
- No parameter search. Each variant is one named rule with the record's parameters.

## Decisions for the owner

1. **The twelve levels the `maps` command does not write are not added first. The rerun is decided on the repository's own maps, and the record's pinned maps are run beside it with and without their `extra` levels.** The census carried 17 names under `extra`; twelve are absent from the repository's ledger (the current week, month, quarter and year highs and lows, the current quarter and year opens, the prior quarter and year opens). What it gives up: on the decision set the nearest-level rules see a smaller level set than the record's did. Measured on the record's own output, the nearest-any trigger is a level only those twelve carry on 321 of 14,014 sides (2.3%), 300 of 13,992 (2.1%) with the 0.10 ATR minimum, and on none for nearest-structural. The full ladder loses rungs too; how many was not counted. What it buys: the decision is made on what committed commands build and on the levels production's builder emits at 09:25, so a candidate would be a change production could make. The alternative is to add the twelve to `maps` under its own spec and decide after it. That needs a production function for them or an exception to the `maps` contract (production functions only, enforced by AST), and it would give the nearest-level rules the record's level set on every session.
2. **Re-entry is judged after a first attempt that ended at its original stop.** That is what "a losing first attempt" says and what a monitor rule would be. The record's script also re-entered after a first attempt that had touched T1 and then lost at the moved stop; that gate is built only so the record's 108 rows can be reconciled. The alternative is to judge the script's gate, which carries 30 second attempts whose first attempt had already touched T1.
3. **Re-entry is judged twice: under the structural stop against the structural baseline, and under the five-minute stop against the five-minute baseline.** The record's structural sample is 78 second attempts in ten years, 28 of them in 2023-2025, which is below this spec's minimum of 100; under the five-minute stop it had 991 after a full stop. The structural comparison is expected to come back "not evaluable". The alternative is the structural stop alone, which most likely answers nothing.
4. **Five ladders are rerun: the full ladder, the record's three E13 rows, and the builder's own ladder at spacing 0.** The last one is not in the record; the `maps` ledger already writes it as `targets_unspaced`, and it is the one denser ladder production could ship by changing a parameter. The alternative is the full ladder alone, the extreme case. The threshold in decision 5 is set for ten comparisons either way.
5. **A variant is a candidate only if it beats the clean baseline on R per day (in R and in ATR) and is no worse on R per trade in all three periods, and its pooled out-of-sample gain is at least 2.58 standard errors above zero.** The variants spec's opened-through rule was met on a first period whose mean was a quarter of a standard error above zero; the standard-error condition is there so that cannot happen again. The alternative is R per day alone with R per trade reported, which lets a rule through that trades more often for less on each trade.
6. **E11 and E12 stay out of this spec.** The alternative is a second spec for E12's confirmation beyond the nearest level, the one part of the two with a saved definition.

## Approaches considered

- **Trigger variants as a `maps` option.** Refused by the code: `tests/scripts/test_level_study_maps.py::test_production_functions_only` allows `maps.py` to call production functions only, with no arithmetic, `min`, `max` or `round` on a price, and choosing the nearest level is exactly that. A `maps` option also could not be run over the record's pinned maps, which are a frozen file.
- **Trigger variants as a rule in `lib/playbook_rules.py`, chosen on the `trades` side. Chosen.** The maps ledger already carries the reference, the ATR, the levels and the guides, so the rule is a pure function of one record, it runs over the repository's maps and the record's alike, and it is tested like the other rules.
- **Re-entry as a new entry rule.** An entry rule returns one entry and does not know how the first trade ended. Re-entry is a second pass of the same entry, filter, stop, ladder and exits, so it is a `trades` option that adds a row.
- **Rerunning the archived harness with the filter added.** Forbidden by CLAUDE.md 3.6 and REQ-REPLAY-001, and it would not be production's rules.

## Design

### 1. Inputs and the level set

Two input sets, named in every manifest by hash.

- **Decision set.** The repository's own maps, built by `python -m scripts.analysis.level_study.maps` from the 2026-12-08 one-minute export, sessions through 2026-12-07 (sha256 `98cb260f51b91ab60d05c2ef7779acbce1445a9cdf6d315859b550c47485e93b` IWM, `643f8406150d9311cb9f18e1e9a9170a4991c600d19343b8ba89fcebc3018342` QQQ, `5c90fcb7dc834c32610980e919cfcf6518ffe144648e7e4f463168d3a3de5fe5` SPY; bars: 435 monthly files, sha256 of the sorted `sha256sum *.parquet` listing `ecd520e9738966d64c3732a6e0a9005ddf0ef5e54bbf13abe228e2808d8a1fef`). On main at 0d8db113 the clean baseline over it is 14,976 side-rows and 3,609 trades:

  | Period | Trades | Mean ratchet R (SE) | Measured ticker-days | R per day |
  |---|---|---|---|---|
  | 2017-2022 | 2,077 | +0.044 (0.027) | 4,122 | +0.022 |
  | 2023-2025 | 1,155 | +0.074 (0.034) | 2,220 | +0.039 |
  | 2026 | 377 | +0.087 (0.062) | 702 | +0.047 |

- **Reconciliation set.** The pinned inputs of #2180 (the record's census maps, 14,016 side-rows, with `extra`). It decides nothing. It is where the record's figures can be reproduced and where the twelve levels can be valued.

`trades --levels` says which levels a rule may read: `map` (the map's `levels` and its guides on both sides; the default) or `map-and-extra` (also the map's `extra` entries; a map without that key is refused by name). The level set is built once per session as (name, price) pairs, rounded to the cent and merged, with the names kept; the parent-bar pair is in it, as in the record's script. A session whose guides are not ok in both directions has no level set: a rule that needs one returns `guides_unavailable`, and the side is skipped under that reason. On the decision set that is 279 sessions from 2017-01-03 to 2017-06-09 (`insufficient_history`); for a rule that reads the level set or the guides they are measured days without a trade, which counts against that variant in the choosing period only. A default run reads none of this.

### 2. Trigger rules: `TRIGGER_RULES` and `trades --trigger`

A trigger rule takes the side, the reference, the ATR, the level set and the map's own trigger and stop, and returns a rule name, a status, a trigger, a stop and the names at the trigger.

| Rule | Trigger | Stop |
|---|---|---|
| `brief-trigger-v1` (default) | the map's | the map's |
| `nearest-any-v1` | nearest level strictly beyond the reference in the trade's direction | nearest level strictly on the other side of the reference |
| `nearest-any-floored-v1` | the same, among levels strictly more than `PARAMS['trigger_min_atr']` (0.10) ATR beyond the reference | the same, among levels strictly more than 0.10 ATR on the other side |
| `nearest-structural-v1` | nearest-any among levels carrying a prior day, week, month, quarter or year high, low or close name (a name that begins P and ends H, L or C, the premarket pair excluded) | the same on the other side |

Statuses: `ok`; `no_trigger` (no level beyond the reference, or the map has none under the default); `no_stop` (no level on the other side); `guides_unavailable`. The stop is the record's: the nearest level on the other side of the reference, by the same predicate and the same minimum distance as the trigger. For a CALL it is therefore the PUT side's trigger under the same rule, and the reverse.

How the other rules read it, with nothing in them changed:

- **Entry.** `confirmed-close-v1` on the rule's trigger. `opened_through` is measured against it.
- **Filter.** `day-type-v1` reads the opposite side's trigger under the same trigger rule.
- **Stop.** `structural-v1` takes the rule's stop where it took the brief's, unchanged and with no floor, as production's structural stop has none. A fill at or beyond it is `fill_beyond_stop`.
- **Ladder.** A nearest-level trigger requires `--ladder full-v1`; any other ladder is refused by name, because the brief's targets were built from the brief's trigger.
- **Exits.** The three exit rules walk the ladder as they do today. `_walk` already takes a ladder of any length.

The ledger's `trigger` and `brief_stop` columns hold what the trigger rule returned, and `trigger_rule`, `level_set` and `trigger_names` say where they came from.

### 3. Ladder rules

The ladder signature gains the level set as a keyword; the two existing rules ignore it.

| Rule | Ladder | Blank side (no map target) |
|---|---|---|
| `full-v1` | every level of the set strictly beyond the trigger, nearest first, no cap | traded when a level lies beyond the trigger, as the record's variant did |
| `nearest-first-v1` | the nearest level of the set beyond the trigger, then the map's targets strictly beyond it | `no_targets` |
| `brief-plus-guides-v1` | the map's targets and the guides beyond the trigger, merged at the cent, nearest first | `no_targets` |
| `brief-plus-mids-v1` | the map's targets and the midpoints of the prior day, week and month ranges and of the premarket range beyond the trigger, at the cent, nearest first | `no_targets` |
| `builder-unspaced-v1` | the map's `targets_unspaced`, in the map's order | traded when `targets_unspaced` holds a rung; `no_targets` when it is empty |

A midpoint whose high or low the map does not carry is left out and counted in the manifest; it is never estimated. `builder-unspaced-v1` refuses a map without `targets_unspaced` by name, so it runs on the decision set only. There, of 13,511 sides with a trigger, the brief's ladder is blank on 2,176 and the unspaced ladder on 1,155; the two differ on 10,028 sides and never hold more than three rungs. The ledger keeps `T1` to `T3` (the first three rungs) and adds `ladder_rungs`; `max_rung` already counts every rung touched. Because `full-v1` and `builder-unspaced-v1` trade sides the brief leaves blank, each of those two runs is also reported split by whether the map gave the side a target, so the denser ladder and the blank cards can be read apart.

### 4. Re-entry: `trades --reentry`

`none` (default), `after-stop-v1`, `after-losing-ratchet-v1`. One function with the gate as a parameter, as `_confirmed_close` takes `opening_gap`.

- **Gate.** `after-stop-v1`: the first attempt traded and its ratchet exit reason is `stop`, the original stop. T1 was not touched before it, so the first attempt ends at the same bar and the same loss under all three exits. `after-losing-ratchet-v1`: the first attempt traded and its ratchet R is below zero, the record's script.
- **Second attempt.** The first complete five-minute group whose closing bar is at or after the first attempt's ratchet exit bar and whose close is strictly beyond the trigger, filled at the next bar's open. The entry cutoff and the day-type filter are applied at the second fill. Same trigger, stop rule, ladder and exits. At most one re-entry a side.
- **Refused second attempts.** A second attempt the cutoff or the filter refuses writes no row; the manifest counts them by reason.
- **Ledger.** The second attempt is one more row for the same side with `attempt` 2 and `reentry_rule`; every other row has `attempt` 1 and is the row a run without the option writes. `aggregate` counts a second attempt as a trade of its day. `ten_minute` describes a side's first ten minutes and refuses a ledger with an attempt 2 row by name.

### 5. The frozen decision rule

Written here before any run, and evaluated mechanically by `aggregate --compare BASELINE_TRADES`, which writes `comparison.json`. `aggregate --decide` and the variants spec's three rules are untouched.

**Fixed for every comparison.** Decision set only. Periods: 2017-2022 chooses; 2023-2025 and 2026 score, each alone. Bars: `--touch touch-extremes-v1`. Unit: the ratchet exit's R. The baseline is `brief-trigger-v1`, `confirmed-close-v1`, `day-type-v1`, `brief-v1`, no re-entry, under the stop rule of the comparison. A variant replaces exactly one of those, except that a nearest-level trigger brings `full-v1` with it. R per day is the sum of R over traded rows divided by measured ticker-days, a measured day with no trade counting as zero. R per trade is the mean over traded rows.

**The ten comparisons.**

| # | Experiment | Variant | Stop |
|---|---|---|---|
| 1 | E3 | `nearest-any-v1` with `full-v1` | `structural-v1` |
| 2 | E3 | `nearest-any-floored-v1` with `full-v1` | `structural-v1` |
| 3 | E3 | `nearest-structural-v1` with `full-v1` | `structural-v1` |
| 4 | E3, E13 | `full-v1` under the brief's trigger | `structural-v1` |
| 5 | E13 | `nearest-first-v1` | `structural-v1` |
| 6 | E13 | `brief-plus-guides-v1` | `structural-v1` |
| 7 | E13 | `brief-plus-mids-v1` | `structural-v1` |
| 8 | E13 | `builder-unspaced-v1` | `structural-v1` |
| 9 | E8 | `after-stop-v1` | `structural-v1` |
| 10 | E8 | `after-stop-v1` | `five-minute-floored-v1`, against the baseline under that stop |

Comparison 10 leaves the structural-stop unit, for the reason in decision 3: the structural stop is expected to yield too few second attempts to judge, and both ledgers of the comparison share the one stop rule, so the unit is the same on both sides of it.

**A variant is a candidate when all five hold.**

1. In 2017-2022 its R per day is above the baseline's and its R per trade is at or above the baseline's.
2. In 2023-2025 the same.
3. In 2026 the same.
4. Over the session dates of 2023-01-01 on, the difference in ratchet R per date (the three tickers summed, variant minus baseline) has a mean at least 2.58 standard errors above zero. That is a one-sided 5% chance shared across the ten comparisons, and it stays 2.58 if the owner removes some.
5. In each of the three periods its R per day measured as price move in ATR (each trade's R times its risk in ATR) is above the baseline's. A nearest-level trigger changes the stop and so the size of one R; this condition keeps a tighter stop from passing as a better trade.

**Minimum sample.** At least 100 traded rows of the variant in 2017-2022 and in 2023-2025 and at least 30 in 2026. For comparisons 9 and 10 the count is of attempt 2 rows. A comparison below a minimum, or between two ledgers that differ in touch source, stop rule or measured sessions, is "not evaluable".

**What each outcome means.**

- **Candidate.** The variant goes to the owner as a proposal: its own spec for a flagged production change, which the owner may decline. Nothing ships from this spec.
- **Not a candidate.** For comparisons 1 to 8 the record's conclusion (keep the trigger, keep the spaced ladder) stands, now measured under production's rules. For 9 and 10 the record's recommendation of re-entry for the monitor is withdrawn as not supported under production's rules.
- **Not evaluable.** Never a pass and never a finding. The addendum states the sample, and for 9 and 10 the recommendation is marked as not established.

Ten comparisons are made, no others, and no variant is retuned after its run. A variant ahead in one scoring period and behind in the other is not a candidate, whatever the size of the one. The three nearest-level triggers are also run under `five-minute-floored-v1`, the stop the record's confirmed-entry rows used, and reported as observations that decide nothing. The record gets the result as a dated addendum with `comparison.json` and the tables, on a docs branch after the implementation merges.

### 6. Reconciliation with the record

Over the reconciliation set, env-gated like `test_reconciles_with_record`, against committed fixtures cut from the record's archived output files (`trigdefs-clean-min0.10-<T>.csv`, `exp3-struct-ladders2-<T>.csv`, `exp3-struct-reentry-<T>.csv`; inside `level-study-session-scratch-2026-12-08.tar.gz`, sha256 `130c345d779af4a37fa24c0b8f0a45f8564c07f6d4a61b4102633b6a6bd33cf7`, which the archive's README places under `gs://adept-mountain-474619-d4-trading-data/research-archive/2026-12-08-level-study-session/`).

- **E3 prices, expected to reproduce.** Under `--levels map-and-extra`, each nearest-level rule's trigger and stop and the full ladder's rung count equal the record's on every side it lists. A side that differs must carry a named cause; an unexplained side fails.
- **E13 ladders, expected to reproduce row for row.** Under `confirmed-close-any-open-v1` on raw bars, `nearest-first-v1`, `brief-plus-guides-v1` and `brief-plus-mids-v1` give the record's ratchet R within 0.001 and its rungs reached on each of its 4,128 trades, or the row is reproduced by one of the named deviations `test_reconciles_with_record` already holds (half-day close, floored structural stop, flagged bar, bar-index entry minute). The record's aggregates for those rows (+0.041, +0.062, +0.027) then follow.
- **E8 second attempts, expected to reproduce row for row.** Under `after-losing-ratchet-v1`, `confirmed-close-any-open-v1` and `structural-v1`, each of the record's 108 second attempts is reproduced (same entry minute, ratchet R within 0.001) or carries a named cause. Rows the command adds that the record lacks are listed with their cause.
- **E3's R figures are not expected to reproduce, and no test asks for it.** The record's E3 applied no day-type filter, entered opened-through sessions, and under its confirmed entry used the five-minute stop instead of the variant's level stop. Rebuilding those three deviations would rebuild the harness. The prices above are what ties the new rules to the record's variants.
- **No figure on the decision set is expected to equal the record's.** The maps differ (no `extra`, 14,976 side-rows against 14,016), the rules are production's, and the bars are clean. Comparisons 1 to 5 are also run over the reconciliation set under production's rules, with `--levels map` and with `--levels map-and-extra`, beside the clean baseline over the same inputs, so the size of each difference can be read.

### 7. Capacity (CLAUDE.md rule 0)

- Volume: 14,976 side-rows on the decision set and 14,016 on the reconciliation set, as on main. A re-entry run adds one row for each second attempt.
- Velocity: no database, no network, no job. Local commands over local files. A level-set rule adds one merge of about 30 prices a session.
- Wall-clock: one `trades` run over ten years of three tickers took 101.3 s (structural stop) and 100.8 s (five-minute stop) on this machine on 2026-12-11, read from the two run manifests. About 15 runs on each set, so under an hour in all at that rate. No run of a new rule has been timed; the PR body reports each run's wall-clock from its manifest.
- Cloud spend: $0. No job, no schedule, nothing deployed.

## Risks

- **A tight level stop makes a large R.** Under `nearest-any-v1` the stop can sit a few cents from the fill, and `structural-v1` has no floor. Condition 5 measures the same trades in ATR, condition 4 charges the variance, and the floored variant and the five-minute-stop observations show the same trigger with a stop of ordinary width.
- **Reading the rule after the fact.** The record's figures for these variants have been seen. The rule is written so that what was seen cannot pass it alone: every period must agree, on two measures, and the pooled gain must clear ten comparisons' worth of chance.
- **A reconciliation that cannot be closed.** If rows stay unexplained, the test fails and the PR says which; the decision-set comparisons do not depend on it.
- **Second rows for one side.** A reader that assumed one row a side would double count. `attempt` is on every row, `aggregate` is tested with it and `ten_minute` refuses it.
- **A default run that moved.** Every new option defaults to today's rule, and `test_reconciles_with_record` must pass with its cause counts unchanged.

## What was not checked

- Any figure from the new rules. None exists; the rules are not written.
- Whether every row of the three reconciliations can be explained by the named causes.
- How many second attempts production's rules yield under either stop. The counts above are the record's, with opened-through sessions in them.
- How many rungs the full ladder loses without the twelve levels, and how the trigger share (2.3%) would read on the repository's maps, whose builder levels were not compared with the census's side by side.
- Why `targets_unspaced` differs from the brief's targets on the sides where it does. The counts in Design 3 were read from the maps; the builder's code path at spacing 0 was not traced.
- Whether a level in the record's set ever sits within its 1e-9 tolerance of the 0.10 ATR line, which is the one place the floored rule's "strictly more than" could differ from the script.
- The archive in cloud storage. The local copy's sha256 matches the figure the archive's README gives; the stored object was not read. No GCP call was made for this spec.
- The 100-second timing was read from the run manifests of 2026-12-11, not measured again.
