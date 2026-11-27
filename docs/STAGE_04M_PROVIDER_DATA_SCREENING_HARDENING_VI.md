# Stage 04M — Provider data-screening hardening

**Date:** 28 November 2026  
**Status:** screening hardening and policy-status route implemented on branch `stage-04m-provider-data-screening-hardening`; PR CI is the acceptance gate. The Stage 04L request-level consent policy remains authoritative.

## Purpose

Stage 04L introduced a request-level public-data classification and explicit provider-sharing consent gate. Stage 04M strengthens the common-pattern screen so it catches more common configuration secrets and financial identifiers, and adds a protected endpoint for inspecting the active provider-data policy.

This stage does not create a second consent mechanism, does not introduce a global sharing override, and does not enable live provider calls.

## Screening improvements

`src/ai_company/privacy.py` now includes additional common-pattern checks for:

- Provider-prefixed environment secrets such as `OPENAI_API_KEY`, `GROQ_API_KEY`, `STRIPE_SECRET_KEY`, `AWS_SECRET_ACCESS_KEY`, and `GITHUB_TOKEN`.
- Common database URL / private-key assignment labels.
- Vietnamese bank-account labels including `STK`, `số tài khoản`, and `so tai khoan`, plus existing English account labels.
- Luhn-valid 13–19 digit payment-card candidates. Card-like numbers that fail the Luhn checksum are not counted as payment-card matches by this detector.
- The existing email, Vietnamese phone, labeled identity/passport, bearer-credential and known secret-prefix patterns remain in place.

The scanner reports category names and aggregate counts only. It does not return matched values, snippets or surrounding context. Any match still rejects the content before local task persistence/provider calls or before a model output is forwarded to the next provider.

## Protected policy-status endpoint

`GET /v1/data-policy` is protected by the normal application API authentication. It reports:
- whether demo mode is active;
- the required live-request classification (`public_business_information`);
- the required strict boolean provider-sharing consent;
- the categories checked by the common-pattern scanner;
- whether full DLP exists (it does not);
- confirmation that the status endpoint itself makes no provider network call.

The endpoint does not inspect a user's request, validate the truth of a public-data declaration, contact a provider, or grant consent. The request still needs both `data_scope=public_business_information` and `provider_sharing_consent=true` in live mode.

## Safety limitations

This remains **best-effort common-pattern screening, not full DLP**. It cannot reliably detect every person's name, street address, customer record, document scan, screenshot, encoded value, novel credential format, or confidential fact. A non-match does not prove that text is safe to share. The public-data scope remains a caller attestation, not independent source verification.

Do not send raw settlement exports, buyer/customer lists, bank details, passwords, OTPs, access tokens, private seller-account screenshots, or confidential business information to model providers. Do not infer permission to share from the ecosystem's general autonomy instructions.

## Not enabled

- `DEMO_MODE=true` remains the default hard no-network mode.
- Live reviews still require request-level public-data attestation and explicit provider-sharing consent.
- No provider credentials, API accounts, subscriptions, provider-side budgets or cloud services are configured by this stage.
- No real provider API call is performed by the policy-status endpoint.
- No personal-data workflow, outreach, publication, purchase, payment, bank transfer or external account action is enabled.

## Validation

Tests cover provider-prefixed secret assignments, Vietnamese and English bank-account labels, Luhn-valid card detection, non-Luhn card-like values, combined sensitive categories, matched-value non-disclosure, and authenticated read-only policy status.
