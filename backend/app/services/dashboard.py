"""Payment-backed recovery analytics."""

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.enums import ClaimStatus
from app.db.types import utc_now
from app.models import Account, Claim, Payment

from app.schemas.dashboard import (
    DashboardFilters,
    DashboardResponse,
    MonthlyRecovery,
    RecoveryGroup,
    RecoveryTotals,
    StatusDistribution,
)

from app.services.financial import (
    calculate_financial_summary,
)


class DashboardValidationError(ValueError):
    pass


def month_start(value: date) -> date:
    return value.replace(day=1)


def next_month(value: date) -> date:
    return (
        value.replace(day=28)
        + timedelta(days=4)
    ).replace(day=1)


def month_sequence(start: date, end: date):
    current = month_start(start)

    while current <= end:
        yield current.strftime("%Y-%m")
        current = next_month(current)


def summarize(rows) -> RecoveryTotals:
    billed = 0
    expected = 0
    recovered = 0
    outstanding = 0
    overpayment = 0
    period_recovered = 0
    payment_count = 0
    period_payment_count = 0

    for row in rows:
        financial = calculate_financial_summary(
            row.expected_amount_cents,
            row.recovered,
            row.payment_count,
        )

        billed += row.billed_amount_cents
        expected += financial.expected_amount_cents
        recovered += financial.recovered_amount_cents
        outstanding += financial.outstanding_amount_cents
        overpayment += financial.overpayment_amount_cents

        period_recovered += row.period_recovered
        payment_count += row.payment_count
        period_payment_count += row.period_payment_count

    percentage = (
        (
            Decimal(recovered)
            * Decimal(100)
            / Decimal(expected)
        ).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )
        if expected
        else None
    )

    return RecoveryTotals(
        claim_count=len(rows),
        billed_amount_cents=billed,
        expected_amount_cents=expected,
        recovered_amount_cents=recovered,
        outstanding_amount_cents=outstanding,
        overpayment_amount_cents=overpayment,
        period_recovered_amount_cents=period_recovered,
        payment_count=payment_count,
        period_payment_count=period_payment_count,
        recovery_percentage=percentage,
    )


def group_recovery(rows, dimension: str):
    groups = defaultdict(list)
    names = {}

    for row in rows:
        if dimension == "hospital":
            key = row.account_id
            name = row.hospital_name
        else:
            key = (
                "unknown:"
                if row.payer_name is None
                else f"payer:{row.payer_name.lower()}"
            )
            name = row.payer_name or "Unknown payer"

        groups[key].append(row)
        if key not in names:
            names[key] = name
        elif dimension == "payer":
            names[key] = min(
                names[key],
                name,
                key=lambda value: (
                    value.isupper(),
                    value.casefold(),
                    value,
                ),
            )

    results = [
        RecoveryGroup(
            key=key,
            name=names[key],
            totals=summarize(items),
        )
        for key, items in groups.items()
    ]

    return sorted(
        results,
        key=lambda item: (
            -item.totals.period_recovered_amount_cents,
            -item.totals.recovered_amount_cents,
            item.name.casefold(),
            item.key,
        ),
    )


def get_dashboard(
    db: Session,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    account_id: str | None = None,
    payer_name: str | None = None,
    as_of: date | None = None,
) -> DashboardResponse:

    today = as_of or utc_now().date()

    end = end_date or today

    if end.year < 1901 or end.year > 9998:
        raise DashboardValidationError(
            "Unsupported reporting date"
        )

    if start_date is not None and start_date.year < 1900:
        raise DashboardValidationError(
            "Unsupported reporting date"
        )

    start = start_date or month_start(
        end.replace(year=end.year - 1)
        if not (end.month == 2 and end.day == 29)
        else end.replace(
            year=end.year - 1,
            day=28,
        )
    )

    if start > end:
        raise DashboardValidationError(
            "Start date must not follow end date"
        )

    if (end - start).days > 3660:
        raise DashboardValidationError(
            "Date range cannot exceed ten years"
        )

    in_period = (
        (Payment.payment_date >= start)
        & (Payment.payment_date <= end)
    )

    payment_summary = (
        select(
            Payment.claim_id.label("claim_id"),
            func.sum(
                Payment.amount_cents
            ).label("recovered"),
            func.count(
                Payment.id
            ).label("payment_count"),
            func.sum(
                case(
                    (in_period, Payment.amount_cents),
                    else_=0,
                )
            ).label("period_recovered"),
            func.sum(
                case(
                    (in_period, 1),
                    else_=0,
                )
            ).label("period_payment_count"),
        )
        .group_by(Payment.claim_id)
        .subquery()
    )

    statement = (
        select(
            Claim.id.label("claim_id"),
            Claim.account_id,
            Account.hospital_name,
            Claim.payer_name,
            Claim.status,
            Claim.billed_amount_cents,
            Claim.expected_amount_cents,
            func.coalesce(
                payment_summary.c.recovered, 0
            ).label("recovered"),
            func.coalesce(
                payment_summary.c.payment_count, 0
            ).label("payment_count"),
            func.coalesce(
                payment_summary.c.period_recovered, 0
            ).label("period_recovered"),
            func.coalesce(
                payment_summary.c.period_payment_count, 0
            ).label("period_payment_count"),
        )
        .join(
            Account,
            Account.account_id == Claim.account_id,
        )
        .outerjoin(
            payment_summary,
            payment_summary.c.claim_id == Claim.id,
        )
    )

    all_rows = db.execute(statement).all()

    rows = [
        row
        for row in all_rows
        if (
            account_id is None
            or row.account_id == account_id
        )
        and (
            payer_name is None
            or (
                payer_name == "unknown:"
                and row.payer_name is None
            )
            or (
                row.payer_name is not None
                and payer_name.lower() == f"payer:{row.payer_name.lower()}"
            )
        )
    ]

    selected_claims = select(Claim.id)

    if account_id is not None:
        selected_claims = selected_claims.where(
            Claim.account_id == account_id
        )

    if payer_name == "unknown:":
        selected_claims = selected_claims.where(
            Claim.payer_name.is_(None)
        )
    elif payer_name is not None:
        if not payer_name.startswith("payer:"):
            raise DashboardValidationError(
                "Invalid payer filter"
            )

        selected_claims = selected_claims.where(
            func.lower(Claim.payer_name) == payer_name[6:].lower()
        )

    month_key = func.substr(
        Payment.payment_date, 1, 7
    )

    monthly_rows = db.execute(
        select(
            month_key.label("month"),
            func.sum(
                Payment.amount_cents
            ).label("recovered"),
            func.count(
                Payment.id
            ).label("payment_count"),
        )
        .where(
            Payment.claim_id.in_(selected_claims),
            Payment.payment_date >= start,
            Payment.payment_date <= end,
        )
        .group_by(month_key)
        .order_by(month_key)
    ).all()

    monthly_map = {
        row.month: row
        for row in monthly_rows
    }

    monthly_recovery = []

    for month in month_sequence(start, end):
        row = monthly_map.get(month)

        monthly_recovery.append(
            MonthlyRecovery(
                month=month,
                recovered_amount_cents=(
                    row.recovered if row else 0
                ),
                payment_count=(
                    row.payment_count if row else 0
                ),
            )
        )

    current_start = month_start(today)
    previous_start = month_start(
        current_start - timedelta(days=1)
    )

    def period_total(first: date, last: date) -> int:
        return db.scalar(
            select(
                func.coalesce(
                    func.sum(Payment.amount_cents), 0
                )
            )
            .where(
                Payment.claim_id.in_(selected_claims),
                Payment.payment_date >= first,
                Payment.payment_date <= last,
            )
        ) or 0

    status_counts = defaultdict(int)

    for row in rows:
        status_counts[row.status] += 1

    return DashboardResponse(
        as_of=today,
        filters=DashboardFilters(
            start_date=start,
            end_date=end,
            account_id=account_id,
            payer_name=payer_name,
        ),
        totals=summarize(rows),
        current_month_recovered_amount_cents=(
            period_total(current_start, today)
        ),
        previous_month_recovered_amount_cents=(
            period_total(
                previous_start,
                current_start - timedelta(days=1),
            )
        ),
        monthly_recovery=monthly_recovery,
        by_hospital=group_recovery(rows, "hospital"),
        by_payer=group_recovery(rows, "payer"),
        status_distribution=[
            StatusDistribution(
                status=status.value,
                claim_count=status_counts[status.value],
            )
            for status in ClaimStatus
        ],
        hospitals=group_recovery(all_rows, "hospital"),
        payers=group_recovery(all_rows, "payer"),
    )
