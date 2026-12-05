from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Claim, Payment


@dataclass(frozen=True)
class FinancialSummary:
    """Calculated financial position of a claim."""

    expected_amount_cents: int
    recovered_amount_cents: int
    outstanding_amount_cents: int
    overpayment_amount_cents: int
    payment_count: int
    recovery_percentage: Decimal | None


def calculate_financial_summary(
    expected_amount_cents: int,
    recovered_amount_cents: int,
    payment_count: int = 0,
) -> FinancialSummary:
    """Calculate recovery metrics without database access."""

    values = {
        "expected_amount_cents": expected_amount_cents,
        "recovered_amount_cents": recovered_amount_cents,
        "payment_count": payment_count,
    }

    for name, value in values.items():
        if type(value) is not int:
            raise TypeError(
                f"{name} must be an integer"
            )

        if value < 0:
            raise ValueError(
                f"{name} cannot be negative"
            )

    outstanding_amount_cents = max(
        0,
        expected_amount_cents - recovered_amount_cents,
    )

    overpayment_amount_cents = max(
        0,
        recovered_amount_cents - expected_amount_cents,
    )

    recovery_percentage = None

    if expected_amount_cents > 0:
        recovery_percentage = (
            Decimal(recovered_amount_cents)
            / Decimal(expected_amount_cents)
            * Decimal("100")
        ).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )

    return FinancialSummary(
        expected_amount_cents=expected_amount_cents,
        recovered_amount_cents=recovered_amount_cents,
        outstanding_amount_cents=outstanding_amount_cents,
        overpayment_amount_cents=overpayment_amount_cents,
        payment_count=payment_count,
        recovery_percentage=recovery_percentage,
    )


def get_claim_financial_summary(
    db: Session,
    claim_id: int,
) -> FinancialSummary | None:
    """Calculate financial recovery from persisted payments."""

    statement = (
        select(
            Claim.expected_amount_cents,
            func.coalesce(
                func.sum(Payment.amount_cents),
                0,
            ).label("recovered_amount_cents"),
            func.count(Payment.id).label("payment_count"),
        )
        .select_from(Claim)
        .outerjoin(
            Payment,
            Payment.claim_id == Claim.id,
        )
        .where(Claim.id == claim_id)
        .group_by(
            Claim.id,
            Claim.expected_amount_cents,
        )
    )

    result = db.execute(statement).one_or_none()

    if result is None:
        return None

    return calculate_financial_summary(
        expected_amount_cents=result.expected_amount_cents,
        recovered_amount_cents=result.recovered_amount_cents,
        payment_count=result.payment_count,
    )
