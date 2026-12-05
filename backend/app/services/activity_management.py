"""Transactional activity creation and append-only corrections."""

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models import (
    Activity,
    ActivityCorrection,
    AuditLog,
    Claim,
    User,
)

from app.schemas.activity_management import (
    ActivityCreatedResponse,
    ActivityCorrectedResponse,
    CreateActivityRequest,
    CorrectActivityRequest,
)

from app.services.claim_detail import ClaimNotFoundError


class ActivityNotFoundError(ValueError):
    pass


class ActivityConflictError(ValueError):
    pass


class ActivityValidationError(ValueError):
    pass


class ActivityPermissionError(ValueError):
    pass


@contextmanager
def activity_transaction(
    db: Session,
) -> Iterator[None]:
    """Own an atomic write transaction.

    SQLite BEGIN IMMEDIATE serializes writers before
    reading the latest correction state.
    """

    if db.in_transaction():
        raise RuntimeError(
            "Activity writes require a fresh transaction"
        )

    with db.begin():
        if db.get_bind().dialect.name == "sqlite":
            db.execute(text("BEGIN IMMEDIATE"))

        yield


def require_active_analyst(
    db: Session,
    analyst_id: int,
) -> User:

    analyst = db.get(
        User,
        analyst_id,
        populate_existing=True,
    )

    if analyst is None or not analyst.is_active:
        raise ActivityPermissionError(
            "Active analyst required"
        )

    return analyst


def require_existing_claim(
    db: Session,
    claim_id: int,
) -> Claim:

    claim = db.get(Claim, claim_id)

    if claim is None:
        raise ClaimNotFoundError("Claim not found")

    return claim


def activity_snapshot(
    activity: Activity,
) -> dict[str, str]:

    return {
        "activity_date": activity.activity_date.isoformat(),
        "activity_type": activity.activity_type,
        "note": activity.note,
    }


def create_activity(
    db: Session,
    *,
    claim_id: int,
    analyst_id: int,
    payload: CreateActivityRequest,
) -> ActivityCreatedResponse:

    with activity_transaction(db):
        analyst = require_active_analyst(
            db, analyst_id,
        )

        require_existing_claim(db, claim_id)

        activity = Activity(
            claim_id=claim_id,
            activity_date=payload.activity_date,
            activity_type=payload.activity_type.value,
            author_name=analyst.full_name,
            user_id=analyst.id,
            note=payload.note,
        )

        db.add(activity)
        db.flush()

        db.add(AuditLog(
            user_id=analyst.id,
            action="ACTIVITY_CREATED",
            entity_type="activity",
            entity_id=str(activity.id),
            after_values={
                "claim_id": claim_id,
                "activity_id": activity.id,
                "activity_type": activity.activity_type,
                "activity_date": (
                    activity.activity_date.isoformat()
                ),
            },
        ))

        result = ActivityCreatedResponse(
            activity_id=activity.id,
            claim_id=claim_id,
        )

    return result


def correct_activity(
    db: Session,
    *,
    claim_id: int,
    activity_id: int,
    analyst_id: int,
    payload: CorrectActivityRequest,
) -> ActivityCorrectedResponse:

    with activity_transaction(db):
        analyst = require_active_analyst(
            db, analyst_id,
        )

        require_existing_claim(db, claim_id)

        activity = db.scalar(
            select(Activity)
            .where(
                Activity.id == activity_id,
                Activity.claim_id == claim_id,
            )
            .with_for_update()
        )

        if activity is None:
            raise ActivityNotFoundError(
                "Activity not found"
            )

        latest = db.scalar(
            select(ActivityCorrection)
            .where(
                ActivityCorrection.activity_id
                == activity_id
            )
            .order_by(
                ActivityCorrection.corrected_at.desc(),
                ActivityCorrection.id.desc(),
            )
            .limit(1)
        )

        latest_id = (
            latest.id if latest is not None else None
        )

        if payload.expected_correction_id != latest_id:
            raise ActivityConflictError(
                "Activity changed. Refresh before correcting."
            )

        previous = activity_snapshot(activity)

        if latest is not None:
            previous.update(latest.corrected_values)

        corrected = {
            "activity_date": (
                payload.activity_date.isoformat()
            ),
            "activity_type": payload.activity_type.value,
            "note": payload.note,
        }

        if previous == corrected:
            raise ActivityValidationError(
                "Correction must change at least one field"
            )

        correction = ActivityCorrection(
            activity_id=activity.id,
            previous_values=previous,
            corrected_values=corrected,
            reason=payload.reason,
            corrected_by=analyst.id,
        )

        db.add(correction)
        db.flush()

        changed_fields = [
            field
            for field in corrected
            if previous.get(field) != corrected[field]
        ]

        db.add(AuditLog(
            user_id=analyst.id,
            action="ACTIVITY_CORRECTED",
            entity_type="activity",
            entity_id=str(activity.id),
            before_values={
                "correction_id": latest_id,
            },
            after_values={
                "claim_id": claim_id,
                "correction_id": correction.id,
                "changed_fields": changed_fields,
            },
        ))

        result = ActivityCorrectedResponse(
            activity_id=activity.id,
            claim_id=claim_id,
            correction_id=correction.id,
        )

    return result
