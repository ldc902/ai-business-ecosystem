from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any
from uuid import UUID

import httpx

from .agent_runtime_cli import _validate_loopback_url
from .bounded_git import isolated_git_environment
from .config import ensure_database_directory, get_settings
from .validation_evidence_verifier import (
    LocalValidationEvidenceVerifier,
    ValidationEvidenceVerificationError,
)
from .workspace_reader import GitWorkspaceReader, WorkspaceReaderError


_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_RUN_ID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
)
_MAX_CREDENTIAL_LENGTH = 128


class LocalStackError(RuntimeError):
    """A bounded local stack preflight, startup, execution or cleanup failed safely."""


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ai-ecosystem-local-run",
        description=(
            "Run one source-bound local Ollama task, hand it to the independent reviewer, "
            "and stop the temporary loopback API. Cloud dispatch and code execution stay disabled."
        ),
    )
    parser.add_argument("--model", required=True, help="Exact Ollama model tag already installed locally.")
    parser.add_argument(
        "--ollama-url",
        default="http://127.0.0.1:11434",
        help="Loopback Ollama URL only (default: http://127.0.0.1:11434).",
    )
    parser.add_argument(
        "--semantic-model",
        help="Optional distinct installed Ollama model for advisory per-criterion semantic review.",
    )
    parser.add_argument(
        "--semantic-timeout-seconds",
        type=float,
        default=180.0,
        help="Bounded semantic reviewer request timeout (30-300 seconds; default: 180).",
    )
    parser.add_argument(
        "--validation-run-id",
        help="Optional UUID from ai-ecosystem-validation-evidence for exact-source supplementary test evidence.",
    )
    parser.add_argument(
        "--database-path",
        help="Local SQLite path (defaults to DATABASE_PATH or ./data/ai_company.sqlite3).",
    )
    parser.add_argument("--api-port", type=int, default=0, help="Loopback API port; 0 selects a free port.")
    parser.add_argument("--api-ready-timeout-seconds", type=int, default=30)
    parser.add_argument("--task-timeout-seconds", type=int, default=600)
    parser.add_argument(
        "--path",
        action="append",
        dest="paths",
        help="Source path or bounded line selector path#Lfirst-Llast; repeat to add paths (default: README.md).",
    )
    parser.add_argument(
        "--criterion",
        action="append",
        dest="criteria",
        help="Acceptance criterion for the one bounded task; repeat to add criteria.",
    )
    parser.add_argument(
        "--objective",
        default=(
            "Assess the operational readiness of this source revision and produce a concise, "
            "evidence-aware plan for the smallest safe next implementation step."
        ),
    )
    return parser


def _repository_identity(start: Path) -> tuple[Path, str, str]:
    environment = isolated_git_environment()
    try:
        top = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=start,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
            check=True,
            shell=False,
            env=environment,
        ).stdout.strip()
        root = Path(top).resolve(strict=True)
        branch = subprocess.run(
            ["git", "symbolic-ref", "--quiet", "--short", "HEAD"],
            cwd=root,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
            check=True,
            shell=False,
            env=environment,
        ).stdout.strip()
        sha = subprocess.run(
            ["git", "rev-parse", "--verify", "HEAD^{commit}"],
            cwd=root,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
            check=True,
            shell=False,
            env=environment,
        ).stdout.strip().lower()
    except (OSError, subprocess.SubprocessError):
        raise LocalStackError(
            "Run this command from a valid Git checkout with an attached branch."
        ) from None
    if not branch or not _SHA_RE.fullmatch(sha):
        raise LocalStackError("A named Git branch and full commit SHA are required.")
    return root, branch, sha


def _validate_paths(paths: list[str] | None) -> list[str]:
    values = paths or ["README.md"]
    if not 1 <= len(values) <= 10:
        raise ValueError("Supply between 1 and 10 --path values.")
    clean: list[str] = []
    underlying_paths: set[str] = set()
    for value in values:
        normalized = value.replace("\\", "/") if isinstance(value, str) else ""
        try:
            relative_path, _line_start, _line_end = GitWorkspaceReader.parse_source_selector(
                normalized
            )
        except WorkspaceReaderError:
            raise ValueError(
                "Every --path must be a safe repository-relative path or bounded line selector."
            ) from None
        path = PurePosixPath(relative_path)
        windows_path = PureWindowsPath(relative_path)
        if (
            not normalized
            or len(normalized) > 240
            or relative_path.startswith("/")
            or any(part in {"", ".", ".."} for part in relative_path.split("/"))
            or path.is_absolute()
            or windows_path.is_absolute()
            or bool(windows_path.drive)
            or any(ord(char) < 32 or ord(char) == 127 for char in relative_path)
        ):
            raise ValueError("Every --path must be a safe repository-relative path or bounded line selector.")
        if relative_path in underlying_paths:
            raise ValueError("Each --path must identify a unique source file or directory.")
        underlying_paths.add(relative_path)
        clean.append(normalized)
    return clean


def _preflight_source_scope(
    root: Path,
    branch: str,
    source_sha: str,
    paths: list[str],
) -> list[dict[str, str | int]]:
    """Read and validate the exact source scope before creating any durable run."""
    return GitWorkspaceReader(root).read(
        source_branch=branch,
        source_sha=source_sha,
        path_allowlist=paths,
    )


def _check_model_installed(model: str, ollama_url: str) -> str:
    if (
        not isinstance(model, str)
        or not model
        or len(model) > 128
        or any(char.isspace() or ord(char) < 33 or ord(char) == 127 for char in model)
    ):
        raise ValueError("--model must be one exact, non-empty Ollama model tag.")
    try:
        with httpx.Client(
            base_url=ollama_url,
            timeout=httpx.Timeout(5.0, connect=2.0),
            follow_redirects=False,
            trust_env=False,
        ) as client:
            response = client.get("/api/tags")
            response.raise_for_status()
            payload = response.json()
    except (httpx.HTTPError, ValueError):
        raise LocalStackError(
            "The loopback Ollama service did not return a valid model list. Start Ollama and retry."
        ) from None
    models = payload.get("models") if isinstance(payload, dict) else None
    if not isinstance(models, list):
        raise LocalStackError("The loopback Ollama model list has an invalid response shape.")
    for item in models:
        if not isinstance(item, dict):
            continue
        names = {
            value
            for value in (item.get("name"), item.get("model"))
            if isinstance(value, str)
        }
        if model not in names:
            continue
        digest = item.get("digest")
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise LocalStackError(
                f"Required Ollama model '{model}' has no valid content digest; independence cannot be verified."
            )
        return digest
    raise LocalStackError(
        f"Required Ollama model '{model}' is not installed. Check ollama list before retrying."
    )


def _select_loopback_port(requested: int) -> int:
    if isinstance(requested, bool) or not isinstance(requested, int) or not 0 <= requested <= 65535:
        raise ValueError("--api-port must be between 0 and 65535.")
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(("127.0.0.1", requested))
            return int(sock.getsockname()[1])
    except OSError:
        raise LocalStackError("The requested local API port is already in use or unavailable.") from None


_CHILD_ENV_ALLOWLIST = (
    "PATH",
    "SYSTEMROOT",
    "WINDIR",
    "TEMP",
    "TMP",
    "HOME",
    "USERPROFILE",
    "HOMEDRIVE",
    "HOMEPATH",
    "APPDATA",
    "LOCALAPPDATA",
    "PROGRAMDATA",
)


def _child_environment(database_path: Path, port: int) -> dict[str, str]:
    # Do not pass arbitrary host environment values (including unrelated credentials)
    # into the temporary API/agent child processes.
    env = {name: os.environ[name] for name in _CHILD_ENV_ALLOWLIST if name in os.environ}
    env.update(
        {
            "APP_ENV": "development",
            "APP_API_KEY": "",
            "OWNER_ADMIN_API_KEY": "",
            "OWNER_APPROVER_ID": "",
            "HOST": "127.0.0.1",
            "PORT": str(port),
            "DATABASE_PATH": str(database_path),
            "DEMO_MODE": "true",
            "EMBEDDED_WORKER_ENABLED": "false",
            "OPENAI_AGENT_DISPATCH_ENABLED": "false",
            "LIVE_PROVIDER_BILLING_LIMITS_CONFIRMED": "false",
            "LIVE_DATA_SHARING_REVIEW_CONFIRMED": "false",
            "AGENT_ARTIFACT_ROOT": "",
            "PYTHONUNBUFFERED": "1",
            "PYTHONUTF8": "1",
            "PYTHONIOENCODING": "utf-8",
            "PYTHON_DOTENV_DISABLED": "1",
        }
    )
    return env


def _parse_bootstrap_output(output: str) -> tuple[str, str, str]:
    if not isinstance(output, str):
        raise LocalStackError("Local bootstrap did not return its one-time handoff.")
    run_ids = re.findall(r"(?m)^Agent run: ([0-9a-f-]{36})\s*$", output)
    implementers = re.findall(r"(?m)^IMPLEMENTER_CREDENTIAL=(\S+)\s*$", output)
    reviewers = re.findall(r"(?m)^REVIEWER_CREDENTIAL=(\S+)\s*$", output)
    if len(run_ids) != 1 or len(implementers) != 1 or len(reviewers) != 1:
        raise LocalStackError("Local bootstrap did not return exactly one run and two credentials.")
    run_id, implementer, reviewer = run_ids[0], implementers[0], reviewers[0]
    try:
        if str(UUID(run_id)) != run_id or not _RUN_ID_RE.fullmatch(run_id):
            raise ValueError
    except (ValueError, TypeError, AttributeError):
        raise LocalStackError("Local bootstrap returned an invalid run identifier.") from None
    for token in (implementer, reviewer):
        if (
            not token.startswith("aic_")
            or len(token) > _MAX_CREDENTIAL_LENGTH
            or any(char.isspace() or ord(char) < 33 or ord(char) == 127 for char in token)
        ):
            raise LocalStackError("Local bootstrap returned an invalid one-time credential.")
    if implementer == reviewer:
        raise LocalStackError("Local bootstrap did not issue distinct agent credentials.")
    return run_id, implementer, reviewer


def _start_api(root: Path, env: dict[str, str], port: int) -> subprocess.Popen[Any]:
    command = [
        sys.executable,
        "-m",
        "uvicorn",
        "ai_company.api:app",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--no-access-log",
        "--log-level",
        "error",
    ]
    try:
        return subprocess.Popen(
            command,
            cwd=root,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            shell=False,
        )
    except OSError:
        raise LocalStackError("The temporary loopback API process could not be started.") from None


def _wait_for_api_ready(
    process: subprocess.Popen[Any],
    api_url: str,
    timeout_seconds: int,
) -> None:
    deadline = time.monotonic() + timeout_seconds
    try:
        with httpx.Client(
            base_url=api_url,
            timeout=httpx.Timeout(2.0, connect=0.5),
            follow_redirects=False,
            trust_env=False,
        ) as client:
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise LocalStackError("The temporary API process exited during startup.")
                try:
                    response = client.get("/ready")
                    if response.status_code == 200 and response.json().get("status") == "ready":
                        return
                except (httpx.HTTPError, ValueError):
                    pass
                time.sleep(0.25)
    except httpx.HTTPError:
        raise LocalStackError("The local API readiness check could not be completed.") from None
    raise LocalStackError("The temporary loopback API did not become ready before the timeout.")


def _stop_api(process: subprocess.Popen[Any] | None) -> None:
    if process is None or process.poll() is not None:
        return
    try:
        process.terminate()
    except OSError:
        if process.poll() is not None:
            return
        raise LocalStackError("The temporary API process could not be terminated safely.") from None
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        try:
            process.kill()
        except OSError:
            if process.poll() is not None:
                return
            raise LocalStackError("The temporary API process could not be killed safely.") from None
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            raise LocalStackError("The temporary API process did not stop after termination.") from None


def _run_credentialed_cli(
    module: str,
    args: list[str],
    credential: str,
    *,
    root: Path,
    env: dict[str, str],
    timeout_seconds: int,
) -> subprocess.CompletedProcess[str]:
    command = [sys.executable, "-m", module, *args, "--credential-stdin"]
    if credential in command or credential in env.values():
        raise LocalStackError("Credential transport attempted to place a token in process metadata.")
    try:
        return subprocess.run(
            command,
            cwd=root,
            env=env,
            input=credential + "\n",
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout_seconds,
            check=False,
            shell=False,
        )
    except subprocess.TimeoutExpired:
        raise LocalStackError(f"The bounded {module.rsplit('.', 1)[-1]} process timed out.") from None
    except OSError:
        raise LocalStackError(f"The bounded {module.rsplit('.', 1)[-1]} process could not start.") from None


def _redact_output(value: str, credentials: tuple[str, ...]) -> str:
    clean = value
    for token in credentials:
        if token:
            clean = clean.replace(token, "[REDACTED]")
    return clean


def _run_bootstrap(
    *,
    root: Path,
    env: dict[str, str],
    branch: str,
    source_sha: str,
    model: str,
    paths: list[str],
    objective: str,
    criteria: list[str],
) -> str:
    command = [
        sys.executable,
        "-m",
        "ai_company.local_bootstrap_cli",
        "--branch",
        branch,
        "--source-sha",
        source_sha,
        "--model",
        model,
        "--objective",
        objective,
    ]
    for path in paths:
        command.extend(["--path", path])
    for criterion in criteria:
        command.extend(["--criterion", criterion])
    try:
        result = subprocess.run(
            command,
            cwd=root,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=60,
            check=False,
            shell=False,
        )
    except (OSError, subprocess.SubprocessError):
        raise LocalStackError("The local source-bound bootstrap process failed to start or finish.") from None
    if result.returncode != 0:
        # The bootstrap emits a fixed, credential-free exception-type diagnostic.
        # Extract only that allowlisted identifier; never echo arbitrary child stderr.
        diagnostic = (result.stderr or "").strip()
        match = re.search(
            r"Local bootstrap failed safely \(([A-Za-z][A-Za-z0-9_]{0,79})\)\. "
            r"No credential values were printed\.",
            diagnostic,
        )
        detail = f" Bootstrap error type: {match.group(1)}." if match else ""
        raise LocalStackError(
            f"Local bootstrap failed with exit code {result.returncode}; "
            f"no credential was displayed.{detail}"
        )
    return result.stdout


def _run_durable_goal_worker(
    *,
    root: Path,
    env: dict[str, str],
    database_path: Path,
    timeout_seconds: int,
) -> dict[str, Any]:
    """Process only the Stage 93 handoff through the existing supervised queue worker."""
    command = [
        sys.executable,
        "-m",
        "ai_company.worker_service",
        "--database",
        str(database_path),
        "--once",
        "--skip-scheduler-tick",
        "--task-type",
        "agent_run_no_provider",
    ]
    try:
        result = subprocess.run(
            command,
            cwd=root,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=min(timeout_seconds, 60),
            check=False,
            shell=False,
        )
    except (OSError, subprocess.SubprocessError):
        raise LocalStackError("The durable goal-task worker could not start or finish safely.") from None
    if result.returncode != 0:
        raise LocalStackError(
            f"The durable goal-task worker exited with code {result.returncode}; no task payload was printed."
        )

    summaries: list[dict[str, Any]] = []
    for line in (result.stdout or "").splitlines():
        try:
            candidate = json.loads(line)
        except (TypeError, ValueError):
            continue
        if isinstance(candidate, dict) and candidate.get("event") == "worker_service_once_finished":
            summaries.append(candidate)
    if len(summaries) != 1:
        raise LocalStackError("The durable goal-task worker did not return exactly one operational receipt.")
    summary = summaries[0]
    results = summary.get("results")
    if (
        not isinstance(results, list)
        or len(results) != 1
        or not isinstance(results[0], dict)
        or results[0].get("status") != "succeeded"
        or results[0].get("error_code") is not None
        or "agent_run_no_provider" not in summary.get("registered_task_types", [])
    ):
        raise LocalStackError(
            "The durable goal-task queue item did not complete its source-bound no-provider handoff."
        )
    return {
        "status": "succeeded",
        "task_type": "agent_run_no_provider",
        "worker_state": summary.get("state"),
    }


def _parser_args_valid(args: argparse.Namespace) -> list[str]:
    _validate_loopback_url(args.ollama_url)
    if not 5 <= args.api_ready_timeout_seconds <= 60:
        raise ValueError("--api-ready-timeout-seconds must be between 5 and 60.")
    if not 30 <= args.task_timeout_seconds <= 1800:
        raise ValueError("--task-timeout-seconds must be between 30 and 1800.")
    if not isinstance(args.objective, str) or not 10 <= len(args.objective.strip()) <= 5000:
        raise ValueError("--objective must contain between 10 and 5000 characters.")
    criteria = args.criteria or []
    if len(criteria) > 10 or any(not item.strip() or len(item) > 1000 for item in criteria):
        raise ValueError("Supply at most 10 non-empty --criterion values (up to 1000 characters each).")
    if not 30.0 <= args.semantic_timeout_seconds <= 300.0:
        raise ValueError("--semantic-timeout-seconds must be between 30 and 300.")
    semantic_model = args.semantic_model
    if semantic_model is not None:
        if (
            not isinstance(semantic_model, str)
            or not semantic_model
            or len(semantic_model) > 128
            or any(char.isspace() or ord(char) < 33 or ord(char) == 127 for char in semantic_model)
        ):
            raise ValueError("--semantic-model must be one exact, non-empty Ollama model tag.")
        if semantic_model == args.model:
            raise ValueError("--semantic-model must differ from the implementer --model.")
    validation_run_id = args.validation_run_id
    if validation_run_id is not None:
        try:
            if (
                not isinstance(validation_run_id, str)
                or str(UUID(validation_run_id)) != validation_run_id
                or not _RUN_ID_RE.fullmatch(validation_run_id)
            ):
                raise ValueError
        except (ValueError, TypeError, AttributeError):
            raise ValueError("--validation-run-id must be a canonical UUID.") from None
    return _validate_paths(args.paths)


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    api_process: subprocess.Popen[Any] | None = None
    implementer_token = ""
    reviewer_token = ""
    try:
        paths = _parser_args_valid(args)
        if importlib.util.find_spec("uvicorn") is None:
            raise LocalStackError("The uvicorn server dependency is missing; reinstall the project.")

        root, branch, source_sha = _repository_identity(Path.cwd())
        if args.validation_run_id:
            try:
                validation_evidence = LocalValidationEvidenceVerifier(root).verify(
                    args.validation_run_id
                )
            except (ValidationEvidenceVerificationError, ValueError):
                raise ValueError(
                    "--validation-run-id must reference a locally consistent validation evidence bundle."
                ) from None
            if (
                validation_evidence.source_branch != branch
                or validation_evidence.source_sha != source_sha
            ):
                raise ValueError(
                    "--validation-run-id must match the exact current checkout branch and commit SHA."
                )

        try:
            source_snapshot = _preflight_source_scope(root, branch, source_sha, paths)
        except WorkspaceReaderError as exc:
            raise LocalStackError(
                f"Source-scope preflight failed safely: {exc}"
            ) from None
        selected_source_bytes = sum(int(item["size_bytes"]) for item in source_snapshot)
        print(
            "Source-scope preflight: passed "
            f"({len(source_snapshot)} files, {selected_source_bytes} excerpt bytes)."
        )

        settings = get_settings()
        configured_path = args.database_path or settings.database_path
        if not isinstance(configured_path, str) or not configured_path.strip():
            raise ValueError("--database-path must be a non-empty local filesystem path.")
        database_path = Path(configured_path).expanduser()
        if not database_path.is_absolute():
            database_path = (root / database_path).resolve()
        else:
            database_path = database_path.resolve()
        # Verify local model identities before creating the database directory or a run.
        implementer_digest = _check_model_installed(args.model, args.ollama_url)
        if args.semantic_model:
            semantic_digest = _check_model_installed(args.semantic_model, args.ollama_url)
            if semantic_digest == implementer_digest:
                raise LocalStackError(
                    "--semantic-model resolves to the same Ollama model digest as --model; "
                    "choose a genuinely different local model."
                )
        ensure_database_directory(str(database_path))
        port = _select_loopback_port(args.api_port)
        env = _child_environment(database_path, port)

        bootstrap_output = _run_bootstrap(
            root=root,
            env=env,
            branch=branch,
            source_sha=source_sha,
            model=args.model,
            paths=paths,
            objective=args.objective,
            criteria=args.criteria or [],
        )
        run_id, implementer_token, reviewer_token = _parse_bootstrap_output(bootstrap_output)
        bootstrap_output = ""

        api_process = _start_api(root, env, port)
        api_url = f"http://127.0.0.1:{port}"
        _wait_for_api_ready(api_process, api_url, args.api_ready_timeout_seconds)

        queue_receipt = _run_durable_goal_worker(
            root=root,
            env=env,
            database_path=database_path,
            timeout_seconds=args.task_timeout_seconds,
        )

        worker = _run_credentialed_cli(
            "ai_company.agent_runtime_cli",
            [
                "--base-url", api_url,
                "--agent-id", "implementer",
                "--run-id", run_id,
                "--ollama-url", args.ollama_url,
                "--max-output-tokens", "512",
                "--max-tasks", "1",
                "--max-idle-polls", "1",
                "--poll-interval-seconds", "0.1",
            ],
            implementer_token,
            root=root,
            env=env,
            timeout_seconds=args.task_timeout_seconds,
        )
        worker_output = _redact_output(worker.stdout or "", (implementer_token, reviewer_token))
        worker_error = _redact_output(worker.stderr or "", (implementer_token, reviewer_token))
        implementer_token = ""
        if (
            worker.returncode != 0
            or "Tasks handed to review: 1" not in worker_output
            or f"Run {run_id}: awaiting_review" not in worker_output
            or "Provider dispatch enabled: False" not in worker_output
            or "Code execution enabled: False" not in worker_output
        ):
            if worker_output.strip():
                print(worker_output.rstrip())
            if worker_error.strip():
                print(worker_error.rstrip(), file=sys.stderr)
            raise LocalStackError("The one-task implementer did not complete the required review handoff.")

        reviewer_args = [
            "--base-url", api_url,
            "--run-id", run_id,
            "--max-reviews", "1",
            "--max-idle-polls", "1",
            "--poll-interval-seconds", "0.1",
        ]
        if args.semantic_model:
            reviewer_args.extend(["--semantic-model", args.semantic_model])
            reviewer_args.extend([
                "--semantic-timeout-seconds",
                str(args.semantic_timeout_seconds),
            ])
        if args.validation_run_id:
            reviewer_args.extend(["--validation-run-id", args.validation_run_id])

        reviewer = _run_credentialed_cli(
            "ai_company.agent_review_cli",
            reviewer_args,
            reviewer_token,
            root=root,
            env=env,
            timeout_seconds=args.task_timeout_seconds,
        )
        reviewer_output = _redact_output(reviewer.stdout or "", (reviewer_token,))
        reviewer_error = _redact_output(reviewer.stderr or "", (reviewer_token,))
        reviewer_token = ""
        if (
            reviewer.returncode != 0
            or "Reviews recorded: 1" not in reviewer_output
            or f"Run {run_id}: blocked" not in reviewer_output
            or "Approval enabled: False" not in reviewer_output
            or "Code execution enabled: False" not in reviewer_output
        ):
            if reviewer_output.strip():
                print(reviewer_output.rstrip())
            if reviewer_error.strip():
                print(reviewer_error.rstrip(), file=sys.stderr)
            raise LocalStackError("The independent reviewer did not record the required blocked verdict.")

        print("One bounded local AI ecosystem cycle completed.")
        print(f"Source: {branch}@{source_sha}")
        print(f"Run: {run_id}")
        print(f"Ollama model: {args.model}")
        print(f"Semantic review model: {args.semantic_model or 'not configured'}")
        print(f"Validation evidence: {'supplied' if args.validation_run_id else 'not supplied'}")
        print(f"Durable goal queue: {queue_receipt['status']} ({queue_receipt['task_type']})")
        print(worker_output.rstrip())
        print(reviewer_output.rstrip())
        print("Provider dispatch: disabled")
        print("Generated-code execution: disabled")
        print("Owner completion approval: not granted; reviewer verdict remains blocked")
        print("Temporary API: loopback-only; automatic shutdown follows this command.")
        return 0
    except (ValueError, LocalStackError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Local ecosystem run cancelled; temporary API will be stopped.", file=sys.stderr)
        return 130
    finally:
        implementer_token = ""
        reviewer_token = ""
        _stop_api(api_process)


if __name__ == "__main__":
    raise SystemExit(main())
