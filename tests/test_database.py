import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from ai_company.database import Database, DatabaseConfigurationError


def test_sqlite_database_creates_parent_directory_and_enforces_foreign_keys(tmp_path):
    database_path = tmp_path / "nested" / "runtime.sqlite3"
    database = Database.from_sqlite_path(str(database_path))
    try:
        assert database.dialect_name == "sqlite"
        assert database_path.exists() is False

        with database.connect() as connection:
            assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
            assert connection.exec_driver_sql("PRAGMA busy_timeout").scalar_one() == 10000

        with database.begin() as connection:
            connection.execute(text("CREATE TABLE parent (id INTEGER PRIMARY KEY)"))
            connection.execute(
                text(
                    "CREATE TABLE child (id INTEGER PRIMARY KEY, "
                    "parent_id INTEGER REFERENCES parent(id))"
                )
            )

        with pytest.raises(IntegrityError):
            with database.begin() as connection:
                connection.execute(
                    text("INSERT INTO child (id, parent_id) VALUES (1, 999)")
                )
    finally:
        database.dispose()


def test_database_transaction_rolls_back_when_work_fails(tmp_path):
    database = Database.from_sqlite_path(str(tmp_path / "rollback.sqlite3"))
    try:
        with database.begin() as connection:
            connection.execute(text("CREATE TABLE events (value TEXT NOT NULL)"))

        with pytest.raises(RuntimeError, match="abort"):
            with database.begin() as connection:
                connection.execute(text("INSERT INTO events (value) VALUES ('discard')"))
                raise RuntimeError("abort")

        with database.connect() as connection:
            count = connection.execute(text("SELECT COUNT(*) FROM events")).scalar_one()
        assert count == 0
    finally:
        database.dispose()


def test_in_memory_database_keeps_one_database_across_connections():
    database = Database.from_sqlite_path(":memory:")
    try:
        with database.begin() as connection:
            connection.execute(text("CREATE TABLE samples (value INTEGER)"))
            connection.execute(text("INSERT INTO samples (value) VALUES (7)"))

        with database.connect() as connection:
            value = connection.execute(text("SELECT value FROM samples")).scalar_one()
        assert value == 7
    finally:
        database.dispose()


def test_postgresql_url_selects_psycopg_without_opening_a_connection():
    database = Database.from_url("postgresql://test_user:test_password@localhost/test_db")
    try:
        assert database.dialect_name == "postgresql"
        assert database.engine.url.drivername == "postgresql+psycopg"
        rendered = database.engine.url.render_as_string(hide_password=True)
        assert "test_password" not in rendered
        assert "test_user" in rendered
    finally:
        database.dispose()


@pytest.mark.parametrize(
    "database_url",
    [
        "",
        "not-a-database-url",
        "mysql://user:secret@localhost/db",
        "postgresql+psycopg2://user:secret@localhost/db",
    ],
)
def test_database_rejects_invalid_or_unsupported_urls_without_echoing_secrets(database_url):
    with pytest.raises(DatabaseConfigurationError) as exc_info:
        Database.from_url(database_url)
    assert "secret" not in str(exc_info.value)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("pool_size", 0),
        ("pool_size", True),
        ("max_overflow", -1),
        ("max_overflow", False),
        ("pool_timeout", 0),
        ("sqlite_timeout", -1),
    ],
)
def test_database_rejects_invalid_pool_settings(tmp_path, field, value):
    kwargs = {field: value}
    with pytest.raises(DatabaseConfigurationError):
        Database.from_sqlite_path(str(tmp_path / "settings.sqlite3"), **kwargs)
