from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    ForeignKey,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import UTCDateTime, utc_now


class ClaimVersion(Base):
    """Historical normalized hospital claim snapshot."""

    __tablename__ = "claim_versions"

    __table_args__ = (
        UniqueConstraint(
            "claim_id",
            "source_created_at",
            name="uq_claim_versions_claim_timestamp",
        ),
        CheckConstraint(
            "length(content_hash) = 64",
            name="valid_content_hash_length",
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

    source_created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
    )

    snapshot: Mapped[dict[str, Any]] = mapped_column(
        JSON(none_as_null=True),
        nullable=False,
    )

    content_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    import_run_id: Mapped[int] = mapped_column(
        ForeignKey(
            "import_runs.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    imported_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        default=utc_now,
    )
