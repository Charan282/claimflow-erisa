"""Origin verification for state-changing API requests."""

from fastapi import HTTPException, Request

from app.core.config import settings


def require_trusted_origin(
    request: Request,
) -> None:
    """Reject requests from missing or untrusted origins."""

    origin = request.headers.get("origin")

    if origin != settings.auth_allowed_origin:
        raise HTTPException(
            status_code=403,
            detail="Request origin not allowed",
            headers={
                "Cache-Control": "no-store",
                "Pragma": "no-cache",
            },
        )
