from __future__ import annotations

import base64
import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from ai_company.github_app_installation_token import (
    GitHubAppInstallationTokenBroker,
    GitHubAppInstallationTokenError,
    GitHubAppInstallationTokenUnavailable,
)

REPOSITORY = "ldc902/ai-business-ecosystem"
REPOSITORY_ID = 1474456259
INSTALLATION_ID = 123456789
APP_ID = 987654
NOW = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
LONG_INSTALLATION_TOKEN = "ghs_APPID_JWT_" + "x" * 90


def _b64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _decode_b64url(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _private_key_material():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode("ascii")
    return key, pem


def _response_document(**overrides):
    document = {
        "token": LONG_INSTALLATION_TOKEN,
        "expires_at": (NOW + timedelta(hours=1)).isoformat().replace("+00:00", "Z"),
        "permissions": {
            "actions": "read",
            "checks": "read",
            "contents": "read",
            "deployments": "read",
            "pull_requests": "read",
            "metadata": "read",
        },
        "repository_selection": "selected",
        "repositories": [
            {
                "id": REPOSITORY_ID,
                "full_name": REPOSITORY,
            }
        ],
    }
    document.update(overrides)
    return document


def _broker(private_key_supplier, handler, *, clock=lambda: NOW):
    return GitHubAppInstallationTokenBroker(
        app_id=APP_ID,
        installation_id=INSTALLATION_ID,
        repository_full_name=REPOSITORY,
        repository_id=REPOSITORY_ID,
        private_key_supplier=private_key_supplier,
        clock=clock,
        transport=httpx.MockTransport(handler),
    )


def _verify_app_jwt(token: str, private_key, *, now: datetime = NOW):
    parts = token.split(".")
    assert len(parts) == 3
    header = json.loads(_decode_b64url(parts[0]))
    claims = json.loads(_decode_b64url(parts[1]))
    assert header == {"alg": "RS256", "typ": "JWT"}
    private_key.public_key().verify(
        _decode_b64url(parts[2]),
        f"{parts[0]}.{parts[1]}".encode("ascii"),
        padding.PKCS1v15(),
        hashes.SHA256(),
    )
    assert claims["iss"] == str(APP_ID)
    assert int(now.timestamp()) - 60 <= claims["iat"] <= int(now.timestamp())
    assert claims["exp"] > int(now.timestamp())
    assert claims["exp"] - claims["iat"] <= 600


def test_issues_one_repository_read_only_token_with_short_lived_signed_app_jwt():
    private_key, pem = _private_key_material()
    calls = []
    expected_permissions = {
        "actions": "read",
        "checks": "read",
        "contents": "read",
        "deployments": "read",
        "pull_requests": "read",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        assert request.method == "POST"
        assert request.url == httpx.URL(
            f"https://api.github.com/app/installations/{INSTALLATION_ID}/access_tokens"
        )
        assert request.headers["x-github-api-version"] == "2026-03-10"
        assert request.headers["content-type"].startswith("application/json")
        assert request.headers["user-agent"] == "ai-business-ecosystem-stage98-read-token-broker"
        authorization = request.headers["authorization"]
        assert authorization.startswith("Bearer ")
        _verify_app_jwt(authorization.removeprefix("Bearer "), private_key)
        body = json.loads(request.content)
        assert body == {
            "repository_ids": [REPOSITORY_ID],
            "permissions": expected_permissions,
        }
        return httpx.Response(201, json=_response_document())

    supplier_calls = []
    broker = _broker(
        lambda: supplier_calls.append(True) or pem,
        handler,
    )
    assert calls == []
    issued = broker.issue()

    assert len(calls) == 1
    assert supplier_calls == [True]
    assert issued.access_token == LONG_INSTALLATION_TOKEN
    assert len(issued.access_token) > 40
    assert issued.repository_full_name == REPOSITORY
    assert issued.repository_id == REPOSITORY_ID
    assert issued.installation_id == INSTALLATION_ID
    assert issued.expires_at == NOW + timedelta(hours=1)
    assert dict(issued.permissions) == {
        **expected_permissions,
        "metadata": "read",
    }
    assert LONG_INSTALLATION_TOKEN not in repr(issued)
    assert pem not in repr(broker)


@pytest.mark.parametrize(
    "override",
    [
        {
            "repositories": [
                {"id": REPOSITORY_ID + 1, "full_name": "attacker/other-repo"}
            ]
        },
        {
            "repositories": [
                {"id": REPOSITORY_ID, "full_name": REPOSITORY},
                {"id": REPOSITORY_ID + 1, "full_name": "attacker/other-repo"},
            ]
        },
        {"repository_selection": "all"},
        {
            "permissions": {
                "actions": "read",
                "checks": "read",
                "contents": "write",
                "deployments": "read",
                "pull_requests": "read",
            }
        },
        {
            "permissions": {
                "actions": "read",
                "checks": "read",
                "contents": "read",
                "deployments": "read",
            }
        },
        {
            "permissions": {
                "actions": "read",
                "checks": "read",
                "contents": "read",
                "deployments": "read",
                "pull_requests": "read",
                "workflows": "read",
            }
        },
        {
            "expires_at": (NOW + timedelta(hours=2)).isoformat().replace("+00:00", "Z")
        },
        {
            "expires_at": (NOW - timedelta(minutes=1)).isoformat().replace("+00:00", "Z")
        },
        {"token": ""},
    ],
)
def test_rejects_unscoped_or_overprivileged_installation_token_responses(override):
    _key, pem = _private_key_material()

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(201, json=_response_document(**override))

    broker = _broker(lambda: pem, handler)
    with pytest.raises(GitHubAppInstallationTokenError):
        broker.issue()


def test_rejects_invalid_private_key_without_calling_github():
    calls = []

    def handler(_request: httpx.Request) -> httpx.Response:
        calls.append(True)
        return httpx.Response(201, json=_response_document())

    broker = _broker(lambda: "not a PEM private key", handler)
    with pytest.raises(GitHubAppInstallationTokenError):
        broker.issue()
    assert calls == []


def test_rejects_non_rsa_or_undersized_private_key_without_calling_github():
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode("ascii")
    calls = []
    broker = _broker(
        lambda: pem,
        lambda _request: calls.append(True) or httpx.Response(201, json=_response_document()),
    )
    with pytest.raises(GitHubAppInstallationTokenError):
        broker.issue()
    assert calls == []


def test_key_supplier_errors_are_sanitized_and_no_http_request_is_sent():
    calls = []

    def broken_supplier():
        raise RuntimeError("private key content must never appear in an error")

    broker = _broker(
        broken_supplier,
        lambda _request: calls.append(True) or httpx.Response(201, json=_response_document()),
    )
    with pytest.raises(GitHubAppInstallationTokenUnavailable) as error:
        broker.issue()
    assert "private key content" not in str(error.value)
    assert calls == []


def test_github_http_error_is_one_attempt_and_response_details_are_not_exposed():
    _key, pem = _private_key_material()
    calls = []

    def handler(_request: httpx.Request) -> httpx.Response:
        calls.append(True)
        return httpx.Response(403, json={"message": "private installation metadata"})

    broker = _broker(lambda: pem, handler)
    with pytest.raises(GitHubAppInstallationTokenUnavailable) as error:
        broker.issue()
    assert "private installation metadata" not in str(error.value)
    assert calls == [True]


def test_rejects_duplicate_json_keys_in_token_response():
    _key, pem = _private_key_material()
    raw = (
        b'{"token":"first-token-value","token":"second-token-value",'
        b'"expires_at":"2026-12-06T13:00:00Z"}'
    )
    broker = _broker(
        lambda: pem,
        lambda _request: httpx.Response(
            201,
            content=raw,
            headers={"Content-Type": "application/json"},
        ),
    )
    with pytest.raises(GitHubAppInstallationTokenError):
        broker.issue()


def test_private_key_supplier_must_be_callable_and_configuration_is_validated():
    with pytest.raises(TypeError):
        GitHubAppInstallationTokenBroker(
            app_id=APP_ID,
            installation_id=INSTALLATION_ID,
            repository_full_name=REPOSITORY,
            repository_id=REPOSITORY_ID,
            private_key_supplier="not-callable",
        )
    with pytest.raises(ValueError):
        GitHubAppInstallationTokenBroker(
            app_id=APP_ID,
            installation_id=INSTALLATION_ID,
            repository_full_name=REPOSITORY,
            repository_id=REPOSITORY_ID,
            private_key_supplier=lambda: "unused",
            timeout_seconds=60,
        )


def test_broker_does_not_read_key_or_request_token_until_issue_is_called():
    supplier_calls = []
    requests = []
    _key, pem = _private_key_material()
    broker = _broker(
        lambda: supplier_calls.append(True) or pem,
        lambda request: requests.append(request) or httpx.Response(201, json=_response_document()),
    )
    assert supplier_calls == []
    assert requests == []
    _ = broker
