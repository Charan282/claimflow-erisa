"""End-to-end hosted AI tests without external inference."""

import json

import httpx
import pytest

from app.api.routes.ai import AIRateLimiter
from app.services.hosted_ai_quota import HostedAIQuota
from app.services.llm import generate_completion

from test_authentication_api import (
    api_environment,
    populated_claim_details,
    HEADERS,
)


@pytest.fixture
def hosted_provider(monkeypatch):
    values = {
        "CLAIMFLOW_DEMO_MODE": "true",
        "CLAIMFLOW_DEMO_AI_ENABLED": "true",
        "LLM_BASE_URL": "https://api.groq.com/openai/v1",
        "LLM_MODEL": "openai/gpt-oss-20b",
        "LLM_API_KEY": "gsk_" + "x" * 52,
    }

    for name, value in values.items():
        monkeypatch.setenv(name, value)

    monkeypatch.setattr(
        "app.api.routes.ai.ai_rate_limiter",
        AIRateLimiter(),
    )

    monkeypatch.setattr(
        "app.services.ai.hosted_ai_quota",
        HostedAIQuota(clock=lambda: 100.0),
    )

    requests = []

    def handler(request):
        assert str(request.url) == (
            "https://api.groq.com/openai/v1/chat/completions"
        )

        payload = json.loads(request.content)

        requests.append(payload)

        assert payload["model"] == "openai/gpt-oss-20b"
        assert payload["max_completion_tokens"] == 1800
        assert payload["stream"] is False

        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": "Synthetic hosted analysis."
                        },
                        "finish_reason": "stop",
                    }
                ]
            },
        )

    def mocked_completion(**kwargs):
        return generate_completion(
            **kwargs,
            transport=httpx.MockTransport(handler),
        )

    monkeypatch.setattr(
        "app.services.ai.generate_completion",
        mocked_completion,
    )

    return requests


def outbound_context(requests):
    return json.loads(
        requests[-1]["messages"][1]["content"]
    )


def test_hosted_claim_summary(
    populated_claim_details,
    hosted_provider,
):
    client, ids = populated_claim_details

    response = client.post(
        f"/api/ai/claims/{ids['primary']}/summary",
        headers=HEADERS,
    )

    assert response.status_code == 200, response.text

    assert response.json()["task"] == "claim_summary"
    assert response.json()["advisory_only"] is True
    assert len(hosted_provider) == 1

    context = outbound_context(hosted_provider)

    assert context["synthetic_demonstration"] is True

    financial = context["financial"]

    assert financial["expected"] == "1000.00"
    assert financial["actual_recovered"] == "350.00"
    assert financial["outstanding"] == "650.00"
    assert financial["payment_count"] == 2


def test_hosted_claim_privacy(
    populated_claim_details,
    hosted_provider,
):
    client, ids = populated_claim_details

    response = client.post(
        f"/api/ai/claims/{ids['primary']}/summary",
        headers=HEADERS,
    )

    assert response.status_code == 200

    context = outbound_context(hosted_provider)

    forbidden = {
        "patient_ref",
        "patient_name",
        "claim_number",
        "hospital_name",
        "payer_name",
        "denial_reason",
        "warnings",
        "recent_communications",
        "recent_validated_payments",
        "source_status",
    }

    assert forbidden.isdisjoint(context)
    assert context["communication_notes_included"] is False

    serialized = json.dumps(hosted_provider)

    assert "Payment remains unconfirmed." not in serialized
    assert "gsk_" + "x" * 52 not in serialized


def test_hosted_dashboard_narrative(
    populated_claim_details,
    hosted_provider,
):
    client, _ = populated_claim_details

    response = client.post(
        "/api/ai/dashboard/narrative",
        headers=HEADERS,
        json={},
    )

    assert response.status_code == 200, response.text

    context = outbound_context(hosted_provider)

    assert context["synthetic_demonstration"] is True
    assert context["claim_count"] == 5
    assert "verified_monthly_trends" in context
    assert "hospital_groups" not in context
    assert "payer_groups" not in context
    assert "lifetime_financial" in context


@pytest.mark.parametrize(
    "task",
    ["claim", "dashboard"],
)
def test_hosted_disabled(
    populated_claim_details,
    hosted_provider,
    monkeypatch,
    task,
):
    monkeypatch.setenv(
        "CLAIMFLOW_DEMO_AI_ENABLED",
        "false",
    )

    client, ids = populated_claim_details

    if task == "claim":
        response = client.post(
            f"/api/ai/claims/{ids['primary']}/summary",
            headers=HEADERS,
        )
    else:
        response = client.post(
            "/api/ai/dashboard/narrative",
            headers=HEADERS,
            json={},
        )

    assert response.status_code == 503
    assert hosted_provider == []


def test_hosted_quota_shared_across_endpoints(
    populated_claim_details,
    hosted_provider,
):
    client, ids = populated_claim_details

    endpoint = f"/api/ai/claims/{ids['primary']}/summary"

    first = client.post(
        endpoint,
        headers=HEADERS,
    )

    second = client.post(
        "/api/ai/dashboard/narrative",
        headers=HEADERS,
        json={},
    )

    third = client.post(
        endpoint,
        headers=HEADERS,
    )

    assert first.status_code == 200
    assert second.status_code == 200
    assert third.status_code == 429

    assert third.headers["Retry-After"] == "60"
    assert len(hosted_provider) == 2


def test_hosted_requires_authentication(
    api_environment,
    hosted_provider,
):
    client, _, _ = api_environment

    response = client.post(
        "/api/ai/claims/1/summary",
        headers=HEADERS,
    )

    assert response.status_code == 401
    assert hosted_provider == []


def test_hosted_rejects_untrusted_origin(
    populated_claim_details,
    hosted_provider,
):
    client, ids = populated_claim_details

    response = client.post(
        f"/api/ai/claims/{ids['primary']}/summary",
        headers={"Origin": "https://untrusted.example"},
    )

    assert response.status_code == 403
    assert hosted_provider == []


def test_hosted_invalid_provider_blocked(
    populated_claim_details,
    hosted_provider,
    monkeypatch,
):
    monkeypatch.setenv(
        "LLM_BASE_URL",
        "https://unapproved.example/v1",
    )

    client, ids = populated_claim_details

    response = client.post(
        f"/api/ai/claims/{ids['primary']}/summary",
        headers=HEADERS,
    )

    assert response.status_code == 503
    assert hosted_provider == []


def test_hosted_does_not_modify_claim(
    populated_claim_details,
    hosted_provider,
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
