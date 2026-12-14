"""Fake media processor for tests and model-free development.

Passes real WAV uploads through untouched (duration checks still work);
anything else becomes a synthesized speech-like sample of the requested
length.
"""

import shutil
import uuid
import wave
from pathlib import Path

from voicemcp.adapters._synth import write_speech_wav


class FakeMediaProcessor:
    def extract_sample(self, source: Path, seconds: int, out_dir: Path) -> Path:
        out_dir.mkdir(parents=True, exist_ok=True)
        out = out_dir / f"sample_{uuid.uuid4().hex[:8]}.wav"
        try:
            with wave.open(str(source), "rb"):
                shutil.copyfile(source, out)
                return out
        except (wave.Error, FileNotFoundError):
            write_speech_wav(out, float(seconds))
            return out
