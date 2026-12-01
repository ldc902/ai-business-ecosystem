# MVP-03D — bounded provider connectivity design

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Status:** MVP-03D.1 no-network preview is owner-validated (43 passed, 1 non-failing Starlette/httpx warning in 3.01 seconds). MVP-03D.2.1 isolated execution service and audit ledger are owner-validated on Windows/Python 3.12 (43 passed, 1 non-failing warning in 4.74 seconds). MVP-03D.2.2 owner-only execution and audit-inspection API is owner-validated (204 passed, 0 failed, 1 non-failing warning in 71.54 seconds). MVP-03D.2.3 canary-scoped reasoning-effort guard is owner-validated (53 passed, 0 failed in 2.94 seconds). MVP-03D.4A static validation passed (PowerShell parse and 12/12 checks); the owner then started the local API with `gpt-6-luna` and completed the seven-route loopback GET review (7/7 HTTP 200). Credential presence and route configuration are confirmed locally; this does not prove provider authentication or model entitlement. The fresh preview remains blocked by zero rate cards, zero of 11 spend scopes, no exact data-sharing grant, missing billing/retention attestations, and the disabled canary flag. Server shutdown/environment restoration remains pending. No live provider request or paid usage has occurred.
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
7. **Explicit owner action:** the owner-admin POST that starts the canary is the final, visible, one-call authorization. In addition to owner authentication and the exact phrase, the request must echo the model, rate-card ID and conservative maximum reservation shown by a freshly rebuilt preview. Any mismatch blocks before data-share authorization or adapter entry. The request must be idempotent and audited; replay cannot create a second provider dispatch.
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
- At MVP-03D.1, the preview returned `execution_implemented=false` and `execution_available=false` because no execution route existed. MVP-03D.2.2 adds that separate owner-only route; the current preview reports implementation status and derives `execution_available` from the dedicated flag and all current local blockers. It still always reports `provider_calls_enabled=false` and `network_probe_performed=false` because a GET preview never invokes the provider. The direct POST requires separate owner authorization.

Implementation paths for MVP-03D.1: `src/ai_company/provider_canary.py`, `src/ai_company/config.py`, `src/ai_company/api.py`, and `.env.example`. Focused tests are in `tests/test_provider_canary_preflight.py`. The pinned Windows/.venv validation helper is `scripts/validate_mvp_03d_1.ps1`. The first owner run reported 42 passed and 1 failed in 3.85 seconds because the test fixture attempted `.isoformat()` on the deliberate malformed timestamp string before the assertion. The fixture and validator pin were corrected, and the owner reran the exact pinned selection successfully: **43 passed, 1 non-failing Starlette/httpx TestClient deprecation warning in 3.01 seconds**. No real provider request was made.

## MVP-03D.2.2 implementation and owner validation

The owner-only route and inspection API are committed and owner-validated on Windows/Python 3.12. The corrected pinned run completed **204 passed, 0 failed, with 1 non-failing Starlette/httpx TestClient deprecation warning in 71.54 seconds**.

- `POST /v1/owner/providers/openai-canary/execute` accepts only a strict request containing a unique idempotency key, the configured model, the current rate-card ID, the conservative maximum reservation in integer micro-USD, and the exact `AUTHORIZE_ONE_OPENAI_CANARY_CALL` phrase.
- The route rebuilds the no-network preview immediately before calling the execution service. It rejects stale model/rate-card/cost confirmations before creating an execution claim.
- The preview calculates the maximum reservation with the exact helper functions used by the spend ledger: prompt-token ceiling, conservative maximum input/cache-write rate, fixed 32-token output ceiling, and integer micro-USD rounding.
- Immediately after reservation creation, the service reads the persisted reservation through the spend-admin view and compares the exact rate-card ID and reserved maximum against the owner-confirmed values. A mismatch is cancelled only while still provably unsent, before consuming the data-sharing grant or entering the provider adapter.
- The canary ledger permits only one active or unresolved run at a time. Events have SQLite no-update/no-delete triggers.
- Owner-only run-list, run-detail and per-run event routes return bounded metadata only; prompt text, model response bodies and credentials are not stored or returned.

Paths: `src/ai_company/api.py`, `src/ai_company/provider_canary.py`, `src/ai_company/provider_canary_execution.py`, `tests/test_provider_canary_api.py`, and the updated execution/preflight tests. The pinned validator is `scripts/validate_mvp_03d_2_2.ps1`, which downloads 17 source/test files from commit `7ca6dc2bb53d64b9d1bdb5e7279ad3b686de819b`. Its validator commit is `30be9fa726127867cba7ecc551e4542ca42ca44d`.

The first owner-run Windows/Python attempt produced 203 passed and 1 failed in 40.15 seconds. The failing API test had a fake reservation missing the required `max_cost_micro_usd` field; the fixture was corrected in the pinned source revision above. The corrected owner rerun passed **204 tests, 0 failed, with 1 non-failing Starlette/httpx TestClient deprecation warning in 71.54 seconds**. The selected tests use fake provider transports and local fake ledgers. No live provider call, external provider request, or paid usage has occurred.

## MVP-03D.2.3 — canary-scoped reasoning-effort guard

The implementation and focused tests are committed and owner-validated on Windows/Python 3.12: **53 passed, 0 failed in 2.94 seconds**. The first owner run returned 52 passed and 1 failed in 3.74 seconds; the canary integration failure showed that SpendGuardedProvider discarded reasoning_effort during both request reconstruction steps. The shared wrapper was corrected to preserve the validated field at both points. The successful rerun used fake clients/providers only; no live OpenAI request or paid usage occurred.

- GenerationRequest.reasoning_effort is optional and validated. Its default is None, so ordinary business and development requests keep their previous request shape.
- The OpenAI-compatible adapter forwards an explicit effort only to OpenAI. DeepSeek/Groq reject an effort override before constructing/sending a request.
- The fixed canary adds reasoning_effort="none" only if its configured model is exactly gpt-6-luna. A different configured model leaves the field unset.
- SpendGuardedProvider preserves reasoning_effort in both its policy-validation snapshot and final outbound GenerationRequest. Its existing trusted client-request-ID replacement remains unchanged.
- Tests cover explicit Chat Completions forwarding, ordinary-request omission, rejection for non-OpenAI adapters, invalid effort values, Luna canary selection, and the alternate-model no-override path.

Changed files: src/ai_company/llm/contracts.py, src/ai_company/llm/spend.py, src/ai_company/providers.py, src/ai_company/provider_canary_execution.py, tests/test_openai_compatible_chat_provider.py, and tests/test_provider_canary_execution.py. The corrected pinned validator scripts/validate_mvp_03d_2_3.ps1 downloads all six files from source commit 63e91c60df2666c609a05da85ecd189702f2cdb2; validator commit bcbf3becff41e5c01e6fe27d7730264add6a8097. The owner reran it successfully: 53 passed, 0 failed in 2.94 seconds on Windows/Python 3.12. No live provider request, provider-spend action, .env change, model selection, or canary-flag change occurred.

## MVP-03D.4A — process-scoped owner credential startup helper

The Windows PowerShell launcher `scripts/start_mvp_03d_4_local_review.ps1` is implemented, committed and owner-run on Windows.

- The owner passed an explicit `-Model "gpt-6-luna"` argument after selecting that model for the fixed canary only.
- The launcher used hidden `Read-Host -AsSecureString` input and started Uvicorn on `127.0.0.1:8000`. The supplied terminal output showed the safety overrides `DEMO_MODE=true`, `EMBEDDED_WORKER_ENABLED=false`, and `PROVIDER_CONNECTIVITY_CANARY_ENABLED=false`.
- The separate reviewer completed all seven loopback GET routes with HTTP 200. Its fresh preview reports the model and credential as configured/present and the official OpenAI endpoint as matching. These are configuration-presence checks only; no OpenAI authentication or model entitlement has yet been proven.
- The review confirmed no provider request, no network probe, no spend reservation, no data-sharing grant mutation, and no environment/database mutation by the helper. The canary remains unavailable and its feature flag remains off.
- The process-scoped key handling remains a local convenience, not an OS secret vault. The first terminal must still be stopped with Ctrl+C; only then can restoration of the prior PowerShell process environment be observed.

Source commit: `e5e0e6171d6d47d6e5e18ad71e428b3da616ac2b`. The zero-secret PowerShell syntax/safety validator is committed at `dcdd8642d49f7115d9536876d15ca91a92d452d7`; it parses the pinned launcher and verifies source-level invariants without invoking it. Owner-run Windows validation passed the PowerShell syntax parse and all 12 of 12 source-level safety checks. Owner runtime and seven-route read-only review evidence is recorded in [MVP-03D.4A report](MVP_03D_4A_PROCESS_SCOPED_OPENAI_LOCAL_REVIEW_LAUNCHER_2026-12-01.md). This increment is not proof of provider connectivity or paid-canary authorization.

## MVP-03D.3 owner-run result

The owner completed the launcher startup and GET-only review on 1 December 2026. All seven loopback GET endpoints returned HTTP 200. The fresh OpenAI preview reports:

- Model: `gpt-6-luna`; credential configured: `true` (presence only, not a successful provider authentication).
- Official endpoint: `https://api.openai.com/v1`; endpoint match: `true`.
- `DEMO_MODE=true`; provider calls disabled; no network probe performed; canary flag disabled.
- Execution implementation exists, but `execution_available=false` and `ready_for_owner_review=false`.
- Zero current exact rate cards; zero of 11 required spend scopes configured; zero unresolved reservations; zero matching active exact-payload grants.
- Both owner attestations remain false: provider billing limits and data-sharing/retention review.
- The reviewer reports that it used GET only, sent no provider request, created no reservation, changed no grant, and modified neither the environment nor database.

The broad readiness inventory shows OpenAI configured by local route settings, but DeepSeek and Groq still lack credentials/model routes, and Anthropic and Google Gemini are not registered. Credential/model presence does not establish that OpenAI will accept a request or that this account has model access.

Readiness is therefore blocked by missing application and owner-side controls—not by a provider request failure, because no provider request was attempted. Preserve the default-off flag and global live-mode lock. The next step is to complete the account billing and data-retention review, then prepare the exact reviewed rate card, all 11 spend scopes, owner attestations, and the one-use grant. Do not send the execution POST as part of that setup step. Stop the local server with Ctrl+C; process-environment restoration remains unverified until shutdown completes.

## First-canary model selection — confirmed by owner

The owner selected `gpt-6-luna` for the one-call text canary only—not as the default model for ecosystem agent roles. OpenAI's current official model documentation describes it as an efficient model for focused, high-volume tasks, lists `gpt-6-luna`, supports Chat Completions, and publishes Standard rates of $0.10/1M input, $0.01/1M cached input, $0.125/1M 30-minute cache writes, and $0.50/1M output. The pricing table also distinguishes the 12-hour cache-write rate ($0.25/1M); record the applicable cache-write duration in the owner-reviewed rate card.

Project adapter inspection confirms that OpenAI requests use `/v1/chat/completions`, `max_completion_tokens`, and `service_tier="default"`; GPT-6 Luna lists Chat Completions as supported. The acknowledgement request uses no tools or function calling.

### Owner review: provider billing and data retention

OpenAI's current API data-control documentation says API data is not used to train or improve models by default. Its default abuse-monitoring logs may nevertheless include prompts, responses and derived metadata and are retained for up to 30 days, subject to stated exceptions. The data-controls table lists `/v1/chat/completions` application-state retention as none, subject to exceptions and the documented endpoint limitations. This is not a claim that the account has Zero Data Retention or Modified Abuse Monitoring. The owner must review the actual organization's eligibility and settings before attesting.

OpenAI's project-management documentation distinguishes a monthly spend limit from an enforced hard limit: a limit can monitor spend without stopping requests unless enforcement is enabled, and enforcement is not instantaneous, so recorded spending can slightly exceed the configured amount. The owner must inspect both the applicable organization and project settings and report whether a hard limit is enabled. These provider-side controls are distinct from the ecosystem's 11 application reservation scopes.

Official references: [OpenAI API data controls](https://developers.openai.com/api/docs/guides/your-data), [API project spend limits](https://help.openai.com/en/articles/9186755-managing-projects-in-the-api-platform).

The current fixed-payload estimator gives an input ceiling of 468 tokens (212 prompt bytes + 256 overhead) and 32 output tokens. At a conservative $0.25/1M 12-hour cache-write input rate and $0.50/1M output rate, the projected reserve is **133 micro-USD ($0.000133)**. A suggested canary-only cap is 1,000 micro-USD ($0.001) at each required scope; this is a proposal, not a configured limit or spend approval. The exact grant should be one-use.

GPT-6 Luna supports `reasoning_effort="none"`. MVP-03D.2.3 now implements this override only for the fixed canary when the exact configured model is `gpt-6-luna`; ordinary requests default to no override, and other provider adapters reject the parameter. The focused owner-run tests passed: 53 passed, 0 failed in 2.94 seconds on Windows/Python 3.12 using fake clients/providers only. The owner selected this model and supplied it to the local launcher; exact rate/grant/limit records are still absent. Keep the live flag off.
Official references: [model page](https://developers.openai.com/api/docs/models/gpt-6-luna), [pricing](https://developers.openai.com/api/docs/pricing), [Chat Completions request reference](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create), and [reasoning guide](https://developers.openai.com/api/docs/guides/reasoning).

## MVP-03D.3 read-only owner readiness review

A loopback-only PowerShell helper, `scripts/review_mvp_03d_3.ps1`, is committed. It prompts locally for the separate owner-admin key using hidden input and issues only seven GET requests to the local API: canary preview, broad provider readiness, rate cards, spend limits, spend summary, unresolved reservations, and exact data-sharing grants. It rejects non-loopback hosts and non-HTTP schemes. The helper does not read or edit `.env`, mutate the SQLite ledgers, create a reservation, change a grant, or invoke a provider. The owner ran the helper on 1 December 2026 and all seven GET routes returned HTTP 200. Its readiness result remains blocked by missing rate cards, spend scopes, grant and attestations, as recorded above.

For the owner-run review, start the local API with `DEMO_MODE=true` and `EMBEDDED_WORKER_ENABLED=false`, then run the helper from a second PowerShell window. The complete pinned command and safety boundary are in [the MVP-03D.3 report](MVP_03D_3_READ_ONLY_OWNER_READINESS_REVIEW_2026-12-01.md). The output is evidence for reviewing actual local model/route, official rate-card validity and reservation, configured application spend scopes, unresolved reservations, exact grant, and attestation/flag state. Application spend limits do not prove provider-side billing caps; those and provider retention terms still require separate owner verification.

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
- provider-side billing/spend controls (including whether an enforced hard limit is active) and data-retention terms, which application code cannot independently verify; provider-side hard-limit enforcement is not necessarily instantaneous;
- the exact fixed prompt preview and its one-use data-sharing grant;
- the local canary feature flag.

A successful preflight is not permission to spend. The owner must explicitly approve the actual one-call canary before it is executed. No provider call, secret readout, rate-card guess, external data share, or paid usage is part of this design increment.

## Implementation sequence

1. **MVP-03D.1 — complete and owner-validated.** The owner-only no-network preview, fixed prompt/hash, 11 spend-scope checks, exact grant/rate-card validation, default-off feature flag, and pinned Windows test helper are committed. Final owner-run Windows/Python result: **43 passed, 1 non-failing warning in 3.01 seconds**. The first run's fixture bug was corrected before this successful run. The actual provider-call path remains absent and disabled.
2. **MVP-03D.2.1 — complete and owner-validated.** The isolated internal service and durable audit ledger passed **43 tests, 1 non-failing Starlette/httpx warning in 4.74 seconds** on Windows/Python 3.12. No execution API was included in that increment.
3. **MVP-03D.2.2 — owner-only API implemented and owner-validated.** The direct POST rebuilds local preflight, requires owner-admin authentication, exact model, exact rate-card ID, exact maximum reservation in micro-USD, the one-call phrase, and a bounded idempotency key. It reads back the actual spend reservation and cancels before grant consumption/dispatch if rate-card identity or reserved cost differs. Owner-only GET routes expose run and immutable event history. Owner-run Windows/Python result: **204 passed, 1 non-failing warning in 71.54 seconds**.
4. **MVP-03D.2.3 — canary reasoning-effort guard implemented and owner-validated.** Only the exact gpt-6-luna canary request sets reasoning_effort="none"; ordinary requests omit the field and non-OpenAI adapters reject it. The pinned Windows/Python 3.12 run passed 53 tests with no failures.
5. **MVP-03D.3/4A — owner-run local review complete; owner control review remains.** The launcher started successfully and all seven read-only GETs returned HTTP 200. Verify the provider-account hard spend control and applicable retention settings, then add only owner-reviewed rate-card/scopes/attestations/exact grant while keeping the canary flag off.
6. **MVP-03D.4 — one paid OpenAI canary.** Only after the owner explicitly authorizes the precise model, rate-card revision and maximum reservation in a direct POST. Capture actual usage, request ID, settled cost and reconciliation evidence.
7. Prove a second provider separately after the OpenAI canary is validated. Do not claim cross-provider federation before each required provider has passed its own bounded test.

## Explicit non-goals

MVP-03D does not unlock business-council live mode, enable autonomous provider calls, enable worker dispatch, run model-generated code, provision external accounts, publish anything, or claim production deployment. Real OCI security acceptance remains a separate execution gate.
