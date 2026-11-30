from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from ai_company.llm.openai_aggregate_reader import (
    OpenAIAggregateMetric,
    OpenAIAggregateReader,
    OpenAIAggregatePage,
    OpenAIAggregateQuery,
    OpenAIAggregateReadError,
    parse_openai_aggregate_pages,
)
from ai_company.llm.provider_observations import (
    ProviderObservationScope,
    ProviderObservationProvenance,
    ProviderUsageAggregateObservation,
)


UTC = timezone.utc
START = datetime(2026, 11, 29, 0, 0, tzinfo=UTC)
END = START + timedelta(minutes=2)
OBSERVED = END + timedelta(seconds=5)


def usage_query(**overrides):
    values = {
        "metric": OpenAIAggregateMetric.COMPLETIONS_USAGE,
        "query_reference": "openai-usage-query-001",
        "scope": ProviderObservationScope.ORGANIZATION,
        "scope_reference": "org_example_001",
        "window_start": START,
        "window_end": END,
        "bucket_width": "1m",
        "group_by": ("project_id", "api_key_id", "model"),
    }
    values.update(overrides)
    return OpenAIAggregateQuery(**values)


def usage_bucket(start: datetime, *, input_tokens=100, request_count=2, **overrides):
    result = {
        "object": "organization.usage.completions.result",
        "input_tokens": input_tokens,
        "output_tokens": 40,
        "input_cached_tokens": 20,
        "input_cache_write_tokens": 10,
        "num_model_requests": request_count,
        "project_id": "proj_example_001",
        "api_key_id": "key_example_001",
        "model": "gpt-test-model",
    }
    result.update(overrides)
    epoch = int(start.timestamp())
    return {
        "object": "bucket",
        "start_time": epoch,
        "end_time": epoch + 60,
        "results": [result],
    }


def test_usage_query_builds_documented_params_without_credentials():
    query = usage_query()
    params = query.request_params()

    assert query.source_endpoint == "/v1/organization/usage/completions"
    assert params["start_time"] == int(START.timestamp())
    assert params["end_time"] == int(END.timestamp())
    assert params["bucket_width"] == "1m"
    assert params["group_by"] == ["project_id", "api_key_id", "model"]
    assert params["limit"] == 1440
    assert "Authorization" not in params
    assert "api_key" not in params


def test_query_fingerprint_binds_exact_non_secret_request_definition():
    base = usage_query()
    assert base.query_sha256 == usage_query().query_sha256
    assert len(base.query_sha256) == 64
    assert all(character in "0123456789abcdef" for character in base.query_sha256)

    filtered = usage_query(models=("gpt-test-model",))
    limited = usage_query(limit=100)
    renamed = usage_query(query_reference="openai-usage-query-002")
    shifted = usage_query(
        window_start=START + timedelta(days=1),
        window_end=END + timedelta(days=1),
    )
    assert filtered.query_sha256 != base.query_sha256
    assert limited.query_sha256 != base.query_sha256
    assert renamed.query_sha256 != base.query_sha256
    assert shifted.query_sha256 != base.query_sha256

    assert base.source_filter_sha256 == usage_query().source_filter_sha256
    assert filtered.source_filter_sha256 != base.source_filter_sha256
    assert limited.source_filter_sha256 == base.source_filter_sha256
    assert renamed.source_filter_sha256 == base.source_filter_sha256
    assert shifted.source_filter_sha256 == base.source_filter_sha256

    # Cursor state belongs to page traversal, not the semantic query fingerprint.
    assert base.request_params(cursor="page_cursor_0001")["page"] == "page_cursor_0001"
    assert base.query_sha256 == usage_query().query_sha256


def test_query_normalizes_offset_aware_windows_to_utc():
    offset = timezone(timedelta(hours=7))
    query = usage_query(
        window_start=datetime(2026, 11, 29, 7, 0, tzinfo=offset),
        window_end=datetime(2026, 11, 29, 7, 2, tzinfo=offset),
    )
    assert query.window_start == START
    assert query.window_end == END


@pytest.mark.parametrize(
    "changes,match",
    [
        ({"scope": ProviderObservationScope.PROJECT}, "exactly one matching project_ids"),
        ({"scope": ProviderObservationScope.API_KEY}, "exactly one matching api_key_ids"),
        ({"bucket_width": "5m"}, "1m, 1h, or 1d"),
        ({"window_end": END + timedelta(microseconds=1)}, "whole-second precision"),
        ({"window_start": START + timedelta(seconds=1)}, "align to complete UTC buckets"),
        ({"window_end": START + timedelta(days=2)}, "safety bound"),
        ({"group_by": ("model", "model")}, "unique dimensions"),
        ({"models": ("gpt-test-model",), "metric": OpenAIAggregateMetric.COSTS,
          "bucket_width": "1d"}, "models, user_ids, and batch"),
    ],
)
def test_query_rejects_unsafe_or_unsupported_configuration(changes, match):
    if changes.get("metric") == OpenAIAggregateMetric.COSTS:
        changes = {
            **changes,
            "window_start": START.replace(hour=0, minute=0),
            "window_end": START + timedelta(days=1),
            "group_by": (),
        }
    with pytest.raises(OpenAIAggregateReadError, match=match):
        usage_query(**changes)


def test_project_scope_requires_an_exact_single_project_filter():
    query = usage_query(
        scope=ProviderObservationScope.PROJECT,
        scope_reference="proj_example_001",
        project_ids=("proj_example_001",),
    )
    assert query.request_params()["project_ids"] == ["proj_example_001"]


def test_usage_parser_preserves_group_dimensions_and_aggregate_metrics():
    page = OpenAIAggregatePage(
        requested_cursor=None,
        payload={
            "object": "page",
            "data": [usage_bucket(START)],
            "has_more": False,
            "next_page": None,
        },
    )
    parsed = parse_openai_aggregate_pages((page,), usage_query(), observed_at=OBSERVED)

    assert parsed.retrieval_complete is True
    assert parsed.pages_retrieved == 1
    assert len(parsed.observations) == 1
    observation = parsed.observations[0]
    assert isinstance(observation, ProviderUsageAggregateObservation)
    assert observation.input_tokens == 100
    assert observation.output_tokens == 40
    assert observation.request_count == 2
    assert observation.group_dimensions == (
        ("project_id", "proj_example_001"),
        ("api_key_id", "key_example_001"),
        ("model", "gpt-test-model"),
    )
    assert observation.model == "gpt-test-model"
    assert observation.source_query_sha256 == usage_query().query_sha256
    assert observation.source_filter_sha256 == usage_query().source_filter_sha256
    assert observation.provenance == ProviderObservationProvenance.CALLER_SUPPLIED_PAGE_SNAPSHOT
    assert observation.source_authenticated is False
    assert observation.settlement_eligible is False


def test_usage_parser_rejects_unknown_api_source_label():
    bucket = usage_bucket(START)
    bucket["results"][0]["api_source"] = "direct_api"
    page = OpenAIAggregatePage(
        requested_cursor=None,
        payload={
            "object": "page",
            "data": [bucket],
            "has_more": False,
            "next_page": None,
        },
    )

    with pytest.raises(OpenAIAggregateReadError, match="api_source must be agents_api or unlabeled"):
        parse_openai_aggregate_pages(
            (page,),
            usage_query(group_by=("api_source",)),
            observed_at=OBSERVED,
        )


def test_pagination_cursor_chain_is_followed_and_all_pages_mark_complete():
    first = OpenAIAggregatePage(
        requested_cursor=None,
        payload={
            "object": "page",
            "data": [usage_bucket(START)],
            "has_more": True,
            "next_page": "page_cursor_0001",
        },
    )
    second = OpenAIAggregatePage(
        requested_cursor="page_cursor_0001",
        payload={
            "object": "page",
            "data": [usage_bucket(START + timedelta(minutes=1), input_tokens=50)],
            "has_more": False,
            "next_page": None,
        },
    )
    parsed = parse_openai_aggregate_pages((first, second), usage_query(), observed_at=OBSERVED)

    assert parsed.pages_retrieved == 2
    assert parsed.retrieval_complete is True
    assert len(parsed.observations) == 2
    assert all(item.retrieval_complete for item in parsed.observations)
    assert all(item.pages_retrieved == 2 for item in parsed.observations)


def test_partial_pagination_keeps_observations_incomplete():
    page = OpenAIAggregatePage(
        requested_cursor=None,
        payload={
            "object": "page",
            "data": [usage_bucket(START)],
            "has_more": True,
            "next_page": "page_cursor_0001",
        },
    )
    parsed = parse_openai_aggregate_pages((page,), usage_query(), observed_at=OBSERVED)

    assert parsed.retrieval_complete is False
    assert parsed.observations[0].retrieval_complete is False
    assert parsed.observations[0].request_count == 2


def test_missing_next_page_cursor_is_incomplete_not_a_complete_read():
    page = OpenAIAggregatePage(
        requested_cursor=None,
        payload={
            "object": "page",
            "data": [usage_bucket(START)],
            "has_more": True,
            "next_page": None,
        },
    )
    parsed = parse_openai_aggregate_pages((page,), usage_query(), observed_at=OBSERVED)

    assert parsed.retrieval_complete is False
    assert parsed.observations[0].retrieval_complete is False


def test_wrong_cursor_chain_returns_incomplete_data_not_complete_data():
    first = OpenAIAggregatePage(
        requested_cursor=None,
        payload={
            "object": "page",
            "data": [usage_bucket(START)],
            "has_more": True,
            "next_page": "page_cursor_0001",
        },
    )
    wrong = OpenAIAggregatePage(
        requested_cursor="page_cursor_wrong",
        payload={
            "object": "page",
            "data": [usage_bucket(START + timedelta(minutes=1))],
            "has_more": False,
            "next_page": None,
        },
    )
    parsed = parse_openai_aggregate_pages((first, wrong), usage_query(), observed_at=OBSERVED)

    assert parsed.retrieval_complete is False
    assert len(parsed.observations) == 1
    assert parsed.observations[0].retrieval_complete is False


def test_empty_successful_page_does_not_create_a_zero_usage_observation():
    page = OpenAIAggregatePage(
        requested_cursor=None,
        payload={"object": "page", "data": [], "has_more": False, "next_page": None},
    )
    parsed = parse_openai_aggregate_pages((page,), usage_query(), observed_at=OBSERVED)

    assert parsed.retrieval_complete is True
    assert parsed.observations == ()


def test_usage_parser_rejects_unknown_result_objects_and_invalid_metric_values():
    unknown = usage_bucket(START)
    unknown["results"][0]["object"] = "organization.usage.images.result"
    page = OpenAIAggregatePage(
        requested_cursor=None,
        payload={"object": "page", "data": [unknown], "has_more": False, "next_page": None},
    )
    with pytest.raises(OpenAIAggregateReadError, match="does not match"):
        parse_openai_aggregate_pages((page,), usage_query(), observed_at=OBSERVED)

    bad = usage_bucket(START)
    bad["results"][0]["input_tokens"] = True
    bad_page = OpenAIAggregatePage(
        requested_cursor=None,
        payload={"object": "page", "data": [bad], "has_more": False, "next_page": None},
    )
    with pytest.raises(OpenAIAggregateReadError, match="non-negative integer"):
        parse_openai_aggregate_pages((bad_page,), usage_query(), observed_at=OBSERVED)


def costs_query(**overrides):
    values = {
        "metric": OpenAIAggregateMetric.COSTS,
        "query_reference": "openai-cost-query-001",
        "scope": ProviderObservationScope.PROJECT,
        "scope_reference": "proj_example_001",
        "window_start": START.replace(hour=0, minute=0),
        "window_end": START.replace(hour=0, minute=0) + timedelta(days=1),
        "bucket_width": "1d",
        "group_by": ("line_item",),
        "project_ids": ("proj_example_001",),
    }
    values.update(overrides)
    return OpenAIAggregateQuery(**values)


def test_costs_query_is_daily_and_uses_exact_project_filter():
    query = costs_query()
    params = query.request_params()

    assert query.source_endpoint == "/v1/organization/costs"
    assert params["bucket_width"] == "1d"
    assert params["project_ids"] == ["proj_example_001"]
    assert params["group_by"] == ["line_item"]
    assert params["limit"] == 180


def test_cost_parser_converts_usd_to_exact_integer_microunits_and_keeps_line_item():
    start = START.replace(hour=0, minute=0)
    epoch = int(start.timestamp())
    bucket = {
        "object": "bucket",
        "start_time": epoch,
        "end_time": epoch + 86400,
        "results": [{
            "object": "organization.costs.result",
            "amount": {"value": Decimal("0.06"), "currency": "usd"},
            "line_item": "gpt-test-model, input_tokens",
        }],
    }
    page = OpenAIAggregatePage(
        requested_cursor=None,
        payload={"object": "page", "data": [bucket], "has_more": False, "next_page": None},
    )
    parsed = parse_openai_aggregate_pages((page,), costs_query(), observed_at=start + timedelta(days=1, seconds=2))

    assert parsed.retrieval_complete is True
    assert len(parsed.observations) == 1
    observation = parsed.observations[0]
    assert observation.cost_microunits == 60_000
    assert observation.currency == "USD"
    assert observation.group_dimensions == (("line_item", "gpt-test-model, input_tokens"),)
    assert observation.input_tokens is None
    assert observation.settlement_eligible is False


def test_cost_parser_rejects_inexact_amount_precision():
    start = START.replace(hour=0, minute=0)
    epoch = int(start.timestamp())
    bucket = {
        "object": "bucket",
        "start_time": epoch,
        "end_time": epoch + 86400,
        "results": [{
            "object": "organization.costs.result",
            "amount": {"value": "0.0000001", "currency": "usd"},
            "line_item": "model, input_tokens",
        }],
    }
    page = OpenAIAggregatePage(
        requested_cursor=None,
        payload={"object": "page", "data": [bucket], "has_more": False, "next_page": None},
    )
    with pytest.raises(OpenAIAggregateReadError, match="six decimal places"):
        parse_openai_aggregate_pages((page,), costs_query(), observed_at=start + timedelta(days=1, seconds=2))


def test_grouped_result_must_include_each_requested_dimension():
    bucket = usage_bucket(START)
    del bucket["results"][0]["api_key_id"]
    page = OpenAIAggregatePage(
        requested_cursor=None,
        payload={"object": "page", "data": [bucket], "has_more": False, "next_page": None},
    )
    with pytest.raises(OpenAIAggregateReadError, match="missing requested dimension"):
        parse_openai_aggregate_pages((page,), usage_query(), observed_at=OBSERVED)


def test_parser_rejects_duplicate_groups_across_pages():
    page_one = OpenAIAggregatePage(
        requested_cursor=None,
        payload={
            "object": "page", "data": [usage_bucket(START)],
            "has_more": True, "next_page": "page_cursor_0001",
        },
    )
    page_two = OpenAIAggregatePage(
        requested_cursor="page_cursor_0001",
        payload={
            "object": "page", "data": [usage_bucket(START)],
            "has_more": False, "next_page": None,
        },
    )
    with pytest.raises(OpenAIAggregateReadError, match="Duplicate aggregate"):
        parse_openai_aggregate_pages((page_one, page_two), usage_query(), observed_at=OBSERVED)


def test_query_rejects_string_enum_scope_and_unhashable_filter_values():
    with pytest.raises(OpenAIAggregateReadError, match="scope must be organization"):
        usage_query(scope="organization")
    with pytest.raises(OpenAIAggregateReadError, match="invalid provider identifier"):
        usage_query(project_ids=(["not-a-string"],))


def test_incomplete_pagination_counts_the_current_page_and_preserves_its_data():
    page = OpenAIAggregatePage(
        requested_cursor=None,
        payload={
            "object": "page",
            "data": [usage_bucket(START)],
            "has_more": True,
            "next_page": None,
        },
    )
    parsed = parse_openai_aggregate_pages((page,), usage_query(), observed_at=OBSERVED)

    assert parsed.pages_retrieved == 1
    assert parsed.retrieval_complete is False
    assert len(parsed.observations) == 1
    assert parsed.observations[0].retrieval_complete is False


def test_wrong_cursor_page_is_not_counted_as_part_of_the_chain():
    first = OpenAIAggregatePage(
        requested_cursor=None,
        payload={
            "object": "page",
            "data": [usage_bucket(START)],
            "has_more": True,
            "next_page": "page_cursor_0001",
        },
    )
    wrong = OpenAIAggregatePage(
        requested_cursor="page_cursor_wrong",
        payload={
            "object": "page",
            "data": [usage_bucket(START + timedelta(minutes=1))],
            "has_more": False,
            "next_page": None,
        },
    )
    parsed = parse_openai_aggregate_pages((first, wrong), usage_query(), observed_at=OBSERVED)

    assert parsed.pages_retrieved == 1
    assert parsed.retrieval_complete is False


def test_observation_identity_binds_scope_and_query_filters():
    original = parse_openai_aggregate_pages(
        (OpenAIAggregatePage(
            requested_cursor=None,
            payload={
                "object": "page",
                "data": [usage_bucket(START)],
                "has_more": False,
                "next_page": None,
            },
        ),),
        usage_query(),
        observed_at=OBSERVED,
    ).observations[0]
    scoped = parse_openai_aggregate_pages(
        (OpenAIAggregatePage(
            requested_cursor=None,
            payload={
                "object": "page",
                "data": [usage_bucket(START)],
                "has_more": False,
                "next_page": None,
            },
        ),),
        usage_query(
            scope=ProviderObservationScope.PROJECT,
            scope_reference="proj_example_001",
            project_ids=("proj_example_001",),
        ),
        observed_at=OBSERVED,
    ).observations[0]

    assert original.observation_id != scoped.observation_id


class FakeAggregateResponse:
    def __init__(self, status_code, payload=None, error=None):
        self.status_code = status_code
        self.payload = payload
        self.error = error

    def json(self):
        if self.error is not None:
            raise self.error
        return self.payload


class FakeAggregateTransport:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def get(
        self, *, url, params, bearer_token, timeout_seconds, follow_redirects
    ):
        self.calls.append({
            "url": url,
            "params": dict(params),
            "bearer_token": bearer_token,
            "timeout_seconds": timeout_seconds,
            "follow_redirects": follow_redirects,
        })
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def enabled_fake_reader(transport, *, max_pages=10, key_provider=None):
    return OpenAIAggregateReader(
        transport=transport,
        admin_key_provider=key_provider or (lambda: "test-only-non-secret-admin-token"),
        enabled=True,
        max_pages=max_pages,
    )


def test_reader_is_disabled_by_default_without_touching_transport_or_key_provider():
    called = {"transport": False, "key": False}

    class NeverTransport:
        def get(self, **kwargs):
            called["transport"] = True
            raise AssertionError("transport must not be called")

    def never_key():
        called["key"] = True
        raise AssertionError("key provider must not be called")

    reader = OpenAIAggregateReader(transport=NeverTransport(), admin_key_provider=never_key)
    with pytest.raises(OpenAIAggregateReadError, match="disabled"):
        reader.read(usage_query(), observed_at=OBSERVED)

    assert called == {"transport": False, "key": False}


def test_enabled_reader_requires_injected_transport_and_secret_provider():
    with pytest.raises(OpenAIAggregateReadError, match="requires an injected transport"):
        OpenAIAggregateReader(enabled=True, transport=None, admin_key_provider=lambda: "fake")


def test_reader_fetches_cursor_pages_from_fixed_host_without_redirects_or_retries():
    first = {
        "object": "page",
        "data": [usage_bucket(START)],
        "has_more": True,
        "next_page": "page_cursor_0001",
    }
    second = {
        "object": "page",
        "data": [usage_bucket(START + timedelta(minutes=1), input_tokens=50)],
        "has_more": False,
        "next_page": None,
    }
    transport = FakeAggregateTransport([
        FakeAggregateResponse(200, first),
        FakeAggregateResponse(200, second),
    ])
    reader = enabled_fake_reader(transport)
    parsed = reader.read(usage_query(), observed_at=OBSERVED)

    assert parsed.retrieval_complete is True
    assert len(parsed.observations) == 2
    assert all(
        item.provenance == ProviderObservationProvenance.APPLICATION_CONNECTOR_CAPTURED
        for item in parsed.observations
    )
    assert all(item.source_authenticated is False for item in parsed.observations)
    assert len(transport.calls) == 2
    assert transport.calls[0]["url"] == (
        "https://api.openai.com/v1/organization/usage/completions"
    )
    assert transport.calls[1]["params"]["page"] == "page_cursor_0001"
    assert all(call["follow_redirects"] is False for call in transport.calls)
    assert all(call["bearer_token"] == "test-only-non-secret-admin-token" for call in transport.calls)
    assert "test-only-non-secret-admin-token" not in repr(parsed)


def test_reader_keeps_first_page_as_incomplete_when_later_transport_fails():
    first = {
        "object": "page",
        "data": [usage_bucket(START)],
        "has_more": True,
        "next_page": "page_cursor_0001",
    }
    transport = FakeAggregateTransport([
        FakeAggregateResponse(200, first),
        RuntimeError("synthetic transport exception with fake credential text"),
    ])
    parsed = enabled_fake_reader(transport).read(usage_query(), observed_at=OBSERVED)

    assert parsed.pages_retrieved == 1
    assert parsed.retrieval_complete is False
    assert len(parsed.observations) == 1
    assert parsed.observations[0].retrieval_complete is False
    assert parsed.observations[0].provenance == ProviderObservationProvenance.APPLICATION_CONNECTOR_CAPTURED
    assert parsed.observations[0].source_authenticated is False
    assert len(transport.calls) == 2


def test_reader_stops_at_configured_page_limit_and_marks_result_incomplete():
    first = {
        "object": "page",
        "data": [usage_bucket(START)],
        "has_more": True,
        "next_page": "page_cursor_0001",
    }
    transport = FakeAggregateTransport([FakeAggregateResponse(200, first)])
    parsed = enabled_fake_reader(transport, max_pages=1).read(
        usage_query(), observed_at=OBSERVED
    )

    assert len(transport.calls) == 1
    assert parsed.pages_retrieved == 1
    assert parsed.retrieval_complete is False


def test_reader_sanitizes_transport_and_secret_provider_errors():
    def bad_key():
        raise RuntimeError("synthetic secret should not be reflected")

    no_calls = FakeAggregateTransport([])
    reader = enabled_fake_reader(no_calls, key_provider=bad_key)
    with pytest.raises(OpenAIAggregateReadError) as captured:
        reader.read(usage_query(), observed_at=OBSERVED)
    assert "synthetic secret" not in str(captured.value)
    assert no_calls.calls == []

    transport = FakeAggregateTransport([
        RuntimeError("Authorization: fake-token-should-not-leak")
    ])
    reader = enabled_fake_reader(transport)
    with pytest.raises(OpenAIAggregateReadError) as captured:
        reader.read(usage_query(), observed_at=OBSERVED)
    assert "fake-token-should-not-leak" not in str(captured.value)


def test_reader_rejects_non_200_without_retry_and_never_echoes_credentials():
    transport = FakeAggregateTransport([FakeAggregateResponse(403, {"error": "forbidden"})])
    reader = enabled_fake_reader(transport)
    with pytest.raises(OpenAIAggregateReadError, match="HTTP 403") as captured:
        reader.read(usage_query(), observed_at=OBSERVED)

    assert "test-only-non-secret-admin-token" not in str(captured.value)
    assert len(transport.calls) == 1


def test_reader_retains_previous_pages_if_final_page_schema_is_malformed():
    first = {
        "object": "page",
        "data": [usage_bucket(START)],
        "has_more": True,
        "next_page": "page_cursor_0001",
    }
    malformed = {
        "object": "page",
        "data": "not-an-array",
        "has_more": False,
        "next_page": None,
    }
    transport = FakeAggregateTransport([
        FakeAggregateResponse(200, first),
        FakeAggregateResponse(200, malformed),
    ])
    parsed = enabled_fake_reader(transport).read(usage_query(), observed_at=OBSERVED)

    assert parsed.pages_retrieved == 1
    assert parsed.retrieval_complete is False
    assert len(parsed.observations) == 1
    assert parsed.observations[0].provenance == ProviderObservationProvenance.APPLICATION_CONNECTOR_CAPTURED


def test_parser_rejects_out_of_range_epoch_before_datetime_conversion():
    bucket = usage_bucket(START)
    bucket["start_time"] = 10**50
    page = OpenAIAggregatePage(
        requested_cursor=None,
        payload={"object": "page", "data": [bucket], "has_more": False, "next_page": None},
    )
    with pytest.raises(OpenAIAggregateReadError, match="outside the requested time window"):
        parse_openai_aggregate_pages((page,), usage_query(), observed_at=OBSERVED)


def test_reader_rejects_future_window_before_secret_provider_or_transport():
    calls = {"secret": 0}

    def secret_provider():
        calls["secret"] += 1
        return "synthetic-admin-token"

    transport = FakeAggregateTransport([])
    future_query = usage_query(
        window_start=END + timedelta(minutes=1),
        window_end=END + timedelta(minutes=3),
    )
    reader = OpenAIAggregateReader(
        transport=transport,
        admin_key_provider=secret_provider,
        enabled=True,
    )
    with pytest.raises(OpenAIAggregateReadError, match="must end before the retrieval"):
        reader.read(future_query, observed_at=OBSERVED)
    assert calls["secret"] == 0
    assert transport.calls == []


def test_observation_identity_changes_between_retrieval_snapshots():
    page = OpenAIAggregatePage(
        requested_cursor=None,
        payload={
            "object": "page",
            "data": [usage_bucket(START)],
            "has_more": False,
            "next_page": None,
        },
    )
    first = parse_openai_aggregate_pages(
        (page,), usage_query(), observed_at=OBSERVED
    ).observations[0]
    second = parse_openai_aggregate_pages(
        (page,), usage_query(), observed_at=OBSERVED + timedelta(seconds=1)
    ).observations[0]

    assert first.observation_id != second.observation_id


def test_parser_rejects_result_group_that_contradicts_exact_project_filter():
    bucket = usage_bucket(START)
    bucket["results"][0]["project_id"] = "proj_unexpected_001"
    page = OpenAIAggregatePage(
        requested_cursor=None,
        payload={"object": "page", "data": [bucket], "has_more": False, "next_page": None},
    )
    query = usage_query(
        scope=ProviderObservationScope.PROJECT,
        scope_reference="proj_example_001",
        project_ids=("proj_example_001",),
    )
    with pytest.raises(OpenAIAggregateReadError, match="contradicts the requested exact filter"):
        parse_openai_aggregate_pages((page,), query, observed_at=OBSERVED)

@pytest.mark.parametrize("raw_value", [0.06, True])
def test_cost_parser_rejects_binary_float_and_boolean_values(raw_value):
    start = START.replace(hour=0, minute=0)
    epoch = int(start.timestamp())
    bucket = {
        "object": "bucket",
        "start_time": epoch,
        "end_time": epoch + 86400,
        "results": [{
            "object": "organization.costs.result",
            "amount": {"value": raw_value, "currency": "usd"},
            "line_item": "model, input_tokens",
        }],
    }
    page = OpenAIAggregatePage(
        requested_cursor=None,
        payload={"object": "page", "data": [bucket], "has_more": False, "next_page": None},
    )
    with pytest.raises(OpenAIAggregateReadError, match="exact integer, decimal string, or Decimal"):
        parse_openai_aggregate_pages(
            (page,), costs_query(), observed_at=start + timedelta(days=1, seconds=2)
        )


def test_cost_parser_scales_large_decimal_without_context_rounding():
    start = START.replace(hour=0, minute=0)
    epoch = int(start.timestamp())
    amount = Decimal("123456789012345678901234567890.123456")
    bucket = {
        "object": "bucket",
        "start_time": epoch,
        "end_time": epoch + 86400,
        "results": [{
            "object": "organization.costs.result",
            "amount": {"value": amount, "currency": "usd"},
            "line_item": "model, input_tokens",
        }],
    }
    page = OpenAIAggregatePage(
        requested_cursor=None,
        payload={"object": "page", "data": [bucket], "has_more": False, "next_page": None},
    )

    parsed = parse_openai_aggregate_pages(
        (page,), costs_query(), observed_at=start + timedelta(days=1, seconds=2)
    )

    assert parsed.observations[0].cost_microunits == 123456789012345678901234567890123456

