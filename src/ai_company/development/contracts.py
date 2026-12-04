from __future__ import annotations

from dataclasses import dataclass
import re
import unicodedata
from typing import Literal


AgentRole = Literal["architect", "implementer", "test_engineer", "reviewer"]
_TASK_ID = re.compile(r"^[a-z][a-z0-9_-]{1,63}$")
_SHA256 = re.compile(r"^[a-f0-9]{64}$")
_RESERVED_SEGMENTS = {
    ".git", ".github", ".venv", "venv", "node_modules",
    ".ssh", ".aws", ".azure", ".kube", ".gnupg",
    ".agent-artifacts", ".agent-validation", ".cache", ".pytest_cache",
    ".mypy_cache", ".ruff_cache", "__pycache__",
    "secrets", "credentials",
}
_FORBIDDEN_EXACT = {
    ".env", ".env.local", ".env.production",
    "id_rsa", "id_ed25519", "id_ecdsa", "id_dsa",
    "authorized_keys", "known_hosts", "credentials.json",
    "service-account.json", "service_account.json", "secrets.json", "secrets.yaml", "secrets.yml",
    "credentials.yaml", "credentials.yml", "token.json", "token.yaml", "token.yml",
}
_FORBIDDEN_SUFFIXES = (
    ".pem", ".key", ".p12", ".pfx", ".db", ".sqlite", ".sqlite3",
    ".sqlite-wal", ".sqlite-shm", ".wal", ".shm", "-wal", "-shm", "-journal", ".bak", ".log",
)
_FORBIDDEN_PROJECT_CONFIG = {
    ".gitignore", ".dockerignore", ".gitattributes", ".gitmodules", ".gitconfig",
    ".pre-commit-config.yaml", "pyproject.toml", "setup.py", "setup.cfg", "tox.ini", "justfile",
    "poetry.lock", "uv.lock", "pipfile", "pipfile.lock", "package.json",
    "package-lock.json", "pnpm-lock.yaml", "yarn.lock", "dockerfile", "makefile",
    "docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml",
}
_CONTROL_PLANE_FILES = {
    "src/ai_company/api.py",
    "src/ai_company/agents.py",
    "src/ai_company/approvals.py",
    "src/ai_company/autonomy.py",
    "src/ai_company/claim_ledger.py",
    "src/ai_company/claim_review.py",
    "src/ai_company/council_queue.py",
    "src/ai_company/database.py",
    "src/ai_company/database_backup.py",
    "src/ai_company/evidence_context.py",
    "src/ai_company/config.py",
    "src/ai_company/governance.py",
    "src/ai_company/privacy.py",
    "src/ai_company/providers.py",
    "src/ai_company/research_report.py",
    "src/ai_company/scheduler.py",
    "src/ai_company/source_evidence.py",
    "src/ai_company/storage.py",
    "src/ai_company/structured_outputs.py",
    "src/ai_company/work_queue.py",
    "src/ai_company/worker.py",
    "src/ai_company/worker_service.py",
}
_CONTROL_PLANE_FILES.update({
    "src/ai_company/agent_artifact_verifier.py",
    "src/ai_company/agent_artifact_writer.py",
    "src/ai_company/agent_credentials.py",
    "src/ai_company/agent_message_ledger.py",
    "src/ai_company/agent_registry.py",
    "src/ai_company/agent_review_client.py",
    "src/ai_company/agent_review_worker.py",
    "src/ai_company/agent_run_ledger.py",
    "src/ai_company/agent_run_worker.py",
    "src/ai_company/agent_runtime.py",
    "src/ai_company/agent_runtime_client.py",
    "src/ai_company/agent_runtime_worker.py",
    "src/ai_company/bounded_git.py",
    "src/ai_company/owner_adjudication.py",
    "src/ai_company/owner_completion.py",
    "src/ai_company/portfolio_registry.py",
    "src/ai_company/semantic_acceptance_assessor.py",
    "src/ai_company/validation_evidence.py",
    "src/ai_company/validation_evidence_verifier.py",
    "src/ai_company/workspace_reader.py",
    "agents.md",
    "continue_here.md",
    "docs/project_charter.md",
    "docs/project_state.md",
    "docs/continuity_protocol.md",
    "docs/owner_directives_index_2026-12-03.md",
    "docs/deployment_directive_user_verbatim_2026-12-02.md",
})
_PROTECTED_PREFIXES = (
    "src/ai_company/llm/",
    "src/ai_company/development/",
)
_PROTECTED_TEST_PREFIXES = (
    "tests/test_development_",
    "tests/test_provider_",
)
_PROTECTED_TEST_FILES = {
    "tests/test_api_security.py",
    "tests/test_approvals.py",
    "tests/test_autonomy.py",
    "tests/test_claim_ledger.py",
    "tests/test_claim_review.py",
    "tests/test_claim_review_api.py",
    "tests/test_config_security.py",
    "tests/test_council_queue.py",
    "tests/test_council_queue_api.py",
    "tests/test_database.py",
    "tests/test_database_backup.py",
    "tests/test_evidence_context.py",
    "tests/test_governance.py",
    "tests/test_live_mode_readiness.py",
    "tests/test_live_mode_startup.py",
    "tests/test_model_council.py",
    "tests/test_openai_responses_provider.py",
    "tests/test_provider_data_privacy.py",
    "tests/test_scheduler.py",
    "tests/test_source_evidence.py",
    "tests/test_structured_outputs.py",
    "tests/test_work_queue.py",
    "tests/test_worker.py",
    "tests/test_worker_service.py",
}


class DevelopmentContractError(ValueError):
    """A task or proposed patch violates the development-agent contract."""


def _safe_relative_path(path: str) -> str:
    """Validate a model-proposed path for POSIX and Windows checkout portability."""
    if not isinstance(path, str) or not path or len(path) > 512:
        raise DevelopmentContractError("Repository paths must contain 1-512 characters.")
    if "\\" in path or path.startswith("/") or "\x00" in path:
        raise DevelopmentContractError("Repository paths must be relative POSIX paths.")
    if unicodedata.normalize("NFC", path) != path:
        raise DevelopmentContractError("Repository paths must use NFC Unicode normalization.")
    if any(ord(char) < 32 or ord(char) == 127 for char in path):
        raise DevelopmentContractError("Repository paths cannot contain control characters.")
    parts = path.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise DevelopmentContractError("Repository paths cannot contain traversal segments.")
    for part in parts:
        if any(char in part for char in '<>:"|?*') or part.endswith((" ", ".")):
            raise DevelopmentContractError("Repository paths contain a Windows-incompatible name.")
        device_stem = part.split(".", 1)[0].casefold()
        if (
            device_stem in {"con", "prn", "aux", "nul"}
            or re.fullmatch(r"(?:com|lpt)[1-9]", device_stem)
        ):
            raise DevelopmentContractError("Repository paths cannot use reserved Windows device names.")
    lower_parts = [part.casefold() for part in parts]
    if any(part in _RESERVED_SEGMENTS for part in lower_parts):
        raise DevelopmentContractError("This repository path is reserved from model agents.")
    if any(part in _FORBIDDEN_EXACT or part.startswith(".env.") for part in lower_parts):
        raise DevelopmentContractError("Environment and secret files are never writable by agents.")
    if any(part.endswith(_FORBIDDEN_SUFFIXES) for part in lower_parts):
        raise DevelopmentContractError(
            "Private-key, database, backup and runtime-state files are never writable by agents."
        )
    filename = lower_parts[-1]
    if (
        filename in _FORBIDDEN_PROJECT_CONFIG
        or re.fullmatch(r"(?:requirements|constraints)(?:[-_.][a-z0-9_-]+)?\\.(?:txt|lock)", filename)
        or filename.startswith("dockerfile.")
    ):
        raise DevelopmentContractError("Dependency and repository-control files are owner-managed.")
    normalized = "/".join(lower_parts)
    if (
        normalized in _CONTROL_PLANE_FILES
        or normalized in _PROTECTED_TEST_FILES
        or any(normalized.startswith(prefix) for prefix in _PROTECTED_PREFIXES)
        or any(normalized.startswith(prefix) for prefix in _PROTECTED_TEST_PREFIXES)
    ):
        raise DevelopmentContractError("This security/control-plane file requires owner review.")
    return path

def _validate_path_pattern(pattern: str) -> None:
    if not isinstance(pattern, str) or not pattern or len(pattern) > 512:
        raise DevelopmentContractError("Path patterns must contain 1-512 characters.")
    if "\\" in pattern or "\x00" in pattern or pattern.startswith("/") or pattern.endswith("/"):
        raise DevelopmentContractError("Path patterns must be relative POSIX paths.")
    parts = pattern.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise DevelopmentContractError("Path patterns cannot contain traversal segments.")
    if not parts[0] or any(char in parts[0] for char in "*?"):
        raise DevelopmentContractError("Path patterns must start with a literal directory.")
    if len(parts) < 2:
        raise DevelopmentContractError("A write scope must be anchored below a repository directory.")
    wildcard_positions = [i for i, part in enumerate(parts) if "*" in part or "?" in part]
    if wildcard_positions and min(wildcard_positions) < 2:
        raise DevelopmentContractError("Wildcard scopes must include at least two literal path segments.")
    if any("**" in part and part != "**" for part in parts):
        raise DevelopmentContractError("Recursive wildcard must occupy an entire path segment.")
    if "**" in parts and parts.index("**") < 2:
        raise DevelopmentContractError("Recursive write scopes cannot cover an entire repository subtree.")
    sample_parts = [("sample" if part == "**" else part.replace("*", "x").replace("?", "x")) for part in parts]
    _safe_relative_path("/".join(sample_parts))


def _path_matches(path: str, pattern: str) -> bool:
    """Match repository paths with * restricted to one segment and ** recursive."""
    pieces = pattern.split("/")
    regex_parts: list[str] = []
    for index, piece in enumerate(pieces):
        if piece == "**":
            if index == len(pieces) - 1:
                regex_parts.append("(?:[^/]+(?:/|$))*")
            else:
                regex_parts.append("(?:[^/]+/)*")
        else:
            escaped = re.escape(piece).replace(r"\*", "[^/]*").replace(r"\?", "[^/]")
            regex_parts.append(escaped)
    expression = regex_parts[0]
    for index in range(1, len(regex_parts)):
        if pieces[index - 1] == "**":
            expression += regex_parts[index]
        else:
            expression += "/" + regex_parts[index]
    return re.fullmatch(expression, path) is not None


@dataclass(frozen=True)
class DevelopmentTask:
    task_id: str
    role: AgentRole
    objective: str
    acceptance_criteria: tuple[str, ...]
    allowed_paths: tuple[str, ...] = ()
    depends_on: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.task_id, str) or not _TASK_ID.fullmatch(self.task_id):
            raise DevelopmentContractError("task_id must be a safe lowercase identifier.")
        if not isinstance(self.role, str) or self.role not in {
            "architect", "implementer", "test_engineer", "reviewer"
        }:
            raise DevelopmentContractError("role is not a recognized model-agent role.")
        if not isinstance(self.acceptance_criteria, tuple):
            raise DevelopmentContractError("acceptance_criteria must be a tuple of strings.")
        if not isinstance(self.allowed_paths, tuple) or not isinstance(self.depends_on, tuple):
            raise DevelopmentContractError("allowed_paths and depends_on must be tuples.")
        if not isinstance(self.objective, str) or not self.objective.strip() or len(self.objective) > 4000:
            raise DevelopmentContractError("objective must contain 1-4000 non-whitespace characters.")
        if not self.acceptance_criteria or len(self.acceptance_criteria) > 20:
            raise DevelopmentContractError("Provide between 1 and 20 acceptance criteria.")
        if any(not isinstance(item, str) or not item.strip() or len(item) > 1000 for item in self.acceptance_criteria):
            raise DevelopmentContractError("Each acceptance criterion must contain 1-1000 characters.")
        if len(self.allowed_paths) > 100 or len(self.depends_on) > 100:
            raise DevelopmentContractError("A task cannot contain more than 100 paths or dependencies.")
        if any(not isinstance(item, str) for item in self.allowed_paths):
            raise DevelopmentContractError("allowed_paths must contain only string path patterns.")
        if any(not isinstance(item, str) for item in self.depends_on):
            raise DevelopmentContractError("depends_on must contain only string task identifiers.")
        if len(set(self.allowed_paths)) != len(self.allowed_paths):
            raise DevelopmentContractError("allowed_paths cannot contain duplicates.")
        if self.role in {"architect", "reviewer"} and self.allowed_paths:
            raise DevelopmentContractError("Read-only roles cannot receive writable paths.")
        if self.role in {"implementer", "test_engineer"} and not self.allowed_paths:
            raise DevelopmentContractError("Writable roles require an explicit path allowlist.")
        for pattern in self.allowed_paths:
            _validate_path_pattern(pattern)
        if self.role == "test_engineer" and any(not pattern.startswith("tests/") for pattern in self.allowed_paths):
            raise DevelopmentContractError("Test engineers may only modify paths under tests/.")
        if len(set(self.depends_on)) != len(self.depends_on):
            raise DevelopmentContractError("depends_on cannot contain duplicates.")
        if self.task_id in self.depends_on:
            raise DevelopmentContractError("A task cannot depend on itself.")
        if any(not isinstance(item, str) or not _TASK_ID.fullmatch(item) for item in self.depends_on):
            raise DevelopmentContractError("depends_on contains an invalid task identifier.")

    def permits_path(self, path: str) -> bool:
        candidate = _safe_relative_path(path)
        return any(_path_matches(candidate, pattern) for pattern in self.allowed_paths)


@dataclass(frozen=True)
class ProposedFileChange:
    path: str
    operation: Literal["create", "modify"]
    content_sha256: str
    content_bytes: int

    def __post_init__(self) -> None:
        _safe_relative_path(self.path)
        if not isinstance(self.operation, str) or self.operation not in {"create", "modify"}:
            raise DevelopmentContractError("Only create and modify operations are allowed in v1.")
        if not isinstance(self.content_sha256, str) or not _SHA256.fullmatch(self.content_sha256):
            raise DevelopmentContractError("content_sha256 must be a lowercase SHA-256 digest.")
        if isinstance(self.content_bytes, bool) or not isinstance(self.content_bytes, int):
            raise DevelopmentContractError("content_bytes must be an integer.")
        if not 0 <= self.content_bytes <= 1_000_000:
            raise DevelopmentContractError("A proposed text file cannot exceed 1 MB.")


def topological_layers(tasks: tuple[DevelopmentTask, ...]) -> tuple[tuple[str, ...], ...]:
    """Return deterministic parallelizable layers; reject missing refs and dependency cycles."""
    if not isinstance(tasks, tuple) or not 1 <= len(tasks) <= 100:
        raise DevelopmentContractError("A plan must contain at most 100 tasks and cannot be empty.")
    if any(not isinstance(task, DevelopmentTask) for task in tasks):
        raise DevelopmentContractError("A plan may contain only validated DevelopmentTask objects.")
    by_id = {task.task_id: task for task in tasks}
    if len(by_id) != len(tasks):
        raise DevelopmentContractError("Development task identifiers must be unique.")
    for task in tasks:
        missing = set(task.depends_on) - by_id.keys()
        if missing:
            raise DevelopmentContractError(f"Task '{task.task_id}' has unknown dependencies: {', '.join(sorted(missing))}.")
    remaining = {task.task_id: set(task.depends_on) for task in tasks}
    layers: list[tuple[str, ...]] = []
    completed: set[str] = set()
    while remaining:
        ready = tuple(sorted(task_id for task_id, deps in remaining.items() if deps <= completed))
        if not ready:
            raise DevelopmentContractError("The development task graph contains a dependency cycle.")
        layers.append(ready)
        completed.update(ready)
        for task_id in ready:
            del remaining[task_id]
    return tuple(layers)


def validate_patch_manifest(task: DevelopmentTask, changes: tuple[ProposedFileChange, ...]) -> None:
    """Ensure every model-proposed path is inside the task's explicit write allowlist."""
    if not isinstance(task, DevelopmentTask):
        raise DevelopmentContractError("A patch manifest requires a validated DevelopmentTask.")
    if task.role not in {"implementer", "test_engineer"}:
        raise DevelopmentContractError("This role is not permitted to propose writable patches.")
    if not isinstance(changes, tuple) or not changes or len(changes) > 50:
        raise DevelopmentContractError("A patch manifest must contain between 1 and 50 file changes.")
    if any(not isinstance(change, ProposedFileChange) for change in changes):
        raise DevelopmentContractError("A patch manifest contains an invalid file change.")
    if sum(change.content_bytes for change in changes) > 5_000_000:
        raise DevelopmentContractError("A patch manifest cannot exceed 5 MB total.")
    paths = [change.path for change in changes]
    portable_paths = [path.casefold() for path in paths]
    if len(portable_paths) != len(set(portable_paths)):
        raise DevelopmentContractError(
            "A patch manifest cannot contain duplicate or case-colliding paths."
        )
    ordered_paths = sorted(portable_paths)
    for index, path in enumerate(ordered_paths):
        if any(other.startswith(path + "/") for other in ordered_paths[index + 1 :]):
            raise DevelopmentContractError(
                "A file path cannot also be a parent directory in the same manifest."
            )
    if any(not task.permits_path(path) for path in paths):
        raise DevelopmentContractError("Patch manifest includes a path outside the task allowlist.")
