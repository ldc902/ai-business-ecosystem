from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest

from ai_company.work_queue import IdempotencyConflict, LeaseOwnershipError, WorkQueue


def instant():
    return datetime(2026, 11, 28, 0, 0, tzinfo=timezone.utc)


def enqueue_at_test_time(queue, *args, **kwargs):
    """Enqueue work on the same deterministic clock used by claim assertions."""
    kwargs.setdefault("available_at", instant())
    return queue.enqueue(*args, **kwargs)


def test_enqueue_is_idempotent_and_conflicts_on_payload_change(tmp_path):
    queue = WorkQueue(str(tmp_path / "queue.sqlite3"))
    first = enqueue_at_test_time(queue,
        "market_scan",
        {"segment": "Vietnam sellers"},
        idempotency_key="scan:2026-11-28",
    )
    repeated = enqueue_at_test_time(queue,
        "market_scan",
        {"segment": "Vietnam sellers"},
        idempotency_key="scan:2026-11-28",
    )

    assert repeated.id == first.id
    assert repeated.status == "pending"
    with pytest.raises(IdempotencyConflict):
        enqueue_at_test_time(queue,
            "market_scan",
            {"segment": "different segment"},
            idempotency_key="scan:2026-11-28",
        )


def test_claim_complete_and_terminal_state(tmp_path):
    queue = WorkQueue(str(tmp_path / "queue.sqlite3"))
    created = enqueue_at_test_time(queue,
        "prepare_report",
        {"report": "weekly summary"},
        idempotency_key="report:week-48",
    )

    claimed = queue.claim_next("worker-a", now=instant())
    assert claimed is not None
    assert claimed.id == created.id
    assert claimed.status == "running"
    assert claimed.attempts == 1
    assert queue.claim_next("worker-b", now=instant()) is None

    completed = queue.complete(
        created.id,
        "worker-a",
        {"summary": "completed"},
        now=instant() + timedelta(seconds=2),
    )
    assert completed.status == "succeeded"
    assert completed.result == {"summary": "completed"}
    assert queue.claim_next("worker-b", now=instant() + timedelta(minutes=2)) is None


def test_expired_lease_can_be_reclaimed_and_old_worker_is_fenced(tmp_path):
    queue = WorkQueue(str(tmp_path / "queue.sqlite3"))
    created = enqueue_at_test_time(queue,
        "market_scan",
        {"query": "seller reconciliation"},
        idempotency_key="scan:lease-fence",
    )
    first = queue.claim_next("worker-a", lease_seconds=10, now=instant())
    assert first is not None and first.id == created.id

    second = queue.claim_next(
        "worker-b",
        lease_seconds=10,
        now=instant() + timedelta(seconds=11),
    )
    assert second is not None
    assert second.id == created.id
    assert second.attempts == 2

    with pytest.raises(LeaseOwnershipError):
        queue.complete(
            created.id,
            "worker-a",
            {"summary": "stale worker must not write"},
            now=instant() + timedelta(seconds=12),
        )

    completed = queue.complete(
        created.id,
        "worker-b",
        {"summary": "fresh worker result"},
        now=instant() + timedelta(seconds=12),
    )
    assert completed.status == "succeeded"


def test_failure_retries_after_delay_then_becomes_terminal(tmp_path):
    queue = WorkQueue(str(tmp_path / "queue.sqlite3"))
    created = enqueue_at_test_time(queue,
        "fetch_public_data",
        {"source": "example"},
        idempotency_key="fetch:retry",
        max_attempts=2,
    )

    first = queue.claim_next("worker-a", now=instant())
    assert first is not None
    retry = queue.fail(
        created.id,
        "worker-a",
        "upstream_timeout",
        retry_delay_seconds=30,
        now=instant(),
    )
    assert retry.status == "pending"
    assert retry.attempts == 1
    assert queue.claim_next("worker-b", now=instant() + timedelta(seconds=29)) is None

    second = queue.claim_next("worker-b", now=instant() + timedelta(seconds=30))
    assert second is not None and second.attempts == 2
    final = queue.fail(
        created.id,
        "worker-b",
        "upstream_timeout",
        retry_delay_seconds=0,
        now=instant() + timedelta(seconds=31),
    )
    assert final.status == "failed"
    assert final.error_code == "upstream_timeout"
    assert queue.claim_next("worker-c", now=instant() + timedelta(hours=1)) is None


def test_expired_final_lease_is_marked_failed(tmp_path):
    queue = WorkQueue(str(tmp_path / "queue.sqlite3"))
    created = enqueue_at_test_time(queue,
        "process_local_artifact",
        {"artifact": "report.json"},
        idempotency_key="artifact:lease-expire",
        max_attempts=1,
    )
    claimed = queue.claim_next("worker-a", lease_seconds=5, now=instant())
    assert claimed is not None
    assert queue.claim_next(
        "worker-b",
        now=instant() + timedelta(seconds=6),
    ) is None
    saved = queue.get(created.id)
    assert saved is not None
    assert saved.status == "failed"
    assert saved.error_code == "lease_expired_max_attempts"


def test_only_unclaimed_work_can_be_cancelled(tmp_path):
    queue = WorkQueue(str(tmp_path / "queue.sqlite3"))
    pending = enqueue_at_test_time(queue,"prepare_report", {}, idempotency_key="report:cancel")
    assert queue.cancel(pending.id) is True
    assert queue.get(pending.id).status == "cancelled"
    assert queue.cancel(pending.id) is False

    running = enqueue_at_test_time(queue,"prepare_report", {}, idempotency_key="report:running")
    claimed = queue.claim_next("worker-a", now=instant())
    assert claimed is not None and claimed.id == running.id
    assert queue.cancel(running.id) is False


@pytest.mark.parametrize("payload", [{"x": float("nan")}, {"x": object()}])
def test_queue_rejects_non_json_values(tmp_path, payload):
    queue = WorkQueue(str(tmp_path / "queue.sqlite3"))
    with pytest.raises(ValueError):
        enqueue_at_test_time(queue,"market_scan", payload, idempotency_key="bad:payload")


def test_queue_bounds_attempts_and_timestamps(tmp_path):
    queue = WorkQueue(str(tmp_path / "queue.sqlite3"))
    with pytest.raises(ValueError):
        enqueue_at_test_time(queue,"market_scan", {}, idempotency_key="bad:attempts", max_attempts=6)
    with pytest.raises(ValueError):
        enqueue_at_test_time(queue,
            "market_scan",
            {},
            idempotency_key="bad:naive-time",
            available_at=datetime(2026, 11, 28),
        )
    with pytest.raises(ValueError):
        queue.claim_next("worker-a", lease_seconds=3601, now=instant())



def test_work_items_survive_queue_reinitialization(tmp_path):
    database = str(tmp_path / "queue.sqlite3")
    first_queue = WorkQueue(database)
    created = enqueue_at_test_time(first_queue,
        "prepare_report",
        {"period": "week-48"},
        idempotency_key="report:persistent",
    )

    restarted_queue = WorkQueue(database)
    restored = restarted_queue.get(created.id)
    assert restored is not None
    assert restored.status == "pending"
    assert restored.payload == {"period": "week-48"}


def test_concurrent_workers_cannot_claim_the_same_item(tmp_path):
    queue = WorkQueue(str(tmp_path / "queue.sqlite3"))
    created = enqueue_at_test_time(queue,
        "market_scan",
        {"query": "settlement reconciliation"},
        idempotency_key="scan:concurrent-claim",
    )

    worker_ids = [f"worker-{index}" for index in range(8)]
    with ThreadPoolExecutor(max_workers=len(worker_ids)) as executor:
        claims = list(
            executor.map(
                lambda worker_id: queue.claim_next(worker_id, now=instant()),
                worker_ids,
            )
        )

    successful_claims = [item for item in claims if item is not None]
    assert len(successful_claims) == 1
    assert successful_claims[0].id == created.id
    assert successful_claims[0].attempts == 1



def test_renew_lease_extends_only_current_unexpired_lease(tmp_path):
    queue = WorkQueue(str(tmp_path / "queue.sqlite3"))
    created = enqueue_at_test_time(queue,
        "market_scan",
        {},
        idempotency_key="queue:renew-lease",
    )
    claimed = queue.claim_next("worker-a", lease_seconds=10, now=instant())
    assert claimed is not None and claimed.id == created.id
    original_expiry = claimed.lease_expires_at

    renewed = queue.renew_lease(
        created.id,
        "worker-a",
        lease_seconds=10,
        now=instant() + timedelta(seconds=2),
    )
    assert renewed.lease_expires_at > original_expiry

    with pytest.raises(LeaseOwnershipError):
        queue.renew_lease(
            created.id,
            "worker-b",
            lease_seconds=10,
            now=instant() + timedelta(seconds=3),
        )


def test_expired_worker_cannot_renew_lease(tmp_path):
    queue = WorkQueue(str(tmp_path / "queue.sqlite3"))
    created = enqueue_at_test_time(queue,
        "market_scan",
        {},
        idempotency_key="queue:expired-renew",
    )
    claimed = queue.claim_next("worker-a", lease_seconds=5, now=instant())
    assert claimed is not None

    with pytest.raises(LeaseOwnershipError):
        queue.renew_lease(
            created.id,
            "worker-a",
            lease_seconds=5,
            now=instant() + timedelta(seconds=6),
        )



def test_claim_filter_leaves_unsupported_task_types_pending(tmp_path):
    queue = WorkQueue(str(tmp_path / "queue.sqlite3"))
    unhandled = enqueue_at_test_time(queue,
        "unregistered_task",
        {},
        idempotency_key="filter:unhandled",
    )
    handled = enqueue_at_test_time(queue,
        "registered_task",
        {},
        idempotency_key="filter:handled",
    )

    claimed = queue.claim_next("worker-a", task_types=("registered_task",), now=instant())
    assert claimed is not None
    assert claimed.id == handled.id
    assert queue.get(unhandled.id).status == "pending"
    assert queue.get(unhandled.id).attempts == 0


def test_claim_filter_rejects_invalid_types_and_empty_allowlist(tmp_path):
    queue = WorkQueue(str(tmp_path / "queue.sqlite3"))
    enqueue_at_test_time(queue,"safe_task", {}, idempotency_key="filter:empty")

    assert queue.claim_next("worker-a", task_types=(), now=instant()) is None
    with pytest.raises(ValueError):
        queue.claim_next("worker-a", task_types=("../unsafe",), now=instant())
    with pytest.raises(ValueError):
        queue.claim_next("worker-a", task_types="safe_task", now=instant())


def test_queue_status_counts_and_last_updated_metadata(tmp_path):
    queue = WorkQueue(str(tmp_path / "queue.sqlite3"))
    first = enqueue_at_test_time(queue,"safe_task", {}, idempotency_key="stats:first")
    second = enqueue_at_test_time(queue,"safe_task", {}, idempotency_key="stats:second")
    claimed = queue.claim_next("worker-a", now=instant())
    assert claimed is not None

    counts = queue.status_counts()
    assert counts == {
        "pending": 1,
        "running": 1,
        "succeeded": 0,
        "failed": 0,
        "cancelled": 0,
    }
    assert queue.last_updated_at() is not None
    assert queue.last_updated_at("running") is not None
    with pytest.raises(ValueError):
        queue.last_updated_at("unknown")



def test_filtered_worker_does_not_terminalize_another_types_expired_lease(tmp_path):
    queue = WorkQueue(str(tmp_path / "queue.sqlite3"))
    unsupported = enqueue_at_test_time(queue,
        "specialist_task",
        {},
        idempotency_key="filter:expired-other-type",
        max_attempts=1,
    )
    original = queue.claim_next(
        "specialist-worker",
        lease_seconds=5,
        now=instant(),
    )
    assert original is not None and original.id == unsupported.id

    assert queue.claim_next(
        "health-worker",
        lease_seconds=5,
        task_types=("system_health_report",),
        now=instant() + timedelta(seconds=6),
    ) is None
    saved = queue.get(unsupported.id)
    assert saved is not None
    assert saved.status == "running"
    assert saved.error_code is None


def test_expired_lease_is_recovered_after_queue_process_restart(tmp_path):
    database = str(tmp_path / "queue.sqlite3")
    first_process_queue = WorkQueue(database)
    created = enqueue_at_test_time(
        first_process_queue,
        "portfolio_preflight",
        {"work_item_id": "work-123"},
        idempotency_key="restart:lease-recovery",
        max_attempts=3,
    )
    first_claim = first_process_queue.claim_next(
        "worker-before-restart",
        lease_seconds=10,
        now=instant(),
    )
    assert first_claim is not None
    assert first_claim.id == created.id

    # A new queue object models a clean process restart against the same durable DB.
    restarted_queue = WorkQueue(database)
    assert restarted_queue.get(created.id) == first_claim
    assert restarted_queue.claim_next(
        "worker-after-restart",
        lease_seconds=10,
        now=instant() + timedelta(seconds=11),
    ) is not None

    recovered = restarted_queue.get(created.id)
    assert recovered is not None
    assert recovered.status == "running"
    assert recovered.attempts == 2
    assert recovered.lease_owner == "worker-after-restart"

    with pytest.raises(LeaseOwnershipError):
        restarted_queue.complete(
            created.id,
            "worker-before-restart",
            {"status": "stale"},
            now=instant() + timedelta(seconds=12),
        )

    completed = restarted_queue.complete(
        created.id,
        "worker-after-restart",
        {"status": "recovered"},
        now=instant() + timedelta(seconds=12),
    )
    assert completed.status == "succeeded"
    assert completed.result == {"status": "recovered"}
