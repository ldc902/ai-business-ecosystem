from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

import httpx

from .council_review_envelope import CouncilReviewEnvelope
from .council_review_evidence import (
    VerifiedCouncilReviewEvidence,
    combine_verified_council_evidence,
)
from .github_actions_review_checks import (
    GitHubActionsCheckInventoryVerifier,
    _STAGE98_CODEQL_WORKFLOW_ID,
)
from .github_actions_review_policy import GitHubRepositoryPolicyVerifier
from .github_actions_review_source import GitHubReviewSourceVerifier
from .github_app_installation_token import GitHubAppInstallationToken

_REPOSITORY_RE = re.compile(r"^[A-Za-z0-9_.-]{1,39}/[A-Za-z0-9_.-]{1,100}$")
_REQUIRED_READ_PERMISSIONS = {
    "actions": "read",
    "checks": "read",
    "contents": "read",
    "deployments": "read",
    "metadata": "read",
    "pull_requests": "read",
}


class GitHubCouncilReviewEvidenceLoaderError(ValueError):
    """The requested source-bound repository evidence cannot be trusted."""


class GitHubCouncilReviewEvidenceLoaderUnavailable(RuntimeError):
    """The GitHub token or evidence services are unavailable."""


class GitHubCouncilReviewEvidenceLoader:
    """One-shot composition of exact source, CI/CodeQL and repository-policy verifiers.

    One single-repository read-only GitHub App token is minted per load operation and
    shared only with the three bounded GET-only evidence verifiers. The token is never
    read from request input, stored on this loader, cached, retried or persisted. The
    broker and private-key supplier must be configured by the trusted host; this class
    does not create an App, retrieve secrets, mount the Council API or enable reviewer
    workflows.
    """

    def __init__(
        self,
        *,
        repository_full_name: str,
        repository_id: str | int,
        repository_node_id: str,
        token_broker: Any,
        timeout_seconds: float = 8.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if (
            not isinstance(repository_full_name, str)
            or not _REPOSITORY_RE.fullmatch(repository_full_name)
        ):
            raise ValueError("repository_full_name must be a GitHub owner/repository slug.")
        if (
            isinstance(repository_id, bool)
            or not str(repository_id).isdigit()
            or int(repository_id) < 1
        ):
            raise ValueError("repository_id must be a positive integer.")
        if not isinstance(repository_node_id, str) or not repository_node_id.strip():
            raise ValueError("repository_node_id must be non-empty.")
        if not callable(getattr(token_broker, "issue", None)):
            raise TypeError("token_broker must expose a trusted issue() method.")
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not 1.0 <= float(timeout_seconds) <= 20.0
        ):
            raise ValueError("timeout_seconds must be between 1 and 20 seconds.")

        self.repository_full_name = repository_full_name
        self.repository_id = int(repository_id)
        self.repository_node_id = repository_node_id
        self._token_broker = token_broker
        self.timeout_seconds = float(timeout_seconds)
        self._transport = transport

    def _issue_read_token(self) -> str:
        try:
            issued = self._token_broker.issue()
        except Exception:
            raise GitHubCouncilReviewEvidenceLoaderUnavailable(
                "The trusted GitHub read-token broker could not issue a repository token."
            ) from None

        if not isinstance(issued, GitHubAppInstallationToken):
            raise GitHubCouncilReviewEvidenceLoaderError(
                "The trusted token broker returned an unverified token record."
            )
        expires_at = issued.expires_at
        if (
            not isinstance(expires_at, datetime)
            or expires_at.tzinfo is None
            or expires_at.utcoffset() is None
        ):
            raise GitHubCouncilReviewEvidenceLoaderError(
                "The GitHub read-token expiry is not timezone-aware."
            )
        remaining = (expires_at.astimezone(timezone.utc) - datetime.now(timezone.utc)).total_seconds()
        if remaining <= 30 or remaining > 3660:
            raise GitHubCouncilReviewEvidenceLoaderUnavailable(
                "The GitHub read token is expired or outside the permitted lifetime."
            )
        if (
            issued.repository_full_name.casefold() != self.repository_full_name.casefold()
            or issued.repository_id != self.repository_id
            or isinstance(issued.installation_id, bool)
            or not isinstance(issued.installation_id, int)
            or issued.installation_id < 1
            or dict(issued.permissions) != _REQUIRED_READ_PERMISSIONS
            or not isinstance(issued.access_token, str)
            or not 8 <= len(issued.access_token) <= 8192
            or not issued.access_token.isascii()
            or any(char.isspace() or ord(char) < 33 or ord(char) == 127 for char in issued.access_token)
        ):
            raise GitHubCouncilReviewEvidenceLoaderError(
                "The GitHub read token is not restricted to the configured repository and read-only permissions."
            )
        return issued.access_token

    def issue_read_token(self) -> str:
        """Mint and validate one owner-registration token without caching it."""
        return self._issue_read_token()

    def __call__(
        self,
        envelope: CouncilReviewEnvelope,
    ) -> VerifiedCouncilReviewEvidence:
        if not isinstance(envelope, CouncilReviewEnvelope):
            raise TypeError("envelope must be a validated CouncilReviewEnvelope.")
        if (
            envelope.repository_full_name.casefold() != self.repository_full_name.casefold()
            or envelope.repository_node_id != self.repository_node_id
            or envelope.head_repository_full_name.casefold() != self.repository_full_name.casefold()
            or envelope.head_repository_node_id != self.repository_node_id
        ):
            raise GitHubCouncilReviewEvidenceLoaderError(
                "The evidence envelope is not bound to the configured first-party repository."
            )

        token = self._issue_read_token()
        try:
            source_verifier = GitHubReviewSourceVerifier(
                repository_full_name=self.repository_full_name,
                repository_id=self.repository_id,
                repository_node_id=self.repository_node_id,
                timeout_seconds=self.timeout_seconds,
                transport=self._transport,
            )
            source = source_verifier.verify(
                envelope,
                authorization_token=token,
            )
            check_verifier = GitHubActionsCheckInventoryVerifier(
                repository_full_name=self.repository_full_name,
                repository_id=self.repository_id,
                repository_node_id=self.repository_node_id,
                codeql_workflow_id=_STAGE98_CODEQL_WORKFLOW_ID,
                timeout_seconds=self.timeout_seconds,
                transport=self._transport,
            )
            checks = check_verifier.verify(
                envelope,
                authorization_token=token,
            )
            policy_verifier = GitHubRepositoryPolicyVerifier(
                repository_full_name=self.repository_full_name,
                repository_id=self.repository_id,
                repository_node_id=self.repository_node_id,
                timeout_seconds=self.timeout_seconds,
                authorization_token=token,
                transport=self._transport,
            )
            policy = policy_verifier.verify(envelope)
            return combine_verified_council_evidence(
                envelope,
                source=source,
                checks=checks,
                policy=policy,
            )
        finally:
            token = ""

