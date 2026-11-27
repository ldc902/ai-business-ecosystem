import asyncio
import json
from datetime import datetime

import pytest

from ai_company.scheduler import ScheduleConflict
from ai_company.worker_service import WorkerService


def test_worker_service_executes_only_internal_health_reports(tmp_path):
    service = WorkerService(
        str(tmp_path / "queue.sqlite3"),
        worker_count=1,
        lease_seconds=3,
        heartbeat_interval=0.2,
        poll_interval=0.05,
        task_timeout_seconds=2,
        health_interval=1,
    )
    report = service.enqueue_health_report("service:health:001")
    unrelated = service.queue.enqueue(
        "publish_post",
        {"body": "must never be registered"},
        idempotency_key="service:external:001",
    )

    results = asyncio.run(service.run_once())
    assert results[0] is not None
    assert results[0].id == report.id
    assert results[0].status == "succeeded"
    assert results[0].result["registered_task_types"] == ["system_health_report"]
    assert results[0].result["queue"]["running"] == 1
    assert service.queue.get(unrelated.id).status == "pending"
    assert service.queue.get(unrelated.id).attempts == 0


def test_health_snapshot_contains_aggregate_metadata_only(tmp_path):
    service = WorkerService(str(tmp_path / "queue.sqlite3"))
    report = service.enqueue_health_report("service:health:metadata")
    snapshot = service.health_snapshot()

    assert snapshot["state"] == "starting"
    assert snapshot["worker_count"] == 1
    assert snapshot["registered_task_types"] == ["system_health_report"]
    assert snapshot["queue"]["pending"] == 1
    assert snapshot["scheduler_error_count"] == 0
    assert snapshot["scheduled_occurrences_enqueued"] == 0
    serialized = json.dumps(snapshot)
    assert "payload" not in serialized
    assert report.id not in serialized


def test_worker_service_starts_and_stops_gracefully(tmp_path):
    service = WorkerService(
        str(tmp_path / "queue.sqlite3"),
        worker_count=2,
        lease_seconds=3,
        heartbeat_interval=0.2,
        poll_interval=0.05,
        task_timeout_seconds=2,
        health_interval=1,
        scheduler_interval=0.1,
    )
    queued = service.enqueue_health_report("service:health:shutdown")

    async def scenario():
        stop_event = asyncio.Event()
        running = asyncio.create_task(service.run_forever(stop_event))
        for _ in range(100):
            item = service.queue.get(queued.id)
            if item is not None and item.status == "succeeded":
                break
            await asyncio.sleep(0.01)
        else:
            raise AssertionError("Health report did not complete.")
        stop_event.set()
        await asyncio.wait_for(running, timeout=2)

    asyncio.run(scenario())
    saved = service.queue.get(queued.id)
    assert saved is not None and saved.status == "succeeded"
    assert service.health.state == "stopped"
    assert service.health.started_at is not None
    assert service.health.last_heartbeat_at is not None
    assert service.health.last_scheduler_tick_at is not None


def test_worker_service_does_not_claim_tasks_outside_its_allowlist(tmp_path):
    service = WorkerService(str(tmp_path / "queue.sqlite3"))
    unsupported = service.queue.enqueue(
        "future_market_research",
        {"topic": "untrusted input"},
        idempotency_key="service:unsupported",
    )

    results = asyncio.run(service.run_once())
    assert results == [None]
    saved = service.queue.get(unsupported.id)
    assert saved is not None
    assert saved.status == "pending"
    assert saved.attempts == 0


def test_worker_service_registers_one_persistent_internal_schedule(tmp_path):
    database = str(tmp_path / "queue.sqlite3")
    first = WorkerService(database)
    first_job = first.scheduler.get_schedule("service_health_report")

    second = WorkerService(database)
    second_job = second.scheduler.get_schedule("service_health_report")

    assert first_job is not None
    assert first_job.task_type == "system_health_report"
    assert first_job.payload == {}
    assert first_job.interval_seconds == 900
    assert first_job.max_attempts == 1
    assert second_job == first_job
    assert len(second.scheduler.list_schedules()) == 1
    with pytest.raises(ValueError, match="allowlist"):
        second.scheduler.create_schedule(
            "public-outreach",
            "publish_post",
            {"body": "not allowed"},
            interval_seconds=900,
        )


def test_worker_service_processes_a_due_scheduled_occurrence(tmp_path):
    service = WorkerService(str(tmp_path / "queue.sqlite3"))
    schedule = service.scheduler.get_schedule("service_health_report")
    assert schedule is not None
    due_at = datetime.fromisoformat(schedule.next_run_at)
    occurrences = service.scheduler.enqueue_due(now=due_at)

    assert len(occurrences) == 1
    result = asyncio.run(service.run_once())
    assert result[0] is not None
    assert result[0].id == occurrences[0].work_id
    assert result[0].status == "succeeded"
    assert result[0].result["registered_task_types"] == ["system_health_report"]
    assert service.health.scheduled_occurrences_enqueued == 0


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"worker_count": 0}, "worker_count"),
        ({"worker_count": 5}, "worker_count"),
        ({"health_interval": 0.5}, "health_interval"),
        ({"health_interval": 3601}, "health_interval"),
        ({"scheduler_interval": 0.05}, "scheduler_interval"),
        ({"scheduler_interval": 61}, "scheduler_interval"),
    ],
)
def test_worker_service_validates_configuration(tmp_path, kwargs, message):
    with pytest.raises(ValueError, match=message):
        WorkerService(str(tmp_path / "queue.sqlite3"), **kwargs)


def test_worker_service_cli_once_mode_is_read_only_and_exits(tmp_path, capsys):
    from ai_company.worker_service import main

    database = tmp_path / "cli.sqlite3"
    exit_code = main(["--database", str(database), "--once"])
    assert exit_code == 0
    output = capsys.readouterr().out
    assert '"event": "worker_service_once_finished"' in output
    assert '"registered_task_types": ["system_health_report"]' in output
