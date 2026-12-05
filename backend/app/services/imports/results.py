"""Shared row outcomes and import issue reporting."""

from dataclasses import dataclass
from enum import StrEnum

from sqlalchemy.orm import Session

from app.models import ImportIssue, ImportRun
from app.services.imports.parser import CSVRow


class RowOutcome(StrEnum):
    INSERTED = "inserted"
    UPDATED = "updated"
    SKIPPED = "skipped"
    REJECTED = "rejected"


class RowRejectedError(ValueError):
    """A row violates a source or business rule."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass
class ImportCounts:
    inserted: int = 0
    updated: int = 0
    skipped: int = 0
    rejected: int = 0

    @property
    def processed(self) -> int:
        return (
            self.inserted
            + self.updated
            + self.skipped
            + self.rejected
        )

    def record(self, outcome: RowOutcome) -> None:
        if outcome == RowOutcome.INSERTED:
            self.inserted += 1
        elif outcome == RowOutcome.UPDATED:
            self.updated += 1
        elif outcome == RowOutcome.SKIPPED:
            self.skipped += 1
        elif outcome == RowOutcome.REJECTED:
            self.rejected += 1
        else:
            raise ValueError("Unsupported row outcome")

    def apply_to(self, run: ImportRun) -> None:
        run.inserted_rows = self.inserted
        run.updated_rows = self.updated
        run.skipped_rows = self.skipped
        run.rejected_rows = self.rejected


def register_issue(
    db: Session,
    *,
    import_run_id: int,
    row: CSVRow,
    code: str,
    message: str,
    severity: str = "error",
    retain_payload: bool = False,
) -> None:
    """Persist an issue without logging sensitive source data."""

    db.add(
        ImportIssue(
            import_run_id=import_run_id,
            row_number=row.row_number,
            error_code=code,
            message=message,
            severity=severity,
            source_payload=(
                dict(row.values)
                if retain_payload
                else None
            ),
        )
    )
