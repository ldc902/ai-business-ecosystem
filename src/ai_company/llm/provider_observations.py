from __future__ import annotations

from dataclasses import dataclass, fields
from datetime import datetime, timezone
from enum import Enum
import hashlib
import json
import re
import sqlite3
from contextlib import closing
from types import MappingProxyType
from typing import Mapping


class ProviderObservationCapability(str, Enum):
    """A provider surface verified in the official capability audit."""

    INLINE_RESPONSE_USAGE = "inline_response_usage"
    AGGREGATE_USAGE_API = "aggregate_usage_api"
    AGGREGATE_COST_API = "aggregate_cost_api"
    AGGREGATE_USAGE_CONSOLE_EXPORT = "aggregate_usage_console_export"
    AGGREGATE_COST_CONSOLE_EXPORT = "aggregate_cost_console_export"
    CONSOLE_REQUEST_LOGS = "console_request_logs"
    PROMETHEUS_METRICS_API = "prometheus_metrics_api"
    ACCOUNT_BALANCE_API = "account_balance_api"
    REQUEST_LEVEL_USAGE_API = "request_level_usage_api"


class ProviderObservationSource(str, Enum):
    """Non-secret identifier for the claimed source type of an aggregate snapshot."""

    OFFICIAL_API = "official_api"
    OFFICIAL_CONSOLE_EXPORT = "official_console_export"


class ProviderObservationProvenance(str, Enum):
    """How this application received the snapshot; none of these authenticate its source."""

    LEGACY_UNKNOWN = "legacy_unknown"
    OWNER_SUBMITTED_UNVERIFIED = "owner_submitted_unverified"
    CALLER_SUPPLIED_PAGE_SNAPSHOT = "caller_supplied_page_snapshot_unverified"
    APPLICATION_CONNECTOR_CAPTURED = "application_connector_captured_unverified"


class ProviderObservationVerificationBlocker(str, Enum):
    """Why the current aggregate contract cannot independently verify provider evidence."""

    PROVIDER_CONTROLLED_PROOF_NOT_ATTACHED = "provider_controlled_proof_not_attached"
    ORGANIZATION_SCOPE_NOT_AUTHENTICATED = "organization_scope_not_authenticated"
    TRUST_ANCHOR_NOT_CONFIGURED = "trust_anchor_not_configured"
    PROVIDER_SIGNATURE_VERIFIER_UNAVAILABLE = "provider_signature_verifier_unavailable"
    PROOF_NOT_BOUND_TO_METRIC_WINDOW_AND_FILTERS = "proof_not_bound_to_metric_window_and_filters"
    INGESTION_PROVENANCE_UNKNOWN = "ingestion_provenance_unknown"


_COMMON_PROVIDER_OBSERVATION_VERIFICATION_BLOCKERS = (
    ProviderObservationVerificationBlocker.PROVIDER_CONTROLLED_PROOF_NOT_ATTACHED,
    ProviderObservationVerificationBlocker.ORGANIZATION_SCOPE_NOT_AUTHENTICATED,
    ProviderObservationVerificationBlocker.TRUST_ANCHOR_NOT_CONFIGURED,
    ProviderObservationVerificationBlocker.PROVIDER_SIGNATURE_VERIFIER_UNAVAILABLE,
    ProviderObservationVerificationBlocker.PROOF_NOT_BOUND_TO_METRIC_WINDOW_AND_FILTERS,
)


def _provider_observation_verification_blockers(
    provenance: ProviderObservationProvenance,
) -> tuple[ProviderObservationVerificationBlocker, ...]:
    if not isinstance(provenance, ProviderObservationProvenance):
        raise ValueError("provenance must be a ProviderObservationProvenance.")
    blockers = _COMMON_PROVIDER_OBSERVATION_VERIFICATION_BLOCKERS
    if provenance == ProviderObservationProvenance.LEGACY_UNKNOWN:
        blockers += (ProviderObservationVerificationBlocker.INGESTION_PROVENANCE_UNKNOWN,)
    return blockers


class OpenAIAPISource(str, Enum):
    """Exact source-attribution labels documented by OpenAI aggregate endpoints."""

    AGENTS_API = "agents_api"
    UNLABELED = "unlabeled"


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
                    ProviderObservationCapability.AGGREGATE_USAGE_CONSOLE_EXPORT,
                    ProviderObservationCapability.AGGREGATE_COST_CONSOLE_EXPORT,
                }
            ),
            "groq": frozenset(
                {
                    ProviderObservationCapability.INLINE_RESPONSE_USAGE,
                    ProviderObservationCapability.CONSOLE_REQUEST_LOGS,
                    ProviderObservationCapability.PROMETHEUS_METRICS_API,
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
        "line_item",
    }
)


_OPENAI_GROUPS_BY_ENDPOINT = {
    "/v1/organization/usage/completions": frozenset(
        {
            "project_id", "user_id", "api_key_id", "model",
            "batch", "service_tier", "api_source",
        }
    ),
    "/v1/organization/costs": frozenset(
        {"project_id", "user_id", "api_key_id", "api_source", "line_item"}
    ),
}


_OPENAI_API_SOURCE_VALUES = frozenset(item.value for item in OpenAIAPISource)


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
    group_dimensions: tuple[tuple[str, str | bool | None], ...] = ()
    source_query_sha256: str | None = None
    source_filter_sha256: str | None = None
    provenance: ProviderObservationProvenance = ProviderObservationProvenance.OWNER_SUBMITTED_UNVERIFIED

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
        if not isinstance(self.provenance, ProviderObservationProvenance):
            raise ValueError("provenance must be a ProviderObservationProvenance.")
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
        if not isinstance(self.group_dimensions, tuple):
            raise ValueError("group_dimensions must be an immutable tuple.")
        if self.source_query_sha256 is not None and (
            not isinstance(self.source_query_sha256, str)
            or re.fullmatch(r"[0-9a-f]{64}", self.source_query_sha256) is None
        ):
            raise ValueError("source_query_sha256 must be None or a lowercase SHA-256 hex digest.")
        if self.source_filter_sha256 is not None and (
            not isinstance(self.source_filter_sha256, str)
            or re.fullmatch(r"[0-9a-f]{64}", self.source_filter_sha256) is None
        ):
            raise ValueError("source_filter_sha256 must be None or a lowercase SHA-256 hex digest.")
        dimension_names: set[str] = set()
        for item in self.group_dimensions:
            if not isinstance(item, tuple) or len(item) != 2:
                raise ValueError("group_dimensions entries must be (name, value) pairs.")
            name, value = item
            if (
                not isinstance(name, str)
                or name not in self.group_by
                or name in dimension_names
            ):
                raise ValueError("group_dimensions names must be unique members of group_by.")
            if value is not None and type(value) is not bool:
                if (
                    not isinstance(value, str)
                    or not value
                    or len(value) > 512
                    or any(ord(character) < 32 for character in value)
                ):
                    raise ValueError("group_dimensions values must be safe strings, booleans, or None.")
            if name == "api_source" and value is not None and value not in _OPENAI_API_SOURCE_VALUES:
                raise ValueError(
                    "api_source must be agents_api, unlabeled, or None; unknown attribution is not inferred."
                )
            dimension_names.add(name)
        dimension_values = dict(self.group_dimensions)
        if (
            self.scope == ProviderObservationScope.PROJECT
            and "project_id" in dimension_values
            and dimension_values["project_id"] != self.scope_reference
        ):
            raise ValueError("Grouped project_id must match the project scope reference.")
        if (
            self.scope == ProviderObservationScope.API_KEY
            and "api_key_id" in dimension_values
            and dimension_values["api_key_id"] != self.scope_reference
        ):
            raise ValueError("Grouped api_key_id must match the API-key scope reference.")
        if "model" in dimension_values and dimension_values["model"] != self.model:
            raise ValueError("Top-level model must match the grouped model value.")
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
        usage_metrics_present = any(
            getattr(self, name) is not None
            for name in (
                "request_count", "input_tokens", "output_tokens",
                "cached_input_tokens", "cache_write_input_tokens",
            )
        )
        cost_metric_present = self.cost_microunits is not None
        if usage_metrics_present and cost_metric_present:
            raise ValueError(
                "One aggregate observation must not mix usage metrics with cost metrics."
            )

        capabilities = provider_observation_capabilities(self.provider)
        # API and console exports are separate provider capabilities. One source
        # type must never inherit accounting authority from the other.
        if self.source == ProviderObservationSource.OFFICIAL_API:
            usage_capability = ProviderObservationCapability.AGGREGATE_USAGE_API
            cost_capability = ProviderObservationCapability.AGGREGATE_COST_API
        else:
            usage_capability = ProviderObservationCapability.AGGREGATE_USAGE_CONSOLE_EXPORT
            cost_capability = ProviderObservationCapability.AGGREGATE_COST_CONSOLE_EXPORT
        if usage_metrics_present and usage_capability not in capabilities:
            raise ValueError(
                "This provider has no documented aggregate usage API or console-export capability in the current capability registry."
            )
        if cost_metric_present and cost_capability not in capabilities:
            raise ValueError(
                "This provider has no documented aggregate cost API or console-export capability in the current capability registry."
            )

        # The official API exposes distinct endpoint/result contracts. Checking
        # capabilities first ensures non-OpenAI providers fail on their actual
        # missing capability, rather than being described as unknown OpenAI paths.
        if self.source == ProviderObservationSource.OFFICIAL_API:
            endpoint_metric = {
                "/v1/organization/usage/completions": "usage",
                "/v1/organization/costs": "cost",
            }.get(self.source_endpoint)
            if endpoint_metric is None:
                raise ValueError(
                    "source_endpoint is not a recognized OpenAI aggregate API endpoint."
                )
            if endpoint_metric == "usage" and not usage_metrics_present:
                raise ValueError(
                    "The OpenAI Completions Usage endpoint requires usage metrics only."
                )
            if endpoint_metric == "cost" and not cost_metric_present:
                raise ValueError(
                    "The OpenAI Costs endpoint requires cost metrics only."
                )
            unsupported_groups = set(self.group_by) - _OPENAI_GROUPS_BY_ENDPOINT[
                self.source_endpoint
            ]
            if unsupported_groups:
                raise ValueError(
                    "group_by contains dimensions unsupported by the declared OpenAI aggregate endpoint."
                )
            if endpoint_metric == "cost":
                if self.granularity != ProviderObservationGranularity.DAY:
                    raise ValueError("OpenAI Costs endpoint requires daily granularity.")
                bucket_seconds = 86_400
            else:
                bucket_seconds_by_granularity = {
                    ProviderObservationGranularity.MINUTE: 60,
                    ProviderObservationGranularity.HOUR: 3_600,
                    ProviderObservationGranularity.DAY: 86_400,
                }
                bucket_seconds = bucket_seconds_by_granularity.get(self.granularity)
                if bucket_seconds is None:
                    raise ValueError(
                        "OpenAI Completions Usage endpoint requires minute, hour, or day granularity."
                    )
            if (
                self.window_start.microsecond != 0
                or self.window_end.microsecond != 0
                or int(self.window_start.timestamp()) % bucket_seconds != 0
                or int(self.window_end.timestamp()) % bucket_seconds != 0
            ):
                raise ValueError(
                    "OpenAI aggregate window boundaries must align to complete UTC buckets."
                )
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
    def verification_assessment(self) -> ProviderObservationVerificationAssessment:
        """Return the read-only fail-closed explanation for this observation."""
        return assess_provider_observation_verification(self)

    @property
    def source_authenticated(self) -> bool:
        """None of the current aggregate ingestion paths independently authenticates source data."""
        return False

    @property
    def independently_verified(self) -> bool:
        """No current aggregate ingestion path performs independent source verification."""
        return False

    @property
    def request_level_evidence(self) -> bool:
        """Aggregate snapshots are not evidence about one request or reservation."""
        return False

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
                value = (
                    [list(item) for item in value]
                    if field.name == "group_dimensions"
                    else list(value)
                )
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


@dataclass(frozen=True)
class ProviderObservationVerificationAssessment:
    """Read-only explanation of why one aggregate snapshot is not independently verified.

    This is a blocker assessment, not a verifier. The current observation schema carries
    no provider-controlled proof envelope, provider trust anchor, verified organization
    binding, or provider-specific signature-verification result. No constructor path can
    produce a verified assessment.
    """

    observation_id: str
    provider: str
    provenance: ProviderObservationProvenance
    blockers: tuple[ProviderObservationVerificationBlocker, ...]

    def __post_init__(self) -> None:
        if (
            not isinstance(self.observation_id, str)
            or not _SAFE_REFERENCE.fullmatch(self.observation_id)
        ):
            raise ValueError("observation_id must be a safe 8-256 character reference.")
        if not isinstance(self.provider, str) or self.provider not in _PROVIDER_CAPABILITIES:
            raise ValueError("provider must be one of openai, groq, or deepseek.")
        if not isinstance(self.provenance, ProviderObservationProvenance):
            raise ValueError("provenance must be a ProviderObservationProvenance.")
        if not isinstance(self.blockers, tuple) or any(
            not isinstance(item, ProviderObservationVerificationBlocker)
            for item in self.blockers
        ):
            raise ValueError("blockers must be an immutable tuple of verification blockers.")
        if self.blockers != _provider_observation_verification_blockers(self.provenance):
            raise ValueError("blockers must exactly match the fail-closed verification policy.")

    @property
    def verification_status(self) -> str:
        """The current aggregate evidence contract can only return a blocked status."""
        return "blocked"

    @property
    def source_authenticated(self) -> bool:
        return False

    @property
    def independently_verified(self) -> bool:
        return False

    @property
    def request_level_evidence(self) -> bool:
        return False

    @property
    def settlement_eligible(self) -> bool:
        return False

    @property
    def automatic_rollup_permitted(self) -> bool:
        return False

    def as_dict(self) -> dict[str, object]:
        """Return the bounded, machine-readable blocker report for read-only views."""
        return {
            "observation_id": self.observation_id,
            "provider": self.provider,
            "provenance": self.provenance.value,
            "verification_status": self.verification_status,
            "blocking_reasons": [item.value for item in self.blockers],
            "source_authenticated": self.source_authenticated,
            "independently_verified": self.independently_verified,
            "request_level_evidence": self.request_level_evidence,
            "settlement_eligible": self.settlement_eligible,
            "automatic_rollup_permitted": self.automatic_rollup_permitted,
        }


def assess_provider_observation_verification(
    observation: ProviderUsageAggregateObservation,
) -> ProviderObservationVerificationAssessment:
    """Explain the proof gaps that block independent verification of this snapshot.

    Provider API access over authenticated HTTPS and local content hashes are useful
    controls, but this aggregate contract has no provider-controlled signed evidence,
    independently verified organization binding, trusted provider signing key, or
    provider-specific signature verifier. The result is always blocked; this function
    never promotes provenance or changes settlement/roll-up permissions.
    """
    if not isinstance(observation, ProviderUsageAggregateObservation):
        raise ValueError(
            "observation must be a ProviderUsageAggregateObservation instance."
        )
    return ProviderObservationVerificationAssessment(
        observation_id=observation.observation_id,
        provider=observation.provider,
        provenance=observation.provenance,
        blockers=_provider_observation_verification_blockers(observation.provenance),
    )


class ProviderObservationComparisonReason(str, Enum):
    """Why two aggregate snapshots cannot be compared as the same observation cell."""

    PROVIDER_MISMATCH = "provider_mismatch"
    METRIC_KIND_MISMATCH = "metric_kind_mismatch"
    METRIC_COVERAGE_MISMATCH = "metric_coverage_mismatch"
    CURRENCY_MISMATCH = "currency_mismatch"
    SCOPE_MISMATCH = "scope_mismatch"
    SCOPE_REFERENCE_MISMATCH = "scope_reference_mismatch"
    WINDOW_MISMATCH = "window_mismatch"
    GRANULARITY_MISMATCH = "granularity_mismatch"
    GROUPING_MISMATCH = "grouping_mismatch"
    GROUPING_VALUES_INCOMPLETE = "grouping_values_incomplete"
    MODEL_MISMATCH = "model_mismatch"
    INCOMPLETE_RETRIEVAL = "incomplete_retrieval"
    PROVENANCE_UNKNOWN = "provenance_unknown"
    PROVENANCE_MISMATCH = "provenance_mismatch"
    QUERY_FILTER_MISMATCH = "query_filter_mismatch"
    QUERY_FILTER_PROVENANCE_UNKNOWN = "query_filter_provenance_unknown"


@dataclass(frozen=True)
class ProviderObservationComparability:
    """A reasoned comparison gate; it never combines or reconciles metric values."""

    left_observation_id: str
    right_observation_id: str
    comparable: bool
    reason_codes: tuple[ProviderObservationComparisonReason, ...]

    def __post_init__(self) -> None:
        for name in ("left_observation_id", "right_observation_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not _SAFE_REFERENCE.fullmatch(value):
                raise ValueError(f"{name} must be a safe observation reference.")
        if type(self.comparable) is not bool:
            raise ValueError("comparable must be a boolean.")
        if not isinstance(self.reason_codes, tuple) or any(
            not isinstance(item, ProviderObservationComparisonReason)
            for item in self.reason_codes
        ):
            raise ValueError("reason_codes must be a tuple of comparison-reason enums.")
        if len(set(self.reason_codes)) != len(self.reason_codes):
            raise ValueError("reason_codes must not contain duplicates.")
        if self.comparable != (len(self.reason_codes) == 0):
            raise ValueError("comparable must be true exactly when no reason codes exist.")


_COMPARISON_METRIC_FIELDS = (
    "request_count",
    "input_tokens",
    "output_tokens",
    "cached_input_tokens",
    "cache_write_input_tokens",
    "cost_microunits",
)


def assess_provider_observation_comparability(
    left: ProviderUsageAggregateObservation,
    right: ProviderUsageAggregateObservation,
) -> ProviderObservationComparability:
    """Check whether two snapshots describe the exact same comparison cell.

    A positive result permits side-by-side comparison only. This helper does not
    sum, merge, resample, currency-convert, authenticate, or settle observations.
    Source labels may differ so an API read can be compared with a console export;
    the original source identity must still be retained by the caller.
    """
    if not isinstance(left, ProviderUsageAggregateObservation) or not isinstance(
        right, ProviderUsageAggregateObservation
    ):
        raise ValueError(
            "left and right must both be ProviderUsageAggregateObservation instances."
        )

    reasons: list[ProviderObservationComparisonReason] = []

    if left.provider != right.provider:
        reasons.append(ProviderObservationComparisonReason.PROVIDER_MISMATCH)

    left_metric_kind = "cost" if left.cost_microunits is not None else "usage"
    right_metric_kind = "cost" if right.cost_microunits is not None else "usage"
    if left_metric_kind != right_metric_kind:
        reasons.append(ProviderObservationComparisonReason.METRIC_KIND_MISMATCH)

    left_coverage = tuple(
        name for name in _COMPARISON_METRIC_FIELDS if getattr(left, name) is not None
    )
    right_coverage = tuple(
        name for name in _COMPARISON_METRIC_FIELDS if getattr(right, name) is not None
    )
    if left_coverage != right_coverage:
        reasons.append(ProviderObservationComparisonReason.METRIC_COVERAGE_MISMATCH)

    if left.currency != right.currency:
        reasons.append(ProviderObservationComparisonReason.CURRENCY_MISMATCH)
    if left.scope != right.scope:
        reasons.append(ProviderObservationComparisonReason.SCOPE_MISMATCH)
    if left.scope_reference != right.scope_reference:
        reasons.append(ProviderObservationComparisonReason.SCOPE_REFERENCE_MISMATCH)
    if (
        left.window_start != right.window_start
        or left.window_end != right.window_end
    ):
        reasons.append(ProviderObservationComparisonReason.WINDOW_MISMATCH)
    if left.granularity != right.granularity:
        reasons.append(ProviderObservationComparisonReason.GRANULARITY_MISMATCH)
    if (
        left.group_by != right.group_by
        or left.group_dimensions != right.group_dimensions
    ):
        reasons.append(ProviderObservationComparisonReason.GROUPING_MISMATCH)
    if left.source_filter_sha256 is None or right.source_filter_sha256 is None:
        reasons.append(ProviderObservationComparisonReason.QUERY_FILTER_PROVENANCE_UNKNOWN)
    elif left.source_filter_sha256 != right.source_filter_sha256:
        reasons.append(ProviderObservationComparisonReason.QUERY_FILTER_MISMATCH)
    if (
        left.provenance == ProviderObservationProvenance.LEGACY_UNKNOWN
        or right.provenance == ProviderObservationProvenance.LEGACY_UNKNOWN
    ):
        reasons.append(ProviderObservationComparisonReason.PROVENANCE_UNKNOWN)
    elif left.provenance != right.provenance:
        reasons.append(ProviderObservationComparisonReason.PROVENANCE_MISMATCH)
    left_dimension_names = {name for name, _ in left.group_dimensions}
    right_dimension_names = {name for name, _ in right.group_dimensions}
    if (
        left_dimension_names != set(left.group_by)
        or right_dimension_names != set(right.group_by)
    ):
        reasons.append(ProviderObservationComparisonReason.GROUPING_VALUES_INCOMPLETE)
    if left.model != right.model:
        reasons.append(ProviderObservationComparisonReason.MODEL_MISMATCH)
    if not left.retrieval_complete or not right.retrieval_complete:
        reasons.append(ProviderObservationComparisonReason.INCOMPLETE_RETRIEVAL)

    reason_codes = tuple(reasons)
    return ProviderObservationComparability(
        left_observation_id=left.observation_id,
        right_observation_id=right.observation_id,
        comparable=not reason_codes,
        reason_codes=reason_codes,
    )


class ProviderObservationWindowRelation(str, Enum):
    """Relationship between two UTC half-open intervals [start, end)."""

    EXACT = "exact"
    PARTIAL_OVERLAP = "partial_overlap"
    DISJOINT = "disjoint"


class ProviderObservationOverlapKind(str, Enum):
    """Conservative pairwise classification; never a deduplication command."""

    DIFFERENT_CELL = "different_cell"
    INCOMPLETE_GROUPING = "incomplete_grouping"
    INCOMPLETE_PROVENANCE = "incomplete_provenance"
    INCOMPLETE_QUERY_FILTER_PROVENANCE = "incomplete_query_filter_provenance"
    INCOMPLETE_RETRIEVAL = "incomplete_retrieval"
    DISJOINT = "disjoint"
    EXACT_DUPLICATE_CANDIDATE = "exact_duplicate_candidate"
    SAME_WINDOW_CONFLICT = "same_window_conflict"
    PARTIAL_OVERLAP = "partial_overlap"


class ProviderObservationSourceRelation(str, Enum):
    """Whether an acquisition-source precedence policy would be needed."""

    SAME_SOURCE = "same_source"
    DIFFERENT_SOURCE_UNCONFIGURED = "different_source_unconfigured"


@dataclass(frozen=True)
class ProviderObservationOverlapAssessment:
    """Pairwise overlap/duplicate classification without automatic resolution."""

    left_observation_id: str
    right_observation_id: str
    window_relation: ProviderObservationWindowRelation
    relationship: ProviderObservationOverlapKind
    source_relation: ProviderObservationSourceRelation
    requires_source_precedence_review: bool
    automatic_resolution_permitted: bool = False

    def __post_init__(self) -> None:
        for name in ("left_observation_id", "right_observation_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not _SAFE_REFERENCE.fullmatch(value):
                raise ValueError(f"{name} must be a safe observation reference.")
        if not isinstance(self.window_relation, ProviderObservationWindowRelation):
            raise ValueError("window_relation must be a ProviderObservationWindowRelation.")
        if not isinstance(self.relationship, ProviderObservationOverlapKind):
            raise ValueError("relationship must be a ProviderObservationOverlapKind.")
        if not isinstance(self.source_relation, ProviderObservationSourceRelation):
            raise ValueError("source_relation must be a ProviderObservationSourceRelation.")
        if type(self.requires_source_precedence_review) is not bool:
            raise ValueError("requires_source_precedence_review must be a boolean.")
        if type(self.automatic_resolution_permitted) is not bool:
            raise ValueError("automatic_resolution_permitted must be a boolean.")
        if self.automatic_resolution_permitted:
            raise ValueError("Automatic duplicate or overlap resolution is not permitted.")
        if self.relationship in (
            ProviderObservationOverlapKind.EXACT_DUPLICATE_CANDIDATE,
            ProviderObservationOverlapKind.SAME_WINDOW_CONFLICT,
        ) and self.window_relation != ProviderObservationWindowRelation.EXACT:
            raise ValueError("Exact-window classifications require identical windows.")
        if (
            self.relationship == ProviderObservationOverlapKind.PARTIAL_OVERLAP
            and self.window_relation != ProviderObservationWindowRelation.PARTIAL_OVERLAP
        ):
            raise ValueError("Partial-overlap classification requires partial window overlap.")
        if (
            self.relationship == ProviderObservationOverlapKind.DISJOINT
            and self.window_relation != ProviderObservationWindowRelation.DISJOINT
        ):
            raise ValueError("Disjoint classification requires disjoint windows.")
        expected_precedence_review = (
            self.source_relation
            == ProviderObservationSourceRelation.DIFFERENT_SOURCE_UNCONFIGURED
            and self.window_relation != ProviderObservationWindowRelation.DISJOINT
            and self.relationship in (
                ProviderObservationOverlapKind.INCOMPLETE_RETRIEVAL,
                ProviderObservationOverlapKind.EXACT_DUPLICATE_CANDIDATE,
                ProviderObservationOverlapKind.SAME_WINDOW_CONFLICT,
                ProviderObservationOverlapKind.PARTIAL_OVERLAP,
            )
        )
        if self.requires_source_precedence_review != expected_precedence_review:
            raise ValueError("Source-precedence review flag is inconsistent with the assessment.")


def assess_provider_observation_overlap(
    left: ProviderUsageAggregateObservation,
    right: ProviderUsageAggregateObservation,
) -> ProviderObservationOverlapAssessment:
    """Classify overlap/duplicates while leaving source precedence unresolved.

    Intervals are half-open: [window_start, window_end). Adjacent buckets whose
    boundary touches are disjoint. Exact same-window/same-value records are only
    duplicate candidates; different-source precedence is never inferred. Partial
    overlaps and same-window value conflicts are retained for owner review.
    No record is selected, removed, merged, summed, or settled.
    """
    if not isinstance(left, ProviderUsageAggregateObservation) or not isinstance(
        right, ProviderUsageAggregateObservation
    ):
        raise ValueError(
            "left and right must both be ProviderUsageAggregateObservation instances."
        )

    if (
        left.window_start == right.window_start
        and left.window_end == right.window_end
    ):
        window_relation = ProviderObservationWindowRelation.EXACT
    elif max(left.window_start, right.window_start) < min(
        left.window_end, right.window_end
    ):
        window_relation = ProviderObservationWindowRelation.PARTIAL_OVERLAP
    else:
        window_relation = ProviderObservationWindowRelation.DISJOINT

    same_source = left.source == right.source
    source_relation = (
        ProviderObservationSourceRelation.SAME_SOURCE
        if same_source
        else ProviderObservationSourceRelation.DIFFERENT_SOURCE_UNCONFIGURED
    )

    left_metric_coverage = tuple(
        name for name in _COMPARISON_METRIC_FIELDS if getattr(left, name) is not None
    )
    right_metric_coverage = tuple(
        name for name in _COMPARISON_METRIC_FIELDS if getattr(right, name) is not None
    )
    left_group_values_complete = {
        name for name, _ in left.group_dimensions
    } == set(left.group_by)
    right_group_values_complete = {
        name for name, _ in right.group_dimensions
    } == set(right.group_by)
    grouping_identity_complete = (
        left_group_values_complete and right_group_values_complete
    )
    query_filter_identity_complete = (
        left.source_filter_sha256 is not None
        and right.source_filter_sha256 is not None
    )
    provenance_identity_complete = (
        left.provenance != ProviderObservationProvenance.LEGACY_UNKNOWN
        and right.provenance != ProviderObservationProvenance.LEGACY_UNKNOWN
    )
    same_comparison_cell = (
        left.provider == right.provider
        and left_metric_coverage == right_metric_coverage
        and left.currency == right.currency
        and left.scope == right.scope
        and left.scope_reference == right.scope_reference
        and left.granularity == right.granularity
        and left.group_by == right.group_by
        and left.group_dimensions == right.group_dimensions
        and left.source_filter_sha256 == right.source_filter_sha256
        and left.provenance == right.provenance
        and left.model == right.model
    )
    overlapping = window_relation != ProviderObservationWindowRelation.DISJOINT
    requires_precedence_review = (
        same_comparison_cell
        and grouping_identity_complete
        and query_filter_identity_complete
        and provenance_identity_complete
        and overlapping
        and not same_source
    )

    if not grouping_identity_complete:
        relationship = ProviderObservationOverlapKind.INCOMPLETE_GROUPING
    elif not query_filter_identity_complete:
        relationship = ProviderObservationOverlapKind.INCOMPLETE_QUERY_FILTER_PROVENANCE
    elif not provenance_identity_complete:
        relationship = ProviderObservationOverlapKind.INCOMPLETE_PROVENANCE
    elif not same_comparison_cell:
        relationship = ProviderObservationOverlapKind.DIFFERENT_CELL
    elif not left.retrieval_complete or not right.retrieval_complete:
        relationship = ProviderObservationOverlapKind.INCOMPLETE_RETRIEVAL
    elif window_relation == ProviderObservationWindowRelation.DISJOINT:
        relationship = ProviderObservationOverlapKind.DISJOINT
    elif window_relation == ProviderObservationWindowRelation.PARTIAL_OVERLAP:
        relationship = ProviderObservationOverlapKind.PARTIAL_OVERLAP
    else:
        left_values = tuple(getattr(left, name) for name in _COMPARISON_METRIC_FIELDS)
        right_values = tuple(getattr(right, name) for name in _COMPARISON_METRIC_FIELDS)
        relationship = (
            ProviderObservationOverlapKind.EXACT_DUPLICATE_CANDIDATE
            if left_values == right_values
            else ProviderObservationOverlapKind.SAME_WINDOW_CONFLICT
        )

    return ProviderObservationOverlapAssessment(
        left_observation_id=left.observation_id,
        right_observation_id=right.observation_id,
        window_relation=window_relation,
        relationship=relationship,
        source_relation=source_relation,
        requires_source_precedence_review=requires_precedence_review,
        automatic_resolution_permitted=False,
    )


_MAX_PROVIDER_OBSERVATIONS_PER_COLLECTION = 100


@dataclass(frozen=True)
class ProviderObservationCoverageGap:
    """A target interval not covered by any fully retrieved observation."""

    window_start: datetime
    window_end: datetime

    def __post_init__(self) -> None:
        start = _utc_datetime(self.window_start, "window_start")
        end = _utc_datetime(self.window_end, "window_end")
        if end <= start:
            raise ValueError("coverage-gap window_end must be later than window_start.")
        object.__setattr__(self, "window_start", start)
        object.__setattr__(self, "window_end", end)


@dataclass(frozen=True)
class ProviderObservationCollectionAssessment:
    """Bounded collection scan; reports candidate groups and temporal gaps only."""

    observation_ids: tuple[str, ...]
    target_window_start: datetime
    target_window_end: datetime
    pair_assessments: tuple[ProviderObservationOverlapAssessment, ...]
    coverage_gaps: tuple[ProviderObservationCoverageGap, ...]
    incomplete_observation_ids: tuple[str, ...]
    automatic_resolution_permitted: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.observation_ids, tuple):
            raise ValueError("observation_ids must be an immutable tuple.")
        if not 1 <= len(self.observation_ids) <= _MAX_PROVIDER_OBSERVATIONS_PER_COLLECTION:
            raise ValueError(
                f"observation_ids must contain 1-{_MAX_PROVIDER_OBSERVATIONS_PER_COLLECTION} "
                "unique IDs."
            )
        if any(
            not isinstance(item, str) or not _SAFE_REFERENCE.fullmatch(item)
            for item in self.observation_ids
        ):
            raise ValueError("observation_ids must contain safe observation references.")
        if len(set(self.observation_ids)) != len(self.observation_ids):
            raise ValueError("observation_ids must not contain duplicates.")

        target_start = _utc_datetime(self.target_window_start, "target_window_start")
        target_end = _utc_datetime(self.target_window_end, "target_window_end")
        if target_end <= target_start:
            raise ValueError("target_window_end must be later than target_window_start.")
        object.__setattr__(self, "target_window_start", target_start)
        object.__setattr__(self, "target_window_end", target_end)

        if not isinstance(self.pair_assessments, tuple) or any(
            not isinstance(item, ProviderObservationOverlapAssessment)
            for item in self.pair_assessments
        ):
            raise ValueError(
                "pair_assessments must be an immutable tuple of overlap assessments."
            )
        expected_pairs = {
            frozenset((self.observation_ids[left], self.observation_ids[right]))
            for left in range(len(self.observation_ids))
            for right in range(left + 1, len(self.observation_ids))
        }
        actual_pairs = [
            frozenset((item.left_observation_id, item.right_observation_id))
            for item in self.pair_assessments
        ]
        if (
            any(len(pair) != 2 for pair in actual_pairs)
            or len(actual_pairs) != len(expected_pairs)
            or set(actual_pairs) != expected_pairs
        ):
            raise ValueError(
                "pair_assessments must contain exactly one assessment for every "
                "distinct observation pair."
            )
        if any(item.automatic_resolution_permitted for item in self.pair_assessments):
            raise ValueError("Collection assessments cannot permit automatic resolution.")

        if not isinstance(self.coverage_gaps, tuple) or any(
            not isinstance(item, ProviderObservationCoverageGap)
            for item in self.coverage_gaps
        ):
            raise ValueError(
                "coverage_gaps must be an immutable tuple of ProviderObservationCoverageGap values."
            )
        previous_gap_end: datetime | None = None
        for gap in self.coverage_gaps:
            if (
                gap.window_start < target_start
                or gap.window_end > target_end
                or (
                    previous_gap_end is not None
                    and gap.window_start <= previous_gap_end
                )
            ):
                raise ValueError(
                    "coverage_gaps must be ordered, non-overlapping, non-adjacent, "
                    "and inside the target window."
                )
            previous_gap_end = gap.window_end

        if not isinstance(self.incomplete_observation_ids, tuple) or any(
            not isinstance(item, str) for item in self.incomplete_observation_ids
        ):
            raise ValueError("incomplete_observation_ids must be an immutable tuple.")
        if (
            len(set(self.incomplete_observation_ids))
            != len(self.incomplete_observation_ids)
            or not set(self.incomplete_observation_ids).issubset(self.observation_ids)
        ):
            raise ValueError(
                "incomplete_observation_ids must be unique members of observation_ids."
            )
        if type(self.automatic_resolution_permitted) is not bool:
            raise ValueError("automatic_resolution_permitted must be a boolean.")
        if self.automatic_resolution_permitted:
            raise ValueError("Automatic collection resolution is not permitted.")

    @property
    def pair_count(self) -> int:
        return len(self.pair_assessments)

    @property
    def coverage_complete(self) -> bool:
        """True only when fully retrieved observations cover the target interval."""
        return not self.coverage_gaps

    @property
    def duplicate_candidate_pairs(
        self,
    ) -> tuple[ProviderObservationOverlapAssessment, ...]:
        return tuple(
            item
            for item in self.pair_assessments
            if item.relationship == ProviderObservationOverlapKind.EXACT_DUPLICATE_CANDIDATE
        )

    @property
    def duplicate_candidate_groups(self) -> tuple[tuple[str, ...], ...]:
        """Connected candidate groups; every source observation remains retained."""
        adjacency: dict[str, set[str]] = {}
        for item in self.duplicate_candidate_pairs:
            adjacency.setdefault(item.left_observation_id, set()).add(
                item.right_observation_id
            )
            adjacency.setdefault(item.right_observation_id, set()).add(
                item.left_observation_id
            )

        visited: set[str] = set()
        groups: list[tuple[str, ...]] = []
        for observation_id in self.observation_ids:
            if observation_id not in adjacency or observation_id in visited:
                continue
            pending = [observation_id]
            members: set[str] = set()
            while pending:
                current_id = pending.pop()
                if current_id in visited:
                    continue
                visited.add(current_id)
                members.add(current_id)
                pending.extend(adjacency.get(current_id, ()))
            if len(members) > 1:
                groups.append(tuple(sorted(members)))
        return tuple(sorted(groups))

    @property
    def conflict_pairs(self) -> tuple[ProviderObservationOverlapAssessment, ...]:
        return tuple(
            item
            for item in self.pair_assessments
            if item.relationship == ProviderObservationOverlapKind.SAME_WINDOW_CONFLICT
        )

    @property
    def partial_overlap_pairs(self) -> tuple[ProviderObservationOverlapAssessment, ...]:
        return tuple(
            item
            for item in self.pair_assessments
            if item.relationship == ProviderObservationOverlapKind.PARTIAL_OVERLAP
        )

    @property
    def source_precedence_review_pairs(
        self,
    ) -> tuple[ProviderObservationOverlapAssessment, ...]:
        return tuple(
            item
            for item in self.pair_assessments
            if item.requires_source_precedence_review
        )

    @property
    def incomplete_retrieval_pairs(
        self,
    ) -> tuple[ProviderObservationOverlapAssessment, ...]:
        return tuple(
            item
            for item in self.pair_assessments
            if item.relationship == ProviderObservationOverlapKind.INCOMPLETE_RETRIEVAL
        )


def _provider_observation_collection_cell(
    observation: ProviderUsageAggregateObservation,
) -> tuple[object, ...]:
    """Identity dimensions that must match before a collection can be partitioned."""
    metric_coverage = tuple(
        name for name in _COMPARISON_METRIC_FIELDS if getattr(observation, name) is not None
    )
    return (
        observation.provider,
        metric_coverage,
        observation.currency,
        observation.scope,
        observation.scope_reference,
        observation.granularity,
        observation.group_by,
        observation.group_dimensions,
        observation.source_filter_sha256,
        observation.provenance,
        observation.model,
    )


def _require_complete_collection_grouping(
    observation: ProviderUsageAggregateObservation,
) -> None:
    dimension_names = {name for name, _ in observation.group_dimensions}
    dimension_values = dict(observation.group_dimensions)
    if (
        dimension_names != set(observation.group_by)
        or any(value is None for value in dimension_values.values())
    ):
        raise ValueError(
            "collection analysis requires every declared grouping dimension to "
            "have a non-null returned value."
        )
    if observation.source_filter_sha256 is None:
        raise ValueError(
            "collection analysis requires a known source_filter_sha256 fingerprint."
        )
    if observation.provenance == ProviderObservationProvenance.LEGACY_UNKNOWN:
        raise ValueError(
            "collection analysis requires a known observation provenance classification."
        )


def assess_provider_observation_collection(
    observations: tuple[ProviderUsageAggregateObservation, ...],
    *,
    target_window_start: datetime,
    target_window_end: datetime,
) -> ProviderObservationCollectionAssessment:
    """Scan one bounded semantic cell and report pair relationships and time gaps.

    The collection must contain 1-100 unique observation IDs from one exact
    provider/metric/currency/scope/granularity/group/model cell. Acquisition
    sources, time windows, retrieval completeness, and metric values may differ.
    Only fully retrieved windows contribute temporal coverage. Coverage uses
    interval union only; it never adds metric values or combines source records.
    Duplicate groups are review candidates, not instructions to delete or merge.
    """
    if not isinstance(observations, tuple):
        raise ValueError("observations must be supplied as an immutable tuple.")
    if not 1 <= len(observations) <= _MAX_PROVIDER_OBSERVATIONS_PER_COLLECTION:
        raise ValueError(
            f"observations must contain 1-{_MAX_PROVIDER_OBSERVATIONS_PER_COLLECTION} items."
        )
    if any(
        not isinstance(item, ProviderUsageAggregateObservation)
        for item in observations
    ):
        raise ValueError(
            "observations must contain only ProviderUsageAggregateObservation instances."
        )

    observation_ids = tuple(item.observation_id for item in observations)
    if len(set(observation_ids)) != len(observation_ids):
        raise ValueError("observation IDs must be unique within a collection.")

    for item in observations:
        _require_complete_collection_grouping(item)
    cell = _provider_observation_collection_cell(observations[0])
    if any(_provider_observation_collection_cell(item) != cell for item in observations[1:]):
        raise ValueError(
            "all observations in a collection must describe the same semantic reporting cell."
        )

    target_start = _utc_datetime(target_window_start, "target_window_start")
    target_end = _utc_datetime(target_window_end, "target_window_end")
    if target_end <= target_start:
        raise ValueError("target_window_end must be later than target_window_start.")

    pair_assessments = tuple(
        assess_provider_observation_overlap(observations[left], observations[right])
        for left in range(len(observations))
        for right in range(left + 1, len(observations))
    )

    # Build temporal coverage from complete retrievals only. This is a set-union
    # operation over intervals, not arithmetic over the underlying metric values.
    complete_windows: list[tuple[datetime, datetime]] = []
    incomplete_ids: list[str] = []
    for item in observations:
        if not item.retrieval_complete:
            incomplete_ids.append(item.observation_id)
            continue
        clipped_start = max(item.window_start, target_start)
        clipped_end = min(item.window_end, target_end)
        if clipped_start < clipped_end:
            complete_windows.append((clipped_start, clipped_end))
    complete_windows.sort()

    coverage_gaps: list[ProviderObservationCoverageGap] = []
    cursor = target_start
    for window_start, window_end in complete_windows:
        if window_start > cursor:
            coverage_gaps.append(
                ProviderObservationCoverageGap(cursor, window_start)
            )
        if window_end > cursor:
            cursor = window_end
    if cursor < target_end:
        coverage_gaps.append(ProviderObservationCoverageGap(cursor, target_end))

    return ProviderObservationCollectionAssessment(
        observation_ids=observation_ids,
        target_window_start=target_start,
        target_window_end=target_end,
        pair_assessments=pair_assessments,
        coverage_gaps=tuple(coverage_gaps),
        incomplete_observation_ids=tuple(incomplete_ids),
        automatic_resolution_permitted=False,
    )


class ProviderObservationPartitionBlocker(str, Enum):
    """Why a collection is not a clean, source-homogeneous time partition."""

    INCOMPLETE_RETRIEVAL = "incomplete_retrieval"
    COVERAGE_GAP = "coverage_gap"
    WINDOW_OUTSIDE_TARGET = "window_outside_target"
    SOURCE_PATH_MISMATCH = "source_path_mismatch"
    DUPLICATE_CANDIDATE = "duplicate_candidate"
    SAME_WINDOW_CONFLICT = "same_window_conflict"
    PARTIAL_OVERLAP = "partial_overlap"
    SOURCE_PRECEDENCE_REVIEW = "source_precedence_review"


@dataclass(frozen=True)
class ProviderObservationPartitionAssessment:
    """Structural partition result; never an authentication or roll-up approval."""

    collection: ProviderObservationCollectionAssessment
    blockers: tuple[ProviderObservationPartitionBlocker, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.collection, ProviderObservationCollectionAssessment):
            raise ValueError("collection must be a ProviderObservationCollectionAssessment.")
        if not isinstance(self.blockers, tuple) or any(
            not isinstance(item, ProviderObservationPartitionBlocker)
            for item in self.blockers
        ):
            raise ValueError(
                "blockers must be an immutable tuple of ProviderObservationPartitionBlocker values."
            )
        if len(set(self.blockers)) != len(self.blockers):
            raise ValueError("partition blockers must be unique.")
        canonical_order = tuple(
            blocker for blocker in ProviderObservationPartitionBlocker
            if blocker in set(self.blockers)
        )
        if self.blockers != canonical_order:
            raise ValueError("partition blockers must use the canonical enum order.")

        required = set()
        if self.collection.incomplete_observation_ids:
            required.add(ProviderObservationPartitionBlocker.INCOMPLETE_RETRIEVAL)
        if self.collection.coverage_gaps:
            required.add(ProviderObservationPartitionBlocker.COVERAGE_GAP)
        if self.collection.duplicate_candidate_pairs:
            required.add(ProviderObservationPartitionBlocker.DUPLICATE_CANDIDATE)
        if self.collection.conflict_pairs:
            required.add(ProviderObservationPartitionBlocker.SAME_WINDOW_CONFLICT)
        if self.collection.partial_overlap_pairs:
            required.add(ProviderObservationPartitionBlocker.PARTIAL_OVERLAP)
        if self.collection.source_precedence_review_pairs:
            required.add(ProviderObservationPartitionBlocker.SOURCE_PRECEDENCE_REVIEW)
        if not required.issubset(set(self.blockers)):
            raise ValueError("partition assessment omits a blocker required by its collection.")

    @property
    def partition_structure_complete(self) -> bool:
        """True only when coverage is exact and windows are non-overlapping."""
        return not self.blockers

    @property
    def source_authenticated(self) -> bool:
        """The structural assessment never authenticates the acquisition source."""
        return False

    @property
    def automatic_rollup_permitted(self) -> bool:
        """No structural partition result authorizes metric arithmetic."""
        return False


def assess_provider_observation_partition(
    observations: tuple[ProviderUsageAggregateObservation, ...],
    *,
    target_window_start: datetime,
    target_window_end: datetime,
) -> ProviderObservationPartitionAssessment:
    """Check whether observations form one exact, source-homogeneous partition.

    A structurally complete result requires fully retrieved, gap-free, in-target,
    pairwise non-overlapping windows from one exact source type and endpoint.
    This is only a prerequisite for human review. It does not authenticate data,
    establish source authority, authorize metric roll-ups, convert currencies,
    reconcile a reservation, settle spend, or remove any observation.
    """
    collection = assess_provider_observation_collection(
        observations,
        target_window_start=target_window_start,
        target_window_end=target_window_end,
    )
    blockers: set[ProviderObservationPartitionBlocker] = set()

    if collection.incomplete_observation_ids:
        blockers.add(ProviderObservationPartitionBlocker.INCOMPLETE_RETRIEVAL)
    if collection.coverage_gaps:
        blockers.add(ProviderObservationPartitionBlocker.COVERAGE_GAP)
    if any(
        item.window_start < collection.target_window_start
        or item.window_end > collection.target_window_end
        for item in observations
    ):
        blockers.add(ProviderObservationPartitionBlocker.WINDOW_OUTSIDE_TARGET)

    first = observations[0]
    if any(
        item.source != first.source or item.source_endpoint != first.source_endpoint
        for item in observations[1:]
    ):
        blockers.add(ProviderObservationPartitionBlocker.SOURCE_PATH_MISMATCH)
    if collection.duplicate_candidate_pairs:
        blockers.add(ProviderObservationPartitionBlocker.DUPLICATE_CANDIDATE)
    if collection.conflict_pairs:
        blockers.add(ProviderObservationPartitionBlocker.SAME_WINDOW_CONFLICT)
    if collection.partial_overlap_pairs:
        blockers.add(ProviderObservationPartitionBlocker.PARTIAL_OVERLAP)
    if collection.source_precedence_review_pairs:
        blockers.add(ProviderObservationPartitionBlocker.SOURCE_PRECEDENCE_REVIEW)

    ordered_blockers = tuple(
        blocker for blocker in ProviderObservationPartitionBlocker
        if blocker in blockers
    )
    return ProviderObservationPartitionAssessment(
        collection=collection,
        blockers=ordered_blockers,
    )


class ProviderUsageObservationError(RuntimeError):
    """Base class for aggregate-observation journal errors."""


class ProviderUsageObservationConflict(ProviderUsageObservationError):
    """An observation ID was reused for different immutable content."""


_OBSERVATION_ACTOR = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:@-]{0,63}$")
_OBSERVATION_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/#-]{7,255}$")


def _observation_timestamp(value: datetime | None) -> str:
    if value is None:
        value = datetime.now(timezone.utc)
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("recorded_at must be a timezone-aware datetime.")
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _observation_actor(value: str) -> str:
    if not isinstance(value, str) or not _OBSERVATION_ACTOR.fullmatch(value):
        raise ValueError("recorded_by must be a safe 1-64 character actor identifier.")
    return value


def _observation_record_digest(payload_json: str, recorded_by: str, recorded_at: str) -> str:
    envelope = json.dumps(
        {
            "observation": json.loads(payload_json),
            "recorded_by": recorded_by,
            "recorded_at": recorded_at,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("utf-8")
    return hashlib.sha256(envelope).hexdigest()


def _observation_from_payload(payload: dict[str, object]) -> ProviderUsageAggregateObservation:
    required = {field.name for field in fields(ProviderUsageAggregateObservation)}
    legacy_optional = {
        "group_dimensions", "source_query_sha256", "source_filter_sha256", "provenance"
    }
    missing = required - set(payload) if isinstance(payload, dict) else required
    if (
        not isinstance(payload, dict)
        or not missing.issubset(legacy_optional)
        or set(payload) - required
    ):
        raise ValueError("Aggregate observation payload has unexpected or missing fields.")
    data = dict(payload)
    data.setdefault("group_dimensions", [])
    data.setdefault("source_query_sha256", None)
    data.setdefault("source_filter_sha256", None)
    data.setdefault("provenance", ProviderObservationProvenance.LEGACY_UNKNOWN)
    data["source"] = ProviderObservationSource(data["source"])
    data["provenance"] = ProviderObservationProvenance(data["provenance"])
    data["scope"] = ProviderObservationScope(data["scope"])
    data["granularity"] = ProviderObservationGranularity(data["granularity"])
    for name in ("window_start", "window_end", "observed_at"):
        value = data[name]
        if not isinstance(value, str):
            raise ValueError(f"{name} must be a serialized timestamp.")
        data[name] = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not isinstance(data["group_by"], list):
        raise ValueError("group_by must be a serialized list.")
    data["group_by"] = tuple(data["group_by"])
    if not isinstance(data["group_dimensions"], list):
        raise ValueError("group_dimensions must be a serialized list.")
    dimensions: list[tuple[str, str | bool | None]] = []
    for item in data["group_dimensions"]:
        if not isinstance(item, list) or len(item) != 2:
            raise ValueError("group_dimensions entries must be serialized pairs.")
        dimensions.append((item[0], item[1]))
    data["group_dimensions"] = tuple(dimensions)
    return ProviderUsageAggregateObservation(**data)


@dataclass(frozen=True)
class ProviderUsageObservationIntegrityAudit:
    """Bounded read-only integrity scan; not source authentication or settlement evidence."""

    provider: str | None
    scanned_count: int
    valid_count: int
    invalid_count: int
    invalid_observation_ids: tuple[str, ...]
    scan_truncated: bool
    invalid_reference_list_truncated: bool

    def __post_init__(self) -> None:
        if self.provider is not None and (
            not isinstance(self.provider, str) or self.provider not in _PROVIDER_CAPABILITIES
        ):
            raise ValueError("provider must be None or one of openai, groq, or deepseek.")
        for name in ("scanned_count", "valid_count", "invalid_count"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer.")
        if self.valid_count + self.invalid_count != self.scanned_count:
            raise ValueError("valid_count plus invalid_count must equal scanned_count.")
        if not isinstance(self.invalid_observation_ids, tuple) or any(
            not isinstance(item, str) or len(item) > 256
            for item in self.invalid_observation_ids
        ):
            raise ValueError("invalid_observation_ids must be an immutable tuple of bounded strings.")
        if len(self.invalid_observation_ids) > self.invalid_count:
            raise ValueError("invalid_observation_ids cannot exceed invalid_count.")
        if len(set(self.invalid_observation_ids)) != len(self.invalid_observation_ids):
            raise ValueError("invalid_observation_ids must be unique.")
        if type(self.scan_truncated) is not bool:
            raise ValueError("scan_truncated must be a boolean.")
        if type(self.invalid_reference_list_truncated) is not bool:
            raise ValueError("invalid_reference_list_truncated must be a boolean.")
        if self.invalid_reference_list_truncated != (
            len(self.invalid_observation_ids) < self.invalid_count
        ):
            raise ValueError("invalid_reference_list_truncated is inconsistent with invalid_count.")

    @property
    def all_scanned_records_valid(self) -> bool:
        """True only for the rows actually inspected, even when the scan is truncated."""
        return self.invalid_count == 0

    @property
    def journal_integrity_verified(self) -> bool:
        """True only after a complete scan with no detected invalid rows."""
        return not self.scan_truncated and self.invalid_count == 0

    @property
    def source_authenticated(self) -> bool:
        """Row digests detect inconsistency, not who supplied the underlying data."""
        return False

    @property
    def independently_verified(self) -> bool:
        """The journal contains no independent provider-verification evidence."""
        return False

    @property
    def request_level_evidence(self) -> bool:
        """The journal contains aggregate records, not one-request evidence."""
        return False

    @property
    def settlement_eligible(self) -> bool:
        """Aggregate-observation integrity never settles a request reservation."""
        return False


class ProviderUsageObservationJournal:
    """Append-only store for aggregate observations, isolated from reservation accounting.

    The journal intentionally has no foreign key or write path to spend reservations,
    usage receipts, or per-request provider evidence.
    """

    def __init__(self, database_path: str) -> None:
        if not isinstance(database_path, str) or not database_path.strip():
            raise ValueError("database_path must be a non-empty string.")
        self.database_path = database_path
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=15.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=15000")
        return connection

    def _initialize(self) -> None:
        with closing(self._connect()) as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS provider_usage_aggregate_observations(
                    observation_id TEXT PRIMARY KEY,
                    provider TEXT NOT NULL CHECK(provider IN ('openai','groq','deepseek')),
                    scope TEXT NOT NULL CHECK(scope IN ('organization','project','api_key','account')),
                    scope_reference TEXT NOT NULL,
                    granularity TEXT NOT NULL CHECK(granularity IN ('minute','hour','day','custom')),
                    window_start TEXT NOT NULL,
                    window_end TEXT NOT NULL,
                    retrieval_complete INTEGER NOT NULL CHECK(retrieval_complete IN (0,1)),
                    payload_json TEXT NOT NULL,
                    content_sha256 TEXT NOT NULL CHECK(length(content_sha256)=64),
                    recorded_by TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    record_sha256 TEXT NOT NULL CHECK(length(record_sha256)=64)
                );
                CREATE INDEX IF NOT EXISTS provider_usage_aggregate_observations_window_idx
                    ON provider_usage_aggregate_observations(provider, window_start, window_end);
                CREATE INDEX IF NOT EXISTS provider_usage_aggregate_observations_scope_idx
                    ON provider_usage_aggregate_observations(provider, scope, scope_reference, recorded_at);
                CREATE TRIGGER IF NOT EXISTS provider_usage_aggregate_observations_no_update
                    BEFORE UPDATE ON provider_usage_aggregate_observations
                    BEGIN
                        SELECT RAISE(ABORT, 'provider aggregate observations are immutable');
                    END;
                CREATE TRIGGER IF NOT EXISTS provider_usage_aggregate_observations_no_delete
                    BEFORE DELETE ON provider_usage_aggregate_observations
                    BEGIN
                        SELECT RAISE(ABORT, 'provider aggregate observations are immutable');
                    END;
                """
            )

    @staticmethod
    def _view(row: sqlite3.Row) -> dict[str, object]:
        result: dict[str, object] = {
            "observation_id": row["observation_id"],
            "recorded_by": row["recorded_by"],
            "recorded_at": row["recorded_at"],
            "content_sha256": row["content_sha256"],
            "record_sha256": row["record_sha256"],
            "observation": None,
            "integrity_status": "invalid",
            "integrity_error": "observation_integrity_check_failed",
            "source_authenticated": False,
            "independently_verified": False,
            "request_level_evidence": False,
            "settlement_eligible": False,
            "verification_assessment": None,
        }
        try:
            payload = json.loads(row["payload_json"])
            if not isinstance(payload, dict):
                raise ValueError("Aggregate observation payload must be an object.")
            legacy_fields = {field.name for field in fields(ProviderUsageAggregateObservation)} - set(payload)
            observation = _observation_from_payload(payload)
            canonical_payload = observation.canonical_payload()
            for legacy_field in legacy_fields:
                canonical_payload.pop(legacy_field)
            canonical_json = json.dumps(
                canonical_payload,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=True,
            )
            if canonical_json != row["payload_json"]:
                raise ValueError("Aggregate observation JSON is not canonical.")
            if observation.observation_id != row["observation_id"]:
                raise ValueError("Observation ID does not match the row key.")
            if observation.provider != row["provider"]:
                raise ValueError("Provider does not match the indexed row field.")
            if observation.scope.value != row["scope"]:
                raise ValueError("Scope does not match the indexed row field.")
            if observation.scope_reference != row["scope_reference"]:
                raise ValueError("Scope reference does not match the indexed row field.")
            if observation.granularity.value != row["granularity"]:
                raise ValueError("Granularity does not match the indexed row field.")
            if observation.window_start.isoformat().replace("+00:00", "Z") != row["window_start"]:
                raise ValueError("Window start does not match the indexed row field.")
            if observation.window_end.isoformat().replace("+00:00", "Z") != row["window_end"]:
                raise ValueError("Window end does not match the indexed row field.")
            if int(observation.retrieval_complete) != row["retrieval_complete"]:
                raise ValueError("Pagination state does not match the indexed row field.")
            expected_content_sha256 = (
                hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()
                if legacy_fields
                else observation.content_sha256
            )
            if expected_content_sha256 != row["content_sha256"]:
                raise ValueError("Aggregate observation content digest mismatch.")
            actor = _observation_actor(row["recorded_by"])
            recorded_at = _observation_timestamp(
                datetime.fromisoformat(row["recorded_at"].replace("Z", "+00:00"))
            )
            if recorded_at != row["recorded_at"]:
                raise ValueError("Recorded timestamp is not canonical UTC.")
            expected_record_digest = _observation_record_digest(
                row["payload_json"], actor, recorded_at
            )
            if expected_record_digest != row["record_sha256"]:
                raise ValueError("Aggregate observation record digest mismatch.")
        except (TypeError, ValueError, KeyError, json.JSONDecodeError):
            return result

        result.update(
            {
                "observation": observation.canonical_payload(),
                "integrity_status": "valid",
                "integrity_error": None,
                "retrieval_complete": observation.retrieval_complete,
                "verification_assessment": assess_provider_observation_verification(observation).as_dict(),
            }
        )
        return result

    def record(
        self,
        observation: ProviderUsageAggregateObservation,
        *,
        recorded_by: str,
        now: datetime | None = None,
    ) -> dict[str, object]:
        """Persist one aggregate snapshot; identical observation IDs are idempotent."""
        if not isinstance(observation, ProviderUsageAggregateObservation):
            raise ValueError("observation must be a ProviderUsageAggregateObservation.")
        actor = _observation_actor(recorded_by)
        recorded_at = _observation_timestamp(now)
        payload_json = json.dumps(
            observation.canonical_payload(),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        )
        content_sha256 = observation.content_sha256
        record_sha256 = _observation_record_digest(payload_json, actor, recorded_at)

        with closing(self._connect()) as connection:
            try:
                connection.execute("BEGIN IMMEDIATE")
                existing = connection.execute(
                    """SELECT * FROM provider_usage_aggregate_observations
                    WHERE observation_id=?""",
                    (observation.observation_id,),
                ).fetchone()
                if existing is not None:
                    existing_view = self._view(existing)
                    if (
                        existing_view["integrity_status"] == "valid"
                        and existing["content_sha256"] == content_sha256
                    ):
                        connection.commit()
                        return {**existing_view, "created": False}
                    raise ProviderUsageObservationConflict(
                        "Observation ID already exists with different or invalid immutable content."
                    )

                connection.execute(
                    """INSERT INTO provider_usage_aggregate_observations(
                        observation_id,provider,scope,scope_reference,granularity,
                        window_start,window_end,retrieval_complete,payload_json,
                        content_sha256,recorded_by,recorded_at,record_sha256
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        observation.observation_id,
                        observation.provider,
                        observation.scope.value,
                        observation.scope_reference,
                        observation.granularity.value,
                        observation.window_start.isoformat().replace("+00:00", "Z"),
                        observation.window_end.isoformat().replace("+00:00", "Z"),
                        int(observation.retrieval_complete),
                        payload_json,
                        content_sha256,
                        actor,
                        recorded_at,
                        record_sha256,
                    ),
                )
                row = connection.execute(
                    """SELECT * FROM provider_usage_aggregate_observations
                    WHERE observation_id=?""",
                    (observation.observation_id,),
                ).fetchone()
                connection.commit()
                return {**self._view(row), "created": True}
            except Exception:
                if connection.in_transaction:
                    connection.rollback()
                raise

    def audit_integrity(
        self,
        *,
        provider: str | None = None,
        scan_limit: int = 10_000,
        invalid_reference_limit: int = 100,
    ) -> ProviderUsageObservationIntegrityAudit:
        """Inspect a bounded journal snapshot without mutating or settling anything.

        Rows are checked with the same canonical-payload, indexed-column, content
        digest, actor, timestamp and record-digest verifier used by get/list.
        When more than scan_limit rows match, the result is explicitly truncated
        and cannot report the journal as fully verified.
        """
        if provider is not None and (
            not isinstance(provider, str) or provider not in _PROVIDER_CAPABILITIES
        ):
            raise ValueError("provider must be None or one of openai, groq, or deepseek.")
        if (
            isinstance(scan_limit, bool)
            or not isinstance(scan_limit, int)
            or not 1 <= scan_limit <= 100_000
        ):
            raise ValueError("scan_limit must be an integer between 1 and 100000.")
        if (
            isinstance(invalid_reference_limit, bool)
            or not isinstance(invalid_reference_limit, int)
            or not 1 <= invalid_reference_limit <= 1000
        ):
            raise ValueError("invalid_reference_limit must be an integer between 1 and 1000.")

        with closing(self._connect()) as connection:
            if provider is None:
                rows = connection.execute(
                    """SELECT * FROM provider_usage_aggregate_observations
                    ORDER BY rowid ASC LIMIT ?""",
                    (scan_limit + 1,),
                ).fetchall()
            else:
                rows = connection.execute(
                    """SELECT * FROM provider_usage_aggregate_observations
                    WHERE provider=? ORDER BY rowid ASC LIMIT ?""",
                    (provider, scan_limit + 1),
                ).fetchall()

        scan_truncated = len(rows) > scan_limit
        selected_rows = rows[:scan_limit]
        valid_count = 0
        invalid_count = 0
        invalid_ids: list[str] = []
        for row in selected_rows:
            view = self._view(row)
            if view["integrity_status"] == "valid":
                valid_count += 1
                continue
            invalid_count += 1
            if len(invalid_ids) < invalid_reference_limit:
                value = row["observation_id"]
                invalid_ids.append(value if isinstance(value, str) else str(value))

        return ProviderUsageObservationIntegrityAudit(
            provider=provider,
            scanned_count=len(selected_rows),
            valid_count=valid_count,
            invalid_count=invalid_count,
            invalid_observation_ids=tuple(invalid_ids),
            scan_truncated=scan_truncated,
            invalid_reference_list_truncated=len(invalid_ids) < invalid_count,
        )

    def get(self, observation_id: str) -> dict[str, object] | None:
        if not isinstance(observation_id, str) or not _OBSERVATION_ID.fullmatch(observation_id):
            raise ValueError("observation_id must be a safe 8-256 character reference.")
        with closing(self._connect()) as connection:
            row = connection.execute(
                """SELECT * FROM provider_usage_aggregate_observations
                WHERE observation_id=?""",
                (observation_id,),
            ).fetchone()
        return self._view(row) if row is not None else None

    def list(
        self,
        *,
        provider: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, object]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError("limit must be an integer between 1 and 1000.")
        if provider is not None and (
            not isinstance(provider, str) or provider not in _PROVIDER_CAPABILITIES
        ):
            raise ValueError("provider must be one of openai, groq, or deepseek.")
        with closing(self._connect()) as connection:
            if provider is None:
                rows = connection.execute(
                    """SELECT * FROM provider_usage_aggregate_observations
                    ORDER BY substr(recorded_at, 1, 19) DESC,
                        CAST(
                            CASE WHEN length(recorded_at) = 20
                                THEN '0'
                                ELSE substr(recorded_at, 21, 6)
                            END AS INTEGER
                        ) DESC,
                        rowid DESC
                    LIMIT ?""",
                    (limit,),
                ).fetchall()
            else:
                rows = connection.execute(
                    """SELECT * FROM provider_usage_aggregate_observations
                    WHERE provider=?
                    ORDER BY substr(recorded_at, 1, 19) DESC,
                        CAST(
                            CASE WHEN length(recorded_at) = 20
                                THEN '0'
                                ELSE substr(recorded_at, 21, 6)
                            END AS INTEGER
                        ) DESC,
                        rowid DESC
                    LIMIT ?""",
                    (provider, limit),
                ).fetchall()
        return [self._view(row) for row in rows]
