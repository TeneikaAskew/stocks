---
feat_id: FEAT-STRAT-001
req_ids: [REQ-PLAYBOOK-001, REQ-DATA-001, REQ-DATA-002, REQ-DATA-003, REQ-REPLAY-001, REQ-CAP-001]
issues: []
site_source_notes: [DASHBOARD-01]
canvases: []
done_when:
  - "tests/lib/test_brief_card.py passes for lib.brief_card.build_card over committed fixtures of stored level_basis rows (the three live rows of run db-query-phz77, with the query, the run id and each file's sha256 in a provenance.json beside them): for IWM 2026-11-17 the CALL side reads stop 270.74 (PMK_L), trigger 272.3679 (PMK_H), checkpoint 272.94 (PDC), T1 274.665 (PWL), ATR guide 280.59 (PMK_L+2), and the PUT side reads stop 271.97 (PDL), trigger 270.74 (PMK_L), checkpoint 269.875 (PML), T1 null with status no_structural_target, ATR guide 268.28 (PMK_L-0.5); each side's rows come back ordered by signed distance from the trigger along the trade's direction with unpriced rows last; the four reference lines read PD 50% 274.255, PW 50% 279.2275, PM 50% 277.5675 and premarket 50% 271.5539 and appear in no side's rows; the function is pure (no query, no clock, no write) and two calls on one basis return equal cards"
  - "tests/lib/test_brief_card.py passes for the missing cases, each asserted as null with a status that names the reason and never as 0, an empty string or a default: a side with no trigger, a side with no stop, a blank T1, a checkpoint that is T1 itself (status same_as_t1), no guide beyond the trigger, ATR rungs whose status or whose side window is not ok (status guides_unavailable, not no_guide), a midpoint whose high or low is absent, a basis with no premarket snapshot, and a basis whose rule version lib.strat_levels refuses (the card carries the refusal and no price)"
  - "tests/lib/test_brief_card.py passes for the rate lookup: a trigger-to-T1 distance of exactly 0.30 and of exactly 0.60 ATR falls in the middle bucket, as scripts/analysis/level_study/aggregate.py:_distance_buckets places it, and the bucket bounds are read from the committed table and equal aggregate.BUCKETS; the T1 rate carries n, reached, rate, the bucket label and the distance; no rate and a named status for a blank T1, a ticker outside the table's tickers, a level rule version outside the table's, and a distance outside the table's measured range; a table that is missing or fails validation raises and is never read as no rate"
  - "tests/scripts/test_level_study_aggregate.py passes for aggregate --card-table PATH: it writes the table only with --decide, only when Rule 1's outcome is met, and refuses when either ledger has no manifest.json beside it; the table holds, for each of the three buckets, n, reached and rate for 2017-2022, 2023-2025, 2026 and all years, equal to decisions.json's card_rates rates; the blank-card first-guide cohort's n and reached per period and pooled; the bucket bounds; the smallest and largest measured trigger-to-T1 distance; the first and last session and the tickers of the baseline ledger; the entry, filter, stop, exit, ladder and touch rule names from the ledgers' manifests; the level rule version and the maps cutoff given with the required --level-rule and --maps-cutoff; and a provenance block with the command line, the git commit, each ledger's sha256 and each ledger manifest's recorded input hashes"
  - "tests/lib/test_brief_card.py::test_committed_table passes: lib/brief_card_rates.json validates against the shape above, its all-years rows are 289 of 467, 784 of 1,876 and 174 of 1,248, every rate equals reached divided by n, and its provenance names ledger sha256 values; with LEVEL_STUDY_MAPS and LEVEL_STUDY_BARS set the test regenerates the two ledgers and the table and requires equality apart from the provenance's timestamp and paths, and without them it skips that half and says so"
  - "tests/gcp/test_premarket_brief_late_slot.py passes for the card post: after an applied write the late slot posts the levels-updated note and then one card message built from the rows read back by _read_rows_in_force, never from the in-memory build; after a not-applied outcome it posts the not-applied note and then the card of the rows in force with each row's build time and snapshot time; not_session and already_current post no card; a ticker with no row says so; a card post that fails makes the run exit 1 and leaves the written rows and the posted note as they are; no block is cut to fit Discord's limits; and the recorder sees no statement beyond one extra read"
  - "tests/gcp/test_premarket_brief_no_discord.py passes for the dry run: --no-persist (or BRIEF_NO_PERSIST=true) with BRIEF_AS_OF set prints the card payload for the replayed session built from that run's own level basis, and python3 tests/gcp/run_brief_2026_11_16.py prints the same card on two runs and still ends with zero writes, commits and posts"
  - "tests/api/test_brief_card_response.py passes: GET /api/dashboard/card/{ticker} is a plain def handler that reads one live premarket_analysis row by exact session date (today's Eastern date when date is omitted, never an older row), returns every field named in Design 6 with null and a status for each missing value, answers status no_card_for_session with no prices when no live row or no level_basis exists for that date, 503 when the read fails, and the same body for the same stored row on two calls; platform/api/openapi.json is regenerated and tests/api/test_openapi_snapshot.py passes"
  - "tests/lib/test_brief_card.py::test_card_wording passes: every label and sentence the card can print comes from one fixed set in lib/brief_card.py; the rate sentence names the entry rule it is conditional on, the period, the tickers and the count; the card text and the API labels contain no cost, fee, slippage, R multiple, profit or loss figure and none of the words buy, sell, enter, exit, take or hold as an instruction; a blank-T1 side prints 'not a trade' and its guide is labelled a guide"
  - "The PR body gives: the capacity numbers of Design 9 measured on the merged code; EXPLAIN (ANALYZE, BUFFERS) of the handler's statement against production with the run id; the exact two trades commands and the aggregate command that produced lib/brief_card_rates.json with the pinned input hashes of #2227; and one read-only production query (run id named) whose stored level_basis for the latest session, passed through build_card, gives trigger, stop, checkpoint and T1 prices equal to that row's stored columns"
  - "make test passes; gcp/schema.sql, gcp/premarket_playbook_resolver.py and gcp/signal_monitor.py are not in the PR's diff and the PR adds no INSERT, UPDATE or DDL statement; 02-FEATURE-CATALOG FEAT-STRAT-001 record shows Status and Last reviewed for this PR, 12-PR-ISSUE-TRACEABILITY lists it, 03-SITE-TRACEABILITY's implementation-source note for (FEAT-STRAT-001, DASHBOARD-01) carries the source identity with docs/review-evidence/site-source-snapshot.json verified, the branch run of python3 scripts/maintenance/docs_audit.py reports nothing that origin/main does not, and python3 scripts/gate/spec_gate.py --pr origin/main passes"
status: draft
supersedes: null
---

# The card at 09:25: both sides' prices in order, with the study's reach rates beside T1

Phase 3 of the level study delivery program (`docs/plans/2026-11-30-level-study-delivery-program.md`, the "Card at 09:25" item). This spec covers the stocks side only: what the brief job computes and posts, and what the API serves. Every claim below was read on `origin/main` 83cc0665. Every statement about what code does at runtime was executed, and the run is named beside it; what could not be executed is listed under "What was not checked". The existing suites this spec extends were run at that commit and passed (218 tests: `tests/scripts/test_level_study_aggregate.py`, `tests/gcp/test_level_basis.py`, `tests/gcp/test_premarket_brief_late_slot.py`, `tests/api/test_brief_level_break_response.py`, `tests/api/test_openapi_snapshot.py`).

## Problem

The program asks for one card per ticker: for both sides the trigger, the structural stop, the nearest structural checkpoint, the original structural T1 (visibly blank when none) and the nearest ATR guide, in price order, with the checkpoint and the guide labelled independently; reach rates labelled conditional on entering; and the session 50% lines as reference only. The record's addendum of 2026-12-10 (branch `docs/level-study-phase2-record`, 656136da) reports Rule 1 of the variants spec as met, so the rates may be shown, and the blank-card rule as not met, so a side with no T1 stays untraded.

What the brief publishes today, and what is missing:

1. **Trigger, stop and T1 exist as columns.** `structured_playbook_columns` (`gcp/premarket_brief.py:1858`) writes, per side, `{calls|puts}_trigger_price`, `_stop_price`, `_t1_price` to `_t3_price` (the first three rungs past the trigger, no spacing) and `_plan_t1_price` to `_plan_t3_price` (the spaced plan targets), with NULL when absent. The original structural T1 is `_plan_t1_price`: it is the T1 the study scores (`scripts/analysis/level_study/trades.py:278`, the map's spaced targets). On IWM 2026-12-09 and 2026-12-10 the live rows hold `puts_plan_t1_price` NULL beside a `puts_t1_price` of 268.94 and 268.42 (run db-query-nsz6x): blank cards with a checkpoint, stored today with no field that says which is which.
2. **The checkpoint is not a named thing.** It is the first rung past the trigger that the spacing walk passed over (`lib/strat_levels.py:2968`, `_plan_targets`, the `skipped` list), or T1 itself when nothing is nearer. It lives only inside `level_basis`.
3. **The nearest ATR guide is not stored per side.** The kept ATR rungs are in `level_basis.atr_rungs`, and the brief prints them relative to the reference (`_format_atr_levels`, `lib/strat_levels.py:3415`), not as the nearest one beyond each trigger.
4. **The session 50% lines exist only in study code** (`scripts/analysis/level_study/clusters.py:89-91`). Nothing in `lib/` or the brief computes them.
5. **No rate is published anywhere**, and `scripts/analysis/level_study/aggregate.py` writes no manifest: `decisions.json` holds the rates, with no record of the command or of the ledger it read.
6. **No API field carries any of these prices.** `GET /api/dashboard/brief/{ticker}` returns bias and strat fields only (`platform/api/schemas.py:480`, `DashboardBriefResponse`).
7. **The late slot posts a difference, not a card.** At 09:20 ET it rebuilds the rows and posts one "Levels updated" note listing only what changed among trigger, stop and first target (`format_levels_updated_note`, `gcp/premarket_brief.py:3784`).

Everything the card needs is already in the stored row. Executed on three live rows (IWM 2026-11-17, IWM 2026-12-10, SPY 2026-12-10; run db-query-phz77): `SessionLevels.from_basis(level_basis)` followed by `structured_playbook_columns` rebuilt the eight stored trigger, stop, `_t1_price` and `_plan_t1_price` values exactly, with no parameter table read, and the same object gave the checkpoint, the nearest guide and the four midpoints. IWM 2026-11-17 PUT came out as the program's own example: trigger 270.74, stop 271.97, prior-month low 269.875, no T1, guide 268.28.

## Non-goals

- **No costs, fees or slippage anywhere. Price on the chart only.** The card carries no R multiple, no profit or loss and no expectancy.
- **The card states odds; it gives no instruction to trade and adds no exit rule.** The brief's existing plan text is not changed.
- **A missing value is shown as missing (null end to end), never as 0 or a default (CLAUDE.md 3.7).**
- **No schema change** under the default of Decision 1: no new column, no migration, no new write.
- **The solyra card is a separate, later spec in the solyra repository.** It reads exactly the fields of Design 6 from `GET /api/dashboard/card/{ticker}` and computes nothing: no ordering, no bucket, no midpoint. This spec changes no file in solyra.
- **The opened-through result is out of scope.** The owner holds it. The card says the rates exclude sessions that open beyond the trigger and says nothing else about them.
- **Blank cards stay untraded.** A guide on a blank card is labelled a guide and the T1 row stays blank.
- No change to the level builder, the stored columns, `level_basis`, the 08:30 brief's messages, the Sunday run, the resolver, the signal monitor or the movement statement.
- No new study rule and no new measurement. The rates are the addendum's.
- No fix here for the brief handler's swallowed read (issues #1222 and #1267) or for #2024.

## Decisions for the owner

Each takes the first option unless the owner says otherwise.

1. **No schema change: the card is computed at read time.** One pure function builds the card from the stored `level_basis` and the committed rates table, for the job's Discord post and for the API alike. The alternative is a stored `card` JSONB column on `premarket_analysis` and its history table: that is a schema change, which needs the owner's explicit approval, and its migration is an owner step. Its one gain is a card frozen against later changes to the card code; the default answers that with `card_version` and the table's version in every card.
2. **FEAT-STRAT-001 owns the card.** The program names it, and the catalog record lists the brief, `build_session_levels`, `level_basis`, `lib/playbook_rules.py` and the study commands. The late slot belongs to FEAT-PLAYBOOK-001, whose spec (`docs/superpowers/specs/2026-11-14-feat-playbook-001-brief-late-slot.md:354`) says the slot posts one message; this spec adds a second. The alternative is to move the Discord post into a FEAT-PLAYBOOK-001 spec and keep only the function, the table and the route here.
3. **The checkpoint is the nearest structural level strictly beyond the trigger and nearer than T1.** When T1 is blank it is the nearest structural level beyond the trigger. When the nearest level is T1 itself the checkpoint row reads "none before T1" (price null, status `same_as_t1`). The alternative repeats T1's price on the checkpoint row.
4. **The late slot posts the card every session**, after its note, from the rows in force. The alternative is API only, with no Discord card.
5. **A new route, `GET /api/dashboard/card/{ticker}`.** The alternative is a `card` block on `GET /api/dashboard/brief/{ticker}`. That handler returns the newest row at or before the date rather than the session's own (`platform/api/routers/dashboard.py:107-110`), and logs a failed premarket read and answers `has_premarket: false` (lines 137-138 and 254), so a card inside it would inherit both, and the Briefing strip would be sent a card it does not render (CLAUDE.md 3.8).
6. **The rate is labelled with the study's entry rule, not the brief's.** The rates are conditional on entering as the study enters: the first complete five-minute group that closes beyond the trigger, filled at the next bar's open, by 11:30 ET, with the day-type filter, and never on a session that opens beyond the trigger (`lib/playbook_rules.py:47-50,153,219`). The brief's printed plan reads "new entries 09:30 to 16:00 ET" (the fixture run of Design 7). The card says which rule the rate belongs to. The alternative is to show no rate until one is measured under the brief's own entry.
7. **A blank card states the first guide's rate**: pooled over all years with its count, 298 of 700 (42.6%), labelled a guide on a side that is not a trade. The record allows it. The alternative shows no rate on a blank card.
8. **No rate outside what was measured**, with the reason shown: a ticker other than SPY, QQQ and IWM; a row built under a level rule other than `feat-strat-001.v5`; a trigger-to-T1 distance below the smallest or above the largest the ledger holds (0.2468 and 3.160 ATR). The alternative applies the bucket's rate anyway.
9. **The rates measured at a 09:25 cutoff are shown on rows built from the 09:20 snapshot.** The study's maps cut the premarket at 09:25 (`scripts/analysis/level_study/maps.py:87`); the late slot waits for a snapshot stamped at or after 09:20 (`gcp/premarket_brief.py:3332`) and wrote at 09:21 to 09:23 ET on the rows read. The card prints the time its own row was built and names the study's cutoff beside the rate. The alternative is a rerun of the study with `--cutoff 09:20` before any rate is shown.

## Approaches considered

- **A. Read-time projection of the stored basis plus a committed table (chosen).** No schema change, one function for both surfaces, and any stored session is reproducible from its row.
- **B. Store the card when the brief writes.** Needs a schema change and a migration, duplicates what `level_basis` already holds, and the 78 live rows that carry a basis today (run db-query-f25mc) would have no card.
- **C. Text only: extend the playbook embed and the late note.** Leaves solyra with no data contract, and the note shows differences only.
- **D. Rates computed live from resolved `premarket_analysis` outcomes**, as the movement statement annotates its rungs. Seventy-eight rows with a basis against Rule 1's floor of 100 trades per bucket per period, a different entry rule, and not the frozen study.

## Design

### 1. One function: `lib/brief_card.py`

`build_card(basis: dict, rates: CardRates) -> dict`, pure: no query, no clock, no write. It rebuilds the session with `SessionLevels.from_basis` (`lib/strat_levels.py:2070`) and reads only that object. The brief job and the API both call it, so the two cannot differ. A new module rather than more lines in `lib/strat_levels.py` because the card builds no level: it projects a stored basis and reads a table, and the builder has no reason to import a rates table.

Per side (`call` from `long`, `put` from `short`):

| Row | Source in the rebuilt session | When absent |
|---|---|---|
| `stop` | `SideLevels.stop` | null, status `no_stop` |
| `trigger` | `SideLevels.trigger` | null, status is the side's `reason`; the side has no other priced row |
| `checkpoint` | the nearest price strictly beyond the trigger among the side's `skipped`, `targets` and `gate_targets` (Decision 3) | null, status `same_as_t1` or `no_structural_level` |
| `t1` | `SideLevels.targets[0]`, the first spaced plan target | null, status `no_structural_target`, or the side's `target_status` when that is not ok |
| `atr_guide` | the nearest kept ATR rung strictly beyond the trigger in the trade's direction, from `to_level_map().atr_levels`, `up` and `down` together, as `lib.playbook_rules.ladder_guides_on_blank` (`lib/playbook_rules.py:320`) picks its first rung | null, status `no_guide`, or `guides_unavailable` when the rung status or the side's window is not ok |

Each row carries `kind`, `label` (the level's own name, or the rung's label), `price` and `status`. The side's `rows` list is ordered by signed distance from the trigger along the trade's direction: the stop, the trigger, then each priced row beyond the trigger nearest first, then unpriced rows in the fixed order checkpoint, T1, guide. On SPY 2026-12-10 PUT the guide (710.10) lies between the checkpoint (714.55) and T1 (691.66), and the order says so.

The card also carries `card_version` (`brief-card-v1`), `ticker`, `session_date`, `level_rule_version`, `built_at`, `snapshot_fetched_at` (null when the basis has no premarket fetch time), `atr`, `atr_basis` and `status`: `ok`, or the refusal `lib.strat_levels` gives for a basis whose rule version it does not read, in which case the card carries no price.

### 2. Reference lines

Four midpoints, (high + low) / 2, each from the rebuilt session's own levels: `PD 50%` (PDH, PDL), `PW 50%` (PWH, PWL), `PM 50%` (PMH, PML) and `premarket 50%` (`pre_high`, `pre_low`). They sit in a separate `reference_lines` list, never in a side's rows, carry no rate and are labelled "reference only". A midpoint whose high or low is absent is null with status `inputs_missing`. The names and the function move to `lib/brief_card.py`, and `scripts/analysis/level_study/clusters.py` imports them, so the card and the cluster study cannot drift; the cluster command's outputs are unchanged and its existing tests hold that.

### 3. The rates table: `lib/brief_card_rates.json`

The rates are read from one committed file and are never typed into the brief. `python -m scripts.analysis.level_study.aggregate` gains `--card-table PATH`:

```
python -m scripts.analysis.level_study.aggregate --trades <guides run>/trades.csv --out <dir> \
  --periods 2017-2022,2023-2025,2026 --cohort ladder_source \
  --decide <clean baseline>/trades.csv --card-table lib/brief_card_rates.json \
  --level-rule feat-strat-001.v5 --maps-cutoff 09:25
```

It writes the table only when Rule 1's outcome is `met`, and refuses when a ledger has no `manifest.json` beside it. The table holds the three buckets' `n`, `reached` and `rate` per period and for all years (the numbers `decisions.json` already holds); the blank-card first-guide cohort's `n` and `reached` per period and pooled, which `blank_cards_rule` (`aggregate.py:473`) does not write today; the bucket bounds; the smallest and largest measured distance; the baseline ledger's first and last session and its tickers; the rule names; the level rule version the rates are stated for and the maps' premarket cutoff (`--level-rule` and `--maps-cutoff`, both required, since no ledger records either; Decisions 8 and 9); and a provenance block with the command line, the git commit, each ledger's sha256 and the input hashes each ledger's manifest recorded. The file is under `lib/` because both images copy `lib/` (`gcp/Dockerfile:20`, `platform/Dockerfile:40`).

Executed for this spec: `aggregate --decide` at 83cc0665 on the clean ledger of #2227 (sha256 `030d043b7f6223d982d1142e99f6ee00a9d52a680a4fec599e45b458078030ed`, 14,016 rows, 3,591 traded, sessions 2017-01-03 to 2026-11-18, SPY, QQQ and IWM) reported `card_rates: met` with the addendum's figures in 0.66 s:

| Trigger to T1, ATR | 2017-2022 | 2023-2025 | 2026 | All years (the card's figure) |
|---|---|---|---|---|
| under 0.30 | 63.7% (177/278) | 58.9% (83/141) | 60.4% (29/48) | 61.9% (289/467) |
| 0.30 to 0.60 | 41.3% (454/1,098) | 41.8% (252/603) | 44.6% (78/175) | 41.8% (784/1,876) |
| over 0.60 | 12.8% (90/701) | 14.6% (60/411) | 17.6% (24/136) | 13.9% (174/1,248) |

The first guide on a blank card, counted with pandas on the guides ledger of #2227 (sha256 `eb77012d70c90bab90d5854ab1d5ffee0788b6e19d76158408b7b930c6a1ae7d`): 149/383, 115/245 and 34/72 by period, which are the addendum's 38.9%, 46.9% and 47.2%, and 298/700 pooled.

### 4. The rate on a card

The T1 row's `rate` is looked up by `sign * (T1 - trigger) / atr`, with the basis's `atr`, in the table's buckets: under 0.30 is above 0 and below 0.30; 0.30 to 0.60 includes both ends; over 0.60 is above 0.60 (`aggregate.py:151-170`). It carries `bucket`, `distance_atr`, `n`, `reached`, `rate` and `status`. A reach is T1 touched before the original structural stop under the hold exit. On a blank-T1 side the T1 row has no rate (status `no_structural_target`) and the guide row carries the first-guide rate (Decision 7); on a side with a T1 the guide row has no rate (status `not_measured`).

The card's `rates_source` names the table's version, period, tickers and ledger sha256, the entry rule the rate is conditional on (Decision 6), the study's cutoff, and `in_sample: true` when the card's session falls inside the table's period, which is every replayed date before 2026-11-19.

No rate, with a status that says why: `no_structural_target`, `ticker_not_measured`, `rule_not_measured`, `distance_not_measured`. A table that is missing or invalid is a bug in code we ship: `build_card` raises, the API answers 500 and the late slot exits 1 after its write and its note. A test in `make test` validates the committed file, so such a table cannot merge.

### 5. The brief job

The late slot (`_late_slot_flow`, `gcp/premarket_brief.py:4457`) posts the card after its existing note, in every outcome that posts a note today:

- **Applied:** after "Levels updated", the rows are read back with `_read_rows_in_force` (`gcp/premarket_brief.py:3544`, which already selects `level_basis`), and the card is built from what the database holds, which is what the API serves.
- **Not applied:** after "Late levels not applied", the card of the rows in force, each with its build time and snapshot time, so an early row is never read as a 09:20 one.
- **`not_session` and `already_current`:** no card, as no note is posted today.

One message, one block per ticker, a block never cut: a payload over Discord's limits (`MAX_EMBED_DESCRIPTION` 4,096, `MAX_EMBED_CHARS` 6,000) is sent as one message per ticker. A ticker with no row, or a row with no `level_basis`, says so. A failed post is logged and makes the run exit 1, as a failed note does; the written rows stand. The card post runs after the guarded write, so it cannot delay the write past the 09:29:30 cutoff. The 08:30 run and the Sunday run are unchanged.

A block, with the prices and counts read for IWM 2026-11-17 (the layout is illustrative; the plan fixes it):

```
IWM  levels built 09:21:54 ET on the snapshot fetched 09:20:43 ET
CALL  stop 270.74 PMK_L | trigger 272.3679 PMK_H | checkpoint 272.94 PDC | T1 274.665 PWL | ATR guide 280.59 PMK_L+2
      T1 is 0.47 ATR from the trigger. T1 touched before the stop on 784 of 1,876 entered sides (41.8%).
PUT   stop 271.97 PDL | trigger 270.74 PMK_L | checkpoint 269.875 PML | T1 none | ATR guide 268.28 PMK_L-0.5
      No structural T1: not a trade. First guide touched before the stop on 298 of 700 entered blank sides (42.6%).
Reference only: PD 50% 274.255, PW 50% 279.2275, PM 50% 277.5675, premarket 50% 271.5539
```

followed once per message by the source line: the tickers, 2017-01-03 to 2026-11-18, the entry rule, the 09:25 cutoff, "price on the chart only: no costs, fees or slippage", and "rates, not an instruction".

### 6. The API

`GET /api/dashboard/card/{ticker}?date=YYYY-MM-DD` in `platform/api/routers/dashboard.py`, declared `def` (CLAUDE.md 3.10), with response model `BriefCardResponse`. It reads one row: `ticker`, `analysis_date`, `level_basis` of the live row whose `analysis_date` equals `date`, or today's Eastern date when `date` is omitted. It never returns an older row as the session's card. A failed read is 503; no live row, or a row with no `level_basis`, is 200 with `status: no_card_for_session` and no prices.

These are the fields the solyra card reads:

- `ticker`, `session_date`, `status`, `card_version`, `level_rule_version`, `built_at`, `snapshot_fetched_at`, `atr`, `atr_basis`
- `sides.call` and `sides.put`, each with `status` and `rows[]` of `kind`, `label`, `price`, `status`, and on the T1 and guide rows `rate` with `bucket`, `distance_atr`, `n`, `reached`, `rate`, `status`
- `reference_lines[]` of `label`, `price`, `status`
- `rates_source` with `table_version`, `period_start`, `period_end`, `tickers`, `conditional_on`, `study_cutoff_et`, `in_sample`, `ledger_sha256`
- `notes[]`, the fixed sentences of the source line

`platform/api/openapi.json` is regenerated (`scripts/export_openapi.py`).

### 7. Replay

Two paths, both deterministic, and they answer different questions.

- **The card as published.** The card is a function of the stored `level_basis` and the table at a commit, so `GET /api/dashboard/card/{ticker}?date=D` returns the card of any session that has a stored basis: 78 of 457 live rows, from 2026-11-11 (run db-query-f25mc).
- **The card today's rules would give.** `BRIEF_AS_OF=D` with `--no-persist` prints the card built from that run's own basis, beside the rows and payloads the dry run already prints (`_print_dry_run`, `gcp/premarket_brief.py:4554`). `BRIEF_PREMARKET_FROM_BARS=true` recomputes the premarket snapshot from the stored one-minute bars up to the live row's recorded cutoff (`_premarket_from_bars`, `gcp/premarket_brief.py:1105`). Executed: `python3 tests/gcp/run_brief_2026_11_16.py` ran `main(['--no-persist'])` over the committed fixture and ended with 24 read statements and zero writes, commits and posts.

`BRIEF_RUN_SLOT=late` has no effect on a replay (`gcp/premarket_brief.py:4722`), so a replay never posts the late slot's card; the dry run prints it.

### 8. Site record

The brief's live row feeds the Briefing strip (DASHBOARD-01, `docs/product/03-SITE-TRACEABILITY.md:331`), and the change touches `gcp`, `lib`, `scripts` and `platform/api`, which that document watches (`docs/DOC_REGISTRY.md:196`). The frontmatter declares DASHBOARD-01 under `site_source_notes`; the implementation PR updates that note and the source snapshot. The new route has no site element until the solyra spec adds one.

### 9. Capacity (CLAUDE.md rule 0)

- **Volume.** Three tickers a session (IWM, QQQ, SPY on every session since 2026-12-01, run db-query-mt28g), one live row each, `level_basis` 31,780 to 32,979 bytes on the three rows read. The table is under 4 KB.
- **Velocity.** Late slot: one more execution of the existing keyed statement, returning three rows, and one more Discord post. API: one statement per request, one row. No per-row query anywhere.
- **Wall-clock.** `from_basis` plus `to_level_map` took 0.87 to 0.90 ms per basis (200 runs each, this sandbox). The handler's read, measured on production (run db-query-f25mc): dated, an index scan on `uq_premarket_analysis` reading one row, 3 buffers, 0.05 ms; newest row for a ticker, one row, 3 buffers, 0.16 ms. The late slot adds one round trip (0.5 to 2 s on pg8000) and one post, after its write. The job's timeout is 1,800 s with no retries (read from GCP).
- **Cost.** No new job, schedule, model call or stored byte. A few seconds on one existing execution a session.

## Close-out (after the merge; the deploy is the owner's step)

The brief job and the API serve the card only once deployed. After a deploy: the first late slot's card message, quoted on the PR beside `SELECT` of that session's stored columns; one `BRIEF_AS_OF` execution of the job with `BRIEF_NO_PERSIST=true` for a recent session, its printed card posted on the PR; one read of the deployed route for today and for 2026-11-17. The solyra repository's `npm run contract:check` compares its vendored OpenAPI copy with stocks `main`, so the merge needs `npm run contract:sync` in solyra as a follow-up there.

## Risks

- **A rate read as the plan's odds.** The rate belongs to the study's entry, not the brief's printed one. The wording test holds the sentence that says so, and Decision 6 puts the choice to the owner.
- **A fabricated value.** Every missing case is a test that asserts null with a reason, and the wording test forbids a default.
- **The table drifts from the study.** The committed-table test fixes the all-years counts and regenerates the table where the pinned inputs are present; the aggregate test fixes its shape and its refusal when Rule 1 is not met.
- **A rule change in the builder.** A row under a new level rule gets no rate (`rule_not_measured`) until the table is regenerated, rather than a rate measured under the old rule.
- **The late slot's write.** The card is posted after the write and from a separate read; the late-slot test holds that a failed card leaves the rows and the note untouched.
- **An old card shown as today's.** The route matches the session date exactly, and every card prints when its row was built and on which snapshot.
- **A rerun after a failed card post** finds the rows current and posts nothing. The API still serves the card, and the exit code of the failed run says the post was missed.

## What was not checked

- No `BRIEF_AS_OF` execution of the Cloud Run job was made: job executions were outside this work. The replay claim rests on the hermetic fixture run named in Design 7.
- That a `BRIEF_AS_OF` rebuild reproduces a stored row's prices was not checked. On the 2026-11-16 fixture the rebuilt premarket high and triggers differ from the stored row, which was built under rule v3; issue #2024 describes one cause of such differences.
- Which level rule version and which premarket cutoff the pinned census maps were built under: their 7,008 records carry no `rule_version` field and the trades manifest records neither. The table states `feat-strat-001.v5` and 09:25 from command arguments, not from a recorded value.
- The rates were rerun here on the existing clean ledger, not regenerated from the pinned maps and bars. #2227 reports the maps command's own ledger gives the same figures; that was not rerun.
- The effect of the five minutes between the 09:20 snapshot and the study's 09:25 cutoff on triggers and rates was not measured (Decision 9).
- Whether a gap-edge rung can be the checkpoint on a stored row was not observed: the three rows read have none. The definition in Design 1 covers it by reading `skipped` and `targets`.
- The card's Discord payload size was estimated from the example block, not measured on a built payload.
- Nothing in solyra was read for this spec beyond its `CLAUDE.md`.
