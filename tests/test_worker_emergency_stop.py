from __future__ import annotations

import asyncio
import sqlite3

import pytest

from ai_company.operational_controls import OperationalControlLedger
from ai_company.worker import HandlerRegistry, QueueWorker
from ai_company.work_queue import WorkQueue


def _worker(queue, handler, worker_id):
    registry = HandlerRegistry()
    registry.register("unit_internal_task", handler)
    return QueueWorker(
        queue,
        registry,
        worker_id,
        lease_seconds=3,
        heartbeat_interval=0.03,
        task_timeout_seconds=2,
    )


def test_emergency_stop_cancels_inflight_handler_and_preserves_lease(tmp_path):
    async def scenario():
        database = str(tmp_path / "emergency-stop.sqlite3")
        controls = OperationalControlLedger(database)
        queue = WorkQueue(database, enforce_operational_controls=True)
        queued = queue.enqueue(
            "unit_internal_task", {},
            idempotency_key="worker-emergency:cancel-inflight", max_attempts=3,
        )
        started, cancelled, never = asyncio.Event(), asyncio.Event(), asyncio.Event()

        async def handler(_item):
            started.set()
            try:
                await never.wait()
            except asyncio.CancelledError:
                cancelled.set()
                raise
            return {"unexpected": "completed"}

        worker = _worker(queue, handler, "emergency-worker")
        task = asyncio.create_task(worker.run_once())
        await asyncio.wait_for(started.wait(), timeout=1)
        controls.emergency_stop(actor="configured-owner", reason_code="security_incident")
        result = await asyncio.wait_for(task, timeout=1)

        assert cancelled.is_set()
        assert result is not None and result.id == queued.id
        assert result.status == "running"
        assert result.lease_owner == "emergency-worker"
        assert result.result is None
        assert queue.claim_next("second-worker") is None

    asyncio.run(scenario())


def test_worker_pause_drains_inflight_handler_without_cancelling(tmp_path):
    async def scenario():
        database = str(tmp_path / "worker-pause-drain.sqlite3")
        controls = OperationalControlLedger(database)
        queue = WorkQueue(database, enforce_operational_controls=True)
        queued = queue.enqueue(
            "unit_internal_task", {},
            idempotency_key="worker-pause:drain-inflight", max_attempts=1,
        )
        started, release, cancelled = asyncio.Event(), asyncio.Event(), asyncio.Event()

        async def handler(_item):
            started.set()
            try:
                await release.wait()
            except asyncio.CancelledError:
                cancelled.set()
                raise
            return {"status": "drained"}

        worker = _worker(queue, handler, "drain-worker")
        task = asyncio.create_task(worker.run_once())
        await asyncio.wait_for(started.wait(), timeout=1)
        controls.pause_worker(actor="configured-owner", reason_code="maintenance")
        await asyncio.sleep(0.08)
        assert not task.done() and not cancelled.is_set()

        release.set()
        result = await asyncio.wait_for(task, timeout=1)
        assert result is not None and result.id == queued.id
        assert result.status == "succeeded"
        assert result.result == {"status": "drained"}
        assert not cancelled.is_set()
        assert queue.claim_next("second-worker") is None

    asyncio.run(scenario())


def test_missing_control_state_cancels_inflight_and_fails_closed(tmp_path):
    async def scenario():
        database = str(tmp_path / "missing-control.sqlite3")
        OperationalControlLedger(database)
        queue = WorkQueue(database, enforce_operational_controls=True)
        queued = queue.enqueue(
            "unit_internal_task", {},
            idempotency_key="worker-emergency:missing-control", max_attempts=3,
        )
        started, cancelled, never = asyncio.Event(), asyncio.Event(), asyncio.Event()

        async def handler(_item):
            started.set()
            try:
                await never.wait()
            except asyncio.CancelledError:
                cancelled.set()
                raise
            return {"unexpected": "completed"}

        worker = _worker(queue, handler, "missing-control-worker")
        task = asyncio.create_task(worker.run_once())
        await asyncio.wait_for(started.wait(), timeout=1)
        with sqlite3.connect(database) as connection:
            connection.execute("DROP TABLE operational_control_state")

        result = await asyncio.wait_for(task, timeout=1)
        assert cancelled.is_set()
        assert result is not None and result.id == queued.id
        assert result.status == "running"
        with pytest.raises(RuntimeError, match="fail closed"):
            queue.claim_next("after-control-loss")

    asyncio.run(scenario())
