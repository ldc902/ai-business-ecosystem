# Stage 09F — Worker poll failure recovery and degraded readiness

**Status:** merged through PR #78 as commit `a3442c2773a4043ad9b06daa28497538dabb2c74`. PR checks passed on Python 3.11 and 3.12 (514 tests per version) plus Cloudflare Pages; post-merge checks are tracked separately.

## Problem found

The worker health schema already exposed `worker_error_count`, but the supervised worker loop did not increment it. An unexpected exception escaping `QueueWorker.run_once()` could terminate that worker loop, leaving only a failed background task rather than an explicit, recoverable degraded state. The scheduler counted exceptions but did not degrade readiness.

## Changes

- Catch ordinary exceptions around each supervised worker poll; do not swallow `asyncio.CancelledError`.
- Increment `worker_error_count` and retain only the exception class name.
- Mark the service `degraded` while one or more worker loops or the scheduler are failing.
- Keep retrying at the configured poll/scheduler interval instead of a tight failure loop.
- Restore `ready` only after all worker failure markers and the scheduler failure marker have cleared.
- Count scheduler failures and degrade readiness in the same way.
- Keep heartbeat logging alive if reading queue counters fails: emit safe health fields and the queue exception class only, without exception text or queue contents.

## Behavioral contract

- A successfully completed or empty poll clears that worker's current failure marker.
- A healthy worker does not hide a different worker's outstanding failure.
- A successful scheduler tick clears the scheduler failure marker but cannot override a still-failing worker.
- `/ready` remains the deployment readiness signal; while health is degraded, it returns HTTP 503 because the worker service health state is not `ready`.
- Error counters are cumulative for the lifetime of the process. `last_error_type` is retained for diagnosis after recovery.
- Failed task handlers which return an ordinary failed `WorkItem` are not counted as worker-loop failures; these have separate queue statuses/error codes.

## Security

No exception message, stack trace, provider credential, task payload, prompt, or source content is written to telemetry. Only exception class names are retained.

## Validation

Tests cover transient worker-poll failures, scheduler failures, state recovery, aggregate readiness across multiple worker loops, and database-counter failure during heartbeat logging. CI must pass on Python 3.11 and 3.12 plus Cloudflare Pages before this stage is marked complete.