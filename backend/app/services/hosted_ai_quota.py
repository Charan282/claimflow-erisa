"""Process-local quota protection for hosted AI."""

from collections import deque
from math import ceil
from threading import Lock
from time import monotonic


class HostedAIQuotaExceeded(RuntimeError):
    """Hosted AI request budget has been exhausted."""

    def __init__(self, retry_after: int):
        super().__init__(
            "Hosted AI request quota exceeded"
        )
        self.retry_after = retry_after


class HostedAIQuota:
    """Thread-safe rolling minute and daily quotas."""

    def __init__(
        self,
        *,
        minute_limit: int = 2,
        daily_limit: int = 30,
        clock=monotonic,
    ):
        if minute_limit < 1 or daily_limit < 1:
            raise ValueError(
                "Quota limits must be positive"
            )

        self.minute_limit = minute_limit
        self.daily_limit = daily_limit
        self._clock = clock

        self._minute_requests = deque()
        self._daily_requests = deque()

        self._lock = Lock()

    def reserve(self) -> None:
        """Reserve one provider request atomically."""

        with self._lock:
            now = self._clock()

            while (
                self._minute_requests
                and self._minute_requests[0]
                <= now - 60
            ):
                self._minute_requests.popleft()

            while (
                self._daily_requests
                and self._daily_requests[0]
                <= now - 86400
            ):
                self._daily_requests.popleft()

            retry_after = []

            if (
                len(self._minute_requests)
                >= self.minute_limit
            ):
                retry_after.append(
                    self._minute_requests[0]
                    + 60
                    - now
                )

            if (
                len(self._daily_requests)
                >= self.daily_limit
            ):
                retry_after.append(
                    self._daily_requests[0]
                    + 86400
                    - now
                )

            if retry_after:
                raise HostedAIQuotaExceeded(
                    max(1, ceil(max(retry_after)))
                )

            self._minute_requests.append(now)
            self._daily_requests.append(now)


hosted_ai_quota = HostedAIQuota(
    minute_limit=1,
    daily_limit=30,
)
