# Stage 72 — Owner-review-gated work-item transition (2026-12-02)

## Objective

Consume one exact, latest, owner-authenticated Stage 71 decision and atomically apply its constrained outcome to the linked portfolio work item. The stage must not change the agent-run lifecycle or enable release, publication, spending or other external actions.

## Verdict mapping

The target status is derived inside the transition ledger; callers cannot choose it:

| Owner-review verdict | Work-item status |
|---|---|
| `supports_all_criteria` | `accepted` |
| `changes_requested` | `rejected` |
| `rejected` | `rejected` |
| `insufficient_evidence` | `blocked` |
| `requires_domain_expert` | `blocked` |

The source work-item status must be exactly `owner_review`. The run must still be `awaiting_review`. The owner-review record must belong to that run, have the same immutable task-contract digest, be the latest owner-review record, and have been authored by the configured owner identity.

## Implementation

- Added `src/ai_company/owner_review_transition.py`.
- Added SQLite table `owner_review_work_item_transitions` with foreign keys to the exact run, work item and owner-review record.
- Added immutable update/delete triggers, a unique transition idempotency key, and a unique owner-review reference so a single decision cannot be applied twice under different keys.
- The transition checks the exact run, decision, reviewer identity, latest review and work-item status inside one `BEGIN IMMEDIATE` SQLite transaction.
- The work-item update, append-only `portfolio_events` record, and transition receipt are committed together. Failure rolls all three back.
- The transition is attributed to the configured `OWNER_APPROVER_ID`, not a client-supplied actor.
- Added owner-only API routes:
  - `POST /v1/owner/agent-runs/{run_id}/apply-review`
  - `GET /v1/owner/agent-runs/{run_id}/review-transitions`
- Identical idempotent replay returns the existing receipt. A different body with the same key conflicts; attempting to apply the same review under a different key also conflicts.
- The previous generic portfolio transition API now rejects direct movement out of `owner_review` to `accepted`, `rejected` or `blocked`. It also rejects generic transition to `done`. This prevents bypass of the exact owner-review record and prevents premature completion.
- The existing privacy scanner now treats only explicitly labelled SHA-256 digest fields (`contract_sha256`, `task_contract_sha256`, `artifact_sha256`, `excerpt_sha256`, `quote_sha256`, or `sha256`) as opaque identifiers during common-pattern PII screening. It continues scanning surrounding text and does not exempt unlabelled 64-character hexadecimal values. This prevents randomly generated digest digits from being mistaken for Vietnamese phone numbers or payment cards in reviewer messages.

## Lifecycle boundary

This gate updates only the portfolio work-item status.

- The agent run remains `awaiting_review`; no success state is introduced.
- `accepted` means the configured owner accepted the criteria-level review record. It does not mean the deliverable has been released, deployed, published or paid for.
- `done` remains unavailable because there is no separate verified completion gate.
- Product lifecycle transitions to `pilot_ready` or `live` remain separate and still require their existing release-blocker controls and owner action.
- No model/provider calls, code execution, Git operations, public deployment, publication, external contact, purchase, subscription, money movement or financial action is enabled.

The API explicitly reports `agent_run_status_changed=false`, `release_enabled=false`, `publication_enabled=false`, and `financial_actions_enabled=false`.

## Tests

The runtime integration tests now cover:
- A non-simulated, evidence-bound `supports_all_criteria` review transitioning `owner_review → accepted`.
- Exact transition receipt and append-only transition history.
- Idempotent replay and conflicting idempotency payloads.
- Blocking the previous generic work-item API from bypassing owner-review acceptance.
- Blocking generic `done` transitions.
- Keeping the source-bound agent run in `awaiting_review` after the work-item transition.
- A simulated task result remaining ineligible for acceptance; its permitted `insufficient_evidence` decision transitions the work item only to `blocked`.
- Transition records retain their own immutable audit history.

## Validation status

The repository CI workflow is restricted to pull requests targeting `main`. Exact source/test commit `83fb5066be9f51cdcce2dc3b3d6bc7802eea2cc3` passed GitHub Actions [run 46873086732](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46873086732):

- Python 3.11: **970 passed, 1 non-failing warning**.
- Python 3.12: **970 passed, 1 non-failing warning**.
- Both jobs completed dependency installation, `python -m compileall -q src tests`, and the full `pytest -q` suite.
- The warning is the existing Starlette/httpx TestClient deprecation notice.
- Earlier runs exposed two corrected Stage 72 test setup issues. One intermediate Python 3.12 run also hit an unrelated randomized UUID false positive in an existing privacy-screening test (`vietnamese_phone_number`); the subsequent full matrix at the exact head above passed on both versions.

A subsequent reviewer-message test exposed that random digits inside labelled SHA-256 evidence fingerprints could trigger false-positive phone/card matches in the common-pattern scanner. Stage 72 now masks only explicitly labelled SHA-256 values and adds regression tests proving that adjacent real PII and unlabelled hexadecimal credential values remain blocked.

- Corrected source/test head `6718decefdc917c13b51d857761470503db4e20f` passed [CI run 46874101751](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46874101751): Python 3.11 and 3.12 each reported **973 passed, 1 non-failing warning**.
- Final report-only branch head `fb5c412ab2805941c91fe86bf96743369043f587` also passed [CI run 46874168512](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46874168512): Python 3.11 and 3.12 each reported **973 passed, 1 non-failing warning**.
- Both runs completed source compilation and the full test suite. The remaining warning is the existing test-client deprecation notice.

## Next stage

A separate verified-completion gate is required before a work item may move from `accepted` to `done`. That gate should consume immutable test/build/release evidence for the exact source SHA, preserve the owner-decision history, and still remain separate from product publication, production deployment, financial activity or external commitments.
