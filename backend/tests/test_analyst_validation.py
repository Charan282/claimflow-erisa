"""Tests for analyst account input validation."""

import pytest

from app.core.analyst_validation import (
    normalize_email,
    normalize_full_name,
    validate_password_confirmation,
)


TEST_PASSWORD = "ClaimFlow-Test-Password-2026"


@pytest.mark.parametrize(
    ("email", "expected"),
    [
        ("analyst@example.com", "analyst@example.com"),
        ("ANALYST@EXAMPLE.COM", "analyst@example.com"),
        ("  Analyst@example.com  ", "analyst@example.com"),
        ("first.last@example.com", "first.last@example.com"),
        ("analyst+test@example.com", "analyst+test@example.com"),
    ],
)
def test_normalize_valid_email(email, expected):
    assert normalize_email(email) == expected


@pytest.mark.parametrize(
    "email",
    [
        "",
        "   ",
        "invalid-email",
        "analyst@",
        "@example.com",
        "analyst@example",
        "analyst name@example.com",
        "analyst@@example.com",
        "a" * 255 + "@example.com",
    ],
)
def test_invalid_email_rejected(email):
    with pytest.raises(ValueError):
        normalize_email(email)


@pytest.mark.parametrize("email", [None, 123, []])
def test_non_string_email_rejected(email):
    with pytest.raises(TypeError):
        normalize_email(email)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Test Analyst", "Test Analyst"),
        ("  Test Analyst  ", "Test Analyst"),
        ("José García", "José García"),
        ("Anne-Marie O'Connor", "Anne-Marie O'Connor"),
        ("A" * 150, "A" * 150),
    ],
)
def test_normalize_valid_full_name(name, expected):
    assert normalize_full_name(name) == expected


@pytest.mark.parametrize(
    "name",
    [
        "",
        "   ",
        "A" * 151,
        "Test\nAnalyst",
        "Test\tAnalyst",
        "Test\x00Analyst",
        "Test\x7fAnalyst",
    ],
)
def test_invalid_full_name_rejected(name):
    with pytest.raises(ValueError):
        normalize_full_name(name)


@pytest.mark.parametrize("name", [None, 123, []])
def test_non_string_full_name_rejected(name):
    with pytest.raises(TypeError):
        normalize_full_name(name)


def test_matching_password_confirmation():
    validate_password_confirmation(
        TEST_PASSWORD,
        TEST_PASSWORD,
    )


def test_password_confirmation_mismatch():
    with pytest.raises(ValueError, match="Passwords do not match"):
        validate_password_confirmation(
            TEST_PASSWORD,
            "Different-Test-Password-2026",
        )


def test_password_confirmation_is_case_sensitive():
    with pytest.raises(ValueError):
        validate_password_confirmation(
            TEST_PASSWORD,
            TEST_PASSWORD.lower(),
        )


def test_password_confirmation_preserves_spaces():
    password = " " + TEST_PASSWORD + " "

    validate_password_confirmation(password, password)

    with pytest.raises(ValueError):
        validate_password_confirmation(
            password,
            password.strip(),
        )


def test_short_password_rejected():
    with pytest.raises(ValueError):
        validate_password_confirmation("short", "short")


def test_non_string_confirmation_rejected():
    with pytest.raises(TypeError):
        validate_password_confirmation(
            TEST_PASSWORD,
            None,
        )
