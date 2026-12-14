"""TTL cleanup: expired clips are purged, expired profiles removed."""

from datetime import UTC, datetime
from pathlib import Path

from tests.fakes import FakeClock, speech_wav_bytes
from voicemcp.adapters.repo.memory_repo import (
    MemoryJobRepository,
    MemoryProfileRepository,
)
from voicemcp.adapters.repo.sqlite_repo import (
    SqliteJobRepository,
    SqliteProfileRepository,
)
from voicemcp.adapters.storage.local_fs import LocalAudioStore
from voicemcp.domain.models import CloneJob, JobStatus, VoiceProfile
from voicemcp.domain.state import transition
from voicemcp.services.cleanup_service import CleanupService

DAY = 86400.0


def _profile(sample_key: str, now: datetime) -> VoiceProfile:
    return VoiceProfile(
        id="prof-1",
        sample_key=sample_key,
        sample_duration_s=2.0,
        created_at=now,
        consent_confirmed=True,
        active=True,
    )


def test_purges_old_clip_and_profile(tmp_path) -> None:
    clock = FakeClock()
    store = LocalAudioStore(tmp_path / "audio")
    profiles = MemoryProfileRepository()
    jobs = MemoryJobRepository()

    sample_key = store.save(speech_wav_bytes(2.0))
    profile = _profile(sample_key, clock())
    profiles.add(profile)
    profiles.set_active(profile.id)

    job = CloneJob(
        id="j1",
        profile_id=profile.id,
        text="hi",
        created_at=clock(),
        updated_at=clock(),
    )
    transition(job, JobStatus.RUNNING)
    transition(job, JobStatus.SUCCEEDED)
    clip_key = store.save(speech_wav_bytes(1.0))
    job.audio_id = clip_key
    jobs.save(job)

    cleanup = CleanupService(jobs, profiles, store, clock, ttl_s=DAY)
    assert cleanup.run_once() == {"clips_purged": 0, "profiles_deleted": 0}
    assert store.exists(clip_key)

    clock.advance(days=2)  # past the TTL
    assert cleanup.run_once() == {"clips_purged": 1, "profiles_deleted": 1}
    assert store.exists(clip_key) is False
    assert store.exists(sample_key) is False
    assert jobs.get("j1").audio_id is None
    assert profiles.get(profile.id) is None
    assert profiles.get_active() is None


def test_profile_ttl_is_absolute_running_clip_stays(tmp_path) -> None:
    """The TTL is a privacy promise: samples go when it says so, even if a
    job is still running (that job then fails with PROFILE_GONE). Terminal
    jobs keep their clip until it expires."""
    clock = FakeClock()
    store = LocalAudioStore(tmp_path / "audio")
    jobs = MemoryJobRepository()
    profiles = MemoryProfileRepository()

    sample_key = store.save(speech_wav_bytes(2.0))
    profiles.add(_profile(sample_key, clock()))

    job = CloneJob(
        id="j2",
        profile_id="prof-1",
        text="hi",
        created_at=clock(),
        updated_at=clock(),
    )
    transition(job, JobStatus.RUNNING)
    job.audio_id = store.save(speech_wav_bytes(1.0))
    jobs.save(job)

    clock.advance(days=30)
    result = CleanupService(jobs, profiles, store, clock, ttl_s=DAY).run_once()
    assert result == {"clips_purged": 0, "profiles_deleted": 1}
    assert store.exists(sample_key) is False
    assert store.exists(job.audio_id) is True  # running clips stay


def test_cutoff_works_against_sqlite_rows(tmp_path) -> None:
    """Same service against the durable repo - ISO string cutoffs compare
    correctly with stored timestamps."""
    clock = FakeClock(datetime(2026, 6, 1, tzinfo=UTC))
    db = Path(tmp_path) / "t.db"
    jobs = SqliteJobRepository(db)
    profiles = SqliteProfileRepository(db)
    store = LocalAudioStore(tmp_path / "audio")

    sample_key = store.save(speech_wav_bytes(2.0))
    profile = _profile(sample_key, datetime(2026, 1, 1, tzinfo=UTC))
    profiles.add(profile)

    job = CloneJob(
        id="j-old",
        profile_id=profile.id,
        text="hi",
        created_at=datetime(2026, 1, 2, tzinfo=UTC),
        updated_at=datetime(2026, 1, 2, tzinfo=UTC),
    )
    transition(job, JobStatus.RUNNING)
    transition(job, JobStatus.SUCCEEDED)
    job.audio_id = store.save(speech_wav_bytes(1.0))
    jobs.save(job)

    result = CleanupService(jobs, profiles, store, clock, ttl_s=DAY).run_once()
    assert result == {"clips_purged": 1, "profiles_deleted": 1}
