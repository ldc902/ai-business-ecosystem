# Stage 12D — Multi-agent development foundation

**Status:** initial implementation staged on `feat/multi-agent-openai-foundation`; mock-based offline tests are present but branch CI has not executed. No live provider calls, private repository source transfer, paid usage, deployment, or merge have been performed.

## Objective

Introduce a separate software-development-agent foundation without changing the existing business opportunity council. The first adapter is OpenAI Responses, with provider-neutral request/response contracts and an explicit spend/data-sharing boundary. Development roles now support individually configured OpenAI, DeepSeek and Groq routes; the defaults remain OpenAI for all four roles. Additional providers require an implemented adapter, normalized usage, reviewed pricing and contract tests.

## Included in this stage

- Provider-neutral request/response types and a provider protocol.
- An OpenAI Responses adapter using `AsyncOpenAI.responses.create`.
- Stateless requests with `store=False`, no tools, disabled parallel tool calls, and SDK retries disabled.
- Exact configured model enforcement, HTTPS hostname/port validation, and sanitized provider errors.
- Strict usage parsing: missing usage is rejected; input/output/total counts must be valid non-negative integers; total must equal input plus output; cached input, cache-write input, the 30-minute and 12-hour cache-write split, and reasoning details are validated against their parent token totals. OpenAI cache reads and cache writes are priced as distinct categories.
- A spend-guard wrapper whose default policy denies paid calls before contacting the provider.
- A persistent SQLite spend ledger prototype with exact provider/model rate cards, owner-reviewed official pricing references, atomic USD micro-unit reservations, per-call/task/provider/global limits, usage settlement and overage accounting.
- An exact-payload data-sharing ledger: task, provider, model, SHA-256 prompt-pair hash, byte ceiling, expiry and bounded use count.
- A guarded provider wrapper requiring common-pattern secret/PII screening, a spend reservation, and a matching owner data-sharing grant before invoking the model adapter. The default spend and data-sharing gates both deny. The existing scanner blocks common credentials, emails, phone numbers, identity/bank/card patterns and rejects each prompt field above 20,000 characters; this is not a complete privacy classifier. The wrapper snapshots a validated request into a fresh immutable base object before screening or authorization, preventing subclass attribute changes from creating a time-of-check/time-of-use gap between the privacy scan and the outbound payload.
- Development task contracts for architect, implementer, test engineer, and reviewer roles.
- Deterministic task dependency layers, bounded task counts, explicit path allowlists, patch-size limits, and reserved secret/configuration paths.
- Regression tests using fake model clients plus a temporary SQLite spend ledger with synthetic test prices.

## OpenAI SDK compatibility

The Responses API support was added to the official Python SDK in version 1.66.0 (11 March 2025). The project dependency floor is raised from 1.50 to 1.66.0. The dependency upper bound remains below 3.0 so a new unreviewed major version is not admitted automatically.

Official references:
- https://github.com/openai/openai-python/releases/tag/v1.66.0
- https://developers.openai.com/api/reference/python/resources/responses
- https://developers.openai.com/api/reference/python
- https://developers.openai.com/api/docs/pricing
- https://developers.openai.com/api/docs/guides/prompt-caching

## Paid-use safety

The new `DenyAllProviderSpendGate` is the default. It blocks requests before the OpenAI adapter is called. No production rate card, budget, API key, live mode, or paid usage is configured by this stage. The test suite uses synthetic rates only.

The new `ProviderSpendLedger` is a SQLite reservation-ledger implementation. **The v1 price schema is restricted to OpenAI only.** It uses immutable versioned rate cards for exact provider/model pairs, integer USD micro-units, and atomic `BEGIN IMMEDIATE` reservations. An OpenAI card contains separate rates for standard input, cached input, generic cache writes, 30-minute cache writes, 12-hour cache writes, and output. The generic cache-write fallback rate must be at least the maximum of the 30-minute and 12-hour rates, so aggregate-only usage cannot be under-settled. Anthropic, Gemini, DeepSeek and Groq spend cards are denied until their provider-specific cache-write, dynamic pricing and usage categories are represented and tested. It reserves the full output-token ceiling and a conservative input-token estimate derived from UTF-8 prompt bytes plus framing headroom. Daily and monthly usage is assigned to the UTC period at reservation time, not settlement time.

Every paid request requires six limits: global per-call, global daily, global monthly, provider daily, provider monthly, and task lifetime. Each OpenAI rate card also requires reviewed prices for regular input, cached input, generic cache writes, 30-minute cache writes, 12-hour cache writes, and output. A logical development task may have only one reserved, committed or overage provider invocation; a confirmed pre-send cancellation is the only state that permits a new attempt with the same logical task ID. A changed task should receive a new task ID. A missing rate card or any missing limit denies the request. Outstanding reservations count against budgets; completed reservations are reconciled using provider-reported usage; ambiguous failures are not automatically released or retried. Actual usage that exceeds its token or cost reservation is recorded as an overage.

The current input-token ceiling is a conservative UTF-8-byte-based estimate plus framing headroom, not a provider tokenizer result or a mathematical guarantee of the provider's billable token count. The application ledger is therefore a preflight spending control, not a provider-side billing cap. Provider account-level spending limits must also be configured independently before live use.

The ledger exposes separate `ProviderSpendAdmin` and `ProviderSpendExecutor` capabilities. The executor can reserve, settle, and cancel a reservation only on a trusted pre-send failure path where the provider adapter has not been invoked. The admin facade can create/revoke rate cards, set budgets, inspect usage, and release unresolved reservations when supplied with an evidence reference. The API now exposes these operations only behind the existing separate `OWNER_ADMIN_API_KEY` and server-configured `OWNER_APPROVER_ID` control plane; the ordinary application bearer key is not accepted. Remote owner-admin access requires HTTPS. No owner key, rate card, or spending limit is configured by this branch.

Each rate card must carry a pricing-source URL on the provider's official domain, a review reference, and the authenticated owner ID and timestamp. The system validates the URL's HTTPS host, credentials, port, query and fragment properties, but **does not fetch or independently verify the pricing page**. The owner review reference is an audit record, not cryptographic proof of source correctness. Rate-card and budget administration is not passed to agents or workers.
No model may receive the spending-admin capability or create its own approval. The provider request path remains fail-closed; recording rate cards and budget limits does not itself turn on paid calls. The guarded wrapper also requires exact data-sharing authorization before invoking the provider. An ambiguous failure after the adapter starts retains the reservation and consumes the data-sharing grant; no automatic retry is attempted.

## Development execution boundary

The included task planner, patch manifest, and development orchestrator define a bounded task DAG with architect, implementer, test-engineer and reviewer roles. The coordinator executes independent DAG layers concurrently and routes every model request through `SpendGuardedProvider`; an exact payload hash and byte count are returned for any required owner data-sharing grant. The logical spend task ID is derived from the exact prompt hash, so changing only a plan label cannot authorize another invocation of the same prompt. It returns parsed patch proposals but has no filesystem writer, GitHub client, shell, test executor, deployment capability or merge operation.

Write scopes must be anchored below explicit literal directories; repository-wide recursive scopes are rejected. Application configuration, provider routing, approvals, privacy, workers, schedulers, all `llm/` and `development/` control modules, CI configuration, dependencies, secrets, and key security regression tests are protected from agent-proposed changes. Runtime contract validation also rejects non-string role/path/dependency values and non-task objects before graph traversal; patch-manifest validation requires an actual validated task and typed change records, and rejects case-colliding file paths for cross-platform safety. These are fail-closed API/library boundary checks, not a substitute for filesystem-level symlink and base-SHA verification by a future trusted integrator.

Before executing model-generated source:
1. Add a verifier for the actual complete changed-file set, content digests, base blob SHAs, file modes, and symlinks.
2. Run tests in an isolated executor with no provider keys, no GitHub write token, no network egress, bounded CPU/memory/processes, and disposable filesystem state.
3. Keep repository-control files, CI workflows, dependencies, lockfiles, container definitions, and secrets outside model-agent write scopes.
4. Require independent review and successful executable CI before integration.

The integrator must be trusted application code, not another model role. Architects and reviewers are read-only. Test engineers are restricted to `tests/`. Implementers receive task-specific allowlists. Deletions and renames are disabled in v1.

## Owner policy administration

Owner-only API routes are available under `/v1/owner/provider-spend/` for reviewed rate cards, listing configured limits, setting limits, usage summary, unresolved reservations, rate-card revocation, and evidence-backed release. The limit inventory returns each global/provider/task entry and period so an owner can verify the six required limits without relying on remembered `PUT` responses. Exact prompt-sharing grants are administered under `/v1/owner/provider-data-sharing/` for listing, creating, revoking, and auditing grants. The owner-only `POST /v1/owner/development/preview` route renders the exact task prompt, provider/model route, privacy findings, payload hash and byte count with `Cache-Control: no-store, private`; it makes no model call, creates no spend reservation, and consumes no data-sharing grant. Both route groups use the existing separate owner-admin credential and server-side approver identity; the ordinary application bearer key is not accepted. These routes make no provider calls and accept only prompt hashes and bounded metadata—not raw prompts. The owner credential must remain in the API process secret store; do not expose it to workers or model prompts.

The exact data-sharing grant is an explicit consent record, not a privacy classifier or a substitute for provider retention review. The preview is intended to let the owner inspect the complete outbound prompt before approving that exact hash. `SpendGuardedProvider` additionally invokes the existing common-pattern `require_provider_safe_texts` scanner before reserving spend or consuming a grant; a grant cannot override a detected credential or personal/sensitive pattern. The scanner has a 20,000-character per-field limit, which also bounds the current development-agent prompt size. It binds only the canonical hash of one system/user prompt pair to a task, provider and model. Any prompt change invalidates the authorization.

## Data-sharing boundary

The private repository has not been sent to any external provider. The adapter and guarded wrapper have not been called against a live provider. The exact-payload grant mechanism is present, but no data-sharing grants have been created. A future development task must receive a specific owner grant for the exact minimized prompt, task, provider and model before any private repository excerpt is transmitted. `store=False` is a request-storage control, not a substitute for account-level data-retention review or a Zero Data Retention arrangement.

## Validation state

The branch currently contains 136 test functions across ten focused files covering the OpenAI adapter, development factory/preview/orchestration, task contracts, spend ledger and owner APIs, exact-payload data sharing, request-snapshot privacy regression cases, and provider-data privacy. This is a source inventory, not a test result: these tests have not been executed against the complete branch in this environment. No claim is made that they have passed on GitHub Actions or the full repository.

The repository's latest recorded Actions runs failed before runner steps were assigned. This implementation is on `feat/multi-agent-openai-foundation` and is tracked by draft PR #101. The repository's PR workflow triggers on the branch, but the observed GitHub-hosted jobs repeatedly terminate before runner assignment (`runner_id=0`, zero steps). Do not mark CI acceptance or merge until both Python matrix jobs actually execute.


## Provider pricing model boundary

The provider adapters and rate-card schemas must not assume that all vendors price the same categories. The official OpenAI Responses usage schema reports cached input separately from cache-write input, and optionally splits cache writes into 30-minute and 12-hour retention buckets. The ledger charges cache reads at the cached-input rate, TTL-bucketed writes at the applicable 30-minute or 12-hour rate, and generic writes at the generic write rate when the TTL breakdown is absent. Remaining input is charged at the standard input rate. OpenAI reasoning tokens remain included in the output-token total. If a cache-write TTL breakdown is present, its 30-minute and 12-hour counts must sum exactly to the aggregate cache-write count. If the provider reports only aggregate cache writes, the reviewed generic cache-write rate is used.

Future adapters need additional cost categories before they can be enabled:
- Anthropic distinguishes 5-minute and 1-hour cache writes, cache reads, long-context pricing thresholds, and optional inference-region multipliers.
- DeepSeek publishes different peak and off-peak rates, including separate cache-hit rates.
- Gemini pricing can change on a specific effective date and may include separate grounding/tool charges.
- Groq has its own provider/model pricing and usage rules.

No provider price is hard-coded here. Each approved OpenAI model requires a manually reviewed, expiring rate card and external account-level spend limits. Before the request, the ledger reserves the complete input-token ceiling at the highest of the standard, generic-write, 30-minute-write, and 12-hour-write rates, plus the full output-token ceiling at the output rate. This is deliberately conservative because the eventual cache-write TTL mix is unknown before a response is returned. The other providers remain outside the live spend schema until their costs can be bounded and reconciled without undercounting.


## Per-role multi-provider routing — 29 November 2026

The development-agent factory now supports four independent route settings:

- `DEVELOPMENT_ARCHITECT_PROVIDER`
- `DEVELOPMENT_IMPLEMENTER_PROVIDER`
- `DEVELOPMENT_TEST_ENGINEER_PROVIDER`
- `DEVELOPMENT_REVIEWER_PROVIDER`

Each accepts only `openai`, `deepseek`, or `groq`. The default for every role is `openai`, preserving the previous behavior until an operator deliberately selects other routes.

Adapter behavior is explicit:
- OpenAI uses the stateless Responses API adapter with `store=False`, no tools and retries disabled.
- DeepSeek and Groq use the OpenAI-compatible Chat Completions adapter, including their provider-specific output-token parameter and usage normalization.
- A provider adapter is instantiated once and reused only by the roles assigned to that exact provider.
- The preview path reports the configured provider/model identity without creating a client or sending a request.

The factory selects one shared spend executor and exact-payload data-sharing executor for all role routes. Live development calls remain deny-all unless **every selected provider** has a configured credential/model, application and owner controls are configured, both operator attestations are present, and each invocation independently passes the exact model rate card, applicable spend limits and matching data-sharing grant. A missing credential on one selected route denies all development roles rather than leaving a partially live council.

The development routing settings do not enable live calls. `DEMO_MODE=true` remains the default; no key, rate card, budget, grant or provider call was added by this routing change. Provider/model identity is route metadata, not independent verification of the upstream model publisher. Meta/Llama is not silently represented as a direct Meta API: a hosted Llama model is attributed to the actual inference provider account that serves it. A future Meta-specific endpoint requires its own reviewed adapter and terms/pricing/usage contract.

A preview defect was also corrected: `SpendGuardedProvider` now exposes read-only `provider_name` and `configured_model` properties so owner previews can report route metadata without reaching into private adapter internals.

Regression coverage now checks mixed OpenAI/DeepSeek/Groq role routing, adapter selection, exact route/model preview output, reuse of one adapter for repeated roles, and deny-all behavior if any selected provider credential is missing. These are test definitions only until the branch suite executes.
