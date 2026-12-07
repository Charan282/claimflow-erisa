"""Hosted AI provider configuration and compatibility tests."""

import json

import httpx
import pytest

from app.services.llm import (
    LLMSettings,
    LLMUnavailableError,
    LLMResponseError,
    generate_completion,
    get_llm_settings,
)


@pytest.fixture
def hosted_environment(monkeypatch):
    values = {
        "CLAIMFLOW_DEMO_MODE": "true",
        "CLAIMFLOW_DEMO_AI_ENABLED": "true",
        "LLM_BASE_URL": "https://api.groq.com/openai/v1",
        "LLM_MODEL": "openai/gpt-oss-20b",
        "LLM_API_KEY": "gsk_" + "x" * 52,
    }

    for name, value in values.items():
        monkeypatch.setenv(name, value)


def test_hosted_configuration(hosted_environment):
    settings = get_llm_settings()

    assert settings.hosted_demo is True
    assert settings.model == "openai/gpt-oss-20b"
    assert settings.timeout_seconds == 30
    assert settings.max_completion_tokens == 1800


def test_key_not_in_settings_repr(hosted_environment):
    settings = get_llm_settings()

    assert settings.api_key not in repr(settings)


@pytest.mark.parametrize(
    "name,value",
    [
        ("CLAIMFLOW_DEMO_AI_ENABLED", "false"),
        ("LLM_BASE_URL", "https://example.com/v1"),
        ("LLM_BASE_URL", "http://localhost:11434/v1"),
        ("LLM_BASE_URL", "http://api.groq.com/openai/v1"),
        ("LLM_MODEL", "unapproved-model"),
        ("LLM_API_KEY", ""),
        ("LLM_API_KEY", "not-needed-for-local"),
        ("LLM_API_KEY", "gsk_short"),
    ],
)
def test_invalid_hosted_configuration(
    hosted_environment,
    monkeypatch,
    name,
    value,
):
    monkeypatch.setenv(name, value)

    with pytest.raises(LLMUnavailableError):
        get_llm_settings()


def test_local_configuration_preserved(monkeypatch):
    monkeypatch.setenv("CLAIMFLOW_DEMO_MODE", "false")
    monkeypatch.setenv(
        "LLM_BASE_URL",
        "http://localhost:11434/v1",
    )
    monkeypatch.setenv("LLM_MODEL", "llama3.1")
    monkeypatch.setenv(
        "LLM_API_KEY",
        "not-needed-for-local",
    )

    settings = get_llm_settings()

    assert settings.hosted_demo is False
    assert settings.model == "llama3.1"
    assert settings.timeout_seconds == 60
    assert settings.max_completion_tokens == 700


def test_hosted_request_payload(hosted_environment):
    settings = get_llm_settings()

    def handler(request):
        payload = json.loads(request.content)

        assert str(request.url) == (
            "https://api.groq.com/openai/v1/chat/completions"
        )
        assert payload["model"] == "openai/gpt-oss-20b"
        assert payload["max_completion_tokens"] == 1800
        assert "max_tokens" not in payload
        assert payload["stream"] is False

        assert request.headers["Authorization"] == (
            f"Bearer {settings.api_key}"
        )

        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": "Synthetic analysis"
                        },
                        "finish_reason": "stop",
                    }
                ]
            },
        )

    result = generate_completion(
        system_prompt="Synthetic test",
        context={"actual_recovery": "2500.00"},
        settings=settings,
        transport=httpx.MockTransport(handler),
    )

    assert result == "Synthetic analysis"


def test_local_request_payload():
    settings = LLMSettings(
        base_url="http://localhost:11434/v1",
        model="llama3.1",
        api_key="not-needed-for-local",
    )

    def handler(request):
        payload = json.loads(request.content)

        assert payload["max_tokens"] == 700
        assert "max_completion_tokens" not in payload

        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {"content": "Local analysis"},
                        "finish_reason": "stop",
                    }
                ]
            },
        )

    assert generate_completion(
        system_prompt="Test",
        context={},
        settings=settings,
        transport=httpx.MockTransport(handler),
    ) == "Local analysis"


@pytest.mark.parametrize("status", [401, 429, 500, 503])
def test_hosted_provider_errors(
    hosted_environment,
    status,
):
    settings = get_llm_settings()

    def handler(request):
        return httpx.Response(
            status,
            json={"error": "Provider failure"},
        )

    with pytest.raises(LLMUnavailableError):
        generate_completion(
            system_prompt="Test",
            context={},
            settings=settings,
            transport=httpx.MockTransport(handler),
        )


@pytest.mark.parametrize(
    "body",
    [
        {"choices": []},
        {"choices": [None]},
        {"choices": [{"message": {"content": ""}}]},
        {
            "choices": [
                {
                    "message": {"content": "Incomplete"},
                    "finish_reason": "length",
                }
            ]
        },
    ],
)
def test_hosted_invalid_responses(
    hosted_environment,
    body,
):
    settings = get_llm_settings()

    def handler(request):
        return httpx.Response(200, json=body)

    with pytest.raises(LLMResponseError):
        generate_completion(
            system_prompt="Test",
            context={},
            settings=settings,
            transport=httpx.MockTransport(handler),
        )


def test_hosted_oversized_input_blocked(
    hosted_environment,
):
    def handler(request):
        pytest.fail("Oversized input reached provider")

    with pytest.raises(LLMResponseError):
        generate_completion(
            system_prompt="x" * 4001,
            context={},
            settings=get_llm_settings(),
            transport=httpx.MockTransport(handler),
        )


def test_hosted_multibyte_input_blocked(
    hosted_environment,
):
    def handler(request):
        pytest.fail("Oversized input reached provider")

    with pytest.raises(LLMResponseError):
        generate_completion(
            system_prompt="€" * 1500,
            context={},
            settings=get_llm_settings(),
            transport=httpx.MockTransport(handler),
        )


def test_hosted_oversized_response_rejected(
    hosted_environment,
):
    def handler(request):
        return httpx.Response(
            200,
            content=b"x" * 65537,
        )

    with pytest.raises(LLMResponseError):
        generate_completion(
            system_prompt="Test",
            context={},
            settings=get_llm_settings(),
            transport=httpx.MockTransport(handler),
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("base_url", "https://unapproved.example/v1"),
        ("model", "unapproved-model"),
        ("api_key", "invalid"),
        ("hosted_demo", False),
        ("timeout_seconds", 600),
        ("max_completion_tokens", 100000),
    ],
)
def test_explicit_settings_cannot_bypass_policy(
    hosted_environment,
    field,
    value,
):
    from dataclasses import replace

    settings = replace(
        get_llm_settings(),
        **{field: value},
    )

    def handler(request):
        pytest.fail("Invalid settings reached provider")

    with pytest.raises(LLMUnavailableError):
        generate_completion(
            system_prompt="Test",
            context={},
            settings=settings,
            transport=httpx.MockTransport(handler),
        )


@pytest.mark.parametrize(
    "finish_reason",
    [None, "length", "tool_calls", "content_filter"],
)
def test_hosted_requires_normal_completion(
    hosted_environment,
    finish_reason,
):
    def handler(request):
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": "Incomplete analysis"
                        },
                        "finish_reason": finish_reason,
                    }
                ]
            },
        )

    with pytest.raises(LLMResponseError):
        generate_completion(
            system_prompt="Test",
            context={},
            settings=get_llm_settings(),
            transport=httpx.MockTransport(handler),
        )


def test_hosted_reasoning_not_returned(
    hosted_environment,
):
    def handler(request):
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": "Final analysis",
                            "reasoning": "Internal reasoning",
                        },
                        "finish_reason": "stop",
                    }
                ]
            },
        )

    result = generate_completion(
        system_prompt="Test",
        context={},
        settings=get_llm_settings(),
        transport=httpx.MockTransport(handler),
    )

    assert result == "Final analysis"


@pytest.mark.parametrize(
    "header,expected",
    [
        (None, 60),
        ("30", 30),
        ("120", 120),
        ("0", 1),
        ("-10", 60),
        ("invalid", 60),
        ("999999", 86400),
        ("999999999999", 60),
        ("1.5", 60),
        ("", 60),
    ],
)
def test_provider_retry_after_validation(
    header,
    expected,
):
    from app.services.llm import provider_retry_after

    assert provider_retry_after(header) == expected


def test_hosted_provider_rate_limit(
    hosted_environment,
):
    from app.services.llm import LLMRateLimitError

    def handler(request):
        return httpx.Response(
            429,
            headers={"Retry-After": "45"},
            json={
                "error": "PRIVATE_PROVIDER_ERROR"
            },
        )

    with pytest.raises(LLMRateLimitError) as caught:
        generate_completion(
            system_prompt="Test",
            context={},
            settings=get_llm_settings(),
            transport=httpx.MockTransport(handler),
        )

    assert caught.value.retry_after == 45
    assert "PRIVATE_PROVIDER_ERROR" not in str(
        caught.value
    )


def test_provider_rate_limit_api_mapping():
    from app.api.routes.ai import provider_error
    from app.services.llm import LLMRateLimitError

    response = provider_error(
        LLMRateLimitError(45)
    )

    assert response.status_code == 429
    assert response.headers["Retry-After"] == "45"


def test_hosted_provider_rate_limit_no_retry(
    hosted_environment,
):
    from app.services.llm import LLMRateLimitError

    calls = []

    def handler(request):
        calls.append(request)

        return httpx.Response(
            429,
            json={"error": "Rate limited"},
        )

    with pytest.raises(LLMRateLimitError):
        generate_completion(
            system_prompt="Test",
            context={},
            settings=get_llm_settings(),
            transport=httpx.MockTransport(handler),
        )

    assert len(calls) == 1
