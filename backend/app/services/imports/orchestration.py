"""Coordinate authenticated dataset imports."""

import hashlib
import logging

from pathlib import Path
from threading import Lock

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.enums import DatasetType
from app.db.types import utc_now
from app.models import AuditLog, ImportIssue, ImportRun, User

from app.services.imports.accounts import import_account
from app.services.imports.claims import import_claim
from app.services.imports.payments import import_payment
from app.services.imports.activities import import_activity
from app.services.imports.contracts import DATASET_HEADERS
from app.services.imports.parser import CSVParseError, parse_csv
from app.services.imports.processor import process_rows


logger = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 5 * 1024 * 1024

_import_lock = Lock()

IMPORTERS = {
    DatasetType.ACCOUNTS: import_account,
    DatasetType.CLAIMS: import_claim,
    DatasetType.PAYMENTS: import_payment,
    DatasetType.ACTIVITIES: import_activity,
}


class ImportRequestError(ValueError):
    """Invalid import request."""


def validate_filename(filename: str) -> str:
    if not isinstance(filename, str):
        raise ImportRequestError("Invalid filename")

    filename = Path(
        filename.replace("\\", "/")
    ).name.strip()

    if (
        not filename
        or len(filename) > 255
        or not filename.lower().endswith(".csv")
        or any(ord(char) < 32 or ord(char) == 127
               for char in filename)
    ):
        raise ImportRequestError(
            "A valid CSV filename is required"
        )

    return filename


def execute_import(
    db: Session,
    *,
    dataset: DatasetType,
    filename: str,
    content: bytes,
    analyst_id: int,
) -> ImportRun:
    """Import a dataset and persist its processing outcome."""

    filename = validate_filename(filename)

    if not content:
        raise ImportRequestError("CSV file is empty")

    if len(content) > MAX_UPLOAD_BYTES:
        raise ImportRequestError("CSV file exceeds size limit")

    if dataset not in IMPORTERS:
        raise ImportRequestError("Unsupported dataset")

    if db.in_transaction():
        raise RuntimeError(
            "Import requires a fresh database session"
        )

    with _import_lock:
        return _execute_import(
            db,
            dataset=dataset,
            filename=filename,
            content=content,
            analyst_id=analyst_id,
        )


def _execute_import(
    db: Session,
    *,
    dataset: DatasetType,
    filename: str,
    content: bytes,
    analyst_id: int,
) -> ImportRun:

    with db.begin():
        analyst = db.get(User, analyst_id)

        if analyst is None or not analyst.is_active:
            raise ImportRequestError(
                "Active analyst required"
            )

        run = ImportRun(
            dataset_type=dataset.value,
            filename=filename,
            file_hash=hashlib.sha256(content).hexdigest(),
            imported_by=analyst_id,
            status="processing",
        )

        db.add(run)
        db.flush()

        run_id = run.id

    try:
        parsed = parse_csv(
            content,
            required_headers=DATASET_HEADERS[dataset],
        )

        with db.begin():
            # Coordinate import writes with analyst lifecycle
            # writes before reading mutable claim state.
            if db.get_bind().dialect.name == "sqlite":
                db.execute(text("BEGIN IMMEDIATE"))

            run = db.get(ImportRun, run_id)

            counts = process_rows(
                db,
                run=run,
                parsed=parsed,
                importer=IMPORTERS[dataset],
            )

            issue_count = db.scalar(
                select(func.count())
                .select_from(ImportIssue)
                .where(
                    ImportIssue.import_run_id == run_id
                )
            )

            run.status = (
                "completed_with_issues"
                if issue_count
                else "completed"
            )

            run.completed_at = utc_now()

            db.add(
                AuditLog(
                    user_id=analyst_id,
                    action="IMPORT_COMPLETED",
                    entity_type="import_run",
                    entity_id=str(run_id),
                    after_values={
                        "dataset": dataset.value,
                        "status": run.status,
                        "inserted": counts.inserted,
                        "updated": counts.updated,
                        "skipped": counts.skipped,
                        "rejected": counts.rejected,
                        "issues": issue_count,
                    },
                )
            )

    except CSVParseError:
        _mark_failed(
            db,
            run_id=run_id,
            analyst_id=analyst_id,
            code="INVALID_CSV",
            message="CSV structure or headers are invalid",
        )

    except Exception:
        # Do not log exception details containing source data.
        logger.error(
            "Import processing failed: run_id=%s",
            run_id,
        )

        _mark_failed(
            db,
            run_id=run_id,
            analyst_id=analyst_id,
            code="IMPORT_PROCESSING_FAILED",
            message="Import processing failed",
        )

    return db.get(ImportRun, run_id)


def _mark_failed(
    db: Session,
    *,
    run_id: int,
    analyst_id: int,
    code: str,
    message: str,
) -> None:

    db.rollback()

    with db.begin():
        run = db.get(ImportRun, run_id)

        run.status = "failed"
        run.completed_at = utc_now()

        db.add(
            ImportIssue(
                import_run_id=run_id,
                error_code=code,
                message=message,
                severity="error",
            )
        )

        db.add(
            AuditLog(
                user_id=analyst_id,
                action="IMPORT_FAILED",
                entity_type="import_run",
                entity_id=str(run_id),
                reason=code,
            )
        )
