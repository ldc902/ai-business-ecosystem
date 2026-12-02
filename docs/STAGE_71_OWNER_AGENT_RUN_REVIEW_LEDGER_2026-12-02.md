# Stage 71 — Owner agent-run adjudication ledger (2026-12-02)

## Objective

Add a protected, append-only way for the configured owner to record a human interpretation of a source-bound agent review, criterion by criterion. Each decision must be tied to the exact immutable task contract, the dedicated reviewer's blocked result, and candidate quote fingerprints produced by Stage 70.

This is an audit record only. It does not alter the agent-run state machine or authorize any external action.

## Implementation

- Added `src/ai_company/agent_owner_review_ledger.py`.
- Added SQLite table `agent_run_owner_reviews`, with foreign keys to the exact agent run and linked reviewer message.
- Added immutable update/delete triggers, a unique idempotency key, canonical request hashing, and append-only history queries.
- Added owner-only endpoints:
  - `POST /v1/owner/agent-runs/{run_id}/reviews`
  - `GET /v1/owner/agent-runs/{run_id}/reviews`
- The authenticated owner identity is taken only from server configuration `OWNER_APPROVER_ID`. It is never accepted from the request body.
- The endpoint is protected by the existing separate `OWNER_ADMIN_API_KEY` dependency and sends no-store headers.
- A submission must reference a run still in `awaiting_review`, the exact run task-contract SHA-256, the one linked `task_result` from the assigned agent, and a linked `review_result` from the dedicated reviewer with verdict `blocked`.
- Every criterion must receive exactly one owner assessment. Supported assessments are `supports`, `contradicts`, `insufficient_evidence`, and `requires_domain_expert`.
- A `supports` or `contradicts` assessment must reference at least one candidate excerpt. Each reference contains the artifact path, artifact SHA-256 and excerpt SHA-256, and must match the exact fingerprint embedded in that criterion's Stage 70 reviewer finding.
- Overall owner verdicts are `supports_all_criteria`, `changes_requested`, `insufficient_evidence`, `requires_domain_expert`, and `rejected`. The ledger checks consistency between the overall verdict and the individual criterion assessments.
- Overall and per-criterion rationales are bounded, normalized, and screened by the existing common-pattern privacy policy.
- An identical idempotent replay returns the original record; reusing the key with different content returns a conflict.

## Decision semantics and safety

The owner decision is a recorded human interpretation of the exact evidence references. It is not a claim of independent truth, and it cannot turn a Stage 70 lexical anchor into semantic proof.

- The run must still be `awaiting_review` when the decision is recorded.
- The run's status is rechecked inside the same SQLite write transaction before insert.
- The owner reviewer identity is configured by the server; clients cannot impersonate another reviewer.
- The review message must be linked to the same run and carry the deterministic reviewer's `blocked` verdict.
- Every criterion must be assessed once; duplicate, missing or out-of-range criterion indexes are rejected.
- Evidence fingerprints must match the exact candidate excerpt for that criterion and an artifact declared by the assigned agent.
- The decision record is append-only and idempotent.
- A task result whose summary is prefixed `SIMULATED:` cannot be assessed as `supports` or `contradicts`, and its overall owner verdict is restricted to `insufficient_evidence` or `requires_domain_expert`. A simulated mock output cannot be accepted as execution evidence.
- No run status changes, approval grants, lifecycle completion, code execution, provider inference, publication, deployment, external contact, purchase or financial action is enabled.

The response explicitly returns `run_status_changed=false`, `approval_enabled=false`, and `execution_enabled=false`.

## Owner procedure

1. Use the owner-authenticated `GET /v1/owner/agent-runs/{run_id}` endpoint to inspect the immutable task contract and the reviewer's source-linked findings.
2. Copy the run's `task_contract_sha256`, the exact linked `review_result` message ID, and the artifact/excerpt fingerprints shown for each criterion.
3. Submit one assessment for every criterion to `POST /v1/owner/agent-runs/{run_id}/reviews`, with a stable idempotency key and a bounded rationale.
4. Read the append-only record with `GET /v1/owner/agent-runs/{run_id}/reviews`.

The owner-admin credential must remain in the API process's secret store. Never place it in prompts, repository files, logs or agent credentials. The endpoint remains unavailable until the separate owner-admin key and owner approver identity are configured in the API environment.

## Limitations

- Owner review is manual and owner-authenticated; no model performs semantic adjudication.
- The API records references to Stage 70's candidate excerpts. It does not fetch new files or expand quote context.
- The overall verdict is not a run state. No success or acceptance transition is implemented.
- No automatic decision or downstream action is started after a review is recorded.
- The API's existing owner-authentication boundary is configuration-based; this stage does not add multi-factor authentication or an external identity provider.
- Privacy screening is best-effort common-pattern detection, not complete DLP.

## Validation

GitHub Actions [run 46870329870](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46870329870) completed successfully for exact source/test commit `1696d8d31e325bd4efebb9d0db3aea6a2ad42934`:

- Python 3.11: **970 passed, 1 non-failing warning**.
- Python 3.12: **970 passed, 1 non-failing warning**.
- Both jobs completed dependency installation, `python -m compileall -q src tests`, and the full `pytest -q` suite.
- The warning is the existing Starlette/httpx TestClient deprecation notice.
- Earlier CI runs exposed two test-only assertion mismatches: the existing owner API returns 401 for an unauthenticated request, and the API deliberately masks detailed owner-review validation messages. The assertions were corrected to test the actual authentication contract and the no-write/no-state-change invariant. The successful run above validates the exact source/test head.

## Next stage

A later stage can define a separate, explicit lifecycle transition policy that consumes a verified owner decision, while preserving the append-only decision history. It must validate the exact decision record and task-contract digest and must remain separate from public release, provider spending, account access, financial activity and other action-specific approval gates.
