"""Minimized context for advisory AI features."""

from datetime import date
from decimal import Decimal
from urllib.parse import urlsplit

from sqlalchemy.orm import Session

from app.services.claim_detail import (
    get_claim_detail,
    get_claim_activities,
    get_claim_payments,
)
from app.services.dashboard import get_dashboard
from app.services.llm import LLMSettings

MAX_ACTIVITIES = 10
MAX_PAYMENTS = 10
MAX_NOTE_LENGTH = 600
MAX_REPORT_GROUPS = 10
MAX_MONTHS = 24


def dollars(cents: int) -> str:
    return f"{Decimal(cents) / Decimal(100):.2f}"


def local_provider(settings: LLMSettings) -> bool:
    return urlsplit(settings.base_url).hostname in {
        "localhost",
        "127.0.0.1",
        "::1",
    }


def financial_context(financial) -> dict:
    return {
        "currency": "USD",
        "expected": dollars(
            financial.expected_amount_cents
        ),
        "actual_recovered": dollars(
            financial.recovered_amount_cents
        ),
        "outstanding": dollars(
            financial.outstanding_amount_cents
        ),
        "overpayment": dollars(
            financial.overpayment_amount_cents
        ),
        "payment_count": financial.payment_count,
        "recovery_percentage": (
            str(financial.recovery_percentage)
            if financial.recovery_percentage is not None
            else None
        ),
    }


def build_claim_context(
    db: Session,
    *,
    claim_id: int,
    settings: LLMSettings,
) -> dict:
    claim = get_claim_detail(db, claim_id)

    payments = get_claim_payments(
        db,
        claim_id,
        offset=0,
        limit=MAX_PAYMENTS,
    )

    activities = get_claim_activities(
        db,
        claim_id,
        offset=0,
        limit=MAX_ACTIVITIES,
    )

    include_notes = local_provider(settings)
    communications = []

    for activity in activities.items:
        effective = {
            "activity_date": (
                activity.activity_date.isoformat()
            ),
            "activity_type": activity.activity_type,
            "note": activity.note,
        }

        for correction in activity.corrections:
            effective.update(
                correction.corrected_values
            )

        item = {
            "date": effective["activity_date"],
            "type": effective["activity_type"],
            "corrected": bool(activity.corrections),
            "evidence_type": (
                "Unverified communication record"
            ),
        }

        if include_notes:
            note = str(effective["note"])
            item["note"] = note[:MAX_NOTE_LENGTH]
            item["note_truncated"] = (
                len(note) > MAX_NOTE_LENGTH
            )

        communications.append(item)

    return {
        "task": "claim_summary",
        "status": claim.status,
        "source_status": claim.source_status,
        "finally_denied": claim.is_finally_denied,
        "payer_known": claim.payer_name is not None,
        "appeal_deadline": (
            claim.appeal_deadline.isoformat()
            if claim.appeal_deadline
            else None
        ),
        "days_remaining": claim.days_remaining,
        "deadline_requires_review": (
            claim.deadline_requires_review
        ),
        "next_follow_up": (
            claim.next_follow_up.isoformat()
            if claim.next_follow_up
            else None
        ),
        "warnings": claim.warnings,
        "financial": financial_context(
            claim.financial
        ),
        "recent_validated_payments": [
            {
                "date": payment.payment_date.isoformat(),
                "amount": dollars(
                    payment.amount_cents
                ),
            }
            for payment in payments.items
        ],
        "payment_history_truncated": (
            payments.total > len(payments.items)
        ),
        "recent_communications": communications,
        "communication_count": activities.total,
        "communication_history_truncated": (
            activities.total > len(activities.items)
        ),
        "communication_notes_included": include_notes,
        "denial_reason": (
            claim.denial_reason[:600]
            if include_notes
            else None
        ),
        "limitations": [
            "Communication statements are not payment evidence.",
            "Financial totals include all validated payments.",
            "Recent history may be incomplete.",
            "Recommendations require analyst review.",
        ],
    }


def build_dashboard_context(
    db: Session,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    account_id: str | None = None,
    payer_name: str | None = None,
) -> dict:
    dashboard = get_dashboard(
        db,
        start_date=start_date,
        end_date=end_date,
        account_id=account_id,
        payer_name=payer_name,
    )

    totals = dashboard.totals

    def group_context(groups):
        return [
            {
                "name": group.name[:150],
                "claim_count": group.totals.claim_count,
                "lifetime_recovered": dollars(
                    group.totals.recovered_amount_cents
                ),
                "period_recovered": dollars(
                    group.totals.period_recovered_amount_cents
                ),
                "outstanding": dollars(
                    group.totals.outstanding_amount_cents
                ),
            }
            for group in groups[:MAX_REPORT_GROUPS]
        ]

    return {
        "task": "dashboard_narrative",
        "as_of": dashboard.as_of.isoformat(),
        "payment_period": {
            "start": (
                dashboard.filters.start_date.isoformat()
            ),
            "end": (
                dashboard.filters.end_date.isoformat()
            ),
        },
        "claim_count": totals.claim_count,
        "lifetime_financial": financial_context(totals),
        "selected_period_recovered": dollars(
            totals.period_recovered_amount_cents
        ),
        "selected_period_payment_count": (
            totals.period_payment_count
        ),
        "current_month_recovered": dollars(
            dashboard.current_month_recovered_amount_cents
        ),
        "previous_month_recovered": dollars(
            dashboard.previous_month_recovered_amount_cents
        ),
        "monthly_recovery": [
            {
                "month": item.month,
                "actual_recovery": dollars(
                    item.recovered_amount_cents
                ),
                "payment_count": item.payment_count,
            }
            for item in dashboard.monthly_recovery[-MAX_MONTHS:]
        ],
        "monthly_history_truncated": (
            len(dashboard.monthly_recovery) > MAX_MONTHS
        ),
        "hospital_groups": group_context(
            dashboard.by_hospital
        ),
        "payer_groups": group_context(
            dashboard.by_payer
        ),
        "hospital_group_count": len(
            dashboard.by_hospital
        ),
        "payer_group_count": len(
            dashboard.by_payer
        ),
        "status_distribution": [
            {
                "status": item.status,
                "claim_count": item.claim_count,
            }
            for item in dashboard.status_distribution
        ],
        "limitations": [
            "Only validated payments represent recovery.",
            "Date filters affect selected-period analytics.",
            "Lifetime balances include closed claims.",
            "Payer attribution uses current claim records.",
            "Group lists may contain only leading groups.",
            "Recommendations require human review.",
        ],
    }
