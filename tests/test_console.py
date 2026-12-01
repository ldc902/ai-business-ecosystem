from pathlib import Path

from fastapi.testclient import TestClient

from ai_company import api


def test_console_shell_is_available_without_exposing_api_secrets(monkeypatch):
    from dataclasses import replace

    secret = "console-api-secret-that-must-not-be-rendered"
    monkeypatch.setattr(
        api,
        "settings",
        replace(api.settings, app_env="production", app_api_key=secret),
    )

    with TestClient(api.app) as client:
        response = client.get("/console")

    assert response.status_code == 200
    assert "AI Business Ecosystem" in response.text
    assert secret not in response.text
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert "default-src 'none'" in response.headers["content-security-policy"]
    assert "connect-src 'self'" in response.headers["content-security-policy"]


def test_console_assets_are_served_from_the_same_origin():
    with TestClient(api.app) as client:
        page = client.get("/console/")
        script = client.get("/console/assets/console.js")
        styles = client.get("/console/assets/console.css")

    assert page.status_code == 200
    assert script.status_code == 200
    assert styles.status_code == 200
    assert "/console/assets/console.js" in page.text
    assert "/console/assets/console.css" in page.text
    assert 'id="heartbeat-value"' in page.text
    assert 'id="scheduler-value"' in page.text
    assert 'id="completed-value"' in page.text
    assert 'id="scheduled-value"' in page.text
    assert 'id="errors-value"' in page.text
    assert 'id="worker-backoff-value"' in page.text
    assert 'id="scheduler-backoff-value"' in page.text
    assert "worker_backoff_seconds" in script.text
    assert "scheduler_backoff_seconds" in script.text
    assert "worker_observability" in script.text
    assert 'id="owner-admin-key"' in page.text
    assert 'id="owner-connect-form"' in page.text
    assert "state.ownerAdminKey" in script.text
    assert "function ownerApiRequest" in script.text
    assert '/v1/owner/goals' in script.text
    assert '/goal-status ' in script.text
    assert '/goal-events ' in script.text
    assert '"/v1/owner/providers/readiness"' in script.text
    assert '"/providers — inspect configured provider adapters' in script.text
    assert '"/messages — inspect owner-recorded typed agent message envelopes' in script.text
    assert '"/v1/owner/agent-messages?limit=50"' in script.text
    assert "The key exists only in page memory" in script.text
    assert '/v1/runtime/status' in script.text
    assert "localStorage" not in script.text
    assert "sessionStorage" not in script.text
    assert "innerHTML" not in script.text
    assert "https://" not in script.text
    assert "http://" not in script.text


def test_console_assets_are_included_in_the_installed_python_package():
    static_dir = Path(api.__file__).resolve().parent / "static"
    assert (static_dir / "console.html").is_file()
    assert (static_dir / "console.js").is_file()
    assert (static_dir / "console.css").is_file()


def test_console_does_not_bypass_production_api_authentication(monkeypatch):
    from dataclasses import replace

    monkeypatch.setattr(
        api,
        "settings",
        replace(api.settings, app_env="production", app_api_key="console-api-secret"),
    )
    with TestClient(api.app) as client:
        page = client.get("/console")
        status = client.get("/v1/runtime/status")

    assert page.status_code == 200
    assert status.status_code == 401



def test_console_owner_commands_use_a_separate_in_memory_credential():
    from pathlib import Path

    static_dir = Path(api.__file__).resolve().parent / "static"
    page = (static_dir / "console.html").read_text(encoding="utf-8")
    script = (static_dir / "console.js").read_text(encoding="utf-8")

    assert 'id="owner-admin-key" type="password" autocomplete="off"' in page
    assert 'id="owner-connect-form"' in page
    assert 'id="owner-lock-button"' in page
    assert 'id="owner-goal-list"' in page
    assert 'const state = { apiKey: "", ownerAdminKey: "", runtime: null, connected: false };' in script
    owner_request = script.split("async function ownerApiRequest", 1)[1].split("function addMessage", 1)[0]
    assert 'Authorization: "Bearer " + key' in owner_request
    normal_auth = script.split("function authHeaders", 1)[1].split("async function apiRequest", 1)[0]
    assert "state.apiKey" in normal_auth
    assert "state.ownerAdminKey" not in normal_auth
    assert '"/v1/owner/goals"' in script
    assert '"/v1/owner/goals?limit=50"' in script
    assert '"/goal-status "' in script
    assert '"/goal-events "' in script
    assert "function lockOwnerAccess()" in script
    assert "state.ownerAdminKey = \"\";" in script
    assert "elements.ownerAdminKey.value = \"\";" in script
    assert "localStorage" not in script
    assert "sessionStorage" not in script
    assert "innerHTML" not in script
