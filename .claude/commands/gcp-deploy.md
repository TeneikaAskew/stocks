---
description: Full GCP deployment pipeline — pre-deploy gate, tests, commit, Cloud Build, post-deploy verification
argument-hint: "[--force]"
allowed-tools: Bash, Read, Edit, Write, Grep, Glob, Agent
---

# GCP Deploy Command

This command runs the full GCP deployment pipeline:
0. **Pre-deploy gate** — invoke the `pre-deploy-check` agent and refuse to proceed on any CRITICAL blocker
1. Run the test suite and capture results
2. Stage and commit all GCP-related changes with a proper commit message
3. Update the implementation status tracker and guide
4. Submit the Docker image to Cloud Build
5. **Post-deploy verification** — when the API service was deployed, confirm the serving revision was built from the deployed commit, surface any errors from the first 2 minutes of runtime, and print the rollback command on failure

## Steps to Execute

### Step 0 — Pre-Deploy Gate

Invoke the `pre-deploy-check` agent via the Agent tool:

```
Agent(subagent_type="pre-deploy-check", prompt="Run pre-deploy-check against the current repo state. Deploy targets: the Cloud Run Jobs image that ./gcp/deploy.sh build builds, and the API service solyra-api-staging on Cloud Run us-east1, which is deployed separately (Step 6).")
```

Parse the agent output for the final `PRE_DEPLOY_EXIT=<N>` line:

- **Exit 0 (clean)** — proceed to Step 1.
- **Exit 1 (warnings)** — print the warnings, ask the user for explicit confirmation ("warnings found — continue? [y/N]"), proceed only on `y`.
- **Exit 2 (blockers)** — STOP. Print the blocker list. Do NOT proceed unless the user explicitly passes `--force` to `/gcp-deploy` (in which case log `[pre-deploy-check overridden: <reason>]` into the commit body).

### Step 1 — Run Tests

Run the full test suite and capture the output:

```bash
make test 2>&1 | tee /tmp/test_output.txt; echo "EXIT:$?"
```

Always proceed to commit regardless of test outcome. However:

**If all tests pass**: note it in the summary and continue normally.

**If any tests fail**:
- Extract the list of failed test names and the files they live in from the output
- Identify the root cause of each failure (read the relevant source files as needed)
- Produce a numbered **Fix Plan** section in the summary listing:
  - The failing test(s) with file path and line number
  - The specific error message
  - A concrete action to resolve it (e.g., "update column name in lib/indicators.py:42")
- Continue with the commit — include `[test failures]` at the end of the commit message body so failures are visible in git log

### Step 2 — Inspect Changes

Check what has changed since the last commit:

```bash
git status
git diff --stat
```

Identify which files are GCP-related (anything in `gcp/`, `docs/product/infrastructure/05-*.md`, `lib/data_loader.py` GCP changes, `requirements.txt` GCP additions, `gcp/Dockerfile`, `.claude/commands/gcp-deploy.md`).

### Step 3 — Update Status Tracker

Read `docs/product/infrastructure/05-j-GCP_IMPLEMENTATION_STATUS.md` and update it to reflect the current state:
- Mark any newly completed items as `[x]`
- Update the "Last Updated" date at the top to today's date
- Update the Test Results table with the latest test run results (pass count, fail count, date)
- If there were test failures, add a "Known Failures" subsection under Test Results listing each failing test and its Fix Plan item

### Step 4 — Update Guide Last-Updated Date

Update the "Last Updated" line in `docs/product/infrastructure/05-i-GCP_IMPLEMENTATION_GUIDE.md` to today's date.

### Step 5 — Stage and Commit

Stage GCP-related files and create a commit. Use conventional commit format. Do NOT include Claude branding or robot emoji.

Example commit message format:
```
feat(gcp): <short description of what changed>

<optional body explaining why if needed>
```

Stage files selectively — do not use `git add -A`. Only add files that are actually part of the GCP implementation work.

### Step 5.5 — Pre-Deploy Validation

Before submitting the build, run these checks:

1. **Data validation** (if any fetcher or data_loader files changed):
   ```bash
   set -a && source .env && set +a && python scripts/validate_market_data.py 2>&1
   ```
   If critical data is missing or stale, warn before proceeding. Do NOT block the deploy for stale data caused by market closures.

### Step 6 — Submit Build to Cloud Build

After a successful commit and pre-deploy validation, run the deploy build command:

```bash
./gcp/deploy.sh build
```

This submits the Docker image to Cloud Build using the project `adept-mountain-474619-d4`. Report the build URL and status when complete.

`./gcp/deploy.sh build` builds and pushes the image the Cloud Run Jobs run. It does not roll out the API service. The API service `solyra-api-staging` is deployed one of three ways: the `deploy-solyra-api-staging` Cloud Build trigger, which fires on a push to main that matches its file filter (`gcp/cloudbuild/deploy-solyra-api-staging-cloudbuild.yaml`); the `deploy-staging.yml` workflow, dispatched by hand on main; or an operator running `STAGING_SERVICE=1 ./platform/deploy.sh`. This command starts none of them.

If the build fails, report the Cloud Build log URL and the error output. Do NOT force-push or attempt destructive git operations.

### Step 7 — Post-Deploy Verification of the API service

Run this step only when the API service was deployed (one of the three ways in Step 6), and only once that deploy has finished: while a rollout is in flight the previous revision is still serving. The step proves that the revision now serving `solyra-api-staging` was built from the deployed commit. A healthy service that this deploy never touched does not count as verified. When the API service was not deployed, skip this step and say in the summary that this run neither deployed nor verified the API service.

1. **Confirm the serving revision is the deployed commit**. Set `DEPLOYED` to the SHA of the main commit the API deploy ran on (the commit whose push fired the trigger, or the one the workflow was dispatched on). Give the SHA, not a branch name: a local branch can be behind what was pushed, and the check refuses a name.
   ```bash
   P=adept-mountain-474619-d4
   REV=$(gcloud run services describe solyra-api-staging \
     --region=us-east1 --project=$P --format=json \
     | python3 gcp/cloudbuild/serving_revision.py)
   IMG=$(gcloud run revisions describe "$REV" \
     --region=us-east1 --project=$P \
     --format='value(spec.containers[0].image)')
   TAGS=$(gcloud container images list-tags "${IMG%@*}" \
     --filter="digest=${IMG##*@}" --format='value(tags)')
   FULL=$(git rev-parse --verify --quiet "${DEPLOYED:-}^{commit}")
   case "$FULL" in "${DEPLOYED:-x}"*) ;; *) FULL= ;; esac   # a SHA or its prefix, never a ref name
   MATCH=no
   for t in $(echo "$TAGS" | tr ',;' '  '); do
     [ -n "$FULL" ] && [ ${#t} -ge 7 ] && case "$FULL" in "$t"*) MATCH=yes ;; esac
   done
   echo "serving $REV, image tags: $TAGS"
   echo "serving revision built from ${FULL:-(DEPLOYED is not a commit SHA)}: $MATCH"
   ```
   Both deploy paths tag the image with the commit's short SHA and deploy by digest, so `yes` means the serving revision runs the image built and tagged for that commit. The trigger and the workflow build a clean checkout of it; `platform/deploy.sh` run by hand builds the working directory, so there the tag vouches for the commit only if the tree was clean. On `no`, report the tags the serving image carries and do NOT call the API deployed or verified. `serving_revision.py` exits non-zero when no revision, or more than one, is receiving traffic; treat that as a failure too.

2. **Health check** — hit `/api/health`, which needs no Firebase token:
   ```bash
   SERVICE_URL=$(gcloud run services describe solyra-api-staging \
     --region=us-east1 --project=adept-mountain-474619-d4 \
     --format='value(status.url)')
   curl -sS -o /tmp/health.json -w "HTTP:%{http_code}\n" "$SERVICE_URL/api/health"
   cat /tmp/health.json
   ```
   Expect HTTP 200. If non-200, do NOT mark the deploy successful.

3. **Check for runtime errors in the first 2 minutes**:
   ```bash
   gcloud logging read 'resource.type=cloud_run_revision AND resource.labels.service_name=solyra-api-staging AND severity>=ERROR' \
     --limit=20 --freshness=2m \
     --project=adept-mountain-474619-d4 \
     --format='value(textPayload,jsonPayload.message)'
   ```
   If any ERROR-severity logs appear, surface them loudly in the summary and consider rollback.

4. **On any failure in steps 1-3**, print the rollback command below AND do NOT mark the deploy as successful. Leave it to the user to decide whether to roll back.

### Rollback Guidance

If the new deployment causes issues:
1. List recent revisions: `gcloud run revisions list --service=solyra-api-staging --project=adept-mountain-474619-d4 --region=us-east1`
2. Route traffic to previous revision: `gcloud run services update-traffic solyra-api-staging --to-revisions=<previous-revision>=100 --project=adept-mountain-474619-d4 --region=us-east1`
3. Investigate logs: `gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=solyra-api-staging" --limit=50 --project=adept-mountain-474619-d4`

## Summary Report

After completing all steps, provide a brief summary:
- Test results (N passed, N failed)
- Files committed and commit SHA
- Build status (success/failure + URL)
- API service: the commit Step 7 confirmed is serving `solyra-api-staging`, or that this run neither deployed nor verified it
- Any items updated in the status tracker

If there were test failures, include a **Fix Plan** section:

```
## Fix Plan

1. [test_name] in tests/test_foo.py:42
   Error: <exact error message>
   Fix: <specific change needed, with file:line reference>

2. [test_name] in tests/test_bar.py:17
   Error: <exact error message>
   Fix: <specific change needed, with file:line reference>
```
