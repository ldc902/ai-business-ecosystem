from __future__ import annotations

import hashlib
from dataclasses import replace

import pytest

from ai_company.council_review_envelope import (
    CouncilReviewEnvelope,
    DiffFile,
    GitTreeObject,
    build_diff_manifest,
    canonical_json_bytes,
)
from ai_company.council_review_evidence import (
    CouncilReviewEvidenceError,
    _parse_canonical_json,
    combine_verified_council_evidence,
)
from ai_company.github_actions_review_source import VerifiedGitHubSourceEvidence
from ai_company.github_actions_review_checks import (
    VerifiedGitHubCheckInventory,
    VerifiedWorkflowJob,
    VerifiedWorkflowRun,
    VerifiedWorkflowStep,
    canonical_check_inventory_bytes,
)
from ai_company.github_actions_review_policy import (
    VerifiedDeployment,
    VerifiedDeploymentStatus,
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
NOW = "2026-12-06T03:00:00.000000Z"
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


def make_envelope() -> CouncilReviewEnvelope:
    raw = b"verified council evidence fixture\n"
    obj = GitTreeObject(
        mode="100644",
        object_type="blob",
        object_id="1" * 40,
        classification="text",
        size_bytes=len(raw),
        blob_sha256=digest(raw),
    )
    manifest = build_diff_manifest(
        [
            DiffFile(
                path="src/reviewed.py",
                change_type="added",
                base=None,
                head=obj,
                patch_sha256=digest(b""),
            )
        ],
        base_sha=BASE_SHA,
        head_sha=HEAD_SHA,
    )
    return CouncilReviewEnvelope(
        round_id="5f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82",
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
        created_at=NOW,
        expires_at="2099-01-01T00:00:00Z",
        verified_at=NOW,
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
        created_at=NOW,
        updated_at=NOW,
        completed_at=NOW,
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


def make_ruleset() -> VerifiedRepositoryRuleset:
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
        created_at="2026-12-05T00:00:00Z",
        updated_at="2026-12-06T02:00:00Z",
    )


def build_inputs(*, now: str = NOW):
    envelope = replace(make_envelope(), verified_at=now, created_at=now)
    source_verified_at = now
    diff_manifest = build_diff_manifest(
        [
            DiffFile(
                path="src/reviewed.py",
                change_type="added",
                base=None,
                head=GitTreeObject(
                    mode="100644",
                    object_type="blob",
                    object_id="1" * 40,
                    classification="text",
                    size_bytes=len(b"verified council evidence fixture\n"),
                    blob_sha256=digest(b"verified council evidence fixture\n"),
                ),
                patch_sha256=digest(b""),
            )
        ],
        base_sha=BASE_SHA,
        head_sha=HEAD_SHA,
    )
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
        "diff_manifest_sha256": diff_manifest.sha256,
        "diff_file_count": diff_manifest.file_count,
        "diff_total_blob_bytes": diff_manifest.total_blob_bytes,
        "verified_at": source_verified_at,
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
        diff_manifest=diff_manifest,
        verified_at=source_verified_at,
        evidence_sha256=digest(canonical_json_bytes(source_document)),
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
    )
    codeql_run = make_run(
        run_id=CODEQL_ID,
        workflow_id=438678570,
        workflow_path="dynamic/github-code-scanning/codeql",
        workflow_name="CodeQL",
        event="dynamic",
        branch=f"refs/pull/{PR_NUMBER}/head",
        associated_prs=(),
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
    check_sha = digest(check_bytes)
    envelope = replace(envelope, check_inventory_sha256=check_sha)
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
        verified_at=now,
    )

    ruleset = make_ruleset()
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
        "verified_at": now,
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
        verified_at=now,
    )
    return envelope, source, checks, policy


def test_combines_exact_source_ci_codeql_ruleset_and_deployment_evidence():
    envelope, source, checks, policy = build_inputs()
    evidence = combine_verified_council_evidence(
        envelope,
        source=source,
        checks=checks,
        policy=policy,
        verified_at=NOW,
    )
    evidence.assert_matches(envelope)
    assert evidence.source_evidence_sha256 == source.evidence_sha256
    assert evidence.check_inventory_sha256 == checks.sha256
    assert evidence.policy_evidence_sha256 == policy.sha256
    assert evidence.ci_run_id == CI_ID
    assert evidence.codeql_run_id == CODEQL_ID
    assert evidence.deployment_inventory_complete is True
    assert evidence.candidate_head_deployment_ids == ()
    assert len(evidence.sha256) == 64


def test_rejects_source_head_or_diff_manifest_mismatch():
    envelope, source, checks, policy = build_inputs()
    with pytest.raises(CouncilReviewEvidenceError):
        combine_verified_council_evidence(
            envelope,
            source=replace(source, head_sha="f" * 40),
            checks=checks,
            policy=policy,
            verified_at=NOW,
        )
    with pytest.raises(CouncilReviewEvidenceError):
        combine_verified_council_evidence(
            envelope,
            source=replace(
                source,
                diff_manifest=replace(source.diff_manifest, sha256="f" * 64),
            ),
            checks=checks,
            policy=policy,
            verified_at=NOW,
        )


def test_rejects_wrong_run_ids_or_check_inventory_digest():
    envelope, source, checks, policy = build_inputs()
    with pytest.raises(CouncilReviewEvidenceError):
        combine_verified_council_evidence(
            envelope,
            source=source,
            checks=replace(checks, head_sha="f" * 40),
            policy=policy,
            verified_at=NOW,
        )
    with pytest.raises(CouncilReviewEvidenceError):
        combine_verified_council_evidence(
            replace(envelope, check_inventory_sha256="f" * 64),
            source=source,
            checks=checks,
            policy=policy,
            verified_at=NOW,
        )


def test_rejects_missing_matrix_job_and_failed_required_step():
    envelope, source, checks, policy = build_inputs()
    with pytest.raises(CouncilReviewEvidenceError):
        combine_verified_council_evidence(
            envelope,
            source=source,
            checks=replace(checks, ci_jobs=checks.ci_jobs[:-1]),
            policy=policy,
            verified_at=NOW,
        )
    failed_job = replace(
        checks.ci_jobs[0],
        required_steps=(
            VerifiedWorkflowStep(
                name=CI_STEPS[0],
                status="completed",
                conclusion="failure",
            ),
            *checks.ci_jobs[0].required_steps[1:],
        ),
    )
    with pytest.raises(CouncilReviewEvidenceError):
        combine_verified_council_evidence(
            envelope,
            source=source,
            checks=replace(checks, ci_jobs=(failed_job, *checks.ci_jobs[1:])),
            policy=policy,
            verified_at=NOW,
        )


def test_rejects_relaxed_ruleset_or_incomplete_deployment_inventory():
    envelope, source, checks, policy = build_inputs()
    with pytest.raises(CouncilReviewEvidenceError):
        combine_verified_council_evidence(
            envelope,
            source=source,
            checks=checks,
            policy=replace(
                policy,
                ruleset=replace(policy.ruleset, current_user_can_bypass="always"),
            ),
            verified_at=NOW,
        )
    with pytest.raises(CouncilReviewEvidenceError):
        combine_verified_council_evidence(
            envelope,
            source=source,
            checks=checks,
            policy=replace(policy, deployment_inventory_complete=False),
            verified_at=NOW,
        )


def test_rejects_in_progress_production_deployment_and_production_candidate_sha():
    envelope, source, checks, policy = build_inputs()
    with pytest.raises(CouncilReviewEvidenceError):
        combine_verified_council_evidence(
            envelope,
            source=source,
            checks=checks,
            policy=replace(policy, in_progress_production_deployments=(91,)),
            verified_at=NOW,
        )
    deployment = VerifiedDeployment(
        deployment_id=92,
        sha=HEAD_SHA,
        ref=HEAD_REF,
        environment="production",
        production_environment=True,
        transient_environment=False,
        created_at=NOW,
        statuses=(
            VerifiedDeploymentStatus(
                status_id=920,
                state="success",
                created_at=NOW,
                environment="production",
            ),
        ),
    )
    with pytest.raises(CouncilReviewEvidenceError):
        combine_verified_council_evidence(
            envelope,
            source=source,
            checks=checks,
            policy=replace(
                policy,
                deployments=(deployment,),
                candidate_head_deployments=(92,),
            ),
            verified_at=NOW,
        )


def test_rejects_stale_or_noncanonical_policy_evidence():
    envelope, source, checks, policy = build_inputs()
    old = "2026-12-06T02:54:59.000000Z"
    with pytest.raises(CouncilReviewEvidenceError):
        combine_verified_council_evidence(
            envelope,
            source=replace(source, verified_at=old),
            checks=checks,
            policy=policy,
            verified_at=NOW,
        )
    with pytest.raises(CouncilReviewEvidenceError):
        combine_verified_council_evidence(
            envelope,
            source=source,
            checks=checks,
            policy=replace(policy, sha256="f" * 64),
            verified_at=NOW,
        )


def test_strict_canonical_json_parser_rejects_duplicate_keys_and_noncanonical_bytes():
    with pytest.raises(CouncilReviewEvidenceError):
        _parse_canonical_json(b'{"a":1,"a":2}')
    with pytest.raises(CouncilReviewEvidenceError):
        _parse_canonical_json(b'{ "a":1}')
    with pytest.raises(CouncilReviewEvidenceError):
        _parse_canonical_json(b'{"a":NaN}')
    assert _parse_canonical_json(canonical_json_bytes({"a": 1, "b": [True, None]})) == {
        "a": 1,
        "b": [True, None],
    }


def test_combined_evidence_rejects_unconfigured_ruleset_identity():
    envelope, source, checks, policy = build_inputs()
    stale_ruleset = replace(policy.ruleset, ruleset_id=28823231)
    stale_policy = replace(policy, ruleset=stale_ruleset)
    with pytest.raises(CouncilReviewEvidenceError):
        combine_verified_council_evidence(
            envelope,
            source=source,
            checks=checks,
            policy=stale_policy,
            verified_at=NOW,
        )


def test_combined_evidence_retains_typed_source_checks_and_policy_for_packet_building():
    envelope, source, checks, policy = build_inputs(now=NOW)
    evidence = combine_verified_council_evidence(
        envelope,
        source=source,
        checks=checks,
        policy=policy,
        verified_at=NOW,
    )
    evidence.assert_matches(envelope)
    assert evidence.source_evidence is source
    assert evidence.check_inventory is checks
    assert evidence.repository_policy is policy


def test_combined_evidence_assert_matches_binds_check_inventory_hash():
    envelope, source, checks, policy = build_inputs()
    evidence = combine_verified_council_evidence(
        envelope,
        source=source,
        checks=checks,
        policy=policy,
        verified_at=NOW,
    )
    evidence.assert_matches(envelope)
    with pytest.raises(CouncilReviewEvidenceError):
        evidence.assert_matches(replace(envelope, check_inventory_sha256="f" * 64))
