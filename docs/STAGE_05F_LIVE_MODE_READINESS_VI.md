# Stage 05F — Fail-closed live-mode readiness

**Status:** implementation on branch `stage-05f-live-mode-readiness-gate`; CI is the merge gate. Live mode remains disabled unless every readiness condition passes.

## Readiness conditions

When `DEMO_MODE=true`, startup remains on the no-provider-network path. Live mode (`DEMO_MODE=false`) is rejected during API lifespan startup and standalone worker construction unless:

1. `APP_API_KEY` has at least 32 non-control characters. This is mandatory in development as well as production whenever provider calls are enabled.
2. Every required council role (`research`, `strategy`, `critic`, `executive`) routes to a provider with both an API key and model ID.
3. At least two distinct configured provider routes are used. Provider identifiers are counted; model lineage is not independently verified.
4. `LIVE_PROVIDER_BILLING_LIMITS_CONFIRMED=true` has been explicitly set by the operator after configuring provider-account caps and alerts.
5. `LIVE_DATA_SHARING_REVIEW_CONFIRMED=true` has been explicitly set after reviewing the intended provider data sharing, retention terms and applicable agreements.

The attestation flags default to false and use strict boolean parsing. Unknown values fail settings loading. These flags are operator attestations only: code cannot independently verify provider dashboards, billing limits, alerts, data-processing terms or whether a human review was adequate.

## Enforcement

- FastAPI checks live readiness before entering its serving lifespan or starting the optional embedded worker.
- Standalone `WorkerService` checks readiness before it creates or opens the queue database.
- The protected `GET /v1/runtime/status` response includes `live_mode_readiness` but never returns provider keys or secrets.
- `ProviderConfig.configured` rejects whitespace-only API keys and model IDs.
- Existing request-level public-data classification, strict provider-sharing consent and common-pattern privacy screening remain in force.
- Demo mode remains a no-network/no-billing switch.

This does not test provider connectivity, verify model lineage, impose provider account spending limits, replace legal/privacy review, or authorize external writes. No external publishing, account creation, messaging, financial transaction or bank-transfer handler is added.

## Safe activation sequence

1. Keep `DEMO_MODE=true` and both attestation flags false during ordinary development.
2. Configure a strong `APP_API_KEY` and provider credentials/model IDs as secret environment variables.
3. Configure and independently inspect spend caps and alerts in each provider account.
4. Review provider data handling, retention and contractual terms for the exact public-business-information scope.
5. Only after steps 3 and 4, set both attestation flags true.
6. Confirm authenticated `GET /v1/runtime/status` reports `live_mode_readiness.ready=true`.
7. Start with one controlled, low-budget provider request; check the recorded provider, model and token usage.

Never put API keys in Git, issue comments, model prompts, or ordinary project documents.
