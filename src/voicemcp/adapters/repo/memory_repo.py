"""In-memory repositories: the default for tests, fast and dependency-free.

Thread-safe via a lock; not durable by design - use SqliteJobRepository for
that (worker slice).
"""

import threading

from voicemcp.domain.models import CloneJob, VoiceProfile


class MemoryProfileRepository:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._profiles: dict[str, VoiceProfile] = {}

    def add(self, profile: VoiceProfile) -> None:
        with self._lock:
            self._profiles[profile.id] = profile

    def get(self, profile_id: str) -> VoiceProfile | None:
        with self._lock:
            return self._profiles.get(profile_id)

    def get_active(self) -> VoiceProfile | None:
        with self._lock:
            for profile in self._profiles.values():
                if profile.active:
                    return profile
            return None

    def set_active(self, profile_id: str) -> None:
        with self._lock:
            if profile_id not in self._profiles:
                return
            for profile in self._profiles.values():
                profile.active = profile.id == profile_id

    def delete(self, profile_id: str) -> VoiceProfile | None:
        with self._lock:
            return self._profiles.pop(profile_id, None)


class MemoryJobRepository:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, CloneJob] = {}

    def add(self, job: CloneJob) -> None:
        with self._lock:
            self._jobs[job.id] = job

    def get(self, job_id: str) -> CloneJob | None:
        with self._lock:
            return self._jobs.get(job_id)

    def save(self, job: CloneJob) -> None:
        with self._lock:
            self._jobs[job.id] = job

    def find_by_idempotency_key(self, key: str) -> CloneJob | None:
        with self._lock:
            for job in self._jobs.values():
                if job.idempotency_key == key:
                    return job
            return None

    def delete(self, job_id: str) -> None:
        with self._lock:
            self._jobs.pop(job_id, None)


class MemoryMetaStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._values: dict[str, str] = {}

    def get(self, key: str) -> str | None:
        with self._lock:
            return self._values.get(key)

    def set(self, key: str, value: str) -> None:
        with self._lock:
            self._values[key] = value
