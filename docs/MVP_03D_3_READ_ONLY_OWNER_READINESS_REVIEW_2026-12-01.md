# MVP-03D.3 — read-only owner readiness review

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Status:** owner-run read-only review completed on 1 December 2026. All seven GET requests succeeded. The local OpenAI canary preflight is **blocked by missing configuration and owner-side prerequisites**; MVP-03D.3 readiness acceptance remains pending. No provider request or paid usage occurred.  
**Predecessor:** MVP-03D.2.2 owner-only API and audit inspection passed the pinned Windows/Python 3.12 selection: **204 passed, 0 failed, 1 non-failing Starlette/httpx deprecation warning in 71.54 seconds**.

## Purpose

Collect the actual local OpenAI canary readiness state from the running API without sending a request to OpenAI, changing a spend limit, creating/revoking a data-sharing grant, changing a feature flag, or creating a spend reservation.

The helper is `scripts/review_mvp_03d_3.ps1`. It is deliberately restricted to HTTP over a loopback address (`localhost`, `127.0.0.1`, or `::1`) and issues only GET requests. It asks for `OWNER_ADMIN_API_KEY` with hidden input, uses the value only to form the local bearer header, does not print it, frees the temporary unmanaged conversion buffer, and drops its in-process references on exit; the key never enters the JSON output.

The helper collects:

1. `GET /v1/owner/providers/openai-canary/preview` — exact configured model/endpoint state, credential-presence boolean (never the value), reviewed card identity, estimated maximum reservation, 9 base required canary scopes while no model is configured (11 total once the two model-specific scopes are added), unresolved reservations, exact-grant readiness, attestations, feature flag and blockers.
2. `GET /v1/owner/providers/readiness` — broader provider adapter and local governance inventory.
3. `GET /v1/owner/provider-spend/rate-cards?limit=1000` — reviewed rates, source URL, review reference, validity window and card identity.
4. `GET /v1/owner/provider-spend/limits` — configured application reservation limits and scopes.
5. `GET /v1/owner/provider-spend/summary` — locally recorded spend/usage summary.
6. `GET /v1/owner/provider-spend/reservations/unresolved?limit=1000` — unresolved reservations requiring reconciliation.
7. `GET /v1/owner/provider-data-sharing/grants?limit=1000` — exact-payload grant metadata and remaining use counts.

All seven handlers are GET-only read paths in the API. The application explicitly distinguishes its own reservation limits from the provider account's billing caps. The owner must separately verify the provider-side billing cap and data-retention terms; the local attestation flags are declarations, not independent verification.

## Local execution

First, in a separate PowerShell window, start the API from the project root. These process-local overrides keep demo mode on and the embedded worker off without editing `.env`:

```powershell
$env:PYTHONPATH = "$PWD\src"
$env:DEMO_MODE = "true"
$env:EMBEDDED_WORKER_ENABLED = "false"

& .\.venv\Scripts\python.exe -m uvicorn ai_company.api:app --host 127.0.0.1 --port 8000
```

In a second PowerShell window, from the same project root, download and run the pinned read-only helper:

```powershell
Invoke-WebRequest `
  "https://raw.githubusercontent.com/ldc902/ai-business-ecosystem/401fa3d2bd6761d6c8bdf3ea18aaed3cfe1db8a0/scripts/review_mvp_03d_3.ps1" `
  -OutFile ".\scripts\review_mvp_03d_3.ps1"

& .\scripts\review_mvp_03d_3.ps1
```

The helper defaults to `http://127.0.0.1:8000`. For a different local port, pass `-BaseUrl http://127.0.0.1:<port>`. It rejects non-loopback hosts and non-HTTP schemes. Its output is JSON; inspect the result flags and blocker list, then share the JSON result only. Do not share `.env`, API keys, bearer tokens, or provider secrets.

## Safety boundary

- Methods issued by the helper: **GET only**.
- Provider requests sent by the helper: **none**.
- Spend reservations created by the helper: **none**.
- Data-sharing grants changed by the helper: **none**.
- Environment files or database records changed by the helper: **none**.
- The helper does not enable `PROVIDER_CONNECTIVITY_CANARY_ENABLED`, disable demo mode, or alter the global business-council live-mode lock.
- Do not invoke `POST /v1/owner/providers/openai-canary/execute` during this review. A paid canary is a later, separate stage and still requires a direct owner decision.

## Owner-run result — 1 December 2026

The owner ran the helper against `http://127.0.0.1:8000`. The result timestamp was `2026-12-01T08:12:06.1266730Z`. All seven requested endpoints returned `ok: true`; the helper used GET only and reported no provider request, spend reservation, data-sharing mutation, environment change or database mutation.

### OpenAI canary preview

- Provider: `openai`; official endpoint matches `https://api.openai.com/v1`.
- Model: not configured (`null`); credential presence: `false`. The helper did not disclose or retrieve a credential value.
- `DEMO_MODE=true`; `PROVIDER_CONNECTIVITY_CANARY_ENABLED=false`; `provider_calls_enabled=false`; `network_probe_performed=false`.
- Exact current OpenAI rate cards: **0**. No rate-card ID or estimated reservation is available.
- Preview scope count: **9 base scopes** because no OpenAI model is configured; configured: **0**. All nine currently visible scopes are missing: global per-call/daily/monthly; project per-call/daily/monthly; OpenAI daily/monthly; and task-specific per-task. Once a model is configured, the code adds two model-specific daily/monthly scopes, making the complete required count **11**.
- Unresolved reservations: **0**.
- Matching active exact-payload data-sharing grants: **0**.
- Provider billing-limit attestation: **false**. Data-sharing/retention review attestation: **false**.
- `ready_for_owner_review=false`; `execution_available=false`.

The reported blockers are: OpenAI credential not configured; OpenAI model not configured; exact current model rate card missing; required spend limits missing; exact-payload data-sharing grant missing or unusable; provider billing-limit attestation missing; data-sharing/retention attestation missing; and the canary feature flag disabled.

### Broader provider inventory

The API reports adapter support for OpenAI, DeepSeek and Groq, but no credential or model is configured for any of them, and no business or development route is configured. Anthropic and Google Gemini are reported as not registered provider families. Independent live secondary research is not verified. The business-council live-mode gate remains locked.

### Interpretation

This is a **clean no-network baseline, not a connectivity failure**: the review did not attempt to reach OpenAI. The zero unresolved reservations is positive, but it does not compensate for the missing model, credential, pricing record, spend limits, grant or owner attestations. The read-only review was executed successfully; its readiness acceptance criteria are not met, so MVP-03D.3 remains open.

## Acceptance criteria

MVP-03D.3 is accepted only after the owner-run output confirms the expected local provider/model and official route, exactly one current reviewed rate card, sensible reservation cap, all required scopes, zero unresolved reservations, one active exact-payload grant with remaining use, and the recorded billing/privacy attestations. The owner also reviews the actual provider-side billing cap and retention terms separately.

A blocked preview is not a failed review: it is the evidence needed to identify which local prerequisites remain missing. Keep the canary flag default-off until the owner has reviewed the report and separately decided whether to authorize the later paid call.
