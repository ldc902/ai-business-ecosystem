from dataclasses import replace

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.work_queue import WorkQueue


def _payload(**overrides):
    payload = {
        "objective": "Evaluate one narrowly scoped business workflow opportunity.",
        "constraints": ["Use only public business information"],
        "data_scope": "public_business_information",
        "provider_sharing_consent": True,
        "evidence_claim_ids": [],
    }
    payload.update(overrides)
    return payload


def _configure_queue(monkeypatch, tmp_path):
    monkeypatch.setattr(api, "work_queue", WorkQueue(str(tmp_path / "api-queue.sqlite3")))
    monkeypatch.setattr(
        api,
        "settings",
        replace(api.settings, app_env="development", app_api_key="", demo_mode=True),
    )


def test_council_job_api_enqueues_and_returns_status_without_input_payload(
    monkeypatch, tmp_path
):
    _configure_queue(monkeypatch, tmp_path)
    headers = {"Idempotency-Key": "api:council:001"}

    with TestClient(api.app) as client:
        created = client.post("/v1/council/jobs", json=_payload(), headers=headers)
        assert created.status_code == 202
        body = created.json()
        assert body["status"] == "pending"
        assert body["max_attempts"] == 1
        assert body["worker_required"] is True

        replay = client.post("/v1/council/jobs", json=_payload(), headers=headers)
        assert replay.status_code == 202
        assert replay.json()["job_id"] == body["job_id"]

        status = client.get(f"/v1/council/jobs/{body['job_id']}")
        assert status.status_code == 200
        assert status.json()["status"] == "pending"
        assert "objective" not in status.json()
        assert "constraints" not in status.json()


def test_council_job_api_rejects_idempotency_conflict(monkeypatch, tmp_path):
    _configure_queue(monkeypatch, tmp_path)
    headers = {"Idempotency-Key": "api:council:conflict"}

    with TestClient(api.app) as client:
        first = client.post("/v1/council/jobs", json=_payload(), headers=headers)
        second = client.post(
            "/v1/council/jobs",
            json=_payload(objective="Evaluate a different customer workflow opportunity."),
            headers=headers,
        )

    assert first.status_code == 202
    assert second.status_code == 409


def test_council_job_api_rejects_sensitive_data_before_persistence(monkeypatch, tmp_path):
    _configure_queue(monkeypatch, tmp_path)

    with TestClient(api.app) as client:
        response = client.post(
            "/v1/council/jobs",
            json=_payload(objective="Review this private.person@example.com record."),
            headers={"Idempotency-Key": "api:council:private"},
        )

    assert response.status_code == 403
    assert api.work_queue.status_counts()["pending"] == 0


def test_council_job_api_rejects_missing_idempotency_header(monkeypatch, tmp_path):
    _configure_queue(monkeypatch, tmp_path)

    with TestClient(api.app) as client:
        response = client.post("/v1/council/jobs", json=_payload())

    assert response.status_code == 422


def test_council_job_api_returns_not_found_for_invalid_job_id():
    with TestClient(api.app) as client:
        response = client.get("/v1/council/jobs/not-a-uuid")
    assert response.status_code == 404



def test_council_job_api_applies_outstanding_job_backpressure(monkeypatch, tmp_path):
    _configure_queue(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        responses = [
            client.post(
                "/v1/council/jobs",
                json=_payload(objective=f"Evaluate workflow opportunity number {index}."),
                headers={"Idempotency-Key": f"api:council:capacity:{index:03d}"},
            )
            for index in range(10)
        ]
        blocked = client.post(
            "/v1/council/jobs",
            json=_payload(objective="Evaluate an eleventh workflow opportunity."),
            headers={"Idempotency-Key": "api:council:capacity:010"},
        )

    assert all(response.status_code == 202 for response in responses)
    assert blocked.status_code == 429
    assert blocked.headers["retry-after"] == "30"
