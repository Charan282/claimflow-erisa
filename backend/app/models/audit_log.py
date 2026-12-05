from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import UTCDateTime, utc_now


class AuditLog(Base):
    """Historical record of an application operation."""

    __tablename__ = "audit_logs"

    __table_args__ = (
        CheckConstraint(
            "length(trim(action)) > 0",
            name="action_not_empty",
        ),
        CheckConstraint(
            "action = trim(action)",
            name="action_normalized",
        ),
        CheckConstraint(
            "length(trim(entity_type)) > 0",
            name="entity_type_not_empty",
        ),
        CheckConstraint(
            "entity_type = trim(entity_type)",
            name="entity_type_normalized",
        ),
        CheckConstraint(
            "length(trim(entity_id)) > 0",
            name="entity_id_not_empty",
        ),
        CheckConstraint(
            "entity_id = trim(entity_id)",
            name="entity_id_normalized",
        ),
        CheckConstraint(
            "reason IS NULL OR length(trim(reason)) > 0",
            name="reason_not_empty",
        ),
        CheckConstraint(
            "action != 'CLAIM_REOPENED' OR "
            "(reason IS NOT NULL "
            "AND length(trim(reason)) > 0 "
            "AND user_id IS NOT NULL)",
            name="claim_reopening_requires_attribution",
        ),
        Index(
            "ix_audit_logs_entity_time",
            "entity_type",
            "entity_id",
            "created_at",
            "id",
        ),
        Index(
            "ix_audit_logs_user_time",
            "user_id",
            "created_at",
        ),
        Index(
            "ix_audit_logs_action_time",
            "action",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    user_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "users.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
    )

    action: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    entity_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    entity_id: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    before_values: Mapped[dict[str, Any] | None] = (
        mapped_column(
            JSON(none_as_null=True),
            nullable=True,
        )
    )

    after_values: Mapped[dict[str, Any] | None] = (
        mapped_column(
            JSON(none_as_null=True),
            nullable=True,
        )
    )

    reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        default=utc_now,
    )

    @property
    def is_system_generated(self) -> bool:
        """Whether the record has no associated user."""
        return self.user_id is None

    @property
    def is_user_generated(self) -> bool:
        """Whether the record has an associated user."""
        return self.user_id is not None
