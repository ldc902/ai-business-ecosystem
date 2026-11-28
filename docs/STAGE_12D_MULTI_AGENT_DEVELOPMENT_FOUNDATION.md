# Stage 12D — Multi-agent development foundation

**Status:** initial implementation staged on `feat/multi-agent-openai-foundation`; mock-based offline tests are present but branch CI has not executed. No live provider calls, private repository source transfer, paid usage, deployment, or merge have been performed.

## Objective

Introduce a separate software-development-agent foundation without changing the existing business opportunity council. The first provider is OpenAI, selected by the owner. Other provider integrations remain deferred until the first adapter contract and spending boundary are stable.

## Included in this stage

- Provider-neutral request/response types and a provider protocol.
- An OpenAI Responses adapter using `AsyncOpenAI.responses.create`.
- Stateless requests with `store=False`, no tools, disabled parallel tool calls, and SDK retries disabled.
- Exact configured model enforcement, HTTPS hostname/port validation, and sanitized provider errors.
- Strict usage parsing: missing usage is rejected; input/output/total counts must be valid non-negative integers; total must equal input plus output; cached and reasoning details cannot exceed their respective totals.
- A spend-guard wrapper whose default policy denies paid calls before contacting the provider.
- A spend reservation protocol. Ambiguous failures do not release reservations or retry automatically.
- Development task contracts for architect, implementer, test engineer, and reviewer roles.
- Deterministic task dependency layers, bounded task counts, explicit path allowlists, patch-size limits, and reserved secret/configuration paths.
- Regression tests using fake model clients plus a temporary SQLite spend ledger with synthetic test prices.

## OpenAI SDK compatibility

The Responses API support was added to the official Python SDK in version 1.66.0 (11 March 2025). The project dependency floor is raised from 1.50 to 1.66.0. The dependency upper bound remains below 3.0 so a new unreviewed major version is not admitted automatically.

Official references:
- https://github.com/openai/openai-python/releases/tag/v1.66.0
- https://developers.openai.com/api/reference/python/resources/responses
- https://developers.openai.com/api/reference/python

## Paid-use safety

The new `DenyAllProviderSpendGate` is the default. It blocks requests before the OpenAI adapter is called. No production rate card, budget, API key, live mode, or paid usage is configured by this stage. The test suite uses synthetic rates only.

The new `ProviderSpendLedger` is a SQLite reservation-ledger implementation. It uses immutable versioned rate cards for exact provider/model pairs, integer USD micro-units, and atomic `BEGIN IMMEDIATE` reservations. It reserves the full output-token ceiling and a conservative input-token estimate derived from UTF-8 prompt bytes plus framing headroom. Daily and monthly usage is assigned to the UTC period at reservation time, not settlement time.

Every paid request requires six limits: global per-call, global daily, global monthly, provider daily, provider monthly, and task lifetime. A missing rate card or any missing limit denies the request. Outstanding reservations count against budgets; completed reservations are reconciled using provider-reported usage; ambiguous failures are not automatically released or retried. Actual usage that exceeds its token or cost reservation is recorded as an overage.

The current input-token ceiling is a conservative byte-based estimate, not a provider tokenizer result or a mathematical guarantee of the provider's billable token count. The application ledger is therefore a preflight spending control, not a provider-side billing cap. Provider account-level spending limits must also be configured independently before live use.

The ledger exposes separate `ProviderSpendAdmin` and `ProviderSpendExecutor` capabilities. The executor can only reserve and settle. The admin facade can create/revoke rate cards, set budgets, inspect usage, and release unresolved reservations when supplied with an evidence reference. The API now exposes these operations only behind the existing separate `OWNER_ADMIN_API_KEY` and server-configured `OWNER_APPROVER_ID` control plane; the ordinary application bearer key is not accepted. Remote owner-admin access requires HTTPS. No owner key, rate card, or spending limit is configured by this branch.

Each rate card must carry a pricing-source URL on the provider's official domain, a review reference, and the authenticated owner ID and timestamp. The system validates the URL's HTTPS host, credentials, port, query and fragment properties, but **does not fetch or independently verify the pricing page**. The owner review reference is an audit record, not cryptographic proof of source correctness. Rate-card and budget administration is not passed to agents or workers.
No model may receive the spending-admin capability or create its own approval. The provider request path remains fail-closed; recording rate cards and budget limits does not itself turn on paid calls.

## Development execution boundary

The included task planner and patch manifest validate task DAGs and writable paths. Write scopes must be anchored below explicit literal directories; repository-wide recursive scopes are rejected. Application configuration, provider routing, approvals, privacy, workers, schedulers, CI configuration, dependencies, secrets, and key security regression tests are protected. The contracts do not yet apply patches, create branches, execute shell commands, run tests, or merge code.

Before executing model-generated source:
1. Add a verifier for the actual complete changed-file set, content digests, base blob SHAs, file modes, and symlinks.
2. Run tests in an isolated executor with no provider keys, no GitHub write token, no network egress, bounded CPU/memory/processes, and disposable filesystem state.
3. Keep repository-control files, CI workflows, dependencies, lockfiles, container definitions, and secrets outside model-agent write scopes.
4. Require independent review and successful executable CI before integration.

The integrator must be trusted application code, not another model role. Architects and reviewers are read-only. Test engineers are restricted to `tests/`. Implementers receive task-specific allowlists. Deletions and renames are disabled in v1.

## Owner policy administration

Owner-only API routes are available under `/v1/owner/provider-spend/` for reviewed rate cards, limits, usage summary, unresolved reservations, rate-card revocation, and evidence-backed release. They use the existing separate owner-admin credential and server-side approver identity. These routes make no provider calls. The owner credential must remain in the API process secret store; do not expose it to workers or model prompts.

## Data-sharing boundary

The private repository has not been sent to any external provider. The adapter has not been called. A future development task must carry a data-sharing policy decision and minimize the source context sent to the selected provider. `store=False` is a request-storage control, not a substitute for account-level data-retention review or a Zero Data Retention arrangement.

## Validation state

The committed branch includes fake-client and fake-gate regression tests. No claim is made that these tests have passed on GitHub Actions or in the full repository. The extended scratch prototype contains additional uncommitted ledger and coordinator work; its isolated test results are not evidence for this branch.

The repository's latest recorded Actions runs failed before runner steps were assigned. This implementation is staged on a standalone branch that has no PR, so its commits do not trigger the repository's current PR workflows. Do not open a PR or claim CI acceptance until executable GitHub Actions capacity is available.
