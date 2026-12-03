from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit

import httpx


_API_BASE = "https://api.github.com"
_EXPECTED_WORKFLOW_PATH = ".github/workflows/ci.yml"
_EXPECTED_WORKFLOW_NAME = "CI"
_EXPECTED_JOBS = ("test (3.11)", "test (3.12)")
_REQUIRED_STEPS = (
    "Install project and test dependencies",
    "Compile source",
    "Run tests",
)
_OWNER_RE = re.compile(r"^[A-Za-z0-9-]{1,39}$")
_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")
_SHA_RE = re.compile(r"^[0-9a-f]{40}$")


class GitHubActionsVerificationError(ValueError):
    """A GitHub Actions run did not satisfy the repository's CI verification profile."""


class GitHubActionsUnavailable(RuntimeError):
    """The public GitHub Actions API could not be read safely."""


@dataclass(frozen=True)
class VerifiedGitHubActionsRun:
    repository_full_name: str
    workflow_run_id: int
    workflow_run_url: str
    workflow_id: int
    workflow_name: str
    workflow_path: str
    event: str
    head_branch: str
    head_sha: str
    status: str
    conclusion: str
    run_attempt: int
    run_created_at: str
    run_updated_at: str
    job_names: tuple[str, ...]
    jobs_sha256: str
    verification_sha256: str
    verified_at: str


def repository_full_name(repository_url: str) -> str:
    """Extract one public github.com owner/repository slug without accepting arbitrary hosts."""
    if not isinstance(repository_url, str) or not repository_url.strip():
        raise GitHubActionsVerificationError("A registered GitHub repository URL is required.")
    try:
        parsed = urlsplit(repository_url)
        port = parsed.port
    except ValueError:
        raise GitHubActionsVerificationError("Registered repository URL is invalid.") from None
    if (
        parsed.scheme != "https"
        or parsed.hostname is None
        or parsed.hostname.lower() != "github.com"
        or parsed.username is not None
        or parsed.password is not None
        or port is not None
        or parsed.query
        or parsed.fragment
    ):
        raise GitHubActionsVerificationError("Only public HTTPS github.com repositories are supported.")
    segments = [segment for segment in parsed.path.split("/") if segment]
    if len(segments) != 2:
        raise GitHubActionsVerificationError("Repository URL must identify exactly one owner and repository.")
    owner, repository = segments
    if repository.endswith(".git"):
        repository = repository[:-4]
    if not _OWNER_RE.fullmatch(owner) or not _REPO_RE.fullmatch(repository):
        raise GitHubActionsVerificationError("Registered GitHub repository identity is malformed.")
    if repository in {".", ".."}:
        raise GitHubActionsVerificationError("Registered GitHub repository identity is malformed.")
    return f"{owner}/{repository}"


def _positive_integer(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise GitHubActionsVerificationError(f"GitHub response has an invalid {field}.")
    return value


def _required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise GitHubActionsVerificationError(f"GitHub response has an invalid {field}.")
    return value


def _canonical_sha256(value: Any, field: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise GitHubActionsVerificationError(f"GitHub response has an invalid {field}.")
    return value


def _validate_run_url(value: Any, *, repository: str, run_id: int) -> str:
    url = _required_text(value, "workflow run URL")
    parsed = urlsplit(url)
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
        raise GitHubActionsVerificationError("GitHub workflow run URL does not match the verified run identity.")
    return f"https://github.com{expected_path}"


class GitHubActionsRunVerifier:
    """Read-only verifier for this project's two-version GitHub Actions CI workflow.

    It uses unauthenticated GitHub REST API reads for public repositories only. It does
    not trigger workflows, download artifacts, read logs, or access repository secrets.
    The returned result is API-metadata verification, not a signed artifact attestation.
    """

    def __init__(
        self,
        *,
        timeout_seconds: float = 8.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not 1.0 <= timeout_seconds <= 20.0
        ):
            raise ValueError("timeout_seconds must be between 1 and 20 seconds.")
        self.timeout_seconds = float(timeout_seconds)
        self._transport = transport

    def _get_json(self, client: httpx.Client, endpoint: str) -> dict[str, Any]:
        try:
            response = client.get(f"{_API_BASE}{endpoint}")
        except (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError):
            raise GitHubActionsUnavailable("GitHub Actions API request could not be completed.") from None
        if response.status_code in {403, 429, 500, 502, 503, 504}:
            raise GitHubActionsUnavailable(
                "GitHub Actions API is unavailable or rate-limited; retry after the API recovers."
            )
        if response.status_code == 404:
            raise GitHubActionsUnavailable("The public workflow run or its jobs were not found.")
        if response.status_code != 200:
            raise GitHubActionsUnavailable("GitHub Actions API returned an unexpected response.")
        try:
            payload = response.json()
        except (ValueError, json.JSONDecodeError):
            raise GitHubActionsUnavailable("GitHub Actions API returned invalid JSON.") from None
        if not isinstance(payload, dict):
            raise GitHubActionsUnavailable("GitHub Actions API returned an unexpected JSON shape.")
        return payload

    @staticmethod
    def _validate_jobs(
        payload: dict[str, Any],
        *,
        expected_run_id: int,
    ) -> tuple[tuple[str, ...], str]:
        total_count = payload.get("total_count")
        jobs = payload.get("jobs")
        if (
            isinstance(total_count, bool)
            or not isinstance(total_count, int)
            or total_count != len(_EXPECTED_JOBS)
            or not isinstance(jobs, list)
            or len(jobs) != total_count
        ):
            raise GitHubActionsVerificationError(
                "The CI run must expose exactly the Python 3.11 and Python 3.12 matrix jobs."
            )

        normalized_jobs: list[dict[str, Any]] = []
        found_names: set[str] = set()
        found_ids: set[int] = set()
        for job in jobs:
            if not isinstance(job, dict):
                raise GitHubActionsVerificationError("GitHub returned a malformed workflow job.")
            name = _required_text(job.get("name"), "job name")
            job_id = _positive_integer(job.get("id"), "job id")
            if _positive_integer(job.get("run_id"), "job run_id") != expected_run_id:
                raise GitHubActionsVerificationError("A CI job belongs to a different workflow run.")
            if name not in _EXPECTED_JOBS or name in found_names or job_id in found_ids:
                raise GitHubActionsVerificationError("CI job names or identities are not the required matrix.")
            found_names.add(name)
            found_ids.add(job_id)
            if job.get("status") != "completed" or job.get("conclusion") != "success":
                raise GitHubActionsVerificationError(f"Required CI job did not succeed: {name}.")
            steps = job.get("steps")
            if not isinstance(steps, list):
                raise GitHubActionsVerificationError(f"Required CI job has no readable step results: {name}.")
            step_map: dict[str, tuple[str, str]] = {}
            for step in steps:
                if not isinstance(step, dict):
                    continue
                step_name = step.get("name")
                if isinstance(step_name, str):
                    step_map[step_name] = (
                        str(step.get("status", "")),
                        str(step.get("conclusion", "")),
                    )
            normalized_steps: list[dict[str, str]] = []
            for required_step in _REQUIRED_STEPS:
                step_status = step_map.get(required_step)
                if step_status != ("completed", "success"):
                    raise GitHubActionsVerificationError(
                        f"Required CI step did not succeed: {name} / {required_step}."
                    )
                normalized_steps.append({
                    "name": required_step,
                    "status": step_status[0],
                    "conclusion": step_status[1],
                })
            normalized_jobs.append({
                "id": job_id,
                "name": name,
                "status": "completed",
                "conclusion": "success",
                "steps": normalized_steps,
            })

        if found_names != set(_EXPECTED_JOBS):
            raise GitHubActionsVerificationError("A required Python matrix job is missing.")
        normalized_jobs.sort(key=lambda item: item["name"])
        names = tuple(item["name"] for item in normalized_jobs)
        jobs_digest = hashlib.sha256(
            json.dumps(
                normalized_jobs,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
                allow_nan=False,
            ).encode("utf-8")
        ).hexdigest()
        return names, jobs_digest

    def verify(
        self,
        *,
        repository_url: str,
        workflow_run_id: int,
        expected_branch: str,
        expected_sha: str,
    ) -> VerifiedGitHubActionsRun:
        repository = repository_full_name(repository_url)
        run_id = _positive_integer(workflow_run_id, "workflow_run_id")
        branch = _required_text(expected_branch, "source branch")
        if not isinstance(expected_sha, str) or not _SHA_RE.fullmatch(expected_sha):
            raise GitHubActionsVerificationError("Expected source SHA must be a full 40-character lowercase commit SHA.")

        run_endpoint = f"/repos/{repository}/actions/runs/{run_id}"
        jobs_endpoint = (
            f"/repos/{repository}/actions/runs/{run_id}/jobs?filter=latest&per_page=100"
        )
        try:
            with httpx.Client(
                timeout=self.timeout_seconds,
                follow_redirects=False,
                trust_env=False,
                transport=self._transport,
                headers={
                    "Accept": "application/vnd.github+json",
                    "X-GitHub-Api-Version": "2022-11-28",
                    "User-Agent": "ai-business-ecosystem-ci-verifier",
                },
            ) as client:
                run = self._get_json(client, run_endpoint)
                jobs_payload = self._get_json(client, jobs_endpoint)
        except GitHubActionsVerificationError:
            raise
        except GitHubActionsUnavailable:
            raise
        except (httpx.HTTPError, OSError, ValueError):
            raise GitHubActionsUnavailable("GitHub Actions API could not be read safely.") from None

        actual_repository = run.get("repository")
        head_repository = run.get("head_repository")
        if run.get("id") != run_id:
            raise GitHubActionsVerificationError("GitHub returned a different workflow run ID.")
        if (
            not isinstance(actual_repository, dict)
            or not isinstance(head_repository, dict)
            or str(actual_repository.get("full_name", "")).casefold() != repository.casefold()
            or str(head_repository.get("full_name", "")).casefold() != repository.casefold()
        ):
            raise GitHubActionsVerificationError("Workflow run must originate from the registered repository, not a fork.")
        if run.get("path") != _EXPECTED_WORKFLOW_PATH or run.get("name") != _EXPECTED_WORKFLOW_NAME:
            raise GitHubActionsVerificationError("Workflow run did not use the required repository CI workflow.")
        if run.get("head_branch") != branch or run.get("head_sha") != expected_sha:
            raise GitHubActionsVerificationError("Workflow run branch or commit does not match the source-bound agent run.")
        if run.get("status") != "completed" or run.get("conclusion") != "success":
            raise GitHubActionsVerificationError("GitHub workflow run has not completed successfully.")
        if run.get("event") not in {"push", "pull_request"}:
            raise GitHubActionsVerificationError("Workflow run was triggered by an unsupported event.")

        workflow_id = _positive_integer(run.get("workflow_id"), "workflow_id")
        run_attempt = _positive_integer(run.get("run_attempt"), "run_attempt")
        run_url = _validate_run_url(
            run.get("html_url"),
            repository=repository,
            run_id=run_id,
        )
        created_at = _required_text(run.get("created_at"), "workflow run created_at")
        updated_at = _required_text(run.get("updated_at"), "workflow run updated_at")
        job_names, jobs_sha256 = self._validate_jobs(
            jobs_payload,
            expected_run_id=run_id,
        )

        selected = {
            "repository_full_name": repository,
            "workflow_run_id": run_id,
            "workflow_run_url": run_url,
            "workflow_id": workflow_id,
            "workflow_name": _EXPECTED_WORKFLOW_NAME,
            "workflow_path": _EXPECTED_WORKFLOW_PATH,
            "event": run["event"],
            "head_branch": branch,
            "head_sha": expected_sha,
            "status": "completed",
            "conclusion": "success",
            "run_attempt": run_attempt,
            "run_created_at": created_at,
            "run_updated_at": updated_at,
            "job_names": list(job_names),
            "jobs_sha256": jobs_sha256,
        }
        verification_sha256 = hashlib.sha256(
            json.dumps(
                selected,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
                allow_nan=False,
            ).encode("utf-8")
        ).hexdigest()
        return VerifiedGitHubActionsRun(
            repository_full_name=repository,
            workflow_run_id=run_id,
            workflow_run_url=run_url,
            workflow_id=workflow_id,
            workflow_name=_EXPECTED_WORKFLOW_NAME,
            workflow_path=_EXPECTED_WORKFLOW_PATH,
            event=run["event"],
            head_branch=branch,
            head_sha=expected_sha,
            status="completed",
            conclusion="success",
            run_attempt=run_attempt,
            run_created_at=created_at,
            run_updated_at=updated_at,
            job_names=job_names,
            jobs_sha256=jobs_sha256,
            verification_sha256=verification_sha256,
            verified_at=datetime.now(timezone.utc).isoformat(timespec="microseconds"),
        )
