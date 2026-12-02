from __future__ import annotations

import hashlib
import json

import pytest

from ai_company.agent_review_client import AgentReviewClient, AgentReviewClientError


def review_packet():
    contract = {
        "objective": "Verify a local reviewer fails closed without evidence.",
        "acceptance_criteria": ["Do not approve simulated results."],
        "path_allowlist": ["src/ai_company/agent_review_client.py"],
        "source_branch": "feature/review-client-test",
        "source_sha": "a" * 40,
    }
    encoded = json.dumps(
        contract, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    return {
        "run": {
            "run_id": "5f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82",
            "correlation_id": "7f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82",
            "agent_id": "implementer",
            "status": "awaiting_review",
            "source_branch": "feature/review-client-test",
            "source_sha": "a" * 40,
            "task_contract": contract,
            "task_contract_sha256": hashlib.sha256(encoded.encode("utf-8")).hexdigest(),
        },
        "task_result": {
            "message_id": "8f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82",
            "correlation_id": "7f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82",
            "sender_agent_id": "implementer",
            "recipient_agent_id": "reviewer",
            "message_type": "task_result",
            "status": "recorded",
            "payload": {
                "summary": "SIMULATED: no actual task execution.",
                "artifact_refs": [],
            },
        },
    }


def test_review_packet_accepts_matching_source_and_contract_digest():
    packet = review_packet()

    run_id, correlation_id, agent_id, contract, message = AgentReviewClient._validate_packet(
        packet
    )

    assert run_id == packet["run"]["run_id"]
    assert correlation_id == packet["run"]["correlation_id"]
    assert agent_id == "implementer"
    assert contract["source_sha"] == "a" * 40
    assert message["message_type"] == "task_result"


@pytest.mark.parametrize(
    "mutation",
    [
        lambda packet: packet["run"].update(task_contract_sha256="0" * 64),
        lambda packet: packet["run"].update(source_sha="b" * 40),
        lambda packet: packet["task_result"].update(sender_agent_id="research"),
        lambda packet: packet["task_result"].update(recipient_agent_id="critic"),
        lambda packet: packet["task_result"].update(correlation_id="9f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"),
        lambda packet: packet["run"].update(status="running"),
        lambda packet: packet["task_result"].update(status="acknowledged"),
    ],
)
def test_review_packet_rejects_tampered_identity_or_source(mutation):
    packet = review_packet()
    mutation(packet)

    with pytest.raises(AgentReviewClientError):
        AgentReviewClient._validate_packet(packet)


def test_review_packet_rejects_non_mapping_and_malformed_result_payload():
    with pytest.raises(AgentReviewClientError):
        AgentReviewClient._validate_packet("not-an-object")

    packet = review_packet()
    packet["task_result"]["payload"]["artifact_refs"] = ["not-text", 12]
    with pytest.raises(AgentReviewClientError):
        AgentReviewClient._validate_packet(packet)
