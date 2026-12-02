# Stage 85 — Owner-attested source-bound completion gate

**Status:** implementation committed; CI pending  
**API:** `POST/GET /v1/owner/agent-runs/{run_id}/complete-work-item` and `/completion-receipts`  
**Authentication:** separate owner-admin bearer key and server-configured `OWNER_APPROVER_ID`  
**Persistence:** append-only SQLite completion receipt, portfolio event and status transition in one transaction  
**Agent-run status:** unchanged (`awaiting_review`)  
**Trust semantics:** owner attestation only; no automated CI attestation or artifact signature verification

## Objective

Stage 84 permits one exact latest Stage 83 owner adjudication to move its linked portfolio work item from `owner_review` to `accepted`, `rejected` or `blocked`. Stage 85 adds the separate `accepted → done` gate.

The gate is bound to the same immutable run, owner adjudication, Stage 84 accepted transition receipt, task-contract digest, full source commit SHA and exact build/test evidence bytes. It never treats `accepted` as `done` automatically.

## Required local configuration and files

Set `AGENT_ARTIFACT_ROOT` in the API process environment to an existing local workspace directory. Empty means the completion endpoints fail closed with HTTP 503. The application does not create or populate evidence files.

Both report files and the build-output text file must be exact entries in the linked work item's immutable `path_allowlist`. The read-only evidence reader rejects traversal, absolute paths, symlinks, non-regular files, oversized files, invalid UTF-8 and control characters. The configured default maximum is 16 KiB per file.

Build evidence JSON must contain exactly:

```json
{
  "schema": "ai-business-ecosystem.build-evidence.v1",
  "source_sha": "<exact 40-character lowercase source commit SHA>",
  "status": "passed",
  "command": "python -m build",
  "output_ref": "dist/product-output.txt",
  "output_sha256": "<SHA-256 of exact UTF-8 bytes in output_ref>"
}
```

Test evidence JSON must contain exactly:

```json
{
  "schema": "ai-business-ecosystem.test-evidence.v1",
  "source_sha": "<same exact 40-character source commit SHA>",
  "status": "passed",
  "command": "python -m pytest -q",
  "passed_tests": 1,
  "failed_tests": 0,
  "skipped_tests": 0
}
```

The build output reference must be distinct from both JSON reports and included in the same task allowlist. Duplicate JSON keys and non-standard JSON constants are rejected. Test counters must be strict integers (booleans are rejected), at least one test must pass, failures must be zero, and skipped tests must be non-negative.

## Eligibility and transaction

Inside one SQLite `BEGIN IMMEDIATE` transaction the completion ledger requires:

1. The agent run remains `awaiting_review` with a full source SHA.
2. The linked portfolio item is `accepted`.
3. The exact owner adjudication belongs to the configured owner, is the latest adjudication for this run, has verdict `supports_all_criteria`, matches the immutable task-contract SHA-256, and includes `artifact_bytes_verified=1` plus a valid full SHA-256 digest.
4. The latest Stage 84 transition for this run consumes that exact adjudication, targets the same linked work item, records `supports_all_criteria → accepted`, and was authored by the configured owner.
5. The supplied build/test evidence bytes match their requested SHA-256 values, both schemas identify the exact run source SHA, and each report says `passed`.
6. The build-output bytes match the digest in the build manifest.

The ledger inserts an immutable completion receipt, updates the work-item state to `done`, and appends a portfolio audit event in one transaction. Failure rolls everything back. Unique constraints prevent replay under a different key from creating another completion. An exact idempotent retry returns the original receipt; a changed request conflicts. A SQLite trigger prevents direct SQL updates to `done` without a receipt.

## API

Owner-only POST:

```text
POST /v1/owner/agent-runs/{run_id}/complete-work-item
```

The body supplies `adjudication_id`, build/test evidence references and expected SHA-256 values, an owner reason and an idempotency key. The actor is derived from `OWNER_APPROVER_ID`, never from the body. A first completion returns HTTP 201; an exact replay returns HTTP 200.

Owner-only history:

```text
GET /v1/owner/agent-runs/{run_id}/completion-receipts
```

Both endpoints set no-store cache headers.

## Important trust boundary

This gate does **not** run `python -m build`, pytest or any other command. It does not authenticate GitHub Actions, verify workflow-run metadata, verify OIDC/Sigstore/SLSA, or cryptographically attest a binary. SHA-256 proves that the bytes inspected are the bytes recorded; it does not prove the declared commands ran or that the reports are truthful.

The receipt explicitly records `completion_semantics=owner_attested`, `automated_ci_attestation_verified=false` and `artifact_signature_verified=false`. The authenticated human owner remains responsible for inspecting the evidence before submitting the completion request.

The agent run remains `awaiting_review`. Completing the work item does not enable release, merge, deployment, publication, external communication, purchases, subscriptions, payments, payouts or other financial actions. No model provider call or token spending is added.

## Validation

Pending exact-head GitHub Actions validation on Python 3.11 and 3.12. The stage remains a draft until both full suites pass.
