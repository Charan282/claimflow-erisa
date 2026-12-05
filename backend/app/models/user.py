
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, String
from sqlalchemy import text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import UTCDateTime, utc_now


class User(Base):
    """Authenticated ClaimFlow application user."""

    __tablename__ = "users"

    __table_args__ = (
        CheckConstraint(
            "length(trim(email)) > 0",
            name="email_not_empty",
        ),
        CheckConstraint(
            "length(trim(full_name)) > 0",
            name="full_name_not_empty",
        ),
        CheckConstraint(
            "length(trim(password_hash)) > 0",
            name="password_hash_not_empty",
        ),
        CheckConstraint(
            "email = lower(trim(email))",
            name="email_normalized",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    email: Mapped[str] = mapped_column(
        String(254),
        unique=True,
        nullable=False,
    )

    full_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    password_hash: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("1"),
    )

    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        default=utc_now,
    )
