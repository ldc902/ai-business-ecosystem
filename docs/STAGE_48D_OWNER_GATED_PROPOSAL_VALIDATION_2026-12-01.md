# Stage 48D — owner-gated proposal validation orchestration

**Date:** 1 December 2026  
**Branch:** \`feat/ecosystem-bootstrap-integration\`  
**Implementation commit:** \`f897043f2f7eea831d300395ebf273d2c37bc106\`  
**Status:** validation service and owner-only API route integrated; default execution remains disabled. Local focused regressions pass. Real OCI security acceptance and durable validation-run journaling remain pending.

## Scope delivered

Stage 48D connects the Stage 48C trusted disposable snapshot materializer to the Stage 48B fixed OCI validator through a narrow orchestration service.

- New \`src/ai_company/proposal_validation.py\` composes the snapshot materializer and fixed \`ProposalSandboxRunner\`.
- The service refuses an empty proposal ID and checks both explicit sandbox flags **before creating a snapshot**. The runner repeats its own checks.
- It passes only the immutable snapshot workspace, source commit SHA, and manifest SHA-256 to \`run_profile\`; it accepts no command, argument, path, image, or runtime setting from a proposal or API request.
- It verifies that the validator returns the expected result type and the same source and manifest fingerprints.
- It cleans the disposable snapshot after each attempted validator run, including a runner exception. A cleanup failure is a hard failure and is surfaced separately.
- No source checkout write, patch-apply, copy-back, provider call, worker dispatch, deployment, or publishing capability was added.

## Owner-only API and configuration

Added \`POST /v1/owner/proposals/{proposal_id}/validate\` in \`src/ai_company/api.py\`, protected by \`require_owner_admin\`.

The route accepts only the proposal ID. Repository URL-to-checkout mapping, private snapshot root, runtime executable, and immutable image reference are read from server process configuration. The response includes proposal/artifact/source/manifest identities, bounded snapshot counts, validator identity, per-step timing/status/output, an output SHA-256, and cleanup verification. It does not return the local workspace path.

New settings are:
- \`PROPOSAL_SNAPSHOT_WORKSPACE_ROOT\`
- \`PROPOSAL_SANDBOX_RUNTIME_EXECUTABLE\`
- \`PROPOSAL_SANDBOX_IMAGE_REF\`
- \`PROPOSAL_SANDBOX_ENABLED\`
- \`PROPOSAL_SANDBOX_SECURITY_ATTESTED\`

All new enablement/attestation flags default to \`false\`; empty paths and image configuration fail closed. \`.env.example\` documents the settings without including credentials. Both the sandbox image and execution flags remain operator-owned settings, not API inputs.

## Local validation evidence

Recovered engineering workspace: Linux, Python 3.13.5.

The following command sequence was run after the integration changes:

\`\`\`bash
python -m compileall -q \
  src/ai_company/proposal_validation.py \
  src/ai_company/config.py \
  src/ai_company/api.py \
  tests/test_proposal_validation.py \
  tests/test_proposal_validation_api.py \
  tests/test_proposal_validation_config.py

python -m pytest -q -p no:cacheprovider \
  tests/test_api_security.py \
  tests/test_config_security.py \
  tests/test_proposal_validation.py \
  tests/test_proposal_validation_api.py \
  tests/test_proposal_validation_config.py \
  tests/test_proposal_snapshot.py \
  tests/test_proposal_sandbox.py \
  tests/test_proposal_artifacts.py \
  tests/test_proposal_handoff.py \
  tests/test_proposal_diff.py \
  tests/test_proposal_review_api.py \
  tests/test_portfolio_api.py \
  tests/test_development_contracts.py \
  tests/test_development_orchestrator.py

git diff --check
\`\`\`

Results:
- Compilation: **exit 0**.
- Focused selection: **165 passed in 6.69 seconds**.
- \`git diff --check\`: **exit 0**.
- Ruff was not available in the recovered workspace; no lint or format pass is claimed.
- The local run used synthetic data and mocked the validator/runtime boundary. It did not execute a real OCI container.

GitHub read-back confirms the integrated materializer/service/config/API source blobs. The Stage 48C materializer retains its original verified blob ID. Three new test files are committed alongside the feature; their transferred text is equivalent in test scenarios but was re-created for the repository write rather than byte-for-byte restored from a source archive.

## Security and completion limits

**Execution remains disabled.** \`PROPOSAL_SANDBOX_ENABLED=false\` and \`PROPOSAL_SANDBOX_SECURITY_ATTESTED=false\` are documented defaults. No host-side OCI runtime is available in this engineering environment, and network namespace creation is denied. A mocked runner test is not proof of container isolation; no real proposal validation was executed.

This stage does not add a durable validation-run ledger. The endpoint returns bounded evidence for the request, but no append-only database record or externally signed attestation is persisted yet. It is an owner-only validation boundary, not autonomous code execution or proposal acceptance.

No GitHub Actions run was intentionally started; hosted runner/billing availability was not revalidated. No PR was merged, no deployment was made, no model-provider key or live provider was configured, and no paid usage or revenue occurred.

## Next

**Stage 48E — durable validation evidence and acceptance review:** persist each attempt and result in an append-only, owner-readable record bound to proposal ID, artifact SHA-256, source SHA, manifest SHA-256, validator image digest/version, step outcomes/output digests, and cleanup outcome. Make the write fail closed on identity mismatch or incomplete cleanup. Keep execution disabled until a real target host passes the OCI security acceptance checklist.