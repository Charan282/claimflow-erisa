"""Authenticated claims management endpoints."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.dependencies import CurrentSession
from app.core.enums import ClaimStatus
from app.db.session import get_db
from app.schemas.claim_queue import QueueResponse
from app.services.claim_queue import get_claim_queue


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
