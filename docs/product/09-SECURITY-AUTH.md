# Security, Authentication, Authorization, Tenancy

**Last reviewed:** 2026-09-04 · **Last scanned:** 2026-12-22 · **Owner:** TBD · **Trust status:** Production but needs remediation

> 2026-09-04 refresh: admin authorization is now role-based (the shared
> `X-Admin-Token` gate is gone), the open-path list split into exact vs
> prefix matching, `/api/me/profile` landed with fail-closed ownership, and
> deploys gained a CI identity with its own trust boundary. Citations
> re-verified against current line numbers.
>
> 2026-10-10 ([#1360](https://github.com/TeneikaAskew/stocks/pull/1360)):
> firebase mode now refuses a token whose email Firebase has not verified, and
> `/dev` is gated by `AUTH_MODE` ([#943](https://github.com/TeneikaAskew/stocks/issues/943) closed).

## Enforcement mechanism — VERIFIED — CODE

Authentication is **global ASGI middleware**, not a FastAPI dependency. There are no
`Depends(...)` authentication dependencies anywhere in `platform/api`. A maintainer
looking for auth decorators on routers will find none and may wrongly conclude a route
is ungated.

| Fact | Evidence |
|---|---|
| Registered as HTTP middleware on the app | `platform/api/main.py:70` — `app.middleware("http")(auth_middleware)` |
| Runs before any router | ASGI middleware ordering |
| Gate decided purely by URL path | `auth.py:139-144` — `_path_requires_auth(path)` |
| Non-`/api/` paths are never gated | `auth.py:140-141` — `if not path.startswith("/api/"): return False` |
| Open paths split EXACT vs PREFIX | `auth.py:48-49` — `_OPEN_API_EXACT = ("/api/me",)`; `_OPEN_API_PREFIXES = ("/api/health", "/api/config/firebase", "/api/waitlist")`. `/api/me` is exact-only so its sub-paths (`/api/me/preferences`, `/api/me/profile`) stay gated — the old prefix match opened `/api/me/anything` |
| Admin uses a direct call, not a dependency | `admin.py:51` `_require_admin(request)` invoked inside each handler; role check via `auth.is_admin_email` (see Authorization) |

```mermaid
flowchart TB
 REQ[HTTP request] --> MW["auth_middleware (main.py:51)"]
 MW --> M{"AUTH_MODE == 'firebase'?"}
 M -->|no: open OR iap| PASS[call_next — NO app-layer check]
 M -->|yes| P{"_path_requires_auth(path)?"}
 P -->|"non-/api/ path, exact /api/me, or one of the 3 open prefixes (health, config/firebase, waitlist) — /api/me/* SUB-paths are gated"| PASS
 P -->|gated| V["_verify_bearer_email"]
 V -->|"UnverifiedEmailError (email_verified not true)"| E403v[403 verify your email to continue]
 V -->|any other exception| E401[401 invalid or expired sign-in]
 V -->|none| E401b[401 sign in to continue]
 V -->|email| AL{"_is_allowed(email)"}
 AL -->|no| E403[403 account not allowed]
 AL -->|yes| ST[request.state.user_email] --> ROUTER[Router]
 ROUTER --> ADM{"admin route?"}
 ADM -->|yes| RA["_require_admin — is_admin_email: ADMIN_EMAIL fallback first (no DB), then user_roles lookup; lookup failure DENIES and logs"]
 ADM -->|no| OK[Handler]
```

## The three modes, and what each actually enforces

| Mode | App-layer enforcement | Identity source | Notes |
|---|---|---|---|
| `firebase` | **Yes** — bearer verified, `email_verified` required, allowlist applied | `_verify_bearer_email` | The only mode with application enforcement |
| `iap` | **None** — `call_next` unconditionally | `_iap_email` header, read lazily | Relies entirely on the perimeter |
| `open` | **None** — `call_next` unconditionally | none | Intended for local development |

`auth.py:134-140`:
```python
if AUTH_MODE != "firebase":
    # iap: edge already gated; identity read lazily via current_user_email.
    # open: local dev, no auth.
    return await call_next(request)
```

## Default disagreement — deployment vs. source (Evidence Rule 26)

| Layer | Default | Evidence |
|---|---|---|
| Application source | `open` | `auth.py:34` — `os.environ.get("AUTH_MODE", "open")` |
| Manual deploy (`platform/deploy.sh`) | `firebase` + **public ingress** | `platform/deploy.sh:74` refuses any run without `STAGING_SERVICE=1`; `platform/deploy.sh:105-106` set `PUBLIC=1`, `AUTH_MODE_VAL="firebase"` |
| Routine deploy (merge to `main`, `deploy-solyra-api-staging` trigger) | **inherits** the service's existing settings | `gcp/cloudbuild/deploy-solyra-api-staging-cloudbuild.yaml:225-229` runs `gcloud run deploy` with only `--update-env-vars=MOVEMENT_STATEMENT_ENABLED=true`, which keeps every other variable and the ingress setting. `AUTH_MODE=firebase` holds because the service already has it (read live 2026-10-11), set by the last manual deploy |

**These differ, and the difference changes the risk statement for
[#911](https://github.com/TeneikaAskew/stocks/issues/911).** The exposure is not "production runs
`open`" — the manual deploy path sets `firebase` and the routine one keeps what the service already has (the `iap` default deployed `solyra-api-prod`, retired on 2026-10-10, [stocks#1366](https://github.com/TeneikaAskew/stocks/pull/1366)). It is that **neither `open` nor `iap` performs any
application-layer check**, so:

1. Any deploy path that does not set `AUTH_MODE` (a manual `gcloud run deploy`, a new job or
   service, a container run outside `platform/deploy.sh`) silently degrades to `open`.
2. In `iap` mode, if the service becomes reachable around the perimeter — misconfigured ingress,
   a public revision, a direct `run.app` URL — a **missing IAP identity is not rejected by the
   application**. Remediation scoped only to `open` leaves this untested.

## Resolved exposure: `/dev` on public Firebase staging — FIXED 2026-10-10 in #1360

Found by Codex review on PR #931. The table below is the pre-fix state, kept for the record.

| Step | Evidence |
|---|---|
| Staging is public with Firebase auth | `platform/deploy.sh:93-98` — `PUBLIC=1`, `AUTH_MODE_VAL="firebase"`, no IAP |
| Middleware exempts `/dev` (not `/api/`) | `auth.py:140-141` |
| Handler allows when no IAP header present | `main.py:366-372` — `email = _iap_user_email(request)`; the 403 fires only `if email is not None and email != _DEV_ALLOWED_EMAIL`. With no IAP in staging, `email is None` → falls through. Re-verified 2026-09-04: unchanged |
| Page contents | service account, IAP OAuth audience, `K_REVISION`, service URL, strat-engine model state |

Net, before the fix: on a `STAGING_SERVICE=1` deployment, `/dev` was reachable **without
sign-in**. Neither gate applied: the middleware skips non-`/api/` paths and the handler's own
check was a no-op without an IAP header. The only earlier test, `platform/tests/dev.spec.ts`,
was deleted in the #957 frontend split and never exercised the staging (`PUBLIC=1`, no-IAP)
configuration; #1360 replaced it with `tests/api/test_dev_page_auth.py`, which does.

**Status:** fixed by [#1360](https://github.com/TeneikaAskew/stocks/pull/1360), closing [#943](https://github.com/TeneikaAskew/stocks/issues/943). `dev_info` asks `auth.dev_page_status` before reading any field:

| `AUTH_MODE` | `/dev` answers |
|---|---|
| `firebase` (public staging) | 404, with or without an IAP header; browser navigation carries no bearer token, so it is not served at all |
| `iap` (no deployed service since `solyra-api-prod` was retired on 2026-10-10) | 200 only when the IAP header names `DEV_ALLOWED_EMAIL`; a missing header is 403, not treated as local |
| `open` (local dev) | 200, or 403 if a header names another email |

Covered by `tests/api/test_dev_page_auth.py`.

## Unverified Firebase emails — FIXED 2026-10-10 in #1360

Staging allows open email/password sign-up and admin is granted by email, so
before #1360 anyone could sign up as another person's address, including
`ADMIN_EMAIL`, and be treated as its owner. The bearer-token verifier now
requires `email_verified is True` (absent or non-boolean is refused): gated
routes answer `403 verify your email to continue`, and `current_user_email`
resolves such a token to no identity, so `/api/me` reports `email: null` and
`is_admin: false`. Google sign-ins always carry `email_verified=true`.
Covered by `tests/api/test_platform_auth.py`.

## Authorization

| Boundary | Implementation | Gap |
|---|---|---|
| Admin — VERIFIED — CODE | Role-based, no shared secret. `admin.py:51 _require_admin` calls `auth.is_admin_email` (`auth.py:188-228`): `ADMIN_EMAIL` env fallback checked FIRST without touching the DB (so an outage or empty table cannot lock out the operator), then a `user_roles` lookup (`role='admin'`). A failed lookup DENIES and logs at ERROR — never grants on error, never a silent deny. The former `X-Admin-Token` gate is fully removed (grep: zero references in `platform/api`). Identity is per-user, revocable, attributable. In `open` mode `current_user_email` is None, so admin routes are closed rather than falling back to a secret. `is_admin_email` is shared with `/api/me`, so the `is_admin` flag the frontend renders cannot drift from the check gating the routes | `ADMIN_EMAIL` defaults to a hardcoded personal address (`auth.py:180`) — an unset env var silently grants that address admin on any deployment |
| Admin role management | `PUT /api/admin/users/{uid}/roles` (`admin.py:884`) writes `user_roles`; itself admin-gated | Bootstrap is the env fallback by design |
| Allowlist | `auth.py:128-136 _is_allowed` | Not a gap — **open registration is the intended model.** `AUTH_OPEN_SIGNUP` defaults to `"1"`, so any verified Firebase identity is admitted; `AUTH_ALLOWED_EMAILS` exists for a deployment that wants to close it and is consulted only then. Firebase still verifies the identity, and the rows below (admin gate, per-user scoping) are what bound what a registered user can do |
| Ownership / tenancy | per-user scoping for journal ([#626](https://github.com/TeneikaAskew/stocks/pull/626)) and watchlists ([#635](https://github.com/TeneikaAskew/stocks/pull/635)); preferences and profile scope every row by the SERVER-verified identity with a fail-closed guard (see below) | No repo-wide immutable-owner invariant; multi-user policy **not verified** |
| Deployment perimeter | Cloud Run IAM/ingress, service identities | `PUBLIC=1` paths bypass the IAM gate by design |

### Per-user rows: preferences and profile — VERIFIED — CODE

`/api/me/preferences` and `/api/me/profile` (the latter added in
[#982](https://github.com/TeneikaAskew/stocks/pull/982)) follow one pattern:

| Property | Evidence |
|---|---|
| Gated despite living under `/api/me` | `/api/me` is in `_OPEN_API_EXACT`, not the prefix list (`auth.py:48`) — sub-paths require a verified token in firebase mode |
| Row key is the server-resolved identity, never request-body input | `profile.py:105-117 _profile_owner` — `auth.current_user_email(request)`; mirrors `preferences._prefs_owner`. **Verification strength is mode-dependent**: in `firebase` mode the key comes from a cryptographically verified ID token; in `iap` mode it is read from the `X-Goog-Authenticated-User-Email` header with no application-layer verification (`auth.py:100-104`), so IAP tenancy depends entirely on the perimeter — under the perimeter-bypass scenario documented above, a direct caller could supply the owner value |
| Fail-closed if the middleware gate ever regresses | same function: absent identity in firebase mode raises 401 rather than serving the shared `"local"` row to an anonymous caller |
| Unknown fields rejected, not dropped | `ProfileUpdate` uses `extra="forbid"` → 422 (no fabricated "saved") |
| Non-finite floats rejected before the DB | `Field(allow_inf_nan=False)` on `account_size` / `risk_per_trade_pct` — a stored `inf` would 500 every later read |
| DB failure is a loud 503, never an empty result | `profile.py:142-156` |

### Frontend/backend open-list sync — DRIFT — VERIFIED — CODE

`auth.py:37-40` requires solyra's `src/lib/authedFetch.ts` open list to stay in
sync. The two have drifted **in shape**: the backend split `/api/me` into an
EXACT match (sub-paths gated), while solyra still prefix-matches its whole
list (`authedFetch.ts:45` includes `/api/me` in `OPEN_PREFIXES`;
`authedFetch.ts:91` — `path === p || path.startsWith(p)`). Consequence: the
frontend treats `/api/me/preferences` / `/api/me/profile` as "open", meaning a
401 there is read as "signed out" rather than tripping the blocked-session
state, and the request may go out anonymously when token acquisition fails
(guaranteed 401). The token still attaches whenever present, so signed-in
behaviour is correct — this is a degraded-path semantics drift, not an
exposure. Fix belongs in solyra: mirror the exact/prefix split.

## Secrets

| Item | Status | Issue |
|---|---|---|
| `DISCORD_BOT_TOKEN`, `DISCORD_PUBLIC_KEY` via `--set-env-vars` on a public service | CRITICAL | [#830](https://github.com/TeneikaAskew/stocks/issues/830) |
| `ADMIN_TOKEN`, `EW_USER`/`EW_PASS` via `--set-env-vars` — still OPEN. The API's token GATE is gone, but `gcp/deploy.sh` still reads the `admin-token` secret and injects it in plaintext into the insight-pipeline job env (`gcp/deploy.sh:75-92`); the exposure persists (and its consumer may now be vestigial, since the API no longer accepts the token) | HIGH | [#850](https://github.com/TeneikaAskew/stocks/issues/850) |
| Secret pasted into ad-hoc SQL is logged at INFO | MEDIUM | [#836](https://github.com/TeneikaAskew/stocks/issues/836) |
| Pervasive `SELECT *` (data minimization) | MEDIUM | [#837](https://github.com/TeneikaAskew/stocks/issues/837) |
| Token in `run:` argv in a retired workflow | LOW | [#839](https://github.com/TeneikaAskew/stocks/issues/839) |
| Non-constant-time admin token comparison | Resolved — token gate removed entirely; role check replaced it | [#838](https://github.com/TeneikaAskew/stocks/issues/838) |
| API keys moved to `--set-secrets` | Done | [#318](https://github.com/TeneikaAskew/stocks/pull/318) |

Environment variables in scope: `AUTH_MODE`, `AUTH_OPEN_SIGNUP`, `AUTH_ALLOWED_EMAILS`,
`ADMIN_EMAIL`, `DEV_ALLOWED_EMAIL`, `IAP_OAUTH_CLIENT_ID`, `FIREBASE_API_KEY`.
All verified present in code. (`ADMIN_TOKEN` is no longer read by the API —
the token gate is gone — but is still injected into the insight-pipeline job
by `gcp/deploy.sh`; see the #850 row above.)
`FIREBASE_API_KEY`, `FIREBASE_AUTH_DOMAIN`, and `FIREBASE_APP_ID` are public
web-SDK identifiers — access is enforced server-side by token verification,
not by hiding them; a firebase-mode deploy fails fast when any of the three
is unset (`platform/deploy.sh:161-168`).

## CI deploy identity — added 2026-09-04 — VERIFIED — CODE

There are TWO CI deploy identities with different boundaries; conflating
them mis-scopes a review:

1. **GitHub Actions → `solyra-api-staging` only.**
   `.github/workflows/deploy-staging.yml`
   ([#983](https://github.com/TeneikaAskew/stocks/pull/983) /
   [#985](https://github.com/TeneikaAskew/stocks/pull/985)) hardcodes the
   staging service and runs `STAGING_SERVICE=1 ./platform/deploy.sh` as the
   WIF SA. The WIF trust boundary below applies to THIS path only.
2. **Cloud Build triggers, as `trading-runner@`.** Boundary is the trigger
   config plus `trading-runner@` IAM, NOT WIF. Rebuilt 2026-09-05; live config
   read back with `gcloud builds triggers list`:

   | Trigger | Fires | Deploys |
   |---|---|---|
   | `deploy-solyra-api-staging` | push to main touching `platform/`, `lib/`, `requirements.txt`, `gcp/database.py` | `solyra-api-staging` |
   | `deploy-solyra-api-prod` | **manual only**; deleted, retired on 2026-10-10 | `solyra-api-prod` |

   The manual `deploy-solyra-api-prod` trigger, which promoted the staging digest onto
   `solyra-api-prod`, was deleted with that service when it was retired on
   2026-10-10 ([stocks#1366](https://github.com/TeneikaAskew/stocks/pull/1366),
   [evidence](https://github.com/TeneikaAskew/stocks/pull/1366#issuecomment-6104207089)).
   The `deploy-solyra-api-staging` trigger above deploys `solyra-api-staging`, the
   one API service and the one the site calls, on every push to main it fires on.

   **Merging to main could not reach `solyra-api-prod`.** That gate was believed
   to exist before and did not. The previous design was a tag-based blue/green
   on one service: deploy a `staging`-tagged revision at 0% traffic, then a
   manual promote shifts traffic. `--no-traffic` was dropped from the trigger
   on 2026-08-25 to mirror `platform/deploy.sh`'s prod invocation, and a
   `staging` tag carries no traffic guarantee of its own, so the tagged
   revision was serving 100% of production and the promote trigger was a
   no-op. Read live on 2026-09-04, while it still existed: revision <!-- verify-docs-ok: historical record of a service deleted 2026-09-06; the deletion is stated below -->
   `trading-platform-00167-qiz`, `tag: staging`, `percent: 100`. The
   discrepancy this section previously flagged as unverified is therefore
   resolved, and the answer was the unfavourable one. Both `trading-platform`
   and `trading-platform-staging` were deleted on 2026-09-06 once the Lovable
   frontend had republished against `solyra-api-staging`; `gcloud run services
   list` then returned only `solyra-api-prod`, `solyra-api-staging`,
   `discord-interactions` and `failure-notifier` (verified 2026-09-06); since
   `solyra-api-prod` was retired on 2026-10-10 it returns `discord-interactions`,
   `failure-notifier` and `solyra-api-staging` (read 2026-10-11).

   Two services replaced the tag: the environment a deploy landed in was the
   service name, not a traffic percentage, and the prod trigger promoted the
   image digest serving staging (read from `status.imageDigest`) rather than
   rebuilding from main, until `solyra-api-prod` was retired on 2026-10-10.
   Deploys set the image only; env, secrets, Cloud SQL and memory live on the
   service, because `--set-env-vars` replaces the whole set on every deploy.

Operator-run `platform/deploy.sh` under a personal gcloud identity remains a
third, manual path, for `solyra-api-staging` only: since #1366 the script refuses
any run without `STAGING_SERVICE=1`.

Staging deploys moved from an operator's personal gcloud login to the
workflow running as the WIF service account `arch-refresh-bot@…`. That SA is
no longer read-only. Each role below was proven necessary by an observed
failed run on 2026-09-04; where a claim is about the LIVE project rather than
the workflow's requirement, it says so and carries the date it was checked.

| Role | On | Why |
|---|---|---|
| `cloudbuild.builds.editor` | project | `gcloud builds submit` |
| `serviceusage.serviceUsageConsumer` | project | also required by `builds submit`; its absence reports as a *bucket* error |
| object write + `storage.buckets.get` | the Cloud Build bucket | `objectAdmin` ALONE silently fails (verified with `gcloud iam roles describe`: it has no `storage.buckets.get`). Least privilege is `objectAdmin` + `legacyBucketReader`; the live project instead grants the broader `storage.admin` (checked 2026-09-04), which is the variant actually exercised end-to-end |
| `run.admin` | project | deploy the service (staging is `--allow-unauthenticated`, which asserts IAM) and execute the refresh job |
| `iam.serviceAccountUser` | **two** SAs | `trading-platform-svc@…` (the deploy sets the revision's runtime identity) AND `28960574877-compute@developer…`, the default Cloud Build SA — Cloud Build executes the image build as that account, so submitting a build means acting as it |
| `artifactregistry.reader` | the `gcr.io` repo (location `us`) | `gcloud run deploy` resolves the freshly built image and needs `artifactregistry.repositories.downloadArtifacts`; `gcr.io` is Artifact Registry-backed, so Cloud Build write access does not imply deploy-time read. Fails AFTER a successful image build (run #13) |
| `secretmanager.viewer` | project | `platform/deploy.sh`'s `trading-db-pass` existence check |
| `cloudsql.client` | project | the optional schema step's connector from the runner |

That inventory is a least-privilege hazard worth naming. `run.admin` plus
`actAs` on the compute SA is broad for a staging deployer, and in **this
project** `28960574877-compute@developer` is bound to `roles/editor` (verified
2026-09-04 against the live project IAM policy — not assumed from the GCP
default, since that automatic grant is conditional on the
`iam.automaticIamGrantsForDefaultServiceAccounts` org policy and must be
checked per project). Chained, the staging deploy identity can therefore act
as an Editor on the project. A tighter shape would be a dedicated build
service account (`gcloud builds submit --service-account`) scoped to this
build alone. The trust model:

| Control | Mechanism | Evidence |
|---|---|---|
| Who can obtain the deploy identity | WIF provider **attribute condition** — the intended boundary. Must clamp both `assertion.repository` and `assertion.ref=='refs/heads/main'`, because `workflow_dispatch` executes the workflow file from the caller-selected ref: a write-capable actor could otherwise dispatch a branch whose copy removes any in-file check. **Live provider state VERIFIED 2026-09-05 — the clamp IS applied**: the operator ran the `update-oidc` roll-forward and the condition in GCP now reads `assertion.repository=='TeneikaAskew/stocks' && assertion.ref=='refs/heads/main'`, re-read directly from the provider. The boundary in force is main-only, so this is an active control rather than the rollout prerequisite it was on 2026-09-04. The in-file guard remains a UX rail, not the enforcement: it lives in the branch being dispatched | `SETUP.md` §4a (condition + `update-oidc` roll-forward command) |
| Wrong-ref dispatch UX | In-file guard fails the run loudly on any ref but `main` — an accident rail, explicitly NOT the boundary | `deploy-staging.yml` "Refuse non-main refs" step |
| Credential file never leaves the runner | `gha-creds-*.json` (written by google-github-actions/auth) is excluded from Cloud Build source uploads | `.gcloudignore` / `.dockerignore` Security blocks |
| No new secret material for deploys | Firebase web config + access policy are read off the LIVE service and re-supplied; `DB_PASS` stays in Secret Manager (`describe` exposes only the ref). DB creds for the CI schema path are the pre-existing GitHub Actions secrets | `deploy-staging.yml` "Read live service config" step |
| Schema changes from CI | `apply_schema=true` is opt-in; destructive mat-view DDL runs as one transaction (`ATOMIC` markers) with an always-on repopulation step, so an interrupted apply cannot leave shared views absent | `gcp/apply_schema.py`, `gcp/schema.sql` earnings section |

### As-built IAM state — verified live 2026-09-04

The rows above are what the workflow REQUIRES. This is what the project
actually GRANTS, read from live IAM on 2026-09-04. Re-verify before relying
on it; a grant can be revoked without any repo change.

**Deploy identity `arch-refresh-bot@…`** — project-level:
`cloudbuild.builds.editor`, `serviceusage.serviceUsageConsumer`,
`cloudsql.client`, `run.admin`, `secretmanager.viewer`, plus its original
doc-refresh set (`cloudasset.viewer`, `iam.securityReviewer`,
`bigquery.dataViewer`, `bigquery.jobUser`, `aiplatform.user`) — that set is
NOT purely read-only, despite the workflow header's framing: `bigquery.jobUser`
runs billable query jobs and `aiplatform.user` invokes Vertex AI Gemini, so it
already carried the ability to incur spend before any deploy role was added. Resource-level:
`storage.admin` **and** `storage.objectAdmin` on the Cloud Build bucket (the
objectAdmin binding predates the fix and is now redundant — safe to remove),
`iam.serviceAccountUser` on both `trading-platform-svc@…` and
`28960574877-compute@developer…`, and `artifactregistry.reader` on the `gcr.io`
repo (location `us`), which is what lets `gcloud run deploy` pull the image
Cloud Build just pushed. Its absence fails a deploy only after the ~4-minute
image build (run #13); with it, run #14 completed end to end and revision
`trading-platform-staging-00046-x8m` went live with `/api/health` 200 (that revision predates the rename; the service is now `solyra-api-staging`).

**Update 2026-09-07 — verified live at 04:28Z and again at 04:35Z.** Three
things changed on the same identity since the paragraph above was written:

1. **Six project-level viewer roles** were granted by the operator for the
   rebuilt `refresh-architecture-docs.yml` (its retirement decided on
   2026-11-10), whose first step read the
   live inventory (jobs, executions, services, schedulers, Cloud Build
   triggers, domain mappings, Cloud SQL, Pub/Sub, sinks, Cloud Tasks,
   service accounts, image tags) instead of letting the model guess:
   `cloudscheduler.viewer`, `cloudsql.viewer`, `pubsub.viewer`,
   `logging.viewer`, `cloudtasks.viewer`, `artifactregistry.reader`, plus
   `storage.objectViewer` on `gs://…-trading-data` for the sql-dumps
   listing. Read-only, but they widen what a compromised deploy identity can
   enumerate. The full project set is now sixteen roles (listed in
   `docs/product/infrastructure/05-a-ARCHITECTURE.md` §1).
2. **Repository-level `artifactregistry.writer` on both image repos**
   (`trading` in `us-east1` and `gcr.io` in `us`), granted 2026-09-07 with
   #1007 so `deploy-staging.yml` can run `gcp/deploy.sh pin-images` and tag
   the digests it deploys; `artifactregistry.reader` on `gcr.io` remains.
   Writer lets the deploy identity move tags, which is what the cleanup
   policy keys on, so a bad pin can now expose a serving digest to cleanup.
3. **The legacy `gcr.io/trading-platform` and `trading-platform-staging`
   packages were deleted** (`gcp/deploy.sh retire-legacy-images`, #1007)
   after prod was promoted to `gcr.io/…/solyra-api`; `gcloud container
   images list` returns only `solyra-api`.

**Update 2026-11-10.** On 2026-11-10 the owner decided to retire the doc
refresh; of the roles in this section, the five original doc-refresh roles
(`cloudasset.viewer`, `iam.securityReviewer`, `bigquery.dataViewer`,
`bigquery.jobUser`, `aiplatform.user`) then serve no remaining workflow (read
from the workflow sources, not checked live), `cloudscheduler.viewer` and
`cloudtasks.viewer` stay needed by `scripts/verify_docs_against_live.py`, and
any revocation is the owner's step.

Cleanup-policy state as read live the same day: both repos carry
`keep-tagged`, `keep-10-most-recent` and a delete-untagged-older-than-14d
rule. The `keep-in-use-and-latest` rule with `tagPrefixes` that #1007 wrote
into `registry-cleanup` has **not** been applied live; PR #1009 adds the
`tagState: TAGGED` that Artifact Registry requires next to `tagPrefixes`, so
the next `./gcp/deploy.sh registry-cleanup` can install it.

Unrelated to IAM but part of the same reconciliation: the PAUSED
`signal-quality-report-hourly` scheduler #1005 retired was deleted live on
2026-09-07, so Cloud Scheduler now matches `gcp/deploy.sh` exactly (65
entries, none paused).

**Runtime SA `trading-platform-svc@…`** — project-level, exactly three roles as
read live: `cloudsql.client`, `aiplatform.user`, and `firebaseauth.admin`. The
last one is new: the `SETUP_IAM=1` grants have landed (the Admin → Users tab
manages Firebase accounts via the Admin SDK; ADC alone does not authorize the
Identity Toolkit user-management APIs), together with `roles/run.invoker` on the
allowlisted fetcher jobs — **all seven** enumerated in `platform/deploy.sh`
were checked individually (`fetch-market-data`, `fetch-av-options-backfill`,
`fetch-fred-rates`, `fetch-economic-events`, `fetch-earnings-calendar`,
`strat-engine`, `historical-signals-watchlist`), not sampled: that script
tolerates a partially applied state (it warns per job and exits `IAM setup
INCOMPLETE`), so a sample would not license the claim (Codex, PR #989). Those
admin features were 503-by-design before this and should function once a
revision carrying the current code is serving.

Its **secret access is secret-scoped, not project-level**:
`roles/secretmanager.secretAccessor` bound on `trading-db-pass` and
`av-api-key` individually, which is what lets the `--set-secrets` mounts in
`platform/deploy.sh` resolve at container start. It holds no project-wide
<!-- verify-docs-ok: "those two secrets" is this service account's REACH, not the fleet count -- the whole point of the sentence is that it is a subset -->
Secret Manager role, so its reach is those two secrets rather than every secret
in the project — worth stating positively, since a reader auditing blast radius
from the project-level list alone would see no secret capability at all and
conclude the wrong thing in both directions. The `trading-db-pass` binding also
names the default compute SA `28960574877-compute@developer…` (Codex, PR #989).

### Environment split and public surface — 2026-09-05 — VERIFIED — LIVE

<!-- verify-docs-ok: "two" counts the API services this section is about, not
     the live fleet, which is four -- discord-interactions and
     failure-notifier are neither browser-facing nor part of the auth split. -->
Two **API** Cloud Run services, read live 2026-09-05:

| Service | Edge | App auth | Reached by |
|---|---|---|---|
| `solyra-api-prod`, retired on 2026-10-10 ([stocks#1366](https://github.com/TeneikaAskew/stocks/pull/1366)) | `iap-enabled: true` | `AUTH_MODE=iap` | Google SSO through IAP |
| `solyra-api-staging` | `allUsers` → `roles/run.invoker` | `AUTH_MODE=firebase` | anyone; app verifies a Firebase ID token per request |

`allUsers` on staging is deliberate and matches what the service it replaced
carried: IAP on Cloud Run is service-level and cannot be dropped per-revision,
so staging is public at the edge and re-protected in the app. Only
`/api/health` and its sub-paths, `/api/me`, `/api/config/firebase` and
`/api/waitlist` answer without a token.

**`api.stocks.insightscollective.org` maps to `solyra-api-staging`** (remapped
2026-09-05 from the IAP-gated prod service). That is the product's public
entry point by design: a memorable hostname, Firebase sign-in, and **open
registration** — `AUTH_OPEN_SIGNUP=1` is the intended onboarding model, not a
condition awaiting remediation.

Stating the boundary plainly, because "public signup" and "unprotected" are
different things and the difference is where the real controls live:

- anyone can create an account with a verified Firebase identity (the email
  itself must be verified since #1360);
- a registered user reaches the production database and bucket
  (`CLOUD_SQL_CONNECTION_NAME=…:trading-db`, `DB_NAME=trading`,
  `GCS_BUCKET=…-trading-data`);
- what they can **do** there is bounded by authorization rather than by
  registration: admin routes require `is_admin_email` and deny on a failed
  lookup, and journal / watchlist / preferences / profile rows are scoped to
  the server-verified identity with fail-closed guards (sections above).

So the load-bearing controls are per-user row scoping and the admin gate. Those
are the ones to keep verified; the signup gate is deliberately open.

`AUTH_ALLOWED_EMAILS` stays wired as a secret ref for a deployment that wants
to close registration. It is unset here on purpose.

### Still open — do not read the above as "fully hardened"

| Item | State |
|---|---|
| No environment isolation | "Staging" and "prod" differed in auth mode and one feature flag over a shared data layer until `solyra-api-prod` was retired on 2026-10-10 ([stocks#1366](https://github.com/TeneikaAskew/stocks/pull/1366)); `solyra-api-staging`, the one API service, serves the site from the production database. The rename made the environments legible, it did not separate them. A dedicated staging database is the actual fix and is planned, not done |
| Least-privilege shape | The deploy identity retains `run.admin` + `actAs` on a compute SA that holds `roles/editor`. Unchanged from the assessment above |

## Requirements

- **REQ-AUTH-001:** A non-local deployment SHALL reject unauthenticated `/api/*` requests
  unless an approved perimeter authenticator has established identity. A deploy SHALL fail
  when `AUTH_MODE` resolves to `open` outside local development.
- **REQ-AUTH-002 (new):** `iap` mode SHALL verify the IAP identity header at the application
  layer rather than assuming the perimeter, so a service reachable around IAP fails closed.
- **REQ-AUTH-003 (new):** Non-`/api/` operational endpoints that expose infrastructure detail
  (`/dev`) SHALL be gated by the same mechanism as `/api/*`, or SHALL NOT be deployed on a
  public service.
- **REQ-AUTHZ-001:** Admin operations SHALL require a server-enforced role; email presentation
  alone SHALL NOT grant privilege. (The constant-time-token clause is obsolete: the shared
  admin token was removed; `is_admin_email` satisfies the role requirement, with the
  `ADMIN_EMAIL` env fallback as the documented bootstrap.)
- **REQ-AUTHZ-002 (new):** The frontend's open-path list SHALL mirror the backend's
  exact/prefix split (`_OPEN_API_EXACT` vs `_OPEN_API_PREFIXES`), so degraded-path
  handling (blocked-session detection, anonymous sends) agrees with what the server
  actually gates.
- **REQ-DEPLOY-001 (new):** The CI deploy identity SHALL be obtainable only by workflow
  runs from the default branch, enforced at the WIF provider attribute condition — never
  solely by a check inside the (branch-controlled) workflow file.
- **REQ-TENANCY-001:** User-owned rows SHALL carry an immutable owner identifier enforced on
  every access path.
- **REQ-SECRET-001:** Secrets SHALL be passed via `--set-secrets`, never `--set-env-vars`.

## Traceability

| Aspect | Reference |
|---|---|
| Origin PR | [#623](https://github.com/TeneikaAskew/stocks/pull/623) Firebase auth end-to-end (backend + frontend + fail-closed deploy) |
| Evolution | [#674](https://github.com/TeneikaAskew/stocks/pull/674) clock-skew tolerance · [#677](https://github.com/TeneikaAskew/stocks/pull/677) test coverage guarding #674 · [#626](https://github.com/TeneikaAskew/stocks/pull/626) journal per-user scoping · [#635](https://github.com/TeneikaAskew/stocks/pull/635) watchlist scoping · [#982](https://github.com/TeneikaAskew/stocks/pull/982) `/api/me/profile` with fail-closed ownership · [#983](https://github.com/TeneikaAskew/stocks/pull/983)/[#985](https://github.com/TeneikaAskew/stocks/pull/985) CI deploy identity, WIF ref clamp, `gha-creds` exclusion · [#1360](https://github.com/TeneikaAskew/stocks/pull/1360) verified-email requirement and `/dev` gating (closed [#943](https://github.com/TeneikaAskew/stocks/issues/943)) |
| Secret hardening | [#318](https://github.com/TeneikaAskew/stocks/pull/318) · [#424](https://github.com/TeneikaAskew/stocks/pull/424) split Discord webhooks · [#385](https://github.com/TeneikaAskew/stocks/pull/385) IaC drift + secret hardening |
| Open issues | [#911](https://github.com/TeneikaAskew/stocks/issues/911) · [#830](https://github.com/TeneikaAskew/stocks/issues/830) · [#850](https://github.com/TeneikaAskew/stocks/issues/850) · [#836](https://github.com/TeneikaAskew/stocks/issues/836) · [#837](https://github.com/TeneikaAskew/stocks/issues/837) · [#839](https://github.com/TeneikaAskew/stocks/issues/839) |
| Code | `platform/api/auth.py`, `platform/api/main.py:70,245,366-372`, `platform/api/routers/admin.py:51`, `platform/api/routers/profile.py`, `platform/deploy.sh:25-64,91-98`, `.github/workflows/deploy-staging.yml`, solyra `src/lib/authedFetch.ts:45,91` |
| Tests | solyra `tests/shared/auth-gate.spec.ts`, `tests/admin/admin-auth.spec.ts` (moved in #957); `dev.spec.ts` deleted in #957; stocks `tests/api/test_platform_auth.py` and `tests/api/test_dev_page_auth.py` ([#1360](https://github.com/TeneikaAskew/stocks/pull/1360)) |
