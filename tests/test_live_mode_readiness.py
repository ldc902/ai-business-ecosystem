from dataclasses import replace

import pytest

from ai_company.config import (
    LiveModeConfigurationError,
    ProviderConfig,
    get_settings,
    validate_live_mode_readiness,
)


def _valid_live_settings():
    base = get_settings()
    providers = {
        name: ProviderConfig(
            name=name,
            base_url=provider.base_url,
            api_key=f"{name}-live-test-secret-" + "x" * 40,
            model=f"{name}-test-model",
        )
        for name, provider in base.providers.items()
    }
    return replace(
        base,
        app_api_key="strong-application-test-key-" + "a" * 40,
        demo_mode=False,
        providers=providers,
        role_provider={
            "research": "deepseek",
            "strategy": "deepseek",
            "critic": "groq",
            "executive": "openai",
        },
        live_provider_billing_limits_confirmed=True,
        live_data_sharing_review_confirmed=True,
    )


def test_demo_mode_does_not_require_live_provider_configuration():
    settings = get_settings()
    readiness = validate_live_mode_readiness(settings)

    assert readiness["mode"] == "demo"
    assert readiness["ready"] is True
    assert readiness["checks"]["required_provider_routes"] == "not_contacted"
    assert readiness["checks"]["api_authentication"] == "not_required_in_demo_mode"


def test_production_demo_worker_readiness_does_not_require_http_api_key():
    # Standalone workers use provider readiness but do not expose FastAPI routes.
    settings = replace(
        get_settings(),
        app_env="production",
        app_api_key="",
        demo_mode=True,
    )
    readiness = validate_live_mode_readiness(settings)
    assert readiness["mode"] == "demo"
    assert readiness["ready"] is True


def test_live_mode_requires_strong_api_key_and_provider_operator_attestations():
    settings = replace(get_settings(), demo_mode=False)

    with pytest.raises(LiveModeConfigurationError) as captured:
        validate_live_mode_readiness(settings)

    checks = " ".join(captured.value.checks)
    assert "strong_app_api_key_required" in checks
    assert "required_provider_routes_missing" in checks
    assert "provider_billing_limits_operator_confirmation_required" in checks
    assert "data_sharing_and_retention_review_confirmation_required" in checks
    assert "provider-secret" not in checks


def test_live_mode_remains_disabled_until_governed_provider_dispatch_is_integrated():
    with pytest.raises(LiveModeConfigurationError) as captured:
        validate_live_mode_readiness(_valid_live_settings())

    assert "governed_provider_dispatch_runtime_not_integrated" in captured.value.checks


def test_live_mode_rejects_missing_required_role_provider():
    settings = _valid_live_settings()
    providers = dict(settings.providers)
    providers["groq"] = replace(providers["groq"], api_key="", model="")
    with pytest.raises(LiveModeConfigurationError) as captured:
        validate_live_mode_readiness(replace(settings, providers=providers))

    assert any(item.startswith("required_provider_routes_missing:") for item in captured.value.checks)


def test_live_mode_requires_two_distinct_configured_provider_routes():
    settings = _valid_live_settings()
    routes = {role: "deepseek" for role in settings.role_provider}
    with pytest.raises(LiveModeConfigurationError) as captured:
        validate_live_mode_readiness(replace(settings, role_provider=routes))

    assert "at_least_two_configured_providers_required" in captured.value.checks


def test_live_mode_requires_provider_billing_confirmation():
    settings = replace(
        _valid_live_settings(),
        live_provider_billing_limits_confirmed=False,
    )
    with pytest.raises(LiveModeConfigurationError) as captured:
        validate_live_mode_readiness(settings)

    assert "provider_billing_limits_operator_confirmation_required" in captured.value.checks


def test_live_mode_requires_data_sharing_review_confirmation():
    settings = replace(
        _valid_live_settings(),
        live_data_sharing_review_confirmed=False,
    )
    with pytest.raises(LiveModeConfigurationError) as captured:
        validate_live_mode_readiness(settings)

    assert "data_sharing_and_retention_review_confirmation_required" in captured.value.checks


def test_live_mode_rejects_short_or_nonprintable_api_keys():
    settings = _valid_live_settings()
    with pytest.raises(LiveModeConfigurationError) as short:
        validate_live_mode_readiness(replace(settings, app_api_key="short"))
    assert "strong_app_api_key_required" in short.value.checks

    with pytest.raises(LiveModeConfigurationError) as control:
        validate_live_mode_readiness(replace(settings, app_api_key=("a" * 31) + "\n"))
    assert "strong_app_api_key_required" in control.value.checks

    for invalid_char in ("\u0080", "\u200b", "\u202e"):
        with pytest.raises(LiveModeConfigurationError) as nonprintable:
            validate_live_mode_readiness(
                replace(settings, app_api_key=("a" * 16) + invalid_char + ("a" * 16))
            )
        assert "strong_app_api_key_required" in nonprintable.value.checks


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("LIVE_PROVIDER_BILLING_LIMITS_CONFIRMED", "true"),
        ("LIVE_PROVIDER_BILLING_LIMITS_CONFIRMED", "false"),
        ("LIVE_DATA_SHARING_REVIEW_CONFIRMED", "yes"),
        ("LIVE_DATA_SHARING_REVIEW_CONFIRMED", "no"),
    ],
)
def test_live_attestation_flags_are_strict_booleans(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    settings = get_settings()
    expected = value in {"true", "yes"}
    if name == "LIVE_PROVIDER_BILLING_LIMITS_CONFIRMED":
        assert settings.live_provider_billing_limits_confirmed is expected
    else:
        assert settings.live_data_sharing_review_confirmed is expected


@pytest.mark.parametrize(
    "name",
    [
        "LIVE_PROVIDER_BILLING_LIMITS_CONFIRMED",
        "LIVE_DATA_SHARING_REVIEW_CONFIRMED",
    ],
)
def test_live_attestation_flags_reject_unknown_values(monkeypatch, name):
    monkeypatch.setenv(name, "maybe")
    with pytest.raises(ValueError, match=name):
        get_settings()
