from __future__ import annotations

import ipaddress
import re
from typing import Any

from .agent_catalog import AGENT_IDS
from .agent_artifact_writer import AgentArtifactWriterError, LocalAgentArtifactWriter
from .agent_runtime import (
    AgentModelAdapterRegistry,
    AgentModelContractError,
    AgentModelRequest,
    MockAgentModelAdapter,
    validate_adapter_result,
)


_TOKEN_RE = re.compile(r"^aic_[A-Za-z0-9_-]{1,160}$")
_MAX_RESULT_SUMMARY_CHARS = 2000


class AgentRuntimeClientError(RuntimeError):
    """A local agent runtime client request or processing step failed safely."""


class AgentRuntimeClient:
    """Process one authenticated assignment using a registered loopback adapter.

    The caller supplies the API HTTP client and adapter registry. This client accepts
    only the deterministic mock or a real Ollama HTTP adapter bound to loopback. It
    never enables paid cloud dispatch, tools, shell access or code execution. When an
    explicit artifact writer is supplied, it stores only immutable run-scoped result files
    beneath .agent-artifacts; source files are never modified.
    """

    def __init__(
        self,
        http_client: Any,
        *,
        bearer_token: str,
        agent_id: str,
        adapter_registry: AgentModelAdapterRegistry,
        review_agent_id: str = "reviewer",
        max_output_tokens: int = 2048,
        artifact_writer: LocalAgentArtifactWriter | None = None,
    ) -> None:
        if http_client is None or not all(
            callable(getattr(http_client, method, None)) for method in ("get", "post")
        ):
            raise TypeError("http_client must provide async get and post methods.")
        base_url = getattr(http_client, "base_url", None)
        host = getattr(base_url, "host", None)
        scheme = getattr(base_url, "scheme", None)
        if not isinstance(host, str) or scheme not in {"http", "https"}:
            raise ValueError("http_client must define an HTTP(S) base_url.")
        local_host = host.lower() == "localhost"
        try:
            local_host = local_host or ipaddress.ip_address(host).is_loopback
        except ValueError:
            pass
        if not local_host:
            raise ValueError("Agent runtime transport must target localhost or a loopback IP.")
        if (
            not isinstance(bearer_token, str)
            or not _TOKEN_RE.fullmatch(bearer_token)
            or any(ord(char) < 33 or ord(char) == 127 for char in bearer_token)
        ):
            raise ValueError("bearer_token must be a valid local agent credential.")
        if not isinstance(agent_id, str) or agent_id not in AGENT_IDS:
            raise ValueError("agent_id must be a registered agent identity.")
        if review_agent_id != "reviewer":
            raise ValueError("This stage submits results to the independent reviewer identity.")
        if review_agent_id == agent_id:
            raise ValueError("review_agent_id must differ from the executing agent.")
        if not isinstance(adapter_registry, AgentModelAdapterRegistry):
            raise TypeError("adapter_registry must be an AgentModelAdapterRegistry.")
        if (
            isinstance(max_output_tokens, bool)
            or not isinstance(max_output_tokens, int)
            or not 1 <= max_output_tokens <= 16_384
        ):
            raise ValueError("max_output_tokens must be between 1 and 16384.")

        self.http_client = http_client
        self._headers = {"Authorization": f"Bearer {bearer_token}"}
        self.agent_id = agent_id
        self.review_agent_id = review_agent_id
        self.adapter_registry = adapter_registry
        if artifact_writer is not None and not isinstance(artifact_writer, LocalAgentArtifactWriter):
            raise TypeError("artifact_writer must be a LocalAgentArtifactWriter or None.")

        self.max_output_tokens = max_output_tokens
        self.artifact_writer = artifact_writer

    async def _get_json(self, path: str) -> dict[str, Any]:
        response = await self.http_client.get(path, headers=self._headers)
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            raise AgentRuntimeClientError("Local agent API returned an invalid JSON object.")
        return payload

    async def _post_json(
        self,
        path: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        response = await self.http_client.post(
            path,
            headers=self._headers,
            json=payload,
        )
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict):
            raise AgentRuntimeClientError("Local agent API returned an invalid JSON object.")
        return data

    async def _next_run(self) -> dict[str, Any] | None:
        # Resume a previously started run before claiming new work. A task_result message
        # lets a restarted client finish the review handoff without generating twice.
        for status in ("running", "planned"):
            inbox = await self._get_json(
                f"/v1/agent/runs/inbox?status={status}&limit=25"
            )
            if inbox.get("agent_id") != self.agent_id:
                raise AgentRuntimeClientError("Authenticated agent identity does not match client configuration.")
            runs = inbox.get("runs")
            if not isinstance(runs, list):
                raise AgentRuntimeClientError("Local agent inbox returned an invalid run list.")
            if runs:
                run = runs[0]
                if not isinstance(run, dict):
                    raise AgentRuntimeClientError("Local agent inbox returned an invalid run record.")
                return run
        return None

    async def process_once(self) -> dict[str, Any] | None:
        """Process one planned/running task and hand its result to the review agent."""
        run = await self._next_run()
        if run is None:
            return None

        # Resolve the exact adapter before the durable start transition so unsupported
        # profiles cannot be stranded in "running".
        provider_name = run.get("provider_snapshot")
        adapter_version = run.get("adapter_version_snapshot")
        if provider_name != "ollama_local" or adapter_version not in {
            "mock-v1",
            "ollama-http-v1",
        }:
            raise AgentRuntimeClientError(
                "Only the local ollama_local/mock-v1 or ollama-http-v1 adapter is enabled in this runtime."
            )
        if run.get("agent_id") != self.agent_id:
            raise AgentRuntimeClientError("Inbox returned a run for a different agent.")
        try:
            self.adapter_registry.resolve(provider_name, adapter_version)
        except AgentModelContractError:
            raise AgentRuntimeClientError(
                "The exact provider and adapter version is not registered in this local runtime."
            ) from None

        run_id = run.get("run_id")
        if not isinstance(run_id, str) or not run_id:
            raise AgentRuntimeClientError("Inbox returned a run without a run ID.")

        started = await self._post_json(f"/v1/agent/runs/{run_id}/start")
        if started.get("agent_id") != self.agent_id:
            raise AgentRuntimeClientError("Run start returned a different agent identity.")
        if started.get("status") != "running":
            raise AgentRuntimeClientError("Assigned run did not enter the running state.")

        detail = await self._get_json(f"/v1/agent/runs/{run_id}")
        current = detail.get("run")
        linked_messages = detail.get("messages")
        if not isinstance(current, dict) or not isinstance(linked_messages, list):
            raise AgentRuntimeClientError("Assigned run detail is malformed.")
        if current.get("agent_id") != self.agent_id or current.get("status") != "running":
            raise AgentRuntimeClientError("Assigned run is no longer available for local processing.")

        existing_result = next(
            (
                message for message in linked_messages
                if isinstance(message, dict)
                and message.get("message_type") == "task_result"
                and message.get("sender_agent_id") == self.agent_id
                and message.get("recipient_agent_id") == self.review_agent_id
            ),
            None,
        )
        if existing_result is not None:
            review = await self._post_json(f"/v1/agent/runs/{run_id}/request-review")
            return {
                "run_id": run_id,
                "status": review.get("status"),
                "message_id": existing_result.get("message_id"),
                # Derive execution mode from immutable run metadata, never model-generated text.
                "simulated": current.get("adapter_version_snapshot") == "mock-v1",
                "resumed": True,
                "provider_dispatch_enabled": False,
                "execution_enabled": False,
            }

        request = AgentModelRequest.from_started_run(
            current,
            authenticated_agent_id=self.agent_id,
            max_output_tokens=self.max_output_tokens,
        )
        adapter = self.adapter_registry.resolve(
            request.provider_name,
            request.adapter_version,
        )
        result = validate_adapter_result(request, await adapter.complete(request))
        if len(result.text) > _MAX_RESULT_SUMMARY_CHARS:
            raise AgentRuntimeClientError(
                "Local model output exceeds the task_result message summary limit."
            )

        artifact_refs: list[str] = []
        if self.artifact_writer is not None:
            try:
                artifact = self.artifact_writer.write(request, result.text)
            except AgentArtifactWriterError:
                raise AgentRuntimeClientError(
                    "Local artifact persistence failed safely; no task-result message was submitted."
                ) from None
            artifact_refs.append(artifact.reference)

        message = await self._post_json(
            "/v1/agent/messages",
            {
                "recipient_agent_id": self.review_agent_id,
                "message_type": "task_result",
                "correlation_id": request.correlation_id,
                "payload": {
                    "summary": result.text,
                    "artifact_refs": artifact_refs,
                },
                "idempotency_key": f"run-result-${request.run_id}",
            },
        )
        if message.get("linked_run_id") != run_id:
            raise AgentRuntimeClientError("Task result was not linked to its source-bound run.")

        review = await self._post_json(f"/v1/agent/runs/{run_id}/request-review")
        return {
            "run_id": run_id,
            "status": review.get("status"),
            "message_id": message.get("message_id"),
            "simulated": result.simulated,
            "resumed": False,
            "provider_dispatch_enabled": False,
            "execution_enabled": False,
        }
