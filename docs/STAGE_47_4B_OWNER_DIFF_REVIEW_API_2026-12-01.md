# Stage 47.4b — owner-only source-relative diff review API

**Date:** 1 December 2026  
**Branch:** \`feat/ecosystem-bootstrap-integration\`  
**Status:** implemented, locally validated, committed, and verified by GitHub blob read-back.

## Scope

This substage exposes the Stage 47.4a diff engine through an owner-authenticated, read-only endpoint and adds explicit server-side configuration for trusted repository checkouts.

### Owner endpoint

\`GET /v1/owner/proposals/{proposal_id}/diff?max_bytes=…\`

The route:

- uses the existing separate \`require_owner_admin\` authentication dependency;
- accepts only a proposal ID and the bounded \`max_bytes\` query value (1–65,536);
- resolves a checkout only from server configuration, using the exact repository URL stored in the immutable proposal;
- verifies the exact stored source commit and delegates content/path validation to \`ProposalDiffBuilder\`;
- returns the source SHA, artifact SHA, unified diff(s), byte counts, and truncation indicators;
- never returns the configured checkout filesystem path.

Missing or unverifiable trusted checkouts fail closed with HTTP 503. Missing proposals return a sanitized 404, and invalid proposal/diff requests return a sanitized 422. The ordinary application API key is not accepted for this endpoint.

### Trusted checkout configuration

The server accepts a process-level \`PROPOSAL_REPOSITORY_CHECKOUTS_JSON\` object mapping exact HTTPS repository URLs to existing absolute local directory paths. The configuration parser rejects malformed JSON, non-object payloads, more than 25 entries, non-HTTPS URLs, credentials, query strings, fragments, relative paths, and missing directories. Configured directories are resolved before use.

Example shape (illustrative only):

\`\`\`json
{
  "https://github.com/owner/product": "/srv/ai-ecosystem/checkouts/product"
}
\`\`\`

The API does not accept a path from the request, and the application does not clone/fetch a repository automatically. A deployment must provision the checkout and retain the exact commit object before the endpoint can return a diff. With no mapping configured, the route returns 503 while normal application startup remains available.

## Local validation

Executed on the local project workspace:

- Focused regression selection across configuration, diff engine, owner proposal API, artifact store, no-provider handoff, portfolio API, and API security: **86 passed**.
- \`python -m compileall -q\` across all six changed source/test files: **exit 0**.
- The API integration tests verify separate owner authentication, a real local Git source commit, exact source/artifact SHA response binding, bounded output, no checkout-path disclosure, and fail-closed behavior when no checkout mapping is configured.

The Ruff executable is not installed in this validation environment; no Ruff result is claimed. GitHub Actions was not triggered.

## Exact GitHub read-back

The changed files were fetched back from the integration branch. Their blob hashes match the exact locally validated files:

| File | Git blob SHA |
|---|---|
| \`src/ai_company/config.py\` | \`385fb71dbe97cc8bc6285b0378fc0edb19c842d0\` |
| \`src/ai_company/api.py\` | \`d53d0188f934ce23038c2019451c9ec69863008b\` |
| \`src/ai_company/proposal_diff.py\` | \`c5837ea8131029911cfcb07728f022bbae321a9c\` |
| \`tests/test_config_security.py\` | \`8005c0573fb967f5ef11db812ef21424ab9036f3\` |
| \`tests/test_proposal_diff.py\` | \`b00795eb5669865bf29c5cc7b36d3920c8edc8e0\` |
| \`tests/test_proposal_review_api.py\` | \`d702667cf3ac1fb07ec6c4a0958ae6cccb3fb3c2\` |

## Safety and deployment boundaries

This endpoint is a review surface only. It does not approve, apply, materialize, or execute a proposal. It does not run tests against proposed code, create commits, push changes, publish content, call providers, or deploy software. A configured checkout is treated as a read-only Git object source by the diff engine.

The repository remains an integration candidate. The checkout map is not configured for a production deployment, no service is deployed, and this API has not been exercised against a live product repository. Stage 48's OS-enforced networkless sandbox remains mandatory before any proposed code can be executed or validated as code.

## Next

**Stage 48 — isolated proposal validation sandbox.** Add a pinned, networkless, resource-bounded execution environment and fixed validator profile. Preserve the separation between source-relative review and execution; keep the worker disabled until the sandbox and owner-control tests prove their safety boundaries.
