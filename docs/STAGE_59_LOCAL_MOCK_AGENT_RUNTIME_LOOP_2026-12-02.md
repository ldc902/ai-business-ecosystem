# Stage 59 — Local mock agent runtime loop (2026-12-02)

## Objective

Connect the Stage 57 credential-scoped run inbox and Stage 58 provider-neutral adapter contract into a bounded local agent lifecycle. Exercise assignment retrieval, start, mock result generation, message handoff and independent-review request without invoking a real provider or executing code.

## Implemented

- Added `src/ai_company/agent_runtime_client.py`.
- The client receives an already-constructed async HTTP client and an in-memory bearer credential. It does not read environment variables, open a network session, or persist credentials.
- Constructor rejects non-loopback HTTP(S) base URLs, unknown agent IDs, invalid token shape, self-review, and unbounded output-token settings.
- The runtime checks the authenticated agent's `running` inbox before `planned` tasks. This allows a restarted process to resume a run after a previously persisted task-result message.
- Real-provider snapshots are rejected before the client starts the run. This stage allows only the bundled `MockAgentModelAdapter` pinned as `the simulated `mock-v1` adapter bound to the registered provider identity`.
- A started run is reloaded through a credential-scoped detail route and converted into an `AgentModelRequest`, which re-verifies the run source and task-contract digest.
- The mock result is validated against provider/model identity and token/output limits, then persisted as a typed `task_result` message to the dedicated `reviewer` identity.
- Added a credential-scoped run-detail endpoint. Only the assigned agent can inspect the run and its linked messages.
- Extended the agent inbox to select only `planned` or `running` items; the default remains `planned` for compatibility.
- Added an assigned-agent `request-review` transition. It requires a linked `task_result` sent by the assigned agent to the `reviewer`; the agent can only move the run to `awaiting_review`, never self-approve it.
- Result submission uses a deterministic run-scoped idempotency key. On restart, if the linked result message exists, the runtime skips adapter execution and retries the review handoff.
- Added six integration tests using FastAPI ASGI transport and mock credentials/adapters. They cover the complete local flow, resume after an interrupted handoff, loopback-only transport, real-provider rejection before start, assigned-agent isolation, missing-result rejection, and reviewer-recipient enforcement.

## Runtime sequence

1. Poll `GET /v1/agent/runs/inbox?status=running`.
2. If no recoverable run exists, poll `GET /v1/agent/runs/inbox?status=planned`.
3. Reject any run whose pinned adapter is not the simulated `mock-v1` adapter bound to the registered provider identity.
4. Start the assigned run and reload its credential-scoped details.
5. If a linked task result already exists, request review without re-running the adapter.
6. Otherwise build the source-bound model request, invoke only the local mock adapter, validate its result, and send a `task_result` to `reviewer`.
7. Request the guarded transition to `awaiting_review`.

## Deliberate non-capabilities

- No OpenAI, Anthropic, Gemini, DeepSeek, Groq, Meta, Ollama or other real-provider inference is implemented or called.
- No remote transport, public endpoint, arbitrary URL access or network session creation is enabled by this client.
- No shell, filesystem write, Git execution, generated-code execution, tool calling, GitHub write, deployment, publishing, customer contact, advertising, purchase or financial action occurs.
- The current adapter is simulated. Its output is not evidence that a task's actual acceptance criteria were implemented.
- `awaiting_review` is a handoff state, not approval or success. Independent review and verification remain separate.
- If a process stops after model generation but before the result message is persisted, it may invoke the deterministic mock again on retry. A durable inference-attempt ledger and provider idempotency controls are required before any non-deterministic live model is allowed.

## Validation — exact PR head

Validated implementation/test head: `2493e4ac0aa73676aea954af6cc574776f6fd6dd`. The subsequent commit that updates this stage report changes documentation only; runtime source and tests remain unchanged.

- GitHub Actions [run 46730937713](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46730937713) completed successfully.
- Python 3.11: **742 passed**, 1 non-failing Starlette/httpx TestClient deprecation warning.
- Python 3.12: **742 passed**, 1 non-failing Starlette/httpx TestClient deprecation warning.
- Both jobs completed dependency installation, `python -m compileall -q src tests`, and the full `pytest -q` suite.
- Two earlier attempts exposed test setup defects (an unsupported test provider label and test-local variable scope); both were corrected. The final exact-head run above is green.


## Next small stages

1. Add a durable provider-dispatch policy with explicit enablement, data classification/consent, per-provider token/cost budget, maximum calls, timeout and cancellation.
2. Implement one real vendor adapter only after the dispatch gate is enforced, secure local secret configuration is available, and provider billing limits are owner-approved.
3. Add an independent reviewer runtime and evidence requirements before any agent can be marked successful.
4. Design authenticated TLS/broker transport for remote agents without weakening loopback-only local agent endpoints.
5. Add supervised worker service lifecycle and deployment verification; do not describe a local library as a background worker.

## Current state

- This branch is stacked on the Stage 58 PR #119, which follows PR #118 and the Stage 56 foundational chain.
- PR #113–#119 remain open/unmerged pending owner review in dependency order; this PR does not merge them.
- The new local mock runtime is library code and is not deployed or running in the background.
- No external vendor account, live model call, public deployment, sale, cleared revenue or payout is claimed.
