# Stage 04L — Live model data-sharing gate and best-effort redaction

**Date:** 28 November 2026  
**Status:** implemented on branch `stage-04l-live-data-safety-gate`; PR CI is the acceptance gate. Live provider calls remain disabled by default; no provider key, account, or spending limit is provisioned.

## Purpose

The multi-provider council sends the objective, constraints and earlier agent outputs to the configured provider APIs. Stage 04L adds a central guard before task persistence and before every provider handoff, so sensitive input is not silently stored or forwarded.

The security default is deny:
- `DEMO_MODE=true` remains the default hard no-network switch.
- `ALLOW_LIVE_MODEL_DATA_SHARING=false` is a separate explicit opt-in.
- Even when live sharing is explicitly enabled, detected personal, credential and financial identifiers are blocked.
- Provider prompts and provider responses are screened before they cross to another model or are persisted as a council result.

## Processing order

For each review request, the orchestrator:

1. Validates objective and constraint length/count.
2. Requires the global live-sharing opt-in when not in demo mode.
3. Classifies and scans the objective and each constraint.
4. In demo mode, redacts recognized patterns before creating the SQLite task record or generating a prompt.
5. In live mode, refuses the task if any recognized personal, credential or financial identifier is detected. The refusal happens before task creation, so the raw request is not written to task history.
6. Records only the detected categories, redaction counts and mode flags in a local audit event.
7. Before every provider call, scans the full outgoing prompt, including earlier agent outputs.
8. After every provider response, scans the response before it can be forwarded to another provider or included in the final task result.
9. Persists only safe provider results. A blocked provider response is recorded by error class only; the response text is not stored.

This is enforced inside `BusinessOrchestrator`, not just at the HTTP route, so direct local calls to the orchestrator use the same guard.

## Detected patterns

The first implementation uses local regular expressions and a Luhn check for common card-number patterns. It attempts to recognize:
- email addresses;
- Vietnamese-style phone numbers;
- 12-digit identity numbers and common identity/passport labels;
- contextual bank-account identifiers such as `STK` / bank-account labels;
- Luhn-valid 13–19 digit payment-card numbers;
- bearer credentials, common API-key assignments and common secret-token prefixes.

Demo mode replaces matches with typed placeholders such as `[REDACTED_EMAIL]`, `[REDACTED_PHONE]`, `[REDACTED_BANK_ACCOUNT]`, `[REDACTED_CARD_NUMBER]` and `[REDACTED_CREDENTIAL]`. Task input and model prompts use the redacted copy, not the original text.

Live mode does not silently rewrite a sensitive request and send it anyway. It refuses it with a category-only error. Sensitive provider output is also stopped before being forwarded to the next role.

## Operator configuration

`.env.example` sets:

```text
DEMO_MODE=true
ALLOW_LIVE_MODEL_DATA_SHARING=false
```

Do not change either setting as a shortcut to get a real model response. Before live use, the operator must first provide real provider credentials in a secret manager, establish provider-side spend ceilings, review provider privacy/data-retention terms, approve the purpose of the data transfer, and ensure the task contains no personal, account, buyer, seller-export, banking or confidential material.

`ALLOW_LIVE_MODEL_DATA_SHARING=true` only confirms the operator's global permission to transmit ordinary task text to configured model APIs. It does not authorize sending personal, confidential, financial, identity or credential material.

## Read-only policy inspection

Protected `GET /v1/data-policy` reports:
- demo mode;
- whether live model data sharing is enabled;
- which data categories are blocked in live mode;
- which patterns are redacted in demo mode;
- whether full DLP protection exists (it does not).

Protected `GET /v1/providers` also reports the live-sharing flag and marks configured providers as `live_data_sharing_disabled` until the egress opt-in is enabled. Neither endpoint tests connectivity or contacts providers.

## Important limitations

This is **best-effort pattern detection, not full data-loss prevention (DLP)**:
- It cannot reliably identify every person's name, address, customer record, business secret, document scan, novel credential format or context-dependent sensitive field.
- A number may be a legitimate transaction/order reference or a false positive. The guard errs on the side of blocking ambiguous identifiers.
- It does not inspect uploaded files, attachments, images, binary data, or arbitrary future tool payloads.
- It does not establish legal basis, customer consent, contract compliance, or provider data-retention suitability.
- Redaction does not make a confidential document safe to share if surrounding context can re-identify the person or business.

Do not submit raw seller exports, buyer/customer lists, bank data, passwords, OTPs, private account screenshots, or confidential customer content to the model council. Continue to use the offline settlement analyzer for seller files. A future, separately reviewed DLP stage must add data schemas, document/file inspection, structured field minimization, consent/retention policies and independent privacy review before any personal data workflow is considered.

## Validation

Tests cover known identifier patterns, credential variants, demo-mode redaction before persistence, live-mode opt-in refusal, blocking of detected sensitive requests before task creation, provider-response screening before handoff/persistence, safe error metadata, the protected policy endpoint, provider-readiness status and fail-closed environment parsing.

## What remains disabled

- Live model data sharing remains false by default.
- Demo mode remains true by default and makes no provider API call.
- No API credentials, paid subscriptions, provider credits or spending limits are created.
- No seller/customer export is sent to any LLM.
- No external action, publishing, outreach, purchase, payment or bank operation is enabled.
