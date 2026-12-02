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

## Final credential handoff invariant

The broker does not rely solely on a sequence of independent preliminary reads. After it reads the credential into process memory, `claim_credential_for_dispatch` takes a SQLite `BEGIN IMMEDIATE` write transaction and independently rechecks:

- source-bound run is still `running` and matches the reserved run/correlation/source/contract identity;
- assigned agent is still enabled and its registry version/role/provider/model/adapter matches;
- exact provider policy version is still enabled and still permits that model, agent, data class and token budget;
- exact financial approval is still active, unexpired, single-use with use count one, correct target/fingerprint and adequate VND cap;
- linked budget reservation remains reserved and matches the exact idempotency key, approval, action, target, scope, request hash, VND amount and currency.

Only within that same transaction is the one-time marker committed. Database triggers prevent resetting it, changing its timestamp after issue, changing the provider policy version or altering source identity. If any recheck fails, the broker discards the in-memory credential and returns no lease.

## Deliberate non-capabilities

- No provider SDK or HTTP client is constructed by the credential broker.
- No provider request, model inference, API-credit usage or external data transfer occurs.
- A credential being present in the OS keyring does not authorize a model call.
- A successful credential lease is not evidence that a provider request was sent. It is only a one-time transfer of the secret to an authorized local runtime process.
- The keyring boundary is local to the user account/session. It is not automatically mounted or shared with Railway, containers, remote agents or another host.
- Python process memory cannot guarantee zeroization of immutable string values. The broker minimizes exposure: it reads the key only after all gates, returns it once, does not log it and does not persist it.
- The keyring library documents that macOS Keychain entries may be accessible to Python processes using the same executable unless Keychain Access controls are tightened. The local machine/account must be trusted and secured; OS keyring usage is not a substitute for host security.
- The keyring backend security documentation notes that its analysis of Windows Credential Locker, Secret Service and KWallet has not been completed. The project therefore does not claim independent security certification of those OS components.

## Validation — exact tested PR head

Validated source/test head: `cf0b1a5681f2196c4f24c27a1bd176daa93f6155`.

- GitHub Actions [run 46832621395](https://github.com/ldc902/ai-business-ecosystem/actions/runs/46832621395) completed successfully.
- Python 3.11: **815 passed**, 1 non-failing Starlette/httpx TestClient deprecation warning.
- Python 3.12: **815 passed**, 1 non-failing Starlette/httpx TestClient deprecation warning.
- Both matrix jobs completed dependency installation, `python -m compileall -q src tests`, and the full `pytest -q` suite.
- Tests verify the credential broker accepts only `KeyringSecretStore`, rejects an echoing terminal, rejects an ungoverned legacy live gateway, and rechecks current run/profile/policy/one-shot approval/VND reservation in the same SQLite write transaction as the permanent credential-issued marker.
- The migration test verifies old reservations remain source-unbound and cannot claim credentials because their policy version is zero; source metadata, policy version and the credential-issued marker are protected against reset/tampering.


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
