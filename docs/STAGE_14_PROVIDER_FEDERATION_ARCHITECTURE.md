# Stage 14 — Multi-provider agent federation architecture and release gates

**Prepared:** 29 November 2026  
**Status:** architecture assessment and integration plan. No new live provider, model account, API key, network call, external action executor, or deployment is activated by this document.

## 1. What already exists

The default-branch application is not starting from zero:

- `src/ai_company/providers.py` implements an OpenAI-compatible asynchronous chat-completions gateway. Its provider configuration supports OpenAI, DeepSeek, and Groq base URLs and model IDs through one client interface.
- `src/ai_company/config.py` maps council roles to providers. The default routing is DeepSeek for primary research and business strategy, Groq for red-team critique, and OpenAI for executive synthesis. A secondary researcher can be assigned to a different provider.
- `src/ai_company/agents.py` runs primary research and strategy concurrently, optionally obtains an independent second research response, then passes those structured outputs to a critic and executive synthesizer. It records provider/model labels, token counts, disagreements, failures, and collaboration metadata.
- Role outputs are parsed against strict schemas. Evidence claim IDs and exact source excerpts can be attached from the claim ledger, and citation tuples are validated deterministically. Exact excerpt matching establishes traceability, not semantic correctness.
- The application has a SQLite task store, audit events, bounded work queue, owner approval primitives, common-pattern PII/secret screening, and a separate owner-control plane.
- `DEMO_MODE=true` is the default and prevents all model-provider network calls even when credentials are present. No provider credentials or provider-side spending caps are configured in the inspected project state.

This is a real foundation for multi-provider deliberation: separate model calls are routed by role and exchange bounded, structured outputs through the orchestrator. It is not unrestricted agent-to-agent chat, and the models are software services rather than conscious people.

## 2. Critical integration gap — no provider-neutral monetary guard on the existing council

The current mainline `LLMGateway.complete()`:
- bounds each output through `MAX_OUTPUT_TOKENS_PER_AGENT`;
- bounds a review to four required calls and at most one optional secondary call;
- has a request timeout and disables SDK automatic retries;
- records prompt/completion token counts after the call.

These are useful operational limits, but they are **not a monetary budget**. The gateway has no pre-call reservation against a provider/model-specific price card, no aggregate daily/monthly provider-cost ledger, and no atomic reservation that prevents concurrent requests from exceeding a spend cap. Token usage recorded after a call cannot prevent the cost of that call.

The readiness check currently requires at least two configured provider routes and operator attestations that provider billing limits and data-sharing/retention have been reviewed. Those attestations are not an independently verified or enforced provider-side budget. This is explicitly not sufficient to turn on paid multi-provider operation.

PR #101 now wires the SQLite spend ledger and a separate review-scoped sharing ledger into the business council's `LLMGateway`, both the direct FastAPI path and the standalone queue worker. A review receives one aggregate `per_task` cap; each role invocation reserves against global per-call/daily/monthly, provider daily/monthly, exact provider/model daily/monthly, and task-level limits, then settles normalized provider usage. Exact provider/model routes and one-use-per-role prompt grants are checked before dispatch. The software-development-agent factory now supports per-role OpenAI Responses, DeepSeek Chat Completions, and Groq Chat Completions routes while reusing the same spend executor and exact-payload sharing boundary across all selected providers. It defaults every development role to OpenAI and denies all development routes when any selected provider lacks a configured credential/model. This remains draft code, not a live multi-provider session; repository tests, migrations, and external account limits must be independently validated.

**Release decision:** the draft branch now connects the business council's direct API and queue-worker paths to the guarded provider gateway and the shared SQLite spend ledger; the development-agent path retains its separate exact-prompt consent gate while using the same spend-ledger contract. This closes the first code-integration gap, not live readiness. Keep live calls disabled until the complete repository suite and migration tests execute, all routes pass integration checks, exact model billing identity is verified, and owner-side provider spending limits are independently confirmed. Unknown pricing, unpriced usage categories, or ambiguous responses must fail closed.

## 3. Target federation model

### Provider adapters and capability registry

Implement a common provider contract with:
- provider ID, model ID, API/version, endpoint region, and adapter version;
- supported input/output modalities and structured-output capability;
- context and output limits, tool-call capability, streaming support, and known limitations;
- timeout, rate-limit behavior, usage reporting, and cancellation semantics;
- data-retention/training terms, available residency options, and approval status;
- current effective-dated pricing with currency, input/output/cached-input categories, and other billable dimensions.

Do not assume all OpenAI-compatible endpoints implement identical parameters, content types, usage details, or semantics. Keep a compatibility test per provider/model family. Never substitute a model silently when a route fails.

### Agent contract and communication protocol

Each agent receives:
- a role and versioned system contract;
- a bounded objective, constraints, and allowed evidence IDs;
- a task ID, deadline, call/round limit, token ceiling, and cancellation signal;
- an explicit data classification and provider-sharing grant;
- a typed input envelope and required output schema.

Each result returns:
- provider/model and adapter version;
- validated structured output plus raw-output digest;
- token/usage metrics and a normalized cost estimate;
- evidence citations and deterministic validation outcome;
- failure/retry/timeout status;
- disagreements, assumptions, and unresolved evidence gaps.

Use the orchestrator's event log as the shared communication channel. Agents may critique or request bounded revisions, but must not enter unbounded loops. The protocol should preserve minority opinions and source provenance; consensus is never a substitute for evidence.

### Shared memory

Store task state, decisions, approved project facts, model outputs, evaluations, and audit events separately. Each memory record must contain provenance, sensitivity, retention, access scope, expiry, and deletion policy. Do not share customer-confidential or regulated data across providers merely because they are connected to the same council.

### Cost and usage control

Before every paid call:
1. Resolve the exact provider and model ID; reject unknown aliases.
2. Resolve the exact, current rate card and all billable usage dimensions.
3. Estimate a conservative worst-case cost from bounded input and output; include cache-write, image/audio/video, tool, regional, and other provider-specific charges where relevant.
4. Atomically reserve against global, provider, model, project, and logical-task daily/monthly limits.
5. Require a provider-side spending limit or equivalent account control, independently checked by the owner.
6. Require a data-sharing grant for the exact provider, model, task, data scope, prompt/content hash, and expiry.
7. Dispatch with automatic retries disabled unless a safe idempotency strategy is documented.
8. Reconcile reported usage and price after the response; retain ambiguous reservations until reconciled.
9. Halt when pricing, usage, currency conversion, account cap, or response accounting is ambiguous.

Do not treat a prompt-token limit, per-review call count, or application ledger as a provider billing cap. Do not enable auto top-up or paid subscriptions without explicit owner authorization.

### Tool permissions and real-world execution

Use separate capability tiers:
- Tier 0: read-only research and local analysis.
- Tier 1: draft a proposed change, message, listing, or financial record.
- Tier 2: stage a reversible local action for approval.
- Tier 3: execute an allowlisted external action after the relevant owner approval and policy checks.
- Tier 4: financial, legal, identity, account, public publishing, or money-movement actions remain owner-only unless a legally valid delegated authorization and auditable control system are later established.

Model prompts cannot grant themselves permissions. A reviewer/critic cannot approve its own work. Provider keys and owner-admin credentials must never enter agent context. The software-development agent remains proposal-only until a hermetic verifier and isolated executor are independently reviewed.

## 4. Evaluation before claims of superiority

Measure each provider/model on a fixed, versioned task set:
- task-specific quality and schema validity;
- grounded factuality and citation support;
- privacy/safety violations and refusal correctness;
- latency percentiles, timeout rate, and availability;
- actual cost per accepted task, not only cost per token;
- retry rate, output repair burden, and human override rate;
- disagreement quality and whether critique finds meaningful failure modes.

Benchmark against named competitors and simpler baselines. Do not claim the ecosystem is globally superior based on agent count, self-reported model confidence, or consensus.

## 5. Delivery phases

### Phase A — preserve the current safe baseline
Keep `DEMO_MODE=true`, maintain existing provider routing metadata, retain the no-retry behavior, and do not configure live keys or budgets.

### Phase B — shared provider-neutral policy layer
Define the adapter/capability contract, effective-dated rate-card schema, atomic reservation interface, usage reconciliation contract, and provider-specific data-sharing grant. Add provider contract tests for OpenAI, DeepSeek, and Groq using fakes/mocks only. Unknown or incomplete price cards must block dispatch.

### Phase C — integrate and validate
Complete repository-level tests for the already wired business-council API and worker paths; exercise the zero-cache-write-rate migration against an existing SQLite database, provider timeout, partial usage, rate-card expiry, model alias drift, idempotency, concurrency, and ambiguous failures. Preserve the separate exact-prompt gate for development-agent calls. Do not use real provider credits for unit tests.

### Phase D — controlled live pilot
Only after the owner independently verifies provider account spend limits, data-retention terms, keys, model IDs, and approval settings may one low-risk public-business-information task be called. Set a tiny bounded ceiling, monitor real invoices/usage, and stop after the first successful controlled evaluation. No customer confidential data is used in this pilot.

### Phase E — bounded business operations
Connect the agent council to approved product, CRM, fulfilment, support, and finance workflows one at a time. Keep account identity/KYC, platform terms, customer outreach, public listing publication, contracts, purchases, refunds, and fund transfers behind human authorization.

## 6. Current release gates

- [x] Three provider identifiers configured in mainline: OpenAI, DeepSeek, Groq.
- [x] Role-based routing and bounded multi-role critique protocol.
- [x] Demo mode is default and no-network.
- [x] Structured schemas, bounded task queue, privacy pattern screening, evidence provenance, and audit events exist.
- [ ] No live provider credentials or provider-side spend limits are configured.
- [x] Provider-specific reviewed token-rate cards, atomic reservations, per-call/global/provider/model/project/task budgets (single server-bound project ID), and multi-call review aggregation are wired into the direct and queued-worker business-council gateway on draft PR #101.
- [x] Exact role/provider/model review-sharing grants, one use per role, payload byte ceilings, expiry, revocation, and prompt-hash audit are wired before council dispatch.
- [x] OpenAI, DeepSeek, and Groq text usage normalization is connected to the gateway; missing/inconsistent usage and positive unpriced token dimensions fail closed.
- [ ] The complete repository test suite and SQLite migration tests must execute successfully; GitHub Actions has not allocated a runner, and no local suite result is yet available.
- [ ] No independent lineage attestation or third-party provider/model identity verification.
- [ ] No deployed worker/runtime or external action executor is connected.
- [ ] No live cross-provider evaluation benchmark or real customer evidence has been recorded.

**Bottom line:** the system already has a multi-provider council architecture. The next hard engineering milestone is not adding more agent personalities; it is safely unifying provider adapters, monetary budgets, privacy grants, provenance, evaluation, and auditable execution. Keep the short-term revenue path separate from this long-term foundation.


## 7. November 29 implementation note — integrated draft controls, not live readiness

The draft branch now contains a bounded first step toward the shared cost policy:

- Rate-card registration accepts only the three text-chat providers already configured by the business council: `openai`, `deepseek`, and `groq`. Each card remains bound to an exact provider/model, an approved HTTPS pricing-domain source, a version, a review reference, an owner reviewer, and a finite validity window. No live card or price has been provisioned by this code change.
- A logical review task may reserve multiple role invocations. Each invocation still needs a globally unique idempotency key, so retrying the same invocation cannot create a second hold. The `per_task` cap aggregates the estimated and settled costs of every reservation using the same task ID.
- Spend and exact-prompt data-sharing task identifiers now accept the UUIDs generated by the business orchestrator. This removes a task-ID format mismatch; it does not grant any new data-sharing permission.

- The business council now constructs the spend and review-sharing ledgers in the API process and in the independent queue worker against the same database path. The gateway wraps each configured text-chat provider in `SpendGuardedProvider`; live requests require a review task ID, reserve before provider-client creation, consume a role grant for the exact provider/model, normalize returned usage, and settle only after a consistent response. If the provider dispatch may have happened but usage is missing or invalid, the reservation remains unresolved for reconciliation; there is no automatic retry or pre-send release.
- `MAX_REVIEW_SPEND_MICRO_USD` is an explicit per-review ceiling and defaults to `0`; live readiness rejects a zero/negative value. Each review also still needs exact rate cards and global, provider, and model-level per-call/daily/monthly limits, which are not provisioned in this branch.
- DeepSeek/Groq text rate cards may set non-applicable cache-write prices to zero. Settlement now fails closed if the provider reports a positive cache-write count for a zero-priced category. An atomic SQLite table rebuild preserves old rate cards and reservation references when upgrading from the old positive-only schema; tests cover this migration and unresolved reservation behavior.
- Provider request output limits now use `max_completion_tokens` for OpenAI/Groq and `max_tokens` for DeepSeek, reflecting their current Chat Completions schemas. The adapter also requires the response's model ID to equal the exact configured/rate-card model; a mismatch retains the reservation for reconciliation. The normalizer validates token fields at their documented paths and rejects malformed or array-shaped usage-detail objects.
- Deterministic tests have been added for DeepSeek/Groq card registration, unsupported provider rejection, UUID scopes, multi-reservation aggregation, and a subsequent role reservation after settlement. A pre-existing undefined test-clock reference in the data-sharing test helper was corrected.

- A deterministic gateway end-to-end test uses the real SQLite spend and review-sharing ledgers with a fake SDK response; it asserts that the exact role grant is consumed and the provider reservation settles, without contacting a provider. Separate tests cover model-ID mismatch and unresolved reservations, malformed token-field locations, and SQLite migration preservation. These tests are committed but not executed yet.

- A standalone `usage_normalizers.py` maps OpenAI `cached_tokens`/`cache_write_tokens`, DeepSeek `prompt_cache_hit_tokens`/`prompt_cache_miss_tokens`, and Groq `cached_tokens` into the shared `TokenUsage` contract. It validates required totals, validates DeepSeek hit/miss reconciliation, and rejects positive token fields outside the currently priced text-token contract. Nonzero audio/image/video or other unsupported token dimensions cannot be silently dropped. See the official [OpenAI Chat Completions usage schema](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create), [DeepSeek Chat Completions usage schema](https://api-docs.deepseek.com/api/create-chat-completion/), and [Groq prompt-caching usage guide](https://console.groq.com/docs/prompt-caching). An earlier isolated harness exercised the initial mapping cases, but the stricter path-validation cases added afterward have not been run. No claim of repository-suite success is made.

**Still blocked:** this is an integrated draft implementation, not verified live readiness. `DEMO_MODE=true` remains the default; live startup remains unconditionally blocked by `business_council_live_mode_locked_pending_validation` until the test suite passes and account-side controls are checked. No production rate cards, global/provider limits, API credentials, or provider-side billing caps have been provisioned. The ledger prices text tokens only; image/audio/video/tool dimensions are not supported. Server-bound project per-call/daily/monthly scopes are now represented alongside exact provider/model daily and monthly budgets. Project identity currently represents one configured application project; multiple independently budgeted projects still need an owner-controlled registry and trusted task-to-project assignment. Project-scope and reservation-column migrations preserve existing limit rows and leave legacy reservations unattributed; these migrations and the new tests have not yet executed. The new migration that relaxes non-applicable cache-write price dimensions while preserving reservations has tests committed but has not yet executed. Exact review grants authorize only public-business-information tasks and one prompt per approved role, with a one-hour maximum; this is a narrow explicit request consent, not a general-purpose DLP classifier. Provider-side hard caps and model/alias billing identity still require independent owner verification. GitHub Actions jobs are failing before runner allocation; the full repository suite has not run locally in this session.

No provider API key, model request, credit purchase, billing change, rate card, or live spend limit was created by this implementation slice. `DEMO_MODE=true` remains the default, and PR #101 remains a draft proposal.


## 8. November 29 implementation note — server-bound project spend scope

The feature branch now carries a server-owned project identifier from configuration into every guarded provider request:

- `PROVIDER_SPEND_PROJECT_ID` defaults to the stable slug `ai-business-ecosystem`, is validated as a lowercase identifier, and is injected by the API gateway, standalone worker gateway, and per-role multi-provider development-agent factory.
- The identifier is not accepted from an API request body. `SpendGuardedProvider` binds it into the immutable `GenerationRequest` snapshot and rejects any conflicting caller-supplied identity. Provider adapters continue to receive the same text prompts; the project identifier is accounting metadata only.
- Each new project-bound reservation requires owner-configured **per-call, daily and monthly** project limits in addition to the pre-existing global, provider, model and task scopes. The reservation uses the existing `BEGIN IMMEDIATE` transaction, so concurrent calls cannot independently spend past the same project budget.
- Project aggregation is keyed across providers and models, while per-call scope enforces a maximum hold for one invocation. A request without a project identity does not inherit one from user content; live service wiring always supplies the configured project identity and live-readiness checks require it.
- SQLite now stores the optional project ID on each reservation and provides a project usage index. Migrations preserve all pre-existing limits and leave historical reservations with `project_id=NULL`; their past costs are not guessed into the currently configured project. The existing cache-write pricing table rebuild also preserves the new project attribution column.
- The owner-only spend-limit API accepts a `project` scope and validates identifier/period rules. The executor still has no administrative setter capability.

This is **application-level accounting**, not a provider billing cap or hard spend control at OpenAI, DeepSeek or Groq. Provider-side account caps and rate cards still need owner verification. The configured default currently represents one logical application/project; multiple independently budgeted business projects will need an owner-controlled project registry and explicit trusted task-to-project assignment, not caller-chosen project names.

Deterministic tests have been added for project isolation, required project limits, invalid IDs, scope migration preservation, legacy reservation-column migration, owner API validation and gateway injection. **They have not been executed yet** because GitHub Actions runner allocation remains blocked by issue #102 and no local test runner has been used in this implementation pass. Keep `DEMO_MODE=true`, keep PR #101 draft, and do not claim live readiness.


## 9. Development-agent provider routing — 29 November 2026

The proposal-only development orchestrator now routes each of four roles independently:
- architect;
- implementer;
- test engineer;
- reviewer.

Explicit environment settings select OpenAI, DeepSeek or Groq for each role. The defaults remain OpenAI for all four. OpenAI uses its stateless Responses adapter; DeepSeek and Groq use the existing compatible Chat Completions adapter and provider-specific usage normalization. A single adapter is reused for multiple roles assigned to the same provider.

The factory shares one spend executor and one exact-payload data-sharing executor across all selected providers. It fails closed for all development roles if demo mode is on, required owner/application controls are missing, or any selected provider route lacks its exact credential/model. Each request still requires the provider/model rate card, budget scopes, and exact prompt/task/provider/model authorization. The preview path exposes provider/model metadata without a model call.

No provider API key, rate card, budget, consent grant, or live request was activated. The new routing is an integration capability, not proof of real cross-provider collaboration or independent model identity. Meta/Llama is not treated as a Meta API when inference is actually hosted by Groq or another provider; publisher and inference provider remain separate identities.


## 10. Compatible-adapter endpoint and request hardening — 29 November 2026

The shared Chat Completions adapter now treats its base URL as a security boundary because it sends the configured provider API key through the SDK client.

The adapter accepts only these exact HTTPS endpoint identities:
- OpenAI: `api.openai.com/v1`
- DeepSeek: `api.deepseek.com`
- Groq: `api.groq.com/openai/v1`

It rejects a mismatched host or path, HTTP, nonstandard port, embedded URL credentials, query string, fragment, and unsupported provider identifier before the SDK client is constructed. OpenAI's separate Responses adapter retains its own stricter endpoint validation.

The adapter also supports injected clients/client factories for offline contract testing. The default SDK client is constructed with retries disabled. The request parameter stays provider-specific:
- OpenAI and Groq use `max_completion_tokens`;
- DeepSeek uses `max_tokens`.

This mapping is based on the current official references:
- [OpenAI Chat Completions create reference](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create) documents `max_completion_tokens` and marks `max_tokens` deprecated.
- [Groq Chat API reference](https://console.groq.com/docs/api-reference) documents `max_completion_tokens` and `max_tokens` as deprecated.
- [DeepSeek Chat Completions reference](https://api-docs.deepseek.com/api/create-chat-completion/) documents `max_tokens`.

A new offline contract-test module covers exact endpoint routing, rejection of unapproved base URLs, token-parameter selection, model allowlisting/response identity, normalized usage, empty/non-text outputs, sanitized provider errors, one-call/no-retry behavior, and client cleanup. All tests use fake clients and synthetic token usage; they do not require credentials or network access.

These are test definitions only. CI run [46237594039](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46237594039) for source/test commit `7c2a3e2b74e45fa102b683848a14305e5bf1be8d` failed before the Python 3.11 or 3.12 jobs produced any steps. The tests have not been executed on a GitHub runner or in this session. The implementation remains draft, live-provider-disabled, and unmerged.

## 11. Synthetic evaluation contract — 29 November 2026

The development-agent package now contains an offline evaluation contract for a versioned synthetic task suite. It accepts completed `GenerationResponse` values as input and does not make provider calls. Explicit phrase and JSON assertions produce a reproducible basis-point score; latency is measured separately. Results retain canonical case/suite SHA-256 fingerprints, output SHA-256 digests and normalized token counts, not raw prompts or model output. Aggregates remain separated by exact provider, model and adapter version.

This is an auditable scoring primitive, not a semantic factuality detector or proof of provider superiority. It does not estimate cost: future cost analysis must use the exact effective provider/model rate card and settlement snapshot already enforced by the spend ledger. A future runner, if separately approved and reviewed, must invoke only the shared `SpendGuardedProvider` and exact-payload authorization path. No raw provider adapter path, live runner, or alternate budget/consent mechanism is introduced here.

Contract and usage details are in `docs/STAGE_15_SYNTHETIC_EVALUATION_HARNESS.md`. New regression tests are committed but have not been executed in this environment; Actions jobs are still blocked before runner allocation. No provider request, key, grant, rate card, spend reservation, or payment was created.


## 12. Preview-first guarded synthetic benchmark runner — 29 November 2026

The Stage 15 benchmark implementation now contains both the deterministic scoring contract and a separate `GuardedEvaluationRunner`.

The runner accepts only `SpendGuardedProvider` instances—never raw provider adapters. Its `from_development_orchestrator()` constructor borrows the exact route objects already used by the development agents, ensuring the same spend and data-sharing executors are reused rather than recreated. Its read-only `preview()` binds the exact synthetic case, suite/case fingerprints, provider/model route, adapter label, task ID, idempotency key and system/user-prompt hash/byte count. That preview gives the owner the exact tuple needed to configure one narrow data-sharing grant; the runner does not create grants or rate cards.

`execute()` defaults to disabled and requires an explicit dispatch flag. When deliberately enabled by a caller, it dispatches sequentially through the existing guarded provider wrapper; every invocation still must pass its privacy scan, spend reservation, exact-payload grant, dispatch-time pricing snapshot and usage settlement. A run is capped at 30 provider dispatches and five trials per case. Failures are surfaced as sanitized error codes; no retries or automatic provider fallback are performed. Per-provider execution summaries use all planned calls as the denominator for dispatch success, while the separate quality acceptance rate applies only to successful responses. The evaluator stores hashes and metrics rather than raw response text.

Tests use fake wrapped adapters plus fake spend/data-sharing gates. They do not use provider keys or call a network. This session did not invoke `execute(dispatch_enabled=True)`, provision any grant/rate card/limit, or contact a provider. The 30 evaluator/runner test functions are committed but still unexecuted because Actions jobs fail before runner allocation.

**Important:** the opt-in execution code is not authorization to run a benchmark. Actual dispatch remains contingent on successful testing, independent gate review, owner-reviewed previews, exact rate cards/limits/grants, verified provider-side billing caps and retention terms, and explicit owner action. Provider/model metadata is still declared provenance, not cryptographic identity proof.
