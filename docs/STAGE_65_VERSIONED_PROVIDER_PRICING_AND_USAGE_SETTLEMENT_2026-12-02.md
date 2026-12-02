# Stage 65 — Versioned provider pricing and immutable VND usage settlement (2026-12-02)

## Objective

Close the cost-accounting gap between a one-shot provider reservation and the immutable usage receipt returned by the first provider adapter. No provider request may obtain a credential or consume its one-attempt capability until an owner-confirmed model price schedule and USD/VND conversion snapshot have been bound to the exact reservation.

## Implemented

### Owner-confirmed, versioned price schedules

- Added `src/ai_company/provider_pricing.py` with `ProviderModelPricingLedger`.
- No model prices or FX rates are seeded. Each new schedule requires explicit `owner_confirmed=True`, an audit actor, a reason, an official provider HTTPS pricing source, and a separate HTTPS FX source.
- Prices are exact decimal strings in USD per million tokens for:
  - ordinary input tokens;
  - cached input tokens;
  - 30-minute cache-write tokens;
  - 12-hour cache-write tokens;
  - output tokens.
- The schedule also snapshots VND per USD. The system does not fetch FX rates or silently substitute a current exchange rate.
- Schedule versions increment for each provider/model pair. Schedules and pricing events are append-only and database-enforced against update/delete.
- External price schedules are supported for OpenAI, Anthropic, Gemini, DeepSeek, Groq and Meta. Local Ollama is not assigned a fictitious external API cost.

### Exact Decimal formula

For an immutable response usage receipt:

[
T_o = T_i - T_c - T_{30} - T_{12}
]

[
C_{USD} =
rac{
T_o R_i + T_c R_c + T_{30} R_{30} + T_{12} R_{12} + T_{out} R_{out}
}{1{,}000{,}000}
]

[
C_{VND} = leftlceil C_{USD} 	imes FX_{VND/USD} ightceil
]

Where:
- (T_i): total input tokens;
- (T_c): cached input tokens;
- (T_{30}), (T_{12}): cache writes with 30-minute and 12-hour lifetimes;
- (T_{out}): output tokens;
- (R_i), (R_c), (R_{30}), (R_{12}), (R_{out}): owner-confirmed USD-per-million rates;
- (FX_{VND/USD}): owner-confirmed VND per USD;
- VND is rounded upward to the next whole đồng using `Decimal` and `ROUND_CEILING`, never binary floats.

The formula counts cache writes exactly once; the two cache-write categories must add up to the provider's cache-write token total and must not exceed total input tokens.

### Conservative reservation ceiling

- Before credentials or provider attempt, a price schedule can be bound only while the VND reservation is still held and neither one-time marker has been consumed.
- The ceiling quote prices all reserved input tokens at the highest applicable input/cache-write rate, plus the output ceiling at the output rate.
- The ceiling must exactly equal the VND amount already bound to the one-shot owner approval and budget reservation. A shortfall or overestimate is rejected; the owner must create a fresh approval/reservation instead of mutating an approved amount.
- The binding stores the full exact rate/FX/source/version snapshot and VND ceiling. The snapshot and reservation's `pricing_schedule_id` are immutable.
- Credential claim and provider-attempt start now independently recheck that a valid owner-confirmed immutable pricing snapshot exists and matches provider, model, price version and approved VND ceiling inside their write transactions.
- The keyring broker performs a preliminary no-secret-read check for the same binding.

### Detailed usage receipt and automatic settlement

- Expanded immutable response usage metadata in the provider reservation:
  - total input tokens;
  - cached input tokens;
  - cache-write token counts split by 30-minute and 12-hour lifetime;
  - output tokens;
  - response ID.
- Updated the OpenAI Responses adapter to require the detailed usage fields, validate cache-write class totals and total-token reconciliation, and fail closed if the detailed cache-write breakdown is missing or inconsistent.
- Updated `ProviderDispatchExecutionService` to require the owner-confirmed pricing ledger. After an immutable provider receipt is recorded, it calculates the cost from the exact reservation-bound price snapshot and settles the existing VND budget reservation.
- The returned execution receipt now includes settled VND cost and `metering_pending=False`.
- If price binding, receipt persistence or deterministic cost settlement fails after a provider request, the reservation remains held/uncertain for owner reconciliation; no automatic retry or release is performed.

### Owner-only API

Added authenticated, no-store owner endpoints:
- `GET /v1/owner/provider-pricing/schedules` — list known immutable schedules.
- `POST /v1/owner/provider-pricing/schedules` — create a new owner-confirmed provider/model price version and FX snapshot.
- `POST /v1/owner/provider-pricing/quote` — calculate a worst-case VND ceiling without spending.
- `POST /v1/owner/provider-pricing/reservations/{reservation_id}/bind` — bind an exact price snapshot to an already-reserved request if the ceiling matches exactly.

All endpoint responses use `Cache-Control: no-store, max-age=0` and `Pragma: no-cache`. These endpoints do not enable the provider runtime.

## Deliberate non-capabilities

- No provider pricing is pre-seeded or guessed; owner confirmation is required for every model/version and FX snapshot.
- No live provider request or charge was performed in tests.
- No real price feed or FX service is queried by the application. Source URLs are recorded for owner audit; their actual terms and values require manual review.
- The owner price-source flag is an attestation, not independent verification of provider contract, tax, invoice or account billing controls.
- The adapter and execution service still are not wired to FastAPI routes or a supervised worker; network execution remains disabled by default and the app remains `DEMO_MODE=true`.
- Token receipt and price formula correctness does not independently reconcile an invoice from the vendor account. A later billing-reconciliation step is required before claiming accounting-grade financial verification.
- A provider timeout after send remains uncertain and held; the system does not retry or release automatically.

## Validation — synchronized Stage 65 source/test head

Validated integrated source/test head: `80fad5987ce7da52f90d90317119d0322bbe45a8`.

- GitHub Actions [CI run 46966151973](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46966151973) completed successfully.
- Python 3.11: **863 passed**, 1 non-failing Starlette/httpx TestClient deprecation warning.
- Python 3.12: **863 passed**, 1 non-failing Starlette/httpx TestClient deprecation warning.
- Both matrix jobs completed dependency installation, `python -m compileall -q src tests` and the full repository `pytest -q` suite.
- GitHub Actions [CodeQL run 46966138079](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46966138079) completed successfully for Python, Actions and JavaScript/TypeScript.
- The integrated migration test verifies existing Stage 64 databases gain cached-token/pricing columns with fail-closed defaults, preserve earlier source/policy/credential/attempt fields, and enforce detailed receipt and pricing-schedule immutability.
- Formula tests cover ordinary, cached, 30-minute cache-write, 12-hour cache-write and output pricing; exact Decimal arithmetic; USD/VND conversion; worst-case quote and upward whole-VND rounding.
- The end-to-end fake-provider test proves the exact owner-bound price snapshot is used to calculate actual usage and settle the existing VND reservation, even after a newer pricing version is created.
- Tests use an injected in-memory SDK-compatible client only. No DNS lookup, provider HTTP call, real keyring credential retrieval or paid usage occurred.

## Next small stages

1. Add verified provider-billing receipt reconciliation and a policy for overages, taxes, credits, rounding and invoice currency before claiming accounting-grade settlement.
2. Add supervised worker integration for the source-bound coordinator, keyring broker, one-attempt OpenAI adapter and price ledger, keeping `DEMO_MODE=true` and network off by default.
3. Add explicit owner runtime enablement after price schedule, keyring credential, provider policy, daily/monthly budget and operational limits all pass.
4. Add independent reviewer task/result handling and artifact verification without exposing tools or external action authority to model outputs.

## Current state

- Prerequisite PRs #113–#122 have been merged into `main`.
- PR #123 (Stage 62), PR #124 (Stage 63) and PR #125 (Stage 64) remain separate open drafts; their validated source and safeguards are integrated into this branch with a normal two-parent merge commit. No force-push or history rewrite was used.
- PR #126 remains an open draft. Its integrated source/test head `80fad5987ce7da52f90d90317119d0322bbe45a8` is synchronized with current `main`, passes both full Python suites (**863 passed** each), and passes CodeQL.
- No real provider connection, API credential retrieval, paid inference, deployment, sale, revenue or payout is claimed. Price/usage settlement was validated using an injected fake provider response only.

## Official references

- OpenAI model pricing: https://developers.openai.com/api/docs/pricing
- OpenAI prompt caching and exact cached/cache-write usage formula: https://developers.openai.com/api/docs/guides/prompt-caching
- OpenAI Python SDK Responses usage fields: https://github.com/openai/openai-python/blob/main/src/openai/types/responses/response_usage.py
