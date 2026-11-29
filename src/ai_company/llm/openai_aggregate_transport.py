from __future__ import annotations

from dataclasses import dataclass, field
import http.client
import json
import re
import ssl
from typing import Mapping
from urllib.parse import urlencode, urlsplit


class OpenAIAggregateTransportError(RuntimeError):
    """Sanitized transport validation or response-size failure."""


@dataclass(frozen=True)
class BufferedOpenAIResponse:
    """Small, bounded response value returned after the connection is closed."""

    status_code: int
    _body: bytes = field(repr=False)

    def json(self) -> object:
        return json.loads(self._body.decode("utf-8"))


class OpenAIAggregateHTTPSConnectionTransport:
    """Standard-library HTTPS GET transport with redirects and retries disabled.

    The URL is restricted to the audited OpenAI aggregate paths and fixed host.
    No connection is opened until get() is explicitly called by an enabled reader.
    """

    _HOST = "api.openai.com"
    _ALLOWED_PATHS = frozenset(
        {
            "/v1/organization/usage/completions",
            "/v1/organization/costs",
        }
    )
    _ALLOWED_PARAMS = frozenset(
        {
            "start_time",
            "end_time",
            "bucket_width",
            "limit",
            "group_by",
            "project_ids",
            "api_key_ids",
            "user_ids",
            "models",
            "batch",
            "line_items",
            "page",
        }
    )
    _MAX_RESPONSE_BYTES = 5 * 1024 * 1024

    @staticmethod
    def _validate_params(params: Mapping[str, object]) -> dict[str, object]:
        if not isinstance(params, Mapping):
            raise OpenAIAggregateTransportError("Aggregate query parameters must be a mapping.")
        normalized: dict[str, object] = {}
        for name, value in params.items():
            if name not in OpenAIAggregateHTTPSConnectionTransport._ALLOWED_PARAMS:
                raise OpenAIAggregateTransportError("Aggregate query contains an unsupported parameter.")
            values = value if isinstance(value, list) else [value]
            if not values or any(
                isinstance(item, bool) and name not in {"batch"}
                or not isinstance(item, (str, int, bool))
                or isinstance(item, str) and (
                    len(item) > 512 or any(ord(character) < 32 for character in item)
                )
                for item in values
            ):
                raise OpenAIAggregateTransportError("Aggregate query parameter value is invalid.")
            if isinstance(value, tuple) or isinstance(value, dict):
                raise OpenAIAggregateTransportError("Aggregate query parameter shape is invalid.")
            normalized[name] = value
        return normalized

    def get(
        self,
        *,
        url: str,
        params: Mapping[str, object],
        bearer_token: str,
        timeout_seconds: float,
        follow_redirects: bool,
    ) -> BufferedOpenAIResponse:
        if follow_redirects is not False:
            raise OpenAIAggregateTransportError("Aggregate transport never follows redirects.")
        if (
            not isinstance(bearer_token, str)
            or not bearer_token
            or bearer_token != bearer_token.strip()
            or len(bearer_token) > 1024
            or any(ord(character) < 32 or ord(character) == 127 for character in bearer_token)
        ):
            raise OpenAIAggregateTransportError("Aggregate credential value is invalid.")
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not 1 <= timeout_seconds <= 60
        ):
            raise OpenAIAggregateTransportError("Aggregate transport timeout is outside its bound.")
        if not isinstance(url, str) or len(url) > 512:
            raise OpenAIAggregateTransportError("Aggregate endpoint URL is invalid.")

        parsed = urlsplit(url)
        try:
            port = parsed.port
        except ValueError:
            raise OpenAIAggregateTransportError("Aggregate endpoint URL is invalid.") from None
        if (
            parsed.scheme != "https"
            or parsed.hostname != self._HOST
            or parsed.username is not None
            or parsed.password is not None
            or port not in (None, 443)
            or parsed.path not in self._ALLOWED_PATHS
            or parsed.query
            or parsed.fragment
        ):
            raise OpenAIAggregateTransportError("Aggregate endpoint is outside the approved host/path.")
        safe_params = self._validate_params(params)
        query = urlencode(safe_params, doseq=True)
        request_target = parsed.path + ("?" + query if query else "")
        connection = http.client.HTTPSConnection(
            self._HOST,
            port=443,
            timeout=float(timeout_seconds),
            context=ssl.create_default_context(),
        )
        try:
            connection.request(
                "GET",
                request_target,
                body=None,
                headers={
                    "Authorization": "Bearer " + bearer_token,
                    "Accept": "application/json",
                    "User-Agent": "ai-business-ecosystem-aggregate-audit/1",
                },
            )
            response = connection.getresponse()
            status = response.status
            if isinstance(status, bool) or not isinstance(status, int):
                raise OpenAIAggregateTransportError("Aggregate endpoint returned an invalid status.")
            if status != 200:
                # Do not retain potentially sensitive error bodies.
                return BufferedOpenAIResponse(status_code=status, _body=b"")
            body = response.read(self._MAX_RESPONSE_BYTES + 1)
            if len(body) > self._MAX_RESPONSE_BYTES:
                raise OpenAIAggregateTransportError("Aggregate provider response exceeds the size bound.")
            return BufferedOpenAIResponse(status_code=status, _body=body)
        finally:
            connection.close()
