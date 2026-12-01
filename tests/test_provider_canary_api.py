from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.config import ProviderConfig
from ai_company.provider_canary import OPENAI_OFFICIAL_BASE_URL
from ai_company.provider_canary_execution import (
    CanaryExecutionBlocked,
    OpenAICanaryExecutionLedger,
)


OWNER_KEY = "owner-admin-canary-api-test-key-" + "x" * 24
APP_KEY = "ordinary-api-key-canary-api-test"
ACTOR = "canary-api-test-owner"
MODEL = "gpt-canary-api-test"


def configured_settings():
    return replace(
        api.settings,
        app_env="development",
        app_api_key=APP_KEY,
        owner_admin_api_key=OWNER_KEY,
        owner_approver_id=ACTOR,
        demo_mode=True,
        embedded_worker_enabled=False,
        provider_connectivity_canary_enabled=True,
        providers={
            "openai": ProviderConfig(
                name="openai",
                base_url=OPENAI_OFFICIAL_BASE_URL,
                api_key="canary-api-private-key",
                model=MODEL,
            )
        },
        provider_spend_project_id="canary-api-project",
    )


def ready_preflight():
    return {
        "provider": "openai",
        "model": MODEL,
        "official_endpoint_matches": True,
        "credential_configured": True,
        "payload_sha256": "a" * 64,
        "payload_bytes": 180,
        "ready_for_owner_review": True,
        "execution_implemented": True,
        "execution_available": True,
        "provider_calls_enabled": False,
        "rate_card": {
            "rate_card_id": "test-rate-card-id",
            "estimated_max_reservation_micro_usd": 1234,
        },
        "blockers": [],
    }


def install_test_runtime(monkeypatch, tmp_path):
    test_settings = configured_settings()
    ledger = OpenAICanaryExecutionLedger(str(tmp_path / "owner-canary-api.sqlite3"))
    monkeypatch.setattr(api, "settings", test_settings)
    monkeypatch.setattr(api, "openai_canary_execution_ledger", ledger)
    monkeypatch.setattr(
        api,
        "provider_spend_admin",
        SimpleNamespace(
            list_rate_cards=lambda limit=1000: [],
            list_limits=lambda: [],
            list_unresolved=lambda limit=1000: [],
            get_reservation=lambda reservation_id: None,
        ),
    )
    monkeypatch.setattr(
        api,
        "provider_data_sharing_admin",
        SimpleNamespace(list_grants=lambda limit=1000: []),
    )
    preflight_calls = []

    def build_preflight():
        preflight_calls.append(True)
        return ready_preflight()

    monkeypatch.setattr(api, "_build_owner_openai_canary_preflight", build_preflight)
    return test_settings, ledger, preflight_calls


def owner_headers(test_settings):
    return {"Authorization": f"Bearer {test_settings.owner_admin_api_key}"}


def test_execute_route_requires_owner_auth_and_exact_confirmation_phrase(
    monkeypatch, tmp_path
):
    test_settings, ledger, _ = install_test_runtime(monkeypatch, tmp_path)
    executed = []

    async def fake_execute(*args, **kwargs):
        executed.append(kwargs)
        return {"run_id": "run-001", "status": "completed"}

    monkeypatch.setattr(api, "execute_openai_canary", fake_execute)

    with TestClient(api.app) as client:
        denied = client.post(
            "/v1/owner/providers/openai-canary/execute",
            headers={"Authorization": f"Bearer {APP_KEY}"},
            json={
                "idempotency_key": "canary-api-key-0001",
                "confirmed_model": MODEL,
                "confirmed_rate_card_id": "test-rate-card-id",
                "max_authorized_cost_micro_usd": 1234,
                "authorization_phrase": "AUTHORIZE_ONE_OPENAI_CANARY_CALL",
            },
        )
        missing_confirmation = client.post(
            "/v1/owner/providers/openai-canary/execute",
            headers=owner_headers(test_settings),
            json={
                "idempotency_key": "canary-api-key-0002",
                "confirmed_model": MODEL,
                "confirmed_rate_card_id": "test-rate-card-id",
                "max_authorized_cost_micro_usd": 1234,
                "authorization_phrase": "yes",
            },
        )
        accepted = client.post(
            "/v1/owner/providers/openai-canary/execute",
            headers=owner_headers(test_settings),
            json={
                "idempotency_key": "canary-api-key-0003",
                "confirmed_model": MODEL,
                "confirmed_rate_card_id": "test-rate-card-id",
                "max_authorized_cost_micro_usd": 1234,
                "authorization_phrase": "AUTHORIZE_ONE_OPENAI_CANARY_CALL",
            },
        )

    assert denied.status_code == 401
    assert missing_confirmation.status_code == 422
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "completed"
    assert len(executed) == 1
    assert executed[0]["actor"] == ACTOR
    assert executed[0]["idempotency_key"] == "canary-api-key-0003"
    assert executed[0]["ledger"] is ledger
    assert accepted.headers["cache-control"] == "no-store, private"


def test_owner_confirmation_must_match_exact_model_and_max_reservation(
    monkeypatch, tmp_path
):
    test_settings, _, _ = install_test_runtime(monkeypatch, tmp_path)
    execution_calls = []

    async def fake_execute(*args, **kwargs):
        execution_calls.append((args, kwargs))
        return {"status": "must-not-run"}

    monkeypatch.setattr(api, "execute_openai_canary", fake_execute)

    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/providers/openai-canary/execute",
            headers=owner_headers(test_settings),
            json={
                "idempotency_key": "canary-api-key-0006",
                "confirmed_model": "different-model",
                "confirmed_rate_card_id": "test-rate-card-id",
                "max_authorized_cost_micro_usd": 1234,
                "authorization_phrase": "AUTHORIZE_ONE_OPENAI_CANARY_CALL",
            },
        )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "openai_canary_owner_confirmation_mismatch"
    assert execution_calls == []


def test_owner_confirmation_rejects_changed_rate_card_or_cost_cap(
    monkeypatch, tmp_path
):
    test_settings, _, _ = install_test_runtime(monkeypatch, tmp_path)
    execution_calls = []

    async def fake_execute(*args, **kwargs):
        execution_calls.append((args, kwargs))
        return {"status": "must-not-run"}

    monkeypatch.setattr(api, "execute_openai_canary", fake_execute)

    with TestClient(api.app) as client:
        wrong_rate_card = client.post(
            "/v1/owner/providers/openai-canary/execute",
            headers=owner_headers(test_settings),
            json={
                "idempotency_key": "canary-api-key-0007",
                "confirmed_model": MODEL,
                "confirmed_rate_card_id": "different-rate-card",
                "max_authorized_cost_micro_usd": 1234,
                "authorization_phrase": "AUTHORIZE_ONE_OPENAI_CANARY_CALL",
            },
        )
        wrong_cost = client.post(
            "/v1/owner/providers/openai-canary/execute",
            headers=owner_headers(test_settings),
            json={
                "idempotency_key": "canary-api-key-0008",
                "confirmed_model": MODEL,
                "confirmed_rate_card_id": "test-rate-card-id",
                "max_authorized_cost_micro_usd": 1235,
                "authorization_phrase": "AUTHORIZE_ONE_OPENAI_CANARY_CALL",
            },
        )

    assert wrong_rate_card.status_code == 409
    assert wrong_cost.status_code == 409
    assert execution_calls == []


def test_execute_route_rebuilds_preflight_and_blocks_before_execution(
    monkeypatch, tmp_path
):
    test_settings, _, preflight_calls = install_test_runtime(monkeypatch, tmp_path)
    blocked = ready_preflight()
    blocked["execution_available"] = False
    blocked["blockers"] = ["openai_canary_feature_flag_disabled"]
    monkeypatch.setattr(
        api,
        "_build_owner_openai_canary_preflight",
        lambda: (preflight_calls.append(True) or blocked),
    )
    execution_calls = []

    async def fake_execute(*args, **kwargs):
        execution_calls.append((args, kwargs))
        raise CanaryExecutionBlocked("openai_canary_feature_flag_disabled")

    monkeypatch.setattr(api, "execute_openai_canary", fake_execute)

    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/providers/openai-canary/execute",
            headers=owner_headers(test_settings),
            json={
                "idempotency_key": "canary-api-key-0004",
                "confirmed_model": MODEL,
                "confirmed_rate_card_id": "test-rate-card-id",
                "max_authorized_cost_micro_usd": 1234,
                "authorization_phrase": "AUTHORIZE_ONE_OPENAI_CANARY_CALL",
            },
        )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "openai_canary_preflight_blocked"
    assert preflight_calls == [True]
    assert len(execution_calls) == 1
    assert execution_calls[0][0][1] == blocked


def test_run_and_append_only_event_inspection_are_owner_only_and_no_store(
    monkeypatch, tmp_path
):
    test_settings, ledger, _ = install_test_runtime(monkeypatch, tmp_path)
    run_id = ledger.claim(
        idempotency_key="canary-api-history-key-0001",
        actor=ACTOR,
        model=MODEL,
        payload_sha256="b" * 64,
    )

    with TestClient(api.app) as client:
        denied = client.get(
            "/v1/owner/providers/openai-canary/runs",
            headers={"Authorization": f"Bearer {APP_KEY}"},
        )
        listed = client.get(
            "/v1/owner/providers/openai-canary/runs",
            headers=owner_headers(test_settings),
        )
        detail = client.get(
            f"/v1/owner/providers/openai-canary/runs/{run_id}",
            headers=owner_headers(test_settings),
        )
        events = client.get(
            f"/v1/owner/providers/openai-canary/runs/{run_id}/events",
            headers=owner_headers(test_settings),
        )

    assert denied.status_code == 401
    assert listed.status_code == 200
    assert listed.json()["count"] == 1
    assert detail.status_code == 200
    assert detail.json()["payload_sha256"] == "b" * 64
    assert events.status_code == 200
    assert events.json()["events"][0]["event_type"] == "canary_execution_claimed"
    assert detail.headers["cache-control"] == "no-store, private"
    assert events.headers["cache-control"] == "no-store, private"
    assert "canary-api-private-key" not in detail.text
    assert "system_prompt" not in detail.text


def test_unknown_run_is_not_found_and_provider_errors_return_safe_reconciliation_state(
    monkeypatch, tmp_path
):
    test_settings, ledger, _ = install_test_runtime(monkeypatch, tmp_path)

    async def fake_failure(*args, **kwargs):
        run_id = ledger.claim(
            idempotency_key=kwargs["idempotency_key"],
            actor=kwargs["actor"],
            model=MODEL,
            payload_sha256="c" * 64,
        )
        reservation = SimpleNamespace(
            reservation_id="reservation-for-api-failure",
            provider="openai",
            model=MODEL,
            task_id="openai_connectivity_canary",
            idempotency_key="openai-canary:canary-api-key-0005",
            max_cost_micro_usd=1234,
        )
        ledger.record_reservation(
            run_id, reservation, rate_card_id="test-rate-card-id"
        )
        ledger.record_dispatch(run_id, reservation)
        ledger.record_failure(run_id, "request_failed", 12)
        from ai_company.llm.contracts import ProviderError
        raise ProviderError("openai", "request_failed")

    monkeypatch.setattr(api, "execute_openai_canary", fake_failure)

    with TestClient(api.app) as client:
        unknown = client.get(
            "/v1/owner/providers/openai-canary/runs/not-a-run",
            headers=owner_headers(test_settings),
        )
        failed = client.post(
            "/v1/owner/providers/openai-canary/execute",
            headers=owner_headers(test_settings),
            json={
                "idempotency_key": "canary-api-key-0005",
                "confirmed_model": MODEL,
                "confirmed_rate_card_id": "test-rate-card-id",
                "max_authorized_cost_micro_usd": 1234,
                "authorization_phrase": "AUTHORIZE_ONE_OPENAI_CANARY_CALL",
            },
        )

    assert unknown.status_code == 404
    assert failed.status_code == 502
    assert failed.json()["detail"]["code"] == "request_failed"
    assert failed.json()["detail"]["status"] == "reconciliation_required"
    assert failed.json()["detail"]["reconciliation_required"] is True
