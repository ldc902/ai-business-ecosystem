# Stage 68 — Independent evidence-gate reviewer (2026-12-02)

## Objective

Add a distinct reviewer identity and a separately started local reviewer process to inspect source-bound task-result envelopes after an implementing agent requests review. Keep the current trust boundary fail-closed: the reviewer must not approve work when it cannot inspect actual artifact bytes.

## Implemented

- Added reviewer-only \`POST /v1/agent/reviews/inbox\`.
  - Requires the dedicated credential identity \`reviewer\`.
  - Rechecks that the reviewer profile is enabled and its configured role is exactly \`reviewer\`.
  - Receives only \`task_result\` messages addressed to \`reviewer\`.
  - Returns a packet only when the message correlation maps to a run in \`awaiting_review\`, the sender is the assigned run agent, and the exact message is linked to the source-bound run.
  - Returns the immutable task contract, its SHA-256 digest, source branch/SHA and the linked result envelope.
  - Responses are marked no-store.
- Added \`AgentReviewClient\`.
  - Enforces loopback-only HTTP(S) transport and validates the reviewer credential.
  - Recomputes the canonical task-contract SHA-256 and checks contract source against the run snapshot.
  - Verifies the task-result sender, reviewer recipient, message status, run status and correlation.
  - Sends a \`review_result\` message back to the assigned agent with verdict \`blocked\` and explicit evidence-gap findings.
  - Uses a deterministic run-scoped idempotency key so retries reuse the same review envelope.
  - Acknowledges the original task-result only after the linked review-result message is persisted.
- Added \`LocalAgentReviewWorker\` with bounded review count, bounded consecutive idle polls and bounded polling interval.
- Added \`ai-ecosystem-agent-reviewer\` CLI.
  - Requires a hidden terminal token prompt.
  - Accepts loopback API URLs only before prompting for the token.
  - Disables redirects and environment proxy inheritance and uses bounded HTTP timeouts.
  - Does not persist or print the credential.
- Added tests for the full implementer → reviewer → review-result handoff, reviewer identity isolation, blocked verdict enforcement, acknowledgement, worker bounds, CLI URL/credential handling and retry-safe API idempotency.
- Existing run state transitions remain unchanged. An independent reviewer message does not transition a run to success or acceptance.

## Reviewer decision rule in this stage

This is a deterministic evidence gate, not an LLM reviewer. The current runtime has no artifact-byte retrieval or safe file-inspection service, and the \`artifact_refs\` field contains identifiers only. Therefore the reviewer always emits \`blocked\` and records findings such as:

- The producer's result is explicitly marked \`SIMULATED\` and is not evidence of task execution.
- Artifact-reference strings do not expose artifact bytes and cannot be independently verified by this reviewer.
- Acceptance criteria cannot be confirmed from a summary alone.

Even when artifact reference identifiers are present, the reviewer does not treat them as verified evidence. It does not issue an \`approved\` verdict.

## Local operator procedure

This exercise uses demo mode, a local API and two separately provisioned agent identities. No API-provider key, model API call, credit purchase, Visa card or external worker is required.

1. Keep \`DEMO_MODE=true\` and \`EMBEDDED_WORKER_ENABLED=false\`. Start the API on loopback:
   \`uvicorn ai_company.api:app --host 127.0.0.1 --port 8000\`.
2. In the owner control plane, configure and enable:
   - \`implementer\`: role \`implementer\`, provider \`ollama_local\`, adapter version \`mock-v1\`;
   - \`reviewer\`: role \`reviewer\`, provider \`ollama_local\`, local model label and adapter version metadata.
3. Issue one credential to each identity through \`POST /v1/owner/agent-credentials\`. Store the tokens securely and do not paste them into ChatGPT, GitHub or command-line arguments.
4. Register a development product, a queued work item with an explicit path allowlist, and a source-bound run assigned to \`implementer\`.
5. Run the implementer command in one local terminal:
   \`\`\`text
   ai-ecosystem-agent-runtime --agent-id implementer --max-tasks 1
   \`\`\`
   Enter the implementer token at its hidden prompt. This produces only an explicitly simulated task result and moves the run to \`awaiting_review\`.
6. Run the independent reviewer in a second local terminal:
   \`\`\`text
   ai-ecosystem-agent-reviewer --max-reviews 1
   \`\`\`
   Enter the reviewer token at its hidden prompt. The reviewer retrieves the linked source-bound packet, checks its provenance, posts a \`blocked\` review-result message to the implementer and acknowledges the source message.
7. Inspect the run and linked messages through owner routes. The expected run state remains \`awaiting_review\`; the review-result message records the evidence gap. Revoke both agent credentials when they are no longer needed.

## What this proves

The local demo can execute the full message lifecycle with separate identities:

1. Implementer retrieves its credential-scoped assignment.
2. Implementer starts a source-bound run and records a simulated task result.
3. Run moves to \`awaiting_review\`.
4. Reviewer independently retrieves only the linked review packet.
5. Reviewer validates source/contract/message linkage.
6. Reviewer posts a durable blocked verdict to the implementer.
7. Reviewer acknowledges the original result message.
8. Owner can inspect both messages and the unchanged run state.

## Deliberate non-capabilities

- The reviewer is deterministic policy code, not an LLM or human expert.
- Artifact contents are not retrieved, opened, executed or inspected. Artifact reference identifiers are not proof.
- Every review in this stage is blocked; there is no approval, acceptance or success path.
- The reviewer cannot transition the run status and cannot mark product work complete.
- No provider inference, code execution, shell, filesystem write, GitHub write, deployment, publication, outreach, purchase, card charge or financial operation occurs.
- The reviewer command is manually started and bounded; it is not an always-on daemon or cloud deployment.
- No external/remote reviewer transport is enabled.

## Validation

GitHub Actions [run 46863428543](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46863428543) completed successfully for source/test commit `1379bbdf24b124779113ec71ea8bcdca0dc931ad`:

- Python 3.11: **929 passed, 1 non-failing warning**.
- Python 3.12: **929 passed, 1 non-failing warning**.
- Both jobs completed dependency installation, `python -m compileall -q src tests`, and the full `pytest -q` suite.
- The warning is the existing Starlette/httpx TestClient deprecation notice; it does not fail validation.
- The earlier attempt exposed a missing correlation field in the reviewer packet. The corrected API response now includes the correlation ID and both Python-version suites pass on the exact source/test commit above.
- The final report-only follow-up does not modify source or tests.

## Next integration milestone

Add a real artifact-evidence transport with explicit path allowlists, file hashes, size limits and read-only inspection. Only then can a reviewer decide whether evidence addresses acceptance criteria. Any future approval or success transition must be tied to immutable review evidence and an independent authorized policy, not a free-form model message.
