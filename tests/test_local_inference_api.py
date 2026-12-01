from __future__ import annotations

import hashlib
from dataclasses import replace

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.llm.contracts import GenerationResponse, TokenUsage
from ai_company.local_inference_ledger import LocalInferenceAuditLedger


OWNER_KEY = "local-inference-owner-secret-" + "x" * 32


class FakeLocalProvider:
    instances = []

    def __init__(self, *, model, timeout_seconds):
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.requests = []
        self.closed = False
        self.__class__.instances.append(self)

    async def generate(self, request):
        self.requests.append(request)
        return GenerationResponse(
            provider="ollama_local",
            model=self.model,
            text="local synthetic answer",
            usage=TokenUsage(input_tokens=40, output_tokens=5, total_tokens=45),
        )

    async def close(self):
        self.closed = True


def setup_owner(monkeypatch, tmp_path, *, enabled=True):
    settings = replace(
        api.settings,
        app_env="development",
        host="127.0.0.1",
        demo_mode=True,
        embedded_worker_enabled=False,
        owner_admin_api_key=OWNER_KEY,
        owner_approver_id="local-test-owner",
        local_inference_enabled=enabled,
        local_inference_model="qwen3:1.7b",
        local_inference_timeout_seconds=120,
        local_inference_max_output_tokens=256,
    )
    ledger = LocalInferenceAuditLedger(str(tmp_path / "local-inference.sqlite3"))
    monkeypatch.setattr(api, "settings", settings)
    monkeypatch.setattr(api, "local_inference_ledger", ledger)
    monkeypatch.setattr(api, "OllamaLocalProvider", FakeLocalProvider)
    FakeLocalProvider.instances.clear()
    return ledger


def _headers(key=OWNER_KEY):
    return {"Authorization": f"Bearer {key}"}


def _payload(**overrides):
    values = {
        "prompt": "Explain why local inference is separate from the cloud provider gateway.",
        "data_scope": "synthetic",
    }
    values.update(overrides)
    return values


def test_local_inference_is_owner_only(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/local-inference", json=_payload(),
            headers=_headers("not-the-owner-key"),
        )
    assert response.status_code == 401
    assert FakeLocalProvider.instances == []


def test_local_inference_is_disabled_by_default(monkeypatch, tmp_path):
    setup_owner(monkeypatch, tmp_path, enabled=False)
    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/local-inference", json=_payload(), headers=_headers()
        )
    assert response.status_code == 503
    assert FakeLocalProvider.instances == []


def test_local_inference_uses_only_isolated_adapter_and_writes_metadata_audit(
    monkeypatch, tmp_path
):
    ledger = setup_owner(monkeypatch, tmp_path)
    prompt = "Explain a synthetic local model test."
    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/local-inference", json=_payload(prompt=prompt),
            headers=_headers(),
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["provider"] == "ollama_local"
    assert payload["model"] == "qwen3:1.7b"
    assert payload["text"] == "local synthetic answer"
    assert payload["usage"] == {
        "input_tokens": 40, "output_tokens": 5, "total_tokens": 45
    }
    assert payload["business_gateway_used"] is False
    assert payload["worker_enqueued"] is False

    provider = FakeLocalProvider.instances[-1]
    assert provider.closed is True
    assert len(provider.requests) == 1
    assert provider.requests[0].max_output_tokens == 256
    assert provider.requests[0].model == "qwen3:1.7b"

    events = ledger.list_recent()
    assert len(events) == 1
    assert events[0]["outcome"] == "succeeded"
    assert events[0]["prompt_sha256"] == hashlib.sha256(prompt.encode()).hexdigest()
    assert events[0]["total_tokens"] == 45
    assert prompt not in repr(events)


def test_local_inference_rejects_confidential_scope(monkeypatch, tmp_path):
    ledger = setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/local-inference", json=_payload(data_scope="confidential"),
            headers=_headers(),
        )
    assert response.status_code == 422
    assert ledger.list_recent() == []
    assert FakeLocalProvider.instances == []


def test_local_inference_screens_sensitive_patterns_before_model_call(
    monkeypatch, tmp_path
):
    ledger = setup_owner(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/local-inference",
            json=_payload(prompt="Contact test@example.com for the synthetic exercise."),
            headers=_headers(),
        )
    assert response.status_code == 403
    assert FakeLocalProvider.instances == []
    events = ledger.list_recent()
    assert len(events) == 1
    assert events[0]["outcome"] == "blocked"
    assert events[0]["error_code"] == "data_policy_blocked"


def test_local_inference_status_and_events_are_owner_only_and_do_not_probe(
    monkeypatch, tmp_path
):
    ledger = setup_owner(monkeypatch, tmp_path, enabled=False)
    with TestClient(api.app) as client:
        denied = client.get("/v1/owner/local-inference/status")
        status = client.get("/v1/owner/local-inference/status", headers=_headers())
        events = client.get("/v1/owner/local-inference/events", headers=_headers())

    assert denied.status_code == 401
    assert status.status_code == 200
    assert status.json()["enabled"] is False
    assert status.json()["network_probe_performed"] is False
    assert status.json()["worker_routing_enabled"] is False
    assert status.json()["business_gateway_routing_enabled"] is False
    assert events.status_code == 200 and events.json()["count"] == 0
    assert ledger.list_recent() == []
    assert FakeLocalProvider.instances == []


def test_local_inference_failure_is_sanitized_and_audited(monkeypatch, tmp_path):
    ledger = setup_owner(monkeypatch, tmp_path)

    class FailingProvider(FakeLocalProvider):
        async def generate(self, request):
            self.requests.append(request)
            raise RuntimeError("sensitive prompt must never appear in errors")

    monkeypatch.setattr(api, "OllamaLocalProvider", FailingProvider)
    with TestClient(api.app) as client:
        response = client.post(
            "/v1/owner/local-inference", json=_payload(), headers=_headers()
        )

    assert response.status_code == 502
    assert "sensitive prompt" not in response.text
    assert response.json()["detail"]["error_code"] == "local_inference_failed"
    events = ledger.list_recent()
    assert len(events) == 1
    assert events[0]["outcome"] == "failed"
    assert events[0]["error_code"] == "local_inference_failed"
