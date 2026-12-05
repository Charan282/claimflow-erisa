"""Analyst account creation service."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.analyst_validation import (
    normalize_email,
    normalize_full_name,
)
from app.core.security import (
    hash_password,
    validate_password,
)
from app.models import AuditLog, User


class AnalystAlreadyExistsError(ValueError):
    """Raised when an analyst email already exists."""


@dataclass(frozen=True)
class CreatedAnalyst:
    """Safe result returned after analyst creation."""

    id: int
    email: str
    full_name: str
    is_active: bool


def create_analyst(
    db: Session,
    *,
    email: str,
    full_name: str,
    password: str,
) -> CreatedAnalyst:
    """Create an analyst and audit event atomically.

    This operation owns its database transaction.
    Call it using a dedicated database session.
    """

    normalized_email = normalize_email(email)

    normalized_name = normalize_full_name(
        full_name
    )

    validate_password(password)

    if db.in_transaction():
        raise RuntimeError(
            "Analyst creation requires a dedicated "
            "session without an active transaction"
        )

    try:
        with db.begin():
            existing_user_id = db.scalar(
                select(User.id).where(
                    User.email == normalized_email
                )
            )

            if existing_user_id is not None:
                raise AnalystAlreadyExistsError(
                    "An analyst with this email "
                    "already exists"
                )

            password_hash = hash_password(password)

            user = User(
                email=normalized_email,
                full_name=normalized_name,
                password_hash=password_hash,
                is_active=True,
            )

            db.add(user)

            # Obtain the generated user ID.
            db.flush()

            audit = AuditLog(
                user_id=None,
                action="ANALYST_CREATED",
                entity_type="user",
                entity_id=str(user.id),
                before_values=None,
                after_values={
                    "user_id": user.id,
                    "is_active": user.is_active,
                },
                reason="Created through analyst provisioning",
            )

            db.add(audit)

            result = CreatedAnalyst(
                id=user.id,
                email=user.email,
                full_name=user.full_name,
                is_active=user.is_active,
            )

        return result

    except IntegrityError:
        # Handle a possible concurrent duplicate
        # account creation attempt.
        with db.begin():
            existing_user_id = db.scalar(
                select(User.id).where(
                    User.email == normalized_email
                )
            )

        if existing_user_id is not None:
            raise AnalystAlreadyExistsError(
                "An analyst with this email "
                "already exists"
            ) from None

        raise
