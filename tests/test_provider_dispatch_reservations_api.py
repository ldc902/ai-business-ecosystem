from dataclasses import replace

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.provider_dispatch import ProviderDispatchPolicyLedger


OWNER_KEY = "provider-reservation-audit-owner-" + "x" * 32
APP_KEY = "ordinary-provider-reservation-app"


def setup_api(monkeypatch, tmp_path):
    ledger = ProviderDispatchPolicyLedger(str(tmp_path / "provider-reservation-api.sqlite3"))
    monkeypatch.setattr(api, "provider_dispatch_policy_ledger", ledger)
    monkeypatch.setattr(
        api,
        "settings",
        replace(
            api.settings,
            app_env="development",
            app_api_key=APP_KEY,
            owner_admin_api_key=OWNER_KEY,
            owner_approver_id="provider-reservation-owner",
            demo_mode=True,
            embedded_worker_enabled=False,
        ),
    )
    return ledger


def headers(token):
    return {"Authorization": f"Bearer {token}"}


def test_provider_reservation_audit_routes_require_owner_and_are_no_store(
    monkeypatch, tmp_path
):
    setup_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        no_auth = client.get("/v1/owner/provider-dispatch/reservations")
        ordinary = client.get(
            "/v1/owner/provider-dispatch/reservations",
            headers=headers(APP_KEY),
        )
        empty = client.get(
            "/v1/owner/provider-dispatch/reservations",
            headers=headers(OWNER_KEY),
        )
        bad_filter = client.get(
            "/v1/owner/provider-dispatch/reservations?status=running",
            headers=headers(OWNER_KEY),
        )
        missing_detail = client.get(
            "/v1/owner/provider-dispatch/reservations/not-a-reservation",
            headers=headers(OWNER_KEY),
        )

    assert no_auth.status_code == 401
    assert ordinary.status_code == 401
    assert empty.status_code == 200
    assert empty.headers["cache-control"] == "no-store, max-age=0"
    assert empty.headers["pragma"] == "no-cache"
    assert empty.json()["count"] == 0
    assert empty.json()["provider_dispatch_enabled"] is False
    assert empty.json()["execution_enabled"] is False
    assert bad_filter.status_code == 422
    assert missing_detail.status_code == 404
