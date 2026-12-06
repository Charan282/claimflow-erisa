"""Cross-feature and concurrency tests for claim lifecycle."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AuditLog, Claim
from app.schemas.claim_lifecycle import (
    ChangeClaimStatusRequest,
)
from app.services.claim_lifecycle import (
    LifecycleConflictError,
    change_claim_status,
    get_claim_status_history,
)
from app.services.claim_queue import get_claim_queue

from test_claim_lifecycle import (
    environment,
    change,
    reopen,
    audit_count,
)


def queue_claim_ids(db):
    queue = get_claim_queue(
        db,
        offset=0,
        limit=100,
    )

    return {
        item.claim_id
        for item in queue.items
    }


def test_new_claim_appears_in_queue(environment):
    db, ids = environment

    assert ids["claim"] in queue_claim_ids(db)


def test_final_denial_removes_claim_from_queue(
    environment,
):
    db, ids = environment

    change(db, ids, "Denied - Final")

    queued = queue_claim_ids(db)

    assert ids["claim"] not in queued
    assert ids["other_claim"] in queued


def test_reopening_restores_queue_eligibility(
    environment,
):
    db, ids = environment

    closed = change(
        db,
        ids,
        "Denied - Final",
    )

    assert ids["claim"] not in queue_claim_ids(db)

    db.rollback()

    reopen(
        db,
        ids,
        expected="Denied - Final",
        timestamp=closed.workflow_updated_at,
    )

    assert ids["claim"] in queue_claim_ids(db)


def test_paid_claim_with_outstanding_remains_in_queue(
    environment,
):
    db, ids = environment

    change(db, ids, "Paid")

    queue = get_claim_queue(
        db,
        offset=0,
        limit=100,
    )

    item = next(
        item
        for item in queue.items
        if item.claim_id == ids["claim"]
    )

    assert item.outstanding_amount_cents == 1000000
    assert item.recovered_amount_cents == 0
    assert item.status == "Paid"


def test_reopening_audit_failure_rolls_back(
    environment,
    monkeypatch,
):
    db, ids = environment

    closed = change(
        db,
        ids,
        "Denied - Final",
    )

    original_add = db.add

    def fail_audit(instance, *args, **kwargs):
        if isinstance(instance, AuditLog):
            raise RuntimeError(
                "Simulated reopening audit failure"
            )

        return original_add(
            instance,
            *args,
            **kwargs,
        )

    monkeypatch.setattr(
        db,
        "add",
        fail_audit,
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated reopening audit failure",
    ):
        reopen(
            db,
            ids,
            expected="Denied - Final",
            timestamp=closed.workflow_updated_at,
        )

    claim = db.get(Claim, ids["claim"])

    assert claim.status == "Denied - Final"

    assert claim.workflow_updated_at == (
        closed.workflow_updated_at
    )

    assert audit_count(db) == 1


def test_history_excludes_unrelated_audit_actions(
    environment,
):
    db, ids = environment

    result = change(
        db,
        ids,
        "In Review",
    )

    db.add(
        AuditLog(
            user_id=ids["analyst"],
            action="ACTIVITY_CREATED",
            entity_type="activity",
            entity_id=str(ids["claim"]),
            after_values={
                "claim_id": ids["claim"],
            },
        )
    )

    db.commit()

    history = get_claim_status_history(
        db,
        claim_id=ids["claim"],
    )

    assert history.total == 1

    assert history.items[0].audit_id == (
        result.audit_id
    )


def test_simultaneous_status_changes_only_one_succeeds(
    environment,
):
    db, ids = environment

    engine = db.get_bind()

    barrier = Barrier(2)

    def worker(destination):
        with Session(
            engine,
            expire_on_commit=False,
        ) as worker_db:

            payload = ChangeClaimStatusRequest(
                expected_status="New",
                expected_workflow_updated_at=None,
                new_status=destination,
            )

            barrier.wait(timeout=10)

            try:
                result = change_claim_status(
                    worker_db,
                    claim_id=ids["claim"],
                    analyst_id=ids["analyst"],
                    payload=payload,
                )

                return (
                    "success",
                    result.status.value,
                )

            except LifecycleConflictError:
                return ("conflict", destination)

    with ThreadPoolExecutor(
        max_workers=2
    ) as executor:

        first = executor.submit(
            worker,
            "In Review",
        )

        second = executor.submit(
            worker,
            "Denied - Final",
        )

        results = [
            first.result(timeout=20),
            second.result(timeout=20),
        ]

    assert sorted(
        result[0]
        for result in results
    ) == ["conflict", "success"]

    winning_status = next(
        result[1]
        for result in results
        if result[0] == "success"
    )

    with Session(engine) as verification_db:

        claim = verification_db.get(
            Claim,
            ids["claim"],
        )

        assert claim.status == winning_status

        count = verification_db.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(
                AuditLog.action
                == "CLAIM_STATUS_CHANGED"
            )
        )

        assert count == 1
