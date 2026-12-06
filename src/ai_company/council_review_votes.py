from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping
from typing import Any

from .agent_registry import AgentRegistry
from .council_review_envelope import CouncilReviewEnvelopeError, canonical_json_bytes, envelope_from_dict
from .council_review_evidence import VerifiedCouncilReviewEvidence
from .council_review_execution import (
    CouncilExecutionReceiptError,
    CouncilExecutionReceiptVerifier,
    SignedCouncilExecutionReceipt,
)
from .council_review_ledger import (
    AuthenticatedReviewerContext,
    CouncilFinding,
    CouncilReviewLedger,
    CouncilReviewLedgerError,
    CouncilReviewNotFound,
)
from .council_reviewer_admission import _assert_freshness
from .github_actions_oidc import GitHubActionsOIDCVerifier, VerifiedReviewerWorkflowIdentity
from .github_actions_reviewer_run import (
    GitHubActionsReviewerRunVerifier,
    VerifiedReviewerRunPRBinding,
)
from .privacy import ProviderDataPolicyError, require_provider_safe_texts


class CouncilReviewVoteSubmissionError(RuntimeError):
    """A source-bound Council vote could not be authenticated or persisted."""


def _reject_duplicate_json_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise CouncilReviewVoteSubmissionError("Review output contains duplicate JSON object keys.")
        result[key] = value
    return result


def _reject_json_constant(value: str) -> None:
    raise CouncilReviewVoteSubmissionError(f"Review output contains a non-finite JSON value: {value}.")


def _bounded_output_text(value: Any, *, field: str, maximum: int) -> str:
    if (
        not isinstance(value, str)
        or not value
        or value != value.strip()
        or len(value) > maximum
        or any(ord(char) < 32 and char not in "\t\n" for char in value)
        or any(ord(char) == 127 for char in value)
    ):
        raise CouncilReviewVoteSubmissionError(f"Review output {field} is malformed or exceeds its limit.")
    return value


def _parse_review_output(value: str) -> tuple[str, list[CouncilFinding], list[str]]:
    """Validate the exact JSON contract advertised in CouncilReviewTaskPacket v1."""
    if not isinstance(value, str) or not value:
        raise CouncilReviewVoteSubmissionError("Review output must be non-empty UTF-8 JSON text.")
    try:
        raw = value.encode("utf-8", "strict")
    except UnicodeEncodeError:
        raise CouncilReviewVoteSubmissionError("Review output contains invalid Unicode.") from None
    if len(raw) > 65_536:
        raise CouncilReviewVoteSubmissionError("Review output exceeds the 64 KiB limit.")
    try:
        document = json.loads(
            raw.decode("utf-8", "strict"),
            object_pairs_hook=_reject_duplicate_json_keys,
            parse_constant=_reject_json_constant,
        )
    except CouncilReviewVoteSubmissionError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError, RecursionError):
        raise CouncilReviewVoteSubmissionError("Review output is not valid strict JSON.") from None

    expected_fields = {"outcome", "summary", "findings", "limitations"}
    if not isinstance(document, dict) or set(document) != expected_fields:
        raise CouncilReviewVoteSubmissionError(
            "Review output must contain exactly outcome, summary, findings and limitations."
        )
    outcome = document.get("outcome")
    if not isinstance(outcome, str) or outcome not in {"approve", "changes_requested", "blocked"}:
        raise CouncilReviewVoteSubmissionError("Review output outcome is unsupported.")
    summary = _bounded_output_text(document.get("summary"), field="summary", maximum=1200)

    raw_limitations = document.get("limitations")
    if not isinstance(raw_limitations, list) or len(raw_limitations) > 10:
        raise CouncilReviewVoteSubmissionError("Review output limitations must contain at most 10 items.")
    limitations = [
        _bounded_output_text(item, field="limitation", maximum=200)
        for item in raw_limitations
    ]
    summary_description = summary
    if limitations:
        summary_description += "; Limitations: " + " | ".join(limitations)
    if len(summary_description) > 2_000:
        raise CouncilReviewVoteSubmissionError("Review summary and limitations exceed the ledger limit.")

    raw_findings = document.get("findings")
    if not isinstance(raw_findings, list) or len(raw_findings) > 49:
        raise CouncilReviewVoteSubmissionError("Review output findings must be a list of at most 49 items.")
    allowed_finding_fields = {
        "severity", "path", "line_start", "line_end", "evidence", "recommendation"
    }
    findings: list[CouncilFinding] = []
    safe_texts = [summary, *limitations]
    for index, item in enumerate(raw_findings, start=1):
        if not isinstance(item, dict) or set(item) != allowed_finding_fields:
            raise CouncilReviewVoteSubmissionError(
                "Each review finding must contain exactly severity, path, line_start, line_end, evidence and recommendation."
            )
        severity = item.get("severity")
        if not isinstance(severity, str) or severity not in {"critical", "high", "medium", "low", "info"}:
            raise CouncilReviewVoteSubmissionError("A review finding has an unsupported severity.")
        path_value = item.get("path")
        if path_value is not None and not isinstance(path_value, str):
            raise CouncilReviewVoteSubmissionError("A review finding path must be a string or null.")
        line_start = item.get("line_start")
        line_end = item.get("line_end")
        for name, line in (("line_start", line_start), ("line_end", line_end)):
            if line is not None and (
                isinstance(line, bool) or not isinstance(line, int) or line < 1
            ):
                raise CouncilReviewVoteSubmissionError(f"A review finding {name} must be a positive integer or null.")
        evidence = _bounded_output_text(item.get("evidence"), field="finding evidence", maximum=1200)
        recommendation = _bounded_output_text(
            item.get("recommendation"), field="finding recommendation", maximum=500
        )
        safe_texts.extend((evidence, recommendation))
        description = f"Evidence: {evidence}; Recommendation: {recommendation}"
        if len(description) > 2_000:
            raise CouncilReviewVoteSubmissionError("A review finding exceeds the Council ledger description limit.")
        finding_digest = hashlib.sha256(canonical_json_bytes(item)).hexdigest()[:12]
        title = recommendation[:200]
        try:
            findings.append(
                CouncilFinding(
                    finding_id=f"finding-{index}-{finding_digest}",
                    severity=severity,
                    title=title,
                    description=description,
                    path=path_value,
                    line_start=line_start,
                    line_end=line_end,
                )
            )
        except (CouncilReviewLedgerError, TypeError):
            raise CouncilReviewVoteSubmissionError("A review finding failed schema validation.") from None

    try:
        require_provider_safe_texts(safe_texts)
    except ProviderDataPolicyError:
        raise CouncilReviewVoteSubmissionError(
            "Review output contains text that is not safe to persist in the Council ledger."
        ) from None

    summary_digest = hashlib.sha256(summary_description.encode("utf-8")).hexdigest()[:12]
    findings.insert(
        0,
        CouncilFinding(
            finding_id=f"review-summary-{summary_digest}",
            severity="info",
            title="Reviewer summary",
            description=summary_description,
        ),
    )
    return outcome, findings, []


class CouncilReviewVoteSubmissionService:
    """Derive a vote identity from an already-admitted OIDC token and exact assignment.

    The same short-lived GitHub Actions token is verified again at vote time. Its
    immutable JTI must already have been consumed by the admission service for the
    exact assignment. The caller never supplies role, agent, provider, model,
    credential, run or correlation identity fields.
    """

    def __init__(
        self,
        *,
        ledger: CouncilReviewLedger,
        agent_registry: AgentRegistry,
        oidc_verifier: GitHubActionsOIDCVerifier,
        run_verifier: GitHubActionsReviewerRunVerifier,
        evidence_loader: Callable[[Any], VerifiedCouncilReviewEvidence],
        receipt_verifier: CouncilExecutionReceiptVerifier,
    ) -> None:
        if not isinstance(ledger, CouncilReviewLedger):
            raise TypeError("ledger must be a CouncilReviewLedger.")
        if not isinstance(agent_registry, AgentRegistry):
            raise TypeError("agent_registry must be an AgentRegistry.")
        if ledger.database_path != agent_registry.database_path:
            raise ValueError("Council ledger and agent registry must share one SQLite database.")
        if not callable(getattr(oidc_verifier, "verify", None)):
            raise TypeError("oidc_verifier must expose a trusted verify method.")
        if not callable(getattr(run_verifier, "verify", None)):
            raise TypeError("run_verifier must expose a trusted verify method.")
        if not callable(evidence_loader):
            raise TypeError("evidence_loader must be a trusted callable.")
        if not isinstance(receipt_verifier, CouncilExecutionReceiptVerifier):
            raise TypeError("receipt_verifier must be a CouncilExecutionReceiptVerifier.")
        self.ledger = ledger
        self.agent_registry = agent_registry
        self.oidc_verifier = oidc_verifier
        self.run_verifier = run_verifier
        self.evidence_loader = evidence_loader
        self.receipt_verifier = receipt_verifier

    def submit(
        self,
        round_id: str,
        *,
        token: str,
        signed_receipt_document: Mapping[str, Any],
        review_output: str,
    ) -> dict[str, Any]:
        try:
            review_round = self.ledger.get_round(round_id)
            envelope = envelope_from_dict(review_round["envelope"])
            status = self.ledger.get_round_status(round_id)
        except (CouncilReviewLedgerError, CouncilReviewEnvelopeError, KeyError, TypeError):
            raise CouncilReviewVoteSubmissionError("The immutable review round is unavailable.") from None
        if status != "awaiting_votes":
            raise CouncilReviewVoteSubmissionError("The review round is not accepting reviewer votes.")
        if not isinstance(token, str) or not token or len(token) > 32_768 or not token.isascii():
            raise CouncilReviewVoteSubmissionError("A bounded GitHub Actions identity token is required.")

        try:
            identity = self.oidc_verifier.verify(
                token,
                expected_pull_request_number=envelope.pull_request_number,
                expected_head_ref=envelope.head_ref,
                expected_base_ref=envelope.base_ref,
            )
            if not isinstance(identity, VerifiedReviewerWorkflowIdentity):
                raise TypeError("The OIDC verifier returned an untrusted identity type.")
            run_binding = self.run_verifier.verify(identity, envelope)
            if not isinstance(run_binding, VerifiedReviewerRunPRBinding):
                raise TypeError("The workflow run verifier returned an untrusted binding type.")
            evidence = self.evidence_loader(envelope)
            if not isinstance(evidence, VerifiedCouncilReviewEvidence):
                raise TypeError("The evidence loader returned an unsupported evidence type.")
            evidence.assert_matches(envelope)
            _assert_freshness(identity, run_binding, evidence)
        except Exception:
            raise CouncilReviewVoteSubmissionError(
                "GitHub OIDC identity, live workflow run, or fresh source/check/policy evidence could not be verified."
            ) from None

        try:
            assignment = self.ledger.get_assignment_by_run_id(identity.run_id)
            admitted = self.ledger.get_consumed_reviewer_oidc_identity(identity.token_jti_sha256)
        except CouncilReviewNotFound:
            raise CouncilReviewVoteSubmissionError(
                "The workflow identity has not completed admission for a Council assignment."
            ) from None
        if (
            assignment is None
            or assignment.get("round_id") != round_id
            or admitted.get("round_id") != round_id
            or admitted.get("assignment_id") != assignment.get("assignment_id")
            or admitted.get("token_jti_sha256") != identity.token_jti_sha256
            or admitted.get("claims_sha256") != identity.claims_sha256
            or admitted.get("workflow_run_id") != identity.workflow_run_id
            or admitted.get("workflow_run_attempt") != identity.workflow_run_attempt
            or admitted.get("repository_id") != identity.repository_id
            or admitted.get("repository_full_name") != identity.repository_full_name
            or admitted.get("pull_request_number") != identity.pull_request_number
            or admitted.get("base_ref") != identity.base_ref
            or admitted.get("base_sha") != envelope.base_sha
            or admitted.get("head_ref") != identity.head_ref
            or admitted.get("head_sha") != envelope.head_sha
            or admitted.get("caller_sha") != identity.caller_sha
            or admitted.get("workflow_sha") != identity.workflow_sha
            or admitted.get("caller_workflow_ref") != identity.caller_workflow_ref
            or admitted.get("job_workflow_ref") != identity.job_workflow_ref
            or admitted.get("run_evidence_sha256") != run_binding.evidence_sha256
            or admitted.get("source_evidence_sha256") != evidence.source_evidence_sha256
            or admitted.get("check_inventory_sha256") != evidence.check_inventory_sha256
            or admitted.get("policy_evidence_sha256") != evidence.policy_evidence_sha256
            or admitted.get("admission_evidence_sha256") != evidence.sha256
            or admitted.get("ci_run_id") != evidence.ci_run_id
            or admitted.get("ci_run_attempt") != evidence.ci_run_attempt
            or admitted.get("codeql_run_id") != evidence.codeql_run_id
            or admitted.get("codeql_run_attempt") != evidence.codeql_run_attempt
            or admitted.get("ruleset_id") != evidence.ruleset_id
            or admitted.get("ruleset_updated_at") != evidence.ruleset_updated_at
            or admitted.get("deployment_inventory_complete") != 1
            or admitted.get("candidate_head_deployment_ids_json")
                != canonical_json_bytes(list(evidence.candidate_head_deployment_ids)).decode("utf-8")
            or run_binding.repository_full_name.casefold() != envelope.repository_full_name.casefold()
            or run_binding.pull_request_number != envelope.pull_request_number
            or run_binding.workflow_run_id != identity.workflow_run_id
            or run_binding.workflow_run_attempt != identity.workflow_run_attempt
            or run_binding.event != "pull_request"
            or run_binding.status != "in_progress"
            or run_binding.base_ref != envelope.base_ref
            or run_binding.base_sha != envelope.base_sha
            or run_binding.head_ref != envelope.head_ref
            or run_binding.head_sha != envelope.head_sha
            or run_binding.envelope_sha256 != envelope.sha256
            or run_binding.caller_sha != identity.caller_sha
            or identity.agent_id != assignment.get("agent_id")
            or identity.role != assignment.get("role")
            or identity.credential_id != assignment.get("credential_id")
            or identity.correlation_id != assignment.get("correlation_id")
        ):
            raise CouncilReviewVoteSubmissionError(
                "The verified workflow identity does not match its immutable admission and assignment records."
            )

        if any(
            vote.get("assignment_id") == assignment.get("assignment_id")
            for vote in self.ledger.list_votes(round_id)
        ):
            raise CouncilReviewVoteSubmissionError("This immutable reviewer assignment has already voted.")

        profile = self.agent_registry.get_agent(assignment["agent_id"])
        if (
            not isinstance(profile, dict)
            or profile.get("status") != "enabled"
            or profile.get("agent_id") != assignment.get("agent_id")
            or profile.get("role") != assignment.get("role")
            or profile.get("version") != assignment.get("registry_version")
            or profile.get("provider") != assignment.get("provider_id")
            or profile.get("model") != assignment.get("model_id")
            or profile.get("adapter_version") != assignment.get("adapter_version")
            or profile.get("runtime_routing_enabled") is not False
            or profile.get("effective_permissions_managed_elsewhere") is not True
        ):
            raise CouncilReviewVoteSubmissionError(
                "The owner-managed reviewer registry no longer matches the admitted assignment."
            )

        try:
            signed = SignedCouncilExecutionReceipt.from_dict(dict(signed_receipt_document))
        except (CouncilExecutionReceiptError, TypeError, ValueError):
            raise CouncilReviewVoteSubmissionError("The signed provider execution receipt is malformed.") from None
        payload = signed.payload
        if (
            payload.get("round_id") != round_id
            or payload.get("assignment_id") != assignment.get("assignment_id")
            or payload.get("run_id") != identity.run_id
            or payload.get("role") != identity.role
            or payload.get("provider_id") != assignment.get("provider_id")
            or payload.get("model_id") != assignment.get("model_id")
            or payload.get("adapter_version") != assignment.get("adapter_version")
            or payload.get("source_sha") != envelope.head_sha
        ):
            raise CouncilReviewVoteSubmissionError(
                "The signed execution receipt does not match this admitted reviewer assignment."
            )
        try:
            output_digest = hashlib.sha256(review_output.encode("utf-8", "strict")).hexdigest()
        except (AttributeError, UnicodeEncodeError):
            raise CouncilReviewVoteSubmissionError("Review output is not valid UTF-8 text.") from None
        if output_digest != payload.get("output_sha256"):
            raise CouncilReviewVoteSubmissionError(
                "Review output does not match the output digest in its signed execution receipt."
            )
        outcome, findings, artifacts = _parse_review_output(review_output)

        try:
            verified_receipt = self.receipt_verifier.verify_and_record(signed)
            reviewer_identity = AuthenticatedReviewerContext(
                agent_id=identity.agent_id,
                role=identity.role,
                credential_id=identity.credential_id,
                run_id=identity.run_id,
                correlation_id=identity.correlation_id,
                registry_version=assignment["registry_version"],
                provider_id=assignment["provider_id"],
                model_id=assignment["model_id"],
                adapter_version=assignment["adapter_version"],
            )
            vote = self.ledger.record_vote(
                round_id,
                identity=reviewer_identity,
                outcome=outcome,
                findings=findings,
                artifact_sha256s=artifacts,
                execution_receipt_id=verified_receipt["receipt_id"],
                submitted_by=f"gha-{identity.workflow_run_id}-{identity.workflow_run_attempt}-{identity.role}",
            )
        except Exception:
            raise CouncilReviewVoteSubmissionError(
                "The verified reviewer receipt or vote could not be committed to the immutable Council ledger."
            ) from None
        # Persist the deterministic round decision as soon as the immutable ledger
        # reaches a terminal state. The final decision rechecks the same fresh evidence,
        # all three consumed role identities and each signed receipt record. A failure
        # here never rolls back or misreports the already-persisted vote.
        round_status = self.ledger.get_round_status(round_id)
        decision = None
        decision_persisted = False
        decision_persistence_failed = False
        if round_status in {
            "ready_for_evaluation",
            "blocked",
            "changes_requested",
            "stale",
            "expired",
        }:
            try:
                decision = self.ledger.record_decision(
                    round_id,
                    envelope=envelope,
                    evidence=evidence,
                    decided_by="council-decision-service",
                )
                decision_persisted = True
                round_status = decision["decision"]
            except Exception:
                decision_persistence_failed = True

        return {
            "round_id": round_id,
            "vote_id": vote["vote_id"],
            "role": vote["role"],
            "outcome": vote["outcome"],
            "findings_sha256": vote["findings_sha256"],
            "receipt_id": vote["receipt_id"],
            "recorded_at": vote["created_at"],
            "round_status": round_status,
            "decision_persisted": decision_persisted,
            "decision_persistence_failed": decision_persistence_failed,
            "decision": None if decision is None else decision["decision"],
            "decision_reasons": [] if decision is None else decision["reasons"],
            "decision_sha256": None if decision is None else decision["decision_sha256"],
        }
