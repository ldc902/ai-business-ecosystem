# Stage 57 — Credential-scoped agent run inbox (2026-12-02)

## Objective

Provide an authenticated, per-agent read path for source-bound work assignments. A local agent process can inspect only the runs assigned to the identity represented by its bearer credential. This is the first pull-style runtime interface above the Stage 56 run ledger.

## Implemented

- Added `GET /v1/agent/runs/inbox`.
- Authentication reuses the existing agent credential dependency. The dependency requires a valid, non-revoked credential for an enabled agent and retains the loopback-only network restriction.
- The server derives the agent identity exclusively from the authenticated credential. The request cannot select another agent by query parameter.
- The query returns only `planned` runs whose `agent_id` matches the credential identity. The result is bounded to 1–100 records (default 25).
- The endpoint returns the immutable task-contract/source snapshot already stored by the run ledger.
- Responses use `Cache-Control: no-store, max-age=0` and `Pragma: no-cache`.
- The response explicitly reports `provider_dispatch_enabled: false` and `execution_enabled: false`.
- Added API regressions for two-agent isolation, ignored caller-supplied identity filters, no-store headers, removal from the inbox after an authenticated agent starts a run, and rejection of missing/ordinary/owner credentials.

## Deliberate non-capabilities

This endpoint is a read-only inbox, not an autonomous agent or a worker:

- It does not call OpenAI, Anthropic, Gemini, DeepSeek, Groq, Meta, Ollama, or any other provider.
- It does not start a run, enqueue a task, execute code, write to GitHub, deploy, publish, contact customers, or spend money.
- It does not prove that the assigned model or provider is available, configured, or entitled.
- It does not expose a public network endpoint. Agent credentials remain restricted to loopback in the current transport.
- A GET request is non-mutating. The assigned agent must still call the authenticated start endpoint to move its run from `planned` to `running`.

A separately hosted vendor agent cannot use this loopback-only transport directly. Supporting remote agents requires a dedicated, authenticated TLS/broker transport, rate limits, revocation handling, auditability, and explicit owner setup; it must not be achieved by weakening the current loopback boundary.

## Validation

Two new test functions were added to `tests/test_agent_run_api.py`. Full-suite validation is pending the GitHub Actions run on this branch. No test pass is claimed until actual Python 3.11 and 3.12 jobs complete.

## Next small stages

1. Build a provider-neutral agent runtime client that can poll this inbox and use fake adapters in tests; keep all vendor calls disabled by default.
2. Add independent provider adapters behind a common typed contract, starting with mock-only conformance tests. Vendor credentials must be entered through an appropriate secure local configuration path, never committed or pasted into chat.
3. Add a separately reviewed remote transport only when there is a concrete need for cross-machine agents.
4. Add supervised worker lifecycle, cancellation, lease fencing, budget limits, and durable execution evidence before enabling provider inference.
5. Only after these are validated, connect approved provider accounts and conduct owner-reviewed end-to-end runs.

## Current state

- This branch is stacked on the open Stage 56 source-bound agent-run PR (#117).
- The implementation is a small API increment; PR #117 and earlier prerequisite PRs remain open/unmerged.
- No AI vendor account has been connected and no external model call has been made.
- No live autonomous execution, public deployment, commercial activity, sale, or revenue is claimed.
