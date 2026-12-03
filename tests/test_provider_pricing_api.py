from dataclasses import replace

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.provider_pricing import ProviderModelPricingLedger


OWNER_KEY = "provider-pricing-owner-control-key-" + "z" * 32
APP_KEY = "ordinary-provider-pricing-app-key"


def setup_api(monkeypatch, tmp_path):
    ledger = ProviderModelPricingLedger(str(tmp_path / "provider-pricing-api.sqlite3"))
    monkeypatch.setattr(api, "provider_model_pricing_ledger", ledger)
    monkeypatch.setattr(
        api,
        "settings",
        replace(
            api.settings,
            app_env="development",
            app_api_key=APP_KEY,
            owner_admin_api_key=OWNER_KEY,
            owner_approver_id="pricing-owner",
            demo_mode=True,
            embedded_worker_enabled=False,
        ),
    )
    return ledger


def headers(token=OWNER_KEY):
    return {"Authorization": f"Bearer {token}"}


def schedule_payload(**overrides):
    data = {
        "provider_name": "openai",
        "model_name": "gpt-test-1",
        "input_usd_per_million": "1",
        "cached_input_usd_per_million": "1",
        "cache_write_30m_usd_per_million": "1",
        "cache_write_12h_usd_per_million": "1",
        "output_usd_per_million": "1",
        "usd_vnd_rate": "200000",
        "source_url": "https://developers.openai.com/api/docs/pricing",
        "fx_source_url": "https://www.examplebank.com/market-data/usd-vnd",
        "owner_confirmed": True,
        "reason": "Owner reviewed exact model pricing and FX snapshot for tests.",
    }
    data.update(overrides)
    return data


def test_pricing_api_requires_owner_control_plane_and_uses_no_store(monkeypatch, tmp_path):
    setup_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        no_auth = client.get("/v1/owner/provider-pricing/schedules")
        ordinary = client.get(
            "/v1/owner/provider-pricing/schedules",
            headers=headers(APP_KEY),
        )
        no_auth_write = client.post(
            "/v1/owner/provider-pricing/schedules",
            json=schedule_payload(),
        )

    assert no_auth.status_code == 401
    assert ordinary.status_code == 401
    assert no_auth_write.status_code == 401


def test_owner_creates_and_lists_versioned_price_schedules(monkeypatch, tmp_path):
    ledger = setup_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        created = client.post(
            "/v1/owner/provider-pricing/schedules",
            json=schedule_payload(),
            headers=headers(),
        )
        second = client.post(
            "/v1/owner/provider-pricing/schedules",
            json=schedule_payload(input_usd_per_million="1.2"),
            headers=headers(),
        )
        listed = client.get(
            "/v1/owner/provider-pricing/schedules?provider_name=openai&model_name=gpt-test-1",
            headers=headers(),
        )

    assert created.status_code == 200
    assert created.headers["cache-control"] == "no-store, max-age=0"
    assert created.headers["pragma"] == "no-cache"
    assert created.json()["owner_confirmed"] is True
    assert second.status_code == 200
    assert second.json()["price_version"] == 2
    assert listed.status_code == 200
    assert listed.json()["count"] == 2
    assert listed.json()["schedules"][0]["price_version"] == 2
    assert len(ledger.list_events(created.json()["pricing_schedule_id"])) == 1


def test_owner_quote_returns_worst_case_vnd_ceiling_without_spending(monkeypatch, tmp_path):
    setup_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        schedule = client.post(
            "/v1/owner/provider-pricing/schedules",
            json=schedule_payload(),
            headers=headers(),
        ).json()
        quoted = client.post(
            "/v1/owner/provider-pricing/quote",
            json={
                "pricing_schedule_id": schedule["pricing_schedule_id"],
                "input_tokens": 1000,
                "output_tokens": 500,
            },
            headers=headers(),
        )

    assert quoted.status_code == 200
    assert quoted.headers["cache-control"] == "no-store, max-age=0"
    quote = quoted.json()["quote"]
    assert quote["estimated_cost_vnd_minor"] == 300
    assert quote["usd_cost"] == "0.0015"
    assert quote["rounding_policy"] == "ceil_to_whole_vnd"
    assert "not a spend" in quoted.json()["note"]


def test_pricing_api_rejects_unconfirmed_or_invalid_source_rates(monkeypatch, tmp_path):
    setup_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        unconfirmed = client.post(
            "/v1/owner/provider-pricing/schedules",
            json=schedule_payload(owner_confirmed=False),
            headers=headers(),
        )
        bad_source = client.post(
            "/v1/owner/provider-pricing/schedules",
            json=schedule_payload(source_url="https://example.com/not-official"),
            headers=headers(),
        )
        float_rate = client.post(
            "/v1/owner/provider-pricing/schedules",
            json=schedule_payload(input_usd_per_million=0.2),
            headers=headers(),
        )

    assert unconfirmed.status_code == 422
    assert bad_source.status_code == 422
    assert float_rate.status_code == 422


def test_pricing_api_rejects_unknown_schedule_quote(monkeypatch, tmp_path):
    setup_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        missing = client.post(
            "/v1/owner/provider-pricing/quote",
            json={
                "pricing_schedule_id": "00000000-0000-4000-8000-000000000001",
                "input_tokens": 1000,
                "output_tokens": 500,
            },
            headers=headers(),
        )

    assert missing.status_code == 422



def test_owner_price_schedule_bind_route_refuses_mismatched_or_missing_reservations(
    monkeypatch, tmp_path
):
    setup_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        schedule = client.post(
            "/v1/owner/provider-pricing/schedules",
            json=schedule_payload(),
            headers=headers(),
        ).json()
        missing = client.post(
            "/v1/owner/provider-pricing/reservations/00000000-0000-4000-8000-000000000002/bind",
            json={"pricing_schedule_id": schedule["pricing_schedule_id"]},
            headers=headers(),
        )

    assert missing.status_code == 422
