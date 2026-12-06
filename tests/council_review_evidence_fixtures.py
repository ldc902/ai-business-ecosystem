from __future__ import annotations

import hashlib
from dataclasses import replace
import uuid
from datetime import datetime, timedelta, timezone

from ai_company.council_review_envelope import (
    CouncilReviewEnvelope,
    DiffFile,
    GitTreeObject,
    build_diff_manifest,
    canonical_json_bytes,
)
from ai_company.github_actions_review_source import VerifiedGitHubSourceEvidence, VerifiedSourcePatch
from ai_company.github_actions_review_checks import (
    VerifiedGitHubCheckInventory,
    VerifiedWorkflowJob,
    VerifiedWorkflowRun,
    VerifiedWorkflowStep,
    canonical_check_inventory_bytes,
)
from ai_company.github_actions_review_policy import (
    VerifiedGitHubRepositoryPolicy,
    VerifiedRepositoryRuleset,
    VerifiedRequiredCheck,
    EXPECTED_DEFAULT_BRANCH_RULESET_ID,
)

REPOSITORY = "ldc902/ai-business-ecosystem"
REPOSITORY_ID = "1474456259"
REPOSITORY_NODE_ID = "R_kgDOV-Jqww"
PR_NUMBER = 208
BASE_SHA = "a" * 40
HEAD_SHA = "b" * 40
MERGE_BASE_SHA = BASE_SHA
HEAD_REF = "feat/stage-98-council-bootstrap-2026-12-06"
CI_ID = 1001
CODEQL_ID = 1002

CI_NAMES = (
    "test (ubuntu-latest, 3.11)",
    "test (ubuntu-latest, 3.12)",
    "test (macos-latest, 3.11)",
    "test (macos-latest, 3.12)",
    "test (windows-latest, 3.11)",
    "test (windows-latest, 3.12)",
)
CODEQL_NAMES = (
    "Analyze (python)",
    "Analyze (actions)",
    "Analyze (javascript-typescript)",
)
CI_STEPS = (
    "Install project and test dependencies",
    "Compile source",
    "Run tests",
)
CODEQL_STEPS = ("Perform CodeQL Analysis",)
REQUIRED_CONTEXTS = set(CI_NAMES) | set(CODEQL_NAMES)


def digest(value: bytes | str) -> str:
    raw = value.encode("utf-8") if isinstance(value, str) else value
    return hashlib.sha256(raw).hexdigest()


def _stamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


_REVIEWED_SOURCE = b"verified council evidence fixture\\n"
_REVIEWED_PATCH = (
    "--- /dev/null\\n"
    "+++ src/reviewed.py\\n"
    "@@ -0,0 +1 @@\\n"
    "+verified council evidence fixture\\n"
)


def _diff_file():
    obj = GitTreeObject(
        mode="100644",
        object_type="blob",
        object_id="1" * 40,
        classification="text",
        size_bytes=len(_REVIEWED_SOURCE),
        blob_sha256=digest(_REVIEWED_SOURCE),
    )
    return DiffFile(
        path="src/reviewed.py",
        change_type="added",
        base=None,
        head=obj,
        patch_sha256=digest(_REVIEWED_PATCH.encode("utf-8")),
    )


def _diff_manifest():
    return build_diff_manifest(
        [_diff_file()],
        base_sha=BASE_SHA,
        head_sha=HEAD_SHA,
    )


def make_envelope(now: str | None = None) -> CouncilReviewEnvelope:
    stamp = now or _stamp(datetime.now(timezone.utc))
    manifest = _diff_manifest()
    return CouncilReviewEnvelope(
        round_id=str(uuid.uuid4()),
        repository_node_id=REPOSITORY_NODE_ID,
        repository_full_name=REPOSITORY,
        repository_url=f"https://github.com/{REPOSITORY}",
        pull_request_number=PR_NUMBER,
        pull_request_url=f"https://github.com/{REPOSITORY}/pull/{PR_NUMBER}",
        pull_request_state="open",
        pull_request_is_draft=True,
        pull_request_author_node_id="U_kgDOEajECg",
        pull_request_author_login="ldc902",
        base_ref="main",
        base_sha=BASE_SHA,
        head_ref=HEAD_REF,
        head_sha=HEAD_SHA,
        merge_base_sha=MERGE_BASE_SHA,
        head_repository_node_id=REPOSITORY_NODE_ID,
        head_repository_full_name=REPOSITORY,
        head_repository_url=f"https://github.com/{REPOSITORY}",
        diff_manifest_sha256=manifest.sha256,
        diff_manifest_base_sha=BASE_SHA,
        diff_manifest_head_sha=HEAD_SHA,
        diff_manifest_schema_version=1,
        diff_file_count=manifest.file_count,
        diff_total_blob_bytes=manifest.total_blob_bytes,
        check_inventory_sha256="0" * 64,
        required_ci_run_ids=(CI_ID,),
        required_codeql_run_ids=(CODEQL_ID,),
        created_at=stamp,
        expires_at="2099-01-01T00:00:00Z",
        verified_at=stamp,
    )


def make_run(
    *,
    run_id: int,
    workflow_id: int,
    workflow_path: str,
    workflow_name: str,
    event: str,
    branch: str,
    associated_prs: tuple[dict, ...],
    now: str,
) -> VerifiedWorkflowRun:
    return VerifiedWorkflowRun(
        run_id=run_id,
        run_attempt=1,
        workflow_id=workflow_id,
        workflow_path=workflow_path,
        workflow_name=workflow_name,
        event=event,
        status="completed",
        conclusion="success",
        head_sha=HEAD_SHA,
        head_branch=branch,
        repository_id=REPOSITORY_ID,
        repository_node_id=REPOSITORY_NODE_ID,
        repository_full_name=REPOSITORY,
        created_at=now,
        updated_at=now,
        completed_at=now,
        associated_pull_requests=associated_prs,
    )


def make_jobs(names: tuple[str, ...], *, run_id: int, steps: tuple[str, ...], first_job_id: int):
    return tuple(
        VerifiedWorkflowJob(
            job_id=first_job_id + index,
            run_id=run_id,
            run_attempt=1,
            name=name,
            status="completed",
            conclusion="success",
            required_steps=tuple(
                VerifiedWorkflowStep(name=step, status="completed", conclusion="success")
                for step in steps
            ),
        )
        for index, name in enumerate(names)
    )


def make_ruleset(now: str) -> VerifiedRepositoryRuleset:
    current = datetime.fromisoformat(now.replace("Z", "+00:00"))
    return VerifiedRepositoryRuleset(
        ruleset_id=EXPECTED_DEFAULT_BRANCH_RULESET_ID,
        name="main",
        target="branch",
        enforcement="active",
        default_branch="main",
        required_approving_review_count=1,
        dismiss_stale_reviews_on_push=True,
        require_last_push_approval=True,
        required_review_thread_resolution=True,
        strict_required_status_checks_policy=True,
        required_checks=tuple(
            VerifiedRequiredCheck(context=context, integration_id=15368)
            for context in sorted(REQUIRED_CONTEXTS)
        ),
        deletion_blocked=True,
        non_fast_forward_blocked=True,
        bypass_actor_count=0,
        current_user_can_bypass="never",
        created_at=_stamp(current - timedelta(days=1)),
        updated_at=_stamp(current - timedelta(minutes=1)),
    )


def build_inputs(*, now: str | None = None):
    stamp = now or _stamp(datetime.now(timezone.utc))
    envelope = make_envelope(stamp)
    manifest = _diff_manifest()
    source_document = {
        "schema_version": 1,
        "repository_full_name": REPOSITORY,
        "repository_id": REPOSITORY_ID,
        "pull_request_number": PR_NUMBER,
        "base_ref": "main",
        "base_sha": BASE_SHA,
        "base_tree_sha": "4" * 40,
        "head_ref": HEAD_REF,
        "head_sha": HEAD_SHA,
        "head_tree_sha": "5" * 40,
        "merge_base_sha": MERGE_BASE_SHA,
        "diff_manifest_sha256": manifest.sha256,
        "diff_file_count": manifest.file_count,
        "diff_total_blob_bytes": manifest.total_blob_bytes,
        "verified_at": stamp,
    }
    source = VerifiedGitHubSourceEvidence(
        repository_full_name=REPOSITORY,
        repository_id=REPOSITORY_ID,
        pull_request_number=PR_NUMBER,
        base_ref="main",
        base_sha=BASE_SHA,
        base_tree_sha="4" * 40,
        head_ref=HEAD_REF,
        head_sha=HEAD_SHA,
        head_tree_sha="5" * 40,
        merge_base_sha=MERGE_BASE_SHA,
        diff_manifest=manifest,
        verified_at=stamp,
        evidence_sha256=digest(canonical_json_bytes(source_document)),
        review_patches=(VerifiedSourcePatch(_diff_file(), _REVIEWED_PATCH),),
    )
    ci_run = make_run(
        run_id=CI_ID,
        workflow_id=432768155,
        workflow_path=".github/workflows/ci.yml",
        workflow_name="CI",
        event="pull_request",
        branch=HEAD_REF,
        associated_prs=(
            {
                "number": PR_NUMBER,
                "head_ref": HEAD_REF,
                "head_sha": HEAD_SHA,
                "base_ref": "main",
                "base_sha": BASE_SHA,
            },
        ),
        now=stamp,
    )
    codeql_run = make_run(
        run_id=CODEQL_ID,
        workflow_id=438678570,
        workflow_path="dynamic/github-code-scanning/codeql",
        workflow_name="CodeQL",
        event="dynamic",
        branch=f"refs/pull/{PR_NUMBER}/head",
        associated_prs=(),
        now=stamp,
    )
    ci_jobs = make_jobs(CI_NAMES, run_id=CI_ID, steps=CI_STEPS, first_job_id=2001)
    codeql_jobs = make_jobs(CODEQL_NAMES, run_id=CODEQL_ID, steps=CODEQL_STEPS, first_job_id=3001)
    check_bytes = canonical_check_inventory_bytes(
        envelope,
        ci_run=ci_run,
        ci_jobs=ci_jobs,
        codeql_run=codeql_run,
        codeql_jobs=codeql_jobs,
    )
    envelope = replace(envelope, check_inventory_sha256=digest(check_bytes))
    check_bytes = canonical_check_inventory_bytes(
        envelope,
        ci_run=ci_run,
        ci_jobs=ci_jobs,
        codeql_run=codeql_run,
        codeql_jobs=codeql_jobs,
    )
    checks = VerifiedGitHubCheckInventory(
        repository_full_name=REPOSITORY,
        repository_id=REPOSITORY_ID,
        pull_request_number=PR_NUMBER,
        head_sha=HEAD_SHA,
        ci_run=ci_run,
        ci_jobs=ci_jobs,
        codeql_run=codeql_run,
        codeql_jobs=codeql_jobs,
        canonical_bytes=check_bytes,
        sha256=digest(check_bytes),
        verified_at=stamp,
    )
    ruleset = make_ruleset(stamp)
    policy_document = {
        "schema_version": 1,
        "repository_full_name": REPOSITORY,
        "repository_id": REPOSITORY_ID,
        "repository_node_id": REPOSITORY_NODE_ID,
        "default_branch": "main",
        "pull_request_number": PR_NUMBER,
        "base_ref": "main",
        "base_sha": BASE_SHA,
        "head_ref": HEAD_REF,
        "head_sha": HEAD_SHA,
        "source_manifest_sha256": envelope.diff_manifest_sha256,
        "ruleset": ruleset.to_dict(),
        "deployments": [],
        "candidate_head_deployments": [],
        "in_progress_production_deployments": [],
        "deployment_inventory_complete": True,
        "verified_at": stamp,
    }
    policy_bytes = canonical_json_bytes(policy_document)
    policy = VerifiedGitHubRepositoryPolicy(
        repository_full_name=REPOSITORY,
        repository_id=REPOSITORY_ID,
        default_branch="main",
        pull_request_number=PR_NUMBER,
        candidate_head_sha=HEAD_SHA,
        ruleset=ruleset,
        deployments=(),
        candidate_head_deployments=(),
        in_progress_production_deployments=(),
        deployment_inventory_complete=True,
        canonical_bytes=policy_bytes,
        sha256=digest(policy_bytes),
        verified_at=stamp,
    )
    return envelope, source, checks, policy
