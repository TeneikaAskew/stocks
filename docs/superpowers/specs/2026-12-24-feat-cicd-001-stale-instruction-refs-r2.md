---
feat_id: FEAT-CICD-001
req_ids: [REQ-GOV-001]
issues: []
canvases: []
done_when:
  - "git grep -n -E 'platform/src|platform/dist|platform/tests|npm run build|db-query\\.yml|tests/e2e' -- .claude/agents .claude/commands prints nothing on the PR head"
  - "git grep -n -E 'cd platform &&|npx (tsc|vitest)' -- .claude/agents .claude/commands prints nothing on the PR head"
  - "git grep -n 'trading-pipeline' -- .claude/agents .claude/commands on the PR head lists only lines of infra-drift-detector.md and gcp-deploy.md, and git diff origin/main -- .claude/agents/infra-drift-detector.md .claude/commands/gcp-deploy.md shows no added or removed line that names trading-pipeline"
  - "git grep -n -E 'tests/test_(\\*|<module>|scripts_)|\"tests/test_\" \\+|tests/test_\\$\\{base\\}' -- .claude/agents .claude/commands prints nothing on the PR head"
  - "CLAUDE.md section 3.10 names tests/api/test_api_handler_dispatch.py as the guard that exists, and the sentence 'It does not exist in this tree' is gone"
  - "CLAUDE.md 'Project Overview', 'Technology Stack' and 'Key Components' name lib/, platform/api/ and gcp/, and the only mention of Google Apps Script there is that it is archived under archive/google-apps-script/"
  - "Every workflow file named in CLAUDE.md under 'Workflows Using This System' and 'Live example to copy from' exists in .github/workflows/ on the PR head, and CLAUDE.md no longer names platform/src in the fallback-guard trigger list"
  - "CLAUDE.md 'Backup and disaster recovery' no longer says the weekly pg_dump is in flight on a PR or valid only once PR #389 lands; the sentence that forbids deleting the raw/ prefix is byte-identical to origin/main"
  - "The implementing PR changes no line of CLAUDE.md outside the lines this spec names, and changes no file outside CLAUDE.md, .claude/agents/, .claude/commands/, the FEAT-CICD-001 catalog record, the traceability entry and its own plan"
  - "python3 scripts/gate/spec_gate.py --pr origin/main passes on the PR head, and the docs audit reports nothing new over origin/main"
  - "The FEAT-CICD-001 record in 02-FEATURE-CATALOG shows a current Status and Last reviewed, and 12-PR-ISSUE-TRACEABILITY lists the implementing PR under FEAT-CICD-001"
status: approved
supersedes: null
---

# Instruction files describe the repository as it is

## Problem

A prompt audit of this repository on 2026-12-24 checked every path, workflow and service that
`CLAUDE.md`, the subagents under `.claude/agents/` and the commands under `.claude/commands/` name.
The instruction text is sound. The facts in it have drifted, mostly because the React frontend moved
to the solyra repository and the data workflows moved to Cloud Run. Each item below was checked on
`origin/main` at `7b78048`.

1. `platform/src`, `platform/dist` and `platform/package.json` do not exist (`ls`). A grep for those
   names and the other stale names below finds 75 lines in 17 subagent and command files; 71 are
   stale (the other four are a placeholder path in two report templates and the archived suite's
   real path).
   `pre-deploy-check.md` opens with a CRITICAL check of `platform/dist/` against `platform/src/`, and
   `js-code-tester.md` describes a Vite and React application under `platform/src/` and nothing else.
   A further grep for `cd platform &&` and `npx (tsc|vitest)` finds 18 lines that run frontend
   commands; `platform/` holds `api/`, `Dockerfile`, `cloudbuild.yaml`, `deploy.sh` and two documents,
   with no `package.json` and no `tsconfig.json`, so none of those commands can run.
2. `CLAUDE.md` section 3.10 says the handler guard `tests/api/test_api_handler_dispatch.py` "does not
   exist in this tree" and tells the reader to enforce the rule by reading the diff. The file exists
   and imports `ast` (line 19).
3. `CLAUDE.md` "Project Overview", "Technology Stack" and the first four "Key Components" describe a
   Google Apps Script system. The only Apps Script files are under `archive/google-apps-script/`.
4. `CLAUDE.md` "Workflows Using This System" names six workflow files and "Live examples to copy from"
   names five. Of those eleven names only `fetch-market-data.yml.disabled` is in `.github/workflows/`.
   The workflows that call `handle-workflow-failure.yml` today are `backtest-pipeline.yml`,
   `deploy-staging.yml`, `gh-api.yml` and `update-superpowers.yml` (`git grep`).
5. `CLAUDE.md` "Backup and disaster recovery" says the weekly `pg_dump` is "in flight on a PR" and
   three command comments say it is valid "only once PR #389 lands". The table in the same section
   records it as live and verified on 2026-09-06, and `gcp/deploy.sh` defines `deploy_weekly_pg_dump()`
   (line 3265).
6. Two subagents send the reader to `db-query.yml`, which `CLAUDE.md` records as deleted; the file is
   not in `.github/workflows/` and `scripts/db_query_cr.sh` is.
7. Three subagents describe tests at `tests/test_*.py`, `tests/test_scripts_*.py` and
   `tests/e2e/*.spec.ts`. Tests are in area folders (`tests/api/`, `tests/lib/`, `tests/gcp/`,
   `tests/scripts/`), `tests/e2e` does not exist, and the archived suite is under `archive/tests/`.
8. Three files name a Cloud Run service `trading-pipeline`. `gcloud run services list` for `us-east1`
   on 2026-12-24 returned `discord-interactions`, `failure-notifier` and `solyra-api-staging`, and
   `gcp/deploy.sh` never mentions `trading-pipeline`. Only `debug-local.md` uses the name for a
   plain read (an error-log query by service name). `infra-drift-detector.md` compares the service
   with an expected configuration written for the old one: its Phase 2 requires the environment
   variables `ALPHAVANTAGE_API_KEY` and `FRED_API_KEY`, while `platform/deploy.sh` (line 166) gives
   the API service `AV_API_KEY` and `ALPHA_VANTAGE_API_KEY`. `/gcp-deploy` verifies a deploy: it runs
   `./gcp/deploy.sh build`, and the script's `build` case (line 5421) calls `build_image` only, which
   builds and pushes the image and rolls out no service.

## Non-goals

- No rule, prohibition, limit or approval gate changes. In particular the two places where
  `CLAUDE.md` disagrees with itself on a matter of policy stay as they are for the owner to settle:
  rule 3 "Planning & Approval Process" against "Definition of done and autonomy", and the two
  accounts of whether `gh` works from the sandbox.
- The sentence that forbids deleting the `raw/` prefix until three conditions hold is not touched.
- `/gcp-deploy` and `infra-drift-detector.md` keep every line that names `trading-pipeline`. A
  name-only rename would make each give a wrong answer: `/gcp-deploy`'s readiness and health checks
  would pass on a revision its build step never deployed, and the drift detector would report a
  correctly configured API service as missing environment variables. Left alone, each fails at its
  first `gcloud run services describe`, which is the honest result until the owner decides how those
  two should model the API deployment that `platform/deploy.sh` defines.
- `lib/agents/anthropic_adapter.py` is not touched; its request shape is a separate change.
- `.claude/commands/resolve-issue.md` and the vendored skills are not touched.
- The solyra repository has its own spec for its three subagent files.

## Approaches considered

- Rewrite each stale line to the current fact and remove checks that can only act on missing folders
  (chosen): the smallest change that makes every named path, workflow and service resolve.
- Rewrite the subagents and commands from scratch around the current repository: larger, and it would
  change behaviour nobody asked to change.
- Leave the files and add a note that the frontend moved: every stale command would still be there to
  be run.

## Design

One PR on `fix/feat-cicd-001-stale-instruction-refs`.

`CLAUDE.md`:
- 3.10: replace the paragraph that says the guard does not exist with one that names it and says it
  works via AST.
- "Project Overview", "Technology Stack": describe `lib/`, `platform/api/`, `gcp/`, Cloud SQL, Cloud
  Run Jobs and the solyra frontend; say the Apps Script code is archived. "Key Components": drop the
  four Apps Script bullets and keep the rest.
- 3.7 "Enforcement": drop `platform/src/**` from the trigger list and say the frontend's own guard is
  in solyra.
- Backup section: say all three layers are live; remove the four "PR #389" caveats in the intro and
  the command comments.
- "Workflows Using This System": list the four workflows that call the handler. "Live examples":
  keep `fetch-market-data.yml.disabled` and say no manual-fallback example remains.

`.claude/agents/` and `.claude/commands/`:
- Remove the `platform/dist` freshness check from `pre-deploy-check.md` and the `platform/dist` and
  `npm run build` steps from `gcp-deploy.md`; drop `platform/src` from every path list.
- Delete `js-code-tester.md`; solyra carries its own.
- Point frontend references at the solyra repository (`src/`, and `../solyra/src/` where a command
  can only run against a sibling checkout), including the Greeks calculator that
  `trading-logic-reviewer.md` and `pre-deploy-check.md` name.
- Remove or redirect every command that runs in the missing frontend package
  (`cd platform && npx tsc`, `cd platform && npx vitest run`, `cd platform && npm install`) in
  `python-code-tester.md`, `pre-deploy-check.md`, `audit-review.md`, `impact-analyzer.md` and
  `debug-local.md`; Python changes under `platform/api/` are tested with `make test`.
- Replace `db-query.yml` with `./scripts/db_query_cr.sh` and the flat test paths with the area
  folders.
- Replace `trading-pipeline` with `solyra-api-staging` in `debug-local.md` only (its error-log
  query). In `gcp-deploy.md` the frontend build step and the bundle check go (they act on
  `platform/dist`); its service name, readiness, health and rollback lines stay.
  `infra-drift-detector.md` is not changed at all.

Capacity: n/a, no workload runs differently; these files are read by agents and reviewers only.

## Risks

- A rewritten line could itself name something that does not exist. The first three `done_when`
  items are greps that fail on any of the stale names or frontend commands, and every new path in the
  PR is checked with `ls` before it is committed.
- A renamed service could make a check pass or fail for the wrong reason. The fourth `done_when`
  item keeps the rename out of `/gcp-deploy` and `infra-drift-detector.md`.
- A policy line could change by accident. The ninth `done_when` item limits the PR to the named
  lines and files, which a reviewer can read off the diff.

Owner approval: given on 2026-12-24 as "implement all the changes", on the audit report and its
proposed diff. This is the re-cut of #2258 after its two review rounds. Against the diff the owner
saw it changes two things, which need the owner's approval before this PR merges: the frontend
commands in item 1 are added to the scope and the acceptance checks, and the service rename is
withdrawn from `/gcp-deploy` and `infra-drift-detector.md`.
