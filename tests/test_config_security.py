import pytest

from ai_company.config import get_settings


def _clear_owner_settings(monkeypatch):
    monkeypatch.delenv("OWNER_ADMIN_API_KEY", raising=False)
    monkeypatch.delenv("OWNER_APPROVER_ID", raising=False)


def test_owner_admin_key_is_optional_but_requires_a_strong_value_when_set(monkeypatch):
    _clear_owner_settings(monkeypatch)
    settings = get_settings()
    assert settings.owner_admin_api_key == ""
    assert settings.owner_approver_id == ""

    monkeypatch.setenv("OWNER_ADMIN_API_KEY", "short")
    monkeypatch.setenv("OWNER_APPROVER_ID", "primary-owner")
    with pytest.raises(ValueError, match="at least 32"):
        get_settings()


def test_owner_admin_key_requires_server_configured_approver_identity(monkeypatch):
    monkeypatch.setenv("OWNER_ADMIN_API_KEY", "s" * 48)
    monkeypatch.delenv("OWNER_APPROVER_ID", raising=False)
    with pytest.raises(ValueError, match="OWNER_APPROVER_ID"):
        get_settings()


def test_credentials_are_not_in_settings_repr(monkeypatch):
    owner_key = "owner-control-secret-" + "o" * 48
    app_key = "app-control-secret-" + "a" * 48
    provider_key = "provider-control-secret-" + "p" * 48
    monkeypatch.setenv("OWNER_ADMIN_API_KEY", owner_key)
    monkeypatch.setenv("OWNER_APPROVER_ID", "primary-owner")
    monkeypatch.setenv("APP_API_KEY", app_key)
    monkeypatch.setenv("OPENAI_API_KEY", provider_key)

    settings = get_settings()
    rendered = repr(settings)

    assert owner_key not in rendered
    assert app_key not in rendered
    assert provider_key not in rendered
    assert provider_key not in repr(settings.providers["openai"])
    assert settings.owner_approver_id in rendered
