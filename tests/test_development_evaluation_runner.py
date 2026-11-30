from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import pytest

from ai_company.development.evaluation import EvaluationCase
from ai_company.development.orchestrator import DevelopmentOrchestrator
from ai_company.development.evaluation_runner import (
    EvaluationDispatchError,
    GuardedEvaluationRunner,
)
from ai_company.llm.contracts import GenerationResponse, TokenUsage
from ai_company.llm.data_sharing import DataShareNotAuthorized, DataSharePermit, payload_fingerprint
from ai_company.llm.spend import SpendGuardedProvider, SpendReservation


class FakeAdapter:
    def __init__(
        self, provider="openai", model="test-model", *, error=None, response=None,
        fail_on_calls=(),
    ):
        self.provider_name = provider
        self.configured_model = model
        self.error = error
        self.response_override = response
        self.fail_on_calls = set(fail_on_calls)
        self.calls = []
        self.closed = False

    async def generate(self, request):
        self.calls.append(request)
        if len(self.calls) in self.fail_on_calls:
            raise RuntimeError("synthetic request failure")
        if self.error is not None:
            raise self.error
        if self.response_override is not None:
            return self.response_override
        return GenerationResponse(
            provider=self.provider_name,
            model=self.configured_model,
            text="synthetic answer 42",
            usage=TokenUsage(input_tokens=12, output_tokens=6, total_tokens=18),
            request_id="synthetic-request-id",
        )

    async def close(self):
        self.closed = True


class FakeSpendGate:
    def __init__(self):
        self.reservations = []
        self.settlements = []
        self.cancelled = []
        self.dispatch_claims = []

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
            max_cost_micro_usd=100_000,
        )
        self.reservations.append(reservation)
        return reservation

    def settle(self, reservation, usage, *, provider_request_id=None):
        self.settlements.append((reservation, usage))

    def cancel_unsent(self, reservation, reason_code):
        self.cancelled.append((reservation, reason_code))
        return True


class FakeSharingGate:
    def __init__(self, *, authorized=True):
        self.authorized = authorized
        self.authorizations = []

    def authorize(self, provider, model, request, task_id, *, role=None):
        self.authorizations.append((provider, model, task_id, role))
        if not self.authorized:
            raise DataShareNotAuthorized("No synthetic grant.")
        digest, byte_count = payload_fingerprint(
            request.system_prompt,
            request.user_prompt,
        )
        return DataSharePermit(
            grant_id="synthetic-grant",
            task_id=task_id,
            provider=provider,
            model=model,
            payload_sha256=digest,
            payload_bytes=byte_count,
            use_number=1,
            authorized_at=datetime.now(timezone.utc).isoformat(),
        )


def benchmark_case(case_id="case_alpha", **overrides):
    values = {
        "suite_id": "synthetic_suite",
        "suite_version": "1.0.0",
        "case_id": case_id,
        "category": "formatting",
        "input_text": "Return the synthetic answer 42.",
        "must_include": ("42",),
        "max_latency_ms": 500,
    }
    values.update(overrides)
    return EvaluationCase(**values)


def guarded(provider="openai", model="test-model", *, adapter=None, sharing=None):
    adapter = adapter or FakeAdapter(provider, model)
    spend = FakeSpendGate()
    sharing = sharing or FakeSharingGate()
    wrapper = SpendGuardedProvider(
        adapter,
        spend,
        sharing,
        default_project_id="ai-business-ecosystem",
    )
    return wrapper, adapter, spend, sharing


def runner(provider_items, *, clock=None):
    providers = {name: item[0] for name, item in provider_items.items()}
    versions = {name: "adapter-1.0" for name in providers}
    return GuardedEvaluationRunner(
        providers,
        adapter_versions=versions,
        max_output_tokens=128,
        clock_ns=clock,
    )


def test_preview_is_read_only_and_contains_exact_grant_and_idempotency_scope():
    wrapper, adapter, spend, sharing = guarded()
    evaluator = runner({"openai": (wrapper,)})
    case = benchmark_case()

    first = evaluator.preview((case,), run_id="preview_001")
    repeated = evaluator.preview((case,), run_id="preview_001")
    other_run = evaluator.preview((case,), run_id="preview_002")
    changed_prompt = evaluator.preview(
        (benchmark_case(input_text="Return a different synthetic answer."),),
        run_id="preview_001",
    )
    changed_adapter = GuardedEvaluationRunner(
        {"openai": wrapper},
        adapter_versions={"openai": "adapter-1.1"},
        max_output_tokens=128,
    ).preview((case,), run_id="preview_001")

    assert len(first) == 1
    assert first[0].provider == "openai"
    assert first[0].model == "test-model"
    assert first[0].payload_sha256 == payload_fingerprint(
        first[0].request.system_prompt,
        first[0].request.user_prompt,
    )[0]
    assert first[0].task_id.startswith("eval-")
    assert first[0].task_id == repeated[0].task_id
    assert first[0].idempotency_key == repeated[0].idempotency_key
    assert first[0].task_id != other_run[0].task_id
    assert first[0].task_id != changed_prompt[0].task_id
    assert first[0].task_id != changed_adapter[0].task_id
    assert adapter.calls == []
    assert spend.reservations == []
    assert sharing.authorizations == []


def test_dispatch_is_disabled_by_default_and_does_not_touch_gates():
    wrapper, adapter, spend, sharing = guarded()
    evaluator = runner({"openai": (wrapper,)})

    with pytest.raises(EvaluationDispatchError, match="dispatch is disabled"):
        asyncio.run(
            evaluator.execute(
                (benchmark_case(),),
                run_id="disabled_001",
            )
        )

    assert adapter.calls == []
    assert spend.reservations == []
    assert sharing.authorizations == []


def test_raw_provider_adapter_is_rejected_by_runner_constructor():
    adapter = FakeAdapter()
    with pytest.raises(EvaluationDispatchError, match="SpendGuardedProvider"):
        GuardedEvaluationRunner(
            {"openai": adapter},
            adapter_versions={"openai": "adapter-1.0"},
        )


def test_runner_can_borrow_the_exact_guarded_routes_from_development_orchestrator():
    wrapper, adapter, spend, sharing = guarded()
    development = DevelopmentOrchestrator(
        {"architect": wrapper, "reviewer": wrapper}
    )
    evaluator = GuardedEvaluationRunner.from_development_orchestrator(
        development,
        adapter_versions={"openai": "adapter-1.0"},
        max_output_tokens=128,
    )

    preview = evaluator.preview((benchmark_case(),), run_id="borrowed_001")

    assert len(preview) == 1
    assert preview[0].provider == "openai"
    assert development.guarded_providers_by_role["architect"] is wrapper
    assert development.guarded_providers_by_role["reviewer"] is wrapper
    assert adapter.calls == []
    assert spend.reservations == []
    assert sharing.authorizations == []


def test_runner_refuses_ambiguous_multiple_guarded_adapters_for_one_provider():
    first, _, _, _ = guarded("openai", "model-one")
    second, _, _, _ = guarded("openai", "model-two")
    development = DevelopmentOrchestrator(
        {"architect": first, "reviewer": second}
    )

    with pytest.raises(EvaluationDispatchError, match="multiple guarded adapter instances"):
        GuardedEvaluationRunner.from_development_orchestrator(
            development,
            adapter_versions={"openai": "adapter-1.0"},
        )


def test_guarded_execution_uses_shared_spend_and_exact_payload_gates():
    wrapper, adapter, spend, sharing = guarded()
    ticks = iter((0, 15_000_000))
    evaluator = runner({"openai": (wrapper,)}, clock=lambda: next(ticks))

    result = asyncio.run(
        evaluator.execute(
            (benchmark_case(),),
            run_id="guarded_001",
            dispatch_enabled=True,
        )
    )

    assert result.planned_dispatches == 1
    assert result.completed_dispatches == 1
    assert result.failures == ()
    assert result.evaluation is not None
    assert result.evaluation.results[0].accepted is True
    assert result.evaluation.results[0].latency_ms == 15
    assert result.provider_summaries[0].planned_dispatches == 1
    assert result.provider_summaries[0].completed_dispatches == 1
    assert result.provider_summaries[0].failed_dispatches == 0
    assert result.provider_summaries[0].dispatch_success_rate_bps == 10_000
    assert result.provider_summaries[0].failure_codes == ()
    assert len(adapter.calls) == 1
    assert len(spend.reservations) == 1
    assert len(spend.settlements) == 1
    assert spend.dispatch_claims == spend.reservations
    assert spend.cancelled == []
    assert sharing.authorizations == [
        ("openai", "test-model", spend.reservations[0].task_id, "evaluation")
    ]


def test_multiple_provider_routes_dispatch_in_sorted_order_without_adapter_fallback():
    openai, openai_adapter, _, _ = guarded("openai", "model-openai")
    groq, groq_adapter, _, _ = guarded("groq", "model-groq")
    evaluator = runner(
        {
            "openai": (openai,),
            "groq": (groq,),
        }
    )

    result = asyncio.run(
        evaluator.execute(
            (benchmark_case(),),
            run_id="multi_001",
            dispatch_enabled=True,
        )
    )

    assert result.planned_dispatches == 2
    assert result.completed_dispatches == 2
    assert len(openai_adapter.calls) == 1
    assert len(groq_adapter.calls) == 1
    assert {
        (item.provider, item.dispatch_success_rate_bps)
        for item in result.provider_summaries
    } == {("openai", 10_000), ("groq", 10_000)}
    identities = {
        (summary.provider, summary.model)
        for summary in result.evaluation.summaries
    }
    assert identities == {("openai", "model-openai"), ("groq", "model-groq")}


def test_missing_exact_data_sharing_grant_is_cancelled_before_provider_io():
    adapter = FakeAdapter()
    wrapper, _, spend, sharing = guarded(
        adapter=adapter,
        sharing=FakeSharingGate(authorized=False),
    )
    evaluator = runner({"openai": (wrapper,)})

    result = asyncio.run(
        evaluator.execute(
            (benchmark_case(),),
            run_id="no_grant_001",
            dispatch_enabled=True,
        )
    )

    assert result.completed_dispatches == 0
    assert result.evaluation is None
    assert len(result.failures) == 1
    assert result.failures[0].error_code == "data_sharing_not_authorized"
    assert result.provider_summaries[0].planned_dispatches == 1
    assert result.provider_summaries[0].completed_dispatches == 0
    assert result.provider_summaries[0].failed_dispatches == 1
    assert result.provider_summaries[0].dispatch_success_rate_bps == 0
    assert result.provider_summaries[0].failure_codes == (
        ("data_sharing_not_authorized", 1),
    )
    assert len(spend.reservations) == 1
    assert spend.settlements == []
    assert spend.cancelled[0][1] == "data_sharing_not_authorized"
    assert adapter.calls == []


def test_provider_failure_is_not_retried_and_reservation_is_not_released():
    adapter = FakeAdapter(error=RuntimeError("synthetic private response detail"))
    wrapper, _, spend, _ = guarded(adapter=adapter)
    evaluator = runner({"openai": (wrapper,)})

    result = asyncio.run(
        evaluator.execute(
            (benchmark_case(),),
            run_id="failure_001",
            dispatch_enabled=True,
        )
    )

    assert result.completed_dispatches == 0
    assert result.failures[0].error_code == "request_failed"
    assert result.provider_summaries[0].dispatch_success_rate_bps == 0
    assert result.provider_summaries[0].failure_codes == (("request_failed", 1),)
    assert len(adapter.calls) == 1
    assert len(spend.reservations) == 1
    assert spend.settlements == []
    assert spend.cancelled == []


def test_mixed_success_and_failure_count_both_calls_in_dispatch_rate_denominator():
    adapter = FakeAdapter(fail_on_calls={2})
    wrapper, _, spend, _ = guarded(adapter=adapter)
    evaluator = runner({"openai": (wrapper,)})

    result = asyncio.run(
        evaluator.execute(
            (
                benchmark_case("case_alpha"),
                benchmark_case(
                    "case_beta",
                    input_text="Return the second synthetic answer 42.",
                ),
            ),
            run_id="mixed_001",
            dispatch_enabled=True,
        )
    )

    provider_summary = result.provider_summaries[0]
    assert result.planned_dispatches == 2
    assert result.completed_dispatches == 1
    assert len(result.failures) == 1
    assert provider_summary.planned_dispatches == 2
    assert provider_summary.completed_dispatches == 1
    assert provider_summary.failed_dispatches == 1
    assert provider_summary.dispatch_success_rate_bps == 5_000
    assert provider_summary.failure_codes == (("request_failed", 1),)
    assert result.evaluation is not None
    assert result.evaluation.summaries[0].acceptance_rate_bps == 10_000
    assert len(adapter.calls) == 2
    assert len(spend.reservations) == 2
    assert len(spend.settlements) == 1
    assert spend.dispatch_claims == spend.reservations
    assert spend.cancelled == []


def test_runner_rejects_unbounded_or_malformed_batch_before_preview():
    wrapper, adapter, spend, sharing = guarded()
    other_wrapper, _, _, _ = guarded("groq", "groq-model")
    evaluator = runner({"openai": (wrapper,), "groq": (other_wrapper,)})
    too_many = tuple(benchmark_case(f"case_{index:02d}") for index in range(16))

    with pytest.raises(EvaluationDispatchError, match="30 provider dispatches"):
        evaluator.preview(too_many, run_id="too_many_001")

    with pytest.raises(EvaluationDispatchError, match="trials"):
        evaluator.preview((benchmark_case(),), run_id="bad_trials_001", trials=True)

    assert adapter.calls == []
    assert spend.reservations == []
    assert sharing.authorizations == []


def test_runner_requires_exact_route_keys_and_safe_adapter_version_labels():
    wrapper, _, _, _ = guarded()
    with pytest.raises(EvaluationDispatchError, match="exactly one version"):
        GuardedEvaluationRunner(
            {"openai": wrapper},
            adapter_versions={},
        )
    with pytest.raises(EvaluationDispatchError, match="version must be a safe"):
        GuardedEvaluationRunner(
            {"openai": wrapper},
            adapter_versions={"openai": "version with spaces"},
        )


def test_runner_does_not_retry_model_identity_mismatch():
    mismatch = GenerationResponse(
        provider="openai",
        model="unexpected-model",
        text="42",
        usage=TokenUsage(input_tokens=1, output_tokens=1, total_tokens=2),
    )
    adapter = FakeAdapter(response=mismatch)
    wrapper, _, spend, _ = guarded(adapter=adapter)
    evaluator = runner({"openai": (wrapper,)})

    result = asyncio.run(
        evaluator.execute(
            (benchmark_case(),),
            run_id="mismatch_001",
            dispatch_enabled=True,
        )
    )

    assert result.completed_dispatches == 0
    assert result.failures[0].error_code == "reservation_identity_mismatch"
    assert len(adapter.calls) == 1
    assert spend.settlements == []
    assert spend.cancelled == []
