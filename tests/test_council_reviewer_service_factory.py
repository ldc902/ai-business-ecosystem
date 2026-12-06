from __future__ import annotations

from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from ai_company.github_actions_oidc import ReviewerWorkflowBinding
from ai_company.council_review_candidate_builder import CouncilReviewCandidateBuilder
from ai_company.council_review_round_registration import CouncilReviewRoundRegistrationService
from ai_company.github_actions_review_checks import _STAGE98_CODEQL_WORKFLOW_ID
from ai_company.github_actions_review_source import GitHubReviewSourceVerifier
from ai_company.github_actions_review_checks import GitHubActionsCheckInventoryVerifier
from ai_company.github_app_installation_token import GitHubAppInstallationTokenBroker
from ai_company.github_actions_reviewer_run import GitHubActionsReviewerRunVerifier
from ai_company.github_council_review_evidence_loader import GitHubCouncilReviewEvidenceLoader
from ai_company.council_reviewer_admission import CouncilReviewerAdmissionService
from ai_company.council_review_votes import CouncilReviewVoteSubmissionService
from ai_company.council_review_execution import CouncilExecutionReceiptVerifier
from ai_company.council_reviewer_service_factory import (
    CouncilReviewerServices,
    build_council_reviewer_router,
    build_council_reviewer_services,
)

REPOSITORY = "ldc902/ai-business-ecosystem"
REPOSITORY_ID = 1474456259
REPOSITORY_OWNER_ID = 296272906
DISPATCHER_WORKFLOW_ID = 442925942
PINNED_ROLE_SHA = "0013fe04718c78e244319c2d5bff215ef7650922"


def _token_broker(private_key_supplier):
    return GitHubAppInstallationTokenBroker(
        app_id=123456,
        installation_id=654321,
        repository_full_name=REPOSITORY,
        repository_id=REPOSITORY_ID,
        private_key_supplier=private_key_supplier,
    )


def test_factory_wires_three_roles_and_all_services_to_one_database(tmp_path):
    key_reads = 0

    def private_key_supplier():
        nonlocal key_reads
        key_reads += 1
        raise AssertionError("factory must not read the App private key")

    broker = _token_broker(private_key_supplier)
    receipt_key = Ed25519PrivateKey.generate().public_key()
    database_path = tmp_path / "state" / "council.sqlite3"

    services = build_council_reviewer_services(
        database_path=str(database_path),
        token_broker=broker,
        receipt_public_keys={"test-receipt-key": receipt_key},
    )

    assert isinstance(services, CouncilReviewerServices)
    assert services.database_path == str(database_path.resolve())
    assert services.ledger.database_path == services.database_path
    assert services.agent_registry.database_path == services.database_path
    assert services.provider_policies.database_path == services.database_path
    assert services.receipt_signature_store.database_path == services.database_path
    assert services.idempotency_store.database_path == services.database_path
    assert isinstance(services.evidence_loader, GitHubCouncilReviewEvidenceLoader)
    assert isinstance(services.receipt_verifier, CouncilExecutionReceiptVerifier)
    assert isinstance(services.oidc_verifier._bindings["architect"], ReviewerWorkflowBinding)
    assert set(services.oidc_verifier._bindings) == {"architect", "reviewer", "test_engineer"}
    assert {
        binding.workflow_sha for binding in services.oidc_verifier._bindings.values()
    } == {PINNED_ROLE_SHA}
    assert isinstance(services.run_verifier, GitHubActionsReviewerRunVerifier)
    assert services.run_verifier.workflow_id == DISPATCHER_WORKFLOW_ID
    assert isinstance(services.source_verifier, GitHubReviewSourceVerifier)
    assert isinstance(services.check_verifier, GitHubActionsCheckInventoryVerifier)
    assert services.check_verifier.codeql_workflow_id == _STAGE98_CODEQL_WORKFLOW_ID
    assert isinstance(services.candidate_builder, CouncilReviewCandidateBuilder)
    assert services.candidate_builder._source is services.source_verifier
    assert services.candidate_builder._checks is services.check_verifier
    assert isinstance(services.round_registration_service, CouncilReviewRoundRegistrationService)
    assert services.round_registration_service._candidate_builder is services.candidate_builder
    assert callable(services.read_token_supplier)
    assert services.read_token_supplier == services.evidence_loader.issue_read_token
    assert isinstance(services.admission_service, CouncilReviewerAdmissionService)
    assert isinstance(services.vote_submission_service, CouncilReviewVoteSubmissionService)
    assert services.admission_service._evidence_loader is services.evidence_loader
    assert services.vote_submission_service.evidence_loader is services.evidence_loader
    assert services.vote_submission_service.receipt_verifier is services.receipt_verifier
    assert key_reads == 0


def test_factory_rejects_in_memory_database_and_wrong_repository_broker(tmp_path):
    broker = _token_broker(lambda: "never-read")

    with pytest.raises(ValueError, match="durable file-backed"):
        build_council_reviewer_services(
            database_path=":memory:",
            token_broker=broker,
            receipt_public_keys={"receipt": Ed25519PrivateKey.generate().public_key()},
        )

    wrong_broker = GitHubAppInstallationTokenBroker(
        app_id=123456,
        installation_id=654321,
        repository_full_name="attacker/other-repo",
        repository_id=REPOSITORY_ID,
        private_key_supplier=lambda: "never-read",
    )
    with pytest.raises(ValueError, match="registered repository"):
        build_council_reviewer_services(
            database_path=str(tmp_path / "wrong.sqlite3"),
            token_broker=wrong_broker,
            receipt_public_keys={"receipt": Ed25519PrivateKey.generate().public_key()},
        )


def test_factory_requires_trusted_ed25519_public_key_map(tmp_path):
    broker = _token_broker(lambda: "never-read")
    with pytest.raises(ValueError, match="public-key map"):
        build_council_reviewer_services(
            database_path=str(tmp_path / "missing.sqlite3"),
            token_broker=broker,
            receipt_public_keys={},
        )


def test_factory_rejects_wrong_receipt_key_types(tmp_path):
    broker = _token_broker(lambda: "never-read")
    with pytest.raises(TypeError, match="Ed25519 public keys"):
        build_council_reviewer_services(
            database_path=str(tmp_path / "wrong-key.sqlite3"),
            token_broker=broker,
            receipt_public_keys={"receipt": object()},
        )


def test_router_helper_requires_and_injects_trusted_host_security_dependencies(tmp_path):
    broker = _token_broker(lambda: "never-read")
    services = build_council_reviewer_services(
        database_path=str(tmp_path / "router.sqlite3"),
        token_broker=broker,
        receipt_public_keys={"receipt": Ed25519PrivateKey.generate().public_key()},
    )
    calls = {"owner": 0, "rate": 0, "transport": 0}

    def owner_auth():
        calls["owner"] += 1

    def rate_limit():
        calls["rate"] += 1

    def transport_security():
        calls["transport"] += 1

    router = build_council_reviewer_router(
        services,
        owner_auth_dependency=owner_auth,
        rate_limit_dependency=rate_limit,
        transport_security_dependency=transport_security,
    )
    registered = {
        (method, route.path)
        for route in router.routes
        for method in (route.methods or set())
    }

    assert ("POST", "/v1/owner/council/review-rounds") in registered
    assert ("GET", "/v1/owner/council/review-rounds/{round_id}") in registered
    assert ("POST", "/v1/agent/council/reviews/pull-requests/{pull_request_number}/admission") in registered
    assert ("POST", "/v1/agent/council/reviews/{round_id}/votes") in registered
    assert calls == {"owner": 0, "rate": 0, "transport": 0}
    assert broker._private_key_supplier is not None
