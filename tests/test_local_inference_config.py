from __future__ import annotations

import pytest

from ai_company.config import get_settings


def _clear_local_config(monkeypatch):
    for name in (
        "LOCAL_INFERENCE_ENABLED",
        "LOCAL_INFERENCE_MODEL",
        "LOCAL_INFERENCE_TIMEOUT_SECONDS",
        "LOCAL_INFERENCE_MAX_OUTPUT_TOKENS",
        "OWNER_ADMIN_API_KEY",
        "OWNER_APPROVER_ID",
        "HOST",
    ):
        monkeypatch.delenv(name, raising=False)


def test_local_inference_is_disabled_by_default(monkeypatch):
    _clear_local_config(monkeypatch)
    settings = get_settings()
    assert settings.local_inference_enabled is False
    assert settings.local_inference_model == "qwen3:1.7b"
    assert settings.local_inference_max_output_tokens == 256


def test_enabling_local_inference_requires_owner_admin_credentials(monkeypatch):
    _clear_local_config(monkeypatch)
    monkeypatch.setenv("LOCAL_INFERENCE_ENABLED", "true")
    with pytest.raises(ValueError, match="OWNER_ADMIN_API_KEY"):
        get_settings()


def test_enabling_local_inference_requires_loopback_host(monkeypatch):
    _clear_local_config(monkeypatch)
    monkeypatch.setenv("LOCAL_INFERENCE_ENABLED", "true")
    monkeypatch.setenv("OWNER_ADMIN_API_KEY", "x" * 40)
    monkeypatch.setenv("OWNER_APPROVER_ID", "local-owner")
    monkeypatch.setenv("HOST", "0.0.0.0")
    with pytest.raises(ValueError, match="loopback"):
        get_settings()


@pytest.mark.parametrize(
    ("name", "value", "message"),
    [
        ("LOCAL_INFERENCE_MODEL", "qwen3:1.7b:cloud", "allowlist"),
        ("LOCAL_INFERENCE_MODEL", "another-model", "allowlist"),
        ("LOCAL_INFERENCE_TIMEOUT_SECONDS", "181", "between 10 and 180"),
        ("LOCAL_INFERENCE_MAX_OUTPUT_TOKENS", "257", "between 16 and 256"),
        ("LOCAL_INFERENCE_MAX_OUTPUT_TOKENS", "8", "between 16 and 256"),
    ],
)
def test_local_inference_settings_are_bounded(monkeypatch, name, value, message):
    _clear_local_config(monkeypatch)
    monkeypatch.setenv(name, value)
    with pytest.raises(ValueError, match=message):
        get_settings()
