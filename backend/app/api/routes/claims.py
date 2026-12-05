"""Authenticated claims management endpoints."""

from typing import Annotated, Literal
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from app.api.dependencies import CurrentSession
from app.core.enums import ClaimStatus
from app.db.session import get_db
from app.schemas.claim_queue import QueueResponse
from app.services.claim_queue import get_claim_queue
from fastapi import HTTPException, Path
from app.schemas.claim_detail import (
    ActivityResponse,
    ClaimDetailResponse,
    ClaimLookupItem,
    ClaimVersionResponse,
    PaginatedResponse,
    PaymentResponse,
)
from app.services.claim_detail import (
    ClaimNotFoundError,
    get_claim_activities,
    get_claim_detail,
    get_claim_payments,
    get_claim_versions,
    lookup_claims,
)
from app.api.origin import require_trusted_origin
from app.schemas.activity_management import (
    ActivityCreatedResponse,
    ActivityCorrectedResponse,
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


router = APIRouter(
    prefix="/api/claims",
    tags=["Claims"],
)


DeadlineBucket = Literal[
    "overdue",
    "due_today",
    "due_soon",
    "due_later",
    "future",
    "unknown",
]


@router.get(
    "/queue",
    response_model=QueueResponse,
)
def claims_queue(
    session: CurrentSession,
    db: Annotated[Session, Depends(get_db)],
    search: Annotated[
        str | None,
        Query(max_length=200),
    ] = None,
    status: ClaimStatus | None = None,
    deadline_bucket: DeadlineBucket | None = None,
    account_id: Annotated[
        str | None,
        Query(max_length=100),
    ] = None,
    offset: Annotated[
        int,
        Query(ge=0),
    ] = 0,
    limit: Annotated[
        int,
        Query(ge=1, le=100),
    ] = 25,
) -> QueueResponse:

    result = get_claim_queue(
        db,
        search=search,
        status=status.value if status else None,
        deadline_bucket=deadline_bucket,
        account_id=account_id,
        offset=offset,
        limit=limit,
    )

    return QueueResponse.model_validate(result)


# Claim details and historical records




ClaimID = Annotated[int, Path(gt=0)]
PageOffset = Annotated[int, Query(ge=0)]
PageLimit = Annotated[int, Query(ge=1, le=100)]


@router.get(
    "",
    response_model=PaginatedResponse[ClaimLookupItem],
)
def all_claims(
    session: CurrentSession,
    db: Annotated[Session, Depends(get_db)],
    search: Annotated[
        str | None,
        Query(max_length=200),
    ] = None,
    status: ClaimStatus | None = None,
    offset: PageOffset = 0,
    limit: PageLimit = 25,
):
    return lookup_claims(
        db,
        search=search,
        status=status.value if status else None,
        offset=offset,
        limit=limit,
    )


@router.get(
    "/{claim_id}",
    response_model=ClaimDetailResponse,
)
def claim_detail(
    claim_id: ClaimID,
    session: CurrentSession,
    db: Annotated[Session, Depends(get_db)],
):
    try:
        return get_claim_detail(db, claim_id)

    except ClaimNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Claim not found",
        ) from None


@router.get(
    "/{claim_id}/payments",
    response_model=PaginatedResponse[PaymentResponse],
)
def claim_payments(
    claim_id: ClaimID,
    session: CurrentSession,
    db: Annotated[Session, Depends(get_db)],
    offset: PageOffset = 0,
    limit: PageLimit = 25,
):
    try:
        return get_claim_payments(
            db,
            claim_id,
            offset=offset,
            limit=limit,
        )

    except ClaimNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Claim not found",
        ) from None


@router.get(
    "/{claim_id}/activities",
    response_model=PaginatedResponse[ActivityResponse],
)
def claim_activities(
    claim_id: ClaimID,
    session: CurrentSession,
    db: Annotated[Session, Depends(get_db)],
    offset: PageOffset = 0,
    limit: PageLimit = 25,
):
    try:
        return get_claim_activities(
            db,
            claim_id,
            offset=offset,
            limit=limit,
        )

    except ClaimNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Claim not found",
        ) from None


@router.get(
    "/{claim_id}/versions",
    response_model=PaginatedResponse[ClaimVersionResponse],
)
def claim_versions(
    claim_id: ClaimID,
    session: CurrentSession,
    db: Annotated[Session, Depends(get_db)],
    offset: PageOffset = 0,
    limit: PageLimit = 25,
):
    try:
        return get_claim_versions(
            db,
            claim_id,
            offset=offset,
            limit=limit,
        )

    except ClaimNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Claim not found",
        ) from None


# Activity management





ActivityID = Annotated[int, Path(gt=0)]


@router.post(
    "/{claim_id}/activities",
    response_model=ActivityCreatedResponse,
    status_code=201,
    dependencies=[Depends(require_trusted_origin)],
)
def log_claim_activity(
    claim_id: ClaimID,
    payload: CreateActivityRequest,
    session: CurrentSession,
    db: Annotated[Session, Depends(get_db)],
):
    analyst_id = session.analyst.id

    # Authentication has already opened a read transaction.
    # Release it before starting the service write transaction.
    db.rollback()

    try:
        return create_activity(
            db,
            claim_id=claim_id,
            analyst_id=analyst_id,
            payload=payload,
        )

    except ClaimNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Claim not found",
        ) from None

    except ActivityPermissionError:
        raise HTTPException(
            status_code=403,
            detail="Active analyst required",
        ) from None


@router.post(
    "/{claim_id}/activities/{activity_id}/corrections",
    response_model=ActivityCorrectedResponse,
    status_code=201,
    dependencies=[Depends(require_trusted_origin)],
)
def correct_claim_activity(
    claim_id: ClaimID,
    activity_id: ActivityID,
    payload: CorrectActivityRequest,
    session: CurrentSession,
    db: Annotated[Session, Depends(get_db)],
):
    analyst_id = session.analyst.id

    db.rollback()

    try:
        return correct_activity(
            db,
            claim_id=claim_id,
            activity_id=activity_id,
            analyst_id=analyst_id,
            payload=payload,
        )

    except ClaimNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Claim not found",
        ) from None

    except ActivityNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Activity not found",
        ) from None

    except ActivityConflictError:
        raise HTTPException(
            status_code=409,
            detail="Activity changed. Refresh before correcting.",
        ) from None

    except ActivityValidationError:
        raise HTTPException(
            status_code=422,
            detail="Correction must change at least one field",
        ) from None

    except ActivityPermissionError:
        raise HTTPException(
            status_code=403,
            detail="Active analyst required",
        ) from None
