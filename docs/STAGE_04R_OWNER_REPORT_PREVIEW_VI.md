# Stage 04R — Owner-authenticated local research report preview

**Date:** 28 November 2026  
**Status:** merged via PR #43, commit `81afb1aed168d051bc0f28222d91d8514bf20657`. PR CI run [46073397452](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46073397452) and post-merge main CI run [46073479688](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46073479688) passed on Python 3.11 and 3.12. No production deployment or owner secret is configured.

## Purpose

Stage 04Q made the latest human semantic review visible in deterministic reports, but report generation was only available as a Python library call. Stage 04R adds a narrow API boundary so the owner can preview the latest report through the local application without creating a publishing or delivery capability.

## Endpoint

`GET /v1/owner/research/reports/latest`

- Requires the separate `OWNER_ADMIN_API_KEY` through the existing owner-admin authentication dependency. The ordinary `APP_API_KEY` is not accepted.
- Fails closed with HTTP 503 when the owner-admin key is not configured; missing or incorrect credentials receive HTTP 401.
- Inherits the owner-admin transport boundary: HTTPS for non-loopback clients and loopback access for local development.
- Accepts a bounded `title` (1–120 characters) and `limit` (1–100 claims).
- Renders using the application's configured claim ledger and semantic-review ledger, with a UTC generation timestamp.
- Returns report Markdown, title, generation time, claim/reference/review counts, and an explicit local-response-only delivery label.
- Sets `Cache-Control: no-store, private` and `Pragma: no-cache`.

## Read-only and trust boundaries

- The route reads the existing claim and review ledgers; it creates no report record and performs no database writes.
- The renderer remains deterministic. No model-provider call, source fetch, filesystem write, or outbound network request is made by this route.
- Human verdicts remain distinct from automatic evidence status. A `supports_claim` review cannot promote a claim to `source_supported` or `verified`.
- The preview is returned only in the authenticated API response. It is not published, emailed, uploaded, or sent to an external service.
- The owner key remains unset by default; implementation does not imply the endpoint is currently available in a deployed service.

## Validation

Integration tests cover:
- rejection of missing and ordinary application credentials;
- fail-closed behavior when the owner-admin key is unset;
- rendering the latest human review while preserving the claim's automatic `unsubstantiated` status;
- unchanged claim and review records before and after the GET request;
- non-cacheable response headers and bounded query parameters.

## Not enabled

- No public report route, UI hosting, scheduled report job, email, upload, or third-party delivery.
- No autonomous approval, public publishing, spending, payment, or account action.
- No production API deployment, owner-admin secret, live provider credentials, or running worker/scheduler is created by this stage.

## Next commercial gate

Do not extend the infrastructure simply to increase agent count. Return to the settlement-reconciliation product's commercial evidence gate: interview real target sellers, validate the offline analyzer against at least three sanitized real exports, demonstrate measured value, and seek paid-pilot commitments. No market demand or revenue is established by this endpoint or by the existing synthetic example.
