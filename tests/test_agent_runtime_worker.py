from __future__ import annotations

import asyncio

import pytest

from ai_company.agent_runtime_worker import (
    AgentRuntimeWorkerError,
    LocalMockAgentWorker,
)


def outcome(run_id="run-1", **overrides):
    value = {
        "run_id": run_id,
        "status": "awaiting_review",
        "message_id": "message-1",
        "resumed": False,
        "simulated": True,
        "provider_dispatch_enabled": False,
        "execution_enabled": False,
    }
    value.update(overrides)
    return value


class FakeRuntime:
    def __init__(self, values):
        self.values = list(values)
        self.calls = 0

    async def process_once(self):
        self.calls += 1
        if self.values:
            return self.values.pop(0)
        return None


def test_worker_processes_only_its_configured_task_limit():
    runtime = FakeRuntime([outcome("run-1"), outcome("run-2"), outcome("run-3")])
    worker = LocalMockAgentWorker(runtime, max_tasks=2)

    summary = asyncio.run(worker.run())

    assert summary.tasks_processed == 2
    assert [item["run_id"] for item in summary.outcomes] == ["run-1", "run-2"]
    assert runtime.calls == 2
    assert summary.simulated_only is True
    assert summary.provider_dispatch_enabled is False
    assert summary.execution_enabled is False


def test_worker_exits_after_bounded_consecutive_idle_polls():
    runtime = FakeRuntime([])
    sleeps = []

    async def fake_sleep(seconds):
        sleeps.append(seconds)

    worker = LocalMockAgentWorker(
        runtime,
        max_tasks=5,
        max_idle_polls=3,
        poll_interval_seconds=0.25,
        sleep=fake_sleep,
    )

    summary = asyncio.run(worker.run())

    assert summary.tasks_processed == 0
    assert summary.idle_polls == 3
    assert runtime.calls == 3
    assert sleeps == [0.25, 0.25]


def test_new_task_resets_the_consecutive_idle_counter():
    runtime = FakeRuntime([None, outcome("run-1"), None, None, None])
    sleeps = []

    async def fake_sleep(seconds):
        sleeps.append(seconds)

    worker = LocalMockAgentWorker(
        runtime,
        max_tasks=2,
        max_idle_polls=3,
        sleep=fake_sleep,
    )

    summary = asyncio.run(worker.run())

    assert summary.tasks_processed == 1
    assert summary.idle_polls == 3
    assert runtime.calls == 5
    assert len(sleeps) == 3


@pytest.mark.parametrize(
    "bad_outcome",
    [
        outcome(status="running"),
        outcome(simulated="false"),
        outcome(provider_dispatch_enabled=True),
        outcome(execution_enabled=True),
        outcome(run_id=""),
        outcome(message_id=123),
    ],
)
def test_worker_rejects_any_non_mock_or_non_review_handoff(bad_outcome):
    runtime = FakeRuntime([bad_outcome])
    worker = LocalMockAgentWorker(runtime)

    with pytest.raises(AgentRuntimeWorkerError):
        asyncio.run(worker.run())


@pytest.mark.parametrize(
    "kwargs",
    [
        {"max_tasks": 0},
        {"max_tasks": 101},
        {"max_idle_polls": 0},
        {"max_idle_polls": 61},
        {"poll_interval_seconds": 0},
        {"poll_interval_seconds": 31},
    ],
)
def test_worker_rejects_unbounded_or_invalid_settings(kwargs):
    with pytest.raises(ValueError):
        LocalMockAgentWorker(FakeRuntime([]), **kwargs)


def test_worker_rejects_sync_runtime_method():
    class SyncRuntime:
        def process_once(self):
            return None

    with pytest.raises(TypeError, match="asynchronous"):
        LocalMockAgentWorker(SyncRuntime())



def test_bounded_worker_reports_provider_dispatch_without_enabling_code_execution():
    import asyncio

    from ai_company.agent_runtime_worker import LocalMockAgentWorker

    class Runtime:
        def __init__(self):
            self.calls = 0

        async def process_once(self):
            self.calls += 1
            if self.calls == 1:
                return {
                    "run_id": "2a3f8f79-3d17-4c4b-9d9c-7b1d4d9e5a21",
                    "status": "awaiting_review",
                    "message_id": "message-openai-1",
                    "simulated": False,
                    "provider_dispatch_enabled": True,
                    "execution_enabled": False,
                    "resumed": False,
                }
            return None

    summary = asyncio.run(
        LocalMockAgentWorker(
            Runtime(),
            max_tasks=1,
            max_idle_polls=1,
            poll_interval_seconds=0.1,
        ).run()
    )
    assert summary.tasks_processed == 1
    assert summary.simulated_only is False
    assert summary.provider_dispatch_enabled is True
    assert summary.execution_enabled is False
