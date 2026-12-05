# Stage 95 — Ollama Result Bounds and Assigned-Run Failure Closure

**Date:** 5 December 2026  
**Base:** `9d4b5cad05da4cb4b9450bfa0502d2020fd7a2b6`  
**Recovery source:** Incremental change from PR #187, head `d04c23cdca90e7cd95ded7a5b0c971c99cb5d939`  
**Status:** Merged into `main` through PR #201 at `ebbcdab776c0070305493575d02a25117e15a81b`. Exact-head CI [47509725987](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47509725987) passed all six Ubuntu/macOS/Windows × Python 3.11/3.12 jobs (1,523 passed, 1 skipped per job); CodeQL [47509721834](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47509721834) passed all three analyzers. Owner-machine revalidation of the current-main revision remains separate and unverified.

## Problem

The Ollama adapter normalized the assistant's final `message.content` and rejected it when it exceeded 1,900 characters. The downstream runtime already accepts task-result text up to 64,000 UTF-8 bytes and has an immutable, source-provenance artifact writer for larger results. The adapter therefore rejected outputs that the existing result/artifact pipeline could safely handle.

Separately, a local inference or adapter-result validation exception could stop the implementer client while leaving its source-bound agent run in `running` and its linked portfolio work item in `queued`. A durable queue receipt is not evidence that the assigned model task completed.

## Changes

### Bounded Ollama output

- Replaced the 1,900-character cutoff with a strict 64,000-byte UTF-8 ceiling, matching the downstream runtime's result byte boundary.
- Kept empty-output, control-character, model-identity, tool-call, usage-metadata, loopback-only and non-streaming checks.
- Kept final `message.content` as the only accepted assistant text; the separate thinking field is never used.
- Flattened whitespace before validating the UTF-8 byte count.

### Assigned-agent failure closure

- Added authenticated `POST /v1/agent/runs/{run_id}/fail`.
- The endpoint verifies the assigned agent owns the run, accepts only a `running` or already `failed` run, and closes only an associated work item in `queued`, `planning` or already `cancelled`.
- Work-item cancellation and run failure are committed in one SQLite transaction. Both append-only audit events commit together; an error in either transition rolls both state changes back. The endpoint is repeat-safe after reaching the failed/cancelled terminal state.
- The runtime client invokes the endpoint after local Ollama inference or adapter-result validation fails and requires an explicit failed/cancelled receipt before returning its sanitized failure.
- The route does not retry the task, submit a result, request review, approve work, enable provider dispatch, or execute generated code.

The run and work-item rows and their audit events are changed under one `BEGIN IMMEDIATE` transaction on the shared SQLite database. A simulated failure in the run audit write proves the work-item cancellation also rolls back. This closes the partial-transition crash window for this operation.

## Regression coverage

- Accept output longer than 1,900 characters while below 64,000 UTF-8 bytes.
- Reject ASCII and multibyte UTF-8 output above the byte limit.
- Continue rejecting disallowed control characters.
- Verify only the assigned agent can fail its run.
- Verify failure closure cancels the linked work item, remains idempotent, and does not permit provider dispatch or code execution.
- Inject an audit-write error and verify both ledger states roll back together.
- Verify a local Ollama adapter exception leaves a failed run and cancelled work item and produces no task-result message.

## Safety and evidence boundaries

This is a local-runtime reliability change. It does not prove that an owner-machine Stage 94 source review succeeded, modify an owner-machine database, or establish production readiness. Local SQLite recovery and a real local Ollama inference remain separate owner-machine validation steps.

Paid provider dispatch and generated-code execution remain governed by their existing gates. A failed run is not a reviewed or accepted result. No deployment, external publication, buyer contact, purchase, payout or revenue is part of this stage.
