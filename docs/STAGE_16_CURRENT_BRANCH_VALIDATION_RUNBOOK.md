# Stage 16 — current-branch offline validation runbook

**Status date:** 2026-11-29  
**Branch:** feat/multi-agent-openai-foundation  
**Purpose:** provide an attributable, no-provider-spend validation path for the provider federation, spend/data-sharing guards, development agents, and synthetic evaluation changes on this branch.

This runbook supplements, rather than replaces, the narrower [Stage 12G local validation runbook](STAGE_12G_LOCAL_VALIDATION_RUNBOOK.md). It does not claim that any command has been executed.

## 1. Safety and preflight

- Use a clean checkout of the feature branch. Record the exact commit SHA before testing.
- Use Python 3.11 or 3.12, consistent with the CI matrix.
- Prepare an isolated virtual environment and install the repository's development dependencies using the instructions in Stage 12G.
- Do not provide real provider API keys or customer data. Keep the application default in DEMO_MODE.
- Tests that exercise the live-call code path must inject fake SDK clients and fake spend/consent gates. They must not make network requests.
- Never create real rate cards, live data-sharing grants, budgets, provider-side limits, or paid credits as part of offline validation.
- Do not bypass the explicit live-mode lock to make tests pass.

## 2. Compile the current source and tests

From the repository root:

\`\`\`bash
python -m compileall -q src tests
\`\`\`

Record the command and exit code. A successful compile checks syntax only; it does not prove runtime behavior.

## 3. Validate provider adapters and the business-council gateway

\`\`\`bash
pytest -q \
  tests/test_openai_compatible_chat_provider.py \
  tests/test_openai_responses_provider.py \
  tests/test_llm_usage_normalizers.py \
  tests/test_llm_gateway_lifecycle.py \
  tests/test_llm_gateway_spend_guard.py
\`\`\`

This group covers:
- exact official endpoint allowlists and rejection of custom hosts, insecure transport, unexpected paths, ports, URL credentials, query strings, and fragments;
- provider-specific token-limit parameters and normalized usage, including recursive rejection of positive unknown token counters inside nested list/object payloads;
- exact returned-model identity for both Chat Completions and Responses; missing or aliased response model identifiers are rejected rather than replaced with the requested model;
- OpenAI Responses usage rejects positive image/audio or other unpriced token dimensions, positive hosted-tool usage, malformed detail containers, and explicit null counters; absent optional counters retain only the documented zero default;
- Responses usage is normalized from either SDK objects or mapping-shaped objects, with cache-write TTL fields checked against the aggregate write count;
- returned model identity, empty/non-text responses, error sanitization, client cleanup, and no automatic retries;
- gateway demo behavior, required task identity, spend reservation, exact review-sharing authorization, settlement, and fail-closed defaults.

## 4. Validate shared spend and data-sharing controls

\`\`\`bash
pytest -q \
  tests/test_provider_spend_guard.py \
  tests/test_provider_spend_ledger.py \
  tests/test_provider_spend_admin_api.py \
  tests/test_provider_data_sharing.py \
  tests/test_provider_data_sharing_admin_api.py \
  tests/test_review_sharing.py \
  tests/test_deepseek_pricing.py
\`\`\`

This group covers:
- reserve-before-dispatch and safe release only when the adapter is definitely not called;
- unresolved reservations after ambiguous post-send failures, including a real SQLite-backed guarded-provider timeout test that proves the outstanding hold and consumed exact-prompt grant remain recorded and the same idempotency key cannot dispatch again;
- exact payload/provider/model/task/role matching, grant expiry, one-use behavior, and payload-size limits;
- atomic contention tests for global daily, per-task, and per-project budgets, plus provider/model/task/project/global budget-scope requirements;
- expired/revoked rate-card denial, dispatch-time price snapshots, DeepSeek peak/off-peak pricing, cache-write pricing, usage overage handling, and settlement from the stored snapshot.

## 5. Validate the development-agent and synthetic-evaluation path

\`\`\`bash
pytest -q \
  tests/test_development_contracts.py \
  tests/test_development_orchestrator.py \
  tests/test_development_factory.py \
  tests/test_development_preview_api.py \
  tests/test_development_evaluation.py \
  tests/test_development_evaluation_runner.py \
  tests/test_config_security.py \
  tests/test_live_mode_readiness.py
\`\`\`

This group covers:
- bounded development roles, validated task contracts, DAG orchestration, and patch-proposal-only behavior;
- explicit provider routing and shared guarded wrapper instances;
- preview without provider I/O or grant consumption;
- deterministic synthetic assertions, strict JSON parsing, content fingerprints, and separate quality/dispatch-reliability metrics;
- opt-in dispatch, sequential execution, no retries, dispatch limits, and spend/consent denial paths;
- the live-mode lock and configuration fail-closed behavior.

## 6. Run the entire repository suite

Only after the focused groups have been reviewed:

\`\`\`bash
pytest -q
\`\`\`

Do not infer that the full suite passed from focused groups. Do not ignore skipped or xfailed tests without recording why.

## 7. Capture the result

Record one row for every command group; do not prefill results.

| Field | Result |
|---|---|
| Branch | |
| Commit SHA | |
| Python version | |
| Dependency installation command and result | |
| Compile command and exit code | |
| Provider/gateway group command and exit code | |
| Spend/data-sharing group command and exit code | |
| Development/evaluation group command and exit code | |
| Full-suite command and exit code | |
| Passed / failed / skipped counts | |
| Failure traceback or log reference | |
| Operator and timestamp | |

A valid verification record must identify the tested commit. A run on an earlier commit does not verify a later head.

## 8. CI and release interpretation

- GitHub Actions jobs that fail before runner allocation have not executed pytest. They are neither test passes nor source-code test failures.
- Documentation-only commits may not trigger CI because the workflow uses path filters. Check the latest source/test commit's run, not merely the current documentation head.
- A successful compile is not a substitute for pytest.
- A focused pytest pass is not a substitute for the full suite.
- Even a full offline test pass does not authorize live provider calls, customer-data transfers, paid usage, marketplace publication, or production deployment.
- The business-council live-mode readiness check remains locked pending end-to-end verification and owner-side provider billing/data-sharing attestations.

## 9. Current known constraint

The repository's previously inspected GitHub Actions runs terminated before Python 3.11 or Python 3.12 executed test steps. This runbook is therefore an available offline procedure, not evidence that the tests have been run. If the local operator cannot run it, preserve the exact blocker and do not change billing settings or add paid compute automatically.


## Provider task-cancellation boundary regression

The focused guard suite now includes a real-SQLite cancellation test. It blocks a fake provider after entry, cancels the awaiting task, and verifies that:
- the spend reservation remains unresolved with its conservative hold;
- the exact-payload data-sharing grant use remains consumed;
- both facts survive reopening the SQLite ledgers as a new API/worker process; and
- replaying the same idempotency key is rejected before a second provider invocation.

Run it without provider credentials or network access:

```bash
pytest -q tests/test_provider_spend_guard.py -k cancellation
```

A cancellation after entering the provider adapter is ambiguous, not proof of a no-send outcome. The test must not release the reservation or return the grant use. A human reconciliation process may release a hold only with durable evidence that the provider did not process the request. This regression is a test definition until executed by an available runner; it does not establish a pass.


## Known recovery boundary: response received, settlement not committed

The current guard calls the provider, receives `GenerationResponse.usage`, and then writes the settlement. The reservation and settlement transaction are atomic, but there is no separate durable usage-receipt journal between the provider response and that transaction.

Therefore, if the process terminates in that narrow interval—or the settlement write fails before commit—the conservative reservation remains outstanding, but the response usage may be lost with the process. The system does not retry the provider call, infer usage, or release the hold. Recovery requires checking the provider's authoritative usage/billing records and reconciling the outstanding reservation using verified evidence; do not release it merely because the caller saw an error.

A separate durable, idempotent usage-receipt journal plus a controlled replay/reconciliation operation is a follow-on reliability change. It must preserve the current invariants: one provider dispatch per idempotency key, no release after ambiguous dispatch, exact provider/model identity, the frozen dispatch-time price snapshot, and atomic final settlement. This is a known limitation, not a completed capability.


## Durable provider usage receipts and controlled crash recovery

Each successful provider response's normalized `TokenUsage` is persisted to `provider_spend_usage_receipts` in a dedicated SQLite transaction before the reservation is settled. The receipt stores no prompt or response text. It binds:
- reservation ID, provider, model, and idempotency key;
- canonical normalized token usage; and
- the exact rate-card ID plus the reservation's immutable pricing fields, including the DeepSeek dispatch-time tier and timestamp.

The receipt SHA-256 covers those identity, usage, and pricing values. An identical receipt is idempotent; a different receipt for the same reservation is rejected. The settlement transaction re-reads and validates that receipt against the reservation before applying cost, usage JSON, final state, and settlement event atomically.

Only the trusted owner-side `ProviderSpendAdmin` exposes receipt inspection and `reconcile_usage_receipt(reservation_id, reconciled_by=...)`. This operation settles the already-recorded receipt; it has no provider adapter, does not reserve again, and does not contact or consume another data-sharing grant. Pending receipts can be inspected with `list_pending_usage_receipts()`. The worker-facing `ProviderSpendExecutor` does not expose these admin methods.

Offline regression commands:

```bash
pytest -q tests/test_provider_spend_ledger.py -k usage_receipt
pytest -q tests/test_provider_spend_ledger.py -k reconciliation
pytest -q tests/test_provider_spend_guard.py -k receipt_recovers
pytest -q tests/test_provider_spend_guard.py -k cancellation
```

The regressions cover durable receipt persistence before settlement, restart/reconciliation, identical and conflicting receipts, forged reservation identity, altered pricing snapshot, absent receipt, settlement commit with lost acknowledgement, owner-only recovery capability, and the existing cancellation/no-replay boundary. The DeepSeek regression also checks that the receipt carries the exact frozen off-peak snapshot.

**Recovery boundary:** a process can still terminate after the HTTP response is received but before the receipt transaction commits. In that case no durable usage receipt exists; the reservation remains held and requires authoritative provider-side usage evidence. Never infer usage, retry the provider, or release the hold because the local process disappeared. This receipt journal closes the larger interval *after its commit and before settlement commit*, not the irreducible pre-receipt interval.
