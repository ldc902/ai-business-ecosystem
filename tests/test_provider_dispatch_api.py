from dataclasses import replace

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.provider_dispatch import ProviderDispatchPolicyLedger


OWNER_KEY = "provider-dispatch-owner-key-" + "q" * 32
APP_KEY = "ordinary-provider-policy-app-key"


def setup_api(monkeypatch, tmp_path):
    ledger = ProviderDispatchPolicyLedger(str(tmp_path / "provider-policy-api.sqlite3"))
    monkeypatch.setattr(api, "provider_dispatch_policy_ledger", ledger)
    monkeypatch.setattr(
        api,
        "settings",
        replace(
            api.settings,
            app_env="development",
            app_api_key=APP_KEY,
            owner_admin_api_key=OWNER_KEY,
            owner_approver_id="provider-policy-test-owner",
            demo_mode=True,
            embedded_worker_enabled=False,
        ),
    )
    return ledger


def owner_headers():
    return {"Authorization": f"Bearer {OWNER_KEY}"}


def policy_payload(**overrides):
    values = {
        "enabled": True,
        "allowed_models": ["gpt-test-1"],
        "allowed_agent_ids": ["research", "critic"],
        "allowed_data_classes": ["public_business_information"],
        "max_input_tokens_per_call": 80_000,
        "max_output_tokens_per_call": 4_000,
        "billing_limits_confirmed": True,
        "data_sharing_review_confirmed": True,
        "reason": "Owner reviewed the provider billing and data-sharing requirements.",
    }
    values.update(overrides)
    return values


def test_provider_policy_api_requires_the_separate_owner_control_plane(monkeypatch, tmp_path):
    setup_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        missing = client.get("/v1/owner/provider-dispatch/policies")
        app_key = client.get(
            "/v1/owner/provider-dispatch/policies",
            headers={"Authorization": f"Bearer {APP_KEY}"},
        )
        denied_write = client.put(
            "/v1/owner/provider-dispatch/policies/openai",
            json=policy_payload(),
        )
    assert missing.status_code == 401
    assert app_key.status_code == 401
    assert denied_write.status_code == 401


def test_owner_lists_default_deny_provider_policies(monkeypatch, tmp_path):
    setup_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        response = client.get(
            "/v1/owner/provider-dispatch/policies",
            headers=owner_headers(),
        )

    assert response.status_code == 200
    assert response.json()["count"] == 7
    assert all(
        policy["enabled"] is False
        for policy in response.json()["policies"]
    )
    assert response.json()["effective_provider_dispatch_enabled"] is False
    assert response.headers["cache-control"] == "no-store, max-age=0"
    assert response.headers["pragma"] == "no-cache"


def test_owner_configures_and_disables_provider_policy_without_enabling_runtime(
    monkeypatch, tmp_path
):
    ledger = setup_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        configured = client.put(
            "/v1/owner/provider-dispatch/policies/openai",
            json=policy_payload(),
            headers=owner_headers(),
        )
        detail = client.get(
            "/v1/owner/provider-dispatch/policies/openai",
            headers=owner_headers(),
        )
        events = client.get(
            "/v1/owner/provider-dispatch/policies/openai/events",
            headers=owner_headers(),
        )
        disabled = client.put(
            "/v1/owner/provider-dispatch/policies/openai",
            json=policy_payload(
                enabled=False,
                allowed_models=[],
                allowed_agent_ids=[],
                allowed_data_classes=[],
                max_input_tokens_per_call=0,
                max_output_tokens_per_call=0,
                billing_limits_confirmed=False,
                data_sharing_review_confirmed=False,
                reason="Owner disables the policy while credentials and pricing are reviewed.",
            ),
            headers=owner_headers(),
        )

    assert configured.status_code == 200
    assert configured.json()["enabled"] is True
    assert configured.json()["effective_provider_dispatch_enabled"] is False
    assert detail.status_code == 200
    assert detail.json()["allowed_models"] == ["gpt-test-1"]
    assert detail.json()["effective_provider_dispatch_enabled"] is False
    assert events.status_code == 200
    assert events.json()["count"] == 1
    assert disabled.status_code == 200
    assert disabled.json()["enabled"] is False
    assert len(ledger.list_events("openai")) == 2


def test_provider_policy_api_rejects_enablement_without_required_attestations(
    monkeypatch, tmp_path
):
    setup_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        missing_billing = client.put(
            "/v1/owner/provider-dispatch/policies/openai",
            json=policy_payload(billing_limits_confirmed=False),
            headers=owner_headers(),
        )
        missing_data_review = client.put(
            "/v1/owner/provider-dispatch/policies/openai",
            json=policy_payload(data_sharing_review_confirmed=False),
            headers=owner_headers(),
        )

    assert missing_billing.status_code == 422
    assert missing_data_review.status_code == 422


def test_provider_policy_api_rejects_sensitive_data_classes_and_unknown_providers(
    monkeypatch, tmp_path
):
    setup_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        sensitive = client.put(
            "/v1/owner/provider-dispatch/policies/openai",
            json=policy_payload(allowed_data_classes=["personal_or_sensitive"]),
            headers=owner_headers(),
        )
        unknown = client.put(
            "/v1/owner/provider-dispatch/policies/unknown_provider",
            json=policy_payload(),
            headers=owner_headers(),
        )
        detail_unknown = client.get(
            "/v1/owner/provider-dispatch/policies/unknown_provider",
            headers=owner_headers(),
        )

    assert sensitive.status_code == 422
    assert unknown.status_code == 422
    assert detail_unknown.status_code == 422
