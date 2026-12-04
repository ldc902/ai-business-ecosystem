from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Literal

from .agent_proposal_ledger import AgentProposalError, AgentProposalLedger
from .agent_run_ledger import AgentRunLedger
from .development.contracts import (
    DevelopmentContractError,
    DevelopmentTask,
    ProposedFileChange,
    validate_patch_manifest,
)


_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_PLAN_ROLES = frozenset({"architect", "implementer"})
_PATCH_ROLES = frozenset({"implementer", "test_engineer"})
_REPORT_ROLES = frozenset({"test_engineer"})
_REVIEW_ROLES = frozenset({"reviewer"})
_REVIEW_VERDICTS = frozenset({"blocked", "needs_changes", "ready_for_owner_review"})


class AgentProposalValidationError(RuntimeError):
    """A proposal could not be safely loaded or bound to its immutable run."""


@dataclass(frozen=True, slots=True)
class ProposalValidationReport:
    """Read-only structural validation; never an approval or execution capability."""

    proposal_id: str
    run_id: str
    proposal_type: str
    source_branch: str
    source_sha: str
    task_contract_sha256: str
    status: Literal["structurally_valid", "rejected"]
    findings: tuple[str, ...]
    owner_approval_required: bool = True
    execution_authorized: bool = False
    patch_application_enabled: bool = False

    def to_dict(self) -> dict[str, object]:
        return {
            "proposal_id": self.proposal_id,
            "run_id": self.run_id,
            "proposal_type": self.proposal_type,
            "source_branch": self.source_branch,
            "source_sha": self.source_sha,
            "task_contract_sha256": self.task_contract_sha256,
            "status": self.status,
            "findings": list(self.findings),
            "owner_approval_required": self.owner_approval_required,
            "execution_authorized": self.execution_authorized,
            "patch_application_enabled": self.patch_application_enabled,
        }


@dataclass(frozen=True, slots=True)
class PatchBundleValidationReport:
    """Metadata-only verification of encrypted patch contents against an immutable manifest."""

    patch_bundle_id: str
    run_id: str
    manifest_proposal_id: str
    source_branch: str
    source_sha: str
    task_contract_sha256: str
    status: Literal["structurally_valid", "rejected"]
    findings: tuple[str, ...]
    owner_approval_required: bool = True
    execution_authorized: bool = False
    patch_application_enabled: bool = False

    def to_dict(self) -> dict[str, object]:
        return {
            "patch_bundle_id": self.patch_bundle_id,
            "run_id": self.run_id,
            "manifest_proposal_id": self.manifest_proposal_id,
            "source_branch": self.source_branch,
            "source_sha": self.source_sha,
            "task_contract_sha256": self.task_contract_sha256,
            "status": self.status,
            "findings": list(self.findings),
            "owner_approval_required": self.owner_approval_required,
            "execution_authorized": self.execution_authorized,
            "patch_application_enabled": self.patch_application_enabled,
        }


class AgentProposalValidator:
    """Validate an encrypted proposal against its immutable, source-bound task contract.

    Validation is deterministic and read-only. A structurally valid proposal is merely
    eligible for a separate independent review; it is not approved, trusted, materialized,
    applied, tested or authorized for execution.
    """

    def __init__(
        self,
        proposal_ledger: AgentProposalLedger,
        run_ledger: AgentRunLedger,
    ) -> None:
        if not isinstance(proposal_ledger, AgentProposalLedger):
            raise TypeError("proposal_ledger must be an AgentProposalLedger.")
        if not isinstance(run_ledger, AgentRunLedger):
            raise TypeError("run_ledger must be an AgentRunLedger.")
        if proposal_ledger.run_ledger is not run_ledger:
            raise ValueError("Proposal and run ledgers must share the same run-ledger instance.")
        self.proposal_ledger = proposal_ledger
        self.run_ledger = run_ledger

    @staticmethod
    def _text(value: object, *, field: str, maximum: int) -> bool:
        return (
            isinstance(value, str)
            and bool(value.strip())
            and len(value) <= maximum
            and not any(ord(char) < 32 or ord(char) == 127 for char in value)
        )

    @staticmethod
    def _counts(value: object, *, field: str) -> bool:
        return isinstance(value, int) and not isinstance(value, bool) and value >= 0

    @staticmethod
    def _report(
        metadata: dict,
        *,
        status: Literal["structurally_valid", "rejected"],
        findings: tuple[str, ...],
    ) -> ProposalValidationReport:
        return ProposalValidationReport(
            proposal_id=metadata["proposal_id"],
            run_id=metadata["run_id"],
            proposal_type=metadata["proposal_type"],
            source_branch=metadata["source_branch"],
            source_sha=metadata["source_sha"],
            task_contract_sha256=metadata["task_contract_sha256"],
            status=status,
            findings=findings,
        )

    def _reject(self, metadata: dict, finding: str) -> ProposalValidationReport:
        return self._report(metadata, status="rejected", findings=(finding,))

    def validate(self, proposal_id: str) -> ProposalValidationReport:
        """Return a bounded validation report without changing durable state."""
        try:
            stored = self.proposal_ledger.get_proposal(proposal_id)
        except Exception as exc:
            # Preserve typed integrity/key errors while preventing accidental plaintext
            # or backend diagnostics from being copied into a public review report.
            from .agent_proposal_ledger import (
                AgentProposalError,
                AgentProposalKeyUnavailable,
            )

            if isinstance(exc, (AgentProposalError, AgentProposalKeyUnavailable)):
                raise
            raise AgentProposalValidationError(
                "The encrypted proposal could not be loaded safely."
            ) from None

        metadata = {
            key: stored.get(key)
            for key in (
                "proposal_id",
                "run_id",
                "proposal_type",
                "agent_id",
                "source_branch",
                "source_sha",
                "task_contract_sha256",
            )
        }
        proposal = stored.get("proposal")
        run = self.run_ledger.get_run(metadata["run_id"])
        if run is None:
            raise AgentProposalValidationError("The proposal's source-bound run no longer exists.")

        for field in (
            "agent_id",
            "source_branch",
            "source_sha",
            "task_contract_sha256",
        ):
            run_field = "agent_role_snapshot" if field == "agent_id" else field
            if field == "agent_id":
                matches = metadata[field] == run.get("agent_id")
            else:
                matches = metadata[field] == run.get(run_field)
            if not matches:
                return self._reject(metadata, f"run_binding_mismatch:{field}")

        if run.get("status") != "awaiting_review":
            return self._reject(metadata, "run_not_awaiting_independent_review")
        if not isinstance(proposal, dict):
            return self._reject(metadata, "proposal_body_is_not_a_json_object")

        contract = run.get("task_contract")
        if not isinstance(contract, dict):
            return self._reject(metadata, "run_task_contract_is_invalid")
        try:
            canonical_contract = json.dumps(
                contract,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
                allow_nan=False,
            ).encode("utf-8", "strict")
        except (TypeError, ValueError, UnicodeEncodeError, RecursionError):
            return self._reject(metadata, "run_task_contract_is_not_canonical_json")
        if hashlib.sha256(canonical_contract).hexdigest() != run.get("task_contract_sha256"):
            return self._reject(metadata, "run_task_contract_digest_mismatch")
        if (
            contract.get("source_branch") != run.get("source_branch")
            or contract.get("source_sha") != run.get("source_sha")
        ):
            return self._reject(metadata, "run_task_contract_source_mismatch")

        proposal_type = metadata["proposal_type"]
        role = run.get("agent_role_snapshot")

        if proposal_type == "implementation_plan":
            return self._validate_plan(metadata, proposal, contract, role)
        if proposal_type == "patch_manifest":
            return self._validate_patch_manifest(metadata, proposal, contract, role)
        if proposal_type == "test_report":
            return self._validate_test_report(metadata, proposal, contract, role)
        if proposal_type == "review_findings":
            return self._validate_review_findings(metadata, proposal, role)
        return self._reject(metadata, "unsupported_proposal_type")

    def _validate_plan(
        self,
        metadata: dict,
        proposal: dict,
        contract: dict,
        role: object,
    ) -> ProposalValidationReport:
        if role not in _PLAN_ROLES:
            return self._reject(metadata, "role_not_permitted_to_submit_implementation_plan")
        if set(proposal) != {"objective", "steps", "acceptance_criteria"}:
            return self._reject(metadata, "implementation_plan_schema_mismatch")
        objective = contract.get("objective")
        criteria = contract.get("acceptance_criteria")
        steps = proposal.get("steps")
        if (
            not self._text(objective, field="objective", maximum=2000)
            or proposal.get("objective") != objective
        ):
            return self._reject(metadata, "implementation_plan_objective_differs_from_owner_contract")
        if not isinstance(criteria, list) or proposal.get("acceptance_criteria") != criteria:
            return self._reject(metadata, "implementation_plan_acceptance_criteria_were_changed")
        if (
            not isinstance(steps, list)
            or not 1 <= len(steps) <= 20
            or any(not self._text(step, field="step", maximum=500) for step in steps)
        ):
            return self._reject(metadata, "implementation_plan_steps_are_invalid")
        return self._report(
            metadata,
            status="structurally_valid",
            findings=(
                "objective_matches_immutable_owner_contract",
                "acceptance_criteria_match_immutable_owner_contract",
                "bounded_steps_schema_valid",
                "independent_review_and_owner_approval_still_required",
            ),
        )

    def _validate_patch_manifest(
        self,
        metadata: dict,
        proposal: dict,
        contract: dict,
        role: object,
    ) -> ProposalValidationReport:
        if role not in _PATCH_ROLES:
            return self._reject(metadata, "role_not_permitted_to_submit_patch_manifest")
        if set(proposal) != {"changes"}:
            return self._reject(metadata, "patch_manifest_schema_mismatch")
        changes_payload = proposal.get("changes")
        paths = contract.get("path_allowlist")
        criteria = contract.get("acceptance_criteria")
        objective = contract.get("objective")
        if (
            not isinstance(paths, list)
            or not paths
            or any(not isinstance(path, str) for path in paths)
            or not isinstance(criteria, list)
            or not criteria
            or any(not isinstance(item, str) for item in criteria)
            or not isinstance(objective, str)
        ):
            return self._reject(metadata, "immutable_task_contract_write_scope_is_invalid")
        if not isinstance(changes_payload, list) or not 1 <= len(changes_payload) <= 50:
            return self._reject(metadata, "patch_manifest_change_count_is_invalid")

        changes: list[ProposedFileChange] = []
        for item in changes_payload:
            if not isinstance(item, dict) or set(item) != {
                "path", "operation", "content_sha256", "content_bytes"
            }:
                return self._reject(metadata, "patch_manifest_entry_schema_mismatch")
            if (
                not self._text(item.get("path"), field="path", maximum=512)
                or not isinstance(item.get("operation"), str)
                or not isinstance(item.get("content_sha256"), str)
                or not _SHA256_RE.fullmatch(item["content_sha256"])
                or not self._counts(item.get("content_bytes"), field="content_bytes")
            ):
                return self._reject(metadata, "patch_manifest_entry_value_invalid")
            try:
                changes.append(ProposedFileChange(**item))
            except (DevelopmentContractError, TypeError):
                return self._reject(metadata, "patch_manifest_entry_violates_development_contract")

        try:
            task = DevelopmentTask(
                task_id="proposal_review",
                role=role,
                objective=objective,
                acceptance_criteria=tuple(criteria),
                allowed_paths=tuple(paths),
            )
            validate_patch_manifest(task, tuple(changes))
        except (DevelopmentContractError, TypeError, ValueError):
            return self._reject(metadata, "patch_manifest_violates_immutable_write_allowlist")

        return self._report(
            metadata,
            status="structurally_valid",
            findings=(
                "patch_paths_match_immutable_development_write_allowlist",
                "manifest_size_and_sha256_fields_are_well_formed",
                "file_content_bytes_are_not_present_or_materialized",
                "no_patch_was_applied_and_no_tests_were_executed",
                "independent_review_and_owner_approval_still_required",
            ),
        )

    @staticmethod
    def _patch_bundle_report(
        metadata: dict,
        *,
        status: Literal["structurally_valid", "rejected"],
        findings: tuple[str, ...],
    ) -> PatchBundleValidationReport:
        return PatchBundleValidationReport(
            patch_bundle_id=metadata["patch_bundle_id"],
            run_id=metadata["run_id"],
            manifest_proposal_id=metadata["manifest_proposal_id"],
            source_branch=metadata["source_branch"],
            source_sha=metadata["source_sha"],
            task_contract_sha256=metadata["task_contract_sha256"],
            status=status,
            findings=findings,
        )

    def _reject_patch_bundle(
        self, metadata: dict, finding: str
    ) -> PatchBundleValidationReport:
        return self._patch_bundle_report(
            metadata, status="rejected", findings=(finding,)
        )

    def validate_patch_bundle(self, patch_bundle_id: str) -> PatchBundleValidationReport:
        """Verify encrypted UTF-8 file contents against the exact run-bound patch manifest.

        This is read-only: it never materializes a path, writes a file or executes code.
        """
        try:
            stored = self.proposal_ledger.get_patch_bundle(patch_bundle_id)
        except Exception as exc:
            from .agent_proposal_ledger import AgentProposalKeyUnavailable

            if isinstance(exc, (AgentProposalError, AgentProposalKeyUnavailable)):
                raise
            raise AgentProposalValidationError(
                "The encrypted patch bundle could not be loaded safely."
            ) from None

        metadata = {
            key: stored.get(key)
            for key in (
                "patch_bundle_id",
                "run_id",
                "manifest_proposal_id",
                "agent_id",
                "source_branch",
                "source_sha",
                "task_contract_sha256",
            )
        }
        run = self.run_ledger.get_run(metadata["run_id"])
        if run is None:
            raise AgentProposalValidationError(
                "The patch bundle's source-bound run no longer exists."
            )

        for field in ("agent_id", "source_branch", "source_sha", "task_contract_sha256"):
            if metadata[field] != run.get(field):
                return self._reject_patch_bundle(
                    metadata, f"patch_bundle_run_binding_mismatch:{field}"
                )
        if run.get("status") != "awaiting_review":
            return self._reject_patch_bundle(
                metadata, "run_not_awaiting_independent_review"
            )

        try:
            manifest_stored = self.proposal_ledger.get_proposal(
                metadata["manifest_proposal_id"]
            )
        except AgentProposalError:
            return self._reject_patch_bundle(
                metadata, "referenced_patch_manifest_could_not_be_loaded"
            )
        if (
            manifest_stored.get("proposal_type") != "patch_manifest"
            or manifest_stored.get("run_id") != metadata["run_id"]
            or manifest_stored.get("agent_id") != metadata["agent_id"]
            or manifest_stored.get("source_branch") != metadata["source_branch"]
            or manifest_stored.get("source_sha") != metadata["source_sha"]
            or manifest_stored.get("task_contract_sha256")
            != metadata["task_contract_sha256"]
        ):
            return self._reject_patch_bundle(
                metadata, "referenced_manifest_does_not_match_patch_bundle_source"
            )

        manifest_report = self.validate(metadata["manifest_proposal_id"])
        if manifest_report.status != "structurally_valid":
            return self._reject_patch_bundle(
                metadata, "referenced_patch_manifest_is_not_structurally_valid"
            )

        bundle = stored.get("patch_bundle")
        if (
            not isinstance(bundle, dict)
            or set(bundle) != {"manifest_proposal_id", "changes"}
            or bundle.get("manifest_proposal_id") != metadata["manifest_proposal_id"]
        ):
            return self._reject_patch_bundle(metadata, "patch_bundle_schema_or_manifest_mismatch")

        manifest_changes = manifest_stored.get("proposal", {}).get("changes")
        bundle_changes = bundle.get("changes")
        if (
            not isinstance(manifest_changes, list)
            or not 1 <= len(manifest_changes) <= 50
            or not isinstance(bundle_changes, list)
            or len(bundle_changes) != len(manifest_changes)
        ):
            return self._reject_patch_bundle(metadata, "patch_bundle_change_count_mismatch")

        manifest_by_path: dict[str, dict] = {}
        for item in manifest_changes:
            if not isinstance(item, dict) or not isinstance(item.get("path"), str):
                return self._reject_patch_bundle(metadata, "referenced_manifest_entries_are_invalid")
            path_key = item["path"]
            folded = path_key.casefold()
            if folded in {key.casefold() for key in manifest_by_path}:
                return self._reject_patch_bundle(metadata, "referenced_manifest_paths_are_ambiguous")
            manifest_by_path[path_key] = item

        bundle_by_path: dict[str, dict] = {}
        folded_bundle_paths: set[str] = set()
        for item in bundle_changes:
            if (
                not isinstance(item, dict)
                or set(item) != {"path", "operation", "content"}
                or not isinstance(item.get("path"), str)
                or not isinstance(item.get("operation"), str)
                or not isinstance(item.get("content"), str)
                or "\\x00" in item.get("content", "")
            ):
                return self._reject_patch_bundle(metadata, "patch_bundle_entry_schema_mismatch")
            folded = item["path"].casefold()
            if folded in folded_bundle_paths:
                return self._reject_patch_bundle(metadata, "patch_bundle_has_duplicate_or_case_colliding_paths")
            folded_bundle_paths.add(folded)
            bundle_by_path[item["path"]] = item

        if bundle_by_path.keys() != manifest_by_path.keys():
            return self._reject_patch_bundle(metadata, "patch_bundle_paths_do_not_match_manifest")

        total_content_bytes = 0
        for path, bundle_item in bundle_by_path.items():
            manifest_item = manifest_by_path[path]
            if bundle_item["operation"] != manifest_item.get("operation"):
                return self._reject_patch_bundle(
                    metadata, "patch_bundle_operation_does_not_match_manifest"
                )
            try:
                content_bytes = bundle_item["content"].encode("utf-8", "strict")
            except UnicodeEncodeError:
                return self._reject_patch_bundle(
                    metadata, "patch_bundle_content_is_not_strict_utf8"
                )
            if len(content_bytes) > 1_000_000:
                return self._reject_patch_bundle(
                    metadata, "patch_bundle_file_exceeds_one_megabyte"
                )
            total_content_bytes += len(content_bytes)
            if (
                manifest_item.get("content_bytes") != len(content_bytes)
                or manifest_item.get("content_sha256")
                != hashlib.sha256(content_bytes).hexdigest()
            ):
                return self._reject_patch_bundle(
                    metadata, "patch_bundle_content_does_not_match_manifest_digest"
                )

        if total_content_bytes > 5_000_000:
            return self._reject_patch_bundle(
                metadata, "patch_bundle_aggregate_content_exceeds_five_megabytes"
            )

        return self._patch_bundle_report(
            metadata,
            status="structurally_valid",
            findings=(
                "patch_bundle_matches_exact_same_run_manifest",
                "patch_paths_and_operations_match_manifest",
                "all_utf8_content_byte_counts_and_sha256_digests_match",
                "patch_content_verified_but_not_materialized",
                "owner_approval_and_separate_execution_authorization_still_required",
            ),
        )

    def _validate_test_report(
        self,
        metadata: dict,
        proposal: dict,
        contract: dict,
        role: object,
    ) -> ProposalValidationReport:
        if role not in _REPORT_ROLES:
            return self._reject(metadata, "role_not_permitted_to_submit_test_report")
        required = {
            "source_sha",
            "command",
            "exit_code",
            "test_count",
            "passed_count",
            "failure_count",
            "error_count",
            "skipped_count",
        }
        if set(proposal) != required:
            return self._reject(metadata, "test_report_schema_mismatch")
        if (
            proposal.get("source_sha") != metadata["source_sha"]
            or proposal.get("source_sha") != contract.get("source_sha")
        ):
            return self._reject(metadata, "test_report_source_sha_mismatch")
        if not self._text(proposal.get("command"), field="command", maximum=512):
            return self._reject(metadata, "test_report_command_is_invalid")
        count_fields = (
            "test_count", "passed_count", "failure_count", "error_count", "skipped_count"
        )
        if not all(self._counts(proposal.get(field), field=field) for field in count_fields):
            return self._reject(metadata, "test_report_counts_are_invalid")
        exit_code = proposal.get("exit_code")
        if (
            isinstance(exit_code, bool)
            or not isinstance(exit_code, int)
            or not 0 <= exit_code <= 255
        ):
            return self._reject(metadata, "test_report_exit_code_is_invalid")
        total = sum(proposal[field] for field in count_fields[1:])
        if proposal["test_count"] < 1 or total != proposal["test_count"]:
            return self._reject(metadata, "test_report_counts_do_not_reconcile")
        has_failures = proposal["failure_count"] > 0 or proposal["error_count"] > 0
        if (exit_code == 0) == has_failures:
            return self._reject(metadata, "test_report_exit_code_conflicts_with_test_counts")
        return self._report(
            metadata,
            status="structurally_valid",
            findings=(
                "test_report_is_bound_to_the_run_source_sha",
                "test_counts_and_exit_code_are_internally_consistent",
                "self_reported_test_output_is_not_execution_attestation",
                "independent_validation_evidence_and_owner_approval_still_required",
            ),
        )

    def _validate_review_findings(
        self,
        metadata: dict,
        proposal: dict,
        role: object,
    ) -> ProposalValidationReport:
        if role not in _REVIEW_ROLES:
            return self._reject(metadata, "role_not_permitted_to_submit_review_findings")
        if set(proposal) != {"verdict", "findings"}:
            return self._reject(metadata, "review_findings_schema_mismatch")
        verdict = proposal.get("verdict")
        findings = proposal.get("findings")
        if not isinstance(verdict, str) or verdict not in _REVIEW_VERDICTS:
            return self._reject(metadata, "review_verdict_cannot_approve_or_bypass_owner_gate")
        if (
            not isinstance(findings, list)
            or not 1 <= len(findings) <= 20
            or any(not self._text(item, field="finding", maximum=1000) for item in findings)
        ):
            return self._reject(metadata, "review_findings_list_is_invalid")
        return self._report(
            metadata,
            status="structurally_valid",
            findings=(
                "review_findings_schema_valid",
                "review_verdict_is_non_approving",
                "owner_adjudication_is_still_required",
            ),
        )
