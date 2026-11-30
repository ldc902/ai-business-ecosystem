from __future__ import annotations

from dataclasses import FrozenInstanceError
import hashlib
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from ai_company.llm.groq_metrics import (
    GROQ_PROMETHEUS_BASE_URL,
    GROQ_QUERY_RANGE_PATH,
    GROQ_RATE_WINDOW_SECONDS,
    GroqMetricKind,
    GroqMetricName,
    GroqMetricSample,
    GroqMetricsError,
    GroqMetricsQueryRange,
    parse_groq_query_range_response,
)


START = datetime(2026, 11, 29, 0, 0, tzinfo=timezone.utc)
END = START + timedelta(minutes=10)
FETCHED = END + timedelta(seconds=5)
PROJECT = "proj_example_001"
MODEL = "llama-3.1-8b-instant"


def query(**overrides):
    values = {
        "metric": GroqMetricName.TOKENS_IN,
        "project_id": PROJECT,
        "window_start": START,
        "window_end": END,
    }
    values.update(overrides)
    return GroqMetricsQueryRange(**values)


def matrix_response(*, labels=None, values=None, result_type="matrix", status="success"):
    base_labels = {
        "__name__": GroqMetricName.TOKENS_IN.value,
        "project_id": PROJECT,
        "model": MODEL,
    }
    if labels is not None:
        base_labels.update(labels)
    if values is None:
        values = [
            [int(START.timestamp()), "0.5"],
            [int((START + timedelta(minutes=5)).timestamp()), "0.75"],
            [int(END.timestamp()), "1.00"],
        ]
    return {
        "status": status,
        "data": {
            "resultType": result_type,
            "result": [{"metric": base_labels, "values": values}],
        },
    }


def test_query_range_uses_exact_documented_metric_and_fixed_endpoint():
    value = query(model=MODEL)

    assert value.request_url == GROQ_PROMETHEUS_BASE_URL + GROQ_QUERY_RANGE_PATH
    assert value.request_params == {
        "query": 'model_project_id:tokens_in:rate5m{model="llama-3.1-8b-instant",project_id="proj_example_001"}',
        "start": "2026-11-29T00:00:00Z",
        "end": "2026-11-29T00:10:00Z",
        "step": "300s",
    }
    assert value.metric_kind == GroqMetricKind.TOKEN_RATE


def test_query_expression_rejects_selector_injection():
    with pytest.raises(GroqMetricsError, match="model"):
        query(model='model"name\\suffix')


@pytest.mark.parametrize(
    "metric",
    [
        GroqMetricName.REQUESTS,
        GroqMetricName.TOKENS_IN_BUCKET,
        GroqMetricName.TOKENS_OUT_BUCKET,
        GroqMetricName.TOKENS_IN,
        GroqMetricName.TOKENS_OUT,
        GroqMetricName.QUEUE_LATENCY_BUCKET,
        GroqMetricName.TTFT_LATENCY_BUCKET,
        GroqMetricName.E2E_LATENCY_BUCKET,
        GroqMetricName.PROMPT_CACHE_HITS_BUCKET,
        GroqMetricName.PROMPT_CACHE_HITS,
        GroqMetricName.PROMPT_CACHE_MISSES,
    ],
)
def test_only_officially_documented_rate5m_metrics_are_queryable(metric):
    assert query(metric=metric).metric.value.endswith(":rate5m")


def test_raw_metricsql_expression_is_not_accepted():
    with pytest.raises(GroqMetricsError, match="exact documented"):
        query(metric='sum(up)')


@pytest.mark.parametrize(
    "overrides,match",
    [
        ({"project_id": 'p"} or up == 1'}, "project_id"),
        ({"model": 'x"},up)'}, "model"),
        ({"status_code": "200"}, "status_code is allowed only"),
        ({"metric": GroqMetricName.REQUESTS, "status_code": "20x"}, "status_code"),
        ({"le": "0.5"}, "le is allowed only"),
        ({"metric": GroqMetricName.TOKENS_IN_BUCKET, "le": "NaN"}, "le is allowed only"),
        ({"step_seconds": True}, "step_seconds"),
        ({"step_seconds": 301}, "multiple"),
        ({"step_seconds": 7200}, "between 300 and 3600"),
        ({"step_seconds": 600, "window_end": START + timedelta(minutes=5)}, "align"),
        ({"window_end": START + timedelta(hours=25)}, "24 hours"),
        ({"window_start": datetime(2026, 11, 29, 0, 0)}, "timezone-aware"),
    ],
)
def test_query_contract_rejects_unsafe_or_unbounded_inputs(overrides, match):
    with pytest.raises(GroqMetricsError, match=match):
        query(**overrides)


def test_project_scoped_query_can_filter_status_code_and_histogram_bucket():
    request_query = query(metric=GroqMetricName.REQUESTS, status_code="429")
    histogram_query = query(metric=GroqMetricName.TOKENS_IN_BUCKET, le="+Inf")

    assert 'status_code="429"' in request_query.query_expression
    assert 'le="+Inf"' in histogram_query.query_expression


def test_timezone_aware_query_windows_are_normalized_to_utc():
    local_start = START.astimezone(timezone(timedelta(hours=7)))
    local_end = END.astimezone(timezone(timedelta(hours=7)))
    value = query(window_start=local_start, window_end=local_end)

    assert value.window_start == START
    assert value.window_end == END


def test_parser_preserves_decimal_rates_as_aggregate_series():
    result = parse_groq_query_range_response(
        matrix_response(),
        query(),
        retrieved_at=FETCHED,
    )

    assert len(result) == 1
    series = result[0]
    assert series.provider == "groq"
    assert series.evidence_class == "aggregate_metric_series"
    assert series.metric == GroqMetricName.TOKENS_IN
    assert series.project_id == PROJECT
    assert series.model == MODEL
    assert [sample.value for sample in series.samples] == [
        Decimal("0.5"),
        Decimal("0.75"),
        Decimal("1.00"),
    ]
    assert series.rate_window_seconds == GROQ_RATE_WINDOW_SECONDS
    assert series.settlement_eligible is False
    assert not hasattr(series, "reservation_id")
    assert not hasattr(series, "cost_microunits")
    assert series.observation_id == result[0].observation_id


def test_parser_accepts_multiple_models_without_merging_series():
    response = matrix_response()
    second = {
        "metric": {
            "__name__": GroqMetricName.TOKENS_IN.value,
            "project_id": PROJECT,
            "model": "llama-3.3-70b-versatile",
        },
        "values": [[int(START.timestamp()), "2.25"]],
    }
    response["data"]["result"].append(second)

    result = parse_groq_query_range_response(
        response,
        query(),
        retrieved_at=FETCHED,
    )

    assert len(result) == 2
    assert {item.model for item in result} == {MODEL, "llama-3.3-70b-versatile"}


def test_parser_preserves_histogram_bucket_boundary_as_label():
    histogram_query = query(metric=GroqMetricName.TOKENS_IN_BUCKET)
    response = matrix_response(
        labels={
            "__name__": GroqMetricName.TOKENS_IN_BUCKET.value,
            "le": "+Inf",
        }
    )

    result = parse_groq_query_range_response(
        response,
        histogram_query,
        retrieved_at=FETCHED,
    )

    assert dict(result[0].labels)["le"] == "+Inf"
    assert result[0].metric_kind == GroqMetricKind.TOKEN_HISTOGRAM_BUCKET_RATE


def test_parser_returns_empty_tuple_for_successful_empty_matrix_not_zero_usage():
    empty = {"status": "success", "data": {"resultType": "matrix", "result": []}}

    result = parse_groq_query_range_response(
        empty,
        query(),
        retrieved_at=FETCHED,
    )

    assert result == ()


@pytest.mark.parametrize(
    "response,match",
    [
        ({"status": "error", "data": {"resultType": "matrix", "result": []}}, "success status"),
        ({"status": "success", "warnings": ["partial"], "data": {"resultType": "matrix", "result": []}}, "warnings"),
        ({"status": "success", "data": {"resultType": "vector", "result": []}}, "matrix result"),
        ({"status": "success", "data": {"resultType": "matrix", "result": {}}}, "result list"),
        ({"status": "success", "data": {"resultType": "matrix"}}, "result list"),
    ],
)
def test_parser_rejects_non_success_or_wrong_result_shapes(response, match):
    with pytest.raises(GroqMetricsError, match=match):
        parse_groq_query_range_response(response, query(), retrieved_at=FETCHED)


@pytest.mark.parametrize(
    "labels,match",
    [
        ({"project_id": "proj_other"}, "outside the requested scope"),
        ({"model": "model with spaces"}, "valid model label"),
        ({"unexpected_label": "secret"}, "undocumented label"),
        ({"__name__": "unknown:metric:rate5m"}, "different metric"),
    ],
)
def test_parser_rejects_unexpected_or_mismatched_labels(labels, match):
    response = matrix_response(labels=labels)
    with pytest.raises(GroqMetricsError, match=match):
        parse_groq_query_range_response(response, query(), retrieved_at=FETCHED)


def test_parser_rejects_mismatched_model_filter():
    response = matrix_response(labels={"model": "llama-3.3-70b-versatile"})
    with pytest.raises(GroqMetricsError, match="does not match the requested model"):
        parse_groq_query_range_response(
            response,
            query(model=MODEL),
            retrieved_at=FETCHED,
        )


@pytest.mark.parametrize(
    "values,match",
    [
        ([[int(START.timestamp()), "NaN"]], "finite"),
        ([[int(START.timestamp()), "+Inf"]], "finite"),
        ([[int(START.timestamp()), "-0.1"]], "non-negative"),
        ([[int(START.timestamp()), None]], "quoted decimal string"),
        ([[int(START.timestamp())]], "timestamp, value"),
        ([[int(START.timestamp()) + 60, "1"]], "align"),
        ([[int(START.timestamp()) - 300, "1"]], "outside the requested window"),
        ([[int((START + timedelta(minutes=5)).timestamp()), "1"], [int(START.timestamp()), "2"]], "strictly increasing"),
    ],
)
def test_parser_rejects_invalid_sample_values_and_timestamps(values, match):
    with pytest.raises(GroqMetricsError, match=match):
        parse_groq_query_range_response(
            matrix_response(values=values),
            query(),
            retrieved_at=FETCHED,
        )


def test_parser_rejects_empty_values_and_invalid_retrieval_time():
    with pytest.raises(GroqMetricsError, match="sample values"):
        parse_groq_query_range_response(
            matrix_response(values=[]),
            query(),
            retrieved_at=FETCHED,
        )
    with pytest.raises(GroqMetricsError, match="cannot predate"):
        parse_groq_query_range_response(
            matrix_response(),
            query(),
            retrieved_at=END - timedelta(seconds=1),
        )


def test_parser_rejects_series_without_required_model_project_labels():
    response = {
        "status": "success",
        "data": {
            "resultType": "matrix",
            "result": [
                {
                    "metric": {"__name__": GroqMetricName.TOKENS_IN.value, "project_id": PROJECT},
                    "values": [[int(START.timestamp()), "1"]],
                }
            ],
        },
    }
    with pytest.raises(GroqMetricsError, match="identify a valid model"):
        parse_groq_query_range_response(response, query(), retrieved_at=FETCHED)


def test_parser_rejects_wrong_histogram_and_request_label_combinations():
    request_query = query(metric=GroqMetricName.REQUESTS)
    request_with_le = matrix_response(
        labels={
            "__name__": GroqMetricName.REQUESTS.value,
            "le": "1",
        }
    )
    with pytest.raises(GroqMetricsError, match="request series cannot"):
        parse_groq_query_range_response(request_with_le, request_query, retrieved_at=FETCHED)

    histogram_query = query(metric=GroqMetricName.TOKENS_IN_BUCKET)
    histogram_without_le = matrix_response(
        labels={"__name__": GroqMetricName.TOKENS_IN_BUCKET.value}
    )
    with pytest.raises(GroqMetricsError, match="must contain a valid le"):
        parse_groq_query_range_response(histogram_without_le, histogram_query, retrieved_at=FETCHED)


def test_parser_enforces_series_and_sample_caps():
    response = matrix_response()
    response["data"]["result"] = [
        {
            "metric": {
                "__name__": GroqMetricName.TOKENS_IN.value,
                "project_id": PROJECT,
                "model": f"model-{index}",
            },
            "values": [[int(START.timestamp()), "1"]],
        }
        for index in range(21)
    ]
    with pytest.raises(GroqMetricsError, match="series safety bound"):
        parse_groq_query_range_response(response, query(), retrieved_at=FETCHED)

    day_end = START + timedelta(hours=24)
    day_query = query(window_end=day_end)
    day_samples = [
        [int(START.timestamp()) + index * GROQ_RATE_WINDOW_SECONDS, "1"]
        for index in range(289)
    ]
    many_series = [
        {
            "metric": {
                "__name__": GroqMetricName.TOKENS_IN.value,
                "project_id": PROJECT,
                "model": f"model-{index}",
            },
            "values": day_samples,
        }
        for index in range(18)
    ]
    too_many_samples = {
        "status": "success",
        "data": {"resultType": "matrix", "result": many_series},
    }
    with pytest.raises(GroqMetricsError, match="sample safety bound"):
        parse_groq_query_range_response(
            too_many_samples,
            day_query,
            retrieved_at=day_end + timedelta(seconds=1),
        )


def test_series_observation_rejects_mutation_and_query_hash_tampering():
    series = parse_groq_query_range_response(
        matrix_response(),
        query(),
        retrieved_at=FETCHED,
    )[0]
    with pytest.raises(FrozenInstanceError):
        series.model = "different-model"

    from ai_company.llm.groq_metrics import GroqMetricSeriesObservation

    with pytest.raises(GroqMetricsError, match="does not match query_expression"):
        GroqMetricSeriesObservation(
            metric=series.metric,
            project_id=series.project_id,
            model=series.model,
            labels=series.labels,
            window_start=series.window_start,
            window_end=series.window_end,
            step_seconds=series.step_seconds,
            retrieved_at=series.retrieved_at,
            query_expression=series.query_expression,
            query_sha256="0" * 64,
            samples=series.samples,
        )


def test_series_observation_rejects_hashed_but_unbounded_query_expression():
    series = parse_groq_query_range_response(
        matrix_response(),
        query(),
        retrieved_at=FETCHED,
    )[0]
    from ai_company.llm.groq_metrics import GroqMetricSeriesObservation

    expression = f"sum({series.query_expression})"
    digest = hashlib.sha256(expression.encode("utf-8")).hexdigest()

    with pytest.raises(GroqMetricsError, match="fixed project-scoped selector"):
        GroqMetricSeriesObservation(
            metric=series.metric,
            project_id=series.project_id,
            model=series.model,
            labels=series.labels,
            window_start=series.window_start,
            window_end=series.window_end,
            step_seconds=series.step_seconds,
            retrieved_at=series.retrieved_at,
            query_expression=expression,
            query_sha256=digest,
            samples=series.samples,
        )


def test_parser_rejects_unsupported_histogram_payload_on_float_metric():
    response = matrix_response()
    response["data"]["result"][0]["histograms"] = [
        [int(START.timestamp()), {"count": "1", "sum": "1", "buckets": []}]
    ]

    with pytest.raises(GroqMetricsError, match="only the supported metric labels and float values"):
        parse_groq_query_range_response(response, query(), retrieved_at=FETCHED)


def test_parser_rejects_duplicate_series_label_sets():
    response = matrix_response()
    response["data"]["result"].append(response["data"]["result"][0].copy())

    with pytest.raises(GroqMetricsError, match="duplicate metric label set"):
        parse_groq_query_range_response(response, query(), retrieved_at=FETCHED)

@pytest.mark.parametrize("raw_value", [0.1, 1, True])
def test_parser_rejects_unquoted_numeric_sample_values(raw_value):
    with pytest.raises(GroqMetricsError, match="quoted decimal string"):
        parse_groq_query_range_response(
            matrix_response(values=[[int(START.timestamp()), raw_value]]),
            query(),
            retrieved_at=FETCHED,
        )


def test_metric_sample_requires_decimal_value_after_string_parsing():
    sample = GroqMetricSample(timestamp=START, value=Decimal("0.100000000000000001"))
    assert sample.value == Decimal("0.100000000000000001")

    with pytest.raises(GroqMetricsError, match="finite Decimal"):
        GroqMetricSample(timestamp=START, value=0.1)

