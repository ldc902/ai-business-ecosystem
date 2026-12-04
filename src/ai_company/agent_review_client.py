from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import uuid
from typing import Any

from .agent_artifact_verifier import AgentArtifactVerificationError, LocalAgentArtifactVerifier
from .semantic_acceptance_assessor import LocalOllamaSemanticAssessor, SemanticAcceptanceError
from .validation_evidence_verifier import (
    LocalValidationEvidenceVerifier,
    ValidationEvidenceVerificationError,
)


_TOKEN_RE = re.compile(r"^aic_[A-Za-z0-9_-]{1,160}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_SHA1_RE = re.compile(r"^[0-9a-f]{40}$")
_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)
_PROPOSAL_TYPES = frozenset(
    {"implementation_plan", "patch_manifest", "test_report", "review_findings"}
)


class AgentReviewClientError(RuntimeError):
    """A reviewer inbox packet or independent evidence-gate review failed safely."""


def _safe_semantic_failure_detail(error: SemanticAcceptanceError) -> str:
    """Expose a bounded code-authored diagnostic, never raw model output or packet data."""
    diagnostic = " ".join(str(error).split())
    diagnostic = "".join(
        char for char in diagnostic if ord(char) >= 32 and ord(char) != 127
    )
    return diagnostic[:240] or "No safe diagnostic detail was available."


class AgentReviewClient:
    """Deterministic reviewer that fails closed when artifact bytes cannot be verified.

    This client is intentionally not an LLM. It reads only review packets addressed to the
    dedicated reviewer identity, verifies source/contract/message linkage, and records a
    blocked review when artifact provenance or semantic acceptance remains unverified. When
    explicitly configured with a local artifact verifier, it reads only the fixed run-scoped
    output files and checks byte hashes and source/message linkage. It cannot approve a run,
    execute tools or change run lifecycle status.
    """

    def __init__(
        self,
        http_client: Any,
        *,
        bearer_token: str,
        artifact_verifier: LocalAgentArtifactVerifier | None = None,
        semantic_assessor: LocalOllamaSemanticAssessor | None = None,
        validation_evidence_verifier: LocalValidationEvidenceVerifier | None = None,
        validation_run_id: str | None = None,
        target_run_id: str | None = None,
    ) -> None:
        if http_client is None or not all(
            callable(getattr(http_client, method, None)) for method in ("get", "post")
        ):
            raise TypeError("http_client must provide async get and post methods.")
        base_url = getattr(http_client, "base_url", None)
        host = getattr(base_url, "host", None)
        scheme = getattr(base_url, "scheme", None)
        if not isinstance(host, str) or scheme not in {"http", "https"}:
            raise ValueError("http_client must define an HTTP(S) base_url.")
        local_host = host.lower() == "localhost"
        try:
            local_host = local_host or ipaddress.ip_address(host).is_loopback
        except ValueError:
            pass
        if not local_host:
            raise ValueError("Agent review transport must target localhost or a loopback IP.")
        if (
            not isinstance(bearer_token, str)
            or not _TOKEN_RE.fullmatch(bearer_token)
            or any(ord(char) < 33 or ord(char) == 127 for char in bearer_token)
        ):
            raise ValueError("bearer_token must be a valid reviewer agent credential.")

        if artifact_verifier is not None and not isinstance(artifact_verifier, LocalAgentArtifactVerifier):
            raise TypeError("artifact_verifier must be a LocalAgentArtifactVerifier or None.")
        if semantic_assessor is not None and not isinstance(semantic_assessor, LocalOllamaSemanticAssessor):
            raise TypeError("semantic_assessor must be a LocalOllamaSemanticAssessor or None.")
        if validation_evidence_verifier is not None and not isinstance(
            validation_evidence_verifier, LocalValidationEvidenceVerifier
        ):
            raise TypeError(
                "validation_evidence_verifier must be a LocalValidationEvidenceVerifier or None."
            )
        if (validation_evidence_verifier is None) != (validation_run_id is None):
            raise ValueError(
                "validation_evidence_verifier and validation_run_id must be supplied together."
            )
        if validation_run_id is not None:
            try:
                if (
                    not isinstance(validation_run_id, str)
                    or str(uuid.UUID(validation_run_id)) != validation_run_id
                ):
                    raise ValueError
            except (ValueError, TypeError, AttributeError):
                raise ValueError("validation_run_id must be a canonical UUID.") from None
        if target_run_id is not None:
            try:
                if (
                    not isinstance(target_run_id, str)
                    or str(uuid.UUID(target_run_id)) != target_run_id
                ):
                    raise ValueError
            except (ValueError, TypeError, AttributeError):
                raise ValueError("target_run_id must be a canonical UUID.") from None

        self.http_client = http_client
        self._headers = {"Authorization": f"Bearer {bearer_token}"}
        self.artifact_verifier = artifact_verifier
        self.semantic_assessor = semantic_assessor
        self.validation_evidence_verifier = validation_evidence_verifier
        self.validation_run_id = validation_run_id
        self.target_run_id = target_run_id

    async def _post_json(
        self,
        path: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        response = await self.http_client.post(path, headers=self._headers, json=payload)
        response.raise_for_status()
        value = response.json()
        if not isinstance(value, dict):
            raise AgentReviewClientError("Local agent API returned an invalid review response.")
        return value

    @staticmethod
    def _validate_packet(packet: Any) -> tuple[str, str, str, dict[str, Any], dict[str, Any]]:
        if not isinstance(packet, dict):
            raise AgentReviewClientError("Review inbox contains a malformed packet.")
        run = packet.get("run")
        message = packet.get("task_result")
        if not isinstance(run, dict) or not isinstance(message, dict):
            raise AgentReviewClientError("Review packet is missing its run or task-result envelope.")

        run_id = run.get("run_id")
        correlation_id = run.get("correlation_id")
        assigned_agent_id = run.get("agent_id")
        if (
            not isinstance(run_id, str)
            or not run_id
            or not isinstance(correlation_id, str)
            or not correlation_id
            or not isinstance(assigned_agent_id, str)
            or not assigned_agent_id
            or assigned_agent_id == "reviewer"
        ):
            raise AgentReviewClientError("Review packet has an invalid source-bound run identity.")
        if run.get("status") != "awaiting_review":
            raise AgentReviewClientError("Only a run awaiting independent review can be reviewed.")
        if message.get("message_type") != "task_result":
            raise AgentReviewClientError("Review packet does not contain a task_result.")
        if (
            message.get("sender_agent_id") != assigned_agent_id
            or message.get("recipient_agent_id") != "reviewer"
            or message.get("correlation_id") != correlation_id
            or message.get("status") != "recorded"
        ):
            raise AgentReviewClientError("Task-result sender, recipient or correlation does not match the run.")
        if not isinstance(message.get("message_id"), str) or not message["message_id"]:
            raise AgentReviewClientError("Task-result message identifier is missing.")

        contract = run.get("task_contract")
        declared_hash = run.get("task_contract_sha256")
        source_sha = run.get("source_sha")
        source_branch = run.get("source_branch")
        if (
            not isinstance(contract, dict)
            or not isinstance(declared_hash, str)
            or not _SHA256_RE.fullmatch(declared_hash)
            or not isinstance(source_sha, str)
            or not _SHA1_RE.fullmatch(source_sha)
            or not isinstance(source_branch, str)
            or not source_branch
        ):
            raise AgentReviewClientError("Review packet has incomplete source or contract provenance.")
        try:
            canonical = json.dumps(
                contract,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
                allow_nan=False,
            )
        except (TypeError, ValueError):
            raise AgentReviewClientError("Task contract is not canonical JSON.") from None
        actual_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        if actual_hash != declared_hash:
            raise AgentReviewClientError("Task-contract SHA-256 verification failed.")
        if contract.get("source_sha") != source_sha or contract.get("source_branch") != source_branch:
            raise AgentReviewClientError("Task-contract source does not match the run snapshot.")

        result_payload = message.get("payload")
        if (
            not isinstance(result_payload, dict)
            or not isinstance(result_payload.get("summary"), str)
            or not isinstance(result_payload.get("artifact_refs"), list)
            or any(not isinstance(item, str) for item in result_payload["artifact_refs"])
        ):
            raise AgentReviewClientError("Task-result payload failed schema validation.")
        return run_id, correlation_id, assigned_agent_id, contract, message

    @staticmethod
    def _validate_proposal_validations(
        packet: dict[str, Any],
        *,
        run: dict[str, Any],
    ) -> list[dict[str, Any]]:
        """Validate metadata-only proposal reports against the exact reviewed run."""
        value = packet.get("proposal_validations", [])
        if not isinstance(value, list) or len(value) > 4:
            raise AgentReviewClientError("Review packet exceeds the four-proposal review capacity.")

        validated: list[dict[str, Any]] = []
        seen: set[str] = set()
        for item in value:
            if not isinstance(item, dict):
                raise AgentReviewClientError("Review packet contains a malformed proposal-validation entry.")
            metadata = item.get("proposal")
            report = item.get("validation")
            if not isinstance(metadata, dict) or not isinstance(report, dict):
                raise AgentReviewClientError("Proposal-validation entry is missing metadata or its report.")

            proposal_id = metadata.get("proposal_id")
            proposal_type = metadata.get("proposal_type")
            if (
                not isinstance(proposal_id, str)
                or not _UUID_RE.fullmatch(proposal_id)
                or str(uuid.UUID(proposal_id)) != proposal_id
                or proposal_id in seen
                or not isinstance(proposal_type, str)
                or proposal_type not in _PROPOSAL_TYPES
                or metadata.get("run_id") != run.get("run_id")
                or metadata.get("agent_id") != run.get("agent_id")
                or metadata.get("source_branch") != run.get("source_branch")
                or metadata.get("source_sha") != run.get("source_sha")
                or metadata.get("task_contract_sha256") != run.get("task_contract_sha256")
                or "proposal" in metadata
                or "content" in metadata
            ):
                raise AgentReviewClientError("Proposal metadata does not match the reviewed run.")

            if (
                report.get("proposal_id") != proposal_id
                or report.get("run_id") != run.get("run_id")
                or report.get("proposal_type") != proposal_type
                or report.get("source_branch") != run.get("source_branch")
                or report.get("source_sha") != run.get("source_sha")
                or report.get("task_contract_sha256") != run.get("task_contract_sha256")
                or not isinstance(report.get("status"), str)
                or report.get("status") not in {"structurally_valid", "rejected"}
                or report.get("owner_approval_required") is not True
                or report.get("execution_authorized") is not False
                or report.get("patch_application_enabled") is not False
            ):
                raise AgentReviewClientError("Proposal validation report is not source-bound or fail-closed.")

            report_findings = report.get("findings")
            if (
                not isinstance(report_findings, list)
                or not 1 <= len(report_findings) <= 5
                or any(
                    not isinstance(finding, str)
                    or not finding.strip()
                    or len(finding) > 160
                    or any(ord(char) < 32 or ord(char) == 127 for char in finding)
                    for finding in report_findings
                )
            ):
                raise AgentReviewClientError("Proposal validation findings failed bounded-text validation.")

            seen.add(proposal_id)
            validated.append(
                {
                    "proposal_id": proposal_id,
                    "proposal_type": proposal_type,
                    "status": report["status"],
                    "findings": list(report_findings),
                }
            )
        return validated

    @staticmethod
    def _validate_patch_bundle_validations(
        packet: dict[str, Any],
        *,
        run: dict[str, Any],
    ) -> list[dict[str, Any]]:
        """Validate metadata-only patch-bundle reports against the exact reviewed run."""
        value = packet.get("patch_bundle_validations", [])
        if not isinstance(value, list) or len(value) > 4:
            raise AgentReviewClientError("Review packet exceeds the four-patch-bundle capacity.")

        validated: list[dict[str, Any]] = []
        seen: set[str] = set()
        for item in value:
            if not isinstance(item, dict):
                raise AgentReviewClientError("Review packet contains a malformed patch-bundle entry.")
            metadata = item.get("patch_bundle")
            report = item.get("validation")
            if not isinstance(metadata, dict) or not isinstance(report, dict):
                raise AgentReviewClientError("Patch-bundle entry is missing metadata or its report.")

            bundle_id = metadata.get("patch_bundle_id")
            manifest_id = metadata.get("manifest_proposal_id")
            if (
                not isinstance(bundle_id, str)
                or not _UUID_RE.fullmatch(bundle_id)
                or str(uuid.UUID(bundle_id)) != bundle_id
                or bundle_id in seen
                or not isinstance(manifest_id, str)
                or not _UUID_RE.fullmatch(manifest_id)
                or str(uuid.UUID(manifest_id)) != manifest_id
                or metadata.get("run_id") != run.get("run_id")
                or metadata.get("agent_id") != run.get("agent_id")
                or metadata.get("source_branch") != run.get("source_branch")
                or metadata.get("source_sha") != run.get("source_sha")
                or metadata.get("task_contract_sha256") != run.get("task_contract_sha256")
                or metadata.get("schema_version") != 1
                or metadata.get("key_version") != 1
                or metadata.get("created_by") != run.get("agent_id")
                or "patch_bundle" in metadata
                or "content" in metadata
                or not isinstance(metadata.get("encrypted_size_bytes"), int)
                or isinstance(metadata.get("encrypted_size_bytes"), bool)
                or not 17 <= metadata.get("encrypted_size_bytes", 0) <= 1_000_016
            ):
                raise AgentReviewClientError("Patch-bundle metadata does not match the reviewed run.")

            if (
                report.get("patch_bundle_id") != bundle_id
                or report.get("run_id") != run.get("run_id")
                or report.get("manifest_proposal_id") != manifest_id
                or report.get("source_branch") != run.get("source_branch")
                or report.get("source_sha") != run.get("source_sha")
                or report.get("task_contract_sha256") != run.get("task_contract_sha256")
                or not isinstance(report.get("status"), str)
                or report.get("status") not in {"structurally_valid", "rejected"}
                or report.get("owner_approval_required") is not True
                or report.get("execution_authorized") is not False
                or report.get("patch_application_enabled") is not False
                or "patch_bundle" in report
                or "content" in report
            ):
                raise AgentReviewClientError(
                    "Patch-bundle validation report is not source-bound or fail-closed."
                )

            report_findings = report.get("findings")
            if (
                not isinstance(report_findings, list)
                or not 1 <= len(report_findings) <= 5
                or any(
                    not isinstance(finding, str)
                    or not finding.strip()
                    or len(finding) > 160
                    or any(ord(char) < 32 or ord(char) == 127 for char in finding)
                    for finding in report_findings
                )
            ):
                raise AgentReviewClientError(
                    "Patch-bundle validation findings failed bounded-text validation."
                )

            seen.add(bundle_id)
            validated.append(
                {
                    "patch_bundle_id": bundle_id,
                    "manifest_proposal_id": manifest_id,
                    "status": report["status"],
                    "findings": list(report_findings),
                }
            )
        return validated

    async def process_once(self) -> dict[str, Any] | None:
        """Review one task result; never turn byte-integrity checks into semantic approval."""
        inbox_payload: dict[str, Any] = {"limit": 100 if self.target_run_id else 1}
        if self.target_run_id is not None:
            inbox_payload["run_id"] = self.target_run_id
        inbox = await self._post_json("/v1/agent/reviews/inbox", inbox_payload)
        if inbox.get("agent_id") != "reviewer":
            raise AgentReviewClientError("Review inbox did not authenticate as the reviewer identity.")
        packets = inbox.get("reviews")
        if not isinstance(packets, list):
            raise AgentReviewClientError("Review inbox returned an invalid packet list.")
        if not packets:
            return None

        packet = packets[0]
        run_id, correlation_id, assigned_agent_id, contract, message = self._validate_packet(packet)
        run = packet["run"]
        summary = message["payload"]["summary"]
        artifact_refs = message["payload"]["artifact_refs"]
        proposal_validations = self._validate_proposal_validations(packet, run=run)
        patch_bundle_validations = self._validate_patch_bundle_validations(
            packet, run=run
        )

        artifact_bytes_verified = False
        if self.artifact_verifier is None:
            findings = [
                "No local artifact verifier is configured; reference identifiers alone are not verification.",
                "Acceptance criteria cannot be confirmed without inspectable, source-bound evidence.",
            ]
            if not artifact_refs:
                findings.append("The task result contains no artifact references.")
        else:
            try:
                verified = self.artifact_verifier.verify(run=run, message=message)
            except AgentArtifactVerificationError as exc:
                findings = [f"Artifact integrity verification failed: {exc}"]
                if not artifact_refs:
                    findings.append("The task result contains no artifact references.")
            else:
                artifact_bytes_verified = True
                findings = [
                    f"Artifact bytes verified: {verified.relative_path} ({verified.size_bytes} bytes, SHA-256 {verified.sha256}).",
                    "The canonical manifest matches the immutable run identity, provider/model snapshot, source branch/SHA and task-contract digest.",
                    "The result bytes match both the content-addressed task-result reference and the authenticated task-result summary.",
                    "Byte integrity and provenance consistency do not prove semantic correctness or completion of the acceptance criteria.",
                ]

        semantic_assessment_status = "not_run"
        semantic_criteria_assessed = 0
        semantic_model_name: str | None = None
        if artifact_bytes_verified:
            if self.semantic_assessor is None:
                semantic_assessment_status = "not_configured"
                findings.extend(
                    f"Criterion {index} [not_assessed]: configure a distinct local semantic-review model to assess this criterion."
                    for index, _criterion in enumerate(contract.get("acceptance_criteria", []), start=1)
                )
            else:
                try:
                    semantic_assessment = await self.semantic_assessor.assess(
                        run=run,
                        task_contract=contract,
                        artifact=verified,
                    )
                except SemanticAcceptanceError as exc:
                    semantic_assessment_status = "failed"
                    diagnostic = _safe_semantic_failure_detail(exc)
                    findings.append(
                        "Semantic acceptance assessment failed safely "
                        f"({type(exc).__name__}: {diagnostic}); no criterion is considered satisfied."
                    )
                else:
                    semantic_assessment_status = "completed"
                    semantic_criteria_assessed = len(semantic_assessment.assessments)
                    semantic_model_name = semantic_assessment.model_name
                    for assessment in semantic_assessment.assessments:
                        short_excerpt = assessment.evidence_excerpt[:200]
                        excerpt = (
                            f' Quoted artifact excerpt: "{short_excerpt}".'
                            if short_excerpt
                            else " No relevant artifact excerpt was found."
                        )
                        findings.append(
                            f"Criterion {assessment.criterion_index} [{assessment.status}] "
                            f"(semantic model {semantic_model_name[:48]}): "
                            f"{assessment.reason[:240]}{excerpt} "
                            "Advisory only; not independent test execution or approval."
                        )
        elif self.semantic_assessor is not None:
            semantic_assessment_status = "skipped_unverified_artifact"
            findings.append(
                "Semantic assessment was skipped because artifact bytes and source provenance did not verify."
            )

        validation_evidence_status = "not_supplied"
        validation_evidence_test_count: int | None = None
        validation_evidence_passed_count: int | None = None
        validation_evidence_failure_count: int | None = None
        validation_evidence_error_count: int | None = None
        validation_evidence_skipped_count: int | None = None
        validation_evidence_source_branch: str | None = None
        validation_evidence_source_sha: str | None = None
        if self.validation_evidence_verifier is not None and self.validation_run_id is not None:
            try:
                validation_evidence = self.validation_evidence_verifier.verify(
                    self.validation_run_id
                )
            except ValidationEvidenceVerificationError as exc:
                validation_evidence_status = "verification_failed"
                findings.append(
                    "Operator-supplied validation evidence could not be verified "
                    f"({str(exc)[:180]}); it was not used as test evidence."
                )
            else:
                validation_evidence_source_branch = validation_evidence.source_branch
                validation_evidence_source_sha = validation_evidence.source_sha
                if (
                    validation_evidence.source_branch != run["source_branch"]
                    or validation_evidence.source_sha != run["source_sha"]
                ):
                    validation_evidence_status = "source_mismatch"
                    findings.append(
                        "Operator-supplied validation evidence was locally consistent but did not "
                        "match the reviewed run's exact source branch and commit SHA; it was not "
                        "used as supplementary test evidence."
                    )
                else:
                    validation_evidence_status = f"matched_{validation_evidence.evidence_status}"
                    validation_evidence_test_count = validation_evidence.test_count
                    validation_evidence_passed_count = validation_evidence.passed_count
                    validation_evidence_failure_count = validation_evidence.failure_count
                    validation_evidence_error_count = validation_evidence.error_count
                    validation_evidence_skipped_count = validation_evidence.skipped_count
                    if validation_evidence.test_count is None:
                        test_summary = "no valid JUnit test counts were available"
                    else:
                        test_summary = (
                            f"{validation_evidence.test_count} tests, "
                            f"{validation_evidence.passed_count} passed, "
                            f"{validation_evidence.failure_count} failed, "
                            f"{validation_evidence.error_count} errors, "
                            f"{validation_evidence.skipped_count} skipped"
                        )
                    findings.append(
                        "Operator-supplied validation evidence matched the reviewed run's exact "
                        f"source ({validation_evidence.source_branch} @ {validation_evidence.source_sha}); "
                        f"verification={validation_evidence.verification_status}, "
                        f"recorded_test_status={validation_evidence.evidence_status}, {test_summary}. "
                        "Supplementary context only: the unsigned local bundle cannot prove who "
                        "created it or that pytest actually executed, and it cannot establish "
                        "semantic correctness, acceptance, or owner approval."
                    )

        for proposal in proposal_validations:
            detail = ", ".join(proposal["findings"])
            findings.append(
                f"Encrypted proposal {proposal['proposal_id']} ({proposal['proposal_type']}) "
                f"passed structural status={proposal['status']}; findings: {detail}. "
                "This is metadata/schema validation only, not semantic review, patch verification, "
                "execution evidence, owner approval or execution authorization."
            )

        for bundle in patch_bundle_validations:
            detail = ", ".join(bundle["findings"])
            findings.append(
                f"Encrypted patch bundle {bundle['patch_bundle_id']} linked to manifest "
                f"{bundle['manifest_proposal_id']} has structural status={bundle['status']}; "
                f"findings: {detail}. patch content was not materialized or executed, and this "
                "report is not owner approval or execution authorization."
            )

        if summary.lstrip().upper().startswith("SIMULATED:"):
            findings.insert(
                0,
                "The submitted result is explicitly marked SIMULATED and is not evidence of real model execution or completed implementation.",
            )

        review = await self._post_json(
            "/v1/agent/messages",
            {
                "recipient_agent_id": assigned_agent_id,
                "message_type": "review_result",
                "correlation_id": correlation_id,
                "payload": {
                    "verdict": "blocked",
                    "findings": findings,
                },
                "idempotency_key": (
                    f"evidence-review-{run_id}-v3-validation-{self.validation_run_id}"
                    if self.validation_run_id is not None
                    else f"evidence-review-{run_id}-v3-patch-bundle"
                ),
            },
        )
        if (
            review.get("message_type") != "review_result"
            or review.get("linked_run_id") != run_id
            or review.get("sender_agent_id") != "reviewer"
            or review.get("recipient_agent_id") != assigned_agent_id
        ):
            raise AgentReviewClientError("Blocked review result was not linked to its source-bound run.")

        acknowledged = await self._post_json(
            f"/v1/agent/messages/{message['message_id']}/acknowledge"
        )
        if acknowledged.get("status") != "acknowledged":
            raise AgentReviewClientError("The reviewed task-result message was not acknowledged.")

        return {
            "run_id": run_id,
            "review_message_id": review.get("message_id"),
            "source_message_id": message["message_id"],
            "verdict": "blocked",
            "findings_count": len(findings),
            "artifact_reference_count": len(artifact_refs),
            "artifact_bytes_verified": artifact_bytes_verified,
            "semantic_assessment_status": semantic_assessment_status,
            "semantic_criteria_assessed": semantic_criteria_assessed,
            "semantic_model_name": semantic_model_name,
            "validation_evidence_status": validation_evidence_status,
            "validation_evidence_test_count": validation_evidence_test_count,
            "validation_evidence_passed_count": validation_evidence_passed_count,
            "validation_evidence_failure_count": validation_evidence_failure_count,
            "validation_evidence_error_count": validation_evidence_error_count,
            "validation_evidence_skipped_count": validation_evidence_skipped_count,
            "validation_evidence_source_branch": validation_evidence_source_branch,
            "validation_evidence_source_sha": validation_evidence_source_sha,
            "acceptance_criteria_count": len(contract.get("acceptance_criteria", [])),
            "proposal_count": len(proposal_validations),
            "proposal_structurally_valid_count": sum(
                item["status"] == "structurally_valid" for item in proposal_validations
            ),
            "proposal_rejected_count": sum(
                item["status"] == "rejected" for item in proposal_validations
            ),
            "patch_bundle_count": len(patch_bundle_validations),
            "patch_bundle_structurally_valid_count": sum(
                item["status"] == "structurally_valid"
                for item in patch_bundle_validations
            ),
            "patch_bundle_rejected_count": sum(
                item["status"] == "rejected" for item in patch_bundle_validations
            ),
            "run_status_changed": False,
            "approval_enabled": False,
            "code_execution_enabled": False,
        }
