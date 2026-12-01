# Stage 53 — authenticated local agent messaging

**Date:** 2 December 2026  
**Branch:** `feat/authenticated-local-agent-messaging-2026-12-02`  
**Dependency:** PR #113 — persistent owner-managed agent registry  
**Implementation status:** Source, API and focused regression tests committed. Exact-head CI validation is pending; this report does not claim a test pass.

## Objective

Build the first real local communication channel between separately authenticated agent processes. An agent must be able to prove its registered identity, send a typed message as itself, read only its own inbox, and acknowledge only messages addressed to it.

This stage is local-only and does not activate provider inference or task execution.

## Implemented

- A shared `agent_catalog.py` owns the stable nine built-in agent IDs. The registry, credential and message services import the same catalog rather than maintaining separate identity lists.
- `AgentCredentialLedger` issues high-entropy bearer tokens, stores only SHA-256 token digests, exposes metadata without token/digest fields, and appends immutable issue/revoke events.
- Owner-admin APIs issue credentials only to enabled identities. Plaintext is returned once with `Cache-Control: no-store` and `Pragma: no-cache`; listing and audit APIs never repeat the token.
- `AgentMessageLedger` persists versioned, typed message envelopes with strict per-message payload schemas, bounded JSON size, stable idempotency and append-only lifecycle/delivery events.
- Authenticated agent requests are loopback-only. Sender identity is derived from the bearer credential; `AgentMessageSubmitRequest` forbids an agent-supplied sender field.
- Client idempotency keys are namespaced by the authenticated sender using SHA-256, preventing two agents from colliding or replaying one another's client key.
- The recipient can pull only its own inbox. Unacknowledged messages are delivered at least once; each receive attempt is audited.
- Only the authenticated recipient can acknowledge a message, and only after it has been delivered. Acknowledgement is atomic and idempotent.
- Pausing or retiring an identity revokes its active credentials. The registry state check also denies authentication even if a credential-revocation write fails.
- Owner-only message inspection, history and rejection remain separate from agent credentials and agent transport.

## Regression coverage added

- Message ledger: strict payload contracts, idempotency, immutable envelope/audit history, bounded filters, redelivery, acknowledgement and terminal-state protection.
- Credential ledger: one-time token return, digest-only persistence, malformed/tampered token rejection, revocation, immutable audit and bounded listing.
- Owner API: owner-only credential/message administration, no token re-exposure, sensitive-payload screening and invalid request rejection.
- Authenticated agent API: missing/wrong identity rejection, sender derivation, extra sender field rejection, self-send rejection, sender-scoped idempotency, recipient-only inbox/acknowledgement, revocation/pause enforcement and owner inspection.

## Security and operational boundaries

- No bearer token or credential digest is written to Git, audit events, API response metadata, or logs.
- Agent credentials are separate from the ordinary application API key and owner-admin key.
- Agent API requests are restricted to loopback peers. This is not a hosted or cross-network transport.
- No provider API is called. OpenAI, DeepSeek, Groq, Anthropic, Gemini, Meta and Ollama are not contacted.
- No agent worker, model loop, planner, shell/tool call, generated-code execution, repository write, publishing action, buyer contact, purchase, deployment or payment is started by message delivery.
- Successful delivery/acknowledgement is transport evidence only; it is not proof that an agent understood or completed a task.

## Acceptance gates

1. Python 3.11 and 3.12 full suites pass on the exact PR head.
2. Authenticated agent tests demonstrate sender identity derivation, loopback enforcement, recipient isolation and revocation.
3. No secret material appears in SQLite metadata, audit results or read/list responses.
4. PR #113 registry dependency is accepted before this increment is merged.
5. Keep provider dispatch, worker task execution and code execution separately disabled until their own gated stages are validated.

**Current claim:** Local credential-backed message transport is implemented in the PR branch. It is not yet part of the default branch, not yet deployed, and not an autonomous AI workforce.