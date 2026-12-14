"""Rate limiting port. Token bucket now, Redis-backed swap later."""

from typing import Protocol


class RateLimiter(Protocol):
    def acquire(self, key: str) -> bool:
        """True when the caller may proceed, False when they must wait."""
        ...


class NoopRateLimiter:
    """Disabled rate limiting (single-user dev mode)."""

    def acquire(self, key: str) -> bool:
        return True
