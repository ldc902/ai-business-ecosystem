from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, Awaitable, Callable


class AgentRuntimeWorkerError(RuntimeError):
    """A bounded local-agent worker configuration or poll failed safely."""


@dataclass(frozen=True, slots=True)
class AgentRuntimeWorkerSummary:
    """Small operational summary without task bodies, credentials or model output."""

    tasks_processed: int
    idle_polls: int
    outcomes: tuple[dict[str, Any], ...]
    simulated_only: bool = True
    provider_dispatch_enabled: bool = False
    execution_enabled: bool = False


class LocalMockAgentWorker:
    """Run a bounded number of local tasks against a loopback API.

    This class does not create an HTTP client or persist credentials. The supplied runtime
    client remains responsible for loopback enforcement and credential-scoped API access.
    The worker exits after max_tasks tasks or max_idle_polls consecutive empty inbox checks;
    it is not an unbounded daemon or a production service supervisor.
    """

    def __init__(
        self,
        runtime_client: Any,
        *,
        max_tasks: int = 1,
        max_idle_polls: int = 3,
        poll_interval_seconds: float = 2.0,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        if runtime_client is None or not callable(getattr(runtime_client, "process_once", None)):
            raise TypeError("runtime_client must provide an async process_once() method.")
        if not asyncio.iscoroutinefunction(runtime_client.process_once):
            raise TypeError("runtime_client.process_once() must be asynchronous.")
        if isinstance(max_tasks, bool) or not isinstance(max_tasks, int) or not 1 <= max_tasks <= 100:
            raise ValueError("max_tasks must be an integer between 1 and 100.")
        if (
            isinstance(max_idle_polls, bool)
            or not isinstance(max_idle_polls, int)
            or not 1 <= max_idle_polls <= 60
        ):
            raise ValueError("max_idle_polls must be an integer between 1 and 60.")
        if (
            isinstance(poll_interval_seconds, bool)
            or not isinstance(poll_interval_seconds, (int, float))
            or not 0.1 <= poll_interval_seconds <= 30
        ):
            raise ValueError("poll_interval_seconds must be between 0.1 and 30 seconds.")
        if not callable(sleep):
            raise TypeError("sleep must be callable.")

        self.runtime_client = runtime_client
        self.max_tasks = max_tasks
        self.max_idle_polls = max_idle_polls
        self.poll_interval_seconds = float(poll_interval_seconds)
        self._sleep = sleep

    async def run(self) -> AgentRuntimeWorkerSummary:
        outcomes: list[dict[str, Any]] = []
        idle_polls = 0

        while len(outcomes) < self.max_tasks and idle_polls < self.max_idle_polls:
            outcome = await self.runtime_client.process_once()
            if outcome is None:
                idle_polls += 1
                if idle_polls < self.max_idle_polls and len(outcomes) < self.max_tasks:
                    await self._sleep(self.poll_interval_seconds)
                continue

            if not isinstance(outcome, dict):
                raise AgentRuntimeWorkerError("Runtime returned an invalid task outcome.")
            run_id = outcome.get("run_id")
            status = outcome.get("status")
            if (
                not isinstance(run_id, str)
                or not run_id
                or status != "awaiting_review"
                or not isinstance(outcome.get("simulated"), bool)
                or not isinstance(outcome.get("provider_dispatch_enabled"), bool)
                or (outcome.get("simulated") is True and outcome.get("provider_dispatch_enabled") is True)
                or outcome.get("execution_enabled") is not False
            ):
                raise AgentRuntimeWorkerError(
                    "Runtime outcome did not satisfy the mock-only review-handoff contract."
                )
            message_id = outcome.get("message_id")
            if message_id is not None and not isinstance(message_id, str):
                raise AgentRuntimeWorkerError("Runtime returned an invalid result message identifier.")
            outcomes.append(
                {
                    "run_id": run_id,
                    "status": status,
                    "message_id": message_id,
                    "simulated": outcome["simulated"],
                    "provider_dispatch_enabled": outcome["provider_dispatch_enabled"],
                    "resumed": outcome.get("resumed") is True,
                }
            )
            idle_polls = 0

        return AgentRuntimeWorkerSummary(
            tasks_processed=len(outcomes),
            idle_polls=idle_polls,
            outcomes=tuple(outcomes),
            simulated_only=all(item["simulated"] for item in outcomes),
            provider_dispatch_enabled=any(
                item["provider_dispatch_enabled"] for item in outcomes
            ),
        )
