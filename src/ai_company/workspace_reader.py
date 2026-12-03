from __future__ import annotations

import hashlib
import re
import subprocess
import threading
from pathlib import Path
from typing import Any


_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_BRANCH_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,127}$")
_MAX_FILES = 12
_MAX_FILE_BYTES = 8_192
_MAX_TOTAL_BYTES = 24_576


class WorkspaceReaderError(RuntimeError):
    """A source-bound, allowlisted Git workspace read failed safely."""


class GitWorkspaceReader:
    """Read bounded UTF-8 files from the exact Git commit pinned by an agent run.

    Reads Git objects rather than the working tree, so uncommitted local changes are never
    mixed into the source snapshot. Only regular tracked blobs under the task path allowlist
    are returned. Symlinks, submodules, binary files and oversized inputs fail closed.
    """

    def __init__(self, repository_path: str | Path) -> None:
        path = Path(repository_path).expanduser().resolve(strict=True)
        if not path.is_dir():
            raise ValueError("repository_path must identify an existing directory.")
        self.repository_path = path

    @staticmethod
    def _run_git(root: Path, *args: str, max_output: int = _MAX_TOTAL_BYTES + 4096) -> bytes:
        try:
            process = subprocess.Popen(
                ["git", "-C", str(root), *args],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                shell=False,
                bufsize=0,
            )
        except (OSError, subprocess.SubprocessError):
            raise WorkspaceReaderError("The pinned Git source could not be read safely.") from None

        if process.stdout is None:
            process.kill()
            process.wait()
            raise WorkspaceReaderError("The pinned Git source could not be read safely.")

        chunks: list[bytes] = []
        output_size = 0
        output_exceeded = threading.Event()
        output_read_failed = threading.Event()

        def _drain_stdout() -> None:
            nonlocal output_size
            try:
                while True:
                    remaining = max_output + 1 - output_size
                    if remaining <= 0:
                        output_exceeded.set()
                        try:
                            process.kill()
                        except OSError:
                            pass
                        return
                    chunk = process.stdout.read(min(65_536, remaining))
                    if not chunk:
                        return
                    chunks.append(chunk)
                    output_size += len(chunk)
                    if output_size > max_output:
                        output_exceeded.set()
                        try:
                            process.kill()
                        except OSError:
                            pass
                        return
            except (OSError, ValueError):
                output_read_failed.set()

        reader = threading.Thread(target=_drain_stdout, daemon=True)
        reader.start()
        timed_out = False
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            timed_out = True
            try:
                process.kill()
            except OSError:
                pass
            process.wait()

        reader.join(timeout=5)
        if reader.is_alive():
            try:
                process.kill()
            except OSError:
                pass
            process.wait()
            try:
                process.stdout.close()
            except (OSError, ValueError):
                pass
            reader.join(timeout=1)

        if timed_out or reader.is_alive() or output_read_failed.is_set():
            raise WorkspaceReaderError("The pinned Git source could not be read safely.") from None
        if output_exceeded.is_set():
            raise WorkspaceReaderError("Git workspace output exceeded the configured byte limit.")
        if process.returncode != 0:
            raise WorkspaceReaderError("The pinned Git source could not be read safely.") from None
        return b"".join(chunks)

    @staticmethod
    def _validate_path(value: Any) -> str:
        if (
            not isinstance(value, str)
            or not value
            or len(value) > 512
            or value.startswith("/")
            or "\\" in value
            or any(ord(char) < 32 or ord(char) == 127 for char in value)
            or any(part in {"", ".", ".."} for part in value.split("/"))
        ):
            raise WorkspaceReaderError("Task path allowlist contains an unsafe repository path.")
        return value

    def read(
        self,
        *,
        source_branch: str,
        source_sha: str,
        path_allowlist: list[str],
    ) -> list[dict[str, str | int]]:
        if not isinstance(source_branch, str) or not _BRANCH_RE.fullmatch(source_branch):
            raise WorkspaceReaderError("The source branch is invalid.")
        if not isinstance(source_sha, str) or not _SHA_RE.fullmatch(source_sha):
            raise WorkspaceReaderError("The source commit must be a full lowercase Git SHA.")
        if not isinstance(path_allowlist, list) or not 1 <= len(path_allowlist) <= 100:
            raise WorkspaceReaderError("The task path allowlist is invalid.")
        validated_paths = [self._validate_path(item) for item in path_allowlist]
        if len(set(validated_paths)) != len(validated_paths):
            raise WorkspaceReaderError("The task path allowlist contains duplicate paths.")

        head = self._run_git(self.repository_path, "rev-parse", "--verify", "HEAD").decode("ascii", "strict").strip()
        branch = self._run_git(self.repository_path, "branch", "--show-current").decode("utf-8", "strict").strip()
        if head != source_sha or branch != source_branch:
            raise WorkspaceReaderError("The local checkout does not match the exact run source branch and SHA.")

        selected: dict[str, bytes] = {}
        total_bytes = 0
        for path in validated_paths:
            entries = self._run_git(
                self.repository_path,
                "ls-tree", "-r", "-z", source_sha, "--", f":(top,literal){path}",
                max_output=_MAX_FILES * 1024,
            )
            if not entries:
                raise WorkspaceReaderError("An allowlisted path has no tracked file at the pinned commit.")
            for entry in entries.split(b"\0"):
                if not entry:
                    continue
                try:
                    metadata, raw_name = entry.split(b"\t", 1)
                    mode, object_type, object_sha = metadata.decode("ascii").split(" ")
                    name = raw_name.decode("utf-8", "strict")
                except (ValueError, UnicodeDecodeError):
                    raise WorkspaceReaderError("Git returned a malformed tree entry.") from None
                if not (name == path or name.startswith(path.rstrip("/") + "/")):
                    raise WorkspaceReaderError("Git returned a path outside the requested allowlist.")
                if mode not in {"100644", "100755"} or object_type != "blob":
                    raise WorkspaceReaderError("Only regular tracked files are readable; symlinks and submodules are blocked.")
                if name in selected:
                    continue
                if len(selected) >= _MAX_FILES:
                    raise WorkspaceReaderError("The workspace snapshot exceeds the file-count limit.")
                try:
                    object_size = int(
                        self._run_git(self.repository_path, "cat-file", "-s", object_sha, max_output=32)
                        .decode("ascii", "strict")
                        .strip()
                    )
                except (ValueError, UnicodeDecodeError):
                    raise WorkspaceReaderError("Git returned an invalid object size.") from None
                if object_size > _MAX_FILE_BYTES:
                    raise WorkspaceReaderError("An allowlisted source file exceeds the per-file byte limit.")
                content = self._run_git(
                    self.repository_path,
                    "cat-file", "blob", object_sha,
                    max_output=_MAX_FILE_BYTES,
                )
                if len(content) > _MAX_FILE_BYTES:
                    raise WorkspaceReaderError("An allowlisted source file exceeds the per-file byte limit.")
                if b"\x00" in content:
                    raise WorkspaceReaderError("Binary files are not included in model context.")
                try:
                    decoded = content.decode("utf-8", "strict")
                except UnicodeDecodeError:
                    raise WorkspaceReaderError("Only UTF-8 source files can be included in model context.") from None
                total_bytes += len(content)
                if total_bytes > _MAX_TOTAL_BYTES:
                    raise WorkspaceReaderError("The workspace snapshot exceeds the total byte limit.")
                selected[name] = content

        return [
            {
                "path": name,
                "content": selected[name].decode("utf-8"),
                "size_bytes": len(selected[name]),
                "sha256": hashlib.sha256(selected[name]).hexdigest(),
            }
            for name in sorted(selected)
        ]
