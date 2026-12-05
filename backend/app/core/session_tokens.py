"""Secure authentication session token utilities."""

import hashlib
import re
import secrets


SESSION_TOKEN_BYTES = 32
SESSION_TOKEN_LENGTH = 43
SESSION_TOKEN_HASH_LENGTH = 64


_TOKEN_PATTERN = re.compile(
    r"[A-Za-z0-9_-]{43}"
)


def generate_session_token() -> str:
    """Generate a cryptographically secure session token."""

    return secrets.token_urlsafe(
        SESSION_TOKEN_BYTES
    )


def is_valid_session_token(token: str) -> bool:
    """Check whether a token has the expected format."""

    if not isinstance(token, str):
        return False

    if len(token) != SESSION_TOKEN_LENGTH:
        return False

    return _TOKEN_PATTERN.fullmatch(token) is not None


def hash_session_token(token: str) -> str:
    """Return the SHA-256 digest of a valid session token."""

    if not is_valid_session_token(token):
        raise ValueError(
            "Invalid session token format"
        )

    return hashlib.sha256(
        token.encode("ascii")
    ).hexdigest()
