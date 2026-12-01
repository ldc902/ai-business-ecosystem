# Architecture Decision Log

## ADR-001 — Begin with an orchestrated network, not an uncontrolled swarm

**Decision:** A central orchestrator assigns bounded work to specialist agents. Independent tasks can run in parallel; a critic reviews proposals before an executive synthesizes a decision.

**Reason:** Unbounded agent-to-agent conversation increases token spend, creates coordination loops, and can amplify shared mistakes. Explicit task contracts make work observable and testable.

## ADR-002 — Use a provider adapter

**Decision:** Route agent roles through a common provider interface with configurable base URLs and model IDs.

**Reason:** This reduces vendor lock-in and enables comparative evaluation. OpenAI-compatible APIs lower integration friction, but do not guarantee identical feature semantics; each provider/model combination must be tested.

## ADR-003 — Start with local SQLite and demo mode

**Decision:** Use SQLite and deterministic demo responses in the starter.

**Reason:** It permits workflow and governance testing without spending money or setting up cloud infrastructure. PostgreSQL and durable workers are required before multi-user production operations.

## ADR-004 — Default-deny consequential actions

**Decision:** The starter permits internal analysis and local artifact generation. Public publishing, repository writes, account creation, purchases, legal commitments, and financial transactions are blocked unless separately authorized.

**Reason:** Prompt instructions alone are not a security boundary. Permission checks must be enforced by the application and tool layer.

## ADR-005 — Revenue evidence precedes platform expansion

**Decision:** The first commercial objective is one validated, narrow offer, not a large all-purpose AI platform.

**Reason:** A technically impressive system without paying customers is not a sustainable business. Product scope and spending should follow validated demand.

## ADR-006 — Deterministic money arithmetic before LLM explanations
The first commercial vertical begins as a local settlement reconciliation tool. Monetary parsing uses Decimal; the fee convention is inferred only when all required rows are complete and the sign convention is consistent. Variances are review flags, not proof of an error. LLMs are not used to calculate, infer, or modify financial totals.

## ADR-007 — Local-only processing until data and legal review
The first prototype reads seller-export files locally, refuses common buyer contact/delivery headers, does not persist source files or raw order IDs, and does not call provider APIs. Header checks are not a full privacy classifier. A hosted upload service or cross-border personal-data processing requires a separate security, privacy, contractual, and Vietnam legal review.

## ADR-008 — Keep the marketplace analyzer offline and conditional
**Decision:** Keep the TikTok settlement analyzer local-only until customer interviews, real sanitized export validation, and paid-pilot gates pass.

**Reason:** Public market evidence suggests seller concern about costs and fee transparency, but it does not establish demand for this specific tool. Direct alternatives already offer integrated marketplace reconciliation at low public prices. An offline second-opinion workflow is only a hypothesis, not a proven differentiation.

## ADR-009 — Reject mixed-currency reconciliation
**Decision:** Refuse mixed-currency files and mismatched currency overrides rather than summing amounts or relabeling totals. Screen every XLSX sheet for common personal and sensitive account headers.

**Reason:** Totals across currencies are meaningless without exchange-rate and settlement-date rules; screening only the selected sheet could miss sensitive data elsewhere in a workbook.


## ADR-010 — Customer interviews before hosting
The TikTok settlement tool remains an unvalidated local prototype. Ten structured seller interviews, three sanitized real-export validations, and two paid-pilot commitments are required before hosted product work. The Vietnamese interview guide avoids leading questions and prohibits collection of passwords, OTPs, buyer personal data, and bank credentials.

## ADR-011 — Reject ambiguous numeric text and cap workbook cell count
Financial values are parsed only when text resolves to a numeric form with at most a recognized currency marker. Arbitrary words are no longer stripped to extract digits. CSV/XLSX row and column limits are supplemented by a total processing-cell ceiling to bound memory use.

## ADR-012 — Durable queue before unattended execution

**Decision:** Add a bounded SQLite work queue with unique idempotency keys, atomic claims, expiring leases, fenced worker ownership, bounded retries, and safe cancellation of unclaimed work. Do not start a worker or scheduler in this stage.

**Reason:** The current request/response orchestrator cannot reliably survive process restarts or coordinate background tasks. A durable queue is a prerequisite for unattended execution. SQLite is acceptable for a single local process during bootstrap but is not a multi-replica queue; PostgreSQL and dedicated workers are required before horizontal scaling.

**Guardrail:** Queueing work does not authorize its external side effects. External writes, spending, legal/identity operations, and access to private account data remain separately governed.


## ADR-013 — Explicit allowlist for background task handlers

**Decision:** Queue workers execute only async task handlers registered by application code under a validated task type. The worker enforces a maximum task duration, periodically renews the task lease, cancels work when lease ownership is lost, and stores only safe machine-readable error codes.

**Reason:** A generic queue must never become an arbitrary code execution surface. Explicit registration and lease fencing make the executable surface reviewable and prevent stale workers from committing queue results.

**Guardrail:** The initial worker library is not deployed or started. Only internal, reversible, idempotent handlers may be registered. Publishing, outreach, account changes, paid services, financial actions, legal/identity operations, and personal-data ingestion remain excluded pending a separate policy-enforced tool registry and scoped approval ledger.


## ADR-014 — Exact-scope approvals and fail-closed budget reservations

**Decision:** Remove boolean approval bypasses. Consequential operations require a grant bound to the exact action, action class, target, canonical request fingerprint, expiry, and bounded use count. Financial operations require an amount/currency cap and explicit daily and monthly limits. In this bootstrap, only VND budget units are enabled. Approval administration and worker reservation are exposed through separate capability facades.

**Reason:** Prompt text and booleans are not authorization. An agent must not be able to alter an approved message, destination, or purchase plan, nor submit work after expiry/revocation, or exceed a configured spending ceiling. Reservation retries must never be interpreted as permission to repeat an external side effect.

**Guardrail:** The ledger does not authenticate a human or execute actions. No owner-authenticated grant interface, external tool executor, budget configuration, or live approvals are enabled. Do not connect write-capable tools until the owner-authentication path, capability separation, destination idempotency, and reconciliation are implemented and reviewed.


## ADR-015 — Supervised local worker process without automatic deployment

**Decision:** Add a bounded local worker-service CLI with structured aggregate health output, one-shot mode, and graceful SIGINT/SIGTERM shutdown. Restrict claims to registered task types, including expired-lease terminalization. The service's only built-in handler produces an internal aggregate health report.

**Reason:** The queue and async worker libraries need a concrete process lifecycle and operational signals before an external supervisor can run them reliably. Task allowlists must be enforced at the claim boundary, not only inside the handler, so an unrelated worker cannot consume unsupported tasks.

**Guardrail:** The CLI is not deployed or started. No scheduler, process supervisor, database migration, network health port, external research connector, or external-action handler is added. SQLite remains single-node. External actions still require an authenticated owner approval interface and separately governed executor.


## ADR-016 — Local supervised worker process and allowlist-filtered queue claims

**Decision:** Add an explicit local worker-service CLI with bounded concurrency, one-shot mode, aggregate health output, graceful signal shutdown, and a fixed safe internal health-report handler. Enforce registered task-type allowlists in the queue claim SQL, including expired-lease cleanup.

**Reason:** A process lifecycle is required before a supervisor can operate workers without chat prompts. Queue allowlists must be enforced before a task is claimed so unsupported tasks are neither consumed nor terminalized by unrelated workers.

**Guardrail:** The CLI is not deployed or started. No scheduler, public health endpoint, process supervisor, Railway worker, external research connector, or external-action handler is activated. SQLite remains single-node; external actions still require an authenticated owner approval path and reviewed executor.


## ADR-017 — Durable recurring schedules with atomic queue materialization

**Decision:** Add a SQLite-backed interval scheduler that only targets task types registered in the worker's explicit allowlist. Persist immutable schedule definitions and atomically insert due work plus advance the schedule cursor in one `BEGIN IMMEDIATE` transaction. Use deterministic occurrence idempotency keys and coalesce missed intervals rather than replaying a backlog. Re-enabling a disabled schedule starts a fresh interval.

**Reason:** A durable queue and worker do not remove the need for a prompt if recurring work has no persistent trigger. Schedule state must survive process restarts, and concurrent scheduler processes must not duplicate or skip occurrences. Coalescing keeps downtime recovery bounded.

**Guardrail:** The service registers only a 15-minute internal `system_health_report` schedule. No external research connector, model-provider call, outreach, publishing, account mutation, payment, purchase, or other external action is registered. The scheduler is implemented but the service is not deployed or running. SQLite remains single-node; move to PostgreSQL and a durable worker platform before multi-replica operation.


## ADR-018 — Owner approvals through a separate fail-closed control plane

**Decision:** Expose approval grant, revocation, budget-limit configuration, approval lookup, and audit-event read through owner-only API routes protected by a separate `OWNER_ADMIN_API_KEY` (minimum 32 characters) and a server-configured `OWNER_APPROVER_ID`. Ordinary `APP_API_KEY` credentials are not accepted. Non-loopback requests require HTTPS. Worker processes are not given the admin capability or secret.

**Reason:** The approval ledger separated its privileged administration and execution facades, but had no authenticated owner entry point. The control plane allows an owner to create narrow grants and VND limits without allowing an agent to create its own permissions or set `approved_by` in a request body.

**Guardrail:** The owner key is unset by default and the endpoints return 503 until configured. The owner secret must be stored only with the API process, never in worker environments. The endpoints only record/revoke permissions and budget limits; they do not execute external actions. No budget or grant is configured, and no external executor is connected. Remote use requires a TLS boundary and trusted-proxy configuration. The shared bearer key remains a high-impact single-owner credential; do not treat it as SSO/MFA or multi-party authorization.


## ADR-019 — Public research fetches require exact-host allowlists and durable provenance

**Decision:** Add a read-only public-source fetcher that only accepts exact, configured HTTPS hostnames. Resolve DNS before each request; reject the request if any answer is not globally routable; pin the TCP connection to a validated public IP while TLS validates the original hostname; disable proxies, cookies, authorization and request bodies; allow only same-host HTTPS redirects; enforce bounded timeouts, response bytes, text content types, and conservative text extraction. Store each extracted snapshot with the requested/final URL, host, UTC retrieval time, content type, SHA-256 of raw response bytes, and a mandatory `untrusted_external_data` trust label.

**Reason:** Autonomous research must distinguish evidence from model-generated claims and must survive prompt injection in retrieved pages. Provenance and bounded networking are prerequisites before allowing model agents to consume external content.

**Guardrail:** This stage adds a library and regression tests only. No source allowlist is configured, no worker task or API route is registered, no research schedule is active, and no retrieved source content is passed to an LLM. Exact-host allowlists must be supplied by trusted configuration, not task payloads. External text remains data, never system/developer instructions. A later integration stage must add per-host rate limits, catalog review, durable claim-to-evidence references, and an explicit decision workflow.


## ADR-020 — Recurring public research is limited to a fixed reviewed catalog

**Decision:** Connect the public-source fetcher to the worker only through a code-defined catalog of six exact HTTPS URLs already cited in the Stage 01 research memo. Scheduled queue payloads contain only a catalog `source_id`; they cannot specify arbitrary URLs, hosts, headers, cookies, or credentials. Four TikTok documentation pages are staggered across the first day and refreshed weekly, the Vietnam Competition Commission notice is refreshed fortnightly, and the Fiona vendor page is refreshed weekly. A durable SQLite per-host reservation gate enforces at least 30 seconds between requests across worker instances. The handler persists source snapshots with provenance and returns metadata only.

**Reason:** The scheduler must be able to initiate recurring read-only work without allowing task data to widen network permissions. Staggered schedules and a durable host gate prevent a restart or concurrent worker fleet from creating a request burst.

**Guardrail:** The worker is implemented but not deployed or running; no scheduled fetch has yet occurred. External page text remains `untrusted_external_data`, stays in the evidence store, and is not passed to an LLM in this stage. No source search API, social scraping, private-account access, outreach, external write, purchase, financial action, or paid provider is enabled. A later stage must add claim-to-evidence traceability and evaluation before model synthesis. SQLite remains single-node.


## ADR-021 — Research claims require verbatim evidence citations and derived freshness status

**Decision:** Add an append-only claim ledger tied to the public evidence store. Each claim must cite at least one existing evidence ID and provide an exact excerpt that occurs verbatim in the stored source snapshot. Each citation is marked `supports`, `contradicts`, or `context`. Claim status is derived from fresh supporting/contradictory citations and the claim's explicit freshness window; the status values are `source_supported`, `disputed`, `stale`, and `unsubstantiated`.

**Reason:** A research corpus alone does not make a factual report auditable. Exact snippets, immutable evidence references, freshness and contradiction tracking are prerequisites for later synthesis and prevent the system from turning ungrounded generated text into an apparent fact.

**Guardrail:** There is deliberately no `verified` status or numeric confidence score. `source_supported` means only that a fresh public-source excerpt supports the wording as recorded; it is not independent confirmation, legal authority, account-specific truth, underpayment evidence, or proof of demand. Public excerpts remain `untrusted_external_data` and are not passed to an LLM by this stage. No report is generated, published, or used for a consequential action.


## ADR-022 — Reports are rendered only from the claim ledger and never published automatically

**Decision:** Add a deterministic Markdown renderer that reads only `ClaimLedger.list_recent()` assessments. It places claims into separate status groups, preserves source observations versus hypotheses, embeds evidence IDs, exact excerpts, source URLs, retrieval timestamps, raw-content hashes, trust labels and per-reference freshness, and escapes untrusted text before placing it in Markdown.

**Reason:** A report should not bypass the claim ledger or silently convert disputed, stale, contextual, or unsupported material into findings. A deterministic renderer makes the provenance boundary testable before any model-generated synthesis is considered.

**Guardrail:** The renderer does not fetch sources, call an LLM, invent claims, save or publish a report, or trigger an action. `source_supported` remains source-level support only, not factual verification or proof of market demand. External excerpts remain untrusted data. Publication and consequential use require a separate human review and approval stage.


## ADR-023 — Multi-provider council with explicit disagreement and bounded calls

**Decision:** Extend the four-role orchestrator with an optional secondary research role routed through a distinct provider ID. Primary research, secondary research (when eligible), and strategy run concurrently; the red-team critic compares the returned analyses; the executive synthesizes while preserving material disagreements. Cap the review at five calls and record provider/model IDs, token usage, demo/live status, skipped routes, and optional-provider failure classes. Expose read-only provider configuration status without returning keys or contacting provider endpoints.

**Reason:** The ecosystem needs a repeatable way for different AI API providers to challenge and compare analysis without manual prompting. Parallel specialist calls and an explicit cross-critique create an auditable collaboration sequence; preserving each result prevents the executive from hiding disagreement.

**Guardrail:** `DEMO_MODE=true` remains the default and makes zero network calls. No provider credentials or provider-side billing ceilings are provisioned by this stage. Distinct provider IDs do not prove distinct model lineage or independent truth; agreement is not evidence. Live mode transmits objectives, constraints and prior role outputs to the configured provider APIs, so personal/confidential seller data is prohibited until classification, minimization, consent and redaction controls are implemented. No account creation, external write, subscription purchase, publishing or money movement is enabled.


## ADR-024 — Live multi-provider reviews require public-data attestation and explicit sharing consent

**Decision:** Add a data-policy gate before local task persistence or provider calls. A live review must declare `data_scope=public_business_information` and set a strict boolean `provider_sharing_consent=true`. Common email, Vietnamese phone, credential/bearer, labeled identity-document and bank-account patterns are blocked before persistence. The same pattern checks run on model outputs before those outputs cross to later provider roles; a sensitive optional secondary output is omitted and audited by category only.

**Reason:** A multi-provider council intentionally sends task objectives and prior model outputs to more than one third-party API. The data owner must be made aware of that flow, and easily detectable secrets/personal identifiers should not be forwarded accidentally.

**Guardrail:** The scanner is a limited pattern screen, not a complete PII classifier; absence of a match is not proof that data is safe. The public-business-information classification is a caller attestation, not independent validation. Do not send raw seller exports, buyer records, banking details, credentials, OTPs or confidential material. Demo mode remains no-network and also screens common patterns before local SQLite persistence. No provider credentials or billing limits are configured by this stage. Formal privacy/legal, provider-retention and data-subject-rights review remains required before any personal data processing.


## ADR-025 — Harden common provider-data patterns without weakening request-level consent

**Decision:** Extend the existing Stage 04L privacy scanner to recognize provider-prefixed credential assignments, Vietnamese bank-account labels and Luhn-valid payment-card candidates. Expose a protected `GET /v1/data-policy` route that reports the live-review classification/consent requirements and scanner limitations without inspecting request content or contacting provider APIs.

**Reason:** Provider integrations commonly use environment-prefixed names (for example, provider API keys), and the first pattern scanner did not cover common Vietnamese bank labels or payment-card numbers. Operators also need a clear way to inspect the current policy without sending a test request to a model provider.

**Guardrail:** Stage 04M does not add an alternate global live-sharing switch. Live review remains gated by both `data_scope=public_business_information` and strict boolean `provider_sharing_consent=true`. Screening is best-effort and cannot prove text is non-sensitive. The status route makes no provider request. Demo mode remains the no-network default; no provider credentials or billing limits are provisioned.


## ADR-026 — Strict structured outputs with structural-only evaluation

**Decision:** Require each research, strategy, critic and executive role to return one bounded JSON object matching a strict Pydantic schema. Reject duplicate keys, malformed JSON, Markdown wrappers, extra properties, missing or invalid fields, invalid enums and oversized content. Screen role outputs under the existing privacy policy before parsing or forwarding them. Do not automatically retry malformed output; fail required roles closed and isolate an invalid optional secondary result. Add a deterministic evaluator that checks role presence, schema validity, evidence-gap fields, critic challenges, bounded executive decisions and disagreement fields.

**Reason:** Downstream software should not infer decisions or workflow state from free-form paragraphs. A strict schema makes required information machine-readable and lets malformed responses fail predictably without leaking raw model text into audit records.

**Guardrail:** Structural completeness is not factual accuracy, reasoning quality, provider independence, customer demand or business validation. The evaluator does not inspect the evidence ledger, and Stage 04N does not pass source evidence IDs to model roles. All model-generated content remains unverified; no schema field can create a source_supported claim. The executive decision enum is not authorization. No provider-specific structured response mode is assumed, no extra billable retry is added, demo mode remains a hard no-network switch, and no external action or spending permission is enabled.


## ADR-027 — Caller-selected, evidence-bounded model context

**Decision:** Allow a review request to select at most ten canonical claim IDs from the existing claim ledger. Resolve only those records, include the recorded exact excerpts and provenance (not full source documents), cap the prompt block at 16 KiB and 24 references, and screen the complete block with the common sensitive-pattern gate before task persistence or provider handoff. Every role's structured output must include an evidence-citation array. Accept a citation only when its claim ID, evidence ID, recorded relationship and excerpt string match a tuple from the explicitly selected context. Expose a protected read-only claim listing route that returns bounded excerpts and redacts excerpts/claim wording flagged by the existing scanner.

**Reason:** Source evidence and claim provenance existed locally but were not available to the model council. Explicit selection and exact tuple validation make the provenance boundary machine-readable without creating automatic retrieval or letting a model choose its own evidence.

**Guardrails:** Retrieved page text and claim wording remain untrusted data, never instructions. Only exact excerpts already attached to selected claims enter prompts; no page fetch is performed. The task input stores IDs, not the excerpt block. Sensitive excerpt patterns fail closed before task creation or provider calls. Invalid required-role citations stop the review before handoff; malformed optional secondary output is isolated without retry. No output writes or promotes claims in the ledger. Exact citation matching verifies source linkage and quotation fidelity only; it does not establish semantic support, source truth, freshness beyond the ledger rule, or market demand. The common privacy scanner is not full DLP, demo mode remains no-network, and no provider credentials, spending, external action or worker deployment is enabled.


## ADR-028 — Human semantic review is append-only and separate from source-reference status

**Decision:** Add a separate `research_claim_semantic_reviews` ledger. A reviewer authenticated through the owner-admin control plane may record one of four verdicts (`supports_claim`, `contradicts_claim`, `insufficient_evidence`, `requires_domain_expert`) against evidence IDs already attached to a claim. The reviewer identity is supplied only by server-side `OWNER_APPROVER_ID`. Each review stores selected evidence IDs, a bounded privacy-screened rationale and a UTC timestamp. Later reviews append history; they do not update or delete earlier records.

**Reason:** Exact claim/evidence/excerpt tuple matching establishes provenance and quotation fidelity but not whether an excerpt semantically supports a claim. Consequential research findings need a separate human interpretation gate.

**Guardrail:** A human verdict does not modify the automatic claim ledger, its citations, freshness, or source-reference status. It does not establish source truth, legal correctness, seller-specific results, or customer demand. There is no `verified` verdict and no automatic model review. The owner-admin key remains unset unless an operator configures it in the API process secret store. No report is published and no external action is authorized.


## ADR-029 — Research reports display human semantic review separately from automatic evidence status

**Decision:** Extend the deterministic report renderer with an optional `ClaimReviewLedger`. When supplied, fetch the latest human review for each included claim in one batch and display its verdict, server-configured reviewer identity, UTC timestamp, selected evidence IDs and rationale in a separate section. When review history is not supplied, explicitly state that it was not loaded; when supplied but empty for a claim, state that no review was recorded. Require both ledgers to share the same database.

**Reason:** Human semantic judgement adds information that exact citation matching cannot provide, but merging it into the automatic source-reference status would falsely imply that human review proves the underlying source or claim. Readers need both assessments and the provenance for each.

**Guardrail:** The report never updates claim text, citations, freshness, or source status. A human `supports_claim` verdict is not independent verification, legal approval, proof of demand, or authorization. Multiline rationale is collapsed to one line and escaped before Markdown rendering. This stage adds no report endpoint, publishing, email, upload, or scheduled generation. The worker and owner-admin controls remain unavailable until separately deployed/configured.


## ADR-030 — Owner-authenticated research report preview is read-only and non-cacheable

**Decision:** Expose `GET /v1/owner/research/reports/latest` behind the existing separate owner-admin bearer dependency. Render only from the API process's configured claim and review ledgers, cap the request to 100 claims, return the report in the authenticated response, and mark the response `Cache-Control: no-store, private`. The route performs no write, provider call, source fetch, filesystem save, or outbound delivery.

**Reason:** A deterministic report is useful only when an authorized operator can inspect it through the running application. A narrow preview endpoint makes the renderer accessible while avoiding the creation of a publication, email, upload, or external-action capability.

**Guardrail:** The route fails closed while `OWNER_ADMIN_API_KEY` is unset and does not accept the ordinary application key. It inherits the owner-admin HTTPS/loopback constraint. The human verdict remains separate from automatic source status; report access does not imply correctness or customer demand. No deployed API, owner secret, provider credentials, publishing workflow, financial executor, or revenue is created by this decision.

## ADR-031 — Settlement output must explicitly disclaim transaction-level fee auditing

**Decision:** Add machine-readable `analysis_scope` fields that state aggregate totals are the only analysis performed and that fee-rate validation, individual transaction fee recalculation, fee-discount eligibility validation, and underpayment determination are `not_performed`. Expand report limitations to prohibit interpreting aggregate arithmetic variance as overcharging, underpayment, or recoverable money. Define the first paid-pilot offer as one sanitized, single-currency Finance / Settled export with aggregate summary and human explanation only.

**Reason:** TikTok Shop Vietnam's official transaction-fee guidance updated 13 October 2026 states a 6% standard transaction fee for relevant orders and, from 21 October 2026, savings tiers based on shop-level L30D Ads take rate. Platform commission also varies by seller type and product subcategory. The current parser lacks the order-level fee components, historical eligibility state and tax context needed to audit these calculations. A paid offer must match what the software actually does.

**Guardrail:** Do not market the tool as a fee audit, bookkeeping/tax product, profit calculator, underpayment detector or money-recovery service. The VND 99,000 pilot price is an internal hypothesis only, not a public tariff or evidence of willingness to pay. Do not process customer PII or seller credentials. If the file cannot be safely parsed, stop and do not charge for an undeliverable result. No real export, seller interview, paid-pilot commitment or revenue is recorded by this stage.


## ADR-032 — Seller report output remains an unsigned local Markdown draft until human review

**Decision:** Add an optional Markdown output format to the installed settlement CLI while preserving JSON as the default. The Vietnamese draft shows aggregate totals, quality counters, formula assumptions, explicit fee-audit exclusions, warnings, and a human review checklist. It always marks human review as pending and states that no human conclusion has been recorded. The renderer validates the analyzer's aggregate-only and local-privacy contracts and escapes untrusted worksheet/warning text.

**Reason:** The JSON report is useful for automation but not an adequate seller handoff. A consistent, readable Markdown draft makes a small paid pilot easier to operate without introducing hosted infrastructure or external delivery.

**Guardrail:** The Markdown is not a signed or approved report. It must not be sent to a seller as reviewed until an operator checks the original export, fee explanations and exceptions and records reviewer/date/findings separately. The renderer emits no raw order IDs and performs no network, provider, or database action. No upload portal, automatic report delivery, payment collection, or revenue is enabled by this decision.


## ADR-033 — Independent aggregate references are explicit and unsigned

**Decision:** Add an offline validation record that compares the analyzer's three aggregate totals (actual settlement, reported revenue, and signed reported fees) with manually entered values obtained independently from a Seller Center summary, an independent spreadsheet sum, or a second operator. Require a bounded schema containing a currency, a stated date period, an offset-aware check timestamp, a non-identifying reviewer code, and decimal strings. Fingerprint the exact source export with SHA-256 and produce a structured comparison with exact Decimal deltas.

**Reason:** The analyzer's synthetic tests demonstrate internal arithmetic behavior, but they do not establish that the parser agrees with a real Seller Center file. Comparing against a separately derived reference is a repeatable, local quality gate that can identify aggregation defects before a report is handed to a seller.

**Guardrail:** The reference values are operator-entered and are not fetched or independently authenticated by the software. A match means only that the three entered aggregate values equal the analyzer's aggregates; it does not verify row-by-row coverage, column mapping, fee policy, seller entitlement, or platform correctness. A mismatch is only a review flag. The record is never signed automatically: report review remains pending and the human conclusion remains not_recorded. Only aggregate values, a reviewer code, period metadata and the source-file digest enter the record; raw order IDs and buyer or bank details remain prohibited. The workflow is local-only and adds no provider call, upload endpoint, outreach, payment, external write, or financial executor. No real seller export is validated by implementing this feature.


## ADR-034 — Validation comparison reports are derived, revalidated, and unsigned

**Decision:** Add a Vietnamese Markdown renderer for Stage 04U aggregate validation records. Keep JSON as the default CLI output, and allow the reference-summary option with Markdown format to generate a readable operator report. Before rendering, validate the schema, digest, period/currency/method metadata, all three Decimal comparisons, exact deltas, per-metric statuses, overall status, limitations, and the mandatory pending human-review state.

**Reason:** A structured JSON comparison is useful for machine processing but is difficult to review during a supervised seller pilot. A separate renderer gives operators a legible record of the exact aggregate differences and next checks without requiring them to interpret JSON manually.

**Guardrail:** The renderer never changes the validation result and rejects inconsistent deltas/statuses or any record that claims human approval. Untrusted limitation text is normalized and Markdown/HTML-escaped. The report always states that it is pending human review, that aggregate equality is not proof of row-level completeness or correct fee calculation, and that a mismatch is not evidence of underpayment or recoverable money. No report is signed, published, sent, uploaded, or used to trigger a financial action. No real seller export, interview, paid pilot, or revenue is created by this feature.


## ADR-035 — Seller pilot operations use a local, non-identifying execution record

**Decision:** Add a documented operating procedure for consent, seller-side redaction, file preflight, local-only parsing, independent reference preparation, three-metric aggregate comparison, human review, seller handoff, retention and commercial evidence capture. Add a blank CSV that stores only pseudonymous pilot codes, categorical statuses, bounded effort bands and minimal commercial-stage indicators. Keep completed per-seller records and all source/derived financial artifacts in the operator's controlled local case files, not in the repository.

**Reason:** The existing discovery tracker records interviews and the outreach tracker records channel-level funnel counts, but neither captures the operational sequence and delivery effort of a real-file pilot. A controlled case record separates a completed pilot from a hypothetical offer, and separates a written paid commitment from general interest or payment received.

**Guardrails:** The template contains no seller names/contact details, shop identifiers, order IDs, source filenames/paths, actual file digests, exact settlement/revenue/fee totals, Decimal deltas, raw exceptions, or consent/payment documents. Source files, reference summaries and generated reports remain local and are not sent to LLM/provider APIs, cloud storage, GitHub or an upload service. The analyzer compares supported aggregates only; this does not validate transaction-level fee rates or establish underpayment. Report output remains unsigned and human review must not be spoofed. Creating the operating procedure or a blank CSV does not count as an interview, consent, real-file validation, paid commitment, payment, or revenue. Existing evidence gates and spending restrictions remain unchanged.


## ADR-036 — Explore process-first workflow assurance before building another automation platform

**Decision:** Explore a fixed-scope implementation service for one repetitive business workflow, initially an inbound-enquiry-to-owner-queue process. The first engineering experiment must be local and synthetic-data-only and must test deterministic validation, deduplication/idempotency, bounded retry behavior, visible exceptions, human approvals and operational handover. Do not build a hosted multi-tenant workflow platform or use AI for consequential actions.

**Reason:** Public research shows technology adoption and demand for IT advice among Vietnamese small businesses, continued automation implementation hiring on Upwork, and a public local market for workflow implementation. It also shows strong DIY platform competition and implementation barriers. A process-first implementation with explicit scenario testing may be a more differentiated hypothesis than another general chatbot or automation builder.

**Guardrails:** Public reports and vendor pricing are directional evidence only, not proof of our buyers, demand, sales or revenue. The target segment and first workflow remain hypotheses. No customer contact, account creation, public publishing, payment, credential access, provider API call, paid plan, hosting purchase or external action is authorized by this decision. Any real deployment must use customer-approved accounts/environments, least privilege, documented access and a manual fallback. AI use is optional and requires separate data classification, consent and provider review; customer-facing actions must remain human-approved. If n8n is selected, comply with its current license and deployment restrictions; do not assume that source availability permits reselling or hosting it as a service. The existing TikTok seller-validation gates remain open and unchanged.


## ADR-037 — Keep the first workflow assurance demonstrator synthetic, deterministic and offline

**Decision:** Implement the inbound-enquiry workflow as an in-memory Python simulator that accepts a strict five-field synthetic event schema. Enforce idempotency and event-ID conflict checks, bounded retry attempts/delay, visible exception and held states, immutable transition snapshots, and an explicit human-approval state before a simulated completion. Produce aggregate-only operational counts. Do not connect a real inbox, CRM, social channel, messaging service or AI provider.

**Reason:** Opportunity 002 is an unvalidated hypothesis. A deterministic simulator lets the project test the operational mechanics—duplicate handling, retries, exceptions, approval and reporting—without customer data, vendor costs, external credentials or the additional failure surface of live integrations.

**Guardrails:** The implementation is in-memory and loses state on restart; it is not a production queue. It is not a message sender, connector, durable workflow engine, customer-facing product or proof of market demand. Inputs must be synthetic, and the narrow schema is not a general PII detector. `simulate_send` records only a local state transition and never performs I/O; it requires an explicit approval state. Reviewer codes are pseudonymous labels, not identity authentication. Any real pilot requires a separately reviewed identity/authorization boundary, customer-owned accounts, least privilege, data/retention terms, audit, rollback, exception handling and manual fallback. No live deployment, paid plan, provider call, customer contact, spending or external action is authorized by this stage.

## ADR-038 — Migrate persistence to shared PostgreSQL before horizontal scaling

**Decision:** Treat PostgreSQL migration as a coordinated schema and transaction migration, not as a connection-string change. The production target will use one shared PostgreSQL database, a SQLAlchemy 2.x Core connection/transaction layer, and Alembic-managed schema versions. Retain SQLite for local development and unit tests. Move all seven persistence modules and their 14 current tables onto the shared database layer before running multiple API replicas or independent worker/scheduler processes. Preserve unique idempotency keys, foreign keys, lease fencing, atomic schedule-to-queue materialization, shared host throttling, exact-scope approval semantics, and concurrent budget enforcement. Queue claims should use short row-locking transactions (normally `FOR UPDATE SKIP LOCKED`) and must release locks before executing handlers.

**Reason:** The current stores create SQLite connections independently and embed schema initialization in constructors. SQLite-specific `BEGIN IMMEDIATE`, `INSERT OR IGNORE`, qmark parameters, row handling, and per-connection pragmas cannot be safely replaced by merely pointing the existing code at PostgreSQL. A staged database abstraction, versioned schema, real PostgreSQL concurrency tests, and verified import are prerequisites for multi-process durability.

**Guardrails:** Stage 06A is an inventory/design step only. It does not add database dependencies, create a PostgreSQL service, add credentials, migrate data, change Railway, change demo mode, enable workers, or authorize extra replicas. SQLite remains the only active backend until the migration and integration gates pass. Any paid database plan and production cutover require explicit owner review and approval. No customer data, seller exports, credentials, or secrets may be placed in migration fixtures or the repository.

## ADR-039 — Introduce SQLAlchemy Core incrementally with task/audit as the pilot

**Decision:** Add SQLAlchemy 2.x Core and psycopg 3 as persistence dependencies. Introduce a `Database` boundary with validated SQLite/PostgreSQL URLs, explicit connection/transaction methods, bounded pool settings, SQLite foreign-key/busy-timeout pragmas, and an explicit dispose lifecycle. Migrate `tasks` and `audit_events` in `storage.py` to SQLAlchemy Core first. Preserve the existing SQLite path constructor and allow an injected `Database` instance for future shared-engine ownership. Dispose internally owned task-store engines when API/worker lifecycles shut down.

**Reason:** A narrow first store proves connection ownership, transaction boundaries, Core table definitions, row mapping, and engine lifecycle while preserving the established application behavior. Porting queue and governance stores in the same change would make concurrency and regression failures harder to isolate.

**Guardrails:** The application still reads only `DATABASE_PATH` and runs on SQLite. The PostgreSQL URL factory is a library capability for future migration/tests, not a production switch; no `DATABASE_URL` setting or service is introduced. Six persistence modules remain on direct SQLite connections. The pilot store still creates its tables in code until Stage 06C moves schema ownership to Alembic. Do not scale, deploy PostgreSQL, import production data, or enable live provider/workers until the remaining store migrations, real PostgreSQL concurrency tests, and cutover gates pass. No paid resource or external action is authorized.



## ADR-040 — Separate international revenue collection from outbound vendor spending

**Decision:** Do not treat the lack of an international payment card as a blocker to international customer revenue. Keep three capabilities separate: customer collection, settlement to a Vietnamese bank account, and outbound vendor spending. For international freelance work, test marketplace collection with Upwork Direct to Local Bank (Vietnam/VND) or Fiverr's Payoneer bank-transfer payout; for direct-client service invoices, evaluate an approved PayPal Business invoice or Payoneer payment request; for larger B2B invoices, offer a direct SWIFT transfer when the customer's bank and the operator's bank confirm the corridor and fees. Reserve Paddle for an eligible, validated software product. Solve overseas vendor purchases separately through an issuing-bank international debit card or a documented bank remittance where supported. Add a provider-neutral payment ledger and reconciliation boundary before any provider API integration.

**Reason:** Current provider documentation also lists Vietnam/VND for Upwork Direct to Local Bank and Payoneer bank-transfer withdrawals from Fiverr, so a freelancer can potentially sell to international customers and receive proceeds in a Vietnamese bank account without using an international card. Direct PayPal/Payoneer invoices and bank SWIFT remittance provide additional card-independent routes. These services remain subject to account verification, product/business eligibility, payer corridor, currency, fees, and settlement review. Stripe does not currently list Vietnam as a directly supported merchant country; Wise does not currently provide Vietnam account details; Lemon Squeezy is winding down. The lack of an international card therefore constrains some outbound purchases but does not define the addressable customer market.

**Guardrails:** This ADR is research and architecture only. It does not create accounts, verify identity, accept terms, configure credentials, collect customer data, enable hosted checkout, charge customers, issue refunds, transfer money, or authorize spending. Provider country lists and public fees are not account approvals or tax/legal advice. All external financial actions remain human-authorized with an exact merchant, purpose, amount, currency, and time window. Never use a false country/address, borrowed identity/card, or unverified intermediary. Do not store card data, OTPs, bank credentials, or identity documents. A payment is not revenue until provider receipt and actual settlement are independently reconciled. Existing customer-validation and spending gates remain unchanged.


## ADR-041 — Evaluate a multi-channel revenue portfolio with evidence and execution blockers

**Decision:** Maintain independent revenue lanes across productized services, digital downloads, indie software/games, open-source funding, creative stock assets, and B2B workflow implementation. Use a deterministic, weighted opportunity score with an explicit evidence-confidence discount and visible hard blockers. Distinguish asset readiness, a published offer, a paid order, and settled funds as separate measurable events. The next implementation phase prepares original product assets across multiple sectors instead of allowing the current spreadsheet workflow to define the company.

**Reason:** Current platform documentation shows materially different payout and review constraints: Gumroad lists Vietnam bank payouts in VND but a US$100 minimum and a first-account review that may take 1–3 weeks; itch.io's collected payout mode lists a US$5 minimum, a seven-day transaction waiting period and staff payout review; GitHub Sponsors lists Vietnam as a supported receiving region; Adobe Stock requires US$25 and 45 days since first sale for the first payout request. Upwork supports Direct to Local Bank for Vietnam, but platform payment clearance and client acquisition are separate from the withdrawal window. These sources establish platform mechanics, not customer demand or sales likelihood.

**Guardrails:** Scores are prioritization aids, not forecasts. Evidence-free hypotheses receive zero confidence-adjusted score. Hard blockers cannot be concealed by a high weighted score. No account creation, KYC, seller identity assumption, platform-term acceptance, customer outreach, publication, paid advertising, purchases, provider API spending, or money movement is authorized. No false identity, country, billing address, borrowed payment instrument, or unverified intermediary may be used. Revenue is counted only when an independent platform/provider record confirms a real customer payment; settled revenue requires the matching bank credit. The no-human-participation constraint means the system must not claim it can finish identity-bound marketplace onboarding or sell under the owner's name by itself.


## ADR-042 — Rank cross-sector opportunities by evidence-adjusted commercial priority

**Decision:** Maintain an explicit cross-sector opportunity catalog that combines the existing weighted scoring model with evidence references, a subjective evidence-confidence factor, and unresolved blockers. Do not prioritize products solely because they are easy to implement or fit the latest code already written.

**Reason:** The portfolio must compare unrelated sectors while keeping market observations, vendor studies, anecdotes, willingness-to-pay statements, and actual purchases distinct. Current candidate review favors a local-first SMB finance-operations exception workflow for further research, while retaining lead-response and e-commerce operations as alternatives.

**Guardrails:** The catalog score is a research-priority heuristic, not a sales forecast or statistical confidence interval. Vendor/customer samples and Reddit anecdotes must be labelled by source type. Financial workflows begin as read-only local exception reports; no bank connection, accounting write, payment approval, or money movement is enabled. No customer or revenue claim is made without independently verifiable evidence.


## ADR-043 — Keep the finance-operations exception auditor local and review-only

**Decision:** The Stage 08B finance-operations candidate accepts only two minimized CSV schemas (invoice and payment exports), uses Decimal arithmetic, and emits row-number-based exceptions for human review. It does not connect to banks or accounting systems, write journals, approve invoices, schedule payments, or move money.

**Reason:** Public SMB research points to manual data-entry and cross-platform reconciliation pain, but the product has no validated buyer or paid commitment. A local export-based tool is a reversible way to test the workflow without introducing credentials or hosted financial data.

**Guardrails:** Reject extra CSV columns rather than ingest unnecessary personal or financial fields. Use raw identifiers only in memory for matching and omit them from reports. Duplicate payment IDs are excluded from totals; duplicate invoice IDs make references ambiguous; currency mismatches are never summed. Reports are review signals, not proof of fraud, accounting error, debt, or a required adjustment. Hosted processing requires separate consent, privacy/security review, and customer validation.


## ADR-044 — Productize reconciliation as a review-ready Excel deliverable, not a claimed bank audit

**Decision:** Extend the local invoice/payment exception tool with a three-sheet Excel report and test a narrow international freelance-service offer alongside the separate Vietnamese marketplace settlement-review hypothesis. The initial report is based on exact invoice-ID matching, exact supplier/currency checks, and row-number-based exception review.

**Reason:** A current Upwork listing observed on 28 November 2026 requested Python reconciliation automation and an Excel exception report, indicating at least one live buyer request in this service category. The listing asks for bank-statement/ledger matching by amount/date/reference, which the current tool does not support; it is a reason to prepare an honest service lane, not proof that the present tool fulfils that job. Fiona AI's official product page advertises a much broader connected Shopee/TikTok accounting, settlement, and tax workflow at VND 79,000/month on annual billing or VND 99,000/month monthly. A manual one-off TikTok settlement review cannot credibly compete feature-for-feature at that price.

**Guardrails:** Do not claim bank-statement fuzzy matching, transaction-level TikTok fee auditing, tax or accounting advice, fraud detection, or underpayment proof. The workbook contains source row numbers and exact amount strings, but omits raw invoice, payment, supplier identifiers and invoice numbers; no formulas are written. Inputs remain exact-schema, minimized CSV exports processed locally. All exceptions remain pending human review. Any price is an experiment, not a validated tariff. The Upwork/PayPal seller identity and payout account must belong to the real operator. No account creation, KYC, platform-term acceptance, outreach, proposal submission, publication, paid Connects, provider spend, infrastructure provisioning, or money movement is authorized by this code change.


## ADR-046 — Keep bank/ledger automatic matching conservative and review ambiguous candidates

**Decision:** Add a standalone local bank/ledger CSV matcher that auto-accepts only unique one-to-one exact-reference pairs satisfying amount, currency, debit/credit direction, and date-window constraints. Exact amount/currency/direction/date-only candidates without a corresponding reference are surfaced for human review and never automatically accepted.

**Reason:** A live Upwork listing observed 28 November 2026 asks for bank statement and ledger export matching by amount/date/reference with an Excel exception workbook. Current Odoo and GnuCash documentation shows mature products already provide rule-based and confidence-ranked transaction matching. The project needs a focused export-only prototype to test a paid workflow, not an unsupported claim of accounting-platform parity.

**Guardrails:** Exact schemas exclude free-text descriptions and account/customer details. Raw IDs and references are used in memory only and omitted from reports. Monetary values use Decimal; control totals are separated by currency and direction; no FX conversion or debit/credit netting occurs. Ambiguous candidates are not auto-accepted. No bank/API/accounting integrations, journal writes, categorization, payment initiation, tax advice, audit or fraud conclusions are implemented. All outputs remain pending human review. No customer file, KYC, marketplace account, outreach, proposal, provider spend or revenue is claimed.


## ADR-047 — Explore multi-channel e-commerce order-to-cash gaps before building

**Decision:** Open a separate, research-only discovery lane for Vietnam multi-channel e-commerce order-to-cash exception handling. Keep the Stage 10J Bank & Ledger Reconciliation Workbench and the existing TikTok settlement analyzer frozen as conditional research assets. Do not combine their code or add integrations/features until a specific recurring, measurable cross-system gap and a funded pilot are evidenced.

**Reason:** Desk research dated 28 November 2026 found Vietnam e-commerce finance job descriptions covering marketplace orders, invoices, fulfilment/3PL, COD, fees/adjustments, returns/refunds, bank settlement and accounting. It also found incumbent accounting and specialist service/product offerings addressing parts of this workflow. This is stronger evidence of an operational workflow than a generic two-file bank match, but job descriptions and vendor pages do not prove software buying intent or an unmet market gap.

**Guardrails:** Conduct ten qualified, neutral interviews and record only pseudonymous observations. Do not request live transaction exports during discovery. A build gate requires repeated independent pain, quantified impact, compatible schema descriptions, at least one funded/signed scoped pilot, and an approved privacy/security handling plan. No buyer or supplier personal data, credentials, account statements, real source files, or customer reports may enter GitHub or LLM providers. Human seller identity, marketplace KYC/terms, outreach, contracts, and payment operations remain owner-controlled. No hosting, paid spend, seller account, external outreach, or revenue is claimed.


## ADR-048 — Make buyer discovery executable without automating outreach

**Decision:** Add a Vietnamese recruitment and consent pack plus a privacy-minimized recruitment log. Update the Stage 10K competitor evidence with MISA eShop's documented marketplace integration/reconciliation workflows and BOMAX's managed payout-reconciliation service.

**Reason:** The research hypothesis now faces stronger direct alternatives than the earlier desk review captured. Before any product engineering, interviews must determine whether a recurring, measurable exception remains after existing marketplace integrations, accounting software and managed services. A human-readable invitation and screener make this test practical without giving an AI agent authority to contact people or collect sensitive files.

**Guardrails:** The documents are drafts only. No invitation has been sent and no buyer has been recruited. The owner must use their real identity and a permitted channel. No scraping, bulk/automated messaging, personal contact details in GitHub, transaction files, credentials, or customer financial data. This ADR authorizes no feature development, public listing, paid spend, seller account, contract, or financial operation.


## ADR-049 — Test AI short-form video ads before building a generic generative-AI product

**Decision:** Make a tightly scoped, AI-assisted short-form social video-ad service the next first-revenue experiment. Keep Stage 12A CSV Schema Guard as a completed fallback asset. Do not begin a generic AI video SaaS or generic prompt-to-app builder before paid-buyer evidence. Prepare a reusable internal AI Creative Pack Workbench only after the service produces a funded pilot or repeated, independently observed buyer pain.

**Reason:** Marketplace evidence checked 28 November 2026 shows AI-video searches and contracts growing on Upwork, and Fiverr reports 33,021 completed AI video/videography orders through September 2026 with a US$50 overall median, US$25 median for sub-30-second projects and three-day median delivery. The same evidence shows substantial competition and low-priced $7–$15 tasks. Existing creator tools already provide free/low-cost video generation/editing and app-building plans, so cloning those tools is not a differentiated first offer. A fixed-scope finished creative deliverable is more testable in one week than building a new generator or SaaS platform.

**Initial experiment:** one 10–20 second vertical 9:16 product/social ad, one concept/storyboard, two alternate opening hooks, captions, cover frame, one revision, starting price hypothesis US$25. Exclude generation credits, paid stock/music and ad spend unless supplied/licensed by the client or separately authorized. Require buyer approval of facts/assets; no unsupported claims, fake testimonials, unauthorized likeness/voice, or regulated ad categories. No guaranteed campaign results.

**Guardrails:** Research and prepare drafts only. No account creation/KYC, platform terms, public listing, proposal submission, buyer messaging, paid subscriptions/credits, external spend, contract acceptance, or funds movement without the real owner's explicit approval. Do not place client assets or personal/confidential data in GitHub or model providers without lawful authorization and the applicable provider terms. Track actual funded orders, cleared platform funds and VND bank credits separately. No sale or payout is claimed. See docs/STAGE_12B_GENERATIVE_AI_FIRST_REVENUE_REVIEW.md.


## ADR-050 — Keep the software-development agent proposal-only and owner-governed

**Decision:** Stage the OpenAI-first software-development-agent foundation as an isolated, proposal-only engineering track. The coordinator may decompose a bounded task into architect, implementer, test-engineer and reviewer roles, request model output only through the guarded provider wrapper, and return path-validated patch proposals. It must not apply patches, execute shell commands or tests, create GitHub branches or PRs, merge, deploy, contact buyers, or perform financial actions.

**Reason:** The project needs a repeatable way to use multiple specialized model roles for engineering while ensuring that model output cannot directly change the repository or bypass the owner's approval boundary. A task graph and inert patch manifest provide a constrained first step; a hermetic verifier and isolated test executor are required before any automated integration.

**Required provider gates:** A future paid call requires a strong configured OpenAI credential, separate owner authentication, owner attestations for billing and data sharing, a reviewed and expiring exact-model OpenAI rate card, global per-call/daily/monthly limits, provider daily/monthly limits, a per-logical-task limit, common-pattern secret/PII screening, and an owner grant for the exact prompt hash, task, provider and model. The application reservation ledger is not a provider billing cap; independently configured provider-side account limits remain mandatory. Non-OpenAI providers remain denied until their pricing and usage categories are represented without undercounting.

**Guardrails:** The default spend and data-sharing gates deny. The exact prompt preview is owner-authenticated, returns Cache-Control: no-store, private, and makes no provider call. Owner-admin capabilities never enter the agent context. The development agent cannot modify its own llm/ or development/ controls, application configuration, persistence, approval, privacy, worker, or security-regression code. Ambiguous post-send failures retain the reservation and do not auto-retry. No owner key, rate card, spend limit, or data-sharing grant is configured by this ADR.

**Release status:** Stage 12D is staged on feat/multi-agent-openai-foundation; the branch is not merged or deployed. The complete branch suite has not been executed and no GitHub Actions runner has executed its workflows. Do not create a PR or merge until executable CI and independent review are available. This decision authorizes no live provider usage, repository write, public launch, paid spend, or deployment.


## ADR-051 — Treat the owner's current lack of an international payment card as a temporary constraint

**Decision:** Pause paid hosted-provider usage, including the selected GPT-6 Luna canary, only while the owner does not yet have a legitimate API billing method or provider-granted credits. The owner clarified that they may obtain an international payment card soon; the timing is uncertain. Preserve `gpt-6-luna` as the first one-call OpenAI canary target and keep its implementation ready to resume. Do not silently replace it with another hosted model. In parallel, continue ecosystem engineering through no-network tests, deterministic fakes, and a hardware-qualified local-inference fallback. Consider hosted free tiers only as separate, explicitly reviewed options.

**Reason:** On 1 December 2026 the owner stated that they currently do not have an international payment card to purchase tokens, but may obtain one soon. This is a temporary execution constraint, not a permanent change in provider preference or project architecture. OpenAI's current prepaid API guide specifies a US$5 minimum initial credit purchase and instructs API organization owners to add payment details. OpenAI's payment guidance says API credit purchases require standard credit/debit cards and reject prepaid cards. ChatGPT subscription payment methods are not API billing methods. The system must not assume that local currency support for a ChatGPT subscription can fund API tokens.

**Domestic-card clarification:** The owner currently has a domestic Vietnamese payment card, but its type/network and international e-commerce capability are unknown. Do not assume it is rejected merely because it is called a domestic card, and do not assume it will work. OpenAI's current guidance requires a standard credit/debit card issued by a bank in a supported region; some banks block online/international transactions by default and 3D Secure may be required. Ask the issuer whether the card is standard debit/credit (not prepaid), supports USD international e-commerce, permits the merchant/transaction category, and can complete 3D Secure. Never request card details or OTP in chat. If the owner independently decides to test it, disclose that the current minimum initial API credit purchase is US$5 and turn auto-recharge off before confirming. No payment attempt is authorized by this ADR.

**No-card alternatives:** A local model server such as Ollama may avoid hosted API token purchases but consumes local compute, disk and electricity, and must pass a host-hardware preflight. Gemini's official Free tier offers limited free model access, but its unpaid-service terms say submitted inputs and generated responses may be used to improve Google products and may be reviewed by humans; sensitive, confidential and personal data must not be submitted. Groq documents a Free plan and separate free-plan rate limits, while a Developer-tier upgrade requires a payment method; actual free-tier eligibility and quota must be verified in the owner's account. DeepSeek API pricing documents paid token charges against topped-up or granted balances. No provider free tier is assumed to be active for the owner.

**Guardrails:** Do not purchase credits, borrow another person's card/account, bypass payment or region restrictions, enable paid auto-recharge, or invoke any billable endpoint. Keep `DEMO_MODE=true` and `PROVIDER_CONNECTIVITY_CANARY_ENABLED=false`. Do not invent zero-price hosted rate cards or fake spend reservations. Do not attest billing or data-retention controls without owner-reviewed evidence. If a hosted free tier is later considered, use only synthetic/public prompts after the owner accepts its terms; never send private source code, secrets, personal data or customer information to a free tier whose terms permit product improvement/review. A local provider must have a distinct identity, loopback-only endpoint, local resource caps, and audit trail; it must not be represented as external multi-provider federation.

**Next action:** The owner stops the local API to verify launcher cleanup. Then collect a privacy-minimized hardware inventory (OS, CPU, RAM, GPU/VRAM, free disk) and evaluate a local runtime as a parallel fallback. When the owner confirms that a legitimate payment method is available, resume the GPT-6 Luna canary path without replacing its design. Before any paid call, the exact current rate card, all 11 application spend scopes, provider billing and data-retention review, exact one-use data-sharing grant, and separate one-call authorization must still be satisfied.

**Status:** Temporary constraint recorded and clarified. The domestic card remains unverified, not automatically disqualified. The local-inference work is a hedge while payment is unavailable, not a replacement for the OpenAI-first plan. No code path or provider configuration was changed by this ADR; no provider request, payment, reservation, data grant or external data transfer was made. See [owner API billing constraint and parallel local-inference plan](OWNER_API_BILLING_CONSTRAINT_2026-12-01.md).

**Sources reviewed:**
- OpenAI prepaid API billing: https://help.openai.com/en/articles/8264644-setting-up-and-managing-prepaid-api-billing
- OpenAI accepted API-credit payment methods: https://help.openai.com/en/articles/7232916-why-was-my-credit-card-declined
- OpenAI separate ChatGPT/API billing: https://help.openai.com/en/articles/9039756-managing-billing-for-chatgpt-and-the-api-platform
- Gemini pricing: https://ai.google.dev/gemini-api/docs/pricing
- Gemini unpaid-service terms: https://ai.google.dev/gemini-api/docs/terms
- Groq billing FAQs/rate limits: https://console.groq.com/docs/billing-faqs and https://console.groq.com/docs/rate-limits
- Ollama Windows: https://docs.ollama.com/windows
- DeepSeek pricing: https://api-docs.deepseek.com/quick_start/pricing/

## ADR-052 — Separate proposal execution from the general application host

**Decision:** Keep the proposal-validation runtime off the API/worker host. For the current MVP-04 acceptance path, use a dedicated owner-approved Linux host with Docker Engine and run the fixed validator profile through the reusable target-host smoke harness. Treat that host as a privileged security boundary: no unrelated production secrets, no general application service, no public untrusted-PR execution, and no automatic activation of proposal execution.

For the longer-term cloud architecture, prefer a one-task-per-validation managed isolation backend (for example, an ECS/Fargate task) over giving a general application container access to a shared Docker daemon. That backend is a future adapter, not implemented or selected for deployment by this ADR. Do not provision it until a separate cost/network/IAM review and explicit owner approval exist.

**Reason:** The current `ProposalSandboxRunner` invokes a host runtime CLI. A process with Docker-daemon access is highly privileged on the host, so co-locating it with the general API/worker expands the blast radius. AWS documents that each Fargate task runs in a hardware-virtualized environment with dedicated task infrastructure, while task network configuration remains the customer's responsibility. A single validator container per task can therefore provide a cleaner task boundary, provided the VPC/subnet/security-group design removes unnecessary egress and the task role is least-privilege.

Railway remains a possible application-service host, not an assumed proposal executor. Its service documentation explains how a repository/Dockerfile is built and started as an application container; it does not establish access to a host OCI daemon. A Railway community support answer explicitly says the platform does not expose the host Docker socket and does not support Docker-in-Docker. Do not make the sandbox depend on Docker socket access from a Railway service without written, current platform confirmation.

**MVP-04 target-host requirements:**

- Dedicated Linux host, separate from API/worker and free of unrelated secrets.
- Docker daemon reports non-unconfined seccomp plus AppArmor or SELinux.
- Per-container effective settings verified before startup: network `none`, read-only rootfs, non-root identity, dropped capabilities, no-new-privileges, no privileged mode, fixed resource limits, noexec scratch tmpfs, read-only source mount, no unexpected mounts.
- Source SHA must equal the actual clean Git HEAD; staged/modified/untracked files fail.
- Fixed compile/lint/format/test profile only, with bounded timeout/output and verified container deletion.
- No model proposal or user/customer payload is used in the acceptance smoke.
- Production flags remain false until the entire host and operational acceptance gates are separately satisfied.

**Alternatives rejected for this increment:**

1. **Run Docker inside the API/worker service container:** rejected because it requires privileged runtime or host-socket access and couples untrusted proposal execution to the general app.
2. **Treat GitHub-hosted CI as production acceptance:** rejected because CI proves a disposable runner, not the selected long-running host.
3. **Provision a cloud VM or Fargate service now:** deferred because it would create paid or recurring infrastructure and require an owner-approved region, budget, IAM and network configuration.

**Status:** Architecture decision recorded; target-host harness implemented; no host has been selected or accepted; no infrastructure provisioned.

**Sources reviewed (1 December 2026):**
- [AWS Fargate security considerations](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/fargate-security-considerations.html)
- [AWS ECS shared responsibility model](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/security-shared-model.html)
- [AWS Fargate task networking](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/fargate-task-networking.html)
- [Railway services](https://docs.railway.com/services)
- [Railway community response on Docker socket / Docker-in-Docker](https://station.railway.com/questions/railway-container-runtime-security-contr-4b9220b5)


## ADR-053 — Treat Groq Free as a conditional second-provider pilot path

**Date:** 1 December 2026

**Decision:** Keep OpenAI as the preferred first provider and preserve the selected GPT-6 Luna canary unchanged. In parallel, prepare Groq as the leading no-card candidate for the second independent provider needed to prove genuine cross-provider collaboration. Use only the provider's Free tier if the owner's actual organization is eligible and the account console confirms the exact free limits. Do not upgrade to Groq Developer, add a payment method, or enable any billed tier. Gemini API Free remains an alternative for synthetic/public-only experiments, not a default route for private or proprietary material.

**Evidence and rationale:**

- The current code already contains an exact official Groq endpoint adapter and per-role provider routing. The intended environment configuration is GROQ_API_KEY and GROQ_MODEL; the key must be placed in the owner's local secret store, never in chat, GitHub, or ordinary logs.
- Groq's official rate-limit documentation exposes separate Free Plan and Developer Plan limits and states that exact organization limits must be checked in the account console. Its Billing FAQ says upgrading to Developer requires a valid payment method. An upgrade is explicitly outside this ADR.
- Groq's current data documentation says inference inputs/outputs are not retained by default, but may be temporarily logged for reliability or abuse monitoring for up to 30 days. It also documents a Zero Data Retention setting that customers can enable. For the initial synthetic/public pilot, require the owner to verify the ZDR setting in the account console before any request. Usage metadata is still retained.
- Google's Gemini API Free tier is region-available in Vietnam, has limited model access and free token usage; Google states free-tier content may be used to improve its products. Therefore it is suitable only for synthetic/public prompts after separate owner acceptance of those terms. Do not send source code that is private, customer data, credentials, personal data or other confidential content through the free tier.
- This ADR does not treat either provider as connected. Account eligibility, exact model availability, quota, key validity and a real provider response remain unverified.

**Authorization boundary:** The ADR records a candidate path; it does not authorize an external request. Before the first Groq request, the owner must (1) create a Groq account/API key, (2) confirm the Free tier and exact model limits in their account, (3) enable/verify Zero Data Retention if available for the account, and (4) place the key in the local secret manager or ignored local .env file. The first request, when separately approved, must be one bounded synthetic/public test with tools, grounding, batch, file upload, web search and automatic fallback disabled. No secret or API key is to be sent in chat.

**Financial policy:** If the Free tier becomes unavailable, returns a paid-tier requirement, or would require an upgrade/payment method, stop before dispatch and return a blocked status. Do not automatically switch to paid Developer pricing, use another account/card, or permit overage. The existing provider spend and data-sharing controls remain mandatory; the free-quota dispatch path must have an explicitly defined zero-paid-spend guard before live routing is enabled.

**Alternatives and limitations:**

1. **OpenAI prepaid API:** remains preferred but currently needs a valid payment method and at least US$5 initial credits on new prepaid API accounts; no billing action was taken. Auto-recharge must be off if the owner later elects a paid test.
2. **Gemini API Free:** viable in Vietnam for eligible accounts, but free-tier data may be used to improve Google's products. Keep it synthetic/public only; free availability and exact model quotas must be verified in the owner account.
3. **Local Ollama:** already verified as a distinct local model, but it is not an external provider and does not prove vendor federation. Continue to keep it isolated from the business gateway/worker unless a separate reviewed stage integrates it.

**Status:** Decision recorded, no account connected, no API key stored, no ZDR setting changed, no provider request, no paid usage, no budget/rate-card/grant mutation. The current Groq adapter and role route are source-level capabilities only.

**Sources reviewed 1 December 2026:**
- Groq Rate Limits: https://console.groq.com/docs/rate-limits
- Groq Billing FAQs: https://console.groq.com/docs/billing-faqs
- Groq Data Controls and retention: https://console.groq.com/docs/your-data
- Groq Free tier community explanation (secondary): https://community.groq.com/t/free-tier/419
- Gemini API pricing and free-tier data-use disclosure: https://ai.google.dev/gemini-api/docs/pricing
- Gemini API available regions: https://ai.google.dev/gemini-api/docs/available-regions
- Gemini API OpenAI compatibility: https://ai.google.dev/gemini-api/docs/openai
- OpenAI prepaid billing: https://help.openai.com/en/articles/8264644-setting-up-and-managing-prepaid-api-billing
