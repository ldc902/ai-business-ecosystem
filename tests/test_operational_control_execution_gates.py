import asyncio
import sqlite3
from datetime import datetime, timezone

import pytest

from ai_company.operational_controls import OperationalControlLedger
from ai_company.scheduler import DurableScheduler
from ai_company.work_queue import WorkQueue
from ai_company.worker_service import WorkerService


NOW = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)


def test_worker_pause_blocks_new_claims_and_resume_allows_the_pending_item(tmp_path):
    database = str(tmp_path / "worker-gate.sqlite3")
    controls = OperationalControlLedger(database)
    queue = WorkQueue(database, enforce_operational_controls=True)
    item = queue.enqueue(
        "system_health_report",
        {},
        idempotency_key="worker-gate:pending",
        max_attempts=1,
        available_at=NOW,
    )

    controls.pause_worker(actor="configured-owner", reason_code="maintenance")
    assert queue.claim_next("worker-paused", now=NOW) is None
    pending = queue.get(item.id)
    assert pending is not None and pending.status == "pending"
    assert pending.attempts == 0

    controls.resume_worker(actor="configured-owner", reason_code="maintenance")
    claimed = queue.claim_next("worker-resumed", now=NOW)
    assert claimed is not None and claimed.id == item.id
    assert claimed.lease_owner == "worker-resumed"


def test_scheduler_pause_is_transactional_and_autonomy_pause_is_scoped(tmp_path):
    database = str(tmp_path / "scheduler-gate.sqlite3")
    controls = OperationalControlLedger(database)
    queue = WorkQueue(database, enforce_operational_controls=True)
    scheduler = DurableScheduler(queue, allowed_task_types=("system_health_report",))
    schedule = scheduler.create_schedule(
        "health_report",
        "system_health_report",
        {},
        interval_seconds=60,
        max_attempts=1,
        start_at=NOW,
        now=NOW,
    )

    controls.pause_worker(actor="configured-owner", reason_code="maintenance")
    assert scheduler.enqueue_due(now=NOW) == []
    paused_schedule = scheduler.list_schedules(limit=10)[0]
    assert paused_schedule.next_run_at == schedule.next_run_at

    controls.resume_worker(actor="configured-owner", reason_code="maintenance")
    controls.pause_autonomy(actor="configured-owner", reason_code="maintenance")
    assert scheduler.enqueue_due(now=NOW) == []

    manual = queue.enqueue(
        "system_health_report",
        {"manual": True},
        idempotency_key="scheduler-gate:manual-work",
        max_attempts=1,
        available_at=NOW,
    )
    # The autonomy flag gates schedules, not otherwise-approved direct queue work.
    direct_claim = queue.claim_next("manual-worker", now=NOW)
    assert direct_claim is not None and direct_claim.id == manual.id

    controls.resume_autonomy(actor="configured-owner", reason_code="maintenance")
    scheduled = scheduler.enqueue_due(now=NOW)
    assert len(scheduled) == 1
    assert scheduled[0].schedule_id == "health_report"


def test_emergency_stop_blocks_claims_and_missing_control_state_fails_closed(tmp_path):
    database = str(tmp_path / "emergency-gate.sqlite3")
    controls = OperationalControlLedger(database)
    queue = WorkQueue(database, enforce_operational_controls=True)
    item = queue.enqueue(
        "system_health_report",
        {},
        idempotency_key="emergency-gate:pending",
        max_attempts=1,
        available_at=NOW,
    )

    controls.emergency_stop(actor="configured-owner", reason_code="security_incident")
    assert queue.claim_next("emergency-stopped-worker", now=NOW) is None
    pending = queue.get(item.id)
    assert pending is not None and pending.status == "pending"

    with sqlite3.connect(database) as connection:
        connection.execute("DROP TABLE operational_control_state")

    with pytest.raises(RuntimeError, match="fail closed"):
        queue.claim_next("worker-with-missing-controls", now=NOW)
    pending = queue.get(item.id)
    assert pending is not None and pending.status == "pending"


def test_worker_service_keeps_health_alive_but_does_not_claim_when_paused(tmp_path):
    database = str(tmp_path / "worker-service-gate.sqlite3")
    service = WorkerService(
        database,
        poll_interval=0.05,
        heartbeat_interval=1.0,
        health_interval=1.0,
        scheduler_interval=0.1,
    )
    try:
        queued = service.enqueue_health_report("worker-service-gate:health")
        service.operational_controls.pause_worker(
            actor="configured-owner", reason_code="maintenance"
        )

        async def run_one_poll():
            return await service.run_once()

        results = asyncio.run(run_one_poll())
        pending = service.queue.get(queued.id)
        assert results == [None]
        assert pending is not None and pending.status == "pending"
        assert service.health.last_poll_at is not None
        assert service.health.last_heartbeat_at is not None
        assert service.health.state == "ready"
    finally:
        asyncio.run(service.close())
