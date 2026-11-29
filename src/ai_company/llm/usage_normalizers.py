from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .contracts import TokenUsage


class UsageNormalizationError(ValueError):
    """Provider usage is absent, malformed, or contains an unpriced token category."""


_MISSING = object()
_SUPPORTED_PROVIDERS = {"openai", "deepseek", "groq"}
_TOP_LEVEL_TOKEN_FIELDS = {
    "openai": {"prompt_tokens", "completion_tokens", "total_tokens"},
    "deepseek": {
        "prompt_tokens",
        "completion_tokens",
        "total_tokens",
        "prompt_cache_hit_tokens",
        "prompt_cache_miss_tokens",
    },
    "groq": {"prompt_tokens", "completion_tokens", "total_tokens"},
}
_PROMPT_DETAIL_FIELDS = {
    "openai": {"cached_tokens", "cache_write_tokens"},
    "deepseek": {"cached_tokens", "prompt_cache_hit_tokens", "prompt_cache_miss_tokens"},
    "groq": {"cached_tokens"},
}
_COMPLETION_DETAIL_FIELDS = {
    "openai": {"reasoning_tokens", "accepted_prediction_tokens", "rejected_prediction_tokens"},
    "deepseek": {"reasoning_tokens", "safety_tokens"},
    "groq": {"reasoning_tokens"},
}


def _field(value: Any, name: str) -> Any:
    if isinstance(value, Mapping):
        return value.get(name, _MISSING)
    try:
        return getattr(value, name)
    except (AttributeError, TypeError):
        return _MISSING


def _pairs(value: Any) -> list[tuple[str, Any]]:
    if isinstance(value, Mapping):
        return [(str(key), item) for key, item in value.items()]
    try:
        return [(str(key), item) for key, item in vars(value).items()]
    except (TypeError, AttributeError):
        return []


def _validate_token_fields(value: Any, provider: str, path: str = "usage") -> None:
    """Reject token counters outside the provider's documented usage-object location."""
    if isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _validate_token_fields(item, provider, f"{path}[{index}]")
        return
    if path == "usage":
        allowed = _TOP_LEVEL_TOKEN_FIELDS[provider]
    elif path == "usage.prompt_tokens_details":
        allowed = _PROMPT_DETAIL_FIELDS[provider]
    elif path == "usage.completion_tokens_details":
        allowed = _COMPLETION_DETAIL_FIELDS[provider]
    else:
        allowed = set()
    for name, item in _pairs(value):
        current = f"{path}.{name}"
        if name.endswith("_tokens") and name not in allowed:
            if item is not None and item != 0:
                raise UsageNormalizationError(
                    f"{provider} returned an unsupported or misplaced token counter at {current}."
                )
        if (
            isinstance(item, (Mapping, list, tuple))
            or hasattr(item, "__dict__")
        ):
            _validate_token_fields(item, provider, current)


def _integer(
    value: Any,
    *,
    provider: str,
    field_name: str,
    default: int | object = _MISSING,
) -> int:
    if value is _MISSING:
        if default is not _MISSING:
            return int(default)
        raise UsageNormalizationError(
            f"{provider} usage is missing required field {field_name}."
        )
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise UsageNormalizationError(
            f"{provider} usage field {field_name} must be a non-negative integer."
        )
    return value


def normalize_chat_completion_usage(provider: str, usage: Any) -> TokenUsage:
    """Normalize one non-streaming chat-completion usage object.

    This accepts only text-token dimensions represented by TokenUsage. Positive
    audio/image/video or newly introduced token categories are rejected until the
    ledger has matching rates and accounting fields. Provider SDK objects and plain
    mappings are both supported; missing required totals never become zero.
    """
    if not isinstance(provider, str) or provider not in _SUPPORTED_PROVIDERS:
        raise UsageNormalizationError(
            "Only the configured OpenAI, DeepSeek, and Groq text-chat providers are supported."
        )
    if usage is None:
        raise UsageNormalizationError(f"{provider} response omitted usage statistics.")
    if not isinstance(usage, Mapping) and not hasattr(usage, "__dict__"):
        raise UsageNormalizationError(
            f"{provider} usage statistics must be a mapping or inspectable SDK object."
        )

    _validate_token_fields(usage, provider)

    prompt_tokens = _integer(
        _field(usage, "prompt_tokens"), provider=provider, field_name="usage.prompt_tokens"
    )
    completion_tokens = _integer(
        _field(usage, "completion_tokens"),
        provider=provider,
        field_name="usage.completion_tokens",
    )
    total_tokens = _integer(
        _field(usage, "total_tokens"), provider=provider, field_name="usage.total_tokens"
    )
    if total_tokens != prompt_tokens + completion_tokens:
        raise UsageNormalizationError(
            f"{provider} usage total_tokens does not equal prompt_tokens plus completion_tokens."
        )

    prompt_details = _field(usage, "prompt_tokens_details")
    completion_details = _field(usage, "completion_tokens_details")
    if prompt_details is _MISSING or prompt_details is None:
        prompt_details = {}
    elif not isinstance(prompt_details, Mapping) and not hasattr(prompt_details, "__dict__"):
        raise UsageNormalizationError(
            f"{provider} usage.prompt_tokens_details must be an object."
        )
    if completion_details is _MISSING or completion_details is None:
        completion_details = {}
    elif not isinstance(completion_details, Mapping) and not hasattr(completion_details, "__dict__"):
        raise UsageNormalizationError(
            f"{provider} usage.completion_tokens_details must be an object."
        )

    if provider == "deepseek":
        if prompt_details == {}:
            raise UsageNormalizationError(
                "DeepSeek usage must include prompt cache hit/miss breakdown."
            )
        hit_values = [
            _integer(value, provider=provider, field_name=field_name)
            for field_name, value in (
                ("usage.prompt_cache_hit_tokens", _field(usage, "prompt_cache_hit_tokens")),
                (
                    "usage.prompt_tokens_details.prompt_cache_hit_tokens",
                    _field(prompt_details, "prompt_cache_hit_tokens"),
                ),
            )
            if value is not _MISSING
        ]
        miss_values = [
            _integer(value, provider=provider, field_name=field_name)
            for field_name, value in (
                ("usage.prompt_cache_miss_tokens", _field(usage, "prompt_cache_miss_tokens")),
                (
                    "usage.prompt_tokens_details.prompt_cache_miss_tokens",
                    _field(prompt_details, "prompt_cache_miss_tokens"),
                ),
            )
            if value is not _MISSING
        ]
        if not hit_values or not miss_values:
            raise UsageNormalizationError(
                "DeepSeek usage must include prompt cache hit and miss counts."
            )
        if len(set(hit_values)) != 1 or len(set(miss_values)) != 1:
            raise UsageNormalizationError(
                "DeepSeek prompt cache counters conflict across documented field locations."
            )
        cache_hit = hit_values[0]
        cache_miss = miss_values[0]
        if cache_hit + cache_miss != prompt_tokens:
            raise UsageNormalizationError(
                "DeepSeek prompt cache hit and miss counts do not sum to prompt_tokens."
            )
        cached_alias = _field(prompt_details, "cached_tokens")
        if cached_alias is not _MISSING:
            cached_alias = _integer(
                cached_alias,
                provider=provider,
                field_name="usage.prompt_tokens_details.cached_tokens",
            )
            if cached_alias != cache_hit:
                raise UsageNormalizationError(
                    "DeepSeek cached_tokens disagrees with prompt_cache_hit_tokens."
                )
        cached_input_tokens = cache_hit
        cache_write_tokens = 0
    elif provider == "groq":
        cached_input_tokens = _integer(
            _field(prompt_details, "cached_tokens"),
            provider=provider,
            field_name="usage.prompt_tokens_details.cached_tokens",
            default=0,
        )
        cache_write_tokens = 0
    else:
        cached_input_tokens = _integer(
            _field(prompt_details, "cached_tokens"),
            provider=provider,
            field_name="usage.prompt_tokens_details.cached_tokens",
            default=0,
        )
        cache_write_tokens = _integer(
            _field(prompt_details, "cache_write_tokens"),
            provider=provider,
            field_name="usage.prompt_tokens_details.cache_write_tokens",
            default=0,
        )

    reasoning_tokens = _integer(
        _field(completion_details, "reasoning_tokens"),
        provider=provider,
        field_name="usage.completion_tokens_details.reasoning_tokens",
        default=0,
    )

    try:
        return TokenUsage(
            input_tokens=prompt_tokens,
            output_tokens=completion_tokens,
            total_tokens=total_tokens,
            cached_input_tokens=cached_input_tokens,
            cache_write_input_tokens=cache_write_tokens,
            reasoning_output_tokens=reasoning_tokens,
        )
    except ValueError as exc:
        raise UsageNormalizationError(
            f"{provider} returned internally inconsistent token usage: {exc}"
        ) from None
