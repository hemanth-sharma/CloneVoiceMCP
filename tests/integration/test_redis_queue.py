"""Redis queue tests - run only when a redis server is reachable.

The in-process queue covers the same contract in unit tests; these exist
to prove the redis swap satisfies it too (the port-abstraction payoff).
"""

import os

import pytest

from voicemcp.adapters.queue.redis_queue import RedisJobQueue
from voicemcp.domain.errors import QueueFullError

pytestmark = pytest.mark.slow

REDIS_URL = os.environ.get("VOICEMCP_TEST_REDIS_URL", "redis://127.0.0.1:6379/15")


def redis_available() -> bool:
    try:
        import redis

        r = redis.Redis.from_url(REDIS_URL, socket_connect_timeout=0.5)
        r.ping()
        return True
    except Exception:
        return False


@pytest.fixture()
def queue():
    if not redis_available():
        pytest.skip("no redis server available")
    q = RedisJobQueue(REDIS_URL, max_size=2, namespace="voicemcp-test")
    yield q
    q._r.delete("voicemcp-test:available", "voicemcp-test:leases")
    q.close()


def test_fifo_roundtrip(queue) -> None:
    queue.enqueue("a")
    queue.enqueue("b")
    assert queue.depth == 2
    assert queue.dequeue(lease_s=10.0) == "a"
    queue.ack("a")
    assert queue.dequeue(lease_s=10.0) == "b"
    queue.ack("b")
    assert queue.dequeue(lease_s=1.0) is None


def test_full_queue_rejects(queue) -> None:
    queue.enqueue("a")
    queue.enqueue("b")
    with pytest.raises(QueueFullError):
        queue.enqueue("c")


def test_lease_expiry_requeues(queue) -> None:
    import time

    queue.enqueue("a")
    assert queue.dequeue(lease_s=0.05) == "a"
    time.sleep(0.1)  # lease expires
    assert queue.reap_expired() == ["a"]
    assert queue.dequeue(lease_s=10.0) == "a"


def test_delayed_requeue(queue) -> None:
    queue.enqueue("a")
    assert queue.dequeue(lease_s=10.0) == "a"
    queue.requeue("a", delay_s=60.0)
    assert queue.dequeue(lease_s=1.0) is None
    assert queue.depth == 1  # scheduled, not yet runnable
