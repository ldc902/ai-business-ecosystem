from __future__ import annotations

import hashlib
import re
from pathlib import Path
from time import monotonic
from typing import Any

from .bounded_git import (
    BoundedGitCommandError,
    GitCommandTimeoutError,
    GitOutputLimitError,
    run_bounded_git,
)


_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_BRANCH_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,127}$")
_MAX_FILES = 12
_MAX_FILE_BYTES = 8_192
_MAX_EXCERPT_BYTES = 8_192
_MAX_SOURCE_BLOB_BYTES = 256 * 1024
_MAX_TOTAL_BYTES = 24_576
_MAX_READ_SECONDS = 30.0
_MAX_GIT_COMMAND_SECONDS = 5.0
_MAX_EXCERPT_LINES = 500
_LINE_RANGE_RE = re.compile(r"^(?P<path>.+)#L(?P<start>[1-9][0-9]{0,6})-L(?P<end>[1-9][0-9]{0,6})$")


class WorkspaceReaderError(RuntimeError):
    """A source-bound, allowlisted Git workspace read failed safely."""


class GitWorkspaceReader:
    """Read bounded UTF-8 files from the exact Git commit pinned by an agent run.

    Reads Git objects rather than the working tree, so uncommitted local changes are never
    mixed into the source snapshot. Only regular tracked blobs under the task path allowlist
    are returned. Symlinks, submodules, NUL-containing or non-UTF-8 content, and
    oversized inputs fail closed.
    """

    def __init__(self, repository_path: str | Path) -> None:
        path = Path(repository_path).expanduser().resolve(strict=True)
        if not path.is_dir():
            raise ValueError("repository_path must identify an existing directory.")
        self.repository_path = path

    @staticmethod
    def _run_git(
        root: Path,
        *args: str,
        max_output: int = _MAX_TOTAL_BYTES + 4096,
        timeout: float = _MAX_GIT_COMMAND_SECONDS,
    ) -> bytes:
        try:
            return run_bounded_git(root, args, max_output=max_output, timeout=timeout)
        except GitOutputLimitError:
            raise WorkspaceReaderError("Git workspace output exceeded the configured byte limit.") from None
        except GitCommandTimeoutError:
            raise WorkspaceReaderError("A bounded Git command exceeded its time limit.") from None
        except BoundedGitCommandError:
            raise WorkspaceReaderError("The pinned Git source could not be read safely.") from None

    @staticmethod
    def parse_source_selector(value: Any) -> tuple[str, int | None, int | None]:
        """Parse an exact relative path or an explicit bounded line-range selector.

        Line selectors use path/to/file.py#L10-L80. The suffix is metadata,
        never part of the Git pathspec. Full-file selectors retain the existing
        8 KiB per-file cap; ranged selectors may inspect a bounded source blob and
        include only the selected excerpt in model context.
        """
        if not isinstance(value, str) or not value or len(value) > 600:
            raise WorkspaceReaderError("Task source selector is invalid.")
        match = _LINE_RANGE_RE.fullmatch(value)
        if match is None:
            if "#L" in value:
                raise WorkspaceReaderError("Task source line-range selector is invalid.")
            path = value
            start = end = None
        else:
            path = match.group("path")
            start = int(match.group("start"))
            end = int(match.group("end"))
            if end < start or end - start + 1 > _MAX_EXCERPT_LINES:
                raise WorkspaceReaderError(
                    f"Task source line range must contain 1-{_MAX_EXCERPT_LINES} lines."
                )
        return GitWorkspaceReader._validate_path(path), start, end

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
        selectors = [self.parse_source_selector(item) for item in path_allowlist]
        selector_paths = [item[0] for item in selectors]
        if len(set(selector_paths)) != len(selector_paths):
            raise WorkspaceReaderError("The task path allowlist contains duplicate source paths.")

        deadline = monotonic() + _MAX_READ_SECONDS

        def run_git(*args: str, max_output: int = _MAX_TOTAL_BYTES + 4096) -> bytes:
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise WorkspaceReaderError("The Git workspace read exceeded its total time limit.")
            output = self._run_git(
                self.repository_path,
                *args,
                max_output=max_output,
                timeout=min(_MAX_GIT_COMMAND_SECONDS, remaining),
            )
            if monotonic() >= deadline:
                raise WorkspaceReaderError("The Git workspace read exceeded its total time limit.")
            return output

        head = run_git("rev-parse", "--verify", "HEAD").decode("ascii", "strict").strip()
        branch = run_git("branch", "--show-current").decode("utf-8", "strict").strip()
        if head != source_sha or branch != source_branch:
            raise WorkspaceReaderError("The local checkout does not match the exact run source branch and SHA.")

        selected: dict[str, dict[str, Any]] = {}
        total_bytes = 0
        for path, line_start, line_end in selectors:
            entries = run_git(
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
                if line_start is not None and name != path:
                    raise WorkspaceReaderError("A line-range selector must identify one exact tracked file.")
                if mode not in {"100644", "100755"} or object_type != "blob":
                    raise WorkspaceReaderError("Only regular tracked files are readable; symlinks and submodules are blocked.")
                if name in selected:
                    continue
                if len(selected) >= _MAX_FILES:
                    raise WorkspaceReaderError("The workspace snapshot exceeds the file-count limit.")

                try:
                    object_size = int(
                        run_git("cat-file", "-s", object_sha, max_output=32)
                        .decode("ascii", "strict")
                        .strip()
                    )
                except (ValueError, UnicodeDecodeError):
                    raise WorkspaceReaderError("Git returned an invalid object size.") from None

                source_limit = _MAX_SOURCE_BLOB_BYTES if line_start is not None else _MAX_FILE_BYTES
                if object_size > source_limit:
                    if line_start is not None:
                        raise WorkspaceReaderError("The source blob exceeds the 256 KiB ranged-read safety limit.")
                    raise WorkspaceReaderError("An allowlisted source file exceeds the per-file byte limit.")

                content = run_git(
                    "cat-file", "blob", object_sha,
                    max_output=source_limit,
                )
                if len(content) != object_size:
                    raise WorkspaceReaderError("Git source blob size did not match its object metadata.")
                if len(content) > source_limit:
                    raise WorkspaceReaderError("An allowlisted source file exceeds its configured byte limit.")
                if b"\x00" in content:
                    raise WorkspaceReaderError("NUL-containing data is not included in model context.")
                try:
                    decoded = content.decode("utf-8", "strict")
                except UnicodeDecodeError:
                    raise WorkspaceReaderError("Only UTF-8 source files can be included in model context.") from None

                excerpt = content
                excerpt_metadata: dict[str, int | str] = {}
                if line_start is not None and line_end is not None:
                    lines = decoded.splitlines(keepends=True)
                    if line_start > len(lines) or line_end > len(lines):
                        raise WorkspaceReaderError("The requested source line range is outside the tracked file.")
                    excerpt_text = "".join(lines[line_start - 1:line_end])
                    excerpt = excerpt_text.encode("utf-8", "strict")
                    if not excerpt:
                        raise WorkspaceReaderError("The requested source line range is empty.")
                    if len(excerpt) > _MAX_EXCERPT_BYTES:
                        raise WorkspaceReaderError("The selected source excerpt exceeds the 8 KiB per-file limit.")
                    excerpt_metadata = {
                        "line_start": line_start,
                        "line_end": line_end,
                        "source_blob_size_bytes": object_size,
                        "source_blob_sha256": hashlib.sha256(content).hexdigest(),
                    }

                total_bytes += len(excerpt)
                if total_bytes > _MAX_TOTAL_BYTES:
                    raise WorkspaceReaderError("The workspace snapshot exceeds the total byte limit.")
                selected[name] = {
                    "content": excerpt,
                    "metadata": excerpt_metadata,
                }

        result = []
        for name in sorted(selected):
            excerpt = selected[name]["content"]
            item: dict[str, str | int] = {
                "path": name,
                "content": excerpt.decode("utf-8", "strict"),
                "size_bytes": len(excerpt),
                "sha256": hashlib.sha256(excerpt).hexdigest(),
            }
            item.update(selected[name]["metadata"])
            result.append(item)

        if monotonic() >= deadline:
                raise WorkspaceReaderError("The Git workspace read exceeded its total time limit.")
            return output

        head = run_git("rev-parse", "--verify", "HEAD").decode("ascii", "strict").strip()
        branch = run_git("branch", "--show-current").decode("utf-8", "strict").strip()
        if head != source_sha or branch != source_branch:
            raise WorkspaceReaderError("The local checkout does not match the exact run source branch and SHA.")

        selected: dict[str, bytes] = {}
        total_bytes = 0
        for path in validated_paths:
            entries = run_git(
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
                        run_git("cat-file", "-s", object_sha, max_output=32)
                        .decode("ascii", "strict")
                        .strip()
                    )
                except (ValueError, UnicodeDecodeError):
                    raise WorkspaceReaderError("Git returned an invalid object size.") from None
                if object_size > _MAX_FILE_BYTES:
                    raise WorkspaceReaderError("An allowlisted source file exceeds the per-file byte limit.")
                content = run_git(
                    "cat-file", "blob", object_sha,
                    max_output=_MAX_FILE_BYTES,
                )
                if len(content) > _MAX_FILE_BYTES:
                    raise WorkspaceReaderError("An allowlisted source file exceeds the per-file byte limit.")
                if b"\x00" in content:
                    raise WorkspaceReaderError("NUL-containing data is not included in model context.")
                try:
                    decoded = content.decode("utf-8", "strict")
                except UnicodeDecodeError:
                    raise WorkspaceReaderError("Only UTF-8 source files can be included in model context.") from None
                total_bytes += len(content)
                if total_bytes > _MAX_TOTAL_BYTES:
                    raise WorkspaceReaderError("The workspace snapshot exceeds the total byte limit.")
                selected[name] = content

        result = [
            {
                "path": name,
                "content": selected[name].decode("utf-8"),
                "size_bytes": len(selected[name]),
                "sha256": hashlib.sha256(selected[name]).hexdigest(),
            }
            for name in sorted(selected)
        ]
        if monotonic() >= deadline:
            raise WorkspaceReaderError("The Git workspace read exceeded its total time limit.")
        return result
