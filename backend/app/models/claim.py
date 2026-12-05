
from datetime import date, datetime, timedelta

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.enums import ClaimStatus
from app.db.base import Base
from app.db.types import UTCDateTime, utc_now


VALID_CLAIM_STATUSES = ", ".join(
    f"'{status.value}'" for status in ClaimStatus
)


class Claim(Base):
    """Current claim snapshot and analyst workflow."""

    __tablename__ = "claims"

    __table_args__ = (
        UniqueConstraint(
            "account_id",
            "claim_number",
            name="uq_claims_account_claim_number",
        ),
        CheckConstraint(
            "length(trim(claim_number)) > 0",
            name="claim_number_not_empty",
        ),
        CheckConstraint(
            "claim_number = trim(claim_number)",
            name="claim_number_normalized",
        ),
        CheckConstraint(
            "length(trim(patient_ref)) > 0",
            name="patient_ref_not_empty",
        ),
        CheckConstraint(
            "payer_name IS NULL OR "
            "length(trim(payer_name)) > 0",
            name="payer_name_not_empty",
        ),
        CheckConstraint(
            "billed_amount_cents >= 0",
            name="nonnegative_billed_amount",
        ),
        CheckConstraint(
            "expected_amount_cents >= 0",
            name="nonnegative_expected_amount",
        ),
        CheckConstraint(
            f"source_status IN ({VALID_CLAIM_STATUSES})",
            name="valid_source_status",
        ),
        CheckConstraint(
            f"status IN ({VALID_CLAIM_STATUSES})",
            name="valid_workflow_status",
        ),
        Index(
            "ix_claims_status_denial_received",
            "status",
            "denial_received_date",
        ),
        Index(
            "ix_claims_payer_name",
            "payer_name",
        ),
        Index(
            "ix_claims_next_follow_up",
            "next_follow_up",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    account_id: Mapped[str] = mapped_column(
        ForeignKey(
            "accounts.account_id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    claim_number: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    patient_ref: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    payer_name: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    date_of_service: Mapped[date] = mapped_column(
        Date,
        nullable=False,
    )

    billed_amount_cents: Mapped[int] = mapped_column(
        nullable=False,
    )

    expected_amount_cents: Mapped[int] = mapped_column(
        nullable=False,
    )

    denial_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
    )

    denial_received_date: Mapped[date | None] = (
        mapped_column(
            Date,
            nullable=True,
        )
    )

    denial_reason: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    source_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default=ClaimStatus.NEW.value,
        server_default=ClaimStatus.NEW.value,
    )

    next_follow_up: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )

    source_created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
    )

    workflow_updated_at: Mapped[datetime | None] = (
        mapped_column(
            UTCDateTime(),
            nullable=True,
        )
    )

    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        default=utc_now,
    )

    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )

    @property
    def appeal_deadline(self) -> date | None:
        """Calculate the deadline from denial receipt."""

        if self.denial_received_date is None:
            return None

        return self.denial_received_date + timedelta(
            days=180
        )

    @property
    def has_unknown_deadline(self) -> bool:
        """Identify claims missing a denial receipt date."""

        return self.denial_received_date is None

    @property
    def is_finally_denied(self) -> bool:
        """Identify claims closed by final denial."""

        return self.status == ClaimStatus.DENIED_FINAL.value
