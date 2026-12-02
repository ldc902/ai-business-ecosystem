from __future__ import annotations

import hashlib
import inspect
import json
import re
import uuid
from dataclasses import dataclass
from typing import Any, Mapping, Protocol


_PROVIDER_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_VERSION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)
_MAX_TASK_CONTRACT_BYTES = 24_000
_MAX_RESULT_BYTES = 64_000
_MAX_OUTPUT_TOKENS = 16_384


class AgentModelContractError(ValueError):
    """A source-bound model request or adapter result violates the shared contract."""


class AgentModelAdapterNotFound(AgentModelContractError):
    """No adapter is registered for the exact provider and adapter version."""


def _text(value: Any, field: str, *, minimum: int, maximum: int) -> str:
    if not isinstance(value, str):
        raise AgentModelContractError(f"{field} must be text.")
    cleaned = value.strip()
    if not minimum <= len(cleaned) <= maximum:
        raise AgentModelContractError(
            f"{field} must contain {minimum}-{maximum} characters."
        )
    if any(ord(char) < 32 or ord(char) == 127 for char in cleaned):
        raise AgentModelContractError(f"{field} cannot contain control characters.")
    return cleaned


def _uuid(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _UUID_RE.fullmatch(value):
        raise AgentModelContractError(f"{field} must be a canonical lowercase UUID.")
    try:
        if str(uuid.UUID(value)) != value:
            raise ValueError
    except (TypeError, ValueError, AttributeError):
        raise AgentModelContractError(
            f"{field} must be a canonical lowercase UUID."
        ) from None
    return value


def _identifier(value: Any, field: str, pattern: re.Pattern[str]) -> str:
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise AgentModelContractError(f"{field} is not a valid identifier.")
    return value


def _canonical_task_contract(value: Any) -> str:
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        raise AgentModelContractError("task_contract must be a JSON object.")
    try:
        encoded = json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
    except (TypeError, ValueError):
        raise AgentModelContractError(
            "task_contract must contain finite JSON-compatible values."
        ) from None
    if len(encoded.encode("utf-8")) > _MAX_TASK_CONTRACT_BYTES:
        raise AgentModelContractError("task_contract exceeds its byte limit.")
    return encoded


@dataclass(frozen=True, slots=True)
class AgentModelRequest:
    """Immutable, provider-neutral view of one already-started source-bound run."""

    run_id: str
    correlation_id: str
    agent_id: str
    role: str
    provider_name: str
    model_name: str
    adapter_version: str
    source_branch: str
    source_sha: str
    task_contract_sha256: str
    task_contract_json: str
    max_output_tokens: int

    @classmethod
    def from_started_run(
        cls,
        run: Mapping[str, Any],
        *,
        authenticated_agent_id: str,
        max_output_tokens: int = 2048,
    ) -> AgentModelRequest:
        """Build a request only from a started run belonging to the authenticated agent."""
        if not isinstance(run, Mapping):
            raise AgentModelContractError("run must be a mapping.")
        run_id = _uuid(run.get("run_id"), "run_id")
        correlation_id = _uuid(run.get("correlation_id"), "correlation_id")
        agent_id = _text(run.get("agent_id"), "agent_id", minimum=1, maximum=64)
        if agent_id != authenticated_agent_id:
            raise AgentModelContractError("run is not assigned to the authenticated agent.")
        if run.get("status") != "running":
            raise AgentModelContractError("only a started running task can become a model request.")
        role = _text(run.get("agent_role_snapshot"), "agent_role_snapshot", minimum=1, maximum=64)
        provider_name = _identifier(run.get("provider_snapshot"), "provider_snapshot", _PROVIDER_RE)
        model_name = _text(run.get("model_snapshot"), "model_snapshot", minimum=1, maximum=160)
        adapter_version = _identifier(
            run.get("adapter_version_snapshot"), "adapter_version_snapshot", _VERSION_RE
        )
        source_branch = _text(run.get("source_branch"), "source_branch", minimum=1, maximum=128)
        source_sha = run.get("source_sha")
        if not isinstance(source_sha, str) or not _SHA_RE.fullmatch(source_sha):
            raise AgentModelContractError("source_sha must be a full lowercase Git SHA.")
        contract_json = _canonical_task_contract(run.get("task_contract"))
        contract_digest = hashlib.sha256(contract_json.encode("utf-8")).hexdigest()
        declared_digest = run.get("task_contract_sha256")
        if not isinstance(declared_digest, str) or declared_digest != contract_digest:
            raise AgentModelContractError("task_contract SHA-256 verification failed.")
        contract = json.loads(contract_json)
        if contract.get("source_branch") != source_branch or contract.get("source_sha") != source_sha:
            raise AgentModelContractError("task_contract source does not match the run snapshot.")
        objective = contract.get("objective")
        if not isinstance(objective, str) or not 10 <= len(objective.strip()) <= 2000:
            raise AgentModelContractError("task_contract objective is invalid.")
        criteria = contract.get("acceptance_criteria")
        if (
            not isinstance(criteria, list)
            or not 1 <= len(criteria) <= 10
            or any(not isinstance(item, str) or not 3 <= len(item.strip()) <= 300 for item in criteria)
        ):
            raise AgentModelContractError("task_contract acceptance_criteria are invalid.")
        paths = contract.get("path_allowlist")
        if (
            not isinstance(paths, list)
            or not 1 <= len(paths) <= 100
            or any(
                not isinstance(path, str)
                or not path
                or path.startswith("/")
                or "\\" in path
                or any(part in {"", ".", ".."} for part in path.split("/"))
                for path in paths
            )
        ):
            raise AgentModelContractError("task_contract path_allowlist is invalid.")
        if (
            isinstance(max_output_tokens, bool)
            or not isinstance(max_output_tokens, int)
            or not 1 <= max_output_tokens <= _MAX_OUTPUT_TOKENS
        ):
            raise AgentModelContractError(
                f"max_output_tokens must be between 1 and {_MAX_OUTPUT_TOKENS}."
            )
        return cls(
            run_id=run_id,
            correlation_id=correlation_id,
            agent_id=agent_id,
            role=role,
            provider_name=provider_name,
            model_name=model_name,
            adapter_version=adapter_version,
            source_branch=source_branch,
            source_sha=source_sha,
            task_contract_sha256=contract_digest,
            task_contract_json=contract_json,
            max_output_tokens=max_output_tokens,
        )

    @property
    def task_contract(self) -> dict[str, Any]:
        """Return a fresh object so callers cannot mutate the stored request snapshot."""
        return json.loads(self.task_contract_json)


@dataclass(frozen=True, slots=True)
class AgentModelResult:
    """Normalized output and usage metadata returned by a provider adapter."""

    text: str
    provider_name: str
    model_name: str
    input_tokens: int = 0
    output_tokens: int = 0
    simulated: bool = False


class AgentModelAdapter(Protocol):
    """Contract implemented by each provider-specific adapter."""

    provider_name: str
    adapter_version: str

    async def complete(self, request: AgentModelRequest) -> AgentModelResult:
        """Return normalized model output for one source-bound task."""


class AgentModelAdapterRegistry:
    """Explicit allowlist keyed by exact provider name and adapter version.

    Registering an adapter does not call it. Provider dispatch must be implemented by a
    separately gated runtime and must not be inferred from registry presence.
    """

    def __init__(self) -> None:
        self._adapters: dict[tuple[str, str], AgentModelAdapter] = {}

    def register(self, adapter: AgentModelAdapter) -> None:
        provider_name = _identifier(
            getattr(adapter, "provider_name", None), "provider_name", _PROVIDER_RE
        )
        adapter_version = _identifier(
            getattr(adapter, "adapter_version", None), "adapter_version", _VERSION_RE
        )
        complete = getattr(adapter, "complete", None)
        if not callable(complete) or not inspect.iscoroutinefunction(complete):
            raise TypeError("Agent model adapters must expose an async complete(request) method.")
        key = (provider_name, adapter_version)
        if key in self._adapters:
            raise AgentModelContractError("An adapter is already registered for this provider version.")
        self._adapters[key] = adapter

    def resolve(self, provider_name: str, adapter_version: str) -> AgentModelAdapter:
        key = (
            _identifier(provider_name, "provider_name", _PROVIDER_RE),
            _identifier(adapter_version, "adapter_version", _VERSION_RE),
        )
        adapter = self._adapters.get(key)
        if adapter is None:
            raise AgentModelAdapterNotFound(
                "No adapter is registered for the exact provider and adapter version."
            )
        return adapter

    @property
    def registrations(self) -> tuple[tuple[str, str], ...]:
        return tuple(sorted(self._adapters))


class MockAgentModelAdapter:
    """Deterministic test adapter. It performs no network calls and is always simulated."""

    provider_name = "mock"
    adapter_version = "mock-v1"

    def __init__(
        self,
        response_text: str = "SIMULATED: adapter contract test response.",
        *,
        provider_name: str = "mock",
    ) -> None:
        self.provider_name = _identifier(provider_name, "provider_name", _PROVIDER_RE)
        self.response_text = _text(
            response_text, "response_text", minimum=1, maximum=32_000
        )

    async def complete(self, request: AgentModelRequest) -> AgentModelResult:
        if (
            request.provider_name != self.provider_name
            or request.adapter_version != self.adapter_version
        ):
            raise AgentModelContractError("Mock adapter does not match the pinned run adapter.")
        return AgentModelResult(
            text=self.response_text,
            provider_name=self.provider_name,
            model_name=request.model_name,
            simulated=True,
        )


def validate_adapter_result(
    request: AgentModelRequest,
    result: AgentModelResult,
) -> AgentModelResult:
    """Fail closed on mismatched provider identity, invalid usage, or oversized output."""
    if not isinstance(result, AgentModelResult):
        raise AgentModelContractError("adapter result must be an AgentModelResult.")
    if result.provider_name != request.provider_name or result.model_name != request.model_name:
        raise AgentModelContractError("adapter result provider/model does not match the run snapshot.")
    _text(result.text, "result.text", minimum=1, maximum=_MAX_RESULT_BYTES)
    if len(result.text.encode("utf-8")) > _MAX_RESULT_BYTES:
        raise AgentModelContractError("result.text exceeds its UTF-8 byte limit.")
    for name, value in (
        ("input_tokens", result.input_tokens),
        ("output_tokens", result.output_tokens),
    ):
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise AgentModelContractError(f"{name} must be a non-negative integer.")
    if result.output_tokens > request.max_output_tokens:
        raise AgentModelContractError("output_tokens exceeds the run output-token limit.")
    if not isinstance(result.simulated, bool):
        raise AgentModelContractError("result.simulated must be a boolean.")
    return result
