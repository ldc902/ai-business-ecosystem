from __future__ import annotations

import sqlite3

import pytest

from ai_company.portfolio_registry import (
    PortfolioConflict,
    PortfolioError,
    PortfolioNotFound,
    PortfolioRegistry,
)


def make_registry(tmp_path):
    return PortfolioRegistry(str(tmp_path / "portfolio.sqlite3"))


def register_product(registry, *, blockers=None, status="development"):
    return registry.register_product(
        product_id="csv_schema_guard",
        name="CSV Schema Guard",
        description="Detect recurring CSV export schema drift locally.",
        repository_url="https://github.com/example/ai-business-ecosystem",
        branch="main",
        lifecycle_status=status,
        platforms=["windows", "macos", "linux"],
        release_blockers=blockers or [],
        base_sha="de985523603b54c7a47bea64ee977550558ed422",
        head_sha="b89d7702d79a8d066581e72b67483c7e21ea3fb1",
    )


def create_work_item(registry):
    register_product(registry)
    return registry.create_work_item(
        product_id="csv_schema_guard",
        objective="Prepare the first customer pilot validation and handoff package.",
        acceptance_criteria=[
            "Verify the exact released package and its SHA-256.",
            "Document supported operating systems and scheduled-runner limits.",
            "Keep customer files local and exclude confidential data.",
        ],
        path_allowlist=["docs", "products/csv-schema-guard"],
        priority=95,
        idempotency_key="first-sale-csv-schema-guard-v1",
    )


def test_product_registration_is_durable_and_idempotent(tmp_path):
    registry = make_registry(tmp_path)
    created = register_product(registry)

    reopened = PortfolioRegistry(str(tmp_path / "portfolio.sqlite3"))
    assert reopened.get_product("csv_schema_guard") == created
    assert reopened.list_products() == [created]
    assert len(reopened.list_events(entity_type="product", entity_id="csv_schema_guard")) == 1

    # Identical registration is a safe retry and does not append a duplicate event.
    assert reopened.register_product(
        product_id="csv_schema_guard",
        name="CSV Schema Guard",
        description="Detect recurring CSV export schema drift locally.",
        repository_url="https://github.com/example/ai-business-ecosystem",
        branch="main",
        lifecycle_status="development",
        platforms=["windows", "macos", "linux"],
        release_blockers=[],
        base_sha="de985523603b54c7a47bea64ee977550558ed422",
        head_sha="b89d7702d79a8d066581e72b67483c7e21ea3fb1",
    ) == created
    assert len(reopened.list_events(entity_type="product", entity_id="csv_schema_guard")) == 1


def test_product_duplicate_with_different_data_conflicts(tmp_path):
    registry = make_registry(tmp_path)
    register_product(registry)

    with pytest.raises(PortfolioConflict):
        registry.register_product(
            product_id="csv_schema_guard",
            name="Different name",
            description="A different record with the same identity.",
            repository_url="https://github.com/example/ai-business-ecosystem",
            branch="main",
            lifecycle_status="development",
        )


@pytest.mark.parametrize(
    "url",
    [
        "http://github.com/example/repo",
        "https://user:secret@github.com/example/repo",
        "https://github.com/example/repo?token=secret",
        "https://github.com/example/repo#fragment",
    ],
)
def test_product_rejects_unsafe_repository_urls(tmp_path, url):
    registry = make_registry(tmp_path)
    with pytest.raises(PortfolioError):
        registry.register_product(
            product_id="csv_schema_guard",
            name="CSV Schema Guard",
            description="Detect recurring CSV export schema drift locally.",
            repository_url=url,
            branch="main",
            lifecycle_status="development",
        )


def test_work_item_requires_an_explicit_repository_path_allowlist(tmp_path):
    registry = make_registry(tmp_path)
    register_product(registry)
    with pytest.raises(PortfolioError, match="at least one explicit repository path"):
        registry.create_work_item(
            product_id="csv_schema_guard",
            objective="Create a task with no declared file scope.",
            acceptance_criteria=["A worker must have an explicit repository path boundary."],
            path_allowlist=[],
            idempotency_key="missing-path-allowlist",
        )


def test_work_item_idempotency_and_append_only_transitions(tmp_path):
    registry = make_registry(tmp_path)
    item = create_work_item(registry)
    assert item["status"] == "backlog"

    reopened = PortfolioRegistry(str(tmp_path / "portfolio.sqlite3"))
    assert reopened.get_work_item(item["work_item_id"]) == item
    assert reopened.create_work_item(
        product_id="csv_schema_guard",
        objective="Prepare the first customer pilot validation and handoff package.",
        acceptance_criteria=[
            "Verify the exact released package and its SHA-256.",
            "Document supported operating systems and scheduled-runner limits.",
            "Keep customer files local and exclude confidential data.",
        ],
        path_allowlist=["docs", "products/csv-schema-guard"],
        priority=95,
        idempotency_key="first-sale-csv-schema-guard-v1",
    ) == item

    for status, reason in [
        ("queued", "Ready for the bounded backlog worker."),
        ("planning", "Agent planning can begin after authorization."),
        ("proposal_ready", "Proposal contract is complete."),
        ("owner_review", "Validation is not enabled; owner review required."),
    ]:
        item = reopened.transition_work_item(
            item["work_item_id"],
            new_status=status,
            actor="owner",
            reason=reason,
        )
        assert item["status"] == status

    events = reopened.list_events(entity_type="work_item", entity_id=item["work_item_id"])
    assert [event["event_type"] for event in reversed(events)] == [
        "created", "status_changed", "status_changed", "status_changed", "status_changed"
    ]
    assert [event["details"].get("to") for event in reversed(events)][1:] == [
        "queued", "planning", "proposal_ready", "owner_review"
    ]


def test_work_item_idempotency_conflict_is_rejected(tmp_path):
    registry = make_registry(tmp_path)
    create_work_item(registry)
    with pytest.raises(PortfolioConflict):
        registry.create_work_item(
            product_id="csv_schema_guard",
            objective="A different task sharing the same idempotency key.",
            acceptance_criteria=["This must not be silently accepted."],
            path_allowlist=["docs"],
            priority=50,
            idempotency_key="first-sale-csv-schema-guard-v1",
        )


def test_invalid_transition_does_not_change_state_or_add_event(tmp_path):
    registry = make_registry(tmp_path)
    item = create_work_item(registry)
    before = registry.list_events(entity_type="work_item", entity_id=item["work_item_id"])

    with pytest.raises(PortfolioError):
        registry.transition_work_item(
            item["work_item_id"],
            new_status="accepted",
            actor="owner",
            reason="Cannot skip required review stages.",
        )

    assert registry.get_work_item(item["work_item_id"])["status"] == "backlog"
    assert registry.list_events(entity_type="work_item", entity_id=item["work_item_id"]) == before


def test_unknown_product_and_item_are_not_created(tmp_path):
    registry = make_registry(tmp_path)
    with pytest.raises(PortfolioNotFound):
        registry.create_work_item(
            product_id="missing_product",
            objective="This task must refer to a registered product.",
            acceptance_criteria=["No row is inserted."],
            path_allowlist=["docs"],
            idempotency_key="unknown-product-task",
        )
    with pytest.raises(PortfolioNotFound):
        registry.transition_work_item(
            "00000000-0000-4000-8000-000000000001",
            new_status="queued",
            actor="owner",
            reason="Item does not exist.",
        )


@pytest.mark.parametrize(
    "paths",
    [
        ["../escape.py"],
        ["/absolute/path.py"],
        ["src\\private.py"],
        ["src/../private.py"],
    ],
)
def test_work_item_rejects_unsafe_path_allowlists(tmp_path, paths):
    registry = make_registry(tmp_path)
    register_product(registry)
    with pytest.raises(PortfolioError):
        registry.create_work_item(
            product_id="csv_schema_guard",
            objective="Reject unsafe repository path declarations.",
            acceptance_criteria=["All paths are relative and traversal-free."],
            path_allowlist=paths,
            idempotency_key="unsafe-path-" + str(len(paths[0])),
        )


def test_product_lifecycle_transition_is_audited_and_persistent(tmp_path):
    registry = make_registry(tmp_path)
    register_product(registry)

    validated = registry.transition_product(
        "csv_schema_guard",
        new_status="validation",
        actor="owner",
        reason="Enter the validation stage.",
    )
    assert validated["lifecycle_status"] == "validation"
    pilot_ready = registry.transition_product(
        "csv_schema_guard",
        new_status="pilot_ready",
        actor="owner",
        reason="Validation is complete and the blocker-free record is ready for a pilot.",
    )
    assert pilot_ready["lifecycle_status"] == "pilot_ready"
    updated = registry.transition_product(
        "csv_schema_guard",
        new_status="live",
        actor="owner",
        reason="The owner approved the reviewed product for live operation.",
    )
    assert updated["lifecycle_status"] == "live"

    reopened = PortfolioRegistry(str(tmp_path / "portfolio.sqlite3"))
    assert reopened.get_product("csv_schema_guard")["lifecycle_status"] == "live"
    events = reopened.list_events(entity_type="product", entity_id="csv_schema_guard")
    assert [event["event_type"] for event in reversed(events)] == [
        "created", "lifecycle_changed", "lifecycle_changed", "lifecycle_changed"
    ]
    assert [event["details"]["to"] for event in list(reversed(events))[1:]] == [
        "validation", "pilot_ready", "live"
    ]


def test_unresolved_release_blockers_prevent_pilot_ready_and_live_states(tmp_path):
    import sqlite3

    registry = make_registry(tmp_path)
    register_product(registry, blockers=["Owner review and listing are not complete."])
    registry.transition_product(
        "csv_schema_guard",
        new_status="validation",
        actor="owner",
        reason="Begin the validation stage before testing release blockers.",
    )

    before = registry.list_events(entity_type="product", entity_id="csv_schema_guard")
    with pytest.raises(PortfolioError, match="unresolved release blockers"):
        registry.transition_product(
            "csv_schema_guard",
            new_status="pilot_ready",
            actor="owner",
            reason="The product still has an unresolved release blocker.",
        )

    # Simulate a legacy or manually altered pilot-ready row so the final live gate
    # is tested independently of the lifecycle transition graph.
    with sqlite3.connect(registry.database_path) as connection:
        connection.execute(
            "UPDATE portfolio_products SET lifecycle_status='pilot_ready' WHERE product_id=?",
            ("csv_schema_guard",),
        )
    with pytest.raises(PortfolioError, match="unresolved release blockers"):
        registry.transition_product(
            "csv_schema_guard",
            new_status="live",
            actor="owner",
            reason="The product still has an unresolved release blocker.",
        )

    assert registry.get_product("csv_schema_guard")["lifecycle_status"] == "pilot_ready"
    assert registry.list_events(entity_type="product", entity_id="csv_schema_guard") == before


def test_portfolio_event_order_is_stable_when_timestamps_tie(tmp_path, monkeypatch):
    from ai_company import portfolio_registry as portfolio_module

    monkeypatch.setattr(
        portfolio_module,
        "_now",
        lambda: "2026-12-02T00:00:00.000000+00:00",
    )
    registry = make_registry(tmp_path)
    register_product(registry)
    registry.transition_product(
        "csv_schema_guard",
        new_status="validation",
        actor="owner",
        reason="Record the validation transition at the fixed timestamp.",
    )
    registry.transition_product(
        "csv_schema_guard",
        new_status="development",
        actor="owner",
        reason="Record the development return at the same fixed timestamp.",
    )

    events = registry.list_events(entity_type="product", entity_id="csv_schema_guard")
    assert [event["event_type"] for event in reversed(events)] == [
        "created", "lifecycle_changed", "lifecycle_changed"
    ]
    assert [event["details"].get("to") for event in reversed(events)][1:] == [
        "validation", "development"
    ]


def test_portfolio_event_history_is_append_only_at_the_database_boundary(tmp_path):
    registry = make_registry(tmp_path)
    register_product(registry)
    event = registry.list_events(entity_type="product", entity_id="csv_schema_guard")[0]

    import sqlite3

    with sqlite3.connect(registry.database_path) as connection:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            connection.execute(
                "UPDATE portfolio_events SET actor='rewritten' WHERE event_id=?",
                (event["event_id"],),
            )
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            connection.execute(
                "DELETE FROM portfolio_events WHERE event_id=?",
                (event["event_id"],),
            )


def test_invalid_product_transition_is_rejected_without_mutation(tmp_path):
    registry = make_registry(tmp_path)
    register_product(registry)
    before = registry.list_events(entity_type="product", entity_id="csv_schema_guard")

    with pytest.raises(PortfolioError):
        registry.transition_product(
            "csv_schema_guard",
            new_status="live",
            actor="owner",
            reason="Cannot skip the validation and pilot-ready stages.",
        )

    assert registry.get_product("csv_schema_guard")["lifecycle_status"] == "development"
    assert registry.list_events(entity_type="product", entity_id="csv_schema_guard") == before


def test_owner_can_update_release_blockers_before_product_readiness(tmp_path):
    registry = make_registry(tmp_path)
    register_product(registry, blockers=["Owner review remains incomplete."])

    cleared = registry.update_release_blockers(
        "csv_schema_guard",
        release_blockers=[],
        actor="owner",
        reason="The owner reviewed and resolved the outstanding release item.",
    )
    assert cleared["release_blockers"] == []
    events = registry.list_events(entity_type="product", entity_id="csv_schema_guard")
    assert events[0]["event_type"] == "release_blockers_changed"
    assert events[0]["details"]["from"] == ["Owner review remains incomplete."]
    assert events[0]["details"]["to"] == []
    assert events[0]["details"]["owner_asserted_resolution"] is True

    registry.transition_product(
        "csv_schema_guard",
        new_status="validation",
        actor="owner",
        reason="Begin the validated product promotion sequence.",
    )
    registry.transition_product(
        "csv_schema_guard",
        new_status="pilot_ready",
        actor="owner",
        reason="All release blockers have been resolved.",
    )
    live = registry.transition_product(
        "csv_schema_guard",
        new_status="live",
        actor="owner",
        reason="The owner has approved live operation.",
    )
    assert live["lifecycle_status"] == "live"


def test_new_release_blockers_cannot_be_added_to_pilot_ready_product(tmp_path):
    registry = make_registry(tmp_path)
    register_product(registry)
    registry.transition_product(
        "csv_schema_guard",
        new_status="validation",
        actor="owner",
        reason="Begin product validation.",
    )
    registry.transition_product(
        "csv_schema_guard",
        new_status="pilot_ready",
        actor="owner",
        reason="A blocker-free product is ready for a pilot.",
    )
    with pytest.raises(PortfolioError, match="cannot be assigned unresolved"):
        registry.update_release_blockers(
            "csv_schema_guard",
            release_blockers=["New unresolved launch blocker."],
            actor="owner",
            reason="Attempt to reopen release blockers after pilot readiness.",
        )



@pytest.mark.parametrize("initial_status", ["validation", "pilot_ready", "live", "paused", "retired"])
def test_new_product_must_enter_through_discovery_or_development(tmp_path, initial_status):
    registry = make_registry(tmp_path)
    with pytest.raises(PortfolioError, match="begin in discovery or development"):
        registry.register_product(
            product_id="csv_schema_guard",
            name="CSV Schema Guard",
            description="Detect recurring CSV export schema drift locally.",
            repository_url="https://github.com/example/ai-business-ecosystem",
            branch="main",
            lifecycle_status=initial_status,
        )



OWNER_ID = "test-owner-operator"
RUN_ID = "5f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
ADJUDICATION_ID = "4f7c3f29-3aa3-4bba-9b0f-c1b5de3a3f82"
CONTRACT_SHA = "a" * 64
ARTIFACT_SHA = "b" * 64


def make_owner_review_registry(
    tmp_path,
    *,
    verdict="supports_all_criteria",
    artifact_verified=True,
    run_status="awaiting_review",
    owner_id=OWNER_ID,
    work_item_id=None,
):
    database = tmp_path / "portfolio-adjudication.sqlite3"
    with sqlite3.connect(database) as conn:
        conn.execute(
            """
            CREATE TABLE agent_runs (
                run_id TEXT PRIMARY KEY,
                work_item_id TEXT NOT NULL,
                status TEXT NOT NULL,
                task_contract_sha256 TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE owner_run_adjudications (
                adjudication_id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL,
                task_contract_sha256 TEXT NOT NULL,
                owner_id TEXT NOT NULL,
                verdict TEXT NOT NULL,
                artifact_bytes_verified INTEGER NOT NULL,
                artifact_sha256 TEXT
            )
            """
        )

    registry = PortfolioRegistry(str(database))
    create_work_item(registry)
    item = registry.list_work_items()[0]
    for status in ("queued", "planning", "proposal_ready", "owner_review"):
        item = registry.transition_work_item(
            item["work_item_id"],
            new_status=status,
            actor=OWNER_ID,
            reason=f"Move work item into {status} through the normal audited lifecycle.",
        )

    with sqlite3.connect(database) as conn:
        conn.execute(
            "INSERT INTO agent_runs VALUES (?, ?, ?, ?)",
            (RUN_ID, item["work_item_id"], run_status, CONTRACT_SHA),
        )
        conn.execute(
            "INSERT INTO owner_run_adjudications VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                ADJUDICATION_ID,
                RUN_ID,
                CONTRACT_SHA,
                owner_id,
                verdict,
                int(artifact_verified),
                ARTIFACT_SHA if artifact_verified else None,
            ),
        )
    return registry, item


def _apply_owner_decision(registry, item, *, new_status="accepted", **overrides):
    values = {
        "adjudication_id": ADJUDICATION_ID,
        "new_status": new_status,
        "owner_id": OWNER_ID,
        "reason": "The owner decision is source-bound and was reviewed against verified evidence.",
        "idempotency_key": "owner-adjudication-transition-v1",
    }
    values.update(overrides)
    return registry.transition_work_item_from_adjudication(item["work_item_id"], **values)


def test_owner_adjudication_atomically_accepts_matching_owner_review_work_item(tmp_path):
    registry, item = make_owner_review_registry(tmp_path)

    updated, created, transition_id = _apply_owner_decision(registry, item)

    assert created is True
    assert updated["status"] == "accepted"
    assert registry.get_work_item(item["work_item_id"])["status"] == "accepted"
    assert len(registry.list_events(entity_type="work_item", entity_id=item["work_item_id"])) == 6
    event = registry.list_events(entity_type="work_item", entity_id=item["work_item_id"])[0]
    assert event["event_type"] == "owner_adjudication_applied"
    assert event["actor"] == OWNER_ID
    assert event["details"]["adjudication_id"] == ADJUDICATION_ID
    assert event["details"]["run_id"] == RUN_ID
    assert event["details"]["artifact_sha256"] == ARTIFACT_SHA
    assert event["details"]["transition_id"] == transition_id
    with sqlite3.connect(registry.database_path) as conn:
        run_status = conn.execute("SELECT status FROM agent_runs WHERE run_id=?", (RUN_ID,)).fetchone()[0]
    assert run_status == "awaiting_review"


def test_owner_adjudication_transition_idempotent_replay_returns_original_receipt(tmp_path):
    registry, item = make_owner_review_registry(tmp_path)

    first_item, created, transition_id = _apply_owner_decision(registry, item)
    replay_item, replay_created, replay_transition_id = _apply_owner_decision(registry, item)

    assert created is True
    assert replay_created is False
    assert replay_transition_id == transition_id
    assert first_item == replay_item
    assert first_item["status"] == "accepted"
    assert len(registry.list_events(entity_type="work_item", entity_id=item["work_item_id"])) == 6


@pytest.mark.parametrize(
    ("verdict", "artifact_verified", "new_status"),
    [
        ("changes_requested", True, "rejected"),
        ("rejected", True, "rejected"),
        ("insufficient_evidence", False, "blocked"),
        ("requires_domain_expert", False, "blocked"),
    ],
)
def test_owner_verdict_maps_to_only_its_allowed_work_item_state(
    tmp_path, verdict, artifact_verified, new_status
):
    registry, item = make_owner_review_registry(
        tmp_path,
        verdict=verdict,
        artifact_verified=artifact_verified,
    )

    updated, created, _ = _apply_owner_decision(registry, item, new_status=new_status)

    assert created is True
    assert updated["status"] == new_status


def test_owner_adjudication_rejects_verdict_status_mismatch(tmp_path):
    registry, item = make_owner_review_registry(tmp_path, verdict="insufficient_evidence", artifact_verified=False)

    with pytest.raises(PortfolioError, match="does not match the immutable owner verdict"):
        _apply_owner_decision(registry, item, new_status="accepted")

    assert registry.get_work_item(item["work_item_id"])["status"] == "owner_review"


@pytest.mark.parametrize("new_status", ["accepted", "rejected", "blocked"])
def test_generic_owner_review_transition_cannot_bypass_adjudication(tmp_path, new_status):
    registry, item = make_owner_review_registry(tmp_path)

    with pytest.raises(PortfolioError, match="require a matching source-bound owner adjudication"):
        registry.transition_work_item(
            item["work_item_id"],
            new_status=new_status,
            actor=OWNER_ID,
            reason="Generic lifecycle transition must not bypass an owner adjudication.",
        )

    assert registry.get_work_item(item["work_item_id"])["status"] == "owner_review"


def test_accepted_work_item_cannot_be_marked_done_without_completion_evidence(tmp_path):
    registry, item = make_owner_review_registry(tmp_path)
    accepted, created, _ = _apply_owner_decision(registry, item)

    assert created is True
    assert accepted["status"] == "accepted"
    with pytest.raises(PortfolioError, match="separate completion-evidence gate"):
        registry.transition_work_item(
            item["work_item_id"],
            new_status="done",
            actor=OWNER_ID,
            reason="A completion receipt has not yet been verified.",
        )
    assert registry.get_work_item(item["work_item_id"])["status"] == "accepted"


def test_owner_adjudication_transition_rejects_wrong_owner_or_stale_run(tmp_path):
    registry, item = make_owner_review_registry(tmp_path, owner_id="different-owner")
    with pytest.raises(PortfolioError, match="current owner"):
        _apply_owner_decision(registry, item)
    assert registry.get_work_item(item["work_item_id"])["status"] == "owner_review"

    stale_dir = tmp_path / "stale"
    stale_dir.mkdir()
    registry2, item2 = make_owner_review_registry(
        stale_dir,
        run_status="blocked",
    )
    with pytest.raises(PortfolioError, match="current owner, run, contract, or work item"):
        _apply_owner_decision(registry2, item2)
    assert registry2.get_work_item(item2["work_item_id"])["status"] == "owner_review"


def test_owner_adjudication_transition_requires_verified_artifact_for_accept_or_reject(tmp_path):
    registry, item = make_owner_review_registry(
        tmp_path,
        verdict="supports_all_criteria",
        artifact_verified=False,
    )

    with pytest.raises(PortfolioError, match="byte-verified artifact with a valid SHA-256 digest"):
        _apply_owner_decision(registry, item)

    assert registry.get_work_item(item["work_item_id"])["status"] == "owner_review"


def test_owner_adjudication_transition_rejects_idempotency_conflicts_and_duplicate_receipt(tmp_path):
    registry, item = make_owner_review_registry(tmp_path)
    _apply_owner_decision(registry, item)

    with pytest.raises(PortfolioConflict, match="idempotency key conflicts"):
        _apply_owner_decision(
            registry,
            item,
            reason="The repeated idempotency key now carries a different owner reason.",
        )
    with pytest.raises(PortfolioConflict, match="already been applied"):
        _apply_owner_decision(
            registry,
            item,
            reason="A second idempotency key cannot reuse the same adjudication.",
            idempotency_key="owner-adjudication-transition-v2",
        )


def test_owner_adjudication_transition_receipt_is_append_only(tmp_path):
    registry, item = make_owner_review_registry(tmp_path)
    _updated, _created, transition_id = _apply_owner_decision(registry, item)

    with sqlite3.connect(registry.database_path) as conn:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute(
                "UPDATE portfolio_owner_adjudication_transitions SET new_status='rejected' WHERE transition_id=?",
                (transition_id,),
            )
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute(
                "DELETE FROM portfolio_owner_adjudication_transitions WHERE transition_id=?",
                (transition_id,),
            )


def test_owner_adjudication_acceptance_rejects_malformed_artifact_digest(tmp_path):
    registry, item = make_owner_review_registry(tmp_path)
    with sqlite3.connect(registry.database_path) as conn:
        conn.execute(
            "UPDATE owner_run_adjudications SET artifact_sha256='not-a-sha256' WHERE adjudication_id=?",
            (ADJUDICATION_ID,),
        )

    with pytest.raises(PortfolioError, match="valid SHA-256 digest"):
        _apply_owner_decision(registry, item)

    assert registry.get_work_item(item["work_item_id"])["status"] == "owner_review"
