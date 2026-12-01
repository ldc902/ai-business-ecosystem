# MVP-03C.2 — loopback-authenticated agent message submission

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Status:** implementation and focused owner-run Windows/Python validation complete: **74 passed, 1 non-failing Starlette/httpx TestClient deprecation warning in 16.14 seconds** on 1 December 2026.  
**Predecessor:** [MVP-03C.1 credential lifecycle](MVP_03C_1_AGENT_CREDENTIAL_LIFECYCLE_2026-12-01.md) — **64 passed, 1 non-failing Starlette/httpx TestClient deprecation warning in 11.66 seconds** on 1 December 2026.

## Scope delivered

This increment adds the first agent-authenticated message submission endpoint. It uses the owner-provisioned credential ledger from MVP-03C.1 and the typed message ledger from MVP-03B. It does not yet implement inbox retrieval or recipient acknowledgement.

### Authentication and transport boundary

- `POST /v1/agent/messages` requires a bearer token issued for a registered agent.
- The server checks the direct peer address and rejects every non-loopback connection, including HTTPS requests from non-loopback peers.
- The synthetic `testclient` peer is accepted only outside production for Starlette's in-process test client. No forwarded-IP header is trusted.
- Unknown, malformed, missing, or revoked credentials return HTTP 401. Non-loopback peers return HTTP 403.
- Agent identity is resolved from the validated credential. The submit request model has no `sender_agent_id` field and rejects extra fields, preventing body-supplied identity spoofing.
- The ordinary application API key and owner-admin key are not accepted as agent credentials.

### Message submission

- Existing exact typed payload validation and sensitive-content screening run before persistence.
- A sender cannot address itself.
- Each agent's client idempotency key is scoped server-side by hashing the authenticated agent ID and submitted key. Replays from the same agent return the original message; conflicting content returns HTTP 409; two agents may independently use the same client key.
- Audit actor is derived from authenticated agent identity, never from the request body.
- Responses set `Cache-Control: no-store` and `Pragma: no-cache`.
- The message is durably recorded with status `recorded`. `delivery_enabled` and `execution_enabled` remain `false`: this endpoint does not yet expose recipient inbox delivery or execute tasks.

## Source changes

- API implementation: `src/ai_company/api.py`, committed in `7629a5bdac51957e717948fb7c87a292b7738492`.
- Ten focused transport API tests: `tests/test_agent_transport_api.py`, committed in `a90de6c48bcb1c51189cf57861eb6b8e04d34894`.
- Pinned Windows validation helper: `scripts/validate_mvp_03c_2.ps1`, committed in `8f24623ced5a7b9737c847b6bca0646982cc2468`. It downloads ten pinned files from `a90de6c48bcb1c51189cf57861eb6b8e04d34894`, backs up existing targets under the Windows temporary directory, and runs the focused regression selection through the existing `.venv`.

## Focused test coverage

Ten new tests cover:
1. token-derived sender identity and record-only response flags;
2. missing and invalid bearer credentials;
3. immediate rejection after credential revocation;
4. rejection of client-supplied sender identity;
5. idempotency-key isolation between different authenticated senders;
6. same-sender replay and conflicting-content behavior;
7. self-message rejection;
8. non-loopback peer rejection;
9. rejection of the ordinary application API key;
10. sensitive-payload rejection before persistence.

The pinned selection includes the prior 64-case MVP-03C.1/MVP-03B regression set plus these ten transport tests. The owner ran it from the Windows ZIP-extracted project folder with the existing `.venv`: **74 passed, 1 non-failing Starlette/httpx TestClient deprecation warning in 16.14 seconds**. No hosted Actions or paid services were used. This closes the focused MVP-03C.2 owner-run validation.

## Explicit limitations

MVP-03C.2 does **not**:
- expose authenticated recipient inbox retrieval;
- append delivery-attempt events or implement at-least-once redelivery;
- let recipients acknowledge messages;
- start workers, dispatch tasks, or execute code;
- call OpenAI, DeepSeek, Groq, Anthropic, Gemini, or other providers;
- enable external network access or hosted infrastructure.

The next increment is the transactional recipient inbox and audited delivery-attempt path, followed by recipient-only acknowledgement. Both remain disabled until implementation and owner-run tests pass.
