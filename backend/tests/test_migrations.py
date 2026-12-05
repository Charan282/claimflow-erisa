"""Integration tests for ClaimFlow's Alembic migrations."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from alembic.config import Config
from alembic.script import ScriptDirectory

from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.session import create_database_engine
from app.models import Account, AuditLog, User


BACKEND_DIR = Path(__file__).resolve().parents[1]

SCHEMA_VERIFIER = (
    BACKEND_DIR.parent
    / "scripts"
    / "verify_migrated_schema.py"
)


def run_command(database_url, *arguments):
    """Run a command against an isolated database."""

    environment = os.environ.copy()
    environment["DATABASE_URL"] = database_url

    result = subprocess.run(
        [sys.executable, *arguments],
        cwd=BACKEND_DIR,
        env=environment,
        capture_output=True,
        text=True,
        timeout=60,
    )

    assert result.returncode == 0, (
        f"Command failed: {arguments}\n"
        f"STDOUT:\n{result.stdout}\n"
        f"STDERR:\n{result.stderr}"
    )

    return result.stdout + result.stderr


def run_alembic(database_url, *arguments):
    """Execute an Alembic command."""

    return run_command(
        database_url,
        "-m",
        "alembic",
        *arguments,
    )


def expected_head():
    """Return the latest migration revision."""

    config = Config(
        str(BACKEND_DIR / "alembic.ini")
    )

    scripts = ScriptDirectory.from_config(config)

    return scripts.get_current_head()


@pytest.fixture
def migrated_database(tmp_path):
    """Create a fresh database using Alembic."""

    database_path = tmp_path / "migration_test.db"

    database_url = (
        f"sqlite:///{database_path.as_posix()}"
    )

    assert database_path.resolve() != (
        BACKEND_DIR / "claimflow.db"
    ).resolve()

    run_alembic(database_url, "upgrade", "head")

    engine = create_database_engine(database_url)

    try:
        yield database_path, database_url, engine

    finally:
        engine.dispose()


# -------------------------------------------------
# Initial migration verification
# -------------------------------------------------


def test_upgrade_creates_database_file(
    migrated_database,
):
    database_path, _, _ = migrated_database

    assert database_path.is_file()
    assert database_path.stat().st_size > 0


def test_upgrade_creates_all_application_tables(
    migrated_database,
):
    _, _, engine = migrated_database

    actual = set(inspect(engine).get_table_names())

    expected = set(Base.metadata.tables)

    assert actual == expected | {"alembic_version"}


def test_database_revision_matches_head(
    migrated_database,
):
    _, _, engine = migrated_database

    with engine.connect() as connection:
        revision = connection.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()

    assert revision == expected_head()


def test_migrated_database_integrity(
    migrated_database,
):
    _, _, engine = migrated_database

    with engine.connect() as connection:
        result = connection.execute(
            text("PRAGMA integrity_check")
        ).scalar_one()

    assert result == "ok"


def test_migrated_database_enables_foreign_keys(
    migrated_database,
):
    _, _, engine = migrated_database

    with engine.connect() as connection:
        result = connection.execute(
            text("PRAGMA foreign_keys")
        ).scalar_one()

    assert result == 1


def test_migrated_database_has_no_fk_violations(
    migrated_database,
):
    _, _, engine = migrated_database

    with engine.connect() as connection:
        violations = connection.execute(
            text("PRAGMA foreign_key_check")
        ).all()

    assert violations == []


# -------------------------------------------------
# Schema parity and drift detection
# -------------------------------------------------


def test_migrated_schema_matches_models(
    migrated_database,
):
    _, database_url, _ = migrated_database

    output = run_command(
        database_url,
        str(SCHEMA_VERIFIER),
    )

    assert "Schema differences: 0" in output

    assert (
        "Comprehensive schema verification: PASSED"
        in output
    )


def test_alembic_detects_no_schema_drift(
    migrated_database,
):
    _, database_url, _ = migrated_database

    run_alembic(database_url, "check")


# -------------------------------------------------
# Migration lifecycle verification
# -------------------------------------------------


def test_repeated_upgrade_is_safe(
    migrated_database,
):
    _, database_url, engine = migrated_database

    engine.dispose()

    run_alembic(database_url, "upgrade", "head")

    actual = set(inspect(engine).get_table_names())

    assert actual == (
        set(Base.metadata.tables)
        | {"alembic_version"}
    )

    with engine.connect() as connection:
        revision = connection.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()

    assert revision == expected_head()


def test_downgrade_removes_application_tables(
    migrated_database,
):
    _, database_url, engine = migrated_database

    engine.dispose()

    run_alembic(database_url, "downgrade", "base")

    remaining = set(
        inspect(engine).get_table_names()
    )

    assert remaining == {"alembic_version"}


def test_downgrade_clears_revision_records(
    migrated_database,
):
    _, database_url, engine = migrated_database

    engine.dispose()

    run_alembic(database_url, "downgrade", "base")

    with engine.connect() as connection:
        revision_count = connection.execute(
            text("SELECT COUNT(*) FROM alembic_version")
        ).scalar_one()

    assert revision_count == 0


def test_reupgrade_restores_complete_schema(
    migrated_database,
):
    _, database_url, engine = migrated_database

    engine.dispose()

    run_alembic(database_url, "downgrade", "base")

    run_alembic(database_url, "upgrade", "head")

    output = run_command(
        database_url,
        str(SCHEMA_VERIFIER),
    )

    assert "Schema differences: 0" in output

    with engine.connect() as connection:
        revision = connection.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()

    assert revision == expected_head()


# -------------------------------------------------
# ORM compatibility and constraint enforcement
# -------------------------------------------------


def test_orm_can_persist_records_in_migrated_database(
    migrated_database,
):
    _, _, engine = migrated_database

    with Session(engine) as db:
        account = Account(
            account_id="TEST-H001",
            hospital_name="Test Hospital",
            city="Test City",
            state="TX",
        )

        user = User(
            email="migration-test@example.com",
            full_name="Migration Test User",
            password_hash="test-only-placeholder",
        )

        db.add_all([account, user])
        db.commit()

    with Session(engine) as db:
        account = db.get(Account, "TEST-H001")

        user = db.execute(
            select(User).where(
                User.email
                == "migration-test@example.com"
            )
        ).scalar_one()

        assert account is not None
        assert account.hospital_name == "Test Hospital"

        assert user.full_name == "Migration Test User"
        assert user.is_active is True

        assert account.created_at.tzinfo is not None
        assert user.created_at.tzinfo is not None


def test_migrated_unique_constraint_rejects_duplicates(
    migrated_database,
):
    _, _, engine = migrated_database

    with Session(engine) as db:
        first_user = User(
            email="duplicate@example.com",
            full_name="First Test User",
            password_hash="test-only-placeholder",
        )

        db.add(first_user)
        db.commit()

        second_user = User(
            email="duplicate@example.com",
            full_name="Second Test User",
            password_hash="test-only-placeholder",
        )

        db.add(second_user)

        with pytest.raises(IntegrityError):
            db.commit()

        db.rollback()


def test_migrated_foreign_key_rejects_orphan_record(
    migrated_database,
):
    _, _, engine = migrated_database

    with Session(engine) as db:
        audit = AuditLog(
            user_id=999999,
            action="TEST_ACTION",
            entity_type="claim",
            entity_id="TEST-001",
        )

        db.add(audit)

        with pytest.raises(IntegrityError):
            db.commit()

        db.rollback()
