from __future__ import annotations

import asyncio
import json

import pytest

from ai_company.development.contracts import DevelopmentContractError, DevelopmentTask
from ai_company.development.orchestrator import DevelopmentOrchestrator
from ai_company.llm.contracts import GenerationRequest, GenerationResponse, ProviderError, TokenUsage
from ai_company.llm.data_sharing import (
    DataShareNotAuthorized,
    DataSharePermit,
    payload_fingerprint,
)
from ai_company.llm.spend import SpendGuardedProvider, SpendReservation


class FakeSpendGate:
    def __init__(self, *, fail_settle=False):
        self.reservations = []
        self.settlements = []
        self.cancelled = []
        self.dispatch_claims = []
        self.fail_settle = fail_settle

    def mark_dispatched(self, reservation):
        self.dispatch_claims.append(reservation)
        return True

    def reserve(self, provider, model, request, task_id, idempotency_key):
        reservation = SpendReservation(
            reservation_id=f"reservation-{len(self.reservations) + 1}",
            provider=provider,
            model=model,
            task_id=task_id,
            idempotency_key=idempotency_key,
            max_cost_micro_usd=10_000,
        )
        self.reservations.append((reservation, request))
        return reservation

    def settle(self, reservation, usage, *, provider_request_id=None):
        if self.fail_settle:
            raise RuntimeError("private settlement state")
        self.settlements.append((reservation, usage))

    def cancel_unsent(self, reservation, reason_code):
        self.cancelled.append((reservation, reason_code))
        return True


class FakeDataSharingGate:
    def __init__(self, *, deny=False):
        self.deny = deny
        self.authorized = []

    def authorize(self, provider, model, request, task_id, *, role=None):
        if self.deny:
            raise DataShareNotAuthorized("No exact owner grant.")
        digest, byte_count = payload_fingerprint(
            request.system_prompt,
            request.user_prompt,
        )
        permit = DataSharePermit(
            grant_id=f"grant-{len(self.authorized) + 1}",
            task_id=task_id,
            provider=provider,
            model=model,
            payload_sha256=digest,
            payload_bytes=byte_count,
            use_number=1,
            authorized_at="2026-11-29T01:00:00+00:00",
        )
        self.authorized.append(permit)
        return permit


class FakeProvider:
    provider_name = "openai"
    configured_model = "fake-model"

    def __init__(
        self, *, failure=None, delay=0.0, invalid_path=None,
        duplicate_json=False, raw_output=None
    ):
        self.failure = failure
        self.delay = delay
        self.invalid_path = invalid_path
        self.duplicate_json = duplicate_json
        self.raw_output = raw_output
        self.calls = []
        self.active = 0
        self.max_active = 0
        self.close_calls = 0

    async def generate(self, request: GenerationRequest) -> GenerationResponse:
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        self.calls.append(request)
        try:
            if self.delay:
                await asyncio.sleep(self.delay)
            if self.failure:
                raise self.failure
            prompt = request.system_prompt
            if "restricted software implementer" in prompt:
                path = self.invalid_path or "src/ai_company/features/feature.py"
                payload = {
                    "summary": "Add one bounded feature.",
                    "changes": [
                        {
                            "path": path,
                            "operation": "create",
                            "content": "FEATURE_VALUE = 1\n",
                        }
                    ],
                }
                output = json.dumps(payload)
                if self.duplicate_json:
                    output = (
                        '{"summary":"first","summary":"second","changes":'
                        + json.dumps(payload["changes"])
                        + "}"
                    )
                if self.raw_output is not None:
                    output = self.raw_output
            elif "test engineer restricted to tests/" in prompt:
                output = json.dumps(
                    {
                        "summary": "Add a focused regression test.",
                        "changes": [
                            {
                                "path": "tests/test_feature.py",
                                "operation": "create",
                                "content": "def test_feature():\n    assert True\n",
                            }
                        ],
                    }
                )
            elif "read-only red-team reviewer" in prompt:
                output = "Review: one limitation remains; execution evidence is required."
            else:
                output = "Architecture: separate the model, spend, data and patch boundaries."
            return GenerationResponse(
                provider=self.provider_name,
                model=self.configured_model,
                text=output,
                usage=TokenUsage(input_tokens=120, output_tokens=40, total_tokens=160),
            )
        finally:
            self.active -= 1

    async def close(self):
        self.close_calls += 1


def task(task_id, role, *, paths=(), dependencies=()):
    return DevelopmentTask(
        task_id=task_id,
        role=role,
        objective="Implement one focused improvement to the repository.",
        acceptance_criteria=("The behavior is represented by a regression test.",),
        allowed_paths=tuple(paths),
        depends_on=tuple(dependencies),
    )


def build(provider, spend_gate=None, data_gate=None, *, concurrency=2):
    guarded = SpendGuardedProvider(provider, spend_gate, data_gate)
    roles = {
        "architect": guarded,
        "implementer": guarded,
        "test_engineer": guarded,
        "reviewer": guarded,
    }
    return DevelopmentOrchestrator(roles, max_concurrency=concurrency)


def full_plan():
    return (
        task("architecture", "architect"),
        task(
            "implementation",
            "implementer",
            paths=("src/ai_company/features/*.py",),
            dependencies=("architecture",),
        ),
        task(
            "tests",
            "test_engineer",
            paths=("tests/test_feature.py",),
            dependencies=("architecture",),
        ),
        task("review", "reviewer", dependencies=("implementation", "tests")),
    )


def test_default_data_sharing_gate_denies_before_model_call_and_returns_exact_scope_hash():
    provider = FakeProvider()
    spend_gate = FakeSpendGate()
    coordinator = build(provider, spend_gate)

    result = asyncio.run(
        coordinator.run("plan-private-001", (task("architecture", "architect"),))
    )

    item = result.tasks[0]
    assert result.status == "failed"
    assert result.guarded_calls == 1
    assert item.error_code == "data_sharing_not_authorized"
    assert item.authorization_task_id.startswith("devtask-")
    assert item.authorization_provider == "openai"
    assert item.authorization_model == "fake-model"
    assert len(item.authorization_payload_sha256) == 64
    assert item.authorization_payload_bytes > 0
    assert provider.calls == []
    assert len(spend_gate.reservations) == 1
    assert spend_gate.cancelled[0][1] == "data_sharing_not_authorized"


def test_default_spend_gate_blocks_even_with_an_allowing_data_gate():
    provider = FakeProvider()
    data_gate = FakeDataSharingGate()
    guarded = SpendGuardedProvider(provider, data_sharing_gate=data_gate)
    coordinator = DevelopmentOrchestrator(
        {
            "architect": guarded,
        }
    )

    result = asyncio.run(
        coordinator.run("plan-no-spend-001", (task("architecture", "architect"),))
    )

    assert result.status == "failed"
    assert result.tasks[0].error_code == "paid_usage_not_authorized"
    assert provider.calls == []
    assert data_gate.authorized == []


def test_full_plan_runs_dependency_layers_and_returns_unapplied_patch_proposals():
    provider = FakeProvider()
    spend_gate = FakeSpendGate()
    data_gate = FakeDataSharingGate()
    coordinator = build(provider, spend_gate, data_gate)

    result = asyncio.run(coordinator.run("plan-full-001", full_plan()))

    assert result.status == "succeeded"
    assert result.layers == (
        ("architecture",),
        ("implementation", "tests"),
        ("review",),
    )
    assert result.guarded_calls == 4
    assert result.changes_proposed == 2
    assert [item.task_id for item in result.tasks] == [
        "architecture",
        "implementation",
        "tests",
        "review",
    ]
    assert result.tasks[1].changes[0].path == "src/ai_company/features/feature.py"
    assert result.tasks[2].changes[0].path == "tests/test_feature.py"
    assert result.tasks[3].status == "succeeded"
    assert len(spend_gate.reservations) == 4
    assert len(spend_gate.settlements) == 4
    assert len(data_gate.authorized) == 4
    assert not hasattr(coordinator, "apply_patch")
    assert not hasattr(coordinator, "run_shell")
    assert not hasattr(coordinator, "merge")


def test_invalid_model_proposed_path_is_rejected_without_writing_repository_files():
    provider = FakeProvider(invalid_path="src/ai_company/config.py")
    spend_gate = FakeSpendGate()
    coordinator = build(provider, spend_gate, FakeDataSharingGate())
    plan = (
        task(
            "implementation",
            "implementer",
            paths=("src/ai_company/features/*.py",),
        ),
    )

    result = asyncio.run(coordinator.run("plan-invalid-path", plan))

    assert result.status == "failed"
    assert result.tasks[0].error_code == "DevelopmentContractError"
    assert result.changes_proposed == 0
    assert len(provider.calls) == 1


def test_deeply_nested_implementation_json_fails_task_without_aborting_plan():
    provider = FakeProvider(raw_output="[" * 10_000 + "0" + "]" * 10_000)
    coordinator = build(provider, FakeSpendGate(), FakeDataSharingGate())
    plan = (
        task(
            "implementation",
            "implementer",
            paths=("src/ai_company/features/*.py",),
        ),
    )

    result = asyncio.run(coordinator.run("plan-deep-json-output", plan))

    assert result.status == "failed"
    assert result.tasks[0].status == "failed"
    assert result.tasks[0].error_code == "DevelopmentContractError"
    assert result.changes_proposed == 0


def test_duplicate_json_keys_in_implementation_output_are_rejected():
    provider = FakeProvider(duplicate_json=True)
    coordinator = build(provider, FakeSpendGate(), FakeDataSharingGate())
    plan = (
        task(
            "implementation",
            "implementer",
            paths=("src/ai_company/features/*.py",),
        ),
    )

    result = asyncio.run(coordinator.run("plan-duplicate-json", plan))

    assert result.status == "failed"
    assert result.tasks[0].error_code == "DevelopmentContractError"
    assert result.changes_proposed == 0


def test_failed_dependency_skips_downstream_task_without_calling_provider_for_it():
    provider = FakeProvider(failure=ProviderError("openai", "simulated_provider_failure"))
    coordinator = build(provider, FakeSpendGate(), FakeDataSharingGate())
    plan = (
        task("architecture", "architect"),
        task(
            "implementation",
            "implementer",
            paths=("src/ai_company/features/*.py",),
            dependencies=("architecture",),
        ),
    )

    result = asyncio.run(coordinator.run("plan-failed-dependency", plan))

    assert result.status == "failed"
    assert [item.status for item in result.tasks] == ["failed", "skipped"]
    assert [item.error_code for item in result.tasks] == [
        "simulated_provider_failure",
        "dependency_not_succeeded",
    ]
    assert len(provider.calls) == 1
    assert len(spend_gate_reservations := coordinator._providers["architect"]._spend_gate.reservations) == 1


def test_parallel_layer_respects_configured_concurrency_limit():
    provider = FakeProvider(delay=0.01)
    coordinator = build(
        provider,
        FakeSpendGate(),
        FakeDataSharingGate(),
        concurrency=2,
    )
    plan = tuple(task(f"architect_{index}", "architect") for index in range(4))

    result = asyncio.run(coordinator.run("plan-parallel", plan))

    assert result.status == "succeeded"
    assert len(provider.calls) == 4
    assert provider.max_active == 2


def test_logical_authorization_task_id_is_stable_across_runs():
    provider = FakeProvider()
    spend_gate = FakeSpendGate()
    data_gate = FakeDataSharingGate()
    coordinator = build(provider, spend_gate, data_gate)
    plan = (task("architecture", "architect"),)

    first = asyncio.run(coordinator.run("plan-stable-id", plan))
    second = asyncio.run(coordinator.run("different-plan-id", plan))

    assert first.tasks[0].authorization_task_id == second.tasks[0].authorization_task_id
    assert first.run_id != second.run_id
    assert spend_gate.reservations[0][0].idempotency_key != spend_gate.reservations[1][0].idempotency_key


def test_plan_rejects_duplicate_and_oversized_task_lists():
    provider = FakeProvider()
    coordinator = build(provider, FakeSpendGate(), FakeDataSharingGate())
    with pytest.raises(DevelopmentContractError):
        asyncio.run(coordinator.run("plan-duplicate", (task("same", "architect"), task("same", "reviewer"))))
    with pytest.raises(DevelopmentContractError):
        asyncio.run(
            coordinator.run(
                "plan-too-large",
                tuple(task(f"task_{index}", "architect") for index in range(31)),
            )
        )


def test_preview_returns_exact_prompt_hash_and_never_contacts_provider_or_ledgers():
    provider = FakeProvider()
    spend_gate = FakeSpendGate()
    share_gate = FakeDataSharingGate()
    coordinator = build(provider, spend_gate, share_gate)
    architecture = task("architecture", "architect")

    preview = coordinator.preview("preview-plan-001", architecture)

    expected_hash, expected_bytes = payload_fingerprint(
        preview.system_prompt,
        preview.user_prompt,
    )
    assert preview.plan_id == "preview-plan-001"
    assert preview.logical_task_id.startswith("devtask-")
    assert preview.provider == "openai"
    assert preview.model == "fake-model"
    assert preview.payload_sha256 == expected_hash
    assert preview.payload_bytes == expected_bytes
    assert preview.privacy_allowed is True
    assert preview.privacy_findings == {}
    assert provider.calls == []
    assert spend_gate.reservations == []
    assert share_gate.authorized == []


def test_preview_identifies_sensitive_content_without_making_provider_call():
    provider = FakeProvider()
    spend_gate = FakeSpendGate()
    coordinator = build(provider, spend_gate, FakeDataSharingGate())
    sensitive = task(
        "architecture",
        "architect",
    )
    sensitive = DevelopmentTask(
        task_id=sensitive.task_id,
        role=sensitive.role,
        objective="Review code. OPENAI_API_KEY=sk-abcdefghijklmnopqrstuvwx",
        acceptance_criteria=sensitive.acceptance_criteria,
    )

    preview = coordinator.preview("preview-sensitive-001", sensitive)

    assert preview.privacy_allowed is False
    assert preview.privacy_findings
    assert provider.calls == []
    assert spend_gate.reservations == []
