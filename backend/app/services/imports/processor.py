"""Shared transactional processing of parsed CSV records."""

from collections.abc import Callable

from sqlalchemy.orm import Session

from app.models import ImportIssue, ImportRun

from app.services.imports.normalization import (
    NormalizationError,
)

from app.services.imports.parser import ParsedCSV

from app.services.imports.results import (
    ImportCounts,
    RowOutcome,
    RowRejectedError,
    register_issue,
)


def process_rows(
    db: Session,
    *,
    run: ImportRun,
    parsed: ParsedCSV,
    importer: Callable[..., RowOutcome],
) -> ImportCounts:
    """Process valid rows and preserve recoverable row issues."""

    db.flush()

    counts = ImportCounts()

    run.total_rows = parsed.total_rows

    for issue in parsed.issues:
        db.add(
            ImportIssue(
                import_run_id=run.id,
                row_number=issue.row_number,
                error_code=issue.error_code,
                message=issue.message,
                severity="error",
            )
        )

        counts.record(RowOutcome.REJECTED)

    for row in parsed.rows:
        try:
            with db.begin_nested():
                outcome = importer(
                    db,
                    row=row,
                    import_run_id=run.id,
                )

                db.flush()

        except NormalizationError as exc:
            register_issue(
                db,
                import_run_id=run.id,
                row=row,
                code="INVALID_SOURCE_VALUE",
                message=str(exc),
            )

            outcome = RowOutcome.REJECTED

        except RowRejectedError as exc:
            register_issue(
                db,
                import_run_id=run.id,
                row=row,
                code=exc.code,
                message=str(exc),
                retain_payload=True,
            )

            outcome = RowOutcome.REJECTED

        counts.record(outcome)

    if counts.processed != parsed.total_rows:
        raise RuntimeError(
            "Import row accounting is inconsistent"
        )

    counts.apply_to(run)

    db.flush()

    return counts
