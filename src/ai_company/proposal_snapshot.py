from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Mapping

from .development.contracts import (
    DevelopmentContractError,
    DevelopmentTask,
    ProposedFileChange,
    validate_patch_manifest,
)
from .portfolio_registry import PortfolioRegistry
from .proposal_artifacts import ProposalArtifactError, ProposalArtifactStore


_GIT_SHA = re.compile(r"^[a-f0-9]{40}$")
_SHA256 = re.compile(r"^[a-f0-9]{64}$")
_SOURCE_ROOTS = ("src/", "tests/", "scripts/")
_SOURCE_EXACT = frozenset({"pyproject.toml"})
_RESERVED_SEGMENTS = frozenset(
    {
        ".git",
        ".github",
        ".venv",
        "venv",
        "node_modules",
        "__pycache__",
        ".pytest_cache",
        ".ruff_cache",
         "build",
        "dist",
        "secrets",
        "credentials",
    }
)
_FORBIDDEN_SUFFIXES = ("pem", ".key", ".p12", ".pfx", ".db", ".sqlite", ".sqlite3")
_FORBIDDEN_EXACT = frozenset(
    {
        ".env",
        ".env.local",
        ".env.production",
        "id_rsa",
        "id_ed25519",
        "id_ecdsa",
        "id_dsa",
        "authorized_keys",
        "known_hosts",
        "credentials.json",
        "service-account.json",
        "service_account.json",
        "secrets.json",
        "token.json",
    }
)
_MAX_FILES = 10_000
_MAX_FILE_BYTES = 10 * 1024 * 1024
_MAX_TOTAL_BYTES = 50 * 1024 * 1024


class ProposalSnapshotError(ValueError):
    """An immutable proposal could not be materialized into a safe snapshot."""


class ProposalSnapshotUnavailable(ProposalSnapshotError):
    """The trusted source checkout or pinned Git revision is unavailable."""


@dataclass(frozen=True)
class MaterializedProposalSnapshot:
    """A disposable source snapshot; never copy this directory back to a product repo."""

    workspace: Path
    source_sha: str
    manifest_sha256: str
    artifact_sha256: str
    file_count: int
    total_bytes: int


class ProposalSnapshotMaterializer:
    """Materialize source plus a validated proposal into a fresh private directory.

    Only tracked regular files under src/, tests/, scripts/, and the owner-managed
    pyproject.toml are copied from the exact source Git commit. Git metadata, credentials,
    caches, local databases, virtual environments, and host artifacts are not copied.
    The proposed changes are overlaid only after task, path, byte-count, and hash checks.
    """

    def __init__(
        self,
        artifact_store: ProposalArtifactStore,
        portfolio_registry: PortfolioRegistry,
        repository_checkouts: Mapping[str, str | Path],
        workspace_root: str | Path,
        *,
        command_timeout_seconds: float = 5.0,
    ) -> None:
        if not isinstance(artifact_store, ProposalArtifactStore):
            raise TypeError("artifact_store must be a ProposalArtifactStore.")
        if not isinstance(portfolio_registry, PortfolioRegistry):
            raise TypeError("portfolio_registry must be a PortfolioRegistry.")
        if not isinstance(repository_checkouts, Mapping):
            raise TypeError("repository_checkouts must be a trusted URL-to-checkout mapping.")
        if (
            isinstance(command_timeout_seconds, bool)
            or not isinstance(command_timeout_seconds, (int, float))
            or not 0.1 <= command_timeout_seconds <= 30
        ):
            raise ValueError("command_timeout_seconds must be between 0.1 and 30 seconds.")

        resolved_checkouts: dict[str, Path] = {}
        for repository_url, checkout_path in repository_checkouts.items():
            if not isinstance(repository_url, str) or not repository_url.strip():
                raise ValueError("Repository checkout map contains an invalid URL.")
            candidate = Path(checkout_path).expanduser()
            if not candidate.is_absolute() or candidate.is_symlink() or not candidate.is_dir():
                raise ValueError("Trusted source checkouts must be existing absolute non-symlink directories.")
            resolved = candidate.resolve(strict=True)
            resolved_checkouts[repository_url] = resolved

        raw_root = Path(workspace_root).expanduser()
        if not raw_root.is_absolute() or raw_root.is_symlink() or not raw_root.is_dir():
            raise ValueError("workspace_root must be an existing absolute non-symlink directory.")
        resolved_root = raw_root.resolve(strict=True)
        if resolved_root == Path("/"):
            raise ValueError("workspace_root must not be a filesystem root.")
        for checkout in resolved_checkouts.values():
            if resolved_root == checkout or resolved_root in checkout.parents or checkout in resolved_root.parents:
                raise ValueError("workspace_root must be outside every trusted source checkout.")
        root_mode = stat.S_IMODE(resolved_root.stat().st_mode)
        if root_mode & 0o077:
            raise ValueError("workspace_root must be private (no group/world permissions).")

        self._artifact_store = artifact_store
        self._portfolio_registry = portfolio_registry
        self._repository_checkouts = resolved_checkouts
        self._workspace_root = resolved_root
        self._command_timeout_seconds = float(command_timeout_seconds)

    def _git(self, checkout: Path, *arguments: str, allow_missing: bool = False) -> bytes | None:
        environment = {
            key: value for key, value in os.environ.items() if not key.startswith("GIT_")
        }
        environment.update(
            {
                "GIT_OPTIONAL_LOCKS": "0",
                "GIT_TERMINAL_PROMPT": "0",
                "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_CONFIG_GLOBAL": os.devnull,
                "GIT_NO_REPLACE_OBJECTS": "1",
                "GIT_PAGER": "cat",
                "LC_ALL": "C",
            }
        )
        try:
            completed = subprocess.run(
                ["git", "-C", str(checkout), *arguments],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=environment,
                timeout=self._command_timeout_seconds,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            raise ProposalSnapshotUnavailable("Trusted source Git checkout is unavailable.") from None
        if completed.returncode != 0:
            if allow_missing:
                return None
            raise ProposalSnapshotUnavailable("Git could not read the pinned proposal source revision.")
        return completed.stdout

    def _verify_sour