from tests.fakes import make_profile
from voicemcp.adapters.repo.memory_repo import (
    MemoryJobRepository,
    MemoryMetaStore,
    MemoryProfileRepository,
)
from voicemcp.domain.models import CloneJob, JobStatus


def test_profile_active_flag_switches() -> None:
    repo = MemoryProfileRepository()
    first = make_profile(profile_id="p1", active=True)
    second = make_profile(profile_id="p2", active=False)
    repo.add(first)
    repo.add(second)

    assert repo.get_active().id == "p1"
    repo.set_active("p2")
    assert repo.get_active().id == "p2"
    assert repo.get("p1").active is False


def test_profile_delete_returns_entity() -> None:
    repo = MemoryProfileRepository()
    repo.add(make_profile(profile_id="p1"))
    assert repo.delete("p1").id == "p1"
    assert repo.get("p1") is None
    assert repo.delete("p1") is None


def test_job_roundtrip() -> None:
    repo = MemoryJobRepository()
    job = CloneJob(id="j1", profile_id="p1", text="hi")
    repo.add(job)
    job.status = JobStatus.RUNNING
    repo.save(job)
    assert repo.get("j1").status is JobStatus.RUNNING


def test_find_by_idempotency_key() -> None:
    repo = MemoryJobRepository()
    repo.add(CloneJob(id="j1", profile_id="p1", text="a", idempotency_key="k1"))
    repo.add(CloneJob(id="j2", profile_id="p1", text="b", idempotency_key="k2"))
    repo.add(CloneJob(id="j3", profile_id="p1", text="c"))
    assert repo.find_by_idempotency_key("k2").id == "j2"
    assert repo.find_by_idempotency_key("nope") is None


def test_meta_store_roundtrip() -> None:
    meta = MemoryMetaStore()
    assert meta.get("last") is None
    meta.set("last", "clip1")
    assert meta.get("last") == "clip1"
    meta.set("last", "clip2")
    assert meta.get("last") == "clip2"
