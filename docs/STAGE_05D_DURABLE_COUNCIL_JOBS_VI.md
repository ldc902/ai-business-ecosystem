# Stage 05D — Durable multi-provider council jobs

**Status:** implementation on branch `stage-05d-durable-council-jobs`; CI is the merge gate. The worker is not deployed or running. `DEMO_MODE=true` remains the default.

## Purpose

Connect the existing five-role model council to the existing durable SQLite work queue. A client can now submit a bounded analysis job, receive a job ID, and poll its status while a separately launched worker performs the deliberation.

This is a supervised task queue, not spontaneous communication between consumer ChatGPT sessions. The orchestrator calls configured OpenAI-compatible provider APIs. It does not read private chat histories or create AI accounts.

## API

- `POST /v1/council/jobs` accepts the same strict request schema as `POST /v1/strategy/review`.
- Clients must provide an `Idempotency-Key` header (1–128 safe ASCII characters).
- `GET /v1/council/jobs/{job_id}` returns status, attempts, safe error code, and the completed result. It never returns the stored input payload.
- Both routes use the ordinary API bearer-key dependency.

The queue request is screened before persistence. It accepts only objective, constraints, data scope, strict boolean provider-sharing consent, and up to ten canonical evidence-claim UUIDs. Live jobs require `data_scope=public_business_information` and `provider_sharing_consent=true`. The worker repeats validation before calling the orchestrator. The queue atomically caps outstanding (pending or running) council reviews at ten; an existing idempotent replay remains valid when the queue is full.

## Execution and cost controls

The worker allowlist includes `business_opportunity_review`. It invokes the same five-role protocol used by the synchronous route: independent research, optional second-provider research, strategy, red-team critique, and executive synthesis.

- Every queued council job has `max_attempts=1`. A failed or lease-expired job is not automatically retried; an operator must inspect and deliberately resubmit it with a new idempotency key.
- The orchestrator's existing maximum of five provider calls and per-call output-token limits remain in force.
- Provider SDK retries remain disabled.
- Demo mode remains a hard no-network/no-billing switch, even when keys happen to be configured.
- A configured live review can create provider charges. The app's token ceilings do not replace provider-account spend limits. Configure limits with each provider independently before live operation.
- The worker registers no account-creation, publishing, purchasing, payment, banking, or other external-write handler.

## Local demonstration

With the repository installed and `DEMO_MODE=true`, use:

```bash
python examples/run_queued_council_review.py
```

The example enqueues one synthetic public-business-information review and polls the local worker once. It does not require provider credentials and must return only demo-mode results.

For a persistent local worker, run:

```bash
ai-ecosystem-worker
```

The process is local and foreground-only. It does not start itself, survive a host shutdown, or become a hosted service. Do not set `DEMO_MODE=false` until provider credentials/model IDs, provider-side spending limits, API authentication, data handling and owner controls have been reviewed.

## Acceptance and limitations

Tests must prove:
- sensitive content is blocked before queue persistence;
- live reviews require public-data attestation and explicit sharing consent;
- duplicate idempotency keys do not create duplicate jobs;
- a key reused with a different payload is rejected;
- the worker completes a demo-mode council job without network calls;
- status responses omit the stored input.

This stage makes council deliberation queueable. It does not make the business autonomous, connect consumer ChatGPT accounts, create revenue, perform customer outreach, publish content, deploy services, or transfer money. A live worker still needs an explicitly configured and supervised runtime.
