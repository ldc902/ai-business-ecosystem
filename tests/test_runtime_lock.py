from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from pathlib import Path

import pytest

from ai_company.runtime_lock import (
    DatabaseProcessLock,
    RuntimeAlreadyRunningError,
)


def _attempt_lock_in_child(database_path: str) -> subprocess.CompletedProcess[str]:
    source_root = Path(__file__).resolve().parents[1] / "src"
    environment = os.environ.copy()
    existing_pythonpath = environment.get("PYTHONPATH", "")
    environment["PYTHONPATH"] = os.pathsep.join(
        value for value in (str(source_root), existing_pythonpath) if value
    )
    script = """
import sys
from ai_company.runtime_lock import DatabaseProcessLock, RuntimeAlreadyRunningError

lock = DatabaseProcessLock(sys.argv[1])
try:
    lock.acquire()
except RuntimeAlreadyRunningError:
    raise SystemExit(23)
else:
    lock.release()
"""
    return subprocess.run(
        [sys.executable, "-c", script, database_path],
        capture_output=True,
        check=False,
        env=environment,
        text=True,
        timeout=10,
    )


def test_database_process_lock_excludes_another_process_and_releases(tmp_path):
    database_path = str(tmp_path / "ecosystem.sqlite3")
    lock = DatabaseProcessLock(database_path)

    lock.acquire()
    try:
        blocked = _attempt_lock_in_child(database_path)
        assert blocked.returncode == 23, blocked.stderr
    finally:
        lock.release()

    available = _attempt_lock_in_child(database_path)
    assert available.returncode == 0, available.stderr


def test_database_process_lock_context_releases_after_exception(tmp_path):
    lock = DatabaseProcessLock(str(tmp_path / "ecosystem.sqlite3"))

    with pytest.raises(RuntimeError, match="test cleanup"):
        with lock:
            assert lock.acquired
            raise RuntimeError("test cleanup")

    assert not lock.acquired
    available = _attempt_lock_in_child(str(tmp_path / "ecosystem.sqlite3"))
    assert available.returncode == 0, available.stderr


def test_worker_service_rejects_a_second_runtime_for_the_same_database(tmp_path):
    from ai_company.worker_service import WorkerService

    database_path = str(tmp_path / "ecosystem.sqlite3")
    first = WorkerService(database_path)
    second = WorkerService(database_path)

    async def scenario():
        stop_event = asyncio.Event()
        first_task = asyncio.create_task(first.run_forever(stop_event))
        await asyncio.sleep(0)

        with pytest.raises(RuntimeAlreadyRunningError):
            await second.run_once()

        stop_event.set()
        await asyncio.wait_for(first_task, timeout=10)

        # A clean shutdown releases the lock so an intentional restart can proceed.
        await second.run_once()

    try:
        asyncio.run(scenario())
    finally:
        asyncio.run(first.close())
        asyncio.run(second.close())
