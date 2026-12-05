"""Regression tests for transactional activity management."""

from datetime import UTC, date, datetime, timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.enums import ActivityType, ClaimStatus
from app.db.base import Base
from app.db.session import create_database_engine
from app.db.types import utc_now
from app.models import (
    Account,
    Activity,
    ActivityCorrection,
    AuditLog,
    Claim,
    User,
)
from app.schemas.activity_management import (
    CreateActivityRequest,
    CorrectActivityRequest,
)
from app.services.activity_management import (
    ActivityConflictError,
    ActivityNotFoundError,
    ActivityPermissionError,
    ActivityValidationError,
    create_activity,
    correct_activity,
)
from app.services.claim_detail import ClaimNotFoundError
from app.services.financial import get_claim_financial_summary


@pytest.fixture
def environment(tmp_path):
    engine = create_database_engine(
        f"sqlite:///{tmp_path / 'activity_management.db'}"
    )

    Base.metadata.create_all(engine)

    try:
        with Session(
            engine,
            expire_on_commit=False,
        ) as db:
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
                is_active=True,
            )

            reviewer = User(
                email="reviewer@example.com",
                full_name="Test Reviewer",
                password_hash="test-only-placeholder",
                is_active=True,
            )

            inactive = User(
                email="inactive@example.com",
                full_name="Inactive Analyst",
                password_hash="test-only-placeholder",
                is_active=False,
            )

            db.add_all([
                account,
                analyst,
                reviewer,
                inactive,
            ])

            db.flush()

            claims = []

            for number in ("CLM-001", "CLM-002"):
                claim = Claim(
                    account_id="H001",
                    claim_number=number,
                    patient_ref=f"TEST-{number}",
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

                db.add(claim)
                claims.append(claim)

            db.commit()

            yield db, {
                "claim": claims[0].id,
                "other_claim": claims[1].id,
                "analyst": analyst.id,
                "reviewer": reviewer.id,
                "inactive": inactive.id,
            }

    finally:
        engine.dispose()


def activity_payload(**overrides):
    values = {
        "activity_date": date(2026, 2, 10),
        "activity_type": ActivityType.CALL,
        "note": "Payer promised $5000.",
    }

    values.update(overrides)

    return CreateActivityRequest(**values)


def correction_payload(**overrides):
    values = {
        "activity_date": date(2026, 2, 10),
        "activity_type": ActivityType.CALL,
        "note": "Payer promised $4000.",
        "reason": "Corrected payment promise",
        "expected_correction_id": None,
    }

    values.update(overrides)

    return CorrectActivityRequest(**values)


def log_activity(db, ids):
    return create_activity(
        db,
        claim_id=ids["claim"],
        analyst_id=ids["analyst"],
        payload=activity_payload(),
    )


def apply_correction(db, ids, activity_id, **overrides):
    return correct_activity(
        db,
        claim_id=ids["claim"],
        activity_id=activity_id,
        analyst_id=ids["reviewer"],
        payload=correction_payload(**overrides),
    )


def count_records(db, model):
    return db.scalar(
        select(func.count()).select_from(model)
    )


def test_create_activity(environment):
    db, ids = environment

    result = log_activity(db, ids)

    activity = db.get(Activity, result.activity_id)

    assert result.claim_id == ids["claim"]
    assert activity.claim_id == ids["claim"]
    assert activity.note == "Payer promised $5000."
    assert activity.activity_type == ActivityType.CALL.value


def test_analyst_attribution(environment):
    db, ids = environment

    result = log_activity(db, ids)

    activity = db.get(Activity, result.activity_id)

    assert activity.user_id == ids["analyst"]
    assert activity.author_name == "Test Analyst"


def test_create_activity_missing_claim(environment):
    db, ids = environment

    with pytest.raises(ClaimNotFoundError):
        create_activity(
            db,
            claim_id=999999,
            analyst_id=ids["analyst"],
            payload=activity_payload(),
        )

    assert count_records(db, Activity) == 0
    assert count_records(db, AuditLog) == 0


@pytest.mark.parametrize("analyst_key", ["inactive", "missing"])
def test_invalid_analyst_rejected(environment, analyst_key):
    db, ids = environment

    analyst_id = ids.get(analyst_key, 999999)

    with pytest.raises(ActivityPermissionError):
        create_activity(
            db,
            claim_id=ids["claim"],
            analyst_id=analyst_id,
            payload=activity_payload(),
        )

    assert count_records(db, Activity) == 0
    assert count_records(db, AuditLog) == 0


def test_first_correction(environment):
    db, ids = environment

    activity = log_activity(db, ids)

    result = apply_correction(
        db, ids, activity.activity_id
    )

    correction = db.get(
        ActivityCorrection,
        result.correction_id,
    )

    assert correction.activity_id == activity.activity_id
    assert correction.corrected_by == ids["reviewer"]
    assert correction.previous_values["note"] == (
        "Payer promised $5000."
    )
    assert correction.corrected_values["note"] == (
        "Payer promised $4000."
    )
    assert correction.reason == "Corrected payment promise"


def test_multiple_corrections_preserve_history(environment):
    db, ids = environment

    activity = log_activity(db, ids)

    first = apply_correction(
        db, ids, activity.activity_id
    )

    second = apply_correction(
        db,
        ids,
        activity.activity_id,
        note="Payer promised $3000.",
        expected_correction_id=first.correction_id,
    )

    original = db.get(Activity, activity.activity_id)

    first_record = db.get(
        ActivityCorrection, first.correction_id
    )

    second_record = db.get(
        ActivityCorrection, second.correction_id
    )

    assert original.note == "Payer promised $5000."

    assert first_record.corrected_values["note"] == (
        "Payer promised $4000."
    )

    assert second_record.previous_values == (
        first_record.corrected_values
    )

    assert second_record.corrected_values["note"] == (
        "Payer promised $3000."
    )

    assert count_records(db, ActivityCorrection) == 2


def test_stale_correction_rejected(environment):
    db, ids = environment

    activity = log_activity(db, ids)

    apply_correction(db, ids, activity.activity_id)

    with pytest.raises(ActivityConflictError):
        apply_correction(
            db,
            ids,
            activity.activity_id,
            note="Outdated correction",
            expected_correction_id=None,
        )

    assert count_records(db, ActivityCorrection) == 1
    assert count_records(db, AuditLog) == 2


def test_no_change_correction_rejected(environment):
    db, ids = environment

    activity = log_activity(db, ids)

    with pytest.raises(ActivityValidationError):
        apply_correction(
            db,
            ids,
            activity.activity_id,
            note="Payer promised $5000.",
        )

    assert count_records(db, ActivityCorrection) == 0
    assert count_records(db, AuditLog) == 1


def test_cross_claim_correction_rejected(environment):
    db, ids = environment

    activity = log_activity(db, ids)

    with pytest.raises(ActivityNotFoundError):
        correct_activity(
            db,
            claim_id=ids["other_claim"],
            activity_id=activity.activity_id,
            analyst_id=ids["reviewer"],
            payload=correction_payload(),
        )

    assert count_records(db, ActivityCorrection) == 0


def test_missing_activity_rejected(environment):
    db, ids = environment

    with pytest.raises(ActivityNotFoundError):
        apply_correction(db, ids, 999999)

    assert count_records(db, ActivityCorrection) == 0


def test_inactive_analyst_cannot_correct(environment):
    db, ids = environment

    activity = log_activity(db, ids)

    with pytest.raises(ActivityPermissionError):
        correct_activity(
            db,
            claim_id=ids["claim"],
            activity_id=activity.activity_id,
            analyst_id=ids["inactive"],
            payload=correction_payload(),
        )

    assert count_records(db, ActivityCorrection) == 0


def test_activity_creation_audit(environment):
    db, ids = environment

    result = log_activity(db, ids)

    audit = db.scalar(
        select(AuditLog).where(
            AuditLog.action == "ACTIVITY_CREATED"
        )
    )

    assert audit.user_id == ids["analyst"]
    assert audit.entity_type == "activity"
    assert audit.entity_id == str(result.activity_id)
    assert audit.after_values["claim_id"] == ids["claim"]


def test_correction_audit(environment):
    db, ids = environment

    activity = log_activity(db, ids)

    result = apply_correction(
        db, ids, activity.activity_id
    )

    audit = db.scalar(
        select(AuditLog).where(
            AuditLog.action == "ACTIVITY_CORRECTED"
        )
    )

    assert audit.user_id == ids["reviewer"]
    assert audit.before_values["correction_id"] is None

    assert audit.after_values["correction_id"] == (
        result.correction_id
    )

    assert audit.after_values["changed_fields"] == ["note"]


@pytest.mark.parametrize("operation", ["create", "correct"])
def test_audit_failure_rolls_back(
    environment, monkeypatch, operation
):
    db, ids = environment

    activity = None

    if operation == "correct":
        activity = log_activity(db, ids)

    original_add = db.add

    def failing_add(instance, *args, **kwargs):
        if isinstance(instance, AuditLog):
            raise RuntimeError("Simulated audit failure")

        return original_add(instance, *args, **kwargs)

    monkeypatch.setattr(db, "add", failing_add)

    with pytest.raises(
        RuntimeError,
        match="Simulated audit failure",
    ):
        if operation == "create":
            log_activity(db, ids)
        else:
            apply_correction(
                db, ids, activity.activity_id
            )

    expected = 0 if operation == "create" else 1

    assert count_records(db, Activity) == expected
    assert count_records(db, ActivityCorrection) == 0
    assert count_records(db, AuditLog) == expected


def test_existing_transaction_rejected(environment):
    db, ids = environment

    with db.begin():
        assert db.in_transaction()

        with pytest.raises(
            RuntimeError,
            match="fresh transaction",
        ):
            log_activity(db, ids)

        assert db.in_transaction()

    assert count_records(db, Activity) == 0
    assert count_records(db, AuditLog) == 0


def test_financial_isolation(environment):
    db, ids = environment

    activity = log_activity(db, ids)

    apply_correction(
        db, ids, activity.activity_id
    )

    summary = get_claim_financial_summary(
        db, ids["claim"]
    )

    assert summary.recovered_amount_cents == 0
    assert summary.outstanding_amount_cents == 1000000
    assert summary.payment_count == 0


@pytest.mark.parametrize(
    "overrides",
    [
        {"note": ""},
        {"note": "   "},
        {"note": "Invalid\x00note"},
        {"note": "a" * 10001},
        {"activity_type": "Unsupported"},
        {"unexpected_field": True},
    ],
)
def test_invalid_activity_payload(overrides):
    with pytest.raises(ValidationError):
        activity_payload(**overrides)


def test_future_activity_date_rejected():
    with pytest.raises(ValidationError):
        activity_payload(
            activity_date=(
                utc_now().date() + timedelta(days=1)
            )
        )


@pytest.mark.parametrize(
    "overrides",
    [
        {"reason": ""},
        {"reason": "   "},
        {"reason": "Invalid\x00reason"},
        {"reason": "a" * 2001},
        {"expected_correction_id": 0},
        {"expected_correction_id": -1},
    ],
)
def test_invalid_correction_payload(overrides):
    with pytest.raises(ValidationError):
        correction_payload(**overrides)


def test_correction_requires_expected_id():
    with pytest.raises(ValidationError):
        CorrectActivityRequest(
            activity_date=date(2026, 2, 10),
            activity_type=ActivityType.CALL,
            note="Corrected note",
            reason="Correction required",
        )
