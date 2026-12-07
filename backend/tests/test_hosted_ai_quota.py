"""Deterministic tests for hosted AI quotas."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from app.services.hosted_ai_quota import (
    HostedAIQuota,
    HostedAIQuotaExceeded,
)


class FakeClock:

    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def quota(clock):
    return HostedAIQuota(clock=clock)


def test_first_request_allowed(quota):
    quota.reserve()


def test_two_requests_allowed(quota):
    quota.reserve()
    quota.reserve()


def test_third_request_rejected(quota):
    quota.reserve()
    quota.reserve()

    with pytest.raises(HostedAIQuotaExceeded) as exc:
        quota.reserve()

    assert exc.value.retry_after == 60


def test_minute_window_expires(quota, clock):
    quota.reserve()
    quota.reserve()

    clock.advance(60)

    quota.reserve()


def test_partial_minute_window(quota, clock):
    quota.reserve()

    clock.advance(30)

    quota.reserve()

    with pytest.raises(HostedAIQuotaExceeded) as exc:
        quota.reserve()

    assert exc.value.retry_after == 30


def test_daily_limit_enforced(quota, clock):
    for _ in range(30):
        quota.reserve()
        clock.advance(60)

    with pytest.raises(HostedAIQuotaExceeded):
        quota.reserve()


def test_daily_window_expires(quota, clock):
    for _ in range(30):
        quota.reserve()
        clock.advance(60)

    clock.advance(86400 - clock.now)

    quota.reserve()


def test_rejected_requests_do_not_consume_quota(
    quota,
    clock,
):
    quota.reserve()
    quota.reserve()

    for _ in range(100):
        with pytest.raises(HostedAIQuotaExceeded):
            quota.reserve()

    clock.advance(60)

    quota.reserve()
    quota.reserve()


def test_daily_retry_after(clock):
    quota = HostedAIQuota(
        minute_limit=2,
        daily_limit=2,
        clock=clock,
    )

    quota.reserve()
    quota.reserve()

    clock.advance(60)

    with pytest.raises(HostedAIQuotaExceeded) as exc:
        quota.reserve()

    assert exc.value.retry_after == 86340


def test_longest_retry_window_returned(clock):
    quota = HostedAIQuota(
        minute_limit=2,
        daily_limit=2,
        clock=clock,
    )

    quota.reserve()
    quota.reserve()

    with pytest.raises(HostedAIQuotaExceeded) as exc:
        quota.reserve()

    assert exc.value.retry_after == 86400


def test_concurrent_requests_cannot_bypass_quota(quota):

    def attempt(_):
        try:
            quota.reserve()
            return True
        except HostedAIQuotaExceeded:
            return False

    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(
            pool.map(attempt, range(50))
        )

    assert results.count(True) == 2
    assert results.count(False) == 48


@pytest.mark.parametrize(
    "minute_limit,daily_limit",
    [
        (0, 30),
        (-1, 30),
        (2, 0),
        (2, -1),
    ],
)
def test_invalid_quota_configuration(
    minute_limit,
    daily_limit,
):
    with pytest.raises(ValueError):
        HostedAIQuota(
            minute_limit=minute_limit,
            daily_limit=daily_limit,
        )


def test_application_hosted_quota_configuration():
    from app.services.hosted_ai_quota import (
        hosted_ai_quota,
    )

    assert hosted_ai_quota.minute_limit == 1
    assert hosted_ai_quota.daily_limit == 30
