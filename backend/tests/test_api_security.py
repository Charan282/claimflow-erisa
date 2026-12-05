"""Tests for API rate limiting and security headers."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from fastapi.testclient import TestClient

import app.api.rate_limit as rate_limit_module

from app.api.rate_limit import SlidingWindowRateLimiter

from app.main import app


@pytest.fixture
def clock(monkeypatch):
    current = [1000.0]

    monkeypatch.setattr(
        rate_limit_module,
        "monotonic",
        lambda: current[0],
    )

    return current


def test_attempts_within_limit(clock):
    limiter = SlidingWindowRateLimiter(
        max_attempts=3,
    )

    for _ in range(3):
        assert limiter.check("client-a") is None


def test_excess_attempts_blocked(clock):
    limiter = SlidingWindowRateLimiter(
        max_attempts=2,
        window_seconds=60,
    )

    assert limiter.check("client-a") is None
    assert limiter.check("client-a") is None

    assert limiter.check("client-a") == 60


def test_retry_after_decreases(clock):
    limiter = SlidingWindowRateLimiter(
        max_attempts=1,
        window_seconds=60,
    )

    assert limiter.check("client-a") is None

    clock[0] += 25

    assert limiter.check("client-a") == 35


def test_window_expiration(clock):
    limiter = SlidingWindowRateLimiter(
        max_attempts=1,
        window_seconds=60,
    )

    assert limiter.check("client-a") is None

    clock[0] += 60

    assert limiter.check("client-a") is None


def test_independent_clients(clock):
    limiter = SlidingWindowRateLimiter(
        max_attempts=1,
    )

    assert limiter.check("client-a") is None

    assert limiter.check("client-a") is not None

    assert limiter.check("client-b") is None


def test_sliding_window(clock):
    limiter = SlidingWindowRateLimiter(
        max_attempts=2,
        window_seconds=60,
    )

    assert limiter.check("client-a") is None

    clock[0] += 30

    assert limiter.check("client-a") is None

    clock[0] += 30

    assert limiter.check("client-a") is None

    assert limiter.check("client-a") == 30


def test_rejected_attempts_do_not_extend_window(clock):
    limiter = SlidingWindowRateLimiter(
        max_attempts=1,
        window_seconds=60,
    )

    assert limiter.check("client-a") is None

    clock[0] += 30

    assert limiter.check("client-a") == 30

    clock[0] += 30

    assert limiter.check("client-a") is None


def test_bounded_client_registry(clock):
    limiter = SlidingWindowRateLimiter(
        max_attempts=2,
        max_clients=2,
    )

    assert limiter.check("client-a") is None
    assert limiter.check("client-b") is None

    assert limiter.check("client-c") == 60

    assert len(limiter._attempts) == 2


def test_expired_clients_are_removed(clock):
    limiter = SlidingWindowRateLimiter(
        max_clients=2,
        window_seconds=60,
    )

    limiter.check("client-a")
    limiter.check("client-b")

    clock[0] += 60

    assert limiter.check("client-c") is None

    assert len(limiter._attempts) == 1


@pytest.mark.parametrize(
    "settings",
    [
        {"max_attempts": 0},
        {"window_seconds": 0},
        {"max_clients": 0},
    ],
)
def test_invalid_configuration(settings):
    with pytest.raises(ValueError):
        SlidingWindowRateLimiter(**settings)


def test_concurrent_attempts(clock):
    limiter = SlidingWindowRateLimiter(
        max_attempts=10,
    )

    with ThreadPoolExecutor(
        max_workers=8,
    ) as executor:
        results = list(
            executor.map(
                limiter.check,
                ["same-client"] * 40,
            )
        )

    assert results.count(None) == 10

    assert sum(
        result is not None
        for result in results
    ) == 30


@pytest.mark.parametrize(
    "path,expected_status",
    [
        ("/api/health", 200),
        ("/api/auth/me", 401),
        ("/api/unknown-endpoint", 404),
    ],
)
def test_security_response_headers(
    path,
    expected_status,
):
    with TestClient(app) as client:
        response = client.get(path)

    assert response.status_code == expected_status

    assert response.headers[
        "X-Content-Type-Options"
    ] == "nosniff"

    assert response.headers[
        "X-Frame-Options"
    ] == "DENY"

    assert response.headers[
        "Referrer-Policy"
    ] == "no-referrer"

    assert response.headers[
        "Permissions-Policy"
    ] == "camera=(), microphone=(), geolocation=()"

    assert response.headers[
        "Cache-Control"
    ] == "no-store"
