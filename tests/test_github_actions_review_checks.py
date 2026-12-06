from __future__ import annotations

import hashlib
from dataclasses import replace
from copy import deepcopy

import httpx
import pytest

from ai_company.council_review_envelope import (
    CouncilReviewEnvelope,
    DiffFile,
    GitTreeObject,
    build_diff_manifest,
)
from ai_company.github_actions_review_checks import (
    GitHubActionsCheckInventoryVerifier,
    GitHubCheckInventoryError,
    GitHubCheckInventoryUnavailable,
    VerifiedCodeQLArtifact,
    VerifiedWorkflowJob,
    VerifiedWorkflowRun,
    VerifiedWorkflowStep,
    canonical_check_inventory_bytes,
)

REPOSITORY = "ldc902/ai-business-ecosystem"
REPOSITORY_ID = "1474456259"
REPOSITORY_NODE_ID = "R_kgDOV-Jqww"
PR_NUMBER = 208
BASE_SHA = "a" * 40
HEAD_SHA = "b" * 40
MERGE_BASE_SHA = "c" * 40
AUTHOR_NODE_ID = "U_kgDOEajECg"
AUTHOR_LOGIN = "ldc902"
BASE_REF = "main"
HEAD_REF = "feat/stage-98-council-bootstrap-2026-12-06"
STAGE98_CODEQL_BRANCH = "feat/stage-98-council-enable-2026-12-06"
CI_RUN_ID = 501
CODEQL_RUN_ID = 502
CI_WORKFLOW_ID = 432768155
CODEQL_WORKFLOW_ID = 438678570
STAGE98_CODEQL_WORKFLOW_ID = 442953007
STAGE98_CODEQL_WORKFLOW_PATH = ".github/workflows/stage-98-codeql.yml"
STAGE98_CODEQL_WORKFLOW_NAME = "Stage 98 exact-head CodeQL"
STAGE98_CODEQL_STEPS = (
    "Perform CodeQL analysis",
    "Summarize local SARIF findings",
    "Retain SARIF artifact for independent review",
)
STAGE98_CODEQL_ARTIFACT_NAMES = (
    "stage-98-codeql-python",
    "stage-98-codeql-javascript-typescript",
    "stage-98-codeql-actions",
)
CI_JOB_NAMES = (
    "test (ubuntu-latest, 3.11)",
    "test (ubuntu-latest, 3.12)",
    "test (macos-latest, 3.11)",
    "test (macos-latest, 3.12)",
    "test (windows-latest, 3.11)",
    "test (windows-latest, 3.12)",
)
CODEQL_JOB_NAMES = (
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
CREATED = "2026-12-06T01:00:00.000000Z"
UPDATED = "2026-12-06T01:10:00.000000Z"
COMPLETED = "2026-12-06T01:09:00.000000Z"


def make_envelope(check_sha: str = "0" * 64) -> CouncilReviewEnvelope:
    raw = b"new source\n"
    tree_obj = GitTreeObject(
        mode="100644",
        object_type="blob",
        object_id="1" * 40,
        classification="text",
        size_bytes=len(raw),
        blob_sha256=hashlib.sha256(raw).hexdigest(),
    )
    manifest = build_diff_manifest(
        [
            DiffFile(
                path="src/new.py",
                change_type="added",
                base=None,
                head=tree_obj,
                patch_sha256=hashlib.sha256(b"").hexdigest(),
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
        pull_request_author_node_id=AUTHOR_NODE_ID,
        pull_request_author_login=AUTHOR_LOGIN,
        base_ref=BASE_REF,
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
        check_inventory_sha256=check_sha,
        required_ci_run_ids=(CI_RUN_ID,),
        required_codeql_run_ids=(CODEQL_RUN_ID,),
        created_at=CREATED,
        expires_at="2099-01-01T00:00:00Z",
        verified_at="2026-12-06T01:00:01Z",
    )


def run_snapshot(
    *,
    run_id: int,
    workflow_id: int,
    workflow_path: str,
    workflow_name: str,
    event: str,
    head_branch: str,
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
        head_branch=head_branch,
        repository_id=REPOSITORY_ID,
        repository_node_id=REPOSITORY_NODE_ID,
        repository_full_name=REPOSITORY,
        created_at=CREATED,
        updated_at=UPDATED,
        completed_at=COMPLETED,
        associated_pull_requests=associated_prs,
    )


def job_snapshot(job_id: int, run_id: int, run_name: str, steps: tuple[str, ...]) -> VerifiedWorkflowJob:
    return VerifiedWorkflowJob(
        job_id=job_id,
        run_id=run_id,
        run_attempt=1,
        name=run_name,
        status="completed",
        conclusion="success",
        required_steps=tuple(
            VerifiedWorkflowStep(name=name, status="completed", conclusion="success")
            for name in steps
        ),
    )


def expected_digest() -> str:
    pr_association = ({
        "number": PR_NUMBER,
        "head_ref": HEAD_REF,
        "head_sha": HEAD_SHA,
        "base_ref": BASE_REF,
        "base_sha": BASE_SHA,
    },)
    ci_run = run_snapshot(
        run_id=CI_RUN_ID,
        workflow_id=CI_WORKFLOW_ID,
        workflow_path=".github/workflows/ci.yml",
        workflow_name="CI",
        event="pull_request",
        head_branch=HEAD_REF,
        associated_prs=pr_association,
    )
    codeql_run = run_snapshot(
        run_id=CODEQL_RUN_ID,
        workflow_id=CODEQL_WORKFLOW_ID,
        workflow_path="dynamic/github-code-scanning/codeql",
        workflow_name=f"PR #{PR_NUMBER}",
        event="dynamic",
        head_branch=f"refs/pull/{PR_NUMBER}/head",
        associated_prs=(),
    )
    ci_jobs = tuple(
        job_snapshot(1000 + index, CI_RUN_ID, name, CI_STEPS)
        for index, name in enumerate(CI_JOB_NAMES, start=1)
    )
    ql_jobs = tuple(
        job_snapshot(2000 + index, CODEQL_RUN_ID, name, CODEQL_STEPS)
        for index, name in enumerate(CODEQL_JOB_NAMES, start=1)
    )
    placeholder = make_envelope()
    payload = canonical_check_inventory_bytes(
        placeholder,
        ci_run=ci_run,
        ci_jobs=ci_jobs,
        codeql_run=codeql_run,
        codeql_jobs=ql_jobs,
    )
    return hashlib.sha256(payload).hexdigest()


def raw_run(
    *,
    run_id: int,
    workflow_id: int,
    workflow_path: str,
    workflow_name: str,
    event: str,
    head_branch: str,
    pull_requests: list[dict],
) -> dict:
    repo = {
        "id": int(REPOSITORY_ID),
        "node_id": REPOSITORY_NODE_ID,
        "name": "ai-business-ecosystem",
        "full_name": REPOSITORY,
    }
    return {
        "id": run_id,
        "run_attempt": 1,
        "workflow_id": workflow_id,
        "path": workflow_path,
        "name": workflow_name,
        "event": event,
        "status": "completed",
        "conclusion": "success",
        "head_sha": HEAD_SHA,
        "head_branch": head_branch,
        "repository": deepcopy(repo),
        "head_repository": deepcopy(repo),
        "created_at": CREATED,
        "updated_at": UPDATED,
        "completed_at": COMPLETED,
        "pull_requests": deepcopy(pull_requests),
    }


def compact_repo() -> dict:
    return {
        "id": int(REPOSITORY_ID),
        "name": "ai-business-ecosystem",
        "url": f"https://api.github.com/repos/{REPOSITORY}",
    }


def pr_association() -> dict:
    return {
        "number": PR_NUMBER,
        "head": {"ref": HEAD_REF, "sha": HEAD_SHA, "repo": compact_repo()},
        "base": {"ref": BASE_REF, "sha": BASE_SHA, "repo": compact_repo()},
    }


def raw_jobs(run_id: int, names: tuple[str, ...], required_steps: tuple[str, ...], start_id: int) -> dict:
    return {
        "total_count": len(names),
        "jobs": [
            {
                "id": start_id + index,
                "run_id": run_id,
                "run_attempt": 1,
                "name": name,
                "status": "completed",
                "conclusion": "success",
                "steps": [
                    {"name": step, "status": "completed", "conclusion": "success"}
                    for step in required_steps
                ],
            }
            for index, name in enumerate(names, start=1)
        ],
    }


def fixture_data() -> dict:
    ci = raw_run(
        run_id=CI_RUN_ID,
        workflow_id=CI_WORKFLOW_ID,
        workflow_path=".github/workflows/ci.yml",
        workflow_name="CI",
        event="pull_request",
        head_branch=HEAD_REF,
        pull_requests=[pr_association()],
    )
    codeql = raw_run(
        run_id=CODEQL_RUN_ID,
        workflow_id=CODEQL_WORKFLOW_ID,
        workflow_path="dynamic/github-code-scanning/codeql",
        workflow_name=f"PR #{PR_NUMBER}",
        event="dynamic",
        head_branch=f"refs/pull/{PR_NUMBER}/head",
        pull_requests=[],
    )
    return {
        "runs": {CI_RUN_ID: ci, CODEQL_RUN_ID: codeql},
        "jobs": {
            CI_RUN_ID: raw_jobs(CI_RUN_ID, CI_JOB_NAMES, CI_STEPS, 1000),
            CODEQL_RUN_ID: raw_jobs(CODEQL_RUN_ID, CODEQL_JOB_NAMES, CODEQL_STEPS, 2000),
        },
        "artifacts": [],
    }


def make_verifier(
    data: dict,
    *,
    mutation=None,
    failure_status: int | None = None,
    codeql_workflow_id: int = CODEQL_WORKFLOW_ID,
):
    state = deepcopy(data)

    def handler(request: httpx.Request) -> httpx.Response:
        if mutation is not None:
            mutation(request, state)
        path = request.url.path
        parts = path.split("/")
        if "/actions/runs/" in path and path.endswith("/artifacts"):
            return httpx.Response(200, json={
                "total_count": len(state.get("artifacts", [])),
                "artifacts": state.get("artifacts", []),
            })
        if "/actions/runs/" in path and path.endswith("/jobs"):
            run_id = int(parts[-2])
            if failure_status is not None and run_id == CI_RUN_ID:
                return httpx.Response(failure_status)
            value = state["jobs"].get(run_id)
            return httpx.Response(200, json=value) if value is not None else httpx.Response(404)
        if "/actions/runs/" in path:
            run_id = int(parts[-1])
            value = state["runs"].get(run_id)
            return httpx.Response(200, json=value) if value is not None else httpx.Response(404)
        return httpx.Response(404)

    return GitHubActionsCheckInventoryVerifier(
        repository_full_name=REPOSITORY,
        repository_id=REPOSITORY_ID,
        repository_node_id=REPOSITORY_NODE_ID,
        codeql_workflow_id=codeql_workflow_id,
        transport=httpx.MockTransport(handler),
    )


def valid_envelope() -> CouncilReviewEnvelope:
    return replace(make_envelope(), check_inventory_sha256=expected_digest())


def stage98_artifact(name: str, artifact_id: int) -> dict:
    created_at = "2026-12-06T01:08:00Z"
    expires_at = "2026-12-13T01:08:00Z"
    base_url = f"https://api.github.com/repos/{REPOSITORY}/actions/artifacts/{artifact_id}"
    return {
        "id": artifact_id,
        "name": name,
        "size_in_bytes": 4096 + artifact_id % 100,
        "digest": "sha256:" + hashlib.sha256(name.encode("utf-8")).hexdigest(),
        "created_at": created_at,
        "expires_at": expires_at,
        "expired": False,
        "url": base_url,
        "archive_download_url": base_url + "/zip",
        "workflow_run": {
            "id": CODEQL_RUN_ID,
            "repository_id": int(REPOSITORY_ID),
            "head_repository_id": int(REPOSITORY_ID),
            "head_branch": STAGE98_CODEQL_BRANCH,
            "head_sha": HEAD_SHA,
        },
    }


def stage98_fixture_data() -> dict:
    data = fixture_data()
    data["runs"][CI_RUN_ID]["head_branch"] = STAGE98_CODEQL_BRANCH
    data["runs"][CI_RUN_ID]["pull_requests"][0]["head"]["ref"] = STAGE98_CODEQL_BRANCH
    data["runs"][CODEQL_RUN_ID].update(
        workflow_id=STAGE98_CODEQL_WORKFLOW_ID,
        path=STAGE98_CODEQL_WORKFLOW_PATH,
        name=STAGE98_CODEQL_WORKFLOW_NAME,
        event="push",
        head_branch=STAGE98_CODEQL_BRANCH,
        pull_requests=[],
    )
    data["jobs"][CODEQL_RUN_ID] = raw_jobs(
        CODEQL_RUN_ID,
        CODEQL_JOB_NAMES,
        STAGE98_CODEQL_STEPS,
        2000,
    )
    data["artifacts"] = [
        stage98_artifact(name, 3000 + index)
        for index, name in enumerate(STAGE98_CODEQL_ARTIFACT_NAMES, start=1)
    ]
    return data


def stage98_expected_digest() -> str:
    pr_associations = ({
        "number": PR_NUMBER,
        "head_ref": STAGE98_CODEQL_BRANCH,
        "head_sha": HEAD_SHA,
        "base_ref": BASE_REF,
        "base_sha": BASE_SHA,
    },)
    ci_run = run_snapshot(
        run_id=CI_RUN_ID,
        workflow_id=CI_WORKFLOW_ID,
        workflow_path=".github/workflows/ci.yml",
        workflow_name="CI",
        event="pull_request",
        head_branch=STAGE98_CODEQL_BRANCH,
        associated_prs=pr_associations,
    )
    codeql_run = run_snapshot(
        run_id=CODEQL_RUN_ID,
        workflow_id=STAGE98_CODEQL_WORKFLOW_ID,
        workflow_path=STAGE98_CODEQL_WORKFLOW_PATH,
        workflow_name=STAGE98_CODEQL_WORKFLOW_NAME,
        event="push",
        head_branch=STAGE98_CODEQL_BRANCH,
        associated_prs=(),
    )
    ci_jobs = tuple(
        job_snapshot(1000 + index, CI_RUN_ID, name, CI_STEPS)
        for index, name in enumerate(CI_JOB_NAMES, start=1)
    )
    codeql_jobs = tuple(
        job_snapshot(2000 + index, CODEQL_RUN_ID, name, STAGE98_CODEQL_STEPS)
        for index, name in enumerate(CODEQL_JOB_NAMES, start=1)
    )
    placeholder = replace(make_envelope(), head_ref=STAGE98_CODEQL_BRANCH)
    artifacts = tuple(
        VerifiedCodeQLArtifact(
            artifact_id=3000 + index,
            name=name,
            size_in_bytes=4096 + (3000 + index) % 100,
            digest="sha256:" + hashlib.sha256(name.encode("utf-8")).hexdigest(),
            created_at="2026-12-06T01:08:00.000000Z",
            expires_at="2026-12-13T01:08:00.000000Z",
            workflow_run_id=CODEQL_RUN_ID,
            repository_id=REPOSITORY_ID,
            head_branch=STAGE98_CODEQL_BRANCH,
            head_sha=HEAD_SHA,
            archive_download_url=f"https://api.github.com/repos/{REPOSITORY}/actions/artifacts/{3000 + index}/zip",
        )
        for index, name in enumerate(STAGE98_CODEQL_ARTIFACT_NAMES, start=1)
    )
    payload = canonical_check_inventory_bytes(
        placeholder,
        ci_run=ci_run,
        ci_jobs=ci_jobs,
        codeql_run=codeql_run,
        codeql_jobs=codeql_jobs,
        codeql_artifacts=artifacts,
    )
    return hashlib.sha256(payload).hexdigest()


def test_verifies_exact_pr_ci_matrix_and_dynamic_codeql_analyzers():
    evidence = make_verifier(fixture_data()).verify(
        valid_envelope(), verified_at="2026-12-06T01:20:00Z"
    )
    assert evidence.head_sha == HEAD_SHA
    assert evidence.ci_run.run_id == CI_RUN_ID
    assert evidence.ci_run.event == "pull_request"
    assert [job.name for job in evidence.ci_jobs] == sorted(CI_JOB_NAMES)
    assert evidence.codeql_run.run_id == CODEQL_RUN_ID
    assert evidence.codeql_run.event == "dynamic"
    assert evidence.codeql_run.associated_pull_requests == ()
    assert [job.name for job in evidence.codeql_jobs] == sorted(CODEQL_JOB_NAMES)
    assert evidence.sha256 == valid_envelope().check_inventory_sha256
    assert len(evidence.canonical_bytes) > 0


def test_verifies_stage98_branch_pinned_codeql_with_exact_artifact_inventory():
    data = stage98_fixture_data()
    envelope = replace(make_envelope(), head_ref=STAGE98_CODEQL_BRANCH, check_inventory_sha256=stage98_expected_digest())
    evidence = make_verifier(
        data,
        codeql_workflow_id=STAGE98_CODEQL_WORKFLOW_ID,
    ).verify(envelope, verified_at="2026-12-06T01:20:00Z")

    assert evidence.codeql_run.workflow_id == STAGE98_CODEQL_WORKFLOW_ID
    assert evidence.codeql_run.workflow_path == STAGE98_CODEQL_WORKFLOW_PATH
    assert evidence.codeql_run.event == "push"
    assert evidence.codeql_run.head_branch == STAGE98_CODEQL_BRANCH
    assert tuple(item.name for item in evidence.codeql_artifacts) == tuple(
        sorted(STAGE98_CODEQL_ARTIFACT_NAMES)
    )
    assert all(item.workflow_run_id == CODEQL_RUN_ID for item in evidence.codeql_artifacts)
    assert evidence.sha256 == envelope.check_inventory_sha256


@pytest.mark.parametrize(
    "mutate",
    [
        lambda data: data["runs"][CODEQL_RUN_ID].update(head_sha="9" * 40),
        lambda data: data["runs"][CODEQL_RUN_ID].update(head_branch="attacker-branch"),
        lambda data: data["artifacts"].pop(),
        lambda data: data["artifacts"][0].update(expired=True),
        lambda data: data["artifacts"][0].update(digest="sha1:" + "0" * 40),
        lambda data: data["artifacts"][0]["workflow_run"].update(head_sha="9" * 40),
        lambda data: data["artifacts"][0]["workflow_run"].update(id=999999),
    ],
)
def test_stage98_codeql_rejects_stale_or_incomplete_artifact_inventory(mutate):
    data = stage98_fixture_data()
    mutate(data)
    envelope = replace(make_envelope(), check_inventory_sha256=stage98_expected_digest())
    with pytest.raises(GitHubCheckInventoryError):
        make_verifier(
            data,
            codeql_workflow_id=STAGE98_CODEQL_WORKFLOW_ID,
        ).verify(envelope)


def test_stage98_codeql_profile_rejects_other_branch_even_with_successful_artifacts():
    data = stage98_fixture_data()
    envelope = replace(
        make_envelope(),
        head_ref="different-enabled-branch",
        check_inventory_sha256=stage98_expected_digest(),
    )
    with pytest.raises(GitHubCheckInventoryError):
        make_verifier(
            data,
            codeql_workflow_id=STAGE98_CODEQL_WORKFLOW_ID,
        ).verify(envelope)


def test_unknown_codeql_workflow_id_is_rejected_during_configuration():
    with pytest.raises(ValueError):
        make_verifier(
            fixture_data(),
            codeql_workflow_id=999999,
        )


def test_push_event_cannot_substitute_for_required_pr_event_ci():
    data = fixture_data()

    def mutate(request, state):
        if request.url.path.endswith(f"/runs/{CI_RUN_ID}"):
            state["runs"][CI_RUN_ID]["event"] = "push"

    with pytest.raises(GitHubCheckInventoryError):
        make_verifier(data, mutation=mutate).verify(valid_envelope())


@pytest.mark.parametrize(
    "mutation",
    [
        lambda d: d["runs"][CI_RUN_ID].update(head_sha="9" * 40),
        lambda d: d["runs"][CI_RUN_ID].update(head_branch="different-branch"),
        lambda d: d["runs"][CI_RUN_ID].update(workflow_id=999),
        lambda d: d["runs"][CI_RUN_ID].update(path=".github/workflows/other.yml"),
        lambda d: d["runs"][CI_RUN_ID].update(pull_requests=[]),
        lambda d: d["runs"][CI_RUN_ID]["pull_requests"][0].update(number=999),
        lambda d: d["runs"][CI_RUN_ID]["pull_requests"][0]["head"].update(sha="9" * 40),
        lambda d: d["runs"][CI_RUN_ID]["pull_requests"][0]["base"]["repo"].update(id=999),
        lambda d: d["runs"][CODEQL_RUN_ID].update(head_branch="refs/pull/999/head"),
        lambda d: d["runs"][CODEQL_RUN_ID].update(event="push"),
        lambda d: d["runs"][CODEQL_RUN_ID].update(workflow_id=999),
        lambda d: d["runs"][CODEQL_RUN_ID].update(head_sha="9" * 40),
    ],
)
def test_wrong_run_source_workflow_or_pr_identity_fails_closed(mutation):
    data = fixture_data()
    mutation(data)
    with pytest.raises(GitHubCheckInventoryError):
        make_verifier(data).verify(valid_envelope())


def test_dynamic_codeql_without_pr_association_is_valid_when_sha_and_branch_match():
    data = fixture_data()
    evidence = make_verifier(data).verify(valid_envelope())
    assert evidence.codeql_run.associated_pull_requests == ()


@pytest.mark.parametrize("key", ["ci", "codeql"])
def test_missing_duplicate_and_extra_jobs_fail_closed(key):
    data = fixture_data()
    run_id = CI_RUN_ID if key == "ci" else CODEQL_RUN_ID
    jobs = data["jobs"][run_id]["jobs"]
    data["jobs"][run_id]["jobs"] = jobs[:-1]
    data["jobs"][run_id]["total_count"] = len(jobs) - 1
    with pytest.raises(GitHubCheckInventoryError):
        make_verifier(data).verify(valid_envelope())

    data = fixture_data()
    run_id = CI_RUN_ID if key == "ci" else CODEQL_RUN_ID
    jobs = data["jobs"][run_id]["jobs"]
    jobs[-1]["name"] = jobs[0]["name"]
    with pytest.raises(GitHubCheckInventoryError):
        make_verifier(data).verify(valid_envelope())

    data = fixture_data()
    run_id = CI_RUN_ID if key == "ci" else CODEQL_RUN_ID
    names = CI_JOB_NAMES if key == "ci" else CODEQL_JOB_NAMES
    steps = CI_STEPS if key == "ci" else CODEQL_STEPS
    data["jobs"][run_id]["jobs"].append({
        "id": 9999,
        "run_id": run_id,
        "run_attempt": 1,
        "name": "unexpected extra job",
        "status": "completed",
        "conclusion": "success",
        "steps": [{"name": s, "status": "completed", "conclusion": "success"} for s in steps],
    })
    data["jobs"][run_id]["total_count"] += 1
    with pytest.raises(GitHubCheckInventoryError):
        make_verifier(data).verify(valid_envelope())


@pytest.mark.parametrize("job_index,step_name", [(0, CI_STEPS[0]), (1, CI_STEPS[1]), (2, CI_STEPS[2])])
def test_each_required_ci_test_step_must_succeed(job_index, step_name):
    data = fixture_data()
    step = next(s for s in data["jobs"][CI_RUN_ID]["jobs"][job_index]["steps"] if s["name"] == step_name)
    step["conclusion"] = "failure"
    with pytest.raises(GitHubCheckInventoryUnavailable):
        make_verifier(data).verify(valid_envelope())


def test_codeql_analysis_step_must_succeed():
    data = fixture_data()
    data["jobs"][CODEQL_RUN_ID]["jobs"][0]["steps"][0]["conclusion"] = "failure"
    with pytest.raises(GitHubCheckInventoryUnavailable):
        make_verifier(data).verify(valid_envelope())


def test_incomplete_or_failed_workflow_runs_are_not_accepted():
    data = fixture_data()
    data["runs"][CI_RUN_ID]["status"] = "in_progress"
    data["runs"][CI_RUN_ID]["conclusion"] = None
    with pytest.raises(GitHubCheckInventoryUnavailable):
        make_verifier(data).verify(valid_envelope())

    data = fixture_data()
    data["runs"][CODEQL_RUN_ID]["conclusion"] = "failure"
    with pytest.raises(GitHubCheckInventoryUnavailable):
        make_verifier(data).verify(valid_envelope())


def test_failed_job_or_wrong_attempt_is_rejected():
    data = fixture_data()
    data["jobs"][CI_RUN_ID]["jobs"][0]["conclusion"] = "failure"
    with pytest.raises(GitHubCheckInventoryUnavailable):
        make_verifier(data).verify(valid_envelope())

    data = fixture_data()
    data["jobs"][CI_RUN_ID]["jobs"][0]["run_attempt"] = 2
    with pytest.raises(GitHubCheckInventoryError):
        make_verifier(data).verify(valid_envelope())


def test_multiple_required_run_ids_are_rejected():
    env = replace(
        valid_envelope(),
        required_ci_run_ids=(CI_RUN_ID, CI_RUN_ID + 1),
    )
    with pytest.raises(GitHubCheckInventoryError):
        make_verifier(fixture_data()).verify(env)


def test_inventory_digest_must_match_exact_run_and_job_snapshots():
    env = make_envelope("f" * 64)
    with pytest.raises(GitHubCheckInventoryError):
        make_verifier(fixture_data()).verify(env)


@pytest.mark.parametrize("status", [403, 404, 409, 422, 429, 500, 502, 503, 504])
def test_missing_or_unavailable_github_evidence_fails_closed(status):
    with pytest.raises(GitHubCheckInventoryUnavailable):
        make_verifier(fixture_data(), failure_status=status).verify(valid_envelope())


def test_dynamic_codeql_rejects_a_supplied_mismatched_pr_association():
    data = fixture_data()
    data["runs"][CODEQL_RUN_ID]["pull_requests"] = [pr_association()]
    data["runs"][CODEQL_RUN_ID]["pull_requests"][0]["number"] = 999
    with pytest.raises(GitHubCheckInventoryError):
        make_verifier(data).verify(valid_envelope())


def test_any_other_failed_step_blocks_a_successful_job():
    data = fixture_data()
    data["jobs"][CI_RUN_ID]["jobs"][0]["steps"].append({
        "name": "Optional validation",
        "status": "completed",
        "conclusion": "failure",
    })
    with pytest.raises(GitHubCheckInventoryUnavailable):
        make_verifier(data).verify(valid_envelope())


def test_forked_run_repository_is_rejected():
    data = fixture_data()
    data["runs"][CI_RUN_ID]["head_repository"].update(
        id=999,
        node_id="R_fork",
        full_name="attacker/fork",
        name="fork",
    )
    with pytest.raises(GitHubCheckInventoryError):
        make_verifier(data).verify(valid_envelope())


def test_run_attempt_is_captured_and_bound_to_each_job():
    data = fixture_data()
    data["runs"][CI_RUN_ID]["run_attempt"] = 2
    data["jobs"][CI_RUN_ID]["jobs"] = [
        {**job, "run_attempt": 2} for job in data["jobs"][CI_RUN_ID]["jobs"]
    ]
    with pytest.raises(GitHubCheckInventoryError):
        # The immutable envelope digest was prepared for attempt 1 and must not
        # silently accept a rerun under the same run ID.
        make_verifier(data).verify(valid_envelope())
