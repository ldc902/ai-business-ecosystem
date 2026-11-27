import asyncio
from datetime import datetime, timezone

import pytest

from ai_company.worker import HandlerRegistry, QueueWorker
from ai_company.work_queue import LeaseOwnershipError, WorkQueue


def instant():
    return datetime(2026, 11, 28, 0, 0, tzinfo=timezone.utc)


def test_worker_completes_a_registered_internal_task(tmp_path):
    queue = WorkQueue(str(tmp_path / "queue.sqlite3"))
    created = queue.enqueue(
        "summarize_public_notes",
        {"notes": ["alpha", "beta"]},
        idempotency_key="worker:success",
    )
    registry = HandlerRegistry()

    async def summarize(item):
        return {"count": len(item.payload["notes"]), "summary": "alpha and beta"}

    registry.register("summarize_public_notes", summarize)
    worker = QueueWorker(queue, registry, "worker-a", lease_seconds=3, heartbeat_interval=0.2)

    completed = asyncio.run(worker.run_once())
    assert completed is not None
    assert completed.id == created.id
    assert completed.status == "succeeded"
    assert completed.result == {"count": 2, "summary": "alpha and beta"}


def test_worker_leaves_unregistered_task_type_pending(tmp_path):
    queue = WorkQueue(str(tmp_path / "queue.sqlite3"))
    created = queue.enqueue(
        "unknown_task",
        {},
        idempotency_key="worker:unknown",
        max_attempts=1,
    )
    worker = QueueWorker(queue, HandlerRegistry(), "worker-a", lease_seconds=3, heartbeat_interval=0.2)

    result = asyncio.run(worker.run_once())
    assert result is None
    saved = queue.get(created.id)
    assert saved is not None
    assert saved.status == "pending"
    assert saved.attempts == 0


def test_worker_retries_handler_errors_without_persisting_exception_text(tmp_path):
    queue = WorkQueue(str(tmp_path / "queue.sqlite3"))
    created = queue.enqueue(
        "safe_internal_task",
        {},
        idempotency_key="worker:retry",
        max_attempts=2,
    )
    registry = HandlerRegistry()

    async def broken_handler(_item):
        raise RuntimeError("provider_key=must-not-be-stored")

    registry.register("safe_internal_task", broken_handler)
    worker = QueueWorker(
        queue,
        registry,
        "worker-a",
        lease_seconds=3,
        heartbeat_interval=0.2,
        retry_delay_seconds=0,
    )

    first = asyncio.run(worker.run_once())
    assert first is not None and first.status == "pending"
    assert first.error_code == "handler_error"

    second = asyncio.run(worker.run_once())
    assert second is not None and second.status == "failed"
    assert second.error_code == "handler_error"
    assert second.result is None
    assert "provider_key" not in str(queue.get(created.id))


def test_heartbeat_renews_lease_while_handler_is_running(tmp_path):
    queue = WorkQueue(str(tmp_path / "queue.sqlite3"))
    created = queue.enqueue(
        "slow_local_task",
        {},
        idempotency_key="worker:heartbeat",
    )
    registry = HandlerRegistry()

    async def slow_handler(_item):
        await asyncio.sleep(0.35)
        return {"done": True}

    registry.register("slow_local_task", slow_handler)
    worker = QueueWorker(
        queue,
        registry,
        "worker-a",
        lease_seconds=3,
        heartbeat_interval=0.05,
    )

    async def run_and_observe():
        running = asyncio.create_task(worker.run_once())
        for _ in range(30):
            current = queue.get(created.id)
            if current is not None and current.status == "running":
                initial_expiry = current.lease_expires_at
                break
            await asyncio.sleep(0.01)
        else:
            raise AssertionError("Worker never claimed its task.")

        await asyncio.sleep(0.15)
        renewed = queue.get(created.id)
        assert renewed is not None
        assert renewed.lease_expires_at is not None
        assert renewed.lease_expires_at > initial_expiry
        assert queue.claim_next("worker-b", lease_seconds=3) is None

        completed = await running
        assert completed is not None
        assert completed.status == "succeeded"

    asyncio.run(run_and_observe())


def test_worker_timeout_is_recorded_as_safe_code(tmp_path):
    queue = WorkQueue(str(tmp_path / "queue.sqlite3"))
    created = queue.enqueue(
        "slow_local_task",
        {},
        idempotency_key="worker:timeout",
        max_attempts=1,
    )
    registry = HandlerRegistry()

    async def never_finishes(_item):
        await asyncio.sleep(1)
        return {"done": True}

    registry.register("slow_local_task", never_finishes)
    worker = QueueWorker(
        queue,
        registry,
        "worker-a",
        lease_seconds=3,
        heartbeat_interval=0.2,
        task_timeout_seconds=0.05,
        retry_delay_seconds=0,
    )

    failed = asyncio.run(worker.run_once())
    assert failed is not None
    assert failed.id == created.id
    assert failed.status == "failed"
    assert failed.error_code == "task_timeout"


def test_registry_requires_unique_valid_async_handlers():
    registry = HandlerRegistry()

    def sync_handler(_item):
        return {"done": True}

    async def async_handler(_item):
        return {"done": True}

    with pytest.raises(ValueError):
        registry.register("../unsafe", async_handler)
    with pytest.raises(TypeError):
        registry.register("sync_task", sync_handler)

    registry.register("safe_task", async_handler)
    with pytest.raises(ValueError):
        registry.register("safe_task", async_handler)
    assert registry.task_types == ("safe_task",)


def test_worker_validates_lease_and_timeout_bounds(tmp_path):
    queue = WorkQueue(str(tmp_path / "queue.sqlite3"))
    registry = HandlerRegistry()
    with pytest.raises(ValueError):
        QueueWorker(queue, registry, "worker-a", lease_seconds=2)
    with pytest.raises(ValueError):
        QueueWorker(queue, registry, "worker-a", lease_seconds=3, heartbeat_interval=2)
    with pytest.raises(ValueError):
        QueueWorker(queue, registry, "worker-a", lease_seconds=3, task_timeout_seconds=0)



def test_run_forever_stops_claiming_after_stop_event(tmp_path):
    queue = WorkQueue(str(tmp_path / "queue.sqlite3"))
    created = queue.enqueue(
        "slow_internal_task",
        {},
        idempotency_key="worker:graceful-stop",
    )
    registry = HandlerRegistry()

    async def short_handler(_item):
        await asyncio.sleep(0.15)
        return {"finished": True}

    registry.register("slow_internal_task", short_handler)
    worker = QueueWorker(
        queue,
        registry,
        "worker-a",
        lease_seconds=3,
        heartbeat_interval=0.2,
        poll_interval=0.05,
    )

    async def scenario():
        stop = asyncio.Event()
        running = asyncio.create_task(worker.run_forever(stop))
        await asyncio.sleep(0.03)
        stop.set()
        await running

    asyncio.run(scenario())
    saved = queue.get(created.id)
    assert saved is not None
    assert saved.status == "succeeded"
    assert saved.result == {"finished": True}


def test_run_forever_does_not_claim_after_already_stopped(tmp_path):
    queue = WorkQueue(str(tmp_path / "queue.sqlite3"))
    created = queue.enqueue(
        "safe_internal_task",
        {},
        idempotency_key="worker:pre-stopped",
    )
    registry = HandlerRegistry()

    async def handler(_item):
        return {"finished": True}

    registry.register("safe_internal_task", handler)
    worker = QueueWorker(queue, registry, "worker-a", lease_seconds=3, heartbeat_interval=0.2)

    async def scenario():
        stop = asyncio.Event()
        stop.set()
        await worker.run_forever(stop)

    asyncio.run(scenario())
    saved = queue.get(created.id)
    assert saved is not None
    assert saved.status == "pending"


def test_worker_persists_a_validated_safe_task_error_code(tmp_path):
    from ai_company.worker import SafeTaskError

    queue = WorkQueue(str(tmp_path / "queue.sqlite3"))
    created = queue.enqueue(
        "safe_internal_task",
        {},
        idempotency_key="worker:safe-error-code",
        max_attempts=1,
    )
    registry = HandlerRegistry()

    async def failing_handler(_item):
        raise SafeTaskError("source_dns_failed")

    registry.register("safe_internal_task", failing_handler)
    worker = QueueWorker(queue, registry, "worker-a", lease_seconds=3, heartbeat_interval=0.2)

    result = asyncio.run(worker.run_once())

    assert result is not None
    assert result.id == created.id
    assert result.status == "failed"
    assert result.error_code == "source_dns_failed"


def test_safe_task_error_rejects_unvalidated_codes():
    from ai_company.worker import SafeTaskError

    with pytest.raises(ValueError):
        SafeTaskError("provider_key=secret")
    with pytest.raises(ValueError):
        SafeTaskError("Source Fetch Failed")
