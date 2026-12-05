"""Tests for ClaimFlow password security utilities."""

import pytest

from argon2 import PasswordHasher
from argon2.low_level import Type

from app.core.security import (
    MAX_PASSWORD_LENGTH,
    MIN_PASSWORD_LENGTH,
    hash_password,
    password_needs_rehash,
    validate_password,
    verify_password,
)


TEST_PASSWORD = "ClaimFlow-Test-Password-2026"


@pytest.fixture(scope="module")
def stored_hash():
    return hash_password(TEST_PASSWORD)


# Password policy


def test_valid_password():
    validate_password(TEST_PASSWORD)


def test_minimum_password_length():
    validate_password("a" * MIN_PASSWORD_LENGTH)


def test_maximum_password_length():
    validate_password("a" * MAX_PASSWORD_LENGTH)


def test_password_below_minimum():
    with pytest.raises(ValueError):
        validate_password(
            "a" * (MIN_PASSWORD_LENGTH - 1)
        )


def test_password_above_maximum():
    with pytest.raises(ValueError):
        validate_password(
            "a" * (MAX_PASSWORD_LENGTH + 1)
        )


def test_empty_password():
    with pytest.raises(ValueError):
        validate_password("")


def test_whitespace_only_password():
    with pytest.raises(ValueError):
        validate_password(" " * MIN_PASSWORD_LENGTH)


@pytest.mark.parametrize(
    "password",
    [None, 12345, b"invalid-password"],
)
def test_non_string_password(password):
    with pytest.raises(TypeError):
        validate_password(password)


# Password hashing


def test_hash_uses_argon2id(stored_hash):
    assert stored_hash.startswith("$argon2id$")


def test_hash_does_not_store_plaintext(stored_hash):
    assert TEST_PASSWORD not in stored_hash
    assert stored_hash != TEST_PASSWORD


def test_hash_fits_database_column(stored_hash):
    assert len(stored_hash) <= 255


def test_hash_uses_random_salt(stored_hash):
    second_hash = hash_password(TEST_PASSWORD)

    assert second_hash != stored_hash
    assert verify_password(
        TEST_PASSWORD,
        second_hash,
    )


def test_hash_rejects_short_password():
    with pytest.raises(ValueError):
        hash_password("short")


# Password verification


def test_correct_password(stored_hash):
    assert verify_password(
        TEST_PASSWORD,
        stored_hash,
    )


def test_incorrect_password(stored_hash):
    assert not verify_password(
        "Incorrect-Password-2026",
        stored_hash,
    )


def test_password_is_case_sensitive(stored_hash):
    assert not verify_password(
        TEST_PASSWORD.lower(),
        stored_hash,
    )


def test_empty_password_verification(stored_hash):
    assert not verify_password("", stored_hash)


def test_oversized_password_verification(stored_hash):
    assert not verify_password(
        "a" * (MAX_PASSWORD_LENGTH + 1),
        stored_hash,
    )


@pytest.mark.parametrize(
    "password",
    [None, 12345, b"invalid-password"],
)
def test_invalid_password_type(password, stored_hash):
    assert not verify_password(
        password,
        stored_hash,
    )


@pytest.mark.parametrize(
    "invalid_hash",
    [
        "",
        "plaintext-password",
        "invalid-hash",
        "$argon2id$invalid",
        None,
        12345,
    ],
)
def test_invalid_hash_rejected(invalid_hash):
    assert not verify_password(
        TEST_PASSWORD,
        invalid_hash,
    )


def test_password_spaces_are_preserved():
    password = "  ClaimFlow Secure Password  "
    stored = hash_password(password)

    assert verify_password(password, stored)

    assert not verify_password(
        password.strip(),
        stored,
    )


def test_unicode_password():
    password = "ClaimFlow-安全なパスワード-2026"

    stored = hash_password(password)

    assert verify_password(password, stored)


def test_existing_short_password_can_be_verified():
    hasher = PasswordHasher(type=Type.ID)

    password = "legacy-short"
    stored = hasher.hash(password)

    assert verify_password(password, stored)


# Hash configuration upgrades


def test_current_hash_does_not_need_rehash(stored_hash):
    assert not password_needs_rehash(stored_hash)


def test_old_hash_configuration_needs_rehash():
    old_hasher = PasswordHasher(
        time_cost=2,
        memory_cost=19456,
        parallelism=1,
        type=Type.ID,
    )

    old_hash = old_hasher.hash(TEST_PASSWORD)

    assert verify_password(
        TEST_PASSWORD,
        old_hash,
    )

    assert password_needs_rehash(old_hash)


@pytest.mark.parametrize(
    "invalid_hash",
    [
        "",
        "invalid-hash",
        "$argon2id$invalid",
        None,
        12345,
    ],
)
def test_invalid_hash_needs_rehash(invalid_hash):
    assert password_needs_rehash(invalid_hash)
