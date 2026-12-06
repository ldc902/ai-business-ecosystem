from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping

import httpx
from fastapi import APIRouter
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .agent_registry import AgentRegistry
from .council_review_http import create_council_review_router
from .council_review_http_idempotency import CouncilReviewHTTPIdempotencyStore
from .council_review_execution import (
    CouncilExecutionReceiptSignatureStore,
    CouncilExecutionReceiptVerifier,
)
from .council_review_ledger import CouncilReviewLedger
from .council_review_votes import CouncilReviewVoteSubmissionService
from .council_review_candidate_builder import CouncilReviewCandidateBuilder
from .council_review_round_registration import CouncilReviewRoundRegistrationService
from .council_reviewer_admission import CouncilReviewerAdmissionService
from .github_actions_review_checks import GitHubActionsCheckInventoryVerifier, _STAGE98_CODEQL_WORKFLOW_ID
from .github_actions_review_policy import GitHubRepositoryPolicyVerifier
from .github_actions_review_source import GitHubReviewSourceVerifier
from .github_actions_oidc import (
    GitHubActionsOIDCVerifier,
    ReviewerWorkflowBinding,
)
from .github_actions_reviewer_run import GitHubActionsReviewerRunVerifier
from .github_app_installation_token import GitHubAppInstallationTokenBroker
from .github_council_review_evidence_loader import GitHubCouncilReviewEvidenceLoader
from .provider_dispatch import ProviderDispatchPolicyLedger

_REPOSITORY_FULL_NAME = "ldc902/ai-business-ecosystem"
_REPOSITORY_ID = 1474456259
_REPOSITORY_NODE_ID = "R_kgDOV-Jqww"
_REPOSITORY_OWNER_ID = 296272906
_DISPATCHER_WORKFLOW_ID = 442925942
_REVIEWER_WORKFLOW_SHA = "0013fe04718c78e244319c2d5bff215ef7650922"
_OIDC_AUDIENCE = "ai-business-ecosystem-council"
_REVIEW_ROLES = ("architect", "reviewer", "test_engineer")


@dataclass(frozen=True, slots=True)
class CouncilReviewerServices:
    """One-repository council services sharing a single durable SQLite database."""

    database_path: str
    ledger: CouncilReviewLedger
    agent_registry: AgentRegistry
    provider_policies: ProviderDispatchPolicyLedger
    receipt_signature_store: CouncilExecutionReceiptSignatureStore
    idempotency_store: CouncilReviewHTTPIdempotencyStore
    receipt_verifier: CouncilExecutionReceiptVerifier
    oidc_verifier: GitHubActionsOIDCVerifier
    run_verifier: GitHubActionsReviewerRunVerifier
    evidence_loader: GitHubCouncilReviewEvidenceLoader
    admission_service: CouncilReviewerAdmissionService
    vote_submission_service: CouncilReviewVoteSubmissionService
    source_verifier: GitHubReviewSourceVerifier
    check_verifier: GitHubActionsCheckInventoryVerifier
    candidate_builder: CouncilReviewCandidateBuilder
    round_registration_service: CouncilReviewRoundRegistrationService
    read_token_supplier: Callable[[], str]

    def __post_init__(self) -> None:
        paths = (
            self.ledger.database_path,
            self.agent_registry.database_path,
            self.provider_policies.database_path,
            self.receipt_signature_store.database_path,
            self.idempotency_store.database_path,
        )
        if any(path != self.database_path for path in paths):
            raise ValueError("All council services must share the configured durable SQLite database.")
        if self.admission_service._ledger is not self.ledger:
            raise ValueError("Admission service must use the shared council ledger.")
        if self.admission_service._agent_registry is not self.agent_registry:
            raise ValueError("Admission service must use the shared owner-managed agent registry.")
        if self.admission_service._evidence_loader is not self.evidence_loader:
            raise ValueError("Admission service must use the shared fresh-evidence loader.")
        if self.vote_submission_service.ledger is not self.ledger:
            raise ValueError("Vote service must use the shared council ledger.")
        if self.vote_submission_service.agent_registry is not self.agent_registry:
            raise ValueError("Vote service must use the shared owner-managed agent registry.")
        if self.vote_submission_service.evidence_loader is not self.evidence_loader:
            raise ValueError("Vote service must use the shared fresh-evidence loader.")
        if self.vote_submission_service.receipt_verifier is not self.receipt_verifier:
            raise ValueError("Vote service must use the shared trusted receipt verifier.")
        if self.candidate_builder._source is not self.source_verifier:
            raise ValueError("Candidate builder must use the shared source verifier.")
        if self.candidate_builder._checks is not self.check_verifier:
            raise ValueError("Candidate builder must use the shared check verifier.")
        if self.round_registration_service._ledger is not self.ledger:
            raise ValueError("Round-registration service must use the shared council ledger.")
        if self.round_registration_service._source_verifier is not self.source_verifier:
            raise ValueError("Round-registration service must use the shared source verifier.")
        if self.round_registration_service._check_verifier is not self.check_verifier:
            raise ValueError("Round-registration service must use the shared check verifier.")
        if self.round_registration_service._candidate_builder is not self.candidate_builder:
            raise ValueError("Round-registration service must use the shared candidate builder.")
        if not callable(self.read_token_supplier):
            raise ValueError("A trusted per-call read-token supplier is required.")


def build_council_reviewer_services(
    *,
    database_path: str,
    token_broker: GitHubAppInstallationTokenBroker,
    receipt_public_keys: Mapping[str, Ed25519PublicKey],
    oidc_transport: httpx.BaseTransport | None = None,
    run_transport: httpx.BaseTransport | None = None,
    github_evidence_transport: httpx.BaseTransport | None = None,
) -> CouncilReviewerServices:
    """Construct the trusted in-process identity/admission/vote service graph.

    This factory is bound to the registered AI business ecosystem repository and its
    immutable GitHub IDs, the current dispatcher workflow ID, and the three role
    reusable-workflow pins. The caller supplies the durable database path, a configured
    single-repository read-only GitHub App token broker, and the trusted Ed25519 receipt
    public-key map. It never accepts an API key, token, private key or repository identity
    from an HTTP request.

    Construction creates/verifies local SQLite schemas but performs no network call,
    obtains no credentials, dispatches no provider request, submits no vote, mounts no
    FastAPI router, and performs no deployment. Runtime callers must separately mount
    the router behind trusted owner-authentication, rate-limit and transport-security
    dependencies after the independent review prerequisites have been satisfied.
    """
    if not isinstance(database_path, str) or not database_path.strip():
        raise ValueError("database_path must be a non-empty durable filesystem path.")
    if database_path == ":memory:":
        raise ValueError("A shared durable file-backed database is required; :memory: is unsupported.")
    if not isinstance(token_broker, GitHubAppInstallationTokenBroker):
        raise TypeError("token_broker must be a configured GitHubAppInstallationTokenBroker.")
    if (
        token_broker.repository_full_name.casefold() != _REPOSITORY_FULL_NAME.casefold()
        or token_broker.repository_id != _REPOSITORY_ID
    ):
        raise ValueError("GitHub App token broker must be restricted to the registered repository.")
    if not isinstance(receipt_public_keys, Mapping) or not receipt_public_keys:
        raise ValueError("A non-empty trusted Ed25519 receipt public-key map is required.")
    if any(
        not isinstance(key_id, str)
        or not key_id
        or key_id != key_id.strip()
        or not isinstance(key, Ed25519PublicKey)
        for key_id, key in receipt_public_keys.items()
    ):
        raise TypeError("Receipt public keys must map safe key IDs to Ed25519 public keys.")

    # Use one normalized string for every SQLite-backed service so their individual
    # connection-per-operation implementations share the same WAL database.
    normalized_database_path = str(Path(database_path).expanduser().resolve())

    ledger = CouncilReviewLedger(normalized_database_path)
    agent_registry = AgentRegistry(normalized_database_path)
    provider_policies = ProviderDispatchPolicyLedger(normalized_database_path)
    receipt_signature_store = CouncilExecutionReceiptSignatureStore(normalized_database_path)
    idempotency_store = CouncilReviewHTTPIdempotencyStore(normalized_database_path)
    receipt_verifier = CouncilExecutionReceiptVerifier(
        ledger=ledger,
        policies=provider_policies,
        signature_store=receipt_signature_store,
        public_keys=receipt_public_keys,
    )

    evidence_loader = GitHubCouncilReviewEvidenceLoader(
        repository_full_name=_REPOSITORY_FULL_NAME,
        repository_id=_REPOSITORY_ID,
        repository_node_id=_REPOSITORY_NODE_ID,
        token_broker=token_broker,
        transport=github_evidence_transport,
    )
    source_verifier = GitHubReviewSourceVerifier(
        repository_full_name=_REPOSITORY_FULL_NAME,
        repository_id=_REPOSITORY_ID,
        repository_node_id=_REPOSITORY_NODE_ID,
        transport=github_evidence_transport,
    )
    check_verifier = GitHubActionsCheckInventoryVerifier(
        repository_full_name=_REPOSITORY_FULL_NAME,
        repository_id=_REPOSITORY_ID,
        repository_node_id=_REPOSITORY_NODE_ID,
        codeql_workflow_id=_STAGE98_CODEQL_WORKFLOW_ID,
        transport=github_evidence_transport,
    )
    candidate_builder = CouncilReviewCandidateBuilder(
        source_verifier=source_verifier,
        check_verifier=check_verifier,
    )

    def policy_verifier_factory(read_token: str) -> GitHubRepositoryPolicyVerifier:
        return GitHubRepositoryPolicyVerifier(
            repository_full_name=_REPOSITORY_FULL_NAME,
            repository_id=_REPOSITORY_ID,
            repository_node_id=_REPOSITORY_NODE_ID,
            authorization_token=read_token,
            transport=github_evidence_transport,
        )

    round_registration_service = CouncilReviewRoundRegistrationService(
        ledger=ledger,
        source_verifier=source_verifier,
        check_verifier=check_verifier,
        policy_verifier_factory=policy_verifier_factory,
        candidate_builder=candidate_builder,
    )
    bindings = tuple(
        ReviewerWorkflowBinding(
            role=role,
            agent_id=role,
            workflow_path=f".github/workflows/council-review-{role}.yml",
            workflow_sha=_REVIEWER_WORKFLOW_SHA,
        )
        for role in _REVIEW_ROLES
    )
    oidc_verifier = GitHubActionsOIDCVerifier(
        repository_full_name=_REPOSITORY_FULL_NAME,
        repository_id=_REPOSITORY_ID,
        repository_owner_id=_REPOSITORY_OWNER_ID,
        audience=_OIDC_AUDIENCE,
        bindings=bindings,
        transport=oidc_transport,
    )
    run_verifier = GitHubActionsReviewerRunVerifier(
        repository_full_name=_REPOSITORY_FULL_NAME,
        repository_id=_REPOSITORY_ID,
        workflow_id=_DISPATCHER_WORKFLOW_ID,
        transport=run_transport,
    )

    admission_service = CouncilReviewerAdmissionService(
        ledger=ledger,
        agent_registry=agent_registry,
        oidc_verifier=oidc_verifier,
        run_verifier=run_verifier,
        evidence_loader=evidence_loader,
    )
    vote_submission_service = CouncilReviewVoteSubmissionService(
        ledger=ledger,
        agent_registry=agent_registry,
        oidc_verifier=oidc_verifier,
        run_verifier=run_verifier,
        evidence_loader=evidence_loader,
        receipt_verifier=receipt_verifier,
    )
    return CouncilReviewerServices(
        database_path=normalized_database_path,
        ledger=ledger,
        agent_registry=agent_registry,
        provider_policies=provider_policies,
        receipt_signature_store=receipt_signature_store,
        idempotency_store=idempotency_store,
        receipt_verifier=receipt_verifier,
        oidc_verifier=oidc_verifier,
        run_verifier=run_verifier,
        evidence_loader=evidence_loader,
        admission_service=admission_service,
        vote_submission_service=vote_submission_service,
        source_verifier=source_verifier,
        check_verifier=check_verifier,
        candidate_builder=candidate_builder,
        round_registration_service=round_registration_service,
        read_token_supplier=evidence_loader.issue_read_token,
    )


def build_council_reviewer_router(
    services: CouncilReviewerServices,
    *,
    owner_auth_dependency: Callable[..., object],
    rate_limit_dependency: Callable[..., object],
    transport_security_dependency: Callable[..., object],
) -> APIRouter:
    """Build, but do not mount, the source-bound council HTTP router.

    The caller must provide concrete trusted host dependencies for owner
    authentication, rate limiting and HTTPS/transport enforcement. This helper never
    substitutes permissive defaults and never calls FastAPI.include_router().
    """
    if not isinstance(services, CouncilReviewerServices):
        raise TypeError("services must be the trusted CouncilReviewerServices graph.")
    return create_council_review_router(
        registration_service=services.round_registration_service,
        admission_service=services.admission_service,
        ledger=services.ledger,
        repository_full_name=_REPOSITORY_FULL_NAME,
        idempotency_store=services.idempotency_store,
        owner_auth_dependency=owner_auth_dependency,
        rate_limit_dependency=rate_limit_dependency,
        transport_security_dependency=transport_security_dependency,
        read_token_supplier=services.read_token_supplier,
        vote_submission_service=services.vote_submission_service,
    )
