from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.enums import ActivityType
from app.db.base import Base
from app.db.types import UTCDateTime, utc_now


VALID_ACTIVITY_TYPES = ", ".join(
    f"'{activity_type.value}'"
    for activity_type in ActivityType
)


class Activity(Base):
    """Original communication or analyst observation."""

    __tablename__ = "activities"

    __table_args__ = (
        CheckConstraint(
            f"activity_type IN ({VALID_ACTIVITY_TYPES})",
            name="valid_activity_type",
        ),
        CheckConstraint(
            "length(trim(author_name)) > 0",
            name="author_name_not_empty",
        ),
        CheckConstraint(
            "length(trim(note)) > 0",
            name="note_not_empty",
        ),
        CheckConstraint(
            "source_fingerprint IS NULL "
            "OR length(source_fingerprint) = 64",
            name="valid_source_fingerprint_length",
        ),
        CheckConstraint(
            "("
            "import_run_id IS NOT NULL "
            "AND source_fingerprint IS NOT NULL"
            ") OR ("
            "import_run_id IS NULL "
            "AND source_fingerprint IS NULL "
            "AND user_id IS NOT NULL"
            ")",
            name="valid_activity_source",
        ),
        Index(
            "ix_activities_claim_date",
            "claim_id",
            "activity_date",
        ),
        Index(
            "ix_activities_user_id",
            "user_id",
        ),
        Index(
            "ix_activities_import_run_id",
            "import_run_id",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    claim_id: Mapped[int] = mapped_column(
        ForeignKey(
            "claims.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    activity_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
    )

    activity_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    author_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    user_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "users.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
    )

    note: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    source_fingerprint: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        unique=True,
    )

    import_run_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "import_runs.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        default=utc_now,
    )

    @property
    def is_imported(self) -> bool:
        return self.import_run_id is not None

    @property
    def is_manual(self) -> bool:
        return self.import_run_id is None
