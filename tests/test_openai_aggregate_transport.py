from __future__ import annotations

import json
from decimal import Decimal
from urllib.parse import parse_qs, urlsplit

import pytest

import ai_company.llm.openai_aggregate_transport as transport_module
from ai_company.llm.openai_aggregate_transport import (
    BufferedOpenAIResponse,
    OpenAIAggregateHTTPSConnectionTransport,
    OpenAIAggregateTransportError,
)


class FakeHTTPResponse:
    def __init__(self, status, body=b""):
        self.status = status
        self._body = body
        self.read_limit = None

    def read(self, limit):
        self.read_limit = limit
        return self._body


class FakeHTTPSConnection:
    def __init__(self, host, *, port, timeout, context, response, capture):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.context = context
        self.response = response
        self.capture = capture
        self.closed = False

    def request(self, method, target, *, body, headers):
        self.capture.update(
            method=method,
            target=target,
            body=body,
            headers=headers,
        )

    def getresponse(self):
        return self.response

    def close(self):
        self.closed = True


def test_https_transport_uses_fixed_tls_host_get_and_repeated_query_params(monkeypatch):
    response = FakeHTTPResponse(200, json.dumps({"object": "page"}).encode())
    capture = {}
    connections = []

    def factory(host, *, port, timeout, context):
        connection = FakeHTTPSConnection(
            host, port=port, timeout=timeout, context=context,
            response=response, capture=capture,
        )
        connections.append(connection)
        return connection

    monkeypatch.setattr(transport_module.http.client, "HTTPSConnection", factory)
    result = OpenAIAggregateHTTPSConnectionTransport().get(
        url="https://api.openai.com/v1/organization/usage/completions",
        params={
            "start_time": 100,
            "end_time": 160,
            "bucket_width": "1m",
            "group_by": ["project_id", "model"],
        },
        bearer_token="synthetic-admin-token-not-a-real-key",
        timeout_seconds=12,
        follow_redirects=False,
    )

    parsed = urlsplit(capture["target"])
    assert capture["method"] == "GET"
    assert capture["body"] is None
    assert parsed.path == "/v1/organization/usage/completions"
    assert parse_qs(parsed.query)["group_by"] == ["project_id", "model"]
    assert capture["headers"]["Authorization"] == "Bearer synthetic-admin-token-not-a-real-key"
    assert connections[0].host == "api.openai.com"
    assert connections[0].port == 443
    assert connections[0].timeout == 12.0
    assert connections[0].context.verify_mode == 2
    assert connections[0].closed is True
    assert result.json() == {"object": "page"}


@pytest.mark.parametrize(
    "url",
    [
        "http://api.openai.com/v1/organization/costs",
        "https://evil.example/v1/organization/costs",
        "https://api.openai.com/v1/organization/usage/completions?x=1",
        "https://user@api.openai.com/v1/organization/costs",
        "https://api.openai.com:444/v1/organization/costs",
        "https://api.openai.com/v1/organization/usage/other",
    ],
)
def test_https_transport_rejects_unapproved_url_before_connecting(monkeypatch, url):
    monkeypatch.setattr(
        transport_module.http.client,
        "HTTPSConnection",
        lambda *args, **kwargs: pytest.fail("must reject before connection"),
    )
    with pytest.raises(OpenAIAggregateTransportError, match="approved host/path"):
        OpenAIAggregateHTTPSConnectionTransport().get(
            url=url,
            params={"start_time": 100},
            bearer_token="synthetic-admin-token",
            timeout_seconds=10,
            follow_redirects=False,
        )


def test_https_transport_never_follows_redirects_or_reads_error_body(monkeypatch):
    response = FakeHTTPResponse(302, b"do-not-retain-error-body")
    capture = {}
    connections = []

    def factory(host, *, port, timeout, context):
        connection = FakeHTTPSConnection(
            host, port=port, timeout=timeout, context=context,
            response=response, capture=capture,
        )
        connections.append(connection)
        return connection

    monkeypatch.setattr(transport_module.http.client, "HTTPSConnection", factory)
    result = OpenAIAggregateHTTPSConnectionTransport().get(
        url="https://api.openai.com/v1/organization/costs",
        params={"start_time": 0},
        bearer_token="synthetic-admin-token",
        timeout_seconds=10,
        follow_redirects=False,
    )
    assert result.status_code == 302
    assert result._body == b""
    assert response.read_limit is None
    assert connections[0].closed is True


def test_https_transport_bounds_and_closes_oversized_response(monkeypatch):
    response = FakeHTTPResponse(
        200,
        b"x" * (OpenAIAggregateHTTPSConnectionTransport._MAX_RESPONSE_BYTES + 1),
    )
    capture = {}
    connections = []

    def factory(host, *, port, timeout, context):
        connection = FakeHTTPSConnection(
            host, port=port, timeout=timeout, context=context,
            response=response, capture=capture,
        )
        connections.append(connection)
        return connection

    monkeypatch.setattr(transport_module.http.client, "HTTPSConnection", factory)
    with pytest.raises(OpenAIAggregateTransportError, match="size bound"):
        OpenAIAggregateHTTPSConnectionTransport().get(
            url="https://api.openai.com/v1/organization/costs",
            params={"start_time": 0},
            bearer_token="synthetic-admin-token",
            timeout_seconds=10,
            follow_redirects=False,
        )
    assert connections[0].closed is True


def test_https_transport_rejects_bad_params_credentials_and_redirect_mode(monkeypatch):
    monkeypatch.setattr(
        transport_module.http.client,
        "HTTPSConnection",
        lambda *args, **kwargs: pytest.fail("must reject before connection"),
    )
    transport = OpenAIAggregateHTTPSConnectionTransport()
    base = {
        "url": "https://api.openai.com/v1/organization/costs",
        "params": {"start_time": 10},
        "bearer_token": "synthetic-admin-token",
        "timeout_seconds": 10,
        "follow_redirects": False,
    }
    for changes, message in (
        ({"params": {"reservation_id": "secret-ref"}}, "unsupported parameter"),
        ({"params": {"start_time": {"bad": "shape"}}}, "integer parameter value"),
        ({"bearer_token": " token "}, "credential value"),
        ({"follow_redirects": True}, "never follows redirects"),
    ):
        with pytest.raises(OpenAIAggregateTransportError, match=message):
            transport.get(**(base | changes))


def test_https_transport_rejects_wrong_parameter_types_and_malformed_url(monkeypatch):
    monkeypatch.setattr(
        transport_module.http.client,
        "HTTPSConnection",
        lambda *args, **kwargs: pytest.fail("must reject before connection"),
    )
    transport = OpenAIAggregateHTTPSConnectionTransport()
    base = {
        "url": "https://api.openai.com/v1/organization/costs",
        "params": {"start_time": 10},
        "bearer_token": "synthetic-admin-token",
        "timeout_seconds": 10,
        "follow_redirects": False,
    }
    for changes, message in (
        ({"params": {"start_time": True}}, "integer parameter"),
        ({"params": {"batch": 1}}, "batch parameter"),
        ({"params": {"group_by": "model"}}, "list parameter shape"),
        ({"params": {"page": ""}}, "scalar parameter"),
        ({"url": "https://[invalid/v1/organization/costs"}, "endpoint URL is invalid"),
    ):
        with pytest.raises(OpenAIAggregateTransportError, match=message):
            transport.get(**(base | changes))

def test_buffered_response_preserves_json_fractional_numbers_as_decimal():
    response = BufferedOpenAIResponse(
        status_code=200,
        _body=b'{"amount":{"value":0.123456},"count":2}',
    )

    payload = response.json()

    assert payload["amount"]["value"] == Decimal("0.123456")
    assert isinstance(payload["amount"]["value"], Decimal)
    assert payload["count"] == 2

@pytest.mark.parametrize("raw_value", [b"NaN", b"Infinity", b"-Infinity"])
def test_buffered_response_rejects_nonstandard_json_numeric_constants(raw_value):
    response = BufferedOpenAIResponse(
        status_code=200,
        _body=b'{"amount":{"value":' + raw_value + b'}}',
    )

    with pytest.raises(ValueError, match="Non-standard JSON numeric constant"):
        response.json()

