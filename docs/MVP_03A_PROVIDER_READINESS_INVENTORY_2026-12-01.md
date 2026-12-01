# MVP-03A — read-only provider readiness inventory

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Implementation commit:** `d146b3ff44e6fd3c3ec1dfaca7525c6ab4bb8c5b`  
**Status:** no-network readiness snapshot, owner-only API and console command committed; owner-run focused tests passed (34 passed in 8.78 seconds, 1 non-failing deprecation warning). Live provider connectivity remains untested.

## Findings from source inspection

The current gateway registers three OpenAI-compatible Chat Completions adapters:

- OpenAI — `https://api.openai.com/v1`
- DeepSeek — `https://api.deepseek.com`
- Groq — `https://api.groq.com/openai/v1`

Anthropic and Google Gemini do not currently have registered provider adapters in this gateway. Provider names or models appearing in another project plan must not be mistaken for a working integration.

Business council role routing currently has four required roles (research, strategy, critic, executive) and an optional secondary researcher. Development role routing separately maps architect, implementer, test engineer and reviewer. A configured credential/model pair is not proof that the provider accepted a request.

The provider gateway's spend-guarded path requires:
- A current, non-revoked exact-provider/model price card.
- Global, project, provider and exact-model spend limits for the required periods, plus a separate per-task limit for every task.
- A durable spend reservation and one-time dispatch claim.
- Common secret/PII screening.
- An exact task/provider/model/prompt-hash data-sharing grant.
- Usage normalization and durable receipt settlement after the response.

The business council's review-sharing mechanism is distinct from the development path's exact-payload provider data-sharing grants. The owner attestations for billing-limit and data-retention review are not independent verification of provider account settings or legal terms.

The code also hard-locks business-council live mode pending end-to-end validation. The readiness endpoint must not be interpreted as an unlock control.

## Scope delivered

- Pure no-network snapshot helper: `src/ai_company/provider_readiness.py`.
- Owner-only `GET /v1/owner/providers/readiness`, which reads local configuration and local spend/data-sharing metadata only.
- Console command `/providers` to display that snapshot to the owner.
- Snapshot reports adapter registration, credential-presence booleans, configured model identifiers, business/development role routing, secondary route independence, spend/rate-card coverage, active exact-payload data-sharing grant counts, and explicit live-mode blockers.
- No API key values are included in the response. The response states `provider_calls_enabled: false` and `network_probe_performed: false`.

## Safety boundary

This increment does not make a provider health request, invoke an SDK, reserve money, create or modify rate cards/budgets/grants, contact a vendor, share a prompt or change any live-mode flag. It is strictly diagnostic. It does not prove provider connectivity.

## Owner-run test evidence

The owner executed the focused selection on Windows with the project virtual environment:

```text
..................................                                       [100%]
34 passed, 1 warning in 8.78s
```

The sole warning is `StarletteDeprecationWarning` concerning use of `httpx` with `starlette.testclient`; it is non-failing. The selection covers provider-readiness (3 cases), console (5 cases), and owner-goal ledger/API (26 cases). This is local test evidence, not a live provider connectivity test or authorization to enable live mode.

## Remaining gate

Even after these tests pass, no live provider call is authorized by this step. The next work must resolve the real-host validation and owner billing/data-retention decisions, configure exact model-specific rate cards and all spend scopes, demonstrate one approved prompt preview and exact data-share grant, and obtain explicit owner authorization for a bounded paid connectivity test. Credentials remain only in the owner's local secret configuration and must not be shared in chat or committed.
