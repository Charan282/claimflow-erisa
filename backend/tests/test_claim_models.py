
import hashlib
from datetime import UTC, date, datetime, timedelta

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
    ClaimVersion,
    ImportRun,
    User,
)


# --------------------------------------------------
# Test fixtures
# --------------------------------------------------

@pytest.fixture
def claim_engine(tmp_path):
    database_path = tmp_path / "claims.db"

    engine = create_database_engine(
        f"sqlite:///{database_path.as_posix()}"
    )

    Base.metadata.create_all(engine)

    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def db(claim_engine):
    with Session(claim_engine) as session:
        session.add_all([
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
            User(
                email="analyst@example.com",
                full_name="Test Analyst",
                password_hash="test-only-placeholder",
            ),
        ])

        session.commit()

        yield session


# --------------------------------------------------
# Test data helpers
# --------------------------------------------------

def make_claim(**overrides):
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
        "denial_reason": "Test denial reason",
        "source_status": ClaimStatus.NEW.value,
        "status": ClaimStatus.NEW.value,
        "next_follow_up": date(2026, 2, 1),
        "source_created_at": datetime(
            2026, 1, 20, tzinfo=UTC
        ),
    }

    values.update(overrides)

    return Claim(**values)


def persist_claim(db, **overrides):
    claim = make_claim(**overrides)

    db.add(claim)
    db.commit()

    return claim


def make_import_run(db):
    user = db.query(User).one()

    import_run = ImportRun(
        dataset_type="claims",
        filename="claims.csv",
        file_hash=hashlib.sha256(
            b"test-claim-file"
        ).hexdigest(),
        imported_by=user.id,
    )

    db.add(import_run)
    db.commit()

    return import_run


def make_version(claim, import_run, **overrides):
    values = {
        "claim_id": claim.id,
        "source_created_at": claim.source_created_at,
        "snapshot": {
            "account_id": claim.account_id,
            "claim_number": claim.claim_number,
            "expected_amount_cents":
                claim.expected_amount_cents,
        },
        "content_hash": hashlib.sha256(
            b"test-claim-snapshot"
        ).hexdigest(),
        "import_run_id": import_run.id,
    }

    values.update(overrides)

    return ClaimVersion(**values)


# --------------------------------------------------
# Schema and claim identity
# --------------------------------------------------

def test_claim_tables_created(claim_engine):
    tables = inspect(claim_engine).get_table_names()

    assert "claims" in tables
    assert "claim_versions" in tables


def test_create_claim(db):
    claim = persist_claim(db)

    assert claim.id is not None
    assert claim.account_id == "H001"
    assert claim.claim_number == "CLM-001"
    assert claim.expected_amount_cents == 1000000
    assert claim.status == ClaimStatus.NEW.value
    assert claim.created_at is not None
    assert claim.updated_at is not None


def test_duplicate_claim_identity_rejected(db):
    persist_claim(db)

    db.add(make_claim())

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


def test_same_claim_number_different_accounts(db):
    first = persist_claim(
        db,
        account_id="H001",
    )

    second = persist_claim(
        db,
        account_id="H002",
    )

    assert first.id != second.id
    assert first.claim_number == second.claim_number
    assert first.account_id != second.account_id


def test_claim_requires_valid_account(db):
    db.add(
        make_claim(account_id="UNKNOWN")
    )

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


def test_empty_claim_number_rejected(db):
    db.add(
        make_claim(claim_number=" ")
    )

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


# --------------------------------------------------
# Financial validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "field",
    [
        "billed_amount_cents",
        "expected_amount_cents",
    ],
)
def test_negative_claim_amount_rejected(db, field):
    db.add(
        make_claim(**{field: -100})
    )

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


# --------------------------------------------------
# Missing source information
# --------------------------------------------------

def test_missing_payer_allowed(db):
    claim = persist_claim(
        db,
        payer_name=None,
    )

    assert claim.payer_name is None


def test_missing_follow_up_allowed(db):
    claim = persist_claim(
        db,
        next_follow_up=None,
    )

    assert claim.next_follow_up is None


# --------------------------------------------------
# Appeal deadline business rules
# --------------------------------------------------

def test_appeal_deadline_uses_receipt_date(db):
    claim = persist_claim(db)

    assert claim.appeal_deadline == date(
        2026, 7, 14
    )

    assert claim.appeal_deadline != (
        claim.denial_date + timedelta(days=180)
    )

    assert claim.has_unknown_deadline is False


def test_missing_receipt_date_unknown_deadline(db):
    claim = persist_claim(
        db,
        denial_received_date=None,
    )

    assert claim.appeal_deadline is None
    assert claim.has_unknown_deadline is True


def test_corrected_receipt_recalculates_deadline(db):
    claim = persist_claim(db)

    original_deadline = claim.appeal_deadline

    claim.denial_received_date = date(
        2026, 1, 20
    )

    db.commit()

    assert claim.appeal_deadline == date(
        2026, 7, 19
    )

    assert claim.appeal_deadline != original_deadline


# --------------------------------------------------
# Workflow and status validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "field",
    [
        "source_status",
        "status",
    ],
)
def test_invalid_claim_status_rejected(db, field):
    db.add(
        make_claim(**{field: "Invalid Status"})
    )

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


def test_source_and_workflow_status_independent(db):
    claim = persist_claim(
        db,
        source_status=ClaimStatus.NEW.value,
        status=ClaimStatus.APPEALED.value,
    )

    assert claim.source_status == "New"
    assert claim.status == "Appealed"

    claim.source_status = ClaimStatus.IN_REVIEW.value

    db.commit()

    assert claim.source_status == "In Review"
    assert claim.status == "Appealed"


def test_final_denial_detected(db):
    claim = persist_claim(
        db,
        status=ClaimStatus.DENIED_FINAL.value,
    )

    assert claim.is_finally_denied is True


def test_open_claim_not_finally_denied(db):
    claim = persist_claim(
        db,
        status=ClaimStatus.IN_REVIEW.value,
    )

    assert claim.is_finally_denied is False


# --------------------------------------------------
# Historical claim versions
# --------------------------------------------------

def test_create_claim_version(db):
    claim = persist_claim(db)
    import_run = make_import_run(db)

    version = make_version(claim, import_run)

    db.add(version)
    db.commit()

    assert version.id is not None
    assert version.claim_id == claim.id
    assert version.import_run_id == import_run.id
    assert version.snapshot["claim_number"] == "CLM-001"
    assert len(version.content_hash) == 64
    assert version.imported_at is not None


def test_duplicate_version_timestamp_rejected(db):
    claim = persist_claim(db)
    import_run = make_import_run(db)

    db.add(make_version(claim, import_run))
    db.commit()

    db.add(make_version(claim, import_run))

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


def test_multiple_distinct_claim_versions_allowed(db):
    claim = persist_claim(db)
    import_run = make_import_run(db)

    first = make_version(
        claim,
        import_run,
    )

    second = make_version(
        claim,
        import_run,
        source_created_at=(
            claim.source_created_at
            + timedelta(days=7)
        ),
    )

    db.add_all([first, second])
    db.commit()

    assert first.id != second.id
    assert first.claim_id == second.claim_id

    assert (
        second.source_created_at
        > first.source_created_at
    )

    assert db.query(ClaimVersion).count() == 2


def test_claim_version_requires_valid_claim(db):
    claim = persist_claim(db)
    import_run = make_import_run(db)

    version = make_version(
        claim,
        import_run,
        claim_id=999999,
    )

    db.add(version)

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


def test_claim_version_requires_valid_import_run(db):
    claim = persist_claim(db)
    import_run = make_import_run(db)

    version = make_version(
        claim,
        import_run,
        import_run_id=999999,
    )

    db.add(version)

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


def test_invalid_version_hash_length_rejected(db):
    claim = persist_claim(db)
    import_run = make_import_run(db)

    version = make_version(
        claim,
        import_run,
        content_hash="invalid-hash",
    )

    db.add(version)

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()
