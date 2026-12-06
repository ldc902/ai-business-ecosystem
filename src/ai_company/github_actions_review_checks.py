from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Mapping, Sequence

import httpx

from .council_review_envelope import CouncilReviewEnvelope, canonical_json_bytes

_API_BASE = "https://api.github.com"
_API_VERSION = "2022-11-28"
_MAX_RESPONSE_BYTES = 2 * 1024 * 1024
_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_REPOSITORY_RE = re.compile(r"^[A-Za-z0-9_.-]{1,39}/[A-Za-z0-9_.-]{1,100}$")

_CI_WORKFLOW_ID = 432768155
_CI_WORKFLOW_PATH = ".github/workflows/ci.yml"
_CI_WORKFLOW_NAME = "CI"
_CODEQL_WORKFLOW_ID = 438678570
_CODEQL_WORKFLOW_PATH = "dynamic/github-code-scanning/codeql"
_STAGE98_CODEQL_WORKFLOW_ID = 442953007
_STAGE98_CODEQL_WORKFLOW_PATH = ".github/workflows/stage-98-codeql.yml"
_STAGE98_CODEQL_WORKFLOW_NAME = "Stage 98 exact-head CodeQL"
_STAGE98_CODEQL_BRANCH = "feat/stage-98-council-enable-2026-12-06"
_STAGE98_CODEQL_REQUIRED_STEPS = (
    "Perform CodeQL analysis",
    "Summarize local SARIF findings",
    "Retain SARIF artifact for independent review",
)
_STAGE98_CODEQL_ARTIFACT_NAMES = (
    "stage-98-codeql-python",
    "stage-98-codeql-javascript-typescript",
    "stage-98-codeql-actions",
)

_CI_JOB_NAMES = (
    "test (ubuntu-latest, 3.11)",
    "test (ubuntu-latest, 3.12)",
    "test (macos-latest, 3.11)",
    "test (macos-latest, 3.12)",
    "test (windows-latest, 3.11)",
    "test (windows-latest, 3.12)",
)
_CODEQL_JOB_NAMES = (
    "Analyze (python)",
    "Analyze (actions)",
    "Analyze (javascript-typescript)",
)
_CI_REQUIRED_STEPS = (
    "Install project and test dependencies",
    "Compile source",
    "Run tests",
)
_CODEQL_REQUIRED_STEPS = ("Perform CodeQL Analysis",)


class GitHubCheckInventoryError(ValueError):
    """A required CI/CodeQL run does not match the exact immutable PR source."""


class GitHubCheckInventoryUnavailable(RuntimeError):
    """GitHub check-run evidence is inaccessible, incomplete or rate-limited."""


def _fail(message: str) -> None:
    raise GitHubCheckInventoryError(message)


def _strict_json(raw: bytes, *, label: str) -> Any:
    if not isinstance(raw, bytes) or not raw or len(raw) > _MAX_RESPONSE_BYTES:
        raise GitHubCheckInventoryUnavailable(
            f"{label} is empty or exceeds its configured response limit."
        )

    def reject_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                _fail(f"{label} contains duplicate JSON keys.")
            result[key] = value
        return result

    try:
        return json.loads(
            raw.decode("utf-8", "strict"),
            object_pairs_hook=reject_duplicates,
            parse_constant=lambda _value: _fail(f"{label} contains a non-finite number."),
        )
    except GitHubCheckInventoryError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError, RecursionError):
        raise GitHubCheckInventoryUnavailable(f"{label} is malformed JSON.") from None


def _text(value: Any, field: str, *, maximum: int = 512) -> str:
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


def _sha(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _SHA_RE.fullmatch(value):
        _fail(f"{field} must be a full lowercase Git SHA-1 object ID.")
    return value


def _timestamp(value: Any, field: str) -> str:
    text = _text(value, field, maximum=64)
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        _fail(f"{field} must be an RFC 3339 timestamp.")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        _fail(f"{field} must include a timezone offset.")
    return parsed.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _repo_full(value: Any, *, field: str, repository: str, repository_id: str, node_id: str) -> None:
    if not isinstance(value, Mapping):
        _fail(f"{field} repository identity is missing.")
    if _text(value.get("full_name"), f"{field}.full_name", maximum=140).casefold() != repository.casefold():
        _fail(f"{field} repository full name does not match the registered repository.")
    repo_id = value.get("id")
    if isinstance(repo_id, bool) or str(repo_id) != repository_id:
        _fail(f"{field} repository ID does not match the registered repository.")
    if value.get("node_id") != node_id:
        _fail(f"{field} repository node ID does not match the registered repository.")


def _repo_compact(value: Any, *, field: str, repository: str, repository_id: str) -> None:
    if not isinstance(value, Mapping):
        _fail(f"{field} compact repository identity is missing.")
    repo_id = value.get("id")
    if isinstance(repo_id, bool) or str(repo_id) != repository_id:
        _fail(f"{field} repository ID does not match.")
    expected_name = repository.rsplit("/", 1)[-1]
    if _text(value.get("name"), f"{field}.name", maximum=100).casefold() != expected_name.casefold():
        _fail(f"{field} repository name does not match.")
    expected_url = f"{_API_BASE}/repos/{repository}"
    if value.get("url") is not None and value.get("url") != expected_url:
        _fail(f"{field} repository API URL does not match.")


@dataclass(frozen=True, slots=True)
class VerifiedWorkflowRun:
    run_id: int
    run_attempt: int
    workflow_id: int
    workflow_path: str
    workflow_name: str
    event: str
    status: str
    conclusion: str
    head_sha: str
    head_branch: str
    repository_id: str
    repository_node_id: str
    repository_full_name: str
    created_at: str
    updated_at: str
    completed_at: str
    associated_pull_requests: tuple[dict[str, Any], ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "run_attempt": self.run_attempt,
            "workflow_id": self.workflow_id,
            "workflow_path": self.workflow_path,
            "workflow_name": self.workflow_name,
            "event": self.event,
            "status": self.status,
            "conclusion": self.conclusion,
            "head_sha": self.head_sha,
            "head_branch": self.head_branch,
            "repository_id": self.repository_id,
            "repository_node_id": self.repository_node_id,
            "repository_full_name": self.repository_full_name,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "completed_at": self.completed_at,
            "associated_pull_requests": list(self.associated_pull_requests),
        }


@dataclass(frozen=True, slots=True)
class VerifiedWorkflowStep:
    name: str
    status: str
    conclusion: str

    def to_dict(self) -> dict[str, str]:
        return {"name": self.name, "status": self.status, "conclusion": self.conclusion}


@dataclass(frozen=True, slots=True)
class VerifiedWorkflowJob:
    job_id: int
    run_id: int
    run_attempt: int
    name: str
    status: str
    conclusion: str
    required_steps: tuple[VerifiedWorkflowStep, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "run_id": self.run_id,
            "run_attempt": self.run_attempt,
            "name": self.name,
            "status": self.status,
            "conclusion": self.conclusion,
            "required_steps": [step.to_dict() for step in self.required_steps],
        }


@dataclass(frozen=True, slots=True)
class VerifiedCodeQLArtifact:
    """Exact-head, retained SARIF artifact metadata returned by the run-scoped API."""

    artifact_id: int
    name: str
    size_in_bytes: int
    digest: str
    created_at: str
    expires_at: str
    workflow_run_id: int
    repository_id: str
    head_branch: str
    head_sha: str
    archive_download_url: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "artifact_id": self.artifact_id,
            "name": self.name,
            "size_in_bytes": self.size_in_bytes,
            "digest": self.digest,
            "created_at": self.created_at,
            "expires_at": self.expires_at,
            "workflow_run_id": self.workflow_run_id,
            "repository_id": self.repository_id,
            "head_branch": self.head_branch,
            "head_sha": self.head_sha,
            "archive_download_url": self.archive_download_url,
        }


@dataclass(frozen=True, slots=True)
class VerifiedGitHubCheckInventory:
    repository_full_name: str
    repository_id: str
    pull_request_number: int
    head_sha: str
    ci_run: VerifiedWorkflowRun
    ci_jobs: tuple[VerifiedWorkflowJob, ...]
    codeql_run: VerifiedWorkflowRun
    codeql_jobs: tuple[VerifiedWorkflowJob, ...]
    canonical_bytes: bytes
    sha256: str
    verified_at: str
    codeql_artifacts: tuple[VerifiedCodeQLArtifact, ...] = ()


def canonical_check_inventory_bytes(
    envelope: CouncilReviewEnvelope,
    *,
    ci_run: VerifiedWorkflowRun,
    ci_jobs: Sequence[VerifiedWorkflowJob],
    codeql_run: VerifiedWorkflowRun,
    codeql_jobs: Sequence[VerifiedWorkflowJob],
    codeql_artifacts: Sequence[VerifiedCodeQLArtifact] = (),
) -> bytes:
    """Canonicalize already-verified run/job snapshots for envelope digest binding."""
    document = {
        "schema_version": 1,
        "repository": {
            "full_name": envelope.repository_full_name,
            "repository_id": ci_run.repository_id,
            "node_id": envelope.repository_node_id,
        },
        "pull_request": {
            "number": envelope.pull_request_number,
            "base_ref": envelope.base_ref,
            "base_sha": envelope.base_sha,
            "merge_base_sha": envelope.merge_base_sha,
            "head_ref": envelope.head_ref,
            "head_sha": envelope.head_sha,
            "diff_manifest_sha256": envelope.diff_manifest_sha256,
            "diff_file_count": envelope.diff_file_count,
            "diff_total_blob_bytes": envelope.diff_total_blob_bytes,
        },
        "ci": {
            "run": ci_run.to_dict(),
            "jobs": [job.to_dict() for job in sorted(ci_jobs, key=lambda item: item.name)],
        },
        "codeql": {
            "run": codeql_run.to_dict(),
            "jobs": [job.to_dict() for job in sorted(codeql_jobs, key=lambda item: item.name)],
            "artifacts": [
                artifact.to_dict()
                for artifact in sorted(codeql_artifacts, key=lambda item: item.name)
            ],
        },
    }
    return canonical_json_bytes(document)


class GitHubActionsCheckInventoryVerifier:
    """Verify exactly the PR-event CI matrix and dynamic CodeQL analysis for one PR head.

    Push-event checks are never used to satisfy the PR-event inventory. CI requires the
    one exact PR association returned by GitHub. Dynamic CodeQL runs have historically
    exposed an empty pull_requests array; they are bound by the exact PR head SHA and
    refs/pull/{number}/head branch instead. This verifier does not validate deployment,
    ruleset or required-check policy; those are separate evidence gates.
    """

    def __init__(
        self,
        *,
        repository_full_name: str,
        repository_id: str | int,
        repository_node_id: str,
        ci_workflow_id: int = _CI_WORKFLOW_ID,
        codeql_workflow_id: int = _CODEQL_WORKFLOW_ID,
        timeout_seconds: float = 8.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not isinstance(repository_full_name, str) or not _REPOSITORY_RE.fullmatch(repository_full_name):
            raise ValueError("repository_full_name must be a GitHub owner/repository slug.")
        if isinstance(repository_id, bool) or not str(repository_id).isdigit() or int(repository_id) < 1:
            raise ValueError("repository_id must be a positive GitHub repository ID.")
        if not isinstance(repository_node_id, str) or not repository_node_id.strip():
            raise ValueError("repository_node_id must be non-empty.")
        if isinstance(ci_workflow_id, bool) or not isinstance(ci_workflow_id, int) or ci_workflow_id < 1:
            raise ValueError("ci_workflow_id must be a positive integer.")
        if isinstance(codeql_workflow_id, bool) or not isinstance(codeql_workflow_id, int) or codeql_workflow_id not in {
            _CODEQL_WORKFLOW_ID,
            _STAGE98_CODEQL_WORKFLOW_ID,
        }:
            raise ValueError("codeql_workflow_id must match an explicitly allowlisted CodeQL workflow.")
        if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, (int, float)) or not 1 <= float(timeout_seconds) <= 30:
            raise ValueError("timeout_seconds must be between 1 and 30 seconds.")
        self.repository_full_name = repository_full_name
        self.repository_id = str(repository_id)
        self.repository_node_id = repository_node_id
        self.ci_workflow_id = ci_workflow_id
        self.codeql_workflow_id = codeql_workflow_id
        self.timeout_seconds = float(timeout_seconds)
        self._transport = transport

    def _get_json(self, client: httpx.Client, endpoint: str, *, label: str) -> Any:
        try:
            response = client.get(f"{_API_BASE}{endpoint}")
        except (httpx.HTTPError, OSError, ValueError):
            raise GitHubCheckInventoryUnavailable(f"{label} could not be retrieved from GitHub.") from None
        if response.status_code in {403, 404, 409, 422, 429, 500, 502, 503, 504}:
            raise GitHubCheckInventoryUnavailable(f"{label} is unavailable, inaccessible or rate-limited.")
        if response.status_code != 200:
            raise GitHubCheckInventoryUnavailable(f"{label} returned an unexpected HTTP status.")
        return _strict_json(response.content, label=label)

    def _get_run(self, client: httpx.Client, run_id: int, *, label: str) -> dict[str, Any]:
        value = self._get_json(
            client,
            f"/repos/{self.repository_full_name}/actions/runs/{run_id}",
            label=label,
        )
        if not isinstance(value, dict):
            _fail(f"{label} response must be a JSON object.")
        return value

    def _verify_run_common(
        self,
        run: Mapping[str, Any],
        *,
        expected_id: int,
        expected_workflow_id: int,
        expected_path: str,
        expected_event: str,
        envelope: CouncilReviewEnvelope,
        label: str,
        require_pr_association: bool,
        expected_head_branch: str | None = None,
    ) -> VerifiedWorkflowRun:
        run_id = _positive_int(run.get("id"), f"{label} run ID")
        if run_id != expected_id:
            _fail(f"{label} run ID differs from the envelope.")
        attempt = _positive_int(run.get("run_attempt"), f"{label} run attempt")
        workflow_id = _positive_int(run.get("workflow_id"), f"{label} workflow ID")
        if workflow_id != expected_workflow_id:
            _fail(f"{label} workflow ID does not match the allowlist.")
        if run.get("path") != expected_path:
            _fail(f"{label} workflow path does not match the allowlist.")
        if run.get("event") != expected_event:
            _fail(f"{label} event type does not match the evidence policy.")
        if run.get("status") != "completed" or run.get("conclusion") != "success":
            raise GitHubCheckInventoryUnavailable(f"{label} has not completed successfully.")
        if _sha(run.get("head_sha"), f"{label} head SHA") != envelope.head_sha:
            _fail(f"{label} is bound to a stale or different source SHA.")
        expected_branch = expected_head_branch or (
            envelope.head_ref if label == "pull-request CI"
            else f"refs/pull/{envelope.pull_request_number}/head"
        )
        if run.get("head_branch") != expected_branch:
            _fail(f"{label} source branch/ref does not match the review envelope.")

        _repo_full(
            run.get("repository"),
            field=f"{label} run",
            repository=self.repository_full_name,
            repository_id=self.repository_id,
            node_id=self.repository_node_id,
        )
        _repo_full(
            run.get("head_repository"),
            field=f"{label} head",
            repository=self.repository_full_name,
            repository_id=self.repository_id,
            node_id=self.repository_node_id,
        )

        raw_prs = run.get("pull_requests")
        if not isinstance(raw_prs, list):
            _fail(f"{label} pull_requests association must be an explicit array.")
        associations: list[dict[str, Any]] = []
        if require_pr_association:
            if len(raw_prs) != 1:
                _fail("PR-event CI must be associated with exactly one pull request.")
            associations.append(
                self._verify_pr_association(raw_prs[0], envelope, label=label)
            )
        elif raw_prs:
            if len(raw_prs) != 1:
                _fail("Dynamic CodeQL run has ambiguous pull-request associations.")
            associations.append(
                self._verify_pr_association(raw_prs[0], envelope, label=label)
            )

        created = _timestamp(run.get("created_at"), f"{label} created_at")
        updated = _timestamp(run.get("updated_at"), f"{label} updated_at")
        completed = _timestamp(run.get("completed_at"), f"{label} completed_at")
        if datetime.fromisoformat(updated.replace("Z", "+00:00")) < datetime.fromisoformat(
            created.replace("Z", "+00:00")
        ):
            _fail(f"{label} updated_at precedes its creation time.")
        if datetime.fromisoformat(completed.replace("Z", "+00:00")) < datetime.fromisoformat(
            created.replace("Z", "+00:00")
        ):
            _fail(f"{label} completed_at precedes its creation time.")

        return VerifiedWorkflowRun(
            run_id=run_id,
            run_attempt=attempt,
            workflow_id=workflow_id,
            workflow_path=expected_path,
            workflow_name=_text(run.get("name"), f"{label} workflow name"),
            event=expected_event,
            status="completed",
            conclusion="success",
            head_sha=envelope.head_sha,
            head_branch=_text(run.get("head_branch"), f"{label} head branch", maximum=255),
            repository_id=self.repository_id,
            repository_node_id=self.repository_node_id,
            repository_full_name=self.repository_full_name,
            created_at=created,
            updated_at=updated,
            completed_at=completed,
            associated_pull_requests=tuple(associations),
        )

    def _verify_pr_association(
        self,
        value: Any,
        envelope: CouncilReviewEnvelope,
        *,
        label: str,
    ) -> dict[str, Any]:
        if not isinstance(value, Mapping):
            _fail(f"{label} pull-request association is malformed.")
        if _positive_int(value.get("number"), f"{label} associated PR number") != envelope.pull_request_number:
            _fail(f"{label} is associated with a different pull request.")
        head = value.get("head")
        base = value.get("base")
        if not isinstance(head, Mapping) or not isinstance(base, Mapping):
            _fail(f"{label} PR association is missing base/head identities.")
        if head.get("ref") != envelope.head_ref or _sha(head.get("sha"), f"{label} associated head SHA") != envelope.head_sha:
            _fail(f"{label} PR association head does not match the envelope.")
        if base.get("ref") != envelope.base_ref or _sha(base.get("sha"), f"{label} associated base SHA") != envelope.base_sha:
            _fail(f"{label} PR association base does not match the envelope.")
        _repo_compact(head.get("repo"), field=f"{label} PR head", repository=self.repository_full_name, repository_id=self.repository_id)
        _repo_compact(base.get("repo"), field=f"{label} PR base", repository=self.repository_full_name, repository_id=self.repository_id)
        return {
            "number": envelope.pull_request_number,
            "head_ref": envelope.head_ref,
            "head_sha": envelope.head_sha,
            "base_ref": envelope.base_ref,
            "base_sha": envelope.base_sha,
        }

    def _verify_jobs(
        self,
        client: httpx.Client,
        *,
        run: VerifiedWorkflowRun,
        expected_names: Sequence[str],
        required_steps: Sequence[str],
        label: str,
    ) -> tuple[VerifiedWorkflowJob, ...]:
        value = self._get_json(
            client,
            f"/repos/{self.repository_full_name}/actions/runs/{run.run_id}/jobs?per_page=100",
            label=f"{label} jobs",
        )
        if not isinstance(value, Mapping):
            _fail(f"{label} jobs response must be an object.")
        total_count = value.get("total_count")
        if isinstance(total_count, bool) or not isinstance(total_count, int) or total_count != len(value.get("jobs", [])):
            raise GitHubCheckInventoryUnavailable(f"{label} jobs response is incomplete.")
        raw_jobs = value.get("jobs")
        if not isinstance(raw_jobs, list) or len(raw_jobs) != len(expected_names):
            _fail(f"{label} must contain exactly {len(expected_names)} required jobs.")
        names: set[str] = set()
        verified: list[VerifiedWorkflowJob] = []
        for raw_job in raw_jobs:
            if not isinstance(raw_job, Mapping):
                _fail(f"{label} contains a malformed job.")
            name = _text(raw_job.get("name"), f"{label} job name", maximum=256)
            if name in names:
                _fail(f"{label} contains duplicate job names.")
            names.add(name)
            if name not in expected_names:
                _fail(f"{label} contains an unexpected job: {name}.")
            job_id = _positive_int(raw_job.get("id"), f"{label} job ID")
            raw_run_id = raw_job.get("run_id")
            if raw_run_id is not None and _positive_int(raw_run_id, f"{label} job run ID") != run.run_id:
                _fail(f"{label} job is attached to a different workflow run.")
            raw_attempt = raw_job.get("run_attempt")
            if raw_attempt is not None and _positive_int(raw_attempt, f"{label} job run attempt") != run.run_attempt:
                _fail(f"{label} job belongs to a different workflow run attempt.")
            if raw_job.get("status") != "completed" or raw_job.get("conclusion") != "success":
                raise GitHubCheckInventoryUnavailable(f"{label} job {name} has not passed.")
            raw_steps = raw_job.get("steps")
            if not isinstance(raw_steps, list):
                _fail(f"{label} job {name} has no explicit step inventory.")
            by_name: dict[str, list[VerifiedWorkflowStep]] = {}
            for raw_step in raw_steps:
                if not isinstance(raw_step, Mapping):
                    _fail(f"{label} job {name} contains a malformed step.")
                step_name = _text(raw_step.get("name"), f"{label} step name", maximum=256)
                step_status = _text(raw_step.get("status"), f"{label} step status", maximum=32)
                step_conclusion = _text(raw_step.get("conclusion"), f"{label} step conclusion", maximum=32)
                if step_status != "completed" or step_conclusion not in {"success", "skipped", "neutral"}:
                    raise GitHubCheckInventoryUnavailable(
                        f"{label} job {name} contains a failed, cancelled or incomplete step: {step_name}."
                    )
                step = VerifiedWorkflowStep(
                    name=step_name,
                    status=step_status,
                    conclusion=step_conclusion,
                )
                by_name.setdefault(step_name, []).append(step)
            selected: list[VerifiedWorkflowStep] = []
            for required_name in required_steps:
                matches = by_name.get(required_name, [])
                if len(matches) != 1:
                    _fail(f"{label} job {name} must contain exactly one '{required_name}' step.")
                step = matches[0]
                if step.status != "completed" or step.conclusion != "success":
                    raise GitHubCheckInventoryUnavailable(
                        f"{label} job {name} required step '{required_name}' has not passed."
                    )
                selected.append(step)
            verified.append(
                VerifiedWorkflowJob(
                    job_id=job_id,
                    run_id=run.run_id,
                    run_attempt=run.run_attempt,
                    name=name,
                    status="completed",
                    conclusion="success",
                    required_steps=tuple(selected),
                )
            )
        if names != set(expected_names):
            missing = sorted(set(expected_names) - names)
            raise GitHubCheckInventoryUnavailable(f"{label} is missing required jobs: {', '.join(missing)}.")
        return tuple(sorted(verified, key=lambda item: item.name))

    def _verify_stage98_codeql_artifacts(
        self,
        client: httpx.Client,
        *,
        run: VerifiedWorkflowRun,
        envelope: CouncilReviewEnvelope,
    ) -> tuple[VerifiedCodeQLArtifact, ...]:
        value = self._get_json(
            client,
            f"/repos/{self.repository_full_name}/actions/runs/{run.run_id}/artifacts?per_page=100&page=1",
            label="Stage 98 CodeQL SARIF artifact inventory",
        )
        if not isinstance(value, Mapping):
            _fail("Stage 98 CodeQL artifact inventory must be an object.")
        artifacts = value.get("artifacts")
        total_count = value.get("total_count")
        if (
            isinstance(total_count, bool)
            or not isinstance(total_count, int)
            or total_count != len(_STAGE98_CODEQL_ARTIFACT_NAMES)
            or not isinstance(artifacts, list)
            or len(artifacts) != len(_STAGE98_CODEQL_ARTIFACT_NAMES)
        ):
            raise GitHubCheckInventoryUnavailable(
                "Stage 98 CodeQL must retain exactly three language SARIF artifacts."
            )

        verified: list[VerifiedCodeQLArtifact] = []
        names: set[str] = set()
        artifact_ids: set[int] = set()
        run_created = datetime.fromisoformat(run.created_at.replace("Z", "+00:00"))
        run_completed = datetime.fromisoformat(run.completed_at.replace("Z", "+00:00"))
        repository_url = f"{_API_BASE}/repos/{self.repository_full_name}"
        for item in artifacts:
            if not isinstance(item, Mapping):
                _fail("Stage 98 CodeQL artifact entry is malformed.")
            artifact_id = _positive_int(item.get("id"), "CodeQL artifact ID")
            name = _text(item.get("name"), "CodeQL artifact name", maximum=128)
            if name not in _STAGE98_CODEQL_ARTIFACT_NAMES or name in names:
                _fail("Stage 98 CodeQL artifact names are missing, duplicated or unexpected.")
            names.add(name)
            if artifact_id in artifact_ids:
                _fail("Stage 98 CodeQL artifact IDs are duplicated.")
            artifact_ids.add(artifact_id)

            if item.get("expired") is not False:
                raise GitHubCheckInventoryUnavailable(
                    "A Stage 98 CodeQL SARIF artifact is expired or not explicitly available."
                )
            size = _positive_int(item.get("size_in_bytes"), "CodeQL artifact size")
            if size > 10 * 1024 * 1024:
                raise GitHubCheckInventoryUnavailable(
                    "A Stage 98 CodeQL SARIF artifact exceeds the configured size limit."
                )
            digest = item.get("digest")
            if (
                not isinstance(digest, str)
                or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest)
            ):
                _fail("Stage 98 CodeQL artifact digest is missing or malformed.")
            created_at = _timestamp(item.get("created_at"), "CodeQL artifact created_at")
            expires_at = _timestamp(item.get("expires_at"), "CodeQL artifact expires_at")
            created_time = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
            expires_time = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
            if not run_created <= created_time <= run_completed < expires_time:
                _fail("Stage 98 CodeQL artifact timestamps do not match its completed run.")
            if expires_time - created_time > timedelta(days=8):
                _fail("Stage 98 CodeQL artifact retention exceeds its seven-day policy plus tolerance.")

            workflow_run = item.get("workflow_run")
            if not isinstance(workflow_run, Mapping):
                _fail("Stage 98 CodeQL artifact is missing its workflow-run binding.")
            if (
                _positive_int(workflow_run.get("id"), "artifact workflow run ID") != run.run_id
                or _positive_int(workflow_run.get("repository_id"), "artifact repository ID") != int(self.repository_id)
                or _positive_int(workflow_run.get("head_repository_id"), "artifact head repository ID") != int(self.repository_id)
                or workflow_run.get("head_branch") != envelope.head_ref
                or _sha(workflow_run.get("head_sha"), "artifact head SHA") != envelope.head_sha
            ):
                _fail("Stage 98 CodeQL artifact is not bound to the exact repository, run, branch and PR head.")

            artifact_url = item.get("url")
            download_url = item.get("archive_download_url")
            expected_url = f"{repository_url}/actions/artifacts/{artifact_id}"
            if artifact_url != expected_url or download_url != f"{expected_url}/zip":
                _fail("Stage 98 CodeQL artifact download URLs do not match the trusted GitHub API origin.")

            verified.append(
                VerifiedCodeQLArtifact(
                    artifact_id=artifact_id,
                    name=name,
                    size_in_bytes=size,
                    digest=digest,
                    created_at=created_at,
                    expires_at=expires_at,
                    workflow_run_id=run.run_id,
                    repository_id=self.repository_id,
                    head_branch=envelope.head_ref,
                    head_sha=envelope.head_sha,
                    archive_download_url=download_url,
                )
            )

        if names != set(_STAGE98_CODEQL_ARTIFACT_NAMES):
            raise GitHubCheckInventoryUnavailable(
                "Stage 98 CodeQL SARIF artifact inventory is incomplete."
            )
        return tuple(sorted(verified, key=lambda artifact: artifact.name))

    def verify(
        self,
        envelope: CouncilReviewEnvelope,
        *,
        verified_at: str | None = None,
        authorization_token: str | None = None,
    ) -> VerifiedGitHubCheckInventory:
        if not isinstance(envelope, CouncilReviewEnvelope):
            raise TypeError("envelope must be a validated CouncilReviewEnvelope.")
        if (
            envelope.repository_full_name.casefold() != self.repository_full_name.casefold()
            or envelope.repository_node_id != self.repository_node_id
        ):
            _fail("Review envelope repository identity does not match this verifier.")
        if len(envelope.required_ci_run_ids) != 1 or len(envelope.required_codeql_run_ids) != 1:
            _fail("The review envelope must bind exactly one PR-event CI run and one CodeQL run.")
        if (
            self.codeql_workflow_id == _STAGE98_CODEQL_WORKFLOW_ID
            and envelope.head_ref != _STAGE98_CODEQL_BRANCH
        ):
            _fail("The Stage 98 CodeQL profile is valid only for its exact allowlisted branch.")

        ci_run_id = envelope.required_ci_run_ids[0]
        codeql_run_id = envelope.required_codeql_run_ids[0]
        if authorization_token is not None and (
            not isinstance(authorization_token, str)
            or not authorization_token
            or len(authorization_token) > 8192
            or not authorization_token.isascii()
            or any(char.isspace() for char in authorization_token)
        ):
            raise ValueError("authorization_token must be a bounded opaque GitHub read token.")
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": _API_VERSION,
            "User-Agent": "ai-business-ecosystem-check-inventory-verifier",
        }
        if authorization_token is not None:
            headers["Authorization"] = f"Bearer {authorization_token}"
        try:
            with httpx.Client(
                timeout=self.timeout_seconds,
                follow_redirects=False,
                trust_env=False,
                transport=self._transport,
                headers=headers,
            ) as client:
                ci_raw = self._get_run(client, ci_run_id, label="PR-event CI run")
                if ci_raw.get("name") != _CI_WORKFLOW_NAME:
                    _fail("PR-event CI workflow name does not match the allowlist.")
                ci_run = self._verify_run_common(
                    ci_raw,
                    expected_id=ci_run_id,
                    expected_workflow_id=self.ci_workflow_id,
                    expected_path=_CI_WORKFLOW_PATH,
                    expected_event="pull_request",
                    envelope=envelope,
                    label="pull-request CI",
                    require_pr_association=True,
                )
                ci_jobs = self._verify_jobs(
                    client,
                    run=ci_run,
                    expected_names=_CI_JOB_NAMES,
                    required_steps=_CI_REQUIRED_STEPS,
                    label="pull-request CI",
                )

                codeql_raw = self._get_run(client, codeql_run_id, label="CodeQL run")
                if self.codeql_workflow_id == _STAGE98_CODEQL_WORKFLOW_ID:
                    if codeql_raw.get("name") != _STAGE98_CODEQL_WORKFLOW_NAME:
                        _fail("Stage 98 CodeQL workflow name does not match the allowlist.")
                    codeql_path = _STAGE98_CODEQL_WORKFLOW_PATH
                    codeql_event = "push"
                    codeql_branch = envelope.head_ref
                    codeql_label = "Stage 98 CodeQL"
                    codeql_steps = _STAGE98_CODEQL_REQUIRED_STEPS
                else:
                    codeql_path = _CODEQL_WORKFLOW_PATH
                    codeql_event = "dynamic"
                    codeql_branch = f"refs/pull/{envelope.pull_request_number}/head"
                    codeql_label = "dynamic CodeQL"
                    codeql_steps = _CODEQL_REQUIRED_STEPS

                codeql_run = self._verify_run_common(
                    codeql_raw,
                    expected_id=codeql_run_id,
                    expected_workflow_id=self.codeql_workflow_id,
                    expected_path=codeql_path,
                    expected_event=codeql_event,
                    envelope=envelope,
                    label=codeql_label,
                    require_pr_association=False,
                    expected_head_branch=codeql_branch,
                )
                codeql_jobs = self._verify_jobs(
                    client,
                    run=codeql_run,
                    expected_names=_CODEQL_JOB_NAMES,
                    required_steps=codeql_steps,
                    label=codeql_label,
                )
                if self.codeql_workflow_id == _STAGE98_CODEQL_WORKFLOW_ID:
                    codeql_artifacts = self._verify_stage98_codeql_artifacts(
                        client,
                        run=codeql_run,
                        envelope=envelope,
                    )
                else:
                    codeql_artifacts = ()
        except GitHubCheckInventoryError:
            raise
        except GitHubCheckInventoryUnavailable:
            raise
        except (KeyError, TypeError, ValueError, OverflowError, RecursionError):
            raise GitHubCheckInventoryError("GitHub check inventory was malformed or internally inconsistent.") from None

        canonical_bytes = canonical_check_inventory_bytes(
            envelope,
            ci_run=ci_run,
            ci_jobs=ci_jobs,
            codeql_run=codeql_run,
            codeql_jobs=codeql_jobs,
            codeql_artifacts=codeql_artifacts,
        )
        digest = hashlib.sha256(canonical_bytes).hexdigest()
        if digest != envelope.check_inventory_sha256:
            _fail("Retrieved exact CI/CodeQL evidence does not reproduce the envelope check-inventory digest.")

        timestamp = verified_at or datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")
        verified_timestamp = _timestamp(timestamp, "verified_at")
        return VerifiedGitHubCheckInventory(
            repository_full_name=self.repository_full_name,
            repository_id=self.repository_id,
            pull_request_number=envelope.pull_request_number,
            head_sha=envelope.head_sha,
            ci_run=ci_run,
            ci_jobs=ci_jobs,
            codeql_run=codeql_run,
            codeql_jobs=codeql_jobs,
            canonical_bytes=canonical_bytes,
            sha256=digest,
            verified_at=verified_timestamp,
            codeql_artifacts=codeql_artifacts,
        )
