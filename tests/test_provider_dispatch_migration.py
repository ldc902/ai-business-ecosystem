from __future__ import annotations

import sqlite3

from ai_company.provider_dispatch import ProviderDispatchPolicyLedger


def test_stage61_database_migrates_in_place_and_preserves_legacy_reservations(tmp_path):
    database = str(tmp_path / "stage61-existing.sqlite3")
    reservation_id = "9d9bbac0-84da-4a4b-ae7f-f4df4c6b603c"
    with sqlite3.connect(database) as conn:
        conn.execute(
            """
            CREATE TABLE provider_dispatch_reservations (
                reservation_id TEXT PRIMARY KEY,
                idempotency_key TEXT NOT NULL UNIQUE,
                approval_budget_key TEXT NOT NULL UNIQUE,
                approval_id TEXT NOT NULL,
                budget_reservation_id TEXT,
                provider_name TEXT NOT NULL,
                model_name TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                run_id TEXT NOT NULL,
                data_classification TEXT NOT NULL,
                requested_input_tokens INTEGER NOT NULL,
                requested_output_tokens INTEGER NOT NULL,
                estimated_cost_vnd_minor INTEGER NOT NULL,
                actual_input_tokens INTEGER,
                actual_output_tokens INTEGER,
                actual_cost_vnd_minor INTEGER,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            INSERT INTO provider_dispatch_reservations(
                reservation_id, idempotency_key, approval_budget_key, approval_id,
                budget_reservation_id, provider_name, model_name, agent_id, run_id,
                data_classification, requested_input_tokens, requested_output_tokens,
                estimated_cost_vnd_minor, actual_input_tokens, actual_output_tokens,
                actual_cost_vnd_minor, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                reservation_id,
                "legacy-stage61-run",
                "legacy-stage61-budget",
                "legacy-stage61-approval",
                "legacy-budget-reservation",
                "openai",
                "legacy-model",
                "research",
                "a17d142f-d2c7-4ded-a4a5-4375be6a03ab",
                "public_business_information",
                1000,
                500,
                300,
                None,
                None,
                None,
                "uncertain",
                "2026-12-01T10:00:00+00:00",
                "2026-12-01T10:05:00+00:00",
            ),
        )

    ledger = ProviderDispatchPolicyLedger(database)

    migrated = ledger.get_reservation(reservation_id)
    assert migrated is not None
    assert migrated["status"] == "uncertain"
    assert migrated["approval_id"] == "legacy-stage61-approval"
    assert migrated["budget_reservation_id"] == "legacy-budget-reservation"
    assert migrated["provider_name"] == "openai"
    # Legacy rows have no source-binding proof and are never upgraded into eligible dispatches.
    assert migrated["correlation_id"] == ""
    assert migrated["agent_registry_version"] == 0
    assert migrated["source_branch"] == ""
    assert migrated["source_sha"] == ""
    assert migrated["task_contract_sha256"] == ""
    assert migrated["model_input_sha256"] == ""
    assert migrated["policy_version"] == 0
    assert migrated["credential_issued"] is False
    assert migrated["credential_issued_at"] is None
    assert migrated["provider_attempt_started"] is False
    assert migrated["provider_attempt_started_at"] is None
    assert migrated["provider_response_id"] is None
    assert migrated["provider_usage_input_tokens"] is None
    assert migrated["provider_usage_output_tokens"] is None
    assert migrated["provider_usage_cached_input_tokens"] is None
    assert migrated["provider_usage_cache_write_30m_tokens"] is None
    assert migrated["provider_usage_cache_write_12h_tokens"] is None
    assert migrated["pricing_schedule_id"] is None

    with sqlite3.connect(database) as conn:
        columns = {
            row[1] for row in conn.execute("PRAGMA table_info(provider_dispatch_reservations)")
        }
        assert {
            "correlation_id",
            "agent_registry_version",
            "agent_role",
            "adapter_version",
            "source_branch",
            "source_sha",
            "task_contract_sha256",
            "model_input_sha256",
            "credential_issued",
            "credential_issued_at",
            "policy_version",
            "provider_attempt_started",
            "provider_attempt_started_at",
            "provider_response_id",
            "provider_usage_input_tokens",
            "provider_usage_output_tokens",
            "provider_usage_cached_input_tokens",
            "provider_usage_cache_write_30m_tokens",
            "provider_usage_cache_write_12h_tokens",
            "pricing_schedule_id",
        }.issubset(columns)
        try:
            conn.execute(
                "UPDATE provider_dispatch_reservations SET model_input_sha256=? WHERE reservation_id=?",
                ("f" * 64, reservation_id),
            )
        except sqlite3.IntegrityError as exc:
            assert "immutable" in str(exc)
        else:
            raise AssertionError("Migrated source identity fields must be immutable.")
        try:
            conn.execute(
                """
                UPDATE provider_dispatch_reservations
                SET provider_attempt_started=1, provider_attempt_started_at=?
                WHERE reservation_id=?
                """,
                ("2026-12-02T10:00:00+00:00", reservation_id),
            )
            conn.execute(
                """
                UPDATE provider_dispatch_reservations
                SET provider_attempt_started=0, provider_attempt_started_at=NULL
                WHERE reservation_id=?
                """,
                (reservation_id,),
            )
        except sqlite3.IntegrityError as exc:
            assert "attempt marker is permanent" in str(exc)
        else:
            raise AssertionError("A committed provider attempt marker must never be reset.")
        try:
            conn.execute(
                """
                UPDATE provider_dispatch_reservations
                SET provider_response_id='resp_migration123', provider_usage_input_tokens=10,
                    provider_usage_output_tokens=5
                WHERE reservation_id=?
                """,
                (reservation_id,),
            )
            conn.execute(
                "UPDATE provider_dispatch_reservations SET provider_response_id=NULL WHERE reservation_id=?",
                (reservation_id,),
            )
        except sqlite3.IntegrityError as exc:
            assert "response receipt is immutable" in str(exc)
        else:
            raise AssertionError("A stored provider usage receipt must never be replaced.")
        try:
            conn.execute(
                """
                UPDATE provider_dispatch_reservations
                SET pricing_schedule_id='2a7ef3f6-c5cf-4d72-8c63-a1a1181e2d91'
                WHERE reservation_id=?
                """,
                (reservation_id,),
            )
            conn.execute(
                "UPDATE provider_dispatch_reservations SET pricing_schedule_id=NULL WHERE reservation_id=?",
                (reservation_id,),
            )
        except sqlite3.IntegrityError as exc:
            assert "pricing schedule binding is immutable" in str(exc)
        else:
            raise AssertionError("A migrated price schedule binding must never be replaced.")
        try:
            conn.execute(
                "UPDATE provider_dispatch_reservations SET policy_version=1 WHERE reservation_id=?",
                (reservation_id,),
            )
        except sqlite3.IntegrityError as exc:
            assert "policy version is immutable" in str(exc)
        else:
            raise AssertionError("Migrated policy version must be immutable.")
        try:
            conn.execute(
                "UPDATE provider_dispatch_reservations SET credential_issued=1, credential_issued_at=? WHERE reservation_id=?",
                ("2026-12-02T10:00:00+00:00", reservation_id),
            )
            conn.execute(
                "UPDATE provider_dispatch_reservations SET credential_issued=0, credential_issued_at=NULL WHERE reservation_id=?",
                (reservation_id,),
            )
        except sqlite3.IntegrityError as exc:
            assert "permanent" in str(exc)
        else:
            raise AssertionError("A committed credential issue marker must never be reset.")
