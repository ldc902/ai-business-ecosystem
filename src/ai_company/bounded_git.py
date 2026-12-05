from __future__ import annotations

import os
import subprocess
import threading
from pathlib import Path


class BoundedGitCommandError(RuntimeError):
    """A bounded Git subprocess could not be completed safely."""


class GitOutputLimitError(BoundedGitCommandError):
    """A Git subprocess produced more stdout than the caller permits."""


class GitCommandTimeoutError(BoundedGitCommandError):
    """A Git subprocess exceeded its assigned time budget."""


def isolated_git_environment() -> dict[str, str]:
    """Return a Git environment that cannot redirect or lazily fetch pinned objects."""
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.upper().startswith("GIT_")
    }
    environment.update(
        {
            "GIT_NO_REPLACE_OBJECTS": "1",
            "GIT_NO_LAZY_FETCH": "1",
            "GIT_OPTIONAL_LOCKS": "0",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
        }
    )
    return environment


def run_bounded_git(
    root: Path,
    args: tuple[str, ...],
    *,
    max_output: int,
    timeout: float = 5.0,
) -> bytes:
    """Run Git with a strict stdout capture cap and a bounded wall-clock time.

    Stdout is drained in a dedicated thread. At most max_output + 1 bytes are
    retained, and the child is terminated as soon as the extra byte is observed.
    """
    if timeout <= 0:
        raise GitCommandTimeoutError

    environment = isolated_git_environment()

    try:
        process = subprocess.Popen(
            ["git", "-C", str(root), *args],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            shell=False,
            bufsize=0,
            env=environment,
        )
    except (OSError, subprocess.SubprocessError):
        raise BoundedGitCommandError from None

    if process.stdout is None:
        try:
            process.kill()
            process.wait()
        except OSError:
            pass
        raise BoundedGitCommandError

    chunks: list[bytes] = []
    output_size = 0
    output_exceeded = threading.Event()
    output_read_failed = threading.Event()

    def drain_stdout() -> None:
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

    reader = threading.Thread(target=drain_stdout, daemon=True)
    reader.start()
    timed_out = False
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            process.kill()
        except OSError:
            pass
        process.wait()

    reader.join(timeout=min(1.0, timeout))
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
        reader.join(timeout=min(1.0, timeout))
    else:
        # Close the pipe after the drain thread has finished on the normal path.
        try:
            process.stdout.close()
        except (OSError, ValueError):
            output_read_failed.set()

    if timed_out:
        raise GitCommandTimeoutError
    if reader.is_alive():
        raise BoundedGitCommandError
    if output_exceeded.is_set():
        raise GitOutputLimitError
    if output_read_failed.is_set() or process.returncode != 0:
        raise BoundedGitCommandError
    return b"".join(chunks)
