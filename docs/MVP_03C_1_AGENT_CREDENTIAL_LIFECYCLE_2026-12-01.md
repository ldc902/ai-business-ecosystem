# MVP-03C.1 — owner-provisioned agent credential lifecycle

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Status:** implementation committed; first owner-run Windows selection: 63 passed, 1 failed, 1 non-failing dependency warning in 13.81 seconds. The failure was a false-positive test assertion that searched for the ordinary word `credential` in audit metadata; the test now checks the actual plaintext token and stored digest. Rerun of the corrected pinned source is pending.  
**Parent design:** [MVP-03C authenticated local agent messaging](MVP_03C_AUTHENTICATED_LOCAL_AGENT_MESSAGING_DESIGN_2026-12-01.md).

## Scope delivered

This increment establishes owner-controlled credentials for the fixed MVP-03B agent registry. It does not yet expose agent-authenticated message-send, inbox-receive, or acknowledgement endpoints.

### Credential store

- New `AgentCredentialLedger` persists credential metadata in SQLite.
- Owner issuance creates a versioned bearer token using 32 random bytes.
- The stored verifier is a SHA-256 digest of the high-entropy token; plaintext is not persisted.
- The credential identifier is included in the token format to support a direct row lookup; the random secret portion is checked with constant-time digest comparison.
- The plaintext token is returned only by the issuance operation. Metadata listing and audit history never return the token or digest.
- Credential metadata and issue/revoke events are durable. Event history is append-only.
- Credential identity fields cannot be rewritten. Revocation is final and recorded once; repeating a revocation request is idempotent.
- Only IDs in the existing fixed agent registry may receive credentials. The owner-provided audit actor is validated server-side by the API.

### Owner API

All routes use the separate owner-admin bearer key and the existing HTTPS-or-loopback owner transport policy:

- `POST /v1/owner/agent-credentials` — issue one credential and return its plaintext token once. Response includes `Cache-Control: no-store, max-age=0` and `Pragma: no-cache`.
- `GET /v1/owner/agent-credentials` — inspect metadata only, with optional agent and revoked-state filtering.
- `GET /v1/owner/agent-credentials/{credential_id}/events` — inspect append-only credential lifecycle events.
- `POST /v1/owner/agent-credentials/{credential_id}/revoke` — revoke a credential; repeated requests do not append duplicate events.

The API does not accept a client-selected audit actor. Credential issue/revocation reasons are screened before persistence. No credential token or digest is placed in audit details.

## Source commits

- Credential ledger: `acb654ec32d3b7965a09fd626b44fe3f1f6c0be9`
- Ledger tests: `7df658ba974c87614930737445f09baac5ae9990`
- Owner provisioning/list/revocation API: `ac76342bb473f28aa167e3352a5ed2926e9ad59a`
- Credential event-history API: `beedf6b4f18eda6efcee6ad2f461fa472052b79d`
- API tests: `a05e7fa3c6cf8c7ca6fa0cdc9859d828523e6427`
- Local validation script: `e84526251261881ca389512b589b2c9bacb09abc`
- VS Code task path correction: `f4372b21ca09f37d0fa3cfee6bffd373e2391980`

## Tests added

Seven ledger tests cover:
- one-time token issuance and digest-only persistence;
- successful authentication and persistence across ledger reopen;
- malformed, unknown, and tampered token rejection;
- immediate authentication failure after revocation;
- idempotent revocation and append-only audit;
- fixed identity allowlist and input validation;
- immutable credential identity, revocation finality, and active/revoked listing.

Four API tests cover:
- separate owner-admin authentication;
- one-time issuance response and no-store headers;
- metadata-only listing and credential audit history;
- revocation, replay behavior, and rejection of unknown agent IDs or client-selected authority.

The local validator includes these 11 new cases plus the previous 53-case MVP-03B/owner-goal/console/provider-readiness selection (**64 cases expected**). It downloads the exact files from pinned commit `a05e7fa3c6cf8c7ca6fa0cdc9859d828523e6427`, backs up any existing target files in the Windows temporary directory, and invokes the project's `.venv` Python. It does not modify `.env` or `.venv`, call a provider, use paid services, or start hosted CI.

## Validation status and limitations

The owner ran the first pinned Windows/Python selection: **63 passed, 1 failed, 1 warning in 13.81 seconds**. The only failure was in `test_revocation_is_audited_once_and_immediately_invalidates_token`: `assert "credential" not in repr(events)` incorrectly treated ordinary fields such as `credential_id` and `credential_issued` as leaked secrets. The implementation correctly records those metadata labels. The test was corrected to assert that neither the actual plaintext token nor the database-stored SHA-256 digest appears in the audit representation. The validator now pins corrected commit `8962b79460e0cb27cb26b72b9373071a66c9deb5`. The corrected selection has not yet been rerun; MVP-03C.1 is not marked passed.

This increment does **not** yet:
- authenticate agent processes on message endpoints;
- allow agents to send messages or retrieve inboxes;
- implement delivery-attempt events or recipient acknowledgement;
- create workers, dispatch tasks, or execute code;
- call any model provider or enable live mode.

The next implementation slice is to bind message creation to the authenticated sender identity and enforce loopback-only agent access. Inbox delivery and recipient acknowledgement follow as a separate, testable change.
