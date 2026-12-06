from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from .council_review_envelope import CouncilReviewEnvelope, canonical_json_bytes, parse_canonical_json
from .github_actions_review_source import VerifiedGitHubSourceEvidence
from .github_actions_review_checks import (
    VerifiedGitHubCheckInventory,
    VerifiedWorkflowJob,
    VerifiedWorkflowRun,
    canonical_check_inventory_bytes,
    _CODEQL_WORKFLOW_ID,
    _CODEQL_WORKFLOW_PATH,
    _CODEQL_REQUIRED_STEPS,
    _STAGE98_CODEQL_WORKFLOW_ID,
    _STAGE98_CODEQL_WORKFLOW_PATH,
    _STAGE98_CODEQL_BRANCH,
    _STAGE98_CODEQL_REQUIRED_STEPS,
    _STAGE98_CODEQL_ARTIFACT_NAMES,
)
from .github_actions_review_policy import (
    VerifiedDeployment,
    VerifiedGitHubRepositoryPolicy,
    VerifiedDeploymentStatus,
    EXPECTED_DEFAULT_BRANCH_RULESET_ID,
)

_CI_WORKFLOW_ID = 432768155
_CI_WORKFLOW_PATH = ".github/workflows/ci.yml"
_CI_WORKFLOW_NAME = "CI"
_CODEQL_WORKFLOW_ID = 438678570
_CODEQL_WORKFLOW_PATH = "dynamic/github-code-scanning/codeql"
_CI_JOB_NAMES = frozenset(
    {
        "test (ubuntu-latest, 3.11)",
        "test (ubuntu-latest, 3.12)",
        "test (macos-latest, 3.11)",
        "test (macos-latest, 3.12)",
        "test (windows-latest, 3.11)",
        "test (windows-latest, 3.12)",
    }
)
_CODEQL_JOB_NAMES = frozenset(
    {
        "Analyze (python)",
        "Analyze (actions)",
        "Analyze (javascript-typescript)",
    }
)
_CI_REQUIRED_STEPS = frozenset(
    {
        "Install project and test dependencies",
        "Compile source",
        "Run tests",
    }
)
_CODEQL_REQUIRED_STEPS = frozenset({"Perform CodeQL Analysis"})
_REQUIRED_CHECK_CONTEXTS = _CI_JOB_NAMES | _CODEQL_JOB_NAMES
_MAX_EVIDENCE_AGE_SECONDS = 300
_EXPECTED_ACTIONS_INTEGRATION_ID = 15368
_MAX_CANONICAL_JSON_BYTES = 2 * 1024 * 1024


class CouncilReviewEvidenceError(ValueError):
    """Verified GitHub source, checks or repository policy do not form one fresh snapshot."""


def _fail(message: str) -> None:
    raise CouncilReviewEvidenceError(message)


def _parse_canonical_json(raw: bytes) -> Any:
    if not isinstance(raw, bytes) or not raw or len(raw) > _MAX_CANONICAL_JSON_BYTES:
        _fail("Canonical JSON evidence is empty or exceeds its configured size limit.")

    def reject_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        parsed: dict[str, Any] = {}
        for key, value in pairs:
            if key in parsed:
                _fail("Canonical JSON evidence contains a duplicate object key.")
            parsed[key] = value
        return parsed

    try:
        parsed = json.loads(
            raw.decode("utf-8", "strict"),
            object_pairs_hook=reject_duplicates,
            parse_constant=lambda _value: _fail("Canonical JSON evidence contains a non-finite number."),
        )
        canonical = canonical_json_bytes(parsed)
    except CouncilReviewEvidenceError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError, RecursionError):
        _fail("Canonical JSON evidence is malformed.")
    if canonical != raw:
        _fail("Evidence JSON is valid but not in the canonical byte representation.")
    return parsed


def _timestamp(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip() or len(value) > 64:
        _fail(f"{field} must be a bounded RFC 3339 timestamp.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        _fail(f"{field} is not a valid RFC 3339 timestamp.")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        _fail(f"{field} must include a timezone offset.")
    return parsed.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _sha(value: Any, field: str) -> str:
    if not isinstance(value, str) or len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
        _fail(f"{field} must be a lowercase SHA-256 digest.")
    return value


def _positive_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        _fail(f"{field} must be a positive integer.")
    return value


def _verify_job_set(
    jobs: tuple[VerifiedWorkflowJob, ...],
    *,
    expected_names: frozenset[str],
    expected_run: VerifiedWorkflowRun,
    required_steps: frozenset[str],
    label: str,
) -> None:
    if not isinstance(jobs, tuple) or len(jobs) != len(expected_names):
        _fail(f"{label} job inventory is incomplete.")
    names: set[str] = set()
    ids: set[int] = set()
    for job in jobs:
        if not isinstance(job, VerifiedWorkflowJob):
            _fail(f"{label} contains an unverified job record.")
        if job.name not in expected_names or job.name in names:
            _fail(f"{label} contains an unexpected or duplicate job name.")
        names.add(job.name)
        job_id = _positive_int(job.job_id, f"{label} job ID")
        if job_id in ids:
            _fail(f"{label} contains duplicate job IDs.")
        ids.add(job_id)
        if (
            job.run_id != expected_run.run_id
            or job.run_attempt != expected_run.run_attempt
            or job.status != "completed"
            or job.conclusion != "success"
        ):
            _fail(f"{label} job is not bound to the exact successful workflow run.")
        if not isinstance(job.required_steps, tuple):
            _fail(f"{label} job steps are malformed.")
        step_names: set[str] = set()
        for step in job.required_steps:
            if step.name in step_names:
                _fail(f"{label} has duplicate required step names.")
            step_names.add(step.name)
            if step.status != "completed" or step.conclusion != "success":
                _fail(f"{label} required step has not completed successfully.")
        if step_names != required_steps:
            _fail(f"{label} required steps differ from the approved step allowlist.")
    if names != expected_names:
        _fail(f"{label} matrix has missing jobs.")


@dataclass(frozen=True, slots=True)
class VerifiedCouncilReviewEvidence:
    """One cross-checked, fresh source/check/policy evidence snapshot for a PR review."""

    envelope_sha256: str
    repository_full_name: str
    repository_id: str
    pull_request_number: int
    base_ref: str
    base_sha: str
    merge_base_sha: str
    head_ref: str
    head_sha: str
    diff_manifest_sha256: str
    source_evidence_sha256: str
    check_inventory_sha256: str
    policy_evidence_sha256: str
    ci_run_id: int
    ci_run_attempt: int
    codeql_run_id: int
    codeql_run_attempt: int
    ci_job_ids: tuple[int, ...]
    codeql_job_ids: tuple[int, ...]
    ruleset_id: int
    ruleset_updated_at: str
    deployment_inventory_complete: bool
    candidate_head_deployment_ids: tuple[int, ...]
    in_progress_production_deployments: tuple[int, ...]
    source_verified_at: str
    checks_verified_at: str
    policy_verified_at: str
    verified_at: str
    canonical_bytes: bytes
    sha256: str
    source_evidence: VerifiedGitHubSourceEvidence | None = field(default=None, repr=False, compare=False)
    check_inventory: VerifiedGitHubCheckInventory | None = field(default=None, repr=False, compare=False)
    repository_policy: VerifiedGitHubRepositoryPolicy | None = field(default=None, repr=False, compare=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "envelope_sha256": self.envelope_sha256,
            "repository_full_name": self.repository_full_name,
            "repository_id": self.repository_id,
            "pull_request_number": self.pull_request_number,
            "base_ref": self.base_ref,
            "base_sha": self.base_sha,
            "merge_base_sha": self.merge_base_sha,
            "head_ref": self.head_ref,
            "head_sha": self.head_sha,
            "diff_manifest_sha256": self.diff_manifest_sha256,
            "source_evidence_sha256": self.source_evidence_sha256,
            "check_inventory_sha256": self.check_inventory_sha256,
            "policy_evidence_sha256": self.policy_evidence_sha256,
            "ci_run_id": self.ci_run_id,
            "ci_run_attempt": self.ci_run_attempt,
            "codeql_run_id": self.codeql_run_id,
            "codeql_run_attempt": self.codeql_run_attempt,
            "ci_job_ids": list(self.ci_job_ids),
            "codeql_job_ids": list(self.codeql_job_ids),
            "ruleset_id": self.ruleset_id,
            "ruleset_updated_at": self.ruleset_updated_at,
            "deployment_inventory_complete": self.deployment_inventory_complete,
            "candidate_head_deployment_ids": list(self.candidate_head_deployment_ids),
            "in_progress_production_deployments": list(self.in_progress_production_deployments),
            "source_verified_at": self.source_verified_at,
            "checks_verified_at": self.checks_verified_at,
            "policy_verified_at": self.policy_verified_at,
            "verified_at": self.verified_at,
            "sha256": self.sha256,
        }

    def assert_matches(self, envelope: CouncilReviewEnvelope) -> None:
        if not isinstance(envelope, CouncilReviewEnvelope):
            _fail("A validated immutable review envelope is required.")
        expected = (
            envelope.sha256,
            envelope.repository_full_name,
            envelope.pull_request_number,
            envelope.base_ref,
            envelope.base_sha,
            envelope.merge_base_sha,
            envelope.head_ref,
            envelope.head_sha,
            envelope.diff_manifest_sha256,
            envelope.check_inventory_sha256,
        )
        actual = (
            self.envelope_sha256,
            self.repository_full_name,
            self.pull_request_number,
            self.base_ref,
            self.base_sha,
            self.merge_base_sha,
            self.head_ref,
            self.head_sha,
            self.diff_manifest_sha256,
            self.check_inventory_sha256,
        )
        if actual != expected:
            _fail("Verified council evidence does not match the immutable review envelope.")
        for field, value in (
            ("source_evidence_sha256", self.source_evidence_sha256),
            ("check_inventory_sha256", self.check_inventory_sha256),
            ("policy_evidence_sha256", self.policy_evidence_sha256),
            ("sha256", self.sha256),
        ):
            _sha(value, field)
        for field, value in (
            ("ci_run_id", self.ci_run_id),
            ("ci_run_attempt", self.ci_run_attempt),
            ("codeql_run_id", self.codeql_run_id),
            ("codeql_run_attempt", self.codeql_run_attempt),
            ("ruleset_id", self.ruleset_id),
        ):
            _positive_int(value, field)
        for field, values in (
            ("ci_job_ids", self.ci_job_ids),
            ("codeql_job_ids", self.codeql_job_ids),
            ("candidate_head_deployment_ids", self.candidate_head_deployment_ids),
            ("in_progress_production_deployments", self.in_progress_production_deployments),
        ):
            if not isinstance(values, tuple):
                _fail(f"{field} must be an immutable tuple.")
            normalized = tuple(_positive_int(item, field) for item in values)
            if normalized != tuple(sorted(set(normalized))):
                _fail(f"{field} must contain unique ascending positive IDs.")
        if self.in_progress_production_deployments:
            _fail("In-progress production deployments block council evidence.")
        if self.deployment_inventory_complete is not True:
            _fail("A complete deployment inventory is required.")
        if not isinstance(self.canonical_bytes, bytes) or hashlib.sha256(self.canonical_bytes).hexdigest() != self.sha256:
            _fail("Combined council evidence canonical digest is invalid.")
        canonical_document = _parse_canonical_json(self.canonical_bytes)
        expected_document = self.to_dict()
        expected_document.pop("sha256")
        if canonical_document != expected_document:
            _fail("Combined council evidence metadata does not match its canonical bytes.")
        if self.source_evidence is not None and (
            not isinstance(self.source_evidence, VerifiedGitHubSourceEvidence)
            or self.source_evidence.evidence_sha256 != self.source_evidence_sha256
            or self.source_evidence.diff_manifest.sha256 != self.diff_manifest_sha256
        ):
            _fail("Attached source evidence does not match the canonical evidence snapshot.")
        if self.check_inventory is not None and (
            not isinstance(self.check_inventory, VerifiedGitHubCheckInventory)
            or self.check_inventory.sha256 != self.check_inventory_sha256
            or self.check_inventory.ci_run.run_id != self.ci_run_id
            or self.check_inventory.ci_run.run_attempt != self.ci_run_attempt
            or self.check_inventory.codeql_run.run_id != self.codeql_run_id
            or self.check_inventory.codeql_run.run_attempt != self.codeql_run_attempt
        ):
            _fail("Attached CI/CodeQL inventory does not match the canonical evidence snapshot.")
        if self.repository_policy is not None and (
            not isinstance(self.repository_policy, VerifiedGitHubRepositoryPolicy)
            or self.repository_policy.sha256 != self.policy_evidence_sha256
            or self.repository_policy.ruleset.ruleset_id != self.ruleset_id
            or _timestamp(self.repository_policy.ruleset.updated_at, "repository_policy.ruleset.updated_at") != self.ruleset_updated_at
            or self.repository_policy.deployment_inventory_complete is not self.deployment_inventory_complete
            or self.repository_policy.candidate_head_deployments != self.candidate_head_deployment_ids
            or self.repository_policy.in_progress_production_deployments != self.in_progress_production_deployments
        ):
            _fail("Attached repository policy does not match the canonical evidence snapshot.")


def combine_verified_council_evidence(
    envelope: CouncilReviewEnvelope,
    *,
    source: VerifiedGitHubSourceEvidence,
    checks: VerifiedGitHubCheckInventory,
    policy: VerifiedGitHubRepositoryPolicy,
    verified_at: str | None = None,
) -> VerifiedCouncilReviewEvidence:
    """Cross-bind independently retrieved source, CI/CodeQL and policy evidence.

    Each input must be the typed output of its corresponding live verifier. The
    function rejects mismatched source revisions, stale/partial check sets, relaxed
    repository rules, missing deployment status inventory and in-progress production
    deployments. Evidence is deliberately short-lived so a fresh verifier run is
    required before identity consumption and again before final council decision.
    """
    if not isinstance(envelope, CouncilReviewEnvelope):
        raise TypeError("envelope must be a validated CouncilReviewEnvelope.")
    if not isinstance(source, VerifiedGitHubSourceEvidence):
        _fail("Verified GitHub source evidence is required.")
    if not isinstance(checks, VerifiedGitHubCheckInventory):
        _fail("Verified six-job CI and three-analyzer CodeQL evidence is required.")
    if not isinstance(policy, VerifiedGitHubRepositoryPolicy):
        _fail("Verified repository ruleset and deployment evidence is required.")

    if (
        source.repository_full_name.casefold() != envelope.repository_full_name.casefold()
        or source.repository_id != str(checks.repository_id)
        or source.repository_id != str(policy.repository_id)
        or source.pull_request_number != envelope.pull_request_number
        or source.base_ref != envelope.base_ref
        or source.base_sha != envelope.base_sha
        or source.head_ref != envelope.head_ref
        or source.head_sha != envelope.head_sha
        or source.merge_base_sha != envelope.merge_base_sha
        or source.diff_manifest.base_sha != envelope.base_sha
        or source.diff_manifest.head_sha != envelope.head_sha
        or source.diff_manifest.sha256 != envelope.diff_manifest_sha256
        or source.diff_manifest.file_count != envelope.diff_file_count
        or source.diff_manifest.total_blob_bytes != envelope.diff_total_blob_bytes
    ):
        _fail("GitHub source evidence is not the exact repository, PR and diff manifest in the envelope.")
    _sha(source.evidence_sha256, "source evidence SHA-256")
    if source.diff_manifest.sha256 != hashlib.sha256(source.diff_manifest.canonical_bytes).hexdigest():
        _fail("Canonical diff manifest bytes do not match their SHA-256.")
    _parse_canonical_json(source.diff_manifest.canonical_bytes)
    source_document = {
        "schema_version": 1,
        "repository_full_name": source.repository_full_name,
        "repository_id": source.repository_id,
        "pull_request_number": source.pull_request_number,
        "base_ref": source.base_ref,
        "base_sha": source.base_sha,
        "base_tree_sha": source.base_tree_sha,
        "head_ref": source.head_ref,
        "head_sha": source.head_sha,
        "head_tree_sha": source.head_tree_sha,
        "merge_base_sha": source.merge_base_sha,
        "diff_manifest_sha256": source.diff_manifest.sha256,
        "diff_file_count": source.diff_manifest.file_count,
        "diff_total_blob_bytes": source.diff_manifest.total_blob_bytes,
        "verified_at": _timestamp(source.verified_at, "source.verified_at"),
    }
    if hashlib.sha256(canonical_json_bytes(source_document)).hexdigest() != source.evidence_sha256:
        _fail("Source evidence metadata does not reproduce its immutable evidence digest.")

    if (
        checks.repository_full_name.casefold() != envelope.repository_full_name.casefold()
        or checks.pull_request_number != envelope.pull_request_number
        or checks.head_sha != envelope.head_sha
        or len(envelope.required_ci_run_ids) != 1
        or len(envelope.required_codeql_run_ids) != 1
        or checks.ci_run.run_id != envelope.required_ci_run_ids[0]
        or checks.codeql_run.run_id != envelope.required_codeql_run_ids[0]
        or checks.sha256 != envelope.check_inventory_sha256
    ):
        _fail("Verified CI/CodeQL inventory does not match the envelope's exact run IDs and digest.")
    ci_associations = checks.ci_run.associated_pull_requests
    if (
        not isinstance(ci_associations, tuple)
        or len(ci_associations) != 1
        or not isinstance(ci_associations[0], dict)
        or ci_associations[0].get("number") != envelope.pull_request_number
        or ci_associations[0].get("head_ref") != envelope.head_ref
        or ci_associations[0].get("head_sha") != envelope.head_sha
        or ci_associations[0].get("base_ref") != envelope.base_ref
        or ci_associations[0].get("base_sha") != envelope.base_sha
    ):
        _fail("PR-event CI association must bind exactly the envelope's current base/head refs and SHAs.")
    bundle_time_for_runs = datetime.fromisoformat(
        _timestamp(verified_at or datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z"), "verified_at").replace("Z", "+00:00")
    )
    if checks.codeql_run.workflow_id == _CODEQL_WORKFLOW_ID:
        codeql_expected = ("dynamic", "completed", "success", _CODEQL_WORKFLOW_ID, _CODEQL_WORKFLOW_PATH)
        expected_codeql_branch = f"refs/pull/{envelope.pull_request_number}/head"
        expected_codeql_steps = _CODEQL_REQUIRED_STEPS
        if checks.codeql_artifacts:
            _fail("Default dynamic CodeQL evidence must not contain Stage 98 SARIF artifacts.")
    elif checks.codeql_run.workflow_id == _STAGE98_CODEQL_WORKFLOW_ID:
        codeql_expected = ("push", "completed", "success", _STAGE98_CODEQL_WORKFLOW_ID, _STAGE98_CODEQL_WORKFLOW_PATH)
        expected_codeql_branch = envelope.head_ref
        expected_codeql_steps = _STAGE98_CODEQL_REQUIRED_STEPS
        if (
            checks.codeql_run.workflow_name != "Stage 98 exact-head CodeQL"
            or len(checks.codeql_artifacts) != len(_STAGE98_CODEQL_ARTIFACT_NAMES)
            or tuple(sorted(item.name for item in checks.codeql_artifacts))
            != tuple(sorted(_STAGE98_CODEQL_ARTIFACT_NAMES))
        ):
            _fail("Stage 98 CodeQL evidence is missing its exact language workflow and SARIF artifact set.")
    else:
        _fail("CodeQL evidence does not match an allowlisted workflow profile.")

    for run, expected in (
        (checks.ci_run, ("pull_request", "completed", "success", _CI_WORKFLOW_ID, _CI_WORKFLOW_PATH)),
        (checks.codeql_run, codeql_expected),
    ):
        if (
            run.event != expected[0]
            or run.status != expected[1]
            or run.conclusion != expected[2]
            or run.workflow_id != expected[3]
            or run.workflow_path != expected[4]
            or run.head_sha != envelope.head_sha
            or run.repository_full_name.casefold() != envelope.repository_full_name.casefold()
            or run.repository_id != source.repository_id
            or run.repository_node_id != envelope.repository_node_id
            or _positive_int(run.run_id, "workflow run ID") < 1
            or _positive_int(run.run_attempt, "workflow run attempt") < 1
        ):
            _fail("A CI/CodeQL workflow run is stale or differs from the pinned workflow policy.")
        created = datetime.fromisoformat(_timestamp(run.created_at, "workflow run created_at").replace("Z", "+00:00"))
        updated = datetime.fromisoformat(_timestamp(run.updated_at, "workflow run updated_at").replace("Z", "+00:00"))
        completed = datetime.fromisoformat(_timestamp(run.completed_at, "workflow run completed_at").replace("Z", "+00:00"))
        if not (created <= updated <= completed <= bundle_time_for_runs):
            _fail("CI/CodeQL workflow run timestamps are inconsistent or future-dated.")
    if checks.ci_run.head_branch != envelope.head_ref:
        _fail("PR-event CI source branch does not match the reviewed head branch.")
    if checks.codeql_run.head_branch != expected_codeql_branch:
        _fail("CodeQL run ref does not match the reviewed pull-request head.")
    if (
        not isinstance(checks.ci_run.associated_pull_requests, tuple)
        or len(checks.ci_run.associated_pull_requests) != 1
        or checks.ci_run.associated_pull_requests[0].get("number") != envelope.pull_request_number
    ):
        _fail("PR-event CI must have exactly one association to the reviewed pull request.")
    _verify_job_set(
        checks.ci_jobs,
        expected_names=_CI_JOB_NAMES,
        expected_run=checks.ci_run,
        required_steps=_CI_REQUIRED_STEPS,
        label="PR-event CI",
    )
    _verify_job_set(
        checks.codeql_jobs,
        expected_names=_CODEQL_JOB_NAMES,
        expected_run=checks.codeql_run,
        required_steps=expected_codeql_steps,
        label="CodeQL",
    )
    all_job_ids = [item.job_id for item in checks.ci_jobs + checks.codeql_jobs]
    if len(all_job_ids) != len(set(all_job_ids)):
        _fail("CI and CodeQL job IDs must be unique across the combined inventory.")
    expected_check_bytes = canonical_check_inventory_bytes(
        envelope,
        ci_run=checks.ci_run,
        ci_jobs=checks.ci_jobs,
        codeql_run=checks.codeql_run,
        codeql_jobs=checks.codeql_jobs,
        codeql_artifacts=checks.codeql_artifacts,
    )
    if (
        checks.canonical_bytes != expected_check_bytes
        or checks.sha256 != hashlib.sha256(expected_check_bytes).hexdigest()
    ):
        _fail("Check inventory canonical bytes do not reproduce the exact run/job evidence.")

    ruleset = policy.ruleset
    contexts = tuple(item.context for item in ruleset.required_checks)
    deployment_ids = tuple(item.deployment_id for item in policy.deployments)
    if len(deployment_ids) != len(set(deployment_ids)):
        _fail("Deployment inventory contains duplicate deployment IDs.")
    for deployment in policy.deployments:
        if not isinstance(deployment, VerifiedDeployment) or not deployment.statuses:
            _fail("Every deployment must have a complete verified status history.")
        _positive_int(deployment.deployment_id, "deployment ID")
        if not isinstance(deployment.sha, str) or len(deployment.sha) != 40 or any(c not in "0123456789abcdef" for c in deployment.sha):
            _fail("Deployment source SHA must be a full lowercase Git SHA-1.")
        if (
            not isinstance(deployment.ref, str)
            or not deployment.ref
            or deployment.ref != deployment.ref.strip()
            or not isinstance(deployment.environment, str)
            or not deployment.environment
            or not isinstance(deployment.production_environment, bool)
            or not isinstance(deployment.transient_environment, bool)
        ):
            _fail("Deployment ref/environment metadata or environment flags are malformed.")
        deployment_created = datetime.fromisoformat(
            _timestamp(deployment.created_at, "deployment.created_at").replace("Z", "+00:00")
        )
        status_ids = tuple(item.status_id for item in deployment.statuses)
        if len(status_ids) != len(set(status_ids)):
            _fail("Deployment status history contains duplicate status IDs.")
        normalized_status_keys: list[tuple[str, int]] = []
        for status in deployment.statuses:
            if not isinstance(status, VerifiedDeploymentStatus):
                _fail("Deployment status history contains an unverified record.")
            status_id = _positive_int(status.status_id, "deployment status ID")
            if status.state not in {"error", "failure", "inactive", "in_progress", "queued", "pending", "success"}:
                _fail("Deployment status history contains an unknown state.")
            status_time_text = _timestamp(status.created_at, "deployment status created_at")
            status_time = datetime.fromisoformat(status_time_text.replace("Z", "+00:00"))
            if status_time < deployment_created:
                _fail("Deployment status predates deployment creation.")
            if status.environment is not None and status.environment != deployment.environment:
                _fail("Deployment status environment differs from the deployment environment.")
            normalized_status_keys.append((status_time_text, status_id))
        if normalized_status_keys != sorted(normalized_status_keys):
            _fail("Deployment status history is not in canonical chronological order.")
    computed_candidate_deployments = tuple(sorted(
        item.deployment_id for item in policy.deployments if item.sha == envelope.head_sha
    ))
    computed_production_in_progress = tuple(sorted(
        item.deployment_id
        for item in policy.deployments
        if item.production_environment and item.latest_state in {"queued", "pending", "in_progress"}
    ))
    if (
        computed_candidate_deployments != tuple(sorted(policy.candidate_head_deployments))
        or computed_production_in_progress != tuple(sorted(policy.in_progress_production_deployments))
    ):
        _fail("Deployment summary does not match the complete deployment/status inventory.")
    if any(
        item.sha == envelope.head_sha and item.production_environment
        for item in policy.deployments
    ):
        _fail("A production deployment exists for the unmerged candidate PR head.")
    if (
        policy.repository_full_name.casefold() != envelope.repository_full_name.casefold()
        or policy.pull_request_number != envelope.pull_request_number
        or policy.candidate_head_sha != envelope.head_sha
        or policy.default_branch != envelope.base_ref
        or policy.deployment_inventory_complete is not True
        or ruleset.ruleset_id != EXPECTED_DEFAULT_BRANCH_RULESET_ID
        or ruleset.name != "main"
        or ruleset.target != "branch"
        or ruleset.enforcement != "active"
        or ruleset.default_branch != envelope.base_ref
        or ruleset.required_approving_review_count != 1
        or ruleset.dismiss_stale_reviews_on_push is not True
        or ruleset.require_last_push_approval is not True
        or ruleset.required_review_thread_resolution is not True
        or ruleset.strict_required_status_checks_policy is not True
        or ruleset.deletion_blocked is not True
        or ruleset.non_fast_forward_blocked is not True
        or ruleset.bypass_actor_count != 0
        or ruleset.current_user_can_bypass != "never"
        or set(contexts) != _REQUIRED_CHECK_CONTEXTS
        or len(contexts) != len(_REQUIRED_CHECK_CONTEXTS)
        or any(item.integration_id != _EXPECTED_ACTIONS_INTEGRATION_ID for item in ruleset.required_checks)
        or policy.in_progress_production_deployments
    ):
        _fail("Live repository policy/deployment evidence does not meet the approved merge-safety policy.")
    if hashlib.sha256(policy.canonical_bytes).hexdigest() != policy.sha256:
        _fail("Repository policy canonical bytes do not match their evidence digest.")
    policy_document = _parse_canonical_json(policy.canonical_bytes)
    expected_policy_keys = {
        "schema_version",
        "repository_full_name",
        "repository_id",
        "repository_node_id",
        "default_branch",
        "pull_request_number",
        "base_ref",
        "base_sha",
        "head_ref",
        "head_sha",
        "source_manifest_sha256",
        "ruleset",
        "deployments",
        "candidate_head_deployments",
        "in_progress_production_deployments",
        "deployment_inventory_complete",
        "verified_at",
    }
    if not isinstance(policy_document, dict) or set(policy_document) != expected_policy_keys:
        _fail("Repository policy evidence does not contain the complete canonical field set.")
    if (
        policy_document["schema_version"] != 1
        or policy_document["repository_full_name"].casefold() != envelope.repository_full_name.casefold()
        or str(policy_document["repository_id"]) != str(policy.repository_id)
        or policy_document["repository_node_id"] != envelope.repository_node_id
        or policy_document["default_branch"] != envelope.base_ref
        or policy_document["pull_request_number"] != envelope.pull_request_number
        or policy_document["base_ref"] != envelope.base_ref
        or policy_document["base_sha"] != envelope.base_sha
        or policy_document["head_ref"] != envelope.head_ref
        or policy_document["head_sha"] != envelope.head_sha
        or policy_document["source_manifest_sha256"] != envelope.diff_manifest_sha256
        or policy_document["ruleset"] != ruleset.to_dict()
        or policy_document["deployments"] != [item.to_dict() for item in policy.deployments]
        or policy_document["candidate_head_deployments"] != list(policy.candidate_head_deployments)
        or policy_document["in_progress_production_deployments"] != list(policy.in_progress_production_deployments)
        or policy_document["deployment_inventory_complete"] is not True
        or policy_document["verified_at"] != policy.verified_at
    ):
        _fail("Repository policy canonical evidence does not reproduce the typed ruleset/deployment snapshot.")

    now_text = _timestamp(verified_at or datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z"), "verified_at")
    now = datetime.fromisoformat(now_text.replace("Z", "+00:00"))
    source_at = _timestamp(source.verified_at, "source.verified_at")
    checks_at = _timestamp(checks.verified_at, "checks.verified_at")
    policy_at = _timestamp(policy.verified_at, "policy.verified_at")
    for label, observed in (("source", source_at), ("checks", checks_at), ("policy", policy_at)):
        observed_time = datetime.fromisoformat(observed.replace("Z", "+00:00"))
        age = (now - observed_time).total_seconds()
        if age < 0 or age > _MAX_EVIDENCE_AGE_SECONDS:
            _fail(f"{label} evidence is future-dated or older than the five-minute freshness window.")

    ruleset_updated_at = _timestamp(ruleset.updated_at, "ruleset.updated_at")
    candidate_deployments = tuple(sorted(_positive_int(item, "candidate deployment ID") for item in policy.candidate_head_deployments))
    if len(candidate_deployments) != len(set(candidate_deployments)):
        _fail("Candidate deployment inventory contains duplicate IDs.")
    evidence_document = {
        "schema_version": 1,
        "envelope_sha256": envelope.sha256,
        "repository_full_name": envelope.repository_full_name,
        "repository_id": source.repository_id,
        "pull_request_number": envelope.pull_request_number,
        "base_ref": envelope.base_ref,
        "base_sha": envelope.base_sha,
        "merge_base_sha": envelope.merge_base_sha,
        "head_ref": envelope.head_ref,
        "head_sha": envelope.head_sha,
        "diff_manifest_sha256": envelope.diff_manifest_sha256,
        "source_evidence_sha256": source.evidence_sha256,
        "source_verified_at": source_at,
        "check_inventory_sha256": checks.sha256,
        "checks_verified_at": checks_at,
        "ci_run_id": checks.ci_run.run_id,
        "ci_run_attempt": checks.ci_run.run_attempt,
        "codeql_run_id": checks.codeql_run.run_id,
        "codeql_run_attempt": checks.codeql_run.run_attempt,
        "ci_job_ids": sorted(item.job_id for item in checks.ci_jobs),
        "codeql_job_ids": sorted(item.job_id for item in checks.codeql_jobs),
        "policy_evidence_sha256": policy.sha256,
        "policy_verified_at": policy_at,
        "ruleset_id": ruleset.ruleset_id,
        "ruleset_updated_at": ruleset_updated_at,
        "deployment_inventory_complete": True,
        "candidate_head_deployment_ids": list(candidate_deployments),
        "in_progress_production_deployments": [],
        "verified_at": now_text,
    }
    canonical = canonical_json_bytes(evidence_document)
    return VerifiedCouncilReviewEvidence(
        envelope_sha256=envelope.sha256,
        repository_full_name=envelope.repository_full_name,
        repository_id=source.repository_id,
        pull_request_number=envelope.pull_request_number,
        base_ref=envelope.base_ref,
        base_sha=envelope.base_sha,
        merge_base_sha=envelope.merge_base_sha,
        head_ref=envelope.head_ref,
        head_sha=envelope.head_sha,
        diff_manifest_sha256=envelope.diff_manifest_sha256,
        source_evidence_sha256=source.evidence_sha256,
        check_inventory_sha256=checks.sha256,
        policy_evidence_sha256=policy.sha256,
        ci_run_id=checks.ci_run.run_id,
        ci_run_attempt=checks.ci_run.run_attempt,
        codeql_run_id=checks.codeql_run.run_id,
        codeql_run_attempt=checks.codeql_run.run_attempt,
        ci_job_ids=tuple(sorted(item.job_id for item in checks.ci_jobs)),
        codeql_job_ids=tuple(sorted(item.job_id for item in checks.codeql_jobs)),
        ruleset_id=ruleset.ruleset_id,
        ruleset_updated_at=ruleset_updated_at,
        deployment_inventory_complete=True,
        candidate_head_deployment_ids=candidate_deployments,
        in_progress_production_deployments=(),
        source_verified_at=source_at,
        checks_verified_at=checks_at,
        policy_verified_at=policy_at,
        verified_at=now_text,
        canonical_bytes=canonical,
        sha256=hashlib.sha256(canonical).hexdigest(),
        source_evidence=source,
        check_inventory=checks,
        repository_policy=policy,
    )
