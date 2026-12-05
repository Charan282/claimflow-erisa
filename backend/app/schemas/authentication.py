"""Request and response schemas for authentication."""

from datetime import datetime

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
)

from app.core.analyst_validation import (
    MAX_EMAIL_LENGTH,
)

from app.core.security import (
    MAX_PASSWORD_LENGTH,
)


class LoginRequest(BaseModel):
    """Credentials submitted by an analyst."""

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        hide_input_in_errors=True,
    )

    email: str = Field(
        min_length=1,
        max_length=MAX_EMAIL_LENGTH,
    )

    password: SecretStr = Field(
        min_length=1,
        max_length=MAX_PASSWORD_LENGTH,
    )


class AnalystResponse(BaseModel):
    """Public authentication identity."""

    model_config = ConfigDict(
        from_attributes=True,
        extra="forbid",
    )

    id: int
    email: str
    full_name: str
    is_active: bool


class AuthenticationResponse(BaseModel):
    """Safe response for login and session restoration."""

    model_config = ConfigDict(
        extra="forbid",
    )

    analyst: AnalystResponse
    expires_at: datetime
