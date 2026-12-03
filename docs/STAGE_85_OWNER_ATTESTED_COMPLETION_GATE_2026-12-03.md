# Stage 85 — Owner-attested source-bound completion gate

**Status:** implementation and tests committed; CI validation pending  
**API:** `POST /v1/owner/agent-runs/{run_id}/complete-work-item` and `GET /v1/owner/agent-runs/{run_id}/completion-receipts`  
**Authentication:** separate owner-admin bearer key and server-configured `OWNER_APPROVER_ID`  
**Persistence:** append-only SQLite completion receipt, portfolio event and status transition in one transaction  
**Agent-run status:** unchanged (`awaiting_review`)  
**Trust semantics:** owner attestation only; no automated CI attestation or artifact signature verification

## Objective

Stage 84 lets the exact latest Stage 83 owner adjudication move its linked portfolio work item from `owner_review` to `accepted`, `rejected` or `blocked`. Stage 85 introduces the separate `accepted → done` gate, which consumes the same adjudication and exact Stage 84 transition receipt.

## Evidence and local workspace

Configure `AGENT_ARTIFACT_ROOT` in the API process environment to an existing local workspace directory. If it is empty, completion fails closed with HTTP 503. The application never creates, populates or executes evidence files.

The build report, test report and build output must each be exact entries in the linked work item's immutable `path_allowlist`. The read-only reader rejects traversal, absolute paths, symlinks, non-regular files, oversized files, invalid UTF-8 and control characters. The default maximum is 16 KiB per file.

Build JSON must contain exactly these fields:

```json
{
  "schema": "ai-business-ecosystem.build-evidence.v1",
  "source_sha": "<exact 40-character lowercase source commit SHA>",
  "status": "passed",
  "command": "python -m build",
  "output_ref": "dist/product-output.txt",
  "output_sha256": "<SHA-256 of exact UTF-8 output bytes>"
}
```

Test JSON must contain exactly these fields:

```json
{
  "schema": "ai-business-ecosystem.test-evidence.v1",
  "source_sha": "<same exact source commit SHA>",
  "status": "passed",
  "command": "python -m pytest -q",
  "passed_tests": 1,
  "failed_tests": 0,
  "skipped_tests": 0
}
```

The build-output file must be distinct from both report files and included in the same allowlist. Duplicate JSON keys and non-standard constants are rejected. Test counters must be strict integers (booleans are rejected), with at least one pass, zero failures and non-negative skipped count.

## Eligibility and transaction

Within one SQLite `BEGIN IMMEDIATE` transaction, the ledger requires:

1. The agent run remains `awaiting_review` and contains a full source SHA.
2. The linked work item is `accepted`.
3. The exact owner adjudication belongs to configured `OWNER_APPROVER_ID`, is the latest adjudication for the run, has verdict `supports_all_criteria`, matches the task-contract digest, and carries `artifact_bytes_verified=1` plus a valid full SHA-256 digest.
4. The latest Stage 84 transition applies that exact adjudication to that exact work item as `accepted`, with the same owner and task-contract digest.
5. Build/test evidence files match the supplied SHA-256 values, their schemas match exactly, both identify the run's immutable source SHA and both report `passed`.
6. The exact build-output bytes match the hash in the build manifest.

The ledger inserts the immutable completion receipt, updates the work item to `done` and appends the portfolio audit event atomically. Failure rolls back all writes. Unique constraints prevent a run, adjudication, work item or idempotency key from creating a second completion. Exact retries return the original receipt; a changed request conflicts. A SQLite trigger prevents direct SQL updates to `done` without a receipt.

## API

Owner-only POST body: `adjudication_id`, `build_evidence_ref`, `build_evidence_sha256`, `test_evidence_ref`, `test_evidence_sha256`, `reason`, `idempotency_key`.

The actor is always derived from server-configured `OWNER_APPROVER_ID`; it is not accepted from the request. The first successful completion returns HTTP 201. An exact idempotent replay returns HTTP 200.

Owner-only GET returns the append-only receipt history. Both endpoints set no-store cache headers.

## Validation

Exact source and test commit: `d19452031d21ff239f7c4be6710d192e3e7c2153`.

GitHub Actions [run #46934808047](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46934808047) passed the complete workflow on that exact commit:

- Python 3.11: **1,135 passed, 1 warning** (27.72 seconds).
- Python 3.12: **1,135 passed, 1 warning** (36.50 seconds).
- Dependency installation and `python -m compileall -q src tests` passed on both versions.
- The remaining pytest warning is the existing Starlette/httpx `TestClient` deprecation notice.

This stage remains owner-attested. A green repository CI run validates this code in GitHub's CI environment; it does not cause the application's completion API to infer or claim that external build/test evidence has been executed or cryptographically attested.

## Trust boundary

This stage does **not** run `python -m build`, pytest or any other command. It does not authenticate GitHub Actions, verify workflow-run metadata, OIDC, Sigstore or SLSA, or cryptographically attest a binary. SHA-256 proves that the bytes inspected are the bytes recorded; it does not prove the declared commands ran or that the reports are truthful.

Responses explicitly record `completion_semantics=owner_attested`, `automated_ci_attestation_verified=false` and `artifact_signature_verified=false`. The authenticated human owner remains responsible for inspecting the evidence before completing a work item.

The agent run remains `awaiting_review`. Completion does not enable release, merge, deployment, publication, external communication, purchases, subscriptions, payments, payouts or other financial actions. No model provider call or token spending is added.
