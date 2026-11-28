from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from ai_company import api
from ai_company.config import LiveModeConfigurationError, get_settings
from ai_company.worker_service import WorkerService
import ai_company.worker_service as worker_module


def test_api_lifespan_fails_before_live_mode_without_guardrails(monkeypatch):
    monkeypatch.setattr(
        api,
        "settings",
        replace(api.settings, demo_mode=False, app_api_key=""),
    )

    with pytest.raises(LiveModeConfigurationError) as captured:
        with TestClient(api.app):
            pass

    assert "strong_app_api_key_required" in captured.value.checks
    assert "provider_billing_limits_operator_confirmation_required" in captured.value.checks


def test_standalone_worker_fails_before_creating_queue_when_live_mode_is_unready(
    monkeypatch,
    tmp_path,
):
    base = get_settings()
    monkeypatch.setattr(
        worker_module,
        "get_settings",
        lambda: replace(base, demo_mode=False, app_api_key=""),
    )
    database = tmp_path / "must-not-open.sqlite3"

    with pytest.raises(LiveModeConfigurationError):
        WorkerService(str(database))

    assert not database.exists()
