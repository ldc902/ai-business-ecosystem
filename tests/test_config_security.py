import json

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



def test_provider_spend_project_id_is_server_configured_and_validated(monkeypatch):
    monkeypatch.delenv("PROVIDER_SPEND_PROJECT_ID", raising=False)
    settings = get_settings()
    assert settings.provider_spend_project_id == "ai-business-ecosystem"

    monkeypatch.setenv("PROVIDER_SPEND_PROJECT_ID", "CSV Project")
    with pytest.raises(ValueError, match="PROVIDER_SPEND_PROJECT_ID"):
        get_settings()

    monkeypatch.setenv("PROVIDER_SPEND_PROJECT_ID", "customer-project-1")
    assert get_settings().provider_spend_project_id == "customer-project-1"


def test_development_role_provider_routes_default_to_openai_and_validate(monkeypatch):
    route_env = {
        "DEVELOPMENT_ARCHITECT_PROVIDER": "architect",
        "DEVELOPMENT_IMPLEMENTER_PROVIDER": "implementer",
        "DEVELOPMENT_TEST_ENGINEER_PROVIDER": "test_engineer",
        "DEVELOPMENT_REVIEWER_PROVIDER": "reviewer",
    }
    for name in route_env:
        monkeypatch.delenv(name, raising=False)

    settings = get_settings()
    assert settings.development_role_provider == {
        "architect": "openai",
        "implementer": "openai",
        "test_engineer": "openai",
        "reviewer": "openai",
    }

    monkeypatch.setenv("DEVELOPMENT_ARCHITECT_PROVIDER", " DeepSeek ")
    monkeypatch.setenv("DEVELOPMENT_IMPLEMENTER_PROVIDER", "openai")
    monkeypatch.setenv("DEVELOPMENT_TEST_ENGINEER_PROVIDER", "groq")
    monkeypatch.setenv("DEVELOPMENT_REVIEWER_PROVIDER", "deepseek")
    settings = get_settings()
    assert settings.development_role_provider == {
        "architect": "deepseek",
        "implementer": "openai",
        "test_engineer": "groq",
        "reviewer": "deepseek",
    }

    monkeypatch.setenv("DEVELOPMENT_REVIEWER_PROVIDER", "meta")
    with pytest.raises(ValueError, match="Unknown provider.*development role routing"):
        get_settings()


def test_openai_aggregate_reads_are_disabled_by_default(monkeypatch):
    monkeypatch.delenv("OPENAI_AGGREGATE_READS_ENABLED", raising=False)
    monkeypatch.delenv("OPENAI_ADMIN_API_KEY", raising=False)
    settings = get_settings()
    assert settings.openai_aggregate_reads_enabled is False
    assert settings.openai_admin_api_key == ""


def test_openai_admin_key_is_not_exposed_in_settings_repr_when_disabled(monkeypatch):
    admin_key = "sk-admin-test-secret-" + "z" * 48
    monkeypatch.setenv("OPENAI_ADMIN_API_KEY", admin_key)
    monkeypatch.setenv("OPENAI_AGGREGATE_READS_ENABLED", "false")
    settings = get_settings()
    assert settings.openai_aggregate_reads_enabled is False
    assert admin_key not in repr(settings)


def test_openai_aggregate_read_opt_in_requires_a_strong_admin_key(monkeypatch):
    monkeypatch.setenv("OPENAI_AGGREGATE_READS_ENABLED", "true")
    monkeypatch.setenv("OPENAI_ADMIN_API_KEY", "short")
    monkeypatch.setenv("OWNER_ADMIN_API_KEY", "o" * 48)
    monkeypatch.setenv("OWNER_APPROVER_ID", "primary-owner")
    with pytest.raises(ValueError, match="OPENAI_ADMIN_API_KEY.*32"):
        get_settings()


def test_openai_aggregate_read_opt_in_requires_owner_control_plane(monkeypatch):
    monkeypatch.setenv("OPENAI_AGGREGATE_READS_ENABLED", "true")
    monkeypatch.setenv("OPENAI_ADMIN_API_KEY", "sk-admin-test-secret-" + "z" * 48)
    monkeypatch.delenv("OWNER_ADMIN_API_KEY", raising=False)
    monkeypatch.delenv("OWNER_APPROVER_ID", raising=False)
    with pytest.raises(ValueError, match="requires OWNER_ADMIN_API_KEY"):
        get_settings()


def test_openai_aggregate_read_opt_in_accepts_separate_admin_key_and_owner_controls(monkeypatch):
    admin_key = "sk-admin-test-secret-" + "z" * 48
    owner_key = "owner-control-secret-" + "o" * 48
    monkeypatch.setenv("OPENAI_AGGREGATE_READS_ENABLED", "true")
    monkeypatch.setenv("OPENAI_ADMIN_API_KEY", admin_key)
    monkeypatch.setenv("OWNER_ADMIN_API_KEY", owner_key)
    monkeypatch.setenv("OWNER_APPROVER_ID", "primary-owner")

    settings = get_settings()

    assert settings.openai_aggregate_reads_enabled is True
    assert settings.openai_admin_api_key == admin_key
    assert admin_key not in repr(settings)
    assert owner_key not in repr(settings)


def test_proposal_checkout_map_is_empty_by_default(monkeypatch):
    monkeypatch.delenv("PROPOSAL_REPOSITORY_CHECKOUTS_JSON", raising=False)
    assert get_settings().proposal_repository_checkouts == {}


def test_proposal_checkout_map_accepts_only_trusted_absolute_https_checkouts(monkeypatch, tmp_path):
    checkout = tmp_path / "repo"
    checkout.mkdir()
    repository_url = "https://github.com/example/review-product"
    monkeypatch.setenv(
        "PROPOSAL_REPOSITORY_CHECKOUTS_JSON",
        json.dumps({repository_url: str(checkout)}),
    )
    assert get_settings().proposal_repository_checkouts == {repository_url: str(checkout.resolve())}

    monkeypatch.setenv("PROPOSAL_REPOSITORY_CHECKOUTS_JSON", "not-json")
    with pytest.raises(ValueError, match="valid JSON"):
        get_settings()

    monkeypatch.setenv(
        "PROPOSAL_REPOSITORY_CHECKOUTS_JSON",
        json.dumps({"http://github.com/example/repo": str(checkout)}),
    )
    with pytest.raises(ValueError, match="public HTTPS"):
        get_settings()

    monkeypatch.setenv(
        "PROPOSAL_REPOSITORY_CHECKOUTS_JSON",
        json.dumps({repository_url: "relative/repo"}),
    )
    with pytest.raises(ValueError, match="absolute directories"):
        get_settings()
