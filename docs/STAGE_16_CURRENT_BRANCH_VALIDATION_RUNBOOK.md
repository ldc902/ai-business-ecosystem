# Stage 16 — current-branch offline validation runbook

**Status date:** 2026-11-29  
**Branch:** feat/multi-agent-openai-foundation  
**Purpose:** provide an attributable, no-provider-spend validation path for the provider federation, spend/data-sharing guards, development agents, and synthetic evaluation changes on this branch.

This runbook supplements, rather than replaces, the narrower [Stage 12G local validation runbook](STAGE_12G_LOCAL_VALIDATION_RUNBOOK.md). It does not claim that any command has been executed.

## 1. Safety and preflight

- Use a clean checkout of the feature branch. Record the exact commit SHA before testing.
- Use Python 3.11 or 3.12, consistent with the CI matrix.
- Prepare an isolated virtual environment and install the repository's development dependencies using the instructions in Stage 12G.
- Do not provide real provider API keys or customer data. Keep the application default in DEMO_MODE.
- Tests that exercise the live-call code path must inject fake SDK clients and fake spend/consent gates. They must not make network requests.
- Never create real rate cards, live data-sharing grants, budgets, provider-side limits, or paid credits as part of offline validation.
- Do not bypass the explicit live-mode lock to make tests pass.

## 2. Compile the current source and tests

From the repository root:

\`\`\`bash
python -m compileall -q src tests
\`\`\`

Record the command and exit code. A successful compile checks syntax only; it does not prove runtime behavior.

## 3. Validate provider adapters and the business-council gateway

\`\`\`bash
pytest -q \
  tests/test_openai_compatible_chat_provider.py \
  tests/test_openai_responses_provider.py \
  tests/test_llm_usage_normalizers.py \
  tests/test_llm_gateway_lifecycle.py \
  tests/test_llm_gateway_spend_guard.py
\`\`\`

This group covers:
- exact official endpoint allowlists and rejection of custom hosts, insecure transport, unexpected paths, ports, URL credentials, query strings, and fragments;
- provider-specific token-limit parameters and normalized usage, including recursive rejection of positive unknown token counters inside nested list/object payloads;
- exact returned-model identity for both Chat Completions and Responses; missing or aliased response model identifiers are rejected rather than replaced with the requested model;
- OpenAI Responses usage rejects positive image/audio or other unpriced token dimensions, positive hosted-tool usage, malformed detail containers, and explicit null counters; absent optional counters retain only the documented zero default;
- Responses usage is normalized from either SDK objects or mapping-shaped objects, with cache-write TTL fields checked against the aggregate write count;
- returned model identity, empty/non-text responses, error sanitization, client cleanup, and no automatic retries;
- gateway demo behavior, required task identity, spend reservation, exact review-sharing authorization, settlement, and fail-closed defaults.

## 4. Validate shared spend and data-sharing controls

\`\`\`bash
pytest -q \
  tests/test_provider_spend_guard.py \
  tests/test_provider_spend_ledger.py \
  tests/test_provider_spend_admin_api.py \
  tests/test_provider_data_sharing.py \
  tests/test_provider_data_sharing_admin_api.py \
  tests/test_review_sharing.py \
  tests/test_deepseek_pricing.py
\`\`\`

This group covers:
- reserve-before-dispatch and safe release only when the adapter is definitely not called;
- unresolved reservations after ambiguous post-send failures, including a real SQLite-backed guarded-provider timeout test that proves the outstanding hold and consumed exact-prompt grant remain recorded and the same idempotency key cannot dispatch again;
- exact payload/provider/model/task/role matching, grant expiry, one-use behavior, and payload-size limits;
- atomic contention tests for global daily, per-task, and per-project budgets, plus provider/model/task/project/global budget-scope requirements;
- expired/revoked rate-card denial, dispatch-time price snapshots, DeepSeek peak/off-peak pricing, cache-write pricing, usage overage handling, and settlement from the stored snapshot.

## 5. Validate the development-agent and synthetic-evaluation path

\`\`\`bash
pytest -q \
  tests/test_development_contracts.py \
  tests/test_development_orchestrator.py \
  tests/test_development_factory.py \
  tests/test_development_preview_api.py \
  tests/test_development_evaluation.py \
  tests/test_development_evaluation_runner.py \
  tests/test_config_security.py \
  tests/test_live_mode_readiness.py
\`\`\`

This group covers:
- bounded development roles, validated task contracts, DAG orchestration, and patch-proposal-only behavior;
- explicit provider routing and shared guarded wrapper instances;
- preview without provider I/O or grant consumption;
- deterministic synthetic assertions, strict JSON parsing, content fingerprints, and separate quality/dispatch-reliability metrics;
- opt-in dispatch, sequential execution, no retries, dispatch limits, and spend/consent denial paths;
- the live-mode lock and configuration fail-closed behavior.

## 6. Run the entire repository suite

Only after the focused groups have been reviewed:

\`\`\`bash
pytest -q
\`\`\`

Do not infer that the full suite passed from focused groups. Do not ignore skipped or xfailed tests without recording why.

## 7. Capture the result

Record one row for every command group; do not prefill results.

| Field | Result |
|---|---|
| Branch | |
| Commit SHA | |
| Python version | |
| Dependency installation command and result | |
| Compile command and exit code | |
| Provider/gateway group command and exit code | |
| Spend/data-sharing group command and exit code | |
| Development/evaluation group command and exit code | |
| Full-suite command and exit code | |
| Passed / failed / skipped counts | |
| Failure traceback or log reference | |
| Operator and timestamp | |

A valid verification record must identify the tested commit. A run on an earlier commit does not verify a later head.

## 8. CI and release interpretation

- GitHub Actions jobs that fail before runner allocation have not executed pytest. They are neither test passes nor source-code test failures.
- Documentation-only commits may not trigger CI because the workflow uses path filters. Check the latest source/test commit's run, not merely the current documentation head.
- A successful compile is not a substitute for pytest.
- A focused pytest pass is not a substitute for the full suite.
- Even a full offline test pass does not authorize live provider calls, customer-data transfers, paid usage, marketplace publication, or production deployment.
- The business-council live-mode readiness check remains locked pending end-to-end verification and owner-side provider billing/data-sharing attestations.

## 9. Current known constraint

The repository's previously inspected GitHub Actions runs terminated before Python 3.11 or Python 3.12 executed test steps. This runbook is therefore an available offline procedure, not evidence that the tests have been run. If the local operator cannot run it, preserve the exact blocker and do not change billing settings or add paid compute automatically.


## Provider task-cancellation boundary regression

The focused guard suite now includes a real-SQLite cancellation test. It blocks a fake provider after entry, cancels the awaiting task, and verifies that:
- the spend reservation remains unresolved with its conservative hold;
- the exact-payload data-sharing grant use remains consumed;
- both facts survive reopening the SQLite ledgers as a new API/worker process; and
- replaying the same idempotency key is rejected before a second provider invocation.

Run it without provider credentials or network access:

```bash
pytest -q tests/test_provider_spend_guard.py -k cancellation
```

A cancellation after entering the provider adapter is ambiguous, not proof of a no-send outcome. The test must not release the reservation or return the grant use. A human reconciliation process may release a hold only with durable evidence that the provider did not process the request. This regression is a test definition until executed by an available runner; it does not establish a pass.


## Irreducible pre-receipt recovery boundary

A process can still terminate after the HTTP response is received but before the usage-receipt transaction commits. In that case no durable usage receipt exists; the reservation remains held and requires authoritative provider-side usage evidence. Never infer usage, retry the provider, or release the hold because the local process disappeared. The durable journal covers the interval *after receipt commit and before settlement commit*; it cannot make receipt persistence atomic with the remote provider's response.

## Durable provider usage receipts and controlled crash recovery

Each successful provider response's normalized `TokenUsage` is persisted to `provider_spend_usage_receipts` in a dedicated SQLite transaction before the reservation is settled. The receipt stores no prompt or response text. It binds:
- reservation ID, provider, model, and idempotency key;
- task/project attribution and the reservation day/month used by budget aggregation;
- canonical normalized token usage;
- the exact rate-card ID, immutable pricing fields, and DeepSeek dispatch-time tier/timestamp; and
- the original reserved maximum plus input/output token ceilings, which determine overage accounting.

The receipt SHA-256 is a consistency checksum over those identity, usage, pricing, attribution, and settlement-limit values; it is not a secret-key signature. SQLite triggers reject direct receipt-row updates and deletes through ordinary application SQL statements. An actor with unrestricted database-file or DDL control could bypass those triggers, so deployment access to the SQLite file and schema must remain restricted. An identical receipt is idempotent; a different receipt for the same reservation is rejected. The settlement transaction re-reads and validates that receipt against the reservation before applying cost, usage JSON, final state, and settlement event atomically. A usage overage is still committed as an auditable `overage` state; owner reconciliation returns that committed result rather than reporting the recovery itself as failed. Every owner reconciliation requires a durable 8–256 character incident/reference identifier; the configured owner identity and reference are included in the audit trail.

Only the trusted owner-side `ProviderSpendAdmin` exposes receipt inspection and `reconcile_usage_receipt(reservation_id, reconciled_by=..., reconciliation_reference=...)`. This operation settles the already-recorded receipt; it has no provider adapter, does not reserve again, and does not contact or consume another data-sharing grant. Pending receipts can be inspected with `list_pending_usage_receipts()`. The worker-facing `ProviderSpendExecutor` does not expose these admin methods.

The owner-only HTTP control-plane operations are:
- `GET /v1/owner/provider-spend/usage-receipts/pending` — list receipts whose reservation remains unsettled.
- `GET /v1/owner/provider-spend/reservations/{reservation_id}/usage-receipt` — inspect one persisted receipt.
- `POST /v1/owner/provider-spend/reservations/{reservation_id}/reconcile-usage` with a required `reconciliation_reference` — request local settlement.

All three require the separate owner-admin bearer credential and HTTPS or loopback. The ordinary application API key is rejected. The reconciliation reference and configured owner identity are persisted in the settlement event. A reservation with a durable usage receipt can no longer be released by the generic owner release endpoint or cancelled as unsent; it must be reconciled or investigated as a pricing/receipt integrity exception.

### Receipt inspection integrity status

The owner receipt-inspection endpoints validate the receipt against its reservation before displaying decoded usage or pricing data. Valid records include `integrity_status: "valid"`. A damaged or mismatched record returns `integrity_status: "invalid"` with a bounded `integrity_error` code (for example, `malformed_usage_json`, `reservation_identity_mismatch`, `pricing_snapshot_mismatch`, or `receipt_digest_mismatch`); decoded `usage` and `pricing_snapshot` are omitted rather than exposing untrusted stored JSON. Pending-receipt listings retain invalid rows so the owner can identify the unresolved hold.

Inspection is diagnostic only. An invalid receipt is not eligible for reconciliation, does not authorize a release, and must not be repaired by manually editing SQLite. Preserve the database and investigate against authoritative provider-side usage/billing evidence; keep the reservation held until the owner has sufficient evidence for a controlled action.

Offline regression commands:

```bash
pytest -q tests/test_provider_spend_ledger.py -k usage_receipt
pytest -q tests/test_provider_spend_ledger.py -k reconciliation
pytest -q tests/test_provider_spend_guard.py -k receipt_recovers
pytest -q tests/test_provider_spend_guard.py -k cancellation
pytest -q tests/test_provider_spend_admin_api.py -k durable_usage_receipt
```

The regressions cover durable receipt persistence before settlement, restart/reconciliation, identical and conflicting receipts, forged reservation identity, altered pricing, reservation-ceiling, or budget-attribution snapshot, direct receipt update/delete denial, absent receipt, settlement commit with lost acknowledgement, committed-overage recovery semantics, owner-only recovery capability, and the existing cancellation/no-replay boundary. The DeepSeek regression also checks that the receipt carries the exact frozen off-peak snapshot.



## Cross-process budget serialization regression

The reservation path executes `BEGIN IMMEDIATE` before it reads the configured limits or aggregates outstanding/committed usage. The exact same transaction then inserts the reservation and its audit event before commit. This makes competing reservation writers against the same SQLite database serialize their budget check and write, rather than allowing two processes to both observe the same old balance. Every connection configures a 15-second SQLite busy timeout; the database is initialized in WAL mode.

The new regression starts two independent Python interpreters with the `spawn` multiprocessing context. Each process opens its own `ProviderSpendLedger` and `ProviderSpendExecutor`, synchronizes at a barrier, then attempts a reservation against the same database. The parameter matrix covers global daily/monthly, provider daily/monthly, exact provider-model daily/monthly, project daily/monthly, and logical-task lifetime limits. Each case configures a cap that admits one reservation but not two and requires exactly one process to reserve successfully while the other is denied.

Run the focused process-level contention tests with:

```bash
pytest -q tests/test_provider_spend_ledger.py -k independent_process_reservations
```

This is a source-level regression definition until an actual Python 3.11/3.12 runner executes it. The guarantee depends on every API and worker process using the same SQLite database file on storage that correctly implements SQLite locking; separate database files do not share a budget, and a 15-second lock timeout fails the attempted reservation rather than authorizing it. This accounting ledger remains an application-side guard, not a provider billing hard cap.


## Live-mode lock and provider billing-cap boundary

The council's live-mode preflight in `src/ai_company/config.py` has an unconditional `business_council_live_mode_locked_pending_validation` failure. Supplying fake-valid provider routes, strong application credentials, a positive per-review ceiling, and both boolean operator attestations still cannot make `validate_live_mode_readiness()` return live-ready. The readiness function explicitly describes those billing/data-retention flags as attestations, not machine verification. `.env.example` keeps `DEMO_MODE=true`, both attestations false, and `MAX_REVIEW_SPEND_MICRO_USD=0`.

The development-agent factory separately fails closed unless demo mode is disabled and application/owner credentials, every selected provider credential/model, and both attestations are configured; it then uses the shared spend executor and exact-prompt sharing executor. Those flags still do not prove vendor-side hard caps. Any independent use of that factory must continue to preserve the same owner-only gate and should not be treated as an authorization to dispatch.

The current rate-card/usage contract is **text-token only**: input, cached input, cache-write categories, and output, with DeepSeek peak/off-peak text-token fields. Positive unpriced image/audio/video/hosted-tool or other unknown usage categories are rejected by the normalizers. No such prices or billing dimensions are implemented in this ledger. This is a deliberate fail-closed boundary, not an omission to bypass by ignoring usage fields.

Before any paid pilot, the owner must independently verify provider-account hard spending limits for each actual account/project and the exact model billing identity, then compare the provider invoice/usage dashboard against the local reservation/receipt settlement. The application ledger cannot enforce a vendor billing limit when the vendor processes a request outside this application. No production provider-side caps or production rate cards have been provisioned by this work.

These findings are source/configuration audit only. They do not establish that live provider accounts have caps, that any model has been contacted, or that tests passed.


## OpenAI processing-tier pin and context-priced rate-card boundary

The OpenAI Chat Completions and Responses adapters now send `service_tier="default"` explicitly and require the response to report the same actual tier. They reject missing or different tier values with `service_tier_mismatch`. This prevents OpenAI Project-level `auto` configuration from silently selecting a different processing tier than the standard-rate ledger card. DeepSeek and Groq do not receive this OpenAI-specific request parameter. See the official [Chat Completions reference](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create) and [Responses reference](https://developers.openai.com/api/reference/resources/responses/methods/create).

Focused offline regressions:

```bash
pytest -q tests/test_openai_compatible_chat_provider.py -k service_tier
pytest -q tests/test_openai_responses_provider.py -k service_tier
pytest -q tests/test_llm_gateway_spend_guard.py -k all_supported_gateway_routes
pytest -q tests/test_llm_gateway_spend_guard.py -k non_default_actual_service_tier
```

A separate pricing-schema gap remains open: the official OpenAI pricing page presents distinct short-context and long-context prices for some model families, while the current rate-card schema is keyed only by provider/model/version and has no context-tier dimension. The current prompt ceiling is 100,000 UTF-8 bytes plus a conservative token allowance; this runbook does not assume that byte cap is below every model's current short/long pricing boundary. Before an OpenAI model is authorized, the owner must verify its official model-specific context-pricing boundary against the enforced input ceiling and review the exact model price. If that cannot be established, the card must not authorize that model until the ledger supports the applicable context pricing tier or uses a reviewed conservative upper-rate card. Do not infer a threshold from another model family.

These adapter and test changes are source-level only until Python 3.11/3.12 executes them. They do not verify invoice reconciliation, create provider-side hard caps, or unlock live mode.


## Vendor-side spend controls — provider-specific evidence matrix

The three supported text providers do **not** expose an equivalent strict application-configurable hard cap. Treat the following as external account controls, not as a replacement for the SQLite reservation ledger. A provider-side limit is a secondary containment layer and may allow a small amount of overage due to billing/usage tracking latency.

| Provider | Documented external control | Scope / eligibility | Enforcement caveat | Current verification |
|---|---|---|---|---|
| OpenAI | Monthly organization and project spend limits; owners can enable **Enforce a hard limit** | Organization-wide or per project; owner-level permissions | Requests fail after tracked spend reaches the limit, but tracking/enforcement is not instantaneous and spend may slightly exceed it. Alerts and an unenforced budget are monitoring only. | Not verified in the owner's account. |
| Groq | Monthly spend limit that blocks API access when reached | Organization-wide across all API keys; documented as paid-tier only and requires organization-owner permissions | Usage updates every 10–15 minutes; a small overage can occur before blocking. No daily or per-key limit is documented on this page. | Not verified in the owner's account; do not upgrade a plan to enable it without approval. |
| DeepSeek | Prepaid/granted balance; `GET https://api.deepseek.com/user/balance` reports `is_available` and currency balances; insufficient balance returns HTTP 402 | API account balance (CNY/USD), not a project-scoped monthly spend cap in the reviewed reference | Balance exhaustion blocks requests, but the reviewed documentation does not establish a per-project/monthly hard-cap control or automatic top-up state. | No API key was used to query an account. Balance, auto-recharge state and account ownership remain unverified. |

Official references:
- OpenAI [Manage Projects and spend limits](https://help.openai.com/en/articles/9186755-managing-projects-in-the-api-platform) and [spend-limit troubleshooting/error codes](https://help.openai.com/en/articles/6614457-troubleshooting-api-usage-and-spend-limits).
- Groq [Spend Limits](https://console.groq.com/docs/spend-limits).
- DeepSeek [Get User Balance](https://api-docs.deepseek.com/api/get-user-balance/) and [Error Codes](https://api-docs.deepseek.com/quick_start/error_codes/).

### Owner checklist before any provider can be live-authorized

For each actual provider account and exact project/organization that will bill the request, the owner must record and independently review:
1. The legal billing account/organization and the exact project/API-key scope used by this application (do not record secrets).
2. The current model allowlist and exact model billing ID, pricing source, effective date, processing tier and any applicable context-length price band.
3. The provider's external stop mechanism: configured amount, currency, reset period, owner-visible evidence that enforcement is enabled, eligibility/tier, and documented tracking delay/overage caveat.
4. Whether auto-recharge/top-up is disabled and whether granted/promotional balance can expire or be consumed before paid balance.
5. The chosen application ledger ceiling must be materially below the provider limit to leave a buffer for in-flight calls, other keys/users, provider-side accounting lag and model price changes. Do not treat the vendor limit as a zero-overrun guarantee.
6. The evidence reference, verification timestamp, owner reviewer and re-verification date. Recheck after account, model, pricing, plan, billing or usage-control changes.

A boolean operator attestation is not enough evidence for these provider-specific facts. The current environment contains no provider credentials or account access, so none of these controls has been inspected or configured here. Do not add credentials, top up balances, change plan/billing, or configure limits as part of offline implementation work.

### Important billing dimensions outside this ledger

The current business gateway and development adapters are deliberately restricted to text model requests with no enabled hosted tools. They reject positive unpriced usage fields. The ledger does not price independent DeepSeek Search/Fetch, OCR/file parsing, speech or other separately billed APIs; it also does not price Groq hosted tools or OpenAI hosted tools. Those features must remain disabled until their distinct billing units are separately normalized, reserved, and reconciled. Do not silently fold per-request/per-page/per-character charges into token rates.


## OpenAI endpoint, processing-tier and context-price dimensions

The current OpenAI adapters intentionally allow only the global endpoint `https://api.openai.com/v1`; the endpoint validator rejects regional hosts such as `us.api.openai.com` and `eu.api.openai.com`. This means the current implementation is not a regional-processing adapter. OpenAI documents regional endpoint selection through a prefixed domain and a project with the appropriate geography/eligibility. The pricing page documents a regional processing uplift for applicable models. A future regional route must be an explicitly reviewed endpoint/model capability with its own owner-confirmed rate card; do not bypass the exact-host allowlist or reuse a global price card for a regional endpoint.

The current OpenAI adapter sends `service_tier="default"` and verifies the actual returned tier, so it selects Standard processing rather than the Project-configured `auto`, Flex, Fast/Priority or Ultrafast path. It also does not enable Batch or Responses background mode. The price-card review must still match the exact model, its **short/long context pricing band**, cached-input and cache-write prices, and any endpoint-specific premium. Where the ledger has only one input price for a model, the owner must record a conservative rate high enough to cover the maximum context-priced input band that the bounded request can reach; otherwise the model must remain unauthorized.

Official references:
- [OpenAI pricing](https://developers.openai.com/api/docs/pricing) — context-length and processing-speed pricing, prompt caching, regional processing premiums, and tool-specific charges.
- [OpenAI data controls / regional processing](https://developers.openai.com/api/docs/guides/your-data) — regional endpoint prefixes and model/service eligibility.
- [Chat Completions create](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create) and [Responses create](https://developers.openai.com/api/reference/resources/responses/methods/create) — request tier and actual response-tier semantics.

This section is an implementation/pricing-scope boundary, not proof that any particular owner Project uses a specific model, data-residency setting, or invoice rate. The actual provider account, model entitlement, context threshold and billing configuration remain owner-verification items.


## Development-agent API entrypoint audit

The current FastAPI source exposes `POST /v1/owner/development/preview` as the development-agent HTTP entrypoint. The route constructs the orchestrator and calls only `preview()`; it returns the exact prompt/hash and marks `provider_call_made=false` and `paid_usage_authorized=false`. The current request model rejects extra fields such as `execute=true`. The corresponding `tests/test_development_preview_api.py` verifies owner-admin authentication, no spend reservation, no data-sharing grant consumption, and no provider call. No HTTP endpoint that invokes `DevelopmentOrchestrator.run()` was found in the current API source.

The library's `DevelopmentOrchestrator` accepts only `SpendGuardedProvider` instances for its role map, and `GuardedEvaluationRunner` also dispatches only through those wrappers. These are source-level capability boundaries, not a secure sandbox for arbitrary Python code that imports the package. Adding any future execution endpoint requires a separate API route audit, owner approval policy, guarded provider construction, exact-payload grant, budget and idempotency tests, plus an isolated executor if filesystem/shell/test actions are ever introduced.

## Provider pricing/usage documentation refresh — 2026-11-29

A fresh review of the official DeepSeek and Groq references identified the following details relevant to the existing text-only ledger:

- DeepSeek's current canonical text model IDs are `deepseek-flash` and `deepseek-v4-pro`. The price page now explicitly separates cache-hit and cache-miss input prices and keeps peak/off-peak prices; the ledger's regular/cached and off-peak rate fields can represent those dimensions without adding a cache-write price. Legacy V4-Flash aliases are still accepted by the provider but should not be used for new configuration.
- DeepSeek's current Chat Completions schema says the prompt cache hit/miss counters sum to `prompt_tokens`, and `safety_tokens` is a sub-count already included in `completion_tokens`. The existing normalizer does not add safety tokens a second time; `tests/test_llm_usage_normalizers.py` now explicitly asserts that output and total counts remain the top-level billable values.
- DeepSeek model-triggered server-side web search/page fetch stopped incurring a separate Search/Fetch tool charge from 2026-11-18 12:00 Beijing time; returned content is billed as model input tokens. Direct standalone Search/Fetch API requests remain charged per successful request. Neither route is implemented in the current adapters. File/OCR and speech APIs also use non-token units and remain outside the ledger.
- Groq's current caching guide lists only `openai/gpt-oss-20b`, `openai/gpt-oss-120b`, and `openai/gpt-oss-safeguard-20b` as cache-enabled models, with a 50% discount for successful cache hits. Generic `cached_tokens` normalization does not itself prove that a particular model qualifies. The spend-ledger rate-card creator and reservation path both enforce the model-specific eligibility rule: discounts are accepted only for the three exact documented IDs and only at 50%; all other Groq model cards must price cached input at the regular-input rate. Reservation-time validation also rejects legacy or imported SQLite cards that predate the rule. Regression coverage includes permitted models, unsupported models, incorrect discount ratios, and a simulated legacy stored card. New eligible IDs require a reviewed allowlist and regression-test change.
- Groq's model catalogue distinguishes production and preview models, and some production enterprise entries have no public numeric token rate. Do not infer their rates from another model or use preview availability as production approval.

Official sources:
- [DeepSeek pricing](https://api-docs.deepseek.com/quick_start/pricing/)
- [DeepSeek Chat Completions usage schema](https://api-docs.deepseek.com/api/create-chat-completion/)
- [DeepSeek safety billing semantics](https://api-docs.deepseek.com/guides/safety/)
- [Groq supported models](https://console.groq.com/docs/models)
- [Groq prompt caching](https://console.groq.com/docs/prompt-caching)

This refresh changes no runtime provider behavior, rate cards, budgets, credentials, or live-mode settings. It is documentation plus an offline regression assertion only. The updated test definition has not been executed: the previously observed Actions quota/runner-allocation blocker remains, and no local test result is claimed.

## Rate-card immutability and uniform dispatch revocation checks

The SQLite rate-card table now has immutable-record triggers. Model identity, version, price fields, provenance, reviewer data, currency and validity interval cannot be updated; rate cards cannot be deleted. The sole allowed update is a one-way `revoked_at: NULL → timestamp` transition. The owner must publish a new reviewed version instead of editing an existing card. This preserves the stable `rate_card_id` used by reservations and durable usage receipts.

The pre-send `mark_dispatched()` boundary now applies to OpenAI, DeepSeek and Groq:
1. Reject revoked or expired/not-yet-valid rate cards before provider I/O.
2. Compare the six base input/cache-write/output rates to the reservation-time snapshot; a mismatch is rejected rather than silently repriced.
3. For DeepSeek, use the dispatch timestamp to choose peak/off-peak prices and persist the selected prices before the adapter call. Its reservation hold remains conservative at peak rates.

When this boundary fails inside `SpendGuardedProvider`, the adapter has not been entered, so the guard can safely cancel the unsent reservation. A direct `ProviderSpendExecutor` caller does not have this guard behavior; it must preserve and owner-reconcile the outstanding hold.

Focused regression commands:

```bash
pytest -q tests/test_provider_spend_ledger.py -k 'rate_card_prices_and_provenance_are_immutable or static_provider_rate_card_must_still_be_valid or static_dispatch_rejects_rate_card_price_mutation or openai_static_dispatch_claims_once'
pytest -q tests/test_provider_spend_ledger.py -k 'revoked_deepseek_rate_card or expired_deepseek_rate_card or deepseek_dispatch'
```

The receipt's immutable `rate_card_id` resolves to the rate card's immutable model/version, official price source and owner-review fields. A receipt digest remains a consistency checksum, not a keyed signature; unrestricted SQLite file or DDL access can bypass triggers, so the database and backups remain trusted assets. These new regression definitions have not been executed by a runner.

## Durable receipt preservation during the zero-cache-write schema migration

A migration audit found that rebuilding `provider_spend_reservations` alone can leave `provider_spend_usage_receipts` pointing at the renamed `provider_spend_reservations_legacy` table. SQLite rewrites a child foreign-key target when the parent is renamed, even while foreign-key enforcement is temporarily disabled. Dropping the legacy parent then leaves a dangling FK; the final `PRAGMA foreign_key_check` correctly rejects startup.

The migration now rebuilds the complete relationship in one `BEGIN IMMEDIATE` transaction with foreign-key enforcement disabled only for the table rebuild:
1. Capture the existing columns so newer fields are preserved when they exist.
2. Drop the old receipt index and rename the receipt child first.
3. Rename the reservation parent and rate-card parent.
4. Create the current rate-card schema, preserving DeepSeek off-peak rate columns where present.
5. Create the current reservation schema, preserving dispatch-price snapshots and project attribution where present.
6. Create a new receipt table whose foreign key targets the new reservation table; copy all receipt rows unchanged.
7. Drop the legacy child before the legacy reservation and rate-card parents.
8. Recreate indexes and immutable receipt triggers. The normal initialization path reinstalls rate-card immutability triggers.
9. Re-enable foreign keys and require an empty `PRAGMA foreign_key_check`.

The focused regression `test_cache_write_schema_migration_preserves_receipts_and_rebuilds_foreign_keys` creates an actual reservation and durable receipt, simulates the older positive-only cache-write CHECK in the SQLite schema, restarts the ledger, and verifies the receipt digest/snapshot remains valid, the FK targets the new reservation table, the indexes/triggers exist, and owner reconciliation can settle the preserved receipt without provider I/O.

Run it with:

```bash
pytest -q tests/test_provider_spend_ledger.py -k cache_write_schema_migration_preserves_receipts
```

This is a new regression definition and has not yet been executed by the repository CI or a local test runner. The separate SQLite DDL reproduction used during the audit verified the renamed-child FK behavior and the repaired table-rebuild sequence, but is not a substitute for pytest.


## Rate-card trigger refresh and append-only spend audit events


A follow-up migration audit found that SQLite does not extend an existing trigger body when `ALTER TABLE ... ADD COLUMN` adds a new rate field. An older `provider_rate_cards_immutable` trigger could therefore omit later-added DeepSeek off-peak columns even though the current schema contains them. Startup now inspects the installed trigger against every live rate-card column and recreates a stale trigger inside `BEGIN IMMEDIATE`, so there is no unprotected DDL interval for concurrent writers.

The append-only `provider_spend_events` audit table now also rejects direct UPDATE and DELETE statements through SQLite triggers. Application flows only append audit events; there is no supported event-edit or event-delete path. These triggers protect against accidental and ordinary SQL mutations, not a privileged operator who can alter schema DDL or replace the SQLite file.

New offline regressions:
- `test_rate_card_immutability_trigger_refreshes_after_new_pricing_columns_are_added`
- `test_provider_spend_audit_events_cannot_be_updated_or_deleted`

Run with:

```bash
pytest -q tests/test_provider_spend_ledger.py -k 'immutability_trigger_refreshes or audit_events_cannot'
```

These test definitions have been committed but have not run under pytest; the repository Actions runner allocation remains unavailable. Do not interpret the static migration review or SQLite trigger logic as a successful CI test.

## Atomic legacy spend-schema upgrades

The additive startup migration now runs under a single `BEGIN IMMEDIATE` transaction. Adding project attribution, adding pricing provenance/cache-write columns, revoking legacy rate cards and appending the corresponding migration audit events either commit together or roll back together. This avoids a crash window in which the new columns could persist while the safety revocation and audit evidence do not; a later startup would otherwise see the columns and incorrectly skip the missing revocation.

The regression `test_legacy_rate_card_schema_upgrade_rolls_back_all_changes_when_audit_write_fails` injects a failure at the audit-event append after the schema changes and rate-card revocation have been attempted. It verifies that the added columns, project attribution, revocation and event are all rolled back, then verifies that a subsequent startup retries and completes the migration.

Run with:

```bash
pytest -q tests/test_provider_spend_ledger.py -k legacy_rate_card_schema_upgrade_rolls_back
```

The test is committed but has not yet run under pytest. Startup migrations still execute in stages; this change makes the specific additive-column/revocation/audit stage atomic, not every migration in the entire ledger initialization a single global transaction.

## One-time provider dispatch claims and crash semantics

The ledger now separates the **pricing snapshot** from the **right to enter provider I/O**. `pricing_dispatched_at` continues to mean when the price tier was frozen (reservation time for OpenAI/Groq, actual dispatch time for DeepSeek). The new `dispatch_claimed_at` is the one-time dispatch claim for all three providers.

`ProviderSpendExecutor.mark_dispatched()` uses `BEGIN IMMEDIATE` to serialize concurrent claim attempts. Exactly one caller can set the claim and append `reservation_dispatch_claimed`; later callers receive `False`. The spend guard now requires this capability for every provider and refuses provider I/O when the claim is absent or already held. It does not cancel a reservation when another worker already claimed it. `cancel_unsent()` also rejects a reservation after the claim commits.

The commit is the dispatch authorization linearization point:
- If rate-card revocation commits before the claim transaction, dispatch validation sees the revoked card and blocks the call.
- If the claim commits first, a later revocation cannot recall that already-authorized handoff. The claim does not prove the provider accepted or billed the request; it proves one worker won the database right to attempt it.
- A worker can crash after the claim commits but before its first network byte. The reservation must remain unresolved because the control plane cannot safely distinguish that case from a request accepted by the remote provider. Never automatically retry or release it without owner evidence from the provider's usage records.

Legacy active reservations are handled conservatively when the new column is first introduced: because the old schema cannot prove whether a reserved request crossed the provider boundary, every legacy `reserved` row is marked claimed and an audit event `reservation_dispatch_claim_backfilled` is appended. This backfill happens only when the column is added, not on ordinary restarts. The zero-cache-write table rebuild also preserves an existing claim or performs the same legacy backfill if the old table lacked the column.

Focused regression definitions:
- `test_openai_static_dispatch_claims_once_and_keeps_the_reservation_time_price_snapshot`
- `test_concurrent_workers_can_claim_a_provider_reservation_only_once`
- `test_dispatch_claimed_reservation_cannot_be_cancelled_as_unsent`
- `test_legacy_unresolved_reservation_is_claimed_conservatively_on_schema_upgrade`
- `test_already_claimed_dispatch_is_not_sent_or_cancelled`
- `test_dispatch_claim_capability_is_required_for_all_provider_calls`
- The receipt-schema migration regression also verifies claim preservation.

Run focused tests with:

```bash
pytest -q tests/test_provider_spend_ledger.py -k 'static_dispatch_claims_once or concurrent_workers_can_claim or dispatch_claimed_reservation or legacy_unresolved_reservation'
pytest -q tests/test_provider_spend_guard.py -k 'already_claimed_dispatch or dispatch_claim_capability or post_dispatch_failure or cancellation_keeps'
```

These regression definitions are committed but have not been executed by a local or hosted pytest runner. A committed dispatch claim is deliberately conservative; it is not evidence of provider acceptance, provider billing or successful network transmission.

## Durable usage receipts require an authorized dispatch claim

A receipt is now accepted only when its reservation has a non-null `dispatch_claimed_at`. The check is enforced in both `_record_usage_receipt()` and `_settle_recorded_usage()`: the first prevents persisting usage for a request that never won the pre-send claim; the second revalidates the claim at the final accounting boundary instead of trusting that every caller used the receipt writer correctly.

This closes a direct-executor bypass where code could call `ProviderSpendExecutor.settle()` or the private receipt writer on an unclaimed reservation. The provider guard remains the normal path, but the ledger now enforces the invariant independently. Legacy active reservations receive conservative dispatch claims during migration, so existing receipts can still be reconciled without provider replay.

New regression:
- `test_usage_receipt_and_settlement_require_a_dispatch_claim` verifies an unclaimed reservation cannot create a receipt or settle and remains held with no claim.
- `test_owner_reconciliation_rechecks_dispatch_claim_before_settlement` verifies that a still-valid receipt cannot be reconciled if its reservation no longer carries the required claim.
- Receipt/settlement unit tests now explicitly establish a dispatch claim before simulating provider usage.
- The restart recovery test is named `test_usage_receipt_survives_worker_restart_and_owner_reconciles_without_provider_replay`; it represents owner reconciliation of an already-claimed request, not a request that never dispatched.

Run with:

```bash
pytest -q tests/test_provider_spend_ledger.py -k 'usage_receipt_and_settlement_require_a_dispatch_claim or usage_receipt_is_idempotent or owner_reconciliation_rechecks_dispatch_claim or usage_receipt_survives_worker_restart'
```

The new regression definition is committed but has not been executed by pytest. A durable receipt proves the application recorded normalized usage after dispatch authorization; it does not close the unavoidable interval between the remote provider response and local receipt commit.

## Provider request IDs in durable usage receipts

The OpenAI-compatible Chat Completions adapter and the OpenAI Responses adapter already expose the provider response ID on `GenerationResponse.request_id`. The spend guard now forwards that opaque identifier to `ProviderSpendExecutor.settle()`, and the receipt stores it as nullable `provider_request_id`. The value is bounded to 256 safe ASCII identifier characters; malformed or unexpected values are omitted instead of persisting arbitrary provider response data. No prompt, completion text, API key, or other response payload is stored.

For receipts created with a request ID, the SHA-256 consistency digest includes that ID, so owner inspection, settlement and reconciliation detect an ordinary metadata alteration. A null value is deliberately omitted from the digest payload to preserve the exact digest format of pre-existing receipts. The migration adds the nullable field atomically with the initial additive schema migration, and the zero-cache-write table rebuild copies the field when present while retaining compatibility with older receipt tables.

The owner-only receipt inspection view exposes the provider request ID when available. It is a reconciliation locator that may help an owner search the provider console or supply a request identifier to provider support; it is **not** proof of billing, acceptance, or successful completion, and provider dashboards may not expose every ID. Continue to compare the local record with authoritative provider usage and invoice evidence. Never replay a request solely because a local receipt is missing.

Focused regression definitions:
- `test_reserved_call_requires_data_grant_and_settles_actual_token_usage` in the spend-guard tests now asserts the provider ID crosses the wrapper boundary.
- `test_live_gateway_reserves_and_authorizes_before_chat_then_settles_normalized_usage` and `test_all_supported_gateway_routes_share_spend_and_review_sharing_gates` assert request IDs are propagated for all three Chat Completions routes.
- `test_provider_request_id_is_persisted_and_bound_to_the_immutable_receipt_digest` checks owner visibility, immutable triggers and digest tamper detection.
- `test_untrusted_provider_request_id_is_not_persisted` verifies malformed IDs are omitted without discarding otherwise valid usage.

Run with:

```bash
pytest -q tests/test_provider_spend_guard.py -k reserved_call_requires_data_grant
pytest -q tests/test_llm_gateway_spend_guard.py -k 'live_gateway_reserves or all_supported_gateway_routes'
pytest -q tests/test_provider_spend_ledger.py -k provider_request_id
```

These are committed regression definitions, not a test pass. The hosted Actions runner allocation was previously unavailable and no repository pytest execution is claimed here.

## Provider usage retrieval capability audit

Stage 17A records the documented provider interfaces and separates request-level settlement evidence from aggregate usage/balance observations: [Stage 17 provider usage retrieval capability audit](STAGE_17_PROVIDER_USAGE_RETRIEVAL_CAPABILITY_AUDIT_2026-11-29.md).

## Owner reconciliation queue: local receipts, provider records and unresolved reservations

The owner control plane now exposes one joined view at `GET /v1/owner/provider-spend/reconciliation-cases`. It joins each unresolved reservation with its local durable receipt (if present) and the newest owner-recorded external provider evidence. This prevents the operator from having to infer state by comparing separate lists.

The case distinguishes:
- `receipt_pending_settlement`: a local receipt exists and passes integrity checks, but its reservation remains held.
- `dispatch_claimed_without_receipt`: the worker committed the one-time dispatch claim but no durable local receipt exists. The provider may have processed the call.
- `not_dispatch_claimed`: no provider dispatch claim exists in the ledger. This is not evidence that any provider call took place.
- `receipt_integrity_hold`: the local receipt is malformed or fails its reservation/pricing/digest checks.
- External match statuses include `not_checked`, `matched`, `mismatch`, `inconclusive`, `provider_usage_confirmed_receipt_missing`, `provider_not_billed_confirmed`, `provider_evidence_integrity_hold`, and `provider_evidence_conflict`. The queue evaluates the complete journal, even though it returns only the newest 20 evidence rows for display.

### The two request identifiers

For an OpenAI request, the guard derives a deterministic `provider_client_request_id` from the durable reservation ID:
`aibiz-<SHA256(reservation_id)>`. It is created only after the reservation wins the dispatch claim and is sent as `X-Client-Request-Id` on the OpenAI Chat Completions and Responses calls. It is not accepted from the caller, and it is never sent to DeepSeek or Groq. The reservation ID lets the owner reconstruct it after a worker crash, even when no response receipt was saved.

The separate nullable `provider_request_id` is the server-generated identifier returned by the provider. The OpenAI adapter prefers the SDK's `_request_id` (the HTTP `x-request-id`) and falls back to the response object ID. The Groq Chat Completions adapter prefers its `x_groq.id` trace ID and falls back to the response ID. DeepSeek retains the response ID returned by its API/SDK. A valid local receipt digest binds the stored provider request ID; the OpenAI client request ID is reproducible from the reservation.

### Provider-specific lookup guidance (reviewed 29 November 2026)

- **OpenAI:** the API Usage dashboard is displayed in UTC and can lag recent activity. Filter by project, API key, model and a narrow UTC time range, and export Activity data where useful. If an activity cannot be matched to local logs, OpenAI instructs owners to contact support with the affected UTC period and include request IDs when available. The `X-Client-Request-Id` header is specifically useful when a timeout or network failure prevents the application from receiving the server `x-request-id`; OpenAI says the client ID is logged internally for supported endpoints and can be supplied to support. Do not confuse aggregate Usage/Spend charts with a per-request invoice line.
- **Groq:** select the same project that owns the API key and inspect its Logs, Usage and Metrics views. The current Chat Completions response schema documents `x_groq.id`; that vendor trace ID is preferred over the OpenAI-compatible `chat.completion.id` when present. Keep project identity, exact model and the request time window in the reconciliation record.
- **DeepSeek:** the public API reference documents response IDs and token usage, while the public balance endpoint is an account-balance query rather than a project-scoped request ledger. The public documentation reviewed here does not establish a supported per-request usage export or a client-supplied correlation header equivalent to OpenAI's. Use whatever request-level records are actually available in the owner's platform account or open a provider support case. If only aggregate balance or aggregate spend is available, it is not enough to mark one particular ambiguous reservation as not billed.

Official provider references:
- OpenAI [API request IDs and X-Client-Request-Id](https://developers.openai.com/api/reference/overview), [Reviewing API usage and costs](https://help.openai.com/en/articles/10478918-reviewing-api-usage-and-costs).
- Groq [Projects: usage and request logs](https://console.groq.com/docs/projects), [Chat Completions API response](https://console.groq.com/docs/api-reference).
- DeepSeek [Responses API response and usage fields](https://api-docs.deepseek.com/api/create-response/), [Get User Balance](https://api-docs.deepseek.com/api/get-user-balance/).

### Owner workflow and state transitions

1. Read `GET /v1/owner/provider-spend/reconciliation-cases`. Use the provider, exact model, reservation time, project, provider request ID and (for OpenAI) client request ID as lookup criteria. Dashboard time zones must be normalized to UTC before comparison.
2. Record what was actually found with `POST /v1/owner/provider-spend/reservations/{reservation_id}/provider-evidence`. The source must be one of `provider_console`, `provider_usage_export`, `provider_support_case`, or `provider_invoice`. The disposition must be `usage_confirmed`, `not_billed_confirmed`, or `inconclusive`. Attach normalized usage counters only for `usage_confirmed`.
3. Inspect recorded evidence with `GET /v1/owner/provider-spend/reservations/{reservation_id}/provider-evidence`. Every record has a digest/integrity result and is marked `owner_attested_not_provider_signed`. Its timezone-aware `checked_at` must be no earlier than the reservation/dispatch claim and no later than the evidence's recording time. The digest protects against accidental/ordinary record alteration; it does not authenticate a provider console, screenshot or invoice.
4. When request-level provider usage is confirmed and a local receipt is missing, submit the selected evidence ID to `POST /v1/owner/provider-spend/reservations/{reservation_id}/reconcile-provider-evidence`. The service imports the normalized usage under the reservation's immutable pricing snapshot, writes the missing durable receipt and settles it locally. It makes no provider call, does not dispatch again, and does not consume another data-sharing grant.
5. When a local receipt already exists, external usage must match all normalized usage counters; provider request IDs must match when both sides have them. The service evaluates every evidence record, not only the newest: usage-confirmed and not-billed-confirmed findings cannot coexist, all supplied provider request IDs must agree, and all usage-confirmed counters must agree. Any invalid historical evidence row or cross-record disagreement remains on hold; a later entry cannot erase it. A newer inconclusive entry does not hide an earlier consistent definitive finding. If the local receipt lacks a provider ID but consistent external evidence has one, the joined case exposes the external ID for lookup without changing the immutable receipt. Never overwrite the receipt to force a match.
6. A dispatch-claimed reservation may be released only after a new `not_billed_confirmed` evidence record with the same durable reference is supplied as `provider_evidence_id` to the owner release endpoint. The evidence check timestamp must be at or after the dispatch claim. An `inconclusive` record cannot release it, and the ledger rejects an aggregate `provider_invoice` as a not-billed source. A monthly aggregate invoice or a zero/unchanged balance by itself is not request-level proof that one specific call was not billed.
7. If no reliable provider-side evidence is available, keep the reservation held and escalate to provider support. Do not infer “not billed” from a missing dashboard row, local timeout, absent receipt or process crash.

Both owner receipt import and final settlement re-read the complete evidence journal while holding SQLite's write lock (BEGIN IMMEDIATE), so a concurrent owner evidence write cannot slip between the check and accounting commit. The normal provider-response path persists the received usage receipt first; when the journal is contradictory at settlement time, that receipt remains durable and the reservation stays unresolved instead of settling against conflicting evidence.

The external evidence journal is append-only through ordinary application SQL triggers. A person with unrestricted SQLite file/DDL access can bypass triggers; its SHA-256 digest is not a cryptographic signature. Restrict the database and backups as trusted financial records.

Evidence may also be appended to a committed or overage reservation for post-settlement verification. The owner can compare later provider records with the immutable local receipt; exact usage counters and request IDs (when both sides have them) must match. This creates no new reservation, does not redispatch a request, and does not alter the settled receipt. Released reservations remain closed to new evidence. The reconciliation queue covers unresolved reservations; use the reservation's owner evidence inspection/reconciliation operation to verify a settled record.

Focused regression definitions:
- `test_owner_provider_evidence_imports_missing_receipt_and_settles_without_provider_replay`
- `test_reconciliation_case_reports_matching_local_receipt_and_provider_evidence`
- `test_external_provider_usage_mismatch_blocks_reconciliation`
- `test_repeated_provider_evidence_must_match_even_after_reservation_is_settled`
- `test_matching_provider_evidence_can_be_verified_after_reservation_is_settled`
- `test_receipt_import_rechecks_provider_evidence_inside_write_transaction`
- `test_settlement_boundary_rechecks_complete_provider_evidence_history`
- `test_provider_response_receipt_is_held_when_not_billed_evidence_exists`
- `test_provider_response_settlement_is_held_when_external_usage_or_id_mismatches`
- `test_dispatch_claimed_reservation_requires_not_billed_provider_evidence_to_release`
- `test_provider_external_evidence_is_immutable_and_owner_view_detects_digest_tampering`
- `test_provider_evidence_checked_after_reservation_but_before_dispatch_is_rejected`
- `test_aggregate_invoice_cannot_be_used_as_not_billed_request_evidence`
- `test_provider_evidence_cannot_claim_a_future_check_time`
- `test_case_shows_external_provider_request_id_when_valid_receipt_has_no_id`
- `test_tampered_not_billed_evidence_cannot_release_a_dispatch_claimed_reservation`
- `test_conflicting_usage_and_not_billed_evidence_cannot_be_overridden_by_newer_entry`
- `test_conflicting_provider_usage_counters_and_request_ids_block_receipt_import`
- `test_newer_inconclusive_evidence_does_not_hide_consistent_usage_confirmation`
- `test_older_invalid_evidence_cannot_be_hidden_by_newer_valid_not_billed_entry`
- `test_openai_client_request_id_is_stable_across_owner_views_and_provider_specific`
- `test_cache_write_schema_migration_preserves_receipts_and_rebuilds_foreign_keys` now also verifies evidence-table migration and foreign keys.
- API access/release regressions are in `tests/test_provider_spend_admin_api.py`.
- Adapter/guard regressions cover OpenAI client header scope, Groq `x_groq.id` priority, and caller-ID rejection.

Run:

```bash
pytest -q tests/test_provider_spend_ledger.py -k 'owner_provider_evidence or reconciliation_case or external_provider_usage_mismatch or repeated_provider_evidence or dispatch_claimed_reservation_requires_not_billed or provider_external_evidence or provider_evidence_checked_after_reservation or aggregate_invoice_cannot or provider_evidence_cannot_claim_a_future_check_time or case_shows_external_provider_request_id or tampered_not_billed_evidence_cannot_release or conflicting_usage_and_not_billed or conflicting_provider_usage_counters or newer_inconclusive_evidence or older_invalid_evidence or matching_provider_evidence or receipt_import_rechecks or settlement_boundary_rechecks or provider_response_receipt_is_held or provider_response_settlement_is_held or openai_client_request_id'
pytest -q tests/test_provider_spend_admin_api.py -k 'owner_reconciliation_case_api or owner_release_of_dispatch_claimed'
pytest -q tests/test_openai_compatible_chat_provider.py -k 'client_request_id or groq_prefers'
pytest -q tests/test_openai_responses_provider.py -k client_correlation_id
pytest -q tests/test_provider_spend_guard.py -k 'client_request_id'
```

These regression definitions are committed source, not a test pass. The repository's current Actions runner limitation remains separate from whether the code passes pytest. No live provider account lookup, API call, billing, deployment or data-sharing action was performed by this stage.



## 10. Validate the provider-observation additions (Stages 17B–17D14)

The following group is completely offline. It must use only synthetic fixtures and temporary SQLite paths:

\`\`\`bash
pytest -q \\
  tests/test_provider_observations.py \\
  tests/test_groq_metrics.py \\
  tests/test_deepseek_balance.py
\`\`\`

The group covers:
- append-only aggregate usage observations, distinct API/console-export capabilities, endpoint-to-metric and endpoint-specific group consistency, official API bucket-width/UTC-window alignment, strict OpenAI api_source attribution labels, grouped scope/model identity checks, exact sub-second journal ordering, reason-coded comparability across exact windows/scopes/complete group values/metric coverage, half-open interval overlap and duplicate/conflict classification, explicit unconfigured cross-source precedence review, and separation from request-level settlement;
- Groq's fixed metric-name allowlist, bounded project-scoped query construction, strict quoted-string matrix sample parsing, fixed-selector/hash binding, rejection of unsupported mixed histogram payloads, Decimal rate preservation and non-settlement classification;
- DeepSeek's current-balance schema, separate CNY/USD Decimal values, immutable content identity, account-balance journal integrity and no-usage/no-settlement flags.

Neither Stage 17D2 nor Stage 17D3 includes a provider HTTP client, credential loader, polling schedule, or live API call. A pass of this group would verify only the local contract/parser/journal code; it would not verify Groq Enterprise entitlement, DeepSeek account access, provider billing, or live endpoint behavior. These tests are source definitions until run against the exact commit under review.



Aggregate comparability is also covered by `tests/test_provider_observations.py`. Its pure helper requires the same provider, exact UTC window, granularity, scope identity, metric family and field coverage, currency, endpoint-valid and complete grouping values, grouped identity consistent with scope/model, and complete retrieval on both sides. Official API observation construction independently enforces minute/hour/day Usage buckets, daily Costs buckets, and whole-second UTC boundaries aligned to the bucket width. A positive comparability result allows side-by-side review only; it never merges or sums observations. The pairwise overlap assessment uses [start, end) windows, classifies duplicate candidates, same-window conflicts, partial overlaps, disjoint windows, incomplete retrieval/grouping and different cells, and marks overlapping different-source pairs as precedence-unconfigured. The D14 collection assessor scans all pairs within one bounded semantic cell, exposes duplicate-candidate ID groups, preserves conflict/precedence results, and reports target-window gaps using fully retrieved intervals only. It never chooses a winner, deletes/merges a record, or adds metrics. Source identity must remain visible. No comparison helper accepts Groq rate-series or DeepSeek balance records.

### OpenAI aggregate reader and transport validation

Offline only; uses synthetic pages and fake HTTPS connections. Run:

```bash
pytest -q tests/test_openai_aggregate_reader.py tests/test_openai_aggregate_transport.py
```

The tests cover bounded query construction, exact project/API-key scope, UTC bucket validation, cursor-chain completeness, duplicate and malformed bucket rejection, endpoint-to-result-type matching, exact api_source label allowlisting (agents_api/unlabeled, with no inferred direct_api class), integer micro-unit conversion without float input, strict JSON Decimal decoding, non-standard JSON constant rejection, fixed-host TLS transport, redirect denial, response-size bounds and connection cleanup. They do not perform an OpenAI request or prove Admin credential permissions. Source/test definitions remain unexecuted until a runner executes this exact branch head.



The Stage 17D14 focused collection checks are included in the same offline module:

\`\`\`bash
pytest -q tests/test_provider_observations.py
\`\`\`

D14 adds bounded collection size (1–100), unique IDs, complete non-null grouping identity, same-cell enforcement, explicit timezone-aware target intervals, complete pair-matrix validation, duplicate-candidate connected groups, and interval-union coverage gaps. Incomplete retrievals are flagged and excluded from coverage. The gap calculation is temporal only and must not be interpreted as permission to aggregate, deduplicate, select a source or settle spend. These test definitions remain unexecuted until a runner validates the exact branch head.
