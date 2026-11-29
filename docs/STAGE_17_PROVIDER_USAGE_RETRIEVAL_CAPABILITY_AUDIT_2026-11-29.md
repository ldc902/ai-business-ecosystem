# Stage 17 — provider usage retrieval capability audit

**Checked:** 2026-11-29  
**Branch:** `feat/multi-agent-openai-foundation`  
**Status:** official documentation review only; no provider credentials, account access, HTTP requests, paid usage, or dashboard inspections were performed.

## 1. Purpose and decision

This stage determines which provider records can be retrieved programmatically and what level of evidence each source can support.

**Decision:** provider integrations must distinguish request-level evidence from aggregate observations. Aggregate usage, spend totals, request counts, or balance changes may raise an alert or corroborate a time window, but they must never be converted into `usage_confirmed` or `not_billed_confirmed` evidence for one reservation.

The existing reservation settlement/release endpoints remain request-level operations. No aggregate provider response is allowed to create a durable per-reservation usage receipt or release a dispatch-claimed hold.

## 2. Audited capabilities

| Provider | Officially documented source | Granularity found | Safe interpretation |
|---|---|---|---|
| OpenAI | Organization Usage API `GET /v1/organization/usage/completions` and organization Costs API. Authentication example uses an Admin API key. | Usage API returns time buckets (1 minute, 1 hour, 1 day), token totals and model-request counts. Optional grouping/filtering includes project, user, API key, model, batch and service tier. | Aggregate reconciliation signal only. It cannot identify the usage counters belonging to one reservation or prove one specific request was billed/not billed. |
| Groq | Project dashboard pages for Usage, Metrics and Logs. The public API reference audited lists inference, batches, files, models and fine-tuning endpoints; a usage/log export API was not located in that published endpoint reference. | Project-scoped console metrics and request logs are documented. | Console inspection or an owner-supplied request-level record remains the supported recovery path in this implementation. Do not invent an API endpoint or scrape undocumented console internals. |
| DeepSeek | Inference responses return an ID and usage; the Responses API is documented as stateless. `GET /user/balance` returns availability and balances by currency. | Per-response usage when the process receives the response; current account balance for the balance endpoint. | The audited public docs do not establish a historical per-request usage retrieval endpoint. A balance delta is aggregate/account-level, not request-level evidence. |

### OpenAI detail

The Completions Usage API supports bucket widths `1m`, `1h`, and `1d`; the documented response contains bucket start/end times, aggregate token dimensions, `num_model_requests`, and optional grouping identifiers. Pagination uses `has_more` and `next_page`. Even one-minute buckets remain aggregates: do not equate a bucket, key, model or request count with one specific local reservation.

An automated reader, when separately authorized, must use a least-privilege read-only Admin credential, exact organization/project scope, bounded UTC windows, pagination through every page, and a durable record of query filters and retrieval time. A partial page set must be marked incomplete. Never place an Admin key in source control, a prompt, a GitHub issue, a client application, or a returned evidence object.

### Groq detail

The Projects documentation describes project-isolated usage, metrics and request logs in the Console. The public API reference reviewed here documents inference and related product APIs but does not describe an endpoint for querying Console request logs or historical usage. This is a documentation finding, not proof that no private, beta, or future endpoint exists. Re-audit official documentation before implementing a connector.

### DeepSeek detail

The Responses API documents a stateless request model and returns response ID plus usage in the response. The balance endpoint reports `is_available`, `total_balance`, `granted_balance`, and `topped_up_balance`. None of these balance values identifies the charge for one reservation. The adapter must continue persisting response usage and ID locally when it receives them; missing local receipts require request-level provider records or support confirmation, not inference from account balance.

## 3. Evidence taxonomy required for future ingestion

Every retrieved/loaded record must declare one of these evidence classes:

- `request_level`: a source explicitly identifies one provider request and its usage or its not-billed disposition.
- `aggregate_bucket`: provider usage/cost totals over a time bucket, optionally partitioned by project/key/model.
- `account_balance`: current or historical account balance with no per-request identity.
- `console_export_unverified`: owner-downloaded data whose provider source and scope are recorded but whose provenance has not been cryptographically verified.
- `provider_support_case`: a provider support response that explicitly addresses the request or client correlation ID.

Only validated `request_level` records may be considered for per-reservation settlement or release. A `provider_support_case` qualifies only when it explicitly identifies the affected request and confirms the corresponding disposition. Aggregate/balance/export observations remain separate and never enter the per-request evidence apply operation.

## 4. Safe architecture for the next implementation stage

1. Introduce a read-only provider-observation interface with explicit capabilities: `request_level_lookup`, `aggregate_usage`, `account_balance`, and `console_only`. Provider support must be `unknown` until verified from current official documentation.
2. Keep provider transport, normalization, and evidence classification separate. A provider response must not be trusted merely because it arrived over HTTPS; verify the provider identity, response schema, account/project scope, requested time range, pagination completeness and source semantics.
3. Persist aggregate observations in a separate append-only journal/table. Do not reuse `provider_spend_external_evidence`, since that table is intentionally tied to one reservation and can drive settlement/release.
4. For aggregate observations, record provider, account/project (non-secret identifiers), model, UTC window, granularity, filters, request/token/cost totals, pagination-complete flag, fetched-at time, source endpoint/version and a content digest. Never store API keys, raw authorization headers, prompts, completions, or customer payloads.
5. Make retrieval opt-in and read-only. Missing credentials, insufficient scope, unsupported endpoints, malformed data, partial pagination, stale observations, rate limits or provider errors must fail closed as `unavailable`/ `incomplete`; they must not create a synthetic zero-usage record.
6. Use aggregates for drift detection and monthly/account reconciliation only. Keep the existing owner-attested request-level workflow for reservation recovery until a provider offers a documented request-level lookup or signed/exportable per-request record.

## 5. Proposed stages

| Stage | Deliverable | Gate |
|---|---|---|
| 17A | Capability audit and evidence taxonomy (this document) | Official source reviewed; no secret/account access |
| 17B | Provider-neutral observation contracts and a separate aggregate-observation journal | Unit tests with synthetic records; no network client |
| 17C | OpenAI aggregate Usage/Costs reader behind explicit opt-in, using read-only Admin credentials | Pagination, time-window, scope, redaction, partial-result and no-settlement tests |
| 17D | Groq capability re-audit and DeepSeek capability re-audit | Implement only documented read-only sources |
| 17E | Request-level evidence connector where a provider documents a suitable API/export | Independent correlation and authenticity validation; explicit owner authorization before credential use |

## 6. Non-goals and safety boundary

- No credential creation, key inspection, account login, project changes, provider calls, or billing changes.
- No live data-sharing, customer data transfer, model inference, or deployment.
- No automatic release of a dispatch-claimed reservation from aggregate evidence.
- No assumption that request logs are immediately complete or that dashboard absence proves non-billing.
- A SHA-256 digest provides consistency/tamper detection only; it is not provider authentication or a digital signature.


## 17B1 — immutable aggregate observation contract

Added `src/ai_company/llm/provider_observations.py` as a pure validation module. It defines the current evidence-derived provider capability registry, aggregate source/scope/granularity enums, and an immutable `ProviderUsageAggregateObservation` contract. The aggregate contract deliberately has no reservation or provider request ID, normalizes all timestamps to UTC, validates page completeness and non-negative metric fields, and marks every aggregate observation as `settlement_eligible=False`. Its SHA-256 value is a deterministic content checksum, not provider authentication.

Synthetic regression definitions are in `tests/test_provider_observations.py`. They cover UTC normalization, deterministic hashing, immutability, scope/reference validation, complete pagination metadata, aggregate metric consistency, and rejection of per-request identity fields. These tests are committed but have not been run; this stage has no network client or credentials.

## 7. Official documentation reviewed

- OpenAI Completions Usage API: https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/completions
- OpenAI API request IDs and Admin API authentication overview: https://developers.openai.com/api/reference/overview
- OpenAI reviewing API usage and costs: https://help.openai.com/en/articles/10478918-reviewing-api-usage-and-costs
- Groq Projects (usage, metrics and request logs): https://console.groq.com/docs/projects
- Groq public API reference: https://console.groq.com/docs/api-reference
- DeepSeek Responses API: https://api-docs.deepseek.com/api/create-response/
- DeepSeek Get User Balance: https://api-docs.deepseek.com/api/get-user-balance/


## 17B2 — append-only aggregate observation journal

Added `ProviderUsageObservationJournal` and a separate `provider_usage_aggregate_observations` SQLite table. The journal stores canonical aggregate payloads, the non-secret observation scope, retrieval completeness, owner/recorded-at metadata, and content/record digests. Ordinary SQL update/delete operations are blocked by triggers; owner reads revalidate the payload, indexed columns and digest before returning it. Identical IDs/content replay idempotently; a changed payload under an existing ID is rejected. It is intentionally not linked to reservations, receipts or per-request evidence. Incomplete pagination remains explicitly incomplete and cannot be interpreted as zero usage. The source capability registry also blocks use of an undocumented aggregate Usage API for DeepSeek.

Eight synthetic SQLite/contract regression definitions cover persistence across reopen, idempotency, conflicting IDs, ordinary immutability, digest tampering, incomplete results, actor/filter validation, and provider capability enforcement. They are committed but not executed by pytest.


## 17B3 — owner-only aggregate observation API

Added owner-admin-only `POST /v1/owner/provider-spend/aggregate-observations` and `GET /v1/owner/provider-spend/aggregate-observations`. The POST endpoint validates the provider capability and writes only to the aggregate observation journal; the GET endpoint reads only from that journal. Both responses explicitly set `provider_call_made=false` and `settlement_eligible=false`. Extra reservation/request linkage fields are rejected, and the API does not invoke provider clients or expose a settlement/release action.

Five API regression definitions cover owner-key authentication, separate storage (zero spend reservations/receipts created), unsupported DeepSeek aggregate usage, incomplete pagination, and rejection of reservation linkage. These definitions are committed but have not been run.


## 17C1 — OpenAI aggregate query and response contract

Added `src/ai_company/llm/openai_aggregate_reader.py` as a pure, offline query/normalization layer. It does not load credentials, create an HTTP client, or perform provider I/O.

- Query definitions require explicit organization, project, or API-key scope. Project and API-key scopes require one exact matching provider filter; all windows are timezone-aware, normalized to UTC, aligned to complete buckets, and bounded by metric/interval.
- Completions Usage accepts documented `1m`, `1h`, and `1d` widths. Costs accepts daily buckets only. Endpoint-specific filters and grouping dimensions are validated before a future transport can dispatch them.
- Page parsing follows the supplied cursor chain and preserves group-by values (including explicit null values) in the aggregate observation. A missing cursor or mismatched continuation leaves collected observations marked incomplete. Empty provider data returns no observations; it does not create a synthetic zero-usage row.
- Costs amounts are converted with `Decimal` to integer USD/currency microunits only when the provider amount is exactly representable to six decimal places. No binary-float rounding is silently applied.
- The aggregate contract now stores group-dimension values while retaining compatibility with existing Stage 17B2/17B3 journal rows written before that field existed. Aggregate observations remain permanently `settlement_eligible=False`.

Synthetic tests were added in `tests/test_openai_aggregate_reader.py`; they are definitions only and have not been run in this environment. Stage 17C1 has no network transport, no provider credential, no API call, no ledger write, and no reservation settlement/release path.

Official schema references checked on 2026-11-29:
- OpenAI Completions Usage: https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/completions/
- OpenAI Costs: https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/costs


## 17C2 — explicitly enabled, injected-transport reader

Added `OpenAIAggregateReader` to the offline query/parser module.

- Retrieval is disabled by default. Enabling requires an explicit `enabled=True`, an injected transport, and an injected credential provider for the Admin GET endpoints. The reader does not load environment variables, create a network client, or retain the returned credential. It sends GET requests only; the code cannot inspect or prove the key's server-side permissions.
- Requests are limited to the fixed `https://api.openai.com` host and the two audited paths. The transport contract receives `follow_redirects=False`, a bounded timeout, and a bounded page count. The reader makes no automatic retries and does not log request headers, cursors, provider payloads, or credential values.
- Pagination stops on completion, malformed/missing cursor, repeated cursor, transport/API failure, or configured page cap. If a later page fails, already collected pages are returned as incomplete; the final malformed page is not counted. Failure before the first usable page raises a sanitized error.
- The only committed transport tests use a fake in-memory response object and a synthetic token label. No HTTP library or default network transport is present.

Eight synthetic transport tests were added. They cover default-off behavior, required dependencies, fixed-host cursor progression without redirects, mid-read failure, page caps, sanitized errors, non-200 responses, and malformed final pages. These test definitions have not been executed. The same reader test module also includes a parser regression that rejects extreme out-of-window epoch values before datetime conversion. This increment does not call the provider or persist any observations by itself; an owner-controlled caller must separately choose whether and where to record the returned aggregate records.


**Scope/credential limitation:** `scope_reference` is a caller-supplied, non-secret label. For an organization-level query, the actual organization is determined by the organization to which the supplied Admin credential belongs; this code does not independently attest that binding. Project/API-key queries apply an exact single-ID filter. Verify the intended organization and credential permissions in the provider's own administrative controls before separately authorizing a real read.


## 17C3A — explicit Admin credential configuration and bounded HTTPS transport

- Added \`OPENAI_AGGREGATE_READS_ENABLED\` with a default of \`false\`, and a separate \`OPENAI_ADMIN_API_KEY\` setting. The admin credential is excluded from Settings repr. Enabling the feature requires a strong separate Admin key plus the configured owner control-plane key and approver identity. The normal inference key is not used as an Admin-key fallback.
- Added a standard-library \`HTTPSConnection\` transport with default certificate verification, a hard-coded \`api.openai.com\` host, two exact aggregate paths, GET-only requests, redirect refusal, request-parameter allowlisting, bounded timeout, a 5 MiB response cap, no retries, and connection cleanup.
- Six synthetic transport tests and five configuration regressions cover default-off behavior, secret redaction, opt-in requirements, TLS host/path enforcement, redirects, query parameter validation, and response-size bounds. None has been executed by a runner yet.

## 17C3B — owner-confirmed aggregate retrieval and persistence

Added owner-only \`POST /v1/owner/provider-spend/openai-aggregate-observations/retrieve\`.

- Each call requires the separate owner-admin bearer credential, server-side \`OPENAI_AGGREGATE_READS_ENABLED=true\`, a separate \`OPENAI_ADMIN_API_KEY\`, and request-body \`confirm_provider_read=true\`. The endpoint does not use the normal inference API key.
- The request declares an explicit query reference, Usage or Costs metric, UTC window, organization/project/API-key scope, grouping, and exact provider filters. Project and API-key scopes must match their corresponding single-ID filters.
- The reader is created for the request and receives the already-constructed inert transport. Successful pages are normalized and saved only in the separate aggregate-observation journal. No reservation/receipt table or settlement/release operation is called.
- Partial page sets are persisted with \`retrieval_complete=false\`; empty results return zero observations and do not create a fabricated zero-usage record.
- Responses explicitly report \`provider_call_made\`, \`settlement_eligible=false\`, and \`request_level_evidence=false\`. The caller-provided organization label is not independently verified; the Admin key's organization binding and key permissions remain owner-side checks.

Seven initial API test definitions and three additional Costs/empty-result/future-window regression definitions were added to \`tests/test_provider_spend_admin_api.py\`; none has been executed. Fake transports are used exclusively by tests. No actual OpenAI Admin key was configured and no provider request was made.


## 17C3C — preflight and immutable snapshot identity

- The reader now rejects future/incomplete time windows before calling the Admin credential provider or transport. This prevents a malformed future-dated read request from consuming a credential or triggering a provider GET before timestamp validation.
- Observation IDs now include the retrieval timestamp as part of the query/window/group fingerprint. New snapshots for the same query are distinct immutable observations rather than colliding with earlier journal content when \`observed_at\` changes.
- When the response is grouped by a dimension with an exact query filter (project, API key, user, model or line item), the returned value must match one of the requested values. A grouped batch value must match its explicit batch filter.
- Added synthetic tests for no-credential/no-transport future-window rejection, snapshot identity across retrievals, contradictory grouped project data, and the owner API preflight. These definitions have not been run.


**Stage 17C implementation note:** The transport performs only HTTPS GET requests to the two audited organization aggregate paths, but this does not prove that the Admin API key itself has read-only permissions. Key authority and organization binding remain outside the application's ability to inspect; owner-side verification is mandatory before enabling the environment flag.
