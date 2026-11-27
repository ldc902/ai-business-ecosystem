from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier

import pytest

from ai_company.scheduler import DurableScheduler, ScheduleConflict
from ai_company.work_queue import WorkQueue


NOW = datetime(2026, 11, 28, 1, 0, tzinfo=timezone.utc)


def _scheduler(tmp_path, *, allowed=("system_health_report",)):
    queue = WorkQueue(str(tmp_path / "scheduled.sqlite3"))
    return queue, DurableScheduler(queue, allowed_task_types=allowed)


def test_schedule_is_persisted_and_defaults_to_one_interval_in_future(tmp_path):
    queue, scheduler = _scheduler(tmp_path)
    job = scheduler.create_schedule(
        "health-report",
        "system_health_report",
        {},
        interval_seconds=900,
        now=NOW,
    )

    assert job.enabled is True
    assert job.next_run_at == (NOW + timedelta(seconds=900)).isoformat(timespec="microseconds")
    assert job.last_enqueued_at is None
    assert queue.list_items() == []
    assert scheduler.get_schedule("health-report") == job


def test_schedule_creation_is_idempotent_but_definition_is_immutable(tmp_path):
    _queue, scheduler = _scheduler(tmp_path)
    original = scheduler.create_schedule(
        "health-report",
        "system_health_report",
        {},
        interval_seconds=900,
        start_at=NOW,
        now=NOW,
    )
    repeated = scheduler.create_schedule(
        "health-report",
        "system_health_report",
        {},
        interval_seconds=900,
        start_at=NOW + timedelta(days=3),
        now=NOW + timedelta(days=1),
    )

    assert repeated == original
    with pytest.raises(ScheduleConflict):
        scheduler.create_schedule(
            "health-report",
            "system_health_report",
            {"include_payloads": True},
            interval_seconds=900,
            now=NOW,
        )


def test_due_occurrence_is_enqueued_once_and_cursor_advances_atomically(tmp_path):
    queue, scheduler = _scheduler(tmp_path)
    scheduler.create_schedule(
        "health-report",
        "system_health_report",
        {},
        interval_seconds=60,
        start_at=NOW,
        now=NOW,
    )

    first = scheduler.enqueue_due(now=NOW)
    second = scheduler.enqueue_due(now=NOW)

    assert len(first) == 1
    assert first[0].created is True
    assert first[0].scheduled_for == NOW.isoformat(timespec="microseconds")
    assert second == []
    saved = queue.get(first[0].work_id)
    assert saved is not None
    assert saved.status == "pending"
    assert saved.task_type == "system_health_report"
    assert saved.idempotency_key == first[0].idempotency_key
    job = scheduler.get_schedule("health-report")
    assert job is not None
    assert job.next_run_at == (NOW + timedelta(seconds=60)).isoformat(timespec="microseconds")


def test_late_scheduler_coalesces_missed_intervals_without_a_backlog_burst(tmp_path):
    queue, scheduler = _scheduler(tmp_path)
    scheduler.create_schedule(
        "health-report",
        "system_health_report",
        {},
        interval_seconds=60,
        start_at=NOW,
        now=NOW,
    )
    late = NOW + timedelta(minutes=5, seconds=10)

    enqueued = scheduler.enqueue_due(now=late)

    assert len(enqueued) == 1
    assert enqueued[0].skipped_occurrences == 5
    assert enqueued[0].scheduled_for == (NOW + timedelta(minutes=5)).isoformat(
        timespec="microseconds"
    )
    assert len(queue.list_items()) == 1
    job = scheduler.get_schedule("health-report")
    assert job is not None
    assert job.next_run_at == (NOW + timedelta(minutes=6)).isoformat(timespec="microseconds")


def test_disabled_schedule_does_not_enqueue_and_resume_starts_a_fresh_interval(tmp_path):
    queue, scheduler = _scheduler(tmp_path)
    scheduler.create_schedule(
        "health-report",
        "system_health_report",
        {},
        interval_seconds=60,
        start_at=NOW,
        now=NOW,
    )

    assert scheduler.disable_schedule("health-report") is True
    assert scheduler.disable_schedule("health-report") is False
    assert scheduler.enqueue_due(now=NOW + timedelta(days=1)) == []
    assert queue.list_items() == []

    resumed_at = NOW + timedelta(days=1)
    assert scheduler.enable_schedule("health-report", now=resumed_at) is True
    assert scheduler.enable_schedule("health-report", now=resumed_at) is False
    job = scheduler.get_schedule("health-report")
    assert job is not None
    assert job.next_run_at == (resumed_at + timedelta(seconds=60)).isoformat(
        timespec="microseconds"
    )


def test_scheduler_rejects_unregistered_task_types_and_naive_times(tmp_path):
    _queue, scheduler = _scheduler(tmp_path)

    with pytest.raises(ValueError, match="allowlist"):
        scheduler.create_schedule(
            "external-write",
            "publish_post",
            {"body": "not permitted"},
            interval_seconds=60,
            now=NOW,
        )
    with pytest.raises(ValueError, match="timezone-aware"):
        scheduler.create_schedule(
            "health-report",
            "system_health_report",
            {},
            interval_seconds=60,
            start_at=datetime(2026, 11, 28, 1, 0),
            now=NOW,
        )


@pytest.mark.parametrize(
    ("schedule_id", "interval_seconds", "max_attempts"),
    [
        ("UpperCase", 60, 1),
        ("valid-id", 59, 1),
        ("valid-id", 60, 6),
        ("", 60, 1),
    ],
)
def test_scheduler_validates_identifiers_and_bounds(
    tmp_path,
    schedule_id,
    interval_seconds,
    max_attempts,
):
    _queue, scheduler = _scheduler(tmp_path)
    with pytest.raises(ValueError):
        scheduler.create_schedule(
            schedule_id,
            "system_health_report",
            {},
            interval_seconds=interval_seconds,
            max_attempts=max_attempts,
            now=NOW,
        )


def test_scheduler_rejects_oversized_or_non_json_payloads(tmp_path):
    _queue, scheduler = _scheduler(tmp_path)
    with pytest.raises(ValueError, match="finite JSON"):
        scheduler.create_schedule(
            "health-report",
            "system_health_report",
            {"value": float("nan")},
            interval_seconds=60,
            now=NOW,
        )
    with pytest.raises(ValueError, match="128000-byte"):
        scheduler.create_schedule(
            "health-report",
            "system_health_report",
            {"value": "x" * 128_001},
            interval_seconds=60,
            now=NOW,
        )


def test_concurrent_scheduler_processes_cannot_duplicate_an_occurrence(tmp_path):
    queue, first_scheduler = _scheduler(tmp_path)
    second_scheduler = DurableScheduler(
        queue,
        allowed_task_types=("system_health_report",),
    )
    first_scheduler.create_schedule(
        "health-report",
        "system_health_report",
        {},
        interval_seconds=60,
        start_at=NOW,
        now=NOW,
    )
    barrier = Barrier(2)

    def run(scheduler):
        barrier.wait(timeout=2)
        return scheduler.enqueue_due(now=NOW)

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(run, (first_scheduler, second_scheduler)))

    created = [
        occurrence
        for batch in results
        for occurrence in batch
        if occurrence.created
    ]
    assert len(created) == 1
    assert len(queue.list_items()) == 1
