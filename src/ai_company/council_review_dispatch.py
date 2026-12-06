from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from typing import Any, Callable, Mapping

from .council_review_ledger import CouncilReviewLedger
from .council_review_task_packet import CouncilReviewTaskPacket
from .privacy import ProviderDataPolicyError, require_provider_safe_texts
from .provider_dispatch_intent import (
    PROVIDER_MODEL_INSTRUCTIONS,
    PreparedProviderDispatch,
    ProviderDispatchCoordinator,
    ProviderDispatchIntentError,
)
from .approvals import request_fingerprint
from .provider_dispatch import ProviderDispatchPolicyError, ProviderDispatchPolicyLedger


_REVIEW_ROLES = frozenset({"architect", "reviewer", "test_engineer"})
_ADAPTER_VERSIONS = {
    "openai": "openai-adapter-v1",
    "deepseek": "deepseek-chat-v1",
    "groq": "groq-chat-v1",
}
_GIT_SHA_RE = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")


def _utc(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value or len(value) > 40:
        raise ProviderDispatchIntentError(f"{field} is malformed.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ProviderDispatchIntentError(f"{field} is malformed.") from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ProviderDispatchIntentError(f"{field} must include a UTC offset.")
    return parsed.astimezone(timezone.utc)


def _string_leaves(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [text for item in value.values() for text in _string_leaves(item)]
    if isinstance(value, (list, tuple)):
        return [text for item in value for text in _string_leaves(item)]
    return []


class CouncilReviewProviderDispatchCoordinator(ProviderDispatchCoordinator):
    """Prepare one-shot provider intent directly from an immutable Council assignment.

    Ordinary product work-item runs still use the parent implementation unchanged.
    Council assignments are resolved from the append-only Stage 98 ledger and require
    a trusted task-packet loader that rebuilds the exact packet from fresh verified
    source/check/policy evidence. This class prepares and reserves intent only; the
    existing credential broker, one-attempt executor and VND settlement remain the
    only permitted execution path.
    """

    def __init__(
        self,
        *,
        runs: Any,
        policies: ProviderDispatchPolicyLedger,
        council_ledger: CouncilReviewLedger,
        task_packet_loader: Callable[[dict[str, Any], dict[str, Any]], CouncilReviewTaskPacket],
    ) -> None:
        super().__init__(runs=runs, policies=policies)
        if not isinstance(council_ledger, CouncilReviewLedger):
            raise TypeError("council_ledger must be a CouncilReviewLedger.")
        if not callable(task_packet_loader):
            raise TypeError("task_packet_loader must be a trusted callable.")
        if council_ledger.database_path != policies.database_path:
            raise ValueError("Council ledger and provider policy ledger must share one durable database.")
        self.council_ledger = council_ledger
        self.task_packet_loader = task_packet_loader

    @staticmethod
    def _assert_packet_bindings(
        assignment: Mapping[str, Any],
        review_round: Mapping[str, Any],
        packet: CouncilReviewTaskPacket,
    ) -> dict[str, Any]:
        try:
            document = packet.to_dict()
        except Exception:
            raise ProviderDispatchIntentError("The trusted reviewer packet failed integrity validation.") from None
        payload = document.get("payload")
        contract = payload.get("task_contract") if isinstance(payload, dict) else None
        reviewer = payload.get("reviewer") if isinstance(payload, dict) else None
        source = payload.get("review_source") if isinstance(payload, dict) else None
        authority = payload.get("authority") if isinstance(payload, dict) else None
        if (
            document.get("sha256") != assignment.get("task_input_sha256")
            or document.get("task_contract_sha256") != assignment.get("task_contract_sha256")
            or packet.sha256 != assignment.get("task_input_sha256")
            or packet.task_contract_sha256 != assignment.get("task_contract_sha256")
        ):
            raise ProviderDispatchIntentError("The rebuilt reviewer packet does not match the immutable assignment.")
        if not isinstance(contract, dict) or not isinstance(reviewer, dict) or not isinstance(source, dict):
            raise ProviderDispatchIntentError("The reviewer packet omits required typed sections.")
        if (
            contract.get("purpose") != "read-only-source-bound-review"
            or contract.get("read_only_scopes") != assignment.get("read_only_scopes")
        ):
            raise ProviderDispatchIntentError(
                "The reviewer packet does not preserve the exact read-only authority scope."
            )
        expected_contract = {
            "assignment_id": assignment.get("assignment_id"),
            "round_id": assignment.get("round_id"),
            "envelope_sha256": review_round.get("envelope_sha256"),
            "role": assignment.get("role"),
            "agent_id": assignment.get("agent_id"),
            "run_id": assignment.get("run_id"),
            "correlation_id": assignment.get("correlation_id"),
        }
        if any(contract.get(key) != value for key, value in expected_contract.items()):
            raise ProviderDispatchIntentError("The reviewer task contract does not match its immutable assignment.")
        expected_reviewer = {
            "role": assignment.get("role"),
            "agent_id": assignment.get("agent_id"),
            "registry_version": assignment.get("registry_version"),
            "provider_id": assignment.get("provider_id"),
            "model_id": assignment.get("model_id"),
            "adapter_version": assignment.get("adapter_version"),
        }
        if any(reviewer.get(key) != value for key, value in expected_reviewer.items()):
            raise ProviderDispatchIntentError("The packet reviewer profile does not match the immutable assignment.")
        envelope = review_round.get("envelope")
        if not isinstance(envelope, dict) or (
            source.get("repository_full_name") != envelope.get("repository_full_name")
            or source.get("pull_request_number") != envelope.get("pull_request_number")
            or source.get("base_ref") != envelope.get("base_ref")
            or source.get("base_sha") != envelope.get("base_sha")
            or source.get("merge_base_sha") != envelope.get("merge_base_sha")
            or source.get("head_ref") != envelope.get("head_ref")
            or source.get("head_sha") != envelope.get("head_sha")
            or source.get("diff_manifest_sha256") != envelope.get("diff_manifest_sha256")
        ):
            raise ProviderDispatchIntentError("The packet source does not match the immutable review envelope.")
        if (
            contract.get("may_cast_vote") is not False
            or contract.get("may_merge") is not False
            or contract.get("may_deploy") is not False
            or contract.get("may_execute_code") is not False
            or not isinstance(authority, dict)
            or authority.get("may_cast_vote") is not False
            or authority.get("may_merge") is not False
            or authority.get("may_deploy") is not False
            or authority.get("may_execute_code") is not False
        ):
            raise ProviderDispatchIntentError("The reviewer packet grants authority beyond read-only analysis.")
        return document

    def prepare(
        self,
        *,
        run_id: str,
        authenticated_agent_id: str,
        data_classification: str,
        provider_sharing_consent: bool,
        requested_input_tokens: int,
        requested_output_tokens: int,
        estimated_cost_vnd_minor: int,
    ) -> PreparedProviderDispatch:
        # Preserve the ordinary product-run path byte-for-byte.
        try:
            product_run = self.runs.get_run(run_id)
        except Exception:
            return super().prepare(
                run_id=run_id,
                authenticated_agent_id=authenticated_agent_id,
                data_classification=data_classification,
                provider_sharing_consent=provider_sharing_consent,
                requested_input_tokens=requested_input_tokens,
                requested_output_tokens=requested_output_tokens,
                estimated_cost_vnd_minor=estimated_cost_vnd_minor,
            )
        if product_run is not None:
            return super().prepare(
                run_id=run_id,
                authenticated_agent_id=authenticated_agent_id,
                data_classification=data_classification,
                provider_sharing_consent=provider_sharing_consent,
                requested_input_tokens=requested_input_tokens,
                requested_output_tokens=requested_output_tokens,
                estimated_cost_vnd_minor=estimated_cost_vnd_minor,
            )

        if not isinstance(provider_sharing_consent, bool) or provider_sharing_consent is not True:
            raise ProviderDispatchIntentError("Explicit provider-sharing consent is required.")
        if data_classification != "public_business_information":
            raise ProviderDispatchIntentError("Council source packets require public_business_information classification.")
        input_tokens = self._positive_int(requested_input_tokens, "requested_input_tokens", 1_000_000)
        output_tokens = self._positive_int(requested_output_tokens, "requested_output_tokens", 16_384)
        cost_minor = self._positive_int(estimated_cost_vnd_minor, "estimated_cost_vnd_minor", 10**15)

        try:
            assignment = self.council_ledger.get_assignment_by_run_id(run_id)
        except Exception:
            assignment = None
        if assignment is None:
            raise ProviderDispatchIntentError("The source-bound product run or Council assignment was not found.")
        if assignment.get("agent_id") != authenticated_agent_id or assignment.get("role") not in _REVIEW_ROLES:
            raise ProviderDispatchIntentError("The authenticated reviewer does not own this Council assignment.")
        if assignment.get("agent_id") != assignment.get("role"):
            raise ProviderDispatchIntentError("The Council assignment does not use its role-specific reviewer identity.")

        try:
            review_round = self.council_ledger.get_round(assignment["round_id"])
            round_status = self.council_ledger.get_round_status(assignment["round_id"])
        except Exception:
            raise ProviderDispatchIntentError("The immutable Council round cannot be safely inspected.") from None
        if round_status != "awaiting_votes":
            raise ProviderDispatchIntentError(
                "All three mandatory reviewer assignments must exist before provider execution can be reserved."
            )
        now = datetime.now(timezone.utc)
        if (
            _utc(assignment.get("assigned_at"), "assignment.assigned_at") > now
            or _utc(assignment.get("expires_at"), "assignment.expires_at") <= now
            or _utc(review_round.get("expires_at"), "round.expires_at") <= now
        ):
            raise ProviderDispatchIntentError("The Council assignment or round is outside its active time window.")
        if any(vote.get("assignment_id") == assignment.get("assignment_id") for vote in self.council_ledger.list_votes(assignment["round_id"])):
            raise ProviderDispatchIntentError("The Council assignment has already cast its single vote.")

        profile = self.runs.agents.get_agent(authenticated_agent_id)
        if (
            not isinstance(profile, dict)
            or profile.get("status") != "enabled"
            or profile.get("agent_id") != assignment.get("agent_id")
            or profile.get("role") != assignment.get("role")
            or profile.get("version") != assignment.get("registry_version")
            or profile.get("provider") != assignment.get("provider_id")
            or profile.get("model") != assignment.get("model_id")
            or profile.get("adapter_version") != assignment.get("adapter_version")
        ):
            raise ProviderDispatchIntentError("The current reviewer registry profile no longer matches the assignment.")

        expected_adapter = _ADAPTER_VERSIONS.get(assignment.get("provider_id"))
        if expected_adapter is None or expected_adapter != assignment.get("adapter_version"):
            raise ProviderDispatchIntentError("The assigned Council provider adapter version is unsupported.")
        if assignment.get("provider_id") == "openai" and output_tokens < 16:
            raise ProviderDispatchIntentError("OpenAI Responses requires a minimum max_output_tokens value of 16.")

        try:
            packet = self.task_packet_loader(assignment, review_round)
            if not isinstance(packet, CouncilReviewTaskPacket):
                raise TypeError("The task packet loader returned an unsupported type.")
            packet_document = self._assert_packet_bindings(assignment, review_round, packet)
        except ProviderDispatchIntentError:
            raise
        except Exception:
            raise ProviderDispatchIntentError("Fresh verified Council source/check/policy evidence could not rebuild the exact task packet.") from None

        safe_texts = _string_leaves(packet_document["payload"])
        try:
            require_provider_safe_texts(safe_texts)
        except ProviderDataPolicyError:
            raise ProviderDispatchIntentError("The Council task packet failed provider privacy screening.") from None

        try:
            eligibility = self.policies.evaluate(
                provider_name=assignment["provider_id"],
                model_name=assignment["model_id"],
                agent_id=assignment["agent_id"],
                data_classification=data_classification,
                requested_input_tokens=input_tokens,
                requested_output_tokens=output_tokens,
            )
        except ProviderDispatchPolicyError:
            raise ProviderDispatchIntentError("The Council provider/model/agent is not policy eligible.") from None

        envelope = review_round["envelope"]
        source_sha = envelope.get("head_sha")
        if not isinstance(source_sha, str) or not _GIT_SHA_RE.fullmatch(source_sha):
            raise ProviderDispatchIntentError("The immutable Council source SHA is malformed.")
        input_payload = {
            "schema_version": 1,
            "run_id": assignment["run_id"],
            "correlation_id": assignment["correlation_id"],
            "agent_id": assignment["agent_id"],
            "agent_registry_version": assignment["registry_version"],
            "role": assignment["role"],
            "provider_name": assignment["provider_id"],
            "model_name": assignment["model_id"],
            "adapter_version": assignment["adapter_version"],
            "source_branch": envelope["head_ref"],
            "source_sha": source_sha,
            "task_contract_sha256": assignment["task_contract_sha256"],
            "task_input_sha256": assignment["task_input_sha256"],
            "task_contract": packet_document["payload"]["task_contract"],
            "review_packet": packet_document["payload"],
        }
        model_input_text = self._canonical(input_payload)
        if assignment["provider_id"] == "openai":
            model_input_envelope = {
                "model": assignment["model_id"],
                "instructions": PROVIDER_MODEL_INSTRUCTIONS,
                "input": model_input_text,
                "max_output_tokens": output_tokens,
                "store": False,
                "stream": False,
            }
        else:
            output_limit_field = "max_completion_tokens" if assignment["provider_id"] == "groq" else "max_tokens"
            model_input_envelope = {
                "provider_name": assignment["provider_id"],
                "request_body": {
                    "model": assignment["model_id"],
                    "messages": [
                        {"role": "system", "content": PROVIDER_MODEL_INSTRUCTIONS},
                        {"role": "user", "content": model_input_text},
                    ],
                    output_limit_field: output_tokens,
                    "n": 1,
                    "stream": False,
                },
            }
        model_input_json = self._canonical(model_input_envelope)
        input_digest = hashlib.sha256(model_input_json.encode("utf-8")).hexdigest()
        approval_payload = {
            "provider_name": assignment["provider_id"],
            "model_name": assignment["model_id"],
            "agent_id": assignment["agent_id"],
            "run_id": assignment["run_id"],
            "correlation_id": assignment["correlation_id"],
            "agent_registry_version": assignment["registry_version"],
            "agent_role": assignment["role"],
            "adapter_version": assignment["adapter_version"],
            "source_branch": envelope["head_ref"],
            "source_sha": envelope["head_sha"],
            "task_contract_sha256": assignment["task_contract_sha256"],
            "model_input_sha256": input_digest,
            "data_classification": data_classification,
            "provider_sharing_consent": True,
            "requested_input_tokens": input_tokens,
            "requested_output_tokens": output_tokens,
            "estimated_cost_vnd_minor": cost_minor,
            "policy_version": eligibility["policy_version"],
        }
        approval_json = self._canonical(approval_payload)
        return PreparedProviderDispatch(
            run_id=assignment["run_id"],
            provider_name=assignment["provider_id"],
            model_name=assignment["model_id"],
            agent_id=assignment["agent_id"],
            approval_target=f"{assignment['provider_id']}:{assignment['model_id']}",
            approval_request_payload_json=approval_json,
            approval_request_hash=request_fingerprint(approval_payload),
            task_contract_sha256=assignment["task_contract_sha256"],
            model_input_sha256=input_digest,
            model_input_json=model_input_json,
            policy_version=eligibility["policy_version"],
            requested_input_tokens=input_tokens,
            requested_output_tokens=output_tokens,
            estimated_cost_vnd_minor=cost_minor,
        )

    def reserve(self, **kwargs: Any) -> dict[str, Any]:
        run_id = kwargs.get("run_id")
        assignment = self.council_ledger.get_assignment_by_run_id(run_id) if isinstance(run_id, str) else None
        if assignment is None:
            return super().reserve(**kwargs)
        expected_key = f"council-review-{assignment['assignment_id']}"
        if kwargs.get("idempotency_key") != expected_key:
            raise ProviderDispatchIntentError(
                "Council reviewer execution uses one immutable idempotency key per assignment; retries are not allowed."
            )
        return super().reserve(**kwargs)
