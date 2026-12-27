"""Composition root: concrete adapters get built here and injected downward.

Lives outside the api/worker packages on purpose - both entrypoints build
their own container from the same builders, and nothing here imports an
entrypoint module. This is the only module that knows the ports and the
concrete adapter classes together.
"""

import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime

from voicemcp.adapters.media.fake import FakeMediaProcessor
from voicemcp.adapters.media.ffmpeg import FFmpegMediaProcessor
from voicemcp.adapters.queue.inprocess import InProcessJobQueue
from voicemcp.adapters.queue.redis_queue import RedisJobQueue
from voicemcp.adapters.ratelimit.memory_bucket import TokenBucketRateLimiter
from voicemcp.adapters.repo.memory_repo import (
    MemoryJobRepository,
    MemoryMetaStore,
    MemoryProfileRepository,
)
from voicemcp.adapters.repo.sqlite_repo import (
    SqliteJobRepository,
    SqliteMetaStore,
    SqliteProfileRepository,
)
from voicemcp.adapters.storage.local_fs import LocalAudioStore
from voicemcp.adapters.tts.chatterbox import ChatterboxEngine
from voicemcp.adapters.tts.fake import FakeEngine
from voicemcp.adapters.tts.pocket_tts import PocketTtsEngine
from voicemcp.adapters.validation.composite import (
    CompositeValidator,
    DurationCheck,
    SampleCheck,
)
from voicemcp.adapters.validation.fake import FakeValidator
from voicemcp.config import Settings
from voicemcp.metrics import Metrics
from voicemcp.ports.media import MediaProcessor
from voicemcp.ports.queue import JobQueue
from voicemcp.ports.ratelimit import NoopRateLimiter, RateLimiter
from voicemcp.ports.repo import JobRepository, MetaStore, ProfileRepository
from voicemcp.ports.storage import AudioStore
from voicemcp.ports.tts import TTSEngine
from voicemcp.ports.validation import SampleValidator
from voicemcp.services.cleanup_service import CleanupService
from voicemcp.services.clone_service import CloneService
from voicemcp.services.job_runner import JobRunner
from voicemcp.services.playback_service import PlaybackService
from voicemcp.services.profile_service import ProfileService


def wall_clock() -> datetime:
    return datetime.now(UTC)


def build_engine(name: str) -> TTSEngine:
    if name == "fake":
        return FakeEngine()
    if name == "pocket":
        try:
            import pocket_tts  # noqa: F401
        except ImportError as exc:
            raise ValueError(
                "engine 'pocket' needs the [pocket] extra: uv sync --extra pocket"
            ) from exc
        return PocketTtsEngine()
    if name == "chatterbox":
        try:
            import chatterbox  # noqa: F401
        except ImportError as exc:
            raise ValueError(
                "engine 'chatterbox' needs the [tts] extra: pip install 'voicemcp[tts]'"
            ) from exc
        return ChatterboxEngine()
    raise ValueError(f"unknown engine {name!r} (expected 'fake', 'pocket', or 'chatterbox')")


def build_validator(name: str, *, settings: Settings) -> SampleValidator:
    if name == "fake":
        return FakeValidator()
    if name == "auto":
        return build_auto_validator(settings)
    raise ValueError(f"unknown validator {name!r} (expected 'fake' or 'auto')")


def build_auto_validator(settings: Settings) -> SampleValidator:
    """Best available checks: silero when torch is installed, energy VAD
    otherwise; speaker check only when resemblyzer is importable."""
    import logging

    logger = logging.getLogger(__name__)
    checks: list[SampleCheck] = [DurationCheck(settings.min_sample_seconds)]
    try:
        from voicemcp.adapters.validation.silero_vad import SileroSpeechPresenceCheck

        checks.append(
            SileroSpeechPresenceCheck(
                min_speech_seconds=settings.min_speech_seconds,
                speech_ratio_threshold=settings.speech_ratio_threshold,
            )
        )
        logger.info("validation: silero VAD active")
    except ImportError:
        from voicemcp.adapters.validation.energy_vad import EnergySpeechPresenceCheck

        checks.append(
            EnergySpeechPresenceCheck(
                min_speech_seconds=settings.min_speech_seconds,
                speech_ratio_threshold=settings.speech_ratio_threshold,
                speech_dbfs_threshold=settings.speech_dbfs_threshold,
            )
        )
        logger.info("validation: energy VAD active (silero not installed)")
    try:
        from voicemcp.adapters.validation.resemblyzer_check import (
            ResemblyzerSpeakerCheck,
        )

        checks.append(ResemblyzerSpeakerCheck(min_similarity=settings.speaker_similarity_threshold))
        logger.info("validation: resemblyzer speaker check active")
    except ImportError:
        logger.warning(
            "validation: speaker check skipped (resemblyzer not installed); "
            "multi-speaker samples will not be caught"
        )
    return CompositeValidator(checks)


def build_media(name: str, *, settings: Settings) -> MediaProcessor:
    if name == "fake":
        return FakeMediaProcessor()
    if name == "ffmpeg":
        return FFmpegMediaProcessor(timeout_s=settings.ffmpeg_timeout_seconds)
    raise ValueError(f"unknown media processor {name!r} (expected 'fake' or 'ffmpeg')")


def build_repo(
    name: str, *, settings: Settings
) -> tuple[ProfileRepository, JobRepository, MetaStore]:
    if name == "memory":
        return MemoryProfileRepository(), MemoryJobRepository(), MemoryMetaStore()
    if name == "sqlite":
        db_path = settings.data_dir / "voicemcp.db"
        profiles_repo: ProfileRepository = SqliteProfileRepository(db_path)
        jobs_repo: JobRepository = SqliteJobRepository(db_path)
        meta_repo: MetaStore = SqliteMetaStore(db_path)
        return profiles_repo, jobs_repo, meta_repo
    raise ValueError(f"unknown repo {name!r} (expected 'sqlite' or 'memory')")


def build_queue(settings: Settings) -> JobQueue:
    if settings.redis_url:
        return RedisJobQueue(settings.redis_url, max_size=settings.queue_size)
    return InProcessJobQueue(max_size=settings.queue_size)


def build_rate_limiter(settings: Settings) -> RateLimiter:
    if settings.rate_limit_per_minute <= 0:
        return NoopRateLimiter()
    return TokenBucketRateLimiter(settings.rate_limit_per_minute)


@dataclass
class Container:
    settings: Settings
    profiles: ProfileRepository
    jobs: JobRepository
    meta: MetaStore
    queue: JobQueue
    store: AudioStore
    engine: TTSEngine
    validator: SampleValidator
    media: MediaProcessor
    metrics: Metrics
    rate_limiter: RateLimiter
    cleanup: CleanupService
    clone_service: CloneService
    profile_service: ProfileService
    playback: PlaybackService
    runner: JobRunner
    stop_event: threading.Event = field(default_factory=threading.Event)
    worker_thread: threading.Thread | None = None


def build_container(settings: Settings | None = None) -> Container:
    settings = settings or Settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)

    store = LocalAudioStore(settings.data_dir / "audio")
    profiles, jobs, meta = build_repo(settings.repo, settings=settings)
    queue = build_queue(settings)
    metrics = Metrics()

    engine = build_engine(settings.engine)
    validator = build_validator(settings.validator, settings=settings)
    media = build_media(settings.media_processor, settings=settings)

    clone_service = CloneService(
        profiles, jobs, queue, wall_clock, max_text_chars=settings.max_text_chars
    )
    profile_service = ProfileService(
        media,
        validator,
        store,
        profiles,
        wall_clock,
        sample_seconds=settings.sample_seconds,
        max_upload_bytes=settings.max_upload_bytes,
        tmp_root=settings.data_dir / "tmp",
    )
    playback = PlaybackService(store, meta)
    runner = JobRunner(
        jobs,
        profiles,
        engine,
        store,
        meta,
        wall_clock,
        queue,
        synth_timeout_s=settings.synth_timeout_seconds,
        max_attempts=settings.max_attempts,
        backoff_base_s=settings.backoff_base_seconds,
        metrics=metrics,
    )
    return Container(
        settings=settings,
        profiles=profiles,
        jobs=jobs,
        meta=meta,
        queue=queue,
        store=store,
        engine=engine,
        validator=validator,
        media=media,
        metrics=metrics,
        rate_limiter=build_rate_limiter(settings),
        cleanup=CleanupService(
            jobs,
            profiles,
            store,
            wall_clock,
            ttl_s=settings.ttl_days * 86400,
        ),
        clone_service=clone_service,
        profile_service=profile_service,
        playback=playback,
        runner=runner,
    )
