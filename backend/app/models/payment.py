from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import UTCDateTime, utc_now


class Payment(Base):
    """Actual payment received against a claim."""

    __tablename__ = "payments"

    __table_args__ = (
        UniqueConstraint(
            "claim_id",
            "reference",
            name="uq_payments_claim_reference",
        ),
        CheckConstraint(
            "amount_cents > 0",
            name="positive_payment_amount",
        ),
        CheckConstraint(
            "length(trim(reference)) > 0",
            name="reference_not_empty",
        ),
        CheckConstraint(
            "reference = trim(reference)",
            name="reference_normalized",
        ),
        Index(
            "ix_payments_payment_date",
            "payment_date",
        ),
        Index(
            "ix_payments_claim_date",
            "claim_id",
            "payment_date",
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

    payment_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
    )

    amount_cents: Mapped[int] = mapped_column(
        nullable=False,
    )

    reference: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    import_run_id: Mapped[int] = mapped_column(
        ForeignKey(
            "import_runs.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        default=utc_now,
    )
