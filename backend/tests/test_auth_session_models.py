"""Database and lifecycle tests for authentication sessions."""

from datetime import UTC, datetime, timedelta

import pytest

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.orm import Session

from app.core.session_tokens import (
    generate_session_token,
    hash_session_token,
)
from app.db.base import Base
from app.db.session import create_database_engine
from app.models import AuthSession, User


CREATED_AT = datetime(
    2026, 12, 5, 9, 0, tzinfo=UTC
)

EXPIRES_AT = CREATED_AT + timedelta(hours=8)


@pytest.fixture
def db(tmp_path):
    database_path = tmp_path / "auth_session_test.db"

    engine = create_database_engine(
        f"sqlite:///{database_path.as_posix()}"
    )

    Base.metadata.create_all(engine)

    try:
        with Session(engine) as session:
            yield session
    finally:
        engine.dispose()


@pytest.fixture
def user(db):
    user = User(
        email="analyst@example.test",
        full_name="Test Analyst",
        password_hash="test-only-placeholder-hash",
        is_active=True,
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    return user


def make_session(user_id, **overrides):
    values = {
        "user_id": user_id,
        "token_hash": hash_session_token(
            generate_session_token()
        ),
        "created_at": CREATED_AT,
        "expires_at": EXPIRES_AT,
        "last_seen_at": CREATED_AT,
    }

    values.update(overrides)

    return AuthSession(**values)


# Persistence


def test_valid_session_can_be_persisted(db, user):
    session = make_session(user.id)

    db.add(session)
    db.commit()
    db.refresh(session)

    assert session.id is not None
    assert session.user_id == user.id
    assert len(session.token_hash) == 64
    assert session.revoked_at is None
    assert session.revocation_reason is None


def test_multiple_sessions_for_same_user(db, user):
    first = make_session(user.id)
    second = make_session(user.id)

    db.add_all([first, second])
    db.commit()

    sessions = db.scalars(
        select(AuthSession).where(
            AuthSession.user_id == user.id
        )
    ).all()

    assert len(sessions) == 2
    assert first.token_hash != second.token_hash


def test_session_lookup_by_token_hash(db, user):
    raw_token = generate_session_token()
    digest = hash_session_token(raw_token)

    session = make_session(
        user.id,
        token_hash=digest,
    )

    db.add(session)
    db.commit()

    found = db.scalar(
        select(AuthSession).where(
            AuthSession.token_hash == digest
        )
    )

    assert found is not None
    assert found.id == session.id
    assert found.token_hash != raw_token


def test_duplicate_token_hash_rejected(db, user):
    digest = hash_session_token(
        generate_session_token()
    )

    db.add(
        make_session(
            user.id,
            token_hash=digest,
        )
    )

    db.commit()

    db.add(
        make_session(
            user.id,
            token_hash=digest,
        )
    )

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


def test_nonexistent_user_rejected(db):
    db.add(make_session(999999))

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


def test_user_deletion_with_session_rejected(db, user):
    db.add(make_session(user.id))
    db.commit()

    db.delete(user)

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


# Token hash constraints


@pytest.mark.parametrize(
    "invalid_hash",
    [
        "",
        "a" * 63,
        "a" * 65,
        "A" * 64,
        "g" * 64,
        "a" * 63 + " ",
        "a" * 63 + "-",
        "a" * 63 + "\n",
    ],
)
def test_invalid_token_hash_rejected(
    db,
    user,
    invalid_hash,
):
    db.add(
        make_session(
            user.id,
            token_hash=invalid_hash,
        )
    )

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


# Chronological constraints


@pytest.mark.parametrize(
    "overrides",
    [
        {
            "expires_at": CREATED_AT,
        },
        {
            "expires_at": (
                CREATED_AT - timedelta(seconds=1)
            ),
        },
        {
            "last_seen_at": (
                CREATED_AT - timedelta(seconds=1)
            ),
        },
        {
            "last_seen_at": EXPIRES_AT,
        },
        {
            "last_seen_at": (
                EXPIRES_AT + timedelta(seconds=1)
            ),
        },
        {
            "revoked_at": (
                CREATED_AT - timedelta(seconds=1)
            ),
            "revocation_reason": "logout",
        },
        {
            "last_seen_at": (
                CREATED_AT + timedelta(hours=2)
            ),
            "revoked_at": (
                CREATED_AT + timedelta(hours=1)
            ),
            "revocation_reason": "logout",
        },
    ],
)
def test_invalid_session_timestamps_rejected(
    db,
    user,
    overrides,
):
    db.add(
        make_session(
            user.id,
            **overrides,
        )
    )

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


# Revocation constraints


@pytest.mark.parametrize(
    "overrides",
    [
        {
            "revoked_at": CREATED_AT,
        },
        {
            "revocation_reason": "logout",
        },
        {
            "revoked_at": CREATED_AT,
            "revocation_reason": "",
        },
        {
            "revoked_at": CREATED_AT,
            "revocation_reason": "   ",
        },
    ],
)
def test_invalid_revocation_state_rejected(
    db,
    user,
    overrides,
):
    db.add(
        make_session(
            user.id,
            **overrides,
        )
    )

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


def test_valid_revocation_can_be_persisted(db, user):
    session = make_session(user.id)

    db.add(session)
    db.commit()

    session.revoked_at = (
        CREATED_AT + timedelta(hours=1)
    )

    session.revocation_reason = "logout"

    db.commit()
    db.refresh(session)

    assert session.is_revoked
    assert session.revocation_reason == "logout"

    assert not session.is_usable_at(
        CREATED_AT + timedelta(hours=2)
    )


def test_valid_last_seen_update(db, user):
    session = make_session(user.id)

    db.add(session)
    db.commit()

    updated_time = (
        CREATED_AT + timedelta(hours=1)
    )

    session.last_seen_at = updated_time

    db.commit()
    db.refresh(session)

    assert session.last_seen_at == updated_time


# UTC timestamp handling


def test_utc_timestamps_preserved(db, user):
    session = make_session(user.id)

    db.add(session)
    db.commit()
    db.refresh(session)

    assert session.created_at == CREATED_AT
    assert session.expires_at == EXPIRES_AT
    assert session.last_seen_at == CREATED_AT

    assert session.created_at.tzinfo == UTC
    assert session.expires_at.tzinfo == UTC
    assert session.last_seen_at.tzinfo == UTC


def test_naive_datetime_rejected(db, user):
    session = make_session(
        user.id,
        created_at=CREATED_AT.replace(
            tzinfo=None
        ),
    )

    db.add(session)

    with pytest.raises(StatementError):
        db.commit()

    db.rollback()


# Session lifecycle


def test_new_session_is_usable():
    session = make_session(1)

    assert session.is_usable_at(CREATED_AT)
    assert not session.is_revoked


def test_session_before_creation_is_unusable():
    session = make_session(1)

    assert not session.is_usable_at(
        CREATED_AT - timedelta(seconds=1)
    )


def test_session_just_before_expiration_is_usable():
    session = make_session(1)

    assert session.is_usable_at(
        EXPIRES_AT - timedelta(microseconds=1)
    )


def test_exact_expiration_boundary():
    session = make_session(1)

    assert session.is_expired_at(EXPIRES_AT)
    assert not session.is_usable_at(EXPIRES_AT)


def test_session_after_expiration_is_unusable():
    session = make_session(1)

    assert not session.is_usable_at(
        EXPIRES_AT + timedelta(seconds=1)
    )


def test_revoked_session_is_unusable():
    session = make_session(
        1,
        revoked_at=CREATED_AT,
        revocation_reason="logout",
    )

    assert session.is_revoked
    assert not session.is_usable_at(CREATED_AT)
