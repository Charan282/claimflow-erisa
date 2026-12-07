"""Bounded OpenAI-compatible language model integration."""

import json
import os

from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from dotenv import load_dotenv

from app.core.demo_policy import (
    demo_mode_enabled,
    demo_ai_enabled,
)


PROJECT_ROOT = Path(__file__).resolve().parents[3]

HOSTED_INPUT_MAX_BYTES = 4000
HOSTED_RESPONSE_MAX_BYTES = 65536
HOSTED_COMPLETION_MAX_TOKENS = 1800



class LLMUnavailableError(RuntimeError):
    """Provider unavailable or incorrectly configured."""


class LLMRateLimitError(LLMUnavailableError):
    """Provider rate limit reached."""

    def __init__(self, retry_after: int = 60):
        super().__init__("AI provider rate limit reached")
        self.retry_after = retry_after


def provider_retry_after(value: str | None) -> int:
    """Return a bounded, safe retry interval."""

    if (
        value
        and len(value) <= 6
        and value.isascii()
        and value.isdigit()
    ):
        return max(1, min(int(value), 86400))

    return 60


class LLMResponseError(RuntimeError):
    """Provider returned an unusable response."""


@dataclass(frozen=True)
class LLMSettings:
    base_url: str
    model: str
    api_key: str = field(repr=False)
    timeout_seconds: float = 60.0
    max_completion_tokens: int = 700
    hosted_demo: bool = False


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

    if demo_mode_enabled():
        if not demo_ai_enabled():
            raise LLMUnavailableError(
                "Hosted AI is disabled"
            )

        if (
            base_url != "https://api.groq.com/openai/v1"
            or model != "openai/gpt-oss-20b"
            or not api_key.startswith("gsk_")
            or len(api_key) < 20
        ):
            raise LLMUnavailableError(
                "Invalid hosted AI provider configuration"
            )

        return LLMSettings(
            base_url=base_url,
            model=model,
            api_key=api_key,
            timeout_seconds=30.0,
            max_completion_tokens=1800,
            hosted_demo=True,
        )

    return LLMSettings(
        base_url=base_url,
        model=model,
        api_key=api_key,
    )



def validate_hosted_settings(config: LLMSettings) -> None:
    """Revalidate hosted policy at the transmission boundary."""

    if not demo_mode_enabled() and not config.hosted_demo:
        return

    if (
        not demo_mode_enabled()
        or not demo_ai_enabled()
        or not config.hosted_demo
        or config.base_url != "https://api.groq.com/openai/v1"
        or config.model != "openai/gpt-oss-20b"
        or not config.api_key.startswith("gsk_")
        or len(config.api_key) < 20
        or config.timeout_seconds != 30.0
        or config.max_completion_tokens
        != HOSTED_COMPLETION_MAX_TOKENS
    ):
        raise LLMUnavailableError(
            "Invalid hosted AI provider configuration"
        )


def read_hosted_response(response: httpx.Response) -> bytes:
    """Bound the decoded response body before JSON parsing."""

    body = bytearray()

    for chunk in response.iter_bytes(chunk_size=8192):
        if len(body) + len(chunk) > HOSTED_RESPONSE_MAX_BYTES:
            raise LLMResponseError(
                "AI provider response exceeds the supported limit"
            )

        body.extend(chunk)

    return bytes(body)


def generate_completion(
    *,
    system_prompt: str,
    context: dict,
    settings: LLMSettings | None = None,
    transport: httpx.BaseTransport | None = None,
) -> str:
    config = settings or get_llm_settings()

    validate_hosted_settings(config)

    serialized_context = json.dumps(
        context,
        ensure_ascii=config.hosted_demo,
        allow_nan=False,
        separators=(",", ":") if config.hosted_demo else None,
    )

    if config.hosted_demo:
        input_bytes = (
            len(system_prompt.encode("utf-8"))
            + len(serialized_context.encode("utf-8"))
        )

        if input_bytes > HOSTED_INPUT_MAX_BYTES:
            raise LLMResponseError(
                "Hosted AI input exceeds the supported limit"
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
        (
            "max_completion_tokens"
            if config.hosted_demo
            else "max_tokens"
        ): config.max_completion_tokens,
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
            headers = {
                "Authorization": f"Bearer {config.api_key}",
                "Accept": "application/json",
            }

            if config.hosted_demo:
                with client.stream(
                    "POST",
                    f"{config.base_url}/chat/completions",
                    json=payload,
                    headers=headers,
                ) as response:
                    response.raise_for_status()
                    response_body = read_hosted_response(
                        response
                    )
            else:
                response = client.post(
                    f"{config.base_url}/chat/completions",
                    json=payload,
                    headers=headers,
                )
                response.raise_for_status()
                response_body = response.content

    except httpx.HTTPStatusError as exc:
        if (
            config.hosted_demo
            and exc.response.status_code == 429
        ):
            raise LLMRateLimitError(
                provider_retry_after(
                    exc.response.headers.get("Retry-After")
                )
            ) from None

        raise LLMUnavailableError(
            "AI provider is currently unavailable"
        ) from None

    except httpx.HTTPError:
        raise LLMUnavailableError(
            "AI provider is currently unavailable"
        ) from None

    try:
        body = json.loads(response_body)
        choice = body["choices"][0]
        content = choice["message"]["content"]

        if choice.get("finish_reason") == "length":
            raise ValueError("Truncated completion")

        if (
            config.hosted_demo
            and choice.get("finish_reason") != "stop"
        ):
            raise ValueError("Incomplete hosted completion")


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
        AttributeError,
    ):
        raise LLMResponseError(
            "AI provider returned an invalid response"
        ) from None

    return content
