from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Literal


AgentRole = Literal["architect", "implementer", "test_engineer", "reviewer"]
_TASK_ID = re.compile(r"^[a-z][a-z0-9_-]{1,63}$")
_SHA256 = re.compile(r"^[a-f0-9]{64}$")
_RESERVED_TOP_LEVEL = {".git", ".github", ".venv", "venv", "node_modules"}
_FORBIDDEN_EXACT = {".env", ".env.local", ".env.production"}
_FORBIDDEN_PROJECT_CONFIG = {
    ".gitignore",
    ".dockerignore",
    "pyproject.toml",
    "setup.py",
    "setup.cfg",
    "poetry.lock",
    "uv.lock",
    "pipfile",
    "pipfile.lock",
    "package.json",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "dockerfile",
    "makefile",
}


class DevelopmentContractError(ValueError):
    """A task or proposed patch violates the development-agent contract."""


def _safe_relative_path(path: str) -> str:
    if not isinstance(path, str) or not path or len(path) > 512:
        raise DevelopmentContractError("Repository paths must contain 1-512 characters.")
    if "\\" in path or "\x00" in path or path.startswith("/"):
        raise DevelopmentContractError("Repository paths must be relative POSIX paths.")
    parts = path.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise DevelopmentContractError("Repository paths cannot contain traversal segments.")
    lower_parts = [part.lower() for part in parts]
    if any(part in _RESERVED_TOP_LEVEL for part in lower_parts):
        raise DevelopmentContractError("This repository path is reserved from model agents.")
    if any(part in _FORBIDDEN_EXACT or part.startswith(".env.") for part in lower_parts):
        raise DevelopmentContractError("Environment and secret files are never writable by agents.")
    if any(part.endswith((".pem", ".key", ".p12", ".pfx")) for part in lower_parts):
        raise DevelopmentContractError(
            "Private-key and certificate files are never writable by agents."
        )
    if any(part in {"secrets", "credentials"} for part in lower_parts):
        raise DevelopmentContractError("Secret-bearing directories are never writable by agents.")
    if lower_parts[-1] in _FORBIDDEN_PROJECT_CONFIG:
        raise DevelopmentContractError(
            "Dependency, build, container, and repository-control files are owner-managed."
        )
    if lower_parts[-1].startswith("requirements") and lower_parts[-1].endswith(".txt"):
        raise DevelopmentContractError("Dependency manifests are owner-managed.")
    return path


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
    expression = "".join(
        part if index == 0 or pieces[index - 1] == "**" else "/" + part
        for index, part in enumerate(regex_parts)
    )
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
        if self.role not in {"architect", "implementer", "test_engineer", "reviewer"}:
            raise DevelopmentContractError("role is not a recognized model-agent role.")
        if not isinstance(self.acceptance_criteria, tuple):
            raise DevelopmentContractError("acceptance_criteria must be a tuple of strings.")
        if not isinstance(self.allowed_paths, tuple) or not isinstance(self.depends_on, tuple):
            raise DevelopmentContractError("allowed_paths and depends_on must be tuples.")
        if (
            not isinstance(self.objective, str)
            or not self.objective.strip()
            or len(self.objective) > 4000
        ):
            raise DevelopmentContractError(
                "objective must contain 1-4000 non-whitespace characters."
            )
        if not self.acceptance_criteria or len(self.acceptance_criteria) > 20:
            raise DevelopmentContractError("Provide between 1 and 20 acceptance criteria.")
        if any(
            not isinstance(item, str) or not item.strip() or len(item) > 1000
            for item in self.acceptance_criteria
        ):
            raise DevelopmentContractError(
                "Each acceptance criterion must contain 1-1000 characters."
            )
        if len(self.allowed_paths) > 100 or len(self.depends_on) > 100:
            raise DevelopmentContractError(
                "A task cannot contain more than 100 paths or dependencies."
            )
        if len(set(self.allowed_paths)) != len(self.allowed_paths):
            raise DevelopmentContractError("allowed_paths cannot contain duplicates.")
        if self.role in {"architect", "reviewer"} and self.allowed_paths:
            raise DevelopmentContractError("Read-only roles cannot receive writable paths.")
        for pattern in self.allowed_paths:
            if not isinstance(pattern, str) or not pattern:
                raise DevelopmentContractError("Every allowed path pattern must be a string.")
            sample_path = pattern.replace("**/", "x/").replace("*", "x").replace("?", "x")
            _safe_relative_path(sample_path)
        if self.role == "test_engineer" and any(
            not pattern.startswith("tests/") for pattern in self.allowed_paths
        ):
            raise DevelopmentContractError("Test engineers may only modify paths under tests/.")
        if len(set(self.depends_on)) != len(self.depends_on):
            raise DevelopmentContractError("depends_on cannot contain duplicates.")
        if self.task_id in self.depends_on:
            raise DevelopmentContractError("A task cannot depend on itself.")
        if any(
            not isinstance(item, str) or not _TASK_ID.fullmatch(item)
            for item in self.depends_on
        ):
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
        if self.operation not in {"create", "modify"}:
            raise DevelopmentContractError("Only create and modify operations are allowed in v1.")
        if (
            not isinstance(self.content_sha256, str)
            or not _SHA256.fullmatch(self.content_sha256)
        ):
            raise DevelopmentContractError(
                "content_sha256 must be a lowercase SHA-256 digest."
            )
        if isinstance(self.content_bytes, bool) or not isinstance(self.content_bytes, int):
            raise DevelopmentContractError("content_bytes must be an integer.")
        if not 0 <= self.content_bytes <= 1_000_000:
            raise DevelopmentContractError("A proposed text file cannot exceed 1 MB.")


def topological_layers(tasks: tuple[DevelopmentTask, ...]) -> tuple[tuple[str, ...], ...]:
    """Return deterministic parallelizable layers; reject missing refs and dependency cycles."""
    if not isinstance(tasks, tuple) or len(tasks) > 100:
        raise DevelopmentContractError("A plan must be a tuple containing at most 100 tasks.")
    by_id = {task.task_id: task for task in tasks}
    if len(by_id) != len(tasks):
        raise DevelopmentContractError("Development task identifiers must be unique.")
    for task in tasks:
        missing = set(task.depends_on) - by_id.keys()
        if missing:
            raise DevelopmentContractError(
                f"Task '{task.task_id}' has unknown dependencies: {', '.join(sorted(missing))}."
            )

    remaining = {task.task_id: set(task.depends_on) for task in tasks}
    layers: list[tuple[str, ...]] = []
    completed: set[str] = set()
    while remaining:
        ready = tuple(sorted(task_id for task_id, deps in remaining.items() if deps <= completed))
        if not ready:
            raise DevelopmentContractError(
                "The development task graph contains a dependency cycle."
            )
        layers.append(ready)
        completed.update(ready)
        for task_id in ready:
            del remaining[task_id]
    return tuple(layers)


def validate_patch_manifest(
    task: DevelopmentTask,
    changes: tuple[ProposedFileChange, ...],
) -> None:
    """Ensure every model-proposed path is inside the task's explicit write allowlist."""
    if task.role not in {"implementer", "test_engineer"}:
        raise DevelopmentContractError("This role is not permitted to propose writable patches.")
    if not isinstance(changes, tuple) or not changes or len(changes) > 50:
        raise DevelopmentContractError(
            "A patch manifest must contain between 1 and 50 file changes."
        )
    if any(not isinstance(change, ProposedFileChange) for change in changes):
        raise DevelopmentContractError("A patch manifest contains an invalid file change.")
    if sum(change.content_bytes for change in changes) > 5_000_000:
        raise DevelopmentContractError("A patch manifest cannot exceed 5 MB total.")
    paths = [change.path for change in changes]
    if len(paths) != len(set(paths)):
        raise DevelopmentContractError("A patch manifest cannot modify the same path twice.")
    denied = [path for path in paths if not task.permits_path(path)]
    if denied:
        raise DevelopmentContractError("Patch manifest includes a path outside the task allowlist.")
