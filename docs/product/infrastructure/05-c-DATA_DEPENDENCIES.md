# Data Dependencies — table-level write/read graph

**Last reviewed:** unknown · **Last scanned:** 2026-12-22 · **Owner:** TBD

**Generated 2026-09-07** from [`gcp/schema.sql`](../../../gcp/schema.sql), a whole-word scan of `gcp/`, `lib/`, `scripts/` and `platform/api` (tests and `archive/` excluded), and the 2026-09-07 live table statistics, by [`scripts/maintenance/doc_inventory.py`](../../../scripts/maintenance/doc_inventory.py). Every citation is a `file:line` you can open. The blocks between `<!-- inventory:*:start/end -->` markers are rendered by `doc_inventory.py`, and the pull request that changes what they cite carries the new render (REQ-GOV-004); the prose between them is maintained by hand.

This doc complements [ARCHITECTURE.md](05-a-ARCHITECTURE.md) §5 (schema by domain) and §6 (jobs). Where ARCHITECTURE says "job X runs module Y", this doc answers "module Y writes table Z, and Z is read by A, B, C".

> **Partition handling.** `market_data_intraday` is LIST-partitioned by ticker into five children (`_spy`, `_iwm`, `_qqq`, `_spx`, `_other`). Writes are routed by Postgres through the parent, so no child has a writer of its own. Four of them ARE read directly, by name assembled at run time: `scripts/analysis/per_ticker_calibration.py` builds the suffix for SPY / IWM / QQQ / SPX, and `gcp/research/p2_outcomes_grid.py`, `gcp/research/strat_engine/strat_data_builder.py`, `lib/options_exec_backtest/runner.py` and `gcp/research/p7_build_multi_tf_features.py` look one up in a per-ticker mapping. Those four therefore carry §3 reference sections; `_other` is named by no branch and appears only in §1 and §5.
>
> **Runtime tables.** The live database holds 28 relations that `gcp/schema.sql` does not declare (`strat_features_*`, `magnitude_*`, `gamma_levels_eod`, `daily_vex`, `gamma_events`, `*_30m_predictions`, `market_data_indicators*`, `market_data_cross_asset`); they are created by research and analytics jobs at runtime. They are listed in §1b with row counts but have no write/read graph here because their names are built dynamically in code.
>
> **Ad-hoc access.** [`scripts/db_query_cr.sh`](../../../scripts/db_query_cr.sh) → the `db-query` Cloud Run Job can read or (with `--commit`) write any table. It is an operator tool, not a pipeline component, and is not listed as a writer or reader.

---

## 1. Table inventory (declared in `gcp/schema.sql`)

<!-- inventory:tables:start -->
| Relation | Kind | Defined |
|---|---|---|
| `admin_refresh_leases` | table | [`gcp/schema.sql:5440`](../../../gcp/schema.sql#L5440) |
| `archive_yahoo_earnings_options_snapshots` | table | [`gcp/schema.sql:566`](../../../gcp/schema.sql#L566) |
| `archive_yahoo_etf_options_snapshots` | table | [`gcp/schema.sql:563`](../../../gcp/schema.sql#L563) |
| `archive_yahoo_market_data_daily` | table | [`gcp/schema.sql:557`](../../../gcp/schema.sql#L557) |
| `archive_yahoo_market_data_intraday` | table | [`gcp/schema.sql:560`](../../../gcp/schema.sql#L560) |
| `backtest_reports` | table | [`gcp/schema.sql:4249`](../../../gcp/schema.sql#L4249) |
| `backtest_sweeps` | table | [`gcp/schema.sql:4220`](../../../gcp/schema.sql#L4220) |
| `backtest_trades` | table | [`gcp/schema.sql:4178`](../../../gcp/schema.sql#L4178) |
| `backtest_walk_forward_folds` | table | [`gcp/schema.sql:4275`](../../../gcp/schema.sql#L4275) |
| `bar_recompute_ledger` | table | [`gcp/schema.sql:5598`](../../../gcp/schema.sql#L5598) |
| `daily_rates` | table | [`gcp/schema.sql:536`](../../../gcp/schema.sql#L536) |
| `earnings_calendar` | table | [`gcp/schema.sql:576`](../../../gcp/schema.sql#L576) |
| `earnings_calibration` | table | [`gcp/schema.sql:4368`](../../../gcp/schema.sql#L4368) |
| `earnings_history` | table | [`gcp/schema.sql:737`](../../../gcp/schema.sql#L737) |
| `earnings_options_snapshots` | table | [`gcp/schema.sql:475`](../../../gcp/schema.sql#L475) |
| `earnings_options_strategy_insights` | table | [`gcp/schema.sql:4596`](../../../gcp/schema.sql#L4596) |
| `earnings_options_strategy_winners` | table | [`gcp/schema.sql:4624`](../../../gcp/schema.sql#L4624) |
| `earnings_reactions` | table | [`gcp/schema.sql:783`](../../../gcp/schema.sql#L783) |
| `earnings_upcoming_with_history` | table | [`gcp/schema.sql:5152`](../../../gcp/schema.sql#L5152) |
| `economic_events` | table | [`gcp/schema.sql:1455`](../../../gcp/schema.sql#L1455) |
| `etf_options_daily_greeks` | table | [`gcp/schema.sql:382`](../../../gcp/schema.sql#L382) |
| `etf_options_snapshots` | table | [`gcp/schema.sql:175`](../../../gcp/schema.sql#L175) |
| `exit_config_overrides` | table | [`gcp/schema.sql:3597`](../../../gcp/schema.sql#L3597) |
| `historical_signals` | table | [`gcp/schema.sql:2440`](../../../gcp/schema.sql#L2440) |
| `indicator_correlation` | table | [`gcp/schema.sql:4437`](../../../gcp/schema.sql#L4437) |
| `insider_transactions` | table | [`gcp/schema.sql:992`](../../../gcp/schema.sql#L992) |
| `insight_reports` | table | [`gcp/schema.sql:1554`](../../../gcp/schema.sql#L1554) |
| `insight_reports_history` | table | [`gcp/schema.sql:2371`](../../../gcp/schema.sql#L2371) |
| `insight_runs` | table | [`gcp/schema.sql:1590`](../../../gcp/schema.sql#L1590) |
| `intraday_bar_flag_coverage` | table | [`gcp/schema.sql:5651`](../../../gcp/schema.sql#L5651) |
| `intraday_bar_flags` | table | [`gcp/schema.sql:5628`](../../../gcp/schema.sql#L5628) |
| `intraday_flow_15m` | table | [`gcp/schema.sql:422`](../../../gcp/schema.sql#L422) |
| `intraday_gex_15m` | table | [`gcp/schema.sql:443`](../../../gcp/schema.sql#L443) |
| `job_runs` | table | [`gcp/schema.sql:5289`](../../../gcp/schema.sql#L5289) |
| `journal_entries` | table | [`gcp/schema.sql:1213`](../../../gcp/schema.sql#L1213) |
| `level_param_policy` | table | [`gcp/schema.sql:2214`](../../../gcp/schema.sql#L2214) |
| `market_data_daily` | table | [`gcp/schema.sql:37`](../../../gcp/schema.sql#L37) |
| `market_data_intraday` | table | [`gcp/schema.sql:140`](../../../gcp/schema.sql#L140) |
| `market_data_intraday_iwm` | partition of `market_data_intraday` | [`gcp/schema.sql:158`](../../../gcp/schema.sql#L158) |
| `market_data_intraday_other` | partition of `market_data_intraday` | [`gcp/schema.sql:164`](../../../gcp/schema.sql#L164) |
| `market_data_intraday_qqq` | partition of `market_data_intraday` | [`gcp/schema.sql:160`](../../../gcp/schema.sql#L160) |
| `market_data_intraday_spx` | partition of `market_data_intraday` | [`gcp/schema.sql:162`](../../../gcp/schema.sql#L162) |
| `market_data_intraday_spy` | partition of `market_data_intraday` | [`gcp/schema.sql:156`](../../../gcp/schema.sql#L156) |
| `model_routing` | table | [`gcp/schema.sql:1522`](../../../gcp/schema.sql#L1522) |
| `news_sentiment` | table | [`gcp/schema.sql:1632`](../../../gcp/schema.sql#L1632) |
| `options_daily_features` | table | [`gcp/schema.sql:285`](../../../gcp/schema.sql#L285) |
| `options_partition_revisions` | table | [`gcp/schema.sql:6133`](../../../gcp/schema.sql#L6133) |
| `options_recovery_manifest` | table | [`gcp/schema.sql:6150`](../../../gcp/schema.sql#L6150) |
| `playbook_cards` | table | [`gcp/schema.sql:1381`](../../../gcp/schema.sql#L1381) |
| `playbook_cards_staging` | table | [`gcp/schema.sql:5263`](../../../gcp/schema.sql#L5263) |
| `premarket_analysis` | table | [`gcp/schema.sql:1327`](../../../gcp/schema.sql#L1327) |
| `premarket_analysis_history` | table | [`gcp/schema.sql:2056`](../../../gcp/schema.sql#L2056) |
| `ranker_runs` | table | [`gcp/schema.sql:1067`](../../../gcp/schema.sql#L1067) |
| `realtime_gex_15m` | table | [`gcp/schema.sql:462`](../../../gcp/schema.sql#L462) |
| `regime_combo_results` | table | [`gcp/schema.sql:4514`](../../../gcp/schema.sql#L4514) |
| `replay` | table | [`gcp/schema.sql:5697`](../../../gcp/schema.sql#L5697) |
| `schema_apply_history` | table | [`gcp/schema.sql:5454`](../../../gcp/schema.sql#L5454) |
| `sec_filings` | table | [`gcp/schema.sql:959`](../../../gcp/schema.sql#L959) |
| `signal_alerts` | table | [`gcp/schema.sql:1085`](../../../gcp/schema.sql#L1085) |
| `signal_metrics` | table | [`gcp/schema.sql:3827`](../../../gcp/schema.sql#L3827) |
| `strat_combo_results` | table | [`gcp/schema.sql:4546`](../../../gcp/schema.sql#L4546) |
| `strat_levels` | table | [`gcp/schema.sql:1672`](../../../gcp/schema.sql#L1672) |
| `ticker_calibration` | table | [`gcp/schema.sql:3510`](../../../gcp/schema.sql#L3510) |
| `ticker_info` | table | [`gcp/schema.sql:2505`](../../../gcp/schema.sql#L2505) |
| `ticker_level_params` | table | [`gcp/schema.sql:2227`](../../../gcp/schema.sql#L2227) |
| `top_movers_daily` | table | [`gcp/schema.sql:1018`](../../../gcp/schema.sql#L1018) |
| `top_movers_intraday` | table | [`gcp/schema.sql:1042`](../../../gcp/schema.sql#L1042) |
| `trades` | table | [`gcp/schema.sql:1170`](../../../gcp/schema.sql#L1170) |
| `user_preferences` | table | [`gcp/schema.sql:5377`](../../../gcp/schema.sql#L5377) |
| `user_profile` | table | [`gcp/schema.sql:5408`](../../../gcp/schema.sql#L5408) |
| `user_roles` | table | [`gcp/schema.sql:5326`](../../../gcp/schema.sql#L5326) |
| `user_style_results` | table | [`gcp/schema.sql:5245`](../../../gcp/schema.sql#L5245) |
| `user_watchlists` | table | [`gcp/schema.sql:2677`](../../../gcp/schema.sql#L2677) |
| `waitlist_signups` | table | [`gcp/schema.sql:5232`](../../../gcp/schema.sql#L5232) |
| `walk_forward_results` | table | [`gcp/schema.sql:4321`](../../../gcp/schema.sql#L4321) |
| `watched_tickers` | table | [`gcp/schema.sql:2668`](../../../gcp/schema.sql#L2668) |
| `watchlist_history` | table | [`gcp/schema.sql:2797`](../../../gcp/schema.sql#L2797) |
| `watchlist_history_origin` | table | [`gcp/schema.sql:3403`](../../../gcp/schema.sql#L3403) |
| `watchlists` | table | [`gcp/schema.sql:2561`](../../../gcp/schema.sql#L2561) |
| `earnings_event_outcomes` | materialized view | [`gcp/schema.sql:4762`](../../../gcp/schema.sql#L4762) |
| `earnings_ticker_lean` | materialized view | [`gcp/schema.sql:4957`](../../../gcp/schema.sql#L4957) |
| `v_etf_options_node` | view | [`gcp/schema.sql:319`](../../../gcp/schema.sql#L319) |
<!-- inventory:tables:end -->

### 1b. Live relations, rows and sizes (2026-09-07)

<!-- inventory:dbtables:start -->
| Relation (live) | Rows (estimate; — for views) | Size | Declared in |
|---|---|---|---|
| `admin_refresh_leases` | 0 | 16 kB | `gcp/schema.sql` |
| `archive_yahoo_earnings_options_snapshots` | 0 | 24 kB | `gcp/schema.sql` |
| `archive_yahoo_etf_options_snapshots` | 0 | 40 kB | `gcp/schema.sql` |
| `archive_yahoo_market_data_daily` | 0 | 24 kB | `gcp/schema.sql` |
| `archive_yahoo_market_data_intraday` | 0 | 5920 kB | `gcp/schema.sql` |
| `backtest_reports` | 1 | 144 kB | `gcp/schema.sql` |
| `backtest_sweeps` | 45 | 96 kB | `gcp/schema.sql` |
| `backtest_trades` | 149,898 | 48 MB | `gcp/schema.sql` |
| `backtest_walk_forward_folds` | 0 | 496 kB | `gcp/schema.sql` |
| `daily_rates` | 2,916 | 424 kB | `gcp/schema.sql` |
| `daily_vex` | 218 | 936 kB | **runtime-created** (not in schema.sql) |
| `earnings_calendar` | 60,076 | 24 MB | `gcp/schema.sql` |
| `earnings_calibration` | 0 | 48 kB | `gcp/schema.sql` |
| `earnings_event_outcomes` | 0 | 24 kB | `gcp/schema.sql` (materialized view) |
| `earnings_history` | 132,353 | 41 MB | `gcp/schema.sql` |
| `earnings_options_snapshots` | 0 | 588 MB | `gcp/schema.sql` |
| `earnings_options_strategy_insights` | 0 | 104 kB | `gcp/schema.sql` |
| `earnings_options_strategy_winners` | 0 | 160 kB | `gcp/schema.sql` |
| `earnings_reactions` | 62,783 | 50 MB | `gcp/schema.sql` |
| `earnings_ticker_lean` | 0 | 32 kB | `gcp/schema.sql` (materialized view) |
| `earnings_upcoming_with_history` | 46,320 | 15 MB | `gcp/schema.sql` |
| `economic_events` | 2,981 | 648 kB | `gcp/schema.sql` |
| `etf_options_daily_greeks` | 8,042 | 976 kB | `gcp/schema.sql` |
| `etf_options_snapshots` | 141,113,379 | 74 GB | `gcp/schema.sql` |
| `exit_config_overrides` | 0 | 48 kB | `gcp/schema.sql` |
| `gamma_events` | 0 | 3456 kB | **runtime-created** (not in schema.sql) |
| `gamma_levels_eod` | 102,442 | 31 MB | **runtime-created** (not in schema.sql) |
| `historical_signals` | 96,376 | 3376 MB | `gcp/schema.sql` |
| `indicator_correlation` | 3,016 | 1512 kB | `gcp/schema.sql` |
| `insider_transactions` | 1,708,432 | 594 MB | `gcp/schema.sql` |
| `insight_reports` | 790 | 4384 kB | `gcp/schema.sql` |
| `insight_reports_history` | 846 | 3200 kB | `gcp/schema.sql` |
| `insight_runs` | 948 | 360 kB | `gcp/schema.sql` |
| `intraday_flow_15m` | 529,920 | 63 MB | `gcp/schema.sql` |
| `intraday_gex_15m` | 487,540 | 87 MB | `gcp/schema.sql` |
| `iwm_30m_predictions` | 0 | 352 kB | **runtime-created** (not in schema.sql) |
| `job_runs` | 14 | 48 kB | `gcp/schema.sql` |
| `journal_entries` | 2 | 1288 kB | `gcp/schema.sql` |
| `magnitude_per_bar_predictions` | 15,380 | 4584 kB | **runtime-created** (not in schema.sql) |
| `magnitude_walk_forward_results` | 1,695 | 1184 kB | **runtime-created** (not in schema.sql) |
| `market_data_cross_asset` | 0 | 16 kB | **runtime-created** (not in schema.sql) |
| `market_data_daily` | 5,553,479 | 3895 MB | `gcp/schema.sql` |
| `market_data_indicators` | 0 | 0 bytes | **runtime-created** (not in schema.sql) (partitioned table) |
| `market_data_indicators_iwm` | 0 | 2200 kB | **runtime-created** (not in schema.sql) |
| `market_data_indicators_other` | 0 | 16 kB | **runtime-created** (not in schema.sql) |
| `market_data_indicators_qqq` | 0 | 2224 kB | **runtime-created** (not in schema.sql) |
| `market_data_indicators_spy` | 0 | 2232 kB | **runtime-created** (not in schema.sql) |
| `market_data_intraday` | 0 | 0 bytes | `gcp/schema.sql` (partitioned table) |
| `market_data_intraday_iwm` | 2,006,813 | 512 MB | `gcp/schema.sql` |
| `market_data_intraday_other` | 5,653,650 | 67 GB | `gcp/schema.sql` |
| `market_data_intraday_qqq` | 2,281,849 | 585 MB | `gcp/schema.sql` |
| `market_data_intraday_spx` | 0 | 2144 kB | `gcp/schema.sql` |
| `market_data_intraday_spy` | 2,432,886 | 664 MB | `gcp/schema.sql` |
| `model_routing` | 0 | 24 kB | `gcp/schema.sql` |
| `news_sentiment` | 212,368 | 298 MB | `gcp/schema.sql` |
| `options_daily_features` | 8,042 | 1112 kB | `gcp/schema.sql` |
| `playbook_cards` | 72 | 144 kB | `gcp/schema.sql` |
| `playbook_cards_staging` | 0 | 16 kB | `gcp/schema.sql` |
| `premarket_analysis` | 383 | 1208 kB | `gcp/schema.sql` |
| `premarket_analysis_history` | 702 | 1664 kB | `gcp/schema.sql` |
| `qqq_30m_predictions` | 0 | 352 kB | **runtime-created** (not in schema.sql) |
| `ranker_runs` | 93 | 840 kB | `gcp/schema.sql` |
| `realtime_gex_15m` | 6,321 | 904 kB | `gcp/schema.sql` |
| `regime_combo_results` | 8,640 | 3872 kB | `gcp/schema.sql` |
| `sec_filings` | 4,274 | 1560 kB | `gcp/schema.sql` |
| `signal_alerts` | 3,011 | 2648 kB | `gcp/schema.sql` |
| `signal_metrics` | 179,485 | 58 MB | `gcp/schema.sql` |
| `spy_30m_predictions` | 0 | 352 kB | **runtime-created** (not in schema.sql) |
| `strat_combo_results` | 0 | 32 kB | `gcp/schema.sql` |
| `strat_features_15m` | 206,458 | 303 MB | **runtime-created** (not in schema.sql) |
| `strat_features_1m` | 3,105,422 | 4080 MB | **runtime-created** (not in schema.sql) |
| `strat_features_30m` | 103,261 | 152 MB | **runtime-created** (not in schema.sql) |
| `strat_features_4h` | 18,542 | 26 MB | **runtime-created** (not in schema.sql) |
| `strat_features_5m` | 587,853 | 811 MB | **runtime-created** (not in schema.sql) |
| `strat_features_60m` | 55,619 | 81 MB | **runtime-created** (not in schema.sql) |
| `strat_features_levels_15m` | 206,661 | 368 MB | **runtime-created** (not in schema.sql) |
| `strat_features_levels_1m` | 3,087,834 | 8155 MB | **runtime-created** (not in schema.sql) |
| `strat_features_levels_30m` | 103,261 | 184 MB | **runtime-created** (not in schema.sql) |
| `strat_features_levels_4h` | 18,542 | 28 MB | **runtime-created** (not in schema.sql) |
| `strat_features_levels_5m` | 617,241 | 1134 MB | **runtime-created** (not in schema.sql) |
| `strat_features_levels_60m` | 55,619 | 86 MB | **runtime-created** (not in schema.sql) |
| `strat_levels` | 13,889 | 3184 kB | `gcp/schema.sql` |
| `ticker_calibration` | 1 | 48 kB | `gcp/schema.sql` |
| `ticker_info` | 0 | 24 kB | `gcp/schema.sql` |
| `top_movers_daily` | 5,760 | 1128 kB | `gcp/schema.sql` |
| `top_movers_intraday` | 6,380 | 1152 kB | `gcp/schema.sql` |
| `trades` | 2,968 | 1360 kB | `gcp/schema.sql` |
| `user_preferences` | 1 | 32 kB | `gcp/schema.sql` |
| `user_profile` | 0 | 16 kB | `gcp/schema.sql` |
| `user_roles` | 2 | 48 kB | `gcp/schema.sql` |
| `user_style_results` | 0 | 24 kB | `gcp/schema.sql` |
| `v_etf_options_node` | — | 0 bytes | `gcp/schema.sql` (view) |
| `waitlist_signups` | 1 | 48 kB | `gcp/schema.sql` |
| `walk_forward_results` | 0 | 264 kB | `gcp/schema.sql` |
| `watchlists` | 0 | 64 kB | `gcp/schema.sql` |

Declared in `gcp/schema.sql` but absent live: `bar_recompute_ledger`, `intraday_bar_flag_coverage`, `intraday_bar_flags`, `level_param_policy`, `options_partition_revisions`, `options_recovery_manifest`, `replay`, `schema_apply_history`, `ticker_level_params`, `user_watchlists`, `watched_tickers`, `watchlist_history`, `watchlist_history_origin`
<!-- inventory:dbtables:end -->

---

## 2. Write graph

A "write" is `upsert_dataframe` / `bulk_copy_upsert` / `bulk_insert_dataframe`, `INSERT INTO`, `UPDATE`, `DELETE FROM`, `to_sql`, `TRUNCATE`, `REFRESH MATERIALIZED VIEW` or `ON CONFLICT` within three lines of the table name, including through a module constant (`TABLE = "…"`). Writers under `scripts/` are one-shot or operator-run unless a Cloud Run Job's entrypoint names them (see §6).

<!-- inventory:writes:start -->
### `admin_refresh_leases`
- [`platform/api/routers/admin.py`](../../../platform/api/routers/admin.py) — line [1454](../../../platform/api/routers/admin.py#L1454), [1457](../../../platform/api/routers/admin.py#L1457), [1480](../../../platform/api/routers/admin.py#L1480)

### `archive_yahoo_earnings_options_snapshots`
- _no writer found in gcp/, lib/, scripts/, platform/api_

### `archive_yahoo_etf_options_snapshots`
- _no writer found in gcp/, lib/, scripts/, platform/api_

### `archive_yahoo_market_data_daily`
- _no writer found in gcp/, lib/, scripts/, platform/api_

### `archive_yahoo_market_data_intraday`
- _no writer found in gcp/, lib/, scripts/, platform/api_

### `backtest_reports`
- [`scripts/generate_backtest_report.py`](../../../scripts/generate_backtest_report.py) — line [387](../../../scripts/generate_backtest_report.py#L387)

### `backtest_sweeps`
- [`scripts/run_timeframe_sweep.py`](../../../scripts/run_timeframe_sweep.py) — line [65](../../../scripts/run_timeframe_sweep.py#L65)

### `backtest_trades`
- [`scripts/run_backtest.py`](../../../scripts/run_backtest.py) — line [78](../../../scripts/run_backtest.py#L78)

### `backtest_walk_forward_folds`
- [`scripts/run_walk_forward.py`](../../../scripts/run_walk_forward.py) — line [144](../../../scripts/run_walk_forward.py#L144)

### `bar_recompute_ledger`
- [`gcp/bar_recompute.py`](../../../gcp/bar_recompute.py) — line [720](../../../gcp/bar_recompute.py#L720)

### `daily_rates`
- [`gcp/fetchers/fetch_fred_rates.py`](../../../gcp/fetchers/fetch_fred_rates.py) — line [121](../../../gcp/fetchers/fetch_fred_rates.py#L121)

### `earnings_calendar`
- [`scripts/fetch_earnings_calendar.py`](../../../scripts/fetch_earnings_calendar.py) — line [964](../../../scripts/fetch_earnings_calendar.py#L964)

### `earnings_calibration`
- [`scripts/calibrate_earnings.py`](../../../scripts/calibrate_earnings.py) — line [156](../../../scripts/calibrate_earnings.py#L156)

### `earnings_event_outcomes`
- [`gcp/refresh_earnings_views.py`](../../../gcp/refresh_earnings_views.py) — line [115](../../../gcp/refresh_earnings_views.py#L115), [118](../../../gcp/refresh_earnings_views.py#L118)

### `earnings_history`
- [`gcp/fetchers/fetch_earnings_history.py`](../../../gcp/fetchers/fetch_earnings_history.py) — line [538](../../../gcp/fetchers/fetch_earnings_history.py#L538)

### `earnings_options_snapshots`
- [`gcp/fetchers/fetch_av_earnings_options_backfill.py`](../../../gcp/fetchers/fetch_av_earnings_options_backfill.py) — line [350](../../../gcp/fetchers/fetch_av_earnings_options_backfill.py#L350)
- [`gcp/migrate_to_gcp.py`](../../../gcp/migrate_to_gcp.py) — line [456](../../../gcp/migrate_to_gcp.py#L456)

### `earnings_options_strategy_insights`
- [`scripts/backtest_playability.py`](../../../scripts/backtest_playability.py) — line [998](../../../scripts/backtest_playability.py#L998)

### `earnings_options_strategy_winners`
- [`scripts/backtest_playability.py`](../../../scripts/backtest_playability.py) — line [1006](../../../scripts/backtest_playability.py#L1006)

### `earnings_reactions`
- [`gcp/fetchers/compute_earnings_reactions.py`](../../../gcp/fetchers/compute_earnings_reactions.py) — line [1101](../../../gcp/fetchers/compute_earnings_reactions.py#L1101), [1102](../../../gcp/fetchers/compute_earnings_reactions.py#L1102), [1359](../../../gcp/fetchers/compute_earnings_reactions.py#L1359)

### `earnings_ticker_lean`
- [`gcp/refresh_earnings_views.py`](../../../gcp/refresh_earnings_views.py) — line [115](../../../gcp/refresh_earnings_views.py#L115), [118](../../../gcp/refresh_earnings_views.py#L118)

### `earnings_upcoming_with_history`
- [`gcp/refresh_earnings_views.py`](../../../gcp/refresh_earnings_views.py) — line [351](../../../gcp/refresh_earnings_views.py#L351), [353](../../../gcp/refresh_earnings_views.py#L353)

### `economic_events`
- [`gcp/fetchers/fetch_economic_events.py`](../../../gcp/fetchers/fetch_economic_events.py) — line [401](../../../gcp/fetchers/fetch_economic_events.py#L401)

### `etf_options_daily_greeks`
- [`gcp/build_options_daily_greeks.py`](../../../gcp/build_options_daily_greeks.py) — line [64](../../../gcp/build_options_daily_greeks.py#L64)
- [`gcp/options_chain_recovery.py`](../../../gcp/options_chain_recovery.py) — line [642](../../../gcp/options_chain_recovery.py#L642)

### `etf_options_snapshots`
- [`gcp/fetchers/_av_realtime_collector.py`](../../../gcp/fetchers/_av_realtime_collector.py) — line [539](../../../gcp/fetchers/_av_realtime_collector.py#L539)
- [`gcp/fetchers/fetch_av_historical_options.py`](../../../gcp/fetchers/fetch_av_historical_options.py) — line [282](../../../gcp/fetchers/fetch_av_historical_options.py#L282)
- [`gcp/fetchers/fetch_av_realtime_options.py`](../../../gcp/fetchers/fetch_av_realtime_options.py) — line [256](../../../gcp/fetchers/fetch_av_realtime_options.py#L256)
- [`gcp/migrate_to_gcp.py`](../../../gcp/migrate_to_gcp.py) — line [301](../../../gcp/migrate_to_gcp.py#L301), [360](../../../gcp/migrate_to_gcp.py#L360), [372](../../../gcp/migrate_to_gcp.py#L372), [413](../../../gcp/migrate_to_gcp.py#L413)
- [`gcp/options_chain_recovery.py`](../../../gcp/options_chain_recovery.py) — line [828](../../../gcp/options_chain_recovery.py#L828), [642](../../../gcp/options_chain_recovery.py#L642), [710](../../../gcp/options_chain_recovery.py#L710), [714](../../../gcp/options_chain_recovery.py#L714)
- [`gcp/options_retention_job.py`](../../../gcp/options_retention_job.py) — line [79](../../../gcp/options_retention_job.py#L79)
- [`platform/api/routers/grid.py`](../../../platform/api/routers/grid.py) — line [621](../../../platform/api/routers/grid.py#L621)
- [`scripts/maintenance/compute_spx_greeks.py`](../../../scripts/maintenance/compute_spx_greeks.py) — line [149](../../../scripts/maintenance/compute_spx_greeks.py#L149)

### `exit_config_overrides`
- [`scripts/run_param_sweep.py`](../../../scripts/run_param_sweep.py) — line [135](../../../scripts/run_param_sweep.py#L135)

### `historical_signals`
- [`gcp/historical_signals.py`](../../../gcp/historical_signals.py) — line [127](../../../gcp/historical_signals.py#L127), [130](../../../gcp/historical_signals.py#L130), [241](../../../gcp/historical_signals.py#L241)
- [`scripts/backfill_timeframe_tags.py`](../../../scripts/backfill_timeframe_tags.py) — line [194](../../../scripts/backfill_timeframe_tags.py#L194)

### `indicator_correlation`
- [`gcp/indicator_correlation_job.py`](../../../gcp/indicator_correlation_job.py) — line [734](../../../gcp/indicator_correlation_job.py#L734)

### `insider_transactions`
- [`gcp/fetchers/fetch_insider_transactions.py`](../../../gcp/fetchers/fetch_insider_transactions.py) — line [231](../../../gcp/fetchers/fetch_insider_transactions.py#L231)

### `insight_reports`
- [`gcp/insight_pipeline_job.py`](../../../gcp/insight_pipeline_job.py) — line [497](../../../gcp/insight_pipeline_job.py#L497), [534](../../../gcp/insight_pipeline_job.py#L534)
- [`platform/api/routers/insights.py`](../../../platform/api/routers/insights.py) — line [436](../../../platform/api/routers/insights.py#L436)
- [`scripts/generate_historical_report.py`](../../../scripts/generate_historical_report.py) — line [72](../../../scripts/generate_historical_report.py#L72)

### `insight_reports_history`
- [`gcp/insight_pipeline_job.py`](../../../gcp/insight_pipeline_job.py) — line [402](../../../gcp/insight_pipeline_job.py#L402)
- [`scripts/backfill_history_tables.py`](../../../scripts/backfill_history_tables.py) — line [169](../../../scripts/backfill_history_tables.py#L169)

### `insight_runs`
- [`gcp/auto_refresh_top_n.py`](../../../gcp/auto_refresh_top_n.py) — line [123](../../../gcp/auto_refresh_top_n.py#L123), [150](../../../gcp/auto_refresh_top_n.py#L150)
- [`gcp/discord_interactions/main.py`](../../../gcp/discord_interactions/main.py) — line [389](../../../gcp/discord_interactions/main.py#L389)
- [`gcp/insight_pipeline_job.py`](../../../gcp/insight_pipeline_job.py) — line [208](../../../gcp/insight_pipeline_job.py#L208), [295](../../../gcp/insight_pipeline_job.py#L295), [305](../../../gcp/insight_pipeline_job.py#L305), [314](../../../gcp/insight_pipeline_job.py#L314)
- [`platform/api/routers/insights.py`](../../../platform/api/routers/insights.py) — line [339](../../../platform/api/routers/insights.py#L339), [392](../../../platform/api/routers/insights.py#L392), [398](../../../platform/api/routers/insights.py#L398), [407](../../../platform/api/routers/insights.py#L407)

### `intraday_bar_flag_coverage`
- [`gcp/fetchers/intraday_bar_flags.py`](../../../gcp/fetchers/intraday_bar_flags.py) — line [126](../../../gcp/fetchers/intraday_bar_flags.py#L126)

### `intraday_bar_flags`
- [`gcp/fetchers/intraday_bar_flags.py`](../../../gcp/fetchers/intraday_bar_flags.py) — line [95](../../../gcp/fetchers/intraday_bar_flags.py#L95), [103](../../../gcp/fetchers/intraday_bar_flags.py#L103)

### `intraday_flow_15m`
- [`gcp/build_intraday_flow.py`](../../../gcp/build_intraday_flow.py) — line [73](../../../gcp/build_intraday_flow.py#L73)

### `intraday_gex_15m`
- [`gcp/build_intraday_gex.py`](../../../gcp/build_intraday_gex.py) — line [187](../../../gcp/build_intraday_gex.py#L187)

### `job_runs`
- [`gcp/database.py`](../../../gcp/database.py) — line [1362](../../../gcp/database.py#L1362)

### `journal_entries`
- [`platform/api/routers/journal.py`](../../../platform/api/routers/journal.py) — line [685](../../../platform/api/routers/journal.py#L685), [1205](../../../platform/api/routers/journal.py#L1205), [1260](../../../platform/api/routers/journal.py#L1260)
- [`scripts/backfill_journal_embeddings.py`](../../../scripts/backfill_journal_embeddings.py) — line [79](../../../scripts/backfill_journal_embeddings.py#L79)

### `level_param_policy`
- _no writer found in gcp/, lib/, scripts/, platform/api_

### `market_data_daily`
- [`gcp/backfill_ticker.py`](../../../gcp/backfill_ticker.py) — line [387](../../../gcp/backfill_ticker.py#L387), [556](../../../gcp/backfill_ticker.py#L556), [634](../../../gcp/backfill_ticker.py#L634)
- [`gcp/fetchers/backfill_daily_indicators.py`](../../../gcp/fetchers/backfill_daily_indicators.py) — line [416](../../../gcp/fetchers/backfill_daily_indicators.py#L416)
- [`gcp/fetchers/fetch_market_data.py`](../../../gcp/fetchers/fetch_market_data.py) — line [648](../../../gcp/fetchers/fetch_market_data.py#L648), [723](../../../gcp/fetchers/fetch_market_data.py#L723), [771](../../../gcp/fetchers/fetch_market_data.py#L771), [1181](../../../gcp/fetchers/fetch_market_data.py#L1181)
- [`gcp/fetchers/fetch_premarket_refresh.py`](../../../gcp/fetchers/fetch_premarket_refresh.py) — line [408](../../../gcp/fetchers/fetch_premarket_refresh.py#L408)
- [`gcp/migrate_to_gcp.py`](../../../gcp/migrate_to_gcp.py) — line [170](../../../gcp/migrate_to_gcp.py#L170), [588](../../../gcp/migrate_to_gcp.py#L588)
- [`gcp/premarket_brief.py`](../../../gcp/premarket_brief.py) — line [331](../../../gcp/premarket_brief.py#L331)
- [`scripts/backfill_watchlist_data.py`](../../../scripts/backfill_watchlist_data.py) — line [235](../../../scripts/backfill_watchlist_data.py#L235)

### `market_data_intraday`
- [`gcp/fetchers/fetch_alphavantage_intraday.py`](../../../gcp/fetchers/fetch_alphavantage_intraday.py) — line [340](../../../gcp/fetchers/fetch_alphavantage_intraday.py#L340)
- [`gcp/fetchers/fetch_market_data.py`](../../../gcp/fetchers/fetch_market_data.py) — line [675](../../../gcp/fetchers/fetch_market_data.py#L675)

### `market_data_intraday_iwm`
- _no writer found in gcp/, lib/, scripts/, platform/api_

### `market_data_intraday_other`
- _no writer found in gcp/, lib/, scripts/, platform/api_

### `market_data_intraday_qqq`
- _no writer found in gcp/, lib/, scripts/, platform/api_

### `market_data_intraday_spx`
- _no writer found in gcp/, lib/, scripts/, platform/api_

### `market_data_intraday_spy`
- _no writer found in gcp/, lib/, scripts/, platform/api_

### `model_routing`
- [`lib/agents/model_routing.py`](../../../lib/agents/model_routing.py) — line [204](../../../lib/agents/model_routing.py#L204)

### `news_sentiment`
- [`gcp/backfill_ticker.py`](../../../gcp/backfill_ticker.py) — line [651](../../../gcp/backfill_ticker.py#L651)
- [`gcp/fetchers/fetch_news_sentiment.py`](../../../gcp/fetchers/fetch_news_sentiment.py) — line [376](../../../gcp/fetchers/fetch_news_sentiment.py#L376)
- [`gcp/fetchers/fetch_rss_news.py`](../../../gcp/fetchers/fetch_rss_news.py) — line [710](../../../gcp/fetchers/fetch_rss_news.py#L710)
- [`scripts/backfill_news_sentiment.py`](../../../scripts/backfill_news_sentiment.py) — line [101](../../../scripts/backfill_news_sentiment.py#L101)

### `options_daily_features`
- [`gcp/options_chain_recovery.py`](../../../gcp/options_chain_recovery.py) — line [642](../../../gcp/options_chain_recovery.py#L642)
- [`lib/features/experimental/options_derived.py`](../../../lib/features/experimental/options_derived.py) — line [396](../../../lib/features/experimental/options_derived.py#L396)

### `options_partition_revisions`
- [`gcp/options_chain_recovery.py`](../../../gcp/options_chain_recovery.py) — line [1484](../../../gcp/options_chain_recovery.py#L1484)

### `options_recovery_manifest`
- _no writer found in gcp/, lib/, scripts/, platform/api_

### `playbook_cards`
- [`scripts/analysis/phase6_playbook.py`](../../../scripts/analysis/phase6_playbook.py) — line [990](../../../scripts/analysis/phase6_playbook.py#L990)

### `playbook_cards_staging`
- [`platform/api/routers/backtest.py`](../../../platform/api/routers/backtest.py) — line [900](../../../platform/api/routers/backtest.py#L900)

### `premarket_analysis`
- [`gcp/premarket_brief.py`](../../../gcp/premarket_brief.py) — line [4287](../../../gcp/premarket_brief.py#L4287), [4335](../../../gcp/premarket_brief.py#L4335), [4352](../../../gcp/premarket_brief.py#L4352)
- [`gcp/premarket_playbook_resolver.py`](../../../gcp/premarket_playbook_resolver.py) — line [969](../../../gcp/premarket_playbook_resolver.py#L969)
- [`gcp/signal_monitor.py`](../../../gcp/signal_monitor.py) — line [737](../../../gcp/signal_monitor.py#L737)

### `premarket_analysis_history`
- [`gcp/premarket_brief.py`](../../../gcp/premarket_brief.py) — line [4237](../../../gcp/premarket_brief.py#L4237)
- [`scripts/backfill_history_tables.py`](../../../scripts/backfill_history_tables.py) — line [123](../../../scripts/backfill_history_tables.py#L123)

### `ranker_runs`
- [`lib/agents/ranker/rank.py`](../../../lib/agents/ranker/rank.py) — line [158](../../../lib/agents/ranker/rank.py#L158)

### `realtime_gex_15m`
- [`gcp/build_realtime_gex.py`](../../../gcp/build_realtime_gex.py) — line [137](../../../gcp/build_realtime_gex.py#L137)

### `regime_combo_results`
- [`gcp/regime_combo_job.py`](../../../gcp/regime_combo_job.py) — line [190](../../../gcp/regime_combo_job.py#L190)

### `replay`
- [`gcp/backfill_ticker.py`](../../../gcp/backfill_ticker.py) — line [299](../../../gcp/backfill_ticker.py#L299)
- [`gcp/insight_pipeline_job.py`](../../../gcp/insight_pipeline_job.py) — line [217](../../../gcp/insight_pipeline_job.py#L217), [220](../../../gcp/insight_pipeline_job.py#L220), [266](../../../gcp/insight_pipeline_job.py#L266), [268](../../../gcp/insight_pipeline_job.py#L268), [276](../../../gcp/insight_pipeline_job.py#L276), [285](../../../gcp/insight_pipeline_job.py#L285), [378](../../../gcp/insight_pipeline_job.py#L378), [466](../../../gcp/insight_pipeline_job.py#L466)
- [`gcp/replay_compare.py`](../../../gcp/replay_compare.py) — line [518](../../../gcp/replay_compare.py#L518)
- [`gcp/replay_full_pull.py`](../../../gcp/replay_full_pull.py) — line [59](../../../gcp/replay_full_pull.py#L59), [67](../../../gcp/replay_full_pull.py#L67), [75](../../../gcp/replay_full_pull.py#L75), [102](../../../gcp/replay_full_pull.py#L102), [106](../../../gcp/replay_full_pull.py#L106), [113](../../../gcp/replay_full_pull.py#L113), [124](../../../gcp/replay_full_pull.py#L124), [625](../../../gcp/replay_full_pull.py#L625) (+14 more)
- [`lib/strat_levels.py`](../../../lib/strat_levels.py) — line [3678](../../../lib/strat_levels.py#L3678)

### `schema_apply_history`
- [`gcp/apply_schema.py`](../../../gcp/apply_schema.py) — line [267](../../../gcp/apply_schema.py#L267), [485](../../../gcp/apply_schema.py#L485)

### `sec_filings`
- [`gcp/fetchers/fetch_sec_filings.py`](../../../gcp/fetchers/fetch_sec_filings.py) — line [583](../../../gcp/fetchers/fetch_sec_filings.py#L583)

### `signal_alerts`
- [`gcp/signal_monitor.py`](../../../gcp/signal_monitor.py) — line [1995](../../../gcp/signal_monitor.py#L1995), [2658](../../../gcp/signal_monitor.py#L2658)
- [`gcp/signal_monitor_eod_resolver.py`](../../../gcp/signal_monitor_eod_resolver.py) — line [470](../../../gcp/signal_monitor_eod_resolver.py#L470)
- [`scripts/replay_signal_monitor.py`](../../../scripts/replay_signal_monitor.py) — line [694](../../../scripts/replay_signal_monitor.py#L694)

### `signal_metrics`
- [`scripts/signal_quality_report.py`](../../../scripts/signal_quality_report.py) — line [576](../../../scripts/signal_quality_report.py#L576)

### `strat_combo_results`
- _no writer found in gcp/, lib/, scripts/, platform/api_

### `strat_levels`
- [`lib/strat_levels.py`](../../../lib/strat_levels.py) — line [3665](../../../lib/strat_levels.py#L3665)

### `ticker_calibration`
- [`scripts/calibrate_thresholds.py`](../../../scripts/calibrate_thresholds.py) — line [497](../../../scripts/calibrate_thresholds.py#L497)

### `ticker_info`
- [`gcp/fetchers/fetch_watched_tickers.py`](../../../gcp/fetchers/fetch_watched_tickers.py) — line [456](../../../gcp/fetchers/fetch_watched_tickers.py#L456)
- [`lib/ticker_info.py`](../../../lib/ticker_info.py) — line [66](../../../lib/ticker_info.py#L66), [629](../../../lib/ticker_info.py#L629)

### `ticker_level_params`
- [`gcp/calibrate_level_params.py`](../../../gcp/calibrate_level_params.py) — line [114](../../../gcp/calibrate_level_params.py#L114)

### `top_movers_daily`
- [`gcp/fetchers/fetch_top_movers.py`](../../../gcp/fetchers/fetch_top_movers.py) — line [292](../../../gcp/fetchers/fetch_top_movers.py#L292)

### `top_movers_intraday`
- [`gcp/fetchers/fetch_top_movers.py`](../../../gcp/fetchers/fetch_top_movers.py) — line [262](../../../gcp/fetchers/fetch_top_movers.py#L262)

### `trades`
- [`gcp/migrate_to_gcp.py`](../../../gcp/migrate_to_gcp.py) — line [668](../../../gcp/migrate_to_gcp.py#L668)
- [`gcp/signal_monitor.py`](../../../gcp/signal_monitor.py) — line [2673](../../../gcp/signal_monitor.py#L2673)
- [`gcp/signal_monitor_eod_resolver.py`](../../../gcp/signal_monitor_eod_resolver.py) — line [484](../../../gcp/signal_monitor_eod_resolver.py#L484)
- [`gcp/trade_logger.py`](../../../gcp/trade_logger.py) — line [98](../../../gcp/trade_logger.py#L98), [101](../../../gcp/trade_logger.py#L101)

### `user_preferences`
- [`platform/api/routers/preferences.py`](../../../platform/api/routers/preferences.py) — line [175](../../../platform/api/routers/preferences.py#L175)

### `user_profile`
- [`platform/api/routers/profile.py`](../../../platform/api/routers/profile.py) — line [187](../../../platform/api/routers/profile.py#L187)

### `user_roles`
- [`platform/api/routers/admin.py`](../../../platform/api/routers/admin.py) — line [1111](../../../platform/api/routers/admin.py#L1111), [1124](../../../platform/api/routers/admin.py#L1124)

### `user_style_results`
- [`platform/api/routers/backtest.py`](../../../platform/api/routers/backtest.py) — line [870](../../../platform/api/routers/backtest.py#L870)

### `user_watchlists`
- [`platform/api/routers/me_watchlist.py`](../../../platform/api/routers/me_watchlist.py) — line [45](../../../platform/api/routers/me_watchlist.py#L45), [46](../../../platform/api/routers/me_watchlist.py#L46)

### `v_etf_options_node`
- _no writer found in gcp/, lib/, scripts/, platform/api_

### `waitlist_signups`
- [`platform/api/routers/waitlist.py`](../../../platform/api/routers/waitlist.py) — line [111](../../../platform/api/routers/waitlist.py#L111)

### `walk_forward_results`
- [`scripts/run_param_sweep.py`](../../../scripts/run_param_sweep.py) — line [109](../../../scripts/run_param_sweep.py#L109)

### `watched_tickers`
- [`platform/api/routers/me_watchlist.py`](../../../platform/api/routers/me_watchlist.py) — line [44](../../../platform/api/routers/me_watchlist.py#L44)

### `watchlist_history`
- _no writer found in gcp/, lib/, scripts/, platform/api_

### `watchlist_history_origin`
- _no writer found in gcp/, lib/, scripts/, platform/api_

### `watchlists`
- [`gcp/backfill_ticker.py`](../../../gcp/backfill_ticker.py) — line [298](../../../gcp/backfill_ticker.py#L298), [302](../../../gcp/backfill_ticker.py#L302)
- [`gcp/discord_interactions/main.py`](../../../gcp/discord_interactions/main.py) — line [657](../../../gcp/discord_interactions/main.py#L657), [693](../../../gcp/discord_interactions/main.py#L693)
- [`gcp/fetchers/_watchlist.py`](../../../gcp/fetchers/_watchlist.py) — line [539](../../../gcp/fetchers/_watchlist.py#L539), [543](../../../gcp/fetchers/_watchlist.py#L543), [544](../../../gcp/fetchers/_watchlist.py#L544), [576](../../../gcp/fetchers/_watchlist.py#L576)
<!-- inventory:writes:end -->

---

## 3. Read graph

A "read" is `SELECT`, `FROM`, `JOIN`, `query_to_dataframe`, `read_sql` or `row_exists` within three lines of the table name. Tests are excluded.

<!-- inventory:reads:start -->
### `admin_refresh_leases`
- _no readr found in gcp/, lib/, scripts/, platform/api_

### `archive_yahoo_earnings_options_snapshots`
- _no readr found in gcp/, lib/, scripts/, platform/api_

### `archive_yahoo_etf_options_snapshots`
- _no readr found in gcp/, lib/, scripts/, platform/api_

### `archive_yahoo_market_data_daily`
- _no readr found in gcp/, lib/, scripts/, platform/api_

### `archive_yahoo_market_data_intraday`
- _no readr found in gcp/, lib/, scripts/, platform/api_

### `backtest_reports`
- _no readr found in gcp/, lib/, scripts/, platform/api_

### `backtest_sweeps`
- [`scripts/generate_backtest_report.py`](../../../scripts/generate_backtest_report.py) — line [175](../../../scripts/generate_backtest_report.py#L175), [181](../../../scripts/generate_backtest_report.py#L181), [184](../../../scripts/generate_backtest_report.py#L184)

### `backtest_trades`
- [`scripts/generate_backtest_report.py`](../../../scripts/generate_backtest_report.py) — line [141](../../../scripts/generate_backtest_report.py#L141), [150](../../../scripts/generate_backtest_report.py#L150), [153](../../../scripts/generate_backtest_report.py#L153)

### `backtest_walk_forward_folds`
- [`scripts/calibrate_iwm_strat.py`](../../../scripts/calibrate_iwm_strat.py) — line [199](../../../scripts/calibrate_iwm_strat.py#L199)
- [`scripts/generate_backtest_report.py`](../../../scripts/generate_backtest_report.py) — line [214](../../../scripts/generate_backtest_report.py#L214), [221](../../../scripts/generate_backtest_report.py#L221), [224](../../../scripts/generate_backtest_report.py#L224)

### `bar_recompute_ledger`
- [`gcp/bar_recompute.py`](../../../gcp/bar_recompute.py) — line [514](../../../gcp/bar_recompute.py#L514), [524](../../../gcp/bar_recompute.py#L524)

### `daily_rates`
- [`lib/options_exec_backtest/runner.py`](../../../lib/options_exec_backtest/runner.py) — line [207](../../../lib/options_exec_backtest/runner.py#L207)
- [`lib/options_greeks.py`](../../../lib/options_greeks.py) — line [196](../../../lib/options_greeks.py#L196), [202](../../../lib/options_greeks.py#L202)
- [`scripts/audit_data_freshness.py`](../../../scripts/audit_data_freshness.py) — line [666](../../../scripts/audit_data_freshness.py#L666), [667](../../../scripts/audit_data_freshness.py#L667), [826](../../../scripts/audit_data_freshness.py#L826)

### `earnings_calendar`
- [`gcp/earnings_long_watchlist.py`](../../../gcp/earnings_long_watchlist.py) — line [152](../../../gcp/earnings_long_watchlist.py#L152)
- [`gcp/earnings_reactions_brief.py`](../../../gcp/earnings_reactions_brief.py) — line [293](../../../gcp/earnings_reactions_brief.py#L293)
- [`gcp/fetchers/compute_earnings_reactions.py`](../../../gcp/fetchers/compute_earnings_reactions.py) — line [589](../../../gcp/fetchers/compute_earnings_reactions.py#L589), [1157](../../../gcp/fetchers/compute_earnings_reactions.py#L1157)
- [`gcp/fetchers/fetch_earnings_history.py`](../../../gcp/fetchers/fetch_earnings_history.py) — line [254](../../../gcp/fetchers/fetch_earnings_history.py#L254), [298](../../../gcp/fetchers/fetch_earnings_history.py#L298)
- [`gcp/fetchers/fetch_insider_transactions.py`](../../../gcp/fetchers/fetch_insider_transactions.py) — line [131](../../../gcp/fetchers/fetch_insider_transactions.py#L131)
- [`gcp/fetchers/fetch_market_data.py`](../../../gcp/fetchers/fetch_market_data.py) — line [840](../../../gcp/fetchers/fetch_market_data.py#L840), [949](../../../gcp/fetchers/fetch_market_data.py#L949)
- [`gcp/fetchers/fetch_news_sentiment.py`](../../../gcp/fetchers/fetch_news_sentiment.py) — line [164](../../../gcp/fetchers/fetch_news_sentiment.py#L164)
- [`gcp/fetchers/fetch_premarket_refresh.py`](../../../gcp/fetchers/fetch_premarket_refresh.py) — line [91](../../../gcp/fetchers/fetch_premarket_refresh.py#L91), [116](../../../gcp/fetchers/fetch_premarket_refresh.py#L116)
- [`gcp/fetchers/fetch_sec_filings.py`](../../../gcp/fetchers/fetch_sec_filings.py) — line [430](../../../gcp/fetchers/fetch_sec_filings.py#L430)
- [`gcp/premarket_brief.py`](../../../gcp/premarket_brief.py) — line [434](../../../gcp/premarket_brief.py#L434), [788](../../../gcp/premarket_brief.py#L788)
- [`gcp/refresh_earnings_views.py`](../../../gcp/refresh_earnings_views.py) — line [165](../../../gcp/refresh_earnings_views.py#L165)
- [`lib/agents/ranker/candidates.py`](../../../lib/agents/ranker/candidates.py) — line [91](../../../lib/agents/ranker/candidates.py#L91)
- [`lib/agents/summarizers.py`](../../../lib/agents/summarizers.py) — line [1759](../../../lib/agents/summarizers.py#L1759)
- [`lib/strategies/catalyst_proximity.py`](../../../lib/strategies/catalyst_proximity.py) — line [235](../../../lib/strategies/catalyst_proximity.py#L235)
- [`platform/api/routers/catalysts.py`](../../../platform/api/routers/catalysts.py) — line [509](../../../platform/api/routers/catalysts.py#L509), [797](../../../platform/api/routers/catalysts.py#L797)
- [`platform/api/routers/earnings.py`](../../../platform/api/routers/earnings.py) — line [131](../../../platform/api/routers/earnings.py#L131)
- [`scripts/audit_data_freshness.py`](../../../scripts/audit_data_freshness.py) — line [666](../../../scripts/audit_data_freshness.py#L666), [667](../../../scripts/audit_data_freshness.py#L667), [826](../../../scripts/audit_data_freshness.py#L826)
- [`scripts/fetch_earnings_calendar.py`](../../../scripts/fetch_earnings_calendar.py) — line [360](../../../scripts/fetch_earnings_calendar.py#L360)

### `earnings_calibration`
- [`lib/earnings_reactions.py`](../../../lib/earnings_reactions.py) — line [110](../../../lib/earnings_reactions.py#L110), [449](../../../lib/earnings_reactions.py#L449)
- [`platform/api/routers/earnings.py`](../../../platform/api/routers/earnings.py) — line [327](../../../platform/api/routers/earnings.py#L327)

### `earnings_event_outcomes`
- [`gcp/refresh_earnings_views.py`](../../../gcp/refresh_earnings_views.py) — line [206](../../../gcp/refresh_earnings_views.py#L206)
- [`platform/api/routers/earnings.py`](../../../platform/api/routers/earnings.py) — line [171](../../../platform/api/routers/earnings.py#L171), [196](../../../platform/api/routers/earnings.py#L196)

### `earnings_history`
- [`gcp/fetchers/compute_earnings_reactions.py`](../../../gcp/fetchers/compute_earnings_reactions.py) — line [568](../../../gcp/fetchers/compute_earnings_reactions.py#L568), [1132](../../../gcp/fetchers/compute_earnings_reactions.py#L1132)
- [`gcp/fetchers/fetch_earnings_history.py`](../../../gcp/fetchers/fetch_earnings_history.py) — line [333](../../../gcp/fetchers/fetch_earnings_history.py#L333), [374](../../../gcp/fetchers/fetch_earnings_history.py#L374)
- [`gcp/fetchers/fetch_market_data.py`](../../../gcp/fetchers/fetch_market_data.py) — line [928](../../../gcp/fetchers/fetch_market_data.py#L928), [958](../../../gcp/fetchers/fetch_market_data.py#L958)
- [`lib/agents/ranker/signals.py`](../../../lib/agents/ranker/signals.py) — line [356](../../../lib/agents/ranker/signals.py#L356)
- [`platform/api/routers/catalysts.py`](../../../platform/api/routers/catalysts.py) — line [812](../../../platform/api/routers/catalysts.py#L812)
- [`scripts/backfill_watchlist_data.py`](../../../scripts/backfill_watchlist_data.py) — line [141](../../../scripts/backfill_watchlist_data.py#L141)

### `earnings_options_snapshots`
- [`gcp/fetchers/fetch_av_earnings_options_backfill.py`](../../../gcp/fetchers/fetch_av_earnings_options_backfill.py) — line [190](../../../gcp/fetchers/fetch_av_earnings_options_backfill.py#L190)
- [`lib/data_loader.py`](../../../lib/data_loader.py) — line [811](../../../lib/data_loader.py#L811), [812](../../../lib/data_loader.py#L812)
- [`scripts/backtest_playability.py`](../../../scripts/backtest_playability.py) — line [552](../../../scripts/backtest_playability.py#L552)

### `earnings_options_strategy_insights`
- [`platform/api/routers/earnings.py`](../../../platform/api/routers/earnings.py) — line [281](../../../platform/api/routers/earnings.py#L281), [288](../../../platform/api/routers/earnings.py#L288)

### `earnings_options_strategy_winners`
- [`gcp/earnings_long_watchlist.py`](../../../gcp/earnings_long_watchlist.py) — line [102](../../../gcp/earnings_long_watchlist.py#L102), [133](../../../gcp/earnings_long_watchlist.py#L133), [139](../../../gcp/earnings_long_watchlist.py#L139)
- [`platform/api/routers/earnings.py`](../../../platform/api/routers/earnings.py) — line [306](../../../platform/api/routers/earnings.py#L306), [313](../../../platform/api/routers/earnings.py#L313)

### `earnings_reactions`
- [`gcp/earnings_reactions_brief.py`](../../../gcp/earnings_reactions_brief.py) — line [332](../../../gcp/earnings_reactions_brief.py#L332), [395](../../../gcp/earnings_reactions_brief.py#L395)
- [`gcp/fetchers/compute_earnings_reactions.py`](../../../gcp/fetchers/compute_earnings_reactions.py) — line [1196](../../../gcp/fetchers/compute_earnings_reactions.py#L1196)
- [`gcp/fetchers/fetch_av_earnings_options_backfill.py`](../../../gcp/fetchers/fetch_av_earnings_options_backfill.py) — line [233](../../../gcp/fetchers/fetch_av_earnings_options_backfill.py#L233)
- [`lib/earnings_reactions.py`](../../../lib/earnings_reactions.py) — line [555](../../../lib/earnings_reactions.py#L555), [719](../../../lib/earnings_reactions.py#L719)
- [`scripts/backtest_playability.py`](../../../scripts/backtest_playability.py) — line [78](../../../scripts/backtest_playability.py#L78)

### `earnings_ticker_lean`
- [`gcp/refresh_earnings_views.py`](../../../gcp/refresh_earnings_views.py) — line [185](../../../gcp/refresh_earnings_views.py#L185)
- [`platform/api/routers/earnings.py`](../../../platform/api/routers/earnings.py) — line [237](../../../platform/api/routers/earnings.py#L237), [256](../../../platform/api/routers/earnings.py#L256)

### `earnings_upcoming_with_history`
- [`platform/api/routers/earnings.py`](../../../platform/api/routers/earnings.py) — line [125](../../../platform/api/routers/earnings.py#L125), [127](../../../platform/api/routers/earnings.py#L127)

### `economic_events`
- [`gcp/premarket_brief.py`](../../../gcp/premarket_brief.py) — line [866](../../../gcp/premarket_brief.py#L866)
- [`gcp/research/magnitude_engine/mag_dataset.py`](../../../gcp/research/magnitude_engine/mag_dataset.py) — line [133](../../../gcp/research/magnitude_engine/mag_dataset.py#L133)
- [`lib/agents/ranker/candidates.py`](../../../lib/agents/ranker/candidates.py) — line [198](../../../lib/agents/ranker/candidates.py#L198)
- [`lib/agents/summarizers.py`](../../../lib/agents/summarizers.py) — line [1750](../../../lib/agents/summarizers.py#L1750)
- [`lib/strategies/catalyst_proximity.py`](../../../lib/strategies/catalyst_proximity.py) — line [195](../../../lib/strategies/catalyst_proximity.py#L195)
- [`platform/api/routers/catalysts.py`](../../../platform/api/routers/catalysts.py) — line [477](../../../platform/api/routers/catalysts.py#L477)
- [`scripts/audit_data_freshness.py`](../../../scripts/audit_data_freshness.py) — line [666](../../../scripts/audit_data_freshness.py#L666), [667](../../../scripts/audit_data_freshness.py#L667), [826](../../../scripts/audit_data_freshness.py#L826)
- [`scripts/check_event_window_concentration.py`](../../../scripts/check_event_window_concentration.py) — line [61](../../../scripts/check_event_window_concentration.py#L61)

### `etf_options_daily_greeks`
- [`gcp/options_chain_recovery.py`](../../../gcp/options_chain_recovery.py) — line [786](../../../gcp/options_chain_recovery.py#L786), [663](../../../gcp/options_chain_recovery.py#L663), [667](../../../gcp/options_chain_recovery.py#L667), [988](../../../gcp/options_chain_recovery.py#L988), [1034](../../../gcp/options_chain_recovery.py#L1034), [1712](../../../gcp/options_chain_recovery.py#L1712)
- [`lib/features/flow_direction.py`](../../../lib/features/flow_direction.py) — line [516](../../../lib/features/flow_direction.py#L516)

### `etf_options_snapshots`
- [`gcp/build_intraday_gex.py`](../../../gcp/build_intraday_gex.py) — line [62](../../../gcp/build_intraday_gex.py#L62)
- [`gcp/build_realtime_gex.py`](../../../gcp/build_realtime_gex.py) — line [66](../../../gcp/build_realtime_gex.py#L66)
- [`gcp/fetchers/fetch_av_historical_options.py`](../../../gcp/fetchers/fetch_av_historical_options.py) — line [56](../../../gcp/fetchers/fetch_av_historical_options.py#L56), [76](../../../gcp/fetchers/fetch_av_historical_options.py#L76), [80](../../../gcp/fetchers/fetch_av_historical_options.py#L80), [85](../../../gcp/fetchers/fetch_av_historical_options.py#L85)
- [`gcp/migrate_to_gcp.py`](../../../gcp/migrate_to_gcp.py) — line [225](../../../gcp/migrate_to_gcp.py#L225)
- [`gcp/options_chain_recovery.py`](../../../gcp/options_chain_recovery.py) — line [988](../../../gcp/options_chain_recovery.py#L988), [663](../../../gcp/options_chain_recovery.py#L663), [667](../../../gcp/options_chain_recovery.py#L667), [1034](../../../gcp/options_chain_recovery.py#L1034), [705](../../../gcp/options_chain_recovery.py#L705), [1712](../../../gcp/options_chain_recovery.py#L1712)
- [`gcp/options_retention_job.py`](../../../gcp/options_retention_job.py) — line [65](../../../gcp/options_retention_job.py#L65), [68](../../../gcp/options_retention_job.py#L68), [73](../../../gcp/options_retention_job.py#L73), [75](../../../gcp/options_retention_job.py#L75)
- [`gcp/premarket_brief.py`](../../../gcp/premarket_brief.py) — line [238](../../../gcp/premarket_brief.py#L238), [251](../../../gcp/premarket_brief.py#L251)
- [`gcp/research/p2_build_gamma_levels.py`](../../../gcp/research/p2_build_gamma_levels.py) — line [127](../../../gcp/research/p2_build_gamma_levels.py#L127)
- [`gcp/research/p7_build_multi_tf_features.py`](../../../gcp/research/p7_build_multi_tf_features.py) — line [163](../../../gcp/research/p7_build_multi_tf_features.py#L163)
- [`gcp/research/strat_engine/breakout_meta_walk_forward.py`](../../../gcp/research/strat_engine/breakout_meta_walk_forward.py) — line [118](../../../gcp/research/strat_engine/breakout_meta_walk_forward.py#L118), [125](../../../gcp/research/strat_engine/breakout_meta_walk_forward.py#L125)
- [`gcp/research/strat_engine/strat_data_builder.py`](../../../gcp/research/strat_engine/strat_data_builder.py) — line [275](../../../gcp/research/strat_engine/strat_data_builder.py#L275)
- [`lib/agents/ranker/signals.py`](../../../lib/agents/ranker/signals.py) — line [113](../../../lib/agents/ranker/signals.py#L113), [117](../../../lib/agents/ranker/signals.py#L117)
- [`lib/agents/summarizers.py`](../../../lib/agents/summarizers.py) — line [721](../../../lib/agents/summarizers.py#L721), [726](../../../lib/agents/summarizers.py#L726), [847](../../../lib/agents/summarizers.py#L847), [853](../../../lib/agents/summarizers.py#L853), [874](../../../lib/agents/summarizers.py#L874), [880](../../../lib/agents/summarizers.py#L880)
- [`lib/data_loader.py`](../../../lib/data_loader.py) — line [811](../../../lib/data_loader.py#L811), [812](../../../lib/data_loader.py#L812)
- [`lib/features/experimental/options_derived.py`](../../../lib/features/experimental/options_derived.py) — line [67](../../../lib/features/experimental/options_derived.py#L67), [115](../../../lib/features/experimental/options_derived.py#L115)
- [`lib/features/flow_direction.py`](../../../lib/features/flow_direction.py) — line [408](../../../lib/features/flow_direction.py#L408), [445](../../../lib/features/flow_direction.py#L445)
- [`lib/options_exec_backtest/iv_lookup.py`](../../../lib/options_exec_backtest/iv_lookup.py) — line [98](../../../lib/options_exec_backtest/iv_lookup.py#L98), [195](../../../lib/options_exec_backtest/iv_lookup.py#L195)
- [`lib/options_intraday.py`](../../../lib/options_intraday.py) — line [166](../../../lib/options_intraday.py#L166)
- [`platform/api/routers/grid.py`](../../../platform/api/routers/grid.py) — line [265](../../../platform/api/routers/grid.py#L265), [271](../../../platform/api/routers/grid.py#L271), [296](../../../platform/api/routers/grid.py#L296), [302](../../../platform/api/routers/grid.py#L302), [344](../../../platform/api/routers/grid.py#L344), [350](../../../platform/api/routers/grid.py#L350), [1213](../../../platform/api/routers/grid.py#L1213)
- [`platform/api/routers/options.py`](../../../platform/api/routers/options.py) — line [356](../../../platform/api/routers/options.py#L356), [458](../../../platform/api/routers/options.py#L458), [464](../../../platform/api/routers/options.py#L464), [581](../../../platform/api/routers/options.py#L581), [587](../../../platform/api/routers/options.py#L587), [603](../../../platform/api/routers/options.py#L603)
- [`scripts/analysis/calibrate_intraday_theta.py`](../../../scripts/analysis/calibrate_intraday_theta.py) — line [52](../../../scripts/analysis/calibrate_intraday_theta.py#L52)
- [`scripts/analysis/options_pnl_translation.py`](../../../scripts/analysis/options_pnl_translation.py) — line [258](../../../scripts/analysis/options_pnl_translation.py#L258), [359](../../../scripts/analysis/options_pnl_translation.py#L359)
- [`scripts/audit_data_freshness.py`](../../../scripts/audit_data_freshness.py) — line [1243](../../../scripts/audit_data_freshness.py#L1243), [666](../../../scripts/audit_data_freshness.py#L666), [667](../../../scripts/audit_data_freshness.py#L667), [826](../../../scripts/audit_data_freshness.py#L826)
- [`scripts/backfill_watchlist_data.py`](../../../scripts/backfill_watchlist_data.py) — line [125](../../../scripts/backfill_watchlist_data.py#L125)
- [`scripts/implied_vs_realized_check.py`](../../../scripts/implied_vs_realized_check.py) — line [118](../../../scripts/implied_vs_realized_check.py#L118), [133](../../../scripts/implied_vs_realized_check.py#L133)
- [`scripts/maintenance/compute_spx_greeks.py`](../../../scripts/maintenance/compute_spx_greeks.py) — line [91](../../../scripts/maintenance/compute_spx_greeks.py#L91), [101](../../../scripts/maintenance/compute_spx_greeks.py#L101), [121](../../../scripts/maintenance/compute_spx_greeks.py#L121)

### `exit_config_overrides`
- [`lib/strategies/exit_config_overrides.py`](../../../lib/strategies/exit_config_overrides.py) — line [149](../../../lib/strategies/exit_config_overrides.py#L149)
- [`scripts/run_param_sweep.py`](../../../scripts/run_param_sweep.py) — line [144](../../../scripts/run_param_sweep.py#L144)

### `historical_signals`
- [`gcp/historical_signals.py`](../../../gcp/historical_signals.py) — line [108](../../../gcp/historical_signals.py#L108), [111](../../../gcp/historical_signals.py#L111)
- [`platform/api/routers/signals.py`](../../../platform/api/routers/signals.py) — line [205](../../../platform/api/routers/signals.py#L205), [232](../../../platform/api/routers/signals.py#L232), [576](../../../platform/api/routers/signals.py#L576), [621](../../../platform/api/routers/signals.py#L621)
- [`scripts/analyze_timeframe_heuristic.py`](../../../scripts/analyze_timeframe_heuristic.py) — line [322](../../../scripts/analyze_timeframe_heuristic.py#L322)
- [`scripts/audit_data_freshness.py`](../../../scripts/audit_data_freshness.py) — line [666](../../../scripts/audit_data_freshness.py#L666), [667](../../../scripts/audit_data_freshness.py#L667), [826](../../../scripts/audit_data_freshness.py#L826)
- [`scripts/backfill_timeframe_tags.py`](../../../scripts/backfill_timeframe_tags.py) — line [84](../../../scripts/backfill_timeframe_tags.py#L84)
- [`scripts/signal_quality_report.py`](../../../scripts/signal_quality_report.py) — line [418](../../../scripts/signal_quality_report.py#L418), [425](../../../scripts/signal_quality_report.py#L425), [445](../../../scripts/signal_quality_report.py#L445)

### `indicator_correlation`
- _no readr found in gcp/, lib/, scripts/, platform/api_

### `insider_transactions`
- [`gcp/earnings_reactions_brief.py`](../../../gcp/earnings_reactions_brief.py) — line [469](../../../gcp/earnings_reactions_brief.py#L469)
- [`lib/agents/ranker/candidates.py`](../../../lib/agents/ranker/candidates.py) — line [147](../../../lib/agents/ranker/candidates.py#L147)
- [`lib/agents/ranker/signals.py`](../../../lib/agents/ranker/signals.py) — line [422](../../../lib/agents/ranker/signals.py#L422)
- [`platform/api/routers/catalysts.py`](../../../platform/api/routers/catalysts.py) — line [559](../../../platform/api/routers/catalysts.py#L559), [784](../../../platform/api/routers/catalysts.py#L784)
- [`scripts/backfill_watchlist_data.py`](../../../scripts/backfill_watchlist_data.py) — line [148](../../../scripts/backfill_watchlist_data.py#L148)

### `insight_reports`
- [`gcp/auto_refresh_top_n.py`](../../../gcp/auto_refresh_top_n.py) — line [90](../../../gcp/auto_refresh_top_n.py#L90)
- [`gcp/discord_interactions/main.py`](../../../gcp/discord_interactions/main.py) — line [369](../../../gcp/discord_interactions/main.py#L369)
- [`gcp/insight_discord_push.py`](../../../gcp/insight_discord_push.py) — line [86](../../../gcp/insight_discord_push.py#L86), [97](../../../gcp/insight_discord_push.py#L97)
- [`gcp/insight_pipeline_job.py`](../../../gcp/insight_pipeline_job.py) — line [573](../../../gcp/insight_pipeline_job.py#L573)
- [`lib/strategies/insight_cache.py`](../../../lib/strategies/insight_cache.py) — line [284](../../../lib/strategies/insight_cache.py#L284)
- [`platform/api/routers/insights.py`](../../../platform/api/routers/insights.py) — line [234](../../../platform/api/routers/insights.py#L234), [246](../../../platform/api/routers/insights.py#L246), [267](../../../platform/api/routers/insights.py#L267), [308](../../../platform/api/routers/insights.py#L308)
- [`scripts/audit_data_freshness.py`](../../../scripts/audit_data_freshness.py) — line [666](../../../scripts/audit_data_freshness.py#L666), [667](../../../scripts/audit_data_freshness.py#L667), [826](../../../scripts/audit_data_freshness.py#L826)
- [`scripts/backfill_and_replay.py`](../../../scripts/backfill_and_replay.py) — line [229](../../../scripts/backfill_and_replay.py#L229)
- [`scripts/backfill_history_tables.py`](../../../scripts/backfill_history_tables.py) — line [154](../../../scripts/backfill_history_tables.py#L154), [188](../../../scripts/backfill_history_tables.py#L188), [189](../../../scripts/backfill_history_tables.py#L189)
- [`scripts/validation/validate_brief_accuracy.py`](../../../scripts/validation/validate_brief_accuracy.py) — line [380](../../../scripts/validation/validate_brief_accuracy.py#L380)

### `insight_reports_history`
- [`gcp/replay_compare.py`](../../../gcp/replay_compare.py) — line [516](../../../gcp/replay_compare.py#L516)
- [`scripts/backfill_history_tables.py`](../../../scripts/backfill_history_tables.py) — line [159](../../../scripts/backfill_history_tables.py#L159)

### `insight_runs`
- [`platform/api/routers/insights.py`](../../../platform/api/routers/insights.py) — line [358](../../../platform/api/routers/insights.py#L358)
- [`scripts/backfill_history_tables.py`](../../../scripts/backfill_history_tables.py) — line [174](../../../scripts/backfill_history_tables.py#L174)

### `intraday_bar_flag_coverage`
- [`gcp/fetchers/export_intraday_bars.py`](../../../gcp/fetchers/export_intraday_bars.py) — line [61](../../../gcp/fetchers/export_intraday_bars.py#L61)
- [`gcp/fetchers/intraday_bar_flags.py`](../../../gcp/fetchers/intraday_bar_flags.py) — line [75](../../../gcp/fetchers/intraday_bar_flags.py#L75)
- [`gcp/replay_compare.py`](../../../gcp/replay_compare.py) — line [492](../../../gcp/replay_compare.py#L492)
- [`gcp/replay_full_pull.py`](../../../gcp/replay_full_pull.py) — line [92](../../../gcp/replay_full_pull.py#L92)

### `intraday_bar_flags`
- [`gcp/replay_compare.py`](../../../gcp/replay_compare.py) — line [489](../../../gcp/replay_compare.py#L489)

### `intraday_flow_15m`
- [`gcp/build_intraday_flow.py`](../../../gcp/build_intraday_flow.py) — line [92](../../../gcp/build_intraday_flow.py#L92)
- [`lib/features/intraday_flow.py`](../../../lib/features/intraday_flow.py) — line [186](../../../lib/features/intraday_flow.py#L186)

### `intraday_gex_15m`
- [`gcp/build_intraday_gex.py`](../../../gcp/build_intraday_gex.py) — line [199](../../../gcp/build_intraday_gex.py#L199)
- [`lib/features/intraday_gex.py`](../../../lib/features/intraday_gex.py) — line [231](../../../lib/features/intraday_gex.py#L231)

### `job_runs`
- [`scripts/audit_data_freshness.py`](../../../scripts/audit_data_freshness.py) — line [1448](../../../scripts/audit_data_freshness.py#L1448), [1520](../../../scripts/audit_data_freshness.py#L1520), [1525](../../../scripts/audit_data_freshness.py#L1525)

### `journal_entries`
- [`lib/agents/summarizers.py`](../../../lib/agents/summarizers.py) — line [2063](../../../lib/agents/summarizers.py#L2063)
- [`platform/api/routers/backtest.py`](../../../platform/api/routers/backtest.py) — line [553](../../../platform/api/routers/backtest.py#L553), [735](../../../platform/api/routers/backtest.py#L735)
- [`platform/api/routers/journal.py`](../../../platform/api/routers/journal.py) — line [862](../../../platform/api/routers/journal.py#L862), [899](../../../platform/api/routers/journal.py#L899), [994](../../../platform/api/routers/journal.py#L994), [1182](../../../platform/api/routers/journal.py#L1182)
- [`scripts/backfill_journal_embeddings.py`](../../../scripts/backfill_journal_embeddings.py) — line [59](../../../scripts/backfill_journal_embeddings.py#L59)

### `level_param_policy`
- [`gcp/calibrate_level_params.py`](../../../gcp/calibrate_level_params.py) — line [76](../../../gcp/calibrate_level_params.py#L76)
- [`lib/strat_levels.py`](../../../lib/strat_levels.py) — line [1320](../../../lib/strat_levels.py#L1320)
- [`scripts/analysis/level_study/maps.py`](../../../scripts/analysis/level_study/maps.py) — line [105](../../../scripts/analysis/level_study/maps.py#L105)

### `market_data_daily`
- [`gcp/backfill_ticker.py`](../../../gcp/backfill_ticker.py) — line [346](../../../gcp/backfill_ticker.py#L346), [424](../../../gcp/backfill_ticker.py#L424)
- [`gcp/build_intraday_gex.py`](../../../gcp/build_intraday_gex.py) — line [80](../../../gcp/build_intraday_gex.py#L80)
- [`gcp/calibrate_level_params.py`](../../../gcp/calibrate_level_params.py) — line [80](../../../gcp/calibrate_level_params.py#L80)
- [`gcp/discord_interactions/main.py`](../../../gcp/discord_interactions/main.py) — line [320](../../../gcp/discord_interactions/main.py#L320)
- [`gcp/fetchers/backfill_daily_indicators.py`](../../../gcp/fetchers/backfill_daily_indicators.py) — line [118](../../../gcp/fetchers/backfill_daily_indicators.py#L118), [217](../../../gcp/fetchers/backfill_daily_indicators.py#L217), [223](../../../gcp/fetchers/backfill_daily_indicators.py#L223), [253](../../../gcp/fetchers/backfill_daily_indicators.py#L253)
- [`gcp/fetchers/compute_earnings_reactions.py`](../../../gcp/fetchers/compute_earnings_reactions.py) — line [755](../../../gcp/fetchers/compute_earnings_reactions.py#L755), [814](../../../gcp/fetchers/compute_earnings_reactions.py#L814)
- [`gcp/fetchers/export_intraday_bars.py`](../../../gcp/fetchers/export_intraday_bars.py) — line [52](../../../gcp/fetchers/export_intraday_bars.py#L52)
- [`gcp/fetchers/fetch_alphavantage_intraday.py`](../../../gcp/fetchers/fetch_alphavantage_intraday.py) — line [1341](../../../gcp/fetchers/fetch_alphavantage_intraday.py#L1341)
- [`gcp/fetchers/fetch_market_data.py`](../../../gcp/fetchers/fetch_market_data.py) — line [506](../../../gcp/fetchers/fetch_market_data.py#L506), [930](../../../gcp/fetchers/fetch_market_data.py#L930), [941](../../../gcp/fetchers/fetch_market_data.py#L941), [967](../../../gcp/fetchers/fetch_market_data.py#L967), [1256](../../../gcp/fetchers/fetch_market_data.py#L1256), [1359](../../../gcp/fetchers/fetch_market_data.py#L1359), [1371](../../../gcp/fetchers/fetch_market_data.py#L1371)
- [`gcp/fetchers/fetch_premarket_refresh.py`](../../../gcp/fetchers/fetch_premarket_refresh.py) — line [154](../../../gcp/fetchers/fetch_premarket_refresh.py#L154), [381](../../../gcp/fetchers/fetch_premarket_refresh.py#L381)
- [`gcp/fetchers/fetch_watched_tickers.py`](../../../gcp/fetchers/fetch_watched_tickers.py) — line [153](../../../gcp/fetchers/fetch_watched_tickers.py#L153), [238](../../../gcp/fetchers/fetch_watched_tickers.py#L238), [291](../../../gcp/fetchers/fetch_watched_tickers.py#L291), [292](../../../gcp/fetchers/fetch_watched_tickers.py#L292)
- [`gcp/migrate_to_gcp.py`](../../../gcp/migrate_to_gcp.py) — line [131](../../../gcp/migrate_to_gcp.py#L131)
- [`gcp/premarket_brief.py`](../../../gcp/premarket_brief.py) — line [430](../../../gcp/premarket_brief.py#L430), [435](../../../gcp/premarket_brief.py#L435), [789](../../../gcp/premarket_brief.py#L789), [3482](../../../gcp/premarket_brief.py#L3482)
- [`gcp/premarket_playbook_resolver.py`](../../../gcp/premarket_playbook_resolver.py) — line [232](../../../gcp/premarket_playbook_resolver.py#L232)
- [`gcp/refresh_earnings_views.py`](../../../gcp/refresh_earnings_views.py) — line [150](../../../gcp/refresh_earnings_views.py#L150)
- [`gcp/replay_compare.py`](../../../gcp/replay_compare.py) — line [511](../../../gcp/replay_compare.py#L511)
- [`gcp/replay_full_pull.py`](../../../gcp/replay_full_pull.py) — line [617](../../../gcp/replay_full_pull.py#L617)
- [`gcp/research/p2_outcomes_grid.py`](../../../gcp/research/p2_outcomes_grid.py) — line [145](../../../gcp/research/p2_outcomes_grid.py#L145), [150](../../../gcp/research/p2_outcomes_grid.py#L150)
- [`gcp/research/p45_deep_ds_job.py`](../../../gcp/research/p45_deep_ds_job.py) — line [110](../../../gcp/research/p45_deep_ds_job.py#L110), [111](../../../gcp/research/p45_deep_ds_job.py#L111)
- [`gcp/research/p7_build_multi_tf_features.py`](../../../gcp/research/p7_build_multi_tf_features.py) — line [114](../../../gcp/research/p7_build_multi_tf_features.py#L114)
- [`gcp/research/strat_engine/strat_data_builder.py`](../../../gcp/research/strat_engine/strat_data_builder.py) — line [226](../../../gcp/research/strat_engine/strat_data_builder.py#L226)
- [`gcp/research/strat_engine/strat_data_pipeline.py`](../../../gcp/research/strat_engine/strat_data_pipeline.py) — line [127](../../../gcp/research/strat_engine/strat_data_pipeline.py#L127)
- [`gcp/research/strat_engine/strat_leakage_audit.py`](../../../gcp/research/strat_engine/strat_leakage_audit.py) — line [112](../../../gcp/research/strat_engine/strat_leakage_audit.py#L112), [114](../../../gcp/research/strat_engine/strat_leakage_audit.py#L114), [116](../../../gcp/research/strat_engine/strat_leakage_audit.py#L116)
- [`lib/agents/ranker/signals.py`](../../../lib/agents/ranker/signals.py) — line [56](../../../lib/agents/ranker/signals.py#L56), [134](../../../lib/agents/ranker/signals.py#L134), [310](../../../lib/agents/ranker/signals.py#L310), [357](../../../lib/agents/ranker/signals.py#L357), [360](../../../lib/agents/ranker/signals.py#L360)
- [`lib/agents/summarizers.py`](../../../lib/agents/summarizers.py) — line [231](../../../lib/agents/summarizers.py#L231), [269](../../../lib/agents/summarizers.py#L269), [1160](../../../lib/agents/summarizers.py#L1160), [1625](../../../lib/agents/summarizers.py#L1625)
- [`lib/data_loader.py`](../../../lib/data_loader.py) — line [186](../../../lib/data_loader.py#L186), [593](../../../lib/data_loader.py#L593), [836](../../../lib/data_loader.py#L836)
- [`lib/earnings_reactions.py`](../../../lib/earnings_reactions.py) — line [609](../../../lib/earnings_reactions.py#L609)
- [`lib/features/experimental/cross_asset.py`](../../../lib/features/experimental/cross_asset.py) — line [45](../../../lib/features/experimental/cross_asset.py#L45)
- [`lib/features/experimental/vol_regime.py`](../../../lib/features/experimental/vol_regime.py) — line [52](../../../lib/features/experimental/vol_regime.py#L52)
- [`lib/strat_levels.py`](../../../lib/strat_levels.py) — line [2215](../../../lib/strat_levels.py#L2215)
- [`platform/api/main.py`](../../../platform/api/main.py) — line [1123](../../../platform/api/main.py#L1123), [1289](../../../platform/api/main.py#L1289), [1459](../../../platform/api/main.py#L1459), [1461](../../../platform/api/main.py#L1461)
- [`platform/api/routers/catalysts.py`](../../../platform/api/routers/catalysts.py) — line [825](../../../platform/api/routers/catalysts.py#L825)
- [`platform/api/routers/dashboard.py`](../../../platform/api/routers/dashboard.py) — line [150](../../../platform/api/routers/dashboard.py#L150), [285](../../../platform/api/routers/dashboard.py#L285)
- [`platform/api/routers/live.py`](../../../platform/api/routers/live.py) — line [546](../../../platform/api/routers/live.py#L546)
- [`platform/api/routers/me_watchlist.py`](../../../platform/api/routers/me_watchlist.py) — line [38](../../../platform/api/routers/me_watchlist.py#L38)
- [`scripts/analysis/level_study/maps.py`](../../../scripts/analysis/level_study/maps.py) — line [112](../../../scripts/analysis/level_study/maps.py#L112)
- [`scripts/audit_data_freshness.py`](../../../scripts/audit_data_freshness.py) — line [1228](../../../scripts/audit_data_freshness.py#L1228), [1235](../../../scripts/audit_data_freshness.py#L1235), [1359](../../../scripts/audit_data_freshness.py#L1359), [1367](../../../scripts/audit_data_freshness.py#L1367), [666](../../../scripts/audit_data_freshness.py#L666), [667](../../../scripts/audit_data_freshness.py#L667), [826](../../../scripts/audit_data_freshness.py#L826)
- [`scripts/backfill_and_replay.py`](../../../scripts/backfill_and_replay.py) — line [141](../../../scripts/backfill_and_replay.py#L141), [222](../../../scripts/backfill_and_replay.py#L222)
- [`scripts/backfill_watchlist_data.py`](../../../scripts/backfill_watchlist_data.py) — line [109](../../../scripts/backfill_watchlist_data.py#L109)
- [`scripts/strat_backtest.py`](../../../scripts/strat_backtest.py) — line [37](../../../scripts/strat_backtest.py#L37)

### `market_data_intraday`
- [`gcp/backfill_ticker.py`](../../../gcp/backfill_ticker.py) — line [484](../../../gcp/backfill_ticker.py#L484)
- [`gcp/build_intraday_gex.py`](../../../gcp/build_intraday_gex.py) — line [107](../../../gcp/build_intraday_gex.py#L107)
- [`gcp/build_realtime_gex.py`](../../../gcp/build_realtime_gex.py) — line [101](../../../gcp/build_realtime_gex.py#L101)
- [`gcp/calibrate_level_params.py`](../../../gcp/calibrate_level_params.py) — line [85](../../../gcp/calibrate_level_params.py#L85)
- [`gcp/discord_interactions/main.py`](../../../gcp/discord_interactions/main.py) — line [301](../../../gcp/discord_interactions/main.py#L301)
- [`gcp/fetchers/export_intraday_bars.py`](../../../gcp/fetchers/export_intraday_bars.py) — line [45](../../../gcp/fetchers/export_intraday_bars.py#L45)
- [`gcp/fetchers/fetch_alphavantage_intraday.py`](../../../gcp/fetchers/fetch_alphavantage_intraday.py) — line [241](../../../gcp/fetchers/fetch_alphavantage_intraday.py#L241), [571](../../../gcp/fetchers/fetch_alphavantage_intraday.py#L571), [603](../../../gcp/fetchers/fetch_alphavantage_intraday.py#L603), [720](../../../gcp/fetchers/fetch_alphavantage_intraday.py#L720), [763](../../../gcp/fetchers/fetch_alphavantage_intraday.py#L763), [1141](../../../gcp/fetchers/fetch_alphavantage_intraday.py#L1141), [1336](../../../gcp/fetchers/fetch_alphavantage_intraday.py#L1336)
- [`gcp/fetchers/fetch_market_data.py`](../../../gcp/fetchers/fetch_market_data.py) — line [607](../../../gcp/fetchers/fetch_market_data.py#L607), [1398](../../../gcp/fetchers/fetch_market_data.py#L1398)
- [`gcp/fetchers/intraday_bar_flags.py`](../../../gcp/fetchers/intraday_bar_flags.py) — line [60](../../../gcp/fetchers/intraday_bar_flags.py#L60)
- [`gcp/historical_signals.py`](../../../gcp/historical_signals.py) — line [325](../../../gcp/historical_signals.py#L325)
- [`gcp/premarket_brief.py`](../../../gcp/premarket_brief.py) — line [1066](../../../gcp/premarket_brief.py#L1066)
- [`gcp/premarket_playbook_resolver.py`](../../../gcp/premarket_playbook_resolver.py) — line [779](../../../gcp/premarket_playbook_resolver.py#L779)
- [`gcp/replay_compare.py`](../../../gcp/replay_compare.py) — line [482](../../../gcp/replay_compare.py#L482)
- [`gcp/research/strat_engine/breakout_meta_walk_forward.py`](../../../gcp/research/strat_engine/breakout_meta_walk_forward.py) — line [340](../../../gcp/research/strat_engine/breakout_meta_walk_forward.py#L340)
- [`gcp/signal_monitor.py`](../../../gcp/signal_monitor.py) — line [2218](../../../gcp/signal_monitor.py#L2218)
- [`gcp/signal_monitor_eod_resolver.py`](../../../gcp/signal_monitor_eod_resolver.py) — line [588](../../../gcp/signal_monitor_eod_resolver.py#L588)
- [`lib/data_loader.py`](../../../lib/data_loader.py) — line [476](../../../lib/data_loader.py#L476)
- [`lib/features/intraday_flow.py`](../../../lib/features/intraday_flow.py) — line [125](../../../lib/features/intraday_flow.py#L125)
- [`lib/options_intraday.py`](../../../lib/options_intraday.py) — line [599](../../../lib/options_intraday.py#L599)
- [`platform/api/main.py`](../../../platform/api/main.py) — line [626](../../../platform/api/main.py#L626), [762](../../../platform/api/main.py#L762), [1293](../../../platform/api/main.py#L1293), [1721](../../../platform/api/main.py#L1721)
- [`scripts/analysis/level_study/maps.py`](../../../scripts/analysis/level_study/maps.py) — line [108](../../../scripts/analysis/level_study/maps.py#L108)
- [`scripts/analysis/per_ticker_calibration.py`](../../../scripts/analysis/per_ticker_calibration.py) — line [208](../../../scripts/analysis/per_ticker_calibration.py#L208), [205](../../../scripts/analysis/per_ticker_calibration.py#L205)
- [`scripts/audit_data_freshness.py`](../../../scripts/audit_data_freshness.py) — line [893](../../../scripts/audit_data_freshness.py#L893), [1792](../../../scripts/audit_data_freshness.py#L1792), [666](../../../scripts/audit_data_freshness.py#L666), [667](../../../scripts/audit_data_freshness.py#L667), [826](../../../scripts/audit_data_freshness.py#L826)
- [`scripts/backfill_and_replay.py`](../../../scripts/backfill_and_replay.py) — line [133](../../../scripts/backfill_and_replay.py#L133)
- [`scripts/backfill_watchlist_data.py`](../../../scripts/backfill_watchlist_data.py) — line [117](../../../scripts/backfill_watchlist_data.py#L117)
- [`scripts/calibrate_thresholds.py`](../../../scripts/calibrate_thresholds.py) — line [233](../../../scripts/calibrate_thresholds.py#L233)
- [`scripts/replay_signal_monitor.py`](../../../scripts/replay_signal_monitor.py) — line [200](../../../scripts/replay_signal_monitor.py#L200)
- [`scripts/signal_quality_report.py`](../../../scripts/signal_quality_report.py) — line [522](../../../scripts/signal_quality_report.py#L522)
- [`scripts/validation/validate_brief_accuracy.py`](../../../scripts/validation/validate_brief_accuracy.py) — line [187](../../../scripts/validation/validate_brief_accuracy.py#L187)

### `market_data_intraday_iwm`
- [`gcp/research/p2_outcomes_grid.py`](../../../gcp/research/p2_outcomes_grid.py) — line [183](../../../gcp/research/p2_outcomes_grid.py#L183)
- [`gcp/research/p7_build_multi_tf_features.py`](../../../gcp/research/p7_build_multi_tf_features.py) — line [96](../../../gcp/research/p7_build_multi_tf_features.py#L96)
- [`gcp/research/strat_engine/strat_data_builder.py`](../../../gcp/research/strat_engine/strat_data_builder.py) — line [196](../../../gcp/research/strat_engine/strat_data_builder.py#L196)
- [`lib/options_exec_backtest/runner.py`](../../../lib/options_exec_backtest/runner.py) — line [113](../../../lib/options_exec_backtest/runner.py#L113)
- [`scripts/analysis/per_ticker_calibration.py`](../../../scripts/analysis/per_ticker_calibration.py) — line [205](../../../scripts/analysis/per_ticker_calibration.py#L205), [208](../../../scripts/analysis/per_ticker_calibration.py#L208)

### `market_data_intraday_other`
- _no readr found in gcp/, lib/, scripts/, platform/api_

### `market_data_intraday_qqq`
- [`gcp/research/p2_outcomes_grid.py`](../../../gcp/research/p2_outcomes_grid.py) — line [183](../../../gcp/research/p2_outcomes_grid.py#L183)
- [`gcp/research/p7_build_multi_tf_features.py`](../../../gcp/research/p7_build_multi_tf_features.py) — line [96](../../../gcp/research/p7_build_multi_tf_features.py#L96)
- [`gcp/research/strat_engine/strat_data_builder.py`](../../../gcp/research/strat_engine/strat_data_builder.py) — line [196](../../../gcp/research/strat_engine/strat_data_builder.py#L196)
- [`lib/options_exec_backtest/runner.py`](../../../lib/options_exec_backtest/runner.py) — line [113](../../../lib/options_exec_backtest/runner.py#L113)
- [`scripts/analysis/per_ticker_calibration.py`](../../../scripts/analysis/per_ticker_calibration.py) — line [205](../../../scripts/analysis/per_ticker_calibration.py#L205), [208](../../../scripts/analysis/per_ticker_calibration.py#L208)

### `market_data_intraday_spx`
- [`scripts/analysis/per_ticker_calibration.py`](../../../scripts/analysis/per_ticker_calibration.py) — line [205](../../../scripts/analysis/per_ticker_calibration.py#L205), [208](../../../scripts/analysis/per_ticker_calibration.py#L208)

### `market_data_intraday_spy`
- [`gcp/research/p2_outcomes_grid.py`](../../../gcp/research/p2_outcomes_grid.py) — line [183](../../../gcp/research/p2_outcomes_grid.py#L183)
- [`gcp/research/p7_build_multi_tf_features.py`](../../../gcp/research/p7_build_multi_tf_features.py) — line [96](../../../gcp/research/p7_build_multi_tf_features.py#L96)
- [`gcp/research/strat_engine/strat_data_builder.py`](../../../gcp/research/strat_engine/strat_data_builder.py) — line [196](../../../gcp/research/strat_engine/strat_data_builder.py#L196)
- [`lib/options_exec_backtest/runner.py`](../../../lib/options_exec_backtest/runner.py) — line [113](../../../lib/options_exec_backtest/runner.py#L113)
- [`scripts/analysis/per_ticker_calibration.py`](../../../scripts/analysis/per_ticker_calibration.py) — line [205](../../../scripts/analysis/per_ticker_calibration.py#L205), [208](../../../scripts/analysis/per_ticker_calibration.py#L208)

### `model_routing`
- [`lib/agents/model_routing.py`](../../../lib/agents/model_routing.py) — line [137](../../../lib/agents/model_routing.py#L137)

### `news_sentiment`
- [`gcp/fetchers/fetch_news_sentiment.py`](../../../gcp/fetchers/fetch_news_sentiment.py) — line [192](../../../gcp/fetchers/fetch_news_sentiment.py#L192)
- [`gcp/insight_discord_push.py`](../../../gcp/insight_discord_push.py) — line [290](../../../gcp/insight_discord_push.py#L290), [306](../../../gcp/insight_discord_push.py#L306)
- [`lib/agents/ranker/signals.py`](../../../lib/agents/ranker/signals.py) — line [194](../../../lib/agents/ranker/signals.py#L194), [268](../../../lib/agents/ranker/signals.py#L268)
- [`lib/agents/summarizers.py`](../../../lib/agents/summarizers.py) — line [1778](../../../lib/agents/summarizers.py#L1778), [1948](../../../lib/agents/summarizers.py#L1948), [1965](../../../lib/agents/summarizers.py#L1965)
- [`lib/features/experimental/news_sentiment.py`](../../../lib/features/experimental/news_sentiment.py) — line [83](../../../lib/features/experimental/news_sentiment.py#L83)
- [`platform/api/routers/catalysts.py`](../../../platform/api/routers/catalysts.py) — line [119](../../../platform/api/routers/catalysts.py#L119), [758](../../../platform/api/routers/catalysts.py#L758)
- [`scripts/backfill_watchlist_data.py`](../../../scripts/backfill_watchlist_data.py) — line [133](../../../scripts/backfill_watchlist_data.py#L133)

### `options_daily_features`
- [`gcp/options_chain_recovery.py`](../../../gcp/options_chain_recovery.py) — line [786](../../../gcp/options_chain_recovery.py#L786), [663](../../../gcp/options_chain_recovery.py#L663), [667](../../../gcp/options_chain_recovery.py#L667), [988](../../../gcp/options_chain_recovery.py#L988), [1034](../../../gcp/options_chain_recovery.py#L1034), [1712](../../../gcp/options_chain_recovery.py#L1712)
- [`lib/features/experimental/options_derived.py`](../../../lib/features/experimental/options_derived.py) — line [355](../../../lib/features/experimental/options_derived.py#L355)

### `options_partition_revisions`
- [`gcp/options_chain_recovery.py`](../../../gcp/options_chain_recovery.py) — line [1098](../../../gcp/options_chain_recovery.py#L1098), [1145](../../../gcp/options_chain_recovery.py#L1145), [1156](../../../gcp/options_chain_recovery.py#L1156), [1491](../../../gcp/options_chain_recovery.py#L1491), [1665](../../../gcp/options_chain_recovery.py#L1665), [1979](../../../gcp/options_chain_recovery.py#L1979)
- [`lib/options_exec_backtest/iv_lookup.py`](../../../lib/options_exec_backtest/iv_lookup.py) — line [78](../../../lib/options_exec_backtest/iv_lookup.py#L78)
- [`lib/options_revisions.py`](../../../lib/options_revisions.py) — line [219](../../../lib/options_revisions.py#L219), [339](../../../lib/options_revisions.py#L339)

### `options_recovery_manifest`
- [`gcp/options_chain_recovery.py`](../../../gcp/options_chain_recovery.py) — line [1130](../../../gcp/options_chain_recovery.py#L1130), [1283](../../../gcp/options_chain_recovery.py#L1283)
- [`lib/options_revisions.py`](../../../lib/options_revisions.py) — line [308](../../../lib/options_revisions.py#L308)

### `playbook_cards`
- [`platform/api/routers/playbook.py`](../../../platform/api/routers/playbook.py) — line [162](../../../platform/api/routers/playbook.py#L162), [167](../../../platform/api/routers/playbook.py#L167), [174](../../../platform/api/routers/playbook.py#L174)
- [`scripts/audit_data_freshness.py`](../../../scripts/audit_data_freshness.py) — line [666](../../../scripts/audit_data_freshness.py#L666), [667](../../../scripts/audit_data_freshness.py#L667), [826](../../../scripts/audit_data_freshness.py#L826)

### `playbook_cards_staging`
- _no readr found in gcp/, lib/, scripts/, platform/api_

### `premarket_analysis`
- [`gcp/discord_interactions/main.py`](../../../gcp/discord_interactions/main.py) — line [357](../../../gcp/discord_interactions/main.py#L357)
- [`gcp/premarket_brief.py`](../../../gcp/premarket_brief.py) — line [3622](../../../gcp/premarket_brief.py#L3622), [4137](../../../gcp/premarket_brief.py#L4137), [4388](../../../gcp/premarket_brief.py#L4388)
- [`gcp/premarket_playbook_resolver.py`](../../../gcp/premarket_playbook_resolver.py) — line [725](../../../gcp/premarket_playbook_resolver.py#L725), [1007](../../../gcp/premarket_playbook_resolver.py#L1007), [1123](../../../gcp/premarket_playbook_resolver.py#L1123)
- [`lib/movement_statement.py`](../../../lib/movement_statement.py) — line [346](../../../lib/movement_statement.py#L346), [427](../../../lib/movement_statement.py#L427)
- [`lib/strat_levels.py`](../../../lib/strat_levels.py) — line [3077](../../../lib/strat_levels.py#L3077)
- [`lib/strategies/brief_bias.py`](../../../lib/strategies/brief_bias.py) — line [83](../../../lib/strategies/brief_bias.py#L83)
- [`platform/api/routers/dashboard.py`](../../../platform/api/routers/dashboard.py) — line [107](../../../platform/api/routers/dashboard.py#L107), [116](../../../platform/api/routers/dashboard.py#L116)
- [`scripts/analysis/level_study/maps.py`](../../../scripts/analysis/level_study/maps.py) — line [118](../../../scripts/analysis/level_study/maps.py#L118)
- [`scripts/audit_data_freshness.py`](../../../scripts/audit_data_freshness.py) — line [666](../../../scripts/audit_data_freshness.py#L666), [667](../../../scripts/audit_data_freshness.py#L667), [826](../../../scripts/audit_data_freshness.py#L826)
- [`scripts/backfill_history_tables.py`](../../../scripts/backfill_history_tables.py) — line [104](../../../scripts/backfill_history_tables.py#L104), [127](../../../scripts/backfill_history_tables.py#L127), [128](../../../scripts/backfill_history_tables.py#L128)
- [`scripts/validation/validate_brief_accuracy.py`](../../../scripts/validation/validate_brief_accuracy.py) — line [351](../../../scripts/validation/validate_brief_accuracy.py#L351)

### `premarket_analysis_history`
- [`gcp/replay_compare.py`](../../../gcp/replay_compare.py) — line [505](../../../gcp/replay_compare.py#L505), [508](../../../gcp/replay_compare.py#L508)
- [`gcp/replay_full_pull.py`](../../../gcp/replay_full_pull.py) — line [612](../../../gcp/replay_full_pull.py#L612)
- [`scripts/backfill_history_tables.py`](../../../scripts/backfill_history_tables.py) — line [109](../../../scripts/backfill_history_tables.py#L109)

### `ranker_runs`
- _no readr found in gcp/, lib/, scripts/, platform/api_

### `realtime_gex_15m`
- [`gcp/build_realtime_gex.py`](../../../gcp/build_realtime_gex.py) — line [148](../../../gcp/build_realtime_gex.py#L148)
- [`lib/features/intraday_gex.py`](../../../lib/features/intraday_gex.py) — line [231](../../../lib/features/intraday_gex.py#L231)

### `regime_combo_results`
- _no readr found in gcp/, lib/, scripts/, platform/api_

### `replay`
- [`gcp/insight_discord_push.py`](../../../gcp/insight_discord_push.py) — line [99](../../../gcp/insight_discord_push.py#L99)
- [`gcp/insight_pipeline_job.py`](../../../gcp/insight_pipeline_job.py) — line [874](../../../gcp/insight_pipeline_job.py#L874), [877](../../../gcp/insight_pipeline_job.py#L877), [905](../../../gcp/insight_pipeline_job.py#L905)
- [`gcp/premarket_brief.py`](../../../gcp/premarket_brief.py) — line [1029](../../../gcp/premarket_brief.py#L1029)
- [`gcp/replay_compare.py`](../../../gcp/replay_compare.py) — line [476](../../../gcp/replay_compare.py#L476), [479](../../../gcp/replay_compare.py#L479), [485](../../../gcp/replay_compare.py#L485), [497](../../../gcp/replay_compare.py#L497), [510](../../../gcp/replay_compare.py#L510), [513](../../../gcp/replay_compare.py#L513)
- [`gcp/replay_full_pull.py`](../../../gcp/replay_full_pull.py) — line [57](../../../gcp/replay_full_pull.py#L57), [71](../../../gcp/replay_full_pull.py#L71), [89](../../../gcp/replay_full_pull.py#L89), [97](../../../gcp/replay_full_pull.py#L97)
- [`gcp/replay_store.py`](../../../gcp/replay_store.py) — line [146](../../../gcp/replay_store.py#L146), [150](../../../gcp/replay_store.py#L150)
- [`lib/strategies/brief_bias.py`](../../../lib/strategies/brief_bias.py) — line [85](../../../lib/strategies/brief_bias.py#L85)
- [`lib/strategies/insight_cache.py`](../../../lib/strategies/insight_cache.py) — line [285](../../../lib/strategies/insight_cache.py#L285)
- [`platform/api/routers/journal.py`](../../../platform/api/routers/journal.py) — line [996](../../../platform/api/routers/journal.py#L996)

### `schema_apply_history`
- [`gcp/apply_schema.py`](../../../gcp/apply_schema.py) — line [379](../../../gcp/apply_schema.py#L379), [453](../../../gcp/apply_schema.py#L453)

### `sec_filings`
- [`lib/agents/ranker/candidates.py`](../../../lib/agents/ranker/candidates.py) — line [119](../../../lib/agents/ranker/candidates.py#L119)
- [`lib/agents/ranker/signals.py`](../../../lib/agents/ranker/signals.py) — line [542](../../../lib/agents/ranker/signals.py#L542)
- [`lib/agents/summarizers.py`](../../../lib/agents/summarizers.py) — line [1799](../../../lib/agents/summarizers.py#L1799)
- [`lib/strategies/catalyst_proximity.py`](../../../lib/strategies/catalyst_proximity.py) — line [278](../../../lib/strategies/catalyst_proximity.py#L278)
- [`platform/api/routers/catalysts.py`](../../../platform/api/routers/catalysts.py) — line [600](../../../platform/api/routers/catalysts.py#L600), [768](../../../platform/api/routers/catalysts.py#L768), [771](../../../platform/api/routers/catalysts.py#L771)
- [`scripts/backfill_watchlist_data.py`](../../../scripts/backfill_watchlist_data.py) — line [155](../../../scripts/backfill_watchlist_data.py#L155)

### `signal_alerts`
- [`gcp/bar_recompute.py`](../../../gcp/bar_recompute.py) — line [515](../../../gcp/bar_recompute.py#L515)
- [`gcp/indicator_correlation_job.py`](../../../gcp/indicator_correlation_job.py) — line [514](../../../gcp/indicator_correlation_job.py#L514)
- [`gcp/signal_monitor_eod_resolver.py`](../../../gcp/signal_monitor_eod_resolver.py) — line [168](../../../gcp/signal_monitor_eod_resolver.py#L168), [197](../../../gcp/signal_monitor_eod_resolver.py#L197)
- [`gcp/signal_quality_alarm.py`](../../../gcp/signal_quality_alarm.py) — line [209](../../../gcp/signal_quality_alarm.py#L209)
- [`gcp/signal_replay.py`](../../../gcp/signal_replay.py) — line [118](../../../gcp/signal_replay.py#L118)
- [`lib/agents/summarizers.py`](../../../lib/agents/summarizers.py) — line [1011](../../../lib/agents/summarizers.py#L1011), [1029](../../../lib/agents/summarizers.py#L1029)
- [`platform/api/routers/journal.py`](../../../platform/api/routers/journal.py) — line [1048](../../../platform/api/routers/journal.py#L1048)
- [`scripts/analysis/per_factor_walkforward.py`](../../../scripts/analysis/per_factor_walkforward.py) — line [254](../../../scripts/analysis/per_factor_walkforward.py#L254)
- [`scripts/analysis/per_ticker_calibration.py`](../../../scripts/analysis/per_ticker_calibration.py) — line [196](../../../scripts/analysis/per_ticker_calibration.py#L196)
- [`scripts/analysis/verify_brief_bias.py`](../../../scripts/analysis/verify_brief_bias.py) — line [153](../../../scripts/analysis/verify_brief_bias.py#L153)
- [`scripts/audit_data_freshness.py`](../../../scripts/audit_data_freshness.py) — line [666](../../../scripts/audit_data_freshness.py#L666), [667](../../../scripts/audit_data_freshness.py#L667), [826](../../../scripts/audit_data_freshness.py#L826)

### `signal_metrics`
- [`gcp/signal_quality_alarm.py`](../../../gcp/signal_quality_alarm.py) — line [180](../../../gcp/signal_quality_alarm.py#L180)
- [`scripts/analyze_timeframe_heuristic.py`](../../../scripts/analyze_timeframe_heuristic.py) — line [323](../../../scripts/analyze_timeframe_heuristic.py#L323)
- [`scripts/backfill_timeframe_tags.py`](../../../scripts/backfill_timeframe_tags.py) — line [85](../../../scripts/backfill_timeframe_tags.py#L85)
- [`scripts/signal_quality_report.py`](../../../scripts/signal_quality_report.py) — line [383](../../../scripts/signal_quality_report.py#L383)

### `strat_combo_results`
- _no readr found in gcp/, lib/, scripts/, platform/api_

### `strat_levels`
- _no readr found in gcp/, lib/, scripts/, platform/api_

### `ticker_calibration`
- [`lib/strategies/calibration.py`](../../../lib/strategies/calibration.py) — line [104](../../../lib/strategies/calibration.py#L104), [123](../../../lib/strategies/calibration.py#L123)
- [`scripts/analysis/per_ticker_calibration.py`](../../../scripts/analysis/per_ticker_calibration.py) — line [216](../../../scripts/analysis/per_ticker_calibration.py#L216)
- [`scripts/calibrate_thresholds.py`](../../../scripts/calibrate_thresholds.py) — line [323](../../../scripts/calibrate_thresholds.py#L323)
- [`scripts/refresh_calibration_table.py`](../../../scripts/refresh_calibration_table.py) — line [74](../../../scripts/refresh_calibration_table.py#L74)

### `ticker_info`
- [`gcp/fetchers/fetch_watched_tickers.py`](../../../gcp/fetchers/fetch_watched_tickers.py) — line [296](../../../gcp/fetchers/fetch_watched_tickers.py#L296), [372](../../../gcp/fetchers/fetch_watched_tickers.py#L372)
- [`lib/ticker_info.py`](../../../lib/ticker_info.py) — line [102](../../../lib/ticker_info.py#L102)
- [`platform/api/routers/me_watchlist.py`](../../../platform/api/routers/me_watchlist.py) — line [38](../../../platform/api/routers/me_watchlist.py#L38)

### `ticker_level_params`
- [`gcp/calibrate_level_params.py`](../../../gcp/calibrate_level_params.py) — line [90](../../../gcp/calibrate_level_params.py#L90)
- [`lib/strat_levels.py`](../../../lib/strat_levels.py) — line [1332](../../../lib/strat_levels.py#L1332)

### `top_movers_daily`
- [`lib/agents/ranker/candidates.py`](../../../lib/agents/ranker/candidates.py) — line [172](../../../lib/agents/ranker/candidates.py#L172)
- [`lib/agents/ranker/signals.py`](../../../lib/agents/ranker/signals.py) — line [496](../../../lib/agents/ranker/signals.py#L496)

### `top_movers_intraday`
- [`platform/api/main.py`](../../../platform/api/main.py) — line [1571](../../../platform/api/main.py#L1571), [1572](../../../platform/api/main.py#L1572)

### `trades`
- [`gcp/signal_monitor_eod_resolver.py`](../../../gcp/signal_monitor_eod_resolver.py) — line [198](../../../gcp/signal_monitor_eod_resolver.py#L198)
- [`gcp/trade_logger.py`](../../../gcp/trade_logger.py) — line [177](../../../gcp/trade_logger.py#L177), [213](../../../gcp/trade_logger.py#L213), [244](../../../gcp/trade_logger.py#L244)
- [`lib/data_loader.py`](../../../lib/data_loader.py) — line [884](../../../lib/data_loader.py#L884)
- [`lib/strategies/insight_cache.py`](../../../lib/strategies/insight_cache.py) — line [285](../../../lib/strategies/insight_cache.py#L285)
- [`platform/api/routers/analytics.py`](../../../platform/api/routers/analytics.py) — line [148](../../../platform/api/routers/analytics.py#L148)
- [`platform/api/routers/journal.py`](../../../platform/api/routers/journal.py) — line [1045](../../../platform/api/routers/journal.py#L1045), [1341](../../../platform/api/routers/journal.py#L1341)

### `user_preferences`
- [`platform/api/routers/preferences.py`](../../../platform/api/routers/preferences.py) — line [123](../../../platform/api/routers/preferences.py#L123)

### `user_profile`
- [`platform/api/routers/profile.py`](../../../platform/api/routers/profile.py) — line [136](../../../platform/api/routers/profile.py#L136)

### `user_roles`
- [`platform/api/auth.py`](../../../platform/api/auth.py) — line [304](../../../platform/api/auth.py#L304), [349](../../../platform/api/auth.py#L349)
- [`platform/api/routers/admin.py`](../../../platform/api/routers/admin.py) — line [988](../../../platform/api/routers/admin.py#L988)

### `user_style_results`
- _no readr found in gcp/, lib/, scripts/, platform/api_

### `user_watchlists`
- [`gcp/fetchers/fetch_watched_tickers.py`](../../../gcp/fetchers/fetch_watched_tickers.py) — line [48](../../../gcp/fetchers/fetch_watched_tickers.py#L48)
- [`platform/api/routers/me_watchlist.py`](../../../platform/api/routers/me_watchlist.py) — line [38](../../../platform/api/routers/me_watchlist.py#L38), [43](../../../platform/api/routers/me_watchlist.py#L43)

### `v_etf_options_node`
- _no readr found in gcp/, lib/, scripts/, platform/api_

### `waitlist_signups`
- _no readr found in gcp/, lib/, scripts/, platform/api_

### `walk_forward_results`
- _no readr found in gcp/, lib/, scripts/, platform/api_

### `watched_tickers`
- [`gcp/fetchers/fetch_watched_tickers.py`](../../../gcp/fetchers/fetch_watched_tickers.py) — line [47](../../../gcp/fetchers/fetch_watched_tickers.py#L47)

### `watchlist_history`
- [`gcp/fetchers/_watchlist.py`](../../../gcp/fetchers/_watchlist.py) — line [203](../../../gcp/fetchers/_watchlist.py#L203), [212](../../../gcp/fetchers/_watchlist.py#L212), [235](../../../gcp/fetchers/_watchlist.py#L235)

### `watchlist_history_origin`
- [`gcp/fetchers/_watchlist.py`](../../../gcp/fetchers/_watchlist.py) — line [237](../../../gcp/fetchers/_watchlist.py#L237)

### `watchlists`
- [`gcp/calibrate_level_params.py`](../../../gcp/calibrate_level_params.py) — line [98](../../../gcp/calibrate_level_params.py#L98)
- [`gcp/discord_interactions/main.py`](../../../gcp/discord_interactions/main.py) — line [180](../../../gcp/discord_interactions/main.py#L180), [713](../../../gcp/discord_interactions/main.py#L713)
- [`gcp/fetchers/_watchlist.py`](../../../gcp/fetchers/_watchlist.py) — line [371](../../../gcp/fetchers/_watchlist.py#L371)
- [`gcp/fetchers/fetch_market_data.py`](../../../gcp/fetchers/fetch_market_data.py) — line [953](../../../gcp/fetchers/fetch_market_data.py#L953)
- [`platform/api/routers/insights.py`](../../../platform/api/routers/insights.py) — line [701](../../../platform/api/routers/insights.py#L701)
- [`scripts/analysis/per_ticker_calibration.py`](../../../scripts/analysis/per_ticker_calibration.py) — line [227](../../../scripts/analysis/per_ticker_calibration.py#L227)
<!-- inventory:reads:end -->

---

## 4. Multi-writer tables (coordination risks)

Tables with two or more writing files. The risk in each case is the same shape: two writers with different conflict keys or different column subsets on the same row.

<!-- inventory:multiwriter:start -->
| Table | Writers | Files |
|---|---|---|
| `earnings_options_snapshots` | 2 | `gcp/fetchers/fetch_av_earnings_options_backfill.py`, `gcp/migrate_to_gcp.py` |
| `etf_options_daily_greeks` | 2 | `gcp/build_options_daily_greeks.py`, `gcp/options_chain_recovery.py` |
| `etf_options_snapshots` | 8 | `gcp/fetchers/_av_realtime_collector.py`, `gcp/fetchers/fetch_av_historical_options.py`, `gcp/fetchers/fetch_av_realtime_options.py`, `gcp/migrate_to_gcp.py`, `gcp/options_chain_recovery.py`, `gcp/options_retention_job.py`, `platform/api/routers/grid.py`, `scripts/maintenance/compute_spx_greeks.py` |
| `historical_signals` | 2 | `gcp/historical_signals.py`, `scripts/backfill_timeframe_tags.py` |
| `insight_reports` | 3 | `gcp/insight_pipeline_job.py`, `platform/api/routers/insights.py`, `scripts/generate_historical_report.py` |
| `insight_reports_history` | 2 | `gcp/insight_pipeline_job.py`, `scripts/backfill_history_tables.py` |
| `insight_runs` | 4 | `gcp/auto_refresh_top_n.py`, `gcp/discord_interactions/main.py`, `gcp/insight_pipeline_job.py`, `platform/api/routers/insights.py` |
| `journal_entries` | 2 | `platform/api/routers/journal.py`, `scripts/backfill_journal_embeddings.py` |
| `market_data_daily` | 7 | `gcp/backfill_ticker.py`, `gcp/fetchers/backfill_daily_indicators.py`, `gcp/fetchers/fetch_market_data.py`, `gcp/fetchers/fetch_premarket_refresh.py`, `gcp/migrate_to_gcp.py`, `gcp/premarket_brief.py`, `scripts/backfill_watchlist_data.py` |
| `market_data_intraday` | 2 | `gcp/fetchers/fetch_alphavantage_intraday.py`, `gcp/fetchers/fetch_market_data.py` |
| `news_sentiment` | 4 | `gcp/backfill_ticker.py`, `gcp/fetchers/fetch_news_sentiment.py`, `gcp/fetchers/fetch_rss_news.py`, `scripts/backfill_news_sentiment.py` |
| `options_daily_features` | 2 | `gcp/options_chain_recovery.py`, `lib/features/experimental/options_derived.py` |
| `premarket_analysis` | 3 | `gcp/premarket_brief.py`, `gcp/premarket_playbook_resolver.py`, `gcp/signal_monitor.py` |
| `premarket_analysis_history` | 2 | `gcp/premarket_brief.py`, `scripts/backfill_history_tables.py` |
| `replay` | 5 | `gcp/backfill_ticker.py`, `gcp/insight_pipeline_job.py`, `gcp/replay_compare.py`, `gcp/replay_full_pull.py`, `lib/strat_levels.py` |
| `signal_alerts` | 3 | `gcp/signal_monitor.py`, `gcp/signal_monitor_eod_resolver.py`, `scripts/replay_signal_monitor.py` |
| `ticker_info` | 2 | `gcp/fetchers/fetch_watched_tickers.py`, `lib/ticker_info.py` |
| `trades` | 4 | `gcp/migrate_to_gcp.py`, `gcp/signal_monitor.py`, `gcp/signal_monitor_eod_resolver.py`, `gcp/trade_logger.py` |
| `watchlists` | 3 | `gcp/backfill_ticker.py`, `gcp/discord_interactions/main.py`, `gcp/fetchers/_watchlist.py` |
<!-- inventory:multiwriter:end -->

Notes on the ones that matter operationally:

- **`market_data_daily`** — `fetch_market_data` is canonical (nightly OHLCV + indicators); `fetch_premarket_refresh` UPDATEs only `gap_pct`/`pre_*` at 08:20; `backfill_daily_indicators` recomputes NULL indicator columns; `premarket_brief` DELETEs NULL-close placeholder rows; `backfill_ticker` and the two backfill scripts are on-demand. Ordering is enforced by the schedule (08:20 before 08:30, 23:00 after close).
- **`etf_options_snapshots`** — `fetch_av_historical_options` (nightly) and `fetch_av_realtime_options` (every 5 min in RTH) both upsert on `(ticker, snapshot_ts, contract)`; `options_retention_job` DELETEs by age; `compute_spx_greeks` UPDATEs Greek columns; the grid router writes derived rows. A re-fetch can overwrite computed Greeks.
- **`signal_alerts` / `trades`** — `signal_monitor` (live fires and closes), `signal_monitor_eod_resolver` (outcome columns), and the replay/backfill scripts. Replays must not clobber live alerts; `scripts/replay_signal_monitor.py` mocks the upsert (CLAUDE.md Rule 3.6).
- **`insight_reports` / `insight_runs`** — the pipeline job, the insights router (on-demand), `auto_refresh_top_n` and `discord_interactions` all insert runs with their own UUIDs; the `status` UPDATE path is shared between job and router.
- **`watchlists`** — `backfill_ticker`, `discord_interactions` (`/watchlist`), `_watchlist.py` and `signal_monitor` (seed flags); soft-delete via `removed_at`.

---

## 5. Orphan tables

<!-- inventory:orphans:start -->
| Table | Writers | Readers | Status |
|---|---|---|---|
| `admin_refresh_leases` | 1 | 0 | write-only (no reader in code) |
| `archive_yahoo_earnings_options_snapshots` | 0 | 0 | no writer and no reader in code |
| `archive_yahoo_etf_options_snapshots` | 0 | 0 | no writer and no reader in code |
| `archive_yahoo_market_data_daily` | 0 | 0 | no writer and no reader in code |
| `archive_yahoo_market_data_intraday` | 0 | 0 | no writer and no reader in code |
| `backtest_reports` | 1 | 0 | write-only (no reader in code) |
| `indicator_correlation` | 1 | 0 | write-only (no reader in code) |
| `level_param_policy` | 0 | 3 | read-only (no writer names it in code) |
| `market_data_intraday_iwm` | 0 | 5 | partition of `market_data_intraday` — routed by Postgres; name built at runtime in `gcp/research/p2_outcomes_grid.py`, `scripts/analysis/per_ticker_calibration.py` |
| `market_data_intraday_other` | 0 | 0 | partition of `market_data_intraday` — routed by Postgres, never named in code; name built at runtime in `gcp/research/p2_outcomes_grid.py`, `scripts/analysis/per_ticker_calibration.py` |
| `market_data_intraday_qqq` | 0 | 5 | partition of `market_data_intraday` — routed by Postgres; name built at runtime in `gcp/research/p2_outcomes_grid.py`, `scripts/analysis/per_ticker_calibration.py` |
| `market_data_intraday_spx` | 0 | 1 | partition of `market_data_intraday` — routed by Postgres; name built at runtime in `gcp/research/p2_outcomes_grid.py`, `scripts/analysis/per_ticker_calibration.py` |
| `market_data_intraday_spy` | 0 | 5 | partition of `market_data_intraday` — routed by Postgres; name built at runtime in `gcp/research/p2_outcomes_grid.py`, `scripts/analysis/per_ticker_calibration.py` |
| `options_recovery_manifest` | 0 | 2 | read-only (no writer names it in code) |
| `playbook_cards_staging` | 1 | 0 | write-only (no reader in code) |
| `ranker_runs` | 1 | 0 | write-only (no reader in code) |
| `regime_combo_results` | 1 | 0 | write-only (no reader in code) |
| `strat_combo_results` | 0 | 0 | no writer and no reader in code |
| `strat_levels` | 1 | 0 | write-only (no reader in code) |
| `user_style_results` | 1 | 0 | write-only (no reader in code) |
| `v_etf_options_node` | 0 | 0 | no writer and no reader in code |
| `waitlist_signups` | 1 | 0 | write-only (no reader in code) |
| `walk_forward_results` | 1 | 0 | write-only (no reader in code) |
| `watchlist_history` | 0 | 1 | read-only (no writer names it in code) |
| `watchlist_history_origin` | 0 | 1 | read-only (no writer names it in code) |
<!-- inventory:orphans:end -->

Reading the statuses: the four `archive_yahoo_*` tables are frozen forensics (0 rows live); `earnings_event_outcomes` / `earnings_ticker_lean` are materialized views refreshed by `gcp/refresh_earnings_views.py` (the `REFRESH MATERIALIZED VIEW` names reach the statement through the `_WEEKLY_VIEWS` tuple, so both are attributed to that job in §6); `ranker_runs`, `admin_refresh_leases`, `user_style_results`, `playbook_cards_staging`, `waitlist_signups` and `indicator_correlation` are write-only audit or staging tables; `strat_combo_results` and `v_etf_options_node` have no code reference and are drop candidates pending an operator decision.

---

## 6. Blast radius per Cloud Run Job

If the job stops, the listed readers lose fresh data from the tables it writes. Tables are attributed to the code reachable from the job's entrypoint: the whole entry module, then every name it imports from repo modules, what those definitions call, and each reached module's module-level statements, transitively (`gcp/backtest_job.py` → `scripts/run_backtest.py` → `DataLoader` in `lib/data_loader.py` → `market_data_daily`). A function that sits in an imported file but is never called is not attributed (`build_materialized()` in `lib/features/experimental/options_derived.py` writes `options_daily_features` only for `build-options-daily-features`, not for the magnitude jobs that import `add_options_features` from the same file). `job_runs` (written by `gcp/database.py` for every job) is excluded so it does not appear on every row. The job's declared command line scopes it further: `refresh-earnings-views` is deployed with `--mode=weekly` and scheduled a second time with `--mode=daily`, so both branches of its `main()` count, while `direction-probe` fixes `--experiment=e1_horizon` and the `e4_triple_barrier` probe reachable only behind that flag does not. The scope is the deployed configuration (a job's own `--args` plus every scheduler override that targets it, each applied to the module it actually runs), not what an operator could pass by hand. A value only some of those invocations pass decides nothing: `fetch-top-movers` runs hourly with `--intraday-snapshot` and daily without it, so both its writes stand. A scalar option **no** invocation passes carries its declared default and settles on it, exactly as a `store_true` switch it never passes is false: `fetch-market-data` declares `--tickers` with default `ALL` and is deployed without it, so `args.tickers == 'ALL'` holds and the arm that splits a caller-supplied list is not code that job runs. The declared **environment** scopes the job the same way, and its absences carry as much as its values: `MAG_PLAN` is set on `magnitude-engine` and not on `magnitude-recal`, so `os.environ.get("MAG_PLAN", "")` is empty for the latter, its task-parallel dispatch returns early, and the phase-3 `economic_events` read that dispatch could otherwise have reached is not attributed to a job deployed with `--phase=phase0`. Only a name `gcp/deploy.sh` itself sets somewhere is read as absent; one Cloud Run injects (`CLOUD_RUN_TASK_INDEX`) stays unknown, and an execute-time `--update-env-vars` is outside the declared configuration exactly as an execute-time `--args` is. A decided branch prunes both the arm not taken and, when the arm taken ends in a `return` or `raise`, everything after it. A relation named through a container is followed like a scalar constant: `_WEEKLY_VIEWS = ("earnings_event_outcomes", "earnings_ticker_lean")` reaches `REFRESH MATERIALIZED VIEW {view}` through its loop variable and the parameter it is passed as, so both views have `refresh-earnings-views` as their writer. The table names relations declared in `gcp/schema.sql` only; a job whose only edges are to runtime-created relations (`magnitude-inference` writes `magnitude_per_bar_predictions`) shows "no Cloud SQL write found" here and is covered by the hand-created-jobs and runtime-relations prose below.

<!-- inventory:blast:start -->
| Job | Entry module | Tables written (code reachable from the entry module through the names it imports) | Readers of those tables |
|---|---|---|---|
| `apply-schema-migrations` | `gcp/apply_schema.py` | `schema_apply_history` | — |
| `audit-brief-bias` | `gcp/audit_job_runner.py` | — (Discord / GCS / no Cloud SQL write found) | — |
| `audit-infra-drift` | `gcp/audit_infra_drift.py` | — (Discord / GCS / no Cloud SQL write found) | — |
| `audit-magnitude-drift` | `gcp/audit_magnitude_drift.py` | — (Discord / GCS / no Cloud SQL write found) | — |
| `audit-walkforward` | `gcp/audit_job_runner.py` | — (Discord / GCS / no Cloud SQL write found) | — |
| `auto-refresh-top-n` | `gcp/auto_refresh_top_n.py` | `insight_runs`, `ranker_runs` | `platform/api/routers/insights.py`, `scripts/backfill_history_tables.py` |
| `backfill-daily-indicators` | `gcp/fetchers/backfill_daily_indicators.py` | `market_data_daily` | `gcp/backfill_ticker.py`, `gcp/build_intraday_gex.py`, `gcp/calibrate_level_params.py`, `gcp/discord_interactions/main.py`, `gcp/fetchers/compute_earnings_reactions.py`, `gcp/fetchers/export_intraday_bars.py`, `gcp/fetchers/fetch_alphavantage_intraday.py`, `gcp/fetchers/fetch_market_data.py`, `gcp/fetchers/fetch_premarket_refresh.py`, `gcp/fetchers/fetch_watched_tickers.py`, `gcp/migrate_to_gcp.py`, `gcp/premarket_brief.py` (+27) |
| `backfill-ticker` | `gcp/backfill_ticker.py` | `market_data_daily`, `news_sentiment`, `replay`, `watchlists` | `gcp/build_intraday_gex.py`, `gcp/calibrate_level_params.py`, `gcp/discord_interactions/main.py`, `gcp/fetchers/_watchlist.py`, `gcp/fetchers/backfill_daily_indicators.py`, `gcp/fetchers/compute_earnings_reactions.py`, `gcp/fetchers/export_intraday_bars.py`, `gcp/fetchers/fetch_alphavantage_intraday.py`, `gcp/fetchers/fetch_market_data.py`, `gcp/fetchers/fetch_news_sentiment.py`, `gcp/fetchers/fetch_premarket_refresh.py`, `gcp/fetchers/fetch_watched_tickers.py` (+37) |
| `backtest` | `gcp/backtest_job.py` | `backtest_trades` | `scripts/generate_backtest_report.py` |
| `backtest-pipeline` | `scripts/run_pipeline.py` | `backtest_reports`, `backtest_sweeps`, `backtest_trades` | — |
| `build-options-daily-features` | `gcp/fetchers/build_options_daily_features.py` | `options_daily_features` | `gcp/options_chain_recovery.py` |
| `build-options-greeks` | `gcp/build_options_daily_greeks.py` | `etf_options_daily_greeks` | `gcp/options_chain_recovery.py` |
| `build-realtime-gex` | `gcp/build_realtime_gex.py` | `realtime_gex_15m` | — |
| `calibrate-thresholds` | `scripts/calibrate_thresholds.py` | `ticker_calibration` | `lib/strategies/calibration.py`, `scripts/analysis/per_ticker_calibration.py`, `scripts/refresh_calibration_table.py` |
| `cloud-sql-weekly-export` | `gcp/sql_export_to_gcs.py` | — (Discord / GCS / no Cloud SQL write found) | — |
| `compute-earnings-reactions` | `gcp/fetchers/compute_earnings_reactions.py` | `earnings_reactions` | `gcp/earnings_reactions_brief.py`, `gcp/fetchers/fetch_av_earnings_options_backfill.py`, `scripts/backtest_playability.py` |
| `compute-spx-greeks-backfill` | `scripts/maintenance/compute_spx_greeks.py` | `etf_options_snapshots` | `gcp/build_intraday_gex.py`, `gcp/build_realtime_gex.py`, `gcp/fetchers/fetch_av_historical_options.py`, `gcp/migrate_to_gcp.py`, `gcp/options_chain_recovery.py`, `gcp/options_retention_job.py`, `gcp/premarket_brief.py`, `gcp/research/p2_build_gamma_levels.py`, `gcp/research/p7_build_multi_tf_features.py`, `gcp/research/strat_engine/breakout_meta_walk_forward.py`, `gcp/research/strat_engine/strat_data_builder.py`, `lib/agents/ranker/signals.py` (+12) |
| `db-query` | `gcp/db_query_job.py` | — (Discord / GCS / no Cloud SQL write found) | — |
| `direction-baseline` | `gcp/research/direction_program/baseline_runner.py` | — (Discord / GCS / no Cloud SQL write found) | — |
| `direction-importance` | `gcp/research/direction_program/feature_importance.py` | — (Discord / GCS / no Cloud SQL write found) | — |
| `direction-phase2` | `gcp/research/direction_program/phase2_ablation.py` | — (Discord / GCS / no Cloud SQL write found) | — |
| `direction-probe` | `gcp/research/strat_engine/strat_dir_probes.py` | — (Discord / GCS / no Cloud SQL write found) | — |
| `earnings-long-watchlist` | `gcp/earnings_long_watchlist.py` | — (Discord / GCS / no Cloud SQL write found) | — |
| `earnings-options-backfill` | `gcp/fetchers/fetch_av_earnings_options_backfill.py` | `earnings_options_snapshots` | `lib/data_loader.py`, `scripts/backtest_playability.py` |
| `earnings-reactions-brief` | `gcp/earnings_reactions_brief.py` | — (Discord / GCS / no Cloud SQL write found) | — |
| `earnings-sunday-chain` | `gcp/earnings_sunday_chain.py` | — (Discord / GCS / no Cloud SQL write found) | — |
| `earnings-sweep` | `scripts/calibrate_earnings.py` | `earnings_calibration` | `platform/api/routers/earnings.py` |
| `etf-options-retention` | `gcp/options_retention_job.py` | `etf_options_snapshots` | `gcp/build_intraday_gex.py`, `gcp/build_realtime_gex.py`, `gcp/fetchers/fetch_av_historical_options.py`, `gcp/migrate_to_gcp.py`, `gcp/options_chain_recovery.py`, `gcp/premarket_brief.py`, `gcp/research/p2_build_gamma_levels.py`, `gcp/research/p7_build_multi_tf_features.py`, `gcp/research/strat_engine/breakout_meta_walk_forward.py`, `gcp/research/strat_engine/strat_data_builder.py`, `lib/agents/ranker/signals.py`, `lib/agents/summarizers.py` (+13) |
| `fetch-alphavantage-intraday` | `gcp/fetchers/fetch_alphavantage_intraday.py` | `intraday_bar_flag_coverage`, `intraday_bar_flags`, `market_data_intraday` | `gcp/backfill_ticker.py`, `gcp/build_intraday_gex.py`, `gcp/build_realtime_gex.py`, `gcp/discord_interactions/main.py`, `gcp/fetchers/fetch_market_data.py`, `gcp/historical_signals.py`, `gcp/premarket_brief.py`, `gcp/premarket_playbook_resolver.py`, `gcp/replay_compare.py`, `gcp/replay_full_pull.py`, `gcp/research/strat_engine/breakout_meta_walk_forward.py`, `gcp/signal_monitor.py` (+14) |
| `fetch-av-options-backfill` | `gcp/fetchers/fetch_av_historical_options.py` | `etf_options_snapshots` | `gcp/build_intraday_gex.py`, `gcp/build_realtime_gex.py`, `gcp/migrate_to_gcp.py`, `gcp/options_chain_recovery.py`, `gcp/options_retention_job.py`, `gcp/premarket_brief.py`, `gcp/research/p2_build_gamma_levels.py`, `gcp/research/p7_build_multi_tf_features.py`, `gcp/research/strat_engine/breakout_meta_walk_forward.py`, `gcp/research/strat_engine/strat_data_builder.py`, `lib/agents/ranker/signals.py`, `lib/agents/summarizers.py` (+13) |
| `fetch-av-options-realtime` | `gcp/fetchers/fetch_av_realtime_options.py` | `etf_options_snapshots` | `gcp/build_intraday_gex.py`, `gcp/build_realtime_gex.py`, `gcp/fetchers/fetch_av_historical_options.py`, `gcp/migrate_to_gcp.py`, `gcp/options_chain_recovery.py`, `gcp/options_retention_job.py`, `gcp/premarket_brief.py`, `gcp/research/p2_build_gamma_levels.py`, `gcp/research/p7_build_multi_tf_features.py`, `gcp/research/strat_engine/breakout_meta_walk_forward.py`, `gcp/research/strat_engine/strat_data_builder.py`, `lib/agents/ranker/signals.py` (+14) |
| `fetch-earnings-calendar` | `scripts/fetch_earnings_calendar.py` | `earnings_calendar` | `gcp/earnings_long_watchlist.py`, `gcp/earnings_reactions_brief.py`, `gcp/fetchers/compute_earnings_reactions.py`, `gcp/fetchers/fetch_earnings_history.py`, `gcp/fetchers/fetch_insider_transactions.py`, `gcp/fetchers/fetch_market_data.py`, `gcp/fetchers/fetch_news_sentiment.py`, `gcp/fetchers/fetch_premarket_refresh.py`, `gcp/fetchers/fetch_sec_filings.py`, `gcp/premarket_brief.py`, `gcp/refresh_earnings_views.py`, `lib/agents/ranker/candidates.py` (+5) |
| `fetch-earnings-history` | `gcp/fetchers/fetch_earnings_history.py` | `earnings_history`, `market_data_daily` | `gcp/backfill_ticker.py`, `gcp/build_intraday_gex.py`, `gcp/calibrate_level_params.py`, `gcp/discord_interactions/main.py`, `gcp/fetchers/backfill_daily_indicators.py`, `gcp/fetchers/compute_earnings_reactions.py`, `gcp/fetchers/export_intraday_bars.py`, `gcp/fetchers/fetch_premarket_refresh.py`, `gcp/fetchers/fetch_watched_tickers.py`, `gcp/migrate_to_gcp.py`, `gcp/premarket_brief.py`, `gcp/premarket_playbook_resolver.py` (+24) |
| `fetch-economic-events` | `gcp/fetchers/fetch_economic_events.py` | `economic_events` | `gcp/premarket_brief.py`, `gcp/research/magnitude_engine/mag_dataset.py`, `lib/agents/ranker/candidates.py`, `lib/agents/summarizers.py`, `lib/strategies/catalyst_proximity.py`, `platform/api/routers/catalysts.py`, `scripts/audit_data_freshness.py`, `scripts/check_event_window_concentration.py` |
| `fetch-fred-rates` | `gcp/fetchers/fetch_fred_rates.py` | `daily_rates` | `lib/options_exec_backtest/runner.py`, `lib/options_greeks.py`, `scripts/audit_data_freshness.py` |
| `fetch-insider-transactions` | `gcp/fetchers/fetch_insider_transactions.py` | `insider_transactions` | `gcp/earnings_reactions_brief.py`, `lib/agents/ranker/candidates.py`, `lib/agents/ranker/signals.py`, `platform/api/routers/catalysts.py`, `scripts/backfill_watchlist_data.py` |
| `fetch-market-data` | `gcp/fetchers/fetch_market_data.py` | `market_data_daily`, `market_data_intraday` | `gcp/backfill_ticker.py`, `gcp/build_intraday_gex.py`, `gcp/build_realtime_gex.py`, `gcp/calibrate_level_params.py`, `gcp/discord_interactions/main.py`, `gcp/fetchers/backfill_daily_indicators.py`, `gcp/fetchers/compute_earnings_reactions.py`, `gcp/fetchers/export_intraday_bars.py`, `gcp/fetchers/fetch_premarket_refresh.py`, `gcp/fetchers/fetch_watched_tickers.py`, `gcp/fetchers/intraday_bar_flags.py`, `gcp/historical_signals.py` (+37) |
| `fetch-news-sentiment` | `gcp/fetchers/fetch_news_sentiment.py` | `news_sentiment` | `gcp/insight_discord_push.py`, `lib/agents/ranker/signals.py`, `lib/agents/summarizers.py`, `lib/features/experimental/news_sentiment.py`, `platform/api/routers/catalysts.py`, `scripts/backfill_watchlist_data.py` |
| `fetch-news-sentiment-earnings` | `gcp/fetchers/fetch_news_sentiment.py` | `news_sentiment` | `gcp/insight_discord_push.py`, `lib/agents/ranker/signals.py`, `lib/agents/summarizers.py`, `lib/features/experimental/news_sentiment.py`, `platform/api/routers/catalysts.py`, `scripts/backfill_watchlist_data.py` |
| `fetch-news-sentiment-topics` | `gcp/fetchers/fetch_news_sentiment.py` | `news_sentiment` | `gcp/insight_discord_push.py`, `lib/agents/ranker/signals.py`, `lib/agents/summarizers.py`, `lib/features/experimental/news_sentiment.py`, `platform/api/routers/catalysts.py`, `scripts/backfill_watchlist_data.py` |
| `fetch-premarket-refresh` | `gcp/fetchers/fetch_premarket_refresh.py` | `market_data_daily` | `gcp/backfill_ticker.py`, `gcp/build_intraday_gex.py`, `gcp/calibrate_level_params.py`, `gcp/discord_interactions/main.py`, `gcp/fetchers/backfill_daily_indicators.py`, `gcp/fetchers/compute_earnings_reactions.py`, `gcp/fetchers/fetch_watched_tickers.py`, `gcp/migrate_to_gcp.py`, `gcp/premarket_brief.py`, `gcp/premarket_playbook_resolver.py`, `gcp/refresh_earnings_views.py`, `gcp/replay_compare.py` (+22) |
| `fetch-sec-filings` | `gcp/fetchers/fetch_sec_filings.py` | `sec_filings` | `lib/agents/ranker/candidates.py`, `lib/agents/ranker/signals.py`, `lib/agents/summarizers.py`, `lib/strategies/catalyst_proximity.py`, `platform/api/routers/catalysts.py`, `scripts/backfill_watchlist_data.py` |
| `fetch-top-movers` | `gcp/fetchers/fetch_top_movers.py` | `top_movers_daily`, `top_movers_intraday` | `lib/agents/ranker/candidates.py`, `lib/agents/ranker/signals.py`, `platform/api/main.py` |
| `freshness-watchdog` | `scripts/audit_data_freshness.py` | — (Discord / GCS / no Cloud SQL write found) | — |
| `historical-signals-watchlist` | `scripts/run_historical_signals.py` | `historical_signals` | `platform/api/routers/signals.py`, `scripts/analyze_timeframe_heuristic.py`, `scripts/audit_data_freshness.py`, `scripts/backfill_timeframe_tags.py`, `scripts/signal_quality_report.py` |
| `indicator-correlation` | `gcp/indicator_correlation_job.py` | `indicator_correlation` | — |
| `insight-discord-push` | `gcp/insight_discord_push.py` | — (Discord / GCS / no Cloud SQL write found) | — |
| `insight-pipeline` | `gcp/insight_pipeline_job.py` | `insight_reports`, `insight_reports_history`, `insight_runs`, `replay`, `ticker_level_params` | `gcp/auto_refresh_top_n.py`, `gcp/discord_interactions/main.py`, `gcp/insight_discord_push.py`, `gcp/premarket_brief.py`, `gcp/replay_compare.py`, `gcp/replay_full_pull.py`, `lib/strategies/brief_bias.py`, `lib/strategies/insight_cache.py`, `platform/api/routers/insights.py`, `platform/api/routers/journal.py`, `scripts/audit_data_freshness.py`, `scripts/backfill_and_replay.py` (+2) |
| `intraday-bulk-backfill` | `gcp/fetchers/fetch_alphavantage_intraday.py` | `market_data_intraday` | `gcp/backfill_ticker.py`, `gcp/build_intraday_gex.py`, `gcp/build_realtime_gex.py`, `gcp/discord_interactions/main.py`, `gcp/fetchers/fetch_market_data.py`, `gcp/historical_signals.py`, `gcp/premarket_brief.py`, `gcp/premarket_playbook_resolver.py`, `gcp/replay_compare.py`, `gcp/research/strat_engine/breakout_meta_walk_forward.py`, `gcp/signal_monitor.py`, `gcp/signal_monitor_eod_resolver.py` (+13) |
| `magnitude-engine` | `gcp/research/magnitude_engine/mag_walk_forward.py` | — (Discord / GCS / no Cloud SQL write found) | — |
| `magnitude-inference` | `gcp/research/magnitude_engine/mag_inference.py` | — (Discord / GCS / no Cloud SQL write found) | — |
| `magnitude-recal` | `gcp/research/magnitude_engine/mag_walk_forward.py` | — (Discord / GCS / no Cloud SQL write found) | — |
| `options-exec-backtest` | `lib/options_exec_backtest/cli.py` | — (Discord / GCS / no Cloud SQL write found) | — |
| `p2-build-gamma-levels` | `gcp/research/p2_build_gamma_levels.py` | — (Discord / GCS / no Cloud SQL write found) | — |
| `param-sweep` | `scripts/run_param_sweep.py` | `exit_config_overrides`, `walk_forward_results` | — |
| `phase6-playbook` | `scripts/analysis/phase6_playbook.py` | `playbook_cards` | `platform/api/routers/playbook.py`, `scripts/audit_data_freshness.py` |
| `premarket-brief` | `gcp/premarket_brief.py` | `market_data_daily`, `premarket_analysis`, `premarket_analysis_history`, `replay`, `strat_levels` | `gcp/backfill_ticker.py`, `gcp/build_intraday_gex.py`, `gcp/calibrate_level_params.py`, `gcp/discord_interactions/main.py`, `gcp/fetchers/backfill_daily_indicators.py`, `gcp/fetchers/compute_earnings_reactions.py`, `gcp/fetchers/export_intraday_bars.py`, `gcp/fetchers/fetch_premarket_refresh.py`, `gcp/fetchers/fetch_watched_tickers.py`, `gcp/insight_discord_push.py`, `gcp/insight_pipeline_job.py`, `gcp/migrate_to_gcp.py` (+29) |
| `premarket-playbook-resolver` | `gcp/premarket_playbook_resolver.py` | `premarket_analysis` | `gcp/discord_interactions/main.py`, `gcp/premarket_brief.py`, `lib/movement_statement.py`, `lib/strategies/brief_bias.py`, `platform/api/routers/dashboard.py`, `scripts/analysis/level_study/maps.py`, `scripts/audit_data_freshness.py`, `scripts/backfill_history_tables.py`, `scripts/validation/validate_brief_accuracy.py` |
| `refresh-earnings-views` | `gcp/refresh_earnings_views.py` | `earnings_event_outcomes`, `earnings_ticker_lean`, `earnings_upcoming_with_history` | `platform/api/routers/earnings.py` |
| `regime-combo` | `gcp/regime_combo_job.py` | `regime_combo_results` | — |
| `signal-monitor` | `gcp/signal_monitor.py` | `premarket_analysis`, `signal_alerts`, `trades` | `gcp/bar_recompute.py`, `gcp/discord_interactions/main.py`, `gcp/indicator_correlation_job.py`, `gcp/premarket_brief.py`, `gcp/premarket_playbook_resolver.py`, `gcp/signal_monitor_eod_resolver.py`, `gcp/signal_quality_alarm.py`, `gcp/signal_replay.py`, `lib/agents/summarizers.py`, `lib/movement_statement.py`, `platform/api/routers/analytics.py`, `platform/api/routers/dashboard.py` (+8) |
| `signal-monitor-eod-resolver` | `gcp/signal_monitor_eod_resolver.py` | `bar_recompute_ledger`, `signal_alerts`, `trades` | `gcp/indicator_correlation_job.py`, `gcp/signal_quality_alarm.py`, `gcp/signal_replay.py`, `gcp/trade_logger.py`, `lib/agents/summarizers.py`, `lib/strategies/insight_cache.py`, `platform/api/routers/analytics.py`, `platform/api/routers/journal.py`, `scripts/analysis/per_factor_walkforward.py`, `scripts/analysis/per_ticker_calibration.py`, `scripts/analysis/verify_brief_bias.py`, `scripts/audit_data_freshness.py` |
| `signal-quality-alarm` | `gcp/signal_quality_alarm.py` | — (Discord / GCS / no Cloud SQL write found) | — |
| `signal-quality-report` | `scripts/signal_quality_report.py` | `signal_metrics` | `gcp/signal_quality_alarm.py`, `scripts/analyze_timeframe_heuristic.py`, `scripts/backfill_timeframe_tags.py` |
| `signal-replay` | `gcp/signal_replay.py` | — (Discord / GCS / no Cloud SQL write found) | — |
| `strat-engine` | `gcp/research/strat_engine/strat_data_builder.py` | — (Discord / GCS / no Cloud SQL write found) | — |
| `validate-brief` | `gcp/validate_brief_job.py` | — (Discord / GCS / no Cloud SQL write found) | — |
| `weekend-review` | `gcp/weekend_review.py` | — (Discord / GCS / no Cloud SQL write found) | — |
<!-- inventory:blast:end -->

Hand-created live jobs (no `deploy_*` function, so not in the table above): `p2-build-gamma-levels` writes `gamma_levels_eod`; the `p7*`, `p45-deep-ds`, `strat-dir-features`, `exec-backtest`, `backtest-playability` and `compare-tier-fires` jobs write research tables or GCS reports only.

---

## 7. Mermaid graph

Job → table writes (thick) and reads (thin). Full lists with `file:line` are in §2/§3.

<!-- inventory:graph:start -->
```mermaid
flowchart LR
    subgraph JOBS [Cloud Run Jobs]
        direction TB
        J_apply_schema_migrations[apply-schema-migrations]
        J_audit_brief_bias[audit-brief-bias]
        J_audit_walkforward[audit-walkforward]
        J_auto_refresh_top_n[auto-refresh-top-n]
        J_backfill_daily_indicators[backfill-daily-indicators]
        J_backfill_ticker[backfill-ticker]
        J_backtest[backtest]
        J_backtest_pipeline[backtest-pipeline]
        J_build_options_daily_features[build-options-daily-features]
        J_build_options_greeks[build-options-greeks]
        J_build_realtime_gex[build-realtime-gex]
        J_calibrate_thresholds[calibrate-thresholds]
        J_compute_earnings_reactions[compute-earnings-reactions]
        J_compute_spx_greeks_backfill[compute-spx-greeks-backfill]
        J_direction_baseline[direction-baseline]
        J_direction_phase2[direction-phase2]
        J_earnings_long_watchlist[earnings-long-watchlist]
        J_earnings_options_backfill[earnings-options-backfill]
        J_earnings_reactions_brief[earnings-reactions-brief]
        J_earnings_sweep[earnings-sweep]
        J_etf_options_retention[etf-options-retention]
        J_fetch_alphavantage_intraday[fetch-alphavantage-intraday]
        J_fetch_av_options_backfill[fetch-av-options-backfill]
        J_fetch_av_options_realtime[fetch-av-options-realtime]
        J_fetch_earnings_calendar[fetch-earnings-calendar]
        J_fetch_earnings_history[fetch-earnings-history]
        J_fetch_economic_events[fetch-economic-events]
        J_fetch_fred_rates[fetch-fred-rates]
        J_fetch_insider_transactions[fetch-insider-transactions]
        J_fetch_market_data[fetch-market-data]
        J_fetch_news_sentiment[fetch-news-sentiment]
        J_fetch_news_sentiment_earnings[fetch-news-sentiment-earnings]
        J_fetch_news_sentiment_topics[fetch-news-sentiment-topics]
        J_fetch_premarket_refresh[fetch-premarket-refresh]
        J_fetch_sec_filings[fetch-sec-filings]
        J_fetch_top_movers[fetch-top-movers]
        J_freshness_watchdog[freshness-watchdog]
        J_historical_signals_watchlist[historical-signals-watchlist]
        J_indicator_correlation[indicator-correlation]
        J_insight_discord_push[insight-discord-push]
        J_insight_pipeline[insight-pipeline]
        J_intraday_bulk_backfill[intraday-bulk-backfill]
        J_magnitude_engine[magnitude-engine]
        J_magnitude_recal[magnitude-recal]
        J_options_exec_backtest[options-exec-backtest]
        J_p2_build_gamma_levels[p2-build-gamma-levels]
        J_param_sweep[param-sweep]
        J_phase6_playbook[phase6-playbook]
        J_premarket_brief[premarket-brief]
        J_premarket_playbook_resolver[premarket-playbook-resolver]
        J_refresh_earnings_views[refresh-earnings-views]
        J_regime_combo[regime-combo]
        J_signal_monitor[signal-monitor]
        J_signal_monitor_eod_resolver[signal-monitor-eod-resolver]
        J_signal_quality_alarm[signal-quality-alarm]
        J_signal_quality_report[signal-quality-report]
        J_signal_replay[signal-replay]
        J_strat_engine[strat-engine]
        J_validate_brief[validate-brief]
        J_weekend_review[weekend-review]
    end
    subgraph TABLES [Cloud SQL tables]
        direction TB
        T_backtest_reports[(backtest_reports)]
        T_backtest_sweeps[(backtest_sweeps)]
        T_backtest_trades[(backtest_trades)]
        T_backtest_walk_forward_folds[(backtest_walk_forward_folds)]
        T_bar_recompute_ledger[(bar_recompute_ledger)]
        T_daily_rates[(daily_rates)]
        T_earnings_calendar[(earnings_calendar)]
        T_earnings_calibration[(earnings_calibration)]
        T_earnings_event_outcomes[(earnings_event_outcomes)]
        T_earnings_history[(earnings_history)]
        T_earnings_options_snapshots[(earnings_options_snapshots)]
        T_earnings_options_strategy_winners[(earnings_options_strategy_winners)]
        T_earnings_reactions[(earnings_reactions)]
        T_earnings_ticker_lean[(earnings_ticker_lean)]
        T_earnings_upcoming_with_history[(earnings_upcoming_with_history)]
        T_economic_events[(economic_events)]
        T_etf_options_daily_greeks[(etf_options_daily_greeks)]
        T_etf_options_snapshots[(etf_options_snapshots)]
        T_exit_config_overrides[(exit_config_overrides)]
        T_historical_signals[(historical_signals)]
        T_indicator_correlation[(indicator_correlation)]
        T_insider_transactions[(insider_transactions)]
        T_insight_reports[(insight_reports)]
        T_insight_reports_history[(insight_reports_history)]
        T_insight_runs[(insight_runs)]
        T_intraday_bar_flag_coverage[(intraday_bar_flag_coverage)]
        T_intraday_bar_flags[(intraday_bar_flags)]
        T_job_runs[(job_runs)]
        T_journal_entries[(journal_entries)]
        T_level_param_policy[(level_param_policy)]
        T_market_data_daily[(market_data_daily)]
        T_market_data_intraday[(market_data_intraday)]
        T_market_data_intraday_iwm[(market_data_intraday_iwm)]
        T_market_data_intraday_qqq[(market_data_intraday_qqq)]
        T_market_data_intraday_spy[(market_data_intraday_spy)]
        T_model_routing[(model_routing)]
        T_news_sentiment[(news_sentiment)]
        T_options_daily_features[(options_daily_features)]
        T_options_partition_revisions[(options_partition_revisions)]
        T_options_recovery_manifest[(options_recovery_manifest)]
        T_playbook_cards[(playbook_cards)]
        T_premarket_analysis[(premarket_analysis)]
        T_premarket_analysis_history[(premarket_analysis_history)]
        T_ranker_runs[(ranker_runs)]
        T_realtime_gex_15m[(realtime_gex_15m)]
        T_regime_combo_results[(regime_combo_results)]
        T_replay[(replay)]
        T_schema_apply_history[(schema_apply_history)]
        T_sec_filings[(sec_filings)]
        T_signal_alerts[(signal_alerts)]
        T_signal_metrics[(signal_metrics)]
        T_strat_levels[(strat_levels)]
        T_ticker_calibration[(ticker_calibration)]
        T_ticker_level_params[(ticker_level_params)]
        T_top_movers_daily[(top_movers_daily)]
        T_top_movers_intraday[(top_movers_intraday)]
        T_trades[(trades)]
        T_walk_forward_results[(walk_forward_results)]
        T_watchlist_history[(watchlist_history)]
        T_watchlist_history_origin[(watchlist_history_origin)]
        T_watchlists[(watchlists)]
    end

    J_apply_schema_migrations ==> T_schema_apply_history
    J_auto_refresh_top_n ==> T_insight_runs
    J_auto_refresh_top_n ==> T_ranker_runs
    J_backfill_daily_indicators ==> T_market_data_daily
    J_backfill_ticker ==> T_market_data_daily
    J_backfill_ticker ==> T_news_sentiment
    J_backfill_ticker ==> T_replay
    J_backfill_ticker ==> T_watchlists
    J_backtest ==> T_backtest_trades
    J_backtest_pipeline ==> T_backtest_reports
    J_backtest_pipeline ==> T_backtest_sweeps
    J_backtest_pipeline ==> T_backtest_trades
    J_build_options_daily_features ==> T_options_daily_features
    J_build_options_greeks ==> T_etf_options_daily_greeks
    J_build_realtime_gex ==> T_realtime_gex_15m
    J_calibrate_thresholds ==> T_ticker_calibration
    J_compute_earnings_reactions ==> T_earnings_reactions
    J_compute_spx_greeks_backfill ==> T_etf_options_snapshots
    J_earnings_options_backfill ==> T_earnings_options_snapshots
    J_earnings_sweep ==> T_earnings_calibration
    J_etf_options_retention ==> T_etf_options_snapshots
    J_fetch_alphavantage_intraday ==> T_intraday_bar_flag_coverage
    J_fetch_alphavantage_intraday ==> T_intraday_bar_flags
    J_fetch_alphavantage_intraday ==> T_market_data_intraday
    J_fetch_av_options_backfill ==> T_etf_options_snapshots
    J_fetch_av_options_realtime ==> T_etf_options_snapshots
    J_fetch_earnings_calendar ==> T_earnings_calendar
    J_fetch_earnings_history ==> T_earnings_history
    J_fetch_earnings_history ==> T_market_data_daily
    J_fetch_economic_events ==> T_economic_events
    J_fetch_fred_rates ==> T_daily_rates
    J_fetch_insider_transactions ==> T_insider_transactions
    J_fetch_market_data ==> T_market_data_daily
    J_fetch_market_data ==> T_market_data_intraday
    J_fetch_news_sentiment ==> T_news_sentiment
    J_fetch_news_sentiment_earnings ==> T_news_sentiment
    J_fetch_news_sentiment_topics ==> T_news_sentiment
    J_fetch_premarket_refresh ==> T_market_data_daily
    J_fetch_sec_filings ==> T_sec_filings
    J_fetch_top_movers ==> T_top_movers_daily
    J_fetch_top_movers ==> T_top_movers_intraday
    J_historical_signals_watchlist ==> T_historical_signals
    J_indicator_correlation ==> T_indicator_correlation
    J_insight_pipeline ==> T_insight_reports
    J_insight_pipeline ==> T_insight_reports_history
    J_insight_pipeline ==> T_insight_runs
    J_insight_pipeline ==> T_replay
    J_insight_pipeline ==> T_ticker_level_params
    J_intraday_bulk_backfill ==> T_market_data_intraday
    J_param_sweep ==> T_exit_config_overrides
    J_param_sweep ==> T_walk_forward_results
    J_phase6_playbook ==> T_playbook_cards
    J_premarket_brief ==> T_market_data_daily
    J_premarket_brief ==> T_premarket_analysis
    J_premarket_brief ==> T_premarket_analysis_history
    J_premarket_brief ==> T_replay
    J_premarket_brief ==> T_strat_levels
    J_premarket_playbook_resolver ==> T_premarket_analysis
    J_refresh_earnings_views ==> T_earnings_event_outcomes
    J_refresh_earnings_views ==> T_earnings_ticker_lean
    J_refresh_earnings_views ==> T_earnings_upcoming_with_history
    J_regime_combo ==> T_regime_combo_results
    J_signal_monitor ==> T_premarket_analysis
    J_signal_monitor ==> T_signal_alerts
    J_signal_monitor ==> T_trades
    J_signal_monitor_eod_resolver ==> T_bar_recompute_ledger
    J_signal_monitor_eod_resolver ==> T_signal_alerts
    J_signal_monitor_eod_resolver ==> T_trades
    J_signal_quality_report ==> T_signal_metrics

    T_schema_apply_history --> J_apply_schema_migrations
    T_signal_alerts --> J_audit_brief_bias
    T_signal_alerts --> J_audit_walkforward
    T_earnings_calendar --> J_auto_refresh_top_n
    T_earnings_history --> J_auto_refresh_top_n
    T_economic_events --> J_auto_refresh_top_n
    T_etf_options_snapshots --> J_auto_refresh_top_n
    T_insider_transactions --> J_auto_refresh_top_n
    T_insight_reports --> J_auto_refresh_top_n
    T_market_data_daily --> J_auto_refresh_top_n
    T_news_sentiment --> J_auto_refresh_top_n
    T_sec_filings --> J_auto_refresh_top_n
    T_top_movers_daily --> J_auto_refresh_top_n
    T_watchlists --> J_auto_refresh_top_n
    T_market_data_daily --> J_backfill_daily_indicators
    T_level_param_policy --> J_backfill_ticker
    T_market_data_daily --> J_backfill_ticker
    T_market_data_intraday --> J_backfill_ticker
    T_ticker_level_params --> J_backfill_ticker
    T_exit_config_overrides --> J_backtest
    T_market_data_daily --> J_backtest
    T_market_data_intraday --> J_backtest
    T_backtest_sweeps --> J_backtest_pipeline
    T_backtest_trades --> J_backtest_pipeline
    T_backtest_walk_forward_folds --> J_backtest_pipeline
    T_exit_config_overrides --> J_backtest_pipeline
    T_market_data_daily --> J_backtest_pipeline
    T_market_data_intraday --> J_backtest_pipeline
    T_etf_options_snapshots --> J_build_options_daily_features
    T_etf_options_snapshots --> J_build_options_greeks
    T_etf_options_snapshots --> J_build_realtime_gex
    T_market_data_intraday --> J_build_realtime_gex
    T_realtime_gex_15m --> J_build_realtime_gex
    T_market_data_intraday --> J_calibrate_thresholds
    T_ticker_calibration --> J_calibrate_thresholds
    T_earnings_calendar --> J_compute_earnings_reactions
    T_earnings_history --> J_compute_earnings_reactions
    T_earnings_reactions --> J_compute_earnings_reactions
    T_market_data_daily --> J_compute_earnings_reactions
    T_daily_rates --> J_compute_spx_greeks_backfill
    T_etf_options_snapshots --> J_compute_spx_greeks_backfill
    T_market_data_daily --> J_compute_spx_greeks_backfill
    T_etf_options_snapshots --> J_direction_baseline
    T_options_daily_features --> J_direction_baseline
    T_etf_options_snapshots --> J_direction_phase2
    T_options_daily_features --> J_direction_phase2
    T_earnings_calendar --> J_earnings_long_watchlist
    T_earnings_options_strategy_winners --> J_earnings_long_watchlist
    T_earnings_options_snapshots --> J_earnings_options_backfill
    T_earnings_reactions --> J_earnings_options_backfill
    T_earnings_calendar --> J_earnings_reactions_brief
    T_earnings_reactions --> J_earnings_reactions_brief
    T_insider_transactions --> J_earnings_reactions_brief
    T_earnings_options_snapshots --> J_earnings_sweep
    T_earnings_reactions --> J_earnings_sweep
    T_etf_options_snapshots --> J_etf_options_retention
    T_intraday_bar_flag_coverage --> J_fetch_alphavantage_intraday
    T_market_data_daily --> J_fetch_alphavantage_intraday
    T_market_data_intraday --> J_fetch_alphavantage_intraday
    T_watchlists --> J_fetch_alphavantage_intraday
    T_etf_options_snapshots --> J_fetch_av_options_backfill
    T_watchlists --> J_fetch_av_options_backfill
    T_earnings_calendar --> J_fetch_earnings_calendar
    T_earnings_calendar --> J_fetch_earnings_history
    T_earnings_history --> J_fetch_earnings_history
    T_market_data_daily --> J_fetch_earnings_history
    T_watchlists --> J_fetch_earnings_history
    T_earnings_calendar --> J_fetch_insider_transactions
    T_watchlists --> J_fetch_insider_transactions
    T_earnings_calendar --> J_fetch_market_data
    T_level_param_policy --> J_fetch_market_data
    T_market_data_daily --> J_fetch_market_data
    T_market_data_intraday --> J_fetch_market_data
    T_ticker_level_params --> J_fetch_market_data
    T_watchlists --> J_fetch_market_data
    T_earnings_calendar --> J_fetch_news_sentiment
    T_news_sentiment --> J_fetch_news_sentiment
    T_watchlists --> J_fetch_news_sentiment
    T_earnings_calendar --> J_fetch_news_sentiment_earnings
    T_news_sentiment --> J_fetch_news_sentiment_earnings
    T_watchlists --> J_fetch_news_sentiment_earnings
    T_earnings_calendar --> J_fetch_news_sentiment_topics
    T_news_sentiment --> J_fetch_news_sentiment_topics
    T_watchlists --> J_fetch_news_sentiment_topics
    T_earnings_calendar --> J_fetch_premarket_refresh
    T_level_param_policy --> J_fetch_premarket_refresh
    T_market_data_daily --> J_fetch_premarket_refresh
    T_ticker_level_params --> J_fetch_premarket_refresh
    T_watchlists --> J_fetch_premarket_refresh
    T_earnings_calendar --> J_fetch_sec_filings
    T_watchlists --> J_fetch_sec_filings
    T_daily_rates --> J_freshness_watchdog
    T_earnings_calendar --> J_freshness_watchdog
    T_economic_events --> J_freshness_watchdog
    T_etf_options_snapshots --> J_freshness_watchdog
    T_historical_signals --> J_freshness_watchdog
    T_insight_reports --> J_freshness_watchdog
    T_job_runs --> J_freshness_watchdog
    T_market_data_daily --> J_freshness_watchdog
    T_market_data_intraday --> J_freshness_watchdog
    T_playbook_cards --> J_freshness_watchdog
    T_premarket_analysis --> J_freshness_watchdog
    T_signal_alerts --> J_freshness_watchdog
    T_earnings_calendar --> J_historical_signals_watchlist
    T_economic_events --> J_historical_signals_watchlist
    T_exit_config_overrides --> J_historical_signals_watchlist
    T_historical_signals --> J_historical_signals_watchlist
    T_market_data_intraday --> J_historical_signals_watchlist
    T_sec_filings --> J_historical_signals_watchlist
    T_watchlists --> J_historical_signals_watchlist
    T_market_data_intraday --> J_indicator_correlation
    T_signal_alerts --> J_indicator_correlation
    T_insight_reports --> J_insight_discord_push
    T_news_sentiment --> J_insight_discord_push
    T_replay --> J_insight_discord_push
    T_daily_rates --> J_insight_pipeline
    T_earnings_calendar --> J_insight_pipeline
    T_economic_events --> J_insight_pipeline
    T_etf_options_snapshots --> J_insight_pipeline
    T_insight_reports --> J_insight_pipeline
    T_journal_entries --> J_insight_pipeline
    T_level_param_policy --> J_insight_pipeline
    T_market_data_daily --> J_insight_pipeline
    T_market_data_intraday --> J_insight_pipeline
    T_model_routing --> J_insight_pipeline
    T_news_sentiment --> J_insight_pipeline
    T_premarket_analysis --> J_insight_pipeline
    T_replay --> J_insight_pipeline
    T_sec_filings --> J_insight_pipeline
    T_ticker_level_params --> J_insight_pipeline
    T_watchlist_history --> J_insight_pipeline
    T_watchlist_history_origin --> J_insight_pipeline
    T_watchlists --> J_insight_pipeline
    T_market_data_daily --> J_intraday_bulk_backfill
    T_market_data_intraday --> J_intraday_bulk_backfill
    T_watchlists --> J_intraday_bulk_backfill
    T_economic_events --> J_magnitude_engine
    T_etf_options_snapshots --> J_magnitude_engine
    T_options_daily_features --> J_magnitude_engine
    T_etf_options_snapshots --> J_magnitude_recal
    T_options_daily_features --> J_magnitude_recal
    T_daily_rates --> J_options_exec_backtest
    T_etf_options_snapshots --> J_options_exec_backtest
    T_market_data_intraday_iwm --> J_options_exec_backtest
    T_market_data_intraday_qqq --> J_options_exec_backtest
    T_market_data_intraday_spy --> J_options_exec_backtest
    T_options_partition_revisions --> J_options_exec_backtest
    T_options_recovery_manifest --> J_options_exec_backtest
    T_daily_rates --> J_p2_build_gamma_levels
    T_etf_options_snapshots --> J_p2_build_gamma_levels
    T_exit_config_overrides --> J_param_sweep
    T_market_data_daily --> J_param_sweep
    T_market_data_intraday --> J_param_sweep
    T_market_data_intraday --> J_phase6_playbook
    T_earnings_calendar --> J_premarket_brief
    T_earnings_calibration --> J_premarket_brief
    T_earnings_reactions --> J_premarket_brief
    T_economic_events --> J_premarket_brief
    T_etf_options_snapshots --> J_premarket_brief
    T_level_param_policy --> J_premarket_brief
    T_market_data_daily --> J_premarket_brief
    T_market_data_intraday --> J_premarket_brief
    T_premarket_analysis --> J_premarket_brief
    T_replay --> J_premarket_brief
    T_ticker_calibration --> J_premarket_brief
    T_ticker_level_params --> J_premarket_brief
    T_watchlists --> J_premarket_brief
    T_level_param_policy --> J_premarket_playbook_resolver
    T_market_data_daily --> J_premarket_playbook_resolver
    T_market_data_intraday --> J_premarket_playbook_resolver
    T_premarket_analysis --> J_premarket_playbook_resolver
    T_ticker_level_params --> J_premarket_playbook_resolver
    T_earnings_calendar --> J_refresh_earnings_views
    T_earnings_event_outcomes --> J_refresh_earnings_views
    T_earnings_ticker_lean --> J_refresh_earnings_views
    T_market_data_daily --> J_refresh_earnings_views
    T_market_data_intraday --> J_regime_combo
    T_earnings_calendar --> J_signal_monitor
    T_economic_events --> J_signal_monitor
    T_exit_config_overrides --> J_signal_monitor
    T_insight_reports --> J_signal_monitor
    T_level_param_policy --> J_signal_monitor
    T_market_data_daily --> J_signal_monitor
    T_market_data_intraday --> J_signal_monitor
    T_premarket_analysis --> J_signal_monitor
    T_replay --> J_signal_monitor
    T_sec_filings --> J_signal_monitor
    T_ticker_calibration --> J_signal_monitor
    T_ticker_level_params --> J_signal_monitor
    T_trades --> J_signal_monitor
    T_watchlists --> J_signal_monitor
    T_bar_recompute_ledger --> J_signal_monitor_eod_resolver
    T_market_data_intraday --> J_signal_monitor_eod_resolver
    T_signal_alerts --> J_signal_monitor_eod_resolver
    T_trades --> J_signal_monitor_eod_resolver
    T_signal_alerts --> J_signal_quality_alarm
    T_signal_metrics --> J_signal_quality_alarm
    T_historical_signals --> J_signal_quality_report
    T_market_data_intraday --> J_signal_quality_report
    T_signal_metrics --> J_signal_quality_report
    T_signal_alerts --> J_signal_replay
    T_etf_options_snapshots --> J_strat_engine
    T_market_data_daily --> J_strat_engine
    T_market_data_intraday_iwm --> J_strat_engine
    T_market_data_intraday_qqq --> J_strat_engine
    T_market_data_intraday_spy --> J_strat_engine
    T_insight_reports --> J_validate_brief
    T_market_data_intraday --> J_validate_brief
    T_premarket_analysis --> J_validate_brief
    T_watchlists --> J_validate_brief
    T_trades --> J_weekend_review

    classDef job fill:#3B82F6,stroke:#1E40AF,color:#fff
    classDef tbl fill:#10B981,stroke:#065F46,color:#fff
    class J_apply_schema_migrations,J_audit_brief_bias,J_audit_walkforward,J_auto_refresh_top_n,J_backfill_daily_indicators,J_backfill_ticker,J_backtest,J_backtest_pipeline,J_build_options_daily_features,J_build_options_greeks,J_build_realtime_gex,J_calibrate_thresholds,J_compute_earnings_reactions,J_compute_spx_greeks_backfill,J_direction_baseline,J_direction_phase2,J_earnings_long_watchlist,J_earnings_options_backfill,J_earnings_reactions_brief,J_earnings_sweep,J_etf_options_retention,J_fetch_alphavantage_intraday,J_fetch_av_options_backfill,J_fetch_av_options_realtime,J_fetch_earnings_calendar,J_fetch_earnings_history,J_fetch_economic_events,J_fetch_fred_rates,J_fetch_insider_transactions,J_fetch_market_data,J_fetch_news_sentiment,J_fetch_news_sentiment_earnings,J_fetch_news_sentiment_topics,J_fetch_premarket_refresh,J_fetch_sec_filings,J_fetch_top_movers,J_freshness_watchdog,J_historical_signals_watchlist,J_indicator_correlation,J_insight_discord_push,J_insight_pipeline,J_intraday_bulk_backfill,J_magnitude_engine,J_magnitude_recal,J_options_exec_backtest,J_p2_build_gamma_levels,J_param_sweep,J_phase6_playbook,J_premarket_brief,J_premarket_playbook_resolver,J_refresh_earnings_views,J_regime_combo,J_signal_monitor,J_signal_monitor_eod_resolver,J_signal_quality_alarm,J_signal_quality_report,J_signal_replay,J_strat_engine,J_validate_brief,J_weekend_review job
    class T_backtest_reports,T_backtest_sweeps,T_backtest_trades,T_backtest_walk_forward_folds,T_bar_recompute_ledger,T_daily_rates,T_earnings_calendar,T_earnings_calibration,T_earnings_event_outcomes,T_earnings_history,T_earnings_options_snapshots,T_earnings_options_strategy_winners,T_earnings_reactions,T_earnings_ticker_lean,T_earnings_upcoming_with_history,T_economic_events,T_etf_options_daily_greeks,T_etf_options_snapshots,T_exit_config_overrides,T_historical_signals,T_indicator_correlation,T_insider_transactions,T_insight_reports,T_insight_reports_history,T_insight_runs,T_intraday_bar_flag_coverage,T_intraday_bar_flags,T_job_runs,T_journal_entries,T_level_param_policy,T_market_data_daily,T_market_data_intraday,T_market_data_intraday_iwm,T_market_data_intraday_qqq,T_market_data_intraday_spy,T_model_routing,T_news_sentiment,T_options_daily_features,T_options_partition_revisions,T_options_recovery_manifest,T_playbook_cards,T_premarket_analysis,T_premarket_analysis_history,T_ranker_runs,T_realtime_gex_15m,T_regime_combo_results,T_replay,T_schema_apply_history,T_sec_filings,T_signal_alerts,T_signal_metrics,T_strat_levels,T_ticker_calibration,T_ticker_level_params,T_top_movers_daily,T_top_movers_intraday,T_trades,T_walk_forward_results,T_watchlist_history,T_watchlist_history_origin,T_watchlists tbl
```
<!-- inventory:graph:end -->

Rendered from `table_refs` by `scripts/maintenance/doc_inventory.py`: thick `==>` is a write by code reachable from the job's entry module through the names it imports, thin `-->` is a read by the same scope (the attribution rule is stated under §6). Every job with at least one edge to a relation declared in `gcp/schema.sql`, and every such relation with at least one edge, appears; runtime-created relations (§1b) and the jobs whose only edges are to them are not drawn, and `gcp/database.py`'s `job_runs` bookkeeping is excluded, as in §6.

---

## 8. Notes for follow-up work

1. `strat_combo_results` and `v_etf_options_node` have no writer or reader in code — confirm nobody queries them by hand, then drop.
2. `earnings_options_snapshots` has 0 live rows but 588 MB of dead space; its only production writer is the on-demand `earnings-options-backfill`. A `VACUUM FULL` or drop is an operator call.
3. `gcp/fetchers/fetch_rss_news.py` writes `news_sentiment` but has no `deploy_*` function and no scheduler.
4. The 26 runtime-created relations are outside the schema migration path (`gcp/schema.sql` + `apply-schema-migrations`) and outside `scripts/audit_data_freshness.py`; `strat_features_levels_1m` alone is 8 GB.
5. `market_data_intraday_other` (5.7 M rows, 67 GB) is larger than the three ETF partitions combined; it holds every non-ETF ticker ever backfilled and has more index than data ([`docs/audits/COST_AUDIT_2026-09-06.md`](../../audits/COST_AUDIT_2026-09-06.md) §7).

## 9. Removed since last refresh

- 2026-09-07: the 2026-09-02 layout's "1. Table inventory" became "1. Table inventory (declared in `gcp/schema.sql`)" plus "1b. Live relations"; its "`market_data_intraday` (and partitions)" write-graph subsection became the per-table `market_data_intraday` subsection (partitions are routed by Postgres and are listed in §1 and §5 only). Every table that had a §2/§3 entry still has one.

Generated 2026-09-07; inventory blocks rendered by `scripts/maintenance/doc_inventory.py`. The audits that established this layout are in [`docs/audits/`](../../audits).
