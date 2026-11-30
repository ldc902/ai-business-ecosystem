from dataclasses import replace

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.portfolio_registry import PortfolioRegistry
from ai_company.work_queue import WorkQueue
from ai_company.llm.data_sharing import ProviderDataSharingAdmin, ProviderDataSharingLedger
from ai_company.llm.spend_ledger import ProviderSpendAdmin, ProviderSpendLedger


OWNER_KEY = "portfolio-owner-control-plane-secret-" + "x" * 32
APP_KEY = "ordinary-app-secret"


def setup_owner(monkeypatch, tmp_path):
    registry = PortfolioRegistry(str(tmp_path / "portfolio-api.sqlite3"))
    queue = WorkQueue(str(tmp_path / "portfolio-api.sqlite3"))
    monkeypatch.setattr(api, "work_queue", queue)
    spend = ProviderSpendLedger(str(tmp_path / "portfolio-spend.sqlite3"))
    sharing = ProviderDataSharingLedger(str(tmp_path / "portfolio-sharing.sqlite3"))
    monkeypatch.setattr(api, "provider_spend_ledger", spend)
    monkeypatch.setattr(api, "provider_spend_admin", ProviderSpendAdmin(spend))
    monkeypatch.setattr(api, "provider_data_sharing_ledger", sharing)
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



def test_portfolio_work_item_preview_uses_persisted_contract_without_provider_call(monkeypatch, tmp_path):
    registry = setup_owner(monkeypatch, tmp_path)
    spend_admin = api.provider_spend_admin
    sharing = api.provider_data_sharing_ledger
    headers = {"Authorization": f"Bearer {OWNER_KEY}"}

    product = registry.register_product(
        product_id="csv_schema_guard",
        name="CSV Schema Guard",
        description="Detect recurring CSV export schema drift locally.",
        repository_url="https://github.com/example/ai-business-ecosystem",
        branch="main",
        lifecycle_status="development",
        platforms=["windows", "macos", "linux"],
        release_blockers=["Offer not published."],
        head_sha="b89d7702d79a8d066581e72b67483c7e21ea3fb1",
    )
    item = registry.create_work_item(
        product_id="csv_schema_guard",
        objective="Prepare a bounded local pilot handoff package.",
        acceptance_criteria=[
            "Use only the declared product documentation paths.",
            "Keep customer source files local.",
        ],
        path_allowlist=["docs/STAGE_43.md", "products/csv-schema-guard/**"],
        priority=100,
        idempotency_key="portfolio-preview-read-only-v1",
    )
    registry.transition_work_item(
        item["work_item_id"],
        new_status="queued",
        actor="configured-human-owner",
        reason="Owner accepted the task for planning.",
    )

    with TestClient(api.app) as client:
        response = client.post(
            f"/v1/owner/portfolio/work-items/{item['work_item_id']}/development-preview",
            json={"plan_id": "portfolio-preview-001", "role": "implementer"},
            headers=headers,
        )

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store, private"
    result = response.json()
    assert result["work_item_id"] == item["work_item_id"]
    assert result["product_id"] == "csv_schema_guard"
    assert result["work_item_status"] == "queued"
    assert result["source_branch"] == product["branch"]
    assert result["provider_call_made"] is False
    assert result["paid_usage_authorized"] is False
    assert len(result["payload_sha256"]) == 64
    assert result["payload_bytes"] > 0
    assert "Allowed path patterns:" in result["user_prompt"]
    assert registry.get_work_item(item["work_item_id"])["status"] == "queued"
    assert spend_admin.usage_summary()["unresolved_count"] == 0
    assert ProviderDataSharingAdmin(sharing).list_grants() == []


def test_portfolio_test_engineer_preview_requires_tests_path_allowlist(monkeypatch, tmp_path):
    registry = setup_owner(monkeypatch, tmp_path)
    spend_admin = api.provider_spend_admin
    sharing = api.provider_data_sharing_ledger
    headers = {"Authorization": f"Bearer {OWNER_KEY}"}
    registry.register_product(
        product_id="csv_schema_guard",
        name="CSV Schema Guard",
        description="Detect recurring CSV export schema drift locally.",
        repository_url="https://github.com/example/ai-business-ecosystem",
        branch="main",
        lifecycle_status="development",
        head_sha="b89d7702d79a8d066581e72b67483c7e21ea3fb1",
    )
    item = registry.create_work_item(
        product_id="csv_schema_guard",
        objective="Prepare a bounded test plan for the local product.",
        acceptance_criteria=["Test paths must be explicitly allowlisted."],
        path_allowlist=["docs", "products/csv-schema-guard"],
        idempotency_key="portfolio-test-engineer-path-gate-v1",
    )
    with TestClient(api.app) as client:
        response = client.post(
            f"/v1/owner/portfolio/work-items/{item['work_item_id']}/development-preview",
            json={"plan_id": "portfolio-preview-002", "role": "test_engineer"},
            headers=headers,
        )
    assert response.status_code == 422
    assert registry.get_work_item(item["work_item_id"])["status"] == "backlog"
    assert spend_admin.usage_summary()["unresolved_count"] == 0
    assert ProviderDataSharingAdmin(sharing).list_grants() == []


def test_owner_can_enqueue_portfolio_preflight_idempotently_and_read_job_status(monkeypatch, tmp_path):
    registry = setup_owner(monkeypatch, tmp_path)
    headers = {"Authorization": f"Bearer {OWNER_KEY}"}
    registry.register_product(
        product_id="csv_schema_guard",
        name="CSV Schema Guard",
        description="Detect recurring CSV export schema drift locally.",
        repository_url="https://github.com/example/ai-business-ecosystem",
        branch="main",
        lifecycle_status="development",
        head_sha="b89d7702d79a8d066581e72b67483c7e21ea3fb1",
    )
    work = registry.create_work_item(
        product_id="csv_schema_guard",
        objective="Prepare a bounded local development preflight.",
        acceptance_criteria=["Do not call a provider or change repository source."],
        path_allowlist=["docs/STAGE_43.md", "products/csv-schema-guard/**"],
        idempotency_key="portfolio-api-enqueue-work",
    )
    request = {
        "plan_id": "portfolio-api-enqueue-001",
        "role": "implementer",
        "idempotency_key": "portfolio-api-enqueue-job-001",
    }

    with TestClient(api.app) as client:
        unauthorized = client.post(
            f"/v1/owner/portfolio/work-items/{work['work_item_id']}/enqueue-preflight",
            json=request,
            headers={"Authorization": f"Bearer {APP_KEY}"},
        )
        accepted = client.post(
            f"/v1/owner/portfolio/work-items/{work['work_item_id']}/enqueue-preflight",
            json=request,
            headers=headers,
        )
        duplicate = client.post(
            f"/v1/owner/portfolio/work-items/{work['work_item_id']}/enqueue-preflight",
            json=request,
            headers=headers,
        )
        job = client.get(
            f"/v1/owner/portfolio/preflight-jobs/{accepted.json()['job_id']}",
            headers=headers,
        )

    assert unauthorized.status_code == 401
    assert accepted.status_code == 202
    assert duplicate.status_code == 202
    assert duplicate.json()["job_id"] == accepted.json()["job_id"]
    assert accepted.json()["queue_status"] == "pending"
    assert accepted.json()["work_item_status"] == "queued"
    assert accepted.json()["source_branch"] == "main"
    assert accepted.json()["source_head_sha"] == "b89d7702d79a8d066581e72b67483c7e21ea3fb1"
    assert accepted.json()["provider_call_made"] is False
    assert accepted.json()["paid_usage_authorized"] is False
    assert job.status_code == 200
    assert job.json()["status"] == "pending"
    assert registry.get_work_item(work["work_item_id"])["status"] == "queued"


def test_portfolio_preflight_queue_is_disabled_outside_demo_mode(monkeypatch, tmp_path):
    registry = setup_owner(monkeypatch, tmp_path)
    registry.register_product(
        product_id="csv_schema_guard",
        name="CSV Schema Guard",
        description="Detect recurring CSV export schema drift locally.",
        repository_url="https://github.com/example/ai-business-ecosystem",
        branch="main",
        lifecycle_status="development",
        head_sha="b89d7702d79a8d066581e72b67483c7e21ea3fb1",
    )
    work = registry.create_work_item(
        product_id="csv_schema_guard",
        objective="Check that live mode cannot enqueue a preflight.",
        acceptance_criteria=["The state must remain unchanged when demo mode is disabled."],
        path_allowlist=["docs/STAGE_43.md", "products/csv-schema-guard/**"],
        idempotency_key="portfolio-api-live-mode-gate-work",
    )
    monkeypatch.setattr(api, "settings", replace(api.settings, demo_mode=False))
    # The endpoint's demo-mode guard is under test; bypass startup's independent live-mode
    # credential/provider readiness gate so TestClient can reach the route.
    monkeypatch.setattr(
        api,
        "validate_live_mode_readiness",
        lambda configured: {"mode": "live", "ready": True},
    )
    headers = {"Authorization": f"Bearer {OWNER_KEY}"}

    with TestClient(api.app) as client:
        response = client.post(
            f"/v1/owner/portfolio/work-items/{work['work_item_id']}/enqueue-preflight",
            json={
                "plan_id": "portfolio-live-mode-rejected",
                "role": "implementer",
                "idempotency_key": "portfolio-live-mode-rejected-job",
            },
            headers=headers,
        )

    assert response.status_code == 503
    assert registry.get_work_item(work["work_item_id"])["status"] == "backlog"
    assert api.work_queue.status_counts()["pending"] == 0


def test_preflight_enqueue_rejects_product_without_pinned_source_sha(monkeypatch, tmp_path):
    registry = setup_owner(monkeypatch, tmp_path)
    registry.register_product(
        product_id="unversioned_product",
        name="Unversioned Product",
        description="A product that has not yet recorded its source commit.",
        repository_url="https://github.com/example/ai-business-ecosystem",
        branch="main",
        lifecycle_status="development",
    )
    work = registry.create_work_item(
        product_id="unversioned_product",
        objective="Attempt a preflight without an immutable source revision.",
        acceptance_criteria=["Do not queue work against a moving branch."],
        path_allowlist=["docs/STAGE_45.md", "products/example-product/**"],
        idempotency_key="unversioned-source-work-item",
    )
    headers = {"Authorization": f"Bearer {OWNER_KEY}"}

    with TestClient(api.app) as client:
        response = client.post(
            f"/v1/owner/portfolio/work-items/{work['work_item_id']}/enqueue-preflight",
            json={
                "plan_id": "unversioned-source-rejected",
                "role": "implementer",
                "idempotency_key": "unversioned-source-job",
            },
            headers=headers,
        )

    assert response.status_code == 409
    assert registry.get_work_item(work["work_item_id"])["status"] == "backlog"
    assert api.work_queue.status_counts()["pending"] == 0


def test_preflight_enqueue_rejects_abbreviated_product_source_sha(monkeypatch, tmp_path):
    registry = setup_owner(monkeypatch, tmp_path)
    registry.register_product(
        product_id="abbreviated_source_product",
        name="Abbreviated Source Product",
        description="A product with only an abbreviated source identifier.",
        repository_url="https://github.com/example/ai-business-ecosystem",
        branch="main",
        lifecycle_status="development",
        head_sha="abc1234",
    )
    work = registry.create_work_item(
        product_id="abbreviated_source_product",
        objective="Attempt a preflight with a shortened source hash.",
        acceptance_criteria=["A moving or abbreviated source revision is not acceptable."],
        path_allowlist=["docs/STAGE_45.md", "products/example-product/**"],
        idempotency_key="abbreviated-source-work-item",
    )
    headers = {"Authorization": f"Bearer {OWNER_KEY}"}

    with TestClient(api.app) as client:
        response = client.post(
            f"/v1/owner/portfolio/work-items/{work['work_item_id']}/enqueue-preflight",
            json={
                "plan_id": "abbreviated-source-rejected",
                "role": "implementer",
                "idempotency_key": "abbreviated-source-job",
            },
            headers=headers,
        )

    assert response.status_code == 409
    assert registry.get_work_item(work["work_item_id"])["status"] == "backlog"
    assert api.work_queue.status_counts()["pending"] == 0
