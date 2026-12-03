
# Stage 90 — bounded agent worker handoff for approved OpenAI reservations

**Date:** 3 December 2026  
**Dependency:** PR #162, default-off OpenAI execution gate  
**Status:** draft implementation; Python 3.11/3.12 CI passed

## End-to-end flow

1. The owner assigns a source-bound run to an enabled agent configured with provider `openai`, model ID, and exact adapter version `openai-adapter-v1`.
2. The local worker starts the run and retrieves the immutable source/task contract.
3. The owner creates the exact one-shot `call_ai_provider` approval, VND budget limits and reservation using Stage 88, then binds an owner-confirmed immutable pricing schedule.
4. The agent uses its own loopback-scoped credential to retrieve only the reservation for its own running `run_id`. The API returns only a minimal reservation view. It does not return the owner approval, budget reservation IDs, model-input content or any provider credential.
5. The local worker confirms the feature flag and attestations permit the call, checks the reservation is unique, active, unconsumed and priced, and confirms its configured output-token ceiling can accommodate the exact owner-approved ceiling.
6. The worker calls the Stage 89 execution endpoint once. The server revalidates the source-bound run, exact approval fingerprint, active VND hold, policy, price and agent identity before one credential handoff and one OpenAI request.
7. The raw output is validated and written to `.agent-artifacts/<run-id>/result.md` with the existing content-addressed manifest. The reviewer message contains a bounded 2,000-character summary and the immutable artifact reference.
8. The run moves only to `awaiting_review`. The independent reviewer still decides; no output can directly complete or approve a run.

## Narrow support and safety limits

- Only `openai/openai-adapter-v1` is accepted for this path. Local Ollama and mock adapters retain their existing explicit registrations.
- The normal legacy orchestrator remains in demo mode. Provider execution requires the separate `OPENAI_AGENT_DISPATCH_ENABLED=true` setting and both operator attestations.
- The feature flag is not changed by this PR. CI uses a fake execution service and does not access a local keyring or call OpenAI.
- No shell, tools, generated-code execution, tracked source writes, branch commits, PR creation, publication, buyer contact or payments are added.
- Paid OpenAI output is stored only in the local run-scoped artifact directory; it is not persisted to the provider ledger or printed by the CLI.
- The worker requires a local artifact writer before it will execute a paid call.

## Recovery limitation

The provider ledger intentionally stores response IDs and usage receipts, not raw model output. If a process stops after the provider response settles but before local artifact persistence and the task-result message are committed, the output cannot be replayed from the server; the reservation is already consumed. The owner must reconcile the run and, if work needs repeating, create a new run and new explicit one-shot approval/budget reservation. No automatic retry or second charge is attempted.

## Validation scope

Tests should verify authenticated agent-only reservation discovery, source/run binding, ambiguity rejection, feature-off/no-post behavior, a fake successful OpenAI response written as a content-addressed local artifact, bounded reviewer summary, and worker-level provider-dispatch reporting while code execution remains disabled. Passing CI does not prove an actual local keyring, provider billing configuration or successful OpenAI account call.


## Exact-head validation

Pending the Stage 90 CI run. No provider request or real keyring access is used by the tests; all execution responses are faked at the service boundary. The live feature flag remains off by default.


## Initial exact-head validation

Implementation/test head: `cf41a208bc7b42d863abb5de54a0f406c83fec60`.

GitHub Actions PR CI run [#1818](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47042601506) passed:

- Python 3.11: **1,174 passed**, 1 non-failing Starlette/httpx TestClient deprecation warning.
- Python 3.12: **1,174 passed**, 1 non-failing Starlette/httpx TestClient deprecation warning.
- Both jobs completed dependency installation, `python -m compileall -q src tests`, and full `pytest -q`.
- Cloudflare Pages passed for the PR branch preview only; no production deployment is implied.
- No CodeQL run was returned for this stacked PR head; separate CodeQL validation is not claimed.
- Tests use a fake execution service. No real OS keyring was accessed, no provider network request was made, and no API credits were spent.
- The feature flag remains disabled by default. Main remains unchanged.


## Latest exact-head validation

Latest branch head: `49316fef74dcceef948ca3e5fe05966970717c12`.

GitHub Actions PR CI run [#1820](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47042901713) passed:

- Python 3.11: **1,174 passed**, one non-failing Starlette/httpx TestClient deprecation warning.
- Python 3.12: **1,174 passed**, one non-failing Starlette/httpx TestClient deprecation warning.
- Dependency install, source compilation and full test suite passed on both versions.
- Cloudflare Pages passed for the PR branch preview only.
- No CodeQL run was returned for this stacked PR head; no separate CodeQL result is claimed.
- No real OS keyring access, provider request, API-credit usage or production deployment occurred.
- The first attempt to use line breaks in the summary was rejected by the message ledger's control-character policy. The summary is now kept single-line with a plain-text separator; the regression assertion checks actual LF and CR characters with `chr(10)` and `chr(13)`. The first run of this assertion accidentally checked the literal escape text; that test-only mistake is corrected in the latest commit and is pending exact-head CI.



## Stage 89 integration checkpoint — 3 December 2026

Stage 89 (PR [#162](https://github.com/ldc902/ai-business-ecosystem/pull/162)) has now been merged into `main` by normal merge commit `1a3eebfa08cbec8ee072ceb298086efb70345b30`. The PR was validated at exact head `e7bfa249543d6e419e94b3ac1a36d04fb9b3f764`: Python 3.11 and 3.12 each passed 1,173 tests in both push and PR CI; CodeQL passed Actions, Python, and JavaScript/TypeScript with no new alerts. The Stage 89 provider execution gate remains disabled by default; no real keyring access, OpenAI request, or API-credit spend occurred.

Stage 90 PR [#163](https://github.com/ldc902/ai-business-ecosystem/pull/163) has been retargeted from the old Stage 89 feature branch to `main` at the merge commit above. Its source head remains `944c88ed87e845b049fe468f512f06f2a4c20bb9`. GitHub reports it mergeable, but the previously recorded 1,174-test result was produced before the Stage 89 merge and is not sufficient evidence for the new target base. A fresh pull-request CI run against the current `main` merge base is required before merge. No CodeQL result is claimed for the Stage 90 head. The PR remains unmerged pending this validation.

No live provider credential, OS keyring, paid API request, actual VND budget reservation, or API-credit spend was used for these checks.


## Final integration and merge checkpoint — 3 December 2026

Stage 89 (PR [#162](https://github.com/ldc902/ai-business-ecosystem/pull/162)) and Stage 90 (PR [#163](https://github.com/ldc902/ai-business-ecosystem/pull/163)) are both merged into `main`.

- Stage 89 merge commit: `1a3eebfa08cbec8ee072ceb298086efb70345b30`.
- Stage 90 implementation/documentation head: `a74983aef33cb8db5557debc253c30a83f4a5f19`.
- Stage 90 PR merge commit: `d5b98d5624a7f9a422ac6a87f46ab27958771380`.
- Refreshed PR merge commit `b9e94d563a8cb6bd886f76ed1cf4454e372c5507` passed PR CI run [#1859](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47051103938): Python 3.11 **1,177 passed** and Python 3.12 **1,177 passed**.
- CodeQL run [47051097165](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47051097165) passed Actions, Python, and JavaScript/TypeScript analyses. Cloudflare branch-preview check passed.
- Exact post-merge main CI run [47051362359](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47051362359) passed **1,177 tests per Python version**. CodeQL run [47051360300](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47051360300) passed all three analyses. Wheel build/attestation and Cloudflare main check also succeeded.
- This does not prove that a local OS keyring, owner reservation, paid OpenAI request, or unattended worker has been configured or used. Feature flag and live billing/data-sharing attestations remain disabled.

The latest integration baseline later advanced to `6913af21e4dba88f5088c11609cf390de5a3ac29` when PRs #158 and #156 were merged. At that head, full CI passed 1,206 tests on each Python version, all CodeQL analyses passed, CSV Quality distribution smoke passed, Cloudflare reported success, and the current-main signed wheel/attestation was successfully built and verified by run [47052081164](https://github.com/ldc902/ai-business-ecosystem/actions/runs/47052081164).

Cloudflare success is a check result only; a canonical public production hostname has not been established. No live provider request or API-credit spend occurred.
