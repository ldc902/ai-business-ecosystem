# Stage 46A — local source and test validation

**Date:** 30 November 2026  
**Validated source snapshot:** `feat/ecosystem-bootstrap-integration` at `3c2521d2979de06a8a1dad88ccd6191a68156818`  
**Status:** substantial local validation completed; one database-driver test and lint/target-matrix verification remain blocked by this environment. The local source fixes are preserved as a patch but are not yet applied to the branch tree.

## 1. Source integrity

The user-provided ZIP was extracted and inspected without following unsafe archive paths. Before local edits, six critical files matched GitHub's exact blob SHA values at the validated branch snapshot:

- `src/ai_company/runtime_lock.py`: `897be21addd861f23933dbb6b87c3239631414e1`
- `src/ai_company/worker_service.py`: `2d85a68ba33d19a7c47298ab86edaa784a0ebb07`
- `tests/test_runtime_lock.py`: `126e7160536f6fdad8fcad8a889bb881cc28dd26`
- `docs/IMPLEMENTATION_STAGE_INDEX.md`: `d92b3b105bc3cddf0178c0f1b30020420dd1ce24`
- `docs/STAGE_46B_DATABASE_PROCESS_LOCK_2026-11-30.md`: `203102daa19a018de5973675dc158c7245911c75`
- `pyproject.toml`: `732d5c935ca4eb3340ed63d813842c87e97fd1a4`

The uploaded archive therefore represented the exact integration branch snapshot selected for validation, rather than an unknown/stale worktree.

## 2. Commands and results

Environment: Linux x86_64, Python 3.13.5, pytest 9.0.2.

| Check | Result |
|---|---|
| `python -m compileall -q src tests scripts` | **Exit 0** |
| `python -m pytest --collect-only -q` | **Exit 0; 1,410 tests collected** |
| Test modules run independently | **1,409 passed** |
| `tests/test_database.py` | 13 passed; 1 blocked by missing `psycopg` |
| Ruff check / format | Not run; Ruff is not installed and package-index network access is unavailable |
| Wheel build | **Success; exit 0** |
| Windows locking test | Not run; no Windows runner available |
| GitHub Actions | Not triggered; Actions hard-stop cost control remains in force |

Test modules were run separately because a single long-lived pytest process stalled in late subprocess-based CLI/package checks. Those affected tests passed when run independently. No single-process full-suite pass is claimed.

The one unavailable test is `test_postgresql_url_selects_psycopg_without_opening_a_connection`. It raises `ModuleNotFoundError: No module named 'psycopg'`; the project declares `psycopg[binary]>=3.2,<4.0` as a runtime dependency, but it is absent from this offline execution environment. The other 13 tests in `tests/test_database.py` passed.

The OpenAI-compatible provider module now collects and passes all 36 tests after correcting a parametrized test signature that pytest 9 rejected, and making the fake response distinguish an intentionally missing usage object from its default usage fixture.

The test environment is not the repository's CI matrix: `pyproject.toml` pins pytest to `>=8,<9`, while the available interpreter has pytest 9.0.2 and Python 3.13.5. CI targets Python 3.11 and 3.12. The tests that did run passed under the available environment, but this does not replace the pinned-version matrix.

## 3. Source and fixture fixes preserved in the patch

The patch contains 23 changed files. Main production correction:

- Owner-supplied OpenAI aggregate query-contract errors are now mapped to HTTP 422 before the provider-read phase.
- Provider transport or provider-response validation errors remain HTTP 502.

The related test adjustments align fixtures with current contracts: admin-only spend summaries are inspected through the admin façade; DeepSeek test rate cards include required off-peak values; observation fixtures use valid windows and timestamps; review-sharing tests recognize the specific route-mismatch error; and CLI/provider test fixtures reflect the current response contracts.

The patch also fixes a pytest 9 parametrization issue and the test fake's `None` usage semantics.

**Patch:** [`STAGE_46A_LOCAL_FIXES.patch.gz`](STAGE_46A_LOCAL_FIXES.patch.gz)  
**Uncompressed patch SHA-256:** `13c3dbcda67abbc1311206e8694064ef6fb5a3023d9bd24c299f76edaf3ebd3c`  
**Compressed patch SHA-256:** `ad57435fa5e996678f96832cd0f4ec4f1620dadc3bc7da2cb75c256f514c3bd4`

The zero-context patch was checked with `git apply --check --unidiff-zero` against a clean extraction of the validated source archive; the check exited 0. Apply it with `git apply --unidiff-zero` to the same integration branch snapshot before treating these local edits as branch source. The GitHub branch itself still contains the pre-patch source at the validation snapshot; this report and patch are the durable handoff.

## 4. Package artifact

Built with:

```bash
python -m pip wheel . --no-deps --no-build-isolation --wheel-dir /mnt/data/aib-ecosystem-wheelhouse-final
```

Result: `ai_business_ecosystem-0.3.5-py3-none-any.whl`, 325,427 bytes.

SHA-256: `212e5e9e0c3d9cef70a5698a40d09c2da0d200e38703bd4ec01ea538466fcf04`

The wheel contains both `ai_company/api.py` and `ai_company/runtime_lock.py`. This is a successful packaging build, not a fully dependency-installed production install.

## 5. Remaining verification

1. Apply the patch to the integration branch and commit the source/test changes.
2. Re-run compile, Ruff check/format, and pytest using Python 3.11/3.12 with the project's declared dev/runtime dependencies, including psycopg.
3. Verify the Windows `msvcrt` process-lock path and API lifespan/readiness/shutdown integration.
4. Continue Stage 46C persistence recovery only after the source patch is on the branch and validation is repeated on the exact resulting HEAD.

No live provider requests, external paid calls, spend reservations, GitHub Actions runs, Git pushes from the local checkout, customer outreach, publishing, deployment, or financial activity occurred during this validation.
