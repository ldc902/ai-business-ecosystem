# Stage 95 — Ollama Result Bounds and Assigned-Run Failure Closure

**Date:** 4 December 2026  
**Parent source:** `28d6b4e9d2cb7a40329ec365372cb4dc503d8074`  
**Status:** Implemented in a separate review PR; exact-head CI and owner-machine verification are pending.

## Problem

The Ollama adapter normalized the assistant's final `message.content` and rejected it when it exceeded 1,900 characters. The downstream runtime, however, validates result text up to 64,000 UTF-8 bytes and already has an immutable, source-provenance artifact writer for large results. This meant a response could be valid for the existing result/artifact pipeline yet be rejected prematurely by the adapter.

Separately, a local adapter or result-validation exception could terminate the implementer CLI while leaving the source-bound agent run in `running` and its portfolio work item in `queued`. The durable no-provider queue receipt and agent-run lifecycle are distinct; a succeeded queue item does not imply a completed model task.

## Changes

### Bounded Ollama output

- Replaced the 1,900-character check with a 64,000-byte strict UTF-8 ceiling, matching the runtime's existing result byte limit.
- Kept empty-output, control-character, model-identity, tool-call, usage-metadata, loopback-only and non-streaming checks.
- Kept final `message.content` as the only accepted assistant text. The separate thinking field is not used.
- Normalized whitespace before measuring the final result bytes.

### Assigned-agent failure closure

- Added `POST /v1/agent/runs/{run_id}/fail`, authenticated with the existing assigned-agent credential.
- The route verifies that the authenticated agent owns the run, accepts only a `running` or already `failed` run, and closes only a linked portfolio work item in `queued`, `planning` or already `cancelled`.
- The work item is cancelled through `PortfolioRegistry.transition_work_item`; the run is marked `failed` through `AgentRunLedger.transition`. Both transitions append audit events. The endpoint is repeat-safe for the resulting failed/cancelled state.
- The runtime client calls this route after a local Ollama adapter or adapter-result validation error and requires an explicit failed/cancelled receipt before returning its sanitized failure message.
- The route does not create a retry, submit a result, request review, approve work, enable provider dispatch or execute generated code.

The two lifecycle transitions use their existing audited ledger APIs. If the process stops between them, the already-cancelled work item releases planner capacity; a repeated authenticated failure request can finish the run transition.

## Regression coverage

- Accept a result longer than 1,900 characters when it remains within the 64,000-byte limit.
- Reject ASCII and multibyte UTF-8 results above 64,000 bytes.
- Continue rejecting disallowed control characters.
- Verify that only the assigned agent can fail its own run.
- Verify failure closure cancels the linked queued work item and is idempotent.
- Verify an Ollama adapter exception is persisted as a failed run with a cancelled work item and no task-result message.

## Safety and evidence boundaries

This change is a local runtime reliability fix. It does not claim that a Stage 94 source review succeeded, that any owner-machine database was modified by GitHub, or that the ecosystem is production-ready. Local SQLite recovery and full Windows validation remain owner-machine operations.

Paid provider dispatch and generated-code execution remain disabled. A failed run is not a reviewed or accepted result. No merge, production deployment, publication, external buyer contact or payout is part of this change.
