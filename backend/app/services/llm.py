"""Bounded OpenAI-compatible language model integration."""

import json
import os

from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[3]


class LLMUnavailableError(RuntimeError):
    """Provider unavailable or incorrectly configured."""


class LLMResponseError(RuntimeError):
    """Provider returned an unusable response."""


@dataclass(frozen=True)
class LLMSettings:
    base_url: str
    model: str
    api_key: str = field(repr=False)
    timeout_seconds: float = 60.0


def get_llm_settings() -> LLMSettings:
    load_dotenv(
        PROJECT_ROOT / ".env",
        override=False,
    )

    base_url = os.getenv(
        "LLM_BASE_URL",
        "http://localhost:11434/v1",
    ).strip().rstrip("/")

    model = os.getenv(
        "LLM_MODEL",
        "llama3.1",
    ).strip()

    api_key = os.getenv(
        "LLM_API_KEY",
        "not-needed-for-local",
    ).strip()

    try:
        parsed = urlsplit(base_url)
    except ValueError:
        raise LLMUnavailableError(
            "Invalid AI provider configuration"
        ) from None

    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or not model
    ):
        raise LLMUnavailableError(
            "Invalid AI provider configuration"
        )

    if (
        parsed.scheme == "http"
        and parsed.hostname not in {
            "localhost",
            "127.0.0.1",
            "::1",
        }
    ):
        raise LLMUnavailableError(
            "Remote AI providers require HTTPS"
        )

    return LLMSettings(
        base_url=base_url,
        model=model,
        api_key=api_key,
    )


def generate_completion(
    *,
    system_prompt: str,
    context: dict,
    settings: LLMSettings | None = None,
    transport: httpx.BaseTransport | None = None,
) -> str:
    config = settings or get_llm_settings()

    serialized_context = json.dumps(
        context,
        ensure_ascii=False,
        allow_nan=False,
    )

    if len(serialized_context) > 24000:
        raise LLMResponseError(
            "AI context exceeds the supported limit"
        )

    payload = {
        "model": config.model,
        "messages": [
            {
                "role": "system",
                "content": system_prompt,
            },
            {
                "role": "user",
                "content": serialized_context,
            },
        ],
        "temperature": 0.2,
        "max_tokens": 700,
        "stream": False,
    }

    try:
        with httpx.Client(
            timeout=httpx.Timeout(
                config.timeout_seconds,
                connect=5.0,
            ),
            follow_redirects=False,
            trust_env=False,
            transport=transport,
        ) as client:
            response = client.post(
                f"{config.base_url}/chat/completions",
                json=payload,
                headers={
                    "Authorization": (
                        f"Bearer {config.api_key}"
                    ),
                    "Accept": "application/json",
                },
            )

            response.raise_for_status()

    except httpx.HTTPError:
        raise LLMUnavailableError(
            "AI provider is currently unavailable"
        ) from None

    try:
        body = response.json()
        choice = body["choices"][0]
        content = choice["message"]["content"]

        if choice.get("finish_reason") == "length":
            raise ValueError("Truncated completion")

        if not isinstance(content, str):
            raise ValueError("Invalid content")

        content = content.strip()

        if not content or len(content) > 12000:
            raise ValueError("Invalid content length")

    except (
        ValueError,
        KeyError,
        IndexError,
        TypeError,
    ):
        raise LLMResponseError(
            "AI provider returned an invalid response"
        ) from None

    return content
