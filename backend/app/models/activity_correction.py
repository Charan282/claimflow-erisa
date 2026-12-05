from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    ForeignKey,
    Index,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import UTCDateTime, utc_now


class ActivityCorrection(Base):
    """Auditable correction to an existing activity."""

    __tablename__ = "activity_corrections"

    __table_args__ = (
        CheckConstraint(
            "length(trim(reason)) > 0",
            name="correction_reason_not_empty",
        ),
        Index(
            "ix_activity_corrections_activity_time",
            "activity_id",
            "corrected_at",
            "id",
        ),
        Index(
            "ix_activity_corrections_corrected_by",
            "corrected_by",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    activity_id: Mapped[int] = mapped_column(
        ForeignKey(
            "activities.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    previous_values: Mapped[dict[str, Any]] = mapped_column(
        JSON(none_as_null=True),
        nullable=False,
    )

    corrected_values: Mapped[dict[str, Any]] = mapped_column(
        JSON(none_as_null=True),
        nullable=False,
    )

    reason: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    corrected_by: Mapped[int] = mapped_column(
        ForeignKey(
            "users.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    corrected_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        default=utc_now,
    )
