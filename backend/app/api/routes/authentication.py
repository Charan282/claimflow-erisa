"""HTTP endpoints for analyst authentication."""

from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    Response,
)

from sqlalchemy.orm import Session

from app.api.dependencies import CurrentSession
from app.api.origin import require_trusted_origin
from app.api.rate_limit import enforce_login_rate_limit

from app.api.session_cookies import (
    set_session_cookie,
    get_session_cookie,
    clear_session_cookie,
    prevent_auth_response_caching,
)

from app.db.session import get_db

from app.schemas.authentication import (
    LoginRequest,
    AnalystResponse,
    AuthenticationResponse,
)

from app.services.authentication import (
    InvalidCredentialsError,
    logout,
    login,
)


router = APIRouter(
    prefix="/api/auth",
    tags=["Authentication"],
)


@router.post(
    "/login",
    response_model=AuthenticationResponse,
    dependencies=[
        Depends(require_trusted_origin),
        Depends(enforce_login_rate_limit),
    ],
)
def login_endpoint(
    credentials: LoginRequest,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> AuthenticationResponse:
    """Authenticate an analyst and establish a session."""

    try:
        result = login(
            db,
            email=credentials.email,
            password=(
                credentials.password.get_secret_value()
            ),
        )

    except InvalidCredentialsError:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password",
            headers={
                "Cache-Control": "no-store",
                "Pragma": "no-cache",
            },
        ) from None

    payload = AuthenticationResponse(
        analyst=AnalystResponse.model_validate(
            result.analyst
        ),
        expires_at=result.session.expires_at,
    )

    set_session_cookie(
        response,
        token=result.session.token,
        expires_at=result.session.expires_at,
    )

    prevent_auth_response_caching(response)

    return payload



@router.get(
    "/me",
    response_model=AuthenticationResponse,
)
def current_user_endpoint(
    response: Response,
    session: CurrentSession,
) -> AuthenticationResponse:
    """Return the identity associated with a valid session."""

    prevent_auth_response_caching(response)

    return AuthenticationResponse(
        analyst=AnalystResponse.model_validate(
            session.analyst
        ),
        expires_at=session.expires_at,
    )



@router.post(
    "/logout",
    status_code=204,
    response_class=Response,
    dependencies=[
        Depends(require_trusted_origin),
    ],
)
def logout_endpoint(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    """Revoke the current session and remove its cookie."""

    token = get_session_cookie(request)

    logout(
        db,
        token=token,
    )

    response = Response(status_code=204)

    clear_session_cookie(response)

    prevent_auth_response_caching(response)

    return response
