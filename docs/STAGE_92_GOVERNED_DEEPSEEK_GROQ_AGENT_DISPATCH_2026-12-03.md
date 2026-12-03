# Stage 92 — Governed DeepSeek/Groq agent-dispatch extension

**Date:** 3 December 2026  
**Repository:** `ldc902/ai-business-ecosystem`  
**Merge:** PR [#175](https://github.com/ldc902/ai-business-ecosystem/pull/175), commit `acc84b4461e084668c9429b047acc85cf9b9c6d0`.

## Objective

Extend the existing source-bound, owner-approved, VND-reserved provider execution path from OpenAI to DeepSeek and Groq without bypassing the credential broker or introducing a second spending ledger.

## Delivered

- Default-off configuration switches: `DEEPSEEK_AGENT_DISPATCH_ENABLED=false`, `GROQ_AGENT_DISPATCH_ENABLED=false`; OpenAI remains default-off.
- Fixed-base-URL OpenAI-compatible Chat Completions adapter for DeepSeek and Groq.
- Exact request-body SHA-256 verification against the broker-issued lease; one-shot attempt permit; no SDK retries, streaming, tools or caller-selected endpoints.
- Provider response identity, one-choice final-text, token-ceiling and usage checks, including DeepSeek prompt-cache hit/miss and Groq cached-token normalization.
- Provider-neutral execution service using the existing source-bound owner approval, VND reservation, OS keyring broker, durable attempt marker, immutable rate-card snapshot, provider receipt and VND settlement.
- FastAPI lookup/execute routes and local AgentRuntimeClient support for exact reviewed provider/version pairs.
- Absolute `DEMO_MODE=true` network barrier, including when dispatch flags and attestations are mistakenly true.

## Validation evidence

- PR-head CI [47116428693](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47116428693): all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs passed; each reported **1,390 passed, 1 skipped, 2 warnings**.
- PR-head CodeQL [47116420138](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47116420138): Python, Actions and JavaScript/TypeScript all passed.
- Cloudflare Pages PR preview passed.
- Post-merge CodeQL [47117422557](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47117422557): 3/3 passed.
- Post-merge main CI [47117424611](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47117424611): still in progress at checkpoint creation; it must be rechecked against exact main SHA `acc84b4461e084668c9429b047acc85cf9b9c6d0`.

## Security and operating limits

- All provider switches default off and all provider network dispatch is rejected in demo mode.
- Keys continue to be retrieved only through the existing approved OS keyring and one-time credential broker. This stage used fake keyring/provider clients in tests; no real key was read and no provider API call was made.
- No provider pricing schedules were seeded or bound. No actual provider billing account, hard cap, balance/auto-recharge state or invoice has been inspected/reconciled.
- The API's `KeyringSecretStore` runs in the API process, not in the local AgentRuntimeClient process. A cloud-hosted Railway API cannot access the owner's desktop OS keyring. No cloud secret manager is connected; do not work around this with plaintext or unreviewed environment-variable secrets.
- The DeepSeek complete path has a deterministic fake-client reservation-to-settlement test. Groq has adapter-level offline tests; full Groq broker-to-settlement integration remains a follow-up.
- The council's `BusinessOrchestrator`, `CouncilReviewTaskHandler` and supervised `WorkerService` still use the demo-only legacy `LLMGateway`. The global `DEMO_MODE=false` readiness gate remains blocked by `governed_provider_dispatch_runtime_not_integrated`.
- Railway patch `132629c2-08a3-4416-808e-ff9f57cb6e7d` is still staged (25 changes), including a staged API service and 500 MB volume. It has not been accepted or deployed. No recurring Railway cost has been authorized.
- The GitHub repository has no rulesets configured; main remains unprotected.

## Next dependency-ordered steps

1. Complete and record post-merge main CI for the exact merge commit.
2. Bind council and durable worker roles to source-bound agent runs and reuse the existing provider coordinator, reservation, credential broker, executor and pricing ledger.
3. Add full Groq reservation/receipt/VND settlement coverage and model-specific owner-confirmed price schedules. Reject unknown or unpriced usage.
4. Verify provider-side hard spending limits in the actual accounts, including scope, reset cadence, lag/overage and auto-top-up status; reconcile a low-cost, explicitly approved pilot against provider usage/invoices before any recurring paid workflow.
5. Keep `DEMO_MODE=true` and all provider flags false until direct API and queued worker paths share the fully tested controls.
6. Continue Railway readiness separately: supported resource caps, owner-approved workspace compute limit/alert, staged plan review, explicit recurring-cost approval, production auth/readiness, persistent SQLite and tested backup/restore.
