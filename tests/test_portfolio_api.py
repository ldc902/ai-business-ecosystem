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
            demo_mode=True,
            embedded_worker_enabled=False,
        ),
    )
    return registry


def headers():
    return {"Authorization": f"Bearer {OWNER_KEY}"}


def product_payload(**overrides):
    values = {
        "product_id": "csv_schema_guard",
        "name": "CSV Schema Guard",
        "description": "Detect recurring CSV export schema drift locally.",
        "repository_url": "https://github.com/example/ai-business-ecosystem",
        "branch": "main",
        "lifecycle_status": "development",
        "platforms": ["windows", "macos", "linux"],
        "release_blockers": ["Offer not published."],
    }
    values.update(overrides)
    return values


def work_payload(**overrides):
    values = {
        "product_id": "csv_schema_guard",
        "objective": "Prepare the first customer pilot validation and handoff package.",
        "acceptance_criteria": [
            "Verify the exact released package and digest.",
            "Keep customer source files local.",
        ],
        "path_allowlist": ["docs", "products/csv-schema-guard"],
        "priority": 100,
        "idempotency_key": "first-pilot-validation-v1",
    }
    values.update(overrides)
    return values


def test_portfolio_routes_require_the_separate_owner_key(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        ordinary = client.get(
            "/v1/owner/portfolio/products",
            headers={"Authorization": f"Bearer {APP_KEY}"},
        )
        missing = client.get("/v1/owner/portfolio/products")
        missing_work = client.get("/v1/owner/portfolio/work-items")
    assert ordinary.status_code == 401
    assert missing.status_code == 401
    assert missing_work.status_code == 401


def test_owner_can_register_product_create_work_and_inspect_audit(monkeypatch, tmp_path):
    registry = setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        created_product = client.post(
            "/v1/owner/portfolio/products",
            json=product_payload(),
            headers=headers(),
        )
        created_work = client.post(
            "/v1/owner/portfolio/work-items",
            json=work_payload(),
            headers=headers(),
        )
        work_id = created_work.json()["work_item_id"]
        queued = client.post(
            f"/v1/owner/portfolio/work-items/{work_id}/transition",
            json={"new_status": "queued", "reason": "Owner accepted this item into the backlog."},
            headers=headers(),
        )
        events = client.get(
            f"/v1/owner/portfolio/events/work_item/{work_id}",
            headers=headers(),
        )
        products = client.get("/v1/owner/portfolio/products", headers=headers())
        detail = client.get(
            "/v1/owner/portfolio/work-items/" + work_id,
            headers=headers(),
        )

    assert created_product.status_code == 201
    assert created_product.headers["cache-control"] == "no-store"
    assert created_work.status_code == 201
    assert queued.status_code == 200
    assert queued.json()["status"] == "queued"
    assert events.status_code == 200
    assert [event["event_type"] for event in reversed(events.json()["events"])] == [
        "created", "status_changed"
    ]
    assert products.status_code == 200
    assert products.json()["count"] == 1
    assert detail.status_code == 200
    assert registry.get_product("csv_schema_guard")["name"] == "CSV Schema Guard"


def test_portfolio_routes_reject_extra_fields_and_invalid_transitions(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    payload = {**product_payload(), "approved_by": "client-supplied-actor"}
    with TestClient(api.app) as client:
        extra_field = client.post(
            "/v1/owner/portfolio/products",
            json=payload,
            headers=headers(),
        )
        client.post(
            "/v1/owner/portfolio/products",
            json=product_payload(),
            headers=headers(),
        )
        created = client.post(
            "/v1/owner/portfolio/work-items",
            json=work_payload(idempotency_key="transition-gate-test"),
            headers=headers(),
        )
        work_id = created.json()["work_item_id"]
        invalid = client.post(
            f"/v1/owner/portfolio/work-items/{work_id}/transition",
            json={"new_status": "accepted", "reason": "Cannot skip the validation and owner review stages."},
            headers=headers(),
        )
    assert extra_field.status_code == 422
    assert created.status_code == 201
    assert invalid.status_code == 422


def test_owner_cannot_create_work_item_without_an_explicit_path_scope(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        product = client.post(
            "/v1/owner/portfolio/products",
            json=product_payload(),
            headers=headers(),
        )
        work = client.post(
            "/v1/owner/portfolio/work-items",
            json=work_payload(path_allowlist=[]),
            headers=headers(),
        )
    assert product.status_code == 201
    assert work.status_code == 422


def test_product_with_release_blockers_cannot_be_marked_pilot_ready_or_live(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        created = client.post(
            "/v1/owner/portfolio/products",
            json=product_payload(),
            headers=headers(),
        )
        pilot_ready = client.post(
            "/v1/owner/portfolio/products/csv_schema_guard/transition",
            json={"new_status": "validation", "reason": "Begin product validation."},
            headers=headers(),
        )
        blocked_live = client.post(
            "/v1/owner/portfolio/products/csv_schema_guard/transition",
            json={"new_status": "pilot_ready", "reason": "Attempt pilot readiness with an open blocker."},
            headers=headers(),
        )
    assert created.status_code == 201
    assert pilot_ready.status_code == 200
    assert blocked_live.status_code == 422


def test_owner_cannot_create_product_in_a_later_lifecycle_state(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    payload = product_payload(lifecycle_status="live")
    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/portfolio/products",
            json=payload,
            headers=headers(),
        )
    assert response.status_code == 422


def test_owner_can_clear_release_blockers_with_audited_reason(monkeypatch, tmp_path):
    registry = setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        created = client.post(
            "/v1/owner/portfolio/products",
            json=product_payload(),
            headers=headers(),
        )
        updated = client.post(
            "/v1/owner/portfolio/products/csv_schema_guard/release-blockers",
            json={
                "release_blockers": [],
                "reason": "The owner reviewed and resolved the outstanding release item.",
            },
            headers=headers(),
        )
        validation = client.post(
            "/v1/owner/portfolio/products/csv_schema_guard/transition",
            json={"new_status": "validation", "reason": "Begin the validated promotion sequence."},
            headers=headers(),
        )
        ready = client.post(
            "/v1/owner/portfolio/products/csv_schema_guard/transition",
            json={"new_status": "pilot_ready", "reason": "The blocker-free product is ready for a pilot."},
            headers=headers(),
        )
        events = client.get(
            "/v1/owner/portfolio/events/product/csv_schema_guard",
            headers=headers(),
        )

    assert created.status_code == 201
    assert updated.status_code == 200
    assert updated.json()["release_blockers"] == []
    assert validation.status_code == 200
    assert ready.status_code == 200
    assert registry.get_product("csv_schema_guard")["lifecycle_status"] == "pilot_ready"
    assert any(event["event_type"] == "release_blockers_changed" for event in events.json()["events"])

