"""Audio storage port: content-addressed blobs, never user paths."""

from pathlib import Path
from typing import Protocol

from voicemcp.domain.errors import AudioNotFoundError


class AudioStore(Protocol):
    def save(self, content: bytes, ext: str = "wav") -> str:
        """Persist bytes under a fresh server-generated key and return it."""
        ...

    def open(self, key: str) -> Path:
        """Materialize the blob as a local file path (download for S3 later)."""
        ...

    def exists(self, key: str) -> bool: ...

    def delete(self, key: str) -> None: ...


__all__ = ["AudioNotFoundError", "AudioStore"]
