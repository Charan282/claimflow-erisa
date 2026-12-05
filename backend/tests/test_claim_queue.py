"""Regression tests for analyst queue business rules."""

from datetime import date, timedelta

import pytest

from app.db.types import utc_now
from app.models import Claim
from app.services.claim_queue import (
    build_queue_item,
    classify_deadline,
    queue_sort_key,
    summarize_queue,
)


TODAY = date(2026, 12, 5)


def make_claim(
    claim_id=1,
    expected=100000,
    status="New",
    remaining=10,
    payer="Example Payer",
):
    receipt = (
        TODAY + timedelta(days=remaining - 180)
        if remaining is not None
        else None
    )

    return Claim(
        id=claim_id,
        account_id="H001",
        claim_number=f"CL-{claim_id:04}",
        patient_ref="TEST-PATIENT",
        payer_name=payer,
        date_of_service=date(2025, 1, 1),
        billed_amount_cents=200000,
        expected_amount_cents=expected,
        denial_date=date(2025, 2, 1),
        denial_received_date=receipt,
        denial_reason="Test denial",
        source_status=status,
        status=status,
        source_created_at=utc_now(),
    )


def item(claim, recovered=0, count=0):
    return build_queue_item(
        claim,
        "Example Hospital",
        recovered,
        count,
        TODAY,
    )


@pytest.mark.parametrize(
    ("days", "bucket"),
    [
        (-10, "overdue"),
        (-1, "overdue"),
        (0, "due_today"),
        (1, "due_soon"),
        (7, "due_soon"),
        (8, "due_later"),
        (30, "due_later"),
        (31, "future"),
        (365, "future"),
    ],
)
def test_deadline_boundaries(days, bucket):
    assert classify_deadline(
        TODAY + timedelta(days=days),
        TODAY,
    ) == (bucket, days)


def test_unknown_deadline():
    assert classify_deadline(
        None, TODAY
    ) == ("unknown", None)


def test_final_denial_excluded():
    assert item(
        make_claim(status="Denied - Final")
    ) is None


def test_fully_recovered_excluded():
    assert item(
        make_claim(), recovered=100000
    ) is None


def test_overpaid_excluded():
    assert item(
        make_claim(), recovered=150000
    ) is None


def test_zero_expected_excluded():
    assert item(make_claim(expected=0)) is None


def test_partial_payment_remains_eligible():
    result = item(
        make_claim(),
        recovered=25000,
        count=1,
    )

    assert result.outstanding_amount_cents == 75000
    assert result.recovered_amount_cents == 25000
    assert result.payment_count == 1


def test_paid_status_discrepancy():
    result = item(make_claim(status="Paid"))

    assert "PAID_STATUS_DISCREPANCY" in result.warnings


def test_paid_and_fully_recovered_excluded():
    assert item(
        make_claim(status="Paid"),
        recovered=100000,
    ) is None


def test_missing_payer_warning():
    result = item(make_claim(payer=None))

    assert "MISSING_PAYER" in result.warnings


def test_missing_receipt_warning():
    result = item(make_claim(remaining=None))

    assert result.appeal_deadline is None
    assert result.deadline_bucket == "unknown"
    assert "UNKNOWN_APPEAL_DEADLINE" in result.warnings


def test_inconsistent_denial_dates():
    claim = make_claim()

    claim.denial_date = (
        claim.denial_received_date
        + timedelta(days=1)
    )

    assert (
        "INCONSISTENT_DENIAL_DATES"
        in item(claim).warnings
    )


def test_deadline_overflow():
    claim = make_claim()
    claim.denial_received_date = date.max

    result = item(claim)

    assert result.appeal_deadline is None
    assert "INVALID_APPEAL_DEADLINE" in result.warnings


def test_earlier_deadline_beats_higher_amount():
    first = item(
        make_claim(1, expected=100, remaining=1)
    )

    second = item(
        make_claim(2, expected=999999, remaining=2)
    )

    assert sorted(
        [second, first],
        key=queue_sort_key,
    ) == [first, second]


def test_same_deadline_higher_balance_first():
    first = item(make_claim(1, expected=100))
    second = item(make_claim(2, expected=200))

    assert sorted(
        [first, second],
        key=queue_sort_key,
    ) == [second, first]


def test_stable_identifier_tiebreak():
    first = item(make_claim(1))
    second = item(make_claim(2))

    assert sorted(
        [second, first],
        key=queue_sort_key,
    ) == [first, second]


def test_unknown_deadline_sorted_last():
    first = item(make_claim(1, remaining=365))

    second = item(
        make_claim(
            2,
            remaining=None,
            expected=999999,
        )
    )

    assert sorted(
        [second, first],
        key=queue_sort_key,
    ) == [first, second]


def test_summary_totals():
    items = [
        item(make_claim(1, remaining=-1)),
        item(make_claim(2, remaining=0)),
        item(make_claim(3, remaining=7)),
        item(make_claim(4, remaining=30)),
        item(make_claim(5, remaining=31)),
        item(
            make_claim(
                6,
                remaining=None,
                status="Paid",
            )
        ),
    ]

    summary = summarize_queue(items)

    assert summary.eligible_claims == 6
    assert summary.outstanding_amount_cents == 600000
    assert summary.overdue == 1
    assert summary.due_today == 1
    assert summary.due_soon == 1
    assert summary.due_later == 1
    assert summary.future == 1
    assert summary.unknown == 1
    assert summary.paid_status_discrepancies == 1


def test_empty_queue_summary():
    summary = summarize_queue([])

    assert summary.eligible_claims == 0
    assert summary.outstanding_amount_cents == 0
    assert summary.overdue == 0
    assert summary.unknown == 0


def test_inconsistent_deadline_is_not_confirmed_overdue():
    claim = make_claim(remaining=-100)

    claim.denial_date = (
        claim.denial_received_date
        + timedelta(days=1)
    )

    result = item(claim)

    assert result.appeal_deadline is None
    assert result.days_remaining is None
    assert result.deadline_bucket == "unknown"

    assert (
        "INCONSISTENT_DENIAL_DATES"
        in result.warnings
    )

    assert result.outstanding_amount_cents == 100000


def test_unreliable_deadline_does_not_displace_valid_deadline():
    valid = item(
        make_claim(1, remaining=5)
    )

    claim = make_claim(
        2,
        remaining=-100,
        expected=999999,
    )

    claim.denial_date = (
        claim.denial_received_date
        + timedelta(days=1)
    )

    unreliable = item(claim)

    assert sorted(
        [unreliable, valid],
        key=queue_sort_key,
    ) == [valid, unreliable]


def test_inconsistent_source_date_is_preserved():
    claim = make_claim(remaining=-100)

    claim.denial_date = (
        claim.denial_received_date
        + timedelta(days=1)
    )

    original = claim.denial_received_date

    item(claim)

    assert claim.denial_received_date == original
