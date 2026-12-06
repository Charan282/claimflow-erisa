"""Regression tests for advisory AI without live inference."""

from unittest.mock import patch

import pytest

from app.api.routes.ai import AIRateLimiter
from app.services.ai import AIBusyError
from app.services.llm import (
    LLMSettings,
    LLMUnavailableError,
    LLMResponseError,
)

from test_authentication_api import (
    api_environment,
    populated_claim_details,
    HEADERS,
)


@pytest.fixture(autouse=True)
def isolated_ai_limiter(monkeypatch):
    monkeypatch.setattr(
        "app.api.routes.ai.ai_rate_limiter",
        AIRateLimiter(),
    )


@pytest.fixture
def mock_provider():
    settings = LLMSettings(
        base_url="http://localhost:11434/v1",
        model="synthetic-test-model",
        api_key="synthetic-key",
    )

    with patch(
        "app.services.ai.get_llm_settings",
        return_value=settings,
    ), patch(
        "app.services.ai.generate_completion",
        return_value="Synthetic advisory analysis.",
    ) as provider:
        yield provider


def test_claim_ai_requires_authentication(api_environment):
    client, _, _ = api_environment

    response = client.post(
        "/api/ai/claims/1/summary",
        headers=HEADERS,
    )

    assert response.status_code == 401


def test_dashboard_ai_requires_authentication(api_environment):
    client, _, _ = api_environment

    response = client.post(
        "/api/ai/dashboard/narrative",
        json={},
        headers=HEADERS,
    )

    assert response.status_code == 401


def test_claim_ai_rejects_untrusted_origin(
    populated_claim_details,
    mock_provider,
):
    client, ids = populated_claim_details

    response = client.post(
        f"/api/ai/claims/{ids['primary']}/summary",
        headers={"Origin": "https://untrusted.example"},
    )

    assert response.status_code == 403
    mock_provider.assert_not_called()


def test_claim_ai_success(
    populated_claim_details,
    mock_provider,
):
    client, ids = populated_claim_details

    response = client.post(
        f"/api/ai/claims/{ids['primary']}/summary",
        headers=HEADERS,
    )

    assert response.status_code == 200

    body = response.json()

    assert body["task"] == "claim_summary"
    assert body["advisory_only"] is True
    assert body["model"] == "synthetic-test-model"
    assert body["content"] == "Synthetic advisory analysis."

    mock_provider.assert_called_once()


def test_claim_ai_financial_accuracy(
    populated_claim_details,
    mock_provider,
):
    client, ids = populated_claim_details

    response = client.post(
        f"/api/ai/claims/{ids['primary']}/summary",
        headers=HEADERS,
    )

    assert response.status_code == 200

    context = mock_provider.call_args.kwargs["context"]

    assert context["financial"]["expected"] == "1000.00"
    assert context["financial"]["actual_recovered"] == "350.00"
    assert context["financial"]["outstanding"] == "650.00"
    assert context["financial"]["payment_count"] == 2


def test_claim_ai_uses_corrected_communication(
    populated_claim_details,
    mock_provider,
):
    client, ids = populated_claim_details

    response = client.post(
        f"/api/ai/claims/{ids['primary']}/summary",
        headers=HEADERS,
    )

    assert response.status_code == 200

    context = mock_provider.call_args.kwargs["context"]

    assert any(
        item.get("note") == "Payment remains unconfirmed."
        and item["corrected"]
        for item in context["recent_communications"]
    )


def test_missing_claim_returns_404(
    populated_claim_details,
    mock_provider,
):
    client, _ = populated_claim_details

    response = client.post(
        "/api/ai/claims/999999/summary",
        headers=HEADERS,
    )

    assert response.status_code == 404
    mock_provider.assert_not_called()


def test_dashboard_ai_success(
    populated_claim_details,
    mock_provider,
):
    client, _ = populated_claim_details

    response = client.post(
        "/api/ai/dashboard/narrative",
        headers=HEADERS,
        json={},
    )

    assert response.status_code == 200

    body = response.json()

    assert body["task"] == "dashboard_narrative"
    assert body["advisory_only"] is True

    context = mock_provider.call_args.kwargs["context"]

    assert context["claim_count"] == 5


def test_dashboard_ai_invalid_date_range(
    populated_claim_details,
    mock_provider,
):
    client, _ = populated_claim_details

    response = client.post(
        "/api/ai/dashboard/narrative",
        headers=HEADERS,
        json={
            "start_date": "2026-12-01",
            "end_date": "2026-01-01",
        },
    )

    assert response.status_code == 422
    mock_provider.assert_not_called()


@pytest.mark.parametrize(
    ("error", "expected_status"),
    [
        (LLMUnavailableError("Private provider error"), 503),
        (LLMResponseError("Private response error"), 502),
        (AIBusyError("Private concurrency error"), 429),
    ],
)
def test_ai_provider_errors_are_sanitized(
    populated_claim_details,
    mock_provider,
    error,
    expected_status,
):
    client, ids = populated_claim_details

    mock_provider.side_effect = error

    response = client.post(
        f"/api/ai/claims/{ids['primary']}/summary",
        headers=HEADERS,
    )

    assert response.status_code == expected_status
    assert "Private" not in response.text


def test_ai_rate_limit(
    populated_claim_details,
    mock_provider,
):
    client, ids = populated_claim_details

    endpoint = f"/api/ai/claims/{ids['primary']}/summary"

    for _ in range(5):
        response = client.post(
            endpoint,
            headers=HEADERS,
        )
        assert response.status_code == 200

    response = client.post(
        endpoint,
        headers=HEADERS,
    )

    assert response.status_code == 429
    assert mock_provider.call_count == 5


def test_ai_does_not_modify_claim(
    populated_claim_details,
    mock_provider,
):
    client, ids = populated_claim_details

    claim_id = ids["primary"]

    before = client.get(
        f"/api/claims/{claim_id}"
    ).json()

    response = client.post(
        f"/api/ai/claims/{claim_id}/summary",
        headers=HEADERS,
    )

    assert response.status_code == 200

    after = client.get(
        f"/api/claims/{claim_id}"
    ).json()

    assert before == after
