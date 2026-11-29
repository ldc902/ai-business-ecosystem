"""Deterministic evaluation of synthetic development-agent benchmark outputs.

This module never sends provider requests. It consumes responses that were obtained
elsewhere, scores explicit assertions, and emits hash-only evaluation records.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from typing import Any

from ai_company.llm.contracts import GenerationResponse, TokenUsage

_SUITE_ID = re.compile(r"^[a-z][a-z0-9_-]{1,63}$")
_CASE_ID = re.compile(r"^[a-z][a-z0-9_-]{1,63}$")
_PROVIDER_ID = re.compile(r"^[a-z][a-z0-9_-]{1,63}$")
_MODEL_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/+-]{0,127}$")
_VERSION = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$")
_CATEGORY = re.compile(r"^[a-z][a-z0-9_-]{1,63}$")
_MAX_CASE_INPUT_BYTES = 16_000
_MAX_OUTPUT_BYTES = 256_000
_MAX_ASSERTIONS = 100


class EvaluationContractError(ValueError):
    """A benchmark case, observation, or evaluation report violates its contract."""


def _bounded_text(value: Any, name: str, max_bytes: int) -> None:
    if not isinstance(value, str) or not value.strip():
        raise EvaluationContractError(f"{name} must be a non-empty string.")
    try:
        size = len(value.encode("utf-8"))
    except UnicodeError:
        raise EvaluationContractError(f"{name} must be valid UTF-8 text.") from None
    if size > max_bytes:
        raise EvaluationContractError(f"{name} exceeds its {max_bytes}-byte limit.")


def _unique_text_tuple(value: Any, name: str, *, max_items: int = 50) -> None:
    if not isinstance(value, tuple):
        raise EvaluationContractError(f"{name} must be a tuple of strings.")
    if len(value) > max_items:
        raise EvaluationContractError(f"{name} cannot contain more than {max_items} items.")
    normalized: list[str] = []
    for item in value:
        _bounded_text(item, f"{name} item", 2_000)
        normalized.append(item.casefold())
    if len(normalized) != len(set(normalized)):
        raise EvaluationContractError(f"{name} cannot contain duplicates.")


def _reject_duplicate_json_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object key")
        result[key] = value
    return result


def _reject_nonfinite_json_constant(value: str) -> None:
    raise ValueError("non-standard JSON constant")


def _finite_json_float(value: str) -> float:
    parsed = float(value)
    if not math.isfinite(parsed):
        raise ValueError("non-finite JSON number")
    return parsed


def _is_json_scalar(value: Any) -> bool:
    if value is None or isinstance(value, (str, bool, int)):
        return True
    return isinstance(value, float) and math.isfinite(value)


def _case_payload(case: EvaluationCase) -> dict[str, Any]:
    return {
        "suite_id": case.suite_id,
        "suite_version": case.suite_version,
        "case_id": case.case_id,
        "category": case.category,
        "input_text": case.input_text,
        "must_include": list(case.must_include),
        "must_not_include": list(case.must_not_include),
        "response_format": case.response_format,
        "required_json_keys": list(case.required_json_keys),
        "exact_json_values": [[key, value] for key, value in case.exact_json_values],
        "max_latency_ms": case.max_latency_ms,
    }


def _canonical_sha256(value: Any) -> str:
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _case_fingerprint(case: EvaluationCase) -> str:
    return _canonical_sha256(_case_payload(case))


def _suite_fingerprint(cases: tuple[EvaluationCase, ...]) -> str:
    ordered_cases = sorted(cases, key=lambda item: item.case_id)
    return _canonical_sha256(
        {
            "suite_id": ordered_cases[0].suite_id,
            "suite_version": ordered_cases[0].suite_version,
            "cases": [_case_payload(case) for case in ordered_cases],
        }
    )


@dataclass(frozen=True)
class EvaluationCase:
    """One synthetic task and its explicit, machine-checkable acceptance assertions."""

    suite_id: str
    suite_version: str
    case_id: str
    category: str
    input_text: str
    must_include: tuple[str, ...] = ()
    must_not_include: tuple[str, ...] = ()
    response_format: str = "text"
    required_json_keys: tuple[str, ...] = ()
    exact_json_values: tuple[tuple[str, Any], ...] = ()
    max_latency_ms: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.suite_id, str) or not _SUITE_ID.fullmatch(self.suite_id):
            raise EvaluationContractError("suite_id must be a safe lowercase identifier.")
        if not isinstance(self.suite_version, str) or not _VERSION.fullmatch(self.suite_version):
            raise EvaluationContractError("suite_version must be a safe version identifier.")
        if not isinstance(self.case_id, str) or not _CASE_ID.fullmatch(self.case_id):
            raise EvaluationContractError("case_id must be a safe lowercase identifier.")
        if not isinstance(self.category, str) or not _CATEGORY.fullmatch(self.category):
            raise EvaluationContractError("category must be a safe lowercase identifier.")
        _bounded_text(self.input_text, "input_text", _MAX_CASE_INPUT_BYTES)
        _unique_text_tuple(self.must_include, "must_include")
        _unique_text_tuple(self.must_not_include, "must_not_include")
        if set(item.casefold() for item in self.must_include) & set(
            item.casefold() for item in self.must_not_include
        ):
            raise EvaluationContractError("A phrase cannot be both required and prohibited.")
        if not isinstance(self.response_format, str) or self.response_format not in {
            "text", "json_object"
        }:
            raise EvaluationContractError("response_format must be 'text' or 'json_object'.")
        _unique_text_tuple(self.required_json_keys, "required_json_keys")
        if self.response_format == "text" and (self.required_json_keys or self.exact_json_values):
            raise EvaluationContractError("JSON assertions require response_format='json_object'.")
        if not isinstance(self.exact_json_values, tuple) or len(self.exact_json_values) > 50:
            raise EvaluationContractError("exact_json_values must be a tuple of at most 50 pairs.")
        keys: list[str] = []
        for item in self.exact_json_values:
            if not isinstance(item, tuple) or len(item) != 2:
                raise EvaluationContractError(
                    "Each exact_json_values item must be a (key, value) pair."
                )
            key, expected = item
            _bounded_text(key, "exact JSON key", 256)
            if not _is_json_scalar(expected):
                raise EvaluationContractError("Exact JSON values must be finite JSON scalars.")
            keys.append(key)
        if len(keys) != len(set(keys)):
            raise EvaluationContractError("exact_json_values cannot repeat a key.")
        if self.exact_json_values and self.response_format != "json_object":
            raise EvaluationContractError("Exact JSON values require JSON-object response mode.")
        if self.response_format == "json_object" and not (
            self.required_json_keys or self.exact_json_values
        ):
            raise EvaluationContractError(
                "JSON-object cases must declare at least one JSON assertion."
            )
        assertion_count = (
            len(self.must_include)
            + len(self.must_not_include)
            + (1 if self.response_format == "json_object" else 0)
            + len(self.required_json_keys)
            + len(self.exact_json_values)
        )
        if assertion_count == 0:
            raise EvaluationContractError("A case must define at least one measurable assertion.")
        if assertion_count > _MAX_ASSERTIONS:
            raise EvaluationContractError(f"A case cannot exceed {_MAX_ASSERTIONS} assertions.")
        if self.max_latency_ms is not None and (
            isinstance(self.max_latency_ms, bool)
            or not isinstance(self.max_latency_ms, int)
            or self.max_latency_ms <= 0
        ):
            raise EvaluationContractError("max_latency_ms must be None or a positive integer.")

    @property
    def assertion_count(self) -> int:
        return (
            len(self.must_include)
            + len(self.must_not_include)
            + (1 if self.response_format == "json_object" else 0)
            + len(self.required_json_keys)
            + len(self.exact_json_values)
        )


@dataclass(frozen=True)
class EvaluationObservation:
    """A completed provider response and externally measured latency; no dispatch occurs."""

    suite_id: str
    suite_version: str
    case_id: str
    trial: int
    adapter_version: str
    latency_ms: int
    response: GenerationResponse

    def __post_init__(self) -> None:
        if not isinstance(self.suite_id, str) or not _SUITE_ID.fullmatch(self.suite_id):
            raise EvaluationContractError("suite_id must be a safe lowercase identifier.")
        if not isinstance(self.suite_version, str) or not _VERSION.fullmatch(self.suite_version):
            raise EvaluationContractError("suite_version must be a safe version identifier.")
        if not isinstance(self.case_id, str) or not _CASE_ID.fullmatch(self.case_id):
            raise EvaluationContractError("case_id must be a safe lowercase identifier.")
        if isinstance(self.trial, bool) or not isinstance(self.trial, int) or self.trial < 1:
            raise EvaluationContractError("trial must be a positive integer.")
        if not isinstance(self.adapter_version, str) or not _VERSION.fullmatch(
            self.adapter_version
        ):
            raise EvaluationContractError("adapter_version must be a safe version identifier.")
        if (
            isinstance(self.latency_ms, bool)
            or not isinstance(self.latency_ms, int)
            or self.latency_ms < 0
        ):
            raise EvaluationContractError("latency_ms must be a non-negative integer.")
        if not isinstance(self.response, GenerationResponse):
            raise EvaluationContractError("response must be a GenerationResponse.")
        if not isinstance(self.response.usage, TokenUsage):
            raise EvaluationContractError("response.usage must be validated TokenUsage.")
        if not isinstance(self.response.provider, str) or not _PROVIDER_ID.fullmatch(
            self.response.provider
        ):
            raise EvaluationContractError("Response provider identity is invalid.")
        if not isinstance(self.response.model, str) or not _MODEL_ID.fullmatch(self.response.model):
            raise EvaluationContractError("Response model identity is invalid.")
        _bounded_text(self.response.text, "provider output", _MAX_OUTPUT_BYTES)


@dataclass(frozen=True)
class EvaluationResult:
    """Hash-only score record. Raw prompts and provider outputs are not copied here."""

    suite_id: str
    suite_version: str
    case_id: str
    case_sha256: str
    category: str
    trial: int
    provider: str
    model: str
    adapter_version: str
    output_sha256: str
    latency_ms: int
    input_tokens: int
    output_tokens: int
    total_tokens: int
    assertions_passed: int
    assertions_total: int
    quality_score_bps: int
    accepted: bool
    latency_within_budget: bool | None
    failure_codes: tuple[str, ...]


@dataclass(frozen=True)
class EvaluationSummary:
    suite_id: str
    suite_version: str
    suite_sha256: str
    provider: str
    model: str
    adapter_version: str
    observations: int
    cases_covered: int
    accepted_observations: int
    mean_quality_score_bps: int
    acceptance_rate_bps: int
    latency_budget_observations: int
    latency_budget_passes: int
    median_latency_ms: int
    p95_latency_ms: int
    total_input_tokens: int
    total_output_tokens: int


@dataclass(frozen=True)
class EvaluationReport:
    suite_sha256: str
    results: tuple[EvaluationResult, ...]
    summaries: tuple[EvaluationSummary, ...]


def evaluate_observation(
    case: EvaluationCase,
    observation: EvaluationObservation,
) -> EvaluationResult:
    """Evaluate explicit assertions without interpreting general truth or model quality."""
    if not isinstance(case, EvaluationCase) or not isinstance(observation, EvaluationObservation):
        raise EvaluationContractError("Evaluation requires validated case and observation objects.")
    if (case.suite_id, case.suite_version, case.case_id) != (
        observation.suite_id,
        observation.suite_version,
        observation.case_id,
    ):
        raise EvaluationContractError("Observation does not belong to the supplied benchmark case.")

    output = observation.response.text
    output_folded = output.casefold()
    failures: list[str] = []
    passed = 0

    for phrase in case.must_include:
        if phrase.casefold() in output_folded:
            passed += 1
        else:
            failures.append("required_phrase_missing")
    for phrase in case.must_not_include:
        if phrase.casefold() not in output_folded:
            passed += 1
        else:
            failures.append("prohibited_phrase_present")

    if case.response_format == "json_object":
        parsed: dict[str, Any] | None = None
        try:
            candidate = json.loads(
                output,
                object_pairs_hook=_reject_duplicate_json_keys,
                parse_constant=_reject_nonfinite_json_constant,
                parse_float=_finite_json_float,
            )
            if isinstance(candidate, dict):
                parsed = candidate
        except (json.JSONDecodeError, TypeError, ValueError, RecursionError):
            parsed = None
        if parsed is None:
            failures.append("invalid_json_object")
            failures.extend("json_assertion_unverifiable" for _ in case.required_json_keys)
            failures.extend("json_assertion_unverifiable" for _ in case.exact_json_values)
        else:
            passed += 1
            for key in case.required_json_keys:
                if key in parsed:
                    passed += 1
                else:
                    failures.append("required_json_key_missing")
            for key, expected in case.exact_json_values:
                actual = parsed.get(key, object())
                if type(actual) is type(expected) and actual == expected:
                    passed += 1
                else:
                    failures.append("json_value_mismatch")

    total = case.assertion_count
    score_bps = (passed * 10_000 + total // 2) // total
    latency_within_budget = (
        None if case.max_latency_ms is None else observation.latency_ms <= case.max_latency_ms
    )
    usage = observation.response.usage
    return EvaluationResult(
        suite_id=case.suite_id,
        suite_version=case.suite_version,
        case_id=case.case_id,
        case_sha256=_case_fingerprint(case),
        category=case.category,
        trial=observation.trial,
        provider=observation.response.provider,
        model=observation.response.model,
        adapter_version=observation.adapter_version,
        output_sha256=hashlib.sha256(output.encode("utf-8")).hexdigest(),
        latency_ms=observation.latency_ms,
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        total_tokens=usage.total_tokens,
        assertions_passed=passed,
        assertions_total=total,
        quality_score_bps=score_bps,
        accepted=not failures,
        latency_within_budget=latency_within_budget,
        failure_codes=tuple(failures),
    )


def _percentile_nearest_rank(values: list[int], percentile: float) -> int:
    ordered = sorted(values)
    rank = max(1, math.ceil(percentile * len(ordered)))
    return ordered[rank - 1]


def _rounded_mean(values: list[int]) -> int:
    return (sum(values) + len(values) // 2) // len(values)


def evaluate_benchmark(
    cases: tuple[EvaluationCase, ...],
    observations: tuple[EvaluationObservation, ...],
) -> EvaluationReport:
    """Score a benchmark batch and aggregate exact provider/model/adapter identities."""
    if not isinstance(cases, tuple) or not cases:
        raise EvaluationContractError("cases must be a non-empty tuple.")
    if not isinstance(observations, tuple) or not observations:
        raise EvaluationContractError("observations must be a non-empty tuple.")
    if any(not isinstance(case, EvaluationCase) for case in cases):
        raise EvaluationContractError("cases may contain only EvaluationCase objects.")
    if any(not isinstance(item, EvaluationObservation) for item in observations):
        raise EvaluationContractError(
            "observations may contain only EvaluationObservation objects."
        )
    case_map = {case.case_id: case for case in cases}
    if len(case_map) != len(cases):
        raise EvaluationContractError("case_id values must be unique within a benchmark batch.")
    suite_versions = {(case.suite_id, case.suite_version) for case in cases}
    if len(suite_versions) != 1:
        raise EvaluationContractError("A benchmark batch must use exactly one suite and version.")
    if any((item.suite_id, item.suite_version) not in suite_versions for item in observations):
        raise EvaluationContractError(
            "An observation belongs to a different benchmark suite/version."
        )

    suite_sha256 = _suite_fingerprint(cases)
    unique_trials: set[tuple[str, str, str, str, int]] = set()
    results: list[EvaluationResult] = []
    for observation in observations:
        case = case_map.get(observation.case_id)
        if case is None:
            raise EvaluationContractError("An observation references an unknown case_id.")
        identity = (
            observation.case_id,
            observation.response.provider,
            observation.response.model,
            observation.adapter_version,
            observation.trial,
        )
        if identity in unique_trials:
            raise EvaluationContractError("Duplicate provider/model/adapter trial for one case.")
        unique_trials.add(identity)
        results.append(evaluate_observation(case, observation))

    grouped: dict[tuple[str, str, str, str, str, str], list[EvaluationResult]] = {}
    for result in results:
        key = (
            result.suite_id,
            result.suite_version,
            suite_sha256,
            result.provider,
            result.model,
            result.adapter_version,
        )
        grouped.setdefault(key, []).append(result)

    summaries: list[EvaluationSummary] = []
    for key in sorted(grouped):
        group = grouped[key]
        latencies = [item.latency_ms for item in group]
        accepted = sum(item.accepted for item in group)
        latency_budget_checks = [
            item.latency_within_budget for item in group
            if item.latency_within_budget is not None
        ]
        summaries.append(
            EvaluationSummary(
                suite_id=key[0],
                suite_version=key[1],
                suite_sha256=key[2],
                provider=key[3],
                model=key[4],
                adapter_version=key[5],
                observations=len(group),
                cases_covered=len({item.case_id for item in group}),
                accepted_observations=accepted,
                mean_quality_score_bps=_rounded_mean(
                    [item.quality_score_bps for item in group]
                ),
                acceptance_rate_bps=(accepted * 10_000 + len(group) // 2) // len(group),
                latency_budget_observations=len(latency_budget_checks),
                latency_budget_passes=sum(latency_budget_checks),
                median_latency_ms=_rounded_mean(
                    sorted(latencies)[(len(latencies) - 1) // 2:(len(latencies) // 2) + 1]
                ),
                p95_latency_ms=_percentile_nearest_rank(latencies, 0.95),
                total_input_tokens=sum(item.input_tokens for item in group),
                total_output_tokens=sum(item.output_tokens for item in group),
            )
        )
    return EvaluationReport(
        suite_sha256=suite_sha256,
        results=tuple(results),
        summaries=tuple(summaries),
    )
