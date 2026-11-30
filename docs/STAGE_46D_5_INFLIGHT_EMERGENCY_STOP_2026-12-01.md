# Stage 46D.5 — in-flight emergency-stop and graceful-drain semantics

**Date:** 1 December 2026  
**Branch:** `feat/ecosystem-bootstrap-integration`  
**Status:** committed; local focused regression run passed; all four changed file blobs verified from GitHub read-back.

## Scope

This substage distinguishes a normal worker pause from an emergency stop for work that has already been claimed. It also audits managed provider-spend construction paths.

## Normal worker pause: drain, do not cancel

A normal `worker_paused` transition blocks new queue claims and schedule materialization (Stage 46D.3). It does not cancel a handler already in flight. The worker continues renewing its lease while the handler runs, and the handler may finish within its configured task timeout. This avoids turning an ordinary maintenance pause into an ambiguous partial task.

## Emergency stop: cooperative cancellation at heartbeat boundary

`WorkQueue.emergency_stop_requested()` reads the durable emergency latch. Missing, malformed, or unreadable control state is interpreted as an active emergency stop.

`QueueWorker` checks the latch immediately before starting a handler and again at each lease-heartbeat boundary. If the emergency stop is active, it cancels the handler task cooperatively and waits for cancellation to propagate. It does not kill the worker process.

After cancellation, the queue row remains `running` with its lease ownership and expiry intact. The worker does not write a result, mark the task succeeded, or convert an uncertain task into an ordinary failure. While the emergency latch remains set, new claims remain blocked. After the owner clears the emergency latch and explicitly resumes the relevant subsystem, normal lease-expiry recovery can reclaim the item.

The check cadence is bounded by the configured worker heartbeat interval (default 5 seconds). This is a cooperative boundary, not a hard real-time kill switch.

## Ambiguous provider outcomes

If a handler has already claimed a provider dispatch when cancellation arrives, its local async request may be cancelled but the provider may still have received or processed it. The spend reservation therefore remains unresolved; this stage does not fabricate settlement, release the hold, or claim the external request was rolled back. The existing spend-reconciliation path remains responsible for resolving that outcome.

The emergency stop is not a substitute for reconciling ambiguous provider requests before allowing the associated task to be retried.

## Managed provider-construction audit

A source audit of `src/` found two managed `ProviderSpendLedger` construction sites:

- `src/ai_company/api.py`
- `src/ai_company/worker_service.py`

Both pass `enforce_operational_controls=True`. The generic ledger constructor retains its default opt-out for isolated library/test usage; any future managed provider runtime must explicitly enable enforcement and add an entry-point regression test before it is allowed to dispatch.

## Local validation

- `python -m compileall -q src tests/test_worker_emergency_stop.py`: **exit 0**.
- The worker emergency-stop module: **3 passed**.
- Worker emergency-stop + queue + WorkerService + worker-control + ledger/API-control regression modules: **79 passed**.
- The broader provider spend, worker, scheduler, owner-control, queue and API-security regression selection: **321 passed**.

The three new tests verify: emergency-stop cancels a running handler while preserving its lease; ordinary worker pause lets an already-running handler finish successfully; and a missing control-state table cancels active work and keeps subsequent claims fail-closed.

GitHub read-back verified all four source/test blobs against the locally tested files:

| File | Git blob |
|---|---|
| `src/ai_company/operational_controls.py` | `4902c6c5118def850a89d3dc43fd9f8d13419839` |
| `src/ai_company/work_queue.py` | `e30bb3417ff7261a6172c16a35d7e97a48d10c04` |
| `src/ai_company/worker.py` | `821c06813573335ecc35088135c9f81ac532ff96` |
| `tests/test_worker_emergency_stop.py` | `0ab6c84c7fdc10926d7a1802b32c9821829356fa` |

## Remaining validation gaps

Ruff and the Windows plus Python 3.11/3.12 execution matrix remain unverified, consistent with the Stage 46A report. No GitHub Actions run, external model call, paid service, deployment, public post, outreach, or financial transaction was triggered.

## Stage 46D conclusion

The durable control ledger, owner-authenticated API, transactional worker/scheduler gates, transactional spend reservation/dispatch gates, normal-pause draining, and emergency-stop cooperative cancellation are implemented on the integration branch. Publishing remains blocked by default and no publishing adapter or resume endpoint exists. Stage 46D is complete for the currently implemented runtime capabilities; cross-platform matrix validation remains outstanding.

## Next

Proceed to **Stage 47 — durable proposal artifact ledger**. Persist complete structured proposals immutably and bind them to task, prompt, source revision, path manifest and validation hashes. Keep the artifact store local/demo-only until the OS-enforced sandbox in Stage 48 is complete.
