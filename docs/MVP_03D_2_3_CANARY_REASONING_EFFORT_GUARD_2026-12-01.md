# MVP-03D.2.3 — canary-scoped reasoning-effort guard

**Date:** 1 December 2026  
**Branch:** \`feat/ecosystem-bootstrap-integration\`  
**Status:** implementation and focused tests committed; pinned owner-run Windows/Python validation pending. No provider request or paid usage occurred.  
**Predecessor:** MVP-03D.2.2 passed the owner's pinned Windows/Python 3.12 selection: **204 passed, 0 failed, 1 non-failing Starlette/httpx deprecation warning in 71.54 seconds**.

## Purpose

The proposed first canary model is \`gpt-6-luna\`. OpenAI's current official model page says GPT-6 Luna supports \`reasoning_effort\` values including \`none\`, and the Chat Completions request reference exposes this field. For a fixed "return exactly OPENAI_CANARY_OK" connectivity request, \`none\` avoids relying on the model's default medium reasoning budget and keeps the canary's strict 32-token completion ceiling aligned with its narrow purpose.

This increment does **not** select the model on the owner's behalf or change local configuration. It adds a narrowly scoped request parameter that becomes active only when the configured OpenAI model is exactly \`gpt-6-luna\`.

Official sources:
- [GPT-6 Luna model page](https://developers.openai.com/api/docs/models/gpt-6-luna)
- [OpenAI reasoning guide](https://developers.openai.com/api/docs/guides/reasoning)
- [Chat Completions create reference](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create)

## Implementation

- \`src/ai_company/llm/contracts.py\`: \`GenerationRequest\` gains an optional validated \`reasoning_effort\` value. Its default remains \`None\`.
- \`src/ai_company/providers.py\`: the adapter adds the parameter only when explicitly requested for OpenAI. DeepSeek/Groq fail closed if a reasoning-effort override is supplied. Ordinary generation requests therefore retain their prior request shape.
- \`src/ai_company/provider_canary_execution.py\`: only the fixed OpenAI canary, only with exact configured model \`gpt-6-luna\`, sets \`reasoning_effort="none"\`. Other model IDs leave the field unset.
- \`src/ai_company/llm/spend.py\`: both \`SpendGuardedProvider\` request reconstructions preserve \`reasoning_effort\`; the outbound client request ID is still derived from the trusted spend reservation rather than caller input.
- \`tests/test_openai_compatible_chat_provider.py\`: covers ordinary-request omission, explicit OpenAI forwarding, rejection for non-OpenAI providers, and invalid values.
- \`tests/test_provider_canary_execution.py\`: uses \`gpt-6-luna\` for the primary canary fixture and asserts the override is set; an alternate-model test asserts it remains unset.

No public API request schema, \`.env\`, provider key, rate card, spend limit, data-sharing grant, canary feature flag, or business-council live-mode control was changed.

## Pinned owner validation

The helper is \`scripts/validate_mvp_03d_2_3.ps1\`. After the first owner-run validation exposed a dropped request option inside the spend guard, the validator was corrected to download six source/test files from immutable commit \`63e91c60df2666c609a05da85ecd189702f2cdb2\`, including \`src/ai_company/llm/spend.py\`. It preserves local files it replaces in a Windows temporary backup folder and runs the two focused pytest modules using the project's \`.venv\`.

The corrected validator is committed at \`bcbf3becff41e5c01e6fe27d7730264add6a8097\`.

The first owner-run result on 1 December 2026 was **52 passed, 1 failed in 3.74 seconds**. The failing assertion showed that \`SpendGuardedProvider\` discarded \`reasoning_effort\` while rebuilding the request before provider dispatch. Both request reconstructions were corrected to preserve the validated field; the caller-supplied client request ID remains discarded and is still replaced with the reservation-derived ID.

The owner then reran the corrected pinned validator on Windows/Python 3.12. Result: **53 passed, 0 failed in 2.94 seconds**. The validator downloaded all six pinned files successfully, preserved the replaced local files in backup folder \`C:\Users\ADMIN\AppData\Local\Temp\ai-ecosystem-mvp03d23-backup-20261201-154205-246f1129\`, and ran the two focused pytest modules successfully. These tests use fake clients/providers; the run made no live OpenAI request and incurred no provider spend.

Run from the project root in Windows PowerShell:

\`\`\`powershell
Invoke-WebRequest \`
  "https://raw.githubusercontent.com/ldc902/ai-business-ecosystem/bcbf3becff41e5c01e6fe27d7730264add6a8097/scripts/validate_mvp_03d_2_3.ps1" \`
  -OutFile ".\\scripts\\validate_mvp_03d_2_3.ps1"

& .\\scripts\\validate_mvp_03d_2_3.ps1
\`\`\`

The focused tests use fake clients/providers; no live OpenAI request is part of this selection.

## Cost context for the proposed Luna canary

The exact fixed prompt contains 212 UTF-8 bytes across the system and user prompt strings. The project's spend ledger adds a fixed 256-token overhead, yielding an input-token ceiling of 468. The canary caps completion output at 32 tokens.

At the current standard GPT-6 Luna rates of $0.10/1M input and $0.50/1M output, using the conservative 12-hour cache-write input rate of $0.25/1M as the reserve input rate:

\`ceil((468 × 250,000 + 32 × 500,000) / 1,000,000) = 133 micro-USD ($0.000133)\`.

This is an arithmetic estimate, not a recorded reservation, configured price card, or authorization. The owner must recheck official pricing and create a versioned reviewed rate card later. The previously proposed $0.001 canary-only per-scope cap also remains unconfigured and requires owner review.

## Next gate

The focused reasoning-effort guard is now owner-validated. The next gate is a separate owner configuration/review step and a fresh read-only readiness review: the last review found no OpenAI model or credential, no rate card, no spend scopes, no exact-payload grant, and neither billing nor data-retention attestation. Do not enable the canary flag or invoke the paid execution POST. The model remains a proposal until the owner selects it and configures the key locally.
