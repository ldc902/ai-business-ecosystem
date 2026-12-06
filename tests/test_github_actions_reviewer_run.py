from __future__ import annotations

import hashlib

import httpx
import pytest

from ai_company.council_review_envelope import CouncilReviewEnvelope
from ai_company.github_actions_oidc import VerifiedReviewerWorkflowIdentity
from ai_company.github_actions_reviewer_run import (
    GitHubActionsReviewerRunVerifier,
    GitHubReviewerRunUnavailable,
    GitHubReviewerRunVerificationError,
)

REPOSITORY = "ldc902/ai-business-ecosystem"
REPOSITORY_ID = "1474456259"
WORKFLOW_ID = 99887766
PR_NUMBER = 208
BASE_SHA = "a" * 40
HEAD_SHA = "b" * 40
CALLER_SHA = "c" * 40
RUN_ID = 123456789
ATTEMPT = 2


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def envelope(**changes):
    data = {
        "round_id": "5f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82",
        "repository_node_id": "R_kgDOV-Jqww",
        "repository_full_name": REPOSITORY,
        "repository_url": f"https://github.com/{REPOSITORY}",
        "pull_request_number": PR_NUMBER,
        "pull_request_url": f"https://github.com/{REPOSITORY}/pull/{PR_NUMBER}",
        "pull_request_state": "open",
        "pull_request_is_draft": True,
        "pull_request_author_node_id": "U_kgDOEajECg",
        "pull_request_author_login": "ldc902",
        "base_ref": "main",
        "base_sha": BASE_SHA,
        "head_ref": "feat/stage-98-council-bootstrap-2026-12-06",
        "head_sha": HEAD_SHA,
        "merge_base_sha": "d" * 40,
        "head_repository_node_id": "R_kgDOV-Jqww",
        "head_repository_full_name": REPOSITORY,
        "head_repository_url": f"https://github.com/{REPOSITORY}",
        "diff_manifest_sha256": digest("diff"),
        "diff_manifest_base_sha": BASE_SHA,
        "diff_manifest_head_sha": HEAD_SHA,
        "diff_manifest_schema_version": 1,
        "diff_file_count": 2,
        "diff_total_blob_bytes": 100,
        "check_inventory_sha256": digest("checks"),
        "required_ci_run_ids": (101,),
        "required_codeql_run_ids": (102,),
        "created_at": "2026-12-06T00:00:00Z",
        "expires_at": "2099-01-01T00:00:00Z",
        "verified_at": "2026-12-06T00:00:01Z",
    }
    data.update(changes)
    return CouncilReviewEnvelope(**data)


def identity(**changes):
    data = {
        "role": "architect",
        "agent_id": "architect",
        "credential_id": f"gha-{digest('jti')}",
        "run_id": "11111111-1111-4111-8111-111111111111",
        "correlation_id": "22222222-2222-4222-8222-222222222222",
        "repository_full_name": REPOSITORY,
        "repository_id": REPOSITORY_ID,
        "repository_owner_id": "296272906",
        "pull_request_number": PR_NUMBER,
        "head_ref": "feat/stage-98-council-bootstrap-2026-12-06",
        "base_ref": "main",
        "ref": f"refs/pull/{PR_NUMBER}/merge",
        "caller_sha": CALLER_SHA,
        "workflow_sha": "e" * 40,
        "workflow_run_id": RUN_ID,
        "workflow_run_attempt": ATTEMPT,
        "caller_workflow_ref": f"{REPOSITORY}/.github/workflows/council-review-dispatch.yml@refs/pull/{PR_NUMBER}/merge",
        "job_workflow_ref": f"{REPOSITORY}/.github/workflows/council-review-architect.yml@{'f' * 40}",
        "token_jti_sha256": digest("jti"),
        "claims_sha256": digest("claims"),
        "verified_at": "2026-12-06T00:00:02Z",
    }
    data.update(changes)
    return VerifiedReviewerWorkflowIdentity(**data)


def response_data(*, pr=None, run=None):
    repo = {"id": int(REPOSITORY_ID), "full_name": REPOSITORY}
    run_repo = {
        "id": int(REPOSITORY_ID),
        "name": "ai-business-ecosystem",
        "url": f"https://api.github.com/repos/{REPOSITORY}",
    }
    base = {"ref": "main", "sha": BASE_SHA, "repo": repo}
    head = {
        "ref": "feat/stage-98-council-bootstrap-2026-12-06",
        "sha": HEAD_SHA,
        "repo": repo,
    }
    pr_data = {
        "number": PR_NUMBER,
        "state": "open",
        "draft": True,
        "html_url": f"https://github.com/{REPOSITORY}/pull/{PR_NUMBER}",
        "base": base,
        "head": head,
    }
    run_data = {
        "id": RUN_ID,
        "run_attempt": ATTEMPT,
        "workflow_id": WORKFLOW_ID,
        "path": ".github/workflows/council-review-dispatch.yml",
        "name": "Council reviewer admission dispatch (no model execution or vote)",
        "event": "pull_request",
        "status": "in_progress",
        "conclusion": None,
        "head_branch": head["ref"],
        "head_sha": HEAD_SHA,
        "repository": repo,
        "head_repository": repo,
        "html_url": f"https://github.com/{REPOSITORY}/actions/runs/{RUN_ID}",
        "pull_requests": [
            {
                "number": PR_NUMBER,
                "head": {"ref": head["ref"], "sha": head["sha"], "repo": run_repo},
                "base": {"ref": base["ref"], "sha": base["sha"], "repo": run_repo},
            }
        ],
    }
    if pr:
        pr_data.update(pr)
    if run:
        run_data.update(run)
    return run_data, pr_data


def verifier(run, pr, *, status_code=200):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith(f"/actions/runs/{RUN_ID}"):
            payload = run
        elif request.url.path.endswith(f"/pulls/{PR_NUMBER}"):
            payload = pr
        else:
            return httpx.Response(404)
        return httpx.Response(status_code, json=payload)

    return GitHubActionsReviewerRunVerifier(
        repository_full_name=REPOSITORY,
        repository_id=REPOSITORY_ID,
        workflow_id=WORKFLOW_ID,
        transport=httpx.MockTransport(handler),
    )


def test_valid_oidc_identity_binds_to_one_open_pr_and_actions_run():
    run, pr = response_data()
    result = verifier(run, pr).verify(identity(), envelope())
    assert result.pull_request_number == PR_NUMBER
    assert result.workflow_run_id == RUN_ID
    assert result.workflow_run_attempt == ATTEMPT
    assert result.base_sha == BASE_SHA
    assert result.head_sha == HEAD_SHA
    assert result.caller_sha == CALLER_SHA
    assert result.envelope_sha256 == envelope().sha256
    assert len(result.evidence_sha256) == 64


@pytest.mark.parametrize(
    "run_changes",
    [
        {"id": RUN_ID + 1},
        {"run_attempt": ATTEMPT + 1},
        {"workflow_id": WORKFLOW_ID + 1},
        {"path": ".github/workflows/other.yml"},
        {"name": "Other"},
        {"event": "push"},
        {"status": "completed", "conclusion": "success"},
        {"head_sha": "f" * 40},
        {"head_branch": "attacker-branch"},
        {"head_repository": {"id": 1, "full_name": "attacker/fork"}},
        {"repository": {"id": 1, "full_name": "attacker/fork"}},
        {"pull_requests": []},
        {"pull_requests": [{"number": PR_NUMBER + 1}]},
        {"pull_requests": [{"number": PR_NUMBER}, {"number": PR_NUMBER}]},
    ],
)
def test_run_identity_and_pr_association_mismatches_are_rejected(run_changes):
    run, pr = response_data(run=run_changes)
    with pytest.raises(GitHubReviewerRunVerificationError):
        verifier(run, pr).verify(identity(), envelope())


@pytest.mark.parametrize(
    "pr_changes",
    [
        {"state": "closed"},
        {"number": PR_NUMBER + 1},
        {"base": {"ref": "release", "sha": BASE_SHA, "repo": {"id": int(REPOSITORY_ID), "full_name": REPOSITORY}}},
        {"base": {"ref": "main", "sha": "f" * 40, "repo": {"id": int(REPOSITORY_ID), "full_name": REPOSITORY}}},
        {"head": {"ref": "other", "sha": HEAD_SHA, "repo": {"id": int(REPOSITORY_ID), "full_name": REPOSITORY}}},
        {"head": {"ref": "feat/stage-98-council-bootstrap-2026-12-06", "sha": "f" * 40, "repo": {"id": int(REPOSITORY_ID), "full_name": REPOSITORY}}},
        {"head": {"ref": "feat/stage-98-council-bootstrap-2026-12-06", "sha": HEAD_SHA, "repo": {"id": 1, "full_name": "attacker/fork"}}},
        {"base": {"ref": "main", "sha": BASE_SHA, "repo": {"id": 1, "full_name": "attacker/repo"}}},
        {"html_url": "https://evil.example/ldc902/ai-business-ecosystem/pull/208"},
    ],
)
def test_pr_source_repository_and_sha_mismatches_are_rejected(pr_changes):
    run, pr = response_data(pr=pr_changes)
    with pytest.raises(GitHubReviewerRunVerificationError):
        verifier(run, pr).verify(identity(), envelope())


def test_oidc_identity_must_match_envelope_even_if_github_api_is_valid():
    run, pr = response_data()
    with pytest.raises(GitHubReviewerRunVerificationError):
        verifier(run, pr).verify(identity(head_ref="attacker"), envelope())
    with pytest.raises(GitHubReviewerRunVerificationError):
        verifier(run, pr).verify(identity(pull_request_number=PR_NUMBER + 1), envelope())


@pytest.mark.parametrize("status_code", [403, 404, 429, 500, 502, 503, 504])
def test_github_api_unavailable_statuses_fail_closed(status_code):
    run, pr = response_data()
    with pytest.raises(GitHubReviewerRunUnavailable):
        verifier(run, pr, status_code=status_code).verify(identity(), envelope())


def test_malformed_github_json_fails_closed():
    def handler(_request):
        return httpx.Response(200, content=b'{"id":1,"id":2}')

    check = GitHubActionsReviewerRunVerifier(
        repository_full_name=REPOSITORY,
        repository_id=REPOSITORY_ID,
        workflow_id=WORKFLOW_ID,
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(GitHubReviewerRunVerificationError):
        check.verify(identity(), envelope())
