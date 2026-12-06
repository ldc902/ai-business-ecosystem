from __future__ import annotations

import hashlib
import json
from copy import deepcopy

import httpx
import pytest

from ai_company.council_review_envelope import (
    CouncilReviewEnvelope,
    DiffFile,
    GitTreeObject,
    build_diff_manifest,
)
from ai_company.github_actions_review_policy import (
    GitHubPolicyEvidenceError,
    GitHubPolicyEvidenceUnavailable,
    GitHubRepositoryPolicyVerifier,
    EXPECTED_DEFAULT_BRANCH_RULESET_ID,
)

REPOSITORY = "ldc902/ai-business-ecosystem"
REPOSITORY_ID = 1474456259
REPOSITORY_NODE_ID = "R_kgDOV-Jqww"
RULESET_ID = EXPECTED_DEFAULT_BRANCH_RULESET_ID
PR_NUMBER = 208
BASE_SHA = "a" * 40
HEAD_SHA = "b" * 40
AUTHOR_NODE_ID = "U_kgDOEajECg"
BASE_REF = "main"
HEAD_REF = "feat/stage-98-council-bootstrap-2026-12-06"
CREATED = "2026-12-06T00:04:59.969+07:00"
UPDATED = "2026-12-06T00:21:04.331+07:00"
DEPLOYED_AT = "2026-12-06T00:30:00Z"

CONTEXTS = (
    "test (ubuntu-latest, 3.11)",
    "test (ubuntu-latest, 3.12)",
    "test (windows-latest, 3.11)",
    "test (windows-latest, 3.12)",
    "test (macos-latest, 3.11)",
    "test (macos-latest, 3.12)",
    "Analyze (python)",
    "Analyze (javascript-typescript)",
    "Analyze (actions)",
)


def make_envelope() -> CouncilReviewEnvelope:
    raw = b"candidate source\n"
    obj = GitTreeObject(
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
                path="src/candidate.py",
                change_type="added",
                base=None,
                head=obj,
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
        pull_request_author_login="ldc902",
        base_ref=BASE_REF,
        base_sha=BASE_SHA,
        head_ref=HEAD_REF,
        head_sha=HEAD_SHA,
        merge_base_sha=BASE_SHA,
        head_repository_node_id=REPOSITORY_NODE_ID,
        head_repository_full_name=REPOSITORY,
        head_repository_url=f"https://github.com/{REPOSITORY}",
        diff_manifest_sha256=manifest.sha256,
        diff_manifest_base_sha=BASE_SHA,
        diff_manifest_head_sha=HEAD_SHA,
        diff_manifest_schema_version=1,
        diff_file_count=manifest.file_count,
        diff_total_blob_bytes=manifest.total_blob_bytes,
        check_inventory_sha256="f" * 64,
        required_ci_run_ids=(101,),
        required_codeql_run_ids=(102,),
        created_at="2026-12-06T00:00:00Z",
        expires_at="2099-01-01T00:00:00Z",
        verified_at="2026-12-06T00:00:01Z",
    )


def ruleset_detail(**changes) -> dict:
    return {
        "id": RULESET_ID,
        "name": "main",
        "target": "branch",
        "source_type": "Repository",
        "source": REPOSITORY,
        "enforcement": "active",
        "conditions": {"ref_name": {"exclude": [], "include": ["~DEFAULT_BRANCH"]}},
        "rules": [
            {"type": "deletion"},
            {"type": "non_fast_forward"},
            {
                "type": "pull_request",
                "parameters": {
                    "required_approving_review_count": 1,
                    "dismiss_stale_reviews_on_push": True,
                    "require_last_push_approval": True,
                    "required_review_thread_resolution": True,
                    "required_reviewers": [],
                    "require_code_owner_review": False,
                    "require_extra_approval_for_unattributed_changes": False,
                    "allowed_merge_methods": ["merge", "squash", "rebase"],
                },
            },
            {
                "type": "required_status_checks",
                "parameters": {
                    "strict_required_status_checks_policy": True,
                    "do_not_enforce_on_create": False,
                    "required_status_checks": [
                        {"context": context, "integration_id": 15368}
                        for context in CONTEXTS
                    ],
                },
            },
        ],
        "bypass_actors": [],
        "current_user_can_bypass": "never",
        "created_at": CREATED,
        "updated_at": UPDATED,
    } | changes


def ruleset_listing(*, ruleset_id: int = RULESET_ID, name: str = "main", target: str = "branch", enforcement: str = "active") -> dict:
    # The list endpoint intentionally omits conditions; detail is a separate API response.
    return {
        "id": ruleset_id,
        "name": name,
        "target": target,
        "source_type": "Repository",
        "source": REPOSITORY,
        "enforcement": enforcement,
    }


def deployment(deployment_id: int, **changes) -> dict:
    return {
        "id": deployment_id,
        "sha": "c" * 40,
        "ref": "main",
        "environment": "production",
        "production_environment": True,
        "transient_environment": False,
        "created_at": DEPLOYED_AT,
    } | changes


def deployment_status(status_id: int, state: str = "success", **changes) -> dict:
    return {
        "id": status_id,
        "state": state,
        "created_at": "2026-12-06T00:31:00Z",
        "environment": "production",
    } | changes


def fixture_data() -> dict:
    return {
        "repository": {
            "id": REPOSITORY_ID,
            "node_id": REPOSITORY_NODE_ID,
            "full_name": REPOSITORY,
            "default_branch": "main",
        },
        "rulesets": [ruleset_listing()],
        "details": {RULESET_ID: ruleset_detail()},
        "deployments": [],
        "statuses": {},
    }


def make_verifier(
    data: dict,
    *,
    mutate=None,
    unavailable: dict[str, int] | None = None,
    token: str = "ghs_test_read_only_token",
):
    state = deepcopy(data)
    unavailable = unavailable or {}
    observed_authorizations: list[str | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        observed_authorizations.append(request.headers.get("Authorization"))
        if mutate is not None:
            mutate(request, state)
        path = request.url.path
        page = int(request.url.params.get("page", "1"))
        if path.endswith("/repos/" + REPOSITORY):
            status = unavailable.get("repository")
            return httpx.Response(status) if status else httpx.Response(200, json=state["repository"])
        if path.endswith("/rulesets"):
            status = unavailable.get("rulesets")
            if status:
                return httpx.Response(status)
            start = (page - 1) * 100
            return httpx.Response(200, json=state["rulesets"][start : start + 100])
        if "/rulesets/" in path:
            ruleset_id = int(path.rsplit("/", 1)[-1])
            status = unavailable.get("ruleset_detail")
            if status:
                return httpx.Response(status)
            result = state["details"].get(ruleset_id)
            return httpx.Response(200, json=result) if result else httpx.Response(404)
        if path.endswith("/deployments"):
            status = unavailable.get("deployments")
            if status:
                return httpx.Response(status)
            start = (page - 1) * 100
            return httpx.Response(200, json=state["deployments"][start : start + 100])
        if "/deployments/" in path and path.endswith("/statuses"):
            deployment_id = int(path.split("/")[-2])
            status = unavailable.get("deployment_statuses")
            if status:
                return httpx.Response(status)
            result = state["statuses"].get(deployment_id, [])
            start = (page - 1) * 100
            return httpx.Response(200, json=result[start : start + 100])
        return httpx.Response(404)

    verifier = GitHubRepositoryPolicyVerifier(
        repository_full_name=REPOSITORY,
        repository_id=REPOSITORY_ID,
        repository_node_id=REPOSITORY_NODE_ID,
        authorization_token=token,
        transport=httpx.MockTransport(handler),
    )
    return verifier, observed_authorizations


def test_verifies_current_default_branch_ruleset_and_complete_empty_deployment_inventory():
    verifier, _ = make_verifier(fixture_data())
    evidence = verifier.verify(make_envelope(), verified_at="2026-12-06T01:00:00Z")
    assert evidence.default_branch == "main"
    assert evidence.ruleset.ruleset_id == RULESET_ID
    assert evidence.ruleset.required_approving_review_count == 1
    assert evidence.ruleset.dismiss_stale_reviews_on_push is True
    assert evidence.ruleset.require_last_push_approval is True
    assert evidence.ruleset.required_review_thread_resolution is True
    assert evidence.ruleset.strict_required_status_checks_policy is True
    assert {item.context for item in evidence.ruleset.required_checks} == set(CONTEXTS)
    assert len(evidence.ruleset.required_checks) == 9
    assert evidence.ruleset.bypass_actor_count == 0
    assert evidence.ruleset.current_user_can_bypass == "never"
    assert evidence.deployments == ()
    assert evidence.deployment_inventory_complete is True
    assert len(evidence.sha256) == 64


def test_legacy_ruleset_identity_is_rejected_even_when_the_rule_shape_is_valid():
    data = fixture_data()
    legacy_id = 28823231
    current_detail = data["details"].pop(RULESET_ID)
    current_detail["id"] = legacy_id
    data["details"][legacy_id] = current_detail
    data["rulesets"][0]["id"] = legacy_id
    verifier, _ = make_verifier(data)
    with pytest.raises(GitHubPolicyEvidenceError):
        verifier.verify(make_envelope())


def test_list_endpoint_without_conditions_is_resolved_through_ruleset_detail():
    verifier, _ = make_verifier(fixture_data())
    result = verifier.verify(make_envelope())
    assert result.ruleset.name == "main"


@pytest.mark.parametrize(
    "mutation",
    [
        lambda d: d["repository"].update(default_branch="release"),
        lambda d: d["repository"].update(id=1),
        lambda d: d["repository"].update(node_id="R_attacker"),
        lambda d: d["details"][RULESET_ID].update(enforcement="disabled"),
        lambda d: d["details"][RULESET_ID].update(name="relaxed"),
        lambda d: d["details"][RULESET_ID]["conditions"]["ref_name"].update(include=["main"]),
        lambda d: d["details"][RULESET_ID]["conditions"]["ref_name"].update(exclude=["~DEFAULT_BRANCH"]),
        lambda d: d["details"][RULESET_ID]["rules"][2]["parameters"].update(required_approving_review_count=0),
        lambda d: d["details"][RULESET_ID]["rules"][2]["parameters"].update(dismiss_stale_reviews_on_push=False),
        lambda d: d["details"][RULESET_ID]["rules"][2]["parameters"].update(require_last_push_approval=False),
        lambda d: d["details"][RULESET_ID]["rules"][2]["parameters"].update(required_review_thread_resolution=False),
        lambda d: d["details"][RULESET_ID]["rules"][3]["parameters"].update(strict_required_status_checks_policy=False),
        lambda d: d["details"][RULESET_ID]["rules"][3]["parameters"]["required_status_checks"].pop(),
        lambda d: d["details"][RULESET_ID]["rules"][3]["parameters"]["required_status_checks"][0].update(integration_id=1),
        lambda d: d["details"][RULESET_ID].update(bypass_actors=[{"actor_id": 1, "actor_type": "Team"}]),
        lambda d: d["details"][RULESET_ID].update(current_user_can_bypass="always"),
        lambda d: d["details"][RULESET_ID]["rules"][2]["parameters"].update(require_code_owner_review=True),
        lambda d: d["details"][RULESET_ID]["rules"][2]["parameters"].update(require_extra_approval_for_unattributed_changes=True),
        lambda d: d["details"][RULESET_ID]["rules"][2]["parameters"].update(required_reviewers=[{"reviewer_id": 1}]),
        lambda d: d["details"][RULESET_ID]["rules"][2]["parameters"].update(allowed_merge_methods=["merge"]),
        lambda d: d["details"][RULESET_ID]["rules"][3]["parameters"].update(do_not_enforce_on_create=True),
        lambda d: d["details"][RULESET_ID]["conditions"].update(repository_name={"include": [REPOSITORY]}),
        lambda d: d["details"][RULESET_ID]["rules"].append({"type": "unknown_rule"}),
    ],
)
def test_relaxed_or_changed_ruleset_policy_fails_closed(mutation):
    data = fixture_data()
    mutation(data)
    verifier, _ = make_verifier(data)
    with pytest.raises(GitHubPolicyEvidenceError):
        verifier.verify(make_envelope())


def test_second_active_ruleset_matching_default_branch_blocks_policy_snapshot():
    data = fixture_data()
    extra_id = RULESET_ID + 1
    data["rulesets"].append(ruleset_listing(ruleset_id=extra_id, name="another"))
    data["details"][extra_id] = ruleset_detail(id=extra_id, name="another")
    verifier, _ = make_verifier(data)
    with pytest.raises(GitHubPolicyEvidenceError):
        verifier.verify(make_envelope())


def test_inactive_ruleset_does_not_override_active_default_branch_ruleset():
    data = fixture_data()
    data["rulesets"].append(
        ruleset_listing(ruleset_id=RULESET_ID + 1, name="inactive", enforcement="disabled")
    )
    verifier, _ = make_verifier(data)
    evidence = verifier.verify(make_envelope())
    assert evidence.ruleset.ruleset_id == RULESET_ID


@pytest.mark.parametrize("kind", ["repository", "rulesets", "ruleset_detail", "deployments", "deployment_statuses"])
@pytest.mark.parametrize("status", [401, 403, 404, 429, 500, 502, 503, 504])
def test_unavailable_policy_or_deployment_endpoint_fails_closed(kind, status):
    data = fixture_data()
    if kind == "deployment_statuses":
        data["deployments"] = [deployment(55)]
        data["statuses"][55] = [deployment_status(551)]
    verifier, _ = make_verifier(data, unavailable={kind: status})
    with pytest.raises(GitHubPolicyEvidenceUnavailable):
        verifier.verify(make_envelope())


def test_deployment_records_and_all_statuses_are_bound_to_snapshot():
    data = fixture_data()
    data["deployments"] = [
        deployment(
            55,
            sha=HEAD_SHA,
            ref=HEAD_REF,
            environment="preview",
            production_environment=False,
            transient_environment=True,
        )
    ]
    data["statuses"][55] = [deployment_status(551, "success", environment="preview")]
    verifier, _ = make_verifier(data)
    evidence = verifier.verify(make_envelope(), verified_at="2026-12-06T01:00:00Z")
    assert len(evidence.deployments) == 1
    assert evidence.deployments[0].deployment_id == 55
    assert evidence.deployments[0].latest_state == "success"
    assert evidence.candidate_head_deployments == (55,)
    assert evidence.in_progress_production_deployments == ()


def test_branch_name_match_without_exact_reviewed_sha_is_not_a_candidate_deployment():
    data = fixture_data()
    data["deployments"] = [
        deployment(
            58,
            sha="c" * 40,
            ref=HEAD_REF,
            environment="preview",
            production_environment=False,
            transient_environment=True,
        )
    ]
    data["statuses"][58] = [deployment_status(581, "success", environment="preview")]
    verifier, _ = make_verifier(data)
    evidence = verifier.verify(make_envelope())
    assert evidence.candidate_head_deployments == ()


def test_in_progress_production_deployment_is_explicitly_recorded():
    data = fixture_data()
    data["deployments"] = [deployment(56)]
    data["statuses"][56] = [deployment_status(561, "in_progress")]
    verifier, _ = make_verifier(data)
    evidence = verifier.verify(make_envelope())
    assert evidence.in_progress_production_deployments == (56,)


def test_deployment_without_status_history_is_unavailable():
    data = fixture_data()
    data["deployments"] = [deployment(57)]
    verifier, _ = make_verifier(data)
    with pytest.raises(GitHubPolicyEvidenceUnavailable):
        verifier.verify(make_envelope())


def test_deployment_pagination_is_exhausted_before_snapshot_is_accepted():
    data = fixture_data()
    data["deployments"] = [
        deployment(1000 + index, sha="c" * 40, ref="main")
        for index in range(100)
    ]
    for index in range(100):
        deployment_id = 1000 + index
        data["statuses"][deployment_id] = [
            deployment_status(2000 + index)
        ]
    verifier, _ = make_verifier(data)
    evidence = verifier.verify(make_envelope())
    assert len(evidence.deployments) == 100


def test_active_ruleset_list_pagination_is_exhausted():
    data = fixture_data()
    data["rulesets"] = [
        ruleset_listing(ruleset_id=4000 + index, name=f"inactive-{index}", enforcement="disabled")
        for index in range(99)
    ] + [ruleset_listing()]
    data["rulesets"].sort(key=lambda item: item["id"])
    verifier, _ = make_verifier(data)
    result = verifier.verify(make_envelope())
    assert result.ruleset.ruleset_id == RULESET_ID


def test_short_lived_authorization_header_is_not_persisted_or_returned():
    token = "ghs_ephemeral_read_only_token"
    verifier, observed = make_verifier(fixture_data(), token=token)
    evidence = verifier.verify(make_envelope())
    assert observed and all(value == f"Bearer {token}" for value in observed)
    assert verifier._authorization_token is None
    assert token not in evidence.canonical_bytes.decode("utf-8")
    assert token not in json.dumps(evidence.to_dict())
    assert token not in repr(evidence)


def test_policy_verifier_is_single_use_after_clearing_broker_token():
    verifier, _ = make_verifier(fixture_data())
    verifier.verify(make_envelope())
    with pytest.raises(GitHubPolicyEvidenceUnavailable):
        verifier.verify(make_envelope())


def test_invalid_timestamp_and_duplicate_rulesets_are_rejected():
    data = fixture_data()
    data["details"][RULESET_ID]["updated_at"] = "2026-12-05T00:00:00Z"
    verifier, _ = make_verifier(data)
    with pytest.raises(GitHubPolicyEvidenceError):
        verifier.verify(make_envelope())

    data = fixture_data()
    data["rulesets"].append(deepcopy(data["rulesets"][0]))
    verifier, _ = make_verifier(data)
    with pytest.raises(GitHubPolicyEvidenceError):
        verifier.verify(make_envelope())


def test_envelope_from_a_fork_is_rejected_before_policy_fetch():
    env = make_envelope()
    object.__setattr__(env, "head_repository_full_name", "attacker/fork")
    verifier, _ = make_verifier(fixture_data())
    with pytest.raises(GitHubPolicyEvidenceError):
        verifier.verify(env)


def test_missing_or_invalid_broker_token_is_rejected():
    with pytest.raises(ValueError):
        GitHubRepositoryPolicyVerifier(
            repository_full_name=REPOSITORY,
            repository_id=REPOSITORY_ID,
            repository_node_id=REPOSITORY_NODE_ID,
            authorization_token=None,
            transport=httpx.MockTransport(lambda _request: httpx.Response(404)),
        )


@pytest.mark.parametrize(
    "mutation",
    [
        lambda d: d["details"][RULESET_ID]["conditions"]["ref_name"].update(include=["~UNKNOWN_MACRO"]),
        lambda d: d["details"][RULESET_ID]["conditions"]["ref_name"].update(exclude=["~UNKNOWN_MACRO"]),
    ],
)
def test_unknown_ref_macro_is_unavailable_not_guessed(mutation):
    data = fixture_data()
    mutation(data)
    verifier, _ = make_verifier(data)
    with pytest.raises(GitHubPolicyEvidenceUnavailable):
        verifier.verify(make_envelope())
