# Stage 89 — agent-authenticated, default-off OpenAI execution gate

**Date:** 3 December 2026  
**Dependency:** Stage 88 owner-approved provider reservation API  
**Status:** draft implementation; exact-head Python 3.11/3.12 CI passed  
**Endpoint:** `POST /v1/agent/provider-dispatch/reservations/{reservation_id}/execute`  
**Authentication:** enabled agent credential, loopback peer only  
**Provider:** OpenAI Responses API only  
**Default:** disabled; no keyring is instantiated and no SDK client is created while disabled

## Objective

Stage 88 made it possible for the owner to reserve an exact source-bound provider request against a one-shot approval and VND budget. Stage 89 adds a separate agent-authenticated route that can perform the one permitted OpenAI attempt for the agent assigned to that reservation.

The route does not accept a prompt, model name, agent ID, token limit, price or approval from the caller. Those values are already fixed in the immutable run and reservation.

## Independent execution gates

Before any keyring or provider SDK object is constructed, the API requires all of the following:

1. `OPENAI_AGENT_DISPATCH_ENABLED=true` in local API configuration. The default is `false`. This is a dedicated capability switch; enabling it does not make the rest of the application live.
2. The ordinary application may remain in `DEMO_MODE=true`. This endpoint is a separately enabled, narrow exception; other legacy orchestrator routes remain in demo mode. The feature flag is required in addition to every per-reservation control.
3. Global owner attestations `LIVE_PROVIDER_BILLING_LIMITS_CONFIRMED=true` and `LIVE_DATA_SHARING_REVIEW_CONFIRMED=true`.
4. A valid enabled agent credential from the dedicated agent credential ledger. The existing dependency restricts these credentials to loopback peers.
5. An existing reservation for provider `openai`, owned by the authenticated agent, with status `reserved` and no prior credential or provider-attempt marker.
6. A current owner-confirmed immutable pricing binding for that exact reservation.

After these preliminary checks, `ProviderDispatchExecutionService` revalidates the source-bound run, agent profile, exact one-shot owner grant, approval fingerprint, VND budget hold, policy and pricing. It then asks the approved OS keyring for the provider credential, consumes the reservation's one-time credential marker, atomically claims the only provider attempt and invokes the Responses adapter with SDK retries disabled.

## Credential and retry behavior

- Provider credentials are retrieved only through `KeyringSecretStore` and an approved operating-system credential backend.
- There is no environment-variable, plaintext-file or database fallback.
- The credential value is never returned by the endpoint, logged, or included in an error response.
- A reservation may issue its credential only once and may start only one provider attempt.
- An ambiguous timeout or provider-side outcome is marked uncertain and the VND budget remains held. The endpoint returns a generic instruction not to retry.
- A process interruption after credential handoff does not permit fetching the key again.
- Exact owner approval is consumed when the reservation is created; a reservation cannot be fabricated from a normal task or an enabled provider policy alone.

## Endpoint response

On confirmed success, the endpoint returns the response ID, model identity, generated text, provider usage counts, actual VND settlement and metering status. It sets `Cache-Control: no-store` and `Pragma: no-cache`. The response does not contain the API key.

The response reports `provider_request_sent=true`, `provider_dispatch_enabled=true`, `execution_enabled=false` (code execution remains disabled) and `automatic_retry_enabled=false`.

## Deliberate limits

- The endpoint supports OpenAI only. Other providers remain unsupported by this local execution route.
- The endpoint does not alter owner policy, create approvals, raise budgets, bind prices or transition work-item/run status.
- It does not write generated text to repository files, execute generated code, run tests, open a PR, publish, contact a buyer or transfer money.
- It does not make the normal agent worker invoke the provider automatically yet. That worker integration and source-artifact/reviewer handoff are a separate Stage 90.
- CI tests use a fake execution service. They do not contact OpenAI, read a real local keyring, or spend API credits.
- The feature flag remains disabled by default and is not being enabled in this PR.

## Validation requirements

Tests must prove default-off behavior occurs before keyring/service construction; demo mode and missing global attestations block; only the assigned agent may execute; wrong provider, non-reserved, consumed and unpriced reservations are rejected; a fake successful receipt is returned without exposing a credential; and uncertain provider errors are sanitized with no automatic retry.

A passing test suite validates code paths only. It does not attest owner billing choices, data retention settings, a working Windows Credential Manager, a live OpenAI account or production deployment.


### Demo-mode isolation

The existing application can remain in `DEMO_MODE=true`; the legacy business-orchestration gateway stays simulated. Only the agent-authenticated reservation endpoint checks the separate `OPENAI_AGENT_DISPATCH_ENABLED` flag and then runs through the exact owner approval, VND budget, price binding, keyring and one-shot execution gates. This exception does not remove or weaken the existing live-mode readiness guard for other application workflows.


## Reconciliation failure-path hardening

The execution service now supplies the required `ApprovalExecutor` whenever it records an uncertain dispatch. The policy ledger verifies the linked VND reservation before transitioning the dispatch to `uncertain`. This applies to an ambiguous provider attempt, provider-receipt persistence failure, and deterministic VND settlement failure.

Three regression cases exercise those separate failure paths. They verify that the dispatch is marked `uncertain`, the one-time credential and attempt markers remain consumed, and the linked VND budget remains held. No automatic retry is permitted.

## Latest exact-head validation

Latest Stage 89 branch head: `9bf1e95511c020ca4e6642cee599d278dd2dcbf4`.

- CI push run [#1825](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47047390083) passed on that exact commit.
- Python 3.11: **1,173 passed**, 1 non-failing Starlette/httpx TestClient deprecation warning.
- Python 3.12: **1,173 passed**, 1 non-failing Starlette/httpx TestClient deprecation warning.
- Both jobs completed dependency installation, `python -m compileall -q src tests`, and the full repository `pytest -q` suite.
- The three additional tests cover provider-outcome uncertainty, receipt-persistence failure, and VND-settlement failure.
- No CodeQL run or Cloudflare Pages result was confirmed for this exact commit; neither is claimed here.
- Tests use fake provider execution and in-memory/fake OS keyring implementations. No real keyring was accessed, no OpenAI request was sent, and no API credits were spent.


## Stage 88 ancestry synchronization and exact-head validation

After Stage 88 PR #161 merged to `main` at `7fbbb7074c940b7a8bac75709238cb0fa92ecca6`, the Stage 89 branch was synchronized by normal two-parent merge commit `05bc4705c8aec0b400df0a72515deef0a0b93afe`.

- First parent: previous Stage 89 branch head `23ce2df1a0828f9d3d27fea35434747a0221c473`.
- Second parent: merged Stage 88/main commit `7fbbb7074c940b7a8bac75709238cb0fa92ecca6`.
- The only textual conflict was `docs/PROJECT_STATE.md`; the newer Stage 89 checkpoint was retained and later refreshed. The updated Stage 88 runbook was integrated. The source/test tree preserved the Stage 89 implementation plus merged Stage 88 history.
- PR #162 has now been retargeted to `main` at `7fbbb7074c940b7a8bac75709238cb0fa92ecca6`. Its comparison is 9 commits ahead, 0 behind, with that merge commit as its merge base; GitHub reports the PR mergeable.

Exact synchronized-head CI passed on commit `05bc4705c8aec0b400df0a72515deef0a0b93afe`:

- Push run [#1848](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47049035273): Python 3.11 **1,173 passed**, Python 3.12 **1,173 passed**.
- Pull-request run [#1849](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47049043094): Python 3.11 **1,173 passed**, Python 3.12 **1,173 passed**.
- All four jobs completed dependency installation, `python -m compileall -q src tests`, and full `pytest -q`. Each job reported one non-failing Starlette/httpx TestClient deprecation warning.
- Cloudflare Pages passed for a branch preview on this exact head; this is not a production deployment.
- No CodeQL run was returned for this exact Stage 89 head; separate CodeQL validation is not claimed.
- The feature remains default-off. No real OS keyring was accessed, no OpenAI request was sent, and no API credits were spent.
- PR #162 remains open and draft. Separate owner approval is required before merge or any live provider use.


## Latest main-based PR validation

After Stage 88 merged, PR #162 was retargeted from the Stage 88 feature branch to `main` at `7fbbb7074c940b7a8bac75709238cb0fa92ecca6`. Latest validated branch head before this checkpoint-only follow-up is `7d46ed8206ff2ca33b827f9cc22f45256237a58e`; the PR compared 10 commits ahead and 0 behind with main.

- Push CI run [#1852](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47049683999) passed: Python 3.11 **1,173 passed**, Python 3.12 **1,173 passed**.
- Pull-request CI run [#1853](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47049689231) passed: Python 3.11 **1,173 passed**, Python 3.12 **1,173 passed**.
- CodeQL workflow run [#64](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47049683893) passed Actions, Python, and JavaScript/TypeScript analysis. GitHub reported no new alerts in code changed by this pull request.
- Cloudflare Pages reported success for the PR branch preview. It is not proof of a production release.
- The feature remains default-off. The tests used fake provider execution and keyring implementations; no real OS keyring was accessed, no OpenAI request was sent, and no API credits were spent.
- PR #162 remains open and draft. This validation does not authorize merging it or enabling paid execution.
