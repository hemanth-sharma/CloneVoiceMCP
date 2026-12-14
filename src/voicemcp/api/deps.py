"""Composition root: concrete adapters get built here and injected downward.

This is the only module that knows both the ports and the concrete adapter
classes. Handlers, services and the worker receive dependencies; none of
them import adapter modules themselves.
"""

import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime

from starlette.requests import Request

from voicemcp.adapters.media.fake import FakeMediaProcessor
from voicemcp.adapters.queue.inprocess import InProcessJobQueue
from voicemcp.adapters.repo.memory_repo import (
    MemoryJobRepository,
    MemoryMetaStore,
    MemoryProfileRepository,
)
from voicemcp.adapters.storage.local_fs import LocalAudioStore
from voicemcp.adapters.tts.fake import FakeEngine
from voicemcp.adapters.validation.fake import FakeValidator
from voicemcp.api.metrics import Metrics
from voicemcp.config import Settings
from voicemcp.ports.media import MediaProcessor
from voicemcp.ports.queue import JobQueue
from voicemcp.ports.repo import JobRepository, MetaStore, ProfileRepository
from voicemcp.ports.storage import AudioStore
from voicemcp.ports.tts import TTSEngine
from voicemcp.ports.validation import SampleValidator
from voicemcp.services.clone_service import CloneService
from voicemcp.services.playback_service import PlaybackService
from voicemcp.services.profile_service import ProfileService
from voicemcp.worker.runner import JobRunner


def wall_clock() -> datetime:
    return datetime.now(UTC)


def build_engine(name: str) -> TTSEngine:
    if name == "fake":
        return FakeEngine()
    raise ValueError(f"unknown engine {name!r}; real engines ship with the worker slice")


def build_validator(name: str) -> SampleValidator:
    if name == "fake":
        return FakeValidator()
    raise ValueError(
        f"unknown validator {name!r}; the real pipeline ships in the media-and-validation slice"
    )


def build_media(name: str) -> MediaProcessor:
    if name == "fake":
        return FakeMediaProcessor()
    raise ValueError(
        f"unknown media processor {name!r}; ffmpeg ships in the media-and-validation slice"
    )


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
    profiles = MemoryProfileRepository()
    jobs = MemoryJobRepository()
    meta = MemoryMetaStore()
    queue = InProcessJobQueue(max_size=settings.queue_size)
    metrics = Metrics()

    engine = build_engine(settings.engine)
    validator = build_validator(settings.validator)
    media = build_media(settings.media_processor)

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
        synth_timeout_s=settings.synth_timeout_seconds,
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
        clone_service=clone_service,
        profile_service=profile_service,
        playback=playback,
        runner=runner,
    )


def get_container(request: Request) -> Container:
    return request.app.state.container
