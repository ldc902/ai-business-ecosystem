# MVP-02C — isolated owner-command console

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Implementation commit:** `10c1865853398840767c69291063f9b4d81a3446`  
**Regression-test commit:** `514a85e72bcfa74d60451cfb385dc405fb40bde2`  
**Status:** implementation and owner-run focused Windows/Python 3.12 automated validation complete: **31 passed, 1 non-failing dependency warning, in 4.15 seconds**. Manual browser acceptance remains pending.

## Scope delivered

The same-origin operator console now exposes a separate owner-admin unlock/lock panel alongside the existing ordinary application-key connection:

- Owner-admin credential has its own password input and is never copied into the command textarea or transcript.
- Unlock validates the candidate credential by calling the owner-only `GET /v1/owner/goals?limit=50` endpoint. The key enters `state.ownerAdminKey` only after that request succeeds.
- Owner requests use a dedicated `ownerApiRequest` helper. It sets the owner-admin bearer token explicitly and does not reuse `authHeaders`, which continues to use only the ordinary `state.apiKey`.
- The input field is cleared immediately after submission. The owner key is held only in JavaScript page memory: no localStorage, sessionStorage, URL parameter, server-rendered value or transcript entry is used.
- Owner access is cleared by the Lock owner access button, the global Disconnect action, and a page reload (fresh page memory).
- Added commands:
  - `/goal <objective>` — create a durable owner goal, with default priority 50 and a generated idempotency key.
  - `/goals` — list recent durable goals.
  - `/goal-status <uuid>` — inspect one goal and its current plan/status.
  - `/goal-events <uuid>` — inspect its append-only audit history.
- A recent-goal panel renders goal objective/status/priority/identifier using DOM text nodes, not HTML injection.

## Safety boundary

This UI only invokes the existing owner-goal intake, read and audit APIs. The owner-goal creation endpoint still applies the server-side sensitive-pattern screen. Goal submission does not call a model provider, enqueue work, execute code, assign real running agents, publish, contact customers or perform financial actions. The owner-admin credential grants access to the pre-existing owner-admin API surface; this console addition does not create a new server-side privilege or bypass server authentication.

## Regression coverage authored

`tests/test_console.py` now verifies the separate password input/form, distinct owner request helper and bearer header, isolation from the ordinary app-key helper, owner goal commands, explicit memory clearing, and absence of browser storage or `innerHTML` use.

**Owner-run execution evidence — UI source at commit `10bfed14aaa01ee764a214fbb88db23e85ca0960`:**

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests\test_console.py tests\test_owner_goal_ledger.py tests\test_owner_goal_api.py
```

Result: **31 passed, 1 warning, in 4.15 seconds** on Windows. The only warning is the existing non-failing Starlette/httpx TestClient dependency deprecation. The owner downloaded the console HTML, JavaScript, CSS and console test file from the implementation commit before running the combined selection.

**Manual browser acceptance — partially verified by the owner:** the local API started successfully under Uvicorn with `PYTHONPATH` pointing at `src`; `/console`, its CSS/JS, runtime status and agent list returned HTTP 200. The owner-admin key was accepted by `GET /v1/owner/goals?limit=50`. The owner submitted a test goal through `/goal` and received goal ID `e421608d-8a56-4e71-98e9-b4db96723924` in `received` state. The owner then retrieved its audit history with `/goal-events`; the API returned one `goal_received` event at sequence 1, actor `local-owner`, priority 50, and zero constraints. This confirms goal creation and audit-history retrieval in the local browser session. The owner also clicked **Lock owner access** and observed the exact confirmation: `Owner access is locked. The owner-admin key has been cleared from page memory.` The owner then clicked global **Disconnect** and observed: `Disconnected. The application API key has been cleared from page memory.` The implementation calls the owner-lock routine from Disconnect, clearing the owner-admin key too; the owner reported the UI confirmation. Credential values were not shared.

The owner subsequently re-unlocked owner access and completed both read-only checks: `/goals` returned `count: 1` with the exact previously created goal; `/goal-status e421608d-8a56-4e71-98e9-b4db96723924` returned that same goal in `received` status. The returned objective, priority 50, creator `local-owner`, timestamps and ID matched the creation result.

**Browser acceptance: complete.** Observed paths: owner unlock, goal create, goal list, goal status, goal audit history, explicit owner lock, and global disconnect. The owner-admin credential was never shared in chat.

Run on Windows from the repository root after downloading the four updated files:

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests\test_console.py tests\test_owner_goal_ledger.py tests\test_owner_goal_api.py
```

Automated focused validation passed as described above. Also check the served console in a browser: unlock with the configured owner-admin key, create a goal with `/goal ...`, list it, inspect its UUID/status/history, lock owner access, and confirm the ordinary app-key connection remains separate. Do not paste either key into chat.

## Next increment

After focused tests and the manual browser walkthrough, record MVP-02C validation. Then plan MVP-03 provider collaboration as a distinct owner-approved stage; real provider calls, cross-provider collaboration, spend and data-sharing remain gated.
