import asyncio
from dataclasses import replace
from types import SimpleNamespace

from fastapi.testclient import TestClient

from ai_company import api


class FakeWorkerService:
    instances = []

    def __init__(self, database_path, *, worker_count):
        self.database_path = database_path
        self.worker_count = worker_count
        self.health = SimpleNamespace(
            state="starting",
            started_at="2026-11-28T03:00:00+00:00",
            last_heartbeat_at="2026-11-28T03:01:00+00:00",
            last_poll_at="2026-11-28T03:01:05+00:00",
            last_task_completed_at="2026-11-28T03:00:55+00:00",
            last_scheduler_tick_at="2026-11-28T03:01:00+00:00",
            scheduled_occurrences_enqueued=7,
            scheduler_error_count=2,
            worker_error_count=1,
            worker_backoff_seconds=0.0,
            scheduler_backoff_seconds=0.0,
            last_error_type="ExampleTransientError",
        )
        self.registry = SimpleNamespace(
            task_types=("business_opportunity_review", "fetch_public_source", "system_health_report")
        )
        self.started = asyncio.Event()
        self.closed = False
        type(self).instances.append(self)

    async def run_forever(self, stop_event):
        self.health.state = "ready"
        self.started.set()
        await stop_event.wait()
        self.health.state = "stopped"

    async def close(self):
        self.closed = True


def test_embedded_worker_does_not_start_by_default(monkeypatch):
    monkeypatch.setattr(
        api,
        "settings",
        replace(api.settings, embedded_worker_enabled=False, app_env="development", app_api_key=""),
    )

    def unexpected_worker(*_args, **_kwargs):
        raise AssertionError("Worker must remain disabled by default.")

    monkeypatch.setattr(api, "WorkerService", unexpected_worker)
    with TestClient(api.app) as client:
        ready = client.get("/ready")
        response = client.get("/v1/runtime/status")

    assert ready.status_code == 200
    assert ready.json() == {"status": "ready", "worker": "disabled"}
    assert response.status_code == 200
    assert response.json()["embedded_worker"] == {
        "enabled": False,
        "state": "disabled",
        "running": False,
        "registered_task_types": [],
    }
    assert response.json()["worker_observability"] == {
        "worker_count": 0,
        "started_at": None,
        "last_heartbeat_at": None,
        "last_poll_at": None,
        "last_task_completed_at": None,
        "last_scheduler_tick_at": None,
        "scheduled_occurrences_enqueued": 0,
        "scheduler_error_count": 0,
        "worker_error_count": 0,
        "worker_backoff_seconds": 0.0,
        "scheduler_backoff_seconds": 0.0,
        "last_error_type": None,
    }


def test_embedded_worker_starts_and_stops_with_api_lifespan(monkeypatch):
    FakeWorkerService.instances.clear()
    monkeypatch.setattr(
        api,
        "settings",
        replace(api.settings, embedded_worker_enabled=True, app_env="development", app_api_key=""),
    )
    monkeypatch.setattr(api, "WorkerService", FakeWorkerService)

    with TestClient(api.app) as client:
        ready = client.get("/ready")
        assert ready.status_code == 200
        assert ready.json() == {"status": "ready", "worker": "ready"}

        response = client.get("/v1/runtime/status")
        assert response.status_code == 200
        body = response.json()
        assert body["embedded_worker"]["enabled"] is True
        assert body["embedded_worker"]["state"] == "ready"
        assert body["embedded_worker"]["running"] is True
        assert body["embedded_worker"]["registered_task_types"] == [
            "business_opportunity_review",
            "fetch_public_source",
            "system_health_report",
        ]
        assert body["worker_observability"] == {
            "worker_count": 1,
            "started_at": "2026-11-28T03:00:00+00:00",
            "last_heartbeat_at": "2026-11-28T03:01:00+00:00",
            "last_poll_at": "2026-11-28T03:01:05+00:00",
            "last_task_completed_at": "2026-11-28T03:00:55+00:00",
            "last_scheduler_tick_at": "2026-11-28T03:01:00+00:00",
            "scheduled_occurrences_enqueued": 7,
            "scheduler_error_count": 2,
            "worker_error_count": 1,
            "worker_backoff_seconds": 0.0,
            "scheduler_backoff_seconds": 0.0,
            "last_error_type": "ExampleTransientError",
        }
        assert body["capabilities"]["external_writes_enabled"] is False
        assert body["capabilities"]["financial_actions_enabled"] is False

        # A worker that stops after startup must make the deployment unready.
        client.app.state.embedded_worker_service.health.state = "failed"
        degraded = client.get("/ready")
        assert degraded.status_code == 503
        assert degraded.json()["detail"] == "The embedded worker is not ready."

    assert len(FakeWorkerService.instances) == 1
    worker = FakeWorkerService.instances[0]
    assert worker.worker_count == 1
    assert worker.closed is True
    assert worker.health.state == "stopped"


def test_runtime_status_requires_api_authentication_in_production(monkeypatch):
    runtime_status_key = "runtime-status-api-key-" + "r" * 40
    monkeypatch.setattr(
        api,
        "settings",
        replace(
            api.settings,
            app_env="production",
            app_api_key=runtime_status_key,
            embedded_worker_enabled=False,
        ),
    )
    with TestClient(api.app) as client:
        unauthorized = client.get("/v1/runtime/status")
        authorized = client.get(
            "/v1/runtime/status",
            headers={"Authorization": f"Bearer {runtime_status_key}"},
        )

    assert unauthorized.status_code == 401
    assert authorized.status_code == 200
    assert runtime_status_key not in authorized.text


class FailedWorkerService(FakeWorkerService):
    async def run_forever(self, _stop_event):
        raise RuntimeError("private provider metadata")


def test_embedded_worker_startup_failure_prevents_api_readiness(monkeypatch):
    monkeypatch.setattr(
        api,
        "settings",
        replace(api.settings, embedded_worker_enabled=True, app_env="development", app_api_key=""),
    )
    monkeypatch.setattr(api, "WorkerService", FailedWorkerService)

    try:
        with TestClient(api.app):
            raise AssertionError("API should not complete startup with a failed embedded worker.")
    except RuntimeError as exc:
        assert str(exc) == "private provider metadata"

    assert FailedWorkerService.instances[-1].closed is True
