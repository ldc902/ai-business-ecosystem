from __future__ import annotations

import base64
import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

_API_BASE = "https://api.github.com"
_API_VERSION = "2026-03-10"
_REPOSITORY_RE = re.compile(r"^[A-Za-z0-9_.-]{1,39}/[A-Za-z0-9_.-]{1,100}$")
_RESPONSE_MAX_BYTES = 256 * 1024
_PRIVATE_KEY_MAX_BYTES = 16 * 1024
_TOKEN_MAX_CHARS = 8192
_JWT_LIFETIME_SECONDS = 480
_TOKEN_MAX_LIFETIME_SECONDS = 3600
_TOKEN_EXPIRY_TOLERANCE_SECONDS = 60
_REQUIRED_READ_PERMISSIONS = {
    "actions": "read",
    "checks": "read",
    "contents": "read",
    "deployments": "read",
    "pull_requests": "read",
}
_ALLOWED_RESPONSE_PERMISSIONS = frozenset((*_REQUIRED_READ_PERMISSIONS, "metadata"))


class GitHubAppInstallationTokenError(ValueError):
    """A GitHub App token configuration or response did not satisfy its trust policy."""


class GitHubAppInstallationTokenUnavailable(RuntimeError):
    """The GitHub App token endpoint or injected key source was unavailable."""


@dataclass(frozen=True, slots=True)
class GitHubAppInstallationToken:
    """One short-lived token restricted to one repository and read-only scopes."""

    access_token: str = field(repr=False)
    expires_at: datetime
    repository_full_name: str
    repository_id: int
    installation_id: int
    permissions: tuple[tuple[str, str], ...]


def _positive_integer(value: Any, field_name: str) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{field_name} must be a positive integer.")
    try:
        parsed = int(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{field_name} must be a positive integer.") from None
    if parsed < 1 or str(parsed) != str(value):
        raise ValueError(f"{field_name} must be a positive integer.")
    return parsed


def _strict_json(raw: bytes) -> Mapping[str, Any]:
    if not isinstance(raw, bytes) or not raw or len(raw) > _RESPONSE_MAX_BYTES:
        raise GitHubAppInstallationTokenUnavailable(
            "The GitHub App token response is empty or exceeds its size limit."
        )

    def reject_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise GitHubAppInstallationTokenError(
                    "The GitHub App token response contains duplicate JSON keys."
                )
            result[key] = value
        return result

    try:
        value = json.loads(
            raw.decode("utf-8", "strict"),
            object_pairs_hook=reject_duplicates,
            parse_constant=lambda _value: (_ for _ in ()).throw(
                GitHubAppInstallationTokenError(
                    "The GitHub App token response contains a non-finite number."
                )
            ),
        )
    except GitHubAppInstallationTokenError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError, RecursionError):
        raise GitHubAppInstallationTokenUnavailable(
            "The GitHub App token response is malformed JSON."
        ) from None
    if not isinstance(value, Mapping):
        raise GitHubAppInstallationTokenUnavailable(
            "The GitHub App token response must be a JSON object."
        )
    return value


def _base64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _canonical_json(value: Mapping[str, Any]) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def _parse_timestamp(value: Any) -> datetime:
    if not isinstance(value, str) or not value or value != value.strip() or len(value) > 64:
        raise GitHubAppInstallationTokenError(
            "The GitHub App token expiry is missing or malformed."
        )
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        raise GitHubAppInstallationTokenError(
            "The GitHub App token expiry is malformed."
        ) from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise GitHubAppInstallationTokenError(
            "The GitHub App token expiry must include a timezone offset."
        )
    return parsed.astimezone(timezone.utc)


class GitHubAppInstallationTokenBroker:
    """Mint one read-only installation token for one registered repository per call.

    The App private key is supplied lazily by a trusted host callback (for example,
    an operating-system keyring or secret manager). It is never read from request data,
    stored by this broker, persisted, cached, logged or returned. The broker has no
    retry or token-cache path: each issue() call makes exactly one bounded HTTPS POST.

    This component does not create a GitHub App, configure an installation, retrieve
    secrets, or enable the Council API. Those actions remain separate owner/runtime
    setup requirements.
    """

    def __init__(
        self,
        *,
        app_id: int,
        installation_id: int,
        repository_full_name: str,
        repository_id: int,
        private_key_supplier: Callable[[], str | bytes],
        timeout_seconds: float = 8.0,
        transport: httpx.BaseTransport | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.app_id = _positive_integer(app_id, "app_id")
        self.installation_id = _positive_integer(installation_id, "installation_id")
        self.repository_id = _positive_integer(repository_id, "repository_id")
        if (
            not isinstance(repository_full_name, str)
            or not _REPOSITORY_RE.fullmatch(repository_full_name)
        ):
            raise ValueError("repository_full_name must be a GitHub owner/repository slug.")
        if not callable(private_key_supplier):
            raise TypeError("private_key_supplier must be a trusted callable.")
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not 1.0 <= float(timeout_seconds) <= 20.0
        ):
            raise ValueError("timeout_seconds must be between 1 and 20 seconds.")
        if clock is not None and not callable(clock):
            raise TypeError("clock must be callable.")
        self.repository_full_name = repository_full_name
        self.timeout_seconds = float(timeout_seconds)
        self._private_key_supplier = private_key_supplier
        self._transport = transport
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    def _now(self) -> datetime:
        try:
            value = self._clock()
        except Exception:
            raise GitHubAppInstallationTokenUnavailable(
                "The trusted clock source is unavailable."
            ) from None
        if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
            raise GitHubAppInstallationTokenError(
                "The trusted clock must return a timezone-aware datetime."
            )
        return value.astimezone(timezone.utc)

    def _load_private_key(self) -> rsa.RSAPrivateKey:
        try:
            supplied = self._private_key_supplier()
        except Exception:
            raise GitHubAppInstallationTokenUnavailable(
                "The trusted GitHub App private-key supplier is unavailable."
            ) from None
        if isinstance(supplied, str):
            try:
                key_bytes = supplied.encode("ascii", "strict")
            except UnicodeEncodeError:
                raise GitHubAppInstallationTokenError(
                    "The supplied GitHub App private key is not valid PEM text."
                ) from None
        elif isinstance(supplied, bytes):
            key_bytes = supplied
        else:
            raise GitHubAppInstallationTokenError(
                "The trusted GitHub App key supplier must return PEM bytes or text."
            )
        if not key_bytes or len(key_bytes) > _PRIVATE_KEY_MAX_BYTES:
            raise GitHubAppInstallationTokenError(
                "The supplied GitHub App private key is empty or exceeds its size limit."
            )
        try:
            private_key = serialization.load_pem_private_key(key_bytes, password=None)
        except (TypeError, ValueError):
            raise GitHubAppInstallationTokenError(
                "The supplied GitHub App private key is not an unencrypted supported PEM key."
            ) from None
        finally:
            key_bytes = b""
        if not isinstance(private_key, rsa.RSAPrivateKey) or private_key.key_size < 2048:
            raise GitHubAppInstallationTokenError(
                "The GitHub App private key must be an RSA key of at least 2048 bits."
            )
        return private_key

    def _create_app_jwt(self, private_key: rsa.RSAPrivateKey, now: datetime) -> str:
        issued_at = int(now.timestamp()) - 30
        claims = {
            "exp": int(now.timestamp()) + _JWT_LIFETIME_SECONDS,
            "iat": issued_at,
            "iss": str(self.app_id),
        }
        header = {"alg": "RS256", "typ": "JWT"}
        signing_input = (
            f"{_base64url(_canonical_json(header))}."
            f"{_base64url(_canonical_json(claims))}"
        ).encode("ascii")
        signature = private_key.sign(
            signing_input,
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
        return f"{signing_input.decode('ascii')}.{_base64url(signature)}"

    def _validate_response(
        self,
        raw: bytes,
        *,
        now: datetime,
    ) -> GitHubAppInstallationToken:
        document = _strict_json(raw)
        access_token = document.get("token")
        if (
            not isinstance(access_token, str)
            or not 8 <= len(access_token) <= _TOKEN_MAX_CHARS
            or not access_token.isascii()
            or any(char.isspace() or ord(char) < 33 or ord(char) == 127 for char in access_token)
        ):
            raise GitHubAppInstallationTokenError(
                "GitHub returned a missing or malformed installation token."
            )
        expires_at = _parse_timestamp(document.get("expires_at"))
        remaining = (expires_at - now).total_seconds()
        if (
            remaining <= 30
            or remaining > _TOKEN_MAX_LIFETIME_SECONDS + _TOKEN_EXPIRY_TOLERANCE_SECONDS
        ):
            raise GitHubAppInstallationTokenError(
                "GitHub returned an installation token with an unsafe expiry."
            )

        if document.get("repository_selection") != "selected":
            raise GitHubAppInstallationTokenError(
                "GitHub did not confirm a selected-repository installation token."
            )
        repositories = document.get("repositories")
        if not isinstance(repositories, list) or len(repositories) != 1:
            raise GitHubAppInstallationTokenError(
                "GitHub did not return exactly the one requested repository."
            )
        repository = repositories[0]
        if not isinstance(repository, Mapping):
            raise GitHubAppInstallationTokenError(
                "GitHub returned a malformed repository selection."
            )
        try:
            selected_id = _positive_integer(repository.get("id"), "returned repository ID")
        except ValueError:
            raise GitHubAppInstallationTokenError(
                "GitHub returned a malformed repository selection."
            ) from None
        selected_name = repository.get("full_name")
        if (
            selected_id != self.repository_id
            or not isinstance(selected_name, str)
            or selected_name.casefold() != self.repository_full_name.casefold()
        ):
            raise GitHubAppInstallationTokenError(
                "The installation token is not restricted to the configured repository."
            )

        permissions = document.get("permissions")
        if not isinstance(permissions, Mapping):
            raise GitHubAppInstallationTokenError(
                "GitHub did not return installation-token permission metadata."
            )
        if any(permissions.get(name) != level for name, level in _REQUIRED_READ_PERMISSIONS.items()):
            raise GitHubAppInstallationTokenError(
                "The installation token is missing a required read-only permission."
            )
        if any(
            name not in _ALLOWED_RESPONSE_PERMISSIONS or level != "read"
            for name, level in permissions.items()
        ):
            raise GitHubAppInstallationTokenError(
                "The installation token contains an unapproved or write permission."
            )
        normalized_permissions = tuple(
            sorted((str(name), str(level)) for name, level in permissions.items())
        )
        return GitHubAppInstallationToken(
            access_token=access_token,
            expires_at=expires_at,
            repository_full_name=self.repository_full_name,
            repository_id=self.repository_id,
            installation_id=self.installation_id,
            permissions=normalized_permissions,
        )

    def issue(self) -> GitHubAppInstallationToken:
        """Fetch the injected key and make one exact-repository, read-only token request."""
        now = self._now()
        private_key = self._load_private_key()
        try:
            app_jwt = self._create_app_jwt(private_key, now)
        finally:
            del private_key
        request_body = {
            "permissions": dict(_REQUIRED_READ_PERMISSIONS),
            "repository_ids": [self.repository_id],
        }
        try:
            with httpx.Client(
                timeout=self.timeout_seconds,
                follow_redirects=False,
                trust_env=False,
                transport=self._transport,
                headers={
                    "Accept": "application/vnd.github+json",
                    "Authorization": f"Bearer {app_jwt}",
                    "Content-Type": "application/json",
                    "User-Agent": "ai-business-ecosystem-stage98-read-token-broker",
                    "X-GitHub-Api-Version": _API_VERSION,
                },
            ) as client:
                response = client.post(
                    f"{_API_BASE}/app/installations/{self.installation_id}/access_tokens",
                    json=request_body,
                )
        except (httpx.HTTPError, OSError, ValueError):
            raise GitHubAppInstallationTokenUnavailable(
                "The GitHub App installation-token endpoint could not be reached."
            ) from None
        finally:
            app_jwt = ""
        if response.status_code != 201:
            raise GitHubAppInstallationTokenUnavailable(
                "GitHub did not issue the requested repository-scoped installation token."
            )
        content_type = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if content_type != "application/json":
            raise GitHubAppInstallationTokenUnavailable(
                "GitHub returned an unexpected installation-token response type."
            )
        return self._validate_response(response.content, now=now)
