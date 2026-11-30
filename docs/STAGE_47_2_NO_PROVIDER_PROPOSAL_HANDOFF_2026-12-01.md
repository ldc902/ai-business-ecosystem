# Stage 47.2 — no-provider proposal handoff

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Status:** committed; local focused regression set passed; both GitHub file blobs match the exact tested local files.

## Scope

This substage connects the proposal-only development orchestrator to the immutable artifact store using a synthetic/no-provider handoff. It establishes and tests the storage contract without enabling model execution.

Files:
- `src/ai_company/development/proposal_handoff.py`
- `tests/test_proposal_handoff.py`

## Handoff behavior

`DevelopmentProposalHandoff.store_synthetic_result()` accepts only:
- a validated `DevelopmentTask`;
- a successful result for the exact same task ID and role;
- a result explicitly marked as not having attempted a guarded provider call;
- no provider or model identity and zero input/output tokens;
- a non-empty summary and proposed file changes.

It calls `DevelopmentOrchestrator.preview()` to rebuild the exact task prompt, recalculate its payload SHA-256 and byte count, and inspect the prompt against the provider-text privacy policy. It does not call `DevelopmentOrchestrator.run()`.

The persisted provenance is intentionally labeled `provider=local`, `model=synthetic`, and `adapter_version=synthetic-no-provider-v1`. The exact preview prompt hash is passed to the artifact store, which independently revalidates the persisted work-item objective, acceptance criteria, path allowlist, product branch and full source SHA.

## Explicit non-capabilities

This handoff does **not**:
- call a live provider or reserve provider spend;
- authorize provider data sharing;
- create a new provider approval or owner grant;
- write proposed content into a filesystem or checkout;
- create a branch, commit, push, or pull request;
- run shell commands, compilers, lint, tests against proposed code, or deployment;
- expose full proposal content in queue/status responses.

The proposal content remains stored in the local SQLite artifact store. The Stage 47.1 limitations still apply: no encryption at rest, no cryptographic tamper-evident log, and no secure sandbox. Keep this path local/demo-only.

## Local validation

- `python -m compileall -q src/ai_company/development/proposal_handoff.py tests/test_proposal_handoff.py`: **exit 0**.
- `python -m pytest -q tests/test_proposal_handoff.py tests/test_proposal_artifacts.py tests/test_development_orchestrator.py tests/test_development_contracts.py tests/test_portfolio_registry.py`: **61 passed**.
- The tests assert the provider is never called and both spend/data-sharing gates remain untouched. They cover successful synthetic persistence, provider-attempt/token-usage rejection, malformed task type, mismatched task identity, and failed results.
- GitHub blob SHA for `proposal_handoff.py`: `32637308eace261ea3d8a6f84ef5a7e448014818`.
- GitHub blob SHA for `test_proposal_handoff.py`: `b81b707b8885cfd02bcbb0bef221425ee6cf30ad`.

Both committed files were fetched back from the integration branch and matched the local tested blob SHAs exactly.

## Next

**Stage 47.3 — owner-only proposal review surface.** Add read-only, owner-authenticated metadata and bounded-diff endpoints. The normal queue/status endpoints must remain metadata-only. Review must bind to the exact artifact SHA and source SHA, and it must never accept or apply an owner approval in this substage. File materialization and validation remain blocked until Stage 48's OS-enforced sandbox is complete.
