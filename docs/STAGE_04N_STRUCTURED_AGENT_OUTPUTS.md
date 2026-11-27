# Stage 04N — Structured agent outputs and council evaluation

**Status:** merged via PR #36 as commit `c99f8fa4b12a801006ee0c23811570466789904`. PR CI run `46061637352` and post-merge CI run `46061771960` passed on Python 3.11 and 3.12. This stage adds local schema enforcement and deterministic structural checks only. It does not enable live provider calls.

## Purpose

Free-form agent paragraphs are hard for downstream software to validate. Stage 04N requires each council role to return one JSON object matching a strict role-specific Pydantic schema. The schema boundary is a reliability control, not a mechanism for proving a market claim.

## Role contracts

| Role | Required structured content |
|---|---|
| Primary and secondary research | Assessment, customer-segment/pain/alternative/buying-trigger/willingness-to-pay hypotheses, contrary explanations, validation tests, assumptions, evidence gaps and claims to verify |
| Strategy | Target customer, customer job, offer, value proposition, pricing hypothesis, acquisition channel, validation experiment, success metrics, kill criteria, assumptions and evidence gaps |
| Critic | Agreements, disagreements, challenged assumptions, failure modes, risk controls, falsifiable tests, kill criteria and evidence gaps |
| Executive | Bounded decision (stop, validate, pilot, proceed), rationale, agreements, disagreements, assumptions, evidence gaps, next actions, success metrics and kill criteria |

The generated JSON Schema is included in each role's system prompt. The gateway does not rely on a provider-specific JSON response mode: OpenAI-compatible endpoints differ in their support and semantics, and live endpoint support has not been verified. It makes the existing single provider request and validates returned text locally.

## Deterministic parsing and failure policy

- Exactly one top-level JSON object is required. Markdown fences, prose wrappers, duplicate JSON keys, non-finite numbers, malformed JSON, unknown properties, missing fields, invalid enum values and wrong data types are rejected.
- The response is capped at 32 KiB. Text fields and arrays have explicit character and item bounds.
- Extra schema properties are forbidden. The parser emits safe error codes only; raw provider content and Pydantic validation details are not copied into audit records or exceptions.
- The Stage 04L/04M privacy checks run before schema parsing and before any cross-provider handoff. Sensitive output remains blocked before its contents reach another role.
- Invalid required-role output fails the review; it is not silently converted to prose, guessed, or retried. SDK automatic retries remain disabled. An invalid optional secondary output is dropped and its status is recorded; the other required roles may continue.
- The output is normalized into a structured object and included alongside the original provider text in the task result.

## Structural evaluation

The evaluator reports six binary checks: required role presence, required schemas valid, evidence gaps reported, critic challenge recorded, bounded executive decision recorded, and disagreement fields present. The percentage is named `structural_readiness_score`; it is not an accuracy or confidence score. A `structurally_complete` status means only that required structures and fields were present.

The evaluator does not verify claims, assess reasoning quality, test model independence, measure customer demand, or validate unit economics. Non-empty fields can still contain weak or incorrect statements. Agreement remains non-evidence.

## Evidence and action boundaries

No evidence-ledger records or evidence IDs are passed into the agents in this stage. Research fields are hypotheses and each role must surface missing proof. All model-generated content is marked unverified in result metadata. Claims must not be upgraded to ledger-supported or source-supported status through this JSON schema.

The executive decision enum is a recommendation label, not permission to act. The evaluation output always declares `external_actions_authorized=false`. There is no new API route, provider configuration, external write capability, billing, spending, account creation, publication, outreach, payment or transfer.

## Validation

The test suite covers role-schema parsing, malformed JSON, Markdown fences, duplicate keys, top-level type, extra fields, invalid decisions, missing required array items, output-size bounds, safe error messages and structural-evaluation outcomes. Council integration tests cover malformed required and optional outputs, privacy checks before parsing, and demo-mode JSON fixtures. CI compiles source and tests and runs the full suite on Python 3.11 and 3.12. Demo mode remains a hard no-network switch.

## Remaining limitations

- Provider-specific structured response modes and real API outputs have not been tested because no provider keys or live credentials are configured.
- JSON validity does not establish truth, originality, independence, recency or business viability.
- The existing public-source evidence catalog, claim ledger and report renderer are not yet connected as evidence context to the model council.
- The worker/scheduler is not deployed or running. No revenue, customer interviews, real export validations or paid-pilot commitments are claimed.
