"""Tests for secure authentication session tokens."""

import hashlib
import re

import pytest

from app.core.session_tokens import (
    SESSION_TOKEN_BYTES,
    SESSION_TOKEN_LENGTH,
    SESSION_TOKEN_HASH_LENGTH,
    generate_session_token,
    hash_session_token,
    is_valid_session_token,
)


# Token generation


def test_token_randomness_configuration():
    assert SESSION_TOKEN_BYTES == 32


def test_generated_token_is_string():
    assert isinstance(
        generate_session_token(),
        str,
    )


def test_generated_token_length():
    token = generate_session_token()

    assert len(token) == SESSION_TOKEN_LENGTH
    assert len(token) == 43


def test_generated_token_is_url_safe():
    token = generate_session_token()

    assert re.fullmatch(
        r"[A-Za-z0-9_-]+",
        token,
    )


def test_generated_token_is_valid():
    assert is_valid_session_token(
        generate_session_token()
    )


def test_generated_tokens_are_distinct():
    tokens = {
        generate_session_token()
        for _ in range(1000)
    }

    assert len(tokens) == 1000


# Token validation


def test_valid_token_format():
    assert is_valid_session_token(
        "a" * SESSION_TOKEN_LENGTH
    )


@pytest.mark.parametrize(
    "token",
    [
        "",
        "short-token",
        "a" * 42,
        "a" * 44,
        "a" * 10000,
        None,
        12345,
        b"invalid-token",
        "a" * 42 + " ",
        "a" * 42 + "\n",
        "a" * 42 + "=",
        "a" * 42 + "/",
        "a" * 42 + "+",
        "a" * 42 + ".",
        "a" * 42 + "é",
    ],
)
def test_invalid_token_rejected(token):
    assert not is_valid_session_token(token)


def test_token_with_url_safe_special_characters():
    token = "a" * 41 + "-_"

    assert is_valid_session_token(token)


# Token hashing


def test_token_hash_length():
    token = generate_session_token()
    digest = hash_session_token(token)

    assert len(digest) == SESSION_TOKEN_HASH_LENGTH
    assert len(digest) == 64


def test_token_hash_is_lowercase_hexadecimal():
    token = generate_session_token()
    digest = hash_session_token(token)

    assert re.fullmatch(
        r"[0-9a-f]{64}",
        digest,
    )


def test_token_hash_matches_sha256():
    token = generate_session_token()

    expected = hashlib.sha256(
        token.encode("ascii")
    ).hexdigest()

    assert hash_session_token(token) == expected


def test_token_hash_is_deterministic():
    token = generate_session_token()

    assert (
        hash_session_token(token)
        == hash_session_token(token)
    )


def test_different_tokens_have_different_hashes():
    first = "a" * SESSION_TOKEN_LENGTH
    second = "b" * SESSION_TOKEN_LENGTH

    assert (
        hash_session_token(first)
        != hash_session_token(second)
    )


def test_hash_does_not_contain_raw_token():
    token = generate_session_token()
    digest = hash_session_token(token)

    assert token != digest
    assert token not in digest


def test_token_hash_is_case_sensitive():
    first = "a" * SESSION_TOKEN_LENGTH
    second = "A" * SESSION_TOKEN_LENGTH

    assert (
        hash_session_token(first)
        != hash_session_token(second)
    )


@pytest.mark.parametrize(
    "token",
    [
        "",
        "short",
        None,
        12345,
        b"invalid",
        "a" * 44,
        "a" * 42 + "\n",
    ],
)
def test_hash_rejects_invalid_token(token):
    with pytest.raises(
        ValueError,
        match="Invalid session token format",
    ):
        hash_session_token(token)
