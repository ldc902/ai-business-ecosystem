# Stage 88 — owner-approved provider reservation API

**Date:** 3 December 2026  
**Dependency:** PR #160 (selective local runtime integration and current provider-dispatch stack)  
**Status:** reviewed implementation; latest exact-head CI passed; PR remains draft and unmerged  
**Endpoint:** `POST /v1/owner/provider-dispatch/reservations`  
**Authentication:** separate owner-admin bearer key  
**Execution:** reservation only; no credential retrieval and no network request

## Objective

The provider-dispatch stack already has a non-executing intent preview, exact one-shot owner approval checks, policy eligibility, and a VND budget reservation ledger. However, the owner-authenticated API exposed the preview and audit routes without exposing the coordinator's reservation operation. Stage 88 fills that API gap.

## Owner workflow

1. Start a source-bound agent run and ensure it is in the `running` state.
2. Configure a default-deny provider policy with the exact provider/model/agent allowlists, token ceilings and owner billing/data-sharing attestations.
3. Call `POST /v1/owner/provider-dispatch/intents/preview` to receive the exact approval payload and SHA-256 request fingerprint.
4. Create an exact one-shot `call_ai_provider` financial approval using that payload fingerprint, exact `provider:model` target, VND maximum amount and a short expiry. Configure both daily and monthly VND budget limits.
5. Call the new reservation endpoint with the run ID, data class, explicit sharing-consent flag, token ceilings, estimated VND amount, approval ID and idempotency key.
6. The server derives the assigned agent identity from the immutable source-bound run record. The request cannot substitute another agent ID.
7. The coordinator recomputes the full source/contract/model-input fingerprint and atomically reserves the matching VND budget. A mismatch, expired/multi-use approval, denied policy, missing budget or changed agent snapshot is rejected.
8. Separately bind an owner-confirmed immutable pricing schedule to the reservation. The price schedule must match provider/model and the exact worst-case VND reservation amount.

## Request shape

```json
{
  "run_id": "<source-bound running agent run UUID>",
  "data_classification": "public_business_information",
  "provider_sharing_consent": true,
  "requested_input_tokens": 20000,
  "requested_output_tokens": 1000,
  "estimated_cost_vnd_minor": 2500,
  "approval_id": "<exact one-shot owner approval UUID>",
  "idempotency_key": "provider-run-reserve-001"
}
```

Only the owner-authenticated control plane can call this route. The actor recorded in the reservation is read from server-configured `OWNER_APPROVER_ID`; it is not accepted from the request. The API reads the assigned `agent_id` from the source-bound run ledger; the request cannot override it.

## Trust and execution boundary

- The route only calls `ProviderDispatchCoordinator.reserve`; it does not invoke `ProviderDispatchExecutionService`.
- The route does not instantiate a keyring, retrieve an API key, create a provider SDK client or send a network request.
- The response explicitly returns `credential_handoff_enabled=false`, `provider_request_sent=false`, `provider_dispatch_enabled=false` and `execution_enabled=false`.
- A `reserved` status means a one-shot approval and VND budget hold are in place. It is not a successful model call and it is not a charge.
- A request with the same idempotency key is subject to the existing ledger replay/conflict rules.
- Any ambiguous provider outcome must continue to be held and reconciled manually; no retry or budget release is added here.
- Live network execution remains a separate engineering stage and owner-authorized action. This PR does not enable it.

## Validation scope

Focused API tests verify separate owner authentication, server-derived agent identity, no-cache headers, missing-run rejection, sanitized approval/budget errors, strict consent typing, rejection of unknown fields and the explicit no-execution response. Existing coordinator and dispatch-ledger suites continue to cover exact approval fingerprints, one-shot use, pricing/budget binding, idempotency, settlement and uncertain outcomes.

A passing CI run validates this code in the repository test environment only. It does not validate real keyring availability, a live provider account, billing configuration, data-retention settings, or a real paid model call.


## Exact-head validation

Validated code/test head: `98a2d110bd7805950f5988d031cdea38740de063`.

GitHub Actions CI run [#1800](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47038702544) passed on the exact PR head:

- Python 3.11: **1,162 passed**, 1 non-failing Starlette/httpx TestClient deprecation warning.
- Python 3.12: **1,162 passed**, 1 non-failing Starlette/httpx TestClient deprecation warning.
- Both jobs completed dependency installation, `python -m compileall -q src tests`, and the full repository `pytest -q` suite.
- The earlier push run #1797 exposed an over-restrictive approval UUID schema; the model now accepts the repository's established canonical UUID format and the two affected route tests pass.
- Cloudflare Pages reported success for the branch preview only; this is not production deployment.
- No CodeQL run was returned for this stacked PR head. Do not represent this stage as separately CodeQL-validated until an applicable analysis is run.
- No approval was created, no budget was reserved against a real provider account, no credential was fetched, and no external model request was sent.

## Additional privacy-screening robustness fix

A fresh full-suite rerun exposed a low-probability false positive: a digit-only run inside a canonical UUID could resemble a Vietnamese phone number. The scanner now excludes phone-number matches only when the entire match is contained inside a canonical UUID. Real phone numbers adjacent to the UUID remain detected. The regression test uses a deterministic UUID with a phone-like hex substring and also checks a real phone number beside it.


## Post-Stage-87 integration and current base

PR #160 was merged to `main` at `09f0f89bb1840e9fbda6ffde2ed43ecf6724689f`. PR #161 was retargeted from the former Stage-87 integration branch to `main`; its feature head remains unchanged at `f056791f1a36ac161e1ce4dda5ca247a2eb9152e`.

The exact feature-head CI run [#1804](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47039328301) passed Python 3.11 and 3.12 with **1,163 tests passed per version**. This run was performed before the base retarget; the PR head and its source tree did not change, and the newly selected main base contains the same merged Stage-87 tree. PR #161 remains draft. No separate CodeQL run was returned for this exact head.

The Stage 88 API remains reservation-only. This integration and its tests did not create an owner approval, reserve actual VND budget, retrieve a provider credential, call a provider, or spend credits. The owner's explicit merge approval for PR #160 does not extend to PR #161 or live provider usage.


## Branch ancestry synchronization

After PR #160 merged, the Stage 88 branch was synchronized with the new `main` by merge commit `64a318185a5dcd439e62a84cbb615de91ca4ca06`. Its first parent is the prior Stage 88 head `28d6a42b44618b0a3744886e31648045dbba6b8a`; its second parent is main merge SHA `09f0f89bb1840e9fbda6ffde2ed43ecf6724689f`. The merge tree preserves the reviewed Stage 88 API/privacy implementation and reconciles the project checkpoint. PR #161 is now 7 commits ahead of main and 0 behind; it remains draft.

Fresh CI run [#1833](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47046178936) is running on the synchronized merge head. The corresponding CodeQL analysis and Cloudflare branch-preview checks have also started; do not reuse the earlier #1804 result as evidence for this merge commit. No owner reservation or paid provider execution was performed during synchronization.


## Latest synchronized-head validation

The ancestry-synchronized code/checkpoint head `c619641cb25648b566fadc3bdc7d0e48a24295d3` passed GitHub Actions CI run [#47046298484](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47046298484):

- Python 3.11: **1,163 passed, 1 warning** (existing Starlette/httpx TestClient deprecation).
- Python 3.12: **1,163 passed, 1 warning** (same non-failing deprecation warning).
- Dependency installation, source compilation, and the full test suite completed successfully on both versions.

CodeQL run [#47046292565](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47046292565) completed successfully for Python, GitHub Actions, and JavaScript/TypeScript analyses. Cloudflare Pages reported **Deployed successfully** for the PR branch preview at `https://3f80f3d3.seller-screening-research.pages.dev`; this is preview evidence only, not a main-branch production deployment.

The PR remains draft and unmerged. No owner approval grant was created, no real VND budget was reserved, no provider key was retrieved, no paid model request was made, and no buyer/publication/financial action occurred. A subsequent checkpoint-only commit will create a new head and require its own exact-head re-verification before any merge decision.


## Merge and post-merge validation

PR #161 was merged after explicit owner authorization on 3 December 2026.

- Merge commit: `7fbbb7074c940b7a8bac75709238cb0fa92ecca6`; this is the new `main` head at the time of this record.
- Main push CI run [#1847](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47048690203) passed on the exact merge commit: Python 3.11 **1,163 passed** and Python 3.12 **1,163 passed**, each with one non-failing Starlette/httpx TestClient deprecation warning.
- Main CodeQL workflow run [#63](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47048688612) passed GitHub Actions, Python, and JavaScript/TypeScript analysis.
- The Cloudflare Pages check on the merge commit reported **Deployed successfully**. The surfaced details page did not establish a canonical production hostname or identify the public deployment environment; do not infer either.
- Build-wheel and attest-wheel checks also completed successfully on the merge revision.
- The merge added the Stage 88 owner-authenticated reservation API. It did not create an actual VND budget hold, retrieve provider credentials, send a provider request, enable paid execution, or make an API-credit charge.

PR #161 is closed as merged. This supersedes earlier statements in this runbook that it was still a draft or awaiting merge approval. The Stage 89 branch must now be synchronized with this merged history through an ordinary two-parent merge commit before PR #162 can be considered for integration.
