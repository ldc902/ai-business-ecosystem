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
