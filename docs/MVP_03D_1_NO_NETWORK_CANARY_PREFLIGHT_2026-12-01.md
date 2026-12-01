# MVP-03D.1 — owner-only no-network OpenAI canary preflight

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Status:** implementation committed and owner-validated on Windows/Python 3.12: 43 passed, 1 non-failing Starlette/httpx deprecation warning, 3.01 seconds.  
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

The validation helper pins its eight downloaded source/test files to commit `d9388cd828f251eaa5f2c58f36d1f6d1a38d18c0`, which contains the corrected test fixture. The helper itself is updated in commit `32d21c3919c7856cf05f40fe26b4a37c40095aac`.

## Validation status

- GitHub source read-back and branch status have been inspected.
- New helper and test files contain no lines over the repository's configured 100-character Ruff line length. Existing long lines in `api.py` and `config.py` predate this increment.
- **First owner-run attempt (1 Dec 2026): 42 passed, 1 failed in 3.85 seconds**, with one non-failing Starlette/httpx TestClient deprecation warning. The single failure occurred before the preflight assertion: the `rate_card` test helper unconditionally called `.isoformat()` on the deliberately malformed string `"not-a-time"`. This was a test-fixture construction defect, not evidence of a production preflight failure.
- Corrected `tests/test_provider_canary_preflight.py` so the helper preserves an explicitly supplied string and still ISO-formats datetime inputs. The corrected test source is committed at `d9388cd828f251eaa5f2c58f36d1f6d1a38d18c0`.
- Updated the PowerShell validator to pin that corrected source; validator commit: `32d21c3919c7856cf05f40fe26b4a37c40095aac`.
- **Corrected owner rerun (1 Dec 2026): 43 passed, 0 failed, 1 non-failing Starlette/httpx TestClient deprecation warning in 3.01 seconds.** The PowerShell validator downloaded all eight pinned files successfully and ran the focused suite from the owner's Windows `.venv`.
- The earlier 42-passed/1-failed run was caused by the malformed-timestamp test fixture calling `.isoformat()` on a string before the production preflight assertion. The fixture correction resolved it; the final 43-test run is green.
- The validator output explicitly confirms that no live provider call was part of this selection. No provider connectivity or paid usage is claimed.

To run from the project root in PowerShell:

```powershell
Invoke-WebRequest `
  "https://raw.githubusercontent.com/ldc902/ai-business-ecosystem/32d21c3919c7856cf05f40fe26b4a37c40095aac/scripts/validate_mvp_03d_1.ps1" `
  -OutFile ".\scripts\validate_mvp_03d_1.ps1"

& .\scripts\validate_mvp_03d_1.ps1
```

The corrected validator was committed at `32d21c3919c7856cf05f40fe26b4a37c40095aac`; it downloads the exact eight-file source/test set from `d9388cd828f251eaa5f2c58f36d1f6d1a38d18c0`. The script backs up each local file it replaces under the Windows temporary directory and supports both Git clones and ZIP-extracted project folders.

## Next step

MVP-03D.1 is closed. Continue to MVP-03D.2: implement an isolated owner-only OpenAI canary execution path using the existing spend reservation, exact-payload permission, single-dispatch, and usage-settlement controls. All implementation tests must use a fake provider transport. Keep the canary execution feature flag default-off, keep the global business-council live-mode lock closed, and do not make a live provider request without a separate explicit owner approval.
