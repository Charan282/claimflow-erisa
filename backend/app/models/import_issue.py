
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

from app.core.enums import (
    IssueResolutionStatus,
    IssueSeverity,
)
from app.db.base import Base
from app.db.types import UTCDateTime, utc_now


class ImportIssue(Base):
    """Records a validation or reconciliation issue."""

    __tablename__ = "import_issues"

    __table_args__ = (
        CheckConstraint(
            "row_number IS NULL OR row_number >= 1",
            name="valid_row_number",
        ),
        CheckConstraint(
            "length(trim(error_code)) > 0",
            name="error_code_not_empty",
        ),
        CheckConstraint(
            "length(trim(message)) > 0",
            name="message_not_empty",
        ),
        CheckConstraint(
            "severity IN ('warning', 'error')",
            name="valid_severity",
        ),
        CheckConstraint(
            "resolution_status IN "
            "('unresolved', 'resolved')",
            name="valid_resolution_status",
        ),
        CheckConstraint(
            "(resolution_status = 'unresolved' AND "
            "resolved_at IS NULL AND resolved_by IS NULL) "
            "OR "
            "(resolution_status = 'resolved' AND "
            "resolved_at IS NOT NULL AND "
            "resolved_by IS NOT NULL AND "
            "resolution_note IS NOT NULL AND "
            "length(trim(resolution_note)) > 0)",
            name="resolution_requires_audit_details",
        ),
        CheckConstraint(
            "resolved_at IS NULL OR "
            "resolved_at >= created_at",
            name="valid_resolution_timestamp",
        ),
        Index(
            "ix_import_issues_run_row",
            "import_run_id",
            "row_number",
        ),
        Index(
            "ix_import_issues_resolution_status",
            "resolution_status",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    import_run_id: Mapped[int] = mapped_column(
        ForeignKey(
            "import_runs.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    row_number: Mapped[int | None] = mapped_column(
        nullable=True,
    )

    error_code: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    message: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    severity: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default=IssueSeverity.ERROR.value,
        server_default=IssueSeverity.ERROR.value,
    )

    source_payload: Mapped[dict[str, Any] | None] = (
        mapped_column(
            JSON(none_as_null=True),
            nullable=True,
        )
    )

    resolution_status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default=IssueResolutionStatus.UNRESOLVED.value,
        server_default=(
            IssueResolutionStatus.UNRESOLVED.value
        ),
    )

    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        default=utc_now,
    )

    resolved_at: Mapped[datetime | None] = mapped_column(
        UTCDateTime(),
        nullable=True,
    )

    resolved_by: Mapped[int | None] = mapped_column(
        ForeignKey(
            "users.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
    )

    resolution_note: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
