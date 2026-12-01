from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.llm.data_sharing import (
    ProviderDataSharingAdmin,
    ProviderDataSharingExecutor,
    ProviderDataSharingLedger,
    payload_fingerprint,
)

OWNER_KEY = "owner-provider-data-secret-" + "x" * 40
NOW = datetime(2026, 11, 29, 1, 0, tzinfo=timezone.utc)


def setup_owner(monkeypatch, tmp_path):
    ledger = ProviderDataSharingLedger(str(tmp_path / "owner-data-share.sqlite3"))
    monkeypatch.setattr(api, "provider_data_sharing_ledger", ledger)
    monkeypatch.setattr(api, "provider_data_sharing_admin", ProviderDataSharingAdmin(ledger))
    monkeypatch.setattr(api, "provider_data_sharing_executor", ProviderDataSharingExecutor(ledger))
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
    return ledger


def headers():
    return {"Authorization": f"Bearer {OWNER_KEY}"}


def payload(**overrides):
    digest, byte_count = payload_fingerprint(
        "Review only these two files.",
        "Private source excerpt, exact approved bytes.",
    )
    data = {
        "task_id": "task_code_review",
        "provider": "openai",
        "model": "test-model",
        "payload_sha256": digest,
        "max_payload_bytes": byte_count,
        "expires_at": (NOW + timedelta(days=5)).isoformat(),
        "max_uses": 1,
        "approval_reference": "owner-data-review-2026-001",
    }
    data.update(overrides)
    return data


def test_data_sharing_grants_require_separate_owner_admin_key(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/provider-data-sharing/grants",
            json=payload(),
            headers={"Authorization": "Bearer ordinary-app-secret"},
        )
    assert response.status_code == 401


def test_owner_grant_is_exact_and_does_not_persist_prompt_text(monkeypatch, tmp_path):
    ledger = setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        created = client.post(
            "/v1/owner/provider-data-sharing/grants",
            json=payload(),
            headers=headers(),
        )
        listed = client.get(
            "/v1/owner/provider-data-sharing/grants",
            headers=headers(),
        )
        events = client.get(
            "/v1/owner/provider-data-sharing/events",
            headers=headers(),
        )

    assert created.status_code == 201
    grant = created.json()
    assert grant["task_id"] == "task_code_review"
    assert grant["approved_by"] == "configured-human-owner"
    assert grant["note"].startswith("This authorizes only the exact prompt hash")
    assert listed.status_code == 200
    assert listed.json()["count"] == 1
    assert events.status_code == 200
    assert events.json()["count"] == 1

    executor = ProviderDataSharingExecutor(ledger)
    from ai_company.llm.contracts import GenerationRequest

    approved_request = GenerationRequest(
        "Review only these two files.",
        "Private source excerpt, exact approved bytes.",
        128,
    )
    permit = executor.authorize(
        "openai", "test-model", approved_request, "task_code_review", now=NOW
    )
    assert permit.grant_id == grant["grant_id"]
    assert permit.use_number == 1

    with ledger._connect() as connection:
        rows = connection.execute(
            "SELECT details_json FROM provider_data_share_events"
        ).fetchall()
    persisted = " ".join(row["details_json"] for row in rows)
    assert "Private source excerpt" not in persisted
    assert "Review only these two files" not in persisted


def test_owner_data_share_grant_rejects_invalid_digest_and_extra_prompt_fields(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        bad_digest = client.post(
            "/v1/owner/provider-data-sharing/grants",
            json=payload(payload_sha256="not-a-digest"),
            headers=headers(),
        )
        raw_prompt = client.post(
            "/v1/owner/provider-data-sharing/grants",
            json={**payload(), "prompt": "Do not persist this text"},
            headers=headers(),
        )
    assert bad_digest.status_code == 422
    assert raw_prompt.status_code == 422


def test_owner_can_revoke_data_share_grant_and_executor_then_denies(monkeypatch, tmp_path):
    ledger = setup_owner(monkeypatch, tmp_path)
    from ai_company.llm.contracts import GenerationRequest

    approved_request = GenerationRequest(
        "Review only these two files.",
        "Private source excerpt, exact approved bytes.",
        128,
    )
    with TestClient(api.app) as client:
        created = client.post(
            "/v1/owner/provider-data-sharing/grants",
            json=payload(),
            headers=headers(),
        )
        grant_id = created.json()["grant_id"]
        revoked = client.post(
            f"/v1/owner/provider-data-sharing/grants/{grant_id}/revoke",
            headers=headers(),
        )
    assert created.status_code == 201
    assert revoked.status_code == 200
    assert revoked.json()["revoked"] is True

    executor = ProviderDataSharingExecutor(ledger)
    from ai_company.llm.data_sharing import DataShareNotAuthorized
    import pytest

    with pytest.raises(DataShareNotAuthorized):
        executor.authorize(
            "openai", "test-model", approved_request, "task_code_review", now=NOW
        )


def test_owner_data_share_route_rejects_provider_without_a_v1_model_adapter(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/provider-data-sharing/grants",
            json=payload(provider="anthropic"),
            headers=headers(),
        )
    assert response.status_code == 422
