from __future__ import annotations

import errno
import os
from pathlib import Path
from typing import BinaryIO


class RuntimeLockError(RuntimeError):
    """The process could not establish exclusive ownership of a runtime database."""


class RuntimeAlreadyRunningError(RuntimeLockError):
    """Another process already owns the runtime lock for this database."""


class DatabaseProcessLock:
    """Cross-platform advisory process lock scoped to one SQLite database.

    The lock file is intentionally persistent: deleting a lock file while a process owns
    its inode can let a second process lock a different inode. The OS releases the lock
    automatically when the owning process exits or closes its descriptor.
    """

    def __init__(self, database_path: str | os.PathLike[str]) -> None:
        if not isinstance(database_path, (str, os.PathLike)) or not str(database_path).strip():
            raise ValueError("database_path must be a non-empty path.")
        database = Path(database_path).expanduser().resolve()
        self.path = database.with_name(database.name + ".worker.lock")
        self._handle: BinaryIO | None = None

    @property
    def acquired(self) -> bool:
        return self._handle is not None

    def acquire(self) -> None:
        if self._handle is not None:
            raise RuntimeLockError("This lock instance already owns the runtime lock.")

        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            descriptor = os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600)
            handle = os.fdopen(descriptor, "r+b")
        except OSError as exc:
            raise RuntimeLockError("Unable to create the database runtime lock.") from exc

        try:
            # Windows byte-range locking requires the locked byte to exist.
            handle.seek(0, os.SEEK_END)
            if handle.tell() == 0:
                handle.write(b"\0")
                handle.flush()
            handle.seek(0)

            if os.name == "nt":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            handle.close()
            contention_codes = {
                errno.EACCES,
                errno.EAGAIN,
                getattr(errno, "EDEADLK", errno.EAGAIN),
                getattr(errno, "EWOULDBLOCK", errno.EAGAIN),
            }
            if exc.errno in contention_codes or getattr(exc, "winerror", None) in {33, 36}:
                raise RuntimeAlreadyRunningError(
                    "Another worker process already owns this database runtime."
                ) from None
            raise RuntimeLockError("Unable to acquire the database runtime lock.") from exc
        except Exception:
            handle.close()
            raise

        self._handle = handle

    def release(self) -> None:
        handle, self._handle = self._handle, None
        if handle is not None:
            # Closing the descriptor releases flock/msvcrt ownership even during shutdown.
            handle.close()

    def __enter__(self) -> DatabaseProcessLock:
        self.acquire()
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.release()
