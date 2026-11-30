from __future__ import annotations

from dataclasses import replace

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.llm.data_sharing import (
    ProviderDataSharingAdmin,
    ProviderDataSharingLedger,
    payload_fingerprint,
)
from ai_company.llm.spend_ledger import ProviderSpendAdmin, ProviderSpendLedger


OWNER_KEY = "owner-development-preview-secret-" + "x" * 40


def setup_owner(monkeypatch, tmp_path):
    spend = ProviderSpendLedger(str(tmp_path / "preview-spend.sqlite3"))
    sharing = ProviderDataSharingLedger(str(tmp_path / "preview-sharing.sqlite3"))
    monkeypatch.setattr(api, "provider_spend_ledger", spend)
    monkeypatch.setattr(api, "provider_spend_admin", ProviderSpendAdmin(spend))
    monkeypatch.setattr(api, "provider_data_sharing_ledger", sharing)
    monkeypatch.setattr(api, "provider_data_sharing_admin", ProviderDataSharingAdmin(sharing))
    monkeypatch.setattr(
        api,
        "settings",
        replace(
            api.settings,
            app_env="development",
            app_api_key="ordinary-app-secret",
            owner_admin_api_key=OWNER_KEY,
            owner_approver_id="configured-human-owner",
            demo_mode=True,
        ),
    )
    return api.provider_spend_admin, sharing


def headers():
    return {"Authorization": f"Bearer {OWNER_KEY}"}


def request_payload(**overrides):
    payload = {
        "plan_id": "plan-preview-001",
        "task_id": "architecture",
        "role": "architect",
        "objective": "Review the isolated provider adapter architecture.",
        "acceptance_criteria": [
            "Identify untrusted-input boundaries.",
            "Preserve default-deny spending and data-sharing gates.",
        ],
        "allowed_paths": [],
    }
    payload.update(overrides)
    return payload


def test_development_preview_requires_owner_admin_not_regular_app_key(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/development/preview",
            json=request_payload(),
            headers={"Authorization": "Bearer ordinary-app-secret"},
        )
    assert response.status_code == 401


def test_owner_preview_returns_exact_hash_and_never_authorizes_or_calls_provider(monkeypatch, tmp_path):
    spend, sharing = setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/development/preview",
            json=request_payload(),
            headers=headers(),
        )

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store, private"
    assert response.headers["pragma"] == "no-cache"
    assert response.headers["vary"] == "Authorization"
    result = response.json()
    expected_hash, expected_bytes = payload_fingerprint(
        result["system_prompt"],
        result["user_prompt"],
    )
    assert result["payload_sha256"] == expected_hash
    assert result["payload_bytes"] == expected_bytes
    assert result["provider"] == "openai"
    assert result["model"] == api.settings.providers["openai"].model
    assert result["provider_call_made"] is False
    assert result["paid_usage_authorized"] is False
    assert result["privacy_allowed"] is True
    assert spend.usage_summary()["unresolved_count"] == 0
    assert ProviderDataSharingAdmin(sharing).list_grants() == []


def test_owner_preview_rejects_attempts_to_modify_provider_and_approval_controls(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/development/preview",
            json=request_payload(
                role="implementer",
                allowed_paths=["src/ai_company/llm/spend.py"],
            ),
            headers=headers(),
        )
    assert response.status_code == 422


def test_owner_preview_reports_sensitive_prompt_without_calling_provider(monkeypatch, tmp_path):
    spend, sharing = setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/development/preview",
            json=request_payload(
                objective="Review safe code. OPENAI_API_KEY=sk-abcdefghijklmnopqrstuvwx"
            ),
            headers=headers(),
        )
    assert response.status_code == 200
    assert response.headers.get("cache-control") == "no-store, private"
    assert "Authorization" in response.headers.get("vary", "")
    result = response.json()
    assert result["privacy_allowed"] is False
    assert result["privacy_findings"]
    assert result["provider_call_made"] is False
    assert result["paid_usage_authorized"] is False
    assert spend.usage_summary()["unresolved_count"] == 0
    assert ProviderDataSharingAdmin(sharing).list_grants() == []


def test_owner_preview_rejects_unknown_and_extra_request_fields(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        unknown = client.post(
            "/v1/owner/development/preview",
            json=request_payload(role="root_agent"),
            headers=headers(),
        )
        extra = client.post(
            "/v1/owner/development/preview",
            json={**request_payload(), "execute": True},
            headers=headers(),
        )
    assert unknown.status_code == 422
    assert extra.status_code == 422
