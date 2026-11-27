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



def test_live_model_data_sharing_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv("ALLOW_LIVE_MODEL_DATA_SHARING", raising=False)
    assert get_settings().allow_live_model_data_sharing is False


@pytest.mark.parametrize("value", ["true", "1", "yes"])
def test_live_model_data_sharing_can_be_enabled_explicitly(value, monkeypatch):
    monkeypatch.setenv("ALLOW_LIVE_MODEL_DATA_SHARING", value)
    assert get_settings().allow_live_model_data_sharing is True


@pytest.mark.parametrize("value", ["false", "0", "no"])
def test_live_model_data_sharing_can_be_explicitly_disabled(value, monkeypatch):
    monkeypatch.setenv("ALLOW_LIVE_MODEL_DATA_SHARING", value)
    assert get_settings().allow_live_model_data_sharing is False


def test_invalid_live_model_data_sharing_flag_fails_closed(monkeypatch):
    monkeypatch.setenv("ALLOW_LIVE_MODEL_DATA_SHARING", "tru")
    with pytest.raises(ValueError, match="ALLOW_LIVE_MODEL_DATA_SHARING"):
        get_settings()
