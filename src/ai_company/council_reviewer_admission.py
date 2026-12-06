from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from .agent_registry import AgentRegistry
from .council_review_envelope import (
    CouncilReviewEnvelope,
    CouncilReviewEnvelopeError,
    canonical_json_bytes,
    envelope_from_dict,
)
from .council_review_evidence import (
    CouncilReviewEvidenceError,
    VerifiedCouncilReviewEvidence,
)
from .council_review_ledger import (
    CouncilReviewAssignment,
    CouncilReviewConflict,
    CouncilReviewLedger,
    CouncilReviewLedgerError,
)
from .github_actions_oidc import (
    GitHubActionsOIDCVerifier,
    VerifiedReviewerWorkflowIdentity,
)
from .council_review_task_packet import (
    CouncilReviewTaskPacket,
    CouncilReviewTaskPacketError,
    build_council_review_task_packet,
)
from .github_actions_reviewer_run import (
    GitHubActionsReviewerRunVerifier,
    VerifiedReviewerRunPRBinding,
)

_REQUIRED_SCOPES = (
    "actions:read",
    "checks:read",
    "code_scanning:read",
    "contents:read",
    "deployments:read",
    "pull_requests:read",
)
_REVIEW_ROLES = frozenset({"architect", "reviewer", "test_engineer"})
_ASSIGNMENT_NAMESPACE = uuid.UUID("c33d0b3d-98c0-4c83-9cbb-3e90197b5e12")
_ADMISSION_TTL_SECONDS = 300
_SERVICE_ACTOR = "council-admission-service"


class CouncilReviewerAdmissionError(RuntimeError):
    """A reviewer could not be admitted to an exact-source council round."""


class CouncilReviewerAdmissionBlocked(CouncilReviewerAdmissionError):
    """Admission was safely refused because a required invariant was not met."""


class CouncilReviewerAdmissionUnavailable(CouncilReviewerAdmissionError):
    """A trusted verification dependency was unavailable or incomplete."""


EvidenceLoader = Callable[[CouncilReviewEnvelope], VerifiedCouncilReviewEvidence]


def _utc_timestamp(value: str, field: str) -> datetime:
    if not isinstance(value, str) or not value or value != value.strip():
        raise CouncilReviewerAdmissionBlocked(f"{field} is malformed.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        raise CouncilReviewerAdmissionBlocked(f"{field} is malformed.") from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise CouncilReviewerAdmissionBlocked(f"{field} must include a UTC offset.")
    return parsed.astimezone(timezone.utc)


def _digest_document(value: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_json_bytes(value)).hexdigest()


def _assert_freshness(identity: Any, run_binding: VerifiedReviewerRunPRBinding,
                      evidence: VerifiedCouncilReviewEvidence) -> None:
    now = datetime.now(timezone.utc)
    identity_at = _utc_timestamp(identity.verified_at, "OIDC verified_at")
    run_at = _utc_timestamp(run_binding.verified_at, "run verified_at")
    source_at = _utc_timestamp(evidence.source_verified_at, "source verified_at")
    checks_at = _utc_timestamp(evidence.checks_verified_at, "checks verified_at")
    policy_at = _utc_timestamp(evidence.policy_verified_at, "policy verified_at")
    evidence_at = _utc_timestamp(evidence.verified_at, "combined evidence verified_at")
    if any(observed > now for observed in (identity_at, run_at, source_at, checks_at, policy_at, evidence_at)):
        raise CouncilReviewerAdmissionBlocked("Reviewer admission evidence contains a future timestamp.")
    if (now - identity_at).total_seconds() > 600:
        raise CouncilReviewerAdmissionBlocked("The verified OIDC identity is older than its admission window.")
    if (now - run_at).total_seconds() > _ADMISSION_TTL_SECONDS:
        raise CouncilReviewerAdmissionBlocked("The GitHub reviewer run binding is stale.")
    if (now - evidence_at).total_seconds() > _ADMISSION_TTL_SECONDS:
        raise CouncilReviewerAdmissionBlocked("The combined source/check/policy evidence is stale.")
    if any(observed > evidence_at for observed in (source_at, checks_at, policy_at)):
        raise CouncilReviewerAdmissionBlocked("A source/check/policy evidence timestamp is later than the combined evidence.")
    if any((evidence_at - observed).total_seconds() > _ADMISSION_TTL_SECONDS
           for observed in (source_at, checks_at, policy_at)):
        raise CouncilReviewerAdmissionBlocked("A source/check/policy evidence component is stale.")


class CouncilReviewerAdmissionService:
    """Coordinate trusted reviewer admission without granting vote or merge authority.

    The OIDC verifier, GitHub run verifier and evidence loader must be constructed
    inside the trusted server process. Never expose this class as an endpoint that
    accepts caller-supplied verifier results, registry profiles or evidence objects.

    Successful admission means only that one workflow identity passed the current
    source/run/evidence checks and consumed its one-time JTI. It does not prove model
    execution, verify an inference receipt, create a vote, approve a change or make
    a merge/deployment eligible.
    """

    def __init__(
        self,
        *,
        ledger: CouncilReviewLedger,
        agent_registry: AgentRegistry,
        oidc_verifier: GitHubActionsOIDCVerifier,
        run_verifier: GitHubActionsReviewerRunVerifier,
        evidence_loader: EvidenceLoader,
    ) -> None:
        if not isinstance(ledger, CouncilReviewLedger):
            raise TypeError("ledger must be a CouncilReviewLedger.")
        if not isinstance(agent_registry, AgentRegistry):
            raise TypeError("agent_registry must be an AgentRegistry.")
        if ledger.database_path != agent_registry.database_path:
            raise ValueError(
                "CouncilReviewLedger and AgentRegistry must share the same SQLite database "
                "for atomic reviewer-registry/JTI admission checks."
            )
        self._ledger = ledger
        self._agent_registry = agent_registry
        self._oidc_verifier = oidc_verifier
        self._run_verifier = run_verifier
        self._evidence_loader = evidence_loader

    def admit(self, round_id: str, token: str) -> dict[str, Any]:
        """Verify and consume one role identity against a stored review round.

        The raw token is held only for this call and is never returned, logged or
        persisted. Round envelopes are loaded from the immutable ledger, not supplied
        by the HTTP caller. Current GitHub evidence is reloaded for every admission.
        """
        try:
            review_round = self._ledger.get_round(round_id)
            envelope = envelope_from_dict(review_round["envelope"])
        except (CouncilReviewLedgerError, CouncilReviewEnvelopeError, KeyError, TypeError):
            raise CouncilReviewerAdmissionBlocked(
                "The requested immutable review round or envelope is unavailable."
            ) from None

        try:
            round_status = self._ledger.get_round_status(round_id)
        except CouncilReviewLedgerError:
            raise CouncilReviewerAdmissionBlocked(
                "The requested immutable review round cannot be inspected safely."
            ) from None
        if round_status not in {"awaiting_assignments", "awaiting_votes"}:
            raise CouncilReviewerAdmissionBlocked(
                "The review round is not accepting additional reviewer admissions."
            )

        if not isinstance(token, str) or not token or len(token) > 32_768:
            raise CouncilReviewerAdmissionBlocked("A bounded GitHub Actions OIDC token is required.")

        try:
            identity = self._oidc_verifier.verify(
                token,
                expected_pull_request_number=envelope.pull_request_number,
                expected_head_ref=envelope.head_ref,
                expected_base_ref=envelope.base_ref,
            )
        except Exception as exc:
            # Do not include token data or arbitrary provider response bodies in errors.
            raise CouncilReviewerAdmissionBlocked(
                f"GitHub Actions OIDC identity verification failed: {type(exc).__name__}."
            ) from None

        if not isinstance(identity, VerifiedReviewerWorkflowIdentity):
            raise CouncilReviewerAdmissionBlocked(
                "The OIDC verifier did not return a validated reviewer identity."
            )
        if identity.role not in _REVIEW_ROLES or identity.agent_id != identity.role:
            raise CouncilReviewerAdmissionBlocked(
                "The verified workflow is not one of the three mandatory reviewer roles."
            )

        try:
            run_binding = self._run_verifier.verify(identity, envelope)
        except Exception as exc:
            raise CouncilReviewerAdmissionUnavailable(
                f"GitHub Actions run/PR verification failed: {type(exc).__name__}."
            ) from None
        if not isinstance(run_binding, VerifiedReviewerRunPRBinding):
            raise CouncilReviewerAdmissionUnavailable(
                "The trusted run verifier did not return a validated run/PR binding."
            )

        try:
            evidence = self._evidence_loader(envelope)
        except Exception as exc:
            raise CouncilReviewerAdmissionUnavailable(
                f"Fresh source/check/policy evidence could not be verified: {type(exc).__name__}."
            ) from None
        if not isinstance(evidence, VerifiedCouncilReviewEvidence):
            raise CouncilReviewerAdmissionUnavailable(
                "The trusted evidence loader did not return a verified council evidence object."
            )
        try:
            evidence.assert_matches(envelope)
        except CouncilReviewEvidenceError:
            raise CouncilReviewerAdmissionBlocked(
                "Fresh GitHub evidence does not match the stored source envelope."
            ) from None
        _assert_freshness(identity, run_binding, evidence)

        profile = self._agent_registry.get_agent(identity.agent_id)
        if not isinstance(profile, dict):
            raise CouncilReviewerAdmissionBlocked(
                "The verified reviewer identity is not present in the owner-managed agent registry."
            )
        if (
            profile.get("status") != "enabled"
            or profile.get("agent_id") != identity.agent_id
            or profile.get("role") != identity.role
            or profile.get("runtime_routing_enabled") is not False
            or profile.get("effective_permissions_managed_elsewhere") is not True
        ):
            raise CouncilReviewerAdmissionBlocked(
                "The reviewer registry profile is disabled, mismatched or not metadata-only."
            )

        provider_id = profile.get("provider")
        model_id = profile.get("model")
        adapter_version = profile.get("adapter_version")
        registry_version = profile.get("version")
        if (
            not isinstance(provider_id, str)
            or not provider_id
            or not isinstance(model_id, str)
            or not model_id
            or not isinstance(adapter_version, str)
            or not adapter_version
            or isinstance(registry_version, bool)
            or not isinstance(registry_version, int)
            or registry_version < 1
        ):
            raise CouncilReviewerAdmissionBlocked(
                "The enabled reviewer does not have a complete provider/model/adapter registry snapshot."
            )

        assignment, assignment_created, task_packet = self._ensure_assignment(
            envelope=envelope,
            identity=identity,
            evidence=evidence,
            registry_version=registry_version,
            provider_id=provider_id,
            model_id=model_id,
            adapter_version=adapter_version,
        )

        # Registry profiles are owner-managed and can be paused/reconfigured concurrently.
        # Re-read immediately before the durable replay barrier to reject a stale snapshot.
        current_profile = self._agent_registry.get_agent(identity.agent_id)
        if not isinstance(current_profile, dict) or any(
            current_profile.get(field) != profile.get(field)
            for field in (
                "status", "agent_id", "role", "provider", "model",
                "adapter_version", "version", "runtime_routing_enabled",
                "effective_permissions_managed_elsewhere",
            )
        ):
            raise CouncilReviewerAdmissionBlocked(
                "The reviewer registry changed during admission; create a fresh review round."
            )

        try:
            consumed = self._ledger.consume_reviewer_oidc_identity(
                identity,
                run_binding,
                envelope,
                evidence,
                assignment_id=assignment.assignment_id,
                consumed_by=_SERVICE_ACTOR,
            )
        except Exception as exc:
            raise CouncilReviewerAdmissionBlocked(
                f"The one-time reviewer identity could not be consumed: {type(exc).__name__}."
            ) from None

        return {
            "schema_version": 1,
            "status": "admitted",
            "round_id": envelope.round_id,
            "envelope_sha256": envelope.sha256,
            "assignment_id": assignment.assignment_id,
            "role": identity.role,
            "agent_id": identity.agent_id,
            "registry_version": registry_version,
            "provider_id": provider_id,
            "model_id": model_id,
            "adapter_version": adapter_version,
            "workflow_run_id": identity.workflow_run_id,
            "workflow_run_attempt": identity.workflow_run_attempt,
            "run_evidence_sha256": run_binding.evidence_sha256,
            "admission_evidence_sha256": evidence.sha256,
            "oidc_jti_consumed": bool(consumed.get("token_jti_sha256")),
            "assignment_created": assignment_created,
            "task_packet_sha256": task_packet.sha256,
            "task_packet": task_packet.to_dict(),
            "task_contract_sha256": task_packet.task_contract_sha256,
            "task_input_sha256": task_packet.sha256,
            "vote_authorized": False,
            "model_execution_proven": False,
            "merge_authorized": False,
            "deployment_authorized": False,
        }

    def _ensure_assignment(
        self,
        *,
        envelope: CouncilReviewEnvelope,
        identity: Any,
        evidence: VerifiedCouncilReviewEvidence,
        registry_version: int,
        provider_id: str,
        model_id: str,
        adapter_version: str,
    ) -> tuple[CouncilReviewAssignment, bool, CouncilReviewTaskPacket]:
        """Create or re-read one deterministic role assignment and its exact source task."""
        now = _utc_timestamp(identity.verified_at, "OIDC verified_at")
        round_expiry = _utc_timestamp(envelope.expires_at, "round expires_at")
        expires = min(round_expiry, now + timedelta(seconds=_ADMISSION_TTL_SECONDS))
        if expires <= now:
            raise CouncilReviewerAdmissionBlocked("The review round has expired.")

        assignment_id = str(
            uuid.uuid5(
                _ASSIGNMENT_NAMESPACE,
                f"{envelope.round_id}:{identity.role}:{identity.run_id}",
            )
        )
        try:
            task_packet = build_council_review_task_packet(
                envelope,
                evidence,
                assignment_id=assignment_id,
                role=identity.role,
                agent_id=identity.agent_id,
                run_id=identity.run_id,
                correlation_id=identity.correlation_id,
                registry_version=registry_version,
                provider_id=provider_id,
                model_id=model_id,
                adapter_version=adapter_version,
            )
        except CouncilReviewTaskPacketError as exc:
            raise CouncilReviewerAdmissionBlocked(
                f"Complete source-bound reviewer task could not be constructed: {type(exc).__name__}."
            ) from None

        assignment = CouncilReviewAssignment(
            assignment_id=assignment_id,
            round_id=envelope.round_id,
            role=identity.role,
            agent_id=identity.agent_id,
            credential_id=identity.credential_id,
            run_id=identity.run_id,
            correlation_id=identity.correlation_id,
            registry_version=registry_version,
            provider_id=provider_id,
            model_id=model_id,
            adapter_version=adapter_version,
            task_contract_sha256=task_packet.task_contract_sha256,
            task_input_sha256=task_packet.sha256,
            read_only_scopes=_REQUIRED_SCOPES,
            assigned_at=now.isoformat(timespec="microseconds").replace("+00:00", "Z"),
            expires_at=expires.isoformat(timespec="microseconds").replace("+00:00", "Z"),
        )

        existing = next(
            (
                item
                for item in self._ledger.list_assignments(envelope.round_id)
                if item.get("role") == identity.role
            ),
            None,
        )
        created = False
        if existing is None:
            try:
                self._ledger.create_assignment(assignment, created_by=_SERVICE_ACTOR)
                created = True
            except CouncilReviewConflict:
                # A concurrent request may have inserted the deterministic assignment.
                existing = next(
                    (
                        item
                        for item in self._ledger.list_assignments(envelope.round_id)
                        if item.get("role") == identity.role
                    ),
                    None,
                )
                if existing is None:
                    raise CouncilReviewerAdmissionBlocked(
                        "A conflicting immutable assignment already exists for this reviewer role."
                    ) from None

        if existing is not None:
            expected = assignment.to_dict()
            comparable = {
                key: existing.get(key)
                for key in expected
                if key not in {"assigned_at", "expires_at"}
            }
            wanted = {
                key: value
                for key, value in expected.items()
                if key not in {"assigned_at", "expires_at"}
            }
            if comparable != wanted:
                raise CouncilReviewerAdmissionBlocked(
                    "An existing immutable reviewer assignment does not match the current identity or registry snapshot."
                )
            # Reconstruct from the persisted immutable timestamps after exact stable-field matching.
            assignment = CouncilReviewAssignment(
                **{
                    **expected,
                    "assigned_at": existing["assigned_at"],
                    "expires_at": existing["expires_at"],
                }
            )

        return assignment, created, task_packet
