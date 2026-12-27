---
feat_id: FEAT-CICD-001
req_ids: [REQ-GOV-001]
issues: []
canvases: []
done_when:
  - "git grep -n 'trading-pipeline' -- .claude/agents .claude/commands prints nothing on the PR head"
  - "Run from the repo root on the PR head against the live service, the Phase 2 block of .claude/agents/infra-drift-detector.md prints no [CRITICAL] line and one [OK] line for the env names and one each for cpu, memory, timeout, max-instances and min-instances; the env line counts every name platform/deploy.sh sets, 20 on origin/main at 64b0e48, including the six set by the indented Firebase append; the PR records that output"
  - "With one name deleted from the ENV_VARS line of a scratch copy of platform/deploy.sh the same block still passes, and with one name added to it the block prints a [CRITICAL] line naming that variable; with one name added to the indented Firebase append the block prints a [CRITICAL] line naming it; and with FIREBASE_APP_ID removed from a scratch copy of the live service description the block prints a [CRITICAL] line naming FIREBASE_APP_ID; the PR records all four runs"
  - "Step 7 of .claude/commands/gcp-deploy.md opens with a check that reads the serving revision through gcp/cloudbuild/serving_revision.py, lists the tags of that revision's image digest, and requires the short SHA of the deployed commit among them; run on the PR head against the live service with the serving commit given as the deployed commit, the check prints yes; run with a different commit on main given as the deployed commit, it prints no, and the command text for that case says not to call the API deployed or verified; the PR records both runs"
  - "The implementing PR changes only .claude/agents/infra-drift-detector.md, .claude/commands/gcp-deploy.md, the FEAT-CICD-001 catalog record, the traceability entry and its own plan"
  - "python3 scripts/gate/spec_gate.py --pr origin/main passes on the PR head, and the docs audit reports nothing new over origin/main"
  - "The FEAT-CICD-001 record in 02-FEATURE-CATALOG shows a current Status and Last reviewed, and 12-PR-ISSUE-TRACEABILITY lists the implementing PR under FEAT-CICD-001"
status: approved
supersedes: null
---

# The deploy command and the drift detector check the API service that exists

## Problem

`.claude/commands/gcp-deploy.md` and `.claude/agents/infra-drift-detector.md` name a Cloud Run service
`trading-pipeline`. `gcloud run services list` for `us-east1` returns `discord-interactions`,
`failure-notifier` and `solyra-api-staging`; there is no `trading-pipeline`. Both files fail at their
first `gcloud run services describe`.

The earlier correction of the instruction files
(`docs/superpowers/specs/2026-12-24-feat-cicd-001-stale-instruction-refs-r2.md`) left these two alone on
purpose, because a rename alone would make each give a wrong answer. Checked on `origin/main` at
`64b0e48` and against the live service on 2026-12-27:

1. `infra-drift-detector.md` Phase 2 requires the environment variables `CLOUD_SQL_CONNECTION_NAME`,
   `ALPHAVANTAGE_API_KEY` and `FRED_API_KEY`. `platform/deploy.sh`, which deploys the API service
   (`SERVICE="solyra-api-staging"`, line 23), sets twenty names on its `ENV_VARS` and `SECRETS` lines and
   neither of the last two is among them (it sets `AV_API_KEY` and `ALPHA_VANTAGE_API_KEY`). Renamed
   only, the block would print `[CRITICAL] missing env vars` for a correctly configured service. It also
   tells the reader to compare CPU, memory and scaling with `gcp/deploy.sh`, which does not define this
   service, and prints the container concurrency under the label "min scale".
2. `gcp-deploy.md` runs `./gcp/deploy.sh build` and then verifies a service. The script's `build` case
   calls `build_image` only: it builds and pushes the image the Cloud Run Jobs run and rolls out no
   service. The API service is deployed by the `deploy-solyra-api-staging` Cloud Build trigger, by the
   `deploy-staging.yml` workflow, or by `STAGING_SERVICE=1 ./platform/deploy.sh`. Renamed only, the
   readiness and health checks would pass on whatever revision was already serving.
3. Both API deploy paths tag the image with the commit's short SHA and deploy by digest
   (`gcp/cloudbuild/deploy-solyra-api-staging-cloudbuild.yaml`, `platform/deploy.sh`). Read live: the
   serving revision `solyra-api-staging-00100-jvd` runs `solyra-api@sha256:14fe0092...`, and that digest
   carries the tag `5a3b51b`, a commit on main. So a revision can be tied to the commit it was built from.

## Non-goals

- `/gcp-deploy` does not gain a step that deploys the API service. It says how the API is deployed and
  verifies a rollout that happened; starting one stays with the trigger, the workflow or an operator.
- No change to `platform/deploy.sh`, `gcp/deploy.sh`, the Cloud Build trigger or any workflow.
- The other parts of the two files stay as they are: the drift detector's schema, jobs, bucket and
  workflow phases, and the deploy command's test, commit and status-tracker steps.
- The sentence in `/gcp-deploy` about committing whatever the test outcome is not touched; that is a
  separate decision for the owner.

## Approaches considered

- Rename the service and fix what the rename breaks (chosen): the drift detector takes its expectations
  from `platform/deploy.sh`, and the deploy command proves the serving revision is the deployed commit.
- Rename only: shown above to give a false CRITICAL in one file and a false pass in the other.
- Keep a hand-written list of expected variables in the drift detector: it would drift again the next
  time `platform/deploy.sh` changes, which is how the current list went wrong.

## Design

One PR on `fix/feat-cicd-001-deploy-tools-api-service`.

`infra-drift-detector.md`:
- The service is `solyra-api-staging`, in the list at the top and in Phase 2. The description and the
  closing sentence of Phase 2 name `platform/deploy.sh` as the definition to compare with.
- Phase 2's script reads the expected names from `platform/deploy.sh` itself: every `NAME=` on the lines
  that, once leading whitespace is dropped, start with `ENV_VARS=` or `SECRETS=`. The Firebase append is
  indented inside an `if` and carries six of the twenty names, so a parser that skipped indented lines
  would read fourteen and report nothing about the other six. A name the script sets that the live service lacks is
  `[CRITICAL]`. A live name the script does not set is `[WARN]`, because `--set-env-vars` replaces the
  whole set and the next deploy would drop it. Reading no names at all is `[CRITICAL]`, so a changed
  script cannot make the check pass by matching nothing.
- The same script compares `--cpu`, `--memory`, `--timeout`, `--max-instances` and `--min-instances` in
  `platform/deploy.sh` with the live limits, timeout and scale annotations, and prints the concurrency
  under its own label.

`gcp-deploy.md`:
- Step 0's prompt to `pre-deploy-check` names the real targets: the Cloud Run Jobs image and the API
  service `solyra-api-staging`.
- Step 6 says what `./gcp/deploy.sh build` rolls out (the jobs image, no service) and names the three
  ways the API service is deployed.
- Step 7 is the verification of the API service and says to run it only for a deploy that rolled the API
  out. Its first check reads the serving revision with `gcp/cloudbuild/serving_revision.py`, reads that
  revision's image digest, lists the digest's tags and requires the deployed commit's short SHA among
  them. If the SHA is absent the command reports which commit is serving and does not call the API
  deployed or verified. The health check, the error-log read and the rollback lines name
  `solyra-api-staging`.

Capacity: n/a, no workload runs differently; both files are instructions an agent follows, and every
command they gain is a read.

## Risks

- The new Phase 2 could pass without checking anything. The third `done_when` item runs it against a
  scratch `platform/deploy.sh` with a name added and requires a `[CRITICAL]`.
- The revision check could accept an old build. The fourth `done_when` item runs it live twice: given
  the serving commit it must print yes, and given a different commit on main it must print no.
- A parse of a shell script by pattern can miss a name set some other way. The script reads only the
  two variables `platform/deploy.sh` passes to `--set-env-vars` and `--set-secrets`, and a name it
  misses shows up as a `[WARN]` on the live side, not as a silent pass.

Owner approval: given on 2026-12-26 as "fix gcp-deploy and infra-drift-detector to use
solyra-api-staging". The rename is the owner's decision. The two mechanisms that make the rename give
right answers (expectations read from `platform/deploy.sh`; the revision tied to the deployed commit)
are the author's design, written here for review. Review on 2026-12-27 tightened three acceptance
checks (the count of names, the indented Firebase lines, and a failing run for the revision check) and
changed no decision.
