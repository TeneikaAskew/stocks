# Disaster Recovery Runbook

**Last reviewed:** unknown · **Last scanned:** 2026-12-29 · **Owner:** TBD

**Audience:** the one person operating this system, under pressure, at 3 AM. Practical not exhaustive.
**Generated 2026-05-02** from `gcp_inventory.json`, `gcp/deploy.sh`, [05-a-ARCHITECTURE.md](docs/product/infrastructure/05-a-ARCHITECTURE.md), and [05-c-DATA_DEPENDENCIES.md](docs/product/infrastructure/05-c-DATA_DEPENDENCIES.md). Numbers below were derived from live `gcloud` checks at generation time, not invented.

---

## 1. RTO and RPO

These are derived from the actual backup config — `gcloud sql instances describe trading-db` reports `backupConfiguration: enabled=true, retainedBackups=7, startTime=03:00 UTC, transactionLogRetentionDays=7`. The bucket has no versioning. Read this section as **real numbers, not aspirational**.

| Layer | RTO (time-to-recover) | RPO (data loss tolerated) | Notes |
|---|---|---|---|
| **Cloud SQL `trading-db`** | 30-60 min | **~5 min** | PITR enabled (7d transaction log retention). Without PITR, RPO would be 24h (one daily backup). |
| **GCS `adept-mountain-474619-d4-trading-data`** | ∞ for missing data | ∞ | **No versioning, no backup.** Loss is permanent unless the file can be re-fetched from an external API (AlphaVantage daily/intraday only, no historical re-issue). |
| **Cloud Run Jobs (66 live) + Schedulers (67)** | 60-90 min | n/a (stateless) | `gcp/deploy.sh all` recreates the **67 declared** jobs and `deploy.sh schedulers` the 67 entries. It does **not** recreate a job made by hand with `gcloud run jobs create` that has no `deploy_*` function; none remain since the 10 hand-made research one-offs were deleted live on 2026-11-14 (ARCHITECTURE.md §15 names them), and `p2-build-gamma-levels`, which `gamma-levels-daily` schedules, has been declared since 2026-09-07. |
| **Cloud Run Services (3: solyra-api-staging, discord-interactions, failure-notifier)** | 30 min | n/a | TWO scripts: `gcp/deploy.sh` redeploys `discord-interactions` and `failure-notifier`, `platform/deploy.sh` the API service (step 10 below; `solyra-api-prod` was retired on 2026-10-10, [stocks#1366](https://github.com/TeneikaAskew/stocks/pull/1366)). `solyra-api-staging` is NOT optional in a rebuild: it is the API the frontend actually calls, and `api.stocks.insightscollective.org` maps to it (`STAGING_API` in solyra's `src/lib/apiTargets.ts`), so omitting it leaves the user-facing app dead. |
| **Secret Manager (22 secrets)** | 1-4 hours **per secret you can't recover** | 100% loss for unrecoverable secrets | No automated backup. API keys must be re-issued from each provider (AV, FRED, Anthropic, Discord, GitHub PAT, etc.). DB password is internal — can re-rotate via Cloud SQL. |
| **Whole-project rebuild** | 4-8 hours | Whatever Cloud SQL backup you can restore (≤ 7 days old) | Rebuild sequence in §4 below. |

**Bottom line:** the only piece with a real DR posture is Cloud SQL. Everything else is "redeploy from git + Secret Manager." If you lose **both** Cloud SQL **and** Secret Manager simultaneously, you're rebuilding from external API key reissuance — that's the long pole.

---

## 2. Failure scenarios

### 2.1 Cloud SQL instance down or corrupted

**Detection signal**
- Brief at 8:30 ET errors with `pg8000.exceptions.DatabaseError` in [premarket-brief logs](https://console.cloud.google.com/run/jobs/executions/details/us-east1/premarket-brief)
- FastAPI dashboard shows 500s on `/api/dashboard/brief/{ticker}`
- failure-notifier creates a GitHub issue (the log sink fires on `severity>=ERROR` from any Cloud Run Job)

**Immediate response (5 min)**
```bash
# Confirm instance state
gcloud sql instances describe trading-db --project=adept-mountain-474619-d4 \
  --format='value(state,settings.activationPolicy)'

# If state != RUNNABLE — investigate via Cloud Console → SQL → trading-db → Operations
# If RUNNABLE but unreachable — check Cloud SQL Auth Proxy connectivity from a Cloud Run Job
```

**Recovery — minor corruption (PITR within 7 days)**
```bash
# Pick the timestamp BEFORE the corruption (UTC, ISO-8601)
gcloud sql instances clone trading-db trading-db-recovered \
  --point-in-time=2026-05-02T05:00:00Z \
  --project=adept-mountain-474619-d4

# Validate the clone
gcloud sql instances describe trading-db-recovered

# Cut over: rename or update CLOUD_SQL_CONNECTION_NAME secret to point at the clone
gcloud secrets versions add cloud-sql-connection-name --data-file=- <<<"adept-mountain-474619-d4:us-east1:trading-db-recovered"

# Redeploy ALL jobs/services so they pick up the new secret value (env var is set at deploy time)
./gcp/deploy.sh all
```

**Recovery — full instance loss (restore from latest daily backup)**
```bash
# List backups (kept 7)
gcloud sql backups list --instance=trading-db --project=adept-mountain-474619-d4

# Restore (creates a new instance from the backup)
gcloud sql backups restore <BACKUP_ID> \
  --restore-instance=trading-db-restored \
  --backup-instance=trading-db \
  --project=adept-mountain-474619-d4

# Same cut-over flow as above
```

**Verification**
```bash
# Confirm row counts on the 5 critical tables haven't dropped
gcloud sql connect trading-db-recovered --user=trading_user --quiet <<EOF
SELECT 'market_data_daily' AS t, COUNT(*) FROM market_data_daily UNION ALL
SELECT 'market_data_intraday', COUNT(*) FROM market_data_intraday UNION ALL
SELECT 'earnings_calendar', COUNT(*) FROM earnings_calendar UNION ALL
SELECT 'insight_reports', COUNT(*) FROM insight_reports UNION ALL
SELECT 'historical_signals', COUNT(*) FROM historical_signals;
EOF

# Trigger a brief manually and confirm it posts to Discord
gcloud run jobs execute premarket-brief --region=us-east1 --wait
```

---

### 2.2 GCS bucket data loss

**Detection signal**
- `gs://adept-mountain-474619-d4-trading-data` returns 404 / empty listing
- Jobs that write parquet snapshots (`fetch_market_data`, `migrate_to_gcp`) emit warnings about missing prefixes

**Immediate response (10 min) — DON'T panic**
GCS is the **secondary** store. The canonical store is Cloud SQL. If the bucket is gone but Cloud SQL is intact, **the platform still functions** — only the historical parquet snapshots and Cloud Build sources are lost.

```bash
# Confirm bucket state
gcloud storage buckets describe gs://adept-mountain-474619-d4-trading-data 2>&1
gcloud storage ls gs://adept-mountain-474619-d4-trading-data | head

# Check if it's a permission issue vs. actual loss
gcloud storage buckets get-iam-policy gs://adept-mountain-474619-d4-trading-data
```

**Recovery**
> ⚠️ **There is no backup.** Versioning is OFF (verified `versioning_enabled=<empty>` from `gcloud storage buckets describe`). The 730-day lifecycle rule on `raw/` deletes content rather than archives it. **Whatever's gone is gone.**

If actual loss:
```bash
# Recreate the bucket
gcloud storage buckets create gs://adept-mountain-474619-d4-trading-data \
  --location=us-east1 --uniform-bucket-level-access

# Re-grant SA access
gcloud storage buckets add-iam-policy-binding gs://adept-mountain-474619-d4-trading-data \
  --member="serviceAccount:trading-runner@adept-mountain-474619-d4.iam.gserviceaccount.com" \
  --role=roles/storage.objectAdmin

# Re-run migrate to repopulate from local parquet (if you still have a local copy)
./gcp/deploy.sh migrate
```

**Verification**
```bash
# Subsequent fetcher run should write parquet again
gcloud run jobs execute fetch-market-data --region=us-east1 --wait
gcloud storage ls gs://adept-mountain-474619-d4-trading-data/parquet/ | head
```

**Risk recommendation:** enable bucket versioning (`gcloud storage buckets update gs://... --versioning`) — adds ~$0.005/GB/month for a few cents/month and gives you 30-day soft-delete of accidentally-overwritten objects. See §5.

---

### 2.3 AlphaVantage API outage or rate limit

**Detection signal**
- `fetch_market_data` / `fetch_alphavantage_intraday` / `fetch_news_sentiment` exit with HTTP 429 or empty CSV body
- Per [05-c-DATA_DEPENDENCIES.md §6](docs/product/infrastructure/05-c-DATA_DEPENDENCIES.md#6-blast-radius-per-cloud-run-job), `fetch-market-data` failure cascades to ~10 downstream consumers

**Immediate response (no automated mitigation)**
- Check status: AlphaVantage doesn't publish a public status page. Test directly:
  ```bash
  AV_KEY=$(gcloud secrets versions access latest --secret=av-api-key)
  curl -s "https://www.alphavantage.co/query?function=GLOBAL_QUOTE&symbol=SPY&apikey=$AV_KEY" | head -c 200
  ```
- A response containing `"Information"` or `"Note"` keys = rate-limited (free tier = 25/day, this account's premium tier = 600/min, `lib/config.py:123`)
- A response containing the actual quote = AV is up; problem is upstream

**Recovery — rate limit hit**
- **Wait.** Rate limit window resets within minutes (premium) or 24 hours (free).
- **Don't retry in a tight loop.** The fetchers all use `_safe_int` / `_safe_num` paths and don't retry on rate-limit; a tight retry loop is more likely to extend the rate-limit window than escape it.
- Consider stopping any active backfill jobs that are burning quota:
  ```bash
  gcloud run jobs executions list --job=fetch-market-data --limit=5 --filter='status.conditions.type=Completed AND status.conditions.status=Unknown'
  # Cancel any RUNNING execution that's burning quota
  gcloud run jobs executions cancel <execution-name> --region=us-east1
  ```

**Recovery — AV outage**

The EW scorer is retired and is not an outage-recovery consumer. The remaining `evaluate_ew_strikes.py` compatibility module supplies only the shared NYSE calendar; it performs no scoring or fetching.
- The pipeline degrades gracefully: `compute_earnings_reactions` reads existing rows; the brief reads the most recent `market_data_daily` row even if today's didn't land.
- The `freshness-watchdog` Cloud Run Job (`gcp/deploy.sh`) will eventually fire alerts on stale data — see [05-g-DATA_PIPELINE.md §1](docs/product/infrastructure/05-g-DATA_PIPELINE.md) for the alert criteria.

**Verification**
```bash
# After AV recovers, manually re-trigger the failed scheduled jobs:
gcloud run jobs execute fetch-market-data --region=us-east1 --wait
# Then verify the row landed:
gcloud sql connect trading-db --user=trading_user --quiet <<<"SELECT MAX(date) FROM market_data_daily WHERE ticker='IWM';"
```

---

### 2.4 Discord webhook failure

**Detection signal**
- The 8:30 ET brief generates successfully (table is populated, `Persisted N rows...` in logs) but the post to Discord doesn't appear
- The `send_to_discord` function in [`gcp/premarket_brief.py`](gcp/premarket_brief.py) raises `requests.HTTPError` on the webhook POST
- failure-notifier may or may not catch it depending on whether the error becomes a non-zero exit

**Immediate response (5 min)**
- Test the webhook directly:
  ```bash
  WEBHOOK=$(gcloud secrets versions access latest --secret=discord-webhook-insights)
  curl -sS -X POST -H "Content-Type: application/json" \
    -d '{"content":"runbook test"}' "$WEBHOOK"
  ```
- If 401 / 404 — the webhook URL was deleted or rotated in Discord. Need a new one.
- If 429 — Discord rate-limited the channel; back off, retry in 5-10 min.

**Recovery**
1. Discord → Server Settings → Integrations → Webhooks → recreate the webhook
2. Update Secret Manager:
   ```bash
   echo -n "<new-webhook-url>" | gcloud secrets versions add discord-webhook-insights --data-file=-
   ```
3. Redeploy any job that bakes the webhook URL into env vars at deploy time. Per `gcp/deploy.sh`, the brief / monitor / insight-discord-push jobs all use `_env_string()` which captures the **current** secret value at deploy time:
   ```bash
   ./gcp/deploy.sh premarket
   ./gcp/deploy.sh monitor
   ./gcp/deploy.sh insights
   ```
4. ⚠️ **The discord-interactions Cloud Run Service uses `--set-secrets` (live secret reference)** so it does NOT need redeployment. Verify the difference per service before touching things.

**Verification**
```bash
# Trigger a brief and watch for Discord delivery
gcloud run jobs execute premarket-brief --region=us-east1 --wait
# Then confirm the embed landed in the Discord channel
```

---

### 2.5 Cloud Run Job stuck in failure loop

**Detection signal**
- failure-notifier opens repeated GitHub issues for the same job (label `gcp-job-failure`)
- `gcloud run jobs executions list --job=<NAME>` shows consecutive `Failed` executions
- Cloud Scheduler still fires (it's an HTTP trigger; it doesn't know the job's exit status)

**Immediate response (10 min)**
```bash
# Identify the failing job
gcloud run jobs executions list --region=us-east1 --filter='status.conditions.status=False' --limit=10 \
  --format='table(metadata.labels.run\.googleapis\.com/job,metadata.name,status.completionTime,status.conditions.message)'

# Pull the last failed execution's logs
gcloud logging read 'resource.type=cloud_run_job AND resource.labels.job_name=<NAME> AND severity>=ERROR' \
  --limit=20 --format='value(timestamp,textPayload)'
```

**Recovery — stop the bleeding (silence the cron loop while you fix it)**
```bash
# Pause the scheduler so it stops re-triggering
gcloud scheduler jobs pause <NAME>-daily --location=us-east1

# Fix the underlying issue — usually one of:
#   a) Code regression — git log + revert / forward-fix
#   b) Missing secret / env var — gcloud secrets list + check deploy.sh
#   c) Schema drift — gcloud sql connect + verify column shape
#   d) Image is stale — rebuild with `./gcp/deploy.sh build`

# Manually run the job to verify the fix
gcloud run jobs execute <NAME> --region=us-east1 --wait

# Resume the scheduler
gcloud scheduler jobs resume <NAME>-daily --location=us-east1
```

**Verification**
- Next scheduled execution must complete with `status.conditions.status=True`. Wait one cron cycle (typically <24h) before declaring it fixed.

---

### 2.6 Secret Manager secret rotated or deleted

**Detection signal**
- All Cloud Run Jobs deployed with `--set-secrets DB_PASS=db-trading-pass:latest` start failing with `password authentication failed for user "trading_user"`
- Or jobs deployed with `--set-env-vars` (a snapshot at deploy time) keep working until the next redeploy then fail

**Immediate response (5 min)**
```bash
# Confirm secret existence + version state
gcloud secrets list --filter='name~db-trading-pass'
gcloud secrets versions list db-trading-pass

# If the secret exists but the job's pinned version is destroyed:
gcloud secrets versions list db-trading-pass --filter='state=DESTROYED'
```

**Recovery — rotation forced (need new secret value)**
1. Rotate at the source (e.g., reset the Cloud SQL `trading_user` password):
   ```bash
   NEW_PASS=$(openssl rand -base64 32)
   gcloud sql users set-password trading_user --instance=trading-db --password="$NEW_PASS"
   echo -n "$NEW_PASS" | gcloud secrets versions add db-trading-pass --data-file=-
   ```
2. **All `--set-secrets`-deployed jobs auto-pick up `:latest`** — no redeploy needed for Cloud SQL pass since PR #170 standardized this.
3. **Jobs deployed with `--set-env-vars` (legacy)** — redeploy to bake the new value:
   ```bash
   ./gcp/deploy.sh all
   ```

**Recovery — secret deleted**
- If a secret is deleted (not rotated), `--set-secrets` references will start failing on the next job execution.
- Recreate from a known-good source (your password manager, the original vendor's credential portal, or `openssl rand` for self-issued):
  ```bash
  echo -n "<value>" | gcloud secrets create <name> --data-file=- --replication-policy=automatic
  ```
- For external API keys (AV, FRED, Anthropic, Discord, GitHub PAT) — these are **non-recoverable from GCP**. You must regenerate from the provider's portal.

**Verification**
```bash
gcloud run jobs execute premarket-brief --region=us-east1 --wait
gcloud logging read 'labels."run.googleapis.com/execution_name"=<exec-id> AND severity>=ERROR' --limit=5
```

---

### 2.7 Cloud Build push failure during deploy

**Detection signal**
- `./gcp/deploy.sh build` exits non-zero
- `gcloud builds list --limit=5` shows `STATUS: FAILURE` or `TIMEOUT`

**Immediate response (10 min)**
```bash
# Get the failed build's log URL
gcloud builds list --limit=3 --format='value(id,status,createTime,logUrl)'

# Pull the last 100 lines of the failed log
gcloud builds log <BUILD_ID> | tail -100
```

Common causes (in observed frequency):
1. **Docker image registry quota / permissions** — verify `roles/artifactregistry.writer` on the build service account
2. **Dockerfile pip-install failure** — package version conflict; check `requirements-gcp.txt` against published wheels
3. **Cloud Build timeout (default 60 min)** — large image rebuilds; bump `--timeout=20m` or trim base image
4. **Source bucket permission drift** — `adept-mountain-474619-d4_cloudbuild` bucket lost an IAM grant

**Recovery**
```bash
# Cancel hung builds first
gcloud builds cancel <BUILD_ID>

# Re-attempt with verbose output
./gcp/deploy.sh build 2>&1 | tee /tmp/build.log

# If pip-conflict — pin/unpin the offending package and retry
```

**Verification**
- Successful build emits `latest: digest: sha256:...` and `STATUS: SUCCESS` in the manifest line
- The next `gcloud run jobs execute <ANY_JOB>` should pull the new image (`:latest` is auto-resolved at execution start)

---

### 2.8 Full project loss (worst case: everything in GCP is gone)

**Detection signal**
- The project `adept-mountain-474619-d4` returns 404 / "not found" on `gcloud projects describe`
- Or: every resource you query returns "not found" — you're effectively rebuilding

**Immediate response (15 min)**
- Verify it's actual loss vs. an auth issue:
  ```bash
  gcloud auth list
  gcloud config list
  gcloud projects describe adept-mountain-474619-d4
  ```
- If real loss — read §4 (Rebuild from scratch). The flow takes 4-8 hours assuming external API keys can be re-issued.

**Critical: the GitHub repo is the source of truth.** Everything in `gcp/`, `lib/`, `scripts/`, `platform/` is recoverable. The `gcp/schema.sql` recreates every Cloud SQL table (idempotent). The Discord webhook URLs are rotatable. The Cloud SQL **data** is the only piece you can't rebuild — see §4 step 11 for the data-recovery options.

---

## 3. Backup posture audit

| Resource | Backup mechanism | Verified restorable? | Status |
|---|---|---|---|
| **Cloud SQL `trading-db`** | Daily automated backups @ 03:00 UTC, 7-backup retention; transaction log retention 7d enables PITR | ❌ Never tested | ⚠️ **Backups exist but no rehearsed restore.** Worth a one-time `gcloud sql backups restore` to a `-test` instance to validate. |
| **GCS `adept-mountain-474619-d4-trading-data`** | None — versioning OFF; 730-day delete lifecycle on `raw/` | n/a | 🔴 **No backup.** Risk-low (Cloud SQL is canonical), but if a fetcher ever writes corrupted parquet on top of good parquet, the good copy is gone. **Recommend: enable versioning.** |
| **GCS `adept-mountain-474619-d4_cloudbuild`** | Auto-managed by Cloud Build (24h source retention) | n/a | 🟢 OK — the source tarballs aren't worth backing up; Cloud Build auto-prunes anyway. |
| **Secret Manager (22 secrets)** | None at the Secret Manager level | n/a | ⚠️ **No automated backup.** Internal secrets (DB pass, admin token) can be re-generated. External secrets (AV, FRED, Anthropic, Discord webhook, GitHub PAT, EW user/pass, Benzinga, sec-user-agent) **must be re-issued from each provider** — this is the long pole on whole-project rebuild. **Recommend: print or 1Password-archive the values you can't easily re-issue.** |
| **Container images (Artifact Registry)** | None — no retention policy on `trading/trading-system` | n/a | 🟢 OK — `./gcp/deploy.sh build` rebuilds from current source in ~3 min. Old images aren't load-bearing for DR. |
| **Cloud Run Jobs (66) / Services (3)** | Config in `gcp/deploy.sh` (git) | ✅ Implicitly tested every time we deploy | 🟢 OK — `deploy.sh all` recreates everything from scratch. |
| **Cloud Scheduler (67 jobs)** | Config in `gcp/deploy.sh::deploy_schedulers` (git) | ✅ Implicitly tested | 🟢 OK — `deploy.sh schedulers` recreates from scratch. Last-tested 2026-05-01 when premarket-brief schedulers were recreated. |
| **Pub/Sub (`gcp-job-failures` + DLQ)** | Topics auto-recreated by `deploy.sh` (no message retention beyond default 7d) | n/a | 🟢 OK — topics are config; messages are ephemeral. |
| **Log sink (`gcp-job-failures-sink`)** | Created by `setup_notifier_secrets` in deploy.sh | ✅ | 🟢 OK |
| **Code (this repo)** | GitHub | ✅ Tested with every clone | 🟢 OK |

**Backup gaps ranked by risk:**

1. 🔴 **Secret Manager external API keys** — single source of truth is GCP; if that's gone, you're calling AV/FRED/Anthropic support to re-issue.
2. 🔴 **GCS bucket versioning OFF** — a bad parquet write silently overwrites a good one, no recovery.
3. ⚠️ **Cloud SQL backup never restore-tested** — backups exist but there's no evidence the restore path works. Should validate annually.

---

## 4. Rebuild from scratch

Numbered sequence to recreate the entire project from a clean slate, given (a) the GitHub repo, (b) the external API keys you can re-issue, (c) a Google account with billing.

```bash
# === Step 1: Create the GCP project ===
gcloud projects create adept-mountain-474619-d4 --name="Trading System"
gcloud config set project adept-mountain-474619-d4
gcloud beta billing projects link adept-mountain-474619-d4 \
    --billing-account=<YOUR_BILLING_ACCOUNT_ID>

# === Step 2: Enable APIs ===
gcloud services enable sqladmin.googleapis.com run.googleapis.com \
    cloudbuild.googleapis.com cloudscheduler.googleapis.com \
    secretmanager.googleapis.com artifactregistry.googleapis.com \
    storage.googleapis.com cloudtasks.googleapis.com pubsub.googleapis.com \
    logging.googleapis.com iam.googleapis.com aiplatform.googleapis.com

# === Step 3: Create service account ===
gcloud iam service-accounts create trading-runner \
    --display-name="Trading System Runner"
SA_EMAIL=trading-runner@adept-mountain-474619-d4.iam.gserviceaccount.com
for ROLE in roles/cloudsql.client roles/storage.objectAdmin \
            roles/secretmanager.secretAccessor roles/run.invoker \
            roles/cloudtasks.enqueuer roles/aiplatform.user; do
    gcloud projects add-iam-policy-binding adept-mountain-474619-d4 \
        --member="serviceAccount:${SA_EMAIL}" --role="${ROLE}"
done

# === Step 4: Provision Cloud SQL ===
./gcp/setup_cloud_sql.sh   # called by deploy.sh setup
# This creates: trading-db (POSTGRES_15, db-g1-small, us-east1-c),
# database 'trading', user 'trading_user' with auto-generated pass,
# stores DB_PASS in Secret Manager.
./gcp/deploy.sh setup

# === Step 5: Apply schema ===
./gcp/deploy.sh apply-schema   # idempotent — every CREATE is IF NOT EXISTS

# === Step 6: Create the trading-data bucket ===
gcloud storage buckets create gs://adept-mountain-474619-d4-trading-data \
    --location=us-east1 --uniform-bucket-level-access

# === Step 7: Re-issue + store external API secrets ===
# This is the LONG POLE. For each, get the value from the provider's portal:
#   - av-api-key (alphavantage.co)
#   - fred-api-key (research.stlouisfed.org)
#   - ew-user / ew-pass (earningswhispers.com): RETAINED Secret Manager
#     resources, not deleted. Since the 2026-10-31 EarningsWhispers
#     retirement this deployment source no longer reads or binds them, so
#     there is nothing to re-issue for them. A live fetch-earnings-calendar
#     job keeps any EW_USER / EW_PASS value it already carries until a
#     separately authorized redeploy (./gcp/deploy.sh earnings-calendar)
#     and a names-only check of its env; this source change performs and
#     verifies neither.
#   - benzinga-api-key (benzinga.com)
#   - sec-user-agent (your email — required by SEC)
#   - github-pat / gh-stocks-repo-pat (github.com/settings/tokens)
#   - discord-webhook-insights (Discord → Server Settings → Integrations; main briefs/alerts channel)
#   - discord-webhook-gcp (Discord webhook for the dedicated GCP-errors channel used by failure-notifier)
#   - discord-bot-token / discord-public-key / discord-app-id (Discord Developer Portal)
#   - admin-token (generate fresh: openssl rand -base64 32)
# For each, store via:
echo -n "<value>" | gcloud secrets create <name> --data-file=- --replication-policy=automatic

# === Step 8: Build the image ===
./gcp/deploy.sh build

# === Step 9: Deploy everything ===
./gcp/deploy.sh all
# This runs: build_image + deploy_premarket + deploy_monitor + deploy_weekend +
# deploy_fetchers + setup_insight_tasks_queue + deploy_insight_pipeline +
# deploy_insight_discord_push + deploy_historical_signals_watchlist +
# deploy_auto_refresh_top_n + deploy_signal_quality_report + deploy_signal_quality_alarm +
# deploy_notifier + deploy_schedulers + backfill_watchlist

# === Step 10: Deploy services that aren't in `all` ===
# `gcp/deploy.sh all` deploys the JOBS and failure-notifier. It does not create
# the API service -- that is platform/deploy.sh's -- so a rebuild that
# stops at step 9 leaves the browser-facing API absent (Codex, PR #990).
./gcp/deploy.sh discord    # discord-interactions Cloud Run Service (slash commands)
                           # Then point Discord's Interactions Endpoint URL at the new
                           # service URL and run scripts/discord/register_commands.py

# The API service, the one the frontend calls. solyra-api-prod (IAP) was
# retired on 2026-10-10 (stocks#1366) and platform/deploy.sh refuses every
# other mode.
# platform/deploy.sh stops unless DB_USER and DB_NAME are set, and in firebase
# mode the web app's FIREBASE_API_KEY, FIREBASE_AUTH_DOMAIN and FIREBASE_APP_ID
# (public identifiers; the live ones are in the response of
# `curl https://api.stocks.insightscollective.org/api/config/firebase`).
# <!-- verify-docs-ok: the Firebase Auth sign-in domain (Firebase Hosting), not a Cloud Run domain mapping -->
FIREBASE_AUTH_DOMAIN=auth.stocks.insightscollective.org \
DB_USER=trading_user DB_NAME=trading \
FIREBASE_API_KEY=<apiKey> FIREBASE_APP_ID=<appId> \
STAGING_SERVICE=1 ./platform/deploy.sh   # solyra-api-staging  (public edge, Firebase)
# Then re-create the custom domain mapping, which is Cloud Run state and in no
# script:
gcloud beta run domain-mappings create --service=solyra-api-staging \
    --domain=api.stocks.insightscollective.org --region=us-east1

# === Step 11: Restore data (if Cloud SQL backup is recoverable) ===
# If you had a Cloud SQL export (sqldump) in another project / off-cloud:
gcloud sql import sql trading-db gs://<recovery-bucket>/trading-db.sql \
    --database=trading --user=postgres
# Otherwise: cold-start the data layer by triggering each fetcher manually:
for JOB in fetch-market-data fetch-fred-rates fetch-economic-events \
           fetch-earnings-calendar fetch-earnings-history fetch-sec-filings \
           fetch-insider-transactions fetch-top-movers fetch-news-sentiment; do
    gcloud run jobs execute $JOB --region=us-east1 --wait
done
# Note: AlphaVantage history goes back ~10 years for daily, ~2 years for intraday.
# Older data is unrecoverable from the API.

# === Step 12: Verify ===
gcloud run jobs execute premarket-brief --region=us-east1 --wait
# Confirm Discord delivery + dashboard at the service URL.
```

**Realistic timing:** Steps 1-10 ~2 hours of `gcloud` time. Step 7 (secret re-issuance) is the variable — could be 1 hour if your password manager has them all, could be a full day if you have to email AV support. Step 11 cold-start data backfill takes ~2-4 hours of API quota burn.

---

## 5. Monitoring gaps

Things that could fail silently today because nothing watches them. Ranked by silent-failure cost.

1. **🔴 Insight pipeline showing $0.00 Vertex AI / Gemini cost over 90 days.** Per [05-d-COST_ANALYSIS.md §4B](docs/product/infrastructure/05-d-COST_ANALYSIS.md), the active Gemini model (`gemini-3.1-flash-lite` as of 2026-05-11) has paid pricing per token (no zero-cost tier). $0 means either (a) no rounding above sub-cent, or (b) the pipeline isn't actually invoking Gemini. **No alarm watches "is insight-pipeline producing output."** A failure here is invisible from billing and from Discord (the brief still posts; only the insight digest goes silent).
   - **Fix:** add a `signal-quality-alarm`-style daily check that queries `SELECT COUNT(*) FROM insight_reports WHERE as_of >= CURRENT_DATE - INTERVAL '1 day'` and posts to Discord if 0.

2. **🔴 `ticker_calibration` written but never read.** Per [05-c-DATA_DEPENDENCIES.md §5](docs/product/infrastructure/05-c-DATA_DEPENDENCIES.md), `scripts/calibrate_thresholds.py` writes the table; `lib/strategies/config.py` documents reading it but still hardcodes thresholds. **Calibration could be silently broken for months** and nobody would notice because nothing reads the output.
   - **Fix:** either wire `lib/strategies/config.py` to query the table, or stop running the calibrate job.

3. **⚠️ Cloud SQL backup restore is never tested.** Backups run nightly; no evidence the restore path actually works. Cloud SQL has been known to silently produce backups that fail to restore due to extension version mismatches.
   - **Fix:** annual `gcloud sql backups restore` to a `-test` instance, then `DROP` it. ~30 min of operator time.

4. **⚠️ GCS bucket has no versioning.** A bad parquet write silently corrupts a good one, no recovery.
   - **Fix:** `gcloud storage buckets update gs://... --versioning` — pennies/month.

5. **⚠️ External secrets have no documented inventory or backup.** If Secret Manager is wiped, you don't know which secrets you needed to re-issue. The list in §3 above is the only inventory; it lives in this runbook.
   - **Fix:** export to 1Password (or any password manager that's not GCP) on rotation.

6. **⚠️ Cloud Scheduler re-fires HTTP triggers regardless of job exit status.** If `fetch-market-data` fails 5 days in a row, Cloud Scheduler doesn't know; it just keeps firing. The failure-notifier catches the per-execution ERROR but doesn't escalate consecutive failures.
   - **Fix:** the `signal-quality-alarm` pattern (compare yesterday vs. today, exit non-zero on regression) could be templated for any data-freshness check.

7. **⚠️ `fetch-earnings-options` Cloud Run Job confirmed missing** (per [05-c-DATA_DEPENDENCIES.md §5](docs/product/infrastructure/05-c-DATA_DEPENDENCIES.md) and the recently-merged drift PR). Nothing watches whether `earnings_options_snapshots` is fresh because the writer doesn't exist.
   - **Fix:** decide — rebuild the fetcher or drop the table.

8. **⚠️ Nothing watched whether this runbook was still true.** `docs/product/infrastructure/05-f-PIPELINE.md`
   documented the market-data ingest as "23:00 UTC" while the scheduler has run
   `0 23 * * 1-5` in `America/New_York` for months, and a timezone fix designed
   <!-- verify-docs-ok: quotes the WRONG historical claim; it is the example of the drift this section exists to describe -->
   off that sentence was wrong end-to-end. `docs/GCP_ARCHITECTURE.md` claimed 34
   Cloud Run Jobs against 76 live. Doc rot is a silent failure like any other.
   - **Fix (done 2026-09-06):** `scripts/verify_docs_against_live.py` compares
     every schedule, wall-clock, count and service-name claim in the operational
     docs against `gcloud`, and exits non-zero on a mismatch. It runs on a
     schedule in `.github/workflows/verify-docs-against-live.yml` (09:00 ET
     weekdays, WIF-authenticated) — a script nothing invokes is not a monitor,
     and until that workflow existed this section described one that only ran
     when somebody remembered (Codex, PR #990). Run it by hand with:

     ```bash
     python scripts/verify_docs_against_live.py            # reads live via gcloud
     python scripts/verify_docs_against_live.py --write-snapshot live.json
     python scripts/verify_docs_against_live.py --snapshot live.json   # offline
     ```

     Run it after any infrastructure change. A line the heuristics cannot judge
     (a historical record naming a deleted service, a count deliberately about
     the repo rather than the fleet) is exempted in place with
     `<!-- verify-docs-ok: reason -->`, so the reason sits next to the claim.

9. **⚠️ The `premarket_analysis_history` and `insight_reports_history` tables are write-only.** They exist for "compliance / replay" but no consumer reads them. If they accumulate forever (no retention policy), the small Postgres instance will eventually run out of disk.
   - **Fix:** add a quarterly cleanup job that deletes rows older than 90 days, OR move them to a partitioned table with auto-drop, OR if no replay use case ever materializes, drop the tables.

---

## Final operator checklist (laminate this)

When something breaks at 3 AM, the order is:
1. **Check failure-notifier GitHub issues** — they have the run URL and last 50 lines of error logs
2. **Identify the table that's stale** — `SELECT MAX(<date_col>) FROM <table>` for the table the broken brief / page reads
3. **Walk the blast radius** — [05-c-DATA_DEPENDENCIES.md §6](docs/product/infrastructure/05-c-DATA_DEPENDENCIES.md) tells you what else is affected
4. **Pause schedulers if a job is in failure loop** — `gcloud scheduler jobs pause <NAME>`
5. **Fix the root cause** — code regression / secret rotation / schema drift
6. **Manually run the job** — `gcloud run jobs execute <NAME> --wait` before resuming the cron
7. **Resume schedulers** — `gcloud scheduler jobs resume <NAME>`
8. **Open a postmortem** — `docs/incidents/<date>-<title>.md` with what broke, what you did, and what to monitor next time

## EW calendar binding retirement: release and close-out
The source change removes EW_USER/EW_PASS and ew-user/ew-pass reads from fetch-earnings-calendar. Secret resources ew-user and ew-pass are retained, unused by the changed source; they are not read, rotated or deleted. Historical earnings and shared NYSE calendar behavior remain intact. This source statement does not certify the deployed job.

Main and staging close-out are unfinished post-merge steps. After the reviewed source merge and coordinator release clearance, use only ./gcp/deploy.sh earnings-calendar. Do not run broad fetchers or schedulers deployment. Verify the deployed job through names-only environment inspection showing no EW_USER/EW_PASS; retain release identity and actual staging evidence without credential values. No historical refresh or data deletion is implied.

Independently verify actual squashed main source and SITE body in a fresh clone. Retire the sidecar only on a separate DOC branch through the existing trunk-only --stamp --verify route after real checks, or the BODY-first trunk-closeout-pending route followed by actual source/body/staging verification and a separate final stamp. No CODE retirement or fabricated staging proof. Set the implementation plan done only after merge on a docs branch.
