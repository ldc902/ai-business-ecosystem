# Stage 67 — Bounded local mock-agent runner (2026-12-02)

## Objective

Make the previously test-only local agent runtime callable by an operator against a running local API, without turning it into live provider dispatch, a background daemon or a public service.

## Implemented

- Added \`LocalMockAgentWorker\` in \`src/ai_company/agent_runtime_worker.py\`.
- The worker accepts only an asynchronous runtime client and is bounded by:
  - \`max_tasks\`: 1–100 (default CLI value: 1);
  - \`max_idle_polls\`: 1–60 (default CLI value: 3);
  - \`poll_interval_seconds\`: 0.1–30 (default CLI value: 2 seconds).
- It exits after the task limit or the consecutive idle-poll limit. It is not an unbounded background process.
- Added the \`ai-ecosystem-agent-runtime\` command in \`src/ai_company/agent_runtime_cli.py\`.
- The CLI requests the agent bearer token through hidden terminal input on each invocation and keeps it in process memory only; it does not persist it, print it, or accept it as a command-line argument.
- The CLI rejects non-loopback API URLs before prompting for the token, disables HTTP redirects and proxy environment inheritance, and uses bounded HTTP timeouts.
- The runtime is pinned to \`ollama_local/mock-v1\` and a deterministic simulated result. The agent client now verifies both provider identity and adapter version before the durable run-start transition. A real-provider run cannot be stranded in \`running\` by this mock client.
- Adds \`httpx\` as a runtime dependency because the executable CLI communicates with the local API.
- Added unit tests for worker limits, idle exit, restart/idle behavior, simulated-only handoff, invalid worker outcomes, local URL validation, token non-disclosure and fail-closed real-provider rejection.

## Local operator procedure

This is an optional local integration exercise. It does not require a Visa card, API credits, a model-provider API key or a paid subscription.

1. Install the repository locally and keep the API in demo mode. In the local environment set:
   - \`DEMO_MODE=true\`
   - \`EMBEDDED_WORKER_ENABLED=false\`
   - \`APP_ENV=development\`
   - a unique \`OWNER_ADMIN_API_KEY\` of at least 32 characters;
   - an \`OWNER_APPROVER_ID\` chosen by the owner.
2. Start the API bound to loopback only, for example:
   \`uvicorn ai_company.api:app --host 127.0.0.1 --port 8000\`.
3. Open the local API's \`/docs\` and use the owner-authenticated endpoints to configure the built-in \`implementer\` agent with provider \`ollama_local\`, model label \`offline-mock\`, adapter version \`mock-v1\`, and enabled status. Give it only the task read/message send/receive scopes required by the runtime.
4. Register a development product and a queued work item using a real repository branch and full commit SHA that match the source-bound work record. The work item must have explicit acceptance criteria and a non-empty path allowlist. Create a planned source-bound run for \`implementer\`.
5. Issue an agent credential through \`POST /v1/owner/agent-credentials\` with \`{"agent_id":"implementer"}\`. Copy the returned token once into the local terminal prompt; do not put it in chat, GitHub, shell history, an environment variable, or a command argument. The API stores only its digest.
6. In another local terminal run:
   \`\`\`text
   ai-ecosystem-agent-runtime --agent-id implementer --max-tasks 1 --max-idle-polls 3
   \`\`\`
   Enter the token at the hidden prompt. The CLI polls the local agent inbox and, for an eligible \`ollama_local/mock-v1\` run, writes a simulated \`task_result\` for the \`reviewer\` and moves the run to \`awaiting_review\`.
7. Inspect the source-bound run and linked message through the owner routes. Revoke the agent credential when it is no longer needed.

If the token is lost, revoke the corresponding credential and issue a new one; the digest-only ledger cannot recover plaintext tokens.

## What this proves

The operator can run the local agent message/task lifecycle outside the test suite: local API authentication → credential-scoped inbox → source-bound run start → deterministic mock adapter → durable task-result message → independent-review handoff state.

## What this does not prove

- The mock adapter is not an LLM and does not complete the task's actual acceptance criteria. Its text explicitly marks the result as simulated.
- \`awaiting_review\` is not approval, acceptance or successful product delivery. A separate reviewer must inspect evidence.
- No real OpenAI, Anthropic, Gemini, DeepSeek, Groq or Meta inference occurs.
- No code execution, shell operation, filesystem change, GitHub write, deployment, publication, external outreach, purchase, card charge or financial action occurs.
- The CLI is a manually started, bounded local process, not a deployed/supervised production worker and not an always-on ecosystem.
- The new worker is not enabled by the API lifespan or cloud hosting. The production API/worker deployment remains unverified.

## Validation

GitHub Actions [run 46860131667](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46860131667) completed successfully for source/test commit `efda3dea641c64cfa46dd0d6d3ff22d6437867cb`:

- Python 3.11: **900 passed, 1 non-failing warning**.
- Python 3.12: **900 passed, 1 non-failing warning**.
- Both jobs completed dependency installation, `python -m compileall -q src tests`, and the full `pytest -q` suite.
- The warning is the existing Starlette/httpx TestClient deprecation notice; it does not fail validation.
- The report-only follow-up commit does not change source or tests.

## Next integration milestone

Implement an independently verifiable reviewer workflow and a local owner command/report that creates or selects registered work, starts the bounded runtime and presents evidence for owner acceptance. Only after the full demo path is repeatable should we prepare a deployment plan for a supervised local/cloud runtime. Live provider calls remain a separate explicit financial and privacy approval step.
