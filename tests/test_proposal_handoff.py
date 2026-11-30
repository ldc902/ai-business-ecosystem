from __future__ import annotations

import hashlib

import pytest

from ai_company.development.contracts import DevelopmentTask
from ai_company.development.orchestrator import (
    DevelopmentOrchestrator,
    DevelopmentTaskResult,
    ProposedChange,
)
from ai_company.development.proposal_handoff import (
    DevelopmentProposalHandoff,
    DevelopmentProposalHandoffError,
)
from ai_company.llm.spend import SpendGuardedProvider
from ai_company.portfolio_registry import PortfolioRegistry
from ai_company.proposal_artifacts import ProposalArtifactStore


SOURCE_SHA = "b" * 40
OBJECTIVE = "Create a deterministic module through a no-provider proposal handoff."
CRITERIA = ("The proposed file content is persisted exactly.",)
ALLOWED_PATHS = ("src/app/*.py",)


class NoCallProvider:
    provider_name = "openai"
    configured_model = "unit-test-model"

    def __init__(self):
        self.calls = 0

    async def generate(self, _request):
        self.calls += 1
        raise AssertionError("preview/handoff must never call the provider")

    async def close(self):
        return None


class UnusedGate:
    def reserve(self, *_args, **_kwargs):
        raise AssertionError("no provider reservation is permitted")

    def authorize(self, *_args, **_kwargs):
        raise AssertionError("no provider data-sharing authorization is permitted")


class UnusedSharingGate:
    def authorize(self, *_args, **_kwargs):
        raise AssertionError("no provider data-sharing authorization is permitted")


def setup_handoff(tmp_path):
    database = str(tmp_path / "handoff.sqlite3")
    registry = PortfolioRegistry(database)
    product = registry.register_product(
        product_id="handoff_product",
        name="Handoff Product",
        description="Synthetic test product.",
        repository_url="https://github.com/example/handoff-product",
        branch="main",
        lifecycle_status="development",
        base_sha="a" * 40,
        head_sha=SOURCE_SHA,
        actor="test_operator",
    )
    work = registry.create_work_item(
        product_id=product["product_id"],
        objective=OBJECTIVE,
        acceptance_criteria=list(CRITERIA),
        path_allowlist=list(ALLOWED_PATHS),
        idempotency_key="handoff:work-item",
        actor="test_operator",
    )
    work = registry.transition_work_item(
        work["work_item_id"],
        new_status="queued",
        actor="test_operator",
        reason="Queue synthetic proposal handoff test.",
    )
    work = registry.transition_work_item(
        work["work_item_id"],
        new_status="planning",
        actor="test_operator",
        reason="Begin synthetic proposal handoff test.",
    )
    task = DevelopmentTask(
        task_id="handoff_task",
        role="implementer",
        objective=OBJECTIVE,
        acceptance_criteria=CRITERIA,
        allowed_paths=ALLOWED_PATHS,
    )
    provider = NoCallProvider()
    guarded = SpendGuardedProvider(provider, UnusedGate(), UnusedSharingGate())
    orchestrator = DevelopmentOrchestrator({"implementer": guarded})
    store = ProposalArtifactStore(database)
    return database, work, task, provider, DevelopmentProposalHandoff(orchestrator, store), store


def synthetic_result(task, *, summary="One bounded local proposal.", changes=None, **overrides):
    text = "LOCAL_VALUE = 42\n"
    change = ProposedChange(
        path="src/app/local_value.py",
        operation="create",
        content=text,
        content_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
    )
    fields = {
        "task_id": task.task_id,
        "role": task.role,
        "status": "succeeded",
        "summary": summary,
        "changes": (change,) if changes is None else changes,
        "guarded_call_attempted": False,
        "provider": None,
        "model": None,
        "input_tokens": 0,
        "output_tokens": 0,
    }
    fields.update(overrides)
    return DevelopmentTaskResult(**fields)


def test_synthetic_handoff_persists_preview_bound_proposal_without_provider_call(tmp_path):
    database, work, task, provider, handoff, store = setup_handoff(tmp_path)
    result = synthetic_result(task)
    metadata = handoff.store_synthetic_result(
        plan_id="handoff_plan",
        work_item_id=work["work_item_id"],
        source_branch="main",
        source_sha=SOURCE_SHA,
        task=task,
        result=result,
        actor="configured-owner",
        idempotency_key="handoff:synthetic-result",
    )

    assert metadata["provider"] == "local"
    assert metadata["model"] == "synthetic"
    assert metadata["adapter_version"] == "synthetic-no-provider-v1"
    assert metadata["source_sha"] == SOURCE_SHA
    assert metadata["task_fingerprint"]
    assert metadata["prompt_sha256"]
    assert metadata["prompt_bytes"] > 0
    assert provider.calls == 0
    assert store._load_content_for_validation(metadata["proposal_id"])[0]["content"] == "LOCAL_VALUE = 42\n"


def test_synthetic_handoff_rejects_live_provider_results_and_usage(tmp_path):
    _database, work, task, provider, handoff, _store = setup_handoff(tmp_path)
    result = synthetic_result(task, guarded_call_attempted=True)
    with pytest.raises(DevelopmentProposalHandoffError, match="guarded provider call"):
        handoff.store_synthetic_result(
            plan_id="handoff_plan",
            work_item_id=work["work_item_id"],
            source_branch="main",
            source_sha=SOURCE_SHA,
            task=task,
            result=result,
            actor="configured-owner",
            idempotency_key="handoff:live-result",
        )

    usage_result = synthetic_result(task, input_tokens=50)
    with pytest.raises(DevelopmentProposalHandoffError, match="token usage"):
        handoff.store_synthetic_result(
            plan_id="handoff_plan",
            work_item_id=work["work_item_id"],
            source_branch="main",
            source_sha=SOURCE_SHA,
            task=task,
            result=usage_result,
            actor="configured-owner",
            idempotency_key="handoff:usage-result",
        )
    assert provider.calls == 0


def test_synthetic_handoff_recomputes_prompt_and_rejects_wrong_task_or_failed_result(tmp_path):
    _database, work, task, provider, handoff, _store = setup_handoff(tmp_path)
    with pytest.raises(DevelopmentProposalHandoffError, match="validated DevelopmentTask"):
        handoff.store_synthetic_result(
            plan_id="handoff_plan",
            work_item_id=work["work_item_id"],
            source_branch="main",
            source_sha=SOURCE_SHA,
            task=None,
            result=synthetic_result(task),
            actor="configured-owner",
            idempotency_key="handoff:invalid-task-type",
        )

    wrong_task = DevelopmentTask(
        task_id="different_task",
        role="implementer",
        objective=OBJECTIVE,
        acceptance_criteria=CRITERIA,
        allowed_paths=ALLOWED_PATHS,
    )
    with pytest.raises(DevelopmentProposalHandoffError, match="task identity"):
        handoff.store_synthetic_result(
            plan_id="handoff_plan",
            work_item_id=work["work_item_id"],
            source_branch="main",
            source_sha=SOURCE_SHA,
            task=task,
            result=synthetic_result(wrong_task),
            actor="configured-owner",
            idempotency_key="handoff:wrong-task",
        )

    with pytest.raises(DevelopmentProposalHandoffError, match="succeeded"):
        handoff.store_synthetic_result(
            plan_id="handoff_plan",
            work_item_id=work["work_item_id"],
            source_branch="main",
            source_sha=SOURCE_SHA,
            task=task,
            result=synthetic_result(task, status="failed"),
            actor="configured-owner",
            idempotency_key="handoff:failed",
        )
    assert provider.calls == 0
