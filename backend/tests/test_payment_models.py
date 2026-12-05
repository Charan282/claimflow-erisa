import hashlib
from datetime import UTC, date, datetime

import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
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


# --------------------------------------------------
# Test fixtures
# --------------------------------------------------

@pytest.fixture
def payment_engine(tmp_path):
    database_path = tmp_path / "payments.db"

    engine = create_database_engine(
        f"sqlite:///{database_path.as_posix()}"
    )

    Base.metadata.create_all(engine)

    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def db(payment_engine):
    with Session(payment_engine) as session:
        account = Account(
            account_id="H001",
            hospital_name="Test Hospital",
            city="Plano",
            state="TX",
        )

        user = User(
            email="analyst@example.com",
            full_name="Test Analyst",
            password_hash="test-only-placeholder",
        )

        session.add_all([account, user])
        session.commit()

        yield session


# --------------------------------------------------
# Test data helpers
# --------------------------------------------------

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


def make_import_run(db):
    user = db.query(User).one()

    import_run = ImportRun(
        dataset_type="payments",
        filename="payments.csv",
        file_hash=hashlib.sha256(
            b"test-payment-file"
        ).hexdigest(),
        imported_by=user.id,
    )

    db.add(import_run)
    db.commit()

    return import_run


def make_payment(claim, import_run, **overrides):
    values = {
        "claim_id": claim.id,
        "payment_date": date(2026, 2, 1),
        "amount_cents": 300000,
        "reference": "PAY-001",
        "import_run_id": import_run.id,
    }

    values.update(overrides)

    return Payment(**values)


def persist_payment(
    db,
    claim,
    import_run,
    **overrides,
):
    payment = make_payment(
        claim,
        import_run,
        **overrides,
    )

    db.add(payment)
    db.commit()

    return payment


# --------------------------------------------------
# Schema and payment persistence
# --------------------------------------------------

def test_payment_table_created(payment_engine):
    tables = inspect(
        payment_engine
    ).get_table_names()

    assert "payments" in tables


def test_create_payment(db):
    claim = make_claim(db)
    import_run = make_import_run(db)

    payment = persist_payment(
        db,
        claim,
        import_run,
    )

    assert payment.id is not None
    assert payment.claim_id == claim.id
    assert payment.amount_cents == 300000
    assert payment.reference == "PAY-001"
    assert payment.import_run_id == import_run.id
    assert payment.created_at is not None


# --------------------------------------------------
# Duplicate payment protection
# --------------------------------------------------

def test_duplicate_payment_rejected(db):
    claim = make_claim(db)
    import_run = make_import_run(db)

    persist_payment(db, claim, import_run)

    db.add(make_payment(claim, import_run))

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()

    assert db.query(Payment).count() == 1


def test_duplicate_reference_different_amount_rejected(db):
    claim = make_claim(db)
    import_run = make_import_run(db)

    persist_payment(db, claim, import_run)

    db.add(
        make_payment(
            claim,
            import_run,
            amount_cents=500000,
        )
    )

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()

    original = db.query(Payment).one()

    assert original.amount_cents == 300000


def test_multiple_payments_for_same_claim(db):
    claim = make_claim(db)
    import_run = make_import_run(db)

    first = persist_payment(
        db,
        claim,
        import_run,
        reference="PAY-001",
    )

    second = persist_payment(
        db,
        claim,
        import_run,
        reference="PAY-002",
        amount_cents=400000,
    )

    assert first.id != second.id
    assert first.claim_id == second.claim_id
    assert db.query(Payment).count() == 2


def test_same_reference_different_claims_allowed(db):
    first_claim = make_claim(
        db,
        claim_number="CLM-001",
    )

    second_claim = make_claim(
        db,
        claim_number="CLM-002",
    )

    import_run = make_import_run(db)

    first = persist_payment(
        db,
        first_claim,
        import_run,
    )

    second = persist_payment(
        db,
        second_claim,
        import_run,
    )

    assert first.id != second.id
    assert first.reference == second.reference
    assert first.claim_id != second.claim_id


# --------------------------------------------------
# Payment amount validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "amount",
    [0, -100],
)
def test_nonpositive_payment_rejected(db, amount):
    claim = make_claim(db)
    import_run = make_import_run(db)

    db.add(
        make_payment(
            claim,
            import_run,
            amount_cents=amount,
        )
    )

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


def test_one_cent_payment_allowed(db):
    claim = make_claim(db)
    import_run = make_import_run(db)

    payment = persist_payment(
        db,
        claim,
        import_run,
        amount_cents=1,
    )

    assert payment.amount_cents == 1


# --------------------------------------------------
# Payment reference validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "reference",
    ["", "   ", " PAY-001 "],
)
def test_invalid_payment_reference_rejected(
    db,
    reference,
):
    claim = make_claim(db)
    import_run = make_import_run(db)

    db.add(
        make_payment(
            claim,
            import_run,
            reference=reference,
        )
    )

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


# --------------------------------------------------
# Referential integrity
# --------------------------------------------------

def test_payment_requires_valid_claim(db):
    claim = make_claim(db)
    import_run = make_import_run(db)

    db.add(
        make_payment(
            claim,
            import_run,
            claim_id=999999,
        )
    )

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


def test_payment_requires_valid_import_run(db):
    claim = make_claim(db)
    import_run = make_import_run(db)

    db.add(
        make_payment(
            claim,
            import_run,
            import_run_id=999999,
        )
    )

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


# --------------------------------------------------
# Historical payment protection
# --------------------------------------------------

def test_claim_with_payments_cannot_be_deleted(db):
    claim = make_claim(db)
    import_run = make_import_run(db)

    persist_payment(db, claim, import_run)

    db.delete(claim)

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()

    assert db.query(Claim).count() == 1
    assert db.query(Payment).count() == 1


def test_import_run_with_payments_cannot_be_deleted(db):
    claim = make_claim(db)
    import_run = make_import_run(db)

    persist_payment(db, claim, import_run)

    db.delete(import_run)

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()

    assert db.query(ImportRun).count() == 1
    assert db.query(Payment).count() == 1
