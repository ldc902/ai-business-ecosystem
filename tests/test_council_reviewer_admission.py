from __future__ import annotations

import hashlib
import uuid
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from ai_company.agent_registry import AgentRegistry
from ai_company.council_reviewer_admission import (
    CouncilReviewerAdmissionBlocked,
    CouncilReviewerAdmissionService,
)
from ai_company.council_review_evidence import combine_verified_council_evidence
from ai_company.council_review_ledger import CouncilReviewLedger
from ai_company.github_actions_oidc import VerifiedReviewerWorkflowIdentity
from ai_company.github_actions_reviewer_run import VerifiedReviewerRunPRBinding
from council_review_evidence_fixtures import build_inputs


REPOSITORY_ID = "1474456259"
OWNER_ID = "296272906"
RUN_NAMESPACE = uuid.UUID("7b1d74d8-e1f8-4c3d-83b8-1b91fc4d9f18")
CORRELATION_NAMESPACE = uuid.UUID("31b330a5-1e5e-4c0e-84dc-7c30a31e6b8d")


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class StubOIDCVerifier:
    def __init__(self, identity):
        self.identity = identity
        self.calls = []

    def verify(self, token, **kwargs):
        self.calls.append((token, kwargs))
        return self.identity


class StubRunVerifier:
    def __init__(self, binding):
        self.binding = binding
        self.calls = []

    def verify(self, identity, envelope):
        self.calls.append((identity, envelope))
        return self.binding


def configure_agent(registry: AgentRegistry, *, enable: bool) -> dict:
    registry.configure_agent(
        "architect",
        display_name="Architect Reviewer",
        role="architect",
        provider="openai",
        model="gpt-4o-mini",
        adapter_version="openai-adapter-v1",
        modalities=["text"],
        capabilities=["code_review"],
        declared_scopes=["read_only_review"],
        actor="test-owner",
        reason="Configure a deterministic council admission test profile",
    )
    if enable:
        profile, changed = registry.transition_agent(
            "architect",
            new_status="enabled",
            actor="test-owner",
            reason="Enable the configured test reviewer for admission",
        )
        assert changed is True
        return profile
    return registry.get_agent("architect")


def identity_and_binding(envelope):
    role = "architect"
    workflow_run_id = 87654321
    workflow_run_attempt = 1
    run_id = str(
        uuid.uuid5(
            RUN_NAMESPACE,
            f"{REPOSITORY_ID}:{workflow_run_id}:{workflow_run_attempt}:{role}",
        )
    )
    correlation_id = str(
        uuid.uuid5(
            CORRELATION_NAMESPACE,
            f"{REPOSITORY_ID}:{workflow_run_id}:{workflow_run_attempt}:{role}",
        )
    )
    merge_ref = f"refs/pull/{envelope.pull_request_number}/merge"
    caller_path = ".github/workflows/council-review-dispatch.yml"
    caller_sha = "c" * 40
    workflow_sha = "d" * 40
    identity = VerifiedReviewerWorkflowIdentity(
        role=role,
        agent_id=role,
        credential_id=f"gha-{run_id}",
        run_id=run_id,
        correlation_id=correlation_id,
        repository_full_name=envelope.repository_full_name,
        repository_id=REPOSITORY_ID,
        repository_owner_id=OWNER_ID,
        workflow_run_id=workflow_run_id,
        workflow_run_attempt=workflow_run_attempt,
        pull_request_number=envelope.pull_request_number,
        head_ref=envelope.head_ref,
        base_ref=envelope.base_ref,
        ref=merge_ref,
        caller_sha=caller_sha,
        workflow_sha=workflow_sha,
        caller_workflow_ref=f"{envelope.repository_full_name}/{caller_path}@{merge_ref}",
        job_workflow_ref=(
            f"{envelope.repository_full_name}/.github/workflows/"
            f"council-review-{role}.yml@{'e' * 40}"
        ),
        token_jti_sha256=digest("one-time-jti"),
        claims_sha256=digest("verified-claims"),
        verified_at=timestamp(),
    )
    binding = VerifiedReviewerRunPRBinding(
        repository_full_name=envelope.repository_full_name,
        repository_id=REPOSITORY_ID,
        pull_request_number=envelope.pull_request_number,
        pull_request_url=envelope.pull_request_url,
        workflow_run_id=workflow_run_id,
        workflow_run_attempt=workflow_run_attempt,
        workflow_run_url=(
            f"https://github.com/{envelope.repository_full_name}/actions/runs/{workflow_run_id}"
        ),
        workflow_id=123456,
        workflow_path=caller_path,
        workflow_name="Council Review Dispatcher",
        event="pull_request",
        status="in_progress",
        caller_sha=caller_sha,
        base_ref=envelope.base_ref,
        base_sha=envelope.base_sha,
        head_ref=envelope.head_ref,
        head_sha=envelope.head_sha,
        source_repository_full_name=envelope.repository_full_name,
        source_repository_id=REPOSITORY_ID,
        envelope_sha256=envelope.sha256,
        verified_at=timestamp(),
        evidence_sha256=digest("run-evidence"),
    )
    return identity, binding


def make_service(tmp_path, *, enabled: bool = True):
    envelope, source, checks, policy = build_inputs()
    evidence = combine_verified_council_evidence(
        envelope,
        source=source,
        checks=checks,
        policy=policy,
    )
    database_path = str(tmp_path / "admission.sqlite3")
    ledger = CouncilReviewLedger(database_path)
    ledger.create_round(
        envelope,
        policy_version="stage98/1",
        created_by="bootstrap-service",
    )
    registry = AgentRegistry(database_path)
    profile = configure_agent(registry, enable=enabled)
    identity, binding = identity_and_binding(envelope)
    oidc = StubOIDCVerifier(identity)
    run = StubRunVerifier(binding)
    service = CouncilReviewerAdmissionService(
        ledger=ledger,
        agent_registry=registry,
        oidc_verifier=oidc,
        run_verifier=run,
        evidence_loader=lambda _envelope: evidence,
    )
    return service, ledger, registry, envelope, identity, profile, oidc, run


def test_admission_derives_registry_snapshot_and_consumes_jti_without_casting_vote(tmp_path):
    service, ledger, registry, envelope, identity, profile, oidc, run = make_service(tmp_path)

    result = service.admit(envelope.round_id, "opaque-test-token")

    assert result["status"] == "admitted"
    assert result["assignment_created"] is True
    assert result["role"] == "architect"
    assert result["agent_id"] == "architect"
    assert result["registry_version"] == profile["version"]
    assert result["provider_id"] == "openai"
    assert result["model_id"] == "gpt-4o-mini"
    assert result["adapter_version"] == "openai-adapter-v1"
    assert result["task_packet_sha256"] == result["task_packet"]["sha256"]
    assert result["task_contract_sha256"] == result["task_packet"]["task_contract_sha256"]
    assert result["task_input_sha256"] == result["task_packet_sha256"]
    task_payload = result["task_packet"]["payload"]
    assert task_payload["review_source"]["head_sha"] == envelope.head_sha
    assert task_payload["review_source"]["files"][0]["patch_text"].startswith("--- /dev/null")
    assert task_payload["reviewer"]["role"] == "architect"
    assert task_payload["authority"]["may_cast_vote"] is False
    assert task_payload["authority"]["may_execute_code"] is False
    assert result["vote_authorized"] is False
    assert result["model_execution_proven"] is False
    assert result["merge_authorized"] is False
    assert result["deployment_authorized"] is False
    assert oidc.calls[0][1] == {
        "expected_pull_request_number": envelope.pull_request_number,
        "expected_head_ref": envelope.head_ref,
        "expected_base_ref": envelope.base_ref,
    }
    assert run.calls
    assignments = ledger.list_assignments(envelope.round_id)
    assert len(assignments) == 1
    assert assignments[0]["provider_id"] == profile["provider"]
    assert assignments[0]["model_id"] == profile["model"]
    assert assignments[0]["adapter_version"] == profile["adapter_version"]
    assert assignments[0]["registry_version"] == profile["version"]
    assert assignments[0]["task_input_sha256"] == result["task_packet_sha256"]
    assert assignments[0]["task_contract_sha256"] == result["task_contract_sha256"]
    assert ledger.list_votes(envelope.round_id) == []


def test_admission_refuses_registered_or_disabled_agent_without_creating_assignment(tmp_path):
    service, ledger, registry, envelope, identity, profile, oidc, run = make_service(
        tmp_path,
        enabled=False,
    )

    with pytest.raises(CouncilReviewerAdmissionBlocked, match="disabled"):
        service.admit(envelope.round_id, "opaque-test-token")

    assert ledger.list_assignments(envelope.round_id) == []
    assert ledger.list_votes(envelope.round_id) == []


def test_admission_rejects_a_second_consumption_of_the_same_jti(tmp_path):
    service, ledger, registry, envelope, identity, profile, oidc, run = make_service(tmp_path)

    service.admit(envelope.round_id, "opaque-test-token")
    with pytest.raises(CouncilReviewerAdmissionBlocked, match="could not be consumed"):
        service.admit(envelope.round_id, "opaque-test-token")

    assert len(ledger.list_assignments(envelope.round_id)) == 1
    assert ledger.list_votes(envelope.round_id) == []


def test_invalid_round_id_is_refused_without_attempting_oidc_verification(tmp_path):
    service, ledger, registry, envelope, identity, profile, oidc, run = make_service(tmp_path)

    with pytest.raises(CouncilReviewerAdmissionBlocked, match="round or envelope is unavailable"):
        service.admit("not-a-canonical-uuid", "opaque-test-token")

    assert oidc.calls == []
    assert run.calls == []
    assert ledger.list_assignments(envelope.round_id) == []


def test_stale_oidc_identity_is_rejected_before_assignment_creation(tmp_path):
    service, ledger, registry, envelope, identity, profile, oidc, run = make_service(tmp_path)
    oidc.identity = replace(
        identity,
        verified_at=(datetime.now(timezone.utc) - timedelta(minutes=11))
        .isoformat(timespec="microseconds")
        .replace("+00:00", "Z"),
    )

    with pytest.raises(CouncilReviewerAdmissionBlocked, match="older than its admission window"):
        service.admit(envelope.round_id, "opaque-test-token")

    assert run.calls
    assert ledger.list_assignments(envelope.round_id) == []
    assert ledger.list_votes(envelope.round_id) == []


def test_untyped_oidc_verifier_result_is_rejected_before_run_verification(tmp_path):
    service, ledger, registry, envelope, identity, profile, oidc, run = make_service(tmp_path)
    oidc.identity = {"role": "architect", "agent_id": "architect"}

    with pytest.raises(CouncilReviewerAdmissionBlocked, match="validated reviewer identity"):
        service.admit(envelope.round_id, "opaque-test-token")

    assert oidc.calls
    assert run.calls == []
    assert ledger.list_assignments(envelope.round_id) == []
    assert ledger.list_votes(envelope.round_id) == []



def test_admission_service_requires_shared_sqlite_database_for_atomic_registry_check(tmp_path):
    ledger = CouncilReviewLedger(str(tmp_path / "council.sqlite3"))
    registry = AgentRegistry(str(tmp_path / "agent-registry.sqlite3"))

    with pytest.raises(ValueError, match="must share the same SQLite database"):
        CouncilReviewerAdmissionService(
            ledger=ledger,
            agent_registry=registry,
            oidc_verifier=object(),
            run_verifier=object(),
            evidence_loader=lambda _envelope: None,
        )
