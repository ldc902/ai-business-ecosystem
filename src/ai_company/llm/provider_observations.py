from __future__ import annotations

from dataclasses import dataclass, fields
from datetime import datetime, timezone
from enum import Enum
import hashlib
import json
import re
from types import MappingProxyType
from typing import Mapping


class ProviderObservationCapability(str, Enum):
    """A provider surface verified in the official capability audit."""

    INLINE_RESPONSE_USAGE = "inline_response_usage"
    AGGREGATE_USAGE_API = "aggregate_usage_api"
    AGGREGATE_COST_API = "aggregate_cost_api"
    CONSOLE_REQUEST_LOGS = "console_request_logs"
    ACCOUNT_BALANCE_API = "account_balance_api"
    REQUEST_LEVEL_USAGE_API = "request_level_usage_api"


class ProviderObservationSource(str, Enum):
    """Non-secret identifier for the documented source of an aggregate snapshot."""

    OFFICIAL_API = "official_api"
    OFFICIAL_CONSOLE_EXPORT = "official_console_export"


class ProviderObservationScope(str, Enum):
    ORGANIZATION = "organization"
    PROJECT = "project"
    API_KEY = "api_key"
    ACCOUNT = "account"


class ProviderObservationGranularity(str, Enum):
    MINUTE = "minute"
    HOUR = "hour"
    DAY = "day"
    CUSTOM = "custom"


_PROVIDER_CAPABILITIES: Mapping[str, frozenset[ProviderObservationCapability]] = (
    MappingProxyType(
        {
            "openai": frozenset(
                {
                    ProviderObservationCapability.INLINE_RESPONSE_USAGE,
                    ProviderObservationCapability.AGGREGATE_USAGE_API,
                    ProviderObservationCapability.AGGREGATE_COST_API,
                }
            ),
            "groq": frozenset(
                {
                    ProviderObservationCapability.INLINE_RESPONSE_USAGE,
                    ProviderObservationCapability.CONSOLE_REQUEST_LOGS,
                }
            ),
            "deepseek": frozenset(
                {
                    ProviderObservationCapability.INLINE_RESPONSE_USAGE,
                    ProviderObservationCapability.ACCOUNT_BALANCE_API,
                }
            ),
        }
    )
)

_SAFE_REFERENCE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/#-]{7,255}$")
_SAFE_MODEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$")
_CURRENCY = re.compile(r"^[A-Z]{3}$")
_ALLOWED_GROUPS = frozenset(
    {
        "project_id",
        "user_id",
        "api_key_id",
        "model",
        "batch",
        "service_tier",
        "api_source",
    }
)


def provider_observation_capabilities(
    provider: str,
) -> frozenset[ProviderObservationCapability]:
    """Return only capabilities established by the checked official documentation."""
    if not isinstance(provider, str) or provider not in _PROVIDER_CAPABILITIES:
        raise ValueError("provider must be one of openai, groq, or deepseek.")
    return _PROVIDER_CAPABILITIES[provider]


def _utc_datetime(value: datetime, field_name: str) -> datetime:
    if not isinstance(value, datetime):
        raise ValueError(f"{field_name} must be a datetime.")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must include a timezone offset.")
    return value.astimezone(timezone.utc)


def _nonnegative_optional_integer(value: int | None, field_name: str) -> None:
    if value is not None and (
        isinstance(value, bool) or not isinstance(value, int) or value < 0
    ):
        raise ValueError(f"{field_name} must be None or a non-negative integer.")


@dataclass(frozen=True)
class ProviderUsageAggregateObservation:
    """Immutable aggregate usage snapshot; never a per-request settlement receipt.

    Deliberately contains no reservation ID or provider request ID. A caller cannot
    use this contract to identify, settle, or release one provider reservation.
    """

    observation_id: str
    provider: str
    source: ProviderObservationSource
    source_reference: str
    source_endpoint: str
    scope: ProviderObservationScope
    scope_reference: str
    granularity: ProviderObservationGranularity
    window_start: datetime
    window_end: datetime
    observed_at: datetime
    pages_retrieved: int
    retrieval_complete: bool
    group_by: tuple[str, ...] = ()
    model: str | None = None
    request_count: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    cached_input_tokens: int | None = None
    cache_write_input_tokens: int | None = None
    cost_microunits: int | None = None
    currency: str | None = None

    def __post_init__(self) -> None:
        if (
            not isinstance(self.observation_id, str)
            or not _SAFE_REFERENCE.fullmatch(self.observation_id)
        ):
            raise ValueError("observation_id must be a safe 8-256 character reference.")
        if not isinstance(self.provider, str) or self.provider not in _PROVIDER_CAPABILITIES:
            raise ValueError("provider must be one of openai, groq, or deepseek.")
        if not isinstance(self.source, ProviderObservationSource):
            raise ValueError("source must be a ProviderObservationSource.")
        if (
            not isinstance(self.source_reference, str)
            or not _SAFE_REFERENCE.fullmatch(self.source_reference)
        ):
            raise ValueError("source_reference must be a safe 8-256 character reference.")
        if (
            not isinstance(self.source_endpoint, str)
            or not re.fullmatch(r"^/[A-Za-z0-9/_-]{1,255}$", self.source_endpoint)
        ):
            raise ValueError("source_endpoint must be a path without host, query, or credentials.")
        if not isinstance(self.scope, ProviderObservationScope):
            raise ValueError("scope must be a ProviderObservationScope.")
        if (
            not isinstance(self.scope_reference, str)
            or not _SAFE_REFERENCE.fullmatch(self.scope_reference)
        ):
            raise ValueError("scope_reference must be a safe non-secret provider scope ID.")
        if not isinstance(self.granularity, ProviderObservationGranularity):
            raise ValueError("granularity must be a ProviderObservationGranularity.")

        start = _utc_datetime(self.window_start, "window_start")
        end = _utc_datetime(self.window_end, "window_end")
        observed = _utc_datetime(self.observed_at, "observed_at")
        if end <= start:
            raise ValueError("window_end must be later than window_start.")
        if observed < end:
            raise ValueError("observed_at cannot predate the end of the observed window.")
        object.__setattr__(self, "window_start", start)
        object.__setattr__(self, "window_end", end)
        object.__setattr__(self, "observed_at", observed)

        if (
            isinstance(self.pages_retrieved, bool)
            or not isinstance(self.pages_retrieved, int)
            or self.pages_retrieved < 1
        ):
            raise ValueError("pages_retrieved must be a positive integer.")
        if type(self.retrieval_complete) is not bool:
            raise ValueError("retrieval_complete must be a boolean.")
        if not isinstance(self.group_by, tuple):
            raise ValueError("group_by must be an immutable tuple.")
        if len(set(self.group_by)) != len(self.group_by) or any(
            item not in _ALLOWED_GROUPS for item in self.group_by
        ):
            raise ValueError("group_by contains duplicate or unsupported dimensions.")
        if self.model is not None and (
            not isinstance(self.model, str) or not _SAFE_MODEL.fullmatch(self.model)
        ):
            raise ValueError("model must be None or a safe exact model identifier.")

        metrics = (
            "request_count",
            "input_tokens",
            "output_tokens",
            "cached_input_tokens",
            "cache_write_input_tokens",
            "cost_microunits",
        )
        for name in metrics:
            _nonnegative_optional_integer(getattr(self, name), name)
        if not any(getattr(self, name) is not None for name in metrics):
            raise ValueError("At least one aggregate metric must be supplied.")
        if self.cached_input_tokens is not None and self.input_tokens is None:
            raise ValueError("cached_input_tokens requires input_tokens.")
        if (
            self.cached_input_tokens is not None
            and self.cached_input_tokens > self.input_tokens
        ):
            raise ValueError("cached_input_tokens cannot exceed aggregate input_tokens.")
        if self.cache_write_input_tokens is not None:
            if self.input_tokens is None:
                raise ValueError("cache_write_input_tokens requires input_tokens.")
            cached = self.cached_input_tokens or 0
            if self.cache_write_input_tokens > self.input_tokens - cached:
                raise ValueError("cache writes cannot exceed non-cached aggregate input.")
        if self.cost_microunits is None:
            if self.currency is not None:
                raise ValueError("currency is only valid when cost_microunits is supplied.")
        elif (
            not isinstance(self.currency, str)
            or not _CURRENCY.fullmatch(self.currency)
        ):
            raise ValueError("cost_microunits requires a three-letter uppercase currency.")

    @property
    def settlement_eligible(self) -> bool:
        """Aggregate observations are never eligible to settle/release a reservation."""
        return False

    def canonical_payload(self) -> dict[str, object]:
        """Return a deterministic non-secret representation suitable for hashing."""
        payload: dict[str, object] = {}
        for field in fields(self):
            value = getattr(self, field.name)
            if isinstance(value, Enum):
                value = value.value
            elif isinstance(value, datetime):
                value = value.isoformat().replace("+00:00", "Z")
            elif isinstance(value, tuple):
                value = list(value)
            payload[field.name] = value
        return payload

    @property
    def content_sha256(self) -> str:
        """Consistency checksum only; not a provider signature or source authentication."""
        encoded = json.dumps(
            self.canonical_payload(),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()
