import sqlite3
from dataclasses import replace

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.portfolio_registry import PortfolioRegistry


OWNER_KEY = "portfolio-owner-control-plane-secret-" + "x" * 32
APP_KEY = "ordinary-app-secret"
OWNER_ID = "test-owner-operator"
RUN_ID = "5f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
ADJUDICATION_ID = "4f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
CONTRACT_SHA = "a" * 64


def setup_owner(monkeypatch, tmp_path):
    database = tmp_path / "portfolio-api.sqlite3"
    with sqlite3.connect(database) as conn:
        conn.execute(
            """
            CREATE TABLE agent_runs (
                run_id TEXT PRIMARY KEY,
                work_item_id TEXT NOT NULL,
                status TEXT NOT NULL,
                task_contract_sha256 TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE owner_run_adjudications (
                adjudication_id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL,
                task_contract_sha256 TEXT NOT NULL,
                owner_id TEXT NOT NULL,
                verdict TEXT NOT NULL,
                artifact_bytes_verified INTEGER NOT NULL,
                artifact_sha256 TEXT
            )
            """
        )
    registry = PortfolioRegistry(str(database))
    monkeypatch.setattr(api, "portfolio_registry", registry)
    monkeypatch.setattr(
        api,
        "settings",
        replace(
            api.settings,
            app_env="development",
            app_api_key=APP_KEY,
            owner_admin_api_key=OWNER_KEY,
            owner_approver_id=OWNER_ID,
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



def _move_work_item_to_owner_review(client, work_item_id):
    for status in ("queued", "planning", "proposal_ready", "owner_review"):
        response = client.post(
            f"/v1/owner/portfolio/work-items/{work_item_id}/transition",
            json={
                "new_status": status,
                "reason": f"Move work item into {status} through the audited lifecycle.",
            },
            headers=headers(),
        )
        assert response.status_code == 200


def _seed_owner_adjudication(database, work_item_id, *, verdict="supports_all_criteria", verified=True):
    with sqlite3.connect(database) as conn:
        conn.execute(
            "INSERT INTO agent_runs VALUES (?, ?, ?, ?)",
            (RUN_ID, work_item_id, "awaiting_review", CONTRACT_SHA),
        )
        conn.execute(
            "INSERT INTO owner_run_adjudications VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                ADJUDICATION_ID,
                RUN_ID,
                CONTRACT_SHA,
                OWNER_ID,
                verdict,
                int(verified),
                ("b" * 64) if verified else None,
            ),
        )


def test_owner_work_item_acceptance_requires_matching_adjudication_and_is_idempotent(
    monkeypatch, tmp_path
):
    registry = setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        product = client.post(
            "/v1/owner/portfolio/products",
            json=product_payload(),
            headers=headers(),
        )
        work = client.post(
            "/v1/owner/portfolio/work-items",
            json=work_payload(idempotency_key="adjudication-bound-transition-v1"),
            headers=headers(),
        )
        assert product.status_code == 201
        assert work.status_code == 201
        work_item_id = work.json()["work_item_id"]
        _move_work_item_to_owner_review(client, work_item_id)
        _seed_owner_adjudication(registry.database_path, work_item_id)

        payload = {
            "adjudication_id": ADJUDICATION_ID,
            "new_status": "accepted",
            "reason": "The owner reviewed the matching verified source-bound evidence.",
            "idempotency_key": "adjudication-bound-transition-v1",
        }
        accepted = client.post(
            f"/v1/owner/portfolio/work-items/{work_item_id}/adjudication-transition",
            json=payload,
            headers=headers(),
        )
        replay = client.post(
            f"/v1/owner/portfolio/work-items/{work_item_id}/adjudication-transition",
            json=payload,
            headers=headers(),
        )
        done = client.post(
            f"/v1/owner/portfolio/work-items/{work_item_id}/transition",
            json={"new_status": "done", "reason": "Try to bypass completion verification."},
            headers=headers(),
        )

    assert accepted.status_code == 201
    assert accepted.json()["status"] == "accepted"
    assert accepted.json()["created"] is True
    assert accepted.json()["agent_run_status_changed"] is False
    assert accepted.json()["completion_enabled"] is False
    assert accepted.json()["deployment_enabled"] is False
    assert replay.status_code == 200
    assert replay.json()["created"] is False
    assert replay.json()["transition_id"] == accepted.json()["transition_id"]
    assert done.status_code == 422
    assert registry.get_work_item(work_item_id)["status"] == "accepted"


def test_generic_owner_work_item_route_cannot_bypass_adjudication_or_completion(
    monkeypatch, tmp_path
):
    registry = setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        client.post("/v1/owner/portfolio/products", json=product_payload(), headers=headers())
        work = client.post(
            "/v1/owner/portfolio/work-items",
            json=work_payload(idempotency_key="generic-transition-bypass-v1"),
            headers=headers(),
        )
        work_item_id = work.json()["work_item_id"]
        _move_work_item_to_owner_review(client, work_item_id)
        direct_accept = client.post(
            f"/v1/owner/portfolio/work-items/{work_item_id}/transition",
            json={"new_status": "accepted", "reason": "Attempt direct owner-review acceptance."},
            headers=headers(),
        )
        assert direct_accept.status_code == 422
        assert registry.get_work_item(work_item_id)["status"] == "owner_review"


def test_owner_adjudication_route_rejects_verdict_mapping_and_owner_auth_mismatch(
    monkeypatch, tmp_path
):
    registry = setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        client.post("/v1/owner/portfolio/products", json=product_payload(), headers=headers())
        work = client.post(
            "/v1/owner/portfolio/work-items",
            json=work_payload(idempotency_key="verdict-mapping-transition-v1"),
            headers=headers(),
        )
        work_item_id = work.json()["work_item_id"]
        _move_work_item_to_owner_review(client, work_item_id)
        _seed_owner_adjudication(
            registry.database_path,
            work_item_id,
            verdict="insufficient_evidence",
            verified=False,
        )
        wrong_status = client.post(
            f"/v1/owner/portfolio/work-items/{work_item_id}/adjudication-transition",
            json={
                "adjudication_id": ADJUDICATION_ID,
                "new_status": "accepted",
                "reason": "Attempt acceptance with insufficient evidence.",
                "idempotency_key": "wrong-verdict-transition",
            },
            headers=headers(),
        )
        unauthenticated = client.post(
            f"/v1/owner/portfolio/work-items/{work_item_id}/adjudication-transition",
            json={
                "adjudication_id": ADJUDICATION_ID,
                "new_status": "blocked",
                "reason": "This request has no owner authorization.",
                "idempotency_key": "unauthenticated-transition",
            },
        )

    assert wrong_status.status_code == 422
    assert unauthenticated.status_code == 401
    assert registry.get_work_item(work_item_id)["status"] == "owner_review"
