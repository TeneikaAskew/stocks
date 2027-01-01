-- Cloud SQL (PostgreSQL 15) schema for the trading system.
--
-- Apply with the applier, not with psql:
--   ./gcp/deploy.sh apply-schema
-- In production this runs as the `apply-schema-migrations` Cloud Run Job,
-- fired by the `apply-schema-on-change` trigger on any push to main that
-- touches this file.
--
-- `python -m gcp.apply_schema` with no arguments EXITS 2 and applies
-- nothing -- an earlier version of this header named it as the canonical
-- command and was wrong (Codex P2 on `7fba374`; I documented it without
-- running it). A mutating apply must be recordable, so --revision and
-- --revision-time are required. `deploy.sh apply-schema` supplies them.
-- For a manual or recovery run, the raw form is:
--
--   python -m gcp.apply_schema \
--       --revision="$(git rev-parse HEAD)" \
--       --revision-time="$(git log -1 --format=%ct HEAD)" \
--       --revision-ancestors="$(git rev-list --max-count=100 HEAD | tr '\n' ' ')"
--
-- Only --dry-run may omit them, because it changes nothing.
--
-- `psql -f` / `gcloud sql connect < ` DO still work and are what the
-- ephemeral integration-test database uses, but they are not equivalent:
-- the `-- ATOMIC-BEGIN` / `-- ATOMIC-END` markers below are ordinary
-- comments to psql, so every statement commits on its own. The applier
-- runs each marked group in ONE transaction, and three groups in this
-- file depend on that for correctness (see the watchlist_history group
-- for the failure mode). Against a populated database, prefer the
-- applier; psql against the live instance is a fallback that silently
-- drops the grouping.

-- ─────────────────────────────────────────────────────────
-- MARKET DATA
-- ─────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS market_data_daily (
    id            BIGSERIAL PRIMARY KEY,
    ticker        VARCHAR(10)  NOT NULL,
    date          DATE         NOT NULL,
    open          DOUBLE PRECISION,
    high          DOUBLE PRECISION,
    low           DOUBLE PRECISION,
    close         DOUBLE PRECISION,
    volume        BIGINT,

    -- Moving averages (SMA from lib/indicators, period = suffix)
    ma_5          DOUBLE PRECISION,   -- SMA5
    ma_10         DOUBLE PRECISION,   -- SMA10
    ma_20         DOUBLE PRECISION,   -- SMA20
    ma_50         DOUBLE PRECISION,   -- SMA50
    sma_200       DOUBLE PRECISION,   -- SMA200 (bull/bear line)
    ema_9         DOUBLE PRECISION,
    ema_20        DOUBLE PRECISION,   -- renamed from ema_21 (ema_periods = [9,20,50])
    ema_50        DOUBLE PRECISION,

    -- Momentum
    rsi_14        DOUBLE PRECISION,
    rsi_9         DOUBLE PRECISION,
    rsi_30        DOUBLE PRECISION,
    stoch_rsi_k   DOUBLE PRECISION,
    stoch_rsi_d   DOUBLE PRECISION,
    macd          DOUBLE PRECISION,
    macd_signal   DOUBLE PRECISION,
    macd_histogram DOUBLE PRECISION,

    -- Volatility
    atr_14        DOUBLE PRECISION,
    atr_20        DOUBLE PRECISION,
    bb_upper      DOUBLE PRECISION,
    bb_lower      DOUBLE PRECISION,
    bb_width      DOUBLE PRECISION,
    bb_pct        DOUBLE PRECISION,
    volatility_20d      DOUBLE PRECISION,   -- 20-day annualised historical vol
    volatility_5d       DOUBLE PRECISION,
    high_low_spread     DOUBLE PRECISION,
    high_low_spread_pct DOUBLE PRECISION,

    -- Volume / breadth
    obv           DOUBLE PRECISION,
    rvol          DOUBLE PRECISION,

    -- Pattern
    consecutive_up      INTEGER,
    consecutive_down    INTEGER,

    -- Intraday-derived (VWAP from 1-min bars; stored as EOD value)
    vwap                DOUBLE PRECISION,
    price_vs_vwap       DOUBLE PRECISION,
    price_vs_ema9       DOUBLE PRECISION,
    price_vs_ema20      DOUBLE PRECISION,   -- renamed from price_vs_ema21

    -- Promoted 2026-05-31 vol/momentum features (daily-meaningful subset).
    -- Also added via idempotent ALTER at the end of this file for live DBs.
    realized_vol_short  DOUBLE PRECISION,
    price_vs_ema9_atr   DOUBLE PRECISION,
    price_vs_ema20_atr  DOUBLE PRECISION,
    ema_spread_atr      DOUBLE PRECISION,
    ema9_slope          DOUBLE PRECISION,
    bb_squeeze          DOUBLE PRECISION,
    rsi_divergence      DOUBLE PRECISION,

    -- Strat fields (populated by analyze_market_data)
    strat_candle        VARCHAR(10),
    strat_combo         VARCHAR(30),
    strat_setup         BOOLEAN,
    ftfc_score          DOUBLE PRECISION,
    ftfc_direction      VARCHAR(10),

    -- Split/dividend-adjusted close from AlphaVantage TIME_SERIES_DAILY_ADJUSTED
    adjusted_close      DOUBLE PRECISION,

    -- Metadata
    data_source   VARCHAR(50),
    inserted_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_market_data_daily UNIQUE (ticker, date)
);

CREATE INDEX IF NOT EXISTS idx_market_data_daily_ticker_date
    ON market_data_daily (ticker, date DESC);

-- Date-leading companion to the (ticker, date) index above. Required by
-- whole-universe, single-day queries -- i.e. any check that asks "across
-- EVERY ticker, what happened on date D" and therefore has no ticker
-- predicate to lead with. The (ticker, date DESC) index cannot serve those:
-- `date` is its second column, so a date-only WHERE degrades to a full
-- sequential scan of the table.
--
-- Added 2026-08-25 after `freshness-watchdog` began hitting its 3600s
-- task-timeout (issue #765). PR #759's enrichment-coverage check was the
-- watchdog's first date-only query; every prior check is per-ticker and
-- rides the index above, which is why the job ran 8-14 min for months and
-- then blew a 60-min cap the day that check shipped.
CREATE INDEX IF NOT EXISTS idx_market_data_daily_date
    ON market_data_daily (date);


CREATE TABLE IF NOT EXISTS market_data_intraday (
    ticker      VARCHAR(10)  NOT NULL,
    interval    VARCHAR(5)   NOT NULL DEFAULT '1min',  -- '1min','5min','15min','30min','1h'
    ts          TIMESTAMPTZ  NOT NULL,
    open        DOUBLE PRECISION,
    high        DOUBLE PRECISION,
    low         DOUBLE PRECISION,
    close       DOUBLE PRECISION,
    volume      BIGINT,
    data_source VARCHAR(50),                            -- 'alphavantage' | 'yfinance'
    inserted_at TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    PRIMARY KEY (ticker, interval, ts)
) PARTITION BY LIST (ticker);

-- Per-ticker partitions (add more as needed)
CREATE TABLE IF NOT EXISTS market_data_intraday_spy
    PARTITION OF market_data_intraday FOR VALUES IN ('SPY');
CREATE TABLE IF NOT EXISTS market_data_intraday_iwm
    PARTITION OF market_data_intraday FOR VALUES IN ('IWM');
CREATE TABLE IF NOT EXISTS market_data_intraday_qqq
    PARTITION OF market_data_intraday FOR VALUES IN ('QQQ');
CREATE TABLE IF NOT EXISTS market_data_intraday_spx
    PARTITION OF market_data_intraday FOR VALUES IN ('SPX');
CREATE TABLE IF NOT EXISTS market_data_intraday_other
    PARTITION OF market_data_intraday DEFAULT;

CREATE INDEX IF NOT EXISTS idx_market_data_intraday_lookup
    ON market_data_intraday (ticker, interval, ts DESC);


-- ─────────────────────────────────────────────────────────
-- OPTIONS DATA
-- ─────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS etf_options_snapshots (
    id                  BIGSERIAL PRIMARY KEY,
    ticker              VARCHAR(10)  NOT NULL,
    snapshot_ts         TIMESTAMPTZ  NOT NULL,
    snapshot_date       DATE         NOT NULL,
    market_session      VARCHAR(30),              -- OPEN_VOLATILE, MORNING, etc.

    -- Contract identifiers
    contract_symbol     VARCHAR(50),
    option_type         VARCHAR(5)   NOT NULL,    -- 'calls' | 'puts'
    expiration          DATE         NOT NULL,
    strike              DOUBLE PRECISION NOT NULL,
    in_the_money        BOOLEAN,

    -- Pricing
    bid                 DOUBLE PRECISION,
    ask                 DOUBLE PRECISION,
    mark                DOUBLE PRECISION,   -- (bid+ask)/2 mid price; real from AV, derived for Yahoo
    last_price          DOUBLE PRECISION,
    change              DOUBLE PRECISION,
    percent_change      DOUBLE PRECISION,

    -- Volume / OI
    volume              DOUBLE PRECISION,
    open_interest       DOUBLE PRECISION,

    -- IV
    implied_volatility  DOUBLE PRECISION,

    -- Greeks
    delta               DOUBLE PRECISION,
    gamma               DOUBLE PRECISION,
    theta               DOUBLE PRECISION,
    vega                DOUBLE PRECISION,
    rho                 DOUBLE PRECISION,

    -- Underlying at snapshot time
    underlying_price    DOUBLE PRECISION,

    -- Source: 'alphavantage' (EOD, real Greeks) | 'yahooquery' (intraday, B-S Greeks)
    data_source         VARCHAR(30),

    inserted_at         TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_etf_options_snapshot
        UNIQUE (ticker, snapshot_ts, option_type, expiration, strike)
);

-- BSM sidecar Greeks (added in prod 2026-06 by the compute-spx-greeks
-- backfill; schema.sql caught up 2026-08-26 — the columns pre-exist in
-- prod, this block is the drift fix). Written by
-- scripts/maintenance/compute_spx_greeks.py via
-- lib/options_greeks.enrich_av_chain_with_greeks for chains where the
-- vendor returns no Greeks (SPX). The original AV delta/gamma/... columns
-- above preserve vendor provenance and are never overwritten. Read by
-- lib/options_exec_backtest/iv_lookup.py; the live grid endpoint
-- (platform/api/routers/grid.py) computes the same enrichment on the fly
-- and does not depend on these stored values.
ALTER TABLE etf_options_snapshots
    ADD COLUMN IF NOT EXISTS delta_computed              DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS gamma_computed              DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS theta_computed              DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS vega_computed               DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS rho_computed                DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS implied_volatility_computed DOUBLE PRECISION;

CREATE INDEX IF NOT EXISTS idx_etf_options_ticker_date
    ON etf_options_snapshots (ticker, snapshot_date DESC);
-- Composite covering the dates endpoint's loose index scan
-- (platform/api/routers/options.py). It exists in production -- it shows up in
-- EXPLAIN as `idx_etf_options_ticker_source_date` -- but was created by hand
-- and never added here, so a database provisioned from this file did NOT have
-- it and the recursive walk fell back to heap-filtering data_source, losing
-- the guarantee that cost scales with `limit`.
--
-- data_source must be the second column: the query filters ticker AND
-- data_source for equality, then walks snapshot_date. Ordering it after
-- snapshot_date would not let the index skip Yahoo rows during the walk.
CREATE INDEX IF NOT EXISTS idx_etf_options_ticker_source_date
    ON etf_options_snapshots (ticker, data_source, snapshot_date DESC);

CREATE INDEX IF NOT EXISTS idx_etf_options_expiry
    ON etf_options_snapshots (ticker, expiration, strike);

-- Track 1 (2026-05-23): partial index on REALTIME rows only.
-- The premarket-brief gamma freshness probe needs to find "is there
-- a REALTIME row for this ticker within the last 15 days?" — without
-- this partial index the planner walks every EOD row in date order
-- looking for the rare REALTIME match (5s+ on SPY's 14k contracts/day).
-- The partial index has one entry per REALTIME row only, so the probe
-- becomes index-only and sub-100ms even at table scale.
-- See gcp/premarket_brief.py:_load_gamma_freshness and
-- docs/plans/REALTIME_OPTIONS_MULTITRACK_PLAN.md Track 1.
CREATE INDEX IF NOT EXISTS idx_etf_options_realtime
    ON etf_options_snapshots (ticker, snapshot_ts DESC)
    WHERE market_session = 'REALTIME';

-- Materialized daily options-flow features (2026-06: perf fix).
-- etf_options_snapshots grew to ~52 GB once the REALTIME intraday session
-- landed (1.19M rows/ticker/day). The daily PCR / IV-skew / ATM-IV aggregates
-- the research harness needs (one row per ticker per day) were being recomputed
-- by scanning that 52 GB table on EVERY walk-forward run — the planner won't
-- use the partial EOD index because the PCR aggregate needs `volume` (not in
-- the covering index) and the bloat skews estimates to a seq scan (~20 min for
-- the 2026 slice alone). This table pre-aggregates those values ONCE (~2,600
-- rows/ticker) so the join is a trivial indexed lookup, and it doubles as a
-- frontend-surfaceable daily options-flow series. Raw aggregate columns are
-- stored (not the derived/shifted features) so the existing
-- lib/features/experimental/options_derived.py:_compute_daily_features_sql
-- produces byte-identical features whether read from here or recomputed live.
CREATE TABLE IF NOT EXISTS options_daily_features (
    ticker         VARCHAR(10) NOT NULL,
    snapshot_date  DATE        NOT NULL,
    call_vol       DOUBLE PRECISION,   -- SUM(volume) calls (EOD AV chain)
    put_vol        DOUBLE PRECISION,   -- SUM(volume) puts
    call_oi        DOUBLE PRECISION,   -- SUM(open_interest) calls
    put_oi         DOUBLE PRECISION,   -- SUM(open_interest) puts
    iv_put25       DOUBLE PRECISION,   -- front-month 25Δ put IV
    iv_call25      DOUBLE PRECISION,   -- front-month 25Δ call IV
    atm_front_iv   DOUBLE PRECISION,   -- front-month ATM IV (avg calls+puts)
    atm_back_iv    DOUBLE PRECISION,   -- back-month ATM IV (currently NULL upstream)
    updated_at     TIMESTAMPTZ DEFAULT now(),
    PRIMARY KEY (ticker, snapshot_date)
);


-- Phase A (Heatseeker-style grid): per-snapshot per-strike per-expiration
-- aggregate. Mirrors the 1-D aggregate `lib.gamma.aggregate_by_strike` but
-- keeps the expiration dimension intact so consumers can render the 2-D
-- `strike × expiration` heatmap. CREATE OR REPLACE so re-applying the
-- schema picks up math fixes without dropping dependents.
--
-- Read pattern: usually filtered by (ticker, snapshot_ts) — uses
-- idx_etf_options_realtime for the live path and idx_etf_options_ticker_date
-- for the historical path.
--
-- Sign convention (matches lib.gamma):
--   net_gamma = call_gamma×OI − put_gamma×OI
--   net_vega  = call_vega×OI  − put_vega×OI
--   GEX/VEX dollar conversion stays in the Python layer so callers
--   share one source of truth for the multipliers; this view exposes
--   only the raw aggregates.
--
-- See docs/plans/HEATSEEKER_STYLE_GAMMA_PLAN.md §4.1 for the design.
CREATE OR REPLACE VIEW v_etf_options_node AS
SELECT
    ticker,
    snapshot_ts,
    snapshot_date,
    market_session,
    expiration,
    strike,
    -- Net (calls add, puts subtract) — same sign convention as lib.gamma.
    SUM(
        CASE
            WHEN option_type = 'calls'
                THEN COALESCE(gamma, 0) * COALESCE(open_interest, 0)
            WHEN option_type = 'puts'
                THEN -COALESCE(gamma, 0) * COALESCE(open_interest, 0)
            ELSE 0
        END
    )                                                                AS net_gamma,
    SUM(
        CASE
            WHEN option_type = 'calls'
                THEN COALESCE(vega, 0) * COALESCE(open_interest, 0)
            WHEN option_type = 'puts'
                THEN -COALESCE(vega, 0) * COALESCE(open_interest, 0)
            ELSE 0
        END
    )                                                                AS net_vega,
    -- Per-side gamma×OI (unsigned, so the dollar-conversion layer can
    -- decide whether to subtract puts).
    SUM(CASE WHEN option_type = 'calls'
             THEN COALESCE(gamma, 0) * COALESCE(open_interest, 0) ELSE 0 END) AS call_gamma_oi,
    SUM(CASE WHEN option_type = 'puts'
             THEN COALESCE(gamma, 0) * COALESCE(open_interest, 0) ELSE 0 END) AS put_gamma_oi,
    SUM(CASE WHEN option_type = 'calls'
             THEN COALESCE(vega, 0)  * COALESCE(open_interest, 0) ELSE 0 END) AS call_vega_oi,
    SUM(CASE WHEN option_type = 'puts'
             THEN COALESCE(vega, 0)  * COALESCE(open_interest, 0) ELSE 0 END) AS put_vega_oi,
    -- OI / volume context.
    SUM(CASE WHEN option_type = 'calls' THEN COALESCE(open_interest, 0) ELSE 0 END) AS call_oi,
    SUM(CASE WHEN option_type = 'puts'  THEN COALESCE(open_interest, 0) ELSE 0 END) AS put_oi,
    SUM(CASE WHEN option_type = 'calls' THEN COALESCE(volume, 0) ELSE 0 END)        AS call_volume,
    SUM(CASE WHEN option_type = 'puts'  THEN COALESCE(volume, 0) ELSE 0 END)        AS put_volume
FROM etf_options_snapshots
WHERE data_source = 'alphavantage'
GROUP BY ticker, snapshot_ts, snapshot_date, market_session, expiration, strike;


-- Materialized DAILY directional-greek aggregates (one row per ticker × EOD
-- day). RULE 0 (NON-NEGOTIABLE): the per-experiment flow-direction feature
-- loader MUST NOT re-aggregate the ~14M-row etf_options_snapshots table — doing
-- so re-scans millions of REALTIME rows per run and starves the shared DB (the
-- 2026-06-05 incident: 5 concurrent runs, 100-900s/year-chunk). This table is
-- computed ONCE by the build-options-greeks Cloud Run Job (backfill) and
-- appended incrementally after each EOD options fetch, so experiments read
-- ~250 rows/yr/ticker instantly.
--
-- Dealer sign convention (matches lib/features/flow_direction.py, consistent
-- with lib.gamma total_vex = -(call+put)): dealer = OPPOSITE of net-long
-- customer book, so every aggregate is negated:
--   dex           = -SUM(delta·OI)                       (all contracts)
--   short_dte_dex = -SUM(delta·OI) WHERE dte<=2          (0-2DTE charm-pin slice)
--   vanna/charm    = -SUM(greek_contract·OI)             (near-term band only;
--                    dte 0-60, |delta|<=0.95 — deep wings carry ~0 net 2nd-order)
CREATE TABLE IF NOT EXISTS etf_options_daily_greeks (
    ticker          VARCHAR(10)      NOT NULL,
    snapshot_date   DATE             NOT NULL,
    dex             DOUBLE PRECISION,   -- dealer delta exposure, all contracts
    short_dte_dex   DOUBLE PRECISION,   -- dex restricted to 0-2DTE
    total_oi        DOUBLE PRECISION,   -- SUM(OI), scale-free normaliser
    vanna           DOUBLE PRECISION,   -- net dealer vanna (near-term band)
    charm           DOUBLE PRECISION,   -- net dealer charm (near-term band)
    n_contracts     INTEGER,            -- contracts in the vanna/charm band
    computed_at     TIMESTAMPTZ      NOT NULL DEFAULT NOW(),
    PRIMARY KEY (ticker, snapshot_date)
);

-- Partial COVERING index so the builder's EOD-AV aggregation is index-only and
-- never touches the REALTIME rows (the bulk of the table). Without it the
-- planner walks every REALTIME contract for the ticker/date before applying the
-- EOD filter.
--
-- NOT created here: on this ~14M-row table a transactional CREATE INDEX locks
-- the table and exceeds the statement timeout, and apply_schema.py runs every
-- statement inside engine.begin() (a transaction) so CREATE INDEX CONCURRENTLY
-- is illegal here too. It is therefore built OUT-OF-BAND, idempotently and
-- without a long lock, via:
--     gcloud run jobs execute build-options-greeks --region us-east1 --wait \
--       --args="-m,gcp.build_options_daily_greeks,--build-index"
-- which opens an AUTOCOMMIT connection and runs:
--     CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_etf_options_eod_agg
--         ON etf_options_snapshots (ticker, snapshot_date)
--         INCLUDE (delta, open_interest, expiration, implied_volatility,
--                  option_type, strike)
--         WHERE market_session = 'EOD' AND data_source = 'alphavantage';


-- Materialized per-15m-bucket intraday order-flow imbalance (OFI). Built ONCE
-- per ticker by the build-intraday-flow Job from the ~2M-row/ticker 1-min
-- market_data_intraday; experiments read this (~6.5k rows/yr) via
-- lib.features.intraday_flow.add_intraflow_features (Rule 0). The raw signed-
-- volume aggregates are stored; the joiner derives ofi_norm / ofi_3bar /
-- cvd_intraday. ts is the UTC bar-OPEN timestamp, aligned to the strat_features
-- 15m grid (a 15-min floor of the 1-min ts).
CREATE TABLE IF NOT EXISTS intraday_flow_15m (
    ticker      VARCHAR(10)  NOT NULL,
    ts          TIMESTAMPTZ  NOT NULL,   -- 15m bar-open (UTC), strat grid
    signed_vol  DOUBLE PRECISION,        -- Σ tick-rule sign · 1-min volume
    tot_vol     DOUBLE PRECISION,        -- Σ 1-min volume in the bucket
    up_vol      DOUBLE PRECISION,        -- Σ volume on up-tick minutes
    dn_vol      DOUBLE PRECISION,        -- Σ volume on down-tick minutes
    n_min       INTEGER,                 -- # 1-min bars in the bucket
    computed_at TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    PRIMARY KEY (ticker, ts)
);


-- Materialized per-15m-bucket RECONSTRUCTED intraday dealer GEX/DEX. Built per
-- ticker by the build-intraday-gex Job by walking the prior-day (T-1) EOD option
-- chain forward to each intraday spot (delta-gamma re-curve; see
-- lib/features/intraday_gex.py for the math + frozen-OI/IV assumptions).
-- Experiments read this (~6.5k rows/yr) via add_intragex_features (Rule 0: no
-- per-run scan of the ~14M-row etf_options_snapshots). ts is the UTC 15m bar-open
-- aligned to the strat_features grid. Raw aggregates stored; the joiner derives
-- dist_to_flip_pct / gex_per_oi / dex_per_oi (all scale-free).
CREATE TABLE IF NOT EXISTS intraday_gex_15m (
    ticker      VARCHAR(10)  NOT NULL,
    ts          TIMESTAMPTZ  NOT NULL,   -- 15m bar-open (UTC), strat grid
    total_gex   DOUBLE PRECISION,        -- NetΓ · spot² · GEX_MULTIPLIER
    total_dex   DOUBLE PRECISION,        -- (A + B·(spot−S_eod)) · spot  (re-curved)
    total_oi    DOUBLE PRECISION,        -- Σ open interest in the T-1 chain
    gamma_flip  DOUBLE PRECISION,        -- cumulative-GEX zero-cross (per-day)
    spot        DOUBLE PRECISION,        -- 15m bucket underlying close
    computed_at TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    PRIMARY KEY (ticker, ts)
);


-- Materialized per-15m-bucket REAL intraday dealer GEX/DEX from the
-- av-options-realtime feed (actual intraday greeks; market_session='REALTIME',
-- live since 2026-05-23). Same shape/conventions as intraday_gex_15m but the
-- source is real captured greeks, not the EOD re-curve — short history, exact.
-- Built daily by the build-realtime-gex Job so the real-intraday-DEX lead can be
-- walk-forward tested as the window lengthens. Read via add_realgex_features.
CREATE TABLE IF NOT EXISTS realtime_gex_15m (
    ticker      VARCHAR(10)  NOT NULL,
    ts          TIMESTAMPTZ  NOT NULL,   -- 15m bar-open (UTC), strat grid
    total_gex   DOUBLE PRECISION,        -- NetΓ(real) · spot² · GEX_MULTIPLIER
    total_dex   DOUBLE PRECISION,        -- Σ(δ·OI)(real) · 100 · spot
    total_oi    DOUBLE PRECISION,        -- Σ open interest (real intraday)
    gamma_flip  DOUBLE PRECISION,        -- cumulative-GEX zero-cross
    spot        DOUBLE PRECISION,        -- 15m bucket underlying close
    computed_at TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    PRIMARY KEY (ticker, ts)
);


CREATE TABLE IF NOT EXISTS earnings_options_snapshots (
    id                  BIGSERIAL PRIMARY KEY,
    symbol              VARCHAR(10)  NOT NULL,
    snapshot_ts         TIMESTAMPTZ  NOT NULL,
    snapshot_date       DATE         NOT NULL,

    -- Contract identifiers
    contract_symbol     VARCHAR(50),
    option_type         VARCHAR(5)   NOT NULL,    -- 'calls' | 'puts'
    expiration          DATE         NOT NULL,
    strike              DOUBLE PRECISION NOT NULL,
    in_the_money        BOOLEAN,
    contract_size       VARCHAR(20),

    -- Pricing
    bid                 DOUBLE PRECISION,
    ask                 DOUBLE PRECISION,
    last_price          DOUBLE PRECISION,
    change              DOUBLE PRECISION,
    percent_change      DOUBLE PRECISION,
    last_trade_date     TIMESTAMPTZ,

    -- Volume / OI
    volume              DOUBLE PRECISION,
    open_interest       DOUBLE PRECISION,

    -- IV
    implied_volatility  DOUBLE PRECISION,

    -- Greeks
    delta               DOUBLE PRECISION,
    gamma               DOUBLE PRECISION,
    theta               DOUBLE PRECISION,
    vega                DOUBLE PRECISION,
    rho                 DOUBLE PRECISION,

    -- Underlying at snapshot time
    underlying_price    DOUBLE PRECISION,
    data_source         VARCHAR(30) DEFAULT 'daily_eod',

    inserted_at         TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_earnings_options_snapshot
        UNIQUE (symbol, snapshot_ts, option_type, expiration, strike)
);

CREATE INDEX IF NOT EXISTS idx_earnings_options_symbol_date
    ON earnings_options_snapshots (symbol, snapshot_date DESC);


-- ─────────────────────────────────────────────────────────
-- DAILY RATES (FRED-sourced macro inputs for BSM Greeks)
-- ─────────────────────────────────────────────────────────
-- Populated by gcp.fetchers.fetch_fred_rates. Used by
-- lib.options_greeks.get_rate_and_yield to look up the risk-free
-- rate (DGS3MO 3-month Treasury) and dividend yield per snapshot
-- date so historical backfills don't all share one constant.
-- The fetcher writes the FRED DGS3MO series; sp500_div_yld is a
-- configurable constant (FRED doesn't publish a clean S&P 500
-- dividend-yield series).

CREATE TABLE IF NOT EXISTS daily_rates (
    date           DATE PRIMARY KEY,
    dgs3mo         DOUBLE PRECISION,
    sp500_div_yld  DOUBLE PRECISION,
    fetched_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_daily_rates_date
    ON daily_rates (date DESC);


-- ─────────────────────────────────────────────────────────
-- ARCHIVE TABLES (Yahoo Finance legacy data)
-- ─────────────────────────────────────────────────────────
-- Yahoo data was moved here when the system cut over to AlphaVantage.
-- Production tables should only contain data_source = 'alphavantage'.
-- Archive tables preserve legacy rows (data_source IS NULL or in
-- yfinance/yahoo/yahooquery) for forensics and historical comparison.
-- Structure mirrors the source table via CREATE TABLE ... (LIKE src INCLUDING ...).
-- Populated + maintained by scripts/archive_yahoo_data.py.

CREATE TABLE IF NOT EXISTS archive_yahoo_market_data_daily
    (LIKE market_data_daily INCLUDING ALL);

CREATE TABLE IF NOT EXISTS archive_yahoo_market_data_intraday
    (LIKE market_data_intraday INCLUDING DEFAULTS INCLUDING CONSTRAINTS);

CREATE TABLE IF NOT EXISTS archive_yahoo_etf_options_snapshots
    (LIKE etf_options_snapshots INCLUDING ALL);

CREATE TABLE IF NOT EXISTS archive_yahoo_earnings_options_snapshots
    (LIKE earnings_options_snapshots INCLUDING ALL);


-- ─────────────────────────────────────────────────────────
-- EARNINGS CALENDAR (strategy-level, one row per ticker/date/strategy)
-- Separate from earnings_options_snapshots which stores per-contract
-- options chain data at a different granularity.
-- ─────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS earnings_calendar (
    id                  BIGSERIAL PRIMARY KEY,

    -- Calendar / identity
    ticker              VARCHAR(10)  NOT NULL,
    earnings_date       DATE         NOT NULL,
    company_name        VARCHAR(200),
    earnings_time       VARCHAR(30),           -- 'premarket', 'postmarket', etc.
    eps_estimate        DOUBLE PRECISION,
    market_cap          DOUBLE PRECISION,
    sector              VARCHAR(100),
    has_options         BOOLEAN,
    expected_move       DOUBLE PRECISION,

    -- Strategy pick (EW-specific; empty string for UW rows)
    strategy            VARCHAR(50) NOT NULL DEFAULT '',
    strike              DOUBLE PRECISION,
    expiration          DATE,
    premium             DOUBLE PRECISION,
    score               DOUBLE PRECISION,

    -- Source tracking
    data_source         VARCHAR(30) NOT NULL,  -- 'alphavantage' | 'unusual_whales' | 'earnings_whispers'
    fetched_at          TIMESTAMPTZ,

    -- AlphaVantage date-of-truth (from SEC filings). Original source-reported
    -- earnings_date is preserved; this column adds AV's date for cross-reference.
    -- For AV rows this equals earnings_date. For EW/UW rows it is populated when
    -- the same ticker exists in the AV fetch, else NULL.
    av_earnings_date    DATE,

    -- Hit / performance tracking (backfilled post-earnings)
    strike_hit          JSONB,                 -- array of 6 price ratios (day 0-5)
    hit_date            DATE,
    max_favorable       JSONB,                 -- per-day max favorable moves
    min_unfavorable     JSONB,                 -- per-day min unfavorable moves

    -- Daily price checks (stock price at each day post-earnings)
    day0_check          DOUBLE PRECISION,
    day1_check          DOUBLE PRECISION,
    day2_check          DOUBLE PRECISION,
    day3_check          DOUBLE PRECISION,
    day4_check          DOUBLE PRECISION,
    day5_check          DOUBLE PRECISION,

    -- Result
    exp_result          DOUBLE PRECISION,      -- price at expiration
    risk_reward         DOUBLE PRECISION,

    -- Technical indicators at hit (JSONB arrays, one value per day 0-5)
    hit_rsi             JSONB,
    hit_sma20           JSONB,
    hit_sma50           JSONB,
    hit_ema9            JSONB,
    hit_ema21           JSONB,
    hit_vwap            JSONB,
    hit_rvol            JSONB,
    hit_atr             JSONB,
    hit_price_vs_sma20  JSONB,
    hit_price_vs_vwap   JSONB,

    -- Daily OHLC + volume (JSONB array of {o, h, l, c, v} objects)
    ohlc_volume         JSONB,

    -- Metadata
    inserted_at         TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_earnings_calendar
        UNIQUE (ticker, earnings_date, strategy, data_source)
);

CREATE INDEX IF NOT EXISTS idx_earnings_calendar_ticker_date
    ON earnings_calendar (ticker, earnings_date DESC);
CREATE INDEX IF NOT EXISTS idx_earnings_calendar_date
    ON earnings_calendar (earnings_date DESC);
CREATE INDEX IF NOT EXISTS idx_earnings_calendar_source
    ON earnings_calendar (data_source, earnings_date DESC);

-- ── UW liquidity / quality enrichments (added 2026-04-26) ──────────────────
-- Idempotent ALTERs so existing deployments pick these up without a rebuild.
-- Populated by the UnusualWhales path in scripts/fetch_earnings_calendar.py;
-- AV-only and EW-only rows leave them NULL, which is fine for ranking
-- (sort uses NULLS LAST) and for the brief's within-tier ordering.
ALTER TABLE earnings_calendar
    ADD COLUMN IF NOT EXISTS is_s_p_500          BOOLEAN,
    ADD COLUMN IF NOT EXISTS stock_volume        BIGINT,
    ADD COLUMN IF NOT EXISTS options_volume      BIGINT,           -- call_vol + put_vol
    ADD COLUMN IF NOT EXISTS open_interest       BIGINT,           -- UW: oi
    ADD COLUMN IF NOT EXISTS rv_1d_last_12q      DOUBLE PRECISION, -- realized vol over last 12 quarters
    ADD COLUMN IF NOT EXISTS last_1d_reactions   JSONB,            -- array of past 1-day post-earnings moves
    -- Beat/miss enrichment (added 2026-04-30) — populated by the Yahoo
    -- Calendars TAS rows after a company reports. Lets the brief render
    -- "EPS 0.44 → 0.41 ❌ miss (-6.8%)" inline so traders see the
    -- expectation delta alongside the pre-market gap reaction.
    ADD COLUMN IF NOT EXISTS eps_actual          DOUBLE PRECISION, -- Yahoo: Reported EPS
    ADD COLUMN IF NOT EXISTS eps_surprise_pct    DOUBLE PRECISION, -- Yahoo: Surprise(%)
    -- EW strike verdict (added 2026-04-30) — populated by
    -- evaluate_ew_strikes.py once the pick's scoring session (#1151) closes.
    -- The brief renders "Q-1: HIT in 5m, held 142m, day +1.2%" inline
    -- so traders can judge whether a HIT was a tradeable sustained move
    -- or a fakeout, and whether it ran with or against the day's tape.
    ADD COLUMN IF NOT EXISTS ew_high_on_day      DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS ew_low_on_day       DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS ew_close_on_day     DOUBLE PRECISION,
    -- HIT (long-call/long-put strike was crossed intraday)
    -- MISS (strike never touched)
    -- KEPT (covered-call strike held below at close)
    -- ASSIGNED (covered-call strike crossed above by close)
    ADD COLUMN IF NOT EXISTS ew_strike_verdict   VARCHAR(16),
    -- Signed % vs strike: + for above, − for below. Sign convention is
    -- direction-agnostic so the brief can display "HIT +14.6%" or
    -- "MISS -10.1%" without needing the verdict to interpret it.
    ADD COLUMN IF NOT EXISTS ew_strike_move_pct  DOUBLE PRECISION,
    -- Time-to-hit in minutes from the scoring session's first bar
    -- to the first bar that crossed strike in the strategy's direction.
    -- A small number means the move happened on the open print; large
    -- numbers mean late-session move. NULL when verdict = MISS.
    ADD COLUMN IF NOT EXISTS ew_minutes_to_hit   INTEGER,
    -- Total minutes during regular session that the underlying was
    -- on the profitable side of strike (above for long calls / spreads,
    -- below for long puts). Distinguishes "5-minute fakeout" from
    -- "sustained intraday momentum".
    ADD COLUMN IF NOT EXISTS ew_minutes_in_zone  INTEGER,
    -- The session's directional bias: signed open-to-close %. Lets the
    -- brief show "HIT in 5m, day -2.1%" — strike got hit on a counter-
    -- trend pop that immediately faded. Positive = bullish day.
    ADD COLUMN IF NOT EXISTS ew_day_change_pct   DOUBLE PRECISION;

CREATE INDEX IF NOT EXISTS idx_earnings_calendar_sp500_date
    ON earnings_calendar (earnings_date DESC, is_s_p_500 DESC NULLS LAST);

-- ─────────────────────────────────────────────────────────
-- HELPER: set_updated_at() — generic BEFORE UPDATE trigger fn.
-- Defined here, ahead of its first use, so a single-pass apply
-- of this file (psql -f schema.sql -v ON_ERROR_STOP=1) succeeds.
-- Shared by trg_earnings_calendar_updated, trg_market_data_daily_updated,
-- and the other trg_*_updated triggers further down this file.
-- ─────────────────────────────────────────────────────────
CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_earnings_calendar_updated ON earnings_calendar;
CREATE TRIGGER trg_earnings_calendar_updated
    BEFORE UPDATE ON earnings_calendar
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();


-- ─────────────────────────────────────────────────────────
-- EARNINGS HISTORY (AlphaVantage EARNINGS endpoint, per-ticker)
-- Backward-looking quarterly EPS history, separate from the
-- forward-looking earnings_calendar table. Used by the ranker to
-- compute historical post-earnings reaction stats (avg T+1 move,
-- direction consistency, surprise vs. price reaction correlation).
-- ─────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS earnings_history (
    id                  BIGSERIAL PRIMARY KEY,
    ticker              VARCHAR(10)  NOT NULL,
    fiscal_date_ending  DATE         NOT NULL,
    reported_date       DATE,
    reported_eps        DOUBLE PRECISION,
    estimated_eps       DOUBLE PRECISION,
    surprise            DOUBLE PRECISION,
    surprise_pct        DOUBLE PRECISION,
    inserted_at         TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_earnings_history UNIQUE (ticker, fiscal_date_ending)
);

CREATE INDEX IF NOT EXISTS idx_earnings_history_ticker_reported
    ON earnings_history (ticker, reported_date DESC NULLS LAST);

CREATE INDEX IF NOT EXISTS idx_earnings_history_reported
    ON earnings_history (reported_date DESC NULLS LAST);

-- Per-quarter report timing (added 2026-04-30) — populated from AV
-- EARNINGS endpoint's `reportTime` field ('pre-market' | 'post-market').
-- AV is occasionally wrong (e.g. NVDA 2026-02-25 was reported as
-- 'pre-market' but actually released after-hours). The
-- yahoo_report_time column (added 2026-05-01) is the validation
-- source: derived from yfinance.Calendars Event Start Date in ET
-- (>= 16:00 = post-market; <= 09:30 = pre-market). The
-- earnings_reactions populator prefers yahoo_report_time over
-- report_time when both are present.
ALTER TABLE earnings_history
    ADD COLUMN IF NOT EXISTS report_time         VARCHAR(20),
    ADD COLUMN IF NOT EXISTS yahoo_report_time   VARCHAR(20);


-- ─────────────────────────────────────────────────────────
-- EARNINGS REACTIONS (per-quarter post-earnings reaction profile)
-- One row per (ticker, fiscal_date_ending). Joins earnings_history
-- with market_data_daily to compute timing-aware reaction stats:
-- pre-earnings drift, reaction-day gap, intraday range, multi-horizon
-- sustain, direction consistency, reversal flag. Populated by
-- gcp/fetchers/compute_earnings_reactions.py (Phase 1 deliverable).
--
-- The brief reads aggregated 12Q stats from this table to rank
-- tomorrow's reporters by playability_score.
-- ─────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS earnings_reactions (
    id                          BIGSERIAL PRIMARY KEY,
    ticker                      VARCHAR(10)  NOT NULL,
    fiscal_date_ending          DATE         NOT NULL,
    reported_date               DATE         NOT NULL,

    -- Timing (canonical source: earnings_history.report_time)
    daily_path_v1              JSONB,           -- versioned daily closing-path evidence; NULL is unqualified
    reaction_basis              VARCHAR(3),     -- 'AMC' or 'BMO'

    -- EPS context (denormalized from earnings_history for query speed)
    reported_eps                DOUBLE PRECISION,
    estimated_eps               DOUBLE PRECISION,
    surprise_pct                DOUBLE PRECISION,

    -- Pre-earnings drift (D-10 → D-1)
    d_minus_10_close            DOUBLE PRECISION,
    d_minus_1_close             DOUBLE PRECISION,
    pre_earnings_drift_10d_pct  DOUBLE PRECISION,    -- (D-1 close - D-10 close) / D-10 close × 100

    -- Finer-grained pre-earnings horizons (added 2026-05-14 — symmetric
    -- with sustain_3d/5d/10d post-earnings). Used by the pre-drift
    -- pipeline to surface tickers that consistently run UP or fade DOWN
    -- in the days leading into a print.
    d_minus_5_close             DOUBLE PRECISION,
    d_minus_3_close             DOUBLE PRECISION,
    d_minus_2_close             DOUBLE PRECISION,
    drift_3d_pct                DOUBLE PRECISION,    -- (D-1 close - D-3 close) / D-3 close × 100
    drift_5d_pct                DOUBLE PRECISION,    -- (D-1 close - D-5 close) / D-5 close × 100
    -- Behavioral flags (mirror direction_consistent_5d / is_reversal_5d).
    pre_drift_consistent_5d     BOOLEAN,            -- sign(drift_5d_pct) == sign(drift_3d_pct) AND |drift_5d_pct| >= 1.0
    pre_drift_reverses_into_gap BOOLEAN,            -- sign(drift_5d_pct) != sign(reaction_gap_pct) — known only post-event, useful for backtests
    -- Intraday range over the pre-earnings window (symmetric with the post-
    -- earnings max_high_*d_pct / min_low_*d_pct columns). Anchored at the
    -- START of each window (D-N close), so a positive max_high_pre_5d_pct
    -- means the stock printed at least one intraday high N% above where it
    -- closed 5 trading days before the report. Catches the "ran and gave
    -- back" pattern that pure close-to-close drift misses.
    max_high_pre_3d_pct         DOUBLE PRECISION,   -- (MAX(high) in D-3..D-1  - D-3 close)  / D-3 close  × 100
    min_low_pre_3d_pct          DOUBLE PRECISION,   -- (MIN(low)  in D-3..D-1  - D-3 close)  / D-3 close  × 100
    max_high_pre_5d_pct         DOUBLE PRECISION,
    min_low_pre_5d_pct          DOUBLE PRECISION,
    max_high_pre_10d_pct        DOUBLE PRECISION,
    min_low_pre_10d_pct         DOUBLE PRECISION,

    -- Report day (D)
    d_open                      DOUBLE PRECISION,
    d_high                      DOUBLE PRECISION,
    d_low                       DOUBLE PRECISION,
    d_close                     DOUBLE PRECISION,
    pre_report_gap_pct          DOUBLE PRECISION,    -- (D open - D-1 close) / D-1 close × 100

    -- Day after (D+1)
    d_plus_1_open               DOUBLE PRECISION,
    d_plus_1_high               DOUBLE PRECISION,
    d_plus_1_low                DOUBLE PRECISION,
    d_plus_1_close              DOUBLE PRECISION,
    post_gap_pct                DOUBLE PRECISION,    -- (D+1 open - D close) / D close × 100

    -- Timing-aware reaction (THE column the score uses)
    -- For BMO: equals pre_report_gap_pct (D open vs D-1 close)
    -- For AMC: equals post_gap_pct (D+1 open vs D close)
    reaction_gap_pct            DOUBLE PRECISION,
    reaction_anchor_price       DOUBLE PRECISION,    -- D close (BMO) or D+1 open (AMC)
    reaction_max_run_pct        DOUBLE PRECISION,    -- max(high - open) / open on reaction day
    reaction_max_drawdown_pct   DOUBLE PRECISION,    -- min(low - open) / open on reaction day

    -- Multi-horizon sustain (anchored at reaction_anchor_price)
    d_plus_3_close              DOUBLE PRECISION,
    sustain_3d_pct              DOUBLE PRECISION,
    d_plus_5_close              DOUBLE PRECISION,
    sustain_5d_pct              DOUBLE PRECISION,
    d_plus_10_close             DOUBLE PRECISION,
    sustain_10d_pct             DOUBLE PRECISION,

    -- Computed flags
    direction_consistent_5d     BOOLEAN,            -- sign(reaction_gap) == sign(sustain_5d)
    is_reversal_5d              BOOLEAN,            -- sign flip + |sustain_5d| >= 0.5*|reaction_gap|

    -- Provenance
    inserted_at                 TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at                  TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_earnings_reactions UNIQUE (ticker, fiscal_date_ending),
    CONSTRAINT ck_earnings_reactions_basis
        CHECK (reaction_basis IS NULL OR reaction_basis IN ('AMC', 'BMO'))
);

ALTER TABLE earnings_reactions ADD COLUMN IF NOT EXISTS daily_path_v1 JSONB;

CREATE INDEX IF NOT EXISTS idx_earnings_reactions_ticker_reported
    ON earnings_reactions (ticker, reported_date DESC);

CREATE INDEX IF NOT EXISTS idx_earnings_reactions_reported
    ON earnings_reactions (reported_date DESC);

-- ATR context around earnings (added 2026-05-04, refined same day).
-- The first cut (atr_14_d_minus_1 / atr_14_d / day_range_in_atr_units)
-- always picked D as the reaction day, which is wrong for AMC reports —
-- AMC reports drop AFTER D's close, so the reaction trades on D+1.
-- That made every AMC name (the majority) show ~2× ATR ranges when
-- third-party analytics show 6×. Replaced with timing-aware columns:
--
--   pre_report_atr  = ATR through the last full bar BEFORE the reaction
--                     (D-1 for BMO, D for AMC). The "going-in" volatility
--                     regime — the natural denominator for sizing.
--   post_report_atr = ATR through the reaction day (D for BMO, D+1 for
--                     AMC). Includes the spike; delta vs pre is a
--                     regime-shift signal.
--   reaction_day_range = high - low on the reaction-day bar.
--   reaction_day_range_in_atr_units = reaction_day_range / pre_report_atr.
--
-- Computed in compute_earnings_reactions.py from the existing
-- market_data_daily window — pure-join, no extra API calls.
ALTER TABLE earnings_reactions
    ADD COLUMN IF NOT EXISTS pre_report_atr                    DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS pre_report_atr_pct                DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS post_report_atr                   DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS reaction_day_range                DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS reaction_day_range_in_atr_units   DOUBLE PRECISION;

-- Drop the buggy first-cut columns. No downstream consumers — they were
-- added the same day in the same PR and only my SQL UPDATE populated
-- them. Safer to drop now while the surface area is small than to leave
-- them lurking with wrong values.
ALTER TABLE earnings_reactions
    DROP COLUMN IF EXISTS atr_14_d_minus_1,
    DROP COLUMN IF EXISTS atr_pct_d_minus_1,
    DROP COLUMN IF EXISTS atr_14_d,
    DROP COLUMN IF EXISTS day_range_in_atr_units;

-- Best-exit / worst-drawdown over the swing window (added 2026-05-04).
-- The sustain_*_pct columns above use the CLOSE on day N — but a swing
-- trader can exit at any point during the hold window. These give the
-- actual high/low touched, expressed as % vs reaction_anchor_price
-- (the same anchor the sustain columns use). Bounded by the same
-- anomaly threshold so stock-split artifacts don't poison the values.
ALTER TABLE earnings_reactions
    ADD COLUMN IF NOT EXISTS max_high_3d_pct  DOUBLE PRECISION,    -- best UP exit within 3 trading days
    ADD COLUMN IF NOT EXISTS min_low_3d_pct   DOUBLE PRECISION,    -- worst drawdown within 3 trading days
    ADD COLUMN IF NOT EXISTS max_high_5d_pct  DOUBLE PRECISION,    -- best UP exit within 5 trading days
    ADD COLUMN IF NOT EXISTS min_low_5d_pct   DOUBLE PRECISION,    -- worst drawdown within 5 trading days
    ADD COLUMN IF NOT EXISTS max_high_10d_pct DOUBLE PRECISION,    -- best UP exit within 10 trading days
    ADD COLUMN IF NOT EXISTS min_low_10d_pct  DOUBLE PRECISION;    -- worst drawdown within 10 trading days


-- Pre-earnings drift (D-5/D-3/D-2) — added 2026-05-14 to feed the
-- pre-drift analysis pipeline (symmetric with post-earnings sustain_3d/
-- 5d/10d). Live migration is idempotent; next compute-earnings-reactions
-- run with --force --scope=full populates every historical row.
ALTER TABLE earnings_reactions
    ADD COLUMN IF NOT EXISTS d_minus_5_close             DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS d_minus_3_close             DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS d_minus_2_close             DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS drift_3d_pct                DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS drift_5d_pct                DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS pre_drift_consistent_5d     BOOLEAN,
    ADD COLUMN IF NOT EXISTS pre_drift_reverses_into_gap BOOLEAN,
    -- Intraday high/low over pre-earnings window (symmetric with post-
    -- earnings max_high_*d_pct / min_low_*d_pct). Anchored at D-N close.
    ADD COLUMN IF NOT EXISTS max_high_pre_3d_pct         DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS min_low_pre_3d_pct          DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS max_high_pre_5d_pct         DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS min_low_pre_5d_pct          DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS max_high_pre_10d_pct        DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS min_low_pre_10d_pct         DOUBLE PRECISION;


-- ─────────────────────────────────────────────────────────
-- SEC EDGAR FILINGS (8-K material events, 10-Q/10-K, etc.)
-- Free real-time material-event catalyst stream. Each row is one
-- form filing per (cik, accession_number). The `items` array holds
-- 8-K item codes (e.g. ['1.01','7.01']) — used by the ranker's
-- catalyst signal to detect M&A (1.01), exec changes (5.02), etc.
-- ─────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS sec_filings (
    id                  BIGSERIAL PRIMARY KEY,
    ticker              VARCHAR(10),               -- nullable: not every CIK has a public ticker
    cik                 VARCHAR(20)   NOT NULL,
    accession_number    VARCHAR(30)   NOT NULL,
    form                VARCHAR(20)   NOT NULL,    -- '8-K', '10-Q', '10-K', etc.
    filing_date         DATE          NOT NULL,
    report_date         DATE,                       -- event date (often == filing_date)
    items               TEXT[],                     -- 8-K item codes
    primary_doc         VARCHAR(200),
    inserted_at         TIMESTAMPTZ   NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_sec_filings UNIQUE (cik, accession_number)
);

CREATE INDEX IF NOT EXISTS idx_sec_filings_ticker_date
    ON sec_filings (ticker, filing_date DESC);

CREATE INDEX IF NOT EXISTS idx_sec_filings_form_date
    ON sec_filings (form, filing_date DESC);

CREATE INDEX IF NOT EXISTS idx_sec_filings_items
    ON sec_filings USING GIN (items);


-- ─────────────────────────────────────────────────────────
-- INSIDER TRANSACTIONS (AlphaVantage INSIDER_TRANSACTIONS endpoint)
-- Form 4 filings: every officer/director/10%-owner buy or sell.
-- The ranker derives a "cluster" signal from these (3+ insiders in
-- 30 days, single insider >$1M, etc.) — strong directional tell on
-- single names.
-- ─────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS insider_transactions (
    id                  BIGSERIAL PRIMARY KEY,
    ticker              VARCHAR(10)  NOT NULL,
    transaction_date    DATE         NOT NULL,
    executive           VARCHAR(200),
    title               VARCHAR(200),
    transaction_type    VARCHAR(20),     -- 'A' = acquired (buy), 'D' = disposed (sell)
    shares              DOUBLE PRECISION,
    share_price         DOUBLE PRECISION,
    transaction_value   DOUBLE PRECISION, -- shares × share_price (computed)
    inserted_at         TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    -- Same insider can have multiple same-day transactions at different prices;
    -- include the type so we can distinguish a partial sell from a partial buy.
    CONSTRAINT uq_insider_transactions
        UNIQUE (ticker, transaction_date, executive, transaction_type, shares, share_price)
);

CREATE INDEX IF NOT EXISTS idx_insider_transactions_ticker_date
    ON insider_transactions (ticker, transaction_date DESC);


-- ─────────────────────────────────────────────────────────
-- TOP MOVERS (AlphaVantage TOP_GAINERS_LOSERS, daily snapshot)
-- ─────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS top_movers_daily (
    id                BIGSERIAL PRIMARY KEY,
    snapshot_date     DATE         NOT NULL,
    ticker            VARCHAR(10)  NOT NULL,
    category          VARCHAR(20)  NOT NULL,  -- 'top_gainers' | 'top_losers' | 'most_active'
    rank              INTEGER,
    price             DOUBLE PRECISION,
    change_amount     DOUBLE PRECISION,
    change_pct        DOUBLE PRECISION,
    volume            BIGINT,
    inserted_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_top_movers_daily UNIQUE (snapshot_date, ticker, category)
);

CREATE INDEX IF NOT EXISTS idx_top_movers_date_category
    ON top_movers_daily (snapshot_date DESC, category);


-- ─────────────────────────────────────────────────────────
-- TOP MOVERS INTRADAY (AlphaVantage TOP_GAINERS_LOSERS, hourly
-- most_actively_traded snapshot — feeds the most-active marquee bar)
-- ─────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS top_movers_intraday (
    id            BIGSERIAL PRIMARY KEY,
    snapshot_ts   TIMESTAMPTZ  NOT NULL,           -- true UTC, set once per job run
    snapshot_date DATE         NOT NULL,           -- ET trading date of the snapshot
    rank          SMALLINT     NOT NULL,           -- 1..20 position in the most-active list
    ticker        VARCHAR(10)  NOT NULL,
    price         DOUBLE PRECISION,
    change_amount DOUBLE PRECISION,
    change_pct    DOUBLE PRECISION,
    volume        BIGINT,
    inserted_at   TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_top_movers_intraday UNIQUE (snapshot_ts, ticker)
);
CREATE INDEX IF NOT EXISTS idx_top_movers_intraday_date
    ON top_movers_intraday (snapshot_date DESC, snapshot_ts DESC);


-- ─────────────────────────────────────────────────────────
-- RANKER AUDIT
-- One row per call to lib.agents.ranker.rank_tickers. Captures inputs
-- (weights, candidate count) and outputs (ranked list with full score
-- breakdown) so any past ranking decision is reproducible without
-- having to re-run the SQL signals.
-- ─────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS ranker_runs (
    id                 UUID         PRIMARY KEY,
    run_at             TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    candidate_count    INTEGER      NOT NULL,
    excluded_count     INTEGER      NOT NULL,
    weights_used       JSONB        NOT NULL,
    results            JSONB        NOT NULL,    -- the ranked list with breakdowns
    duration_ms        INTEGER
);

CREATE INDEX IF NOT EXISTS idx_ranker_runs_run_at
    ON ranker_runs (run_at DESC);


-- ─────────────────────────────────────────────────────────
-- SIGNALS & TRADES
-- ─────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS signal_alerts (
    id                  BIGSERIAL PRIMARY KEY,
    ticker              VARCHAR(10)  NOT NULL,
    alert_ts            TIMESTAMPTZ  NOT NULL,
    alert_date          DATE         NOT NULL,
    direction           VARCHAR(4)   NOT NULL,   -- 'CALL' | 'PUT'

    -- Scoring
    base_score          DOUBLE PRECISION,
    strat_bonus         DOUBLE PRECISION,
    total_score         DOUBLE PRECISION,
    strength_label      VARCHAR(20),
    position_size       DOUBLE PRECISION,

    -- Price context
    price_at_signal     DOUBLE PRECISION,
    target_price        DOUBLE PRECISION,
    time_stop_minutes   INTEGER,

    -- Indicators at signal time
    rsi                 DOUBLE PRECISION,
    rvol                DOUBLE PRECISION,

    -- ORB levels
    orb_5m_high         DOUBLE PRECISION,
    orb_5m_low          DOUBLE PRECISION,
    orb_15m_high        DOUBLE PRECISION,
    orb_15m_low         DOUBLE PRECISION,

    -- Conditions list (JSON array)
    conditions_met      JSONB,

    inserted_at         TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_signal_alerts_ticker_date
    ON signal_alerts (ticker, alert_date DESC);

-- gcp/signal_monitor.py and scripts/replay_signal_monitor.py upsert on
-- (ticker, alert_ts) (ON CONFLICT). Production has carried this as
-- `uq_signal_alerts` (pg_indexes, measured 2026-09-07) but schema.sql never
-- declared it, so a fresh apply (the integration-tests Postgres) had no key
-- for the ON CONFLICT to land on: the uq_trades shape (#722) a second time.
-- IF NOT EXISTS makes this a no-op in production.
CREATE UNIQUE INDEX IF NOT EXISTS uq_signal_alerts
    ON signal_alerts (ticker, alert_ts);

-- v2 strat refactor: record which Strat level a signal broke (PDH, PDL, PWH, ...).
ALTER TABLE signal_alerts
    ADD COLUMN IF NOT EXISTS level_broken VARCHAR(20);

-- Phase 1.6 — strategy-agreement payload.
-- When momentum + mean_reversion both fire on the same bar AND target the
-- same direction, that's a high-conviction "stacked" signal. We record the
-- agreement payload (which strategies fired, their directions, base_scores,
-- and a composite score that boosts agreement) here so downstream consumers
-- (Discord embed sort, post-mortem queries) can surface stacked signals.
-- Shape when populated:
--   {
--     "agree": true,
--     "strategies":      ["momentum", "mean_reversion"],
--     "directions":      ["CALL", "CALL"],
--     "base_scores":     [4.0, 3.0],
--     "conditions_met":  [
--       ["rsi_thrust_3", "rvol_recent_20", "atr_expansion"],
--       ["consecutive_down", "rsi_oversold_zone", "below_vwap"]
--     ],
--     "composite_score": 5.0
--   }
-- NULL when only one strategy fired (the common case).
-- Per-leg conditions_met added Track D / G.P3.4 so post-mortems can
-- answer "which conditions did momentum hit when stacked with mean-
-- reversion" without joining back to per-strategy tables. Order of
-- inner arrays matches `strategies`.
--
-- Empirical rate (Track D audit 2026-05-08, § 6 / G.P2.9):
-- 17 stacked alerts of 782 fires = 2.2% (per-ticker 1.4-3.2%; QQQ
-- highest). The pre-Phase-0.7.x estimate of ~21% in
-- docs/plans/SIGNAL_QUALITY_TEST_PLAN.md is stale — momentum's gate
-- tightened over subsequent phases, lowering fires without a
-- corresponding schema-doc update.
ALTER TABLE signal_alerts
    ADD COLUMN IF NOT EXISTS strategy_agreement JSONB;


CREATE TABLE IF NOT EXISTS trades (
    id              BIGSERIAL PRIMARY KEY,
    ticker          VARCHAR(10)  NOT NULL,
    direction       VARCHAR(4)   NOT NULL,   -- 'CALL' | 'PUT'
    entry_time      TIMESTAMPTZ,
    entry_price     DOUBLE PRECISION,
    exit_time       TIMESTAMPTZ,
    exit_price      DOUBLE PRECISION,
    exit_reason     VARCHAR(50),
    signal_strength DOUBLE PRECISION,
    total_score     DOUBLE PRECISION,
    position_size   DOUBLE PRECISION,
    return_pct      DOUBLE PRECISION,
    conditions_met  JSONB,
    strat_combo     VARCHAR(30),
    ftfc_score      DOUBLE PRECISION,
    trade_date      DATE,
    inserted_at     TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    -- trade_logger / migrate_to_gcp upsert on (ticker, entry_time) —
    -- production has carried this constraint (as `uq_trades`) since the
    -- upsert shipped, but schema.sql never declared it, so a fresh apply
    -- (e.g. the integration-tests ephemeral Postgres) diverged and the
    -- ON CONFLICT key had nothing to land on (#722).
    CONSTRAINT uq_trades UNIQUE (ticker, entry_time)
);

CREATE INDEX IF NOT EXISTS idx_trades_ticker_date
    ON trades (ticker, trade_date DESC);

-- Retrofit for pre-existing installs whose `trades` predates the inline
-- constraint above (CREATE TABLE IF NOT EXISTS skips them). Production
-- already has `uq_trades` (constraint-owned index), so IF NOT EXISTS
-- makes this a no-op there; a unique index is all ON CONFLICT needs.
CREATE UNIQUE INDEX IF NOT EXISTS uq_trades
    ON trades (ticker, entry_time);


-- ─────────────────────────────────────────────────────────
-- PLATFORM JOURNAL (user-authored manual trade log)
-- Separate from the automated pipeline `trades` table so
-- user data and pipeline data are never mixed.
-- ─────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS journal_entries (
    id              UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
    ticker          VARCHAR(10)  NOT NULL,
    direction       VARCHAR(4)   NOT NULL CHECK (direction IN ('CALL', 'PUT')),
    entry_ts        TIMESTAMPTZ  NOT NULL,
    exit_ts         TIMESTAMPTZ  NOT NULL,
    entry_price     DOUBLE PRECISION NOT NULL,
    exit_price      DOUBLE PRECISION NOT NULL,
    return_pct      DOUBLE PRECISION,   -- computed on insert by application layer
    notes           TEXT,
    user_email      TEXT,               -- owner; the journal is per-user
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- Per-user ownership: each signed-in user sees only their own trades. Added
-- via ADD COLUMN IF NOT EXISTS so existing deployments roll forward idempotently.
ALTER TABLE journal_entries ADD COLUMN IF NOT EXISTS user_email TEXT;

CREATE INDEX IF NOT EXISTS idx_journal_entries_ticker_ts
    ON journal_entries (ticker, entry_ts DESC);
CREATE INDEX IF NOT EXISTS idx_journal_entries_user_ticker_ts
    ON journal_entries (user_email, ticker, entry_ts DESC);

-- Reuse the existing set_updated_at() trigger function defined below
CREATE OR REPLACE TRIGGER set_journal_updated_at
    BEFORE UPDATE ON journal_entries
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- ── Phase 2 (2026-07): chart-marked trades unify into the journal ──────────
-- Chart trades carry TP/SL levels, an ACTIVE (un-exited) state, a source
-- discriminator, and (for replay-trainer sessions) a grouping id. Additive
-- and idempotent; exit columns become nullable because active trades have
-- no exit yet. return_pct stays NULL until a trade closes (Rule 3.7 —
-- missing is never 0).
ALTER TABLE journal_entries
    ADD COLUMN IF NOT EXISTS stop_loss   DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS tp1         DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS tp2         DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS tp3         DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS status      VARCHAR(10) NOT NULL DEFAULT 'closed',
    ADD COLUMN IF NOT EXISTS source      VARCHAR(10) NOT NULL DEFAULT 'manual',
    ADD COLUMN IF NOT EXISTS session_id  UUID;
ALTER TABLE journal_entries ALTER COLUMN exit_ts    DROP NOT NULL;
ALTER TABLE journal_entries ALTER COLUMN exit_price DROP NOT NULL;
CREATE INDEX IF NOT EXISTS idx_journal_entries_user_source
    ON journal_entries (user_email, source, entry_ts DESC);

-- Broker-import idempotency, enforced by the database rather than by a
-- read-then-write in the application.
--
-- `POST /api/journal/import/commit` reads the existing dedupe keys, then
-- inserts the ones it did not find. Those are two statements, so two
-- concurrent commits of the same CSV both read "absent" and both insert:
-- duplicate financial records, from an endpoint whose contract says
-- committing the same preview twice imports zero rows the second time.
--
-- Partial on `source LIKE 'import:%'` deliberately. A unique key over ALL
-- rows would also reject a MANUAL entry that happens to match an existing
-- one, and a user re-entering the same trade twice by hand is their
-- decision, not a bug. This closes import-vs-import; import-vs-manual is
-- still the application's pre-check, which is honest about being advisory.
--
-- The expressions match `_dedupe_key()` in the journal router, and that
-- matters more than it looks. A first version indexed the RAW columns, so the
-- database enforced a stricter notion of "same trade" than the endpoint's
-- own: `_dedupe_key` truncates the timestamp to the minute and rounds the
-- price to 4dp precisely because an imported row carries no seconds while the
-- stored row does, and float rendering differs by a few ulps. Two concurrent
-- commits of one fill therefore passed the raw index and inserted twice --
-- creating exactly the duplicate a sequential commit would have skipped, and
-- leaving the index looking like it worked.
--
-- `AT TIME ZONE 'UTC'` is load-bearing, not decoration: `date_trunc` is
-- STABLE on `timestamptz` and IMMUTABLE on `timestamp`, so without the cast
-- Postgres refuses to build the index at all. Read from the server rather
-- than assumed:
--
--   proname     args                                 provolatile
--   date_trunc  text, timestamp without time zone    i   (immutable)
--   date_trunc  text, timestamp with time zone       s   (stable)
--   round       numeric, integer                     i   (immutable)
--
-- Safe to add: the same GROUP BY over the NORMALIZED expressions returned 0
-- colliding groups on prod 2026-09-06, so no existing row violates it.
--
-- DROP first so a deployment carrying the raw-column version converges on the
-- normalized one; `IF NOT EXISTS` alone would silently keep the old
-- definition under the same name.
--
-- ATOMIC because `apply_schema.run_unit()` commits statements separately, so
-- an ungrouped pair leaves the table with NO import constraint between the
-- two: concurrent imports could insert duplicates in that window and then
-- make the CREATE fail, and a cancellation after the DROP would leave
-- production unconstrained indefinitely. Grouped, the old index stays visible
-- unless the replacement commits.
-- ATOMIC-BEGIN journal import dedupe: drop + recreate as one txn
DROP INDEX IF EXISTS uq_journal_entries_import_dedupe;
CREATE UNIQUE INDEX IF NOT EXISTS uq_journal_entries_import_dedupe
    ON journal_entries (
        user_email,
        ticker,
        direction,
        date_trunc('minute', entry_ts AT TIME ZONE 'UTC'),
        round(entry_price::numeric, 4)
    )
    WHERE source LIKE 'import:%';
-- ATOMIC-END journal import dedupe


-- ─────────────────────────────────────────────────────────
-- ANALYSIS OUTPUTS
-- ─────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS premarket_analysis (
    id                BIGSERIAL PRIMARY KEY,
    analysis_date     DATE         NOT NULL,
    ticker            VARCHAR(10)  NOT NULL,
    price             DOUBLE PRECISION,
    rsi               DOUBLE PRECISION,
    rsi_direction     VARCHAR(4),
    consecutive_up    INTEGER,
    consecutive_down  INTEGER,
    signal_status     VARCHAR(50),
    strat_candle      VARCHAR(10),
    strat_combo       VARCHAR(30),
    strat_setup       BOOLEAN,
    ftfc_score        DOUBLE PRECISION,
    ftfc_direction    VARCHAR(10),
    ftfc_labels       JSONB,
    prev_day_high     DOUBLE PRECISION,
    prev_day_low      DOUBLE PRECISION,

    -- Enriched fields (added 2026-04-12)
    change_pct        DOUBLE PRECISION,
    rvol              DOUBLE PRECISION,
    sma200            DOUBLE PRECISION,
    bb_upper          DOUBLE PRECISION,
    bb_lower          DOUBLE PRECISION,
    ema9              DOUBLE PRECISION,
    ema20             DOUBLE PRECISION,
    atr14             DOUBLE PRECISION,
    volatility_20d    DOUBLE PRECISION,
    macd_cross        VARCHAR(10),
    vol_regime        VARCHAR(10),
    above_sma200      BOOLEAN,
    stoch_rsi_k       DOUBLE PRECISION,
    stoch_rsi_d       DOUBLE PRECISION,

    -- Strat-v2 additions (PR #101 brief now writes these per-ticker).
    -- The ALTER TABLE block below also adds them for existing instances,
    -- so the canonical schema and live deployments converge.
    recommended_orb_window  VARCHAR(8),
    recommended_orb_reason  TEXT,
    playbook                TEXT,

    analysis_ts       TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_premarket_analysis UNIQUE (analysis_date, ticker)
);

-- Structured playbook decision cards — the typed source of truth that
-- /api/playbook reads, replacing the fragile regex-parse of the
-- phase6_playbook_{ticker}.md prose (a label tweak used to silently null a
-- card's avg_return). Written by scripts/analysis/phase6_playbook.py
-- (run with --write-db / PHASE6_WRITE_DB=1). One row per (ticker, card_num).
-- win_rate (fraction 0..1) and avg_return_bps are NULL — never 0 — when the
-- pattern never resolved a same-session trade (CLAUDE.md §3.7).
CREATE TABLE IF NOT EXISTS playbook_cards (
    ticker           VARCHAR(10)      NOT NULL,
    card_num         INTEGER          NOT NULL,
    name             TEXT             NOT NULL,
    direction        VARCHAR(8)       NOT NULL,   -- CALL | PUT | NEUTRAL
    description      TEXT,
    conditions       JSONB            NOT NULL DEFAULT '[]'::jsonb,
    win_rate         DOUBLE PRECISION,            -- fraction in [0,1]; NULL = unresolved
    avg_return_bps   DOUBLE PRECISION,            -- per-trade realised bps; NULL = unresolved
    sample_n         INTEGER,                     -- resolved trades backing the stats
    target_pct       VARCHAR(12),
    stop_pct         VARCHAR(12),
    avg_mfe_bps      DOUBLE PRECISION,
    avg_mae_bps      DOUBLE PRECISION,
    confidence       VARCHAR(16),                 -- Low | Moderate | Good | High
    -- Win rate / avg return BY hold window (5/15/30/60 min) so the UI can show
    -- the stat by timeframe; horizons = [{minutes, win_rate, avg_return_bps,
    -- sample_n}, ...]. best_horizon_* = the hold with the highest avg return.
    -- All price-only basis points — no costs modelled.
    horizons              JSONB        NOT NULL DEFAULT '[]'::jsonb,
    best_horizon_min      INTEGER,
    best_horizon_win_rate DOUBLE PRECISION,       -- fraction in [0,1]
    best_horizon_avg_bps  DOUBLE PRECISION,
    generated_at     TIMESTAMPTZ      NOT NULL DEFAULT NOW(),
    -- Date the cards were computed AS OF. Lets the dashboard's historical
    -- "view as of" mode read the card set knowable on a past date instead of
    -- only the current one. phase6 --as-of writes the reviewed date here; the
    -- daily run writes CURRENT_DATE.
    analysis_date    DATE             NOT NULL DEFAULT CURRENT_DATE,

    CONSTRAINT pk_playbook_cards PRIMARY KEY (ticker, card_num, analysis_date)
);

-- Migration (idempotent): date-key playbook_cards for historical "view as of".
-- Existing installs created the table with PK (ticker, card_num) and no
-- analysis_date; these statements add the column, backfill it from
-- generated_at, and swap the PK to include analysis_date. Fresh installs get
-- the final shape from the CREATE above and these are no-ops.
ALTER TABLE playbook_cards
    ADD COLUMN IF NOT EXISTS analysis_date DATE;

UPDATE playbook_cards
    SET analysis_date = generated_at::date
    WHERE analysis_date IS NULL;

ALTER TABLE playbook_cards
    ALTER COLUMN analysis_date SET DEFAULT CURRENT_DATE;
ALTER TABLE playbook_cards
    ALTER COLUMN analysis_date SET NOT NULL;

DO $$
BEGIN
    -- Swap PK to (ticker, card_num, analysis_date) only if it doesn't already
    -- include analysis_date (so re-running this migration is a no-op).
    IF EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'pk_playbook_cards'
          AND conrelid = 'playbook_cards'::regclass
    ) AND NOT EXISTS (
        SELECT 1
        FROM pg_constraint c
        JOIN pg_attribute a
          ON a.attrelid = c.conrelid AND a.attnum = ANY(c.conkey)
        WHERE c.conname = 'pk_playbook_cards'
          AND c.conrelid = 'playbook_cards'::regclass
          AND a.attname = 'analysis_date'
    ) THEN
        ALTER TABLE playbook_cards DROP CONSTRAINT pk_playbook_cards;
        ALTER TABLE playbook_cards
            ADD CONSTRAINT pk_playbook_cards
            PRIMARY KEY (ticker, card_num, analysis_date);
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS economic_events (
    id              BIGSERIAL PRIMARY KEY,
    event_date      DATE         NOT NULL,
    event_time      TIME,
    event_name      VARCHAR(200) NOT NULL,
    country         VARCHAR(10),
    importance      VARCHAR(10),    -- 'high' | 'medium' | 'low'
    actual          VARCHAR(50),
    forecast        VARCHAR(50),
    previous        VARCHAR(50),
    inserted_at     TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_economic_event UNIQUE (event_date, event_name)
);

CREATE INDEX IF NOT EXISTS idx_economic_events_date
    ON economic_events (event_date DESC);


-- set_updated_at() is defined earlier in this file (just before
-- trg_earnings_calendar_updated) so it exists ahead of its first use.
DROP TRIGGER IF EXISTS trg_market_data_daily_updated ON market_data_daily;
CREATE TRIGGER trg_market_data_daily_updated
    BEFORE UPDATE ON market_data_daily
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();


-- ─────────────────────────────────────────────────────────
-- AI INSIGHTS — multi-agent analyst pipeline
-- Tables: insight_reports, insight_runs, model_routing
-- Plus pgvector extension and journal_entries.embedding column
-- for reflection memory.
-- ─────────────────────────────────────────────────────────

-- pgvector extension. On Cloud SQL PG15 this requires the
-- `cloudsql.enable_pgvector` flag. Verify with:
--   psql -c "SHOW cloudsql.enable_pgvector"
-- before first apply.
CREATE EXTENSION IF NOT EXISTS vector;

-- Reflection-memory embedding on journal_entries.
-- Uses Vertex text-embedding-005 (768-dim). Backfilled via
-- scripts/backfill_journal_embeddings.py.
ALTER TABLE journal_entries
    ADD COLUMN IF NOT EXISTS embedding vector(768);

CREATE INDEX IF NOT EXISTS idx_journal_entries_embedding
    ON journal_entries USING ivfflat (embedding vector_cosine_ops)
    WITH (lists = 100);


-- Per-role provider/model routing for the agent pipeline.
-- Drives the /admin model-routing dashboard. Defaults to Vertex
-- Gemini for every role on fresh install (no new secrets required).
--
-- DORMANCY NOTE (audit 2026-05-08 G.P2.4): all 7 roles seed at the
-- same provider/model. The infrastructure (table + UI + per-role
-- /admin/routes API) supports per-role swap (e.g. analyst on cheap
-- Gemini Flash, judge on Claude Opus for harder reasoning) but no
-- production diversification has been justified yet — there's no
-- evidence the marginal cost-vs-quality trade-off is worth the
-- per-role engineering. The dashboard intentionally stays present
-- so an operator can A/B a single role (e.g. judge on Gemini 2.5
-- Pro for one week) without code changes; results would inform a
-- follow-up calibration if any role's per-call cost or output
-- quality justifies it. Until that data exists, treat this as a
-- single-model deployment by design.
CREATE TABLE IF NOT EXISTS model_routing (
    role          VARCHAR(32)  PRIMARY KEY,
    provider      VARCHAR(32)  NOT NULL,   -- 'vertex' | 'anthropic' | 'openai'
    model         VARCHAR(64)  NOT NULL,
    updated_at    TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_by    VARCHAR(64)
);

-- Seed routes consistent with the Vertex adapter's default location
-- (`global`, see lib/agents/vertex_adapter.py). gemini-2.0-flash lives
-- ONLY on regional us-east1 and would 404 against the default global
-- endpoint, so a fresh deploy must seed a model that lives on global
-- (gemini-2.5-flash, gemini-3.1-flash-lite, etc). Updated 2026-05-11.
INSERT INTO model_routing (role, provider, model) VALUES
    ('analyst',           'vertex', 'gemini-3.1-flash-lite'),
    ('bull',              'vertex', 'gemini-3.1-flash-lite'),
    ('bear',              'vertex', 'gemini-3.1-flash-lite'),
    ('judge',             'vertex', 'gemini-3.1-flash-lite'),
    ('trader',            'vertex', 'gemini-3.1-flash-lite'),
    ('risk',              'vertex', 'gemini-3.1-flash-lite'),
    ('portfolio_manager', 'vertex', 'gemini-3.1-flash-lite')
ON CONFLICT (role) DO NOTHING;

DROP TRIGGER IF EXISTS trg_model_routing_updated ON model_routing;
CREATE TRIGGER trg_model_routing_updated
    BEFORE UPDATE ON model_routing
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();


-- Cached InsightReport rows. One row per (ticker, as_of). `as_of` is
-- a full timestamp so the daily scheduled run and intra-day on-demand
-- runs coexist; "latest" reads sort DESC.
CREATE TABLE IF NOT EXISTS insight_reports (
    id              UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
    ticker          VARCHAR(10)  NOT NULL,
    as_of           TIMESTAMPTZ  NOT NULL,
    report          JSONB        NOT NULL,
    model_versions  JSONB        NOT NULL,
    cost_usd        NUMERIC(10,4),
    -- Per-role USD cost breakdown (e.g. {"analyst:market": 0.0021,
    -- "judge": 0.0008, ...}). Sum of values equals cost_usd within
    -- rounding. Lets dashboards answer "which role is most expensive?"
    -- without re-running the pipeline. Audit 2026-05-08 G.P3.2.
    per_role_cost   JSONB,
    latency_ms      INTEGER,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_insight_reports_ticker_asof UNIQUE (ticker, as_of)
);

-- Migration for existing instances. apply_schema.py is idempotent so
-- this no-ops on fresh installs after the table CREATE above.
ALTER TABLE insight_reports
    ADD COLUMN IF NOT EXISTS per_role_cost JSONB;

CREATE INDEX IF NOT EXISTS idx_insight_reports_ticker_asof
    ON insight_reports (ticker, as_of DESC);

-- GIN index so the history view can filter by direction/conviction
-- inside the JSONB report without full scans.
CREATE INDEX IF NOT EXISTS idx_insight_reports_report_gin
    ON insight_reports USING GIN (report jsonb_path_ops);


-- Durable run-state table for async pipeline execution.
-- The refresh endpoint inserts a `queued` row and enqueues a Cloud
-- Tasks message; the Cloud Run job flips status as it runs.
-- FastAPI BackgroundTasks is only used for local-dev mode.
CREATE TABLE IF NOT EXISTS insight_runs (
    id              UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
    ticker          VARCHAR(10)  NOT NULL,
    status          VARCHAR(16)  NOT NULL DEFAULT 'queued'
                    CHECK (status IN ('queued','running','done','failed')),
    trigger         VARCHAR(16)  NOT NULL DEFAULT 'on_demand'
                    CHECK (trigger IN ('on_demand','scheduled','local_dev','manual_batch')),
    started_at      TIMESTAMPTZ,
    finished_at     TIMESTAMPTZ,
    error           TEXT,
    report_id       UUID REFERENCES insight_reports(id) ON DELETE SET NULL,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_insight_runs_ticker_created
    ON insight_runs (ticker, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_insight_runs_status
    ON insight_runs (status, created_at DESC);

-- Migration: extend insight_runs.trigger CHECK to allow 'manual_batch'
-- (introduced by the batch-guard PR #106 to distinguish ad-hoc gcloud
-- run executions from the daily 8:45 cron). Idempotent — DROP + ADD
-- so re-running schema.sql converges existing instances.
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM pg_constraint
         WHERE conname = 'insight_runs_trigger_check'
    ) THEN
        ALTER TABLE insight_runs
            DROP CONSTRAINT insight_runs_trigger_check;
    END IF;
    ALTER TABLE insight_runs
        ADD CONSTRAINT insight_runs_trigger_check
        CHECK (trigger IN ('on_demand','scheduled','local_dev','manual_batch'));
END $$;


-- ─────────────────────────────────────────────────────────
-- NEWS SENTIMENT (AlphaVantage NEWS_SENTIMENT endpoint)
-- ─────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS news_sentiment (
    id                       BIGSERIAL    PRIMARY KEY,
    ticker                   VARCHAR(10)  NOT NULL,
    published_ts             TIMESTAMPTZ  NOT NULL,
    title                    TEXT,
    url                      TEXT,
    summary                  TEXT,
    sentiment_score          DOUBLE PRECISION,   -- per-ticker (ticker_sentiment_score)
    relevance_score          DOUBLE PRECISION,   -- per-ticker
    overall_sentiment_score  DOUBLE PRECISION,   -- article-level
    overall_sentiment_label  VARCHAR(20),        -- Bullish/Bearish/Neutral/etc.
    topics                   TEXT[],             -- AV catalyst topics
    source                   VARCHAR(100),
    inserted_at              TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_news UNIQUE (ticker, published_ts, url)
);

CREATE INDEX IF NOT EXISTS idx_news_sentiment_ticker_ts
    ON news_sentiment (ticker, published_ts DESC);

-- Live migration for existing deployments: add the topics + overall
-- sentiment columns introduced alongside the multi-ticker capture
-- rebuild of fetch_news_sentiment.py. Idempotent. Must run BEFORE the
-- GIN index below, because pre-existing deployments lack `topics`.
ALTER TABLE news_sentiment
    ADD COLUMN IF NOT EXISTS overall_sentiment_score DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS overall_sentiment_label VARCHAR(20),
    ADD COLUMN IF NOT EXISTS topics TEXT[];

-- GIN index for fast `topics @> ARRAY['mergers_and_acquisitions']` lookups.
CREATE INDEX IF NOT EXISTS idx_news_sentiment_topics
    ON news_sentiment USING GIN (topics);


-- ============================================================================
-- STRAT_LEVELS — long table of horizontal price markers per ticker per as_of.
-- Populated by lib.strat_levels.persist_level_map(). Used by the premarket
-- brief and signal_monitor for trigger / stop / target rendering.
-- ============================================================================
CREATE TABLE IF NOT EXISTS strat_levels (
    ticker         VARCHAR(10)               NOT NULL,
    as_of          TIMESTAMPTZ               NOT NULL,
    level_name     VARCHAR(50)               NOT NULL,
    price          NUMERIC(12,4)             NOT NULL,
    timeframe      VARCHAR(8),
    level_type     VARCHAR(20),
    -- VARCHAR(16) accommodates the longest Strat classification value
    -- 'Failed_2U' / 'Failed_2D' (9 chars) plus headroom. Original
    -- VARCHAR(8) caused IWM persists to fail with 22001 (string truncation)
    -- while SPY/QQQ persisted because they didn't trigger Failed_2 paths.
    strat_class    VARCHAR(16),
    is_current     BOOLEAN     DEFAULT FALSE,
    period_label   VARCHAR(40),
    -- 2026-05-10 source-data freshness tag. The latest
    -- `market_data_daily.date` used to compute this level. Lets readers
    -- (signal_monitor, brief, downstream analytics) verify the levels
    -- aren't built off stale fetcher data BEFORE acting on them.
    -- Pre-fix the 5/6 brief silently wrote levels computed from
    -- 4/27-latched data into rows stamped as_of=5/6 — every
    -- consumer trusted them. The persist_level_map writer also
    -- now refuses to write when (today - source_data_as_of) >
    -- max_age_days (default 2), so staleness fails fast at write
    -- time instead of polluting downstream consumers.
    source_data_as_of TIMESTAMPTZ,
    inserted_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (ticker, as_of, level_name)
);

-- 2026-05-10 — additive migration for the source_data_as_of column on
-- existing deploys (the CREATE TABLE clause above is a no-op when the
-- table exists). Without this ALTER the schema-apply script would
-- skip the column and the new persist_level_map writer would error
-- with "column does not exist".
ALTER TABLE strat_levels
    ADD COLUMN IF NOT EXISTS source_data_as_of TIMESTAMPTZ;

-- Migration: widen strat_class for existing instances. Idempotent.
DO $$
BEGIN
    -- Scoped to the current schema: replay.strat_levels (FEAT-REPLAY-001)
    -- holds a strat_class column too, and two rows would fail this subquery.
    IF (SELECT character_maximum_length
          FROM information_schema.columns
         WHERE table_schema = current_schema()
           AND table_name='strat_levels' AND column_name='strat_class') < 16 THEN
        ALTER TABLE strat_levels ALTER COLUMN strat_class TYPE VARCHAR(16);
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_strat_levels_ticker_as_of_price
    ON strat_levels (ticker, as_of, price);


-- ============================================================================
-- Forward-looking columns for Strat Quarter levels. The columns are added
-- idempotently so that when a future fetcher writes calculate_historical_levels()
-- output the table is ready. Existing rows stay NULL until backfilled.
-- ============================================================================
ALTER TABLE market_data_daily
    ADD COLUMN IF NOT EXISTS prev_quarter_high     DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS prev_quarter_low      DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS prev_quarter_open     DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS prev_quarter_close    DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS prev_quarter_hl_mid   DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS prev_quarter_oc_mid   DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS at_prev_quarter_high  SMALLINT,
    ADD COLUMN IF NOT EXISTS at_prev_quarter_low   SMALLINT,
    ADD COLUMN IF NOT EXISTS broke_prev_quarter_high SMALLINT,
    ADD COLUMN IF NOT EXISTS broke_prev_quarter_low  SMALLINT;


-- ============================================================================
-- Pre-market context (4 AM - 9:30 AM ET, computed from extended-hours bars).
-- The 4/27 brief failed because every entry zone was based on Friday's H/L
-- but Monday gapped up significantly — the brief had no signal that pre-
-- market price had already invalidated those levels. These columns let the
-- LLM analyst (and the strat_levels engine) see today's pre-market range
-- alongside the prior-day session, so triggers can be calibrated to current
-- reality instead of yesterday's close.
-- ============================================================================
ALTER TABLE market_data_daily
    ADD COLUMN IF NOT EXISTS pre_high       DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS pre_low        DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS pre_vwap       DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS pre_volume     BIGINT,
    ADD COLUMN IF NOT EXISTS gap_pct        DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS pre_range_atr  DOUBLE PRECISION;

-- FEAT-STRAT-001: premarket snapshot provenance. level_basis records when the
-- premarket bars were fetched and how many prints the snapshot filter dropped
-- (stale prior-close prints, and isolated spikes beyond the neighbouring bar
-- bodies by more than the ticker's calibrated threshold), so a level can be traced to its data. Written by
-- gcp/fetchers/fetch_premarket_refresh.py and gcp/fetchers/fetch_market_data.py
-- from lib.indicators.calculate_premarket_context. All NULLABLE; NULL means
-- not recorded (rows written before this block). Writers and readers detect
-- the columns and work without them. Idempotent.
ALTER TABLE market_data_daily
    ADD COLUMN IF NOT EXISTS pre_fetched_at             TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS pre_excluded_stale_prints  INTEGER,
    ADD COLUMN IF NOT EXISTS pre_excluded_spikes        INTEGER;

-- FEAT-STRAT-001 (per-ticker level parameters, Design 8): whether the
-- snapshot's prints were filtered with the ticker's calibrated thresholds
-- (pm_stale_print_atr, pm_spike_atr). pre_filter_status is 'ok' when both
-- were in force and the ATR was usable, else the parameter status that
-- stopped it (insufficient_history, params_unavailable, ...) or
-- atr_unavailable; the excluded counts are NULL then. pre_filter_params
-- records each threshold's value, status and effective_from, the
-- atr_basis and the ATR used. The level builder refuses a snapshot whose
-- status is not 'ok' (premarket_unfiltered). Nullable; idempotent.
ALTER TABLE market_data_daily
    ADD COLUMN IF NOT EXISTS pre_filter_status  VARCHAR(40),
    ADD COLUMN IF NOT EXISTS pre_filter_params  JSONB;

-- FEAT-STRAT-001 (per-ticker level parameters, Design 4): ATR(5) stored
-- beside atr_14 by the same nightly fetch-market-data path
-- (lib.config IndicatorConfig.atr_extra_periods, gcp.database
-- DAILY_INDICATOR_TO_SQL_COLUMN). backfill-daily-indicators heals it in its
-- short warmup class; its Sunday full sweep fills history. Nullable;
-- idempotent.
ALTER TABLE market_data_daily
    ADD COLUMN IF NOT EXISTS atr_5 DOUBLE PRECISION;


-- ============================================================================
-- Catalyst-aware ORB recommendation + Strat playbook persisted by
-- gcp/premarket_brief.py. The playbook column was missed in the original
-- PR #101 schema migration: the brief computed d['playbook'] but
-- upsert_dataframe silently filtered it out (it filters columns not in
-- the table schema), so the rich per-ticker playbook string was lost
-- on every brief run. Adding the column makes the data flow end-to-end.
-- ============================================================================
ALTER TABLE premarket_analysis
    ADD COLUMN IF NOT EXISTS recommended_orb_window VARCHAR(8),
    ADD COLUMN IF NOT EXISTS recommended_orb_reason TEXT,
    ADD COLUMN IF NOT EXISTS playbook TEXT;


-- ============================================================================
-- Track B audit (2026-05-08): data freshness + LLM commentary persistence
-- on `premarket_analysis`. W5 schema for the implementation plan in
-- docs/audit/2026-05-08/track-B-implementation-plan.md. The companion
-- columns on `premarket_analysis_history` are added inside that table's
-- CREATE TABLE definition further down (so fresh-DB applies see them at
-- CREATE time) AND in a deferred ALTER block immediately after the
-- CREATE (so existing-DB applies pick them up).
--
-- Column meanings:
--
--   data_as_of (timestamptz)
--     Per-ticker timestamp of the LAST OHLCV bar the brief used to
--     compute that row's bias / levels / RSI. Read by the W6 writer
--     from `df.iloc[-1].name` after the null-close filter at
--     gcp/premarket_brief.py:724. Lets a single SELECT answer
--     "which morning's brief was based on stale data?" — pre-W6 this
--     required a 4-table join.
--
--   data_freshness_status (varchar(20))
--     Stamp written by the W6 staleness detector. Values:
--       'fresh'            : last bar is on or after the previous
--                             NYSE session before analysis_date
--                             (weekends and NYSE holidays skipped).
--       'STALE_DAILY_DATA' : last bar older than that session (a
--                             session is missing). The W6 writer sets per-ticker
--                             status='STALE_DAILY_DATA' on data['status']
--                             so persist_to_cloud_sql skips the canonical
--                             premarket_analysis row and only writes the
--                             history row (audit trail). Track B audit
--                             G.P0.4.
--       NULL                — pre-W6 rows from before the writer landed.
--
--   llm_overview / llm_orb_explanation (text, brief-level)
--   llm_analysis / llm_playbook (text, per-ticker)
--     Gemini-generated commentary that the brief renders into Discord
--     today and discards. W7 wires the writer to persist these for
--     audit-trail replay (the four strings are non-deterministic across
--     LLM calls, but the original morning's text is locked once
--     persisted). Track G G.P2.11 / Track B audit B.11; user-confirmed
--     decision was "persist for audit trail" rather than skip.
--
-- All columns are NULL-able; pre-migration rows stay NULL until the
-- W6 / W7 writers land. Idempotent; re-runs are no-ops.
-- ============================================================================
ALTER TABLE premarket_analysis
    ADD COLUMN IF NOT EXISTS data_as_of            TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS data_freshness_status VARCHAR(20),
    ADD COLUMN IF NOT EXISTS llm_overview          TEXT,
    ADD COLUMN IF NOT EXISTS llm_orb_explanation   TEXT,
    ADD COLUMN IF NOT EXISTS llm_analysis          TEXT,
    ADD COLUMN IF NOT EXISTS llm_playbook          TEXT;


-- ─────────────────────────────────────────────────────────
-- Brief-playbook outcome tracking (added 2026-05-11)
-- ─────────────────────────────────────────────────────────
--
-- Two halves: STRUCTURED inputs (the trigger / stop / target prices the
-- brief recommended) and RESOLVED outcomes (what actually happened during
-- RTH). The brief writer fills the `*_price` / `*_name` columns at
-- generation time; the EOD resolver job fills the `*_hit_ts` / `*_pnl_*` /
-- `*_excursion_*` columns after market close by walking
-- market_data_intraday for that (date, ticker).
--
-- Pre-this-block the playbook lived only as LLM prose in the `playbook`
-- column — fine for human reading, useless for analytics. Now we can
-- answer "did 5/6 QQQ's recommended CALL trigger actually print, when did
-- it hit T1, was T3 reached, what was the EOD pnl per share / per $10k
-- notional?" via SQL.
--
-- Resolver job: gcp/premarket_playbook_resolver.py
-- Cron: 30 16 * * 1-5 America/New_York (16:30 ET, after RTH close)
-- Idempotent: re-running on the same date overwrites with the same values
ALTER TABLE premarket_analysis
    -- ── STRUCTURED inputs ────────────────────────────────────────────
    ADD COLUMN IF NOT EXISTS calls_trigger_price   DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS calls_trigger_name    VARCHAR(20),
    ADD COLUMN IF NOT EXISTS calls_stop_price      DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS calls_stop_name       VARCHAR(20),
    ADD COLUMN IF NOT EXISTS calls_t1_price        DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS calls_t2_price        DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS calls_t3_price        DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS puts_trigger_price    DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS puts_trigger_name     VARCHAR(20),
    ADD COLUMN IF NOT EXISTS puts_stop_price       DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS puts_stop_name        VARCHAR(20),
    ADD COLUMN IF NOT EXISTS puts_t1_price         DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS puts_t2_price         DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS puts_t3_price         DOUBLE PRECISION,
    -- Exits in thirds: the spaced plan targets (t1..t3 above keep the
    -- gating targets the monitor and the existing outcome read).
    ADD COLUMN IF NOT EXISTS calls_plan_t1_price   DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS calls_plan_t2_price   DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS calls_plan_t3_price   DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS puts_plan_t1_price    DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS puts_plan_t2_price    DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS puts_plan_t3_price    DOUBLE PRECISION,

    -- ── SHADOW: put leg re-anchored on the 9:31 open (audit §15.5) ───
    -- The brief anchors the playbook on the 8:31 price (yesterday's close).
    -- Re-anchoring the PUT leg on the open measured significantly better
    -- across 174 ticker-days (paired +0.126%/leg, t=+3.75; day-clustered
    -- t=+2.51, 67% positive days; last-30 +11.1 vs +1.0); the CALL leg was a
    -- wash (t=+0.17), so only puts are re-anchored. Written by signal_monitor
    -- at the first RTH bar when signal.put_reanchor_mode != 'off'. NULL means
    -- "not computed" (mode off, no level map, or no fresh level below the
    -- open) — never a fabricated price. The published puts_* columns above are
    -- untouched in 'shadow' mode; these exist so the counterfactual can be
    -- resolved on LIVE data before the published leg is allowed to move.
    ADD COLUMN IF NOT EXISTS puts_reanchor_open     DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS puts_reanchor_trigger  DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS puts_reanchor_trigger_name VARCHAR(20),
    ADD COLUMN IF NOT EXISTS puts_reanchor_stop     DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS puts_reanchor_t1       DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS puts_reanchor_t2       DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS puts_reanchor_t3       DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS puts_reanchor_at       TIMESTAMPTZ,

    -- ── RESOLVED outcomes — CALLS leg ────────────────────────────────
    ADD COLUMN IF NOT EXISTS calls_trigger_hit_ts  TIMESTAMPTZ,   -- first bar where high >= trigger
    ADD COLUMN IF NOT EXISTS calls_t1_hit_ts       TIMESTAMPTZ,   -- first bar from the trigger bar on where high >= t1: a touch, not an exit (calls_exit_reason is the exit)
    ADD COLUMN IF NOT EXISTS calls_t2_hit_ts       TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS calls_t3_hit_ts       TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS calls_stop_hit_ts     TIMESTAMPTZ,   -- after trigger, first bar where low <= stop
    ADD COLUMN IF NOT EXISTS calls_reversal_after_trigger BOOLEAN, -- True iff stop_hit_ts > trigger_hit_ts
    ADD COLUMN IF NOT EXISTS calls_time_to_t1_min  INTEGER,       -- minutes from trigger to T1
    ADD COLUMN IF NOT EXISTS calls_mae_pct         DOUBLE PRECISION, -- (trigger - min_low_after_trigger)/trigger * 100
    ADD COLUMN IF NOT EXISTS calls_mfe_pct         DOUBLE PRECISION, -- (max_high_after_trigger - trigger)/trigger * 100
    ADD COLUMN IF NOT EXISTS calls_eod_pnl_pct     DOUBLE PRECISION, -- rule cross-fill-t1-v1 (outcome_resolver_version 2026-11-11.v2): (exit - calls_fill_price)/calls_fill_price * 100, all out at the first of stop or T1 (T1 from the bar after the fill), else last RTH close; NULL unless calls_entry_status = 'filled'
    ADD COLUMN IF NOT EXISTS calls_eod_pnl_dollar  DOUBLE PRECISION, -- pct/100 * notional ($10,000 default)

    -- ── RESOLVED outcomes — PUTS leg (mirror of CALLS) ───────────────
    ADD COLUMN IF NOT EXISTS puts_trigger_hit_ts   TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS puts_t1_hit_ts        TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS puts_t2_hit_ts        TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS puts_t3_hit_ts        TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS puts_stop_hit_ts      TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS puts_reversal_after_trigger BOOLEAN,
    ADD COLUMN IF NOT EXISTS puts_time_to_t1_min   INTEGER,
    ADD COLUMN IF NOT EXISTS puts_mae_pct          DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS puts_mfe_pct          DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS puts_eod_pnl_pct      DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS puts_eod_pnl_dollar   DOUBLE PRECISION,

    -- ── Traded outcome, rule cross-fill-t1-v1 (FEAT-SIGNAL-001) ──────
    -- entry_status: 'gap_through' (the first RTH bar opened at or beyond the
    -- trigger: no entry), 'not_triggered', 'invalid_stop' (stop missing or
    -- not beyond the fill on the losing side) or 'filled'. fill_price is the
    -- trigger, or the open of a later bar that opened beyond it. exit_reason
    -- is 'stop' (at the stop, or at a later bar's open beyond it; wins a tie),
    -- 't1' (at the T1 price, only from the bar after the fill; targets at or
    -- behind the fill are skipped) or 'close' (last RTH close). Fill, exit
    -- and P&L are NULL unless entry_status = 'filled'. Rows resolved by
    -- 2026-05-11.v1 booked the last target reached from the trigger price
    -- and leave these NULL.
    ADD COLUMN IF NOT EXISTS calls_entry_status    VARCHAR(16),
    ADD COLUMN IF NOT EXISTS calls_fill_price      DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS calls_exit_reason     VARCHAR(8),
    ADD COLUMN IF NOT EXISTS puts_entry_status     VARCHAR(16),
    ADD COLUMN IF NOT EXISTS puts_fill_price       DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS puts_exit_reason      VARCHAR(8),

    -- The brief's exit plan in thirds, scored (FEAT-STRAT-001 exits spec,
    -- Design 6; outcome_resolver_version 2026-11-12.v3). Read from the row's
    -- level_basis (plan targets, stop, exit_legs, entry_cutoff_et); a v2
    -- basis falls back to the structured t1..t3 columns with the legs and
    -- cutoff of the policy in force on the session. plan_entry_status:
    -- 'entered', 'opened_through' (the first RTH bar opened at or beyond the
    -- trigger), 'late_cross' (first cross in a bar starting at or after the
    -- cutoff), 'no_cross', 'no_trigger'. plan_fill_price/_ts: the trigger, or
    -- the open of a later bar that opened beyond it (entered only). plan_r:
    -- sum over legs of (1/legs) x (exit - fill) x sign / |fill - stop|,
    -- gross; NULL unless plan_r_status = 'ok'. plan_r_status, the first that
    -- applies: 'targets_unavailable' (no plan published), 'stop_unavailable'
    -- (no stop beyond the fill), 'not_entered', 'ok'. plan_t1..t3_hit_ts:
    -- touches of the plan targets by the walk of t1_hit_ts (not exits).
    -- plan_exit: each leg's exit in order, e.g. 't1,t2,close'. A stop-less
    -- leg keeps its exits (targets or close) with plan_r NULL.
    ADD COLUMN IF NOT EXISTS calls_plan_entry_status VARCHAR(16),
    ADD COLUMN IF NOT EXISTS calls_plan_fill_price  DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS calls_plan_fill_ts     TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS calls_plan_r           DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS calls_plan_r_status    VARCHAR(24),
    ADD COLUMN IF NOT EXISTS calls_plan_t1_hit_ts   TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS calls_plan_t2_hit_ts   TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS calls_plan_t3_hit_ts   TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS calls_plan_exit        TEXT,
    ADD COLUMN IF NOT EXISTS puts_plan_entry_status VARCHAR(16),
    ADD COLUMN IF NOT EXISTS puts_plan_fill_price  DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS puts_plan_fill_ts     TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS puts_plan_r           DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS puts_plan_r_status    VARCHAR(24),
    ADD COLUMN IF NOT EXISTS puts_plan_t1_hit_ts   TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS puts_plan_t2_hit_ts   TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS puts_plan_t3_hit_ts   TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS puts_plan_exit        TEXT,

    -- ── Resolver metadata ────────────────────────────────────────────
    ADD COLUMN IF NOT EXISTS outcome_resolved_at   TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS outcome_resolver_version VARCHAR(20);

CREATE INDEX IF NOT EXISTS idx_premarket_analysis_outcome_resolved
    ON premarket_analysis(outcome_resolved_at) WHERE outcome_resolved_at IS NOT NULL;


-- ============================================================================
-- Live migration: rename premarket_analysis.strat_daily -> strat_candle.
-- The methodology doc renames every "candle classification" surface to
-- a single column name. Idempotent.
-- ============================================================================
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'premarket_analysis' AND column_name = 'strat_daily'
    ) AND NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'premarket_analysis' AND column_name = 'strat_candle'
    ) THEN
        ALTER TABLE premarket_analysis RENAME COLUMN strat_daily TO strat_candle;
    END IF;
END $$;


-- ============================================================================
-- HISTORY TABLES — append-only audit trail for brief + insight runs
-- ============================================================================
-- The current `premarket_analysis` and `insight_reports` tables UPSERT on
-- `(analysis_date, ticker)` and `(ticker, as_of)` respectively, which means
-- any same-day re-run destructively overwrites the canonical morning row.
-- These history tables capture every actual run (scheduled, manual, replay,
-- retry) so we can answer "what did the 8:30 brief actually send for AVGO
-- on 4/29?" even after a lunchtime re-run overwrote the current view.
--
-- Schema rules:
--   * Append-only INSERT (no UPSERT, no UPDATE)
--   * Mirror the column set of the parent table verbatim, plus audit metadata
--   * Idempotency for backfill via the unique-constraint over
--     `(parent_pk_columns, written_at)`
--
-- See docs/plans/MORNING_RUN_PROTECTION_PLAN.md for the rationale and the
-- two-phase rollout (this is Phase 1 — schema only, no code change).
-- ============================================================================

CREATE TABLE IF NOT EXISTS premarket_analysis_history (
    id                BIGSERIAL    PRIMARY KEY,
    -- Mirror of premarket_analysis (keep synced when that table evolves)
    analysis_date     DATE         NOT NULL,
    ticker            VARCHAR(10)  NOT NULL,
    price             DOUBLE PRECISION,
    rsi               DOUBLE PRECISION,
    rsi_direction     VARCHAR(4),
    consecutive_up    INTEGER,
    consecutive_down  INTEGER,
    signal_status     VARCHAR(50),
    strat_candle      VARCHAR(10),
    strat_combo       VARCHAR(30),
    strat_setup       BOOLEAN,
    ftfc_score        DOUBLE PRECISION,
    ftfc_direction    VARCHAR(10),
    ftfc_labels       JSONB,
    prev_day_high     DOUBLE PRECISION,
    prev_day_low      DOUBLE PRECISION,
    change_pct        DOUBLE PRECISION,
    rvol              DOUBLE PRECISION,
    sma200            DOUBLE PRECISION,
    bb_upper          DOUBLE PRECISION,
    bb_lower          DOUBLE PRECISION,
    ema9              DOUBLE PRECISION,
    ema20             DOUBLE PRECISION,
    atr14             DOUBLE PRECISION,
    volatility_20d    DOUBLE PRECISION,
    macd_cross        VARCHAR(10),
    vol_regime        VARCHAR(10),
    above_sma200      BOOLEAN,
    stoch_rsi_k       DOUBLE PRECISION,
    stoch_rsi_d       DOUBLE PRECISION,
    recommended_orb_window  VARCHAR(8),
    recommended_orb_reason  TEXT,
    playbook                TEXT,

    -- Track B audit (2026-05-08): data freshness + LLM commentary
    -- persistence. See the comment block above the
    -- `ALTER TABLE premarket_analysis ADD COLUMN data_as_of ...`
    -- migration earlier in this file for the column-by-column
    -- meaning. Adding them inline here ensures fresh-DB applies pick
    -- them up at CREATE time; the deferred ALTER block immediately
    -- after this CREATE catches existing DBs where the table already
    -- exists.
    data_as_of              TIMESTAMPTZ,
    data_freshness_status   VARCHAR(20),
    llm_overview            TEXT,
    llm_orb_explanation     TEXT,
    llm_analysis            TEXT,
    llm_playbook            TEXT,

    -- Audit metadata
    written_at        TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    run_kind          VARCHAR(20)  NOT NULL,
        -- 'scheduled' | 'manual_update' | 'manual_replay' | 'replay_refresh'
        -- 'auto_refresh' | 'backfill'
    triggered_by      VARCHAR(64),
        -- 'cloud-scheduler:premarket-brief-daily'
        -- 'discord:replay:<user_id>' | 'cli:<user>' | 'backfill-script'
    notes             TEXT,

    -- Backfill idempotency: same (date, ticker, written_at) tuple cannot
    -- duplicate. Live runs use NOW() so dupes within microseconds are
    -- effectively impossible; backfill explicitly preserves analysis_ts
    -- so re-running the backfill is a no-op.
    CONSTRAINT uq_pmah_date_ticker_written
        UNIQUE (analysis_date, ticker, written_at)
);

CREATE INDEX IF NOT EXISTS idx_pmah_date_ticker_written
    ON premarket_analysis_history (analysis_date, ticker, written_at DESC);
CREATE INDEX IF NOT EXISTS idx_pmah_run_kind
    ON premarket_analysis_history (run_kind, written_at DESC);


-- Deferred companion of the `ALTER TABLE premarket_analysis` migration
-- earlier in this file. This block has to live AFTER the CREATE TABLE
-- above because Postgres rejects ALTER on a not-yet-existing table —
-- on a fresh DB, the CREATE creates the table with the columns inline
-- and this ALTER no-ops; on an existing DB where the CREATE TABLE IF
-- NOT EXISTS sees the table and skips creation, the ALTER picks up
-- the new columns. Idempotent in both cases. Codex review on PR #335
-- caught the original placement (above the CREATE) and the move-here
-- fix is the resolution.
ALTER TABLE premarket_analysis_history
    ADD COLUMN IF NOT EXISTS data_as_of            TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS data_freshness_status VARCHAR(20),
    ADD COLUMN IF NOT EXISTS llm_overview          TEXT,
    ADD COLUMN IF NOT EXISTS llm_orb_explanation   TEXT,
    ADD COLUMN IF NOT EXISTS llm_analysis          TEXT,
    ADD COLUMN IF NOT EXISTS llm_playbook          TEXT,
    -- Mirror the brief-playbook outcome tracking columns added to
    -- premarket_analysis (2026-05-11). Without them, bulk_insert into
    -- the history table silently drops the structured fields populated
    -- by persist_to_cloud_sql, leaving the audit trail unable to
    -- reconstruct the exact triggers/stops/targets that were
    -- recommended on a given morning. Codex review on PR #444 caught
    -- this on the initial PR; mirror is additive + idempotent.
    ADD COLUMN IF NOT EXISTS calls_trigger_price   DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS calls_trigger_name    VARCHAR(20),
    ADD COLUMN IF NOT EXISTS calls_stop_price      DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS calls_stop_name       VARCHAR(20),
    ADD COLUMN IF NOT EXISTS calls_t1_price        DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS calls_t2_price        DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS calls_t3_price        DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS puts_trigger_price    DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS puts_trigger_name     VARCHAR(20),
    ADD COLUMN IF NOT EXISTS puts_stop_price       DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS puts_stop_name        VARCHAR(20),
    ADD COLUMN IF NOT EXISTS puts_t1_price         DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS puts_t2_price         DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS puts_t3_price         DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS calls_plan_t1_price   DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS calls_plan_t2_price   DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS calls_plan_t3_price   DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS puts_plan_t1_price    DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS puts_plan_t2_price    DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS puts_plan_t3_price    DOUBLE PRECISION;


-- ============================================================================
-- FEAT-STRAT-001: the level_basis snapshot written with each brief row.
-- lib.strat_levels.SessionLevels.to_basis(): rule_version, session_date,
-- built_at, last daily bar date, ATR(14), the level list, the premarket
-- snapshot with its own date, the reference, the two cleared marks and the
-- per-side candidates, picks, stops, targets, ladder and orb_only reason.
-- Nullable: rows written before this column, and every writer and reader
-- while it is absent, keep working (upsert_dataframe and
-- bulk_insert_dataframe drop unknown columns; readers fall back to
-- build_session_levels). Live readers filter run_kind = 'live'.
-- ============================================================================
ALTER TABLE premarket_analysis
    ADD COLUMN IF NOT EXISTS level_basis JSONB;
ALTER TABLE premarket_analysis_history
    ADD COLUMN IF NOT EXISTS level_basis JSONB;


-- ============================================================================
-- FEAT-STRAT-001 (per-ticker level parameters, 2026-11-08): every distance
-- the level and plan code used to hold as a literal is a per-ticker value
-- calibrated from the ticker's own bars (lib.level_calibration, written by
-- gcp/calibrate_level_params.py) and read once per run by
-- lib.strat_levels.load_level_params.
--
-- level_param_policy: one row per (param_key, effective_from). The statistic
-- (statistic_q), lookback and minimum sample of each parameter, versioned
-- like the values, so the owner changes intent with a row. Two keys are not
-- parameters: atr_basis (extra.column names the ATR column every parameter is
-- measured in and every consumer multiplies by) and calibration_universe
-- (extra.sources lists where the calibrated tickers come from).
--
-- ticker_level_params: one row per (ticker, param_key, atr_basis,
-- effective_from). value is NULL exactly when status is not ok. atr_basis is
-- part of the key, so calibrating in a new basis adds versions beside the
-- old ones and replaces none. No ticker values are seeded: the first rows
-- come from the history-mode calibration run.
-- ============================================================================
CREATE TABLE IF NOT EXISTS level_param_policy (
    param_key          VARCHAR(48)      NOT NULL,
    method_id          VARCHAR(48)      NOT NULL,
    statistic_q        DOUBLE PRECISION,
    lookback_sessions  INTEGER,
    min_sample         INTEGER,
    extra              JSONB,
    effective_from     DATE             NOT NULL,
    note               TEXT,
    created_at         TIMESTAMPTZ      DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (param_key, effective_from)
);

CREATE TABLE IF NOT EXISTS ticker_level_params (
    ticker                 VARCHAR(10)      NOT NULL,
    param_key              VARCHAR(48)      NOT NULL,
    value                  DOUBLE PRECISION,
    status                 VARCHAR(32)      NOT NULL
        CHECK (status IN ('ok', 'insufficient_history', 'input_unavailable', 'no_positive_target')),
    atr_basis              VARCHAR(16)      NOT NULL,
    method_id              VARCHAR(48),
    policy_effective_from  DATE,
    sample_n               INTEGER,
    input_from             DATE,
    input_to               DATE,
    effective_from         DATE             NOT NULL,
    run_id                 UUID,
    source                 VARCHAR(16)
        CHECK (source IN ('nightly', 'history', 'on_demand')),
    calibrated_at          TIMESTAMPTZ,
    CHECK ((status = 'ok') = (value IS NOT NULL)),
    PRIMARY KEY (ticker, param_key, atr_basis, effective_from)
);

CREATE INDEX IF NOT EXISTS idx_ticker_level_params_in_force
    ON ticker_level_params (ticker, atr_basis, effective_from DESC);

-- The Design 2 policy rows, effective 2015-01-02 (the first session the
-- history-mode run calibrates). Idempotent: re-applying schema.sql leaves a
-- later policy version, or an edited row, untouched (PRIMARY KEY conflict ->
-- DO NOTHING). statistic_q is the quantile of the stated distribution, or
-- for a target the share of filled breaks that reached it; NULL where the
-- method names a fixed statistic (an entry edge at the trigger).
INSERT INTO level_param_policy (
    param_key, method_id, statistic_q, lookback_sessions, min_sample, extra, effective_from, note
) VALUES
    ('atr_basis', 'policy', NULL, NULL, NULL, '{"column": "atr_14"}', '2015-01-02',
     'ATR column every parameter is measured in and every consumer multiplies by'),
    ('calibration_universe', 'policy', NULL, NULL, NULL,
     '{"sources": ["market_config_tickers", "insight_default_tickers", "watchlist", "on_demand"]}', '2015-01-02',
     'lib.level_calibration.load_calibration_universe'),
    ('trigger_window_long_atr', 'daily_excursion_quantile', 0.99, 750, 250, '{"side": "long"}', '2015-01-02',
     '(high - prior close) / ATR'),
    ('trigger_window_short_atr', 'daily_excursion_quantile', 0.99, 750, 250, '{"side": "short"}', '2015-01-02',
     '(prior close - low) / ATR'),
    ('pm_spike_atr', 'premarket_wick_excess_quantile', 0.999, 60, 40, '{"min_bars_per_session": 60}', '2015-01-02',
     'premarket wick beyond its own and its two neighbours'' bodies each side / ATR'),
    ('pm_stale_print_atr', 'premarket_bar_spread_quantile', 0.95, 60, 40, '{"min_bars_per_session": 60}', '2015-01-02',
     'clean premarket max(high - midpoint, midpoint - low) / ATR'),
    ('level_cluster_atr', 'rth_interval_change_quantile', 0.50, 60, 40, '{"interval_minutes": 15}', '2015-01-02',
     'absolute 15-minute RTH close-to-close change / ATR'),
    ('entry_buffer_aggressive_lo_atr', 'at_trigger', NULL, 750, 150, '{"persona": "aggressive", "edge": "lo", "follow_through_minutes": 15}', '2015-01-02', NULL),
    ('entry_buffer_aggressive_hi_atr', 'follow_through_quantile', 0.75, 750, 150, '{"persona": "aggressive", "edge": "hi", "follow_through_minutes": 15}', '2015-01-02', NULL),
    ('entry_buffer_neutral_lo_atr', 'at_trigger', NULL, 750, 150, '{"persona": "neutral", "edge": "lo", "follow_through_minutes": 15}', '2015-01-02', NULL),
    ('entry_buffer_neutral_hi_atr', 'follow_through_quantile', 0.50, 750, 150, '{"persona": "neutral", "edge": "hi", "follow_through_minutes": 15}', '2015-01-02', NULL),
    ('entry_buffer_conservative_lo_atr', 'follow_through_quantile', 0.20, 750, 150, '{"persona": "conservative", "edge": "lo", "follow_through_minutes": 15}', '2015-01-02', NULL),
    ('entry_buffer_conservative_hi_atr', 'follow_through_quantile', 0.65, 750, 150, '{"persona": "conservative", "edge": "hi", "follow_through_minutes": 15}', '2015-01-02', NULL),
    ('stop_aggressive_atr', 'filled_held_mae_quantile', 0.90, 750, 150, '{"persona": "aggressive"}', '2015-01-02', NULL),
    ('stop_neutral_atr', 'filled_held_mae_quantile', 0.75, 750, 150, '{"persona": "neutral"}', '2015-01-02', NULL),
    ('stop_conservative_atr', 'filled_held_mae_quantile', 0.60, 750, 150, '{"persona": "conservative"}', '2015-01-02', NULL),
    ('min_stop_atr', 'filled_held_mae_quantile', 0.50, 750, 150, '{"persona": "neutral"}', '2015-01-02', NULL),
    ('target_aggressive_1_r', 'filled_reach_share', 0.40, 750, 150, '{"persona": "aggressive", "k": 1}', '2015-01-02', NULL),
    ('target_aggressive_2_r', 'filled_reach_share', 0.25, 750, 150, '{"persona": "aggressive", "k": 2}', '2015-01-02', NULL),
    ('target_aggressive_3_r', 'filled_reach_share', 0.15, 750, 150, '{"persona": "aggressive", "k": 3}', '2015-01-02', NULL),
    ('target_neutral_1_r', 'filled_reach_share', 0.60, 750, 150, '{"persona": "neutral", "k": 1}', '2015-01-02', NULL),
    ('target_neutral_2_r', 'filled_reach_share', 0.45, 750, 150, '{"persona": "neutral", "k": 2}', '2015-01-02', NULL),
    ('target_neutral_3_r', 'filled_reach_share', 0.30, 750, 150, '{"persona": "neutral", "k": 3}', '2015-01-02', NULL),
    ('target_conservative_1_r', 'filled_reach_share', 0.65, 750, 150, '{"persona": "conservative", "k": 1}', '2015-01-02', NULL),
    ('target_conservative_2_r', 'filled_reach_share', 0.50, 750, 150, '{"persona": "conservative", "k": 2}', '2015-01-02', NULL),
    -- Exits in thirds (docs/superpowers/specs/2026-11-11-feat-strat-001-brief-exits-in-thirds.md).
    -- policy_seed: lib.level_calibration writes one ticker_level_params row
    -- per ticker at the seed in force; a later per-ticker method replaces it
    -- without a code change. policy: one value for every ticker.
    ('target_min_spacing_atr', 'policy_seed', NULL, NULL, NULL, '{"seed": 0.25}', '2015-01-02',
     'least distance from the trigger, or the target before, a published target keeps / ATR'),
    ('gap_fill_flag_atr', 'policy_seed', NULL, NULL, NULL, '{"seed": 0.5}', '2015-01-02',
     '|reference - prior close| / ATR at which a prior-close target is labelled a gap fill'),
    ('exit_legs', 'policy', NULL, NULL, NULL, '{"legs": 3}', '2015-01-02',
     'equal legs the exit plan sells, one at each spaced target'),
    ('entry_cutoff_et', 'policy', NULL, NULL, NULL, '{"time_et": "16:00"}', '2015-01-02',
     'last minute (ET, exclusive) a first cross of the trigger is an entry; 16:00 is the regular close, so every first cross in the session is one'),
    -- ATR levels (docs/superpowers/specs/2026-11-11-feat-strat-001-brief-atr-levels.md).
    -- Display only: the brief's NEXT LEVELS ATR line; never a trigger, stop
    -- or target. The anchor list is policy-wide (it names levels, in name
    -- priority, each a trigger candidate); the three distances are
    -- policy_seed, one ticker_level_params row per ticker at the seed.
    ('atr_rung_anchors', 'policy', NULL, NULL, NULL, '{"anchors": ["PDH", "PDL", "PMK_H", "PMK_L"]}', '2015-01-02',
     'levels the ATR rungs hang from, in name priority'),
    ('atr_rung_step_atr', 'policy_seed', NULL, NULL, NULL, '{"seed": 0.5}', '2015-01-02',
     'distance between ATR rungs / ATR'),
    ('atr_rung_max_atr', 'policy_seed', NULL, NULL, NULL, '{"seed": 2.0}', '2015-01-02',
     'farthest ATR rung from its anchor / ATR'),
    ('atr_rung_stretch_atr', 'policy_seed', NULL, NULL, NULL, '{"seed": 1.5}', '2015-01-02',
     'distance from its anchor / ATR at which an ATR rung is marked stretch'),
    -- Gap-edge plan targets (docs/superpowers/specs/2026-11-15-feat-strat-001-plan-targets-gap-edges.md).
    -- Policy-wide: the level types, beyond the trigger candidates, the exits
    -- plan's spaced target walk may use. An empty list turns gap edges off.
    ('plan_target_level_types', 'policy', NULL, NULL, NULL, '{"level_types": ["gap_high", "gap_low"]}', '2015-01-02',
     'level types, beyond the trigger candidates, the exits plan''s spaced target walk may use')
ON CONFLICT (param_key, effective_from) DO NOTHING;


-- FEAT-STRAT-001 (2026-11-05): FTFC in Rob Smith's sense, price above
-- (green) or below (red) the current period's open on every timeframe,
-- rule lib.strat price-open-v1. The brief's existing ftfc_score /
-- ftfc_direction keep the weighted candle vote (displayed as "TF bias"),
-- which is what the gates read; these columns are display and storage
-- only and no gate reads them.
--
--   tf_continuity         'bullish' | 'bearish' | 'mixed' | 'unavailable';
--                         NULL on rows written before this column.
--   tf_continuity_frames  per timeframe ('1q', '1mo', '1w' premarket):
--                         {relation: green|red|at_open|unavailable, open,
--                          observed_price, price_provenance, price_session,
--                          rule_version, reasons}.
--
-- Both tables, because the history rows are the canonical rows plus audit
-- metadata. Additive and nullable; until this is applied, upsert_dataframe
-- and bulk_insert_dataframe drop the two keys from the brief's rows.
ALTER TABLE premarket_analysis
    ADD COLUMN IF NOT EXISTS tf_continuity        VARCHAR(12),
    ADD COLUMN IF NOT EXISTS tf_continuity_frames JSONB;

ALTER TABLE premarket_analysis_history
    ADD COLUMN IF NOT EXISTS tf_continuity        VARCHAR(12),
    ADD COLUMN IF NOT EXISTS tf_continuity_frames JSONB;


-- ============================================================================
-- FEAT-SIGNAL-001 (misprint-aware consumers r3, 2026-11-30): the playbook
-- resolver walks each session on lib.bar_prints.touch_extremes (rule
-- touch-extremes-v1) instead of the stored high and low, and every outcome
-- row it writes records the rule it honoured (misprint_rule) and the flagged
-- bar-sides inside the session it ignored (misprints_ignored, REQ-DATA-003).
-- Nullable with no default: a row resolved before outcome_resolver_version
-- 2026-11-30.v5 reads NULL, which means not judged, never clean. Both tables,
-- because the history rows are the canonical rows plus audit metadata.
-- ============================================================================
ALTER TABLE premarket_analysis
    ADD COLUMN IF NOT EXISTS misprint_rule        VARCHAR(32),
    ADD COLUMN IF NOT EXISTS misprints_ignored    INTEGER;

ALTER TABLE premarket_analysis_history
    ADD COLUMN IF NOT EXISTS misprint_rule        VARCHAR(32),
    ADD COLUMN IF NOT EXISTS misprints_ignored    INTEGER;


CREATE TABLE IF NOT EXISTS insight_reports_history (
    id                BIGSERIAL    PRIMARY KEY,
    -- Optional FK to existing insight_runs row. SET NULL on delete so
    -- pruning insight_runs doesn't cascade to history.
    insight_run_id    UUID         REFERENCES insight_runs(id) ON DELETE SET NULL,
    -- Mirror of insight_reports
    ticker            VARCHAR(10)  NOT NULL,
    as_of             TIMESTAMPTZ  NOT NULL,
    report            JSONB        NOT NULL,
    model_versions    JSONB,
    cost_usd          NUMERIC(10,4),
    -- Per-role USD cost breakdown (mirror of insight_reports.per_role_cost).
    per_role_cost     JSONB,
    latency_ms        INTEGER,

    -- Audit metadata
    written_at        TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    run_kind          VARCHAR(20)  NOT NULL,
    triggered_by      VARCHAR(64),
    notes             TEXT,

    CONSTRAINT uq_irh_ticker_asof_written
        UNIQUE (ticker, as_of, written_at)
);

CREATE INDEX IF NOT EXISTS idx_irh_ticker_as_of_written
    ON insight_reports_history (ticker, as_of, written_at DESC);
CREATE INDEX IF NOT EXISTS idx_irh_run_kind
    ON insight_reports_history (run_kind, written_at DESC);

-- Migration for existing instances. Idempotent.
ALTER TABLE insight_reports_history
    ADD COLUMN IF NOT EXISTS per_role_cost JSONB;


-- Migration: extend insight_runs.trigger CHECK to allow 'cache_hit' so
-- /replay can audit-log "user requested cached data" without writing a
-- new insight_reports row. Idempotent — DROP + ADD so re-running
-- schema.sql converges existing instances.
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM pg_constraint
         WHERE conname = 'insight_runs_trigger_check'
    ) THEN
        ALTER TABLE insight_runs
            DROP CONSTRAINT insight_runs_trigger_check;
    END IF;
    ALTER TABLE insight_runs
        ADD CONSTRAINT insight_runs_trigger_check
        CHECK (trigger IN (
            'on_demand', 'scheduled', 'local_dev', 'manual_batch',
            'cache_hit', 'replay_refresh'
        ));
END $$;


-- ============================================================================
-- HISTORICAL_SIGNALS — idempotent home for trading_analysis.py output
-- ============================================================================
-- Each row is one fired setup as defined by the 5-condition voter in
-- trading_analysis.py:generate_technical_signals. Replaces the GCS
-- parquet (data/signals/historical_{ticker}_*_signals.parquet).
--
-- Idempotency: PRIMARY KEY (ticker, entry_time) + INSERT ... ON CONFLICT
-- DO NOTHING. Re-running trading_analysis.py over a date range that's
-- already been processed is a no-op.
-- ============================================================================

CREATE TABLE IF NOT EXISTS historical_signals (
    ticker            VARCHAR(10)      NOT NULL,
    entry_time        TIMESTAMPTZ      NOT NULL,
    trade_type        VARCHAR(4)       NOT NULL,    -- 'call' | 'put'
    entry_price       DOUBLE PRECISION,
    signal_strength   SMALLINT,                     -- 3..5 (count of conditions met)
    conditions_met    VARCHAR(8),                   -- e.g. '4/5'
    duration_minutes  SMALLINT,                     -- bars from entry to MFE peak
    return_pct        DOUBLE PRECISION,             -- 20-min MFE: the best close of the next 20 rows, not a realized return (realized_return_pct is). PERCENTAGE POINTS (0.5 = +0.5%), as is every return below; signal_metrics stores fractions (#1154)
    best_return       DOUBLE PRECISION,
    best_window_min   SMALLINT,
    return_5min       DOUBLE PRECISION,
    return_10min      DOUBLE PRECISION,
    return_15min      DOUBLE PRECISION,
    return_20min      DOUBLE PRECISION,
    return_30min      DOUBLE PRECISION,
    return_45min      DOUBLE PRECISION,
    return_60min      DOUBLE PRECISION,

    -- Indicators at entry (the ones the API + Charts page need flat)
    entry_rsi         DOUBLE PRECISION,
    entry_ema9        DOUBLE PRECISION,
    entry_ema20       DOUBLE PRECISION,
    entry_vwap        DOUBLE PRECISION,
    entry_volume      BIGINT,

    -- ORB / order-block / prior-period levels — kept in JSONB so the
    -- ~30 less-queried columns from the parquet don't bloat the table
    -- and additions don't need migrations.
    extra             JSONB,

    inserted_at       TIMESTAMPTZ      NOT NULL DEFAULT NOW(),

    PRIMARY KEY (ticker, entry_time)
);

CREATE INDEX IF NOT EXISTS idx_historical_signals_ticker_time
    ON historical_signals (ticker, entry_time DESC);

CREATE INDEX IF NOT EXISTS idx_historical_signals_strength
    ON historical_signals (ticker, signal_strength DESC);

CREATE INDEX IF NOT EXISTS idx_historical_signals_direction
    ON historical_signals (ticker, trade_type, entry_time DESC);

-- FEAT-SIGNAL-001: the realized outcome of each signal under a fixed,
-- pre-declared exit, beside the best-case return_pct. realized_rule names the
-- rule: 'next-open-20m-1c-v1' = enter at the open of the bar after the signal
-- bar, exit at the open 20 bars later, minus 1 cent, in percentage points of
-- the entry open; only for a signal bar inside 09:30 to 15:34 ET whose entry
-- and exit bars open before the same session's close. NULL when not
-- scoreable and on rows written before these columns (no backfill).
-- Nullable with no default: a metadata-only ALTER in PostgreSQL.
ALTER TABLE historical_signals
    ADD COLUMN IF NOT EXISTS realized_return_pct DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS realized_rule       VARCHAR(32);


-- ─────────────────────────────────────────────────────────
-- TICKER INFO (Alpha Vantage OVERVIEW cache, per-user ready)
-- ─────────────────────────────────────────────────────────
-- One row per ticker. Populated by lib.ticker_info on first
-- watchlist add or periodic refresh. Provides company name,
-- sector, industry for the news-feed alias-matching pipeline.

CREATE TABLE IF NOT EXISTS ticker_info (
    ticker          VARCHAR(10)  PRIMARY KEY,
    name            VARCHAR(200),
    exchange        VARCHAR(20),
    sector          VARCHAR(100),
    industry        VARCHAR(200),
    market_cap      BIGINT,
    description     TEXT,
    asset_type      VARCHAR(20),        -- 'Common Stock', 'ETF', etc.
    raw_json        JSONB,              -- full AV OVERVIEW response (trimmed)
    inserted_at     TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- Peer/relationship data from FinViz + industry screener.
-- Example: {"peers": ["AMD","NVDA","QCOM"], "industry_peers": ["TSM","TXN"]}
ALTER TABLE ticker_info
    ADD COLUMN IF NOT EXISTS relationships JSONB;

CREATE INDEX IF NOT EXISTS idx_ticker_info_sector
    ON ticker_info (sector);

DROP TRIGGER IF EXISTS trg_ticker_info_updated ON ticker_info;
CREATE TRIGGER trg_ticker_info_updated
    BEFORE UPDATE ON ticker_info
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();


-- ── news_sentiment: RSS + multi-source support ──────────────────────────────
-- data_source distinguishes AV API rows from RSS-fetched rows.
-- match_method records how the ticker was identified in the article.
ALTER TABLE news_sentiment
    ADD COLUMN IF NOT EXISTS data_source  VARCHAR(20) DEFAULT 'alphavantage',
    ADD COLUMN IF NOT EXISTS match_method VARCHAR(20) DEFAULT 'direct';
    -- data_source: 'alphavantage' | 'rss' | 'finviz'
    -- match_method: 'direct' (AV/SA category) | 'title_regex' | 'alias_match'
    --              | 'relationship' (inferred via peer graph) | 'llm'

CREATE INDEX IF NOT EXISTS idx_news_sentiment_data_source
    ON news_sentiment (data_source, published_ts DESC);

CREATE INDEX IF NOT EXISTS idx_news_sentiment_match_method
    ON news_sentiment (match_method);


-- ── watchlists: per-user ticker subscriptions, durably stored ───────────────
-- Replaces the alert_config.json file-based watchlist that was writing to
-- the solyra-api-prod Cloud Run service's ephemeral filesystem (lost on
-- every restart, never reached the fetcher containers).
--
-- Schema is per-user from day one so a future auth layer can flip on
-- multi-user mode by populating user_id from a session/JWT. Until then
-- writers default to user_id='default'.
--
-- removed_at = NULL means "active". A soft-delete column instead of a
-- DELETE so the audit trail captures intent + history.
CREATE TABLE IF NOT EXISTS watchlists (
    -- Owner key. 'default' is the shared/admin-curated list that drives the
    -- brief/insight/signal jobs; a signed-in user's rows are owned by their
    -- verified email (mirrors journal_entries.user_email). Sized to hold a
    -- full RFC-max email (≤320) so long Firebase/IAP emails don't overflow.
    user_id      VARCHAR(320) NOT NULL DEFAULT 'default',
    ticker       VARCHAR(10)  NOT NULL,
    added_at     TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    removed_at   TIMESTAMPTZ  NULL,
    source       VARCHAR(20)  NULL,        -- 'ui', 'cli', 'admin', 'seed'
    notes        TEXT         NULL,
    -- Per-surface filters: control whether a watchlist ticker drives
    -- the morning brief and/or the AI insight pipeline. Defaults FALSE
    -- so adding a ticker via /watchlist add (e.g. a peer for /similar
    -- comparison like NVDA, AMD, MRVL) doesn't auto-bloat the morning
    -- Discord brief or burn Vertex spend on AI insights. ETFs that
    -- SHOULD drive the brief get the flags set explicitly via the
    -- slash command (`/watchlist add SOXX brief:true insight:true`)
    -- or via UPDATE.
    in_brief     BOOLEAN      NOT NULL DEFAULT FALSE,
    in_insight   BOOLEAN      NOT NULL DEFAULT FALSE,
    PRIMARY KEY (user_id, ticker)
);

-- Active rows lookup — used on every fetcher start. Partial index keeps
-- the index small as removed rows accumulate over time.
CREATE INDEX IF NOT EXISTS idx_watchlists_active
    ON watchlists (user_id) WHERE removed_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_watchlists_ticker
    ON watchlists (ticker) WHERE removed_at IS NULL;

-- Migration: widen user_id for existing instances created when the column
-- was VARCHAR(64). Per-user scoping stores the verified email as the owner,
-- which can exceed 64 chars; widen so add/remove can't fail at insert.
-- Idempotent (only widens when narrower than 320). Table is tiny so the
-- PK-index rebuild is instant.
DO $$
BEGIN
    IF (SELECT character_maximum_length
          FROM information_schema.columns
         WHERE table_name='watchlists' AND column_name='user_id') < 320 THEN
        ALTER TABLE watchlists ALTER COLUMN user_id TYPE VARCHAR(320);
    END IF;
END $$;

-- Live migration: add in_brief / in_insight columns idempotently for
-- instances created before the per-surface filter shipped.
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
         WHERE table_name = 'watchlists' AND column_name = 'in_brief'
    ) THEN
        ALTER TABLE watchlists
            ADD COLUMN in_brief BOOLEAN NOT NULL DEFAULT FALSE;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
         WHERE table_name = 'watchlists' AND column_name = 'in_insight'
    ) THEN
        ALTER TABLE watchlists
            ADD COLUMN in_insight BOOLEAN NOT NULL DEFAULT FALSE;
    END IF;
END $$;

-- Migration: flip the column DEFAULT from TRUE → FALSE on instances
-- where the original ALTER landed with DEFAULT TRUE (PR #156). This
-- only changes behavior for FUTURE INSERTs that don't supply
-- in_brief / in_insight explicitly — existing rows are not touched.
ALTER TABLE watchlists ALTER COLUMN in_brief   SET DEFAULT FALSE;
ALTER TABLE watchlists ALTER COLUMN in_insight SET DEFAULT FALSE;

-- ── signals: live signal-monitor watchlist source-of-truth ───────────
-- The live signal monitor (gcp/signal_monitor.py) used to read its
-- ticker list from alert_config.json — a static config file. This
-- column promotes the live watchlist to the same DB-backed shape as
-- in_brief and in_insight: query rows where signals = TRUE AND
-- removed_at IS NULL, and that's the live monitor's universe.
--
-- Initial population (idempotent, only runs if no rows are TRUE):
-- IWM, QQQ, SPY get signals=TRUE — the historical alert_config.json
-- watchlist's three core tickers, matching in_brief/in_insight.
-- Re-runs of apply-schema-migrations don't clobber subsequent user
-- toggles because the gate "no rows currently TRUE" only matches on
-- a fresh migration.
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
         WHERE table_name = 'watchlists' AND column_name = 'signals'
    ) THEN
        ALTER TABLE watchlists
            ADD COLUMN signals BOOLEAN NOT NULL DEFAULT FALSE;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM watchlists WHERE signals = TRUE) THEN
        UPDATE watchlists
           SET signals = TRUE
         WHERE ticker IN ('IWM', 'QQQ', 'SPY')
           AND removed_at IS NULL;
    END IF;
END $$;

-- One row per ticker anyone has ever watched, shared by every watcher and read owner-free by
-- the FEAT-DATA-001 ingest job. Ten users on one ticker point at this one row; the ticker's bars,
-- indicators and ticker_info row are written once, by the jobs, never per user.
CREATE TABLE IF NOT EXISTS watched_tickers (
    ticker      VARCHAR(10)  PRIMARY KEY CHECK (ticker = UPPER(ticker) AND ticker ~ '^[A-Z0-9.]{1,10}$'),
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- One row per (user, ticker): membership only, no ticker data. owner_uid is the Firebase account
-- id (the token's uid), the immutable key REQ-TENANCY-001 asks for; owner_email is the verified
-- email, stored for display and audit and refreshed on every write. Removal is a soft delete so a
-- re-add keeps added_at.
CREATE TABLE IF NOT EXISTS user_watchlists (
    owner_uid    VARCHAR(128) NOT NULL,
    owner_email  VARCHAR(320) NOT NULL,
    ticker       VARCHAR(10)  NOT NULL REFERENCES watched_tickers(ticker),
    source       VARCHAR(20)  NULL,          -- 'ui', 'combobox-auto-add'
    added_at     TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    removed_at   TIMESTAMPTZ  NULL,
    PRIMARY KEY (owner_uid, ticker)
);
CREATE INDEX IF NOT EXISTS user_watchlists_active_idx        ON user_watchlists (owner_uid) WHERE removed_at IS NULL;
CREATE INDEX IF NOT EXISTS user_watchlists_ticker_active_idx ON user_watchlists (ticker)    WHERE removed_at IS NULL;


-- ── watchlist_history: immutable membership log ──────────────────────
-- `watchlists` is PRIMARY KEY (user_id, ticker), so it holds CURRENT
-- state plus a first-add timestamp — not a membership history. Every
-- re-add path is
--     ON CONFLICT (user_id, ticker) DO UPDATE SET removed_at = NULL
-- and none of them touches added_at, so "added Jan, removed Mar,
-- re-added Jun" reads as present the whole time and a replay of April
-- wrongly includes the ticker. The evidence is erased, not hidden:
-- no query against `watchlists` can tell that case from a ticker that
-- was never removed. That silently changes the analog universe an
-- INSIGHT_AS_OF replay computes its forward-return statistics over.
--
-- This table records every membership transition instead. It is written
-- ONLY by the trigger below, never by application code: there are three
-- writers of `watchlists` today (gcp/fetchers/_watchlist.py, which the
-- platform API delegates to; gcp/discord_interactions/main.py; and
-- gcp/backfill_ticker.py) plus this file's own `signals` UPDATE and any
-- ad-hoc SQL. A dual-write in each of them is five places to keep in
-- step and would silently diverge the first time one is missed or a
-- fourth writer is added. A trigger fires inside the writer's own
-- transaction, so history cannot commit apart from the state change it
-- describes, and a future writer gets it for free.
-- ATOMIC-BEGIN watchlist history: table + indexes + trigger + seed as one txn
-- The group starts HERE, at the CREATE TABLE, not at the trigger below.
-- Every unmarked statement is its own unit and its own transaction
-- (gcp/apply_schema.py:split_statement_groups), so starting lower would
-- commit the table and its indexes first and leave a window in which
-- `watchlist_history` exists while `watchlists` still has no trigger on
-- it. That window is not bounded by how fast the applier runs: an apply
-- interrupted there — task timeout, crash — leaves the table committed
-- and triggerless until someone re-runs it, while production keeps
-- writing. A remove/re-add inside it erases `added_at` exactly as
-- before, and the seed below (guarded on "history is empty") would then
-- reconstruct membership FROM that corrupted state and record it as
-- fact — the very corruption this table exists to prevent, arriving
-- through its own migration. Postgres has transactional DDL and nothing
-- here is CREATE INDEX CONCURRENTLY, so one transaction covers it all.
--
-- One transaction is still not enough on its own: BEGIN does not lock
-- `watchlists`. Locks are taken per statement, so the table stays open to
-- writers until `CREATE TRIGGER` below reaches it, and the session runs
-- READ COMMITTED, so the seed at the end of this group sees whatever
-- committed in the meantime. A remove/re-add landing in that gap is
-- captured by no trigger (not installed yet) and invisible to the seed
-- (`watchlists` keeps the original `added_at` on re-add — the erasure
-- this table exists to stop), so it is recorded as continuous
-- membership, permanently. Taking the lock as the FIRST statement closes
-- it. SHARE ROW EXCLUSIVE is not an escalation: it is the mode
-- `CREATE TRIGGER` itself takes on this table (verified against
-- Postgres 16 — `pg_locks.mode` reads `ShareRowExclusiveLock`), so this
-- only moves the acquisition earlier. It blocks writers, not readers,
-- and only for this group: an empty table, two indexes, two functions
-- and an 18-row seed.
-- Wrapped in DO because this file has TWO KINDS of loader with different
-- transaction semantics, and a bare `LOCK TABLE` only satisfies one.
-- `gcp/apply_schema.py` runs an ATOMIC group inside one transaction, so a
-- bare lock is legal there. The `psql -f` loaders treat the ATOMIC markers
-- as ordinary comments, so every statement gets its own implicit
-- transaction — and a bare lock there is `ERROR: LOCK TABLE can only be
-- used in transaction blocks`, which is how CI caught this. A PL/pgSQL
-- body always executes inside a transaction, so the DO form is valid
-- under all of them.
--
-- Under `apply_schema.py` the lock is held to the end of the group's
-- transaction — PL/pgSQL does not release locks on block exit (verified
-- against Postgres 16: `pg_locks` still reports ShareRowExclusiveLock
-- after the DO block returns). That is the production guarantee this is
-- for: `apply-schema-on-change` -> `apply-schema-migrations` is the only
-- path that applies this file to the live database.
--
-- Under `psql -f` the lock ends with the DO statement, so it guards
-- nothing there — but neither does the ATOMIC grouping, so that is not a
-- gap this wrapper could close. The ATOMIC contract is the applier's
-- alone, and two tracked scripts still load this file with psql:
--
--   .github/workflows/backtest-pipeline.yml — an ephemeral per-run
--     Postgres, created empty, no concurrent writers, ON_ERROR_STOP=1.
--     Nothing to guard.
--
-- `gcp/setup_cloud_sql.sh` was the second until it was moved to
-- `python -m gcp.apply_schema` (Codex P2 on `f94ce61`). It provisions a NEW
-- instance, but every step is re-runnable ("already exists"), so it can be
-- pointed at the live one. The argument that used to sit here -- that doing
-- so rotates the database password before the schema is reached, so the
-- grouping is not what breaks first -- is wrong, and measured wrong:
-- `ALTER USER ... PASSWORD` does not terminate already-authenticated
-- sessions or their pools. A session opened before the rotation keeps
-- working, so concurrent writers are still live in the triggerless window.
--
-- `scripts/cloud_shell/phase2_deploy.sh` was a third until it was moved to
-- `python -m gcp.apply_schema`. It reached the LIVE instance through
-- cloud-sql-proxy, which is the one case where losing the grouping has
-- real consequences, so documenting it was not enough (Codex P2 on
-- `e3463b3`). Note the header above still offers two hand routes
-- (`gcloud sql connect ... <`, `psql ... <`) and now says what they drop.
--
-- On the remaining psql loaders this group is neither atomic nor locked,
-- as is every other ATOMIC group in this file. Hand-rolling BEGIN/COMMIT
-- here is NOT the answer: it would commit the applier's own outer
-- transaction early. `test_every_psql_loader_of_the_schema_is_accounted_for`
-- pins the set above so a new one cannot appear unexamined.
DO $$
BEGIN
    LOCK TABLE watchlists IN SHARE ROW EXCLUSIVE MODE;
END
$$;

CREATE TABLE IF NOT EXISTS watchlist_history (
    id            BIGSERIAL     PRIMARY KEY,
    user_id       VARCHAR(320)  NOT NULL,
    ticker        VARCHAR(10)   NOT NULL,
    action        VARCHAR(10)   NOT NULL CHECK (action IN ('add', 'remove', 'flags')),
    -- When membership actually changed (added_at / removed_at, or
    -- clock_timestamp() on a re-add), NOT when the row was written.
    -- As-of resolution reads this one.
    effective_at  TIMESTAMPTZ   NOT NULL,
    -- clock_timestamp(), NOT NOW(). NOW() is transaction_timestamp():
    -- fixed when the writing transaction began, which is the wrong clock
    -- for a field whose whole job is "when was this written" (Codex P2 on
    -- `af82694`). Two consequences, one of them load-bearing:
    --
    --   * The seed below runs at the END of a group that first takes
    --     SHARE ROW EXCLUSIVE on `watchlists`, so an unbounded lock wait
    --     sits between the transaction's stamp and the seed. `_HORIZON_SQL`
    --     reads max(recorded_at) of the seed rows as the point before
    --     which `resolve_membership_at` reports `approximate`. A horizon
    --     stamped before the wait marks a genuinely-blind cutoff `exact`
    --     -- a claim of precision the data cannot support. The opposite
    --     error only over-warns, so the later clock is also the safer one.
    --   * Every trigger-written row claimed it was recorded BEFORE the
    --     event it records, since `effective_at` for a live event is
    --     already clock_timestamp().
    recorded_at   TIMESTAMPTZ   NOT NULL DEFAULT clock_timestamp(),
    -- 'seed' = backfilled from `watchlists` when this table was created,
    -- so it inherits that table's blind spot. 'trigger' = observed live.
    -- The newest 'seed' row's recorded_at is the horizon before which
    -- resolution is reported as approximate.
    origin        VARCHAR(10)   NOT NULL DEFAULT 'trigger'
                                CHECK (origin IN ('trigger', 'seed')),
    source        VARCHAR(20)   NULL,
    -- Surface flags as they stood at the ADD or REMOVE, and only then.
    -- Not read by the analog universe, which applies no surface filter.
    --
    -- This does NOT amount to surface history, and an earlier version of
    -- Surface flags, and the WHEN of their transitions (Codex P2 on
    -- `c9637d3`). Every add/remove carries the flags as they stood, and a
    -- flag change on an ACTIVE row is its own `flags` event with the new
    -- values, so "was this ticker in_brief on date D" is answerable from
    -- this table alone. That is a contract, not a column: `flags` rows
    -- are membership non-events, and `resolve_membership_at` filters to
    -- add/remove INSIDE its DISTINCT ON so a flag change landing latest
    -- cannot make an active ticker resolve to neither. The one thing not
    -- recorded is a flag edit on a REMOVED row: the ticker is on no
    -- surface while removed, and its next re-add carries whatever the
    -- flags are then.
    in_brief      BOOLEAN       NULL,
    in_insight    BOOLEAN       NULL,
    signals       BOOLEAN       NULL
);

-- `CREATE TABLE IF NOT EXISTS` never touches an existing table's CHECK, so
-- a database that created this table before `flags` existed would keep
-- refusing it forever while the trigger above tries to write it. Swap the
-- constraint idempotently so a re-apply converges (CLAUDE.md Rule 0).
-- Postgres names an inline column CHECK `<table>_<column>_check`.
ALTER TABLE watchlist_history
    DROP CONSTRAINT IF EXISTS watchlist_history_action_check;
ALTER TABLE watchlist_history
    ADD CONSTRAINT watchlist_history_action_check
    CHECK (action IN ('add', 'remove', 'flags'));

CREATE INDEX IF NOT EXISTS idx_watchlist_history_asof
    ON watchlist_history (user_id, ticker, effective_at DESC, id DESC);
CREATE INDEX IF NOT EXISTS idx_watchlist_history_seed
    ON watchlist_history (recorded_at) WHERE origin = 'seed';

-- Validates a writer-STATED effective_at before it is recorded. Two
-- invariants, both about keeping `watchlists` and `watchlist_history`
-- answering the same question.
--
-- 1. Not in the future. `watchlists` encodes membership as
--    `removed_at IS NULL` and no live reader looks at the value --
--    `load_watchlist`, both discord handlers, `signal_monitor` and both
--    partial indexes test only for NULL. A future-dated `removed_at`
--    therefore reads as REMOVED NOW while this log does not apply the
--    event until that date arrives, so the two disagree from the moment
--    it is written. Reproduced against a live server: a removal 30 days
--    out left `watchlists` -> REMOVED and the resolver -> 'add'.
--    Codex reported the re-add form of it (P2 on `966ed12`) -- a live
--    re-add appends at `clock_timestamp()`, EARLIER than the future
--    remove, so the removal stays newest and the ticker flips to absent
--    when its date arrives. Refusing the future stamp closes both, and
--    closes them at creation. Guarding the re-add instead would STRAND
--    the row: its removal cannot be corrected either, so it could never
--    be re-added again. `watchlists` cannot express "scheduled removal",
--    so the trigger declines to record one.
--
-- 2. At or after the newest event already recorded for that key.
--    `watchlist_history` is ordered by `effective_at` and resolved with
--    DISTINCT ON, so an event written out of order does not merely look
--    odd -- it changes the answer for every date after it, in a table
--    that forbids its own correction.
--
-- Extracted rather than written three times. `af82694` guarded the UPDATE
-- removal path alone and Codex found the INSERT path open on the next
-- review (P2 on `af82694`): a key hard-deleted and re-inserted with a
-- historical `added_at` lands an `add` behind the recorded `remove`, so
-- `watchlists` reports active while the resolver reports absent. Three
-- copies of a rule is how the third one ends up missing.
--
-- Deliberately conservative, and it DOES over-reject. The precise rule is
-- "the new interval must not overlap or invert an existing one", which
-- needs interval arithmetic in a trigger; this one also refuses an
-- out-of-order but internally harmless backfill (a complete, earlier,
-- non-overlapping interval inserted after a later one). That case is not
-- reachable from any writer here, expressing it correctly needs the same
-- supersession contract the surface-flag thread is still waiting on, and
-- a refusal is visible and recoverable where an inverted append-only log
-- is neither.
-- Renamed from `watchlist_history_assert_monotonic`, which described only
-- the second invariant. Dropped rather than left orphaned so a re-apply
-- converges; it can only exist in a database that applied an earlier
-- commit of this unmerged branch.
DROP FUNCTION IF EXISTS watchlist_history_assert_monotonic(
    VARCHAR, VARCHAR, VARCHAR, TIMESTAMPTZ);

CREATE OR REPLACE FUNCTION watchlist_history_assert_recordable(
    p_user_id      VARCHAR,
    p_ticker       VARCHAR,
    p_action       VARCHAR,
    p_effective_at TIMESTAMPTZ
) RETURNS VOID LANGUAGE plpgsql AS $$
DECLARE
    latest_effective_at TIMESTAMPTZ;
BEGIN
    IF p_effective_at > clock_timestamp() THEN
        RAISE EXCEPTION
            'future-dated % at % cannot be recorded: watchlists encodes '
            'membership as removed_at IS NULL, which every live reader '
            'takes as effective immediately, while watchlist_history would '
            'not apply the event until that time arrives. The two sources '
            'would disagree from the moment it is written.',
            p_action, p_effective_at;
    END IF;
    SELECT MAX(effective_at) INTO latest_effective_at
      FROM watchlist_history
     WHERE user_id = p_user_id AND ticker = p_ticker;
    IF latest_effective_at IS NOT NULL
       AND p_effective_at < latest_effective_at THEN
        RAISE EXCEPTION
            'backdated % at % precedes this ticker''s latest recorded '
            'transition at %; watchlist_history is append-only and ordered '
            'by effective_at, so the event would sort behind an earlier one '
            'and resolve to the wrong membership.',
            p_action, p_effective_at, latest_effective_at;
    END IF;
END;
$$;

-- Still inside the group opened at CREATE TABLE above. The trigger and
-- the seed must also share a transaction with each other: an apply
-- interrupted between them would leave the trigger live with the seed
-- never run, so history would start at the interruption, the
-- pre-existing rows would be absent, and the next apply would find a
-- non-empty table and skip the seed permanently.
CREATE OR REPLACE FUNCTION watchlists_record_membership()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE
    -- The effective_at each branch will actually write, resolved once so
    -- the monotonic guard checks the SAME value that gets recorded.
    add_effective_at    TIMESTAMPTZ;
    remove_effective_at TIMESTAMPTZ;
BEGIN
    -- Any timestamp a writer produced with NOW() IS transaction_timestamp():
    -- fixed when THEIR transaction began, so it can predate an event that
    -- committed in between and invert the log. Both production removers
    -- spell it `SET removed_at = NOW()`, so this is the normal case, not an
    -- exotic one. Reproduced against a live server:
    --
    --   13  add     18:16:55.160928   (re-add, committed FIRST)
    --   14  remove  18:16:54.164695   (removal, written LAST, a second EARLIER)
    --   resolver -> 'add';  watchlists -> REMOVED
    --
    -- A removed ticker reported active, the mirror of the re-add case.
    -- Equality with transaction_timestamp() identifies exactly the values
    -- that came from NOW()/CURRENT_TIMESTAMP; anything else the writer
    -- stated deliberately -- a correction, a backfill, a fixture removing
    -- as of March -- and that is history, not a clock read, so it is kept.
    -- Verified both directions in psql: NOW() -> equal, an explicit
    -- 2026-03-10 -> not equal.
    IF TG_OP = 'INSERT' THEN
        add_effective_at := CASE WHEN NEW.added_at = transaction_timestamp()
                                 THEN clock_timestamp() ELSE NEW.added_at END;
        -- Only a value the writer STATED is checked. One this trigger just
        -- read off the wall clock is neither in the future nor -- now that
        -- future stamps are refused outright -- able to precede anything
        -- already recorded.
        --
        -- An INSERT reaches a key that already HAS history through a hard
        -- delete: deleting an already-removed row records nothing, so the
        -- log keeps its `remove` and a re-insert backdated behind it lands
        -- an `add` that sorts earlier. `watchlists` then reports active
        -- while the resolver reports absent (Codex P2 on `af82694`).
        IF NEW.added_at <> transaction_timestamp() THEN
            PERFORM watchlist_history_assert_recordable(
                NEW.user_id, NEW.ticker, 'add', add_effective_at);
        END IF;
        INSERT INTO watchlist_history
            (user_id, ticker, action, effective_at, source, in_brief, in_insight, signals)
        VALUES (NEW.user_id, NEW.ticker, 'add', add_effective_at,
                NEW.source, NEW.in_brief, NEW.in_insight, NEW.signals);
        IF NEW.removed_at IS NOT NULL THEN
            remove_effective_at :=
                CASE WHEN NEW.removed_at = transaction_timestamp()
                     THEN clock_timestamp() ELSE NEW.removed_at END;
            -- The add above is now this key's newest event, so the same
            -- guard also closes a single INSERT whose own pair is inverted
            -- (`removed_at` earlier than `added_at`) -- the case left open
            -- on the `2d06c20` thread.
            IF NEW.removed_at <> transaction_timestamp() THEN
                PERFORM watchlist_history_assert_recordable(
                    NEW.user_id, NEW.ticker, 'remove', remove_effective_at);
            END IF;
            INSERT INTO watchlist_history
                (user_id, ticker, action, effective_at, source, in_brief, in_insight, signals)
            VALUES (NEW.user_id, NEW.ticker, 'remove', remove_effective_at,
                    NEW.source, NEW.in_brief, NEW.in_insight, NEW.signals);
        END IF;
        RETURN NEW;
    END IF;

    IF TG_OP = 'UPDATE' THEN
        -- `(user_id, ticker)` is this table's PRIMARY KEY, and Postgres
        -- permits updating a primary key. That is the one mutation this
        -- trigger must not interpret. Membership below is keyed on the
        -- `removed_at IS NULL` predicate, which a key change does not
        -- move, so such an UPDATE recorded nothing at all: history kept
        -- an `add` for the OLD key with no `remove` (active forever) and
        -- never saw the NEW key (never a member). Both answers wrong,
        -- permanently, in a table that forbids its own correction.
        --
        -- Refused rather than recorded, because the intent is genuinely
        -- ambiguous: a corporate-action rename means one interval that
        -- should survive, a handoff means one interval closing and
        -- another opening, and the database cannot tell them apart.
        -- Writing the wrong reading into an append-only log cannot be
        -- undone, so the ambiguity is returned to the human. DELETE +
        -- INSERT expresses the handoff exactly, through branches below
        -- that already record it correctly and with no ambiguity about
        -- effective_at -- which is why the message names that route.
        --
        -- This rejects nothing any writer does today: all three re-add
        -- paths are `ON CONFLICT (user_id, ticker) DO UPDATE`, whose SET
        -- list never contains the conflict target, so OLD and NEW agree.
        -- The comparison is on VALUES, not on which columns the SET
        -- names, so `SET ticker = ticker` is correctly a non-event.
        IF NEW.user_id IS DISTINCT FROM OLD.user_id
           OR NEW.ticker IS DISTINCT FROM OLD.ticker THEN
            RAISE EXCEPTION
                'watchlists row identity is immutable: (%, %) cannot be '
                'updated to (%, %). Express it as DELETE + INSERT so the '
                'close and the open are recorded as separate membership '
                'events.',
                OLD.user_id, OLD.ticker, NEW.user_id, NEW.ticker;
        END IF;

        -- `watchlists` may not be edited in ways this append-only log
        -- cannot follow. Correcting a removal from March 10 to March 12
        -- changes the source row while history keeps March 10, so
        -- `resolve_membership_at` reports the ticker ABSENT on March 11
        -- while `watchlists` now says it was active until the 12th: two
        -- sources silently disagreeing, which is the shape Rule 3.7.1
        -- names. The earlier event cannot be amended -- the append-only
        -- trigger below forbids exactly that -- so the edit is refused
        -- rather than half-applied (Codex P2 on `8de8e82`).
        --
        -- Refused rather than recorded as a correction event, for the same
        -- reason as the identity guard above: representing "the removal was
        -- actually the 12th" faithfully needs a third `action` value and a
        -- resolver that understands supersession. That is a contract change
        -- to decide, not one to infer from an UPDATE.
        --
        -- `added_at` has the identical shape and is guarded with it.
        --
        -- Neither rejects anything a writer does today: all three re-add
        -- paths set only `removed_at` (to NULL), the two surface flags and
        -- source/notes -- none touches `added_at` -- and the removal path
        -- is guarded on `removed_at IS NULL`, so it never edits an existing
        -- removal. The comparison is on VALUES, so rewriting a column with
        -- the value it already holds stays a non-event.
        IF NEW.added_at IS DISTINCT FROM OLD.added_at THEN
            RAISE EXCEPTION
                'watchlists.added_at is immutable once recorded: % cannot '
                'become %. watchlist_history holds the original and is '
                'append-only, so the two would disagree.',
                OLD.added_at, NEW.added_at;
        END IF;
        IF OLD.removed_at IS NOT NULL AND NEW.removed_at IS NOT NULL
           AND NEW.removed_at IS DISTINCT FROM OLD.removed_at THEN
            RAISE EXCEPTION
                'watchlists.removed_at cannot be corrected once recorded: '
                '% cannot become %. watchlist_history holds the original '
                'and is append-only, so as-of resolution would disagree '
                'with this row for every date in between.',
                OLD.removed_at, NEW.removed_at;
        END IF;

        -- Membership is `removed_at IS NULL`; only a transition of THAT
        -- predicate is a membership event. A source rewrite, a notes
        -- edit, or a re-add of an already-active row records nothing, or
        -- the log fills with non-events. A surface-flag change on an
        -- active row is the one non-membership change that IS recorded,
        -- as `flags` (last branch below), because the alternative was
        -- three columns whose transitions were unrecoverable.
        IF OLD.removed_at IS NOT NULL AND NEW.removed_at IS NULL THEN
            -- Re-add. added_at is deliberately NOT read: the re-add
            -- paths leave it at the original first-add, which is the
            -- erasure this table exists to stop.
            --
            -- clock_timestamp(), NOT NOW(). NOW() is transaction_timestamp
            -- -- fixed when the transaction began, not when this row
            -- changed. A writer whose transaction started BEFORE another
            -- transaction's removal, and which re-adds AFTER that removal
            -- commits, would stamp its `add` earlier than the `remove` it
            -- follows. `resolve_membership_at` orders by effective_at
            -- first, so it would pick the removal and report a CURRENTLY
            -- ACTIVE ticker as absent. Not theoretical: the re-add blocks
            -- on the remover's row lock, so "started earlier, committed
            -- later" is the NORMAL interleaving under contention.
            -- Reproduced against a live server before this was changed:
            --   id 6  remove  17:43:13.027248   (committed second)
            --   id 7  add     17:43:11.024156   (written last, 2s earlier)
            -- resolver -> 'remove'; watchlists -> ACTIVE.
            -- clock_timestamp() reads the wall clock at trigger execution,
            -- which is necessarily after the removal it followed.
            INSERT INTO watchlist_history
                (user_id, ticker, action, effective_at, source, in_brief, in_insight, signals)
            VALUES (NEW.user_id, NEW.ticker, 'add', clock_timestamp(),
                    NEW.source, NEW.in_brief, NEW.in_insight, NEW.signals);
        ELSIF OLD.removed_at IS NULL AND NEW.removed_at IS NOT NULL THEN
            -- Same test as the INSERT branch above: a live removal carries
            -- the remover's transaction-start clock and must not be able to
            -- precede a re-add that committed while that transaction was
            -- open; a deliberately backdated one is kept verbatim.
            --
            -- Kept verbatim, but NOT unconditionally. A backdate must still
            -- fall AFTER the newest transition already recorded for this
            -- key, or the log inverts and the append-only table cannot be
            -- repaired. Reproduced against a live server before this guard
            -- existed -- added Jan, removed Mar, re-added today, then
            -- removed with `removed_at = 2026-02-01`:
            --
            --   3  add     2026-09-26 17:09:00   (the re-add)
            --   4  remove  2026-02-01 00:00:00   (written LAST, 7 months earlier)
            --   resolver -> 'add';  watchlists -> REMOVED
            --
            -- A removed ticker reporting active, which is the failure the
            -- clock_timestamp work above exists to prevent, reached instead
            -- through a value the writer chose (Codex P2 on `2d06c20`). The
            -- earlier backdate coverage exercised only a FIRST removal, so
            -- there was no prior re-add for it to invert against.
            --
            -- Refused rather than silently re-stamped, for the same reason
            -- as the other guards here: recording the transition at
            -- execution time while keeping the operator's requested date as
            -- a separate historical correction needs a third `action` value
            -- and a resolver that understands supersession -- a contract
            -- change to decide, not to infer from an UPDATE.
            remove_effective_at :=
                CASE WHEN NEW.removed_at = transaction_timestamp()
                     THEN clock_timestamp() ELSE NEW.removed_at END;
            IF NEW.removed_at <> transaction_timestamp() THEN
                PERFORM watchlist_history_assert_recordable(
                    NEW.user_id, NEW.ticker, 'remove', remove_effective_at);
            END IF;
            INSERT INTO watchlist_history
                (user_id, ticker, action, effective_at, source, in_brief, in_insight, signals)
            VALUES (NEW.user_id, NEW.ticker, 'remove', remove_effective_at,
                    NEW.source, NEW.in_brief, NEW.in_insight, NEW.signals);
        ELSIF OLD.removed_at IS NULL AND NEW.removed_at IS NULL
              AND (NEW.in_brief   IS DISTINCT FROM OLD.in_brief
                   OR NEW.in_insight IS DISTINCT FROM OLD.in_insight
                   OR NEW.signals    IS DISTINCT FROM OLD.signals) THEN
            -- Surface-flag transition on an active row (Codex P2 on
            -- `c9637d3`). Not a membership event: the resolver ignores
            -- `flags` rows when deciding who was a member, and reads them
            -- when asked which surface a member was on. The values are
            -- the NEW ones, so the row reads as "from this instant, these
            -- flags". clock_timestamp() for the reason given on the re-add
            -- branch: the change happened when this fired, not when the
            -- writer's transaction opened, and no writer states a time for
            -- a flag edit. Only when the row is active on both sides: a
            -- flag edit on a removed row puts the ticker on no surface, and
            -- its next re-add records the flags it comes back with.
            INSERT INTO watchlist_history
                (user_id, ticker, action, effective_at, source, in_brief, in_insight, signals)
            VALUES (NEW.user_id, NEW.ticker, 'flags', clock_timestamp(),
                    NEW.source, NEW.in_brief, NEW.in_insight, NEW.signals);
        END IF;
        RETURN NEW;
    END IF;

    -- DELETE. No writer hard-deletes today; without this branch one
    -- would drop an open interval with no record that it ever closed.
    -- clock_timestamp() for the same reason as the re-add above: the row
    -- stopped existing when this fired, not when the transaction opened.
    IF OLD.removed_at IS NULL THEN
        INSERT INTO watchlist_history
            (user_id, ticker, action, effective_at, source, in_brief, in_insight, signals)
        VALUES (OLD.user_id, OLD.ticker, 'remove', clock_timestamp(),
                OLD.source, OLD.in_brief, OLD.in_insight, OLD.signals);
    END IF;
    RETURN OLD;
END;
$$;

DROP TRIGGER IF EXISTS trg_watchlists_membership ON watchlists;
CREATE TRIGGER trg_watchlists_membership
    AFTER INSERT OR UPDATE OR DELETE ON watchlists
    FOR EACH ROW EXECUTE FUNCTION watchlists_record_membership();

-- Append-only, enforced rather than merely intended. UPDATE and DELETE
-- are the paths that would silently rewrite the past; TRUNCATE is the path
-- that would erase it wholesale, and is refused below behind an explicit
-- transaction-scoped opt-in the tests declare.
CREATE OR REPLACE FUNCTION watchlist_history_is_append_only()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    -- TG_TABLE_NAME rather than a literal: this guards the horizon table too.
    RAISE EXCEPTION '% is append-only; % is not permitted',
        TG_TABLE_NAME, TG_OP;
END;
$$;

DROP TRIGGER IF EXISTS trg_watchlist_history_append_only ON watchlist_history;
CREATE TRIGGER trg_watchlist_history_append_only
    BEFORE UPDATE OR DELETE ON watchlist_history
    FOR EACH ROW EXECUTE FUNCTION watchlist_history_is_append_only();

-- INSERT was the remaining way to corrupt this log, and it was open
-- (Codex P2 on `78e3bc1`). UPDATE, DELETE and TRUNCATE are all refused,
-- but nothing stopped a row being ADDED that `watchlists` never agreed to.
-- Reproduced on a live server:
--
--   watchlists: REAL                       (one trigger-recorded add)
--   INSERT INTO watchlist_history (... 'GHOST','add', now() - 200 days ...)
--       -> accepted, silently
--   resolve_membership_at(today - 100)     -> tickers=('GHOST',)
--   DELETE FROM watchlist_history WHERE ticker='GHOST'
--       -> ERROR: watchlist_history is append-only
--
-- So a fabricated event is served as authoritative history AND is
-- permanent: the append-only guard then refuses every correction. The
-- other guards make this failure worse rather than better.
--
-- Reachable exactly like the TRUNCATE case. `db_query_cr.sh --commit` runs
-- arbitrary SQL as the SAME database role the application uses, so no
-- privilege grant can separate "the app recording a change" from "an
-- operator typing an INSERT". The discriminator has to be HOW the row
-- arrived, not who sent it.
--
-- `pg_trigger_depth()` is that discriminator, measured rather than assumed:
--
--   client writes `watchlists`, trigger writes here   -> depth 2
--   client writes here directly                       -> depth 1
--
-- An "only while the log is still empty" test was tried first and is
-- WRONG, also measured: a BEFORE INSERT row trigger sees rows written
-- earlier by the SAME statement (of three rows, the second sees one and
-- the third sees two), so it would admit the seed's first row and refuse
-- the rest. The seed declares itself instead, below.
CREATE OR REPLACE FUNCTION watchlist_history_is_recorded_not_authored()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    -- Written by trg_watchlists_membership or trg_watchlists_truncate.
    IF pg_trigger_depth() >= 2 THEN
        RETURN NEW;
    END IF;
    IF COALESCE(
           current_setting('watchlist_history.allow_direct_insert', TRUE), 'off'
       ) = 'on' THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION
        'watchlist_history records membership changes; it does not accept '
        'them. Change `watchlists` and let trg_watchlists_membership write '
        'the event, so the two cannot disagree. A row inserted here that '
        '`watchlists` never agreed to is served as authoritative history '
        'and can never be corrected, because UPDATE and DELETE are refused. '
        'The migration seed, and a test that must fabricate a row, declare '
        'it: SET LOCAL watchlist_history.allow_direct_insert = ''on'';';
END;
$$;

DROP TRIGGER IF EXISTS trg_watchlist_history_insert_guard ON watchlist_history;
CREATE TRIGGER trg_watchlist_history_insert_guard
    BEFORE INSERT ON watchlist_history
    FOR EACH ROW EXECUTE FUNCTION watchlist_history_is_recorded_not_authored();

-- TRUNCATE was deliberately left open here so the integration suite could
-- isolate, and that was wrong (Codex P2 on `f94ce61`). Truncating this table
-- while `watchlists` stays populated does not merely lose history -- it
-- produces a confident wrong answer. Reproduced on a live server:
--
--   watchlists 1 row (ACME, active) | watchlist_history truncated
--   resolve_membership_at(today) -> tickers=()  resolution='exact'
--
-- Empty, and asserted as EXACT, because `_HORIZON_SQL` reads
-- max(recorded_at) of the seed rows and there are now none to find. Every
-- replay silently loses its analog universe and nothing says so. Reachable
-- the same way the `watchlists` truncate is: `db_query_cr.sh --commit` runs
-- arbitrary SQL, and a multi-table reset is exactly the shape that catches
-- this table by accident.
--
-- Refused rather than recorded, the opposite of the `watchlists` truncate
-- above, because the two differ in what truncation MEANS. Emptying
-- `watchlists` is a real membership change with a correct representation --
-- close every open interval. Emptying the log is not a membership change at
-- all; it is the destruction of the record, and there is nothing to write.
--
-- The test suite gets an explicit, transaction-scoped opt-in rather than a
-- standing hole. `SET LOCAL` cannot outlive its transaction, so it can be
-- neither forgotten nor inherited by a later statement.
CREATE OR REPLACE FUNCTION watchlist_history_truncate_is_refused()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    IF COALESCE(
           current_setting('watchlist_history.allow_truncate', TRUE), 'off'
       ) = 'on' THEN
        RETURN NULL;
    END IF;
    RAISE EXCEPTION
        'watchlist_history is append-only; TRUNCATE is not permitted. It '
        'would leave watchlists populated while the resolver reports an '
        'empty universe AND labels it exact, because the seed horizon is '
        'gone with the rows. A test that must reset the table declares it: '
        'SET LOCAL watchlist_history.allow_truncate = ''on'';';
END;
$$;

DROP TRIGGER IF EXISTS trg_watchlist_history_no_truncate ON watchlist_history;
CREATE TRIGGER trg_watchlist_history_no_truncate
    BEFORE TRUNCATE ON watchlist_history
    FOR EACH STATEMENT EXECUTE FUNCTION watchlist_history_truncate_is_refused();

-- A row trigger does not fire on TRUNCATE -- Postgres does not treat
-- truncation as row deletes -- so clearing `watchlists` left every open
-- interval unclosed and the resolver went on reporting members of a table
-- with no rows in it. Reproduced on a live server (Codex P2 on `7fba374`):
--
--   before truncate:  watchlists 1 | history 1
--   after  truncate:  watchlists 0 | history 1   <- the add, never closed
--
-- An earlier comment here called truncation unreachable from application
-- code and left it at that. Unreachable from the APPLICATION is not
-- unreachable: `scripts/db_query_cr.sh --commit` runs arbitrary SQL.
--
-- Recorded rather than refused, because the integration suite truncates to
-- isolate and refusing would break the one legitimate caller. It is a
-- STATEMENT trigger, fired BEFORE so the rows are still readable, and it
-- closes only intervals that are still open -- an already-removed row has
-- its remove and must not get a second one.
CREATE OR REPLACE FUNCTION watchlists_record_truncate()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO watchlist_history
        (user_id, ticker, action, effective_at, source, in_brief, in_insight, signals)
    SELECT user_id, ticker, 'remove', clock_timestamp(),
           source, in_brief, in_insight, signals
      FROM watchlists
     WHERE removed_at IS NULL;
    RETURN NULL;
END;
$$;

DROP TRIGGER IF EXISTS trg_watchlists_truncate ON watchlists;
CREATE TRIGGER trg_watchlists_truncate
    BEFORE TRUNCATE ON watchlists
    FOR EACH STATEMENT EXECUTE FUNCTION watchlists_record_truncate();

-- One-shot seed from current `watchlists` state. added_at, and a
-- non-null removed_at, are genuine; what cannot be recovered is an
-- interval a re-add already erased — hence origin='seed'.
--
-- The guard is "history is entirely empty", not "no seed rows exist".
-- On a fresh database `watchlists` is empty, so a seed-row guard would
-- write nothing and stay satisfiable forever: a later apply, after the
-- trigger had recorded real adds, would seed on top of them and
-- duplicate every active ticker's add event.
-- When observation began, recorded independently of whether the seed found
-- anything to record.
--
-- The horizon was derived from the newest seed ROW, which is only the same
-- thing when the seed wrote rows. Against a database whose `watchlists` was
-- already empty -- its rows hard-deleted before any of this existed -- the
-- seed writes nothing, `max(recorded_at)` is NULL, and every pre-install
-- cutoff is reported `exact`. Reproduced (Codex P2 on `fab26ec`):
--
--   watchlists 0 | watchlist_history 0 | horizon NULL
--   resolve_membership_at(2026-04-01) -> tickers=()  resolution='exact'
--
-- An empty universe asserted as precise, about a period nobody was watching.
-- Pre-install membership is unrecoverable whether or not the seed found rows,
-- so the horizon belongs to the INSTALL, not to the seed's output.
--
-- This is also why a fresh database reports pre-install dates as
-- `approximate` rather than `exact`: nothing here can distinguish "never had
-- members" from "had members, deleted before we were recording", and
-- over-warning is the side of that error to be on.
--
-- ON CONFLICT DO NOTHING so a re-apply keeps the ORIGINAL install time. A
-- horizon that moved forward on every apply would silently re-mark settled
-- history as approximate.
CREATE TABLE IF NOT EXISTS watchlist_history_origin (
    singleton    BOOLEAN     PRIMARY KEY DEFAULT TRUE CHECK (singleton),
    installed_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

INSERT INTO watchlist_history_origin (singleton) VALUES (TRUE)
    ON CONFLICT (singleton) DO NOTHING;

-- One immutable fact. Losing it re-opens the hole above, so it is protected
-- like the log: no UPDATE, no DELETE, no TRUNCATE. There is no test opt-in
-- because no test needs to reset it -- the install time is a property of the
-- database, not of a test's fixture state.
DROP TRIGGER IF EXISTS trg_watchlist_history_origin_immutable ON watchlist_history_origin;
CREATE TRIGGER trg_watchlist_history_origin_immutable
    BEFORE UPDATE OR DELETE ON watchlist_history_origin
    FOR EACH ROW EXECUTE FUNCTION watchlist_history_is_append_only();

DROP TRIGGER IF EXISTS trg_watchlist_history_origin_no_truncate ON watchlist_history_origin;
CREATE TRIGGER trg_watchlist_history_origin_no_truncate
    BEFORE TRUNCATE ON watchlist_history_origin
    FOR EACH STATEMENT EXECUTE FUNCTION watchlist_history_is_append_only();

-- The seed is a plain INSERT and the append-only trigger covers only
-- UPDATE and DELETE, so it does not pass through
-- `watchlist_history_assert_recordable` the way every live write does. A
-- row written BEFORE this schema existed, when a future-dated or inverted
-- `removed_at` was still accepted, would therefore be copied into the log
-- unchecked -- and `watchlists` reads such a row as removed immediately
-- while the log would not apply it until its date arrives, with the
-- resolution still labelled `exact` (Codex P2 on `7fba374`).
--
-- Refused rather than repaired: the correct value is not inferable here,
-- and seeding an append-only log with an event its own source cannot
-- express is the one thing this table exists to prevent. The apply fails,
-- the operator fixes the data, the apply runs again.
--
-- Measured against production 2026-09-26: 18 rows, 2 removed, 0
-- future-dated, 0 inverted, newest removal 2026-04-30 -- so this changes
-- nothing about the real seed. It is for the database whose contents
-- cannot be checked from here.
DO $$
DECLARE
    unseedable INTEGER;
    sample     TEXT;
BEGIN
    -- Only when the seed below will actually run; a re-apply must not
    -- start failing over rows it already declined to seed.
    IF EXISTS (SELECT 1 FROM watchlist_history) THEN
        RETURN;
    END IF;
    SELECT count(*), min(ticker || ' (added_at=' || added_at ||
                         ', removed_at=' || COALESCE(removed_at::text, 'NULL') || ')')
      INTO unseedable, sample
      FROM watchlists
     WHERE added_at > clock_timestamp()
        OR removed_at > clock_timestamp()
        OR (removed_at IS NOT NULL AND removed_at < added_at);
    IF unseedable > 0 THEN
        RAISE EXCEPTION
            '% watchlists row(s) cannot be seeded into watchlist_history: a '
            'future-dated or inverted timestamp is an event the source table '
            'cannot express, so the log would disagree with it from the moment '
            'it is written. First: %. Correct the row(s) and re-apply.',
            unseedable, sample;
    END IF;
END
$$;

-- The seed is the one INSERT here that no trigger writes, so it declares
-- itself to trg_watchlist_history_insert_guard. Session-scoped (`FALSE`)
-- rather than SET LOCAL, because `psql -f` runs each statement in its own
-- transaction, where SET LOCAL is discarded with a warning and the seed
-- would be refused by its own schema. Reset on the far side.
SELECT set_config('watchlist_history.allow_direct_insert', 'on', FALSE);

INSERT INTO watchlist_history
    (user_id, ticker, action, effective_at, origin, source, in_brief, in_insight, signals)
SELECT s.user_id, s.ticker, s.action, s.effective_at, 'seed',
       s.source, s.in_brief, s.in_insight, s.signals
  FROM (
        SELECT user_id, ticker, 'add' AS action, added_at AS effective_at,
               source, in_brief, in_insight, signals
          FROM watchlists
        UNION ALL
        SELECT user_id, ticker, 'remove', removed_at,
               source, in_brief, in_insight, signals
          FROM watchlists WHERE removed_at IS NOT NULL
       ) s
 WHERE NOT EXISTS (SELECT 1 FROM watchlist_history);

SELECT set_config('watchlist_history.allow_direct_insert', 'off', FALSE);
-- ATOMIC-END watchlist history


-- ─────────────────────────────────────────────────────────
-- TICKER CALIBRATION (Phase 0.6)
-- Per-ticker, quarterly-refreshed thresholds for the multi-tf signal
-- evaluator. Replaces the universal-across-all-tickers THRESHOLDS dict
-- that hard-coded 0.5% as "clean at 60m" for SPY, QQQ, and IWM alike
-- (their typical ATR_60m differs ~2× across them). See
-- docs/plans/SIGNAL_QUALITY_TEST_PLAN.md §3 caveats and Phase 0.6.
--
-- Refresh cadence: quarterly (1st of Jan / Apr / Jul / Oct at 02:00 ET)
-- via the `calibrate-thresholds` Cloud Run Job. Manual override is
-- always available via `gcloud run jobs execute calibrate-thresholds`.
-- ─────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS ticker_calibration (
    ticker             VARCHAR(10)  NOT NULL,
    calibration_date   DATE         NOT NULL,
    lookback_days      INTEGER      NOT NULL DEFAULT 60,

    -- ATR median per timeframe, expressed as % of price (e.g. 0.045 = 0.045%)
    -- Used to scale per-tf clean/wrong/noise thresholds: clean = atr_60m_median × 1.0
    atr_5m_median      DOUBLE PRECISION,
    atr_15m_median     DOUBLE PRECISION,
    atr_30m_median     DOUBLE PRECISION,
    atr_60m_median     DOUBLE PRECISION,
    atr_90m_median     DOUBLE PRECISION,
    atr_120m_median    DOUBLE PRECISION,
    atr_240m_median    DOUBLE PRECISION,

    -- RVOL distribution (relative volume vs 20-day average) — used by the
    -- per-ticker RVOL filter band proposed in §3.4.
    rvol_p25           DOUBLE PRECISION,
    rvol_p50           DOUBLE PRECISION,
    rvol_p75           DOUBLE PRECISION,
    rvol_p95           DOUBLE PRECISION,

    -- RSI distribution (regime indicator) — sanity-check that the
    -- universal CALL_RSI_RANGE / PUT_RSI_RANGE constants in lib/strategies/
    -- config.py are still appropriate for THIS ticker.
    rsi_p10            DOUBLE PRECISION,
    rsi_p25            DOUBLE PRECISION,
    rsi_p50            DOUBLE PRECISION,
    rsi_p75            DOUBLE PRECISION,
    rsi_p90            DOUBLE PRECISION,

    -- Computed clean / wrong / noise thresholds per timeframe (in % of price).
    -- JSONB so future timeframes can be added without schema migration.
    -- Shape: {"5m": {"clean": 0.07, "wrong": -0.10, "noise": 0.05},
    --         "15m": {"clean": 0.10, ...}, ...}
    threshold_clean    JSONB,
    threshold_wrong    JSONB,
    threshold_noise    JSONB,

    -- Per-ticker RVOL filter band (computed from rvol_p25 / rvol_p75)
    rvol_min           DOUBLE PRECISION,
    rvol_max           DOUBLE PRECISION,

    -- Per-ticker ATR-expansion multiplier for the chop-vs-trend gate
    -- proposed in Phase 0.7.1. Replaces the hard-coded 1.3× factor.
    atr_expansion_x    DOUBLE PRECISION DEFAULT 1.3,

    -- Audit metadata
    n_bars_used        INTEGER,                    -- how many 1-min bars went into the calibration
    earliest_bar_date  DATE,
    latest_bar_date    DATE,
    inserted_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    PRIMARY KEY (ticker, calibration_date)
);

CREATE INDEX IF NOT EXISTS idx_ticker_calibration_recent
    ON ticker_calibration (ticker, calibration_date DESC);

-- 2026-05-10 (#250) drift guard. When a quarterly calibration produces
-- a value > 2σ from the rolling 4-row mean for any percentile column,
-- the row is written but flagged. Live resolver in
-- lib/strategies/calibration.py falls back to Tier-B (universal) when
-- drift_flagged=TRUE so a single anomalous calibration window doesn't
-- whipsaw production thresholds. Values > 3σ refuse the write entirely
-- (must --force to override). See scripts/calibrate_thresholds.py
-- _check_drift() for the implementation.
ALTER TABLE ticker_calibration
    ADD COLUMN IF NOT EXISTS drift_flagged BOOLEAN DEFAULT FALSE;


-- ─────────────────────────────────────────────────────────
-- EXIT_CONFIG_OVERRIDES: per-ticker target/stop/time overrides
-- (Track A G.P0.14 — 2026-05-08 audit recommendation)
--
-- The audit's MFE/MAE-based per-ticker calibration found that the
-- universal `lib/config.py:ExitConfig` defaults (target=0.003 / stop=
-- 0.0015) are 1.5–2× too wide for SPY/IWM/QQQ. With the recommended
-- per-ticker targets, QQQ's mean per-trade return flips from −0.0005%
-- to +0.0127% (counterfactual replay over 50 days of cached intraday).
--
-- Read pattern: latest snapshot per ticker, like ticker_calibration.
-- See lib/strategies/exit_config_overrides.py for the read-side helpers.
-- Write pattern: PR-E1 seeds initial values; PR-E7 (quarterly job)
-- writes refreshed values via INSERT ... ON CONFLICT DO UPDATE.
-- ─────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS exit_config_overrides (
    ticker             VARCHAR(10)  NOT NULL,
    calibration_date   DATE         NOT NULL,

    -- Per-ticker exit thresholds. NULL means "use the lib/config.py
    -- ExitConfig default for this knob" — the resolver in
    -- exit_config_overrides.py treats NULL as Tier-A miss and falls
    -- back to Tier-B.
    call_target        DOUBLE PRECISION,   -- e.g. 0.00301 = +30 bps
    put_target         DOUBLE PRECISION,
    call_stop          DOUBLE PRECISION,
    put_stop           DOUBLE PRECISION,
    call_time_stop     INTEGER,            -- minutes
    put_time_stop      INTEGER,

    -- Walk-forward calibration sweep: per-ticker consecutive-bar
    -- pressure window. NULL = use the SignalConfig default.
    consecutive_periods INTEGER,

    -- PR-E3: per-ticker dropped strategy conditions (e.g.
    -- ['stoch_rsi_overbought', 'rsi_overbought_zone'] for IWM/QQQ MR PUT).
    -- NULL = use the strategy's full condition list.
    disabled_conditions JSONB,

    -- Audit 2026-05-08 G.P1.4 follow-up: per-ticker blue-sky synth offset
    -- in ATR units, used by lib/agents/trade_planner.select_trigger_and_regime
    -- when every historical level is cleared by pre-market. Calibrated
    -- from the per-ticker median/mean (RTH high − pre_high)/ATR
    -- distribution on gap-up days. NULL → falls back to the global
    -- default `_BLUE_SKY_ATR_OFFSET` in trade_planner.py.
    blue_sky_atr_offset DOUBLE PRECISION,

    notes              TEXT,
    inserted_at        TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    PRIMARY KEY (ticker, calibration_date)
);

-- Migration for existing instances. Idempotent.
ALTER TABLE exit_config_overrides
    ADD COLUMN IF NOT EXISTS blue_sky_atr_offset DOUBLE PRECISION;

-- Audit 2026-05-08 G.P1.19: per-ticker direction kill switch.
-- `disabled_directions` JSONB column carries a list like ["PUT"] or
-- ["CALL"] for tickers where one side should not fire at all (until
-- the condition set is rebuilt — temporary disable, not a permanent
-- ban). Read at lib/signals.py:evaluate_signal; alerts return None
-- for the disabled side regardless of score.
ALTER TABLE exit_config_overrides
    ADD COLUMN IF NOT EXISTS disabled_directions JSONB;

-- Walk-forward calibration sweep: per-ticker consecutive-bar window.
-- Written by scripts/run_param_sweep.py; read by
-- lib/strategies/exit_config_overrides.py:get_consecutive_periods().
ALTER TABLE exit_config_overrides
    ADD COLUMN IF NOT EXISTS consecutive_periods INTEGER;

CREATE INDEX IF NOT EXISTS idx_exit_config_overrides_recent
    ON exit_config_overrides (ticker, calibration_date DESC);

-- Initial seed from docs/audit/2026-05-08/recommended_per_ticker_config.json.
-- Idempotent: re-applying schema.sql leaves later quarterly snapshots
-- untouched (PRIMARY KEY conflict → DO NOTHING).
INSERT INTO exit_config_overrides (
    ticker, calibration_date,
    call_target, put_target, call_stop, put_stop,
    call_time_stop, put_time_stop, notes
) VALUES
    ('SPY', '2026-05-08', 0.00184, 0.00202, 0.00075, 0.00075, 25, 25,
     'Audit 2026-05-08 (90-day MFE/MAE p70/p25, n=555). MR-only universe; momentum did not fire.'),
    ('IWM', '2026-05-08', 0.00281, 0.00249, 0.00077, 0.00100, 20, 25,
     'Audit 2026-05-08 (90-day MFE/MAE p70/p25, n=493). MR-only universe; momentum did not fire.'),
    ('QQQ', '2026-05-08', 0.00301, 0.00238, 0.00075, 0.00075, 20, 25,
     'Audit 2026-05-08 (90-day MFE/MAE p70/p25, n=544). Counterfactual: mean per-trade return −0.0005% → +0.0127%.')
ON CONFLICT (ticker, calibration_date) DO NOTHING;

-- Audit 2026-05-08 G.P1.4 follow-up: blue-sky synth offset seed.
-- Derived from db-query.yml run 25588221502 — 12-month window of
-- gap-up days where pre_high IS NOT NULL, computing per-ticker median
-- and mean of (RTH high − pre_high)/ATR. n_extension_events were
-- 7-9 per ticker so values rounded to 0.05 grid for stability:
--
--   Ticker | mean ext | median ext | p75 ext | seeded
--   SPY    | 0.137    | 0.098      | 0.197   | 0.15
--   IWM    | 0.142    | 0.072      | 0.211   | 0.15
--   QQQ    | 0.178    | 0.180      | 0.227   | 0.20
--
-- Conservative rule: use the mean for SPY/IWM (similar distributions)
-- and bump QQQ slightly higher because its median > mean indicates a
-- right-skewed extension distribution (more big follow-throughs).
UPDATE exit_config_overrides
   SET blue_sky_atr_offset = 0.15
 WHERE ticker IN ('SPY', 'IWM') AND calibration_date = '2026-05-08'
   AND blue_sky_atr_offset IS NULL;
UPDATE exit_config_overrides
   SET blue_sky_atr_offset = 0.20
 WHERE ticker = 'QQQ' AND calibration_date = '2026-05-08'
   AND blue_sky_atr_offset IS NULL;

-- Audit 2026-05-08 G.P0.13: drop stoch_rsi_overbought + rsi_overbought_zone
-- from MR PUT scoring on IWM and QQQ specifically. Track E measured these
-- factors anti-correlated with PUT success on those tickers but not SPY,
-- so the drop is per-ticker not global. Live read by lib/signals.py:
-- evaluate_signal via lib/strategies/exit_config_overrides at fire time.
-- PR #329 added the column + live-read code; the IWM/QQQ-specific seed
-- values were never landed. Backfilling now (incident 2026-05-09 caught
-- this drift while investigating disabled_directions).
UPDATE exit_config_overrides
   SET disabled_conditions = '["stoch_rsi_overbought", "rsi_overbought_zone"]'::jsonb
 WHERE ticker IN ('IWM', 'QQQ') AND calibration_date = '2026-05-08'
   AND disabled_conditions IS NULL;

-- NOTE: The QQQ disabled_directions=["PUT"] seed that previously lived
-- here was REMOVED in incident-2026-05-09. A static direction kill switch
-- is too blunt — it suppresses every PUT regardless of daily bias. The
-- 11.1% MR PUT win-rate that justified G.P1.19 was measured pre-PR-#329
-- (before above_vwap was dropped from MR PUT scoring). Future
-- suppression should go through condition-level surgery (the
-- disabled_conditions block above) or a daily-bias-aware mechanism, NOT
-- a static gate. The disabled_directions COLUMN remains in case that
-- mechanism wants it later, but no rows seed it as of this commit.


-- ─────────────────────────────────────────────────────────
-- HISTORICAL_SIGNALS: parallel-strategy support (Phase 0.7)
-- ─────────────────────────────────────────────────────────
-- The historical_signals table is now populated by TWO different signal
-- generators that share an indicator pipeline but encode opposite CALL
-- logic:
--   * 'momentum'       — MarketAnalyzer.generate_technical_signals
--                        (CALL = consec_UP + above_VWAP + above_EMA9 + RSI 25-50)
--   * 'mean_reversion' — lib.signals.evaluate_signal
--                        (CALL = consec_DOWN + below_VWAP + below_EMAs + RSI 25-50)
--
-- Per Phase 0.7's Option B (keep both as parallel research paths), every
-- row carries a `strategy` tag. Existing rows backfill as 'momentum'
-- (status quo — only MarketAnalyzer wrote here before this migration).
--
-- See docs/plans/SIGNAL_QUALITY_TEST_PLAN.md §3.8-3.9 for the apples-to-
-- apples comparison showing the strategies are COMPLEMENTARY, not one-
-- strictly-better. Different (ticker, direction) classes favor different
-- strategies depending on regime.
-- ─────────────────────────────────────────────────────────

-- Step 1: Add the strategy column. Existing rows (all written by
-- MarketAnalyzer) backfill as 'momentum' via the DEFAULT.
ALTER TABLE historical_signals
    ADD COLUMN IF NOT EXISTS strategy VARCHAR(16) NOT NULL DEFAULT 'momentum';

-- Step 2: Add CHECK constraint (idempotent — drop+re-add).
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM pg_constraint
         WHERE conname = 'historical_signals_strategy_check'
    ) THEN
        ALTER TABLE historical_signals
            DROP CONSTRAINT historical_signals_strategy_check;
    END IF;
    ALTER TABLE historical_signals
        ADD CONSTRAINT historical_signals_strategy_check
        CHECK (strategy IN ('momentum','mean_reversion'));
END $$;

-- Step 3: Extend the PRIMARY KEY to (ticker, entry_time, strategy).
-- Both strategies can fire on the same bar minute — today's 5/1 morning
-- audit showed 182 minutes where both fired the same ticker, with 78.6%
-- of those firing OPPOSITE directions. The original PK (ticker, entry_time)
-- would force them to clobber each other on upsert.
DO $$
BEGIN
    -- Drop the old (ticker, entry_time) PK if it exists in that exact form.
    IF EXISTS (
        SELECT 1 FROM information_schema.table_constraints tc
        JOIN information_schema.key_column_usage kcu
          ON tc.constraint_name = kcu.constraint_name
         AND tc.table_name = kcu.table_name
        WHERE tc.table_name = 'historical_signals'
          AND tc.constraint_type = 'PRIMARY KEY'
          AND kcu.column_name = 'entry_time'
    ) AND NOT EXISTS (
        -- Skip if the new strategy-aware PK already exists.
        SELECT 1 FROM information_schema.key_column_usage kcu
        JOIN information_schema.table_constraints tc
          ON tc.constraint_name = kcu.constraint_name
        WHERE tc.table_name = 'historical_signals'
          AND tc.constraint_type = 'PRIMARY KEY'
          AND kcu.column_name = 'strategy'
    ) THEN
        ALTER TABLE historical_signals
            DROP CONSTRAINT historical_signals_pkey;
        ALTER TABLE historical_signals
            ADD CONSTRAINT historical_signals_pkey
            PRIMARY KEY (ticker, entry_time, strategy);
    END IF;
END $$;

-- Per-strategy queries get their own covering index. The existing
-- idx_historical_signals_ticker_time still serves strategy-agnostic
-- queries (ranker, charts page) unchanged.
CREATE INDEX IF NOT EXISTS idx_historical_signals_strategy_time
    ON historical_signals (strategy, ticker, entry_time DESC);


-- ─────────────────────────────────────────────────────────
-- SIGNAL_METRICS — Phase 0.5 productionized analysis pipeline
-- ─────────────────────────────────────────────────────────
-- Persisted output of `scripts/signal_quality_report.py`. Replaces the
-- throwaway CSV-based analysis (`scripts/_signal_eval_v*.py`) with a
-- queryable, scheduled, regression-alarmed source of truth for signal
-- quality measurement.
--
-- One row per (ticker, entry_time, strategy) — same composite key as
-- historical_signals so the join is trivial:
--    SELECT h.*, m.cls_60m, m.mfe_60m_atrs
--      FROM historical_signals h
--      JOIN signal_metrics m USING (ticker, entry_time, strategy)
--
-- `status='pending'` rows are intra-day rolling estimates (the 60m/90m/
-- 120m/240m windows haven't closed yet). The hourly Cloud Run Job
-- promotes them to `status='final'` once the windows complete. Phase
-- 0.5 weekly QA reports query only `status='final'`.
--
-- Classification labels (cls_*) match scripts/signal_quality_report.py:
--    'CLEAN_HIT'        — return ≥ +CLEAN_PCT (favorable)
--    'WRONG_DIRECTION'  — return ≤ -CLEAN_PCT (adverse)
--    'NOISE'            — abs(return) < NOISE_PCT
--    'MIXED'            — between NOISE_PCT and CLEAN_PCT
--    'INSUFFICIENT_DATA'— window not yet closed (rolling mode only)

CREATE TABLE IF NOT EXISTS signal_metrics (
    ticker            VARCHAR(10)      NOT NULL,
    entry_time        TIMESTAMPTZ      NOT NULL,
    strategy          VARCHAR(16)      NOT NULL DEFAULT 'momentum',

    evaluated_at      TIMESTAMPTZ      NOT NULL DEFAULT NOW(),

    -- Per-timeframe classification (one of CLEAN_HIT, WRONG_DIRECTION,
    -- NOISE, MIXED, INSUFFICIENT_DATA). VARCHAR(20) leaves headroom for
    -- adding labels without a migration.
    cls_5m            VARCHAR(20),
    cls_15m           VARCHAR(20),
    cls_30m           VARCHAR(20),
    cls_60m           VARCHAR(20),
    cls_90m           VARCHAR(20),
    cls_120m          VARCHAR(20),
    cls_240m          VARCHAR(20),

    -- The shortest timeframe at which the signal classified CLEAN_HIT,
    -- or NULL if no timeframe was clean. Used by the weekly QA report
    -- to surface "fast vs slow" winners.
    best_tf           VARCHAR(8),

    -- Per-timeframe MFE-style returns (favorable excursion as fraction,
    -- e.g. 0.012 = +1.2%). Sign convention matches the source row's
    -- direction — already converted from raw return so CALL and PUT
    -- can be classified with the same threshold.
    return_5m         DOUBLE PRECISION,
    return_15m        DOUBLE PRECISION,
    return_30m        DOUBLE PRECISION,
    return_60m        DOUBLE PRECISION,
    return_90m        DOUBLE PRECISION,
    return_120m       DOUBLE PRECISION,
    return_240m       DOUBLE PRECISION,

    -- Volatility context — used to unit-normalize the MFE so signals
    -- on a 0.3% ATR ticker (SPY) and a 2.5% ATR ticker (small-cap) are
    -- comparable.
    atr_5m_pct        DOUBLE PRECISION,
    mfe_60m_atrs      DOUBLE PRECISION,

    status            VARCHAR(12)      NOT NULL DEFAULT 'final'
                      CHECK (status IN ('final','pending')),

    PRIMARY KEY (ticker, entry_time, strategy)
);

CREATE INDEX IF NOT EXISTS idx_signal_metrics_evaluated_at
    ON signal_metrics (evaluated_at DESC);

CREATE INDEX IF NOT EXISTS idx_signal_metrics_status_eval
    ON signal_metrics (status, evaluated_at DESC);


-- ─────────────────────────────────────────────────────────
-- TIMEFRAME TAGS — Phase 1
-- ─────────────────────────────────────────────────────────
-- Hypothesis: different signals work on different timeframes — a 5m
-- scalp setup, a 15m breakout, and a 60m trend-continuation are not
-- the same trade and shouldn't be exited on the same time-stop.
--
-- timeframe_tag values:    '5m' | '15m' | '30m' | '60m' | '90m' | '120m' | '240m'
-- expected_hold_min:       upper bound of the timeframe bucket (planned holding period)
--
-- The heuristic that populates these columns lives in
-- lib/strategies/timeframe.py and is intentionally a documented
-- placeholder — it'll be refined from signal_metrics empirical data
-- in a follow-up phase.

ALTER TABLE signal_alerts
    ADD COLUMN IF NOT EXISTS timeframe_tag VARCHAR(8);
ALTER TABLE signal_alerts
    ADD COLUMN IF NOT EXISTS expected_hold_min INTEGER;

ALTER TABLE historical_signals
    ADD COLUMN IF NOT EXISTS timeframe_tag VARCHAR(8);
ALTER TABLE historical_signals
    ADD COLUMN IF NOT EXISTS expected_hold_min INTEGER;

-- ─── Phase 1.5 — catalyst-proximity tagging on every signal ────────
-- Signal quality is materially modified by proximity to known catalyst
-- events (FOMC/CPI/NFP/PCE/GDP, earnings, material 8-Ks). These six
-- columns enrich each fired signal with the closest scheduled or
-- recently-released catalyst so downstream analysis (Phase 0.5 weekly
-- QA, Phase 4 reweighting, Phase 2 cooldown) can stratify by
-- proximity_bucket. Population logic lives in
-- lib/strategies/catalyst_proximity.py — pure helpers + lru_cache'd
-- DB lookup keyed on (ticker, ts.floor('5min')).
--
-- proximity_bucket values:
--   'imminent'  ≤30 min before event      'post'     1-3 h after event
--   'pre'       30 min - 2 h before       'next_day' 3-24 h after event
--   'during'    0-60 min after event       'quiet'   nothing in window
--
-- catalyst_session: which US session the driving event sits in. Lets
-- the analysis separate pre-market 8:30 ET releases (CPI/NFP) from
-- intraday 14:00 ET releases (FOMC) from post-market earnings.
--
-- *_catalyst_type values: 'fomc' | 'cpi' | 'nfp' | 'pce' | 'gdp' |
--   'ism' | 'retail_sales' | 'jobless_claims' | 'beige_book' |
--   'fed_speaker' | 'earnings_pre' | 'earnings_post' | 'sec_8k'

ALTER TABLE signal_alerts
    ADD COLUMN IF NOT EXISTS next_catalyst_min   INTEGER,
    ADD COLUMN IF NOT EXISTS next_catalyst_type  VARCHAR(20),
    ADD COLUMN IF NOT EXISTS last_catalyst_min   INTEGER,
    ADD COLUMN IF NOT EXISTS last_catalyst_type  VARCHAR(20),
    ADD COLUMN IF NOT EXISTS catalyst_session    VARCHAR(12),
    ADD COLUMN IF NOT EXISTS proximity_bucket    VARCHAR(12);

ALTER TABLE historical_signals
    ADD COLUMN IF NOT EXISTS next_catalyst_min   INTEGER,
    ADD COLUMN IF NOT EXISTS next_catalyst_type  VARCHAR(20),
    ADD COLUMN IF NOT EXISTS last_catalyst_min   INTEGER,
    ADD COLUMN IF NOT EXISTS last_catalyst_type  VARCHAR(20),
    ADD COLUMN IF NOT EXISTS catalyst_session    VARCHAR(12),
    ADD COLUMN IF NOT EXISTS proximity_bucket    VARCHAR(12);


-- ─── Exit-watcher columns — entry/exit lifecycle on signal_alerts ──
-- Persists the resolution of each signal: when/why/at-what-price the
-- position was closed. Filled in by gcp/signal_monitor.py:_persist_exit
-- when the in-memory exit-watcher fires a TARGET HIT / TIME STOP /
-- RSI EXTREME alert. is_open lets analytics filter for live-this-minute
-- positions without scanning the whole table.
--
-- exit_reason values:
--   target_hit   — price reached call_target / put_target before time stop
--                  (set by gcp/signal_monitor.py:_persist_exit during the
--                   live in-process exit-watcher loop)
--   time_stop    — call_time_stop / put_time_stop minutes elapsed
--                  (set by gcp/signal_monitor.py:_persist_exit)
--   rsi_extreme  — RSI crossed call_rsi_exit (>=80) / put_rsi_exit (<=20)
--                  (set by gcp/signal_monitor.py:_persist_exit)
--   eod_close    — position still open at session close (16:00 ET); the
--                  in-process watcher only resolves while the SignalMonitor
--                  process is alive, so anything still open at close gets
--                  swept by the daily Cloud Run Job
--                  gcp/signal_monitor_eod_resolver.py at 16:30 ET / 20:30
--                  UTC (cron: 30 16 * * 1-5 America/New_York). Per Track D
--                  audit § 2 / G.P0.10 — implements the schema-anticipated
--                  fallback that previously left ~1,209 alerts with
--                  exit_ts NULL.

ALTER TABLE signal_alerts
    ADD COLUMN IF NOT EXISTS exit_ts          TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS exit_reason      VARCHAR(32),
    ADD COLUMN IF NOT EXISTS exit_price       DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS exit_return_pct  DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS is_open          BOOLEAN;

-- Track D / G.P3.5: default is_open to FALSE for any future ALTER-added
-- row so schema migrations don't silently leave NULL is_open values that
-- force every downstream filter to write `WHERE is_open IS TRUE OR
-- is_open IS NULL`. The persist path in gcp/signal_monitor.py:_persist_signal_alert
-- still writes `is_open=TRUE` explicitly on insert; this DEFAULT only
-- fills in for rows whose persist path forgets the column or for old
-- rows backfilled by ad-hoc UPDATEs.
ALTER TABLE signal_alerts
    ALTER COLUMN is_open SET DEFAULT FALSE;

CREATE INDEX IF NOT EXISTS idx_signal_alerts_open
    ON signal_alerts (ticker, alert_ts) WHERE is_open IS TRUE;


-- ─── Phase 2 — Brief↔Live coordination (visibility-only) ─────────
-- The premarket brief (premarket_analysis) and the live signal monitor
-- run as parallel systems with no coordination layer. On 2026-05-05 they
-- produced opposite directional opinions on QQQ — brief said PUT, live
-- fired CALL at 9:25 and was correct. We need data to decide whether
-- brief-aligned or brief-opposed live signals win more often, so this
-- phase persists the alignment without changing fire behavior.
--
-- brief_bias values match lib/strategies/brief_bias.py:
--   CALL | PUT | NEUTRAL | CONFLICTED | UNAVAILABLE
-- brief_alignment values:
--   aligned     — live direction matches brief bias, brief's stop intact
--   invalidated — live direction matches brief bias, but the session had
--                 already traded through the brief's stop for that side
--                 at fire time (CALL bias: session low <= calls_stop_price;
--                 PUT bias: session high >= puts_stop_price). Added
--                 2026-08-26 (lib/strategies/brief_bias.level_aware_alignment);
--                 rows before that date carry 'aligned' even when breached.
--   opposed     — live direction contradicts brief bias
--   NULL        — bias is NEUTRAL/CONFLICTED/UNAVAILABLE
-- brief_setup_count: 0..5 (the N from "CALL setup (N/5)" in signal_status)

ALTER TABLE signal_alerts
    ADD COLUMN IF NOT EXISTS brief_bias        VARCHAR(16),
    ADD COLUMN IF NOT EXISTS brief_alignment   VARCHAR(16),
    ADD COLUMN IF NOT EXISTS brief_setup_count INTEGER;

-- Phase 1 prereq (issue #404, PR feat/replay-persist-mode):
-- replay-mode signal-monitor writes here too with these tag columns so
-- replay rows are identifiable + queryable but don't pollute live data
-- analysis. Live rows: run_kind='live' (default) AND replay_id IS NULL.
-- Replay rows: run_kind='replay' AND replay_id=<UUID-per-execution>.
-- This unlocks Phase 1 acceptance testing (need full per-fire detail
-- which Cloud Run logs truncate at ~85 records).
ALTER TABLE signal_alerts
    ADD COLUMN IF NOT EXISTS run_kind   VARCHAR(16) NOT NULL DEFAULT 'live',
    ADD COLUMN IF NOT EXISTS replay_id  UUID;

CREATE INDEX IF NOT EXISTS idx_signal_alerts_run_kind
    ON signal_alerts(run_kind) WHERE run_kind != 'live';
CREATE INDEX IF NOT EXISTS idx_signal_alerts_replay_id
    ON signal_alerts(replay_id) WHERE replay_id IS NOT NULL;

-- Provenance on trades, same convention as signal_alerts.run_kind
-- (#820 R3). An earlier revision of scripts/backfill_signals.py wrote
-- 412 simulated trades (entry_time 2026-03-19 .. 2026-04-13, ftfc_score 0,
-- exit_reason target_hit/time_stop, all inserted 2026-04-18 02:59 UTC)
-- with no marker, so they were indistinguishable from resolver-written
-- trades. 'live' (default) | 'replay' | 'backfill'. The default stamps
-- every existing row 'live', the 412 included, and the 432 alerts they
-- join are 'live' for the same reason, so marking them is a separate,
-- count-checked step: gcp/queries/mark_backfill_rows_2026-04-18.sql
-- (attributes measured in production 2026-09-07; raises and commits
-- nothing unless exactly 432 alerts and 412 trades match).
ALTER TABLE trades
    ADD COLUMN IF NOT EXISTS run_kind VARCHAR(16) NOT NULL DEFAULT 'live';

CREATE INDEX IF NOT EXISTS idx_trades_run_kind
    ON trades(run_kind) WHERE run_kind != 'live';

-- The three kinds are the whole taxonomy; a typo ('Live', 'backfil') would
-- be excluded from every reader forever with no error anywhere.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'trades_run_kind_check') THEN
        ALTER TABLE trades DROP CONSTRAINT trades_run_kind_check;
    END IF;
    ALTER TABLE trades
        ADD CONSTRAINT trades_run_kind_check
        CHECK (run_kind IN ('live', 'replay', 'backfill'));
    IF EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'signal_alerts_run_kind_check') THEN
        ALTER TABLE signal_alerts DROP CONSTRAINT signal_alerts_run_kind_check;
    END IF;
    ALTER TABLE signal_alerts
        ADD CONSTRAINT signal_alerts_run_kind_check
        CHECK (run_kind IN ('live', 'replay', 'backfill'));
END $$;

-- Phase 1 direction gate (per docs/audits/2026-05-10-risk-reviewer-validation.md):
-- the live signal_monitor reads insight_reports and decides whether
-- to suppress / downgrade / tag the fire. These columns record the
-- gate's view of each fire so we can post-hoc audit decisions and
-- measure missed-winner rate (shadow mode).
ALTER TABLE signal_alerts
    ADD COLUMN IF NOT EXISTS insight_direction  VARCHAR(8),     -- 'long'/'short'/'flat'/null
    ADD COLUMN IF NOT EXISTS insight_conviction VARCHAR(8),     -- 'low'/'medium'/'high'/null
    ADD COLUMN IF NOT EXISTS insight_regime     VARCHAR(20),    -- 'normal'/'extended'/'orb_only'/null
    ADD COLUMN IF NOT EXISTS gate_action        VARCHAR(16),    -- 'pass'/'suppress'/'downgrade'/'tag'/'annotate'
    ADD COLUMN IF NOT EXISTS gate_reason        TEXT,           -- short label, e.g. 'opposing_weak_vs_plan_long'
    ADD COLUMN IF NOT EXISTS thesis_invalidated BOOLEAN DEFAULT FALSE;

CREATE INDEX IF NOT EXISTS idx_signal_alerts_gate_action
    ON signal_alerts(gate_action) WHERE gate_action IS NOT NULL;

-- RVOL entry gate (docs/audits/PROFITABILITY_REVIEW_2026-08-25.md §10).
-- Shadow-mode verdict recorded at fire time: 'pass' (RVOL >= configured
-- minimum, default 1.0) or 'below'. NULL when the gate ran in 'off' mode
-- or the row predates the gate. In 'enforce' mode suppressed fires are
-- not persisted at all, so this column only ever holds the verdicts of
-- fires that actually went out.
-- 2026-08-27: rows predating the gate were backfilled from the stored
-- fire-time rvol (gcp/queries/backfill_rvol_gate.sql — same pure verdict
-- as rvol_gate_verdict at gate_min=1.0), so NULL now only means the gate
-- ran in 'off' mode after that date.
ALTER TABLE signal_alerts
    ADD COLUMN IF NOT EXISTS rvol_gate VARCHAR(8);

-- Playbook level-state gate (audit 2026-08-26 §15). State of the fire
-- direction's brief leg at fire time ('fresh' / 'triggered' / 'post_t1' /
-- 'invalidated' / 'no_setup') and the opposite leg's state, tracked live
-- with resolver-parity touch semantics (lib/strat_levels.LegStateTracker).
-- NULL = gate 'off', no playbook row for the day, or the row predates the
-- gate. Shadow mode's out-of-sample check is a GROUP BY on these columns.
ALTER TABLE signal_alerts
    ADD COLUMN IF NOT EXISTS level_state VARCHAR(16);
ALTER TABLE signal_alerts
    ADD COLUMN IF NOT EXISTS opp_level_state VARCHAR(16);
-- Widen for the 'post_t1_open' tag added in audit §16 (12 chars exactly —
-- VARCHAR(12) would fit but leaves no headroom for the next state name).
-- No-ops on a fresh install where the column is already VARCHAR(16).
ALTER TABLE signal_alerts
    ALTER COLUMN level_state TYPE VARCHAR(16);
ALTER TABLE signal_alerts
    ALTER COLUMN opp_level_state TYPE VARCHAR(16);

-- Corrected relative volume (audit §16): the bar's volume divided by the
-- MEDIAN volume historically traded at that same minute of the session,
-- over the prior ~20 sessions. The legacy `rvol` column divides by a
-- rolling mean of the SAME session's recent bars, which has no historical
-- reference and reads below 1.0 on 80% of live fires. Both are recorded so
-- the gate can be re-evaluated on a metric that means what it says.
-- NULL when the baseline is unavailable — never a fabricated ratio.
ALTER TABLE signal_alerts
    ADD COLUMN IF NOT EXISTS rvol_mod DOUBLE PRECISION;

-- Fire spacing (audit §16.3). `fire_seq` is this fire's 1-based position in
-- the ticker's day; `min_since_prev_fire` is minutes since that ticker's
-- previous fire (NULL on the first). 91% of ticker-days burn the 5-fire
-- cap in a median 17 minutes across a median 0.16% price range, so later
-- setups cannot fire. Recorded to measure that; no rule reads them yet —
-- the P&L case for de-duplicating repeat fires failed the §14 holdout.
ALTER TABLE signal_alerts
    ADD COLUMN IF NOT EXISTS fire_seq INTEGER;
ALTER TABLE signal_alerts
    ADD COLUMN IF NOT EXISTS min_since_prev_fire DOUBLE PRECISION;

-- Declared-but-unenforced risk controls at fire time (codebase review
-- 2026-08-27, T5). Three controls are configured, validated and never
-- consulted by the live monitor:
--   * risk.max_concurrent_positions (alert_config.json = 1) — nothing reads
--     it; active_positions is only appended to and walked for exits.
--   * risk.daily_loss_limit — IS checked before a fire, but daily_pnl is
--     written only in the exit path, and §16.3 measured the daily cap being
--     burned in a median 17 minutes, so the value read at the check is still
--     0.0 for most fires. It cannot bind intraday as written.
--   * risk.daily_profit_target — referenced only by lib/backtest.py.
-- `concurrent_positions` is what the first control would have capped;
-- `mtm_pnl` is realized + open mark-to-market, the number the second would
-- need to read to bind intraday. Recorded, never enforced: the stop-loss
-- counterfactual (adding the backtest's stop cost −12.70pct over 736 real
-- fires, every swept level worse than none) is why a prudent-looking control
-- gets measured on live data before it is switched on.
ALTER TABLE signal_alerts
    ADD COLUMN IF NOT EXISTS concurrent_positions INTEGER;
ALTER TABLE signal_alerts
    ADD COLUMN IF NOT EXISTS mtm_pnl DOUBLE PRECISION;


-- ─────────────────────────────────────────────────────────
-- BACKTEST PIPELINE (Cloud Run job: backtest-pipeline)
-- ─────────────────────────────────────────────────────────
-- These three tables replace the file-based CSV hand-off the
-- backtest pipeline used when it ran as a GitHub Actions job.
-- scripts/run_backtest.py and scripts/run_timeframe_sweep.py
-- write the "simulate" stage output here; scripts/generate_
-- backtest_report.py reads it back, renders the markdown, and
-- records the run in backtest_reports.
--
-- A pipeline run is identified by a `run_id` UUID generated
-- once in scripts/run_pipeline.py and threaded through every
-- sub-step. Re-running with the same run_id is idempotent
-- (ON CONFLICT DO UPDATE on the natural keys below).

-- backtest_trades — one row per simulated trade. Columns mirror
-- lib/backtest.py:BacktestResult.to_dataframe() plus the run/
-- ticker/mode grouping columns.
CREATE TABLE IF NOT EXISTS backtest_trades (
    run_id         UUID             NOT NULL,
    ticker         VARCHAR(10)      NOT NULL,
    use_strat      BOOLEAN          NOT NULL,
    mode           VARCHAR(8)       NOT NULL,   -- 'base' | 'strat'
    trade_seq      INTEGER          NOT NULL,   -- 0-based trade index within (run_id, ticker, mode)

    -- Columns from BacktestResult.to_dataframe()
    entry_time     TIMESTAMPTZ,
    exit_time      TIMESTAMPTZ,
    direction      VARCHAR(4),                  -- 'CALL' | 'PUT'
    entry_price    DOUBLE PRECISION,
    exit_price     DOUBLE PRECISION,
    exit_reason    VARCHAR(16),                 -- 'target' | 'stop_loss' | 'time_stop' | ...
    base_score     INTEGER,
    strat_bonus    INTEGER,
    total_score    INTEGER,
    position_size  DOUBLE PRECISION,
    return_pct     DOUBLE PRECISION,
    mae            DOUBLE PRECISION,            -- Max Adverse Excursion
    mfe            DOUBLE PRECISION,            -- Max Favorable Excursion
    ftfc_score     DOUBLE PRECISION,            -- FTFC alignment at entry (-1..+1)
    orb_trend      INTEGER,                     -- ORB trend at entry (-1, 0, +1)
    conditions     TEXT,                        -- comma-joined conditions_met

    created_at     TIMESTAMPTZ      NOT NULL DEFAULT NOW(),

    -- trade_seq makes each simulated trade uniquely addressable so a
    -- re-run with the same run_id converges (ON CONFLICT DO UPDATE)
    -- rather than appending duplicates.
    CONSTRAINT uq_backtest_trades UNIQUE (run_id, ticker, mode, trade_seq)
);

CREATE INDEX IF NOT EXISTS idx_backtest_trades_run
    ON backtest_trades (run_id, ticker);

CREATE INDEX IF NOT EXISTS idx_backtest_trades_ticker_created
    ON backtest_trades (ticker, created_at DESC);

-- backtest_sweeps — one row per (timeframe / combo) tested by
-- run_timeframe_sweep.py. Columns mirror the result_to_row()
-- dict that script builds plus the run/ticker grouping columns.
CREATE TABLE IF NOT EXISTS backtest_sweeps (
    run_id         UUID             NOT NULL,
    ticker         VARCHAR(10)      NOT NULL,
    label          VARCHAR(32)      NOT NULL,   -- e.g. '1m', '1m+15m', '5m+30m'
    sweep_type     VARCHAR(16)      NOT NULL,   -- 'single' | 'combo' | 'general_combo'

    trades         INTEGER,
    win_rate       DOUBLE PRECISION,
    avg_win        DOUBLE PRECISION,
    avg_loss       DOUBLE PRECISION,
    pf             DOUBLE PRECISION,            -- profit factor
    expectancy     DOUBLE PRECISION,
    max_dd         DOUBLE PRECISION,            -- max drawdown
    sharpe         DOUBLE PRECISION,

    created_at     TIMESTAMPTZ      NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_backtest_sweeps UNIQUE (run_id, ticker, label)
);

CREATE INDEX IF NOT EXISTS idx_backtest_sweeps_run
    ON backtest_sweeps (run_id, ticker);

CREATE INDEX IF NOT EXISTS idx_backtest_sweeps_ticker_created
    ON backtest_sweeps (ticker, created_at DESC);

-- backtest_reports — one row per pipeline run: the rendered
-- markdown plus structured aggregate metrics for quick querying
-- without re-parsing the markdown.
CREATE TABLE IF NOT EXISTS backtest_reports (
    run_id         UUID             PRIMARY KEY,
    tickers        TEXT[]           NOT NULL,
    report_md      TEXT             NOT NULL,

    -- Aggregate metrics across all tickers in the run (computed in
    -- generate_backtest_report.py from the primary trade set —
    -- strat if available, else base).
    total_trades   INTEGER,
    win_rate       DOUBLE PRECISION,
    expectancy_pct DOUBLE PRECISION,
    sharpe         DOUBLE PRECISION,

    created_at     TIMESTAMPTZ      NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_backtest_reports_created
    ON backtest_reports (created_at DESC);

-- backtest_walk_forward_folds — one row per (run_id, ticker, mode, fold).
-- Stores the per-fold aggregate metrics from WalkForwardValidator.run() so
-- the report can compare mean OOS Sharpe against the in-sample sharpe
-- from backtest_trades. stability_score is denormalised on every row
-- (same value for all folds in a (run_id, ticker, mode)) for simple query
-- patterns — there are only ~16 rows per (run_id, ticker, mode) so the
-- redundancy is negligible.
CREATE TABLE IF NOT EXISTS backtest_walk_forward_folds (
    run_id           UUID             NOT NULL,
    ticker           VARCHAR(10)      NOT NULL,
    use_strat        BOOLEAN          NOT NULL,
    mode             VARCHAR(8)       NOT NULL,    -- 'base' | 'strat'
    fold_index       INTEGER          NOT NULL,    -- 0-based

    train_start      DATE,
    train_end        DATE,
    test_start       DATE,
    test_end         DATE,

    total_trades     INTEGER,
    win_rate         DOUBLE PRECISION,
    profit_factor    DOUBLE PRECISION,
    expectancy       DOUBLE PRECISION,
    sharpe           DOUBLE PRECISION,
    max_dd           DOUBLE PRECISION,
    avg_win          DOUBLE PRECISION,
    avg_loss         DOUBLE PRECISION,

    stability_score  DOUBLE PRECISION,   -- denormalised — same for all folds in a (run_id, ticker, mode)

    created_at       TIMESTAMPTZ      NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_walk_forward_folds UNIQUE (run_id, ticker, mode, fold_index)
);

CREATE INDEX IF NOT EXISTS idx_walk_forward_folds_run
    ON backtest_walk_forward_folds (run_id, ticker);

CREATE INDEX IF NOT EXISTS idx_walk_forward_folds_ticker_created
    ON backtest_walk_forward_folds (ticker, created_at DESC);

-- ─────────────────────────────────────────────────────────
-- WALK_FORWARD_RESULTS: per-(parameter combo) walk-forward sweep output
--
-- Written by scripts/run_param_sweep.py — one row per parameter
-- combination tested, carrying the out-of-sample aggregate metrics and
-- the cross-fold stability_score the strategic selector ranks on. The
-- selected winner per ticker is also written to exit_config_overrides
-- so the live signal monitor picks it up on the next fire.
--
-- Sibling to backtest_sweeps (which sweeps timeframes); this table
-- sweeps strategy parameters with walk-forward validation.
-- ─────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS walk_forward_results (
    run_id              UUID             NOT NULL,
    ticker              VARCHAR(10)      NOT NULL,
    label               VARCHAR(48)      NOT NULL,   -- encodes the param combo

    -- The swept parameter values for this combo.
    consecutive_periods INTEGER,
    call_target         DOUBLE PRECISION,
    put_target          DOUBLE PRECISION,
    call_time_stop      INTEGER,
    put_time_stop       INTEGER,

    -- Out-of-sample aggregate metrics across the walk-forward folds.
    avg_expectancy_pct  DOUBLE PRECISION,
    avg_win_rate        DOUBLE PRECISION,
    std_expectancy_pct  DOUBLE PRECISION,
    stability_score     DOUBLE PRECISION,   -- fraction of profitable folds, 0..1
    total_folds         INTEGER,
    total_trades        INTEGER,

    -- TRUE for the combo the strategic selector promoted to
    -- exit_config_overrides for this (run_id, ticker).
    selected            BOOLEAN          NOT NULL DEFAULT FALSE,

    created_at          TIMESTAMPTZ      NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_walk_forward_results UNIQUE (run_id, ticker, label)
);

CREATE INDEX IF NOT EXISTS idx_walk_forward_results_run
    ON walk_forward_results (run_id, ticker);

CREATE INDEX IF NOT EXISTS idx_walk_forward_results_ticker_created
    ON walk_forward_results (ticker, created_at DESC);

-- ─────────────────────────────────────────────────────────
-- EARNINGS_CALIBRATION: tuned inputs for the playability score
--
-- Written by scripts/calibrate_earnings.py — the earnings sweep walks
-- the playability backtest over a grid of (min_nq, lookback_quarters)
-- and writes the combo with the best out-of-sample quintile hit-rate
-- spread here. The premarket brief reads the latest row (Tier A) via
-- lib/earnings_reactions.py:get_earnings_calibration(), falling back to
-- the env-var defaults (Tier B) when the table is empty.
--
-- Dated rows — latest wins, prior rows kept for audit.
-- ─────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS earnings_calibration (
    calibration_date  DATE             PRIMARY KEY,

    -- Tuned knobs (the sweep's winning combo).
    min_nq            INTEGER,         -- min past quarters to score
    lookback_quarters INTEGER,         -- recent-window cap; NULL = all history

    -- Achieved out-of-sample metrics for the winning combo.
    quintile_spread   DOUBLE PRECISION,  -- Q5 - Q1 hit-rate, 0..1
    overall_hit_rate  DOUBLE PRECISION,
    n_predictions     INTEGER,

    notes             TEXT,
    created_at        TIMESTAMPTZ      NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_earnings_calibration_recent
    ON earnings_calibration (calibration_date DESC);

-- Additive migration (2026-05-21): top-quintile dollar attribution.
-- The sweep restricts to Q5 directional archetypes
-- (bullish/bearish/reversal) and computes per-trade P&L over the 5d
-- canonical hold. `best_hold_horizon_days` reports which of
-- {1,3,5,10} maximised payoff_ratio.
-- All columns nullable: a degenerate combo (empty Q5, insufficient
-- sample) writes SQL NULL rather than fabricating $0
-- (CLAUDE.md §3.7 — no silent fallback on financial fields).
ALTER TABLE earnings_calibration
    ADD COLUMN IF NOT EXISTS n_q5_directional          INTEGER,
    ADD COLUMN IF NOT EXISTS avg_win_pct               DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS avg_loss_pct              DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS payoff_ratio              DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS expectancy_pct            DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS expectancy_dollars_per_1k DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS profit_factor             DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS max_drawdown_pct          DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS sharpe_per_trade          DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS best_hold_horizon_days    INTEGER;

-- PR-B (2026-05-21): options-side dollar attribution. Sourced from
-- the T-1 close ATM call+put pair (and the delta-20 strangle wings)
-- in earnings_options_snapshots, with exit at T+1 close modelled as
-- intrinsic-only — a conservative bound. n_with_options is reported
-- separately so the % means are computed only over the matched
-- subset (not silently fabricated as 0 for unmatched events per
-- CLAUDE.md §3.7).
ALTER TABLE earnings_calibration
    ADD COLUMN IF NOT EXISTS n_with_options              INTEGER,
    ADD COLUMN IF NOT EXISTS avg_atm_straddle_iv_pct     DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS avg_implied_move_pct        DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS avg_realized_move_pct       DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS realized_vs_implied_ratio   DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS avg_long_straddle_pnl_pct   DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS avg_short_strangle_pnl_pct  DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS avg_long_call_pnl_pct       DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS avg_long_put_pnl_pct        DOUBLE PRECISION;

-- ---------------------------------------------------------------------------
-- Intraday indicator → forward-return correlation / Information Coefficient
-- ---------------------------------------------------------------------------
-- Populated by `gcp.indicator_correlation_job`. One row per
-- (ticker, indicator, horizon) for a given trailing window. The 'POOLED'
-- ticker stacks all tickers for the cross-sectional ranking.
--
-- rank_ic is the Spearman rank correlation (the quant Information
-- Coefficient); pearson is the linear correlation. Both are NULLABLE on
-- purpose — a NULL means "could not be computed for this column/window"
-- and must NOT be read as 0 (CLAUDE.md Rule 3.7: 0 ≠ missing for a
-- financial statistic).
CREATE TABLE IF NOT EXISTS indicator_correlation (
    id              BIGSERIAL         PRIMARY KEY,
    computed_date   DATE              NOT NULL,   -- as-of date of the run
    window_start    DATE              NOT NULL,   -- inclusive start of data window
    window_end      DATE              NOT NULL,   -- inclusive end (== computed_date)
    lookback_days   INTEGER,                      -- calendar days requested
    ticker          VARCHAR(10)       NOT NULL,   -- 'SPY'|'IWM'|'QQQ'|'POOLED'
    indicator       VARCHAR(64)       NOT NULL,   -- e.g. 'ATR14', 'ORB_15m_Range'
    horizon_min     INTEGER           NOT NULL,   -- forward-return horizon (minutes)
    -- target_name distinguishes WHAT the indicator is scored against:
    --   'forward_return' (regression vs fwd log-return; the original behaviour),
    --   'regime'  (BIG/UP/DOWN/FLAT class membership),
    --   'strat'   (next-bar 1/2U/2D/3 class membership),
    --   'signal'  (signal_alerts win/loss outcome).
    -- target_class is the per-class label for classification targets. It uses
    -- '' (empty string) — NOT NULL — for the regression / overall case
    -- (forward_return). The empty string is a CATEGORICAL sentinel (a class
    -- label), not a financial-zero, so Rule 3.7 (NULL≠0 on numeric stats) does
    -- not apply; making it NOT NULL keeps the UNIQUE key a single plain
    -- constraint that the generic upsert_dataframe ON CONFLICT path can target
    -- (NULLs are distinct in a UNIQUE index, which would defeat dedup).
    target_name     VARCHAR(32)       NOT NULL DEFAULT 'forward_return',
    target_class    VARCHAR(12)       NOT NULL DEFAULT '',  -- '' = regression/overall; else 'BIG','UP','2U',...
    pearson         DOUBLE PRECISION,             -- linear corr (NULL = unavailable)
    rank_ic         DOUBLE PRECISION,             -- Spearman IC (NULL = unavailable)
    abs_rank_ic     DOUBLE PRECISION,             -- |rank_ic| for ranking convenience
    mutual_info     DOUBLE PRECISION,             -- MI(indicator; class) (NULL = unavailable / regression)
    class_lift      DOUBLE PRECISION,             -- P(class | feat>med) / base-rate (NULL = unavailable / regression)
    n               INTEGER,                      -- paired observations
    computed_at     TIMESTAMPTZ       NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_indicator_correlation
        UNIQUE (computed_date, window_start, window_end, ticker, indicator,
                horizon_min, target_name, target_class)
);

-- Idempotent migration for instances created before the target-modular columns
-- (2026-05-31). The two metric columns are NULLABLE (Rule 3.7: NULL ≠ 0 for a
-- statistic). target_name / target_class carry NOT-NULL defaults so legacy
-- forward_return rows stay valid and the UNIQUE key stays a single plain
-- constraint (see column comment above for why target_class is '' not NULL).
ALTER TABLE indicator_correlation
    ADD COLUMN IF NOT EXISTS target_name  VARCHAR(32) NOT NULL DEFAULT 'forward_return';
ALTER TABLE indicator_correlation
    ADD COLUMN IF NOT EXISTS target_class VARCHAR(12) NOT NULL DEFAULT '';
ALTER TABLE indicator_correlation
    ADD COLUMN IF NOT EXISTS mutual_info  DOUBLE PRECISION;
ALTER TABLE indicator_correlation
    ADD COLUMN IF NOT EXISTS class_lift   DOUBLE PRECISION;

-- Recreate the UNIQUE constraint to include (target_name, target_class). Drop
-- the legacy 6-column constraint first if it exists, then add the 8-column one
-- (guarded so re-runs are no-ops).
ALTER TABLE indicator_correlation DROP CONSTRAINT IF EXISTS uq_indicator_correlation;
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'uq_indicator_correlation'
    ) THEN
        ALTER TABLE indicator_correlation
            ADD CONSTRAINT uq_indicator_correlation
            UNIQUE (computed_date, window_start, window_end, ticker, indicator,
                    horizon_min, target_name, target_class);
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_indicator_correlation_rank
    ON indicator_correlation (computed_date, horizon_min, abs_rank_ic DESC);

-- ---------------------------------------------------------------------------
-- Regime combination predictors  (Effort A — regime_combo_miner / job)
-- ---------------------------------------------------------------------------
-- One row per interpretable indicator-combination that predicts a forward
-- regime (BIG / UP / DOWN / FLAT) out-of-sample, per ticker × horizon. The
-- `conditions` text is the AND-joined combo (e.g. "Realized_Vol_Short>med AND
-- ORB_15m_High_Pct>med"). hit_rate/base_rate/lift are NULLABLE on purpose — a
-- NULL means "not computable for this window", never 0 (CLAUDE.md Rule 3.7).
CREATE TABLE IF NOT EXISTS regime_combo_results (
    id              BIGSERIAL         PRIMARY KEY,
    computed_date   DATE              NOT NULL,
    window_start    DATE              NOT NULL,
    window_end      DATE              NOT NULL,
    ticker          VARCHAR(10)       NOT NULL,
    horizon_min     INTEGER           NOT NULL,
    target_class    VARCHAR(8)        NOT NULL,   -- 'BIG'|'UP'|'DOWN'|'FLAT'
    conditions      TEXT              NOT NULL,   -- AND-joined combo
    combo_order     INTEGER,                      -- 1 / 2 / 3-way
    hit_rate        DOUBLE PRECISION,             -- OOS P(target | combo)
    base_rate       DOUBLE PRECISION,             -- OOS P(target)
    lift            DOUBLE PRECISION,             -- hit_rate / base_rate
    support         INTEGER,                      -- OOS rows matching combo
    train_support   INTEGER,
    computed_at     TIMESTAMPTZ       NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_regime_combo
        UNIQUE (computed_date, window_start, window_end, ticker, horizon_min,
                target_class, conditions)
);

CREATE INDEX IF NOT EXISTS idx_regime_combo_rank
    ON regime_combo_results (computed_date, ticker, horizon_min, target_class,
                             lift DESC);

-- ---------------------------------------------------------------------------
-- Strat next-candle combination predictors  (Effort B — strat_combo_miner)
-- ---------------------------------------------------------------------------
-- One row per indicator-combination that predicts the NEXT Strat candle
-- (1/2U/2D/3) out-of-sample, per ticker × timeframe. Same nullable-stat
-- discipline as above.
CREATE TABLE IF NOT EXISTS strat_combo_results (
    id              BIGSERIAL         PRIMARY KEY,
    computed_date   DATE              NOT NULL,
    window_start    DATE              NOT NULL,
    window_end      DATE              NOT NULL,
    ticker          VARCHAR(10)       NOT NULL,
    tf              VARCHAR(4)        NOT NULL,   -- '5m'|'15m'|'30m'|'60m'|'D'
    target_class    VARCHAR(4)        NOT NULL,   -- '1'|'2U'|'2D'|'3'
    conditions      TEXT              NOT NULL,
    combo_order     INTEGER,
    hit_rate        DOUBLE PRECISION,
    base_rate       DOUBLE PRECISION,
    lift            DOUBLE PRECISION,
    support         INTEGER,
    train_support   INTEGER,
    computed_at     TIMESTAMPTZ       NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_strat_combo
        UNIQUE (computed_date, window_start, window_end, ticker, tf,
                target_class, conditions)
);

CREATE INDEX IF NOT EXISTS idx_strat_combo_rank
    ON strat_combo_results (computed_date, ticker, tf, target_class, lift DESC);

-- ── earnings_options_strategy_insights (PR-B follow-up, 2026-05-22) ─────────
-- Per-(quintile × ratio_bucket × structure) breakdown of historical
-- options P&L. Persisted in DB so the report from
-- scripts/calibrate_earnings.py --options-insights is queryable
-- forever (Cloud Run logs expire after 30 days).
--
-- Covers BOTH long AND short structures across ALL quintiles (not
-- just Q5) so the user can audit why Q5 was selected as the strongest
-- bucket and spot any hidden edge in Q1-Q4.
--
-- Structures: long_straddle, long_call, long_put, long_strangle,
--             short_straddle, short_strangle.
-- (Single-leg short_call/short_put omitted — they're income
-- strategies requiring covered/cash-secured positioning, not
-- directional bets.)
--
-- ratio_bucket values: 'over_realized' (realized/implied > 1.5,
--                       long-wins-big subset),
--                      'fair'          (0.85-1.5),
--                      'over_priced'   (< 0.85, the IC subset from PR-B),
--                      'all'           (no ratio filter, baseline).
--
-- Re-running the sweep with --options-insights replaces today's rows
-- via the unique (calculation_date, quintile, ratio_bucket, structure)
-- constraint.
CREATE TABLE IF NOT EXISTS earnings_options_strategy_insights (
    id                       BIGSERIAL PRIMARY KEY,
    calculation_date         DATE NOT NULL,
    quintile                 TEXT NOT NULL,
    ratio_bucket             TEXT NOT NULL,
    structure                TEXT NOT NULL,
    n_events                 INTEGER NOT NULL,
    hit_rate_pct             DOUBLE PRECISION,
    mean_pnl_pct             DOUBLE PRECISION,
    median_pnl_pct           DOUBLE PRECISION,
    p10_pnl_pct              DOUBLE PRECISION,
    p90_pnl_pct              DOUBLE PRECISION,
    avg_implied_move_pct     DOUBLE PRECISION,
    avg_realized_move_pct    DOUBLE PRECISION,
    notes                    TEXT,
    created_at               TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (calculation_date, quintile, ratio_bucket, structure)
);

CREATE INDEX IF NOT EXISTS idx_eosi_recent
    ON earnings_options_strategy_insights (calculation_date DESC);


-- ── earnings_options_strategy_winners (named drill-downs) ──────────────────
-- Top-10 historical winners per (calculation_date × structure × quintile).
-- Lets the brief surface "the next NVAX" — events where a ticker has
-- historically blown through implied. Joined back to
-- earnings_options_snapshots via (ticker, event_date - 1 day = snapshot_date).
CREATE TABLE IF NOT EXISTS earnings_options_strategy_winners (
    id                       BIGSERIAL PRIMARY KEY,
    calculation_date         DATE NOT NULL,
    structure                TEXT NOT NULL,
    quintile                 TEXT NOT NULL,
    rank                     INTEGER NOT NULL,
    ticker                   TEXT NOT NULL,
    event_date               DATE NOT NULL,
    archetype                TEXT,
    spot_entry               DOUBLE PRECISION,
    spot_exit                DOUBLE PRECISION,
    strike                   DOUBLE PRECISION,
    premium_per_share        DOUBLE PRECISION,
    exit_value_per_share     DOUBLE PRECISION,
    pnl_pct                  DOUBLE PRECISION,
    implied_move_pct         DOUBLE PRECISION,
    realized_move_pct        DOUBLE PRECISION,
    ratio                    DOUBLE PRECISION,
    created_at               TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (calculation_date, structure, quintile, rank)
);

CREATE INDEX IF NOT EXISTS idx_eosw_recent
    ON earnings_options_strategy_winners (calculation_date DESC, structure);

-- ---------------------------------------------------------------------------
-- Persist the 2026-05-31 promoted volatility/momentum features
-- ---------------------------------------------------------------------------
-- These features were promoted into lib.indicators.add_all_indicators and are
-- computed everywhere, but the feature tables write a fixed column allow-list,
-- so they were computed-then-dropped (a known gap). Add the columns so the
-- backfill + strat builder persist them. All NULLABLE (no fabricated 0 —
-- CLAUDE.md Rule 3.7); a re-backfill populates history. Idempotent.
--
-- market_data_daily (DAILY bars): the intraday-only Mins_Since_Open and the
-- daily-degenerate Price_vs_VWAP_ATR are intentionally omitted (daily has no
-- intraday clock and no meaningful intraday VWAP).
ALTER TABLE market_data_daily
    ADD COLUMN IF NOT EXISTS realized_vol_short  DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS price_vs_ema9_atr   DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS price_vs_ema20_atr  DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS ema_spread_atr      DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS ema9_slope          DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS bb_squeeze          DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS rsi_divergence      DOUBLE PRECISION;

-- strat_features_<tf> (INTRADAY 1m/5m/15m/30m/60m/4h): all 9 are meaningful.
-- Unlike market_data_daily, the strat_features_<tf> tables are NOT created by
-- this schema file — the strat-engine feature builder creates them at runtime
-- (gcp/research/strat_engine/strat_data_builder.py). A bare `ALTER TABLE
-- strat_features_1m ...` therefore aborts the whole script with "relation does
-- not exist" when schema.sql is loaded into a fresh DB (e.g. the ephemeral
-- Postgres CI job). Guard each ALTER with a to_regclass existence check so the
-- columns are added where the table exists and skipped (with a NOTICE) where it
-- doesn't — idempotent in both cases.
DO $$
DECLARE
    tf   text;
    cols text := '
        ADD COLUMN IF NOT EXISTS realized_vol_short  DOUBLE PRECISION,
        ADD COLUMN IF NOT EXISTS realized_vol_z      DOUBLE PRECISION,
        ADD COLUMN IF NOT EXISTS mins_since_open     DOUBLE PRECISION,
        ADD COLUMN IF NOT EXISTS price_vs_ema9_atr   DOUBLE PRECISION,
        ADD COLUMN IF NOT EXISTS price_vs_ema20_atr  DOUBLE PRECISION,
        ADD COLUMN IF NOT EXISTS price_vs_vwap_atr   DOUBLE PRECISION,
        ADD COLUMN IF NOT EXISTS ema_spread_atr      DOUBLE PRECISION,
        ADD COLUMN IF NOT EXISTS ema9_slope          DOUBLE PRECISION,
        ADD COLUMN IF NOT EXISTS bb_squeeze          DOUBLE PRECISION,
        ADD COLUMN IF NOT EXISTS rsi_divergence      DOUBLE PRECISION,
        ADD COLUMN IF NOT EXISTS bb20_bandwidth             DOUBLE PRECISION,
        ADD COLUMN IF NOT EXISTS realized_vol_z             DOUBLE PRECISION,
        ADD COLUMN IF NOT EXISTS range_expansion_ratio      DOUBLE PRECISION,
        ADD COLUMN IF NOT EXISTS intraday_range_vs_prevday  DOUBLE PRECISION,
        ADD COLUMN IF NOT EXISTS atr_expansion              DOUBLE PRECISION';
BEGIN
    FOREACH tf IN ARRAY ARRAY['1m','5m','15m','30m','60m','4h'] LOOP
        IF to_regclass('public.strat_features_' || tf) IS NOT NULL THEN
            EXECUTE 'ALTER TABLE strat_features_' || tf || cols;
        ELSE
            RAISE NOTICE 'strat_features_% not present — skipping promoted-feature columns (built at runtime by strat-engine)', tf;
        END IF;
    END LOOP;
END $$;


-- ===========================================================================
-- Earnings frontend data prep — 3 materialized views / tables
-- ===========================================================================
-- Pre-computes the joins across earnings_history, earnings_reactions,
-- earnings_options_snapshots, earnings_options_strategy_winners, and
-- earnings_calendar so the FastAPI router (platform/api/routers/earnings.py)
-- can serve in <10ms instead of running 5-table joins on every request.
--
-- These MUST come AFTER their source tables, all of which are defined
-- earlier in this file:
--   earnings_options_snapshots          (~line 404)
--   earnings_calendar                   (~line 505)
--   earnings_history                    (~line 666)
--   earnings_reactions                  (~line 712)
--   earnings_options_strategy_winners   (~line 3122)
--
-- Refreshed by gcp/refresh_earnings_views.py (Cloud Run Job
-- `refresh-earnings-views`):
--   - earnings_event_outcomes + earnings_ticker_lean: weekly Sun 20:00 ET
--   - earnings_upcoming_with_history: daily 07:30 ET (before the brief)
--
-- IDEMPOTENCY / RE-RUNNABILITY: schema.sql is applied repeatedly by the
-- `apply-schema-migrations` job (gcp/apply_schema.py). The two mat views use
-- DROP MATERIALIZED VIEW IF EXISTS … CASCADE then CREATE … WITH NO DATA so a
-- re-apply picks up any DDL change to the view definition (mat views cannot be
-- CREATE-OR-REPLACE'd when the column set changes). After a re-apply the views
-- are EMPTY until the next refresh job run repopulates them — this is by
-- design and acceptable (schema applies are deliberate; the refresh Job runs
-- weekly/daily). earnings_upcoming_with_history is a real TABLE refreshed
-- daily with live data, so it uses CREATE TABLE IF NOT EXISTS (NOT drop) to
-- preserve already-loaded rows across schema re-applies.
--
-- gcp/apply_schema.py splits this file on semicolons while tracking $$ blocks;
-- each CREATE MATERIALIZED VIEW … ; and CREATE [UNIQUE] INDEX … ; is a single
-- statement with no embedded $$, so the splitter handles them cleanly.
--
-- The whole drop→recreate section below runs as ONE transaction (the
-- ATOMIC begin/end markers are honored by gcp/apply_schema.py): each
-- statement otherwise commits separately, so an apply interrupted between a
-- committed DROP and its CREATE would leave a view ABSENT — a state the
-- refresh job cannot repair (_is_view_populated raises on a missing
-- relation). One group, not two: the eeo DROP is CASCADE, which also drops
-- earnings_ticker_lean (it selects FROM eeo), so splitting the section into
-- per-view groups would reintroduce the same gap between them. All plain
-- transactional DDL — no CONCURRENTLY in this span.

-- ATOMIC-BEGIN earnings mat views: drop + recreate + indexes as one txn

-- ── 1. earnings_event_outcomes ─────────────────────────────────────────
-- One row per (ticker, reported_date). The canonical per-event view.
-- UNIQUE INDEX on (ticker, reported_date) → REFRESH … CONCURRENTLY-safe.
DROP MATERIALIZED VIEW IF EXISTS earnings_event_outcomes CASCADE;

CREATE MATERIALIZED VIEW earnings_event_outcomes AS
WITH
-- Dedupe source tables FIRST — both earnings_reactions and
-- earnings_history can have multiple rows per (ticker, reported_date)
-- when quarterly + annual reports land on the same date. We pick the
-- row with the MOST DATA (most non-null reaction metrics for
-- reactions, highest |surprise_pct| for history — proxy for "the more
-- recent / more complete data point").
reactions_deduped AS (
    SELECT DISTINCT ON (ticker, reported_date) *
    FROM earnings_reactions
    ORDER BY ticker, reported_date,
             -- Prefer rows with reaction_gap_pct populated; break
             -- ties on highest fiscal_date_ending (latest period).
             (reaction_gap_pct IS NULL),
             fiscal_date_ending DESC NULLS LAST
),
history_deduped AS (
    SELECT DISTINCT ON (ticker, reported_date, fiscal_date_ending) *
    FROM earnings_history
    ORDER BY ticker, reported_date, fiscal_date_ending,
             (surprise_pct IS NULL),
             fiscal_date_ending DESC NULLS LAST
),
atm_picks AS (
    -- For each (symbol, snapshot_date, expiration, option_type), pick
    -- the strike closest to d_minus_1_close (the underlying at T-1).
    -- ALSO filters to post-event expirations (the straddle must
    -- capture the earnings reaction).
    SELECT
        eos.symbol AS ticker,
        eos.snapshot_date,
        eos.expiration,
        eos.strike AS atm_strike,
        eos.option_type,
        (eos.bid + eos.ask) / 2.0 AS mid_price,
        eos.implied_volatility,
        er.d_minus_1_close AS spot_t_minus_1,
        er.reported_date,
        ROW_NUMBER() OVER (
            PARTITION BY eos.symbol, eos.snapshot_date, eos.expiration, eos.option_type
            ORDER BY abs(eos.strike - er.d_minus_1_close)
        ) AS rank_by_dist
    FROM earnings_options_snapshots eos
    JOIN reactions_deduped er
        ON er.ticker = eos.symbol
       AND er.reported_date = eos.snapshot_date + INTERVAL '1 day'
    WHERE eos.bid IS NOT NULL AND eos.ask IS NOT NULL
      AND eos.bid > 0 AND eos.ask > 0
      AND er.d_minus_1_close IS NOT NULL
      AND er.d_minus_1_close > 0
      AND eos.expiration >= er.reported_date
),
chosen_expiry AS (
    -- One row per (ticker, snapshot_date): the SINGLE earliest
    -- post-event expiration that has at least one ATM strike (rank=1).
    -- Aggregating MIN(expiration) over rank_by_dist=1 rows guarantees
    -- we don't mix call/put from different expiries. The straddle
    -- MUST be priced from one consistent contract pair.
    SELECT
        ticker,
        snapshot_date,
        MIN(expiration) AS chosen_exp
    FROM atm_picks
    WHERE rank_by_dist = 1
    GROUP BY ticker, snapshot_date
),
atm_per_event AS (
    -- Collapse to one row per (ticker, reported_date) using only the
    -- rows that match the chosen_expiry. Now call_mid + put_mid are
    -- guaranteed to come from the SAME expiry, and ditto for IVs and
    -- the strike (call and put are at the same ATM strike by construction).
    SELECT
        ap.ticker,
        ap.snapshot_date + INTERVAL '1 day' AS reported_date,
        MAX(ap.atm_strike)         FILTER (WHERE ap.option_type='calls') AS atm_strike,
        MAX(ap.mid_price)          FILTER (WHERE ap.option_type='calls') AS call_mid,
        MAX(ap.mid_price)          FILTER (WHERE ap.option_type='puts')  AS put_mid,
        MAX(ap.implied_volatility) FILTER (WHERE ap.option_type='calls') AS call_iv,
        MAX(ap.implied_volatility) FILTER (WHERE ap.option_type='puts')  AS put_iv,
        MAX(ap.spot_t_minus_1) AS spot_t_minus_1
    FROM atm_picks ap
    JOIN chosen_expiry ce
        ON ce.ticker = ap.ticker
       AND ce.snapshot_date = ap.snapshot_date
       AND ap.expiration = ce.chosen_exp
    WHERE ap.rank_by_dist = 1
    GROUP BY ap.ticker, ap.snapshot_date
),
long_wins AS (
    -- Per-event flag: which long structures won here?
    SELECT
        eosw.ticker,
        eosw.event_date AS reported_date,
        array_agg(DISTINCT eosw.structure ORDER BY eosw.structure) AS structures,
        MAX(eosw.pnl_pct)::numeric AS best_pnl
    FROM earnings_options_strategy_winners eosw
    WHERE eosw.structure LIKE 'long%'
      AND eosw.calculation_date = (
          SELECT MAX(calculation_date) FROM earnings_options_strategy_winners)
    GROUP BY eosw.ticker, eosw.event_date
),
short_wins AS (
    SELECT
        eosw.ticker,
        eosw.event_date AS reported_date,
        array_agg(DISTINCT eosw.structure ORDER BY eosw.structure) AS structures,
        MAX(eosw.pnl_pct)::numeric AS best_pnl
    FROM earnings_options_strategy_winners eosw
    WHERE eosw.structure LIKE 'short%'
      AND eosw.calculation_date = (
          SELECT MAX(calculation_date) FROM earnings_options_strategy_winners)
    GROUP BY eosw.ticker, eosw.event_date
)
SELECT
    er.ticker,
    er.reported_date,
    er.fiscal_date_ending,
    -- ── EPS / beat-meet-miss ──
    eh.report_time,
    eh.estimated_eps,
    eh.reported_eps,
    eh.surprise_pct AS eps_surprise_pct,
    CASE
        WHEN eh.surprise_pct IS NULL THEN NULL
        WHEN eh.surprise_pct >  0.5  THEN 'beat'
        WHEN eh.surprise_pct < -0.5  THEN 'miss'
        ELSE 'meet'
    END AS beat_meet_miss,
    -- ── Reaction profile ──
    er.reaction_basis,
    er.reaction_gap_pct,
    er.pre_earnings_drift_10d_pct,
    er.sustain_3d_pct,
    er.sustain_5d_pct,
    er.sustain_10d_pct,
    er.direction_consistent_5d,
    er.is_reversal_5d,
    er.daily_path_v1,
    er.reaction_anchor_price,
    er.d_open, er.d_close, er.d_plus_1_open,
    er.reaction_max_run_pct,
    er.reaction_max_drawdown_pct,
    er.d_minus_1_close,
    er.d_plus_1_close,
    -- ── Options-side summary ──
    a.atm_strike,
    a.call_mid,
    a.put_mid,
    (COALESCE(a.call_mid, 0) + COALESCE(a.put_mid, 0))                  AS straddle_premium,
    CASE WHEN a.spot_t_minus_1 > 0
         THEN (COALESCE(a.call_mid, 0) + COALESCE(a.put_mid, 0))
              / a.spot_t_minus_1 * 100.0
         ELSE NULL END                                                  AS implied_move_pct,
    abs(er.reaction_gap_pct)                                            AS realized_move_pct,
    CASE WHEN (COALESCE(a.call_mid, 0) + COALESCE(a.put_mid, 0)) > 0
              AND a.spot_t_minus_1 > 0
         THEN abs(er.reaction_gap_pct)
              / ((COALESCE(a.call_mid, 0) + COALESCE(a.put_mid, 0))
                 / a.spot_t_minus_1 * 100.0)
         ELSE NULL END                                                  AS realized_vs_implied_ratio,
    ((COALESCE(a.call_iv, 0) + COALESCE(a.put_iv, 0)) / 2.0) * 100.0    AS avg_iv_pct,
    -- ── Winner flags ──
    lw.structures      AS long_winner_structures,
    lw.best_pnl        AS best_long_pnl_pct,
    sw.structures      AS short_winner_structures,
    sw.best_pnl        AS best_short_pnl_pct
FROM reactions_deduped er
LEFT JOIN history_deduped eh
    ON eh.ticker = er.ticker
   AND eh.reported_date = er.reported_date
   AND eh.fiscal_date_ending = er.fiscal_date_ending
LEFT JOIN atm_per_event a
    ON a.ticker = er.ticker
   AND a.reported_date = er.reported_date
LEFT JOIN long_wins lw
    ON lw.ticker = er.ticker
   AND lw.reported_date = er.reported_date
LEFT JOIN short_wins sw
    ON sw.ticker = er.ticker
   AND sw.reported_date = er.reported_date
WITH NO DATA;

CREATE UNIQUE INDEX idx_eeo_ticker_date
    ON earnings_event_outcomes (ticker, reported_date);
CREATE INDEX idx_eeo_reported_date
    ON earnings_event_outcomes (reported_date DESC);


-- ── 2. earnings_ticker_lean ────────────────────────────────────────────
-- One row per ticker. Aggregate stats: total quarters, beat/meet/miss
-- counts, average gap, lean score (positive = leans long, negative = leans short).
-- UNIQUE INDEX on (ticker) → REFRESH … CONCURRENTLY-safe.
DROP MATERIALIZED VIEW IF EXISTS earnings_ticker_lean CASCADE;

CREATE MATERIALIZED VIEW earnings_ticker_lean AS
WITH daily_candidates AS (
    SELECT *,
        CASE
          WHEN daily_path_v1 IS NULL THEN 'missing_daily_descriptor'
          WHEN daily_path_v1->>'version' IS DISTINCT FROM 'earnings-daily-path-v1'
            OR daily_path_v1->>'event_id' IS DISTINCT FROM ticker || ':' || fiscal_date_ending::text || ':' || reported_date::text
            OR daily_path_v1->>'reaction_basis' IS DISTINCT FROM reaction_basis
            OR COALESCE(daily_path_v1->>'basis_id','') = ''
            OR COALESCE(daily_path_v1->>'source_identity','') = ''
            OR COALESCE(daily_path_v1->>'input_identity','') !~ '^[0-9a-f]{64}$'
            THEN 'invalid_daily_identity'
          WHEN COALESCE(daily_path_v1->>'status','') NOT IN ('complete','not_applicable')
            THEN 'descriptor_not_mature'
          WHEN daily_path_v1->>'mature_at' IS NULL
            OR (daily_path_v1->>'mature_at')::timestamptz > NOW()
            THEN 'feature_not_mature'
          ELSE NULL
        END AS daily_admission_reason
    FROM earnings_event_outcomes
), path_candidates AS (
    SELECT *, CASE
          WHEN daily_admission_reason IS NOT NULL THEN daily_admission_reason
          WHEN daily_path_v1 #>> '{per_metric,native_classifier_inputs,version}' IS DISTINCT FROM 'earnings-native-inputs-v1'
            OR daily_path_v1 #> '{per_metric,native_classifier_inputs,available}' IS DISTINCT FROM 'true'::jsonb
            OR daily_path_v1 #>> '{per_metric,native_classifier_inputs,event_id}' IS DISTINCT FROM daily_path_v1->>'event_id'
            OR daily_path_v1 #>> '{per_metric,native_classifier_inputs,reaction_basis}' IS DISTINCT FROM reaction_basis
            OR COALESCE(daily_path_v1 #>> '{per_metric,native_classifier_inputs,source_identity}','') = ''
            OR COALESCE(daily_path_v1 #>> '{per_metric,native_classifier_inputs,input_identity}','') !~ '^[0-9a-f]{64}$'
            OR daily_path_v1 #>> '{per_metric,native_classifier_inputs,basis_id}' IS DISTINCT FROM daily_path_v1->>'basis_id'
            OR daily_path_v1 #>> '{per_metric,native_classifier_inputs,mature_at}' IS NULL
            OR (daily_path_v1 #>> '{per_metric,native_classifier_inputs,mature_at}')::timestamptz IS DISTINCT FROM (daily_path_v1->>'mature_at')::timestamptz
            OR daily_path_v1 #>> '{per_metric,native_classifier_inputs,source_observed_at}' IS NULL
            OR (daily_path_v1 #>> '{per_metric,native_classifier_inputs,source_observed_at}')::timestamptz < (daily_path_v1->>'mature_at')::timestamptz
            THEN 'unqualified_native_classifier_inputs'
          WHEN reaction_gap_pct IS NULL OR pre_earnings_drift_10d_pct IS NULL
            OR sustain_5d_pct IS NULL OR direction_consistent_5d IS NULL OR is_reversal_5d IS NULL
            THEN 'missing_native_fields'
          ELSE NULL
        END AS admission_reason
    FROM daily_candidates
), ranked_native_paths AS (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY ticker ORDER BY reported_date DESC, fiscal_date_ending DESC) AS native_rank
    FROM path_candidates WHERE admission_reason IS NULL
), native_rows AS (
    SELECT * FROM ranked_native_paths WHERE native_rank <= 12
), native_reason_counts AS (
    SELECT ticker,jsonb_object_agg(admission_reason,n) AS reasons
    FROM (SELECT ticker,admission_reason,COUNT(*) AS n FROM path_candidates
          WHERE admission_reason IS NOT NULL GROUP BY ticker,admission_reason) counts GROUP BY ticker
), native_audits AS (
    SELECT c.ticker,COUNT(*) FILTER (WHERE admission_reason IS NULL) AS admitted_n,
        jsonb_build_object('candidate_n',COUNT(*),
          'admitted_n',COUNT(*) FILTER (WHERE admission_reason IS NULL),
          'excluded_n',COUNT(*) FILTER (WHERE admission_reason IS NOT NULL),
          'excluded_reason_counts',COALESCE(reasons,'{}'::jsonb)) AS audit
    FROM path_candidates c LEFT JOIN native_reason_counts r ON r.ticker=c.ticker
    GROUP BY c.ticker,reasons
), native_summaries AS (
    SELECT a.ticker,COUNT(n.reported_date) AS qualified_native_n,
        100.0*COUNT(n.reported_date) FILTER (WHERE direction_consistent_5d) / NULLIF(COUNT(n.reported_date),0) AS consistency_pct,
        100.0*COUNT(n.reported_date) FILTER (WHERE reaction_gap_pct>0) / NULLIF(COUNT(n.reported_date),0) AS upward_gap_pct,
        a.audit || jsonb_build_object('selected_n',COUNT(n.reported_date),
            'not_selected_older_n',GREATEST(a.admitted_n-COUNT(n.reported_date),0)) AS audit,
        COALESCE(jsonb_agg(jsonb_build_object(
            'event_id',daily_path_v1->>'event_id','reported_date',reported_date,'fiscal_date_ending',fiscal_date_ending,
            'status',daily_path_v1->>'status','reason',daily_path_v1->>'reason')
            ORDER BY reported_date DESC) FILTER (WHERE n.reported_date IS NOT NULL),'[]'::jsonb) AS events
    FROM native_audits a LEFT JOIN native_rows n ON n.ticker=a.ticker
    GROUP BY a.ticker,a.audit,a.admitted_n
), ranked_daily_paths AS (
    SELECT *, true AS path_ready,
        ROW_NUMBER() OVER (PARTITION BY ticker ORDER BY reported_date DESC, fiscal_date_ending DESC) AS path_rank
    FROM path_candidates WHERE daily_admission_reason IS NULL
), path_rows AS (
    SELECT * FROM ranked_daily_paths WHERE path_rank <= 12
), candidate_reason_counts AS (
    SELECT ticker, jsonb_object_agg(daily_admission_reason,n) AS reasons
    FROM (SELECT ticker, daily_admission_reason,COUNT(*) AS n FROM path_candidates
          WHERE daily_admission_reason IS NOT NULL GROUP BY ticker,daily_admission_reason) counts
    GROUP BY ticker
), candidate_audits AS (
    SELECT c.ticker, COUNT(*) FILTER (WHERE daily_admission_reason IS NULL) AS admitted_n,
        jsonb_build_object('candidate_n',COUNT(*),
          'admitted_n',COUNT(*) FILTER (WHERE daily_admission_reason IS NULL),
          'excluded_n',COUNT(*) FILTER (WHERE daily_admission_reason IS NOT NULL),
          'excluded_reason_counts',COALESCE(reasons,'{}'::jsonb)) AS audit
    FROM path_candidates c LEFT JOIN candidate_reason_counts r ON r.ticker=c.ticker
    GROUP BY c.ticker,reasons
), path_summaries AS (
    SELECT audit.ticker, jsonb_build_object(
        'version', 'earnings-daily-path-summary-v1',
        'mode', 'retrospective_current_vintage',
        'scope', 'latest_12_prior_distinct_mature_admitted_events_daily_closing_steps_only',
        'candidate_audit',audit.audit || jsonb_build_object('selected_n',COUNT(p.reported_date),
            'not_selected_older_n',GREATEST(audit.admitted_n-COUNT(p.reported_date),0)),
        'point_in_time_verified', false,
        'step_unit', 'trading_session_close_index_zero_is_reaction_session_close',
        'event_n', COUNT(p.reported_date),
        'qualified_native_n',ns.qualified_native_n,
        'native_events',ns.events,
        'native_candidate_audit',ns.audit,
        'historical_direction_consistency_pct',ns.consistency_pct,
        'historical_upward_opening_gap_pct',ns.upward_gap_pct,
        'first_opposite_close', jsonb_build_object(
            'eligible_n', COUNT(*) FILTER (WHERE path_ready AND COALESCE((daily_path_v1 #>> '{per_metric,first_opposite_close,available}')::boolean, false)),
            'observed_n', COUNT(*) FILTER (WHERE (path_ready AND COALESCE((daily_path_v1 #>> '{per_metric,first_opposite_close,available}')::boolean, false)) AND daily_path_v1->>'first_opposite_close_step' IS NOT NULL),
            'right_censored_n', COUNT(*) FILTER (WHERE (path_ready AND COALESCE((daily_path_v1 #>> '{per_metric,first_opposite_close,available}')::boolean, false)) AND COALESCE((daily_path_v1 #>> '{per_metric,first_opposite_close,censored}')::boolean, false)),
            'not_applicable_n', COUNT(*) FILTER (WHERE daily_path_v1 #>> '{per_metric,first_opposite_close,status}' = 'not_applicable'),
            'unavailable_n', COUNT(*) FILTER (WHERE p.reported_date IS NOT NULL AND NOT (path_ready AND COALESCE((daily_path_v1 #>> '{per_metric,first_opposite_close,available}')::boolean, false)) AND NOT COALESCE(daily_path_v1 #>> '{per_metric,first_opposite_close,status}' = 'not_applicable', false)),
            'observed_rate_pct', 100.0 * COUNT(*) FILTER (WHERE (path_ready AND COALESCE((daily_path_v1 #>> '{per_metric,first_opposite_close,available}')::boolean, false)) AND daily_path_v1->>'first_opposite_close_step' IS NOT NULL) / NULLIF(COUNT(*) FILTER (WHERE path_ready AND COALESCE((daily_path_v1 #>> '{per_metric,first_opposite_close,available}')::boolean, false)), 0),
            'median_first_observed_step', percentile_cont(0.5) WITHIN GROUP (ORDER BY (daily_path_v1->>'first_opposite_close_step')::double precision) FILTER (WHERE (path_ready AND COALESCE((daily_path_v1 #>> '{per_metric,first_opposite_close,available}')::boolean, false)) AND daily_path_v1->>'first_opposite_close_step' IS NOT NULL)
        ),
        'closing_gap_fill', jsonb_build_object(
            'eligible_n', COUNT(*) FILTER (WHERE path_ready AND COALESCE((daily_path_v1 #>> '{per_metric,closing_gap_fill,available}')::boolean, false)),
            'observed_n', COUNT(*) FILTER (WHERE (path_ready AND COALESCE((daily_path_v1 #>> '{per_metric,closing_gap_fill,available}')::boolean, false)) AND daily_path_v1->>'closing_gap_fill_step' IS NOT NULL),
            'right_censored_n', COUNT(*) FILTER (WHERE (path_ready AND COALESCE((daily_path_v1 #>> '{per_metric,closing_gap_fill,available}')::boolean, false)) AND COALESCE((daily_path_v1 #>> '{per_metric,closing_gap_fill,censored}')::boolean, false)),
            'not_applicable_n', COUNT(*) FILTER (WHERE daily_path_v1 #>> '{per_metric,closing_gap_fill,status}' = 'not_applicable'),
            'unavailable_n', COUNT(*) FILTER (WHERE p.reported_date IS NOT NULL AND NOT (path_ready AND COALESCE((daily_path_v1 #>> '{per_metric,closing_gap_fill,available}')::boolean, false)) AND NOT COALESCE(daily_path_v1 #>> '{per_metric,closing_gap_fill,status}' = 'not_applicable', false)),
            'observed_rate_pct', 100.0 * COUNT(*) FILTER (WHERE (path_ready AND COALESCE((daily_path_v1 #>> '{per_metric,closing_gap_fill,available}')::boolean, false)) AND daily_path_v1->>'closing_gap_fill_step' IS NOT NULL) / NULLIF(COUNT(*) FILTER (WHERE path_ready AND COALESCE((daily_path_v1 #>> '{per_metric,closing_gap_fill,available}')::boolean, false)), 0),
            'median_first_observed_step', percentile_cont(0.5) WITHIN GROUP (ORDER BY (daily_path_v1->>'closing_gap_fill_step')::double precision) FILTER (WHERE (path_ready AND COALESCE((daily_path_v1 #>> '{per_metric,closing_gap_fill,available}')::boolean, false)) AND daily_path_v1->>'closing_gap_fill_step' IS NOT NULL)
        ),
        'events', COALESCE(jsonb_agg(jsonb_build_object(
            'event_id', COALESCE(daily_path_v1->>'event_id', p.ticker || ':' || fiscal_date_ending::text || ':' || reported_date::text),
            'reported_date', reported_date, 'fiscal_date_ending', fiscal_date_ending,
            'status', COALESCE(daily_path_v1->>'status', 'unavailable'),
            'reason', COALESCE(daily_path_v1->>'reason', CASE WHEN daily_path_v1 IS NULL THEN 'missing_admitted_daily_path' ELSE NULL END))
            ORDER BY reported_date DESC) FILTER (WHERE p.reported_date IS NOT NULL),'[]'::jsonb)
    ) AS summary
    FROM candidate_audits audit LEFT JOIN path_rows p ON p.ticker=audit.ticker
    JOIN native_summaries ns ON ns.ticker=audit.ticker
    GROUP BY audit.ticker,audit.audit,audit.admitted_n,ns.qualified_native_n,ns.events,ns.audit,ns.consistency_pct,ns.upward_gap_pct
)
SELECT
    e.ticker,
    COUNT(*)                                                AS total_quarters,
    COUNT(*) FILTER (WHERE beat_meet_miss = 'beat')         AS n_beats,
    COUNT(*) FILTER (WHERE beat_meet_miss = 'meet')         AS n_meets,
    COUNT(*) FILTER (WHERE beat_meet_miss = 'miss')         AS n_misses,
    ROUND(100.0 * COUNT(*) FILTER (WHERE beat_meet_miss = 'beat')
                  / NULLIF(COUNT(*) FILTER (WHERE beat_meet_miss IS NOT NULL), 0), 1)
                                                            AS beat_rate_pct,
    -- ── Reaction stats ──
    ROUND(AVG(reaction_gap_pct)::numeric, 2)                AS avg_gap_pct,
    ROUND(AVG(abs(reaction_gap_pct))::numeric, 2)           AS avg_abs_gap_pct,
    ROUND(STDDEV(reaction_gap_pct)::numeric, 2)             AS stddev_gap_pct,
    ROUND(MAX(reaction_gap_pct)::numeric, 2)                AS max_gap_pct,
    ROUND(MIN(reaction_gap_pct)::numeric, 2)                AS min_gap_pct,
    ROUND(100.0 * COUNT(*) FILTER (WHERE direction_consistent_5d) / NULLIF(COUNT(*), 0), 1)
                                                            AS dir_consistency_pct,
    ROUND(100.0 * COUNT(*) FILTER (WHERE is_reversal_5d) / NULLIF(COUNT(*), 0), 1)
                                                            AS reversal_rate_pct,
    -- ── Implied vs realized ──
    ROUND(AVG(implied_move_pct)::numeric, 2)                AS avg_implied_move_pct,
    ROUND(AVG(realized_move_pct)::numeric, 2)               AS avg_realized_move_pct,
    ROUND(AVG(realized_vs_implied_ratio)::numeric, 2)       AS avg_ratio,
    -- ── Lean signal ──
    -- Counts of events where a long structure won vs short.
    COUNT(*) FILTER (WHERE long_winner_structures  IS NOT NULL) AS long_winner_count,
    COUNT(*) FILTER (WHERE short_winner_structures IS NOT NULL) AS short_winner_count,
    -- Lean score: (long - short) / total. Range [-1, +1].
    -- Positive = ticker historically blows through implied → favor long.
    -- Negative = ticker under-realizes implied → premium-sellers' edge.
    ROUND(
        (COUNT(*) FILTER (WHERE long_winner_structures  IS NOT NULL)::numeric
       - COUNT(*) FILTER (WHERE short_winner_structures IS NOT NULL)::numeric)
       / NULLIF(COUNT(*), 0), 3
    )                                                       AS lean_score,
    -- Best historical PnLs (the "would have been" stat for each side).
    ROUND(MAX(best_long_pnl_pct)::numeric, 0)               AS max_long_pnl_pct,
    ROUND(MAX(best_short_pnl_pct)::numeric, 0)              AS max_short_pnl_pct,
    -- Freshness.
    MAX(reported_date)                                      AS last_event_date,
    ps.summary                                             AS daily_path_summary_v1
FROM earnings_event_outcomes e
LEFT JOIN path_summaries ps ON ps.ticker = e.ticker
GROUP BY e.ticker, ps.summary
WITH NO DATA;

CREATE UNIQUE INDEX idx_etl_ticker
    ON earnings_ticker_lean (ticker);
CREATE INDEX idx_etl_lean
    ON earnings_ticker_lean (lean_score DESC);
CREATE INDEX idx_etl_long_wins
    ON earnings_ticker_lean (long_winner_count DESC);
-- ATOMIC-END earnings mat views


-- ── 3. earnings_upcoming_with_history ──────────────────────────────────
-- Regular TABLE (not a mat view) — refreshed DAILY at 07:30 ET by the
-- refresh job via DELETE + INSERT. Created with CREATE TABLE IF NOT EXISTS
-- (NOT drop-and-recreate) so a schema re-apply preserves the rows the daily
-- job already loaded. Decorates the next N days of earnings_calendar
-- reporters with their lean stats so the frontend can render the
-- "this week" page in a single query.
CREATE TABLE IF NOT EXISTS earnings_upcoming_with_history (
    id                         BIGSERIAL PRIMARY KEY,
    refresh_date               DATE NOT NULL,
    ticker                     TEXT NOT NULL,
    earnings_date              DATE NOT NULL,
    earnings_time              TEXT,
    company_name               TEXT,
    market_cap                 DOUBLE PRECISION,
    sector                     TEXT,
    -- Live-row enrichment from earnings_calendar
    eps_estimate               DOUBLE PRECISION,
    expected_move              DOUBLE PRECISION,        -- in dollars
    prev_close                 DOUBLE PRECISION,
    implied_move_pct           DOUBLE PRECISION,        -- expected_move / prev_close * 100
    options_volume             BIGINT,
    open_interest              BIGINT,
    -- Playability (NULL since the EW retirement) + archetype (refresh time)
    playability_score          DOUBLE PRECISION,
    quintile                   TEXT,                    -- Q1..Q5
    archetype                  TEXT,
    confidence_label           TEXT,
    -- Both recommendation modes: NULL since the EW retirement (no input)
    recommended_structure_long_only  TEXT,
    recommended_structure_ic_mode    TEXT,
    -- Historical context from earnings_ticker_lean
    total_quarters             INTEGER,
    n_beats                    INTEGER,
    n_meets                    INTEGER,
    n_misses                   INTEGER,
    beat_rate_pct              NUMERIC(5, 1),
    -- avg_abs_gap_pct / avg_ratio widened from NUMERIC(6,2) / NUMERIC(5,2)
    -- 2026-08-14 — refresh-earnings-views was failing daily (issue #753)
    -- with "numeric field overflow ... precision 6, scale 2" because
    -- reaction_gap_pct (source: earnings_reactions, DOUBLE PRECISION,
    -- no floor on the divisor close price) can legitimately exceed
    -- 9999.99% for micro-cap/penny tickers with a near-zero pre-report
    -- close. NUMERIC(10,2) matches the source column's real range
    -- instead of truncating it — the display layer, not this table, is
    -- responsible for capping/flagging outliers for readability.
    avg_abs_gap_pct            NUMERIC(10, 2),
    dir_consistency_pct        NUMERIC(5, 1),
    reversal_rate_pct          NUMERIC(5, 1),
    avg_ratio                  NUMERIC(10, 2),
    lean_score                 NUMERIC(5, 3),
    long_winner_count          INTEGER,
    short_winner_count         INTEGER,
    -- Last 3 events (jsonb for compact rendering)
    last_3_events              JSONB,
    created_at                 TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (refresh_date, ticker, earnings_date)
);

CREATE INDEX IF NOT EXISTS idx_euwh_recent
    ON earnings_upcoming_with_history (refresh_date DESC, earnings_date);
CREATE INDEX IF NOT EXISTS idx_euwh_ticker
    ON earnings_upcoming_with_history (ticker, refresh_date DESC);

-- Migration: widen avg_abs_gap_pct / avg_ratio for existing deployments.
-- Idempotent — see issue #753. The CREATE TABLE IF NOT EXISTS above is a
-- no-op once the table exists, so pre-existing Cloud SQL instances need
-- an explicit ALTER to pick up the new precision.
DO $$
BEGIN
    IF (SELECT numeric_precision
          FROM information_schema.columns
         WHERE table_name='earnings_upcoming_with_history'
           AND column_name='avg_abs_gap_pct') < 10 THEN
        ALTER TABLE earnings_upcoming_with_history
            ALTER COLUMN avg_abs_gap_pct TYPE NUMERIC(10, 2);
    END IF;
    IF (SELECT numeric_precision
          FROM information_schema.columns
         WHERE table_name='earnings_upcoming_with_history'
           AND column_name='avg_ratio') < 10 THEN
        ALTER TABLE earnings_upcoming_with_history
            ALTER COLUMN avg_ratio TYPE NUMERIC(10, 2);
    END IF;
END $$;

-- ── Solyra landing page waitlist (public POST /api/waitlist) ────────────────
CREATE TABLE IF NOT EXISTS waitlist_signups (
    id            BIGSERIAL PRIMARY KEY,
    email         TEXT NOT NULL UNIQUE,
    source        TEXT,
    user_agent    TEXT,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ─────────────────────────────────────────────────────────
-- STYLE MINING
-- ─────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS user_style_results (
    id                  BIGSERIAL PRIMARY KEY,
    user_email          TEXT         NOT NULL,
    ticker              VARCHAR(10)  NOT NULL,
    profile             JSONB        NOT NULL,   -- mined StyleProfile
    trained_on_trades   INTEGER      NOT NULL,
    avg_expectancy_pct  DOUBLE PRECISION,        -- TRUE PERCENT
    avg_win_rate        DOUBLE PRECISION,        -- 0..1 fraction
    stability_score     DOUBLE PRECISION,
    total_folds         INTEGER,
    total_trades        INTEGER,
    created_at          TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_user_style_results_user
    ON user_style_results (user_email, ticker, created_at DESC);

-- Staging seam: playbook stays admin-only; candidates land here behind
-- PLAYBOOK_USER_CARDS (hardcoded off) until a future program flips it.
CREATE TABLE IF NOT EXISTS playbook_cards_staging (
    user_email       TEXT             NOT NULL,
    ticker           VARCHAR(10)      NOT NULL,
    name             TEXT             NOT NULL,
    direction        VARCHAR(8)       NOT NULL,
    conditions       JSONB            NOT NULL DEFAULT '[]'::jsonb,
    win_rate         DOUBLE PRECISION,
    avg_return_bps   DOUBLE PRECISION,
    sample_n         INTEGER,
    status           VARCHAR(16)      NOT NULL DEFAULT 'candidate',
    generated_at     TIMESTAMPTZ      NOT NULL DEFAULT NOW(),
    CONSTRAINT pk_playbook_cards_staging PRIMARY KEY (user_email, ticker, name)
);

-- ─────────────────────────────────────────────────────────
-- JOB OBSERVABILITY
-- ─────────────────────────────────────────────────────────

-- One row per Cloud Run Job execution, written by
-- gcp.database.record_job_run() at the end of each run. Exists because
-- capacity drift is invisible until a timeout cliff: the 2026-08
-- backfill-daily-indicators incident (#751) ran 3h9m daily for 20 days
-- — 19 near-misses of its 3h cap — with no queryable duration history
-- to alert on. The freshness-watchdog's duration-regression check
-- (scripts/audit_data_freshness.py) reads this table and warns when a
-- job's latest run exceeds 2x its trailing median, BEFORE the cliff.
CREATE TABLE IF NOT EXISTS job_runs (
    id              BIGSERIAL    PRIMARY KEY,
    job_name        TEXT         NOT NULL,
    -- Execution mode within a job (e.g. 'daily' vs 'full' for
    -- backfill-daily-indicators). A first-class column, not free-form
    -- note text: the duration-regression check baselines per
    -- (job_name, variant) — a weekly 2h full sweep must not be judged
    -- against the daily runs' minutes-scale median (Codex, PR #759).
    variant         TEXT,
    execution_name  TEXT,                      -- $CLOUD_RUN_EXECUTION when present
    started_at      TIMESTAMPTZ  NOT NULL,
    finished_at     TIMESTAMPTZ  NOT NULL,
    duration_s      DOUBLE PRECISION NOT NULL,
    status          TEXT         NOT NULL,     -- 'success' | 'error'
    items_total     INTEGER,                   -- e.g. tickers discovered
    items_processed INTEGER,
    items_failed    INTEGER,
    rows_written    BIGINT,
    note            TEXT,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_job_runs_job_started
    ON job_runs (job_name, started_at DESC);

-- ─────────────────────────────────────────────────────────
-- USER ROLES
-- ─────────────────────────────────────────────────────────
-- Authorization for people, as data rather than configuration.
--
-- Identity itself stays in Firebase Auth (or the IAP header) — this table
-- never stores credentials, only what a verified identity is allowed to do.
-- Before it existed, admin was the single ADMIN_EMAIL env var: one admin,
-- and changing them meant a redeploy because platform/deploy.sh uses
-- --set-env-vars, which replaces the whole set.
--
-- ADMIN_EMAIL remains a fallback so an empty table, a failed migration, or a
-- database outage cannot lock every admin out of the admin routes.
CREATE TABLE IF NOT EXISTS user_roles (
    email       TEXT PRIMARY KEY,
    role        TEXT         NOT NULL,
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    created_by  TEXT,                      -- who granted it, for audit
    note        TEXT,
    CONSTRAINT user_roles_role_valid CHECK (role IN ('admin', 'user', 'dev')),
    -- Stored lower-case so lookups can compare directly against the
    -- normalized identity without a functional index or a LOWER() scan.
    CONSTRAINT user_roles_email_lower CHECK (email = LOWER(email))
);
CREATE INDEX IF NOT EXISTS idx_user_roles_role ON user_roles (role);

-- 2026-09-06: add the 'dev' role. An account holding it gets is_dev: true
-- from /api/me, which the solyra frontend uses to auto-load its mock-data
-- mode (dev sees fixture data, no live API calls). Mirrored by
-- _ASSIGNABLE_ROLES in platform/api/routers/admin.py — change both together.
-- Idempotent DROP + ADD (same pattern as insight_runs_trigger_check) so
-- re-running schema.sql converges instances created with the two-role CHECK.
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM pg_constraint
         WHERE conname = 'user_roles_role_valid'
    ) THEN
        ALTER TABLE user_roles
            DROP CONSTRAINT user_roles_role_valid;
    END IF;
    ALTER TABLE user_roles
        ADD CONSTRAINT user_roles_role_valid
        CHECK (role IN ('admin', 'user', 'dev'));
END $$;

-- ─────────────────────────────────────────────────────────
-- USER PREFERENCES (per-user appearance settings)
-- ─────────────────────────────────────────────────────────
-- Server-side copy of the Solyra appearance settings (theme, nav pattern,
-- density, accent) so a signed-in user keeps their choices across devices.
-- Read/written only by platform/api/routers/preferences.py, always scoped
-- by the server-verified identity. Owner key mirrors
-- journal_entries.user_email / user_roles.email: identity itself stays in
-- Firebase Auth (or the IAP header) — the verified email IS the user key;
-- no credentials stored here.
--
-- Columns are nullable ON PURPOSE: NULL means "no preference stored", which
-- the frontend must be able to distinguish from every real value (Rule 3.7
-- — a missing preference is never coerced into a default). The accepted
-- enum values (themes/nav patterns/densities/accents) are validated in the
-- router — the single write path — not by a CHECK here, which would be a
-- second copy of the list that drifts every time the frontend adds an
-- accent.
CREATE TABLE IF NOT EXISTS user_preferences (
    user_email  TEXT         PRIMARY KEY,
    theme       TEXT,
    nav_pattern TEXT,
    density     TEXT,
    accent      TEXT,
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    -- Stored lower-case (the auth layer normalizes identities) so lookups
    -- compare directly against the verified email — same as user_roles.
    CONSTRAINT user_preferences_email_lower CHECK (user_email = LOWER(user_email))
);

-- Reuse the generic set_updated_at() BEFORE UPDATE trigger fn defined above.
CREATE OR REPLACE TRIGGER set_user_preferences_updated_at
    BEFORE UPDATE ON user_preferences
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- ─────────────────────────────────────────────────────────
-- USER PROFILE (per-user account settings beyond appearance)
-- ─────────────────────────────────────────────────────────
-- Server-side copy of the Solyra Settings profile form: identity display,
-- trading defaults, notification toggles, and display formats. Read/written
-- only by platform/api/routers/profile.py, always scoped by the
-- server-verified identity — same owner-key convention as user_preferences.
--
-- Columns are nullable ON PURPOSE: NULL means "not set", which the frontend
-- must be able to distinguish from every real value (Rule 3.7 — a missing
-- account size is never coerced into $0). Enum values (timeframes, number/
-- date formats) are validated in the router — the single write path — not
-- by CHECKs here, for the same anti-drift reason as user_preferences.
CREATE TABLE IF NOT EXISTS user_profile (
    user_email             TEXT              PRIMARY KEY,
    display_name           TEXT,
    timezone               TEXT,
    default_ticker         TEXT,
    default_timeframe      TEXT,
    account_size           DOUBLE PRECISION,
    risk_per_trade_pct     DOUBLE PRECISION,
    notify_daily_digest    BOOLEAN,
    notify_catalyst_alerts BOOLEAN,
    notify_signal_alerts   BOOLEAN,
    number_format          TEXT,
    date_format            TEXT,
    show_extended_hours    BOOLEAN,
    created_at             TIMESTAMPTZ       NOT NULL DEFAULT NOW(),
    updated_at             TIMESTAMPTZ       NOT NULL DEFAULT NOW(),
    CONSTRAINT user_profile_email_lower CHECK (user_email = LOWER(user_email))
);

CREATE OR REPLACE TRIGGER set_user_profile_updated_at
    BEFORE UPDATE ON user_profile
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- ─────────────────────────────────────────────────────────
-- ADMIN REFRESH LEASES (cross-instance dispatch cooldown)
-- ─────────────────────────────────────────────────────────
-- One row per Cloud Run Job the admin data-sources tab can dispatch
-- (platform/api/routers/admin.py POST /api/admin/data-sources/{id}/refresh).
-- The API serves up to 5 instances (platform/deploy.sh --max-instances 5),
-- so the one-execution-per-cooldown cost guard cannot live in process
-- memory; the atomic upsert on this row is the lease. Rows are tiny and
-- bounded by the job allowlist — no retention needed.
CREATE TABLE IF NOT EXISTS admin_refresh_leases (
    job_name      TEXT         PRIMARY KEY,
    dispatched_at TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- ── Schema apply revision guard (#1022) ──────────────────────────────────
-- Written by gcp/apply_schema.py after every successful apply that was
-- started with --revision/--revision-time (both Cloud Build triggers pass
-- the source commit and its committer time). Before applying, the applier
-- refuses a revision whose commit_time is older than the newest row here,
-- so a build that Cloud Build started late cannot roll CREATE OR REPLACE
-- objects back to an older definition. The applier also creates this table
-- itself (the guard runs before the apply); this declaration keeps the
-- inventory honest. Rows are one per apply, tiny, no retention needed.
CREATE TABLE IF NOT EXISTS schema_apply_history (
    commit_sha   TEXT        NOT NULL,
    commit_time  BIGINT      NOT NULL,
    applied_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- space-separated `git rev-list` of commit_sha, as deep as the build
    -- could see. It lets the guard refuse an ancestor of the last applied
    -- revision whatever the committer clocks say (Codex on #1022)
    ancestors    TEXT        NOT NULL DEFAULT '',
    -- SHA-256 of the schema.sql text applied. An apply whose text equals
    -- the newest applied row's is recorded but not run (every staging
    -- deploy applies the schema, and each run holds the earnings mat
    -- views' lock for the refresh)
    schema_sha256 TEXT       NOT NULL DEFAULT '',
    -- forced: an operator bypassed the ordering check (--force-revision).
    -- status: 'ok' when every unit ran, 'partial' when some failed after
    -- others committed; a partial row still orders later revisions but
    -- its digest is never one an apply can skip on
    forced        BOOLEAN     NOT NULL DEFAULT FALSE,
    status        TEXT        NOT NULL DEFAULT 'ok',
    PRIMARY KEY (commit_sha, applied_at)
);
ALTER TABLE schema_apply_history ADD COLUMN IF NOT EXISTS ancestors TEXT NOT NULL DEFAULT '';
ALTER TABLE schema_apply_history ADD COLUMN IF NOT EXISTS schema_sha256 TEXT NOT NULL DEFAULT '';
ALTER TABLE schema_apply_history ADD COLUMN IF NOT EXISTS forced BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE schema_apply_history ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'ok';

-- ── Provenance on the three remaining API-served analytical tables ──────────
-- Audit 2026-09-14, follow-up to #820 R3. The run_kind convention closed
-- signal_alerts and trades; the same defect shape survived on every other
-- table a router serves as ground truth. Measured in production that day:
--
--   historical_signals  1,553,629 of 1,708,932 rows (90.9%) were written
--                       more than 7 days after the signal they describe.
--                       One hour alone, 2026-04-26 02:00 UTC, wrote
--                       1,090,746 rows covering 2017-02-01 .. 2024-06-28.
--   insight_reports     70 of 807 reports were generated more than 2 days
--                       after their as_of date (scripts/generate_historical_report.py).
--   premarket_analysis  74 of 395 rows have analysis_ts on a later calendar
--                       day than analysis_date; 70 are more than a full day
--                       later and 50 more than a week. An earlier revision
--                       of this comment claimed the table carried no
--                       timestamp at all. That was wrong: analysis_ts
--                       TIMESTAMPTZ NOT NULL DEFAULT NOW() has been on the
--                       table since line 1341, and premarket_analysis_history
--                       already treats it as the original write time. The
--                       claim came from a column-name scan whose list did not
--                       include it, i.e. a proxy quoted without being checked
--                       against a known case (CLAUDE.md §3.11). Caught by
--                       Codex on #1098.
--
-- None of it is fabricated: the rows are computed from real bars and real
-- model runs. The defect is that a backfill write and a live write are
-- indistinguishable once they land, so no reader can choose, which is the
-- CLAUDE.md §3.7 rule (a value the caller cannot tell apart from a
-- legitimate one) applied to provenance rather than to a number.
--
-- Marking the existing rows is a separate, count-checked step per table:
-- gcp/queries/mark_backfill_provenance_2026-09-14.sql.
ALTER TABLE historical_signals
    ADD COLUMN IF NOT EXISTS run_kind VARCHAR(16) NOT NULL DEFAULT 'live';

ALTER TABLE insight_reports
    ADD COLUMN IF NOT EXISTS run_kind VARCHAR(16) NOT NULL DEFAULT 'live';

-- No written_at here: analysis_ts already is the write timestamp. Adding a
-- second one would have created two columns meaning the same thing, with the
-- new one wrong on every pre-existing row and stale after any update.
ALTER TABLE premarket_analysis
    ADD COLUMN IF NOT EXISTS run_kind VARCHAR(16) NOT NULL DEFAULT 'live';

CREATE INDEX IF NOT EXISTS idx_historical_signals_run_kind
    ON historical_signals(run_kind) WHERE run_kind != 'live';
CREATE INDEX IF NOT EXISTS idx_insight_reports_run_kind
    ON insight_reports(run_kind) WHERE run_kind != 'live';
CREATE INDEX IF NOT EXISTS idx_premarket_analysis_run_kind
    ON premarket_analysis(run_kind) WHERE run_kind != 'live';

-- Same taxonomy as trades / signal_alerts. A typo would exclude the row
-- from every reader forever with no error anywhere.
--
-- Created only when ABSENT, unlike the trades / signal_alerts block above
-- which drops and re-adds on every apply. Adding a CHECK validates every
-- existing row under an ACCESS EXCLUSIVE lock, and schema.sql is applied on
-- every schema-touching push: on trades (3k rows) that is unmeasurable, on
-- historical_signals (1,708,932 rows) it would rescan the table and block
-- the API's readers and the signals job's writers on each deploy, forever,
-- for a constraint that cannot have changed (Codex on #1098). Changing the
-- allowed set later therefore needs its own migration, which is the correct
-- cost: it is a data change, not a redefinition.
DO $$
DECLARE
    t         TEXT;
    live_def  TEXT;
    -- Verified against production 2026-09-14 (db-query mkmkd): this is
    -- exactly what pg_get_constraintdef returns for the identically-shaped
    -- trades_run_kind_check and signal_alerts_run_kind_check on their
    -- VARCHAR columns. A wrong expectation here would raise on EVERY apply,
    -- so it is measured rather than guessed, and
    -- tests/integration/test_run_kind_constraints.py applies this block
    -- twice against a real Postgres to prove it does not.
    want_def  CONSTANT TEXT :=
        'CHECK (((run_kind)::text = ANY ((ARRAY[''live''::character varying, ''replay''::character varying, ''backfill''::character varying])::text[])))';
BEGIN
    FOREACH t IN ARRAY ARRAY['historical_signals', 'insight_reports', 'premarket_analysis']
    LOOP
        SELECT pg_get_constraintdef(oid) INTO live_def
          FROM pg_constraint WHERE conname = t || '_run_kind_check';

        IF live_def IS NULL THEN
            EXECUTE format(
                'ALTER TABLE %I ADD CONSTRAINT %I CHECK (run_kind IN (''live'', ''replay'', ''backfill''))',
                t, t || '_run_kind_check');
        ELSIF live_def <> want_def THEN
            -- Name-only matching would accept a stale definition forever:
            -- edit the value set here, apply to a database that already has
            -- the constraint, and the apply succeeds while the old check
            -- survives, so the first writer using the new value fails at
            -- runtime instead (Codex on #1098 round 2). Raising forces the
            -- one-time migration this block promises rather than silently
            -- accepting divergence, and still never rescans on a match.
            RAISE EXCEPTION
                'constraint %I has drifted from schema.sql. live: %  wanted: %  '
                'Write a migration that drops and re-adds it (a rescan of this '
                'table, deliberately explicit) rather than editing this block.',
                t || '_run_kind_check', live_def, want_def;
        END IF;
    END LOOP;
END $$;

-- Bar recompute ledger and markers (FEAT-DATA-001)
-- Spec: docs/superpowers/specs/2026-11-14-feat-data-001-recompute-after-bar-rewrite.md
-- (Design 2, "The ledger"). The two recompute tools, --re-resolve on the
-- end-of-day resolver and --recompute-premarket on the daily fetcher, write
-- one ledger row for each row they overwrite, in the same transaction as the
-- overwrite: the old values, the new values, whether they differ, and the
-- bars, code version and configuration the new values rest on. --revert-run
-- reads these rows to write the old values back.
--
-- A marker column holds the run id of the committed run that last wrote the
-- row's recomputed columns. NULL means the values are as first written: no
-- recompute has confirmed or replaced them.
--
-- action is VARCHAR(16), not the spec's VARCHAR(8): 'recompute' is nine
-- characters.
CREATE TABLE IF NOT EXISTS bar_recompute_ledger (
    id           BIGSERIAL   PRIMARY KEY,
    run_id       TEXT        NOT NULL,
    target       VARCHAR(32) NOT NULL,  -- 'signal-alert-exits' | 'daily-premarket'
    action       VARCHAR(16) NOT NULL,  -- 'recompute' | 'revert'
    ticker       VARCHAR(10) NOT NULL,
    session_date DATE        NOT NULL,
    row_key      TEXT        NOT NULL,  -- alert_ts in UTC to the microsecond | the date
    old_values   JSONB       NOT NULL,
    new_values   JSONB       NOT NULL,
    changed      BOOLEAN     NOT NULL,
    basis        JSONB       NOT NULL,
    written_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (run_id, target, ticker, row_key)
);
ALTER TABLE signal_alerts     ADD COLUMN IF NOT EXISTS exit_recompute_run TEXT;
ALTER TABLE trades            ADD COLUMN IF NOT EXISTS exit_recompute_run TEXT;
ALTER TABLE market_data_daily ADD COLUMN IF NOT EXISTS pre_recompute_run  TEXT;

-- Bar misprint flags (FEAT-DATA-001)
-- Spec: docs/superpowers/specs/2026-11-16-feat-data-001-bar-misprint-flags-r2.md
-- (Design 2). A print that sits far outside its own minute is flagged here,
-- per bar and side, by gcp/fetchers/intraday_bar_flags.py under the rule of
-- lib/bar_prints.py. No row of market_data_intraday is changed and none is
-- read by a foreign key.
--
-- A coverage row for (ticker, month, rule version) says the month was judged
-- at checked_at over the bars its bars_basis hashes. A bar of that month from
-- first_judged_ts to last_judged_ts with no flag row was judged and not
-- flagged. No coverage row means not judged, never clean.
CREATE TABLE IF NOT EXISTS intraday_bar_flags (
    ticker        VARCHAR(10)      NOT NULL,
    interval      VARCHAR(5)       NOT NULL DEFAULT '1min',
    ts            TIMESTAMPTZ      NOT NULL,   -- the bar's key in market_data_intraday
    side          VARCHAR(4)       NOT NULL CHECK (side IN ('high', 'low')),
    rule_version  VARCHAR(32)      NOT NULL,
    print_kind    VARCHAR(14)      NOT NULL
        CHECK (print_kind IN ('wick', 'open', 'close', 'open_and_close')),
    session_part  VARCHAR(8)       NOT NULL CHECK (session_part IN ('regular', 'extended')),
    observed      DOUBLE PRECISION NOT NULL,   -- the stored high or low
    reference     DOUBLE PRECISION NOT NULL,
    bound         DOUBLE PRECISION NOT NULL,
    scale         DOUBLE PRECISION NOT NULL,
    excess_bp     DOUBLE PRECISION NOT NULL,
    read_start    TIMESTAMPTZ      NOT NULL,   -- the window the pass read for the month
    read_end      TIMESTAMPTZ      NOT NULL,   -- (Design 3, step 1); a replace overlapping it clears the row
    detected_at   TIMESTAMPTZ      NOT NULL,   -- the first pass that flagged it
    checked_at    TIMESTAMPTZ      NOT NULL,   -- the last pass that flagged it
    run_id        TEXT             NOT NULL,
    CHECK (read_start < read_end),
    PRIMARY KEY (ticker, interval, ts, side, rule_version)
);

CREATE TABLE IF NOT EXISTS intraday_bar_flag_coverage (
    ticker              VARCHAR(10)  NOT NULL,
    interval            VARCHAR(5)   NOT NULL DEFAULT '1min',
    -- The month window's first instant (lib.eastern_time.intraday_month_window).
    ts                  TIMESTAMPTZ  NOT NULL,
    rule_version        VARCHAR(32)  NOT NULL,
    month               DATE         NOT NULL,   -- the first of the Eastern month
    read_start          TIMESTAMPTZ  NOT NULL,   -- the window the pass read, margins included;
    read_end            TIMESTAMPTZ  NOT NULL,   -- a replace overlapping it clears the row (Design 7)
    params              JSONB        NOT NULL,
    bars_in_month       INTEGER      NOT NULL,
    bars_judged         INTEGER      NOT NULL,
    first_judged_ts     TIMESTAMPTZ,
    last_judged_ts      TIMESTAMPTZ,
    flags_regular_high  INTEGER      NOT NULL,
    flags_regular_low   INTEGER      NOT NULL,
    flags_extended_high INTEGER      NOT NULL,
    flags_extended_low  INTEGER      NOT NULL,
    bars_basis          JSONB        NOT NULL,   -- gcp.bar_recompute.bars_basis of the rows read
    session_sha256      JSONB        NOT NULL,   -- Eastern date -> sha256 of that date's rows read
    code_version        JSONB        NOT NULL,   -- gcp.bar_recompute.code_version()
    run_id              TEXT         NOT NULL,
    checked_at          TIMESTAMPTZ  NOT NULL,
    CHECK ((bars_judged = 0) = (first_judged_ts IS NULL)),
    CHECK (read_start < read_end),
    PRIMARY KEY (ticker, interval, ts, rule_version)
);


-- ============================================================================
-- FEAT-REPLAY-001 (full-pull replay, spec r2 2026-11-17, Design 1): schema
-- replay, the store a replay run writes instead of the live tables. Every
-- table has replay_run_id first in its primary key and in every unique key
-- (#2077 gap 3), so one run's write or rerun never touches another run's
-- rows. No table here takes a default, a sequence or a foreign key from
-- schema public: LIKE ... INCLUDING DEFAULTS would copy nextval of the live
-- sequence, so every column is written out, the three serial ids are
-- identities owned by the replay table, and defaults are literals, NOW() or
-- gen_random_uuid(). The live CHECK constraints are copied. run_kind has no
-- default here, so a writer that omits it fails instead of labelling a replay
-- row live. Nothing writes these tables while REPLAY_RUN_ID is unset
-- (gcp/replay_store.py holds the write fence). The replay role and its grants
-- are gcp/queries/replay_role_grants.sql, applied by the owner.
-- ============================================================================
CREATE SCHEMA IF NOT EXISTS replay;

CREATE TABLE IF NOT EXISTS replay.runs (
    replay_run_id  TEXT         NOT NULL,
    requested_at   TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    requested_by   TEXT,
    tickers        TEXT[]       NOT NULL,
    first_session  DATE         NOT NULL,
    last_session   DATE         NOT NULL,
    params         JSONB        NOT NULL,   -- what a rerun of the run id must match
    bar_source     JSONB,                   -- session to as_read or vendor_revised, set by fix
    code_version   JSONB        NOT NULL,   -- gcp.bar_recompute.code_version()
    status         VARCHAR(16)  NOT NULL
        CONSTRAINT replay_runs_status_check CHECK (status IN ('pulling', 'pulled', 'fixed', 'compared', 'failed')),
    vendor_calls   INTEGER      NOT NULL DEFAULT 0,
    updated_at     TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT replay_runs_sessions_check CHECK (first_session <= last_session),
    PRIMARY KEY (replay_run_id)
);

-- One row per (run, ticker, month) the pull asked the vendor for, whatever
-- the answer: reason is the FETCH_* reason of fetch_month, request the
-- parameters as sent without the key.
CREATE TABLE IF NOT EXISTS replay.pulls (
    replay_run_id  TEXT         NOT NULL,
    ticker         VARCHAR(10)  NOT NULL,
    month          DATE         NOT NULL,   -- the first of the Eastern month
    requested_at   TIMESTAMPTZ  NOT NULL,
    answered_at    TIMESTAMPTZ,
    reason         VARCHAR(32)  NOT NULL,
    rows           INTEGER,
    newest_ts      TIMESTAMPTZ,
    request        JSONB        NOT NULL,
    body_sha256    TEXT,
    object_name    TEXT,
    PRIMARY KEY (replay_run_id, ticker, month)
);

-- market_data_intraday's columns; ts a true UTC instant.
CREATE TABLE IF NOT EXISTS replay.intraday_bars (
    replay_run_id  TEXT         NOT NULL,
    ticker         VARCHAR(10)  NOT NULL,
    interval       VARCHAR(5)   NOT NULL DEFAULT '1min',
    ts             TIMESTAMPTZ  NOT NULL,
    open           DOUBLE PRECISION,
    high           DOUBLE PRECISION,
    low            DOUBLE PRECISION,
    close          DOUBLE PRECISION,
    volume         BIGINT,
    data_source    VARCHAR(50),
    inserted_at    TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    PRIMARY KEY (replay_run_id, ticker, interval, ts)
);

-- intraday_bar_flags' columns; judged_with says whether the flag came from
-- the pass cut where the live pass could read (cut) or from the whole read
-- window on a bar the cut pass could not judge (full, #2077 gap 2).
CREATE TABLE IF NOT EXISTS replay.intraday_bar_flags (
    replay_run_id  TEXT              NOT NULL,
    ticker         VARCHAR(10)       NOT NULL,
    interval       VARCHAR(5)        NOT NULL DEFAULT '1min',
    ts             TIMESTAMPTZ       NOT NULL,
    side           VARCHAR(4)        NOT NULL
        CONSTRAINT replay_intraday_bar_flags_side_check CHECK (side IN ('high', 'low')),
    rule_version   VARCHAR(32)       NOT NULL,
    print_kind     VARCHAR(14)       NOT NULL
        CONSTRAINT replay_intraday_bar_flags_print_kind_check CHECK (print_kind IN ('wick', 'open', 'close', 'open_and_close')),
    session_part   VARCHAR(8)        NOT NULL
        CONSTRAINT replay_intraday_bar_flags_session_part_check CHECK (session_part IN ('regular', 'extended')),
    observed       DOUBLE PRECISION  NOT NULL,
    reference      DOUBLE PRECISION  NOT NULL,
    bound          DOUBLE PRECISION  NOT NULL,
    scale          DOUBLE PRECISION  NOT NULL,
    excess_bp      DOUBLE PRECISION  NOT NULL,
    read_start     TIMESTAMPTZ       NOT NULL,
    read_end       TIMESTAMPTZ       NOT NULL,
    detected_at    TIMESTAMPTZ       NOT NULL,
    checked_at     TIMESTAMPTZ       NOT NULL,
    run_id         TEXT              NOT NULL,
    judged_with    VARCHAR(4)        NOT NULL
        CONSTRAINT replay_intraday_bar_flags_judged_with_check CHECK (judged_with IN ('cut', 'full')),
    CONSTRAINT replay_intraday_bar_flags_read_check CHECK (read_start < read_end),
    PRIMARY KEY (replay_run_id, ticker, interval, ts, side, rule_version)
);

-- intraday_bar_flag_coverage's columns (the cut pass's counts), plus where
-- the read was cut, from what, and whether a full pass ran.
CREATE TABLE IF NOT EXISTS replay.intraday_bar_flag_coverage (
    replay_run_id       TEXT         NOT NULL,
    ticker              VARCHAR(10)  NOT NULL,
    interval            VARCHAR(5)   NOT NULL DEFAULT '1min',
    ts                  TIMESTAMPTZ  NOT NULL,
    rule_version        VARCHAR(32)  NOT NULL,
    month               DATE         NOT NULL,
    read_start          TIMESTAMPTZ  NOT NULL,
    read_end            TIMESTAMPTZ  NOT NULL,
    params              JSONB        NOT NULL,
    bars_in_month       INTEGER      NOT NULL,
    bars_judged         INTEGER      NOT NULL,
    first_judged_ts     TIMESTAMPTZ,
    last_judged_ts      TIMESTAMPTZ,
    flags_regular_high  INTEGER      NOT NULL,
    flags_regular_low   INTEGER      NOT NULL,
    flags_extended_high INTEGER      NOT NULL,
    flags_extended_low  INTEGER      NOT NULL,
    bars_basis          JSONB        NOT NULL,
    session_sha256      JSONB        NOT NULL,
    code_version        JSONB        NOT NULL,
    run_id              TEXT         NOT NULL,
    checked_at          TIMESTAMPTZ  NOT NULL,
    cut_at              TIMESTAMPTZ,
    cut_source          VARCHAR(16)  NOT NULL
        CONSTRAINT replay_intraday_bar_flag_coverage_cut_source_check CHECK (cut_source IN ('live_coverage', 'none')),
    full_pass           BOOLEAN      NOT NULL,
    CONSTRAINT replay_intraday_bar_flag_coverage_judged_check CHECK ((bars_judged = 0) = (first_judged_ts IS NULL)),
    CONSTRAINT replay_intraday_bar_flag_coverage_read_check CHECK (read_start < read_end),
    PRIMARY KEY (replay_run_id, ticker, interval, ts, rule_version)
);

-- One premarket read per (run, ticker, session, read kind), each from its
-- own source at its own cutoff (Design 4): the eleven PREMARKET_COLUMNS with
-- market_data_daily's types, the prior inputs used and the bars read.
CREATE TABLE IF NOT EXISTS replay.premarket (
    replay_run_id              TEXT              NOT NULL,
    ticker                     VARCHAR(10)       NOT NULL,
    date                       DATE              NOT NULL,
    read_kind                  VARCHAR(16)       NOT NULL
        CONSTRAINT replay_premarket_read_kind_check CHECK (read_kind IN ('refresh_0820', 'refresh_0920', 'nightly_0930')),
    cutoff                     TIMESTAMPTZ       NOT NULL,
    bar_source                 VARCHAR(16)       NOT NULL
        CONSTRAINT replay_premarket_bar_source_check CHECK (bar_source IN ('as_read', 'vendor_revised')),
    as_read_object             TEXT,
    status                     VARCHAR(20)       NOT NULL
        CONSTRAINT replay_premarket_status_check CHECK (status IN ('ok', 'no_premarket_bars')),
    pre_high                   DOUBLE PRECISION,
    pre_low                    DOUBLE PRECISION,
    pre_vwap                   DOUBLE PRECISION,
    pre_volume                 BIGINT,
    gap_pct                    DOUBLE PRECISION,
    pre_range_atr              DOUBLE PRECISION,
    pre_fetched_at             TIMESTAMPTZ,
    pre_excluded_stale_prints  INTEGER,
    pre_excluded_spikes        INTEGER,
    pre_filter_status          VARCHAR(40),
    pre_filter_params          JSONB,
    prior_inputs               JSONB             NOT NULL,
    bars_basis                 JSONB,
    written_at                 TIMESTAMPTZ       NOT NULL DEFAULT NOW(),
    PRIMARY KEY (replay_run_id, ticker, date, read_kind)
);

-- premarket_analysis' columns, keyed by run; the id is this table's own.
CREATE TABLE IF NOT EXISTS replay.premarket_analysis (
    replay_run_id                TEXT NOT NULL,
    id                           BIGINT GENERATED BY DEFAULT AS IDENTITY,
    analysis_date                DATE NOT NULL,
    ticker                       VARCHAR(10) NOT NULL,
    price                        DOUBLE PRECISION,
    rsi                          DOUBLE PRECISION,
    rsi_direction                VARCHAR(4),
    consecutive_up               INTEGER,
    consecutive_down             INTEGER,
    signal_status                VARCHAR(50),
    strat_candle                 VARCHAR(10),
    strat_combo                  VARCHAR(30),
    strat_setup                  BOOLEAN,
    ftfc_score                   DOUBLE PRECISION,
    ftfc_direction               VARCHAR(10),
    ftfc_labels                  JSONB,
    prev_day_high                DOUBLE PRECISION,
    prev_day_low                 DOUBLE PRECISION,
    change_pct                   DOUBLE PRECISION,
    rvol                         DOUBLE PRECISION,
    sma200                       DOUBLE PRECISION,
    bb_upper                     DOUBLE PRECISION,
    bb_lower                     DOUBLE PRECISION,
    ema9                         DOUBLE PRECISION,
    ema20                        DOUBLE PRECISION,
    atr14                        DOUBLE PRECISION,
    volatility_20d               DOUBLE PRECISION,
    macd_cross                   VARCHAR(10),
    vol_regime                   VARCHAR(10),
    above_sma200                 BOOLEAN,
    stoch_rsi_k                  DOUBLE PRECISION,
    stoch_rsi_d                  DOUBLE PRECISION,
    recommended_orb_window       VARCHAR(8),
    recommended_orb_reason       TEXT,
    playbook                     TEXT,
    analysis_ts                  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    data_as_of                   TIMESTAMPTZ,
    data_freshness_status        VARCHAR(20),
    llm_overview                 TEXT,
    llm_orb_explanation          TEXT,
    llm_analysis                 TEXT,
    llm_playbook                 TEXT,
    calls_trigger_price          DOUBLE PRECISION,
    calls_trigger_name           VARCHAR(20),
    calls_stop_price             DOUBLE PRECISION,
    calls_stop_name              VARCHAR(20),
    calls_t1_price               DOUBLE PRECISION,
    calls_t2_price               DOUBLE PRECISION,
    calls_t3_price               DOUBLE PRECISION,
    puts_trigger_price           DOUBLE PRECISION,
    puts_trigger_name            VARCHAR(20),
    puts_stop_price              DOUBLE PRECISION,
    puts_stop_name               VARCHAR(20),
    puts_t1_price                DOUBLE PRECISION,
    puts_t2_price                DOUBLE PRECISION,
    puts_t3_price                DOUBLE PRECISION,
    calls_plan_t1_price          DOUBLE PRECISION,
    calls_plan_t2_price          DOUBLE PRECISION,
    calls_plan_t3_price          DOUBLE PRECISION,
    puts_plan_t1_price           DOUBLE PRECISION,
    puts_plan_t2_price           DOUBLE PRECISION,
    puts_plan_t3_price           DOUBLE PRECISION,
    puts_reanchor_open           DOUBLE PRECISION,
    puts_reanchor_trigger        DOUBLE PRECISION,
    puts_reanchor_trigger_name   VARCHAR(20),
    puts_reanchor_stop           DOUBLE PRECISION,
    puts_reanchor_t1             DOUBLE PRECISION,
    puts_reanchor_t2             DOUBLE PRECISION,
    puts_reanchor_t3             DOUBLE PRECISION,
    puts_reanchor_at             TIMESTAMPTZ,
    calls_trigger_hit_ts         TIMESTAMPTZ,
    calls_t1_hit_ts              TIMESTAMPTZ,
    calls_t2_hit_ts              TIMESTAMPTZ,
    calls_t3_hit_ts              TIMESTAMPTZ,
    calls_stop_hit_ts            TIMESTAMPTZ,
    calls_reversal_after_trigger BOOLEAN,
    calls_time_to_t1_min         INTEGER,
    calls_mae_pct                DOUBLE PRECISION,
    calls_mfe_pct                DOUBLE PRECISION,
    calls_eod_pnl_pct            DOUBLE PRECISION,
    calls_eod_pnl_dollar         DOUBLE PRECISION,
    puts_trigger_hit_ts          TIMESTAMPTZ,
    puts_t1_hit_ts               TIMESTAMPTZ,
    puts_t2_hit_ts               TIMESTAMPTZ,
    puts_t3_hit_ts               TIMESTAMPTZ,
    puts_stop_hit_ts             TIMESTAMPTZ,
    puts_reversal_after_trigger  BOOLEAN,
    puts_time_to_t1_min          INTEGER,
    puts_mae_pct                 DOUBLE PRECISION,
    puts_mfe_pct                 DOUBLE PRECISION,
    puts_eod_pnl_pct             DOUBLE PRECISION,
    puts_eod_pnl_dollar          DOUBLE PRECISION,
    calls_entry_status           VARCHAR(16),
    calls_fill_price             DOUBLE PRECISION,
    calls_exit_reason            VARCHAR(8),
    puts_entry_status            VARCHAR(16),
    puts_fill_price              DOUBLE PRECISION,
    puts_exit_reason             VARCHAR(8),
    calls_plan_entry_status      VARCHAR(16),
    calls_plan_fill_price        DOUBLE PRECISION,
    calls_plan_fill_ts           TIMESTAMPTZ,
    calls_plan_r                 DOUBLE PRECISION,
    calls_plan_r_status          VARCHAR(24),
    calls_plan_t1_hit_ts         TIMESTAMPTZ,
    calls_plan_t2_hit_ts         TIMESTAMPTZ,
    calls_plan_t3_hit_ts         TIMESTAMPTZ,
    calls_plan_exit              TEXT,
    puts_plan_entry_status       VARCHAR(16),
    puts_plan_fill_price         DOUBLE PRECISION,
    puts_plan_fill_ts            TIMESTAMPTZ,
    puts_plan_r                  DOUBLE PRECISION,
    puts_plan_r_status           VARCHAR(24),
    puts_plan_t1_hit_ts          TIMESTAMPTZ,
    puts_plan_t2_hit_ts          TIMESTAMPTZ,
    puts_plan_t3_hit_ts          TIMESTAMPTZ,
    puts_plan_exit               TEXT,
    outcome_resolved_at          TIMESTAMPTZ,
    outcome_resolver_version     VARCHAR(20),
    level_basis                  JSONB,
    tf_continuity                VARCHAR(12),
    tf_continuity_frames         JSONB,
    misprint_rule                VARCHAR(32),
    misprints_ignored            INTEGER,
    run_kind                     VARCHAR(16) NOT NULL,
    CONSTRAINT replay_premarket_analysis_run_kind_check CHECK (run_kind IN ('live', 'replay', 'backfill')),
    PRIMARY KEY (replay_run_id, id),
    UNIQUE (replay_run_id, analysis_date, ticker)
);

-- premarket_analysis_history's columns, keyed by run; the id is this
-- table's own.
CREATE TABLE IF NOT EXISTS replay.premarket_analysis_history (
    replay_run_id          TEXT NOT NULL,
    id                     BIGINT GENERATED BY DEFAULT AS IDENTITY,
    analysis_date          DATE NOT NULL,
    ticker                 VARCHAR(10) NOT NULL,
    price                  DOUBLE PRECISION,
    rsi                    DOUBLE PRECISION,
    rsi_direction          VARCHAR(4),
    consecutive_up         INTEGER,
    consecutive_down       INTEGER,
    signal_status          VARCHAR(50),
    strat_candle           VARCHAR(10),
    strat_combo            VARCHAR(30),
    strat_setup            BOOLEAN,
    ftfc_score             DOUBLE PRECISION,
    ftfc_direction         VARCHAR(10),
    ftfc_labels            JSONB,
    prev_day_high          DOUBLE PRECISION,
    prev_day_low           DOUBLE PRECISION,
    change_pct             DOUBLE PRECISION,
    rvol                   DOUBLE PRECISION,
    sma200                 DOUBLE PRECISION,
    bb_upper               DOUBLE PRECISION,
    bb_lower               DOUBLE PRECISION,
    ema9                   DOUBLE PRECISION,
    ema20                  DOUBLE PRECISION,
    atr14                  DOUBLE PRECISION,
    volatility_20d         DOUBLE PRECISION,
    macd_cross             VARCHAR(10),
    vol_regime             VARCHAR(10),
    above_sma200           BOOLEAN,
    stoch_rsi_k            DOUBLE PRECISION,
    stoch_rsi_d            DOUBLE PRECISION,
    recommended_orb_window VARCHAR(8),
    recommended_orb_reason TEXT,
    playbook               TEXT,
    data_as_of             TIMESTAMPTZ,
    data_freshness_status  VARCHAR(20),
    llm_overview           TEXT,
    llm_orb_explanation    TEXT,
    llm_analysis           TEXT,
    llm_playbook           TEXT,
    written_at             TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    run_kind               VARCHAR(20) NOT NULL,
    triggered_by           VARCHAR(64),
    notes                  TEXT,
    calls_trigger_price    DOUBLE PRECISION,
    calls_trigger_name     VARCHAR(20),
    calls_stop_price       DOUBLE PRECISION,
    calls_stop_name        VARCHAR(20),
    calls_t1_price         DOUBLE PRECISION,
    calls_t2_price         DOUBLE PRECISION,
    calls_t3_price         DOUBLE PRECISION,
    puts_trigger_price     DOUBLE PRECISION,
    puts_trigger_name      VARCHAR(20),
    puts_stop_price        DOUBLE PRECISION,
    puts_stop_name         VARCHAR(20),
    puts_t1_price          DOUBLE PRECISION,
    puts_t2_price          DOUBLE PRECISION,
    puts_t3_price          DOUBLE PRECISION,
    calls_plan_t1_price    DOUBLE PRECISION,
    calls_plan_t2_price    DOUBLE PRECISION,
    calls_plan_t3_price    DOUBLE PRECISION,
    puts_plan_t1_price     DOUBLE PRECISION,
    puts_plan_t2_price     DOUBLE PRECISION,
    puts_plan_t3_price     DOUBLE PRECISION,
    level_basis            JSONB,
    tf_continuity          VARCHAR(12),
    tf_continuity_frames   JSONB,
    misprint_rule          VARCHAR(32),
    misprints_ignored      INTEGER,
    PRIMARY KEY (replay_run_id, id),
    UNIQUE (replay_run_id, analysis_date, ticker, written_at)
);

-- strat_levels' columns, keyed by run then the live key.
CREATE TABLE IF NOT EXISTS replay.strat_levels (
    replay_run_id      TEXT           NOT NULL,
    ticker             VARCHAR(10)    NOT NULL,
    as_of              TIMESTAMPTZ    NOT NULL,
    level_name         VARCHAR(50)    NOT NULL,
    price              NUMERIC(12,4)  NOT NULL,
    timeframe          VARCHAR(8),
    level_type         VARCHAR(20),
    strat_class        VARCHAR(16),
    is_current         BOOLEAN        DEFAULT FALSE,
    period_label       VARCHAR(40),
    source_data_as_of  TIMESTAMPTZ,
    inserted_at        TIMESTAMPTZ    NOT NULL DEFAULT NOW(),
    PRIMARY KEY (replay_run_id, ticker, as_of, level_name)
);

-- insight_reports' columns, keyed by run.
CREATE TABLE IF NOT EXISTS replay.insight_reports (
    replay_run_id   TEXT           NOT NULL,
    id              UUID           NOT NULL DEFAULT gen_random_uuid(),
    ticker          VARCHAR(10)    NOT NULL,
    as_of           TIMESTAMPTZ    NOT NULL,
    report          JSONB          NOT NULL,
    model_versions  JSONB          NOT NULL,
    cost_usd        NUMERIC(10,4),
    per_role_cost   JSONB,
    latency_ms      INTEGER,
    created_at      TIMESTAMPTZ    NOT NULL DEFAULT NOW(),
    run_kind        VARCHAR(16)    NOT NULL
        CONSTRAINT replay_insight_reports_run_kind_check CHECK (run_kind IN ('live', 'replay', 'backfill')),
    PRIMARY KEY (replay_run_id, id),
    UNIQUE (replay_run_id, ticker, as_of)
);

-- insight_runs' columns, keyed by run; report_id references the run's own
-- replay.insight_reports row.
CREATE TABLE IF NOT EXISTS replay.insight_runs (
    replay_run_id  TEXT         NOT NULL,
    id             UUID         NOT NULL DEFAULT gen_random_uuid(),
    ticker         VARCHAR(10)  NOT NULL,
    status         VARCHAR(16)  NOT NULL DEFAULT 'queued'
        CONSTRAINT replay_insight_runs_status_check CHECK (status IN ('queued', 'running', 'done', 'failed')),
    trigger        VARCHAR(16)  NOT NULL DEFAULT 'on_demand'
        CONSTRAINT replay_insight_runs_trigger_check CHECK (trigger IN ('on_demand', 'scheduled', 'local_dev', 'manual_batch',
                           'cache_hit', 'replay_refresh')),
    started_at     TIMESTAMPTZ,
    finished_at    TIMESTAMPTZ,
    error          TEXT,
    report_id      UUID,
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    PRIMARY KEY (replay_run_id, id),
    FOREIGN KEY (replay_run_id, report_id) REFERENCES replay.insight_reports (replay_run_id, id)
);

-- insight_reports_history's columns, keyed by run; the id is this table's
-- own and insight_run_id references the run's own replay.insight_runs row.
CREATE TABLE IF NOT EXISTS replay.insight_reports_history (
    replay_run_id   TEXT           NOT NULL,
    id              BIGINT GENERATED BY DEFAULT AS IDENTITY,
    insight_run_id  UUID,
    ticker          VARCHAR(10)    NOT NULL,
    as_of           TIMESTAMPTZ    NOT NULL,
    report          JSONB          NOT NULL,
    model_versions  JSONB,
    cost_usd        NUMERIC(10,4),
    per_role_cost   JSONB,
    latency_ms      INTEGER,
    written_at      TIMESTAMPTZ    NOT NULL DEFAULT NOW(),
    run_kind        VARCHAR(20)    NOT NULL,
    triggered_by    VARCHAR(64),
    notes           TEXT,
    PRIMARY KEY (replay_run_id, id),
    UNIQUE (replay_run_id, ticker, as_of, written_at),
    FOREIGN KEY (replay_run_id, insight_run_id) REFERENCES replay.insight_runs (replay_run_id, id)
);

-- Spec: docs/superpowers/specs/2026-11-05-feat-option-001-chain-collector-recovery.md
-- written only by gcp/options_chain_recovery.py
CREATE TABLE IF NOT EXISTS options_partition_revisions (
    ticker                   VARCHAR(10)  NOT NULL,
    snapshot_date            DATE         NOT NULL,
    run_id                   CHAR(64)     NOT NULL,   -- sha256 of run_header
    run_header               JSONB        NOT NULL,   -- the canonical run header (design 5), verbatim
    captured_at              TIMESTAMPTZ  NOT NULL,   -- vendor bytes captured
    computed_at              TIMESTAMPTZ  NOT NULL,   -- derived rows computed (informational)
    published_at             TIMESTAMPTZ,             -- NULL until phase 2; the only as-of boundary
    partition_content_sha256 CHAR(64)     NOT NULL,   -- over the sorted per-row content hashes
    manifest_sha256          CHAR(64)     NOT NULL,   -- over the canonical manifest entries
    PRIMARY KEY (ticker, snapshot_date, run_id)
);
CREATE INDEX IF NOT EXISTS ix_options_partition_revisions_pub
    ON options_partition_revisions (ticker, snapshot_date, published_at);

-- Spec: docs/superpowers/specs/2026-11-05-feat-option-001-chain-collector-recovery.md
-- written only by gcp/options_chain_recovery.py
CREATE TABLE IF NOT EXISTS options_recovery_manifest (
    run_id               CHAR(64)  NOT NULL,
    table_name           TEXT      NOT NULL,
    pk_json              TEXT      NOT NULL,          -- full primary key, canonical column order
    disposition          TEXT      NOT NULL,          -- rewritten | no_op | deleted
    content_sha256_before CHAR(64),
    content_sha256_after  CHAR(64),
    source_identity      JSONB     NOT NULL,          -- endpoint, parameters, byte sha256, captured_at
    pipeline             TEXT      NOT NULL,          -- module path and git commit
    configuration_sha256 CHAR(64)  NOT NULL,
    model_rule           TEXT      NOT NULL,
    artifact_sha256      TEXT      NOT NULL,
    code_identity        TEXT      NOT NULL,          -- image digest
    PRIMARY KEY (run_id, table_name, pk_json)
);
