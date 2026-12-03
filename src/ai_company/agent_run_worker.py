from __future__ import annotations

import hashlib
import re
import uuid

from .agent_message_ledger import AgentMessageLedger, AgentMessageError
from .agent_registry import AgentRegistry
from .agent_run_ledger import AgentRunError, AgentRunLedger
from .work_queue import WorkItem, WorkQueue


_TASK_TYPE = "agent_run_no_provider"
_RUN_UUID = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)
_BATCH_LIMIT = 100
_SUPPORTED_MESSAGES = ("task_context", "coordination_note")


class NoProviderAgentRunError(RuntimeError):
    """A deterministic local agent-run batch was rejected before processing."""


def _clean_uuid(value: object, field: str) -> str:
    if not isinstance(value, str) or not _RUN_UUID.fullmatch(value):
        raise NoProviderAgentRunError(f"{field} must be a canonical UUID.")
    try:
        if str(uuid.UUID(value)) != value:
            raise ValueError
    except (TypeError, ValueError, AttributeError):
        raise NoProviderAgentRunError(f"{field} must be a canonical UUID.") from None
    return value


def _batch_digest(message_ids: list[str]) -> str:
    return hashlib.sha256("\n".join(message_ids).encode("ascii")).hexdigest()


def _matches_agent_snapshot(run: dict, profile: dict | None) -> bool:
    return bool(
        profile is not None
        and profile.get("status") == "enabled"
        and profile.get("version") == run.get("agent_registry_version")
        and profile.get("role") == run.get("agent_role_snapshot")
        and profile.get("provider") == run.get("provider_snapshot")
        and profile.get("model") == run.get("model_snapshot")
        and profile.get("adapter_version") == run.get("adapter_version_snapshot")
    )


class NoProviderAgentRunHandler:
    """Queue-backed source-bound message validation without inference or code execution.

    The handler is a deterministic handoff gate. It validates linked task context against
    the immutable run contract, acknowledges eligible messages, and records idempotent
    status receipts. It never calls a model, accesses a provider credential, writes a
    repository, or executes generated code.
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
        clean_run_id = _clean_uuid(run_id, "run_id")
        run = self.run_ledger.get_run(clean_run_id)
        if run is None:
            raise NoProviderAgentRunError("Agent run was not found.")
        if run["status"] not in {"planned", "running"}:
            raise NoProviderAgentRunError("Only planned or running runs may enter the no-provider queue.")
        if not _matches_agent_snapshot(run, self.agent_registry.get_agent(run["agent_id"])):
            raise NoProviderAgentRunError("Assigned agent is not enabled at the immutable run snapshot.")

        # Only messages already linked to this exact run can enter its worker batch.
        linked = self.run_ledger.list_messages(clean_run_id, limit=500)
        pending = [
            message for message in linked
            if message.get("recipient_agent_id") == run["agent_id"]
            and message.get("correlation_id") == run["correlation_id"]
            and message.get("status") == "recorded"
            and message.get("message_type") in _SUPPORTED_MESSAGES
        ]
        if not pending:
            raise NoProviderAgentRunError(
                "No supported, correlated, linked messages are pending for this agent run."
            )

        # Queue batches stay small and replayable. A later enqueue handles the next page.
        selected = pending[:_BATCH_LIMIT]
        message_ids = [message["message_id"] for message in selected]
        digest = _batch_digest(message_ids)
        return self.queue.enqueue(
            _TASK_TYPE,
            {
                "run_id": clean_run_id,
                "message_ids": message_ids,
                "batch_sha256": digest,
            },
            idempotency_key=f"agent-run-no-provider:{clean_run_id}:{digest[:24]}",
            max_attempts=3,
            max_outstanding=10,
        )

    async def handle(self, item: WorkItem) -> dict:
        if item.task_type != _TASK_TYPE or not isinstance(item.payload, dict) or set(item.payload) != {
            "run_id", "message_ids", "batch_sha256"
        }:
            raise NoProviderAgentRunError("Queue payload does not match the no-provider run contract.")

        run_id = _clean_uuid(item.payload["run_id"], "run_id")
        message_ids = item.payload["message_ids"]
        batch_sha = item.payload["batch_sha256"]
        if (
            not isinstance(message_ids, list)
            or not 1 <= len(message_ids) <= _BATCH_LIMIT
            or any(not isinstance(value, str) or not _RUN_UUID.fullmatch(value) for value in message_ids)
            or len(set(message_ids)) != len(message_ids)
            or any(str(uuid.UUID(value)) != value for value in message_ids)
            or not isinstance(batch_sha, str)
            or not re.fullmatch(r"[0-9a-f]{64}", batch_sha)
            or _batch_digest(message_ids) != batch_sha
        ):
            raise NoProviderAgentRunError("Queue payload failed batch-integrity validation.")

        run = self.run_ledger.get_run(run_id)
        if run is None:
            raise NoProviderAgentRunError("Agent run was not found.")
        if run["status"] not in {"planned", "running"}:
            return {
                "run_id": run_id,
                "processed_count": 0,
                "skipped_count": len(message_ids),
                "status": run["status"],
                "provider_calls": 0,
                "code_execution": False,
                "batch_sha256": batch_sha,
            }

        profile = self.agent_registry.get_agent(run["agent_id"])
        if not _matches_agent_snapshot(run, profile):
            self.run_ledger.transition(
                run_id,
                new_status="blocked",
                actor=run["agent_id"],
                reason="Assigned agent identity changed or was disabled before queue processing.",
            )
            current = self.run_ledger.get_run(run_id)
            return {
                "run_id": run_id,
                "processed_count": 0,
                "skipped_count": len(message_ids),
                "status": current["status"] if current else "unknown",
                "provider_calls": 0,
                "code_execution": False,
                "batch_sha256": batch_sha,
            }

        # start_assigned_run rechecks enabled state and the full immutable agent snapshot.
        self.run_ledger.start_assigned_run(run_id, agent_id=run["agent_id"])

        linked = {
            message["message_id"]: message
            for message in self.run_ledger.list_messages(run_id, limit=500)
        }
        for message_id in message_ids:
            message = linked.get(message_id)
            if (
                message is None
                or message.get("recipient_agent_id") != run["agent_id"]
                or message.get("correlation_id") != run["correlation_id"]
                or message.get("message_type") not in _SUPPORTED_MESSAGES
            ):
                raise NoProviderAgentRunError("Batch contains a message outside the source-bound run inbox.")

        inbox = self.message_ledger.receive_inbox(
            recipient_agent_id=run["agent_id"],
            limit=100,
            require_enabled_agent=True,
            correlation_id=run["correlation_id"],
            message_types=_SUPPORTED_MESSAGES,
        )
        delivered = {message["message_id"]: message for message in inbox}
        processed = 0
        skipped = 0
        blocked = False

        for message_id in message_ids:
            message = delivered.get(message_id)
            if message is None:
                saved = self.message_ledger.get_message(message_id)
                if saved is not None and saved.get("status") in {"acknowledged", "rejected"}:
                    skipped += 1
                    continue
                raise NoProviderAgentRunError("A selected pending message was not present in the authenticated inbox.")

            if message["message_type"] == "task_context":
                contract = run["task_contract"]
                valid = (
                    message["payload"].get("objective") == contract["objective"]
                    and message["payload"].get("acceptance_criteria") == contract["acceptance_criteria"]
                )
                if valid:
                    status = "in_progress"
                    outcome = "context_validated"
                    summary = (
                        "Task context matches the immutable source-bound task contract. "
                        "This worker performed validation only; no model inference or code execution occurred."
                    )
                else:
                    status = "blocked"
                    outcome = "context_mismatch"
                    summary = (
                        "Task context differs from the immutable source-bound task contract. "
                        "The run is blocked; no model inference or code execution occurred."
                    )
                    blocked = True
            else:
                status = "in_progress"
                outcome = "coordination_note_acknowledged"
                summary = (
                    "Coordination note was durably received and acknowledged without interpretation. "
                    "No model inference or code execution occurred."
                )

            reply, _ = self.message_ledger.record_message(
                sender_agent_id=run["agent_id"],
                recipient_agent_id=message["sender_agent_id"],
                message_type="status_update",
                correlation_id=run["correlation_id"],
                task_id=message["task_id"],
                payload={"status": status, "summary": summary},
                idempotency_key=f"agent-run-no-provider-reply:{run_id}:{message_id}",
                actor=run["agent_id"],
                require_enabled_agents=True,
            )
            self.run_ledger.link_message(run_id, reply["message_id"], actor=run["agent_id"])
            self.message_ledger.acknowledge_message(
                message_id,
                recipient_agent_id=run["agent_id"],
            )
            processed += 1

            if blocked:
                self.run_ledger.transition(
                    run_id,
                    new_status="blocked",
                    actor=run["agent_id"],
                    reason="Task context failed comparison with the immutable run contract.",
                )
                break

        current = self.run_ledger.get_run(run_id)
        return {
            "run_id": run_id,
            "processed_count": processed,
            "skipped_count": skipped,
            "status": current["status"] if current else "unknown",
            "provider_calls": 0,
            "code_execution": False,
            "batch_sha256": batch_sha,
        }
