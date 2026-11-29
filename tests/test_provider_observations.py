from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone

import pytest

from ai_company.llm.provider_observations import (
    ProviderObservationCapability,
    ProviderObservationGranularity,
    ProviderObservationScope,
    ProviderObservationSource,
    ProviderUsageAggregateObservation,
    provider_observation_capabilities,
)


NOW = datetime(2026, 11, 29, 1, 0, tzinfo=timezone.utc)


def observation(**overrides):
    values = {
        "observation_id": "openai-aggregate-observation-001",
        "provider": "openai",
        "source": ProviderObservationSource.OFFICIAL_API,
        "source_reference": "openai-usage-query-20261129-001",
        "source_endpoint": "/v1/organization/usage/completions",
        "scope": ProviderObservationScope.PROJECT,
        "scope_reference": "proj_example_001",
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
        "cost_microunits": 1250,
        "currency": "USD",
    }
    values.update(overrides)
    return ProviderUsageAggregateObservation(**values)


def test_capability_matrix_contains_only_documented_provider_surfaces():
    openai = provider_observation_capabilities("openai")
    groq = provider_observation_capabilities("groq")
    deepseek = provider_observation_capabilities("deepseek")

    assert ProviderObservationCapability.AGGREGATE_USAGE_API in openai
    assert ProviderObservationCapability.AGGREGATE_COST_API in openai
    assert ProviderObservationCapability.CONSOLE_REQUEST_LOGS in groq
    assert ProviderObservationCapability.ACCOUNT_BALANCE_API in deepseek
    assert all(
        ProviderObservationCapability.REQUEST_LEVEL_USAGE_API not in capabilities
        for capabilities in (openai, groq, deepseek)
    )


def test_aggregate_observation_normalizes_times_to_utc_and_hashes_canonically():
    value = observation(
        window_start=datetime(2026, 11, 29, 8, 59, tzinfo=timezone(timedelta(hours=7))),
        window_end=datetime(2026, 11, 29, 9, 0, tzinfo=timezone(timedelta(hours=7))),
        observed_at=datetime(2026, 11, 29, 9, 0, 2, tzinfo=timezone(timedelta(hours=7))),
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
    with pytest.raises(ValueError, match=match):
        observation(**{field: value})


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
        observation(currency=None)
    with pytest.raises(ValueError, match="only valid"):
        observation(cost_microunits=None, currency="USD")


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
