"""TTS engine port. Strategy point for real models vs fakes."""

from pathlib import Path
from typing import Protocol

from voicemcp.domain.models import AudioClip


class TTSEngine(Protocol):
    name: str

    def synthesize(self, text: str, sample_wav: Path) -> AudioClip:
        """Render `text` in the voice of `sample_wav` (a mono 16 kHz WAV)."""
        ...
