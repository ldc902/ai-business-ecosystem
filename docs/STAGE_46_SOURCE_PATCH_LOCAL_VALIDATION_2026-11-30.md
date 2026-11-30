# Stage 46 — exact-source patch application and local validation

**Date:** 30 November 2026  
**Source snapshot:** integration-branch ZIP verified against the Stage 46A source report  
**Local environment:** Linux x86_64, Python 3.13.5, pytest 9.0.2  
**Status:** both saved patches apply cleanly and their affected tests were executed locally. The resulting source/test changes are not yet committed to the GitHub branch.

## Source and patch integrity

The archive `ai-business-ecosystem-feat-ecosystem-bootstrap-integration.zip` was recovered from the owner-accessible file library and extracted into a clean validation directory. The following source blob hashes matched the recorded Stage 46A hashes: `runtime_lock.py`, `worker_service.py`, `test_runtime_lock.py`, `pyproject.toml`, plus the index and Stage 46B report.

The saved patches were fetched from the integration branch and verified before application:

| Patch | Compressed SHA-256 | Uncompressed SHA-256 |
|---|---|---|
| Stage 46A local fixes | `ad57435fa5e996678f96832cd0f4ec4f1620dadc3bc7da2cb75c256f514c3bd4` | `13c3dbcda67abbc1311206e8694064ef6fb5a3023d9bd24c299f76edaf3ebd3c` |
| Stage 46C persistence recovery | `389c0aecfcc5e7a42a965d5ae9c761da09966bf9a7adb42134f8426c06de64ac` | `a2912b68977cb7777e74466df89579159aa496be0ba0b3308b3166cae0b3eb6f` |

Both `git apply --check` operations exited 0 on the clean archive copy. The Stage 46A patch was applied with `--unidiff-zero`; Stage 46C was applied second. The working diff contains 25 files: one production API file and 24 test files.

## Executed checks

- `python -m compileall -q src tests scripts`: **exit 0**.
- `python -m pytest --collect-only -q`: **exit 0; 1,412 tests collected**.
- Stage 46C persistence/queue/portfolio/worker focused modules: **96 passed** across the recovery, registry, worker, and worker-service modules.
- Portfolio API + registry + runtime-lock group: **29 passed**.
- Embedded worker lifespan: **4 passed**.
- Provider spend ledger/guard/admin group: **195 passed**.
- OpenAI-compatible provider adapter: **36 passed**.
- API/config security: **48 passed**.
- Provider observations + aggregate reader + transport: **170 passed**.
- Data-sharing and review-sharing: **29 passed**.
- Gateway spend guard + console cost schema + Groq metrics: **106 passed**.
- Creative pack: **26 passed**.
- Development contracts + evaluation runner: **36 passed**.
- Development orchestrator + preview API: **17 passed**.
- Model council + provider spend admin API: **55 passed**.
- A direct rerun of `tests/test_provider_spend_admin_api.py`: **32 passed**.

The focused groups overlap; their counts must not be added into one total. Every test module changed by these two patches was covered by at least one of the focused runs above.

### Environment-limited check

`tests/test_database.py`: **13 passed, 1 failed**. The sole failure is `test_postgresql_url_selects_psycopg_without_opening_a_connection`, because this runtime does not have the declared dependency `psycopg[binary]>=3.2,<4.0` installed. No database connection was attempted by the test.

### Packaging and remaining validation

- `python -m pip wheel . --no-deps --no-build-isolation`: **exit 0**.
- Wheel: `ai_business_ecosystem-0.3.5-py3-none-any.whl`, 325,427 bytes.
- SHA-256: `427b88ebf781169efea3cb0321c7535270f330dc2af3cb0c6d9eb57303ff6533`.
- Ruff: not run; Ruff is not installed and package-index network access is unavailable.
- Python 3.11/3.12 matrix and Windows `msvcrt` lock path: not run here.
- No one-process full-suite pass is claimed.

## Exact integration boundary

The applied code and tests above live only in the local validation copy. The GitHub integration branch still contains the pre-patch source/test versions; the compressed patches and reports remain committed as a reproducible handoff. The integration branch is two documentation commits ahead of the pre-Stage-46D checkpoint, with no source commits from this validation pass.

PR #101 and PR #111 remain Draft and unmerged. `main` remains untouched. No GitHub Actions run, provider request, paid service, production deployment, public publication, outreach, or financial transaction was triggered.

## Next

1. Transfer the validated 25-file source/test diff into the integration branch as one atomic tree commit, after rechecking the branch head.
2. Re-run the focused suites against that exact commit.
3. Resolve the optional local environment blockers (psycopg, Ruff, Python 3.11/3.12, Windows) without changing the zero-paid-CI policy.
4. Resume the Stage 46D implementation only after the source patch is on the branch.


## Addendum — integration branch read-back (30 November 2026)

The source/test patch set described above is now committed to the integration branch. The earlier statement that it was local-only is superseded by this addendum.

The production correction and all 24 test-file changes were committed in small, fast-forward commits. GitHub read-back verified every changed file's blob SHA against the local validated working tree: **25/25 exact matches**. The final patch-integration commit is `ea1659393f93d9afdea98d651d2c4f53ce3e0bb6`; the branch compared identical to that commit immediately after the write (zero ahead, zero behind).

Focused checks reported above were run against the same source and test contents, now confirmed byte-for-byte on GitHub. This includes the direct 32-test provider-spend-admin API rerun. Compilation, test collection, focused module tests and wheel build passed as recorded. The missing `psycopg` driver test, unavailable Ruff, and unrun Python 3.11/3.12 and Windows matrix remain explicit gaps; no full single-process suite pass is claimed.

The integration branch remains separate from `main`. PR #101 and PR #111 remain open, Draft, and unmerged. No CI job or paid service was triggered.
