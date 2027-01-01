---
feat_id: FEAT-OPTION-001
spec: docs/superpowers/specs/2026-11-05-feat-option-001-chain-collector-recovery.md
branch: feature/feat-option-001-chain-collector-recovery
pr: 2274
status: ready
---

# Collector both-sides refusal, revision ledger and bounded October 8 recovery: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Every task cites a spec section and the `done_when` item it advances; indices are 0-based against the spec's list.

**Goal:** The EOD options collector refuses a one-sided or internally inconsistent chain before persistence and exits nonzero; a revision ledger and manifest record every row a bounded recovery touches; a two-phase `published_at` is the only as-of boundary; and the October 8 SPY/IWM repair can run as one dry-run-first transaction whose write set is proved atomic, idempotent and recomputable against real PostgreSQL.

**Architecture:** Three new units. `lib/options_revisions.py` holds the canonical JSON, the hashes, `run_id`, the ledger reader (`revision_visible`) and the complete-result as-of reader; it is pure Python plus SQL on a caller-supplied connection. `gcp/options_chain_recovery.py` is the Cloud Run job: capture, validate, compute the exact write set through the production builders redirected onto one open connection (an `OpenConnectionEngine` adapter gives `engine.connect()`/`engine.begin()` callers that connection without committing), write data, manifest and ledger row in one transaction, then publish in a second short transaction. `gcp/fetchers/fetch_av_historical_options.py` gains the refusals and both-sided cursors; `gcp/database.py` gains a connection-accepting upsert so the recovery never commits per chunk. Both ledger tables are added to `gcp/schema.sql`.

**Tech Stack:** Python 3, pandas, SQLAlchemy 2 text statements on pg8000, PostgreSQL (`tests/integration/`, ephemeral `pgvector/pgvector:pg15` loaded from `gcp/schema.sql`), pytest with `monkeypatch` and `caplog`, `requests`, Cloud Run Jobs via `gcp/deploy.sh`.

**Spec:** `docs/superpowers/specs/2026-11-05-feat-option-001-chain-collector-recovery.md` (approved on main at `74840ddc`; part one of the repair merged as #1916, main `063f4bd6`).

## Global Constraints

- No gamma, Greeks, valuation or strategy formula change; no cadence or freshness classifier; no scheduler, IAM, bucket-policy or model-promotion change; no change to the API's unavailable semantics; no revision-awareness for later writers (X9); no cache probe (X8); no `track_commit_timestamp` flag (spec § Non-goals).
- No automatic retries and no new provider call in the collector; the recovery makes exactly one HISTORICAL_OPTIONS call per (ticker, source date) and archives the bytes before any database write (spec § Design 1, § Bounded operational recovery).
- No diagnostic message, log record or exit message may carry a request URL, an `apikey` value or vendor-controlled text; failure messages are fixed strings or `lib.api_client.request_failure_reason(e)` (spec § Design 1). The HTTP-exception path already logs `request_failure_reason` since #2150; the vendor `Information`/`message` path and `main`'s raw `%s` of the exception do not, and both change here.
- `(ticker, snapshot_ts, option_type, expiration, strike)` duplicates with differing values are a refusal everywhere; only rows identical in every value may collapse (spec § Design 1).
- Every write of the exact write set (`etf_options_snapshots`, `gamma_levels_eod`, unavailable markers, `daily_vex`, `options_daily_features`, `etf_options_daily_greeks`, every `strat_features_<tf>` in `strat_data_builder.TF_LIST`, the `options_partition_revisions` row and the `options_recovery_manifest` rows) runs in one transaction on one connection the recovery owns; the recovery never calls a builder's `main` and never lets `upsert_dataframe`, `bulk_copy_upsert` or `engine.begin()` commit for it (spec § Design 7, 8).
- Canonical JSON is RFC 8785 style: UTF-8, keys sorted bytewise, no insignificant whitespace, `NULL`/`NaN` as `null`, floats as shortest round-trip repr, `TIMESTAMPTZ` as RFC 3339 UTC with microseconds, `DATE` as `YYYY-MM-DD`, bytes as lowercase hex; the per-row content hash covers the non-key columns in sorted column order (spec § Design 5).
- `run_id` excludes `computed_at`, `published_at`, every manifest entry, every row content hash, `manifest_sha256`, `partition_content_sha256` and itself (spec § Design 5).
- `published_at` is written only by phase 2, as `clock_timestamp()`, in a transaction opened after phase 1's commit has returned, and the statement is idempotent (spec § Design 6).
- `0` is never written where a value is missing: `None`/`NaN` end to end (CLAUDE.md Rule 3.7, REQ-DATA-001). Marker rows carry NULL in every context column.
- This spec declares no `site_source_notes`; measured on 2026-12-27 on a branch changing a watched path with no declared note: `spec_gate.py --commit` passes and `docs_audit.py` reports 270 findings on the branch and 270 on main with zero new, so no SITE row is added or changed by this PR.
- Every commit passes `python3 scripts/gate/spec_gate.py --commit`; commit messages carry no AI branding (CLAUDE.md § Git Commit Guidelines). `tests/gcp/test_premarket_filter_params.py::SCHEMA_SHA256` pins `gcp/schema.sql` and moves once, in the schema task, with the reason in its comment.
- The live recovery, the schema apply that `apply-schema-migrations` runs on a merge to main, and any job deployment need the owner's yes at the time; nothing in this plan ticks a deployment or data claim from local tests (spec § Delivery and close-out; handoff § 0.2).

## Review Focus

Inputs the spec implies but does not name, each pinned to the task that owns it:

1. **A response whose JSON carries both raw types but whose puts all lose their strike in normalisation** (`strike` not numeric, coerced to NaN, dropped at `dropna`) becomes calls-only after `_normalize_av_response`; the side check must run on that final frame, so this fails typed with no persistence. Test in Task 3.
2. **A skip-existing or watermark query that fails** today reads as "no rows" through the swallowing `query_to_dataframe`, so a database outage would make the collector refetch every date and, worse, treat a failed both-sides check as "not present". Both cursor queries move to `query_to_dataframe_strict` and a failure raises. Task 4.
3. **A job that dies between phase 1 and phase 2** leaves `published_at` NULL forever, which is correct for as-of reads but hides the repair from every replay. The CLI gets `--publish-only`, which runs phase 2 alone and is idempotent. Tasks 9 and 13.
4. **A capture whose body is a vendor refusal** (`message != "success"`, an `Information` key) must refuse before any write and must not reach a log; the capture path logs a fixed message. Task 6.
5. **Two ledger rows for one partition with `published_at` set** (a second owner-authorised run that was not a no-op retry) is "conflicting ledger metadata": `revision_visible` answers `unavailable(conflicting_ledger)` rather than choosing one. Task 9.

---

## Baseline (read from main `804da733` on 2026-12-27; the branch starts there)

- `gcp/fetchers/fetch_av_historical_options.py` (348 lines): `fetch_av_options` L44-78 (unexpected-response warning with `data.get('message', data.get('Information',''))` at L62-64; `except Exception` at L75-78 already logs `request_failure_reason(e)` and returns an empty frame; normalisation runs inside that `try`); `_normalize_av_response` L81-122 (type map L100-103, `dropna(subset=['option_type','expiration','strike'])` L121); `process_ticker` L125-166 (skip-existing SELECT L128-144 through `query_to_dataframe`, empty-frame early return L149-151, `drop_duplicates(subset=conflict_cols, keep='last')` L160, `upsert_dataframe(df, 'etf_options_snapshots', conflict_cols)` L165); `_resolve_start_from_latest` L180-246 (MAX per ticker L219-226, MIN + 1 day L245-246); `main` L249-343 (per-ticker `except Exception as e: log.error("  ✗ %s %s failed: %s", ..., e)` L336-338, exit 1 on errors L340-342).
- `tests/gcp/test_fetch_av_historical_options.py` (511 lines): `_FakeResponse` L32-42; `test_process_ticker_dedups_before_upsert` L197-234 (two **call** rows, `last` 1.0 vs 1.5, asserts `n_rows == 1`); `test_process_ticker_skip_existing_short_circuits` L240-258; `test_skip_existing_query_filters_eod_session` L261-283; resume tests from L377 asserting `MAX(snapshot_date)`, `GROUP BY ticker` and `params == {"t0","t1","t2"}` (L492). `tests/gcp/test_av_request_failure_reasons.py::test_historical_options_fetch` L191 covers the HTTP path with `SENTINEL`; `tests/gcp/test_news_sentiment_log_redaction.py` is the caplog convention (`safe_records`, `PoisonInformation`).
- `lib/api_client.py::request_failure_reason` L95-110.
- `gcp/database.py`: `upsert_dataframe(df, table, conflict_cols, update_cols=None, chunksize=2000) -> int` L417-528 commits per chunk with `engine.begin()` at L521 and reflects the table into `_REFLECTED_TABLES`; `bulk_copy_upsert` L769-893 owns a raw connection and falls back to `upsert_dataframe`; `execute_sql` L1073-1088; `query_to_dataframe` L218 swallows, `query_to_dataframe_strict` L244 raises; `_coerce_int_columns` L309, `_na_to_none_records` L357, `_max_safe_chunksize` L295. Nothing takes a connection.
- `gcp/schema.sql` (5674 lines): `etf_options_snapshots` L175-221 (unique `uq_etf_options_snapshot`), `options_daily_features` L285-298, `etf_options_daily_greeks` L382-393, `bar_recompute_ledger` L5595-5609, `intraday_bar_flag_coverage` ends the file at L5674. Not in the file: `gamma_levels_eod` (`gcp/research/p2_build_gamma_levels.py::CREATE_TABLE_SQL` L80-102, PK `(ticker, snapshot_date, level_kind, level_strike)`), `daily_vex` (`gcp/queries/p7_vex_cache.sql`), `strat_features_1m/5m/15m/30m/60m` (`gcp/queries/p7_schema.sql` L79, 138, 195, 247, 299; PK `(ticker, ts)`), `strat_features_4h` (`strat_data_builder.FOUR_H_DDL` L95-152). `gcp/apply_schema.py`: `split_statement_groups` L119, `schema_digest` L299, digest-equal skip L703-724. `tests/gcp/test_premarket_filter_params.py::SCHEMA_SHA256` L341, `test_schema_is_unchanged` L627.
- Writers: `p2_build_gamma_levels._process_one_day(ticker, snap_date, chain_rows) -> list[dict]` L158-220 (pure; `level_kind` only `king`, `gate`, `gamma_balance`), `_chain_rows_to_options_list` L142-155, `_load_chain_for_ticker_quarter(engine, ticker, year, q)` L105-139; `strat_data_builder`: `TF_LIST` L86-87, `_max_cached_date(engine, ticker, tf_label)` L167, `_load_1m_bars(engine, ticker, start_date)` L178, `_load_vix_per_date(engine)` L222, `_load_gamma_levels(engine, ticker)` L235-262, `_compute_daily_vex(engine, ticker, spot_lookup)` L286-350 (`bulk_copy_upsert` at L346), `_featurize_tf(df_1m, tf_label, tf_arg)` L376, `prior_snapshot_context` L584, `_add_context(out, ticker, vix_df, gamma_df, vex_df, gex_terciles, vex_terciles)` L613, `_compute_terciles(s)` L679, `_process_ticker` L689-818 (`bulk_copy_upsert(feat, table, conflict_cols=["ticker","ts"], update_cols=...)` L804); `lib/features/experimental/options_derived.py`: `_load_daily_pcr(engine, ticker, since, until)` L45, `_load_iv_features(engine, ticker, since, until)` L94, `build_materialized(engine, ticker, since, until) -> int` L375-424 (one `engine.begin()` at L413); `gcp/build_options_daily_greeks.py`: `upsert_daily_greeks(engine, ticker, frame) -> int` L90-111 (`engine.begin()` at L109), `lib/features/flow_direction.py::compute_daily_greeks_frame(engine, ticker, since, until, r=DEFAULT_R, q=DEFAULT_Q)` L476. Every loader calls `engine.connect()` or `engine.begin()` on the object it is given, so an object exposing those two methods redirects them.
- `lib/gamma.py`: `SIDES_*` L62-65, `chain_sides(options)` L246-264 (expects `type` = `call`/`put`), `partial_chain_reason` L268, `total_vex`, `build_summary`. `lib/options_greeks.get_rate_and_yield` supplies rates; `RateLookupError` when none.
- Readers with an as-of clock that the Options lane owns: `lib/options_exec_backtest/iv_lookup.py::IVLookup.preload(cls, engine, ticker, start, end, expiry_horizon_days=1)` L96. The API's date routes (`platform/api/routers/options.py::_load_chain_entry` L531, `grid.py::_load_chain_for_historical` L329) are current reads keyed by a date and consult no ledger (spec § Design 10, 12). Briefing (`gcp/premarket_brief.py::_load_gamma_freshness` L131), Insights (`lib/agents/summarizers.py::summarize_options_flow` L657, `summarize_gamma_levels` L748), STRAT (`strat_data_builder._load_gamma_levels`, `p7_build_multi_tf_features._load_gamma_levels` L122, `gcp/research/p2_outcomes_grid._load_levels_for_prior_day` L121) receive the proposal in the PR body; no gamma or chain read exists in `gcp/signal_monitor.py`.
- Patterns to copy: `gcp/bar_recompute.py` (`run_id()` L85, `code_version()` L97 reading `gcp/build_info.json`, `db_value` L233, `json_value` L266, `_instant` L185, `_time_text` L198, `save_report` L386 uploads before any write, `write_group` L663 one transaction with ledger rows); `gcp/gcs_utils.upload_text_to_gcs(bucket, blob_path, text, content_type) -> str` L65 raises on failure.
- Deploy: `deploy_av_options_backfill` `gcp/deploy.sh` L2260-2298 (2Gi, `--max-retries 0`, `--task-timeout 43200`, `--args` comment L2285-2290 on the `^|^` form); `deploy_backfill_ticker` L1294-1313 is the one-off shape; `apply-schema-migrations` L3400-3439.
- Tests: `tests/integration/conftest.py` (`db_engine` session fixture, `clean_db` truncates eleven tables incl. `etf_options_snapshots`, `seed(table, rows)`, `run_sql(sql, params)`); `tests/integration/test_gamma_strict_prior_pg.py` creates `gamma_levels_eod` from `CREATE_TABLE_SQL.split(";")` (L68) and parametrizes `strat`/`p7`; `tests/integration/test_intraday_bar_flags_race.py` holds a transaction on a second connection (L61-115, L364); `tests/gcp/test_bar_recompute.py`, `tests/gcp/test_bar_recompute_schema.py`.

## done_when map

| done_when | Item (abridged) | Tasks |
|---|---|---|
| [0] | collector refusals typed before persistence, differing duplicates refused, no key or vendor text in logs, PG cursors need both sides | 3, 4 |
| [1] | markers block older snapshots; one transaction, injected failure leaves every table byte-identical; markers removed; backfills converge; next-session TF row counts with non-null context | 8, 12 |
| [2] | two-phase `published_at` boundary tests; conflicting or missing ledger unavailable; refusals make zero mutations | 9 |
| [3] | complete-result validation in one snapshot; `unavailable(unrecorded_mutation)`; current reads unchanged; retries | 10 |
| [4] | manifest binding; recomputing `run_id`, `manifest_sha256`, `content_sha256_after` from the ledger and archive | 2, 11 |
| [5] | two-connection competitor row aborts with typed scope error and survives | 8 |
| [6] | negative fixtures exit nonzero before any write | 7, 13 |
| [7] | adapter precondition recorded and enforced before the live recovery | 13, 14 |
| [8] | tests, review, CI, records, gate, audit; close-out records the live run | 14 |

## Capacity (CLAUDE.md rule 0; copied into the PR body)

- **Volume:** 18,908 source rows (two captures at about 1 KiB per record, under 19 MiB raw) written to `etf_options_snapshots`, tens of `gamma_levels_eod` rows, 1 row per ticker in each of `daily_vex`, `options_daily_features` and `etf_options_daily_greeks`, 516 `strat_features_<tf>` rows per ticker for the dependent session (390 + 78 + 26 + 13 + 7 + 2), 2 ledger rows and about 20,000 manifest rows (19,954 in the full-volume run on local PostgreSQL). The collector change adds 0 rows.
- **Velocity:** 300 statements, about, per run inside the recovery transaction (301 measured at full volume, table reflection included), plus 1 in the publication step; batch statements only. 2 provider calls in total. The collector's skip-existing and watermark queries stay 1 statement each.
- **Wall-clock:** 600 s, about, for the statements at 2 s per round trip, plus about 60 s of compute. The job sizing is 2Gi memory, 1 CPU, 0 retries and `--task-timeout 3600`, over 4x that estimate; FEAT-DEPLOY-001 deploys it, not this PR. The full-volume run took 19.0 s against local PostgreSQL with 456 MiB peak memory; Cloud SQL latency is not checked.
- **Cost:** $0 per run × 0 runs/day × 30 = $0/month ongoing, a one-off execution; the 2 provider calls are within the existing plan.

---

### Task 0: Branch, plan and draft PR

Spec: § Delivery and close-out. Advances done_when[8].

**Files:**
- Create: `docs/superpowers/plans/2026-12-28-feat-option-001-chain-collector-recovery.md` (this file)

- [ ] **Step 1: Commit this plan on the branch**: `git checkout -b feature/feat-option-001-chain-collector-recovery origin/main` (already created at `804da733`), `python3 scripts/gate/spec_gate.py --commit`, `git commit -m "docs(plan): FEAT-OPTION-001 collector refusal, revision ledger and bounded recovery implementation plan"`.
- [ ] **Step 2: Push and open the draft PR** titled `FEAT-OPTION-001: collector both-sides refusal, revision ledger and bounded October 8 recovery`, body from the product-delivery skill (spec and plan paths, every `done_when` item as an unticked `- [ ]` line starting with the item's text, the Capacity section above, `Canvas refresh pending: none`).
- [ ] **Step 3: Record the PR number**: set `pr:` in this plan, `python3 scripts/gate/spec_gate.py --commit`, `git commit -m "docs(plan): record PR number"`, push.

---

### Task 1: Ledger tables in the schema

Spec: § Design 4. Advances done_when[1], [2], [4].

**Files:**
- Modify: `gcp/schema.sql` (append after `intraday_bar_flag_coverage`, L5674)
- Modify: `tests/gcp/test_premarket_filter_params.py:335-341` (the pin and its comment)
- Test: `tests/gcp/test_options_revisions_schema.py`

**Interfaces:**
- Produces: tables `options_partition_revisions` and `options_recovery_manifest` exactly as the spec's DDL, each preceded by a comment naming the spec path and `-- written only by gcp/options_chain_recovery.py`, plus `CREATE INDEX IF NOT EXISTS ix_options_partition_revisions_pub ON options_partition_revisions (ticker, snapshot_date, published_at)`.

- [ ] **Step 1: Write the failing tests** in `tests/gcp/test_options_revisions_schema.py`, following `tests/gcp/test_bar_recompute_schema.py`: `test_ledger_tables_are_declared` (regex over the file for both `CREATE TABLE IF NOT EXISTS` blocks, the nine ledger columns, `published_at TIMESTAMPTZ` nullable, `PRIMARY KEY (ticker, snapshot_date, run_id)` and `PRIMARY KEY (run_id, table_name, pk_json)`), `test_ledger_tables_parse_as_single_statements` (`apply_schema.split_statement_groups` yields each `CREATE TABLE` as its own unit).
- [ ] **Step 2: Run to verify failure**: `python3 -m pytest tests/gcp/test_options_revisions_schema.py -v` → FAIL (no match).
- [ ] **Step 3: Implement** the DDL; move `SCHEMA_SHA256` to the new file hash and extend its comment with one line: `and <old hash> before the FEAT-OPTION-001 revision ledger (options_partition_revisions, options_recovery_manifest)`.
- [ ] **Step 4: Run**: `python3 -m pytest tests/gcp/test_options_revisions_schema.py tests/gcp/test_premarket_filter_params.py tests/gcp/test_bar_recompute_schema.py tests/gcp/test_misprint_columns_schema.py -q` → PASS.
- [ ] **Step 5: Commit**: `git commit -am "feat(schema): options_partition_revisions and options_recovery_manifest ledger tables"`

---

### Task 2: Canonical JSON, hashes and run identity

Spec: § Design 5. Advances done_when[4].

**Files:**
- Create: `lib/options_revisions.py`
- Test: `tests/lib/test_options_revisions.py`

**Interfaces:**
- Produces: `canonical_json(value) -> bytes` (RFC 8785 style per Global Constraints; accepts `None`, bool, int, float, str, bytes, `date`, `datetime`/`pd.Timestamp` (aware or naive-as-UTC), `Decimal`, numpy scalars, dict, list; `NaN`/`NaT`/`pd.NA` → `null`; raises `TypeError` for anything else); `sha256_hex(data: bytes) -> str`; `row_content_sha256(row: Mapping[str, Any], key_cols: Sequence[str]) -> str` (canonical JSON of the non-key columns as a dict, so sorted column order); `partition_content_sha256(row_hashes: Iterable[str]) -> str` (sha256 over the sorted hashes joined by `\n`); `manifest_sha256(entries: Sequence[Mapping]) -> str` (canonical JSON of the list sorted by `(table_name, pk_json)`); `RUN_HEADER_EXCLUDED = frozenset({"computed_at", "published_at", "manifest", "manifest_sha256", "partition_content_sha256", "run_id", "row_hashes"})`; `run_id_for(header: Mapping) -> str` (raises `ValueError` naming any excluded key present; otherwise `sha256_hex(canonical_json(header))`); `pk_json(row: Mapping, pk_cols: Sequence[str]) -> str` (canonical JSON of the key columns in the given order, as a list of `[name, value]` pairs).

- [ ] **Step 1: Write the failing tests**: `test_canonical_json_sorts_keys_bytewise` (`{"b":1,"a":2,"Z":3}` → `b'{"Z":3,"a":2,"b":1}'`), `test_canonical_json_scalars` (`float("nan")`, `None`, `pd.NaT` → `null`; `0.1+0.2` → `0.30000000000000004`; `date(2026,10,8)` → `"2026-10-08"`; `pd.Timestamp("2026-10-09T01:01:00Z")` → `"2026-10-09T01:01:00.000000Z"`; `b"\x00\xff"` → `"00ff"`), `test_canonical_json_rejects_unknown_type` (`object()` → `TypeError`), `test_row_content_hash_ignores_key_columns_and_column_order`, `test_partition_hash_is_order_independent`, `test_manifest_hash_sorts_by_table_then_pk`, `test_run_id_refuses_excluded_fields` (each key in `RUN_HEADER_EXCLUDED` → `ValueError`), `test_run_id_is_stable_across_key_order`.
- [ ] **Step 2: Run to verify failure**: `python3 -m pytest tests/lib/test_options_revisions.py -v` → FAIL (`ModuleNotFoundError`).
- [ ] **Step 3: Implement** the module (no SQL yet; Tasks 9 and 10 add the readers).
- [ ] **Step 4: Run**: same command → PASS.
- [ ] **Step 5: Commit**: `git commit -am "feat(options): canonical JSON, content hashes and run identity for the revision ledger"`

---

### Task 3: Collector refuses one-sided and inconsistent chains, logs nothing from the vendor

Spec: § Design 1. Advances done_when[0].

**Files:**
- Modify: `gcp/fetchers/fetch_av_historical_options.py:44-78,125-166,336-338`
- Test: `tests/gcp/test_fetch_av_historical_options.py` (rewrite L197-234; add tests), `tests/gcp/test_av_request_failure_reasons.py` (unchanged, must still pass)

**Interfaces:**
- Produces: `class CollectorRefusal(ValueError)` with attribute `reason: str`; `class IncompleteChainError(CollectorRefusal)` (`reason = "incomplete_chain"`, attribute `sides: str` from `lib.gamma.chain_sides`); `class DuplicateContractError(CollectorRefusal)` (`reason = "duplicate_contracts"`, attribute `n_keys: int`); `require_both_sides(df: pd.DataFrame) -> None` (maps `option_type` `calls`/`puts` to `call`/`put`, calls `gamma.chain_sides`, raises `IncompleteChainError` unless `SIDES_BOTH`; an empty frame is not its concern); `refuse_differing_duplicates(df: pd.DataFrame, conflict_cols: Sequence[str]) -> pd.DataFrame` (rows identical in every column collapse to one; a key with two differing rows raises `DuplicateContractError`; NaN equals NaN for this comparison). `process_ticker` calls, in order, `fetch_av_options`, the empty check, `refuse_differing_duplicates`, `require_both_sides`, then `upsert_dataframe`; both refusals propagate so `main` records the failure and exits 1. The unexpected-response branch logs exactly `"  AV options: unexpected response for %s %s"` with `ticker, fetch_date`; `main` logs `"  ✗ %s %s failed: %s"` with `request_failure_reason(e)`.

- [ ] **Step 1: Rewrite and write the failing tests**. Rewrite `test_process_ticker_dedups_before_upsert` with a both-sided payload whose two duplicate rows are identical in every value (`X1` twice, `last` 1.0) plus one put row: asserts one upsert of 2 rows. Add `test_process_ticker_refuses_differing_duplicates_before_persistence` (the old fixture plus a put row; `pytest.raises(mod.DuplicateContractError)`; `upserts == []`), `test_process_ticker_calls_only_fails_typed_before_persistence` and `..._puts_only_...` (`IncompleteChainError` with `sides == "calls_only"`/`"puts_only"`, no upsert), `test_normalisation_removing_last_put_fails_typed` (one call row, one put row with `strike: "n/a"`; `IncompleteChainError`, no upsert), `test_main_exits_nonzero_on_incomplete_chain` (`monkeypatch.setattr(sys, "argv", ["x", "--tickers", "SPY", "--date", "2026-10-08"])`, `AV_API_KEY` set, `process_ticker` patched to raise `IncompleteChainError`; `pytest.raises(SystemExit)` with `code == 1`), `test_main_failure_log_carries_no_key_or_url` (caplog at ERROR; `process_ticker` raises `requests.HTTPError` built around a response with `status_code=503` and a request URL holding `SENTINEL`; every record's `getMessage()` lacks `SENTINEL` and `apikey=`), `test_unexpected_response_logs_fixed_text_only` (payload `{"Information": PoisonInformation()}` with `__str__` raising; the single WARNING record has `msg == "  AV options: unexpected response for %s %s"` and `args == ("SPY", "2026-10-08")`).
- [ ] **Step 2: Run to verify failure**: `python3 -m pytest tests/gcp/test_fetch_av_historical_options.py -k "dedups or refuses or fails_typed or exits_nonzero or carries_no_key or fixed_text" -v` → FAIL (`AttributeError`/`n_rows == 1`).
- [ ] **Step 3: Implement** the classes, the two helpers, the `process_ticker` order and the two log lines.
- [ ] **Step 4: Run**: `python3 -m pytest tests/gcp/test_fetch_av_historical_options.py tests/gcp/test_av_request_failure_reasons.py -q` → PASS.
- [ ] **Step 5: Commit**: `git commit -am "feat(options): EOD collector refuses one-sided and inconsistent chains before persistence"`

---

### Task 4: Cursors need both sides

Spec: § Design 2. Advances done_when[0].

**Files:**
- Modify: `gcp/fetchers/fetch_av_historical_options.py:128-144,180-246`
- Test: `tests/gcp/test_fetch_av_historical_options.py` (L240-283, L377-511 adjusted), `tests/integration/test_options_collector_cursors_pg.py` (new)

**Interfaces:**
- Produces: module constants `SKIP_EXISTING_SQL` and `WATERMARK_SQL`. `SKIP_EXISTING_SQL` = `SELECT COUNT(DISTINCT option_type) AS sides FROM etf_options_snapshots WHERE ticker = :t AND snapshot_date = :d AND data_source = 'alphavantage' AND market_session = 'EOD' AND option_type IN ('calls','puts')`; a date is skipped only when `sides == 2`. `WATERMARK_SQL` = `SELECT ticker, MAX(snapshot_date) AS d FROM (SELECT ticker, snapshot_date FROM etf_options_snapshots WHERE ticker IN (<placeholders>) AND data_source = 'alphavantage' AND market_session = 'EOD' AND option_type IN ('calls','puts') GROUP BY ticker, snapshot_date HAVING COUNT(DISTINCT option_type) = 2) s GROUP BY ticker`. Both run through `gcp.database.query_to_dataframe_strict`, so a failed query raises instead of reading as "absent".

- [ ] **Step 1: Write the failing tests**. Hermetic: change the three skip-existing tests to patch `gcp.database.query_to_dataframe_strict` and return `pd.DataFrame([{"sides": 2}])`; add `test_skip_existing_does_not_skip_a_one_sided_date` (`sides == 1`, AV is called) and `test_skip_existing_query_failure_raises` (the strict function raises `RuntimeError`; `process_ticker` propagates it); update the resume tests to the strict function and add `test_watermark_sql_requires_both_sides` (asserts `HAVING COUNT(DISTINCT option_type) = 2` and `GROUP BY ticker, snapshot_date` in the SQL). PostgreSQL, in `tests/integration/test_options_collector_cursors_pg.py` using `clean_db` and `seed`: `test_skip_existing_requires_both_sides_pg` (seed calls-only 2026-10-08 → AV stub is called; seed a put → not called), `test_watermark_ignores_one_sided_dates_pg` (both-sided 2026-10-06 and 2026-10-07, calls-only 2026-10-08 → `_resolve_start_from_latest(["SPY"]) == date(2026,10,8)`).
- [ ] **Step 2: Run to verify failure**: `python3 -m pytest tests/gcp/test_fetch_av_historical_options.py -k "skip_existing or watermark or resolve_start" -v` → FAIL.
- [ ] **Step 3: Implement** the two constants and their use.
- [ ] **Step 4: Run**: `python3 -m pytest tests/gcp/test_fetch_av_historical_options.py -q` → PASS; integration tests run under the CI PostgreSQL job (locally with `DB_HOST` set when available; record which).
- [ ] **Step 5: Commit**: `git commit -am "feat(options): collector skip-existing and resume watermarks require both chain sides"`

---

### Task 5: A connection-accepting upsert

Spec: § Design 7. Advances done_when[1].

**Files:**
- Modify: `gcp/database.py:417-528`
- Test: `tests/gcp/test_database_upsert_on.py` (new), `tests/integration/test_options_recovery_pg.py` (started here, extended in Tasks 8 to 12)

**Interfaces:**
- Produces: `upsert_dataframe_on(conn, df, table, conflict_cols, update_cols=None, chunksize=2000) -> int`: the same statement construction as `upsert_dataframe` (reflection cached in `_REFLECTED_TABLES` using `conn`, unknown-column warning, `_coerce_int_columns`, `_na_to_none_records`, `_max_safe_chunksize`) executed on the given SQLAlchemy `Connection` with no `begin()`, no commit and no rollback. `upsert_dataframe` keeps its per-chunk commits and shares the builder `_upsert_statement(tbl, batch, conflict_cols, update_cols)`.

- [ ] **Step 1: Write the failing tests**. Hermetic: `test_upsert_dataframe_on_never_commits` (a fake connection object recording `execute` calls and raising on `commit`/`begin`; a reflected table injected into `_REFLECTED_TABLES`; two chunks → two `execute` calls, return 3 for three rows), `test_upsert_dataframe_still_commits_per_chunk` (existing behaviour: `engine.begin()` entered once per chunk). PostgreSQL: `test_upsert_on_rolls_back_with_its_transaction` (begin, `upsert_dataframe_on` two `daily_vex` rows, rollback → `SELECT count(*)` is 0 from a second connection).
- [ ] **Step 2: Run to verify failure**: `python3 -m pytest tests/gcp/test_database_upsert_on.py -v` → FAIL (`AttributeError`).
- [ ] **Step 3: Implement**.
- [ ] **Step 4: Run**: `python3 -m pytest tests/gcp/test_database_upsert_on.py tests/gcp/ -q -k "database or upsert"` → PASS.
- [ ] **Step 5: Commit**: `git commit -am "feat(database): upsert_dataframe_on writes on a caller-owned connection without committing"`

---

### Task 6: Capture, archive and run header

Spec: § Design 5, § Bounded operational recovery, Review Focus 4. Advances done_when[4], [6].

**Files:**
- Create: `gcp/options_chain_recovery.py`
- Create: `tests/fixtures/options_recovery/spy_2026-10-08_both.json`, `spy_2026-10-08_calls_only.json`, `spy_2026-10-08_dup_differing.json`, `iwm_2026-10-08_both.json`, each with a `<name>.sha256` sidecar (synthetic, six to ten contracts, AV HISTORICAL_OPTIONS shape: `message`, `endpoint`, `data` with `contractID`, `symbol`, `expiration`, `strike`, `type`, `last`, `mark`, `bid`, `ask`, `volume`, `open_interest`, `date`, `implied_volatility`, `delta`, `gamma`, `theta`, `vega`, `rho`)
- Test: `tests/gcp/test_options_chain_recovery.py`

**Interfaces:**
- Produces: `@dataclass(frozen=True) SourceCapture(ticker: str, snapshot_date: date, endpoint: str, parameters: dict, body: bytes, body_sha256: str, captured_at: datetime)`; `capture_historical_options(ticker, snapshot_date, api_key, *, http_get=requests.get, clock=utc_now) -> SourceCapture` (one call, `timeout=60`, `parameters` excludes `apikey`; `raise_for_status`; a body whose JSON lacks `message == "success"` and `endpoint == "Historical Options"` raises `Refusal("vendor_refusal")` and logs the fixed message `"recovery: vendor refusal for %s %s"`; any `requests` exception is re-raised as `Refusal(request_failure_reason(e))`); `load_capture(path: Path, ticker, snapshot_date) -> SourceCapture` (reads the sidecar hash, refuses on mismatch, `captured_at` from the sidecar's second line as RFC 3339); `archive_capture(bucket: str, run_prefix: str, capture: SourceCapture, *, upload=upload_text_to_gcs) -> str` (uploads body as `<prefix>/<ticker>_<date>.json` and the hash record as `.sha256`, returns the gs URL); `build_run_header(*, spec_path, spec_blob_oid, module_path, git_commit, image_digest, configuration_sha256, scope: RunScope, captures: Sequence[SourceCapture], fixtures: Mapping[str, str]) -> dict` (keys exactly: `spec`, `pipeline`, `code_identity`, `configuration_sha256`, `scope`, `sources`, `fixtures`; each source `{endpoint, parameters, body_sha256, captured_at}`); `@dataclass(frozen=True) RunScope(tickers: tuple[str, ...], source_date: date, dependent_date: date, tables: tuple[str, ...])` with `tables` defaulting to the spec's write set in order (`WRITE_SET`), the `strat_features_<tf>` names from `strat_data_builder.TF_LIST`; `class Refusal(Exception)` with `reason`; `utc_now()`.

- [ ] **Step 1: Write the failing tests**: `test_capture_excludes_api_key_and_hashes_body`, `test_capture_vendor_refusal_is_typed_and_unlogged` (caplog: one record, fixed msg, `PoisonInformation` body value never stringified), `test_capture_request_error_carries_no_url` (`SENTINEL` in the exception URL; `Refusal.reason == "request_failed: HTTP 503"`), `test_load_capture_refuses_hash_mismatch`, `test_run_header_keys_and_run_id_stability` (two headers differing only in `captured_at` give different ids; a header with `computed_at` → `ValueError` from `run_id_for`), `test_write_set_order_matches_spec` (`WRITE_SET == ("etf_options_snapshots", "gamma_levels_eod", "daily_vex", "options_daily_features", "etf_options_daily_greeks", "strat_features_1m", ..., "strat_features_4h")`), `test_fixture_sidecars_match` (each fixture's sha256 equals its sidecar).
- [ ] **Step 2: Run to verify failure**: `python3 -m pytest tests/gcp/test_options_chain_recovery.py -v` → FAIL.
- [ ] **Step 3: Implement** the module's capture half and the fixtures.
- [ ] **Step 4: Run**: same → PASS.
- [ ] **Step 5: Commit**: `git commit -am "feat(options): recovery capture, archive and canonical run header"`

---

### Task 7: Validate and compute the exact write set

Spec: § Design 1, 7, 8, 13, § Bounded operational recovery. Advances done_when[6], [1].

**Files:**
- Modify: `gcp/options_chain_recovery.py`
- Test: `tests/gcp/test_options_chain_recovery.py`, `tests/integration/test_options_recovery_pg.py`

**Interfaces:**
- Consumes: Task 3's `require_both_sides`, `refuse_differing_duplicates`, `_normalize_av_response`; Task 5's `upsert_dataframe_on`; `p2_build_gamma_levels._process_one_day`, `_chain_rows_to_options_list`; `lib.gamma.total_vex`; `options_derived.build_materialized`; `flow_direction.compute_daily_greeks_frame`, `build_options_daily_greeks.upsert_daily_greeks`; `strat_data_builder._load_1m_bars`, `_load_vix_per_date`, `_load_gamma_levels`, `_featurize_tf`, `_add_context`, `_compute_terciles`, `TF_LIST`, `FOUR_H_DDL`; `lib.options_greeks.get_rate_and_yield`.
- Produces: `class OpenConnectionEngine` (`__init__(self, conn)`; `connect()` and `begin()` return a context manager yielding `conn` that neither closes nor commits; `dispose()` is a no-op); `validate_captures(captures) -> list[pd.DataFrame]` (per capture: source hash equals `body_sha256`, parse, `_normalize_av_response`, `refuse_differing_duplicates`, `require_both_sides`; any failure raises `Refusal` with reasons `source_hash_mismatch`, `duplicate_contracts`, `incomplete_chain`); `validate_rates(snapshot_date) -> tuple[float, float]` (`get_rate_and_yield`; non-finite or outside `[-0.05, 0.25]` → `Refusal("rate_out_of_range")`); `@dataclass TableWrite(table: str, pk_cols: tuple[str, ...], scope_sql: str, scope_params: dict, writer: Callable[[Connection], int])`; `plan_write_set(conn, scope, frames, rates) -> list[TableWrite]` in `WRITE_SET` order, where each `writer` performs that table's rows for the scope on the open connection: snapshots via `upsert_dataframe_on` with conflict `(ticker, snapshot_ts, option_type, expiration, strike)`; gamma levels via `_process_one_day` then `upsert_dataframe_on`, preceded by `DELETE FROM gamma_levels_eod WHERE ticker=:t AND snapshot_date=:d AND level_kind IN ('king','gate','gamma_balance')` so a stale level cannot survive; `daily_vex` via `total_vex(options, spot)` with spot from the summary; `options_daily_features` via `build_materialized(OpenConnectionEngine(conn), ticker, d, d)`; Greeks via `compute_daily_greeks_frame` and `upsert_daily_greeks`, both on the adapter; each `strat_features_<tf>` via `_load_1m_bars(adapter, ticker, dependent_date - 45 days)`, `_featurize_tf`, `_add_context` with `gamma_df = _load_gamma_levels(adapter, ticker)` (read after the gamma write, so it sees the new rows), `vex_df` from `daily_vex` on the adapter, terciles from the full history, filtered to `bar_date == dependent_date`, written with `upsert_dataframe_on` on `(ticker, ts)`; `scope_sql` selects the full rows of the partition (`snapshot_date = :d` for the daily tables, `bar_date = :d` for the feature tables) ordered by `pk_cols`; `scope_keys(conn, tw) -> set[str]` (the `pk_json` set of the current rows); `unrelated_row_counts(conn, scope) -> dict[str, int]` (per table, rows of the scope's tickers outside the scope dates). An unknown column in a frame (not in the reflected table) is `Refusal("unknown_column")`: the recovery checks frame columns against the reflected table before writing instead of letting `upsert_dataframe_on` drop them.

- [ ] **Step 1: Write the failing tests**. Hermetic: `test_validate_captures_refuses_each_negative_fixture` (parametrized over `calls_only`, `dup_differing`, tampered-hash → reasons `incomplete_chain`, `duplicate_contracts`, `source_hash_mismatch`), `test_validate_rates_refuses_non_finite_and_out_of_range` (patch `get_rate_and_yield` to return `(float("nan"), 0.0)` and `(0.9, 0.0)`), `test_open_connection_engine_never_commits` (fake conn; `begin()` body runs; `commit` never called), `test_plan_write_set_order_and_tables` (patched writers; `[tw.table for tw in plan] == list(WRITE_SET)`). PostgreSQL (fixture `recovery_db` in the new file creates `gamma_levels_eod`, `daily_vex`, every `strat_features_<tf>` from their DDL sources, truncates the write set, seeds 390 one-minute RTH bars for 2026-10-09 in `market_data_intraday` and a `^VIX` daily row): `test_plan_write_set_computes_every_table_in_one_open_transaction` (run every writer inside `conn.begin()`, assert counts inside the transaction: 78 rows in `strat_features_5m`, 390 in `1m`, 26, 13, 7, 2; one row in each daily table; then roll back and assert every count is 0 from a second connection).
- [ ] **Step 2: Run to verify failure**: `python3 -m pytest tests/gcp/test_options_chain_recovery.py -k "validate or open_connection or plan_write_set" -v` → FAIL.
- [ ] **Step 3: Implement**.
- [ ] **Step 4: Run**: hermetic file → PASS; PostgreSQL test under CI or local `DB_HOST`.
- [ ] **Step 5: Commit**: `git commit -am "feat(options): recovery validates captures and computes the exact write set on one open connection"`

---

### Task 8: The recovery transaction

Spec: § Design 3, 7, 9, § Bounded operational recovery. Advances done_when[1], [5], [6].

**Files:**
- Modify: `gcp/options_chain_recovery.py`
- Test: `tests/integration/test_options_recovery_pg.py`, `tests/gcp/test_options_chain_recovery.py`

**Interfaces:**
- Consumes: Task 7's `TableWrite`, `plan_write_set`, `scope_keys`, `unrelated_row_counts`; Task 2's hashes and `pk_json`; Task 6's header.
- Produces: `class ScopeChangedError(Refusal)` (`reason = "scope_changed"`, attribute `table`); `@dataclass RecoveryResult(run_id: str, committed: bool, manifest: list[dict], partition_content_sha256: str, manifest_sha256: str, rows_written: dict[str, int])`; `run_recovery(engine, *, scope: RunScope, captures: Sequence[SourceCapture], header: dict, commit: bool, after_validate: Callable[[], None] | None = None, clock=utc_now) -> RecoveryResult`. One `engine.connect()`; `with conn.begin():` then, in order: `SELECT pg_advisory_xact_lock(hashtext(:k))` for each `(ticker, source_date)`; `expected = {tw.table: scope_keys(conn, tw)}` and `before = {tw.table: {pk_json: row_content_sha256}}` for every `TableWrite`; `unrelated = unrelated_row_counts(conn, scope)`; call `after_validate()` if given; re-read every table's key set and raise `ScopeChangedError(table)` on the first difference (rollback leaves the competitor's row untouched); run each `writer(conn)`; read `after` the same way; check `unrelated_row_counts` unchanged (else `Refusal("unrelated_rows_changed")`); build manifest entries, one per key in `before ∪ after`, with `disposition` `rewritten` (hash changed or new), `no_op` (equal), `deleted` (in before, not after), `content_sha256_before`/`after` (None where absent), `source_identity`, `pipeline`, `configuration_sha256`, `model_rule`, `artifact_sha256`, `code_identity` from the header; insert the ledger row (`published_at` NULL, `run_header` as JSONB text, `computed_at = clock()`, `captured_at` = the capture's) and the manifest rows with `executemany`; retry rule: if a ledger row with this `run_id` already exists, compare `partition_content_sha256` and `manifest_sha256`: equal → `RecoveryResult(committed=False, rows_written={})` after rollback with zero writes, different → `Refusal("content_changed_on_retry")` after rollback; `commit=False` rolls back at the end and returns the result as a dry run. The transaction is READ COMMITTED (the default), so the pre-write re-read sees a competitor's commit.

- [ ] **Step 1: Write the failing tests** in `tests/integration/test_options_recovery_pg.py` with the `recovery_db` fixture and the `spy`/`iwm` both-sided fixtures: `test_dry_run_writes_nothing` (`commit=False`; every write-set table and both ledger tables unchanged from a second connection), `test_committed_run_writes_every_table_and_ledger` (counts as in Task 7 plus one ledger row with `published_at IS NULL` and manifest rows covering every written key), `test_injected_failure_in_final_strat_write_leaves_everything_byte_identical` (monkeypatch the `strat_features_4h` writer to raise after its upsert; snapshot every table and the ledger before, compare after from a second connection), `test_competitor_row_committed_after_validation_aborts_typed` (`after_validate` inserts and commits a calls row for SPY 2026-10-08 on a second connection; `pytest.raises(ScopeChangedError)`; every table equals its pre-run copy plus that row; the row is still there), `test_retry_with_equal_content_is_a_no_op_with_zero_writes` (run twice; second returns `committed=False`, `rows_written == {}`, `computed_at` and manifest rows unchanged), `test_retry_with_changed_content_refuses_with_zero_mutations` (second run with the fixture altered → `Refusal("content_changed_on_retry")`; tables unchanged), `test_repeated_backfill_converges_with_published_at_unchanged` (publish via Task 9 then run a third time → no-op; `published_at` equal), `test_negative_fixtures_exit_before_any_write` (parametrized over the Task 7 refusals plus `unknown_column`; ledger and tables unchanged), `test_dependent_session_rows_have_gamma_context` (for every `tf` in `TF_LIST`: row count equals the session's bar count for that timeframe and `total_gex IS NOT NULL` on every row; 78 for 5m).
- [ ] **Step 2: Run to verify failure**: the new tests → FAIL (`ImportError: run_recovery`).
- [ ] **Step 3: Implement** `run_recovery`.
- [ ] **Step 4: Run**: `python3 -m pytest tests/integration/test_options_recovery_pg.py -q` (CI PostgreSQL or local `DB_HOST`) → PASS; `python3 -m pytest tests/gcp/test_options_chain_recovery.py -q` → PASS.
- [ ] **Step 5: Commit**: `git commit -am "feat(options): one-transaction bounded recovery with manifest and ledger row"`

---

### Task 9: Two-phase publication and ledger visibility

Spec: § Design 6, 10, Review Focus 3 and 5. Advances done_when[2].

**Files:**
- Modify: `lib/options_revisions.py`, `gcp/options_chain_recovery.py`
- Test: `tests/integration/test_options_revisions_pg.py` (new), `tests/lib/test_options_revisions.py`

**Interfaces:**
- Produces, in `lib/options_revisions.py`: `@dataclass(frozen=True) Visibility(visible: bool, reason: str | None)` with constructors `Visibility.ok()` and `Visibility.unavailable(reason)`; `revision_visible(conn, ticker: str, snapshot_date: date, as_of: datetime) -> Visibility`: `SELECT run_id, published_at FROM options_partition_revisions WHERE ticker=:t AND snapshot_date=:d`; no row → `ok()` (an unrepaired partition is visible; the ledger records repairs only); any row with `published_at IS NULL` → `unavailable("unpublished")`; more than one row with `published_at` set → `unavailable("conflicting_ledger")`; `as_of < published_at` → `unavailable("before_publication")`; a query error → `unavailable("ledger_unreadable")` after logging; otherwise `ok()`. A naive `as_of` raises `ValueError`. In `gcp/options_chain_recovery.py`: `publish_revision(engine, *, ticker, snapshot_date, run_id) -> datetime | None`: one short `engine.begin()` running `UPDATE options_partition_revisions SET published_at = clock_timestamp() WHERE ticker=:t AND snapshot_date=:d AND run_id=:r AND published_at IS NULL RETURNING published_at`; returns the stored value (re-read when the UPDATE matched nothing, so a retry returns the existing `published_at`).

- [ ] **Step 1: Write the failing tests**. PostgreSQL: `test_open_recovery_transaction_publishes_nothing` (hold phase 1 open on connection A without committing; on B the data tables are unchanged and the ledger has no row; after A commits, `revision_visible` on B at any later wall time → `unavailable("unpublished")` until phase 2 runs), `test_published_at_is_at_or_after_commit_return` (record `c = clock_timestamp()` on B after phase 1 returns; `p = publish_revision(...)`; `c < p`; `revision_visible(as_of=p)` ok; `as_of = p - 1 microsecond` → `unavailable("before_publication")`), `test_phase_two_is_idempotent` (second call returns the same `p`), `test_conflicting_ledger_is_unavailable` (two published rows), `test_unreadable_ledger_is_unavailable` (`conn` whose `execute` raises), `test_refusal_paths_make_zero_mutations` (each `Refusal` from Task 8 leaves pre-existing and competitor rows intact; ledger empty). Hermetic: `test_revision_visible_rejects_naive_as_of`.
- [ ] **Step 2: Run to verify failure** → FAIL (`ImportError`).
- [ ] **Step 3: Implement**.
- [ ] **Step 4: Run**: both files → PASS.
- [ ] **Step 5: Commit**: `git commit -am "feat(options): two-phase published_at and ledger visibility for as-of readers"`

---

### Task 10: Complete-result validation reader and the Options-owned adapter

Spec: § Design 10. Advances done_when[3].

**Files:**
- Modify: `lib/options_revisions.py`, `lib/options_exec_backtest/iv_lookup.py:96-125`
- Test: `tests/integration/test_options_revisions_pg.py`, `tests/lib/test_options_revisions.py`, `tests/lib/` test for `IVLookup` (the existing module's test file if one exists, else `tests/lib/test_iv_lookup_as_of.py`)

**Interfaces:**
- Produces: `@dataclass(frozen=True) PartitionRead(visibility: Visibility, frame: pd.DataFrame | None, run_id: str | None)`; `read_partition_as_of(engine, *, ticker, snapshot_date: date, as_of: datetime, table: str, pk_cols: Sequence[str], select_sql: str, params: Mapping) -> PartitionRead`: one connection, `conn.execution_options(isolation_level="REPEATABLE READ")`, one transaction: `revision_visible`; if ok and a published row exists, `validate_partition(conn, run_id, table, pk_cols, live_rows)` which reads the manifest entries for `(run_id, table)` and compares the complete live key set and `(pk_json, row_content_sha256)` tuples of the partition's rows (`scope_sql` rebuilt from `table`, `ticker`, `snapshot_date`) with the recorded `content_sha256_after` of entries whose disposition is not `deleted`, and requires no live row for a `deleted` entry; any difference → `Visibility.unavailable("unrecorded_mutation")` and `frame=None`; then `select_sql` with `params` in the same transaction; a connection that cannot set `REPEATABLE READ` (the engine's dialect refuses) → `unavailable("unrecorded_mutation")` with no data. `IVLookup.preload(cls, engine, ticker, start, end, expiry_horizon_days=1, as_of: datetime | None = None)`: when `as_of` is given, each `snapshot_date` in the loaded frame is checked with `revision_visible` on the same connection and the rows of an unavailable date are dropped, recorded in `self.unavailable_dates: dict[date, str]`; `as_of=None` is the current read, unchanged.

- [ ] **Step 1: Write the failing tests**. PostgreSQL, after a committed and published recovery from the fixtures: `test_changed_value_under_unchanged_key_is_unrecorded_mutation` (UPDATE one snapshot row's `last_price` on a second connection, commit, then read → `unavailable("unrecorded_mutation")`, `frame is None`), `test_new_key_is_unrecorded_mutation`, `test_resurrected_deleted_key_is_unrecorded_mutation` (re-insert a marker row the recovery deleted), `test_key_payload_reassignment_is_unrecorded_mutation` (swap two rows' non-key values), `test_competitor_commit_after_snapshot_start_is_invisible` (open the reader's transaction via a hook, commit a change on B, finish: the read returns exactly the validated data, not B's values), `test_current_read_shows_later_values` (plain `SELECT` sees B's change), `test_ledger_and_manifest_rows_are_byte_identical_after_reads`, `test_iv_lookup_preload_drops_unavailable_dates_when_as_of_given` and `test_iv_lookup_preload_without_as_of_is_unchanged`. Hermetic: `test_read_partition_rejects_naive_as_of`.
- [ ] **Step 2: Run to verify failure** → FAIL.
- [ ] **Step 3: Implement**.
- [ ] **Step 4: Run**: `python3 -m pytest tests/integration/test_options_revisions_pg.py tests/lib/test_options_revisions.py tests/lib/ -q -k "options_revisions or iv_lookup"` → PASS.
- [ ] **Step 5: Commit**: `git commit -am "feat(options): as-of readers validate the complete recorded partition in one snapshot"`

---

### Task 11: Manifest export and ledger verification

Spec: § Design 5, 9. Advances done_when[4].

**Files:**
- Modify: `gcp/options_chain_recovery.py`
- Test: `tests/gcp/test_options_chain_recovery.py`, `tests/integration/test_options_recovery_pg.py`

**Interfaces:**
- Produces: `export_manifest(bucket: str, run_id: str, header: dict, entries: Sequence[dict], *, upload=upload_text_to_gcs) -> tuple[str, str]` (uploads `options-recovery/<run_id>/manifest.json`, canonical JSON of `{"run_header": header, "entries": sorted entries}`, returns `(gs_url, sha256)`; the sha256 of the uploaded entries equals `manifest_sha256(entries)` by construction and the function asserts it); `verify_ledger_row(conn, *, ticker, snapshot_date, run_id, archived_bodies: Mapping[str, bytes]) -> VerifyReport` with `@dataclass VerifyReport(run_id_ok: bool, manifest_ok: bool, source_rows_ok: bool, missing: list[str], extra: list[str], mismatched: list[str])`: recomputes `run_id_for(run_header)` from the stored JSONB, `manifest_sha256` from the stored manifest rows, and for `etf_options_snapshots` every `content_sha256_after` from the archived bytes through `_normalize_av_response` and `row_content_sha256`; dangling (manifest row without a ledger row), missing (ledger key with no manifest row), extra (manifest row for a key the partition never had), tampered (any stored hash differing), deleted (a `deleted` entry whose key is live) and visibility atomicity (`published_at` set while manifest rows are absent) each produce a `False` flag and a named entry.

- [ ] **Step 1: Write the failing tests**. Hermetic: `test_export_manifest_hash_equals_manifest_sha256`, `test_export_manifest_upload_failure_raises` (upload raising → propagates, nothing swallowed). PostgreSQL, after a committed run and with the process state discarded (new `VerifyReport` built only from the database and the fixture bytes): `test_verify_reproduces_run_id_manifest_and_source_hashes`, `test_verify_flags_tampered_manifest_hash`, `test_verify_flags_dangling_manifest_row`, `test_verify_flags_missing_manifest_row`, `test_verify_flags_extra_manifest_row`, `test_verify_flags_resurrected_deleted_key`, `test_verify_flags_published_without_manifest`, `test_manifest_completeness_over_dispositions` (every `rewritten`, `no_op` and `deleted` key of the run is present exactly once).
- [ ] **Step 2: Run to verify failure** → FAIL.
- [ ] **Step 3: Implement**.
- [ ] **Step 4: Run** both files → PASS.
- [ ] **Step 5: Commit**: `git commit -am "feat(options): manifest export and ledger verification from stored rows and archived bytes"`

---

### Task 12: Unavailable date markers

Spec: § Design 3. Advances done_when[1].

**Files:**
- Modify: `gcp/options_chain_recovery.py`
- Test: `tests/integration/test_options_recovery_pg.py`, `tests/gcp/test_options_chain_recovery.py`

**Interfaces:**
- Produces: `MARKER_LEVEL_KIND = "unavailable"`; `marker_rows(ticker, snapshot_date, frames) -> list[dict]` (one row: `level_kind = MARKER_LEVEL_KIND`, `level_strike` = the minimum strike present in the one-sided source frame, `tags = "unavailable_marker"`, every other value column `None`); `run_recovery(..., mark_unavailable: bool = False)`: with `mark_unavailable=True` the captures may be one-sided; `validate_captures` is called with `allow_one_sided=True`, no snapshot, level, VEX, feature or Greeks row is written, and the gamma-levels writer inserts the marker rows; a successful both-sided run deletes `level_kind = MARKER_LEVEL_KIND` rows of the partition (manifest disposition `deleted`).

- [ ] **Step 1: Write the failing tests**. PostgreSQL: `test_mark_unavailable_writes_only_a_marker_and_ledger` (calls-only fixture; one `gamma_levels_eod` row with `level_kind='unavailable'`, `total_gex IS NULL`; no snapshot rows; ledger row present), `test_marker_blocks_older_snapshot_for_both_builders` (seed a complete 2026-10-06 snapshot; mark 2026-10-08 unavailable; for `strat` and `p7`, `_load_gamma_levels` plus `_add_context` on bars dated 2026-10-09 gives NaN `total_gex` and `gamma_regime == "unknown"`), `test_successful_recovery_removes_the_marker` (mark, then recover both-sided; no `unavailable` row remains; the manifest holds a `deleted` entry for it). Hermetic: `test_marker_rows_carry_null_context_and_a_source_strike`.
- [ ] **Step 2: Run to verify failure** → FAIL.
- [ ] **Step 3: Implement**.
- [ ] **Step 4: Run** both files → PASS.
- [ ] **Step 5: Commit**: `git commit -am "feat(options): unavailable date markers written and removed by the recovery"`

---

### Task 13: Recovery CLI, adapter precondition and job deployment

Spec: § Design 10 (precondition), § Bounded operational recovery, § Delivery, Review Focus 3. Advances done_when[6], [7].

**Files:**
- Modify: `gcp/options_chain_recovery.py` (`main`), `gcp/deploy.sh` (new `deploy_options_chain_recovery` beside `deploy_backfill_ticker`, wired where the other one-off jobs are listed)
- Test: `tests/gcp/test_options_chain_recovery.py`, the deploy-config test module that covers one-off jobs (find with `grep -ln "backfill-ticker" tests/gcp/*.py`)

**Interfaces:**
- Produces: `@dataclass(frozen=True) AdapterRecord(reader: str, pr: int, merge_sha: str, jobs: tuple[str, ...])`; `check_adapter_preconditions(adapters: Sequence[AdapterRecord], deployed_digests: Mapping[str, str], running_executions: Mapping[str, str], digest_contains_commit: Callable[[str, str], bool]) -> list[str]` (pure; returns one line per failure: an adapter absent, a job whose deployed digest does not contain the merge commit, a job with an execution still running a pre-adapter digest; empty list means the precondition holds); `main(argv=None) -> int` with arguments `--tickers SPY,IWM`, `--source-date 2026-10-08`, `--dependent-date 2026-10-09`, `--fixture TICKER=PATH` (repeatable; without it the job captures live), `--commit` (default dry run), `--mark-unavailable`, `--publish-only`, `--adapters FILE` (JSON list of `AdapterRecord`), `--deployed FILE` (JSON of `{job: digest}` and `{job: running digest}` as read with `gcloud run jobs describe` and `executions list`, produced by the operator outside the job), `--bucket` (default `GCS_BUCKET`), `--verify-only`; exit codes: 0 success or clean dry run, 2 usage, 3 `Refusal` or `ScopeChangedError` before any write, 4 adapter precondition failed, 5 phase 2 failed after phase 1 committed (the message names `--publish-only`). `--commit` without `--adapters` and `--deployed`, or with a non-empty precondition list, exits 4 before any capture. Deploy: `deploy_options_chain_recovery` creates or updates job `options-chain-recovery` with `--memory 2Gi --cpu 1 --max-retries 0 --task-timeout 1800`, `--command "python,-m,gcp.options_chain_recovery"`, no default args (every run passes `--args` explicitly, `^|^` form because of `=`), the backfill job's secrets and env.

- [ ] **Step 1: Write the failing tests**: `test_check_adapter_preconditions_reports_each_failure_kind`, `test_check_adapter_preconditions_empty_when_all_deployed`, `test_main_dry_run_by_default` (patched `run_recovery` records `commit=False`), `test_main_commit_refuses_without_precondition_files` (exit 4, `run_recovery` not called), `test_main_commit_refuses_failed_precondition` (exit 4), `test_main_refusal_exits_3_before_write`, `test_main_publish_only_runs_phase_two_only`, `test_main_phase_two_failure_exits_5_and_names_publish_only`, `test_main_logs_no_key` (argv with `AV_API_KEY` sentinel in env; caplog clean), and in the deploy-config test module: `test_options_chain_recovery_job_flags` (`--max-retries 0`, `--task-timeout 1800`, `--memory 2Gi`, command module).
- [ ] **Step 2: Run to verify failure** → FAIL.
- [ ] **Step 3: Implement** `main` and the deploy function.
- [ ] **Step 4: Run**: `python3 -m pytest tests/gcp/test_options_chain_recovery.py tests/gcp/ -q -k "deploy"` → PASS; `bash -n gcp/deploy.sh`.
- [ ] **Step 5: Commit**: `git commit -am "feat(options): recovery CLI with adapter precondition, publish-only mode and Cloud Run job"`

---

### Task 14: Close

Spec: § Done when, § Delivery and close-out. Advances done_when[7], [8].

**Files:**
- Modify: `docs/product/02-FEATURE-CATALOG.md` (FEAT-OPTION-001 record only: Status, Evidence status, Last reviewed), `docs/product/12-PR-ISSUE-TRACEABILITY.md` (this PR under FEAT-OPTION-001)

- [ ] **Step 1: Catalog record**: Status names part two as implemented on this branch with the live recovery, the schema apply and the job deployment pending the owner's yes; Evidence status names the hermetic and real-PostgreSQL suites only; Last reviewed = the head commit's date.
- [ ] **Step 2: Traceability**: one paragraph for this PR under FEAT-OPTION-001 naming the spec, the plan, issue #1259 and the two ledger tables.
- [ ] **Step 3: PR body**: tick every `done_when` item with its evidence (test names, files); done_when[7] is ticked only as "recorded and enforced": the body lists the adapter readers by lane with their PR numbers where merged (part one #1916 for the Options readers; Briefing, Insights, STRAT: none yet) and states that `--commit` exits 4 until every adapter is merged and deployed, with the live run's own close-out comment to carry the digests; add the section `## As-of adapter proposal` with, per lane, the function to change, the `revision_visible` call to add and the test to copy; add `## Decisions recorded`.
- [ ] **Step 4: Audits**: `python3 scripts/export_openapi.py --check` (unchanged); `python3 scripts/maintenance/docs_audit.py --write-issues-snapshot <scratch>/issues.json --json` on the branch and `--issues-snapshot` on a main worktree, no new finding; `python3 scripts/gate/spec_gate.py --pr origin/main HEAD`.
- [ ] **Step 5: Tests**: `python3 -m pytest tests/gcp/test_fetch_av_historical_options.py tests/gcp/test_av_request_failure_reasons.py tests/gcp/test_options_chain_recovery.py tests/gcp/test_options_revisions_schema.py tests/gcp/test_database_upsert_on.py tests/lib/test_options_revisions.py tests/gcp/test_premarket_filter_params.py -q` → PASS; full hermetic suite `python3 -m pytest tests/ --ignore=tests/integration -q -x -n 4` → PASS; integration suites green in CI.
- [ ] **Step 6: Commit and mark ready**: `git commit -am "docs(product): FEAT-OPTION-001 record and traceability for the collector refusal and revision ledger"`, push, mark the PR ready for review, post the Codex first-review receipts as each row first reads Completed.
