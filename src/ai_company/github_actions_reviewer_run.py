from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Mapping
from urllib.parse import urlsplit

import httpx

from .council_review_envelope import CouncilReviewEnvelope
from .github_actions_oidc import VerifiedReviewerWorkflowIdentity

_API_BASE = "https://api.github.com"
_API_VERSION = "2022-11-28"
_MAX_RESPONSE_BYTES = 512 * 1024
_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_REPOSITORY_RE = re.compile(r"^[A-Za-z0-9_.-]{1,39}/[A-Za-z0-9_.-]{1,100}$")
_EXPECTED_WORKFLOW_PATH = ".github/workflows/council-review-dispatch.yml"
_EXPECTED_WORKFLOW_NAME = "Council reviewer admission dispatch (no model execution or vote)"


class GitHubReviewerRunVerificationError(ValueError):
    """GitHub Actions run or PR evidence does not bind to the OIDC reviewer identity."""


class GitHubReviewerRunUnavailable(RuntimeError):
    """GitHub REST API evidence could not be retrieved safely."""


def _fail(message: str) -> None:
    raise GitHubReviewerRunVerificationError(message)


def _strict_json(raw: bytes, *, field: str) -> dict[str, Any]:
    if not isinstance(raw, bytes) or not raw or len(raw) > _MAX_RESPONSE_BYTES:
        _fail(f"{field} response is empty or exceeds its size limit.")

    def reject_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                _fail(f"{field} response has duplicate JSON keys.")
            result[key] = value
        return result

    try:
        value = json.loads(
            raw.decode("utf-8", "strict"),
            object_pairs_hook=reject_duplicates,
            parse_constant=lambda _value: _fail(f"{field} response contains a non-finite number."),
        )
    except GitHubReviewerRunVerificationError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError, RecursionError):
        raise GitHubReviewerRunUnavailable(f"{field} response is malformed JSON.") from None
    if not isinstance(value, dict):
        raise GitHubReviewerRunUnavailable(f"{field} response must be a JSON object.")
    return value


def _required_text(value: Any, field: str, *, maximum: int = 512) -> str:
    if (
        not isinstance(value, str)
        or not value
        or value != value.strip()
        or len(value) > maximum
        or any(ord(char) < 32 or ord(char) == 127 for char in value)
    ):
        _fail(f"{field} is malformed.")
    return value


def _positive_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        _fail(f"{field} must be a positive integer.")
    return value


def _repo_identity(value: Any, *, field: str, full_name: str, repository_id: str) -> None:
    if not isinstance(value, Mapping):
        _fail(f"{field} repository identity is missing.")
    name = _required_text(value.get("full_name"), f"{field}.full_name", maximum=140)
    repo_id = value.get("id")
    if isinstance(repo_id, bool) or str(repo_id) != repository_id:
        _fail(f"{field} repository ID does not match the registered repository.")
    if name.casefold() != full_name.casefold():
        _fail(f"{field} repository name does not match the registered repository.")

def _repo_reference_identity(
    value: Any, *, field: str, full_name: str, repository_id: str
) -> None:
    """Validate the compact repository object embedded in Actions PR associations."""
    if not isinstance(value, Mapping):
        _fail(f"{field} repository identity is missing.")
    repo_id = value.get("id")
    if isinstance(repo_id, bool) or str(repo_id) != repository_id:
        _fail(f"{field} repository ID does not match the registered repository.")
    expected_name = full_name.rsplit("/", 1)[1]
    name = _required_text(value.get("name"), f"{field}.name", maximum=100)
    if name.casefold() != expected_name.casefold():
        _fail(f"{field} repository name does not match the registered repository.")
    api_url = value.get("url")
    if api_url is not None:
        expected_url = f"https://api.github.com/repos/{full_name}"
        if api_url != expected_url:
            _fail(f"{field} repository API URL does not match the registered repository.")


def _validate_actions_run_url(value: Any, *, repository: str, run_id: int) -> str:
    url = _required_text(value, "workflow run html_url", maximum=512)
    try:
        parsed = urlsplit(url)
    except ValueError:
        _fail("Workflow run URL is malformed.")
    expected_path = f"/{repository}/actions/runs/{run_id}"
    if (
        parsed.scheme != "https"
        or parsed.hostname != "github.com"
        or parsed.port is not None
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path.rstrip("/") != expected_path
        or parsed.query
        or parsed.fragment
    ):
        _fail("Workflow run URL does not identify the expected GitHub Actions run.")
    return f"https://github.com{expected_path}"


@dataclass(frozen=True, slots=True)
class VerifiedReviewerRunPRBinding:
    """Read-only proof that a verified OIDC workflow run is tied to one current PR."""

    repository_full_name: str
    repository_id: str
    pull_request_number: int
    pull_request_url: str
    workflow_run_id: int
    workflow_run_attempt: int
    workflow_run_url: str
    workflow_id: int
    workflow_path: str
    workflow_name: str
    event: str
    status: str
    caller_sha: str
    base_ref: str
    base_sha: str
    head_ref: str
    head_sha: str
    source_repository_full_name: str
    source_repository_id: str
    envelope_sha256: str
    verified_at: str
    evidence_sha256: str


class GitHubActionsReviewerRunVerifier:
    """Bind OIDC identity to GitHub's own in-progress Actions run and current PR.

    This read-only adapter does not fetch changed-file trees, CI/CodeQL/deployments or
    verify model execution receipts. Missing or ambiguous PR association, forks, stale
    source SHAs, completed runs and API failures fail closed.
    """

    def __init__(
        self,
        *,
        repository_full_name: str,
        repository_id: str | int,
        workflow_id: int,
        timeout_seconds: float = 8.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not isinstance(repository_full_name, str) or not _REPOSITORY_RE.fullmatch(
            repository_full_name
        ):
            raise ValueError("repository_full_name must be a GitHub owner/repository slug.")
        self.repository_full_name = repository_full_name
        if isinstance(repository_id, bool) or not str(repository_id).isdigit() or int(repository_id) < 1:
            raise ValueError("repository_id must be a positive GitHub repository ID.")
        self.repository_id = str(repository_id)
        self.workflow_id = _positive_int(workflow_id, "workflow_id")
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not 1.0 <= float(timeout_seconds) <= 20.0
        ):
            raise ValueError("timeout_seconds must be between 1 and 20 seconds.")
        self.timeout_seconds = float(timeout_seconds)
        self._transport = transport

    def _get_json(self, endpoint: str, *, label: str) -> dict[str, Any]:
        try:
            with httpx.Client(
                timeout=self.timeout_seconds,
                follow_redirects=False,
                trust_env=False,
                transport=self._transport,
                headers={
                    "Accept": "application/vnd.github+json",
                    "X-GitHub-Api-Version": _API_VERSION,
                    "User-Agent": "ai-business-ecosystem-reviewer-run-verifier",
                },
            ) as client:
                response = client.get(f"{_API_BASE}{endpoint}")
        except (httpx.HTTPError, OSError, ValueError):
            raise GitHubReviewerRunUnavailable(
                f"{label} could not be retrieved from GitHub."
            ) from None
        if response.status_code in {403, 404, 429, 500, 502, 503, 504}:
            raise GitHubReviewerRunUnavailable(
                f"{label} is unavailable, inaccessible or rate-limited."
            )
        if response.status_code != 200:
            raise GitHubReviewerRunUnavailable(f"{label} returned an unexpected HTTP status.")
        return _strict_json(response.content, field=label)

    def verify(
        self,
        identity: VerifiedReviewerWorkflowIdentity,
        envelope: CouncilReviewEnvelope,
        *,
        verified_at: str | None = None,
    ) -> VerifiedReviewerRunPRBinding:
        if not isinstance(identity, VerifiedReviewerWorkflowIdentity):
            _fail("A validated GitHub OIDC reviewer identity is required.")
        if not isinstance(envelope, CouncilReviewEnvelope):
            _fail("A validated source-bound CouncilReviewEnvelope is required.")
        if (
            identity.repository_full_name.casefold() != self.repository_full_name.casefold()
            or identity.repository_id != self.repository_id
            or identity.pull_request_number != envelope.pull_request_number
            or identity.repository_full_name.casefold() != envelope.repository_full_name.casefold()
            or identity.head_ref != envelope.head_ref
            or identity.base_ref != envelope.base_ref
        ):
            _fail("OIDC reviewer identity does not match the immutable review envelope.")
        run_id = _positive_int(identity.workflow_run_id, "workflow_run_id")
        run_attempt = _positive_int(identity.workflow_run_attempt, "workflow_run_attempt")

        run = self._get_json(
            f"/repos/{self.repository_full_name}/actions/runs/{run_id}",
            label="GitHub workflow run",
        )
        pr = self._get_json(
            f"/repos/{self.repository_full_name}/pulls/{envelope.pull_request_number}",
            label="GitHub pull request",
        )

        if _positive_int(run.get("id"), "workflow run id") != run_id:
            _fail("GitHub returned a different workflow run ID.")
        if _positive_int(run.get("run_attempt"), "workflow run attempt") != run_attempt:
            _fail("GitHub workflow run attempt does not match the OIDC token.")
        if _positive_int(run.get("workflow_id"), "workflow ID") != self.workflow_id:
            _fail("Workflow run ID does not match the configured dispatcher workflow.")
        if run.get("path") != _EXPECTED_WORKFLOW_PATH or run.get("name") != _EXPECTED_WORKFLOW_NAME:
            _fail("Workflow run did not use the pinned reviewer dispatcher path and name.")
        if run.get("event") != "pull_request":
            _fail("Reviewer workflow run was not triggered by pull_request.")
        if run.get("status") != "in_progress" or run.get("conclusion") not in {None, ""}:
            _fail("Reviewer workflow run is not currently in progress.")
        _repo_identity(run.get("repository"), field="workflow run base", full_name=self.repository_full_name, repository_id=self.repository_id)
        _repo_identity(run.get("head_repository"), field="workflow run head", full_name=self.repository_full_name, repository_id=self.repository_id)
        run_head_sha = _required_text(run.get("head_sha"), "workflow run head_sha", maximum=40)
        if not _SHA_RE.fullmatch(run_head_sha) or run_head_sha != envelope.head_sha:
            _fail("Workflow run source SHA does not match the immutable PR head.")
        if run.get("head_branch") != envelope.head_ref:
            _fail("Workflow run source branch does not match the PR head ref.")
        run_url = _validate_actions_run_url(run.get("html_url"), repository=self.repository_full_name, run_id=run_id)

        number = _positive_int(pr.get("number"), "pull request number")
        if number != envelope.pull_request_number:
            _fail("GitHub returned a different pull request number.")
        if pr.get("state") != "open":
            _fail("Only an open pull request can receive a council reviewer assignment.")
        base = pr.get("base")
        head = pr.get("head")
        if not isinstance(base, Mapping) or not isinstance(head, Mapping):
            _fail("Pull request base/head source metadata is incomplete.")
        if base.get("ref") != envelope.base_ref or base.get("sha") != envelope.base_sha:
            _fail("Pull request base ref or SHA changed since the review envelope was created.")
        if head.get("ref") != envelope.head_ref or head.get("sha") != envelope.head_sha:
            _fail("Pull request head ref or SHA changed since the review envelope was created.")
        _repo_identity(base.get("repo"), field="pull request base", full_name=self.repository_full_name, repository_id=self.repository_id)
        _repo_identity(head.get("repo"), field="pull request head", full_name=self.repository_full_name, repository_id=self.repository_id)
        pr_url = _required_text(pr.get("html_url"), "pull request html_url", maximum=512)
        expected_pr_url = f"https://github.com/{self.repository_full_name}/pull/{number}"
        if pr_url != expected_pr_url:
            _fail("Pull request URL does not match the registered repository and number.")

        associated = run.get("pull_requests")
        if not isinstance(associated, list) or len(associated) != 1 or not isinstance(associated[0], dict):
            _fail("Workflow run does not identify exactly one pull request.")
        run_pr = associated[0]
        if _positive_int(run_pr.get("number"), "workflow run pull request number") != number:
            _fail("Workflow run's associated pull request number does not match.")
        for side, expected_side in (("head", head), ("base", base)):
            actual_side = run_pr.get(side)
            if not isinstance(actual_side, Mapping):
                _fail(f"Workflow run is missing pull request {side} metadata.")
            if actual_side.get("ref") != expected_side.get("ref") or actual_side.get("sha") != expected_side.get("sha"):
                _fail(f"Workflow run's pull request {side} metadata is stale or mismatched.")
            _repo_reference_identity(
                actual_side.get("repo"),
                field=f"workflow run pull request {side}",
                full_name=self.repository_full_name,
                repository_id=self.repository_id,
            )

        observed = verified_at or datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")
        _required_text(observed, "verified_at", maximum=64)
        selected = {
            "repository_full_name": self.repository_full_name,
            "repository_id": self.repository_id,
            "pull_request_number": number,
            "pull_request_url": pr_url,
            "workflow_run_id": run_id,
            "workflow_run_attempt": run_attempt,
            "workflow_run_url": run_url,
            "workflow_id": self.workflow_id,
            "workflow_path": _EXPECTED_WORKFLOW_PATH,
            "workflow_name": _EXPECTED_WORKFLOW_NAME,
            "event": "pull_request",
            "status": "in_progress",
            "caller_sha": identity.caller_sha,
            "base_ref": envelope.base_ref,
            "base_sha": envelope.base_sha,
            "head_ref": envelope.head_ref,
            "head_sha": envelope.head_sha,
            "envelope_sha256": envelope.sha256,
        }
        evidence_sha256 = hashlib.sha256(
            json.dumps(selected, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
        ).hexdigest()
        return VerifiedReviewerRunPRBinding(
            repository_full_name=self.repository_full_name,
            repository_id=self.repository_id,
            pull_request_number=number,
            pull_request_url=pr_url,
            workflow_run_id=run_id,
            workflow_run_attempt=run_attempt,
            workflow_run_url=run_url,
            workflow_id=self.workflow_id,
            workflow_path=_EXPECTED_WORKFLOW_PATH,
            workflow_name=_EXPECTED_WORKFLOW_NAME,
            event="pull_request",
            status="in_progress",
            caller_sha=identity.caller_sha,
            base_ref=envelope.base_ref,
            base_sha=envelope.base_sha,
            head_ref=envelope.head_ref,
            head_sha=envelope.head_sha,
            source_repository_full_name=self.repository_full_name,
            source_repository_id=self.repository_id,
            envelope_sha256=envelope.sha256,
            verified_at=observed,
            evidence_sha256=evidence_sha256,
        )
