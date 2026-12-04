from __future__ import annotations

import hashlib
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


def patch_manifest_for_content(content: str, *, path="docs/README.md") -> dict:
    encoded = content.encode("utf-8", "strict")
    return {
        "changes": [
            {
                "path": path,
                "operation": "modify",
                "content_sha256": hashlib.sha256(encoded).hexdigest(),
                "content_bytes": len(encoded),
            }
        ]
    }


def submit_patch_bundle(
    client: TestClient,
    context,
    run: dict,
    manifest_id: str,
    *,
    content="verified patch content",
    key="patch-bundle-api-v1",
    token=None,
    path="docs/README.md",
):
    return client.post(
        f"/v1/agent/runs/{run['run_id']}/patch-bundles",
        json={
            "manifest_proposal_id": manifest_id,
            "changes": [
                {
                    "path": path,
                    "operation": "modify",
                    "content": content,
                }
            ],
            "idempotency_key": key,
        },
        headers=agent_headers(token or context["tokens"]["implementer"]),
    )


def create_patch_manifest(client: TestClient, context, run: dict, content: str):
    return client.post(
        f"/v1/agent/runs/{run['run_id']}/proposals",
        json={
            "proposal_type": "patch_manifest",
            "proposal": patch_manifest_for_content(content),
            "idempotency_key": "stage107-patch-manifest-v1",
        },
        headers=agent_headers(context["tokens"]["implementer"]),
    )


def test_assigned_agent_stores_encrypted_patch_bundle_linked_to_manifest_idempotently(
    monkeypatch, tmp_path
):
    context = setup_proposal_api(monkeypatch, tmp_path)
    content = "verified patch content"
    with TestClient(api.app) as client:
        run = create_running_implementer_run(client, context)
        manifest = create_patch_manifest(client, context, run, content)
        assert manifest.status_code == 201, manifest.text
        manifest_id = manifest.json()["proposal"]["proposal_id"]

        submitted = submit_patch_bundle(client, context, run, manifest_id, content=content)
        replay = submit_patch_bundle(client, context, run, manifest_id, content=content)
        conflict = submit_patch_bundle(
            client, context, run, manifest_id, content="different bytes"
        )
        foreign_agent = submit_patch_bundle(
            client,
            context,
            run,
            manifest_id,
            content=content,
            key="patch-bundle-foreign-agent-v1",
            token=context["tokens"]["critic"],
        )

    assert submitted.status_code == 201, submitted.text
    assert submitted.headers["cache-control"] == "no-store, max-age=0"
    body = submitted.json()
    metadata = body["patch_bundle"]
    assert body["created"] is True
    assert body["content_stored_encrypted"] is True
    assert body["owner_approval_required"] is True
    assert body["execution_enabled"] is False
    assert body["patch_application_enabled"] is False
    assert metadata["manifest_proposal_id"] == manifest_id
    assert metadata["run_id"] == run["run_id"]
    assert "patch_bundle" not in metadata
    assert "content" not in metadata

    assert replay.status_code == 200
    assert replay.json()["created"] is False
    assert replay.json()["patch_bundle"]["patch_bundle_id"] == metadata["patch_bundle_id"]
    assert conflict.status_code == 409
    assert foreign_agent.status_code == 404

    with sqlite3.connect(context["database"]) as connection:
        row = connection.execute(
            """
            SELECT nonce, ciphertext, manifest_proposal_id, source_sha,
                   task_contract_sha256
            FROM agent_patch_bundles WHERE patch_bundle_id=?
            """,
            (metadata["patch_bundle_id"],),
        ).fetchone()
        events = connection.execute(
            """
            SELECT event_type, actor, details_json FROM agent_run_events
            WHERE run_id=? AND event_type='patch_bundle_stored'
            """,
            (run["run_id"],),
        ).fetchall()

    assert row is not None
    assert len(row[0]) == 12
    assert content.encode("utf-8") not in row[1]
    assert row[2] == manifest_id
    assert row[3] == run["source_sha"]
    assert row[4] == run["task_contract_sha256"]
    assert len(events) == 1
    assert events[0][0] == "patch_bundle_stored"
    assert events[0][1] == "implementer"
    assert content not in events[0][2]

    decrypted = context["proposal_ledger"].get_patch_bundle(metadata["patch_bundle_id"])
    assert decrypted["patch_bundle"]["changes"][0]["content"] == content
    listed = context["proposal_ledger"].list_patch_bundles(run["run_id"])
    assert listed == [metadata]


def test_reviewer_validates_patch_bundle_contents_without_exposing_plaintext(
    monkeypatch, tmp_path
):
    context = setup_proposal_api(monkeypatch, tmp_path)
    content = "verified UTF-8 patch payload"
    with TestClient(api.app) as client:
        run = create_running_implementer_run(client, context)
        manifest = create_patch_manifest(client, context, run, content)
        assert manifest.status_code == 201, manifest.text
        manifest_id = manifest.json()["proposal"]["proposal_id"]
        submitted = submit_patch_bundle(
            client, context, run, manifest_id, content=content
        )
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
                "idempotency_key": "stage107-review-patch-bundle-result-v1",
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
        replay_after_review = submit_patch_bundle(
            client, context, run, manifest_id, content=content
        )
        late_new_bundle = submit_patch_bundle(
            client,
            context,
            run,
            manifest_id,
            content=content,
            key="patch-bundle-after-review-v1",
        )

    assert reviewer_inbox.status_code == 200, reviewer_inbox.text
    packet = reviewer_inbox.json()["reviews"][0]
    assert len(packet["patch_bundle_validations"]) == 1
    entry = packet["patch_bundle_validations"][0]
    assert entry["patch_bundle"]["patch_bundle_id"] == submitted.json()["patch_bundle"]["patch_bundle_id"]
    assert entry["validation"]["status"] == "structurally_valid"
    assert entry["validation"]["owner_approval_required"] is True
    assert entry["validation"]["execution_authorized"] is False
    assert entry["validation"]["patch_application_enabled"] is False
    assert "content" not in entry["patch_bundle"]
    assert content not in str(packet)
    assert packet["patch_bundle_validations"][0]["validation"]["findings"] == [
        "patch_bundle_matches_exact_same_run_manifest",
        "patch_paths_and_operations_match_manifest",
        "all_utf8_content_byte_counts_and_sha256_digests_match",
        "patch_content_verified_but_not_materialized",
        "owner_approval_and_separate_execution_authorization_still_required",
    ]
    assert replay_after_review.status_code == 200
    assert replay_after_review.json()["created"] is False
    assert late_new_bundle.status_code == 422
    assert reviewer_inbox.json()["approval_enabled"] is False
    assert reviewer_inbox.json()["execution_enabled"] is False


def test_reviewer_rejects_patch_bundle_when_content_hash_or_byte_count_differs(
    monkeypatch, tmp_path
):
    context = setup_proposal_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        run = create_running_implementer_run(client, context)
        manifest = create_patch_manifest(
            client, context, run, "content in manifest"
        )
        assert manifest.status_code == 201, manifest.text
        manifest_id = manifest.json()["proposal"]["proposal_id"]
        submitted = submit_patch_bundle(
            client,
            context,
            run,
            manifest_id,
            content="different content",
        )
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
                "idempotency_key": "stage107-invalid-patch-result-v1",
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
    report = reviewer_inbox.json()["reviews"][0]["patch_bundle_validations"][0]["validation"]
    assert report["status"] == "rejected"
    assert report["findings"] == [
        "patch_bundle_content_does_not_match_manifest_digest"
    ]
    assert report["execution_authorized"] is False
    assert report["patch_application_enabled"] is False


def test_reviewer_rejects_patch_bundle_path_not_declared_by_manifest(
    monkeypatch, tmp_path
):
    context = setup_proposal_api(monkeypatch, tmp_path)
    content = "content in manifest"
    with TestClient(api.app) as client:
        run = create_running_implementer_run(client, context)
        manifest = create_patch_manifest(client, context, run, content)
        assert manifest.status_code == 201, manifest.text
        manifest_id = manifest.json()["proposal"]["proposal_id"]
        submitted = submit_patch_bundle(
            client,
            context,
            run,
            manifest_id,
            content=content,
            path="docs/OTHER.md",
        )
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
                "idempotency_key": "stage107-path-mismatch-result-v1",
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
    report = reviewer_inbox.json()["reviews"][0]["patch_bundle_validations"][0]["validation"]
    assert report["status"] == "rejected"
    assert report["findings"] == ["patch_bundle_paths_do_not_match_manifest"]
    assert report["execution_authorized"] is False


def test_reviewer_fails_closed_when_patch_bundle_audit_metadata_is_tampered(
    monkeypatch, tmp_path
):
    context = setup_proposal_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        run = create_running_implementer_run(client, context)
        content = "content in manifest"
        manifest = create_patch_manifest(client, context, run, content)
        assert manifest.status_code == 201, manifest.text
        manifest_id = manifest.json()["proposal"]["proposal_id"]
        submitted = submit_patch_bundle(
            client, context, run, manifest_id, content=content
        )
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
                "idempotency_key": "stage107-tampered-bundle-audit-result-v1",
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

        def mismatched_bundle_event(run_id, *, limit=200):
            events = original_list_events(run_id, limit=limit)
            for event in events:
                if event["event_type"] == "patch_bundle_stored":
                    event["details"]["manifest_proposal_id"] = (
                        "00000000-0000-4000-8000-000000000000"
                    )
            return events

        monkeypatch.setattr(context["runs"], "list_events", mismatched_bundle_event)
        reviewer_inbox = client.post(
            "/v1/agent/reviews/inbox",
            json={"run_id": run["run_id"]},
            headers=agent_headers(context["tokens"]["reviewer"]),
        )

    assert reviewer_inbox.status_code == 503
    assert "no review packet was issued" in reviewer_inbox.json()["detail"]


def test_reviewer_fails_closed_when_patch_bundle_audit_event_is_missing(
    monkeypatch, tmp_path
):
    context = setup_proposal_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        run = create_running_implementer_run(client, context)
        manifest = create_patch_manifest(
            client, context, run, "content in manifest"
        )
        assert manifest.status_code == 201, manifest.text
        manifest_id = manifest.json()["proposal"]["proposal_id"]
        submitted = submit_patch_bundle(
            client, context, run, manifest_id, content="content in manifest"
        )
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
                "idempotency_key": "stage107-missing-bundle-audit-result-v1",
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

        def missing_bundle_event(run_id, *, limit=200):
            events = original_list_events(run_id, limit=limit)
            return [
                event for event in events
                if event["event_type"] != "patch_bundle_stored"
            ]

        monkeypatch.setattr(context["runs"], "list_events", missing_bundle_event)
        reviewer_inbox = client.post(
            "/v1/agent/reviews/inbox",
            json={"run_id": run["run_id"]},
            headers=agent_headers(context["tokens"]["reviewer"]),
        )

    assert reviewer_inbox.status_code == 503
    assert "no review packet was issued" in reviewer_inbox.json()["detail"]
    assert len(context["proposal_ledger"].list_patch_bundles(run["run_id"])) == 1


def test_legacy_proposal_database_is_upgraded_without_rebuilding_existing_proposal_rows(
    monkeypatch, tmp_path
):
    context = setup_proposal_api(monkeypatch, tmp_path)
    with TestClient(api.app) as client:
        run = create_running_implementer_run(client, context)
        proposal = submit_proposal(client, context, run)
        assert proposal.status_code == 201, proposal.text
        proposal_id = proposal.json()["proposal"]["proposal_id"]

        with sqlite3.connect(context["database"]) as connection:
            connection.execute("DROP TABLE agent_patch_bundles")
            connection.commit()

        upgraded = AgentProposalLedger(
            context["runs"],
            key_provider=context["proposal_ledger"].key_provider,
        )
        assert upgraded.get_proposal(proposal_id)["proposal"] == valid_plan(run)
        with sqlite3.connect(context["database"]) as connection:
            table = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='agent_patch_bundles'"
            ).fetchone()
            foreign_key_errors = connection.execute("PRAGMA foreign_key_check").fetchall()

    assert table is not None
    assert foreign_key_errors == []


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

