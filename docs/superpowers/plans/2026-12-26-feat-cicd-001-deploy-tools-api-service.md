---
feat_id: FEAT-CICD-001
spec: docs/superpowers/specs/2026-12-26-feat-cicd-001-deploy-tools-api-service.md
branch: fix/feat-cicd-001-deploy-tools-api-service
pr: null
status: ready
---

# The deploy command and the drift detector check the API service that exists: implementation plan

> For agentic workers: use superpowers:subagent-driven-development or superpowers:executing-plans.
> Every task cites a spec section and the done_when item it advances.

## Task 1: point the drift detector at solyra-api-staging
Spec: § Design, "`infra-drift-detector.md`". Advances done_when[0], done_when[1] and done_when[2].
- [ ] Run `git grep -n 'trading-pipeline' -- .claude/agents .claude/commands` on `origin/main` (expect output)
- [ ] Name `solyra-api-staging` in the service list and in Phase 2; name `platform/deploy.sh` in the description and in Phase 2
- [ ] Replace the Phase 2 script: expected names read from the `ENV_VARS=` and `SECRETS=` lines of `platform/deploy.sh` with leading whitespace dropped; size and scale flags compared; concurrency under its own label
- [ ] Run the block against the live service from the repo root (expect one `[OK]` for 20 names and one each for cpu, memory, timeout, max-instances, min-instances; no `[CRITICAL]`)
- [ ] Run it against scratch copies: a name deleted (still passes), a name added on the unindented line, a name added on the indented Firebase append, and `FIREBASE_APP_ID` removed from a copy of the live description (each of the last three prints a `[CRITICAL]` naming the variable)
- [ ] Commit: `fix(agents): read the drift detector's expected service config from platform/deploy.sh`

## Task 2: make the deploy command verify the API rollout
Spec: § Design, "`gcp-deploy.md`". Advances done_when[0] and done_when[3].
- [ ] Step 0 prompt names the jobs image and `solyra-api-staging`
- [ ] Step 6 says what `./gcp/deploy.sh build` rolls out and names the three ways the API service is deployed
- [ ] Step 7 opens with the check that ties the serving revision to the deployed commit; health, error-log and rollback lines name `solyra-api-staging`
- [ ] Run the Step 7 check against the live service twice: with the serving commit (expect yes) and with a different commit on main (expect no)
- [ ] Run the `trading-pipeline` grep again (expect no output)
- [ ] Commit: `fix(agents): verify the API rollout by commit in the deploy command`

## Task 3: close
Spec: § Done when. Closes done_when[4], done_when[5] and done_when[6].
- [ ] Update the 02-FEATURE-CATALOG record (Status, Last reviewed)
- [ ] Add this PR to 12-PR-ISSUE-TRACEABILITY
- [ ] Docs audit reports nothing new over origin/main (`python3 scripts/maintenance/docs_audit.py`)
- [ ] `python3 scripts/gate/spec_gate.py --pr origin/main`
