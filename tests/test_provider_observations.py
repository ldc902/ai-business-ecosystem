from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone

import pytest

from ai_company.llm.provider_observations import (
    OpenAIAPISource,
    ProviderObservationCapability,
    ProviderObservationGranularity,
    ProviderObservationScope,
    ProviderObservationSource,
    ProviderObservationProvenance,
    ProviderObservationVerificationAssessment,
    ProviderObservationVerificationBlocker,
    ProviderUsageAggregateObservation,
    ProviderUsageObservationIntegrityAudit,
    ProviderObservationCollectionAssessment,
    ProviderObservationCoverageGap,
    ProviderObservationComparisonReason,
    ProviderObservationOverlapKind,
    ProviderObservationOverlapAssessment,
    ProviderObservationPartitionAssessment,
    ProviderObservationPartitionBlocker,
    ProviderObservationSourceRelation,
    ProviderObservationWindowRelation,
    assess_provider_observation_collection,
    assess_provider_observation_comparability,
    assess_provider_observation_overlap,
    assess_provider_observation_partition,
    assess_provider_observation_verification,
    provider_observation_capabilities,
)


NOW = datetime(2026, 11, 29, 1, 0, tzinfo=timezone.utc)


DAY_START = datetime(2026, 11, 29, 0, 0, tzinfo=timezone.utc)
DAY_END = DAY_START + timedelta(days=1)


def observation(**overrides):
    values = {
        "observation_id": "openai-aggregate-observation-001",
        "provider": "openai",
        "source": ProviderObservationSource.OFFICIAL_API,
        "source_reference": "openai-usage-query-20261129-001",
        "source_endpoint": "/v1/organization/usage/completions",
        "scope": ProviderObservationScope.PROJECT,
        "scope_reference": "proj_example_001",
        "source_filter_sha256": "f" * 64,
        "granularity": ProviderObservationGranularity.MINUTE,
        "window_start": NOW - timedelta(minutes=1),
        "window_end": NOW,
        "observed_at": NOW + timedelta(seconds=2),
        "pages_retrieved": 1,
        "retrieval_complete": True,
        "group_by": ("project_id", "api_key_id", "model"),
        "model": "gpt-test-model",
        "request_count": 4,
        "input_tokens": 100,
        "output_tokens": 50,
        "cached_input_tokens": 20,
        "cache_write_input_tokens": 10,
        "cost_microunits": None,
        "currency": None,
    }
    values.update(overrides)
    return ProviderUsageAggregateObservation(**values)


def test_capability_matrix_contains_only_documented_provider_surfaces():
    openai = provider_observation_capabilities("openai")
    groq = provider_observation_capabilities("groq")
    deepseek = provider_observation_capabilities("deepseek")

    assert ProviderObservationCapability.AGGREGATE_USAGE_API in openai
    assert ProviderObservationCapability.AGGREGATE_COST_API in openai
    assert ProviderObservationCapability.AGGREGATE_USAGE_CONSOLE_EXPORT in openai
    assert ProviderObservationCapability.AGGREGATE_COST_CONSOLE_EXPORT in openai
    assert ProviderObservationCapability.AGGREGATE_USAGE_CONSOLE_EXPORT not in groq
    assert ProviderObservationCapability.AGGREGATE_COST_CONSOLE_EXPORT not in groq
    assert ProviderObservationCapability.AGGREGATE_USAGE_CONSOLE_EXPORT not in deepseek
    assert ProviderObservationCapability.AGGREGATE_COST_CONSOLE_EXPORT not in deepseek
    assert ProviderObservationCapability.CONSOLE_REQUEST_LOGS in groq
    assert ProviderObservationCapability.PROMETHEUS_METRICS_API in groq
    assert ProviderObservationCapability.AGGREGATE_USAGE_API not in groq
    assert ProviderObservationCapability.AGGREGATE_COST_API not in groq
    assert ProviderObservationCapability.ACCOUNT_BALANCE_API not in groq
    assert ProviderObservationCapability.ACCOUNT_BALANCE_API in deepseek
    assert ProviderObservationCapability.PROMETHEUS_METRICS_API not in deepseek
    assert ProviderObservationCapability.AGGREGATE_USAGE_API not in deepseek
    assert ProviderObservationCapability.AGGREGATE_COST_API not in deepseek
    assert all(
        ProviderObservationCapability.REQUEST_LEVEL_USAGE_API not in capabilities
        for capabilities in (openai, groq, deepseek)
    )


def test_aggregate_observation_normalizes_times_to_utc_and_hashes_canonically():
    value = observation(
        window_start=datetime(2026, 11, 29, 7, 59, tzinfo=timezone(timedelta(hours=7))),
        window_end=datetime(2026, 11, 29, 8, 0, tzinfo=timezone(timedelta(hours=7))),
        observed_at=datetime(2026, 11, 29, 8, 0, 2, tzinfo=timezone(timedelta(hours=7))),
    )

    assert value.window_start == NOW - timedelta(minutes=1)
    assert value.window_end == NOW
    assert value.observed_at == NOW + timedelta(seconds=2)
    assert value.content_sha256 == observation().content_sha256


def test_aggregate_observation_is_never_settlement_eligible():
    value = observation()

    assert value.settlement_eligible is False
    assert "reservation_id" not in value.canonical_payload()
    assert "provider_request_id" not in value.canonical_payload()


def test_observation_provenance_modes_are_explicit_and_never_authenticated():
    owner = observation()
    parser_input = observation(
        provenance=ProviderObservationProvenance.CALLER_SUPPLIED_PAGE_SNAPSHOT,
    )
    connector_capture = observation(
        provenance=ProviderObservationProvenance.APPLICATION_CONNECTOR_CAPTURED,
    )
    legacy = observation(provenance=ProviderObservationProvenance.LEGACY_UNKNOWN)

    assert owner.provenance == ProviderObservationProvenance.OWNER_SUBMITTED_UNVERIFIED
    assert parser_input.provenance == ProviderObservationProvenance.CALLER_SUPPLIED_PAGE_SNAPSHOT
    assert connector_capture.provenance == ProviderObservationProvenance.APPLICATION_CONNECTOR_CAPTURED
    assert legacy.provenance == ProviderObservationProvenance.LEGACY_UNKNOWN
    for item in (owner, parser_input, connector_capture, legacy):
        assert item.source_authenticated is False
        assert item.independently_verified is False
        assert item.request_level_evidence is False
        assert item.settlement_eligible is False


def test_provenance_requires_a_typed_enum_not_a_caller_string():
    with pytest.raises(ValueError, match="ProviderObservationProvenance"):
        observation(provenance="application_connector_captured_unverified")


def test_aggregate_observation_is_immutable():
    value = observation()

    with pytest.raises(FrozenInstanceError):
        value.request_count = 99


@pytest.mark.parametrize(
    "field,value,match",
    [
        ("window_start", datetime(2026, 11, 29, 0, 59), "timezone offset"),
        ("window_end", NOW - timedelta(minutes=2), "later than window_start"),
        ("observed_at", NOW - timedelta(seconds=1), "cannot predate"),
        ("pages_retrieved", True, "positive integer"),
        ("pages_retrieved", 0, "positive integer"),
        ("request_count", True, "non-negative integer"),
        ("request_count", -1, "non-negative integer"),
        ("input_tokens", -1, "non-negative integer"),
        ("cached_input_tokens", 101, "cannot exceed"),
        ("cache_write_input_tokens", 81, "cache writes cannot exceed"),
        ("currency", "usd", "uppercase currency"),
        ("source_endpoint", "https://api.openai.com/v1/usage", "path without host"),
        ("scope_reference", "short", "safe non-secret"),
        ("retrieval_complete", 1, "must be a boolean"),
    ],
)
def test_aggregate_observation_rejects_invalid_fields(field, value, match):
    overrides = {field: value}
    if field == "currency":
        overrides.update(
            source_endpoint="/v1/organization/costs",
            granularity=ProviderObservationGranularity.DAY,
            window_start=DAY_START,
            window_end=DAY_END,
            observed_at=DAY_END + timedelta(seconds=2),
            group_by=("project_id", "api_key_id", "line_item"),
            model=None,
            request_count=None,
            input_tokens=None,
            output_tokens=None,
            cached_input_tokens=None,
            cache_write_input_tokens=None,
            cost_microunits=1,
        )
    with pytest.raises(ValueError, match=match):
        observation(**overrides)


def test_aggregate_observation_requires_a_metric_and_currency_pair():
    with pytest.raises(ValueError, match="At least one aggregate metric"):
        observation(
            request_count=None,
            input_tokens=None,
            output_tokens=None,
            cached_input_tokens=None,
            cache_write_input_tokens=None,
            cost_microunits=None,
            currency=None,
        )
    with pytest.raises(ValueError, match="requires a three-letter"):
        observation(
            request_count=None,
            input_tokens=None,
            output_tokens=None,
            cached_input_tokens=None,
            cache_write_input_tokens=None,
            source_endpoint="/v1/organization/costs",
            window_start=DAY_START,
            window_end=DAY_END,
            observed_at=DAY_END + timedelta(seconds=2),
            granularity=ProviderObservationGranularity.DAY,
            group_by=("project_id", "api_key_id", "line_item"),
            model=None,
            cost_microunits=250,
            currency=None,
        )
    with pytest.raises(ValueError, match="only valid"):
        observation(cost_microunits=None, currency="USD")


def test_aggregate_observation_requires_endpoint_matching_metric_kind():
    with pytest.raises(ValueError, match="Costs endpoint requires cost metrics only"):
        observation(source_endpoint="/v1/organization/costs")

    with pytest.raises(ValueError, match="Completions Usage endpoint requires usage metrics only"):
        observation(
            request_count=None,
            input_tokens=None,
            output_tokens=None,
            cached_input_tokens=None,
            cache_write_input_tokens=None,
            cost_microunits=250,
            currency="USD",
        )

    with pytest.raises(ValueError, match="must not mix usage metrics with cost metrics"):
        observation(cost_microunits=250, currency="USD")

    with pytest.raises(ValueError, match="not a recognized OpenAI aggregate API endpoint"):
        observation(source_endpoint="/v1/organization/usage/embeddings")

    cost_only = observation(
        source_endpoint="/v1/organization/costs",
        window_start=DAY_START,
        window_end=DAY_END,
        observed_at=DAY_END + timedelta(seconds=2),
        granularity=ProviderObservationGranularity.DAY,
        group_by=("project_id", "api_key_id", "line_item"),
        model=None,
        request_count=None,
        input_tokens=None,
        output_tokens=None,
        cached_input_tokens=None,
        cache_write_input_tokens=None,
        cost_microunits=250,
        currency="USD",
    )
    assert cost_only.cost_microunits == 250
    assert cost_only.request_count is None
    assert cost_only.input_tokens is None


def test_aggregate_api_grouping_is_specific_to_its_endpoint():
    with pytest.raises(ValueError, match="dimensions unsupported by the declared OpenAI aggregate endpoint"):
        cost_observation(
            group_by=("project_id", "model"),
            group_dimensions=(),
        )

    with pytest.raises(ValueError, match="dimensions unsupported by the declared OpenAI aggregate endpoint"):
        observation(group_by=("line_item",))


def test_grouped_project_api_key_and_model_values_match_observation_identity():
    with pytest.raises(ValueError, match="Grouped project_id must match"):
        observation(
            group_dimensions=(
                ("project_id", "proj_different_001"),
                ("api_key_id", "key_example_001"),
                ("model", "gpt-test-model"),
            )
        )

    with pytest.raises(ValueError, match="Grouped api_key_id must match"):
        observation(
            scope=ProviderObservationScope.API_KEY,
            scope_reference="key_example_001",
            group_dimensions=(
                ("project_id", "proj_example_001"),
                ("api_key_id", "key_different_001"),
                ("model", "gpt-test-model"),
            )
        )

    with pytest.raises(ValueError, match="Top-level model must match"):
        observation(
            group_dimensions=(
                ("project_id", "proj_example_001"),
                ("api_key_id", "key_example_001"),
                ("model", "gpt-other-model"),
            )
        )


def test_console_export_observation_cannot_mix_activity_and_cost_metrics():
    with pytest.raises(ValueError, match="must not mix usage metrics with cost metrics"):
        observation(
            source=ProviderObservationSource.OFFICIAL_CONSOLE_EXPORT,
            source_endpoint="/dashboard/usage",
            cost_microunits=250,
            currency="USD",
        )


@pytest.mark.parametrize(
    "api_source",
    [
        OpenAIAPISource.AGENTS_API.value,
        OpenAIAPISource.UNLABELED.value,
        None,
    ],
)
def test_openai_api_source_grouping_preserves_documented_values(api_source):
    item = observation(
        group_by=("api_source",),
        group_dimensions=(("api_source", api_source),),
    )

    assert dict(item.group_dimensions)["api_source"] == api_source


@pytest.mark.parametrize("api_source", ["direct_api", "unknown", True])
def test_openai_api_source_grouping_rejects_unrecognized_labels(api_source):
    with pytest.raises(ValueError, match="unknown attribution is not inferred"):
        observation(
            group_by=("api_source",),
            group_dimensions=(("api_source", api_source),),
        )


def test_aggregate_observation_rejects_unsupported_grouping_and_duplicate_dimensions():
    with pytest.raises(ValueError, match="duplicate or unsupported"):
        observation(group_by=("model", "model"))
    with pytest.raises(ValueError, match="duplicate or unsupported"):
        observation(group_by=("request_id",))


def test_aggregate_observation_cannot_accept_request_level_identifiers():
    with pytest.raises(TypeError):
        ProviderUsageAggregateObservation(
            **observation().canonical_payload(),
            reservation_id="reservation-001",
        )
    with pytest.raises(TypeError):
        ProviderUsageAggregateObservation(
            **observation().canonical_payload(),
            provider_request_id="request-001",
        )


def test_capability_registry_rejects_unknown_providers():
    with pytest.raises(ValueError, match="openai, groq, or deepseek"):
        provider_observation_capabilities("unknown-provider")


def comparable_usage_observation(**overrides):
    values = {
        "group_dimensions": (
            ("project_id", "proj_example_001"),
            ("api_key_id", "key_example_001"),
            ("model", "gpt-test-model"),
        )
    }
    values.update(overrides)
    return observation(**values)


def cost_observation(**overrides):
    values = {
        "request_count": None,
        "input_tokens": None,
        "output_tokens": None,
        "cached_input_tokens": None,
        "cache_write_input_tokens": None,
        "source_endpoint": "/v1/organization/costs",
        "window_start": DAY_START,
        "window_end": DAY_END,
        "observed_at": DAY_END + timedelta(seconds=2),
        "granularity": ProviderObservationGranularity.DAY,
        "group_by": ("project_id", "api_key_id", "line_item"),
        "group_dimensions": (
            ("project_id", "proj_example_001"),
            ("api_key_id", "key_example_001"),
            ("line_item", "completions"),
        ),
        "model": None,
        "cost_microunits": 1250,
        "currency": "USD",
    }
    values.update(overrides)
    return observation(**values)


def test_official_openai_aggregate_windows_match_declared_utc_bucket_width():
    with pytest.raises(ValueError, match="must align to complete UTC buckets"):
        observation(
            window_start=NOW - timedelta(minutes=1) + timedelta(seconds=5),
        )

    with pytest.raises(ValueError, match="must align to complete UTC buckets"):
        observation(
            window_end=NOW + timedelta(seconds=1),
            observed_at=NOW + timedelta(seconds=2),
        )

    with pytest.raises(ValueError, match="requires minute, hour, or day granularity"):
        observation(granularity=ProviderObservationGranularity.CUSTOM)

    with pytest.raises(ValueError, match="requires daily granularity"):
        cost_observation(granularity=ProviderObservationGranularity.HOUR)

    valid_daily_cost = cost_observation()
    assert valid_daily_cost.window_start == DAY_START
    assert valid_daily_cost.window_end == DAY_END
    assert valid_daily_cost.granularity == ProviderObservationGranularity.DAY


def test_provider_observations_compare_across_sources_only_for_the_same_cell():
    left = comparable_usage_observation(
        observation_id="openai-aggregate-api-usage-001",
        observed_at=NOW + timedelta(seconds=2),
    )
    right = comparable_usage_observation(
        observation_id="openai-aggregate-export-usage-001",
        source=ProviderObservationSource.OFFICIAL_CONSOLE_EXPORT,
        source_reference="openai-console-export-20261129-001",
        source_endpoint="/dashboard/usage/activity-export",
        observed_at=NOW + timedelta(minutes=5),
    )

    result = assess_provider_observation_comparability(left, right)

    assert result.comparable is True
    assert result.reason_codes == ()
    assert result.left_observation_id == left.observation_id
    assert result.right_observation_id == right.observation_id
    # This is a comparison gate, not a merged total or a settlement receipt.
    assert not hasattr(result, "combined_metrics")
    assert not hasattr(result, "cost_microunits")


def test_provider_observation_window_mismatch_blocks_comparison():
    left = comparable_usage_observation(
        observation_id="openai-observation-window-left-001"
    )
    right = comparable_usage_observation(
        observation_id="openai-observation-window-right-001",
        window_start=NOW - timedelta(minutes=2),
    )

    result = assess_provider_observation_comparability(left, right)

    assert result.comparable is False
    assert result.reason_codes == (
        ProviderObservationComparisonReason.WINDOW_MISMATCH,
    )


def test_provider_observation_scope_and_granularity_mismatch_block_comparison():
    baseline = comparable_usage_observation(
        observation_id="openai-observation-scope-base-001"
    )
    different_scope = comparable_usage_observation(
        observation_id="openai-observation-scope-other-001",
        scope=ProviderObservationScope.ORGANIZATION,
        scope_reference="org_example_001",
    )
    different_reference = comparable_usage_observation(
        observation_id="openai-observation-scope-ref-001",
        scope_reference="proj_another_001",
        group_dimensions=(
            ("project_id", "proj_another_001"),
            ("api_key_id", "key_example_001"),
            ("model", "gpt-test-model"),
        ),
    )
    different_granularity = comparable_usage_observation(
        observation_id="openai-observation-granularity-001",
        granularity=ProviderObservationGranularity.HOUR,
        window_start=NOW - timedelta(hours=1),
        window_end=NOW,
    )

    assert ProviderObservationComparisonReason.SCOPE_MISMATCH in (
        assess_provider_observation_comparability(baseline, different_scope).reason_codes
    )
    assert ProviderObservationComparisonReason.SCOPE_REFERENCE_MISMATCH in (
        assess_provider_observation_comparability(baseline, different_reference).reason_codes
    )
    assert ProviderObservationComparisonReason.GRANULARITY_MISMATCH in (
        assess_provider_observation_comparability(baseline, different_granularity).reason_codes
    )


def test_provider_observation_grouping_and_model_mismatch_block_comparison():
    baseline = comparable_usage_observation(
        observation_id="openai-observation-group-base-001"
    )
    different_groups = comparable_usage_observation(
        observation_id="openai-observation-group-other-001",
        group_by=("project_id", "model"),
        group_dimensions=(
            ("project_id", "proj_example_001"),
            ("model", "gpt-test-model"),
        ),
    )
    different_model = comparable_usage_observation(
        observation_id="openai-observation-model-other-001",
        model="gpt-other-model",
        group_dimensions=(
            ("project_id", "proj_example_001"),
            ("api_key_id", "key_example_001"),
            ("model", "gpt-other-model"),
        ),
    )

    assert ProviderObservationComparisonReason.GROUPING_MISMATCH in (
        assess_provider_observation_comparability(baseline, different_groups).reason_codes
    )
    assert ProviderObservationComparisonReason.MODEL_MISMATCH in (
        assess_provider_observation_comparability(baseline, different_model).reason_codes
    )


def test_incomplete_provider_observation_cannot_be_compared_as_a_complete_snapshot():
    complete = comparable_usage_observation(
        observation_id="openai-observation-complete-001"
    )
    incomplete = comparable_usage_observation(
        observation_id="openai-observation-partial-001",
        retrieval_complete=False,
    )

    result = assess_provider_observation_comparability(complete, incomplete)

    assert result.comparable is False
    assert result.reason_codes == (
        ProviderObservationComparisonReason.INCOMPLETE_RETRIEVAL,
    )


def test_provider_observation_metric_family_and_coverage_must_match():
    usage = comparable_usage_observation(
        observation_id="openai-observation-usage-001"
    )
    cost = cost_observation(observation_id="openai-observation-cost-001")
    reduced_usage = comparable_usage_observation(
        observation_id="openai-observation-usage-partial-fields-001",
        request_count=None,
    )

    kind_result = assess_provider_observation_comparability(usage, cost)
    coverage_result = assess_provider_observation_comparability(usage, reduced_usage)
    explicit_zero = comparable_usage_observation(
        observation_id="openai-observation-request-zero-001",
        request_count=0,
    )
    absent_vs_zero = assess_provider_observation_comparability(
        reduced_usage, explicit_zero
    )

    assert ProviderObservationComparisonReason.METRIC_KIND_MISMATCH in kind_result.reason_codes
    assert ProviderObservationComparisonReason.METRIC_COVERAGE_MISMATCH in kind_result.reason_codes
    assert coverage_result.comparable is False
    assert coverage_result.reason_codes == (
        ProviderObservationComparisonReason.METRIC_COVERAGE_MISMATCH,
    )
    assert absent_vs_zero.reason_codes == (
        ProviderObservationComparisonReason.METRIC_COVERAGE_MISMATCH,
    )


def test_cost_observation_currency_must_match_before_comparison():
    usd = cost_observation(observation_id="openai-observation-usd-001")
    eur = cost_observation(
        observation_id="openai-observation-eur-001",
        currency="EUR",
    )

    result = assess_provider_observation_comparability(usd, eur)

    assert result.comparable is False
    assert result.reason_codes == (
        ProviderObservationComparisonReason.CURRENCY_MISMATCH,
    )


def test_comparison_rejects_missing_values_for_declared_group_dimensions():
    left = observation(observation_id="openai-observation-group-values-left-001")
    right = observation(observation_id="openai-observation-group-values-right-001")

    result = assess_provider_observation_comparability(left, right)

    assert result.comparable is False
    assert result.reason_codes == (
        ProviderObservationComparisonReason.GROUPING_VALUES_INCOMPLETE,
    )


def test_comparability_assessment_rejects_non_observation_inputs():
    valid = observation()
    with pytest.raises(ValueError, match="must both be ProviderUsageAggregateObservation"):
        assess_provider_observation_comparability(valid, object())


def test_exact_same_window_same_values_are_duplicate_candidates_without_resolution():
    left = comparable_usage_observation(
        observation_id="openai-duplicate-candidate-left-001",
        observed_at=NOW + timedelta(minutes=2),
    )
    right = comparable_usage_observation(
        observation_id="openai-duplicate-candidate-right-001",
        source_reference="openai-usage-query-20261129-002",
        observed_at=NOW + timedelta(minutes=3),
    )

    result = assess_provider_observation_overlap(left, right)

    assert result.window_relation == ProviderObservationWindowRelation.EXACT
    assert result.relationship == ProviderObservationOverlapKind.EXACT_DUPLICATE_CANDIDATE
    assert result.source_relation == ProviderObservationSourceRelation.SAME_SOURCE
    assert result.requires_source_precedence_review is False
    assert result.automatic_resolution_permitted is False
    with pytest.raises(ValueError, match="Automatic duplicate or overlap resolution is not permitted"):
        ProviderObservationOverlapAssessment(
            left_observation_id=result.left_observation_id,
            right_observation_id=result.right_observation_id,
            window_relation=result.window_relation,
            relationship=result.relationship,
            source_relation=result.source_relation,
            requires_source_precedence_review=False,
            automatic_resolution_permitted=True,
        )


def test_identical_cross_source_observations_require_precedence_review():
    left = comparable_usage_observation(
        observation_id="openai-api-duplicate-left-001",
    )
    right = comparable_usage_observation(
        observation_id="openai-export-duplicate-right-001",
        source=ProviderObservationSource.OFFICIAL_CONSOLE_EXPORT,
        source_reference="openai-console-export-20261129-002",
        source_endpoint="/dashboard/usage/activity-export",
    )

    result = assess_provider_observation_overlap(left, right)

    assert result.relationship == ProviderObservationOverlapKind.EXACT_DUPLICATE_CANDIDATE
    assert result.source_relation == ProviderObservationSourceRelation.DIFFERENT_SOURCE_UNCONFIGURED
    assert result.requires_source_precedence_review is True
    assert result.automatic_resolution_permitted is False


def test_partially_overlapping_windows_are_not_disjoint_or_additive():
    left = comparable_usage_observation(
        observation_id="openai-overlap-left-001",
        window_start=NOW - timedelta(minutes=1),
        window_end=NOW + timedelta(minutes=1),
        observed_at=NOW + timedelta(minutes=2),
    )
    right = comparable_usage_observation(
        observation_id="openai-overlap-right-001",
        window_start=NOW,
        window_end=NOW + timedelta(minutes=2),
        observed_at=NOW + timedelta(minutes=3),
    )

    result = assess_provider_observation_overlap(left, right)

    assert result.window_relation == ProviderObservationWindowRelation.PARTIAL_OVERLAP
    assert result.relationship == ProviderObservationOverlapKind.PARTIAL_OVERLAP
    assert result.automatic_resolution_permitted is False


def test_partial_cross_source_overlap_requires_precedence_review():
    left = comparable_usage_observation(
        observation_id="openai-cross-overlap-left-001",
        window_start=NOW - timedelta(minutes=1),
        window_end=NOW + timedelta(minutes=1),
        observed_at=NOW + timedelta(minutes=2),
    )
    right = comparable_usage_observation(
        observation_id="openai-cross-overlap-right-001",
        source=ProviderObservationSource.OFFICIAL_CONSOLE_EXPORT,
        source_reference="openai-console-export-overlap-001",
        source_endpoint="/dashboard/usage/activity-export",
        window_start=NOW,
        window_end=NOW + timedelta(minutes=2),
        observed_at=NOW + timedelta(minutes=3),
    )

    result = assess_provider_observation_overlap(left, right)

    assert result.relationship == ProviderObservationOverlapKind.PARTIAL_OVERLAP
    assert result.requires_source_precedence_review is True
    assert result.source_relation == ProviderObservationSourceRelation.DIFFERENT_SOURCE_UNCONFIGURED


def test_same_window_different_values_are_a_conflict_not_a_duplicate():
    left = comparable_usage_observation(
        observation_id="openai-window-conflict-left-001",
    )
    right = comparable_usage_observation(
        observation_id="openai-window-conflict-right-001",
        request_count=9,
    )

    result = assess_provider_observation_overlap(left, right)

    assert result.window_relation == ProviderObservationWindowRelation.EXACT
    assert result.relationship == ProviderObservationOverlapKind.SAME_WINDOW_CONFLICT
    assert result.automatic_resolution_permitted is False


def test_adjacent_half_open_windows_are_disjoint():
    left = comparable_usage_observation(
        observation_id="openai-adjacent-left-001",
        window_start=NOW - timedelta(minutes=1),
        window_end=NOW,
        observed_at=NOW + timedelta(seconds=1),
    )
    right = comparable_usage_observation(
        observation_id="openai-adjacent-right-001",
        window_start=NOW,
        window_end=NOW + timedelta(minutes=1),
        observed_at=NOW + timedelta(minutes=2),
    )

    result = assess_provider_observation_overlap(left, right)

    assert result.window_relation == ProviderObservationWindowRelation.DISJOINT
    assert result.relationship == ProviderObservationOverlapKind.DISJOINT
    assert result.requires_source_precedence_review is False


def test_incomplete_overlap_is_never_classified_as_duplicate():
    left = comparable_usage_observation(
        observation_id="openai-incomplete-overlap-left-001",
        retrieval_complete=False,
    )
    right = comparable_usage_observation(
        observation_id="openai-incomplete-overlap-right-001",
    )

    result = assess_provider_observation_overlap(left, right)

    assert result.relationship == ProviderObservationOverlapKind.INCOMPLETE_RETRIEVAL
    assert result.window_relation == ProviderObservationWindowRelation.EXACT
    assert result.automatic_resolution_permitted is False


def test_missing_group_dimensions_cannot_be_classified_as_duplicate():
    left = observation(observation_id="openai-incomplete-groups-left-001")
    right = observation(observation_id="openai-incomplete-groups-right-001")

    result = assess_provider_observation_overlap(left, right)

    assert result.relationship == ProviderObservationOverlapKind.INCOMPLETE_GROUPING
    assert result.requires_source_precedence_review is False
    assert result.automatic_resolution_permitted is False


def test_pairwise_overlap_requires_matching_known_query_filter_provenance():
    first = comparable_usage_observation(
        observation_id="openai-overlap-filter-a-001",
        source_filter_sha256="a" * 64,
    )
    changed_filter = comparable_usage_observation(
        observation_id="openai-overlap-filter-b-001",
        source_filter_sha256="b" * 64,
    )
    unknown_filter = comparable_usage_observation(
        observation_id="openai-overlap-filter-c-001",
        source_filter_sha256=None,
    )

    changed = assess_provider_observation_overlap(first, changed_filter)
    unknown = assess_provider_observation_overlap(first, unknown_filter)

    assert changed.relationship == ProviderObservationOverlapKind.DIFFERENT_CELL
    assert changed.requires_source_precedence_review is False
    assert unknown.relationship == ProviderObservationOverlapKind.INCOMPLETE_QUERY_FILTER_PROVENANCE
    assert unknown.requires_source_precedence_review is False
    assert unknown.automatic_resolution_permitted is False


def test_overlap_assessment_does_not_compare_different_cells_or_invalid_inputs():
    left = comparable_usage_observation(
        observation_id="openai-different-cell-left-001",
    )
    other_project = comparable_usage_observation(
        observation_id="openai-different-cell-right-001",
        scope_reference="proj_other_001",
        group_dimensions=(
            ("project_id", "proj_other_001"),
            ("api_key_id", "key_example_001"),
            ("model", "gpt-test-model"),
        ),
    )

    assert (
        assess_provider_observation_overlap(left, other_project).relationship
        == ProviderObservationOverlapKind.DIFFERENT_CELL
    )
    with pytest.raises(ValueError, match="must both be ProviderUsageAggregateObservation"):
        assess_provider_observation_overlap(left, object())


def test_aggregate_observation_journal_round_trips_after_reopen(tmp_path):
    from ai_company.llm.provider_observations import ProviderUsageObservationJournal

    path = str(tmp_path / "aggregate-observations.sqlite3")
    first = ProviderUsageObservationJournal(path)
    saved = first.record(observation(), recorded_by="configured-owner", now=NOW + timedelta(seconds=5))
    assert saved["created"] is True
    assert saved["integrity_status"] == "valid"
    assert saved["settlement_eligible"] is False
    assert saved["source_authenticated"] is False
    assert saved["independently_verified"] is False
    assert saved["request_level_evidence"] is False

    reopened = ProviderUsageObservationJournal(path)
    loaded = reopened.get("openai-aggregate-observation-001")
    assert loaded is not None
    assert loaded["integrity_status"] == "valid"
    assert loaded["source_authenticated"] is False
    assert loaded["independently_verified"] is False
    assert loaded["request_level_evidence"] is False
    assert loaded["observation"]["request_count"] == 4
    assert loaded["observation"]["window_start"] == (NOW - timedelta(minutes=1)).isoformat().replace("+00:00", "Z")


def test_aggregate_observation_journal_is_idempotent_for_identical_observation_id(tmp_path):
    from ai_company.llm.provider_observations import ProviderUsageObservationJournal

    journal = ProviderUsageObservationJournal(str(tmp_path / "aggregate-idempotent.sqlite3"))
    item = observation()
    first = journal.record(item, recorded_by="configured-owner", now=NOW + timedelta(seconds=5))
    replay = journal.record(item, recorded_by="configured-owner", now=NOW + timedelta(seconds=10))

    assert first["created"] is True
    assert replay["created"] is False
    assert replay["recorded_at"] == first["recorded_at"]
    assert journal.list() and len(journal.list()) == 1


def test_aggregate_observation_journal_rejects_same_id_with_different_payload(tmp_path):
    from ai_company.llm.provider_observations import (
        ProviderUsageObservationConflict,
        ProviderUsageObservationJournal,
    )

    journal = ProviderUsageObservationJournal(str(tmp_path / "aggregate-conflict.sqlite3"))
    journal.record(observation(), recorded_by="configured-owner", now=NOW + timedelta(seconds=5))
    changed = observation(request_count=5)

    with pytest.raises(ProviderUsageObservationConflict, match="different"):
        journal.record(changed, recorded_by="configured-owner", now=NOW + timedelta(seconds=6))


def test_aggregate_observation_journal_enforces_ordinary_sql_immutability(tmp_path):
    import sqlite3
    from ai_company.llm.provider_observations import ProviderUsageObservationJournal

    path = str(tmp_path / "aggregate-immutable.sqlite3")
    journal = ProviderUsageObservationJournal(path)
    journal.record(observation(), recorded_by="configured-owner", now=NOW + timedelta(seconds=5))

    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        with journal._connect() as connection:
            connection.execute(
                "UPDATE provider_usage_aggregate_observations SET payload_json='{}' "
                "WHERE observation_id=?",
                ("openai-aggregate-observation-001",),
            )
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        with journal._connect() as connection:
            connection.execute(
                "DELETE FROM provider_usage_aggregate_observations WHERE observation_id=?",
                ("openai-aggregate-observation-001",),
            )


def test_aggregate_observation_journal_detects_record_digest_tampering(tmp_path):
    from ai_company.llm.provider_observations import ProviderUsageObservationJournal

    path = str(tmp_path / "aggregate-tamper.sqlite3")
    journal = ProviderUsageObservationJournal(path)
    journal.record(observation(), recorded_by="configured-owner", now=NOW + timedelta(seconds=5))
    with journal._connect() as connection:
        connection.execute(
            "DROP TRIGGER provider_usage_aggregate_observations_no_update"
        )
        connection.execute(
            "UPDATE provider_usage_aggregate_observations SET recorded_by=? "
            "WHERE observation_id=?",
            ("attacker", "openai-aggregate-observation-001"),
        )

    damaged = journal.get("openai-aggregate-observation-001")
    assert damaged is not None
    assert damaged["integrity_status"] == "invalid"
    assert damaged["observation"] is None
    assert damaged["settlement_eligible"] is False


def test_incomplete_aggregate_pages_are_preserved_as_incomplete_not_zero_usage(tmp_path):
    from ai_company.llm.provider_observations import ProviderUsageObservationJournal

    journal = ProviderUsageObservationJournal(str(tmp_path / "aggregate-incomplete.sqlite3"))
    incomplete = observation(
        observation_id="openai-aggregate-incomplete-001",
        request_count=None,
        input_tokens=None,
        output_tokens=None,
        cached_input_tokens=None,
        cache_write_input_tokens=None,
        source_endpoint="/v1/organization/costs",
        window_start=DAY_START,
        window_end=DAY_END,
        observed_at=DAY_END + timedelta(seconds=2),
        granularity=ProviderObservationGranularity.DAY,
        group_by=("project_id", "api_key_id", "line_item"),
        model=None,
        cost_microunits=0,
        currency="USD",
        pages_retrieved=1,
        retrieval_complete=False,
    )
    saved = journal.record(
        incomplete,
        recorded_by="configured-owner",
        now=NOW + timedelta(seconds=5),
    )
    assert saved["integrity_status"] == "valid"
    assert saved["retrieval_complete"] is False
    assert saved["observation"]["request_count"] is None
    assert saved["observation"]["input_tokens"] is None


def test_aggregate_observation_journal_validates_actor_and_list_filters(tmp_path):
    from ai_company.llm.provider_observations import ProviderUsageObservationJournal

    journal = ProviderUsageObservationJournal(str(tmp_path / "aggregate-actors.sqlite3"))
    with pytest.raises(ValueError, match="actor identifier"):
        journal.record(observation(), recorded_by="invalid owner!")
    journal.record(observation(), recorded_by="configured-owner", now=NOW + timedelta(seconds=5))
    assert len(journal.list(provider="openai")) == 1
    with pytest.raises(ValueError, match="openai, groq, or deepseek"):
        journal.list(provider="invalid-provider")
    with pytest.raises(ValueError, match="between 1 and 1000"):
        journal.list(limit=True)


def test_aggregate_observation_requires_a_documented_aggregate_usage_api():
    with pytest.raises(ValueError, match="no documented aggregate usage API"):
        observation(
            provider="deepseek",
            source=ProviderObservationSource.OFFICIAL_API,
            source_endpoint="/v1/user/balance",
        )


def test_source_query_and_filter_fingerprints_are_validated_and_canonicalized():
    value = observation(
        source_query_sha256="a" * 64,
        source_filter_sha256="b" * 64,
    )
    assert value.canonical_payload()["source_query_sha256"] == "a" * 64
    assert value.canonical_payload()["source_filter_sha256"] == "b" * 64

    for field in ("source_query_sha256", "source_filter_sha256"):
        for invalid in ("A" * 64, "a" * 63, "g" * 64, 123):
            with pytest.raises(ValueError, match="lowercase SHA-256 hex digest"):
                observation(**{field: invalid})


def test_comparison_requires_matching_known_source_filter_fingerprints():
    first = comparable_usage_observation(
        observation_id="openai-filter-fingerprint-a-001",
        source_filter_sha256="a" * 64,
    )
    matching = comparable_usage_observation(
        observation_id="openai-filter-fingerprint-b-001",
        source_filter_sha256="a" * 64,
    )
    different = comparable_usage_observation(
        observation_id="openai-filter-fingerprint-c-001",
        source_filter_sha256="b" * 64,
    )
    unknown = comparable_usage_observation(
        observation_id="openai-filter-fingerprint-d-001",
        source_filter_sha256=None,
    )

    assert assess_provider_observation_comparability(first, matching).comparable is True
    assert assess_provider_observation_comparability(first, different).reason_codes == (
        ProviderObservationComparisonReason.QUERY_FILTER_MISMATCH,
    )
    assert assess_provider_observation_comparability(first, unknown).reason_codes == (
        ProviderObservationComparisonReason.QUERY_FILTER_PROVENANCE_UNKNOWN,
    )


def test_aggregate_journal_round_trips_source_query_fingerprint(tmp_path):
    from ai_company.llm.provider_observations import ProviderUsageObservationJournal

    journal = ProviderUsageObservationJournal(str(tmp_path / "query-fingerprint.sqlite3"))
    item = observation(
        observation_id="openai-query-fingerprint-001",
        source_query_sha256="b" * 64,
    )
    saved = journal.record(item, recorded_by="configured-owner", now=NOW + timedelta(seconds=5))
    loaded = journal.get(item.observation_id)

    assert saved["integrity_status"] == "valid"
    assert loaded is not None
    assert loaded["integrity_status"] == "valid"
    assert loaded["observation"]["source_query_sha256"] == "b" * 64
    assert loaded["observation"]["source_filter_sha256"] == "f" * 64

    changed = observation(
        observation_id=item.observation_id,
        source_query_sha256="c" * 64,
    )
    from ai_company.llm.provider_observations import ProviderUsageObservationConflict
    with pytest.raises(ProviderUsageObservationConflict, match="different"):
        journal.record(changed, recorded_by="configured-owner", now=NOW + timedelta(seconds=6))


def test_group_dimensions_are_validated_and_canonicalized():
    value = observation(
        group_dimensions=(
            ("project_id", "proj_example_001"),
            ("api_key_id", None),
            ("model", "gpt-test-model"),
        )
    )
    assert value.canonical_payload()["group_dimensions"] == [
        ["project_id", "proj_example_001"],
        ["api_key_id", None],
        ["model", "gpt-test-model"],
    ]

    with pytest.raises(ValueError, match="members of group_by"):
        observation(group_dimensions=(("line_item", "some item"),))
    with pytest.raises(ValueError, match="unique members"):
        observation(group_dimensions=(("model", "first"), ("model", "second")))


def test_aggregate_journal_reads_legacy_payload_without_group_dimensions(tmp_path):
    import hashlib
    import json
    from ai_company.llm.provider_observations import ProviderUsageObservationJournal

    path = str(tmp_path / "legacy-aggregate.sqlite3")
    journal = ProviderUsageObservationJournal(path)
    item = observation()
    legacy_payload = item.canonical_payload()
    legacy_payload.pop("group_dimensions")
    legacy_payload.pop("source_query_sha256")
    legacy_payload.pop("source_filter_sha256")
    legacy_payload.pop("provenance")
    payload_json = json.dumps(
        legacy_payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    )
    content_sha256 = hashlib.sha256(payload_json.encode("utf-8")).hexdigest()
    actor = "configured-owner"
    recorded_at = (NOW + timedelta(seconds=5)).isoformat().replace("+00:00", "Z")
    envelope = json.dumps(
        {"observation": legacy_payload, "recorded_by": actor, "recorded_at": recorded_at},
        sort_keys=True, separators=(",", ":"), ensure_ascii=True,
    )
    record_sha256 = hashlib.sha256(envelope.encode("utf-8")).hexdigest()

    with journal._connect() as connection:
        connection.execute(
            """INSERT INTO provider_usage_aggregate_observations(
                observation_id,provider,scope,scope_reference,granularity,window_start,
                window_end,retrieval_complete,payload_json,content_sha256,recorded_by,
                recorded_at,record_sha256
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                item.observation_id, item.provider, item.scope.value, item.scope_reference,
                item.granularity.value,
                item.window_start.isoformat().replace("+00:00", "Z"),
                item.window_end.isoformat().replace("+00:00", "Z"),
                int(item.retrieval_complete), payload_json, content_sha256, actor,
                recorded_at, record_sha256,
            ),
        )

    loaded = journal.get(item.observation_id)
    assert loaded is not None
    assert loaded["integrity_status"] == "valid"
    assert loaded["observation"]["group_dimensions"] == []
    assert loaded["observation"]["source_query_sha256"] is None
    assert loaded["observation"]["source_filter_sha256"] is None
    assert loaded["observation"]["provenance"] == ProviderObservationProvenance.LEGACY_UNKNOWN.value





def test_aggregate_journal_reads_intermediate_payload_without_query_fingerprint(tmp_path):
    import hashlib
    import json
    from ai_company.llm.provider_observations import ProviderUsageObservationJournal

    path = str(tmp_path / "intermediate-aggregate.sqlite3")
    journal = ProviderUsageObservationJournal(path)
    item = observation(
        observation_id="openai-intermediate-aggregate-001",
        group_dimensions=(
            ("project_id", "proj_example_001"),
            ("api_key_id", None),
            ("model", "gpt-test-model"),
        ),
    )
    legacy_payload = item.canonical_payload()
    legacy_payload.pop("source_query_sha256")
    legacy_payload.pop("source_filter_sha256")
    legacy_payload.pop("provenance")
    payload_json = json.dumps(
        legacy_payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    )
    content_sha256 = hashlib.sha256(payload_json.encode("utf-8")).hexdigest()
    actor = "configured-owner"
    recorded_at = (NOW + timedelta(seconds=5)).isoformat().replace("+00:00", "Z")
    envelope = json.dumps(
        {"observation": legacy_payload, "recorded_by": actor, "recorded_at": recorded_at},
        sort_keys=True, separators=(",", ":"), ensure_ascii=True,
    )
    record_sha256 = hashlib.sha256(envelope.encode("utf-8")).hexdigest()

    with journal._connect() as connection:
        connection.execute(
            """INSERT INTO provider_usage_aggregate_observations(
                observation_id,provider,scope,scope_reference,granularity,window_start,
                window_end,retrieval_complete,payload_json,content_sha256,recorded_by,
                recorded_at,record_sha256
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                item.observation_id, item.provider, item.scope.value, item.scope_reference,
                item.granularity.value,
                item.window_start.isoformat().replace("+00:00", "Z"),
                item.window_end.isoformat().replace("+00:00", "Z"),
                int(item.retrieval_complete), payload_json, content_sha256, actor,
                recorded_at, record_sha256,
            ),
        )

    loaded = journal.get(item.observation_id)
    assert loaded is not None
    assert loaded["integrity_status"] == "valid"
    assert loaded["observation"]["group_dimensions"] == [
        ["project_id", "proj_example_001"],
        ["api_key_id", None],
        ["model", "gpt-test-model"],
    ]
    assert loaded["observation"]["source_query_sha256"] is None
    assert loaded["observation"]["source_filter_sha256"] is None
    assert loaded["observation"]["provenance"] == ProviderObservationProvenance.LEGACY_UNKNOWN.value


def test_aggregate_journal_round_trips_group_dimension_values(tmp_path):
    from ai_company.llm.provider_observations import ProviderUsageObservationJournal

    journal = ProviderUsageObservationJournal(str(tmp_path / "group-values.sqlite3"))
    item = observation(
        group_dimensions=(
            ("project_id", "proj_example_001"),
            ("api_key_id", None),
            ("model", "gpt-test-model"),
        )
    )
    saved = journal.record(item, recorded_by="configured-owner", now=NOW + timedelta(seconds=5))
    loaded = journal.get(item.observation_id)

    assert saved["integrity_status"] == "valid"
    assert loaded is not None
    assert loaded["integrity_status"] == "valid"
    assert loaded["observation"]["group_dimensions"] == [
        ["project_id", "proj_example_001"],
        ["api_key_id", None],
        ["model", "gpt-test-model"],
    ]


def test_groq_prometheus_rate_api_is_not_misclassified_as_bucketed_usage():
    assert (
        ProviderObservationCapability.PROMETHEUS_METRICS_API
        in provider_observation_capabilities("groq")
    )
    with pytest.raises(ValueError, match="no documented aggregate usage API"):
        observation(
            provider="groq",
            source_reference="groq-enterprise-metrics-query-001",
            source_endpoint="/v1/metrics/prometheus/api/v1/query_range",
        )


def test_deepseek_balance_api_does_not_authorize_aggregate_spend_or_usage():
    capabilities = provider_observation_capabilities("deepseek")
    assert ProviderObservationCapability.ACCOUNT_BALANCE_API in capabilities
    assert ProviderObservationCapability.AGGREGATE_USAGE_API not in capabilities
    assert ProviderObservationCapability.AGGREGATE_COST_API not in capabilities

    with pytest.raises(ValueError, match="no documented aggregate cost API"):
        observation(
            provider="deepseek",
            source_reference="deepseek-balance-query-001",
            source_endpoint="/user/balance",
            request_count=None,
            input_tokens=None,
            output_tokens=None,
            cached_input_tokens=None,
            cache_write_input_tokens=None,
            cost_microunits=1250,
            currency="USD",
        )

@pytest.mark.parametrize(
    "source",
    [
        ProviderObservationSource.OFFICIAL_API,
        ProviderObservationSource.OFFICIAL_CONSOLE_EXPORT,
    ],
)
@pytest.mark.parametrize(
    "provider,metrics,error",
    [
        (
            "groq",
            {"request_count": 4, "cost_microunits": None, "currency": None},
            "no documented aggregate usage API or console-export capability",
        ),
        (
            "groq",
            {
                "request_count": None,
                "input_tokens": None,
                "output_tokens": None,
                "cached_input_tokens": None,
                "cache_write_input_tokens": None,
                "cost_microunits": 1250,
                "currency": "USD",
            },
            "no documented aggregate cost API or console-export capability",
        ),
        (
            "deepseek",
            {"request_count": 4, "cost_microunits": None, "currency": None},
            "no documented aggregate usage API or console-export capability",
        ),
        (
            "deepseek",
            {
                "request_count": None,
                "input_tokens": None,
                "output_tokens": None,
                "cached_input_tokens": None,
                "cache_write_input_tokens": None,
                "cost_microunits": 1250,
                "currency": "USD",
            },
            "no documented aggregate cost API or console-export capability",
        ),
    ],
)
def test_aggregate_capability_checks_cannot_be_bypassed_by_source_label(
    source, provider, metrics, error
):
    with pytest.raises(ValueError, match=error):
        observation(
            provider=provider,
            source=source,
            source_reference="provider-console-export-001",
            source_endpoint="/console/export",
            **metrics,
        )


def test_openai_capability_allows_official_console_export_source():
    value = observation(
        source=ProviderObservationSource.OFFICIAL_CONSOLE_EXPORT,
        source_reference="openai-console-export-001",
        source_endpoint="/console/export",
    )
    assert value.provider == "openai"
    assert value.settlement_eligible is False

def test_aggregate_observation_journal_orders_subsecond_record_times_exactly(tmp_path):
    from ai_company.llm.provider_observations import ProviderUsageObservationJournal

    journal = ProviderUsageObservationJournal(str(tmp_path / "aggregate-subsecond-order.sqlite3"))
    later = NOW + timedelta(microseconds=1)
    earlier = NOW

    journal.record(
        observation(observation_id="openai-aggregate-record-later-001"),
        recorded_by="configured-owner",
        now=later,
    )
    journal.record(
        observation(observation_id="openai-aggregate-record-earlier-001"),
        recorded_by="configured-owner",
        now=earlier,
    )

    latest = journal.list(provider="openai", limit=1)

    assert len(latest) == 1
    assert latest[0]["observation"]["observation_id"] == "openai-aggregate-record-later-001"
    assert latest[0]["recorded_at"].endswith(".000001Z")



def test_collection_requires_known_identical_source_filter_provenance():
    first = comparable_usage_observation(
        observation_id="openai-collection-filter-a-001",
        source_filter_sha256="a" * 64,
    )
    different_filter = comparable_usage_observation(
        observation_id="openai-collection-filter-b-001",
        source_filter_sha256="b" * 64,
        window_start=NOW,
        window_end=NOW + timedelta(minutes=1),
        observed_at=NOW + timedelta(minutes=2),
    )
    unknown_filter = comparable_usage_observation(
        observation_id="openai-collection-filter-unknown-001",
        source_filter_sha256=None,
    )

    with pytest.raises(ValueError, match="same semantic reporting cell"):
        assess_provider_observation_collection(
            (first, different_filter),
            target_window_start=NOW - timedelta(minutes=1),
            target_window_end=NOW + timedelta(minutes=1),
        )
    with pytest.raises(ValueError, match="known source_filter_sha256"):
        assess_provider_observation_collection(
            (unknown_filter,),
            target_window_start=NOW - timedelta(minutes=1),
            target_window_end=NOW,
        )


def test_collection_scan_reports_all_pairs_and_duplicate_candidate_groups():
    first = comparable_usage_observation(
        observation_id="openai-collection-duplicate-a-001",
    )
    second = comparable_usage_observation(
        observation_id="openai-collection-duplicate-b-001",
        source=ProviderObservationSource.OFFICIAL_CONSOLE_EXPORT,
        source_reference="openai-console-duplicate-b-001",
        source_endpoint="/dashboard/usage/activity-export",
    )
    third = comparable_usage_observation(
        observation_id="openai-collection-duplicate-c-001",
        source_reference="openai-api-duplicate-c-001",
    )
    conflict = comparable_usage_observation(
        observation_id="openai-collection-conflict-d-001",
        source_reference="openai-api-conflict-d-001",
        request_count=9,
    )

    result = assess_provider_observation_collection(
        (first, second, third, conflict),
        target_window_start=NOW - timedelta(minutes=1),
        target_window_end=NOW,
    )

    expected_group = tuple(
        sorted((first.observation_id, second.observation_id, third.observation_id))
    )
    assert result.observation_ids == (
        first.observation_id,
        second.observation_id,
        third.observation_id,
        conflict.observation_id,
    )
    assert result.pair_count == 6
    assert len(result.duplicate_candidate_pairs) == 3
    assert len(result.conflict_pairs) == 3
    assert result.duplicate_candidate_groups == (expected_group,)
    assert len(result.source_precedence_review_pairs) == 3
    assert result.automatic_resolution_permitted is False


def test_collection_coverage_merges_touching_windows_and_reports_target_gaps():
    first = comparable_usage_observation(
        observation_id="openai-coverage-first-001",
        window_start=NOW - timedelta(minutes=2),
        window_end=NOW - timedelta(minutes=1),
        observed_at=NOW + timedelta(seconds=2),
    )
    touching = comparable_usage_observation(
        observation_id="openai-coverage-touching-001",
        window_start=NOW - timedelta(minutes=1),
        window_end=NOW,
        observed_at=NOW + timedelta(seconds=2),
    )
    later = comparable_usage_observation(
        observation_id="openai-coverage-later-001",
        window_start=NOW - timedelta(minutes=1),
        window_end=NOW + timedelta(minutes=1),
        observed_at=NOW + timedelta(minutes=2),
    )

    result = assess_provider_observation_collection(
        (first, touching, later),
        target_window_start=NOW - timedelta(minutes=3),
        target_window_end=NOW + timedelta(minutes=2),
    )

    assert result.coverage_complete is False
    assert result.coverage_gaps == (
        ProviderObservationCoverageGap(NOW - timedelta(minutes=3), NOW - timedelta(minutes=2)),
        ProviderObservationCoverageGap(NOW + timedelta(minutes=1), NOW + timedelta(minutes=2)),
    )
    assert result.duplicate_candidate_groups == ()
    assert result.pair_count == 3


def test_incomplete_observations_are_flagged_and_never_close_coverage_gaps():
    complete = comparable_usage_observation(
        observation_id="openai-coverage-complete-001",
        window_start=NOW - timedelta(minutes=1),
        window_end=NOW,
        observed_at=NOW + timedelta(seconds=2),
    )
    incomplete = comparable_usage_observation(
        observation_id="openai-coverage-incomplete-001",
        window_start=NOW,
        window_end=NOW + timedelta(minutes=1),
        observed_at=NOW + timedelta(minutes=2),
        retrieval_complete=False,
    )

    result = assess_provider_observation_collection(
        (complete, incomplete),
        target_window_start=NOW - timedelta(minutes=1),
        target_window_end=NOW + timedelta(minutes=2),
    )

    assert result.incomplete_observation_ids == (incomplete.observation_id,)
    assert (
        result.incomplete_retrieval_pairs[0].relationship
        == ProviderObservationOverlapKind.INCOMPLETE_RETRIEVAL
    )
    assert result.coverage_gaps == (
        ProviderObservationCoverageGap(NOW, NOW + timedelta(minutes=2)),
    )
    assert result.coverage_complete is False


def test_collection_preserves_cross_source_partial_overlap_for_precedence_review():
    api = comparable_usage_observation(
        observation_id="openai-collection-api-overlap-001",
        window_start=NOW - timedelta(minutes=2),
        window_end=NOW,
        observed_at=NOW + timedelta(seconds=2),
    )
    export = comparable_usage_observation(
        observation_id="openai-collection-export-overlap-001",
        source=ProviderObservationSource.OFFICIAL_CONSOLE_EXPORT,
        source_reference="openai-console-overlap-001",
        source_endpoint="/dashboard/usage/activity-export",
        window_start=NOW - timedelta(minutes=1),
        window_end=NOW + timedelta(minutes=1),
        observed_at=NOW + timedelta(minutes=2),
    )

    result = assess_provider_observation_collection(
        (api, export),
        target_window_start=NOW - timedelta(minutes=2),
        target_window_end=NOW + timedelta(minutes=1),
    )

    assert len(result.partial_overlap_pairs) == 1
    assert len(result.source_precedence_review_pairs) == 1
    assert (
        result.source_precedence_review_pairs[0].source_relation
        == ProviderObservationSourceRelation.DIFFERENT_SOURCE_UNCONFIGURED
    )
    assert result.automatic_resolution_permitted is False


def test_collection_rejects_different_cells_and_incomplete_group_identity():
    original = comparable_usage_observation(
        observation_id="openai-collection-cell-left-001",
    )
    other_project = comparable_usage_observation(
        observation_id="openai-collection-cell-right-001",
        scope_reference="proj_other_001",
        group_dimensions=(
            ("project_id", "proj_other_001"),
            ("api_key_id", "key_example_001"),
            ("model", "gpt-test-model"),
        ),
    )

    with pytest.raises(ValueError, match="same semantic reporting cell"):
        assess_provider_observation_collection(
            (original, other_project),
            target_window_start=NOW - timedelta(minutes=1),
            target_window_end=NOW,
        )

    unknown_group = comparable_usage_observation(
        observation_id="openai-collection-cell-unknown-001",
        group_dimensions=(
            ("project_id", "proj_example_001"),
            ("api_key_id", None),
            ("model", "gpt-test-model"),
        ),
    )
    with pytest.raises(ValueError, match="non-null returned value"):
        assess_provider_observation_collection(
            (unknown_group,),
            target_window_start=NOW - timedelta(minutes=1),
            target_window_end=NOW,
        )


def test_collection_rejects_duplicate_ids_unbounded_size_and_mutable_inputs():
    first = comparable_usage_observation(
        observation_id="openai-collection-validation-a-001",
    )
    with pytest.raises(ValueError, match="IDs must be unique"):
        assess_provider_observation_collection(
            (first, first),
            target_window_start=NOW - timedelta(minutes=1),
            target_window_end=NOW,
        )
    with pytest.raises(ValueError, match="immutable tuple"):
        assess_provider_observation_collection(
            [first],
            target_window_start=NOW - timedelta(minutes=1),
            target_window_end=NOW,
        )

    oversized = tuple(
        comparable_usage_observation(
            observation_id=f"openai-collection-limit-{index:03d}",
            source_reference=f"openai-collection-query-{index:03d}",
        )
        for index in range(101)
    )
    with pytest.raises(ValueError, match="1-100 items"):
        assess_provider_observation_collection(
            oversized,
            target_window_start=NOW - timedelta(minutes=1),
            target_window_end=NOW,
        )


def test_collection_requires_a_valid_explicit_target_interval():
    item = comparable_usage_observation(
        observation_id="openai-collection-window-validation-001",
    )
    with pytest.raises(ValueError, match="timezone offset"):
        assess_provider_observation_collection(
            (item,),
            target_window_start=datetime(2026, 11, 29, 1, 0),
            target_window_end=NOW,
        )
    with pytest.raises(ValueError, match="later than target_window_start"):
        assess_provider_observation_collection(
            (item,),
            target_window_start=NOW,
            target_window_end=NOW,
        )


def test_collection_assessment_constructor_rejects_automatic_resolution():
    item = comparable_usage_observation(
        observation_id="openai-collection-constructor-001",
    )
    result = assess_provider_observation_collection(
        (item,),
        target_window_start=NOW - timedelta(minutes=1),
        target_window_end=NOW,
    )

    with pytest.raises(ValueError, match="Automatic collection resolution"):
        ProviderObservationCollectionAssessment(
            observation_ids=result.observation_ids,
            target_window_start=result.target_window_start,
            target_window_end=result.target_window_end,
            pair_assessments=result.pair_assessments,
            coverage_gaps=result.coverage_gaps,
            incomplete_observation_ids=result.incomplete_observation_ids,
            automatic_resolution_permitted=True,
        )



def test_single_observation_can_be_a_structural_partition_without_authorizing_rollup():
    item = comparable_usage_observation(
        observation_id="openai-partition-single-001",
        window_start=NOW - timedelta(minutes=1),
        window_end=NOW,
    )

    result = assess_provider_observation_partition(
        (item,),
        target_window_start=NOW - timedelta(minutes=1),
        target_window_end=NOW,
    )

    assert result.partition_structure_complete is True
    assert result.blockers == ()
    assert result.source_authenticated is False
    assert result.automatic_rollup_permitted is False


def test_adjacent_complete_windows_form_a_gap_free_half_open_partition():
    first = comparable_usage_observation(
        observation_id="openai-partition-adjacent-a-001",
        source_reference="openai-partition-query-a-001",
        window_start=NOW - timedelta(minutes=2),
        window_end=NOW - timedelta(minutes=1),
        observed_at=NOW + timedelta(seconds=2),
    )
    second = comparable_usage_observation(
        observation_id="openai-partition-adjacent-b-001",
        source_reference="openai-partition-query-b-001",
        window_start=NOW - timedelta(minutes=1),
        window_end=NOW,
        observed_at=NOW + timedelta(seconds=2),
    )

    result = assess_provider_observation_partition(
        (first, second),
        target_window_start=NOW - timedelta(minutes=2),
        target_window_end=NOW,
    )

    assert result.partition_structure_complete is True
    assert result.collection.coverage_complete is True
    assert result.collection.pair_assessments[0].relationship == ProviderObservationOverlapKind.DISJOINT
    assert result.automatic_rollup_permitted is False


def test_partition_reports_incomplete_retrieval_and_its_resulting_coverage_gap():
    complete = comparable_usage_observation(
        observation_id="openai-partition-complete-001",
        window_start=NOW - timedelta(minutes=2),
        window_end=NOW - timedelta(minutes=1),
        observed_at=NOW + timedelta(seconds=2),
    )
    incomplete = comparable_usage_observation(
        observation_id="openai-partition-incomplete-001",
        source_reference="openai-partition-incomplete-query-001",
        window_start=NOW - timedelta(minutes=1),
        window_end=NOW,
        observed_at=NOW + timedelta(seconds=2),
        retrieval_complete=False,
    )

    result = assess_provider_observation_partition(
        (complete, incomplete),
        target_window_start=NOW - timedelta(minutes=2),
        target_window_end=NOW,
    )

    assert result.partition_structure_complete is False
    assert ProviderObservationPartitionBlocker.INCOMPLETE_RETRIEVAL in result.blockers
    assert ProviderObservationPartitionBlocker.COVERAGE_GAP in result.blockers
    assert result.collection.incomplete_observation_ids == (incomplete.observation_id,)


def test_partition_rejects_duplicate_conflict_and_partial_overlap_candidates():
    exact_start = NOW - timedelta(minutes=2)
    exact_end = NOW
    base = comparable_usage_observation(
        observation_id="openai-partition-classify-a-001",
        window_start=exact_start,
        window_end=exact_end,
    )
    cases = (
        (
            comparable_usage_observation(
                observation_id="openai-partition-duplicate-b-001",
                source_reference="openai-partition-duplicate-query-001",
                window_start=exact_start,
                window_end=exact_end,
            ),
            ProviderObservationPartitionBlocker.DUPLICATE_CANDIDATE,
        ),
        (
            comparable_usage_observation(
                observation_id="openai-partition-conflict-b-001",
                source_reference="openai-partition-conflict-query-001",
                window_start=exact_start,
                window_end=exact_end,
                request_count=9,
            ),
            ProviderObservationPartitionBlocker.SAME_WINDOW_CONFLICT,
        ),
        (
            comparable_usage_observation(
                observation_id="openai-partition-overlap-b-001",
                source_reference="openai-partition-overlap-query-001",
                window_start=NOW - timedelta(minutes=1),
                window_end=NOW + timedelta(minutes=1),
                observed_at=NOW + timedelta(minutes=1, seconds=1),
            ),
            ProviderObservationPartitionBlocker.PARTIAL_OVERLAP,
        ),
    )

    for candidate, expected_blocker in cases:
        target_start = min(base.window_start, candidate.window_start)
        target_end = max(base.window_end, candidate.window_end)
        result = assess_provider_observation_partition(
            (base, candidate),
            target_window_start=target_start,
            target_window_end=target_end,
        )
        assert result.partition_structure_complete is False
        assert expected_blocker in result.blockers
        assert result.automatic_rollup_permitted is False


def test_partition_rejects_mixed_acquisition_sources_or_endpoints():
    first = comparable_usage_observation(
        observation_id="openai-partition-source-a-001",
        source=ProviderObservationSource.OFFICIAL_CONSOLE_EXPORT,
        source_reference="openai-partition-console-a-001",
        source_endpoint="/dashboard/usage/activity-export",
        window_start=NOW - timedelta(minutes=2),
        window_end=NOW - timedelta(minutes=1),
        observed_at=NOW + timedelta(seconds=2),
    )
    mixed_source = comparable_usage_observation(
        observation_id="openai-partition-source-b-001",
        source_reference="openai-partition-api-b-001",
        window_start=NOW - timedelta(minutes=1),
        window_end=NOW,
        observed_at=NOW + timedelta(seconds=2),
    )
    mixed_endpoint = comparable_usage_observation(
        observation_id="openai-partition-endpoint-b-001",
        source=ProviderObservationSource.OFFICIAL_CONSOLE_EXPORT,
        source_reference="openai-partition-console-b-001",
        source_endpoint="/dashboard/usage/another-export",
        window_start=NOW - timedelta(minutes=1),
        window_end=NOW,
        observed_at=NOW + timedelta(seconds=2),
    )

    for candidate in (mixed_source, mixed_endpoint):
        result = assess_provider_observation_partition(
            (first, candidate),
            target_window_start=NOW - timedelta(minutes=2),
            target_window_end=NOW,
        )
        assert ProviderObservationPartitionBlocker.SOURCE_PATH_MISMATCH in result.blockers
        assert result.partition_structure_complete is False


def test_partition_rejects_windows_that_extend_outside_the_explicit_target():
    item = comparable_usage_observation(
        observation_id="openai-partition-outside-001",
        window_start=NOW - timedelta(minutes=2),
        window_end=NOW,
    )

    result = assess_provider_observation_partition(
        (item,),
        target_window_start=NOW - timedelta(minutes=1),
        target_window_end=NOW,
    )

    assert result.collection.coverage_complete is True
    assert ProviderObservationPartitionBlocker.WINDOW_OUTSIDE_TARGET in result.blockers
    assert result.partition_structure_complete is False


def test_partition_assessment_rejects_mutable_or_noncanonical_blockers():
    item = comparable_usage_observation(
        observation_id="openai-partition-constructor-001",
    )
    collection = assess_provider_observation_collection(
        (item,),
        target_window_start=NOW - timedelta(minutes=1),
        target_window_end=NOW,
    )

    with pytest.raises(ValueError, match="immutable tuple"):
        ProviderObservationPartitionAssessment(collection=collection, blockers=[])

    with pytest.raises(ValueError, match="canonical enum order"):
        ProviderObservationPartitionAssessment(
            collection=collection,
            blockers=(
                ProviderObservationPartitionBlocker.COVERAGE_GAP,
                ProviderObservationPartitionBlocker.INCOMPLETE_RETRIEVAL,
            ),
        )



def test_journal_integrity_audit_verifies_empty_and_valid_journals(tmp_path):
    from ai_company.llm.provider_observations import ProviderUsageObservationJournal

    journal = ProviderUsageObservationJournal(str(tmp_path / "integrity-valid.sqlite3"))
    empty = journal.audit_integrity()
    assert empty.scanned_count == 0
    assert empty.valid_count == 0
    assert empty.invalid_count == 0
    assert empty.journal_integrity_verified is True
    assert empty.source_authenticated is False
    assert empty.independently_verified is False
    assert empty.request_level_evidence is False
    assert empty.settlement_eligible is False

    journal.record(
        observation(observation_id="openai-integrity-valid-a-001"),
        recorded_by="configured-owner",
        now=NOW + timedelta(seconds=5),
    )
    journal.record(
        observation(observation_id="openai-integrity-valid-b-001"),
        recorded_by="configured-owner",
        now=NOW + timedelta(seconds=6),
    )
    audit = journal.audit_integrity()
    assert audit.scanned_count == 2
    assert audit.valid_count == 2
    assert audit.invalid_count == 0
    assert audit.invalid_observation_ids == ()
    assert audit.journal_integrity_verified is True


def test_journal_integrity_audit_reports_tampered_rows_without_repair(tmp_path):
    from ai_company.llm.provider_observations import ProviderUsageObservationJournal

    path = str(tmp_path / "integrity-tampered.sqlite3")
    journal = ProviderUsageObservationJournal(path)
    item = observation(observation_id="openai-integrity-tampered-001")
    journal.record(item, recorded_by="configured-owner", now=NOW + timedelta(seconds=5))

    with journal._connect() as connection:
        connection.execute(
            "DROP TRIGGER provider_usage_aggregate_observations_no_update"
        )
        connection.execute(
            "UPDATE provider_usage_aggregate_observations SET recorded_by=? "
            "WHERE observation_id=?",
            ("attacker", item.observation_id),
        )

    audit = journal.audit_integrity()
    assert audit.scanned_count == 1
    assert audit.valid_count == 0
    assert audit.invalid_count == 1
    assert audit.invalid_observation_ids == (item.observation_id,)
    assert audit.journal_integrity_verified is False
    damaged = journal.get(item.observation_id)
    assert damaged is not None
    assert damaged["integrity_status"] == "invalid"


def test_journal_integrity_audit_marks_bounded_scans_as_truncated(tmp_path):
    from ai_company.llm.provider_observations import ProviderUsageObservationJournal

    journal = ProviderUsageObservationJournal(str(tmp_path / "integrity-truncated.sqlite3"))
    for index in range(3):
        journal.record(
            observation(observation_id=f"openai-integrity-trunc-{index:03d}"),
            recorded_by="configured-owner",
            now=NOW + timedelta(seconds=5 + index),
        )

    partial = journal.audit_integrity(scan_limit=2)
    assert partial.scanned_count == 2
    assert partial.valid_count == 2
    assert partial.invalid_count == 0
    assert partial.scan_truncated is True
    assert partial.all_scanned_records_valid is True
    assert partial.journal_integrity_verified is False

    complete = journal.audit_integrity(scan_limit=3)
    assert complete.scanned_count == 3
    assert complete.scan_truncated is False
    assert complete.journal_integrity_verified is True


def test_journal_integrity_audit_bounds_invalid_reference_collection(tmp_path):
    from ai_company.llm.provider_observations import ProviderUsageObservationJournal

    path = str(tmp_path / "integrity-invalid-ref-limit.sqlite3")
    journal = ProviderUsageObservationJournal(path)
    observation_ids = (
        "openai-integrity-invalid-a-001",
        "openai-integrity-invalid-b-001",
    )
    for index, observation_id in enumerate(observation_ids):
        journal.record(
            observation(observation_id=observation_id),
            recorded_by="configured-owner",
            now=NOW + timedelta(seconds=5 + index),
        )

    with journal._connect() as connection:
        connection.execute(
            "DROP TRIGGER provider_usage_aggregate_observations_no_update"
        )
        connection.execute(
            "UPDATE provider_usage_aggregate_observations SET recorded_by='tampered'"
        )

    audit = journal.audit_integrity(invalid_reference_limit=1)
    assert audit.invalid_count == 2
    assert len(audit.invalid_observation_ids) == 1
    assert audit.invalid_reference_list_truncated is True
    assert audit.journal_integrity_verified is False


def test_journal_integrity_audit_result_validates_count_and_truncation_invariants():
    with pytest.raises(ValueError, match="must equal scanned_count"):
        ProviderUsageObservationIntegrityAudit(
            provider=None,
            scanned_count=2,
            valid_count=1,
            invalid_count=0,
            invalid_observation_ids=(),
            scan_truncated=False,
            invalid_reference_list_truncated=False,
        )

    with pytest.raises(ValueError, match="inconsistent with invalid_count"):
        ProviderUsageObservationIntegrityAudit(
            provider=None,
            scanned_count=1,
            valid_count=0,
            invalid_count=1,
            invalid_observation_ids=("openai-integrity-invalid-001",),
            scan_truncated=False,
            invalid_reference_list_truncated=True,
        )


def test_journal_integrity_audit_rejects_invalid_limits_and_provider(tmp_path):
    from ai_company.llm.provider_observations import ProviderUsageObservationJournal

    journal = ProviderUsageObservationJournal(str(tmp_path / "integrity-arguments.sqlite3"))
    with pytest.raises(ValueError, match="scan_limit"):
        journal.audit_integrity(scan_limit=True)
    with pytest.raises(ValueError, match="scan_limit"):
        journal.audit_integrity(scan_limit=0)
    with pytest.raises(ValueError, match="invalid_reference_limit"):
        journal.audit_integrity(invalid_reference_limit=0)
    with pytest.raises(ValueError, match="provider must be None"):
        journal.audit_integrity(provider="unknown")



def test_comparison_blocks_unknown_or_different_provenance_modes():
    owner = comparable_usage_observation(
        observation_id="openai-provenance-owner-001",
        provenance=ProviderObservationProvenance.OWNER_SUBMITTED_UNVERIFIED,
    )
    connector = comparable_usage_observation(
        observation_id="openai-provenance-connector-001",
        provenance=ProviderObservationProvenance.APPLICATION_CONNECTOR_CAPTURED,
    )
    legacy = comparable_usage_observation(
        observation_id="openai-provenance-legacy-001",
        provenance=ProviderObservationProvenance.LEGACY_UNKNOWN,
    )

    assert assess_provider_observation_comparability(owner, connector).reason_codes == (
        ProviderObservationComparisonReason.PROVENANCE_MISMATCH,
    )
    assert assess_provider_observation_comparability(owner, legacy).reason_codes == (
        ProviderObservationComparisonReason.PROVENANCE_UNKNOWN,
    )


def test_pairwise_overlap_blocks_unknown_or_different_provenance_modes():
    owner = comparable_usage_observation(
        observation_id="openai-overlap-provenance-owner-001",
    )
    connector = comparable_usage_observation(
        observation_id="openai-overlap-provenance-connector-001",
        provenance=ProviderObservationProvenance.APPLICATION_CONNECTOR_CAPTURED,
    )
    legacy = comparable_usage_observation(
        observation_id="openai-overlap-provenance-legacy-001",
        provenance=ProviderObservationProvenance.LEGACY_UNKNOWN,
    )

    different = assess_provider_observation_overlap(owner, connector)
    unknown = assess_provider_observation_overlap(owner, legacy)

    assert different.relationship == ProviderObservationOverlapKind.DIFFERENT_CELL
    assert different.requires_source_precedence_review is False
    assert unknown.relationship == ProviderObservationOverlapKind.INCOMPLETE_PROVENANCE
    assert unknown.requires_source_precedence_review is False
    assert unknown.automatic_resolution_permitted is False


def test_collection_rejects_legacy_unknown_provenance():
    item = comparable_usage_observation(
        observation_id="openai-collection-provenance-legacy-001",
        provenance=ProviderObservationProvenance.LEGACY_UNKNOWN,
    )
    with pytest.raises(ValueError, match="known observation provenance classification"):
        assess_provider_observation_collection(
            (item,),
            target_window_start=item.window_start,
            target_window_end=item.window_end,
        )


def test_verification_assessment_blocks_all_current_provenance_modes():
    provenances = (
        ProviderObservationProvenance.LEGACY_UNKNOWN,
        ProviderObservationProvenance.OWNER_SUBMITTED_UNVERIFIED,
        ProviderObservationProvenance.CALLER_SUPPLIED_PAGE_SNAPSHOT,
        ProviderObservationProvenance.APPLICATION_CONNECTOR_CAPTURED,
    )
    for index, provenance in enumerate(provenances):
        item = observation(
            observation_id=f"openai-verification-mode-{index:03d}",
            provenance=provenance,
        )
        assessment = assess_provider_observation_verification(item)
        assert assessment.verification_status == "blocked"
        assert assessment.independently_verified is False
        assert assessment.source_authenticated is False
        assert assessment.request_level_evidence is False
        assert assessment.settlement_eligible is False
        assert assessment.automatic_rollup_permitted is False
        assert len(assessment.blockers) >= 5


def test_legacy_verification_assessment_explains_unknown_ingestion_path():
    item = observation(
        observation_id="openai-verification-legacy-001",
        provenance=ProviderObservationProvenance.LEGACY_UNKNOWN,
    )
    assessment = item.verification_assessment

    assert assessment.blockers[-1] == (
        ProviderObservationVerificationBlocker.INGESTION_PROVENANCE_UNKNOWN
    )
    assert assessment.as_dict()["verification_status"] == "blocked"


def test_verification_assessment_rejects_non_observation_input():
    with pytest.raises(ValueError, match="ProviderUsageAggregateObservation"):
        assess_provider_observation_verification({"provider": "openai"})


def test_verification_assessment_rejects_caller_removed_blockers():
    with pytest.raises(ValueError, match="exactly match the fail-closed verification policy"):
        ProviderObservationVerificationAssessment(
            observation_id="openai-verification-forged-001",
            provider="openai",
            provenance=ProviderObservationProvenance.APPLICATION_CONNECTOR_CAPTURED,
            blockers=(),
        )


def test_journal_view_exposes_verification_blockers_without_promoting_trust(tmp_path):
    from ai_company.llm.provider_observations import ProviderUsageObservationJournal

    journal = ProviderUsageObservationJournal(str(tmp_path / "verification-view.sqlite3"))
    item = observation(observation_id="openai-verification-view-001")
    view = journal.record(
        item,
        recorded_by="configured-owner",
        now=NOW + timedelta(seconds=5),
    )

    assessment = view["verification_assessment"]
    assert assessment["verification_status"] == "blocked"
    assert assessment["blocking_reasons"]
    assert assessment["source_authenticated"] is False
    assert assessment["independently_verified"] is False
    assert assessment["request_level_evidence"] is False
    assert assessment["settlement_eligible"] is False
    assert assessment["automatic_rollup_permitted"] is False
