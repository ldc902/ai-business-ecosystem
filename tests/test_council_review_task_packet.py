from __future__ import annotations

import json
import uuid
from dataclasses import replace

import pytest

from ai_company.council_review_evidence import combine_verified_council_evidence
from ai_company.council_review_task_packet import (
    CouncilReviewTaskPacketError,
    build_council_review_task_packet,
)
from council_review_evidence_fixtures import build_inputs


def build_packet(*, evidence_override=None, max_packet_bytes=16_000, registry_version=3):
    envelope, source, checks, policy = build_inputs()
    evidence = evidence_override or combine_verified_council_evidence(
        envelope,
        source=source,
        checks=checks,
        policy=policy,
    )
    return build_council_review_task_packet(
        envelope,
        evidence,
        assignment_id=str(uuid.uuid4()),
        role="architect",
        agent_id="architect",
        run_id="91f993bc-f7f2-4d1e-9ca3-401c117c77a4",
        correlation_id="6a442e58-d5a3-4811-9b7d-75a9a08a5b6e",
        registry_version=registry_version,
        provider_id="openai",
        model_id="gpt-4o-mini",
        adapter_version="openai-adapter-v1",
        max_packet_bytes=max_packet_bytes,
    )


def test_packet_contains_full_verified_source_and_exact_check_policy_evidence():
    packet = build_packet()
    document = json.loads(packet.canonical_bytes.decode("utf-8"))

    assert packet.sha256
    assert packet.task_contract_sha256 == document["task_contract_sha256"]
    assert document["task_contract"]["may_cast_vote"] is False
    assert document["task_contract"]["may_merge"] is False
    assert document["task_contract"]["may_deploy"] is False
    assert document["task_contract"]["may_execute_code"] is False
    assert document["authority"]["may_cast_vote"] is False
    assert document["review_source"]["files"][0]["path"] == "src/reviewed.py"
    assert document["review_source"]["files"][0]["patch_text"].startswith("--- /dev/null")
    assert document["verified_context"]["check_inventory"]["schema_version"] == 1
    assert document["verified_context"]["policy_snapshot"]["ruleset"]["ruleset_id"] > 0
    assert len(document["review_instructions"]["source_handling_rules"]) >= 5
    response = packet.to_dict()
    assert response["sha256"] == packet.sha256
    assert response["byte_length"] == len(packet.canonical_bytes)


def test_same_assignment_and_evidence_reproduce_the_same_packet_digest():
    envelope, source, checks, policy = build_inputs()
    evidence = combine_verified_council_evidence(envelope, source=source, checks=checks, policy=policy)
    assignment_id = str(uuid.uuid4())
    run_id = "91f993bc-f7f2-4d1e-9ca3-401c117c77a4"
    correlation_id = "6a442e58-d5a3-4811-9b7d-75a9a08a5b6e"
    values = dict(
        assignment_id=assignment_id,
        role="architect",
        agent_id="architect",
        run_id=run_id,
        correlation_id=correlation_id,
        registry_version=3,
        provider_id="openai",
        model_id="gpt-4o-mini",
        adapter_version="openai-adapter-v1",
    )
    first = build_council_review_task_packet(envelope, evidence, **values)
    second = build_council_review_task_packet(envelope, evidence, **values)
    assert first.sha256 == second.sha256
    assert first.canonical_bytes == second.canonical_bytes


def test_packet_changes_when_reviewer_registry_snapshot_changes():
    fixed_now = "2026-12-06T00:00:00.000000Z"
    envelope, source, checks, policy = build_inputs(now=fixed_now)
    evidence = combine_verified_council_evidence(
        envelope,
        source=source,
        checks=checks,
        policy=policy,
        verified_at=fixed_now,
    )
    common = {
        "assignment_id": "9cce1689-dbe8-48bd-9b8d-2f2eeed47904",
        "role": "architect",
        "agent_id": "architect",
        "run_id": "91f993bc-f7f2-4d1e-9ca3-401c117c77a4",
        "correlation_id": "6a442e58-d5a3-4811-9b7d-75a9a08a5b6e",
        "provider_id": "openai",
        "model_id": "gpt-4o-mini",
        "adapter_version": "openai-adapter-v1",
    }
    first = build_council_review_task_packet(
        envelope, evidence, registry_version=3, **common
    )
    second = build_council_review_task_packet(
        envelope, evidence, registry_version=4, **common
    )
    assert first.sha256 != second.sha256


def test_packet_refuses_missing_source_patch_or_missing_typed_evidence():
    envelope, source, checks, policy = build_inputs()
    evidence = combine_verified_council_evidence(envelope, source=source, checks=checks, policy=policy)
    common = dict(
        assignment_id=str(uuid.uuid4()),
        role="architect",
        agent_id="architect",
        run_id="91f993bc-f7f2-4d1e-9ca3-401c117c77a4",
        correlation_id="6a442e58-d5a3-4811-9b7d-75a9a08a5b6e",
        registry_version=3,
        provider_id="openai",
        model_id="gpt-4o-mini",
        adapter_version="openai-adapter-v1",
    )

    no_patches = replace(source, review_patches=())
    changed_evidence = replace(evidence, source_evidence=no_patches)
    with pytest.raises(CouncilReviewTaskPacketError, match="complete source diff"):
        build_council_review_task_packet(envelope, changed_evidence, **common)

    with pytest.raises(CouncilReviewTaskPacketError, match="Typed source"):
        build_council_review_task_packet(
            envelope,
            replace(evidence, source_evidence=None),
            **common,
        )


def test_packet_refuses_oversize_source_instead_of_truncating():
    with pytest.raises(CouncilReviewTaskPacketError, match="no source was truncated"):
        build_packet(max_packet_bytes=1)
