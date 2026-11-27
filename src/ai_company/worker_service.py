from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import signal
import sys
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Sequence

from .research import PublicResearchFetcher, PublicSourceFetchHandler
from .worker import HandlerRegistry, QueueWorker
from .work_queue import WorkItem, WorkQueue


LOGGER = logging.getLogger("ai_company.worker_service")
_MAX_WORKERS = 4


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class WorkerServiceHealth:
    state: str
    started_at: str | None
    last_heartbeat_at: str | None
    last_poll_at: str | None
    last_task_completed_at: str | None
    worker_error_count: int
    last_error_type: str | None


class WorkerService:
    """Supervise a bounded set of allowlisted queue workers in one process.

    The service is intentionally single-node and local-first. It emits structured health
    events to stdout for a future process supervisor. It does not start itself, install a
    scheduler, access model providers, or expose external-write tools.
    """

    def __init__(
        self,
        database_path: str,
        *,
        worker_count: int = 1,
        lease_seconds: int = 30,
        heartbeat_interval: float = 5.0,
        poll_interval: float = 1.0,
        task_timeout_seconds: float = 120.0,
        health_interval: float = 30.0,
    ) -> None:
        if isinstance(worker_count, bool) or not isinstance(worker_count, int):
            raise ValueError("worker_count must be an integer.")
        if not 1 <= worker_count <= _MAX_WORKERS:
            raise ValueError(f"worker_count must be between 1 and {_MAX_WORKERS}.")
        if isinstance(health_interval, bool) or not isinstance(health_interval, (int, float)):
            raise ValueError("health_interval must be a number.")
        if not 1.0 <= health_interval <= 3600.0:
            raise ValueError("health_interval must be between 1 and 3600 seconds.")

        self.queue = WorkQueue(database_path)
        self.registry = HandlerRegistry()
        self.registry.register("system_health_report", self._system_health_report)
        configured_domains = [
            domain.strip()
            for domain in os.getenv("PUBLIC_RESEARCH_ALLOWED_DOMAINS", "").split(",")
            if domain.strip()
        ]
        if configured_domains:
            fetcher = PublicResearchFetcher(configured_domains)
            self.registry.register(
                "fetch_public_source",
                PublicSourceFetchHandler(fetcher),
            )
        self.health_interval = float(health_interval)
        self.health = WorkerServiceHealth(
            state="starting",
            started_at=None,
            last_heartbeat_at=None,
            last_poll_at=None,
            last_task_completed_at=None,
            worker_error_count=0,
            last_error_type=None,
        )
        self._workers = [
            QueueWorker(
                self.queue,
                self.registry,
                worker_id=f"worker-{uuid.uuid4().hex}",
                lease_seconds=lease_seconds,
                heartbeat_interval=heartbeat_interval,
                poll_interval=poll_interval,
                task_timeout_seconds=task_timeout_seconds,
            )
            for _ in range(worker_count)
        ]

    @property
    def worker_count(self) -> int:
        return len(self._workers)

    def health_snapshot(self) -> dict[str, Any]:
        """Return only aggregate queue and service metadata; never serialize task payloads."""
        return {
            **asdict(self.health),
            "worker_count": self.worker_count,
            "registered_task_types": list(self.registry.task_types),
            "queue": self.queue.status_counts(),
        }

    def enqueue_health_report(self, idempotency_key: str) -> WorkItem:
        """Queue an internal diagnostic report without triggering any network operation."""
        return self.queue.enqueue(
            "system_health_report",
            {},
            idempotency_key=idempotency_key,
            max_attempts=1,
        )

    async def _system_health_report(self, item: WorkItem) -> dict[str, Any]:
        if item.payload:
            raise ValueError("system_health_report does not accept a payload.")
        snapshot = self.health_snapshot()
        snapshot["report_generated_at"] = _utc_now()
        return snapshot

    def _emit_health(self, event: str) -> None:
        self.health.last_heartbeat_at = _utc_now()
        LOGGER.info(
            "%s",
            json.dumps(
                {"event": event, **self.health_snapshot()},
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ),
        )

    async def run_once(self) -> list[WorkItem | None]:
        """Poll each registered worker once; unsupported task types remain pending."""
        if self.health.state == "starting":
            self.health.state = "ready"
            self.health.started_at = _utc_now()
        self.health.last_poll_at = _utc_now()
        results = await asyncio.gather(*(worker.run_once() for worker in self._workers))
        for item in results:
            if item is not None and item.status == "succeeded":
                self.health.last_task_completed_at = _utc_now()
        self._emit_health("worker_poll_completed")
        return results

    async def _worker_loop(self, index: int, stop_event: asyncio.Event) -> None:
        worker = self._workers[index]
        while not stop_event.is_set():
            self.health.last_poll_at = _utc_now()
            item = await worker.run_once()
            if item is not None and item.status == "succeeded":
                self.health.last_task_completed_at = _utc_now()
            if item is None:
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=worker.poll_interval)
                except asyncio.TimeoutError:
                    pass

    async def _health_loop(self, stop_event: asyncio.Event) -> None:
        while not stop_event.is_set():
            self._emit_health("worker_service_heartbeat")
            try:
                await asyncio.wait_for(
                    stop_event.wait(),
                    timeout=self.health_interval,
                )
            except asyncio.TimeoutError:
                pass

    async def run_forever(self, stop_event: asyncio.Event) -> None:
        """Run until the supervisor requests shutdown; allow in-flight tasks to finish."""
        if not isinstance(stop_event, asyncio.Event):
            raise TypeError("stop_event must be an asyncio.Event.")
        # Fail fast on an unreadable database before declaring readiness.
        self.queue.status_counts()
        self.health.state = "ready"
        self.health.started_at = _utc_now()
        self._emit_health("worker_service_started")

        tasks = [
            asyncio.create_task(self._worker_loop(index, stop_event))
            for index in range(self.worker_count)
        ]
        heartbeat = asyncio.create_task(self._health_loop(stop_event))
        try:
            await asyncio.gather(*tasks, heartbeat)
        finally:
            self.health.state = "stopping"
            stop_event.set()
            for task in tasks:
                if not task.done():
                    task.cancel()
            if not heartbeat.done():
                heartbeat.cancel()
            await asyncio.gather(*tasks, heartbeat, return_exceptions=True)
            self.health.state = "stopped"
            self._emit_health("worker_service_stopped")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run the local AI Business Ecosystem queue worker service."
    )
    parser.add_argument(
        "--database",
        default=os.getenv("DATABASE_PATH", "./data/ai_company.sqlite3"),
        help="SQLite queue database path (defaults to DATABASE_PATH).",
    )
    parser.add_argument("--workers", type=int, default=1, help="Worker count (1-4).")
    parser.add_argument("--lease-seconds", type=int, default=30, help="Worker lease (3-3600).")
    parser.add_argument("--heartbeat-interval", type=float, default=5.0)
    parser.add_argument("--poll-interval", type=float, default=1.0)
    parser.add_argument("--task-timeout-seconds", type=float, default=120.0)
    parser.add_argument("--health-interval", type=float, default=30.0)
    parser.add_argument(
        "--once",
        action="store_true",
        help="Poll each worker once and exit; useful for smoke tests and supervised invocations.",
    )
    return parser


def _request_stop(loop: asyncio.AbstractEventLoop, event: asyncio.Event) -> None:
    loop.call_soon_threadsafe(event.set)


async def _run_service(args: argparse.Namespace) -> int:
    service = WorkerService(
        args.database,
        worker_count=args.workers,
        lease_seconds=args.lease_seconds,
        heartbeat_interval=args.heartbeat_interval,
        poll_interval=args.poll_interval,
        task_timeout_seconds=args.task_timeout_seconds,
        health_interval=args.health_interval,
    )
    if args.once:
        results = await service.run_once()
        print(
            json.dumps(
                {
                    "event": "worker_service_once_finished",
                    "results": [
                        {"status": item.status, "error_code": item.error_code}
                        if item is not None
                        else None
                        for item in results
                    ],
                    **service.health_snapshot(),
                },
                ensure_ascii=False,
                sort_keys=True,
            )
        )
        return 0

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    original_handlers: dict[int, Any] = {}
    handled_signals = [signal.SIGINT]
    if hasattr(signal, "SIGTERM"):
        handled_signals.append(signal.SIGTERM)
    for signum in handled_signals:
        try:
            original_handlers[signum] = signal.getsignal(signum)
            signal.signal(
                signum,
                lambda _signum, _frame, loop=loop, event=stop_event: _request_stop(loop, event),
            )
        except (ValueError, OSError, RuntimeError):
            # Embedded/test environments may not allow process-wide signal installation.
            original_handlers.pop(signum, None)

    try:
        await service.run_forever(stop_event)
    finally:
        for signum, handler in original_handlers.items():
            signal.signal(signum, handler)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        return asyncio.run(_run_service(args))
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        # Do not log arbitrary exception messages; they may contain secrets or request data.
        LOGGER.error(
            "%s",
            json.dumps(
                {"event": "worker_service_failed", "error_type": type(exc).__name__},
                sort_keys=True,
            ),
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
