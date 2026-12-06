"""Regression coverage for payment-backed analytics."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from sqlalchemy import select

from app.models import Claim, Payment
from app.services.dashboard import get_dashboard

from test_authentication_api import (
    api_environment,
    populated_claim_details,
)


def test_dashboard_requires_authentication(api_environment):
    client, _, _ = api_environment

    response = client.get("/api/dashboard")

    assert response.status_code == 401


def test_empty_dashboard(api_environment):
    _, factory, _ = api_environment

    with factory() as db:
        result = get_dashboard(db)

        assert result.totals.claim_count == 0
        assert result.totals.recovered_amount_cents == 0
        assert result.totals.outstanding_amount_cents == 0
        assert result.totals.recovery_percentage is None
        assert result.by_hospital == []
        assert result.by_payer == []

        assert all(
            item.recovered_amount_cents == 0
            for item in result.monthly_recovery
        )


def test_dashboard_financial_reconciliation(
    populated_claim_details,
    api_environment,
):
    _, factory, _ = api_environment

    with factory() as db:
        result = get_dashboard(db)

        claims = db.scalars(select(Claim)).all()
        payments = db.scalars(select(Payment)).all()

        recovered = sum(
            payment.amount_cents
            for payment in payments
        )

        expected = sum(
            claim.expected_amount_cents
            for claim in claims
        )

        assert result.totals.claim_count == len(claims)
        assert result.totals.expected_amount_cents == expected
        assert result.totals.recovered_amount_cents == recovered
        assert result.totals.payment_count == len(payments)

        assert (
            result.totals.expected_amount_cents
            - result.totals.recovered_amount_cents
            == result.totals.outstanding_amount_cents
            - result.totals.overpayment_amount_cents
        )


def test_overpayment_does_not_hide_outstanding(
    populated_claim_details,
    api_environment,
):
    _, factory, _ = api_environment

    with factory() as db:
        result = get_dashboard(db)

        assert result.totals.overpayment_amount_cents == 5000

        assert result.totals.outstanding_amount_cents == (
            result.totals.expected_amount_cents
            - result.totals.recovered_amount_cents
            + 5000
        )


def test_dashboard_group_reconciliation(
    populated_claim_details,
    api_environment,
):
    _, factory, _ = api_environment

    with factory() as db:
        result = get_dashboard(db)

        for groups in [
            result.by_hospital,
            result.by_payer,
        ]:
            assert sum(
                item.totals.claim_count
                for item in groups
            ) == result.totals.claim_count

            assert sum(
                item.totals.recovered_amount_cents
                for item in groups
            ) == result.totals.recovered_amount_cents

            assert sum(
                item.totals.outstanding_amount_cents
                for item in groups
            ) == result.totals.outstanding_amount_cents


def test_monthly_reconciliation(
    populated_claim_details,
    api_environment,
):
    _, factory, _ = api_environment

    with factory() as db:
        result = get_dashboard(db)

        assert sum(
            item.recovered_amount_cents
            for item in result.monthly_recovery
        ) == result.totals.period_recovered_amount_cents

        assert sum(
            item.payment_count
            for item in result.monthly_recovery
        ) == result.totals.period_payment_count


def test_date_filter_preserves_lifetime_totals(
    populated_claim_details,
    api_environment,
):
    _, factory, _ = api_environment

    with factory() as db:
        baseline = get_dashboard(db)

        filtered = get_dashboard(
            db,
            start_date=date(2000, 1, 1),
            end_date=date(2000, 1, 31),
        )

        assert filtered.totals.period_recovered_amount_cents == 0
        assert filtered.totals.period_payment_count == 0

        assert (
            filtered.totals.recovered_amount_cents
            == baseline.totals.recovered_amount_cents
        )

        assert (
            filtered.totals.outstanding_amount_cents
            == baseline.totals.outstanding_amount_cents
        )


def test_hospital_filters(
    populated_claim_details,
    api_environment,
):
    _, factory, _ = api_environment

    with factory() as db:
        result = get_dashboard(db)

        for group in result.by_hospital:
            filtered = get_dashboard(
                db,
                account_id=group.key,
            )

            assert filtered.totals == group.totals


def test_payer_filters(
    populated_claim_details,
    api_environment,
):
    _, factory, _ = api_environment

    with factory() as db:
        result = get_dashboard(db)

        for group in result.by_payer:
            filtered = get_dashboard(
                db,
                payer_name=group.key,
            )

            assert filtered.totals == group.totals


def test_case_insensitive_payer_grouping(
    populated_claim_details,
    api_environment,
):
    _, factory, _ = api_environment

    with factory.begin() as db:
        claims = db.scalars(
            select(Claim).order_by(Claim.id)
        ).all()

        claims[0].payer_name = "Synthetic Health"
        claims[1].payer_name = "SYNTHETIC HEALTH"

    with factory() as db:
        result = get_dashboard(db)

        groups = [
            item
            for item in result.by_payer
            if item.key == "payer:synthetic health"
        ]

        assert len(groups) == 1
        assert groups[0].totals.claim_count == 2

        filtered = get_dashboard(
            db,
            payer_name="payer:synthetic health",
        )

        assert filtered.totals == groups[0].totals


def test_unknown_payer_remains_separate(
    populated_claim_details,
    api_environment,
):
    _, factory, _ = api_environment

    with factory() as db:
        result = get_dashboard(
            db,
            payer_name="unknown:",
        )

        assert result.totals.claim_count >= 1
        assert len(result.by_payer) == 1
        assert result.by_payer[0].key == "unknown:"


def test_status_distribution(
    populated_claim_details,
    api_environment,
):
    _, factory, _ = api_environment

    with factory() as db:
        result = get_dashboard(db)

        assert sum(
            item.claim_count
            for item in result.status_distribution
        ) == result.totals.claim_count

        assert any(
            item.status == "Denied - Final"
            and item.claim_count > 0
            for item in result.status_distribution
        )


def test_authenticated_dashboard_response(
    populated_claim_details,
):
    client, _ = populated_claim_details

    response = client.get("/api/dashboard")

    assert response.status_code == 200

    body = response.json()

    assert body["totals"]["claim_count"] == 5
    assert body["totals"]["payment_count"] == 4
    assert "patient_ref" not in response.text
    assert "password_hash" not in response.text

    assert Decimal(
        body["totals"]["recovery_percentage"]
    ) >= 0


@pytest.mark.parametrize(
    "params",
    [
        {"start_date": "invalid"},
        {
            "start_date": "2026-12-31",
            "end_date": "2026-01-01",
        },
        {
            "start_date": "2000-01-01",
            "end_date": "2026-12-31",
        },
        {"end_date": "0001-01-01"},
        {"end_date": "9999-12-31"},
        {"payer_name": "invalid-filter"},
        {"account_id": ""},
    ],
)
def test_invalid_dashboard_filters(
    populated_claim_details,
    params,
):
    client, _ = populated_claim_details

    response = client.get(
        "/api/dashboard",
        params=params,
    )

    assert response.status_code == 422


def test_unmatched_hospital_filter(
    populated_claim_details,
):
    client, _ = populated_claim_details

    response = client.get(
        "/api/dashboard",
        params={"account_id": "NONEXISTENT"},
    )

    assert response.status_code == 200
    assert response.json()["totals"]["claim_count"] == 0
    assert response.json()["totals"]["recovered_amount_cents"] == 0
