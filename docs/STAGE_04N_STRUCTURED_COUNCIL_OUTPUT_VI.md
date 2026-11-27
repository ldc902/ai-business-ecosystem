# Stage 04N — Structured council outputs and deterministic validation

**Date:** 28 November 2026  
**Status:** structured contracts, demo fixtures and orchestration validation implemented on branch `stage-04n-structured-council-output`; PR CI is the acceptance gate. Live model API calls remain disabled by the existing demo/provider configuration.

## Purpose

Stage 04K made the five-role, multi-provider council operational at the orchestration-code level. Each role still returned free-form prose, however. Stage 04N introduces a versioned JSON contract for every role and validates the output locally before it is stored as a completed task or passed to a later role.

This does not make a model factually accurate. It makes the output shape predictable and machine-readable.

## Role contracts

All outputs use schema version `1.0`, one JSON object, no Markdown fences, no commentary outside the JSON object, exact required keys, and no additional keys.

| Role | Required content |
|---|---|
| Primary research | Pain hypotheses, alternatives, buying-trigger hypotheses, pricing hypotheses, risks, evidence gaps and falsification tests |
| Secondary research | Counter-hypotheses, missing segments, distribution risks, failure modes, evidence gaps and falsification tests |
| Strategy | Customer hypothesis, job-to-be-done, value proposition, initial offer, pricing hypothesis, acquisition channel, validation experiment, estimated VND test budget, success metrics and kill criteria |
| Red-team critic | Agreements, disagreements, unsupported assumptions, risks, falsifiable tests and kill criteria |
| Executive | Decision (`validate`, `revise`, or `stop`), rationale, agreements, disagreements, assumptions, evidence gaps, next actions, success metrics, kill criteria and estimated VND test budget |

Required arrays must contain 1–8 non-empty strings. Individual strings are limited to 700 characters. A whole provider output is limited to 16,000 characters. Duplicate JSON keys, duplicate normalized array entries, control characters, non-finite numbers, wrong types, missing fields and extra fields are rejected.

Both strategy and executive may return `estimated_test_budget_vnd`, a strict integer from 0 to 10,000,000. This is an estimate for planning only. It does not approve spending, reserve money, modify the VND budget ledger, or grant an action permission.

## Orchestration behavior

- The exact role-specific contract is appended to each role's system prompt; the provider adapter remains OpenAI-compatible and does not assume a proprietary JSON-mode parameter.
- Provider responses are screened by the existing Stage 04L/04M data policy first, then parsed and validated by `validate_agent_output()`.
- A required-role output that is malformed or incomplete fails the review with a safe `StructuredOutputError` class/code. The critic and executive are not called after a required research/strategy failure.
- A malformed optional secondary-research output is marked `invalid_structured_output`, audited by role and schema error code only, and omitted from the critic/executive context. The main review can continue without pretending that a second opinion exists.
- Validated role results carry both the original JSON text and a parsed `structured_output` object, plus a deterministic `quality_assessment`.
- The executive response exposes `decision_code`, `decision_rationale`, and `structured_decision` as separate machine-readable fields, while the legacy `decision` text field remains for compatibility.

## Quality assessment boundary

The deterministic quality assessment reports only structural completeness:
- schema version and validation status;
- required/validated field counts;
- required arrays non-empty;
- no additional fields.

It explicitly sets `factual_accuracy_assessed=false` and `market_demand_verified=false`. It produces no numerical confidence or truth score. Valid JSON does not mean the reasoning is correct, sourced, commercially viable, or supported by observed customers. Agreement between roles is not evidence.

## Demo behavior and provider costs

The demo gateway now emits valid example JSON for all five roles, so the exact same parser and validator are exercised without network calls. These results are simulated and are not actual AI research.

The default remains `DEMO_MODE=true`; no provider keys, live API calls, subscriptions, usage charges, or provider-side budgets are configured by this stage. Live mode still requires the existing Stage 04L public-data attestation and explicit provider-sharing consent, plus operator-managed credentials and provider-side spending limits.

## Validation

Regression tests cover every role's valid structure, schema instructions, invalid JSON, Markdown-wrapped output, duplicate JSON keys, non-object payloads, missing/extra fields, empty/duplicate arrays, string/array limits, control characters, strict integer budget estimates, decision enum limits, non-finite values, output size bounds, demo gateway parsing, required-role failure, and optional-secondary malformed-output isolation.

## Not enabled

- No factual accuracy evaluator or source-grounded semantic verifier is implemented.
- No autonomous claims are added to the Stage 04I evidence ledger.
- No report is published or sent externally.
- No agent may approve spending, create owner grants, alter budget ceilings, or enable its own provider/tool credentials.
- The worker/scheduler is still not deployed or running continuously.
