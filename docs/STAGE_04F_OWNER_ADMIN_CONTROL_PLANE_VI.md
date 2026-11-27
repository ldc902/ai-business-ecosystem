# Stage 04F — Owner-authenticated approval control plane

**Date:** 28 November 2026  
**Status:** implemented on branch `stage-04f-owner-admin-control-plane`; PR CI is the acceptance gate. It is not configured, deployed, or connected to an external executor.

## Purpose

Stage 04C created separate `ApprovalAdmin` and `ApprovalExecutor` capabilities, but the trusted administration capability had no authenticated owner entry point. Stage 04F adds a separate, fail-closed owner API so approval grants, revocation, budget limits, and audit events can be managed without giving a worker an admin capability.

## Authentication boundary

The owner control plane uses an independent bearer key:

- `OWNER_ADMIN_API_KEY` must be a random secret of at least 32 characters.
- `OWNER_APPROVER_ID` is a server-side 1–128 character audit label.
- If the key is unset, all owner routes return HTTP 503. If the key is configured but missing or wrong, they return HTTP 401.
- The regular `APP_API_KEY` is not accepted on owner routes.
- The key is compared with constant-time `hmac.compare_digest`.
- No request field can choose `approved_by`; the actor is taken only from `OWNER_APPROVER_ID`.
- Owner requests require HTTPS unless the peer connection is loopback. The default API bind address remains `127.0.0.1`.
- Do not expose this API over plain HTTP. Remote use requires a TLS reverse proxy and correctly configured trusted-proxy handling.

Generate a key on a trusted owner machine:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Set both environment variables only in the API process's secret store, then restart the API:

```text
OWNER_ADMIN_API_KEY=<random 48-byte token>
OWNER_APPROVER_ID=primary-owner
```

Do not commit the value, paste it into chat, place it in a frontend, or inject it into worker processes. `.env.example` contains blank entries only. The worker service must run with a separate environment that does not contain `OWNER_ADMIN_API_KEY`.

## Owner endpoints

All routes below require:

```http
Authorization: Bearer <OWNER_ADMIN_API_KEY>
```

| Method | Path | Purpose |
|---|---|---|
| POST | `/v1/owner/approvals` | Create an exact-scope approval record |
| GET | `/v1/owner/approvals/{approval_id}` | Inspect one approval |
| POST | `/v1/owner/approvals/{approval_id}/revoke` | Revoke an active approval |
| PUT | `/v1/owner/budget-limits/{scope}` | Set a daily or monthly VND ceiling |
| GET | `/v1/owner/governance/events?limit=100` | Read the audit event log |

Example grant request:

```json
{
  "action": "publish_post",
  "action_class": "external_write",
  "target": "https://example.com/channel/123",
  "request_payload": {"text": "Exact content that was reviewed"},
  "expires_at": "2026-11-29T12:00:00+07:00",
  "approval_reference": "owner-review-2026-001",
  "max_uses": 1
}
```

The server canonicalizes `request_payload` and stores its SHA-256 fingerprint, not a second copy of the payload. A later action must match the exact action identifier, action class, target, and payload fingerprint. URLs with credentials, query strings, or fragments remain rejected by the ledger. The action class is checked against the application's conservative classifier.

For financial grants, include a positive `max_amount_minor` and `currency: "VND"`. Only VND is supported. Grants do not themselves configure a budget ceiling: the matching scope must also have both daily and monthly limits configured. A zero limit disables spending for that scope.

## Critical limitations

- This is an authenticated REST control plane, not a graphical approval UI.
- Creating a grant only writes a permission record. It does not publish, send, purchase, transfer, or execute anything.
- No external executor is connected. The worker receives no `ApprovalAdmin` object and no owner key.
- Identity/legal and security-sensitive actions remain human-only and are not grantable by this ledger.
- No default budget is created, including no 10,000,000 VND budget.
- There is no SSO/MFA, multi-owner role model, or key-rotation UI in this bootstrap version. Protect the secret with an operator-managed secret store and rotate it by changing the environment value and restarting the API.
- The API key is a bearer credential. Anyone who obtains it can administer grants and budget limits. Treat it like a high-impact secret.
- The approval ledger still does not authenticate the external platform's idempotency/reconciliation behavior. A future executor must reconcile ambiguous outcomes before retrying a side effect.

## Validation

Tests cover unset-key fail-closed behavior, regular-key separation, wrong/missing owner credentials, server-configured actor identity, strict request fields, timezone-aware expiry, exact HTTPS targets, grant fingerprinting, revocation, audit events, VND-only budget configuration, and remote plain-HTTP rejection.

## Still not enabled

No owner key has been generated or configured, no budget limit or approval has been recorded, no external executor or business tool has been enabled, no paid service or cloud worker has been deployed, and no external action has been performed.
