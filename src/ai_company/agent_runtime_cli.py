from __future__ import annotations

import argparse
import asyncio
import ipaddress
import sys
from pathlib import Path
from urllib.parse import urlsplit

from .agent_catalog import AGENT_IDS
from .agent_artifact_writer import LocalAgentArtifactWriter
from .agent_runtime import AgentModelAdapterRegistry, MockAgentModelAdapter
from .ollama_adapter import OllamaAdapterError, OllamaChatAdapter
from .agent_runtime_client import AgentRuntimeClient, AgentRuntimeClientError
from .agent_runtime_worker import LocalMockAgentWorker
from .credential_cli import _get_hidden_secret, _get_piped_secret
from .credential_store import CredentialStoreError
from .workspace_reader import GitWorkspaceReader


_ALLOWED_LOCAL_AGENT_IDS = tuple(sorted(agent_id for agent_id in AGENT_IDS if agent_id != "reviewer"))
_SIMULATED_RESULT = (
    "SIMULATED: local mock agent received and validated the source-bound task contract. "
    "No real model inference, implementation work, or code execution was performed."
)


def _validate_loopback_url(value: str) -> None:
    if not isinstance(value, str) or not value or len(value) > 512:
        raise ValueError("--base-url must be a valid loopback HTTP(S) URL.")
    try:
        parsed = urlsplit(value)
        host = (parsed.hostname or "").lower().rstrip(".")
        # Accessing .port validates malformed and out-of-range port declarations.
        _ = parsed.port
    except ValueError:
        raise ValueError("--base-url must be a valid loopback HTTP(S) URL.") from None
    if (
        parsed.scheme not in {"http", "https"}
        or not host
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or parsed.path not in {"", "/"}
    ):
        raise ValueError("--base-url must be a valid loopback HTTP(S) URL.")
    is_loopback = host == "localhost"
    if not is_loopback:
        try:
            is_loopback = ipaddress.ip_address(host).is_loopback
        except ValueError:
            is_loopback = False
    if not is_loopback:
        raise ValueError("The local runtime accepts loopback URLs only.")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ai-ecosystem-agent-runtime",
        description=(
            "Run a bounded local agent against the loopback ecosystem API. "
            "Real inference uses a loopback-only Ollama model; generated code is never executed."
        ),
    )
    parser.add_argument(
        "--base-url",
        default="http://127.0.0.1:8000",
        help="Loopback API URL only (default: http://127.0.0.1:8000).",
    )
    parser.add_argument(
        "--agent-id",
        choices=_ALLOWED_LOCAL_AGENT_IDS,
        default="implementer",
        help="Enabled local agent whose one-time credential was issued by the local bootstrap command.",
    )
    parser.add_argument(
        "--ollama-url",
        default="http://127.0.0.1:11434",
        help="Loopback Ollama URL only (default: http://127.0.0.1:11434).",
    )
    parser.add_argument("--run-id", help="Optional exact source-bound run UUID to process; other inbox runs are ignored.")
    parser.add_argument("--max-output-tokens", type=int, default=512)
    parser.add_argument("--credential-stdin", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--max-tasks", type=int, default=1)
    parser.add_argument("--max-idle-polls", type=int, default=3)
    parser.add_argument("--poll-interval-seconds", type=float, default=2.0)
    return parser


async def _run(args: argparse.Namespace, bearer_token: str) -> int:
    try:
        import httpx
    except ImportError:
        print(
            "The httpx runtime dependency is missing. Reinstall the project dependencies.",
            file=sys.stderr,
        )
        return 1

    try:
        adapter_registry = AgentModelAdapterRegistry()
        adapter_registry.register(
            MockAgentModelAdapter(
                _SIMULATED_RESULT,
                provider_name="ollama_local",
            )
        )
        async with httpx.AsyncClient(
            base_url=args.base_url,
            timeout=httpx.Timeout(15.0, connect=5.0),
            follow_redirects=False,
            trust_env=False,
        ) as http_client, httpx.AsyncClient(
            base_url=args.ollama_url,
            timeout=httpx.Timeout(120.0, connect=5.0),
            follow_redirects=False,
            trust_env=False,
        ) as ollama_http_client:
            adapter_registry.register(
                OllamaChatAdapter(
                    ollama_http_client,
                    workspace_reader=GitWorkspaceReader(Path.cwd()),
                )
            )
            runtime_client = AgentRuntimeClient(
                http_client,
                bearer_token=bearer_token,
                agent_id=args.agent_id,
                adapter_registry=adapter_registry,
                review_agent_id="reviewer",
                max_output_tokens=args.max_output_tokens,
                artifact_writer=LocalAgentArtifactWriter(Path.cwd()),
                target_run_id=getattr(args, "run_id", None),
            )
            worker = LocalMockAgentWorker(
                runtime_client,
                max_tasks=args.max_tasks,
                max_idle_polls=args.max_idle_polls,
                poll_interval_seconds=args.poll_interval_seconds,
            )
            summary = await worker.run()
    except httpx.HTTPStatusError as exc:
        print(
            f"Local API rejected the request (HTTP {exc.response.status_code}); "
            "response content was not printed.",
            file=sys.stderr,
        )
        return 1
    except httpx.RequestError:
        print(
            "The loopback API request failed. Confirm that the local API is running.",
            file=sys.stderr,
        )
        return 1
    except OllamaAdapterError as exc:
        # OllamaAdapterError messages are fixed, sanitized diagnostics; never print
        # arbitrary HTTP exception text or request/response payloads.
        print(str(exc), file=sys.stderr)
        return 1
    except (ValueError, AgentRuntimeClientError, CredentialStoreError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except Exception as exc:
        # Never include arbitrary exception text that could contain request headers or payloads.
        print(f"Local agent runtime stopped safely ({type(exc).__name__}).", file=sys.stderr)
        return 1

    print("Local agent runtime finished.")
    print(f"Agent: {args.agent_id}")
    print(f"Tasks handed to review: {summary.tasks_processed}")
    print(f"Simulated only: {summary.simulated_only}")
    print("Local Ollama inference enabled for ollama-http-v1 tasks.")
    print(f"Provider dispatch enabled: {summary.provider_dispatch_enabled}")
    print(f"Code execution enabled: {summary.execution_enabled}")
    for item in summary.outcomes:
        print(
            f"Run {item['run_id']}: {item['status']} "
            f"(resumed={item['resumed']}, message_id={item['message_id'] or 'none'})"
        )
    if summary.tasks_processed == 0:
        print("No eligible local tasks were found before the idle-poll limit.")
    print("Generated results, when present, are stored only under .agent-artifacts/<run-id>/.")
    print("The agent credential was used in memory only and was not saved by this command.")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        # Validate URL and bounds before prompting for a token or creating an HTTP client.
        _validate_loopback_url(args.base_url)
        _validate_loopback_url(args.ollama_url)
        if not 1 <= args.max_output_tokens <= 2048:
            raise ValueError("--max-output-tokens must be between 1 and 2048.")
        if not 1 <= args.max_tasks <= 100:
            raise ValueError("--max-tasks must be between 1 and 100.")
        if not 1 <= args.max_idle_polls <= 60:
            raise ValueError("--max-idle-polls must be between 1 and 60.")
        if not 0.1 <= args.poll_interval_seconds <= 30:
            raise ValueError("--poll-interval-seconds must be between 0.1 and 30.")

        token = (
            _get_piped_secret()
            if args.credential_stdin
            else _get_hidden_secret(
                f"Enter the one-time {args.agent_id} agent credential (input hidden): "
            )
        )
        return asyncio.run(_run(args, token))
    except (ValueError, CredentialStoreError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (EOFError, KeyboardInterrupt):
        print("Local runtime cancelled. No task was processed.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
