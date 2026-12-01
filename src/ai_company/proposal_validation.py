from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from .proposal_sandbox import (
    ProposalSandboxRunner,
    VALIDATOR_PROFILE,
    ValidatorRunResult,
)
from .proposal_snapshot import ProposalSnapshotMaterializer
from .proposal_validation_ledger import (
    ProposalValidationLedger,
    ProposalValidationLedgerError,
)


class ProposalValidationError(RuntimeError):
    """A validation result did not preserve the snapshot's trusted identity."""


class ProposalValidationUnavailable(RuntimeError):
    """The owner-configured validation components are incomplete or unavailable."""


class ProposalValidationBlocked(RuntimeError):
    """The explicit sandbox execution or security-attestation gate is closed."""


class ProposalValidationCleanupError(RuntimeError):
    """Snapshot or OCI container cleanup could not be safely verified."""


@dataclass(frozen=True)
class ProposalValidationResult:
    run_id: str
    proposal_id: str
    artifact_sha256: str
    source_sha: str
    manifest_sha256: str
    snapshot_file_count: int
    snapshot_total_bytes: int
    validator: ValidatorRunResult


class ProposalValidationService:
    """Compose trusted snapshot, fixed OCI validator, and append-only evidence journal.

    This service has no patch-apply, source checkout write, provider, deployment, or
    publishing capability. A snapshot is deleted after every attempted validator run.
    The evidence journal must succeed before the service can return a validation result.
    """

    def __init__(
        self,
        materializer: ProposalSnapshotMaterializer,
        runner: ProposalSandboxRunner,
        ledger: ProposalValidationLedger,
    ) -> None:
        if not isinstance(materializer, ProposalSnapshotMaterializer):
            raise TypeError("materializer must be a ProposalSnapshotMaterializer.")
        if not isinstance(runner, ProposalSandboxRunner):
            raise TypeError("runner must be a ProposalSandboxRunner.")
        if not isinstance(ledger, ProposalValidationLedger):
            raise TypeError("ledger must be a ProposalValidationLedger.")
        self._materializer = materializer
        self._runner = runner
        self._ledger = ledger

    @staticmethod
    def _profile_sha256() -> str:
        profile = [
            {"command_id": item.command_id, "argv": list(item.argv)}
            for item in VALIDATOR_PROFILE
        ]
        canonical = json.dumps(
            profile,
            ensure_ascii=True,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    @staticmethod
    def _step_evidence(result: ValidatorRunResult) -> list[dict[str, Any]]:
        records: list[dict[str, Any]] = []
        for step in result.steps:
            output_bytes = step.output.encode("utf-8", errors="strict")
            records.append(
                {
                    "command_id": step.command_id,
                    "started_at": step.started_at,
                    "finished_at": step.finished_at,
                    "exit_code": step.exit_code,
                    "timed_out": step.timed_out,
                    "output_sha256": hashlib.sha256(output_bytes).hexdigest(),
                    "output_bytes": len(output_bytes),
                    "output_truncated": step.output_truncated,
                    "container_cleanup_verified": step.cleanup_verified,
                    "failure_code": step.failure_code,
                }
            )
        return records

    @staticmethod
    def _validate_runner_result_contract(result: ValidatorRunResult) -> None:
        if not isinstance(result.success, bool):
            raise ProposalValidationError("Validator success flag is not a boolean.")
        expected_ids = [command.command_id for command in VALIDATOR_PROFILE]
        actual_ids = [step.command_id for step in result.steps]
        if (
            not actual_ids
            or len(actual_ids) > len(expected_ids)
            or actual_ids != expected_ids[: len(actual_ids)]
        ):
            raise ProposalValidationError(
                "Validator step sequence did not match the fixed repository profile."
            )

        if any(not step.cleanup_verified for step in result.steps):
            raise ProposalValidationCleanupError(
                "validator_container_cleanup_unverified"
            )

        if result.success:
            if actual_ids != expected_ids or result.failure_code is not None:
                raise ProposalValidationError(
                    "Successful validator did not complete the full fixed profile."
                )
            if any(
                step.exit_code != 0
                or step.timed_out
                or step.output_truncated
                or step.failure_code is not None
                for step in result.steps
            ):
                raise ProposalValidationError(
                    "Successful validator contains failing step evidence."
                )
            return

        if (
            result.failure_code is None
            or result.steps[-1].failure_code != result.failure_code
        ):
            raise ProposalValidationError(
                "Failed validator result does not match its final step evidence."
            )

    @staticmethod
    def _failure_code(error: BaseException, *, snapshot_created: bool) -> str:
        if isinstance(error, ProposalValidationCleanupError):
            return "validator_cleanup_unverified"
        if isinstance(error, ProposalValidationError):
            return "validator_provenance_mismatch"
        if isinstance(error, ProposalValidationLedgerError):
            return "validation_journal_error"
        if not snapshot_created:
            return "snapshot_materialization_failed"
        return "validator_execution_error"

    def validate(self, proposal_id: str) -> ProposalValidationResult:
        if not isinstance(proposal_id, str) or not proposal_id.strip():
            raise ValueError("proposal_id must be a non-empty string.")

        identity = self._materializer.validation_identity(proposal_id)
        image_ref = self._runner.config.image_ref
        validator_version = self._runner.config.validator_version
        run_id = self._ledger.start_attempt(
            proposal_id=identity["proposal_id"],
            artifact_sha256=identity["artifact_sha256"],
            source_sha=identity["source_sha"],
            manifest_sha256=identity["manifest_sha256"],
            image_ref=image_ref,
            validator_version=validator_version,
            validator_profile_sha256=self._profile_sha256(),
        )

        # Check gates after recording the attempt but before allocating any workspace.
        if not self._runner.config.enabled:
            self._ledger.append_event(
                run_id,
                "attempt_blocked",
                {"reason_code": "sandbox_execution_disabled"},
            )
            self._ledger.finish(run_id, "blocked", "sandbox_execution_disabled")
            raise ProposalValidationBlocked("sandbox_execution_disabled")
        if not self._runner.config.security_attested:
            self._ledger.append_event(
                run_id,
                "attempt_blocked",
                {"reason_code": "sandbox_security_not_attested"},
            )
            self._ledger.finish(run_id, "blocked", "sandbox_security_not_attested")
            raise ProposalValidationBlocked("sandbox_security_not_attested")

        snapshot = None
        run_result: ValidatorRunResult | None = None
        operation_error: BaseException | None = None
        journal_error: BaseException | None = None
        cleanup_error: BaseException | None = None
        cleanup_verified: bool | None = None

        try:
            snapshot = self._materializer.materialize(proposal_id)
            if (
                snapshot.artifact_sha256 != identity["artifact_sha256"]
                or snapshot.source_sha != identity["source_sha"]
                or snapshot.manifest_sha256 != identity["manifest_sha256"]
            ):
                raise ProposalValidationError(
                    "Materialized snapshot identity did not match proposal metadata."
                )
            self._ledger.append_event(
                run_id,
                "snapshot_materialized",
                {
                    "file_count": snapshot.file_count,
                    "total_bytes": snapshot.total_bytes,
                },
            )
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
                or run_result.image_ref != image_ref
                or run_result.validator_version != validator_version
            ):
                raise ProposalValidationError(
                    "Validator result identity did not match the snapshot."
                )
            self._ledger.append_event(
                run_id,
                "validator_completed",
                {
                    "success": run_result.success,
                    "failure_code": run_result.failure_code,
                    "steps": self._step_evidence(run_result),
                },
            )
            self._validate_runner_result_contract(run_result)
        except BaseException as exc:  # noqa: BLE001 - preserve journal failure evidence during interruption.  # noqa: BLE001 - always attempt and journal snapshot cleanup.  # noqa: BLE001 - persist the terminal outcome even on interruption.
            if isinstance(exc, ProposalValidationLedgerError):
                journal_error = exc
            else:
                operation_error = exc
        finally:
            if snapshot is not None:
                try:
                    self._materializer.cleanup(snapshot)
                    cleanup_verified = True
                except BaseException as exc:
                    cleanup_error = exc
                    cleanup_verified = False
                try:
                    cleanup_event = (
                        "snapshot_cleanup_verified"
                        if cleanup_verified
                        else "snapshot_cleanup_failed"
                    )
                    self._ledger.append_event(
                        run_id,
                        cleanup_event,
                        {"verified": cleanup_verified},
                    )
                except BaseException as exc:
                    journal_error = journal_error or exc

        if journal_error is not None:
            raise ProposalValidationLedgerError(
                "Validation evidence could not be durably recorded."
            ) from journal_error

        if cleanup_error is not None:
            try:
                self._ledger.finish(run_id, "cleanup_failed", "snapshot_cleanup_unverified")
            except ProposalValidationLedgerError as exc:
                raise ProposalValidationLedgerError(
                    "Cleanup failure could not be journaled."
                ) from exc
            raise ProposalValidationCleanupError(
                "proposal_snapshot_cleanup_failed"
            ) from cleanup_error

        if operation_error is not None:
            failure_code = self._failure_code(
                operation_error,
                snapshot_created=snapshot is not None,
            )
            try:
                self._ledger.append_event(
                    run_id,
                    "validation_failed",
                    {
                        "failure_code": failure_code,
                        "snapshot_cleanup_verified": cleanup_verified,
                        "validator_cleanup_verified": (
                            all(step.cleanup_verified for step in run_result.steps)
                            if run_result is not None
                            else None
                        ),
                    },
                )
                terminal_status = (
                    "cleanup_failed"
                    if isinstance(operation_error, ProposalValidationCleanupError)
                    else "failed"
                )
                self._ledger.finish(run_id, terminal_status, failure_code)
            except ProposalValidationLedgerError as exc:
                raise ProposalValidationLedgerError(
                    "Validation failure could not be journaled."
                ) from exc
            raise operation_error

        if snapshot is None or run_result is None or cleanup_verified is not True:
            raise ProposalValidationError("Validation completed without verified snapshot cleanup.")

        status = "succeeded" if run_result.success else "failed"
        try:
            if not run_result.success:
                self._ledger.append_event(
                    run_id,
                    "validation_failed",
                    {
                        "failure_code": run_result.failure_code or "validator_failed",
                        "snapshot_cleanup_verified": True,
                        "validator_cleanup_verified": all(
                            step.cleanup_verified for step in run_result.steps
                        ),
                    },
                )
            failure_code = None
            if not run_result.success:
                failure_code = run_result.failure_code or "validator_failed"
            self._ledger.finish(run_id, status, failure_code)
        except ProposalValidationLedgerError as exc:
            raise ProposalValidationLedgerError(
                "Validation result could not be journaled."
            ) from exc

        return ProposalValidationResult(
            run_id=run_id,
            proposal_id=proposal_id,
            artifact_sha256=snapshot.artifact_sha256,
            source_sha=snapshot.source_sha,
            manifest_sha256=snapshot.manifest_sha256,
            snapshot_file_count=snapshot.file_count,
            snapshot_total_bytes=snapshot.total_bytes,
            validator=run_result,
        )
