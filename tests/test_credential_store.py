from __future__ import annotations

import pytest

from ai_company.credential_store import (
    CredentialStoreError,
    KEYRING_SERVICE,
    KeyringSecretStore,
    PROVIDER_CREDENTIAL_IDS,
)


class ApprovedFakeBackend:
    priority = 1


ApprovedFakeBackend.__module__ = "keyring.backends.Windows"
ApprovedFakeBackend.__name__ = "WinVaultKeyring"


class OtherApprovedFakeBackend:
    priority = 1


OtherApprovedFakeBackend.__module__ = "keyring.backends.macOS"
OtherApprovedFakeBackend.__name__ = "Keyring"


class InsecureFakeBackend:
    priority = 100


InsecureFakeBackend.__module__ = "keyrings.alt.file"
InsecureFakeBackend.__name__ = "PlaintextKeyring"


class LowPriorityFakeBackend:
    priority = 0


LowPriorityFakeBackend.__module__ = "keyring.backends.Windows"
LowPriorityFakeBackend.__name__ = "WinVaultKeyring"


class FakeKeyringAPI:
    def __init__(self, backend):
        self.backend = backend
        self.values = {}

    def get_keyring(self):
        return self.backend

    def get_password(self, service, username):
        return self.values.get((service, username))

    def set_password(self, service, username, password):
        self.values[(service, username)] = password

    def delete_password(self, service, username):
        del self.values[(service, username)]


def test_keyring_secret_store_saves_reads_and_deletes_only_in_os_keyring():
    api = FakeKeyringAPI(ApprovedFakeBackend())
    store = KeyringSecretStore(api)
    secret = "unit-test-secret-value-123456"

    store.set_secret("openai", secret)
    assert api.values[(KEYRING_SERVICE, "openai")] == secret
    assert store.get_secret("openai") == secret
    assert store.delete_secret("openai") is True
    assert store.delete_secret("openai") is False
    with pytest.raises(CredentialStoreError, match="No credential"):
        store.get_secret("openai")


def test_keyring_secret_store_accepts_another_approved_builtin_backend():
    store = KeyringSecretStore(FakeKeyringAPI(OtherApprovedFakeBackend()))
    assert store.backend_name == "keyring.backends.macOS.Keyring"


@pytest.mark.parametrize(
    "backend",
    [
        InsecureFakeBackend(),
        LowPriorityFakeBackend(),
        type("NullKeyring", (), {"priority": 0})(),
    ],
)
def test_keyring_secret_store_rejects_insecure_or_non_os_backends(backend):
    with pytest.raises(CredentialStoreError, match="credential backend"):
        KeyringSecretStore(FakeKeyringAPI(backend))


def test_credential_provider_allowlist_excludes_local_and_unknown_providers():
    store = KeyringSecretStore(FakeKeyringAPI(ApprovedFakeBackend()))
    assert PROVIDER_CREDENTIAL_IDS == {
        "openai", "anthropic", "google_gemini", "deepseek", "groq", "meta"
    }
    with pytest.raises(CredentialStoreError, match="does not support"):
        store.set_secret("ollama_local", "local-key-value-123")
    with pytest.raises(CredentialStoreError, match="does not support"):
        store.get_secret("../openai")


@pytest.mark.parametrize(
    "secret",
    [
        "",
        "short",
        "leading-and-trailing ",
        " embedded space",
        "contains\nnewline",
        "control\x01character",
        "x" * 8193,
    ],
)
def test_secret_store_rejects_invalid_secret_values(secret):
    store = KeyringSecretStore(FakeKeyringAPI(ApprovedFakeBackend()))
    with pytest.raises(CredentialStoreError, match="credential must be"):
        store.set_secret("openai", secret)


def test_secret_store_status_never_contains_credentials():
    api = FakeKeyringAPI(ApprovedFakeBackend())
    store = KeyringSecretStore(api)
    secret = "unit-test-secret-never-show-this"
    store.set_secret("deepseek", secret)

    statuses = store.list_status()
    matching = next(item for item in statuses if item.provider_name == "deepseek")
    assert matching.configured is True
    assert matching.backend_name == store.backend_name
    assert secret not in repr(statuses)
    assert len(statuses) == len(PROVIDER_CREDENTIAL_IDS)


def test_secret_store_does_not_reveal_backend_exceptions_or_secret_values():
    class BrokenKeyring(FakeKeyringAPI):
        def set_password(self, service, username, password):
            raise RuntimeError(f"failed to store {password}")

    store = KeyringSecretStore(BrokenKeyring(ApprovedFakeBackend()))
    secret = "never-appear-in-exception-123"
    with pytest.raises(CredentialStoreError) as exc:
        store.set_secret("openai", secret)
    assert secret not in str(exc.value)
