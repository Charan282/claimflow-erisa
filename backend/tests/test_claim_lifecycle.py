"""Regression tests for claim lifecycle management."""

from datetime import UTC, date, datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.session import create_database_engine
from app.models import Account, AuditLog, Claim, User
from app.schemas.claim_lifecycle import (
    ChangeClaimStatusRequest,
    ReopenClaimRequest,
)
from app.services.claim_detail import ClaimNotFoundError
from app.services.claim_lifecycle import (
    LifecycleConflictError,
    LifecyclePermissionError,
    LifecycleTransitionError,
    change_claim_status,
    get_claim_status_history,
    reopen_claim,
)
from app.services.financial import (
    get_claim_financial_summary,
)


@pytest.fixture
def environment(tmp_path):
    engine = create_database_engine(
        f"sqlite:///{tmp_path / 'lifecycle.db'}"
    )

    Base.metadata.create_all(engine)

    try:
        with Session(
            engine,
            expire_on_commit=False,
        ) as db:

            account = Account(
                account_id="H001",
                hospital_name="Test Hospital",
                city="Plano",
                state="TX",
            )

            analyst = User(
                email="analyst@example.com",
                full_name="Test Analyst",
                password_hash="test-only-placeholder",
                is_active=True,
            )

            inactive = User(
                email="inactive@example.com",
                full_name="Inactive Analyst",
                password_hash="test-only-placeholder",
                is_active=False,
            )

            db.add_all([
                account,
                analyst,
                inactive,
            ])

            db.flush()

            claims = {}

            for number in ("CLM-001", "CLM-002"):
                claim = Claim(
                    account_id="H001",
                    claim_number=number,
                    patient_ref=f"TEST-{number}",
                    payer_name="Test Insurance",
                    date_of_service=date(2026, 1, 1),
                    billed_amount_cents=1500000,
                    expected_amount_cents=1000000,
                    denial_date=date(2026, 1, 10),
                    denial_received_date=date(2026, 1, 15),
                    denial_reason="Test denial",
                    source_status="New",
                    status="New",
                    source_created_at=datetime(
                        2026, 1, 20, tzinfo=UTC
                    ),
                )

                db.add(claim)
                db.flush()

                claims[number] = claim.id

            ids = {
                "claim": claims["CLM-001"],
                "other_claim": claims["CLM-002"],
                "analyst": analyst.id,
                "inactive": inactive.id,
            }

            db.commit()

            yield db, ids

    finally:
        engine.dispose()


def change(
    db,
    ids,
    destination,
    *,
    expected="New",
    timestamp=None,
    reason=None,
    analyst_id=None,
    claim_id=None,
):
    return change_claim_status(
        db,
        claim_id=(
            ids["claim"]
            if claim_id is None
            else claim_id
        ),
        analyst_id=(
            ids["analyst"]
            if analyst_id is None
            else analyst_id
        ),
        payload=ChangeClaimStatusRequest(
            expected_status=expected,
            expected_workflow_updated_at=timestamp,
            new_status=destination,
            reason=reason,
        ),
    )


def reopen(
    db,
    ids,
    *,
    expected,
    timestamp,
    reason="Additional documentation received",
):
    return reopen_claim(
        db,
        claim_id=ids["claim"],
        analyst_id=ids["analyst"],
        payload=ReopenClaimRequest(
            expected_status=expected,
            expected_workflow_updated_at=timestamp,
            reason=reason,
        ),
    )


def audit_count(db):
    return db.scalar(
        select(func.count()).select_from(AuditLog)
    )


def test_new_to_in_review(environment):
    db, ids = environment

    result = change(db, ids, "In Review")

    assert result.previous_status.value == "New"
    assert result.status.value == "In Review"
    assert result.workflow_updated_at is not None

    claim = db.get(Claim, ids["claim"])

    assert claim.status == "In Review"
    assert claim.source_status == "New"
    assert claim.workflow_updated_at == (
        result.workflow_updated_at
    )


@pytest.mark.parametrize(
    "source,destination",
    [
        ("New", "In Review"),
        ("New", "Paid"),
        ("New", "Denied - Final"),
        ("In Review", "Appealed"),
        ("In Review", "Paid"),
        ("In Review", "Denied - Final"),
        ("Appealed", "In Review"),
        ("Appealed", "Paid"),
        ("Appealed", "Denied - Final"),
    ],
)
def test_all_normal_transitions(
    environment,
    source,
    destination,
):
    db, ids = environment

    claim = db.get(Claim, ids["claim"])
    claim.status = source
    db.commit()

    result = change(
        db,
        ids,
        destination,
        expected=source,
    )

    assert result.previous_status.value == source
    assert result.status.value == destination
    assert audit_count(db) == 1


@pytest.mark.parametrize(
    "source,destination",
    [
        ("New", "New"),
        ("New", "Appealed"),
        ("In Review", "New"),
        ("In Review", "In Review"),
        ("Appealed", "New"),
        ("Appealed", "Appealed"),
        ("Paid", "In Review"),
        ("Paid", "Denied - Final"),
        ("Denied - Final", "Paid"),
        ("Denied - Final", "In Review"),
    ],
)
def test_invalid_transitions(
    environment,
    source,
    destination,
):
    db, ids = environment

    claim = db.get(Claim, ids["claim"])
    claim.status = source
    db.commit()

    with pytest.raises(LifecycleTransitionError):
        change(
            db,
            ids,
            destination,
            expected=source,
        )

    assert db.get(Claim, ids["claim"]).status == source
    assert audit_count(db) == 0


@pytest.mark.parametrize(
    "closed_status",
    ["Paid", "Denied - Final"],
)
def test_reopen_closed_claim(
    environment,
    closed_status,
):
    db, ids = environment

    closed = change(db, ids, closed_status)

    result = reopen(
        db,
        ids,
        expected=closed_status,
        timestamp=closed.workflow_updated_at,
    )

    assert result.status.value == "In Review"
    assert result.previous_status.value == closed_status

    assert (
        result.workflow_updated_at
        > closed.workflow_updated_at
    )

    audit = db.get(AuditLog, result.audit_id)

    assert audit.action == "CLAIM_REOPENED"
    assert audit.user_id == ids["analyst"]
    assert audit.reason == (
        "Additional documentation received"
    )

    assert audit_count(db) == 2


@pytest.mark.parametrize(
    "status",
    ["New", "In Review", "Appealed"],
)
def test_cannot_reopen_active_claim(
    environment,
    status,
):
    db, ids = environment

    claim = db.get(Claim, ids["claim"])
    claim.status = status
    db.commit()

    with pytest.raises(LifecycleTransitionError):
        reopen(
            db,
            ids,
            expected=status,
            timestamp=None,
        )

    assert audit_count(db) == 0


def test_stale_status_rejected(environment):
    db, ids = environment

    change(db, ids, "In Review")

    with pytest.raises(LifecycleConflictError):
        change(db, ids, "Paid")

    assert audit_count(db) == 1


def test_stale_timestamp_rejected(environment):
    db, ids = environment

    change(db, ids, "In Review")

    with pytest.raises(LifecycleConflictError):
        change(
            db,
            ids,
            "Appealed",
            expected="In Review",
            timestamp=None,
        )

    assert audit_count(db) == 1


def test_status_cycle_still_rejects_stale_request(
    environment,
):
    db, ids = environment

    first = change(db, ids, "In Review")

    second = change(
        db,
        ids,
        "Appealed",
        expected="In Review",
        timestamp=first.workflow_updated_at,
    )

    third = change(
        db,
        ids,
        "In Review",
        expected="Appealed",
        timestamp=second.workflow_updated_at,
    )

    assert third.workflow_updated_at > (
        first.workflow_updated_at
    )

    with pytest.raises(LifecycleConflictError):
        change(
            db,
            ids,
            "Paid",
            expected="In Review",
            timestamp=first.workflow_updated_at,
        )

    assert audit_count(db) == 3


def test_inactive_analyst_rejected(environment):
    db, ids = environment

    with pytest.raises(LifecyclePermissionError):
        change(
            db,
            ids,
            "In Review",
            analyst_id=ids["inactive"],
        )

    assert audit_count(db) == 0


def test_unknown_analyst_rejected(environment):
    db, ids = environment

    with pytest.raises(LifecyclePermissionError):
        change(
            db,
            ids,
            "In Review",
            analyst_id=999999,
        )

    assert audit_count(db) == 0


def test_missing_claim_rejected(environment):
    db, ids = environment

    with pytest.raises(ClaimNotFoundError):
        change(
            db,
            ids,
            "In Review",
            claim_id=999999,
        )

    assert audit_count(db) == 0


def test_status_change_audit(environment):
    db, ids = environment

    result = change(
        db,
        ids,
        "In Review",
        reason="Reviewing denial documents",
    )

    audit = db.get(AuditLog, result.audit_id)

    assert audit.action == "CLAIM_STATUS_CHANGED"
    assert audit.entity_type == "claim"
    assert audit.entity_id == str(ids["claim"])
    assert audit.user_id == ids["analyst"]
    assert audit.before_values["status"] == "New"
    assert audit.after_values["status"] == "In Review"
    assert audit.reason == "Reviewing denial documents"

    assert audit.after_values[
        "workflow_updated_at"
    ] == result.workflow_updated_at.isoformat()


def test_audit_failure_rolls_back_status(
    environment,
    monkeypatch,
):
    db, ids = environment

    original_add = db.add

    def fail_audit(instance, *args, **kwargs):
        if isinstance(instance, AuditLog):
            raise RuntimeError("Simulated audit failure")

        return original_add(instance, *args, **kwargs)

    monkeypatch.setattr(db, "add", fail_audit)

    with pytest.raises(
        RuntimeError,
        match="Simulated audit failure",
    ):
        change(db, ids, "In Review")

    claim = db.get(Claim, ids["claim"])

    assert claim.status == "New"
    assert claim.workflow_updated_at is None
    assert audit_count(db) == 0


def test_existing_transaction_rejected(environment):
    db, ids = environment

    with db.begin():
        assert db.in_transaction()

        with pytest.raises(
            RuntimeError,
            match="fresh transaction",
        ):
            change(db, ids, "In Review")

    assert audit_count(db) == 0


def test_financial_isolation(environment):
    db, ids = environment

    before = get_claim_financial_summary(
        db, ids["claim"]
    )

    db.rollback()

    change(db, ids, "Paid")

    after = get_claim_financial_summary(
        db, ids["claim"]
    )

    assert before.recovered_amount_cents == 0
    assert after.recovered_amount_cents == 0

    assert (
        before.outstanding_amount_cents
        == after.outstanding_amount_cents
        == 1000000
    )

    assert before.payment_count == after.payment_count


def test_history_order_and_pagination(environment):
    db, ids = environment

    first = change(db, ids, "In Review")

    second = change(
        db,
        ids,
        "Appealed",
        expected="In Review",
        timestamp=first.workflow_updated_at,
    )

    history = get_claim_status_history(
        db,
        claim_id=ids["claim"],
        offset=0,
        limit=1,
    )

    assert history.total == 2
    assert len(history.items) == 1
    assert history.items[0].audit_id == second.audit_id
    assert history.status.value == "Appealed"

    next_page = get_claim_status_history(
        db,
        claim_id=ids["claim"],
        offset=1,
        limit=1,
    )

    assert next_page.items[0].audit_id == first.audit_id


def test_history_isolated_by_claim(environment):
    db, ids = environment

    change(db, ids, "In Review")

    change(
        db,
        ids,
        "Paid",
        claim_id=ids["other_claim"],
    )

    history = get_claim_status_history(
        db,
        claim_id=ids["claim"],
    )

    assert history.total == 1
    assert history.items[0].status.value == "In Review"


def test_empty_history(environment):
    db, ids = environment

    history = get_claim_status_history(
        db,
        claim_id=ids["claim"],
    )

    assert history.total == 0
    assert history.items == []
    assert history.status.value == "New"
    assert history.workflow_updated_at is None


@pytest.mark.parametrize(
    "offset,limit",
    [
        (-1, 50),
        (0, 0),
        (0, 101),
    ],
)
def test_invalid_history_pagination(
    environment,
    offset,
    limit,
):
    db, ids = environment

    with pytest.raises(ValueError):
        get_claim_status_history(
            db,
            claim_id=ids["claim"],
            offset=offset,
            limit=limit,
        )


def test_missing_claim_history(environment):
    db, ids = environment

    with pytest.raises(ClaimNotFoundError):
        get_claim_status_history(
            db,
            claim_id=999999,
        )
