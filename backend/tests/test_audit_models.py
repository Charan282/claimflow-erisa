from datetime import UTC, date, datetime

import pytest
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.enums import ClaimStatus
from app.db.base import Base
from app.db.session import create_database_engine
from app.models import Account, AuditLog, Claim, User


# ==================================================
# DATABASE FIXTURES
# ==================================================

@pytest.fixture
def audit_engine(tmp_path):
    database_path = tmp_path / "audit.db"

    engine = create_database_engine(
        f"sqlite:///{database_path.as_posix()}"
    )

    Base.metadata.create_all(engine)

    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def db(audit_engine):
    with Session(audit_engine) as session:
        account = Account(
            account_id="H001",
            hospital_name="Test Hospital",
            city="Plano",
            state="TX",
        )

        analyst = User(
            email="analyst@example.com",
            full_name="Test Analyst",
            password_hash="test-only-placeholder",
        )

        reviewer = User(
            email="reviewer@example.com",
            full_name="Test Reviewer",
            password_hash="test-only-placeholder",
        )

        session.add_all([
            account,
            analyst,
            reviewer,
        ])

        session.commit()

        yield session


@pytest.fixture
def analyst(db):
    return db.scalars(
        select(User).where(
            User.email == "analyst@example.com"
        )
    ).one()


@pytest.fixture
def reviewer(db):
    return db.scalars(
        select(User).where(
            User.email == "reviewer@example.com"
        )
    ).one()


@pytest.fixture
def claim(db):
    record = Claim(
        account_id="H001",
        claim_number="CLM-001",
        patient_ref="TEST-P001",
        payer_name="Test Insurance",
        date_of_service=date(2026, 1, 1),
        billed_amount_cents=1500000,
        expected_amount_cents=1000000,
        denial_date=date(2026, 1, 10),
        denial_received_date=date(2026, 1, 15),
        denial_reason="Test denial",
        source_status=ClaimStatus.DENIED_FINAL.value,
        status=ClaimStatus.DENIED_FINAL.value,
        source_created_at=datetime(
            2026, 1, 20, tzinfo=UTC
        ),
    )

    db.add(record)
    db.commit()

    return record


# ==================================================
# TEST DATA HELPERS
# ==================================================

def make_audit(analyst, **overrides):
    values = {
        "user_id": analyst.id,
        "action": "CLAIM_STATUS_CHANGED",
        "entity_type": "claim",
        "entity_id": "101",
        "before_values": {
            "status": "New",
        },
        "after_values": {
            "status": "In Review",
        },
        "reason": None,
    }

    values.update(overrides)

    return AuditLog(**values)


def persist_audit(db, analyst, **overrides):
    record = make_audit(
        analyst,
        **overrides,
    )

    db.add(record)
    db.commit()

    return record


def make_reopening(analyst, **overrides):
    values = {
        "action": "CLAIM_REOPENED",
        "before_values": {
            "status": "Denied - Final",
        },
        "after_values": {
            "status": "In Review",
        },
        "reason": "New documentation received.",
    }

    values.update(overrides)

    return make_audit(
        analyst,
        **values,
    )


def assert_insert_rejected(db, record):
    db.add(record)

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


# ==================================================
# 1. SCHEMA AND AUDIT PERSISTENCE
# 5 TESTS
# ==================================================

def test_audit_table_created(audit_engine):
    tables = inspect(
        audit_engine
    ).get_table_names()

    assert "audit_logs" in tables


def test_create_user_generated_audit(
    db, analyst
):
    record = persist_audit(
        db, analyst
    )

    assert record.id is not None
    assert record.user_id == analyst.id
    assert record.action == "CLAIM_STATUS_CHANGED"
    assert record.is_user_generated is True
    assert record.is_system_generated is False
    assert record.created_at.tzinfo == UTC


def test_create_system_generated_audit(
    db, analyst
):
    record = persist_audit(
        db,
        analyst,
        user_id=None,
        action="SYSTEM_INITIALIZED",
        entity_type="system",
        entity_id="claimflow",
        before_values=None,
        after_values={
            "status": "initialized",
        },
    )

    assert record.user_id is None
    assert record.is_system_generated is True
    assert record.is_user_generated is False


def test_audit_json_snapshots_persist(
    db, analyst
):
    record = persist_audit(
        db,
        analyst,
        before_values={
            "status": "New",
            "expected_amount_cents": 1000000,
        },
        after_values={
            "status": "In Review",
            "expected_amount_cents": 1200000,
        },
    )

    record_id = record.id

    db.expunge_all()

    stored = db.get(
        AuditLog,
        record_id,
    )

    assert stored.before_values == {
        "status": "New",
        "expected_amount_cents": 1000000,
    }

    assert stored.after_values == {
        "status": "In Review",
        "expected_amount_cents": 1200000,
    }


def test_optional_audit_fields_can_be_null(
    db, analyst
):
    record = persist_audit(
        db,
        analyst,
        before_values=None,
        after_values=None,
        reason=None,
    )

    assert record.before_values is None
    assert record.after_values is None
    assert record.reason is None


# ==================================================
# 2. REQUIRED FIELD VALIDATION
# 12 TESTS
# ==================================================

@pytest.mark.parametrize(
    "field",
    [
        "action",
        "entity_type",
        "entity_id",
    ],
)
@pytest.mark.parametrize(
    "value",
    [
        "",
        "   ",
        " padded ",
        None,
    ],
)
def test_invalid_required_audit_field_rejected(
    db, analyst, field, value
):
    record = make_audit(
        analyst,
        **{field: value},
    )

    assert_insert_rejected(
        db,
        record,
    )


# ==================================================
# 3. OPTIONAL REASON VALIDATION
# 2 TESTS
# ==================================================

@pytest.mark.parametrize(
    "reason",
    ["", "   "],
)
def test_empty_optional_reason_rejected(
    db, analyst, reason
):
    record = make_audit(
        analyst,
        reason=reason,
    )

    assert_insert_rejected(
        db,
        record,
    )


# ==================================================
# 4. CLAIM REOPENING REQUIREMENTS
# 4 TESTS
# ==================================================

def test_valid_claim_reopening_audit(
    db, analyst
):
    record = make_reopening(
        analyst
    )

    db.add(record)
    db.commit()

    assert record.id is not None
    assert record.action == "CLAIM_REOPENED"
    assert record.user_id == analyst.id

    assert record.reason == (
        "New documentation received."
    )

    assert record.before_values["status"] == (
        "Denied - Final"
    )

    assert record.after_values["status"] == (
        "In Review"
    )


@pytest.mark.parametrize(
    "reason",
    [None, ""],
)
def test_reopening_without_reason_rejected(
    db, analyst, reason
):
    record = make_reopening(
        analyst,
        reason=reason,
    )

    assert_insert_rejected(
        db,
        record,
    )


def test_reopening_without_user_rejected(
    db, analyst
):
    record = make_reopening(
        analyst,
        user_id=None,
    )

    assert_insert_rejected(
        db,
        record,
    )


# ==================================================
# 5. USER REFERENTIAL INTEGRITY
# 2 TESTS
# ==================================================

def test_audit_requires_valid_user_when_provided(
    db, analyst
):
    record = make_audit(
        analyst,
        user_id=999999,
    )

    assert_insert_rejected(
        db,
        record,
    )


def test_user_with_audit_history_cannot_be_deleted(
    db, analyst
):
    persist_audit(
        db,
        analyst,
    )

    db.delete(analyst)

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()

    assert db.query(User).count() == 2
    assert db.query(AuditLog).count() == 1


# ==================================================
# 6. HISTORICAL RETRIEVAL AND ORDERING
# 3 TESTS
# ==================================================

def test_multiple_audit_events_preserve_history(
    db, analyst, reviewer
):
    first = persist_audit(
        db,
        analyst,
        action="CLAIM_IMPORTED",
        before_values=None,
        after_values={
            "status": "New",
        },
    )

    second = persist_audit(
        db,
        reviewer,
        before_values={
            "status": "New",
        },
        after_values={
            "status": "In Review",
        },
    )

    third = persist_audit(
        db,
        analyst,
        before_values={
            "status": "In Review",
        },
        after_values={
            "status": "Appealed",
        },
    )

    records = db.scalars(
        select(AuditLog)
        .where(
            AuditLog.entity_type == "claim",
            AuditLog.entity_id == "101",
        )
        .order_by(AuditLog.id)
    ).all()

    assert [record.id for record in records] == [
        first.id,
        second.id,
        third.id,
    ]

    assert records[0].after_values["status"] == "New"
    assert records[1].after_values["status"] == "In Review"
    assert records[2].after_values["status"] == "Appealed"


def test_audit_history_isolated_by_entity(
    db, analyst
):
    target = persist_audit(
        db,
        analyst,
        entity_type="claim",
        entity_id="101",
    )

    persist_audit(
        db,
        analyst,
        entity_type="claim",
        entity_id="102",
    )

    persist_audit(
        db,
        analyst,
        action="ACTIVITY_CORRECTED",
        entity_type="activity",
        entity_id="101",
    )

    records = db.scalars(
        select(AuditLog).where(
            AuditLog.entity_type == "claim",
            AuditLog.entity_id == "101",
        )
    ).all()

    assert len(records) == 1
    assert records[0].id == target.id


def test_audit_order_is_deterministic(
    db, analyst
):
    timestamp = datetime(
        2026, 2, 10, 12, 0, tzinfo=UTC
    )

    first = persist_audit(
        db,
        analyst,
        created_at=timestamp,
    )

    second = persist_audit(
        db,
        analyst,
        created_at=timestamp,
    )

    records = db.scalars(
        select(AuditLog)
        .where(
            AuditLog.entity_type == "claim",
            AuditLog.entity_id == "101",
        )
        .order_by(
            AuditLog.created_at,
            AuditLog.id,
        )
    ).all()

    assert [record.id for record in records] == [
        first.id,
        second.id,
    ]


# ==================================================
# 7. TRANSACTIONAL INTEGRITY
# 2 TESTS
# ==================================================

def test_claim_update_and_audit_commit_together(
    db, claim, analyst
):
    claim_id = claim.id

    claim.status = ClaimStatus.IN_REVIEW.value

    record = make_reopening(
        analyst,
        entity_id=str(claim_id),
    )

    db.add(record)
    db.commit()

    db.expunge_all()

    stored_claim = db.get(
        Claim,
        claim_id,
    )

    stored_audit = db.scalars(
        select(AuditLog).where(
            AuditLog.entity_type == "claim",
            AuditLog.entity_id == str(claim_id),
        )
    ).one()

    assert stored_claim.status == (
        ClaimStatus.IN_REVIEW.value
    )

    assert stored_claim.source_status == (
        ClaimStatus.DENIED_FINAL.value
    )

    assert stored_audit.action == "CLAIM_REOPENED"

    assert stored_audit.before_values["status"] == (
        "Denied - Final"
    )

    assert stored_audit.after_values["status"] == (
        "In Review"
    )


def test_failed_audit_rolls_back_claim_update(
    db, claim, analyst
):
    claim_id = claim.id

    claim.status = ClaimStatus.IN_REVIEW.value

    # Force the claim UPDATE to reach the database
    # before attempting the invalid audit INSERT.
    db.flush()

    invalid_audit = make_reopening(
        analyst,
        entity_id=str(claim_id),
        reason=None,
    )

    db.add(invalid_audit)

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()
    db.expunge_all()

    stored_claim = db.get(
        Claim,
        claim_id,
    )

    assert stored_claim.status == (
        ClaimStatus.DENIED_FINAL.value
    )

    assert db.query(AuditLog).count() == 0
