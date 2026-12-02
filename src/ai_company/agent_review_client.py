from __future__ import annotations

import hashlib
import ipaddress
import json
import re
from typing import Any

from .criterion_evidence import (
    CriterionEvidenceError,
    assess_criterion_evidence,
    format_criterion_findings,
)


_TOKEN_RE = re.compile(r"^aic_[A-Za-z0-9_-]{1,160}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_SHA1_RE = re.compile(r"^[0-9a-f]{40}$")


class AgentReviewClientError(RuntimeError):
    """A reviewer inbox packet or independent evidence-gate review failed safely."""


class AgentReviewClient:
    """Deterministic reviewer that indexes verified artifact quotes without accepting work.

    This client is intentionally not an LLM. It verifies source/contract/message linkage and
    artifact bytes, then records exact lexical quote anchors for each acceptance criterion.
    Every criterion remains unresolved because lexical overlap is not semantic review. The
    client cannot approve a run, execute tools, access arbitrary files or change run status.
    """

    def __init__(self, http_client: Any, *, bearer_token: str) -> None:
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

        self.http_client = http_client
        self._headers = {"Authorization": f"Bearer {bearer_token}"}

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
        try:
            assess_criterion_evidence(contract.get("acceptance_criteria"), [])
        except CriterionEvidenceError:
            raise AgentReviewClientError("Task contract acceptance criteria failed bounded validation.") from None

        result_payload = message.get("payload")
        if (
            not isinstance(result_payload, dict)
            or not isinstance(result_payload.get("summary"), str)
            or not isinstance(result_payload.get("artifact_refs"), list)
            or any(not isinstance(item, str) for item in result_payload["artifact_refs"])
        ):
            raise AgentReviewClientError("Task-result payload failed schema validation.")
        return run_id, correlation_id, assigned_agent_id, contract, message

    async def process_once(self) -> dict[str, Any] | None:
        """Index exact criterion quote anchors; never infer semantic acceptance or approve work."""
        inbox = await self._post_json("/v1/agent/reviews/inbox", {"limit": 1})
        if inbox.get("agent_id") != "reviewer":
            raise AgentReviewClientError("Review inbox did not authenticate as the reviewer identity.")
        packets = inbox.get("reviews")
        if not isinstance(packets, list):
            raise AgentReviewClientError("Review inbox returned an invalid packet list.")
        if not packets:
            return None

        run_id, correlation_id, assigned_agent_id, contract, message = self._validate_packet(packets[0])
        summary = message["payload"]["summary"]
        artifact_refs = message["payload"]["artifact_refs"]
        canonical_contract = json.dumps(
            contract,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        expected_contract_digest = hashlib.sha256(
            canonical_contract.encode("utf-8")
        ).hexdigest()

        verified_artifact_count = 0
        artifact_bytes_read = 0
        verified_artifacts: list[dict[str, Any]] = []
        if artifact_refs:
            evidence_payload = await self._post_json(
                f"/v1/agent/reviews/{run_id}/artifacts",
                {"artifact_refs": artifact_refs},
            )
            artifacts = evidence_payload.get("artifacts")
            if (
                evidence_payload.get("run_id") != run_id
                or evidence_payload.get("source_sha") != contract.get("source_sha")
                or evidence_payload.get("task_contract_sha256") != expected_contract_digest
                or evidence_payload.get("read_only") is not True
                or evidence_payload.get("code_execution_enabled") is not False
                or not isinstance(artifacts, list)
                or len(artifacts) != len(artifact_refs)
            ):
                raise AgentReviewClientError("Artifact evidence response does not match the requested review packet.")
            expected_refs = set(artifact_refs)
            for artifact in artifacts:
                if not isinstance(artifact, dict):
                    raise AgentReviewClientError("Artifact evidence response contains an invalid record.")
                text_value = artifact.get("text")
                reference = artifact.get("artifact_ref")
                digest = artifact.get("sha256")
                byte_length = artifact.get("byte_length")
                if (
                    not isinstance(reference, str)
                    or reference not in expected_refs
                    or not isinstance(text_value, str)
                    or not isinstance(digest, str)
                    or not _SHA256_RE.fullmatch(digest)
                    or isinstance(byte_length, bool)
                    or not isinstance(byte_length, int)
                ):
                    raise AgentReviewClientError("Artifact evidence record failed validation.")
                encoded = text_value.encode("utf-8")
                if (
                    hashlib.sha256(encoded).hexdigest() != digest
                    or len(encoded) != byte_length
                ):
                    raise AgentReviewClientError("Artifact content hash or byte length verification failed.")
                artifact_bytes_read += byte_length
                verified_artifact_count += 1
                verified_artifacts.append(
                    {
                        "artifact_ref": reference,
                        "sha256": digest,
                        "byte_length": byte_length,
                        "text": text_value,
                    }
                )
                expected_refs.remove(reference)
            if expected_refs:
                raise AgentReviewClientError("Artifact evidence response omitted a requested artifact.")

        try:
            criterion_assessments = assess_criterion_evidence(
                contract["acceptance_criteria"],
                verified_artifacts,
            )
            findings = format_criterion_findings(
                criterion_assessments,
                task_contract_sha256=expected_contract_digest,
                simulated_result=summary.lstrip().upper().startswith("SIMULATED:"),
            )
        except CriterionEvidenceError:
            raise AgentReviewClientError(
                "Verified artifact evidence failed bounded criterion-index validation."
            ) from None
        candidate_quote_count = sum(
            item["candidate_quote"] is not None for item in criterion_assessments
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
                "idempotency_key": f"evidence-review-{run_id}-v1",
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
            "verified_artifact_count": verified_artifact_count,
            "artifact_bytes_read": artifact_bytes_read,
            "acceptance_criteria_count": len(contract["acceptance_criteria"]),
            "candidate_quote_count": candidate_quote_count,
            "unresolved_criterion_count": len(criterion_assessments),
            "semantic_review_performed": False,
            "run_status_changed": False,
            "approval_enabled": False,
            "code_execution_enabled": False,
        }
