from dataclasses import replace

from fastapi.testclient import TestClient

from ai_company import api


def test_protected_route_rejects_missing_api_key(monkeypatch):
    monkeypatch.setattr(api, "settings", replace(api.settings, app_env="production", app_api_key="test-secret"))
    with TestClient(api.app) as client:
        response = client.get("/v1/agents")
    assert response.status_code == 401


def test_protected_route_accepts_valid_bearer_key(monkeypatch):
    monkeypatch.setattr(api, "settings", replace(api.settings, app_env="production", app_api_key="test-secret"))
    with TestClient(api.app) as client:
        response = client.get("/v1/agents", headers={"Authorization": "Bearer test-secret"})
    assert response.status_code == 200
    assert len(response.json()) == 4


def test_protected_route_fails_closed_in_production_without_key(monkeypatch):
    monkeypatch.setattr(api, "settings", replace(api.settings, app_env="production", app_api_key=""))
    with TestClient(api.app) as client:
        response = client.get("/v1/agents")
    assert response.status_code == 503


def test_health_check_remains_public(monkeypatch):
    monkeypatch.setattr(api, "settings", replace(api.settings, app_env="production", app_api_key="test-secret"))
    with TestClient(api.app) as client:
        response = client.get("/health")
    assert response.status_code == 200


def test_protected_route_rejects_wrong_bearer_key(monkeypatch):
    monkeypatch.setattr(api, "settings", replace(api.settings, app_env="production", app_api_key="test-secret"))
    with TestClient(api.app) as client:
        response = client.get("/v1/agents", headers={"Authorization": "Bearer wrong-secret"})
    assert response.status_code == 401


def test_review_route_does_not_expose_internal_exception_details(monkeypatch):
    async def fail_review(*_args, **_kwargs):
        raise RuntimeError("private provider endpoint and credential metadata")

    monkeypatch.setattr(api.orchestrator, "review_opportunity", fail_review)
    with TestClient(api.app) as client:
        response = client.post(
            "/v1/strategy/review",
            json={"objective": "Validate one narrow customer problem before building a product."},
        )

    assert response.status_code == 502
    assert "private provider endpoint" not in response.text


def test_review_endpoint_rejects_work_when_capacity_is_full(monkeypatch):
    import asyncio

    monkeypatch.setattr(api, "review_semaphore", asyncio.Semaphore(0))
    with TestClient(api.app) as client:
        response = client.post(
            "/v1/strategy/review",
            json={"objective": "Validate a small business opportunity with real customer demand."},
        )
    assert response.status_code == 429
    assert response.headers["retry-after"] == "30"


def test_review_endpoint_rejects_overlong_constraints():
    with TestClient(api.app) as client:
        response = client.post(
            "/v1/strategy/review",
            json={
                "objective": "Validate a small business opportunity with real customer demand.",
                "constraints": ["x" * 501],
            },
        )
    assert response.status_code == 422
