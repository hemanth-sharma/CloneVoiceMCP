"""Fake media processor for tests and model-free development.

Passes real WAV uploads through untouched (duration checks still work);
anything else becomes a synthesized speech-like sample of the requested
length.
"""

import shutil
import uuid
import wave
from pathlib import Path

from voicemcp.adapters._synth import wav_duration, write_speech_wav
from voicemcp.domain.models import SampleInfo


class FakeMediaProcessor:
    def extract_sample(self, source: Path, seconds: int, out_dir: Path) -> SampleInfo:
        out_dir.mkdir(parents=True, exist_ok=True)
        out = out_dir / f"sample_{uuid.uuid4().hex[:8]}.wav"
        try:
            with wave.open(str(source), "rb"):
                shutil.copyfile(source, out)
        except (wave.Error, FileNotFoundError):
            write_speech_wav(out, float(seconds))
        return SampleInfo(path=out, duration_s=wav_duration(out))
