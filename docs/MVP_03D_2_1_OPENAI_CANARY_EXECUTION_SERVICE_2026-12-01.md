# MVP-03D.2.1 — isolated OpenAI canary execution service

**Date:** 1 December 2026  
**Branch:** \`feat/ecosystem-bootstrap-integration\`  
**Status:** implementation committed and owner-validated on Windows/Python 3.12: **43 passed, 1 non-failing Starlette/httpx deprecation warning in 4.74 seconds**. No owner API route is wired in this increment.  
**Predecessor:** MVP-03D.1 no-network preflight is owner-validated: **43 passed, 1 non-failing Starlette/httpx TestClient deprecation warning in 3.01 seconds**.

## Scope

This increment adds the isolated execution service and its durable evidence ledger, but does not expose a network-reachable execution endpoint. The normal \`LLMGateway\` remains in demo mode and its no-network behavior is unchanged. The separate service is only an internal building block for a later owner-admin route.

### Execution contract

\`execute_openai_canary\` is restricted to:

- The dedicated \`PROVIDER_CONNECTIVITY_CANARY_ENABLED\` setting being true.
- The main application remaining in \`DEMO_MODE=true\`; this canary does not relax the business-council live-mode lock.
- The configured OpenAI \`ProviderConfig\`, exact official HTTPS endpoint, configured credential presence and exact model.
- The exact current preflight snapshot for the fixed task, prompt hash and byte count, with \`ready_for_owner_review=true\`; every actual preflight blocker except the expected \`openai_canary_execution_not_implemented\` marker is fatal.
- A validated owner actor and one unique, caller-supplied idempotency key.

The service itself constructs the fixed prompt and a strict 32-token \`GenerationRequest\`. It uses the existing \`OpenAICompatibleChatProvider\` with a 20-second timeout and an injectable client factory for fake tests. It does not accept arbitrary providers, model IDs, prompts, tools, or user-selected endpoints.

### Existing financial and privacy controls reused

The execution path is composed through the existing \`SpendGuardedProvider\`:

1. Existing provider-safe text screening.
2. Existing transactional spend reservation using \`ProviderSpendExecutor\`.
3. Existing one-use exact task/provider/model/payload authorization through \`ProviderDataSharingExecutor\`.
4. Existing atomic, at-most-once dispatch claim.
5. One adapter call, with the OpenAI adapter's zero-retry configuration.
6. Existing normalized usage receipt and spend settlement.

A data-share denial cancels only the reservation proven unsent. An exception after the durable dispatch claim is never automatically retried or released; it remains an unresolved spend/reconciliation case. The canary idempotency key is also unique in its own ledger, so replay cannot get as far as another reservation or dispatch.

### Durable audit evidence

\`OpenAICanaryExecutionLedger\` stores a run projection and append-only event history in the configured SQLite database. It records actor, provider/model/task, payload hash, reservation/grant IDs, dispatch claim, provider request ID, normalized token usage, acknowledgement match, safe error code and elapsed time.

It never records API keys, prompt text, model response text, or arbitrary exception strings. A non-matching acknowledgement is still a completed billable response: the actual token usage is settled and the run is marked \`unexpected_response\`, rather than attempting a retry.

### Files

- \`src/ai_company/provider_canary_execution.py\` — service, append-only event ledger and audit wrappers.
- \`tests/test_provider_canary_execution.py\` — fake provider, spend gate and data-sharing gate tests.
- \`scripts/validate_mvp_03d_2_1.ps1\` — pinned Windows/.venv validator, compatible with Git clones and ZIP-extracted folders.

The validator pins four files to immutable commit \`5f398827ec8be85b3b0e565f107a794f703e1bd9\`; it preserves local files it replaces under the Windows temporary directory.

## Validation status

- GitHub read-back confirms the service, test and validator files exist on the integration branch.
- The service and execution-test files contain no lines longer than the configured 100-character Ruff line length.
- Eight new execution tests cover successful fixed-prompt execution and audit, key replay, default-off and demo-mode gates, preflight blockers, pre-send grant denial, ambiguous post-dispatch failure, settlement failure, and unexpected acknowledgement handling.
- **Owner-run Windows/Python 3.12 validation (1 Dec 2026): 43 passed, 0 failed, 1 non-failing Starlette/httpx TestClient deprecation warning in 4.74 seconds.** The four pinned files downloaded successfully. The selected tests used fake provider transports and made no live OpenAI request.
- No execution route is added, no real provider request has been made, and no provider spend has occurred.

Run from the project root in Windows PowerShell:

\`\`\`powershell
Invoke-WebRequest \`
  "https://raw.githubusercontent.com/ldc902/ai-business-ecosystem/9e9c916775c811511f0ee9c9ea8d0fd5b620105a/scripts/validate_mvp_03d_2_1.ps1" \`
  -OutFile ".\\scripts\\validate_mvp_03d_2_1.ps1"

& .\\scripts\\validate_mvp_03d_2_1.ps1
\`\`\`

## Next increment

MVP-03D.2.1 is closed. Add the separate owner-admin execution POST route and read-only run/event inspection routes. The route must rebuild the preflight from local metadata immediately before execution, use the server-configured owner identity, require a bounded idempotency key and a separate exact one-call authorization phrase, and return only safe run metadata. Keep the canary default-off; no paid/live call is performed by this implementation or test work.
