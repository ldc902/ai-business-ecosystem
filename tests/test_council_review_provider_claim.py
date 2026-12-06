from __future__ import annotations

import asyncio
import hashlib
import json
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import pytest

from ai_company.agent_message_ledger import AgentMessageLedger
from ai_company.agent_registry import AgentRegistry
from ai_company.agent_run_ledger import AgentRunLedger
from ai_company.approvals import ApprovalAdmin, ApprovalExecutor, ApprovalLedger
from ai_company.council_review_dispatch import CouncilReviewProviderDispatchCoordinator
from ai_company.council_review_ledger import CouncilReviewLedger
from ai_company.council_review_execution import (
    CouncilExecutionReceiptSignatureStore,
    CouncilExecutionReceiptSigner,
    CouncilExecutionReceiptVerifier,
)
from ai_company.council_review_runtime import (
    CouncilReviewExecutionOrchestrationError,
    CouncilReviewExecutionService,
)
from ai_company.council_review_task_packet import CouncilReviewTaskPacket
from ai_company.governance import ActionClass
from ai_company.owner_goal_ledger import OwnerGoalLedger
from ai_company.portfolio_registry import PortfolioRegistry
from ai_company.provider_dispatch import ProviderDispatchPolicyError, ProviderDispatchPolicyLedger
from ai_company.provider_dispatch_executor import ReservedProviderCredentialBroker
from ai_company.credential_store import KEYRING_SERVICE, KeyringSecretStore
from ai_company.openai_responses_adapter import OpenAIResponsesAdapter, ProviderDispatchExecutionService
from ai_company.provider_dispatch_intent import ProviderDispatchIntentError
from ai_company.provider_pricing import ProviderModelPricingLedger


ACTOR = "council-review-integration-test"
ROLE = "architect"
PROVIDER = "openai"
MODEL = "gpt-test-1"
ADAPTER = "openai-adapter-v1"
BRANCH = "feat/stage-98-review-test"
HEAD_SHA = "a" * 40
BASE_SHA = "b" * 40
MANIFEST_SHA = hashlib.sha256(b"review-manifest").hexdigest()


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


def _seed_council(database: str, *, architect_registry_version: int) -> tuple[CouncilReviewLedger, dict, dict]:
    ledger = CouncilReviewLedger(database)
    now = datetime.now(timezone.utc)
    round_id = str(uuid.uuid4())
    envelope = {
        "repository_full_name": "ldc902/ai-business-ecosystem",
        "pull_request_number": 999,
        "base_ref": "main",
        "base_sha": BASE_SHA,
        "merge_base_sha": BASE_SHA,
        "head_ref": BRANCH,
        "head_sha": HEAD_SHA,
        "diff_manifest_sha256": MANIFEST_SHA,
    }
    envelope_json = _canonical(envelope).decode("utf-8")
    envelope_sha256 = hashlib.sha256(envelope_json.encode("utf-8")).hexdigest()
    review_round = {
        "round_id": round_id,
        "envelope_sha256": envelope_sha256,
        "envelope": envelope,
        "expires_at": _utc(now + timedelta(minutes=30)),
    }
    with sqlite3.connect(database) as connection:
        connection.execute(
            """
            INSERT INTO council_review_rounds(
                round_id, envelope_json, envelope_sha256, repository_node_id,
                repository_full_name, pull_request_number, base_sha, head_sha,
                check_inventory_sha256, policy_version, created_by, created_at, expires_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                round_id, envelope_json, envelope_sha256, "R_test",
                "ldc902/ai-business-ecosystem", 999, BASE_SHA, HEAD_SHA,
                hashlib.sha256(b"verified-check-inventory").hexdigest(),
                "stage-98-test-policy-v1", "stage98-test-seeder",
                _utc(now - timedelta(minutes=1)), _utc(now + timedelta(minutes=30)),
            ),
        )
        assignments: dict[str, dict] = {}
        for role in ("architect", "reviewer", "test_engineer"):
            assignment_id = str(uuid.uuid4())
            run_id = str(uuid.uuid4())
            correlation_id = str(uuid.uuid4())
            credential_id = f"test-credential-{role}"
            provider_id = PROVIDER if role == ROLE else "groq"
            model_id = MODEL if role == ROLE else f"test-model-{role}"
            adapter_version = ADAPTER if role == ROLE else "groq-chat-v1"
            read_only_scopes = [
                "actions:read", "checks:read", "code_scanning:read",
                "contents:read", "deployments:read", "pull_requests:read",
            ]
            contract = {
                "schema_version": 1,
                "protocol_version": "council-pr-review-task/1",
                "purpose": "read-only-source-bound-review",
                "assignment_id": assignment_id,
                "read_only_scopes": read_only_scopes,
                "round_id": round_id,
                "envelope_sha256": envelope_sha256,
                "role": role,
                "agent_id": role,
                "run_id": run_id,
                "correlation_id": correlation_id,
                "may_cast_vote": False,
                "may_merge": False,
                "may_deploy": False,
                "may_execute_code": False,
            }
            contract_sha = hashlib.sha256(_canonical(contract)).hexdigest()
            assignment = {
                "assignment_id": assignment_id,
                "round_id": round_id,
                "role": role,
                "agent_id": role,
                "credential_id": credential_id,
                "run_id": run_id,
                "correlation_id": correlation_id,
                "registry_version": architect_registry_version if role == ROLE else 1,
                "provider_id": provider_id,
                "model_id": model_id,
                "adapter_version": adapter_version,
                "task_contract_sha256": contract_sha,
                "task_input_sha256": "0" * 64,
                "read_only_scopes": read_only_scopes,
                "assigned_at": _utc(now - timedelta(minutes=1)),
                "expires_at": _utc(now + timedelta(minutes=20)),
            }
            packet = _packet_for(assignment, review_round)
            task_sha = packet.sha256
            assignment["task_input_sha256"] = task_sha
            connection.execute(
                """
                INSERT INTO council_review_assignments(
                    assignment_id, round_id, role, agent_id, credential_id, run_id,
                    correlation_id, registry_version, provider_id, model_id, adapter_version,
                    task_contract_sha256, task_input_sha256, read_only_scopes_json,
                    assigned_at, expires_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    assignment_id, round_id, role, role, credential_id, run_id,
                    correlation_id, assignment["registry_version"], provider_id, model_id, adapter_version,
                    contract_sha, task_sha, _canonical(read_only_scopes).decode(),
                    assignment["assigned_at"], assignment["expires_at"],
                ),
            )
            assignments[role] = assignment
    return ledger, review_round, assignments[ROLE]

def _packet_for(assignment: dict, review_round: dict) -> CouncilReviewTaskPacket:
    envelope = review_round["envelope"]
    contract = {
        "schema_version": 1,
        "protocol_version": "council-pr-review-task/1",
        "purpose": "read-only-source-bound-review",
        "assignment_id": assignment["assignment_id"],
        "read_only_scopes": assignment["read_only_scopes"],
        "round_id": assignment["round_id"],
        "envelope_sha256": review_round["envelope_sha256"],
        "role": assignment["role"],
        "agent_id": assignment["agent_id"],
        "run_id": assignment["run_id"],
        "correlation_id": assignment["correlation_id"],
        "may_cast_vote": False,
        "may_merge": False,
        "may_deploy": False,
        "may_execute_code": False,
    }
    reviewer = {
        "role": assignment["role"],
        "agent_id": assignment["agent_id"],
        "registry_version": assignment["registry_version"],
        "provider_id": assignment["provider_id"],
        "model_id": assignment["model_id"],
        "adapter_version": assignment["adapter_version"],
    }
    payload = {
        "schema_version": 1,
        "protocol_version": "council-pr-review-task/1",
        "task_contract": contract,
        "task_contract_sha256": assignment["task_contract_sha256"],
        "reviewer": reviewer,
        "review_source": {
            "repository_full_name": envelope["repository_full_name"],
            "pull_request_number": envelope["pull_request_number"],
            "base_ref": envelope["base_ref"],
            "base_sha": envelope["base_sha"],
            "merge_base_sha": envelope["merge_base_sha"],
            "head_ref": envelope["head_ref"],
            "head_sha": envelope["head_sha"],
            "diff_manifest_sha256": envelope["diff_manifest_sha256"],
            "files": [{"path": "src/example.py", "patch_text": "+value = 1\n"}],
        },
        "verified_context": {
            "check_inventory_sha256": hashlib.sha256(b"verified-check-inventory").hexdigest(),
        },
        "review_instructions": {"role_focus": "Assess architecture and source safety."},
        "authority": {
            "may_cast_vote": False,
            "may_merge": False,
            "may_deploy": False,
            "may_execute_code": False,
        },
    }
    raw = _canonical(payload)
    return CouncilReviewTaskPacket(
        task_contract_sha256=assignment["task_contract_sha256"],
        sha256=hashlib.sha256(raw).hexdigest(),
        canonical_bytes=raw,
    )


def _context(tmp_path, *, create_reservation=True):
    database = str(tmp_path / "council-provider-claim.sqlite3")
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
    approvals = ApprovalLedger(database)
    admin = ApprovalAdmin(approvals)
    approval_executor = ApprovalExecutor(approvals)
    policies = ProviderDispatchPolicyLedger(database)
    pricing = ProviderModelPricingLedger(database)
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
        reason="Configure a test-only source-review reviewer profile.",
    )
    agents.transition_agent(
        ROLE,
        new_status="enabled",
        actor=ACTOR,
        reason="Enable the test-only source-review reviewer profile.",
    )
    enabled_profile = agents.get_agent(ROLE)
    assert enabled_profile is not None
    council_ledger, review_round, assignment = _seed_council(
        database,
        architect_registry_version=enabled_profile["version"],
    )
    policies.configure_policy(
        PROVIDER,
        enabled=True,
        allowed_models=[MODEL],
        allowed_agent_ids=[ROLE],
        allowed_data_classes=["public_business_information"],
        max_input_tokens_per_call=10_000,
        max_output_tokens_per_call=2_000,
        billing_limits_confirmed=True,
        data_sharing_review_confirmed=True,
        actor=ACTOR,
        reason="Configure a test-only provider policy; no request is sent.",
    )
    admin.set_budget_limit(
        scope=f"provider_{PROVIDER}", period="daily", currency="VND",
        limit_minor=5000, configured_by=ACTOR,
    )
    admin.set_budget_limit(
        scope=f"provider_{PROVIDER}", period="monthly", currency="VND",
        limit_minor=20_000, configured_by=ACTOR,
    )

    coordinator = CouncilReviewProviderDispatchCoordinator(
        runs=runs,
        policies=policies,
        council_ledger=council_ledger,
        task_packet_loader=lambda _assignment, _round: _packet_for(assignment, review_round),
    )
    intent = coordinator.prepare(
        run_id=assignment["run_id"],
        authenticated_agent_id=ROLE,
        data_classification="public_business_information",
        provider_sharing_consent=True,
        requested_input_tokens=1000,
        requested_output_tokens=500,
        estimated_cost_vnd_minor=300,
    )
    grant = admin.grant(
        action="call_ai_provider",
        action_class=ActionClass.FINANCIAL,
        target=intent.approval_target,
        request_hash=intent.approval_request_hash,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        approved_by=ACTOR,
        approval_reference="isolated-stage98-council-provider-test",
        max_uses=1,
        max_amount_minor=300,
        currency="VND",
    )
    reservation = (
        coordinator.reserve(
            approval_executor=approval_executor,
            approval_id=grant.approval_id,
            run_id=assignment["run_id"],
            authenticated_agent_id=ROLE,
            data_classification="public_business_information",
            provider_sharing_consent=True,
            requested_input_tokens=1000,
            requested_output_tokens=500,
            estimated_cost_vnd_minor=300,
            idempotency_key=f"council-review-{assignment['assignment_id']}",
            actor=ACTOR,
        )
        if create_reservation else None
    )
    price = pricing.create_schedule(
        provider_name=PROVIDER,
        model_name=MODEL,
        input_usd_per_million="1",
        cached_input_usd_per_million="1",
        cache_write_30m_usd_per_million="1",
        cache_write_12h_usd_per_million="1",
        output_usd_per_million="1",
        usd_vnd_rate="200000",
        source_url="https://developers.openai.com/api/docs/pricing",
        fx_source_url="https://www.examplebank.com/market-data/usd-vnd",
        owner_confirmed=True,
        actor=ACTOR,
        reason="Isolated test-only owner-confirmed model price snapshot.",
    )
    if reservation is not None:
        pricing.bind_schedule_to_reservation(
            reservation["reservation_id"],
            pricing_schedule_id=price["pricing_schedule_id"],
            dispatch_ledger=policies,
            actor=ACTOR,
        )
    return {
        "database": database,
        "ledger": council_ledger,
        "assignment": assignment,
        "policies": policies,
        "reservation": reservation,
        "coordinator": coordinator,
        "approval_executor": approval_executor,
        "grant": grant,
        "pricing": pricing,
        "price": price,
        "agents": agents,
    }


def test_council_assignment_reserves_and_atomically_claims_without_product_run_or_keyring(tmp_path):
    context = _context(tmp_path)
    reservation_id = context["reservation"]["reservation_id"]

    assert context["database"]
    assert context["reservation"]["status"] == "reserved"
    assert context["reservation"]["provider_dispatch_enabled"] is False
    assert context["reservation"]["execution_enabled"] is False
    assert context["ledger"].get_assignment_by_run_id(context["assignment"]["run_id"]) is not None

    claimed = context["policies"].claim_credential_for_dispatch(
        reservation_id,
        actor=ROLE,
    )

    assert claimed["credential_issued"] is True
    assert claimed["provider_attempt_started"] is False

    attempted = context["policies"].begin_provider_attempt(
        reservation_id,
        actor=ROLE,
    )

    assert attempted["provider_attempt_started"] is True
    assert attempted["credential_issued"] is True
    assert context["policies"].get_reservation(reservation_id)["status"] == "reserved"


def test_council_assignment_attempt_fails_closed_if_round_invalidates_after_claim(tmp_path):
    context = _context(tmp_path)
    reservation_id = context["reservation"]["reservation_id"]
    context["policies"].claim_credential_for_dispatch(reservation_id, actor=ROLE)
    context["ledger"].invalidate_round(
        context["assignment"]["round_id"],
        reason_code="source_changed",
        evidence_sha256=hashlib.sha256(b"source changed after claim").hexdigest(),
        invalidated_by="stage98-test-invalidator",
    )

    with pytest.raises(ProviderDispatchPolicyError, match="stale, consumed, mismatched or no longer eligible"):
        context["policies"].begin_provider_attempt(reservation_id, actor=ROLE)

    row = context["policies"].get_reservation(reservation_id)
    assert row["credential_issued"] is True
    assert row["provider_attempt_started"] is False


def test_council_assignment_claim_fails_closed_after_round_invalidation(tmp_path):
    context = _context(tmp_path)
    reservation_id = context["reservation"]["reservation_id"]
    context["ledger"].invalidate_round(
        context["assignment"]["round_id"],
        reason_code="source_changed",
        evidence_sha256=hashlib.sha256(b"source changed").hexdigest(),
        invalidated_by="stage98-test-invalidator",
    )

    with pytest.raises(ProviderDispatchPolicyError, match="stale, consumed, mismatched or no longer eligible"):
        context["policies"].claim_credential_for_dispatch(reservation_id, actor=ROLE)

    row = context["policies"].get_reservation(reservation_id)
    assert row["credential_issued"] is False
    assert row["provider_attempt_started"] is False

class _NoReadApprovedBackend:
    priority = 1


_NoReadApprovedBackend.__module__ = "keyring.backends.Windows"
_NoReadApprovedBackend.__name__ = "WinVaultKeyring"


class _NoReadKeyringAPI:
    def __init__(self):
        self.reads = 0

    def get_keyring(self):
        return _NoReadApprovedBackend()

    def get_password(self, service, username):
        self.reads += 1
        assert service == KEYRING_SERVICE
        assert username == PROVIDER
        return None

    def set_password(self, service, username, password):
        raise AssertionError("This fail-closed test keyring must never write credentials.")

    def delete_password(self, service, username):
        raise AssertionError("This fail-closed test keyring must never delete credentials.")


def _runtime_service(context, *, provider_execution_enabled=False):
    keyring_api = _NoReadKeyringAPI()
    credential_store = KeyringSecretStore(keyring_api)
    broker = ReservedProviderCredentialBroker(
        coordinator=context["coordinator"],
        approval_executor=context["approval_executor"],
        credential_store=credential_store,
    )
    provider_executor = ProviderDispatchExecutionService(
        policies=context["policies"],
        broker=broker,
        openai_adapter=OpenAIResponsesAdapter(network_enabled=False),
        pricing_ledger=context["pricing"],
        approval_executor=context["approval_executor"],
    )
    signing_key = Ed25519PrivateKey.generate()
    signer = CouncilExecutionReceiptSigner(
        key_id="stage98-test-receipt-key",
        private_key=signing_key,
    )
    signature_store = CouncilExecutionReceiptSignatureStore(context["database"])
    verifier = CouncilExecutionReceiptVerifier(
        ledger=context["ledger"],
        policies=context["policies"],
        signature_store=signature_store,
        public_keys={"stage98-test-receipt-key": signing_key.public_key()},
    )
    service = CouncilReviewExecutionService(
        coordinator=context["coordinator"],
        ledger=context["ledger"],
        policies=context["policies"],
        pricing_ledger=context["pricing"],
        approval_executor=context["approval_executor"],
        provider_executor=provider_executor,
        receipt_signer=signer,
        receipt_verifier=verifier,
        provider_execution_enabled=provider_execution_enabled,
    )
    return service, keyring_api


def test_runtime_service_prepares_and_reserves_exact_owner_price_without_provider_execution(tmp_path):
    context = _context(tmp_path, create_reservation=False)
    service, keyring_api = _runtime_service(context)

    prepared = service.prepare(
        run_id=context["assignment"]["run_id"],
        authenticated_agent_id=ROLE,
        pricing_schedule_id=context["price"]["pricing_schedule_id"],
        requested_input_tokens=1000,
        requested_output_tokens=500,
        provider_sharing_consent=True,
    )
    assert prepared.quote.estimated_cost_vnd_minor == 300
    assert prepared.intent.model_input_sha256

    reserved = service.reserve(
        prepared,
        approval_id=context["grant"].approval_id,
        actor=ACTOR,
    )

    assert reserved["status"] == "reserved"
    assert reserved["provider_dispatch_enabled"] is False
    assert reserved["execution_enabled"] is False
    assert context["policies"].has_valid_pricing_binding(reserved["reservation_id"]) is True
    stored = context["policies"].get_reservation(reserved["reservation_id"])
    assert stored["credential_issued"] is False
    assert stored["provider_attempt_started"] is False
    assert keyring_api.reads == 0


def test_runtime_service_default_execution_gate_never_reads_a_provider_credential(tmp_path):
    context = _context(tmp_path)
    service, keyring_api = _runtime_service(context)

    with pytest.raises(CouncilReviewExecutionOrchestrationError, match="execution is disabled"):
        asyncio.run(
            service.execute_and_attest(
                context["reservation"]["reservation_id"],
                authenticated_agent_id=ROLE,
            )
        )

    reservation = context["policies"].get_reservation(context["reservation"]["reservation_id"])
    assert reservation["credential_issued"] is False
    assert reservation["provider_attempt_started"] is False
    assert keyring_api.reads == 0


def test_runtime_service_still_honours_provider_adapter_network_disablement(tmp_path):
    context = _context(tmp_path)
    service, keyring_api = _runtime_service(context, provider_execution_enabled=True)

    with pytest.raises(CouncilReviewExecutionOrchestrationError, match="Do not retry"):
        asyncio.run(
            service.execute_and_attest(
                context["reservation"]["reservation_id"],
                authenticated_agent_id=ROLE,
            )
        )

    reservation = context["policies"].get_reservation(context["reservation"]["reservation_id"])
    assert reservation["credential_issued"] is False
    assert reservation["provider_attempt_started"] is False
    assert keyring_api.reads == 0

