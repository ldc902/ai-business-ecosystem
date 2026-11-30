# Stage 47.1 — immutable proposal artifact storage

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Status:** implemented and committed; local focused regression set passed; both GitHub file blobs match the tested local tree.

## Scope

This substage adds a durable record for complete model-proposed file changes. It stores inert proposal data and its identity/provenance; it does not apply a proposal to a repository or execute any proposed code.

Files:
- `src/ai_company/proposal_artifacts.py`
- `tests/test_proposal_artifacts.py`

## Stored identity and provenance

Each proposal is bound to:
- portfolio work item and product IDs;
- repository URL, product branch, and full 40-character source commit SHA;
- plan ID, development task ID and role;
- provider, model and adapter version;
- task objective and acceptance-criteria SHA-256 values;
- task fingerprint, including the exact prompt SHA-256;
- prompt byte count, short summary, strict file manifest and complete UTF-8 file contents;
- server-supplied audit actor and optional approval reference;
- idempotency key and canonical artifact SHA-256.

Before storing, the store checks the persisted work-item state, current product branch/source SHA, objective, acceptance criteria and path allowlist. It revalidates the change manifest through the existing DevelopmentTask contract, checks each full content hash, rejects non-UTF-8/NUL text and parent-directory/file-path collisions, and enforces per-file and total content limits.

## Immutability and idempotency

Proposal records and proposal events are append-only through SQLite triggers. State and the initial audit event are committed in one transaction. A duplicate request with the same proposal identity and same canonical artifact hash returns the existing metadata; reusing the idempotency key or task fingerprint for different content is rejected.

Metadata and event-list results do not include full file contents. A separate internal method loads the complete content for a future trusted local validation stage; it is not called by queue/status APIs.

## Local validation

Executed in the local Linux/Python 3.13.5 environment:

- `python -m compileall -q src/ai_company/proposal_artifacts.py tests/test_proposal_artifacts.py`: **exit 0**.
- `python -m pytest -q tests/test_proposal_artifacts.py tests/test_portfolio_registry.py tests/test_development_contracts.py tests/test_development_orchestrator.py tests/test_development_preview_api.py`: **63 passed**.
- Git blob SHA for `proposal_artifacts.py`: `5c1ea646e893d5c3b885366715b398b5fc6786be`.
- Git blob SHA for `test_proposal_artifacts.py`: `b10fbc72c0af9063b3f5c0db40f8bf19a31d2dcf`.

Both committed files were fetched back from the integration branch; their blob SHAs match the local validated files exactly.

## Important limitations and safety boundary

- This is storage only. No API route, worker handler, proposal-to-queue handoff, filesystem materializer, checkout manager, shell command, test runner, Git push, or deployment was added.
- Full proposal text is stored in the existing SQLite database. **This stage does not encrypt the database or proposal contents at rest.** Keep it local/demo-only, protect the database file and host account, and do not put secrets, credentials or personal data into proposals. Encryption/key management and access-control hardening require a separate reviewed stage.
- A database owner with direct file access can bypass ordinary application-level visibility boundaries, and a local operator can remove/replace SQLite files or triggers. This is not cryptographic tamper evidence or a secure sandbox.
- An optional approval reference is metadata only. It is not itself a verified approval token and does not authorize a provider call, file write, public action or deployment.
- The exact source SHA is checked against the portfolio database at storage time. No external Git remote is contacted to independently prove that the commit exists.
- Provider/model values are provenance supplied by the trusted caller; this store does not make provider requests or attest that a provider actually generated the content.

No CI workflow, live provider request, paid service, deployment, public publication, outreach or financial transaction was triggered.

## Next small stages

1. **Stage 47.2 — proposal handoff contract:** integrate the store with the existing proposal-only development orchestrator using a synthetic/no-provider path first. Preserve exact task/source/prompt binding and never add a filesystem write or shell capability.
2. **Stage 47.3 — owner review surface:** expose metadata and diffs only through owner-authenticated read-only review routes; full content remains inaccessible to normal queue/status endpoints.
3. **Stage 48 — OS-enforced isolation:** design and test a pinned, networkless workspace and validator before any proposal can be materialized or executed. Do not enable execution before filesystem, process, network and resource boundaries are proven.
