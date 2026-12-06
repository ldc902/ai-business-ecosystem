from __future__ import annotations

import base64
import hashlib
import json
import sqlite3
import uuid
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from ai_company.agent_registry import AgentRegistry
from ai_company.council_review_execution import (
    CouncilExecutionReceiptSignatureStore,
    SignedCouncilExecutionReceipt,
)
from ai_company.council_review_envelope import CouncilReviewEnvelope, CouncilReviewEnvelopeError
from ai_company.github_actions_oidc import VerifiedReviewerWorkflowIdentity
from ai_company.github_actions_reviewer_run import VerifiedReviewerRunPRBinding
from ai_company.council_review_evidence import combine_verified_council_evidence
from council_review_evidence_fixtures import build_inputs
from ai_company.council_review_ledger import (
    AuthenticatedReviewerContext,
    CouncilExecutionReceipt,
    CouncilFinding,
    CouncilReviewAssignment,
    CouncilReviewConflict,
    CouncilReviewForbidden,
    CouncilReviewLedger,
    CouncilReviewLedgerError,
    CouncilReviewNotFound,
)


def new_id() -> str:
    return str(uuid.uuid4())


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def make_envelope(**changes) -> CouncilReviewEnvelope:
    created = timestamp()
    fields = {
        "round_id": new_id(),
        "repository_node_id": "R_kgDOV-Jqww",
        "repository_full_name": "ldc902/ai-business-ecosystem",
        "repository_url": "https://github.com/ldc902/ai-business-ecosystem",
        "pull_request_number": 208,
        "pull_request_url": "https://github.com/ldc902/ai-business-ecosystem/pull/208",
        "pull_request_state": "open",
        "pull_request_is_draft": True,
        "pull_request_author_node_id": "U_kgDOEajECg",
        "pull_request_author_login": "ldc902",
        "base_ref": "main",
        "base_sha": "a" * 40,
        "head_ref": "feat/stage-98",
        "head_sha": "b" * 40,
        "merge_base_sha": "a" * 40,
        "head_repository_node_id": "R_kgDOV-Jqww",
        "head_repository_full_name": "ldc902/ai-business-ecosystem",
        "head_repository_url": "https://github.com/ldc902/ai-business-ecosystem",
        "diff_manifest_sha256": digest("diff"),
        "diff_manifest_base_sha": "a" * 40,
        "diff_manifest_head_sha": "b" * 40,
        "diff_manifest_schema_version": 1,
        "diff_file_count": 2,
        "diff_total_blob_bytes": 120,
        "check_inventory_sha256": digest("checks"),
        "required_ci_run_ids": (1001,),
        "required_codeql_run_ids": (1002,),
        "created_at": created,
        "expires_at": "2099-01-01T00:00:00Z",
        "verified_at": created,
    }
    fields.update(changes)
    return CouncilReviewEnvelope(**fields)


def make_assignment(
    envelope: CouncilReviewEnvelope,
    role_name: str,
    *,
    provider: str | None = None,
    model: str | None = None,
    adapter: str = "adapter-v1",
    scopes: tuple[str, ...] = (
        "pull_requests:read",
        "contents:read",
        "checks:read",
        "actions:read",
        "code_scanning:read",
        "deployments:read",
    ),
    **changes,
) -> CouncilReviewAssignment:
    provider_id = provider or {
        "architect": "openai",
        "reviewer": "deepseek",
        "test_engineer": "groq",
    }[role_name]
    model_id = model or {
        "architect": "gpt-4o-mini",
        "reviewer": "deepseek-chat",
        "test_engineer": "llama-3.3-70b",
    }[role_name]
    adapter_by_provider = {
        "openai": "openai-adapter-v1",
        "deepseek": "deepseek-chat-v1",
        "groq": "groq-chat-v1",
        "ollama_local": "ollama-local-runtime-v1",
    }
    adapter_version = adapter if adapter != "adapter-v1" else adapter_by_provider[provider_id]
    defaults = {
        "assignment_id": new_id(),
        "round_id": envelope.round_id,
        "role": role_name,
        "agent_id": role_name,
        "credential_id": f"cred-{role_name}-{uuid.uuid4().hex}",
        "run_id": new_id(),
        "correlation_id": new_id(),
        "registry_version": 3,
        "provider_id": provider_id,
        "model_id": model_id,
        "adapter_version": adapter_version,
        "task_contract_sha256": digest(role_name + "-contract"),
        "task_input_sha256": digest(role_name + "-input"),
        "read_only_scopes": scopes,
        "assigned_at": timestamp(),
        "expires_at": "2098-12-31T00:00:00Z",
    }
    defaults.update(changes)
    return CouncilReviewAssignment(**defaults)


def make_context(assignment: CouncilReviewAssignment, **changes) -> AuthenticatedReviewerContext:
    values = {
        "agent_id": assignment.agent_id,
        "role": assignment.role,
        "credential_id": assignment.credential_id,
        "run_id": assignment.run_id,
        "correlation_id": assignment.correlation_id,
        "registry_version": assignment.registry_version,
        "provider_id": assignment.provider_id,
        "model_id": assignment.model_id,
        "adapter_version": assignment.adapter_version,
    }
    values.update(changes)
    return AuthenticatedReviewerContext(**values)


def make_receipt(
    envelope: CouncilReviewEnvelope,
    assignment: CouncilReviewAssignment,
    *,
    receipt_id: str | None = None,
    provider_id: str | None = None,
    **changes,
) -> CouncilExecutionReceipt:
    values = {
        "receipt_id": receipt_id or f"receipt-{assignment.role}-{uuid.uuid4().hex}",
        "assignment_id": assignment.assignment_id,
        "round_id": envelope.round_id,
        "envelope_sha256": envelope.sha256,
        "task_input_sha256": assignment.task_input_sha256,
        "provider_id": provider_id or assignment.provider_id,
        "model_id": assignment.model_id,
        "adapter_version": assignment.adapter_version,
        "receipt_sha256": digest("receipt-" + assignment.role),
        "output_sha256": digest("output-" + assignment.role),
        "runtime_sha256": None,
        "issued_at": timestamp(),
    }
    values.update(changes)
    return CouncilExecutionReceipt(**values)


def configure_review_registry(database_path: str) -> AgentRegistry:
    registry = AgentRegistry(database_path)
    profiles = (
        ("architect", "openai", "gpt-4o-mini", "openai-adapter-v1"),
        ("reviewer", "deepseek", "deepseek-chat", "deepseek-chat-v1"),
        ("test_engineer", "groq", "llama-3.3-70b", "groq-chat-v1"),
    )
    for role, provider, model, adapter in profiles:
        registry.configure_agent(
            role,
            display_name=f"{role.replace('_', ' ').title()} Reviewer",
            role=role,
            provider=provider,
            model=model,
            adapter_version=adapter,
            modalities=["text"],
            capabilities=["code_review"],
            declared_scopes=["read_only_review"],
            actor="test-owner",
            reason="Configure a dedicated source review identity",
        )
        registry.transition_agent(
            role,
            new_status="enabled",
            actor="test-owner",
            reason="Enable a configured source review identity",
        )
    return registry


def create_open_round(tmp_path):
    database_path = str(tmp_path / "council.sqlite3")
    ledger = CouncilReviewLedger(database_path)
    configure_review_registry(database_path)
    envelope = make_envelope()
    ledger.create_round(envelope, policy_version="stage98/1", created_by="bootstrap-service")
    return ledger, envelope


def create_open_round_with_evidence(tmp_path):
    envelope, source, checks, policy = build_inputs()
    evidence = combine_verified_council_evidence(
        envelope,
        source=source,
        checks=checks,
        policy=policy,
    )
    database_path = str(tmp_path / "council-with-evidence.sqlite3")
    ledger = CouncilReviewLedger(database_path)
    configure_review_registry(database_path)
    ledger.create_round(envelope, policy_version="stage98/1", created_by="bootstrap-service")
    return ledger, envelope, evidence


def make_oidc_identity_and_run_binding(
    envelope: CouncilReviewEnvelope,
    assignment: CouncilReviewAssignment,
    *,
    jti_value: str = "one-time-gha-jti",
    workflow_run_id: int = 7001,
    workflow_run_attempt: int = 1,
    verified_at: str | None = None,
) -> tuple[VerifiedReviewerWorkflowIdentity, VerifiedReviewerRunPRBinding]:
    at = verified_at or timestamp()
    jti_sha256 = digest(jti_value)
    caller_sha = "c" * 40
    workflow_sha = "d" * 40
    reusable_sha = "e" * 40
    dispatcher_path = ".github/workflows/council-review-dispatch.yml"
    role_path = f".github/workflows/council-review-{assignment.role}.yml"
    merge_ref = f"refs/pull/{envelope.pull_request_number}/merge"
    run_identity = str(
        uuid.uuid5(
            uuid.UUID("7b1d74d8-e1f8-4c3d-83b8-1b91fc4d9f18"),
            f"1474456259:{workflow_run_id}:{workflow_run_attempt}:{assignment.role}",
        )
    )
    correlation_identity = str(
        uuid.uuid5(
            uuid.UUID("31b330a5-1e5e-4c0e-84dc-7c30a31e6b8d"),
            f"1474456259:{workflow_run_id}:{workflow_run_attempt}:{assignment.role}",
        )
    )
    identity = VerifiedReviewerWorkflowIdentity(
        role=assignment.role,
        agent_id=assignment.agent_id,
        credential_id=f"gha-{run_identity}",
        run_id=run_identity,
        correlation_id=correlation_identity,
        repository_full_name=envelope.repository_full_name,
        repository_id="1474456259",
        repository_owner_id="296272906",
        workflow_run_id=workflow_run_id,
        workflow_run_attempt=workflow_run_attempt,
        pull_request_number=envelope.pull_request_number,
        head_ref=envelope.head_ref,
        base_ref=envelope.base_ref,
        ref=merge_ref,
        caller_sha=caller_sha,
        workflow_sha=workflow_sha,
        caller_workflow_ref=f"{envelope.repository_full_name}/{dispatcher_path}@{merge_ref}",
        job_workflow_ref=f"{envelope.repository_full_name}/{role_path}@{reusable_sha}",
        token_jti_sha256=jti_sha256,
        claims_sha256=digest("claims-" + jti_value),
        verified_at=at,
    )
    binding = VerifiedReviewerRunPRBinding(
        repository_full_name=envelope.repository_full_name,
        repository_id=identity.repository_id,
        pull_request_number=envelope.pull_request_number,
        pull_request_url=envelope.pull_request_url,
        workflow_run_id=workflow_run_id,
        workflow_run_attempt=workflow_run_attempt,
        workflow_run_url=f"https://github.com/{envelope.repository_full_name}/actions/runs/{workflow_run_id}",
        workflow_id=9001,
        workflow_path=dispatcher_path,
        workflow_name="Council Review Dispatcher",
        event="pull_request",
        status="in_progress",
        caller_sha=caller_sha,
        base_ref=envelope.base_ref,
        base_sha=envelope.base_sha,
        head_ref=envelope.head_ref,
        head_sha=envelope.head_sha,
        source_repository_full_name=envelope.repository_full_name,
        source_repository_id=identity.repository_id,
        envelope_sha256=envelope.sha256,
        verified_at=at,
        evidence_sha256=digest("run-binding-" + jti_value),
    )
    return identity, binding


def add_oidc_assignment(
    ledger: CouncilReviewLedger,
    envelope: CouncilReviewEnvelope,
    role_name: str,
    *,
    workflow_run_id: int = 7001,
    workflow_run_attempt: int = 1,
    **changes,
) -> CouncilReviewAssignment:
    run_identity = str(
        uuid.uuid5(
            uuid.UUID("7b1d74d8-e1f8-4c3d-83b8-1b91fc4d9f18"),
            f"1474456259:{workflow_run_id}:{workflow_run_attempt}:{role_name}",
        )
    )
    correlation_identity = str(
        uuid.uuid5(
            uuid.UUID("31b330a5-1e5e-4c0e-84dc-7c30a31e6b8d"),
            f"1474456259:{workflow_run_id}:{workflow_run_attempt}:{role_name}",
        )
    )
    profile = AgentRegistry(ledger.database_path).get_agent(role_name)
    if not isinstance(profile, dict) or profile.get("status") != "enabled":
        raise AssertionError("OIDC ledger tests require an enabled reviewer registry profile.")
    changes.setdefault("registry_version", profile["version"])
    changes.setdefault("provider", profile["provider"])
    changes.setdefault("model", profile["model"])
    changes.setdefault("adapter", profile["adapter_version"])
    return add_assignment(
        ledger,
        envelope,
        role_name,
        credential_id=f"gha-{run_identity}",
        run_id=run_identity,
        correlation_id=correlation_identity,
        **changes,
    )


def add_assignment(ledger, envelope, role, **kwargs):
    profile = AgentRegistry(ledger.database_path).get_agent(role)
    if not isinstance(profile, dict):
        raise AssertionError("A configured reviewer registry profile is required.")
    kwargs.setdefault("registry_version", profile["version"])
    kwargs.setdefault("provider", profile["provider"])
    kwargs.setdefault("model", profile["model"])
    requested_provider = kwargs.get("provider", profile["provider"])
    if "adapter" not in kwargs:
        provider_adapters = {
            "openai": "openai-adapter-v1",
            "deepseek": "deepseek-chat-v1",
            "groq": "groq-chat-v1",
            "ollama_local": "ollama-local-runtime-v1",
        }
        kwargs["adapter"] = (
            profile["adapter_version"]
            if requested_provider == profile["provider"]
            else provider_adapters[requested_provider]
        )
    assignment = make_assignment(envelope, role, **kwargs)
    ledger.create_assignment(assignment, created_by="council-scheduler")
    return assignment


def add_verified_receipt(ledger, envelope, assignment, **kwargs):
    receipt = make_receipt(envelope, assignment, **kwargs)
    ledger.record_execution_receipt(receipt, recorded_by="receipt-ingress")
    ledger.record_receipt_verification(
        receipt.receipt_id,
        verification_status="verified",
        verifier_version="receipt-verifier/1",
        evidence_sha256=digest("verified-" + assignment.role),
        verified_by="trusted-receipt-verifier",
    )
    return receipt


def test_round_creation_persists_exact_envelope_hash_and_creation_event(tmp_path):
    ledger, envelope = create_open_round(tmp_path)
    round_record = ledger.get_round(envelope.round_id)
    assert round_record["envelope"] == envelope.to_dict()
    assert round_record["envelope_sha256"] == envelope.sha256
    assert round_record["policy_version"] == "stage98/1"
    assert round_record["status"] == "awaiting_assignments"
    events = ledger.list_events(envelope.round_id)
    assert len(events) == 1
    assert events[0]["event_type"] == "round_created"
    assert events[0]["payload_sha256"] == digest(events[0]["payload_json"])


def test_round_id_cannot_be_reused_even_with_identical_content(tmp_path):
    ledger, envelope = create_open_round(tmp_path)
    with pytest.raises(CouncilReviewConflict):
        ledger.create_round(envelope, policy_version="stage98/1", created_by="bootstrap-service")


def test_round_requires_validated_envelope_and_safe_actor(tmp_path):
    ledger = CouncilReviewLedger(str(tmp_path / "council.sqlite3"))
    with pytest.raises(CouncilReviewLedgerError):
        ledger.create_round({}, policy_version="stage98/1", created_by="bootstrap")
    with pytest.raises(CouncilReviewLedgerError):
        ledger.create_round(make_envelope(), policy_version="stage98/1", created_by="bad actor")


def test_assignments_are_limited_to_three_distinct_mandatory_roles_and_read_scopes(tmp_path):
    ledger, envelope = create_open_round(tmp_path)
    architect = add_assignment(ledger, envelope, "architect")
    reviewer = add_assignment(ledger, envelope, "reviewer")
    test_engineer = add_assignment(ledger, envelope, "test_engineer")
    assert {row["role"] for row in ledger.list_assignments(envelope.round_id)} == {
        "architect", "reviewer", "test_engineer"
    }
    assert all(
        set(row["read_only_scopes"]) <= {
            "pull_requests:read", "contents:read", "checks:read", "actions:read",
            "code_scanning:read", "deployments:read", "commit_statuses:read",
        }
        for row in ledger.list_assignments(envelope.round_id)
    )
    assert architect.agent_id != reviewer.agent_id != test_engineer.agent_id
    assert len({
        architect.credential_id, reviewer.credential_id, test_engineer.credential_id
    }) == 3


@pytest.mark.parametrize(
    "changes",
    [
        {"role": "implementer", "agent_id": "implementer"},
        {"agent_id": "critic"},
        {"read_only_scopes": ("contents:write",)},
        {"read_only_scopes": ("pull_requests:read", "pull_requests:read")},
        {"registry_version": 0},
    ],
)
def test_assignment_rejects_wrong_role_identity_scope_or_registry(changes, tmp_path):
    ledger, envelope = create_open_round(tmp_path)
    with pytest.raises(CouncilReviewLedgerError):
        assignment = make_assignment(envelope, "architect", **changes)
        ledger.create_assignment(assignment, created_by="council-scheduler")




def test_assignment_requires_full_read_only_evidence_scope_set(tmp_path):
    ledger, envelope = create_open_round(tmp_path)
    with pytest.raises(CouncilReviewLedgerError):
        add_assignment(
            ledger,
            envelope,
            "architect",
            scopes=("pull_requests:read", "contents:read"),
        )


def test_one_identity_cannot_be_assigned_to_two_mandatory_roles(tmp_path):
    ledger, envelope = create_open_round(tmp_path)
    first = make_assignment(envelope, "architect")
    ledger.create_assignment(first, created_by="council-scheduler")
    second = make_assignment(
        envelope,
        "reviewer",
        agent_id="architect",
        role="architect",
    )
    # The in-memory contract correctly refuses role/identity aliasing; SQL also
    # protects uniqueness in case a future caller bypasses the dataclass.
    with pytest.raises(CouncilReviewLedgerError):
        ledger.create_assignment(second, created_by="council-scheduler")




def test_credential_id_cannot_be_reused_across_review_roles(tmp_path):
    ledger, envelope = create_open_round(tmp_path)
    first = add_assignment(ledger, envelope, "architect")
    second = make_assignment(
        envelope, "reviewer", credential_id=first.credential_id
    )
    with pytest.raises(CouncilReviewConflict):
        ledger.create_assignment(second, created_by="council-scheduler")




def test_same_credential_may_be_reused_in_a_later_review_round(tmp_path):
    ledger, envelope = create_open_round(tmp_path)
    assignment = add_assignment(ledger, envelope, "architect")
    second_envelope = make_envelope(
        round_id=new_id(),
        pull_request_number=209,
        pull_request_url="https://github.com/ldc902/ai-business-ecosystem/pull/209",
    )
    ledger.create_round(second_envelope, policy_version="stage98/1", created_by="bootstrap-service")
    next_assignment = make_assignment(
        second_envelope,
        "architect",
        credential_id=assignment.credential_id,
    )
    ledger.create_assignment(next_assignment, created_by="council-scheduler")
    assert next_assignment.credential_id == assignment.credential_id


def test_assignment_cannot_outlive_round_expiry(tmp_path):
    ledger, envelope = create_open_round(tmp_path)
    assignment = make_assignment(
        envelope,
        "architect",
        expires_at="2099-01-02T00:00:00Z",
    )
    with pytest.raises(CouncilReviewLedgerError):
        ledger.create_assignment(assignment, created_by="scheduler")


def test_receipt_is_bound_to_exact_assignment_envelope_model_and_input(tmp_path):
    ledger, envelope = create_open_round(tmp_path)
    assignment = add_assignment(ledger, envelope, "architect")
    wrong_input = make_receipt(
        envelope,
        assignment,
        task_input_sha256=digest("wrong-input"),
    )
    with pytest.raises(CouncilReviewForbidden):
        ledger.record_execution_receipt(wrong_input, recorded_by="receipt-ingress")
    wrong_model = make_receipt(
        envelope,
        assignment,
        model_id="different-model",
    )
    with pytest.raises(CouncilReviewForbidden):
        ledger.record_execution_receipt(wrong_model, recorded_by="receipt-ingress")
    receipt = make_receipt(envelope, assignment)
    stored = ledger.record_execution_receipt(receipt, recorded_by="receipt-ingress")
    assert stored["receipt_sha256"] == receipt.receipt_sha256
    assert stored["verification_status"] is None


def test_receipt_id_and_assignment_can_only_be_used_once(tmp_path):
    ledger, envelope = create_open_round(tmp_path)
    assignment = add_assignment(ledger, envelope, "architect")
    receipt = make_receipt(envelope, assignment)
    ledger.record_execution_receipt(receipt, recorded_by="receipt-ingress")
    with pytest.raises(CouncilReviewConflict):
        ledger.record_execution_receipt(receipt, recorded_by="receipt-ingress")


def test_local_receipts_must_bind_runtime_digest(tmp_path):
    ledger, envelope = create_open_round(tmp_path)
    assignment = add_assignment(
        ledger, envelope, "architect", provider="ollama_local", model="qwen3:8b"
    )
    with pytest.raises(CouncilReviewLedgerError):
        make_receipt(envelope, assignment)
    receipt = make_receipt(
        envelope,
        assignment,
        runtime_sha256=digest("local-runtime"),
    )
    assert receipt.runtime_sha256 == digest("local-runtime")


def test_unverified_or_rejected_receipt_cannot_be_used_for_a_vote(tmp_path):
    ledger, envelope = create_open_round(tmp_path)
    assignment = add_assignment(ledger, envelope, "architect")
    receipt = make_receipt(envelope, assignment)
    ledger.record_execution_receipt(receipt, recorded_by="receipt-ingress")
    with pytest.raises(CouncilReviewForbidden):
        ledger.record_vote(
            envelope.round_id,
            identity=make_context(assignment),
            outcome="approve",
            findings=(),
            artifact_sha256s=(),
            execution_receipt_id=receipt.receipt_id,
            submitted_by="agent-api",
        )


def test_vote_requires_exact_authenticated_identity_run_registry_and_model_snapshot(tmp_path):
    ledger, envelope = create_open_round(tmp_path)
    assignment = add_assignment(ledger, envelope, "architect")
    receipt = add_verified_receipt(ledger, envelope, assignment)
    wrong_identity = make_context(assignment, run_id=new_id())
    with pytest.raises(CouncilReviewForbidden):
        ledger.record_vote(
            envelope.round_id,
            identity=wrong_identity,
            outcome="approve",
            findings=(),
            artifact_sha256s=(),
            execution_receipt_id=receipt.receipt_id,
            submitted_by="agent-api",
        )


def test_vote_rejects_a_reviewer_profile_changed_after_assignment(tmp_path):
    ledger, envelope = create_open_round(tmp_path)
    assignment = add_assignment(ledger, envelope, "architect")
    receipt = add_verified_receipt(ledger, envelope, assignment)
    registry = AgentRegistry(ledger.database_path)
    registry.transition_agent(
        "architect",
        new_status="paused",
        actor="test-owner",
        reason="Pause the reviewer before the vote transaction.",
    )

    with pytest.raises(
        CouncilReviewForbidden,
        match="Current enabled reviewer registry state does not match",
    ):
        ledger.record_vote(
            envelope.round_id,
            identity=make_context(assignment),
            outcome="approve",
            findings=(),
            artifact_sha256s=(),
            execution_receipt_id=receipt.receipt_id,
            submitted_by="authenticated-agent-api",
        )

    assert ledger.list_votes(envelope.round_id) == []


def test_three_verified_votes_reach_only_ready_for_evaluation_not_approval(tmp_path):
    ledger, envelope = create_open_round(tmp_path)
    for role in ("architect", "reviewer", "test_engineer"):
        assignment = add_assignment(ledger, envelope, role)
        receipt = add_verified_receipt(ledger, envelope, assignment)
        vote = ledger.record_vote(
            envelope.round_id,
            identity=make_context(assignment),
            outcome="approve",
            findings=(),
            artifact_sha256s=(digest("artifact-" + role),),
            execution_receipt_id=receipt.receipt_id,
            submitted_by="authenticated-agent-api",
        )
        assert vote["outcome"] == "approve"
    assert ledger.get_round_status(envelope.round_id) == "ready_for_evaluation"
    assert ledger.get_round_status(envelope.round_id) != "approved_for_merge_consideration"
    assert len(ledger.list_votes(envelope.round_id)) == 3
    snapshot = ledger.get_snapshot(envelope.round_id)
    assert len(snapshot["events"]) == 13


def test_deterministic_council_decision_blocks_without_role_admissions_and_signed_receipts(tmp_path):
    ledger, envelope, evidence = create_open_round_with_evidence(tmp_path)
    for role in ("architect", "reviewer", "test_engineer"):
        assignment = add_assignment(ledger, envelope, role)
        receipt = add_verified_receipt(ledger, envelope, assignment)
        ledger.record_vote(
            envelope.round_id,
            identity=make_context(assignment),
            outcome="approve",
            findings=(),
            artifact_sha256s=(digest("decision-artifact-" + role),),
            execution_receipt_id=receipt.receipt_id,
            submitted_by="authenticated-agent-api",
        )

    assert ledger.get_round_status(envelope.round_id) == "ready_for_evaluation"
    decision = ledger.record_decision(
        envelope.round_id,
        envelope=envelope,
        evidence=evidence,
        decided_by="council-decision-service",
    )
    assert decision["decision"] == "blocked"
    assert decision["reasons"] == [
        "three_role_oidc_admissions_missing",
        "three_signed_execution_receipts_missing",
    ]
    assert len(decision["decision_sha256"]) == 64
    assert ledger.get_round_status(envelope.round_id) == "blocked"
    assert ledger.get_decision(envelope.round_id) == decision
    assert ledger.get_snapshot(envelope.round_id)["decision"] == decision
    assert ledger.list_events(envelope.round_id)[-1]["event_type"] == "round_decision_recorded"

    # The immutable decision is idempotent for the same evidence, regardless of retry time.
    replay = ledger.record_decision(
        envelope.round_id,
        envelope=envelope,
        evidence=evidence,
        decided_by="council-decision-service",
        decided_at=timestamp(),
    )
    assert replay == decision

    connection = sqlite3.connect(ledger.database_path)
    try:
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "UPDATE council_review_decisions SET decided_at=decided_at WHERE round_id=?",
                (envelope.round_id,),
            )
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "DELETE FROM council_review_decisions WHERE round_id=?",
                (envelope.round_id,),
            )
    finally:
        connection.close()


def _signed_test_receipt(ledger, signature_store, envelope, assignment):
    receipt_id = f"receipt-{assignment.role}-{uuid.uuid4().hex}"
    issued_at = timestamp()
    output_sha256 = digest("signed-test-output-" + assignment.role)
    payload = {
        "schema_version": 1,
        "receipt_id": receipt_id,
        "round_id": envelope.round_id,
        "assignment_id": assignment.assignment_id,
        "envelope_sha256": envelope.sha256,
        "task_input_sha256": assignment.task_input_sha256,
        "task_contract_sha256": assignment.task_contract_sha256,
        "model_input_sha256": digest("model-input-" + assignment.role),
        "provider_id": assignment.provider_id,
        "model_id": assignment.model_id,
        "adapter_version": assignment.adapter_version,
        "agent_id": assignment.agent_id,
        "credential_id": assignment.credential_id,
        "role": assignment.role,
        "run_id": assignment.run_id,
        "correlation_id": assignment.correlation_id,
        "registry_version": assignment.registry_version,
        "source_sha": envelope.head_sha,
        "reservation_id": str(uuid.uuid4()),
        "provider_response_id": "resp_" + uuid.uuid4().hex,
        "output_sha256": output_sha256,
        "runtime_sha256": None,
        "input_tokens": 20,
        "output_tokens": 10,
        "cached_input_tokens": 2,
        "cache_write_30m_tokens": 0,
        "cache_write_12h_tokens": 0,
        "actual_cost_vnd_minor": 42,
        "currency": "VND",
        "budget_status": "settled",
        "issued_at": issued_at,
    }
    payload_json = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    private_key = Ed25519PrivateKey.generate()
    signature = base64.urlsafe_b64encode(
        private_key.sign(payload_json.encode("utf-8"))
    ).decode("ascii").rstrip("=")
    signed = SignedCouncilExecutionReceipt(
        key_id="stage98-decision-test-key",
        payload_json=payload_json,
        signature=signature,
    )
    signature_store.record(signed)
    receipt = CouncilExecutionReceipt(
        receipt_id=receipt_id,
        assignment_id=assignment.assignment_id,
        round_id=envelope.round_id,
        envelope_sha256=envelope.sha256,
        task_input_sha256=assignment.task_input_sha256,
        provider_id=assignment.provider_id,
        model_id=assignment.model_id,
        adapter_version=assignment.adapter_version,
        receipt_sha256=signed.evidence_sha256,
        output_sha256=output_sha256,
        runtime_sha256=None,
        issued_at=issued_at,
    )
    ledger.record_execution_receipt(receipt, recorded_by="receipt-ingress")
    ledger.record_receipt_verification(
        receipt_id,
        verification_status="verified",
        verifier_version="receipt-verifier/1",
        evidence_sha256=signed.evidence_sha256,
        verified_by="trusted-receipt-verifier",
    )
    return receipt


def test_final_approval_requires_all_three_authenticated_roles_and_signed_receipts(tmp_path):
    ledger, envelope, evidence = create_open_round_with_evidence(tmp_path)
    signatures = CouncilExecutionReceiptSignatureStore(ledger.database_path)

    for role in ("architect", "reviewer", "test_engineer"):
        assignment = add_oidc_assignment(ledger, envelope, role, workflow_run_id=7300)
        identity, binding = make_oidc_identity_and_run_binding(
            envelope,
            assignment,
            jti_value="final-decision-" + role,
            workflow_run_id=7300,
        )
        ledger.consume_reviewer_oidc_identity(
            identity,
            binding,
            envelope,
            evidence,
            assignment_id=assignment.assignment_id,
            consumed_by="council-oidc-authenticator",
        )
        receipt = _signed_test_receipt(ledger, signatures, envelope, assignment)
        ledger.record_vote(
            envelope.round_id,
            identity=make_context(assignment),
            outcome="approve",
            findings=(),
            artifact_sha256s=(digest("signed-artifact-" + role),),
            execution_receipt_id=receipt.receipt_id,
            submitted_by="authenticated-agent-api",
        )

    assert ledger.get_round_status(envelope.round_id) == "ready_for_evaluation"
    decision = ledger.record_decision(
        envelope.round_id,
        envelope=envelope,
        evidence=evidence,
        decided_by="council-decision-service",
    )
    assert decision["decision"] == "approved_for_merge_consideration"
    assert decision["reasons"] == []
    assert ledger.get_round_status(envelope.round_id) == "approved_for_merge_consideration"


def test_decision_cannot_be_finalized_while_votes_are_pending(tmp_path):
    ledger, envelope, evidence = create_open_round_with_evidence(tmp_path)
    with pytest.raises(CouncilReviewConflict):
        ledger.record_decision(
            envelope.round_id,
            envelope=envelope,
            evidence=evidence,
            decided_by="council-decision-service",
        )
    assert ledger.get_decision(envelope.round_id, missing_ok=True) is None


def test_invalidated_round_records_a_stale_immutable_decision(tmp_path):
    ledger, envelope, evidence = create_open_round_with_evidence(tmp_path)
    ledger.invalidate_round(
        envelope.round_id,
        reason_code="source_changed",
        evidence_sha256=digest("source-changed-after-review"),
        invalidated_by="github-evidence-verifier",
    )
    decision = ledger.record_decision(
        envelope.round_id,
        envelope=envelope,
        evidence=evidence,
        decided_by="council-decision-service",
    )
    assert decision["decision"] == "stale"
    assert decision["reasons"] == ["round_invalidated"]
    assert ledger.get_round_status(envelope.round_id) == "stale"


def test_final_decision_marks_stale_source_check_and_policy_evidence_as_stale(tmp_path):
    now = datetime.now(timezone.utc)
    old = (now - timedelta(minutes=10)).isoformat(timespec="microseconds").replace("+00:00", "Z")
    envelope, source, checks, policy = build_inputs(now=old)
    evidence = combine_verified_council_evidence(
        envelope,
        source=source,
        checks=checks,
        policy=policy,
        verified_at=old,
    )
    database_path = str(tmp_path / "stale-evidence.sqlite3")
    ledger = CouncilReviewLedger(database_path)
    configure_review_registry(database_path)
    ledger.create_round(envelope, policy_version="stage98/1", created_by="bootstrap-service")

    for role in ("architect", "reviewer", "test_engineer"):
        assignment = add_assignment(ledger, envelope, role)
        receipt = add_verified_receipt(ledger, envelope, assignment)
        ledger.record_vote(
            envelope.round_id,
            identity=make_context(assignment),
            outcome="approve",
            findings=(),
            artifact_sha256s=(),
            execution_receipt_id=receipt.receipt_id,
            submitted_by="authenticated-agent-api",
        )

    decision = ledger.record_decision(
        envelope.round_id,
        envelope=envelope,
        evidence=evidence,
        decided_by="council-decision-service",
        decided_at=timestamp(),
    )
    assert decision["decision"] == "stale"
    assert decision["reasons"] == [
        "fresh_evidence_required:checks,combined,policy,source"
    ]
    assert ledger.get_round_status(envelope.round_id) == "stale"


def test_final_decision_rejects_a_future_timestamp(tmp_path):
    ledger, envelope, evidence = create_open_round_with_evidence(tmp_path)
    future = (
        datetime.now(timezone.utc) + timedelta(seconds=30)
    ).isoformat(timespec="microseconds").replace("+00:00", "Z")
    with pytest.raises(CouncilReviewConflict):
        ledger.record_decision(
            envelope.round_id,
            envelope=envelope,
            evidence=evidence,
            decided_by="council-decision-service",
            decided_at=future,
        )
    assert ledger.get_decision(envelope.round_id, missing_ok=True) is None


def test_two_different_model_lineages_are_required_before_evaluation(tmp_path):
    ledger, envelope = create_open_round(tmp_path)
    registry = AgentRegistry(ledger.database_path)
    for role in ("architect", "reviewer", "test_engineer"):
        registry.transition_agent(
            role,
            new_status="paused",
            actor="test-owner",
            reason="Pause the reviewer before changing the test lineage.",
        )
        registry.configure_agent(
            role,
            display_name=f"{role.replace('_', ' ').title()} Local Reviewer",
            role=role,
            provider="ollama_local",
            model="qwen3:8b",
            adapter_version="ollama-local-runtime-v1",
            modalities=["text"],
            capabilities=["code_review"],
            declared_scopes=["read_only_review"],
            actor="test-owner",
            reason="Configure the same local model lineage for the quorum negative test.",
        )
        registry.transition_agent(
            role,
            new_status="enabled",
            actor="test-owner",
            reason="Re-enable the local reviewer after its test profile update.",
        )
    for role in ("architect", "reviewer", "test_engineer"):
        assignment = add_assignment(ledger, envelope, role)
        receipt = make_receipt(
            envelope,
            assignment,
            runtime_sha256=digest("runtime"),
        )
        ledger.record_execution_receipt(receipt, recorded_by="receipt-ingress")
        ledger.record_receipt_verification(
            receipt.receipt_id,
            verification_status="verified",
            verifier_version="receipt-verifier/1",
            evidence_sha256=digest("verify-" + role),
            verified_by="trusted-receipt-verifier",
        )
        ledger.record_vote(
            envelope.round_id,
            identity=make_context(assignment),
            outcome="approve",
            findings=(),
            artifact_sha256s=(),
            execution_receipt_id=receipt.receipt_id,
            submitted_by="agent-api",
        )
    assert ledger.get_round_status(envelope.round_id) == "blocked"


def test_high_or_critical_finding_prevents_ready_status_even_with_approve_votes(tmp_path):
    ledger, envelope = create_open_round(tmp_path)
    for role in ("architect", "reviewer", "test_engineer"):
        assignment = add_assignment(ledger, envelope, role)
        receipt = add_verified_receipt(ledger, envelope, assignment)
        findings = ()
        if role == "reviewer":
            findings = (
                CouncilFinding(
                    finding_id="SEC-1",
                    severity="high",
                    title="Untrusted identity accepted",
                    description="A forged identity can cross the reviewer authorization boundary.",
                    path="src/ai_company/api.py",
                    line_start=100,
                    line_end=105,
                ),
            )
        ledger.record_vote(
            envelope.round_id,
            identity=make_context(assignment),
            outcome="approve",
            findings=findings,
            artifact_sha256s=(),
            execution_receipt_id=receipt.receipt_id,
            submitted_by="agent-api",
        )
    assert ledger.get_round_status(envelope.round_id) == "blocked"


def test_blocked_and_changes_requested_votes_are_not_overridden_by_other_approvals(tmp_path):
    for outcome, expected in (("blocked", "blocked"), ("changes_requested", "changes_requested")):
        case_path = tmp_path / outcome
        case_path.mkdir()
        ledger, envelope = create_open_round(case_path)
        for role in ("architect", "reviewer", "test_engineer"):
            assignment = add_assignment(ledger, envelope, role)
            receipt = add_verified_receipt(ledger, envelope, assignment)
            ledger.record_vote(
                envelope.round_id,
                identity=make_context(assignment),
                outcome=outcome if role == "reviewer" else "approve",
                findings=(),
                artifact_sha256s=(),
                execution_receipt_id=receipt.receipt_id,
                submitted_by="agent-api",
            )
        assert ledger.get_round_status(envelope.round_id) == expected


def test_rejected_receipt_blocks_round_and_cannot_be_reverified(tmp_path):
    ledger, envelope = create_open_round(tmp_path)
    assignment = add_assignment(ledger, envelope, "architect")
    receipt = make_receipt(envelope, assignment)
    ledger.record_execution_receipt(receipt, recorded_by="receipt-ingress")
    ledger.record_receipt_verification(
        receipt.receipt_id,
        verification_status="rejected",
        verifier_version="receipt-verifier/1",
        evidence_sha256=digest("rejected"),
        verified_by="trusted-receipt-verifier",
    )
    assert ledger.get_round_status(envelope.round_id) == "blocked"
    with pytest.raises(CouncilReviewConflict):
        ledger.record_receipt_verification(
            receipt.receipt_id,
            verification_status="verified",
            verifier_version="receipt-verifier/1",
            evidence_sha256=digest("later"),
            verified_by="trusted-receipt-verifier",
        )


def test_duplicate_vote_is_rejected_and_receipt_cannot_be_replayed(tmp_path):
    ledger, envelope = create_open_round(tmp_path)
    assignment = add_assignment(ledger, envelope, "architect")
    receipt = add_verified_receipt(ledger, envelope, assignment)
    arguments = {
        "identity": make_context(assignment),
        "outcome": "approve",
        "findings": (),
        "artifact_sha256s": (),
        "execution_receipt_id": receipt.receipt_id,
        "submitted_by": "agent-api",
    }
    ledger.record_vote(envelope.round_id, **arguments)
    with pytest.raises(CouncilReviewConflict):
        ledger.record_vote(envelope.round_id, **arguments)


def test_finding_and_artifact_payloads_are_bounded_and_path_safe(tmp_path):
    ledger, envelope = create_open_round(tmp_path)
    assignment = add_assignment(ledger, envelope, "architect")
    receipt = add_verified_receipt(ledger, envelope, assignment)
    with pytest.raises(CouncilReviewLedgerError):
        CouncilFinding(
            finding_id="BAD",
            severity="high",
            title="Unsafe",
            description="Description",
            path="../secret",
        )
    with pytest.raises(CouncilReviewLedgerError):
        CouncilFinding(
            finding_id="BAD2",
            severity="high",
            title="Unsafe",
            description="Description",
            line_start=3,
            line_end=2,
        )
    with pytest.raises(CouncilReviewLedgerError):
        ledger.record_vote(
            envelope.round_id,
            identity=make_context(assignment),
            outcome="approve",
            findings=(),
            artifact_sha256s=("not-a-digest",),
            execution_receipt_id=receipt.receipt_id,
            submitted_by="agent-api",
        )


def test_invalidation_is_append_only_and_makes_every_prior_vote_stale(tmp_path):
    ledger, envelope = create_open_round(tmp_path)
    ledger.invalidate_round(
        envelope.round_id,
        reason_code="source_changed",
        evidence_sha256=digest("new-source"),
        invalidated_by="github-evidence-verifier",
    )
    assert ledger.get_round_status(envelope.round_id) == "stale"
    with pytest.raises(CouncilReviewConflict):
        add_assignment(ledger, envelope, "architect")


def test_expired_round_rejects_new_assignment_and_reports_expired(tmp_path):
    ledger = CouncilReviewLedger(str(tmp_path / "expired.sqlite3"))
    envelope = make_envelope(
        created_at="2020-01-01T00:00:00Z",
        expires_at="2021-01-01T00:00:00Z",
        verified_at="2020-01-01T00:00:01Z",
    )
    ledger.create_round(envelope, policy_version="stage98/1", created_by="bootstrap-service")
    assert ledger.get_round_status(envelope.round_id) == "expired"
    assignment = make_assignment(
        envelope,
        "architect",
        assigned_at="2020-01-02T00:00:00Z",
        expires_at="2020-12-31T00:00:00Z",
    )
    with pytest.raises(CouncilReviewConflict):
        ledger.create_assignment(assignment, created_by="scheduler")


def test_sqlite_immutable_triggers_block_updates_and_deletes(tmp_path):
    ledger, envelope = create_open_round(tmp_path)
    assignment = add_assignment(ledger, envelope, "architect")
    receipt = add_verified_receipt(ledger, envelope, assignment)
    ledger.record_vote(
        envelope.round_id,
        identity=make_context(assignment),
        outcome="approve",
        findings=(),
        artifact_sha256s=(),
        execution_receipt_id=receipt.receipt_id,
        submitted_by="agent-api",
    )
    connection = sqlite3.connect(ledger.database_path)
    try:
        for table in (
            "council_review_rounds",
            "council_review_assignments",
            "council_review_receipts",
            "council_review_receipt_verifications",
            "council_review_votes",
            "council_review_events",
        ):
            with pytest.raises(sqlite3.IntegrityError):
                connection.execute(f"UPDATE {table} SET rowid=rowid")
            with pytest.raises(sqlite3.IntegrityError):
                connection.execute(f"DELETE FROM {table}")
    finally:
        connection.close()


def test_round_and_event_commit_atomically_when_event_insert_fails(tmp_path):
    ledger = CouncilReviewLedger(str(tmp_path / "atomic.sqlite3"))
    connection = sqlite3.connect(ledger.database_path)
    try:
        connection.execute(
            """
            CREATE TRIGGER reject_council_event
            BEFORE INSERT ON council_review_events
            BEGIN SELECT RAISE(ABORT, 'injected failure'); END
            """
        )
        connection.commit()
    finally:
        connection.close()
    envelope = make_envelope()
    with pytest.raises(sqlite3.IntegrityError):
        ledger.create_round(envelope, policy_version="stage98/1", created_by="bootstrap")
    connection = sqlite3.connect(ledger.database_path)
    try:
        assert connection.execute(
            "SELECT COUNT(*) FROM council_review_rounds WHERE round_id=?",
            (envelope.round_id,),
        ).fetchone()[0] == 0
    finally:
        connection.close()


def test_assignment_and_event_commit_atomically_when_event_insert_fails(tmp_path):
    ledger, envelope = create_open_round(tmp_path)
    connection = sqlite3.connect(ledger.database_path)
    try:
        connection.execute(
            """
            CREATE TRIGGER reject_assignment_event
            BEFORE INSERT ON council_review_events
            WHEN NEW.event_type='assignment_created'
            BEGIN SELECT RAISE(ABORT, 'injected failure'); END
            """
        )
        connection.commit()
    finally:
        connection.close()
    assignment = make_assignment(envelope, "architect")
    with pytest.raises(sqlite3.IntegrityError):
        ledger.create_assignment(assignment, created_by="scheduler")
    with pytest.raises(CouncilReviewNotFound):
        ledger.get_assignment(assignment.assignment_id)


def test_status_does_not_claim_council_approval(tmp_path):
    ledger, envelope = create_open_round(tmp_path)
    for role in ("architect", "reviewer", "test_engineer"):
        assignment = add_assignment(ledger, envelope, role)
        receipt = add_verified_receipt(ledger, envelope, assignment)
        ledger.record_vote(
            envelope.round_id,
            identity=make_context(assignment),
            outcome="approve",
            findings=(),
            artifact_sha256s=(),
            execution_receipt_id=receipt.receipt_id,
            submitted_by="agent-api",
        )
    status = ledger.get_round_status(envelope.round_id)
    assert status == "ready_for_evaluation"
    assert status not in {"approved_for_merge_consideration", "merged", "deployed"}


def test_verified_oidc_identity_consumes_global_jti_and_binds_current_run_and_pr(tmp_path):
    ledger, envelope, evidence = create_open_round_with_evidence(tmp_path)
    jti_value = "signed-token-jti-alpha"
    assignment = add_oidc_assignment(ledger, envelope, "architect")
    identity, binding = make_oidc_identity_and_run_binding(
        envelope, assignment, jti_value=jti_value
    )
    record = ledger.consume_reviewer_oidc_identity(
        identity,
        binding,
        envelope,
        evidence,
        assignment_id=assignment.assignment_id,
        consumed_by="council-oidc-authenticator",
    )
    assert record["token_jti_sha256"] == digest(jti_value)
    assert record["assignment_id"] == assignment.assignment_id
    assert record["workflow_run_id"] == 7001
    assert record["workflow_run_attempt"] == 1
    assert record["head_sha"] == envelope.head_sha
    assert record["source_evidence_sha256"] == evidence.source_evidence_sha256
    assert record["check_inventory_sha256"] == evidence.check_inventory_sha256
    assert record["policy_evidence_sha256"] == evidence.policy_evidence_sha256
    assert record["admission_evidence_sha256"] == evidence.sha256
    assert record["deployment_inventory_complete"] == 1
    assert jti_value not in str(record)
    event = ledger.list_events(envelope.round_id)[-1]
    assert event["event_type"] == "reviewer_oidc_identity_consumed"
    payload = json.loads(event["payload_json"])
    assert payload["token_jti_sha256"] == digest(jti_value)
    assert payload["admission_evidence_sha256"] == evidence.sha256
    assert jti_value not in event["payload_json"]


def test_oidc_jti_cannot_be_reused_for_another_round(tmp_path):
    ledger, envelope, evidence = create_open_round_with_evidence(tmp_path)
    jti_value = "globally-single-use-token-jti"
    first_assignment = add_oidc_assignment(ledger, envelope, "architect")
    identity, binding = make_oidc_identity_and_run_binding(
        envelope, first_assignment, jti_value=jti_value
    )
    ledger.consume_reviewer_oidc_identity(
        identity,
        binding,
        envelope,
        evidence,
        assignment_id=first_assignment.assignment_id,
        consumed_by="council-oidc-authenticator",
    )
    with pytest.raises(CouncilReviewConflict):
        ledger.consume_reviewer_oidc_identity(
            identity,
            binding,
            envelope,
            evidence,
            assignment_id=first_assignment.assignment_id,
            consumed_by="council-oidc-authenticator",
        )

    next_envelope, next_source, next_checks, next_policy = build_inputs()
    next_evidence = combine_verified_council_evidence(
        next_envelope,
        source=next_source,
        checks=next_checks,
        policy=next_policy,
    )
    ledger.create_round(next_envelope, policy_version="stage98/1", created_by="bootstrap-service")
    next_assignment = add_oidc_assignment(
        ledger, next_envelope, "architect", workflow_run_id=7002
    )
    replay_identity, replay_binding = make_oidc_identity_and_run_binding(
        next_envelope,
        next_assignment,
        jti_value=jti_value,
        workflow_run_id=7002,
    )
    with pytest.raises(CouncilReviewConflict):
        ledger.consume_reviewer_oidc_identity(
            replay_identity,
            replay_binding,
            next_envelope,
            next_evidence,
            assignment_id=next_assignment.assignment_id,
            consumed_by="council-oidc-authenticator",
        )


def test_oidc_run_and_correlation_ids_must_match_verifier_derivation(tmp_path):
    ledger, envelope, evidence = create_open_round_with_evidence(tmp_path)
    assignment = add_oidc_assignment(ledger, envelope, "architect")
    identity, binding = make_oidc_identity_and_run_binding(
        envelope, assignment, jti_value="deterministic-identity-derivation"
    )
    with pytest.raises(CouncilReviewForbidden):
        ledger.consume_reviewer_oidc_identity(
            replace_identity_run_id(identity, new_id()),
            binding,
            envelope,
            evidence,
            assignment_id=assignment.assignment_id,
            consumed_by="council-oidc-authenticator",
        )


def replace_identity_run_id(identity, value):
    return replace(identity, run_id=value)


def test_oidc_jti_consumption_requires_matching_assignment_and_verified_run_binding(tmp_path):
    ledger, envelope, evidence = create_open_round_with_evidence(tmp_path)
    assignment = add_oidc_assignment(ledger, envelope, "reviewer")
    identity, binding = make_oidc_identity_and_run_binding(
        envelope, assignment, jti_value="bound-to-assignment"
    )
    with pytest.raises(CouncilReviewForbidden):
        ledger.consume_reviewer_oidc_identity(
            identity,
            replace(binding, head_sha="f" * 40),
            envelope,
            evidence,
            assignment_id=assignment.assignment_id,
            consumed_by="council-oidc-authenticator",
        )
    with pytest.raises(CouncilReviewForbidden):
        ledger.consume_reviewer_oidc_identity(
            replace(identity, run_id=new_id()),
            binding,
            envelope,
            evidence,
            assignment_id=assignment.assignment_id,
            consumed_by="council-oidc-authenticator",
        )


def test_oidc_jti_cannot_be_consumed_before_assignment_or_after_expiry(tmp_path):
    ledger, envelope, evidence = create_open_round_with_evidence(tmp_path)
    assignment = add_oidc_assignment(ledger, envelope, "test_engineer")
    identity, binding = make_oidc_identity_and_run_binding(
        envelope,
        assignment,
        jti_value="out-of-time-window",
        verified_at="2020-01-01T00:00:00Z",
    )
    with pytest.raises(CouncilReviewConflict):
        ledger.consume_reviewer_oidc_identity(
            identity,
            binding,
            envelope,
            evidence,
            assignment_id=assignment.assignment_id,
            consumed_by="council-oidc-authenticator",
            consumed_at="2020-01-01T00:00:01Z",
        )


def test_distinct_reviewer_roles_can_share_a_workflow_run_attempt(tmp_path):
    ledger, envelope, evidence = create_open_round_with_evidence(tmp_path)
    first_assignment = add_oidc_assignment(
        ledger, envelope, "architect", workflow_run_id=7100
    )
    first_identity, first_binding = make_oidc_identity_and_run_binding(
        envelope, first_assignment, jti_value="single-run-token-one", workflow_run_id=7100
    )
    ledger.consume_reviewer_oidc_identity(
        first_identity,
        first_binding,
        envelope,
        evidence,
        assignment_id=first_assignment.assignment_id,
        consumed_by="council-oidc-authenticator",
    )

    next_envelope, next_source, next_checks, next_policy = build_inputs()
    next_evidence = combine_verified_council_evidence(
        next_envelope,
        source=next_source,
        checks=next_checks,
        policy=next_policy,
    )
    ledger.create_round(next_envelope, policy_version="stage98/1", created_by="bootstrap-service")
    second_assignment = add_oidc_assignment(
        ledger, next_envelope, "reviewer", workflow_run_id=7100
    )
    second_identity, second_binding = make_oidc_identity_and_run_binding(
        next_envelope,
        second_assignment,
        jti_value="single-run-token-two",
        workflow_run_id=7100,
    )
    second_record = ledger.consume_reviewer_oidc_identity(
        second_identity,
        second_binding,
        next_envelope,
        next_evidence,
        assignment_id=second_assignment.assignment_id,
        consumed_by="council-oidc-authenticator",
    )
    assert second_record["role"] == "reviewer"
    assert second_record["workflow_run_id"] == 7100
    assert second_record["workflow_run_attempt"] == 1


def test_oidc_consumption_rejects_evidence_not_bound_to_the_round(tmp_path):
    ledger, envelope, evidence = create_open_round_with_evidence(tmp_path)
    assignment = add_oidc_assignment(ledger, envelope, "architect")
    identity, binding = make_oidc_identity_and_run_binding(envelope, assignment)
    tampered = replace(evidence, check_inventory_sha256="f" * 64)
    with pytest.raises(CouncilReviewForbidden):
        ledger.consume_reviewer_oidc_identity(
            identity,
            binding,
            envelope,
            tampered,
            assignment_id=assignment.assignment_id,
            consumed_by="council-oidc-authenticator",
        )
    assert all(
        event["event_type"] != "reviewer_oidc_identity_consumed"
        for event in ledger.list_events(envelope.round_id)
    )


def test_oidc_consumption_rejects_untyped_or_missing_verified_evidence(tmp_path):
    ledger, envelope, _evidence = create_open_round_with_evidence(tmp_path)
    assignment = add_oidc_assignment(ledger, envelope, "reviewer")
    identity, binding = make_oidc_identity_and_run_binding(envelope, assignment)
    with pytest.raises(CouncilReviewForbidden):
        ledger.consume_reviewer_oidc_identity(
            identity,
            binding,
            envelope,
            object(),
            assignment_id=assignment.assignment_id,
            consumed_by="council-oidc-authenticator",
        )


def test_oidc_consumption_rejects_registry_profile_changed_after_assignment(tmp_path):
    ledger, envelope, evidence = create_open_round_with_evidence(tmp_path)
    assignment = add_oidc_assignment(ledger, envelope, "architect")
    identity, binding = make_oidc_identity_and_run_binding(
        envelope,
        assignment,
        jti_value="registry-profile-race",
    )

    registry = AgentRegistry(ledger.database_path)
    registry.transition_agent(
        "architect",
        new_status="paused",
        actor="test-owner",
        reason="Pause before the admission transaction",
    )
    registry.configure_agent(
        "architect",
        display_name="Reconfigured Architect",
        role="architect",
        provider="openai",
        model="gpt-4.1-mini",
        adapter_version="openai-adapter-v2",
        modalities=["text"],
        capabilities=["code_review"],
        declared_scopes=["read_only_review"],
        actor="test-owner",
        reason="Change the immutable reviewer model snapshot",
    )
    registry.transition_agent(
        "architect",
        new_status="enabled",
        actor="test-owner",
        reason="Re-enable after model snapshot change",
    )

    with pytest.raises(CouncilReviewForbidden, match="registry state"):
        ledger.consume_reviewer_oidc_identity(
            identity,
            binding,
            envelope,
            evidence,
            assignment_id=assignment.assignment_id,
            consumed_by="council-oidc-authenticator",
        )

    assert all(
        event["event_type"] != "reviewer_oidc_identity_consumed"
        for event in ledger.list_events(envelope.round_id)
    )


def test_oidc_jti_consumption_records_are_immutable(tmp_path):
    ledger, envelope, evidence = create_open_round_with_evidence(tmp_path)
    jti_value = "immutable-oidc-jti"
    assignment = add_oidc_assignment(ledger, envelope, "architect")
    identity, binding = make_oidc_identity_and_run_binding(
        envelope, assignment, jti_value=jti_value
    )
    record = ledger.consume_reviewer_oidc_identity(
        identity,
        binding,
        envelope,
        evidence,
        assignment_id=assignment.assignment_id,
        consumed_by="council-oidc-authenticator",
    )
    with sqlite3.connect(ledger.database_path) as connection:
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "UPDATE council_review_oidc_jti_uses SET consumed_by='forged' WHERE token_jti_sha256=?",
                (record["token_jti_sha256"],),
            )
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "DELETE FROM council_review_oidc_jti_uses WHERE token_jti_sha256=?",
                (record["token_jti_sha256"],),
            )
