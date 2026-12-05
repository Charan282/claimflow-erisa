"""Safe HTTP error responses."""

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


async def sanitized_validation_error_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    """Return validation errors without submitted input."""

    return JSONResponse(
        status_code=422,
        content={
            "detail": "Invalid request data",
        },
        headers={
            "Cache-Control": "no-store",
            "Pragma": "no-cache",
        },
    )
