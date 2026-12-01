# MVP-03C.4 — recipient-only message acknowledgement

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Status:** implementation and owner-run Windows validation complete — **90 passed, 1 non-failing Starlette/httpx TestClient deprecation warning in 18.09 seconds**.  
**Predecessor evidence:** MVP-03C.1 credentials **64 passed**; MVP-03C.2 authenticated submission **74 passed**; MVP-03C.3 recipient inbox **81 passed, 1 non-failing Starlette/httpx TestClient deprecation warning in 16.51 seconds**.

## Scope delivered

This increment completes the local message lifecycle from credential-authenticated submission through recipient inbox receipt and explicit acknowledgement.

### Recipient acknowledgement

- `POST /v1/agent/messages/{message_id}/acknowledge` requires the per-agent bearer credential and the existing loopback-only transport guard.
- The authenticated credential determines the recipient identity. No request-body actor or recipient field is accepted.
- The ledger performs the message lookup, recipient check, prior-delivery check, state transition, and audit insertion in one SQLite `BEGIN IMMEDIATE` transaction.
- A message can be acknowledged only by its registered recipient and only after at least one inbox delivery attempt.
- Unknown messages and messages belonging to another agent both return HTTP 404 to avoid leaking message ownership.
- Undelivered messages and owner-rejected messages return HTTP 409 and remain unchanged.
- The first valid acknowledgement sets status to `acknowledged` and appends one `message_acknowledged` event with the recipient as actor.
- Repeating the same acknowledgement returns the already-acknowledged message with `acknowledged_now=false`; it does not append a duplicate event.
- Cache-control headers prevent acknowledgement responses from being cached. `execution_enabled=false` remains enforced.

## Source changes

- Atomic ledger operation: `src/ai_company/agent_message_ledger.py`, commit `dde56962652cb29ab1b3181d2bd97e91aa142340`.
- Authenticated acknowledgement endpoint: `src/ai_company/api.py`, commit `baa0a3ead3a21ce6b0a50823af853275f3302f5a`.
- Seven API tests: `tests/test_agent_transport_api.py`, commit `7b538ced35ddf5a4caff4de49a376957813699f0`.
- Two ledger tests: `tests/test_agent_message_ledger.py`, commit `26b06e6144e1b210cfa9d620e5ddb4f683f084e2`.
- Pinned Windows validator: `scripts/validate_mvp_03c_4.ps1`, commit `b33c4bdb8fc4b80d833ee4810665ff0e72c7911c`.

The initial validator pinned the combined source and test state to `26b06e6144e1b210cfa9d620e5ddb4f683f084e2`. After the fixture correction, the validator was repinned to `4801c76d0e69ddda1fbadf9993299aae32d49a4d`, which preserves the same API and ledger implementation while carrying the corrected transport tests. It downloads ten source/test files, backs up local replacements under the Windows temporary directory, and uses the existing project `.venv`.

## Focused test coverage

Seven API tests cover successful recipient acknowledgement and audit identity, idempotent replay without duplicate events, cross-recipient denial, no acknowledgement before delivery, owner-rejected terminal state, active-credential enforcement, and non-loopback rejection.

Two ledger tests cover atomic/idempotent/persistent acknowledgement and rejection of foreign, unknown, undelivered, or owner-rejected messages.

The focused selection contains **90 cases**: the previous 81-case regression set plus nine acknowledgement cases. The corrected owner-run Windows validation passed all 90 cases; see the exact run evidence below.

## First owner run and test-fixture correction

The first Windows/Python validator run on 1 December 2026 executed all 90 selected cases and reported **86 passed, 4 failed, 1 non-failing Starlette/httpx deprecation warning in 18.02 seconds**. All four failures were acknowledgement API tests returning HTTP 404 where the test expected success or HTTP 409.

The investigation traced the failures to the test fixture, not the route or ledger: `setup_transport()` provisioned `research` and `strategy` credentials, while six acknowledgement tests incorrectly assigned the fourth return value to a variable named `critic`. The messages are addressed to `critic`; the ledger correctly returned the privacy-preserving 404 for a credential belonging to `strategy`.

The six acknowledgement tests now issue an explicit `critic` credential from the fixture's credential ledger. The tests that require a second sender retain their separate `strategy` credentials. No production API or ledger behavior was weakened or changed.

- Test-fixture correction: commit `4801c76d0e69ddda1fbadf9993299aae32d49a4d`.
- Corrected pinned validator: commit `6c0590b36604ad7594c6b6ba17d968309e0ef3ad`; it downloads the exact source/test set from the correction commit above.
- The corrected owner rerun is recorded below; the MVP-03C.4 validation gate is closed.

## Corrected owner-run validation

The owner reran the corrected pinned PowerShell validator on Windows, using the project's existing `.venv`, on 1 December 2026. Exact output:

- **90 passed, 1 warning in 18.09 seconds**.
- No failed or skipped tests were reported.
- The single warning is a non-failing `StarletteDeprecationWarning` about using `httpx` with `starlette.testclient`; it does not affect the test result.
- Validator: `scripts/validate_mvp_03c_4.ps1`, fetched from commit `6c0590b36604ad7594c6b6ba17d968309e0ef3ad`.
- The validator downloaded all ten pinned source/test files from corrected test commit `4801c76d0e69ddda1fbadf9993299aae32d49a4d`; all downloads succeeded before pytest ran.

This closes MVP-03C.4 owner-run validation. Combined with the previously owner-validated credential lifecycle (64), authenticated submission (74), and inbox delivery (81), the local authenticated message lifecycle is complete and focused owner validation is recorded. It does **not** establish provider connectivity, cross-provider federation, task dispatch, or execution.

## Explicit limitations

This increment does not:
- start agent workers or run task payloads;
- invoke any model provider;
- enable non-loopback agent transport;
- enable paid usage, hosted Actions, or external services.

With acknowledgement, the message transport's local lifecycle is functionally complete. Provider federation and autonomous task dispatch remain separate future milestones, gated by provider cost/data-sharing approvals and the existing runtime/security acceptance requirements.
