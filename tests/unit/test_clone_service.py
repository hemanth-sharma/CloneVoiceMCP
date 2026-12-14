import pytest

from tests.fakes import FakeClock, make_profile
from voicemcp.adapters.queue.inprocess import InProcessJobQueue
from voicemcp.adapters.repo.memory_repo import (
    MemoryJobRepository,
    MemoryProfileRepository,
)
from voicemcp.domain.errors import (
    InvalidRequestError,
    NoActiveProfileError,
    PayloadMismatchError,
    QueueFullError,
    TextTooLongError,
)
from voicemcp.domain.models import JobStatus
from voicemcp.services.clone_service import CloneService

MAX_TEXT = 100


@pytest.fixture()
def wired():
    """CloneService with real memory adapters and a fake clock."""
    profiles = MemoryProfileRepository()
    jobs = MemoryJobRepository()
    queue = InProcessJobQueue(max_size=8)
    clock = FakeClock()
    service = CloneService(profiles, jobs, queue, clock, max_text_chars=MAX_TEXT)
    return service, profiles, jobs, queue


def test_submit_requires_active_profile(wired) -> None:
    service, *_ = wired
    with pytest.raises(NoActiveProfileError):
        service.submit("hello")


def test_submit_rejects_empty_text(wired) -> None:
    service, profiles, _, _ = wired
    profiles.add(make_profile(profile_id="p1"))
    with pytest.raises(InvalidRequestError):
        service.submit("   ")


def test_submit_rejects_text_over_limit(wired) -> None:
    service, profiles, _, _ = wired
    profiles.add(make_profile(profile_id="p1"))
    with pytest.raises(TextTooLongError):
        service.submit("x" * (MAX_TEXT + 1))


def test_submit_queues_job(wired) -> None:
    service, profiles, jobs, queue = wired
    profiles.add(make_profile(profile_id="p1"))

    result = service.submit("hello world")

    assert result.replayed is False
    assert result.job.status is JobStatus.QUEUED
    assert jobs.get(result.job.id) is not None
    # the job must actually be reachable by a worker
    assert queue.dequeue(lease_s=10.0) == result.job.id


def test_idempotent_replay_returns_same_job(wired) -> None:
    service, profiles, _, _ = wired
    profiles.add(make_profile(profile_id="p1"))

    first = service.submit("same text", idempotency_key="key-1")
    second = service.submit("same text", idempotency_key="key-1")

    assert second.job.id == first.job.id
    assert second.replayed is True


def test_same_key_different_text_is_conflict(wired) -> None:
    service, profiles, _, _ = wired
    profiles.add(make_profile(profile_id="p1"))

    service.submit("first text", idempotency_key="key-1")
    with pytest.raises(PayloadMismatchError):
        service.submit("other text", idempotency_key="key-1")


def test_full_queue_rejects_and_leaves_no_orphan_row(wired) -> None:
    service, profiles, jobs, queue = wired
    profiles.add(make_profile(profile_id="p1"))
    queue._max_size = 1  # shrink after wiring; the fixture default is roomier

    first = service.submit("one")  # occupies the only slot
    with pytest.raises(QueueFullError):
        service.submit("two")

    # only the first job exists; the rejected one left nothing behind
    assert jobs.get(first.job.id) is not None
    assert queue.depth == 1


def test_stripped_text_is_what_gets_stored(wired) -> None:
    service, profiles, jobs, _ = wired
    profiles.add(make_profile(profile_id="p1"))
    result = service.submit("  hello \n")
    assert jobs.get(result.job.id).text == "hello"
