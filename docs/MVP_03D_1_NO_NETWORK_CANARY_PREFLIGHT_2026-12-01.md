# MVP-03D.1 — owner-only no-network OpenAI canary preflight

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Status:** implementation committed; pinned owner-run Windows/Python validation pending.  
**Predecessor:** MVP-03C authenticated local messaging is owner-validated through recipient acknowledgement: **90 passed, 1 non-failing Starlette/httpx TestClient deprecation warning in 18.09 seconds**.

## Scope implemented

MVP-03D.1 adds a read-only preflight for a future, single-call OpenAI connectivity canary. It does not implement or enable the provider call itself.

### Endpoint

`GET /v1/owner/providers/openai-canary/preview`

The route requires the existing separate owner-admin bearer credential. It is uncached and returns the exact fixed prompt pair, task identifier, bounded output token ceiling, UTF-8 payload byte count, and SHA-256 payload fingerprint. The prompt contains no owner data, customer data, repository content, or credentials.

### Preflight checks

The pure helper `src/ai_company/provider_canary.py` evaluates local configuration and local SQLite metadata only:

- OpenAI adapter and configured model presence.
- Credential presence as a boolean only; the key value is never returned.
- Exact official OpenAI HTTPS endpoint.
- Exactly one current, non-revoked, reviewed rate card for that exact model, including an official OpenAI pricing-source domain.
- All 11 required global, project, provider, model and task spend-limit scopes, with positive configured values.
- No unresolved provider-spend reservations.
- Exactly one current, usable data-sharing grant matching the fixed task ID, OpenAI, exact model, exact payload hash, byte ceiling and remaining-use count.
- Owner attestations for provider billing limits and data-sharing/retention review.
- A separate `PROVIDER_CONNECTIVITY_CANARY_ENABLED` feature flag.

The preflight reports whether the configuration is ready for owner review. It explicitly says that available budget is rechecked transactionally by the spend ledger before any future reservation; a local preview cannot guarantee that budget will still be available at execution time.

### Default-off and execution boundary

- `PROVIDER_CONNECTIVITY_CANARY_ENABLED=false` is the default in `Settings` and is documented in `.env.example`.
- `DEMO_MODE` remains unchanged.
- The normal business-council live-mode lock remains unchanged.
- No canary execution endpoint exists in this increment.
- The response always reports `provider_calls_enabled=false`, `network_probe_performed=false`, `execution_implemented=false`, and `execution_available=false`, even if all prerequisites and the separate flag are configured.
- The preview creates no spend reservation, does not consume or mutate a data-sharing grant, makes no provider request, and does not enqueue work.

## Source and tests

- `src/ai_company/provider_canary.py` — pure no-network preflight and fixed prompt contract.
- `src/ai_company/config.py` — dedicated default-off setting.
- `src/ai_company/api.py` — owner-only, uncached preview endpoint.
- `.env.example` — documents the false default.
- `tests/test_provider_canary_preflight.py` — tests fixed payload fingerprint, default-off behavior, exact rate-card/endpoint/credential requirements, required spend scopes, unresolved reservations, exact data grants, duplicate/expired/mismatched grants, owner-only API access, cache headers, and no provider calls.
- `scripts/validate_mvp_03d_1.ps1` — Windows PowerShell validator for the focused preflight, provider-readiness, configuration-security and data-sharing regression tests.

The validation helper pins its eight downloaded source/test files to commit `1410bb2dc80413402e2aabd7fc4ef2d64841cafb`, the source tree immediately before the helper commit.

## Validation status

- GitHub source read-back and branch status have been inspected.
- New helper and test files contain no lines over the repository's configured 100-character Ruff line length. Existing long lines in `api.py` and `config.py` predate this increment.
- **No local pytest or Ruff result is claimed.** This environment cannot run the owner's Windows `.venv`; the owner-run validator is the acceptance gate.
- Exact focused test output is pending.

To run from the project root in PowerShell:

```powershell
Invoke-WebRequest `
  "https://raw.githubusercontent.com/ldc902/ai-business-ecosystem/703b4a64ab345c12a70e9fedbf7db01e38917075/scripts/validate_mvp_03d_1.ps1" `
  -OutFile ".\\scripts\\validate_mvp_03d_1.ps1"

& .\\scripts\\validate_mvp_03d_1.ps1
```

The validator was committed at `703b4a64ab345c12a70e9fedbf7db01e38917075`; it downloads the exact eight-file source/test set from `1410bb2dc80413402e2aabd7fc4ef2d64841cafb`. The script backs up each local file it replaces under the Windows temporary directory and supports both Git clones and ZIP-extracted project folders.

## Next step

Run the pinned focused validator. If it passes, record the exact count/time/warning in this report and stage index. Then continue to MVP-03D.2: an isolated OpenAI one-call canary implementation using the existing spend reservation, exact-payload permission, single-dispatch and usage-settlement controls, with fake transport tests only. No real provider call is authorized by MVP-03D.1.
