"""Import actual payments without double-counting recovery."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Claim, Payment

from app.services.imports.normalization import (
    MAX_AMOUNT_CENTS,
    normalize_text,
    normalize_date,
    normalize_money_cents,
)

from app.services.imports.parser import CSVRow

from app.services.imports.results import (
    RowOutcome,
    RowRejectedError,
)


def import_payment(
    db: Session,
    *,
    row: CSVRow,
    import_run_id: int,
) -> RowOutcome:
    """Insert a validated payment or identify a duplicate."""

    values = row.values

    account_id = normalize_text(
        values.get("account_id"),
        max_length=100,
    )

    claim_number = normalize_text(
        values.get("claim_number"),
        max_length=100,
    )

    payment_date = normalize_date(
        values.get("payment_date"),
    )

    amount_cents = normalize_money_cents(
        values.get("amount"),
        allow_zero=False,
    )

    reference = normalize_text(
        values.get("reference"),
        max_length=150,
    )

    claim = db.scalar(
        select(Claim).where(
            Claim.account_id == account_id,
            Claim.claim_number == claim_number,
        )
    )

    if claim is None:
        raise RowRejectedError(
            "UNMATCHED_PAYMENT",
            "Payment references an unknown claim",
        )

    existing = db.scalar(
        select(Payment).where(
            Payment.claim_id == claim.id,
            Payment.reference == reference,
        )
    )

    if existing is not None:
        if (
            existing.amount_cents == amount_cents
            and existing.payment_date == payment_date
        ):
            return RowOutcome.SKIPPED

        raise RowRejectedError(
            "PAYMENT_REFERENCE_CONFLICT",
            "Payment reference has conflicting amount or date",
        )

    recovered = db.scalar(
        select(
            func.coalesce(
                func.sum(Payment.amount_cents),
                0,
            )
        ).where(
            Payment.claim_id == claim.id
        )
    )

    if recovered > MAX_AMOUNT_CENTS - amount_cents:
        raise RowRejectedError(
            "PAYMENT_TOTAL_OVERFLOW",
            "Claim payment total exceeds supported range",
        )

    db.add(
        Payment(
            claim_id=claim.id,
            payment_date=payment_date,
            amount_cents=amount_cents,
            reference=reference,
            import_run_id=import_run_id,
        )
    )

    db.flush()

    return RowOutcome.INSERTED
