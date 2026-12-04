from __future__ import annotations

import json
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
    observed = {
        "calls": [],
        "environment": None,
        "database": None,
        "ready": None,
        "queue_worker": None,
        "model_checks": [],
        "preflight": None,
    }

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
    def check_model(model, url):
        observed["model_checks"].append((model, url))
        return "a" * 64 if model == "qwen3:4b" else "b" * 64

    monkeypatch.setattr(local_stack_cli, "_check_model_installed", check_model)

    def preflight(root, branch, source_sha, paths):
        observed["preflight"] = (root, branch, source_sha, list(paths))
        return [{"path": paths[0], "size_bytes": 12}]

    monkeypatch.setattr(local_stack_cli, "_preflight_source_scope", preflight)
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
        assert kwargs["shell"] is False
        if "ai_company.worker_service" in command_text:
            assert "--once" in command
            assert "--skip-scheduler-tick" in command
            assert "--task-type" in command
            assert command[command.index("--task-type") + 1] == "agent_run_no_provider"
            assert IMPLEMENTER_TOKEN not in command_text
            assert REVIEWER_TOKEN not in command_text
            assert IMPLEMENTER_TOKEN not in kwargs["env"].values()
            assert REVIEWER_TOKEN not in kwargs["env"].values()
            observed["queue_worker"] = (command_text, kwargs["env"])
            receipt = {
                "event": "worker_service_once_finished",
                "results": [{"status": "succeeded", "error_code": None}],
                "registered_task_types": ["agent_run_no_provider"],
                "state": "stopped",
            }
            return subprocess.CompletedProcess(
                command,
                0,
                stdout=json.dumps(receipt) + "\n",
                stderr="",
            )

        assert "--credential-stdin" in command
        assert IMPLEMENTER_TOKEN not in command_text
        assert REVIEWER_TOKEN not in command_text
        assert kwargs["input"] in {IMPLEMENTER_TOKEN + "\n", REVIEWER_TOKEN + "\n"}
        assert IMPLEMENTER_TOKEN not in kwargs["env"].values()
        assert REVIEWER_TOKEN not in kwargs["env"].values()
        observed["calls"].append((command_text, kwargs["input"], kwargs["env"]))
        index = len(observed["calls"]) - 1
        module = "ai_company.agent_runtime_cli" if index == 0 else "ai_company.agent_review_cli"
        assert module in command_text
        assert "--run-id" in command
        assert command[command.index("--run-id") + 1] == RUN_ID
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
    assert observed["queue_worker"] is not None
    assert observed["preflight"] == (
        tmp_path, "feature/local", SOURCE_SHA, ["README.md"]
    )
    assert "--task-type agent_run_no_provider" in observed["queue_worker"][0]
    assert "Durable goal queue: succeeded (agent_run_no_provider)" in output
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


def test_local_stack_rejects_different_tags_with_same_model_digest_before_side_effects(
    monkeypatch, tmp_path, capsys
):
    process, observed = _patch_runner(monkeypatch, tmp_path)

    def aliased_model_digest(model, url):
        observed["model_checks"].append((model, url))
        return "c" * 64

    monkeypatch.setattr(local_stack_cli, "_check_model_installed", aliased_model_digest)
    result = local_stack_cli.main(
        ["--model", "qwen3:4b", "--semantic-model", "qwen3:latest"]
    )
    output = capsys.readouterr().err

    assert result == 1
    assert "same Ollama model digest" in output
    assert observed["model_checks"] == [
        ("qwen3:4b", "http://127.0.0.1:11434"),
        ("qwen3:latest", "http://127.0.0.1:11434"),
    ]
    assert observed["database"] is None
    assert observed["calls"] == []
    assert process.terminated is False


def test_local_stack_passes_optional_semantic_model_and_validation_evidence_to_reviewer(
    monkeypatch, tmp_path, capsys
):
    process, observed = _patch_runner(monkeypatch, tmp_path)
    validation_run_id = "12345678-1234-4234-8234-123456789abc"

    class MatchingValidationEvidenceVerifier:
        def __init__(self, repository_root):
            assert repository_root == tmp_path

        def verify(self, run_id):
            assert run_id == validation_run_id
            observed["validation_preflight"] = run_id
            return SimpleNamespace(source_branch="feature/local", source_sha=SOURCE_SHA)

    monkeypatch.setattr(
        local_stack_cli,
        "LocalValidationEvidenceVerifier",
        MatchingValidationEvidenceVerifier,
    )

    result = local_stack_cli.main(
        [
            "--model", "qwen3:4b",
            "--semantic-model", "llama3.1:8b",
            "--semantic-timeout-seconds", "240",
            "--validation-run-id", validation_run_id,
        ]
    )

    output = capsys.readouterr().out
    assert result == 0
    assert observed["model_checks"] == [
        ("qwen3:4b", "http://127.0.0.1:11434"),
        ("llama3.1:8b", "http://127.0.0.1:11434"),
    ]
    reviewer_call = observed["calls"][1][0]
    assert "--semantic-model llama3.1:8b" in reviewer_call
    assert "--semantic-timeout-seconds 240.0" in reviewer_call
    assert f"--validation-run-id {validation_run_id}" in reviewer_call
    assert "Semantic review model: llama3.1:8b" in output
    assert "Validation evidence: supplied" in output
    assert observed["validation_preflight"] == validation_run_id
    assert process.terminated


def test_local_stack_rejects_invalid_validation_evidence_before_side_effects(
    monkeypatch, tmp_path, capsys
):
    process, observed = _patch_runner(monkeypatch, tmp_path)
    validation_run_id = "12345678-1234-4234-8234-123456789abc"

    class MissingValidationEvidenceVerifier:
        def __init__(self, _repository_root):
            pass

        def verify(self, _run_id):
            raise local_stack_cli.ValidationEvidenceVerificationError("missing bundle")

    monkeypatch.setattr(
        local_stack_cli,
        "LocalValidationEvidenceVerifier",
        MissingValidationEvidenceVerifier,
    )
    result = local_stack_cli.main(
        ["--model", "qwen3:4b", "--validation-run-id", validation_run_id]
    )
    output = capsys.readouterr().err

    assert result == 1
    assert "locally consistent validation evidence bundle" in output
    assert observed["database"] is None
    assert observed["model_checks"] == []
    assert observed["calls"] == []
    assert process.terminated is False


def test_local_stack_rejects_source_mismatched_validation_evidence_before_side_effects(
    monkeypatch, tmp_path, capsys
):
    process, observed = _patch_runner(monkeypatch, tmp_path)
    validation_run_id = "12345678-1234-4234-8234-123456789abc"

    class MismatchedValidationEvidenceVerifier:
        def __init__(self, _repository_root):
            pass

        def verify(self, _run_id):
            return SimpleNamespace(source_branch="feature/local", source_sha="b" * 40)

    monkeypatch.setattr(
        local_stack_cli,
        "LocalValidationEvidenceVerifier",
        MismatchedValidationEvidenceVerifier,
    )
    result = local_stack_cli.main(
        ["--model", "qwen3:4b", "--validation-run-id", validation_run_id]
    )
    output = capsys.readouterr().err

    assert result == 1
    assert "exact current checkout branch and commit SHA" in output
    assert observed["database"] is None
    assert observed["model_checks"] == []
    assert observed["calls"] == []
    assert process.terminated is False


def test_local_stack_rejects_invalid_reviewer_options_before_side_effects(monkeypatch, capsys):
    def unexpected(*_args, **_kwargs):
        raise AssertionError("Invalid reviewer options must be rejected before any side effect.")

    monkeypatch.setattr(local_stack_cli, "_repository_identity", unexpected)
    monkeypatch.setattr(local_stack_cli, "_check_model_installed", unexpected)
    monkeypatch.setattr(local_stack_cli, "_run_bootstrap", unexpected)
    monkeypatch.setattr(local_stack_cli, "_start_api", unexpected)

    same_model = local_stack_cli.main(
        ["--model", "qwen3:4b", "--semantic-model", "qwen3:4b"]
    )
    same_model_error = capsys.readouterr().err
    assert same_model == 1
    assert "must differ" in same_model_error

    invalid_timeout = local_stack_cli.main(
        ["--model", "qwen3:4b", "--semantic-timeout-seconds", "301"]
    )
    invalid_timeout_error = capsys.readouterr().err
    assert invalid_timeout == 1
    assert "--semantic-timeout-seconds must be between 30 and 300" in invalid_timeout_error

    invalid_validation = local_stack_cli.main(
        ["--model", "qwen3:4b", "--validation-run-id", "../invalid"]
    )
    invalid_validation_error = capsys.readouterr().err
    assert invalid_validation == 1
    assert "canonical UUID" in invalid_validation_error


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
            return {
                "models": [
                    {"name": "qwen3:4b", "digest": "a" * 64},
                    {"name": "llama3.1:8b", "digest": "b" * 64},
                ]
            }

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
    digest = local_stack_cli._check_model_installed("qwen3:4b", "http://127.0.0.1:11434")
    assert digest == "a" * 64
    assert observed["path"] == "/api/tags"
    assert observed["follow_redirects"] is False
    assert observed["trust_env"] is False

    try:
        local_stack_cli._check_model_installed("missing:latest", "http://127.0.0.1:11434")
    except local_stack_cli.LocalStackError as exc:
        assert "not installed" in str(exc)
    else:
        raise AssertionError("An uninstalled model tag must be rejected before bootstrap.")


def test_local_stack_rejects_model_metadata_without_a_valid_digest(monkeypatch):
    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"models": [{"name": "qwen3:4b"}]}

    class FakeClient:
        def __init__(self, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def get(self, _path):
            return FakeResponse()

    monkeypatch.setattr(local_stack_cli.httpx, "Client", FakeClient)
    try:
        local_stack_cli._check_model_installed("qwen3:4b", "http://127.0.0.1:11434")
    except local_stack_cli.LocalStackError as exc:
        assert "no valid content digest" in str(exc)
    else:
        raise AssertionError("A model without a valid digest cannot establish reviewer independence.")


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


def test_local_stack_executes_real_subprocess_flow_against_loopback_ollama_contract(
    monkeypatch, tmp_path, capsys
):
    """Exercise bootstrap -> API -> Ollama HTTP -> artifact -> reviewer -> API shutdown.

    The model endpoint is a local deterministic test server, not a real inference model.
    This test proves the runtime wiring and safety boundary without provider credits,
    secrets, or an external network dependency.
    """
    import hashlib
    import json
    import re
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    model_tag = "local-e2e-test:latest"
    requests_seen = {"tags": 0, "chat": []}
    source_text = (
        "# Local runtime integration fixture\n\n"
        "Product: Bounded Local AI Ecosystem.\n"
        "Purpose: Verify source-bound local inference and independent review.\n"
    )

    class FakeOllamaHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.0"

        def log_message(self, _format, *_args):
            return

        def _send_json(self, status, value):
            encoded = json.dumps(value, separators=(",", ":")).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def do_GET(self):
            if self.path != "/api/tags":
                self._send_json(404, {"error": "not found"})
                return
            requests_seen["tags"] += 1
            self._send_json(
                200,
                {"models": [{"name": model_tag, "model": model_tag, "digest": "d" * 64}]},
            )

        def do_POST(self):
            if self.path != "/api/chat":
                self._send_json(404, {"error": "not found"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
            except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(400, {"error": "invalid request"})
                return
            requests_seen["chat"].append(payload)
            self._send_json(
                200,
                {
                    "model": model_tag,
                    "created_at": "2026-12-03T00:00:00Z",
                    "message": {
                        "role": "assistant",
                        "content": (
                            "The pinned README identifies the Bounded Local AI Ecosystem. "
                            "This is a simulated model response for a local runtime integration test."
                        ),
                    },
                    "done": True,
                    "prompt_eval_count": 73,
                    "eval_count": 31,
                    "done_reason": "stop",
                },
            )

    repository = tmp_path / "source-checkout"
    repository.mkdir()
    subprocess.run(
        ["git", "init", "-b", "main"],
        cwd=repository,
        check=True,
        capture_output=True,
        text=True,
        timeout=20,
    )
    subprocess.run(
        ["git", "config", "user.name", "Local Runtime CI"],
        cwd=repository,
        check=True,
        capture_output=True,
        text=True,
        timeout=10,
    )
    subprocess.run(
        ["git", "config", "user.email", "local-runtime-ci@example.invalid"],
        cwd=repository,
        check=True,
        capture_output=True,
        text=True,
        timeout=10,
    )
    (repository / "README.md").write_text(source_text, encoding="utf-8")
    subprocess.run(
        ["git", "add", "README.md"],
        cwd=repository,
        check=True,
        capture_output=True,
        text=True,
        timeout=10,
    )
    subprocess.run(
        ["git", "commit", "-m", "test: add source-bound local runtime fixture"],
        cwd=repository,
        check=True,
        capture_output=True,
        text=True,
        timeout=20,
    )
    source_sha = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=repository,
        check=True,
        capture_output=True,
        text=True,
        timeout=10,
    ).stdout.strip()
    assert len(source_sha) == 40

    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeOllamaHandler)
    server.daemon_threads = True
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    ollama_url = f"http://127.0.0.1:{server.server_address[1]}"
    api_processes = []
    original_start_api = local_stack_cli._start_api

    def capture_api_process(root, env, port):
        process = original_start_api(root, env, port)
        api_processes.append(process)
        return process

    monkeypatch.setattr(local_stack_cli, "_start_api", capture_api_process)
    monkeypatch.chdir(repository)

    try:
        result = local_stack_cli.main(
            [
                "--model",
                model_tag,
                "--ollama-url",
                ollama_url,
                "--database-path",
                str(tmp_path / "data" / "ecosystem.sqlite3"),
                "--path",
                "README.md",
                "--objective",
                "Assess the source-bound README and identify the smallest safe next step.",
                "--criterion",
                "Identify the product name stated in the pinned README.",
            ]
        )
        captured = capsys.readouterr()
    finally:
        server.shutdown()
        server.server_close()
        server_thread.join(timeout=5)

    assert result == 0, captured.err
    assert "One bounded local AI ecosystem cycle completed." in captured.out
    assert f"Source: main@{source_sha}" in captured.out
    assert f"Ollama model: {model_tag}" in captured.out
    assert "Tasks handed to review: 1" in captured.out
    assert "Reviews recorded: 1" in captured.out
    assert "Approval enabled: False" in captured.out
    assert "Run " in captured.out and ": blocked" in captured.out
    assert "Provider dispatch: disabled" in captured.out
    assert "Generated-code execution: disabled" in captured.out
    assert "Owner completion approval: not granted" in captured.out
    assert "aic_" not in captured.out + captured.err
    assert requests_seen["tags"] == 1
    assert len(api_processes) == 1
    assert api_processes[0].poll() is not None
    assert len(requests_seen["chat"]) == 1

    request = requests_seen["chat"][0]
    assert request["model"] == model_tag
    assert request["stream"] is False
    assert request["tools"] == []
    assert request["options"]["num_predict"] == 512
    assert len(request["messages"]) == 2
    task_packet = json.loads(request["messages"][1]["content"])
    assert task_packet["source_branch"] == "main"
    assert task_packet["source_sha"] == source_sha
    assert len(task_packet["workspace_files"]) == 1
    assert task_packet["workspace_files"][0]["path"] == "README.md"
    assert task_packet["workspace_files"][0]["content"] == source_text

    run_match = re.search(r"(?m)^Run: ([0-9a-f-]{36})$", captured.out)
    assert run_match is not None
    run_id = run_match.group(1)
    artifact_dir = repository / ".agent-artifacts" / run_id
    result_path = artifact_dir / "result.md"
    manifest_path = artifact_dir / "manifest.json"
    assert result_path.is_file()
    assert manifest_path.is_file()
    result_bytes = result_path.read_bytes()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert hashlib.sha256(result_bytes).hexdigest() == manifest["artifacts"][0]["sha256"]
    assert manifest["artifacts"][0]["path"] == "result.md"
    assert manifest["source_sha"] == source_sha
    assert manifest["source_branch"] == "main"
    assert manifest["run_id"] == run_id
    assert "Bounded Local AI Ecosystem" in result_bytes.decode("utf-8")



def test_local_stack_surfaces_only_safe_bootstrap_error_type(monkeypatch, tmp_path):
    secret = "aic_12345678-1234-4234-9234-123456789abc_" + "x" * 43
    monkeypatch.setattr(
        local_stack_cli.subprocess,
        "run",
        lambda *_args, **_kwargs: subprocess.CompletedProcess(
            [],
            1,
            stdout="",
            stderr=(
                "Local bootstrap failed safely (GoalRunPlannerError). "
                "No credential values were printed.\\n"
                + secret
            ),
        ),
    )

    try:
        local_stack_cli._run_bootstrap(
            root=tmp_path,
            env={},
            branch="main",
            source_sha=SOURCE_SHA,
            model="qwen3:1.7b",
            paths=["README.md"],
            objective="Inspect this bounded local source task.",
            criteria=["Use only the pinned source."],
        )
    except local_stack_cli.LocalStackError as exc:
        assert "GoalRunPlannerError" in str(exc)
        assert secret not in str(exc)
    else:
        raise AssertionError("A failed bootstrap must stop the local supervisor.")

def test_repository_identity_ignores_inherited_git_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_DIR", "redirected-repository")
    monkeypatch.setenv("GIT_WORK_TREE", "redirected-worktree")
    monkeypatch.setenv("GIT_OBJECT_DIRECTORY", "redirected-objects")
    outputs = [str(tmp_path), "main", SOURCE_SHA]
    captured_environments = []

    def fake_git(argv, **kwargs):
        assert argv[0] == "git"
        environment = kwargs["env"]
        captured_environments.append(environment)
        return SimpleNamespace(stdout=outputs.pop(0))

    monkeypatch.setattr(local_stack_cli.subprocess, "run", fake_git)

    root, branch, source_sha = local_stack_cli._repository_identity(tmp_path)

    assert root == tmp_path.resolve()
    assert branch == "main"
    assert source_sha == SOURCE_SHA
    assert len(captured_environments) == 3
    for environment in captured_environments:
        assert "GIT_DIR" not in environment
        assert "GIT_WORK_TREE" not in environment
        assert "GIT_OBJECT_DIRECTORY" not in environment
        assert environment["GIT_NO_REPLACE_OBJECTS"] == "1"
        assert environment["GIT_NO_LAZY_FETCH"] == "1"



def test_local_stack_accepts_bounded_line_range_selectors_and_rejects_duplicate_source_paths():
    assert local_stack_cli._validate_paths(
        ["src/module.py#L10-L30", "tests/test_module.py#L1-L40"]
    ) == ["src/module.py#L10-L30", "tests/test_module.py#L1-L40"]

    try:
        local_stack_cli._validate_paths(["src/module.py#L10-L30", "src/module.py#L31-L50"])
    except ValueError as exc:
        assert "unique source file or directory" in str(exc)
    else:
        raise AssertionError("Duplicate source paths with different ranges must be rejected.")


def test_local_stack_source_preflight_fails_before_database_model_or_bootstrap(
    monkeypatch, tmp_path, capsys
):
    process, observed = _patch_runner(monkeypatch, tmp_path)

    def fail_preflight(_root, _branch, _sha, _paths):
        raise local_stack_cli.WorkspaceReaderError("selected source excerpt exceeds the 8 KiB per-file limit.")

    monkeypatch.setattr(local_stack_cli, "_preflight_source_scope", fail_preflight)

    result = local_stack_cli.main([
        "--model", "qwen3:4b",
        "--path", "src/large_module.py#L1-L200",
    ])
    output = capsys.readouterr().err

    assert result == 1
    assert "Source-scope preflight failed safely" in output
    assert "8 KiB per-file limit" in output
    assert observed["database"] is None
    assert observed["model_checks"] == []
    assert observed["calls"] == []
    assert observed["queue_worker"] is None
    assert process.terminated is False
