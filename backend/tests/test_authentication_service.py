"""Regression tests for the authentication service."""

import json

from dataclasses import asdict
from datetime import timedelta
from unittest.mock import patch

import pytest

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password

from app.core.session_tokens import (
    generate_session_token,
    hash_session_token,
    is_valid_session_token,
)

from app.db.base import Base
from app.db.session import create_database_engine

from app.models import AuditLog, AuthSession, User

from app.services.authentication import (
    InvalidCredentialsError,
    InvalidSessionError,
    authenticate_credentials,
    authenticate_session,
    issue_session,
    revoke_session,
    login,
    logout,
)


PASSWORD = "ClaimFlow-Test-Password-2026"
EMAIL = "analyst@example.com"

CLOCK_PATH = "app.services.authentication.utc_now"


@pytest.fixture(scope="module")
def password_hash():
    return hash_password(PASSWORD)


@pytest.fixture
def db(tmp_path, password_hash):
    """Provide a fresh isolated database for every test."""

    database_path = tmp_path / "authentication.db"

    engine = create_database_engine(
        f"sqlite:///{database_path}"
    )

    Base.metadata.create_all(engine)

    try:
        with Session(
            engine,
            autoflush=False,
            expire_on_commit=False,
        ) as session:

            with session.begin():
                session.add_all(
                    [
                        User(
                            email=EMAIL,
                            full_name="Test Analyst",
                            password_hash=password_hash,
                            is_active=True,
                        ),
                        User(
                            email="inactive@example.com",
                            full_name="Inactive Analyst",
                            password_hash=password_hash,
                            is_active=False,
                        ),
                    ]
                )

            yield session

    finally:
        engine.dispose()


def count_records(db, model):
    return db.scalar(
        select(func.count()).select_from(model)
    )


def count_audits(db, action):
    return db.scalar(
        select(func.count())
        .select_from(AuditLog)
        .where(AuditLog.action == action)
    )


def make_session(db):
    with db.begin():
        analyst = authenticate_credentials(
            db,
            email=EMAIL,
            password=PASSWORD,
        )

        return issue_session(
            db,
            user_id=analyst.id,
        )


# Credential authentication.


def test_valid_credentials(db):
    result = authenticate_credentials(
        db,
        email=EMAIL,
        password=PASSWORD,
    )

    assert result.email == EMAIL
    assert result.is_active is True


def test_email_normalization(db):
    result = authenticate_credentials(
        db,
        email="  ANALYST@EXAMPLE.COM  ",
        password=PASSWORD,
    )

    assert result.email == EMAIL


def test_safe_credential_result(db):
    result = authenticate_credentials(
        db,
        email=EMAIL,
        password=PASSWORD,
    )

    assert set(asdict(result)) == {
        "id",
        "email",
        "full_name",
        "is_active",
    }


@pytest.mark.parametrize(
    "email,password",
    [
        (EMAIL, "incorrect-password"),
        ("unknown@example.com", PASSWORD),
        ("inactive@example.com", PASSWORD),
        ("invalid-email", PASSWORD),
        ("", PASSWORD),
        (EMAIL, ""),
        (EMAIL, "A" * 129),
        (EMAIL, None),
        (EMAIL, 123),
    ],
)
def test_invalid_credentials(db, email, password):
    with pytest.raises(
        InvalidCredentialsError,
        match="Invalid email or password",
    ):
        authenticate_credentials(
            db,
            email=email,
            password=password,
        )

    assert count_records(db, AuthSession) == 0


def test_corrupted_password_hash(db):
    with db.begin():
        user = db.get(User, 1)
        user.password_hash = "corrupted-hash"

    with pytest.raises(InvalidCredentialsError):
        authenticate_credentials(
            db,
            email=EMAIL,
            password=PASSWORD,
        )


# Session issuance.


def test_session_issuance(db):
    issued = make_session(db)

    assert issued.user_id == 1
    assert issued.session_id > 0
    assert is_valid_session_token(issued.token)


def test_session_token_hash_persistence(db):
    issued = make_session(db)

    stored = db.get(
        AuthSession,
        issued.session_id,
    )

    assert stored.token_hash == hash_session_token(
        issued.token
    )

    assert stored.token_hash != issued.token
    assert len(stored.token_hash) == 64


def test_configured_session_expiration(db):
    issued = make_session(db)

    assert issued.expires_at - issued.created_at == (
        timedelta(
            seconds=settings.auth_session_ttl_seconds
        )
    )


def test_session_utc_timestamps(db):
    issued = make_session(db)

    assert issued.created_at.utcoffset() == timedelta(0)
    assert issued.expires_at.utcoffset() == timedelta(0)


def test_initial_session_state(db):
    issued = make_session(db)

    stored = db.get(
        AuthSession,
        issued.session_id,
    )

    assert stored.revoked_at is None
    assert stored.revocation_reason is None
    assert stored.last_seen_at == stored.created_at


def test_token_excluded_from_repr(db):
    issued = make_session(db)

    assert issued.token not in repr(issued)


def test_independent_session_tokens(db):
    first = make_session(db)
    second = make_session(db)

    assert first.token != second.token
    assert first.session_id != second.session_id


@pytest.mark.parametrize("user_id", [2, 999999])
def test_invalid_session_issuance(db, user_id):
    with pytest.raises(InvalidCredentialsError):
        with db.begin():
            issue_session(
                db,
                user_id=user_id,
            )

    assert count_records(db, AuthSession) == 0


def test_session_issuance_rollback(db):
    with pytest.raises(RuntimeError):
        with db.begin():
            issue_session(
                db,
                user_id=1,
            )

            raise RuntimeError("Simulated failure")

    assert count_records(db, AuthSession) == 0


# Session authentication.


def test_valid_session_authentication(db):
    issued = make_session(db)

    result = authenticate_session(
        db,
        token=issued.token,
    )

    assert result.session_id == issued.session_id
    assert result.analyst.id == issued.user_id


def test_safe_session_authentication_result(db):
    issued = make_session(db)

    result = authenticate_session(
        db,
        token=issued.token,
    )

    assert set(asdict(result)) == {
        "session_id",
        "analyst",
        "created_at",
        "expires_at",
    }

    assert issued.token not in repr(result)

    assert hash_session_token(
        issued.token
    ) not in repr(result)


@pytest.mark.parametrize(
    "token",
    [
        None,
        "",
        "invalid-token",
        "A" * 42,
        "A" * 44,
        "!" * 43,
        123,
    ],
)
def test_malformed_session_tokens(db, token):
    with pytest.raises(
        InvalidSessionError,
        match="Invalid or expired session",
    ):
        authenticate_session(
            db,
            token=token,
        )


def test_unknown_session_token(db):
    with pytest.raises(InvalidSessionError):
        authenticate_session(
            db,
            token=generate_session_token(),
        )


def test_stored_hash_is_not_a_credential(db):
    issued = make_session(db)

    with pytest.raises(InvalidSessionError):
        authenticate_session(
            db,
            token=hash_session_token(issued.token),
        )


@pytest.mark.parametrize(
    "boundary,offset,accepted",
    [
        ("created_at", -1, False),
        ("created_at", 0, True),
        ("expires_at", -1, True),
        ("expires_at", 0, False),
        ("expires_at", 1, False),
    ],
)
def test_session_time_boundaries(
    db,
    boundary,
    offset,
    accepted,
):
    issued = make_session(db)

    reference_time = (
        getattr(issued, boundary)
        + timedelta(microseconds=offset)
    )

    with patch(
        CLOCK_PATH,
        return_value=reference_time,
    ):
        if accepted:
            result = authenticate_session(
                db,
                token=issued.token,
            )

            assert result.session_id == issued.session_id

        else:
            with pytest.raises(InvalidSessionError):
                authenticate_session(
                    db,
                    token=issued.token,
                )


def test_inactive_analyst_session_rejected(db):
    issued = make_session(db)

    with db.begin():
        user = db.get(User, issued.user_id)
        user.is_active = False

    with pytest.raises(InvalidSessionError):
        authenticate_session(
            db,
            token=issued.token,
        )


def test_session_authentication_is_read_only(db):
    issued = make_session(db)

    authenticate_session(
        db,
        token=issued.token,
    )

    stored = db.get(
        AuthSession,
        issued.session_id,
    )

    assert stored.last_seen_at == issued.created_at
    assert stored.expires_at == issued.expires_at
    assert stored.revoked_at is None


# Session revocation.


def test_session_revocation(db):
    issued = make_session(db)

    with db.begin():
        result = revoke_session(
            db,
            token=issued.token,
        )

    assert result.revoked is True
    assert result.session_id == issued.session_id

    stored = db.get(
        AuthSession,
        issued.session_id,
    )

    assert stored.revoked_at == result.revoked_at
    assert stored.revocation_reason == "logout"


def test_revoked_session_cannot_authenticate(db):
    issued = make_session(db)

    with db.begin():
        revoke_session(
            db,
            token=issued.token,
        )

    with pytest.raises(InvalidSessionError):
        authenticate_session(
            db,
            token=issued.token,
        )


def test_repeated_revocation_is_idempotent(db):
    issued = make_session(db)

    with db.begin():
        first = revoke_session(
            db,
            token=issued.token,
        )

    with db.begin():
        second = revoke_session(
            db,
            token=issued.token,
        )

    assert first.revoked is True
    assert second.revoked is False

    stored = db.get(
        AuthSession,
        issued.session_id,
    )

    assert stored.revoked_at == first.revoked_at


def test_other_sessions_remain_active(db):
    first = make_session(db)
    second = make_session(db)

    with db.begin():
        revoke_session(
            db,
            token=first.token,
        )

    result = authenticate_session(
        db,
        token=second.token,
    )

    assert result.session_id == second.session_id


@pytest.mark.parametrize(
    "token",
    [None, "", "invalid-token", "!" * 43],
)
def test_invalid_revocation_is_noop(db, token):
    with db.begin():
        result = revoke_session(
            db,
            token=token,
        )

    assert result.revoked is False
    assert result.session_id is None


def test_unknown_revocation_is_noop(db):
    with db.begin():
        result = revoke_session(
            db,
            token=generate_session_token(),
        )

    assert result.revoked is False


def test_expired_revocation_is_noop(db):
    issued = make_session(db)

    with patch(
        CLOCK_PATH,
        return_value=issued.expires_at,
    ):
        with db.begin():
            result = revoke_session(
                db,
                token=issued.token,
            )

    assert result.revoked is False


def test_inactive_analyst_can_revoke_session(db):
    issued = make_session(db)

    with db.begin():
        user = db.get(User, issued.user_id)
        user.is_active = False

    with db.begin():
        result = revoke_session(
            db,
            token=issued.token,
        )

    assert result.revoked is True


def test_revocation_rollback(db):
    issued = make_session(db)

    with pytest.raises(RuntimeError):
        with db.begin():
            revoke_session(
                db,
                token=issued.token,
            )

            raise RuntimeError("Simulated failure")

    result = authenticate_session(
        db,
        token=issued.token,
    )

    assert result.session_id == issued.session_id


# Complete login and logout orchestration.


def test_login_creates_session_and_audit(db):
    result = login(
        db,
        email=EMAIL,
        password=PASSWORD,
    )

    assert count_records(db, AuthSession) == 1
    assert count_audits(db, "AUTH_LOGIN_SUCCESS") == 1

    audit = db.scalar(
        select(AuditLog).where(
            AuditLog.action == "AUTH_LOGIN_SUCCESS"
        )
    )

    assert audit.user_id == result.analyst.id

    assert audit.entity_id == str(
        result.session.session_id
    )


@pytest.mark.parametrize(
    "email,password",
    [
        (EMAIL, "wrong-password"),
        ("unknown@example.com", PASSWORD),
        ("inactive@example.com", PASSWORD),
        ("invalid-email", PASSWORD),
    ],
)
def test_failed_login_audit_persists(
    db,
    email,
    password,
):
    with pytest.raises(InvalidCredentialsError):
        login(
            db,
            email=email,
            password=password,
        )

    assert count_records(db, AuthSession) == 0
    assert count_audits(db, "AUTH_LOGIN_FAILED") == 1

    audit = db.scalar(
        select(AuditLog).where(
            AuditLog.action == "AUTH_LOGIN_FAILED"
        )
    )

    assert audit.user_id is None
    assert audit.entity_id == "unknown"
    assert audit.reason == "invalid_credentials"
    assert audit.before_values is None
    assert audit.after_values is None


def test_logout_creates_audit(db):
    result = login(
        db,
        email=EMAIL,
        password=PASSWORD,
    )

    revoked = logout(
        db,
        token=result.session.token,
    )

    assert revoked.revoked is True
    assert count_audits(db, "AUTH_LOGOUT") == 1

    audit = db.scalar(
        select(AuditLog).where(
            AuditLog.action == "AUTH_LOGOUT"
        )
    )

    assert audit.user_id == result.analyst.id
    assert audit.reason == "logout"


def test_repeated_logout_does_not_duplicate_audit(db):
    result = login(
        db,
        email=EMAIL,
        password=PASSWORD,
    )

    first = logout(
        db,
        token=result.session.token,
    )

    second = logout(
        db,
        token=result.session.token,
    )

    assert first.revoked is True
    assert second.revoked is False
    assert count_audits(db, "AUTH_LOGOUT") == 1


def test_missing_token_logout_does_not_create_audit(db):
    result = logout(db, token=None)

    assert result.revoked is False
    assert count_records(db, AuditLog) == 0


def test_login_audit_failure_rolls_back_session(db):
    original_add = db.add

    def fail_audit(instance, *args, **kwargs):
        if isinstance(instance, AuditLog):
            raise RuntimeError("Simulated audit failure")

        return original_add(
            instance,
            *args,
            **kwargs,
        )

    with patch.object(
        db,
        "add",
        side_effect=fail_audit,
    ):
        with pytest.raises(
            RuntimeError,
            match="Simulated audit failure",
        ):
            login(
                db,
                email=EMAIL,
                password=PASSWORD,
            )

    assert count_records(db, AuthSession) == 0
    assert count_records(db, AuditLog) == 0


def test_logout_audit_failure_rolls_back_revocation(db):
    result = login(
        db,
        email=EMAIL,
        password=PASSWORD,
    )

    original_add = db.add

    def fail_audit(instance, *args, **kwargs):
        if isinstance(instance, AuditLog):
            raise RuntimeError("Simulated audit failure")

        return original_add(
            instance,
            *args,
            **kwargs,
        )

    with patch.object(
        db,
        "add",
        side_effect=fail_audit,
    ):
        with pytest.raises(
            RuntimeError,
            match="Simulated audit failure",
        ):
            logout(
                db,
                token=result.session.token,
            )

    authenticated = authenticate_session(
        db,
        token=result.session.token,
    )

    assert authenticated.analyst.id == result.analyst.id
    assert count_audits(db, "AUTH_LOGOUT") == 0


def test_audits_exclude_sensitive_information(db):
    result = login(
        db,
        email=EMAIL,
        password=PASSWORD,
    )

    with pytest.raises(InvalidCredentialsError):
        login(
            db,
            email="unknown@example.com",
            password="incorrect-password",
        )

    logout(
        db,
        token=result.session.token,
    )

    user = db.get(User, result.analyst.id)

    audits = db.scalars(
        select(AuditLog)
    ).all()

    assert len(audits) == 3

    secrets = (
        PASSWORD,
        user.password_hash,
        result.session.token,
        hash_session_token(result.session.token),
        EMAIL,
        "unknown@example.com",
        "incorrect-password",
    )

    for audit in audits:
        payload = json.dumps(
            {
                "action": audit.action,
                "entity_type": audit.entity_type,
                "entity_id": audit.entity_id,
                "reason": audit.reason,
                "before": audit.before_values,
                "after": audit.after_values,
            },
            default=str,
        )

        for secret in secrets:
            assert secret not in payload
