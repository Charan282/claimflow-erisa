
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.enums import DatasetType, ImportStatus
from app.db.base import Base
from app.db.types import UTCDateTime, utc_now


class ImportRun(Base):
    """Tracks a single dataset import attempt."""

    __tablename__ = "import_runs"

    __table_args__ = (
        CheckConstraint(
            "dataset_type IN "
            "('accounts', 'claims', 'payments', 'activities')",
            name="valid_dataset_type",
        ),
        CheckConstraint(
            "status IN "
            "('pending', 'processing', 'completed', "
            "'completed_with_issues', 'failed')",
            name="valid_status",
        ),
        CheckConstraint(
            "length(trim(filename)) > 0",
            name="filename_not_empty",
        ),
        CheckConstraint(
            "length(file_hash) = 64",
            name="valid_file_hash_length",
        ),
        CheckConstraint(
            "total_rows >= 0 AND "
            "inserted_rows >= 0 AND "
            "updated_rows >= 0 AND "
            "skipped_rows >= 0 AND "
            "rejected_rows >= 0",
            name="nonnegative_row_counts",
        ),
        CheckConstraint(
            "inserted_rows + updated_rows + "
            "skipped_rows + rejected_rows <= total_rows",
            name="processed_rows_within_total",
        ),
        CheckConstraint(
            "status NOT IN "
            "('completed', 'completed_with_issues') OR "
            "inserted_rows + updated_rows + "
            "skipped_rows + rejected_rows = total_rows",
            name="completed_row_reconciliation",
        ),
        CheckConstraint(
            "status NOT IN "
            "('completed', 'completed_with_issues', 'failed') "
            "OR completed_at IS NOT NULL",
            name="terminal_status_requires_timestamp",
        ),
        CheckConstraint(
            "completed_at IS NULL OR "
            "completed_at >= started_at",
            name="valid_completion_timestamp",
        ),
        Index(
            "ix_import_runs_dataset_started",
            "dataset_type",
            "started_at",
        ),
        Index(
            "ix_import_runs_file_hash",
            "file_hash",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    dataset_type: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    filename: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    file_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    imported_by: Mapped[int] = mapped_column(
        ForeignKey(
            "users.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default=ImportStatus.PENDING.value,
        server_default=ImportStatus.PENDING.value,
    )

    total_rows: Mapped[int] = mapped_column(
        nullable=False,
        default=0,
        server_default=text("0"),
    )

    inserted_rows: Mapped[int] = mapped_column(
        nullable=False,
        default=0,
        server_default=text("0"),
    )

    updated_rows: Mapped[int] = mapped_column(
        nullable=False,
        default=0,
        server_default=text("0"),
    )

    skipped_rows: Mapped[int] = mapped_column(
        nullable=False,
        default=0,
        server_default=text("0"),
    )

    rejected_rows: Mapped[int] = mapped_column(
        nullable=False,
        default=0,
        server_default=text("0"),
    )

    started_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        default=utc_now,
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        UTCDateTime(),
        nullable=True,
    )

    @property
    def processed_rows(self) -> int:
        """Return the number of classified source rows."""

        return (
            self.inserted_rows
            + self.updated_rows
            + self.skipped_rows
            + self.rejected_rows
        )

    @property
    def remaining_rows(self) -> int:
        """Return the number of unprocessed source rows."""

        return self.total_rows - self.processed_rows
