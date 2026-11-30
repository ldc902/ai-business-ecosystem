from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class SmokeCheckError(RuntimeError):
    """The local demo did not meet the owner activation smoke-test contract."""


def validate_local_settings(settings: Any) -> None:
    """Refuse unsafe configuration before binding a local API process."""
    if settings.app_env != "development":
        raise SmokeCheckError("APP_ENV must be development for the local smoke test.")
    if settings.host != "127.0.0.1":
        raise SmokeCheckError("HOST must be 127.0.0.1; do not expose this smoke-test API to a network.")
    if not isinstance(settings.port, int) or not 1 <= settings.port <= 65535:
        raise SmokeCheckError("PORT must be a valid TCP port.")
    if not settings.demo_mode:
        raise SmokeCheckError("DEMO_MODE must be true; live provider mode is not part of this smoke test.")
    if not settings.embedded_worker_enabled:
        raise SmokeCheckError("EMBEDDED_WORKER_ENABLED must be true for the one-worker smoke test.")
    if len(settings.owner_admin_api_key) < 32 or not settings.owner_approver_id:
        raise SmokeCheckError(
            "Configure a unique 32+ character OWNER_ADMIN_API_KEY and OWNER_APPROVER_ID in .env."
        )
    if any(provider.api_key.strip() or provider.model.strip() for provider in settings.providers.values()):
        raise SmokeCheckError("Leave all provider API keys and model IDs blank for this no-provider test.")
    if settings.proposal_sandbox_enabled or settings.proposal_sandbox_security_attested:
        raise SmokeCheckError("Proposal sandbox execution and security attestation must both remain false.")


def validate_runtime_status(payload: dict[str, Any]) -> dict[str, Any]:
    """Check the safe observable facts required for the local demo."""
    if payload.get("demo_mode") is not True:
        raise SmokeCheckError("Runtime status does not confirm demo mode.")
    worker = payload.get("embedded_worker")
    if not isinstance(worker, dict):
        raise SmokeCheckError("Runtime status is missing embedded-worker state.")
    if (
        worker.get("enabled") is not True
        or worker.get("state") != "ready"
        or worker.get("running") is not True
    ):
        raise SmokeCheckError("The embedded worker is not running in the ready state.")
    observability = payload.get("worker_observability")
    if not isinstance(observability, dict) or observability.get("worker_count") != 1:
        raise SmokeCheckError("Runtime status does not report exactly one embedded worker.")
    routes = payload.get("provider_routes")
    if not isinstance(routes, dict) or any(
        not isinstance(route, dict) or route.get("credentials_configured") is not False
        for route in routes.values()
    ):
        raise SmokeCheckError("Runtime status indicates provider credentials are configured.")
    capabilities = payload.get("capabilities")
    if (
        not isinstance(capabilities, dict)
        or capabilities.get("external_writes_enabled") is not False
        or capabilities.get("financial_actions_enabled") is not False
        or capabilities.get("automatic_provider_retries") is not False
    ):
        raise SmokeCheckError("Runtime status reports an unexpected external or financial capability.")
    return {
        "demo_mode": True,
        "worker_enabled": True,
        "worker_state": "ready",
        "worker_count": 1,
        "configured_provider_routes": 0,
        "external_writes_enabled": False,
        "financial_actions_enabled": False,
        "automatic_provider_retries": False,
    }


def _http_get(url: str, *, api_key: str = "", timeout: float = 2.0) -> tuple[int, bytes, str]:
    headers = {"Accept": "application/json, text/html"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    request = Request(url, headers=headers, method="GET")
    try:
        with urlopen(request, timeout=timeout) as response:
            return response.status, response.read(1_000_000), response.headers.get("Content-Type", "")
    except HTTPError as exc:
        return exc.code, exc.read(64_000), exc.headers.get("Content-Type", "")
    except (URLError, TimeoutError, OSError):
        return 0, b"", ""


def _wait_for_ready(base_url: str, process: subprocess.Popen[bytes], settings: Any, timeout: float) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    last_health = 0
    last_ready = 0
    last_runtime = 0
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise SmokeCheckError("The API process exited before readiness was achieved.")
        last_health, health_body, _ = _http_get(f"{base_url}/health")
        if last_health == 200:
            try:
                health = json.loads(health_body.decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                health = {}
            if health.get("status") != "ok" or health.get("environment") != "development":
                raise SmokeCheckError("The /health response did not match the development profile.")
            last_ready, _, _ = _http_get(f"{base_url}/ready")
            if last_ready == 200:
                last_runtime, runtime_body, _ = _http_get(
                    f"{base_url}/v1/runtime/status",
                    api_key=settings.app_api_key,
                )
                if last_runtime == 200:
                    try:
                        runtime = json.loads(runtime_body.decode("utf-8"))
                    except (UnicodeDecodeError, ValueError):
                        raise SmokeCheckError("The runtime status response was not valid JSON.") from None
                    return validate_runtime_status(runtime)
        time.sleep(0.4)
    raise SmokeCheckError(
        "Timed out waiting for local readiness "
        f"(health={last_health}, ready={last_ready}, runtime_status={last_runtime})."
    )


def _is_graceful_exit(
    return_code: int | None,
    *,
    windows: bool,
    log_text: str = "",
) -> bool:
    """Recognize normal exit, or Uvicorn's clean Windows SIGBREAK exit.

    Uvicorn restores and re-raises captured signals after completing its ASGI
    lifespan shutdown. On Windows this may produce exit code 3 for CTRL_BREAK.
    Accept that status only when both final shutdown log markers are present.
    """
    if return_code == 0:
        return True
    return (
        windows
        and return_code == 3
        and "Application shutdown complete." in log_text
        and "Finished server process" in log_text
    )


def _stop_process(
    process: subprocess.Popen[bytes],
    *,
    log_path: Path,
) -> tuple[bool, int | None]:
    if process.poll() is not None:
        return False, process.returncode
    try:
        if os.name == "nt":
            process.send_signal(signal.CTRL_BREAK_EVENT)
        else:
            os.killpg(process.pid, signal.SIGINT)
        return_code = process.wait(timeout=15)
        log_text = ""
        if os.name == "nt" and return_code == 3:
            try:
                log_text = log_path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                pass
        graceful = _is_graceful_exit(
            return_code,
            windows=os.name == "nt",
            log_text=log_text,
        )
        return graceful, return_code
    except (OSError, subprocess.TimeoutExpired, AttributeError):
        try:
            process.terminate()
            return_code = process.wait(timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            process.kill()
            return_code = process.wait(timeout=5)
        return False, return_code


def _tail(path: Path, limit: int = 35) -> list[str]:
    try:
        return path.read_text(encoding="utf-8", errors="replace").splitlines()[-limit:]
    except OSError:
        return []


def run_smoke(startup_timeout: float = 45.0) -> dict[str, Any]:
    from ai_company.config import get_settings

    repository_root = Path(__file__).resolve().parents[1]
    if not (repository_root / "pyproject.toml").is_file():
        raise SmokeCheckError("Run this script from a complete repository checkout.")
    settings = get_settings()
    validate_local_settings(settings)

    base_url = f"http://127.0.0.1:{settings.port}"
    log_fd, log_name = tempfile.mkstemp(prefix="ai-ecosystem-mvp01b-", suffix=".log")
    os.close(log_fd)
    log_path = Path(log_name)
    log_stream = log_path.open("w", encoding="utf-8", errors="replace")
    environment = os.environ.copy()
    source_path = str(repository_root / "src")
    existing_pythonpath = environment.get("PYTHONPATH", "")
    environment["PYTHONPATH"] = (
        source_path if not existing_pythonpath else source_path + os.pathsep + existing_pythonpath
    )
    process: subprocess.Popen[bytes] | None = None
    checks: dict[str, Any] = {}
    shutdown_graceful = False
    shutdown_exit_code: int | None = None
    failure: str | None = None

    try:
        popen_options: dict[str, Any] = {}
        if os.name == "nt":
            popen_options["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            popen_options["start_new_session"] = True
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "ai_company.api:app",
                "--host",
                settings.host,
                "--port",
                str(settings.port),
                "--log-level",
                "info",
            ],
            cwd=repository_root,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=log_stream,
            stderr=subprocess.STDOUT,
            **popen_options,
        )
        checks["runtime"] = _wait_for_ready(base_url, process, settings, startup_timeout)
        console_status, _, console_content_type = _http_get(f"{base_url}/console")
        if console_status != 200 or "text/html" not in console_content_type.lower():
            raise SmokeCheckError("The /console route did not return an HTML page.")
        checks["console"] = {"status_code": 200, "content_type": console_content_type.split(";", 1)[0]}
        docs_status, _, _ = _http_get(f"{base_url}/docs")
        if docs_status != 200:
            raise SmokeCheckError("The FastAPI /docs route did not return HTTP 200.")
        checks["api_docs"] = {"status_code": 200}
    except Exception as exc:
        failure = str(exc)
    finally:
        if process is not None:
            shutdown_graceful, shutdown_exit_code = _stop_process(process, log_path=log_path)
        log_stream.close()

    log_tail = _tail(log_path)
    shutdown_ok = process is not None and shutdown_graceful
    succeeded = failure is None and shutdown_ok
    report = {
        "result": "passed" if succeeded else "failed",
        "checks": checks,
        "shutdown": {
            "graceful": shutdown_graceful,
            "exit_code": shutdown_exit_code,
            "exit_code_interpretation": (
                "uvicorn_sigbreak_reraised_after_clean_shutdown"
                if os.name == "nt" and shutdown_graceful and shutdown_exit_code == 3
                else "normal_exit" if shutdown_graceful else "not_gracefully_verified"
            ),
        },
        "failure": failure,
        "server_log_tail": [] if succeeded else log_tail,
        "server_log_path": str(log_path),
        "provider_calls_enabled": False,
        "portfolio_seed_applied": False,
        "proposal_sandbox_execution_enabled": False,
    }
    return report


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Start, verify, and gracefully stop the single-process local demo."
    )
    parser.add_argument(
        "--startup-timeout",
        type=float,
        default=45.0,
        help="Maximum seconds to wait for the API and embedded worker (default: 45).",
    )
    args = parser.parse_args()
    if not 10 <= args.startup_timeout <= 180:
        parser.error("--startup-timeout must be between 10 and 180 seconds.")
    try:
        report = run_smoke(args.startup_timeout)
    except Exception as exc:
        report = {
            "result": "failed",
            "failure": str(exc),
            "provider_calls_enabled": False,
            "portfolio_seed_applied": False,
            "proposal_sandbox_execution_enabled": False,
        }
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["result"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
