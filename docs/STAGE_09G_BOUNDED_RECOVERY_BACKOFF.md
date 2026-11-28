# Stage 09G — Bounded worker and scheduler recovery backoff

**Status:** merged via PR #79 as commit `12aee6131edb7f824ca217cd71bb75d0d9b4f9d4`. PR checks passed on Python 3.11 (526 tests), Python 3.12 (526 tests), and Cloudflare Pages; post-merge `main` CI run `46107758525` is tracked separately.

## Problem

Stage 09F made worker and scheduler loops recover after transient infrastructure exceptions, but they retried at the same configured interval indefinitely. A persistent database or infrastructure outage could therefore cause unnecessary repeated load and noisy error telemetry.

## Changes

- Add deterministic exponential backoff for exceptions escaping a worker poll or scheduler tick.
- Start at the configured loop interval, double after each consecutive failure, and cap each delay at 60 seconds.
- Reset the relevant failure streak and backoff immediately after the next successful poll/tick.
- Preserve independent backoff state for each worker loop; the health snapshot reports the maximum active worker delay.
- Expose active worker and scheduler backoff durations through authenticated runtime observability and the owner console.
- Keep cumulative error counters and the last exception class after recovery; never persist exception messages or stack traces.

## Formula

For base interval `b`, consecutive infrastructure failure count `n >= 1`, and cap `B = 60` seconds:

`delay(n) = min(B, b × 2^(n − 1))`

The delay is bounded and deterministic. Shutdown remains interruptible because each wait is still raced against the stop event.

## Scope and invariants

- This applies only to exceptions escaping `QueueWorker.run_once()` or the scheduler tick.
- An ordinary failed `WorkItem` remains governed by the queue's existing task-level retry policy.
- Provider-call retry behavior, task attempt limits, task idempotency, lease handling, and billing safeguards are unchanged.
- Cancellation is not counted as a failure and is not swallowed.
- Readiness remains degraded until all active worker and scheduler failures recover.
- Telemetry exposes durations and exception class names only; no task inputs, outputs, private source content, secrets, or exception text.

## Validation

- Unit tests cover exponential progression, the 60-second cap, invalid helper inputs, and reset-on-success.
- Worker and scheduler loop tests assert failure counters, degraded readiness, active delay reporting, and recovery.
- Console asset tests verify the new fields are rendered without weakening browser storage or same-origin restrictions.
- CI must pass on Python 3.11 and 3.12 plus Cloudflare Pages before this stage is marked complete.

## Operational boundary

No cloud resources are provisioned, no provider credentials are configured, and this stage does not start or deploy the worker. The service remains local-first and opt-in.
