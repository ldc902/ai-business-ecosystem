from sqlalchemy import text

from ai_company.database import Database
from ai_company.storage import Store


def test_task_store_persists_task_lifecycle_and_audit_events(tmp_path):
    store = Store(str(tmp_path / "tasks.sqlite3"))
    try:
        task_id = store.create_task("strategy_review", {"objective": "test", "items": [1, 2]})

        running = store.get_task(task_id)
        assert running is not None
        assert running["status"] == "running"
        assert running["input"] == {"objective": "test", "items": [1, 2]}
        assert running["result"] is None

        store.finish_task(task_id, {"decision": "validate"})
        completed = store.get_task(task_id)
        assert completed is not None
        assert completed["status"] == "completed"
        assert completed["result"] == {"decision": "validate"}

        with store.database.connect() as connection:
            audit_count = connection.execute(
                text("SELECT COUNT(*) FROM audit_events WHERE task_id=:task_id"),
                {"task_id": task_id},
            ).scalar_one()
        assert audit_count == 2
    finally:
        store.close()


def test_task_store_failure_preserves_safe_error_truncation(tmp_path):
    store = Store(str(tmp_path / "failed-tasks.sqlite3"))
    try:
        task_id = store.create_task("strategy_review", {})
        store.fail_task(task_id, "x" * 2500)

        saved = store.get_task(task_id)
        assert saved is not None
        assert saved["status"] == "failed"
        assert len(saved["error_text"]) == 2000
    finally:
        store.close()


def test_injected_database_is_not_disposed_by_store_close(tmp_path):
    database = Database.from_sqlite_path(str(tmp_path / "shared.sqlite3"))
    store = Store(database)
    store.close()

    with database.connect() as connection:
        assert connection.execute(text("SELECT 1")).scalar_one() == 1

    database.dispose()
