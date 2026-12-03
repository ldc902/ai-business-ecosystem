# Stage 86 — GitHub Actions completion metadata verification

**Status:** implementation and tests validated by GitHub Actions on Python 3.11 and 3.12  
**API input:** explicit `github_actions_run_id` on the owner completion request  
**Network access:** unauthenticated, read-only public GitHub REST API only  
**Verified profile:** registered repository, exact workflow run/source branch/SHA, successful Python 3.11 and 3.12 jobs  
**Cryptographic CI attestation:** not verified  
**Artifact signature:** not verified  
**External action authority:** none

## Objective

Stage85 records owner-attested completion from allowlisted build/test evidence bytes. Stage86 additionally verifies read-only GitHub Actions metadata for one explicitly supplied workflow-run ID before the owner completion receipt can be committed.

The verifier is bound to the registered public HTTPS GitHub repository, exact run ID, `.github/workflows/ci.yml`, workflow name `CI`, exact source branch and full source commit SHA. It rejects forks, unsupported trigger events, incomplete/failed runs, missing or duplicate Python matrix jobs, jobs attached to a different workflow run, and missing or failed dependency-install/compile/test steps.

## Request and receipt

The owner completion POST requires a positive integer `github_actions_run_id`. The append-only receipt stores the repository and workflow identity, run ID/URL, workflow path/name/event, source branch/SHA, run attempt/timestamps, required job names, canonical job digest and verification digest.

The supplied workflow run ID is included in the completion idempotency hash. An exact replay returns the existing receipt without another GitHub API request; reusing the idempotency key for another workflow run conflicts.

The verifier is called before the SQLite write transaction. The source run, accepted work item, registered repository URL and source identity are rechecked after acquiring `BEGIN IMMEDIATE`, before committing the receipt and `accepted → done` transition atomically.

## Network and trust boundary

The verifier issues only GET requests to `https://api.github.com`, with no bearer token, no inherited proxy environment, no redirects, a fixed API version and a bounded timeout. It does not trigger workflows, download artifacts, inspect logs, access secrets, or mutate GitHub.

This is **GitHub Actions API metadata verification**, not a cryptographically signed attestation. It does not verify OIDC/Sigstore/SLSA provenance or establish that a workflow output corresponds to a particular binary. Completion semantics are `owner_attested_github_actions_metadata_verified`; `automated_ci_attestation_verified=false` and `artifact_signature_verified=false` remain explicit.

Rate limits and temporary GitHub API outages fail closed with HTTP 503. Missing, failing, fork-originated, or wrong-source workflow runs fail closed with HTTP 422. No model-provider usage or spending is added, and release/publication/financial actions remain disabled.

## Validation

Exact source/test commit: `839e34809187a0e89860035cb3c0f978ac5d3403`.

GitHub Actions [run #46935553795](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46935553795) passed the complete CI workflow on the exact commit:

- Python 3.11: **1,153 passed, 1 warning** (25.36 seconds).
- Python 3.12: **1,153 passed, 1 warning** (26.17 seconds).
- Dependency installation and `python -m compileall -q src tests` passed on both versions.
- The remaining pytest warning is the existing Starlette/httpx `TestClient` deprecation notice.

The current PR head is a documentation-only descendant of this validated code/test commit.
