"""JobRunner: pulls a job through the state machine and produces audio.

Kept deliberately small in this slice (submit -> RUNNING -> SUCCEEDED/FAILED).
Retries, backoff and lease recovery arrive with the worker slice; the
status check at the top already makes the worker idempotent under
at-least-once delivery.
"""

import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from voicemcp.domain.errors import EngineError
from voicemcp.domain.models import AudioClip, CloneJob, JobStatus
from voicemcp.domain.state import transition
from voicemcp.ports.repo import JobRepository, MetaStore, ProfileRepository
from voicemcp.ports.storage import AudioStore
from voicemcp.ports.tts import TTSEngine
from voicemcp.services.playback_service import LAST_AUDIO_KEY

logger = logging.getLogger(__name__)

Clock = Callable[[], datetime]


class JobRunner:
    def __init__(
        self,
        jobs: JobRepository,
        profiles: ProfileRepository,
        engine: TTSEngine,
        store: AudioStore,
        meta: MetaStore,
        clock: Clock,
        *,
        synth_timeout_s: float,
    ) -> None:
        self._jobs = jobs
        self._profiles = profiles
        self.engine = engine  # public: tests swap engines without rebuilding the runner
        self._store = store
        self._meta = meta
        self._clock = clock
        self._synth_timeout_s = synth_timeout_s

    def process_one(self, job_id: str) -> bool:
        """Run one queued job. Returns False if there was nothing to do."""
        job = self._jobs.get(job_id)
        if job is None or job.status is not JobStatus.QUEUED:
            # at-least-once delivery: another worker (or an earlier attempt)
            # already picked this up
            return False

        profile = self._profiles.get(job.profile_id)
        if profile is None:
            self._fail(job, "PROFILE_GONE", "voice profile no longer exists")
            return True

        transition(job, JobStatus.RUNNING)
        job.attempts += 1
        self._save(job)

        try:
            sample_path = self._store.open(profile.sample_key)
            clip = self._synthesize(job, sample_path)
            audio_id = self._store.save(clip.content, ext=clip.format)
            transition(job, JobStatus.SUCCEEDED)
            job.audio_id = audio_id
            self._meta.set(LAST_AUDIO_KEY, audio_id)
        except EngineError as exc:
            self._fail(job, exc.code.value, exc.message)
        except Exception as exc:
            self._fail(job, "ENGINE_FAILED", f"{type(exc).__name__}: {exc}")
        self._save(job)
        return True

    def _synthesize(self, job: CloneJob, sample_path: Path) -> AudioClip:
        # no `with` here: __exit__ would join the pool and we would wait out
        # the full runaway synthesis instead of timing out
        pool = ThreadPoolExecutor(max_workers=1)
        try:
            future = pool.submit(self.engine.synthesize, job.text, sample_path)
            return future.result(timeout=self._synth_timeout_s)
        finally:
            pool.shutdown(wait=False)

    def _fail(self, job: CloneJob, code: str, message: str) -> None:
        transition(job, JobStatus.FAILED)
        job.error_code = code
        job.error_message = message[:300]

    def _save(self, job: CloneJob) -> None:
        job.updated_at = self._clock()
        self._jobs.save(job)
        logger.info(
            "job updated",
            extra={"job_id": job.id, "status": job.status.value},
        )
