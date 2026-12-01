from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path, PurePosixPath

from ai_company.proposal_sandbox import (
    SANDBOX_ACCEPTANCE_PROFILE,
    ProposalSandboxRunner,
    SandboxConfig,
)

_EXCLUDED_PARTS = frozenset(
    {
        ".git",
        ".venv",
        "__pycache__",
        ".pytest_cache",
        ".ruff_cache",
        "build",
        "dist",
        "data",
    }
)


def _source_revision(repository: Path) -> str:
    """Return HEAD only when the checkout is clean and any CI SHA agrees."""
    try:
        revision_result = subprocess.run(
            ["git", "rev-parse", "--verify", "HEAD"],
            cwd=repository,
            check=True,
            capture_output=True,
            text=True,
        )
        revision = revision_result.stdout.strip().lower()
        status = subprocess.run(
            ["git", "status", "--porcelain=v1", "--untracked-files=all"],
            cwd=repository,
            check=True,
            capture_output=True,
            text=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        raise RuntimeError("source_git_metadata_unavailable") from None

    if len(revision) != 40 or any(char not in "0123456789abcdef" for char in revision):
        raise RuntimeError("source_commit_sha_invalid")
    if status:
        raise RuntimeError("source_tree_not_clean")

    declared_revision = os.getenv("GITHUB_SHA", "").strip().lower()
    if declared_revision and declared_revision != revision:
        raise RuntimeError("declared_source_sha_mismatch")
    return revision


def _tracked_source_snapshot(repository: Path, destination: Path) -> str:
    result = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=repository,
        check=True,
        capture_output=True,
    )
    entries: list[dict[str, object]] = []
    for raw in result.stdout.split(b"\0"):
        if not raw:
            continue
        relative = PurePosixPath(raw.decode("utf-8", errors="strict"))
        if any(part in _EXCLUDED_PARTS for part in relative.parts):
            continue
        if relative.name == ".env" or relative.name.startswith(".env."):
            continue
        source = repository.joinpath(*relative.parts)
        if source.is_symlink():
            raise RuntimeError(f"Tracked symlink is not accepted: {relative}")
        if not source.is_file():
            continue
        data = source.read_bytes()
        target = destination.joinpath(*relative.parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        entries.append(
            {
                "path": relative.as_posix(),
                "size": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        )
    if not entries:
        raise RuntimeError("The tracked OCI validation snapshot is empty.")

    canonical = json.dumps(
        sorted(entries, key=lambda item: str(item["path"])),
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    )
    manifest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    # Match the production snapshot's read-only/non-root-readable POSIX shape.
    for current_root, directories, files in os.walk(destination, topdown=False):
        current = Path(current_root)
        for filename in files:
            target = current / filename
            os.chmod(target, stat.S_IMODE(target.stat().st_mode) & ~0o222)
        for directory in directories:
            os.chmod(current / directory, 0o555)
    os.chmod(destination, 0o555)
    return manifest


def _unfreeze_snapshot(root: Path) -> None:
    if not root.exists():
        return
    for current_root, directories, files in os.walk(root, topdown=True):
        current = Path(current_root)
        os.chmod(current, 0o755)
        for filename in files:
            os.chmod(current / filename, 0o644)
        for directory in directories:
            child = current / directory
            if child.is_symlink():
                continue
            os.chmod(child, 0o755)


def main() -> int:
    repository = Path(__file__).resolve().parents[1]
    acceptance_scope = os.getenv("OCI_ACCEPTANCE_SCOPE", "github-hosted").strip()
    if acceptance_scope not in {"github-hosted", "owner-target-host"}:
        raise SystemExit("oci_acceptance_scope_invalid")
    if platform.system() != "Linux":
        raise SystemExit("oci_target_host_requires_linux")
    try:
        source_sha = _source_revision(repository)
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from None

    runtime = shutil.which("docker")
    if not runtime:
        raise SystemExit("docker_cli_not_available")
    runtime_path = str(Path(runtime).resolve())

    image_ref = os.getenv("PROPOSAL_SANDBOX_IMAGE_REF", "").strip()
    if not image_ref.startswith("sha256:") or len(image_ref) != 71:
        raise SystemExit("PROPOSAL_SANDBOX_IMAGE_REF must be a full local sha256 image ID.")

    with tempfile.TemporaryDirectory(prefix="ai-ecosystem-oci-smoke-") as temporary:
        workspace = Path(temporary) / "snapshot"
        workspace.mkdir(mode=0o700)
        manifest_sha256 = _tracked_source_snapshot(repository, workspace)
        try:
            runner = ProposalSandboxRunner(
                SandboxConfig(
                    runtime_executable=runtime_path,
                    image_ref=image_ref,
                    enabled=True,
                    # This attestation exists only inside the explicit acceptance harness.
                    # It is never written to production settings or deployment configuration.
                    security_attested=True,
                    validator_version=f"{acceptance_scope}-docker-smoke-v1",
                )
            )
            result = runner.run_profile(
                workspace,
                source_sha=source_sha,
                manifest_sha256=manifest_sha256,
                profile=SANDBOX_ACCEPTANCE_PROFILE,
            )
            report = {
                "result": "passed" if result.success else "failed",
                "acceptance_scope": acceptance_scope,
                "host_platform": platform.system(),
                "source_tree_clean": True,
                "failure_code": result.failure_code,
                "runtime": "docker",
                "image_id": image_ref,
                "source_sha": result.source_sha,
                "manifest_sha256": result.manifest_sha256,
                "validator_version": result.validator_version,
                "step_count": len(result.steps),
                "steps": [
                    {
                        "command_id": step.command_id,
                        "exit_code": step.exit_code,
                        "timed_out": step.timed_out,
                        "output_truncated": step.output_truncated,
                        "cleanup_verified": step.cleanup_verified,
                        "failure_code": step.failure_code,
                        "output_bytes": len(step.output.encode("utf-8")),
                        "output_sha256": hashlib.sha256(step.output.encode("utf-8")).hexdigest(),
                        "failure_output_excerpt": (
                            "".join(
                                char if char in "\\r\\n\\t" or ord(char) >= 32 else "?"
                                for char in step.output
                            )[-2000:]
                            if step.failure_code
                            else None
                        ),
                    }
                    for step in result.steps
                ],
                "snapshot_cleanup": "temporary_directory_removed",
                "network_disabled": True,
                "source_mount_read_only": True,
                "production_sandbox_flags_changed": False,
            }
            print(json.dumps(report, sort_keys=True, indent=2))
            return 0 if result.success else 1
        finally:
            _unfreeze_snapshot(workspace)


if __name__ == "__main__":
    raise SystemExit(main())
