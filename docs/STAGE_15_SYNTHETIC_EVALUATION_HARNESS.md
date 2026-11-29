# Stage 15 — Synthetic Evaluation Harness

**Status:** offline evaluator and contracts implemented on draft PR #101; no provider runner, benchmark result, or live evaluation is claimed.

## 1. Purpose and boundary

A multi-provider system needs repeatable evidence about output quality before it can claim that one model, provider, role, or agent arrangement is better than another. Adding agent roles or observing agreement does not provide that evidence.

Stage 15 adds a deterministic evaluator for a versioned set of synthetic tasks. It consumes already-created `GenerationResponse` objects and scores explicit assertions. The evaluator:

- does not construct an SDK client;
- does not send HTTP requests or call a provider;
- does not access spend ledgers, data-sharing grants, credentials, files, or databases;
- does not persist raw prompts or model outputs;
- does not infer semantic truth, factuality, or general intelligence from string checks.

This boundary is deliberate. Any future benchmark runner must reuse the existing `SpendGuardedProvider` and its spend reservation plus exact-payload data-sharing authorization. It must not call the raw adapter directly or create a separate budget/consent path. That runner is not part of this increment.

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

The provider/model/adapter summary reports:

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
python -m pytest tests/test_development_evaluation.py -q
ruff check src/ai_company/development/evaluation.py tests/test_development_evaluation.py
```

The new test module covers assertion scoring, phrase rules, strict JSON handling, hash-only results, independent latency accounting, exact identity grouping, repeated trials, aggregation statistics, and malformed contracts.

**Validation status:** test definitions are committed, but this session has not executed the module. GitHub Actions runner allocation remains blocked by the account's exhausted included compute and $0 hard-stop budget. Do not treat an Actions run that fails before runner allocation as a source-code test result. No live provider call, price-card registration, spend reservation, grant, or paid usage was made by this evaluator increment.

## 7. Next gate

A future, separately reviewed increment may add a bounded benchmark runner. It must:

1. accept only versioned synthetic cases and approved provider/model routes;
2. build the exact request and preview the data-sharing payload before dispatch;
3. use the same `SpendGuardedProvider`, exact-payload grant and shared spend executor used by normal agent calls;
4. enforce trial, concurrency, token and project/task limits;
5. store results without raw prompts or provider outputs;
6. settle usage against the dispatch-time rate-card snapshot;
7. fail closed on missing price, missing usage, model identity mismatch, ambiguous dispatch, or absent authorization;
8. keep all live evaluation disabled until owner-side billing and data-retention controls are independently verified.

This increment stops before provider dispatch. Its deliverable is an auditable scoring contract, not a live model tournament.

### Provider identity is not attestation

The `provider` and `model` strings originate from the supplied `GenerationResponse`, and `adapter_version` is supplied by the harness. This evaluator validates their shape and keeps comparisons separated; it cannot independently prove which infrastructure actually served a response or whether a model alias maps to the billed model. Treat these fields as declared provenance labels, not cryptographic lineage. Independent provider/model attestation remains a separate release gate.
