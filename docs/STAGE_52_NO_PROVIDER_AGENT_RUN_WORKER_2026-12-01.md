# Stage 52 — deterministic no-provider agent-run worker

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Validated source head:** `68e88c8a19d4af6a77dd2a1c6eb6d6148ba37848`  
**Status:** Exact-head full-suite and cross-platform regression passed.

## Objective

Stage 51 established a durable source-bound run record and owner/agent/reviewer APIs. Stage 52 adds the first bounded worker execution path for those records. It reuses the existing SQLite work queue, lease/heartbeat worker, operational pause and emergency-stop gates. It deliberately performs no model inference and no generated-code execution.

## Implementation

Added `src/ai_company/agent_run_worker.py` with `NoProviderAgentRunHandler` and registered its `agent_run_no_provider` task type in `WorkerService`.

The owner endpoint `POST /v1/owner/agent-runs/{run_id}/enqueue` creates a durable queue item for a supported correlated inbox batch. The batch key is deterministic over the run ID and ordered message IDs:
- Repeating an enqueue request for the same still-pending batch returns the same queue item.
- A later new supported message produces a different batch fingerprint and therefore a distinct queue item.
- Queue claims still use the existing worker pause and emergency-stop checks, renewable leases, retry policy and one-process SQLite runtime lock.

The handler:
1. Validates the queue task contract and recomputes the message-batch SHA-256.
2. Loads the source-bound run and verifies that its assigned identity remains enabled and that role, registry version, provider, model and adapter still match the immutable run snapshot.
3. Moves a planned run to running only after the queue worker claims it.
4. Reads only messages for that agent and the exact run correlation ID, filtered to the two explicitly supported types: `task_context` and `coordination_note`.
5. For `task_context`, compares the incoming objective and acceptance criteria with the immutable work-item task contract. A match produces a deterministic `in_progress` status receipt. A mismatch records a `blocked` result and moves the run to blocked.
6. For `coordination_note`, records an acknowledgement receipt without interpreting the note.
7. Emits a fixed `status_update` response with an idempotency key derived from run and source-message IDs.
8. Atomically records the input hash, output message, handling outcome, run-message links and inbound acknowledgement in one SQLite transaction. Immutable `agent_run_handlings` rows are exposed in owner run details.

The outbound status message is persisted idempotently before the transaction that acknowledges the inbound message. Therefore, if a process is interrupted between those steps, retrying obtains the same outbound message and completes the acknowledgement without creating a duplicate reply. If interruption occurs after the transaction but before queue completion, the retry sees the already-acknowledged input and skips it.

The inbox API now accepts optional correlation and message-type filters. This avoids letting unrelated or unsupported message types consume the bounded inbox page or receive delivery-attempt events from this handler.

## Operational and safety boundaries

- This task type uses the existing `WorkQueue` with operational controls enforced. Worker pause and emergency stop prevent new claims.
- The worker validates agent enabled state and the exact registry-version/provider/model/adapter snapshot before processing. If the assigned identity changed or was paused, the run is blocked and no message is acknowledged.
- Unsupported message types remain pending for a separately authorized handler.
- A context mismatch blocks the run; it is not silently normalized or accepted.
- The handler never calls OpenAI, Anthropic, Gemini, DeepSeek, Groq or Ollama.
- It does not create proposals, write repository files, run shell commands, execute generated code, publish content, contact buyers, or spend money.
- A successful batch means only that the deterministic message contract was validated/acknowledged. It does not mean the product task is completed; the run remains in progress for a later authorized capability.

## Regression evidence

Added nine worker tests in `tests/test_agent_run_worker.py` and one owner-API enqueue test in `tests/test_agent_run_api.py`. They cover:
- exact context matching and mismatch blocking;
- coordination-note receipt;
- idempotent queue batch creation and later batch creation for newly arrived messages;
- no duplicate status reply when retrying after the handling transaction but before queue completion;
- paused/changed agent identity blocking before acknowledgement;
- worker pause and emergency-stop claim rejection;
- filtering unsupported message types without creating delivery attempts;
- owner-only enqueue and the “no supported pending inbox message” rejection.

Exact-head evidence on `68e88c8a19d4af6a77dd2a1c6eb6d6148ba37848`:

- [CI run #46708359371](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46708359371): **1,808 passed** on Python 3.11 and **1,808 passed** on Python 3.12.
- [Cross-platform/security run #46708359473](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46708359473): Ubuntu security **221 passed**; Windows Ollama adapter **37 passed**; Stage 48E focused tests **20 passed**; broader Windows proposal/security regressions **225 passed**.
- Each pytest selection emitted a non-failing Starlette/httpx TestClient deprecation warning. GitHub runner action Node.js notices remain non-blocking.

## Explicit limitations

Stage 52 is a real queue-backed local worker handler, but it is not yet the autonomous multi-provider agent workforce described in the founding directive:

1. Run creation and enqueue remain owner-initiated. The planner does not automatically select queued product work and assign specialist runs.
2. The handler is registered with `WorkerService`, but this commit does not provision or start a persistent worker process. If no managed worker service is running, the queue item remains pending. The embedded API worker remains default-off; no background process was started by this work.
3. The handler performs deterministic validation and acknowledgement only. It does not reason, plan, implement, critique, or make an AI decision.
4. No provider-backed agent run or multi-vendor collaboration was exercised.
5. No product was handed off or completed; no public sandbox execution, publishing, customer outreach, sale or revenue is claimed.
6. SQLite/queue topology remains single-node. Multi-replica execution requires a separate distributed queue/database design and host acceptance.

## Next engineering action — Stage 53

Connect owner goals and queued portfolio work items to automatic, deterministic agent assignment and run enqueueing. The planner must select only enabled, capability-compatible identities; require a pinned product source SHA and allowed path scope; create source-bound task-context messages; produce auditable run/batch IDs; respect dependency order and bounded concurrency; and leave unsupported or ambiguous work blocked for owner review. This should first prove a complete no-provider goal → plan → assignment → worker → acknowledgement cycle. Provider-backed specialist reasoning and independent AI critique remain a separately gated later stage.
