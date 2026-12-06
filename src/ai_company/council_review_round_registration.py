from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable

from .council_review_candidate_builder import (
    CouncilReviewCandidateBuildBlocked,
    CouncilReviewCandidateBuildUnavailable,
    CouncilReviewCandidateBuilder,
)
from .council_review_envelope import CouncilReviewEnvelope
from .council_review_evidence import (
    CouncilReviewEvidenceError,
    VerifiedCouncilReviewEvidence,
    combine_verified_council_evidence,
)
from .council_review_ledger import (
    CouncilReviewConflict,
    CouncilReviewLedger,
    CouncilReviewLedgerError,
)
from .github_actions_review_checks import (
    GitHubActionsCheckInventoryVerifier,
    VerifiedGitHubCheckInventory,
)
from .github_actions_review_policy import (
    GitHubRepositoryPolicyVerifier,
    VerifiedGitHubRepositoryPolicy,
)
from .github_actions_review_source import (
    GitHubReviewSourceVerifier,
    VerifiedGitHubSourceEvidence,
)

_POLICY_VERSION = "stage98/1"
_SERVICE_ACTOR = "council-round-registration-service"
_MAX_ENVELOPE_AGE_SECONDS = 300


class CouncilReviewRoundRegistrationError(RuntimeError):
    """A GitHub source-bound council review round could not be registered."""


class CouncilReviewRoundRegistrationBlocked(CouncilReviewRoundRegistrationError):
    """Round registration was refused because an invariant was not satisfied."""


class CouncilReviewRoundRegistrationUnavailable(CouncilReviewRoundRegistrationError):
    """A trusted GitHub evidence or persistence dependency was unavailable."""


PolicyVerifierFactory = Callable[[str], GitHubRepositoryPolicyVerifier]


def _timestamp(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value or value != value.strip():
        raise CouncilReviewRoundRegistrationBlocked(f"{field} is malformed.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        raise CouncilReviewRoundRegistrationBlocked(f"{field} is malformed.") from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise CouncilReviewRoundRegistrationBlocked(f"{field} must include a timezone offset.")
    return parsed.astimezone(timezone.utc)


def _validate_candidate_envelope(envelope: CouncilReviewEnvelope) -> None:
    now = datetime.now(timezone.utc)
    created = _timestamp(envelope.created_at, "envelope.created_at")
    verified = _timestamp(envelope.verified_at, "envelope.verified_at")
    expires = _timestamp(envelope.expires_at, "envelope.expires_at")
    if created > now or verified > now:
        raise CouncilReviewRoundRegistrationBlocked(
            "A candidate review envelope cannot contain future timestamps."
        )
    if verified < created:
        raise CouncilReviewRoundRegistrationBlocked(
            "Envelope verification cannot predate envelope creation."
        )
    if (now - verified).total_seconds() > _MAX_ENVELOPE_AGE_SECONDS:
        raise CouncilReviewRoundRegistrationBlocked(
            "The candidate review envelope is older than the five-minute freshness window."
        )
    if expires <= now:
        raise CouncilReviewRoundRegistrationBlocked(
            "The candidate review envelope has expired."
        )


def _validate_read_token(read_token: str) -> None:
    if (
        not isinstance(read_token, str)
        or not read_token
        or len(read_token) > 4096
        or any(char.isspace() for char in read_token)
    ):
        raise CouncilReviewRoundRegistrationBlocked(
            "A bounded short-lived GitHub read token from the trusted credential broker is required."
        )


class CouncilReviewRoundRegistrationService:
    """Persist a round only after independently verified GitHub evidence agrees.

    This is a trusted in-process service, not an HTTP endpoint. A trusted candidate
    builder may discover the current PR source and exact successful workflow runs;
    the service then independently re-fetches source, CI/CodeQL and repository policy
    before persistence. Never accept an envelope, verifier result, policy version or
    identity from an untrusted client.

    The policy-verifier factory must construct a fresh single-use verifier with the
    short-lived read token for that call. The service never stores, returns or logs the
    token. No round/assignment/vote is persisted until the complete combined evidence
    has passed its cross-binding and freshness checks.
    """

    def __init__(
        self,
        *,
        ledger: CouncilReviewLedger,
        source_verifier: GitHubReviewSourceVerifier,
        check_verifier: GitHubActionsCheckInventoryVerifier,
        policy_verifier_factory: PolicyVerifierFactory,
        candidate_builder: CouncilReviewCandidateBuilder | None = None,
    ) -> None:
        if not isinstance(ledger, CouncilReviewLedger):
            raise TypeError("ledger must be a CouncilReviewLedger.")
        if not callable(getattr(source_verifier, "verify", None)):
            raise TypeError("source_verifier must expose a trusted verify method.")
        if not callable(getattr(check_verifier, "verify", None)):
            raise TypeError("check_verifier must expose a trusted verify method.")
        if not callable(policy_verifier_factory):
            raise TypeError("policy_verifier_factory must be callable.")
        if candidate_builder is not None and not callable(getattr(candidate_builder, "build", None)):
            raise TypeError("candidate_builder must expose a trusted build method.")
        self._ledger = ledger
        self._source_verifier = source_verifier
        self._check_verifier = check_verifier
        self._policy_verifier_factory = policy_verifier_factory
        self._candidate_builder = candidate_builder

    def register_current_pull_request(
        self,
        pull_request_number: int,
        *,
        read_token: str,
        round_id: str | None = None,
    ) -> dict[str, Any]:
        """Discover the current PR envelope, then independently verify and register it.

        This is the integrated trusted path for server-side callers. The PR number is
        the only caller-supplied source selector; repository identity, SHAs, manifest,
        run IDs and evidence digests are fetched and constructed by the builder.
        """
        if self._candidate_builder is None:
            raise CouncilReviewRoundRegistrationBlocked(
                "A trusted CouncilReviewCandidateBuilder is not configured."
            )
        _validate_read_token(read_token)
        try:
            envelope = self._candidate_builder.build(
                pull_request_number,
                round_id=round_id,
                authorization_token=read_token,
            )
        except CouncilReviewCandidateBuildBlocked:
            raise CouncilReviewRoundRegistrationBlocked(
                "Trusted candidate preparation rejected the current PR source or workflow identity."
            ) from None
        except CouncilReviewCandidateBuildUnavailable:
            raise CouncilReviewRoundRegistrationUnavailable(
                "Trusted candidate preparation could not retrieve a complete current source/check inventory."
            ) from None
        except Exception as exc:
            raise CouncilReviewRoundRegistrationUnavailable(
                f"Trusted candidate preparation failed: {type(exc).__name__}."
            ) from None
        if not isinstance(envelope, CouncilReviewEnvelope):
            raise CouncilReviewRoundRegistrationBlocked(
                "The trusted candidate builder did not return a validated CouncilReviewEnvelope."
            )
        return self.register(envelope, read_token=read_token)

    def register(
        self,
        envelope: CouncilReviewEnvelope,
        *,
        read_token: str,
    ) -> dict[str, Any]:
        """Verify current GitHub evidence and append one immutable review round."""
        if not isinstance(envelope, CouncilReviewEnvelope):
            raise CouncilReviewRoundRegistrationBlocked(
                "A validated candidate CouncilReviewEnvelope is required."
            )
        _validate_candidate_envelope(envelope)
        _validate_read_token(read_token)

        try:
            source = self._source_verifier.verify(
                envelope,
                authorization_token=read_token,
            )
        except Exception as exc:
            raise CouncilReviewRoundRegistrationUnavailable(
                f"Current GitHub source verification failed: {type(exc).__name__}."
            ) from None
        if not isinstance(source, VerifiedGitHubSourceEvidence):
            raise CouncilReviewRoundRegistrationUnavailable(
                "The source verifier did not return typed verified GitHub source evidence."
            )

        try:
            checks = self._check_verifier.verify(
                envelope,
                authorization_token=read_token,
            )
        except Exception as exc:
            raise CouncilReviewRoundRegistrationUnavailable(
                f"Current GitHub CI/CodeQL verification failed: {type(exc).__name__}."
            ) from None
        if not isinstance(checks, VerifiedGitHubCheckInventory):
            raise CouncilReviewRoundRegistrationUnavailable(
                "The check verifier did not return typed verified CI/CodeQL evidence."
            )

        try:
            policy_verifier = self._policy_verifier_factory(read_token)
            if not callable(getattr(policy_verifier, "verify", None)):
                raise TypeError("policy verifier factory returned an invalid verifier")
            policy = policy_verifier.verify(envelope)
        except Exception as exc:
            raise CouncilReviewRoundRegistrationUnavailable(
                f"Current repository-ruleset/deployment verification failed: {type(exc).__name__}."
            ) from None
        if not isinstance(policy, VerifiedGitHubRepositoryPolicy):
            raise CouncilReviewRoundRegistrationUnavailable(
                "The policy verifier did not return typed ruleset/deployment evidence."
            )

        try:
            combined = combine_verified_council_evidence(
                envelope,
                source=source,
                checks=checks,
                policy=policy,
            )
            combined.assert_matches(envelope)
        except CouncilReviewEvidenceError:
            raise CouncilReviewRoundRegistrationBlocked(
                "The source, CI/CodeQL and repository-policy evidence do not form one exact fresh snapshot."
            ) from None
        except Exception as exc:
            raise CouncilReviewRoundRegistrationBlocked(
                f"Combined council evidence could not be validated: {type(exc).__name__}."
            ) from None

        # Verifier calls are sequential and may take time. Recheck the candidate
        # envelope immediately before the append-only round creation.
        _validate_candidate_envelope(envelope)
        try:
            self._ledger.create_round(
                envelope,
                policy_version=_POLICY_VERSION,
                created_by=_SERVICE_ACTOR,
            )
        except CouncilReviewConflict:
            raise CouncilReviewRoundRegistrationBlocked(
                "This immutable round ID has already been registered; create a new round."
            ) from None
        except CouncilReviewLedgerError:
            raise CouncilReviewRoundRegistrationUnavailable(
                "The verified council round could not be persisted."
            ) from None

        return {
            "schema_version": 1,
            "status": "registered",
            "round_id": envelope.round_id,
            "envelope_sha256": envelope.sha256,
            "policy_version": _POLICY_VERSION,
            "admission_evidence_sha256": combined.sha256,
            "source_evidence_sha256": combined.source_evidence_sha256,
            "check_inventory_sha256": combined.check_inventory_sha256,
            "policy_evidence_sha256": combined.policy_evidence_sha256,
            "ci_run_id": combined.ci_run_id,
            "ci_run_attempt": combined.ci_run_attempt,
            "codeql_run_id": combined.codeql_run_id,
            "codeql_run_attempt": combined.codeql_run_attempt,
            "ruleset_id": combined.ruleset_id,
            "deployment_inventory_complete": combined.deployment_inventory_complete,
            "candidate_head_deployment_ids": list(combined.candidate_head_deployment_ids),
            "assignments_created": False,
            "votes_created": False,
            "model_execution_proven": False,
            "merge_authorized": False,
            "deployment_authorized": False,
        }
