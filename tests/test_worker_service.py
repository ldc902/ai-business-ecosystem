import asyncio
import hashlib
import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from ai_company.research_catalog import SOURCE_CATALOG
from ai_company.source_evidence import SourceDocument, SourceIngestionError, UNTRUSTED_SOURCE_LABEL
from ai_company.config import get_settings
import ai_company.worker_service as worker_service_module
from ai_company.worker_service import (
    WorkerService,
    WorkerServiceHealth,
    _recovery_backoff_seconds,
)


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
        "agent_run_no_provider",
        "autonomy_cycle",
        "business_opportunity_review",
        "fetch_public_source",
        "goal_task_assignment",
        "portfolio_work_item_preflight",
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
        "agent_run_no_provider",
        "autonomy_cycle",
        "business_opportunity_review",
        "fetch_public_source",
        "goal_task_assignment",
        "portfolio_work_item_preflight",
        "system_health_report",
    ]
    assert snapshot["queue"]["pending"] == 1
    assert snapshot["scheduler_error_count"] == 0
    assert snapshot["worker_backoff_seconds"] == 0.0
    assert snapshot["scheduler_backoff_seconds"] == 0.0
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
    assert len(schedules) == len(SOURCE_CATALOG) + 2
    assert first.scheduler.get_schedule("service_health_report") is not None
    assert first.scheduler.get_schedule("daily_autonomy_cycle") is not None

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
        "agent_run_no_provider",
        "autonomy_cycle",
        "business_opportunity_review",
        "fetch_public_source",
        "goal_task_assignment",
        "portfolio_work_item_preflight",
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
    assert '"registered_task_types": ["agent_run_no_provider", "autonomy_cycle", "business_opportunity_review", "fetch_public_source", "goal_task_assignment", "portfolio_work_item_preflight", "system_health_report"]' in output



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


def _worker_service_shell():
    service = WorkerService.__new__(WorkerService)
    service.health = WorkerServiceHealth(
        state="ready",
        started_at="2026-11-28T03:00:00+00:00",
        last_heartbeat_at=None,
        last_poll_at=None,
        last_task_completed_at=None,
        last_scheduler_tick_at=None,
        scheduled_occurrences_enqueued=0,
        scheduler_error_count=0,
        worker_error_count=0,
        worker_backoff_seconds=0.0,
        scheduler_backoff_seconds=0.0,
        last_error_type=None,
    )
    service._worker_failures = set()
    service._worker_failure_streaks = [0, 0, 0, 0]
    service._worker_backoff_by_index = {}
    service._scheduler_failure_streak = 0
    service._scheduler_failed = False
    service._workers = []
    service.scheduler_interval = 0.01
    return service


def test_worker_poll_failure_is_counted_and_readiness_recovers_after_success():
    class FlakyWorker:
        poll_interval = 0.01

        def __init__(self):
            self.calls = 0
            self.recovered = asyncio.Event()

        async def run_once(self):
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("private token must not be persisted")
            self.recovered.set()
            return None

    service = _worker_service_shell()
    worker = FlakyWorker()
    service._workers = [worker]
    error_recorded = asyncio.Event()
    emitted = []

    def emit(event):
        emitted.append((event, service.health.state, service.health.last_error_type))
        if event == "worker_poll_error":
            error_recorded.set()

    service._emit_health = emit

    async def scenario():
        stop = asyncio.Event()
        task = asyncio.create_task(service._worker_loop(0, stop))
        try:
            await asyncio.wait_for(error_recorded.wait(), timeout=1)
            assert service.health.state == "degraded"
            assert service.health.worker_error_count == 1
            assert service.health.last_error_type == "RuntimeError"
            assert service.health.worker_backoff_seconds == pytest.approx(0.01)
            await asyncio.wait_for(worker.recovered.wait(), timeout=1)
            assert service.health.state == "ready"
            assert service.health.worker_error_count == 1
            assert service.health.worker_backoff_seconds == 0.0
            assert service.health.last_error_type == "RuntimeError"
        finally:
            stop.set()
            await asyncio.wait_for(task, timeout=1)

    asyncio.run(scenario())
    assert emitted == [("worker_poll_error", "degraded", "RuntimeError")]


def test_healthy_worker_does_not_mask_another_worker_failure():
    class HealthyWorker:
        poll_interval = 0.01

        async def run_once(self):
            return None

    service = _worker_service_shell()
    service._worker_failures.add(0)
    service._workers = [object(), HealthyWorker()]

    async def scenario():
        stop = asyncio.Event()
        task = asyncio.create_task(service._worker_loop(1, stop))
        try:
            await asyncio.sleep(0.02)
            assert service.health.state == "degraded"
        finally:
            stop.set()
            await asyncio.wait_for(task, timeout=1)

    asyncio.run(scenario())
    service._worker_failures.clear()
    service._refresh_operational_health()
    assert service.health.state == "ready"


def test_scheduler_failure_is_counted_and_readiness_recovers_after_success():
    service = _worker_service_shell()
    error_recorded = asyncio.Event()
    recovered = asyncio.Event()
    calls = 0
    emitted = []

    def tick():
        nonlocal calls
        calls += 1
        if calls == 1:
            raise OSError("private database details")
        recovered.set()
        return 0

    def emit(event):
        emitted.append((event, service.health.state, service.health.last_error_type))
        if event == "worker_scheduler_error":
            error_recorded.set()

    service._scheduler_tick = tick
    service._emit_health = emit

    async def scenario():
        stop = asyncio.Event()
        task = asyncio.create_task(service._scheduler_loop(stop))
        try:
            await asyncio.wait_for(error_recorded.wait(), timeout=1)
            assert service.health.state == "degraded"
            assert service.health.scheduler_error_count == 1
            assert service.health.last_error_type == "OSError"
            assert service.health.scheduler_backoff_seconds == pytest.approx(0.01)
            await asyncio.wait_for(recovered.wait(), timeout=1)
            for _ in range(20):
                if service.health.state == "ready":
                    break
                await asyncio.sleep(0.001)
            assert service.health.state == "ready"
            assert service.health.scheduler_error_count == 1
            assert service.health.scheduler_backoff_seconds == 0.0
        finally:
            stop.set()
            await asyncio.wait_for(task, timeout=1)

    asyncio.run(scenario())
    assert emitted == [("worker_scheduler_error", "degraded", "OSError")]


def test_worker_and_scheduler_failures_must_both_recover_before_readiness():
    service = _worker_service_shell()
    service._worker_failures.add(0)
    service._scheduler_failed = True

    service._scheduler_failed = False
    service._refresh_operational_health()
    assert service.health.state == "degraded"

    service._worker_failures.clear()
    service._scheduler_failed = True
    service._refresh_operational_health()
    assert service.health.state == "degraded"

    service._scheduler_failed = False
    service._refresh_operational_health()
    assert service.health.state == "ready"


def test_health_logging_survives_queue_database_failure_without_exception_text(caplog):
    caplog.set_level("INFO", logger="ai_company.worker_service")
    service = _worker_service_shell()
    service._workers = [object()]
    service.registry = SimpleNamespace(task_types=("system_health_report",))

    class BrokenQueue:
        @staticmethod
        def status_counts():
            raise RuntimeError("DATABASE_URL=secret-value")

    service.queue = BrokenQueue()
    service._emit_health("worker_poll_error")

    assert len(caplog.records) == 1
    record = json.loads(caplog.records[0].getMessage())
    assert record["event"] == "worker_poll_error"
    assert record["queue"] is None
    assert record["queue_error_type"] == "RuntimeError"
    assert "secret-value" not in caplog.records[0].getMessage()
    assert "DATABASE_URL" not in caplog.records[0].getMessage()



def test_recovery_backoff_doubles_and_is_capped():
    assert [
        _recovery_backoff_seconds(0.05, failure)
        for failure in range(1, 5)
    ] == [0.05, 0.1, 0.2, 0.4]
    assert _recovery_backoff_seconds(0.05, 1000) == 60.0
    assert _recovery_backoff_seconds(60.0, 1) == 60.0


@pytest.mark.parametrize(
    ("base_interval", "failure_count"),
    [
        (0, 1),
        (-1, 1),
        (float("inf"), 1),
        (float("nan"), 1),
        (True, 1),
        (0.5, 0),
        (0.5, -1),
        (0.5, True),
        (0.5, 1.5),
    ],
)
def test_recovery_backoff_rejects_invalid_inputs(base_interval, failure_count):
    with pytest.raises(ValueError):
        _recovery_backoff_seconds(base_interval, failure_count)


def test_worker_loop_increases_backoff_for_consecutive_poll_failures():
    class FlakyWorker:
        poll_interval = 0.01

        def __init__(self):
            self.calls = 0
            self.recovered = asyncio.Event()

        async def run_once(self):
            self.calls += 1
            if self.calls <= 3:
                raise OSError("private database details")
            self.recovered.set()
            return None

    service = _worker_service_shell()
    worker = FlakyWorker()
    service._workers = [worker]
    delays = []
    service._emit_health = lambda _event: delays.append(
        service.health.worker_backoff_seconds
    )

    async def scenario():
        stop = asyncio.Event()
        task = asyncio.create_task(service._worker_loop(0, stop))
        try:
            await asyncio.wait_for(worker.recovered.wait(), timeout=1)
            assert service.health.worker_backoff_seconds == 0.0
        finally:
            stop.set()
            await asyncio.wait_for(task, timeout=1)

    asyncio.run(scenario())
    assert delays == pytest.approx([0.01, 0.02, 0.04])
    assert service.health.worker_error_count == 3
    assert service.health.state == "ready"



def test_daily_autonomy_cycle_is_durable_and_read_only(tmp_path, monkeypatch):
    service = WorkerService(str(tmp_path / "autonomy-cycle.sqlite3"))
    schedule = service.scheduler.get_schedule("daily_autonomy_cycle")
    assert schedule is not None
    assert schedule.task_type == "autonomy_cycle"
    assert schedule.payload == {}
    assert schedule.interval_seconds == 24 * 60 * 60
    assert schedule.max_attempts == 1
    assert "autonomy_cycle" in service.registry.task_types

    async def provider_calls_must_not_happen(*_args, **_kwargs):
        raise AssertionError("autonomy cycle must not call a model provider")

    monkeypatch.setattr(service.gateway, "complete", provider_calls_must_not_happen)
    queued = service.queue.enqueue(
        "autonomy_cycle",
        {},
        idempotency_key="test:autonomy-cycle:read-only",
        max_attempts=1,
    )

    results = asyncio.run(service.run_once())

    assert results[0] is not None
    assert results[0].id == queued.id
    assert results[0].status == "succeeded"
    assert results[0].result["result"]["guardrails"]["provider_calls"] == 0
    assert results[0].result["result"]["guardrails"]["external_writes"] == 0
    assert results[0].result["result"]["guardrails"]["financial_actions"] == 0
    saved = service.autonomy.get_cycle(results[0].result["cycle_key"])
    assert saved is not None
    assert saved.status == "completed"
    assert service.autonomy.status()["cycle_count"] == 1

def test_portfolio_preflight_worker_is_demo_only_and_restart_idempotent(tmp_path, monkeypatch):
    database = str(tmp_path / "portfolio-worker.sqlite3")
    settings = replace(get_settings(), demo_mode=True)
    monkeypatch.setattr(worker_service_module, "get_settings", lambda: settings)

    preview_calls = []
    close_calls = []

    class PreviewOrchestrator:
        def preview(self, plan_id, task):
            preview_calls.append((plan_id, task))
            return SimpleNamespace(
                plan_id=plan_id,
                task_id=task.task_id,
                role=task.role,
                provider="openai",
                model="configured-model",
                payload_sha256="a" * 64,
                payload_bytes=512,
                privacy_allowed=True,
                privacy_findings={},
            )

        async def close(self):
            close_calls.append(True)

    monkeypatch.setattr(
        worker_service_module,
        "build_development_orchestrator",
        lambda settings, spend_ledger, data_sharing_ledger: PreviewOrchestrator(),
    )

    service = WorkerService(database, worker_count=1)
    service.portfolio_registry.register_product(
        product_id="csv_schema_guard",
        name="CSV Schema Guard",
        description="Detect recurring CSV export schema drift locally.",
        repository_url="https://github.com/example/ai-business-ecosystem",
        branch="main",
        lifecycle_status="development",
        head_sha="b89d7702d79a8d066581e72b67483c7e21ea3fb1",
    )
    work = service.portfolio_registry.create_work_item(
        product_id="csv_schema_guard",
        objective="Prepare a bounded local product development preflight.",
        acceptance_criteria=[
            "Keep model output inert and never execute generated code.",
            "Record the prompt fingerprint without exposing prompt text.",
        ],
        path_allowlist=["docs/STAGE_43.md", "products/csv-schema-guard/**"],
        idempotency_key="portfolio-worker-preflight-test",
    )
    service.portfolio_registry.transition_work_item(
        work["work_item_id"],
        new_status="queued",
        actor="test_owner",
        reason="Test owner authorized the demo preflight.",
    )
    queued = service.queue.enqueue(
        "portfolio_work_item_preflight",
        {
            "work_item_id": work["work_item_id"],
            "plan_id": "worker-preflight-test",
            "role": "implementer",
            "source_branch": "main",
            "source_head_sha": "b89d7702d79a8d066581e72b67483c7e21ea3fb1",
        },
        idempotency_key="portfolio-worker-job-test",
        max_attempts=3,
        max_outstanding=1,
    )

    try:
        async def run_until_terminal():
            for _ in range(10):
                await service.run_once()
                current = service.queue.get(queued.id)
                if current is not None and current.status in {"succeeded", "failed", "cancelled"}:
                    return current
            raise AssertionError("Portfolio preflight job did not reach a terminal queue state.")

        completed = asyncio.run(run_until_terminal())
        assert completed.id == queued.id
        assert completed.status == "succeeded"
        result = completed.result
        assert result["status"] == "planning"
        assert result["provider_call_made"] is False
        assert result["paid_usage_authorized"] is False
        assert result["patch_applied"] is False
        assert result["tests_executed"] is False
        assert result["payload_sha256"] == "a" * 64
        assert "user_prompt" not in result
        assert service.portfolio_registry.get_work_item(work["work_item_id"])["status"] == "planning"
        assert service.provider_spend_admin.usage_summary()["unresolved_count"] == 0
        assert len(preview_calls) == 1
        assert len(close_calls) == 1
    finally:
        asyncio.run(service.close())

    restarted = WorkerService(database, worker_count=1)
    try:
        duplicate = restarted.queue.enqueue(
            "portfolio_work_item_preflight",
            {
                "work_item_id": work["work_item_id"],
                "plan_id": "worker-preflight-test",
                "role": "implementer",
                "source_branch": "main",
                "source_head_sha": "b89d7702d79a8d066581e72b67483c7e21ea3fb1",
            },
            idempotency_key="portfolio-worker-job-test",
            max_attempts=3,
            max_outstanding=1,
        )
        assert duplicate.id == queued.id
        assert duplicate.status == "succeeded"
        assert duplicate.result == completed.result
        assert len(preview_calls) == 1

        # Simulate process loss after the durable portfolio transition but before the
        # queue handler stores its result. A new worker must resume from "planning".
        recovery_work = restarted.portfolio_registry.create_work_item(
            product_id="csv_schema_guard",
            objective="Resume a preflight after a simulated process interruption.",
            acceptance_criteria=[
                "A planning work item can resume without a duplicate transition.",
                "The worker still performs no provider call or patch execution.",
            ],
            path_allowlist=["docs/STAGE_43.md", "products/csv-schema-guard/**"],
            idempotency_key="portfolio-worker-resume-work",
        )
        restarted.portfolio_registry.transition_work_item(
            recovery_work["work_item_id"],
            new_status="queued",
            actor="test_owner",
            reason="Test owner authorized a second preflight.",
        )
        restarted.portfolio_registry.transition_work_item(
            recovery_work["work_item_id"],
            new_status="planning",
            actor="worker_service",
            reason="Simulate a crash after the planning transition.",
        )
        recovery_job = restarted.queue.enqueue(
            "portfolio_work_item_preflight",
            {
                "work_item_id": recovery_work["work_item_id"],
                "plan_id": "worker-preflight-resume",
                "role": "implementer",
                "source_branch": "main",
                "source_head_sha": "b89d7702d79a8d066581e72b67483c7e21ea3fb1",
            },
            idempotency_key="portfolio-worker-resume-job",
            max_attempts=3,
            max_outstanding=1,
        )

        async def finish_recovery():
            for _ in range(10):
                await restarted.run_once()
                current = restarted.queue.get(recovery_job.id)
                if current is not None and current.status in {"succeeded", "failed", "cancelled"}:
                    return current
            raise AssertionError("Interrupted portfolio preflight did not resume.")

        resumed = asyncio.run(finish_recovery())
        assert resumed.status == "succeeded"
        assert resumed.result["status"] == "planning"
        assert resumed.result["provider_call_made"] is False
        assert restarted.portfolio_registry.get_work_item(recovery_work["work_item_id"])["status"] == "planning"
        assert len(preview_calls) == 2

        stale_work = restarted.portfolio_registry.create_work_item(
            product_id="csv_schema_guard",
            objective="Reject a queued task whose source revision became stale.",
            acceptance_criteria=[
                "The queue snapshot must match the current product source revision.",
            ],
            path_allowlist=["docs/STAGE_43.md", "products/csv-schema-guard/**"],
            idempotency_key="portfolio-worker-stale-source-work",
        )
        restarted.portfolio_registry.transition_work_item(
            stale_work["work_item_id"],
            new_status="queued",
            actor="test_owner",
            reason="Test owner authorized the stale-source regression case.",
        )
        stale_job = restarted.queue.enqueue(
            "portfolio_work_item_preflight",
            {
                "work_item_id": stale_work["work_item_id"],
                "plan_id": "worker-preflight-stale-source",
                "role": "implementer",
                "source_branch": "main",
                "source_head_sha": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
            },
            idempotency_key="portfolio-worker-stale-source-job",
            max_attempts=3,
            max_outstanding=1,
        )

        async def finish_stale_case():
            for _ in range(10):
                await restarted.run_once()
                current = restarted.queue.get(stale_job.id)
                if current is not None and current.status in {"succeeded", "failed", "cancelled"}:
                    return current
            raise AssertionError("Stale-source preflight did not reach a terminal queue state.")

        stale_result = asyncio.run(finish_stale_case())
        assert stale_result.status == "succeeded"
        assert stale_result.result["status"] == "blocked"
        assert stale_result.result["error_code"] == "stale_product_source_revision"
        assert stale_result.result["provider_call_made"] is False
        assert restarted.portfolio_registry.get_work_item(stale_work["work_item_id"])["status"] == "blocked"
        assert len(preview_calls) == 2
    finally:
        asyncio.run(restarted.close())
