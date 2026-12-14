import pytest

from tests.fakes import FakeMonotonic
from voicemcp.adapters.queue.inprocess import InProcessJobQueue
from voicemcp.domain.errors import QueueFullError


def test_fifo_order() -> None:
    clock = FakeMonotonic()
    queue = InProcessJobQueue(max_size=4, clock=clock)
    queue.enqueue("a")
    queue.enqueue("b")
    assert queue.dequeue(lease_s=10.0) == "a"
    assert queue.dequeue(lease_s=10.0) == "b"
    assert queue.dequeue(lease_s=10.0) is None


def test_bounded_queue_rejects_when_full() -> None:
    queue = InProcessJobQueue(max_size=2, clock=FakeMonotonic())
    queue.enqueue("a")
    queue.enqueue("b")
    with pytest.raises(QueueFullError):
        queue.enqueue("c")


def test_ack_removes_lease() -> None:
    clock = FakeMonotonic()
    queue = InProcessJobQueue(max_size=2, clock=clock)
    queue.enqueue("a")
    assert queue.dequeue(lease_s=10.0) == "a"
    queue.ack("a")
    assert queue.reap_expired() == []
    # the acked job must not come back
    assert queue.dequeue(lease_s=1.0) is None


def test_expired_lease_is_reaped_and_made_available() -> None:
    clock = FakeMonotonic()
    queue = InProcessJobQueue(max_size=4, clock=clock)
    queue.enqueue("a")
    assert queue.dequeue(lease_s=5.0) == "a"
    clock.advance(4.9)
    assert queue.reap_expired() == []
    clock.advance(0.2)  # past the 5s lease
    assert queue.reap_expired() == ["a"]
    assert queue.dequeue(lease_s=5.0) == "a"


def test_requeue_with_delay_hides_job_until_due() -> None:
    clock = FakeMonotonic()
    queue = InProcessJobQueue(max_size=4, clock=clock)
    queue.enqueue("a")
    assert queue.dequeue(lease_s=10.0) == "a"
    queue.requeue("a", delay_s=30.0)
    assert queue.dequeue(lease_s=10.0) is None
    clock.advance(31.0)
    assert queue.dequeue(lease_s=10.0) == "a"


def test_depth_counts_pending_only() -> None:
    queue = InProcessJobQueue(max_size=4, clock=FakeMonotonic())
    queue.enqueue("a")
    queue.enqueue("b")
    assert queue.depth == 2
    queue.dequeue(lease_s=10.0)
    assert queue.depth == 1
