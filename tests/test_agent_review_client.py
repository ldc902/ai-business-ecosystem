from __future__ import annotations

import hashlib
import json

import pytest

from ai_company.agent_review_client import (
    AgentReviewClient,
    AgentReviewClientError,
    _safe_semantic_failure_detail,
)
from ai_company.semantic_acceptance_assessor import SemanticAcceptanceError


def test_semantic_failure_diagnostic_is_bounded_and_single_line():
    error = SemanticAcceptanceError(
        "The semantic model did not return valid JSON.\n" + ("x" * 400)
    )

    detail = _safe_semantic_failure_detail(error)

    assert detail.startswith("The semantic model did not return valid JSON.")
    assert "\n" not in detail
    assert len(detail) <= 240


def review_packet():
    contract = {
        "objective": "Verify a local reviewer fails closed without evidence.",
        "acceptance_criteria": ["Do not approve simulated results."],
        "path_allowlist": ["src/ai_company/agent_review_client.py"],
        "source_branch": "feature/review-client-test",
        "source_sha": "a" * 40,
    }
    encoded = json.dumps(
        contract, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    return {
        "run": {
            "run_id": "5f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82",
            "correlation_id": "7f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82",
            "agent_id": "implementer",
            "status": "awaiting_review",
            "source_branch": "feature/review-client-test",
            "source_sha": "a" * 40,
            "task_contract": contract,
            "task_contract_sha256": hashlib.sha256(encoded.encode("utf-8")).hexdigest(),
        },
        "task_result": {
            "message_id": "8f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82",
            "correlation_id": "7f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82",
            "sender_agent_id": "implementer",
            "recipient_agent_id": "reviewer",
            "message_type": "task_result",
            "status": "recorded",
            "payload": {
                "summary": "SIMULATED: no actual task execution.",
                "artifact_refs": [],
            },
        },
    }


def test_review_packet_accepts_matching_source_and_contract_digest():
    packet = review_packet()

    run_id, correlation_id, agent_id, contract, message = AgentReviewClient._validate_packet(
        packet
    )

    assert run_id == packet["run"]["run_id"]
    assert correlation_id == packet["run"]["correlation_id"]
    assert agent_id == "implementer"
    assert contract["source_sha"] == "a" * 40
    assert message["message_type"] == "task_result"


@pytest.mark.parametrize(
    "mutation",
    [
        lambda packet: packet["run"].update(task_contract_sha256="0" * 64),
        lambda packet: packet["run"].update(source_sha="b" * 40),
        lambda packet: packet["task_result"].update(sender_agent_id="research"),
        lambda packet: packet["task_result"].update(recipient_agent_id="critic"),
        lambda packet: packet["task_result"].update(correlation_id="9f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"),
        lambda packet: packet["run"].update(status="running"),
        lambda packet: packet["task_result"].update(status="acknowledged"),
    ],
)
def test_review_packet_rejects_tampered_identity_or_source(mutation):
    packet = review_packet()
    mutation(packet)

    with pytest.raises(AgentReviewClientError):
        AgentReviewClient._validate_packet(packet)


def test_review_packet_rejects_non_mapping_and_malformed_result_payload():
    with pytest.raises(AgentReviewClientError):
        AgentReviewClient._validate_packet("not-an-object")

    packet = review_packet()
    packet["task_result"]["payload"]["artifact_refs"] = ["not-text", 12]
    with pytest.raises(AgentReviewClientError):
        AgentReviewClient._validate_packet(packet)


def test_reviewer_inbox_can_be_scoped_to_one_exact_run():
    import asyncio

    target_run_id = "5f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "agent_id": "reviewer",
                "count": 0,
                "reviews": [],
                "approval_enabled": False,
                "execution_enabled": False,
            }

    class FakeHttpClient:
        base_url = type("BaseUrl", (), {"host": "127.0.0.1", "scheme": "http"})()

        def __init__(self):
            self.calls = []

        async def get(self, *_args, **_kwargs):
            raise AssertionError("The review client must not make unrelated GET requests.")

        async def post(self, path, *, headers, json):
            self.calls.append((path, json))
            return Response()

    http_client = FakeHttpClient()
    client = AgentReviewClient(
        http_client,
        bearer_token="aic_local-review-token",
        target_run_id=target_run_id,
    )

    assert asyncio.run(client.process_once()) is None
    assert http_client.calls == [
        ("/v1/agent/reviews/inbox", {"limit": 100, "run_id": target_run_id})
    ]


def test_reviewer_verifies_artifact_bytes_but_keeps_semantic_verdict_blocked(tmp_path):
    import asyncio
    from pathlib import Path

    from ai_company.agent_artifact_verifier import LocalAgentArtifactVerifier
    from ai_company.agent_artifact_writer import LocalAgentArtifactWriter

    packet = review_packet()
    run = packet["run"]
    run.update(
        provider_snapshot="ollama_local",
        model_snapshot="qwen3:4b",
    )
    content = "# Implementation result\n\nThe output is tied to the pinned source.\n"
    request = type("Request", (), {
        "run_id": run["run_id"],
        "agent_id": run["agent_id"],
        "provider_name": run["provider_snapshot"],
        "model_name": run["model_snapshot"],
        "source_branch": run["source_branch"],
        "source_sha": run["source_sha"],
        "task_contract_sha256": run["task_contract_sha256"],
    })()
    repository = tmp_path / "repo"
    repository.mkdir()
    receipt = LocalAgentArtifactWriter(repository).write(request, content)
    packet["task_result"]["payload"] = {
        # The persisted message ledger normalizes its summary with .strip().
        "summary": content.strip(),
        "artifact_refs": [receipt.reference],
    }

    class Response:
        def __init__(self, data):
            self.data = data

        def raise_for_status(self):
            return None

        def json(self):
            return self.data

    class FakeHttpClient:
        base_url = type("BaseUrl", (), {"host": "127.0.0.1", "scheme": "http"})()

        def __init__(self):
            self.calls = []

        async def get(self, path, *, headers):
            raise AssertionError(f"Unexpected GET endpoint: {path}")

        async def post(self, path, *, headers, json):
            self.calls.append((path, json))
            if path == "/v1/agent/reviews/inbox":
                return Response({"agent_id": "reviewer", "reviews": [packet]})
            if path == "/v1/agent/messages":
                return Response({
                    "message_type": "review_result",
                    "linked_run_id": run["run_id"],
                    "sender_agent_id": "reviewer",
                    "recipient_agent_id": "implementer",
                    "message_id": "review-message-id",
                })
            if path.endswith("/acknowledge"):
                return Response({"status": "acknowledged"})
            raise AssertionError(f"Unexpected endpoint: {path}")

    http = FakeHttpClient()
    reviewer = AgentReviewClient(
        http,
        bearer_token="aic_reviewer_test_token",
        artifact_verifier=LocalAgentArtifactVerifier(Path(repository)),
    )
    outcome = asyncio.run(reviewer.process_once())

    assert outcome["verdict"] == "blocked"
    assert outcome["artifact_bytes_verified"] is True
    review_payload = next(payload for path, payload in http.calls if path == "/v1/agent/messages")
    findings = review_payload["payload"]["findings"]
    assert any("Artifact bytes verified" in finding for finding in findings)
    assert any("task-contract digest" in finding for finding in findings)
    assert any("semantic correctness" in finding for finding in findings)
    assert review_payload["payload"]["verdict"] == "blocked"


def test_reviewer_records_per_criterion_semantic_findings_but_keeps_verdict_blocked(tmp_path):
    import asyncio
    from pathlib import Path

    from ai_company.agent_artifact_verifier import LocalAgentArtifactVerifier
    from ai_company.agent_artifact_writer import LocalAgentArtifactWriter
    from ai_company.semantic_acceptance_assessor import LocalOllamaSemanticAssessor

    packet = review_packet()
    run = packet["run"]
    run.update(provider_snapshot="ollama_local", model_snapshot="qwen3:4b")
    content = "SIMULATED: provisional result with no executed test report."
    request = type("Request", (), {
        "run_id": run["run_id"],
        "agent_id": run["agent_id"],
        "provider_name": run["provider_snapshot"],
        "model_name": run["model_snapshot"],
        "source_branch": run["source_branch"],
        "source_sha": run["source_sha"],
        "task_contract_sha256": run["task_contract_sha256"],
    })()
    repository = tmp_path / "repo"
    repository.mkdir()
    receipt = LocalAgentArtifactWriter(repository).write(request, content)
    packet["task_result"]["payload"] = {
        "summary": content,
        "artifact_refs": [receipt.reference],
    }

    class Response:
        def __init__(self, payload):
            self.payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self.payload

    semantic_payload = {
        "model": "llama3.1:8b",
        "done": True,
        "message": {
            "role": "assistant",
            "content": json.dumps({
                "assessments": [{
                    "criterion_index": 1,
                    "status": "claim_only",
                    "evidence_excerpt": "SIMULATED: provisional result",
                    "reason": "The artifact is explicitly simulated and provides no test execution report.",
                }]
            }),
        },
    }

    class SemanticHttp:
        base_url = "http://127.0.0.1:11434"

        def __init__(self):
            self.calls = []
            self.tags_calls = []

        async def get(self, path):
            self.tags_calls.append(path)
            return Response({
                "models": [
                    {"name": "qwen3:4b", "model": "qwen3:4b", "digest": "a" * 64},
                    {"name": "llama3.1:8b", "model": "llama3.1:8b", "digest": "b" * 64},
                ]
            })

        async def post(self, path, *, json):
            self.calls.append((path, json))
            return Response(semantic_payload)

    class ApiHttp:
        base_url = type("BaseUrl", (), {"host": "127.0.0.1", "scheme": "http"})()

        def __init__(self):
            self.calls = []

        async def get(self, path, *, headers):
            raise AssertionError(f"Unexpected GET endpoint: {path}")

        async def post(self, path, *, headers, json):
            self.calls.append((path, json))
            if path == "/v1/agent/reviews/inbox":
                return Response({"agent_id": "reviewer", "reviews": [packet]})
            if path == "/v1/agent/messages":
                return Response({
                    "message_type": "review_result",
                    "linked_run_id": run["run_id"],
                    "sender_agent_id": "reviewer",
                    "recipient_agent_id": "implementer",
                    "message_id": "semantic-review-message",
                })
            if path.endswith("/acknowledge"):
                return Response({"status": "acknowledged"})
            raise AssertionError(f"Unexpected endpoint: {path}")

    semantic_http = SemanticHttp()
    semantic_assessor = LocalOllamaSemanticAssessor(
        semantic_http,
        model_name="llama3.1:8b",
    )
    api_http = ApiHttp()
    reviewer = AgentReviewClient(
        api_http,
        bearer_token="aic_reviewer_test_token",
        artifact_verifier=LocalAgentArtifactVerifier(Path(repository)),
        semantic_assessor=semantic_assessor,
    )

    outcome = asyncio.run(reviewer.process_once())

    assert outcome["verdict"] == "blocked"
    assert outcome["artifact_bytes_verified"] is True
    assert outcome["semantic_assessment_status"] == "completed"
    assert outcome["semantic_criteria_assessed"] == 1
    assert outcome["semantic_model_name"] == "llama3.1:8b"
    assert semantic_http.tags_calls == ["/api/tags"]
    assert outcome["approval_enabled"] is False
    api_review = next(payload for path, payload in api_http.calls if path == "/v1/agent/messages")
    findings = api_review["payload"]["findings"]
    assert any("Criterion 1 [claim_only]" in finding for finding in findings)
    assert any("Advisory only" in finding for finding in findings)
    assert api_review["payload"]["verdict"] == "blocked"


def test_reviewer_records_bounded_semantic_failure_diagnostic_without_raw_output(
    tmp_path, monkeypatch
):
    import asyncio
    from pathlib import Path

    from ai_company.agent_artifact_verifier import LocalAgentArtifactVerifier
    from ai_company.agent_artifact_writer import LocalAgentArtifactWriter
    from ai_company.semantic_acceptance_assessor import (
        LocalOllamaSemanticAssessor,
        SemanticAcceptanceError,
    )

    packet = review_packet()
    run = packet["run"]
    run.update(provider_snapshot="ollama_local", model_snapshot="qwen3:1.7b")
    artifact_text = "The bounded workspace review artifact contains source-backed observations."
    request = type("Request", (), {
        "run_id": run["run_id"],
        "agent_id": run["agent_id"],
        "provider_name": run["provider_snapshot"],
        "model_name": run["model_snapshot"],
        "source_branch": run["source_branch"],
        "source_sha": run["source_sha"],
        "task_contract_sha256": run["task_contract_sha256"],
    })()
    repository = tmp_path / "repo"
    repository.mkdir()
    receipt = LocalAgentArtifactWriter(repository).write(request, artifact_text)
    packet["task_result"]["payload"] = {
        "summary": artifact_text,
        "artifact_refs": [receipt.reference],
    }

    class Response:
        def __init__(self, payload):
            self.payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self.payload

    class SemanticHttp:
        base_url = "http://127.0.0.1:11434"

        async def get(self, path):
            raise AssertionError(f"Semantic model access was not expected: {path}")

        async def post(self, path, *, json):
            raise AssertionError(f"Semantic model inference was not expected: {path}")

    raw_model_response = "RAW_MODEL_RESPONSE_MUST_NOT_BE_RECORDED"

    async def fail_assessment(self, *, run, task_contract, artifact):
        error = SemanticAcceptanceError("Semantic model did not return valid JSON.")
        error.raw_model_response = raw_model_response
        raise error

    monkeypatch.setattr(LocalOllamaSemanticAssessor, "assess", fail_assessment)
    semantic_assessor = LocalOllamaSemanticAssessor(
        SemanticHttp(),
        model_name="gemma3:4b",
    )

    class ApiHttp:
        base_url = type("BaseUrl", (), {"host": "127.0.0.1", "scheme": "http"})()

        def __init__(self):
            self.calls = []

        async def get(self, path, *, headers):
            raise AssertionError(f"Unexpected GET endpoint: {path}")

        async def post(self, path, *, headers, json):
            self.calls.append((path, json))
            if path == "/v1/agent/reviews/inbox":
                return Response({"agent_id": "reviewer", "reviews": [packet]})
            if path == "/v1/agent/messages":
                return Response({
                    "message_type": "review_result",
                    "linked_run_id": run["run_id"],
                    "sender_agent_id": "reviewer",
                    "recipient_agent_id": "implementer",
                    "message_id": "semantic-failure-review-message",
                })
            if path.endswith("/acknowledge"):
                return Response({"status": "acknowledged"})
            raise AssertionError(f"Unexpected endpoint: {path}")

    http = ApiHttp()
    reviewer = AgentReviewClient(
        http,
        bearer_token="aic_reviewer_test_token",
        artifact_verifier=LocalAgentArtifactVerifier(Path(repository)),
        semantic_assessor=semantic_assessor,
    )

    outcome = asyncio.run(reviewer.process_once())

    assert outcome["semantic_assessment_status"] == "failed"
    assert outcome["semantic_criteria_assessed"] == 0
    review_payload = next(
        payload for path, payload in http.calls if path == "/v1/agent/messages"
    )
    findings = review_payload["payload"]["findings"]
    failure = next(item for item in findings if "Semantic acceptance assessment failed safely" in item)
    assert "Semantic model did not return valid JSON." in failure
    assert "RAW_MODEL_RESPONSE_MUST_NOT_BE_RECORDED" not in failure
    assert review_payload["payload"]["verdict"] == "blocked"


def _run_review_with_validation_evidence(tmp_path, monkeypatch, validation_result):
    import asyncio
    from pathlib import Path
    from ai_company.validation_evidence_verifier import LocalValidationEvidenceVerifier

    packet = review_packet()
    run = packet["run"]
    repository = tmp_path / "repo"
    repository.mkdir()
    verifier = LocalValidationEvidenceVerifier(repository)
    supplied_run_id = "1d4f4f80-9e1d-4f30-8c2a-0f2f4f80a501"

    def verify(run_id):
        assert run_id == supplied_run_id
        if isinstance(validation_result, Exception):
            raise validation_result
        return validation_result

    monkeypatch.setattr(verifier, "verify", verify)

    class Response:
        def __init__(self, data):
            self.data = data

        def raise_for_status(self):
            return None

        def json(self):
            return self.data

    class FakeHttpClient:
        base_url = type("BaseUrl", (), {"host": "127.0.0.1", "scheme": "http"})()

        def __init__(self):
            self.calls = []

        async def get(self, path, *, headers):
            raise AssertionError(f"Unexpected GET endpoint: {path}")

        async def post(self, path, *, headers, json):
            self.calls.append((path, json))
            if path == "/v1/agent/reviews/inbox":
                return Response({"agent_id": "reviewer", "reviews": [packet]})
            if path == "/v1/agent/messages":
                return Response({
                    "message_type": "review_result",
                    "linked_run_id": run["run_id"],
                    "sender_agent_id": "reviewer",
                    "recipient_agent_id": "implementer",
                    "message_id": "validation-review-message",
                })
            if path.endswith("/acknowledge"):
                return Response({"status": "acknowledged"})
            raise AssertionError(f"Unexpected endpoint: {path}")

    http = FakeHttpClient()
    reviewer = AgentReviewClient(
        http,
        bearer_token="aic_reviewer_test_token",
        validation_evidence_verifier=verifier,
        validation_run_id=supplied_run_id,
    )
    outcome = asyncio.run(reviewer.process_once())
    review_payload = next(
        payload for endpoint, payload in http.calls if endpoint == "/v1/agent/messages"
    )
    return outcome, review_payload["payload"], review_payload


def test_reviewer_adds_matching_operator_validation_evidence_as_supplementary_only(
    tmp_path, monkeypatch
):
    from ai_company.validation_evidence_verifier import ValidationEvidenceVerification

    result = ValidationEvidenceVerification(
        run_id="1d4f4f80-9e1d-4f30-8c2a-0f2f4f80a501",
        evidence_status="passed",
        verification_status="locally_consistent",
        source_branch="feature/review-client-test",
        source_sha="a" * 40,
        test_count=12,
        passed_count=12,
        failure_count=0,
        error_count=0,
        skipped_count=0,
        verified_files=("manifest.json", "source-diff.patch", "stdout.log", "junit.xml"),
    )

    outcome, payload, request = _run_review_with_validation_evidence(tmp_path, monkeypatch, result)

    assert outcome["verdict"] == "blocked"
    assert outcome["validation_evidence_status"] == "matched_passed"
    assert outcome["validation_evidence_test_count"] == 12
    assert outcome["validation_evidence_passed_count"] == 12
    assert payload["verdict"] == "blocked"
    assert request["idempotency_key"] == (
        "evidence-review-5f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82-"
        "v3-validation-1d4f4f80-9e1d-4f30-8c2a-0f2f4f80a501"
    )
    assert any("matched the reviewed run's exact source" in item for item in payload["findings"])
    assert any("12 tests, 12 passed" in item for item in payload["findings"])
    assert any("cannot prove who created it or that pytest actually executed" in item for item in payload["findings"])


def test_reviewer_rejects_validation_evidence_when_branch_or_commit_does_not_match(
    tmp_path, monkeypatch
):
    from ai_company.validation_evidence_verifier import ValidationEvidenceVerification

    result = ValidationEvidenceVerification(
        run_id="1d4f4f80-9e1d-4f30-8c2a-0f2f4f80a501",
        evidence_status="passed",
        verification_status="locally_consistent",
        source_branch="different-branch",
        source_sha="b" * 40,
        test_count=12,
        passed_count=12,
        failure_count=0,
        error_count=0,
        skipped_count=0,
        verified_files=("manifest.json", "source-diff.patch", "stdout.log", "junit.xml"),
    )

    outcome, payload, _request = _run_review_with_validation_evidence(tmp_path, monkeypatch, result)

    assert outcome["verdict"] == "blocked"
    assert outcome["validation_evidence_status"] == "source_mismatch"
    assert outcome["validation_evidence_test_count"] is None
    assert any("did not match the reviewed run's exact source" in item for item in payload["findings"])
    assert not any("12 tests, 12 passed" in item for item in payload["findings"])
    assert payload["verdict"] == "blocked"


def test_reviewer_records_invalid_operator_validation_bundle_without_failing_open(
    tmp_path, monkeypatch
):
    from ai_company.validation_evidence_verifier import ValidationEvidenceVerificationError

    outcome, payload, _request = _run_review_with_validation_evidence(
        tmp_path,
        monkeypatch,
        ValidationEvidenceVerificationError("tampered evidence"),
    )

    assert outcome["verdict"] == "blocked"
    assert outcome["validation_evidence_status"] == "verification_failed"
    assert any("could not be verified" in item for item in payload["findings"])
    assert payload["verdict"] == "blocked"


def test_reviewer_rejects_noncanonical_or_unpaired_validation_run_configuration(tmp_path):
    from pathlib import Path

    from ai_company.validation_evidence_verifier import LocalValidationEvidenceVerifier

    verifier = LocalValidationEvidenceVerifier(Path(tmp_path))
    class FakeHttpClient:
        base_url = type("BaseUrl", (), {"host": "127.0.0.1", "scheme": "http"})()

        async def get(self, *_args, **_kwargs):
            raise AssertionError("No network request should be made.")

        async def post(self, *_args, **_kwargs):
            raise AssertionError("No network request should be made.")

    with pytest.raises(ValueError, match="canonical UUID"):
        AgentReviewClient(
            FakeHttpClient(),
            bearer_token="aic_reviewer_test_token",
            validation_evidence_verifier=verifier,
            validation_run_id="../outside",
        )
    with pytest.raises(ValueError, match="must be supplied together"):
        AgentReviewClient(
            FakeHttpClient(),
            bearer_token="aic_reviewer_test_token",
            validation_run_id="1d4f4f80-9e1d-4f30-8c2a-0f2f4f80a501",
        )

def proposal_validation(packet, *, metadata_overrides=None, report_overrides=None):
    run = packet["run"]
    proposal_id = "4e237a1f-1f0f-4e24-8a91-7e37dd98ce21"
    metadata = {
        "proposal_id": proposal_id,
        "run_id": run["run_id"],
        "proposal_type": "implementation_plan",
        "agent_id": run["agent_id"],
        "source_branch": run["source_branch"],
        "source_sha": run["source_sha"],
        "task_contract_sha256": run["task_contract_sha256"],
        "key_version": 1,
        "encrypted_size_bytes": 256,
        "created_by": run["agent_id"],
        "created_at": "2026-12-05T00:00:00+00:00",
    }
    metadata.update(metadata_overrides or {})
    report = {
        "proposal_id": proposal_id,
        "run_id": run["run_id"],
        "proposal_type": "implementation_plan",
        "source_branch": run["source_branch"],
        "source_sha": run["source_sha"],
        "task_contract_sha256": run["task_contract_sha256"],
        "status": "structurally_valid",
        "findings": ["objective_matches_immutable_owner_contract"],
        "owner_approval_required": True,
        "execution_authorized": False,
        "patch_application_enabled": False,
    }
    report.update(report_overrides or {})
    return {"proposal": metadata, "validation": report}


def patch_bundle_validation(
    packet, *, metadata_overrides=None, report_overrides=None
):
    run = packet["run"]
    bundle_id = "2f237a1f-1f0f-4e24-8a91-7e37dd98ce21"
    manifest_id = "3e237a1f-1f0f-4e24-8a91-7e37dd98ce21"
    metadata = {
        "patch_bundle_id": bundle_id,
        "manifest_proposal_id": manifest_id,
        "run_id": run["run_id"],
        "agent_id": run["agent_id"],
        "source_branch": run["source_branch"],
        "source_sha": run["source_sha"],
        "task_contract_sha256": run["task_contract_sha256"],
        "schema_version": 1,
        "key_version": 1,
        "encrypted_size_bytes": 512,
        "created_by": run["agent_id"],
        "created_at": "2026-12-05T00:00:00+00:00",
    }
    metadata.update(metadata_overrides or {})
    report = {
        "patch_bundle_id": bundle_id,
        "manifest_proposal_id": manifest_id,
        "run_id": run["run_id"],
        "source_branch": run["source_branch"],
        "source_sha": run["source_sha"],
        "task_contract_sha256": run["task_contract_sha256"],
        "status": "structurally_valid",
        "findings": [
            "patch_bundle_matches_exact_same_run_manifest",
            "patch_paths_and_operations_match_manifest",
            "all_utf8_content_byte_counts_and_sha256_digests_match",
            "patch_content_verified_but_not_materialized",
            "owner_approval_and_separate_execution_authorization_still_required",
        ],
        "owner_approval_required": True,
        "execution_authorized": False,
        "patch_application_enabled": False,
    }
    report.update(report_overrides or {})
    return {"patch_bundle": metadata, "validation": report}


def test_proposal_validation_report_is_bound_to_the_exact_reviewed_run():
    packet = review_packet()
    packet["proposal_validations"] = [proposal_validation(packet)]

    validated = AgentReviewClient._validate_proposal_validations(
        packet,
        run=packet["run"],
    )

    assert len(validated) == 1
    assert validated[0]["status"] == "structurally_valid"
    assert validated[0]["proposal_type"] == "implementation_plan"


@pytest.mark.parametrize(
    "mutation",
    [
        lambda item: item["proposal"].update(source_sha="b" * 40),
        lambda item: item["validation"].update(execution_authorized=True),
        lambda item: item["validation"].update(status="approved"),
        lambda item: item["proposal"].update(content="plaintext patch bytes"),
        lambda item: item["validation"].update(findings=["x" * 401]),
    ],
)
def test_proposal_validation_rejects_unbound_or_authorizing_report(mutation):
    packet = review_packet()
    item = proposal_validation(packet)
    mutation(item)
    packet["proposal_validations"] = [item]

    with pytest.raises(AgentReviewClientError):
        AgentReviewClient._validate_proposal_validations(
            packet,
            run=packet["run"],
        )


def test_review_client_records_proposal_validation_findings_but_stays_blocked():
    import asyncio

    packet = review_packet()
    packet["proposal_validations"] = [proposal_validation(packet)]
    packet["patch_bundle_validations"] = [patch_bundle_validation(packet)]

    class Response:
        def __init__(self, data):
            self.data = data

        def raise_for_status(self):
            return None

        def json(self):
            return self.data

    class FakeHttpClient:
        base_url = type("BaseUrl", (), {"host": "127.0.0.1", "scheme": "http"})()

        def __init__(self):
            self.calls = []

        async def get(self, *_args, **_kwargs):
            raise AssertionError("Proposal review must not make unrelated GET requests.")

        async def post(self, path, *, headers, json=None):
            self.calls.append((path, json))
            if path == "/v1/agent/reviews/inbox":
                return Response({"agent_id": "reviewer", "reviews": [packet]})
            if path == "/v1/agent/messages":
                return Response({
                    "message_type": "review_result",
                    "linked_run_id": packet["run"]["run_id"],
                    "sender_agent_id": "reviewer",
                    "recipient_agent_id": "implementer",
                    "message_id": "review-message-id",
                })
            if path.endswith("/acknowledge"):
                return Response({"status": "acknowledged"})
            raise AssertionError(f"Unexpected endpoint: {path}")

    http = FakeHttpClient()
    client = AgentReviewClient(http, bearer_token="aic_reviewer_test_token")
    outcome = asyncio.run(client.process_once())

    assert outcome["verdict"] == "blocked"
    assert outcome["proposal_count"] == 1
    assert outcome["proposal_structurally_valid_count"] == 1
    assert outcome["proposal_rejected_count"] == 0
    assert outcome["patch_bundle_count"] == 1
    assert outcome["patch_bundle_structurally_valid_count"] == 1
    assert outcome["patch_bundle_rejected_count"] == 0
    assert outcome["run_status_changed"] is False
    assert outcome["approval_enabled"] is False
    recorded = next(payload for path, payload in http.calls if path == "/v1/agent/messages")
    assert recorded["payload"]["verdict"] == "blocked"
    assert any(
        "metadata/schema validation only" in finding
        for finding in recorded["payload"]["findings"]
    )
    assert any(
        "patch content was not materialized or executed" in finding
        for finding in recorded["payload"]["findings"]
    )

def test_patch_bundle_validation_report_is_bound_to_exact_reviewed_run():
    packet = review_packet()
    packet["patch_bundle_validations"] = [patch_bundle_validation(packet)]

    validated = AgentReviewClient._validate_patch_bundle_validations(
        packet,
        run=packet["run"],
    )

    assert len(validated) == 1
    assert validated[0]["status"] == "structurally_valid"
    assert validated[0]["patch_bundle_id"] == "2f237a1f-1f0f-4e24-8a91-7e37dd98ce21"


@pytest.mark.parametrize(
    "mutation",
    [
        lambda item: item["patch_bundle"].update(source_sha="b" * 40),
        lambda item: item["validation"].update(execution_authorized=True),
        lambda item: item["validation"].update(status="approved"),
        lambda item: item["patch_bundle"].update(content="plaintext patch bytes"),
        lambda item: item["validation"].update(findings=["x" * 401]),
    ],
)
def test_patch_bundle_validation_rejects_unbound_plaintext_or_authorizing_report(mutation):
    packet = review_packet()
    item = patch_bundle_validation(packet)
    mutation(item)
    packet["patch_bundle_validations"] = [item]

    with pytest.raises(AgentReviewClientError):
        AgentReviewClient._validate_patch_bundle_validations(
            packet,
            run=packet["run"],
        )


def test_reviewer_rejects_more_than_four_proposals_for_one_run():
    packet = review_packet()
    packet["proposal_validations"] = [proposal_validation(packet) for _ in range(5)]

    with pytest.raises(AgentReviewClientError, match="four-proposal review capacity"):
        AgentReviewClient._validate_proposal_validations(
            packet,
            run=packet["run"],
        )

