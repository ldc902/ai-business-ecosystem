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
