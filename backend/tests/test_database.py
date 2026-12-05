
import pytest

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.session import create_database_engine


@pytest.fixture
def test_engine(tmp_path):
    """Create an isolated temporary SQLite database."""

    database_path = tmp_path / "test_claimflow.db"

    database_url = (
        f"sqlite:///{database_path.as_posix()}"
    )

    engine = create_database_engine(database_url)

    try:
        yield engine
    finally:
        engine.dispose()


def test_database_connection(test_engine):
    with test_engine.connect() as connection:
        result = connection.execute(
            text("SELECT 1")
        ).scalar_one()

    assert result == 1


def test_sqlite_foreign_keys_enabled(test_engine):
    with test_engine.connect() as connection:
        result = connection.execute(
            text("PRAGMA foreign_keys")
        ).scalar_one()

    assert result == 1


def test_sqlite_busy_timeout(test_engine):
    with test_engine.connect() as connection:
        result = connection.execute(
            text("PRAGMA busy_timeout")
        ).scalar_one()

    assert result == 30000


def test_foreign_key_constraint_enforced(test_engine):
    with test_engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE parent ("
                "id INTEGER PRIMARY KEY)"
            )
        )

        connection.execute(
            text(
                "CREATE TABLE child ("
                "id INTEGER PRIMARY KEY, "
                "parent_id INTEGER NOT NULL, "
                "FOREIGN KEY (parent_id) "
                "REFERENCES parent(id))"
            )
        )

    with pytest.raises(IntegrityError):
        with test_engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO child "
                    "(id, parent_id) VALUES (1, 999)"
                )
            )


def test_transaction_commit(test_engine):
    with test_engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE example ("
                "id INTEGER PRIMARY KEY)"
            )
        )

    with Session(test_engine) as session:
        session.execute(
            text("INSERT INTO example (id) VALUES (1)")
        )
        session.commit()

    with Session(test_engine) as session:
        count = session.execute(
            text("SELECT COUNT(*) FROM example")
        ).scalar_one()

    assert count == 1


def test_transaction_rollback(test_engine):
    with test_engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE example ("
                "id INTEGER PRIMARY KEY)"
            )
        )

    with Session(test_engine) as session:
        session.execute(
            text("INSERT INTO example (id) VALUES (1)")
        )
        session.rollback()

    with Session(test_engine) as session:
        count = session.execute(
            text("SELECT COUNT(*) FROM example")
        ).scalar_one()

    assert count == 0


def test_metadata_naming_convention():
    assert Base.metadata.naming_convention["pk"] == (
        "pk_%(table_name)s"
    )

    assert "fk" in Base.metadata.naming_convention
    assert "uq" in Base.metadata.naming_convention
