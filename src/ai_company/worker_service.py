from __future__ import annotations

import argparse
import asyncio
import json
import logging
import math
import os
import signal
import sys
import uuid
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta, timezone
from typing import Any, Sequence

from .research_catalog import ALLOWED_RESEARCH_HOSTS, ALLOWED_RESEARCH_URLS, SOURCE_BY_ID, SOURCE_CATALOG
from .autonomy import AutonomyController
from .operational_controls import OperationalControlLedger
from .config import get_settings, validate_live_mode_readiness
from .development.contracts import DevelopmentContractError, DevelopmentTask
from .development.factory import build_development_orchestrator
from .llm.data_sharing import ProviderDataSharingLedger
from .portfolio_registry import PortfolioError, PortfolioRegistry, is_full_git_sha
from .proposal_artifacts import ProposalArtifactStore
from .agent_run_ledger import AgentRunLedger
from .agent_message_ledger import AgentMessageLedger
from .agent_registry import AgentRegistry
from .agent_run_worker import NoProviderAgentRunHandler
from .owner_goal_ledger import OwnerGoalLedger
from .goal_run_planner import GoalRunPlanner, GoalTaskAssignmentHandler
from .runtime_lock import DatabaseProcessLock
from .council_queue import CouncilReviewTaskHandler, enqueue_council_review
from .providers import LLMGateway
from .llm.review_sharing import (
    BusinessReviewSharingAdmin,
    BusinessReviewSharingExecutor,
    BusinessReviewSharingLedger,
)
from .llm.spend_ledger import (
    ProviderSpendAdmin,
    ProviderSpendExecutor,
    ProviderSpendLedger,
)
from .storage import Store
from .scheduler import DurableScheduler
from .source_evidence import EvidenceStore, PublicSourceFetcher, SourceIngestionError, SourcePolicy
from .worker import HandlerRegistry, QueueWorker, SafeTaskError
from .work_queue import WorkItem, WorkQueue


LOGGER = logging.getLogger("ai_company.worker_service")
_MAX_WORKERS = 4
_HEALTH_SCHEDULE_INTERVAL_SECONDS = 900
_MAX_RECOVERY_BACKOFF_SECONDS = 60.0


def _recovery_backoff_seconds(base_interval: float, consecutive_failures: int) -> float:
    """Return a bounded deterministic delay for consecutive loop-level failures."""
    if (
        isinstance(base_interval, bool)
        or not isinstance(base_interval, (int, float))
        or not math.isfinite(float(base_interval))
        or base_interval <= 0
    ):
        raise ValueError("base_interval must be a positive finite number.")
    if (
        isinstance(consecutive_failures, bool)
        or not isinstance(consecutive_failures, int)
        or consecutive_failures < 1
    ):
        raise ValueError("consecutive_failures must be a positive integer.")

    # Worker/scheduler intervals are at least 0.05 seconds. Capping the exponent
    # avoids unbounded integer growth while still reaching the 60-second ceiling.
    exponent = min(consecutive_failures - 1, 16)
    return min(
        _MAX_RECOVERY_BACKOFF_SECONDS,
        float(base_interval) * (2.0 ** exponent),
    )


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class WorkerServiceHealth:
    state: str
    started_at: str | None
    last_heartbeat_at: str | None
    last_poll_at: str | None
    last_task_completed_at: str | None
    last_scheduler_tick_at: str | None
    scheduled_occurrences_enqueued: int
    scheduler_error_count: int
    worker_error_count: int
    worker_backoff_seconds: float
    scheduler_backoff_seconds: float
    last_error_type: str | None


class WorkerService:
    """Supervise bounded allowlisted workers and a durable recurring-job scheduler.

    The service is intentionally single-node and local-first. It emits structured health
    events to stdout for a future process supervisor. Registered handlers cover internal
    health reports, deterministic autonomy, a fixed catalog of read-only public-source fetches,
    gated business-opportunity review, and demo-only portfolio prompt preflight. The portfolio
    preflight never calls a model provider or executes generated code. No browser session,
    private-account, public-write, or financial handler is registered. Research content is
    stored as untrusted evidence and is not sent to an LLM.
    """

    def __init__(
        self,
        database_path: str,
        *,
        worker_count: int = 1,
        lease_seconds: int = 30,
        heartbeat_interval: float = 5.0,
        poll_interval: float = 1.0,
        task_timeout_seconds: float | None = None,
        health_interval: float = 30.0,
        scheduler_interval: float = 5.0,
    ) -> None:
        if isinstance(worker_count, bool) or not isinstance(worker_count, int):
            raise ValueError("worker_count must be an integer.")
        if not 1 <= worker_count <= _MAX_WORKERS:
            raise ValueError(f"worker_count must be between 1 and {_MAX_WORKERS}.")
        if isinstance(health_interval, bool) or not isinstance(health_interval, (int, float)):
            raise ValueError("health_interval must be a number.")
        if not 1.0 <= health_interval <= 3600.0:
            raise ValueError("health_interval must be between 1 and 3600 seconds.")
        if isinstance(scheduler_interval, bool) or not isinstance(scheduler_interval, (int, float)):
            raise ValueError("scheduler_interval must be a number.")
        if not 0.1 <= scheduler_interval <= 60.0:
            raise ValueError("scheduler_interval must be between 0.1 and 60 seconds.")

        self.settings = replace(get_settings(), database_path=database_path)
        self.runtime_lock = DatabaseProcessLock(database_path)
        validate_live_mode_readiness(self.settings)
        self.operational_controls = OperationalControlLedger(database_path)
        self.queue = WorkQueue(database_path, enforce_operational_controls=True)
        self.provider_spend_ledger = ProviderSpendLedger(
            database_path, enforce_operational_controls=True
        )
        self.provider_data_sharing_ledger = ProviderDataSharingLedger(database_path)
        self.provider_spend_admin = ProviderSpendAdmin(self.provider_spend_ledger)
        self.provider_spend_executor = ProviderSpendExecutor(self.provider_spend_ledger)
        self.review_sharing_ledger = BusinessReviewSharingLedger(database_path)
        self.review_sharing_admin = BusinessReviewSharingAdmin(self.review_sharing_ledger)
        self.review_sharing_executor = BusinessReviewSharingExecutor(self.review_sharing_ledger)
        self.gateway = LLMGateway(
            self.settings.providers,
            self.settings.demo_mode,
            timeout_seconds=self.settings.llm_timeout_seconds,
            spend_gate=self.provider_spend_executor,
            data_sharing_gate=self.review_sharing_executor,
            spend_project_id=self.settings.provider_spend_project_id,
        )
        self.store = Store(database_path)
        self.autonomy = AutonomyController(database_path)
        self.portfolio_registry = PortfolioRegistry(database_path)
        self.proposal_artifact_store = ProposalArtifactStore(database_path)
        self.owner_goal_ledger = OwnerGoalLedger(database_path)
        self.agent_message_ledger = AgentMessageLedger(database_path)
        self.agent_registry = AgentRegistry(database_path)
        self.agent_run_ledger = AgentRunLedger(database_path)
        self.agent_run_no_provider_handler = NoProviderAgentRunHandler(
            self.queue,
            self.agent_run_ledger,
            self.agent_message_ledger,
            self.agent_registry,
        )
        self.goal_run_planner = GoalRunPlanner(
            database_path,
            goals=self.owner_goal_ledger,
            portfolio=self.portfolio_registry,
            agents=self.agent_registry,
            runs=self.agent_run_ledger,
            messages=self.agent_message_ledger,
            no_provider_handler=self.agent_run_no_provider_handler,
        )
        self.goal_task_assignment_handler = GoalTaskAssignmentHandler(
            self.queue,
            self.goal_run_planner,
        )
        self.council_handler = CouncilReviewTaskHandler(
            self.settings,
            self.gateway,
            self.store,
            provider_spend_admin=self.provider_spend_admin,
            review_sharing_admin=self.review_sharing_admin,
        )
        self.evidence_store = EvidenceStore(database_path)
        self.source_policy = SourcePolicy(
            allowed_hosts=ALLOWED_RESEARCH_HOSTS,
            allowed_urls=ALLOWED_RESEARCH_URLS,
        )
        self.source_fetcher = PublicSourceFetcher(self.source_policy)
        self.registry = HandlerRegistry()
        self.registry.register("system_health_report", self._system_health_report)
        self.registry.register("fetch_public_source", self._fetch_public_source)
        self.registry.register("autonomy_cycle", self._autonomy_cycle)
        self.registry.register("business_opportunity_review", self.council_handler.handle)
        self.registry.register("portfolio_work_item_preflight", self._portfolio_work_item_preflight)
        self.registry.register("agent_run_no_provider", self.agent_run_no_provider_handler.handle)
        self.registry.register("goal_task_assignment", self.goal_task_assignment_handler.handle)
        self.scheduler = DurableScheduler(
            self.queue,
            allowed_task_types=self.registry.task_types,
        )
        self.scheduler.create_schedule(
            "service_health_report",
            "system_health_report",
            {},
            interval_seconds=_HEALTH_SCHEDULE_INTERVAL_SECONDS,
            max_attempts=1,
        )
        self.scheduler.create_schedule(
            "daily_autonomy_cycle",
            "autonomy_cycle",
            {},
            interval_seconds=24 * 60 * 60,
            max_attempts=1,
        )
        schedule_created_at = datetime.now(timezone.utc)
        for source in SOURCE_CATALOG:
            self.scheduler.create_schedule(
                f"src_{source.source_id}",
                "fetch_public_source",
                {"source_id": source.source_id},
                interval_seconds=source.refresh_interval_seconds,
                max_attempts=1,
                start_at=schedule_created_at + timedelta(seconds=source.initial_delay_seconds),
                now=schedule_created_at,
            )
        self.health_interval = float(health_interval)
        self.scheduler_interval = float(scheduler_interval)
        # A council review has three sequential provider phases after parallel specialists:
        # research/strategy, critic, then executive. Preserve explicit overrides, but derive
        # the default from the configured per-call timeout so a valid review is not cut short.
        effective_task_timeout = (
            max(120.0, float(self.settings.llm_timeout_seconds * 3 + 15))
            if task_timeout_seconds is None
            else task_timeout_seconds
        )
        self.health = WorkerServiceHealth(
            state="starting",
            started_at=None,
            last_heartbeat_at=None,
            last_poll_at=None,
            last_task_completed_at=None,
            last_scheduler_tick_at=None,
            scheduled_occurrences_enqueued=0,
            scheduler_error_count=0,
            worker_error_count=0,
            worker_backoff_seconds=0.0,
            scheduler_backoff_seconds=0.0,
            last_error_type=None,
        )
        self._worker_failures: set[int] = set()
        self._worker_failure_streaks = [0 for _ in range(worker_count)]
        self._worker_backoff_by_index: dict[int, float] = {}
        self._scheduler_failure_streak = 0
        self._scheduler_failed = False
        self._workers = [
            QueueWorker(
                self.queue,
                self.registry,
                worker_id=f"worker-{uuid.uuid4().hex}",
                lease_seconds=lease_seconds,
                heartbeat_interval=heartbeat_interval,
                poll_interval=poll_interval,
                task_timeout_seconds=effective_task_timeout,
            )
            for _ in range(worker_count)
        ]

    @property
    def worker_count(self) -> int:
        return len(self._workers)

    def health_snapshot(self) -> dict[str, Any]:
        """Return aggregate queue/scheduler metadata; never serialize task payloads."""
        return {
            **asdict(self.health),
            "worker_count": self.worker_count,
            "registered_task_types": list(self.registry.task_types),
            "queue": self.queue.status_counts(),
        }

    def enqueue_agent_run(self, run_id: str) -> WorkItem:
        """Queue one idempotent no-provider batch for a source-bound agent run."""
        return self.agent_run_no_provider_handler.enqueue_run(run_id)

    def enqueue_health_report(self, idempotency_key: str) -> WorkItem:
        """Queue an internal diagnostic report without triggering any network operation."""
        return self.queue.enqueue(
            "system_health_report",
            {},
            idempotency_key=idempotency_key,
            max_attempts=1,
        )

    def enqueue_council_review(
        self,
        payload: dict[str, Any],
        *,
        idempotency_key: str,
    ) -> WorkItem:
        """Queue a pre-screened council review; repeated keys cannot duplicate billable work."""
        return enqueue_council_review(
            self.queue,
            self.settings,
            payload,
            idempotency_key=idempotency_key,
        )

    async def close(self) -> None:
        """Close provider clients and release the task-store engine on worker shutdown."""
        try:
            await self.gateway.close()
        finally:
            self.store.close()

    async def _portfolio_work_item_preflight(self, item: WorkItem) -> dict[str, Any]:
        """Build a no-provider development prompt preview from one persisted portfolio item.

        This handler deliberately stops in the planning state. It does not call .run(),
        apply a patch, execute a command, or change Git refs. Demo mode is mandatory.
        """
        if not self.settings.demo_mode:
            raise SafeTaskError("demo_mode_required")
        if set(item.payload) != {
            "work_item_id",
            "plan_id",
            "role",
            "source_branch",
            "source_head_sha",
        }:
            raise SafeTaskError("invalid_portfolio_preflight_payload")

        work_item_id = item.payload.get("work_item_id")
        plan_id = item.payload.get("plan_id")
        role = item.payload.get("role")
        source_branch = item.payload.get("source_branch")
        source_head_sha = item.payload.get("source_head_sha")
        if (
            not isinstance(work_item_id, str)
            or not isinstance(plan_id, str)
            or not isinstance(source_branch, str)
            or not isinstance(source_head_sha, str)
        ):
            raise SafeTaskError("invalid_portfolio_preflight_identity")
        if not isinstance(role, str) or role not in {"architect", "implementer", "test_engineer", "reviewer"}:
            raise SafeTaskError("invalid_portfolio_development_role")

        try:
            work = self.portfolio_registry.get_work_item(work_item_id)
        except PortfolioError:
            raise SafeTaskError("invalid_portfolio_work_item_id") from None
        if work is None:
            raise SafeTaskError("portfolio_work_item_not_found")
        if work["status"] == "queued":
            try:
                work = self.portfolio_registry.transition_work_item(
                    work_item_id,
                    new_status="planning",
                    actor="worker_service",
                    reason="Demo-mode development preflight started.",
                )
            except (PortfolioError, ValueError):
                raise SafeTaskError("portfolio_work_item_transition_rejected") from None
        elif work["status"] != "planning":
            raise SafeTaskError("portfolio_work_item_not_queued")

        try:
            product = self.portfolio_registry.get_product(work["product_id"])
        except PortfolioError:
            product = None
        if product is None:
            self.portfolio_registry.transition_work_item(
                work_item_id,
                new_status="blocked",
                actor="worker_service",
                reason="The linked product record is unavailable.",
            )
            return {
                "work_item_id": work_item_id,
                "product_id": work["product_id"],
                "status": "blocked",
                "error_code": "linked_product_not_found",
                "provider_call_made": False,
            }
        if not is_full_git_sha(product.get("head_sha")):
            self.portfolio_registry.transition_work_item(
                work_item_id,
                new_status="blocked",
                actor="worker_service",
                reason="The linked product does not have a full lowercase Git commit SHA.",
            )
            return {
                "work_item_id": work_item_id,
                "product_id": work["product_id"],
                "status": "blocked",
                "error_code": "source_head_sha_required",
                "provider_call_made": False,
            }
        if product["branch"] != source_branch or product["head_sha"] != source_head_sha:
            self.portfolio_registry.transition_work_item(
                work_item_id,
                new_status="blocked",
                actor="worker_service",
                reason="Product source branch or commit changed after the preflight was queued.",
            )
            return {
                "work_item_id": work_item_id,
                "product_id": work["product_id"],
                "status": "blocked",
                "error_code": "stale_product_source_revision",
                "queued_source_branch": source_branch,
                "queued_source_head_sha": source_head_sha,
                "current_source_branch": product["branch"],
                "current_source_head_sha": product["head_sha"],
                "provider_call_made": False,
            }

        if role in {"architect", "reviewer"}:
            allowed_paths: tuple[str, ...] = ()
        elif role == "test_engineer":
            allowed_paths = tuple(
                path for path in work["path_allowlist"] if path.startswith("tests/")
            )
            if not allowed_paths:
                self.portfolio_registry.transition_work_item(
                    work_item_id,
                    new_status="blocked",
                    actor="worker_service",
                    reason="A test engineer requires an explicitly allowlisted tests/ path.",
                )
                return {
                    "work_item_id": work_item_id,
                    "product_id": work["product_id"],
                    "status": "blocked",
                    "error_code": "test_path_allowlist_required",
                    "provider_call_made": False,
                }
        else:
            allowed_paths = tuple(work["path_allowlist"])

        task_id = "work_" + work_item_id.replace("-", "")
        orchestrator = None
        try:
            task = DevelopmentTask(
                task_id=task_id,
                role=role,
                objective=work["objective"],
                acceptance_criteria=tuple(work["acceptance_criteria"]),
                allowed_paths=allowed_paths,
                depends_on=(),
            )
            orchestrator = build_development_orchestrator(
                self.settings,
                self.provider_spend_ledger,
                self.provider_data_sharing_ledger,
            )
            preview = orchestrator.preview(plan_id, task)
        except (DevelopmentContractError, ValueError, TypeError):
            self.portfolio_registry.transition_work_item(
                work_item_id,
                new_status="blocked",
                actor="worker_service",
                reason="The development contract or prompt failed validation.",
            )
            return {
                "work_item_id": work_item_id,
                "product_id": work["product_id"],
                "status": "blocked",
                "error_code": "development_contract_rejected",
                "provider_call_made": False,
            }
        finally:
            if orchestrator is not None:
                await orchestrator.close()

        if not preview.privacy_allowed:
            self.portfolio_registry.transition_work_item(
                work_item_id,
                new_status="blocked",
                actor="worker_service",
                reason="The prompt did not pass the provider-data privacy preflight.",
            )
            return {
                "work_item_id": work_item_id,
                "product_id": work["product_id"],
                "status": "blocked",
                "error_code": "development_privacy_preflight_failed",
                "payload_sha256": preview.payload_sha256,
                "privacy_findings": preview.privacy_findings,
                "provider_call_made": False,
            }

        return {
            "work_item_id": work_item_id,
            "product_id": work["product_id"],
            "status": "planning",
            "plan_id": preview.plan_id,
            "task_id": preview.task_id,
            "role": preview.role,
            "provider": preview.provider,
            "model": preview.model,
            "source_branch": product["branch"],
            "source_head_sha": product["head_sha"],
            "payload_sha256": preview.payload_sha256,
            "payload_bytes": preview.payload_bytes,
            "privacy_allowed": preview.privacy_allowed,
            "privacy_findings": preview.privacy_findings,
            "portfolio_dependencies_unresolved": list(work["dependencies"]),
            "provider_call_made": False,
            "paid_usage_authorized": False,
            "patch_applied": False,
            "tests_executed": False,
        }

    async def _system_health_report(self, item: WorkItem) -> dict[str, Any]:
        if item.payload:
            raise ValueError("system_health_report does not accept a payload.")
        snapshot = self.health_snapshot()
        snapshot["report_generated_at"] = _utc_now()
        return snapshot

    async def _autonomy_cycle(self, item: WorkItem) -> dict[str, Any]:
        """Run one deterministic, read-only operating cycle and persist its decision snapshot."""
        if item.payload:
            raise ValueError("autonomy_cycle does not accept a payload.")
        now = datetime.now(timezone.utc)
        if not self.autonomy.is_active():
            return self.autonomy.run_cycle(
                cycle_key=now.date().isoformat(),
                evidence_records=[],
                claims=[],
                queue_status={},
                schedules=[],
                now=now,
            )
        return self.autonomy.run_cycle(
            cycle_key=now.date().isoformat(),
            evidence_records=self.evidence_store.list_recent(limit=100),
            claims=self.council_handler.orchestrator.claim_ledger.list_recent(limit=100, now=now),
            queue_status=self.queue.status_counts(),
            schedules=self.scheduler.list_schedules(limit=100),
            now=now,
        )

    async def _fetch_public_source(self, item: WorkItem) -> dict[str, Any]:
        """Fetch one fixed catalog source and persist only its provenance reference."""
        if set(item.payload) != {"source_id"}:
            raise ValueError("fetch_public_source accepts only a catalog source_id.")
        source_id = item.payload.get("source_id")
        if not isinstance(source_id, str):
            raise ValueError("source_id must be a string.")
        source = SOURCE_BY_ID.get(source_id)
        if source is None:
            raise ValueError("source_id is not in the reviewed research catalog.")

        # Persisted host throttling serializes concurrent workers and catches up safely
        # after downtime; a task never gets to choose its URL, hostname, or request headers.
        while True:
            delay = self.evidence_store.reserve_host_fetch_slot(
                source.source_host,
                minimum_interval_seconds=30,
            )
            if delay <= 0:
                break
            await asyncio.sleep(min(delay, 30.0))

        try:
            document = await asyncio.to_thread(self.source_fetcher.fetch, source.url)
        except SourceIngestionError as exc:
            # Persist only a validated machine code, never network exception text.
            raise SafeTaskError(exc.code) from None
        evidence = self.evidence_store.save(document)
        return {
            "source_id": source.source_id,
            "source_class": source.source_class,
            "evidence_id": evidence.evidence_id,
            "source_url": evidence.final_url,
            "source_host": evidence.source_host,
            "retrieved_at": evidence.retrieved_at,
            "content_type": evidence.content_type,
            "title": evidence.title,
            "content_sha256": evidence.content_sha256,
            "trust_label": evidence.trust_label,
        }

    def _scheduler_tick(self) -> int:
        occurrences = self.scheduler.enqueue_due()
        self.health.last_scheduler_tick_at = _utc_now()
        created = sum(1 for occurrence in occurrences if occurrence.created)
        self.health.scheduled_occurrences_enqueued += created
        return created

    def _emit_health(self, event: str) -> None:
        self.health.last_heartbeat_at = _utc_now()
        try:
            snapshot = self.health_snapshot()
        except Exception as exc:
            # A database outage must not prevent worker/scheduler supervision from recording
            # a safe heartbeat. Preserve only the exception class and omit queue contents.
            snapshot = {
                **asdict(self.health),
                "worker_count": self.worker_count,
                "registered_task_types": list(self.registry.task_types),
                "queue": None,
                "queue_error_type": type(exc).__name__,
            }
        LOGGER.info(
            "%s",
            json.dumps(
                {"event": event, **snapshot},
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ),
        )

    async def run_once(self) -> list[WorkItem | None]:
        """Materialize due schedules and poll workers under exclusive database ownership."""
        with self.runtime_lock:
            if self.health.state == "starting":
                self.health.state = "ready"
                self.health.started_at = _utc_now()
            self._scheduler_tick()
            self.health.last_poll_at = _utc_now()
            results = await asyncio.gather(*(worker.run_once() for worker in self._workers))
            for item in results:
                if item is not None and item.status == "succeeded":
                    self.health.last_task_completed_at = _utc_now()
            self._emit_health("worker_poll_completed")
            return results

    def _refresh_operational_health(self) -> None:
        """Reflect current worker/scheduler failures without masking shutdown states."""
        if self.health.state in {"starting", "stopping", "stopped"}:
            return
        self.health.state = (
            "degraded"
            if self._worker_failures or self._scheduler_failed
            else "ready"
        )

    async def _worker_loop(self, index: int, stop_event: asyncio.Event) -> None:
        worker = self._workers[index]
        while not stop_event.is_set():
            self.health.last_poll_at = _utc_now()
            poll_failed = False
            try:
                item = await worker.run_once()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                # Count infrastructure/poll failures, but never persist exception messages.
                self.health.worker_error_count += 1
                self.health.last_error_type = type(exc).__name__
                self._worker_failures.add(index)
                self._worker_failure_streaks[index] += 1
                self._worker_backoff_by_index[index] = _recovery_backoff_seconds(
                    worker.poll_interval,
                    self._worker_failure_streaks[index],
                )
                self.health.worker_backoff_seconds = max(
                    self._worker_backoff_by_index.values(),
                    default=0.0,
                )
                self._refresh_operational_health()
                self._emit_health("worker_poll_error")
                item = None
                poll_failed = True
            else:
                self._worker_failures.discard(index)
                self._worker_failure_streaks[index] = 0
                self._worker_backoff_by_index.pop(index, None)
                self.health.worker_backoff_seconds = max(
                    self._worker_backoff_by_index.values(),
                    default=0.0,
                )
                self._refresh_operational_health()

            if item is not None and item.status == "succeeded":
                self.health.last_task_completed_at = _utc_now()
            if item is None or poll_failed:
                delay = (
                    self._worker_backoff_by_index[index]
                    if poll_failed
                    else worker.poll_interval
                )
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=delay)
                except asyncio.TimeoutError:
                    pass

    async def _scheduler_loop(self, stop_event: asyncio.Event) -> None:
        while not stop_event.is_set():
            try:
                self._scheduler_tick()
            except Exception as exc:
                # Preserve only the error class; never log exception text or task payloads.
                self.health.scheduler_error_count += 1
                self.health.last_error_type = type(exc).__name__
                self._scheduler_failure_streak += 1
                self.health.scheduler_backoff_seconds = _recovery_backoff_seconds(
                    self.scheduler_interval,
                    self._scheduler_failure_streak,
                )
                self._scheduler_failed = True
                self._refresh_operational_health()
                self._emit_health("worker_scheduler_error")
            else:
                self._scheduler_failure_streak = 0
                self.health.scheduler_backoff_seconds = 0.0
                self._scheduler_failed = False
                self._refresh_operational_health()
            delay = (
                self.health.scheduler_backoff_seconds
                if self._scheduler_failed
                else self.scheduler_interval
            )
            try:
                await asyncio.wait_for(
                    stop_event.wait(),
                    timeout=delay,
                )
            except asyncio.TimeoutError:
                pass

    async def _health_loop(self, stop_event: asyncio.Event) -> None:
        while not stop_event.is_set():
            self._emit_health("worker_service_heartbeat")
            try:
                await asyncio.wait_for(
                    stop_event.wait(),
                    timeout=self.health_interval,
                )
            except asyncio.TimeoutError:
                pass

    async def run_forever(self, stop_event: asyncio.Event) -> None:
        """Run the single database owner until shutdown, then release its process lock."""
        if not isinstance(stop_event, asyncio.Event):
            raise TypeError("stop_event must be an asyncio.Event.")

        self.runtime_lock.acquire()
        try:
            # Fail fast on an unreadable database before declaring readiness.
            self.queue.status_counts()
            self.scheduler.list_schedules(limit=1)
            self.health.state = "ready"
            self.health.started_at = _utc_now()
            self._emit_health("worker_service_started")

            worker_tasks = [
                asyncio.create_task(self._worker_loop(index, stop_event))
                for index in range(self.worker_count)
            ]
            scheduler_task = asyncio.create_task(self._scheduler_loop(stop_event))
            heartbeat_task = asyncio.create_task(self._health_loop(stop_event))
            all_tasks = [*worker_tasks, scheduler_task, heartbeat_task]
            try:
                await asyncio.gather(*all_tasks)
            finally:
                self.health.state = "stopping"
                stop_event.set()
                for task in all_tasks:
                    if not task.done():
                        task.cancel()
                await asyncio.gather(*all_tasks, return_exceptions=True)
                self.health.state = "stopped"
                self._emit_health("worker_service_stopped")
        finally:
            self.runtime_lock.release()


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run the local AI Business Ecosystem queue worker service."
    )
    parser.add_argument(
        "--database",
        default=os.getenv("DATABASE_PATH", "./data/ai_company.sqlite3"),
        help="SQLite queue database path (defaults to DATABASE_PATH).",
    )
    parser.add_argument("--workers", type=int, default=1, help="Worker count (1-4).")
    parser.add_argument("--lease-seconds", type=int, default=30, help="Worker lease (3-3600).")
    parser.add_argument("--heartbeat-interval", type=float, default=5.0)
    parser.add_argument("--poll-interval", type=float, default=1.0)
    parser.add_argument("--task-timeout-seconds", type=float, default=None)
    parser.add_argument("--health-interval", type=float, default=30.0)
    parser.add_argument(
        "--scheduler-interval",
        type=float,
        default=5.0,
        help="How often the durable scheduler checks for due work (0.1-60 seconds).",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Materialize due work, poll each worker once, and exit.",
    )
    return parser


def _request_stop(loop: asyncio.AbstractEventLoop, event: asyncio.Event) -> None:
    loop.call_soon_threadsafe(event.set)


async def _run_service(args: argparse.Namespace) -> int:
    service = WorkerService(
        args.database,
        worker_count=args.workers,
        lease_seconds=args.lease_seconds,
        heartbeat_interval=args.heartbeat_interval,
        poll_interval=args.poll_interval,
        task_timeout_seconds=args.task_timeout_seconds,
        health_interval=args.health_interval,
        scheduler_interval=args.scheduler_interval,
    )
    if args.once:
        try:
            results = await service.run_once()
        finally:
            await service.close()
        print(
            json.dumps(
                {
                    "event": "worker_service_once_finished",
                    "results": [
                        {"status": item.status, "error_code": item.error_code}
                        if item is not None
                        else None
                        for item in results
                    ],
                    **service.health_snapshot(),
                },
                ensure_ascii=False,
                sort_keys=True,
            )
        )
        return 0

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    original_handlers: dict[int, Any] = {}
    handled_signals = [signal.SIGINT]
    if hasattr(signal, "SIGTERM"):
        handled_signals.append(signal.SIGTERM)
    for signum in handled_signals:
        try:
            original_handlers[signum] = signal.getsignal(signum)
            signal.signal(
                signum,
                lambda _signum, _frame, loop=loop, event=stop_event: _request_stop(loop, event),
            )
        except (ValueError, OSError, RuntimeError):
            # Embedded/test environments may not allow process-wide signal installation.
            original_handlers.pop(signum, None)

    try:
        await service.run_forever(stop_event)
    finally:
        await service.close()
        for signum, handler in original_handlers.items():
            signal.signal(signum, handler)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        return asyncio.run(_run_service(args))
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        # Do not log arbitrary exception messages; they may contain secrets or request data.
        LOGGER.error(
            "%s",
            json.dumps(
                {"event": "worker_service_failed", "error_type": type(exc).__name__},
                sort_keys=True,
            ),
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
