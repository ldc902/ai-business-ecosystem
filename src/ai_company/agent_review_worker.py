from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, Awaitable, Callable


class AgentReviewWorkerError(RuntimeError):
    """A bounded local reviewer-worker configuration or poll failed safely."""


@dataclass(frozen=True, slots=True)
class AgentReviewWorkerSummary:
    reviews_recorded: int
    idle_polls: int
    outcomes: tuple[dict[str, Any], ...]
    approval_enabled: bool = False
    execution_enabled: bool = False


class LocalAgentReviewWorker:
    """Run a bounded number of independent evidence-gate reviews and then exit."""

    def __init__(
        self,
        review_client: Any,
        *,
        max_reviews: int = 1,
        max_idle_polls: int = 3,
        poll_interval_seconds: float = 2.0,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        if review_client is None or not callable(getattr(review_client, "process_once", None)):
            raise TypeError("review_client must provide an async process_once() method.")
        if not asyncio.iscoroutinefunction(review_client.process_once):
            raise TypeError("review_client.process_once() must be asynchronous.")
        if isinstance(max_reviews, bool) or not isinstance(max_reviews, int) or not 1 <= max_reviews <= 100:
            raise ValueError("max_reviews must be an integer between 1 and 100.")
        if (
            isinstance(max_idle_polls, bool)
            or not isinstance(max_idle_polls, int)
            or not 1 <= max_idle_polls <= 60
        ):
            raise ValueError("max_idle_polls must be an integer between 1 and 60.")
        if (
            isinstance(poll_interval_seconds, bool)
            or not isinstance(poll_interval_seconds, (int, float))
            or not 0.1 <= poll_interval_seconds <= 30
        ):
            raise ValueError("poll_interval_seconds must be between 0.1 and 30 seconds.")
        if not callable(sleep):
            raise TypeError("sleep must be callable.")

        self.review_client = review_client
        self.max_reviews = max_reviews
        self.max_idle_polls = max_idle_polls
        self.poll_interval_seconds = float(poll_interval_seconds)
        self._sleep = sleep

    async def run(self) -> AgentReviewWorkerSummary:
        outcomes: list[dict[str, Any]] = []
        idle_polls = 0
        while len(outcomes) < self.max_reviews and idle_polls < self.max_idle_polls:
            outcome = await self.review_client.process_once()
            if outcome is None:
                idle_polls += 1
                if idle_polls < self.max_idle_polls and len(outcomes) < self.max_reviews:
                    await self._sleep(self.poll_interval_seconds)
                continue
            semantic_status = outcome.get("semantic_assessment_status", "not_run") if isinstance(outcome, dict) else None
            semantic_count = outcome.get("semantic_criteria_assessed", 0) if isinstance(outcome, dict) else None
            validation_status = outcome.get("validation_evidence_status", "not_supplied") if isinstance(outcome, dict) else None
            validation_count_fields = (
                "validation_evidence_test_count",
                "validation_evidence_passed_count",
                "validation_evidence_failure_count",
                "validation_evidence_error_count",
                "validation_evidence_skipped_count",
            )
            validation_counts_valid = isinstance(outcome, dict) and all(
                value is None
                or (
                    isinstance(value, int)
                    and not isinstance(value, bool)
                    and value >= 0
                )
                for value in (outcome.get(key) for key in validation_count_fields)
            )
            if (
                not isinstance(outcome, dict)
                or not isinstance(outcome.get("run_id"), str)
                or not outcome["run_id"]
                or outcome.get("verdict") != "blocked"
                or outcome.get("run_status_changed") is not False
                or outcome.get("approval_enabled") is not False
                or outcome.get("code_execution_enabled") is not False
                or semantic_status not in {
                    "not_run",
                    "not_configured",
                    "failed",
                    "skipped_unverified_artifact",
                    "completed",
                }
                or isinstance(semantic_count, bool)
                or not isinstance(semantic_count, int)
                or not 0 <= semantic_count <= 10
                or (semantic_status == "completed" and semantic_count < 1)
                or (semantic_status != "completed" and semantic_count != 0)
                or validation_status not in {
                    "not_supplied",
                    "verification_failed",
                    "source_mismatch",
                    "matched_passed",
                    "matched_failed",
                    "matched_incomplete",
                }
                or not validation_counts_valid
            ):
                raise AgentReviewWorkerError(
                    "Reviewer outcome did not satisfy the blocked, bounded semantic-review contract."
                )
            outcomes.append(
                {
                    "run_id": outcome["run_id"],
                    "review_message_id": outcome.get("review_message_id"),
                    "source_message_id": outcome.get("source_message_id"),
                    "verdict": "blocked",
                    "findings_count": outcome.get("findings_count", 0),
                    "artifact_bytes_verified": outcome.get("artifact_bytes_verified") is True,
                    "semantic_assessment_status": outcome.get("semantic_assessment_status", "not_run"),
                    "semantic_criteria_assessed": outcome.get("semantic_criteria_assessed", 0),
                    "semantic_model_name": outcome.get("semantic_model_name"),
                    "validation_evidence_status": validation_status,
                    **{
                        key: outcome.get(key)
                        for key in validation_count_fields
                    },
                    "validation_evidence_source_branch": outcome.get(
                        "validation_evidence_source_branch"
                    ),
                    "validation_evidence_source_sha": outcome.get(
                        "validation_evidence_source_sha"
                    ),
                }
            )
            idle_polls = 0

        return AgentReviewWorkerSummary(
            reviews_recorded=len(outcomes),
            idle_polls=idle_polls,
            outcomes=tuple(outcomes),
        )
