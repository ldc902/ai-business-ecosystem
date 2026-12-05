from dataclasses import replace

from fastapi.testclient import TestClient

from ai_company import api


def test_council_readiness_endpoint_is_authenticated_and_non_executing(monkeypatch):
    application_key = "council-readiness-test-key-" + "x" * 40
    monkeypatch.setattr(
        api,
        "settings",
        replace(
            api.settings,
            app_env="development",
            app_api_key=application_key,
            demo_mode=True,
            embedded_worker_enabled=False,
        ),
    )

    with TestClient(api.app) as client:
        denied = client.get("/v1/council/readiness")
        response = client.get(
            "/v1/council/readiness",
            headers={"Authorization": f"Bearer {application_key}"},
        )

    assert denied.status_code == 401
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store, max-age=0"
    report = response.json()
    assert report["status"] == "demo_simulation_only"
    assert report["production_ready"] is False
    assert report["live_provider_execution_ready"] is False
    assert report["provider_network_calls_made"] is False
    assert report["budget_reservations_created"] is False


def test_runtime_status_includes_council_readiness_without_claiming_live_operation(monkeypatch):
    application_key = "runtime-status-test-key-" + "x" * 40
    monkeypatch.setattr(
        api,
        "settings",
        replace(
            api.settings,
            app_env="development",
            app_api_key=application_key,
            demo_mode=True,
            embedded_worker_enabled=False,
        ),
    )

    with TestClient(api.app) as client:
        response = client.get(
            "/v1/runtime/status",
            headers={"Authorization": f"Bearer {application_key}"},
        )

    assert response.status_code == 200
    council = response.json()["council_runtime"]
    assert council["status"] == "demo_simulation_only"
    assert council["integration"]["council_role_run_binding"] == "not_integrated"
