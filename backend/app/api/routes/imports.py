"""Authenticated CSV import endpoints."""

from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Query,
    Request,
)

from sqlalchemy import select
from sqlalchemy.orm import Session

from starlette.concurrency import run_in_threadpool

from app.api.dependencies import CurrentSession
from app.api.origin import require_trusted_origin

from app.core.demo_policy import validate_demo_upload
from app.core.enums import DatasetType
from app.db.session import get_db

from app.models import ImportIssue, ImportRun

from app.schemas.imports import (
    ImportIssueResponse,
    ImportRunResponse,
)

from app.services.imports.orchestration import (
    MAX_UPLOAD_BYTES,
    ImportRequestError,
    execute_import,
)


router = APIRouter(
    prefix="/api/imports",
    tags=["Imports"],
)


def run_import_request(
    *,
    dataset,
    filename,
    content,
    analyst_id,
    engine,
):
    # Independent session avoids sharing the
    # authentication dependency's read transaction.
    with Session(
        engine,
        autoflush=False,
        expire_on_commit=False,
    ) as db:
        try:
            run = execute_import(
                db,
                dataset=dataset,
                filename=filename,
                content=content,
                analyst_id=analyst_id,
            )
        except ImportRequestError as exc:
            raise HTTPException(
                status_code=400,
                detail=str(exc),
            ) from None

        return ImportRunResponse.model_validate(run)


@router.post(
    "/{dataset}",
    response_model=ImportRunResponse,
    status_code=201,
    dependencies=[Depends(require_trusted_origin)],
)
async def upload_dataset(
    dataset: DatasetType,
    request: Request,
    session: CurrentSession,
    db: Annotated[Session, Depends(get_db)],
    filename: Annotated[str, Header(alias="X-Filename")],
):
    content_type = (
        request.headers.get("content-type", "")
        .split(";", 1)[0]
        .strip()
        .lower()
    )

    if content_type != "text/csv":
        raise HTTPException(
            status_code=415,
            detail="Content type must be text/csv",
        )

    content = bytearray()

    async for chunk in request.stream():
        if len(content) + len(chunk) > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail="CSV file exceeds 5 MB limit",
            )

        content.extend(chunk)

    validate_demo_upload(dataset, bytes(content))

    engine = db.get_bind()

    # Release the authentication read transaction
    # before starting the import write transaction.
    db.rollback()

    return await run_in_threadpool(
        run_import_request,
        dataset=dataset,
        filename=filename,
        content=bytes(content),
        analyst_id=session.analyst.id,
        engine=engine,
    )


@router.get(
    "",
    response_model=list[ImportRunResponse],
)
def list_imports(
    session: CurrentSession,
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    runs = db.scalars(
        select(ImportRun)
        .order_by(
            ImportRun.started_at.desc(),
            ImportRun.id.desc(),
        )
        .offset(offset)
        .limit(limit)
    ).all()

    return [
        ImportRunResponse.model_validate(run)
        for run in runs
    ]


@router.get(
    "/{run_id}/issues",
    response_model=list[ImportIssueResponse],
)
def list_import_issues(
    run_id: int,
    session: CurrentSession,
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    if db.get(ImportRun, run_id) is None:
        raise HTTPException(
            status_code=404,
            detail="Import run not found",
        )

    issues = db.scalars(
        select(ImportIssue)
        .where(
            ImportIssue.import_run_id == run_id
        )
        .order_by(ImportIssue.id)
        .offset(offset)
        .limit(limit)
    ).all()

    return [
        ImportIssueResponse.model_validate(issue)
        for issue in issues
    ]
