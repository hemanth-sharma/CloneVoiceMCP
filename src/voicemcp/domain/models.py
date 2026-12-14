"""Entities and value objects. Pure data, no I/O."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path

from voicemcp.domain.errors import ErrorCode


def utcnow() -> datetime:
    return datetime.now(UTC)


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    RETRYING = "retrying"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


@dataclass(slots=True)
class AudioClip:
    """Raw synthesized audio, kept in memory until the store persists it."""

    content: bytes
    format: str = "wav"
    duration_s: float = 0.0


@dataclass(slots=True)
class VoiceProfile:
    id: str
    sample_key: str  # storage key; user-supplied paths never enter the domain
    sample_duration_s: float
    created_at: datetime
    consent_confirmed: bool = True
    active: bool = False


@dataclass(slots=True)
class CloneJob:
    id: str
    profile_id: str
    text: str
    status: JobStatus = JobStatus.QUEUED
    attempts: int = 0
    idempotency_key: str | None = None
    audio_id: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)


@dataclass(slots=True)
class SampleInfo:
    """A materialized sample file and what the media adapter measured."""

    path: Path
    duration_s: float


@dataclass(slots=True)
class ValidationResult:
    """Outcome of one validation check (or a composite of them).

    `metrics` carries the raw numbers (speech ratio, similarity, ...) so
    tests and the validation-accuracy benchmark can assert on reasons and
    thresholds instead of a bare boolean.
    """

    ok: bool
    code: ErrorCode | None
    reason: str
    spoken_message: str | None = None
    metrics: dict[str, float] = field(default_factory=dict)


class MediaKind(StrEnum):
    """Sniffed upload types; names double as file extensions."""

    WAV = "wav"
    MP3 = "mp3"
    FLAC = "flac"
    OGG = "ogg"
    WEBM = "webm"
    MP4 = "mp4"
    M4A = "m4a"


def rejected(
    code: ErrorCode, reason: str, metrics: dict[str, float] | None = None
) -> ValidationResult:
    return ValidationResult(ok=False, code=code, reason=reason, metrics=metrics or {})


def accepted(reason: str, metrics: dict[str, float] | None = None) -> ValidationResult:
    return ValidationResult(ok=True, code=None, reason=reason, metrics=metrics or {})
