# Stage 04L — Provider data classification, screening and consent gate

**Date:** 28 November 2026  
**Status:** merged into `main` via PR #30, commit `fa5021a1dd0b044a041cfea475e57982d1e62512`; CI passed on Python 3.11 and 3.12. The default remains `DEMO_MODE=true`; no provider credentials or live sharing are enabled.

## Purpose

Stage 04K introduced multi-provider model collaboration. Before a live request is sent to multiple third-party model APIs, the system must screen common high-risk data patterns, require explicit public-data classification and provider-sharing consent, and prevent a model response containing detected sensitive data from being passed to another provider.

## Request-level policy

`POST /v1/strategy/review` now accepts:

- `data_scope`: `unclassified` (default), `public_business_information`, `confidential`, or `personal_or_sensitive`.
- `provider_sharing_consent`: strict boolean, default `false`.

In live mode, both of the following are required before a task is persisted or a provider is called:
1. `data_scope=public_business_information`.
2. `provider_sharing_consent=true`.

A missing declaration or consent returns HTTP 403. A value such as the string `"yes"` is rejected by schema validation; the client must send a boolean `true`.

The API and orchestrator both enforce the policy. Calling the Python orchestrator directly cannot bypass the consent gate. In demo mode, the sharing consent is not required because the gateway has a hard no-network switch, but common high-risk patterns are still rejected before local task persistence.

## Deterministic pattern screening

`src/ai_company/privacy.py` screens objective text, constraints, and model outputs for common patterns:
- email addresses;
- Vietnamese mobile phone numbers;
- API-key, password, token, client-secret and bearer-credential assignments;
- common secret prefixes;
- labeled CCCD/CMND/citizen-ID/passport numbers;
- labeled bank-account numbers.

The scanner returns category names and counts only. It never puts the matched value or surrounding text into an exception, API response, audit event, or log. Inputs are screened before SQLite task creation. The task record stores the declared scope and consent state so the audit trail records the sharing choice.

This is deliberately a pattern scanner, **not a complete PII classifier**. It may miss names, addresses, rare identifier formats, encoded secrets, images, files, and context-dependent sensitive information. It may also conservatively block a legitimate string that resembles a sensitive value. A user-provided public-data attestation is not independent proof that text is public. Human review and data minimization remain necessary.

## Cross-provider output boundary

Before a role's output is sent to a later model:
- primary research and strategy outputs are screened before the critic receives them;
- a secondary research response containing a detected sensitive pattern is dropped, recorded as `provider_output_blocked_sensitive_data`, and not included in later prompts;
- critic output is screened before the executive receives it;
- executive output is screened before it is returned or persisted.

A detected sensitive pattern in a required role output fails the review using a safe error class. Audit records store only provider/role metadata and finding categories, never matched values. The optional second researcher can be omitted without discarding the primary review.

## Provider and storage implications

In live mode, the objective and constraints are stored in the local task database and sent to the providers actually used by the review. Earlier role outputs are then sent to the critic/executive provider routes after screening. A user who consents is authorizing this multi-provider data flow for the submitted review, not authorizing unrelated future sharing.

The consent flag is a request-time attestation, not a legal consent-management system. No retention/deletion workflow, consent revocation for already transmitted data, DPA review, regional data residency guarantee, or provider contract assessment is implemented by this stage. Do not submit seller exports, buyer data, banking data, passwords, access tokens, OTPs, private customer data, or confidential business documents.

The TikTok settlement analyzer remains an offline-only local tool and is not connected to the model council.

## Not enabled

- No provider keys, model IDs, paid plans, or provider-side spending limits are provisioned.
- `DEMO_MODE=true` remains the default; no external API calls occur.
- No private seller account, file upload, buyer record, email, bank credential, or other sensitive record is sent to a model.
- No account creation, outbound communication, publication, purchase, payment, transfer, or bank access is enabled.

## Validation

Tests cover common PII/credential patterns, safe error messages that omit matched values, consent and classification requirements, strict boolean consent, direct-orchestrator bypass attempts, task-persistence prevention, API behavior, optional secondary-output blocking, and required-output fail-closed behavior.

## Remaining work

Before live usage, an operator must configure provider API credentials and provider-side spending limits in a secret manager, independently verify provider data-use/retention terms, and review privacy/legal obligations. A human must inspect the text being submitted; absence of regex matches is not a security clearance.
