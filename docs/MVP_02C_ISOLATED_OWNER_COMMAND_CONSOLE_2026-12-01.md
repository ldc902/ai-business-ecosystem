# MVP-02C — isolated owner-command console

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Implementation commit:** `10c1865853398840767c69291063f9b4d81a3446`  
**Regression-test commit:** `514a85e72bcfa74d60451cfb385dc405fb40bde2`  
**Status:** console implementation and static regression coverage committed; owner-run validation pending.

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

**Not yet executed:** the updated console tests have not yet been run against this commit by the owner. The existing owner-goal test results remain 26 passed on the prior validated implementation. This UI commit does not alter their API or ledger source.

Run on Windows from the repository root after downloading the four updated files:

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests\test_console.py tests\test_owner_goal_ledger.py tests\test_owner_goal_api.py
```

Expected focused selection: 31 cases (5 console tests + 26 owner-goal tests). This is an expected count, not a recorded result. Also check the served console in a browser: unlock with the configured owner-admin key, create a goal with `/goal ...`, list it, inspect its UUID/status/history, lock owner access, and confirm the ordinary app-key connection remains separate. Do not paste either key into chat.

## Next increment

After focused tests and the manual browser walkthrough, record MVP-02C validation. Then plan MVP-03 provider collaboration as a distinct owner-approved stage; real provider calls, cross-provider collaboration, spend and data-sharing remain gated.
