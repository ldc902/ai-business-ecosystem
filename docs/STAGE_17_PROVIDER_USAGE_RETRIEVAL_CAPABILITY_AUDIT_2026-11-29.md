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
| OpenAI | Organization Usage API `GET /v1/organization/usage/completions`, organization Costs API, and documented Usage Dashboard Activity/Cost CSV exports. API auth example uses an Admin API key. | API usage returns time buckets; dashboard exports provide Activity data and Cost data with UTC ranges and grouping dimensions. | Aggregate reconciliation signal only. It cannot identify the usage counters belonging to one reservation or prove one specific request was billed/not billed. |
| Groq | Project dashboard pages for Usage, Metrics and Logs; Enterprise-only Prometheus-compatible metrics API at `https://api.groq.com/v1/metrics/prometheus`. | Project/model-labelled request, token and prompt-cache time series; the published metric names are `rate5m` rates, not raw cumulative bucket totals. | Enterprise aggregate telemetry only. Rates may support monitoring/trend analysis, but are not exact bucket consumption or per-request receipts. No documented monetary-cost metric was found in the reviewed page. |
| DeepSeek | Inference responses return response ID and inline usage; `GET /user/balance` returns current available balance by currency. | Per-response usage when received; account-balance snapshot when queried. | The reviewed public docs do not establish a historical per-request usage endpoint. Balance is not spend, an invoice, or request-level evidence. |

### OpenAI detail

The Completions Usage API supports bucket widths `1m`, `1h`, and `1d`; the documented response contains bucket start/end times, aggregate token dimensions, `num_model_requests`, and optional grouping identifiers. Pagination uses `has_more` and `next_page`. Even one-minute buckets remain aggregates: do not equate a bucket, key, model or request count with one specific local reservation.

An automated reader, when separately authorized, must use a least-privilege read-only Admin credential, exact organization/project scope, bounded UTC windows, pagination through every page, and a durable record of query filters and retrieval time. A partial page set must be marked incomplete. Never place an Admin key in source control, a prompt, a GitHub issue, a client application, or a returned evidence object.

### Groq detail

The official Prometheus Metrics guide documents an Enterprise-only API at `https://api.groq.com/v1/metrics/prometheus`, authenticated with a Groq API key in the Bearer header. It supports VictoriaMetrics-compatible Prometheus paths including `/api/v1/query`, `/api/v1/query_range`, `/api/v1/series`, `/api/v1/labels`, and label-value lookup. Queries use MetricsQL. The documented series include:

- Requests: `model_project_id_status_code:requests:rate5m`
- Input/output tokens: `model_project_id:tokens_in:rate5m`, `model_project_id:tokens_out:rate5m`
- Prompt cache hits/misses and latency histograms.

The documentation says metrics are broken out by model and project ID and use a five-minute rate suffix. A rate is not a raw bucket counter: do not multiply a sampled rate by 300 and claim that value is an exact number of billed tokens or requests. The reviewed page does not document a monetary-cost metric or per-request usage lookup. Project docs separately state that Console roles include a Reader role for read-only usage metrics, logs and spending data, but the Prometheus authentication section does not establish that the API key is restricted to read-only permissions. An eventual connector must be Enterprise-gated, owner-opt-in, fixed-host, query-allowlisted and isolated from settlement. The client must not invent metric names or scrape Console internals.

### DeepSeek detail

The Responses API is stateless and its completed response includes a response ID and a `usage` object. Documented fields include `input_tokens`, `input_tokens_details.cached_tokens`, `output_tokens`, `output_tokens_details.reasoning_tokens`, and `total_tokens`; the separate `server_tool_use` object can include successful search/fetch counts. For streams, usage is read from the terminal response event, not initial events. The current adapter should preserve the response ID and inline token usage it actually receives.

The `GET /user/balance` endpoint is a different data type: it reports `is_available` and one or more `balance_infos` with currency (`CNY` or `USD`), `total_balance`, `granted_balance`, and `topped_up_balance`. The returned values are current balance snapshots, not historical spend or request usage. A difference between two snapshots must not be converted into a cost or usage figure because top-ups, grants, expirations or other balance changes can affect it. Any future balance monitor must use a distinct account-balance observation contract/table rather than the usage/cost journal or per-reservation evidence.

## 3. Evidence taxonomy required for future ingestion

Every retrieved/loaded record must declare one of these evidence classes:

- `request_level`: a source explicitly identifies one provider request and its usage or its not-billed disposition.
- `aggregate_bucket`: provider usage/cost totals over a time bucket, optionally partitioned by project/key/model.
- `aggregate_metric_series`: sampled rates or time-series values such as Groq's documented `rate5m` series; never reinterpret these as raw bucket totals without a separately validated integration method.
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
| 17D1 | Re-audit Groq Enterprise Prometheus metrics and DeepSeek balance/inline usage; update the capability registry | **Completed 2026-11-29:** official schemas rechecked and exact capability boundaries/regression assertions recorded; no account access |
| 17D2 | Build a Groq Enterprise MetricsQL/query-range contract and series observation type | **Implemented offline in draft PR #101:** fixed metrics, project scope, bounded range, strict matrix parser, Decimal rates; no credential or HTTP client |
| 17D3 | Add a separate DeepSeek account-balance snapshot contract/journal | **Implemented offline in draft PR #101:** strict schema parser, CNY/USD Decimal contract and append-only SQLite journal; no credentials or provider GET |
| 17E | Request-level evidence connector where a provider documents a suitable API/export | Independent correlation and authenticity validation; explicit owner authorization before credential use |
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
- Groq Enterprise Prometheus metrics API: https://console.groq.com/docs/prometheus-metrics
- Groq Billing FAQs and spend controls: https://console.groq.com/docs/billing-faqs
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


## 17D1 — Groq Enterprise Prometheus and DeepSeek balance re-audit (2026-11-29)

The official-doc review supersedes the earlier Groq-only-console conclusion. Groq's Prometheus guide explicitly documents an Enterprise-only organization metrics API, endpoint, Bearer API-key authentication, VictoriaMetrics-compatible query paths, MetricsQL, and a catalogue of model/project-labelled rate series. This expands the capability registry with \`PROMETHEUS_METRICS_API\`; it deliberately does **not** add \`AGGREGATE_USAGE_API\` or \`AGGREGATE_COST_API\`. The generic integer bucket-observation contract must therefore continue rejecting Groq Prometheus rate values as aggregate token/request totals.

Groq's Projects documentation separately describes project-specific usage data, costs, request logs and a Reader role that can view usage metrics/logs/spending in the Console. The current docs do not establish that the Prometheus API key itself is a read-only credential. An integration must verify Enterprise entitlement and key authority with the owner; application code must perform only fixed-host GETs and an allowlisted query grammar.

DeepSeek's Balance endpoint exposes current \`is_available\` and \`balance_infos\` fields (currency, total, granted and topped-up balances). These are account-balance snapshots and do not establish historical charges. The Responses API supplies inline per-response usage when received, including input/cache/output/reasoning fields and optional server-tool counts; streaming usage appears in terminal response events. The capability registry intentionally retains only \`ACCOUNT_BALANCE_API\` and \`INLINE_RESPONSE_USAGE\` for DeepSeek, not aggregate usage/cost or request-history retrieval.

Synthetic capability regressions were added. No Groq Enterprise account, DeepSeek account, API key, endpoint, or Console was accessed; no HTTP requests or billing changes were made. Groq series-rate values and DeepSeek balance snapshots remain ineligible for per-reservation settlement/release.


## 17D1 — Official provider capability revalidation (2026-11-29)

**Status: capability-audit and registry scope complete in this draft branch.** This is a documentation/contract verification milestone only. No provider credential was loaded, no account was inspected, no HTTP request was sent to a provider, and no balance or usage data was retrieved.

### Groq Enterprise Prometheus metrics

The current official Groq guide confirms that the Prometheus-compatible endpoint is an Enterprise-only feature, uses the fixed base URL `https://api.groq.com/v1/metrics/prometheus`, accepts a Groq API key as a Bearer credential, and supports VictoriaMetrics-compatible query paths including `/api/v1/query` and `/api/v1/query_range`. Queries use MetricsQL. The documented series are labelled by model and project and exposed as five-minute rates, including request, input/output token, prompt-cache and latency series.

The rate suffix is part of the source semantics: these are sampled rates over a five-minute window, not provider-supplied raw usage buckets or per-request receipts. The reviewed page does not document a monetary-cost series or a request-level usage lookup. The capability registry therefore grants Groq `PROMETHEUS_METRICS_API` and existing console-log capability, but not `AGGREGATE_USAGE_API`, `AGGREGATE_COST_API`, or `REQUEST_LEVEL_USAGE_API`. A future connector must remain Enterprise-gated and owner-authorized; the documentation does not establish that a bearer API key is permission-scoped to read-only metrics.

### DeepSeek account balance and inline response usage

The current DeepSeek `GET /user/balance` schema returns an `is_available` boolean and a `balance_infos` array. Each currency entry reports `currency` (`CNY` or `USD`), `total_balance`, `granted_balance`, and `topped_up_balance` as decimal strings. The total is available balance including grants and top-ups; the granted amount is the not-expired granted balance. This is a current account snapshot, not historical spend, an invoice, a token-usage aggregate, or evidence about one reservation. Multiple currency entries must remain separate; do not sum or convert them without a documented exchange-rate source. Future parsing should use `Decimal`, not binary floating point.

The Responses API's completed response carries token usage: input/output/total tokens, cached input tokens, and reasoning output tokens. When the high safety setting is enabled, `safety_tokens` is already included in `output_tokens`; it must not be added a second time. `server_tool_use` reports successful server-side search/fetch counts separately from tokens, and streaming clients must read usage from the terminal response event rather than initial events where usage is null. The current chat-usage normalizer already treats DeepSeek `safety_tokens` as a sub-count rather than additive output usage.

The registry therefore grants DeepSeek `INLINE_RESPONSE_USAGE` and `ACCOUNT_BALANCE_API`, but not `AGGREGATE_USAGE_API`, `AGGREGATE_COST_API`, or `REQUEST_LEVEL_USAGE_API`. Balance observations must be implemented later as a separate append-only account-balance journal, with currency and all three decimal balance components preserved independently. They must never be written to the aggregate-usage/cost journal or linked to reservation settlement/release.

### Regression and next stage

The capability-matrix regression now explicitly asserts that Groq Prometheus metrics do not imply aggregate usage/cost or DeepSeek balance capability, and that DeepSeek balance does not imply aggregate usage/cost or Groq Prometheus capability. Existing DeepSeek usage-normalizer tests also prove that `safety_tokens` are not added to `output_tokens` twice.

Source-level tests are defined but remain unexecuted because the latest GitHub Actions run failed before runner allocation (`runner_id=0`, no job steps). No passing test count is claimed for this branch. No provider integration or live data read is authorized by this milestone.

Subsequent work has been recorded below: Stage 17D2 adds the offline Groq MetricsQL query-range contract, and Stage 17D3 adds the separate DeepSeek balance snapshot contract/journal. Neither activates provider access; both remain synthetic-test-first and isolated from request-level settlement.

Official references rechecked on 2026-11-29:
- Groq Prometheus Metrics: https://console.groq.com/docs/prometheus-metrics
- DeepSeek Get User Balance: https://api-docs.deepseek.com/api/get-user-balance/
- DeepSeek Responses API: https://api-docs.deepseek.com/api/create-response/
- DeepSeek Responses API guide: https://api-docs.deepseek.com/guides/responses_api/


## 17D2 — Groq MetricsQL query-range contract and series observations (2026-11-29)

**Status: offline contract/parser implemented in draft PR #101; no provider integration has been activated.** The implementation is in \`src/ai_company/llm/groq_metrics.py\`, exported from \`ai_company.llm\`, with synthetic regression definitions in \`tests/test_groq_metrics.py\`.

### Request contract

- The fixed endpoint is \`https://api.groq.com/v1/metrics/prometheus/api/v1/query_range\`.
- The request builder uses only the standard query-range parameters \`query\`, \`start\`, \`end\`, and \`step\`; the query expression is generated from an enum of the 11 exact \`rate5m\` metric names in Groq's official guide. It accepts no arbitrary caller-supplied MetricsQL.
- Every selector is scoped to one non-secret \`project_id\`. A model filter is optional; \`status_code\` is accepted only for the request metric; \`le\` is accepted only for documented histogram-bucket metrics. Label values are validated before JSON-style escaping.
- This local contract limits reads to at most 24 hours and a step from 300 to 3,600 seconds in multiples of the documented five-minute rate window. Window endpoints must align to the selected step. These are conservative application limits, not claims about Groq's server-side retention.
- \`request_params\` only returns an immutable-in-purpose parameter snapshot (a fresh dictionary); constructing it makes no network request. There is no credential lookup, HTTP transport, automatic retry, or persistence in Stage 17D2.

### Response and evidence contract

- The parser accepts only a successful Prometheus \`matrix\` response with one result list, the exact requested metric name, documented labels, the exact project scope, and valid model labels.
- Each sample must be a two-element timestamp/string-value pair. Timestamps must be inside the requested range and align to the query step. Values are parsed as finite, non-negative \`Decimal\` values; duplicate timestamps, duplicate metric label sets, unsupported labels, empty series, warnings, and out-of-range/malformed data fail closed.
- Response size is not bounded by this pure parser because no HTTP client exists yet. A future transport must bound bytes, timeout, redirects, response count, and authentication handling before JSON parsing. The parser independently caps a matrix at 20 series and 5,000 returned samples.
- Each \`GroqMetricSeriesObservation\` preserves model/project labels, metric name, query/hash, window, retrieval time, step, and ordered sampled rate values. It declares evidence class \`aggregate_metric_series\`, records the five-minute rate window, and hard-codes \`settlement_eligible=false\`. No token quantity, request count, currency amount, or invoice amount is derived from the rate.

### Critical interpretation

Groq's documented series names end in \`rate5m\`. A query-range sample is the provider's sampled rate at a timestamp, not a raw five-minute count. The implementation does not multiply sample values by 300, integrate the curve, aggregate it into tokens or requests, price it, or connect it to a spend reservation. It is suitable for a later owner-authorized trend/alert observation only, not accounting settlement.

The feature is Enterprise-only. The provider's public page says a Groq API key is sent as a Bearer credential but does not prove that any available key is permission-scoped to read-only metrics. The owner's Enterprise entitlement and credential scope have not been verified. No credentials were inspected and no request was made.

### Validation status and next step

Twenty-one focused test functions now cover the metric allowlist, query construction, scope and label restrictions, UTC/time/step bounds, matrix parsing, Decimal preservation, no settlement eligibility, malformed/non-finite samples, duplicate series, and series/sample caps. They are **authored, not executed**: the repository's latest Actions attempts have failed before runner allocation. No passing test count is claimed.

Stage 17D3 is implemented in the following section as a separate DeepSeek balance snapshot contract and append-only journal. It is not coupled to this Groq metric series or to the aggregate usage/cost/reservation ledgers.

Official references checked 2026-11-29:
- Groq Prometheus Metrics: https://console.groq.com/docs/prometheus-metrics
- Groq Projects and usage scope: https://console.groq.com/docs/projects
- Prometheus HTTP API — range queries and matrix result format: https://prometheus.io/docs/prometheus/latest/querying/api/


## 17D3 — DeepSeek account-balance snapshot contract and journal (2026-11-29)

**Status: offline parser, immutable snapshot contract, append-only SQLite journal and synthetic regression definitions implemented in draft PR #101.** No DeepSeek account, API key, live endpoint, provider balance, or billing console was accessed. There is no HTTP client, background poller, scheduled job, API route, or automatic retrieval path in this stage.

### Provider schema and normalization

The current official \`GET https://api.deepseek.com/user/balance\` schema returns:
- \`is_available\`: a boolean describing whether the provider considers the current balance sufficient for API calls;
- \`balance_infos\`: one entry per currency, with \`currency\` (\`CNY\` or \`USD\`), \`total_balance\`, \`granted_balance\` and \`topped_up_balance\` as decimal strings.

The parser requires the documented top-level and entry fields and rejects unknown fields, absent/empty arrays, duplicate currencies, unsupported currencies and malformed numeric strings. It preserves multiple currencies independently; it never adds CNY to USD or applies an implicit FX rate. Monetary values are parsed as \`Decimal\`, not binary float. The current local policy accepts non-negative base-10 strings with at most 30 integer digits and 18 fractional digits; unsupported formatting fails closed. The parser does not infer that \`is_available=true\` is a hard budget cap or spending authorization.

\`DeepSeekBalanceInfo.components_match_total\` is a data-quality indicator comparing the reported total with the sum of granted and topped-up components. A mismatch is preserved and flagged, not rewritten or converted to a spend amount. It is not an accounting assertion that money was spent.

### Snapshot identity and journal

New source: \`src/ai_company/llm/deepseek_balance.py\`. It defines:
- \`DeepSeekBalanceInfo\` — one immutable CNY or USD component record;
- \`DeepSeekAccountBalanceObservation\` — an immutable current account snapshot with an opaque, non-secret account label, UTC observation time, availability flag and sorted currency entries;
- \`parse_deepseek_balance_response\` — an offline schema parser;
- \`DeepSeekAccountBalanceJournal\` — a dedicated append-only SQLite table, \`deepseek_account_balance_observations\`.

The observation's SHA-256 identifier covers the canonical payload. The journal preserves each currency and all three balance components, plus a retrieval/record timestamp and content/record digests. Identical observations are idempotent. Ordinary SQL UPDATE/DELETE operations are blocked with triggers; reads revalidate the canonical payload, indexed fields and digests and report invalid integrity rather than silently repairing data.

The contract intentionally contains no API key, authorization header, customer content, provider request ID, reservation ID, spend amount, cost currency conversion, or usage-receipt field. It declares evidence class \`account_balance\`, \`usage_evidence=false\` and \`settlement_eligible=false\`. It is deliberately separate from \`provider_usage_aggregate_observations\`, token usage receipts, reservations and the provider evidence journal. A balance delta, including a change in granted/topped-up components, cannot establish API usage, spend, whether a specific request was billed, or whether a reservation may be released.

### Test and operational boundary

Twenty-three focused synthetic test functions are authored in \`tests/test_deepseek_balance.py\`. They cover exact Decimal parsing, CNY/USD separation, false availability, component mismatch visibility, unknown/malformed schema fields, numeric precision, duplicate currencies, UTC identity, immutability, idempotent journal writes, update/delete blocking, tamper detection, safe account labels, filtered reads and component-total quality-flag visibility.

These tests are **authored but not executed**. GitHub Actions runner allocation remains unavailable for the current branch; no test pass is claimed. No production database migration, API integration, credentials, live balance retrieval, scheduler, alert, or financial action was added. A future read connector requires explicit owner authorization, a verified least-authority DeepSeek credential and bounded fixed-host GET transport. An automated periodic poller is a separate operational approval gate.

Official source checked 2026-11-29:
- DeepSeek Get User Balance: https://api-docs.deepseek.com/api/get-user-balance/
- DeepSeek API error codes (including insufficient-balance response behavior): https://api-docs.deepseek.com/quick_start/error_codes/

Next work should validate the whole branch through an available runner and independent review. Only after that should a separate owner-authorized read adapter or alerting integration be considered.

## 17D4 — Source-specific aggregate-observation capability enforcement (2026-11-29)

**Status: source-specific registry, validation guard and synthetic regressions committed on draft PR #101; not test-executed.**

A focused review found that `ProviderUsageAggregateObservation` applied aggregate-usage and aggregate-cost capability checks only for `source=OFFICIAL_API`. The contract also accepts `OFFICIAL_CONSOLE_EXPORT`, so the source label could bypass the provider capability registry. A first correction made the checks source-label invariant; a further official-documentation review showed that API and console export are distinct provider surfaces and must not inherit capability from one another.

The registry now has separate capabilities for:
- `AGGREGATE_USAGE_API` and `AGGREGATE_COST_API`;
- `AGGREGATE_USAGE_CONSOLE_EXPORT` and `AGGREGATE_COST_CONSOLE_EXPORT`.

OpenAI is assigned the two API capabilities plus both console-export capabilities. The OpenAI Help Center documents separate Activity-data and Cost-data CSV exports from the API Usage Dashboard, including UTC date ranges and grouping options. Groq's documented Prometheus endpoint/curated console charts expose sampled `rate5m` metrics; this does not establish an aggregate usage/cost CSV export. DeepSeek's documented `/user/balance` endpoint establishes current account balances only. Groq and DeepSeek therefore receive no aggregate-console-export capabilities in the current registry. Unknown future export surfaces must be explicitly documented and added before import.

The validator selects the capability corresponding to the exact source enum:
- `OFFICIAL_API` requires the API usage/cost capability;
- `OFFICIAL_CONSOLE_EXPORT` requires the separate console-export usage/cost capability.

Groq's Prometheus rates and console request-log surface do not become integer usage/cost buckets; DeepSeek balance snapshots remain outside aggregate usage/cost. Both evidence classes remain `settlement_eligible=false`.

Regression coverage adds one parameterized test function (eight cases across both source labels, Groq/DeepSeek and usage/cost claims) plus a positive OpenAI console-export case. Capability-matrix assertions now cover the four source-specific capabilities. Tests are authored but unexecuted because current Actions jobs still terminate before any runner steps.

Official OpenAI export reference checked 2026-11-29: https://help.openai.com/en/articles/20001072-exporting-monthly-usage-details-from-the-api-usage-dashboard
Groq Prometheus reference: https://console.groq.com/docs/prometheus-metrics
DeepSeek balance reference: https://api-docs.deepseek.com/api/get-user-balance/

No provider requests, account access, credentials, live data, test execution, or settlement changes were made. Next gate: execute the focused provider-observation tests on a functioning Python 3.11/3.12 runner and obtain independent review of the complete PR before considering any live read connector.

## 17D5 — Exact sub-second ordering in observation journals (2026-11-29)

**Status: query ordering fixes and synthetic regressions committed on draft PR #101; not test-executed.**

A source review found that Python's ISO timestamp formatting omits the fractional component when microseconds equal zero, while including six fractional digits for nonzero microseconds. Lexicographically sorting these UTC strings in descending order can place an exact-second timestamp ahead of a later timestamp in the same second. A LIMIT 1 query could therefore return the older snapshot as the latest balance. The aggregate-observation journal had the same issue for its recorded_at ordering.

Both journal list queries now sort by:
1. the fixed-width UTC whole-second prefix;
2. the exact six-digit microsecond component, treating an absent fraction as zero;
3. descending row ID as a deterministic tie-breaker.

This preserves microsecond ordering without changing the canonical observation payload, content IDs, record digests, or existing timestamp strings. Both unfiltered and account/provider-filtered list paths use the same exact ordering expression.

Added regression coverage:
- DeepSeek balance journal: records a later +1 microsecond snapshot before an older exact-second snapshot, then verifies limit=1 returns the later observation.
- Aggregate usage journal: repeats the same insertion-order inversion for recorded_at and verifies the newest record is returned.

The Stage 17D3 DeepSeek focused test inventory is now 23 functions. The three focused provider-observation test files remain the prescribed offline validation group in Stage 16 section 10. Tests are authored but unexecuted; no passing result is claimed while GitHub Actions fails before job steps.

No provider calls, credentials, balance retrieval, billing data, account changes, settlement, live deployment or production migration were used. This is a local SQLite query correctness fix only.

## 17D6 — Strict Prometheus matrix sample-value typing (2026-11-29)

**Status: offline parser hardening and synthetic regressions committed on draft PR #101; not test-executed.**

The Prometheus HTTP API specifies matrix sample pairs as `[unix_timestamp, "<sample_value>"]`. Sample values are quoted JSON strings (also allowing special float representations such as `NaN`/`Inf` to be transported as strings); this implementation accepts only finite, non-negative decimal strings. The timestamp remains a numeric Unix-seconds field and is parsed separately.

The previous `_decimal` path accepted raw JSON integers/floats for the sample value as well as strings. For a Python float, converting to `Decimal(str(value))` cannot recover precision already lost when the JSON number was parsed. The parser now rejects non-string sample values, and `GroqMetricSample` requires an actual finite `Decimal` after normalization. Negative rates and non-finite values remain rejected.

Added two tests to `tests/test_groq_metrics.py`: a parameterized parser regression for raw numeric JSON values (float, integer and boolean), and a direct immutable-sample constructor regression that accepts a precise `Decimal` and rejects a float. The focused Groq test inventory is now 23 functions. No rate calculation, integration, pricing, settlement linkage, network transport, or provider access was introduced.

Official Prometheus response format checked 2026-11-29: https://prometheus.io/docs/prometheus/3.12/querying/api/#expression-query-result-formats

Tests are authored but not executed; GitHub Actions still fails before runner steps. This change is parser contract hardening only, not evidence of a live Groq response or Enterprise entitlement.

## 17D7 — Bind Groq series observations to safe query selectors (2026-11-29)

**Status: source-level validation and synthetic regressions committed on draft PR #101; not test-executed.**

A further review found two normalization weaknesses:
- The immutable `GroqMetricSeriesObservation` checked that `query_sha256` matched `query_expression`, but a caller could supply an arbitrary expression (for example an aggregation expression) and calculate its matching hash. A digest establishes consistency, not query safety.
- The Prometheus matrix parser read `metric` and `values` but ignored additional per-series keys such as `histograms`. For the documented Groq `rate5m` float-series contract, silently ignoring a second payload shape could discard data without surfacing the schema change.

The series contract now independently verifies that the hashed expression is exactly one of the fixed, project-scoped metric vector selectors supported for its metric and returned labels. Only the project label and validated subsets of matching model/status-code/histogram-bucket filters are permitted; functions, aggregations, alternate selectors and extra labels fail. The parser requires the series object to contain exactly `metric` and `values`, rejecting native-histogram or unknown mixed payloads instead of silently dropping them.

Added two regression tests: one constructs a matching SHA-256 digest over an unsafe aggregation expression and verifies it is rejected; another injects an unsupported `histograms` field into a float-series result and verifies fail-closed behavior. The focused Groq test inventory is now 25 functions (23 after D6 plus these two). No HTTP transport, credentials, live metrics, rate integration, pricing or settlement linkage were added.

Tests are authored but not executed because GitHub Actions still terminates before runner steps. The fixed-query builder remains the only supported query constructor; the direct observation type independently enforces that same selector boundary.

## 17D8 — Exact decimal handling for OpenAI aggregate cost responses (2026-11-29)

**Status: transport/parser hardening and synthetic regressions committed on draft PR #101; not test-executed.**

The current OpenAI Costs API reference defines `amount.value` as a JSON number and shows a fractional example (`0.06`). The standard-library response wrapper previously used `json.loads()` defaults, which decode JSON fractional numbers into binary `float`; converting that float to `Decimal(str(value))` cannot restore the original decimal value.

The HTTPS transport now decodes JSON fractional number tokens directly with `parse_float=Decimal`. It rejects Python's non-standard `NaN`, `Infinity`, and `-Infinity` constants rather than accepting them as JSON. The aggregate cost normalizer rejects float values from alternate/injected transports, accepts exact integer/decimal-string/Decimal inputs, bounds significant digits and integer magnitude, and uses a sufficiently large local Decimal context before scaling into integer micro-units. Values with more than six exact fractional places still fail closed; no rounding is performed.

Regression coverage added:
- Buffered JSON decoding preserves `0.123456` as `Decimal("0.123456")`.
- The JSON decoder rejects `NaN`, `Infinity`, and `-Infinity`.
- Cost normalization rejects raw Python float and boolean values.
- A large 30-digit whole component plus six fractional digits scales to its exact 36-digit micro-unit integer without default Decimal-context rounding.
- The valid Costs API fixture now uses an exact `Decimal` value rather than a binary float.

The focused inventories now contain 34 functions in `tests/test_openai_aggregate_reader.py` and 8 in `tests/test_openai_aggregate_transport.py`. These tests are authored but unexecuted while GitHub Actions stops before runner steps. This stage does not make a provider request, load a key, persist a production observation, or settle/release any reservation.

Official OpenAI Costs schema checked 2026-11-29: https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/costs



## 17D9 — Bind OpenAI aggregate metrics to their source endpoint (2026-11-29)

**Status: validation guard and synthetic regressions committed on draft PR #101; not test-executed.**

A review of the shared `ProviderUsageAggregateObservation` constructor found that the provider capability check proved only that OpenAI supports aggregate usage and aggregate costs. It did not bind the declared API endpoint to the type of metrics in the observation. Consequently, a manually constructed observation could label usage metrics as coming from the Costs endpoint, label cost metrics as coming from the Completions Usage endpoint, or combine both classes in one record.

The contract now enforces the exact API mapping:
- `/v1/organization/usage/completions` accepts usage metrics only;
- `/v1/organization/costs` accepts cost metrics only;
- other official API paths are rejected by this aggregate reader contract.

Usage and cost metrics cannot be mixed in a single observation regardless of source, including console-export observations. API and console-export capability checks remain separate; this change does not make an API capability authorize a console import or vice versa.

Two synthetic test functions cover endpoint mismatch, unknown API endpoint, valid cost-only shape, and mixed-metric rejection for both API and console sources. The test definitions have been committed but not executed because current GitHub Actions runs still terminate before runner steps. No live OpenAI data, console export, credential, provider request, currency conversion, or settlement operation was used.

This is a structural contract check, not source authentication: caller-supplied references and consistency hashes do not prove that a file or observation genuinely originated from OpenAI. Groq Prometheus `rate5m` series and DeepSeek account-balance observations remain separate evidence types and are not converted into OpenAI-style usage/cost buckets.

Official endpoint references checked 2026-11-29:
- OpenAI Completions Usage: https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/completions
- OpenAI Costs: https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/costs
- OpenAI Activity-data and Cost-data CSV exports: https://help.openai.com/en/articles/20001072-exporting-monthly-usage-details-from-the-api-usage-dashboard


## 17D10 — Validate OpenAI API-source attribution labels (2026-11-29)

**Status: parser/model allowlists and synthetic regressions committed on draft PR #101; not test-executed.**

The current OpenAI Completions Usage and Costs schemas document `api_source` grouping values as `agents_api` and `unlabeled`. The documentation explicitly says `unlabeled` includes records without published source attribution, including historical and unknown origins; it must not be interpreted as proof of direct API use or as an attributed non-Agents category. The field can also be null when no source grouping is present.

The shared observation model now exports an `OpenAIAPISource` enum and accepts only the two documented labels (plus `None`) for an `api_source` group dimension. The OpenAI page parser applies the same allowlist before constructing an observation, returning a sanitized reader-contract error for unknown values. Other group dimensions retain their existing validation. The raw documented label is preserved without recoding or inference.

Regression coverage now includes:
- Shared-model acceptance and exact preservation of `agents_api`, `unlabeled` and `None`;
- shared-model rejection of `direct_api`, unknown strings and booleans;
- parser rejection of an unsupported `direct_api` value.

The focused inventories are 29 test functions in `tests/test_provider_observations.py` and 35 in `tests/test_openai_aggregate_reader.py`. These are source counts only; tests have not been executed because Actions jobs still fail before runner allocation.

Official schema references checked 2026-11-29:
- OpenAI Completions Usage: https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/completions
- OpenAI Costs: https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/costs

No direct-API classification, cross-provider attribution inference, live provider request, credential use, data export, spend or settlement was added.


## 17D11 — Exact aggregate-observation comparability gate (2026-11-29)

**Status: pure comparison contract, package exports and synthetic regression definitions committed on draft PR #101; not test-executed.**

A review of the aggregate journal found no shared rule for determining whether two observations actually described the same comparison cell. A caller could otherwise compare or present snapshots whose windows, scope IDs, bucket granularities, metric families, currencies or grouping dimensions differed. Matching group_by names also did not guarantee that the returned values were present. The shared observation model allowed usage-only group labels on Costs records and did not bind grouped project/API-key/model values back to the declared identity. Incomplete cursor retrieval was also a reason not to treat one snapshot as a complete counterpart.

Added `assess_provider_observation_comparability(left, right)` and immutable `ProviderObservationComparability` / `ProviderObservationComparisonReason` result types to `provider_observations.py`, exported through `ai_company.llm`. The assessment permits side-by-side comparison only when all of the following match:
- provider and metric family (usage versus cost);
- exact UTC window start and end;
- granularity;
- scope kind and exact provider scope reference;
- endpoint-specific group-by allowlists (Completions Usage and Costs expose different dimensions);
- group-by dimensions and a returned value for every declared grouping dimension;
- grouped project ID/API-key ID/model values consistent with the observation's declared scope and model;
- top-level model identity;
- exact presence/absence coverage of each metric field (an absent field is never silently equated with numeric zero);
- currency; and
- complete retrieval on both observations.

Every mismatch is returned as a stable reason code, including missing returned values for a declared grouping dimension. The source contract also rejects dimensions not supported by the selected OpenAI aggregate endpoint and rejects grouped project/API-key/model values that contradict the top-level scope/model identity. The function does not align or resample time windows, fill missing metrics, convert currencies, sum, merge or settle observations. It also does not authenticate source files or provider data. The original observations, IDs and source identities remain separate. Different OpenAI acquisition sources (official API versus official console export) may be checked against one another when every semantic comparison dimension matches; the difference in provenance must remain visible to the caller. This is a side-by-side comparability decision, not evidence that the two source records are independent or additive.

The helper accepts only `ProviderUsageAggregateObservation`. Groq Prometheus sampled-rate series and DeepSeek account-balance snapshots are different evidence classes and cannot enter this comparison path or be converted into aggregate usage/cost by it. The provider equality guard prevents a future caller from treating values from different providers as one comparable cell.

Added eleven synthetic regression functions for source-different but dimension-identical observations, exact-window mismatch, scope kind/reference mismatch, granularity mismatch, grouping/model mismatch, missing group values, endpoint-specific grouping allowlists, grouped identity consistency, incomplete retrieval, metric-kind/metric-coverage mismatch, currency mismatch and invalid function inputs. The focused `tests/test_provider_observations.py` inventory is now 40 functions (source count only; not test-pass evidence).

The earlier endpoint-faithful fixture correction is retained: the default shared observation fixture is usage-only, and the incomplete cost-only fixture explicitly identifies the Costs endpoint.

Tests are authored but not executed because GitHub Actions still fails before Python jobs receive a runner. No live data, provider request, credential, export import, currency conversion, aggregation, settlement, or reservation operation was added.

This assessment is a conservative comparison gate only. Before a later reporting layer is allowed to aggregate totals, that layer needs its own explicit deduplication, partition/overlap, source-precedence, metric semantics and currency policy; a positive comparability result is not permission to add records.


## 17D12 — Enforce official API bucket-width and UTC-window alignment (2026-11-29)

**Status: aggregate observation constructor guard and synthetic regression committed on draft PR #101; not test-executed.**

The OpenAI aggregate page parser already builds requests on whole UTC bucket boundaries, but the shared immutable observation type could still be instantiated directly and journaled with a mismatched granularity or a partial interval. For example, an object could claim to represent a Costs API bucket at minute granularity, or use a Completions Usage minute window beginning at second 05.

The shared observation model now independently enforces the official API's bucket contract:
- Completions Usage permits only minute, hour and day granularity;
- Costs permits day granularity only;
- both window boundaries must have zero microseconds and align to the declared UTC bucket width;
- day boundaries therefore align to UTC midnight for Costs.

This guard applies to official API observations. Console exports retain their distinct source contract because the current export ingestion interface does not yet define an equivalent machine-validated bucket-width schema. Exact window equality and granularity equality remain required by the comparison gate.

One new synthetic regression function covers misaligned start and end boundaries, unsupported custom Usage granularity, hourly Costs rejection, and a valid full-day Costs observation. The focused `tests/test_provider_observations.py` inventory is now 41 functions (source count only; not test-pass evidence).

Official references checked 2026-11-29:
- Completions Usage bucket widths (`1m`, `1h`, `1d`): https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/completions
- Costs daily-only bucket width (`1d`): https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/costs

Tests remain unexecuted because Actions fails before runner allocation. This is an offline constructor validation change: no API requests, credentials, exports, live balances, currency conversion, provider spend, settlement, scheduler or database migration were added.


## 17D13 — Duplicate candidates, overlapping windows and source-precedence review (2026-11-29)

**Status: pure pairwise assessment, public exports and nine synthetic regression functions committed on draft PR #101; not test-executed.**

The Stage 17D11 helper establishes whether two complete records describe the same comparison cell. That is not sufficient to authorize adding or discarding records: the same cell may be observed more than once, two windows may partly intersect, and the same time interval may produce conflicting values. A source enum is also not, by itself, an approved precedence policy.

Added `assess_provider_observation_overlap(left, right)` plus immutable `ProviderObservationOverlapAssessment`, `ProviderObservationOverlapKind`, `ProviderObservationWindowRelation` and `ProviderObservationSourceRelation`, exported through `ai_company.llm`.

Window intervals use the half-open convention `[start, end)`:
- exact same boundaries are `EXACT`;
- an actual intersection with different boundaries is `PARTIAL_OVERLAP`;
- touching intervals such as `[09:00, 10:00)` and `[10:00, 11:00)` are `DISJOINT`.

For records describing the same semantic comparison cell, the assessment returns:
- `EXACT_DUPLICATE_CANDIDATE`: exact same window and identical supplied metric values; this is only a candidate, not permission to discard either record;
- `SAME_WINDOW_CONFLICT`: exact same window but at least one supplied metric differs;
- `PARTIAL_OVERLAP`: windows intersect without being identical;
- `DISJOINT`: windows do not intersect;
- `INCOMPLETE_RETRIEVAL`: either side is marked incomplete;
- `INCOMPLETE_GROUPING`: at least one declared group dimension lacks a returned value;
- `DIFFERENT_CELL`: provider, metric coverage, currency, scope/reference, granularity, grouping identity or model differs.

When the same comparison cell has overlapping windows but the acquisition source enums differ (for example official API versus official console export), the result is marked `DIFFERENT_SOURCE_UNCONFIGURED` and `requires_source_precedence_review=true`. This branch deliberately does not rank API over console export, or vice versa. No provider-wide source precedence has been established by the current evidence audit. Same-source repeats are not automatically trusted either: differing exact-window values are surfaced as conflicts.

Every result sets `automatic_resolution_permitted=false`; the result type rejects attempts to construct a permission-bearing result. The helper has no journal deletion/update path and does not select a winner, suppress a source, merge observations, sum metrics, convert currencies or settle reservations. A same-window/same-value pair from two sources remains two retained records with a precedence review flag. Source references and observation IDs must remain visible to any later operator/reporting layer.

Nine new synthetic test functions cover same-source exact duplicate candidates, cross-source duplicate candidates and precedence review, partial overlaps, partial cross-source overlaps, same-window value conflicts, adjacent half-open windows, incomplete retrieval, missing grouping identity, different comparison cells and invalid inputs. (The two different-cell/invalid-input assertions share one test function.) The focused `tests/test_provider_observations.py` inventory is now 50 functions (source count only; not test-pass evidence).

This pairwise assessment is intentionally not a collection-level reconciliation engine. Before any future roll-up, an independently reviewed layer must handle all candidate pairs, interval partitions, duplicate groups, source-precedence policy authorization, source authenticity and metric-specific summation rules. Pairwise labels alone do not authorize financial aggregation.

Tests remain unexecuted because GitHub Actions jobs still fail before runner allocation. No live data, provider request, credentials, export import, spending, source suppression, record deletion, currency conversion, settlement or deployment was used.


### Stage 17D14 — Bounded collection overlap, duplicate groups and coverage gaps (2026-11-29)

- Added assess_provider_observation_collection with immutable ProviderObservationCollectionAssessment and ProviderObservationCoverageGap result types, exported from ai_company.llm.
- Each scan accepts an immutable tuple of 1–100 unique observation IDs, one explicit timezone-aware target interval, and one exact semantic reporting cell: provider, metric-field coverage, currency, scope/reference, granularity, complete non-null grouping values, and model. Source identity, retrieval completeness, interval boundaries and reported metric values remain independently visible rather than being folded into the cell identity.
- The scan evaluates every unordered pair with the D13 classifier. duplicate_candidate_groups returns connected sets of candidate IDs for human review; it does not delete, deduplicate, select or merge source records. Conflict, partial-overlap and cross-source precedence-review pairs remain available independently.
- Coverage gaps are calculated from the interval union of fully retrieved observations clipped to the explicit target interval. Incomplete retrievals are listed separately and never close a coverage gap. This interval-union calculation is temporal coverage only: it does not add, average, resample, currency-convert or otherwise roll up metric values.
- Collection construction rejects duplicate IDs, mixed semantic cells, unknown/missing grouping values, oversized or mutable input collections, invalid target intervals, incomplete pair matrices, and any attempt to enable automatic resolution. No source-precedence policy is established.
- Added eight synthetic regression functions. tests/test_provider_observations.py now contains 58 test functions total (source inventory only; tests are not reported as executed).
- Tests remain unexecuted while GitHub Actions is unable to allocate a runner. No provider access, credentials, live export import, spending, record deletion, financial aggregation, settlement or deployment was used.


## 17D17 — non-secret query provenance fingerprints (2026-11-30)

The OpenAI aggregate reader attaches two hashes to every parsed bucket. `source_query_sha256` binds the query reference, endpoint, UTC range and exact non-secret request parameters, excluding cursor and credentials. `source_filter_sha256` binds scope, endpoint, bucket width, grouping and filters while excluding time range, page size and query reference. This second value lets multiple retrievals cover adjacent windows while preserving the same exact selection semantics.

The filter fingerprint is now part of comparison/overlap identity. Differing fingerprints are different reporting cells; missing fingerprints produce an explicit unknown-provenance blocker. Aggregate collection and partition analysis require a known selection fingerprint. Existing database payloads without these optional fields remain readable but are not eligible for comparison/collection until their selection provenance is explicitly established.

The hashes are local consistency identifiers only. A manually submitted fingerprint is caller-declared; neither hash is a provider signature, source-authentication proof, organization-identity attestation, independent-source proof or request-level billing receipt. Do not use either to settle/release a reservation, infer spend, or sum overlapping observations.


## 17D18 — provenance trust classes and explicit non-claims (2026-11-30)

Aggregate source type and acquisition provenance are now separate fields. The claimed source may be `official_api` or `official_console_export`; the ingestion classification is one of `legacy_unknown`, `owner_submitted_unverified`, `caller_supplied_page_snapshot_unverified`, or `application_connector_captured_unverified`.

The owner manual-ingestion API does not accept caller-set provenance and always assigns `owner_submitted_unverified`. The pure aggregate page parser labels inputs as caller-supplied snapshots. The OpenAI reader changes the label to application-connector-captured only after receiving pages through its injected transport; the production owner route uses the fixed-host HTTPS implementation. This only records which application path handled the pages. It does not verify a provider signature, independently validate the organization/account binding, or prove the data's semantic correctness.

Legacy journal rows without a provenance field are decoded as `legacy_unknown`; they are never upgraded by inference. Comparability, overlap and collection/partition analysis fail closed on unknown or mismatched provenance classes. A mixed owner-submitted and connector-captured pair is not treated as one comparison cell.

Journal views and owner API responses expose explicit false values for `source_authenticated`, `independently_verified`, `request_level_evidence`, and `settlement_eligible`. There is intentionally no independently-verified enum state or owner-settable boolean. Any future independent verification must have a documented provider-controlled proof mechanism and separate verifier/persistence contract. Neither SHA-256 consistency hashes nor an HTTPS retrieval label qualifies.

These controls do not provide provider authenticity or request-level billing evidence. Aggregate observations remain segregated from the request evidence and reservation settlement path.


## 17D19 — read-only independent-verification blocker assessment (2026-11-30)

**Status:** a fail-closed, read-only verification assessment is implemented and exported on draft PR #101. It is not an independent verifier and produces no verified state.

### Provider-surface evidence review

The official documentation reviewed for the current provider surfaces establishes the following boundaries:

- **OpenAI:** the Administration API requires an Admin API key; the organization usage and costs endpoints return paginated aggregate buckets. The referenced API contracts describe JSON fields and pagination, not a detached provider signature or signed evidence envelope. A successful Admin API request over HTTPS is an authenticated retrieval path; it does not itself give this application a separately verifiable provider signature over the returned billing data or prove that the configured organization reference is the intended legal/accounting entity.
  - https://developers.openai.com/api/reference/administration/overview
  - https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/costs
- **Groq:** the documented Prometheus-compatible organization metrics API is Enterprise-only, uses a Groq API key, and returns MetricsQL/Prometheus time series (documented as rate5m). It is an observability surface, not an invoice or exact aggregate-cost receipt, and the reviewed endpoint contract does not describe signed metric payloads.
  - https://console.groq.com/docs/prometheus-metrics
  - https://console.groq.com/docs/projects
- **DeepSeek:** GET /user/balance returns current availability and current balance components (CNY/USD, total, granted and topped-up balance). It does not provide historical usage buckets, invoice line items, or a documented signed historical-evidence envelope.
  - https://api-docs.deepseek.com/api/get-user-balance/

This is a bounded documentation review, not proof that a provider has no other private or future signing feature. No signature or independent-evidence capability is inferred from an endpoint merely because it uses bearer authentication, TLS, a provider-specific hostname, an owner-supplied account identifier, or a local SHA-256 digest.

### Implementation

Added ProviderObservationVerificationAssessment, ProviderObservationVerificationBlocker, and assess_provider_observation_verification:

- It explains five evidence gaps for every current aggregate observation: no provider-controlled proof is attached; organization/scope binding is not authenticated; no provider trust anchor is configured; no provider signature verifier is available; and no proof binds the provider, metric, time window and filters together.
- Legacy records receive an additional ingestion_provenance_unknown blocker.
- Every assessment has verification_status="blocked". The type has no verified constructor state and hard-codes source_authenticated=false, independently_verified=false, request_level_evidence=false, settlement_eligible=false, and automatic_rollup_permitted=false.
- The immutable journal read view now exposes a nested verification_assessment object. Valid records include their precise blocker codes; invalid records return verification_assessment=null while retaining the existing invalid-integrity status. The assessment is derived at read time and creates no database migration or evidence mutation.
- Exported the assessment API through ai_company.llm. Five synthetic regression test functions cover all provenance modes, the legacy-specific blocker, invalid inputs, constructor fail-closed behavior, and journal-view exposure. tests/test_provider_observations.py now contains 87 test function definitions.

### Explicitly not implemented

No provider proof format, public signing-key source, trust-root rotation policy, provider-specific signature verifier, account-ownership attestation, receipt/invoice import, request-level billing reconciliation, reservation settlement/release, metric roll-up, external API call, credential use, spend, or account setting change was added. HTTPS server authentication and local content-integrity checks remain distinct from independent provider-data verification.

A future transition out of blocked requires all of the following before any code can assert independent verification: an official provider-documented evidence format for the exact endpoint/export; a provider-controlled trust anchor and key lifecycle; a verifier with canonicalization and anti-replay checks; a signature covering provider identity, organization/account scope, metric kind, interval, grouping/filter identity and values; independently verified account binding; and an owner-approved evidence policy. Until then, all aggregate evidence remains non-authenticated, non-settlement-eligible and prohibited from automatic financial roll-up.

Tests remain authored, not executed. The GitHub Actions runner allocation block remains unresolved; no test-pass claim is made.

## Stage 17D20 — OpenAI monthly Cost-data CSV export intake manifest (2026-11-30)

**Status:** implemented as an offline, bounded structural intake contract on draft PR #101. No provider export or invoice was imported in this session.

### Official capability evidence

OpenAI's current Help Center documents a dedicated Usage Dashboard **Cost data** CSV export intended to provide a detailed spend breakdown that can reconcile to the invoiced API-consumption amount. For the documented Enterprise invoice workflow, the prescribed settings are: Cost data (not Activity data), Group by Line item, Projects All or one selected project, CSV, invoice service-period start and end dates in UTC, and a 1-day interval. The file is generated and then downloaded from the dashboard. The same Help Center guidance says the relevant organization and UTC invoice service dates must match during reconciliation; a consolidated invoice may require separate exports by organization, including organization-level costs. It also states detailed API costs are no longer on Enterprise API invoices issued from 1 April 2026, with the export flow replacing that monthly detail.

Official references:
- https://help.openai.com/en/articles/20001072-exporting-monthly-usage-details-from-the-api-usage-dashboard
- https://help.openai.com/en/articles/10478918-reviewing-api-usage-and-costs
- https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/costs

The Help Center article documents report settings and reconciliation scope but does not publish a stable CSV header/column contract or a provider-signed evidence envelope. The new parser therefore does not assume column names from third-party tools, does not compute cost totals, and cannot claim the file came from OpenAI merely because the operator declares it did.

Groq's current Billing FAQs say past invoices and receipts can be viewed/downloaded in Groq Console under Settings → Billing → Manage Billing; the usage dashboard is described as near-real-time by model. No machine-readable invoice schema is documented in that FAQ, so no Groq invoice parser is inferred:
- https://console.groq.com/docs/billing-faqs

DeepSeek's public GET /user/balance contract returns current availability and CNY/USD total, granted and topped-up balance components. It remains a current balance snapshot and is not treated as historical consumption or invoice detail:
- https://api-docs.deepseek.com/api/get-user-balance/

### Implementation

Added src/ai_company/llm/openai_console_exports.py and exported its public API through ai_company.llm:

- OpenAIConsoleCostExportDeclaration records operator-declared organization, optional project and invoice references, invoice service-period dates, download timestamp, and the exact supported report settings.
- assess_openai_console_cost_export accepts raw bytes only, bounds input to 20 MiB, 250,000 data rows, 128 columns and 16,384 characters per field, requires strict UTF-8 (optional BOM), rejects NULs, malformed/ragged/blank records, empty/duplicate headers, and validates the documented report-selection settings.
- It returns immutable OpenAIConsoleCostExportIntake with raw-file SHA-256, canonical header SHA-256, a metadata-bound manifest SHA-256, byte count, row count and column names. Constructor invariants recompute the header and manifest digests.
- The raw file contents and row values are not retained in the manifest; only metadata, column names and hashes are returned.
- The intake is explicitly owner_submitted_unverified, verification_status=blocked; blocker codes identify missing provider signature, owner-declared organization binding, and the currently undocumented CSV schema. If the operator does not attest to the official-console origin, a further blocker is added. Attestation is a recorded human assertion, not machine verification.
- A header-only export is explicitly empty; no zero-cost row or zero balance is synthesized.
- All source-authentication, independent-verification, invoice-reconciliation, settlement and automatic-roll-up flags remain false. No observation journal, spend ledger or reservation path is modified.

Added 19 synthetic test functions in tests/test_openai_console_exports.py covering report settings, project scope, BOM/quoting, structural validation, bounded parsing, deterministic content/manifest hashes, redaction of row values, empty exports, immutability and fail-closed status. These are test definitions only and have not been executed by a runner.

### Scope exclusions / next gate

No live OpenAI credential, Admin API call, provider dashboard login, export download, invoice attachment, payment data, billing action, spend, settlement, currency conversion, automatic reconciliation or persistent file retention was used. The implementation is currently a pure offline manifest/structure validator; it does not create durable records or aggregate cost rows.

Before adding numeric parsing or invoice tie-out, obtain a genuine owner-supplied sample export with non-sensitive values and confirm the actual headers against the current OpenAI export. Then implement an explicit versioned schema adapter and independent invoice-period/organization matching. The official vendor schema must be treated as version-sensitive; unknown columns should remain unparsed until reviewed. A local file hash binds the manifest to the bytes only if the original file is retained by the operator; it is not a provider signature or proof of account ownership.

## Stage 17D21 — versioned operator-mapped CSV parsing (2026-11-30)

**Status:** parser/report contract and synthetic regression definitions committed on draft PR #101. No real dashboard export/sample has been supplied or parsed.

### Vendor schema boundary

OpenAI's current dashboard guide says daily cost/usage exports are emitted in files covering 31-day increments and dates are full UTC days. The monthly-cost workflow still prescribes Cost data, Line item grouping, All projects or one selected project, CSV, and invoice service-period dates. Recent or older dashboard ranges and the one-year export horizon are described separately from the API invoice reconciliation process.

The published OpenAI Costs API JSON schema is a separate contract: it documents fields such as bucket start time, amount value/currency, line item, quantity and quantity unit. That JSON schema is **not** the dashboard CSV schema and is not used to guess CSV headers.

Official references:
- https://help.openai.com/en/articles/20001072-exporting-monthly-usage-details-from-the-api-usage-dashboard
- https://help.openai.com/en/articles/10478918-reviewing-api-usage-and-costs
- https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/costs

The current Help Center article still does not provide a stable ordered header/column contract for the monthly dashboard CSV. Numeric parsing is therefore gated by an explicit operator-mapped schema profile.

### Implementation

Added `src/ai_company/llm/openai_console_cost_schema.py` and exported its public API through `ai_company.llm`:

- `OpenAIConsoleCostCSVSchemaProfile` requires a positive version, profile ID, SHA-256 of the sample CSV reviewed by the operator, operator reference and UTC confirmation time, the exact ordered header tuple, and explicit column mappings for service date, line item, amount and either a currency column or a fixed currency. Optional project and quantity/unit mappings must be configured consistently.
- Operator sample confirmation defaults to false and must be explicitly set true. This remains a human assertion; it does not authenticate the operator, sample source, OpenAI organization or billing data.
- The parser first applies the D20 bounded intake checks, then requires exact ordered-header equality with the reviewed profile. A changed, missing, reordered or added column fails closed until a new profile version is reviewed.
- Dates must be exact ISO `YYYY-MM-DD` values within the declared invoice service period. Amounts are parsed as exact `Decimal` values from plain decimal strings; thousands separators, exponent notation, non-finite values and ambiguous formats are rejected. Currency codes remain per-row and are never converted. Negative adjustments are preserved as negative values, not discarded or relabeled.
- Duplicate line-item rows are preserved in source order. No de-duplication, daily aggregation, currency conversion, totals, invoice tie-out or settlement is performed.
- The immutable structured report retains the mapped daily line-item fields and content/profile fingerprints, but has no total field. It explicitly reports no source authentication, independent verification, invoice reconciliation, settlement eligibility or automatic roll-up. Header-only exports remain empty and never imply zero cost.

Added 27 synthetic test functions in `tests/test_openai_console_cost_schema.py` for sample/profile requirements, header drift/order, mapping constraints, exact Decimal amounts, negative adjustments, multiple currencies, dates, quantities, empty exports, immutability, and blocked report flags. Test definitions have not been executed.

### Required owner input before production mapping

A genuine but non-sensitive export sample is still required to create the first real profile. Until its actual ordered headers and field semantics are inspected, the repository contains no vendor-specific/default header names and no profile is preconfigured. Do not put live amounts, organization/project identifiers, invoice references or the original export into a public repository. The operator can keep the source file private, record its SHA-256 locally, and provide only a redacted sample preserving the exact header names/order and representative value formats for review.

A profile mapping is a locally versioned transformation contract, not provider attestation. A successful parse means only that the current file matches the operator-reviewed mapping and values pass structural/type rules. It does not say that the data is from OpenAI, that the export covers every invoiced org/project, or that its rows equal the invoice. Invoice comparison remains a separate future assessment requiring the invoice service dates, billed organization(s), currency, exact invoice consumption amount and any applicable credits/adjustments, all independently reviewed.
