from types import SimpleNamespace

import pytest

from scripts.owner_local_smoke import (
    SmokeCheckError,
    _is_graceful_exit,
    validate_local_settings,
    validate_runtime_status,
)


def settings(**overrides):
    values = {
        "app_env": "development",
        "host": "127.0.0.1",
        "port": 8000,
        "demo_mode": True,
        "embedded_worker_enabled": True,
        "owner_admin_api_key": "owner-secret-" + "x" * 40,
        "owner_approver_id": "local-owner",
        "providers": {
            "openai": SimpleNamespace(api_key="", model=""),
            "deepseek": SimpleNamespace(api_key="", model=""),
            "groq": SimpleNamespace(api_key="", model=""),
        },
        "proposal_sandbox_enabled": False,
        "proposal_sandbox_security_attested": False,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def runtime_status(**overrides):
    payload = {
        "demo_mode": True,
        "embedded_worker": {"enabled": True, "state": "ready", "running": True},
        "worker_observability": {"worker_count": 1},
        "provider_routes": {
            "research": {"credentials_configured": False},
            "executive": {"credentials_configured": False},
        },
        "capabilities": {
            "external_writes_enabled": False,
            "financial_actions_enabled": False,
            "automatic_provider_retries": False,
        },
    }
    payload.update(overrides)
    return payload


def test_local_settings_accept_only_loopback_demo_and_one_worker():
    validate_local_settings(settings())


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"host": "0.0.0.0"}, "127.0.0.1"),
        ({"demo_mode": False}, "DEMO_MODE"),
        ({"embedded_worker_enabled": False}, "EMBEDDED_WORKER_ENABLED"),
        ({"owner_admin_api_key": "short"}, "OWNER_ADMIN_API_KEY"),
        ({"owner_approver_id": ""}, "OWNER_APPROVER_ID"),
        ({"proposal_sandbox_enabled": True}, "sandbox"),
        ({"proposal_sandbox_security_attested": True}, "sandbox"),
    ],
)
def test_local_settings_reject_unsafe_configuration(overrides, message):
    with pytest.raises(SmokeCheckError, match=message):
        validate_local_settings(settings(**overrides))


def test_local_settings_reject_provider_credentials_or_model_ids():
    providers = settings().providers
    providers["openai"] = SimpleNamespace(api_key="must-not-be-present", model="gpt-test")
    with pytest.raises(SmokeCheckError, match="provider API keys"):
        validate_local_settings(settings(providers=providers))


def test_runtime_status_accepts_exactly_one_worker_and_no_external_capabilities():
    summary = validate_runtime_status(runtime_status())
    assert summary["worker_count"] == 1
    assert summary["configured_provider_routes"] == 0
    assert summary["financial_actions_enabled"] is False


@pytest.mark.parametrize(
    ("override", "message"),
    [
        ({"demo_mode": False}, "demo mode"),
        ({"embedded_worker": {"enabled": True, "state": "starting", "running": True}}, "not running"),
        ({"worker_observability": {"worker_count": 2}}, "exactly one"),
        ({"provider_routes": {"research": {"credentials_configured": True}}}, "provider credentials"),
        ({"capabilities": {"external_writes_enabled": True}}, "external or financial"),
    ],
)
def test_runtime_status_rejects_incomplete_or_unsafe_state(override, message):
    with pytest.raises(SmokeCheckError, match=message):
        validate_runtime_status(runtime_status(**override))



@pytest.mark.parametrize(
    ("return_code", "windows", "log_text", "expected"),
    [
        (0, False, "", True),
        (
            3,
            True,
            "Application shutdown complete.\nFinished server process [1234]",
            True,
        ),
        (3, True, "Finished server process [1234]", False),
        (3, True, "Application shutdown complete.", False),
        (
            3,
            False,
            "Application shutdown complete.\nFinished server process [1234]",
            False,
        ),
        (
            1,
            True,
            "Application shutdown complete.\nFinished server process [1234]",
            False,
        ),
    ],
)
def test_graceful_shutdown_exit_interpretation(
    return_code, windows, log_text, expected
):
    assert (
        _is_graceful_exit(return_code, windows=windows, log_text=log_text)
        is expected
    )
