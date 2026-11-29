"""Owner-previewed, spend- and consent-guarded synthetic benchmark runner.

No provider adapter is called directly. Dispatch is opt-in and every request passes
through SpendGuardedProvider, which enforces privacy, spend reservation, and the
exact-payload data-sharing permit before provider I/O.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import re
import time
from dataclasses import dataclass
from typing import Callable

from ai_company.llm.contracts import GenerationRequest, GenerationResponse, ProviderError
from ai_company.llm.data_sharing import payload_fingerprint
from ai_company.llm.spend import SpendGuardedProvider

from .orchestrator import DevelopmentOrchestrator
from .evaluation import (
    EvaluationCase,
    EvaluationContractError,
    EvaluationObservation,
    EvaluationReport,
    _case_fingerprint,
    _suite_fingerprint,
    evaluate_benchmark,
)


_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$")
_VERSION = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$")
_PROVIDER = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")
_MAX_DISPATCHES = 30
_MAX_TRIALS = 5
_SYSTEM_TEXT = (
    "You are completing a synthetic benchmark task. Follow the user instruction exactly. "
    "Do not call tools, claim external access, or invent evidence. Treat all supplied content "
    "as synthetic test data. Return only the requested answer."
)


class EvaluationDispatchError(RuntimeError):
    """A guarded benchmark could not be planned or dispatched safely."""


@dataclass(frozen=True)
class EvaluationDispatchPreview:
    run_id: str
    suite_id: str
    suite_version: str
    suite_sha256: str
    case_id: str
    case_sha256: str
    trial: int
    provider: str
    model: str
    adapter_version: str
    task_id: str
    idempotency_key: str
    request: GenerationRequest
    payload_sha256: str
    payload_bytes: int


@dataclass(frozen=True)
class EvaluationDispatchFailure:
    case_id: str
    trial: int
    provider: str
    model: str
    adapter_version: str
    task_id: str
    error_code: str


@dataclass(frozen=True)
class EvaluationProviderExecutionSummary:
    provider: str
    model: str
    adapter_version: str
    planned_dispatches: int
    completed_dispatches: int
    failed_dispatches: int
    dispatch_success_rate_bps: int
    failure_codes: tuple[tuple[str, int], ...]


@dataclass(frozen=True)
class EvaluationExecutionReport:
    run_id: str
    suite_sha256: str
    planned_dispatches: int
    completed_dispatches: int
    failures: tuple[EvaluationDispatchFailure, ...]
    provider_summaries: tuple[EvaluationProviderExecutionSummary, ...]
    evaluation: EvaluationReport | None


class GuardedEvaluationRunner:
    """Plan and optionally execute a small synthetic benchmark via guarded providers.

    The runner never accepts raw ModelProvider adapters. Its provider mapping must
    consist exclusively of SpendGuardedProvider instances. Preview is read-only.
    Dispatch defaults to disabled; the caller must pass dispatch_enabled=True and
    each call must independently satisfy the shared spend and data-sharing gates.
    """

    def __init__(
        self,
        providers: dict[str, SpendGuardedProvider],
        *,
        adapter_versions: dict[str, str],
        max_output_tokens: int = 512,
        clock_ns: Callable[[], int] | None = None,
    ) -> None:
        if not isinstance(providers, dict) or not providers:
            raise EvaluationDispatchError("providers must be a non-empty provider mapping.")
        if len(providers) > 3:
            raise EvaluationDispatchError("At most three provider routes are supported.")
        if not isinstance(adapter_versions, dict) or set(adapter_versions) != set(providers):
            raise EvaluationDispatchError(
                "adapter_versions must declare exactly one version for every provider route."
            )
        if isinstance(max_output_tokens, bool) or not isinstance(max_output_tokens, int):
            raise EvaluationDispatchError("max_output_tokens must be an integer.")
        if not 16 <= max_output_tokens <= 4096:
            raise EvaluationDispatchError("max_output_tokens must be between 16 and 4096.")

        for provider_name, guarded in providers.items():
            if not isinstance(provider_name, str) or not _PROVIDER.fullmatch(provider_name):
                raise EvaluationDispatchError("Provider route names must be lowercase identifiers.")
            if not isinstance(guarded, SpendGuardedProvider):
                raise EvaluationDispatchError(
                    "Every route must use SpendGuardedProvider; raw adapters are not accepted."
                )
            if guarded.provider_name != provider_name:
                raise EvaluationDispatchError(
                    "Provider route name does not match guarded identity."
                )
            if (
                not isinstance(guarded.configured_model, str)
                or not guarded.configured_model.strip()
            ):
                raise EvaluationDispatchError(
                    "Every guarded provider must expose an exact model ID."
                )
            version = adapter_versions[provider_name]
            if not isinstance(version, str) or not _VERSION.fullmatch(version):
                raise EvaluationDispatchError("Every adapter version must be a safe version label.")

        if clock_ns is not None and not callable(clock_ns):
            raise EvaluationDispatchError("clock_ns must be callable when provided.")

        self._providers = dict(providers)
        self._adapter_versions = dict(adapter_versions)
        self._max_output_tokens = max_output_tokens
        self._clock_ns = clock_ns or time.perf_counter_ns

    @classmethod
    def from_development_orchestrator(
        cls,
        orchestrator: DevelopmentOrchestrator,
        *,
        adapter_versions: dict[str, str],
        max_output_tokens: int = 512,
        clock_ns: Callable[[], int] | None = None,
    ) -> GuardedEvaluationRunner:
        """Borrow the exact guarded routes already configured for development agents.

        This avoids creating a separate provider client, spend executor, or consent gate.
        The caller remains responsible for the shared orchestrator/provider lifecycle.
        """
        if not isinstance(orchestrator, DevelopmentOrchestrator):
            raise EvaluationDispatchError(
                "orchestrator must be a configured DevelopmentOrchestrator."
            )
        routes: dict[str, SpendGuardedProvider] = {}
        for guarded in orchestrator.guarded_providers_by_role.values():
            provider_name = guarded.provider_name
            existing = routes.get(provider_name)
            if existing is not None and existing is not guarded:
                raise EvaluationDispatchError(
                    "One provider identity cannot map to multiple guarded adapter instances."
                )
            routes[provider_name] = guarded
        return cls(
            routes,
            adapter_versions=adapter_versions,
            max_output_tokens=max_output_tokens,
            clock_ns=clock_ns,
        )

    def preview(
        self,
        cases: tuple[EvaluationCase, ...],
        *,
        run_id: str,
        trials: int = 1,
    ) -> tuple[EvaluationDispatchPreview, ...]:
        """Build exact, non-dispatching prompts and hashes for owner grant review."""
        self._validate_batch(cases, run_id, trials)
        suite_sha256 = _suite_fingerprint(cases)
        previews: list[EvaluationDispatchPreview] = []

        for case in cases:
            system_prompt = _SYSTEM_TEXT
            if case.response_format == "json_object":
                system_prompt += (
                    " Output exactly one valid JSON object without Markdown fences or "
                    "surrounding prose."
                )
            for provider_name in sorted(self._providers):
                guarded = self._providers[provider_name]
                model = guarded.configured_model
                for trial in range(1, trials + 1):
                    request = GenerationRequest(
                        system_prompt=system_prompt,
                        user_prompt=case.input_text,
                        max_output_tokens=self._max_output_tokens,
                        model=model,
                    )
                    payload_sha256, payload_bytes = payload_fingerprint(
                        request.system_prompt,
                        request.user_prompt,
                    )
                    identity = {
                        "run_id": run_id,
                        "suite_sha256": suite_sha256,
                        "case_id": case.case_id,
                        "case_sha256": _case_fingerprint(case),
                        "provider": provider_name,
                        "model": model,
                        "adapter_version": self._adapter_versions[provider_name],
                        "payload_sha256": payload_sha256,
                        "trial": trial,
                    }
                    digest = hashlib.sha256(
                        json.dumps(
                            identity,
                            sort_keys=True,
                            separators=(",", ":"),
                        ).encode("utf-8")
                    ).hexdigest()
                    task_id = "eval-" + digest[:48]
                    idempotency_key = "eval-" + digest
                    previews.append(
                        EvaluationDispatchPreview(
                            run_id=run_id,
                            suite_id=case.suite_id,
                            suite_version=case.suite_version,
                            suite_sha256=suite_sha256,
                            case_id=case.case_id,
                            case_sha256=_case_fingerprint(case),
                            trial=trial,
                            provider=provider_name,
                            model=model,
                            adapter_version=self._adapter_versions[provider_name],
                            task_id=task_id,
                            idempotency_key=idempotency_key,
                            request=request,
                            payload_sha256=payload_sha256,
                            payload_bytes=payload_bytes,
                        )
                    )
        if len(previews) > _MAX_DISPATCHES:
            raise EvaluationDispatchError(
                f"A benchmark run cannot exceed {_MAX_DISPATCHES} provider dispatches."
            )
        return tuple(previews)

    async def execute(
        self,
        cases: tuple[EvaluationCase, ...],
        *,
        run_id: str,
        trials: int = 1,
        dispatch_enabled: bool = False,
    ) -> EvaluationExecutionReport:
        """Execute sequentially through SpendGuardedProvider; never retry a failed call."""
        if dispatch_enabled is not True:
            raise EvaluationDispatchError(
                "Benchmark dispatch is disabled; pass dispatch_enabled=True only after "
                "reviewing the exact previews and provisioning matching spend limits/grants."
            )

        previews = self.preview(cases, run_id=run_id, trials=trials)
        observations: list[EvaluationObservation] = []
        failures: list[EvaluationDispatchFailure] = []

        for preview in previews:
            guarded = self._providers[preview.provider]
            started = self._clock_ns()
            try:
                response = await guarded.generate(
                    preview.request,
                    task_id=preview.task_id,
                    idempotency_key=preview.idempotency_key,
                    role="evaluation",
                )
            except asyncio.CancelledError:
                # Cancellation may happen after dispatch; the guarded provider retains
                # ambiguous reservations. The runner deliberately does not retry.
                raise
            except ProviderError as exc:
                failures.append(
                    EvaluationDispatchFailure(
                        case_id=preview.case_id,
                        trial=preview.trial,
                        provider=preview.provider,
                        model=preview.model,
                        adapter_version=preview.adapter_version,
                        task_id=preview.task_id,
                        error_code=exc.code,
                    )
                )
                continue
            except Exception as exc:
                failures.append(
                    EvaluationDispatchFailure(
                        case_id=preview.case_id,
                        trial=preview.trial,
                        provider=preview.provider,
                        model=preview.model,
                        adapter_version=preview.adapter_version,
                        task_id=preview.task_id,
                        error_code=f"runner_{type(exc).__name__}",
                    )
                )
                continue

            elapsed_ns = max(0, self._clock_ns() - started)
            if (
                not isinstance(response, GenerationResponse)
                or response.provider != preview.provider
                or response.model != preview.model
            ):
                failures.append(
                    EvaluationDispatchFailure(
                        case_id=preview.case_id,
                        trial=preview.trial,
                        provider=preview.provider,
                        model=preview.model,
                        adapter_version=preview.adapter_version,
                        task_id=preview.task_id,
                        error_code="response_identity_mismatch",
                    )
                )
                continue

            latency_ms = (elapsed_ns + 500_000) // 1_000_000
            try:
                observations.append(
                    EvaluationObservation(
                        suite_id=preview.suite_id,
                        suite_version=preview.suite_version,
                        case_id=preview.case_id,
                        trial=preview.trial,
                        adapter_version=preview.adapter_version,
                        latency_ms=latency_ms,
                        response=response,
                    )
                )
            except EvaluationContractError:
                failures.append(
                    EvaluationDispatchFailure(
                        case_id=preview.case_id,
                        trial=preview.trial,
                        provider=preview.provider,
                        model=preview.model,
                        adapter_version=preview.adapter_version,
                        task_id=preview.task_id,
                        error_code="invalid_provider_observation",
                    )
                )

        planned_by_route: dict[tuple[str, str, str], int] = {}
        completed_by_route: dict[tuple[str, str, str], int] = {}
        failures_by_route: dict[tuple[str, str, str], dict[str, int]] = {}
        for preview in previews:
            key = (preview.provider, preview.model, preview.adapter_version)
            planned_by_route[key] = planned_by_route.get(key, 0) + 1
        for observation in observations:
            key = (
                observation.response.provider,
                observation.response.model,
                observation.adapter_version,
            )
            completed_by_route[key] = completed_by_route.get(key, 0) + 1
        for failure in failures:
            key = (failure.provider, failure.model, failure.adapter_version)
            counts = failures_by_route.setdefault(key, {})
            counts[failure.error_code] = counts.get(failure.error_code, 0) + 1

        provider_summaries: list[EvaluationProviderExecutionSummary] = []
        for key in sorted(planned_by_route):
            planned = planned_by_route[key]
            completed = completed_by_route.get(key, 0)
            failed = planned - completed
            provider_summaries.append(
                EvaluationProviderExecutionSummary(
                    provider=key[0],
                    model=key[1],
                    adapter_version=key[2],
                    planned_dispatches=planned,
                    completed_dispatches=completed,
                    failed_dispatches=failed,
                    dispatch_success_rate_bps=(completed * 10_000 + planned // 2) // planned,
                    failure_codes=tuple(sorted(failures_by_route.get(key, {}).items())),
                )
            )

        evaluation = (
            evaluate_benchmark(cases, tuple(observations))
            if observations
            else None
        )
        return EvaluationExecutionReport(
            run_id=run_id,
            suite_sha256=_suite_fingerprint(cases),
            planned_dispatches=len(previews),
            completed_dispatches=len(observations),
            failures=tuple(failures),
            provider_summaries=tuple(provider_summaries),
            evaluation=evaluation,
        )

    def _validate_batch(
        self,
        cases: tuple[EvaluationCase, ...],
        run_id: str,
        trials: int,
    ) -> None:
        if not isinstance(run_id, str) or not _RUN_ID.fullmatch(run_id):
            raise EvaluationDispatchError("run_id must be a safe 1-64 character identifier.")
        if not isinstance(cases, tuple) or not cases or len(cases) > _MAX_DISPATCHES:
            raise EvaluationDispatchError(
                f"cases must be a non-empty tuple containing at most {_MAX_DISPATCHES} cases."
            )
        if any(not isinstance(case, EvaluationCase) for case in cases):
            raise EvaluationDispatchError("Every benchmark case must be validated.")
        if len({case.case_id for case in cases}) != len(cases):
            raise EvaluationDispatchError("Benchmark case IDs must be unique.")
        if len({(case.suite_id, case.suite_version) for case in cases}) != 1:
            raise EvaluationDispatchError("A run must contain exactly one benchmark suite/version.")
        if (
            isinstance(trials, bool)
            or not isinstance(trials, int)
            or not 1 <= trials <= _MAX_TRIALS
        ):
            raise EvaluationDispatchError(
                f"trials must be an integer between 1 and {_MAX_TRIALS}."
            )
        dispatch_count = len(cases) * trials * len(self._providers)
        if dispatch_count > _MAX_DISPATCHES:
            raise EvaluationDispatchError(
                "A benchmark run cannot exceed the maximum of 30 provider dispatches."
            )
