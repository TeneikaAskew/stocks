---
feat_id: FEAT-STRAT-001
req_ids: [REQ-REPLAY-001, REQ-REPLAY-002, REQ-DATA-001, REQ-DATA-003, REQ-CAP-001, REQ-CAP-002]
issues: []
site_source_notes: [DASHBOARD-01]
canvases: []
done_when:
  - "tests/gcp/test_premarket_playbook_resolver.py::TestRungRecord passes for rule rung-record-v1 as Design 2 to 6 define it: the rung list of a side (gating targets from the row's t1..t3 columns, plan targets, the levels the basis side lists as passed over by the spacing and the map's ATR guides, strictly beyond the trigger, nearest first, one rung per cent) with rungs_source and guides_status; the open window (bars after the fill bar through the bar the trade ended on, without a bar on which the stop ended it, NaN touch values ignored, a flagged wick never counted); best_price; rung_reached; fraction_to_t1 truncated to four decimals, null and never 0 when the policy has no T1 beyond the fill, exactly 1 on a first-target side if and only if its end is t1, above 1 allowed under thirds; and every end label of both closed sets driven by its own synthetic session"
  - "tests/gcp/test_premarket_playbook_resolver.py::TestRungRecord::test_iwm_2026_11_17_fixture passes: resolve_one, driven with the committed row of tests/fixtures/level_study/stored_rows_2026-10-01_2026-11-18.csv and the bars of tests/fixtures/level_study/bars/IWM-2026-11.parquet, binds an outcome_rungs value whose four policy blocks carry the end, end_ts, best_price, t1_price, fraction_to_t1 and rung_reached of this spec's Design 7 table"
  - "tests/gcp/test_premarket_playbook_resolver.py::TestRungRecord::test_existing_columns_keep_their_values passes: on every session the class uses, each parameter resolve_one binds other than outcome_rungs, outcome_resolved_at and outcome_resolver_version equals the value origin/main 83cc0665 binds for the same inputs, read from a committed snapshot the PR names; and every test of the file that exists on main passes with no assertion changed except the four lines that pin the version string"
  - "tests/gcp/test_premarket_playbook_resolver.py::TestRungRecord::test_record_agrees_with_stored_labels passes: on every session of the file, first_target is null unless entry_status is filled and its end is t1 or stop exactly when exit_reason is, a close label exactly when exit_reason is close; thirds is null unless plan_entry_status is entered with a plan exit, and its end is the one Design 6 derives from the plan exit labels"
  - "gcp/schema.sql adds outcome_rungs JSONB to premarket_analysis with ADD COLUMN IF NOT EXISTS, nullable, no default, and to no other table; tests/gcp/test_premarket_playbook_resolver.py::test_schema_adds_outcome_rungs_nullable_without_default passes; no existing column's definition changes"
  - "tests/gcp/test_premarket_playbook_resolver.py::TestDryRun passes: with PLAYBOOK_RESOLVE_DRY_RUN=true and PLAYBOOK_RESOLVE_DATE set, main and resolve_one open no write transaction (the recording engine sees no begin and no UPDATE), on the self-healing derive path too; an already resolved row is computed without PLAYBOOK_RESOLVE_FORCE; one log line carries the record and one names each existing outcome column whose recomputed value differs from the stored one; without PLAYBOOK_RESOLVE_DATE the run exits 1 before any query; with the variable unset the run binds what it binds on main plus outcome_rungs"
  - "tests/api/test_brief_level_break_response.py::test_outcome_rungs_does_not_change_the_brief_response passes: GET /api/dashboard/brief/{ticker} returns the same body for a premarket_analysis row with an outcome_rungs value and for the same row without one"
  - "tests/gcp/test_playbook_rules.py::test_rules_module_is_import_only passes with gcp/premarket_playbook_resolver.py and tests/gcp/test_premarket_playbook_resolver.py taken out of its list of files held equal to origin/main and every other assertion as on main: the resolver still does not import lib/playbook_rules.py"
  - "The PR body gives the rule 0 capacity lines (Volume, Velocity, Wall-clock, Cost) with the measured size of the outcome_rungs value on the fixture sessions, and, for owner decision 2, the read-only query (run id named) listing every resolved ticker-date with its stored outcome_resolver_version and whether its level_basis is v3 or later, with the exact PLAYBOOK_RESOLVE_DATE, PLAYBOOK_RESOLVE_TICKERS and PLAYBOOK_RESOLVE_DRY_RUN=true invocation for each, printed and none of them executed by the PR"
  - "make test passes; gcp/premarket_brief.py, gcp/signal_monitor.py, gcp/signal_monitor_eod_resolver.py, gcp/deploy.sh, lib/strat_levels.py, lib/bar_prints.py, lib/playbook_rules.py and platform/ are not in the PR's diff; 02-FEATURE-CATALOG FEAT-STRAT-001 record shows Status and Last reviewed for this PR and names outcome_rungs and RESOLVER_VERSION 2026-12-10.v6, 12-PR-ISSUE-TRACEABILITY lists it, 03-SITE-TRACEABILITY's implementation-source note for (FEAT-STRAT-001, DASHBOARD-01) carries the source identity with docs/review-evidence/site-source-snapshot.json verified, the branch run of python3 scripts/maintenance/docs_audit.py reports nothing that origin/main does not, and python3 scripts/gate/spec_gate.py --pr origin/main passes"
status: draft
supersedes: null
---

# The playbook resolver records the rung reached, the fraction of the way to T1 and how the trade ended

The "Resolver" item of Phase 3 of the level study delivery program (`docs/plans/2026-11-30-level-study-delivery-program.md`): the nightly premarket playbook resolver "records which rung was reached, the fraction of the way to T1, and how the trade ended, for both the first-target and the thirds policies, so 'T1 missed' stops being the only label." This document is a specification only. It changes no code and no data. Every claim about code below was read on `origin/main` 83cc0665 (2026-12-10); every measurement names the day and the run it came from; what was not checked says so in the last section.

## The owner's constraints, kept throughout

1. No costs, fees or slippage anywhere. Price on the chart only.
2. No change to what the brief publishes, to the monitor, or to any existing stored label's meaning. Existing columns keep their values.
3. A missing value is stored as NULL end to end, never 0 or a default (CLAUDE.md 3.7).

## Problem

The resolver scores each side of a brief row under two policies and stores what each one booked. It does not store how far the trade got before it ended.

**What it stores today** (`gcp/premarket_playbook_resolver.py`, `RESOLVER_VERSION = '2026-11-30.v5'`, line 113; columns in `gcp/schema.sql` lines 1882 to 2008 and 2359 to 2361, on `premarket_analysis` only):

| Group | Columns, per side (`calls_`, `puts_`) | What they say |
|---|---|---|
| Touches | `trigger_hit_ts`, `t1_hit_ts` to `t3_hit_ts`, `stop_hit_ts`, `time_to_t1_min`, `reversal_after_trigger` | First touch of the trigger, each gating target and the stop, walked from the trigger bar to the close (`resolve_leg`, lines 374 to 408) |
| Excursion | `mfe_pct`, `mae_pct` | Farthest touch for and against, as a percent of the trigger price, over the same whole window (lines 366 to 385, 415 to 421) |
| First-target policy | `entry_status` (`filled`, `gap_through`, `not_triggered`, `invalid_stop`), `fill_price`, `exit_reason` (`stop`, `t1`, `close`), `eod_pnl_pct`, `eod_pnl_dollar` | Rule `cross-fill-t1-v1`: all out at the first of the stop or T1, else the last close (`_traded_exit`, lines 435 to 495) |
| Thirds policy | `plan_entry_status` (`entered`, `opened_through`, `late_cross`, `no_cross`, `no_trigger`), `plan_fill_price`, `plan_fill_ts`, `plan_r`, `plan_r_status`, `plan_t1_hit_ts` to `plan_t3_hit_ts`, `plan_exit` (one label per leg: `t1`..`tN`, `stop`, `close`) | The brief's published exit plan, one leg per plan target (`resolve_plan`, lines 516 to 633) |
| Row | `outcome_resolved_at`, `outcome_resolver_version`, `misprint_rule`, `misprints_ignored` | When, under which version, and the touch rule honoured |

Three gaps follow from that.

1. **The touch and excursion columns cover the whole rest of the session, not the trade.** `resolve_leg` keeps walking after the stop, so `t1_hit_ts` and `mfe_pct` include what price did after the trade was over. Run on 2026-12-10 through `resolve_leg` and `resolve_plan` at 83cc0665, two synthetic sessions with the same trigger 100, stop 99 and T1 102, one that ran 80% of the way to T1 before the stop and one that went straight to the stop, both followed by the same run through T1 after the stop, store the same values in every column: `filled`, fill 100.0, `stop`, -1.0%, a `t1_hit_ts` on the bar after the stop, `mfe_pct` 3.2, plan exit `stop,stop,stop`, `plan_r` -1.0. A stored row cannot tell the two apart.
2. **A side that did not reach T1 has one label.** On the live rows (run db-query-ksgxf, 2026-12-10), 221 first-target sides filled (calls 97, puts 124); 106 of them ended `stop` or `close` (calls 29 and 23, puts 35 and 19), and 24 of those 106 carry a `t1_hit_ts`: a touch the policy did not count as an exit, on the fill bar or after the trade had ended. Under thirds, 57 sides entered with a published plan: 24 ended `stop,stop,stop` and 19 `close,close,close`. The level study measured what sits under those labels on ten years of bars (record section 8, on the branch `docs/level-study-phase2-record` at 656136da): of trades that missed T1, 38% got between 0 and 25% of the way, 28% between 25% and 50%, 19% between 50% and 75% and 14% past 75%; 58% ended at the stop, 25% were open at the close ahead and 18% behind. Production stores none of it.
3. **A blank card has no ladder to be scored against.** The row of IWM 2026-11-17 (run db-query-tmmh9) has a puts trigger 270.74, no plan target (`puts_plan_t1_price` NULL), and a thirds outcome of `close,close,close`, `plan_r` 1.3984. Price reached the first ATR guide below the trigger that morning. The record's 2026-11-30 addendum names this row: "what is missing is the record of which rungs it reached".

## Non-goals

- No cost, fee or slippage term. The new fields are prices, a ratio of prices and labels.
- No change to the brief, its Discord or API output, the card, the signal monitor or the EOD resolver. Nothing reads the new column in this PR. What the card shows is the Phase 3 card item's own spec.
- No change to what any existing column means or to the value the resolver computes for it. Rules `cross-fill-t1-v1`, the thirds plan and `touch-extremes-v1` are untouched.
- No new exit, stop or entry rule, and no import of `lib/playbook_rules.py` into the resolver. Promoting a study rule is its own spec (that module's docstring says so).
- No re-resolution of stored rows by the PR. Design 10 says what the owner may start afterwards.
- No new job, schedule or `gcp/deploy.sh` change.

## Decisions for the owner

Decision 1 is a schema change and needs an explicit yes; the implementation does not start without it. Each of the others takes its first option unless the owner says otherwise.

1. **Where the record is stored.** There is no existing column that fits: the three JSONB columns of `premarket_analysis` (`ftfc_labels`, `tf_continuity_frames`, `level_basis`, run db-query-lrssx) are all written by the brief and are what it published, and putting new labels into `plan_exit` or `exit_reason` would change what those columns mean.
   - (a) One new column, `outcome_rungs JSONB`, nullable, no default, on `premarket_analysis` only, holding the record of Design 7. **Recommended.** The ordered rung list has a different length on every side, which typed columns cannot hold.
   - (b) Typed columns for the scalar fields (two sides, two policies, five fields: 20 columns) and no stored rung list. The index of the rung reached then means nothing without recomputing the list.
   - (c) No storage: the record is computed and logged by the nightly run and by the no-write mode only. No schema change; nothing to query later.
   - The migration is not a separate manual step in this repository: the Cloud Build trigger `apply-schema-on-change` (enabled, included files `gcp/schema.sql`, read with `gcloud builds triggers list` on 2026-12-10; `gcp/cloudbuild/README.md` line 33 gives its event as a push to main) builds from the merged commit and runs `apply-schema-migrations`. Under (a) or (b), merging the implementation PR is what adds the column, so the owner's yes to this decision comes before that merge.
2. **Older rows.** (a) None are touched at the merge. Rows resolved from the first nightly run after the deploy carry the record; earlier rows read NULL, which means not recorded. The PR publishes the candidate list and the no-write invocations (Design 10) so the owner can start a bounded re-resolution later. (b) After the deploy the owner starts the bounded re-resolution of the 69 live rows whose `level_basis` is v3 or later. (c) Of every resolved row. Under (b) and (c) a forced re-resolve restates the row's existing outcome columns under the current rules, so the no-write run goes first.
3. **The fill bar.** (a) The fill bar's own extreme does not count toward the rung reached or the fraction, as it does not count as a target under either policy today (resolver lines 493 and 622). (b) It counts, since on a bar that crossed the trigger the favourable extreme came after the cross. Under (b) a first-target side can read fraction 1 and end `stop`.
4. **The no-write mode** (`PLAYBOOK_RESOLVE_DRY_RUN`, Design 9). (a) It ships in this PR. (b) It ships first as its own small PR (CLAUDE.md 3.6 asks for the flag before the audit that needs it).
5. **The capability.** (a) FEAT-STRAT-001, the capability the program plan names for Phase 3's card and the one whose catalog record already holds the thirds scoring (Tests: `TestPlanOutcome`, `TestPlanInputs`, `TestSeededCutoff`). The plan's Resolver line names no capability itself. (b) FEAT-SIGNAL-001, whose catalog record lists `gcp/premarket_playbook_resolver.py` in its Code field. The file is shared: resolver versions v3 and v4 shipped under FEAT-STRAT-001 specs, v2 and v5 under FEAT-SIGNAL-001 specs. Under (b) this spec is re-cut under that ID.

## Approaches considered

- **Derive the record from stored columns in SQL.** Not possible: gap 1 above. The stored touches and excursions are not bounded by the trade.
- **Compute it in the study commands only** (`scripts/analysis/level_study/`). They score the study's own entry rule on private bars, not the stored brief rows under the resolver's two policies, and they store nothing.
- **Reuse `lib.playbook_rules.Exit.max_rung`.** It counts targets "through the exit bar" (line 354): from the fill bar itself and on the bar the stop ended the trade on (`_walk`, lines 392 to 398), neither of which the resolver's policies count, and importing that module into production is a promotion this item does not ask for.
- **A separate outcomes table keyed by row and policy.** A second place for one row's outcome, a join for every reader, and still a schema change. Rejected for one nullable column.
- **Chosen:** compute the record inside the resolver from the walks it already makes, and store it in one nullable column beside the columns it explains.

## Design

Rule name: `rung-record-v1`. It lives in `gcp/premarket_playbook_resolver.py` as pure functions over what `resolve_one` already holds in memory (the row, the basis, the session's bars with their touch values, the two outcomes of each side). `LegOutcome`, `PlanOutcome` and every value they carry stay as they are.

### 1. Terms

- **Side:** calls or puts of one `premarket_analysis` row.
- **First-target policy:** rule `cross-fill-t1-v1`. Its targets are the row's `t1_price` to `t3_price` columns, the gating targets (`level_basis.<side>.gate_targets`, the three ladder rungs after the trigger, unspaced; `lib/strat_levels.py` line 2949). Its T1 is the first of them strictly beyond the fill (resolver line 483).
- **Thirds policy:** the brief's published plan. Its targets are the plan targets (`level_basis.<side>.targets`, spaced; `plan_inputs`, lines 636 to 685). Its T1 is the first leg target strictly beyond the fill (resolver lines 611 to 614). This is the study's "structural T1"; a side with a trigger and no plan target is a blank card.
- The two T1s are different prices on many rows. On IWM 2026-11-17 calls the gating T1 is PDC 272.94 and the plan T1 is PWL 274.665. Every field below names the policy it belongs to.

### 2. The rung list of a side

One ordered list per side, shared by both policies. A side with no trigger has no list and no record (JSON null).

Sources, merged in this order, one rung per cent (`lib.strat_levels.price_cents`); a later source at a cent already present adds its tag and nothing else:

1. the gating targets `resolve_leg` was given (tag `gate_t` 1 to 3, the column number);
2. the plan targets `resolve_plan` was given (tag `plan_t`, the leg number);
3. the basis side's `skipped` levels, the structural levels the spacing passed over (`SideLevels.skipped`, `lib/strat_levels.py` lines 1811 to 1854);
4. the map's ATR guides for the side, `SessionLevels.from_basis(basis).to_level_map().atr_levels['up']` for calls and `['down']` for puts (lines 1971 to 1997).

Kept: rungs strictly beyond the trigger in the trade's direction. Order: nearest the trigger first. Each rung is `{name, price, kind, gate_t, plan_t}`, with `kind` either `structural` (sources 1 to 3) or `guide` (source 4), `name` null where no source names it, and both tags null where they do not apply.

A **structural checkpoint** is a `structural` rung with `plan_t` null on a side whose plan was published: a real level on the way that the plan did not make a target. The 09:25 card spec drafted on the branch `docs/spec-feat-strat-001-brief-card` (7bfbf266, a draft, not on main) defines the card's one checkpoint as the nearest structural level strictly beyond the trigger and nearer than T1, from the same three sources (`skipped`, `targets`, `gate_targets`). In this list that is the first `structural` rung, unless that rung is the plan T1 itself. On IWM 2026-11-17 both readings give PDC 272.94 for calls and PML 269.875 for puts. The list stores the tags, so the card's narrower reading is a filter on the same record, not a new one.

Sources 2 to 4 exist only for a row whose `level_basis` is readable under a current pick rule (v3, v4 or v5, `is_current_pick_rule`), the same basis `plan_inputs` already rebuilds, so nothing new is read from the database. Two fields say what the list was built from, so a short list is never read as "no level was there":

- `rungs_source`: `basis`, or `columns` when only the row's gating columns were available (no basis, or v1 or v2).
- `guides_status`: `ok`; `basis_unavailable` under `columns`; `not_in_basis` when the basis records no ATR rungs (`atr_levels` is None); otherwise the map's own status for the line or for that side's window, unchanged. An empty guide list means "none beyond the trigger" only under `ok`.

### 3. The open window and the best price

For one policy on one side, with the fill bar `i` and the bar `e` the trade ended on (first-target: the bar of the stop, of T1, or the last bar; thirds: the bar on which the last open leg exited):

- the window is the bars after `i` through `e`, without `e` itself when the stop ended the trade on it. This is the resolver's own order: targets count only from the bar after the fill, and a bar that touches the stop and a target is the stop's (resolver lines 486 to 494 and 617 to 627);
- every comparison reads `touch_high` for calls and `touch_low` for puts (rule `touch-extremes-v1`, computed once per row at resolver lines 803 to 806), never the stored high or low, so a flagged wick reaches nothing. A bar the rule leaves unjudged holds NaN and is ignored, as in the existing walks;
- `best_price` is the most favourable touch in the window, and the fill when the window is empty or never beyond the fill. When the trade is fully out at a target, `best_price` is that target's price (first-target end `t1`: T1; thirds end `all_targets`: the farthest leg target): the trade was not open beyond it.

Prices are stored as the walk compared them, unrounded.

### 4. Rung reached

`rung_reached` is the farthest rung of the list that is strictly beyond the fill and that `best_price` reaches (calls `best_price >= price`, puts `<=`, the walk's own comparison). It is stored as `{i, name, price, kind}`, `i` being the rung's position in the list from 0. It is null when no rung beyond the fill was reached. The rungs nearer than it were passed on the way, so one value answers "which rung".

### 5. Fraction of the way to T1

`fraction_to_t1 = (best_price - fill) / (T1 - fill)`, with T1 the policy's own T1 of Design 1 and the same formula for both directions (numerator and denominator change sign together).

- Unit: a plain ratio of two price distances. 0 is the fill, 1 is T1. Not a percent, not R, no notional.
- No T1: when the policy has no target strictly beyond the fill (a blank card under thirds, a row with no gating target under first-target), `fraction_to_t1` and `t1_price` are null. Never 0: 0 means "entered and never traded beyond the fill".
- Range: never below 0, since `best_price` is never behind the fill. First-target: at most 1, and exactly 1 if and only if the end is `t1`, because that policy is out at T1. Thirds: not capped; legs two and three stay open past T1, so 1.6 means the trade ran 60% of the fill-to-T1 distance beyond T1.
- Stored truncated to four decimals, so a value below 1 is never stored as 1.

### 6. How the trade ended

Closed sets, derived from the labels the policy already stored so the two cannot disagree.

First-target, present only when `entry_status = 'filled'`:

| `end` | When |
|---|---|
| `t1` | `exit_reason = 't1'` |
| `stop` | `exit_reason = 'stop'` |
| `close_ahead` | `exit_reason = 'close'` and the last close is beyond the fill in the trade's direction |
| `close_behind` | `exit_reason = 'close'` and the last close is behind the fill |
| `close_flat` | `exit_reason = 'close'` and the last close equals the fill |

Thirds, present only when `plan_entry_status = 'entered'` and the plan was published (`plan_exit` is set):

| `end` | `plan_exit` labels |
|---|---|
| `all_targets` | every leg at a target |
| `targets_then_stop` | at least one leg at a target, the rest at the stop |
| `targets_then_close` | at least one leg at a target, the rest at the close, none at the stop |
| `stop` | every leg at the stop |
| `close_ahead`, `close_behind`, `close_flat` | every leg at the close, split as above |

A policy that did not enter has a null block. Why it did not is already on the row (`entry_status`, `plan_entry_status`, `plan_r_status`) and is not copied. A thirds side with no valid stop (`stop_unavailable`) still has a block; its legs can only end at targets or the close.

Each block also carries `end_ts`, the start of the bar the trade ended on, as an ISO 8601 UTC instant like the existing `*_hit_ts` values.

### 7. The stored shape, with the worked example

```json
{"rule": "rung-record-v1",
 "calls": {"rungs_source": "basis", "guides_status": "ok",
           "rungs": [{"name": "PDC", "price": 272.94, "kind": "structural", "gate_t": 1, "plan_t": null},
                     {"name": "PWL", "price": 274.665, "kind": "structural", "gate_t": 2, "plan_t": 1}],
           "first_target": {"end": "t1", "end_ts": "2026-11-17T14:46:00Z", "best_price": 272.94,
                            "t1_price": 272.94, "fraction_to_t1": 1.0,
                            "rung_reached": {"i": 0, "name": "PDC", "price": 272.94, "kind": "structural"}},
           "thirds": {"end": "stop", "end_ts": "2026-11-17T15:36:00Z", "best_price": 273.05,
                      "t1_price": 274.665, "fraction_to_t1": 0.2969,
                      "rung_reached": {"i": 0, "name": "PDC", "price": 272.94, "kind": "structural"}}},
 "puts": {"rungs_source": "basis", "guides_status": "ok",
          "rungs": [{"name": "PML", "price": 269.875, "kind": "structural", "gate_t": 1, "plan_t": null},
                    {"name": "PMK_L-0.5ATR", "price": 268.28, "kind": "guide", "gate_t": null, "plan_t": null}],
          "first_target": {"end": "t1", "end_ts": "2026-11-17T15:42:00Z", "best_price": 269.875,
                           "t1_price": 269.875, "fraction_to_t1": 1.0,
                           "rung_reached": {"i": 0, "name": "PML", "price": 269.875, "kind": "structural"}},
          "thirds": {"end": "close_ahead", "end_ts": "2026-11-17T20:59:00Z", "best_price": 267.865,
                     "t1_price": null, "fraction_to_t1": null,
                     "rung_reached": {"i": 1, "name": "PMK_L-0.5ATR", "price": 268.28, "kind": "guide"}}}}
```

(The example shows the first two rungs of each side; the stored value holds every rung.) A JSON null inside the value reads as SQL NULL through `->>` and `#>>`. The column itself is NULL on a row not resolved under this rule: not recorded, never "nothing reached".

IWM 2026-11-17, from the committed fixture row and bars (390 regular-session bars, none flagged, none unjudged; fixture basis rule `feat-strat-001.v5`). The "stored today" values were produced on 2026-12-10 by the production functions (`resolve_leg`, `plan_inputs`, `resolve_plan`) and, on the puts side, equal the live row's (run db-query-tmmh9; the live row's calls columns were not read); the "record" values are what this definition gives and what `test_iwm_2026_11_17_fixture` must reproduce.

| Side, policy | Stored today | `end` | `end_ts` (ET) | `best_price` | `t1_price` | `fraction_to_t1` | `rung_reached` |
|---|---|---|---|---|---|---|---|
| Calls, first-target | `filled` 272.3679, `t1`, +0.21% | `t1` | 09:46 | 272.94 | 272.94 | 1.0 | 0, PDC 272.94 |
| Calls, thirds | `entered`, `stop,stop,stop`, R -1.0 | `stop` | 10:36 | 273.05 | 274.665 | 0.2969 | 0, PDC 272.94 (a checkpoint) |
| Puts, first-target | `filled` 270.74, `t1`, +0.3195% | `t1` | 10:42 | 269.875 | 269.875 | 1.0 | 0, PML 269.875 |
| Puts, thirds | `entered`, `close,close,close`, R 1.3984 | `close_ahead` | 15:59 | 267.865 | null | null | 1, PMK_L-0.5ATR 268.28 (a guide) |

Calls rungs, in order: PDC 272.94 (gate 1), PWL 274.665 (gate 2, plan 1), PDH 276.54 (gate 3, plan 2), PQL 277.41, PWC 277.54, PQC 277.89 (plan 3), then two guides at 280.59 and 281.82. Puts rungs: PML 269.875 (gate 1), then seven guides from PMK_L-0.5ATR 268.28 and PDL-1ATR 267.05 down to 260.89. The calls thirds row is the label this item is for: today it reads `stop,stop,stop`; the record adds that the trade passed the checkpoint and got 29.69% of the way to its T1 first. The puts thirds row is the blank card: no T1 to be a fraction of, and the first guide reached.

### 8. Write path, version and idempotence

- `resolve_one` adds one bound value, `outcome_rungs` (the record as JSON), to the `UPDATE premarket_analysis SET ... WHERE analysis_date = :d AND ticker = :t` it already runs in one transaction (lines 968 to 974). No new statement and no new read.
- The write is a keyed UPDATE of a row the brief created, not an insert, so there is no `ON CONFLICT` clause to add; `(analysis_date, ticker)` is the table's unique key (`uq_premarket_analysis`). A re-run converges: every bound value except `outcome_resolved_at` is a function of the row and the stored bars (REQ-CAP-002).
- `RESOLVER_VERSION` becomes `2026-12-10.v6` (REQ-DATA-003), and the value carries its own `rule`. A v6 row's existing columns are computed exactly as under v5. The version string is pinned in four test lines (`tests/gcp/test_premarket_playbook_resolver.py` lines 697, 698, 1925, 1926); no module under `lib/`, `gcp/`, `platform/` or `scripts/` other than the resolver names `outcome_resolver_version` (grep at 83cc0665).
- Nothing already stored is rewritten. The nightly run selects only rows with `outcome_resolved_at IS NULL` (`pending_dates`, lines 994 to 1027) and `resolve_one` returns `already_resolved` for any other row unless `PLAYBOOK_RESOLVE_FORCE=true` (line 735). The only path that rewrites a resolved row is that explicit, bounded one.
- Readers: the two `SELECT *` readers of the table (`platform/api/routers/dashboard.py` lines 107 and 116, `gcp/premarket_brief.py` line 4315) build their output from named keys, and `premarket_analysis_history` does not carry outcome columns (57 columns of the parent are absent from it, the outcome columns among them, run db-query-cwspx), so the column goes on the parent only.

### 9. The no-write mode

`PLAYBOOK_RESOLVE_DRY_RUN=true`, valid only with `PLAYBOOK_RESOLVE_DATE` (the run exits 1 before any query otherwise). For each ticker of that date (or those in `PLAYBOOK_RESOLVE_TICKERS`) it runs the same `resolve_one` path and writes nothing: no UPDATE, on the self-healing derive path too. It computes an already resolved row without `PLAYBOOK_RESOLVE_FORCE`, since there is nothing to protect. The row read selects the stored outcome columns in the same statement, and the run logs two lines per ticker-date: the record as compact JSON, and the stored `outcome_resolver_version` with the name of every existing outcome column whose recomputed value differs from the stored one (`outcome_resolved_at` and the version left out). This is the as-of path REQ-REPLAY-002 asks for: historical dates go through the production resolver, and the owner sees what a forced re-resolve would change before starting one.

### 10. Backfill

Default (decision 2a): none. For a later owner-started backfill the only write path is the existing bounded one, one ticker-date per invocation:

```
PLAYBOOK_RESOLVE_DATE=<date> PLAYBOOK_RESOLVE_TICKERS=<ticker> PLAYBOOK_RESOLVE_FORCE=true python -m gcp.premarket_playbook_resolver
```

A forced re-resolve rewrites every outcome column of the row under v6, not only the new one. Stored versions on 2026-12-10 (run db-query-lrssx, 599 rows): v1 97, v2 6, v3 393, v4 43, v5 11, unresolved 49. For the 11 v5 rows the existing values are recomputed under the same rules. For the 539 earlier rows the v5 changes (touch values, the session close cut) can move an existing value, which constraint 2 forbids without the owner's decision. So the PR publishes the candidate list with each row's stored version, and the no-write invocation for each; the no-write run shows per row which existing columns would change; the owner then names the rows. Rows with a v3 or later basis are the ones that gain the full list: 69 live rows (v3 6, v5 63, from 2026-11-15, run db-query-ksgxf). Rows without one get a `columns` list of at most three gating rungs.

### 11. Replay and verification (CLAUDE.md 3.5, 3.6)

No throwaway harness produces evidence. Three production paths do:

1. **Hermetic, in the PR.** `TestRungRecord` drives `resolve_one` itself with the file's recording engine on the committed IWM 2026-11-17 fixture and on synthetic sessions, and asserts the bound record, the agreement with the stored labels, and that every other bound value equals main's.
2. **Historical dates on production data, no write.** After the deploy, `gcloud run jobs execute premarket-playbook-resolver --update-env-vars=PLAYBOOK_RESOLVE_DATE=2026-11-17,PLAYBOOK_RESOLVE_TICKERS=IWM,PLAYBOOK_RESOLVE_DRY_RUN=true --wait`, its two log lines read back with `gcloud logging read` and set beside Design 7's table; then the same for one row of each stored version.
3. **The nightly run.** The first scheduled run after the deploy, checked with `./scripts/db_query_cr.sh -q "SELECT ticker, outcome_resolver_version, outcome_rungs->>'rule' AS rule, calls_exit_reason, outcome_rungs#>>'{calls,first_target,end}' AS calls_ft_end, calls_plan_exit, outcome_rungs#>>'{calls,thirds,end}' AS calls_thirds_end, outcome_rungs#>>'{calls,thirds,fraction_to_t1}' AS calls_thirds_fraction FROM premarket_analysis WHERE analysis_date = '<session>' ORDER BY ticker"` and the same for puts.

### 12. Product record

The implementation PR updates the FEAT-STRAT-001 record of `02-FEATURE-CATALOG.md` (the column, the rule, the version), `12-PR-ISSUE-TRACEABILITY.md`, and the `(FEAT-STRAT-001, DASHBOARD-01)` implementation-source note of `03-SITE-TRACEABILITY.md`, since `gcp` is a watched source of that document (`docs/DOC_REGISTRY.md` line 196). `tests/gcp/test_playbook_rules.py::test_rules_module_is_import_only` holds the resolver and its test file equal to `origin/main` (lines 1426 to 1430); the PR takes those two paths out of that list, as the exits work did for its own files.

### 13. Capacity (CLAUDE.md rule 0)

Live job, read with `gcloud run jobs describe premarket-playbook-resolver` on 2026-12-10: 1 CPU, 1 GiB, task timeout 3600 s, max retries 0, one task; scheduler `premarket-playbook-resolver-daily`, `15 21 * * 1-5`, `America/New_York`, enabled.

- **Volume.** Three rows a night in steady state (SPY, QQQ, IWM hold 588 of the table's 599 rows). The record is about 2 KB of JSON a row: 1,471 bytes for the 16 rungs of IWM 2026-11-17 plus four policy blocks, measured as text. About 250 sessions a year gives about 1.5 MB a year. The existing `level_basis` values average 6,837 bytes (run db-query-qkfgx).
- **Velocity.** No new round trip. From the code, a run makes one pending-dates read, one ticker read per date, and per ticker-date one row read, one bar read and one UPDATE: 11 round trips on a normal night, as today. The record adds one bound parameter to the UPDATE. (The comment in `gcp/deploy.sh` lines 1525 to 1531 says six round trips a run; the count here is from the resolver's code.)
- **Wall-clock.** Measured executions: scheduled runs gcjdb 39.5 s, 486s2 49.1 s, 26f5c 41.5 s; bounded forced one-ticker-date runs on 2026-12-10 pvbm2 28.3 s, gznzf 28.3 s, x6k8p 22.4 s, ds8nj 26.3 s, xhc7n 24.1 s. The slowest is 1.4% of the 3600 s task timeout. Added CPU: rebuilding the level map from the basis measured 0.89 ms on the fixture row; the window extreme is one pass over at most 390 touch values per policy.
- **Cost.** $0 new: no job, no schedule, no new query. A no-write check or an owner-started backfill costs one execution of about 25 s per ticker-date: 69 rows is about 29 minutes of one 1 CPU task run one after another, 411 live resolved rows about 171 minutes.

## Close-out (the deploy and any re-resolution are the owner's steps)

1. After the merge, confirm the column exists before the job is redeployed: `./scripts/db_query_cr.sh -q "SELECT column_name, data_type, is_nullable, column_default FROM information_schema.columns WHERE table_name = 'premarket_analysis' AND column_name = 'outcome_rungs'"`.
2. `./gcp/deploy.sh playbook-resolver`.
3. The no-write executions of Design 11 item 2, their log lines posted on the PR.
4. The first nightly run's rows, by the query of Design 11 item 3, posted on the PR.
5. Decision 2: the owner names the rows to re-resolve, or none.

## Risks

- **The job deployed before the column exists.** The UPDATE names `outcome_rungs`, so it would fail, the row would stay unresolved, the run would exit non-zero, and the next run after the column exists would resolve it inside the 14-day lookback. Close-out step 1 is the guard. A resolver that wrote without the column when it is missing would be a silent fallback and is not proposed.
- **A record that disagrees with the stored labels.** The end labels are derived from `exit_reason` and `plan_exit`, not walked a second time, and `test_record_agrees_with_stored_labels` asserts it on every session of the test file.
- **"Checkpoint" defined in two drafts.** The card spec is a draft on its own branch and may change before approval. This record stores every rung with its tags from the same sources, so a different reading of "checkpoint" is a filter on it; if the card comes to need a level this list does not hold, this rule gets a v2.
- **Two T1s read as one.** `fraction_to_t1` under first-target and under thirds are fractions of different distances. Each block carries its own `t1_price` for that reason.
- **A forced backfill read as "only adds the record".** It restates the row. Design 10 puts the no-write comparison first.

## What was not checked

- The record's values in Design 7 (best price, fraction, rung reached, end times) come from a session snippet that calls the production functions for fills and exits and takes the window extreme itself. It is not committed and is not evidence under REQ-REPLAY-001; the fixture test is. If the test disagrees, this table is corrected before the merge.
- No population figure for the new fields on stored rows: no run over stored rows was made. Only one fixture day was computed.
- Half days, and sessions with flagged or unjudged bars, under the new record. The definition reuses the frame and touch values the existing walks use; not executed.
- Rows with a v3 basis, a v1 or v2 basis, or none, under the new record (the `guides_status` and `columns` paths). Not executed.
- Whether the live row's `level_basis` for IWM 2026-11-17 is byte for byte the fixture's. The row's prices and stored outcomes match (run db-query-tmmh9).
- The stored size of the JSONB value in Postgres; 2 KB is JSON text on one row.
- The behaviour of `->>` on a JSON null was not executed against Cloud SQL here.
- That the two `SELECT *` readers' output is unchanged with the column present was read from the code, not executed; a done_when test covers the API reader. The brief's replay embed with the extra key was not executed.
- What the forced runs of 2026-12-10 (pvbm2, gznzf, x6k8p, ds8nj, xhc7n) changed on their rows.
- The inline configuration the live `apply-schema-on-change` trigger holds was not read; only that it exists, is enabled and watches `gcp/schema.sql`.
- Cloud Run's price per CPU-second and GiB-second was not read, so no dollar figure is given for the per-execution cost.
- `make test` was not run for this document; `tests/gcp/test_premarket_playbook_resolver.py` and `tests/gcp/test_playbook_rules.py` were (156 passed, 1 skipped, at 83cc0665).
