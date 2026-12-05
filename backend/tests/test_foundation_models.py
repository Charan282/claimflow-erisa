
from datetime import UTC, datetime, timedelta, timezone

import pytest

from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.session import create_database_engine
from app.models import Account, User


@pytest.fixture
def model_engine(tmp_path):
    """Create an isolated database for model tests."""

    database_path = tmp_path / "foundation.db"

    engine = create_database_engine(
        f"sqlite:///{database_path.as_posix()}"
    )

    Base.metadata.create_all(engine)

    try:
        yield engine
    finally:
        engine.dispose()


def make_user(**overrides):
    values = {
        "email": "analyst@example.com",
        "full_name": "Test Analyst",
        "password_hash": "test-only-placeholder",
    }

    values.update(overrides)

    return User(**values)


def make_account(**overrides):
    values = {
        "account_id": "TEST-H001",
        "hospital_name": "Test Hospital",
        "city": "Plano",
        "state": "TX",
    }

    values.update(overrides)

    return Account(**values)


def test_foundation_tables_created(model_engine):
    tables = inspect(model_engine).get_table_names()

    assert "users" in tables
    assert "accounts" in tables


def test_create_user(model_engine):
    with Session(model_engine) as session:
        user = make_user()

        session.add(user)
        session.commit()

        assert user.id is not None
        assert user.is_active is True
        assert user.created_at.tzinfo == UTC


def test_duplicate_user_email_rejected(model_engine):
    with Session(model_engine) as session:
        session.add(make_user())
        session.commit()

        session.add(
            make_user(full_name="Another Analyst")
        )

        with pytest.raises(IntegrityError):
            session.commit()

        session.rollback()


def test_non_normalized_email_rejected(model_engine):
    with Session(model_engine) as session:
        session.add(
            make_user(email=" Analyst@Example.com ")
        )

        with pytest.raises(IntegrityError):
            session.commit()

        session.rollback()


def test_empty_password_hash_rejected(model_engine):
    with Session(model_engine) as session:
        session.add(make_user(password_hash=""))

        with pytest.raises(IntegrityError):
            session.commit()

        session.rollback()


def test_create_account(model_engine):
    with Session(model_engine) as session:
        session.add(make_account())
        session.commit()

    with Session(model_engine) as session:
        account = session.get(Account, "TEST-H001")

        assert account is not None
        assert account.hospital_name == "Test Hospital"
        assert account.city == "Plano"
        assert account.state == "TX"
        assert account.created_at.tzinfo == UTC


def test_duplicate_account_id_rejected(model_engine):
    with Session(model_engine) as session:
        session.add(make_account())
        session.commit()

    with Session(model_engine) as session:
        session.add(
            make_account(
                hospital_name="Another Hospital"
            )
        )

        with pytest.raises(IntegrityError):
            session.commit()

        session.rollback()


def test_empty_hospital_name_rejected(model_engine):
    with Session(model_engine) as session:
        session.add(make_account(hospital_name=" "))

        with pytest.raises(IntegrityError):
            session.commit()

        session.rollback()


def test_account_update_timestamp(model_engine):
    old_timestamp = datetime(
        2020, 1, 1, tzinfo=UTC
    )

    with Session(model_engine) as session:
        account = make_account(
            updated_at=old_timestamp
        )

        session.add(account)
        session.commit()

        account.city = "Dallas"
        session.commit()

        assert account.updated_at > old_timestamp

    with Session(model_engine) as session:
        account = session.get(Account, "TEST-H001")

        assert account.city == "Dallas"
        assert account.updated_at > old_timestamp


def test_timestamp_normalized_to_utc(model_engine):
    local_timestamp = datetime(
        2026,
        1,
        1,
        10,
        0,
        tzinfo=timezone(timedelta(hours=-6)),
    )

    with Session(model_engine) as session:
        session.add(
            make_user(created_at=local_timestamp)
        )
        session.commit()

    with Session(model_engine) as session:
        user = session.execute(
            select(User)
        ).scalar_one()

        assert user.created_at.tzinfo == UTC
        assert user.created_at.hour == 16


def test_naive_timestamp_rejected(model_engine):
    with Session(model_engine) as session:
        session.add(
            make_user(
                created_at=datetime(2026, 1, 1)
            )
        )

        with pytest.raises(StatementError):
            session.commit()

        session.rollback()
