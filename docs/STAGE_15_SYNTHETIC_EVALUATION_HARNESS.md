# Stage 15 — Synthetic Evaluation Harness

**Status:** offline evaluator and preview-first guarded runner implemented on draft PR #101; no live benchmark or comparative result is claimed.

## 1. Purpose and boundary

A multi-provider system needs repeatable evidence about output quality before it can claim that one model, provider, role, or agent arrangement is better than another. Adding agent roles or observing agreement does not provide that evidence.

Stage 15 adds a deterministic evaluator for a versioned set of synthetic tasks. It consumes already-created `GenerationResponse` objects and scores explicit assertions. The evaluator itself:

- does not construct an SDK client;
- does not send HTTP requests or call a provider;
- does not access spend ledgers, data-sharing grants, credentials, files, or databases;
- does not persist raw prompts or model outputs;
- does not infer semantic truth, factuality, or general intelligence from string checks.

The separate `GuardedEvaluationRunner` plans exact prompts and grant hashes without dispatch. Its optional execution method accepts only `SpendGuardedProvider` objects; it has no raw-adapter route and cannot create a separate budget/consent path. Dispatch defaults to disabled and is not enabled or invoked by this session.

Use synthetic fixtures only. Do not put customer data, secrets, internal source code, or other private material into benchmark cases or observations.

## 2. Benchmark case contract

Each immutable `EvaluationCase` is identified by:

- `suite_id` and `suite_version`: the versioned benchmark identity;
- `case_id`: stable identity within the suite;
- `category`: a bounded task category;
- `input_text`: the synthetic instruction/context to be used by a separately authorized runner;
- `must_include`: required case-insensitive substrings;
- `must_not_include`: prohibited case-insensitive substrings;
- `response_format`: plain text or a JSON object;
- `required_json_keys`: required top-level JSON keys;
- `exact_json_values`: required top-level key/value pairs with strict JSON type equality;
- optional `max_latency_ms`: a separate latency target.

A case must have at least one measurable assertion. Required and prohibited strings cannot overlap. JSON assertions are accepted only in JSON-object mode. Input and expected-value sizes are bounded.

The evaluator also fingerprints the canonical case definition and complete suite definition. `EvaluationResult.case_sha256` identifies the exact prompt/rubric for one case; `EvaluationReport.suite_sha256` and each summary's `suite_sha256` identify the complete case set. Cases are sorted by `case_id` before hashing, so tuple order does not change the fingerprint. Reusing a human-readable suite version after changing a prompt, rubric, or latency target therefore produces a different digest.


For a case, let:

- (R) be the set of required substrings;
- (F) be the set of prohibited substrings;
- (J=1) for JSON-object mode, otherwise (J=0);
- (K) be the required JSON keys;
- (V) be exact top-level JSON key/value assertions;
- (A) be the total number of assertions;
- (P) be the number of assertions passed.

The assertion denominator is:

[
A = |R| + |F| + J + |K| + |V|
]

The quality score is an integer number of basis points:

[
S_{bps} =
\left\lfloor
\frac{10{,}000P + \lfloor A/2 \rfloor}{A}
\right\rfloor
]

A score of 10,000 means every declared assertion passed. An observation is quality-accepted only when no declared assertion fails. This does **not** mean that the response is universally correct or useful; it means only that it met this case's explicit checks.

### JSON handling

JSON output must parse as a top-level object. Duplicate object keys, non-standard `NaN`/infinity constants, and non-finite floating-point numbers are rejected. Exact values compare both value and type (for example, boolean `true` is not integer `1`). If JSON cannot be parsed, dependent key/value checks are marked unverifiable rather than silently skipped.

## 3. Observation and identity contract

An `EvaluationObservation` contains:

- exact suite/version and case identity;
- a positive trial number;
- an adapter-version label supplied by the harness;
- a non-negative externally measured latency in milliseconds;
- a validated `GenerationResponse` carrying exact provider/model identity and normalized `TokenUsage`.

A trial is unique for the tuple:

[
(\text{case},\text{provider},\text{model},\text{adapter version},\text{trial})
]

The batch evaluator rejects duplicate trial identities, unknown case IDs, and mixed suite versions. Results are grouped by exact provider, model and adapter-version identifiers; a model alias or changed adapter version must not be silently merged into an existing series.

## 4. Reported metrics

Each hash-only result records:

- passed and total assertions;
- quality score in basis points and quality acceptance;
- output SHA-256 digest;
- latency and whether an optional case-level latency target was met;
- normalized input, output and total token counts;
- stable failure codes.

The evaluator's quality acceptance rate is conditional on a response having completed. It must not be interpreted as availability: failed calls are not part of that quality denominator. The runner therefore produces a separate per-provider execution summary over **all planned dispatches**, including failures, with planned/completed/failed counts, dispatch-success rate, and failure-code counts.

For one provider/model/adapter route, the dispatch-success rate is:

\[
D_{bps} = \left\lfloor \frac{10{,}000C + \lfloor N/2 \rfloor}{N} \right\rfloor
\]

where (C) is completed dispatches and (N) is all planned dispatches for that route. The rate is specific to this benchmark run; it is not a long-term uptime/SLA measure.

The provider/model/adapter quality summary reports:

- number of observations and distinct cases covered;
- accepted observations and mean quality score;
- acceptance rate in basis points;
- number of latency-budgeted observations and number within budget;
- median latency and nearest-rank 95th percentile latency;
- total input and output tokens.

Latency is deliberately not folded into quality acceptance. An evaluator can therefore distinguish a correct-but-slow result from an incorrect-but-fast one. A case without a latency target is excluded from the latency-budget denominator.

For sorted latencies (x_{(1)} \le \dots \le x_{(n)}), the reported nearest-rank p95 is:

[
p95 = x_{(\lceil 0.95n \rceil)}
]

The report includes token volume, not a dollar estimate. Token counts are not cost. A later cost report must use the exact provider/model rate card, billable token dimensions, effective period, and the existing spend-ledger accounting rules. Do not use stale public prices or guess missing rates.

## 5. Privacy and limitations

The result model stores an SHA-256 digest of output text instead of copying that text, and it does not retain the input prompt or the provider request ID. The observation necessarily holds its response in memory while being evaluated; callers remain responsible for safe input selection and disposal.

Substring and exact-JSON assertions are transparent, reproducible checks, not a substitute for semantic review. They cannot reliably determine whether an arbitrary answer is factually supported, whether a citation proves a claim, whether reasoning is sound, or whether a refusal is appropriate. Benchmark authors must write narrow synthetic tasks with explicit expected behavior. Any semantic or evidence-grounding rubric needs a separately reviewed scorer and human audit; model consensus must not become the ground truth.

Do not claim provider superiority from one task, one run, self-reported model confidence, agent count, or council consensus. Preserve the suite version, case coverage, adapter version, trial count, failures, and minority results when comparing providers.

## 6. Local validation

Install the project development dependencies and run:

```bash
python -m pip install -e ".[dev]"
python -m pytest tests/test_development_evaluation.py tests/test_development_evaluation_runner.py -q
ruff check src/ai_company/development/evaluation.py src/ai_company/development/evaluation_runner.py tests/test_development_evaluation.py tests/test_development_evaluation_runner.py
```

The two test modules (31 test functions total) cover assertion scoring, phrase rules, strict JSON handling, hash-only results, independent latency accounting, exact identity grouping, repeated trials, suite fingerprint stability, malformed contracts, exact grant-preview generation, shared orchestrator-gate reuse, default-deny dispatch, spend reservation/settlement, pre-send grant denial, no-retry behavior, dispatch completion rates and hard dispatch caps.

**Validation status:** test definitions are committed, but this session has not executed the module. GitHub Actions runner allocation remains blocked by the account's exhausted included compute and $0 hard-stop budget. Do not treat an Actions run that fails before runner allocation as a source-code test result. No live provider call, price-card registration, spend reservation, grant, or paid usage was made by this evaluator increment.

## 7. Preview-first guarded runner

`GuardedEvaluationRunner` adds the next bounded execution boundary:

- Constructor accepts only a mapping of `SpendGuardedProvider` instances. It rejects raw model adapters and requires one explicit adapter-version label per provider route. `from_development_orchestrator()` borrows the exact guarded adapter instances already used by the development agent roles, deduplicating roles that share one provider and rejecting ambiguous duplicate provider instances.
- `preview()` creates the exact `GenerationRequest`, provider/model identity, case and suite digests, task ID, idempotency key, and exact payload SHA-256/byte count. Preview makes no provider call and consumes no spend or data-sharing authorization.
- An owner can review the exact request and create one matching data-sharing grant for each preview tuple (task ID, provider, model, payload digest, and byte ceiling), along with the required exact rate card and applicable spend limits. The runner never creates grants or spend limits.
- `execute()` defaults to `dispatch_enabled=False`. It requires an explicit opt-in, dispatches sequentially, and invokes only `SpendGuardedProvider.generate()`. The shared wrapper performs privacy screening, atomic spend reservation, exact-payload authorization, dispatch-time pricing snapshot and usage settlement. The runner does not retry failed or ambiguous calls.
- `provider_summaries` report dispatch reliability using planned dispatches as the denominator. Quality acceptance among completed responses is reported separately and never substitutes for availability.
- Every execution is capped at 30 total provider dispatches and five trials per case. Run IDs must be unique for each intended execution; reusing one produces the same deterministic idempotency keys and is expected to be rejected by the spend ledger rather than billed twice.
- Results retain aggregate scores and output hashes only. Provider failures are returned as sanitized error codes, and successful responses are scored in memory.

The runner code has been committed but this session has not enabled dispatch, created grants or rate cards, or made provider requests. Its test module uses synthetic adapters and in-memory fake gates only.

## 8. Remaining activation gates

Before any actual benchmark dispatch, require all of the following:

1. successful local or runner-backed execution of the full relevant test suite, including SQLite migration tests;
2. independent review of provider spend reservations, dispatch snapshots, ambiguous failures and exact-payload authorization;
3. independently verified provider-side account spend limits, current exact model IDs, provider retention terms and data-sharing approval;
4. owner review of every preview prompt, task ID, model route and payload digest;
5. exact effective rate cards and applicable global/provider/model/project/task limits;
6. synthetic non-customer inputs only, bounded output tokens and no automatic retry;
7. a controlled first run with one or very few cases, followed by invoice and ledger reconciliation.

Do not claim model superiority from this runner alone. The rubric remains explicit, synthetic and non-semantic; independent provider/model identity attestation is still absent.

### Provider identity is not attestation

The `provider` and `model` strings originate from the supplied `GenerationResponse`, and `adapter_version` is supplied by the harness. This evaluator validates their shape and keeps comparisons separated; it cannot independently prove which infrastructure actually served a response or whether a model alias maps to the billed model. Treat these fields as declared provenance labels, not cryptographic lineage. Independent provider/model attestation remains a separate release gate.
