from __future__ import annotations

import os
import stat
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any


APP_UID = 10001
APP_GID = 10001
DATA_DIRECTORY = Path("/app/data")
DATABASE_PATH = DATA_DIRECTORY / "ai_company.sqlite3"
_SQLITE_SUFFIXES = ("", "-journal", "-wal", "-shm")


class ContainerEntrypointError(RuntimeError):
    """The container cannot safely prepare persistent storage or drop privileges."""


def _validated_database_path(value: str | os.PathLike[str]) -> Path:
    try:
        path = Path(value)
    except (TypeError, ValueError):
        raise ContainerEntrypointError("DATABASE_PATH is invalid.") from None
    if path != DATABASE_PATH:
        raise ContainerEntrypointError(
            "The container database must use the fixed persistent path /app/data/ai_company.sqlite3."
        )
    return path


def prepare_database_storage(
    database_path: str | os.PathLike[str] | None = None,
    *,
    effective_uid: int,
    change_owner: Callable[[str | os.PathLike[str], int, int], Any] | None = None,
    change_mode: Callable[[str | os.PathLike[str], int], Any] | None = None,
) -> None:
    """Prepare only the fixed SQLite directory/files, without recursively changing volume data.

    Railway mounts volumes owned by root. Its container starts this entrypoint as root,
    which changes ownership only for /app/data and the one SQLite database plus its
    journal/WAL sidecars. The process then drops to APP_UID/APP_GID before starting
    Uvicorn. Other files in the mounted volume are never traversed or changed.
    """
    selected = DATABASE_PATH if database_path is None else _validated_database_path(database_path)
    if selected != DATABASE_PATH:
        raise ContainerEntrypointError("The configured database path is not supported.")

    directory = DATA_DIRECTORY
    if directory.is_symlink():
        raise ContainerEntrypointError("The persistent data directory cannot be a symbolic link.")

    try:
        directory.mkdir(parents=True, exist_ok=True, mode=0o750)
        directory_stat = directory.lstat()
    except OSError:
        raise ContainerEntrypointError("The persistent data directory is unavailable.") from None
    if not stat.S_ISDIR(directory_stat.st_mode):
        raise ContainerEntrypointError("The persistent data mount is not a regular directory.")

    if isinstance(effective_uid, bool) or not isinstance(effective_uid, int):
        raise ContainerEntrypointError("The container runtime identity is invalid.")

    if effective_uid == 0:
        owner_change = change_owner or getattr(os, "chown", None)
        mode_change = change_mode or os.chmod
        if not callable(owner_change):
            raise ContainerEntrypointError("The root storage handoff is unavailable.")
        try:
            owner_change(directory, APP_UID, APP_GID)
            mode_change(directory, 0o750)
            for suffix in _SQLITE_SUFFIXES:
                path = Path(str(selected) + suffix)
                if path.is_symlink():
                    raise ContainerEntrypointError(
                        "SQLite database files and sidecars cannot be symbolic links."
                    )
                try:
                    details = path.lstat()
                except FileNotFoundError:
                    continue
                if not stat.S_ISREG(details.st_mode):
                    raise ContainerEntrypointError(
                        "An existing SQLite database file or sidecar is not a regular file."
                    )
                owner_change(path, APP_UID, APP_GID)
                mode_change(path, 0o640)
        except ContainerEntrypointError:
            raise
        except OSError:
            raise ContainerEntrypointError(
                "The persistent SQLite directory could not be handed to the unprivileged runtime."
            ) from None
        return

    if effective_uid != APP_UID:
        raise ContainerEntrypointError("The container must run as the dedicated application identity.")
    try:
        if directory_stat.st_uid != APP_UID or directory_stat.st_gid != APP_GID:
            raise ContainerEntrypointError(
                "The persistent data directory is not owned by the application identity."
            )
        if directory_stat.st_mode & 0o027:
            raise ContainerEntrypointError(
                "The persistent data directory has unsafe group/other write permissions."
            )
        if not os.access(directory, os.W_OK | os.X_OK):
            raise ContainerEntrypointError("The application identity cannot write to persistent storage.")
        for suffix in _SQLITE_SUFFIXES:
            path = Path(str(selected) + suffix)
            if path.is_symlink():
                raise ContainerEntrypointError(
                    "SQLite database files and sidecars cannot be symbolic links."
                )
            try:
                details = path.lstat()
            except FileNotFoundError:
                continue
            if not stat.S_ISREG(details.st_mode):
                raise ContainerEntrypointError(
                    "An existing SQLite database file or sidecar is not a regular file."
                )
            if details.st_uid != APP_UID or details.st_gid != APP_GID or details.st_mode & 0o027:
                raise ContainerEntrypointError(
                    "An existing SQLite database file or sidecar has unsafe ownership or permissions."
                )
    except OSError:
        raise ContainerEntrypointError("The persistent SQLite files cannot be inspected safely.") from None


def drop_privileges(
    *,
    get_effective_uid: Callable[[], int] | None = None,
    get_effective_gid: Callable[[], int] | None = None,
    clear_supplementary_groups: Callable[[list[int]], Any] | None = None,
    set_group_id: Callable[[int], Any] | None = None,
    set_user_id: Callable[[int], Any] | None = None,
) -> None:
    """Drop root and all supplementary groups before application code starts."""
    get_uid = get_effective_uid or getattr(os, "geteuid", None)
    get_gid = get_effective_gid or getattr(os, "getegid", None)
    set_groups = clear_supplementary_groups or getattr(os, "setgroups", None)
    set_gid = set_group_id or getattr(os, "setgid", None)
    set_uid = set_user_id or getattr(os, "setuid", None)
    if not all(callable(item) for item in (get_uid, get_gid, set_groups, set_gid, set_uid)):
        raise ContainerEntrypointError("POSIX privilege separation is not available.")

    current_uid = get_uid()
    if current_uid == 0:
        try:
            set_groups([])
            set_gid(APP_GID)
            set_uid(APP_UID)
        except OSError:
            raise ContainerEntrypointError("The container could not drop root privileges.") from None
    elif current_uid != APP_UID:
        raise ContainerEntrypointError("The container is running as an unexpected user identity.")

    if get_uid() != APP_UID or get_gid() != APP_GID:
        raise ContainerEntrypointError("The application identity could not be verified after privilege drop.")


def _port_from_environment(value: str | None) -> int:
    raw = "8000" if value is None else value
    if not isinstance(raw, str) or not raw.isascii() or not raw.isdecimal():
        raise ContainerEntrypointError("PORT must be an integer between 1 and 65535.")
    port = int(raw)
    if not 1 <= port <= 65535:
        raise ContainerEntrypointError("PORT must be an integer between 1 and 65535.")
    return port


def main() -> None:
    """Prepare persistent SQLite ownership, drop to UID 10001, and exec Uvicorn."""
    if os.name != "posix":
        raise SystemExit("The production container entrypoint requires a POSIX runtime.")

    try:
        prepare_database_storage(
            os.environ.get("DATABASE_PATH", str(DATABASE_PATH)),
            effective_uid=os.geteuid(),
        )
        os.umask(0o027)
        drop_privileges()
        port = _port_from_environment(os.environ.get("PORT"))
    except ContainerEntrypointError as exc:
        print(f"container_startup_error: {exc}", file=sys.stderr)
        raise SystemExit(1) from None

    executable = sys.executable
    arguments = [
        executable,
        "-m",
        "uvicorn",
        "ai_company.api:app",
        "--host",
        "0.0.0.0",
        "--port",
        str(port),
    ]
    os.execv(executable, arguments)


if __name__ == "__main__":
    main()
