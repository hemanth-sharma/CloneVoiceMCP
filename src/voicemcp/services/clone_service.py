"""Clone use case: validating input, idempotency, and job submission.

Idempotency rule: the same Idempotency-Key with the same text returns the
existing job (marked as a replay); the same key with different text is a
client bug and gets a 409, not a second generation.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from voicemcp.domain.errors import (
    InvalidRequestError,
    NoActiveProfileError,
    PayloadMismatchError,
    QueueFullError,
    TextTooLongError,
)
from voicemcp.domain.models import CloneJob
from voicemcp.ports.queue import JobQueue
from voicemcp.ports.repo import JobRepository, ProfileRepository

Clock = Callable[[], datetime]


@dataclass(frozen=True)
class SubmitResult:
    job: CloneJob
    replayed: bool


class CloneService:
    def __init__(
        self,
        profiles: ProfileRepository,
        jobs: JobRepository,
        queue: JobQueue,
        clock: Clock,
        *,
        max_text_chars: int,
    ) -> None:
        self._profiles = profiles
        self._jobs = jobs
        self._queue = queue
        self._clock = clock
        self._max_text_chars = max_text_chars

    def submit(self, text: str, *, idempotency_key: str | None = None) -> SubmitResult:
        text = text.strip()
        if not text:
            raise InvalidRequestError("text must not be empty")
        if len(text) > self._max_text_chars:
            raise TextTooLongError(f"text is {len(text)} chars, limit is {self._max_text_chars}")

        if idempotency_key:
            existing = self._jobs.find_by_idempotency_key(idempotency_key)
            if existing is not None:
                if existing.text == text:
                    return SubmitResult(existing, replayed=True)
                raise PayloadMismatchError("idempotency key was already used with different text")

        profile = self._profiles.get_active()
        if profile is None:
            raise NoActiveProfileError("no active voice profile; set a sample first")

        now = self._clock()
        job = CloneJob(
            id=uuid.uuid4().hex,
            profile_id=profile.id,
            text=text,
            idempotency_key=idempotency_key,
            created_at=now,
            updated_at=now,
        )
        self._jobs.add(job)
        try:
            self._queue.enqueue(job.id)
        except QueueFullError:
            # don't leave a QUEUED row nobody will ever run
            self._jobs.delete(job.id)
            raise
        return SubmitResult(job, replayed=False)

    def get_job(self, job_id: str) -> CloneJob:
        job = self._jobs.get(job_id)
        if job is None:
            raise KeyError(job_id)
        return job
