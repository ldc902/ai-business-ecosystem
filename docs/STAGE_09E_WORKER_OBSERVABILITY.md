# Stage 09E — Worker heartbeat and scheduler observability

**Status:** merged through PR #77 as commit `44b2ed071115446cf3179b144966bc65d52f6774`. PR checks passed on Python 3.11 and 3.12 (509 tests per version) plus Cloudflare Pages; post-merge checks are tracked separately.

## Objective

Let the owner distinguish a process that is reachable from a worker that is actually progressing, without exposing prompts, task payloads, research content, or raw exception messages.

## Runtime fields

The authenticated `GET /v1/runtime/status` response now includes `worker_observability`:

- `worker_count`
- `started_at`
- `last_heartbeat_at`
- `last_poll_at`
- `last_task_completed_at`
- `last_scheduler_tick_at`
- `scheduled_occurrences_enqueued`
- `scheduler_error_count`
- `worker_error_count`
- `last_error_type` (exception class name only; never exception text)

When the embedded worker is disabled or has not started, timestamps and `last_error_type` are null and counters are zero.

## Browser console

The `/console` system-status panel displays the last heartbeat, scheduler tick, completed task time, scheduled occurrences enqueued, and worker/scheduler error counters. Timestamps are formatted by the browser using its local timezone.

## Security and interpretation

- The route retains existing application bearer-key authentication in production.
- Telemetry is aggregate only. No task payloads, objective text, customer data, prompt content, research excerpts, model responses, provider keys, database paths, or raw exception messages are returned.
- `last_error_type` identifies a Python exception class, not its message or stack trace.
- A recent heartbeat is a liveness/progress signal, not proof that a business objective was completed correctly.
- `scheduled_occurrences_enqueued` counts occurrences accepted into the queue; it does not prove that the resulting jobs succeeded.
- Queue counters, the worker state, and heartbeat timestamps should be interpreted together. `/ready` remains the deployment-readiness signal.

## Validation

Tests assert that disabled workers report empty telemetry, running workers report known timestamps and counters, and the console contains the telemetry fields. CI must pass on Python 3.11 and 3.12 plus the Cloudflare Pages check before this stage is marked complete.