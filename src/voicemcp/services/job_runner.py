"""JobRunner: pulls a job through the state machine and produces audio.

Delivery is at-least-once, so `process_one` checks the status first (an
already-claimed or finished job is skipped). Transient engine failures
retry with exponential backoff via queue.requeue; after `max_attempts`
the job goes FAILED - the poor man's dead-letter state.
"""

import logging
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from voicemcp.domain.errors import EngineError
from voicemcp.domain.models import AudioClip, CloneJob, JobStatus
from voicemcp.domain.state import transition
from voicemcp.metrics import Metrics
from voicemcp.ports.queue import JobQueue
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
        queue: JobQueue,
        *,
        synth_timeout_s: float,
        max_attempts: int = 3,
        backoff_base_s: float = 2.0,
        metrics: Metrics | None = None,
    ) -> None:
        self._jobs = jobs
        self._profiles = profiles
        self.engine = engine  # public: tests swap engines without rebuilding
        self._store = store
        self._meta = meta
        self._clock = clock
        self._queue = queue
        self._synth_timeout_s = synth_timeout_s
        # public: tests tweak the retry policy without rebuilding
        self.max_attempts = max_attempts
        self.backoff_base_s = backoff_base_s
        self._metrics = metrics
        self._started_at: dict[str, float] = {}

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
            self._save(job)
            return True

        transition(job, JobStatus.RUNNING)
        job.attempts += 1
        if self._metrics is not None:
            self._started_at[job.id] = time.monotonic()
        self._save(job)

        try:
            sample_path = self._store.open(profile.sample_key)
            clip = self._synthesize(job, sample_path)
            audio_id = self._store.save(clip.content, ext=clip.format)
            transition(job, JobStatus.SUCCEEDED)
            job.audio_id = audio_id
            self._meta.set(LAST_AUDIO_KEY, audio_id)
        except Exception as exc:
            self._handle_failure(job, exc)
        self._save(job)
        return True

    def _handle_failure(self, job: CloneJob, exc: Exception) -> None:
        code = exc.code.value if isinstance(exc, EngineError) else "ENGINE_FAILED"
        message = f"{type(exc).__name__}: {exc}"
        logger.warning("job attempt failed", extra={"job_id": job.id, "code": code})
        if job.attempts >= self.max_attempts:
            self._fail(job, code, message)
            return
        transition(job, JobStatus.RETRYING)
        job.error_code = code
        job.error_message = message[:300]
        self._save(job)
        delay = self.backoff_base_s * (2 ** (job.attempts - 1))
        self._queue.requeue(job.id, delay_s=delay)
        # back to QUEUED so a later dequeue passes the status check
        transition(job, JobStatus.QUEUED)
        self._save(job)

    def _fail(self, job: CloneJob, code: str, message: str) -> None:
        transition(job, JobStatus.FAILED)
        job.error_code = code
        job.error_message = message[:300]

    def _synthesize(self, job: CloneJob, sample_path: Path) -> AudioClip:
        # no `with` here: __exit__ would join the pool and we would wait out
        # the full runaway synthesis instead of timing out
        pool = ThreadPoolExecutor(max_workers=1)
        try:
            future = pool.submit(self.engine.synthesize, job.text, sample_path)
            return future.result(timeout=self._synth_timeout_s)
        finally:
            pool.shutdown(wait=False)

    def _save(self, job: CloneJob) -> None:
        job.updated_at = self._clock()
        self._jobs.save(job)
        if self._metrics is not None:
            self._metrics.inc("voicemcp_jobs_total", status=job.status.value)
            started = self._started_at.pop(job.id, None)
            if started is not None:
                self._metrics.observe("voicemcp_job_duration_seconds", time.monotonic() - started)
        logger.info(
            "job updated",
            extra={"job_id": job.id, "status": job.status.value},
        )
