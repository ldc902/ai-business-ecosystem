from __future__ import annotations

import hashlib
import sqlite3

import pytest

from ai_company.development.contracts import DevelopmentTask
from ai_company.development.orchestrator import ProposedChange
from ai_company.portfolio_registry import PortfolioRegistry
from ai_company.proposal_artifacts import (
    ProposalArtifactConflict,
    ProposalArtifactError,
    ProposalArtifactStore,
)


DATABASE_SOURCE_SHA = "b" * 40
OBJECTIVE = "Create a deterministic example module for artifact persistence."
CRITERIA = ("The complete UTF-8 file is stored.", "Its path and content hash are immutable.")
PATHS = ("src/app/*.py",)


def setup_artifact_context(tmp_path, *, status="planning", allow_paths=PATHS):
    database = str(tmp_path / "proposal-artifacts.sqlite3")
    registry = PortfolioRegistry(database)
    product = registry.register_product(
        product_id="artifact_product",
        name="Artifact Test Product",
        description="Synthetic product used by proposal artifact tests.",
        repository_url="https://github.com/example/artifact-product",
        branch="main",
        lifecycle_status="development",
        base_sha="a" * 40,
        head_sha=DATABASE_SOURCE_SHA,
        actor="test_operator",
    )
    work = registry.create_work_item(
        product_id=product["product_id"],
        objective=OBJECTIVE,
        acceptance_criteria=list(CRITERIA),
        path_allowlist=list(allow_paths),
        idempotency_key="proposal-artifact:work-item",
        actor="test_operator",
    )
    if status in {"queued", "planning", "proposal_ready"}:
        work = registry.transition_work_item(
            work["work_item_id"],
            new_status="queued",
            actor="test_operator",
            reason="Queue the synthetic proposal artifact test item.",
        )
    if status in {"planning", "proposal_ready"}:
        work = registry.transition_work_item(
            work["work_item_id"],
            new_status="planning",
            actor="test_operator",
            reason="Begin the synthetic proposal planning test.",
        )
    if status == "proposal_ready":
        work = registry.transition_work_item(
            work["work_item_id"],
            new_status="proposal_ready",
            actor="test_operator",
            reason="Record a prior proposal-ready state for idempotency.",
        )
    task = DevelopmentTask(
        task_id="artifact_impl",
        role="implementer",
        objective=OBJECTIVE,
        acceptance_criteria=CRITERIA,
        allowed_paths=tuple(allow_paths),
    )
    store = ProposalArtifactStore(database)
    return database, registry, product, work, task, store


def proposed_change(content="print('hello')\n", path="src/app/new.py"):
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    return ProposedChange(path=path, operation="create", content=content, content_sha256=digest)


def put(store, work, task, changes=None, **overrides):
    prompt = "Synthetic exact provider prompt for artifact test."
    arguments = {
        "work_item_id": work["work_item_id"],
        "source_branch": "main",
        "source_sha": DATABASE_SOURCE_SHA,
        "plan_id": "artifact_plan_1",
        "task": task,
        "provider": "openai",
        "model": "unit-test-model",
        "adapter_version": "1.0.0",
        "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
        "prompt_bytes": len(prompt.encode("utf-8")),
        "summary": "Create one deterministic source file.",
        "changes": (proposed_change(),) if changes is None else changes,
        "actor": "configured-owner",
        "idempotency_key": "proposal-artifact:result-1",
    }
    arguments.update(overrides)
    return store.store_proposal(**arguments)


def test_proposal_artifact_binds_exact_source_task_prompt_and_full_content(tmp_path):
    _database, _registry, _product, work, task, store = setup_artifact_context(tmp_path)
    metadata = put(store, work, task)

    assert metadata["work_item_id"] == work["work_item_id"]
    assert metadata["product_id"] == "artifact_product"
    assert metadata["source_branch"] == "main"
    assert metadata["source_sha"] == DATABASE_SOURCE_SHA
    assert metadata["task_id"] == "artifact_impl"
    assert metadata["role"] == "implementer"
    assert metadata["provider"] == "openai"
    assert metadata["model"] == "unit-test-model"
    assert metadata["prompt_bytes"] > 0
    assert metadata["artifact_sha256"]
    assert "content" not in metadata and "content_json" not in metadata
    content = store._load_content_for_validation(metadata["proposal_id"])
    assert content == [{
        "path": "src/app/new.py",
        "operation": "create",
        "content_sha256": hashlib.sha256(b"print('hello')\n").hexdigest(),
        "content_bytes": len(b"print('hello')\n"),
        "content": "print('hello')\n",
    }]
    events = store.list_events(metadata["proposal_id"])
    assert len(events) == 1
    assert events[0]["event_type"] == "proposal_stored"
    assert events[0]["actor"] == "configured-owner"
    assert events[0]["artifact_sha256"] == metadata["artifact_sha256"]


def test_proposal_store_is_idempotent_and_conflicts_on_changed_content(tmp_path):
    _database, _registry, _product, work, task, store = setup_artifact_context(tmp_path)
    first = put(store, work, task)
    duplicate = put(store, work, task)
    assert duplicate["proposal_id"] == first["proposal_id"]
    assert duplicate["artifact_sha256"] == first["artifact_sha256"]
    assert len(store.list_events(first["proposal_id"])) == 1

    with pytest.raises(ProposalArtifactConflict, match="different content"):
        put(store, work, task, changes=(proposed_change("print('changed')\n"),))


def test_proposal_store_rejects_stale_source_task_mismatch_and_invalid_live_approval(tmp_path):
    _database, _registry, _product, work, task, store = setup_artifact_context(tmp_path)
    with pytest.raises(ProposalArtifactError, match="stale"):
        put(store, work, task, source_sha="c" * 40, idempotency_key="proposal:stale")

    wrong_task = DevelopmentTask(
        task_id="artifact_impl",
        role="implementer",
        objective="A different objective.",
        acceptance_criteria=CRITERIA,
        allowed_paths=PATHS,
    )
    with pytest.raises(ProposalArtifactError, match="objective"):
        put(store, work, wrong_task, idempotency_key="proposal:wrong-task")

    with pytest.raises(ProposalArtifactError, match="approval_reference"):
        put(store, work, task, live_provider_request=True, idempotency_key="proposal:live")


def test_proposal_store_revalidates_path_manifest_and_file_directory_collisions(tmp_path):
    _database, _registry, _product, work, task, store = setup_artifact_context(
        tmp_path, allow_paths=("src/ai_company/**",)
    )
    changes = (
        proposed_change("file content", "src/ai_company/module.py"),
        proposed_change("child content", "src/ai_company/module.py/child.py"),
    )
    with pytest.raises(ProposalArtifactError, match="parent directory"):
        put(store, work, task, changes=changes, idempotency_key="proposal:path-prefix")

    with pytest.raises(ProposalArtifactError, match="hash"):
        bad = ProposedChange(
            path="src/ai_company/safe.py",
            operation="create",
            content="different content",
            content_sha256="0" * 64,
        )
        put(store, work, task, changes=(bad,), idempotency_key="proposal:bad-hash")


def test_proposal_artifacts_and_event_history_are_append_only(tmp_path):
    database, _registry, _product, work, task, store = setup_artifact_context(tmp_path)
    metadata = put(store, work, task)
    with sqlite3.connect(database) as connection:
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            connection.execute(
                "UPDATE proposal_artifacts SET summary='rewritten' WHERE proposal_id=?",
                (metadata["proposal_id"],),
            )
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            connection.execute(
                "DELETE FROM proposal_artifacts WHERE proposal_id=?",
                (metadata["proposal_id"],),
            )
        event = store.list_events(metadata["proposal_id"])[0]
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            connection.execute(
                "DELETE FROM proposal_artifact_events WHERE event_id=?",
                (event["event_id"],),
            )
    assert store.get_metadata(metadata["proposal_id"])["artifact_sha256"] == metadata["artifact_sha256"]


def test_conflicting_idempotency_and_task_fingerprint_cannot_alias_two_artifacts(tmp_path):
    _database, _registry, _product, work, task, store = setup_artifact_context(tmp_path)
    first = put(store, work, task, idempotency_key="proposal:idempotency-first")

    prompt = "A different exact prompt creates a different fingerprint."
    second = put(
        store,
        work,
        task,
        idempotency_key="proposal:idempotency-second",
        prompt_sha256=hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
        prompt_bytes=len(prompt.encode("utf-8")),
    )
    assert first["proposal_id"] != second["proposal_id"]

    with pytest.raises(ProposalArtifactConflict, match="resolve to different artifacts"):
        put(
            store,
            work,
            task,
            idempotency_key="proposal:idempotency-first",
            prompt_sha256=hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
            prompt_bytes=len(prompt.encode("utf-8")),
        )


def test_proposal_metadata_listing_never_returns_full_content(tmp_path):
    _database, _registry, _product, work, task, store = setup_artifact_context(tmp_path)
    metadata = put(store, work, task)

    listed = store.list_metadata(work_item_id=work["work_item_id"], limit=10)

    assert len(listed) == 1
    assert listed[0]["proposal_id"] == metadata["proposal_id"]
    assert listed[0]["manifest"] == metadata["manifest"]
    assert "content" not in listed[0]
    assert "content_json" not in listed[0]
    assert store.list_metadata(work_item_id="00000000-0000-4000-8000-000000000001") == []


def test_proposal_content_preview_is_bounded_and_checks_stored_hash(tmp_path):
    _database, _registry, _product, work, task, store = setup_artifact_context(tmp_path)
    payload = "A" * 4096
    metadata = put(store, work, task, changes=(proposed_change(payload),))

    preview = store.get_content_preview(metadata["proposal_id"], max_bytes=128)

    assert preview["total_content_bytes"] == 4096
    assert preview["returned_bytes"] == 128
    assert preview["truncated"] is True
    assert preview["files"][0]["preview"] == "A" * 128
    assert preview["files"][0]["preview_truncated"] is True
    assert len(preview["files"][0]["preview"].encode("utf-8")) <= 128

    with pytest.raises(ProposalArtifactError, match="max_bytes"):
        store.get_content_preview(metadata["proposal_id"], max_bytes=65_537)


def test_proposal_content_preview_fails_closed_on_content_integrity_mismatch(tmp_path):
    database, _registry, _product, work, task, store = setup_artifact_context(tmp_path)
    metadata = put(store, work, task)
    with sqlite3.connect(database) as connection:
        # Simulate out-of-band database corruption after removing the application trigger.
        connection.execute("DROP TRIGGER proposal_artifacts_no_update")
        connection.execute(
            "UPDATE proposal_artifacts SET content_json=? WHERE proposal_id=?",
            ('[{"path":"src/app/new.py","operation":"create","content_sha256":"' + "0" * 64 + '","content_bytes":13,"content":"tampered"}]', metadata["proposal_id"]),
        )

    with pytest.raises(RuntimeError, match="integrity check"):
        store.get_content_preview(metadata["proposal_id"], max_bytes=128)
