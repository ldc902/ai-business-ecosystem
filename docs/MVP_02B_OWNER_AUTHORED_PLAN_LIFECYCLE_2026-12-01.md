# MVP-02B — owner-authored dependency plan lifecycle

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Implementation commit:** `fbfc443842d6f008d99bb219023d2c3954c6837d`  
**Status:** implementation and owner-run Windows/Python 3.12 focused validation complete: **26 passed, 1 non-failing dependency warning, in 3.00 seconds**.

## Scope delivered

MVP-02B extends the durable owner-goal ledger with a bounded, explicitly owner-authored dependency plan:

- `POST /v1/owner/goals/{goal_id}/plan` is protected by the separate owner-admin bearer key.
- Each plan contains 1–20 tasks. Each task has a stable lowercase identifier, title, objective, one allowlisted role (`architect`, `implementer`, `test_engineer`, or `reviewer`), dependency identifiers and 1–10 acceptance criteria.
- The ledger rejects duplicate task IDs, repeated dependencies, self-dependencies, missing dependency references, cycles, invalid roles, malformed fields and plans submitted outside the `planning` state.
- Plan persistence, lifecycle advancement from `planning` to `planned`, and append-only `plan_recorded` event insertion occur in one SQLite transaction.
- The audit event preserves the owner-authored plan, rationale, role assignments, planning provenance, task count and explicit `execution_enabled: false` marker.
- Sensitive-pattern screening is applied to plan rationale, titles, objectives and acceptance criteria before persistence.

## Safety boundary

This is an owner-authored planning record, not an AI-generated plan or real agent dispatch. Role names are workflow assignments only; no corresponding agent is started or claimed to be available. The endpoint does not call a provider, enqueue work, execute code, access a repository, write to GitHub, publish, contact customers or perform financial actions. The plan is stored for review only. Existing worker and proposal-execution gates remain unchanged.

## Focused tests authored

Added coverage for:

- Valid dependency plan persistence, role assignments, lifecycle advancement and audit metadata.
- Missing dependencies, dependency cycles and unapproved roles being rejected without mutation.
- Plan submission being rejected before the goal enters `planning`.
- Owner-admin authentication for the plan endpoint and successful owner review/history retrieval.
- API rejection of cyclic and unapproved-role plans.

**Owner-run execution evidence — integration commit `ffb052ff002834f55f441313b27b43b9b3cf5595`:**

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests\test_owner_goal_ledger.py tests\test_owner_goal_api.py
```

Result: **26 passed, 1 warning, in 3.00 seconds** on Windows. The only warning is the installed Starlette/FastAPI TestClient dependency deprecation for `httpx`; it is non-failing and no dependency change was made. The 26 cases include the original owner-goal intake coverage plus valid plan persistence, allowed role assignments, lifecycle advancement, missing dependencies, cycles, unapproved roles, and owner-admin route behavior.

GitHub Actions and the full repository suite remain unverified.

Run on Windows from the repository root:

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests\test_owner_goal_ledger.py tests\test_owner_goal_api.py
```

The expected selection is the original 19 cases plus 7 new cases (26 total), but the actual result must be taken from the owner's run. The known Starlette/httpx TestClient deprecation may remain.

## Next increment

After the focused test run passes, MVP-02C should add the separate owner-command console path. The owner-admin key must remain isolated from the ordinary app API key, held in page memory only, never written into chat history, local storage, URL parameters or logs, and cleared on disconnect. The console should submit a goal and display its durable plan/status/history without dispatching work.
