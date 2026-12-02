# Stage 73 — Owner-attested source-bound completion gate

Date: 2026-12-02

## Objective

Stage 72 lets the exact latest owner review move a linked work item from `owner_review` to `accepted`. Stage 73 adds the separate, final work-item completion transition `accepted → done`.

The gate requires evidence files in the linked work item's exact artifact allowlist. It verifies the bytes and digests it reads, the evidence JSON schemas, the exact source commit, the owner-review decision, and test counters. The owner must inspect and attest to the reports before invoking the owner-only API.

## Required evidence files

The API reads three UTF-8 text files from the configured `AGENT_ARTIFACT_ROOT` workspace. Each reference must be an exact entry in the linked work item's immutable task path allowlist; traversal and symlinks remain disallowed by the artifact reader. The current reader size limit applies to each file.

Build evidence JSON:

```json
{
  "schema": "ai-business-ecosystem.build-evidence.v1",
  "source_sha": "<exact 40-character agent-run source commit SHA>",
  "status": "passed",
  "command": "python -m build",
  "output_ref": "dist/product-output.txt",
  "output_sha256": "<SHA-256 of the exact UTF-8 bytes in output_ref>"
}
```

Test evidence JSON:

```json
{
  "schema": "ai-business-ecosystem.test-evidence.v1",
  "source_sha": "<same exact 40-character agent-run source commit SHA>",
  "status": "passed",
  "command": "python -m pytest -q",
  "passed_tests": 1,
  "failed_tests": 0,
  "skipped_tests": 0
}
```

The build output reference must also be in the task allowlist, must be a distinct file from both report files, and its exact bytes must match `output_sha256`. The service computes SHA-256 for both report files and the output file itself. The client supplies the expected report hashes; the source SHA is derived from the immutable agent-run row and cannot be selected in the request.

## Eligibility checks

Inside one SQLite `BEGIN IMMEDIATE` transaction the ledger requires:

- The agent run is still `awaiting_review` and has a full 40-character lowercase commit SHA.
- The linked portfolio work item is `accepted`.
- The supplied owner-review record is the latest record for this run, has verdict `supports_all_criteria`, was authored by the configured owner identity, and matches the immutable task-contract digest.
- The latest owner-review work-item transition is the exact transition that applied that same review to that same work item as `accepted`.
- Build and test reports are valid JSON with exactly the documented fields, both identify the exact run source SHA, and both report `passed`.
- Test evidence reports at least one passing test, zero failing tests, and a non-negative skipped count.
- Build output bytes match the SHA-256 value in the build manifest.

The transaction appends an immutable completion receipt, changes the work item from `accepted` to `done`, and appends the portfolio event. Failure rolls all changes back. Unique constraints prevent a run, work item, owner review, transition receipt, or idempotency key from being used to create another completion. Identical retries return the original receipt; a changed request under the same key conflicts.

A database trigger rejects any transition to `done` that does not have a completion receipt. The generic registry transition map also no longer permits `accepted → done`.

## API

Owner-only `POST /v1/owner/agent-runs/{run_id}/complete-work-item` accepts:

- `owner_review_id`
- `build_evidence_ref` and `build_evidence_sha256`
- `test_evidence_ref` and `test_evidence_sha256`
- `reason` and `idempotency_key`

It derives the actor from server-side `OWNER_APPROVER_ID). The full source SHA is read from the immutable agent run, not from the request.

Owner-only `GET /v1/owner/agent-runs/{run_id}/completion-receipts` returns the append-only receipt history.

Responses explicitly report `completion_semantics=owner_attested`, `automated_ci_attestation_verified=false`, and `artifact_signature_verified=false`.

## Important trust boundary

This stage does **not** run a build or test command. It also does not validate a GitHub Actions run through GitHub's API, verify OIDC provenance, verify a Sigstore/SLSA attestation, or establish that the contents of a report are truthful. A matching SHA-256 proves that the inspected bytes are the bytes recorded in the receipt; it does not prove that the described command ran.

Consequently, `done` means that the configured owner inspected and attested to source-bound build/test evidence files and the exact text output file. It is not an automated CI verification claim. Cryptographic CI provenance and binary artifact verification are future, separate capabilities.

The agent run remains `awaiting_review`. No provider call, code execution, release, production deployment, publication, external contact, purchase, subscription, payment, payout, or other financial action is enabled.

## Validation

The integration test added in this stage covers the happy path, mismatched source SHA rejection, generic API bypass rejection, direct-SQL bypass rejection, exact build-output hashing, immutable receipt history, idempotent retry, conflicting retry, and unchanged agent-run state.

Code and test head `1d7c6b6f94787698807dec79b4f42bf080ccb941` passed GitHub Actions [run 46877426979](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46877426979):

- Python 3.11: **974 passed, 1 warning**.
- Python 3.12: **974 passed, 1 warning**.
- Both jobs completed dependency installation, `python -m compileall -q src tests`, and the complete `pytest -q` suite.
- The pytest warning is the existing Starlette/httpx TestClient deprecation notice. GitHub also emitted Node.js action and packaging deprecation notices outside the test suite.

This report-only follow-up will receive its own exact-head CI run before the stacked PR base is restored to Stage 72.
