"""Bounded, thread-safe rate limiting for authentication."""

from collections import deque
from math import ceil
from threading import Lock
from time import monotonic

from fastapi import HTTPException, Request


class SlidingWindowRateLimiter:
    """Track request attempts within a rolling time window."""

    def __init__(
        self,
        max_attempts: int = 10,
        window_seconds: int = 60,
        max_clients: int = 10000,
    ):
        if min(
            max_attempts,
            window_seconds,
            max_clients,
        ) <= 0:
            raise ValueError(
                "Rate limiter settings must be positive"
            )

        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self.max_clients = max_clients

        self._attempts: dict[str, deque[float]] = {}
        self._lock = Lock()

    def _prune(
        self,
        attempts: deque[float],
        now: float,
    ) -> None:
        cutoff = now - self.window_seconds

        while attempts and attempts[0] <= cutoff:
            attempts.popleft()

    def check(self, key: str) -> int | None:
        """Return retry delay if blocked, otherwise allow."""

        with self._lock:
            now = monotonic()

            if key not in self._attempts:

                if len(self._attempts) >= self.max_clients:

                    for existing_key in list(
                        self._attempts
                    ):
                        attempts = self._attempts[
                            existing_key
                        ]

                        self._prune(attempts, now)

                        if not attempts:
                            del self._attempts[
                                existing_key
                            ]

                if len(self._attempts) >= self.max_clients:
                    return self.window_seconds

                self._attempts[key] = deque()

            attempts = self._attempts[key]

            self._prune(attempts, now)

            if len(attempts) >= self.max_attempts:
                retry_after = (
                    attempts[0]
                    + self.window_seconds
                    - now
                )

                return max(1, ceil(retry_after))

            attempts.append(now)

            return None


login_rate_limiter = SlidingWindowRateLimiter()


def enforce_login_rate_limit(
    request: Request,
) -> None:
    """Limit login attempts before password verification."""

    client_ip = (
        request.client.host
        if request.client
        else "unknown"
    )

    retry_after = login_rate_limiter.check(
        client_ip
    )

    if retry_after is not None:
        raise HTTPException(
            status_code=429,
            detail=(
                "Too many login attempts. "
                "Please try again later."
            ),
            headers={
                "Retry-After": str(retry_after),
                "Cache-Control": "no-store",
                "Pragma": "no-cache",
            },
        )
