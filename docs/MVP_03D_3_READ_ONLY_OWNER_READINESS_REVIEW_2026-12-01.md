# MVP-03D.3 — read-only owner readiness review

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Status:** read-only review helper committed; owner-run local review pending. No provider request or paid usage is authorized by this stage.  
**Predecessor:** MVP-03D.2.2 owner-only API and audit inspection passed the pinned Windows/Python 3.12 selection: **204 passed, 0 failed, 1 non-failing Starlette/httpx deprecation warning in 71.54 seconds**.

## Purpose

Collect the actual local OpenAI canary readiness state from the running API without sending a request to OpenAI, changing a spend limit, creating/revoking a data-sharing grant, changing a feature flag, or creating a spend reservation.

The helper is `scripts/review_mvp_03d_3.ps1`. It is deliberately restricted to HTTP over a loopback address (`localhost`, `127.0.0.1`, or `::1`) and issues only GET requests. It asks for `OWNER_ADMIN_API_KEY` with hidden input, uses the value only to form the local bearer header, does not print it, frees the temporary unmanaged conversion buffer, and drops its in-process references on exit; the key never enters the JSON output.

The helper collects:

1. `GET /v1/owner/providers/openai-canary/preview` — exact configured model/endpoint state, credential-presence boolean (never the value), reviewed card identity, estimated maximum reservation, 11 required spend scopes, unresolved reservations, exact-grant readiness, attestations, feature flag and blockers.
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

## Acceptance criteria

MVP-03D.3 is accepted only after the owner-run output confirms the expected local provider/model and official route, exactly one current reviewed rate card, sensible reservation cap, all required scopes, zero unresolved reservations, one active exact-payload grant with remaining use, and the recorded billing/privacy attestations. The owner also reviews the actual provider-side billing cap and retention terms separately.

A blocked preview is not a failed review: it is the evidence needed to identify which local prerequisites remain missing. Keep the canary flag default-off until the owner has reviewed the report and separately decided whether to authorize the later paid call.
