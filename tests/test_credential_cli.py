from __future__ import annotations

import getpass
from types import SimpleNamespace

from ai_company import credential_cli


class FakeStore:
    def __init__(self):
        self.secrets = {}
        self.backend_name = "keyring.backends.Windows.WinVaultKeyring"

    def set_secret(self, provider, secret):
        self.secrets[provider] = secret

    def delete_secret(self, provider):
        return self.secrets.pop(provider, None) is not None

    def list_status(self):
        return [
            SimpleNamespace(provider_name="openai", configured=True),
            SimpleNamespace(provider_name="deepseek", configured=False),
        ]


def test_cli_set_prompts_twice_without_secret_command_argument(monkeypatch, capsys):
    store = FakeStore()
    prompts = iter(["secret-value-not-echoed-123", "secret-value-not-echoed-123"])
    monkeypatch.setattr(credential_cli, "KeyringSecretStore", lambda: store)
    monkeypatch.setattr(credential_cli.getpass, "getpass", lambda _prompt: next(prompts))

    assert credential_cli.main(["set", "openai"]) == 0
    output = capsys.readouterr().out
    assert store.secrets["openai"] == "secret-value-not-echoed-123"
    assert "saved in the operating-system keyring" in output
    assert "secret-value-not-echoed-123" not in output


def test_cli_set_rejects_mismatched_confirmation(monkeypatch, capsys):
    store = FakeStore()
    prompts = iter(["first-secret-value-123", "different-secret-value-456"])
    monkeypatch.setattr(credential_cli, "KeyringSecretStore", lambda: store)
    monkeypatch.setattr(credential_cli.getpass, "getpass", lambda _prompt: next(prompts))

    assert credential_cli.main(["set", "openai"]) == 2
    assert store.secrets == {}
    assert "did not match" in capsys.readouterr().err


def test_cli_delete_requires_interactive_confirmation(monkeypatch, capsys):
    store = FakeStore()
    store.secrets["groq"] = "groq-secret-value-123"
    monkeypatch.setattr(credential_cli, "KeyringSecretStore", lambda: store)
    monkeypatch.setattr("builtins.input", lambda _prompt: "DELETE")

    assert credential_cli.main(["delete", "groq"]) == 0
    assert "groq" not in store.secrets
    output = capsys.readouterr().out
    assert "credential deleted" in output
    assert "groq-secret-value-123" not in output


def test_cli_status_prints_metadata_without_secrets(monkeypatch, capsys):
    store = FakeStore()
    monkeypatch.setattr(credential_cli, "KeyringSecretStore", lambda: store)

    assert credential_cli.main(["status"]) == 0
    output = capsys.readouterr().out
    assert "Credential backend:" in output
    assert "configured" in output
    assert "api_key" not in output.lower()



def test_cli_refuses_getpass_echo_fallback(monkeypatch, capsys):
    store = FakeStore()

    def echoed_input(_prompt):
        raise getpass.GetPassWarning("input will be echoed")

    monkeypatch.setattr(credential_cli, "KeyringSecretStore", lambda: store)
    monkeypatch.setattr(credential_cli.getpass, "getpass", echoed_input)

    assert credential_cli.main(["set", "openai"]) == 1
    assert store.secrets == {}
    error = capsys.readouterr().err
    assert "cannot safely hide credential input" in error
    assert "input will be echoed" not in error
