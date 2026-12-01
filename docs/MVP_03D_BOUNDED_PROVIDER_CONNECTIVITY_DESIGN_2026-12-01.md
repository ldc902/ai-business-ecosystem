# MVP-03D — bounded provider connectivity design

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Status:** MVP-03D.1 no-network preview is owner-validated (43 passed, 1 non-failing Starlette/httpx warning in 3.01 seconds). MVP-03D.2.1 isolated execution service and audit ledger are owner-validated on Windows/Python 3.12 (43 passed, 1 non-failing warning in 4.74 seconds). MVP-03D.2.2 owner-only API wiring is now in progress. No paid/live call has been made; the default-off feature flag and separate one-call authorization gate remain required.  
**Predecessor:** MVP-03C authenticated local agent messaging is owner-validated, including recipient acknowledgement: **90 passed, 1 non-failing Starlette/httpx TestClient deprecation warning in 18.09 seconds**.

## Goal

Prove that the ecosystem can make one deliberately bounded, owner-initiated model-provider request, record its actual usage and cost, and settle the spend reservation correctly. The first canary targets **OpenAI only**, matching the owner's stated provider preference and the currently registered OpenAI adapter/data-sharing API path.

This is a provider-connectivity test, not activation of the multi-agent business council. It must not dispatch queued tasks, start agents, alter role routing, or turn on autonomous provider calls.

## Source-backed current capabilities

- `OpenAICompatibleChatProvider` supports the official OpenAI HTTPS endpoint, rejects arbitrary base URLs, enforces the configured model identifier, sets OpenAI service tier to `default`, and configures the SDK with `max_retries=0`.
- `SpendGuardedProvider` already implements the required ordering: validate and screen the exact request; create a hard spend reservation; consume an exact task/provider/model/payload data-sharing grant; atomically claim the single dispatch; call the provider; normalize actual usage; and settle the reservation.
- After a dispatch claim, an ambiguous network failure must remain unresolved for owner reconciliation. Automatic retry or release is unsafe because the provider may already have received or billed the request.
- Owner APIs already exist for reviewed model rate cards, application spend limits, spend reconciliation, exact-payload data-sharing grants, and read-only readiness inventory.
- The exact-payload grant request model currently accepts `provider="openai"`; DeepSeek/Groq routes exist in the shared adapter family, but should not be treated as approved for this first canary.
- Global business-council live mode remains hard-locked in `validate_live_mode_readiness`. That lock is intentional and must remain.

## Proposed canary boundary

Add a separate owner-only, one-call OpenAI canary path. It must be distinct from normal business-council and worker execution.

1. **Default off:** introduce a dedicated `PROVIDER_CONNECTIVITY_CANARY_ENABLED` flag defaulting to false. Keep `DEMO_MODE=true`; do not remove or weaken the existing global live-mode lock.
2. **Owner initiated:** only a direct owner-admin request may execute the canary. No worker, scheduler, agent message, or queued task may invoke it.
3. **Fixed purpose:** use a small, fixed, non-sensitive connectivity prompt and a strict output-token ceiling. The preview must expose the exact provider, model, task identifier, system/user prompt pair, payload byte count and SHA-256 hash before any grant or provider call.
4. **Exact route:** accept only the configured OpenAI model and the official OpenAI endpoint. Do not accept arbitrary base URLs, arbitrary models, caller-selected providers, or arbitrary tools.
5. **Spend before send:** reuse `ProviderSpendExecutor` and `SpendGuardedProvider`. Require exactly one current owner-reviewed rate card for the model; applicable global/project per-call, daily and monthly limits; provider/model daily and monthly limits; a positive task-specific per-task limit; no unresolved reservations; and sufficient budget under every applicable scope.
6. **Exact data permission:** require a current one-use (or explicitly bounded) owner grant for the exact task, provider, model and prompt hash, with a payload-byte ceiling and expiry. A grant does not itself authorize paid usage.
7. **Explicit owner action:** the owner-admin POST that starts the canary is the final, visible, one-call authorization. The request must be idempotent and audited. A repeated request must not create a second provider dispatch.
8. **Single attempt:** no retry after the durable dispatch claim. Enforce a small fixed output-token ceiling and short bounded timeout. Any ambiguous post-dispatch failure stays unresolved and blocks subsequent attempts until owner reconciliation.
9. **Evidence:** record provider/model, owner actor, task/canary ID, exact payload hash, rate-card identity, reservation identity, one-time dispatch claim, provider request ID when available, normalized token usage, settled cost, elapsed time, and final outcome. Never record API keys or raw prompt content in logs/audit events.
10. **No side effects:** return a bounded connectivity result only. Do not enqueue work, publish, send messages to third parties, or modify product repositories.

The dedicated canary must fail closed if the feature flag is off, owner authentication fails, OpenAI credentials/model are not configured, the route is not exactly allowlisted, any spend/data-sharing gate is missing, a reservation is unresolved, or the request would exceed any applicable limit.

## MVP-03D.1 implementation

The first increment adds a read-only owner preflight at `GET /v1/owner/providers/openai-canary/preview`.

- The response contains a fixed non-sensitive system/user prompt pair, exact SHA-256 payload fingerprint, byte count, task identifier, and 32-token output ceiling.
- The route is protected by the existing owner-admin bearer dependency and sends `Cache-Control: no-store`, `Pragma: no-cache`, and `Vary: Authorization`.
- The preflight checks the configured OpenAI credential by presence only, exact official endpoint, exact configured model, exactly one current reviewed official-domain rate card, all 11 required spend-limit scopes, unresolved reservations, exact active data-sharing grant, owner billing/data-retention attestations, and the dedicated feature flag.
- `PROVIDER_CONNECTIVITY_CANARY_ENABLED` is loaded as a separate setting and defaults to `false`; `.env.example` documents that default.
- No provider client is constructed or called by the preview. It does not reserve spend, consume a grant, enable normal business-council live mode, or enable a worker.
- The preview always returns `provider_calls_enabled=false`, `network_probe_performed=false`, `execution_implemented=false`, and `execution_available=false`. A feature flag alone cannot turn on execution; MVP-03D.1 contains no execution endpoint.

Implementation paths: `src/ai_company/provider_canary.py`, `src/ai_company/config.py`, `src/ai_company/api.py`, and `.env.example`. Focused tests are in `tests/test_provider_canary_preflight.py`. The pinned Windows/.venv validation helper is `scripts/validate_mvp_03d_1.ps1`. The first owner run reported 42 passed and 1 failed in 3.85 seconds because the test fixture attempted `.isoformat()` on the deliberate malformed timestamp string before the assertion. The fixture and validator pin were corrected, and the owner reran the exact pinned selection successfully: **43 passed, 1 non-failing Starlette/httpx TestClient deprecation warning in 3.01 seconds**. No real provider request was made.

## Acceptance criteria

- Unit and API tests use a fake provider transport; the test suite performs zero real provider requests and incurs zero provider spend.
- The flag defaults off and the application starts in demo mode with no provider network activity.
- Owner-only authentication and loopback/HTTPS restrictions are enforced.
- The preview returns the exact payload hash and never exposes a credential.
- A missing, expired, revoked, mismatched, or exhausted exact-payload grant blocks before adapter entry and releases only a reservation proven unsent.
- Missing/expired/duplicate rate cards, missing limits, exhausted budgets, paused spend, and unresolved reservations block before provider dispatch.
- Exactly one durable dispatch claim can reach the adapter for a canary ID; replay cannot create a second call.
- A successful response validates the exact model and service tier, normalizes usage, and settles the reservation.
- A failure after dispatch is not automatically retried or released; it remains visible in the reconciliation queue.
- The canary does not change `DEMO_MODE`, business role routes, worker execution, or the hard live-mode lock.
- Owner-run Windows/Python validation passes against the exact committed source before any live call is considered.

## Owner-side prerequisites before a paid canary

The implementation must first expose a no-network readiness preview. The owner then needs to review and deliberately configure:

- the exact OpenAI model already configured locally (no API key is requested in chat);
- its current official pricing, entered as a versioned rate card with a source URL and review reference;
- application reservation caps at global/project/provider/model/task scopes;
- provider-side billing/spend controls and data-retention terms, which application code cannot independently verify;
- the exact fixed prompt preview and its one-use data-sharing grant;
- the local canary feature flag.

A successful preflight is not permission to spend. The owner must explicitly approve the actual one-call canary before it is executed. No provider call, secret readout, rate-card guess, external data share, or paid usage is part of this design increment.

## Implementation sequence

1. **MVP-03D.1 — complete and owner-validated.** The owner-only no-network preview, fixed prompt/hash, 11 spend-scope checks, exact grant/rate-card validation, default-off feature flag, and pinned Windows test helper are committed. Final owner-run Windows/Python result: **43 passed, 1 non-failing warning in 3.01 seconds**. The first run's fixture bug was corrected before this successful run. The actual provider-call path remains absent and disabled.
2. **MVP-03D.2.1 — execution service and audit ledger implemented; owner validation pending.** The internal service uses the fixed prompt, exact official OpenAI route/model, separate default-off flag, DEMO_MODE=true, existing spend/data-sharing guards, unique idempotency claim, append-only audit and usage settlement. Tests inject fake provider/spend/data-sharing implementations. No owner API route is included yet.
3. **MVP-03D.2.2 — owner-only API integration, after 03D.2.1 validation.** Add a direct owner-admin POST execution endpoint plus safe run/event inspection routes. Rebuild the no-network preflight immediately before execution; never expose an arbitrary prompt, model, provider or endpoint.
4. **MVP-03D.3 — owner-run live readiness review.** Verify exact local route readiness, official pricing review, spend scopes, billing/privacy attestations and grant matching without network access.
5. **MVP-03D.4 — one paid OpenAI canary.** Only after the owner explicitly approves the precise call. Capture usage, request ID, cost and reconciliation evidence.
5. Prove a second provider separately after the OpenAI canary is validated. Do not claim cross-provider federation before each required provider has passed its own bounded test.

## Explicit non-goals

MVP-03D does not unlock business-council live mode, enable autonomous provider calls, enable worker dispatch, run model-generated code, provision external accounts, publish anything, or claim production deployment. Real OCI security acceptance remains a separate execution gate.
