# MVP-03C — authenticated local agent messaging design

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Status:** MVP-03C.1–03C.4 implementation and owner-run Windows focused validation complete. Credential lifecycle: 64 passed; authenticated submission: 74 passed, 1 non-failing warning in 16.14 seconds; recipient inbox: 81 passed, 1 non-failing warning in 16.51 seconds; recipient acknowledgement: **90 passed, 1 non-failing Starlette/httpx TestClient deprecation warning in 18.09 seconds**. Local authenticated message transport is complete. Provider connectivity, cross-provider federation, task dispatch, and execution remain separate, unenabled milestones.  
**Predecessor evidence:** MVP-03B owner-run Windows validation: **53 passed, 1 non-failing Starlette/httpx TestClient deprecation warning in 10.86 seconds**. See [MVP-03B report](MVP_03B_TYPED_AGENT_MESSAGE_LEDGER_2026-12-01.md).

## Goal

Move from owner-attributed message records to a bounded local protocol in which each agent process has a verifiable identity, can submit messages only as itself, can retrieve only its own inbox, and can acknowledge only messages addressed to it.

The initial transport is local-only. It does not connect providers or create an autonomous execution path.

## Identity and credential lifecycle

- Reuse the fixed agent registry in MVP-03B; no agent can self-register or mint another identity.
- The owner provisions a credential for one registered agent through owner-admin authentication.
- Generate a high-entropy random bearer token at provisioning time. Persist only a cryptographic digest; never persist or log the plaintext token.
- Return the plaintext credential exactly once in the owner provisioning response. The owner must place it in that agent process's local secret environment outside the repository. Never put it in Git, chat, `.env.example`, telemetry, or API logs.
- Owner-only rotation/revocation is explicit and audited. A revoked token immediately stops authenticating.
- Credential metadata may be inspected without returning a token or digest.

## Agent protocol

All agent endpoints require a valid credential and are loopback-only for this first increment. Non-loopback clients are rejected, even over HTTPS; widening transport is a separate security review.

- **Send:** authenticated identity supplies `sender_agent_id`; the request body must not contain one. The recipient must be a different registered agent. The existing exact payload schema and sensitive-content screening remain mandatory.
- **Inbox receive:** an authenticated agent may retrieve only messages whose `recipient_agent_id` equals its credential identity. Receive is a state-changing POST because delivery-attempt events are audited.
- **Delivery semantics:** deterministic, ordered, local pull with at-least-once redelivery until acknowledgement. Repeated receive calls may return the same unacknowledged message; each delivery attempt receives an append-only event. Consumers must treat `message_id` as the stable message identity.
- **Acknowledge:** only the authenticated recipient may acknowledge its message. The transition is atomic and audited. Repeating the same acknowledgement is idempotent; acknowledging another agent's message is denied.
- **Owner inspection:** existing owner-only list/detail/history APIs remain available. Owner rejection remains possible under the current owner control path.

## Replay and consistency rules

- Message creation retains durable idempotency. Agent idempotency keys are namespaced by authenticated sender on the server, so two agents cannot collide or impersonate each other's key space.
- Reusing a key with identical canonical envelope content returns the original message. Reusing it with different content returns a conflict.
- Acknowledgement is idempotent for the authenticated recipient. It cannot reverse an owner rejection.
- Inbox selection, delivery-attempt event creation, and recipient ownership checks use SQLite transactions. Ordering is stable by creation time and message ID.
- Correlation IDs and optional task IDs remain the shared reference for related work; this stage does not grant shared task mutation or execution authority.

## Audit and privacy

Append-only audit events must record credential creation/revocation, message delivery attempts, and recipient acknowledgement. Audit entries contain agent IDs, message IDs, event kinds, timestamps, and bounded reason/status metadata, never bearer tokens or raw credential digests.

Existing payload validation and conservative secret/PII screening run before persistence. Screening is defense-in-depth, not a complete sensitive-data classifier.

## Explicit non-goals

MVP-03C does not:
- call OpenAI, DeepSeek, Groq, Anthropic, Gemini, or any other provider;
- start workers, dispatch tasks, generate plans, or execute model output;
- allow agents to provision identities, access another agent's inbox, or override owner decisions;
- expose the message transport beyond loopback or add a broker, hosted service, or network dependency;
- claim that an agent is intelligent or independently autonomous merely because a process authenticates.

## Acceptance criteria

1. Owner credential provisioning returns a random token once; database and audit inspection reveal only credential metadata.
2. Invalid, unknown, and revoked credentials are rejected; identity cannot be selected by request body.
3. An authenticated sender can create a valid message only as its own identity; cross-agent idempotency namespaces are isolated.
4. Inbox receive returns only messages addressed to the authenticated agent, in stable order, and appends a delivery-attempt event.
5. Repeated receive safely redelivers pending messages; recipient acknowledgement is atomic, idempotent, and cannot acknowledge another agent's message.
6. Owner inspection and rejection continue to work; audit history is append-only across restart.
7. Non-loopback agent requests are rejected.
8. Focused Windows/Python tests pass; no provider call, hosted action, paid service, or external network dependency is used.

## Implementation status

- **MVP-03C.1 — credential lifecycle:** owner-run Windows/Python selection passed: **64 passed, 1 non-failing Starlette/httpx TestClient deprecation warning in 11.66 seconds**. See [MVP-03C.1 report](MVP_03C_1_AGENT_CREDENTIAL_LIFECYCLE_2026-12-01.md).
- **MVP-03C.2 — authenticated submission:** owner-run Windows/Python selection passed: **74 passed, 1 non-failing Starlette/httpx TestClient deprecation warning in 16.14 seconds**. Sender identity is credential-derived and all non-loopback peers are rejected. See [MVP-03C.2 report](MVP_03C_2_AUTHENTICATED_AGENT_SUBMISSION_2026-12-01.md).
- **MVP-03C.3 — recipient inbox:** authenticated `POST /v1/agent/inbox/receive`, transactional oldest-first inbox selection, per-message delivery attempt counters, append-only audit events, and at-least-once redelivery are implemented and owner-validated: **81 passed, 1 non-failing Starlette/httpx TestClient deprecation warning in 16.51 seconds**. See [MVP-03C.3 report](MVP_03C_3_RECIPIENT_INBOX_DELIVERY_2026-12-01.md).
- **MVP-03C.4 — recipient acknowledgement:** atomic recipient-only acknowledgement, prior-delivery requirement, append-only audit, idempotent replay, and terminal-state protection are implemented with nine focused tests. Owner-run Windows validation passed **90 tests, 1 non-failing Starlette/httpx TestClient deprecation warning, in 18.09 seconds** using the corrected pinned validator. The first run's four failures were traced to test-fixture recipient credentials; the fixture was corrected without changing production API/ledger behavior. See [MVP-03C.4 report](MVP_03C_4_RECIPIENT_ACKNOWLEDGEMENT_2026-12-01.md). Message processing/execution stays disabled.

## Implementation sequence

1. Add credential digest storage, owner provisioning/revocation APIs, and audit events.
2. **Complete in MVP-03C.2:** add loopback-only agent authentication and identity-derived message submission. Owner-run Windows/Python validation passed: 74 tests, 1 non-failing warning, 16.14 seconds.
3. **Complete in MVP-03C.3:** transactional pull inbox and append-only delivery-attempt events; owner-run Windows/Python validation passed 81 tests, 1 non-failing warning, in 16.51 seconds.
4. **Complete in MVP-03C.4:** atomic recipient-only acknowledgement, idempotent repeat handling, cross-recipient denial, prior-delivery requirement, and terminal-state tests. Owner-run Windows validation passed 90 tests with one non-failing warning in 18.09 seconds.
5. Record owner-run Windows test evidence before declaring MVP-03C complete.

No implementation is considered complete until the exact committed source has passed the owner-run test selection.