from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from ai_company.agent_message_ledger import AgentMessageLedger
from ai_company.agent_registry import AgentRegistry
from ai_company.agent_run_ledger import AgentRunLedger
from ai_company.council_review_dispatch import CouncilReviewProviderDispatchCoordinator
from ai_company.council_review_ledger import CouncilReviewLedger
from ai_company.council_review_task_packet import CouncilReviewTaskPacket
from ai_company.owner_goal_ledger import OwnerGoalLedger
from ai_company.portfolio_registry import PortfolioRegistry
from ai_company.provider_dispatch import ProviderDispatchPolicyLedger
from ai_company.provider_dispatch_intent import ProviderDispatchIntentError


ACTOR = "council-review-dispatch-test"
PROVIDER = "openai"
MODEL = "gpt-test-1"
ADAPTER = "openai-adapter-v1"
ROLE = "architect"
BRANCH = "feature/stage-98-review"


def _utc(value: datetime) -> str:
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _canonical(value: dict) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


class _CouncilLedger(CouncilReviewLedger):
    def __init__(self, database_path: str, assignment: dict, review_round: dict) -> None:
        self.database_path = database_path
        self.assignment = dict(assignment)
        self.review_round = dict(review_round)
        self.votes: list[dict] = []

    def get_assignment_by_run_id(self, run_id: str) -> dict | None:
        return dict(self.assignment) if run_id == self.assignment["run_id"] else None

    def get_round(self, round_id: str) -> dict:
        assert round_id == self.review_round["round_id"]
        return dict(self.review_round)

    def get_round_status(self, round_id: str) -> str:
        assert round_id == self.review_round["round_id"]
        return "awaiting_votes"

    def list_votes(self, round_id: str) -> list[dict]:
        assert round_id == self.review_round["round_id"]
        return list(self.votes)


def _make_fixture(tmp_path, *, expired=False, packet_mismatch=False, scope_mismatch=False, source_mismatch=False):
    database = str(tmp_path / "council-review-dispatch.sqlite3")
    portfolio = PortfolioRegistry(database)
    goals = OwnerGoalLedger(database)
    agents = AgentRegistry(database)
    messages = AgentMessageLedger(database)
    runs = AgentRunLedger(
        database,
        portfolio=portfolio,
        goals=goals,
        agents=agents,
        messages=messages,
    )
    policies = ProviderDispatchPolicyLedger(database)
    agents.configure_agent(
        ROLE,
        display_name="Council Architect",
        role=ROLE,
        provider=PROVIDER,
        model=MODEL,
        adapter_version=ADAPTER,
        modalities=["text"],
        capabilities=["source_review"],
        declared_scopes=["task:read"],
        actor=ACTOR,
        reason="Configure the exact Stage 98 reviewer provider profile for an isolated test.",
    )
    agents.transition_agent(
        ROLE,
        new_status="enabled",
        actor=ACTOR,
        reason="Enable the isolated Stage 98 reviewer fixture.",
    )
    policies.configure_policy(
        PROVIDER,
        enabled=True,
        allowed_models=[MODEL],
        allowed_agent_ids=[ROLE],
        allowed_data_classes=["public_business_information"],
        max_input_tokens_per_call=20_000,
        max_output_tokens_per_call=2_000,
        billing_limits_confirmed=True,
        data_sharing_review_confirmed=True,
        actor=ACTOR,
        reason="Enable a test-only policy snapshot; no provider call is made.",
    )

    now = datetime.now(timezone.utc)
    round_id = str(uuid.uuid4())
    assignment_id = str(uuid.uuid4())
    run_id = str(uuid.uuid4())
    correlation_id = str(uuid.uuid4())
    envelope_sha256 = hashlib.sha256(b"immutable-review-envelope").hexdigest()
    task_contract = {
        "schema_version": 1,
        "protocol_version": "council-pr-review-task/1",
        "purpose": "read-only-source-bound-review",
        "assignment_id": assignment_id,
        "read_only_scopes": [
            "actions:read", "checks:read", "code_scanning:read",
            "contents:read", "deployments:read", "pull_requests:read",
        ],
        "round_id": round_id,
        "envelope_sha256": envelope_sha256,
        "role": ROLE,
        "agent_id": ROLE,
        "run_id": run_id,
        "correlation_id": correlation_id,
        "may_cast_vote": False,
        "may_merge": False,
        "may_deploy": False,
        "may_execute_code": False,
    }
    task_contract_sha256 = hashlib.sha256(_canonical(task_contract)).hexdigest()
    head_sha = "a" * 40
    base_sha = "b" * 40
    manifest_sha256 = hashlib.sha256(b"diff-manifest").hexdigest()
    reviewer = {
        "role": ROLE,
        "agent_id": ROLE,
        "registry_version": agents.get_agent(ROLE)["version"],
        "provider_id": PROVIDER,
        "model_id": MODEL,
        "adapter_version": ADAPTER,
    }
    packet_payload = {
        "schema_version": 1,
        "protocol_version": "council-pr-review-task/1",
        "task_contract": task_contract,
        "task_contract_sha256": task_contract_sha256,
        "reviewer": reviewer,
        "review_source": {
            "repository_full_name": "ldc902/ai-business-ecosystem",
            "pull_request_number": 999,
            "base_ref": "main",
            "base_sha": base_sha,
            "merge_base_sha": "c" * 40,
            "head_ref": BRANCH,
            "head_sha": head_sha,
            "diff_manifest_sha256": manifest_sha256,
            "files": [{"path": "src/example.py", "patch_text": "+value = 1\n"}],
        },
        "verified_context": {"check_inventory_sha256": hashlib.sha256(b"checks").hexdigest()},
        "review_instructions": {"role_focus": "Review architecture and trust boundaries."},
        "authority": {
            "may_cast_vote": False,
            "may_merge": False,
            "may_deploy": False,
            "may_execute_code": False,
        },
    }
    if scope_mismatch:
        packet_payload["task_contract"]["read_only_scopes"] = ["contents:read"]
    if source_mismatch:
        packet_payload["review_source"]["repository_full_name"] = "attacker/example"
    packet_bytes = _canonical(packet_payload)
    assigned_packet_sha256 = hashlib.sha256(packet_bytes).hexdigest()
    if packet_mismatch:
        packet_payload["unexpected_context"] = "different verified packet content"
        packet_bytes = _canonical(packet_payload)
    packet = CouncilReviewTaskPacket(
        task_contract_sha256=task_contract_sha256,
        sha256=hashlib.sha256(packet_bytes).hexdigest(),
        canonical_bytes=packet_bytes,
    )
    assignment = {
        "assignment_id": assignment_id,
        "round_id": round_id,
        "role": ROLE,
        "agent_id": ROLE,
        "credential_id": "credential-architect-test",
        "run_id": run_id,
        "correlation_id": correlation_id,
        "registry_version": reviewer["registry_version"],
        "provider_id": PROVIDER,
        "model_id": MODEL,
        "adapter_version": ADAPTER,
        "task_contract_sha256": task_contract_sha256,
        "task_input_sha256": assigned_packet_sha256,
        "read_only_scopes": [
            "actions:read", "checks:read", "code_scanning:read",
            "contents:read", "deployments:read", "pull_requests:read",
        ],
        "assigned_at": _utc(now - timedelta(minutes=1)),
        "expires_at": _utc(now - timedelta(seconds=1) if expired else now + timedelta(minutes=10)),
    }
    envelope = {
        "repository_full_name": "ldc902/ai-business-ecosystem",
        "pull_request_number": 999,
        "base_ref": "main",
        "base_sha": base_sha,
        "merge_base_sha": "c" * 40,
        "head_ref": BRANCH,
        "head_sha": head_sha,
        "diff_manifest_sha256": manifest_sha256,
    }
    review_round = {
        "round_id": round_id,
        "envelope_sha256": envelope_sha256,
        "envelope": envelope,
        "expires_at": _utc(now + timedelta(minutes=10)),
    }
    ledger = _CouncilLedger(database, assignment, review_round)
    coordinator = CouncilReviewProviderDispatchCoordinator(
        runs=runs,
        policies=policies,
        council_ledger=ledger,
        task_packet_loader=lambda _assignment, _round: packet,
    )
    return {
        "database": database,
        "agents": agents,
        "runs": runs,
        "policies": policies,
        "ledger": ledger,
        "coordinator": coordinator,
        "assignment": assignment,
        "packet": packet,
    }


def _prepare(context, **overrides):
    values = {
        "run_id": context["assignment"]["run_id"],
        "authenticated_agent_id": ROLE,
        "data_classification": "public_business_information",
        "provider_sharing_consent": True,
        "requested_input_tokens": 2_000,
        "requested_output_tokens": 500,
        "estimated_cost_vnd_minor": 250,
    }
    values.update(overrides)
    return context["coordinator"].prepare(**values)


def test_council_dispatch_prepares_from_assignment_without_product_work_item(tmp_path):
    context = _make_fixture(tmp_path)

    prepared = _prepare(context)
    approval = prepared.approval_request_payload
    model_envelope = json.loads(prepared.model_input_json)
    model_input = json.loads(model_envelope["input"])

    assert context["runs"].get_run(context["assignment"]["run_id"]) is None
    assert prepared.run_id == context["assignment"]["run_id"]
    assert prepared.agent_id == ROLE
    assert prepared.provider_name == PROVIDER
    assert approval["source_branch"] == BRANCH
    assert approval["source_sha"] == "a" * 40
    assert approval["task_contract_sha256"] == context["assignment"]["task_contract_sha256"]
    assert approval["model_input_sha256"] == prepared.model_input_sha256
    assert model_input["task_input_sha256"] == context["assignment"]["task_input_sha256"]
    assert model_input["review_packet"]["task_contract"]["may_cast_vote"] is False
    assert model_envelope["store"] is False
    assert model_envelope["stream"] is False


def test_council_dispatch_is_deterministic_for_the_same_verified_packet(tmp_path):
    context = _make_fixture(tmp_path)

    first = _prepare(context)
    second = _prepare(context)

    assert first.approval_request_hash == second.approval_request_hash
    assert first.model_input_sha256 == second.model_input_sha256
    assert first.model_input_json == second.model_input_json


def test_council_dispatch_rejects_an_expired_assignment(tmp_path):
    context = _make_fixture(tmp_path, expired=True)

    with pytest.raises(ProviderDispatchIntentError, match="outside its active time window"):
        _prepare(context)


def test_council_dispatch_rejects_a_rebuilt_packet_that_does_not_match_assignment(tmp_path):
    context = _make_fixture(tmp_path, packet_mismatch=True)

    with pytest.raises(ProviderDispatchIntentError, match="does not match the immutable assignment"):
        _prepare(context)


@pytest.mark.parametrize(
    ("fixture_options", "message"),
    [
        ({"scope_mismatch": True}, "exact read-only authority scope"),
        ({"source_mismatch": True}, "does not match the immutable review envelope"),
    ],
)
def test_council_dispatch_rejects_packet_scope_or_source_identity_drift(
    tmp_path, fixture_options, message
):
    context = _make_fixture(tmp_path, **fixture_options)

    with pytest.raises(ProviderDispatchIntentError, match=message):
        _prepare(context)


def test_council_dispatch_rejects_a_foreign_agent_or_provider_sharing_opt_out(tmp_path):
    context = _make_fixture(tmp_path)

    with pytest.raises(ProviderDispatchIntentError, match="does not own"):
        _prepare(context, authenticated_agent_id="reviewer")
    with pytest.raises(ProviderDispatchIntentError, match="Explicit provider-sharing consent"):
        _prepare(context, provider_sharing_consent=False)


def test_council_dispatch_rejects_a_vote_already_cast_for_the_assignment(tmp_path):
    context = _make_fixture(tmp_path)
    context["ledger"].votes.append({"assignment_id": context["assignment"]["assignment_id"]})

    with pytest.raises(ProviderDispatchIntentError, match="already cast"):
        _prepare(context)
