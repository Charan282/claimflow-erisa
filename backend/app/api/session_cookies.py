"""HTTP cookie management for authentication sessions."""

from datetime import datetime
from math import floor

from fastapi import Request, Response

from app.core.config import settings

from app.core.session_tokens import (
    is_valid_session_token,
)

from app.db.types import utc_now


SESSION_COOKIE_PATH = "/api"
SESSION_COOKIE_SAMESITE = "lax"


def set_session_cookie(
    response: Response,
    *,
    token: str,
    expires_at: datetime,
) -> None:
    """Attach a session token using a protected cookie."""

    if not is_valid_session_token(token):
        raise ValueError(
            "Invalid session token format"
        )

    if (
        expires_at.tzinfo is None
        or expires_at.utcoffset() is None
    ):
        raise ValueError(
            "Timezone-aware expiration required"
        )

    remaining_seconds = floor(
        (expires_at - utc_now()).total_seconds()
    )

    if remaining_seconds <= 0:
        raise ValueError(
            "Session expiration must be in the future"
        )

    max_age = min(
        remaining_seconds,
        settings.auth_session_ttl_seconds,
    )

    response.set_cookie(
        key=settings.auth_cookie_name,
        value=token,
        max_age=max_age,
        path=SESSION_COOKIE_PATH,
        secure=settings.auth_cookie_secure,
        httponly=True,
        samesite=SESSION_COOKIE_SAMESITE,
    )


def get_session_cookie(
    request: Request,
) -> str | None:
    """Read a session token from the incoming request."""

    return request.cookies.get(
        settings.auth_cookie_name
    )


def clear_session_cookie(
    response: Response,
) -> None:
    """Instruct the browser to remove its session cookie."""

    response.delete_cookie(
        key=settings.auth_cookie_name,
        path=SESSION_COOKIE_PATH,
        secure=settings.auth_cookie_secure,
        httponly=True,
        samesite=SESSION_COOKIE_SAMESITE,
    )


def prevent_auth_response_caching(
    response: Response,
) -> None:
    """Prevent caching of authentication responses."""

    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
