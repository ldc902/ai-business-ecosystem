from __future__ import annotations

import sqlite3

from fastapi.testclient import TestClient

from ai_company import api
from ai_company.agent_proposal_ledger import AgentProposalKeyUnavailable, AgentProposalLedger
from ai_company.agent_proposal_validator import AgentProposalValidator
from test_agent_run_api import (
    _enable_agent,
    agent_headers,
    owner_headers,
    run_payload,
    setup_api,
)


class MemoryKeyProvider:
    """Test-only key provider; never touches an operating-system credential vault."""

    def __init__(self):
        self.key: bytes | None = None

    def get_key(self) -> bytes | None:
        return self.key

    def set_key(self, key: bytes) -> None:
        if self.key is not None:
            raise AgentProposalKeyUnavailable("A test key already exists.")
        self.key = bytes(key)


def setup_proposal_api(monkeypatch, tmp_path):
    context = setup_api(monkeypatch, tmp_path)
    _enable_agent(context["registry"], "reviewer")
    reviewer_token = context["credentials"].issue_credential(
        agent_id="reviewer",
        actor="test-human-owner",
        require_enabled_agent=True,
    )["credential"]
    ledger = AgentProposalLedger(
        context["runs"],
        key_provider=MemoryKeyProvider(),
    )
    validator = AgentProposalValidator(ledger, context["runs"])
    monkeypatch.setattr(api, "agent_proposal_ledger", ledger)
    monkeypatch.setattr(api, "agent_proposal_validator", validator)
    context["tokens"]["reviewer"] = reviewer_token
    context["proposal_ledger"] = ledger
    return context


def create_running_implementer_run(client: TestClient, context) -> dict:
    created = client.post(
        "/v1/owner/agent-runs",
        json=run_payload(context),
        headers=owner_headers(),
    )
    assert created.status_code == 201, created.text
    run_id = created.json()["run_id"]
    started = client.post(
        f"/v1/agent/runs/{run_id}/start",
        headers=agent_headers(context["tokens"]["implementer"]),
    )
    assert started.status_code == 200, started.text
    return context["runs"].get_run(run_id)


def valid_plan(run: dict) -> dict:
    contract = run["task_contract"]
    return {
        "objective": contract["objective"],
        "steps": [
            "Inspect the exact assigned source revision.",
            "Prepare a bounded change only within the declared path allowlist.",
        ],
        "acceptance_criteria": contract["acceptance_criteria"],
    }


def submit_proposal(client: TestClient, context, run: dict, *, key="proposal-api-v1", proposal=None):
    return client.post(
        f"/v1/agent/runs/{run['run_id']}/proposals",
        json={
            "proposal_type": "implementation_plan",
            "proposal": proposal if proposal is not None else valid_plan(run),
            "idempotency_key": key,
        },
        headers=agent_headers(context["tokens"]["implementer"]),
    )


def test_assigned_agent_can_store_an_encrypted_source_bound_proposal_idempotently(
    monkeypatch, tmp_path
):
    context = setup_proposal_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        run = create_running_implementer_run(client, context)
        created = submit_proposal(client, context, run)
        replay = submit_proposal(client, context, run)
        conflict = submit_proposal(
            client,
            context,
            run,
            proposal={
                **valid_plan(run),
                "steps": ["A different proposal body for the same key."],
            },
        )
        foreign_agent = client.post(
            f"/v1/agent/runs/{run['run_id']}/proposals",
            json={
                "proposal_type": "implementation_plan",
                "proposal": valid_plan(run),
                "idempotency_key": "foreign-agent-proposal",
            },
            headers=agent_headers(context["tokens"]["critic"]),
        )

    assert created.status_code == 201, created.text
    assert created.headers["cache-control"] == "no-store, max-age=0"
    body = created.json()
    assert body["created"] is True
    assert body["content_stored_encrypted"] is True
    assert body["owner_approval_required"] is True
    assert body["execution_enabled"] is False
    assert body["patch_application_enabled"] is False
    assert body["proposal"]["run_id"] == run["run_id"]
    assert body["proposal"]["agent_id"] == "implementer"
    assert "proposal" not in body["proposal"]

    assert replay.status_code == 200
    assert replay.json()["created"] is False
    assert replay.json()["proposal"]["proposal_id"] == body["proposal"]["proposal_id"]
    assert conflict.status_code == 409
    assert foreign_agent.status_code == 404

    with sqlite3.connect(context["database"]) as connection:
        stored = connection.execute(
            "SELECT ciphertext FROM agent_proposals WHERE proposal_id=?",
            (body["proposal"]["proposal_id"],),
        ).fetchone()
        events = connection.execute(
            "SELECT event_type FROM agent_run_events WHERE run_id=? AND event_type='proposal_stored'",
            (run["run_id"],),
        ).fetchall()

    assert stored is not None
    assert b"Prepare a bounded change" not in stored[0]
    assert events == [("proposal_stored",)]


def test_reviewer_inbox_includes_source_bound_proposal_validation_without_plaintext(
    monkeypatch, tmp_path
):
    context = setup_proposal_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        run = create_running_implementer_run(client, context)
        submitted = submit_proposal(client, context, run)
        assert submitted.status_code == 201, submitted.text

        task_result = client.post(
            "/v1/agent/messages",
            json={
                "recipient_agent_id": "reviewer",
                "message_type": "task_result",
                "correlation_id": run["correlation_id"],
                "task_id": "bounded_change",
                "payload": {
                    "summary": "SIMULATED: no implementation or test execution occurred.",
                    "artifact_refs": [],
                },
                "idempotency_key": "stage106-review-task-result-v1",
            },
            headers=agent_headers(context["tokens"]["implementer"]),
        )
        assert task_result.status_code == 201, task_result.text

        requested = client.post(
            f"/v1/agent/runs/{run['run_id']}/request-review",
            headers=agent_headers(context["tokens"]["implementer"]),
        )
        assert requested.status_code == 200, requested.text

        reviewer_inbox = client.post(
            "/v1/agent/reviews/inbox",
            json={"run_id": run["run_id"]},
            headers=agent_headers(context["tokens"]["reviewer"]),
        )

    assert reviewer_inbox.status_code == 200, reviewer_inbox.text
    payload = reviewer_inbox.json()
    assert payload["count"] == 1
    packet = payload["reviews"][0]
    assert packet["run"]["run_id"] == run["run_id"]
    assert len(packet["proposal_validations"]) == 1
    entry = packet["proposal_validations"][0]
    assert entry["proposal"]["proposal_id"] == submitted.json()["proposal"]["proposal_id"]
    assert entry["validation"]["status"] == "structurally_valid"
    assert entry["validation"]["owner_approval_required"] is True
    assert entry["validation"]["execution_authorized"] is False
    assert entry["validation"]["patch_application_enabled"] is False
    assert "proposal" not in entry["proposal"]
    assert "Prepare a bounded change" not in str(packet)
    assert payload["approval_enabled"] is False
    assert payload["execution_enabled"] is False


def test_proposal_submission_rejects_unknown_fields_and_malformed_json_values(
    monkeypatch, tmp_path
):
    context = setup_proposal_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        run = create_running_implementer_run(client, context)
        unknown_field = client.post(
            f"/v1/agent/runs/{run['run_id']}/proposals",
            json={
                "proposal_type": "implementation_plan",
                "proposal": valid_plan(run),
                "idempotency_key": "proposal-api-extra-field",
                "execution_authorized": True,
            },
            headers=agent_headers(context["tokens"]["implementer"]),
        )
        unsupported_type = client.post(
            f"/v1/agent/runs/{run['run_id']}/proposals",
            json={
                "proposal_type": "owner_approval",
                "proposal": {"verdict": "approved"},
                "idempotency_key": "proposal-api-invalid-type",
            },
            headers=agent_headers(context["tokens"]["implementer"]),
        )

    assert unknown_field.status_code == 422
    assert unsupported_type.status_code == 422
    assert context["proposal_ledger"].list_proposals(run["run_id"]) == []


def test_proposal_submission_after_review_allows_only_idempotent_replay(monkeypatch, tmp_path):
    context = setup_proposal_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        run = create_running_implementer_run(client, context)
        submitted = submit_proposal(client, context, run)
        assert submitted.status_code == 201, submitted.text

        task_result = client.post(
            "/v1/agent/messages",
            json={
                "recipient_agent_id": "reviewer",
                "message_type": "task_result",
                "correlation_id": run["correlation_id"],
                "task_id": "bounded_change",
                "payload": {
                    "summary": "SIMULATED: no implementation or test execution occurred.",
                    "artifact_refs": [],
                },
                "idempotency_key": "stage106-review-boundary-task-result-v1",
            },
            headers=agent_headers(context["tokens"]["implementer"]),
        )
        assert task_result.status_code == 201, task_result.text
        requested = client.post(
            f"/v1/agent/runs/{run['run_id']}/request-review",
            headers=agent_headers(context["tokens"]["implementer"]),
        )
        assert requested.status_code == 200, requested.text

        replay = submit_proposal(client, context, run)
        late_new = submit_proposal(
            client, context, run, key="proposal-after-review-v1"
        )

    assert replay.status_code == 200, replay.text
    assert replay.json()["created"] is False
    assert replay.json()["proposal"]["proposal_id"] == submitted.json()["proposal"]["proposal_id"]
    assert late_new.status_code == 422
    assert len(context["proposal_ledger"].list_proposals(run["run_id"])) == 1
    events = context["runs"].list_events(run["run_id"], limit=500)
    assert sum(event["event_type"] == "proposal_stored" for event in events) == 1


def test_reviewer_inbox_fails_closed_when_event_history_hits_scan_limit(monkeypatch, tmp_path):
    context = setup_proposal_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        run = create_running_implementer_run(client, context)
        task_result = client.post(
            "/v1/agent/messages",
            json={
                "recipient_agent_id": "reviewer",
                "message_type": "task_result",
                "correlation_id": run["correlation_id"],
                "task_id": "bounded_change",
                "payload": {
                    "summary": "SIMULATED: no implementation or test execution occurred.",
                    "artifact_refs": [],
                },
                "idempotency_key": "stage106-truncated-history-task-result-v1",
            },
            headers=agent_headers(context["tokens"]["implementer"]),
        )
        assert task_result.status_code == 201, task_result.text
        requested = client.post(
            f"/v1/agent/runs/{run['run_id']}/request-review",
            headers=agent_headers(context["tokens"]["implementer"]),
        )
        assert requested.status_code == 200, requested.text

        def truncated_events(_run_id, *, limit=200):
            assert limit == 500
            return [{"event_type": "status_changed"} for _ in range(500)]

        monkeypatch.setattr(context["runs"], "list_events", truncated_events)
        reviewer_inbox = client.post(
            "/v1/agent/reviews/inbox",
            json={"run_id": run["run_id"]},
            headers=agent_headers(context["tokens"]["reviewer"]),
        )

    assert reviewer_inbox.status_code == 503
    assert "no review packet was issued" in reviewer_inbox.json()["detail"]


def test_reviewer_inbox_fails_closed_when_proposal_audit_identity_does_not_match(
    monkeypatch, tmp_path
):
    context = setup_proposal_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        run = create_running_implementer_run(client, context)
        submitted = submit_proposal(client, context, run)
        assert submitted.status_code == 201, submitted.text
        task_result = client.post(
            "/v1/agent/messages",
            json={
                "recipient_agent_id": "reviewer",
                "message_type": "task_result",
                "correlation_id": run["correlation_id"],
                "task_id": "bounded_change",
                "payload": {
                    "summary": "SIMULATED: no implementation or test execution occurred.",
                    "artifact_refs": [],
                },
                "idempotency_key": "stage106-audit-identity-task-result-v1",
            },
            headers=agent_headers(context["tokens"]["implementer"]),
        )
        assert task_result.status_code == 201, task_result.text
        requested = client.post(
            f"/v1/agent/runs/{run['run_id']}/request-review",
            headers=agent_headers(context["tokens"]["implementer"]),
        )
        assert requested.status_code == 200, requested.text

        original_list_events = context["runs"].list_events

        def mismatched_events(run_id, *, limit=200):
            events = original_list_events(run_id, limit=limit)
            for event in events:
                if event["event_type"] == "proposal_stored":
                    event["details"]["proposal_id"] = "00000000-0000-4000-8000-000000000000"
            return events

        monkeypatch.setattr(context["runs"], "list_events", mismatched_events)
        reviewer_inbox = client.post(
            "/v1/agent/reviews/inbox",
            json={"run_id": run["run_id"]},
            headers=agent_headers(context["tokens"]["reviewer"]),
        )

    assert reviewer_inbox.status_code == 503
    assert "no review packet was issued" in reviewer_inbox.json()["detail"]


def test_reviewer_inbox_fails_closed_when_proposal_row_has_no_audit_event(
    monkeypatch, tmp_path
):
    context = setup_proposal_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        run = create_running_implementer_run(client, context)
        submitted = submit_proposal(client, context, run)
        assert submitted.status_code == 201, submitted.text
        task_result = client.post(
            "/v1/agent/messages",
            json={
                "recipient_agent_id": "reviewer",
                "message_type": "task_result",
                "correlation_id": run["correlation_id"],
                "task_id": "bounded_change",
                "payload": {
                    "summary": "SIMULATED: no implementation or test execution occurred.",
                    "artifact_refs": [],
                },
                "idempotency_key": "stage106-missing-audit-task-result-v1",
            },
            headers=agent_headers(context["tokens"]["implementer"]),
        )
        assert task_result.status_code == 201, task_result.text
        requested = client.post(
            f"/v1/agent/runs/{run['run_id']}/request-review",
            headers=agent_headers(context["tokens"]["implementer"]),
        )
        assert requested.status_code == 200, requested.text

        original_list_events = context["runs"].list_events

        def missing_proposal_event(run_id, *, limit=200):
            events = original_list_events(run_id, limit=limit)
            return [event for event in events if event["event_type"] != "proposal_stored"]

        monkeypatch.setattr(context["runs"], "list_events", missing_proposal_event)
        reviewer_inbox = client.post(
            "/v1/agent/reviews/inbox",
            json={"run_id": run["run_id"]},
            headers=agent_headers(context["tokens"]["reviewer"]),
        )

    assert reviewer_inbox.status_code == 503
    assert "no review packet was issued" in reviewer_inbox.json()["detail"]
    assert len(context["proposal_ledger"].list_proposals(run["run_id"])) == 1


def test_reviewer_inbox_without_proposals_does_not_initialize_os_keyring(
    monkeypatch, tmp_path
):
    context = setup_proposal_api(monkeypatch, tmp_path)

    def unexpected_keyring_access():
        raise AssertionError("A run without proposals must not initialize the OS keyring.")

    monkeypatch.setattr(api, "_get_agent_proposal_services", unexpected_keyring_access)

    with TestClient(api.app) as client:
        run = create_running_implementer_run(client, context)
        task_result = client.post(
            "/v1/agent/messages",
            json={
                "recipient_agent_id": "reviewer",
                "message_type": "task_result",
                "correlation_id": run["correlation_id"],
                "task_id": "bounded_change",
                "payload": {
                    "summary": "SIMULATED: no implementation or test execution occurred.",
                    "artifact_refs": [],
                },
                "idempotency_key": "stage106-review-without-proposal-v1",
            },
            headers=agent_headers(context["tokens"]["implementer"]),
        )
        assert task_result.status_code == 201, task_result.text

        requested = client.post(
            f"/v1/agent/runs/{run['run_id']}/request-review",
            headers=agent_headers(context["tokens"]["implementer"]),
        )
        assert requested.status_code == 200, requested.text

        reviewer_inbox = client.post(
            "/v1/agent/reviews/inbox",
            json={"run_id": run["run_id"]},
            headers=agent_headers(context["tokens"]["reviewer"]),
        )

    assert reviewer_inbox.status_code == 200, reviewer_inbox.text
    assert reviewer_inbox.json()["reviews"][0]["proposal_validations"] == []

