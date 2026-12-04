from __future__ import annotations

import hashlib
import unicodedata

import pytest

from ai_company.development.contracts import (
    DevelopmentContractError,
    DevelopmentTask,
    ProposedFileChange,
    topological_layers,
    validate_patch_manifest,
)


def task(task_id, role, *, paths=(), dependencies=()):
    return DevelopmentTask(
        task_id=task_id,
        role=role,
        objective="Implement a bounded unit of work.",
        acceptance_criteria=("The behavior is covered by a regression test.",),
        allowed_paths=tuple(paths),
        depends_on=tuple(dependencies),
    )


def change(path, content="safe code"):
    return ProposedFileChange(
        path=path,
        operation="modify",
        content_sha256=hashlib.sha256(content.encode()).hexdigest(),
        content_bytes=len(content.encode()),
    )


def test_task_graph_builds_deterministic_parallel_layers():
    tasks = (
        task("architecture", "architect"),
        task(
            "tests",
            "test_engineer",
            paths=("tests/test_product_example.py",),
            dependencies=("architecture",),
        ),
        task(
            "implementation",
            "implementer",
            paths=("src/ai_company/*.py",),
            dependencies=("architecture",),
        ),
        task("review", "reviewer", dependencies=("tests", "implementation")),
    )

    assert topological_layers(tasks) == (
        ("architecture",),
        ("implementation", "tests"),
        ("review",),
    )


def test_task_graph_rejects_cycles_and_missing_dependencies():
    with pytest.raises(DevelopmentContractError, match="cycle"):
        topological_layers(
            (
                task("alpha", "architect", dependencies=("beta",)),
                task("beta", "architect", dependencies=("alpha",)),
            )
        )
    with pytest.raises(DevelopmentContractError, match="unknown dependencies"):
        topological_layers((task("alpha", "architect", dependencies=("missing",)),))


def test_read_only_roles_cannot_receive_write_allowlists():
    with pytest.raises(DevelopmentContractError, match="Read-only"):
        task("review", "reviewer", paths=("src/ai_company/*.py",))


def test_test_engineer_can_only_receive_tests_path_allowlist():
    with pytest.raises(DevelopmentContractError, match="tests/"):
        task("test", "test_engineer", paths=("src/ai_company/*.py",))


def test_patch_must_match_exact_task_allowlist():
    implementer = task("impl", "implementer", paths=("src/ai_company/features/*.py",))
    validate_patch_manifest(implementer, (change("src/ai_company/features/adapter.py"),))
    with pytest.raises(DevelopmentContractError, match="outside the task allowlist"):
        validate_patch_manifest(implementer, (change("src/ai_company/other.py"),))


def test_patch_manifest_rejects_case_colliding_paths():
    implementer = task("impl", "implementer", paths=("src/ai_company/*/*.py",))
    changes = (
        change("src/ai_company/Features/Adapter.py"),
        change("src/ai_company/features/adapter.py"),
    )
    with pytest.raises(DevelopmentContractError, match="case-colliding"):
        validate_patch_manifest(implementer, changes)


def test_patch_cannot_modify_secrets_workflows_or_escape_repository():
    implementer = task("impl", "implementer", paths=("src/ai_company/features/**/*.py",))
    forbidden = (
        ".env",
        ".env.production",
        ".github/workflows/ci.yml",
        "../outside.py",
        "/tmp/x.py",
        "src/keys.pem",
    )
    for path in forbidden:
        with pytest.raises(DevelopmentContractError):
            validate_patch_manifest(implementer, (change(path),))


def test_development_v1_rejects_delete_operations_and_oversized_files():
    with pytest.raises(DevelopmentContractError, match="Only create and modify"):
        ProposedFileChange("src/module.py", "delete", "0" * 64, 10)
    with pytest.raises(DevelopmentContractError, match="1 MB"):
        ProposedFileChange("src/module.py", "modify", "0" * 64, 1_000_001)


def test_single_star_path_allowlist_does_not_cross_directory_boundaries():
    implementer = task("impl", "implementer", paths=("src/ai_company/*.py",))
    assert implementer.permits_path("src/ai_company/module.py")
    assert not implementer.permits_path("src/ai_company/private/module.py")


def test_double_star_path_allowlist_can_cover_nested_directories():
    implementer = task("impl", "implementer", paths=("src/ai_company/**/*.py",))
    assert implementer.permits_path("src/ai_company/feature/module.py")


def test_nested_env_and_hidden_git_paths_are_blocked():
    implementer = task("impl", "implementer", paths=("src/ai_company/features/**/*.py",))
    for path in ("config/.env", "config/.env.production", "src/.git/config"):
        with pytest.raises(DevelopmentContractError):
            validate_patch_manifest(implementer, (change(path),))


def test_task_contract_rejects_malformed_collection_types():
    with pytest.raises(DevelopmentContractError, match="tuple"):
        DevelopmentTask(
            task_id="bad_task",
            role="architect",
            objective="Review architecture.",
            acceptance_criteria="not a tuple",
        )


def test_task_contract_rejects_unhashable_and_wrong_typed_fields():
    base = {
        "task_id": "bad_task",
        "role": "architect",
        "objective": "Review architecture.",
        "acceptance_criteria": ("Review the supplied architecture.",),
    }
    for overrides in (
        {"role": []},
        {"allowed_paths": ([],)},
        {"depends_on": ([],)},
    ):
        with pytest.raises(DevelopmentContractError):
            DevelopmentTask(**{**base, **overrides})

    with pytest.raises(DevelopmentContractError, match="only validated"):
        topological_layers(("not a DevelopmentTask",))

    with pytest.raises(DevelopmentContractError, match="validated DevelopmentTask"):
        validate_patch_manifest(object(), (change("src/feature.py"),))

    with pytest.raises(DevelopmentContractError, match="Only create and modify"):
        ProposedFileChange("src/module.py", [], "0" * 64, 12)


def test_dependency_and_repository_control_files_are_owner_managed():
    implementer = task("impl", "implementer", paths=("src/ai_company/features/**/*.py",))
    forbidden = (
        "pyproject.toml",
        "products/tool/pyproject.toml",
        "requirements-prod.txt",
        "uv.lock",
        ".gitignore",
        "Dockerfile",
    )
    for path in forbidden:
        with pytest.raises(DevelopmentContractError):
            validate_patch_manifest(implementer, (change(path),))


def test_task_plan_and_patch_manifest_have_hard_size_limits():
    with pytest.raises(DevelopmentContractError, match="at most 100 tasks"):
        topological_layers(tuple(task(f"task_{i}", "architect") for i in range(101)))

    implementer = task("impl", "implementer", paths=("src/ai_company/features/**/*.py",))
    changes = tuple(
        ProposedFileChange(
            path=f"src/module_{i}.py",
            operation="modify",
            content_sha256=hashlib.sha256(str(i).encode()).hexdigest(),
            content_bytes=100_001,
        )
        for i in range(50)
    )
    with pytest.raises(DevelopmentContractError, match="5 MB"):
        validate_patch_manifest(implementer, changes)



def test_repository_wide_and_top_level_recursive_write_scopes_are_rejected():
    for pattern in ("**", "src/**", "tests/**", "src/**/*.py", "README.md"):
        with pytest.raises(DevelopmentContractError):
            task("broad", "implementer", paths=(pattern,))


def test_control_plane_and_security_regression_files_are_owner_managed():
    implementer = task(
        "impl",
        "implementer",
        paths=("src/ai_company/**/*.py",),
    )
    for path in (
        "src/ai_company/config.py",
        "src/ai_company/providers.py",
        "src/ai_company/approvals.py",
        "src/ai_company/privacy.py",
        "src/ai_company/llm/spend.py",
        "src/ai_company/llm/spend_ledger.py",
        "src/ai_company/llm/data_sharing.py",
        "src/ai_company/development/contracts.py",
        "src/ai_company/development/orchestrator.py",
        "src/ai_company/worker.py",
        "tests/test_config_security.py",
        "tests/test_provider_data_privacy.py",
    ):
        with pytest.raises(DevelopmentContractError):
            validate_patch_manifest(implementer, (change(path),))


def test_terminal_recursive_scope_matches_nested_descendants():
    implementer = task("impl", "implementer", paths=("src/ai_company/features/**",))
    assert implementer.permits_path("src/ai_company/features/provider.py")
    assert implementer.permits_path("src/ai_company/features/native/module.py")
    assert not implementer.permits_path("src/ai_company/other/contracts.py")


def test_agent_write_scopes_cannot_target_model_or_development_control_directories():
    for pattern in (
        "src/ai_company/llm/*.py",
        "src/ai_company/development/**/*.py",
    ):
        with pytest.raises(DevelopmentContractError, match="owner review|reserved"):
            task("unsafe", "implementer", paths=(pattern,))


def test_agents_cannot_receive_write_scopes_inside_owner_managed_packages():
    for pattern in (
        "src/ai_company/llm/*.py",
        "src/ai_company/llm/**/*.py",
        "src/ai_company/llm/**",
        "src/ai_company/development/*.py",
        "src/ai_company/development/**/*.py",
    ):
        with pytest.raises(DevelopmentContractError, match="owner review"):
            task("protected_scope", "implementer", paths=(pattern,))


def test_feature_write_scopes_remain_available_without_crossing_into_control_plane():
    implementer = task(
        "feature",
        "implementer",
        paths=("src/ai_company/features/**/*.py",),
    )
    assert implementer.permits_path("src/ai_company/features/exporter.py")
    assert implementer.permits_path("src/ai_company/features/csv/validator.py")
    with pytest.raises(DevelopmentContractError, match="owner review"):
        implementer.permits_path("src/ai_company/llm/spend.py")
    with pytest.raises(DevelopmentContractError, match="owner review"):
        implementer.permits_path("src/ai_company/development/contracts.py")


def test_agent_managed_roles_cannot_modify_provider_or_development_security_tests():
    test_engineer = task("test_engineer_task", "test_engineer", paths=("tests/unit/**/*.py",))
    protected = (
        "tests/test_development_contracts.py",
        "tests/test_development_factory.py",
        "tests/test_development_orchestrator.py",
        "tests/test_development_preview_api.py",
        "tests/test_provider_spend_guard.py",
        "tests/test_provider_spend_ledger.py",
        "tests/test_provider_spend_admin_api.py",
        "tests/test_provider_data_sharing.py",
        "tests/test_provider_data_sharing_admin_api.py",
        "tests/test_openai_responses_provider.py",
        "tests/test_provider_data_privacy.py",
        "tests/test_api_security.py",
        "tests/test_approvals.py",
        "tests/test_governance.py",
        "tests/test_live_mode_readiness.py",
        "tests/test_worker_service.py",
    )
    for path in protected:
        with pytest.raises(DevelopmentContractError, match="owner review"):
            validate_patch_manifest(test_engineer, (change(path),))


def test_persistence_and_autonomy_control_modules_are_owner_managed():
    implementer = task(
        "impl_control_files",
        "implementer",
        paths=("src/ai_company/*.py",),
    )
    for path in (
        "src/ai_company/autonomy.py",
        "src/ai_company/claim_ledger.py",
        "src/ai_company/claim_review.py",
        "src/ai_company/council_queue.py",
        "src/ai_company/database.py",
        "src/ai_company/database_backup.py",
        "src/ai_company/evidence_context.py",
        "src/ai_company/research_report.py",
        "src/ai_company/source_evidence.py",
        "src/ai_company/storage.py",
        "src/ai_company/structured_outputs.py",
    ):
        with pytest.raises(DevelopmentContractError, match="security/control-plane|owner review"):
            validate_patch_manifest(implementer, (change(path),))



def test_portable_paths_reject_unicode_aliases_control_chars_and_windows_devices():
    implementer = task("portable_paths", "implementer", paths=("src/features/*.py",))
    forbidden = (
        "src/features/bad" + chr(10) + "name.py",
        "src/features/bad" + chr(127) + "name.py",
        "src/features/trailing-dot.py.",
        "src/features/trailing-space.py ",
        "src/features/CON.py",
        "src/features/com1.log",
        "src/features/name:stream.py",
        "src" + chr(92) + "features" + chr(92) + "bad.py",
        unicodedata.normalize("NFD", "src/features/café.py"),
    )
    for path in forbidden:
        with pytest.raises(DevelopmentContractError):
            validate_patch_manifest(implementer, (change(path),))


def test_portable_paths_accept_nfc_names_and_non_reserved_device_prefixes():
    implementer = task("portable_ok", "implementer", paths=("src/features/*.py",))
    validate_patch_manifest(
        implementer,
        (change("src/features/café.py"), change("src/features/com10.py")),
    )


def test_agents_cannot_modify_newer_runtime_security_and_provenance_modules():
    implementer = task(
        "protected_runtime",
        "implementer",
        paths=("src/ai_company/**/*.py",),
    )
    protected = (
        "src/ai_company/agent_credentials.py",
        "src/ai_company/agent_artifact_writer.py",
        "src/ai_company/agent_runtime_client.py",
        "src/ai_company/semantic_acceptance_assessor.py",
        "src/ai_company/validation_evidence_verifier.py",
        "src/ai_company/workspace_reader.py",
        "src/ai_company/bounded_git.py",
    )
    for path in protected:
        with pytest.raises(DevelopmentContractError, match="owner review"):
            validate_patch_manifest(implementer, (change(path),))


def test_writable_roles_require_an_explicit_allowlist():
    for role in ("implementer", "test_engineer"):
        with pytest.raises(DevelopmentContractError, match="explicit path allowlist"):
            task("missing_scope", role)


def test_patch_manifest_rejects_file_directory_prefix_collisions():
    implementer = task("prefix_collision", "implementer", paths=("src/features/**",))
    changes = (
        change("src/features/module.py"),
        change("src/features/module.py/child.py"),
    )
    with pytest.raises(DevelopmentContractError, match="parent directory"):
        validate_patch_manifest(implementer, changes)


def test_owner_directives_and_operating_checkpoints_are_not_agent_writable():
    protected = (
        "docs/PROJECT_CHARTER.md",
        "docs/PROJECT_STATE.md",
        "docs/CONTINUITY_PROTOCOL.md",
        "docs/DEPLOYMENT_DIRECTIVE_USER_VERBATIM_2026-12-02.md",
    )
    implementer = task(
        "owner_docs",
        "implementer",
        paths=protected,
    )
    protected = (
        "docs/PROJECT_CHARTER.md",
        "docs/PROJECT_STATE.md",
        "docs/CONTINUITY_PROTOCOL.md",
        "docs/DEPLOYMENT_DIRECTIVE_USER_VERBATIM_2026-12-02.md",
    )
    for path in protected:
        with pytest.raises(DevelopmentContractError, match="owner review"):
            validate_patch_manifest(implementer, (change(path),))


def test_database_runtime_state_and_private_key_files_are_not_agent_writable():
    implementer = task(
        "private_files",
        "implementer",
        paths=("src/app/*.py",),
    )
    forbidden = (
        "src/app/private.sqlite3",
        "src/app/private.sqlite3-wal",
        "src/app/local.db",
        "src/app/backup.py.bak",
        "src/app/id_ed25519",
        "src/app/service-account.json",
    )
    for path in forbidden:
        with pytest.raises(DevelopmentContractError):
            validate_patch_manifest(implementer, (change(path),))


def test_nested_dependency_build_container_and_secret_material_files_are_owner_managed():
    implementer = task(
        "nested_control",
        "implementer",
        paths=("products/tool/**/*",),
    )
    forbidden = (
        "products/tool/requirements-prod.txt",
        "products/tool/constraints-ci.txt",
        "products/tool/requirements.lock",
        "products/tool/Dockerfile.production",
        "products/tool/docker-compose.yml",
        "products/tool/.gitattributes",
        "products/tool/.pre-commit-config.yaml",
        "products/tool/secrets.yml",
        "products/tool/credentials.yaml",
        "products/tool/state.db-wal",
        "products/tool/service.log",
    )
    for path in forbidden:
        with pytest.raises(DevelopmentContractError):
            validate_patch_manifest(implementer, (change(path),))
