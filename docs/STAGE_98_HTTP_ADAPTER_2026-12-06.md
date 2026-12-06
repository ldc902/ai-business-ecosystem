# Stage 98 — Guarded HTTP adapter checkpoint

**Date:** 6 December 2026  
**Status:** Source adapter and mocked API tests added on the owner-authorized bootstrap PR. The router is deliberately not mounted in `src/ai_company/api.py`. It is not a deployed endpoint and does not make reviewer admission operational.

## Implemented adapter

`src/ai_company/council_review_http.py` exposes a factory that creates a FastAPI router only when trusted service objects and security dependencies are explicitly injected.

| Route | Purpose | Authorization |
|---|---|---|
| `POST /v1/owner/council/review-rounds` | Create a source-bound round for one PR number | Existing owner-admin dependency, ingress/TLS dependency and rate-limit dependency |
| `GET /v1/owner/council/review-rounds/{round_id}` | Inspect envelope, assignments, votes and advisory decision | Owner-admin, ingress/TLS and rate-limit dependencies |
| `GET /v1/owner/council/review-rounds/{round_id}/decision` | Read the ledger's derived advisory status/decision | Owner-admin, ingress/TLS and rate-limit dependencies |
| `GET /v1/owner/council/review-rounds/{round_id}/events` | Read an append-only event index without event payloads | Owner-admin, ingress/TLS and rate-limit dependencies |
| `POST /v1/agent/council/reviews/{round_id}/admission` | Submit one GitHub Actions OIDC bearer token for source-bound reviewer admission | OIDC verifier, immutable workflow pin, ingress/TLS and rate-limit dependencies |

The adapter accepts no agent ID, role, provider, model, credential ID, run ID, repository URL, source SHA, reviewer evidence or GitHub read token from request JSON. Owner round creation accepts only `pull_request_number` and requires exactly one `Idempotency-Key` header; the short-lived GitHub read token comes from an injected trusted server-side supplier. The admission request accepts only a bearer OIDC token in the Authorization header and an empty body.

The durable `CouncilReviewHTTPIdempotencyStore` shares the same SQLite database file as `CouncilReviewLedger`. It stores only a SHA-256 digest of the idempotency key, a canonical request fingerprint, a deterministic UUIDv5 round ID and append-only started/released/completed events. A completed request replays its exact cached response. Reusing a key with different PR content conflicts. An active request cannot start another round, and a process interruption after round persistence can be recovered by reading the deterministic round ID from the council ledger. Both claim and event tables have no-update/no-delete triggers.

All adapter responses carry `Cache-Control: no-store`, `Pragma: no-cache` and `Expires: 0`. The owner create body uses a strict bounded UTF-8 JSON parser: duplicate keys and unknown fields are rejected, request bodies are streamed with a 4 KiB bound, and malformed types fail validation. Reviewer admission has a bounded ASCII bearer-token limit, rejects duplicate Authorization headers and non-empty bodies, and clears the local token reference after the service call. Owner event inspection returns event hashes and metadata only; raw event payload JSON is not exposed by this adapter.

Synchronous network/database services run in the thread pool so the async API event loop is not blocked. Error responses use sanitized messages and do not echo provider/API bodies or token values.

## Deliberate non-integration

The factory is **not imported or included by `api.py`**. Do not mount it until all of the following are true:

1. The bootstrap source PR has completed its required exact-head CI/CodeQL validation and a qualified independent external human security review has approved the exact frozen commit.
2. The three role-specific reusable reviewer workflows (`architect`, `reviewer`, `test_engineer`) are merged and each immutable `job_workflow_sha` is configured in the server-side OIDC verifier. A workflow must not review the bootstrap revision using a caller/workflow pin that does not yet exist.
3. The server's owner-admin authentication, TLS termination/trusted proxy configuration and request rate limiter are active and independently tested.
4. The GitHub read-token supplier is backed by the trusted credential broker, least-privilege scopes and one-use token lifecycle. A caller-supplied token is not accepted.
5. The production API database is the same durable database used by the council ledger, admission ledger and agent registry.
6. Production route-level monitoring, safe audit logging, bounded request concurrency and shutdown behaviour are reviewed.

No vote endpoint is added here. Admission does not prove model execution and the existing receipt-verification persistence hook is not proof of inference. The adapter intentionally exposes no merge, deployment, publication or financial authority. The decision read endpoint reports the ledger's advisory state; it is not a live GitHub freshness check or merge-eligibility result.

## Validation

The accompanying `tests/test_council_review_http.py` uses FastAPI's TestClient and isolated SQLite state to cover owner token sourcing, durable response replay, conflicting key reuse, in-progress requests, interrupted-registration recovery, duplicate idempotency headers, unknown/duplicate JSON field rejection, request size and content-type limits, OIDC bearer admission, malformed/oversized tokens, empty-body enforcement, owner auth dependency and response cache headers, plus redaction of credential identifiers and event payloads. `tests/test_council_review_http_idempotency.py` covers hashed claims, append-only storage, request conflicts, retry lifecycle and canonical replay persistence.

This checkpoint records source implementation only. The router is not live, no OIDC reviewer workflows have called it, no model inference or vote has occurred, and no deployment or provider spend is authorized by it.
