import hashlib
from datetime import UTC, date, datetime

import pytest
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.enums import ActivityType, ClaimStatus
from app.db.base import Base
from app.db.session import create_database_engine
from app.models import (
    Account,
    Activity,
    ActivityCorrection,
    Claim,
    ImportRun,
    User,
)
from app.services.financial import (
    get_claim_financial_summary,
)


# ==================================================
# DATABASE FIXTURES
# ==================================================

@pytest.fixture
def activity_engine(tmp_path):
    database_path = tmp_path / "activities.db"

    engine = create_database_engine(
        f"sqlite:///{database_path.as_posix()}"
    )

    Base.metadata.create_all(engine)

    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def db(activity_engine):
    with Session(activity_engine) as session:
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
        source_status=ClaimStatus.NEW.value,
        status=ClaimStatus.NEW.value,
        source_created_at=datetime(
            2026, 1, 20, tzinfo=UTC
        ),
    )

    db.add(record)
    db.commit()

    return record


@pytest.fixture
def import_run(db, analyst):
    run = ImportRun(
        dataset_type="activities",
        filename="activities.csv",
        file_hash=hashlib.sha256(
            b"test-activity-file"
        ).hexdigest(),
        imported_by=analyst.id,
    )

    db.add(run)
    db.commit()

    return run


# ==================================================
# TEST DATA HELPERS
# ==================================================

def make_activity(claim, analyst, **overrides):
    values = {
        "claim_id": claim.id,
        "activity_date": date(2026, 2, 10),
        "activity_type": ActivityType.CALL.value,
        "author_name": analyst.full_name,
        "user_id": analyst.id,
        "note": "Payer promised $5000.",
        "source_fingerprint": None,
        "import_run_id": None,
    }

    values.update(overrides)

    return Activity(**values)


def persist_activity(
    db,
    claim,
    analyst,
    **overrides,
):
    activity = make_activity(
        claim,
        analyst,
        **overrides,
    )

    db.add(activity)
    db.commit()

    return activity


def make_imported_activity(
    claim,
    analyst,
    import_run,
    **overrides,
):
    values = {
        "author_name": "Historical Author",
        "user_id": None,
        "source_fingerprint": hashlib.sha256(
            b"test-imported-activity"
        ).hexdigest(),
        "import_run_id": import_run.id,
    }

    values.update(overrides)

    return make_activity(
        claim,
        analyst,
        **values,
    )


def make_correction(
    activity,
    reviewer,
    **overrides,
):
    values = {
        "activity_id": activity.id,
        "previous_values": {
            "activity_date": "2026-02-10",
            "activity_type": "Call",
            "note": "Payer promised $5000.",
        },
        "corrected_values": {
            "activity_date": "2026-02-10",
            "activity_type": "Call",
            "note": "Payer promised $3000.",
        },
        "reason": "Incorrect amount recorded.",
        "corrected_by": reviewer.id,
    }

    values.update(overrides)

    return ActivityCorrection(**values)


def persist_correction(
    db,
    activity,
    reviewer,
    **overrides,
):
    correction = make_correction(
        activity,
        reviewer,
        **overrides,
    )

    db.add(correction)
    db.commit()

    return correction


def assert_insert_rejected(db, record):
    db.add(record)

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


# ==================================================
# 1. SCHEMA AND ACTIVITY PERSISTENCE
# 3 TESTS
# ==================================================

def test_activity_tables_created(activity_engine):
    tables = inspect(
        activity_engine
    ).get_table_names()

    assert "activities" in tables
    assert "activity_corrections" in tables


def test_create_manual_activity(db, claim, analyst):
    activity = persist_activity(
        db, claim, analyst
    )

    assert activity.id is not None
    assert activity.claim_id == claim.id
    assert activity.user_id == analyst.id
    assert activity.author_name == analyst.full_name
    assert activity.is_manual is True
    assert activity.is_imported is False
    assert activity.created_at.tzinfo == UTC


def test_create_imported_activity(
    db, claim, analyst, import_run
):
    activity = make_imported_activity(
        claim, analyst, import_run
    )

    db.add(activity)
    db.commit()

    assert activity.id is not None
    assert activity.user_id is None
    assert activity.author_name == "Historical Author"
    assert activity.import_run_id == import_run.id
    assert activity.is_imported is True
    assert activity.is_manual is False


# ==================================================
# 2. SUPPORTED ACTIVITY TYPES
# 5 TESTS
# ==================================================

@pytest.mark.parametrize(
    "activity_type",
    ["Call", "Email", "Chat", "Note"],
)
def test_supported_activity_types(
    db, claim, analyst, activity_type
):
    activity = persist_activity(
        db,
        claim,
        analyst,
        activity_type=activity_type,
    )

    assert activity.activity_type == activity_type


def test_invalid_activity_type_rejected(
    db, claim, analyst
):
    activity = make_activity(
        claim,
        analyst,
        activity_type="Unknown",
    )

    assert_insert_rejected(db, activity)


# ==================================================
# 3. ACTIVITY CONTENT VALIDATION
# 4 TESTS
# ==================================================

@pytest.mark.parametrize(
    "field,value",
    [
        ("author_name", ""),
        ("author_name", "   "),
        ("note", ""),
        ("note", "   "),
    ],
)
def test_empty_activity_content_rejected(
    db, claim, analyst, field, value
):
    activity = make_activity(
        claim,
        analyst,
        **{field: value},
    )

    assert_insert_rejected(db, activity)


# ==================================================
# 4. SOURCE ATTRIBUTION AND FINGERPRINT VALIDATION
# 6 TESTS
# ==================================================

def test_manual_activity_requires_user(
    db, claim, analyst
):
    activity = make_activity(
        claim,
        analyst,
        user_id=None,
    )

    assert_insert_rejected(db, activity)


def test_imported_activity_requires_fingerprint(
    db, claim, analyst, import_run
):
    activity = make_imported_activity(
        claim,
        analyst,
        import_run,
        source_fingerprint=None,
    )

    assert_insert_rejected(db, activity)


def test_fingerprint_requires_import_run(
    db, claim, analyst
):
    activity = make_activity(
        claim,
        analyst,
        source_fingerprint="a" * 64,
    )

    assert_insert_rejected(db, activity)


@pytest.mark.parametrize(
    "fingerprint",
    ["a" * 63, "a" * 65],
)
def test_invalid_fingerprint_length_rejected(
    db, claim, analyst, import_run, fingerprint
):
    activity = make_imported_activity(
        claim,
        analyst,
        import_run,
        source_fingerprint=fingerprint,
    )

    assert_insert_rejected(db, activity)


def test_imported_activity_can_reference_known_user(
    db, claim, analyst, import_run
):
    activity = make_imported_activity(
        claim,
        analyst,
        import_run,
        user_id=analyst.id,
    )

    db.add(activity)
    db.commit()

    assert activity.is_imported is True
    assert activity.user_id == analyst.id


# ==================================================
# 5. DUPLICATE ACTIVITY PROTECTION
# 3 TESTS
# ==================================================

def test_duplicate_imported_activity_rejected(
    db, claim, analyst, import_run
):
    original = make_imported_activity(
        claim, analyst, import_run
    )

    db.add(original)
    db.commit()

    duplicate = make_imported_activity(
        claim, analyst, import_run
    )

    assert_insert_rejected(db, duplicate)

    assert db.query(Activity).count() == 1


def test_distinct_imported_fingerprints_allowed(
    db, claim, analyst, import_run
):
    first = make_imported_activity(
        claim,
        analyst,
        import_run,
        source_fingerprint="a" * 64,
    )

    second = make_imported_activity(
        claim,
        analyst,
        import_run,
        source_fingerprint="b" * 64,
    )

    db.add_all([first, second])
    db.commit()

    assert db.query(Activity).count() == 2


def test_identical_manual_activities_allowed(
    db, claim, analyst
):
    first = persist_activity(
        db, claim, analyst
    )

    second = persist_activity(
        db, claim, analyst
    )

    assert first.id != second.id
    assert first.source_fingerprint is None
    assert second.source_fingerprint is None
    assert db.query(Activity).count() == 2


# ==================================================
# 6. ACTIVITY REFERENTIAL INTEGRITY
# 3 TESTS
# ==================================================

def test_activity_requires_valid_claim(
    db, claim, analyst
):
    activity = make_activity(
        claim,
        analyst,
        claim_id=999999,
    )

    assert_insert_rejected(db, activity)


def test_activity_requires_valid_user(
    db, claim, analyst
):
    activity = make_activity(
        claim,
        analyst,
        user_id=999999,
    )

    assert_insert_rejected(db, activity)


def test_activity_requires_valid_import_run(
    db, claim, analyst, import_run
):
    activity = make_imported_activity(
        claim,
        analyst,
        import_run,
        import_run_id=999999,
    )

    assert_insert_rejected(db, activity)


# ==================================================
# 7. CORRECTION PERSISTENCE AND HISTORY
# 4 TESTS
# ==================================================

def test_create_activity_correction(
    db, claim, analyst, reviewer
):
    activity = persist_activity(
        db, claim, analyst
    )

    correction = persist_correction(
        db, activity, reviewer
    )

    assert correction.id is not None
    assert correction.activity_id == activity.id
    assert correction.corrected_by == reviewer.id
    assert correction.reason == "Incorrect amount recorded."
    assert correction.corrected_at.tzinfo == UTC


def test_correction_preserves_original_activity(
    db, claim, analyst, reviewer
):
    activity = persist_activity(
        db, claim, analyst
    )

    correction = persist_correction(
        db, activity, reviewer
    )

    db.refresh(activity)

    assert activity.note == "Payer promised $5000."
    assert activity.user_id == analyst.id

    assert correction.previous_values["note"] == (
        "Payer promised $5000."
    )

    assert correction.corrected_values["note"] == (
        "Payer promised $3000."
    )


def test_multiple_corrections_preserve_history(
    db, claim, analyst, reviewer
):
    activity = persist_activity(
        db, claim, analyst
    )

    first = persist_correction(
        db, activity, reviewer
    )

    second = persist_correction(
        db,
        activity,
        analyst,
        previous_values=dict(
            first.corrected_values
        ),
        corrected_values={
            "activity_date": "2026-02-10",
            "activity_type": "Call",
            "note": "Payer promised $2500.",
        },
        reason="Verified amount again.",
    )

    assert first.id != second.id

    assert db.query(
        ActivityCorrection
    ).count() == 2

    assert second.previous_values == (
        first.corrected_values
    )

    db.refresh(activity)

    assert activity.note == "Payer promised $5000."


def test_correction_order_is_deterministic(
    db, claim, analyst, reviewer
):
    activity = persist_activity(
        db, claim, analyst
    )

    timestamp = datetime(
        2026, 2, 11, 12, 0, tzinfo=UTC
    )

    first = persist_correction(
        db,
        activity,
        reviewer,
        corrected_at=timestamp,
    )

    second = persist_correction(
        db,
        activity,
        reviewer,
        corrected_at=timestamp,
        previous_values=dict(first.corrected_values),
        corrected_values={
            "activity_date": "2026-02-10",
            "activity_type": "Call",
            "note": "Payer promised $2500.",
        },
        reason="Second correction.",
    )

    records = db.scalars(
        select(ActivityCorrection)
        .where(
            ActivityCorrection.activity_id
            == activity.id
        )
        .order_by(
            ActivityCorrection.corrected_at,
            ActivityCorrection.id,
        )
    ).all()

    assert [record.id for record in records] == [
        first.id,
        second.id,
    ]


# ==================================================
# 8. CORRECTION VALIDATION
# 7 TESTS
# ==================================================

@pytest.mark.parametrize(
    "reason",
    ["", "   ", None],
)
def test_invalid_correction_reason_rejected(
    db, claim, analyst, reviewer, reason
):
    activity = persist_activity(
        db, claim, analyst
    )

    correction = make_correction(
        activity,
        reviewer,
        reason=reason,
    )

    assert_insert_rejected(db, correction)


@pytest.mark.parametrize(
    "field",
    ["previous_values", "corrected_values"],
)
def test_missing_correction_snapshot_rejected(
    db, claim, analyst, reviewer, field
):
    activity = persist_activity(
        db, claim, analyst
    )

    correction = make_correction(
        activity,
        reviewer,
        **{field: None},
    )

    assert_insert_rejected(db, correction)


def test_correction_requires_valid_activity(
    db, claim, analyst, reviewer
):
    activity = persist_activity(
        db, claim, analyst
    )

    correction = make_correction(
        activity,
        reviewer,
        activity_id=999999,
    )

    assert_insert_rejected(db, correction)


def test_correction_requires_valid_user(
    db, claim, analyst, reviewer
):
    activity = persist_activity(
        db, claim, analyst
    )

    correction = make_correction(
        activity,
        reviewer,
        corrected_by=999999,
    )

    assert_insert_rejected(db, correction)


# ==================================================
# 9. HISTORICAL RECORD DELETION PROTECTION
# 4 TESTS
# ==================================================

def test_claim_with_activities_cannot_be_deleted(
    db, claim, analyst
):
    persist_activity(db, claim, analyst)

    db.delete(claim)

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()

    assert db.query(Claim).count() == 1
    assert db.query(Activity).count() == 1


def test_activity_author_cannot_be_deleted(
    db, claim, analyst
):
    persist_activity(db, claim, analyst)

    db.delete(analyst)

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()

    assert db.query(User).count() == 2
    assert db.query(Activity).count() == 1


def test_activity_with_corrections_cannot_be_deleted(
    db, claim, analyst, reviewer
):
    activity = persist_activity(
        db, claim, analyst
    )

    persist_correction(
        db, activity, reviewer
    )

    db.delete(activity)

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()

    assert db.query(Activity).count() == 1
    assert db.query(ActivityCorrection).count() == 1


def test_correcting_user_cannot_be_deleted(
    db, claim, analyst, reviewer
):
    activity = persist_activity(
        db, claim, analyst
    )

    persist_correction(
        db, activity, reviewer
    )

    db.delete(reviewer)

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()

    assert db.query(User).count() == 2
    assert db.query(ActivityCorrection).count() == 1


# ==================================================
# 10. FINANCIAL RECOVERY INDEPENDENCE
# 1 TEST
# ==================================================

def test_payment_promise_is_not_actual_recovery(
    db, claim, analyst, reviewer
):
    activity = persist_activity(
        db,
        claim,
        analyst,
        note="Payer promised $5000.",
    )

    before = get_claim_financial_summary(
        db, claim.id
    )

    persist_correction(
        db, activity, reviewer
    )

    after = get_claim_financial_summary(
        db, claim.id
    )

    assert before.recovered_amount_cents == 0
    assert after.recovered_amount_cents == 0

    assert after.expected_amount_cents == 1000000
    assert after.outstanding_amount_cents == 1000000
    assert after.payment_count == 0
    assert before == after
