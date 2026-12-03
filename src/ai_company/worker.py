from __future__ import annotations

import asyncio
import inspect
import re
from contextlib import suppress
from typing import Any, Awaitable, Callable

from .work_queue import LeaseOwnershipError, WorkItem, WorkQueue


_TASK_TYPE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
QueueHandler = Callable[[WorkItem], Awaitable[dict[str, Any]]]


class SafeTaskError(RuntimeError):
    """A handler failure with a validated machine-readable code safe for the queue."""

    def __init__(self, code: str) -> None:
        if not isinstance(code, str) or not _TASK_TYPE.fullmatch(code):
            raise ValueError("SafeTaskError requires a valid lowercase machine code.")
        self.code = code
        super().__init__(code)


class HandlerRegistry:
    """Explicit allowlist of async internal task handlers.

    There is no dynamic import, eval, shell, or URL-to-code resolution. Applications must
    register each task type deliberately. The registry should contain only reversible,
    idempotent internal handlers until a separate governed tool-execution layer exists.
    """

    def __init__(self) -> None:
        self._handlers: dict[str, QueueHandler] = {}

    def register(self, task_type: str, handler: QueueHandler) -> None:
        if not isinstance(task_type, str) or not _TASK_TYPE.fullmatch(task_type):
            raise ValueError("task_type must be a valid lowercase queue task type.")
        if task_type in self._handlers:
            raise ValueError(f"A handler is already registered for '{task_type}'.")
        if not callable(handler) or not inspect.iscoroutinefunction(handler):
            raise TypeError("Queue handlers must be async callables.")
        self._handlers[task_type] = handler

    def get(self, task_type: str) -> QueueHandler | None:
        return self._handlers.get(task_type)

    @property
    def task_types(self) -> tuple[str, ...]:
        return tuple(sorted(self._handlers))


class QueueWorker:
    """Single-process async worker with lease renewal and bounded execution time.

    Instantiate this only inside an explicitly managed worker process. This class does not
    start itself, create a scheduler, or grant handlers permission to perform external writes.
    A cancelled process leaves the lease to expire so another worker can safely reclaim work.
    """

    def __init__(
        self,
        queue: WorkQueue,
        registry: HandlerRegistry,
        worker_id: str,
        *,
        lease_seconds: int = 60,
        heartbeat_interval: float = 15.0,
        poll_interval: float = 2.0,
        task_timeout_seconds: float = 300.0,
        retry_delay_seconds: int = 30,
        task_types: tuple[str, ...] | list[str] | None = None,
    ) -> None:
        if not isinstance(worker_id, str) or not worker_id.strip() or len(worker_id) > 128:
            raise ValueError("worker_id must contain 1-128 characters.")
        if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, int):
            raise ValueError("lease_seconds must be an integer.")
        if not 3 <= lease_seconds <= 3600:
            raise ValueError("lease_seconds must be between 3 and 3600.")
        if not isinstance(heartbeat_interval, (int, float)) or isinstance(heartbeat_interval, bool):
            raise ValueError("heartbeat_interval must be a number.")
        if not 0 < heartbeat_interval <= lease_seconds / 3:
            raise ValueError("heartbeat_interval must be positive and at most one third of the lease.")
        if not isinstance(poll_interval, (int, float)) or isinstance(poll_interval, bool):
            raise ValueError("poll_interval must be a number.")
        if not 0.05 <= poll_interval <= 60:
            raise ValueError("poll_interval must be between 0.05 and 60 seconds.")
        if not isinstance(task_timeout_seconds, (int, float)) or isinstance(task_timeout_seconds, bool):
            raise ValueError("task_timeout_seconds must be a number.")
        if not 0.05 <= task_timeout_seconds <= 86_400:
            raise ValueError("task_timeout_seconds must be between 0.05 and 86400 seconds.")
        if isinstance(retry_delay_seconds, bool) or not isinstance(retry_delay_seconds, int):
            raise ValueError("retry_delay_seconds must be an integer.")
        if not 0 <= retry_delay_seconds <= 86_400:
            raise ValueError("retry_delay_seconds must be between 0 and 86400.")

        self.queue = queue
        self.registry = registry
        self.worker_id = worker_id.strip()
        self.lease_seconds = lease_seconds
        self.heartbeat_interval = float(heartbeat_interval)
        self.poll_interval = float(poll_interval)
        self.task_timeout_seconds = float(task_timeout_seconds)
        self.retry_delay_seconds = retry_delay_seconds
        registered_types = set(registry.task_types)
        if task_types is None:
            self.task_types = registry.task_types
        else:
            if isinstance(task_types, (str, bytes)):
                raise ValueError("task_types must be a sequence of registered task types.")
            requested = tuple(task_types)
            if any(not isinstance(name, str) for name in requested):
                raise ValueError("task_types must contain registered task type names.")
            selected = tuple(dict.fromkeys(requested))
            if not selected or any(name not in registered_types for name in selected):
                raise ValueError("task_types must select one or more registered task types.")
            self.task_types = tuple(sorted(selected))

    async def _invoke_with_heartbeat(
        self,
        handler: QueueHandler,
        item: WorkItem,
    ) -> dict[str, Any]:
        handler_task = asyncio.create_task(handler(item))
        try:
            while True:
                done, _ = await asyncio.wait(
                    {handler_task},
                    timeout=self.heartbeat_interval,
                )
                if handler_task in done:
                    return await handler_task
                # A lease loss cancels in-flight local work. The old worker cannot commit.
                self.queue.renew_lease(
                    item.id,
                    self.worker_id,
                    lease_seconds=self.lease_seconds,
                )
        except BaseException:
            handler_task.cancel()
            with suppress(BaseException):
                await handler_task
            raise

    def _fail_if_current(self, item: WorkItem, error_code: str) -> WorkItem | None:
        try:
            return self.queue.fail(
                item.id,
                self.worker_id,
                error_code,
                retry_delay_seconds=self.retry_delay_seconds,
            )
        except LeaseOwnershipError:
            # Another worker owns this task now, or the lease already expired.
            return self.queue.get(item.id)

    async def run_once(self) -> WorkItem | None:
        """Claim and process one task; return None when no task is ready."""
        item = self.queue.claim_next(
            self.worker_id,
            lease_seconds=self.lease_seconds,
            task_types=self.task_types,
        )
        if item is None:
            return None

        handler = self.registry.get(item.task_type)
        if handler is None:
            return self._fail_if_current(item, "handler_not_registered")

        try:
            result = await asyncio.wait_for(
                self._invoke_with_heartbeat(handler, item),
                timeout=self.task_timeout_seconds,
            )
        except asyncio.CancelledError:
            # Leave the lease to expire; a restart can reclaim the item.
            raise
        except asyncio.TimeoutError:
            return self._fail_if_current(item, "task_timeout")
        except LeaseOwnershipError:
            # Lease was lost while the handler was running. It must not commit.
            return self.queue.get(item.id)
        except SafeTaskError as exc:
            return self._fail_if_current(item, exc.code)
        except Exception:
            # Persist a safe machine code, never arbitrary exception text or secrets.
            return self._fail_if_current(item, "handler_error")

        try:
            return self.queue.complete(item.id, self.worker_id, result)
        except LeaseOwnershipError:
            return self.queue.get(item.id)

    async def run_forever(self, stop_event: asyncio.Event) -> None:
        """Poll until an external supervisor requests a graceful stop.

        The stop event prevents new claims. A task already in progress is allowed to finish
        within its configured timeout. Cancelling the worker coroutine leaves its lease to
        expire, rather than marking uncertain work as complete.
        """
        if not isinstance(stop_event, asyncio.Event):
            raise TypeError("stop_event must be an asyncio.Event.")
        while not stop_event.is_set():
            result = await self.run_once()
            if result is None:
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=self.poll_interval)
                except asyncio.TimeoutError:
                    pass
