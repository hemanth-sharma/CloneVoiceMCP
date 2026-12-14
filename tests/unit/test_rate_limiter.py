"""Token bucket behavior on a fake clock."""

from tests.fakes import FakeMonotonic
from voicemcp.adapters.ratelimit.memory_bucket import TokenBucketRateLimiter


def test_burst_is_allowed_then_throttled() -> None:
    clock = FakeMonotonic()
    limiter = TokenBucketRateLimiter(60, burst=5, clock=clock)
    results = [limiter.acquire("1.2.3.4") for _ in range(7)]
    assert results[:5] == [True] * 5
    assert results[5:] == [False, False]


def test_tokens_refill_over_time() -> None:
    clock = FakeMonotonic()
    # 60/min = 1 per second
    limiter = TokenBucketRateLimiter(60, burst=1, clock=clock)
    assert limiter.acquire("a") is True
    assert limiter.acquire("a") is False
    clock.advance(1.0)
    assert limiter.acquire("a") is True


def test_keys_are_independent() -> None:
    clock = FakeMonotonic()
    limiter = TokenBucketRateLimiter(60, burst=1, clock=clock)
    assert limiter.acquire("a") is True
    assert limiter.acquire("b") is True
    assert limiter.acquire("a") is False


def test_capacity_caps_accumulated_tokens() -> None:
    clock = FakeMonotonic()
    limiter = TokenBucketRateLimiter(60, burst=2, clock=clock)
    limiter.acquire("a")
    clock.advance(600)  # would refill 600 tokens uncapped
    assert limiter.acquire("a") is True
    assert limiter.acquire("a") is True
    assert limiter.acquire("a") is False
