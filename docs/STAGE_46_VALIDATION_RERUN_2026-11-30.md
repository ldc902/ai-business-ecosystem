# Stage 46 — local validation rerun and integration handoff

**Date:** 30 November 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Current documentation HEAD before this report:** `3458bab3290dfafeac15957b3a39bb025fcbab1d`  
**Validated source/test snapshot:** `3c2521d2979de06a8a1dad88ccd6191a68156818`  
**Status:** local compile, package build, and module-isolated validation are substantially complete. The source/test patches remain separate from branch source.

## 1. Source snapshot and branch reconciliation

The user-uploaded ZIP contains the source/test snapshot previously recorded in Stage 46A. GitHub comparison shows that the later commits between that snapshot and the current branch HEAD changed documentation and patch artifacts only; no source or test paths changed in those three commits.

The local validation copy was built from the ZIP's nested project root, not the pre-existing outer workspace directory. Six critical file blob hashes were also confirmed in the original Stage 46A report.

The local validation copy contains the separate Stage 46A and Stage 46C edits. Those edits have **not** been committed to the integration branch. The branch still carries the pre-patch source/test snapshot; the two patch artifacts remain the durable application handoff.

## 2. Final local command results

Environment: Linux x86_64, Python 3.13.5, pytest 9.0.2.

| Check | Result |
|---|---|
| `python -m compileall -q src tests scripts` | **Exit 0** |
| `python -m pytest --collect-only -q` | **Exit 0; 1,412 tests collected** |
| Module-isolated test execution | **1,411 passed; one environment-blocked test** |
| `tests/test_database.py` | 13 passed; 1 blocked by missing `psycopg` |
| Stage 46C focused backup/queue/portfolio/worker modules | **96 passed** |
| Portfolio/runtime focused modules after local fixes | **65 passed** |
| Provider spend ledger | **137 passed** |
| Runtime lock regression tests | **3 passed** |
| Embedded worker lifespan tests | **4 passed** |
| OpenAI-compatible provider tests | **36 passed** |
| Ruff check / format | Not run; Ruff is absent and package-index DNS resolution failed |
| Python 3.11/3.12 matrix | Not run in this environment |
| Windows `msvcrt` lock path | Not run |
| GitHub Actions | Not triggered; keep the included-compute hard stop intact |

The module-isolated sequence was used because running all CLI/subprocess tests in one long-lived pytest process can exceed the execution window. **No single-process full-suite pass is claimed.**

The remaining database test is `test_postgresql_url_selects_psycopg_without_opening_a_connection`. It fails only because `psycopg` is not installed in this offline runtime. A bounded installation attempt failed at package-index DNS resolution. The project declares `psycopg[binary]>=3.2,<4.0` as a runtime dependency.

The installed pytest 9.0.2 is also outside the project's declared `pytest>=8,<9` development range. Python 3.13.5 is not the repository CI matrix, which targets 3.11 and 3.12.

## 3. Package artifact

Built locally with:

```bash
python -m pip wheel . --no-deps --no-build-isolation --wheel-dir /mnt/data/aib-wheelhouse-final
```

- Wheel: `ai_business_ecosystem-0.3.5-py3-none-any.whl`
- Size: 325,427 bytes
- SHA-256: `654887110e4ce72550f6d31feaf9f08bed81b0c51254814f6d`

This is a successful wheel build, not a fully dependency-installed production install.

## 4. Confirmed corrections in the local validation copy

The local Stage 46A patch aligns test fixtures with implemented contracts and fixes the OpenAI aggregate API's exception boundary:

- Caller-supplied aggregate query-contract errors map to HTTP 422 before provider I/O.
- Provider transport and response-validation errors remain HTTP 502.
- Spend summaries are read through the privileged admin façade.
- DeepSeek rate-card fixtures provide required peak/off-peak rates.
- Observation timestamps/windows and immutable-store tests match the journal schema.
- Review-sharing tests accept the specific route-mismatch failure.
- The provider fake distinguishes an omitted default usage fixture from explicit `usage=None`.
- The parametrized provider test no longer declares defaults for pytest-injected parameters.
- Other fixture expectations were aligned with strict path, pricing, and provider-dispatch contracts.

The Stage 46A patch and its SHA-256 checksums are recorded in [the Stage 46A report](STAGE_46A_LOCAL_VALIDATION_2026-11-30.md). The two Stage 46C recovery tests and their patch checksum are recorded in [the Stage 46C report](STAGE_46C_PERSISTENCE_RECOVERY_2026-11-30.md).

## 5. Next actions

1. Apply Stage 46A's 23-file patch to the integration branch.
2. Apply Stage 46C's two-test patch after Stage 46A.
3. Re-run compile, focused modules and the full module-isolated inventory against the resulting exact branch HEAD.
4. Run Ruff and the project's declared dependency set when package access is available; run Python 3.11/3.12 checks after the owner verifies the GitHub Actions reset.
5. Verify Windows locking and cross-platform API lifespan/readiness/shutdown behavior.
6. Continue Stage 46D operator controls only after the source patch is on the branch and validated.

No provider request, model spend, paid CI run, production deployment, customer outreach, public publishing, or financial action occurred during this validation.
