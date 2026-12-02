# Stage 84 — Adjudication-bound portfolio work-item transitions

**Status:** CI passed on Python 3.11 and 3.12  
**API:** `POST /v1/owner/portfolio/work-items/{work_item_id}/adjudication-transition`  
**Authentication:** separate owner-admin bearer key and configured `OWNER_APPROVER_ID`  
**Persistence:** atomic work-item transition plus append-only receipt and portfolio event  
**Agent-run status:** unchanged  
**Completion status:** `done` remains blocked pending a separate completion-evidence stage

## Objective

Connect the Stage 83 immutable owner adjudication to the portfolio lifecycle. A work item in `owner_review` may now be accepted, rejected, or blocked only by consuming the exact source-bound owner adjudication for the agent run attached to that work item.

This closes a prior gap: the portfolio state machine already had owner-review transitions, but the generic transition path did not require an owner adjudication record.

## Verdict-to-state mapping

The requested work-item state must exactly match the immutable owner verdict:

| Owner verdict | Work-item state | Additional requirement |
|---|---|---|
| `supports_all_criteria` | `accepted` | Artifact bytes verified and full SHA-256 present |
| `changes_requested` | `rejected` | Artifact bytes verified and full SHA-256 present |
| `rejected` | `rejected` | Artifact bytes verified and full SHA-256 present |
| `insufficient_evidence` | `blocked` | No byte-verified artifact required |
| `requires_domain_expert` | `blocked` | No byte-verified artifact required |

The ledger already enforces that the first three verdicts have criterion-level supporting/contradicting evidence, and the transition path rechecks the stored artifact verification flag and digest for acceptance/rejection.

## API

```text
POST /v1/owner/portfolio/work-items/{work_item_id}/adjudication-transition
```

Request:

```json
{
  "adjudication_id": "<canonical owner-adjudication UUID>",
  "new_status": "accepted",
  "reason": "The owner reviewed the matching verified source-bound evidence.",
  "idempotency_key": "owner-adjudication-transition-v1"
}
```

The owner identity is derived from server configuration (`OWNER_APPROVER_ID`); the caller cannot supply it. The endpoint requires the separate owner-admin bearer key and sets `Cache-Control: no-store`.

A successful first application returns HTTP 201. An identical replay with the same idempotency key and request hash returns HTTP 200 and the original transition receipt. Conflicting reuse returns HTTP 409.

## Transactional validation

Within one `BEGIN IMMEDIATE` SQLite transaction, the portfolio registry:

1. Checks the idempotency key and handles an exact replay before trying to reapply a completed transition.
2. Loads the immutable owner adjudication and its source-bound agent run.
3. Requires the configured owner identity to match the adjudication owner.
4. Requires the adjudication's work-item relationship, task-contract digest and agent-run task-contract digest to match.
5. Requires the run to remain `awaiting_review`.
6. Requires the verdict-to-status mapping to match exactly.
7. Requires a byte-verified artifact and a full 64-character lowercase SHA-256 for `accepted` or `rejected`.
8. Requires the portfolio work item to be exactly `owner_review`.
9. Inserts one immutable transition receipt, updates the work-item status, and writes a portfolio event containing the adjudication ID, run ID, contract digest, artifact digest, verdict and transition ID.
10. Commits all writes together. Any failure rolls back the receipt, state update and audit event.

The receipt has unique constraints on adjudication ID and idempotency key, plus database triggers preventing update or deletion.

## Bypass prevention

The generic `transition_work_item` path now rejects all direct `owner_review → accepted/rejected/blocked` attempts. Those changes must use the adjudication-bound route.

The generic transition path also rejects `accepted → done`. Stage 84 does not add a completion gate; a later stage must consume verified build/test/artifact completion evidence before work can become `done`.

The transition does not change the agent-run status. It does not authorize code execution, GitHub merges, production deployment, product publication, customer outreach, purchases, payments, or payouts.

## Tests

Regression tests cover:

- Correct acceptance, rejection and blocked verdict mappings.
- Owner identity, work-item/run linkage, contract digest and current run state.
- Rejection of verdict/status mismatches and unverified/malformed artifact digests.
- Idempotent replay and conflicting or duplicate adjudication use.
- Generic owner-review bypass prevention.
- Preventing `accepted → done` without completion evidence.
- Append-only transition receipts.
- Owner API authentication and response flags.

## Validation

Exact implementation and test commit: `ad3bf3bd73aa289b51273be0aff33e91bb15286c`.

GitHub Actions [run #46934179369](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46934179369) passed on the exact source/test commit:

- Python 3.11: **1,091 passed, 1 warning** (28.76 seconds).
- Python 3.12: **1,091 passed, 1 warning** (35.67 seconds).
- Dependency installation and `python -m compileall -q src tests` passed on both versions.
- The pytest warning is the existing Starlette/httpx `TestClient` deprecation notice.
- The Actions runner also emits a non-failing Node.js 20 deprecation notice for `actions/checkout@v4` and `actions/setup-python@v5`.

Two earlier full runs found test fixture omissions (missing `tmp_path`) and three assertion-message mismatches. Those were corrected. The exact final implementation/test commit above passes both full matrices.

## Next boundary

The next stage should add a distinct completion-verification gate for `accepted → done`, using verified test execution and cryptographic artifact provenance where available. It must not equate owner acceptance of an artifact with successful build, delivery, release, or publication.
