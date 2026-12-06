"""Integration tests between claim lifecycle and CSV imports."""

import pytest

from sqlalchemy import func, select

from app.models import (
    AuditLog,
    Claim,
    ClaimVersion,
    ImportIssue,
    User,
)

from app.schemas.claim_lifecycle import (
    ChangeClaimStatusRequest,
    ReopenClaimRequest,
)

from app.services.claim_lifecycle import (
    change_claim_status,
    reopen_claim,
    get_claim_status_history,
)

from app.services.claim_queue import get_claim_queue

from test_accounts_claims_import import (
    db,
    hospital,
    run_import,
    claim_row,
)


def initialize_claim(db):
    """Import a claim and prepare a fresh transaction."""

    run_import(
        db,
        "claims",
        [claim_row()],
    )

    claim = db.scalar(select(Claim))
    analyst = db.scalar(select(User))

    claim_id = claim.id
    analyst_id = analyst.id

    db.rollback()

    return claim_id, analyst_id


def change(
    db,
    claim_id,
    analyst_id,
    destination,
    *,
    expected="New",
    timestamp=None,
):
    return change_claim_status(
        db,
        claim_id=claim_id,
        analyst_id=analyst_id,
        payload=ChangeClaimStatusRequest(
            expected_status=expected,
            expected_workflow_updated_at=timestamp,
            new_status=destination,
        ),
    )


def lifecycle_audit_count(db):
    return db.scalar(
        select(func.count())
        .select_from(AuditLog)
        .where(
            AuditLog.action.in_([
                "CLAIM_STATUS_CHANGED",
                "CLAIM_REOPENED",
            ])
        )
    )


def test_reimport_preserves_analyst_workflow(
    hospital,
):
    db = hospital

    claim_id, analyst_id = initialize_claim(db)

    first = change(
        db,
        claim_id,
        analyst_id,
        "In Review",
    )

    appealed = change(
        db,
        claim_id,
        analyst_id,
        "Appealed",
        expected="In Review",
        timestamp=first.workflow_updated_at,
    )

    result, run_id = run_import(
        db,
        "claims",
        [
            claim_row(
                status="New",
                expected_amount="18000",
                created_at="2026-11-03T10:00:00Z",
            )
        ],
    )

    assert result.updated == 1

    claim = db.get(Claim, claim_id)

    assert claim.status == "Appealed"
    assert claim.source_status == "New"
    assert claim.expected_amount_cents == 1800000

    assert claim.workflow_updated_at == (
        appealed.workflow_updated_at
    )

    issue = db.scalar(
        select(ImportIssue).where(
            ImportIssue.import_run_id == run_id,
            ImportIssue.error_code
            == "SOURCE_WORKFLOW_STATUS_DIFFERENCE",
        )
    )

    assert issue is not None
    assert lifecycle_audit_count(db) == 2


def test_reimport_preserves_final_denial(
    hospital,
):
    db = hospital

    claim_id, analyst_id = initialize_claim(db)

    closed = change(
        db,
        claim_id,
        analyst_id,
        "Denied - Final",
    )

    result, _ = run_import(
        db,
        "claims",
        [
            claim_row(
                status="In Review",
                created_at="2026-11-03T10:00:00Z",
            )
        ],
    )

    assert result.updated == 1

    claim = db.get(Claim, claim_id)

    assert claim.status == "Denied - Final"
    assert claim.source_status == "In Review"

    assert claim.workflow_updated_at == (
        closed.workflow_updated_at
    )

    queue = get_claim_queue(
        db,
        offset=0,
        limit=100,
    )

    assert claim_id not in {
        item.claim_id for item in queue.items
    }

    assert lifecycle_audit_count(db) == 1


def test_reimport_preserves_reopened_claim(
    hospital,
):
    db = hospital

    claim_id, analyst_id = initialize_claim(db)

    closed = change(
        db,
        claim_id,
        analyst_id,
        "Denied - Final",
    )

    reopened = reopen_claim(
        db,
        claim_id=claim_id,
        analyst_id=analyst_id,
        payload=ReopenClaimRequest(
            expected_status="Denied - Final",
            expected_workflow_updated_at=(
                closed.workflow_updated_at
            ),
            reason="Additional appeal evidence received",
        ),
    )

    result, _ = run_import(
        db,
        "claims",
        [
            claim_row(
                status="Denied - Final",
                created_at="2026-11-03T10:00:00Z",
            )
        ],
    )

    assert result.updated == 1

    claim = db.get(Claim, claim_id)

    assert claim.status == "In Review"
    assert claim.source_status == "Denied - Final"

    assert claim.workflow_updated_at == (
        reopened.workflow_updated_at
    )

    queue = get_claim_queue(
        db,
        offset=0,
        limit=100,
    )

    assert claim_id in {
        item.claim_id for item in queue.items
    }

    history = get_claim_status_history(
        db,
        claim_id=claim_id,
    )

    assert history.total == 2
    assert history.items[0].action == "CLAIM_REOPENED"

    assert history.items[0].reason == (
        "Additional appeal evidence received"
    )


def test_duplicate_import_does_not_duplicate_audits(
    hospital,
):
    db = hospital

    claim_id, analyst_id = initialize_claim(db)

    changed = change(
        db,
        claim_id,
        analyst_id,
        "In Review",
    )

    result, _ = run_import(
        db,
        "claims",
        [claim_row()],
    )

    assert result.skipped == 1

    claim = db.get(Claim, claim_id)

    assert claim.status == "In Review"

    assert claim.workflow_updated_at == (
        changed.workflow_updated_at
    )

    assert lifecycle_audit_count(db) == 1

    version_count = db.scalar(
        select(func.count())
        .select_from(ClaimVersion)
        .where(ClaimVersion.claim_id == claim_id)
    )

    assert version_count == 1


def test_older_import_preserves_current_workflow(
    hospital,
):
    db = hospital

    claim_id, analyst_id = initialize_claim(db)

    changed = change(
        db,
        claim_id,
        analyst_id,
        "In Review",
    )

    run_import(
        db,
        "claims",
        [
            claim_row(
                status="Paid",
                expected_amount="10000",
                created_at="2026-10-30T10:00:00Z",
            )
        ],
    )

    claim = db.get(Claim, claim_id)

    assert claim.status == "In Review"
    assert claim.source_status == "New"
    assert claim.expected_amount_cents == 1500000

    assert claim.workflow_updated_at == (
        changed.workflow_updated_at
    )

    assert lifecycle_audit_count(db) == 1

    version_count = db.scalar(
        select(func.count())
        .select_from(ClaimVersion)
        .where(ClaimVersion.claim_id == claim_id)
    )

    assert version_count == 2


def test_import_can_update_uncontrolled_workflow(
    hospital,
):
    db = hospital

    claim_id, _ = initialize_claim(db)

    result, _ = run_import(
        db,
        "claims",
        [
            claim_row(
                status="Appealed",
                created_at="2026-11-03T10:00:00Z",
            )
        ],
    )

    assert result.updated == 1

    claim = db.get(Claim, claim_id)

    assert claim.status == "Appealed"
    assert claim.source_status == "Appealed"
    assert claim.workflow_updated_at is None

    assert lifecycle_audit_count(db) == 0


def test_matching_source_status_preserves_revision(
    hospital,
):
    db = hospital

    claim_id, analyst_id = initialize_claim(db)

    changed = change(
        db,
        claim_id,
        analyst_id,
        "In Review",
    )

    result, run_id = run_import(
        db,
        "claims",
        [
            claim_row(
                status="In Review",
                expected_amount="17000",
                created_at="2026-11-03T10:00:00Z",
            )
        ],
    )

    assert result.updated == 1

    claim = db.get(Claim, claim_id)

    assert claim.status == "In Review"
    assert claim.source_status == "In Review"
    assert claim.expected_amount_cents == 1700000

    assert claim.workflow_updated_at == (
        changed.workflow_updated_at
    )

    issue = db.scalar(
        select(ImportIssue).where(
            ImportIssue.import_run_id == run_id,
            ImportIssue.error_code
            == "SOURCE_WORKFLOW_STATUS_DIFFERENCE",
        )
    )

    assert issue is None
    assert lifecycle_audit_count(db) == 1


@pytest.mark.parametrize(
    "first_writer",
    ["analyst", "import"],
)
def test_concurrent_import_and_lifecycle(
    hospital,
    monkeypatch,
    first_writer,
):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    from sqlalchemy.orm import Session

    from app.core.enums import DatasetType
    from app.services.imports.contracts import CLAIM_HEADERS

    import app.services.claim_lifecycle as lifecycle_module
    import app.services.imports.orchestration as import_module

    from test_accounts_claims_import import csv_bytes

    claim_id, analyst_id = initialize_claim(hospital)

    engine = hospital.get_bind()

    first_entered = Event()
    release_first = Event()
    second_started = Event()

    original_lock_claim = lifecycle_module.lock_claim
    original_process_rows = import_module.process_rows

    def pause_first_writer():
        first_entered.set()

        if not release_first.wait(timeout=10):
            raise RuntimeError(
                "Timed out waiting for competing writer"
            )

    def controlled_lock_claim(db, claim_id):
        claim = original_lock_claim(db, claim_id)

        if first_writer == "analyst":
            pause_first_writer()

        return claim

    def controlled_process_rows(*args, **kwargs):
        if first_writer == "import":
            pause_first_writer()

        return original_process_rows(*args, **kwargs)

    monkeypatch.setattr(
        lifecycle_module,
        "lock_claim",
        controlled_lock_claim,
    )

    monkeypatch.setattr(
        import_module,
        "process_rows",
        controlled_process_rows,
    )

    content = csv_bytes(
        CLAIM_HEADERS,
        [
            claim_row(
                status="New",
                expected_amount="18000",
                created_at="2026-11-03T10:00:00Z",
            )
        ],
    )

    def analyst_worker():
        with Session(
            engine,
            expire_on_commit=False,
        ) as worker_db:

            if first_writer != "analyst":
                second_started.set()

            return change(
                worker_db,
                claim_id,
                analyst_id,
                "In Review",
            )

    def import_worker():
        with Session(
            engine,
            expire_on_commit=False,
        ) as worker_db:

            if first_writer != "import":
                second_started.set()

            result = import_module.execute_import(
                worker_db,
                dataset=DatasetType.CLAIMS,
                filename="claims.csv",
                content=content,
                analyst_id=analyst_id,
            )

            return result.status

    workers = {
        "analyst": analyst_worker,
        "import": import_worker,
    }

    second_writer = (
        "import"
        if first_writer == "analyst"
        else "analyst"
    )

    with ThreadPoolExecutor(max_workers=2) as executor:

        first_future = executor.submit(
            workers[first_writer]
        )

        try:
            assert first_entered.wait(timeout=10)

            second_future = executor.submit(
                workers[second_writer]
            )

            assert second_started.wait(timeout=10)

        finally:
            release_first.set()

        results = {
            first_writer: first_future.result(timeout=40),
            second_writer: second_future.result(timeout=40),
        }

    assert results["import"] in {
        "completed",
        "completed_with_issues",
    }

    analyst_result = results["analyst"]

    with Session(engine) as verification_db:

        claim = verification_db.get(Claim, claim_id)

        assert claim.status == "In Review"
        assert claim.source_status == "New"
        assert claim.expected_amount_cents == 1800000

        assert claim.workflow_updated_at == (
            analyst_result.workflow_updated_at
        )

        assert lifecycle_audit_count(
            verification_db
        ) == 1
