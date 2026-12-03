from __future__ import annotations

from dataclasses import dataclass
from hmac import compare_digest
from typing import Any


KEYRING_SERVICE = "ai-business-ecosystem/provider-credentials"
PROVIDER_CREDENTIAL_IDS = frozenset({
    "openai",
    "anthropic",
    "google_gemini",
    "deepseek",
    "groq",
    "meta",
})
_MAX_SECRET_CHARS = 8192
_APPROVED_BACKENDS = frozenset({
    ("keyring.backends.Windows", "WinVaultKeyring"),
    ("keyring.backends.macOS", "Keyring"),
    ("keyring.backends.SecretService", "Keyring"),
    ("keyring.backends.kwallet", "DBusKeyring"),
})


class CredentialStoreError(RuntimeError):
    """A credential operation failed or the system backend is not approved."""


@dataclass(frozen=True, slots=True)
class CredentialStatus:
    provider_name: str
    configured: bool
    backend_name: str

    def __repr__(self) -> str:
        return (
            "CredentialStatus("
            f"provider_name={self.provider_name!r}, "
            f"configured={self.configured!r}, "
            f"backend_name={self.backend_name!r})"
        )


class KeyringSecretStore:
    """Store provider API keys in an approved operating-system credential backend.

    No filesystem/environment fallback is provided. Only the OS Credential Locker,
    macOS Keychain, Freedesktop Secret Service or KDE KWallet backend is accepted.
    Other third-party, null, plaintext and unapproved encrypted-file backends fail closed.
    """

    def __init__(self, keyring_api: Any | None = None) -> None:
        if keyring_api is None:
            try:
                import keyring as keyring_api_module
            except ImportError:
                raise CredentialStoreError(
                    "The keyring package is not installed in this Python environment."
                ) from None
            keyring_api = keyring_api_module

        if not all(
            callable(getattr(keyring_api, name, None))
            for name in ("get_keyring", "get_password", "set_password", "delete_password")
        ):
            raise TypeError("keyring_api does not implement the required keyring interface.")

        try:
            backend = keyring_api.get_keyring()
            backend_type = type(backend)
            backend_identity = (backend_type.__module__, backend_type.__name__)
            priority = getattr(backend, "priority", None)
        except Exception:
            raise CredentialStoreError(
                "The operating-system credential backend could not be initialized."
            ) from None

        if backend_identity not in _APPROVED_BACKENDS:
            raise CredentialStoreError(
                "The active credential backend is not an approved operating-system keyring."
            )
        if (
            isinstance(priority, bool)
            or not isinstance(priority, (int, float))
            or priority < 1
        ):
            raise CredentialStoreError(
                "The active operating-system credential backend is not available or recommended."
            )

        self._keyring = keyring_api
        self._backend_name = f"{backend_identity[0]}.{backend_identity[1]}"

    @staticmethod
    def _provider(provider_name: Any) -> str:
        if (
            not isinstance(provider_name, str)
            or provider_name not in PROVIDER_CREDENTIAL_IDS
        ):
            raise CredentialStoreError("The provider does not support a managed API credential.")
        return provider_name

    @staticmethod
    def _secret(secret: Any) -> str:
        if (
            not isinstance(secret, str)
            or not 8 <= len(secret) <= _MAX_SECRET_CHARS
            or secret != secret.strip()
            or any(char.isspace() or ord(char) < 33 or ord(char) == 127 for char in secret)
        ):
            raise CredentialStoreError(
                "The credential must be 8-8192 printable non-whitespace characters."
            )
        return secret

    def set_secret(self, provider_name: str, secret: str) -> None:
        provider = self._provider(provider_name)
        value = self._secret(secret)
        try:
            self._keyring.set_password(KEYRING_SERVICE, provider, value)
            saved = self._keyring.get_password(KEYRING_SERVICE, provider)
        except Exception:
            raise CredentialStoreError(
                "The operating-system credential store could not save this provider credential."
            ) from None
        if not isinstance(saved, str) or not compare_digest(saved, value):
            raise CredentialStoreError(
                "The operating-system credential store did not confirm the saved credential."
            )

    def get_secret(self, provider_name: str) -> str:
        provider = self._provider(provider_name)
        try:
            value = self._keyring.get_password(KEYRING_SERVICE, provider)
        except Exception:
            raise CredentialStoreError(
                "The operating-system credential store could not retrieve this provider credential."
            ) from None
        if value is None:
            raise CredentialStoreError("No credential is configured for this provider.")
        return self._secret(value)

    def delete_secret(self, provider_name: str) -> bool:
        provider = self._provider(provider_name)
        try:
            existing = self._keyring.get_password(KEYRING_SERVICE, provider)
        except Exception:
            raise CredentialStoreError(
                "The operating-system credential store could not inspect this provider credential."
            ) from None
        if existing is None:
            return False
        try:
            self._keyring.delete_password(KEYRING_SERVICE, provider)
        except Exception:
            raise CredentialStoreError(
                "The operating-system credential store could not delete this provider credential."
            ) from None
        return True

    def list_status(self) -> list[CredentialStatus]:
        statuses: list[CredentialStatus] = []
        for provider in sorted(PROVIDER_CREDENTIAL_IDS):
            try:
                value = self._keyring.get_password(KEYRING_SERVICE, provider)
            except Exception:
                raise CredentialStoreError(
                    "The operating-system credential store could not list provider credential status."
                ) from None
            statuses.append(
                CredentialStatus(
                    provider_name=provider,
                    configured=isinstance(value, str) and bool(value),
                    backend_name=self._backend_name,
                )
            )
        return statuses

    @property
    def backend_name(self) -> str:
        return self._backend_name
