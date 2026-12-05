
from datetime import datetime

from sqlalchemy import CheckConstraint, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import UTCDateTime, utc_now


class Account(Base):
    """Hospital account receiving claims recovery services."""

    __tablename__ = "accounts"

    __table_args__ = (
        CheckConstraint(
            "length(trim(account_id)) > 0",
            name="account_id_not_empty",
        ),
        CheckConstraint(
            "account_id = trim(account_id)",
            name="account_id_normalized",
        ),
        CheckConstraint(
            "length(trim(hospital_name)) > 0",
            name="hospital_name_not_empty",
        ),
        CheckConstraint(
            "length(trim(city)) > 0",
            name="city_not_empty",
        ),
        CheckConstraint(
            "length(trim(state)) > 0",
            name="state_not_empty",
        ),
    )

    account_id: Mapped[str] = mapped_column(
        String(100),
        primary_key=True,
    )

    hospital_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    city: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    state: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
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
