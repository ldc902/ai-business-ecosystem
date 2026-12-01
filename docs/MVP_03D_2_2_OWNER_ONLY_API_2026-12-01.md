# MVP-03D.2.2 — owner-only OpenAI canary API and audit inspection

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Status:** implementation committed and owner-validated on Windows/Python 3.12: **204 passed, 0 failed, 1 non-failing Starlette deprecation warning in 71.54 seconds**. The selected tests use fake provider transports; no live provider request or paid usage occurred.  
**Predecessors:** MVP-03D.1 passed **43 tests, 1 non-failing warning in 3.01 seconds**; MVP-03D.2.1 passed **43 tests, 1 non-failing warning in 4.74 seconds**, both on Windows/Python 3.12.

## Owner-only API surface

All routes below require the separate owner-admin bearer credential and return `Cache-Control: no-store, private`.

- `GET /v1/owner/providers/openai-canary/preview` — rebuilds a read-only local preview. It reports the exact fixed payload hash/size, model, official route, reviewed rate-card identity, spend/data-sharing readiness, and the conservative maximum reservation.
- `POST /v1/owner/providers/openai-canary/execute` — the only path that can initiate the fixed canary. It rebuilds the local preview immediately before execution.
- `GET /v1/owner/providers/openai-canary/runs` — lists bounded run metadata.
- `GET /v1/owner/providers/openai-canary/runs/{run_id}` — reads one safe run projection.
- `GET /v1/owner/providers/openai-canary/runs/{run_id}/events` — reads append-only lifecycle evidence.

The execution body is strict and rejects unknown fields. In addition to an idempotency key and the exact phrase `AUTHORIZE_ONE_OPENAI_CANARY_CALL`, it requires the owner to echo:

1. The exact configured model shown by the fresh preview.
2. The exact reviewed rate-card ID shown by the fresh preview.
3. The exact conservative maximum reservation in integer micro-USD.

The model, rate-card revision, and reservation amount must all still match the freshly rebuilt preview. This is a one-call authorization, not a general provider or business-council enablement.

## Exact reservation binding

The preview uses the same token-ceiling and cost-rounding helpers as the spend ledger:

- Input token ceiling: UTF-8 bytes of the exact fixed system/user prompts plus the spend ledger's fixed prompt-overhead allowance.
- Output token ceiling: exactly 32.
- Conservative input rate: the maximum of the exact OpenAI card's input and cache-write rates.
- Conservative output rate: the exact card's output rate.
- Maximum reservation: the spend ledger's integer micro-USD ceiling calculation.

After the existing spend executor creates a reservation, the canary service reads it back from the spend ledger and compares both the rate-card ID and reserved maximum to the values the owner confirmed. If either differs, it cancels only the reservation that is still provably unsent. It does so before consuming the exact data-sharing grant or entering the provider adapter. A mismatch that cannot be safely cancelled remains visible as requiring reconciliation.

## Execution and failure boundaries

The internal service continues to use the established `SpendGuardedProvider`, `ProviderSpendExecutor`, and `ProviderDataSharingExecutor` controls. It requires the dedicated default-off feature flag, keeps `DEMO_MODE=true`, preserves the global business-council live-mode lock, and accepts only the fixed OpenAI prompt, official endpoint, configured model, one-use payload grant, and 32-token ceiling.

The durable canary ledger now records the confirmed rate card, reserved maximum, grant ID, one dispatch claim, normalized token usage, provider request ID, settled micro-USD cost, acknowledgement result, elapsed time, and safe error/status code. Event history has SQLite no-update/no-delete triggers. Only one active or unresolved canary run may exist at a time; an ambiguous post-dispatch failure blocks a new run until the existing spend reconciliation process resolves it.

No prompts, provider response bodies, API keys, or arbitrary exception strings are stored in this audit ledger or returned by the inspection routes. A non-matching acknowledgement is still settled using the actual usage; it is marked `unexpected_response` and never automatically retried.

## Files and validation

- `src/ai_company/api.py` — strict execution request and owner-only preview/execute/run/event routes.
- `src/ai_company/provider_canary.py` — shared spend-ledger cost estimate and accurate execution-readiness preview.
- `src/ai_company/provider_canary_execution.py` — exact reservation read-back, rate-card/cost binding, single-active-run gate, immutable events and settlement cost.
- `tests/test_provider_canary_api.py` — owner auth, exact phrase, preview rebuild, model/rate-card/cost confirmation, no-store, safe reconciliation response and history access.
- `tests/test_provider_canary_execution.py` — fake provider/spend/data-sharing execution, idempotency, active-run lock, audit immutability, price/cap drift cancellation, settlement and ambiguous-failure handling.
- `tests/test_provider_canary_preflight.py` — fixed preview and exact conservative reservation calculation.
- Existing spend-guard, spend-ledger, data-sharing and provider-readiness regression modules are included in the pinned selection.
- `scripts/validate_mvp_03d_2_2.ps1` — Windows/.venv validator compatible with Git clones and ZIP-extracted project folders.

The validator pins 17 source/test files to commit `7ca6dc2bb53d64b9d1bdb5e7279ad3b686de819b`; the validator itself is committed separately at `30be9fa726127867cba7ecc551e4542ca42ca44d`. It preserves all replaced local files in a Windows temporary backup directory.

Run from the project root in Windows PowerShell:

```powershell
Invoke-WebRequest `
  "https://raw.githubusercontent.com/ldc902/ai-business-ecosystem/30be9fa726127867cba7ecc551e4542ca42ca44d/scripts/validate_mvp_03d_2_2.ps1" `
  -OutFile ".\\scripts\\validate_mvp_03d_2_2.ps1"

& .\\scripts\\validate_mvp_03d_2_2.ps1
```

**First owner-run attempt:** 203 passed and 1 failed in 40.15 seconds. The isolated failure was in `test_unknown_run_is_not_found_and_provider_errors_return_safe_reconciliation_state`: its `SimpleNamespace` fake reservation omitted `max_cost_micro_usd`, a required field on the production `SpendReservation` contract. The fixture was corrected to supply the already-confirmed `1234` micro-USD cap in source commit `7ca6dc2bb53d64b9d1bdb5e7279ad3b686de819b`, and the validator was repinned in commit `30be9fa726127867cba7ecc551e4542ca42ca44d`. **Corrected owner-run Windows/Python 3.12 validation: 204 passed, 0 failed, 1 non-failing Starlette/httpx deprecation warning in 71.54 seconds.** The pinned selection ran against the corrected 17-file source/test set and used fake provider transports/test doubles. No live OpenAI request, external provider request, or paid usage occurred.

## Next gate

With MVP-03D.2.2 owner validation passed, the next gate is a separate, read-only review of the real local preflight, official pricing, budget scopes, provider billing cap, data-retention attestation, exact one-use grant, and flag state. A later paid canary still requires a deliberate owner POST containing the exact model, rate-card ID, reservation maximum and authorization phrase. Do not invoke that POST during validation or without separate explicit owner approval.
