from __future__ import annotations

import base64
import hashlib
import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from ai_company.council_review_candidate_builder import (
    CouncilReviewCandidateBuildBlocked,
    CouncilReviewCandidateBuildUnavailable,
    CouncilReviewCandidateBuilder,
)
from ai_company.github_actions_review_checks import (
    GitHubActionsCheckInventoryVerifier,
    _STAGE98_CODEQL_ARTIFACT_NAMES,
    _STAGE98_CODEQL_BRANCH,
    _STAGE98_CODEQL_REQUIRED_STEPS,
    _STAGE98_CODEQL_WORKFLOW_ID,
    _STAGE98_CODEQL_WORKFLOW_NAME,
    _STAGE98_CODEQL_WORKFLOW_PATH,
)
from ai_company.github_actions_review_source import GitHubReviewSourceVerifier

REPOSITORY = "ldc902/ai-business-ecosystem"
REPOSITORY_ID = 1474456259
REPOSITORY_NODE_ID = "R_kgDOV-Jqww"
PR_NUMBER = 208
BASE_SHA = "a" * 40
HEAD_SHA = "b" * 40
BASE_TREE_SHA = "1" * 40
HEAD_TREE_SHA = "2" * 40
HEAD_REF = "feat/stage-98-council-bootstrap-2026-12-06"
AUTHOR_NODE_ID = "U_kgDOEajECg"
AUTHOR_LOGIN = "ldc902"
RAW_BLOB = b"candidate_builder_value = 1\n"
BLOB_SHA = hashlib.sha1(
    b"blob " + str(len(RAW_BLOB)).encode("ascii") + b"\x00" + RAW_BLOB
).hexdigest()

CI_NAMES = (
    "test (ubuntu-latest, 3.11)",
    "test (ubuntu-latest, 3.12)",
    "test (macos-latest, 3.11)",
    "test (macos-latest, 3.12)",
    "test (windows-latest, 3.11)",
    "test (windows-latest, 3.12)",
)
CI_STEPS = (
    "Install project and test dependencies",
    "Compile source",
    "Run tests",
)
CODEQL_NAMES = (
    "Analyze (python)",
    "Analyze (actions)",
    "Analyze (javascript-typescript)",
)
CODEQL_STEPS = ("Perform CodeQL Analysis",)


def repo_object():
    return {
        "id": REPOSITORY_ID,
        "node_id": REPOSITORY_NODE_ID,
        "full_name": REPOSITORY,
        "name": "ai-business-ecosystem",
        "url": f"https://api.github.com/repos/{REPOSITORY}",
    }


def pr_association(*, head_ref: str = HEAD_REF):
    return {
        "number": PR_NUMBER,
        "head": {
            "ref": head_ref,
            "sha": HEAD_SHA,
            "repo": repo_object(),
        },
        "base": {
            "ref": "main",
            "sha": BASE_SHA,
            "repo": repo_object(),
        },
    }


def run_record(run_id: int, *, workflow_id: int, kind: str, run_number: int, conclusion: str = "success"):
    is_ci = kind == "ci"
    return {
        "id": run_id,
        "run_number": run_number,
        "run_attempt": 1,
        "workflow_id": workflow_id,
        "path": ".github/workflows/ci.yml" if is_ci else "dynamic/github-code-scanning/codeql",
        "name": "CI" if is_ci else "CodeQL",
        "event": "pull_request" if is_ci else "dynamic",
        "status": "completed",
        "conclusion": conclusion,
        "head_sha": HEAD_SHA,
        "head_branch": HEAD_REF if is_ci else f"refs/pull/{PR_NUMBER}/head",
        "repository": repo_object(),
        "head_repository": repo_object(),
        "pull_requests": [pr_association()] if is_ci else [],
        "created_at": "2026-12-06T05:55:00Z",
        "updated_at": "2026-12-06T05:56:00Z",
        "completed_at": "2026-12-06T05:56:00Z",
    }


def job_records(run: dict, names: tuple[str, ...], steps: tuple[str, ...], first_id: int):
    return [
        {
            "id": first_id + index,
            "run_id": run["id"],
            "run_attempt": 1,
            "name": name,
            "status": "completed",
            "conclusion": "success",
            "steps": [
                {"name": step, "status": "completed", "conclusion": "success"}
                for step in steps
            ],
        }
        for index, name in enumerate(names)
    ]


class GitHubFixture:
    def __init__(
        self,
        *,
        newest_ci_conclusion: str = "success",
        fork_head: bool = False,
        stage98_codeql: bool = False,
    ):
        self.head_ref = _STAGE98_CODEQL_BRANCH if stage98_codeql else HEAD_REF
        self.authorization_headers = []
        self.ci_latest = run_record(
            101,
            workflow_id=432768155,
            kind="ci",
            run_number=2,
            conclusion=newest_ci_conclusion,
        )
        self.ci_latest["head_branch"] = self.head_ref
        self.ci_latest["pull_requests"] = [pr_association(head_ref=self.head_ref)]
        self.codeql = run_record(201, workflow_id=438678570, kind="codeql", run_number=4)
        self.codeql_artifacts = []
        if stage98_codeql:
            self.codeql.update(
                workflow_id=_STAGE98_CODEQL_WORKFLOW_ID,
                path=_STAGE98_CODEQL_WORKFLOW_PATH,
                name=_STAGE98_CODEQL_WORKFLOW_NAME,
                event="push",
                head_branch=self.head_ref,
                pull_requests=[],
            )
            self.codeql_artifacts = [
                {
                    "id": 301 + index,
                    "name": name,
                    "size_in_bytes": 4096,
                    "digest": "sha256:" + hashlib.sha256(name.encode("utf-8")).hexdigest(),
                    "created_at": "2026-12-06T05:56:00.000000Z",
                    "expires_at": "2026-12-13T05:56:00.000000Z",
                    "expired": False,
                    "url": f"https://api.github.com/repos/{REPOSITORY}/actions/artifacts/{301 + index}",
                    "archive_download_url": f"https://api.github.com/repos/{REPOSITORY}/actions/artifacts/{301 + index}/zip",
                    "workflow_run": {
                        "id": 201,
                        "repository_id": REPOSITORY_ID,
                        "head_repository_id": REPOSITORY_ID,
                        "head_branch": self.head_ref,
                        "head_sha": HEAD_SHA,
                    },
                }
                for index, name in enumerate(_STAGE98_CODEQL_ARTIFACT_NAMES, start=1)
            ]
        self.fork_head = fork_head
        self.pr = {
            "number": PR_NUMBER,
            "state": "open",
            "draft": True,
            "html_url": f"https://github.com/{REPOSITORY}/pull/{PR_NUMBER}",
            "user": {"node_id": AUTHOR_NODE_ID, "login": AUTHOR_LOGIN},
            "base": {
                "ref": "main",
                "sha": BASE_SHA,
                "repo": repo_object(),
            },
            "head": {
                "ref": self.head_ref,
                "sha": HEAD_SHA,
                "repo": (
                    {"id": 999, "node_id": "fork-node", "full_name": "someone/fork"}
                    if fork_head else repo_object()
                ),
            },
        }

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.authorization_headers.append(request.headers.get("Authorization"))
        path = request.url.path
        if path == f"/repos/{REPOSITORY}/pulls/{PR_NUMBER}":
            return self.json(self.pr)
        if path == f"/repos/{REPOSITORY}/compare/{BASE_SHA}...{HEAD_SHA}":
            return self.json({
                "base_commit": {"sha": BASE_SHA},
                "head_commit": {"sha": HEAD_SHA},
                "merge_base_commit": {"sha": BASE_SHA},
            })
        if path == f"/repos/{REPOSITORY}/git/commits/{BASE_SHA}":
            return self.json({"sha": BASE_SHA, "tree": {"sha": BASE_TREE_SHA}})
        if path == f"/repos/{REPOSITORY}/git/commits/{HEAD_SHA}":
            return self.json({"sha": HEAD_SHA, "tree": {"sha": HEAD_TREE_SHA}})
        if path == f"/repos/{REPOSITORY}/git/trees/{BASE_TREE_SHA}":
            return self.json({"sha": BASE_TREE_SHA, "truncated": False, "tree": []})
        if path == f"/repos/{REPOSITORY}/git/trees/{HEAD_TREE_SHA}":
            return self.json({
                "sha": HEAD_TREE_SHA,
                "truncated": False,
                "tree": [{
                    "path": "src/candidate.py",
                    "mode": "100644",
                    "type": "blob",
                    "sha": BLOB_SHA,
                    "size": len(RAW_BLOB),
                }],
            })
        if path == f"/repos/{REPOSITORY}/git/blobs/{BLOB_SHA}":
            return self.json({
                "encoding": "base64",
                "content": base64.b64encode(RAW_BLOB).decode("ascii"),
            })

        if (
            path.endswith("/actions/workflows/432768155/runs")
            or path.endswith("/actions/workflows/438678570/runs")
            or path.endswith(f"/actions/workflows/{_STAGE98_CODEQL_WORKFLOW_ID}/runs")
        ):
            is_ci = "432768155" in path
            selected = self.ci_latest if is_ci else self.codeql
            return self.json({"total_count": 1, "workflow_runs": [selected]})
        if path == f"/repos/{REPOSITORY}/actions/runs/{self.ci_latest['id']}":
            return self.json(self.ci_latest)
        if path == f"/repos/{REPOSITORY}/actions/runs/{self.codeql['id']}":
            return self.json(self.codeql)
        if path.endswith(f"/actions/runs/{self.ci_latest['id']}/jobs"):
            return self.json({
                "total_count": len(CI_NAMES),
                "jobs": job_records(self.ci_latest, CI_NAMES, CI_STEPS, 1001),
            })
        if path.endswith(f"/actions/runs/{self.codeql['id']}/jobs"):
            steps = _STAGE98_CODEQL_REQUIRED_STEPS if self.codeql["workflow_id"] == _STAGE98_CODEQL_WORKFLOW_ID else CODEQL_STEPS
            return self.json({
                "total_count": len(CODEQL_NAMES),
                "jobs": job_records(self.codeql, CODEQL_NAMES, steps, 2001),
            })
        if path.endswith(f"/actions/runs/{self.codeql['id']}/artifacts"):
            return self.json({
                "total_count": len(self.codeql_artifacts),
                "artifacts": self.codeql_artifacts,
            })
        return httpx.Response(404, json={"message": f"Unhandled route: {path}"})

    @staticmethod
    def json(value):
        return httpx.Response(200, json=value)


def build_dependencies(
    fixture: GitHubFixture,
    *,
    clock=None,
    codeql_workflow_id: int = 438678570,
):
    transport = httpx.MockTransport(fixture.handler)
    source = GitHubReviewSourceVerifier(
        repository_full_name=REPOSITORY,
        repository_id=REPOSITORY_ID,
        repository_node_id=REPOSITORY_NODE_ID,
        transport=transport,
    )
    checks = GitHubActionsCheckInventoryVerifier(
        repository_full_name=REPOSITORY,
        repository_id=REPOSITORY_ID,
        repository_node_id=REPOSITORY_NODE_ID,
        codeql_workflow_id=codeql_workflow_id,
        transport=transport,
    )
    builder = CouncilReviewCandidateBuilder(
        source_verifier=source,
        check_verifier=checks,
        clock=clock,
    )
    return builder, source, checks


def test_builder_discovers_source_and_exact_latest_check_runs():
    now = datetime(2026, 12, 6, 6, 0, tzinfo=timezone.utc)
    fixture = GitHubFixture()
    builder, source, checks = build_dependencies(fixture, clock=lambda: now)

    envelope = builder.build(PR_NUMBER)

    assert envelope.pull_request_number == PR_NUMBER
    assert envelope.repository_full_name == REPOSITORY
    assert envelope.base_sha == BASE_SHA
    assert envelope.head_sha == HEAD_SHA
    assert envelope.required_ci_run_ids == (101,)
    assert envelope.required_codeql_run_ids == (201,)
    assert envelope.diff_file_count == 1
    assert len(envelope.check_inventory_sha256) == 64
    assert datetime.fromisoformat(envelope.expires_at.replace("Z", "+00:00")) > now

    # The registration-stage verifiers must independently reproduce the candidate.
    assert source.verify(envelope).diff_manifest.sha256 == envelope.diff_manifest_sha256
    assert checks.verify(envelope).sha256 == envelope.check_inventory_sha256


def test_builder_supports_exact_head_stage98_codeql_and_artifact_digest():
    now = datetime(2026, 12, 6, 6, 0, tzinfo=timezone.utc)
    fixture = GitHubFixture(stage98_codeql=True)
    builder, source, checks = build_dependencies(
        fixture,
        clock=lambda: now,
        codeql_workflow_id=_STAGE98_CODEQL_WORKFLOW_ID,
    )
    read_token = "github-read-token-for-candidate-builder"

    envelope = builder.build(PR_NUMBER, authorization_token=read_token)

    assert envelope.head_ref == _STAGE98_CODEQL_BRANCH
    assert envelope.required_ci_run_ids == (101,)
    assert envelope.required_codeql_run_ids == (201,)
    assert all(header == f"Bearer {read_token}" for header in fixture.authorization_headers)
    assert source.verify(envelope, authorization_token=read_token).diff_manifest.sha256 == envelope.diff_manifest_sha256
    verified_checks = checks.verify(envelope, authorization_token=read_token)
    assert verified_checks.codeql_run.workflow_id == _STAGE98_CODEQL_WORKFLOW_ID
    assert verified_checks.codeql_run.event == "push"
    assert tuple(item.name for item in verified_checks.codeql_artifacts) == tuple(
        sorted(_STAGE98_CODEQL_ARTIFACT_NAMES)
    )
    assert verified_checks.sha256 == envelope.check_inventory_sha256


def test_builder_rejects_stage98_profile_for_other_branch():
    now = datetime(2026, 12, 6, 6, 0, tzinfo=timezone.utc)
    fixture = GitHubFixture()
    builder, _source, _checks = build_dependencies(
        fixture,
        clock=lambda: now,
        codeql_workflow_id=_STAGE98_CODEQL_WORKFLOW_ID,
    )
    with pytest.raises(CouncilReviewCandidateBuildBlocked, match="exact enablement branch"):
        builder.build(PR_NUMBER)


def test_builder_does_not_fall_back_to_an_older_success_when_latest_run_failed():
    now = datetime(2026, 12, 6, 6, 0, tzinfo=timezone.utc)
    fixture = GitHubFixture(newest_ci_conclusion="failure")
    # A previous successful run is present, but run number 2 is the latest source-bound run.
    older = run_record(100, workflow_id=432768155, kind="ci", run_number=1, conclusion="success")
    def handler(request):
        if request.url.path.endswith("/actions/workflows/432768155/runs"):
            return fixture.json({"total_count": 2, "workflow_runs": [older, fixture.ci_latest]})
        return fixture.handler(request)

    transport = httpx.MockTransport(handler)
    source = GitHubReviewSourceVerifier(
        repository_full_name=REPOSITORY,
        repository_id=REPOSITORY_ID,
        repository_node_id=REPOSITORY_NODE_ID,
        transport=transport,
    )
    checks = GitHubActionsCheckInventoryVerifier(
        repository_full_name=REPOSITORY,
        repository_id=REPOSITORY_ID,
        repository_node_id=REPOSITORY_NODE_ID,
        transport=transport,
    )
    builder = CouncilReviewCandidateBuilder(source_verifier=source, check_verifier=checks, clock=lambda: now)

    with pytest.raises(CouncilReviewCandidateBuildUnavailable, match="latest PR-event CI run"):
        builder.build(PR_NUMBER)


def test_builder_rejects_fork_head_before_constructing_envelope():
    now = datetime(2026, 12, 6, 6, 0, tzinfo=timezone.utc)
    fixture = GitHubFixture(fork_head=True)
    builder, _source, _checks = build_dependencies(fixture, clock=lambda: now)

    with pytest.raises(CouncilReviewCandidateBuildBlocked):
        builder.build(PR_NUMBER)


def test_builder_rejects_non_aware_clock():
    fixture = GitHubFixture()
    builder, _source, _checks = build_dependencies(
        fixture,
        clock=lambda: datetime(2026, 12, 6, 6, 0),
    )

    with pytest.raises(CouncilReviewCandidateBuildBlocked, match="aware datetime"):
        builder.build(PR_NUMBER)
