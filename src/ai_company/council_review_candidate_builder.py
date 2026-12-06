from __future__ import annotations

import hashlib
import uuid
from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Callable
from urllib.parse import quote

import httpx

from .council_review_envelope import CouncilReviewEnvelope
from .github_actions_review_checks import (
    GitHubActionsCheckInventoryVerifier,
    GitHubCheckInventoryUnavailable,
    VerifiedWorkflowJob,
    VerifiedWorkflowRun,
    canonical_check_inventory_bytes,
    _STAGE98_CODEQL_BRANCH,
    _STAGE98_CODEQL_REQUIRED_STEPS,
    _STAGE98_CODEQL_WORKFLOW_ID,
    _STAGE98_CODEQL_WORKFLOW_NAME,
    _STAGE98_CODEQL_WORKFLOW_PATH,
)
from .github_actions_review_source import (
    GitHubReviewSourceVerifier,
    GitHubSourceEvidenceError,
    GitHubSourceEvidenceUnavailable,
    _git_sha,
    _positive_int,
    _repo_object,
    _text,
)

_API_BASE = "https://api.github.com"
_API_VERSION = "2022-11-28"
_CI_WORKFLOW_ID = 432768155
_CI_WORKFLOW_PATH = ".github/workflows/ci.yml"
_CI_WORKFLOW_NAME = "CI"
_CODEQL_WORKFLOW_ID = 438678570
_CODEQL_WORKFLOW_PATH = "dynamic/github-code-scanning/codeql"
_CI_BRANCH_EVENT = "pull_request"
_CODEQL_EVENT = "dynamic"
_PAGE_SIZE = 100
_MAX_RUNS = 500
_MAX_ROUND_LIFETIME_SECONDS = 240
_MAX_ENVELOPE_AGE_SECONDS = 300


def _request_headers(authorization_token: str | None) -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": _API_VERSION,
        "User-Agent": "ai-business-ecosystem-council-candidate-builder",
    }
    if authorization_token is not None:
        if (
            not isinstance(authorization_token, str)
            or not 8 <= len(authorization_token) <= 8192
            or not authorization_token.isascii()
            or any(char.isspace() or ord(char) < 33 or ord(char) == 127 for char in authorization_token)
        ):
            raise CouncilReviewCandidateBuildBlocked(
                "The GitHub candidate builder requires a bounded short-lived read token."
            )
        headers["Authorization"] = f"Bearer {authorization_token}"
    return headers


class CouncilReviewCandidateBuildError(RuntimeError):
    """A trustworthy source-bound council candidate could not be constructed."""


class CouncilReviewCandidateBuildBlocked(CouncilReviewCandidateBuildError):
    """Candidate preparation refused a changed, forked or malformed PR/run identity."""


class CouncilReviewCandidateBuildUnavailable(CouncilReviewCandidateBuildError):
    """GitHub did not provide a complete, current source or successful check inventory."""


def _stamp(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise CouncilReviewCandidateBuildBlocked("The candidate builder clock must return an aware datetime.")
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _parse_time(value: object, field: str) -> datetime:
    if not isinstance(value, str) or not value or value != value.strip():
        raise CouncilReviewCandidateBuildBlocked(f"{field} is malformed.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        raise CouncilReviewCandidateBuildBlocked(f"{field} is malformed.") from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise CouncilReviewCandidateBuildBlocked(f"{field} must include a timezone offset.")
    return parsed.astimezone(timezone.utc)


def _positive_number(value: object, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise CouncilReviewCandidateBuildBlocked(f"{field} must be a positive integer.")
    return value


class CouncilReviewCandidateBuilder:
    """Discover PR source/check evidence and create a short-lived candidate envelope.

    The builder is a trusted in-process component, not an HTTP endpoint. It accepts
    only a PR number, reads all source and workflow metadata from GitHub, and refuses
    fork PRs, incomplete pagination, ambiguous latest runs or unsuccessful checks.
    The resulting envelope is still untrusted until the independent round-registration
    service re-fetches and verifies source, CI/CodeQL and repository policy evidence.
    This component has no credential, persistence, vote, merge or deployment access.
    """

    def __init__(
        self,
        *,
        source_verifier: GitHubReviewSourceVerifier,
        check_verifier: GitHubActionsCheckInventoryVerifier,
        round_lifetime_seconds: int = _MAX_ROUND_LIFETIME_SECONDS,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        if not isinstance(source_verifier, GitHubReviewSourceVerifier):
            raise TypeError("source_verifier must be a GitHubReviewSourceVerifier.")
        if not isinstance(check_verifier, GitHubActionsCheckInventoryVerifier):
            raise TypeError("check_verifier must be a GitHubActionsCheckInventoryVerifier.")
        source_identity = (
            source_verifier.repository_full_name.casefold(),
            source_verifier.repository_id,
            source_verifier.repository_node_id,
        )
        check_identity = (
            check_verifier.repository_full_name.casefold(),
            check_verifier.repository_id,
            check_verifier.repository_node_id,
        )
        if source_identity != check_identity:
            raise ValueError("Source and check verifiers must target the same immutable repository identity.")
        if (
            isinstance(round_lifetime_seconds, bool)
            or not isinstance(round_lifetime_seconds, int)
            or not 30 <= round_lifetime_seconds <= _MAX_ROUND_LIFETIME_SECONDS
        ):
            raise ValueError("round_lifetime_seconds must be between 30 and 240 seconds.")
        self._source = source_verifier
        self._checks = check_verifier
        self._round_lifetime_seconds = round_lifetime_seconds
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    def _read_pr_source(
        self,
        pull_request_number: int,
        *,
        authorization_token: str | None = None,
    ) -> dict[str, object]:
        source = self._source
        with httpx.Client(
            timeout=source.timeout_seconds,
            follow_redirects=False,
            trust_env=False,
            transport=source._transport,
            headers=_request_headers(authorization_token),
        ) as client:
            try:
                pr = source._get_json(
                    client,
                    f"/repos/{source.repository_full_name}/pulls/{pull_request_number}",
                    label="GitHub pull request candidate",
                )
                if not isinstance(pr, Mapping):
                    raise CouncilReviewCandidateBuildBlocked("GitHub pull-request response must be an object.")
                if _positive_int(pr.get("number"), "pull request number") != pull_request_number:
                    raise CouncilReviewCandidateBuildBlocked("GitHub returned a different pull request number.")
                if pr.get("state") != "open":
                    raise CouncilReviewCandidateBuildBlocked("Only an open pull request can become a review candidate.")
                expected_pr_url = f"https://github.com/{source.repository_full_name}/pull/{pull_request_number}"
                if pr.get("html_url") != expected_pr_url:
                    raise CouncilReviewCandidateBuildBlocked("GitHub pull-request URL does not match the configured repository.")
                draft = pr.get("draft")
                if not isinstance(draft, bool):
                    raise CouncilReviewCandidateBuildBlocked("GitHub pull-request draft state is missing or malformed.")
                author = pr.get("user")
                if not isinstance(author, Mapping):
                    raise CouncilReviewCandidateBuildBlocked("Pull-request author identity is missing.")
                author_node_id = _text(author.get("node_id"), "pull request author node ID", maximum=128)
                author_login = _text(author.get("login"), "pull request author login", maximum=39)
                base = pr.get("base")
                head = pr.get("head")
                if not isinstance(base, Mapping) or not isinstance(head, Mapping):
                    raise CouncilReviewCandidateBuildBlocked("Pull-request base/head identity is missing.")
                base_ref = _text(base.get("ref"), "pull request base ref", maximum=255)
                head_ref = _text(head.get("ref"), "pull request head ref", maximum=255)
                base_sha = _git_sha(base.get("sha"), "pull request base SHA")
                head_sha = _git_sha(head.get("sha"), "pull request head SHA")
                _repo_object(
                    base.get("repo"),
                    field="pull request base",
                    full_name=source.repository_full_name,
                    repository_id=source.repository_id,
                    node_id=source.repository_node_id,
                )
                _repo_object(
                    head.get("repo"),
                    field="pull request head",
                    full_name=source.repository_full_name,
                    repository_id=source.repository_id,
                    node_id=source.repository_node_id,
                )

                compare = source._get_json(
                    client,
                    f"/repos/{source.repository_full_name}/compare/{base_sha}...{head_sha}",
                    label="GitHub candidate base/head comparison",
                )
                if not isinstance(compare, Mapping):
                    raise CouncilReviewCandidateBuildBlocked("GitHub comparison response must be an object.")
                base_commit = compare.get("base_commit")
                head_commit = compare.get("head_commit")
                if (
                    not isinstance(base_commit, Mapping)
                    or not isinstance(head_commit, Mapping)
                    or base_commit.get("sha") != base_sha
                    or head_commit.get("sha") != head_sha
                ):
                    raise CouncilReviewCandidateBuildBlocked("GitHub comparison did not use the exact PR base/head SHAs.")
                merge_base = compare.get("merge_base_commit")
                if not isinstance(merge_base, Mapping):
                    raise CouncilReviewCandidateBuildBlocked("GitHub comparison lacks an immutable merge-base commit.")
                merge_base_sha = _git_sha(merge_base.get("sha"), "merge-base SHA")

                base_tree_sha = source._commit_tree_sha(client, base_sha, label="base")
                head_tree_sha = source._commit_tree_sha(client, head_sha, label="head")
                base_entries = source._tree_entries(client, base_tree_sha, label="base")
                head_entries = source._tree_entries(client, head_tree_sha, label="head")
                manifest = source._manifest(
                    client,
                    base_entries,
                    head_entries,
                    base_sha=base_sha,
                    head_sha=head_sha,
                )
            except GitHubSourceEvidenceUnavailable as exc:
                raise CouncilReviewCandidateBuildUnavailable(
                    f"GitHub source discovery is unavailable: {type(exc).__name__}."
                ) from None
            except GitHubSourceEvidenceError as exc:
                raise CouncilReviewCandidateBuildBlocked(
                    f"GitHub source identity or immutable-object evidence was rejected: {type(exc).__name__}."
                ) from None
            except CouncilReviewCandidateBuildError:
                raise
            except (KeyError, TypeError, ValueError, OverflowError, RecursionError):
                raise CouncilReviewCandidateBuildBlocked(
                    "GitHub pull-request source metadata was malformed or internally inconsistent."
                ) from None

        return {
            "pull_request_number": pull_request_number,
            "pull_request_url": expected_pr_url,
            "pull_request_is_draft": draft,
            "pull_request_author_node_id": author_node_id,
            "pull_request_author_login": author_login,
            "base_ref": base_ref,
            "base_sha": base_sha,
            "head_ref": head_ref,
            "head_sha": head_sha,
            "merge_base_sha": merge_base_sha,
            "diff_manifest_sha256": manifest.sha256,
            "diff_manifest_base_sha": manifest.base_sha,
            "diff_manifest_head_sha": manifest.head_sha,
            "diff_manifest_schema_version": 1,
            "diff_file_count": manifest.file_count,
            "diff_total_blob_bytes": manifest.total_blob_bytes,
        }

    @staticmethod
    def _association_matches(
        raw: Mapping[str, object],
        *,
        pull_request_number: int,
        base_ref: str,
        base_sha: str,
        head_ref: str,
        head_sha: str,
        require_association: bool,
        label: str,
    ) -> bool:
        raw_prs = raw.get("pull_requests")
        if not isinstance(raw_prs, list):
            raise CouncilReviewCandidateBuildBlocked(f"{label} run must expose an explicit PR-association array.")
        if not raw_prs:
            return not require_association
        if len(raw_prs) != 1:
            if any(isinstance(item, Mapping) and item.get("number") == pull_request_number for item in raw_prs):
                raise CouncilReviewCandidateBuildBlocked(f"{label} run has ambiguous PR associations.")
            return False
        association = raw_prs[0]
        if not isinstance(association, Mapping):
            raise CouncilReviewCandidateBuildBlocked(f"{label} run PR association is malformed.")
        number = association.get("number")
        if number != pull_request_number:
            return False
        head = association.get("head")
        base = association.get("base")
        if not isinstance(head, Mapping) or not isinstance(base, Mapping):
            raise CouncilReviewCandidateBuildBlocked(f"{label} run PR association has no base/head metadata.")
        if (
            head.get("ref") != head_ref
            or head.get("sha") != head_sha
            or base.get("ref") != base_ref
            or base.get("sha") != base_sha
        ):
            raise CouncilReviewCandidateBuildBlocked(f"{label} run PR association does not match the current PR source.")
        return True

    def _list_runs(
        self,
        *,
        workflow_id: int,
        event: str,
        head_sha: str,
        expected_branch: str,
        pull_request_number: int,
        base_ref: str,
        base_sha: str,
        head_ref: str,
        label: str,
        require_pr_association: bool,
        expected_path: str | None = None,
        authorization_token: str | None = None,
    ) -> int:
        checks = self._checks
        all_runs: list[Mapping[str, object]] = []
        expected_total: int | None = None
        max_pages = _MAX_RUNS // _PAGE_SIZE
        try:
            with httpx.Client(
                timeout=checks.timeout_seconds,
                follow_redirects=False,
                trust_env=False,
                transport=checks._transport,
                headers=_request_headers(authorization_token),
            ) as client:
                for page in range(1, max_pages + 1):
                    endpoint = (
                        f"/repos/{checks.repository_full_name}/actions/workflows/{workflow_id}/runs"
                        f"?head_sha={head_sha}&event={event}&per_page={_PAGE_SIZE}&page={page}"
                    )
                    value = checks._get_json(client, endpoint, label=f"{label} workflow-run inventory")
                    if not isinstance(value, Mapping):
                        raise CouncilReviewCandidateBuildBlocked(f"{label} workflow-run inventory must be an object.")
                    total = value.get("total_count")
                    page_runs = value.get("workflow_runs")
                    if isinstance(total, bool) or not isinstance(total, int) or total < 0:
                        raise CouncilReviewCandidateBuildBlocked(f"{label} workflow-run total_count is malformed.")
                    if not isinstance(page_runs, list) or len(page_runs) > _PAGE_SIZE:
                        raise CouncilReviewCandidateBuildBlocked(f"{label} workflow-run page is malformed.")
                    if expected_total is None:
                        expected_total = total
                        if total > _MAX_RUNS:
                            raise CouncilReviewCandidateBuildUnavailable(
                                f"{label} workflow-run inventory exceeds the {_MAX_RUNS}-run safety bound."
                            )
                    elif total != expected_total:
                        raise CouncilReviewCandidateBuildUnavailable(
                            f"{label} workflow-run inventory changed during pagination."
                        )
                    for item in page_runs:
                        if not isinstance(item, Mapping):
                            raise CouncilReviewCandidateBuildBlocked(f"{label} workflow-run entry is malformed.")
                        all_runs.append(item)
                    if len(all_runs) >= expected_total:
                        break
                    if not page_runs:
                        raise CouncilReviewCandidateBuildUnavailable(
                            f"{label} workflow-run pagination ended before all advertised records were retrieved."
                        )
                if expected_total is None or len(all_runs) != expected_total:
                    raise CouncilReviewCandidateBuildUnavailable(
                        f"{label} workflow-run inventory is incomplete."
                    )
        except CouncilReviewCandidateBuildError:
            raise
        except GitHubCheckInventoryUnavailable as exc:
            raise CouncilReviewCandidateBuildUnavailable(
                f"{label} workflow-run inventory is unavailable: {type(exc).__name__}."
            ) from None
        except (KeyError, TypeError, ValueError, OverflowError, RecursionError):
            raise CouncilReviewCandidateBuildBlocked(
                f"{label} workflow-run inventory is malformed or internally inconsistent."
            ) from None

        seen_ids: set[int] = set()
        candidates: list[tuple[int, int, Mapping[str, object]]] = []
        for raw in all_runs:
            if (
                raw.get("workflow_id") != workflow_id
                or raw.get("path") != (
                    expected_path
                    or (_CI_WORKFLOW_PATH if workflow_id == _CI_WORKFLOW_ID else _CODEQL_WORKFLOW_PATH)
                )
                or raw.get("event") != event
                or raw.get("head_sha") != head_sha
                or raw.get("head_branch") != expected_branch
            ):
                continue
            raw_id = _positive_number(raw.get("id"), f"{label} run ID")
            run_number = _positive_number(raw.get("run_number"), f"{label} run number")
            if raw_id in seen_ids:
                raise CouncilReviewCandidateBuildBlocked(f"{label} inventory repeats a workflow-run ID.")
            seen_ids.add(raw_id)
            if not self._association_matches(
                raw,
                pull_request_number=pull_request_number,
                base_ref=base_ref,
                base_sha=base_sha,
                head_ref=head_ref,
                head_sha=head_sha,
                require_association=require_pr_association,
                label=label,
            ):
                continue
            # Validate repository identity before considering a run for selection.
            try:
                _repo_object(
                    raw.get("repository"),
                    field=f"{label} run",
                    full_name=self._checks.repository_full_name,
                    repository_id=self._checks.repository_id,
                    node_id=self._checks.repository_node_id,
                )
                _repo_object(
                    raw.get("head_repository"),
                    field=f"{label} head",
                    full_name=self._checks.repository_full_name,
                    repository_id=self._checks.repository_id,
                    node_id=self._checks.repository_node_id,
                )
            except GitHubSourceEvidenceError:
                raise CouncilReviewCandidateBuildBlocked(
                    f"{label} run repository identity does not match the configured repository."
                ) from None
            candidates.append((run_number, raw_id, raw))

        if not candidates:
            raise CouncilReviewCandidateBuildUnavailable(
                f"No {label} run is associated with the exact current PR source."
            )
        candidate_numbers = [item[0] for item in candidates]
        if len(candidate_numbers) != len(set(candidate_numbers)):
            raise CouncilReviewCandidateBuildBlocked(f"{label} latest-run ordering is ambiguous.")
        selected = max(candidates, key=lambda item: item[0])[2]
        if selected.get("status") != "completed" or selected.get("conclusion") != "success":
            raise CouncilReviewCandidateBuildUnavailable(
                f"The latest {label} run for this exact source has not completed successfully."
            )
        _parse_time(selected.get("created_at"), f"{label} created_at")
        return _positive_number(selected.get("id"), f"{label} run ID")

    def build(
        self,
        pull_request_number: int,
        *,
        round_id: str | None = None,
        authorization_token: str | None = None,
    ) -> CouncilReviewEnvelope:
        """Construct one short-lived envelope from current GitHub PR and check evidence."""
        number = _positive_number(pull_request_number, "pull_request_number")
        created_at = self._clock()
        created_text = _stamp(created_at)
        expires_at = _stamp(created_at + timedelta(seconds=self._round_lifetime_seconds))
        source = self._read_pr_source(
            number,
            authorization_token=authorization_token,
        )

        ci_run_id = self._list_runs(
            workflow_id=_CI_WORKFLOW_ID,
            event=_CI_BRANCH_EVENT,
            head_sha=str(source["head_sha"]),
            expected_branch=str(source["head_ref"]),
            pull_request_number=number,
            base_ref=str(source["base_ref"]),
            base_sha=str(source["base_sha"]),
            head_ref=str(source["head_ref"]),
            label="PR-event CI",
            require_pr_association=True,
            expected_path=_CI_WORKFLOW_PATH,
            authorization_token=authorization_token,
        )

        codeql_workflow_id = self._checks.codeql_workflow_id
        if codeql_workflow_id == _CODEQL_WORKFLOW_ID:
            codeql_event = _CODEQL_EVENT
            codeql_branch = f"refs/pull/{number}/head"
            codeql_path = _CODEQL_WORKFLOW_PATH
            codeql_label = "dynamic CodeQL"
            codeql_required_steps = ("Perform CodeQL Analysis",)
            stage98_codeql = False
        elif codeql_workflow_id == _STAGE98_CODEQL_WORKFLOW_ID:
            if source["head_ref"] != _STAGE98_CODEQL_BRANCH:
                raise CouncilReviewCandidateBuildBlocked(
                    "The Stage 98 CodeQL profile is valid only for its exact enablement branch."
                )
            codeql_event = "push"
            codeql_branch = str(source["head_ref"])
            codeql_path = _STAGE98_CODEQL_WORKFLOW_PATH
            codeql_label = "Stage 98 CodeQL"
            codeql_required_steps = _STAGE98_CODEQL_REQUIRED_STEPS
            stage98_codeql = True
        else:
            raise CouncilReviewCandidateBuildBlocked(
                "The configured CodeQL workflow is not one of the explicit verifier profiles."
            )

        codeql_run_id = self._list_runs(
            workflow_id=codeql_workflow_id,
            event=codeql_event,
            head_sha=str(source["head_sha"]),
            expected_branch=codeql_branch,
            pull_request_number=number,
            base_ref=str(source["base_ref"]),
            base_sha=str(source["base_sha"]),
            head_ref=str(source["head_ref"]),
            label=codeql_label,
            require_pr_association=False,
            expected_path=codeql_path,
            authorization_token=authorization_token,
        )

        placeholder = CouncilReviewEnvelope(
            round_id=round_id or str(uuid.uuid4()),
            repository_node_id=self._source.repository_node_id,
            repository_full_name=self._source.repository_full_name,
            repository_url=f"https://github.com/{self._source.repository_full_name}",
            pull_request_number=number,
            pull_request_url=str(source["pull_request_url"]),
            pull_request_state="open",
            pull_request_is_draft=bool(source["pull_request_is_draft"]),
            pull_request_author_node_id=str(source["pull_request_author_node_id"]),
            pull_request_author_login=str(source["pull_request_author_login"]),
            base_ref=str(source["base_ref"]),
            base_sha=str(source["base_sha"]),
            head_ref=str(source["head_ref"]),
            head_sha=str(source["head_sha"]),
            merge_base_sha=str(source["merge_base_sha"]),
            head_repository_node_id=self._source.repository_node_id,
            head_repository_full_name=self._source.repository_full_name,
            head_repository_url=f"https://github.com/{self._source.repository_full_name}",
            diff_manifest_sha256=str(source["diff_manifest_sha256"]),
            diff_manifest_base_sha=str(source["diff_manifest_base_sha"]),
            diff_manifest_head_sha=str(source["diff_manifest_head_sha"]),
            diff_manifest_schema_version=int(source["diff_manifest_schema_version"]),
            diff_file_count=int(source["diff_file_count"]),
            diff_total_blob_bytes=int(source["diff_total_blob_bytes"]),
            check_inventory_sha256="0" * 64,
            required_ci_run_ids=(ci_run_id,),
            required_codeql_run_ids=(codeql_run_id,),
            created_at=created_text,
            expires_at=expires_at,
            verified_at=created_text,
        )

        checks = self._checks
        try:
            with httpx.Client(
                timeout=checks.timeout_seconds,
                follow_redirects=False,
                trust_env=False,
                transport=checks._transport,
                headers=_request_headers(authorization_token),
            ) as client:
                ci_raw = checks._get_run(client, ci_run_id, label="PR-event CI candidate")
                if ci_raw.get("name") != _CI_WORKFLOW_NAME:
                    raise CouncilReviewCandidateBuildBlocked("PR-event CI workflow name does not match the allowlist.")
                ci_run = checks._verify_run_common(
                    ci_raw,
                    expected_id=ci_run_id,
                    expected_workflow_id=_CI_WORKFLOW_ID,
                    expected_path=_CI_WORKFLOW_PATH,
                    expected_event=_CI_BRANCH_EVENT,
                    envelope=placeholder,
                    label="pull-request CI",
                    require_pr_association=True,
                )
                ci_jobs: tuple[VerifiedWorkflowJob, ...] = checks._verify_jobs(
                    client,
                    run=ci_run,
                    expected_names=(
                        "test (ubuntu-latest, 3.11)",
                        "test (ubuntu-latest, 3.12)",
                        "test (macos-latest, 3.11)",
                        "test (macos-latest, 3.12)",
                        "test (windows-latest, 3.11)",
                        "test (windows-latest, 3.12)",
                    ),
                    required_steps=(
                        "Install project and test dependencies",
                        "Compile source",
                        "Run tests",
                    ),
                    label="pull-request CI",
                )
                codeql_raw = checks._get_run(
                    client,
                    codeql_run_id,
                    label=f"{codeql_label} candidate",
                )
                if stage98_codeql and codeql_raw.get("name") != _STAGE98_CODEQL_WORKFLOW_NAME:
                    raise CouncilReviewCandidateBuildBlocked(
                        "Stage 98 CodeQL workflow name does not match the immutable allowlist."
                    )
                codeql_run = checks._verify_run_common(
                    codeql_raw,
                    expected_id=codeql_run_id,
                    expected_workflow_id=codeql_workflow_id,
                    expected_path=codeql_path,
                    expected_event=codeql_event,
                    envelope=placeholder,
                    label=codeql_label,
                    require_pr_association=False,
                    expected_head_branch=codeql_branch,
                )
                codeql_jobs: tuple[VerifiedWorkflowJob, ...] = checks._verify_jobs(
                    client,
                    run=codeql_run,
                    expected_names=(
                        "Analyze (python)",
                        "Analyze (actions)",
                        "Analyze (javascript-typescript)",
                    ),
                    required_steps=codeql_required_steps,
                    label=codeql_label,
                )
                codeql_artifacts = (
                    checks._verify_stage98_codeql_artifacts(
                        client,
                        run=codeql_run,
                        envelope=placeholder,
                    )
                    if stage98_codeql
                    else ()
                )
        except CouncilReviewCandidateBuildError:
            raise
        except GitHubCheckInventoryUnavailable as exc:
            raise CouncilReviewCandidateBuildUnavailable(
                f"Exact CI/CodeQL verification is unavailable: {type(exc).__name__}."
            ) from None
        except Exception as exc:
            raise CouncilReviewCandidateBuildBlocked(
                f"Exact CI/CodeQL candidate evidence was rejected: {type(exc).__name__}."
            ) from None

        check_bytes = canonical_check_inventory_bytes(
            placeholder,
            ci_run=ci_run,
            ci_jobs=ci_jobs,
            codeql_run=codeql_run,
            codeql_jobs=codeql_jobs,
            codeql_artifacts=codeql_artifacts,
        )
        check_digest = hashlib.sha256(check_bytes).hexdigest()
        verified_at = self._clock()
        verified_text = _stamp(verified_at)
        if (verified_at - created_at).total_seconds() < 0:
            raise CouncilReviewCandidateBuildBlocked("Candidate builder clock moved backwards.")
        if (verified_at - created_at).total_seconds() > _MAX_ENVELOPE_AGE_SECONDS:
            raise CouncilReviewCandidateBuildUnavailable("Candidate preparation exceeded the five-minute evidence window.")
        if verified_at >= created_at + timedelta(seconds=self._round_lifetime_seconds):
            raise CouncilReviewCandidateBuildUnavailable("Candidate envelope expired during preparation.")

        return replace(
            placeholder,
            check_inventory_sha256=check_digest,
            verified_at=verified_text,
        )
