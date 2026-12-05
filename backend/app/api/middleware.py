"""Baseline HTTP security headers for ClaimFlow."""

from fastapi import Request, Response


async def security_headers_middleware(
    request: Request,
    call_next,
) -> Response:
    """Apply baseline security headers to HTTP responses."""

    response = await call_next(request)

    response.headers["X-Content-Type-Options"] = (
        "nosniff"
    )

    response.headers["X-Frame-Options"] = "DENY"

    response.headers["Referrer-Policy"] = (
        "no-referrer"
    )

    response.headers["Permissions-Policy"] = (
        "camera=(), microphone=(), geolocation=()"
    )

    if (
        request.url.path == "/api"
        or request.url.path.startswith("/api/")
    ):
        response.headers["Cache-Control"] = "no-store"

    return response
