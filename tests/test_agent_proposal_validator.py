from __future__ import annotations

import hashlib

import pytest

from ai_company.agent_proposal_validator import (
    AgentProposalValidator,
)
from test_agent_proposal_ledger import ACTOR, MemoryKeyProvider, create_running_ledger
from test_agent_run_ledger import create_run, enable_agent, setup_ledgers


def make_reviewable(tmp_path):
    context, run, proposal_ledger = create_running_ledger(tmp_path)
    context["runs"].transition(
        run["run_id"],
        new_status="awaiting_review",
        actor=ACTOR,
        reason="The implementer submitted its result for independent review.",
    )
    validator = AgentProposalValidator(proposal_ledger, context["runs"])
    return context, run, proposal_ledger, validator


def store(ledger, run, proposal_type, proposal, key):
    metadata, created = ledger.store_proposal(
        run["run_id"],
        proposal_type=proposal_type,
        proposal=proposal,
        idempotency_key=key,
        actor=ACTOR,
    )
    assert created is True
    return metadata


def test_implementation_plan_must_preserve_owner_objective_and_acceptance_criteria(tmp_path):
    context, run, ledger, validator = make_reviewable(tmp_path)
    contract = run["task_contract"]
    metadata = store(
        ledger,
        run,
        "implementation_plan",
        {
            "objective": contract["objective"],
            "steps": [
                "Inspect the exact source revision and relevant tests.",
                "Implement only within the approved documentation path.",
            ],
            "acceptance_criteria": contract["acceptance_criteria"],
        },
        "stage105-plan-valid",
    )

    report = validator.validate(metadata["proposal_id"])

    assert report.status == "structurally_valid"
    assert "objective_matches_immutable_owner_contract" in report.findings
    assert "acceptance_criteria_match_immutable_owner_contract" in report.findings
    assert report.owner_approval_required is True
    assert report.execution_authorized is False
    assert report.patch_application_enabled is False
    assert context["runs"].get_run(run["run_id"])["status"] == "awaiting_review"


def test_implementation_plan_cannot_expand_scope_or_rewrite_acceptance_criteria(tmp_path):
    _, run, ledger, validator = make_reviewable(tmp_path)
    contract = run["task_contract"]
    changed_criteria = list(contract["acceptance_criteria"])
    changed_criteria[0] = "Rewrite protected control-plane files."
    metadata = store(
        ledger,
        run,
        "implementation_plan",
        {
            "objective": contract["objective"],
            "steps": ["Inspect the source and prepare a bounded change."],
            "acceptance_criteria": changed_criteria,
        },
        "stage105-plan-scope-change",
    )

    report = validator.validate(metadata["proposal_id"])

    assert report.status == "rejected"
    assert report.findings == ("implementation_plan_acceptance_criteria_were_changed",)


def test_patch_manifest_is_validated_against_immutable_path_allowlist(tmp_path):
    _, run, ledger, validator = make_reviewable(tmp_path)
    metadata = store(
        ledger,
        run,
        "patch_manifest",
        {
            "changes": [
                {
                    "path": "docs/README.md",
                    "operation": "modify",
                    "content_sha256": hashlib.sha256(b"proposed docs").hexdigest(),
                    "content_bytes": len(b"proposed docs"),
                }
            ]
        },
        "stage105-patch-in-scope",
    )

    report = validator.validate(metadata["proposal_id"])

    assert report.status == "structurally_valid"
    assert "patch_paths_match_immutable_development_write_allowlist" in report.findings
    assert "file_content_bytes_are_not_present_or_materialized" in report.findings
    assert report.patch_application_enabled is False


@pytest.mark.parametrize(
    "path",
    [
        "../outside.md",
        "src/ai_company/api.py",
        "docs/README.md/child.py",
    ],
)
def test_patch_manifest_rejects_traversal_control_plane_and_parent_collisions(tmp_path, path):
    _, run, ledger, validator = make_reviewable(tmp_path)
    metadata = store(
        ledger,
        run,
        "patch_manifest",
        {
            "changes": [
                {
                    "path": path,
                    "operation": "modify",
                    "content_sha256": "a" * 64,
                    "content_bytes": 20,
                }
            ]
        },
        f"stage105-patch-reject-{hashlib.sha256(path.encode()).hexdigest()[:12]}",
    )

    report = validator.validate(metadata["proposal_id"])

    assert report.status == "rejected"
    assert report.findings[0] in {
        "patch_manifest_entry_violates_development_contract",
        "patch_manifest_violates_immutable_write_allowlist",
    }


def test_patch_manifest_rejects_boolean_byte_count_and_malformed_digest(tmp_path):
    _, run, ledger, validator = make_reviewable(tmp_path)
    metadata = store(
        ledger,
        run,
        "patch_manifest",
        {
            "changes": [
                {
                    "path": "docs/README.md",
                    "operation": "modify",
                    "content_sha256": "not-a-sha256",
                    "content_bytes": True,
                }
            ]
        },
        "stage105-patch-invalid-values",
    )

    report = validator.validate(metadata["proposal_id"])

    assert report.status == "rejected"
    assert report.findings == ("patch_manifest_entry_value_invalid",)


def test_test_report_is_structural_only_and_must_reconcile_counts_and_source(tmp_path):
    context = setup_ledgers(tmp_path)
    enable_agent(context["agents"], "test_engineer", "test_engineer")
    planned, _ = create_run(
        context,
        agent_id="test_engineer",
        idempotency_key="stage105-test-engineer-run",
    )
    run = context["runs"].start_assigned_run(
        planned["run_id"], agent_id="test_engineer"
    )
    context["runs"].transition(
        run["run_id"],
        new_status="awaiting_review",
        actor=ACTOR,
        reason="The test engineer submitted a report.",
    )
    from ai_company.agent_proposal_ledger import AgentProposalLedger

    ledger = AgentProposalLedger(context["runs"], key_provider=MemoryKeyProvider())
    validator = AgentProposalValidator(ledger, context["runs"])
    metadata = store(
        ledger,
        run,
        "test_report",
        {
            "source_sha": run["source_sha"],
            "command": "python -m pytest tests/test_feature.py -q",
            "exit_code": 0,
            "test_count": 8,
            "passed_count": 7,
            "failure_count": 0,
            "error_count": 0,
            "skipped_count": 1,
        },
        "stage105-test-report-valid",
    )

    report = validator.validate(metadata["proposal_id"])

    assert report.status == "structurally_valid"
    assert "self_reported_test_output_is_not_execution_attestation" in report.findings
    assert report.execution_authorized is False


def test_test_report_rejects_inconsistent_counts_and_different_source_sha(tmp_path):
    context = setup_ledgers(tmp_path)
    enable_agent(context["agents"], "test_engineer", "test_engineer")
    planned, _ = create_run(
        context,
        agent_id="test_engineer",
        idempotency_key="stage105-test-engineer-run-invalid",
    )
    run = context["runs"].start_assigned_run(
        planned["run_id"], agent_id="test_engineer"
    )
    context["runs"].transition(
        run["run_id"],
        new_status="awaiting_review",
        actor=ACTOR,
        reason="The test engineer submitted a report.",
    )
    from ai_company.agent_proposal_ledger import AgentProposalLedger

    ledger = AgentProposalLedger(context["runs"], key_provider=MemoryKeyProvider())
    validator = AgentProposalValidator(ledger, context["runs"])
    metadata = store(
        ledger,
        run,
        "test_report",
        {
            "source_sha": "b" * 40,
            "command": "python -m pytest -q",
            "exit_code": 0,
            "test_count": 4,
            "passed_count": 2,
            "failure_count": 0,
            "error_count": 0,
            "skipped_count": 1,
        },
        "stage105-test-report-invalid",
    )

    report = validator.validate(metadata["proposal_id"])

    assert report.status == "rejected"
    assert report.findings == ("test_report_source_sha_mismatch",)


def test_reviewer_cannot_submit_an_approving_verdict_through_review_findings(tmp_path):
    _, run, ledger, validator = make_reviewable(tmp_path)
    metadata = store(
        ledger,
        run,
        "review_findings",
        {"verdict": "blocked", "findings": ["A reviewer report is advisory only."]},
        "stage105-review-findings",
    )
    loaded = ledger.get_proposal(metadata["proposal_id"])
    report = validator._validate_review_findings(
        metadata,
        {"verdict": "approved", "findings": ["Looks good."]},
        "reviewer",
    )

    assert loaded["proposal"]["verdict"] == "blocked"
    assert report.status == "rejected"
    assert report.findings == ("review_verdict_cannot_approve_or_bypass_owner_gate",)


def test_proposal_cannot_be_validated_before_run_enters_independent_review(tmp_path):
    context, run, ledger = create_running_ledger(tmp_path)
    metadata = store(
        ledger,
        run,
        "implementation_plan",
        {
            "objective": run["task_contract"]["objective"],
            "steps": ["Inspect the source revision and preserve the scoped task."],
            "acceptance_criteria": run["task_contract"]["acceptance_criteria"],
        },
        "stage105-run-still-running",
    )
    validator = AgentProposalValidator(ledger, context["runs"])

    report = validator.validate(metadata["proposal_id"])

    assert report.status == "rejected"
    assert report.findings == ("run_not_awaiting_independent_review",)
    assert context["runs"].get_run(run["run_id"])["status"] == "running"



def test_validator_detects_run_task_contract_digest_mismatch(tmp_path):
    import json
    import sqlite3

    context, run, ledger, validator = make_reviewable(tmp_path)
    contract = run["task_contract"]
    metadata = store(
        ledger,
        run,
        "implementation_plan",
        {
            "objective": contract["objective"],
            "steps": ["Inspect the source and preserve the immutable task contract."],
            "acceptance_criteria": contract["acceptance_criteria"],
        },
        "stage105-tampered-contract",
    )
    modified_contract = {**contract, "objective": "A tampered task objective."}
    encoded = json.dumps(
        modified_contract,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    with sqlite3.connect(context["database"]) as conn:
        conn.execute("DROP TRIGGER agent_run_identity_immutable")
        conn.execute(
            "UPDATE agent_runs SET task_contract_json=? WHERE run_id=?",
            (encoded, run["run_id"]),
        )

    report = validator.validate(metadata["proposal_id"])

    assert report.status == "rejected"
    assert report.findings == ("run_task_contract_digest_mismatch",)
