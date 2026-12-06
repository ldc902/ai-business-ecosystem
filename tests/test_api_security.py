from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from ai_company import api
from ai_company.config import ProductionAuthenticationError


def _ready_live_settings():
    providers = {
        name: replace(
            provider,
            api_key=f"{name}-test-secret-" + "x" * 40,
            model=f"{name}-test-model",
        )
        for name, provider in api.settings.providers.items()
    }
    return replace(
        api.settings,
        app_env="development",
        app_api_key="application-test-secret-" + "k" * 40,
        demo_mode=False,
        providers=providers,
        role_provider={
            "research": "deepseek",
            "strategy": "deepseek",
            "critic": "groq",
            "executive": "openai",
        },
        live_provider_billing_limits_confirmed=True,
        live_data_sharing_review_confirmed=True,
    )


def test_protected_route_rejects_missing_api_key(monkeypatch):
    api_key = "test-api-key-" + "s" * 40
    monkeypatch.setattr(api, "settings", replace(api.settings, app_env="production", app_api_key=api_key))
    with TestClient(api.app) as client:
        response = client.get("/v1/agents")
    assert response.status_code == 401


def test_protected_route_accepts_valid_bearer_key(monkeypatch):
    api_key = "test-api-key-" + "s" * 40
    monkeypatch.setattr(api, "settings", replace(api.settings, app_env="production", app_api_key=api_key))
    with TestClient(api.app) as client:
        response = client.get("/v1/agents", headers={"Authorization": f"Bearer {api_key}"})
    assert response.status_code == 200
    assert len(response.json()) == 5


def test_production_demo_mode_fails_startup_without_strong_api_key(monkeypatch):
    monkeypatch.setattr(
        api,
        "settings",
        replace(api.settings, app_env="production", app_api_key="", demo_mode=True),
    )
    with pytest.raises(ProductionAuthenticationError, match="APP_API_KEY"):
        with TestClient(api.app):
            pass


def test_production_demo_mode_rejects_short_api_key_at_startup(monkeypatch):
    monkeypatch.setattr(
        api,
        "settings",
        replace(api.settings, app_env="production", app_api_key="short", demo_mode=True),
    )
    with pytest.raises(ProductionAuthenticationError, match="APP_API_KEY"):
        with TestClient(api.app):
            pass


def test_health_check_remains_public(monkeypatch):
    api_key = "test-api-key-" + "s" * 40
    monkeypatch.setattr(api, "settings", replace(api.settings, app_env="production", app_api_key=api_key))
    with TestClient(api.app) as client:
        response = client.get("/health")
    assert response.status_code == 200


def test_protected_route_rejects_wrong_bearer_key(monkeypatch):
    api_key = "test-api-key-" + "s" * 40
    monkeypatch.setattr(api, "settings", replace(api.settings, app_env="production", app_api_key=api_key))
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


def _owner_setup(monkeypatch, tmp_path, *, key="owner-control-plane-secret-" + "x" * 32):
    from ai_company.approvals import ApprovalAdmin, ApprovalLedger

    ledger = ApprovalLedger(str(tmp_path / "owner-governance.sqlite3"))
    monkeypatch.setattr(api, "approval_ledger", ledger)
    monkeypatch.setattr(api, "approval_admin", ApprovalAdmin(ledger))
    monkeypatch.setattr(
        api,
        "settings",
        replace(
            api.settings,
            app_env="development",
            app_api_key="ordinary-app-secret",
            owner_admin_api_key=key,
            owner_approver_id="configured-human-owner",
        ),
    )
    return ledger, key


def _owner_grant_payload():
    from datetime import datetime, timedelta, timezone

    return {
        "action": "publish_post",
        "action_class": "external_write",
        "target": "https://example.com/channel/123",
        "request_payload": {"body": "exact approved content"},
        "expires_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
        "approval_reference": "owner-review-2026-001",
        "max_uses": 1,
    }


def test_owner_admin_fails_closed_when_separate_key_is_not_configured(monkeypatch):
    monkeypatch.setattr(
        api,
        "settings",
        replace(api.settings, app_env="development", app_api_key="ordinary-app-secret",
                owner_admin_api_key="", owner_approver_id=""),
    )
    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/approvals",
            json=_owner_grant_payload(),
            headers={"Authorization": "Bearer ordinary-app-secret"},
        )
    assert response.status_code == 503
    assert "not configured" in response.json()["detail"]


def test_owner_admin_key_is_distinct_from_regular_api_key(monkeypatch, tmp_path):
    _ledger, owner_key = _owner_setup(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        regular_key = client.post(
            "/v1/owner/approvals",
            json=_owner_grant_payload(),
            headers={"Authorization": "Bearer ordinary-app-secret"},
        )
        missing_key = client.post(
            "/v1/owner/approvals",
            json=_owner_grant_payload(),
        )
    assert regular_key.status_code == 401
    assert missing_key.status_code == 401
    assert owner_key != "ordinary-app-secret"


def test_owner_admin_grants_exact_payload_and_uses_server_configured_actor(monkeypatch, tmp_path):
    from ai_company.approvals import request_fingerprint

    ledger, owner_key = _owner_setup(monkeypatch, tmp_path)
    payload = _owner_grant_payload()
    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/approvals",
            json=payload,
            headers={"Authorization": f"Bearer {owner_key}"},
        )

    assert response.status_code == 201
    body = response.json()
    saved = ledger.get_approval(body["approval_id"])
    assert saved is not None
    assert saved.approved_by == "configured-human-owner"
    assert saved.request_hash == request_fingerprint(payload["request_payload"])
    assert saved.action == "publish_post"
    assert saved.target == payload["target"]
    assert saved.status == "active"
    assert body["max_uses"] == 1


def test_owner_admin_rejects_client_supplied_approver_and_extra_fields(monkeypatch, tmp_path):
    ledger, owner_key = _owner_setup(monkeypatch, tmp_path)
    payload = {**_owner_grant_payload(), "approved_by": "attacker"}
    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/approvals",
            json=payload,
            headers={"Authorization": f"Bearer {owner_key}"},
        )
    assert response.status_code == 422
    assert ledger.list_events() == []


def test_owner_admin_requires_timezone_aware_expiry_and_exact_https_target(monkeypatch, tmp_path):
    _ledger, owner_key = _owner_setup(monkeypatch, tmp_path)
    payload = _owner_grant_payload()
    payload["expires_at"] = "2030-01-01T00:00:00"
    with TestClient(api.app) as client:
        naive_expiry = client.post(
            "/v1/owner/approvals",
            json=payload,
            headers={"Authorization": f"Bearer {owner_key}"},
        )
        payload = _owner_grant_payload()
        payload["target"] = "https://example.com/channel/123?token=secret"
        query_target = client.post(
            "/v1/owner/approvals",
            json=payload,
            headers={"Authorization": f"Bearer {owner_key}"},
        )
    assert naive_expiry.status_code == 422
    assert query_target.status_code == 422


def test_owner_admin_can_revoke_and_read_audit_events(monkeypatch, tmp_path):
    ledger, owner_key = _owner_setup(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        created = client.post(
            "/v1/owner/approvals",
            json=_owner_grant_payload(),
            headers={"Authorization": f"Bearer {owner_key}"},
        )
        approval_id = created.json()["approval_id"]
        revoked = client.post(
            f"/v1/owner/approvals/{approval_id}/revoke",
            headers={"Authorization": f"Bearer {owner_key}"},
        )
        events = client.get(
            "/v1/owner/governance/events",
            headers={"Authorization": f"Bearer {owner_key}"},
        )

    assert created.status_code == 201
    assert revoked.status_code == 200
    assert revoked.json()["revoked"] is True
    assert ledger.get_approval(approval_id).status == "revoked"
    assert events.status_code == 200
    assert [event["event_type"] for event in events.json()] == [
        "approval_revoked",
        "approval_granted",
    ]


def test_owner_admin_sets_only_vnd_budget_limits(monkeypatch, tmp_path):
    ledger, owner_key = _owner_setup(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        response = client.put(
            "/v1/owner/budget-limits/global",
            json={"period": "daily", "currency": "VND", "limit_minor": 1000000},
            headers={"Authorization": f"Bearer {owner_key}"},
        )
        invalid_currency = client.put(
            "/v1/owner/budget-limits/global",
            json={"period": "daily", "currency": "USD", "limit_minor": 1000000},
            headers={"Authorization": f"Bearer {owner_key}"},
        )

    assert response.status_code == 200
    assert response.json()["limit_minor"] == 1000000
    assert invalid_currency.status_code == 422
    assert any(event["event_type"] == "budget_limit_set" for event in ledger.list_events())


def test_owner_admin_blocks_remote_plain_http_even_with_correct_key(monkeypatch, tmp_path):
    from starlette.testclient import TestClient

    _ledger, owner_key = _owner_setup(monkeypatch, tmp_path)
    monkeypatch.setattr(
        api,
        "settings",
        replace(
            api.settings,
            app_env="production",
            app_api_key="remote-http-test-api-key-" + "r" * 40,
        ),
    )
    # Override the test client's synthetic peer address with a non-loopback IP.
    with TestClient(api.app, base_url="http://192.0.2.10") as client:
        response = client.post(
            "/v1/owner/approvals",
            json=_owner_grant_payload(),
            headers={"Authorization": f"Bearer {owner_key}"},
        )
    assert response.status_code == 403



def test_provider_status_endpoint_never_exposes_credentials_or_calls_network(monkeypatch):
    secret = "provider-secret-that-must-never-appear"
    providers = dict(api.settings.providers)
    from dataclasses import replace as dataclass_replace

    providers["deepseek"] = dataclass_replace(
        providers["deepseek"],
        api_key=secret,
        model="configured-test-model",
    )
    monkeypatch.setattr(
        api,
        "settings",
        replace(api.settings, providers=providers, demo_mode=True),
    )
    with TestClient(api.app) as client:
        response = client.get("/v1/providers")
        agents = client.get("/v1/agents")

    assert response.status_code == 200
    assert agents.status_code == 200
    assert response.json()["demo_mode"] is True
    assert response.json()["connection_tested"] is False
    assert response.json()["providers"]
    assert "research_secondary" in response.json()["role_routes"]
    assert secret not in response.text
    assert secret not in agents.text
    assert len(agents.json()) == 5


def test_provider_status_endpoint_reports_missing_credentials_without_revealing_keys(monkeypatch):
    providers = dict(api.settings.providers)
    from dataclasses import replace as dataclass_replace

    providers["groq"] = dataclass_replace(
        providers["groq"],
        api_key="",
        model="",
    )
    monkeypatch.setattr(
        api,
        "settings",
        replace(api.settings, providers=providers, demo_mode=True),
    )
    with TestClient(api.app) as client:
        response = client.get("/v1/providers")

    groq = next(item for item in response.json()["providers"] if item["id"] == "groq")
    assert response.status_code == 200
    assert groq["credentials_configured"] is False
    assert groq["mode"] == "demo_only"



def test_live_review_rejects_missing_public_attestation_and_provider_consent(monkeypatch):
    import asyncio

    called = []

    class SpyOrchestrator:
        async def review_opportunity(self, *args, **kwargs):
            called.append((args, kwargs))
            return {"ok": True}

    live_settings = _ready_live_settings()
    monkeypatch.setattr(api, "settings", live_settings)
    # This unit test isolates the request route; a separate startup test keeps live mode blocked.
    monkeypatch.setattr(api, "validate_live_mode_readiness", lambda _settings: {"mode": "test", "ready": True})
    monkeypatch.setattr(api, "orchestrator", SpyOrchestrator())
    monkeypatch.setattr(api, "review_semaphore", asyncio.Semaphore(1))

    with TestClient(api.app) as client:
        unclassified = client.post(
            "/v1/strategy/review",
            json={"objective": "Research public software pricing trends."},
            headers={"Authorization": f"Bearer {live_settings.app_api_key}"},
        )
        no_consent = client.post(
            "/v1/strategy/review",
            json={
                "objective": "Research public software pricing trends.",
                "data_scope": "public_business_information",
                "provider_sharing_consent": False,
            },
            headers={"Authorization": f"Bearer {live_settings.app_api_key}"},
        )

    assert unclassified.status_code == 403
    assert no_consent.status_code == 403
    assert called == []


def test_live_review_blocks_detected_pii_even_with_public_attestation_and_consent(monkeypatch):
    import asyncio

    called = []

    class SpyOrchestrator:
        async def review_opportunity(self, *args, **kwargs):
            called.append((args, kwargs))
            return {"ok": True}

    live_settings = _ready_live_settings()
    monkeypatch.setattr(api, "settings", live_settings)
    # This unit test isolates the request route; a separate startup test keeps live mode blocked.
    monkeypatch.setattr(api, "validate_live_mode_readiness", lambda _settings: {"mode": "test", "ready": True})
    monkeypatch.setattr(api, "orchestrator", SpyOrchestrator())
    monkeypatch.setattr(api, "review_semaphore", asyncio.Semaphore(1))

    with TestClient(api.app) as client:
        response = client.post(
            "/v1/strategy/review",
            json={
                "objective": "Research a workflow for seller@example.com",
                "data_scope": "public_business_information",
                "provider_sharing_consent": True,
            },
            headers={"Authorization": f"Bearer {live_settings.app_api_key}"},
        )

    assert response.status_code == 403
    assert "email_address" in response.json()["detail"]["finding_categories"]
    assert "seller@example.com" not in response.text
    assert called == []


def test_live_review_passes_consent_and_classification_to_orchestrator(monkeypatch):
    import asyncio

    calls = []

    class SpyOrchestrator:
        async def review_opportunity(self, *args, **kwargs):
            calls.append({"args": args, "kwargs": kwargs})
            return {"task_id": "test-task", "ok": True}

    live_settings = _ready_live_settings()
    monkeypatch.setattr(api, "settings", live_settings)
    # This unit test isolates the request route; a separate startup test keeps live mode blocked.
    monkeypatch.setattr(api, "validate_live_mode_readiness", lambda _settings: {"mode": "test", "ready": True})
    monkeypatch.setattr(api, "orchestrator", SpyOrchestrator())
    monkeypatch.setattr(api, "review_semaphore", asyncio.Semaphore(1))

    with TestClient(api.app) as client:
        response = client.post(
            "/v1/strategy/review",
            json={
                "objective": "Research public pricing for seller accounting products.",
                "constraints": ["Use public information only."],
                "data_scope": "public_business_information",
                "provider_sharing_consent": True,
                "evidence_claim_ids": ["00000000-0000-4000-8000-000000000001"],
            },
            headers={"Authorization": f"Bearer {live_settings.app_api_key}"},
        )

    assert response.status_code == 200
    assert calls[0]["kwargs"]["data_scope"] == "public_business_information"
    assert calls[0]["kwargs"]["provider_sharing_consent"] is True
    assert calls[0]["kwargs"]["evidence_claim_ids"] == [
        "00000000-0000-4000-8000-000000000001"
    ]


def test_review_request_rejects_non_boolean_provider_consent():
    with TestClient(api.app) as client:
        response = client.post(
            "/v1/strategy/review",
            json={
                "objective": "Research public pricing for seller accounting products.",
                "provider_sharing_consent": "yes",
            },
        )
    assert response.status_code == 422





def test_review_request_rejects_duplicate_or_noncanonical_evidence_claim_ids():
    valid = "00000000-0000-4000-8000-000000000001"
    with TestClient(api.app) as client:
        duplicate = client.post(
            "/v1/strategy/review",
            json={
                "objective": "Research public pricing for seller accounting products.",
                "evidence_claim_ids": [valid, valid],
            },
        )
        noncanonical = client.post(
            "/v1/strategy/review",
            json={
                "objective": "Research public pricing for seller accounting products.",
                "evidence_claim_ids": ["00000000-0000-4000-8000-00000000000A"],
            },
        )
        excessive = client.post(
            "/v1/strategy/review",
            json={
                "objective": "Research public pricing for seller accounting products.",
                "evidence_claim_ids": [
                    f"00000000-0000-4000-8000-{n:012d}" for n in range(1, 12)
                ],
            },
        )
    assert duplicate.status_code == 422
    assert noncanonical.status_code == 422
    assert excessive.status_code == 422


def test_research_claim_list_is_protected_and_returns_quotes_not_full_source_documents(monkeypatch, tmp_path):
    import hashlib
    from datetime import datetime, timezone

    from ai_company.claim_ledger import ClaimCitationInput, ClaimLedger
    from ai_company.source_evidence import SourceDocument

    database = str(tmp_path / "api-claims.sqlite3")
    ledger = ClaimLedger(database)
    excerpt = "The source publishes a recurring monthly service fee."
    body = "PRIVATE FULL DOCUMENT PREFIX. " + excerpt + " PRIVATE FULL DOCUMENT SUFFIX."
    evidence = ledger.evidence_store.save(
        SourceDocument(
            requested_url="https://research.example/fees",
            final_url="https://research.example/fees",
            source_host="research.example",
            retrieved_at=datetime.now(timezone.utc).isoformat(),
            status_code=200,
            content_type="text/plain",
            title="Public fee report",
            text=body,
            content_sha256=hashlib.sha256(body.encode("utf-8")).hexdigest(),
        )
    )
    claim = ledger.create_claim(
        "The source lists a recurring monthly fee.",
        claim_kind="source_observation",
        citations=[
            ClaimCitationInput(
                evidence_id=evidence.evidence_id,
                relationship="supports",
                excerpt=excerpt,
            )
        ],
    )
    monkeypatch.setattr(api, "claim_ledger", ledger)
    claims_read_key = "claims-read-api-key-" + "c" * 40
    monkeypatch.setattr(
        api,
        "settings",
        replace(api.settings, app_env="production", app_api_key=claims_read_key),
    )

    with TestClient(api.app) as client:
        unauthorized = client.get("/v1/research/claims")
        response = client.get(
            "/v1/research/claims",
            headers={"Authorization": f"Bearer {claims_read_key}"},
        )

    assert unauthorized.status_code == 401
    assert response.status_code == 200
    result = response.json()
    assert result["count"] == 1
    assert result["claims"][0]["claim_id"] == claim.claim_id
    assert result["claims"][0]["evidence"][0]["evidence_id"] == evidence.evidence_id
    assert result["claims"][0]["evidence"][0]["excerpt"] == excerpt
    assert "untrusted_external_data" in response.text
    assert "PRIVATE FULL DOCUMENT PREFIX" not in response.text
    assert "PRIVATE FULL DOCUMENT SUFFIX" not in response.text




def test_research_claim_list_redacts_sensitive_claim_text_and_excerpts(monkeypatch, tmp_path):
    import hashlib
    from datetime import datetime, timezone

    from ai_company.claim_ledger import ClaimCitationInput, ClaimLedger
    from ai_company.source_evidence import SourceDocument

    database = str(tmp_path / "api-claims-sensitive.sqlite3")
    ledger = ClaimLedger(database)
    excerpt = "Contact private-person@example.com for the latest fee schedule."
    body = "Public page. " + excerpt + " End of public page."
    evidence = ledger.evidence_store.save(
        SourceDocument(
            requested_url="https://research.example/fees",
            final_url="https://research.example/fees",
            source_host="research.example",
            retrieved_at=datetime.now(timezone.utc).isoformat(),
            status_code=200,
            content_type="text/plain",
            title="Public fee report",
            text=body,
            content_sha256=hashlib.sha256(body.encode("utf-8")).hexdigest(),
        )
    )
    ledger.create_claim(
        "Ask private-person@example.com about the report.",
        claim_kind="hypothesis",
        citations=[
            ClaimCitationInput(
                evidence_id=evidence.evidence_id,
                relationship="context",
                excerpt=excerpt,
            )
        ],
    )
    monkeypatch.setattr(api, "claim_ledger", ledger)
    with TestClient(api.app) as client:
        response = client.get("/v1/research/claims")

    assert response.status_code == 200
    claim = response.json()["claims"][0]
    assert claim["claim_text"] is None
    assert claim["claim_text_omitted_for_privacy"] is True
    assert claim["claim_text_finding_categories"] == ["email_address"]
    assert claim["evidence"][0]["excerpt"] is None
    assert claim["evidence"][0]["excerpt_omitted_for_privacy"] is True
    assert claim["evidence"][0]["finding_categories"] == ["email_address"]
    assert "private-person@example.com" not in response.text

def test_review_api_maps_unknown_selected_claim_to_safe_422(monkeypatch):
    import asyncio

    from ai_company.evidence_context import EvidenceContextError

    class MissingClaimOrchestrator:
        async def review_opportunity(self, *args, **kwargs):
            raise EvidenceContextError("unknown_claim_id")

    monkeypatch.setattr(api, "settings", replace(api.settings, demo_mode=True))
    monkeypatch.setattr(api, "orchestrator", MissingClaimOrchestrator())
    monkeypatch.setattr(api, "review_semaphore", asyncio.Semaphore(1))
    with TestClient(api.app) as client:
        response = client.post(
            "/v1/strategy/review",
            json={
                "objective": "Research public pricing for seller accounting products.",
                "evidence_claim_ids": ["00000000-0000-4000-8000-000000000001"],
            },
        )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "unknown_claim_id"
    assert "excerpts" not in response.text

def test_provider_data_policy_endpoint_reports_request_level_consent_boundary():
    with TestClient(api.app) as client:
        response = client.get("/v1/data-policy")

    assert response.status_code == 200
    body = response.json()
    assert body["live_review_requirements"] == {
        "data_scope": "public_business_information",
        "provider_sharing_consent": True,
        "consent_type": "strict_boolean",
    }
    assert body["screening"] == "common_pattern_checks"
    assert body["full_dlp_protection"] is False
    assert body["provider_network_calls_made"] is False
    assert "payment_card_number" in body["screened_categories"]


def test_provider_data_policy_endpoint_requires_api_authentication_in_production(monkeypatch):
    monkeypatch.setattr(
        api,
        "settings",
        replace(
            api.settings,
            app_env="production",
            app_api_key="status-route-api-key-" + "t" * 40,
        ),
    )
    with TestClient(api.app) as client:
        response = client.get("/v1/data-policy")

    assert response.status_code == 401


def test_runtime_status_exposes_recovery_backoff_without_exception_details(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from starlette.requests import Request

    health = SimpleNamespace(
        started_at="2026-11-28T03:00:00+00:00",
        last_heartbeat_at="2026-11-28T03:01:00+00:00",
        last_poll_at="2026-11-28T03:00:59+00:00",
        last_task_completed_at=None,
        last_scheduler_tick_at="2026-11-28T03:00:58+00:00",
        scheduled_occurrences_enqueued=2,
        scheduler_error_count=4,
        worker_error_count=3,
        worker_backoff_seconds=12.0,
        scheduler_backoff_seconds=24.0,
        last_error_type="OSError",
    )
    service = SimpleNamespace(
        worker_count=2,
        health=health,
        registry=SimpleNamespace(task_types=("system_health_report",)),
    )
    monkeypatch.setattr(
        api,
        "settings",
        replace(api.settings, app_env="development", app_api_key=""),
    )
    monkeypatch.setattr(api.app.state, "embedded_worker_service", service, raising=False)
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/v1/runtime/status",
        "raw_path": b"/v1/runtime/status",
        "query_string": b"",
        "headers": [],
        "server": ("testserver", 80),
        "client": ("testclient", 50000),
        "app": api.app,
    }

    result = asyncio.run(api.runtime_status(Request(scope)))
    telemetry = result["worker_observability"]
    assert telemetry["worker_backoff_seconds"] == 12.0
    assert telemetry["scheduler_backoff_seconds"] == 24.0
    assert telemetry["last_error_type"] == "OSError"
    assert "private database details" not in str(telemetry)


def test_owner_autonomy_controls_require_separate_owner_key(monkeypatch, tmp_path):
    from ai_company.autonomy import AutonomyController

    controller = AutonomyController(str(tmp_path / "owner-autonomy.sqlite3"))
    monkeypatch.setattr(api, "autonomy_controller", controller)
    _ledger, owner_key = _owner_setup(monkeypatch, tmp_path)

    with TestClient(api.app) as client:
        app_key_attempt = client.post(
            "/v1/owner/autonomy/pause",
            headers={"Authorization": "Bearer ordinary-app-secret"},
        )
        pause = client.post(
            "/v1/owner/autonomy/pause",
            headers={"Authorization": f"Bearer {owner_key}"},
        )
        status = client.get(
            "/v1/owner/autonomy/status",
            headers={"Authorization": f"Bearer {owner_key}"},
        )
        resume = client.post(
            "/v1/owner/autonomy/resume",
            headers={"Authorization": f"Bearer {owner_key}"},
        )
        events = client.get(
            "/v1/owner/autonomy/events",
            headers={"Authorization": f"Bearer {owner_key}"},
        )

    assert app_key_attempt.status_code == 401
    assert pause.status_code == 200
    assert pause.json()["paused"] is True
    assert status.status_code == 200
    assert status.json()["state"] == "paused"
    assert resume.status_code == 200
    assert resume.json()["paused"] is False
    assert events.status_code == 200
    assert [event["event_type"] for event in events.json()["events"]] == ["resumed", "paused"]


def test_governance_check_never_returns_internal_approval_exception_text(monkeypatch):
    from ai_company.governance import ApprovalRequired

    def raise_sensitive_approval_error(_action):
        raise ApprovalRequired(
            "private stack trace, token material, and internal endpoint details"
        )

    monkeypatch.setattr(api, "authorize_action", raise_sensitive_approval_error)
    monkeypatch.setattr(
        api,
        "settings",
        replace(api.settings, app_env="development", app_api_key=""),
    )

    with TestClient(api.app) as client:
        response = client.post(
            "/v1/governance/check",
            json={"action": "deploy"},
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["decision"] == "approval_required"
    assert payload["reason"] == (
        "This action requires a separate, exact, unexpired approval "
        "and any applicable budget reservation."
    )
    assert "private stack trace" not in response.text
    assert "token material" not in response.text
    assert "internal endpoint details" not in response.text
