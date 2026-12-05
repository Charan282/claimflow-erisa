
import hashlib
from datetime import timedelta

import pytest

from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.enums import (
    DatasetType,
    ImportStatus,
    IssueResolutionStatus,
    IssueSeverity,
)
from app.db.base import Base
from app.db.session import create_database_engine
from app.db.types import utc_now
from app.models import ImportIssue, ImportRun, User


@pytest.fixture
def import_engine(tmp_path):
    database_path = tmp_path / "imports.db"

    engine = create_database_engine(
        f"sqlite:///{database_path.as_posix()}"
    )

    Base.metadata.create_all(engine)

    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def db(import_engine):
    with Session(import_engine) as session:
        user = User(
            email="importer@example.com",
            full_name="Test Import Analyst",
            password_hash="test-only-placeholder",
        )

        session.add(user)
        session.commit()

        yield session


def make_import_run(db, **overrides):
    user = db.query(User).one()

    values = {
        "dataset_type": DatasetType.PAYMENTS.value,
        "filename": "payments.csv",
        "file_hash": hashlib.sha256(
            b"test-payment-data"
        ).hexdigest(),
        "imported_by": user.id,
    }

    values.update(overrides)

    return ImportRun(**values)


def make_import_issue(db, **overrides):
    run = make_import_run(db)

    db.add(run)
    db.commit()

    values = {
        "import_run_id": run.id,
        "row_number": 2,
        "error_code": "UNKNOWN_CLAIM",
        "message": "Referenced claim was not found.",
        "source_payload": {
            "claim_number": "TEST-001",
            "amount": "100.00",
        },
    }

    values.update(overrides)

    return ImportIssue(**values)


def test_import_tables_created(import_engine):
    tables = inspect(import_engine).get_table_names()

    assert "import_runs" in tables
    assert "import_issues" in tables


def test_create_import_run(db):
    run = make_import_run(db)

    db.add(run)
    db.commit()

    assert run.id is not None
    assert run.status == ImportStatus.PENDING.value
    assert run.total_rows == 0
    assert run.processed_rows == 0
    assert run.remaining_rows == 0


def test_completed_import_reconciliation(db):
    run = make_import_run(
        db,
        status=ImportStatus.COMPLETED_WITH_ISSUES.value,
        total_rows=16,
        inserted_rows=13,
        updated_rows=0,
        skipped_rows=1,
        rejected_rows=2,
        started_at=utc_now() - timedelta(seconds=1),
        completed_at=utc_now(),
    )

    db.add(run)
    db.commit()

    assert run.processed_rows == 16
    assert run.remaining_rows == 0


def test_partial_import_can_remain_processing(db):
    run = make_import_run(
        db,
        status=ImportStatus.PROCESSING.value,
        total_rows=16,
        inserted_rows=5,
    )

    db.add(run)
    db.commit()

    assert run.processed_rows == 5
    assert run.remaining_rows == 11


def test_incomplete_completed_import_rejected(db):
    run = make_import_run(
        db,
        status=ImportStatus.COMPLETED.value,
        total_rows=16,
        inserted_rows=10,
        started_at=utc_now() - timedelta(seconds=1),
        completed_at=utc_now(),
    )

    db.add(run)

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


def test_processed_rows_exceeding_total_rejected(db):
    db.add(
        make_import_run(
            db,
            total_rows=10,
            inserted_rows=11,
        )
    )

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


def test_negative_row_count_rejected(db):
    db.add(
        make_import_run(
            db,
            total_rows=-1,
        )
    )

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


def test_invalid_dataset_type_rejected(db):
    db.add(
        make_import_run(
            db,
            dataset_type="unknown",
        )
    )

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


def test_invalid_import_status_rejected(db):
    db.add(
        make_import_run(
            db,
            status="unknown",
        )
    )

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


def test_import_requires_valid_user(db):
    db.add(
        make_import_run(
            db,
            imported_by=999999,
        )
    )

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


def test_completed_import_requires_timestamp(db):
    db.add(
        make_import_run(
            db,
            status=ImportStatus.COMPLETED.value,
        )
    )

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


def test_repeated_file_import_attempt_allowed(db):
    first = make_import_run(db)
    second = make_import_run(db)

    db.add_all([first, second])
    db.commit()

    assert first.id != second.id
    assert first.file_hash == second.file_hash


def test_create_import_issue(db):
    issue = make_import_issue(db)

    db.add(issue)
    db.commit()

    assert issue.id is not None
    assert issue.severity == IssueSeverity.ERROR.value
    assert (
        issue.resolution_status
        == IssueResolutionStatus.UNRESOLVED.value
    )
    assert issue.source_payload["amount"] == "100.00"


def test_import_issue_requires_valid_import_run(db):
    issue = make_import_issue(
        db,
        import_run_id=999999,
    )

    db.add(issue)

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


def test_invalid_issue_row_number_rejected(db):
    issue = make_import_issue(
        db,
        row_number=0,
    )

    db.add(issue)

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


def test_file_level_issue_allowed(db):
    issue = make_import_issue(
        db,
        row_number=None,
        error_code="INVALID_HEADERS",
        message="Required CSV columns are missing.",
        source_payload=None,
    )

    db.add(issue)
    db.commit()

    assert issue.id is not None
    assert issue.row_number is None


def test_warning_issue_allowed(db):
    issue = make_import_issue(
        db,
        severity=IssueSeverity.WARNING.value,
        error_code="MISSING_PAYER",
        message="Payer information is missing.",
    )

    db.add(issue)
    db.commit()

    assert issue.severity == IssueSeverity.WARNING.value


def test_resolve_import_issue(db):
    issue = make_import_issue(db)

    db.add(issue)
    db.commit()

    user = db.query(User).one()

    issue.resolution_status = (
        IssueResolutionStatus.RESOLVED.value
    )

    issue.resolved_at = utc_now()
    issue.resolved_by = user.id
    issue.resolution_note = "Matching claim identified."

    db.commit()

    assert issue.resolved_at is not None
    assert issue.resolved_by == user.id
    assert issue.resolution_note is not None


def test_resolution_without_audit_details_rejected(db):
    issue = make_import_issue(db)

    db.add(issue)
    db.commit()

    issue.resolution_status = (
        IssueResolutionStatus.RESOLVED.value
    )

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()
