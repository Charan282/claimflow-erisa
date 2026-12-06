"""Prioritized analyst work queue."""

from collections import Counter
from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.enums import ClaimStatus
from app.models import Account, Claim, Payment
from app.services.financial import calculate_financial_summary


DEADLINE_BUCKETS = (
    "overdue",
    "due_today",
    "due_soon",
    "due_later",
    "future",
    "unknown",
)


@dataclass(frozen=True)
class QueueItem:
    claim_id: int
    account_id: str
    claim_number: str
    hospital_name: str
    payer_name: str | None
    status: str
    expected_amount_cents: int
    recovered_amount_cents: int
    outstanding_amount_cents: int
    payment_count: int
    appeal_deadline: date | None
    days_remaining: int | None
    deadline_bucket: str
    next_follow_up: date | None
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class QueueSummary:
    eligible_claims: int
    outstanding_amount_cents: int
    overdue: int
    due_today: int
    due_soon: int
    due_later: int
    future: int
    unknown: int
    paid_status_discrepancies: int


@dataclass(frozen=True)
class QueueResult:
    as_of: date
    summary: QueueSummary
    items: tuple[QueueItem, ...]
    total: int
    offset: int
    limit: int


def classify_deadline(
    deadline: date | None,
    as_of: date,
) -> tuple[str, int | None]:
    """Classify appeal urgency using calendar days."""

    if deadline is None:
        return "unknown", None

    remaining = (deadline - as_of).days

    if remaining < 0:
        return "overdue", remaining

    if remaining == 0:
        return "due_today", remaining

    if remaining <= 7:
        return "due_soon", remaining

    if remaining <= 30:
        return "due_later", remaining

    return "future", remaining


def queue_sort_key(item: QueueItem):
    """Known deadlines first, then money and stable identity."""

    return (
        item.appeal_deadline is None,
        item.appeal_deadline or date.max,
        -item.outstanding_amount_cents,
        item.claim_id,
    )


def build_queue_item(
    claim: Claim,
    hospital_name: str,
    recovered_amount_cents: int,
    payment_count: int,
    as_of: date,
) -> QueueItem | None:

    if claim.is_finally_denied:
        return None

    financial = calculate_financial_summary(
        expected_amount_cents=claim.expected_amount_cents,
        recovered_amount_cents=recovered_amount_cents,
        payment_count=payment_count,
    )

    if financial.outstanding_amount_cents == 0:
        return None

    warnings = []

    try:
        deadline = claim.appeal_deadline
    except OverflowError:
        deadline = None
        warnings.append("INVALID_APPEAL_DEADLINE")

    # An inconsistent receipt date cannot establish
    # a reliable appeal deadline.
    if (
        claim.denial_received_date is not None
        and claim.denial_received_date < claim.denial_date
    ):
        deadline = None

    bucket, remaining = classify_deadline(
        deadline,
        as_of,
    )

    if deadline is None:
        warnings.append("UNKNOWN_APPEAL_DEADLINE")

    if not claim.payer_name:
        warnings.append("MISSING_PAYER")

    if (
        claim.denial_received_date is not None
        and claim.denial_received_date < claim.denial_date
    ):
        warnings.append("INCONSISTENT_DENIAL_DATES")

    if claim.status == ClaimStatus.PAID.value:
        warnings.append("PAID_STATUS_DISCREPANCY")

    return QueueItem(
        claim_id=claim.id,
        account_id=claim.account_id,
        claim_number=claim.claim_number,
        hospital_name=hospital_name,
        payer_name=claim.payer_name,
        status=claim.status,
        expected_amount_cents=financial.expected_amount_cents,
        recovered_amount_cents=financial.recovered_amount_cents,
        outstanding_amount_cents=financial.outstanding_amount_cents,
        payment_count=financial.payment_count,
        appeal_deadline=deadline,
        days_remaining=remaining,
        deadline_bucket=bucket,
        next_follow_up=claim.next_follow_up,
        warnings=tuple(warnings),
    )


def summarize_queue(
    items: list[QueueItem],
) -> QueueSummary:

    buckets = Counter(
        item.deadline_bucket for item in items
    )

    return QueueSummary(
        eligible_claims=len(items),
        outstanding_amount_cents=sum(
            item.outstanding_amount_cents
            for item in items
        ),
        overdue=buckets["overdue"],
        due_today=buckets["due_today"],
        due_soon=buckets["due_soon"],
        due_later=buckets["due_later"],
        future=buckets["future"],
        unknown=buckets["unknown"],
        paid_status_discrepancies=sum(
            "PAID_STATUS_DISCREPANCY" in item.warnings
            for item in items
        ),
    )


def get_claim_queue(
    db: Session,
    *,
    as_of: date | None = None,
    search: str | None = None,
    status: str | None = None,
    deadline_bucket: str | None = None,
    account_id: str | None = None,
    offset: int = 0,
    limit: int = 25,
    sort_by: str = "priority",
) -> QueueResult:
    """Retrieve and prioritize eligible claims."""

    if offset < 0 or not 1 <= limit <= 100:
        raise ValueError("Invalid pagination")

    if (
        deadline_bucket is not None
        and deadline_bucket not in DEADLINE_BUCKETS
    ):
        raise ValueError("Invalid deadline bucket")

    if sort_by not in ("priority", "outstanding"):
        raise ValueError("Invalid queue sorting mode")

    as_of = as_of or date.today()

    payment_totals = (
        select(
            Payment.claim_id.label("claim_id"),
            func.sum(
                Payment.amount_cents
            ).label("recovered"),
            func.count(
                Payment.id
            ).label("payment_count"),
        )
        .group_by(Payment.claim_id)
        .subquery()
    )

    statement = (
        select(
            Claim,
            Account.hospital_name,
            func.coalesce(payment_totals.c.recovered, 0),
            func.coalesce(payment_totals.c.payment_count, 0),
        )
        .join(
            Account,
            Account.account_id == Claim.account_id,
        )
        .outerjoin(
            payment_totals,
            payment_totals.c.claim_id == Claim.id,
        )
        .where(
            Claim.status != ClaimStatus.DENIED_FINAL.value
        )
    )

    items = []

    for claim, hospital, recovered, count in db.execute(
        statement
    ):
        item = build_queue_item(
            claim,
            hospital,
            recovered,
            count,
            as_of,
        )

        if item is not None:
            items.append(item)

    summary = summarize_queue(items)

    if search and search.strip():
        query = search.strip().casefold()

        items = [
            item for item in items
            if any(
                query in value.casefold()
                for value in (
                    item.claim_number,
                    item.account_id,
                    item.hospital_name,
                    item.payer_name or "",
                )
            )
        ]

    if status is not None:
        items = [
            item for item in items
            if item.status == status
        ]

    if deadline_bucket is not None:
        items = [
            item for item in items
            if item.deadline_bucket == deadline_bucket
        ]

    if account_id is not None:
        items = [
            item for item in items
            if item.account_id == account_id
        ]

    if sort_by == "outstanding":
        items.sort(
            key=lambda item: (
                -item.outstanding_amount_cents,
                *queue_sort_key(item),
            )
        )
    else:
        items.sort(key=queue_sort_key)

    return QueueResult(
        as_of=as_of,
        summary=summary,
        items=tuple(items[offset:offset + limit]),
        total=len(items),
        offset=offset,
        limit=limit,
    )
