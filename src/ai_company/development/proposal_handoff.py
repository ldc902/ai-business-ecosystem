from __future__ import annotations

from ai_company.proposal_artifacts import ProposalArtifactError, ProposalArtifactStore

from .contracts import DevelopmentTask
from .orchestrator import (
    DevelopmentOrchestrator,
    DevelopmentTaskResult,
)


class DevelopmentProposalHandoffError(ValueError):
    """A proposal result does not match the no-provider handoff contract."""


class DevelopmentProposalHandoff:
    """Persist an already-produced, inert proposal through an exact prompt preview.

    This Stage 47.2 adapter intentionally supports only a synthetic/no-provider result.
    It calls DevelopmentOrchestrator.preview() to rebuild and fingerprint the exact prompt,
    but never calls run(), a provider, the filesystem, a shell, or a test runner.
    """

    def __init__(
        self,
        orchestrator: DevelopmentOrchestrator,
        artifact_store: ProposalArtifactStore,
    ) -> None:
        if not isinstance(orchestrator, DevelopmentOrchestrator):
            raise TypeError("orchestrator must be a DevelopmentOrchestrator.")
        if not isinstance(artifact_store, ProposalArtifactStore):
            raise TypeError("artifact_store must be a ProposalArtifactStore.")
        self._orchestrator = orchestrator
        self._artifact_store = artifact_store

    def store_synthetic_result(
        self,
        *,
        plan_id: str,
        work_item_id: str,
        source_branch: str,
        source_sha: str,
        task: DevelopmentTask,
        result: DevelopmentTaskResult,
        actor: str,
        idempotency_key: str,
        dependencies: tuple[DevelopmentTaskResult, ...] = (),
    ) -> dict[str, object]:
        """Validate and persist a synthetic result without performing a model call."""
        if not isinstance(task, DevelopmentTask):
            raise DevelopmentProposalHandoffError("task must be a validated DevelopmentTask.")
        if not isinstance(result, DevelopmentTaskResult):
            raise DevelopmentProposalHandoffError("result must be a DevelopmentTaskResult.")
        if result.status != "succeeded":
            raise DevelopmentProposalHandoffError("Only succeeded proposal results may be stored.")
        if result.task_id != task.task_id or result.role != task.role:
            raise DevelopmentProposalHandoffError("Result task identity differs from the supplied task.")
        if result.guarded_call_attempted:
            raise DevelopmentProposalHandoffError(
                "Synthetic handoff cannot accept a result that attempted a guarded provider call."
            )
        if result.provider is not None or result.model is not None:
            raise DevelopmentProposalHandoffError(
                "Synthetic handoff must not claim a live provider or model response."
            )
        if result.input_tokens != 0 or result.output_tokens != 0:
            raise DevelopmentProposalHandoffError(
                "Synthetic handoff must not claim provider token usage."
            )
        if not result.summary or not result.changes:
            raise DevelopmentProposalHandoffError(
                "A synthetic proposal requires a non-empty summary and file changes."
            )

        try:
            preview = self._orchestrator.preview(plan_id, task, dependencies)
        except (TypeError, ValueError) as exc:
            raise DevelopmentProposalHandoffError(str(exc)) from None
        if not preview.privacy_allowed:
            raise DevelopmentProposalHandoffError(
                "The exact prompt failed provider-text policy inspection."
            )

        try:
            return self._artifact_store.store_proposal(
                work_item_id=work_item_id,
                source_branch=source_branch,
                source_sha=source_sha,
                plan_id=plan_id,
                task=task,
                provider="local",
                model="synthetic",
                adapter_version="synthetic-no-provider-v1",
                prompt_sha256=preview.payload_sha256,
                prompt_bytes=preview.payload_bytes,
                summary=result.summary,
                changes=result.changes,
                actor=actor,
                idempotency_key=idempotency_key,
                live_provider_request=False,
            )
        except ProposalArtifactError as exc:
            raise DevelopmentProposalHandoffError(str(exc)) from None
