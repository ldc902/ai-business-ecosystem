from __future__ import annotations

from dataclasses import dataclass

from .proposal_sandbox import ProposalSandboxRunner, ValidatorRunResult
from .proposal_snapshot import ProposalSnapshotMaterializer


class ProposalValidationError(RuntimeError):
    """A validation result did not preserve the snapshot's trusted identity."""


class ProposalValidationUnavailable(RuntimeError):
    """The owner-configured validation components are incomplete or unavailable."""


class ProposalValidationBlocked(RuntimeError):
    """The explicit sandbox execution or security-attestation gate is closed."""


class ProposalValidationCleanupError(RuntimeError):
    """The disposable snapshot could not be safely removed after validation."""


@dataclass(frozen=True)
class ProposalValidationResult:
    proposal_id: str
    artifact_sha256: str
    source_sha: str
    manifest_sha256: str
    snapshot_file_count: int
    snapshot_total_bytes: int
    validator: ValidatorRunResult


class ProposalValidationService:
    """Compose the trusted snapshot materializer with the fixed OCI validator.

    This service has no patch-apply, source checkout write, provider, deployment, or
    publishing capability. A snapshot is deleted after every attempted validator run.
    """

    def __init__(
        self,
        materializer: ProposalSnapshotMaterializer,
        runner: ProposalSandboxRunner,
    ) -> None:
        if not isinstance(materializer, ProposalSnapshotMaterializer):
            raise TypeError("materializer must be a ProposalSnapshotMaterializer.")
        if not isinstance(runner, ProposalSandboxRunner):
            raise TypeError("runner must be a ProposalSandboxRunner.")
        self._materializer = materializer
        self._runner = runner

    def validate(self, proposal_id: str) -> ProposalValidationResult:
        if not isinstance(proposal_id, str) or not proposal_id.strip():
            raise ValueError("proposal_id must be a non-empty string.")
        # Refuse before allocating a snapshot. The runner repeats these checks itself;
        # this earlier gate prevents even temporary file materialization while disabled.
        if not self._runner.config.enabled:
            raise ProposalValidationBlocked("sandbox_execution_disabled")
        if not self._runner.config.security_attested:
            raise ProposalValidationBlocked("sandbox_security_not_attested")

        snapshot = self._materializer.materialize(proposal_id)
        run_result: ValidatorRunResult | None = None
        run_error: BaseException | None = None
        try:
            run_result = self._runner.run_profile(
                snapshot.workspace,
                source_sha=snapshot.source_sha,
                manifest_sha256=snapshot.manifest_sha256,
            )
            if not isinstance(run_result, ValidatorRunResult):
                raise ProposalValidationError("Validator returned an invalid result type.")
            if (
                run_result.source_sha != snapshot.source_sha
                or run_result.manifest_sha256 != snapshot.manifest_sha256
            ):
                raise ProposalValidationError(
                    "Validator result identity did not match the snapshot."
                )
        except BaseException as exc:
            run_error = exc

        try:
            self._materializer.cleanup(snapshot)
        except BaseException as cleanup_error:
            raise ProposalValidationCleanupError(
                "proposal_snapshot_cleanup_failed"
            ) from cleanup_error

        if run_error is not None:
            raise run_error
        if run_result is None:
            raise ProposalValidationError("Validator completed without a result.")

        return ProposalValidationResult(
            proposal_id=proposal_id,
            artifact_sha256=snapshot.artifact_sha256,
            source_sha=snapshot.source_sha,
            manifest_sha256=snapshot.manifest_sha256,
            snapshot_file_count=snapshot.file_count,
            snapshot_total_bytes=snapshot.total_bytes,
            validator=run_result,
        )
