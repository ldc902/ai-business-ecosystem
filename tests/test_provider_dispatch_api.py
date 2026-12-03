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


def reservation_payload(**overrides):
    values = {
        "run_id": "9b5f3e1e-8d43-4b45-9c0d-4bd1d6a7f281",
        "data_classification": "public_business_information",
        "provider_sharing_consent": True,
        "requested_input_tokens": 20_000,
        "requested_output_tokens": 1_000,
        "estimated_cost_vnd_minor": 2500,
        "approval_id": "e11b1b8e-84aa-49a2-a9e7-9715c1e4d9a7",
        "idempotency_key": "provider-run-reserve-stage88-001",
    }
    values.update(overrides)
    return values


def test_provider_reservation_route_requires_owner_control_plane(monkeypatch, tmp_path):
    setup_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        missing = client.post(
            "/v1/owner/provider-dispatch/reservations",
            json=reservation_payload(),
        )
        ordinary = client.post(
            "/v1/owner/provider-dispatch/reservations",
            json=reservation_payload(),
            headers={"Authorization": f"Bearer {APP_KEY}"},
        )
    assert missing.status_code == 401
    assert ordinary.status_code == 401


def test_owner_reserves_exact_source_bound_request_without_provider_execution(
    monkeypatch, tmp_path
):
    setup_api(monkeypatch, tmp_path)
    owner_id = "provider-reservation-owner"
    monkeypatch.setattr(
        api,
        "settings",
        replace(api.settings, owner_approver_id=owner_id),
    )

    class FakeRuns:
        def get_run(self, run_id):
            assert run_id == reservation_payload()["run_id"]
            return {
                "run_id": run_id,
                "agent_id": "implementer",
                "status": "running",
            }

    calls = []

    class FakeCoordinator:
        def reserve(self, **kwargs):
            calls.append(kwargs)
            return {
                "reservation_id": "4d99c4ab-8b4a-4b3d-a1a2-7f79d2d7e134",
                "run_id": kwargs["run_id"],
                "provider_name": "openai",
                "model_name": "gpt-test-1",
                "agent_id": kwargs["authenticated_agent_id"],
                "status": "reserved",
                "estimated_cost_vnd_minor": kwargs["estimated_cost_vnd_minor"],
            }

    monkeypatch.setattr(api, "agent_run_ledger", FakeRuns())
    monkeypatch.setattr(api, "provider_dispatch_coordinator", FakeCoordinator())
    monkeypatch.setattr(api, "approval_executor", object())

    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/provider-dispatch/reservations",
            json=reservation_payload(),
            headers=owner_headers(),
        )

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store, max-age=0"
    assert response.headers["pragma"] == "no-cache"
    result = response.json()
    assert result["status"] == "reserved"
    assert result["provider_name"] == "openai"
    assert result["agent_id"] == "implementer"
    assert result["credential_handoff_enabled"] is False
    assert result["provider_request_sent"] is False
    assert result["provider_dispatch_enabled"] is False
    assert result["execution_enabled"] is False
    assert len(calls) == 1
    assert calls[0]["approval_id"] == reservation_payload()["approval_id"]
    assert calls[0]["authenticated_agent_id"] == "implementer"
    assert calls[0]["provider_sharing_consent"] is True
    assert calls[0]["actor"] == owner_id
    assert calls[0]["idempotency_key"] == reservation_payload()["idempotency_key"]


def test_provider_reservation_route_rejects_missing_run_and_never_calls_coordinator(
    monkeypatch, tmp_path
):
    setup_api(monkeypatch, tmp_path)

    class FakeRuns:
        def get_run(self, run_id):
            return None

    class NeverCalledCoordinator:
        def reserve(self, **kwargs):
            raise AssertionError("A missing run must not reach the reservation coordinator.")

    monkeypatch.setattr(api, "agent_run_ledger", FakeRuns())
    monkeypatch.setattr(api, "provider_dispatch_coordinator", NeverCalledCoordinator())

    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/provider-dispatch/reservations",
            json=reservation_payload(),
            headers=owner_headers(),
        )

    assert response.status_code == 404


def test_provider_reservation_route_maps_owner_approval_or_budget_rejection_to_422(
    monkeypatch, tmp_path
):
    from ai_company.provider_dispatch_intent import ProviderDispatchIntentError

    setup_api(monkeypatch, tmp_path)

    class FakeRuns:
        def get_run(self, run_id):
            return {"run_id": run_id, "agent_id": "implementer", "status": "running"}

    class RejectingCoordinator:
        def reserve(self, **kwargs):
            raise ProviderDispatchIntentError("sensitive internal detail must not be exposed")

    monkeypatch.setattr(api, "agent_run_ledger", FakeRuns())
    monkeypatch.setattr(api, "provider_dispatch_coordinator", RejectingCoordinator())

    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/provider-dispatch/reservations",
            json=reservation_payload(),
            headers=owner_headers(),
        )

    assert response.status_code == 422
    assert "sensitive internal detail" not in response.text


def test_provider_reservation_request_rejects_unknown_fields_and_non_boolean_consent(
    monkeypatch, tmp_path
):
    setup_api(monkeypatch, tmp_path)
    invalid_consent = reservation_payload(provider_sharing_consent="true")
    with TestClient(api.app) as client:
        invalid = client.post(
            "/v1/owner/provider-dispatch/reservations",
            json=invalid_consent,
            headers=owner_headers(),
        )
        unknown = client.post(
            "/v1/owner/provider-dispatch/reservations",
            json={**reservation_payload(), "agent_id": "executive"},
            headers=owner_headers(),
        )

    assert invalid.status_code == 422
    assert unknown.status_code == 422
