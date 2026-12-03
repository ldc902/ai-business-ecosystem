import pytest

from dataclasses import replace

from ai_company.config import (
    ProductionAuthenticationError,
    get_settings,
    validate_production_authentication,
)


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


def test_openai_agent_dispatch_is_disabled_by_default_and_uses_strict_boolean_env(monkeypatch):
    monkeypatch.delenv("OPENAI_AGENT_DISPATCH_ENABLED", raising=False)
    assert get_settings().openai_agent_dispatch_enabled is False

    monkeypatch.setenv("OPENAI_AGENT_DISPATCH_ENABLED", "false")
    assert get_settings().openai_agent_dispatch_enabled is False

    monkeypatch.setenv("OPENAI_AGENT_DISPATCH_ENABLED", "true")
    assert get_settings().openai_agent_dispatch_enabled is True

    monkeypatch.setenv("OPENAI_AGENT_DISPATCH_ENABLED", "maybe")
    with pytest.raises(ValueError, match="OPENAI_AGENT_DISPATCH_ENABLED"):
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
    assert settings.providers["openai"].api_key == ""
    assert settings.providers["deepseek"].api_key == ""
    assert settings.providers["groq"].api_key == ""
    assert settings.owner_approver_id in rendered



def test_embedded_worker_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv("EMBEDDED_WORKER_ENABLED", raising=False)
    assert get_settings().embedded_worker_enabled is False


@pytest.mark.parametrize("value", ["true", "1", "yes", "false", "0", "no"])
def test_embedded_worker_flag_accepts_explicit_boolean_values(monkeypatch, value):
    monkeypatch.setenv("EMBEDDED_WORKER_ENABLED", value)
    assert get_settings().embedded_worker_enabled is (value in {"true", "1", "yes"})


def test_embedded_worker_flag_rejects_invalid_values(monkeypatch):
    monkeypatch.setenv("EMBEDDED_WORKER_ENABLED", "sometimes")
    with pytest.raises(ValueError, match="EMBEDDED_WORKER_ENABLED"):
        get_settings()



def test_production_requires_strong_api_key_even_when_demo_mode_is_enabled():
    settings = replace(
        get_settings(),
        app_env="production",
        app_api_key="",
        demo_mode=True,
    )
    with pytest.raises(ProductionAuthenticationError, match="APP_API_KEY"):
        validate_production_authentication(settings)


def test_production_accepts_strong_api_key_in_demo_mode():
    settings = replace(
        get_settings(),
        app_env="production",
        app_api_key="production-api-key-" + "k" * 40,
        demo_mode=True,
    )
    validate_production_authentication(settings)


def test_nonproduction_demo_mode_does_not_require_api_key():
    settings = replace(
        get_settings(),
        app_env="development",
        app_api_key="",
        demo_mode=True,
    )
    validate_production_authentication(settings)


@pytest.mark.parametrize(
    "api_key",
    [
        "short",
        "k" * 31,
        "k" * 16 + " " + "k" * 16,
        " " + "k" * 32,
        "k" * 32 + "\n",
        "k" * 16 + "\u0080" + "k" * 16,
        "k" * 16 + "\u009f" + "k" * 16,
        "k" * 16 + "\u200b" + "k" * 16,
        "k" * 16 + "\u202e" + "k" * 16,
    ],
)
def test_production_rejects_short_or_nonprintable_api_keys(api_key):
    settings = replace(
        get_settings(),
        app_env="production",
        app_api_key=api_key,
        demo_mode=True,
    )
    with pytest.raises(ProductionAuthenticationError, match="APP_API_KEY"):
        validate_production_authentication(settings)
