from __future__ import annotations

import subprocess
from types import SimpleNamespace

from ai_company import local_stack_cli


RUN_ID = "12345678-1234-1234-1234-123456789abc"
SOURCE_SHA = "a" * 40
IMPLEMENTER_TOKEN = "aic_12345678-1234-1234-1234-123456789abc_impl-token"
REVIEWER_TOKEN = "aic_87654321-4321-4321-4321-cba987654321_review-token"


class FakeProcess:
    def __init__(self):
        self.alive = True
        self.terminated = False
        self.killed = False

    def poll(self):
        return None if self.alive else 0

    def terminate(self):
        self.terminated = True
        self.alive = False

    def wait(self, timeout=None):
        return 0

    def kill(self):
        self.killed = True
        self.alive = False


def _bootstrap_output():
    return (
        "Local AI ecosystem bootstrap completed.\n"
        f"Agent run: {RUN_ID}\n"
        f"IMPLEMENTER_CREDENTIAL={IMPLEMENTER_TOKEN}\n"
        f"REVIEWER_CREDENTIAL={REVIEWER_TOKEN}\n"
    )


def _patch_runner(monkeypatch, tmp_path, child_returncodes=(0, 0)):
    process = FakeProcess()
    observed = {"calls": [], "environment": None, "database": None, "ready": None}

    monkeypatch.setattr(
        local_stack_cli,
        "_repository_identity",
        lambda _start: (tmp_path, "feature/local", SOURCE_SHA),
    )
    monkeypatch.setattr(
        local_stack_cli,
        "get_settings",
        lambda: SimpleNamespace(database_path=str(tmp_path / "data" / "ecosystem.sqlite3")),
    )
    monkeypatch.setattr(
        local_stack_cli,
        "ensure_database_directory",
        lambda path: observed.update(database=path),
    )
    monkeypatch.setattr(
        local_stack_cli.importlib.util,
        "find_spec",
        lambda _name: object(),
    )
    monkeypatch.setattr(local_stack_cli, "_check_model_installed", lambda *_args: None)
    monkeypatch.setattr(local_stack_cli, "_select_loopback_port", lambda _requested: 54321)
    monkeypatch.setattr(local_stack_cli, "_run_bootstrap", lambda **_kwargs: _bootstrap_output())
    monkeypatch.setattr(
        local_stack_cli,
        "_start_api",
        lambda _root, env, port: (
            observed.update(environment=dict(env), port=port) or process
        ),
    )
    monkeypatch.setattr(
        local_stack_cli,
        "_wait_for_api_ready",
        lambda process_arg, url, timeout: observed.update(
            ready=(process_arg is process, url, timeout)
        ),
    )

    expected_worker = (
        "Local agent runtime finished.\n"
        "Tasks handed to review: 1\n"
        "Provider dispatch enabled: False\n"
        "Code execution enabled: False\n"
        f"Run {RUN_ID}: awaiting_review\n"
    )
    expected_reviewer = (
        "Independent evidence-gate reviewer finished.\n"
        "Reviews recorded: 1\n"
        "Approval enabled: False\n"
        "Code execution enabled: False\n"
        f"Run {RUN_ID}: blocked\n"
    )

    def fake_run(command, **kwargs):
        command_text = " ".join(command)
        assert "--credential-stdin" in command
        assert IMPLEMENTER_TOKEN not in command_text
        assert REVIEWER_TOKEN not in command_text
        assert kwargs["shell"] is False
        assert kwargs["input"] in {IMPLEMENTER_TOKEN + "\n", REVIEWER_TOKEN + "\n"}
        assert IMPLEMENTER_TOKEN not in kwargs["env"].values()
        assert REVIEWER_TOKEN not in kwargs["env"].values()
        observed["calls"].append((command_text, kwargs["input"], kwargs["env"]))
        index = len(observed["calls"]) - 1
        module = "ai_company.agent_runtime_cli" if index == 0 else "ai_company.agent_review_cli"
        assert module in command_text
        output = expected_worker if index == 0 else expected_reviewer
        return subprocess.CompletedProcess(
            command,
            child_returncodes[index],
            stdout=output + (IMPLEMENTER_TOKEN if index == 0 else REVIEWER_TOKEN),
            stderr="",
        )

    monkeypatch.setattr(local_stack_cli.subprocess, "run", fake_run)
    return process, observed


def test_bootstrap_output_requires_one_run_and_two_distinct_credentials():
    assert local_stack_cli._parse_bootstrap_output(_bootstrap_output()) == (
        RUN_ID,
        IMPLEMENTER_TOKEN,
        REVIEWER_TOKEN,
    )
    try:
        local_stack_cli._parse_bootstrap_output(_bootstrap_output() + f"\nREVIEWER_CREDENTIAL={REVIEWER_TOKEN}\n")
    except local_stack_cli.LocalStackError as exc:
        assert "exactly one run and two credentials" in str(exc)
    else:
        raise AssertionError("Duplicate bootstrap credentials must be rejected.")


def test_local_stack_runs_one_agent_and_one_reviewer_then_stops_api(monkeypatch, tmp_path, capsys):
    process, observed = _patch_runner(monkeypatch, tmp_path)

    result = local_stack_cli.main(["--model", "qwen3:4b"])

    output = capsys.readouterr().out
    assert result == 0
    assert len(observed["calls"]) == 2
    assert observed["port"] == 54321
    assert observed["ready"] == (True, "http://127.0.0.1:54321", 30)
    assert observed["environment"]["HOST"] == "127.0.0.1"
    assert observed["environment"]["DEMO_MODE"] == "true"
    assert observed["environment"]["EMBEDDED_WORKER_ENABLED"] == "false"
    assert observed["environment"]["OPENAI_AGENT_DISPATCH_ENABLED"] == "false"
    assert observed["environment"]["LIVE_PROVIDER_BILLING_LIMITS_CONFIRMED"] == "false"
    assert observed["environment"]["LIVE_DATA_SHARING_REVIEW_CONFIRMED"] == "false"
    assert observed["environment"]["APP_API_KEY"] == ""
    assert observed["environment"]["OWNER_ADMIN_API_KEY"] == ""
    assert observed["environment"]["OWNER_APPROVER_ID"] == ""
    assert "Provider dispatch: disabled" in output
    assert "Generated-code execution: disabled" in output
    assert "Owner completion approval: not granted" in output
    assert "Temporary API: loopback-only and stopped" not in output
    assert "[REDACTED]" in output
    assert IMPLEMENTER_TOKEN not in output
    assert REVIEWER_TOKEN not in output
    assert process.terminated
    assert not process.killed


def test_local_stack_stops_api_and_skips_reviewer_when_implementer_fails(
    monkeypatch, tmp_path, capsys
):
    process, observed = _patch_runner(monkeypatch, tmp_path, child_returncodes=(1, 0))

    result = local_stack_cli.main(["--model", "qwen3:4b"])

    output = capsys.readouterr()
    assert result == 1
    assert len(observed["calls"]) == 1
    assert "did not complete the required review handoff" in output.err
    assert process.terminated
    assert IMPLEMENTER_TOKEN not in output.out + output.err
    assert REVIEWER_TOKEN not in output.out + output.err


def test_local_stack_rejects_remote_ollama_before_bootstrap_or_api(monkeypatch, capsys):
    def unexpected(*_args, **_kwargs):
        raise AssertionError("No local side effect is allowed before URL validation.")

    monkeypatch.setattr(local_stack_cli, "_check_model_installed", unexpected)
    monkeypatch.setattr(local_stack_cli, "_repository_identity", unexpected)
    monkeypatch.setattr(local_stack_cli, "_run_bootstrap", unexpected)
    monkeypatch.setattr(local_stack_cli, "_start_api", unexpected)

    result = local_stack_cli.main([
        "--model",
        "qwen3:4b",
        "--ollama-url",
        "https://example.com",
    ])

    assert result == 1
    assert "loopback" in capsys.readouterr().err.lower()


def test_local_stack_rejects_unsafe_source_paths():
    for value in ("../secret.txt", "/etc/passwd", "C:\\\\Windows\\\\win.ini", "folder/../../secret"):
        try:
            local_stack_cli._validate_paths([value])
        except ValueError as exc:
            assert "repository-relative" in str(exc)
        else:
            raise AssertionError(f"Unsafe source path was accepted: {value}")


def test_local_stack_child_environment_is_minimal_and_forces_demo_mode(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_API_KEY", "existing-app-key-must-not-be-inherited")
    monkeypatch.setenv("OWNER_ADMIN_API_KEY", "existing-owner-key-must-not-be-inherited")
    monkeypatch.setenv("OPENAI_API_KEY", "unrelated-provider-secret")
    monkeypatch.setenv("GITHUB_TOKEN", "unrelated-github-secret")
    monkeypatch.setenv("RAILWAY_TOKEN", "unrelated-hosting-secret")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "unrelated-cloud-secret")
    monkeypatch.setenv("PATH", "/safe/runtime/path")
    monkeypatch.setenv("HOME", "/safe/runtime/home")
    env = local_stack_cli._child_environment(tmp_path / "db.sqlite3", 8765)

    assert env["APP_ENV"] == "development"
    assert env["APP_API_KEY"] == ""
    assert env["OWNER_ADMIN_API_KEY"] == ""
    assert env["OWNER_APPROVER_ID"] == ""
    assert env["HOST"] == "127.0.0.1"
    assert env["PORT"] == "8765"
    assert env["DEMO_MODE"] == "true"
    assert env["EMBEDDED_WORKER_ENABLED"] == "false"
    assert env["OPENAI_AGENT_DISPATCH_ENABLED"] == "false"
    assert env["LIVE_PROVIDER_BILLING_LIMITS_CONFIRMED"] == "false"
    assert env["LIVE_DATA_SHARING_REVIEW_CONFIRMED"] == "false"
    assert env["PATH"] == "/safe/runtime/path"
    assert env["HOME"] == "/safe/runtime/home"
    assert env["PYTHONUTF8"] == "1"
    assert env["PYTHONIOENCODING"] == "utf-8"
    assert env["PYTHON_DOTENV_DISABLED"] == "1"
    for secret_name in (
        "OPENAI_API_KEY",
        "GITHUB_TOKEN",
        "RAILWAY_TOKEN",
        "AWS_SECRET_ACCESS_KEY",
    ):
        assert secret_name not in env
    assert "existing-app-key-must-not-be-inherited" not in env.values()
    assert "existing-owner-key-must-not-be-inherited" not in env.values()
    assert "unrelated-provider-secret" not in env.values()
    assert "unrelated-github-secret" not in env.values()
    assert "unrelated-hosting-secret" not in env.values()
    assert "unrelated-cloud-secret" not in env.values()



def test_local_stack_requires_exact_model_tag_from_loopback_ollama(monkeypatch):
    observed = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"models": [{"name": "qwen3:4b"}, {"name": "llama3.1:8b"}]}

    class FakeClient:
        def __init__(self, **kwargs):
            observed.update(kwargs)

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def get(self, path):
            observed["path"] = path
            return FakeResponse()

    monkeypatch.setattr(local_stack_cli.httpx, "Client", FakeClient)
    local_stack_cli._check_model_installed("qwen3:4b", "http://127.0.0.1:11434")
    assert observed["path"] == "/api/tags"
    assert observed["follow_redirects"] is False
    assert observed["trust_env"] is False

    try:
        local_stack_cli._check_model_installed("missing:latest", "http://127.0.0.1:11434")
    except local_stack_cli.LocalStackError as exc:
        assert "not installed" in str(exc)
    else:
        raise AssertionError("An uninstalled model tag must be rejected before bootstrap.")


def test_local_stack_uses_ephemeral_loopback_port():
    port = local_stack_cli._select_loopback_port(0)
    assert isinstance(port, int)
    assert 1 <= port <= 65535


def test_local_stack_shutdown_kills_api_if_graceful_stop_times_out():
    class HangingProcess(FakeProcess):
        def __init__(self):
            super().__init__()
            self.wait_count = 0

        def wait(self, timeout=None):
            self.wait_count += 1
            if self.wait_count == 1:
                raise subprocess.TimeoutExpired("uvicorn", timeout)
            return 0

    process = HangingProcess()
    local_stack_cli._stop_api(process)
    assert process.terminated
    assert process.killed
    assert not process.alive
    assert process.wait_count == 2


def test_local_stack_api_process_binds_only_loopback_and_has_no_access_log(monkeypatch, tmp_path):
    captured = {}

    def fake_popen(command, **kwargs):
        captured["command"] = command
        captured["kwargs"] = kwargs
        return object()

    monkeypatch.setattr(local_stack_cli.subprocess, "Popen", fake_popen)
    process = local_stack_cli._start_api(tmp_path, {"DEMO_MODE": "true"}, 8765)

    assert process is not None
    command = captured["command"]
    assert command[command.index("--host") + 1] == "127.0.0.1"
    assert command[command.index("--port") + 1] == "8765"
    assert "--no-access-log" in command
    assert captured["kwargs"]["shell"] is False
    assert captured["kwargs"]["stdin"] == subprocess.DEVNULL
    assert captured["kwargs"]["stdout"] == subprocess.DEVNULL
    assert captured["kwargs"]["stderr"] == subprocess.DEVNULL
