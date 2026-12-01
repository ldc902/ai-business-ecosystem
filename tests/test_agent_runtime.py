from __future__ import annotations

import asyncio
import hashlib
import json
import uuid

import pytest

from ai_company.agent_runtime import (
    AgentModelAdapterNotFound,
    AgentModelContractError,
    AgentModelAdapterRegistry,
    AgentModelRequest,
    AgentModelResult,
    MockAgentModelAdapter,
    validate_adapter_result,
)


AGENT_ID = "implementer"
SOURCE_SHA = "a" * 40


def started_run(**overrides):
    contract = {
        "work_item_id": str(uuid.uuid4()),
        "product_id": "demo_product",
        "objective": "Implement a bounded and source-pinned local adapter contract.",
        "acceptance_criteria": [
            "Preserve the exact source commit in the request.",
            "Never perform a provider call in this test.",
        ],
        "path_allowlist": ["docs/README.md", "src/ai_company/agent_runtime.py"],
        "dependencies": [],
        "priority": 70,
        "source_branch": "feature/runtime-contract",
        "source_sha": SOURCE_SHA,
    }
    encoded = json.dumps(
        contract, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    run = {
        "run_id": str(uuid.uuid4()),
        "correlation_id": str(uuid.uuid4()),
        "agent_id": AGENT_ID,
        "agent_role_snapshot": "implementer",
        "provider_snapshot": "mock",
        "model_snapshot": "mock-model",
        "adapter_version_snapshot": "mock-v1",
        "source_branch": "feature/runtime-contract",
        "source_sha": SOURCE_SHA,
        "task_contract": contract,
        "task_contract_sha256": hashlib.sha256(encoded.encode("utf-8")).hexdigest(),
        "status": "running",
    }
    run.update(overrides)
    return run


def test_request_is_created_from_started_run_and_task_contract_is_immutable():
    run = started_run()
    request = AgentModelRequest.from_started_run(run, authenticated_agent_id=AGENT_ID)

    assert request.provider_name == "mock"
    assert request.adapter_version == "mock-v1"
    assert request.source_sha == SOURCE_SHA
    assert request.task_contract["path_allowlist"] == [
        "docs/README.md",
        "src/ai_company/agent_runtime.py",
    ]
    changed = request.task_contract
    changed["objective"] = "Caller mutation must not alter the saved request."
    assert request.task_contract["objective"] == run["task_contract"]["objective"]


def test_request_rejects_unstarted_or_foreign_agent_runs():
    with pytest.raises(AgentModelContractError, match="started running task"):
        AgentModelRequest.from_started_run(
            started_run(status="planned"),
            authenticated_agent_id=AGENT_ID,
        )
    with pytest.raises(AgentModelContractError, match="not assigned"):
        AgentModelRequest.from_started_run(
            started_run(),
            authenticated_agent_id="critic",
        )


def test_request_rejects_tampered_contract_or_source_revision():
    run = started_run()
    run["task_contract"]["objective"] = "A different objective after contract hashing."
    with pytest.raises(AgentModelContractError, match="SHA-256"):
        AgentModelRequest.from_started_run(run, authenticated_agent_id=AGENT_ID)

    run = started_run()
    run["task_contract"]["source_sha"] = "b" * 40
    contract_json = json.dumps(
        run["task_contract"], ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    run["task_contract_sha256"] = hashlib.sha256(contract_json.encode("utf-8")).hexdigest()
    with pytest.raises(AgentModelContractError, match="source does not match"):
        AgentModelRequest.from_started_run(run, authenticated_agent_id=AGENT_ID)


def test_request_rejects_unsafe_path_scope_and_unbounded_token_budget():
    run = started_run()
    run["task_contract"]["path_allowlist"] = ["../secrets.env"]
    contract_json = json.dumps(
        run["task_contract"], ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    run["task_contract_sha256"] = hashlib.sha256(contract_json.encode("utf-8")).hexdigest()
    with pytest.raises(AgentModelContractError, match="path_allowlist"):
        AgentModelRequest.from_started_run(run, authenticated_agent_id=AGENT_ID)

    with pytest.raises(AgentModelContractError, match="max_output_tokens"):
        AgentModelRequest.from_started_run(
            started_run(), authenticated_agent_id=AGENT_ID, max_output_tokens=20_000
        )


def test_registry_resolves_exact_provider_version_and_rejects_duplicates():
    registry = AgentModelAdapterRegistry()
    adapter = MockAgentModelAdapter()
    registry.register(adapter)

    assert registry.resolve("mock", "mock-v1") is adapter
    assert registry.registrations == (("mock", "mock-v1"),)
    with pytest.raises(AgentModelAdapterNotFound):
        registry.resolve("mock", "mock-v2")
    with pytest.raises(AgentModelContractError, match="already registered"):
        registry.register(MockAgentModelAdapter())


def test_mock_adapter_returns_a_simulated_validated_result_without_network_calls():
    request = AgentModelRequest.from_started_run(
        started_run(), authenticated_agent_id=AGENT_ID
    )
    adapter = MockAgentModelAdapter("SIMULATED: no model provider was contacted.")
    result = asyncio.run(adapter.complete(request))

    assert validate_adapter_result(request, result) is result
    assert result.simulated is True
    assert result.provider_name == "mock"
    assert result.model_name == "mock-model"
    assert result.input_tokens == 0
    assert result.output_tokens == 0


def test_result_validation_rejects_provider_mismatch_and_invalid_token_usage():
    request = AgentModelRequest.from_started_run(
        started_run(), authenticated_agent_id=AGENT_ID
    )
    with pytest.raises(AgentModelContractError, match="does not match"):
        validate_adapter_result(
            request,
            AgentModelResult(
                text="unexpected provider",
                provider_name="another",
                model_name="mock-model",
            ),
        )
    with pytest.raises(AgentModelContractError, match="input_tokens"):
        validate_adapter_result(
            request,
            AgentModelResult(
                text="bad usage",
                provider_name="mock",
                model_name="mock-model",
                input_tokens=-1,
            ),
        )



def test_result_validation_enforces_the_run_output_token_limit():
    request = AgentModelRequest.from_started_run(
        started_run(), authenticated_agent_id=AGENT_ID, max_output_tokens=12
    )
    result = AgentModelResult(
        text="too many tokens",
        provider_name="mock",
        model_name="mock-model",
        output_tokens=13,
    )
    with pytest.raises(AgentModelContractError, match="output-token limit"):
        validate_adapter_result(request, result)


def test_registry_rejects_synchronous_adapter_implementations():
    class SynchronousAdapter:
        provider_name = "mock_sync"
        adapter_version = "v1"

        def complete(self, _request):
            return AgentModelResult(
                text="not async",
                provider_name="mock_sync",
                model_name="test",
            )

    with pytest.raises(TypeError, match="async complete"):
        AgentModelAdapterRegistry().register(SynchronousAdapter())
