from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone
from dataclasses import replace

import pytest

from ai_company.council_review_envelope import (
    CouncilReviewEnvelope,
    DiffFile,
    GitTreeObject,
    build_diff_manifest,
)
from ai_company.github_app_installation_token import GitHubAppInstallationToken
import ai_company.github_council_review_evidence_loader as loader_module
from ai_company.github_council_review_evidence_loader import (
    GitHubCouncilReviewEvidenceLoader,
    GitHubCouncilReviewEvidenceLoaderError,
    GitHubCouncilReviewEvidenceLoaderUnavailable,
)

REPOSITORY = "ldc902/ai-business-ecosystem"
REPOSITORY_ID = 1474456259
REPOSITORY_NODE_ID = "R_kgDOV-Jqww"
TOKEN = "ghs_repository_read_only_token_000000000000"
NOW = datetime.now(timezone.utc)
PERMISSIONS = (
    ("actions", "read"),
    ("checks", "read"),
    ("contents", "read"),
    ("deployments", "read"),
    ("metadata", "read"),
    ("pull_requests", "read"),
)


def _envelope() -> CouncilReviewEnvelope:
    raw = b"reviewed source\n"
    tree = GitTreeObject(
        mode="100644",
        object_type="blob",
        object_id="a" * 40,
        classification="text",
        size_bytes=len(raw),
        blob_sha256=hashlib.sha256(raw).hexdigest(),
    )
    manifest = build_diff_manifest(
        [
            DiffFile(
                path="src/reviewed.py",
                change_type="added",
                base=None,
                head=tree,
                patch_sha256=hashlib.sha256(b"").hexdigest(),
            )
        ],
        base_sha="b" * 40,
        head_sha="c" * 40,
    )
    return CouncilReviewEnvelope(
        round_id="5f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82",
        repository_node_id=REPOSITORY_NODE_ID,
        repository_full_name=REPOSITORY,
        repository_url=f"https://github.com/{REPOSITORY}",
        pull_request_number=212,
        pull_request_url=f"https://github.com/{REPOSITORY}/pull/212",
        pull_request_state="open",
        pull_request_is_draft=True,
        pull_request_author_node_id="U_kgDOEajECg",
        pull_request_author_login="ldc902",
        base_ref="main",
        base_sha="b" * 40,
        head_ref="feat/stage-98-council-enable-2026-12-06",
        head_sha="c" * 40,
        merge_base_sha="b" * 40,
        head_repository_node_id=REPOSITORY_NODE_ID,
        head_repository_full_name=REPOSITORY,
        head_repository_url=f"https://github.com/{REPOSITORY}",
        diff_manifest_sha256=manifest.sha256,
        diff_manifest_base_sha="b" * 40,
        diff_manifest_head_sha="c" * 40,
        diff_manifest_schema_version=1,
        diff_file_count=manifest.file_count,
        diff_total_blob_bytes=manifest.total_blob_bytes,
        check_inventory_sha256="d" * 64,
        required_ci_run_ids=(1234,),
        required_codeql_run_ids=(5678,),
        created_at="2026-12-06T00:00:00Z",
        expires_at="2099-01-01T00:00:00Z",
        verified_at="2026-12-06T00:00:01Z",
    )


class FakeTokenBroker:
    def __init__(self, issued: GitHubAppInstallationToken | Exception):
        self.issued = issued
        self.calls = 0

    def issue(self):
        self.calls += 1
        if isinstance(self.issued, Exception):
            raise self.issued
        return self.issued


def _issued_token(**overrides) -> GitHubAppInstallationToken:
    values = {
        "access_token": TOKEN,
        "expires_at": NOW + timedelta(hours=1),
        "repository_full_name": REPOSITORY,
        "repository_id": REPOSITORY_ID,
        "installation_id": 111222333,
        "permissions": PERMISSIONS,
    }
    values.update(overrides)
    return GitHubAppInstallationToken(**values)


def _loader(broker):
    return GitHubCouncilReviewEvidenceLoader(
        repository_full_name=REPOSITORY,
        repository_id=REPOSITORY_ID,
        repository_node_id=REPOSITORY_NODE_ID,
        token_broker=broker,
    )


def test_loader_issues_one_repository_token_and_passes_it_to_each_read_verifier(monkeypatch):
    broker = FakeTokenBroker(_issued_token())
    observations = {}

    class FakeSourceVerifier:
        def __init__(self, **kwargs):
            observations["source_config"] = kwargs

        def verify(self, envelope, *, authorization_token):
            observations["source_token"] = authorization_token
            return "verified-source"

    class FakeCheckVerifier:
        def __init__(self, **kwargs):
            observations["checks_config"] = kwargs

        def verify(self, envelope, *, authorization_token):
            observations["checks_token"] = authorization_token
            return "verified-checks"

    class FakePolicyVerifier:
        def __init__(self, **kwargs):
            observations["policy_config"] = kwargs

        def verify(self, envelope):
            observations["policy_token"] = observations["policy_config"]["authorization_token"]
            return "verified-policy"

    sentinel = object()
    monkeypatch.setattr(loader_module, "GitHubReviewSourceVerifier", FakeSourceVerifier)
    monkeypatch.setattr(loader_module, "GitHubActionsCheckInventoryVerifier", FakeCheckVerifier)
    monkeypatch.setattr(loader_module, "GitHubRepositoryPolicyVerifier", FakePolicyVerifier)
    monkeypatch.setattr(
        loader_module,
        "combine_verified_council_evidence",
        lambda envelope, *, source, checks, policy: (
            observations.update(combined=(source, checks, policy)) or sentinel
        ),
    )

    result = _loader(broker)(_envelope())
    assert result is sentinel
    assert broker.calls == 1
    assert observations["source_token"] == TOKEN
    assert observations["checks_token"] == TOKEN
    assert observations["policy_token"] == TOKEN
    assert observations["checks_config"]["codeql_workflow_id"] == loader_module._STAGE98_CODEQL_WORKFLOW_ID
    assert observations["policy_config"]["authorization_token"] == TOKEN
    assert observations["combined"] == (
        "verified-source",
        "verified-checks",
        "verified-policy",
    )


@pytest.mark.parametrize(
    "overrides",
    [
        {"repository_full_name": "attacker/other-repo"},
        {"repository_id": REPOSITORY_ID + 1},
        {
            "permissions": (
                ("actions", "read"),
                ("checks", "read"),
                ("contents", "write"),
                ("deployments", "read"),
                ("metadata", "read"),
                ("pull_requests", "read"),
            )
        },
        {
            "permissions": (
                ("actions", "read"),
                ("checks", "read"),
                ("contents", "read"),
                ("deployments", "read"),
                ("pull_requests", "read"),
            )
        },
        {"expires_at": NOW - timedelta(seconds=10)},
    ],
)
def test_loader_rejects_wrong_repository_or_unsafe_token_capabilities(overrides):
    broker = FakeTokenBroker(_issued_token(**overrides))
    with pytest.raises((GitHubCouncilReviewEvidenceLoaderError, GitHubCouncilReviewEvidenceLoaderUnavailable)):
        _loader(broker)(_envelope())


def test_loader_sanitizes_broker_failure_without_leaking_exception_text():
    broker = FakeTokenBroker(RuntimeError("private key bytes and token material"))
    with pytest.raises(GitHubCouncilReviewEvidenceLoaderUnavailable) as error:
        _loader(broker)(_envelope())
    assert "private key bytes" not in str(error.value)
    assert broker.calls == 1


def test_fork_or_foreign_repository_envelopes_are_rejected_before_token_issue():
    broker = FakeTokenBroker(_issued_token())
    envelope = _envelope()
    with pytest.raises(GitHubCouncilReviewEvidenceLoaderError):
        _loader(broker)(replace(envelope, head_repository_full_name="attacker/other-repo"))
    with pytest.raises(GitHubCouncilReviewEvidenceLoaderError):
        _loader(broker)(replace(envelope, repository_full_name="attacker/other-repo"))
    assert broker.calls == 0


def test_loader_constructor_is_inert_and_token_is_redacted_from_broker_record():
    issued = _issued_token()
    broker = FakeTokenBroker(issued)
    loader = _loader(broker)
    assert broker.calls == 0
    assert TOKEN not in repr(issued)
    assert TOKEN not in repr(loader)


