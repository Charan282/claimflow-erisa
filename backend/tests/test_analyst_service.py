"""Database integration tests for analyst provisioning."""

from dataclasses import asdict

import pytest

from sqlalchemy import event, func, select
from sqlalchemy.orm import Session

from app.core.security import verify_password
from app.db.base import Base
from app.db.session import create_database_engine
from app.models import AuditLog, AuthSession, User
from app.services.analysts import (
    AnalystAlreadyExistsError,
    create_analyst,
)


TEST_PASSWORD = "ClaimFlow-Test-Password-2026"


@pytest.fixture
def db_engine(tmp_path):
    database_path = tmp_path / "analyst_service.db"

    engine = create_database_engine(
        f"sqlite:///{database_path.as_posix()}"
    )

    Base.metadata.create_all(engine)

    try:
        yield engine
    finally:
        engine.dispose()


def provision(db, **overrides):
    values = {
        "email": "analyst@example.com",
        "full_name": "Test Analyst",
        "password": TEST_PASSWORD,
    }

    values.update(overrides)

    return create_analyst(db, **values)


def record_counts(engine):
    with Session(engine) as db:
        return tuple(
            db.scalar(
                select(func.count()).select_from(model)
            )
            for model in (User, AuditLog, AuthSession)
        )


def test_create_analyst(db_engine):
    with Session(db_engine) as db:
        result = provision(db)

    assert result.id > 0
    assert result.email == "analyst@example.com"
    assert result.full_name == "Test Analyst"
    assert result.is_active is True

    assert record_counts(db_engine) == (1, 1, 0)


def test_normalized_account_persistence(db_engine):
    with Session(db_engine) as db:
        result = provision(
            db,
            email="  ANALYST@EXAMPLE.COM  ",
            full_name="  Test Analyst  ",
        )

    with Session(db_engine) as db:
        user = db.get(User, result.id)

        assert user.email == "analyst@example.com"
        assert user.full_name == "Test Analyst"


def test_password_is_securely_hashed(db_engine):
    with Session(db_engine) as db:
        result = provision(db)

    with Session(db_engine) as db:
        user = db.get(User, result.id)

        assert user.password_hash.startswith("$argon2id$")
        assert user.password_hash != TEST_PASSWORD

        assert verify_password(
            TEST_PASSWORD,
            user.password_hash,
        )

        assert not verify_password(
            "wrong-password",
            user.password_hash,
        )


def test_result_excludes_credentials(db_engine):
    with Session(db_engine) as db:
        result = provision(db)

    assert set(asdict(result)) == {
        "id",
        "email",
        "full_name",
        "is_active",
    }

    assert TEST_PASSWORD not in repr(result)


def test_account_creation_audit(db_engine):
    with Session(db_engine) as db:
        result = provision(db)

    with Session(db_engine) as db:
        audit = db.scalar(select(AuditLog))

        assert audit.action == "ANALYST_CREATED"
        assert audit.entity_type == "user"
        assert audit.entity_id == str(result.id)
        assert audit.user_id is None
        assert audit.before_values is None

        assert audit.after_values == {
            "user_id": result.id,
            "is_active": True,
        }


def test_audit_excludes_sensitive_information(db_engine):
    with Session(db_engine) as db:
        result = provision(db)

    with Session(db_engine) as db:
        audit = db.scalar(select(AuditLog))
        user = db.get(User, result.id)

        audit_content = repr(
            (
                audit.before_values,
                audit.after_values,
                audit.reason,
            )
        )

        assert TEST_PASSWORD not in audit_content
        assert user.password_hash not in audit_content
        assert user.email not in audit_content
        assert user.full_name not in audit_content


def test_duplicate_analyst_rejected(db_engine):
    with Session(db_engine) as db:
        provision(db)

    with Session(db_engine) as db:
        with pytest.raises(AnalystAlreadyExistsError):
            provision(db)

    assert record_counts(db_engine) == (1, 1, 0)


def test_case_insensitive_duplicate_rejected(db_engine):
    with Session(db_engine) as db:
        provision(db)

    with Session(db_engine) as db:
        with pytest.raises(AnalystAlreadyExistsError):
            provision(
                db,
                email="  ANALYST@EXAMPLE.COM  ",
            )

    assert record_counts(db_engine) == (1, 1, 0)


@pytest.mark.parametrize(
    "overrides",
    [
        {"email": "invalid-email"},
        {"full_name": ""},
        {"full_name": "A" * 151},
        {"password": "short"},
    ],
)
def test_invalid_input_creates_no_records(
    db_engine,
    overrides,
):
    with Session(db_engine) as db:
        with pytest.raises(ValueError):
            provision(db, **overrides)

    assert record_counts(db_engine) == (0, 0, 0)


def test_distinct_analysts_can_be_created(db_engine):
    with Session(db_engine) as db:
        first = provision(db)

        second = provision(
            db,
            email="second@example.com",
        )

    assert first.id != second.id
    assert record_counts(db_engine) == (2, 2, 0)


def test_same_password_has_distinct_hashes(db_engine):
    with Session(db_engine) as db:
        provision(db)

        provision(
            db,
            email="second@example.com",
        )

    with Session(db_engine) as db:
        users = db.scalars(select(User)).all()

        assert len(users) == 2
        assert users[0].password_hash != users[1].password_hash


def test_existing_transaction_rejected(db_engine):
    with Session(db_engine) as db:
        with db.begin():
            with pytest.raises(
                RuntimeError,
                match="dedicated session",
            ):
                provision(db)

    assert record_counts(db_engine) == (0, 0, 0)


def test_audit_failure_rolls_back_user(db_engine):
    def fail_audit_insert(mapper, connection, target):
        raise RuntimeError("Simulated audit insertion failure")

    event.listen(
        AuditLog,
        "before_insert",
        fail_audit_insert,
    )

    try:
        with Session(db_engine) as db:
            with pytest.raises(
                RuntimeError,
                match="Simulated audit insertion failure",
            ):
                provision(db)

            assert not db.in_transaction()

    finally:
        event.remove(
            AuditLog,
            "before_insert",
            fail_audit_insert,
        )

    assert record_counts(db_engine) == (0, 0, 0)


def test_session_reusable_after_duplicate_failure(db_engine):
    with Session(db_engine) as db:
        provision(db)

        with pytest.raises(AnalystAlreadyExistsError):
            provision(db)

        assert not db.in_transaction()

        result = provision(
            db,
            email="another@example.com",
        )

        assert result.id > 0

    assert record_counts(db_engine) == (2, 2, 0)
