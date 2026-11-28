import asyncio
import hashlib
import json
from datetime import datetime, timedelta, timezone

import pytest

from ai_company.research_catalog import SOURCE_CATALOG
from ai_company.source_evidence import SourceDocument, SourceIngestionError, UNTRUSTED_SOURCE_LABEL
from ai_company.config import get_settings
from ai_company.worker_service import WorkerService


def _document(url):
    body = "A public policy update that must remain untrusted data."
    return SourceDocument(
        requested_url=url,
        final_url=url,
        source_host=url.split("/")[2],
        retrieved_at="2026-11-28T01:00:00+00:00",
        status_code=200,
        content_type="text/plain",
        title="Research source",
        text=body,
        content_sha256=hashlib.sha256(body.encode("utf-8")).hexdigest(),
    )


def test_worker_service_executes_health_report_and_keeps_unknown_writes_pending(tmp_path):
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
    assert results[0].result["registered_task_types"] == [
        "business_opportunity_review",
        "fetch_public_source",
        "system_health_report",
    ]
    assert results[0].result["queue"]["running"] == 1
    assert service.queue.get(unrelated.id).status == "pending"
    assert service.queue.get(unrelated.id).attempts == 0


def test_health_snapshot_contains_aggregate_metadata_only(tmp_path):
    service = WorkerService(str(tmp_path / "queue.sqlite3"))
    report = service.enqueue_health_report("service:health:metadata")
    snapshot = service.health_snapshot()

    assert snapshot["state"] == "starting"
    assert snapshot["worker_count"] == 1
    assert snapshot["registered_task_types"] == [
        "business_opportunity_review",
        "fetch_public_source",
        "system_health_report",
    ]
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


def test_worker_service_registers_only_catalogued_recurring_sources(tmp_path):
    database = str(tmp_path / "queue.sqlite3")
    first = WorkerService(database)
    second = WorkerService(database)

    schedules = first.scheduler.list_schedules(limit=100)
    assert len(schedules) == len(SOURCE_CATALOG) + 1
    assert first.scheduler.get_schedule("service_health_report") is not None

    for source in SOURCE_CATALOG:
        schedule = first.scheduler.get_schedule(f"src_{source.source_id}")
        assert schedule is not None
        assert schedule.task_type == "fetch_public_source"
        assert schedule.payload == {"source_id": source.source_id}
        assert schedule.interval_seconds == source.refresh_interval_seconds
        assert schedule.max_attempts == 1
        assert second.scheduler.get_schedule(f"src_{source.source_id}") == schedule


def test_worker_service_processes_a_due_health_schedule(tmp_path):
    service = WorkerService(str(tmp_path / "queue.sqlite3"))
    now = datetime.now(timezone.utc)
    service.scheduler.create_schedule(
        "test_due_health_report",
        "system_health_report",
        {},
        interval_seconds=60,
        start_at=now - timedelta(seconds=1),
        now=now,
    )

    result = asyncio.run(service.run_once())

    assert result[0] is not None
    assert result[0].status == "succeeded"
    assert result[0].result["registered_task_types"] == [
        "business_opportunity_review",
        "fetch_public_source",
        "system_health_report",
    ]
    assert service.health.scheduled_occurrences_enqueued == 1


def test_worker_service_fetches_fixed_source_and_stores_evidence_without_queueing_body(
    tmp_path,
    monkeypatch,
):
    service = WorkerService(str(tmp_path / "queue.sqlite3"))
    source = SOURCE_CATALOG[0]
    document = _document(source.url)
    calls = []

    def fake_fetch(url):
        calls.append(url)
        return document

    monkeypatch.setattr(service.source_fetcher, "fetch", fake_fetch)
    now = datetime.now(timezone.utc)
    service.scheduler.create_schedule(
        "test_due_public_fetch",
        "fetch_public_source",
        {"source_id": source.source_id},
        interval_seconds=60,
        max_attempts=1,
        start_at=now - timedelta(seconds=1),
        now=now,
    )

    result = asyncio.run(service.run_once())

    assert calls == [source.url]
    assert result[0] is not None
    assert result[0].status == "succeeded"
    assert result[0].result["source_id"] == source.source_id
    assert result[0].result["source_url"] == source.url
    assert result[0].result["trust_label"] == UNTRUSTED_SOURCE_LABEL
    assert "text" not in result[0].result
    saved = service.evidence_store.get(result[0].result["evidence_id"])
    assert saved is not None
    assert saved.text == document.text
    assert saved.content_sha256 == document.content_sha256
    assert "policy update" not in json.dumps(result[0].result)


def test_worker_service_rejects_url_override_in_queued_source_task(tmp_path, monkeypatch):
    service = WorkerService(str(tmp_path / "queue.sqlite3"))
    source = SOURCE_CATALOG[0]
    calls = []
    monkeypatch.setattr(
        service.source_fetcher,
        "fetch",
        lambda url: calls.append(url),
    )
    queued = service.queue.enqueue(
        "fetch_public_source",
        {
            "source_id": source.source_id,
            "url": "http://127.0.0.1/private",
        },
        idempotency_key="research:url-override",
        max_attempts=1,
    )

    result = asyncio.run(service.run_once())

    assert calls == []
    assert result[0] is not None
    assert result[0].id == queued.id
    assert result[0].status == "failed"
    assert result[0].error_code == "handler_error"


def test_worker_service_persists_safe_source_failure_code(tmp_path, monkeypatch):
    service = WorkerService(str(tmp_path / "queue.sqlite3"))
    source = SOURCE_CATALOG[0]

    def fail_fetch(_url):
        raise SourceIngestionError("source_dns_non_public_address")

    monkeypatch.setattr(service.source_fetcher, "fetch", fail_fetch)
    queued = service.queue.enqueue(
        "fetch_public_source",
        {"source_id": source.source_id},
        idempotency_key="research:dns-failure",
        max_attempts=1,
    )

    result = asyncio.run(service.run_once())

    assert result[0] is not None
    assert result[0].id == queued.id
    assert result[0].status == "failed"
    assert result[0].error_code == "source_dns_non_public_address"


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


def test_worker_service_cli_once_mode_materializes_internal_work_without_network(
    tmp_path,
    capsys,
    monkeypatch,
):
    from ai_company.worker_service import main

    calls = []
    database = tmp_path / "cli.sqlite3"
    exit_code = main(["--database", str(database), "--once"])
    assert exit_code == 0
    output = capsys.readouterr().out
    assert '"event": "worker_service_once_finished"' in output
    assert '"registered_task_types": ["business_opportunity_review", "fetch_public_source", "system_health_report"]' in output



def test_default_worker_timeout_covers_sequential_council_provider_phases(tmp_path):
    settings = get_settings()
    service = WorkerService(str(tmp_path / "derived-timeout.sqlite3"))
    expected = max(120.0, float(settings.llm_timeout_seconds * 3 + 15))
    assert service._workers[0].task_timeout_seconds == expected


def test_explicit_worker_timeout_override_is_preserved(tmp_path):
    service = WorkerService(
        str(tmp_path / "explicit-timeout.sqlite3"),
        task_timeout_seconds=90,
    )
    assert service._workers[0].task_timeout_seconds == 90.0
