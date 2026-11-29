from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from enum import Enum
import hashlib
import json
import re
from typing import Mapping


GROQ_PROMETHEUS_BASE_URL = "https://api.groq.com/v1/metrics/prometheus"
GROQ_QUERY_RANGE_PATH = "/api/v1/query_range"
GROQ_RATE_WINDOW_SECONDS = 300
MAX_QUERY_WINDOW_SECONDS = 24 * 60 * 60
MAX_QUERY_STEP_SECONDS = 60 * 60
MAX_SERIES_PER_RESPONSE = 20
MAX_SAMPLES_PER_RESPONSE = 5_000


class GroqMetricsError(ValueError):
    """A Groq MetricsQL query or returned metric series violated its contract."""


class GroqMetricName(str, Enum):
    """Exact metric names currently documented by Groq's Prometheus guide."""

    REQUESTS = "model_project_id_status_code:requests:rate5m"
    TOKENS_IN_BUCKET = "le_model_project_id:tokens_in_bucket:rate5m"
    TOKENS_OUT_BUCKET = "le_model_project_id:tokens_out_bucket:rate5m"
    TOKENS_IN = "model_project_id:tokens_in:rate5m"
    TOKENS_OUT = "model_project_id:tokens_out:rate5m"
    QUEUE_LATENCY_BUCKET = "le_model_project_id:queue_latency_seconds_bucket:rate5m"
    TTFT_LATENCY_BUCKET = "le_model_project_id:ttft_latency_seconds_bucket:rate5m"
    E2E_LATENCY_BUCKET = "le_model_project_id:e2e_latency_seconds_bucket:rate5m"
    PROMPT_CACHE_HITS_BUCKET = "le_model_project_id:prompt_cache_hits_bucket:rate5m"
    PROMPT_CACHE_HITS = "model_project_id:prompt_cache_hits:rate5m"
    PROMPT_CACHE_MISSES = "model_project_id:prompt_cache_misses:rate5m"


class GroqMetricKind(str, Enum):
    REQUEST_RATE = "request_rate"
    TOKEN_RATE = "token_rate"
    TOKEN_HISTOGRAM_BUCKET_RATE = "token_histogram_bucket_rate"
    LATENCY_HISTOGRAM_BUCKET_RATE = "latency_histogram_bucket_rate"
    PROMPT_CACHE_RATE = "prompt_cache_rate"
    PROMPT_CACHE_HISTOGRAM_BUCKET_RATE = "prompt_cache_histogram_bucket_rate"


_METRIC_KINDS = {
    GroqMetricName.REQUESTS: GroqMetricKind.REQUEST_RATE,
    GroqMetricName.TOKENS_IN_BUCKET: GroqMetricKind.TOKEN_HISTOGRAM_BUCKET_RATE,
    GroqMetricName.TOKENS_OUT_BUCKET: GroqMetricKind.TOKEN_HISTOGRAM_BUCKET_RATE,
    GroqMetricName.TOKENS_IN: GroqMetricKind.TOKEN_RATE,
    GroqMetricName.TOKENS_OUT: GroqMetricKind.TOKEN_RATE,
    GroqMetricName.QUEUE_LATENCY_BUCKET: GroqMetricKind.LATENCY_HISTOGRAM_BUCKET_RATE,
    GroqMetricName.TTFT_LATENCY_BUCKET: GroqMetricKind.LATENCY_HISTOGRAM_BUCKET_RATE,
    GroqMetricName.E2E_LATENCY_BUCKET: GroqMetricKind.LATENCY_HISTOGRAM_BUCKET_RATE,
    GroqMetricName.PROMPT_CACHE_HITS_BUCKET: GroqMetricKind.PROMPT_CACHE_HISTOGRAM_BUCKET_RATE,
    GroqMetricName.PROMPT_CACHE_HITS: GroqMetricKind.PROMPT_CACHE_RATE,
    GroqMetricName.PROMPT_CACHE_MISSES: GroqMetricKind.PROMPT_CACHE_RATE,
}
_HISTOGRAM_METRICS = frozenset(
    {
        GroqMetricName.TOKENS_IN_BUCKET,
        GroqMetricName.TOKENS_OUT_BUCKET,
        GroqMetricName.QUEUE_LATENCY_BUCKET,
        GroqMetricName.TTFT_LATENCY_BUCKET,
        GroqMetricName.E2E_LATENCY_BUCKET,
        GroqMetricName.PROMPT_CACHE_HITS_BUCKET,
    }
)
_MODEL_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$")
_PROJECT_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_STATUS_PATTERN = re.compile(r"^[1-5][0-9]{2}$")
_LE_PATTERN = re.compile(r"^(?:\+Inf|(?:0|[1-9][0-9]*)(?:\.[0-9]+)?)$")
_SHA256_PATTERN = re.compile(r"^[a-f0-9]{64}$")
_ALLOWED_RESPONSE_LABELS = frozenset({"__name__", "project_id", "model", "status_code", "le"})
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def _utc(value: datetime, name: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise GroqMetricsError(f"{name} must be a timezone-aware datetime.")
    return value.astimezone(timezone.utc)


def _epoch_seconds(value: datetime, name: str) -> int:
    normalized = _utc(value, name)
    if normalized.microsecond:
        raise GroqMetricsError(f"{name} must align to a whole second.")
    delta = normalized - _EPOCH
    return delta.days * 86_400 + delta.seconds


def _decimal(value: object, name: str) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise GroqMetricsError(f"{name} must be a finite decimal value.")
    if not isinstance(value, (str, int, float, Decimal)):
        raise GroqMetricsError(f"{name} must be a finite decimal value.")
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise GroqMetricsError(f"{name} must be a finite decimal value.") from None
    if not parsed.is_finite():
        raise GroqMetricsError(f"{name} must be finite.")
    return parsed


def _timestamp(value: object) -> datetime:
    seconds = _decimal(value, "sample timestamp")
    micros = seconds * Decimal(1_000_000)
    if micros != micros.to_integral_value():
        raise GroqMetricsError("sample timestamps must have at most microsecond precision.")
    try:
        return _EPOCH + timedelta(microseconds=int(micros))
    except (OverflowError, ValueError):
        raise GroqMetricsError("sample timestamp is outside the supported datetime range.") from None


@dataclass(frozen=True)
class GroqMetricsQueryRange:
    """A bounded project-scoped MetricsQL range query built from fixed metric names.

    The contract deliberately accepts no caller-provided MetricsQL expression.
    It creates only a raw vector selector for one documented Groq rate5m metric.
    """

    metric: GroqMetricName
    project_id: str
    window_start: datetime
    window_end: datetime
    step_seconds: int = GROQ_RATE_WINDOW_SECONDS
    model: str | None = None
    status_code: str | None = None
    le: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.metric, GroqMetricName):
            raise GroqMetricsError("metric must be an exact documented GroqMetricName.")
        if not isinstance(self.project_id, str) or not _PROJECT_PATTERN.fullmatch(self.project_id):
            raise GroqMetricsError("project_id must be a safe non-secret project identifier.")
        if self.model is not None and (
            not isinstance(self.model, str) or not _MODEL_PATTERN.fullmatch(self.model)
        ):
            raise GroqMetricsError("model must be a safe exact model identifier.")
        if self.status_code is not None:
            if self.metric != GroqMetricName.REQUESTS or (
                not isinstance(self.status_code, str)
                or not _STATUS_PATTERN.fullmatch(self.status_code)
            ):
                raise GroqMetricsError("status_code is allowed only for request metrics and must be a 3-digit HTTP status.")
        if self.le is not None:
            if self.metric not in _HISTOGRAM_METRICS or (
                not isinstance(self.le, str) or not _LE_PATTERN.fullmatch(self.le)
            ):
                raise GroqMetricsError("le is allowed only for histogram metrics and must be a valid bucket boundary.")
        if isinstance(self.step_seconds, bool) or not isinstance(self.step_seconds, int):
            raise GroqMetricsError("step_seconds must be an integer.")
        if not GROQ_RATE_WINDOW_SECONDS <= self.step_seconds <= MAX_QUERY_STEP_SECONDS:
            raise GroqMetricsError("step_seconds must be between 300 and 3600 seconds.")
        if self.step_seconds % GROQ_RATE_WINDOW_SECONDS:
            raise GroqMetricsError("step_seconds must be a multiple of the documented 300-second rate window.")

        start = _utc(self.window_start, "window_start")
        end = _utc(self.window_end, "window_end")
        start_epoch = _epoch_seconds(start, "window_start")
        end_epoch = _epoch_seconds(end, "window_end")
        if end_epoch <= start_epoch:
            raise GroqMetricsError("window_end must be later than window_start.")
        if end_epoch - start_epoch > MAX_QUERY_WINDOW_SECONDS:
            raise GroqMetricsError("query window cannot exceed 24 hours.")
        if start_epoch % self.step_seconds or end_epoch % self.step_seconds:
            raise GroqMetricsError("window boundaries must align to the selected query step.")
        if (end_epoch - start_epoch) % self.step_seconds:
            raise GroqMetricsError("query window duration must be divisible by step_seconds.")
        object.__setattr__(self, "window_start", start)
        object.__setattr__(self, "window_end", end)

    @property
    def metric_kind(self) -> GroqMetricKind:
        return _METRIC_KINDS[self.metric]

    @property
    def query_expression(self) -> str:
        labels = {"project_id": self.project_id}
        if self.model is not None:
            labels["model"] = self.model
        if self.status_code is not None:
            labels["status_code"] = self.status_code
        if self.le is not None:
            labels["le"] = self.le
        selector = ",".join(
            f"{name}={json.dumps(value, ensure_ascii=True)}"
            for name, value in sorted(labels.items())
        )
        return f"{self.metric.value}{{{selector}}}"

    @property
    def query_sha256(self) -> str:
        return hashlib.sha256(self.query_expression.encode("utf-8")).hexdigest()

    @property
    def request_url(self) -> str:
        return GROQ_PROMETHEUS_BASE_URL + GROQ_QUERY_RANGE_PATH

    @property
    def request_params(self) -> dict[str, str]:
        """Return bounded query_range parameters; this method performs no I/O."""
        return {
            "query": self.query_expression,
            "start": self.window_start.isoformat().replace("+00:00", "Z"),
            "end": self.window_end.isoformat().replace("+00:00", "Z"),
            "step": f"{self.step_seconds}s",
        }


@dataclass(frozen=True)
class GroqMetricSample:
    """One sampled rate value; the value is not an exact token/request count."""

    timestamp: datetime
    value: Decimal

    def __post_init__(self) -> None:
        timestamp = _utc(self.timestamp, "sample timestamp")
        if not isinstance(self.value, Decimal) or not self.value.is_finite():
            raise GroqMetricsError("sample value must be a finite Decimal parsed from the provider's string value.")
        value = self.value
        if value < 0:
            raise GroqMetricsError("sample values must be non-negative rates.")
        object.__setattr__(self, "timestamp", timestamp)
        object.__setattr__(self, "value", value)


@dataclass(frozen=True)
class GroqMetricSeriesObservation:
    """Immutable aggregate metric series, permanently excluded from settlement."""

    metric: GroqMetricName
    project_id: str
    model: str
    labels: tuple[tuple[str, str], ...]
    window_start: datetime
    window_end: datetime
    step_seconds: int
    retrieved_at: datetime
    query_expression: str
    query_sha256: str
    samples: tuple[GroqMetricSample, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.metric, GroqMetricName):
            raise GroqMetricsError("metric must be a documented GroqMetricName.")
        if not isinstance(self.project_id, str) or not _PROJECT_PATTERN.fullmatch(self.project_id):
            raise GroqMetricsError("project_id must be a safe project identifier.")
        if not isinstance(self.model, str) or not _MODEL_PATTERN.fullmatch(self.model):
            raise GroqMetricsError("model must be a safe exact model identifier.")
        if not isinstance(self.labels, tuple):
            raise GroqMetricsError("labels must be an immutable tuple.")
        names: set[str] = set()
        normalized_labels: list[tuple[str, str]] = []
        for pair in self.labels:
            if not isinstance(pair, tuple) or len(pair) != 2:
                raise GroqMetricsError("labels must contain (name, value) tuples.")
            name, value = pair
            if (
                not isinstance(name, str) or name not in _ALLOWED_RESPONSE_LABELS
                or name in names or not isinstance(value, str) or not value
                or len(value) > 256 or any(ord(char) < 32 for char in value)
            ):
                raise GroqMetricsError("metric response contains an unsupported or invalid label.")
            names.add(name)
            normalized_labels.append((name, value))
        label_map = dict(normalized_labels)
        if label_map.get("project_id") != self.project_id or label_map.get("model") != self.model:
            raise GroqMetricsError("series labels must match the project and model observation scope.")
        if label_map.get("__name__") != self.metric.value:
            raise GroqMetricsError("series __name__ label is missing or does not match the requested metric.")
        if self.metric == GroqMetricName.REQUESTS:
            if "le" in label_map:
                raise GroqMetricsError("request series cannot contain a histogram le label.")
            if "status_code" in label_map and not _STATUS_PATTERN.fullmatch(label_map["status_code"]):
                raise GroqMetricsError("request series status_code label is invalid.")
        elif "status_code" in label_map:
            raise GroqMetricsError("status_code is not a documented label for this metric.")
        if self.metric in _HISTOGRAM_METRICS:
            if "le" not in label_map or not _LE_PATTERN.fullmatch(label_map["le"]):
                raise GroqMetricsError("histogram series must contain a valid le bucket label.")
        elif "le" in label_map:
            raise GroqMetricsError("non-histogram series cannot contain an le label.")
        object.__setattr__(self, "labels", tuple(sorted(normalized_labels)))

        start = _utc(self.window_start, "window_start")
        end = _utc(self.window_end, "window_end")
        retrieved = _utc(self.retrieved_at, "retrieved_at")
        start_epoch = _epoch_seconds(start, "window_start")
        end_epoch = _epoch_seconds(end, "window_end")
        if end_epoch <= start_epoch or end_epoch - start_epoch > MAX_QUERY_WINDOW_SECONDS:
            raise GroqMetricsError("observation window must be positive and no longer than 24 hours.")
        if retrieved < end:
            raise GroqMetricsError("retrieved_at cannot predate the query window end.")
        if isinstance(self.step_seconds, bool) or not isinstance(self.step_seconds, int):
            raise GroqMetricsError("step_seconds must be an integer.")
        if (
            self.step_seconds < GROQ_RATE_WINDOW_SECONDS
            or self.step_seconds > MAX_QUERY_STEP_SECONDS
            or self.step_seconds % GROQ_RATE_WINDOW_SECONDS
            or start_epoch % self.step_seconds
            or end_epoch % self.step_seconds
        ):
            raise GroqMetricsError("observation step or window alignment is invalid.")
        if not isinstance(self.query_expression, str) or len(self.query_expression) > 1024:
            raise GroqMetricsError("query_expression is invalid.")
        if not isinstance(self.query_sha256, str) or not _SHA256_PATTERN.fullmatch(self.query_sha256):
            raise GroqMetricsError("query_sha256 must be a lowercase SHA-256 digest.")
        expected_sha = hashlib.sha256(self.query_expression.encode("utf-8")).hexdigest()
        if self.query_sha256 != expected_sha:
            raise GroqMetricsError("query_sha256 does not match query_expression.")

        # A matching digest proves only that the expression matches its hash.
        # It does not prove the expression is a safe selector for this series.
        optional_filters = [
            (name, label_map[name])
            for name in ("model", "status_code", "le")
            if name in label_map
        ]
        valid_selectors: set[str] = set()
        for mask in range(1 << len(optional_filters)):
            selector_labels = {"project_id": self.project_id}
            for index, (name, value) in enumerate(optional_filters):
                if mask & (1 << index):
                    selector_labels[name] = value
            selector = ",".join(
                f"{name}={json.dumps(value, ensure_ascii=True)}"
                for name, value in sorted(selector_labels.items())
            )
            valid_selectors.add(f"{self.metric.value}{{{selector}}}")
        if self.query_expression not in valid_selectors:
            raise GroqMetricsError(
                "query_expression must be a fixed project-scoped selector matching this observation."
            )

        if not isinstance(self.samples, tuple) or not self.samples:
            raise GroqMetricsError("a metric series must contain at least one returned sample.")
        if len(self.samples) > MAX_SAMPLES_PER_RESPONSE:
            raise GroqMetricsError("metric series exceeds the sample safety bound.")
        previous: datetime | None = None
        for sample in self.samples:
            if not isinstance(sample, GroqMetricSample):
                raise GroqMetricsError("samples must contain GroqMetricSample values.")
            if sample.timestamp < start or sample.timestamp > end:
                raise GroqMetricsError("sample timestamp lies outside the requested window.")
            offset = _epoch_seconds(sample.timestamp, "sample timestamp") - start_epoch
            if offset % self.step_seconds:
                raise GroqMetricsError("sample timestamp does not align to the requested step.")
            if previous is not None and sample.timestamp <= previous:
                raise GroqMetricsError("sample timestamps must be strictly increasing.")
            previous = sample.timestamp
        object.__setattr__(self, "window_start", start)
        object.__setattr__(self, "window_end", end)
        object.__setattr__(self, "retrieved_at", retrieved)

    @property
    def metric_kind(self) -> GroqMetricKind:
        return _METRIC_KINDS[self.metric]

    @property
    def provider(self) -> str:
        return "groq"

    @property
    def evidence_class(self) -> str:
        return "aggregate_metric_series"

    @property
    def rate_window_seconds(self) -> int:
        return GROQ_RATE_WINDOW_SECONDS

    @property
    def settlement_eligible(self) -> bool:
        return False

    @property
    def observation_id(self) -> str:
        payload = {
            "metric": self.metric.value,
            "project_id": self.project_id,
            "model": self.model,
            "labels": list(self.labels),
            "window_start": self.window_start.isoformat(),
            "window_end": self.window_end.isoformat(),
            "step_seconds": self.step_seconds,
            "retrieved_at": self.retrieved_at.isoformat(),
            "query_sha256": self.query_sha256,
            "samples": [
                [sample.timestamp.isoformat(), str(sample.value)] for sample in self.samples
            ],
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return "groq-metric-" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def parse_groq_query_range_response(
    response: object,
    query: GroqMetricsQueryRange,
    *,
    retrieved_at: datetime,
) -> tuple[GroqMetricSeriesObservation, ...]:
    """Validate a Prometheus matrix response without performing network I/O.

    The parser preserves each returned sample as a Decimal rate. It never
    multiplies rate5m values by 300 or turns them into billable token/request totals.
    """
    if not isinstance(query, GroqMetricsQueryRange):
        raise GroqMetricsError("query must be a GroqMetricsQueryRange.")
    if not isinstance(response, Mapping):
        raise GroqMetricsError("Prometheus response must be a JSON object.")
    if response.get("status") != "success":
        raise GroqMetricsError("Prometheus query_range did not return success status.")
    if response.get("warnings"):
        raise GroqMetricsError("Prometheus response contains warnings and is not accepted as clean data.")
    data = response.get("data")
    if not isinstance(data, Mapping) or data.get("resultType") != "matrix":
        raise GroqMetricsError("Prometheus query_range must return a matrix result.")
    results = data.get("result")
    if not isinstance(results, list):
        raise GroqMetricsError("Prometheus matrix result must contain a result list.")
    if len(results) > MAX_SERIES_PER_RESPONSE:
        raise GroqMetricsError("Prometheus response exceeds the series safety bound.")

    fetched_at = _utc(retrieved_at, "retrieved_at")
    if fetched_at < query.window_end:
        raise GroqMetricsError("retrieved_at cannot predate the query window end.")
    observations: list[GroqMetricSeriesObservation] = []
    seen_label_sets: set[tuple[tuple[str, str], ...]] = set()
    sample_total = 0
    for item in results:
        if not isinstance(item, Mapping):
            raise GroqMetricsError("Prometheus matrix series must be objects.")
        if set(item) != {"metric", "values"}:
            raise GroqMetricsError(
                "Prometheus matrix series must contain only the supported metric labels and float values."
            )
        raw_labels = item.get("metric")
        raw_values = item.get("values")
        if not isinstance(raw_labels, Mapping) or not isinstance(raw_values, list) or not raw_values:
            raise GroqMetricsError("Prometheus matrix series must contain labels and sample values.")
        if any(not isinstance(name, str) or name not in _ALLOWED_RESPONSE_LABELS for name in raw_labels):
            raise GroqMetricsError("Prometheus series contains an undocumented label.")
        labels: dict[str, str] = {}
        for name, value in raw_labels.items():
            if (
                not isinstance(value, str) or not value or len(value) > 256
                or any(ord(char) < 32 for char in value)
            ):
                raise GroqMetricsError("Prometheus series label value is invalid.")
            labels[name] = value
        if labels.get("project_id") != query.project_id:
            raise GroqMetricsError("Prometheus response contains a project outside the requested scope.")
        model = labels.get("model")
        if model is None or not _MODEL_PATTERN.fullmatch(model):
            raise GroqMetricsError("Prometheus series must identify a valid model label.")
        if query.model is not None and model != query.model:
            raise GroqMetricsError("Prometheus response model does not match the requested model filter.")
        if labels.get("__name__") != query.metric.value:
            raise GroqMetricsError(
                "Prometheus response is missing the requested metric name or contains a different metric."
            )
        label_set = tuple(sorted(labels.items()))
        if label_set in seen_label_sets:
            raise GroqMetricsError("Prometheus response contains a duplicate metric label set.")
        seen_label_sets.add(label_set)
        if query.status_code is not None and labels.get("status_code") != query.status_code:
            raise GroqMetricsError("Prometheus response does not match the requested status_code filter.")
        if query.le is not None and labels.get("le") != query.le:
            raise GroqMetricsError("Prometheus response does not match the requested le filter.")
        if query.metric == GroqMetricName.REQUESTS:
            if "le" in labels:
                raise GroqMetricsError("request series cannot contain a histogram le label.")
            if "status_code" in labels and not _STATUS_PATTERN.fullmatch(labels["status_code"]):
                raise GroqMetricsError("request series status_code label is invalid.")
        elif "status_code" in labels:
            raise GroqMetricsError("status_code is not a documented label for this metric.")
        if query.metric in _HISTOGRAM_METRICS:
            if "le" not in labels or not _LE_PATTERN.fullmatch(labels["le"]):
                raise GroqMetricsError("histogram series must contain a valid le bucket label.")
        elif "le" in labels:
            raise GroqMetricsError("non-histogram series cannot contain an le label.")

        samples: list[GroqMetricSample] = []
        previous: datetime | None = None
        for pair in raw_values:
            if not isinstance(pair, (list, tuple)) or len(pair) != 2:
                raise GroqMetricsError("each Prometheus sample must be a [timestamp, value] pair.")
            sample_time = _timestamp(pair[0])
            if not isinstance(pair[1], str):
                raise GroqMetricsError(
                    "Prometheus sample value must be a quoted decimal string."
                )
            sample_value = _decimal(pair[1], "sample value")
            if sample_time < query.window_start or sample_time > query.window_end:
                raise GroqMetricsError("Prometheus sample timestamp lies outside the requested window.")
            offset = _epoch_seconds(sample_time, "sample timestamp") - _epoch_seconds(
                query.window_start, "window_start"
            )
            if offset % query.step_seconds:
                raise GroqMetricsError("Prometheus sample timestamp does not align to the requested step.")
            if previous is not None and sample_time <= previous:
                raise GroqMetricsError("Prometheus sample timestamps must be strictly increasing.")
            samples.append(GroqMetricSample(timestamp=sample_time, value=sample_value))
            previous = sample_time
            sample_total += 1
            if sample_total > MAX_SAMPLES_PER_RESPONSE:
                raise GroqMetricsError("Prometheus response exceeds the sample safety bound.")

        observations.append(
            GroqMetricSeriesObservation(
                metric=query.metric,
                project_id=query.project_id,
                model=model,
                labels=tuple(labels.items()),
                window_start=query.window_start,
                window_end=query.window_end,
                step_seconds=query.step_seconds,
                retrieved_at=fetched_at,
                query_expression=query.query_expression,
                query_sha256=query.query_sha256,
                samples=tuple(samples),
            )
        )
    return tuple(observations)
