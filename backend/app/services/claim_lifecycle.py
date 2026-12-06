"""Transactional claim lifecycle management."""

from contextlib import contextmanager
from datetime import datetime, timedelta

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.db.types import utc_now
from app.models import AuditLog, Claim, User
from app.schemas.claim_lifecycle import (
    ChangeClaimStatusRequest,
    ClaimLifecycleResponse,
    ClaimStatusHistoryItem,
    ClaimStatusHistoryResponse,
    LifecycleRequest,
    ReopenClaimRequest,
)
from app.services.claim_detail import ClaimNotFoundError


class LifecycleConflictError(ValueError):
    """The analyst submitted an outdated workflow state."""


class LifecycleTransitionError(ValueError):
    """The requested workflow transition is not permitted."""


class LifecyclePermissionError(ValueError):
    """An active analyst is required."""


NORMAL_TRANSITIONS = {
    "New": frozenset({
        "In Review",
        "Paid",
        "Denied - Final",
    }),
    "In Review": frozenset({
        "Appealed",
        "Paid",
        "Denied - Final",
    }),
    "Appealed": frozenset({
        "In Review",
        "Paid",
        "Denied - Final",
    }),
    "Paid": frozenset(),
    "Denied - Final": frozenset(),
}

REOPENABLE_STATUSES = frozenset({
    "Paid",
    "Denied - Final",
})

LIFECYCLE_ACTIONS = (
    "CLAIM_STATUS_CHANGED",
    "CLAIM_REOPENED",
)


@contextmanager
def lifecycle_transaction(db: Session):
    """Provide an isolated lifecycle write transaction."""

    if db.in_transaction():
        raise RuntimeError(
            "Lifecycle writes require a fresh transaction"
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
        raise LifecyclePermissionError(
            "Active analyst required"
        )

    return analyst


def lock_claim(
    db: Session,
    claim_id: int,
) -> Claim:
    """Retrieve the latest claim state for modification."""

    claim = db.scalar(
        select(Claim)
        .where(Claim.id == claim_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )

    if claim is None:
        raise ClaimNotFoundError("Claim not found")

    return claim


def validate_expected_state(
    claim: Claim,
    payload: LifecycleRequest,
) -> None:
    """Reject outdated workflow modifications."""

    if (
        claim.status != payload.expected_status.value
        or claim.workflow_updated_at
        != payload.expected_workflow_updated_at
    ):
        raise LifecycleConflictError(
            "Claim workflow changed. Refresh before updating."
        )


def next_workflow_timestamp(
    claim: Claim,
) -> datetime:
    """Ensure each workflow update advances its revision."""

    timestamp = utc_now()

    previous = claim.workflow_updated_at

    if previous is not None and timestamp <= previous:
        timestamp = previous + timedelta(microseconds=1)

    return timestamp


def persist_transition(
    db: Session,
    *,
    claim: Claim,
    analyst: User,
    new_status: str,
    action: str,
    reason: str | None,
) -> ClaimLifecycleResponse:
    """Persist workflow changes and their audit record."""

    previous_status = claim.status
    previous_timestamp = claim.workflow_updated_at

    timestamp = next_workflow_timestamp(claim)

    claim.status = new_status
    claim.workflow_updated_at = timestamp

    audit = AuditLog(
        user_id=analyst.id,
        action=action,
        entity_type="claim",
        entity_id=str(claim.id),
        before_values={
            "status": previous_status,
            "workflow_updated_at": (
                previous_timestamp.isoformat()
                if previous_timestamp is not None
                else None
            ),
        },
        after_values={
            "status": new_status,
            "workflow_updated_at": timestamp.isoformat(),
        },
        reason=reason,
        created_at=timestamp,
    )

    db.add(audit)
    db.flush()

    return ClaimLifecycleResponse(
        claim_id=claim.id,
        previous_status=previous_status,
        status=new_status,
        workflow_updated_at=timestamp,
        audit_id=audit.id,
    )


def change_claim_status(
    db: Session,
    *,
    claim_id: int,
    analyst_id: int,
    payload: ChangeClaimStatusRequest,
) -> ClaimLifecycleResponse:
    """Apply an allowed normal workflow transition."""

    with lifecycle_transaction(db):

        analyst = require_active_analyst(
            db, analyst_id
        )

        claim = lock_claim(db, claim_id)

        validate_expected_state(claim, payload)

        destination = payload.new_status.value

        allowed = NORMAL_TRANSITIONS.get(
            claim.status,
            frozenset(),
        )

        if destination not in allowed:
            raise LifecycleTransitionError(
                "Requested status transition is not permitted"
            )

        return persist_transition(
            db,
            claim=claim,
            analyst=analyst,
            new_status=destination,
            action="CLAIM_STATUS_CHANGED",
            reason=payload.reason,
        )


def reopen_claim(
    db: Session,
    *,
    claim_id: int,
    analyst_id: int,
    payload: ReopenClaimRequest,
) -> ClaimLifecycleResponse:
    """Reopen a closed claim with an attributed reason."""

    with lifecycle_transaction(db):

        analyst = require_active_analyst(
            db, analyst_id
        )

        claim = lock_claim(db, claim_id)

        validate_expected_state(claim, payload)

        if claim.status not in REOPENABLE_STATUSES:
            raise LifecycleTransitionError(
                "Only closed claims can be reopened"
            )

        return persist_transition(
            db,
            claim=claim,
            analyst=analyst,
            new_status="In Review",
            action="CLAIM_REOPENED",
            reason=payload.reason,
        )


def get_claim_status_history(
    db: Session,
    *,
    claim_id: int,
    offset: int = 0,
    limit: int = 50,
) -> ClaimStatusHistoryResponse:
    """Retrieve paginated analyst lifecycle history."""

    if offset < 0 or not 1 <= limit <= 100:
        raise ValueError("Invalid pagination")

    claim = db.get(
        Claim,
        claim_id,
        populate_existing=True,
    )

    if claim is None:
        raise ClaimNotFoundError("Claim not found")

    filters = (
        AuditLog.entity_type == "claim",
        AuditLog.entity_id == str(claim_id),
        AuditLog.action.in_(LIFECYCLE_ACTIONS),
    )

    total = db.scalar(
        select(func.count())
        .select_from(AuditLog)
        .where(*filters)
    )

    records = db.scalars(
        select(AuditLog)
        .where(*filters)
        .order_by(
            AuditLog.created_at.desc(),
            AuditLog.id.desc(),
        )
        .offset(offset)
        .limit(limit)
    ).all()

    items = [
        ClaimStatusHistoryItem(
            audit_id=record.id,
            action=record.action,
            previous_status=record.before_values["status"],
            status=record.after_values["status"],
            analyst_id=record.user_id,
            reason=record.reason,
            created_at=record.created_at,
        )
        for record in records
    ]

    return ClaimStatusHistoryResponse(
        claim_id=claim.id,
        status=claim.status,
        workflow_updated_at=claim.workflow_updated_at,
        items=items,
        total=total,
        offset=offset,
        limit=limit,
    )
