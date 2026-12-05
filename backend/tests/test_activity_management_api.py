"""HTTP integration tests for activity management."""

from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.core.enums import ClaimStatus
from app.db.types import utc_now
from app.models import (
    Account,
    Activity,
    ActivityCorrection,
    AuditLog,
    Claim,
)

from test_authentication_api import (
    api_environment,
    sign_in,
    HEADERS,
)


@pytest.fixture
def activity_api(api_environment):
    client, factory, analyst_id = api_environment

    with factory() as db:
        account = Account(
            account_id="H001",
            hospital_name="Test Hospital",
            city="Plano",
            state="TX",
        )

        db.add(account)
        db.flush()

        claims = []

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
                source_status=ClaimStatus.NEW.value,
                status=ClaimStatus.NEW.value,
                source_created_at=datetime(
                    2026, 1, 20, tzinfo=UTC
                ),
            )

            db.add(claim)
            claims.append(claim)

        db.commit()

        claim_id = claims[0].id
        other_claim_id = claims[1].id

    return client, factory, {
        "claim": claim_id,
        "other_claim": other_claim_id,
        "analyst": analyst_id,
    }


def activity_url(claim_id):
    return f"/api/claims/{claim_id}/activities"


def correction_url(claim_id, activity_id):
    return (
        f"{activity_url(claim_id)}"
        f"/{activity_id}/corrections"
    )


def activity_payload(**overrides):
    values = {
        "activity_date": "2026-02-10",
        "activity_type": "Call",
        "note": "Payer promised $5000.",
    }

    values.update(overrides)

    return values


def correction_payload(**overrides):
    values = {
        "activity_date": "2026-02-10",
        "activity_type": "Call",
        "note": "Payer promised $4000.",
        "reason": "Corrected payment promise",
        "expected_correction_id": None,
    }

    values.update(overrides)

    return values


def create_test_activity(client, claim_id):
    response = client.post(
        activity_url(claim_id),
        json=activity_payload(),
        headers=HEADERS,
    )

    assert response.status_code == 201, response.text

    return response.json()["activity_id"]


def test_create_activity_requires_authentication(activity_api):
    client, _, ids = activity_api

    response = client.post(
        activity_url(ids["claim"]),
        json=activity_payload(),
        headers=HEADERS,
    )

    assert response.status_code == 401


def test_correction_requires_authentication(activity_api):
    client, _, ids = activity_api

    response = client.post(
        correction_url(ids["claim"], 1),
        json=correction_payload(),
        headers=HEADERS,
    )

    assert response.status_code == 401


def test_successful_activity_creation(activity_api):
    client, factory, ids = activity_api

    sign_in(client)

    response = client.post(
        activity_url(ids["claim"]),
        json=activity_payload(),
        headers=HEADERS,
    )

    assert response.status_code == 201

    result = response.json()

    assert result["claim_id"] == ids["claim"]

    with factory() as db:
        activity = db.get(
            Activity, result["activity_id"]
        )

        assert activity is not None
        assert activity.user_id == ids["analyst"]
        assert activity.author_name == "Test Analyst"
        assert activity.note == "Payer promised $5000."

        audit = db.scalar(
            select(AuditLog).where(
                AuditLog.action == "ACTIVITY_CREATED",
                AuditLog.entity_id == str(activity.id),
            )
        )

        assert audit is not None
        assert audit.user_id == ids["analyst"]


def test_successful_activity_correction(activity_api):
    client, factory, ids = activity_api

    sign_in(client)

    activity_id = create_test_activity(
        client, ids["claim"]
    )

    response = client.post(
        correction_url(ids["claim"], activity_id),
        json=correction_payload(),
        headers=HEADERS,
    )

    assert response.status_code == 201

    result = response.json()

    assert result["activity_id"] == activity_id
    assert result["claim_id"] == ids["claim"]

    with factory() as db:
        original = db.get(Activity, activity_id)

        correction = db.get(
            ActivityCorrection,
            result["correction_id"],
        )

        assert original.note == "Payer promised $5000."
        assert correction.corrected_by == ids["analyst"]
        assert correction.previous_values["note"] == (
            "Payer promised $5000."
        )
        assert correction.corrected_values["note"] == (
            "Payer promised $4000."
        )

        audit = db.scalar(
            select(AuditLog).where(
                AuditLog.action == "ACTIVITY_CORRECTED",
                AuditLog.entity_id == str(activity_id),
            )
        )

        assert audit is not None
        assert audit.user_id == ids["analyst"]


def test_multiple_corrections(activity_api):
    client, factory, ids = activity_api

    sign_in(client)

    activity_id = create_test_activity(
        client, ids["claim"]
    )

    url = correction_url(ids["claim"], activity_id)

    first = client.post(
        url,
        json=correction_payload(),
        headers=HEADERS,
    )

    assert first.status_code == 201

    first_id = first.json()["correction_id"]

    second = client.post(
        url,
        json=correction_payload(
            note="Payer promised $3000.",
            expected_correction_id=first_id,
        ),
        headers=HEADERS,
    )

    assert second.status_code == 201

    with factory() as db:
        first_record = db.get(
            ActivityCorrection, first_id
        )

        second_record = db.get(
            ActivityCorrection,
            second.json()["correction_id"],
        )

        assert second_record.previous_values == (
            first_record.corrected_values
        )

        assert second_record.corrected_values["note"] == (
            "Payer promised $3000."
        )


def test_stale_correction_returns_409(activity_api):
    client, factory, ids = activity_api

    sign_in(client)

    activity_id = create_test_activity(
        client, ids["claim"]
    )

    url = correction_url(ids["claim"], activity_id)

    first = client.post(
        url,
        json=correction_payload(),
        headers=HEADERS,
    )

    assert first.status_code == 201

    stale = client.post(
        url,
        json=correction_payload(
            note="Stale correction",
        ),
        headers=HEADERS,
    )

    assert stale.status_code == 409

    assert stale.json()["detail"] == (
        "Activity changed. Refresh before correcting."
    )

    with factory() as db:
        count = db.scalar(
            select(func.count())
            .select_from(ActivityCorrection)
        )

        assert count == 1


def test_no_change_correction_returns_422(activity_api):
    client, factory, ids = activity_api

    sign_in(client)

    activity_id = create_test_activity(
        client, ids["claim"]
    )

    response = client.post(
        correction_url(ids["claim"], activity_id),
        json=correction_payload(
            note="Payer promised $5000.",
        ),
        headers=HEADERS,
    )

    assert response.status_code == 422

    assert response.json()["detail"] == (
        "Correction must change at least one field"
    )

    with factory() as db:
        assert db.scalar(
            select(func.count())
            .select_from(ActivityCorrection)
        ) == 0


def test_missing_claim_returns_404(activity_api):
    client, _, _ = activity_api

    sign_in(client)

    response = client.post(
        activity_url(999999),
        json=activity_payload(),
        headers=HEADERS,
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Claim not found"


def test_missing_activity_returns_404(activity_api):
    client, _, ids = activity_api

    sign_in(client)

    response = client.post(
        correction_url(ids["claim"], 999999),
        json=correction_payload(),
        headers=HEADERS,
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Activity not found"


def test_cross_claim_correction_returns_404(activity_api):
    client, factory, ids = activity_api

    sign_in(client)

    activity_id = create_test_activity(
        client, ids["claim"]
    )

    response = client.post(
        correction_url(
            ids["other_claim"], activity_id
        ),
        json=correction_payload(),
        headers=HEADERS,
    )

    assert response.status_code == 404

    with factory() as db:
        assert db.scalar(
            select(func.count())
            .select_from(ActivityCorrection)
        ) == 0


@pytest.mark.parametrize(
    "origin",
    [None, "null", "https://untrusted.example.com"],
)
def test_create_activity_origin_protection(
    activity_api, origin
):
    client, factory, ids = activity_api

    sign_in(client)

    headers = {} if origin is None else {
        "Origin": origin,
    }

    response = client.post(
        activity_url(ids["claim"]),
        json=activity_payload(),
        headers=headers,
    )

    assert response.status_code == 403

    with factory() as db:
        assert db.scalar(
            select(func.count()).select_from(Activity)
        ) == 0


@pytest.mark.parametrize(
    "origin",
    [None, "null", "https://untrusted.example.com"],
)
def test_correction_origin_protection(
    activity_api, origin
):
    client, factory, ids = activity_api

    sign_in(client)

    activity_id = create_test_activity(
        client, ids["claim"]
    )

    headers = {} if origin is None else {
        "Origin": origin,
    }

    response = client.post(
        correction_url(ids["claim"], activity_id),
        json=correction_payload(),
        headers=headers,
    )

    assert response.status_code == 403

    with factory() as db:
        assert db.scalar(
            select(func.count())
            .select_from(ActivityCorrection)
        ) == 0


@pytest.mark.parametrize(
    "overrides",
    [
        {"note": ""},
        {"note": "   "},
        {"activity_type": "Unsupported"},
        {"author_name": "Forged Author"},
        {"user_id": 999999},
        {"activity_date": "invalid-date"},
    ],
)
def test_invalid_activity_returns_422(
    activity_api, overrides
):
    client, factory, ids = activity_api

    sign_in(client)

    response = client.post(
        activity_url(ids["claim"]),
        json=activity_payload(**overrides),
        headers=HEADERS,
    )

    assert response.status_code == 422

    with factory() as db:
        assert db.scalar(
            select(func.count()).select_from(Activity)
        ) == 0


def test_future_activity_returns_422(activity_api):
    client, _, ids = activity_api

    sign_in(client)

    future_date = (
        utc_now().date() + timedelta(days=1)
    ).isoformat()

    response = client.post(
        activity_url(ids["claim"]),
        json=activity_payload(
            activity_date=future_date
        ),
        headers=HEADERS,
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "overrides",
    [
        {"reason": ""},
        {"reason": "   "},
        {"expected_correction_id": 0},
        {"expected_correction_id": -1},
        {"corrected_by": 999999},
    ],
)
def test_invalid_correction_returns_422(
    activity_api, overrides
):
    client, factory, ids = activity_api

    sign_in(client)

    activity_id = create_test_activity(
        client, ids["claim"]
    )

    response = client.post(
        correction_url(ids["claim"], activity_id),
        json=correction_payload(**overrides),
        headers=HEADERS,
    )

    assert response.status_code == 422

    with factory() as db:
        assert db.scalar(
            select(func.count())
            .select_from(ActivityCorrection)
        ) == 0


def test_missing_expected_correction_id(activity_api):
    client, _, ids = activity_api

    sign_in(client)

    activity_id = create_test_activity(
        client, ids["claim"]
    )

    payload = correction_payload()

    del payload["expected_correction_id"]

    response = client.post(
        correction_url(ids["claim"], activity_id),
        json=payload,
        headers=HEADERS,
    )

    assert response.status_code == 422


def test_activity_history_remains_accessible(activity_api):
    client, _, ids = activity_api

    sign_in(client)

    activity_id = create_test_activity(
        client, ids["claim"]
    )

    correction = client.post(
        correction_url(ids["claim"], activity_id),
        json=correction_payload(),
        headers=HEADERS,
    )

    assert correction.status_code == 201

    response = client.get(
        activity_url(ids["claim"])
    )

    assert response.status_code == 200

    assert "Payer promised $5000." in response.text
    assert "Payer promised $4000." in response.text
