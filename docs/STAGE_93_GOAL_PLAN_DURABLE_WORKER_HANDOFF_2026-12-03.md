# Stage 93 — goal-plan assignment to the durable no-provider agent worker

**Date:** 3 December 2026  
**Base:** `f44e210f3947e858594952c3ad79949478effb08`  
**Scope:** Reconnect the existing persisted goal planner to a durable queue handler using the current message and run ledgers.

## Implemented in this stage

- Restored `src/ai_company/agent_run_worker.py` as a current-ledger-compatible module. The previously referenced module was absent from main, leaving `GoalRunPlanner` unimportable.
- Registered `agent_run_no_provider` in `WorkerService` and wired it to the existing `WorkQueue`, `AgentRunLedger`, `AgentMessageLedger`, and `AgentRegistry`.
- Added owner-authenticated `POST /v1/owner/goals/{goal_id}/tasks/{plan_task_id}/assign`. It selects only an enabled capability-compatible specialist, requires an exact queued portfolio-work match and pinned product SHA, records a source-bound run and typed task-context message, then queues an idempotent no-provider batch.
- The worker validates queue-batch integrity, linked-message membership, the assigned agent's immutable registry snapshot, and exact task-context agreement with the run contract. It records an idempotent `status_update`, links it to the run, and acknowledges the received message. A mismatch blocks the run.
- Dependency tasks require the prerequisite portfolio item to be `accepted` or `done` through the independent owner-adjudication/completion ledgers. The immutable agent-run record intentionally remains `awaiting_review`; there is no agent-controlled `succeeded` transition. Specialist capacity is released only after the linked work item reaches an owner-controlled terminal state (`accepted`, `rejected`, `done`, or `cancelled`), or the run is cancelled.

## Safety boundary

This stage performs a real durable handoff and deterministic context validation only. It makes **zero provider calls**, retrieves **zero provider credentials**, performs **zero repository writes**, and executes **zero generated code**. The separate local `AgentRuntimeClient` remains responsible for model execution, and paid providers remain subject to exact owner-approved reservations, source/task consent and one-use credentials. The worker never marks a task successful.

The worker remains an explicitly managed component of `WorkerService`. This code does not start a persistent process or provision cloud resources. The API embedded worker remains controlled by the existing default-off setting. Railway resources and live provider flags remain unchanged.

## Validation targets

- Goal planner selects only enabled identities with the exact capability and least-privilege scopes.
- Assignment is idempotent and source-bound.
- Only linked, correlated, pending context/note messages are handled.
- Context mismatch blocks the run, notifies the originator, and never marks success.
- Retrying after acknowledgement produces no duplicate status reply.
- Worker service exposes the new task type without weakening its existing allowlist.
- Owner assignment API rejects missing/ordinary application credentials.

## Remaining release work

1. Connect this handoff to a supervised local runtime and independent reviewer in one end-to-end workflow.
2. Verify actual queued worker behavior under restart, lease expiry, concurrent duplicate assignments and database contention.
3. Integrate council roles and durable worker tasks with the same source-bound provider executor, VND reservation, one-time credential broker, usage receipt and recovery path. This stage does not resolve issue #103.
4. Complete cloud credential locality and provider-side billing-cap/invoice reconciliation before any paid hosted inference.
5. Protect the public repository's main branch and complete backup/restore, operational monitoring and live deployment approval gates.

**Claim:** The goal-plan → capability assignment → source-bound run/message → durable no-provider queue handoff is implemented and test-covered on this stage's PR. It is not yet a live autonomous AI company, public production deployment, or completed product handoff.
