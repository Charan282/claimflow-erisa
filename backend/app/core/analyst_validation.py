"""Input validation for analyst account creation."""

from email_validator import (
    EmailNotValidError,
    validate_email,
)

from app.core.security import validate_password


MAX_EMAIL_LENGTH = 254
MAX_FULL_NAME_LENGTH = 150


def normalize_email(email: str) -> str:
    """Validate and normalize an analyst email address."""

    if not isinstance(email, str):
        raise TypeError("Email must be a string")

    email = email.strip().lower()

    if not email:
        raise ValueError("Email is required")

    if len(email) > MAX_EMAIL_LENGTH:
        raise ValueError(
            "Email must not exceed 254 characters"
        )

    try:
        result = validate_email(
            email,
            check_deliverability=False,
            allow_smtputf8=False,
        )
    except EmailNotValidError as exc:
        raise ValueError(
            "Invalid email address"
        ) from exc

    normalized = result.normalized.lower()

    if len(normalized) > MAX_EMAIL_LENGTH:
        raise ValueError(
            "Email must not exceed 254 characters"
        )

    return normalized


def normalize_full_name(full_name: str) -> str:
    """Validate and normalize an analyst's full name."""

    if not isinstance(full_name, str):
        raise TypeError(
            "Full name must be a string"
        )

    full_name = full_name.strip()

    if not full_name:
        raise ValueError("Full name is required")

    if len(full_name) > MAX_FULL_NAME_LENGTH:
        raise ValueError(
            "Full name must not exceed 150 characters"
        )

    if any(
        ord(character) < 32 or ord(character) == 127
        for character in full_name
    ):
        raise ValueError(
            "Full name contains invalid control characters"
        )

    return full_name


def validate_password_confirmation(
    password: str,
    confirmation: str,
) -> None:
    """Validate a new password and its confirmation."""

    validate_password(password)

    if not isinstance(confirmation, str):
        raise TypeError(
            "Password confirmation must be a string"
        )

    if password != confirmation:
        raise ValueError("Passwords do not match")
