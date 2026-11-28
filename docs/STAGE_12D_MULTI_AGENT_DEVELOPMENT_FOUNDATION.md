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
- Regression tests using fake clients and fake reservation gates only.

## OpenAI SDK compatibility

The Responses API support was added to the official Python SDK in version 1.66.0 (11 March 2025). The project dependency floor is raised from 1.50 to 1.66.0. The dependency upper bound remains below 3.0 so a new unreviewed major version is not admitted automatically.

Official references:
- https://github.com/openai/openai-python/releases/tag/v1.66.0
- https://developers.openai.com/api/reference/python/resources/responses
- https://developers.openai.com/api/reference/python

## Paid-use safety

The new `DenyAllProviderSpendGate` is the default. It blocks requests before the OpenAI adapter is called. No rate card, budget, API key, live mode, or paid usage is configured by this stage.

The new `ProviderSpendLedger` is a SQLite reservation ledger prototype. It uses versioned exact-provider/model rate cards, integer USD micro-units, and atomic `BEGIN IMMEDIATE` reservations. Every paid request requires all of the following configured limits: global per-call, global daily, global monthly, provider daily, provider monthly, and task lifetime. Missing limits deny the call. The rate-card and limit administration facade must remain inside a trusted owner-authenticated control plane; that authenticated interface is not yet implemented. The current ledger must not be treated as a provider-side billing cap. Its prompt-token ceiling is a conservative byte-based estimate with fixed framing headroom, not an independently verified tokenizer result. Configure independent provider account spending limits as well. The ledger requires further review and complete-repository tests before it may authorize any live request. Future requirements include:
- immutable and versioned exact-model USD rate cards;
- per-call, per-task, per-provider, daily, and monthly caps;
- conservative input/output token ceilings;
- atomic idempotent reservations before API calls;
- reconciliation against actual provider usage;
- unresolved reservations held after ambiguous failures;
- privileged administration separated from agent/worker capabilities.

No model may receive the spending-admin capability or create its own approval.

## Development execution boundary

The included task planner and patch manifest validate task DAGs and writable paths. They do not yet apply patches, create branches, execute shell commands, run tests, or merge code.

Before executing model-generated source:
1. Add a verifier for the actual complete changed-file set, content digests, base blob SHAs, file modes, and symlinks.
2. Run tests in an isolated executor with no provider keys, no GitHub write token, no network egress, bounded CPU/memory/processes, and disposable filesystem state.
3. Keep repository-control files, CI workflows, dependencies, lockfiles, container definitions, and secrets outside model-agent write scopes.
4. Require independent review and successful executable CI before integration.

The integrator must be trusted application code, not another model role. Architects and reviewers are read-only. Test engineers are restricted to `tests/`. Implementers receive task-specific allowlists. Deletions and renames are disabled in v1.

## Data-sharing boundary

The private repository has not been sent to any external provider. The adapter has not been called. A future development task must carry a data-sharing policy decision and minimize the source context sent to the selected provider. `store=False` is a request-storage control, not a substitute for account-level data-retention review or a Zero Data Retention arrangement.

## Validation state

The committed branch includes fake-client and fake-gate regression tests. No claim is made that these tests have passed on GitHub Actions or in the full repository. The extended scratch prototype contains additional uncommitted ledger and coordinator work; its isolated test results are not evidence for this branch.

The repository's latest recorded Actions runs failed before runner steps were assigned. This implementation is staged on a standalone branch that has no PR, so its commits do not trigger the repository's current PR workflows. Do not open a PR or claim CI acceptance until executable GitHub Actions capacity is available.
