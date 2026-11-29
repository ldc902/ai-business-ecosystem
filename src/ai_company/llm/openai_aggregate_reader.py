from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, localcontext
from enum import Enum
import hashlib
import json
import re
from typing import Callable, Mapping, Protocol, Sequence

from .provider_observations import (
    OpenAIAPISource,
    ProviderObservationGranularity,
    ProviderObservationProvenance,
    ProviderObservationScope,
    ProviderObservationSource,
    ProviderUsageAggregateObservation,
)


class OpenAIAggregateMetric(str, Enum):
    COMPLETIONS_USAGE = "completions_usage"
    COSTS = "costs"


class OpenAIAggregateReadError(ValueError):
    """Raised when a query or synthetic provider page violates the audited contract."""


_QUERY_REFERENCE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/#-]{7,255}$")
_SAFE_FILTER_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_USAGE_GROUPS = frozenset(
    {"project_id", "user_id", "api_key_id", "model", "batch", "service_tier", "api_source"}
)
_COST_GROUPS = frozenset({"project_id", "user_id", "line_item", "api_key_id", "api_source"})
_WIDTH_SECONDS = {"1m": 60, "1h": 3600, "1d": 86400}
_USAGE_PAGE_LIMITS = {"1m": 1440, "1h": 168, "1d": 31}
_COST_PAGE_LIMIT = 180


def _aware_utc(value: datetime, name: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise OpenAIAggregateReadError(f"{name} must be a timezone-aware datetime.")
    return value.astimezone(timezone.utc)


def _epoch_seconds(value: datetime, name: str) -> int:
    timestamp = value.timestamp()
    if not timestamp.is_integer():
        raise OpenAIAggregateReadError(f"{name} must have whole-second precision.")
    return int(timestamp)


def _filter_ids(values: tuple[str, ...], name: str) -> None:
    if not isinstance(values, tuple):
        raise OpenAIAggregateReadError(f"{name} must be an immutable tuple.")
    if any(not isinstance(value, str) or not _SAFE_FILTER_ID.fullmatch(value) for value in values):
        raise OpenAIAggregateReadError(f"{name} contains an invalid provider identifier.")
    if len(set(values)) != len(values):
        raise OpenAIAggregateReadError(f"{name} must not contain duplicates.")


@dataclass(frozen=True)
class OpenAIAggregateQuery:
    """Bounded, exact-scope query definition; contains no credential or HTTP client."""

    metric: OpenAIAggregateMetric
    query_reference: str
    scope: ProviderObservationScope
    scope_reference: str
    window_start: datetime
    window_end: datetime
    bucket_width: str = "1d"
    group_by: tuple[str, ...] = ()
    project_ids: tuple[str, ...] = ()
    api_key_ids: tuple[str, ...] = ()
    user_ids: tuple[str, ...] = ()
    models: tuple[str, ...] = ()
    line_items: tuple[str, ...] = ()
    batch: bool | None = None
    limit: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.metric, OpenAIAggregateMetric):
            raise OpenAIAggregateReadError("metric must be an OpenAIAggregateMetric.")
        if (
            not isinstance(self.query_reference, str)
            or not _QUERY_REFERENCE.fullmatch(self.query_reference)
        ):
            raise OpenAIAggregateReadError("query_reference must be a safe non-secret identifier.")
        if not isinstance(self.scope, ProviderObservationScope) or self.scope not in (
            ProviderObservationScope.ORGANIZATION,
            ProviderObservationScope.PROJECT,
            ProviderObservationScope.API_KEY,
        ):
            raise OpenAIAggregateReadError("scope must be organization, project, or api_key.")
        if (
            not isinstance(self.scope_reference, str)
            or not _QUERY_REFERENCE.fullmatch(self.scope_reference)
        ):
            raise OpenAIAggregateReadError("scope_reference must be a safe non-secret identifier.")

        start = _aware_utc(self.window_start, "window_start")
        end = _aware_utc(self.window_end, "window_end")
        if end <= start:
            raise OpenAIAggregateReadError("window_end must be later than window_start.")
        start_epoch = _epoch_seconds(start, "window_start")
        end_epoch = _epoch_seconds(end, "window_end")
        object.__setattr__(self, "window_start", start)
        object.__setattr__(self, "window_end", end)

        for name in ("project_ids", "api_key_ids", "user_ids", "models"):
            _filter_ids(getattr(self, name), name)

        if self.metric == OpenAIAggregateMetric.COMPLETIONS_USAGE:
            if not isinstance(self.bucket_width, str) or self.bucket_width not in _WIDTH_SECONDS:
                raise OpenAIAggregateReadError("Usage bucket_width must be 1m, 1h, or 1d.")
            allowed_groups = _USAGE_GROUPS
            max_limit = _USAGE_PAGE_LIMITS[self.bucket_width]
            max_window = {"1m": 86400, "1h": 7 * 86400, "1d": 31 * 86400}[
                self.bucket_width
            ]
            if not isinstance(self.line_items, tuple) or self.line_items:
                raise OpenAIAggregateReadError("line_items filters are only valid for Costs.")
            if self.batch is not None and type(self.batch) is not bool:
                raise OpenAIAggregateReadError("batch must be a boolean or None.")
        else:
            if not isinstance(self.bucket_width, str) or self.bucket_width != "1d":
                raise OpenAIAggregateReadError("Costs supports daily buckets only.")
            allowed_groups = _COST_GROUPS
            max_limit = _COST_PAGE_LIMIT
            max_window = 180 * 86400
            if self.models or self.user_ids or self.batch is not None:
                raise OpenAIAggregateReadError(
                    "models, user_ids, and batch filters are not supported by Costs."
                )
            if not isinstance(self.line_items, tuple):
                raise OpenAIAggregateReadError("line_items must be an immutable tuple.")
            if any(
                not isinstance(value, str) or not value or len(value) > 256
                or any(ord(character) < 32 for character in value)
                for value in self.line_items
            ):
                raise OpenAIAggregateReadError("line_items contains an invalid exact line item.")
            if len(set(self.line_items)) != len(self.line_items):
                raise OpenAIAggregateReadError("line_items must not contain duplicates.")

        if end_epoch - start_epoch > max_window:
            raise OpenAIAggregateReadError("The query window exceeds the configured safety bound.")
        width_seconds = _WIDTH_SECONDS[self.bucket_width]
        if start_epoch % width_seconds or end_epoch % width_seconds:
            raise OpenAIAggregateReadError("Query windows must align to complete UTC buckets.")

        if not isinstance(self.group_by, tuple) or any(
            not isinstance(item, str) for item in self.group_by
        ):
            raise OpenAIAggregateReadError("group_by must be a tuple of dimension names.")
        if len(set(self.group_by)) != len(self.group_by):
            raise OpenAIAggregateReadError("group_by must contain unique dimensions.")
        if any(item not in allowed_groups for item in self.group_by):
            raise OpenAIAggregateReadError("group_by contains an unsupported dimension.")

        if self.scope == ProviderObservationScope.PROJECT:
            if self.project_ids != (self.scope_reference,):
                raise OpenAIAggregateReadError(
                    "Project scope requires exactly one matching project_ids filter."
                )
        if self.scope == ProviderObservationScope.API_KEY:
            if self.api_key_ids != (self.scope_reference,):
                raise OpenAIAggregateReadError(
                    "API-key scope requires exactly one matching api_key_ids filter."
                )

        if self.limit is not None and (
            isinstance(self.limit, bool)
            or not isinstance(self.limit, int)
            or not 1 <= self.limit <= max_limit
        ):
            raise OpenAIAggregateReadError(f"limit must be between 1 and {max_limit}.")

    @property
    def source_endpoint(self) -> str:
        if self.metric == OpenAIAggregateMetric.COMPLETIONS_USAGE:
            return "/v1/organization/usage/completions"
        return "/v1/organization/costs"

    @property
    def query_sha256(self) -> str:
        """Fingerprint the exact non-secret query definition, excluding page cursors."""
        material = {
            "query_reference": self.query_reference,
            "method": "GET",
            "endpoint": self.source_endpoint,
            "params": self.request_params(),
        }
        encoded = json.dumps(
            material,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    @property
    def source_filter_sha256(self) -> str:
        """Fingerprint scope/group/filter semantics, excluding time and pagination."""
        params = self.request_params()
        params.pop("start_time", None)
        params.pop("end_time", None)
        params.pop("limit", None)
        material = {
            "method": "GET",
            "endpoint": self.source_endpoint,
            "scope": self.scope.value,
            "scope_reference": self.scope_reference,
            "params": params,
        }
        encoded = json.dumps(
            material,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    @property
    def page_limit(self) -> int:
        if self.limit is not None:
            return self.limit
        if self.metric == OpenAIAggregateMetric.COSTS:
            return _COST_PAGE_LIMIT
        return _USAGE_PAGE_LIMITS[self.bucket_width]

    def request_params(self, cursor: str | None = None) -> dict[str, object]:
        """Build only documented query parameters. A cursor is never a credential."""
        params: dict[str, object] = {
            "start_time": _epoch_seconds(self.window_start, "window_start"),
            "end_time": _epoch_seconds(self.window_end, "window_end"),
            "bucket_width": self.bucket_width,
            "limit": self.page_limit,
        }
        if self.group_by:
            params["group_by"] = list(self.group_by)
        if self.project_ids:
            params["project_ids"] = list(self.project_ids)
        if self.api_key_ids:
            params["api_key_ids"] = list(self.api_key_ids)
        if self.metric == OpenAIAggregateMetric.COMPLETIONS_USAGE:
            if self.user_ids:
                params["user_ids"] = list(self.user_ids)
            if self.models:
                params["models"] = list(self.models)
            if self.batch is not None:
                params["batch"] = self.batch
        elif self.line_items:
            params["line_items"] = list(self.line_items)
        if cursor is not None:
            if not isinstance(cursor, str) or not cursor or len(cursor) > 1024:
                raise OpenAIAggregateReadError("Pagination cursor is invalid.")
            if any(ord(character) < 32 for character in cursor):
                raise OpenAIAggregateReadError("Pagination cursor contains control characters.")
            params["page"] = cursor
        return params


@dataclass(frozen=True)
class OpenAIAggregatePage:
    """One provider response plus the cursor used to request it; safe for synthetic tests."""

    requested_cursor: str | None
    payload: Mapping[str, object]


@dataclass(frozen=True)
class OpenAIAggregateRead:
    observations: tuple[ProviderUsageAggregateObservation, ...]
    pages_retrieved: int
    retrieval_complete: bool


def _strict_integer(value: object, field: str, *, optional: bool = False) -> int | None:
    if value is None and optional:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise OpenAIAggregateReadError(f"{field} must be a non-negative integer.")
    return value


def _bucket_datetime(value: object, field: str, query: OpenAIAggregateQuery) -> datetime:
    epoch = _strict_integer(value, field)
    assert epoch is not None
    width = _WIDTH_SECONDS[query.bucket_width]
    if epoch < _epoch_seconds(query.window_start, "window_start") or epoch >= _epoch_seconds(
        query.window_end, "window_end"
    ):
        raise OpenAIAggregateReadError(f"{field} is outside the requested time window.")
    if epoch % width:
        raise OpenAIAggregateReadError(f"{field} is not aligned to the requested UTC bucket.")
    return datetime.fromtimestamp(epoch, tz=timezone.utc)


def _optional_metric(result: Mapping[str, object], field: str) -> int | None:
    if field not in result:
        return None
    return _strict_integer(result[field], field, optional=True)


def _cost_microunits(value: object) -> int:
    # The standard transport decodes JSON fractional numbers directly as Decimal.
    # Reject float inputs from injected transports: Decimal(str(float)) cannot
    # recover precision lost during JSON's binary-float decoding.
    if isinstance(value, bool) or isinstance(value, float) or not isinstance(
        value, (int, str, Decimal)
    ):
        raise OpenAIAggregateReadError(
            "Costs amount.value must be an exact integer, decimal string, or Decimal."
        )
    if isinstance(value, str) and (not value or len(value) > 128):
        raise OpenAIAggregateReadError("Costs amount.value exceeds the decimal input bound.")
    try:
        amount = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise OpenAIAggregateReadError("Costs amount.value is not a valid decimal.") from None
    if not amount.is_finite() or amount < 0:
        raise OpenAIAggregateReadError("Costs amount.value must be finite and non-negative.")

    parts = amount.as_tuple()
    if len(parts.digits) > 64 or abs(parts.exponent) > 64:
        raise OpenAIAggregateReadError("Costs amount.value exceeds the decimal precision bound.")
    integer_digits = max(0, len(parts.digits) + parts.exponent)
    if amount != 0 and integer_digits > 30:
        raise OpenAIAggregateReadError("Costs amount.value exceeds the 30-digit integer bound.")

    # Multiplication uses a bounded, sufficient local precision so large valid
    # values are not silently rounded by Decimal's default 28-digit context.
    with localcontext() as context:
        context.prec = 80
        scaled = amount * Decimal(1_000_000)
        if scaled != scaled.to_integral_value():
            raise OpenAIAggregateReadError(
                "Costs amount.value has more than six decimal places and cannot be stored exactly."
            )
        return int(scaled)


def _dimension_values(
    result: Mapping[str, object], query: OpenAIAggregateQuery
) -> tuple[tuple[str, str | bool | None], ...]:
    dimensions: list[tuple[str, str | bool | None]] = []
    for name in query.group_by:
        if name not in result:
            raise OpenAIAggregateReadError(
                f"Grouped result is missing requested dimension {name}."
            )
        value = result[name]
        if value is not None and type(value) is not bool and not isinstance(value, str):
            raise OpenAIAggregateReadError(f"Grouped dimension {name} has an invalid value.")
        if name == "api_source" and value is not None and value not in {
            item.value for item in OpenAIAPISource
        }:
            raise OpenAIAggregateReadError(
                "Grouped api_source must be agents_api or unlabeled; unknown attribution is not inferred."
            )
        dimensions.append((name, value))
    return tuple(dimensions)


def _observation_id(
    query: OpenAIAggregateQuery,
    start: datetime,
    end: datetime,
    observed_at: datetime,
    dimensions: tuple[tuple[str, str | bool | None], ...],
) -> str:
    material = json.dumps(
        {
            "query_reference": query.query_reference,
            "query_sha256": query.query_sha256,
            "source_filter_sha256": query.source_filter_sha256,
            "metric": query.metric.value,
            "scope": query.scope.value,
            "scope_reference": query.scope_reference,
            "start": start.isoformat(),
            "end": end.isoformat(),
            "observed_at": observed_at.isoformat(),
            "bucket_width": query.bucket_width,
            "group_by": query.group_by,
            "project_ids": query.project_ids,
            "api_key_ids": query.api_key_ids,
            "user_ids": query.user_ids,
            "models": query.models,
            "line_items": query.line_items,
            "batch": query.batch,
            "group_dimensions": dimensions,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return "openai-aggregate-" + hashlib.sha256(material).hexdigest()[:32]


def _parse_result(
    bucket: Mapping[str, object],
    result: Mapping[str, object],
    query: OpenAIAggregateQuery,
    *,
    pages_retrieved: int,
    retrieval_complete: bool,
    observed_at: datetime,
) -> ProviderUsageAggregateObservation:
    expected_object = (
        "organization.usage.completions.result"
        if query.metric == OpenAIAggregateMetric.COMPLETIONS_USAGE
        else "organization.costs.result"
    )
    if result.get("object") != expected_object:
        raise OpenAIAggregateReadError("Provider result object does not match the requested endpoint.")

    start = _bucket_datetime(bucket.get("start_time"), "bucket.start_time", query)
    end_epoch = _strict_integer(bucket.get("end_time"), "bucket.end_time")
    assert end_epoch is not None
    if end_epoch <= int(start.timestamp()) or end_epoch > int(query.window_end.timestamp()):
        raise OpenAIAggregateReadError("Bucket end_time is outside the requested time window.")
    if end_epoch - int(start.timestamp()) != _WIDTH_SECONDS[query.bucket_width]:
        raise OpenAIAggregateReadError("Provider bucket duration does not match bucket_width.")
    end = datetime.fromtimestamp(end_epoch, tz=timezone.utc)

    dimensions = _dimension_values(result, query)
    requested_filters = {
        "project_id": query.project_ids,
        "api_key_id": query.api_key_ids,
        "user_id": query.user_ids,
        "model": query.models,
        "line_item": query.line_items,
    }
    for name, value in dimensions:
        allowed_values = requested_filters.get(name, ())
        if allowed_values and value not in allowed_values:
            raise OpenAIAggregateReadError(
                f"Provider grouped dimension {name} contradicts the requested exact filter."
            )
        if name == "batch" and query.batch is not None and value is not query.batch:
            raise OpenAIAggregateReadError(
                "Provider grouped batch dimension contradicts the requested exact filter."
            )
    model = None
    if query.metric == OpenAIAggregateMetric.COMPLETIONS_USAGE:
        if "model" in query.group_by:
            value = result.get("model")
            if value is not None and (
                not isinstance(value, str)
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}", value)
            ):
                raise OpenAIAggregateReadError("Grouped model value is invalid.")
            model = value
        input_tokens = _strict_integer(result.get("input_tokens"), "input_tokens")
        request_count = _strict_integer(result.get("num_model_requests"), "num_model_requests")
        output_tokens = _optional_metric(result, "output_tokens")
        cached_tokens = _optional_metric(result, "input_cached_tokens")
        cache_write_tokens = _optional_metric(result, "input_cache_write_tokens")
        cost_microunits = None
        currency = None
    else:
        amount = result.get("amount")
        if not isinstance(amount, Mapping):
            raise OpenAIAggregateReadError("Costs result is missing amount.")
        raw_value = amount.get("value")
        raw_currency = amount.get("currency")
        if not isinstance(raw_currency, str) or not re.fullmatch(r"[a-z]{3}", raw_currency):
            raise OpenAIAggregateReadError("Costs amount.currency must be a lowercase ISO currency code.")
        cost_microunits = _cost_microunits(raw_value)
        currency = raw_currency.upper()
        request_count = None
        input_tokens = None
        output_tokens = None
        cached_tokens = None
        cache_write_tokens = None

    granularity = {
        "1m": ProviderObservationGranularity.MINUTE,
        "1h": ProviderObservationGranularity.HOUR,
        "1d": ProviderObservationGranularity.DAY,
    }[query.bucket_width]
    return ProviderUsageAggregateObservation(
        observation_id=_observation_id(query, start, end, observed_at, dimensions),
        provider="openai",
        source=ProviderObservationSource.OFFICIAL_API,
        provenance=ProviderObservationProvenance.CALLER_SUPPLIED_PAGE_SNAPSHOT,
        source_reference=query.query_reference,
        source_endpoint=query.source_endpoint,
        source_query_sha256=query.query_sha256,
        source_filter_sha256=query.source_filter_sha256,
        scope=query.scope,
        scope_reference=query.scope_reference,
        granularity=granularity,
        window_start=start,
        window_end=end,
        observed_at=observed_at,
        pages_retrieved=pages_retrieved,
        retrieval_complete=retrieval_complete,
        group_by=query.group_by,
        model=model,
        request_count=request_count,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cached_input_tokens=cached_tokens,
        cache_write_input_tokens=cache_write_tokens,
        cost_microunits=cost_microunits,
        currency=currency,
        group_dimensions=dimensions,
    )


def parse_openai_aggregate_pages(
    pages: Sequence[OpenAIAggregatePage],
    query: OpenAIAggregateQuery,
    *,
    observed_at: datetime,
) -> OpenAIAggregateRead:
    """Parse a fully or partially collected cursor chain without inventing zero totals.

    The function performs no I/O. The caller supplies each page and its request cursor.
    Observations from a partial chain are retained with retrieval_complete=False.
    """
    if not isinstance(query, OpenAIAggregateQuery):
        raise OpenAIAggregateReadError("query must be an OpenAIAggregateQuery.")
    if not isinstance(pages, (tuple, list)) or not pages or len(pages) > 1000:
        raise OpenAIAggregateReadError("pages must contain between 1 and 1000 page snapshots.")
    seen_cursors: set[str] = set()
    expected_cursor: str | None = None
    valid_chain = True
    parsed_rows: list[tuple[Mapping[str, object], Mapping[str, object]]] = []
    accepted_page_count = 0
    last_has_more = False

    for index, page in enumerate(pages):
        if not isinstance(page, OpenAIAggregatePage) or not isinstance(page.payload, Mapping):
            raise OpenAIAggregateReadError("Each page must be an OpenAIAggregatePage with an object payload.")
        if page.requested_cursor != expected_cursor:
            valid_chain = False
            break
        if page.requested_cursor is not None:
            if page.requested_cursor in seen_cursors:
                valid_chain = False
                break
            seen_cursors.add(page.requested_cursor)

        payload = page.payload
        if payload.get("object") != "page":
            raise OpenAIAggregateReadError("Provider response object must be page.")
        data = payload.get("data")
        if not isinstance(data, list):
            raise OpenAIAggregateReadError("Provider page data must be an array.")
        has_more = payload.get("has_more")
        if type(has_more) is not bool:
            raise OpenAIAggregateReadError("Provider page has_more must be a boolean.")
        accepted_page_count += 1
        for bucket in data:
            if not isinstance(bucket, Mapping) or bucket.get("object") != "bucket":
                raise OpenAIAggregateReadError("Each data item must be a bucket object.")
            results = bucket.get("results")
            if not isinstance(results, list):
                raise OpenAIAggregateReadError("Bucket results must be an array.")
            for result in results:
                if not isinstance(result, Mapping):
                    raise OpenAIAggregateReadError("Each bucket result must be an object.")
                parsed_rows.append((bucket, result))

        next_page = payload.get("next_page")
        if has_more:
            if (
                not isinstance(next_page, str)
                or not next_page
                or len(next_page) > 1024
                or any(ord(character) < 32 for character in next_page)
            ):
                valid_chain = False
                last_has_more = True
                break
            if next_page in seen_cursors or next_page == page.requested_cursor:
                valid_chain = False
                last_has_more = True
                break
            expected_cursor = next_page
        else:
            if next_page is not None:
                raise OpenAIAggregateReadError("next_page must be null when has_more is false.")
            expected_cursor = None
        last_has_more = has_more

        if not has_more:
            if index != len(pages) - 1:
                raise OpenAIAggregateReadError("Pages were supplied after the provider marked pagination complete.")
            break

    complete = valid_chain and not last_has_more
    observed = _aware_utc(observed_at, "observed_at")
    if not parsed_rows:
        return OpenAIAggregateRead((), accepted_page_count, complete)

    observations: list[ProviderUsageAggregateObservation] = []
    seen_ids: set[str] = set()
    for bucket, result in parsed_rows:
        observation = _parse_result(
            bucket,
            result,
            query,
            pages_retrieved=accepted_page_count,
            retrieval_complete=complete,
            observed_at=observed,
        )
        if observation.observation_id in seen_ids:
            raise OpenAIAggregateReadError("Duplicate aggregate bucket/group returned across pages.")
        seen_ids.add(observation.observation_id)
        observations.append(observation)

    return OpenAIAggregateRead(tuple(observations), accepted_page_count, complete)


class OpenAIAggregateHTTPResponse(Protocol):
    """Minimal response contract required from an injected HTTP transport."""

    status_code: int

    def json(self) -> object:
        ...


class OpenAIAggregateHTTPTransport(Protocol):
    """Injected transport; implementations must use TLS and must not follow redirects."""

    def get(
        self,
        *,
        url: str,
        params: Mapping[str, object],
        bearer_token: str,
        timeout_seconds: float,
        follow_redirects: bool,
    ) -> OpenAIAggregateHTTPResponse:
        ...


class OpenAIAggregateReader:
    """Opt-in, read-only paginated reader with no built-in network client.

    The default instance is disabled and has no transport or credential provider.
    A caller must explicitly enable it and inject both dependencies. The endpoint
    host is fixed to api.openai.com; the transport receives a relative query only
    through the URL constructed here and is instructed not to follow redirects.
    No retries, logging, persistence, reservation mutation, or settlement occur.
    """

    _BASE_URL = "https://api.openai.com"

    def __init__(
        self,
        *,
        transport: OpenAIAggregateHTTPTransport | None = None,
        admin_key_provider: Callable[[], str] | None = None,
        enabled: bool = False,
        timeout_seconds: float = 15.0,
        max_pages: int = 100,
    ) -> None:
        if type(enabled) is not bool:
            raise OpenAIAggregateReadError("enabled must be a boolean.")
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not 1 <= timeout_seconds <= 60
        ):
            raise OpenAIAggregateReadError("timeout_seconds must be between 1 and 60.")
        if (
            isinstance(max_pages, bool)
            or not isinstance(max_pages, int)
            or not 1 <= max_pages <= 1000
        ):
            raise OpenAIAggregateReadError("max_pages must be between 1 and 1000.")
        if enabled and (
            transport is None
            or not callable(getattr(transport, "get", None))
            or not callable(admin_key_provider)
        ):
            raise OpenAIAggregateReadError(
                "Enabled aggregate retrieval requires an injected transport and secret provider."
            )
        self._enabled = enabled
        self._transport = transport
        self._admin_key_provider = admin_key_provider
        self._timeout_seconds = float(timeout_seconds)
        self._max_pages = max_pages

    @staticmethod
    def _safe_response_shape(payload: object) -> bool:
        return (
            isinstance(payload, Mapping)
            and payload.get("object") == "page"
            and isinstance(payload.get("data"), list)
            and type(payload.get("has_more")) is bool
        )

    @staticmethod
    def _valid_cursor(cursor: object) -> bool:
        return (
            isinstance(cursor, str)
            and bool(cursor)
            and len(cursor) <= 1024
            and not any(ord(character) < 32 for character in cursor)
        )

    def read(
        self,
        query: OpenAIAggregateQuery,
        *,
        observed_at: datetime | None = None,
    ) -> OpenAIAggregateRead:
        """Retrieve read-only aggregate pages; never treats failure as zero usage."""
        if not self._enabled:
            raise OpenAIAggregateReadError("OpenAI aggregate retrieval is disabled.")
        if not isinstance(query, OpenAIAggregateQuery):
            raise OpenAIAggregateReadError("query must be an OpenAIAggregateQuery.")
        if self._transport is None or self._admin_key_provider is None:
            raise OpenAIAggregateReadError("OpenAI aggregate reader dependencies are unavailable.")
        read_time = _aware_utc(observed_at or datetime.now(timezone.utc), "observed_at")
        if read_time < query.window_end:
            raise OpenAIAggregateReadError(
                "The requested aggregate window must end before the retrieval timestamp."
            )

        try:
            admin_key = self._admin_key_provider()
        except Exception:
            raise OpenAIAggregateReadError(
                "The OpenAI Admin credential provider failed."
            ) from None
        if (
            not isinstance(admin_key, str)
            or not admin_key
            or admin_key != admin_key.strip()
            or len(admin_key) > 1024
            or any(ord(character) < 32 for character in admin_key)
        ):
            raise OpenAIAggregateReadError(
                "The OpenAI Admin credential provider returned an invalid value."
            )

        url = self._BASE_URL + query.source_endpoint
        cursor: str | None = None
        requested_cursors: set[str] = set()
        pages: list[OpenAIAggregatePage] = []

        for _ in range(self._max_pages):
            if cursor is not None:
                if cursor in requested_cursors:
                    break
                requested_cursors.add(cursor)
            try:
                response = self._transport.get(
                    url=url,
                    params=query.request_params(cursor),
                    bearer_token=admin_key,
                    timeout_seconds=self._timeout_seconds,
                    follow_redirects=False,
                )
            except Exception:
                if pages:
                    break
                raise OpenAIAggregateReadError(
                    "OpenAI aggregate transport failed before receiving a page."
                ) from None

            status_code = getattr(response, "status_code", None)
            if isinstance(status_code, bool) or not isinstance(status_code, int):
                if pages:
                    break
                raise OpenAIAggregateReadError("OpenAI aggregate transport returned an invalid status.")
            if status_code != 200:
                if pages:
                    break
                raise OpenAIAggregateReadError(
                    f"OpenAI aggregate endpoint returned HTTP {status_code}."
                )
            try:
                payload = response.json()
            except Exception:
                if pages:
                    break
                raise OpenAIAggregateReadError(
                    "OpenAI aggregate endpoint returned an unreadable response."
                ) from None

            if not self._safe_response_shape(payload):
                if pages:
                    break
                raise OpenAIAggregateReadError(
                    "OpenAI aggregate endpoint returned an invalid page structure."
                )

            page = OpenAIAggregatePage(requested_cursor=cursor, payload=payload)
            pages.append(page)
            if payload["has_more"] is False:
                break

            next_cursor = payload.get("next_page")
            if not self._valid_cursor(next_cursor):
                break
            if next_cursor in requested_cursors or next_cursor == cursor:
                break
            cursor = next_cursor

        if not pages:
            raise OpenAIAggregateReadError("OpenAI aggregate retrieval returned no usable page.")

        try:
            parsed = parse_openai_aggregate_pages(pages, query, observed_at=read_time)
        except OpenAIAggregateReadError:
            if len(pages) > 1:
                # Retain earlier valid pages as an explicitly incomplete observation set;
                # the malformed final page is not counted or persisted.
                parsed = parse_openai_aggregate_pages(pages[:-1], query, observed_at=read_time)
            else:
                raise

        # The parser alone accepts caller-supplied snapshots. Only this reader path
        # upgrades the acquisition label after receiving pages through its injected
        # HTTPS connector. This remains unverified provider data, not a signature.
        captured = tuple(
            replace(
                item,
                provenance=ProviderObservationProvenance.APPLICATION_CONNECTOR_CAPTURED,
            )
            for item in parsed.observations
        )
        return OpenAIAggregateRead(
            observations=captured,
            pages_retrieved=parsed.pages_retrieved,
            retrieval_complete=parsed.retrieval_complete,
        )
