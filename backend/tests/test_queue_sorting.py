"""Regression tests for alternative work queue sorting."""

from test_authentication_api import (
    api_environment,
    populated_claim_details,
)


def test_default_priority_unchanged(populated_claim_details):
    client, _ = populated_claim_details

    default = client.get("/api/claims/queue")
    explicit = client.get(
        "/api/claims/queue",
        params={"sort_by": "priority"},
    )

    assert default.status_code == 200
    assert explicit.status_code == 200
    assert default.json() == explicit.json()


def test_outstanding_descending(populated_claim_details):
    client, _ = populated_claim_details

    response = client.get(
        "/api/claims/queue",
        params={"sort_by": "outstanding", "limit": 100},
    )

    assert response.status_code == 200

    items = response.json()["items"]
    amounts = [
        item["outstanding_amount_cents"]
        for item in items
    ]

    assert len(amounts) >= 2
    assert amounts == sorted(amounts, reverse=True)


def test_sorting_preserves_financial_summary(
    populated_claim_details,
):
    client, _ = populated_claim_details

    priority = client.get(
        "/api/claims/queue",
        params={"limit": 100},
    )

    outstanding = client.get(
        "/api/claims/queue",
        params={"sort_by": "outstanding", "limit": 100},
    )

    assert priority.status_code == 200
    assert outstanding.status_code == 200

    first = priority.json()
    second = outstanding.json()

    assert first["summary"] == second["summary"]
    assert first["total"] == second["total"]

    assert {
        item["claim_id"] for item in first["items"]
    } == {
        item["claim_id"] for item in second["items"]
    }


def test_sorting_before_pagination(
    populated_claim_details,
):
    client, _ = populated_claim_details

    full = client.get(
        "/api/claims/queue",
        params={"sort_by": "outstanding", "limit": 100},
    )

    assert full.status_code == 200

    expected = full.json()["items"]
    collected = []

    for offset in range(len(expected)):
        response = client.get(
            "/api/claims/queue",
            params={
                "sort_by": "outstanding",
                "offset": offset,
                "limit": 1,
            },
        )

        assert response.status_code == 200
        collected.extend(response.json()["items"])

    assert collected == expected


def test_invalid_sort_mode(populated_claim_details):
    client, _ = populated_claim_details

    response = client.get(
        "/api/claims/queue",
        params={"sort_by": "invalid"},
    )

    assert response.status_code == 422


def test_sorted_queue_requires_authentication(
    api_environment,
):
    client, _, _ = api_environment

    response = client.get(
        "/api/claims/queue",
        params={"sort_by": "outstanding"},
    )

    assert response.status_code == 401
