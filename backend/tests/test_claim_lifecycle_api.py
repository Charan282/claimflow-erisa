"""HTTP integration tests for claim lifecycle management."""

from datetime import UTC, date, datetime

import pytest
from sqlalchemy import func, select

from app.models import Account, AuditLog, Claim, Payment

from test_authentication_api import (
    HEADERS,
    api_environment,
    sign_in,
)


@pytest.fixture
def lifecycle_api(api_environment):
    client, factory, analyst_id = api_environment

    with factory() as db:

        db.add(
            Account(
                account_id="H001",
                hospital_name="Test Hospital",
                city="Plano",
                state="TX",
            )
        )

        db.flush()

        ids = {}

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

            ids[number] = claim.id

        db.commit()

    return client, factory, {
        "claim": ids["CLM-001"],
        "other_claim": ids["CLM-002"],
        "analyst": analyst_id,
    }


def status_url(claim_id):
    return f"/api/claims/{claim_id}/status"


def reopen_url(claim_id):
    return f"/api/claims/{claim_id}/reopen"


def history_url(claim_id):
    return f"/api/claims/{claim_id}/status-history"


def status_payload(**overrides):
    payload = {
        "expected_status": "New",
        "expected_workflow_updated_at": None,
        "new_status": "In Review",
        "reason": "Reviewing denial documentation",
    }

    payload.update(overrides)

    return payload


def reopen_payload(**overrides):
    payload = {
        "expected_status": "Denied - Final",
        "expected_workflow_updated_at": None,
        "reason": "Additional documentation received",
    }

    payload.update(overrides)

    return payload


def change_status(
    client,
    claim_id,
    destination,
    *,
    expected="New",
    timestamp=None,
):
    response = client.patch(
        status_url(claim_id),
        json=status_payload(
            expected_status=expected,
            expected_workflow_updated_at=timestamp,
            new_status=destination,
        ),
        headers=HEADERS,
    )

    assert response.status_code == 200, response.text

    return response.json()


def lifecycle_audit_count(factory):
    with factory() as db:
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


@pytest.mark.parametrize(
    "operation",
    ["status", "reopen", "history"],
)
def test_authentication_required(
    lifecycle_api,
    operation,
):
    client, factory, ids = lifecycle_api

    claim_id = ids["claim"]

    if operation == "status":
        response = client.patch(
            status_url(claim_id),
            json=status_payload(),
            headers=HEADERS,
        )

    elif operation == "reopen":
        response = client.post(
            reopen_url(claim_id),
            json=reopen_payload(),
            headers=HEADERS,
        )

    else:
        response = client.get(
            history_url(claim_id)
        )

    assert response.status_code == 401
    assert lifecycle_audit_count(factory) == 0


def test_successful_status_change(lifecycle_api):
    client, factory, ids = lifecycle_api

    sign_in(client)

    result = change_status(
        client,
        ids["claim"],
        "In Review",
    )

    assert result["claim_id"] == ids["claim"]
    assert result["previous_status"] == "New"
    assert result["status"] == "In Review"
    assert result["workflow_updated_at"] is not None

    with factory() as db:

        claim = db.get(Claim, ids["claim"])

        audit = db.get(
            AuditLog,
            result["audit_id"],
        )

        assert claim.status == "In Review"
        assert claim.source_status == "New"
        assert claim.workflow_updated_at is not None

        assert audit.action == "CLAIM_STATUS_CHANGED"
        assert audit.user_id == ids["analyst"]
        assert audit.entity_type == "claim"
        assert audit.entity_id == str(ids["claim"])
        assert audit.before_values["status"] == "New"
        assert audit.after_values["status"] == "In Review"


@pytest.mark.parametrize(
    "closed_status",
    ["Paid", "Denied - Final"],
)
def test_successful_reopening(
    lifecycle_api,
    closed_status,
):
    client, factory, ids = lifecycle_api

    sign_in(client)

    closed = change_status(
        client,
        ids["claim"],
        closed_status,
    )

    response = client.post(
        reopen_url(ids["claim"]),
        json=reopen_payload(
            expected_status=closed_status,
            expected_workflow_updated_at=(
                closed["workflow_updated_at"]
            ),
        ),
        headers=HEADERS,
    )

    assert response.status_code == 200, response.text

    result = response.json()

    assert result["previous_status"] == closed_status
    assert result["status"] == "In Review"

    with factory() as db:

        claim = db.get(Claim, ids["claim"])
        audit = db.get(AuditLog, result["audit_id"])

        assert claim.status == "In Review"
        assert audit.action == "CLAIM_REOPENED"
        assert audit.user_id == ids["analyst"]

        assert audit.reason == (
            "Additional documentation received"
        )

    assert lifecycle_audit_count(factory) == 2


@pytest.mark.parametrize(
    "destination",
    ["New", "Appealed"],
)
def test_invalid_transition_returns_422(
    lifecycle_api,
    destination,
):
    client, factory, ids = lifecycle_api

    sign_in(client)

    response = client.patch(
        status_url(ids["claim"]),
        json=status_payload(
            new_status=destination,
        ),
        headers=HEADERS,
    )

    assert response.status_code == 422

    assert response.json()["detail"] == (
        "Requested status transition is not permitted"
    )

    assert lifecycle_audit_count(factory) == 0


def test_closed_claim_cannot_bypass_reopening(
    lifecycle_api,
):
    client, factory, ids = lifecycle_api

    sign_in(client)

    closed = change_status(
        client,
        ids["claim"],
        "Denied - Final",
    )

    response = client.patch(
        status_url(ids["claim"]),
        json=status_payload(
            expected_status="Denied - Final",
            expected_workflow_updated_at=(
                closed["workflow_updated_at"]
            ),
            new_status="In Review",
        ),
        headers=HEADERS,
    )

    assert response.status_code == 422
    assert lifecycle_audit_count(factory) == 1


def test_active_claim_cannot_reopen(lifecycle_api):
    client, factory, ids = lifecycle_api

    sign_in(client)

    response = client.post(
        reopen_url(ids["claim"]),
        json=reopen_payload(
            expected_status="New",
        ),
        headers=HEADERS,
    )

    assert response.status_code == 422

    assert response.json()["detail"] == (
        "Only closed claims can be reopened"
    )

    assert lifecycle_audit_count(factory) == 0


@pytest.mark.parametrize(
    "operation",
    ["status", "reopen", "history"],
)
def test_missing_claim_returns_404(
    lifecycle_api,
    operation,
):
    client, factory, ids = lifecycle_api

    sign_in(client)

    if operation == "status":
        response = client.patch(
            status_url(999999),
            json=status_payload(),
            headers=HEADERS,
        )

    elif operation == "reopen":
        response = client.post(
            reopen_url(999999),
            json=reopen_payload(),
            headers=HEADERS,
        )

    else:
        response = client.get(
            history_url(999999)
        )

    assert response.status_code == 404
    assert response.json()["detail"] == "Claim not found"
    assert lifecycle_audit_count(factory) == 0


def test_stale_status_returns_409(lifecycle_api):
    client, factory, ids = lifecycle_api

    sign_in(client)

    change_status(
        client,
        ids["claim"],
        "In Review",
    )

    response = client.patch(
        status_url(ids["claim"]),
        json=status_payload(
            new_status="Paid",
        ),
        headers=HEADERS,
    )

    assert response.status_code == 409

    assert response.json()["detail"] == (
        "Claim workflow changed. Refresh before updating."
    )

    assert lifecycle_audit_count(factory) == 1


def test_stale_timestamp_returns_409(lifecycle_api):
    client, factory, ids = lifecycle_api

    sign_in(client)

    change_status(
        client,
        ids["claim"],
        "In Review",
    )

    response = client.patch(
        status_url(ids["claim"]),
        json=status_payload(
            expected_status="In Review",
            expected_workflow_updated_at=None,
            new_status="Appealed",
        ),
        headers=HEADERS,
    )

    assert response.status_code == 409
    assert lifecycle_audit_count(factory) == 1


def test_stale_reopening_returns_409(lifecycle_api):
    client, factory, ids = lifecycle_api

    sign_in(client)

    change_status(
        client,
        ids["claim"],
        "Denied - Final",
    )

    response = client.post(
        reopen_url(ids["claim"]),
        json=reopen_payload(
            expected_workflow_updated_at=None,
        ),
        headers=HEADERS,
    )

    assert response.status_code == 409
    assert lifecycle_audit_count(factory) == 1


@pytest.mark.parametrize(
    "origin",
    [
        None,
        "null",
        "https://untrusted.example.com",
    ],
)
@pytest.mark.parametrize(
    "operation",
    ["status", "reopen"],
)
def test_write_origin_protection(
    lifecycle_api,
    origin,
    operation,
):
    client, factory, ids = lifecycle_api

    sign_in(client)

    headers = (
        {}
        if origin is None
        else {"Origin": origin}
    )

    if operation == "status":
        response = client.patch(
            status_url(ids["claim"]),
            json=status_payload(),
            headers=headers,
        )

    else:
        response = client.post(
            reopen_url(ids["claim"]),
            json=reopen_payload(),
            headers=headers,
        )

    assert response.status_code == 403
    assert lifecycle_audit_count(factory) == 0


@pytest.mark.parametrize(
    "overrides",
    [
        {"new_status": "Unknown"},
        {"expected_status": "Unknown"},
        {"reason": ""},
        {"reason": "   "},
        {"reason": "a" * 2001},
        {"reason": "Invalid\x00reason"},
        {"analyst_id": 999},
        {
            "expected_workflow_updated_at":
                "2026-12-05T15:30:00"
        },
    ],
)
def test_invalid_status_payload(
    lifecycle_api,
    overrides,
):
    client, factory, ids = lifecycle_api

    sign_in(client)

    response = client.patch(
        status_url(ids["claim"]),
        json=status_payload(**overrides),
        headers=HEADERS,
    )

    assert response.status_code == 422
    assert lifecycle_audit_count(factory) == 0


@pytest.mark.parametrize(
    "overrides",
    [
        {"reason": ""},
        {"reason": "   "},
        {"reason": "a" * 2001},
        {"reason": "Invalid\x00reason"},
        {"analyst_id": 999},
        {"new_status": "Paid"},
    ],
)
def test_invalid_reopening_payload(
    lifecycle_api,
    overrides,
):
    client, factory, ids = lifecycle_api

    sign_in(client)

    response = client.post(
        reopen_url(ids["claim"]),
        json=reopen_payload(**overrides),
        headers=HEADERS,
    )

    assert response.status_code == 422
    assert lifecycle_audit_count(factory) == 0


def test_missing_reopening_reason(lifecycle_api):
    client, factory, ids = lifecycle_api

    sign_in(client)

    payload = reopen_payload()
    del payload["reason"]

    response = client.post(
        reopen_url(ids["claim"]),
        json=payload,
        headers=HEADERS,
    )

    assert response.status_code == 422
    assert lifecycle_audit_count(factory) == 0


def test_missing_concurrency_timestamp(lifecycle_api):
    client, factory, ids = lifecycle_api

    sign_in(client)

    payload = status_payload()

    del payload["expected_workflow_updated_at"]

    response = client.patch(
        status_url(ids["claim"]),
        json=payload,
        headers=HEADERS,
    )

    assert response.status_code == 422
    assert lifecycle_audit_count(factory) == 0


def test_empty_lifecycle_history(lifecycle_api):
    client, factory, ids = lifecycle_api

    sign_in(client)

    response = client.get(
        history_url(ids["claim"])
    )

    assert response.status_code == 200

    history = response.json()

    assert history["claim_id"] == ids["claim"]
    assert history["status"] == "New"
    assert history["workflow_updated_at"] is None
    assert history["items"] == []
    assert history["total"] == 0


def test_lifecycle_history_pagination(lifecycle_api):
    client, factory, ids = lifecycle_api

    sign_in(client)

    first = change_status(
        client,
        ids["claim"],
        "In Review",
    )

    second = change_status(
        client,
        ids["claim"],
        "Appealed",
        expected="In Review",
        timestamp=first["workflow_updated_at"],
    )

    response = client.get(
        history_url(ids["claim"]),
        params={"offset": 0, "limit": 1},
    )

    assert response.status_code == 200

    history = response.json()

    assert history["total"] == 2
    assert history["status"] == "Appealed"
    assert len(history["items"]) == 1

    assert history["items"][0]["audit_id"] == (
        second["audit_id"]
    )

    assert history["items"][0]["analyst_id"] == (
        ids["analyst"]
    )

    response = client.get(
        history_url(ids["claim"]),
        params={"offset": 1, "limit": 1},
    )

    assert response.status_code == 200

    assert response.json()["items"][0]["audit_id"] == (
        first["audit_id"]
    )


def test_history_isolated_by_claim(lifecycle_api):
    client, factory, ids = lifecycle_api

    sign_in(client)

    change_status(
        client,
        ids["claim"],
        "In Review",
    )

    change_status(
        client,
        ids["other_claim"],
        "Paid",
    )

    response = client.get(
        history_url(ids["claim"])
    )

    assert response.status_code == 200

    history = response.json()

    assert history["total"] == 1
    assert history["items"][0]["status"] == "In Review"


@pytest.mark.parametrize(
    "params",
    [
        {"offset": -1},
        {"limit": 0},
        {"limit": 101},
    ],
)
def test_invalid_history_pagination(
    lifecycle_api,
    params,
):
    client, factory, ids = lifecycle_api

    sign_in(client)

    response = client.get(
        history_url(ids["claim"]),
        params=params,
    )

    assert response.status_code == 422


def test_paid_status_does_not_create_payment(
    lifecycle_api,
):
    client, factory, ids = lifecycle_api

    sign_in(client)

    change_status(
        client,
        ids["claim"],
        "Paid",
    )

    with factory() as db:

        claim = db.get(Claim, ids["claim"])

        payment_count = db.scalar(
            select(func.count())
            .select_from(Payment)
            .where(Payment.claim_id == claim.id)
        )

        assert claim.status == "Paid"
        assert claim.expected_amount_cents == 1000000
        assert payment_count == 0


def test_history_includes_reopening_reason(
    lifecycle_api,
):
    client, factory, ids = lifecycle_api

    sign_in(client)

    closed = change_status(
        client,
        ids["claim"],
        "Denied - Final",
    )

    response = client.post(
        reopen_url(ids["claim"]),
        json=reopen_payload(
            expected_workflow_updated_at=(
                closed["workflow_updated_at"]
            ),
        ),
        headers=HEADERS,
    )

    assert response.status_code == 200

    response = client.get(
        history_url(ids["claim"])
    )

    assert response.status_code == 200

    history = response.json()

    assert history["total"] == 2
    assert history["status"] == "In Review"

    latest = history["items"][0]

    assert latest["action"] == "CLAIM_REOPENED"
    assert latest["previous_status"] == "Denied - Final"
    assert latest["status"] == "In Review"
    assert latest["analyst_id"] == ids["analyst"]

    assert latest["reason"] == (
        "Additional documentation received"
    )
