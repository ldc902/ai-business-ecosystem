# Stage 84 — Owner-adjudication work-item transition

**Status:** implementation committed; CI validation pending  
**API:** `POST/GET /v1/owner/agent-runs/{run_id}/apply-adjudication` and `/adjudication-transitions`  
**Authentication:** separate owner-admin bearer key and configured `OWNER_APPROVER_ID`  
**Persistence:** append-only SQLite transition receipts and append-only portfolio events  
**Agent-run transition:** none  
**Completion, release, publication and financial authority:** none

## Objective

Consume one exact, latest Stage 83 owner adjudication and apply its constrained outcome to the portfolio work item linked to the same source-bound agent run.

Stage 83 deliberately records an owner decision without changing state. Stage 84 adds a separate audited transition. It does not infer a new decision from model output, and it does not accept arbitrary client-selected status values.

## Verdict mapping

| Stage 83 owner verdict | Portfolio work-item outcome |
|---|---|
| `supports_all_criteria` | `accepted` |
| `changes_requested` | `rejected` |
| `rejected` | `rejected` |
| `insufficient_evidence` | `blocked` |
| `requires_domain_expert` | `blocked` |

There is no mapping to `done`. Acceptance means the reviewed task outcome was accepted; it is not a completion receipt, release decision, deployment permission or proof of commercial readiness.

## Transaction and provenance checks

The transition ledger uses one `BEGIN IMMEDIATE` SQLite transaction to:

1. Resolve the exact agent run and require its state to remain `awaiting_review`.
2. Resolve the exact adjudication ID for that run and require its stored owner ID to equal server-configured `OWNER_APPROVER_ID`.
3. Require the adjudication's task-contract SHA-256 to match the immutable run digest.
4. Require that adjudication to be the latest append-only adjudication row for the run.
5. Resolve the work item only through the immutable `agent_runs.work_item_id` link and require its current state to be `owner_review`.
6. Update only the work-item status, append a `portfolio_events` audit event, and append one immutable transition receipt.
7. Commit all three writes together, or roll them all back.

The transition receipt is unique per adjudication and has an independent idempotency key. Identical retries return the original receipt; reusing a key with different request content is a conflict. SQLite update/delete triggers protect transition receipts and existing portfolio events remain append-only.

The configured owner identifier, transition reason and idempotency key pass the repository's local privacy-pattern screening before persistence. Pattern screening is not a complete DLP system.

## API

Owner-only apply route:

```text
POST /v1/owner/agent-runs/{run_id}/apply-adjudication
```

JSON body:

- `adjudication_id`: exact Stage 83 UUID.
- `reason`: 20–500 character owner explanation.
- `idempotency_key`: bounded safe identifier for retry protection.

The first successful application returns HTTP 201; an identical replay returns HTTP 200. The owner-only history route is:

```text
GET /v1/owner/agent-runs/{run_id}/adjudication-transitions
```

Both routes set no-store cache headers. The API response explicitly reports that the agent-run status is unchanged and that completion, release, publication and financial actions remain disabled.

The generic owner work-item transition endpoint rejects direct `owner_review → accepted/rejected/blocked` attempts. The underlying portfolio registry also enforces that boundary within its own write transaction, preventing a read-then-write race from bypassing the adjudication ledger. The generic API rejects `done` until a distinct owner-attested completion gate exists.

## Tests

New tests cover:

- All five owner-verdict mappings.
- Exact latest-adjudication enforcement.
- Owner-ID, task-contract digest, run-state and work-item-state mismatches.
- Idempotent replay and idempotency conflicts.
- Privacy screening for stored transition reasons and idempotency identifiers.
- Atomic rollback when portfolio-event insertion fails.
- Append-only receipt update/delete triggers.
- Owner authentication, HTTP status/replay/history behavior, agent-run state preservation, and direct transition/completion bypass rejection.

## Validation

CI validation is pending for the final Stage 84 branch head. The feature-branch CI workflow runs the full Python 3.11 and 3.12 test matrix, including compilation. No test pass is claimed until the run on the final documented commit succeeds.

## Safety boundaries

- The transition changes only the portfolio work-item state; the agent run stays `awaiting_review`.
- It does not run commands, execute generated code, write repository source files or modify the local agent artifact.
- It does not mark the work item `done`.
- It does not authorize merging, deployment, release, publishing, external communication, purchases, contracts, payouts or money movement.
- It does not call a model provider or incur token cost.
- It does not assert that an accepted task has passed an independent completion or signed-provenance gate.

## Next boundary

A later stage may add a separate owner-attested `accepted → done` completion gate. It must consume the exact adjudication transition receipt and independent source-bound build/test evidence. Acceptance must remain distinct from completion, release and publication.
