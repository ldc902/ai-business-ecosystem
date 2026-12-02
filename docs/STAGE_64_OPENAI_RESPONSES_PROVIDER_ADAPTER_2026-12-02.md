# Stage 64 — First provider adapter: bounded OpenAI Responses path (2026-12-02)

## Objective

Implement the first real vendor-specific provider adapter against the source-bound, one-shot provider credential boundary built in Stages 61–63. The adapter must consume the exact approved request fingerprint, make at most one network attempt, record immutable usage metadata, and never retry an ambiguous request.

## Implemented

### Exact request binding

- The source-bound coordinator now builds and hashes the exact OpenAI Responses request envelope: model, fixed specialist instructions, exact canonical task input, output-token cap, `store=False` and `stream=False`.
- The canonical request envelope travels only in the in-memory `PreparedProviderDispatch` and broker-issued credential lease; the reservation ledger persists its SHA-256 only.
- The adapter recomputes the SHA-256 immediately before a request and rejects any prompt/body change, unsupported envelope field, model mismatch, instruction mismatch or output-cap mismatch.
- The credential lease now includes the bounded request input and reserved token ceilings, while its `repr` redacts both credential and model input.
- A module-private broker seal prevents accidental construction of a usable credential lease by ordinary application code. A second private one-attempt permit is issued only by the governed execution service after the durable attempt marker has been committed.

### OpenAI Responses adapter

- Added `src/ai_company/openai_responses_adapter.py`.
- Uses `AsyncOpenAI.responses.create` with the exact approved `model`, `instructions`, `input` and `max_output_tokens`.
- Explicitly fixes `store=False`, `stream=False`; no tools, background mode, files, previous response ID, conversation state or streaming.
- Uses SDK `max_retries=0` to avoid automatic duplicate paid calls.
- Uses a bounded timeout (5–120 seconds; default 45 seconds).
- Network execution is disabled by default; callers must explicitly construct the adapter with `network_enabled=True`.
- Accepts only a sealed one-time attempt permit. A direct call with an arbitrary credential string or forged lease is rejected.
- Validates completed response status, response ID, non-empty bounded output text and integer usage counts. Actual input/output tokens may not exceed the owner-approved reservation caps.
- SDK exceptions are converted to sanitized messages so request headers or key material cannot leak into logs/errors.
- OpenAI output text remains in process memory and the returned result object; the reservation database receives only response ID and usage counts.

### One-attempt execution and receipts

- Added permanent `provider_attempt_started` and timestamp fields to provider reservations, with an idempotent migration and database trigger that prevents reset/reuse.
- Added `begin_provider_attempt`, which uses `BEGIN IMMEDIATE` and rechecks that the reservation is held, credential handoff was issued once, the source-bound run is still running, the assigned agent profile remains enabled/current, the provider policy/version/allowlists remain valid, the exact owner grant remains active/one-shot/unexpired, and the VND budget remains held. It commits the one-attempt marker before any network call.
- Added `record_provider_response`, which stores only the response ID and actual input/output tokens. A database trigger makes the receipt immutable. Replays of the exact same receipt are idempotent; a different receipt is rejected.
- `ProviderDispatchExecutionService` sequences the broker handoff, one-time attempt claim, adapter call and response receipt. The service exposes no retry path.
- Any ambiguous SDK/network/receipt-persistence outcome is marked `uncertain`; the VND hold remains in place and the call must not be retried.
- A successful response remains `reserved` with metering pending. Settlement is not permitted with token usage different from the immutable response receipt.

### Dependency

- Bumped the core OpenAI SDK minimum to `openai>=2.0,<3.0` so the official Responses API surface is guaranteed by the project dependency.

## Deliberate non-capabilities

- Network execution is off by default and has not been enabled in the application or worker.
- No provider credential has been configured, fetched or used in this stage.
- No real vendor HTTP request, model inference, API credit usage or charge occurred in implementation or tests.
- The new service is not yet wired into FastAPI routes or a supervised worker. The legacy application remains `DEMO_MODE=true` and its direct live gateway remains blocked.
- No per-model price schedule or independently reconciled provider invoice/usage receipt exists yet. Therefore a successful response does not settle the VND hold. It returns `metering_pending=True` until a later pricing/metering stage verifies the cost.
- The private capability seals prevent accidental misuse inside the intended application architecture; they are not a security boundary against arbitrary malicious code running inside the same Python process.
- A timeout may occur after the provider has received and charged for a request. Such an outcome remains uncertain, consumes the one attempt and is never automatically retried.

## Validation — exact tested source/test head

Validated source/test head: `133155e5abd870e982860167790798fbdb199c58`. The subsequent commit that updates this report changes documentation only; adapter, ledger and tests are unchanged.

- GitHub Actions [run 46835541296](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46835541296) completed successfully.
- Python 3.11: **833 passed**, 1 non-failing Starlette/httpx TestClient deprecation warning.
- Python 3.12: **833 passed**, 1 non-failing Starlette/httpx TestClient deprecation warning.
- Both jobs completed dependency installation, `python -m compileall -q src tests` and the full `pytest -q` suite.
- The adapter test suite verifies default-off network execution, exact request fingerprint, unsupported fields, broker/permit gates, response status/ID/output/usage validation, secret-safe SDK errors and zero SDK retries.
- The end-to-end execution test uses an injected in-memory SDK-compatible client. It confirms one credential handoff, one provider attempt, one immutable usage receipt and an intentionally unsettled VND reservation. No DNS lookup or HTTP connection was made.


Tests use injected in-memory SDK-compatible clients only. They do not resolve DNS, create an HTTP connection, access an API key or call OpenAI.

## Next small stages

1. Add an owner-reviewed, versioned per-model price schedule and deterministic VND cost calculation for usage receipts. Add reconciliation against actual provider usage/billing data before release or settlement.
2. Add a supervised worker entry point that constructs the coordinator, keyring broker, one-shot execution service and disabled-by-default adapter; keep the worker demo-only until the owner deliberately enables live mode after billing/data review.
3. Add a narrow owner-managed runtime enablement control; a provider must remain disabled until its credential, model policy, price schedule, daily/monthly budgets and TLS/runtime configuration are ready.
4. Add response-to-agent task-result integration and independent reviewer validation, without allowing model-generated instructions to authorize tools or external actions.

## Current state

- PR #125 is Draft and stacked on Stage 63 PR #124.
- PRs #113–#125 remain unmerged pending owner review in dependency order.
- The core app remains demo-only; the OpenAI adapter is not wired into API/worker runtime and its network switch defaults to false.
- Pricing/metering is still pending, so successful usage receipts keep VND reserved until an owner-reviewed cost schedule and verified reconciliation exist.
- No live provider call, paid usage, product launch, customer outreach, revenue or payout is claimed.

## References

- Official OpenAI Python SDK async Responses API example: https://github.com/openai/openai-python
- Responses create tests and request parameters: https://github.com/openai/openai-python/blob/main/tests/api_resources/test_responses.py
- Responses result output text and usage fields: https://github.com/openai/openai-python/blob/main/src/openai/types/responses/response.py
