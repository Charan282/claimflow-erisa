"""Authenticated recovery dashboard endpoint."""

from datetime import date
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
)

from sqlalchemy.orm import Session

from app.api.dependencies import CurrentSession
from app.db.session import get_db

from app.schemas.dashboard import DashboardResponse

from app.services.dashboard import (
    DashboardValidationError,
    get_dashboard,
)


router = APIRouter(
    prefix="/api/dashboard",
    tags=["Dashboard"],
)


@router.get(
    "",
    response_model=DashboardResponse,
)
def recovery_dashboard(
    session: CurrentSession,
    db: Annotated[Session, Depends(get_db)],
    start_date: date | None = None,
    end_date: date | None = None,
    account_id: Annotated[
        str | None,
        Query(min_length=1, max_length=100),
    ] = None,
    payer_name: Annotated[
        str | None,
        Query(min_length=1, max_length=300),
    ] = None,
):
    try:
        return get_dashboard(
            db,
            start_date=start_date,
            end_date=end_date,
            account_id=account_id,
            payer_name=payer_name,
        )

    except DashboardValidationError:
        raise HTTPException(
            status_code=422,
            detail="Invalid dashboard filters",
        ) from None
