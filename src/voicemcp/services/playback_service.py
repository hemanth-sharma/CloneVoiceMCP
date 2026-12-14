"""Playback use case: serve stored clips and remember the most recent one."""

from pathlib import Path

from voicemcp.ports.repo import MetaStore
from voicemcp.ports.storage import AudioStore

LAST_AUDIO_KEY = "last_audio_id"


class PlaybackService:
    def __init__(self, store: AudioStore, meta: MetaStore) -> None:
        self._store = store
        self._meta = meta

    def open_clip(self, audio_id: str) -> Path:
        # AudioNotFoundError from the store is the API's 404 path
        return self._store.open(audio_id)

    def mark_last(self, audio_id: str) -> None:
        self._meta.set(LAST_AUDIO_KEY, audio_id)

    def last_clip_id(self) -> str | None:
        return self._meta.get(LAST_AUDIO_KEY)
