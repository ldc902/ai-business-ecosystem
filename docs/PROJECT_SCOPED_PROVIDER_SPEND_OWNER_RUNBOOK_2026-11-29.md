# Owner runbook — project-scoped provider spend limits

**Status:** configuration instructions only. No rates, budgets, provider keys, owner keys, provider account caps or live grants are provisioned by this document. The application remains `DEMO_MODE=true` and live mode is unconditionally release-locked.

## 1. What each budget controls

The Provider Spend Ledger stores limits in integer USD micro-units:

`1 USD = 1,000,000 micro-USD`

| Scope | Required period(s) | Meaning |
|---|---|---|
| Global | `per_call`, `daily`, `monthly` | All reservations across all projects/providers/models |
| Provider | `daily`, `monthly` | Aggregate for one provider across its models and projects |
| Exact model | `daily`, `monthly` | Exact `provider|model` tuple |
| Project | `per_call`, `daily`, `monthly` | All reservations with the same server-assigned project ID |
| Task | `per_task` | All role calls within one logical task/review |

The council also uses `MAX_REVIEW_SPEND_MICRO_USD` as the task-level cap. On each live review, `BusinessOrchestrator` creates that task-specific `per_task` limit automatically. Do not expect that environment value to configure the global, provider, exact-model or project caps; those are distinct owner-controlled settings.

Every project-bound reservation must pass all configured scopes atomically. Outstanding reservations count against applicable caps until settled or safely reconciled. Settled/overage reservations count by actual recorded cost. A reservation that might have reached a provider is retained when response accounting is ambiguous.

**These are application reservation limits, not provider billing caps.** Independently configure hard spend limits or equivalent account controls directly at each provider before any live pilot. The application cannot verify those provider account settings.

## 2. Project identity

The default project ID is `ai-business-ecosystem`.

It is set by the server through `PROVIDER_SPEND_PROJECT_ID`. Do not accept a project ID from an API caller, agent prompt, task payload, model output or customer-supplied metadata. The gateway injects the configured identifier into the immutable request snapshot and the guard rejects a conflicting identity before any spend reservation or provider access.

The current implementation has **one server-configured accounting project**. Independent budgets for multiple business ventures are not ready; that requires an owner-controlled project registry and trusted task-to-project assignment.

Historical reservations are intentionally migrated with `project_id=NULL` because their project attribution is unknown. Do not assign that past spend to the current project by assumption.

## 3. Configure project caps through the owner API

The route is `PUT /v1/owner/provider-spend/limits`.

It requires the separately configured owner-admin bearer key. It is not the normal application API key. The owner-admin secret belongs only in the API process secret store and authenticated local administration session; never put it in this document, a prompt, a GitHub issue, source control or an agent context.

Example request shape for the project daily cap:

```http
PUT /v1/owner/provider-spend/limits HTTP/1.1
Authorization: Bearer <OWNER_ADMIN_API_KEY>
Content-Type: application/json

{
  "scope_type": "project",
  "scope_key": "ai-business-ecosystem",
  "period": "daily",
  "limit_micro_usd": <OWNER_APPROVED_POSITIVE_INTEGER>
}
```

Configure the following three distinct project limits through separate requests:

| `scope_type` | `scope_key` | `period` |
|---|---|---|
| `project` | `ai-business-ecosystem` | `per_call` |
| `project` | `ai-business-ecosystem` | `daily` |
| `project` | `ai-business-ecosystem` | `monthly` |

**Do not copy a placeholder into a live request.** The owner must decide actual numeric limits from reviewed current provider prices, the per-review token ceiling, the expected review-call count, and a separately approved total loss ceiling. No numeric values are recommended or preconfigured by this runbook.

## 4. Preflight checklist before considering live calls

- [ ] The full repository suite and SQLite migration tests pass on the exact intended PR head.
- [ ] `DEMO_MODE=true` remains the default in normal deployments; any live-mode test is isolated and explicitly approved.
- [ ] The configured project ID is the intended owner-assigned slug and is not supplied by a caller.
- [ ] A reviewed, current exact-model rate card exists for every routed provider/model, with correct usage dimensions and validity.
- [ ] Global `per_call/daily/monthly` caps are present.
- [ ] Every routed provider has `daily/monthly` limits.
- [ ] Every exact routed `provider|model` has `daily/monthly` limits.
- [ ] The configured project has `per_call/daily/monthly` caps.
- [ ] `MAX_REVIEW_SPEND_MICRO_USD` is positive and deliberately bounded; this becomes the automatically created task `per_task` cap.
- [ ] Each provider's own billing console has a separately verified hard cap or equivalent stop control.
- [ ] Model identity, price source, billing unit, data retention, sharing scope and account region have been independently checked.
- [ ] The first pilot uses public-business information only, one low-cost task, no customer confidential data and an explicit owner grant.
- [ ] An owner monitors the first invoice/usage record and stops after the bounded test.

Even after all checks are documented, live mode remains locked in code until its release gate is deliberately revised through a separately reviewed change. Do not bypass that lock by editing environment values or skipping readiness validation.

## 5. Verification and rollback

Read current owner-configured limits without changing them:

`GET /v1/owner/provider-spend/limits`

The response includes the exact scope, key, period, limit, updater and timestamp. Confirm all rows match the change record. The endpoint explicitly warns that these are application limits, not provider-side billing caps.

A lower limit can block new reservations while existing reservations remain unsettled. Do not delete or manually edit ledger rows to clear capacity. Investigate outstanding reservations using the owner-only unresolved-reservations endpoint and reconcile against provider evidence; release only when there is durable evidence that the provider did not process/bill the request or that the applicable accounting state is otherwise safely resolved.

Raising or lowering limits is an owner financial-control action. Record who approved it, the exact USD amount, why it is needed, the affected scope, the stop condition and how the provider account cap was independently checked.

## 6. Current state

At the time this runbook was added:

- No project, global, provider, model or live rate-card budgets have been provisioned for production use.
- No API credential, provider account setting, payment method, GitHub Actions budget or subscription has been changed.
- `DEMO_MODE=true` remains the default and live startup remains locked pending test execution and owner-side verification.
- The current PR is draft/unmerged; no live-provider or production readiness claim is made.


## 7. Provider-side controls are not interchangeable

The official provider documentation reviewed on 2026-11-29 describes different external stop mechanisms:

| Provider | Control documented by provider | Scope and eligibility | Known limitation |
|---|---|---|---|
| OpenAI | Monthly organization/project spend limit with **Enforce a hard limit** explicitly enabled | Organization-wide or project-level; requires an authorized owner | A budget without hard enforcement, and spend alerts, only monitor. Enforcement follows tracked usage and can allow slight overage. |
| Groq | Monthly spend limit that blocks organization API access when tracked cap is reached | Organization-wide across all API keys; documented as available on paid tier for organization owners | Usage tracking refreshes every 10–15 minutes and may permit slight overage. The reviewed page does not document per-key or daily spend caps. |
| DeepSeek | Prepaid/granted account balance; read-only `GET /user/balance` reports `is_available` and CNY/USD balances; insufficient balance returns HTTP 402 | Account balance, not a documented project-scoped monthly cap in the reviewed references | The reviewed docs do not establish automatic-recharge state or a project-level monthly limit. A zero/exhausted balance blocks new requests, but a positive balance is still money available to spend. |

Official references:
- OpenAI [Managing projects and spend limits](https://help.openai.com/en/articles/9186755-managing-projects-in-the-api-platform) and [Troubleshooting API usage and spend limits](https://help.openai.com/en/articles/6614457-troubleshooting-api-usage-and-spend-limits).
- Groq [Spend Limits](https://console.groq.com/docs/spend-limits).
- DeepSeek [Get User Balance](https://api-docs.deepseek.com/api/get-user-balance/) and [Error Codes](https://api-docs.deepseek.com/quick_start/error_codes/).

None of these settings has been inspected in the owner's actual provider accounts. A general `LIVE_PROVIDER_BILLING_LIMITS_CONFIRMED=true` attestation is not sufficient evidence that each configured account has an active and appropriately scoped stop control.

## 8. Required owner evidence record per provider account

Before any live route is considered, create one owner-controlled evidence record for **each billing organization/account** that the API key can charge. Do not store API keys, full account identifiers, payment details, or screenshots containing secrets in this repository.

| Field | Evidence to record (no secrets) |
|---|---|
| Provider and billing scope | Provider name; organization/account label; exact project or organization scope used by the key; inference provider vs. publisher identity |
| Model and pricing | Exact model ID returned by the API; official price URL; rate-card version; currency; context band; processing tier; region; effective date and expiry |
| External stop control | Control type; configured amount and currency; reset interval; hard-enforcement enabled/disabled; plan eligibility; owner role that can manage it |
| Provider-specific proof | OpenAI: project/org hard-enforcement switch is ON and correct project selected. Groq: paid-tier org-wide limit saved and owner-visible. DeepSeek: `is_available`, remaining balance by currency, and auto-top-up/recharge state checked directly in the account |
| Delay and exposure | Published usage-tracking delay, possible in-flight request completion, known overage caveat, shared usage from other keys/users |
| Application buffer | Application global/provider/model/project/task limits set below the external threshold; per-call maximum and aggregate task/review ceiling approved |
| Governance and data | Data retention/training terms, region/residency, exact data-sharing grant scope, model availability and billing identity |
| Accountability | Evidence reference, verifier identity, verification timestamp, next review date, approver and explicit pilot stop condition |

The owner must use account-level evidence rather than a model-generated attestation. If a provider cannot enforce a hard stop at the required scope, record that as a residual risk and do not treat a balance check, budget alert, rate limit, or application ledger as an equivalent replacement.

### OpenAI model-price scope

The Chat Completions and Responses adapters now pin `service_tier="default"` and verify the actual returned tier. The current endpoint allowlist permits only the global `https://api.openai.com/v1` endpoint; regional host prefixes are rejected. The owner must nevertheless verify the exact model, short/long context band, prompt-cache read/write prices, and global processing price source for the current API project. If a single card is used across multiple context bands, use an owner-reviewed conservative upper input rate that covers the maximum allowed request. Do not use regional, Fast/Priority, Flex, Ultrafast, Batch, background, or hosted-tool rates with this default-only route.

The current adapters do not enable hosted tools, regional endpoints, Batch or Responses background mode. Separate per-call/per-page/per-character services such as Search/Fetch, OCR/file parsing and speech are not priced by the text-token ledger and must remain disabled until separately metered and reconciled.

## 9. Re-verification and expiry

Repeat the evidence review whenever an API key is moved to another project/account, the model ID changes, provider prices or tier behavior change, context ceilings change, billing tier/plan changes, auto top-up changes, data residency changes, or a provider reports an unexpected charge. Do not rely indefinitely on an old screenshot or attestation. The owner evidence reference should expire on a defined date and require explicit renewal before the route is enabled.


### Budget buffer calculation (owner decision; no preset amount)

A vendor-side cap can still be exceeded by requests already in flight or charges posted after the provider's tracking delay. Define:

- \(L_v\): verified vendor-side monthly stop amount, in USD.
- \(C_{\max}\): maximum conservative application reservation per provider call, in USD.
- \(N_{\text{inflight}}\): maximum number of calls that can already be accepted and finish after the stop threshold is crossed.
- \(r_{\text{other}}\): conservative combined spend rate from other API keys/users sharing that provider account, in USD per minute.
- \(\Delta t\): documented or owner-measured provider usage-tracking delay, in minutes.

A first-order minimum buffer is:

\[
B \ge N_{\text{inflight}} \times C_{\max} + r_{\text{other}} \times \Delta t
\]

The application aggregate limit should then satisfy:

\[
L_{\text{app}} \le L_v - B
\]

This is a planning bound, not a guarantee of zero overspend: provider enforcement latency and concurrent third-party usage may be uncertain. Increase the buffer where rates, other consumers, or in-flight concurrency are unknown. If \(L_v\), \(N_{\text{inflight}}\), \(r_{\text{other}}\), or \(\Delta t\) cannot be defensibly established, do not authorize the paid route. Do not configure a numerical cap from an invented estimate.

## 10. Current provider catalog, cache eligibility and usage audit (2026-11-29)

The vendor price and model catalog is mutable. The values below are a dated reference for owner review, not production configuration. Recheck the official page immediately before creating or renewing any rate card. No rate card, model allowlist, API credential or paid call is created by this section.

### DeepSeek — current text models and billable token dimensions

The current official pricing page lists these API model IDs and rates per **1 million tokens, USD**:

| Model ID | Input cache hit, off-peak / peak | Input cache miss, off-peak / peak | Output, off-peak / peak |
|---|---:|---:|---:|
| `deepseek-flash` (DeepSeek-V4.1-Flash-1017) | $0.003 / $0.006 | $0.15 / $0.30 | $0.60 / $1.20 |
| `deepseek-v4-pro` (DeepSeek-V4-Pro-0813) | $0.022 / $0.044 | $0.66 / $1.32 | $1.98 / $3.96 |

The current official pricing page says the legacy IDs `deepseek-v4-flash` and `deepseek-v4-flash-vision-exp` are still accepted but are served by V4.1-Flash and billed at the Flash rate. Prefer the current canonical `deepseek-flash` ID for new owner configuration; always compare the returned model identity with the configured model. The rate-card mapping is cache-miss input → regular input rate and cache-hit input → cached input rate. The published table has no distinct cache-write price; do not invent one or use a nonzero cache-write rate for this DeepSeek text route.

The documented peak windows are 01:00–04:00 and 06:00–10:00 UTC on weekdays, excluding Chinese public holidays. Every other time is off-peak. The application's holiday list is not a live authoritative calendar: an unlisted holiday in a peak window is conservatively priced as peak, which may overestimate but must not underestimate. The current rate card supports separate peak/off-peak miss, hit and output prices; the owner must record the exact canonical model ID and the price-page review date.

The current Chat Completions usage contract specifies:
- `prompt_tokens = prompt_cache_hit_tokens + prompt_cache_miss_tokens`;
- `total_tokens = prompt_tokens + completion_tokens`;
- `completion_tokens_details.safety_tokens`, when present, is already included in `completion_tokens`, not an additional token charge.

The normalizer retains `completion_tokens` as the billable output count and does not add `safety_tokens` a second time. The offline regression now explicitly asserts this. DeepSeek's newly documented server-tool counters are not token prices: since **2026-11-18 12:00 Beijing time**, web-search/page-fetch tool calls triggered by a model request are no longer billed as separate Search/Fetch API calls; the returned content is appended to model context and billed as model input tokens. By contrast, direct standalone Search API and Fetch API requests remain billed at $0.75 per 1,000 successful requests each.

DeepSeek separately lists file parsing/OCR at $0.225 per 1,000 pages, TTS at $0.45 per 10,000 characters, and ASR at $0.116 per audio hour (promotional prices are deliberately not used in this reference). These are independent billing units outside the current text-token ledger. The current application adapters do not send DeepSeek server tools or call direct Search/Fetch, OCR, file parsing, TTS or ASR endpoints. They must remain unavailable through the paid gateway until each unit has its own reservation, normalization, receipt and settlement support.

Official references:
- [DeepSeek Models & Pricing](https://api-docs.deepseek.com/quick_start/pricing/)
- [DeepSeek Chat Completions usage schema](https://api-docs.deepseek.com/api/create-chat-completion/)
- [DeepSeek Model Content Safety billing semantics](https://api-docs.deepseek.com/guides/safety/)

### Groq — model-specific caching and production eligibility

The current Groq model catalog distinguishes production from preview models. The page lists `openai/gpt-oss-120b` at $0.15 input / $0.60 output per 1M tokens and `openai/gpt-oss-20b` at $0.075 / $0.30; some enterprise models show “Contact Sales,” and preview models are not intended for production. This is not an exhaustive fixed price catalogue: use the current model page and the exact provider-returned model ID for every owner-reviewed rate card.

Groq's current prompt-caching documentation lists only these supported model IDs:
- `openai/gpt-oss-20b`
- `openai/gpt-oss-120b`
- `openai/gpt-oss-safeguard-20b`

For these listed models, successfully cached input tokens receive a 50% price discount, with no separate cache fee; the response reports cached usage in `usage.prompt_tokens_details.cached_tokens`. Cache hits are automatic and not guaranteed. Do not apply a cached-input discount to another Groq model merely because the normalizer recognizes the generic `cached_tokens` field. The rate-card creation path now enforces this model-specific eligibility list: a discounted Groq card must use one of the three exact IDs above and the cached-input rate must equal the documented 50% rate (rounded upward to the ledger's integer micro-USD unit). The reservation path independently revalidates the stored card before it calculates a hold, so a legacy/imported SQLite row cannot bypass the rule. Any other Groq model must use the same cached-input and regular-input rate, so a reported cache hit cannot be underpriced. Adding another eligible model requires a reviewed source update, a code allowlist change and regression tests; the usage normalizer remains provider-generic, but both card creation and reservation fail closed outside the explicit list.

The Groq model catalog, model lifecycle and caching support can change independently. Recheck both pages at every rate-card renewal:
- [Groq Supported Models](https://console.groq.com/docs/models)
- [Groq Prompt Caching](https://console.groq.com/docs/prompt-caching)

This is a dated documentation audit, not a claim that any listed model has been selected, rate-carded or enabled in the owner's account.

## 11. Immutable rate-card lifecycle and dispatch stop semantics

An owner-approved rate card is now an immutable, versioned record. SQLite triggers protect its model identity, version, all token prices, DeepSeek time-tier prices, official pricing source, owner-review evidence, currency and validity interval. The only permitted update is a one-way transition of `revoked_at` from NULL to a timestamp. A revoked card cannot be un-revoked, edited, or deleted; publish a newly reviewed version instead. The application does not expose an edit-rate-card API.

Before any provider adapter is entered, the dispatch boundary checks the referenced card for **all three providers**:
- the card has not been revoked;
- the current dispatch time remains inside its validity interval; and
- the six base token/cache rates still match the immutable values frozen into the reservation at reserve time.

A mismatch fails closed. The normal `SpendGuardedProvider` path can then release the reservation through its pre-send cancellation path because the provider adapter has not started. Direct ledger callers that bypass the guard must leave the hold unresolved and reconcile it explicitly; do not release a reservation unless it is proven unsent.

DeepSeek additionally selects the peak/off-peak prices at dispatch time and stores that selected price snapshot before network I/O. Its conservative reservation hold uses the peak rates. If a DeepSeek card is revoked or expires between reservation and dispatch, it is not dispatched. OpenAI and Groq use static card prices frozen at reservation; revocation or expiry before dispatch also blocks them.

Usage receipts bind the immutable `rate_card_id` to the exact normalized usage and the actual token-price snapshot used for settlement. The rate-card ID resolves to the immutable source URL, model/version and owner-review metadata in the rate-card table. The receipt digest is a consistency checksum, not a keyed signature. An operator with unrestricted SQLite file/DDL access can drop triggers or rewrite the database; protecting the database file, backups and schema remains part of the trusted deployment boundary.

Offline regression definitions now cover price/provenance edit denial, one-way revocation, deletion denial, static reservation snapshot preservation, revoked/expired OpenAI and Groq dispatch denial, and a changed-price row modified after dropping the DDL trigger. Existing DeepSeek revoked/expired dispatch regressions continue to cover its dynamic pricing boundary. These test definitions still require an actual supported runner before they can be claimed as passing.

## 12. Receipt-safe database schema upgrades

The zero-cache-write migration rebuilds three related tables: rate cards, reservations and durable usage receipts. This is required because receipts reference reservations, while reservations reference rate cards. SQLite updates foreign-key targets when a referenced table is renamed; rebuilding only the parent can leave a receipt FK aimed at a dropped legacy table.

The migration therefore renames the receipt child first, then the reservation and rate-card tables; creates the new parent tables; copies existing rows and frozen snapshots; recreates the receipt table with a foreign key to the new reservation table; then drops legacy child/parents in dependency order. It preserves receipt JSON, digest, recorded timestamp, reservation ID, rate-card ID, dispatch-price snapshot, project attribution and DeepSeek off-peak fields when those columns exist in the prior schema. It reinstalls receipt immutability triggers and rate-card immutability through normal startup initialization, and rejects startup if `PRAGMA foreign_key_check` reports any violation.

Do not manually rename or drop any of these tables while the service is running. Back up the SQLite database before an application upgrade and verify the backup is recoverable. The migration is transactional, but the SQLite file and its backups remain trusted deployment assets; SQLite triggers are not protection against unrestricted file/DDL access.

The focused regression is `tests/test_provider_spend_ledger.py::test_cache_write_schema_migration_preserves_receipts_and_rebuilds_foreign_keys`. It has been added but has not yet run successfully under the currently unavailable Actions runner.


## 13. Trigger schema drift and append-only accounting events


SQLite does not rewrite a pre-existing trigger when a later migration adds columns. A rate-card immutability trigger created before DeepSeek off-peak fields existed could leave those new price columns outside its protected set. On ledger startup, the application now compares the installed trigger body with the current `provider_rate_cards` columns and recreates it under a SQLite write lock whenever a column is missing from the trigger. The update and its one-way revocation condition are preserved.

The `provider_spend_events` table now has append-only UPDATE/DELETE guards. Normal application behavior creates events but does not edit or delete prior accounting/audit events. The owner should preserve database-file and backup access controls: SQLite triggers are not tamper-proof against someone with unrestricted DDL or file-level access.

New regression definitions:
- `test_rate_card_immutability_trigger_refreshes_after_new_pricing_columns_are_added`
- `test_provider_spend_audit_events_cannot_be_updated_or_deleted`

Focused command:

```bash
pytest -q tests/test_provider_spend_ledger.py -k 'immutability_trigger_refreshes or audit_events_cannot'
```

Neither test has been executed by a local or hosted pytest runner yet. Actions has previously failed before job steps because no included runner was available; do not treat these definitions as a passing test result.

## 14. Atomic legacy schema upgrade and rate-card revocation

The initial additive migration is now protected by a single SQLite `BEGIN IMMEDIATE` transaction. Project attribution columns, pricing provenance/cache-write fields, legacy rate-card revocation and migration audit events commit together. If any step fails, SQLite rolls all of those changes back and the next service startup can retry from the old schema. This closes a failure mode where columns could be committed before rate cards were revoked and audited.

The regression `test_legacy_rate_card_schema_upgrade_rolls_back_all_changes_when_audit_write_fails` simulates a failure while appending the migration audit event. It checks the DDL and revocation were rolled back, then reopens the ledger and confirms the migration can complete normally. This test definition has been added but is not yet verified by pytest.

Before deploying any future schema migration, preserve a recoverable database backup and validate the upgrade with an available test runner. This specific transaction boundary is atomic; the entire sequence of all ledger initialization migrations is not yet one global transaction.

## 15. One-time dispatch claims and owner recovery

The new `dispatch_claimed_at` field is the one-time claim that authorizes a worker to enter a provider adapter. It is distinct from `pricing_dispatched_at`: OpenAI and Groq freeze static pricing at reservation time, while DeepSeek freezes its time-tier price immediately before provider I/O. Do not interpret the pricing timestamp as proof that a provider request was sent.

The spend guard now requires the dispatch-claim capability for OpenAI, DeepSeek and Groq. The first worker that commits the claim wins; concurrent or replaying workers are blocked. A false claim result is not a pre-send cancellation: another worker may already be sending the request, so the hold must remain intact. Once claimed, the reservation cannot be released through the worker's `cancel_unsent()` path.

**Crash rule:** the claim is committed before provider I/O. If the process stops between that commit and the network call, the owner cannot prove the request was never sent. Keep the reservation unresolved, inspect provider-side usage/requests using the exact model and time window, and only then use the owner reconciliation or evidence-backed release path. The claim itself is not proof of acceptance or billing.

**Revocation ordering:** the claim and rate-card revocation both acquire SQLite write transactions. If revocation commits first, the subsequent claim is rejected. If the claim commits first, revocation cannot recall that already-authorized dispatch. Treat the transaction commit as the policy linearization point, not the later adapter return.

**Legacy upgrade:** when an old database first gains `dispatch_claimed_at`, pre-existing active `reserved` rows are conservatively marked as claimed with audit event `reservation_dispatch_claim_backfilled`. The old state cannot establish that a request was definitely unsent. This runs only when the column is added; normal restarts do not backfill new reservations. The receipt-safe zero-cache migration preserves existing claims and conservatively backfills them if it encounters an older reservation table without the field.

The following tests have been defined but are not yet verified by pytest:
- `test_concurrent_workers_can_claim_a_provider_reservation_only_once`
- `test_dispatch_claimed_reservation_cannot_be_cancelled_as_unsent`
- `test_legacy_unresolved_reservation_is_claimed_conservatively_on_schema_upgrade`
- `test_already_claimed_dispatch_is_not_sent_or_cancelled`
- `test_dispatch_claim_capability_is_required_for_all_provider_calls`

Never release a dispatch-claimed hold merely because the worker process disappeared or a local timeout occurred. First obtain durable provider-side evidence that the request was not billed or accepted. The local SQLite budget remains an application-level guard, not a provider-side hard cap.

## 16. Receipt and settlement dispatch-claim invariant

The ledger requires `dispatch_claimed_at` to be set before it will accept a durable provider-usage receipt. The same invariant is checked again when applying settlement. This applies even when a caller bypasses `SpendGuardedProvider` and attempts to use the ledger executor directly. A missing claim leaves the reservation unresolved and no receipt is created.

This is distinct from `pricing_dispatched_at`, which is only a pricing timestamp: static pricing is frozen at reservation time for OpenAI/Groq and DeepSeek's tier is frozen at dispatch time. Neither timestamp alone is enough to authorize usage settlement; the dedicated dispatch claim must exist.

Legacy active reservations are conservatively marked claimed during schema upgrade because the previous schema cannot prove whether their provider request crossed the network boundary. That migration keeps old receipts eligible for owner reconciliation while preventing an old unresolved request from being sent again.

The regression `test_usage_receipt_and_settlement_require_a_dispatch_claim` verifies that both direct receipt creation and direct settlement are rejected before dispatch claim. Other receipt tests now claim the reservation before simulating normalized provider usage. Test definitions are committed but await a functioning pytest runner.

`test_owner_reconciliation_rechecks_dispatch_claim_before_settlement` additionally simulates a valid receipt whose reservation claim was lost below the application boundary; owner reconciliation must reject it and preserve the unresolved hold.

Remember that the receipt only closes the accounting gap after it has been committed locally. A provider may have returned successfully immediately before a process dies, leaving no local receipt. In that case, use provider-side request/usage evidence and do not automatically replay the request.

## 17. Provider request IDs for usage reconciliation

When an adapter returns a provider response ID, the guarded spend path records it as nullable `provider_request_id` in the immutable usage receipt. The owner-only inspection endpoint returns this field when it passed the bounded identifier check. This helps search provider usage records or reference a specific request in a provider support case. It is not an authorization token, billing proof, guarantee that the provider exposes request-level records, or evidence that a missing local receipt means no request was processed.

The SHA-256 consistency checksum covers the request ID whenever it is present. Legacy receipts with no request ID retain their original digest representation and remain inspectable. The nullable field is added by the atomic additive schema migration; the receipt-preserving zero-cache migration copies it without changing existing usage or pricing snapshots. The normal immutable receipt triggers cover the new field.

For an unresolved reservation:
1. Inspect the receipt using the owner-only usage-receipt endpoint. Copy the provider request ID only into the authorized provider-console/support workflow; do not paste credentials, customer payloads, or secrets into GitHub.
2. Compare provider, exact model, request ID, approximate request time, and normalized usage with the authoritative provider usage dashboard or invoice.
3. If the receipt is valid but the reservation remains reserved, use the owner reconciliation operation only after confirming the stored usage and reservation identity. The operation does not contact the provider.
4. If no local receipt exists, use the provider-side usage records and the reservation time window to establish what happened. A request ID can be unavailable when the worker dies before receipt commit. Never retry or release based solely on that absence.

The request ID is supporting correlation metadata. The local checksum is not a keyed signature, and SQLite triggers do not protect against unrestricted database-file or DDL access. Restrict the ledger file and backups as trusted accounting assets.

Focused offline test command:

```bash
pytest -q tests/test_provider_spend_ledger.py -k 'provider_request_id or owner_provider_evidence or reconciliation_case or provider_evidence_checked_after_reservation or aggregate_invoice_cannot or provider_evidence_cannot_claim_a_future_check_time or case_shows_external_provider_request_id'
pytest -q tests/test_provider_spend_admin_api.py -k 'owner_reconciliation_case_api or owner_release_of_dispatch_claimed'
pytest -q tests/test_provider_spend_guard.py -k client_request_id
pytest -q tests/test_openai_compatible_chat_provider.py -k 'client_request_id or groq_prefers'
pytest -q tests/test_openai_responses_provider.py -k client_correlation_id
```

These regression definitions are source-level until executed by a working test runner; they do not authorize live provider calls or change the current `DEMO_MODE=true` release lock.

## 18. Provider usage retrieval capability audit

Before adding automated provider readers, use the current capability matrix and evidence-classification rules in [Stage 17A — provider usage retrieval capability audit](STAGE_17_PROVIDER_USAGE_RETRIEVAL_CAPABILITY_AUDIT_2026-11-29.md). Aggregate usage buckets and account balances must never be submitted as request-level evidence for a single reservation.

## 18. Joined provider reconciliation: operational procedure

Use the unified owner-only queue:

`GET /v1/owner/provider-spend/reconciliation-cases?limit=100`

It joins the outstanding reservation, the integrity-checked local receipt (if one exists), and the complete owner-recorded external evidence journal (the response displays at most the newest 20 entries). Important states:

| State | Meaning | Safe next step |
|---|---|---|
| `receipt_pending_settlement` | A valid local receipt exists; local settlement is still pending | Compare exact usage and identifiers, then reconcile |
| `dispatch_claimed_without_receipt` | The worker claimed the one-time provider handoff but did not persist a receipt | Search provider records; do not replay |
| `not_dispatch_claimed` | The ledger has no dispatch claim | Inspect local dispatch/audit state; do not infer a provider charge |
| `receipt_integrity_hold` | Local receipt failed identity, pricing, JSON or digest validation | Preserve DB and investigate; do not edit the receipt |
| `provider_evidence_integrity_hold` | At least one manually entered provider evidence row failed integrity validation | Keep the hold; investigate the complete history; a newer record does not erase the integrity failure |
| `provider_evidence_conflict` | Confirmed dispositions, provider request IDs, or usage counters disagree across records | Keep the hold and resolve the disagreement with the provider before release or settlement |

The case contains `provider_request_id` when a valid local/provider response ID exists, and `provider_client_request_id` for OpenAI reservations whose dispatch claim was committed.

### Request IDs to search

- **OpenAI client ID:** The guard sends `X-Client-Request-Id: aibiz-<SHA256(reservation_id)>` to Chat Completions and Responses. It is derived from the durable reservation, not supplied by an agent or API caller. The owner can reconstruct it from the case after a worker crash. The OpenAI API documents that this header is logged internally for supported endpoints and can help support locate a request when the server-generated `x-request-id` was not returned. If a response was saved, use the provider-generated `provider_request_id` first; the client ID is the pre-response recovery key.
- **OpenAI server ID:** the adapter prefers the SDK's `_request_id` (the `x-request-id` HTTP header). If the SDK did not expose it, it falls back to the response object's ID. Keep UTC start/end, project, model and API-key scope together when filtering dashboard Activity.
- **Groq:** use project-specific Console Logs / Usage / Metrics and the exact model/time. Chat Completions `x_groq.id` is stored as `provider_request_id` when available; it is more useful for Groq trace correlation than the OpenAI-compatible completion ID.
- **DeepSeek:** the adapter stores the response ID when exposed. The public docs reviewed document response usage and account balance, but do not establish an OpenAI-style caller-supplied correlation header or a supported per-request usage export. If the account UI does not show request-level records, ask provider support. A balance read or aggregate balance delta does not by itself establish whether one ambiguous reservation was billed.

Provider documentation:
- OpenAI: https://developers.openai.com/api/reference/overview and https://help.openai.com/en/articles/10478918-reviewing-api-usage-and-costs
- Groq: https://console.groq.com/docs/projects and https://console.groq.com/docs/api-reference
- DeepSeek: https://api-docs.deepseek.com/api/create-response/ and https://api-docs.deepseek.com/api/get-user-balance/

### Record external evidence

`POST /v1/owner/provider-spend/reservations/{reservation_id}/provider-evidence`

Required fields are:
- `evidence_source`: `provider_console`, `provider_usage_export`, `provider_support_case`, or `provider_invoice`.
- `disposition`: `usage_confirmed`, `not_billed_confirmed`, or `inconclusive`.
- `evidence_reference`: stable, non-secret reference to the source record/case/export.
- `checked_at`: timezone-aware time when the owner checked the provider source.
- `provider_request_id`: optional provider-generated ID when available.
- `usage`: required normalized counters only for `usage_confirmed`; must be absent for other dispositions.

The record is immutable and contains provider/model, evidence source/disposition/reference, checked/recorded times, owner identity, optional request ID, optional normalized usage, and a SHA-256 consistency digest. Evidence may also be appended to a committed or overage reservation solely to compare later provider records against the already-settled immutable local receipt; differing usage counters or request IDs are rejected by reconciliation. Released reservations are not reopened by evidence entry. The timezone-aware check time cannot predate the reservation/dispatch claim or postdate the evidence recording time. It is explicitly labelled `owner_attested_not_provider_signed`. The API does not fetch or cryptographically authenticate the provider source. Do not store screenshots, raw invoices, account secrets, keys, or customer content in GitHub; keep the referenced source in the owner's controlled records.

### Apply confirmed usage when the local receipt is missing

`POST /v1/owner/provider-spend/reservations/{reservation_id}/reconcile-provider-evidence`

Supply the evidence ID. The operation requires:
- the reservation still be unresolved and dispatch-claimed;
- every evidence row in the reservation history to pass integrity validation;
- no not-billed-confirmed row, differing provider request ID, or differing usage-confirmed counter set to conflict with the selected usage evidence;
- normalized usage counters to match the TokenUsage contract;
- if a local receipt already exists, exact usage equality and equality of both request IDs whenever both are present. If a valid external record provides a provider ID while the immutable local receipt has none, the joined case exposes the external ID without altering the receipt.

When there is no local receipt, the service creates one using the reservation's immutable, dispatch-time pricing snapshot, then settles it. The audit trail identifies the owner and external evidence ID. It makes no provider call, no second dispatch, and no additional provider-sharing authorization. Repeating the same evidence is idempotent but still verifies it against the existing settled receipt; mismatched evidence is rejected even after settlement. The import and final settlement each re-read the complete evidence journal under SQLite's BEGIN IMMEDIATE write lock. The normal provider-response path persists the receipt first; if contradictory external evidence exists at settlement time, the receipt remains durable and the reservation stays unresolved.

### Release only with provider not-billed evidence

A dispatch-claimed reservation may no longer be released based on a free-text incident reference alone. Record a `not_billed_confirmed` evidence row and pass both the same `evidence_reference` and its `provider_evidence_id` to:

`POST /v1/owner/provider-spend/reservations/{reservation_id}/release`

A `usage_confirmed` or `inconclusive` evidence record cannot release the hold. The complete evidence journal must be integrity-valid and internally consistent: an earlier usage-confirmed finding, differing request IDs, differing usage counters, or any invalid historical row blocks release even when a newer not-billed record is supplied. An inconclusive entry does not override an earlier consistent definitive record. The evidence check time must be at or after the dispatch claim. An aggregate `provider_invoice` source is rejected for `not_billed_confirmed`; any reservation that already has a durable usage receipt must be settled/reconciled or investigated and cannot be released. A monthly aggregate invoice, unchanged account balance, missing dashboard line or local timeout is not enough to establish that a particular request was not billed. Where provider records are not sufficiently granular, keep the reservation unresolved and request clarification from provider support.

This evidence process records owner findings; it does not convert them into provider-signed proof. Hashes and ordinary SQLite immutability triggers provide tamper detection against normal application operations but do not protect against unrestricted database-file or DDL access. Treat the ledger and backups as sensitive accounting assets.



### OpenAI aggregate Usage/Costs retrieval (Stage 17C)

The application now has an owner-only aggregate reader. It is separate from the normal OpenAI inference key and separate from the request-level reservation ledger.

**Default state:** `OPENAI_AGGREGATE_READS_ENABLED=false`. Do not set it to true as part of routine deployment. The separate `OPENAI_ADMIN_API_KEY` is required only when an owner deliberately enables this feature. Keep it in the runtime's non-versioned secret store; never put it in source control, an issue, a prompt, a command-line argument, or a log. The key may have broader administrative authority than the GET operations used here: the client sends GET requests only, but the application cannot inspect or prove the key's provider-side permissions.

Enabling requires all of the following to be configured in the server environment:
- `OPENAI_AGGREGATE_READS_ENABLED=true`;
- a separate `OPENAI_ADMIN_API_KEY` (minimum 32 characters);
- the existing `OWNER_ADMIN_API_KEY` and `OWNER_APPROVER_ID` owner control plane.

Before enabling, the owner must verify in the OpenAI organization that the Admin key is bound to the intended organization and that its access is appropriate. The request's `scope_reference` is a caller-provided label; it does not authenticate or select the organization bound to the key.

The owner endpoint is:

`POST /v1/owner/provider-spend/openai-aggregate-observations/retrieve`

It also requires the owner-admin bearer key (over HTTPS or loopback) and an explicit `"confirm_provider_read": true` in each request body. Without the server flag, the separate Admin key, owner authentication, or per-request confirmation, no provider GET occurs.

Example Completions Usage request (illustrative IDs and timestamps only):

```json
{
  "confirm_provider_read": true,
  "query_reference": "openai-usage-monthly-202611",
  "metric": "completions_usage",
  "scope": "project",
  "scope_reference": "proj_example_001",
  "window_start": "2026-11-01T00:00:00Z",
  "window_end": "2026-11-02T00:00:00Z",
  "bucket_width": "1d",
  "group_by": ["project_id", "model"],
  "project_ids": ["proj_example_001"]
}
```

For project scope, include exactly one matching `project_ids` value; for API-key scope, include exactly one matching `api_key_ids` value. Organization scope still uses the organization attached to the Admin key; the reference string is only a label. Query windows must be complete UTC buckets and end before the retrieval time. Current safety caps are 1 day for minute Usage, 7 days for hourly Usage, 31 days for daily Usage, and 180 days for daily Costs; page sizes do not exceed the provider's published maxima.

For Costs, use `"metric": "costs"` and `"bucket_width": "1d"`; Costs only supports daily buckets. Filter by `project_ids`, `api_key_ids`, or exact `line_items` as appropriate. The reader uses decimal arithmetic and stores an exact monetary amount in integer microunits.

A successful call writes each returned bucket/group to the separate aggregate journal. Check `retrieval_complete`; partial pages remain incomplete, and an empty successful page set creates no observation (not a synthetic zero). Responses explicitly mark `settlement_eligible=false` and `request_level_evidence=false`. Never use these aggregate rows to settle or release a reservation. Provider Usage/Costs endpoints are organization aggregates, not per-reservation lookup services.

No real Admin key was added to this repository, no live provider read was executed by this implementation work, and this runbook is not an authorization to enable the feature.


### Groq Enterprise Prometheus metrics (Stage 17D1; connector not implemented)

Groq's official guide documents an Enterprise-only Prometheus-compatible organization metrics endpoint:

\`https://api.groq.com/v1/metrics/prometheus\`

It authenticates with a Groq API key in a Bearer header and documents \`/api/v1/query\`, \`/api/v1/query_range\`, and supporting metadata paths. Published metrics are labelled by model and project. Token and request series carry the \`rate5m\` suffix.

**This is not yet integrated.** Enterprise entitlement and the key's permissions must be verified in Groq Console before a future owner-authorized connector is enabled. The docs do not prove that an API key is limited to read-only metrics access. Do not put a Groq key in the OpenAI Admin key setting or reuse an unrestricted inference key automatically.

Treat \`rate5m\` as a sampled rate, not an exact usage bucket. Do not multiply it by 300 and use that as a billable token total, invoice total, or request-level receipt. Groq's project Console separately documents project usage, costs, logs, and a Reader role for read-only Console inspection; this does not prove the same role scope for the Prometheus endpoint. The published metrics page does not document an aggregate monetary-cost series. No request-level usage lookup is established by this metrics API.

### DeepSeek current-balance snapshots (Stage 17D1; separate contract not implemented)

DeepSeek \`GET /user/balance\` reports current availability and balance amounts in CNY and/or USD: total, granted, and topped-up balances. It is not a historical usage API or invoice ledger. Never convert a difference between two balance snapshots into spend; deposits, grants and other balance adjustments can change the result.

DeepSeek response usage should continue to be recorded from the completed response when it is locally received. The Responses API documents cached input and reasoning-token breakdowns plus optional server-side search/fetch counts. Initial streaming events may have null usage; use the terminal event's final usage object.

A future balance monitor must store \`ProviderAccountBalanceObservation\` records in a distinct account-balance journal, with fetch time/currency/balance components. Do not store balances in the token/cost aggregate journal and do not link them to local reservations.
