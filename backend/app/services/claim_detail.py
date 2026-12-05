"""Read-only claim details, lookup and historical records."""

from collections import defaultdict
from datetime import date

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import (
    Account,
    Activity,
    ActivityCorrection,
    Claim,
    ClaimVersion,
    Payment,
)
from app.schemas.claim_detail import (
    ActivityCorrectionResponse,
    ActivityResponse,
    ClaimDetailResponse,
    ClaimLookupItem,
    ClaimVersionResponse,
    FinancialResponse,
    PaginatedResponse,
    PaymentResponse,
)
from app.services.financial import (
    get_claim_financial_summary,
)


class ClaimNotFoundError(LookupError):
    """The requested internal claim ID does not exist."""


def require_claim(
    db: Session,
    claim_id: int,
) -> Claim:
    claim = db.get(Claim, claim_id)

    if claim is None:
        raise ClaimNotFoundError("Claim not found")

    return claim


def get_claim_detail(
    db: Session,
    claim_id: int,
    *,
    as_of: date | None = None,
) -> ClaimDetailResponse:

    as_of = as_of or date.today()

    claim = require_claim(db, claim_id)
    account = db.get(Account, claim.account_id)

    financial = get_claim_financial_summary(
        db,
        claim_id,
    )

    if account is None or financial is None:
        raise RuntimeError(
            "Claim data integrity violation"
        )

    warnings = []
    deadline = None

    if claim.payer_name is None:
        warnings.append("MISSING_PAYER")

    if claim.denial_received_date is None:
        warnings.append("UNKNOWN_APPEAL_DEADLINE")

    elif claim.denial_received_date < claim.denial_date:
        warnings.append("INCONSISTENT_DENIAL_DATES")

    else:
        try:
            deadline = claim.appeal_deadline
        except OverflowError:
            warnings.append("INVALID_APPEAL_DEADLINE")

    if (
        claim.status == "Paid"
        and financial.outstanding_amount_cents > 0
    ):
        warnings.append("PAID_STATUS_DISCREPANCY")

    if financial.overpayment_amount_cents > 0:
        warnings.append("OVERPAYMENT")

    activity_count = db.scalar(
        select(func.count(Activity.id))
        .where(Activity.claim_id == claim_id)
    )

    version_count = db.scalar(
        select(func.count(ClaimVersion.id))
        .where(ClaimVersion.claim_id == claim_id)
    )

    return ClaimDetailResponse(
        claim_id=claim.id,
        account_id=claim.account_id,
        hospital_name=account.hospital_name,
        claim_number=claim.claim_number,
        patient_ref=claim.patient_ref,
        payer_name=claim.payer_name,
        date_of_service=claim.date_of_service,
        billed_amount_cents=claim.billed_amount_cents,
        denial_date=claim.denial_date,
        denial_received_date=claim.denial_received_date,
        denial_reason=claim.denial_reason,
        source_status=claim.source_status,
        status=claim.status,
        next_follow_up=claim.next_follow_up,
        source_created_at=claim.source_created_at,
        workflow_updated_at=claim.workflow_updated_at,
        created_at=claim.created_at,
        updated_at=claim.updated_at,
        appeal_deadline=deadline,
        days_remaining=(
            (deadline - as_of).days
            if deadline is not None
            else None
        ),
        deadline_requires_review=deadline is None,
        is_finally_denied=claim.is_finally_denied,
        warnings=warnings,
        financial=FinancialResponse.model_validate(
            financial
        ),
        activity_count=activity_count or 0,
        version_count=version_count or 0,
    )


def lookup_claims(
    db: Session,
    *,
    search: str | None = None,
    status: str | None = None,
    offset: int = 0,
    limit: int = 25,
) -> PaginatedResponse[ClaimLookupItem]:

    totals = (
        select(
            Payment.claim_id.label("claim_id"),
            func.sum(Payment.amount_cents).label(
                "recovered"
            ),
        )
        .group_by(Payment.claim_id)
        .subquery()
    )

    recovered = func.coalesce(
        totals.c.recovered,
        0,
    )

    filters = []

    if search and search.strip():
        term = search.strip()

        filters.append(
            or_(
                Claim.claim_number.icontains(
                    term, autoescape=True
                ),
                Claim.account_id.icontains(
                    term, autoescape=True
                ),
                Account.hospital_name.icontains(
                    term, autoescape=True
                ),
                Claim.payer_name.icontains(
                    term, autoescape=True
                ),
            )
        )

    if status is not None:
        filters.append(Claim.status == status)

    total = db.scalar(
        select(func.count(Claim.id))
        .join(
            Account,
            Account.account_id == Claim.account_id,
        )
        .where(*filters)
    )

    rows = db.execute(
        select(
            Claim,
            Account.hospital_name,
            recovered.label("recovered"),
        )
        .join(
            Account,
            Account.account_id == Claim.account_id,
        )
        .outerjoin(
            totals,
            totals.c.claim_id == Claim.id,
        )
        .where(*filters)
        .order_by(Claim.id)
        .offset(offset)
        .limit(limit)
    ).all()

    items = [
        ClaimLookupItem(
            claim_id=claim.id,
            account_id=claim.account_id,
            hospital_name=hospital_name,
            claim_number=claim.claim_number,
            payer_name=claim.payer_name,
            status=claim.status,
            expected_amount_cents=(
                claim.expected_amount_cents
            ),
            recovered_amount_cents=amount,
            outstanding_amount_cents=max(
                0,
                claim.expected_amount_cents - amount,
            ),
        )
        for claim, hospital_name, amount in rows
    ]

    return PaginatedResponse[ClaimLookupItem](
        items=items,
        total=total or 0,
        offset=offset,
        limit=limit,
    )


def get_claim_payments(
    db: Session,
    claim_id: int,
    *,
    offset: int = 0,
    limit: int = 25,
) -> PaginatedResponse[PaymentResponse]:

    require_claim(db, claim_id)

    total = db.scalar(
        select(func.count(Payment.id))
        .where(Payment.claim_id == claim_id)
    )

    rows = db.scalars(
        select(Payment)
        .where(Payment.claim_id == claim_id)
        .order_by(
            Payment.payment_date.desc(),
            Payment.id.desc(),
        )
        .offset(offset)
        .limit(limit)
    ).all()

    return PaginatedResponse[PaymentResponse](
        items=[
            PaymentResponse.model_validate(row)
            for row in rows
        ],
        total=total or 0,
        offset=offset,
        limit=limit,
    )


def get_claim_activities(
    db: Session,
    claim_id: int,
    *,
    offset: int = 0,
    limit: int = 25,
) -> PaginatedResponse[ActivityResponse]:

    require_claim(db, claim_id)

    total = db.scalar(
        select(func.count(Activity.id))
        .where(Activity.claim_id == claim_id)
    )

    rows = db.scalars(
        select(Activity)
        .where(Activity.claim_id == claim_id)
        .order_by(
            Activity.activity_date.desc(),
            Activity.id.desc(),
        )
        .offset(offset)
        .limit(limit)
    ).all()

    corrections = defaultdict(list)

    activity_ids = [row.id for row in rows]

    if activity_ids:
        correction_rows = db.scalars(
            select(ActivityCorrection)
            .where(
                ActivityCorrection.activity_id.in_(
                    activity_ids
                )
            )
            .order_by(
                ActivityCorrection.corrected_at,
                ActivityCorrection.id,
            )
        ).all()

        for correction in correction_rows:
            corrections[correction.activity_id].append(
                ActivityCorrectionResponse.model_validate(
                    correction
                )
            )

    items = [
        ActivityResponse(
            id=row.id,
            activity_date=row.activity_date,
            activity_type=row.activity_type,
            author_name=row.author_name,
            note=row.note,
            user_id=row.user_id,
            import_run_id=row.import_run_id,
            created_at=row.created_at,
            is_imported=row.is_imported,
            corrections=corrections[row.id],
        )
        for row in rows
    ]

    return PaginatedResponse[ActivityResponse](
        items=items,
        total=total or 0,
        offset=offset,
        limit=limit,
    )


def get_claim_versions(
    db: Session,
    claim_id: int,
    *,
    offset: int = 0,
    limit: int = 25,
) -> PaginatedResponse[ClaimVersionResponse]:

    claim = require_claim(db, claim_id)

    total = db.scalar(
        select(func.count(ClaimVersion.id))
        .where(ClaimVersion.claim_id == claim_id)
    )

    rows = db.scalars(
        select(ClaimVersion)
        .where(ClaimVersion.claim_id == claim_id)
        .order_by(
            ClaimVersion.source_created_at.desc(),
            ClaimVersion.id.desc(),
        )
        .offset(offset)
        .limit(limit)
    ).all()

    items = [
        ClaimVersionResponse(
            id=row.id,
            source_created_at=row.source_created_at,
            snapshot=row.snapshot,
            import_run_id=row.import_run_id,
            imported_at=row.imported_at,
            is_current=(
                row.source_created_at
                == claim.source_created_at
            ),
        )
        for row in rows
    ]

    return PaginatedResponse[ClaimVersionResponse](
        items=items,
        total=total or 0,
        offset=offset,
        limit=limit,
    )
