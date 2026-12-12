---
feat_id: FEAT-STRAT-001
spec: docs/superpowers/specs/2026-12-12-feat-strat-001-level-study-reruns.md
branch: feature/feat-strat-001-level-study-reruns
pr: 2239
status: ready
---

# The level study: E3, E8 and E13 rerun under production's rules, with the decision rule frozen first: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
> Every task cites a spec section and the done_when item it advances. done_when items are numbered from 0 in the order of the spec's frontmatter: [0] trigger rules, [1] ladder rules, [2] `--trigger`, `--levels` and the longer ladders on the trades command, [3] `--reentry`, [4] `aggregate --compare`, [5] the reconciliation with the record, [6] the PR body's runs, [7] make test, the untouched files, the records and the gate.

**Goal:** Four trigger rules, five more ladder rules and a re-entry option for the level study's trades command, an `aggregate --compare` that evaluates the spec's frozen decision rule and writes `comparison.json`, a reconciliation of the new rules with the record's archived outputs, and the ten decision runs with their tables in the PR body. Nothing in production changes.

**Architecture:** `lib/playbook_rules.py` gains the level set (a merged, cent-rounded list of named prices), the registry `TRIGGER_RULES`, five entries in `LADDER_RULES` and one re-entry function; every rule stays a pure versioned function that reads no bar high or low, and no production module imports the file. `scripts/analysis/level_study/trades.py` assembles the level set from one map record, asks the trigger rule for the trigger and the stop of both sides, runs the unchanged entry, filter, stop and exit rules on them, and writes one more row for a second attempt. `scripts/analysis/level_study/aggregate.py` reads two ledgers and writes `comparison.json`. `scripts/analysis/level_study/ten_minute.py` refuses a ledger with a second attempt. `maps.py` is not touched.

**Tech Stack:** Python, numpy, pandas, pyarrow (parquet bars), argparse, pytest.

**Spec:** docs/superpowers/specs/2026-12-12-feat-strat-001-level-study-reruns.md (status approved; the owner approved its six decisions as written on 2026-12-12). Read on branch `docs/spec-feat-strat-001-level-study-reruns` at 73e242458. It is not on main yet (origin/main is 0d8db1133).

## Before Task 1

- [ ] The spec is on `main`. If it is not, stop: the gate reads the spec from the tree and the feature branch must start from a main that holds it.
- [ ] `git fetch origin && git checkout -b feature/feat-strat-001-level-study-reruns origin/main`
- [ ] Copy this file to `docs/superpowers/plans/2026-12-12-feat-strat-001-level-study-reruns.md` and commit it first: `docs(plan): add the level study reruns plan`. The gate finds the plan by its `branch:` line and authorizes code only while `status: ready`.
- [ ] Run: `python -m pytest tests/gcp/test_playbook_rules.py tests/scripts/test_level_study_trades.py tests/scripts/test_level_study_aggregate.py tests/scripts/test_level_study_ten_minute.py tests/scripts/test_level_study_maps.py -q` (expect PASS, with the input-gated tests SKIPPED and saying so). This is the baseline every later task is held to.

## Global constraints

- **Not in the diff (done_when[7]):** `gcp/premarket_playbook_resolver.py`, `gcp/signal_monitor.py`, `gcp/premarket_brief.py`, `lib/strat_levels.py`, `lib/bar_prints.py`, `scripts/analysis/level_study/maps.py`. `tests/gcp/test_playbook_rules.py::test_rules_module_is_import_only` also holds `tests/gcp/test_premarket_playbook_resolver.py` to origin/main and forbids any `gcp/*.py`, `scripts/replay_signal_monitor.py` or `lib/strat_levels.py` mention of `playbook_rules`. `scripts/analysis/level_study/clusters.py` is not edited either (it has its own level set, with other members; see Task 4).
- **No change to what any existing rule returns** (spec, Non-goals). Every new rule is a new name. Every new option defaults to today's behaviour. A default run writes main's columns in main's order with main's values, row for row, and the new columns after them.
- **Existing tests.** Every existing assertion stays as written, with two exceptions that the new registrations and the new columns force, listed under "Open points the spec does not settle" (points 1 and 2): one registry-set assertion in `TestLadders`, and the three column-list assertions in `tests/scripts/test_level_study_trades.py`. No assertion about a value any existing rule returns changes. `test_reconciles_with_record` passes with its cause counts unchanged. `aggregate --decide` and `test_frozen_decisions` pass unchanged.
- **AST guards.** `tests/gcp/test_playbook_rules.py::test_touch_source` fails on any attribute `.high` or `.low`, any string constant `"high"` or `"low"`, and any variable named `high` or `low` inside a function of `lib/playbook_rules.py`. Name range ends `top` and `bottom`. `tests/scripts/test_level_study_maps.py::test_production_functions_only` covers `maps.py` and `reconcile_census.py` only; neither is edited.
- **CLAUDE.md 3.7.** A side that is not traded stays on the ledger with its reason. An unavailable value is NaN in a CSV and null in a JSON file, never 0. A level set that cannot be built is `guides_unavailable`, never a set built without the guides. A midpoint whose range end the map does not carry is left out and counted, never estimated. `comparison.json` is written with `allow_nan=False`.
- **CLAUDE.md 3.6.** Every figure in the PR body comes from this branch's committed commands. The archived scripts (`trigger_defs.py`, `ratchet2.py`, `exp3.py`, `legs.py`, `wf_ladder.py`, `agg3.py`) are never run and no step of this plan runs them. The reconciliation fixtures are cut from their saved output files only.
- **No parameter search and no retuning.** The thresholds of the frozen rule are module constants; a changed value is a new spec. No variant is rerun with a changed parameter after its run.
- **Price on the chart only.** No cost, fee or slippage modelling anywhere, in code, tests, tables or prose. R on one unit of risk; no position size.
- **Text.** No em dashes and no en dashes in any file this plan creates or edits (code, tests, fixtures, docs, PR body). Commit messages are conventional (`type(scope): description`), imperative, 72 characters or fewer in the subject, and carry no AI attribution of any kind: no co-author trailer, no session link, no generated-by line.
- **Git.** One branch, one PR. Never push to main, never force-push. Review cap: two rounds.
- **No GCP call is needed by any task.** Everything reads local files.

### Hazards

- **Wall-clock flaky gate tests (issue #2030).** Some gate tests time out on a loaded machine. `make test` runs with `-x`, so one flaky failure stops the run. Rerun the one failing test alone before treating it as a regression. Do not edit a gate test or any gate file in this PR (gate files need their own red-team pass).
- **CI.** `Run Tests` takes about 45 minutes. Do not push to see whether tests pass: run the task's own pytest command locally, and push when a task group is green.
- **Local full suite.** `make test` takes about 40 minutes. Run it once, in Task 15, in the background with a timeout of at least 60 minutes. Tasks 1 to 10 run only the files they name.
- **Shell state does not persist between tool calls.** Every command block that uses the path variables of Tasks 11 to 13 restates them.
- **The scratchpad can be cleared.** The run outputs of Tasks 11 to 13 live under the scratchpad. The PR body records each ledger's sha256 and each manifest's command line, so a cleared scratchpad costs a rerun and not the evidence.
- **Memory of one trades run was not measured.** Run at most two trades runs at a time.

## Review focus

Five input classes that the spec's wording alone would leave untested. Each has a test in the task that owns it.

1. **A level on a line in decimal and off it in binary.** `250.33 - 250.00` is `0.3300000000000125` in floats and `0.10 * 3.30` is `0.33` (both printed by Python on 2026-12-12): a bare `>` puts a level that is exactly 0.10 ATR away on the far side of the line. Task 1 (`test_floored_leaves_out_a_level_exactly_trigger_min_atr_from_the_reference`) and Task 2 (a level at the trigger's own cent is not a rung).
2. **A map price that is not at a cent.** 1,880 of 22,665 map targets on the decision set and 694 triggers are not at a cent (read from the maps). Task 1 (`brief-trigger-v1` returns such a price unchanged) and Task 3 (a map target keeps the map's price when a guide or midpoint shares its cent).
3. **Guides unavailable in one direction only.** Neither input set holds such a session (the decision set has 279 with both directions `insufficient_history`), so only a written record can cover it. Task 4 (`test_level_set_is_unavailable_when_either_direction_of_guides_is_not_ok`).
4. **A first attempt that exits inside a five-minute group, on a group's closing bar, or on the session's last bar.** Task 6 (three tests of the same names).
5. **Two ledgers with the same count of measured sessions and different sessions, and a date traded in one ledger only.** Task 8 (`not evaluable` for the first; a zero for the missing side of the pair in the second).

## The frozen decision rule, as `aggregate --compare` computes it

Quoted from the spec (Design 5), then made exact. Where this section adds a detail the spec does not give, the detail is listed under "Open points the spec does not settle".

> **Fixed for every comparison.** Decision set only. Periods: 2017-2022 chooses; 2023-2025 and 2026 score, each alone. Bars: `--touch touch-extremes-v1`. Unit: the ratchet exit's R. The baseline is `brief-trigger-v1`, `confirmed-close-v1`, `day-type-v1`, `brief-v1`, no re-entry, under the stop rule of the comparison. A variant replaces exactly one of those, except that a nearest-level trigger brings `full-v1` with it. R per day is the sum of R over traded rows divided by measured ticker-days, a measured day with no trade counting as zero. R per trade is the mean over traded rows.

> **A variant is a candidate when all five hold.**
> 1. In 2017-2022 its R per day is above the baseline's and its R per trade is at or above the baseline's.
> 2. In 2023-2025 the same.
> 3. In 2026 the same.
> 4. Over the session dates of 2023-01-01 on, the difference in ratchet R per date (the three tickers summed, variant minus baseline) has a mean at least 2.58 standard errors above zero.
> 5. In each of the three periods its R per day measured as price move in ATR (each trade's R times its risk in ATR) is above the baseline's.

> **Minimum sample.** At least 100 traded rows of the variant in 2017-2022 and in 2023-2025 and at least 30 in 2026. For comparisons 9 and 10 the count is of attempt 2 rows. A comparison below a minimum, or between two ledgers that differ in touch source, stop rule or measured sessions, is "not evaluable".

**Inputs.** The variant ledger is `--trades`; the baseline ledger is `--compare BASELINE_TRADES`. Both are read as `aggregate` reads a ledger today (`dtype={"day": str}`).

**Rows.** A traded row is a row `traded_rows(ledger)` returns, every attempt included. The unit is the column `ratchet_r`. A ledger without `ratchet_r`, `risk_atr`, `n_bars`, `trigger_rule`, `level_set`, `ladder_rule`, `reentry_rule` or `attempt`, or with a traded row whose `ratchet_r` or `risk_atr` is NaN, is refused with a ValueError that names the ledger and the column: such a file is not a ledger of this branch, and no number is read from it.

**Ticker-days.** `sessions(ledger)` as on main; a measured ticker-day is one of kind `measured`. Periods are `DECISION_PERIODS` (`2017-2022`, `2023-2025`, `2026`), by the year of `day`.

**Per ledger and period** (the `periods` block of `comparison.json`):

| Key | Definition |
|---|---|
| `traded_rows` | traded rows whose year is in the period |
| `sum_r` | sum of `ratchet_r` over them |
| `measured_ticker_days` | measured (symbol, day) pairs whose year is in the period |
| `r_per_day` | `sum_r / measured_ticker_days`; null when there is no measured ticker-day. Taken from `_per_day`, the function `r_per_day.csv` is written from, so the two agree |
| `r_per_trade` | `sum_r / traded_rows`; null when there is no traded row |
| `sum_r_atr` | sum of `ratchet_r * risk_atr` over the traded rows |
| `r_atr_per_day` | `sum_r_atr / measured_ticker_days`; null when there is no measured ticker-day |
| `attempt_2_rows` | traded rows of the period with `attempt` 2 |

Sums are pandas sums in ledger row order. No number is rounded before it is compared or written.

**Comparable ledgers.** The comparison is `not evaluable`, with every problem named in `reason`, when any of these fails:

1. Each ledger's `touch_source` is the one value `touch-extremes-v1`.
2. Each ledger's `stop_rule` is one value and the two are equal.
3. The two ledgers hold the same set of measured (symbol, day) pairs. The reason gives each ledger's count and up to five pairs found in one only.
4. Each ledger's `entry_rule` is `confirmed-close-v1`, its `filter_rule` is `day-type-v1` and its `level_set` is `map`.
5. The baseline's `trigger_rule` is `brief-trigger-v1`, its `ladder_rule` is `brief-v1`, its `reentry_rule` is `none` and it holds no row with `attempt` other than 1.
6. The variant's (`trigger_rule`, `ladder_rule`, `reentry_rule`, `stop_rule`) is one row of this table. `comparison.json` names the number it matched, or null.

| # | trigger_rule | ladder_rule | reentry_rule | stop_rule |
|---|---|---|---|---|
| 1 | nearest-any-v1 | full-v1 | none | structural-v1 |
| 2 | nearest-any-floored-v1 | full-v1 | none | structural-v1 |
| 3 | nearest-structural-v1 | full-v1 | none | structural-v1 |
| 4 | brief-trigger-v1 | full-v1 | none | structural-v1 |
| 5 | brief-trigger-v1 | nearest-first-v1 | none | structural-v1 |
| 6 | brief-trigger-v1 | brief-plus-guides-v1 | none | structural-v1 |
| 7 | brief-trigger-v1 | brief-plus-mids-v1 | none | structural-v1 |
| 8 | brief-trigger-v1 | builder-unspaced-v1 | none | structural-v1 |
| 9 | brief-trigger-v1 | brief-v1 | after-stop-v1 | structural-v1 |
| 10 | brief-trigger-v1 | brief-v1 | after-stop-v1 | five-minute-floored-v1 |

**Minimum sample.** Counted on the variant: `traded_rows` for comparisons 1 to 8 and `attempt_2_rows` for 9 and 10. Thresholds `COMPARE_MIN_ROWS = {"2017-2022": 100, "2023-2025": 100, "2026": 30}`, each compared with `>=`. A period below its threshold makes the comparison `not evaluable`.

**Conditions 1, 2 and 3** (one per period, in the order 2017-2022, 2023-2025, 2026). Two checks: variant `r_per_day` `>` baseline `r_per_day`, and variant `r_per_trade` `>=` baseline `r_per_trade`. Both are exact float comparisons with no tolerance (`_COMPARE` on main gives `>` and `>=` none). The condition is `met` when both hold, `not met` when either fails, and `not evaluable` when either number is null.

**Condition 4.** `D` is the sorted set of `day` values, from `2023-01-01` on with no upper bound, on which at least one ticker-day is measured (the two ledgers agree on that set, or the comparison is already not evaluable). For each date `d` in `D`: `v_d` is the sum of `ratchet_r` over the variant's traded rows of that date, the three tickers and every attempt together, and 0.0 when it has none; `b_d` the same for the baseline; `x_d = v_d - b_d`. Then `n = len(D)`, and `(n, mean, se) = study_common.mean_se(x)`: the mean of `x`, and the sample standard deviation (`ddof=1`) over the square root of `n`. `COMPARE_Z = 2.58`. Two checks: `mean >= COMPARE_Z * se` and `mean > 0`. The condition is `met` when both hold, `not met` when either fails, and `not evaluable` when `n < 2` (the standard error is null). `comparison.json` gives `from`, `dates`, `mean`, `sd` (`se` times the square root of `n`), `se`, `z` and the threshold `z * se`.

**Condition 5.** Three checks, one per period: variant `r_atr_per_day` `>` baseline `r_atr_per_day`. `met` when all three hold, `not met` when any fails, `not evaluable` when any number is null.

**Overall outcome**, in this order:

1. `not evaluable` when the ledgers are not comparable, when a minimum is not reached, or when any condition is `not evaluable`. The reason names each cause. A comparison that is not evaluable is never reported as failing a condition, whatever the conditions read.
2. `candidate` when all five conditions are `met`.
3. `not a candidate` otherwise. The reason names each condition that is `not met`.

The three strings are exactly `candidate`, `not a candidate` and `not evaluable`. Condition outcomes are exactly `met`, `not met` and `not evaluable` (the constants `MET`, `NOT_MET`, `NOT_EVALUABLE` already on main).

**`comparison.json`** (keys in this order; every check is the dict `_check` returns on main, with `period` beside it where it has one):

```
rule                "level-study-reruns-compare-v1"
spec                "docs/superpowers/specs/2026-12-12-feat-strat-001-level-study-reruns.md"
unit                "ratchet_r"
comparison          1 to 10, or null
variant             {trades: the path given, sha256: of the file, facts: {rows, traded_rows, trigger_rule, level_set,
                    entry_rule, filter_rule, stop_rule, ladder_rule, reentry_rule, touch_source, attempt_2_rows}}
baseline            the same keys
comparable          {outcome: "met" or "not evaluable", problems: [text, ...]}
minimum_sample      {counted: "traded rows" or "attempt 2 traded rows", checks: [...], outcome: "met" or "not evaluable"}
periods             {"2017-2022": {variant: {...}, baseline: {...}}, "2023-2025": {...}, "2026": {...}}
conditions          [ {condition: 1, period: "2017-2022", checks: [...], outcome},
                      {condition: 2, period: "2023-2025", checks: [...], outcome},
                      {condition: 3, period: "2026", checks: [...], outcome},
                      {condition: 4, from: "2023-01-01", dates, mean, sd, se, z, checks: [...], outcome},
                      {condition: 5, checks: [...], outcome} ]
outcome             "candidate" | "not a candidate" | "not evaluable"
reason              text
```

When the ledgers are not comparable, the `periods` block still holds each ledger's own numbers, every condition's outcome is `not evaluable`, and condition 4's numbers are null when the measured sessions differ.

## Names this plan fixes

So that the tasks agree with one another. All in `lib/playbook_rules.py` unless a file is named.

| Name | Value or shape |
|---|---|
| `TRIGGER_BRIEF`, `TRIGGER_NEAREST_ANY`, `TRIGGER_NEAREST_ANY_FLOORED`, `TRIGGER_NEAREST_STRUCTURAL` | `"brief-trigger-v1"`, `"nearest-any-v1"`, `"nearest-any-floored-v1"`, `"nearest-structural-v1"` |
| `PARAMS["trigger_min_atr"]` | `0.10` |
| `LEVEL_TOLERANCE` | `1e-9`, a price tolerance (not a parameter): a level is strictly beyond a price `p` by `d` when `sign * (level - p) > d + LEVEL_TOLERANCE` |
| `LevelSet` | frozen dataclass: `status` (`ok` or `guides_unavailable`), `levels` (a tuple of `(price, names)`, lowest price first, each price `round(price, 2)`, `names` a sorted tuple of the distinct names at that cent) |
| `LEVELS_UNAVAILABLE` | `LevelSet("guides_unavailable", ())` |
| `level_set(pairs)` | builds a `LevelSet` with status `ok` from `(name, price)` pairs; ValueError on a non-finite price or an empty name |
| `Trigger` | frozen dataclass: `rule`, `status` (`ok`, `no_trigger`, `no_stop`, `guides_unavailable`), `trigger` (float or None), `stop` (float or None), `names` (tuple; empty under `brief-trigger-v1`) |
| `TRIGGER_RULES` | name to function; every function is called `rule(side, *, reference, atr, levels, map_trigger, map_stop)` |
| `LADDER_FULL`, `LADDER_NEAREST_FIRST`, `LADDER_BRIEF_PLUS_GUIDES`, `LADDER_BRIEF_PLUS_MIDS`, `LADDER_BUILDER_UNSPACED` | `"full-v1"`, `"nearest-first-v1"`, `"brief-plus-guides-v1"`, `"brief-plus-mids-v1"`, `"builder-unspaced-v1"` |
| ladder call | `rule(side, *, trigger, targets, guides, levels=None, ranges=None, unspaced=None)`; `brief-v1` and `guides-on-blank-v1` accept and ignore the three new keywords |
| `Ladder.source` values added | `levels`, `levels-on-blank`, `nearest-first`, `brief+guides`, `brief+mids`, `unspaced`, `unspaced-on-blank` |
| `REENTRY_NONE`, `REENTRY_AFTER_STOP`, `REENTRY_AFTER_LOSING_RATCHET`, `REENTRY_RULES` | `"none"`, `"after-stop-v1"`, `"after-losing-ratchet-v1"`, the tuple of the three |
| `second_entry(bars, side, *, trigger, gate, first_exit, entry_rule)` | returns None when the gate does not name the first attempt, else an `Entry` |
| `trades.LEVEL_CHOICES` | `("map", "map-and-extra")` |
| `trades.GUIDE_NAME` | `"ATR guide"`, the name of a guide whose rung carries none (equal to `clusters.GUIDE`) |
| `trades.MIDPOINT_RANGES`, `trades.PREMARKET_MIDPOINT` | `(("PD 50%", "PDH", "PDL"), ("PW 50%", "PWH", "PWL"), ("PM 50%", "PMH", "PML"))` and `"premarket 50%"` (equal to the `clusters` command's) |
| `trades.RERUN_COLUMNS` (ledger order, after `ladder_source`) | `trigger_rule`, `level_set`, `trigger_names`, `ladder_rungs`, `attempt`, `reentry_rule` |
| `aggregate.COMPARE_Z`, `COMPARE_MIN_ROWS`, `COMPARE_FROM`, `COMPARISONS` | `2.58`, the dict above, `"2023-01-01"`, the ten-row table above |
| `aggregate.CANDIDATE`, `NOT_A_CANDIDATE` | `"candidate"`, `"not a candidate"` (`NOT_EVALUABLE` exists) |

## Task 1: The level set and `TRIGGER_RULES`
Spec: Design 1, "Inputs and the level set"; Design 2, "Trigger rules". Advances done_when[0].

**Files:** modify `lib/playbook_rules.py`; modify `tests/gcp/test_playbook_rules.py`.
**Produces:** `LevelSet`, `LEVELS_UNAVAILABLE`, `level_set`, `LEVEL_TOLERANCE`, `Trigger`, the four trigger functions, `TRIGGER_RULES`, `PARAMS["trigger_min_atr"]`.

The rules, exactly:

- `brief-trigger-v1`: returns `map_trigger` and `map_stop` unchanged (no rounding) and `names=()`. Status `no_trigger` when `map_trigger` is None or not finite, else `ok` (a None `map_stop` is returned as None under status `ok`, because main enters such a side and skips it at the stop rule; see open point 10). Never reads `levels`, `reference` or `atr`.
- `nearest-any-v1`: `levels.status` not `ok` gives `guides_unavailable` with trigger and stop None. Otherwise the trigger is the level with the smallest `sign * (price - reference)` among those with `sign * (price - reference) > LEVEL_TOLERANCE`; the stop is the level with the smallest `sign * (reference - price)` among those with `sign * (reference - price) > LEVEL_TOLERANCE`. No trigger gives `no_trigger` (the stop, when there is one, is still returned). A trigger and no stop gives `no_stop` (the trigger is returned). `names` is the names at the trigger's cent.
- `nearest-any-floored-v1`: the same with `> PARAMS["trigger_min_atr"] * atr + LEVEL_TOLERANCE` on both sides.
- `nearest-structural-v1`: `nearest-any-v1` over the levels that carry at least one structural name. A name is structural when it begins `P`, ends `H`, `L` or `C`, and does not begin `PMK` (the spec: "a name that begins P and ends H, L or C, the premarket pair excluded"). A cent shared by a structural name and another name is structural, as in the record's script (`any`).
- Every nearest rule raises ValueError on a `reference` that is None or not finite and on an `atr` that is None, not finite or not positive, when the level set is `ok`.

- [ ] **Step 1: write the failing tests.** In `tests/gcp/test_playbook_rules.py`, class `TestLevelSet`:
  - `test_rounds_each_price_to_the_cent_and_orders_lowest_first`
  - `test_two_names_at_one_cent_are_one_level_with_both_names` (PDH 100.004 and PWO 99.996 are one level at 100.0 named `("PDH", "PWO")`)
  - `test_refuses_a_non_finite_price_or_an_empty_name`

  and class `TestTriggerRules`:
  - `test_rule_versions_and_registration` (`set(rules.TRIGGER_RULES)` is the four names; `rules.PARAMS["trigger_min_atr"] == 0.10`)
  - `test_brief_trigger_returns_the_maps_trigger_and_stop_unchanged` (a trigger of 138.0875 comes back as 138.0875; `LEVELS_UNAVAILABLE` still gives `ok`; a None map trigger is `no_trigger`; a None map stop is `ok` with stop None)
  - `test_nearest_any_takes_the_nearest_level_strictly_beyond_the_reference_each_way` (a CALL and a PUT on one written list)
  - `test_a_level_exactly_at_the_reference_is_neither_trigger_nor_stop`
  - `test_names_at_the_trigger_are_every_name_at_its_cent`
  - `test_floored_leaves_out_a_level_exactly_trigger_min_atr_from_the_reference` (reference 250.00, ATR 3.30: 250.33 is not the CALL trigger and 250.34 is; 249.67 is not the CALL stop and 249.66 is; and the same list under `nearest-any-v1` returns 250.33 and 249.67)
  - `test_structural_reads_only_prior_period_high_low_and_close_names` (PDH, PWL, PMC, PQH, PYC count; PMK_H, PMK_L, PDO, CWH, parent_bar_high, GAP_H_2026-01-05 and ATR guide do not; a cent shared by PDO and PDC counts)
  - `test_no_trigger_no_stop_and_guides_unavailable` (each status on a written list; under `LEVELS_UNAVAILABLE` each nearest rule returns `guides_unavailable` with trigger None even when a map trigger is passed)
  - `test_the_call_stop_is_the_put_trigger_under_the_same_rule` (parametrized over the three nearest rules)
  - `test_refuses_a_missing_reference_or_atr`
- [ ] **Step 2:** Run: `python -m pytest tests/gcp/test_playbook_rules.py -q -k "TestLevelSet or TestTriggerRules"` (expect FAIL: `AttributeError: module 'lib.playbook_rules' has no attribute 'TRIGGER_RULES'` or `level_set`)
- [ ] **Step 3:** implement in `lib/playbook_rules.py`, in a new section between the stops and the ladders. One private helper holds the predicate, the minimum distance and the name filter, and the three nearest rules call it.
- [ ] **Step 4:** Run: `python -m pytest tests/gcp/test_playbook_rules.py -q` (expect PASS; `test_touch_source` and `test_rules_module_is_import_only` among them, every other test of the file unchanged)
- [ ] **Step 5:** Commit: `feat(level-study): add the level set and the trigger rules`

Unchanged: every existing test of the file; `PARAMS` keeps its six keys and gains one (the trades manifest prints `PARAMS`, so a default run's manifest gains the key; no ledger value moves).

## Task 2: The ladder keywords, `full-v1` and `nearest-first-v1`
Spec: Design 3, "Ladder rules". Advances done_when[1].

**Files:** modify `lib/playbook_rules.py`; modify `tests/gcp/test_playbook_rules.py`.
**Consumes:** `LevelSet`, `LEVEL_TOLERANCE` (Task 1). **Produces:** the two rules, registered.

- `brief-v1` and `guides-on-blank-v1` gain `levels=None, ranges=None, unspaced=None` and ignore them.
- `full-v1`: `levels` None raises ValueError (the caller did not pass a level set); `levels.status` not `ok` returns status `guides_unavailable`. The ladder is every level price with `sign * (price - trigger) > LEVEL_TOLERANCE`, nearest first, with no cap. None gives `no_targets`. Source `levels` when `targets` (the map's) is not empty and `levels-on-blank` when it is empty.
- `nearest-first-v1`: `targets` empty gives `no_targets`. Otherwise `levels` None raises and `levels.status` not `ok` gives `guides_unavailable`. With `nearest` the first level strictly beyond the trigger, the ladder is `[nearest]` followed by the map's targets with `sign * (target - nearest) > LEVEL_TOLERANCE`, in the map's order and at the map's prices. When no level lies beyond the trigger, the ladder is the map's targets unchanged (the record's script fell back to them). Source `nearest-first`.

- [ ] **Step 1: write the failing tests.** In class `TestLadders`, new tests (no existing test body is edited except the one registry assertion of open point 1, which Task 3 extends once for all five rules):
  - `test_existing_rules_accept_and_ignore_the_new_keywords` (`brief-v1` and `guides-on-blank-v1` return the same `Ladder` with and without `levels`, `ranges`, `unspaced`)
  - `test_full_takes_every_level_strictly_beyond_the_trigger_nearest_first_with_no_cap` (a seven-level list gives seven rungs for a CALL, and the PUT reading of the same list)
  - `test_full_leaves_out_a_level_at_the_triggers_cent` (trigger 138.0875 and a level at 138.09 is a rung; trigger 138.09 and a level at 138.09 is not)
  - `test_full_trades_a_blank_side_and_names_it` (source `levels-on-blank`; `levels` with targets)
  - `test_full_is_no_targets_with_no_level_beyond_and_guides_unavailable_without_a_level_set`
  - `test_full_refuses_a_call_without_a_level_set` (ValueError)
  - `test_nearest_first_puts_the_nearest_level_ahead_of_the_maps_targets_beyond_it` (a target at or inside the nearest level is dropped; the remaining targets keep the map's prices, one of them not at a cent)
  - `test_nearest_first_is_the_maps_ladder_when_no_level_lies_beyond_the_trigger`
  - `test_nearest_first_is_no_targets_on_a_blank_side`
- [ ] **Step 2:** Run: `python -m pytest tests/gcp/test_playbook_rules.py -q -k TestLadders` (expect FAIL: `AttributeError` on `LADDER_FULL`, and `TypeError: ladder_brief() got an unexpected keyword argument 'levels'`)
- [ ] **Step 3:** implement; register both in `LADDER_RULES`.
- [ ] **Step 4:** Run: `python -m pytest tests/gcp/test_playbook_rules.py -q` (expect one FAIL only: `TestLadders::test_rule_versions_and_registration`, whose set assertion now sees two more names. Task 3 closes it; do not commit yet.)

## Task 3: `brief-plus-guides-v1`, `brief-plus-mids-v1`, `builder-unspaced-v1` and the six-rung ratchet
Spec: Design 3, "Ladder rules"; Design 2, "Exits". Advances done_when[1].

**Files:** modify `lib/playbook_rules.py`; modify `tests/gcp/test_playbook_rules.py`.

- **Merging at the cent** (shared by the two "plus" rules): the map's targets keep the map's prices. An added price is `round(price, 2)`. An added price whose cent a map target already holds (`round(target, 2)` equal) is not added; two added prices at one cent are one rung. The ladder is ordered by `sign * (price - trigger)`, nearest first. No cap.
- `brief-plus-guides-v1`: `targets` empty gives `no_targets`; `guides` None gives `guides_unavailable`. Added prices: each guide with `sign * (guide - trigger) > LEVEL_TOLERANCE`. Source `brief+guides`. It reads the existing `guides` keyword (both directions' prices, as `trades._guides` returns them), not the level set.
- `brief-plus-mids-v1`: `targets` empty gives `no_targets`; `ranges` None raises ValueError. `ranges` is a sequence of `(label, top, bottom)`; a range with either end None gives no midpoint (the caller counts it). Added prices: `round((top + bottom) / 2, 2)` for each complete range, kept when `sign * (mid - trigger) > LEVEL_TOLERANCE`. Source `brief+mids`. It reads neither the level set nor the guides (open point 6).
- `builder-unspaced-v1`: `unspaced` None raises `ValueError("builder-unspaced-v1 needs the map's targets_unspaced, which this map does not carry")`. The ladder is `unspaced` in the map's order at the map's prices, with no cap. Empty gives `no_targets`. Source `unspaced` when `targets` is not empty, `unspaced-on-blank` when it is.

- [ ] **Step 1: write the failing tests.** In `TestLadders`:
  - `test_brief_plus_guides_merges_the_guides_beyond_the_trigger_nearest_first`
  - `test_a_guide_at_a_map_targets_cent_is_not_a_second_rung_and_the_maps_price_is_kept` (target 139.0875, guide 139.09: one rung at 139.0875)
  - `test_brief_plus_guides_is_no_targets_on_a_blank_side_and_guides_unavailable_without_guides`
  - `test_brief_plus_mids_adds_each_range_midpoint_beyond_the_trigger_at_the_cent` (four ranges; one behind the trigger is left out)
  - `test_brief_plus_mids_leaves_out_a_range_with_a_missing_end` (never an estimate; the ladder equals the one built without that range)
  - `test_brief_plus_mids_is_no_targets_on_a_blank_side_and_refuses_a_call_without_ranges`
  - `test_builder_unspaced_takes_targets_unspaced_in_the_maps_order`
  - `test_builder_unspaced_trades_a_blank_side_with_a_rung_and_is_no_targets_when_empty`
  - `test_builder_unspaced_refuses_a_map_without_the_key_by_name` (`pytest.raises(ValueError, match="builder-unspaced-v1.*targets_unspaced")`)

  In `TestExits`:
  - `test_ratchet_on_a_six_rung_ladder_moves_the_stop_to_the_fill_then_to_the_rung_before` (six sessions on one six-rung ladder: price reaches rung k for k = 1 to 6 and then falls; the exit price is the fill for k = 1 and rung k-1 for k = 2 to 6, the reason `ratchet_stop`, `max_rung` k)

  And extend the one registry assertion (open point 1): in `TestLadders::test_rule_versions_and_registration`, the set becomes the seven names. Nothing else in that test changes.
- [ ] **Step 2:** Run: `python -m pytest tests/gcp/test_playbook_rules.py -q -k "TestLadders or TestExits"` (expect FAIL on the new ladder tests: `AttributeError` on `LADDER_BRIEF_PLUS_GUIDES`. The six-rung ratchet test is expected to PASS before any change, because `_walk` already takes a ladder of any length; if it fails, stop and report: that would be a defect on main, not part of this plan.)
- [ ] **Step 3:** implement; register the three in `LADDER_RULES`; update the `Ladder.source` comment.
- [ ] **Step 4:** Run: `python -m pytest tests/gcp/test_playbook_rules.py -q` (expect PASS)
- [ ] **Step 5:** Commit: `feat(level-study): add five ladder rules` (Tasks 2 and 3 together)

Unchanged: every `brief-v1` and `guides-on-blank-v1` test, assertion for assertion; `_walk`, the three exit rules.

## Task 4: `trades --levels` and `--trigger`
Spec: Design 1; Design 2, "How the other rules read it". Advances done_when[2].

**Files:** modify `scripts/analysis/level_study/trades.py`; modify `tests/scripts/test_level_study_trades.py`.
**Consumes:** Tasks 1 and 2. **Produces:** `LEVEL_CHOICES`, `RERUN_COLUMNS`, `_level_set(record, level_choice)`, `side_triggers(record, trigger_rule, level_choice)` returning `{"CALL": Trigger, "PUT": Trigger}` and the `LevelSet` (or None when nothing reads it), the options, the columns.

How the command reads it:

- **The level set.** Built once per session, and only when the trigger rule is a nearest-level rule or the ladder is `full-v1` or `nearest-first-v1`; a default run builds none. Its pairs: every entry of the record's `levels` (the parent-bar pair included), every entry of `extra` under `map-and-extra`, and the guides of both directions, each named by its rung's `name` when it has one and `ATR guide` otherwise. It is `LEVELS_UNAVAILABLE` when the record has no `guides`, or when `status`, `up_status` or `down_status` is present on the guides and is not ok (either direction; a census record carries no status and is given).
- **Refusals, by name, before any row is written** (ValueError from `run`; the command exits non-zero): `--levels map-and-extra` on a map with an ok record that has no `extra` key (the message names the symbol, the day and `extra`); a nearest-level `--trigger` with any `--ladder` but `full-v1` (the message names both rules).
- **`run_side`** keeps its positional signature (`bars, side, record, choices, touch_source, touch_flagged, ladder=...`; `rerun_side` in the tests calls it positionally) and gains keyword-only `trigger=rules.TRIGGER_BRIEF`, `levels="map"`. `run` gains the same keywords. `choices` is not given new keys (a test asserts `manifest["rules"]` equals the four it holds).
- **Order of one side:** trigger rule, entry, filter, stop, ladder, exits. A side whose trigger status is not `ok` is skipped before the entry with that status as its `skip_reason` (`no_trigger`, `no_stop`, `guides_unavailable`) and `entry_status` left as not run. Under the default this is main's `no_trigger` row, value for value.
- **What the rules read.** The entry and `opened_through` read the rule's trigger. The filter reads the opposite side's `Trigger.trigger` under the same rule. `structural-v1` reads the rule's stop (None gives main's `no_stop` skip at the stop stage, which only the default can reach). The ladder rule is passed the rule's trigger and `levels=`.
- **Columns.** `trigger` and `brief_stop` hold what the trigger rule returned (NaN for None). After `ladder_source`: `trigger_rule` (the option), `level_set` (the option), `trigger_names` (the names joined with `|`; empty under the default and on a side with no trigger), `ladder_rungs` (Task 5), `attempt` (1) and `reentry_rule` (`none`; Task 7). `T1` to `T3` on a row that never reaches the ladder: the map's targets under `brief-trigger-v1` (as main writes them), NaN under a nearest-level trigger (the map's targets were built from another trigger).
- **Manifest.** New top-level keys `trigger`, `levels` and `guides_unavailable_sessions` (the count of ok sessions whose level set was asked for and unavailable; null on a run that builds none).

- [ ] **Step 1: write the failing tests** in `tests/scripts/test_level_study_trades.py` (written maps and bars through the file's own `_map`, `_write_inputs`, `_bar`, `_steps` helpers; `_run_trades` gains optional keyword arguments, its existing calls untouched):
  - `test_default_run_reads_no_level_set_and_writes_the_new_columns_with_their_defaults` (a map whose guides are unavailable and that has no `extra`: the default run's rows equal the rows of the same run through the unchanged positional call, and `trigger_rule`, `level_set`, `trigger_names`, `attempt`, `reentry_rule` hold `brief-trigger-v1`, `map`, empty, 1, `none`)
  - `test_nearest_trigger_moves_the_entry_the_opened_through_flag_and_the_stop` (a session where the brief's trigger is never closed beyond and the nearest level is: the row trades, `trigger` and `brief_stop` hold the rule's prices, `stop` equals `brief_stop` under `structural-v1`, `trigger_names` holds both names of a shared cent)
  - `test_opened_through_is_measured_against_the_rules_trigger` (opens beyond the nearest level and inside the brief's: `opened_through` True and `skip_reason` `opened_through`)
  - `test_the_filter_reads_the_opposite_sides_trigger_under_the_same_rule` (the opposite nearest level prints before the fill and the brief's opposite trigger never does: `opposite_printed_first`)
  - `test_a_fill_at_or_beyond_the_rules_stop_is_fill_beyond_stop`
  - `test_trigger_status_is_the_skip_reason` (`no_trigger`, `no_stop` and `guides_unavailable` rows, each with `n_bars` filled so the day stays measured, and `entry_status` not run)
  - `test_level_set_is_unavailable_when_either_direction_of_guides_is_not_ok` (review focus 3: `up_status` not ok alone makes both sides `guides_unavailable`)
  - `test_levels_map_and_extra_reads_the_extra_entries_and_map_does_not` (an `extra` level nearer than any `levels` entry is the trigger under one and not the other; the `level_set` column says which)
  - `test_map_and_extra_refuses_a_map_without_extra_by_name` (`pytest.raises(ValueError, match="extra")`; no `trades.csv` written)
  - `test_a_nearest_trigger_refuses_any_ladder_but_full_by_name` (parametrized over the six other ladders)
  - `test_manifest_names_the_trigger_the_level_set_and_the_unavailable_sessions`
  - `test_guide_name_matches_the_clusters_commands` (`trades.GUIDE_NAME == clusters.GUIDE`; trades cannot import `clusters`, which imports trades)

  And extend the three column-list assertions (open point 2), at the three places `list(ledger.columns) == MAIN_COLUMNS + NEW_COLUMNS` is asserted: the right side becomes `MAIN_COLUMNS + NEW_COLUMNS + RERUN_COLUMNS`, with `RERUN_COLUMNS` defined beside `NEW_COLUMNS`. `MAIN_COLUMNS` and `NEW_COLUMNS` are not edited.
- [ ] **Step 2:** Run: `python -m pytest tests/scripts/test_level_study_trades.py -q` (expect FAIL on the new tests: `TypeError: run() got an unexpected keyword argument 'trigger'`, and on the three column-list assertions)
- [ ] **Step 3:** implement. `_empty_row` appends the six columns after `ladder_source`. `_parser` gains `--trigger` (choices `sorted(rules.TRIGGER_RULES)`, default `brief-trigger-v1`) and `--levels` (choices `LEVEL_CHOICES`, default `map`).
- [ ] **Step 4:** Run: `python -m pytest tests/scripts/test_level_study_trades.py tests/gcp/test_playbook_rules.py -q` (expect PASS; the two input-gated tests SKIPPED)
- [ ] **Step 5:** Commit: `feat(level-study): add --trigger and --levels to the trades command`

Unchanged: `MAIN_COLUMNS` and `NEW_COLUMNS` values on every existing test; `manifest["rules"]`; `test_reconcile_causes`; `rerun_side`'s positional call.

## Task 5: The longer ladders on the trades command
Spec: Design 3. Advances done_when[2].

**Files:** modify `scripts/analysis/level_study/trades.py`; modify `tests/scripts/test_level_study_trades.py`.
**Consumes:** Tasks 2 to 4.

- **Ladder inputs.** `levels=` the session's `LevelSet` (for `full-v1` and `nearest-first-v1`). `guides=` `_guides(record, side)` for every ladder but `brief-v1` (as on main). `ranges=` for `brief-plus-mids-v1` only: `("PD 50%", PDH, PDL)`, `("PW 50%", PWH, PWL)`, `("PM 50%", PMH, PML)` read by name from the record's `levels` (the first entry of a name; never from `extra`), and `("premarket 50%", pre_high, pre_low)` from the record; an end the record does not carry is None. `unspaced=` for `builder-unspaced-v1` only: the prices of the side's `targets_unspaced`, or None when the side has no such key.
- **Refusal:** `--ladder builder-unspaced-v1` on a map with an ok record whose side has no `targets_unspaced` key is refused by name before any row is written.
- **Row.** `T1` to `T3` hold the first three rungs of the ladder the exits walk; no `T4`. `ladder_rungs` is the count of rungs of that ladder, NaN on a row that did not reach an ok ladder. `ladder_source` is the rule's source.
- **Manifest.** `midpoints_left_out`: for a `brief-plus-mids-v1` run, a dict from each of the four labels to the count of ok sessions whose range lacks an end (counted once a session); null for any other ladder.

- [ ] **Step 1: write the failing tests:**
  - `test_a_seven_rung_ladder_writes_three_target_columns_and_counts_seven` (`full-v1`: `list(ledger.columns)` is the same list as a default run's, no `T4`; `ladder_rungs` 7; `ratchet_max_rung` reaches 5 on a session that touches five rungs)
  - `test_full_under_the_briefs_trigger_trades_a_blank_side_and_names_it` (`ladder_source` `levels-on-blank` and `levels`)
  - `test_nearest_first_and_the_plus_ladders_skip_a_blank_side_as_no_targets` (parametrized over the three rules)
  - `test_brief_plus_guides_is_guides_unavailable_when_the_map_marks_them_so`
  - `test_brief_plus_mids_runs_without_guides_and_counts_the_midpoints_it_left_out` (a session with no premarket range and unavailable guides still trades; `manifest["midpoints_left_out"]["premarket 50%"] == 1`)
  - `test_builder_unspaced_reads_targets_unspaced_and_names_a_blank_side` (`unspaced-on-blank`)
  - `test_builder_unspaced_refuses_a_map_without_targets_unspaced_by_name`
  - `test_midpoint_ranges_match_the_clusters_commands` (`trades.MIDPOINT_RANGES == clusters.MIDPOINTS` and `trades.PREMARKET_MIDPOINT == clusters.PREMARKET_MIDPOINT`)
  - `test_default_ladder_rungs_counts_the_maps_targets`
- [ ] **Step 2:** Run: `python -m pytest tests/scripts/test_level_study_trades.py -q -k "ladder or rung or midpoint or unspaced or full"` (expect FAIL: a `T4` column on the seven-rung run, `KeyError` or `TypeError` on the others)
- [ ] **Step 3:** implement. The row update writes `T1` to `T3` from `targets[:3]` only.
- [ ] **Step 4:** Run: `python -m pytest tests/scripts/test_level_study_trades.py -q` (expect PASS)
- [ ] **Step 5:** Commit: `feat(level-study): run the longer ladders on the trades command`

Unchanged: `MAX_TARGETS = 3` and `_targets` (the map's targets a rule is given); every `brief-v1` and `guides-on-blank-v1` row.

## Task 6: The re-entry rule
Spec: Design 4, "Re-entry". Advances done_when[3].

**Files:** modify `lib/playbook_rules.py`; modify `tests/gcp/test_playbook_rules.py`.
**Produces:** the three `REENTRY_*` names, `REENTRY_RULES`, `second_entry`.

- `_confirmed_close` gains `from_close_bar: int = 0`: a group whose closing bar index is below it is passed over. With the default, the scan is main's.
- `second_entry(bars, side, *, trigger, gate, first_exit, entry_rule)`: ValueError on a gate not in `REENTRY_RULES` and on a `first_exit` whose `rule` is not `ratchet-v1`. Gate `none` returns None. `after-stop-v1` names a first attempt whose `first_exit.exit_reason == "stop"`. `after-losing-ratchet-v1` names one whose `first_exit.r < 0`. A first attempt the gate does not name returns None. Otherwise it returns `_confirmed_close(bars, side, trigger, rule=entry_rule, opening_gap=False, from_close_bar=first_exit.exit_bar)`: status `entered`, `no_cross` or `late_cross` (the entry cutoff at the second fill).

- [ ] **Step 1: write the failing tests**, class `TestSecondEntry`:
  - `test_rule_names` (`REENTRY_RULES == ("none", "after-stop-v1", "after-losing-ratchet-v1")`)
  - `test_after_stop_names_a_first_attempt_stopped_at_its_original_stop_only` (reason `stop` enters; `ratchet_stop` with a negative R returns None; a close-out returns None)
  - `test_after_losing_ratchet_names_any_first_attempt_below_zero` (the `ratchet_stop` case with R of -0.1 enters; R of exactly 0 returns None)
  - `test_none_never_enters`
  - `test_the_group_holding_the_exit_bar_counts_when_its_closing_bar_is_the_exit_bar_or_later` (exit on bar 12: the group that closes on bar 14 is the first that can confirm; exit on bar 14: that same group can)
  - `test_a_group_that_closed_before_the_exit_bar_is_passed_over` (exit on bar 15: the group that closed on bar 14 beyond the trigger does not confirm)
  - `test_an_exit_on_the_sessions_last_bar_has_no_second_entry` (`no_cross`)
  - `test_a_second_fill_after_the_cutoff_is_late_cross`
  - `test_the_second_pass_makes_no_opening_gap_check`
  - `test_refuses_an_unknown_gate_and_an_exit_that_is_not_the_ratchets`

  In `TestEntryConfirmedClose` nothing is edited.
- [ ] **Step 2:** Run: `python -m pytest tests/gcp/test_playbook_rules.py -q -k TestSecondEntry` (expect FAIL: `AttributeError: module 'lib.playbook_rules' has no attribute 'second_entry'`)
- [ ] **Step 3:** implement.
- [ ] **Step 4:** Run: `python -m pytest tests/gcp/test_playbook_rules.py -q` (expect PASS; `TestEntryConfirmedClose` and `TestEntryConfirmedCloseAnyOpen` unchanged)
- [ ] **Step 5:** Commit: `feat(level-study): add the second-attempt entry`

## Task 7: `trades --reentry`, the `ten_minute` refusal and the day's second trade
Spec: Design 4. Advances done_when[3].

**Files:** modify `scripts/analysis/level_study/trades.py`, `scripts/analysis/level_study/ten_minute.py`; modify `tests/scripts/test_level_study_trades.py`, `tests/scripts/test_level_study_aggregate.py`.
**Consumes:** Task 6.

- `--reentry` (choices `rules.REENTRY_RULES`, default `none`). Any value but `none` without `ratchet-v1` in `--exits` is refused by name.
- The side's work after a traded first attempt: `second_entry` with the first attempt's ratchet exit. None: nothing more. An `Entry` that is not `entered`: no row, counted under its status. Entered: the filter at the second fill bar, then the same stop rule (from the second fill and the second group's extreme), the same ladder and the same exits. Any stage that refuses writes no row and is counted under its reason. A second attempt that trades is one more row: the first row's side columns, its own entry, stop and exit columns, `attempt` 2. Never a third.
- `run_side` still returns the first attempt's row. A new `run_side_attempts(...)` returns `(rows, refusal)` with one or two rows and the reason a gated second attempt wrote none (None when the gate did not name the first attempt or the row was written). `run` calls it.
- `reentry_rule` holds the option on every row. `attempt` is 1 on every row but a second attempt.
- Manifest: `reentry` (the option) and `second_attempts`: `{"gated": n, "written": n, "refused": {reason: n}}`, with `gated == written + sum(refused)`; null under `none`.
- `ten_minute.run` raises `ValueError` naming the ledger, `attempt` and the `reentry_rule` found when the ledger has an `attempt` column with any value other than 1.

- [ ] **Step 1: write the failing tests** in `tests/scripts/test_level_study_trades.py`:
  - `test_reentry_none_writes_the_ledger_of_a_run_without_the_option` (frame equality, every column)
  - `test_a_first_attempt_stopped_at_its_original_stop_gets_a_second_row_under_both_gates` (the second row: `attempt` 2, `entry_min` the bar after the confirming group, `fill` that bar's open, its own stop, R and rungs; the first row equal to the `none` run's row but for `reentry_rule`)
  - `test_a_first_attempt_that_touched_t1_and_lost_at_the_moved_stop_gets_one_only_under_after_losing_ratchet`
  - `test_a_second_close_after_the_cutoff_writes_no_row` (`second_attempts["refused"] == {"late_cross": 1}`)
  - `test_a_second_fill_after_the_opposite_trigger_printed_writes_no_row` (`{"opposite_printed_first": 1}`)
  - `test_never_a_third_row` (the second attempt is stopped and a third group closes beyond the trigger: two rows)
  - `test_attempt_is_one_on_every_other_row` (skipped rows, untraded rows, rows of a `none` run)
  - `test_reentry_refuses_exits_without_the_ratchet_by_name`
  - `test_a_second_attempt_under_the_five_minute_stop_takes_its_own_groups_extreme`
  - `test_ten_minute_refuses_a_ledger_with_a_second_attempt_by_name` (a ledger written by the command with `after-stop-v1` and one attempt 2 row, passed to `ten_minute.run`; `pytest.raises(ValueError, match="attempt")`)

  In `tests/scripts/test_level_study_aggregate.py`:
  - `test_a_second_attempt_is_a_trade_of_its_day` (a written ledger with two traded rows on one side-day: `r_per_day` counts both rows' R over one measured ticker-day, and the traded-row count is 2)
- [ ] **Step 2:** Run: `python -m pytest tests/scripts/test_level_study_trades.py tests/scripts/test_level_study_aggregate.py -q -k "reentry or attempt or third or second"` (expect FAIL: `TypeError: run() got an unexpected keyword argument 'reentry'`; the aggregate test is expected to PASS before any change, since `sessions` groups rows by ticker-day already. If it fails, fix `aggregate` in this task and say so in the PR.)
- [ ] **Step 3:** implement.
- [ ] **Step 4:** Run: `python -m pytest tests/scripts/test_level_study_trades.py tests/scripts/test_level_study_aggregate.py tests/scripts/test_level_study_ten_minute.py tests/gcp/test_playbook_rules.py -q` (expect PASS)
- [ ] **Step 5:** Commit: `feat(level-study): add --reentry to the trades command`

Unchanged: every existing `ten_minute` and `aggregate` test.

## Task 8: `aggregate --compare`
Spec: Design 5, "The frozen decision rule". Advances done_when[4].

**Files:** modify `scripts/analysis/level_study/aggregate.py`; modify `tests/scripts/test_level_study_aggregate.py`.
**Produces:** `compare(variant, baseline) -> dict`, the constants, `--compare BASELINE_TRADES` writing `<out>/comparison.json`.

The computation is the section "The frozen decision rule, as `aggregate --compare` computes it" above, to the letter. `ledger_facts`, `_ledger_problems`, `decide` and the three rules of `--decide` are not edited (the new facts go in a new `compare_facts`). `--compare` and `--decide` may be passed together; each writes its own file.

- [ ] **Step 1: write the failing test** `tests/scripts/test_level_study_aggregate.py::test_frozen_comparison`, with small written ledgers built by new helpers (`_compare_ledger(...)` over the file's `_trade`, `_idle`, `_days`, passing `risk_atr`, `trigger_rule`, `level_set`, `filter_rule`, `ladder_rule`, `reentry_rule`, `attempt`, `stop_rule`, `touch_source` through `**extra`; the existing helpers are not edited). One test function, as the spec names it, with these cases:
  - all five met: `candidate`, `comparison` 5, every number and threshold present, and the file parses under `_strict_json`
  - condition 1 at each outcome: R per day equal to the baseline's (`not met`), R per trade below with R per day above (`not met`), R per trade exactly equal with R per day above (`met`), no measured day in the period (`not evaluable`)
  - conditions 2 and 3 the same way
  - a variant ahead in 2023-2025 and behind in 2026: `not a candidate`, the reason names condition 3
  - a variant ahead in every period whose pooled paired difference is under 2.58 standard errors: `not a candidate`, the reason names condition 4 only, and `mean`, `sd`, `se` equal a hand computation on the written rows
  - a mean exactly at 2.58 standard errors is `met`; a mean of zero with a standard error of zero is `not met`
  - a date traded in the variant only and one traded in the baseline only enter the paired difference with a zero for the missing side (review focus 5)
  - condition 5: ahead in R and behind in ATR in one period (`not met`, `not a candidate`)
  - a period below its minimum sample with every condition met: `not evaluable`, never `candidate` (99 rows in 2017-2022; 29 in 2026)
  - comparisons 9 and 10 count attempt 2 rows: 150 traded rows of which 40 are second attempts in 2023-2025 is `not evaluable`
  - below a minimum and failing a condition: `not evaluable`
  - ledgers that differ in touch source; in stop rule; in measured sessions with equal counts (review focus 5): each `not evaluable` with the reason naming it
  - a baseline that is not the baseline (ladder `guides-on-blank-v1`; a re-entry ledger); a variant that is none of the ten (`after-losing-ratchet-v1`; a nearest trigger under `five-minute-floored-v1`; `level_set` `map-and-extra`); a variant that is the baseline's own configuration: each `not evaluable`
  - a ledger without `risk_atr`, and one with a traded row whose `ratchet_r` is NaN: ValueError naming the column
  - `--compare` beside `--decide` writes both files, and `decisions.json` equals the one written without `--compare`
- [ ] **Step 2:** Run: `python -m pytest tests/scripts/test_level_study_aggregate.py::test_frozen_comparison -q` (expect FAIL: `SystemExit: 2`, argparse does not know `--compare`)
- [ ] **Step 3:** implement.
- [ ] **Step 4:** Run: `python -m pytest tests/scripts/test_level_study_aggregate.py -q` (expect PASS; `test_frozen_decisions` and the cohort and R-per-day tests unchanged)
- [ ] **Step 5:** Commit: `feat(level-study): add aggregate --compare and the frozen comparison`

## Task 9: The fixtures cut from the record's archived outputs
Spec: Design 6, "Reconciliation with the record". Advances done_when[5].

**Files:** create `tests/fixtures/level_study/record-e3-prices.csv`, `record-e13-ladders.csv`, `record-e8-second-attempts.csv`; modify `tests/fixtures/level_study/provenance.json`; modify `tests/scripts/test_level_study_trades.py`.

**Where the sources are.** The archive is `/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/archive-1208/level-study-session-scratch-2026-12-08.tar.gz`, sha256 `130c345d779af4a37fa24c0b8f0a45f8564c07f6d4a61b4102633b6a6bd33cf7` (checked on 2026-12-12; equal to the spec's). The nine members are also extracted at `/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/wf/` with these sha256 (checked on 2026-12-12):

| File | sha256 |
|---|---|
| `trigdefs-clean-min0.10-IWM.csv` | `0ed41a07b84cc11fb971bd425a2dcbb7980f46f080eb894588e36cadb47b897f` |
| `trigdefs-clean-min0.10-QQQ.csv` | `9b0e1b42055d587b25dc8f65d2d917aa3f0e4b21dac7b66ad643a46bfb16996c` |
| `trigdefs-clean-min0.10-SPY.csv` | `884fc4cd2ca81054b047c226c8a1a3d03d62db094d52f3a3d364927c45d818e4` |
| `exp3-struct-ladders2-IWM.csv` | `bc4a82a8746063c952123a226aace2d56778e443e7cfae889be99206d803a05b` |
| `exp3-struct-ladders2-QQQ.csv` | `497b5e37cb10a248163027fcfbefff536bd9797b7bfcb0f32a4c04cd0b1f84f5` |
| `exp3-struct-ladders2-SPY.csv` | `2819092de703bacc28732dde61a8a09f0a21b21fa17dd5dd8608c883e195e7f2` |
| `exp3-struct-reentry-IWM.csv` | `3f820cc36f145566e2fbb43c8ddaf6ceae67a5a65be990f9d96334e0c05909cc` |
| `exp3-struct-reentry-QQQ.csv` | `155bd6a2a7452efe283bb58bd59d3ef6dd32986352f726c59e0884c72701d116` |
| `exp3-struct-reentry-SPY.csv` | `9f6b807cb183604a5650690dc2ee59f3157ff2ed4d67d620da554cff1f6fb5b3` |

These files are data. They are read with pandas and nothing else. No archived script is run, imported or copied.

**The cuts.** `final` is the record's day-type rule as `agg3.py` wrote it: `(~opp_printed_before) & (entry_min <= 120) & ~((entry_min > 60) & (range_so_far_atr < 0.5))`.

- `record-e3-prices.csv`: from the three `trigdefs-clean-min0.10-<T>.csv`, the rows whose `variant` is `N1 nearest any`, `N2 nearest any >=0.10 ATR`, `N3 nearest structural` or `P1 prod trigger, full ladder`, reduced to one row per (symbol, day, side, variant) with `trigger`, `stop`, `n_rungs` (each is constant within such a key; the cut asserts it and stops when it is not). Columns `symbol, day, side, rule, trigger, stop, n_rungs`, with `rule` one of `nearest-any-v1`, `nearest-any-floored-v1`, `nearest-structural-v1`, `brief-trigger-v1`. Expected rows: 14,014, 13,992, 13,286 and 13,432 (read from the files on 2026-12-12), 54,724 in all.
- `record-e13-ladders.csv`: from the three `exp3-struct-ladders2-<T>.csv`, the rows with `final`, `attempt == 1` and `ladder` in `hybrid`, `spaced+guides`, `spaced+sess50`, kept only on the (symbol, day, side) keys of the `ladder == "spaced"` rows with `final`. Columns `symbol, day, side, rule, entry_min, risk_atr, ratchet_r, max_rung`, with `rule` one of `nearest-first-v1`, `brief-plus-guides-v1`, `brief-plus-mids-v1`. Expected rows: 4,128 for each rule, 12,384 in all; mean `ratchet_r` +0.041, +0.062 and +0.027.
- `record-e8-second-attempts.csv`: from the three `exp3-struct-reentry-<T>.csv`, the rows with `ladder == "spaced"`, `attempt == 2` and `final`, each joined to its side's `attempt == 1` row. Columns `symbol, day, side, entry_min, risk_atr, ratchet_r, max_rung, first_entry_min, first_ratchet_r, first_max_rung, first_exit_bar`. Expected rows: 108, of which 78 have `first_ratchet_r <= -0.999`.

Each fixture begins with `#` comment lines, as `trades-2017-2026.csv` does, naming the source files and their sha256, the archive and its sha256, and the cut. `provenance.json` gains a key `record_outputs`: the archive name and sha256, the nine source names and sha256, each fixture's name, sha256, row count and cut expression, and `read_on`.

- [ ] **Step 1: write the failing test** `test_record_output_fixtures_match_their_provenance` (hermetic): each fixture's sha256 equals `provenance.json`'s; the row counts above; the E13 keys of each rule equal the 4,128 keys of `trades-2017-2026.csv`; the E8 keys are a subset of them; no key repeats within a rule; the nine source sha256 in `provenance.json` equal the table above (so a later edit of the table or the file shows).
- [ ] **Step 2:** Run: `python -m pytest tests/scripts/test_level_study_trades.py::test_record_output_fixtures_match_their_provenance -q` (expect FAIL: the files do not exist)
- [ ] **Step 3:** verify the archive and the nine files: `sha256sum` each and compare with the values above; stop on any difference. Cut the three fixtures with pandas from the nine CSV files (a read and a filter; `python3 -I`), write them with `float_format="%.10g"`, and write the provenance entry. Do not commit the cutting commands as a script: they are in this plan and in `provenance.json`.
- [ ] **Step 4:** Run: `python -m pytest tests/scripts/test_level_study_trades.py::test_record_output_fixtures_match_their_provenance -q` (expect PASS)
- [ ] **Step 5:** Commit: `test(level-study): add the record's variant outputs as fixtures`

Capacity: the three fixtures are about 4 MB of CSV in all (54,724, 12,384 and 108 rows). If the repository's review tooling refuses a file of that size, cut `record-e3-prices.csv` to one wide row per (symbol, day, side) and say so in the PR.

## Task 10: `test_variants_reconcile_with_record`
Spec: Design 6. Advances done_when[5].

**Files:** modify `tests/scripts/test_level_study_trades.py`.
**Consumes:** Tasks 1 to 7 and 9; the file's own reconciliation machinery (`ScratchTape`, `scratch_clip`, `rerun_side`, `CAUSES`, `applicable_causes`, `reproduces`, `_assert_explained`, `R_TOLERANCE`, `PRICE_TOLERANCE`).

Three parts, one env-gated test, and one hermetic companion on the six committed sessions of `tests/fixtures/level_study/reconcile/`.

- **E3 prices.** For every side `record-e3-prices.csv` lists, over the census maps under `map-and-extra`: `trades.side_triggers(record, rule, "map-and-extra")` gives the trigger and the stop, and `rules.LADDER_RULES["full-v1"]` on that trigger gives the rung count. The trigger and the stop equal the record's within `PRICE_TOLERANCE` and the rung count is equal, for the three nearest rules; for `brief-trigger-v1` the rung count of `full-v1` under the map's trigger equals the record's (open point 11). A side that differs must carry a named cause. This part reads the maps only.
- **E13 ladders.** For each of the 4,128 trades and each of the three rules, the side is rerun on the record's bars as `test_reconcile_causes` reruns it (the `ScratchTape`, `confirmed-close-any-open-v1`, `day-type-v1`, `structural-v1`, touch `raw`), with the ladder rule and, for `nearest-first-v1`, `levels="map-and-extra"` (the record's nearest level was read from the set with `extra`; open point 12). The ratchet R is within `R_TOLERANCE` and `ratchet_max_rung` equals the record's `max_rung`, or the row is reproduced under one of the deviations the file already holds (`half_day_after_close`, `structural_floor`, `flagged_bar`, `bar_index_entry_minute`).
- **E8 second attempts.** The same rerun with `--reentry after-losing-ratchet-v1` and `brief-v1`: each of the 108 record rows has an attempt 2 row with the same `entry_min` and a ratchet R within `R_TOLERANCE`, or a named cause. An attempt 2 row the command writes on one of the record's 4,128 sides that the record lacks is listed under a named cause too.
- **Causes.** A cause is a named predicate with a one-line definition in the test file and a hermetic case in the companion test. There is no catch-all cause. The test asserts the count per cause as a literal dict and fails on any unexplained row, printing the rows. The counts are written after the first full run (Task 11), not before.

- [ ] **Step 1: write the tests.** `test_variants_reconcile_on_the_committed_sessions` (hermetic: the three parts on the six census sessions under `tests/fixtures/level_study/reconcile/`, against the fixture rows of those sessions; asserts at least one row of each part is covered and none is unexplained) and `test_variants_reconcile_with_record` (skips, saying so, when `LEVEL_STUDY_MAPS` or `LEVEL_STUDY_BARS` is unset; writes `variants-reconciliation.txt` beside `reconciliation.txt` when `LEVEL_STUDY_OUT` is set).
- [ ] **Step 2:** Run: `python -m pytest tests/scripts/test_level_study_trades.py -q -k variants_reconcile` (expect the hermetic test to PASS or to fail on named rows, and the gated test SKIPPED. If the six committed sessions hold no row of a part, say so in the test's own assertion message and cover that part with a written session.)
- [ ] **Step 3:** fix what the hermetic test shows in the rules or the command, each fix with its own failing unit test in the task that owns the rule. A difference that is the record's own (a deviation of the scratch harness from production's rules) becomes a named cause, never a change to a rule.
- [ ] **Step 4:** Run: `python -m pytest tests/scripts/test_level_study_trades.py tests/gcp/test_playbook_rules.py -q` (expect PASS, three input-gated tests SKIPPED)
- [ ] **Step 5:** Commit: `test(level-study): reconcile the new rules with the record's outputs`

## Task 11: The checks that need the pinned inputs
Spec: Design 6; Risks, "A default run that moved". Advances done_when[2] and done_when[5].

**Inputs (found and hash-checked on 2026-12-12).**

- Pinned maps of #2180 (the record's census maps, with `extra`): `/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/work/maps` (`IWM.jsonl`, `QQQ.jsonl`, `SPY.jsonl`; sha256 `48815482729b83d432a6e0a7e443325a816815813835b82cc43cf19a57de5e18`, `44c12269c80fa7525840e161ee458c5b8660f6c7de3f3740a27814b1bbade317`, `9c026845d4dcecad546f7b9a172642192d2086de5c599365351af25cf302d4e3`, the hashes the test file's comments name).
- Pinned bars of #2180: `/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/wf/private`.
- Main's own default runs over the decision set, written at origin/main 0d8db1133 on 2026-12-11: `/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/exp-1211/clean-structural-v1/trades.csv` (sha256 `9f923ee6a451c6a8d17fa6410b7d9add9ceb5aa468e238b2c4f95c6706f528d0`, 14,976 rows, 3,609 traded) and `.../exp-1211/clean-five-minute-floored-v1/trades.csv` (sha256 `5a0051bc13c7385b32e0b5aefdcd97ac208f63f909cfad67ef3ab43b05c71c1e`).

- [ ] **Step 1:** Run:
  ```
  S=/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad
  LEVEL_STUDY_MAPS=$S/work/maps LEVEL_STUDY_BARS=$S/wf/private LEVEL_STUDY_OUT=$S/feat-reruns-out/reconcile \
    python -m pytest tests/scripts/test_level_study_trades.py::test_reconciles_with_record \
    tests/gcp/test_playbook_rules.py -q -s -k "reconciles_with_record or records_opened_through_rows"
  ```
  Expect PASS with `test_reconciles_with_record`'s cause counts as on main (the test asserts them; no literal in it is edited). This is the spec's check that a default run did not move.
- [ ] **Step 2:** Run:
  ```
  S=/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad
  LEVEL_STUDY_MAPS=$S/work/maps LEVEL_STUDY_BARS=$S/wf/private LEVEL_STUDY_OUT=$S/feat-reruns-out/reconcile \
    python -m pytest tests/scripts/test_level_study_trades.py::test_variants_reconcile_with_record -q -s
  ```
  First run: expect FAIL listing the rows without a cause and the count per cause. Classify each group: a defect of a new rule (fix it in its own task's file, failing unit test first), or a deviation of the record's harness (a named cause with a definition and a hermetic case). Write the per-cause counts into the test as literals. Rerun until PASS.
- [ ] **Step 3:** If rows stay unexplained after every group has been read, stop. Do not add a cause that only restates the difference, and do not widen a tolerance. Report the rows to the owner with one question: whether done_when[5] is to be met by a further named cause they accept, or the PR is to be cut down (the spec's Risks: "the test fails and the PR says which").
- [ ] **Step 4:** the default run against main, row for row, over the decision set (the two baseline runs of Task 12 are these runs; do them now):
  ```
  S=/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad
  BASE="--maps $S/full-1208/maps --bars-dir $S/bars-1208 --entry confirmed-close-v1 --filter day-type-v1 --exits t1-or-loss-v1,ratchet-v1,hold-v1 --touch touch-extremes-v1 --levels map"
  python -m scripts.analysis.level_study.trades $BASE --stop structural-v1 --out $S/feat-reruns-out/d/base-structural
  python -m scripts.analysis.level_study.trades $BASE --stop five-minute-floored-v1 --out $S/feat-reruns-out/d/base-five
  ```
  Then compare each ledger with main's over main's columns (a read, not a rule): with pandas, read both with `dtype={"day": str}`, take the columns of main's file in main's order, and `pandas.testing.assert_frame_equal(branch[main.columns], main, check_exact=True)`; then assert the six new columns hold `brief-trigger-v1`, `map`, empty, the count of T columns filled on rows that reached the ladder, 1 and `none`. Expect: equal, 14,976 rows, 3,609 traded, and the spec's baseline table (2,077 trades at +0.044 (0.027) over 4,122 ticker-days; 1,155 at +0.074 (0.034) over 2,220; 377 at +0.087 (0.062) over 702). If origin/main's `trades.py` or `lib/playbook_rules.py` moved after 0d8db1133, rerun main's two runs from a clean checkout of the new main first.
- [ ] **Step 5:** Commit the cause counts and any fix: `test(level-study): pin the variant reconciliation's cause counts`

## Task 12: The decision-set runs
Spec: Design 5; Design 3 (the splits); Design 7. Advances done_when[6].

**Inputs (found and hash-checked on 2026-12-12).** Maps: `/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/full-1208/maps` (`maps-IWM.jsonl`, `maps-QQQ.jsonl`, `maps-SPY.jsonl`; sha256 equal to the spec's three). Bars: `/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/bars-1208` (435 parquet files; the sha256 of the sorted `sha256sum *.parquet` listing is `ecd520e9738966d64c3732a6e0a9005ddf0ef5e54bbf13abe228e2808d8a1fef`, the spec's). Recheck both before the first run and stop on a difference.

**Outputs.** `/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/feat-reruns-out/d/<run>/` holds `trades.csv` and `manifest.json`; `<run>/tables/` holds the aggregate tables and `comparison.json`.

Runs are made once, from a clean working tree at the commit that will merge (the manifest records `git_commit`). A code change after a run means every run is made again; no single run is repeated with anything changed but the code under review.

Every command starts from:
```
S=/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad
O=$S/feat-reruns-out/d
BASE="--maps $S/full-1208/maps --bars-dir $S/bars-1208 --entry confirmed-close-v1 --filter day-type-v1 --exits t1-or-loss-v1,ratchet-v1,hold-v1 --touch touch-extremes-v1 --levels map"
T="python -m scripts.analysis.level_study.trades"
A="python -m scripts.analysis.level_study.aggregate --periods 2017-2022,2023-2025,2026"
```

| Run | trades options after `$BASE` | aggregate after `$A --trades $O/<run>/trades.csv --out $O/<run>/tables` |
|---|---|---|
| `base-structural` | `--stop structural-v1` | (none) |
| `base-five` | `--stop five-minute-floored-v1` | (none) |
| `c01` | `--stop structural-v1 --trigger nearest-any-v1 --ladder full-v1` | `--cohort ladder_source --compare $O/base-structural/trades.csv` |
| `c02` | `--stop structural-v1 --trigger nearest-any-floored-v1 --ladder full-v1` | the same |
| `c03` | `--stop structural-v1 --trigger nearest-structural-v1 --ladder full-v1` | the same |
| `c04` | `--stop structural-v1 --ladder full-v1` | the same |
| `c05` | `--stop structural-v1 --ladder nearest-first-v1` | `--compare $O/base-structural/trades.csv` |
| `c06` | `--stop structural-v1 --ladder brief-plus-guides-v1` | the same |
| `c07` | `--stop structural-v1 --ladder brief-plus-mids-v1` | the same |
| `c08` | `--stop structural-v1 --ladder builder-unspaced-v1` | `--cohort ladder_source --compare $O/base-structural/trades.csv` |
| `c09` | `--stop structural-v1 --reentry after-stop-v1` | `--cohort attempt --compare $O/base-structural/trades.csv` |
| `c10` | `--stop five-minute-floored-v1 --reentry after-stop-v1` | `--cohort attempt --compare $O/base-five/trades.csv` |
| `o01` | `--stop five-minute-floored-v1 --trigger nearest-any-v1 --ladder full-v1` | `--compare $O/base-five/trades.csv` |
| `o02` | `--stop five-minute-floored-v1 --trigger nearest-any-floored-v1 --ladder full-v1` | the same |
| `o03` | `--stop five-minute-floored-v1 --trigger nearest-structural-v1 --ladder full-v1` | the same |

`o01` to `o03` are the spec's observations. Their `comparison.json` reads `not evaluable` by construction (none is one of the ten); it is run only for its `periods` block, which holds R per day in R and in ATR for both ledgers. They decide nothing and the PR body says so.

- [ ] **Step 1:** recheck the input hashes; confirm `git status --porcelain` is empty; note the commit.
- [ ] **Step 2:** run the fifteen trades commands, at most two at a time (each as `$T $BASE <options> --out $O/<run>`). Expected per run: 14,976 rows for every run but `c09` and `c10` (14,976 plus one per second attempt written); about 100 s each at the rate of 2026-12-11 (no run of a new rule has been timed; the manifest's `wall_clock_s` is what the PR body reports).
- [ ] **Step 3:** run the aggregate commands. Expected: each `tables/` holds the tables main writes, `r_per_day.csv`, the cohort tables where asked, and `comparison.json`.
- [ ] **Step 4:** checks before anything is read as a result: every `comparison.json` of `c01` to `c10` names its number in `comparison`; none is `not evaluable` for a comparability reason (touch source, stop rule, measured sessions, baseline identity) - such a reason is a defect, stop and fix; `c01` to `c03` show `guides_unavailable_sessions` of 279 in their manifests (the spec's count; a different count is reported, not adjusted); `c07`'s manifest counts the midpoints left out; the baselines' numbers in every `periods` block equal the spec's table.
- [ ] **Step 5:** record for each run: the ledger's sha256, `rows`, `traded_rows`, `wall_clock_s` and `git_commit` from the manifest. Nothing is committed in this task.

Capacity (rule 0), restated for the PR body: volume 14,976 side-rows a run over 435 monthly parquet files; velocity none (no database, no network; local files); wall-clock about 15 runs at about 100 s, about 25 minutes run one at a time. No job, no schedule, $0.

## Task 13: The reconciliation-set runs and the PR-body tables
Spec: Design 6, last bullet; done_when[6]. Advances done_when[6].

Comparisons 1 to 5 over the pinned inputs of #2180, with `--levels map` and with `--levels map-and-extra`, beside the clean baseline over the same inputs. These runs decide nothing: no `--compare` is run on them, and `aggregate --compare` would return `not evaluable` for a `map-and-extra` ledger in any case.

```
S=/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad
P=$S/feat-reruns-out/p
BASE="--maps $S/work/maps --bars-dir $S/wf/private --entry confirmed-close-v1 --filter day-type-v1 --stop structural-v1 --exits t1-or-loss-v1,ratchet-v1,hold-v1 --touch touch-extremes-v1"
T="python -m scripts.analysis.level_study.trades"
A="python -m scripts.analysis.level_study.aggregate --periods 2017-2022,2023-2025,2026"
```

| Run | trades options after `$BASE` |
|---|---|
| `base` | `--levels map` |
| `c01-map`, `c01-extra` | `--trigger nearest-any-v1 --ladder full-v1 --levels map` / `--levels map-and-extra` |
| `c02-map`, `c02-extra` | `--trigger nearest-any-floored-v1 --ladder full-v1` with each level set |
| `c03-map`, `c03-extra` | `--trigger nearest-structural-v1 --ladder full-v1` with each level set |
| `c04-map`, `c04-extra` | `--ladder full-v1` with each level set |
| `c05-map`, `c05-extra` | `--ladder nearest-first-v1` with each level set |

- [ ] **Step 1:** run the eleven trades commands (at most two at a time), then `$A --trades $P/<run>/trades.csv --out $P/<run>/tables` for each. Expected: 14,016 rows a run; `base` gives 3,591 traded rows (the 2026-12-10 addendum's clean baseline on these inputs; a different count is a defect in the default path, stop).
- [ ] **Step 2:** write the PR-body tables from the files, with no hand arithmetic beyond formatting:
  - **Inputs:** the three map hashes and the bars listing hash of each set.
  - **The two clean baselines** (decision set): traded rows, first-rung reach, mean ratchet and hold R with standard errors, R per day, for 2017-2022, 2023-2025 and 2026 (from `tables/`), and R per day in ATR (from any `comparison.json`'s baseline block under that stop).
  - **The ten comparisons:** for each, the same measures for the three periods, R per day in R and in ATR, and its `comparison.json` verbatim in a fenced block. For `c09` and `c10` also the attempt 2 rows by period (from the `attempt` cohort tables).
  - **Observations:** `o01` to `o03`, the same measures, headed as observations that decide nothing.
  - **Splits:** `c04` and `c08` by `ladder_source` (`levels` against `levels-on-blank`; `unspaced` against `unspaced-on-blank`), from the cohort tables.
  - **Reconciliation set:** the eleven runs, traded rows, first-rung reach, mean ratchet and hold R with standard errors and R per day by period, `map` beside `map-and-extra` beside `base`.
  - **Reconciliation:** the count per cause from `variants-reconciliation.txt` and the unchanged counts of `reconciliation.txt`.
  - **Wall-clock:** each run's `wall_clock_s`, and each ledger's sha256.
- [ ] **Step 3:** save the assembled body text to `/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/feat-reruns-out/pr-body.md`. Nothing is committed in this task.

Capacity: 11 runs at about 100 s over 14,016 side-rows each, about 20 minutes one at a time.

## Task 14: The records
Spec: done_when[7]. Advances done_when[7].

**Files:** modify `docs/EXPERIMENT_REGISTRY.md` and the registry export it feeds; `docs/product/02-FEATURE-CATALOG.md`; `docs/product/12-PR-ISSUE-TRACEABILITY.md`; `docs/product/03-SITE-TRACEABILITY.md`; `docs/review-evidence/site-source-snapshot.json`; `scripts/analysis/level_study/__init__.py` (its docstring, if it lists the commands' options).

- [ ] **Step 1:** `docs/EXPERIMENT_REGISTRY.md`, the row "Rule-based trade rules, versioned (no ML)": name the trigger rules (`brief-trigger-v1`, `nearest-any-v1`, `nearest-any-floored-v1`, `nearest-structural-v1`), the five new ladders, the re-entry gates (`after-stop-v1`, `after-losing-ratchet-v1`), `--levels map` and `map-and-extra`, and `aggregate --compare` with its `comparison.json`, linking this spec. Run `python3 scripts/gate/export_model_registry.py` and commit the regenerated file with the row.
- [ ] **Step 2:** open the draft PR (title `FEAT-STRAT-001: rerun the level study's E3, E8 and E13 under production's rules`; body from Task 15, step 4) so its number exists; set `pr:` in this plan to the number.
- [ ] **Step 3:** `docs/product/02-FEATURE-CATALOG.md`, the `### FEAT-STRAT-001` record: Status gains one clause for this PR (the trades command also takes a trigger rule, five more ladders and a second attempt, and `aggregate --compare` evaluates the frozen rule of this spec; link the PR and the spec); Last reviewed becomes the date of the edit; the Code and Tests fields name nothing new unless a file was added (none is, apart from fixtures).
- [ ] **Step 4:** `docs/product/12-PR-ISSUE-TRACEABILITY.md`: one line under the FEAT-STRAT-001 PR lineage, after #2228, in the form of the lines above it: `- [#NNNN](url) *evolution*: ... ([spec](../superpowers/specs/2026-12-12-feat-strat-001-level-study-reruns.md))`.
- [ ] **Step 5:** `docs/product/03-SITE-TRACEABILITY.md`, the (FEAT-STRAT-001, DASHBOARD-01) implementation-source note: the cell begins `source_identity_sha256=<hash>; `, then this change's prose, then the cell's earlier prose kept after `Earlier: `. Sequence: read the current source identity, update the note cell, commit, then
  `python3 scripts/maintenance/doc_source_snapshot.py produce --policy-ref origin/main --source-ref HEAD --output docs/review-evidence/site-source-snapshot.json`, commit the sidecar, then
  `python3 scripts/maintenance/doc_source_snapshot.py verify --policy-ref origin/main --source-ref HEAD --record docs/review-evidence/site-source-snapshot.json --max-seconds 5 --max-input-bytes 16777216 --max-entries 20000` (expect it to verify). Redo the sequence after any later change to a watched source and after any merge of main into the branch; the baseline must equal current main at verification.
- [ ] **Step 6:** Commit: `docs(product): record the level study reruns` (and the sidecar commit as its own: `docs(review-evidence): refresh the site source snapshot`)

## Task 15: Close
Spec: done_when[7] and done_when[6]. Advances done_when[7], done_when[6].

- [ ] **Step 1:** Run in the background with a timeout of at least 60 minutes: `make test` (expect PASS; about 40 minutes; on a wall-clock failure of a gate test tracked in #2030, rerun that test alone, then `make test` again; any other failure is fixed, not skipped).
- [ ] **Step 2:** the untouched files: `git diff --name-only origin/main...HEAD -- gcp/premarket_playbook_resolver.py gcp/signal_monitor.py gcp/premarket_brief.py lib/strat_levels.py lib/bar_prints.py scripts/analysis/level_study/maps.py` (expect no output). `python -m pytest tests/gcp/test_playbook_rules.py -q -k "touch_source or import_only"` (expect PASS: by AST the rules module reads no bar high or low).
- [ ] **Step 3:** `python3 scripts/maintenance/docs_audit.py` on the branch and on a clean checkout of origin/main (expect the branch to report nothing origin/main does not). `python3 scripts/gate/spec_gate.py --pr origin/main` (expect pass).
- [ ] **Step 4:** the PR body: links to the spec and to this plan by exact path; each of the eight done_when items as a `- [ ]` line beginning with the item's own text, ticked only with its evidence beside it; the tables of Task 13; a Capacity section with the three numbers (volume 14,976 and 14,016 side-rows a run; velocity no database, network or job; wall-clock the measured seconds of each run against no task timeout, since nothing is deployed) and $0 a month; the choices made under "Open points the spec does not settle", each in one line; what was not checked. If the runs of Tasks 12 and 13 predate the final commit, they are made again first.
- [ ] **Step 5:** push, mark the PR ready, and follow CLAUDE.md 2.5: read the review comments before CI, record each Codex review type's first-review SHA in a PR comment when its row first reads Completed, answer and resolve every thread, at most two review rounds.
- [ ] **Step 6 (after the merge, on a docs branch):** this plan's `status: done`; and the record's dated addendum with `comparison.json` and the tables (spec, Design 5, last paragraph). The addendum is not part of this PR.

## Open points the spec does not settle

Each is the conservative reading this plan takes. None changes a done_when item. The PR body lists them.

1. **"No assertion changed" against a registry-set assertion.** done_when[1] says the existing `brief-v1` and `guides-on-blank-v1` tests pass "with no assertion changed". `TestLadders::test_rule_versions_and_registration` asserts `set(rules.LADDER_RULES) == {"brief-v1", "guides-on-blank-v1"}`, which cannot hold once five rules are registered. Reading: that one set is extended to seven names; no assertion about what either rule returns changes.
2. **The ledger's column list.** Three existing assertions compare `list(ledger.columns)` with `MAIN_COLUMNS + NEW_COLUMNS`. done_when[2] requires four new columns on every row and done_when[3] an `attempt`. Reading: the right side gains `RERUN_COLUMNS`; main's columns keep their order and values.
3. **"Refuses" against "not evaluable".** done_when[4] says `--compare` "refuses two ledgers that differ in touch source, stop rule or measured sessions"; Design 5 says such a comparison "is 'not evaluable'". Reading: `comparison.json` is written with the outcome `not evaluable` and the reason; the command does not exit with an error. A file that is not a ledger of this branch (a missing column) is an error.
4. **Strictly beyond, in floats.** The spec says "strictly"; the record's script used a tolerance of 1e-9, and the spec lists the difference as not checked. A bare `>` on floats puts a level that is exactly 0.10 ATR away in decimal on the far side (review focus 1), which is the opposite of what done_when[0] tests. Reading: `LEVEL_TOLERANCE = 1e-9` on every level comparison of the new rules, which is the record's own and makes "exactly at" hold for prices at the cent.
5. **"Merged at the cent" and the map's prices.** About 8% of map targets are not at a cent, and the record's script kept them as they were. Reading: a map target keeps the map's price; a guide or a midpoint is added at its cent and is not added when a map target already holds that cent. On the census maps no guide or midpoint shares a cent with a different map target price on any side with targets (0 of 11,265, read from the maps), so this reading and the record's give the same ladders there.
6. **What `brief-plus-mids-v1` needs.** Design 3 says the ladder signature gains "the level set as a keyword". The midpoint ladder needs range ends (`pre_high` and `pre_low` are record fields, not levels) and `builder-unspaced-v1` needs `targets_unspaced`. Reading: three keywords (`levels`, `ranges`, `unspaced`). And because Design 1 makes a session without guides a measured day without a trade "for a rule that reads the level set or the guides", and the midpoint ladder reads neither, `brief-plus-mids-v1` and `builder-unspaced-v1` trade the 279 sessions of 2017 whose guides are unavailable; `brief-plus-guides-v1`, `full-v1`, `nearest-first-v1` and the nearest triggers do not.
7. **The column for "whether the map gave the side a target".** The spec names no column. Reading: `ladder_source` says it (`levels` or `levels-on-blank`; `unspaced` or `unspaced-on-blank`), and `aggregate --cohort ladder_source` writes the split.
8. **Condition 4's arithmetic.** The spec gives the unit and the threshold. Reading: the dates are every date from 2023-01-01 on with a measured ticker-day; a date without a trade in a ledger counts 0.0 for it; the standard error is the sample standard deviation (`ddof=1`) over the square root of the number of dates (`study_common.mean_se`); the condition also requires the mean to be above zero, so two identical ledgers do not meet it; fewer than two dates is `not evaluable`.
9. **What `--compare` holds fixed, and the precedence of outcomes.** Reading: it checks that the baseline is the baseline, that both ledgers are on `touch-extremes-v1` with `--levels map`, and that the variant is one of the ten rows of Design 5 ("Ten comparisons are made, no others"); anything else is `not evaluable`. `not evaluable` takes precedence over `not a candidate`. "Decision set only" cannot be checked from a ledger and is held by Task 13 running no `--compare` (and by `level_set` for the `map-and-extra` runs). Conditions 1, 2, 3 and 5 are compared with no tolerance.
10. **Status under `brief-trigger-v1` when the map has a trigger and no stop.** The spec lists `no_stop` among the statuses. Seven such sides exist on the decision set (read from the maps), and main's code enters them, filters them and skips them at the stop rule under `structural-v1`; its five-minute stop does not read the map's stop at all. Reading: `brief-trigger-v1` returns `ok` with a None stop, so a default run stays main's row for row; `no_stop` is returned by the nearest rules only, where the side is skipped before the entry, as the record's variant existed only with both a trigger and a stop.
11. **The full ladder's rung count under the brief's trigger.** done_when[5] names "each nearest-level rule's trigger and stop and the full ladder's rung count". The record's output also holds the full ladder under the brief's trigger (its P1 row), which is comparison 4's ladder. Reading: the reconciliation also asserts that rung count; it is one more check, on the rule comparison 4 judges. The owner may drop it.
12. **`--levels` in the E13 reconciliation.** Design 6's E13 bullet names no level set. The record's nearest-first ladder read the set with `extra`. Reading: `nearest-first-v1` is reconciled under `map-and-extra`; the two "plus" ladders read no level set.
13. **Measures for the reconciliation-set runs.** done_when[6] lists the measures for the ten comparisons and says the pinned runs stand "beside the clean baseline over the same inputs". Reading: the same tables without `comparison.json` and without the ATR measure, which only `comparison.json` computes.
14. **`trigger_names` and T1 to T3 where nothing is defined.** Reading: `trigger_names` is empty under `brief-trigger-v1` (the rule is not given the map's trigger name); under a nearest-level trigger a row that never reaches the ladder has NaN in T1 to T3.
15. **A second attempt that a stage other than the cutoff or the filter refuses** (no later confirming close, a fill at or beyond the stop, a ladder that is not ok). Design 4 names the cutoff and the filter. Reading: these write no row either and are counted in the manifest under their own reasons, so every attempt 2 row is a traded row.
16. **Re-entry needs the ratchet exit.** Both gates read the first attempt's ratchet exit. Reading: `--reentry` other than `none` without `ratchet-v1` in `--exits` is refused by name.
17. **An ok map record without a reference.** None exists in either set. Reading: a nearest rule raises a ValueError naming the day (the record's script passed over such a day; passing over it silently is what CLAUDE.md 3.7 forbids).
18. **Where the `ten_minute` refusal is tested.** done_when[3] lists it under `tests/scripts/test_level_study_trades.py`. Reading: the test lives there.

## Not found, not checked

- **Issue #2030's text** was not found in the repository's docs; the hazard above is as the task named it.
- **No new rule has been run.** Every count this plan expects from a new rule (279 unavailable sessions, the reconciliation closing, the second attempts under production's rules) is the spec's or the record's, not a measurement.
- **Whether the reconciliation closes.** The record's E13 and E8 rows were produced with the harness's own deviations; the existing causes may not cover every row of the three new ladders. Task 11, step 3, says what happens then.
- **Whether the six committed reconciliation sessions hold a row of each of the three parts.** Task 10, step 2, covers the case that they do not.
- **Whether any existing test asserts the full key set of a manifest or the file list of an aggregate run.** If one does, it is extended by the new keys only and the PR says so.
- **The archive in cloud storage** was not read (no GCP call). The local tarball's sha256 equals the spec's.
- **Memory and wall-clock of a run under a new rule.** Not measured; each manifest reports the seconds.
- **The exact catalog and registry wording.** Task 14 gives the content; the sentences are written against the files as they stand on the day.
- **`make test` was not run for this plan.**

## Self-review

- done_when[0]: Task 1. [1]: Tasks 2 and 3. [2]: Tasks 4, 5 and 11. [3]: Tasks 6 and 7. [4]: Task 8. [5]: Tasks 9, 10 and 11. [6]: Tasks 12, 13 and 15. [7]: Tasks 14 and 15.
- Names used in more than one task are fixed in "Names this plan fixes".
- No step runs or imports an archived script; the fixtures are cut from saved output files by a pandas read and a filter.
