---
feat_id: FEAT-CICD-001
spec: docs/superpowers/specs/2026-12-24-feat-cicd-001-stale-instruction-refs-r2.md
branch: fix/feat-cicd-001-stale-instruction-refs
pr: 2261
status: ready
---

# Instruction files describe the repository as it is: implementation plan

> For agentic workers: use superpowers:subagent-driven-development or superpowers:executing-plans.
> Every task cites a spec section and the done_when item it advances.

## Task 1: correct the stale facts in CLAUDE.md
Spec: § Design, "`CLAUDE.md`". Advances done_when[4], done_when[5], done_when[6], done_when[7] and done_when[8].
- [ ] 3.10: name `tests/api/test_api_handler_dispatch.py` as the guard that exists
- [ ] "Project Overview", "Technology Stack", "Key Components": describe `lib/`, `platform/api/`, `gcp/`; say the Apps Script code is archived
- [ ] 3.7 "Enforcement": drop `platform/src/**` from the trigger list
- [ ] Backup section: all three layers live; remove the four "PR #389" caveats; leave the `raw/` prefix sentence untouched
- [ ] "Workflows Using This System" and "Live example to copy from": name only workflow files that exist (`ls .github/workflows/`)
- [ ] Commit: `fix(agents): correct stale facts in CLAUDE.md`

## Task 2: correct the subagent and command files
Spec: § Design, "`.claude/agents/` and `.claude/commands/`". Advances done_when[0], done_when[1], done_when[2], done_when[3] and done_when[8].
- [ ] Run the three acceptance greps on `origin/main` (expect output from each)
- [ ] Remove the `platform/dist` freshness check and the frontend type check from `pre-deploy-check.md`, and the frontend build and bundle steps from `gcp-deploy.md`
- [ ] Delete `js-code-tester.md`
- [ ] Point frontend references at the solyra repository; point the Greeks references at `lib/options_greeks.py`
- [ ] Remove or redirect every `cd platform && npx ...` and `npm install` command
- [ ] Replace `db-query.yml` with `./scripts/db_query_cr.sh` and the flat test paths with the area folders
- [ ] Replace `trading-pipeline` with `solyra-api-staging` in `debug-local.md` only; leave `infra-drift-detector.md` and the service lines of `gcp-deploy.md` untouched
- [ ] Run the three greps again (expect no output) and the `trading-pipeline` check; `ls` every newly named path
- [ ] Commit: `fix(agents): remove references to the frontend and workflows this repo no longer holds`

## Task 3: close
Spec: § Done when. Closes done_when[9] and done_when[10].
- [ ] Update the 02-FEATURE-CATALOG record (Status, Last reviewed)
- [ ] Add this PR to 12-PR-ISSUE-TRACEABILITY
- [ ] Docs audit reports nothing new over origin/main (`python3 scripts/maintenance/docs_audit.py`)
- [ ] `python3 scripts/gate/spec_gate.py --pr origin/main`
