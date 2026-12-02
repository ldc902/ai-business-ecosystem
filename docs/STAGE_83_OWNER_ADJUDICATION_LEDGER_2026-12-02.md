# Stage 83 — Source-bound owner adjudication ledger

**Status:** implementation committed; CI pending  
**API:** `POST/GET /v1/owner/agent-runs/{run_id}/adjudications`  
**Authentication:** separate owner-admin bearer key and configured `OWNER_APPROVER_ID`  
**Persistence:** append-only SQLite records  
**Run/work-item transitions:** none  
**Completion authority:** none

## Objective

Give the human owner a durable way to adjudicate every acceptance criterion after inspecting the independent reviewer's blocked result. The owner decision is bound to one immutable run, its task-contract digest and one exact blocked reviewer message.

This stage intentionally records a decision only. It does not accept the work item, change the agent run, authorize generated code, or mark a product complete.

## API

The owner-only POST route is:

```text
POST /v1/owner/agent-runs/{run_id}/adjudications
```

It requires the separate owner-admin bearer credential. The owner identity is taken from server configuration (`OWNER_APPROVER_ID`); it is not accepted from the request body.

The JSON body contains:

- `task_contract_sha256` — exact immutable task-contract digest.
- `review_message_id` — UUID of the linked blocked reviewer result.
- `verdict` — `supports_all_criteria`, `changes_requested`, `insufficient_evidence`, `requires_domain_expert` or `rejected`.
- `criterion_decisions` — one entry for every contract criterion. Each entry has a criterion index, owner assessment, evidence quotes and rationale.
- `rationale` — overall owner explanation.
- `idempotency_key` — caller-selected bounded key for safe replay.

The owner-only GET route is:

```text
GET /v1/owner/agent-runs/{run_id}/adjudications
```

Both routes set `Cache-Control: no-store`. Unknown request fields are rejected.

## Source and evidence validation

Before recording, the ledger verifies:

1. The run exists, remains `awaiting_review`, and has the submitted task-contract digest.
2. Exactly one linked task-result is present from the assigned agent to the dedicated reviewer, with the run's correlation ID.
3. The selected reviewer message is linked to the same run, was sent by `reviewer` to the assigned agent, uses the same correlation ID, and has verdict `blocked`.
4. Each task-contract criterion is assessed exactly once; duplicate, missing or out-of-range indexes are rejected.
5. The existing local artifact verifier is asked to verify the fixed run-scoped artifact against the task result and immutable run identity.
6. For `supports` or `contradicts` assessments, at least one exact 5–300 character quote must occur verbatim in the verified artifact. The ledger calculates and stores the artifact SHA-256 and quote SHA-256; the caller cannot supply a false digest.
7. An unverified artifact cannot support or contradict a criterion. Such a review can only record insufficient evidence or refer the criterion to a domain expert.
8. A `SIMULATED:` task result cannot support or contradict execution criteria and can only be recorded as insufficient evidence or an expert referral.
9. Verdict-to-criterion consistency is checked. For example, `supports_all_criteria` requires every criterion to be supported, and `changes_requested` requires at least one contradicting criterion.
10. Every persisted free-text field and caller-supplied audit identifier (owner ID, idempotency key, task criterion, rationale, and evidence excerpt) passes the local privacy policy before storage; canonical JSON bounds and control-character checks also apply. This scanner detects common patterns only and is not a complete PII classifier.

The ledger does not treat semantic-model classifications as owner decisions. The owner must supply the explicit criterion-level adjudication.

## Persistence and retry behavior

- One adjudication is permitted for each run/reviewer-message pair.
- Idempotent retries return the existing record only when the request hash matches.
- Reusing a key for different content is a conflict.
- The table is append-only and has database triggers preventing update or deletion.
- Owner records preserve exact source-run identity through immutable foreign-key relationships and retain the task-contract digest and reviewer message ID.

## Deliberate non-capabilities

- No run status or portfolio work-item status is changed.
- No review message is altered or rewritten.
- No completion receipt is generated.
- No build or test command is executed.
- No local artifact is modified.
- No provider inference, external network call, GitHub write, deployment, publication, outreach, purchase, payment or payout is enabled.
- This is a local artifact integrity/provenance check, not a digital signature or trusted execution attestation.

A verified local artifact means its bytes, manifest, source/run linkage and task-result reference are consistent. It does not prove the artifact claims are true or that external behavior happened. Owner judgement is recorded separately from evidence integrity.

## Validation

Exact source/test commit validated: `9a5193e57e7257eeb01c3fe06ac75ce39945eda3`.

GitHub Actions [run #46928764440](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46928764440) passed the full CI workflow:

- Python 3.11: **1,070 passed, 1 warning** (33.84 seconds).
- Python 3.12: **1,070 passed, 1 warning** (33.59 seconds).
- Dependency installation and `python -m compileall -q src tests` passed on both versions.
- The remaining warning is the existing Starlette/httpx `TestClient` deprecation notice.

An earlier intermediate revision failed because its SQLite test fixtures lacked the run status/contract digest columns and its fake verifier used a different exception class. Those issues were corrected before the validated commit above. The final run also covers persisted-owner-identifier, idempotency-key, task-criterion and evidence-excerpt privacy screening.

## Next boundary

A subsequent stage may add an owner-controlled work-item transition that consumes the exact latest adjudication record. It must be a distinct append-only transition, must not transition the agent run to success, and must not treat `supports_all_criteria` as permission to deploy, publish, merge, contact customers, or move money.

## CI workflow integration

The parent Stage 82 branch now includes the repository CI workflow for stacked pull requests as well as pull requests targeting `main`. The Stage 83 feature branch also runs CI on `feat/**` and `fix/**` pushes; run #46928764440 validates this exact branch revision.
