from dataclasses import replace

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.portfolio_registry import PortfolioRegistry


OWNER_KEY = "portfolio-owner-control-plane-secret-" + "x" * 32
APP_KEY = "ordinary-app-secret"


def setup_owner(monkeypatch, tmp_path):
    registry = PortfolioRegistry(str(tmp_path / "portfolio-api.sqlite3"))
    monkeypatch.setattr(api, "portfolio_registry", registry)
    monkeypatch.setattr(
        api,
        "settings",
        replace(
            api.settings,
            app_env="development",
            app_api_key=APP_KEY,
            owner_admin_api_key=OWNER_KEY,
            owner_approver_id="test-human-owner",
            demo_mode=True,
            embedded_worker_enabled=False,
        ),
    )
    return registry


def product_payload():
    return {
        "product_id": "csv_schema_guard",
        "name": "CSV Schema Guard",
        "description": "Detect recurring CSV export schema drift locally.",
        "repository_url": "https://github.com/example/ai-business-ecosystem",
        "branch": "main",
        "lifecycle_status": "development",
        "platforms": ["windows", "macos", "linux"],
        "release_blockers": ["Offer not published."],
    }


def test_portfolio_routes_require_the_separate_owner_key(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)

    with TestClient(api.app) as client:
        ordinary = client.get(
            "/v1/owner/portfolio/products",
            headers={"Authorization": f"Bearer {APP_KEY}"},
        )
        missing = client.get("/v1/owner/portfolio/products")

    assert ordinary.status_code == 401
    assert missing.status_code == 401


def test_owner_can_register_product_create_work_and_transition_with_audit(monkeypatch, tmp_path):
    registry = setup_owner(monkeypatch, tmp_path)
    headers = {"Authorization": f"Bearer {OWNER_KEY}"}

    with TestClient(api.app) as client:
        created_product = client.post(
            "/v1/owner/portfolio/products",
            json=product_payload(),
            headers=headers,
        )
        created_work = client.post(
            "/v1/owner/portfolio/work-items",
            json={
                "product_id": "csv_schema_guard",
                "objective": "Prepare the first customer pilot validation and handoff package.",
                "acceptance_criteria": [
                    "Verify the exact released package and digest.",
                    "Keep customer source files local.",
                ],
                "path_allowlist": ["docs", "products/csv-schema-guard"],
                "priority": 100,
                "idempotency_key": "first-pilot-validation-v1",
            },
            headers=headers,
        )
        work_id = created_work.json()["work_item_id"]
        queued = client.post(
            f"/v1/owner/portfolio/work-items/{work_id}/transition",
            json={"new_status": "queued", "reason": "Owner accepted this item into the backlog."},
            headers=headers,
        )
        events = client.get(
            f"/v1/owner/portfolio/events/work_item/{work_id}",
            headers=headers,
        )

    assert created_product.status_code == 201
    assert created_work.status_code == 201
    assert queued.status_code == 200
    assert queued.json()["status"] == "queued"
    assert events.status_code == 200
    assert [event["event_type"] for event in reversed(events.json()["events"])] == [
        "created", "status_changed"
    ]
    assert registry.get_product("csv_schema_guard")["name"] == "CSV Schema Guard"


def test_portfolio_routes_reject_extra_fields_and_invalid_transitions(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    headers = {"Authorization": f"Bearer {OWNER_KEY}"}
    payload = {**product_payload(), "approved_by": "client-supplied-actor"}

    with TestClient(api.app) as client:
        extra_field = client.post(
            "/v1/owner/portfolio/products",
            json=payload,
            headers=headers,
        )
        client.post(
            "/v1/owner/portfolio/products",
            json=product_payload(),
            headers=headers,
        )
        created = client.post(
            "/v1/owner/portfolio/work-items",
            json={
                "product_id": "csv_schema_guard",
                "objective": "Test guarded work-item lifecycle transitions.",
                "acceptance_criteria": ["Do not skip planning and review."],
                "path_allowlist": ["tests"],
                "idempotency_key": "transition-gate-test",
            },
            headers=headers,
        )
        work_id = created.json()["work_item_id"]
        invalid = client.post(
            f"/v1/owner/portfolio/work-items/{work_id}/transition",
            json={"new_status": "accepted", "reason": "Cannot skip the validation and owner review stages."},
            headers=headers,
        )

    assert extra_field.status_code == 422
    assert created.status_code == 201
    assert invalid.status_code == 422
