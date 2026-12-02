# Stage 62 — Source-bound provider dispatch intents (2026-12-02)

## Objective

Close the source/identity/input binding gap between the agent run ledger and paid provider reservations. Before a provider request can even become eligible for reservation, prove that it belongs to a currently running task assigned to the authenticated agent, that the agent registry snapshot is unchanged, that the task contract is intact, and that the exact model input is privacy-screened and fingerprinted.

## Implemented

- Added `src/ai_company/provider_dispatch_intent.py` with `ProviderDispatchCoordinator`.
- A dispatch intent can be prepared only from a real `running` run in `AgentRunLedger`. Planned, cancelled, failed, foreign-agent and missing runs are rejected.
- The authenticated/assigned agent must still be enabled; current registry version, role, provider, model and adapter version must match the immutable run snapshot.
- Reuses `AgentModelRequest.from_started_run` to re-verify the full source SHA, canonical task-contract SHA-256, path allowlist and output-token ceiling.
- Screens the task objective, acceptance criteria, dependencies and path scope with the existing conservative PII/secret detector. A public-information label cannot override detected emails, phone numbers, credentials, account numbers, identity numbers or payment-card patterns.
- Requires explicit per-intent `provider_sharing_consent=True` and only permits `public_business_information` in this stage.
- Computes a SHA-256 over the exact immutable adapter input envelope, including run/correlation IDs, agent ID and registry version, role, provider/model/adapter version, source branch/SHA, task-contract hash, full contract snapshot and output-token ceiling.
- The one-shot owner approval payload now binds correlation ID, agent registry version/role, adapter version, source branch/SHA, task-contract SHA-256, model-input SHA-256, consent, data class, token ceilings, estimated VND cost and policy version.
- The provider reservation ledger stores those source/input identity fields as immutable columns. Existing Stage 61 reservation tables are upgraded with an idempotent migration; legacy rows are not promoted into source-bound reservations.
- Added owner-only `POST /v1/owner/provider-dispatch/intents/preview`. It returns the exact approval target/payload/hash and required one-shot financial approval metadata with no-store headers. The preview does not consume an approval, reserve money or dispatch a model.
- The internal coordinator can re-prepare and revalidate a run immediately before creating the exact one-shot approval + VND reservation. It does not invoke an adapter or send a network request.
- Added eleven focused tests for source binding, agent/profile version gates, PII/secret rejection, explicit consent, policy change, task/input hash changes, approval non-replay across different tasks, and owner-only non-executing preview.

## Owner approval workflow supported by the stage

1. An owner previews an exact intent for an already-running assigned agent task.
2. The API returns the provider/model target and canonical request payload/fingerprint, with source and input hashes.
3. The owner can create an exact one-use `call_ai_provider` financial approval through the existing owner approval API, with VND amount ceiling and expiry.
4. The eventual local runtime must re-prepare the same running task and call the source-bound coordinator. A changed source, agent profile, task contract, input envelope, data class, consent, token ceiling or policy version causes rejection.
5. The coordinator may create a durable one-shot VND reservation. This still does not invoke a provider; model dispatch is a later, separately gated stage.

## Deliberate non-capabilities

- No real provider SDK, live model adapter, external network call or inference is enabled.
- No provider API key or secret is read, requested or stored.
- No raw task prompt is stored in the provider reservation ledger; the ledger stores hashes and source metadata. The intent-preview response contains only the task-contract fingerprint and approval metadata, not the task text.
- The common-pattern privacy scanner is conservative but not a complete PII classifier. Owner classification and consent are still required, and arbitrary confidential/sensitive data is not eligible.
- No reservation automatically starts work, calls a provider, executes code, writes to GitHub, deploys, publishes, contacts buyers or spends funds beyond the explicit VND reservation already described in Stage 61.
- No uncertain outcome is retried or released automatically.

## Validation — synchronized PR head

Validated integrated code/test head: `9b04f1a6313708ad2c13e2150eac42b22918cc87`.

- GitHub Actions [CI run 46959904116](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46959904116) completed successfully.
- Python 3.11: **786 passed**, 1 non-failing Starlette/httpx TestClient deprecation warning.
- Python 3.12: **786 passed**, 1 non-failing Starlette/httpx TestClient deprecation warning.
- Both jobs completed dependency installation, `python -m compileall -q src tests`, and the full `pytest -q` suite.
- GitHub Actions [CodeQL run 46959884816](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46959884816) completed successfully for the Actions, Python and JavaScript/TypeScript analysis jobs.
- All 17 Stage 61 provider-reservation regression tests remain present. The Stage 62 source-binding tests and migration test also pass within the full suite.
- The migration test starts from a Stage 61 schema containing `policy_version` and `request_sha256`, confirms both remain unchanged, verifies legacy source-binding fields receive empty/zero defaults, and proves the new source metadata is immutable.
- The integrated version preserves Stage 61 exact budget-identity verification, in-transaction policy-version recheck, ambiguous/lost-response recovery and settlement/release checks.

## Next small stages

1. Add a secure local provider credential interface with explicit credential-free tests; keep secrets outside GitHub, run records, messages and LLM prompts.
2. Add provider-specific token pricing/metering and daily/monthly token quotas, plus durable reconciliation of provider receipts before any adapter is enabled.
3. Implement exactly one real provider adapter behind the source-bound intent, one-shot grant and VND-reservation gate. Keep it disabled until the owner completes secure account connection and billing/data-sharing review.
4. Add independent reviewer execution, artifact verification and explicit success/rejection transitions.
5. Add supervised worker lifecycle and authenticated TLS/broker transport for remote vendor agents as separate stages.

## Current state

- Prerequisite PRs #113–#122 have been merged into `main`.
- This branch was synchronized with the current `main` commit `0fe6f7078014ad0e30aa3034384ab5a7e117a7d8` using a normal two-parent merge commit; no force push or history rewrite was used.
- The integrated PR head `9b04f1a6313708ad2c13e2150eac42b22918cc87` passed the full Python 3.11 and 3.12 suites (**786 passed** each) and the CodeQL workflow.
- PR #123 remains a draft pending owner review. The current stage is still credential-free and non-dispatching: no live inference, autonomous background worker, public deployment, sale, revenue or payout is claimed.
