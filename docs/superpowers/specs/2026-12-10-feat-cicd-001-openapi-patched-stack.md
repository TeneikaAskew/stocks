---
feat_id: FEAT-CICD-001
req_ids: [REQ-GOV-001, REQ-REVIEW-001]
issues: [2202]
canvases: []
site_source_notes: [SHARED-01]
done_when:
  - "tests/meta/test_openapi_dependency_contract.py rejects main's mismatched CI/API schema requirements and stale root lock, accepts the admitted exact pair in both actual install inputs and matching root lock, and rejects one-sided, floating or old-pair substitutions."
  - "Clean Python 3.12 CI and Python 3.11 API installations of their actual complete recipes resolve FastAPI 0.165.2 and Pydantic 2.14.4, pass dependency checks, and record all transitive versions and artifact hashes; the review records current advisory dispositions for both complete graphs without assuming version-range clearance proves application safety."
  - "scripts/export_openapi.py generates the actual app schema twice in separate processes in each qualified environment with byte-identical results across runs and environments; tests/api/test_openapi_snapshot.py passes against the generated committed snapshot and fails when its upload file format is removed or a response field is changed."
  - "tests/api/test_journal_import_endpoints.py passes through the real app TestClient and auth middleware in both qualified environments, including multipart preview success, malformed/unsupported input, authentication, byte/row limits and preview no-write behavior; no real DB or webhook is used and no case is skipped to qualify the upgrade."
  - "The complete schema diff from main is reviewed: the sole expected change is format=binary at components.schemas.Body_import_preview_api_journal_import_preview_post.properties.file; any other schema delta requires approval of an amended contract before implementation lands."
  - "The implementation records its approved spec and ready plan, updates only its own catalog/lineage and declared SHARED-01 source note, produces/verifies native committed-source proof, passes matched full-default no-new docs audits and normal exact-head reviews, registry and all required CI within the historical two-round ledger; no deployment is claimed."
status: draft
supersedes: null
---

# Patched OpenAPI stack shared by CI and the API build

## Authority and baseline

This is a spec-only proposal under the owner's December 10 authorization to proceed through spec review. It is not approval to implement, merge or deploy. The catalog's FEAT-CICD-001 row owns CI/testing and build/test automation. Existing route-specific OpenAPI specs do not admit this dependency repair.

Main at preparation is 8d4784da3e3ed1d5cf1d2a8614c073d1dc12c17a. Its merged #2220 pins root requirements to FastAPI 0.165.0/Pydantic 2.13.5. The API build still installs the separate platform/api/requirements.txt with a floating FastAPI requirement. requirements.lock and requirements-gcp.lock retain FastAPI 0.131.0/Pydantic 2.12.5/core 2.41.5. #2208's previously proposed pair is not reused. Existing #2202 and #2208 history remains; this spec neither closes either item nor resets reviews.

## Problem

Floating or separately resolved schema dependencies let identical application source emit different OpenAPI JSON. Root-only pins do not bind the actual API build: platform/Dockerfile uses Python 3.11, its own requirements and a second inline install, while hosted tests use Python 3.12 and root requirements. A clean snapshot comparison is necessary but does not establish runtime compatibility, lock coherence or supported dependency versions.

## Design and scope

Propose exact FastAPI 0.165.2 and Pydantic 2.14.4 in requirements.txt and platform/api/requirements.txt. A single metadata guard enforces equality of these two declarations and the corresponding root lock entries. Preserve separate non-schema dependency sets and Docker install commands; no workflow or Dockerfile code change is needed for these two manifests to reach their current consumers. Resolve the complete API recipe, including the Dockerfile's second install, before recording final versions. Record Starlette, pydantic-core, multipart, typing and other transitive dependencies rather than asserting that two pins determine the entire graph.

Regenerate requirements.lock from a dedicated resolved root environment using the repository's freeze-and-sort recipe; never freeze the shared workstation or copy a partial graph. Review every changed transitive entry. Unrelated dependency updates are outside scope and require a narrower resolution or amended spec. requirements-gcp.txt/lock belong to a separate job-image install surface and remain unchanged: a global metadata test must not incorrectly require GCP jobs to follow this API/CI pair. Identify and document all lock consumers; if an actual API/CI consumer reads the GCP lock, stop and amend scope rather than silently leaving contradictory inputs.

Use the actual app exporter unchanged. Commit only generated output after reviewing its full diff; the expected one-field delta is an acceptance limit, not permission to hand-edit JSON. Preserve strict snapshot checking and existing API behaviors. Compare separate-process generation to avoid app.openapi cache hiding nondeterminism. The journal regression uses the user's multipart POST /api/journal/import/preview entry point via the existing real TestClient suite, including auth middleware and hermetic persistence fixtures.

Implementation paths: the two requirements manifests, root requirements.lock, generated platform/api/openapi.json, the new dependency guard, focused additions to existing OpenAPI/journal tests only if needed to express the listed negative controls, and normal own delivery records. No route implementation change is admitted by this dependency spec. An upgrade requiring one returns for amendment.

## Advisory basis, not blanket security certification

FastAPI's GHSA-f56c-v883-vx8r is fixed from 0.163.2. Pydantic's GHSA-gj4f-r7mf-jjxh is fixed from 2.14.0 and GHSA-qpmf-fgh3-ff25 from 2.14.2. Proposed versions are beyond those fixed boundaries; this does not assess every advisory or application reachability. Pydantic supports security fixes only on its latest V2 minor; recheck release/support/advisory status at implementation. A new relevant advisory blocks qualification until addressed or explicitly dispositioned under normal policy, not ignored to keep the pin.

Sources:
- https://github.com/fastapi/fastapi/security/advisories/GHSA-f56c-v883-vx8r
- https://github.com/pydantic/pydantic/security/advisories/GHSA-gj4f-r7mf-jjxh
- https://github.com/pydantic/pydantic/security/advisories/GHSA-qpmf-fgh3-ff25
- https://github.com/pydantic/pydantic/security

## Alternatives

Keeping old pins preserves today's schema but does not establish security/support suitability. Root-only updates leave the API build unbound. Broadly locking or upgrading every job-image environment would widen this bounded CI/API repair. The chosen design aligns actual schema consumers and separately qualifies their full graphs.

## Capacity and non-goals

No recurring workload, provider call, database write or deployment added. Existing test timeouts, memory limits and all six required checks stay unchanged. Record actual install/test durations during qualification, not speculative production cost savings. No Solyra publication, workflow policy, gate contract, image tag, schema/database migration or production configuration changes. Generated schema synchronization in Solyra remains a separately reviewed consumer action after implementation lands.

## Preliminary evidence and limits

On exact main source, a private Python 3.12 overlay of the proposed pair over existing application dependencies ran the actual endpoint/snapshot suites: the old snapshot failed and 24 tests passed; after scratch regeneration 25 passed, with exactly the expected file-format delta. Two generation calls agreed, but separate-process and clean full-environment equivalence still require proof. Scratch changes were restored. This is stronger than a miniature app example but is NOT a clean API image or full graph qualification. A clean Python 3.12 installation of the pair and its resolver dependencies passes pip check. No production calls or exploit tests occurred.

## Delivery, rollback and approval

Owner approval of this reviewed spec, legitimate spec landing and a ready plan on that merge base precede implementation. Do not mark this draft approved based only on permission to prepare it. Preserve prior review history, ordinary hooks, exact-head checks and zero unresolved threads. Implementation uses fix/feat-cicd-001-openapi-patched-stack. SHARED-01 grants only the own capability implementation-source note with native proof; no foreign SITE edits or deployment/freshness claims. Post-merge main proof/close-out and any Solyra contract sync are separate obligations, not pre-merge completed boxes. A code rollback would require normal review and compatibility/security assessment; this spec authorizes no production rollback or restoration of vulnerable versions.
