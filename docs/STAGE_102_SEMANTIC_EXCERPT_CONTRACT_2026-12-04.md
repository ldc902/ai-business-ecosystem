# Stage 102 — Align Semantic Assessment Excerpt Rules

Date: 2026-12-04

## Problem

The semantic assessor prompt defines `evidence_excerpt` as an exact verbatim excerpt **or an empty string**. It also defines four statuses:

- `candidate_evidence`: the artifact contains concrete, directly relevant candidate evidence
- `claim_only`: the artifact contains a relevant assertion without inspectable support
- `not_addressed`: the artifact does not address the criterion
- `external_verification_required`: the criterion requires execution or external observation

The output validator previously required a non-empty excerpt for every status except `not_addressed`. That contradicted the prompt and could reject valid `claim_only` or `external_verification_required` responses with an empty excerpt.

## Changes

- Keep `not_addressed` restricted to an empty excerpt.
- Require a non-empty verbatim excerpt for `candidate_evidence`.
- Permit an empty excerpt for `claim_only` and `external_verification_required`, matching the documented response shape.
- Whenever any status includes a non-empty excerpt, continue requiring that exact excerpt to occur in the verified artifact.
- Add regression tests for both optional-empty statuses and for rejecting a fabricated non-empty `claim_only` excerpt.

## Safety and semantics

This is a response-contract correction only. Semantic assessments remain advisory; they do not approve runs, alter lifecycle state, authenticate claims, or replace owner acceptance and external verification. An empty excerpt does not become evidence. A `candidate_evidence` result still requires an exact, inspectable quotation.

## Validation

Run focused semantic-assessor tests and then the full pinned repository validation against the exact Stage 102 commit. Do not perform Ollama inference or create a durable task as part of this patch.


## Windows test-runner compatibility

The full repository test suite also exercises the CSV Schema Guard Bash wrapper. On some Windows installations, `shutil.which("bash")` resolves to the Microsoft Store/WSL app-execution alias even though no runnable Bash runtime is installed. The test now probes `bash -c "exit 0"` with a bounded timeout and skips the shell-only cases when the discovered executable cannot run commands. Windows CI still executes these tests on its real Bash runtime; this change does not weaken the product's PowerShell runner tests.
