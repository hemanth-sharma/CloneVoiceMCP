"""In-memory token bucket per client key.

Capacity defaults to the per-minute rate so a short burst is tolerated
but sustained abuse is throttled. A clock callable is injected for tests.
"""

import threading
import time
from collections.abc import Callable

from voicemcp.ports.ratelimit import RateLimiter


class TokenBucketRateLimiter(RateLimiter):
    def __init__(
        self,
        rate_per_minute: int,
        *,
        burst: int | None = None,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._refill_per_second = rate_per_minute / 60.0
        self._capacity = float(burst if burst is not None else rate_per_minute)
        self._clock = clock or time.monotonic
        self._tokens: dict[str, float] = {}
        self._updated: dict[str, float] = {}
        self._lock = threading.Lock()

    def acquire(self, key: str) -> bool:
        with self._lock:
            now = self._clock()
            tokens = self._tokens.get(key, self._capacity)
            last = self._updated.get(key, now)
            tokens = min(self._capacity, tokens + (now - last) * self._refill_per_second)
            self._updated[key] = now
            if tokens >= 1.0:
                self._tokens[key] = tokens - 1.0
                return True
            self._tokens[key] = tokens
            return False
