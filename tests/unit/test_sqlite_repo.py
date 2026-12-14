"""SQLite repositories: same contract as the memory ones, plus durability."""

from datetime import UTC, datetime, timedelta

from tests.fakes import make_profile
from voicemcp.adapters.repo.sqlite_repo import (
    SqliteJobRepository,
    SqliteMetaStore,
    SqliteProfileRepository,
)
from voicemcp.domain.models import CloneJob, JobStatus
from voicemcp.domain.state import transition


def test_profile_roundtrip_and_active_switch(tmp_path) -> None:
    repo = SqliteProfileRepository(tmp_path / "t.db")
    repo.add(make_profile(profile_id="p1", active=True))
    repo.add(make_profile(profile_id="p2", active=False))

    repo.set_active("p2")
    assert repo.get_active().id == "p2"
    assert repo.get("p1").active is False
    assert repo.delete("p2").id == "p2"
    assert repo.get("p2") is None
    assert repo.get_active() is None


def test_job_state_survives_reopen(tmp_path) -> None:
    db = tmp_path / "t.db"
    repo = SqliteJobRepository(db)
    job = CloneJob(id="j1", profile_id="p1", text="hi", idempotency_key="k1")
    repo.add(job)
    transition(job, JobStatus.RUNNING)
    repo.save(job)

    # a fresh instance simulates another process (the worker) reading it
    reopened = SqliteJobRepository(db)
    loaded = reopened.get("j1")
    assert loaded.status is JobStatus.RUNNING
    assert loaded.idempotency_key == "k1"


def test_find_by_idempotency_key_ignores_missing(tmp_path) -> None:
    repo = SqliteJobRepository(tmp_path / "t.db")
    repo.add(CloneJob(id="j1", profile_id="p1", text="a", idempotency_key="k1"))
    repo.add(CloneJob(id="j2", profile_id="p1", text="b"))
    assert repo.find_by_idempotency_key("k1").id == "j1"
    assert repo.find_by_idempotency_key("nope") is None


def test_find_purgeable_filters_terminal_and_old(tmp_path) -> None:
    repo = SqliteJobRepository(tmp_path / "t.db")
    old = datetime.now(UTC) - timedelta(days=30)
    fresh = datetime.now(UTC)

    done = CloneJob(id="j1", profile_id="p1", text="a", created_at=old, updated_at=old)
    transition(done, JobStatus.RUNNING)
    transition(done, JobStatus.SUCCEEDED)
    done.audio_id = "abc.wav"
    repo.add(done)

    running = CloneJob(id="j2", profile_id="p1", text="b", created_at=old, updated_at=old)
    transition(running, JobStatus.RUNNING)
    repo.add(running)

    queued = CloneJob(id="j3", profile_id="p1", text="c", created_at=fresh, updated_at=fresh)
    repo.add(queued)

    cutoff = (datetime.now(UTC) - timedelta(days=7)).isoformat()
    purgeable = {job.id for job in repo.find_purgeable(cutoff)}
    assert purgeable == {"j1"}


def test_meta_store(tmp_path) -> None:
    meta = SqliteMetaStore(tmp_path / "t.db")
    assert meta.get("last") is None
    meta.set("last", "clip.wav")
    assert meta.get("last") == "clip.wav"
    meta.set("last", "clip2.wav")
    assert meta.get("last") == "clip2.wav"
