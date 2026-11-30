from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.llm.contracts import GenerationRequest, TokenUsage
from ai_company.llm.spend_ledger import ProviderSpendAdmin, ProviderSpendExecutor, ProviderSpendLedger


OWNER_KEY = "owner-provider-spend-secret-" + "x" * 40
NOW = datetime(2026, 11, 29, 1, 0, tzinfo=timezone.utc)


def setup_owner(monkeypatch, tmp_path):
    ledger = ProviderSpendLedger(str(tmp_path / "owner-provider-spend.sqlite3"))
    monkeypatch.setattr(api, "provider_spend_ledger", ledger)
    monkeypatch.setattr(api, "provider_spend_admin", ProviderSpendAdmin(ledger))
    from ai_company.llm.provider_observations import ProviderUsageObservationJournal
    monkeypatch.setattr(
        api,
        "provider_usage_observation_journal",
        ProviderUsageObservationJournal(str(tmp_path / "owner-provider-observations.sqlite3")),
    )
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
            openai_aggregate_reads_enabled=False,
            openai_admin_api_key="",
        ),
    )
    return ledger


def headers():
    return {"Authorization": f"Bearer {OWNER_KEY}"}


def rate_payload(**overrides):
    data = {
        "provider": "openai",
        "model": "test-model",
        "version": 1,
        "input_micro_usd_per_million": 1000000,
        "cached_input_micro_usd_per_million": 100000,
        "cache_write_micro_usd_per_million": 2500000,
        "cache_write_30m_micro_usd_per_million": 1250000,
        "cache_write_12h_micro_usd_per_million": 2500000,
        "output_micro_usd_per_million": 2000000,
        "pricing_source_url": "https://openai.com/api/pricing/",
        "pricing_review_reference": "pricing-review-2026-001",
        "valid_from": (NOW - timedelta(minutes=1)).isoformat(),
        "expires_at": (NOW + timedelta(days=7)).isoformat(),
    }
    data.update(overrides)
    return data


def test_provider_spend_admin_rejects_regular_application_key(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        response = client.get(
            "/v1/owner/provider-spend/rate-cards",
            headers={"Authorization": "Bearer ordinary-app-secret"},
        )
    assert response.status_code == 401


def test_owner_rate_card_requires_official_source_and_records_owner_review(monkeypatch, tmp_path):
    ledger = setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        created = client.post(
            "/v1/owner/provider-spend/rate-cards",
            json=rate_payload(),
            headers=headers(),
        )
        listed = client.get(
            "/v1/owner/provider-spend/rate-cards",
            headers=headers(),
        )

    assert created.status_code == 201
    body = created.json()
    assert body["provider"] == "openai"
    assert body["pricing_reviewed_by"] == "configured-human-owner"
    assert body["pricing_reviewed_at"].startswith(datetime.now(timezone.utc).strftime("%Y-%m-%dT"))
    assert listed.status_code == 200
    assert listed.json()["count"] == 1
    assert listed.json()["rate_cards"][0]["pricing_review_reference"] == "pricing-review-2026-001"

    with ledger._connect() as connection:
        row = connection.execute("SELECT COUNT(*) AS n FROM provider_spend_events").fetchone()
    assert row["n"] == 1


def deepseek_rate_payload(**overrides):
    return rate_payload(
        provider="deepseek",
        model="deepseek-flash",
        input_micro_usd_per_million=300000,
        cached_input_micro_usd_per_million=6000,
        cache_write_micro_usd_per_million=0,
        cache_write_30m_micro_usd_per_million=0,
        cache_write_12h_micro_usd_per_million=0,
        output_micro_usd_per_million=1200000,
        off_peak_input_micro_usd_per_million=150000,
        off_peak_cached_input_micro_usd_per_million=3000,
        off_peak_output_micro_usd_per_million=600000,
        pricing_source_url="https://api-docs.deepseek.com/quick_start/pricing/",
        pricing_review_reference="deepseek-pricing-review-2026-001",
        **overrides,
    )


def test_owner_rate_card_api_accepts_deepseek_peak_and_off_peak_prices(monkeypatch, tmp_path):
    ledger = setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        created = client.post(
            "/v1/owner/provider-spend/rate-cards",
            json=deepseek_rate_payload(),
            headers=headers(),
        )
        listed = client.get(
            "/v1/owner/provider-spend/rate-cards",
            headers=headers(),
        )

    assert created.status_code == 201
    body = created.json()
    assert body["provider"] == "deepseek"
    assert body["model"] == "deepseek-flash"
    assert body["off_peak_input_micro_usd_per_million"] == 150000
    assert body["off_peak_cached_input_micro_usd_per_million"] == 3000
    assert body["off_peak_output_micro_usd_per_million"] == 600000
    assert listed.status_code == 200
    assert listed.json()["rate_cards"][0]["off_peak_input_micro_usd_per_million"] == 150000

    with ledger._connect() as connection:
        row = connection.execute(
            "SELECT cache_write_micro_usd_per_million FROM provider_rate_cards WHERE provider='deepseek'"
        ).fetchone()
    assert row["cache_write_micro_usd_per_million"] == 0


def test_owner_rate_card_api_accepts_groq_with_non_billable_cache_write_zeroes(monkeypatch, tmp_path):
    ledger = setup_owner(monkeypatch, tmp_path)
    payload = rate_payload(
        provider="groq",
        model="groq-test-model",
        cached_input_micro_usd_per_million=1000000,
        cache_write_micro_usd_per_million=0,
        cache_write_30m_micro_usd_per_million=0,
        cache_write_12h_micro_usd_per_million=0,
        pricing_source_url="https://groq.com/pricing/",
        pricing_review_reference="groq-pricing-review-2026-001",
    )

    with TestClient(api.app) as client:
        created = client.post(
            "/v1/owner/provider-spend/rate-cards",
            json=payload,
            headers=headers(),
        )

    assert created.status_code == 201
    body = created.json()
    assert body["provider"] == "groq"
    assert body["cache_write_micro_usd_per_million"] == 0
    assert body["off_peak_input_micro_usd_per_million"] is None
    with ledger._connect() as connection:
        row = connection.execute(
            "SELECT provider, cache_write_micro_usd_per_million FROM provider_rate_cards"
        ).fetchone()
    assert row["provider"] == "groq"
    assert row["cache_write_micro_usd_per_million"] == 0


def test_owner_rate_card_api_rejects_deepseek_without_off_peak_prices(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    payload = deepseek_rate_payload()
    payload.pop("off_peak_input_micro_usd_per_million")
    payload.pop("off_peak_cached_input_micro_usd_per_million")
    payload.pop("off_peak_output_micro_usd_per_million")

    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/provider-spend/rate-cards",
            json=payload,
            headers=headers(),
        )

    assert response.status_code == 422


def test_owner_rate_card_rejects_non_official_or_query_bearing_url(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        wrong_host = client.post(
            "/v1/owner/provider-spend/rate-cards",
            json=rate_payload(pricing_source_url="https://openai.com.evil.example/pricing"),
            headers=headers(),
        )
        query_url = client.post(
            "/v1/owner/provider-spend/rate-cards",
            json=rate_payload(pricing_source_url="https://openai.com/api/pricing/?token=secret"),
            headers=headers(),
        )
    assert wrong_host.status_code == 422
    assert query_url.status_code == 422


def test_owner_budget_route_records_usd_micro_units_without_enabling_provider_calls(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        response = client.put(
            "/v1/owner/provider-spend/limits",
            json={
                "scope_type": "global",
                "scope_key": "global",
                "period": "per_call",
                "limit_micro_usd": 250000,
            },
            headers=headers(),
        )
        summary = client.get(
            "/v1/owner/provider-spend/summary",
            headers=headers(),
        )

    assert response.status_code == 200
    assert response.json()["limit_micro_usd"] == 250000
    assert response.json()["note"].startswith("This is an application reservation limit")
    assert summary.status_code == 200
    assert summary.json()["paid_provider_calls_enabled"] is False


def test_owner_model_budget_api_accepts_exact_provider_model_scope_and_rejects_bad_key(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        created = client.put(
            "/v1/owner/provider-spend/limits",
            json={
                "scope_type": "model",
                "scope_key": "openai|gpt-test-model",
                "period": "daily",
                "limit_micro_usd": 500000,
            },
            headers=headers(),
        )
        invalid = client.put(
            "/v1/owner/provider-spend/limits",
            json={
                "scope_type": "model",
                "scope_key": "openai|",
                "period": "daily",
                "limit_micro_usd": 500000,
            },
            headers=headers(),
        )

    assert created.status_code == 200
    assert created.json()["scope_type"] == "model"
    assert created.json()["scope_key"] == "openai|gpt-test-model"
    assert invalid.status_code == 422


def test_owner_can_inspect_and_reconcile_durable_usage_receipt_without_provider_call(
    monkeypatch, tmp_path
):
    ledger = setup_owner(monkeypatch, tmp_path)
    admin = ProviderSpendAdmin(ledger)
    admin.add_rate_card(
        provider="openai",
        model="test-model",
        version=1,
        input_micro_usd_per_million=1000000,
        cached_input_micro_usd_per_million=100000,
        cache_write_micro_usd_per_million=2500000,
        cache_write_30m_micro_usd_per_million=1250000,
        cache_write_12h_micro_usd_per_million=2500000,
        output_micro_usd_per_million=2000000,
        pricing_source_url="https://openai.com/api/pricing/",
        pricing_review_reference="pricing-review-receipt-api-001",
        pricing_reviewed_by="configured-human-owner",
        valid_from=NOW - timedelta(minutes=1),
        expires_at=NOW + timedelta(days=7),
        created_by="configured-human-owner",
        now=NOW,
    )
    for scope_type, scope_key, period in (
        ("global", "global", "per_call"),
        ("global", "global", "daily"),
        ("global", "global", "monthly"),
        ("provider", "openai", "daily"),
        ("provider", "openai", "monthly"),
        ("model", "openai|test-model", "daily"),
        ("model", "openai|test-model", "monthly"),
        ("task", "task_receipt_api", "per_task"),
    ):
        admin.set_limit(
            scope_type=scope_type,
            scope_key=scope_key,
            period=period,
            limit_micro_usd=1000000,
            configured_by="configured-human-owner",
            now=NOW,
        )
    held = ProviderSpendExecutor(ledger).reserve(
        "openai",
        "test-model",
        GenerationRequest("bounded system", "approved task payload", 128),
        "task_receipt_api",
        "receipt-api:1",
        now=NOW,
    )
    assert ProviderSpendExecutor(ledger).mark_dispatched(held, now=NOW) is True
    ledger._record_usage_receipt(
        held,
        TokenUsage(input_tokens=2, output_tokens=1, total_tokens=3),
        provider_request_id="req_owner_api_receipt_001",
        now=NOW,
    )

    with TestClient(api.app) as client:
        missing_auth = client.get("/v1/owner/provider-spend/usage-receipts/pending")
        ordinary_key = client.get(
            "/v1/owner/provider-spend/usage-receipts/pending",
            headers={"Authorization": "Bearer ordinary-app-secret"},
        )
        pending = client.get(
            "/v1/owner/provider-spend/usage-receipts/pending",
            headers=headers(),
        )
        receipt = client.get(
            f"/v1/owner/provider-spend/reservations/{held.reservation_id}/usage-receipt",
            headers=headers(),
        )
        invalid_reference = client.post(
            f"/v1/owner/provider-spend/reservations/{held.reservation_id}/reconcile-usage",
            json={"reconciliation_reference": "short"},
            headers=headers(),
        )
        reconciled = client.post(
            f"/v1/owner/provider-spend/reservations/{held.reservation_id}/reconcile-usage",
            json={"reconciliation_reference": "incident-2026-11-29-001"},
            headers=headers(),
        )
        replay = client.post(
            f"/v1/owner/provider-spend/reservations/{held.reservation_id}/reconcile-usage",
            json={"reconciliation_reference": "incident-2026-11-29-001"},
            headers=headers(),
        )
        admin.set_limit(
            scope_type="task",
            scope_key="task_receipt_missing",
            period="per_task",
            limit_micro_usd=1000000,
            configured_by="configured-human-owner",
            now=NOW,
        )
        missing_receipt_reservation = ProviderSpendExecutor(ledger).reserve(
            "openai",
            "test-model",
            GenerationRequest("bounded system", "approved task payload", 128),
            "task_receipt_missing",
            "receipt-api:missing",
            now=NOW,
        )
        no_receipt = client.post(
            f"/v1/owner/provider-spend/reservations/{missing_receipt_reservation.reservation_id}/reconcile-usage",
            json={"reconciliation_reference": "incident-2026-11-29-002"},
            headers=headers(),
        )

    assert missing_auth.status_code == 401
    assert ordinary_key.status_code == 401
    assert pending.status_code == 200
    assert pending.json()["count"] == 1
    assert pending.json()["receipts"][0]["reservation_id"] == held.reservation_id
    assert receipt.status_code == 200
    assert receipt.json()["receipt"]["integrity_status"] == "valid"
    assert receipt.json()["receipt"]["usage"]["input_tokens"] == 2
    assert receipt.json()["receipt"]["provider_request_id"] == "req_owner_api_receipt_001"
    assert receipt.json()["receipt"]["provider_client_request_id"].startswith("aibiz-")
    assert receipt.json()["receipt"]["pricing_snapshot"]["rate_card_id"]
    assert invalid_reference.status_code == 422
    assert reconciled.status_code == 200
    assert reconciled.json()["status"] == "committed"
    assert reconciled.json()["actual_cost_micro_usd"] == 4
    assert reconciled.json()["provider_call_made"] is False
    assert replay.status_code == 200
    assert replay.json()["status"] == "committed"
    assert no_receipt.status_code == 409
    assert admin.get_reservation(missing_receipt_reservation.reservation_id)["status"] == "reserved"
    assert admin.get_reservation(held.reservation_id)["status"] == "committed"
    with ledger._connect() as connection:
        events = connection.execute(
            "SELECT actor,details_json FROM provider_spend_events "
            "WHERE reservation_id=? AND event_type='reservation_settled'",
            (held.reservation_id,),
        ).fetchall()
    assert len(events) == 1
    assert events[0]["actor"] == "configured-human-owner"
    assert "incident-2026-11-29-001" in events[0]["details_json"]
    with ledger._connect() as connection:
        replay_events = connection.execute(
            "SELECT actor,details_json FROM provider_spend_events "
            "WHERE reservation_id=? AND event_type='usage_receipt_reconciliation_replayed'",
            (held.reservation_id,),
        ).fetchall()
    assert len(replay_events) == 1
    assert replay_events[0]["actor"] == "configured-human-owner"
    assert "incident-2026-11-29-001" in replay_events[0]["details_json"]


def test_owner_can_revoke_rate_card_and_inspect_unresolved_reservations(monkeypatch, tmp_path):
    ledger = setup_owner(monkeypatch, tmp_path)
    admin = ProviderSpendAdmin(ledger)
    card = admin.add_rate_card(
        provider="openai",
        model="test-model",
        version=1,
        input_micro_usd_per_million=1000000,
        cached_input_micro_usd_per_million=100000,
        cache_write_micro_usd_per_million=2500000,
        cache_write_30m_micro_usd_per_million=1250000,
        cache_write_12h_micro_usd_per_million=2500000,
        output_micro_usd_per_million=2000000,
        pricing_source_url="https://openai.com/api/pricing/",
        pricing_review_reference="pricing-review-2026-001",
        pricing_reviewed_by="configured-human-owner",
        valid_from=NOW - timedelta(minutes=1),
        expires_at=NOW + timedelta(days=7),
        created_by="configured-human-owner",
        now=NOW,
    )
    for scope_type, scope_key, period in (
        ("global", "global", "per_call"),
        ("global", "global", "daily"),
        ("global", "global", "monthly"),
        ("provider", "openai", "daily"),
        ("provider", "openai", "monthly"),
        ("model", "openai|test-model", "daily"),
        ("model", "openai|test-model", "monthly"),
        ("task", "task_dev_audit", "per_task"),
    ):
        admin.set_limit(
            scope_type=scope_type,
            scope_key=scope_key,
            period=period,
            limit_micro_usd=1000000,
            configured_by="configured-human-owner",
            now=NOW,
        )
    held = ProviderSpendExecutor(ledger).reserve(
        "openai",
        "test-model",
        GenerationRequest("system", "review", 128),
        "task_dev_audit",
        "owner-release-test",
        now=NOW,
    )

    with TestClient(api.app) as client:
        unresolved = client.get(
            "/v1/owner/provider-spend/reservations/unresolved",
            headers=headers(),
        )
        released = client.post(
            f"/v1/owner/provider-spend/reservations/{held.reservation_id}/release",
            json={"evidence_reference": "provider-console-case-2026-001"},
            headers=headers(),
        )
        revoked = client.post(
            f"/v1/owner/provider-spend/rate-cards/{card.rate_card_id}/revoke",
            headers=headers(),
        )

    assert unresolved.status_code == 200
    assert unresolved.json()["count"] == 1
    assert released.status_code == 200
    assert released.json()["released"] is True
    assert revoked.status_code == 200
    assert revoked.json()["revoked"] is True


def test_owner_can_list_configured_provider_spend_limits_without_enabling_calls(monkeypatch, tmp_path):
    ledger = setup_owner(monkeypatch, tmp_path)
    admin = ProviderSpendAdmin(ledger)
    configured = (
        ("global", "global", "per_call"),
        ("global", "global", "daily"),
        ("global", "global", "monthly"),
        ("provider", "openai", "daily"),
        ("provider", "openai", "monthly"),
        ("model", "openai|test-model", "daily"),
        ("model", "openai|test-model", "monthly"),
        ("task", "task_dev_audit", "per_task"),
    )
    for scope_type, scope_key, period in configured:
        admin.set_limit(
            scope_type=scope_type,
            scope_key=scope_key,
            period=period,
            limit_micro_usd=250000,
            configured_by="configured-human-owner",
            now=NOW,
        )

    with TestClient(api.app) as client:
        response = client.get(
            "/v1/owner/provider-spend/limits",
            headers=headers(),
        )

    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 8
    assert {
        (item["scope_type"], item["scope_key"], item["period"])
        for item in body["limits"]
    } == set(configured)
    assert all(item["limit_micro_usd"] == 250000 for item in body["limits"])
    assert "not provider account billing caps" in body["note"]


def test_owner_project_budget_api_accepts_safe_project_scope_and_rejects_invalid_values(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        created = client.put(
            "/v1/owner/provider-spend/limits",
            json={
                "scope_type": "project",
                "scope_key": "ai-business-ecosystem",
                "period": "daily",
                "limit_micro_usd": 750000,
            },
            headers=headers(),
        )
        invalid_key = client.put(
            "/v1/owner/provider-spend/limits",
            json={
                "scope_type": "project",
                "scope_key": "../other",
                "period": "daily",
                "limit_micro_usd": 750000,
            },
            headers=headers(),
        )
        invalid_period = client.put(
            "/v1/owner/provider-spend/limits",
            json={
                "scope_type": "project",
                "scope_key": "ai-business-ecosystem",
                "period": "per_task",
                "limit_micro_usd": 750000,
            },
            headers=headers(),
        )

    assert created.status_code == 200
    assert created.json()["scope_type"] == "project"
    assert created.json()["scope_key"] == "ai-business-ecosystem"
    assert invalid_key.status_code == 422
    assert invalid_period.status_code == 422

def prepare_dispatch_claimed_reservation(ledger, admin, *, task_id, idempotency_key):
    admin.add_rate_card(
        provider="openai",
        model="test-model",
        version=1,
        input_micro_usd_per_million=1_000_000,
        cached_input_micro_usd_per_million=100_000,
        cache_write_micro_usd_per_million=2_500_000,
        cache_write_30m_micro_usd_per_million=1_250_000,
        cache_write_12h_micro_usd_per_million=2_500_000,
        output_micro_usd_per_million=2_000_000,
        pricing_source_url="https://openai.com/api/pricing/",
        pricing_review_reference="owner-reconcile-api-pricing-001",
        pricing_reviewed_by="configured-human-owner",
        valid_from=NOW - timedelta(minutes=1),
        expires_at=NOW + timedelta(days=7),
        created_by="configured-human-owner",
        now=NOW,
    )
    for scope_type, scope_key, period in (
        ("global", "global", "per_call"),
        ("global", "global", "daily"),
        ("global", "global", "monthly"),
        ("provider", "openai", "daily"),
        ("provider", "openai", "monthly"),
        ("model", "openai|test-model", "daily"),
        ("model", "openai|test-model", "monthly"),
        ("task", task_id, "per_task"),
    ):
        admin.set_limit(
            scope_type=scope_type,
            scope_key=scope_key,
            period=period,
            limit_micro_usd=1_000_000,
            configured_by="configured-human-owner",
            now=NOW,
        )
    executor = ProviderSpendExecutor(ledger)
    held = executor.reserve(
        "openai",
        "test-model",
        GenerationRequest("bounded system", "public approved task", 128),
        task_id,
        idempotency_key,
        now=NOW,
    )
    assert executor.mark_dispatched(held, now=NOW) is True
    return held


def test_owner_reconciliation_case_api_imports_provider_confirmed_usage_without_provider_io(
    monkeypatch, tmp_path
):
    ledger = setup_owner(monkeypatch, tmp_path)
    admin = ProviderSpendAdmin(ledger)
    held = prepare_dispatch_claimed_reservation(
        ledger,
        admin,
        task_id="task_reconcile_api",
        idempotency_key="owner-reconcile-api:usage",
    )
    evidence_payload = {
        "evidence_source": "provider_usage_export",
        "disposition": "usage_confirmed",
        "evidence_reference": "provider-export-api-usage-001",
        "provider_request_id": "chatcmpl-api-evidence-001",
        "checked_at": NOW.isoformat(),
        "usage": {
            "input_tokens": 2,
            "output_tokens": 2,
            "total_tokens": 4,
            "cached_input_tokens": 0,
            "cache_write_input_tokens": 0,
            "cache_write_30m_tokens": None,
            "cache_write_12h_tokens": None,
            "reasoning_output_tokens": 0,
        },
    }

    with TestClient(api.app) as client:
        denied = client.get("/v1/owner/provider-spend/reconciliation-cases")
        ordinary_key = client.get(
            "/v1/owner/provider-spend/reconciliation-cases",
            headers={"Authorization": "Bearer ordinary-app-secret"},
        )
        cases = client.get(
            "/v1/owner/provider-spend/reconciliation-cases",
            headers=headers(),
        )
        recorded = client.post(
            f"/v1/owner/provider-spend/reservations/{held.reservation_id}/provider-evidence",
            json=evidence_payload,
            headers=headers(),
        )
        applied = client.post(
            f"/v1/owner/provider-spend/reservations/{held.reservation_id}/reconcile-provider-evidence",
            json={"evidence_id": recorded.json()["evidence"]["evidence_id"]},
            headers=headers(),
        )
        remaining = client.get(
            "/v1/owner/provider-spend/reconciliation-cases",
            headers=headers(),
        )

    assert denied.status_code == 401
    assert ordinary_key.status_code == 401
    assert cases.status_code == 200
    assert cases.json()["provider_call_made"] is False
    assert cases.json()["cases"][0]["reconciliation_state"] == (
        "dispatch_claimed_without_receipt"
    )
    assert cases.json()["cases"][0]["provider_client_request_id"].startswith("aibiz-")
    assert recorded.status_code == 200
    assert recorded.json()["evidence"]["integrity_status"] == "valid"
    assert recorded.json()["evidence"]["authenticity"] == "owner_attested_not_provider_signed"
    assert applied.status_code == 200
    assert applied.json()["status"] == "committed"
    assert applied.json()["provider_call_made"] is False
    assert applied.json()["provider_request_id"] == "chatcmpl-api-evidence-001"
    assert admin.get_reservation(held.reservation_id)["provider_client_request_id"].startswith("aibiz-")
    assert remaining.status_code == 200
    assert remaining.json()["count"] == 0
    saved = admin.get_usage_receipt(held.reservation_id)
    assert saved["integrity_status"] == "valid"
    assert saved["provider_request_id"] == "chatcmpl-api-evidence-001"


def test_owner_release_of_dispatch_claimed_reservation_requires_not_billed_evidence(
    monkeypatch, tmp_path
):
    ledger = setup_owner(monkeypatch, tmp_path)
    admin = ProviderSpendAdmin(ledger)
    held = prepare_dispatch_claimed_reservation(
        ledger,
        admin,
        task_id="task_release_api",
        idempotency_key="owner-reconcile-api:release",
    )
    payload = {
        "evidence_source": "provider_support_case",
        "disposition": "not_billed_confirmed",
        "evidence_reference": "provider-case-not-billed-001",
        "provider_request_id": "chatcmpl-api-not-billed-001",
        "checked_at": NOW.isoformat(),
        "usage": None,
    }

    with TestClient(api.app) as client:
        denied_release = client.post(
            f"/v1/owner/provider-spend/reservations/{held.reservation_id}/release",
            json={"evidence_reference": "provider-case-not-billed-001"},
            headers=headers(),
        )
        recorded = client.post(
            f"/v1/owner/provider-spend/reservations/{held.reservation_id}/provider-evidence",
            json=payload,
            headers=headers(),
        )
        released = client.post(
            f"/v1/owner/provider-spend/reservations/{held.reservation_id}/release",
            json={
                "evidence_reference": "provider-case-not-billed-001",
                "provider_evidence_id": recorded.json()["evidence"]["evidence_id"],
            },
            headers=headers(),
        )

    assert denied_release.status_code == 422
    assert recorded.status_code == 200
    assert released.status_code == 200
    assert released.json()["released"] is True
    assert released.json()["provider_evidence_id"] == recorded.json()["evidence"]["evidence_id"]
    assert admin.get_reservation(held.reservation_id)["status"] == "released"



def aggregate_observation_payload(**overrides):
    data = {
        "observation_id": "openai-owner-aggregate-observation-001",
        "provider": "openai",
        "source": "official_api",
        "source_reference": "openai-owner-usage-query-001",
        "source_endpoint": "/v1/organization/usage/completions",
        "source_query_sha256": "a" * 64,
        "source_filter_sha256": "b" * 64,
        "scope": "project",
        "scope_reference": "proj_example_001",
        "granularity": "minute",
        "window_start": (NOW - timedelta(minutes=1)).isoformat(),
        "window_end": NOW.isoformat(),
        "observed_at": (NOW + timedelta(seconds=2)).isoformat(),
        "pages_retrieved": 1,
        "retrieval_complete": True,
        "group_by": ["project_id", "api_key_id", "model"],
        "group_dimensions": [
            ["project_id", "proj_example_001"],
            ["api_key_id", "key_example_001"],
            ["model", "gpt-test-model"],
        ],
        "model": "gpt-test-model",
        "request_count": 4,
        "input_tokens": 100,
        "output_tokens": 50,
        "cached_input_tokens": 20,
        "cache_write_input_tokens": 10,
        "cost_microunits": None,
        "currency": None,
    }
    data.update(overrides)
    return data


def test_owner_aggregate_observation_api_records_separate_non_settlement_data(monkeypatch, tmp_path):
    ledger = setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        created = client.post(
            "/v1/owner/provider-spend/aggregate-observations",
            json=aggregate_observation_payload(),
            headers=headers(),
        )
        listed = client.get(
            "/v1/owner/provider-spend/aggregate-observations?provider=openai",
            headers=headers(),
        )

    assert created.status_code == 200
    body = created.json()
    assert body["provider_call_made"] is False
    assert body["source_authenticated"] is False
    assert body["independently_verified"] is False
    assert body["request_level_evidence"] is False
    assert body["settlement_eligible"] is False
    assert body["observation"]["integrity_status"] == "valid"
    assert body["observation"]["source_authenticated"] is False
    assert body["observation"]["independently_verified"] is False
    assert body["observation"]["observation"]["request_count"] == 4
    assert body["observation"]["observation"]["source_query_sha256"] == "a" * 64
    assert body["observation"]["observation"]["source_filter_sha256"] == "b" * 64
    assert body["observation"]["observation"]["provenance"] == "owner_submitted_unverified"
    assert body["observation"]["observation"]["group_dimensions"] == [
        ["project_id", "proj_example_001"],
        ["api_key_id", "key_example_001"],
        ["model", "gpt-test-model"],
    ]
    assert listed.status_code == 200
    assert listed.json()["count"] == 1
    assert listed.json()["source_authenticated"] is False
    assert listed.json()["independently_verified"] is False
    assert listed.json()["request_level_evidence"] is False
    assert listed.json()["settlement_eligible"] is False

    with ledger._connect() as connection:
        reservations = connection.execute(
            "SELECT COUNT(*) AS n FROM provider_spend_reservations"
        ).fetchone()["n"]
        receipts = connection.execute(
            "SELECT COUNT(*) AS n FROM provider_spend_usage_receipts"
        ).fetchone()["n"]
    assert reservations == 0
    assert receipts == 0


def test_owner_aggregate_observation_api_rejects_malformed_query_fingerprints(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    for field, value in (
        ("source_query_sha256", "not-a-digest"),
        ("source_filter_sha256", "A" * 64),
    ):
        payload = aggregate_observation_payload(**{field: value})
        with TestClient(api.app) as client:
            response = client.post(
                "/v1/owner/provider-spend/aggregate-observations",
                json=payload,
                headers=headers(),
            )
        assert response.status_code == 422


def test_owner_aggregate_observation_api_cannot_spoof_connector_provenance(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    payload = aggregate_observation_payload(
        provenance="application_connector_captured_unverified",
    )
    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/provider-spend/aggregate-observations",
            json=payload,
            headers=headers(),
        )
    assert response.status_code == 422


def test_owner_aggregate_observation_api_rejects_normal_app_key(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        response = client.get(
            "/v1/owner/provider-spend/aggregate-observations",
            headers={"Authorization": "Bearer ordinary-app-secret"},
        )
    assert response.status_code == 401


def test_owner_aggregate_observation_api_rejects_unsupported_deepseek_usage_api(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    payload = aggregate_observation_payload(
        observation_id="deepseek-owner-aggregate-observation-001",
        provider="deepseek",
        source="official_api",
        source_reference="deepseek-owner-usage-query-001",
        source_endpoint="/v1/user/balance",
        scope="account",
        scope_reference="deepseek-account-scope-001",
    )
    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/provider-spend/aggregate-observations",
            json=payload,
            headers=headers(),
        )
    assert response.status_code == 422


def test_owner_aggregate_observation_api_preserves_partial_pagination(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    payload = aggregate_observation_payload(
        observation_id="openai-owner-aggregate-partial-001",
        request_count=3,
        input_tokens=100,
        output_tokens=25,
        cached_input_tokens=10,
        cache_write_input_tokens=5,
        cost_microunits=None,
        currency=None,
        pages_retrieved=1,
        retrieval_complete=False,
    )
    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/provider-spend/aggregate-observations",
            json=payload,
            headers=headers(),
        )
    assert response.status_code == 200
    observation = response.json()["observation"]
    assert observation["retrieval_complete"] is False
    assert observation["settlement_eligible"] is False


def test_owner_aggregate_observation_api_rejects_reservation_linkage_fields(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    payload = aggregate_observation_payload(reservation_id="reservation-001")
    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/provider-spend/aggregate-observations",
            json=payload,
            headers=headers(),
        )
    assert response.status_code == 422




class FakeOpenAIAggregateResponse:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


class FakeOpenAIAggregateTransport:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, **kwargs):
        self.calls.append(kwargs)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def openai_aggregate_read_payload(**overrides):
    data = {
        "confirm_provider_read": True,
        "query_reference": "openai-owner-retrieval-001",
        "metric": "completions_usage",
        "scope": "project",
        "scope_reference": "proj_example_001",
        "window_start": "2026-11-27T00:00:00+00:00",
        "window_end": "2026-11-27T00:02:00+00:00",
        "bucket_width": "1m",
        "group_by": ["project_id", "api_key_id", "model"],
        "project_ids": ["proj_example_001"],
        "api_key_ids": [],
        "user_ids": [],
        "models": [],
        "line_items": [],
        "batch": None,
        "limit": None,
    }
    data.update(overrides)
    return data


def fake_openai_usage_page(*, has_more=False, next_page=None):
    start = int(datetime(2026, 11, 27, 0, 0, tzinfo=timezone.utc).timestamp())
    result = {
        "object": "organization.usage.completions.result",
        "input_tokens": 123,
        "output_tokens": 45,
        "input_cached_tokens": 10,
        "input_cache_write_tokens": 5,
        "num_model_requests": 2,
        "project_id": "proj_example_001",
        "api_key_id": "key_example_001",
        "model": "gpt-test-model",
    }
    return {
        "object": "page",
        "data": [{
            "object": "bucket",
            "start_time": start,
            "end_time": start + 60,
            "results": [result],
        }],
        "has_more": has_more,
        "next_page": next_page,
    }


def enable_fake_openai_aggregate_reads(monkeypatch, transport):
    admin_key = "sk-admin-synthetic-test-only-" + "x" * 40
    monkeypatch.setattr(
        api,
        "settings",
        replace(
            api.settings,
            openai_aggregate_reads_enabled=True,
            openai_admin_api_key=admin_key,
        ),
    )
    monkeypatch.setattr(api, "openai_aggregate_http_transport", transport)
    return admin_key


def test_owner_openai_aggregate_retrieval_requires_per_request_confirmation(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    transport = FakeOpenAIAggregateTransport([FakeOpenAIAggregateResponse(200, fake_openai_usage_page())])
    enable_fake_openai_aggregate_reads(monkeypatch, transport)
    payload = openai_aggregate_read_payload(confirm_provider_read=False)

    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/provider-spend/openai-aggregate-observations/retrieve",
            json=payload,
            headers=headers(),
        )

    assert response.status_code == 409
    assert transport.calls == []


def test_owner_openai_aggregate_retrieval_is_disabled_by_default(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    transport = FakeOpenAIAggregateTransport([])
    monkeypatch.setattr(api, "openai_aggregate_http_transport", transport)
    payload = openai_aggregate_read_payload()

    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/provider-spend/openai-aggregate-observations/retrieve",
            json=payload,
            headers=headers(),
        )

    assert response.status_code == 503
    assert transport.calls == []


def test_owner_openai_aggregate_retrieval_rejects_normal_app_key(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    transport = FakeOpenAIAggregateTransport([])
    enable_fake_openai_aggregate_reads(monkeypatch, transport)

    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/provider-spend/openai-aggregate-observations/retrieve",
            json=openai_aggregate_read_payload(),
            headers={"Authorization": "Bearer ordinary-app-secret"},
        )

    assert response.status_code == 401
    assert transport.calls == []


def test_owner_openai_aggregate_retrieval_fetches_and_persists_only_aggregate_rows(monkeypatch, tmp_path):
    ledger = setup_owner(monkeypatch, tmp_path)
    transport = FakeOpenAIAggregateTransport([
        FakeOpenAIAggregateResponse(200, fake_openai_usage_page())
    ])
    admin_key = enable_fake_openai_aggregate_reads(monkeypatch, transport)

    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/provider-spend/openai-aggregate-observations/retrieve",
            json=openai_aggregate_read_payload(),
            headers=headers(),
        )
        listed = client.get(
            "/v1/owner/provider-spend/aggregate-observations?provider=openai",
            headers=headers(),
        )

    assert response.status_code == 200
    body = response.json()
    assert body["provider_call_made"] is True
    assert body["settlement_eligible"] is False
    assert body["request_level_evidence"] is False
    assert body["source_authenticated"] is False
    assert body["independently_verified"] is False
    assert body["retrieval_complete"] is True
    assert body["observation_count"] == 1
    assert body["observations"][0]["integrity_status"] == "valid"
    saved_observation = body["observations"][0]
    observation = saved_observation["observation"]
    assert observation["input_tokens"] == 123
    assert observation["provenance"] == "application_connector_captured_unverified"
    assert saved_observation["source_authenticated"] is False
    assert saved_observation["independently_verified"] is False
    assert saved_observation["request_level_evidence"] is False
    assert observation["group_dimensions"] == [
        ["project_id", "proj_example_001"],
        ["api_key_id", "key_example_001"],
        ["model", "gpt-test-model"],
    ]
    assert admin_key not in response.text
    assert transport.calls[0]["url"] == "https://api.openai.com/v1/organization/usage/completions"
    assert transport.calls[0]["follow_redirects"] is False
    assert listed.status_code == 200
    assert listed.json()["count"] == 1

    with ledger._connect() as connection:
        reservations = connection.execute(
            "SELECT COUNT(*) AS n FROM provider_spend_reservations"
        ).fetchone()["n"]
        receipts = connection.execute(
            "SELECT COUNT(*) AS n FROM provider_spend_usage_receipts"
        ).fetchone()["n"]
    assert reservations == 0
    assert receipts == 0


def test_owner_openai_aggregate_retrieval_persists_partial_data_as_incomplete(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    first_page = fake_openai_usage_page(has_more=True, next_page="page_cursor_0001")
    transport = FakeOpenAIAggregateTransport([
        FakeOpenAIAggregateResponse(200, first_page),
        RuntimeError("synthetic timeout after page one"),
    ])
    enable_fake_openai_aggregate_reads(monkeypatch, transport)

    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/provider-spend/openai-aggregate-observations/retrieve",
            json=openai_aggregate_read_payload(),
            headers=headers(),
        )

    assert response.status_code == 200
    body = response.json()
    assert body["provider_call_made"] is True
    assert body["retrieval_complete"] is False
    assert body["pages_retrieved"] == 1
    assert body["observation_count"] == 1
    persisted = body["observations"][0]["observation"]
    assert persisted["retrieval_complete"] is False
    assert persisted["request_count"] == 2


def test_owner_openai_aggregate_retrieval_rejects_invalid_scope_filter_without_provider_call(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    transport = FakeOpenAIAggregateTransport([])
    enable_fake_openai_aggregate_reads(monkeypatch, transport)
    payload = openai_aggregate_read_payload(project_ids=["proj_different_001"])

    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/provider-spend/openai-aggregate-observations/retrieve",
            json=payload,
            headers=headers(),
        )

    assert response.status_code == 422
    assert transport.calls == []


def test_owner_openai_aggregate_retrieval_rejects_reservation_linkage_fields(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    transport = FakeOpenAIAggregateTransport([])
    enable_fake_openai_aggregate_reads(monkeypatch, transport)
    payload = openai_aggregate_read_payload(reservation_id="reservation-should-not-be-supported")

    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/provider-spend/openai-aggregate-observations/retrieve",
            json=payload,
            headers=headers(),
        )

    assert response.status_code == 422
    assert transport.calls == []


def test_owner_openai_cost_aggregate_retrieval_persists_daily_cost_only(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    start = datetime(2026, 11, 27, 0, 0, tzinfo=timezone.utc)
    epoch = int(start.timestamp())
    page = {
        "object": "page",
        "data": [{
            "object": "bucket",
            "start_time": epoch,
            "end_time": epoch + 86400,
            "results": [{
                "object": "organization.costs.result",
                "amount": {"value": "0.012345", "currency": "usd"},
                "line_item": "model, input_tokens",
                "project_id": "proj_example_001",
            }],
        }],
        "has_more": False,
        "next_page": None,
    }
    transport = FakeOpenAIAggregateTransport([FakeOpenAIAggregateResponse(200, page)])
    enable_fake_openai_aggregate_reads(monkeypatch, transport)
    payload = openai_aggregate_read_payload(
        query_reference="openai-owner-cost-query-001",
        metric="costs",
        window_start="2026-11-27T00:00:00+00:00",
        window_end="2026-11-28T00:00:00+00:00",
        bucket_width="1d",
        group_by=["project_id", "line_item"],
    )

    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/provider-spend/openai-aggregate-observations/retrieve",
            json=payload,
            headers=headers(),
        )

    assert response.status_code == 200
    body = response.json()
    assert body["metric"] == "costs"
    assert body["retrieval_complete"] is True
    assert body["observation_count"] == 1
    observation = body["observations"][0]["observation"]
    assert observation["cost_microunits"] == 12345
    assert observation["currency"] == "USD"
    assert observation["input_tokens"] is None
    assert observation["group_dimensions"] == [
        ["project_id", "proj_example_001"],
        ["line_item", "model, input_tokens"],
    ]
    assert transport.calls[0]["url"] == "https://api.openai.com/v1/organization/costs"
    assert transport.calls[0]["params"]["bucket_width"] == "1d"


def test_owner_openai_aggregate_empty_result_creates_no_zero_observation(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    transport = FakeOpenAIAggregateTransport([
        FakeOpenAIAggregateResponse(
            200,
            {"object": "page", "data": [], "has_more": False, "next_page": None},
        )
    ])
    enable_fake_openai_aggregate_reads(monkeypatch, transport)

    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/provider-spend/openai-aggregate-observations/retrieve",
            json=openai_aggregate_read_payload(),
            headers=headers(),
        )
        listed = client.get(
            "/v1/owner/provider-spend/aggregate-observations?provider=openai",
            headers=headers(),
        )

    assert response.status_code == 200
    assert response.json()["provider_call_made"] is True
    assert response.json()["observation_count"] == 0
    assert response.json()["observations"] == []
    assert listed.status_code == 200
    assert listed.json()["count"] == 0


def test_owner_openai_aggregate_future_window_is_rejected_before_provider_call(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    transport = FakeOpenAIAggregateTransport([])
    enable_fake_openai_aggregate_reads(monkeypatch, transport)
    payload = openai_aggregate_read_payload(
        window_start="2027-01-01T00:00:00+00:00",
        window_end="2027-01-01T00:02:00+00:00",
    )

    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/provider-spend/openai-aggregate-observations/retrieve",
            json=payload,
            headers=headers(),
        )

    assert response.status_code == 422
    assert transport.calls == []


def test_owner_manual_aggregate_observation_rejects_dimension_not_in_group_by(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    payload = aggregate_observation_payload(
        group_dimensions=[["line_item", "model, input_tokens"]]
    )

    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/provider-spend/aggregate-observations",
            json=payload,
            headers=headers(),
        )

    assert response.status_code == 422
