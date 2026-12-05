"""Authentication business logic for ClaimFlow."""

import secrets

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.analyst_validation import normalize_email
from app.core.security import (
    MAX_PASSWORD_LENGTH,
    hash_password,
    verify_password,
)
from app.core.config import settings
from app.core.session_tokens import (
    generate_session_token,
    hash_session_token,
    is_valid_session_token,
)
from app.db.types import utc_now
from app.models import AuditLog, AuthSession, User


class InvalidCredentialsError(ValueError):
    """Raised when analyst credentials are invalid."""


@dataclass(frozen=True)
class AuthenticatedAnalyst:
    """Safe representation of an authenticated analyst."""

    id: int
    email: str
    full_name: str
    is_active: bool


# Generate a dummy hash once per application process.
# Unknown accounts still incur password verification work.
_DUMMY_PASSWORD_HASH = hash_password(
    secrets.token_urlsafe(32)
)


def authenticate_credentials(
    db: Session,
    *,
    email: str,
    password: str,
) -> AuthenticatedAnalyst:
    """Verify analyst credentials without issuing a session.

    This operation does not commit database changes.
    The caller owns the surrounding transaction.
    """

    if not isinstance(password, str):
        raise InvalidCredentialsError(
            "Invalid email or password"
        )

    if not password or len(password) > MAX_PASSWORD_LENGTH:
        raise InvalidCredentialsError(
            "Invalid email or password"
        )

    try:
        normalized_email = normalize_email(email)

    except (ValueError, TypeError):
        verify_password(
            password,
            _DUMMY_PASSWORD_HASH,
        )

        raise InvalidCredentialsError(
            "Invalid email or password"
        ) from None

    user = db.scalar(
        select(User).where(
            User.email == normalized_email
        )
    )

    password_hash = (
        user.password_hash
        if user is not None
        else _DUMMY_PASSWORD_HASH
    )

    password_matches = verify_password(
        password,
        password_hash,
    )

    if (
        user is None
        or not password_matches
        or not user.is_active
    ):
        raise InvalidCredentialsError(
            "Invalid email or password"
        )

    return AuthenticatedAnalyst(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
    )



@dataclass(frozen=True)
class IssuedSession:
    """Result of successful session issuance.

    The original token must only be delivered to
    the authenticated client.
    """

    session_id: int
    user_id: int
    created_at: datetime
    expires_at: datetime
    token: str = field(repr=False)


def issue_session(
    db: Session,
    *,
    user_id: int,
) -> IssuedSession:
    """Create a session for an authenticated analyst.

    Internal service operation only.
    The caller must first authenticate credentials.

    This operation flushes the session record but
    does not commit the transaction.
    """

    user = db.get(
        User,
        user_id,
        populate_existing=True,
    )

    if user is None or not user.is_active:
        raise InvalidCredentialsError(
            "Invalid email or password"
        )

    created_at = utc_now()

    expires_at = created_at + timedelta(
        seconds=settings.auth_session_ttl_seconds
    )

    token = generate_session_token()

    token_hash = hash_session_token(token)

    session = AuthSession(
        user_id=user.id,
        token_hash=token_hash,
        created_at=created_at,
        expires_at=expires_at,
        last_seen_at=created_at,
        revoked_at=None,
        revocation_reason=None,
    )

    db.add(session)

    db.flush()

    return IssuedSession(
        session_id=session.id,
        user_id=user.id,
        created_at=created_at,
        expires_at=expires_at,
        token=token,
    )



class InvalidSessionError(ValueError):
    """Raised when a session cannot authenticate a request."""


@dataclass(frozen=True)
class AuthenticatedSession:
    """Safe identity returned after session authentication."""

    session_id: int
    analyst: AuthenticatedAnalyst
    created_at: datetime
    expires_at: datetime


def authenticate_session(
    db: Session,
    *,
    token: str,
) -> AuthenticatedSession:
    """Authenticate an analyst using an existing session.

    This operation is read-only. It does not extend
    expiration, update activity timestamps, or commit
    database changes.
    """

    if not is_valid_session_token(token):
        raise InvalidSessionError(
            "Invalid or expired session"
        )

    token_hash = hash_session_token(token)

    statement = (
        select(AuthSession, User)
        .join(
            User,
            AuthSession.user_id == User.id,
        )
        .where(
            AuthSession.token_hash == token_hash
        )
        .execution_options(
            populate_existing=True
        )
    )

    record = db.execute(
        statement
    ).one_or_none()

    if record is None:
        raise InvalidSessionError(
            "Invalid or expired session"
        )

    session, user = record

    reference_time = utc_now()

    if (
        not session.is_usable_at(reference_time)
        or not user.is_active
    ):
        raise InvalidSessionError(
            "Invalid or expired session"
        )

    return AuthenticatedSession(
        session_id=session.id,
        analyst=AuthenticatedAnalyst(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            is_active=user.is_active,
        ),
        created_at=session.created_at,
        expires_at=session.expires_at,
    )



@dataclass(frozen=True)
class SessionRevocationResult:
    """Result of an attempted session revocation."""

    revoked: bool
    session_id: int | None = None
    user_id: int | None = None
    revoked_at: datetime | None = None


def revoke_session(
    db: Session,
    *,
    token: str | None,
) -> SessionRevocationResult:
    """Revoke an existing authentication session.

    Missing, malformed, unknown, expired, and already
    revoked sessions are treated as safe no-ops.

    Only the session associated with the supplied
    token is revoked.

    The caller owns the database transaction.
    """

    if not is_valid_session_token(token):
        return SessionRevocationResult(
            revoked=False
        )

    token_hash = hash_session_token(token)

    reference_time = utc_now()

    statement = (
        update(AuthSession)
        .where(
            AuthSession.token_hash == token_hash,
            AuthSession.revoked_at.is_(None),
            AuthSession.created_at <= reference_time,
            AuthSession.expires_at > reference_time,
            AuthSession.last_seen_at <= reference_time,
        )
        .values(
            revoked_at=reference_time,
            revocation_reason="logout",
        )
        .returning(
            AuthSession.id,
            AuthSession.user_id,
        )
    )

    record = db.execute(
        statement
    ).one_or_none()

    if record is None:
        return SessionRevocationResult(
            revoked=False
        )

    session_id, user_id = record

    return SessionRevocationResult(
        revoked=True,
        session_id=session_id,
        user_id=user_id,
        revoked_at=reference_time,
    )



@dataclass(frozen=True)
class LoginResult:
    """Successful login result for the HTTP layer."""

    analyst: AuthenticatedAnalyst
    session: IssuedSession = field(repr=False)


def login(
    db: Session,
    *,
    email: str,
    password: str,
) -> LoginResult:
    """Authenticate, issue a session, and record an audit.

    This operation owns its database transaction.
    It requires a session without an active transaction.

    Failed credential attempts are audited before
    the generic authentication error is raised.
    """

    result: LoginResult | None = None

    with db.begin():
        try:
            analyst = authenticate_credentials(
                db,
                email=email,
                password=password,
            )

        except InvalidCredentialsError:
            db.add(
                AuditLog(
                    user_id=None,
                    action="AUTH_LOGIN_FAILED",
                    entity_type="authentication",
                    entity_id="unknown",
                    reason="invalid_credentials",
                )
            )

        else:
            issued = issue_session(
                db,
                user_id=analyst.id,
            )

            db.add(
                AuditLog(
                    user_id=analyst.id,
                    action="AUTH_LOGIN_SUCCESS",
                    entity_type="auth_session",
                    entity_id=str(issued.session_id),
                    after_values={
                        "session_id": issued.session_id,
                        "user_id": analyst.id,
                        "expires_at": (
                            issued.expires_at.isoformat()
                        ),
                    },
                )
            )

            result = LoginResult(
                analyst=analyst,
                session=issued,
            )

    if result is None:
        raise InvalidCredentialsError(
            "Invalid email or password"
        )

    return result


def logout(
    db: Session,
    *,
    token: str | None,
) -> SessionRevocationResult:
    """Revoke a session and record its logout audit.

    This operation owns its database transaction.
    It requires a session without an active transaction.

    Repeated or invalid logout requests are safe
    no-ops and do not create duplicate audit events.
    """

    with db.begin():
        result = revoke_session(
            db,
            token=token,
        )

        if result.revoked:
            db.add(
                AuditLog(
                    user_id=result.user_id,
                    action="AUTH_LOGOUT",
                    entity_type="auth_session",
                    entity_id=str(result.session_id),
                    reason="logout",
                    after_values={
                        "session_id": result.session_id,
                        "revoked_at": (
                            result.revoked_at.isoformat()
                        ),
                    },
                )
            )

    return result
