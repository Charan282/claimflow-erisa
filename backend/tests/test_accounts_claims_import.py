"""Integration tests for account and claim imports."""

import csv
import io

from datetime import date

import pytest

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.session import create_database_engine
from app.db.types import utc_now

from app.models import (
    Account,
    Claim,
    ClaimVersion,
    ImportRun,
    ImportIssue,
    User,
)

from app.services.imports.accounts import import_account
from app.services.imports.claims import import_claim

from app.services.imports.contracts import (
    ACCOUNT_HEADERS,
    CLAIM_HEADERS,
)

from app.services.imports.parser import parse_csv
from app.services.imports.processor import process_rows


@pytest.fixture
def db(tmp_path):
    engine = create_database_engine(
        f"sqlite:///{tmp_path / 'imports.db'}"
    )

    Base.metadata.create_all(engine)

    with Session(engine) as session:
        session.add(
            User(
                email="analyst@example.com",
                full_name="Test Analyst",
                password_hash="test-only-placeholder",
                is_active=True,
            )
        )

        session.commit()

        yield session

        session.rollback()

    engine.dispose()


def csv_bytes(headers, rows):
    output = io.StringIO(newline="")

    writer = csv.DictWriter(
        output,
        fieldnames=headers,
    )

    writer.writeheader()
    writer.writerows(rows)

    return output.getvalue().encode("utf-8")


def run_import(db, dataset, rows):
    from app.services.imports.payments import import_payment
    from app.services.imports.activities import import_activity

    from app.services.imports.contracts import (
        PAYMENT_HEADERS,
        ACTIVITY_HEADERS,
    )

    headers, importer = {
        "accounts": (ACCOUNT_HEADERS, import_account),
        "claims": (CLAIM_HEADERS, import_claim),
        "payments": (PAYMENT_HEADERS, import_payment),
        "activities": (ACTIVITY_HEADERS, import_activity),
    }[dataset]

    parsed = parse_csv(
        csv_bytes(headers, rows),
        required_headers=headers,
    )

    run = ImportRun(
        dataset_type=dataset,
        filename=f"{dataset}.csv",
        file_hash=parsed.file_hash,
        imported_by=1,
        status="processing",
        total_rows=parsed.total_rows,
    )

    db.add(run)
    db.flush()

    counts = process_rows(
        db,
        run=run,
        parsed=parsed,
        importer=importer,
    )

    issue_count = db.scalar(
        select(func.count())
        .select_from(ImportIssue)
        .where(ImportIssue.import_run_id == run.id)
    )

    run.status = (
        "completed_with_issues"
        if issue_count
        else "completed"
    )

    run.completed_at = utc_now()

    db.commit()

    return counts, run.id


def account_row(**changes):
    return {
        "account_id": "H001",
        "hospital_name": "Example Hospital",
        "city": "Plano",
        "state": "TX",
        **changes,
    }


def claim_row(**changes):
    return {
        "account_id": "H001",
        "claim_number": "000123",
        "patient_ref": "TEST-PATIENT",
        "payer_name": "Example Payer",
        "date_of_service": "10/01/2026",
        "billed_amount": "$20,000.00",
        "expected_amount": "$15,000.00",
        "denial_date": "2026-10-15",
        "denial_received_date": "10/20/2026",
        "denial_reason": "Example denial",
        "status": "New",
        "next_follow_up": "",
        "created_at": "2026-11-01T10:00:00Z",
        **changes,
    }


@pytest.fixture
def hospital(db):
    run_import(
        db,
        "accounts",
        [account_row()],
    )

    return db


def count(db, model):
    return db.scalar(
        select(func.count()).select_from(model)
    )


def test_account_insert(db):
    result, _ = run_import(
        db, "accounts", [account_row()]
    )

    assert result.inserted == 1
    assert count(db, Account) == 1
    assert db.get(Account, "H001").city == "Plano"


def test_account_reimport(hospital):
    result, _ = run_import(
        hospital, "accounts", [account_row()]
    )

    assert result.skipped == 1
    assert count(hospital, Account) == 1


def test_account_update(hospital):
    result, _ = run_import(
        hospital,
        "accounts",
        [account_row(city="Dallas")],
    )

    assert result.updated == 1

    assert hospital.get(
        Account, "H001"
    ).city == "Dallas"


def test_invalid_account(db):
    result, _ = run_import(
        db,
        "accounts",
        [account_row(hospital_name="")],
    )

    assert result.rejected == 1
    assert count(db, Account) == 0
    assert count(db, ImportIssue) == 1


def test_claim_insert(hospital):
    result, _ = run_import(
        hospital, "claims", [claim_row()]
    )

    assert result.inserted == 1
    assert count(hospital, Claim) == 1
    assert count(hospital, ClaimVersion) == 1

    claim = hospital.scalar(select(Claim))

    assert claim.claim_number == "000123"
    assert claim.expected_amount_cents == 1500000
    assert claim.billed_amount_cents == 2000000

    assert claim.appeal_deadline == date(
        2027, 4, 18
    )


def test_claim_duplicate(hospital):
    run_import(hospital, "claims", [claim_row()])

    result, _ = run_import(
        hospital, "claims", [claim_row()]
    )

    assert result.skipped == 1
    assert count(hospital, Claim) == 1
    assert count(hospital, ClaimVersion) == 1


def test_normalized_duplicate(hospital):
    run_import(hospital, "claims", [claim_row()])

    result, _ = run_import(
        hospital,
        "claims",
        [
            claim_row(
                expected_amount="15000",
                date_of_service="2026-10-01",
                status=" new ",
            )
        ],
    )

    assert result.skipped == 1


def test_newer_claim_version(hospital):
    run_import(hospital, "claims", [claim_row()])

    result, _ = run_import(
        hospital,
        "claims",
        [
            claim_row(
                expected_amount="17000",
                status="Appealed",
                created_at="2026-11-02T10:00:00Z",
            )
        ],
    )

    assert result.updated == 1

    claim = hospital.scalar(select(Claim))

    assert claim.expected_amount_cents == 1700000
    assert claim.status == "Appealed"
    assert count(hospital, ClaimVersion) == 2


def test_older_version_preserved(hospital):
    run_import(hospital, "claims", [claim_row()])

    result, _ = run_import(
        hospital,
        "claims",
        [
            claim_row(
                expected_amount="10000",
                created_at="2026-10-31T10:00:00Z",
            )
        ],
    )

    assert result.updated == 1

    claim = hospital.scalar(select(Claim))

    assert claim.expected_amount_cents == 1500000
    assert count(hospital, ClaimVersion) == 2


def test_same_timestamp_conflict(hospital):
    run_import(hospital, "claims", [claim_row()])

    result, run_id = run_import(
        hospital,
        "claims",
        [claim_row(expected_amount="999")],
    )

    assert result.rejected == 1

    claim = hospital.scalar(select(Claim))

    assert claim.expected_amount_cents == 1500000
    assert count(hospital, ClaimVersion) == 1

    issue = hospital.scalar(
        select(ImportIssue).where(
            ImportIssue.import_run_id == run_id
        )
    )

    assert issue.error_code == "CLAIM_VERSION_CONFLICT"
    assert issue.source_payload is not None


def test_composite_claim_identity(hospital):
    run_import(
        hospital,
        "accounts",
        [account_row(account_id="H002")],
    )

    result, _ = run_import(
        hospital,
        "claims",
        [
            claim_row(),
            claim_row(account_id="H002"),
        ],
    )

    assert result.inserted == 2
    assert count(hospital, Claim) == 2


def test_unknown_account(db):
    result, _ = run_import(
        db, "claims", [claim_row()]
    )

    assert result.rejected == 1
    assert count(db, Claim) == 0
    assert count(db, ClaimVersion) == 0

    assert db.scalar(
        select(ImportIssue)
    ).error_code == "UNKNOWN_ACCOUNT"


def test_missing_optional_values(hospital):
    result, run_id = run_import(
        hospital,
        "claims",
        [
            claim_row(
                payer_name="",
                denial_received_date="",
            )
        ],
    )

    assert result.inserted == 1
    assert result.rejected == 0

    claim = hospital.scalar(select(Claim))

    assert claim.payer_name is None
    assert claim.appeal_deadline is None

    codes = set(
        hospital.scalars(
            select(ImportIssue.error_code).where(
                ImportIssue.import_run_id == run_id
            )
        )
    )

    assert codes == {
        "MISSING_PAYER",
        "UNKNOWN_APPEAL_DEADLINE",
    }


@pytest.mark.parametrize(
    "changes",
    [
        {"claim_number": ""},
        {"patient_ref": ""},
        {"expected_amount": "-100"},
        {"billed_amount": "12,34"},
        {"date_of_service": "02/30/2026"},
        {"denial_date": ""},
        {"status": "Unknown"},
        {"created_at": "invalid"},
        {"denial_received_date": "9999-12-31"},
    ],
)
def test_invalid_claim(hospital, changes):
    result, _ = run_import(
        hospital,
        "claims",
        [claim_row(**changes)],
    )

    assert result.rejected == 1
    assert count(hospital, Claim) == 0
    assert count(hospital, ClaimVersion) == 0


def test_analyst_workflow_preserved(hospital):
    run_import(hospital, "claims", [claim_row()])

    claim = hospital.scalar(select(Claim))

    claim.status = "Appealed"
    claim.next_follow_up = date(2026, 12, 15)
    claim.workflow_updated_at = utc_now()

    hospital.commit()

    result, run_id = run_import(
        hospital,
        "claims",
        [
            claim_row(
                status="New",
                expected_amount="18000",
                next_follow_up="2026-12-20",
                created_at="2026-11-03T10:00:00Z",
            )
        ],
    )

    assert result.updated == 1

    claim = hospital.scalar(select(Claim))

    assert claim.source_status == "New"
    assert claim.status == "Appealed"
    assert claim.expected_amount_cents == 1800000
    assert claim.next_follow_up == date(2026, 12, 15)

    issue = hospital.scalar(
        select(ImportIssue).where(
            ImportIssue.import_run_id == run_id
        )
    )

    assert (
        issue.error_code
        == "SOURCE_WORKFLOW_STATUS_DIFFERENCE"
    )


def test_mixed_valid_and_invalid_rows(hospital):
    result, _ = run_import(
        hospital,
        "claims",
        [
            claim_row(),
            claim_row(
                claim_number="002",
                expected_amount="invalid",
            ),
            claim_row(claim_number="003"),
        ],
    )

    assert result.inserted == 2
    assert result.rejected == 1
    assert result.processed == 3

    assert count(hospital, Claim) == 2
    assert count(hospital, ClaimVersion) == 2


def test_out_of_order_versions(hospital):
    result, _ = run_import(
        hospital,
        "claims",
        [
            claim_row(
                expected_amount="20000",
                created_at="2026-11-03T10:00:00Z",
            ),
            claim_row(
                expected_amount="10000",
                created_at="2026-11-01T10:00:00Z",
            ),
            claim_row(
                expected_amount="15000",
                created_at="2026-11-02T10:00:00Z",
            ),
        ],
    )

    assert result.inserted == 1
    assert result.updated == 2

    claim = hospital.scalar(select(Claim))

    assert claim.expected_amount_cents == 2000000
    assert count(hospital, ClaimVersion) == 3


def test_warning_does_not_reject_claim(hospital):
    result, run_id = run_import(
        hospital,
        "claims",
        [
            claim_row(
                denial_received_date="2026-10-10",
            )
        ],
    )

    assert result.inserted == 1

    issue = hospital.scalar(
        select(ImportIssue).where(
            ImportIssue.import_run_id == run_id
        )
    )

    assert issue.severity == "warning"
    assert issue.error_code == "INCONSISTENT_DENIAL_DATES"


# Payment and activity import integration tests.

from app.models import Payment, Activity

from app.services.financial import (
    get_claim_financial_summary,
)


@pytest.fixture
def claim_database(hospital):
    run_import(
        hospital,
        "claims",
        [claim_row()],
    )

    return hospital


def payment_row(**changes):
    return {
        "account_id": "H001",
        "claim_number": "000123",
        "payment_date": "12/01/2026",
        "amount": "$2,780.55",
        "reference": "PAY-001",
        **changes,
    }


def activity_row(**changes):
    return {
        "account_id": "H001",
        "claim_number": "000123",
        "activity_date": "12/01/2026",
        "type": "Call",
        "author": "Historical Analyst",
        "note": "Payer promised payment.",
        **changes,
    }


def test_payment_insert(claim_database):
    db = claim_database

    result, _ = run_import(
        db, "payments", [payment_row()]
    )

    assert result.inserted == 1

    payment = db.scalar(select(Payment))

    assert payment.amount_cents == 278055
    assert payment.reference == "PAY-001"
    assert payment.payment_date == date(2026, 12, 1)


def test_payment_duplicate(claim_database):
    db = claim_database

    result, _ = run_import(
        db,
        "payments",
        [payment_row(), payment_row()],
    )

    assert result.inserted == 1
    assert result.skipped == 1
    assert count(db, Payment) == 1


def test_normalized_payment_duplicate(claim_database):
    db = claim_database

    run_import(db, "payments", [payment_row()])

    result, _ = run_import(
        db,
        "payments",
        [
            payment_row(
                amount="2780.55",
                payment_date="2026-12-01",
                reference=" PAY-001 ",
            )
        ],
    )

    assert result.skipped == 1
    assert count(db, Payment) == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"amount": "3000"},
        {"payment_date": "2026-12-02"},
    ],
)
def test_payment_reference_conflict(
    claim_database,
    changes,
):
    db = claim_database

    run_import(db, "payments", [payment_row()])

    result, run_id = run_import(
        db,
        "payments",
        [payment_row(**changes)],
    )

    assert result.rejected == 1
    assert count(db, Payment) == 1

    issue = db.scalar(
        select(ImportIssue).where(
            ImportIssue.import_run_id == run_id
        )
    )

    assert issue.error_code == "PAYMENT_REFERENCE_CONFLICT"
    assert issue.source_payload is not None

    payment = db.scalar(select(Payment))

    assert payment.amount_cents == 278055
    assert payment.payment_date == date(2026, 12, 1)


def test_unmatched_payment(claim_database):
    db = claim_database

    result, run_id = run_import(
        db,
        "payments",
        [payment_row(claim_number="UNKNOWN")],
    )

    assert result.rejected == 1
    assert count(db, Payment) == 0

    issue = db.scalar(
        select(ImportIssue).where(
            ImportIssue.import_run_id == run_id
        )
    )

    assert issue.error_code == "UNMATCHED_PAYMENT"
    assert issue.source_payload is not None


@pytest.mark.parametrize(
    "changes",
    [
        {"amount": "0"},
        {"amount": "-100"},
        {"amount": "invalid"},
        {"amount": "100.999"},
        {"payment_date": "02/30/2026"},
        {"reference": ""},
        {"account_id": ""},
    ],
)
def test_invalid_payment(claim_database, changes):
    db = claim_database

    result, _ = run_import(
        db,
        "payments",
        [payment_row(**changes)],
    )

    assert result.rejected == 1
    assert count(db, Payment) == 0


def test_payment_recovery_totals(claim_database):
    db = claim_database

    run_import(
        db,
        "payments",
        [
            payment_row(amount="5000"),
            payment_row(
                reference="PAY-002",
                amount="2500",
            ),
        ],
    )

    claim = db.scalar(select(Claim))

    summary = get_claim_financial_summary(
        db, claim.id
    )

    assert summary.recovered_amount_cents == 750000
    assert summary.outstanding_amount_cents == 750000
    assert summary.payment_count == 2

    assert claim.status == "New"


def test_payment_overpayment(claim_database):
    db = claim_database

    result, _ = run_import(
        db,
        "payments",
        [payment_row(amount="16000")],
    )

    assert result.inserted == 1

    claim = db.scalar(select(Claim))

    summary = get_claim_financial_summary(
        db, claim.id
    )

    assert summary.recovered_amount_cents == 1600000
    assert summary.outstanding_amount_cents == 0
    assert summary.overpayment_amount_cents == 100000


def test_payment_total_overflow(claim_database):
    db = claim_database

    result, run_id = run_import(
        db,
        "payments",
        [
            payment_row(
                amount="92233720368547758.07"
            ),
            payment_row(
                reference="PAY-002",
                amount="0.01",
            ),
        ],
    )

    assert result.inserted == 1
    assert result.rejected == 1

    issue = db.scalar(
        select(ImportIssue).where(
            ImportIssue.import_run_id == run_id
        )
    )

    assert issue.error_code == "PAYMENT_TOTAL_OVERFLOW"


def test_payment_composite_claim_identity(
    claim_database,
):
    db = claim_database

    run_import(
        db,
        "accounts",
        [account_row(account_id="H002")],
    )

    run_import(
        db,
        "claims",
        [claim_row(account_id="H002")],
    )

    result, _ = run_import(
        db,
        "payments",
        [
            payment_row(),
            payment_row(account_id="H002"),
        ],
    )

    assert result.inserted == 2
    assert count(db, Payment) == 2


def test_activity_insert(claim_database):
    db = claim_database

    result, _ = run_import(
        db,
        "activities",
        [activity_row()],
    )

    assert result.inserted == 1

    activity = db.scalar(select(Activity))

    assert activity.activity_type == "Call"
    assert activity.author_name == "Historical Analyst"
    assert activity.user_id is None
    assert activity.is_imported
    assert len(activity.source_fingerprint) == 64


@pytest.mark.parametrize(
    "activity_type",
    ["Call", "Email", "Chat", "Note"],
)
def test_supported_activity_types(
    claim_database,
    activity_type,
):
    db = claim_database

    result, _ = run_import(
        db,
        "activities",
        [activity_row(type=activity_type)],
    )

    assert result.inserted == 1

    activity = db.scalar(select(Activity))

    assert activity.activity_type == activity_type


def test_activity_duplicate(claim_database):
    db = claim_database

    result, _ = run_import(
        db,
        "activities",
        [activity_row(), activity_row()],
    )

    assert result.inserted == 1
    assert result.skipped == 1
    assert count(db, Activity) == 1


def test_normalized_activity_duplicate(claim_database):
    db = claim_database

    run_import(db, "activities", [activity_row()])

    result, _ = run_import(
        db,
        "activities",
        [
            activity_row(
                type=" call ",
                activity_date="2026-12-01",
                author=" Historical Analyst ",
            )
        ],
    )

    assert result.skipped == 1
    assert count(db, Activity) == 1


def test_distinct_activity_preserved(claim_database):
    db = claim_database

    result, _ = run_import(
        db,
        "activities",
        [
            activity_row(),
            activity_row(note="Payer denied payment."),
        ],
    )

    assert result.inserted == 2
    assert count(db, Activity) == 2


def test_unmatched_activity(claim_database):
    db = claim_database

    result, run_id = run_import(
        db,
        "activities",
        [activity_row(claim_number="UNKNOWN")],
    )

    assert result.rejected == 1
    assert count(db, Activity) == 0

    issue = db.scalar(
        select(ImportIssue).where(
            ImportIssue.import_run_id == run_id
        )
    )

    assert issue.error_code == "UNMATCHED_ACTIVITY"


@pytest.mark.parametrize(
    "changes",
    [
        {"type": "Unsupported"},
        {"author": ""},
        {"note": ""},
        {"activity_date": "invalid"},
        {"claim_number": ""},
    ],
)
def test_invalid_activity(claim_database, changes):
    db = claim_database

    result, _ = run_import(
        db,
        "activities",
        [activity_row(**changes)],
    )

    assert result.rejected == 1
    assert count(db, Activity) == 0


def test_payment_promise_is_not_recovery(claim_database):
    db = claim_database

    run_import(
        db,
        "activities",
        [
            activity_row(
                note="Payer promised to pay $15,000."
            )
        ],
    )

    claim = db.scalar(select(Claim))

    summary = get_claim_financial_summary(
        db, claim.id
    )

    assert summary.recovered_amount_cents == 0
    assert summary.outstanding_amount_cents == 1500000
    assert summary.payment_count == 0

    assert count(db, Activity) == 1
    assert count(db, Payment) == 0


def test_paid_status_is_not_recovery(claim_database):
    db = claim_database

    claim = db.scalar(select(Claim))

    claim.status = "Paid"

    db.commit()

    summary = get_claim_financial_summary(
        db, claim.id
    )

    assert summary.recovered_amount_cents == 0
    assert summary.payment_count == 0


def test_orphan_payment_can_be_reimported(
    claim_database,
):
    db = claim_database

    source = payment_row(
        claim_number="000999"
    )

    first, _ = run_import(
        db,
        "payments",
        [source],
    )

    assert first.rejected == 1

    run_import(
        db,
        "claims",
        [claim_row(claim_number="000999")],
    )

    second, _ = run_import(
        db,
        "payments",
        [source],
    )

    assert second.inserted == 1
    assert count(db, Payment) == 1

    third, _ = run_import(
        db,
        "payments",
        [source],
    )

    assert third.skipped == 1
    assert count(db, Payment) == 1
