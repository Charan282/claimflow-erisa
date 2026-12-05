"""Reusable authentication dependencies for protected APIs."""

from typing import Annotated

from fastapi import Depends, HTTPException, Request

from sqlalchemy.orm import Session

from app.api.session_cookies import get_session_cookie

from app.db.session import get_db

from app.services.authentication import (
    AuthenticatedSession,
    InvalidSessionError,
    authenticate_session,
)


def require_authenticated_session(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> AuthenticatedSession:
    """Require a valid session belonging to an active analyst."""

    token = get_session_cookie(request)

    try:
        return authenticate_session(
            db,
            token=token,
        )

    except InvalidSessionError:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired session",
            headers={
                "Cache-Control": "no-store",
                "Pragma": "no-cache",
            },
        ) from None


CurrentSession = Annotated[
    AuthenticatedSession,
    Depends(require_authenticated_session),
]
