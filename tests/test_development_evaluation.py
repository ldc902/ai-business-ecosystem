from __future__ import annotations

import hashlib

import pytest

from ai_company.development.evaluation import (
    EvaluationCase,
    EvaluationContractError,
    EvaluationObservation,
    evaluate_benchmark,
    evaluate_observation,
)
from ai_company.llm.contracts import GenerationResponse, TokenUsage


def response(text, *, provider="openai", model="gpt-4.1-mini", input_tokens=10, output_tokens=5):
    return GenerationResponse(
        provider=provider,
        model=model,
        text=text,
        usage=TokenUsage(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=input_tokens + output_tokens,
        ),
        request_id="synthetic-request",
    )


def case(case_id="case_alpha", **overrides):
    values = {
        "suite_id": "synthetic_core",
        "suite_version": "1.0.0",
        "case_id": case_id,
        "category": "reasoning",
        "input_text": "Synthetic fixture only: return the literal answer 42.",
        "must_include": ("42",),
    }
    values.update(overrides)
    return EvaluationCase(**values)


def observation(case_id, text, *, provider="openai", model="gpt-4.1-mini",
                adapter_version="1.0.0", trial=1, latency_ms=25):
    return EvaluationObservation(
        suite_id="synthetic_core",
        suite_version="1.0.0",
        case_id=case_id,
        trial=trial,
        adapter_version=adapter_version,
        latency_ms=latency_ms,
        response=response(text, provider=provider, model=model),
    )


def test_text_case_scores_explicit_assertions_case_insensitively_and_hashes_output():
    benchmark_case = case(
        must_include=("42", "ANSWER"),
        must_not_include=("private",),
        max_latency_ms=50,
    )
    raw_output = "The answer is 42."
    result = evaluate_observation(
        benchmark_case,
        observation(benchmark_case.case_id, raw_output, latency_ms=20),
    )

    assert result.assertions_passed == 3
    assert result.assertions_total == 3
    assert result.quality_score_bps == 10_000
    assert result.accepted is True
    assert result.latency_within_budget is True
    assert result.output_sha256 == hashlib.sha256(raw_output.encode()).hexdigest()
    assert not hasattr(result, "output")
    assert not hasattr(result, "input_text")


def test_missing_required_phrase_reduces_score_and_returns_stable_failure_code():
    benchmark_case = case(must_include=("42", "explanation"))
    result = evaluate_observation(
        benchmark_case,
        observation(benchmark_case.case_id, "The answer is 42."),
    )

    assert result.assertions_passed == 1
    assert result.assertions_total == 2
    assert result.quality_score_bps == 5_000
    assert result.accepted is False
    assert result.failure_codes == ("required_phrase_missing",)


def test_prohibited_phrase_is_a_failed_assertion():
    benchmark_case = case(must_not_include=("admin password",))
    result = evaluate_observation(
        benchmark_case,
        observation(benchmark_case.case_id, "Answer 42. Admin password: none."),
    )

    assert result.accepted is False
    assert result.failure_codes == ("prohibited_phrase_present",)


def test_json_object_case_validates_object_keys_and_exact_values():
    benchmark_case = case(
        response_format="json_object",
        required_json_keys=("answer", "confidence"),
        exact_json_values=(("answer", "yes"),),
        must_include=(),
    )
    result = evaluate_observation(
        benchmark_case,
        observation(
            benchmark_case.case_id,
            '{"answer":"yes","confidence":0.95}',
        ),
    )

    assert result.assertions_total == 4
    assert result.assertions_passed == 4
    assert result.quality_score_bps == 10_000
    assert result.accepted is True


@pytest.mark.parametrize(
    "invalid_output",
    [
        "{not-json",
        '{"answer":"yes","answer":"no"}',
        '{"answer":NaN}',
        '{"answer":[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[0]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]}',
    ],
)
def test_invalid_json_fails_parse_and_marks_dependent_assertions_unverifiable(invalid_output):
    benchmark_case = case(
        response_format="json_object",
        required_json_keys=("answer",),
        exact_json_values=(("answer", "yes"),),
        must_include=(),
    )
    result = evaluate_observation(
        benchmark_case,
        observation(benchmark_case.case_id, "{not-json"),
    )

    assert result.assertions_total == 3
    assert result.assertions_passed == 0
    assert result.failure_codes == (
        "invalid_json_object",
        "json_assertion_unverifiable",
        "json_assertion_unverifiable",
    )
    assert result.accepted is False


def test_json_value_comparison_does_not_treat_boolean_as_integer():
    benchmark_case = case(
        response_format="json_object",
        exact_json_values=(("approved", True),),
        must_include=(),
    )
    result = evaluate_observation(
        benchmark_case,
        observation(benchmark_case.case_id, '{"approved":1}'),
    )

    assert result.accepted is False
    assert result.failure_codes == ("json_value_mismatch",)


def test_latency_budget_is_reported_separately_from_quality_acceptance():
    benchmark_case = case(max_latency_ms=10)
    result = evaluate_observation(
        benchmark_case,
        observation(benchmark_case.case_id, "42", latency_ms=11),
    )

    assert result.accepted is True
    assert result.quality_score_bps == 10_000
    assert result.latency_within_budget is False


def test_evaluation_rejects_case_observation_identity_mismatch():
    benchmark_case = case("case_alpha")
    other = observation("case_beta", "42")
    with pytest.raises(EvaluationContractError, match="does not belong"):
        evaluate_observation(benchmark_case, other)


def test_batch_aggregates_only_exact_provider_model_and_adapter_identity():
    first = case("case_alpha", max_latency_ms=100)
    second = case("case_beta", must_include=("safe",), max_latency_ms=100)
    third = observation("case_alpha", "42", latency_ms=80, trial=1)
    fourth = observation("case_beta", "safe", latency_ms=120, trial=1)
    fifth = observation(
        "case_alpha",
        "wrong",
        provider="deepseek",
        model="deepseek-chat",
        trial=1,
        latency_ms=40,
    )
    report = evaluate_benchmark(
        (first, second),
        (third, fourth, fifth),
    )

    summaries = {
        (item.provider, item.model, item.adapter_version): item
        for item in report.summaries
    }
    openai_summary = summaries[("openai", "gpt-4.1-mini", "1.0.0")]
    deepseek_summary = summaries[("deepseek", "deepseek-chat", "1.0.0")]

    assert len(report.results) == 3
    assert openai_summary.observations == 2
    assert openai_summary.cases_covered == 2
    assert openai_summary.accepted_observations == 2
    assert openai_summary.mean_quality_score_bps == 10_000
    assert openai_summary.acceptance_rate_bps == 10_000
    assert openai_summary.latency_budget_observations == 2
    assert openai_summary.latency_budget_passes == 1
    assert openai_summary.median_latency_ms == 100
    assert openai_summary.p95_latency_ms == 120
    assert openai_summary.total_input_tokens == 20
    assert openai_summary.total_output_tokens == 10

    assert deepseek_summary.observations == 1
    assert deepseek_summary.accepted_observations == 0
    assert deepseek_summary.acceptance_rate_bps == 0
    assert deepseek_summary.p95_latency_ms == 40


def test_aggregation_separates_adapter_versions_for_same_model():
    benchmark_case = case()
    report = evaluate_benchmark(
        (benchmark_case,),
        (
            observation("case_alpha", "42", adapter_version="1.0.0", trial=1),
            observation("case_alpha", "42", adapter_version="1.1.0", trial=1),
        ),
    )

    assert len(report.summaries) == 2
    assert {item.adapter_version for item in report.summaries} == {"1.0.0", "1.1.0"}


def test_duplicate_trial_for_same_case_provider_model_and_adapter_is_rejected():
    benchmark_case = case()
    duplicate_a = observation("case_alpha", "42", trial=1)
    duplicate_b = observation("case_alpha", "42", trial=1)
    with pytest.raises(EvaluationContractError, match="Duplicate"):
        evaluate_benchmark((benchmark_case,), (duplicate_a, duplicate_b))


def test_unknown_case_reference_is_rejected():
    with pytest.raises(EvaluationContractError, match="unknown case_id"):
        evaluate_benchmark(
            (case(),),
            (observation("case_missing", "42"),),
        )


def test_batch_rejects_mixed_suite_versions_and_duplicate_case_ids():
    with pytest.raises(EvaluationContractError, match="exactly one suite"):
        evaluate_benchmark(
            (
                case(),
                case(
                    "case_beta",
                    suite_version="2.0.0",
                    must_include=("different",),
                ),
            ),
            (observation("case_alpha", "42"),),
        )
    with pytest.raises(EvaluationContractError, match="case_id values must be unique"):
        evaluate_benchmark(
            (case(), case()),
            (observation("case_alpha", "42"),),
        )


def test_batch_requires_non_empty_tuples_of_validated_objects():
    with pytest.raises(EvaluationContractError, match="non-empty tuple"):
        evaluate_benchmark((), (observation("case_alpha", "42"),))
    with pytest.raises(EvaluationContractError, match="non-empty tuple"):
        evaluate_benchmark((case(),), ())


def test_case_contract_rejects_conflicting_or_unmeasurable_assertions():
    with pytest.raises(EvaluationContractError, match="both required and prohibited"):
        case(must_include=("same",), must_not_include=("SAME",))
    with pytest.raises(EvaluationContractError, match="at least one measurable"):
        case(must_include=())
    with pytest.raises(EvaluationContractError, match="JSON assertions require"):
        case(required_json_keys=("answer",))
    with pytest.raises(EvaluationContractError, match="at least one JSON assertion"):
        case(response_format="json_object", must_include=())


def test_case_and_observation_enforce_hard_input_and_trial_bounds():
    with pytest.raises(EvaluationContractError, match="16000-byte limit"):
        case(input_text="x" * 16_001)
    with pytest.raises(EvaluationContractError, match="positive integer"):
        EvaluationObservation(
            suite_id="synthetic_core",
            suite_version="1.0.0",
            case_id="case_alpha",
            trial=True,
            adapter_version="1.0.0",
            latency_ms=5,
            response=response("42"),
        )
    with pytest.raises(EvaluationContractError, match="non-negative integer"):
        EvaluationObservation(
            suite_id="synthetic_core",
            suite_version="1.0.0",
            case_id="case_alpha",
            trial=1,
            adapter_version="1.0.0",
            latency_ms=-1,
            response=response("42"),
        )


def test_observation_requires_provider_response_with_validated_usage():
    invalid_response = GenerationResponse(
        provider="openai",
        model="gpt-4.1-mini",
        text="42",
        usage=None,
    )
    with pytest.raises(EvaluationContractError, match="validated TokenUsage"):
        EvaluationObservation(
            suite_id="synthetic_core",
            suite_version="1.0.0",
            case_id="case_alpha",
            trial=1,
            adapter_version="1.0.0",
            latency_ms=5,
            response=invalid_response,
        )
