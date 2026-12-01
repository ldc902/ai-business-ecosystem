from __future__ import annotations

import hashlib
import re

from .agent_message_ledger import AgentMessageLedger
from .agent_registry import AgentRegistry
from .agent_run_ledger import AgentRunLedger
from .work_queue import WorkItem, WorkQueue


_TASK_TYPE = "agent_run_no_provider"
_RUN_UUID = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)
_MAX_BATCH_MESSAGES = 100


class NoProviderAgentRunError(RuntimeError):
    """A deterministic local agent-run batch was rejected before processing."""


def _batch_digest(message_ids: list[str]) -> str:
    canonical = "\n".join(message_ids).encode("ascii")
    return hashlib.sha256(canonical).hexdigest()


class NoProviderAgentRunHandler:
    """A deterministic, bounded inbox handler with no model or code-execution path.

    It validates task-context messages against the immutable run contract, acknowledges
    coordination notes, emits idempotent status replies, and persists the handling result.
    Unsupported message types remain pending for a separately authorized handler.
    """

    def __init__(
        self,
        queue: WorkQueue,
        run_ledger: AgentRunLedger,
        message_ledger: AgentMessageLedger,
        agent_registry: AgentRegistry,
    ) -> None:
        self.queue = queue
        self.run_ledger = run_ledger
        self.message_ledger = message_ledger
        self.agent_registry = agent_registry

    def enqueue_run(self, run_id: str) -> WorkItem:
        if not isinstance(run_id, str) or not _RUN_UUID.fullmatch(run_id):
            raise NoProviderAgentRunError("run_id must be a canonical UUID.")
        run = self.run_ledger.get_run(run_id)
        if run is None:
            raise NoProviderAgentRunError("Agent run was not found.")
        if run["status"] not in {"planned", "running"}:
            raise NoProviderAgentRunError("Only planned or running agent runs may be queued.")
        profile = self.agent_registry.get_agent(run["agent_id"])
        if (
            profile is None
            or profile["status"] != "enabled"
            or profile["version"] != run["agent_registry_version"]
            or profile["role"] != run["agent_role_snapshot"]
            or profile["provider"] != run["provider_snapshot"]
            or profile["model"] != run["model_snapshot"]
            or profile["adapter_version"] != run["adapter_version_snapshot"]
        ):
            raise NoProviderAgentRunError(
                "Assigned agent identity is not enabled at the snapshotted version."
            )

        pending = self.run_ledger.list_pending_inbox(
            run_id,
            limit=_MAX_BATCH_MESSAGES,
        )
        if not pending:
            raise NoProviderAgentRunError(
                "No supported, correlated task_context or coordination_note messages are pending."
            )
        message_ids = [item["message_id"] for item in pending]
        digest = _batch_digest(message_ids)
        idempotency_key = f"agent-run-no-provider:{run_id}:{digest[:16]}"
        return self.queue.enqueue(
            _TASK_TYPE,
            {
                "run_id": run_id,
                "message_ids": message_ids,
                "batch_sha256": digest,
            },
            idempotency_key=idempotency_key,
            max_attempts=3,
            max_outstanding=5,
        )

    async def handle(self, item: WorkItem) -> dict[str, Any]:
        if item.task_type != _TASK_TYPE or set(item.payload) != {
            "run_id", "message_ids", "batch_sha256"
        }:
            raise NoProviderAgentRunError("Queue payload does not match the no-provider run contract.")
        run_id = item.payload["run_id"]
        message_ids = item.payload["message_ids"]
        batch_sha = item.payload["batch_sha256"]
        if (
            not isinstance(run_id, str)
            or not _RUN_UUID.fullmatch(run_id)
            or not isinstance(message_ids, list)
            or not 1 <= len(message_ids) <= _MAX_BATCH_MESSAGES
            or any(not isinstance(value, str) or not _RUN_UUID.fullmatch(value) for value in message_ids)
            or len(set(message_ids)) != len(message_ids)
            or not isinstance(batch_sha, str)
            or not re.fullmatch(r"[0-9a-f]{64}", batch_sha)
            or _batch_digest(message_ids) != batch_sha
        ):
            raise NoProviderAgentRunError("Queue payload failed batch integrity validation.")

        run = self.run_ledger.get_run(run_id)
        if run is None:
            raise NoProviderAgentRunError("Agent run was not found.")
        if run["status"] == "planned":
            run = self.run_ledger.transition(
                run_id,
                new_status="running",
                actor=run["agent_id"],
                reason="The no-provider agent worker claimed the durable run.",
            )
        elif run["status"] != "running":
            return {
                "run_id": run_id,
                "processed_count": 0,
                "skipped_count": len(message_ids),
                "status": run["status"],
                "provider_calls": 0,
                "code_execution": False,
            }

        profile = self.agent_registry.get_agent(run["agent_id"])
        if (
            profile is None
            or profile["status"] != "enabled"
            or profile["version"] != run["agent_registry_version"]
            or profile["role"] != run["agent_role_snapshot"]
            or profile["provider"] != run["provider_snapshot"]
            or profile["model"] != run["model_snapshot"]
            or profile["adapter_version"] != run["adapter_version_snapshot"]
        ):
            self.run_ledger.transition(
                run_id,
                new_status="blocked",
                actor=run["agent_id"],
                reason="Assigned agent identity changed or was disabled before processing.",
            )
            return {
                "run_id": run_id,
                "processed_count": 0,
                "skipped_count": len(message_ids),
                "status": "blocked",
                "provider_calls": 0,
                "code_execution": False,
            }

        inbox = self.message_ledger.receive_inbox(
            recipient_agent_id=run["agent_id"],
            limit=_MAX_BATCH_MESSAGES,
            require_enabled_agent=True,
            correlation_id=run["correlation_id"],
            message_types=("task_context", "coordination_note"),
        )
        by_id = {message["message_id"]: message for message in inbox}
        processed = 0
        skipped = 0
        blocked = False

        for message_id in message_ids:
            message = by_id.get(message_id)
            if message is None:
                # The same batch may be retried after a prior atomic acknowledgement.
                skipped += 1
                continue
            if message["message_type"] == "task_context":
                contract = run["task_contract"]
                valid = (
                    message["payload"].get("objective") == contract["objective"]
                    and message["payload"].get("acceptance_criteria")
                    == contract["acceptance_criteria"]
                )
                if valid:
                    outcome = "context_validated"
                    reply_status = "in_progress"
                    summary = (
                        "Task context matches the persisted acceptance criteria and path scope. "
                        "No model inference, repository write, shell command or code execution occurred."
                    )
                else:
                    outcome = "context_mismatch"
                    reply_status = "blocked"
                    summary = (
                        "Task context differs from the immutable run contract. "
                        "The run is blocked; no model inference or code execution occurred."
                    )
                    blocked = True
            elif message["message_type"] == "coordination_note":
                outcome = "coordination_note_acknowledged"
                reply_status = "in_progress"
                summary = (
                    "Coordination note was durably received and acknowledged. "
                    "No model inference, repository write or code execution occurred."
                )
            else:
                skipped += 1
                continue

            reply, _ = self.message_ledger.record_message(
                sender_agent_id=run["agent_id"],
                recipient_agent_id=message["sender_agent_id"],
                message_type="status_update",
                correlation_id=run["correlation_id"],
                task_id=message["task_id"],
                payload={"status": reply_status, "summary": summary},
                idempotency_key=f"agent-run-reply:{run_id}:{message_id}",
                actor=run["agent_id"],
                require_enabled_agents=True,
            )
            self.run_ledger.complete_inbox_message(
                run_id,
                message_id,
                reply["message_id"],
                outcome=outcome,
                summary=summary,
                actor=run["agent_id"],
            )
            processed += 1
            if blocked:
                self.run_ledger.transition(
                    run_id,
                    new_status="blocked",
                    actor=run["agent_id"],
                    reason="Task-context content did not match the immutable run contract.",
                )
                break

        current = self.run_ledger.get_run(run_id)
        return {
            "run_id": run_id,
            "processed_count": processed,
            "skipped_count": skipped,
            "status": current["status"] if current is not None else "unknown",
            "provider_calls": 0,
            "code_execution": False,
            "batch_sha256": batch_sha,
        }
