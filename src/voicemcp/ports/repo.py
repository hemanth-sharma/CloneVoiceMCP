"""Repository ports for profiles, jobs and small metadata values."""

from typing import Protocol

from voicemcp.domain.models import CloneJob, VoiceProfile


class ProfileRepository(Protocol):
    def add(self, profile: VoiceProfile) -> None: ...

    def get(self, profile_id: str) -> VoiceProfile | None: ...

    def get_active(self) -> VoiceProfile | None: ...

    def set_active(self, profile_id: str) -> None: ...

    def delete(self, profile_id: str) -> VoiceProfile | None: ...

    def find_older_than(self, cutoff_iso: str) -> list[VoiceProfile]:
        """Profiles created before the cutoff (TTL cleanup)."""
        ...


class JobRepository(Protocol):
    def add(self, job: CloneJob) -> None: ...

    def get(self, job_id: str) -> CloneJob | None: ...

    def save(self, job: CloneJob) -> None:
        """Persist the full current state of the job."""
        ...

    def find_by_idempotency_key(self, key: str) -> CloneJob | None: ...

    def delete(self, job_id: str) -> None: ...

    def find_purgeable(self, cutoff_iso: str) -> list[CloneJob]:
        """Terminal jobs holding audio older than the cutoff (TTL cleanup)."""
        ...


class MetaStore(Protocol):
    """Tiny key/value store for things like the last generated clip id."""

    def get(self, key: str) -> str | None: ...

    def set(self, key: str, value: str) -> None: ...
