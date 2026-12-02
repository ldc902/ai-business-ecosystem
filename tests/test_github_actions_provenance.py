from __future__ import annotations

import httpx
import pytest

from ai_company.github_actions_provenance import (
    GitHubActionsRunVerifier,
    GitHubActionsUnavailable,
    GitHubActionsVerificationError,
    repository_full_name,
)


REPOSITORY_URL = "https://github.com/acme/example-product"
SOURCE_BRANCH = "feat/source-bound-task"
SOURCE_SHA = "a" * 40
RUN_ID = 123456789


def run_payload(**overrides):
    payload = {
        "id": RUN_ID,
        "name": "CI",
        "path": ".github/workflows/ci.yml",
        "workflow_id": 42,
        "event": "pull_request",
        "status": "completed",
        "conclusion": "success",
        "head_branch": SOURCE_BRANCH,
        "head_sha": SOURCE_SHA,
        "run_attempt": 1,
        "created_at": "2026-12-02T10:00:00Z",
        "updated_at": "2026-12-02T10:05:00Z",
        "html_url": f"https://github.com/acme/example-product/actions/runs/{RUN_ID}",
        "repository": {"full_name": "acme/example-product"},
        "head_repository": {"full_name": "acme/example-product"},
    }
    payload.update(overrides)
    return payload


def jobs_payload(**overrides):
    jobs = []
    for job_id, python_version in enumerate(("3.11", "3.12"), start=1):
        jobs.append({
            "id": job_id,
            "run_id": RUN_ID,
            "name": f"test ({python_version})",
            "status": "completed",
            "conclusion": "success",
            "steps": [
                {"name": "Set up job", "status": "completed", "conclusion": "success"},
                {
                    "name": "Install project and test dependencies",
                    "status": "completed",
                    "conclusion": "success",
                },
                {"name": "Compile source", "status": "completed", "conclusion": "success"},
                {"name": "Run tests", "status": "completed", "conclusion": "success"},
            ],
        })
    payload = {"total_count": 2, "jobs": jobs}
    payload.update(overrides)
    return payload


def make_verifier(run=None, jobs=None, *, status_code=200):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if request.url.path.endswith("/jobs"):
            if status_code != 200:
                return httpx.Response(status_code, json={"message": "unavailable"}, request=request)
            return httpx.Response(200, json=jobs or jobs_payload(), request=request)
        if status_code != 200:
            return httpx.Response(status_code, json={"message": "unavailable"}, request=request)
        return httpx.Response(200, json=run or run_payload(), request=request)

    verifier = GitHubActionsRunVerifier(transport=httpx.MockTransport(handler))
    return verifier, calls


def test_repository_url_only_accepts_exact_public_github_repository_identity():
    assert repository_full_name(REPOSITORY_URL) == "acme/example-product"
    assert repository_full_name("https://github.com/acme/example-product.git") == "acme/example-product"
    for invalid in (
        "http://github.com/acme/example-product",
        "https://github.com.evil.test/acme/example-product",
        "https://user:pass@github.com/acme/example-product",
        "https://github.com:8443/acme/example-product",
        "https://github.com/acme/example-product/tree/main",
        "https://github.com/acme/example-product?redirect=https://evil.test",
    ):
        with pytest.raises(GitHubActionsVerificationError):
            repository_full_name(invalid)


def test_verifies_exact_source_sha_workflow_and_both_python_matrix_jobs():
    verifier, calls = make_verifier()
    verified = verifier.verify(
        repository_url=REPOSITORY_URL,
        workflow_run_id=RUN_ID,
        expected_branch=SOURCE_BRANCH,
        expected_sha=SOURCE_SHA,
    )
    assert verified.repository_full_name == "acme/example-product"
    assert verified.workflow_run_id == RUN_ID
    assert verified.workflow_path == ".github/workflows/ci.yml"
    assert verified.head_branch == SOURCE_BRANCH
    assert verified.head_sha == SOURCE_SHA
    assert verified.status == "completed"
    assert verified.conclusion == "success"
    assert verified.job_names == ("test (3.11)", "test (3.12)")
    assert len(verified.jobs_sha256) == 64
    assert len(verified.verification_sha256) == 64
    assert len(calls) == 2
    assert all(request.url.host == "api.github.com" for request in calls)
    assert all("Authorization" not in request.headers for request in calls)
    assert calls[1].url.params["filter"] == "latest"


@pytest.mark.parametrize(
    "overrides",
    [
        {"id": RUN_ID + 1},
        {"head_sha": "b" * 40},
        {"head_branch": "main"},
        {"path": ".github/workflows/untrusted.yml"},
        {"name": "Untrusted"},
        {"event": "workflow_dispatch"},
        {"status": "in_progress"},
        {"conclusion": "failure"},
        {"head_repository": {"full_name": "fork/attacker"}},
        {"repository": {"full_name": "other/repository"}},
    ],
)
def test_rejects_run_metadata_that_does_not_match_the_pinned_ci_workflow(overrides):
    verifier, _ = make_verifier(run=run_payload(**overrides))
    with pytest.raises(GitHubActionsVerificationError):
        verifier.verify(
            repository_url=REPOSITORY_URL,
            workflow_run_id=RUN_ID,
            expected_branch=SOURCE_BRANCH,
            expected_sha=SOURCE_SHA,
        )


def test_rejects_failed_or_incomplete_matrix_jobs():
    failed = jobs_payload()
    failed["jobs"][0]["conclusion"] = "failure"
    verifier, _ = make_verifier(jobs=failed)
    with pytest.raises(GitHubActionsVerificationError):
        verifier.verify(
            repository_url=REPOSITORY_URL,
            workflow_run_id=RUN_ID,
            expected_branch=SOURCE_BRANCH,
            expected_sha=SOURCE_SHA,
        )

    missing_step = jobs_payload()
    missing_step["jobs"][1]["steps"] = [
        step for step in missing_step["jobs"][1]["steps"]
        if step["name"] != "Run tests"
    ]
    verifier, _ = make_verifier(jobs=missing_step)
    with pytest.raises(GitHubActionsVerificationError):
        verifier.verify(
            repository_url=REPOSITORY_URL,
            workflow_run_id=RUN_ID,
            expected_branch=SOURCE_BRANCH,
            expected_sha=SOURCE_SHA,
        )


def test_rejects_missing_matrix_job_and_duplicate_job_identity():
    missing = jobs_payload(total_count=1, jobs=jobs_payload()["jobs"][:1])
    verifier, _ = make_verifier(jobs=missing)
    with pytest.raises(GitHubActionsVerificationError):
        verifier.verify(
            repository_url=REPOSITORY_URL,
            workflow_run_id=RUN_ID,
            expected_branch=SOURCE_BRANCH,
            expected_sha=SOURCE_SHA,
        )

    duplicate = jobs_payload()
    duplicate["jobs"][1]["id"] = duplicate["jobs"][0]["id"]
    verifier, _ = make_verifier(jobs=duplicate)
    with pytest.raises(GitHubActionsVerificationError):
        verifier.verify(
            repository_url=REPOSITORY_URL,
            workflow_run_id=RUN_ID,
            expected_branch=SOURCE_BRANCH,
            expected_sha=SOURCE_SHA,
        )

    wrong_run = jobs_payload()
    wrong_run["jobs"][1]["run_id"] = RUN_ID + 1
    verifier, _ = make_verifier(jobs=wrong_run)
    with pytest.raises(GitHubActionsVerificationError):
        verifier.verify(
            repository_url=REPOSITORY_URL,
            workflow_run_id=RUN_ID,
            expected_branch=SOURCE_BRANCH,
            expected_sha=SOURCE_SHA,
        )


def test_github_api_rate_limit_or_missing_run_is_reported_as_unavailable():
    for status_code in (403, 404, 429, 503):
        verifier, _ = make_verifier(status_code=status_code)
        with pytest.raises(GitHubActionsUnavailable):
            verifier.verify(
                repository_url=REPOSITORY_URL,
                workflow_run_id=RUN_ID,
                expected_branch=SOURCE_BRANCH,
                expected_sha=SOURCE_SHA,
            )
