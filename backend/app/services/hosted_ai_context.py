"""Restricted context for synthetic hosted AI demonstrations."""

import re

from app.services.llm import LLMResponseError


ALLOWED_STATUSES = frozenset({
    "New",
    "In Review",
    "Appealed",
    "Paid",
    "Denied - Final",
})


def safe_status(value):
    if value in ALLOWED_STATUSES:
        return value

    return "Unknown"


def safe_number(value):
    if value is None:
        return None

    if type(value) is int:
        if abs(value) <= 2**63 - 1:
            return value

        raise LLMResponseError(
            "Hosted numeric value exceeds allowed range"
        )

    if isinstance(value, str) and re.fullmatch(
        r"-?[0-9]{1,20}(\.[0-9]{1,6})?",
        value,
    ):
        return value

    raise LLMResponseError(
        "Invalid hosted financial context"
    )


def safe_date(value):
    if value is None:
        return None

    if isinstance(value, str) and re.fullmatch(
        r"[0-9]{4}-[0-9]{2}(-[0-9]{2})?",
        value,
    ):
        return value

    raise LLMResponseError(
        "Invalid hosted date context"
    )



def safe_count(value):
    if type(value) is int and 0 <= value <= 2**63 - 1:
        return value

    raise LLMResponseError(
        "Invalid hosted count"
    )


def safe_financial(source):
    fields = (
        "expected",
        "actual_recovered",
        "outstanding",
        "overpayment",
        "payment_count",
        "recovery_percentage",
    )

    return {
        "currency": "USD",
        **{
            key: (
                safe_count(source[key])
                if key == "payment_count"
                else safe_number(source[key])
            )
            for key in fields
        },
    }


def restrict_claim_context(source):
    financial = safe_financial(source["financial"])
    status = safe_status(source["status"])

    return {
        "task": "claim_summary",
        "synthetic_demonstration": True,
        "status": status,
        "verified_claim_facts": {
            "current_workflow_status": status,
            "workflow_status_known": status != "Unknown",
            "has_validated_payments": (
                financial["payment_count"] > 0
            ),
            "validated_payment_count": (
                financial["payment_count"]
            ),
            "actual_recovery": (
                financial["actual_recovered"]
            ),
            "remaining_balance": (
                financial["outstanding"]
            ),
            "communications_are_payment_evidence": False,
        },
        "finally_denied": bool(
            source["finally_denied"]
        ),
        "payer_known": bool(source["payer_known"]),
        "appeal_deadline": safe_date(
            source["appeal_deadline"]
        ),
        "days_remaining": safe_number(
            source["days_remaining"]
        ),
        "deadline_requires_review": bool(
            source["deadline_requires_review"]
        ),
        "next_follow_up": safe_date(
            source["next_follow_up"]
        ),
        "financial": financial,
        "communication_count": safe_number(
            source["communication_count"]
        ),
        "communication_notes_included": False,
        "limitations": [
            "Only synthetic demonstration data is supplied.",
            "Communication contents are intentionally withheld.",
            "Validated payments determine actual recovery.",
            "Recommendations require analyst review.",
        ],
    }


def safe_trends(source):
    numeric_fields = (
        "reporting_month_count",
        "months_with_recovery_count",
        "months_without_recovery_count",
        "selected_period_total",
        "peak_month_recovered",
        "recovery_outside_peak_month",
        "peak_month_share_percentage",
    )

    return {
        **{
            key: safe_number(source[key])
            for key in numeric_fields
        },
        "peak_recovery_month": safe_date(
            source["peak_recovery_month"]
        ),
        "only_one_month_with_recovery": bool(
            source["only_one_month_with_recovery"]
        ),
    }


def restrict_dashboard_context(source):
    numeric_fields = (
        "claim_count",
        "selected_period_recovered",
        "selected_period_payment_count",
        "current_month_recovered",
        "previous_month_recovered",
        "hospital_group_count",
        "payer_group_count",
    )

    return {
        "task": "dashboard_narrative",
        "synthetic_demonstration": True,
        "as_of": safe_date(source["as_of"]),
        "payment_period": {
            "start": safe_date(
                source["payment_period"]["start"]
            ),
            "end": safe_date(
                source["payment_period"]["end"]
            ),
        },
        **{
            key: safe_number(source[key])
            for key in numeric_fields
        },
        "lifetime_financial": safe_financial(
            source["lifetime_financial"]
        ),
        "verified_monthly_trends": safe_trends(
            source["verified_monthly_trends"]
        ),
        "monthly_recovery": [
            {
                "month": safe_date(item["month"]),
                "actual_recovery": safe_number(
                    item["actual_recovery"]
                ),
                "payment_count": safe_number(
                    item["payment_count"]
                ),
            }
            for item in source["monthly_recovery"]
        ],
        "monthly_history_truncated": bool(
            source["monthly_history_truncated"]
        ),
        "status_distribution": [
            {
                "status": safe_status(item["status"]),
                "claim_count": safe_number(
                    item["claim_count"]
                ),
            }
            for item in source["status_distribution"]
        ],
        "limitations": [
            "Only synthetic demonstration data is supplied.",
            "Hospital and payer identities are withheld.",
            "Only validated payments represent recovery.",
            "Lifetime and selected-period totals differ.",
            "Recommendations require human review.",
        ],
    }


def restrict_hosted_context(task, source):
    if task == "claim_summary":
        return restrict_claim_context(source)

    if task == "dashboard_narrative":
        return restrict_dashboard_context(source)

    raise LLMResponseError(
        "Unsupported hosted AI task"
    )
