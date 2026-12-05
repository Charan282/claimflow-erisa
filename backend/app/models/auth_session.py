"""Persistent authentication sessions."""

from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import UTCDateTime, utc_now


class AuthSession(Base):
    """Server-side authenticated user session."""

    __tablename__ = "auth_sessions"

    __table_args__ = (
        CheckConstraint(
            "length(token_hash) = 64",
            name="valid_token_hash_length",
        ),
        CheckConstraint(
            "token_hash NOT GLOB '*[^0-9a-f]*'",
            name="valid_token_hash_format",
        ),
        CheckConstraint(
            "expires_at > created_at",
            name="valid_expiration",
        ),
        CheckConstraint(
            "last_seen_at >= created_at",
            name="valid_last_seen_start",
        ),
        CheckConstraint(
            "last_seen_at < expires_at",
            name="valid_last_seen_expiration",
        ),
        CheckConstraint(
            "revoked_at IS NULL "
            "OR revoked_at >= created_at",
            name="valid_revocation_time",
        ),
        CheckConstraint(
            "revoked_at IS NULL "
            "OR last_seen_at <= revoked_at",
            name="valid_last_seen_revocation",
        ),
        CheckConstraint(
            "("
            "revoked_at IS NULL "
            "AND revocation_reason IS NULL"
            ") OR ("
            "revoked_at IS NOT NULL "
            "AND revocation_reason IS NOT NULL "
            "AND length(trim(revocation_reason)) > 0"
            ")",
            name="valid_revocation_state",
        ),
        Index(
            "ix_auth_sessions_user_expiration",
            "user_id",
            "expires_at",
        ),
        Index(
            "ix_auth_sessions_expires_at",
            "expires_at",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey(
            "users.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    token_hash: Mapped[str] = mapped_column(
        String(64),
        unique=True,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        default=utc_now,
    )

    expires_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
    )

    revoked_at: Mapped[datetime | None] = mapped_column(
        UTCDateTime(),
        nullable=True,
    )

    revocation_reason: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    last_seen_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
    )

    @property
    def is_revoked(self) -> bool:
        """Return whether the session has been revoked."""

        return self.revoked_at is not None

    def is_expired_at(
        self,
        reference_time: datetime,
    ) -> bool:
        """Return whether the session has expired."""

        return reference_time >= self.expires_at

    def is_usable_at(
        self,
        reference_time: datetime,
    ) -> bool:
        """Check the session's temporal and revocation state."""

        return (
            self.created_at <= reference_time
            and not self.is_revoked
            and not self.is_expired_at(reference_time)
        )
