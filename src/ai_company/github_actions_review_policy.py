from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from fnmatch import fnmatchcase
from typing import Any, Mapping
from urllib.parse import quote

import httpx

from .council_review_envelope import CouncilReviewEnvelope, canonical_json_bytes

_API_BASE = "https://api.github.com"
_API_VERSION = "2022-11-28"
_MAX_RESPONSE_BYTES = 2 * 1024 * 1024
_MAX_PAGES = 20
_PAGE_SIZE = 100
_MAX_DEPLOYMENTS = 500
_MAX_STATUSES_PER_DEPLOYMENT = 200
_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_REPOSITORY_RE = re.compile(r"^[A-Za-z0-9_.-]{1,39}/[A-Za-z0-9_.-]{1,100}$")
EXPECTED_DEFAULT_BRANCH_RULESET_ID = 28840062
_EXPECTED_RULESET_ID = EXPECTED_DEFAULT_BRANCH_RULESET_ID
_EXPECTED_RULESET_NAME = "main"
_EXPECTED_RULESET_REQUIRED_CONTEXTS = (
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
_EXPECTED_RULESET_RULE_TYPES = {
    "deletion",
    "non_fast_forward",
    "pull_request",
    "required_status_checks",
}
_EXPECTED_REQUIRED_CHECK_INTEGRATION = 15368


class GitHubPolicyEvidenceError(ValueError):
    """A repository policy or deployment record contradicts the expected policy."""


class GitHubPolicyEvidenceUnavailable(RuntimeError):
    """GitHub could not provide a complete ruleset/deployment evidence snapshot."""


def _fail(message: str) -> None:
    raise GitHubPolicyEvidenceError(message)


def _strict_json(raw: bytes, *, label: str) -> Any:
    if not isinstance(raw, bytes) or not raw or len(raw) > _MAX_RESPONSE_BYTES:
        raise GitHubPolicyEvidenceUnavailable(
            f"{label} is empty or exceeds its configured response limit."
        )

    def reject_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                _fail(f"{label} contains duplicate JSON keys.")
            result[key] = value
        return result

    try:
        return json.loads(
            raw.decode("utf-8", "strict"),
            object_pairs_hook=reject_duplicates,
            parse_constant=lambda _value: _fail(f"{label} contains a non-finite number."),
        )
    except GitHubPolicyEvidenceError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError, RecursionError):
        raise GitHubPolicyEvidenceUnavailable(f"{label} is malformed JSON.") from None


def _text(value: Any, field: str, *, maximum: int = 512) -> str:
    if (
        not isinstance(value, str)
        or not value
        or value != value.strip()
        or len(value) > maximum
        or any(ord(char) < 32 or ord(char) == 127 for char in value)
    ):
        _fail(f"{field} is malformed.")
    return value


def _positive_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        _fail(f"{field} must be a positive integer.")
    return value


def _bool(value: Any, field: str) -> bool:
    if not isinstance(value, bool):
        _fail(f"{field} must be an explicit boolean.")
    return value


def _sha(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _SHA_RE.fullmatch(value):
        _fail(f"{field} must be a full lowercase Git SHA-1 object ID.")
    return value


def _timestamp(value: Any, field: str) -> str:
    raw = _text(value, field, maximum=64)
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        _fail(f"{field} must be an RFC 3339 timestamp.")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        _fail(f"{field} must include a timezone offset.")
    return parsed.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _repo_matches(value: Any, *, repository: str, repository_id: str, node_id: str) -> None:
    if not isinstance(value, Mapping):
        _fail("GitHub repository identity is missing from the policy response.")
    if _text(value.get("full_name"), "repository full_name", maximum=140).casefold() != repository.casefold():
        _fail("GitHub returned a different repository full name.")
    if isinstance(value.get("id"), bool) or str(value.get("id")) != repository_id:
        _fail("GitHub returned a different numeric repository ID.")
    if value.get("node_id") != node_id:
        _fail("GitHub returned a different repository node ID.")


def _ref_pattern_applies(patterns: Any, branch: str, *, field: str) -> bool:
    if not isinstance(patterns, list) or not patterns:
        _fail(f"{field} must be a non-empty list.")
    matched = False
    for pattern in patterns:
        item = _text(pattern, field, maximum=255)
        if item == "~DEFAULT_BRANCH":
            matched = True
        elif item.startswith("~"):
            raise GitHubPolicyEvidenceUnavailable(
                "The ruleset uses an unsupported GitHub ref macro; applicability is ambiguous."
            )
        elif fnmatchcase(branch, item):
            matched = True
    return matched


@dataclass(frozen=True, slots=True)
class VerifiedRequiredCheck:
    context: str
    integration_id: int

    def to_dict(self) -> dict[str, Any]:
        return {"context": self.context, "integration_id": self.integration_id}


@dataclass(frozen=True, slots=True)
class VerifiedRepositoryRuleset:
    ruleset_id: int
    name: str
    target: str
    enforcement: str
    default_branch: str
    required_approving_review_count: int
    dismiss_stale_reviews_on_push: bool
    require_last_push_approval: bool
    required_review_thread_resolution: bool
    strict_required_status_checks_policy: bool
    required_checks: tuple[VerifiedRequiredCheck, ...]
    deletion_blocked: bool
    non_fast_forward_blocked: bool
    bypass_actor_count: int
    current_user_can_bypass: str
    created_at: str
    updated_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "ruleset_id": self.ruleset_id,
            "name": self.name,
            "target": self.target,
            "enforcement": self.enforcement,
            "default_branch": self.default_branch,
            "required_approving_review_count": self.required_approving_review_count,
            "dismiss_stale_reviews_on_push": self.dismiss_stale_reviews_on_push,
            "require_last_push_approval": self.require_last_push_approval,
            "required_review_thread_resolution": self.required_review_thread_resolution,
            "strict_required_status_checks_policy": self.strict_required_status_checks_policy,
            "required_checks": [item.to_dict() for item in self.required_checks],
            "deletion_blocked": self.deletion_blocked,
            "non_fast_forward_blocked": self.non_fast_forward_blocked,
            "bypass_actor_count": self.bypass_actor_count,
            "current_user_can_bypass": self.current_user_can_bypass,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass(frozen=True, slots=True)
class VerifiedDeploymentStatus:
    status_id: int
    state: str
    created_at: str
    environment: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "status_id": self.status_id,
            "state": self.state,
            "created_at": self.created_at,
            "environment": self.environment,
        }


@dataclass(frozen=True, slots=True)
class VerifiedDeployment:
    deployment_id: int
    sha: str
    ref: str
    environment: str
    production_environment: bool
    transient_environment: bool
    created_at: str
    statuses: tuple[VerifiedDeploymentStatus, ...]

    @property
    def latest_state(self) -> str:
        return self.statuses[-1].state if self.statuses else "unknown"

    def to_dict(self) -> dict[str, Any]:
        return {
            "deployment_id": self.deployment_id,
            "sha": self.sha,
            "ref": self.ref,
            "environment": self.environment,
            "production_environment": self.production_environment,
            "transient_environment": self.transient_environment,
            "created_at": self.created_at,
            "statuses": [item.to_dict() for item in self.statuses],
            "latest_state": self.latest_state,
        }


@dataclass(frozen=True, slots=True)
class VerifiedGitHubRepositoryPolicy:
    repository_full_name: str
    repository_id: str
    default_branch: str
    pull_request_number: int
    candidate_head_sha: str
    ruleset: VerifiedRepositoryRuleset
    deployments: tuple[VerifiedDeployment, ...]
    candidate_head_deployments: tuple[int, ...]
    in_progress_production_deployments: tuple[int, ...]
    deployment_inventory_complete: bool
    canonical_bytes: bytes
    sha256: str
    verified_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "repository_full_name": self.repository_full_name,
            "repository_id": self.repository_id,
            "default_branch": self.default_branch,
            "pull_request_number": self.pull_request_number,
            "candidate_head_sha": self.candidate_head_sha,
            "ruleset": self.ruleset.to_dict(),
            "deployments": [item.to_dict() for item in self.deployments],
            "candidate_head_deployments": list(self.candidate_head_deployments),
            "in_progress_production_deployments": list(self.in_progress_production_deployments),
            "deployment_inventory_complete": self.deployment_inventory_complete,
            "verified_at": self.verified_at,
            "sha256": self.sha256,
        }


class GitHubRepositoryPolicyVerifier:
    """Read-only verifier for the active default-branch ruleset and deployment ledger.

    The ruleset must match the project's currently approved nine required contexts,
    review settings and no-bypass policy. Deployment records and all their statuses
    must be exhaustively paginated. Permission errors, rate limits, unknown rules,
    unknown active rulesets, incomplete pages or deployments with no status are
    unavailable/blocked, never evidence of an empty deployment history.

    A short-lived GitHub read token from the trusted credential broker is mandatory.
    It is held only until this verifier finishes its single verification attempt; the
    HTTP client is closed and the in-memory token reference is cleared in all outcomes.
    The token is never returned, hashed, persisted or included in error messages.
    """

    def __init__(
        self,
        *,
        repository_full_name: str,
        repository_id: str | int,
        repository_node_id: str,
        expected_ruleset_id: int = _EXPECTED_RULESET_ID,
        expected_ruleset_name: str = _EXPECTED_RULESET_NAME,
        expected_required_contexts: tuple[str, ...] = _EXPECTED_RULESET_REQUIRED_CONTEXTS,
        expected_integration_id: int = _EXPECTED_REQUIRED_CHECK_INTEGRATION,
        timeout_seconds: float = 8.0,
        authorization_token: str,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not isinstance(repository_full_name, str) or not _REPOSITORY_RE.fullmatch(repository_full_name):
            raise ValueError("repository_full_name must be a GitHub owner/repository slug.")
        if isinstance(repository_id, bool) or not str(repository_id).isdigit() or int(repository_id) < 1:
            raise ValueError("repository_id must be a positive GitHub repository ID.")
        if not isinstance(repository_node_id, str) or not repository_node_id.strip():
            raise ValueError("repository_node_id must be non-empty.")
        if isinstance(expected_ruleset_id, bool) or not isinstance(expected_ruleset_id, int) or expected_ruleset_id < 1:
            raise ValueError("expected_ruleset_id must be a positive integer.")
        if not isinstance(expected_ruleset_name, str) or not expected_ruleset_name.strip():
            raise ValueError("expected_ruleset_name must be non-empty.")
        if not isinstance(expected_required_contexts, tuple) or not expected_required_contexts:
            raise ValueError("expected_required_contexts must be a non-empty tuple.")
        if len(set(expected_required_contexts)) != len(expected_required_contexts) or any(
            not isinstance(item, str) or not item or item != item.strip()
            for item in expected_required_contexts
        ):
            raise ValueError("expected_required_contexts must contain unique non-empty strings.")
        if isinstance(expected_integration_id, bool) or not isinstance(expected_integration_id, int) or expected_integration_id < 1:
            raise ValueError("expected_integration_id must be a positive integer.")
        if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, (int, float)) or not 1 <= float(timeout_seconds) <= 30:
            raise ValueError("timeout_seconds must be between 1 and 30 seconds.")
        if (
            not isinstance(authorization_token, str)
            or not authorization_token
            or len(authorization_token) > 4096
            or any(char.isspace() for char in authorization_token)
        ):
            raise ValueError("authorization_token from the trusted credential broker is required and must be a non-empty opaque token.")
        self.repository_full_name = repository_full_name
        self.repository_id = str(repository_id)
        self.repository_node_id = repository_node_id
        self.expected_ruleset_id = expected_ruleset_id
        self.expected_ruleset_name = expected_ruleset_name
        self.expected_required_contexts = tuple(expected_required_contexts)
        self.expected_integration_id = expected_integration_id
        self.timeout_seconds = float(timeout_seconds)
        self._authorization_token: str | None = authorization_token
        self._transport = transport

    def _client(self) -> httpx.Client:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": _API_VERSION,
            "User-Agent": "ai-business-ecosystem-repository-policy-verifier",
        }
        if self._authorization_token is None:
            raise GitHubPolicyEvidenceUnavailable("This policy verifier has already consumed its read token.")
        headers["Authorization"] = f"Bearer {self._authorization_token}"
        return httpx.Client(
            timeout=self.timeout_seconds,
            follow_redirects=False,
            trust_env=False,
            transport=self._transport,
            headers=headers,
        )

    def _get_json(self, client: httpx.Client, endpoint: str, *, label: str) -> Any:
        try:
            response = client.get(f"{_API_BASE}{endpoint}")
        except (httpx.HTTPError, OSError, ValueError):
            raise GitHubPolicyEvidenceUnavailable(f"{label} could not be retrieved from GitHub.") from None
        if response.status_code in {401, 403, 404, 409, 422, 429, 500, 502, 503, 504}:
            raise GitHubPolicyEvidenceUnavailable(f"{label} is unavailable, inaccessible or rate-limited.")
        if response.status_code != 200:
            raise GitHubPolicyEvidenceUnavailable(f"{label} returned an unexpected HTTP status.")
        return _strict_json(response.content, label=label)

    def _get_paginated_array(
        self,
        client: httpx.Client,
        endpoint: str,
        *,
        label: str,
        maximum_items: int,
    ) -> list[Any]:
        results: list[Any] = []
        for page in range(1, _MAX_PAGES + 1):
            value = self._get_json(
                client,
                f"{endpoint}?per_page={_PAGE_SIZE}&page={page}",
                label=f"{label} page {page}",
            )
            if not isinstance(value, list) or len(value) > _PAGE_SIZE:
                _fail(f"{label} page {page} is not a bounded JSON array.")
            results.extend(value)
            if len(results) > maximum_items:
                raise GitHubPolicyEvidenceUnavailable(f"{label} exceeds the configured item limit.")
            if len(value) < _PAGE_SIZE:
                return results
        raise GitHubPolicyEvidenceUnavailable(f"{label} pagination exceeded the configured page limit.")

    def _repository_default_branch(self, client: httpx.Client, envelope: CouncilReviewEnvelope) -> str:
        value = self._get_json(
            client,
            f"/repos/{self.repository_full_name}",
            label="repository identity",
        )
        if not isinstance(value, Mapping):
            _fail("Repository response must be an object.")
        _repo_matches(
            value,
            repository=self.repository_full_name,
            repository_id=self.repository_id,
            node_id=self.repository_node_id,
        )
        branch = _text(value.get("default_branch"), "repository default branch", maximum=255)
        if branch != envelope.base_ref:
            _fail("The pull request base ref is not the current repository default branch.")
        return branch

    def _ruleset_applies_to_default_branch(
        self, item: Mapping[str, Any], *, default_branch: str
    ) -> bool:
        if item.get("target") != "branch" or item.get("enforcement") != "active":
            return False
        conditions = item.get("conditions")
        if not isinstance(conditions, Mapping):
            # A branch ruleset without readable conditions is conservatively applicable.
            raise GitHubPolicyEvidenceUnavailable("An active branch ruleset has unreadable conditions.")
        ref_name = conditions.get("ref_name")
        if not isinstance(ref_name, Mapping):
            raise GitHubPolicyEvidenceUnavailable("An active branch ruleset has incomplete ref_name conditions.")
        includes = ref_name.get("include")
        excludes = ref_name.get("exclude")
        if not isinstance(includes, list) or not isinstance(excludes, list):
            raise GitHubPolicyEvidenceUnavailable("An active branch ruleset has malformed include/exclude patterns.")
        if not includes:
            return True
        included = _ref_pattern_applies(includes, default_branch, field="ruleset include pattern")
        excluded = False
        if excludes:
            excluded = _ref_pattern_applies(excludes, default_branch, field="ruleset exclude pattern")
        return included and not excluded

    def _verify_ruleset(
        self,
        client: httpx.Client,
        *,
        default_branch: str,
    ) -> VerifiedRepositoryRuleset:
        raw_rulesets = self._get_paginated_array(
            client,
            f"/repos/{self.repository_full_name}/rulesets",
            label="repository rulesets",
            maximum_items=500,
        )
        seen_ids: set[int] = set()
        applicable: list[Mapping[str, Any]] = []
        details_by_id: dict[int, Mapping[str, Any]] = {}
        for item in raw_rulesets:
            if not isinstance(item, Mapping):
                _fail("Repository ruleset listing contains a malformed item.")
            ruleset_id = _positive_int(item.get("id"), "ruleset ID")
            if ruleset_id in seen_ids:
                _fail("Repository ruleset listing contains duplicate IDs.")
            seen_ids.add(ruleset_id)
            if item.get("target") != "branch" or item.get("enforcement") != "active":
                continue
            # The list endpoint omits full conditions. Resolve the detail for every
            # active branch ruleset before determining whether it applies to main.
            detail = self._get_json(
                client,
                f"/repos/{self.repository_full_name}/rulesets/{ruleset_id}",
                label=f"active branch ruleset {ruleset_id} detail",
            )
            if not isinstance(detail, Mapping) or _positive_int(detail.get("id"), "ruleset detail ID") != ruleset_id:
                _fail("Active branch ruleset detail does not match its list identity.")
            details_by_id[ruleset_id] = detail
            if self._ruleset_applies_to_default_branch(detail, default_branch=default_branch):
                applicable.append(detail)
        if len(applicable) != 1:
            _fail("The default branch must have exactly one active applicable repository ruleset.")
        if _positive_int(applicable[0].get("id"), "applicable ruleset ID") != self.expected_ruleset_id:
            _fail("The active default-branch ruleset ID is not the configured approved ruleset.")
        ruleset = details_by_id.get(self.expected_ruleset_id)
        if ruleset is None:
            _fail("The configured active default-branch ruleset detail was not retrieved.")
        if _positive_int(ruleset.get("id"), "ruleset detail ID") != self.expected_ruleset_id:
            _fail("Ruleset detail returned a different ID.")
        if ruleset.get("name") != self.expected_ruleset_name:
            _fail("The active default-branch ruleset name changed.")
        if ruleset.get("target") != "branch" or ruleset.get("enforcement") != "active":
            _fail("The approved default-branch ruleset is no longer active on branches.")
        if ruleset.get("source_type") != "Repository" or ruleset.get("source") != self.repository_full_name:
            _fail("The default-branch ruleset source identity changed.")
        conditions = ruleset.get("conditions")
        if not isinstance(conditions, Mapping) or set(conditions) != {"ref_name"}:
            _fail("Ruleset contains missing or unsupported applicability conditions.")
        ref_name = conditions.get("ref_name")
        if not isinstance(ref_name, Mapping) or set(ref_name) != {"include", "exclude"}:
            _fail("Ruleset ref_name conditions are missing or contain unsupported fields.")
        include = ref_name.get("include")
        exclude = ref_name.get("exclude")
        if include != ["~DEFAULT_BRANCH"] or exclude != []:
            _fail("The ruleset no longer targets only the default branch using the approved pattern.")

        raw_rules = ruleset.get("rules")
        if not isinstance(raw_rules, list):
            _fail("Ruleset rules must be an explicit list.")
        rule_map: dict[str, Mapping[str, Any]] = {}
        for raw_rule in raw_rules:
            if not isinstance(raw_rule, Mapping):
                _fail("Ruleset contains a malformed rule.")
            rule_type = _text(raw_rule.get("type"), "ruleset rule type", maximum=100)
            if rule_type in rule_map:
                _fail("Ruleset contains duplicate rule types.")
            rule_map[rule_type] = raw_rule
        if set(rule_map) != _EXPECTED_RULESET_RULE_TYPES:
            _fail("The active ruleset has missing or unexpected rule types.")
        if "deletion" not in rule_map or "non_fast_forward" not in rule_map:
            _fail("Default-branch deletion and non-fast-forward rules must remain enabled.")

        pr_parameters = rule_map["pull_request"].get("parameters")
        if not isinstance(pr_parameters, Mapping):
            _fail("Pull-request review parameters are missing.")
        approvals = _positive_int(
            pr_parameters.get("required_approving_review_count"),
            "required approving review count",
        )
        if approvals != 1:
            _fail("The approved ruleset must require exactly one approving review.")
        stale = _bool(
            pr_parameters.get("dismiss_stale_reviews_on_push"),
            "dismiss stale reviews on push",
        )
        last_push = _bool(
            pr_parameters.get("require_last_push_approval"),
            "require latest-push approval",
        )
        thread_resolution = _bool(
            pr_parameters.get("required_review_thread_resolution"),
            "required review-thread resolution",
        )
        if not stale or not last_push or not thread_resolution:
            _fail("Required review freshness/latest-push/thread-resolution protections changed.")
        required_reviewers = pr_parameters.get("required_reviewers")
        if required_reviewers != []:
            _fail("The approved policy requires no additional fixed reviewer roster.")
        if _bool(pr_parameters.get("require_code_owner_review"), "require code-owner review"):
            _fail("The approved ruleset's code-owner-review setting changed.")
        if _bool(
            pr_parameters.get("require_extra_approval_for_unattributed_changes"),
            "require extra approval for unattributed changes",
        ):
            _fail("The approved ruleset's unattributed-change approval setting changed.")
        merge_methods = pr_parameters.get("allowed_merge_methods")
        if merge_methods != ["merge", "squash", "rebase"]:
            _fail("The allowed pull-request merge methods changed.")

        checks_parameters = rule_map["required_status_checks"].get("parameters")
        if not isinstance(checks_parameters, Mapping):
            _fail("Required status-check parameters are missing.")
        strict = _bool(
            checks_parameters.get("strict_required_status_checks_policy"),
            "strict required status-check policy",
        )
        if not strict:
            _fail("The required status-check policy must remain strict.")
        if _bool(
            checks_parameters.get("do_not_enforce_on_create"),
            "do not enforce required checks on creation",
        ):
            _fail("Required status checks must be enforced when the branch is created.")
        raw_checks = checks_parameters.get("required_status_checks")
        if not isinstance(raw_checks, list):
            _fail("Required status-check contexts must be an explicit list.")
        check_map: dict[str, int] = {}
        for raw_check in raw_checks:
            if not isinstance(raw_check, Mapping):
                _fail("Ruleset contains a malformed required status-check context.")
            context = _text(raw_check.get("context"), "required status-check context", maximum=255)
            integration_id = _positive_int(raw_check.get("integration_id"), "required status-check integration ID")
            if context in check_map:
                _fail("Ruleset contains duplicate required status-check contexts.")
            check_map[context] = integration_id
        if set(check_map) != set(self.expected_required_contexts):
            _fail("The required status-check contexts differ from the approved nine-context policy.")
        if any(value != self.expected_integration_id for value in check_map.values()):
            _fail("A required status context is no longer bound to the approved GitHub Actions integration.")

        bypass = ruleset.get("bypass_actors")
        if not isinstance(bypass, list):
            _fail("Ruleset bypass actors must be an explicit list.")
        if bypass:
            _fail("Any ruleset bypass actor blocks the review policy.")
        current_bypass = _text(
            ruleset.get("current_user_can_bypass"),
            "current user bypass capability",
            maximum=32,
        )
        if current_bypass != "never":
            _fail("The current identity has a ruleset bypass capability.")

        created_at = _timestamp(ruleset.get("created_at"), "ruleset created_at")
        updated_at = _timestamp(ruleset.get("updated_at"), "ruleset updated_at")
        if datetime.fromisoformat(updated_at.replace("Z", "+00:00")) < datetime.fromisoformat(
            created_at.replace("Z", "+00:00")
        ):
            _fail("Ruleset updated_at precedes created_at.")
        return VerifiedRepositoryRuleset(
            ruleset_id=self.expected_ruleset_id,
            name=self.expected_ruleset_name,
            target="branch",
            enforcement="active",
            default_branch=default_branch,
            required_approving_review_count=approvals,
            dismiss_stale_reviews_on_push=stale,
            require_last_push_approval=last_push,
            required_review_thread_resolution=thread_resolution,
            strict_required_status_checks_policy=strict,
            required_checks=tuple(
                VerifiedRequiredCheck(context, check_map[context])
                for context in self.expected_required_contexts
            ),
            deletion_blocked=True,
            non_fast_forward_blocked=True,
            bypass_actor_count=0,
            current_user_can_bypass=current_bypass,
            created_at=created_at,
            updated_at=updated_at,
        )

    def _deployment_statuses(
        self,
        client: httpx.Client,
        deployment_id: int,
    ) -> tuple[VerifiedDeploymentStatus, ...]:
        raw_statuses = self._get_paginated_array(
            client,
            f"/repos/{self.repository_full_name}/deployments/{deployment_id}/statuses",
            label=f"deployment {deployment_id} statuses",
            maximum_items=_MAX_STATUSES_PER_DEPLOYMENT,
        )
        if not raw_statuses:
            raise GitHubPolicyEvidenceUnavailable(
                f"Deployment {deployment_id} has no readable status history."
            )
        statuses: list[VerifiedDeploymentStatus] = []
        seen_ids: set[int] = set()
        for raw in raw_statuses:
            if not isinstance(raw, Mapping):
                _fail(f"Deployment {deployment_id} contains a malformed status.")
            status_id = _positive_int(raw.get("id"), "deployment status ID")
            if status_id in seen_ids:
                _fail(f"Deployment {deployment_id} contains duplicate status IDs.")
            seen_ids.add(status_id)
            state = _text(raw.get("state"), "deployment status state", maximum=32)
            if state not in {"error", "failure", "inactive", "in_progress", "queued", "pending", "success"}:
                _fail(f"Deployment {deployment_id} has an unknown status state.")
            created_at = _timestamp(raw.get("created_at"), "deployment status created_at")
            environment = raw.get("environment")
            if environment is not None:
                environment = _text(environment, "deployment status environment", maximum=128)
            statuses.append(
                VerifiedDeploymentStatus(
                    status_id=status_id,
                    state=state,
                    created_at=created_at,
                    environment=environment,
                )
            )
        statuses.sort(key=lambda item: (item.created_at, item.status_id))
        return tuple(statuses)

    def _deployments(
        self,
        client: httpx.Client,
        *,
        envelope: CouncilReviewEnvelope,
    ) -> tuple[VerifiedDeployment, ...]:
        raw_deployments = self._get_paginated_array(
            client,
            f"/repos/{self.repository_full_name}/deployments",
            label="repository deployment inventory",
            maximum_items=_MAX_DEPLOYMENTS,
        )
        deployments: list[VerifiedDeployment] = []
        seen_ids: set[int] = set()
        for raw in raw_deployments:
            if not isinstance(raw, Mapping):
                _fail("Repository deployment inventory contains a malformed deployment.")
            deployment_id = _positive_int(raw.get("id"), "deployment ID")
            if deployment_id in seen_ids:
                _fail("Repository deployment inventory contains duplicate deployment IDs.")
            seen_ids.add(deployment_id)
            sha = _sha(raw.get("sha"), "deployment source SHA")
            ref = _text(raw.get("ref"), "deployment source ref", maximum=255)
            environment = _text(raw.get("environment"), "deployment environment", maximum=128)
            production = _bool(raw.get("production_environment"), "deployment production_environment")
            transient = _bool(raw.get("transient_environment"), "deployment transient_environment")
            created_at = _timestamp(raw.get("created_at"), "deployment created_at")
            statuses = self._deployment_statuses(client, deployment_id)
            if datetime.fromisoformat(statuses[0].created_at.replace("Z", "+00:00")) < datetime.fromisoformat(
                created_at.replace("Z", "+00:00")
            ):
                _fail(f"Deployment {deployment_id} has a status earlier than its creation time.")
            deployments.append(
                VerifiedDeployment(
                    deployment_id=deployment_id,
                    sha=sha,
                    ref=ref,
                    environment=environment,
                    production_environment=production,
                    transient_environment=transient,
                    created_at=created_at,
                    statuses=statuses,
                )
            )
        deployments.sort(key=lambda item: (item.created_at, item.deployment_id))
        return tuple(deployments)

    def verify(
        self,
        envelope: CouncilReviewEnvelope,
        *,
        verified_at: str | None = None,
    ) -> VerifiedGitHubRepositoryPolicy:
        if not isinstance(envelope, CouncilReviewEnvelope):
            raise TypeError("envelope must be a validated CouncilReviewEnvelope.")
        if (
            envelope.repository_full_name.casefold() != self.repository_full_name.casefold()
            or envelope.repository_node_id != self.repository_node_id
        ):
            _fail("Review envelope repository identity does not match this policy verifier.")
        if envelope.head_repository_full_name.casefold() != self.repository_full_name.casefold():
            _fail("Fork-originated pull requests cannot be used for policy evidence.")
        if self._authorization_token is None:
            raise GitHubPolicyEvidenceUnavailable("This policy verifier has already consumed its read token.")
        try:
            with self._client() as client:
                default_branch = self._repository_default_branch(client, envelope)
                ruleset = self._verify_ruleset(client, default_branch=default_branch)
                deployments = self._deployments(client, envelope=envelope)
        except GitHubPolicyEvidenceError:
            raise
        except GitHubPolicyEvidenceUnavailable:
            raise
        except (KeyError, TypeError, ValueError, OverflowError, RecursionError):
            raise GitHubPolicyEvidenceError(
                "Repository policy or deployment evidence was malformed or internally inconsistent."
            ) from None
        finally:
            # The verifier is deliberately single-use: discard the broker token
            # after a success or failure rather than retaining it on a long-lived object.
            self._authorization_token = None

        candidate = tuple(
            item.deployment_id
            for item in deployments
            if item.sha == envelope.head_sha
        )
        in_progress_production = tuple(
            item.deployment_id
            for item in deployments
            if item.production_environment and item.latest_state in {"queued", "pending", "in_progress"}
        )
        timestamp = verified_at or datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")
        try:
            parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        except (TypeError, ValueError):
            _fail("verified_at must be an RFC 3339 timestamp.")
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            _fail("verified_at must include a timezone offset.")
        normalized = parsed.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")

        document = {
            "schema_version": 1,
            "repository_full_name": self.repository_full_name,
            "repository_id": self.repository_id,
            "repository_node_id": self.repository_node_id,
            "default_branch": default_branch,
            "pull_request_number": envelope.pull_request_number,
            "base_ref": envelope.base_ref,
            "base_sha": envelope.base_sha,
            "head_ref": envelope.head_ref,
            "head_sha": envelope.head_sha,
            "source_manifest_sha256": envelope.diff_manifest_sha256,
            "ruleset": ruleset.to_dict(),
            "deployments": [item.to_dict() for item in deployments],
            "candidate_head_deployments": list(candidate),
            "in_progress_production_deployments": list(in_progress_production),
            "deployment_inventory_complete": True,
            "verified_at": normalized,
        }
        canonical = canonical_json_bytes(document)
        return VerifiedGitHubRepositoryPolicy(
            repository_full_name=self.repository_full_name,
            repository_id=self.repository_id,
            default_branch=default_branch,
            pull_request_number=envelope.pull_request_number,
            candidate_head_sha=envelope.head_sha,
            ruleset=ruleset,
            deployments=deployments,
            candidate_head_deployments=candidate,
            in_progress_production_deployments=in_progress_production,
            deployment_inventory_complete=True,
            canonical_bytes=canonical,
            sha256=hashlib.sha256(canonical).hexdigest(),
            verified_at=normalized,
        )
