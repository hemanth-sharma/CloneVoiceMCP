"""Fake TTS engine: deterministic WAV tone pattern standing in for a model.

Its output is genuine 16 kHz mono speech-burst audio, so the downstream
store, worker and playback code all deal with real bytes.
"""

import zlib
from pathlib import Path

from voicemcp.adapters._synth import SAMPLE_RATE, samples_to_wav_bytes, speech_samples
from voicemcp.domain.models import AudioClip


class FakeEngine:
    name = "fake"

    def __init__(self, chars_per_second: float = 11.0) -> None:
        self.chars_per_second = chars_per_second

    def synthesize(self, text: str, sample_wav: Path) -> AudioClip:
        # duration tracks text length; the ceiling keeps pathological input
        # from allocating forever in tests
        seconds = max(0.5, min(30.0, len(text) / self.chars_per_second))
        seed = zlib.crc32(text.encode("utf-8"))
        samples = speech_samples(seconds, seed)
        return AudioClip(
            content=samples_to_wav_bytes(samples),
            duration_s=len(samples) / SAMPLE_RATE,
        )
