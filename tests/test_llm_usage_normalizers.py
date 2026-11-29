from __future__ import annotations

from types import SimpleNamespace

import pytest

from ai_company.llm.contracts import TokenUsage
from ai_company.llm.usage_normalizers import (
    UsageNormalizationError,
    normalize_chat_completion_usage,
)


def test_openai_chat_usage_maps_cached_input_cache_writes_and_reasoning():
    usage = {
        "prompt_tokens": 100,
        "completion_tokens": 20,
        "total_tokens": 120,
        "prompt_tokens_details": {"cached_tokens": 30, "cache_write_tokens": 10},
        "completion_tokens_details": {"reasoning_tokens": 8},
    }

    normalized = normalize_chat_completion_usage("openai", usage)

    assert normalized == TokenUsage(
        input_tokens=100,
        output_tokens=20,
        total_tokens=120,
        cached_input_tokens=30,
        cache_write_input_tokens=10,
        reasoning_output_tokens=8,
    )


def test_deepseek_chat_usage_requires_and_checks_cache_hit_miss_breakdown():
    usage = {
        "prompt_tokens": 100,
        "completion_tokens": 20,
        "total_tokens": 120,
        "prompt_tokens_details": {"cached_tokens": 40},
        "prompt_cache_hit_tokens": 40,
        "prompt_cache_miss_tokens": 60,
        "completion_tokens_details": {"reasoning_tokens": 10, "safety_tokens": 1},
    }

    normalized = normalize_chat_completion_usage("deepseek", usage)

    assert normalized.input_tokens == 100
    assert normalized.cached_input_tokens == 40
    # DeepSeek documents safety_tokens as a sub-count already included in
    # completion_tokens; do not add it again to billable output usage.
    assert normalized.output_tokens == 20
    assert normalized.total_tokens == 120
    assert normalized.reasoning_output_tokens == 10
    assert normalized.cache_write_input_tokens == 0


def test_deepseek_schema_nested_cache_split_is_also_accepted():
    usage = {
        "prompt_tokens": 100,
        "completion_tokens": 20,
        "total_tokens": 120,
        "prompt_tokens_details": {
            "cached_tokens": 40,
            "prompt_cache_hit_tokens": 40,
            "prompt_cache_miss_tokens": 60,
        },
    }

    normalized = normalize_chat_completion_usage("deepseek", usage)

    assert normalized.cached_input_tokens == 40


def test_deepseek_conflicting_root_and_nested_cache_counts_fail_closed():
    usage = {
        "prompt_tokens": 100,
        "completion_tokens": 20,
        "total_tokens": 120,
        "prompt_tokens_details": {
            "cached_tokens": 40,
            "prompt_cache_hit_tokens": 40,
            "prompt_cache_miss_tokens": 60,
        },
        "prompt_cache_hit_tokens": 41,
        "prompt_cache_miss_tokens": 59,
    }

    with pytest.raises(UsageNormalizationError, match="conflict"):
        normalize_chat_completion_usage("deepseek", usage)


def test_groq_chat_usage_maps_cached_tokens_when_reported():
    usage = SimpleNamespace(
        prompt_tokens=80,
        completion_tokens=20,
        total_tokens=100,
        prompt_tokens_details=SimpleNamespace(cached_tokens=25),
        completion_tokens_details=SimpleNamespace(reasoning_tokens=5),
    )

    normalized = normalize_chat_completion_usage("groq", usage)

    assert normalized == TokenUsage(
        input_tokens=80,
        output_tokens=20,
        total_tokens=100,
        cached_input_tokens=25,
        reasoning_output_tokens=5,
    )


def test_groq_usage_without_cache_detail_is_conservatively_all_regular_input():
    usage = {
        "prompt_tokens": 80,
        "completion_tokens": 20,
        "total_tokens": 100,
    }

    normalized = normalize_chat_completion_usage("groq", usage)

    assert normalized.cached_input_tokens == 0
    assert normalized.input_tokens == 80


@pytest.mark.parametrize(
    ("provider", "usage"),
    [
        ("openai", None),
        ("openai", {"prompt_tokens": 10, "completion_tokens": 2}),
        (
            "openai",
            {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 99},
        ),
        (
            "deepseek",
            {
                "prompt_tokens": 10,
                "completion_tokens": 2,
                "total_tokens": 12,
                "prompt_tokens_details": {
                    "prompt_cache_hit_tokens": 8,
                    "prompt_cache_miss_tokens": 1,
                },
            },
        ),
    ],
)
def test_missing_or_inconsistent_usage_fails_closed(provider, usage):
    with pytest.raises(UsageNormalizationError):
        normalize_chat_completion_usage(provider, usage)


@pytest.mark.parametrize(
    "usage",
    [
        {
            "prompt_tokens": 10,
            "completion_tokens": 2,
            "total_tokens": 12,
            "prompt_tokens_details": {"audio_tokens": 3},
        },
        {
            "prompt_tokens": 10,
            "completion_tokens": 2,
            "total_tokens": 12,
            "future_video_tokens": 1,
        },
        {
            "prompt_tokens": 10,
            "completion_tokens": 2,
            "total_tokens": 12,
            "prompt_tokens_details": {"cache_write_tokens": 1},
        },
    ],
)
def test_unpriced_token_categories_fail_closed(usage):
    with pytest.raises(UsageNormalizationError):
        normalize_chat_completion_usage("groq", usage)


def test_unsupported_provider_is_rejected():
    with pytest.raises(UsageNormalizationError):
        normalize_chat_completion_usage(
            "anthropic",
            {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        )


@pytest.mark.parametrize(
    ("provider", "usage"),
    [
        (
            "openai",
            {
                "prompt_tokens": 10,
                "completion_tokens": 2,
                "total_tokens": 12,
                "cached_tokens": 5,
            },
        ),
        (
            "openai",
            {
                "prompt_tokens": 10,
                "completion_tokens": 2,
                "total_tokens": 12,
                "completion_tokens_details": {"cache_write_tokens": 5},
            },
        ),
        (
            "groq",
            {
                "prompt_tokens": 10,
                "completion_tokens": 2,
                "total_tokens": 12,
                "other_details": {"cached_tokens": 5},
            },
        ),
    ],
)
def test_known_token_counter_in_an_undocumented_location_fails_closed(provider, usage):
    with pytest.raises(UsageNormalizationError, match="misplaced token counter"):
        normalize_chat_completion_usage(provider, usage)


def test_list_wrapped_unexpected_usage_counters_fail_closed():
    usage = {
        "prompt_tokens": 10,
        "completion_tokens": 2,
        "total_tokens": 12,
        "other_details": [{"cached_tokens": 5}],
    }
    with pytest.raises(UsageNormalizationError, match="misplaced token counter"):
        normalize_chat_completion_usage("openai", usage)


@pytest.mark.parametrize("detail_field", ["prompt_tokens_details", "completion_tokens_details"])
def test_usage_detail_fields_must_be_objects(detail_field):
    usage = {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12}
    usage[detail_field] = ["not", "an", "object"]
    with pytest.raises(UsageNormalizationError, match="must be an object"):
        normalize_chat_completion_usage("groq", usage)
