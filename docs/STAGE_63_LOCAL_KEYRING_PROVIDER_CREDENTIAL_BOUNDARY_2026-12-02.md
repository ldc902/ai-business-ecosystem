# Stage 63 — Local OS keyring and one-time provider credential boundary (2026-12-02)

## Objective

Establish a local, cross-platform credential boundary for future real provider adapters. Provider API keys must not be read from `.env`, committed to GitHub, copied into agent messages, persisted in SQLite or returned through owner APIs. A local runtime may retrieve a key only after all source-bound run, privacy, approval and VND reservation checks succeed.

## Implemented

### OS keyring credential store

- Added `src/ai_company/credential_store.py` using the Python `keyring` package.
- Added `keyring>=25.7,<26` to runtime dependencies.
- Only these exact built-in backend identities are accepted:
  - `keyring.backends.Windows.WinVaultKeyring` — Windows Credential Locker
  - `keyring.backends.macOS.Keyring` — macOS Keychain
  - `keyring.backends.SecretService.Keyring` — Freedesktop Secret Service
  - `keyring.backends.kwallet.DBusKeyring` — KDE KWallet
- Also requires an available/recommended backend priority. Null, plaintext, `keyrings.alt`, unapproved third-party and file-based backends are rejected.
- No environment-variable, SQLite, plaintext-file or automatic fallback is provided.
- Credentials are stored under a fixed service name and exact provider identifier. The store validates values, reads back after a write, supports deletion, and exposes status metadata without exposing the secret.
- The supported credential provider set is OpenAI, Anthropic, Google Gemini, DeepSeek, Groq and Meta. Local Ollama does not require a managed API key here.

### Local interactive CLI

- Added `ai-ecosystem-provider-credential` console command.
- `set <provider>` prompts twice using hidden terminal input; the secret is never a command-line argument and is never echoed.
- `status` reports only configured/not-configured state and the backend identity.
- `delete <provider>` requires typing `DELETE`.
- The CLI never writes credentials into `.env`, logs, GitHub or SQLite.
- Updated `.env.example`, README and deployment instructions to remove legacy provider-key setup directions and document the keyring workflow.

### One-time source-bound credential broker

- Added `src/ai_company/provider_dispatch_executor.py`.
- Before reading a secret, the broker re-runs `ProviderDispatchCoordinator.prepare` against the currently running source-bound agent run. It rechecks assigned identity, registry profile, provider/model/adapter, source SHA, task-contract and model-input digest, privacy classification, consent, token ceilings and provider-policy version.
- It checks the matching owner approval is active, unexpired, financial-classified, exact-target/fingerprint bound and strictly one-shot with its single use already consumed by the VND reservation.
- It checks the exact VND budget reservation remains held, matches the provider/model, scope, currency, amount and source reservation.
- Only after all checks does it retrieve the provider key from the OS keyring.
- It then atomically sets `credential_issued=1` and `credential_issued_at` on the reservation before returning an in-memory `ProviderCredentialLease`. The same reservation cannot retrieve a second credential, including after a restart.
- The credential lease redacts its key in `repr`. The broker never logs or persists the credential.
- If the one-time database marker cannot be committed, the in-memory value is discarded and not returned.
- A credential-issued reservation remains financially reserved. It can only be released after explicit confirmation that no provider request was sent, or settled/marked uncertain after a later adapter has observed a real provider outcome.

### Close the legacy bypass

- The existing `LLMGateway` could previously read provider keys from environment variables and call an OpenAI-compatible endpoint directly, bypassing the new source-bound reservation flow.
- The legacy gateway is now demo-only; non-demo calls are rejected before SDK import/client construction.
- `validate_live_mode_readiness` now fails closed with `governed_provider_dispatch_runtime_not_integrated` for every non-demo startup.
- `get_settings()` no longer reads `OPENAI_API_KEY`, `DEEPSEEK_API_KEY` or `GROQ_API_KEY` from environment/`.env`. Model IDs and role routing remain non-secret configuration.
- Updated the live-mode test expectation to assert this gate remains closed until a real governed provider adapter exists.

## Deliberate non-capabilities

- No provider SDK or HTTP client is constructed by the credential broker.
- No provider request, model inference, API-credit usage or external data transfer occurs.
- A credential being present in the OS keyring does not authorize a model call.
- A successful credential lease is not evidence that a provider request was sent. It is only a one-time transfer of the secret to an authorized local runtime process.
- The keyring boundary is local to the user account/session. It is not automatically mounted or shared with Railway, containers, remote agents or another host.
- Python process memory cannot guarantee zeroization of immutable string values. The broker minimizes exposure: it reads the key only after all gates, returns it once, does not log it and does not persist it.
- The keyring library documents that macOS Keychain entries may be accessible to Python processes using the same executable unless Keychain Access controls are tightened. The local machine/account must be trusted and secured; OS keyring usage is not a substitute for host security.
- The keyring backend security documentation notes that its analysis of Windows Credential Locker, Secret Service and KWallet has not been completed. The project therefore does not claim independent security certification of those OS components.

## Validation

Full-suite Python 3.11/3.12 GitHub Actions validation is pending for this PR. No test pass is claimed until both actual matrix jobs complete successfully.

## Next small stages

1. Implement one real provider adapter—OpenAI is the initial candidate—behind the one-time credential broker and source-bound reserved intent. Use an injected transport in tests and a real network client only in the explicitly governed runtime.
2. Add provider-specific token pricing, metered usage receipts and hard per-day/per-month token and VND caps before first inference.
3. Add supervised executor lifecycle and timeouts; mark unknown provider outcomes uncertain and require explicit reconciliation.
4. Add independent reviewer execution and verified artifact evidence before a run can be accepted as successful.

## Current state

- PR #124 is Draft and stacked on Stage 62 PR #123.
- PRs #113–#124 remain unmerged pending owner review in dependency order.
- `DEMO_MODE=true` remains the only supported application mode.
- No provider account connection, live request, charge, background worker, public deployment, sale, revenue or payout is claimed.

## References

- Python keyring documentation: https://keyring.readthedocs.io/en/latest/
- Python keyring PyPI release: https://pypi.org/project/keyring/
