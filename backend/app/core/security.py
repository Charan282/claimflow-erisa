"""Password security utilities for ClaimFlow."""

from argon2 import PasswordHasher
from argon2.exceptions import (
    InvalidHashError,
    VerificationError,
    VerifyMismatchError,
)
from argon2.low_level import Type


MIN_PASSWORD_LENGTH = 15
MAX_PASSWORD_LENGTH = 128


_password_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)


def validate_password(password: str) -> None:
    """Validate the policy for newly created passwords."""

    if not isinstance(password, str):
        raise TypeError("Password must be a string")

    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(
            f"Password must contain at least "
            f"{MIN_PASSWORD_LENGTH} characters"
        )

    if len(password) > MAX_PASSWORD_LENGTH:
        raise ValueError(
            f"Password must not exceed "
            f"{MAX_PASSWORD_LENGTH} characters"
        )

    if not password.strip():
        raise ValueError(
            "Password must not consist only of whitespace"
        )


def hash_password(password: str) -> str:
    """Validate and securely hash a new password."""

    validate_password(password)

    return _password_hasher.hash(password)


def verify_password(
    password: str,
    password_hash: str,
) -> bool:
    """Verify a password without exposing verification errors."""

    if not isinstance(password, str):
        return False

    if not isinstance(password_hash, str):
        return False

    if not password or not password_hash:
        return False

    if len(password) > MAX_PASSWORD_LENGTH:
        return False

    if not password_hash.startswith("$argon2id$"):
        return False

    try:
        return _password_hasher.verify(
            password_hash,
            password,
        )

    except (
        VerifyMismatchError,
        VerificationError,
        InvalidHashError,
    ):
        return False


def password_needs_rehash(
    password_hash: str,
) -> bool:
    """Determine whether a stored hash needs upgrading."""

    if not isinstance(password_hash, str):
        return True

    if not password_hash.startswith("$argon2id$"):
        return True

    try:
        return _password_hasher.check_needs_rehash(
            password_hash
        )

    except (
        InvalidHashError,
        ValueError,
    ):
        return True
