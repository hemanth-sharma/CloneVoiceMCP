"""Privacy and disk control: delete samples and clips after a TTL.

Two TTLs, one service: profile samples (the sensitive upload) and
generated clips of terminal jobs. Deleting a sample deletes the profile
with it - a profile without its sample cannot be used again, and keeping
the voice print around longer than necessary is the wrong default for a
cloning tool.
"""

import logging
from collections.abc import Callable
from datetime import datetime, timedelta

from voicemcp.ports.repo import JobRepository, ProfileRepository
from voicemcp.ports.storage import AudioStore

logger = logging.getLogger(__name__)

Clock = Callable[[], datetime]


class CleanupService:
    def __init__(
        self,
        jobs: JobRepository,
        profiles: ProfileRepository,
        store: AudioStore,
        clock: Clock,
        *,
        ttl_s: float,
    ) -> None:
        self._jobs = jobs
        self._profiles = profiles
        self._store = store
        self._clock = clock
        self._ttl_s = ttl_s

    def run_once(self) -> dict[str, int]:
        cutoff = (self._clock() - timedelta(seconds=self._ttl_s)).isoformat()
        clips_purged = 0
        for job in self._jobs.find_purgeable(cutoff):
            if job.audio_id:
                self._store.delete(job.audio_id)
            job.audio_id = None
            self._jobs.save(job)
            clips_purged += 1

        profiles_deleted = 0
        for profile in self._profiles.find_older_than(cutoff):
            self._store.delete(profile.sample_key)
            self._profiles.delete(profile.id)
            profiles_deleted += 1

        if clips_purged or profiles_deleted:
            logger.info(
                "cleanup ran",
                extra={"clips_purged": clips_purged, "profiles_deleted": profiles_deleted},
            )
        return {"clips_purged": clips_purged, "profiles_deleted": profiles_deleted}
