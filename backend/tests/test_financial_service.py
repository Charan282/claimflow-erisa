import hashlib
from dataclasses import FrozenInstanceError
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from app.core.enums import ClaimStatus
from app.db.base import Base
from app.db.session import create_database_engine
from app.models import (
    Account,
    Claim,
    ImportRun,
    Payment,
    User,
)
from app.services.financial import (
    FinancialSummary,
    calculate_financial_summary,
    get_claim_financial_summary,
)


# ==================================================
# UNIT TESTS
# ==================================================

@pytest.mark.parametrize(
    "expected,recovered,count,outstanding,overpayment,percentage",
    [
        (1000000, 0, 0, 1000000, 0, Decimal("0.00")),
        (1000000, 400000, 1, 600000, 0, Decimal("40.00")),
        (1000000, 700000, 2, 300000, 0, Decimal("70.00")),
        (1000000, 1000000, 3, 0, 0, Decimal("100.00")),
        (1000000, 1200000, 4, 0, 200000, Decimal("120.00")),
        (0, 0, 0, 0, 0, None),
        (0, 50000, 1, 0, 50000, None),
    ],
)
def test_financial_calculation_scenarios(
    expected,
    recovered,
    count,
    outstanding,
    overpayment,
    percentage,
):
    summary = calculate_financial_summary(
        expected_amount_cents=expected,
        recovered_amount_cents=recovered,
        payment_count=count,
    )

    assert isinstance(summary, FinancialSummary)
    assert summary.expected_amount_cents == expected
    assert summary.recovered_amount_cents == recovered
    assert summary.outstanding_amount_cents == outstanding
    assert summary.overpayment_amount_cents == overpayment
    assert summary.payment_count == count
    assert summary.recovery_percentage == percentage


@pytest.mark.parametrize(
    "expected,recovered,percentage",
    [
        (300, 100, Decimal("33.33")),
        (32, 1, Decimal("3.13")),
    ],
)
def test_recovery_percentage_rounding(
    expected,
    recovered,
    percentage,
):
    summary = calculate_financial_summary(
        expected,
        recovered,
        1,
    )

    assert summary.recovery_percentage == percentage


@pytest.mark.parametrize(
    "expected,recovered,count",
    [
        (-100, 0, 0),
        (1000, -100, 1),
        (1000, 500, -1),
    ],
)
def test_negative_financial_inputs_rejected(
    expected,
    recovered,
    count,
):
    with pytest.raises(ValueError):
        calculate_financial_summary(
            expected,
            recovered,
            count,
        )


@pytest.mark.parametrize(
    "expected,recovered,count",
    [
        (1000.50, 500, 1),
        ("1000", 500, 1),
        (True, 500, 1),
        (1000, Decimal("500"), 1),
        (1000, 500, 1.5),
    ],
)
def test_invalid_financial_input_types_rejected(
    expected,
    recovered,
    count,
):
    with pytest.raises(TypeError):
        calculate_financial_summary(
            expected,
            recovered,
            count,
        )


def test_financial_summary_is_immutable():
    summary = calculate_financial_summary(
        1000000,
        300000,
        1,
    )

    with pytest.raises(FrozenInstanceError):
        summary.recovered_amount_cents = 900000


# ==================================================
# DATABASE FIXTURES
# ==================================================

@pytest.fixture
def financial_engine(tmp_path):
    database_path = tmp_path / "financial.db"

    engine = create_database_engine(
        f"sqlite:///{database_path.as_posix()}"
    )

    Base.metadata.create_all(engine)

    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def db(financial_engine):
    with Session(financial_engine) as session:
        accounts = [
            Account(
                account_id="H001",
                hospital_name="Test Hospital One",
                city="Plano",
                state="TX",
            ),
            Account(
                account_id="H002",
                hospital_name="Test Hospital Two",
                city="Dallas",
                state="TX",
            ),
        ]

        user = User(
            email="analyst@example.com",
            full_name="Test Analyst",
            password_hash="test-only-placeholder",
        )

        session.add_all([*accounts, user])
        session.commit()

        yield session


# ==================================================
# TEST DATA HELPERS
# ==================================================

def make_claim(db, **overrides):
    values = {
        "account_id": "H001",
        "claim_number": "CLM-001",
        "patient_ref": "TEST-P001",
        "payer_name": "Test Insurance",
        "date_of_service": date(2026, 1, 1),
        "billed_amount_cents": 1500000,
        "expected_amount_cents": 1000000,
        "denial_date": date(2026, 1, 10),
        "denial_received_date": date(2026, 1, 15),
        "denial_reason": "Test denial",
        "source_status": ClaimStatus.NEW.value,
        "status": ClaimStatus.NEW.value,
        "source_created_at": datetime(
            2026, 1, 20, tzinfo=UTC
        ),
    }

    values.update(overrides)

    claim = Claim(**values)

    db.add(claim)
    db.commit()

    return claim


@pytest.fixture
def import_run(db):
    user = db.query(User).one()

    run = ImportRun(
        dataset_type="payments",
        filename="payments.csv",
        file_hash=hashlib.sha256(
            b"financial-test-payments"
        ).hexdigest(),
        imported_by=user.id,
    )

    db.add(run)
    db.commit()

    return run


def add_payment(
    db,
    claim,
    import_run,
    amount_cents,
    reference="PAY-001",
    payment_date=date(2026, 2, 1),
):
    payment = Payment(
        claim_id=claim.id,
        import_run_id=import_run.id,
        amount_cents=amount_cents,
        reference=reference,
        payment_date=payment_date,
    )

    db.add(payment)
    db.commit()

    return payment


# ==================================================
# DATABASE INTEGRATION TESTS
# ==================================================

def test_missing_claim_returns_none(db):
    summary = get_claim_financial_summary(
        db,
        claim_id=999999,
    )

    assert summary is None


def test_claim_without_payments(db):
    claim = make_claim(db)

    summary = get_claim_financial_summary(
        db,
        claim.id,
    )

    assert summary is not None
    assert summary.expected_amount_cents == 1000000
    assert summary.recovered_amount_cents == 0
    assert summary.outstanding_amount_cents == 1000000
    assert summary.overpayment_amount_cents == 0
    assert summary.payment_count == 0
    assert summary.recovery_percentage == Decimal("0.00")


def test_single_partial_payment(db, import_run):
    claim = make_claim(db)

    add_payment(
        db,
        claim,
        import_run,
        amount_cents=400000,
    )

    summary = get_claim_financial_summary(db, claim.id)

    assert summary.recovered_amount_cents == 400000
    assert summary.outstanding_amount_cents == 600000
    assert summary.payment_count == 1
    assert summary.recovery_percentage == Decimal("40.00")


def test_multiple_payments_are_aggregated(db, import_run):
    claim = make_claim(db)

    add_payment(
        db, claim, import_run, 300000, "PAY-001"
    )

    add_payment(
        db, claim, import_run, 400000, "PAY-002"
    )

    summary = get_claim_financial_summary(db, claim.id)

    assert summary.recovered_amount_cents == 700000
    assert summary.outstanding_amount_cents == 300000
    assert summary.payment_count == 2
    assert summary.recovery_percentage == Decimal("70.00")


def test_full_recovery_from_actual_payments(db, import_run):
    claim = make_claim(db)

    add_payment(
        db, claim, import_run, 1000000
    )

    summary = get_claim_financial_summary(db, claim.id)

    assert summary.recovered_amount_cents == 1000000
    assert summary.outstanding_amount_cents == 0
    assert summary.overpayment_amount_cents == 0
    assert summary.recovery_percentage == Decimal("100.00")


def test_overpayment_from_actual_payments(db, import_run):
    claim = make_claim(db)

    add_payment(
        db, claim, import_run, 1200000
    )

    summary = get_claim_financial_summary(db, claim.id)

    assert summary.recovered_amount_cents == 1200000
    assert summary.outstanding_amount_cents == 0
    assert summary.overpayment_amount_cents == 200000
    assert summary.recovery_percentage == Decimal("120.00")


def test_paid_status_without_actual_payment(db):
    claim = make_claim(
        db,
        status=ClaimStatus.PAID.value,
        source_status=ClaimStatus.PAID.value,
    )

    summary = get_claim_financial_summary(db, claim.id)

    assert claim.status == ClaimStatus.PAID.value
    assert summary.recovered_amount_cents == 0
    assert summary.outstanding_amount_cents == 1000000
    assert summary.payment_count == 0


def test_appealed_claim_with_actual_payment(db, import_run):
    claim = make_claim(
        db,
        status=ClaimStatus.APPEALED.value,
    )

    add_payment(
        db, claim, import_run, 700000
    )

    summary = get_claim_financial_summary(db, claim.id)

    assert claim.status == ClaimStatus.APPEALED.value
    assert summary.recovered_amount_cents == 700000
    assert summary.outstanding_amount_cents == 300000


def test_final_denial_does_not_erase_recovery(db, import_run):
    claim = make_claim(db)

    add_payment(
        db, claim, import_run, 300000
    )

    claim.status = ClaimStatus.DENIED_FINAL.value
    db.commit()

    summary = get_claim_financial_summary(db, claim.id)

    assert summary.recovered_amount_cents == 300000
    assert summary.payment_count == 1


def test_payments_isolated_between_hospitals(db, import_run):
    first_claim = make_claim(
        db,
        account_id="H001",
        claim_number="CLM-001",
    )

    second_claim = make_claim(
        db,
        account_id="H002",
        claim_number="CLM-001",
    )

    add_payment(
        db, first_claim, import_run, 300000
    )

    add_payment(
        db, second_claim, import_run, 700000
    )

    first = get_claim_financial_summary(
        db, first_claim.id
    )

    second = get_claim_financial_summary(
        db, second_claim.id
    )

    assert first.recovered_amount_cents == 300000
    assert second.recovered_amount_cents == 700000
    assert first.payment_count == 1
    assert second.payment_count == 1


def test_updated_expected_amount_recalculates_summary(
    db,
    import_run,
):
    claim = make_claim(db)

    add_payment(
        db, claim, import_run, 400000
    )

    before = get_claim_financial_summary(db, claim.id)

    claim.expected_amount_cents = 800000
    db.commit()

    after = get_claim_financial_summary(db, claim.id)

    assert before.outstanding_amount_cents == 600000
    assert after.expected_amount_cents == 800000
    assert after.recovered_amount_cents == 400000
    assert after.outstanding_amount_cents == 400000
    assert after.recovery_percentage == Decimal("50.00")


def test_zero_expected_amount_with_payment(db, import_run):
    claim = make_claim(
        db,
        expected_amount_cents=0,
    )

    add_payment(
        db, claim, import_run, 50000
    )

    summary = get_claim_financial_summary(db, claim.id)

    assert summary.expected_amount_cents == 0
    assert summary.recovered_amount_cents == 50000
    assert summary.outstanding_amount_cents == 0
    assert summary.overpayment_amount_cents == 50000
    assert summary.recovery_percentage is None
